/** What became of one problem (ADR-0241), read from its visit alone: right, wrong, asked back or crashed, and the step it stopped at.
 * Pure, so it is tested without a browser. A value is compared with what the page shows, since that is what a customer reads. */
import type { Expected, Problem } from "./problem";
import type { Call, Turn, Visit } from "./visit";

/** `answered`: the problem names no value to compare, so an answer is only said to have come. */
export type Mark = "right" | "wrong" | "asked back" | "crashed" | "answered";
/** Where a problem stopped, in the order a customer's work goes. */
export type Step = "opening the page" | "reading the problem" | "checking the setup" | "waiting for a solver" | "solving" | "the answer";
export type Judged = {
  id: string; kind: string | null; mark: Mark; step: Step | null;
  /** what went wrong in one line, as the page or the site said it */
  why: string | null;
  /** what is reported whatever the mark: the AI's rate limit, a repair cut off by its time, a long wait */
  notes: string[];
  seconds: number; waited: number | null; solves: number; picture: string | null;
};

/** A longer wait for a solver than this is reported: the pass mark of a set of 20. */
export const WAIT_REPORTED_S = 60;

type Job = { id: string; asked: number; taken: number | null; state: string; message: string | null };

/** The jobs the page started, with when each was asked for and when it was first seen taken up by a solver. */
export function jobsOf(calls: readonly Call[]): Job[] {
  const jobs = new Map<string, Job>();
  for (const call of [...calls].sort((a, b) => a.at - b.at)) {
    if (!call.answer?.startsWith("{") || !call.answer.includes('"job_id"')) continue;
    const read = parsed(call.answer);
    if (typeof read?.job_id !== "string" || typeof read.state !== "string") continue;
    const seen = call.at + call.ms / 1000;
    const job = jobs.get(read.job_id) ?? { id: read.job_id, asked: call.at, taken: null, state: "", message: null };
    if (read.state !== "queued" && job.taken === null) job.taken = seen;
    jobs.set(read.job_id, { ...job, state: read.state, message: typeof read.message === "string" ? read.message : null });
  }
  return [...jobs.values()];
}

function parsed(text: string): Record<string, unknown> | null {
  try { const read: unknown = JSON.parse(text); return read && typeof read === "object" ? read as Record<string, unknown> : null; } catch { return null; }
}

