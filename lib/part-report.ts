/**
 * The report of a damaged part (ADR-0237 amendment 4): its last solved run laid out for paper, with every run before it. It holds no
 * number of its own: each load, size and count is read from the answer of the run named beside it, written as the page writes it
 * (ADR-0001), the setup is the one that run was started on, and every value nobody stated, everything the loads rest on and everything
 * left out is said with the runs it belongs to. Pure, so `tests/part-report.test.ts` holds it.
 */
import { asSolved, changesOf, list, unsolvedChange, type Change, type DamageRun, type RunRead } from "./part-changes";
import {
  capital, changedSince, damageAnswer, ESTIMATE, handLine, lengthShown, materialLine, materialValueLines, nearLine, notSince, outOf, readsHigh, said, stateOf, suggestedRows,
  type DamageAnswer, type DamagedPart, type DamagePatch, type DamageSaid,
} from "./part-damage";
import { DRAWN_FROM, inchesFirst } from "./part-inches";
import { criterionWords, setupRows } from "./part-page";
import type { Sources } from "./one-tree";
import type { PartMap, PartSetup } from "./studio-api";
import { shown } from "./wing";

/** A line said by one run's answer or by several, with which. */
export type SaidByRuns = { text: string; runs: number[] };
export type ReportGroup = { id: string; heading: string; lines: SaidByRuns[] };
/** One thing of the setup the reported run was started on; `from`: whose words set it, null where that is not known any more. */
export type ReportSetupRow = { id: string; name: string; is: string; from: string | null };
/** A run as a column: its values by the row's id, or why it has none. */
export type ReportColumn = { n: number; values: Record<string, string> | null; says: string | null };
export type ReportRun = { n: number; job: string; at: string | null; ask: string; seconds: number | null; elements: string | null; notes: string[]; high: string | null; says: string | null };
export type PartReport = {
  /** the run reported, the last one solved */ run: number; title: string; result: DamagedPart; said: DamageSaid; answer: DamageAnswer; estimate: string | null; /** the reported run's loads may read too high */ high: string | null;
  /** what the model reads near a held edge, and the check by hand, as the page's details say them */ near: string | null; hand: string | null;
  /** what the reader must know before any number: a change or a run that these loads do not hold */ stands: string[];
  setup: ReportSetupRow[]; rows: { id: string; name: string }[]; columns: ReportColumn[]; runs: ReportRun[];
  assumed: ReportGroup[]; notWorked: SaidByRuns[]; /** how many earlier runs the model holds no more */ dropped: number;
};

const saidBy = (run: DamageRun): DamageSaid => ({ reference: run.reference, inches: run.inches });
const solvedOf = (run: RunRead): DamagedPart | null => (run.now?.state === "done" ? run.now.result : null);

/** "run 4", "runs 1 to 3", "runs 1, 2 and 4". */
export function runsWords(runs: readonly number[]): string {
  if (runs.length === 1) return `run ${runs[0]}`;
  const unbroken = runs.length > 2 && runs.every((n, i) => i === 0 || n === runs[i - 1] + 1);
  return `runs ${unbroken ? `${runs[0]} to ${runs.at(-1)}` : list(runs.map(String))}`;
}

/** Each line once, in the order first said, with every run that says it. */
function together(said: readonly { n: number; lines: readonly string[] }[]): SaidByRuns[] {
  const out = new Map<string, number[]>();
  for (const { n, lines } of said) for (const text of new Set(lines)) out.set(text, [...(out.get(text) ?? []), n]);
  return [...out].map(([text, runs]) => ({ text, runs }));
}

const ended = (words: string): string => (/[.?!]$/.test(words) ? words : `${words}.`);

/** The adhesive as the run used it: its values and where they come from; the bond line and Poisson's ratio stand apart, as the source does not give them. */
function adhesiveLine(patch: DamagePatch, run: DamageRun): string {
  const g = patch.adhesive, stated = (run.asked.patch?.adhesive ?? {}) as { poisson?: unknown };
  const values = [...(g.shearModulus === null ? [] : [`shear modulus ${shown(g.shearModulus, 4)} MPa`]), ...(g.shearStrength === null ? [] : [`shear strength ${shown(g.shearStrength, 4)} MPa`])];
  return [ended(`${capital(g.name ?? "the adhesive you stated")}${values.length ? `: ${values.join(", ")}` : ""}${g.source ? ` (${g.source}; measured values, not design allowables)` : ""}`),
    ...(g.thickness === null ? [] : [`Bond line ${said(lengthShown(g.thickness, run.inches, 3))} thick.`]),
    ...(g.poisson === null ? [] : [`Poisson's ratio ${shown(g.poisson, 3)}${typeof stated.poisson === "number" ? ", as stated" : ", assumed: nobody stated it"}.`])].join(" ");
}

