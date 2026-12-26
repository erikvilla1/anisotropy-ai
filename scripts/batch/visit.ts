/** One problem worked on the site as a customer works it (ADR-0241): a browser session of its own on the real pages, the statement typed,
 * what the page then offers to go on pressed as offered, the problem's own replies sent in order. Nothing is judged here (judge.ts). */
import type { Browser, BrowserContext, Page, Request } from "@playwright/test";
import { join } from "node:path";
import { SESSION_PATH } from "../site-check/session";
import { BOX, pageText } from "../site-check/chat";
import { MODELS_OFF } from "../site-check/routes";
import { PRESS, type Problem } from "./problem";

export const BATCH_HEADER = "x-anisotropy-batch-person"; // BATCH_HEADER of api/src/anisotropy_api/access.py

/** A call the page made of the API. `body` and `answer` are kept whole up to `KEPT` characters. */
export type Call = { at: number; ms: number; method: string; path: string; status: number; body: string | null; answer: string | null; failed?: string };
export type Said = { who: "customer" | "assistant"; text: string; folded: string; question: boolean; trouble: boolean };
export type Turn = { kind: "open" | "say" | "press"; sent: string; from: number; to: number; still: boolean; path: string; chat: Said[]; notes: string[]; page: string; picture?: string };
/** `stop`: `still`, the page stands still with nothing left to say or press; `time`, the limit; `broke`, the visit itself could not go on (`error`). */
export type Visit = { id: string; person: string; began: string; seconds: number; stop: "still" | "time" | "broke"; error?: string; turns: Turn[]; calls: Call[]; pageErrors: string[] };

export type Site = { origin: string; token: Record<string, string>; headers: Record<string, string>; ai: boolean; minutes: number; pictures: string | null };

const KEPT = 400_000;
/** How long the page must look the same, with nothing at work, before it is taken to have finished. */
const STILL_MS = 5000;
/** A job last heard of longer ago than this is no longer waited for: the page has stopped asking about it. */
const JOB_FORGOTTEN_MS = 45_000;
/** What a customer presses to go on, by the page's own names, the furthest on first. */
const GO_ON = ["reading-confirm", "plan-approve", "plan-next-case", "cad-draft-example", "cad-chat-apply", "proposal-apply", "part-design-apply", "repair-apply", "wing-apply", "cad-apply", "step-apply",
  "part-repair-open", "part-repair-replace-open", "workspace-part-start-draw", "workspace-draft-as-before", "switch-go", "verification-confirm", "cad-draft-fea"];
const ONLY_CHOICE = "[data-testid=workspace-draft] button, [data-testid=workspace-start] .ws-uncarried button";
const PRESSED_AT_MOST = 6;
const START_BOX = "[data-testid=workspace-start] textarea";

/** The chat and the page's own notes as they stand, read in the page (no named function is declared in here: only its text is sent). */
function look(selector: string): { path: string; chat: Said[]; notes: string[]; busy: boolean } {
  const box = [...document.querySelectorAll<HTMLTextAreaElement>(selector)].find((el) => el.offsetParent !== null);
  const root = box?.closest("[data-testid$='chat']") ?? box?.closest("section") ?? document.body;
  const chat: Said[] = [];
  for (const el of root.querySelectorAll<HTMLElement>(".chat-user, .chat-assistant")) {
    if (el.querySelector(".chat-typing") && (el.innerText ?? "").trim().length < 40) continue;
    chat.push({
      who: el.classList.contains("chat-user") ? "customer" : "assistant", text: el.innerText.trim(),
      folded: [...el.querySelectorAll("details")].map((d) => (d.textContent ?? "").replace(/[ \t]+/g, " ").trim()).join("\n"),
      question: !!el.querySelector("[data-testid=plan-question]"), trouble: !!el.querySelector(".chat-problem, [role=alert]"),
    });
  }
  const notes = [...document.querySelectorAll<HTMLElement>("[data-testid=workspace-start] [role=status], [role=alert], [data-testid=reading-card], .rd-card")]
    .filter((el) => el.offsetParent !== null).map((el) => el.innerText.trim()).filter(Boolean);
  const card = [...root.querySelectorAll<HTMLElement>("[data-testid=plan-card]")].at(-1);
  const steps = card?.dataset.state === "approved" ? [...card.querySelectorAll<HTMLElement>("li[data-step]")] : [];
  const busy = !!root.querySelector(".chat-typing") || card?.dataset.state === "approving" || !!document.querySelector("[data-testid=workspace-drafting], .plan-spin")
    || steps.some((li) => !["done", "failed", "skipped"].includes(li.dataset.state ?? ""));
  return { path: location.pathname, chat, notes, busy };
}

/** A file of a job: the API answers it with a link the bucket has signed (the site check's `FILE`, scripts/site-check/run.ts). */
const FILE = /\/v1\/coupon-jobs\/[^/]+\/files\/[^/]+$/;

