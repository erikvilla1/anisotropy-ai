/** What a benchmark run reads and writes (ADR-0179), kept apart from the browser so it can be tested alone: a statement's folder read
 * into the messages a customer sends, the API's answers cut to a size a transcript can hold, and the transcript as a person reads it. */
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { basename, join } from "node:path";
import { MAX_MESSAGE } from "../../lib/studio-api";

/** What the chat's message box takes (`maxLength` of every chat's textarea) and what the planner reads of one message
 * (`PlanRequest.ask` in api/src/anisotropy_api/schemas.py): both `MAX_MESSAGE` since ADR-0144 amendment 4. A longer message is cut by
 * the page or refused by the API, as a customer's would be, so a statement longer than that is split into messages; one that fits
 * is sent whole, as a customer pastes it. */
export const BOX_LIMIT = MAX_MESSAGE;
export const PLAN_LIMIT = MAX_MESSAGE;

/** A line alone between two messages of a statement. */
export const SPLIT = /^\s*---\s*$/m;

export type Statement = {
  /** the folder's name, the benchmark's id and title (`B03-pagano-cross-ply-plate`) */
  id: string;
  /** the messages in the order a customer sends them: the statement's parts, then the runner's answers */
  messages: string[];
  /** where the customer starts: the part page when a STEP file comes with the statement, the workspace's start box otherwise */
  page: string;
  /** the STEP file the customer drops on the part page */
  step: { name: string; bytes: Buffer } | null;
  /** a message the planner would not read whole: longer than `PLAN_LIMIT`, said in the summary */
  long: number[];
};

/** A statement's folder (tests/benchmark-statements/<id>/): `statement.md`, its messages split by a line `---`; at most one STEP
 * file; and `run.json` when the customer starts on another page than the start box (`{"page": "/workspace/fea"}`). The runner's
 * answers to questions back follow the statement's messages. A message longer than the box takes is refused here, before anything is
 * started. */
export function readStatement(folder: string, replies: readonly string[] = []): Statement {
  const text = readFileSync(join(folder, "statement.md"), "utf-8").replace(/\r\n/g, "\n");
  const parts = text.split(SPLIT).map((part) => part.trim()).filter(Boolean);
  if (parts.length === 0) throw new Error(`${folder}/statement.md has no message`);
  const steps = readdirSync(folder).filter((name) => /\.(step|stp)$/i.test(name));
  if (steps.length > 1) throw new Error(`${folder} has ${steps.length} STEP files; a statement comes with one at most`);
  const step = steps.length ? { name: steps[0], bytes: readFileSync(join(folder, steps[0])) } : null;
  const settings = existsSync(join(folder, "run.json")) ? JSON.parse(readFileSync(join(folder, "run.json"), "utf-8")) as { page?: unknown } : {};
  if (settings.page !== undefined && (typeof settings.page !== "string" || !settings.page.startsWith("/workspace"))) {
    throw new Error(`${folder}/run.json: page is a path of the workspace, such as /workspace/fea`);
  }
  // where a customer starts on the site: the part page (the start box's "Bring a part" link) with a STEP file, else the start box
  const page = typeof settings.page === "string" ? settings.page : step ? "/workspace/part" : "/workspace";
  const messages = [...parts, ...replies.map((reply) => reply.trim()).filter(Boolean)];
  messages.forEach((message, i) => {
    if ([...message].length > BOX_LIMIT) {
      throw new Error(`message ${i + 1} of ${basename(folder)} has ${[...message].length} characters and the chat's box takes ${BOX_LIMIT}: `
        + "split statement.md with a line --- where a customer would send the next message");
    }
  });
  return { id: basename(folder), messages, page, step, long: messages.flatMap((m, i) => ([...m].length > PLAN_LIMIT ? [i + 1] : [])) };
}