const criterionLine = (setup: PartSetup, result: DamagedPart): string => (setup.criterion ? `${capital(criterionWords(setup.criterion))}, as stated in the setup.`
  : `${capital(criterionWords(result.criterion))}: no criterion was stated.`);

/** Whose words set a thing of the setup, as long as the thing is still the one the run was started on. */
function fromWords(id: string, sources: Sources, same: boolean): string | null {
  const from = same ? sources[id] : undefined;
  return !from ? null : from.source === "said" ? (from.quote ? `You: “${from.quote}”` : "You") : from.source === "file" ? "The file" : from.source === "rule" ? "Our rule" : "The assistant, approved by you";
}

function setupOf(setup: PartSetup, now: PartSetup, sources: Sources): ReportSetupRow[] {
  const then = setupRows(setup, null), today = setupRows(now, null);
  const zero = new Map(setup.regions.flatMap((r) => { const way = r.zero_degrees ? alongWords(r.zero_degrees) : null; return way ? [[r.id, `. 0° runs along ${way} in the file's axes, and an angle turns right-handed about the way out of side A`] as const] : []; }));
  const row = <R extends { id: string }>(rows: readonly R[], current: readonly R[], name: (r: R) => string, is: (r: R) => string): ReportSetupRow[] => rows.map((r) => ({
    id: r.id, name: name(r), is: is(r), from: fromWords(r.id, sources, JSON.stringify(current.find((c) => c.id === r.id)) === JSON.stringify(r)) }));
  return [
    ...row(then.regions, today.regions, (r) => `Layup of ${r.walls}`, (r) => `${r.layup}, ${r.detail}, read as listed from side A${zero.get(r.id) ?? ""}`),
    ...row(then.materials, today.materials, (r) => `Material ${r.name}`, (r) => r.constants),
    ...row(then.supports, today.supports, (r) => `Support ${r.id}`, (r) => `${capital(r.holds)}, on ${r.on}`),
    ...row(then.loads, today.loads, (r) => `Load ${r.id}`, (r) => `${r.is}, on ${r.on}`),
  ];
}

/** A direction in the file's axes: "+y", or its three parts where it lies along none. */
function alongWords(v: readonly number[]): string | null {
  const size = Math.hypot(...v);
  if (v.length !== 3 || !(size > 0)) return null;
  const k = v.findIndex((x) => Math.abs(x) / size > 0.9999);
  return k < 0 ? `(${v.map((x) => shown(x / size, 3)).join(", ")})` : `${v[k] < 0 ? "−" : "+"}${"xyz"[k]}`;
}

/** The part's own size and where the damage is; the part is said only while it is drawn at the sizes the run was started on. */
function placeOf(run: DamageRun, result: DamagedPart, map: PartMap | null, sizes: DamageRun["sizes"], words: string | null): ReportSetupRow[] {
  const same = JSON.stringify(Object.entries(run.sizes ?? {}).sort()) === JSON.stringify(Object.entries(sizes ?? {}).sort());
  const [x, y, z] = result.damage.at_mm.map((v) => shown(v, 4));
  const way = same || !run.sizes ? outOf(map, result.damage.wall, "side_a") : null, out = way && alongWords(way);
  return [...(map && (same || !run.sizes) ? [{ id: "part", name: "Part", is: inchesFirst(capital(map.kind.says), run.inches), from: words ? `You: “${words}”` : "The file" }] : []),
    { id: "place", name: "Damage", is: `On ${result.damage.wall}, centred at x ${x}, y ${y}, z ${z} mm in the file's axes`, from: "Your words, listed with the runs" },
    ...(out ? [{ id: "side", name: "Side A", is: `The side of ${result.damage.wall} that faces ${out} in the file's axes`, from: "Our rule: a file names no side" }] : [])];
}

/** What stands between the reported run and the part as it is now. */
function standsOf(runs: readonly RunRead[], changes: readonly Change[], at: number, setup: PartSetup, sizes: DamageRun["sizes"]): string[] {
  const later = changes.slice(at + 1).map((c) => `Run ${c.n} was asked for after it and ${c.state === "working" ? "is not solved yet" : "was not solved"}. ${ended(c.says ?? "")} No load here includes it.`);
  // the part may have changed since the reported run by a run that failed, or by a change nobody ran
  const last = runs[at], since = changedSince(last.setup, setup);
  const waiting = later.length ? (since ? `${notSince(since)} No load here includes it.` : null) : unsolvedChange(runs, setup, sizes);
  return [...later, ...(waiting ? [waiting] : [])];
}

