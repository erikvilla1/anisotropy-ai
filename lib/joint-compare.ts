/** One value of a bonded joint compared at several, in its conversation (ADR-0184 amendment 32): what is asked of the engine, and its answer in
 * words, a graph and a table. Every number is the engine's (ADR-0001). Pure, so `tests/joint-compare.test.ts` holds it. */
import { asksWhatItShouldBe, cap, listed, runsWords, withUnit, type CompareView } from "./compare-view";
import { adhesiveName, comparedLeavesOut, loadIsOf, isDouble, WHY_NOT_BENT, type JointSafety, type JointTable, type LoadsOf } from "./joint";
import { asksSeveral } from "./joint-chat";
import { factorRows, withFactorLines } from "./joint-factor";
import type { Uncounted } from "./safety-factor";
import { CATEGORICAL } from "./studio-colors";
import { shown, unitText } from "./repair";

export const COMPARE_ASKS = ["whole", "peak", "limit", "failure"] as const;
export type CompareAsks = (typeof COMPARE_ASKS)[number];
/** What `POST /v1/joints/compare` takes beside the joint; no values has the engine look about the one the joint has. */
export type JointCompareAsk = { path: string; values: { value: number; unit: string | null }[]; between: boolean; asks: CompareAsks };
type Measure = "peak_shear" | "elastic_limit_load" | "failure_load";
export type JointComparedRow = { value: number; current: boolean; refused: string | null; typed?: string;
  adhesives: { name: string | null; peak_shear: number | null; least_shear: number | null; elastic_limit_load: number | null; elastic: boolean | null; failure_load: number | null; /** the loads held against the factor of safety (amendment 50) */ safety?: JointSafety;
    /** what fails first at that load, where an adherend's strength is stated (amendment 28) */ first?: "load_in" | "load_out" | "adhesive" | "peel" | null;
    /** why it has no loads beside the others' with the bending in them (amendment 47); past the load it fails at, no stress */ no_load?: string | null; past_failure?: boolean;
    /** beside loads of the bond held flat, the ones with the bending in them */ bent?: { elastic_limit_load: number | null; failure_load: number | null; safety?: JointSafety } | null }[] };
export type JointComparison = {
  path: string; name: string; unit: string; present: number | null; stated: boolean; rows: JointComparedRow[];
  line: { value: number; adhesives: Record<Measure, number | null>[] }[]; flat: Record<Measure, { from: number; every_row: boolean } | null>[];
  units: { force: string; stress: string; length: string; modulus: string }; adhesives: (string | null)[];
  /** which loads these are; not in an answer kept from before amendment 47 did them */ bending?: LoadsOf | null; /** the factor of safety stated */ safety?: { factor: number };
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
  const gone = (a: JointComparedRow["adhesives"][number], m: Measure) => !!a.no_load || (m === "peak_shear" && a.past_failure === true);
  const has = (m: Measure) => c.adhesives.every((_, k) => c.rows.some((r) => !r.refused && r.adhesives[k][m] !== null)) && c.rows.every((r) => r.refused || r.adhesives.every((a) => a[m] !== null || gone(a, m)));
  const asked: Measure | null = asks === "limit" ? "elastic_limit_load" : asks === "failure" || /^adherends\..*(?:_strength|\.F(?:[12][tc]|6))$/.test(c.path) ? "failure_load" : null; // an adherend's strength changes nothing else
  return [asked, "peak_shear", "elastic_limit_load", "failure_load"].find((m): m is Measure => m !== null && has(m as Measure)) ?? null;
}

