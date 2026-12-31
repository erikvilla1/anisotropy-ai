/**
 * A wing's and a repair's plan as the page shows it while it runs (ADR-0144, step 5): the server makes the changes and carries the runs at
 * the approval (on a wing the hand calculation and the start of the finite element check; on a repair the sweep, its pick, the solve and
 * the bond); the page follows a wing's check, starts and follows a repair's plies' run (amendment 8), gives each answer, and reports them. Each step's state is read from the plan the approval
 * answered, the check as last read and the answers given. Pure, so `tests/plan-kinds.test.ts` holds it.
 */
import type { LoadStands } from "./load-stands";
import type { GoneValue, KeptValue } from "./old-values";
import type { Uncounted } from "./safety-factor";
import { bannedIn, customerText, sectionProse } from "./studio-copy";
import { readRepairBond, readRepairSolve, readRepairSweep, readWingAnswer, readWingFeCheck, type PartDesignJob, type PartMap, type PartSolve, type Plan,
  type PlanRun, type ReferenceSection, type StepState } from "./studio-api";
import type { StepView } from "./plan-steps";
import { repairAnswer, type RepairHeld, type RepairSaid, type RepairSweepAnswer, type SweepCheck } from "./repair-chat";
import { readPlannedAsk, wingAnswer, withCheck, type WingSaid } from "./wing-chat";
import { kindOf, loadWarned, NOT_STRENGTH_SHORT, pliesProgress, pliesWords, type RepairBond, type RepairDescription, type RepairPliesJob, type RepairReport, type RepairSolve } from "./repair";
import { askWithin, type RepairWorked } from "./repair-card";
import { withFactorSaid, type FactorSaid } from "./repair-safety";
import { refusedWords, solvedLine, solveWords } from "./part-page";
import { designedLine, designRefusedWords, designWords } from "./part-design";
import { repairedLine, repairRefusedWords, repairWords, type PartRepairJob } from "./part-repair";
import { damagedLine, damageRefusedWords, damageWords, NO_WORDS, type DamageSaid, type PartDamageJob } from "./part-damage";
import type { JointTable } from "./joint";
import type { JointWorked } from "./joint-card";
import type { JointCompared } from "./joint-compare";
import type { JointCased } from "./joint-cases";
import { answerWords, FE_STOPPED, feProgress, feWords, type WingAnswer, type WingDescription, type WingFeCheck, type WingReport } from "./wing";

export type PlannedKind = "wing" | "repair" | "part" | "joint";
/** The steps the page reports, by kind: on a wing its check as the job ends, and each answer; on a repair its plies' run, the page's own job,
 * as it starts and as it ends (ADR-0144 amendment 8), and each answer; on a bonded joint each answer and its check as it ends; on a part its
 * solve, its layup's design, a repair on one of its walls or a damaged part (ADR-0237), the page's own run, as it starts with its job and as it ends (ADR-0171,
 * ADR-0172, amendments 2 and 3), and each answer. */
export const REPORTED: Record<PlannedKind, ReadonlySet<string>> = {
  wing: new Set(["check", "answer"]), repair: new Set(["plies", "answer"]), part: new Set(["solve", "design", "repair", "damage", "answer"]), joint: new Set(["answer", "compare", "cases", "check"]),
};
/** A bonded joint's check of its hand answer by the solid model (ADR-0231 amendment 4), the page's own run of about a minute, and its
 * comparison at several values of one input (ADR-0184 amendment 32) or several joints side by side (ADR-0238), of a moment: each started on the joint the plan left and kept with
 * the answers by its step. It ends on its own: an answer of the hand result does not wait
 * for it, and one that fails stops no other step. */
export const JOINT_PAGE_RUNS: ReadonlySet<string> = new Set(["check", "compare", "cases"]);
const NO_TOOLS: ReadonlySet<string> = new Set();
/** A part's own runs, the page's to start and follow: its solve, its layup's design (ADR-0173), a repair on one of its walls (slice 6) or
 * the part damaged and repaired (ADR-0237), which a plan holds in place of a solve. */