/** The runner's answers as the workflow passes them: a JSON list of strings, or nothing. */
export function readReplies(raw: string | undefined): string[] {
  if (!raw?.trim()) return [];
  const parsed: unknown = JSON.parse(raw);
  if (!Array.isArray(parsed) || !parsed.every((r) => typeof r === "string")) throw new Error("replies is a JSON list of strings");
  return parsed as string[];
}

/** A value of the API cut to what a transcript keeps: a string longer than `chars` (a STEP file's text, a drawing) becomes its length
 * and SHA-256, a list longer than `items` keeps its first `items` and says how many it had. Numbers, words and the plan's steps stay. */
export function trimmed(value: unknown, chars = 4000, items = 400): unknown {
  if (typeof value === "string") {
    return value.length <= chars ? value : `<${value.length} characters, sha256 ${createHash("sha256").update(value).digest("hex").slice(0, 16)}>`;
  }
  if (Array.isArray(value)) {
    const kept = value.slice(0, items).map((v) => trimmed(v, chars, items));
    return value.length <= items ? kept : [...kept, `<${value.length - items} more of ${value.length}>`];
  }
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, trimmed(v, chars, items)]));
  }
  return value;
}

/** One message of the chat as the page shows it: who wrote it, its text, what is folded under "Details", and its plan card. */
export type ChatItem = { who: "customer" | "assistant"; text: string; folded: string; plan: PlanCard | null };
export type PlanCard = { stage: string; heading: string; steps: { tool: string; role: string; state: string; line: string }[];
  question: string | null; reason: string | null };

/** One turn of the run: the STEP file dropped (its name in `sent`), a message typed into the workspace's start box or sent in a chat, or
 * an approval pressed, and what the chat (or, on the start page, what is said under its box) and the page showed once it stood still. */
export type Turn = { n: number; kind: "file" | "start" | "message" | "approve"; sent: string; seconds: number; timedOut: boolean; page: string; chat: ChatItem[];
  outside: string; screenshot: string | null };

export type Transcript = { statement: string; commit: string; started: string; ended: string; stop: string; turns: Turn[] };

/** The transcript as a person reads it: each turn with the chat's new messages, plan cards with their steps, and the page's text. */
export function markdown(t: Transcript): string {
  const out = [`# ${t.statement}`, "", `Commit ${t.commit}; started ${t.started}, ended ${t.ended}. Stopped: ${t.stop}.`, ""];
  let before: ChatItem[] = [];
  for (const turn of t.turns) {
    const what = { file: `File dropped: ${turn.sent}`, start: "Typed in the start box", message: "Message sent", approve: "Approve pressed" }[turn.kind];
    out.push(`## ${turn.n}. ${what} (${turn.seconds.toFixed(0)} s${turn.timedOut ? ", timed out" : ""}, ${turn.page})`, "");
    if (turn.kind === "message" || turn.kind === "start") out.push(...turn.sent.split("\n").map((line) => `> ${line}`), "");
    // what the chat shows that it did not show after the turn before: new messages, and a plan card that has moved on since
    const changed = turn.chat.filter((item, i) => JSON.stringify(item) !== JSON.stringify(before[i]));
    before = turn.chat;
    for (const item of changed) {
      if (item.who === "customer") continue;
      out.push(item.text.trim(), "");
      if (item.folded.trim()) out.push("Details:", "", item.folded.trim(), "");
      if (item.plan) {
        out.push(`Plan card (${item.plan.stage}): ${item.plan.heading}`);
        for (const step of item.plan.steps) out.push(`- [${step.state}] ${step.role}: ${step.line}`);
        if (item.plan.question) out.push(`- Question: ${item.plan.question}`);
        if (item.plan.reason) out.push(`- Reason: ${item.plan.reason}`);
        out.push("");
      }
    }
    if (turn.screenshot) out.push(`Screenshot: ${turn.screenshot}`, "");
  }
  const last = t.turns.at(-1);
  if (last?.outside.trim()) out.push("## The page outside the chat at the end", "", last.outside.trim(), "");
  return out.join("\n");
}
