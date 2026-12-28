/** The site check's robot (ADR-0138): it opens the live site in a real browser as a customer would, brings each page to the state a bank
 * asks its questions on, types each question into the chat, and reads the answer as it is shown. It writes what it saw for the judge
 * (`scripts/site-check-judge.py`) and the report (`report.ts`), and nothing else:
 *
 *   npx tsx scripts/site-check/run.ts --site https://anisotropy.dev --mode quick|full [--features a,b] [--cap 1] [--store dir] [--work dir]
 *     [--expect <commit>]      the commit whose banks are asked: the run asks nothing if the site runs another, and tells nothing if a
 *                              deploy lands while it asks
 *   npx tsx scripts/site-check/run.ts --dry-run --mode full      says what a run would ask, and opens no browser
 *
 * Behind Cloudflare Access it signs in with the service token in CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET, the deploy check's.
 * What keeps it safe: the token's two headers go on the site's own requests only, never to the bucket or anywhere else; the browser
 * records no trace, video, network log or storage, which would hold the token or the session cookie; the API's answers are read for
 * their numbers in memory and never written; every text written is scrubbed (`scrub.ts`); the requests are labelled with the actor
 * `test`, as the deploy check's are, so its runs and model calls are told from people's. A full run's planner questions (ADR-0144, step
 * 4), three at most, are asked in a browser of their own where the page's project is kept so the site can plan on it; the plan card is
 * read and graded, and Approve is never pressed: an approval, a step report or an analysis from that browser is answered here and never
 * reaches the site (`routes.ts`). */