export const PART_RUNS: ReadonlySet<string> = new Set(["solve", "design", "repair", "damage"]);
/** A repair plan's plies' run: a job of minutes the page starts on the repair the plan left, and follows, as a part's runs. */
export const REPAIR_PAGE_RUNS: ReadonlySet<string> = new Set(["plies"]);
const ENDED = new Set<StepState>(["done", "failed", "skipped"]);
const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/** An answer step the page gives: under way, or given in words (`heading` first, the rest under Details), or not given and why. */
export type PlanAnswer = { state: "running" | "done" | "failed"; heading: string | null; more: string[]; note: string | null;
  /** the case the answer was read from, said under it by code (ADR-0099 amendment 19) */
  solvedFor?: string | null;
  /** the place the answer names, marked on the model as it is given: a part's wall and the point on it (ADR-0172 amendment 8) */
  mark?: PartMark | null;
  /** a bonded joint's answer in its conversation (ADR-0184 amendment 31): the question, what it asks, the form it takes, and the explanation
   * our pages gave where one was asked for */
  question?: string; asks?: string; form?: string; prose?: { lines: string[]; from: string | null } | null;
  /** its heading is a load with the factor of safety stated in it (ADR-0136 amendment 14) */
  counted?: boolean;
  /** a joint's check by the solid model: the hand answer's shear and the model's along the bond, for the graph under its words */
  beside?: JointBeside | null;
  /** a joint's comparison at several values of one input (ADR-0184 amendment 32), with the joint it was worked on */
  compared?: JointCompared | null;
  /** several joints worked side by side (ADR-0238), with the joint they are cases of */
  cased?: JointCased | null;
  /** the other parts of the question answered again with this one, where a change was stated alone (ADR-0184 amendment 36) */
  also?: PlanAnswer[] };
export type JointBeside = { unit: string; length: string; hand: { x: number; y: number }[]; solid: { x: number; y: number }[]; ends: number[] };
/** A place on a part an answer names: the wall, and the point on it in the part's millimetres, as the result gives it. */
export type PartMark = { wall: string; at_mm: number[] };
/** What the page holds of a wing's or a repair's plan as it runs. */
export type KindProgress = {
  approved: boolean;
  /** a wing's check as last read, once the approval started one */
  check: WingFeCheck | null;
  /** the hand calculation the approval carried, for its step's line */
  analyze?: WingReport | null;
  /** a part's solve as last read, once the page started it; given (null before the start) only for a part's plan */
  solve?: PartSolve | null;
  /** the words of a part's solve the page could not start */
  solveProblem?: string | null;
  /** a part's layup design as last read, once the page started it, and the words of one it could not start (ADR-0172 amendment 2) */
  design?: PartDesignJob | null;
  designProblem?: string | null;
  /** a repair on a part's wall as last read, once the page started it, and the words of one it could not start (ADR-0172 amendment 3) */
  repair?: PartRepairJob | null;
  repairProblem?: string | null;
  /** a damaged part as last read, once the page started it, the words of one it could not start, and how its ask wrote its loads (ADR-0237) */
  damage?: PartDamageJob | null;
  damageProblem?: string | null;
  damageSaid?: DamageSaid;
  /** the part's map, for a design's and a repair's words: its walls by what they are */
  map?: PartMap | null;
  /** a repair plan's plies' run as last read, once the page started it, and the words of one it could not start (ADR-0144 amendment 8);
   * given (null before the start) only for a repair's plan */
  plies?: RepairPliesJob | null;
  pliesProblem?: string | null;
  /** the factors of safety stated up to a repair's plan (ADR-0136 amendment 14) */
  factor?: FactorSaid;
  /** each answer the page gives, by its step's number */
  answers: Record<number, PlanAnswer>;
};

/** Where a wing's or a repair's plan stands on the page, kept in the chat's entry so the card survives the chat re-rendering it: the plan,
 * its stage as the coupon's card has it, the words of an approval that did not go through, when the approval was sent (the waiting
 * state counts from it), the runs it answered with, a wing's check as last read, what the approval left (the wing's key, or the
 * repair), each answer the page gave and what was reported of each step. */