/** The comparison as its card shows it. */
export function jointCompareView({ ask, joint, comparison: c }: JointCompared, uncounted: Uncounted = false): CompareView {
  const stress = unitText(c.units.stress), force = unitText(c.units.force), unit = unitText(c.unit), several = c.adhesives.length > 1;
  const worked = c.rows.filter((r) => !r.refused), measure = leads(c, ask.asks), is = measure === "peak_shear" ? stress : force;
  const at = (r: JointComparedRow) => shown(r.value, 6), called = (k: number) => adhesiveName({ name: c.adhesives[k] }, k);
  // the rows that give what is led with: a value the bending can't be worked at has no load to set beside the others'
  const giving = (k: number) => worked.filter((r) => r.adhesives[k][measure!] !== null), heldFlat = c.bending?.loads === "flat" ? ", with the bond held flat" : "";
  const sheared = typeof joint.applied?.shear === "number" && typeof joint.applied.load !== "number", pushed = (joint.applied?.load ?? 0) < 0 || (c.path === "applied.load" && worked.some((r) => r.value < 0));
  // a load that leads says itself what is not checked (amendment 58); a stress has no peel in it
  const leadIs = measure === null || measure === "peak_shear" || sheared ? heldFlat : loadIsOf(c.bending, { pushed, single: !isDouble(joint), adhesive: called });
  const run = (k: number) => { const rows = giving(k);
    return `${rows.length === 1 ? `The ${MEASURES[measure!].what} is ${withUnit(shown(rows[0].adhesives[k][measure!]!), is)} at ${withUnit(at(rows[0]), unit)}` : runsWords(c.name, unit, MEASURES[measure!].what, rows.map((r) => ({ value: r.value, is: r.adhesives[k][measure!]! })), is, MEASURES[measure!].better, c.flat[k][measure!])}`; };
  const lead = !measure ? `The joint at each ${c.name}` : several ? `${cap(MEASURES[measure].what)} at each ${c.name}, for each adhesive${leadIs}` : `${run(0)}${leadIs}`;
  const rest: string[] = [];
  if (measure && several) rest.push(...c.adhesives.map((_, k) => `${cap(called(k))}: ${run(k).replace(/^(The|Past|Between)/, (w) => w.toLowerCase())}${heldFlat}.`));
  // whether the adhesive stays elastic at the load, over the values: what a length or a thickness is nearly always chosen for
  const load = c.path.startsWith("applied.") ? "" : " under your load";
  const holds = c.adhesives.map((_, k) => {
    const told = worked.filter((r) => typeof r.adhesives[k].elastic === "boolean");
    if (!told.length || !worked.every((r) => told.includes(r) || r.adhesives[k].no_load)) return null;
    const stays = told.filter((r) => r.adhesives[k].elastic), past = told.filter((r) => !r.adhesives[k].elastic), who = several ? cap(called(k)) : "The adhesive";
    return !past.length ? `${who} stays elastic${load} at every value ${told.length < worked.length ? "with a load" : "compared"}.` : !stays.length ? `${who} is past its elastic limit${load} at every value ${told.length < worked.length ? "with a load" : "compared"}.`
      : `${who} stays elastic${load} at ${withUnit(listed(stays.map(at)), unit)}, and not at ${withUnit(listed(past.map(at)), unit)}.`;
  }).filter((line): line is string => line !== null);
  const flat = measure && !several ? c.flat[0][measure] : null, shownRows = measure ? giving(0) : worked, last = shownRows[shownRows.length - 1];
  const from = flat && shownRows.find((r) => r.value === (flat.every_row ? shownRows[0].value : flat.from));
  const its = from && measure ? `It is ${withUnit(shown(from.adhesives[0][measure]!), is)} at ${withUnit(at(from), unit)} and ${withUnit(shown(last.adhesives[0][measure]!), is)} at ${withUnit(at(last), unit)}.` : null;
  // beside loads of the bond held flat, the ones with the bending in them stand first: they are the lower ones
  const bent = worked.flatMap((r) => r.adhesives.flatMap((a, k) => (!a.bent ? [] : [`${several ? `${called(k)}, ` : ""}at ${withUnit(at(r), unit)} ${typeof a.bent.failure_load === "number" ? `it fails at ${withUnit(shown(a.bent.failure_load), force)}` : typeof a.bent.elastic_limit_load === "number" ? `its elastic limit is ${withUnit(shown(a.bent.elastic_limit_load), force)}` : "no load is known"}`])));
  const lower = bent.length ? `With the bending of the overlap: ${bent.join("; ")}.` : null, second = lower ?? (several ? null : its ?? holds[0] ?? null);
  if (lower && its) rest.push(its);
  rest.push(...holds.filter((line) => line !== second));
  for (const r of c.rows) if (r.refused) rest.push(`${withUnit(at(r), unit)} can't be worked: ${r.refused.replace(/\.$/, "")}.`);
  rest.push(...noLoads(worked, (rows) => withUnit(listed(rows.map(at)), unit), several ? called : null));
  if (flat && c.path.endsWith(".length")) rest.push("The lightly loaded middle of a longer bond also holds against creep, which this calculation leaves out.");
  if (flat && /^adhesives\..+\.thickness$/.test(c.path)) rest.push(c.bending?.loads === "bent" ? "The adhesive's own strength changes with its thickness too, which this calculation leaves out." : "Peel, and the adhesive's own strength, change with its thickness too, which this calculation leaves out.");
  if (worked.some((r) => r.adhesives.some((a) => a.first))) {
    const told = worked.filter((r) => r.adhesives[0].first || !r.adhesives[0].no_load), first = told.map((r) => r.adhesives[0].first), same = first.every((f) => f === first[0]);
    const what = (f: typeof first[number]) => (f === "adhesive" ? "the adhesive" : f === "peel" ? "the adhesive's peel" : partSaid(joint, f ?? "load_in"));
    rest.push(several ? "The load it fails at is where the first part fails, the adhesive or an adherend whose strength is stated." : same ? first[0] === "peel" ? `At every value ${told.length < worked.length ? "with a load " : ""}the adhesive peels first.` : `At every value ${told.length < worked.length ? "with a load " : ""}${what(first[0])} fails first.`
      : `What fails first changes: ${told.map((r) => `${what(r.adhesives[0].first)} at ${withUnit(at(r), unit)}`).join(", ")}.`);
  }
  if (c.path === "applied.load" || (c.path === "applied.shear" && typeof joint.applied?.load !== "number")) c.adhesives.forEach((_, k) => { // a load past the one it fails at is not carried, whatever stress is given at it
    const past = worked.filter((r) => typeof r.adhesives[k].failure_load === "number" && Math.abs(r.value) > r.adhesives[k].failure_load!);
    if (past.length) rest.unshift(`${several ? `${cap(called(k))}: the` : "The"} joint fails at ${withUnit(shown(past[0].adhesives[k].failure_load!), force)}, before ${withUnit(listed(past.map(at)), unit)}.`); });
  const failed = c.path.startsWith("applied.") ? worked.filter((r) => r.adhesives.some((a) => a.past_failure)) : [];
  if (failed.length) rest.push(`At ${withUnit(listed(failed.map(at)), unit)} the adhesive has failed, so no stress is given.`);
  const gives = worked.some((r) => r.adhesives.some((a) => typeof a.elastic_limit_load === "number" || typeof a.failure_load === "number" || typeof a.elastic === "boolean"));
  if (c.bending || (measure !== "peak_shear" && measure !== null) || (gives && !sheared)) rest.push(...comparedLeavesOut(c.bending, unitText(c.units.length), (side) => partSaid(joint, side), called));
  if (!c.stated) rest.push(`You named no values, so these are round ones about yours${c.present === null ? "" : `, ${withUnit(shown(c.present, 6), unit)}`}. Name others and they are worked the same way.`);
  const held = joint.applied?.load ?? joint.applied?.shear;
  const table = compareTable(c, { stress, force, unit, called, several });
  const strength = !several && measure === "peak_shear" && !c.path.endsWith("shear_strength") ? joint.adhesives[0].shear_strength : undefined;
  const graph: CompareView["graph"] = !measure || worked.length < 2 ? null : {
    title: `${cap(MEASURES[measure].what)} against the ${c.name}${heldFlat}`, note: measure === "peak_shear" && load && typeof held === "number" ? `${is}, at ${shown(Math.abs(held))} ${force}` : is, unit: is, across: unit ? `${unit} of ${c.name}` : c.name,
    series: c.adhesives.map((_, k) => ({ name: called(k), color: CATEGORICAL[k % CATEGORICAL.length], points: c.line.flatMap((p) => (p.adhesives[k][measure] === null ? [] : [{ x: p.value, y: p.adhesives[k][measure]! }])) })),
    bounds: worked.map((r) => ({ x: r.value, label: at(r) })), marks: several ? [] : shownRows.map((r) => ({ x: r.value, y: r.adhesives[0][measure]!, text: shown(r.adhesives[0][measure]!), under: true })),
    limit: typeof strength === "number" ? { value: strength, label: `adhesive yields, ${shown(strength, 6)} ${stress}` } : null,
    alt: `The ${MEASURES[measure].what} in ${is} against the ${c.name}, from ${withUnit(at(worked[0]), unit)} to ${withUnit(at(last), unit)}`,
  };
  const its_own = c.path === "safety.factor", factors = c.adhesives.flatMap((_, k) => factorRows(worked.map((r) => ({ at: `at ${withUnit(at(r), unit)}`, factor: its_own ? (r.value > 1 ? r.value : null) : c.safety?.factor ?? null, held: r.adhesives[k].bent?.safety ?? r.adhesives[k].safety })), force, several ? called(k) : null));
  return { ...withFactorLines({ lead, second, rest }, factors, measure !== "peak_shear" && measure !== null, uncounted), method: comparedMethod(c.bending, "each value worked on its own"), graph, table };
}