const NUMBER = /[-−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?/g;
const AFTER = 140, BEFORE = 50;

/** The numbers of a text, each with where it stands and what is written right after it. */
function numbers(text: string): { value: number; at: number; end: number; tail: string }[] {
  return [...text.matchAll(NUMBER)].map((m) => ({ value: Number(m[0].replace(/,/g, "").replace("−", "-")), at: m.index, end: m.index + m[0].length,
    tail: text.slice(m.index + m[0].length, m.index + m[0].length + 16).trimStart() }));
}
const written = (tail: string, unit: string) => tail.startsWith(unit) && !/^[A-Za-z0-9/²³·]/.test(tail.slice(unit.length));

/** Whether the text shows the value, and the nearest number of its unit it shows in its place. */
export function shows(text: string, expected: Expected): { met: boolean; instead: number | null } {
  const slack = Math.abs(expected.value) * (expected.within ?? 1) / 100 + 1e-12;
  const fits = numbers(text).filter((n) => !expected.unit || written(n.tail, expected.unit));
  let within = fits;
  if (expected.near) {
    const low = text.toLowerCase(), words = expected.near.toLowerCase(), places: number[] = [];
    for (let at = low.indexOf(words); at >= 0; at = low.indexOf(words, at + 1)) places.push(at);
    within = fits.filter((n) => places.some((at) => (n.at >= at + words.length && n.at <= at + words.length + AFTER) || (n.end <= at && n.end >= at - BEFORE)));
  }
  if (within.some((n) => Math.abs(n.value - expected.value) <= slack)) return { met: true, instead: null };
  const nearest = [...within].sort((a, b) => Math.abs(a.value - expected.value) - Math.abs(b.value - expected.value))[0];
  return { met: false, instead: nearest?.value ?? null };
}

const said = (e: Expected) => `${e.near ? `${e.near} ` : ""}${e.value}${e.unit ? ` ${e.unit}` : ""}`;
const line = (words: string | null | undefined, most = 220) => (words ?? "").split("\n").map((l) => l.trim()).filter(Boolean).slice(0, 2).join(" · ").slice(0, most);

/** What the page asks the customer for as it stands, or null: a question of the plan's, a field to fill, or the start page still choosing. */
export function askedBack(turn: Turn | undefined): string | null {
  if (!turn) return null;
  const last = turn.chat.at(-1);
  if (last?.who === "assistant") {
    if (last.question) return line(last.text);
    if (/^\d+ things? to fix before running/.test(last.text)) return line(last.text.replace(/\n+\d+ of \d+ checks passed\.?/, ""));
    if (last.text.split("\n")[0].trim().endsWith("?")) return line(last.text);
  }
  if (turn.path.replace(/\/$/, "") === "/workspace" && turn.kind !== "open") return line(turn.notes[0]) || "the start page stands as it was";
  return null;
}

/** The page saying it could not read or work what it was given, in its own words, or null. */
export function notRead(turn: Turn | undefined): string | null {
  const last = turn?.chat.at(-1);
  return last?.who === "assistant" && /^(not read\b|not a question i can\b|not worked\b|nothing was worked\b)/i.test(last.text) ? line(last.text) : null;
}

/** The site's own failures among the calls: an answer of 500 or more, or none at all. A 4xx is a refusal in words, and is not one. */
function broken(calls: readonly Call[]): Call | undefined {
  return calls.find((c) => c.status >= 500 || (c.failed !== undefined && !/ABORTED/.test(c.failed)));
}

const LIMITED = /rate limited|rate_limit|overloaded/i;
/** A solve of a repair that stopped at its time (nine minutes on a solver): the page's words (lib/repair.ts), or its report's. */
const OUT_OF_TIME = /reached the time it is given/i;
const CAPPED = /day's limit of|have spent the day's/i;

export function judge(problem: Problem, visit: Visit): Judged {
  const jobs = jobsOf(visit.calls), last = visit.turns.at(-1), wrote = visit.turns.some((t) => t.kind !== "open");
  const now = (visit.began ? visit.seconds : 0);
  const waits = jobs.map((j) => (j.taken ?? now) - j.asked), waited = waits.length ? Math.max(...waits) : null;
  const answers = visit.calls.map((c) => c.answer ?? "");
  const notes: string[] = [];
  const limited = answers.filter((a) => LIMITED.test(a)).length;
  if (limited) notes.push(`The AI's rate limit was met ${limited} ${limited === 1 ? "time" : "times"}`);
  if (answers.some((a) => CAPPED.test(a))) notes.push("The day's limit on the AI was reached, so the site read with its own patterns");
  if (waited !== null && waited > WAIT_REPORTED_S) notes.push(`It waited ${Math.round(waited)} s for a solver`);
  if (visit.pageErrors.length) notes.push(`The page reported an error of its own: ${visit.pageErrors[0].slice(0, 160)}`);

  const text = [...visit.turns.flatMap((t) => t.chat.filter((c) => c.who === "assistant").map((c) => `${c.text}\n${c.folded}`)).slice(-40), last?.page ?? "", ...(last?.notes ?? [])].join("\n");
  if (OUT_OF_TIME.test(text) || answers.some((a) => /"ended": ?"time"/.test(a))) notes.push("A solve reached the time it is given and answered with what it had found by then");
  const misses = (problem.expect ?? []).map((e) => ({ e, ...shows(text, e) })).filter((e) => !e.met);
  const finish = (mark: Mark, step: Step | null, why: string | null): Judged => ({ id: problem.id, kind: problem.kind ?? null, mark, step, why, notes, seconds: visit.seconds,
    waited, solves: jobs.length, picture: last?.picture ?? null });

  const open = jobs.find((j) => j.state === "queued") ?? jobs.find((j) => j.state === "running"), ended = jobs.at(-1);
  const reached = (): Step => {
    if (!wrote) return "opening the page";
    if (open) return open.state === "queued" ? "waiting for a solver" : "solving";
    if (jobs.length) return ended?.state === "done" ? "the answer" : "solving";
    return visit.calls.some((c) => c.method === "POST" && /\/check(s)?$/.test(c.path)) ? "checking the setup" : "reading the problem";
  };
  if (problem.expect?.length && misses.length === 0) return finish("right", null, null);
  if (visit.stop === "broke") return finish("crashed", reached(), visit.error ?? "the visit broke off");
  if (visit.stop === "time") return finish("crashed", reached(), `It did not finish in the ${Math.round(visit.seconds / 60)} minutes it was given`);
  if (ended && !["done", "queued", "running"].includes(ended.state)) return finish("crashed", "solving", line(ended.message) || `the solve ended ${ended.state}`);
  const failed = broken(visit.calls);
  if (failed) return finish("crashed", reached(), `${failed.method} ${failed.path.split("?")[0]} answered ${failed.status || failed.failed}`);
  const asked = askedBack(last);
  if (asked) return finish("asked back", visit.calls.some((c) => /\/check$/.test(c.path)) ? "checking the setup" : "reading the problem", asked);
  const unread = notRead(last);
  if (unread) return finish("wrong", "reading the problem", unread);
  if (misses.length) {
    const { e, instead } = misses[0];
    const trouble = last?.chat.at(-1)?.trouble ? ` The page said: ${line(last.chat.at(-1)?.text)}` : "";
    return finish("wrong", jobs.length || instead !== null || last?.chat.some((c) => c.who === "assistant") ? "the answer" : reached(), `${instead === null ? `it shows no ${said(e)}` : `it shows ${instead} for ${said(e)}`}${misses.length > 1 ? `, and ${misses.length - 1} more` : ""}.${trouble}`);
  }
  return finish("answered", null, null);
}