export type KindFlow = {
  plan: Plan;
  stage: "proposed" | "approving" | "approved" | "stale" | "edited";
  problem: string | null;
  since: number | null;
  runs: PlanRun[];
  check: WingFeCheck | null;
  left: string | null;
  /** the strengths of an earlier material that the joint or the repair it left still holds (`keptAfter`) */
  kept?: KeptValue[];
  /** a repair: what its changes took out as given for a material a ply no longer has (`goneAfter`) */
  gone?: GoneValue[];
  /** a bonded joint: what the load of the joint it left was worked out from, in this message or an earlier one, in words (`fromMessage`); and what that of `before` stood on */
  from?: string[];
  stoodOn?: LoadStands | null;
  /** what of the message, or of one before it, a bonded joint's answers do not count (ADR-0184 amendment 50) */
  uncounted?: Uncounted;
  /** the run started for the plan left out the damage the part had (ADR-0237 amendment 1) */
  withoutDamage?: boolean;
  answers: Record<number, PlanAnswer>;
  reported: Record<number, StepState>;
  /** a part's solve the page started for the plan, as last read, or the words of one it could not start (ADR-0172) */
  solve?: PartSolve | null;
  solveProblem?: string | null;
  /** a part's layup design the page started for the plan, as last read, or the words of one it could not start, and what the engineer
   * chose of the layup it found: applied to the part, or the current layup kept (ADR-0172 amendment 2) */
  design?: PartDesignJob | null;
  designProblem?: string | null;
  choice?: "applied" | "kept" | null;
  /** a repair on a part's wall the page started for the plan, as last read, or the words of one it could not start (ADR-0172 amendment 3) */
  repair?: PartRepairJob | null;
  repairProblem?: string | null;
  /** a damaged part the page started for the plan, as last read, or the words of one it could not start (ADR-0237) */
  damage?: PartDamageJob | null;
  damageProblem?: string | null;
  /** a repair plan's plies' run the page started for the plan, as last read, or the words of one it could not start (ADR-0144 amendment 8) */
  plies?: RepairPliesJob | null;
  pliesProblem?: string | null;
  /** what a joint's answers were worked with, kept with them, and the joint before the plan changed it (ADR-0184 amendment 31) */
  worked?: JointWorked | null;
  before?: JointTable | null;
  /** the joint a joint's plan left and the engine's report on it, as the approval gave them: what a card with no answer beside it lists, whatever
   * joint the page holds since (ADR-0184 amendment 49) */
  own?: Pick<JointWorked, "joint" | "report"> | null;
  /** the same of a repair's answers (ADR-0136 amendment 10), with the hand calculation of the repair before, for what a change did */
  repairWorked?: RepairWorked | null;
  repairBefore?: { repair: RepairDescription; report: RepairReport | null } | null;
};

/** Every answer a plan's flow holds, in its order, each with the parts answered with it. */
export const answersGiven = (flow: Pick<KindFlow, "answers">): PlanAnswer[] => Object.values(flow.answers).flatMap((a) => [a, ...(a.also ?? [])]);

/** Answers with each heading said once: two parts of a question can come to the same words on a changed joint or repair. */
export const saidOnce = <T>(answers: T[], heading: (answer: T) => string | null): T[] =>
  answers.filter((a, k) => answers.findIndex((b) => heading(b) === heading(a)) === k);

export const newKindFlow = (plan: Plan): KindFlow => ({ plan, stage: "proposed", problem: null, since: null, runs: [], check: null, left: null, answers: {},
  reported: {} });

/** Every step with its state as the plan goes, in its order: the server's for the steps it carried; a wing's check as the job stands;
 * each answer as the page gives it, skipped once a step before it that is not an answer failed or was skipped. Each answer reads the
 * same result on its own, so one not given stops no other (ADR-0144 amendment 15). */
