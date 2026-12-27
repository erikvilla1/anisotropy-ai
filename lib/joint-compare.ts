/** One value of a bonded joint compared at several, in its conversation (ADR-0184 amendment 32): what is asked of the engine, and its answer in
 * words, a graph and a table. Every number is the engine's (ADR-0001). Pure, so `tests/joint-compare.test.ts` holds it. */
import { asksWhatItShouldBe, cap, listed, runsWords, withUnit, type CompareView } from "./compare-view";
import { adhesiveName, FACTOR_NOT_COUNTED, NOT_COMPARED, type JointTable } from "./joint";
import { asksSeveral } from "./joint-chat";
import { CATEGORICAL } from "./studio-colors";
import { shown, unitText } from "./repair";

export const COMPARE_ASKS = ["whole", "peak", "limit", "failure"] as const;
export type CompareAsks = (typeof COMPARE_ASKS)[number];
/** What `POST /v1/joints/compare` takes beside the joint; no values has the engine look about the one the joint has. */
export type JointCompareAsk = { path: string; values: { value: number; unit: string | null }[]; between: boolean; asks: CompareAsks };
type Measure = "peak_shear" | "elastic_limit_load" | "failure_load";
export type JointComparedRow = { value: number; current: boolean; refused: string | null; typed?: string;
  adhesives: { name: string | null; peak_shear: number | null; least_shear: number | null; elastic_limit_load: number | null; elastic: boolean | null; failure_load: number | null;
    /** what fails first at that load, where an adherend's strength is stated (amendment 28) */ first?: "load_in" | "load_out" | "adhesive" | null }[] };
export type JointComparison = {
  path: string; name: string; unit: string; present: number | null; stated: boolean; rows: JointComparedRow[];
  line: { value: number; adhesives: Record<Measure, number | null>[] }[]; flat: Record<Measure, { from: number; every_row: boolean } | null>[];
  units: { force: string; stress: string; length: string; modulus: string }; adhesives: (string | null)[];
};
/** A comparison as it is kept with its answer: the joint it was worked on, the engine's version, what was asked. */
export type JointCompared = { ask: JointCompareAsk; joint: JointTable; comparison: JointComparison; engine_version: string };

/** A plan's compare step, read from its change; null when it is not one. */
export function readCompareAsk(change: unknown): JointCompareAsk | null {
  const c = change as Partial<JointCompareAsk> & { action?: string } | null;
  if (typeof c !== "object" || c === null || c.action !== "compare" || typeof c.path !== "string" || !Array.isArray(c.values)) return null;
  if (!c.values.every((v) => typeof v?.value === "number" && (v.unit === null || typeof v.unit === "string"))) return null;
  return { path: c.path, values: c.values.map((v) => ({ value: v.value, unit: v.unit })), between: c.between === true, asks: COMPARE_ASKS.find((a) => a === c.asks) ?? "whole" };
}