const partSaid = (joint: JointTable, side: "load_in" | "load_out"): string => (joint.adherends[side].name ? `the ${joint.adherends[side].name}`.replace(/^the the /i, "the ") : `the part the load ${side === "load_out" ? "leaves" : "comes in"} through`);

/** Why values of a comparison have no load, one line for each reason. */
function noLoads(rows: JointComparedRow[], at: (rows: JointComparedRow[]) => string, called: ((k: number) => string) | null): string[] {
  return (rows[0]?.adhesives ?? []).flatMap((_, k) => [...new Set(rows.flatMap((r) => r.adhesives[k].no_load ?? []))].map((why) => {
    const where = `${called ? `${cap(called(k))}: at` : "At"} ${at(rows.filter((r) => r.adhesives[k].no_load === why))}`;
    return why === "soft" ? `${where} the load it fails at is not given: the adhesive is too soft there for its peel to be worked by hand, and it may peel first.`
      : `${where} no load is given. The overlap bends as it is pulled, which lowers it, and that can't be worked there: ${WHY_NOT_BENT[why] ?? "its bending is not worked"}.`; }));
}

/** How loads set side by side were worked, under their card. */
export function comparedMethod(of: LoadsOf | null | undefined, each: string): string {
  const peel = of?.loads === "bent" && of.peel?.every((p) => p === "checked");
  return `Hand calculation · shear lag${of?.loads === "bent" ? " with the overlap's bending" : of ? ", bond held flat" : ""}${each ? ` · ${each}` : ""}${peel ? "" : " · peel not included"}`;
}

