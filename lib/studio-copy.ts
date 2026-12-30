/**
 * The words the workspace shows a customer (ADR-0091, docs/copy-style-guide.md): the run's five steps mapped from the pipeline's
 * stage names, the run's state in a word, a stopped run in plain language, the verification line, and the download names. The
 * pipeline and the API keep their own names; this file is where they become the product's. `BANNED_TERMS` is the one list the page's
 * guard (`customerText`) and the browser test read.
 */
import type { JobStatus, UnreadKind } from "./studio-api";
import { formatNumber, inProse } from "./number-format";

/** What an outage says, on the calculator and in the workspaces: what happened and what to do (style guide, rule 8). */
export const ANALYSIS_UNAVAILABLE = "Analysis is unavailable right now. Your inputs are kept; try again in a minute, and contact us if it continues.";
/** A job the API no longer has: an old viewer link, or a job of a container that has since restarted (ADR-0091 amendment 2). */
export const JOB_GONE = "These results are no longer available. Run the analysis again from your project.";
/** Results whose file the page cannot read; the reason goes to the console, never to the screen. */
export const RESULTS_UNREADABLE = "The results could not be read. Reload the page; if it happens again, contact us.";
/** Any other answer the page cannot read. */
export const ANSWER_UNREADABLE = "The answer could not be read. Reload the page; if it happens again, contact us.";
/** What failed, by the request's name (`what` in `lib/studio-api.ts`), when the service's own words cannot be shown (audit fea-run-48). */
export const FAILED_WORDS: Record<string, string> = {
  "the setup check": "The setup could not be checked",
  "the preview": "The preview could not be loaded",
  "the tow calculation": "The tow calculation could not be run",
  "starting the analysis": "The analysis could not be started",
  "the analysis's progress": "The analysis's progress could not be read",
  "the quality checks": "The quality checks could not be read",
  "the analyses": "The analyses could not be loaded",
  "the projects": "Your projects could not be loaded",
  "saving the project": "The project could not be saved",
  "the model's versions": "The model's history could not be loaded",
  "keeping the version": "This change could not be kept in the model's history",
  "marking the version's run": "The run could not be noted in the model's history",
  "the plan": "The plan could not be made",
  "the draft": "The first draft could not be made",
  "the reading": "Your problem could not be read",
  "confirming the reading": "The plate could not be set up from what was read",
  "confirming the repair": "The repair could not be worked from what was read",
  "the part's start": "The part could not be read from your words",
  "drawing the part": "The part could not be drawn",
  "drawing the part again": "The part could not be drawn again",
  "holding the part against the library": "The part could not be compared with the design library",
  "reading the library design": "The design could not be read from the library",
  "the drawn part": "The drawn part could not be read",
  "reading the plan": "The plan could not be read",
  "working the joint": "The joint could not be worked",
  "working the scarf": "The scarf could not be worked",
  "approving the plan": "The plan could not be approved",
  "reporting the plan's step": "The step could not be noted in the plan",
  "the project": "This project could not be opened",
  "your conversations": "Your conversations could not be loaded",
  "the conversation": "This conversation could not be opened",
  "saving the conversation": "This conversation could not be saved",
  "keeping the file": "The file could not be kept with the project",
  "the kept file": "The project's file could not be read back",
  "renaming the project": "The project could not be renamed",
  "the job's sign-off": "The job's sign-off could not be read",
  "closing the job": "The job could not be closed",
  "withdrawing the job": "The job could not be withdrawn",
  "the coupons": "The coupons could not be loaded",
  "the import": "The model could not be imported",
  "reading the file": "The file could not be read",
  "applying the sizes": "The sizes could not be applied",
  "reading the shape": "The part's shape could not be read",
  "previewing the shape": "The change could not be shown over the part",
  "reading the wing's shape": "The wing's shape could not be read",
  "previewing the wing's shape": "The change could not be shown over the wing",
  "reading the repair's shape": "The repair's shape could not be read",
  "previewing the repair's shape": "The change could not be shown over the repair",
  "applying the shape": "The change could not be applied",
  "the coupon's values": "The coupon could not be opened",
  "the results": "The results could not be loaded",
  "the run's inputs": "The run's inputs could not be loaded",
  "the explanation": "The explanation could not be loaded",
  "the value at the place": "The value at that place could not be read",
  "the report": "The report could not be written",
  "the laminate solve": "The laminate could not be solved",
  "the wing calculation": "The wing could not be worked",
  "the wing's shape": "The wing's shape could not be built",
  "starting the wing's check": "The check could not be started",
  "the wing's check": "The check's progress could not be read",
  "the repair calculation": "The repair could not be worked",
  "the joint calculation": "The joint could not be worked",
  "the joint's check": "The joint's check could not be run",
  "the solve of the slice": "The slice could not be solved",
  "the slice at another load": "The slice could not be worked for this load",
  "the bond's run": "The bond could not be followed",
  "starting the repair's run": "The repair's run could not be started",
  "the repair's run": "The run's progress could not be read",
  "the repair's shape": "The repair's solids could not be built",
  "the preview of the repair's change": "The change could not be previewed",
  "the comparison": "The values could not be compared",
  "the joints side by side": "The joints could not be worked side by side",
  "the sweep": "The sweep could not be run",
  "the factor of safety": "The factor of safety could not be counted",
  "the preview of the change": "The change could not be previewed",
  "finding a change to try": "No change to try could be worked out",
  "searching for better designs": "No search for better designs could be run",
  "the reference pages": "Our reference pages could not be searched",
  "the proposals": "The message could not be read",
  "the reading of the question": "The question could not be read",
  "the answer": "The question could not be answered",
  "the tests offered": "The tests offered could not be loaded",
  "starting the solve": "The solve could not be started",
  "reading the part as a plate": "The part could not be read as a plate",
  "reading the part as a joint": "The part could not be read as a bonded joint",
  "reading the solve": "The solve's progress could not be read",
  "the values by element": "The solve's values by element could not be read",
  "starting the design": "The layup's design could not be started",
  "reading the design": "The design's progress could not be read",
  "starting the repair": "The repair could not be started",
  "reading the repair": "The repair's progress could not be read",
  "starting the damaged part": "The run on the damaged part could not be started",
  "reading the damaged part": "The progress of the damaged part's run could not be read",
  "the assistant": "The assistant could not be reached",
};
/** A failed request in words: what failed, then what to do. */
export const failedText = (what: string): string =>
  `${FAILED_WORDS[what] ?? `${sentence(what)} could not be completed`}. Reload the page; if it happens again, contact us.`;