const OVERLAP = /\boverlaps?\b|\blap\b(?!\s+joint)|\bbond(?:ed)?\s+length\b/i, BOND = /\bbond\s*lines?\b|\b(?:bond|adhesive|glue|film)(?:'s)?\s+(?:thickness|thick)\b|\b(?:thicker|thinner)\s+(?:bond|adhesive|glue|film)\b|\bthick\b.*\b(?:bond|adhesive|glue|film)\b/i;
/** The comparison a question asks for with no value in it, or null: one with a value, one that asks something else as well, or one about
 * anything else is not read here. `joint` is null where none is stated yet. */
export function compareAsked(text: string, joint: JointTable | null): JointCompareAsk | null {
  if (!asksWhatItShouldBe(text) || asksSeveral(text)) return null;
  const asks: CompareAsks = /\bfail|\bultimate\b/i.test(text) ? "failure" : /\byield|\belastic\b|\bload\b|\bstrength\b/i.test(text) ? "limit" : "whole";
  const one = (path: string): JointCompareAsk => ({ path, values: [], between: false, asks });
  if (BOND.test(text)) return !joint || joint.adhesives.every((a) => typeof a.thickness === "number" && a.thickness === joint.adhesives[0].thickness) ? one("adhesives.all.thickness") : null;
  if (OVERLAP.test(text)) return !joint || joint.steps.length === 1 ? one("steps.all.length") : null;
  return null;
}
/** The question the page offers after an answer, where it can be asked: a joint of one step has one overlap. */
export const OVERLAP_ASK = "How long should the overlap be?";
export const offersOverlap = (joint: JointTable): boolean => compareAsked(OVERLAP_ASK, joint) !== null;

const MEASURES: Record<Measure, { what: string; better: "low" | "high" }> = {
  peak_shear: { what: "largest shear stress", better: "low" }, elastic_limit_load: { what: "elastic limit load", better: "high" }, failure_load: { what: "load it fails at", better: "high" } };
/** What a comparison leads with: what was asked where every value gives it, else the largest shear, else the limit load. */
function leads(c: JointComparison, asks: CompareAsks): Measure | null {
  const has = (m: Measure) => c.rows.some((r) => !r.refused) && c.rows.every((r) => r.refused || r.adhesives.every((a) => a[m] !== null));
  const asked: Measure | null = asks === "limit" ? "elastic_limit_load" : asks === "failure" || /^adherends\..*(?:_strength|\.F(?:[12][tc]|6))$/.test(c.path) ? "failure_load" : null; // an adherend's strength changes nothing else
  return [asked, "peak_shear", "elastic_limit_load", "failure_load"].find((m): m is Measure => m !== null && has(m as Measure)) ?? null;
}

/** The comparison as its card shows it. */
export function jointCompareView({ ask, joint, comparison: c }: JointCompared): CompareView {
  const stress = unitText(c.units.stress), force = unitText(c.units.force), unit = unitText(c.unit), several = c.adhesives.length > 1;
  const worked = c.rows.filter((r) => !r.refused), measure = leads(c, ask.asks), is = measure === "peak_shear" ? stress : force;
  const at = (r: JointComparedRow) => shown(r.value, 6), called = (k: number) => adhesiveName({ name: c.adhesives[k] }, k);
  const run = (k: number) => runsWords(c.name, unit, MEASURES[measure!].what, worked.map((r) => ({ value: r.value, is: r.adhesives[k][measure!]! })), is, MEASURES[measure!].better, c.flat[k][measure!]);
  const lead = !measure ? `The joint at each ${c.name}` : several ? `${cap(MEASURES[measure].what)} at each ${c.name}, for each adhesive` : run(0);
  const rest: string[] = [];
  if (measure && several) rest.push(...c.adhesives.map((_, k) => `${cap(called(k))}: ${run(k).replace(/^(The|Past|Between)/, (w) => w.toLowerCase())}.`));
  // whether the adhesive stays elastic at the load, over the values: what a length or a thickness is nearly always chosen for
  const load = c.path.startsWith("applied.") ? "" : " under your load";
  const holds = c.adhesives.map((_, k) => {
    if (!worked.every((r) => typeof r.adhesives[k].elastic === "boolean")) return null;
    const stays = worked.filter((r) => r.adhesives[k].elastic), past = worked.filter((r) => !r.adhesives[k].elastic), who = several ? cap(called(k)) : "The adhesive";
    return !past.length ? `${who} stays elastic${load} at every value compared.` : !stays.length ? `${who} is past its elastic limit${load} at every value compared.`
      : `${who} stays elastic${load} at ${withUnit(listed(stays.map(at)), unit)}, and not at ${withUnit(listed(past.map(at)), unit)}.`;
  }).filter((line): line is string => line !== null);
  const flat = measure && !several ? c.flat[0][measure] : null, last = worked[worked.length - 1];
  const from = flat && worked.find((r) => r.value === (flat.every_row ? worked[0].value : flat.from));
  const its = from && measure ? `It is ${withUnit(shown(from.adhesives[0][measure]!), is)} at ${withUnit(at(from), unit)} and ${withUnit(shown(last.adhesives[0][measure]!), is)} at ${withUnit(at(last), unit)}.` : null;
  const second = several ? null : its ?? holds[0] ?? null;
  rest.push(...holds.filter((line) => line !== second));
  for (const r of c.rows) if (r.refused) rest.push(`${withUnit(at(r), unit)} can't be worked: ${r.refused.replace(/\.$/, "")}.`);
  if (flat && c.path.endsWith(".length")) rest.push("The lightly loaded middle of a longer bond also holds against creep, which this calculation leaves out.");
  if (flat && /^adhesives\..+\.thickness$/.test(c.path)) rest.push("Peel, and the adhesive's own strength, change with its thickness too, which this calculation leaves out.");
  if (worked.some((r) => r.adhesives.some((a) => a.first))) {
    const first = worked.map((r) => r.adhesives[0].first), same = first.every((f) => f === first[0]);
    const what = (f: typeof first[number]) => (f === "adhesive" ? "the adhesive" : (joint.adherends[f ?? "load_in"].name ? `the ${joint.adherends[f ?? "load_in"].name}`.replace(/^the the /i, "the ") : `the part the load ${f === "load_out" ? "leaves" : "comes in"} through`));
    rest.push(several ? "The load it fails at is where the first part fails, the adhesive or an adherend whose strength is stated." : same ? `At every value ${what(first[0])} fails first.`
      : `What fails first changes: ${worked.map((r) => `${what(r.adhesives[0].first)} at ${withUnit(at(r), unit)}`).join(", ")}.`);
  }
  if (measure !== "peak_shear" && measure !== null) rest.push(NOT_COMPARED);
  if (!c.stated) rest.push(`You named no values, so these are round ones about yours${c.present === null ? "" : `, ${withUnit(shown(c.present, 6), unit)}`}. Name others and they are worked the same way.`);
  const held = joint.applied?.load ?? joint.applied?.shear;
  const table = compareTable(c, { stress, force, unit, called, several });
  const strength = !several && measure === "peak_shear" && !c.path.endsWith("shear_strength") ? joint.adhesives[0].shear_strength : undefined;
  const graph: CompareView["graph"] = !measure || worked.length < 2 ? null : {
    title: `${cap(MEASURES[measure].what)} against the ${c.name}`, note: measure === "peak_shear" && load && typeof held === "number" ? `${is}, at ${shown(Math.abs(held))} ${force}` : is, unit: is, across: unit ? `${unit} of ${c.name}` : c.name,
    series: c.adhesives.map((_, k) => ({ name: called(k), color: CATEGORICAL[k % CATEGORICAL.length], points: c.line.flatMap((p) => (p.adhesives[k][measure] === null ? [] : [{ x: p.value, y: p.adhesives[k][measure]! }])) })),
    bounds: worked.map((r) => ({ x: r.value, label: at(r) })), marks: several ? [] : worked.map((r) => ({ x: r.value, y: r.adhesives[0][measure]!, text: shown(r.adhesives[0][measure]!), under: true })),
    limit: typeof strength === "number" ? { value: strength, label: `adhesive yields, ${shown(strength, 6)} ${stress}` } : null,
    alt: `The ${MEASURES[measure].what} in ${is} against the ${c.name}, from ${withUnit(at(worked[0]), unit)} to ${withUnit(at(last), unit)}`,
  };
  return { lead, second, rest: [FACTOR_NOT_COUNTED, ...rest], method: "Hand calculation · shear lag · each value worked on its own · peel not included", graph, table };
}

function compareTable(c: JointComparison, { stress, force, unit, called, several }: { stress: string; force: string; unit: string; called: (k: number) => string; several: boolean }): CompareView["table"] {
  type Cell = JointComparedRow["adhesives"][number];
  const columns: { head: string; of: (a: Cell) => number | null }[] = [
    { head: `Largest shear, ${stress}`, of: (a) => a.peak_shear }, { head: `Smallest, ${stress}`, of: (a) => a.least_shear },
    ...(c.path.startsWith("applied.") ? [] : [{ head: `Yields at, ${force}`, of: (a: Cell) => a.elastic_limit_load }, { head: `Fails at, ${force}`, of: (a: Cell) => a.failure_load }])];
  const kept = columns.filter(({ of }) => c.rows.some((r) => r.adhesives.some((a) => of(a) !== null)));
  return { caption: `The joint worked at each ${c.name}.`, head: [`${cap(c.name)}${unit ? `, ${unit}` : ""}`, ...(several ? ["Adhesive"] : []), ...kept.map((k) => k.head)],
    rows: c.rows.flatMap((r) => {
      const value = `${shown(r.value, 6)}${r.typed ? ` (${r.typed})` : ""}${r.current ? ", yours" : ""}`;
      if (r.refused) return [{ own: r.current, cells: [value, ...(several ? [""] : []), ...kept.map(() => "-")] }];
      return r.adhesives.map((a, k) => ({ own: r.current, cells: [k ? "" : value, ...(several ? [called(k)] : []), ...kept.map(({ of }) => (of(a) === null ? "-" : shown(of(a)!)))] }));
    }) };
}