/** The report of the last solved run, or null while none is solved. `setup`, `sizes` and `sources` are the part's as it is now: they say
 * what is not in the loads and whose words set each thing. */
export function partReport(given: { runs: readonly RunRead[]; setup: PartSetup; sizes: DamageRun["sizes"]; sources: Sources; map: PartMap | null; file: string | null }): PartReport | null {
  const { runs, setup, sizes, sources, map } = given;
  const at = runs.findLastIndex((r) => solvedOf(r) !== null);
  if (at < 0) return null;
  const run = runs[at], result = solvedOf(run)!, words = saidBy(run);
  const changes = changesOf(runs);
  const solved = runs.flatMap((r) => { const found = solvedOf(r); return found ? [{ n: r.n, run: r, result: found }] : []; });
  const each = (f: (s: (typeof solved)[number]) => readonly string[]) => together(solved.map((s) => ({ n: s.n, lines: f(s) })));
  const patches = (f: (p: DamagePatch, s: (typeof solved)[number]) => readonly string[]) => each((s) => (s.result.patch ? f(s.result.patch, s) : []));
  const rows = new Map<string, string>();
  const columns = runs.map((r, i): ReportColumn => {
    const own = asSolved(r);
    for (const x of own ? [...own.sizes, ...own.loads] : []) rows.set(x.id, x.name);
    return { n: r.n, values: own ? Object.fromEntries([...own.sizes, ...own.loads].map((x) => [x.id, x.is])) : null, says: own ? null : changes[i].says };
  });
  const groups: ReportGroup[] = [
    { id: "chosen", heading: "Chosen because nobody stated it", lines: patches((p) => [
      ...suggestedRows(p).map((r) => ended(`${r.name}: ${r.why}`)),
      `The patch's plies: the same material and angles as the plies cut out${p.cover ? "" : ", with no cover ply over them"}.`]) },
    { id: "adhesive", heading: "Adhesive", lines: patches((p, s) => [adhesiveLine(p, s.run)]) },
    { id: "material", heading: "Ply materials", lines: each((s) => [...materialValueLines(s.result), materialLine(s.result)]) },
    { id: "criterion", heading: "Failure criterion", lines: each((s) => (s.result.criterion || s.run.setup.criterion ? [criterionLine(s.run.setup, s.result)] : [])) },
    { id: "basis", heading: "How the loads are found", lines: each((s) => s.result.basis) },
    { id: "near", heading: "Beside the supports and the loaded edges", lines: each((s) => { const line = nearLine(s.result, saidBy(s.run)); return line ? [line] : []; }) },
  ];
  return {
    run: run.n, title: `Damage and repair of ${given.file?.replace(/\.(step|stp)$/i, "") || "the part"}`, result, said: words, answer: damageAnswer(result, map, words),
    estimate: stateOf(result, "repaired") ? ESTIMATE : null, high: readsHigh(result), near: nearLine(result, words), hand: handLine(result, words), stands: standsOf(runs, changes, at, setup, sizes), setup: [...placeOf(run, result, map, sizes, sources[DRAWN_FROM]?.quote ?? null), ...setupOf(run.setup, setup, sources)],
    rows: ["damage", "patch", "layup", "material", "mesh", "undamaged", "damaged", "repaired", "adhesive"].flatMap((id) => (rows.has(id) ? [{ id, name: id === "repaired" ? `${rows.get(id)!}, if the bond holds` : rows.get(id)! }] : [])), columns,
    runs: runs.map((r, i) => ({ n: r.n, job: r.job, at: r.at, ask: r.ask, seconds: changes[i].seconds, elements: columns[i].values?.mesh ?? null, notes: changes[i].notes, high: changes[i].high, says: changes[i].state === "solved" ? null : changes[i].says })),
    assumed: groups.filter((g) => g.lines.length), notWorked: each((s) => s.result.notWorked), dropped: runs[0].n - 1,
  };
}

export const COLUMNS = 3;
/** The runs' columns a table at a time, so a sheet of paper holds each. */
export const tablesOf = (columns: readonly ReportColumn[], most = COLUMNS): ReportColumn[][] => Array.from({ length: Math.ceil(columns.length / most) }, (_, i) => columns.slice(i * most, (i + 1) * most));