/** Words that never reach a customer's screen: our tools and vendors, our records and scripts, the team's own language and machinery. */
export const BANNED_TERMS: { label: string; pattern: RegExp }[] = [
  { label: "Anthropic", pattern: /anthropic/i },
  { label: "Claude", pattern: /\bclaude\b/i },
  { label: "Abaqus", pattern: /abaqus/i },
  { label: "PrePoMax", pattern: /prepomax/i },
  { label: "CalculiX", pattern: /calculix|\bccx\b/i },
  { label: "SPOOLES", pattern: /spooles/i },
  { label: ".py", pattern: /\.py\b/i },
  { label: ".toml", pattern: /\.toml\b/i },
  { label: "the founder", pattern: /\bthe founder\b/i },
  { label: "for the team", pattern: /\bfor the team\b/i },
  { label: "free solver", pattern: /\bfree solver\b|\bsolver is free\b/i },
  { label: "our engine", pattern: /\bour (engine|kernel)\b/i },
  { label: "engine", pattern: /\bengines?\b/i },
  { label: "decks", pattern: /\bdecks\b/i },
  { label: "case runner", pattern: /\bcase runner\b/i },
  { label: "ADR number", pattern: /\bADR-\d{4}\b/ },
  { label: "environment variable", pattern: /\bNEXT_PUBLIC_|\bANISOTROPY_[A-Z_]+\b/ },
  // the service's machinery (audit fea-screens-2, fea-screens-19): its endpoints, its parts and its records
  { label: "endpoint", pattern: /\/v1\// },
  { label: "API", pattern: /\bAPI\b/ },
  { label: "Worker", pattern: /\bWorker\b/ },
  { label: "jobs table", pattern: /\bjobs? table\b/i },
  { label: "run records", pattern: /\brun records?\b/i },
  { label: "database", pattern: /\bdatabases?\b/i },
  { label: "set name", pattern: /\bGrip-(?:Top|Bottom)\b/ },
];

/** The one phrase that names a banned tool and may still be shown: the customer's solver file, which opens in Abaqus (the audit's D18:
 * "Abaqus input file (.inp)" on the site and in the workspace, the founder's "accept" of 2026-11-12). */
export const ALLOWED_PHRASE = /Abaqus input file \(\.inp\)/g;

/** A section of our reference pages as the chats show it: its paragraphs of plain prose, its sources last; headings, equations, tables
 * and lists of code are left to the page they come from. */
export function sectionProse(text: string): string[] {
  return text.split(/\n{2,}/).map((p) => p.trim().replace(/\s*\n\s*/g, " "))
    .filter((p) => p && !/^(?:#|\||```|\$\$|- |\d+\. )/.test(p) && !/\$|\\[a-z]+|`/.test(p));
}

/** The banned terms a text holds, by label; empty when it is fit to show. */
export function bannedIn(text: string): string[] {
  const shown = text.replace(ALLOWED_PHRASE, "");
  return BANNED_TERMS.filter((t) => t.pattern.test(shown)).map((t) => t.label);
}

/** What the card of the user's own Abaqus may name (ADR-0094 part 7, a change to ADR-0091): Abaqus, because there it is the user's own
 * program and not a tool of ours, and the connector's file, which the user runs by its name. Everything else stays banned there too. */
export const ABAQUS_CARD_ALLOWS = ["Abaqus", ".py"];
/** The banned terms a text of that card holds, by label. */
export function bannedInAbaqusCard(text: string): string[] {
  return bannedIn(text).filter((label) => !ABAQUS_CARD_ALLOWS.includes(label));
}

/** A file path with a file name ("tools/run.py"), or a folder path of two or more folders ("fea/checks/unnotched-im7-8552/"); a layup
 * ("[45/0/-45/90]s") or a material ("IM7/8552") is neither. */
const PATH = /(^|\s)\.?\/?[\w.-]+\/[\w./-]+\.\w+|(^|[\s("'])[A-Za-z_.][\w.-]*\/[\w.-]+\//;

/** A job's or a project's id ("0f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00"): never in a message, though an address may carry one. */
const ID = /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/i;

/** A message from the API or the pipeline, shown as it is only when it holds no banned term, no file or folder path, no id and no exit
 * code; null otherwise, so the page says the plain thing instead. */
export function customerText(text: string | null | undefined, allows: readonly string[] = []): string | null {
  if (!text) return null;
  const trimmed = text.trim();
  if (!trimmed || bannedIn(trimmed).some((label) => !allows.includes(label))) return null;
  if (/[A-Za-z]:\\|exited with code|Traceback|\bat line \d+/i.test(trimmed) || PATH.test(trimmed) || ID.test(trimmed)) return null;
  return trimmed;
}

/** A line about the engineer's own file brought in from Abaqus (ADR-0105), fit to show: it may name Abaqus as the card of their own
 * Abaqus does, since there it is their program and not a tool of ours; null when it holds anything else that is banned. */
export function importText(text: string | null | undefined): string | null {
  return customerText(text, ABAQUS_CARD_ALLOWS);
}

/** The kinds of thing a refused file holds that are not read (ADR-0105 amendment 1), one line each: the thing in an engineer's words,
 * the keyword the file writes it with, and where; up to three lines are named and the rest counted. A line not fit to show is left out. */
export function importUnreadLines(unread: UnreadKind[]): string[] {
  return unread.map(({ what, keyword, lines }) => {
    const named = lines.slice(0, 3);
    const where = `${named.length === 1 ? "line" : "lines"} ${named.length === 1 ? named[0] : `${named.slice(0, -1).join(", ")} and ${named[named.length - 1]}`}`
      + (lines.length > 3 ? `, and ${lines.length - 3} more` : "");
    return importText(`${what.charAt(0).toUpperCase()}${what.slice(1)}${what.includes(keyword) ? "" : ` (${keyword})`}, ${where}`);
  }).filter((line): line is string => line !== null);
}

/** Why a file was refused or its model not solved (ADR-0105), fit to show: the reader's own words when they are, with the line they
 * name, else the plain thing; null when nothing went wrong. */
export function importProblemWords(model: { state: string; problem: { message: string; line: number | null; unread?: UnreadKind[] } | null }): string | null {
  if (!model.problem) return null;
  const kinds = importUnreadLines(model.problem.unread ?? []);
  if (kinds.length > 1) return `This file holds ${kinds.length} things that are not read yet:`; // the list follows it
  const said = importText(model.problem.message);
  if (said) return sentence(said.replace(/^line (\d+): /, "Line $1: "));
  const line = model.problem.line === null ? "" : ` The problem is on line ${model.problem.line}.`;
  return model.state === "refused" ? `This file holds something that is not read yet.${line}` : "This model could not be solved as it stands.";
}

/** A coupon's record name at the head of a sentence ("IM7-UNT-L1, unnotched tension, ..."), which jobs solved before ADR-0091 amendment 2
 * still carry: the material code, the test code and the layup code. */
const DESIGNATION_HEAD = /^[A-Z][A-Z0-9]*-[A-Z0-9]{2,4}-L[1-9]\d*,\s*/;

/** A sentence of the explanation as the page shows it: an aside about another program's viewer, which jobs solved before ADR-0091 still
 * carry, is cut, and so is a record's name at its head; a sentence that still holds a banned term is left out; its numbers read as the
 * page prints them ("1.622e+04" from an older job is "16220", "1.5e+06" is "1.5 × 10⁶", the minus sign; ADR-0091 amendment 1). */
export function shownSentence(text: string): string | null {
  const symbols = withSymbols(text);
  const named = DESIGNATION_HEAD.test(symbols) ? sentence(symbols.replace(DESIGNATION_HEAD, "")) : symbols; // the test opens the sentence then
  const shown = customerText(named.replace(/;\s*these are element centroids[^.;]*?,?\s*not the [^.;]*?a viewer such as PrePoMax shows\./, "."));
  return shown === null ? null : inProse(shown);
}

/** The ASCII names the explanation templates and the chat's echoes write (eps_x, gamma_xy, sigma_2, tau12, nu_xy, E1, G12) as the
 * symbols the rest of the page uses. */
const SYMBOLS: [RegExp, string][] = [
  [/\beps_x\b/g, "εx"], [/\beps_y\b/g, "εy"], [/\bgamma_xy\b/g, "γxy"], [/\bnu_xy\b/g, "νxy"], [/\bnu_?12\b/g, "ν₁₂"],
  [/\bsigma_?1\b/g, "σ₁"], [/\bsigma_?2\b/g, "σ₂"], [/\btau_?12\b/g, "τ₁₂"], [/\bkappa_x\b/g, "κx"], [/\bkappa_y\b/g, "κy"], [/\bkappa_xy\b/g, "κxy"],
  [/\bE1\b/g, "E₁"], [/\bE2\b/g, "E₂"], [/\bG12\b/g, "G₁₂"],
];
export const withSymbols = (text: string): string => SYMBOLS.reduce((out, [pattern, symbol]) => out.replace(pattern, symbol), text);

/** Sentence case: the first letter up, the rest as written. */
export const sentence = (text: string): string => (text ? text.charAt(0).toUpperCase() + text.slice(1) : text);

/** A setup-check item's message as the page shows it: the package's words when they are fit to show, else the plain state. The
 * environment items (the reference solver, the document builder) name paths and programs, which stay in the check's record. An item
 * the engineer can act on names its inputs when its own words cannot be shown, so it is never a dead end (audit repository-2). */
export function checkText(item: { state: string; message: string; rows?: string[] }): string {
  const said = customerText(item.message);
  if (said) return said;
  if (item.state === "pass") return "Ready.";
  if (item.state === "warn") return "Review this setting.";
  if (item.state === "pending") return "Not checked yet.";
  const rows = [...new Set(item.rows ?? [])].filter((row) => customerText(row) !== null);
  if (rows.length) return `${item.state === "missing" ? "Inputs to fill in" : "Inputs to change"}: ${rows.join(", ")}.`;
  if (item.rows?.length) return item.state === "missing" ? "Fill in the inputs listed." : "Change the inputs listed.";
  return "Not available right now. Try again later, or contact us.";
}

/** The problem a check item names for each of its rows (audit fea-run-49), by label: the item's message split where the package joined
 * its problems ("; " outside parentheses), each problem given to the rows its head names ("Length (mm): required", "A, B and C: ...")
 * as words fit to show. A row no problem names gets "Check this value.", unless the item's one problem names a group of rows rather than
 * a field ("Own material strengths: enter all five, or none"), which is every row's; `isField` tells a field's label from a group's. */
export function rowProblems(item: { message: string; rows: string[] }, isField: (label: string) => boolean = () => true): Record<string, string> {
  const parts: { named: string[]; words: string }[] = [];
  let depth = 0, start = 0;
  const pieces: string[] = [];
  for (let i = 0; i < item.message.length; i++) {
    const char = item.message[i];
    depth += char === "(" ? 1 : char === ")" ? -1 : 0;
    if (depth <= 0 && item.message.startsWith("; ", i)) { pieces.push(item.message.slice(start, i)); start = i + 2; }
  }
  pieces.push(item.message.slice(start));
  const stems = (label: string) => [label, label.split(" (")[0]];
  for (const piece of pieces) {
    let rest = piece;
    const named: string[] = [];
    for (;;) {
      const label = item.rows.filter((l) => stems(l).some((s) => rest.startsWith(s) && /^($|[:, ])/.test(rest.slice(s.length))))
        .sort((a, b) => b.length - a.length)[0];
      if (!label) break;
      named.push(label);
      rest = rest.slice(stems(label).find((s) => rest.startsWith(s))!.length);
      const separator = /^(, | and | or )/.exec(rest);
      if (!separator) break;
      rest = rest.slice(separator[0].length);
    }
    const words = rest.replace(/^:\s*/, "").trim();
    if (!named.length && parts.length && !piece.includes(": ")) parts[parts.length - 1].words += `; ${piece}`; // the rest of the previous problem
    else parts.push({ named, words: named.length ? words : piece.trim() });
  }
  const shown = (words: string) => {
    const said = customerText(words);
    return said ? `${sentence(said).replace(/[.;,:]$/, "")}.` : "Check this value.";
  };
  const out: Record<string, string> = {};
  for (const part of parts) for (const label of part.named) out[label] ??= shown(part.words);
  const group = parts.length === 1 && parts[0].named.length > 0 && !parts[0].named.some(isField) ? shown(parts[0].words) : null;
  for (const label of item.rows) out[label] ??= group ?? "Check this value.";
  return out;
}

// ------------------------------------------------------------------------------------------------------------- the run's steps

export type RunStepId = "queued" | "meshing" | "solving" | "post" | "report";
export const RUN_STEPS: { id: RunStepId; label: string; doing: string }[] = [
  { id: "queued", label: "Queued", doing: "Queued" },
  { id: "meshing", label: "Meshing", doing: "Meshing" },
  { id: "solving", label: "Solving", doing: "Solving" },
  { id: "post", label: "Post-processing", doing: "Post-processing" },
  { id: "report", label: "Report ready", doing: "Writing the report" },
];

/** A run with nonlinear geometry (ADR-0142), as the pipeline says it (fea/tools/run_coupon.py): the stage that follows the plate's shape,
 * and what its outcome says of the report. No report and no mesh study are written of such a run: both describe a linear answer. */
export const FOLLOWED_STAGE = "the followed solve";
export const FOLLOWED_DOCUMENTS = "no report for a run with nonlinear geometry";
type MaybeFollowed = { stage?: string | null; stages?: string[]; documents?: string | null };
/** Whether a job is a run with nonlinear geometry: its stages say so while it runs, its outcome once it is done. */
export const followedJob = (job: MaybeFollowed): boolean =>
  job.documents === FOLLOWED_DOCUMENTS || job.stage === FOLLOWED_STAGE || (job.stages ?? []).includes(FOLLOWED_STAGE);

/** The pipeline's stage names (fea/tools/run_coupon.py STAGES) and the step each belongs to. A stage this list does not know counts as
 * solving, the step a new stage is most likely to join. The drawings come after the result is on the page, so they are part of writing
 * the report (ADR-0064 amendment 1). */
const STAGE_STEP: Record<string, RunStepId> = {
  "the setup check": "meshing", "the input": "meshing", "the decks": "meshing", "the attempt": "meshing",
  // an open-hole coupon's rows round the hole, refined by solving until the answer settles (ADR-0030 amendment 13): its outcome is the mesh;
  // a bending coupon's mesh, the same (amendment 16), and a plate's (amendment 17)
  "the mesh round the hole": "meshing", "the mesh along the strip": "meshing", "the plate's mesh": "meshing",
  "our engine": "solving", "the convergence study": "solving", "CalculiX": "solving",
  "the CalculiX record": "post", "the result": "post",
  // a plate with nonlinear geometry (ADR-0142): solved once more with its shape followed, after the linear check of the model
  [FOLLOWED_STAGE]: "solving",
  // the mesh study runs after the result since ADR-0064 amendment 3, under a name of its own: a run of before it keeps its study in solving
  "the mesh study": "report", "the drawings": "report", "the package": "report", "the outputs": "report",
};
export const stepOfStage = (stage: string | null | undefined): RunStepId => (stage ? STAGE_STEP[stage] ?? "solving" : "meshing");

/** The solver's own phases around the tool's stages (ADR-0056 amendment 6) and the step each belongs to: fetching the coupons before
 * the run, sending the files after it. Its waits for the naming lock and at the gate (`lock_wait_s`, `gate_s`) fall inside the tool's
 * first stages, which are timed already, so they are not added again. */
const PHASE_STEP: Record<string, RunStepId> = { restore_s: "meshing", upload_s: "report" };

/** The seconds each step took, from a job's timings: the queue from when the job was filed to when a solver took it up, every other step
 * the sum of its stages and of the solver's phases in it. A step with no timing is left out. */
export function stepSeconds(job: Pick<JobStatus, "started_at" | "claimed_at" | "timings">): Partial<Record<RunStepId, number>> {
  const out: Partial<Record<RunStepId, number>> = {};
  if (job.claimed_at) {
    const waited = (Date.parse(job.claimed_at) - Date.parse(job.started_at)) / 1000;
    if (Number.isFinite(waited) && waited >= 0) out.queued = waited;
  }
  for (const [name, seconds] of Object.entries(job.timings ?? {})) {
    const step = PHASE_STEP[name] ?? (name.endsWith("_s") ? null : stepOfStage(name));
    if (step === null || !Number.isFinite(seconds)) continue;
    out[step] = (out[step] ?? 0) + seconds;
  }
  return out;
}

/** Seconds as the run's steps show them: tenths under ten, whole seconds above, by the page's number rule. */
export function secondsText(seconds: number): string {
  const rounded = seconds < 10 ? Math.round(seconds * 10) / 10 : Math.round(seconds);
  return `${formatNumber(rounded, { zeros: false })} s`;
}

/** How long a finished run took from the click to the last file: "Finished in 61 s."; null until it is done. */
export function runTook(job: Pick<JobStatus, "state" | "started_at" | "finished_at">): string | null {
  if (job.state !== "done" || !job.finished_at) return null;
  const seconds = (Date.parse(job.finished_at) - Date.parse(job.started_at)) / 1000;
  return Number.isFinite(seconds) && seconds >= 0 ? `Finished in ${secondsText(seconds)}.` : null;
}
/** The step a job is at: a job that ended before any stage (refused at the gate, or never taken up) ended in the queue. */
const stepOfJob = (job: Pick<JobStatus, "state" | "stage">): RunStepId =>
  !job.stage && (job.state === "stopped" || job.state === "refused") ? "queued" : stepOfStage(job.stage);
/** A finished job whose report was not written: the outcome says so, or, for a job that does not say, its files hold neither the PDF nor
 * what it is written from on request. "Report ready" means the report can be had, not only the package (ADR-0064 amendments 2 and 3). */
const reportMissing = (job: Pick<JobStatus, "documents"> & { outputs?: JobStatus["outputs"] }): boolean =>
  followedJob(job) ? false : job.documents ? job.documents !== "written" : job.outputs !== undefined && !("document" in job.outputs) && !("document_source" in job.outputs);
const order = (id: RunStepId) => RUN_STEPS.findIndex((s) => s.id === id);

export type StepState = "done" | "current" | "waiting" | "stopped";
/** Each step's state for a job: everything before the job's step done, its step current (or stopped), the rest waiting. */
export function runSteps(job: Pick<JobStatus, "state" | "stage" | "documents"> & { outputs?: JobStatus["outputs"]; stages?: string[] }): { id: RunStepId; label: string; state: StepState }[] {
  const followed = followedJob(job);
  const stepOf = (j: Pick<JobStatus, "state" | "stage">): RunStepId => {
    const step = stepOfJob(j);
    return followed && step === "report" ? "post" : step; // no report is written of it: its last stage is the end of post-processing
  };
  const at = job.state === "queued" ? "queued" : job.state === "done" ? null : stepOf(job);
  return RUN_STEPS.filter((s) => !(followed && s.id === "report")).map((s) => {
    if (at === null) return { ...s, state: s.id === "report" && reportMissing(job) ? "stopped" : "done" };
    const k = order(s.id), here = order(at);
    const state: StepState = k < here ? "done" : k > here ? "waiting" : job.state === "stopped" || job.state === "refused" ? "stopped" : "current";
    return { ...s, state };
  });
}

/** How many jobs are ahead of a queued one, read from the API's message ("queued; 2 ahead", or the older "…; 2 job(s) ahead…"). */
export function queueAhead(message: string | null | undefined): number | null {
  const m = message?.match(/(\d+)\s+(?:job\(s\)\s+)?ahead/);
  return m ? Number(m[1]) : null;
}

/** The run in a few words: "Queued (1 ahead)", "Solving", "Done", "Stopped". */
export function runHeadline(job: Pick<JobStatus, "state" | "stage" | "message" | "result" | "documents"> & { outputs?: JobStatus["outputs"]; stages?: string[] }): string {
  if (job.state === "queued") {
    const ahead = queueAhead(job.message);
    return ahead ? `Queued (${ahead} ahead)` : "Queued";
  }
  if (job.state === "running") return job.stage === FOLLOWED_STAGE ? "Solving with nonlinear geometry" : RUN_STEPS[order(stepOfStage(job.stage))].doing;
  if (job.state === "done") return reportMissing(job) ? "Done, report not written" : "Done";
  if (job.state === "refused") return "Not started";
  return "Stopped";
}

const STEP_WORDS: Record<RunStepId, string> = { queued: "before it started", meshing: "while meshing", solving: "while solving", post: "during post-processing", report: "while writing the report" };

/** What went wrong and what to do next, in plain words; the pipeline's own message only when it is fit to show. */
export function runProblem(job: Pick<JobStatus, "state" | "stage" | "message" | "documents"> & { outputs?: JobStatus["outputs"]; stages?: string[] }): string | null {
  if (job.state === "refused") {
    const said = customerText(job.message);
    return `The analysis did not start${said ? `: ${said.replace(/\.$/, "")}` : ""}. Check the setup and run it again.`;
  }
  if (job.state === "stopped") {
    // a solve with nonlinear geometry that stopped on the way says how far it came and what to try (ADR-0142): a plate that buckles or
    // snaps through stops so, and running it again as it is would stop again
    const followed = customerText(job.message?.match(/the solve with nonlinear geometry (?:reached|stopped)[^\n]*$/)?.[0]);
    if (followed) return `${sentence(followed.replace(/\.$/, ""))}. Or turn nonlinear geometry off in the Analysis step.`;
    return `The analysis stopped ${STEP_WORDS[stepOfJob(job)]}. Run it again; if it stops again, contact us.`;
  }
  if (job.state === "done" && reportMissing(job)) return "The results are ready, but the report could not be written. Run the analysis again to retry.";
  return null;
}

/** One line on what the run has done so far, under the headline. */
export function runDetail(job: Pick<JobStatus, "state" | "stage" | "result"> & { message?: string | null; stages?: string[]; documents?: string | null }): string {
  if (job.state === "queued") {
    const ahead = queueAhead(job.message);
    return ahead ? `Waiting for the ${ahead === 1 ? "run" : `${ahead} runs`} ahead.` : "The analysis starts in a moment.";
  }
  if (job.state !== "running") return "";
  const step = stepOfStage(job.stage);
  if (job.stage === FOLLOWED_STAGE) return "Following the plate's shape as the load rises, in ten levels. This takes longer than a linear solve.";
  if (followedJob(job)) return job.result ? "Results are ready." : "The linear solve comes first, as the check of the model. Nonlinear geometry follows.";
  if (job.result || step === "report") return "Results are ready. The report follows.";
  if (step === "post") return "Checking the result against the reference solver.";
  return "Results appear as soon as the solve finishes.";
}

// --------------------------------------------------------------------------------------------------------------- verification

export type Verification = { line: string; verified: boolean; /** said as a plain note, neither a pass nor a warning */ note?: boolean };
/** What stands behind an answer with nonlinear geometry, in one line: one solver, held to published problems; no second solver checks it. */
export const FOLLOWED_CHECK = "Nonlinear geometry: one solver gives this answer, checked against published large-deflection problems. No second solver checks it.";
/** What a run with nonlinear geometry lacks, said under its curve: no mesh study is made of it (the study is the linear solve's), and the
 * peak stress beside a held edge rises as the mesh is refined (ADR-0142: a clamped plate's failure index 0.126, 0.186, 0.227 on 8, 16
 * and 32 elements a side, its deflection the same to 0.1 %). */
export const FOLLOWED_MESH = "No mesh study is made of this run. The deflection settles on a coarse mesh; a peak stress beside a held edge rises as the mesh is refined, so solve again with a smaller element size before relying on the failure index.";
/** How a done run's result line begins when its second solver did not finish: the reason follows, in a customer's words
 * (fea/tools/run_coupon.py, NOT_RUN; ADR-0064 amendment 4). Our engine's result stands; the check is open. */
export const NOT_RUN = "the second solver's check not run: ";
/** A share as the page says it, by the site's one number rule: in percent below one ("18.72 %"), else as a multiple ("2.456 times"), as
 * the quality check and the explanation say it (`share_words` in fea/src/anisotropy_fea/qa.py). */
export function shareWords(share: number): string {
  return share >= 1 ? `${formatNumber(share, { zeros: false })} times` : `${formatNumber(100 * share, { zeros: false })} %`;
}

/** How far a thick laminate's ply stresses can be off, by the size of its shear's share (ADR-0053 amendment 9; `off_by` in
 * fea/src/anisotropy_fea/explain.py). */
export function offBy(share: number): string {
  return share >= 1.5 ? "tens of percent" : share >= 0.5 ? "ten percent or more" : "several percent";
}

/** A shell that is thick for its first-order theory, in one line (ADR-0053 amendment 5); null when it is not, or the result says nothing. */
export function thickShellLine(thickness: { shear_share: number; limit: number; thick: boolean; direction_spread?: number | null } | null | undefined): string | null {
  if (!thickness?.thick) return null;
  const spread = thickness.direction_spread;
  return `Thick for a shell: the shear through the laminate's thickness stores ${shareWords(thickness.shear_share)} as much energy as its bending `
    + `(above ${shareWords(thickness.limit)}), so its ply stresses can be off by ${offBy(thickness.shear_share)}; a model with each ply as a solid is the check.`
    + (spread != null && spread >= SPREAD_FROM ? ` ${spreadSentence(spread)}` : "");
}

/** On a thick laminate, the share of its plies' shear flexibility that the shell's one shear stiffness cannot follow is said from 1 % of
 * its mean (ADR-0053 amendment 8), in the words of the explanation and the check (`spread_sentence` in fea/src/anisotropy_fea/explain.py). */
export const SPREAD_FROM = 0.01;
export function spreadSentence(spread: number): string {
  return "The shell carries the shear through the thickness in one stiffness, taken in the laminate's own axes; this laminate's plies change "
    + `their shear flexibility with direction by up to ${formatNumber(100 * spread, { zeros: false })} % more than one stiffness can follow, so `
    + "the shear's part of the answer is uncertain by about that much.";
}

/** What the second solver's differences are on a laminate thick for a shell (ADR-0053 amendment 6): expected, not a warning. Its shell, one
 * brick through the laminate, is stiffer through the thickness than the first-order theory ours keeps, so the two differ there by design
 * (the part flow's twin says the same since ADR-0182 amendment 7). It never says which is nearer the three-dimensional answer. */
export const BY_DESIGN = "A second solver differs, as expected on a laminate this thick: its shell is stiffer through the thickness than the "
  + "shell theory this answer uses, so the two differ by design.";

/** The second solver's line as the run shows it, its tone, and what goes one tap down. On a thick shell (ADR-0053 amendment 6) a warning
 * (neither verified nor a note) becomes a plain note that says the two differ by design, shown after the thickness line, and the values
 * that differ go under it; otherwise the line as `verificationOf` gives it: verified, a note, or a warning. */
export type CheckShown = { line: string; tone: "ok" | "note" | "warn"; differences: string | null };
export function checkShownOf(check: Verification, thick: string | null): CheckShown {
  if (check.verified) return { line: check.line, tone: "ok", differences: null };
  if (check.note) return { line: check.line, tone: "note", differences: null };
  if (thick) return { line: BY_DESIGN, tone: "note", differences: `${check.line.replace(/[.\s]*$/, "")}.` };
  return { line: check.line, tone: "warn", differences: null };
}

/** The reference solver's check in one line, from the summary the package wrote when it is there, else from the result line the
 * pipeline reported ("57 of 57 recorded values agree with …"); null before the reference solver has run. "Verified" only when every
 * value agrees; otherwise the line says how many did and, from the summary, which values differ and by how much against the largest
 * compared beside them, and `verified` is false so the page does not show it as a pass. `brief`, the
 * product's view: no counts, which a customer is not asked to judge (the founder, 2026-11-17: "something the user shouldn't be trying to
 * verify"), only whether a second solver agrees and, where it does not, which values differ and their share of the largest of their kind
 * (the founder, 2026-12-02: "Name the values in the warning"; ADR-0137 amendment 1). */
export function verificationOf(result: string | null | undefined, beside?: { agree: string; tolerance: number; differs?: string | null; differs_brief?: string | null } | null,
  brief = false, firstMesh: string | null = null): Verification | null {
  const found = verificationLine(result, beside, brief);
  // an open-hole coupon whose hole rows were refined until its answer settled (ADR-0030 amendment 13), or a bending coupon whose mesh was
  // (amendment 16): the second solver solved the study's first mesh, so the line says so and never reads as a check of the mesh the answer is on
  if (!found || firstMesh === null || found.note) return found;
  // a line that names what differs keeps it after its verb, so the mesh goes before the verb, never between "differs on" and its values
  if (found.line.startsWith(DIFFERS_ON)) {
    return { ...found, line: `A second solver, run on the first mesh ${firstMesh} and not the finer one the answer is on, differs on ${found.line.slice(DIFFERS_ON.length)}` };
  }
  const where = ` on the first mesh ${firstMesh}, not the finer one the answer is on`;
  return { ...found, line: found.line.replace(/^(Checked by a second solver|Verified against reference solver|Reference solver check)/, `$1${where}`) };
}
const DIFFERS_ON = "A second solver differs on ";

/** What a preview's answer says of itself (ADR-0086): run the analysis to verify it. An open-hole coupon's preview is on the rows round its
 * hole as built, and the run refines them until the answer settles before it answers (ADR-0030 amendment 13), or with no criterion until
 * the peak stress at the hole settles (amendment 14); a bending coupon's preview is on its mesh as built, and the run refines it until the
 * answer and how the strip bends settle (amendment 16). Their own words say which. */
type Couponed = { coupon?: { kind?: string | null } | null; summary?: { verdict?: unknown; applied?: { control?: string } | null } | null } | null | undefined;
export const PREVIEW_NOTE = "preview, run the analysis to verify";
const BENDING_KINDS = ["three_point_bending", "four_point_bending"];
/** What a run settles on an open-hole coupon by refining the rows round its hole: the answer where a criterion gives one, the peak stress at
 * the hole where none does (a result with no verdict, ADR-0030 amendment 14); null for any other coupon. */
export function holeSettles(fields: Couponed): string | null {
  if (fields?.coupon?.kind !== "open_hole_tension") return null;
  return fields.summary && !fields.summary.verdict ? "the peak stress at the hole" : "the answer";
}
/** The mesh a preview is on where the run refines it, and what the run settles there, with its verb: an open-hole coupon's (`holeSettles`)
 * or a bending coupon's, whose answer (with no criterion, the largest stress along the fibres under the nose) and deflection under the nose
 * (under a set travel, the force on the nose) settle together (ADR-0030 amendment 16); null for any other coupon. */
function refinedBy(fields: Couponed): { mesh: string; until: string } | null {
  const hole = holeSettles(fields);
  if (hole) return { mesh: "the first mesh round the hole", until: `${hole} settles` };
  if (!BENDING_KINDS.includes(fields?.coupon?.kind ?? "")) return null;
  const answer = fields?.summary && !fields.summary.verdict ? "the largest stress along the fibres under the loading nose" : "the answer";
  const bend = fields?.summary?.applied?.control === "displacement" ? "the force on the loading nose" : "the deflection under the loading nose";
  return { mesh: "the first mesh", until: `${answer} and ${bend} settle` };
}
export function previewNote(fields: Couponed): string {
  const by = refinedBy(fields);
  return by ? `preview on ${by.mesh}: the run refines it until ${by.until}` : PREVIEW_NOTE;
}
/** The same as a sentence, as the working's note ends: "Preview: run the analysis to verify." */
export function previewSentence(fields: Couponed): string {
  const by = refinedBy(fields);
  return by ? `Preview on ${by.mesh}: the run refines it until ${by.until}.` : "Preview: run the analysis to verify.";
}

/** What the preview's banner says after its time: a linear preview of a plate with nonlinear geometry that the run's answer will differ from
 * (ADR-0142), a preview on a mesh the run refines (ADR-0030 amendments 13 and 16), else that the run verifies it. */
export function previewBanner(fields: Couponed, linear: boolean): string {
  if (linear) return "Nonlinear geometry is on: Run analysis follows the plate's shape, and its answer will differ from this one.";
  const by = refinedBy(fields);
  if (by) return `This is on ${by.mesh}: Run analysis refines it until ${by.until}, then verifies it and writes the report.`;
  return "Run the analysis to verify it and write the report.";
}

/** The study's first mesh, the second solver's, where the run refined past it, in words that follow "on the first mesh": an open-hole
 * coupon's nodes round its hole (ADR-0030 amendment 13), "round the hole (64 nodes)", or a bending coupon's elements (amendment 16),
 * "(384 elements)"; null otherwise. */
type Meshed = { first: { elements: number }; mesh: { elements: number } } | null;
type Studied = { hole_study?: { first: { nodes: number }; rows: { nodes: number } } | null; bend_study?: Meshed; plate_study?: Meshed };
export function firstMeshOf(summary: Studied | null | undefined): string | null {
  const hole = summary?.hole_study, mesh = summary?.bend_study ?? summary?.plate_study; // a plate's, as a bending coupon's (amendment 17)
  if (hole && hole.first.nodes !== hole.rows.nodes) return `round the hole (${hole.first.nodes} nodes)`;
  if (mesh && mesh.first.elements !== mesh.mesh.elements) return `(${mesh.first.elements} elements)`;
  return null;
}

function verificationLine(result: string | null | undefined, beside: { agree: string; tolerance: number; differs?: string | null; differs_brief?: string | null } | null | undefined,
  brief: boolean): Verification | null {
  // nonlinear geometry (ADR-0142): the counts in its result line are of the linear check of the model, not of the answer shown, which one
  // solver gives. Said as it is, and never as a pass.
  if (result?.startsWith("nonlinear geometry")) return { line: FOLLOWED_CHECK, verified: false, note: true };
  // the second solver did not finish (ADR-0064 amendment 4): said with why, never as a pass, and with no count to read
  if (result?.startsWith(NOT_RUN)) {
    const why = result.slice(NOT_RUN.length);
    return { line: brief ? `Not checked by a second solver: ${why}` : `Reference solver check not run: ${why}`, verified: false };
  }
  const counted = beside && /\d+\s+of\s+\d+/.test(beside.agree) ? beside.agree.match(/(\d+)\s+of\s+(\d+)/)
    : result?.match(/(\d+)\s+of\s+(\d+)\s+recorded values agree/);
  if (!counted) return null;
  const [agree, of] = [Number(counted[1]), Number(counted[2])];
  if (brief) return agree === of && of > 0 ? { line: "Checked by a second solver", verified: true }
    : { line: beside?.differs_brief ? `A second solver differs on ${beside.differs_brief}` : "A second solver differs on some values: treat this result with care",
      verified: false };
  const how = beside && /\d+\s+of\s+\d+/.test(beside.agree) ? `within ${Number((100 * beside.tolerance).toPrecision(3))} %` : "agree";
  return agree === of && of > 0
    ? { line: `Verified against reference solver: ${agree} of ${of} values ${how}`, verified: true }
    : { line: `Reference solver check: ${agree} of ${of} values ${how}` + (beside?.differs ? `. ${beside.differs}` : ""), verified: false };
}

/** The run's state in the side panel: the plain problem when it ended badly, else done with where the files are, else the headline. No
 * position words: below 1100 px the results sit under the setup, not in a centre column (audit fea-run-50). */
export function runStatus(job: Parameters<typeof runProblem>[0] & Pick<JobStatus, "result">, filesUnder: string): string {
  return runProblem(job) ?? (job.state === "done" ? (followedJob(job) ? "Done. No report is written of a run with nonlinear geometry."
    : `Done. Download the report and files under ${filesUnder}.`)
    : `${runHeadline(job)}${job.state === "running" ? "…" : "."}`);
}

// --------------------------------------------------------------------------------------------------------------- the downloads

/** The files a job offers, in the order the page lists them, with their plain names (ADR-0091). The keys are the pipeline's. */
export const DOWNLOAD_LABELS: [string, string][] = [
  ["document", "Report (PDF)"],
  ["package", "Full package (ZIP)"],
  ["abaqus_deck", "Abaqus input file (.inp)"],
  ["prepomax_deck", "Reference solver input (.inp)"],
  ["prepomax_results", "Reference solver results (.frd)"],
];
/** What a customer downloads (decision D4, ADR-0091 amendment 2): the report and the solver input. The full package, the reference solver's
 * input and its results are the team's verification material, offered only where every test is (the development switch). */
export const CUSTOMER_DOWNLOADS: readonly string[] = ["document", "abaqus_deck"];
/** The files offered, in order: the customer's, or every one with the development switch on. */
export const downloadsFor = (all: boolean): [string, string][] => DOWNLOAD_LABELS.filter(([key]) => all || CUSTOMER_DOWNLOADS.includes(key));
/** A report written when someone asks for it (ADR-0064 amendment 3): the run is done, kept what its report is typeset from, and has no
 * PDF yet. The page then offers "Report (PDF)" as a button that asks for it. */
export const reportOnRequest = (job: Pick<JobStatus, "state" | "outputs"> | null | undefined): boolean =>
  Boolean(job) && job!.state === "done" && !("document" in job!.outputs) && "document_source" in job!.outputs;
/** What the page says beside a report that is asked for: before the click, while it is written, and when a try failed. */
export const REPORT_WORDS = {
  idle: "Written when you ask for it, in about half a minute.",
  writing: "Writing the report. It downloads when it is ready, in about half a minute.",
  failed: "The report could not be written. Try again; if it keeps failing, contact us.",
} as const;
export type ReportState = keyof typeof REPORT_WORDS;
/** The files a job offers to download: none while it runs, since its files are still being written and stored and a link would fail
 * (ADR-0064 amendment 2); once it has ended, those of `downloadsFor` it made, and the report when it is written on request. */
export const downloadable = (job: Pick<JobStatus, "state" | "outputs"> | null | undefined, all: boolean): [string, string][] =>
  job && (job.state === "done" || job.state === "stopped")
    ? downloadsFor(all).filter(([key]) => key in job.outputs || (key === "document" && reportOnRequest(job))) : [];
/** The neutral name a file is asked for by (ADR-0091 amendment 2): what it is, not the program it is for; the API maps it back. */
export const FILE_URL_KEY: Record<string, string> = { abaqus_deck: "solver_input", prepomax_deck: "reference_input", prepomax_results: "reference_results" };
const DOWNLOAD_SUFFIX: Record<string, string> = {
  document: "_report.pdf", package: "_package.zip", abaqus_deck: "_solver.inp", prepomax_deck: "_reference.inp", prepomax_results: "_reference.frd",
  abaqus_build: "_build.py", // the script that builds the coupon in Abaqus/CAE: offered on the Abaqus card alone, never in the list of files
};

/** What a downloaded file is called: the standard and the layup, then what it is, e.g. `D3039_[45,0,-45,90]s_report.pdf`; the plies are
 * parted by commas, so a −45 ply reads as one (audit fea-run-39). Only letters, digits and `_ . , ( ) [ ] + -` survive, which the API
 * accepts as a file name. */
export function downloadName(key: string, coupon: { standard?: string | null; test?: string | null; layup?: string | null }): string {
  const standard = coupon.standard?.match(/\bD\d{3,4}\b/)?.[0];
  const test = (coupon.test ?? "").split(/\s+/).filter(Boolean).map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join("");
  const layup = (coupon.layup ?? "").replace(/±/g, "+-").replace(/\//g, ",").replace(/\s+/g, "");
  const base = [standard ?? (test || "Coupon"), layup].filter(Boolean).join("_").replace(/[^A-Za-z0-9_.,()[\]+-]/g, "-");
  return `${base.slice(0, 100)}${DOWNLOAD_SUFFIX[key] ?? ""}`;
}

// ------------------------------------------------------------------------------------------- what is held and what is loaded

/** The mesh's set names in words (audit fea-run-16): the grips, the supports and the loading noses; a plate's own region names as written. */
const SET_WORDS: Record<string, string> = { "Grip-Bottom": "bottom grip", "Grip-Top": "top grip", "Support-Left": "left support", "Support-Right": "right support",
  "Pin-Left": "left pin", "Pin-Right": "right pin" };
export const setWords = (set: string): string => SET_WORDS[set] ?? (/^Nose/.test(set) ? "loading nose" : set);

/** A held set in one line, every direction it holds merged: "Bottom grip: fixed (encastre)", "Top grip: free to move along the coupon
 * only", or the directions ("Left support: held along z"), with Abaqus's name when it has one ("held along x, y, z (pinned)").
 * `dofs` 1-3 are x, y, z and 4-6 the rotations about them; y runs along a coupon. */
export function heldWords(set: string, dofs: number[], directions: string[]): string {
  const held = new Set(dofs);
  const name = sentence(setWords(set));
  if ([1, 2, 3, 4, 5, 6].every((d) => held.has(d))) return `${name}: fixed (encastre)`;
  if (!held.has(2) && [1, 3, 4, 5, 6].every((d) => held.has(d))) return `${name}: free to move along the coupon only`;
  const named = ABAQUS_NAMES.find(([of]) => of.length === held.size && of.every((d) => held.has(d)))?.[1];
  return `${name}: held along ${[...new Set(directions)].join(", ")}${named ? ` (${named})` : ""}`;
}

/** The boundary conditions Abaqus has a name for, by the directions they hold (ADR-0110): said beside the directions, never in place of them. */
const ABAQUS_NAMES: [number[], string][] = [[[1, 2, 3], "pinned"], [[1, 5, 6], "XSYMM"], [[2, 4, 6], "YSYMM"], [[3, 4, 5], "ZSYMM"]];

/** What a loaded set does, in the words the results use: "Top grip: pulled 1 mm along the coupon", "Top grip: pulled by 10000 N along the
 * coupon"; a load across or out of the plane names its direction. */
export function loadWords(load: { set: string; control: string; dof: number; direction: string; value: number; unit: string }): string {
  const name = sentence(setWords(load.set));
  const printed = (value: number) => formatNumber(value, { zeros: false }); // a readout: no trailing zeros
  const amount = `${printed(Math.abs(load.value))} ${load.unit}`;
  if (load.dof === 2 && (load.control === "displacement" || load.control === "force")) {
    const verb = load.value < 0 ? "pushed" : "pulled";
    return `${name}: ${verb} ${load.control === "force" ? "by " : ""}${amount} along the coupon`;
  }
  return `${name}: ${load.control} ${printed(load.value)} ${load.unit} along ${load.direction}`;
}