export function kindViews(plan: Plan, p: KindProgress): StepView[] {
  let stopped = false;
  return plan.steps.map((step) => {
    let state: StepState = step.state, note = step.note;
    if (p.approved && !ENDED.has(step.state) && step.tool === "solve" && p.solve !== undefined) {
      const job = p.solve;
      if (stopped) { state = "skipped"; note = null; }
      else if (p.solveProblem) { state = "failed"; note = p.solveProblem; }
      else if (!job) { state = "planned"; note = null; }
      else if (job.state === "queued" || job.state === "running") { state = "running"; note = solveWords(job); }
      else if (job.state === "done") { state = "done"; note = job.result ? solvedLine(job.result) : "Solved"; }
      else { state = "failed"; note = refusedWords(job); }
    } else if (p.approved && !ENDED.has(step.state) && step.tool === "design" && p.design !== undefined) {
      const job = p.design;
      if (stopped) { state = "skipped"; note = null; }
      else if (p.designProblem) { state = "failed"; note = p.designProblem; }
      else if (!job) { state = "planned"; note = null; }
      else if (job.state === "queued" || job.state === "running") { state = "running"; note = designWords(job); }
      else if (job.state === "done" && job.result) { state = "done"; note = designedLine(job.result, p.map ?? null); }
      else if (job.state === "done") { state = "failed"; note = "The design ended, but its answer could not be read. Approve the plan again to design it again."; }
      else { state = "failed"; note = designRefusedWords(job); }
    } else if (p.approved && !ENDED.has(step.state) && step.tool === "repair" && p.repair !== undefined) {
      const job = p.repair;
      if (stopped) { state = "skipped"; note = null; }
      else if (p.repairProblem) { state = "failed"; note = p.repairProblem; }
      else if (!job) { state = "planned"; note = null; }
      else if (job.state === "queued" || job.state === "running") { state = "running"; note = repairWords(job); }
      else if (job.state === "done" && job.result) { state = "done"; note = repairedLine(job.result, p.map ?? null); }
      else if (job.state === "done") { state = "failed"; note = "The repair ended, but its answer could not be read. Approve the plan again to work it again."; }
      else { state = "failed"; note = repairRefusedWords(job); }
    } else if (p.approved && !ENDED.has(step.state) && step.tool === "damage" && p.damage !== undefined) {
      const job = p.damage;
      if (stopped) { state = "skipped"; note = null; }
      else if (p.damageProblem) { state = "failed"; note = p.damageProblem; }
      else if (!job) { state = "planned"; note = null; }
      else if (job.state === "queued" || job.state === "running") { state = "running"; note = damageWords(job); }
      else if (job.state === "done" && job.result) { state = "done"; note = damagedLine(job.result, p.map ?? null, p.damageSaid ?? NO_WORDS); }
      else if (job.state === "done") { state = "failed"; note = "The run ended, but its answer could not be read. Approve the plan again to solve it again."; }
      else { state = "failed"; note = damageRefusedWords(job); }
    } else if (p.approved && !ENDED.has(step.state) && step.tool === "plies" && p.plies !== undefined) {
      const job = p.plies;
      if (stopped) { state = "skipped"; note = null; }
      else if (p.pliesProblem) { state = "failed"; note = p.pliesProblem; }
      else if (!job) { state = "planned"; note = null; }
      else if (job.state === "queued" || job.state === "running") { state = "running"; note = pliesProgress(job); }
      else if (job.state === "done" && job.report) { const words = pliesWords(job.report); state = "done"; note = withFactorSaid(`${words.headline}.${loadWarned(job.report).replace(/^(?=.)/, " ")} ${NOT_STRENGTH_SHORT}`, p.factor); }
      else if (job.state === "done") { state = "failed"; note = "The run ended, but its answer could not be read. Carry the repair again from the page."; }
      else { state = "failed"; note = job.message ?? "The run ended without an answer. Carry the repair again from the page."; }
    } else if (p.approved && !ENDED.has(step.state) && JOINT_PAGE_RUNS.has(step.tool) && plan.kind === "joint") {
      const a = p.answers[step.n]; // the page's own run, kept as an answer is
      if (a) { state = a.state; note = a.heading; }
      else { state = "planned"; note = null; }
    } else if (p.approved && !ENDED.has(step.state) && step.tool === "check") {
      const c = p.check;
      if (!c || c.state === "queued" || c.state === "running") { state = "running"; note = c ? feProgress(c) : null; }
      else if (c.state === "done" && c.report) { state = "done"; note = feWords(c.report).headline; }
      else { state = "failed"; note = c.message ?? FE_STOPPED; }
    } else if (p.approved && !ENDED.has(step.state) && step.tool === "answer") {
      const a = p.answers[step.n];
      if (stopped) { state = "skipped"; note = null; }
      else if (a) { state = a.state; note = a.heading; }
      else { state = "planned"; note = null; }
    } else if (p.approved && step.tool === "analyze" && step.state === "done" && p.analyze && !note) {
      note = answerWords(p.analyze).verdict;
    }
    // an answer not given stops no other (ADR-0144 am. 15), and neither does a joint's own run that did not end
    if ((state === "failed" || state === "skipped") && step.tool !== "answer" && !(plan.kind === "joint" && JOINT_PAGE_RUNS.has(step.tool))) stopped = true;
    return { n: step.n, role: step.role, tool: step.tool, line: step.line, state, note };
  });
}

