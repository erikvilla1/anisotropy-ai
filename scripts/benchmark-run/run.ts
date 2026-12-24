/** A benchmark's frozen problem statement given to the product's own AI (ADR-0179): the page and the API built at one commit, a real
 * browser, and the statement typed into the chat as a customer types it, with the STEP file dropped on the part page when one comes
 * with it. A plan the AI proposes is approved exactly as proposed, as a customer approves it, and every approval is a turn of the
 * transcript; nothing is edited, set aside or typed that the statement and the runner's answers do not say. The run stops when the
 * messages are sent and the page stands still, when the AI asks back (the runner answers in the next run's replies), or at its limits.
 * Nothing here judges: the runner compares the transcript with the private reference values outside the repository.
 *
 *   npx tsx scripts/benchmark-run/run.ts --statement tests/benchmark-statements/<id> [--replies '["the runner's answer", ...]']
 *     [--site http://127.0.0.1:3001] [--api http://127.0.0.1:8000] [--out benchmark-out] [--commit <sha>] [--minutes 240]
 *     [--approvals 12]
 *
 * It writes into --out: transcript.json and transcript.md (each turn: what was sent or pressed, the chat and the page as they then
 * stood), network.jsonl (every request the page made of the API with its answer, long strings and lists cut, so every tool call and
 * job the AI started is there), screens/*.jpg, and summary.json, which holds counts and times only: the workflow prints it in the
 * clear and the rest encrypted (.github/workflows/benchmark-run.yml). */
import { appendFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { chromium, type Page, type Response } from "@playwright/test";
import { ask, BOX, pageText } from "../site-check/chat";
import { markdown, readReplies, readStatement, trimmed, type ChatItem, type Transcript, type Turn } from "./transcript";

type Args = { statement: string; replies: string[]; site: string; api: string; out: string; commit: string; minutes: number; approvals: number };

function args(argv: string[]): Args {
  const get = (name: string, fallback: string) => { const i = argv.indexOf(`--${name}`); return i >= 0 && argv[i + 1] !== undefined ? argv[i + 1] : fallback; };
  const statement = get("statement", "");
  if (!statement) throw new Error("--statement names a folder of tests/benchmark-statements");
  const minutes = Number(get("minutes", "240"));
  const approvals = Number(get("approvals", "12"));
  if (!(minutes > 0) || !Number.isInteger(approvals) || approvals < 0) throw new Error("--minutes is a time in minutes and --approvals a whole number");
  return { statement, replies: readReplies(get("replies", process.env.REPLIES ?? "")), site: get("site", "http://127.0.0.1:3001").replace(/\/$/, ""),
    api: get("api", "http://127.0.0.1:8000").replace(/\/$/, ""), out: get("out", "benchmark-out"), commit: get("commit", "unknown"), minutes, approvals };
}

/** The chat as the page shows it now, every message in order, read from the chat's own elements (`.chat-user`, `.chat-assistant`, the
 * plan card's data attributes; ADR-0138, ADR-0144). No named function is declared in here: the page runs this function's text alone. */
function chatNow(selector: string): { items: ChatItem[]; typing: boolean; approving: boolean } {
  const box = [...document.querySelectorAll<HTMLTextAreaElement>(selector)].find((el) => el.offsetParent !== null);
  const root = box?.closest("[data-testid$='chat']") ?? box?.closest("section") ?? document.body;
  const items: ChatItem[] = [];
  for (const el of root.querySelectorAll<HTMLElement>(".chat-user, .chat-assistant")) {
    const folded: string[] = [];
    for (const d of el.querySelectorAll("details")) folded.push((d.textContent ?? "").replace(/[ \t]+/g, " ").trim());
    const card = [...el.querySelectorAll<HTMLElement>("[data-testid=plan-card]")].at(-1);
    items.push({
      who: el.classList.contains("chat-user") ? "customer" : "assistant",
      text: el.innerText.trim(),
      folded: folded.join("\n"),
      plan: card ? {
        stage: card.dataset.state ?? "", heading: card.querySelector("h4")?.textContent?.trim() ?? "",
        steps: [...card.querySelectorAll<HTMLElement>("li[data-step]")].map((li) => ({ tool: li.dataset.tool ?? "", role: li.dataset.role ?? "",
          state: li.dataset.state ?? "", line: li.querySelector(".plan-line")?.textContent?.trim() ?? "" })),
        question: card.querySelector("[data-testid=plan-question]")?.textContent?.trim() ?? null,
        reason: card.querySelector("[data-testid=plan-reason]")?.textContent?.trim() ?? null,
      } : null,
    });
  }
  return { items, typing: !!root.querySelector(".chat-typing"), approving: !!root.querySelector("[data-testid=plan-card][data-state=approving]") };
}

const ENDED = new Set(["done", "failed", "skipped"]);

/** Whether every approved plan on the chat has ended, each step done, failed or skipped. */
function plansEnded(items: ChatItem[]): boolean {
  return items.every((item) => !item.plan || item.plan.stage !== "approved" || item.plan.steps.every((step) => ENDED.has(step.state)));
}

/** Waits after an approval until the page stands still: nothing typing or approving, every approved plan ended, and the chat the same
 * for `still` ms; a solve of minutes is waited for in real time. `timedOut` when it did not stand still within `limit` ms. */
async function settle(page: Page, limit: number, still = 5000): Promise<{ seconds: number; timedOut: boolean }> {
  const started = Date.now();
  let last = "";
  let since = Date.now();
  while (Date.now() - started < limit) {
    await page.waitForTimeout(1000);
    let now: ReturnType<typeof chatNow>;
    try {
      now = await page.evaluate(chatNow, BOX);
    } catch {
      continue; // the page is between two states
    }
    const shape = JSON.stringify(now);
    if (shape !== last) { last = shape; since = Date.now(); continue; }
    if (!now.typing && !now.approving && plansEnded(now.items) && Date.now() - since >= still) {
      return { seconds: (since - started) / 1000, timedOut: false };
    }
  }
  return { seconds: (Date.now() - started) / 1000, timedOut: true };
}

/** The Approve button of a plan the AI has just proposed, when the chat shows one. */
async function approveButton(page: Page) {
  const button = page.locator("[data-testid=plan-approve]:not([disabled])").filter({ visible: true }).last();
  return (await button.count()) ? button : null;
}

/** The opening chat's box (ADR-0124 amendment 4, `components/workspace/opening.tsx`), where a customer with no file begins on the live site. */
const START = "[data-testid=workspace-start] textarea";
type Started = { seconds: number; timedOut: boolean; outcome: "opened" | "answered" | "question" | "refused" | "pick" | "stuck" };
/** Why the run stops at the start box, for each outcome it does not go on from. */
const START_STOPS = {
  refused: "the start box made no first draft and said why under it: name the page to start on in run.json",
  pick: "the start box asked which section should take the message: name the page to start on in run.json",
  stuck: "the start box did not answer within the time",
};

/** The work's model where the page shows its conversation: the pressed view is Chat, and the page's own is the one its address names. */
async function showModel(page: Page): Promise<void> {
  if (new URL(page.url()).searchParams.get("view") !== "chat") return;
  const path = new URL(page.url()).pathname;
  await page.getByTestId(path === "/workspace/part" ? "view-both" : path.startsWith("/workspace/cad") ? "view-cad" : "view-fea").click();
}

/** A message typed into the start box as a customer types it, and what the box did with it: another page opened with the message carried
 * (that page's chat answers it there, waited for until the page stands still); a question asked back, or why no first draft was made,
 * said under the box; the sections offered when the message names none, a choice the runner never makes; or a question answered in the chat itself. The work
 * opens as the same conversation (`?view=chat`): its model is shown then, by the button a customer presses, so the results and the screens
 * read as on the page. */
async function startWith(page: Page, text: string, limit: number): Promise<Started> {
  const started = Date.now();
  const left = () => Math.max(1000, limit - (Date.now() - started));
  const done = (outcome: Started["outcome"], timedOut = false): Started => ({ seconds: (Date.now() - started) / 1000, timedOut, outcome });
  const answers = page.locator("[data-testid=workspace-start] :is([data-testid=fea-start-answer], [data-testid=fea-start-private])");
  const before = await answers.count();
  const box = page.locator(START).filter({ visible: true }).first();
  await box.fill(text);
  await box.press("Enter");
  while (Date.now() - started < limit) {
    await page.waitForTimeout(500);
    if (new URL(page.url()).pathname !== "/workspace") {
      await page.waitForLoadState("domcontentloaded").catch(() => undefined);
      // the page opened sends the message it carried: its chat box, then a first message in its chat, then the page standing still
      await page.locator(BOX).filter({ visible: true }).first().waitFor({ timeout: Math.min(120_000, left()) }).catch(() => undefined);
      await page.locator(".chat-user, .chat-assistant").first().waitFor({ timeout: Math.min(60_000, left()) }).catch(() => undefined);
      const { timedOut } = await settle(page, left());
      await showModel(page);
      return done("opened", timedOut);
    }
    if (await page.getByTestId("workspace-drafting").count()) continue;
    const draft = page.getByTestId("workspace-draft");
    if (await draft.count()) return done((await draft.getAttribute("data-state")) === "question" ? "question" : "refused");
    if (await page.getByTestId("workspace-pick").count()) return done("pick");
    if ((await answers.count()) > before) return done("answered");
  }
  return done("stuck", true);
}

/** What the opening chat said last (an answer, a question back, why no draft was made, the sections offered), as the items of its turn. */
async function startSaid(page: Page): Promise<ChatItem[]> {
  const said = await page.locator("[data-testid=workspace-start] .chat-assistant").allInnerTexts().catch(() => [] as string[]);
  return said.slice(-1).map((text) => text.trim()).filter(Boolean).map((text) => ({ who: "assistant" as const, text, folded: "", plan: null }));
}

async function main(): Promise<void> {
  const a = args(process.argv.slice(2));
  const statement = readStatement(a.statement, a.replies);
  const deadline = Date.now() + a.minutes * 60_000;
  mkdirSync(join(a.out, "screens"), { recursive: true });
  const network = join(a.out, "network.jsonl");
  writeFileSync(network, "");
  const transcript: Transcript = { statement: statement.id, commit: a.commit, started: new Date().toISOString(), ended: "", stop: "", turns: [] };
  // the runner's own Google Chrome on GitHub (BROWSER_CHANNEL=chrome, as the worker-run job uses), or a browser named by its path
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || undefined, executablePath: process.env.BROWSER_PATH || undefined });
  const context = await browser.newContext({ baseURL: a.site, viewport: { width: 1600, height: 1000 } });
  const page = await context.newPage();
  // every answer of the API to the page, in order: the plans, their steps (the AI's tool calls), the jobs and their results
  const pending: Promise<void>[] = [];
  page.on("response", (response: Response) => {
    if (!response.url().startsWith(a.api)) return;
    pending.push((async () => {
      const request = response.request();
      let body: unknown = null;
      let answer: unknown = null;
      try { body = request.postData() ? JSON.parse(request.postData()!) : null; } catch { body = "<not JSON>"; }
      try { answer = (response.headers()["content-type"] ?? "").includes("json") ? await response.json() : `<${response.headers()["content-type"] ?? "no type"}>`; } catch { answer = "<not read>"; }
      appendFileSync(network, JSON.stringify({ at: new Date().toISOString(), method: request.method(), path: response.url().slice(a.api.length),
        status: response.status(), request: trimmed(body), response: trimmed(answer) }) + "\n");
    })());
  });
  const turn = async (kind: Turn["kind"], sent: string, seconds: number, timedOut: boolean) => {
    const n = transcript.turns.length + 1;
    const shot = join("screens", `${String(n).padStart(2, "0")}-${kind}.jpg`);
    const screenshot = await page.screenshot({ path: join(a.out, shot), type: "jpeg", quality: 60 }).then(() => shot, () => null);
    const path = new URL(page.url()).pathname;
    const now = path === "/workspace" ? { items: await startSaid(page) } : await page.evaluate(chatNow, BOX).catch(() => ({ items: [] as ChatItem[] }));
    transcript.turns.push({ n, kind, sent, seconds, timedOut, page: path, chat: now.items,
      outside: await pageText(page).catch(() => ""), screenshot });
    console.log(`turn ${n}: ${kind}, ${seconds.toFixed(0)} s${timedOut ? ", timed out" : ""}`);
  };

  let approvals = 0;
  /** Approve pressed on each plan the AI proposes, exactly as proposed, until none is offered; false when a limit stopped the run. */
  const approveAll = async (): Promise<boolean> => {
    for (let button = await approveButton(page); button; button = await approveButton(page)) {
      if (approvals >= a.approvals) { transcript.stop = "the run's limit of approvals"; return false; }
      if (Date.now() > deadline) { transcript.stop = "the run's time limit"; return false; }
      await button.click();
      approvals += 1;
      const settled = await settle(page, deadline - Date.now());
      await turn("approve", "", settled.seconds, settled.timedOut);
    }
    return true;
  };
  try {
    await page.goto(statement.page, { waitUntil: "domcontentloaded" });
    if (statement.step) {
      // the file dropped, then the walls read before the customer writes, as a customer waits for the part to show
      await page.getByTestId("part-file-input").waitFor({ state: "attached", timeout: 120_000 });
      const dropped = Date.now();
      await page.getByTestId("part-file-input").setInputFiles({ name: statement.step.name, mimeType: "application/step", buffer: statement.step.bytes });
      await page.locator("[data-testid=part-read], [data-testid=part-problem]").first().waitFor({ timeout: 10 * 60_000 });
      await turn("file", statement.step.name, (Date.now() - dropped) / 1000, false);
      if (await page.getByTestId("part-problem").count()) throw new Error("the part's file was not read: the page's words are in the transcript");
    }
    const going = "every message sent and the page standing still";
    transcript.stop = going;
    let messages = statement.messages;
    if (new URL(statement.page, a.site).pathname === "/workspace") {
      // the start box: each message typed there until one opens a page, a question it asks back answered there by the next message
      await page.locator(START).filter({ visible: true }).first().waitFor({ timeout: 300_000 });
      for (let opened = false; !opened && messages.length && transcript.stop === going;) {
        if (Date.now() > deadline) { transcript.stop = "the run's time limit"; break; }
        const [message, ...rest] = messages;
        messages = rest;
        const started = await startWith(page, message, Math.min(15 * 60_000, deadline - Date.now()));
        await turn("start", message, started.seconds, started.timedOut);
        if (started.outcome === "opened") { opened = true; await approveAll(); } // the plan the opened page made of the message it carried
        else if (started.outcome === "answered") continue; // the next message is typed there too
        else if (started.outcome === "question") { if (!messages.length) transcript.stop = "a question back: answer it in the next run's replies"; }
        else transcript.stop = START_STOPS[started.outcome];
      }
    }
    if (transcript.stop === going && messages.length) await page.locator(BOX).filter({ visible: true }).first().waitFor({ timeout: 300_000 });
    for (const message of transcript.stop === going ? messages : []) {
      if (Date.now() > deadline) { transcript.stop = "the run's time limit"; break; }
      const answer = await ask(page, message, Math.min(15 * 60_000, deadline - Date.now()));
      await turn("message", message, answer.seconds, answer.timedOut);
      if (!(await approveAll())) break;
    }
    const last = transcript.turns.at(-1)?.chat.filter((item) => item.who === "assistant").at(-1);
    if (transcript.stop === "every message sent and the page standing still" && last?.plan?.stage === "question") {
      transcript.stop = "a question back: answer it in the next run's replies";
    }
  } catch (error) {
    transcript.stop = `the run could not go on: ${error instanceof Error ? error.message.split("\n")[0] : String(error)}`;
    await turn("message", "", 0, true).catch(() => undefined);
  } finally {
    await Promise.allSettled(pending);
    transcript.ended = new Date().toISOString();
    writeFileSync(join(a.out, "transcript.json"), JSON.stringify(transcript, null, 1));
    writeFileSync(join(a.out, "transcript.md"), markdown(transcript));
    // in the clear in the log: counts and times only, never a word or number the AI wrote
    const summary = { statement: statement.id, commit: a.commit, messages: statement.messages.length, sent: transcript.turns.filter((t) => t.kind === "message" || t.kind === "start").length,
      approvals, turns: transcript.turns.length, timedOut: transcript.turns.filter((t) => t.timedOut).length, longMessages: statement.long,
      stop: transcript.stop.startsWith("the run could not go on") ? "the run could not go on (the reason is in the transcript)" : transcript.stop,
      started: transcript.started, ended: transcript.ended };
    writeFileSync(join(a.out, "summary.json"), JSON.stringify(summary, null, 1));
    console.log(JSON.stringify(summary));
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error instanceof Error ? error.message : error);
  process.exit(1);
});