function compareTable(c: JointComparison, { stress, force, unit, called, several }: { stress: string; force: string; unit: string; called: (k: number) => string; several: boolean }): CompareView["table"] {
  type Cell = JointComparedRow["adhesives"][number];
  const columns: { head: string; of: (a: Cell) => number | null }[] = [
    { head: `Largest shear, ${stress}`, of: (a) => a.peak_shear }, { head: `Smallest${c.bending?.loads === "bent" ? ", bond held flat" : ""}, ${stress}`, of: (a) => a.least_shear },
    ...(c.path.startsWith("applied.") ? [] : [{ head: `Yields at, ${force}`, of: (a: Cell) => a.elastic_limit_load }, { head: `Fails at, ${force}`, of: (a: Cell) => a.failure_load }])];
  const kept = columns.filter(({ of }) => c.rows.some((r) => r.adhesives.some((a) => of(a) !== null)));
  return { caption: `The joint worked at each ${c.name}${c.bending?.loads === "flat" ? ", with the bond held flat" : ""}.`, head: [`${cap(c.name)}${unit ? `, ${unit}` : ""}`, ...(several ? ["Adhesive"] : []), ...kept.map((k) => k.head)],
    rows: c.rows.flatMap((r) => {
      const value = `${shown(r.value, 6)}${r.typed ? ` (${r.typed})` : ""}${r.current ? ", yours" : ""}`;
      if (r.refused) return [{ own: r.current, cells: [value, ...(several ? [""] : []), ...kept.map(() => "-")] }];
      return r.adhesives.map((a, k) => ({ own: r.current, cells: [k ? "" : value, ...(several ? [called(k)] : []), ...kept.map(({ of }) => (of(a) === null ? "-" : shown(of(a)!)))] }));
    }) };
}
