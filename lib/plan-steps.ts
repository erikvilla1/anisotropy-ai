/**
 * A plan's steps as the page shows them while it runs (ADR-0144): the server applies the changes, checks the setup and starts the run at
 * approval; the page follows the run and carries the last two steps, the QA and the answer. Each step's state is read from what the page
 * holds: the approval, the job as it is polled, the QA reading and the answer. Pure, so `tests/plan-steps.test.ts` holds it.
 */
import { EDGE_NORMAL } from "./plate-edits";
import { VALUE_HOWS, type JobStatus, type Plan, type PlanRole, type PlanRunCard, type PlanStep, type StepState } from "./studio-api";
import { runHeadline, runProblem } from "./studio-copy";
import type { QaReading } from "./plan-qa";

/** The steps the page carries and reports (`reportPlanStep`); every other step is the server's. */
export const PAGE_TOOLS = new Set(["qa", "answer"]);
const SOLVER_TOOLS = new Set(["check", "run"]);
const ENDED = new Set<StepState>(["done", "failed", "skipped"]);

/** An answer step as the page holds it: under way, given (its first line) or not given. */
export type AnswerProgress = { state: "running" | "done" | "failed"; line: string | null };
/** What the page holds of a plan's run: whether the approval came back, the job it started as last polled, the QA once read, and the
 * answers. A plan may have several answer steps: `answers` holds each by its step's number; `answer` is the first answer step's, for a
 * caller that holds one, and no other answer step ever takes its words. */
export type PlanProgress = {
  approved: boolean;
  job: Pick<JobStatus, "state" | "stage" | "message" | "result" | "documents" | "outputs"> | null;
  qa: QaReading | null;
  answer: AnswerProgress | null;
  answers?: Record<number, AnswerProgress>;
};
export type StepView = { n: number; role: PlanRole; tool: string; line: string; state: StepState; note: string | null };

function stateOf(step: PlanStep, plan: Plan, p: PlanProgress, before: Map<string, StepState>): { state: StepState; note: string | null } {
  const server = { state: step.state, note: step.note };
  if (!p.approved) return { state: step.state === "planned" ? "planned" : step.state, note: step.note };
  if (!SOLVER_TOOLS.has(step.tool) && !PAGE_TOOLS.has(step.tool)) return step.state === "failed" || step.state === "skipped" ? server : { state: "done", note: step.note };
  const job = p.job;
  if (step.tool === "check") {
    if (ENDED.has(step.state)) return server;
    return job ? { state: "done", note: null } : plan.state === "stopped" ? { state: "failed", note: step.note } : { state: "running", note: null };
  }
  if (step.tool === "run") {
    if (!job) return ENDED.has(step.state) ? server : plan.state === "stopped" ? { state: "skipped", note: step.note } : { state: "planned", note: null };
    if (job.state === "queued" || job.state === "running") return { state: "running", note: runHeadline(job) };
    if (job.state === "done") return { state: "done", note: null };
    return { state: "failed", note: runProblem(job) };
  }
  const ran = before.get("run");
  const stopped = ran === "failed" || ran === "skipped" || (ran === undefined && plan.state === "stopped");
  if (step.tool === "qa") {
    if (stopped) return { state: "skipped", note: null };
    if (!p.qa) return { state: ran === "done" ? "running" : "planned", note: null };
    return { state: p.qa.verdict === "stop" ? "failed" : "done", note: p.qa.headline };
  }
  // an answer: given only on a result the QA let through, each answer step its own; one that was not given stops no other, since each
  // reads the same result on its own (ADR-0144 amendment 15)
  if (stopped || before.get("qa") === "failed" || before.get("qa") === "skipped") return { state: "skipped", note: null };
  const mine = p.answers ? p.answers[step.n] ?? null : before.get("answer") === undefined ? p.answer : null;
  if (!mine) return { state: "planned", note: null };
  return { state: mine.state, note: mine.line };
}

/** Every step with its state as the run goes, in the plan's order. */
export function stepViews(plan: Plan, progress: PlanProgress): StepView[] {
  const before = new Map<string, StepState>();
  return plan.steps.map((step) => {
    const { state, note } = stateOf(step, plan, progress, before);
    before.set(step.tool, state);
    return { n: step.n, role: step.role, tool: step.tool, line: step.line, state, note };
  });
}

/** The answer steps to ask now, by their numbers in the plan's order: every one that has not started, once the QA let the result
 * through; none before. So a plan's answers are asked all at once, each once, whether or not another was given (ADR-0144 amendment
 * 15): each is its own question of the same result, and asked one after the other they waited on each other for nothing. */
export function answersDue(views: StepView[]): number[] {
  const qa = views.find((v) => v.tool === "qa");
  if (qa && qa.state !== "done") return [];
  return views.filter((v) => v.tool === "answer" && v.state === "planned").map((v) => v.n);
}