/** Whether every step before the answer `n` has ended done: the answer reads what they gave. `besides` are the tools whose steps the
 * answer does not read, so it does not wait for them (a joint's check, `JOINT_PAGE_RUNS`). */
export function readyToAnswer(views: StepView[], n: number, besides: ReadonlySet<string> = NO_TOOLS): boolean {
  return views.filter((v) => v.n < n && v.tool !== "answer" && !besides.has(v.tool)).every((v) => v.state === "done");
}

/** The steps the page carries that changed since last reported, with what to report: each once it ends, an answer also when it starts;
 * a wing's check is the server's while it runs. A part's solve is reported as it starts, with its job, and as it ends. */
export function kindReports(kind: PlannedKind, views: StepView[], reported: Record<number, StepState>): { n: number; state: StepState; note: string | null }[] {
  return views.filter((v) => REPORTED[kind].has(v.tool) && v.state !== "planned" && reported[v.n] !== v.state && !(v.tool === "check" && v.state === "running"))
    .map((v) => ({ n: v.n, state: v.state, note: (PART_RUNS.has(v.tool) || REPAIR_PAGE_RUNS.has(v.tool)) && v.state === "running" ? null : v.note }));
}


/** A refused plan's reasons, one line each and fit to show: the server joins them with "; ", each opening with its step's number. */
export function refusalLines(reason: string | null): string[] {
  if (!reason) return [];
  return reason.split(/;\s*(?=step \d+: )/).map((part) => customerText(capital(part.replace(/^step \d+:\s*/, "").trim())))
    .filter((line): line is string => !!line);
}

/** What the card says while the approval carries the runs: the runs it waits for, and about how long. A part's approval makes its
 * changes and checks the setup they leave; its solve, or its design, is started by the page after; so is a repair's plies' run. */
export function waitingWords(plan: Plan): string {
  if (plan.kind === "part") return "The changes and the setup's check run now: a moment. Stay on this page.";
  if (plan.kind === "joint") return "The joint is described and worked by hand now: a moment. Stay on this page.";
  const tools = new Set(plan.steps.map((s) => s.tool));
  const runs = [tools.has("sweep") && "the sweep", tools.has("solve") && "the solve of the slice", tools.has("bond") && "the bond until it lets go",
    tools.has("analyze") && "the hand calculation", tools.has("check") && "the start of the check"].filter((w): w is string => !!w);
  const listed = runs.length > 1 ? `${runs.slice(0, -1).join(", ")} and ${runs[runs.length - 1]}` : runs[0] ?? "the changes";
  const long = tools.has("solve") || tools.has("bond");
  const after = tools.has("plies") ? " The run until it cannot hold the load starts after, and takes minutes." : "";
  return `${capital(listed)} ${runs.length > 1 ? "run" : "runs"} now: ${long ? "a few seconds, up to about two minutes" : "a moment"}. Stay on this page.${after}`;
}

const readOr = <T>(read: (payload: unknown) => T, payload: unknown): T | null => { try { return read(payload); } catch { return null; } };
const runOf = (runs: PlanRun[], tool: string): unknown => runs.find((r) => r.tool === tool)?.answer;

/** A wing's runs as the approval answered them: the hand calculation of the wing the plan leaves, and the check it started. */
export function wingRuns(runs: PlanRun[]): { analyze: WingAnswer | null; check: WingFeCheck | null } {
  return { analyze: readOr(readWingAnswer, runOf(runs, "analyze")), check: readOr(readWingFeCheck, runOf(runs, "check")) };
}

/** A repair's runs as the approval answered them: the sweep, the solved slice with the cut faces it was solved with (and, after the
 * sweep's pick, the pick held to the load the sweep named), and the bond followed until it lets go. */
export type RepairRuns = { sweep: RepairSweepAnswer | null; solve: RepairSolve | null; cutFaces: "open" | "bonded"; check: SweepCheck | null; bond: RepairBond | null };

