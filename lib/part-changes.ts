/**
 * The list of changes of a damaged part (ADR-0237 amendment 3): every run that worked its damage, in order, each with when it was asked
 * for, how long it took, what differs from the run before it, and its loads beside that run's. The list holds which run, on which setup
 * and in whose words; every size and load is read from the run's own answer each time, so none can differ from what was solved
 * (ADR-0001). Pure, so `tests/part-changes.test.ts` holds it.
 */
import {
  changedSince, damageRefusedWords, damageWords, lengthShown, loadShown, readDamageAsk, readReference, readsHigh, said, stateOf, upTo,
  type DamagedPart, type DamagedStateName, type DamagePatch, type DamageSaid, type PartDamageAsk, type PartDamageJob,
} from "./part-damage";
import type { ReferenceLoad } from "./part-page";
import type { PartSetup } from "./studio-api";
import { shown } from "./wing";

/** One run of the damage as the model keeps it: its place in the list, its job, what it was asked with, the setup it was started on, the
 * named sizes the part was drawn at (null for a part with none), when (null for a run kept before the list was), and the sentence. */
export type DamageRun = {
  n: number; job: string; asked: PartDamageAsk; inches: boolean; reference: ReferenceLoad | null; setup: PartSetup; sizes: Record<string, number> | null;
  at: string | null; ask: string;
};
/** A run with its job as last read, null while it is not read yet. */
export type RunRead = DamageRun & { now: PartDamageJob | null };

export const MOST_RUNS = 20;
const MOST_BYTES = 800_000; // of the 2 MB a kept model may be: its map and its setup come first
const MOST_WORDS = 600;

/** A run put at the end of the list. */
export const withRun = <R extends DamageRun>(runs: readonly R[], run: Omit<R, "n">): R[] => [...runs, { ...run, ask: run.ask.trim().slice(0, MOST_WORDS), n: (runs.at(-1)?.n ?? 0) + 1 } as R];

/** The runs as the model keeps them: the newest, as many as fit; a run left out keeps its number, so the list says that some are. */
export function keptRuns(runs: readonly DamageRun[]): DamageRun[] {
  const out: DamageRun[] = [];
  let bytes = 0;
  for (const { n, job, asked, inches, reference, setup, sizes, at, ask } of [...runs].reverse()) {
    const run = { n, job, asked, inches, reference, setup, sizes, at, ask };
    bytes += JSON.stringify(run).length;
    if (out.length === MOST_RUNS || (out.length && bytes > MOST_BYTES)) break;
    out.unshift(run);
  }
  return out;
}

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
/** The runs of a kept model; one that does not read is left out, and its number with it. */
export function readRuns(raw: unknown): DamageRun[] {
  let last = 0;
  return (Array.isArray(raw) ? raw : []).flatMap((r): DamageRun[] => {
    const asked = isObject(r) ? readDamageAsk(r.asked) : null;
    if (!isObject(r) || !asked || typeof r.n !== "number" || r.n <= last || typeof r.job !== "string" || !isObject(r.setup) || !Array.isArray(r.setup.regions)) return [];
    const reference = readReference(r.reference);
    if (r.reference != null && !reference) return []; // its loads could be written wrong
    last = r.n;
    const sizes = isObject(r.sizes) && Object.values(r.sizes).every((v) => typeof v === "number") ? r.sizes as Record<string, number> : null;
    return [{ n: r.n, job: r.job, asked, inches: r.inches === true, reference, setup: r.setup as unknown as PartSetup, sizes,
      at: typeof r.at === "string" && !Number.isNaN(Date.parse(r.at)) ? r.at : null, ask: typeof r.ask === "string" ? r.ask : "" }];
  });
}

/** One thing of a run beside the run before it: `was` is null where it is the same, or where there is none before. */
export type ChangeRow = { id: string; name: string; was: string | null; is: string };
export type Change = {
  n: number; job: string; at: string | null; ask: string; seconds: number | null;
  /** the run it is held against: the last one before it that was solved; null for the first */ against: number | null;
  state: "solved" | "working" | "unsolved"; /** where it stands, or why it has no loads */ says: string | null;
  /** what differs, or for the first run what it was worked on */ sizes: ChangeRow[]; loads: ChangeRow[]; notes: string[];
  /** its loads may read too high, in the answer's own words */ high: string | null; /** the run before was solved on another kind of mesh at the steps' ends */ apart: boolean;
};