/** Whether every step has ended, and how many are done: the card's count ("4 of 6 done"). */
export function planCount(views: StepView[]): { done: number; of: number; ended: boolean } {
  return { done: views.filter((v) => v.state === "done").length, of: views.length, ended: views.every((v) => ENDED.has(v.state)) };
}

/** The steps the page carries that have changed since last reported, with what to report: each once it ends, the answer also when it starts. */
export function stepsToReport(views: StepView[], reported: Record<number, StepState>): { n: number; state: StepState; note: string | null }[] {
  return views.filter((v) => PAGE_TOOLS.has(v.tool) && v.state !== "planned" && reported[v.n] !== v.state && !(v.state === "running" && v.tool === "qa"))
    .map((v) => ({ n: v.n, state: v.state, note: v.note }));
}

/** The supports and loads a plan's changes put on the model, drawn dashed before anything applies (ADR-0110, ADR-0101): a hold and a
 * move as a support, a force along its direction (by its sense, along the edge's outward normal), a pressure along the face's normal.
 * Rows of size, material and layup draw nothing. Null when the plan draws nothing. */
export type PlanDrawing = { supports: { region: string; dofs: number[] }[];
  loads: { region: string; kind: "force" | "pressure"; dof: number | null; value: string; unit: string }[] };

const text = (v: unknown): string => (typeof v === "string" ? v : typeof v === "number" ? String(v) : "");
const flipped = (value: string) => (value.trim().startsWith("-") ? value.trim().slice(1) : `-${value.trim()}`);

export function planDrawing(plan: Pick<Plan, "steps">): PlanDrawing | null {
  const out: PlanDrawing = { supports: [], loads: [] };
  for (const step of plan.steps) {
    const c = step.change;
    if (!c || typeof c.region !== "string") continue;
    const region = c.region, value = text(c.value), unit = text(c.unit);
    if (c.action === "hold" && Array.isArray(c.dofs)) out.supports.push({ region, dofs: c.dofs.filter((d): d is number => typeof d === "number") });
    else if (c.action === "move" && typeof c.dof === "number") out.supports.push({ region, dofs: [c.dof] });
    else if (c.action === "pressure" && value) out.loads.push({ region, kind: "pressure", dof: null, value, unit });
    else if (c.action === "force" && value) {
      if (typeof c.dof === "number") out.loads.push({ region, kind: "force", dof: c.dof, value, unit });
      else if (c.sense === "tension" || c.sense === "compression") {
        const normal = EDGE_NORMAL[region];
        if (!normal) continue;
        const sign = c.sense === "tension" ? normal[1] : -normal[1];
        out.loads.push({ region, kind: "force", dof: normal[0], value: sign < 0 ? flipped(value) : value, unit });
      }
    }
  }
  return out.supports.length || out.loads.length ? out : null;
}

/** The day a past job was closed, as a card writes it, from the service's `YYYY-MM-DD`; empty when it does not read. The day is the
 * service's own, so the reader's time zone does not move it. */
function closedDay(day: string | null): string {
  const read = day ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(day) : null;
  const at = read ? new Date(Date.UTC(Number(read[1]), Number(read[2]) - 1, Number(read[3]))) : null;
  return !at || Number.isNaN(at.getTime()) ? "" : at.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}

/** The past jobs a plan was read beside (ADR-0222 amendment 7), as its card says them: each by its name and the day it was closed, and
 * what they were for. Null for a plan whose planner was shown none, which is every plan while memory at the start is off. */
export function planPastJobs(plan: Pick<Plan, "past_jobs">): string | null {
  const jobs = plan.past_jobs ?? [];
  if (!jobs.length) return null;
  const named = jobs.map((job) => `${job.name?.trim() || "a job with no name"}${closedDay(job.closed) ? ` (closed ${closedDay(job.closed)})` : ""}`);
  const list = named.length === 1 ? named[0] : `${named.slice(0, -1).join(", ")} and ${named[named.length - 1]}`;
  return `Read beside your past ${jobs.length === 1 ? "job" : "jobs"} ${list}. No value is taken from them.`;
}

/** What a plan's card says of the run before the approval (ADR-0251): the values it takes that the sentence did not say, the library's
 * and the standard settings folded under one line that counts them, and what the sentence says that is left out. Null with nothing to say. */
export type RunListsShown = { usesHeading: string; uses: string[]; folded: { summary: string; lines: string[] } | null; unusedHeading: string; unused: string[];
  /** the message's words stand above what the run uses where that is a whole description (a wing's, a repair's, a coupon's, a plate's, a first draft's), or they would be off the screen */
  unusedFirst: boolean };