/** Whether a request to the site's `path` is given headers of ours: every one where the site is signed in to by the service token, the
 * API's alone on a private copy, whose pages need none. */
export const carries = (site: Pick<Site, "token">, path: string): boolean => Object.keys(site.token).length > 0 || path.startsWith("/api/");

/** What a request of a session carries beside what the page sent: the service token on every request, and on the API's the made-up
 * person, the private copy's sign-in and, with the AI off, the word that no model is asked. `apart`: a job's file where the token is
 * sent, which is asked in two steps so that the token goes to the site alone and never on to the bucket its answer links to. */
export function carried(site: Pick<Site, "token" | "headers" | "ai">, person: string, path: string, sent: Record<string, string>): { headers: Record<string, string>; apart: boolean } {
  const api = path.startsWith("/api/"), token = Object.keys(site.token).length > 0;
  return { headers: { ...sent, ...site.token, ...(api ? { ...site.headers, [BATCH_HEADER]: person, ...(site.ai ? {} : MODELS_OFF) } : {}) }, apart: token && FILE.test(path) };
}

/** Asks the site once with the service token, and says why when the token is not taken: the answer's status alone, never the request,
 * whose headers are the token. On anisotropy.dev Access gives a token no cookie (ADR-0114 amendment 6), so no cookie is looked for:
 * every request of the session carries the token, as the site check's do. */
async function signIn(context: BrowserContext, site: Site): Promise<string | null> {
  try {
    const answer = await context.request.get(site.origin + SESSION_PATH, { headers: site.token, maxRedirects: 0, timeout: 30_000 });
    return answer.status() < 300 ? null : `its answer was ${answer.status()}`;
  } catch (error) {
    return /timeout/i.test(String(error)) ? "no answer in 30 s" : "the request failed";
  }
}