import { mkdirSync, readFileSync, writeFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { chromium, type BrowserContext, type Page, type Response } from "@playwright/test";
import { answerCost, Budget, modelLeft, modelSlots, noTestingKey, runCap, type Entry } from "./budget";
import { ask, chatPane, pageText, type Asked } from "./chat";
import { fixedChecks } from "./grade";
import { NumberPool, untraced } from "./numbers";
import { setUp, stillOn } from "./pages";
import { moves, ownChat, NOT_OFFERED, plan, type Mode, type Planned } from "./plan";
import { nothingSetUp, sameCommit, type PageResult, type QuestionResult } from "./record";
import { MODEL_PATHS, modelHeader, modelsNow, NO_APPROVAL, NO_PROJECTS, PLAN_PATHS, planOutcome, PROJECT_PATHS, refusal, type Models } from "./routes";
import { runSecrets, scrub, scrubbed } from "./scrub";
import { accessSession, tokenHeaders } from "./session";

type Args = { site: string; mode: Mode; features: string[]; cap: number; store: string; work: string; dryRun: boolean; expect: string };

function args(argv: string[]): Args {
  const get = (name: string, fallback: string) => { const i = argv.indexOf(`--${name}`); return i >= 0 && argv[i + 1] !== undefined ? argv[i + 1] : fallback; };
  const mode = get("mode", "quick");
  if (mode !== "quick" && mode !== "full") throw new Error(`--mode is quick or full, not ${mode}`);
  const cap = Number(get("cap", "1"));
  if (!Number.isFinite(cap) || cap < 0) throw new Error(`--cap is dollars, not ${get("cap", "")}`);
  return { site: get("site", "https://anisotropy.dev").replace(/\/$/, ""), mode, features: get("features", "").split(",").filter((f) => f.trim()), cap,
    store: get("store", ".local/site-check/store"), work: get("work", ".local/site-check/work"), dryRun: argv.includes("--dry-run"),
    expect: get("expect", "").trim().toLowerCase() };
}

const ANSWER_LIMIT = { page: 45_000, model: 120_000, run: 300_000 };
/** How long the page is given to finish what an answer set going (a check, a preview solve) before the next question: a question typed
 * while the site's solvers are busy with the last one is answered "unavailable", which no engineer typing at a person's pace would see. */
const SETTLE = { quiet: 1_000, most: 90_000 };
/** How long a run waits for the site to answer with the commit it was started for: the API takes up a deploy at its first request after
 * it (ADR-0056 amendment 10). */
const DEPLOY_WAIT = { total: 300_000, every: 15_000 };

/** The requests the robot answered itself while a question was asked: a quick run's calls to the model's routes and the analyses the page
 * asked for, answered "unavailable" so that nothing is spent on the site and the day's analyses are left to the deploy check; and, in any
 * run, an approval of a plan or a step report, and in a planner question's browser an analysis, which nobody asked for. */
type Refusals = { model: number; analysis: number; approve: number };
/** How a context's requests are answered: `quick`, a quick run's; `keep`, a full run's planner questions', whose page keeps its own project
 * on the site so the site can plan on it; `models`, what the site's model may be asked for at this moment (`routes.ts`); `mayAsk`, the
 * requests that went to the site and may have asked it. */
type How = { quick: boolean; keep: boolean; refused: Refusals; models: () => Models; mayAsk: WeakSet<object> };

/** A context that reaches the site through Access: the token on the site's own requests, a job's file fetched from the bucket's signed
 * link as a browser would (without the token), the actor relabelled `test`. Nothing is recorded, and the projects are answered as by an API
 * that keeps none (`routes.ts`), but for the page's own project in a planner question's browser. In a quick run a call to the readers'
 * routes or one that starts an analysis is answered "unavailable" here and never reaches the site, and leaves the day's analyses to the
 * deploy check. Every other request tells the site to ask no model for it, unless a question that may ask one is being asked (ADR-0138
 * amendment 7: a list of the routes that ask a model fell behind the product, and the quick runs spent on the new ones unseen). An
 * approval of a plan never reaches the site, in any run. */
const NO_SESSION = { said: false };

async function context(browser: Awaited<ReturnType<typeof chromium.launch>>, site: string, how?: How): Promise<BrowserContext> {
  const ctx = await browser.newContext({ baseURL: site, viewport: { width: 1440, height: 900 }, acceptDownloads: true });
  const token = tokenHeaders(process.env.CF_ACCESS_CLIENT_ID, process.env.CF_ACCESS_CLIENT_SECRET);
  const origin = new URL(site).origin;
  const FILE = /\/v1\/coupon-jobs\/[^/]+\/files\/[^/]+$/;
  await ctx.route((url) => url.origin === origin, async (route) => {
    try {
      const sent = route.request().headers();
      const headers: Record<string, string> = { ...sent, ...token };
      if (sent["x-anisotropy-actor"]) headers["x-anisotropy-actor"] = "test";
      const path = new URL(route.request().url()).pathname;
      const models = how?.models() ?? "none";
      const off = modelHeader(models, path);
      Object.assign(headers, off);
      const refused = refusal(route.request().method(), path, !!how?.quick, !!how?.keep, models);
      if (!refused && Object.keys(off).length === 0) how?.mayAsk.add(route.request());
      if (refused === "projects") return await route.fulfill(NO_PROJECTS);
      if (refused === "approve") {
        if (how) how.refused.approve += 1;
        return await route.fulfill(NO_APPROVAL);
      }
      if (refused) {
        if (how) how.refused[refused] += 1;
        return await route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "not asked by the site check" }) });
      }
      if (!FILE.test(path)) return await route.continue({ headers });
      const answer = await route.fetch({ headers, maxRedirects: 0 });
      const link = answer.headers()["location"];
      if (answer.status() !== 307 || !link) return await route.fulfill({ response: answer });
      return await route.fulfill({ response: await ctx.request.get(link, { headers: { Origin: origin } }) });
    } catch {
      // The page was closed while a request was in flight (a setup that failed, the next page opened). Its error names the request,
      // which for a file is the bucket's signed link: it is dropped here, never printed (2026-11-24, the first run).
      await route.abort().catch(() => undefined);
    }
  });
  // The redirect rule in front of Access reads Access's cookie only (ADR-0145): without it every page is answered with the early-access
  // page and no question can be asked (run 46569698391, 2026-12-01: ten pages not set up, and the run still ended green).
  if (Object.keys(token).length > 0 && !(await accessSession(ctx, origin, token)) && !NO_SESSION.said) {
    NO_SESSION.said = true;
    console.log("::warning::Access gave the service token no session cookie: behind the early-access redirect (ADR-0145) the site's pages will not open");
  }
  return ctx;
}