export function repairRuns(plan: Plan, runs: PlanRun[]): RepairRuns {
  const solved = runOf(runs, "solve");
  const check = solved && typeof solved === "object" && "check" in solved ? (solved as { check: unknown }).check : null;
  const cut = plan.steps.find((s) => s.tool === "solve")?.change?.cut_faces;
  const solve = readOr(readRepairSolve, solved);
  const bond = readOr(readRepairBond, runOf(runs, "bond"));
  return {
    sweep: readOr(readRepairSweep, runOf(runs, "sweep")),
    solve: solve ? { ...solve, run_id: solve.run_id ?? null } : null,
    cutFaces: cut === "bonded" ? "bonded" : "open",
    check: check && typeof check === "object" && Array.isArray((check as SweepCheck).words) ? check as SweepCheck : null,
    bond: bond ? { ...bond, run_id: bond.run_id ?? null } : null,
  };
}

/** An answer as the chat gives it, put as the plan's answer: what it read the question as decides whether it is one the page answers. */
function given(said: WingSaid | RepairSaid, extra: string[] = []): PlanAnswer {
  if (["redirect", "none", "refused", "ask"].includes(said.kind) || !said.heading) {
    return { state: "failed", heading: "Not a question the page answers from this result", more: [], note: said.lines.join(" ") || null };
  }
  return { state: "done", heading: said.heading, more: [...said.lines, ...extra].filter(Boolean), note: null };
}

/** The sections of our pages fit to show, in the order found, as the chats show them (ADR-0091): one that names a tool of ours is left
 * out, and one with no paragraph of plain prose. */
export function shownSections(sections: ReferenceSection[]): ReferenceSection[] {
  return sections.filter((s) => !bannedIn(`${s.title}\n${s.text}`).length && sectionProse(s.text).length);
}

/** An answer of why, with the sections of our pages its question's words find, as the chats show one (ADR-0127, ADR-0136): a question
 * of why opens with the first section fit to show, its title and first paragraph; any other answer names the section as its reason. */
export function withSection(answer: PlanAnswer, kind: string, sections: ReferenceSection[]): PlanAnswer {
  const first = shownSections(sections)[0];
  if (kind === "reference") {
    if (!first) return { state: "failed", heading: "Our pages do not cover that yet", more: [], note: null };
    return { state: "done", heading: first.title, more: [sectionProse(first.text)[0], ...answer.more], note: `From our pages: ${first.document}, ${first.title}` };
  }
  return first ? { ...answer, note: `Why: ${first.document}, ${first.title}` } : answer;
}

/** A wing plan's answer, as the wing's chat answers the question from the hand calculation of the wing as the plan left it; with a
 * check done, its headline too. A question of why is answered from our reference pages by the card, as the chat does. */
export function wingPlanAnswer(question: string, report: WingReport, wing: WingDescription, check: WingFeCheck | null): PlanAnswer & { kind: string } {
  // with a check done, what is left out is what neither works: the core's shear is the check's (ADR-0117 amendment 4)
  const checked = check?.state === "done" && check.report ? { ...report, not_checked: check.report.not_checked ?? report.not_checked } : report;
  const ask = readPlannedAsk(question);
  const said = withCheck(wingAnswer(ask, checked, wing), ask, check?.state === "done" ? check.report : null, wing, checked);
  // the check's lowest is read away from the clamped root, the hand calculation's own answer over the whole wing: where goes with it
  const words = check?.state === "done" && check.report ? feWords(check.report) : null;
  const fe = words ? [words.headline, words.where] : [];
  const answer = given(said, fe);
  // what the check leaves out, unless the hand calculation's own words have said it already
  const left = (words?.left ?? []).filter((line) => !answer.more.some((m) => m.includes(line)));
  return { ...answer, more: [...answer.more, ...left], kind: said.kind, ...(said.solvedFor ? { solvedFor: said.solvedFor } : {}) };
}

/** A repair plan's answer, as the repair's chat answers the question from what the page holds once the plan has run; `message` is
 * the one the plan was made of, or all the person's messages up to it, whose factor of safety is the question's too. `changed` where a step before it changed the repair. */
export function repairPlanAnswer(question: string, held: RepairHeld, message: string | readonly string[] = "", changed = false): PlanAnswer & { kind: string } {
  const said = repairAnswer(askWithin(question, typeof message !== "string" ? message : message ? [message] : [], held, changed ? "changed" : true), held);
  return { ...given(said), kind: said.kind, ...(said.solvedFor ? { solvedFor: said.solvedFor } : {}) };
}