const FOLDED: readonly string[] = ["library", "standard"];
export function runLists(plan: Pick<Plan, "also_uses" | "not_used" | "steps"> & { kind?: Plan["kind"] }): RunListsShown | null {
  const also = plan.also_uses ?? [], unused = plan.not_used ?? [];
  if (!also.length && !unused.length) return null;
  const uses = also.filter((u) => !FOLDED.includes(u.how)).map((u) => u.says);
  const folded = also.filter((u) => FOLDED.includes(u.how));
  const named = [["library", "the library's values"], ["standard", "standard settings"]].filter(([how]) => folded.some((u) => u.how === how)).map(([, words]) => words);
  const runs = plan.steps.some((s) => s.role === "Solver" && (s.tool !== "check" || plan.kind === "wing"));
  const draft = plan.kind === "draft"; // a first draft runs nothing: its part is what it holds
  return { usesHeading: draft ? "The draft also has" : "The run also uses", uses, folded: folded.length ? { summary: `${uses.length ? "And" : "The run also uses"} ${named.join(" and ")} (${folded.length})`, lines: folded.map((u) => u.says) } : null,
    unusedFirst: draft || ["wing", "repair", "coupon", "plate"].includes(plan.kind ?? ""), unusedHeading: `You said, and the ${draft ? "draft" : runs ? "run" : "plan"} does not use`,
    unused: unused.map((words) => words.replace(/^[a-z]+\b/, (first) => first[0].toUpperCase() + first.slice(1))) };
}

/** What a plan's card says of its run where the page has the run card (ADR-0251 amendment 2): the message in pieces under the lines that say
 * what the marks mean, and the run's values in groups by where they came from. */
export type RunCardShown = { pieces: PlanRunCard["message"]; says: string; usesHeading: string; groups: { how: string; heading: string; rows: { what: string; value: string }[] }[];
  /** one closed line each: what this message does not touch, and what no message does */
  folded: { how: string; summary: string; groups: RunCardShown["groups"] }[] };
export function runCard(plan: Pick<Plan, "run_card" | "steps" | "kind">): RunCardShown | null {
  const card = plan.run_card;
  if (!card) return null;
  const of = plan.kind, it = plan.steps.some((s) => s.role === "Solver") ? "run" : "plan";
  const headings: Record<PlanRunCard["uses"][number]["how"], string> = {
    differs: "Different from your message: check this", plan: "Set by the plan, not found in your message: check these", message: "From your message", change: `On this ${of} after the plan's changes`,
    before: `Already on this ${of}`, example: `Already on this ${of}, the same as on the example ${of}`, library: "From the library", software: "Set by the software" };
  const groups = VALUE_HOWS.map((how) => ({ how: how as string, heading: headings[how], rows: card.uses.filter((u) => u.how === how).map(({ what, value }) => ({ what, value })) })).filter((g) => g.rows.length);
  const open = groups.filter((g) => g.how !== "example" && !FOLDED_HOWS.includes(g.how));
  const line = (how: string, words: string, among: RunCardShown["groups"]) => among.length ? [{ how, summary: `${words} (${among.reduce((n, g) => n + g.rows.length, 0)})`, groups: among }] : [];
  return { pieces: card.message, usesHeading: `This ${it} uses`, groups: open,
    says: `The ${it} took only the marked words and nothing from the rest. Some numbers, conditions and limits it did not take are underlined. The ${of} may already have the same value: see the list below.`
      + (plan.steps.some((s) => s.tool === "answer") ? " Your question is answered from the result and changes nothing in the run." : ""),
    folded: [...line("example", headings.example, groups.filter((g) => g.how === "example")),
      ...line("fixed", "The library's values and the software's settings", groups.filter((g) => FOLDED_HOWS.includes(g.how)))] };
}
const FOLDED_HOWS: readonly string[] = ["library", "software"];

/** The words the plan says no step took, each with its reason, without any the run did take a value from: the marked message says those. */
export function unreadBeside(plan: Pick<Plan, "run_card" | "unread">): Plan["unread"] {
  const used = (plan.run_card?.message ?? []).filter((p) => p.kind === "used").map((p) => p.text.toLowerCase());
  return plan.unread.filter((u) => !used.some((words) => u.quote.toLowerCase().includes(words)));
}

/** Said under every plan before its approval, whatever its lists hold: they are made by matching numbers and a few named choices, so a list
 * with nothing missing on it is no proof that nothing is missing (ADR-0251 amendment 1). */
export const CHECK_YOUR_MESSAGE = "Check this plan against what you wrote. A condition written without a number may not be shown as left out, and neither may a number that equals another one the plan uses.";

/** Which case of a sentence's several a plan sets up (ADR-0144 amendment 5), as its card says it: its place among them, its words, the
 * cases done once it has run (those up to it, in the sentence's order, as the next request names them) and the case after it. Null for a
 * plan of one case. */
export function planCase(plan: Pick<Plan, "cases" | "case">): { n: number; of: number; words: string; done: string[]; next: string | null } | null {
  const cases = plan.cases ?? [];
  const at = plan.case ? cases.indexOf(plan.case) : -1;
  if (cases.length < 2 || at < 0 || !plan.case) return null;
  return { n: at + 1, of: cases.length, words: plan.case, done: cases.slice(0, at + 1), next: cases[at + 1] ?? null };
}