/** The commit the site's API answers with, read by a page of the site so the request passes Access as the page's own do; null when it
 * does not say (a local copy, whose API is elsewhere). Nothing of a failure is printed. */
async function siteCommit(browser: Awaited<ReturnType<typeof chromium.launch>>, site: string): Promise<string | null> {
  let ctx: BrowserContext | null = null;
  try { // a browser that has closed (a crash) gives no commit, rather than losing the run's answers
    ctx = await context(browser, site);
    const page = await ctx.newPage();
    const answer = await page.goto(`${site}/api/version`, { timeout: 30_000 });
    if (!answer?.ok()) return null;
    return ((JSON.parse(await answer.text()) as { git_commit?: string }).git_commit ?? null) || null;
  } catch {
    return null;
  } finally {
    await ctx?.close().catch(() => undefined);
  }
}

/** What the site says our own checks may still spend on its model this month (ADR-0138 amendment 7), null when it does not say, and why it
 * may be asked nothing at all (amendment 8), null when it may. */
async function siteModel(browser: Awaited<ReturnType<typeof chromium.launch>>, site: string): Promise<{ left: number | null; none: string | null }> {
  let ctx: BrowserContext | null = null;
  try {
    ctx = await context(browser, site);
    const answer = await (await ctx.newPage()).goto(`${site}/api/v1/workspace/assistant`, { timeout: 30_000 });
    if (!answer?.ok()) return { left: null, none: null };
    return { left: modelLeft(answer.headers()["x-anisotropy-model-left"]), none: noTestingKey(answer.headers()["x-anisotropy-model-key"]) };
  } catch {
    return { left: null, none: null }; // the site holds its own limit whatever the robot knows of it
  } finally {
    await ctx?.close().catch(() => undefined);
  }
}

/** What the site's API answered with while a question was asked: its numbers, its calls to the model and what they cost, and for a
 * planner question how the page's project was kept and what each plan asked for came to (its status and state, never its words). */
class Listening {
  pool = new NumberPool();
  calls = 0;
  dollars = 0;
  unpaid = false; // a reader's route answered and named no cost: no model read the question
  errors: string[] = [];
  kept: number[] = [];
  plans: { status: number; state: string | null }[] = [];

  /** `mayAsk`: the requests that may have asked the site's model (`How`); `spent`: told what every answer of the site cost, those that
   * came while no question was asked too. */
  constructor(private readonly origin: string, private readonly mayAsk: WeakSet<object>, private readonly spent: (dollars: number) => void) {}

  reset(): void {
    this.calls = 0;
    this.dollars = 0;
    this.unpaid = false;
    this.errors = [];
    this.kept = [];
    this.plans = [];
  }

  async heard(response: Response): Promise<void> {
    const url = new URL(response.url());
    const json = (response.headers()["content-type"] ?? "").includes("json");
    const method = response.request().method();
    const ours = url.origin === this.origin;
    const planned = ours && method === "POST" && PLAN_PATHS.test(url.pathname);
    if (ours) {
      const reader = method === "POST" && (MODEL_PATHS.test(url.pathname) || planned) && this.mayAsk.has(response.request()); // a plan is one call, or two
      const cost = answerCost(response.headers()["x-anisotropy-model-cost"], reader);
      if (reader) this.calls += cost.calls; // whether a model read the question
      if (reader && !response.headers()["x-anisotropy-model-cost"]) this.unpaid = true;
      this.dollars += cost.dollars;
      this.spent(cost.dollars);
    }
    if (ours && method === "PUT" && PROJECT_PATHS.test(url.pathname)) this.kept.push(response.status());
    let body: unknown = null;
    try {
      body = json ? await response.json() : null;
    } catch { /* a body already gone, or not JSON after all */ }
    if (planned) {
      const state = body && typeof (body as { state?: unknown }).state === "string" ? (body as { state: string }).state : null;
      this.plans.push({ status: response.status(), state });
    }
    if (body === null || response.status() >= 400) return;
    this.pool.addJson(body); // read for its numbers, in memory only
  }
}