const LOADS: readonly [DamagedStateName | "adhesive", string][] = [["undamaged", "Undamaged"], ["damaged", "Damaged"], ["repaired", "With the patch"], ["adhesive", "Adhesive yields at"]];
export const list = (names: readonly string[]): string => (names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`);
const mostPerStep = (p: DamagePatch): number => (typeof p.pliesPerStep === "number" ? p.pliesPerStep : Math.max(...p.pliesPerStep));
const stepsWords = (p: DamagePatch): string => {
  const most = mostPerStep(p), least = typeof p.pliesPerStep === "number" ? most : Math.min(...p.pliesPerStep);
  return `${p.steps} ${p.steps === 1 ? "step" : "steps"} of ${least === most ? most : `${least} to ${most}`} ${most === 1 ? "ply" : "plies"}`;
};
const materialWords = (r: DamagedPart): string => (r.materials.length ? list(r.materials.map((m) => m.name ?? "the material you stated")) : "–");

/** What a run was worked on, each a line, as its own answer says it. */
function sizesOf(r: DamagedPart, inches: boolean): Record<string, { name: string; is: string }> {
  const d = r.damage, elements = stateOf(r, "repaired") ?? stateOf(r, "damaged")!;
  return {
    damage: { name: "Damage", is: `${said(lengthShown(d.diameter, inches))} across, ${d.through ? "right through" : `${d.pliesLost} ${d.pliesLost === 1 ? "ply" : "plies"} deep`}` },
    patch: { name: "Patch", is: r.patch ? `${said(lengthShown(r.patch.across, inches))} across, ${stepsWords(r.patch)}` : "None solved" },
    layup: { name: "Layup", is: `${d.plies} plies, ${said(lengthShown(d.thickness, inches))} thick` },
    material: { name: "Material", is: materialWords(r) },
    mesh: { name: "Mesh", is: `${elements.elements.toLocaleString("en-US")} elements` },
  };
}

/** A run's loads as its answer writes them, by name, "up to" and "about" with them. */
function loadsOf(r: DamagedPart, words: DamageSaid): Record<string, string> {
  const repaired = stateOf(r, "repaired");
  return Object.fromEntries(LOADS.flatMap(([id]): [string, string][] => {
    if (id === "adhesive") return repaired?.adhesive ? [[id, said(loadShown(repaired.adhesive, words))]] : [];
    const state = stateOf(r, id);
    return state ? [[id, said(upTo(state, loadShown(state.carries, words)))]] : [];
  }));
}

/** Whether two runs' loads were read on different elements at a step's end: one worked before they followed its plies, the other after. */
const meshApart = (a: DamagedPart, b: DamagedPart): boolean => a.fineSteps !== b.fineSteps && [a, b].some((r) => !r.fineSteps && readsHigh(r) !== null);

const sizeName = (name: string): string => { const words = name.replace(/_(mm|degrees|count|percent)$/, "").replace(/_/g, " "); return words.charAt(0).toUpperCase() + words.slice(1); };
const sizeWords = (name: string, value: number, inches: boolean): string => (name.endsWith("_mm") ? said(lengthShown(value, inches)) : `${shown(value)}${name.endsWith("_degrees") ? "°" : name.endsWith("_percent") ? " %" : ""}`);
/** The part's named sizes that differ between two runs. */
function drawnApart(before: DamageRun["sizes"], now: DamageRun["sizes"], inches: boolean): ChangeRow[] {
  return Object.entries(now ?? {}).filter(([k, v]) => before && k in before && before[k] !== v).map(([k, v]) => ({ id: `size ${k}`, name: sizeName(k), was: sizeWords(k, before![k], inches), is: sizeWords(k, v, inches) }));
}

/** What to know of two runs beside their numbers: a change the lines above do not name, and a suggested patch that is not made as the one
 * before was, with the answer's own reason, since the patched load then holds that change too. */
function notesOf(before: DamageRun, now: DamageRun, was: DamagedPart, is: DamagedPart, rows: readonly ChangeRow[]): string[] {
  const changed = changedSince(before.setup, now.setup)?.split(/, | and /) ?? [];
  const named = new Set(rows.filter((r) => r.was !== null).map((r) => r.id));
  const other = changed.filter((c) => !(c === "layup" && named.has("layup")) && !(c === "material" && named.has("material")));
  const notes = other.map((c) => (c === "layup" ? "The order, the angles or the thickness of some plies changed." : c === "material" ? "The material's stated values changed."
    : c === "loads" ? "The loads of the setup changed, so the two runs' loads are not of the same loading." : c === "failure criterion" ? "The failure criterion changed." : `The ${c} changed.`));
  if (meshApart(was, is)) notes.push(`Run ${was.fineSteps ? now.n : before.n} was solved on a coarser mesh where a step ends, so part of the difference between the two runs' loads comes from the mesh and not from the change.`);
  if (JSON.stringify(before.asked.damage.at_mm) !== JSON.stringify(now.asked.damage.at_mm) || before.asked.damage.wall !== now.asked.damage.wall) notes.push("The damage is at another place.");
  const a = was.patch, b = is.patch;
  if (a && b && stepsWords(a) !== stepsWords(b) && b.suggested.steps) {
    notes.push(`Nobody stated the patch's steps, so they were chosen again: ${stepsWords(a)} became ${stepsWords(b)} (${b.suggested.steps}).`
      + `${mostPerStep(b) > mostPerStep(a) ? " Thicker steps put more load on each ledge, which can lower the patched load." : ""}`);
  }
  if (a && b) {
    const glue = (p: DamagePatch) => JSON.stringify(p.adhesive), cover = (p: DamagePatch) => JSON.stringify(p.cover);
    const also = [...(a.stepLength === b.stepLength ? [] : [`step length went from ${said(lengthShown(a.stepLength, now.inches))} to ${said(lengthShown(b.stepLength, now.inches))}`]),
      ...(a.cutFrom === b.cutFrom ? [] : ["side it is cut from changed"]), ...(glue(a) === glue(b) ? [] : ["adhesive changed"]), ...(cover(a) === cover(b) ? [] : ["cover plies changed"])];
    if (also.length) notes.push(`The patch's ${list(also)}.`);
  }
  return notes;
}