export async function visit(browser: Browser, site: Site, problem: Problem, person: string): Promise<Visit> {
  const began = Date.now(), deadline = began + site.minutes * 60_000, at = () => (Date.now() - began) / 1000;
  const out: Visit = { id: problem.id, person, began: new Date(began).toISOString(), seconds: 0, stop: "still", turns: [], calls: [], pageErrors: [] };
  const context = await browser.newContext({ baseURL: site.origin, viewport: { width: 1440, height: 900 } });
  try {
    if (Object.keys(site.token).length) {
      const refused = await signIn(context, site);
      if (refused) throw new Error(`the site did not sign this session in: ${refused}`);
    }
    const page = await context.newPage();
    page.setDefaultTimeout(60_000);
    await page.route((url) => url.origin === site.origin && carries(site, url.pathname), async (route) => {
      try {
        const { headers, apart } = carried(site, person, new URL(route.request().url()).pathname, route.request().headers());
        if (!apart) return await route.continue({ headers });
        const answer = await route.fetch({ headers, maxRedirects: 0 }), link = answer.headers()["location"];
        if (answer.status() !== 307 || !link) return await route.fulfill({ response: answer });
        return await route.fulfill({ response: await context.request.get(link, { headers: { Origin: site.origin } }) });
      } catch {
        await route.abort().catch(() => undefined); // the page closed with a request in flight; its error names the request, so it is dropped
      }
    });

    // every call the page makes of the API, and the jobs it is waiting for
    const sent = new Map<Request, number>(), reading: Promise<void>[] = [], jobs = new Map<string, { state: string; heard: number }>();
    const ours = (request: Request) => { const url = new URL(request.url()); return url.origin === site.origin && url.pathname.startsWith("/api/") ? url : null; };
    page.on("request", (request) => { if (ours(request)) sent.set(request, Date.now()); });
    page.on("response", (response) => {
      const request = response.request(), url = ours(request), from = sent.get(request) ?? Date.now(), ended = Date.now();
      if (!url) return;
      reading.push((async () => {
        const json = (response.headers()["content-type"] ?? "").includes("json");
        const answer = json ? await response.text().catch(() => null) : null;
        sent.delete(request);
        out.calls.push({ at: (from - began) / 1000, ms: ended - from, method: request.method(), path: url.pathname.slice(4) + url.search, status: response.status(),
          body: request.postData()?.slice(0, KEPT) ?? null, answer: answer?.slice(0, KEPT) ?? null });
        if (!answer) return;
        try {
          const job = JSON.parse(answer) as { job_id?: unknown; state?: unknown };
          if (typeof job.job_id === "string" && typeof job.state === "string") jobs.set(job.job_id, { state: job.state, heard: Date.now() });
        } catch { /* cut short, or no job */ }
      })());
    });
    page.on("requestfailed", (request) => {
      const url = ours(request), from = sent.get(request) ?? Date.now();
      sent.delete(request);
      if (url) out.calls.push({ at: (from - began) / 1000, ms: Date.now() - from, method: request.method(), path: url.pathname.slice(4), status: 0, body: null, answer: null, failed: request.failure()?.errorText ?? "failed" });
    });
    page.on("pageerror", (error) => out.pageErrors.push(error.message.slice(0, 500)));

    const working = () => [...sent.keys()].some((r) => r.method() === "POST") ||
      [...jobs.values()].some((job) => ["queued", "running"].includes(job.state) && Date.now() - job.heard < JOB_FORGOTTEN_MS);
    const settle = async (): Promise<boolean> => {
      let last = "", since = Date.now();
      while (Date.now() < deadline) {
        await page.waitForTimeout(500);
        const now = await page.evaluate(look, BOX).catch(() => null); // null: between two pages
        const shape = now ? JSON.stringify(now) : `${Date.now()}`;
        if (shape !== last || now?.busy || working()) { last = shape; since = Date.now(); continue; }
        if (Date.now() - since >= STILL_MS) return true;
      }
      return false;
    };
    const turn = async (kind: Turn["kind"], what: string, from: number): Promise<void> => {
      await page.waitForTimeout(1200);
      const still = await settle(), now = await page.evaluate(look, BOX).catch(() => null);
      const picture = site.pictures ? `${problem.id}-${String(out.turns.length + 1).padStart(2, "0")}.jpg` : undefined;
      if (picture) await page.screenshot({ path: join(site.pictures!, picture), type: "jpeg", quality: 45, timeout: 30_000 }).catch(() => undefined);
      out.turns.push({ kind, sent: what, from, to: at(), still, path: now?.path ?? "", chat: now?.chat ?? [], notes: now?.notes ?? [], page: (await pageText(page).catch(() => "")).slice(0, 60_000), picture });
      if (!still) out.stop = "time";
    };
    const pressed = new Map<string, number>();
    const offered = async (): Promise<string | null> => {
      for (const id of GO_ON) {
        const button = page.locator(`[data-testid=${id}]:not([disabled])`).filter({ visible: true }).last();
        const times = pressed.get(id) ?? 0;
        if (times >= PRESSED_AT_MOST || !(await button.count().catch(() => 0))) continue;
        pressed.set(id, times + 1);
        await button.click({ timeout: 10_000 }).catch(() => undefined);
        return id;
      }
      const choice = page.locator(ONLY_CHOICE).filter({ visible: true });
      if (pressed.has("the only choice") || (await choice.count().catch(() => 0)) !== 1) return null;
      pressed.set("the only choice", 1);
      await choice.first().click({ timeout: 10_000 }).catch(() => undefined);
      return "the only choice";
    };
    const say = async (words: string): Promise<void> => {
      const from = at();
      if (words.startsWith(PRESS)) {
        const name = words.slice(PRESS.length).trim();
        const named = name.startsWith("#") ? page.getByTestId(name.slice(1)).filter({ visible: true }) : page.getByRole("button", { name, exact: true }).or(page.getByRole("link", { name, exact: true })).or(page.getByText(name, { exact: true })).filter({ visible: true });
        await named.first().waitFor({ timeout: 20_000 }).catch(() => { throw new Error(`the page offers no "${name}" to press`); });
        await named.last().click({ timeout: 20_000 });
        return turn("press", name, from);
      }
      const box = page.locator(`${START_BOX}, ${BOX}`).filter({ visible: true }).first();
      await box.waitFor();
      await box.fill(words);
      await box.press("Enter");
      return turn("say", words, from);
    };

    const opened = at();
    await page.goto(`${problem.open ?? "/workspace"}${(problem.open ?? "").includes("?") ? "&" : "?"}testing=on`, { waitUntil: "domcontentloaded" });
    await page.locator(`${START_BOX}, ${BOX}`).filter({ visible: true }).first().waitFor();
    await turn("open", problem.open ?? "/workspace", opened); // words typed before the page has come alive are lost
    const words = [...(problem.statement ? [problem.statement] : []), ...(problem.replies ?? [])];
    let started = !problem.statement;
    while (out.stop === "still") {
      const from = at(), press = started ? await offered() : null;
      if (press) { await turn("press", press, from); continue; }
      const next = words.shift();
      if (next === undefined) break;
      started = true;
      await say(next);
    }
    await Promise.race([Promise.allSettled(reading), new Promise((done) => setTimeout(done, 5000))]);
  } catch (error) {
    out.stop = "broke";
    out.error = (error instanceof Error ? error.message.split("\n")[0] : String(error)).slice(0, 300);
  }
  out.seconds = at();
  await context.close().catch(() => undefined);
  return out;
}

/** The site's own page as it stands for `page`, for the tests of `look` alone. */
export const lookAt = (page: Page) => page.evaluate(look, BOX);