function blankResult(p: Planned): QuestionResult {
  const q = p.question;
  return { id: p.id, feature: p.feature, ask: q.ask, after: q.after ?? [], kind: q.kind, style: q.style, page: q.page, route: q.route, modelRead: p.modelRead,
    gap: q.gap ?? null, foreign: [], asked: false, reason: null, answer: null, seconds: null, modelCalls: 0, cost: 0, checks: [], judge: null, verdict: "not-asked", picture: null };
}

async function main(): Promise<number> {
  if (process.argv.includes("--help") || process.argv.includes("-h")) {
    console.log("npx tsx scripts/site-check/run.ts --site <url> --mode quick|full [--features a,b] [--cap dollars] [--store dir] [--work dir] [--dry-run]");
    return 0;
  }
  const a = args(process.argv.slice(2));
  const started = new Date();
  const ledgerFile = join(a.store, "ledger.json");
  const ledger: Entry[] = existsSync(ledgerFile) ? JSON.parse(readFileSync(ledgerFile, "utf8")) : [];
  const cap = runCap(a.cap, ledger, started);
  const turnsFile = join(a.store, "last-asked.json");
  const lastAsked: Record<string, string> = existsSync(turnsFile) ? JSON.parse(readFileSync(turnsFile, "utf8")) : {};
  const { asked: planned, skipped } = plan(a.mode, a.features, undefined, { slots: modelSlots(cap, ledger), lastAsked });
  const models = planned.filter((p) => p.modelRead).length;
  console.log(`${planned.length} questions to ask (${models} read by the site's model), ${skipped.length} left out; this run may spend $${cap.toFixed(2)}.`);
  if (a.dryRun) {
    const byPage = new Map<string, number>();
    for (const p of planned) byPage.set(p.question.page, (byPage.get(p.question.page) ?? 0) + 1);
    for (const [page, n] of byPage) console.log(`  ${page}: ${n}`);
    for (const s of [...new Set(skipped.map((s) => s.reason))]) console.log(`  left out, ${skipped.filter((x) => x.reason === s).length}: ${s}`);
    return 0;
  }
  mkdirSync(join(a.work, "pictures"), { recursive: true });
  const secrets = runSecrets();
  const results: QuestionResult[] = skipped.map((s) => ({ ...blankResult({ id: s.id, feature: s.feature, question: s.question, modelRead: false }), reason: s.reason }));
  const pages: PageResult[] = Object.entries(NOT_OFFERED).filter(([page]) => skipped.some((s) => s.page === page))
    .map(([page, reason]) => ({ page, state: "not-offered", seconds: null, reason: reason ?? null, picture: null }));
  let stopped: string | null = null;
  let voided: string | null = null;
  const refusals: Refusals = { model: 0, analysis: 0, approve: 0 };
  const quick = a.mode === "quick";

  const browser = await chromium.launch();
  // the site keeps its own count of what our checks spent this month, whoever spent it: the run's cap is no more than what it says is left
  const { left, none } = quick ? { left: null, none: null } : await siteModel(browser, a.site);
  const budget = new Budget(left === null ? cap : Math.min(cap, left), planned.length);
  if (none) {
    budget.close();
    stopped = none;
    console.log(`::warning::${none}`);
  }
  if (left !== null && left < cap) console.log(`The site says our checks may still spend $${left.toFixed(2)} on its model this month: the run's cap is that.`);
  const origin = new URL(a.site).origin;
  // the banks asked are those of the commit the site runs: a site that has not taken up the deploy yet is waited for, and a site on
  // another commit (a newer deploy, whose own run follows) is asked nothing
  let commit = await siteCommit(browser, a.site);
  for (const until = Date.now() + DEPLOY_WAIT.total; a.expect && commit && !sameCommit(commit, a.expect) && Date.now() < until;) {
    await new Promise((done) => setTimeout(done, DEPLOY_WAIT.every));
    commit = (await siteCommit(browser, a.site)) ?? commit;
  }
  if (a.expect && commit && !sameCommit(commit, a.expect)) {
    voided = `the site runs ${commit.slice(0, 7)} and these questions are of ${a.expect.slice(0, 7)}: nothing was asked, and the run of the site's own deploy asks them`;
    console.log(`Nothing asked: ${voided}.`);
  }
  try {
    // a page's planner questions are asked in a browser of their own, where the page's project is kept on the site (ADR-0144, step 4)
    const groups = new Map<string, Planned[]>();
    const groupOf = (p: Planned) => `${p.question.page}${p.question.route === "plan" ? "|plan" : ""}`;
    for (const p of voided ? [] : planned) groups.set(groupOf(p), [...(groups.get(groupOf(p)) ?? []), p]);
    if (voided) for (const p of planned) results.push({ ...blankResult(p), reason: "nothing was asked: the site runs another commit" });
    for (const [group, questions] of groups) {
      const which = questions[0].question.page;
      let asking: Planned | null = null; // the question being asked, if any: no model is asked for what a page does before it or after it
      const how: How = { quick, keep: group.endsWith("|plan"), refused: refusals, models: () => modelsNow(quick, asking, budget.left), mayAsk: new WeakSet() };
      let ctx: BrowserContext | null = null;
      let page: Page | null = null;
      const listening = new Listening(origin, how.mayAsk, (dollars) => budget.spend(dollars));
      const pageErrors: string[] = [];
      const working = new Set<unknown>(); // the page's requests that ask for work (not a GET, which reads or polls)
      const settle = async (): Promise<void> => { // until none has been open for SETTLE.quiet, at most SETTLE.most
        const until = Date.now() + SETTLE.most;
        for (let quietSince = Date.now(); Date.now() < until; await page!.waitForTimeout(250).catch(() => undefined)) {
          if (working.size) quietSince = Date.now();
          else if (Date.now() - quietSince >= SETTLE.quiet) return;
        }
      };
      let used = false; // whether the chat open now has been asked something
      const open = async (): Promise<boolean> => {
        used = false;
        await ctx?.close().catch(() => undefined);
        ctx = await context(browser, a.site, how);
        page = await ctx.newPage();
        page.on("response", (r) => void listening.heard(r));
        working.clear();
        page.on("request", (r) => { if (r.method() !== "GET") working.add(r); });
        page.on("requestfinished", (r) => working.delete(r));
        page.on("requestfailed", (r) => working.delete(r));
        page.on("pageerror", (e) => pageErrors.push(e.message));
        const t0 = Date.now();
        try {
          await setUp(page, which as never);
          listening.pool.addText(await pageText(page));
          const before = pages.find((x) => x.page === which);
          if (before) Object.assign(before, { state: "set-up", reason: null, picture: null }); // it came up when tried again
          else pages.push({ page: which, state: "set-up", seconds: (Date.now() - t0) / 1000, reason: null, picture: null });
          return true;
        } catch (error) {
          const picture = join(a.work, "pictures", `page-${which}.jpg`);
          await page.screenshot({ path: picture, type: "jpeg", quality: 70 }).catch(() => undefined);
          const reason = (error instanceof Error ? error.message : String(error)).split("\n").slice(0, 3).join(" ");
          const kept = pages.find((x) => x.page === which);
          if (kept) Object.assign(kept, { state: "failed", reason, picture: `page-${which}.jpg` });
          else pages.push({ page: which, state: "failed", seconds: (Date.now() - t0) / 1000, reason, picture: `page-${which}.jpg` });
          console.log(`The ${which} page could not be set up: ${reason}`);
          return false;
        }
      };
      let ready = await open();
      let previous: string | undefined;
      for (const p of questions) {
        const result = blankResult(p);
        results.push(result);
        if (!ready) { result.reason = `the ${which} page could not be set up`; continue; }
        if (p.modelRead && !budget.fits()) {
          stopped ??= `the run's cap of $${budget.cap.toFixed(2)} was near: $${budget.site.toFixed(2)} spent on the site's model, the judge's share kept back`;
          result.reason = "left for the next run: the run's cap was reached";
          continue;
        }
        if (used && ownChat(which)) ready = (await open()) || (await open()); // set up for every question, so one slow start is tried again
        else if (!(await stillOn(page!, which as never))) ready = await open();
        if (!ready) { result.reason = `the ${which} page could not be set up again`; continue; }
        const q = p.question;
        const words = [q.ask, ...(q.after ?? [])].join("\n");
        const own = new NumberPool();
        own.addText(words);
        listening.reset();
        pageErrors.length = 0;
        Object.assign(refusals, { model: 0, analysis: 0, approve: 0 });
        let seen: Asked;
        asking = p;
        used = true;
        try {
          previous = undefined;
          for (const earlier of q.after ?? []) {
            previous = (await ask(page!, earlier, ANSWER_LIMIT.model)).heading;
            await settle();
          }
          seen = await ask(page!, q.ask, q.route === "run" ? ANSWER_LIMIT.run : p.modelRead ? ANSWER_LIMIT.model : ANSWER_LIMIT.page);
        } catch (error) {
          result.reason = `the chat could not be used: ${error instanceof Error ? error.message.split("\n")[0] : String(error)}`;
          asking = null;
          ready = await open();
          continue;
        }
        asking = null;
        if (refusals.model || (quick && refusals.analysis)) { // what a quick run does not ask of the site, nor a full run past its cap: a later full run asks it
          result.reason = refusals.model
            ? (quick ? "the page sent it to a model, though its bank says the page answers it: a quick run spends nothing on the site, so it waits for the full run"
              : "left for the next run: the page sent it to a model, and the run's cap was reached")
            : "the page started an analysis: a quick run leaves the day's analyses of the check's sign-in to the deploy check, so it waits for the full run";
          console.log(`${p.id} ${refusals.model ? "sent to a model" : "started an analysis"} by the page: left for the full run`);
          if (moves(q)) ready = await open();
          continue;
        }
        // a planner question on a site with no planner (no project kept, no plans route, or no model to plan with): the page read the
        // sentence as before, which is not what its bank asks of it, so it is not graded and waits for a site that plans
        const outcome = how.keep ? planOutcome(listening) : undefined;
        if (outcome === "none-here") {
          result.reason = "the site answered that it has no planner here, so the page read the sentence as before: asked again in a later full run";
          result.modelCalls = listening.calls;
          result.cost = listening.dollars;
          if (listening.calls) budget.asked();
          console.log(`${p.id} no planner on the site: not graded`);
          ready = await open();
          continue;
        }
        // no model read a question of the model's: the site may have been told, by this very question, that the testing key has reached its
        // own monthly limit. That is no fault of the answer, so it is not graded, and nothing more is asked of the model
        if (p.modelRead && listening.unpaid && (await siteModel(browser, a.site)).left === 0) {
          budget.close();
          stopped ??= "the site says our own testing may spend no more on its model this month";
          result.reason = "left for a later run: the month's limit for our own testing is reached";
          console.log(`${p.id} not read by a model: the month's limit for our own testing is reached`);
          ready = await open();
          continue;
        }
        result.asked = true;
        result.answer = { heading: seen.heading, shown: seen.shown, folded: seen.folded, parts: seen.parts, applies: seen.applies,
          ...(seen.interim ? { interim: { heading: seen.interim.heading, shown: seen.interim.shown } } : {}) };
        result.seconds = Math.round(seen.seconds * 10) / 10;
        result.modelCalls = listening.calls;
        result.cost = listening.dollars;
        if (listening.calls) budget.asked();
        const pane = await chatPane(page!);
        const picture = `${p.id.replace(/[^\w-]/g, "_")}.jpg`;
        if (pane && await pane.screenshot({ path: join(a.work, "pictures", picture), type: "jpeg", quality: 70 }).then(() => true, () => false)) result.picture = picture;
        listening.pool.addText(await pageText(page!).catch(() => ""));
        // a yes-or-no question that quotes a result states the bank's example's numbers: where the answer gives others, "No" may be right.
        // They are held against the answer's own numbers, not the whole pool, where some value of thousands lies near any number.
        const answered = new NumberPool();
        answered.addText([seen.heading, seen.shown, seen.folded].join("\n"));
        result.foreign = q.kind === "yes-no" ? untraced(words, answered) : [];
        if (q.route === "plan") result.plan = seen.plan ?? null;
        result.checks = fixedChecks(q, { ...seen, modelCalls: listening.calls, errors: [...pageErrors], before: previous, foreign: result.foreign,
          planOutcome: outcome, approvals: refusals.approve, analyses: how.keep ? refusals.analysis : 0 }, [listening.pool, own], p.modelRead || listening.calls > 0);
        console.log(`${p.id} ${result.checks.length ? result.checks.map((c) => `${c.level}: ${c.note}`).join("; ") : "passes the fixed checks"}${q.gap ? " (a known gap)" : ""} (${result.seconds} s)`);
        if (moves(q) || seen.parts.includes("opened-page")) ready = await open();
        else await settle();
      }
      await (ctx as BrowserContext | null)?.close().catch(() => undefined);
    }
    // a deploy that landed while the questions were asked changed the site under them: the run tells nothing, and that deploy's run asks again
    const after = voided ? commit : await siteCommit(browser, a.site);
    if (!voided && commit && after && !sameCommit(commit, after)) {
      voided = `the site changed while the run asked (${commit.slice(0, 7)} to ${after.slice(0, 7)}): a deploy landed, and its own run asks again`;
      console.log(`Nothing told: ${voided}.`);
    }
  } finally {
    await browser.close();
  }
  const run = { site: a.site, mode: a.mode, started: started.toISOString(), finished: new Date().toISOString(), commit, expected: a.expect || null, cap: budget.cap,
    siteSpent: budget.site, stopped, void: voided };
  writeFileSync(join(a.work, "asked.json"), JSON.stringify(scrubbed({ run, pages, questions: results }, secrets), null, 1));
  console.log(`Asked ${results.filter((r) => r.asked).length}; the site's model cost $${budget.site.toFixed(3)}.`);
  if (quick && budget.site > 0) { // its promise, held by the site too: the answers are told, and the run says loudly that money was spent
    console.log(`::error::a quick run spends nothing on the site, and the site's answers say this one cost $${budget.site.toFixed(3)}: a route asked a model though the request said not to`);
  }
  const nothing = voided ? null : nothingSetUp(pages, results);
  if (nothing) { // the run checked nothing: it ends in failure, with what it read kept for whoever looks
    console.log(`::error::no page could be set up: ${nothing}`);
    return 1;
  }
  return 0;
}

// Everything the robot prints goes to a public log: each line is scrubbed, and an error nobody caught is printed scrubbed too, never by
// Node itself, whose message can hold a request's signed link (2026-11-24, the first run).
const SECRETS = runSecrets();
for (const name of ["log", "error", "warn"] as const) {
  const write = console[name].bind(console);
  console[name] = (...parts: unknown[]) => write(...parts.map((part) => scrub(part instanceof Error ? part.message : String(part), SECRETS)));
}
const fail = (error: unknown) => { console.error(error instanceof Error ? error.message : error); process.exit(2); };
process.on("unhandledRejection", fail);
process.on("uncaughtException", fail);
main().then((code) => process.exit(code), fail);