/** One solved run by itself, for the report's columns: what it was worked on and its loads, each a line, as its own answer says them;
 * null while it has no answer. */
export function asSolved(run: RunRead): { sizes: ChangeRow[]; loads: ChangeRow[] } | null {
  const result = run.now?.state === "done" ? run.now.result : null;
  if (!result) return null;
  const loads = loadsOf(result, { reference: run.reference, inches: run.inches });
  return { sizes: Object.entries(sizesOf(result, run.inches)).map(([id, s]) => ({ id, ...s, was: null })), loads: LOADS.flatMap(([id, name]) => (loads[id] ? [{ id, name, was: null, is: loads[id] }] : [])) };
}

/** The list as the page shows it, the first run first. Loads stand only on a run that was solved, each held against the last solved run
 * before it. The older run's loads keep the load they were asked for and take this one's units, so both read alike. */
export function changesOf(runs: readonly RunRead[]): Change[] {
  let before: { run: RunRead; result: DamagedPart } | null = null;
  return runs.map((run): Change => {
    const { now } = run, result = now?.state === "done" ? now.result : null;
    const head = { n: run.n, job: run.job, at: run.at, ask: run.ask, against: before?.run.n ?? null };
    if (!result) {
      const working = !now || now.state === "queued" || now.state === "running";
      return { ...head, seconds: null, state: working ? "working" : "unsolved", says: !now ? "Reading its answer" : working ? damageWords(now)
        : now.state === "done" ? "Its answer could not be read" : damageRefusedWords(now), sizes: [], loads: [], notes: [], high: null, apart: false };
    }
    const words: DamageSaid = { reference: run.reference, inches: run.inches }, last = before;
    const old = last ? sizesOf(last.result, run.inches) : null, oldLoads = last ? loadsOf(last.result, { reference: last.run.reference, inches: run.inches }) : null;
    const rows: ChangeRow[] = Object.entries(sizesOf(result, run.inches)).map(([id, s]) => ({ id, ...s, was: old && old[id].is !== s.is ? old[id].is : null }));
    const drawn = last ? drawnApart(last.run.sizes, run.sizes, run.inches) : [];
    const mine = loadsOf(result, words);
    const loads = LOADS.flatMap(([id, name]): ChangeRow[] => (mine[id] || oldLoads?.[id]
      ? [{ id, name, is: mine[id] ?? "not solved", was: oldLoads && (oldLoads[id] ?? "not solved") !== (mine[id] ?? "not solved") ? oldLoads[id] ?? "not solved" : null }] : []));
    before = { run, result };
    return { ...head, seconds: result.seconds, state: "solved", says: null, sizes: [...drawn, ...rows.filter((r) => !last || r.was !== null)], loads,
      notes: last ? notesOf(last.run, run, last.result, result, rows) : [], high: readsHigh(result), apart: last !== null && meshApart(last.result, result) };
  });
}

/** What the part has now that its last run has not, in words, or null when nothing its loads hang on changed since. */
export function unsolvedChange(runs: readonly DamageRun[], setup: PartSetup, sizes: DamageRun["sizes"]): string | null {
  const last = runs.at(-1);
  if (!last) return null;
  const drawn = drawnApart(last.sizes, sizes, last.inches).map((r) => r.name.toLowerCase());
  const what = [changedSince(last.setup, setup), ...drawn].filter(Boolean) as string[];
  return what.length ? `Changed since the last run and not solved: ${list(what)}. No load here includes it.` : null;
}

/** The loads before the last change, by name, for the card: only where the run shown is the last one solved, one was solved before it and
 * the two were read alike, since the card has no room to say that they were not. */
export function loadsBefore(changes: readonly Change[], job: string): ReadonlyMap<string, string> {
  const at = changes.find((c) => c.job === job);
  return new Map((at?.state === "solved" && at.against !== null && !at.apart ? at.loads : []).flatMap((l) => (l.was === null ? [] : [[l.id, l.was] as const])));
}
