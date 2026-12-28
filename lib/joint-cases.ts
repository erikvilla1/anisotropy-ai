/** Several bonded joints worked side by side, in their conversation (ADR-0238): a stepped joint and a plain one, two strap thicknesses, a repair with
 * one ply more. What is asked of the engine, and its answer in words, graphs and a table. Every number is the engine's (ADR-0001), the ratios among
 * them too. Pure, so `tests/joint-cases.test.ts` holds it. */
import type { PlotSeries } from "@/components/workspace/card-plot";
import { cap, listed, withUnit } from "./compare-view";
import { adhesiveName, comparedLeavesOut, loadIsOf, positionOf, WHY_NOT_BENT, type JointSafety, type JointTable, type LoadsOf } from "./joint";
import { factorRows, withFactorLines } from "./joint-factor";
import type { Uncounted } from "./safety-factor";
import { comparedMethod } from "./joint-compare";
import { CATEGORICAL } from "./studio-colors";
import { shown, unitText } from "./repair";

export const CASES_ASKS = ["whole", "peak", "limit", "failure", "breaks", "transverse", "stations", "forces"] as const;
export type CasesAsks = (typeof CASES_ASKS)[number];
type Typed = { value: number; unit: string | null };
/** What `POST /v1/joints/cases` takes beside the joint: each case with what differs in it, one with nothing the joint itself, and the range of one more
 * input they are worked over, where one is asked for. */
export type JointCasesAsk = { cases: { name: string | null; stated: { path: string; value: number | string; unit: string | null }[] }[]; against: { path: string; from: Typed; to: Typed } | null; asks: CasesAsks };

type Side = "load_in" | "load_out";
type Place = { x: number; at?: number; step: number; fraction: number };
type Measure = "peak_shear" | "elastic_limit_load" | "failure_load" | "expected_load" | "design_load";
type HeldFlat = { elastic_limit_load: number | null; failure_load: number | null; expected_load: number | null; design_load: number | null };
export type JointCasedAdhesive = Record<Exclude<Measure, "peak_shear">, number | null> & {
  name: string | null; /** what the curve and the largest stress are at: the load stated, the case's own elastic limit, or the load its adhesive fails at */ basis: "load" | "limit" | "failure" | null;
  load: number | null; peak_shear: number | null; peak_at: { x: number; at?: number } | null; yields_at: Place[]; elastic: boolean | null;
  /** each adherend whose strength is stated: the load it breaks at, null where the adhesive fails before it, and that of the adherend alone */
  breaks: Partial<Record<Side, { load: number | null; /** in a bond that held and stayed elastic, where the adhesive fails before it */ held?: number | null; whole: number | null }>>; first: Side | "adhesive" | "peel" | null; missing: string[]; design_strain: number | null;
  /** the loads above are those with the bending of the overlap in them (ADR-0184 amendment 47): why there are none for this one, whether the adhesive fails below the load
   * stated, so there is no stress, the load it peels at, and what the bond held flat would give */ no_load?: string | null; past_failure?: boolean; peel_load?: number | null; held_flat?: HeldFlat;
  /** beside loads of the bond held flat, the ones with the bending in them */ bent?: { elastic_limit_load: number | null; failure_load: number | null; expected_load: number | null; safety?: JointSafety } | null; /** the loads held against the factor of safety (amendment 50) */ safety?: JointSafety;
  /** the largest stress over the one without the adherends' shear, and over the average */ ratio: number | null; over_average: number | null;
  /** where its plastic strain is stated: the adhesive at the load it fails at, and the most a bond of one step carries however long */
  at_failure?: { load: number; curve: { x: number; shear: number; load_in_force?: number; load_out_force?: number }[]; strain_curve: number[]; yielded: { from: number; to: number; length: number }[]; elastic_length: number } | null; longest?: number | null;
  boundaries: { x: number; at?: number; shear: number; load_in_force: number; load_out_force: number }[]; curve: { x: number; shear: number; load_in_force?: number; load_out_force?: number }[];
};
export type JointCase = { name: string | null; number: number; differs: string[]; refused: string | null; joint: JointTable | null; length?: number; steps?: number; /** its own factor of safety */ safety?: { factor: number }; adhesives: JointCasedAdhesive[] };
type Ranged = { peak_shear: number | null; elastic_limit_load: number | null; failure_load: number | null; /** with the bending in it: what the joint is expected to fail at */ expected_load?: number | null; ratio: number | null; /** the same ratio with the other share of each thickness in use (ADR-0238 amendment 4) */ other?: { share: number; ratio: number } | null };
export type JointCasesFound = {
  units: { force: string; stress: string; length: string; modulus: string }; adherends: Record<Side, string | null>; loading?: "load" | "shear" | "both"; middle?: Side; doubler?: "load_out";
  adhesives: (string | null)[]; cases: JointCase[]; /** for each adhesive, each measure of every case over the least of theirs */ beside: Partial<Record<Measure, (number | null)[]>>[];
  against: null | { path: string; name: string; unit: string; wide: boolean; rows: { value: number; round: boolean; cases: (Ranged[] | null)[] }[]; bending?: LoadsOf | null };
  /** which loads these are; not in an answer kept from before amendment 47 did them */ bending?: LoadsOf | null;
};
/** The cases as they are kept with their answer: the joint they are cases of, the engine's version, what was asked. */
export type JointCased = { ask: JointCasesAsk; joint: JointTable; found: JointCasesFound; engine_version: string };

/** A plan's cases step, read from its change; null when it is not one. */
export function readCasesAsk(change: unknown): JointCasesAsk | null {
  const c = change as Partial<JointCasesAsk> & { action?: string } | null;
  if (typeof c !== "object" || c === null || c.action !== "cases" || !Array.isArray(c.cases) || !c.cases.length) return null;
  if (!c.cases.every((each) => Array.isArray(each?.stated) && each.stated.every((v) => typeof v?.path === "string" && (typeof v.value === "number" || typeof v.value === "string")))) return null;
  const typed = (v: Typed | undefined): v is Typed => typeof v?.value === "number" && (v.unit === null || typeof v.unit === "string"), against = c.against ?? null;
  if (against && !(typeof against.path === "string" && typed(against.from) && typed(against.to))) return null;
  return { cases: c.cases.map((each) => ({ name: typeof each.name === "string" && each.name ? each.name : null, stated: each.stated })), against, asks: CASES_ASKS.find((a) => a === c.asks) ?? "whole" };
}

/** The answer as it is kept with the conversation: its curves to six figures, which draw the same lines in a third of the room. */
export function casesKept(found: JointCasesFound): JointCasesFound {
  const six = <T,>(value: T): T => (typeof value === "number" ? Number(value.toPrecision(6)) : Array.isArray(value) ? value.map(six)
    : typeof value === "object" && value !== null ? Object.fromEntries(Object.entries(value).map(([key, each]) => [key, six(each)])) : value) as T;
  return { ...found, cases: found.cases.map((c) => ({ ...c, adhesives: c.adhesives.map((a) => ({ ...a, curve: six(a.curve), at_failure: a.at_failure && { ...a.at_failure, curve: six(a.at_failure.curve), strain_curve: six(a.at_failure.strain_curve) } })) })),
    against: found.against && { ...found.against, rows: found.against.rows.map((row) => (row.round ? row : six(row))) } };
}

export type CasesFigure = { key: string; title: string; note: string; series: PlotSeries[]; bounds: { x: number; label: string }[]; unit: string; across: string; log?: boolean; wide?: boolean;
  limit: { value: number; label: string } | null; alt: string };
export type CasesTable = { caption: string; head: string[]; rows: string[][] };
export type JointCasesView = { lead: string; second: string | null; rest: string[]; method: string; figures: CasesFigure[]; tables: CasesTable[]; folds: { title: string; table: CasesTable }[] };

/** A case as a label names it: its own name, "as described" for the joint itself, or its place in the list. */
export const caseName = (c: JointCase): string => (c.name ? (/=/.test(c.name) ? bareName(c.name) : cap(bareName(c.name))) : c.differs.length ? `Joint ${c.number}` : "As described");
const bareName = (name: string): string => name.replace(/^(?:the|an?)\s+(?=\S)/i, "");
const JOINT_NOUN = /\b(?:joints?|laps?|patch(?:es)?|straps?|repairs?|designs?|configurations?|splices?|versions?|doublers?)\b/i;
/** A name that is a value, a count of plies or steps, or what it is without ("l = 30 mm", "5th ply", "four plies", "without the steps") is what the joint has,
 *  not what it is; one that says the joint itself ("the 4-ply patch", "a lap having 4 plies") is not. */
const isValue = (bare: string): boolean => /=|^(?:with|without|having)\s/i.test(bare) || (/(?:^|\s)(?:pl(?:y|ies)\b|steps?$)/i.test(bare) && !JOINT_NOUN.test(bare)) || /^[\d.]+\s*(?:in|inch|inches|mm|cm|m|ft|mils?|[kM]?si|psi|[kMG]?Pa|N|lb|%|°)(?![\w-])/i.test(bare);
/** The same within a sentence: "the stepped joint", "Joint P", "the joint with l = 30 mm". A name ending in a letter or a number of its own takes no article. */
export function caseSaid(c: JointCase): string {
  if (!c.name) return c.differs.length ? `joint ${c.number}` : "the joint as described";
  const bare = bareName(c.name);
  if (isValue(bare)) return `the joint ${withValue(bare)}`;
  if (/(?:^|\s)(?:[A-Z]|[a-z]|\d+|[ivx]+)$/.test(bare) || /^(?:my|our|your|this|that|its)\s/i.test(bare)) return bare;
  // a heading's capitals ("Step-Lap Joint") are not a name's
  const said = /\s(?:joints?|laps?|patch|strap|repair|design|configuration|splice)$/i.test(bare) ? bare.replace(/\b[A-Z](?=[a-z])/g, (l) => l.toLowerCase()) : bare;
  return /^[A-Z]/.test(said) ? said : `the ${said}${/(?:ed|plain|single|double|long|short|thick|thin|baseline|original|straight|flush|-ply|-step)$/.test(said) ? " joint" : ""}`;
}
/** "with l = 30 mm", "with the 5th ply", "with 45 mm", "with a 45 mm overlap", "with an additional ply", "without the steps". */
function withValue(bare: string): string {
  if (/^(?:with|without|having)\s/i.test(bare)) return bare;
  const counted = /^(?:\d+(?:st|nd|rd|th)|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|last)\b/i.test(bare);
  const single = /^[\d.]+ \S+ [a-z]/i.test(bare) || (/\s(?:ply|step)$/i.test(bare) && !/^(?:one|\d)/i.test(bare));
  return `with ${counted ? "the " : single ? (/^(?:8|11(?![\d])|18(?![\d])|[aeiou])/i.test(bare) ? "an " : "a ") : ""}${bare}`;
}
/** Where a value of a case is: "in Type A", "in the stepped joint", "with l = 30 mm". */
const inCase = (c: JointCase): string => (c.name && isValue(bareName(c.name)) ? withValue(bareName(c.name)) : `in ${caseSaid(c)}`);

/** What each measure is, and how it is said of a case, its value after it. */
const MEASURES: Record<Measure, { what: string; says: string }> = {
  peak_shear: { what: "largest shear stress", says: "The largest shear stress is" }, elastic_limit_load: { what: "elastic limit load", says: "The adhesive yields at" },
  failure_load: { what: "load the adhesive fails at", says: "The adhesive fails at" }, expected_load: { what: "load it is expected to fail at", says: "The expected failure load is" },
  design_load: { what: "load at the strain stated", says: "The adhesive reaches the strain stated at" } };

/** Whether every joint's adhesive takes no strain past its elastic one: it then fails where another would yield, and is said to. */
const brittle = (worked: JointCase[]): boolean => worked.some((c) => c.adhesives.some((a) => !a.no_load)) && worked.every((c) => c.adhesives.every((a) => a.no_load || (typeof a.failure_load === "number" && typeof a.elastic_limit_load === "number" && shown(a.failure_load) === shown(a.elastic_limit_load))));
/** Whether every joint has a measure: one with no load beside the others' is named with why, and one whose adhesive fails first has no stress. */
const allHave = (worked: JointCase[], m: Measure): boolean => worked.length > 0 && worked[0].adhesives.every((_, k) => worked.some((c) => typeof c.adhesives[k][m] === "number"))
  && worked.every((c) => c.adhesives.every((a) => typeof a[m] === "number" || !!a.no_load || (m === "peak_shear" && a.past_failure === true)));

/** Whether a joint of these is pushed, and whether a pushed one is a single lap. */
const pushedIn = (worked: JointCase[], found: JointCasesFound) => { const push = worked.filter((c) => (c.joint?.applied?.load ?? 0) < 0); return { pushed: push.length > 0, single: push.some((c) => !(c.joint?.middle ?? found.middle)) }; };

/** The measure an answer leads with: what is asked, where every case that is worked has it. */
function leads(found: JointCasesFound, asks: CasesAsks): Measure | null {
  const worked = found.cases.filter((c) => !c.refused), has = (m: Measure) => allHave(worked, m);
  const order: Measure[] = asks === "breaks" ? ["expected_load", "failure_load", "elastic_limit_load", "peak_shear"] : asks === "failure" ? ["failure_load", "elastic_limit_load", "peak_shear"]
    : asks === "limit" ? ["elastic_limit_load", "failure_load", "peak_shear"] : asks === "whole" ? ["expected_load", "elastic_limit_load", "peak_shear"] : ["peak_shear", "elastic_limit_load"];
  // each at its own elastic limit has the same largest stress, the adhesive's strength: the loads are then what differs
  const atOwn = worked.every((c) => c.adhesives.every((a) => a.basis !== "load"));
  const lead = order.filter((m) => m !== "peak_shear" || !atOwn).find(has);
  // the adhesive's own load is no answer where something else fails first with the bending of the overlap in it: what the joint fails at leads
  if (found.bending?.loads === "bent" && (lead === "failure_load" || lead === "elastic_limit_load") && has("expected_load") && worked.some((c) => c.adhesives.some((a) => typeof a.expected_load === "number" && typeof a[lead] === "number" && a.expected_load < a[lead]!))) return "expected_load";
  if (lead === "elastic_limit_load" && brittle(worked)) return "failure_load";
  return lead ?? (has("peak_shear") ? "peak_shear" : null);
}

/** Whether two asks set the same joints side by side: one card then answers both (ADR-0238 amendment 4). */
export const sameCases = (a: JointCased, b: JointCased): boolean => JSON.stringify([a.joint, a.ask.cases, a.ask.against]) === JSON.stringify([b.joint, b.ask.cases, b.ask.against]);
/** The same joints asked for several things: each answer after the other, no sentence said twice, and each drawing and table once. */
export function togetherView(views: JointCasesView[]): JointCasesView & { also: { lead: string; second: string | null; rest: string[] }[] } {
  const [first, ...others] = views, told = new Set([first.lead, first.second, ...first.rest].map((line) => line?.replace(/\.$/, "").toLowerCase()));
  const fresh = (line: string) => { const key = line.replace(/\.$/, "").toLowerCase(); return told.has(key) ? false : (told.add(key), true); };
  const drawn = new Set(first.figures.map((f) => f.title)), tabled = new Set(first.tables.map((t) => t.caption));
  const also = others.map((v) => ({ lead: fresh(v.lead) ? v.lead : null, rest: [...(v.second ? [v.second] : []), ...v.rest].filter(fresh) })).flatMap((v) => { const [lead, ...rest] = [...(v.lead ? [v.lead] : []), ...v.rest]; return lead ? [{ lead: lead.replace(/\.$/, ""), second: rest[0] ?? null, rest: rest.slice(1) }] : []; });
  const figures = [...first.figures, ...others.flatMap((v) => v.figures.filter((f) => (drawn.has(f.title) ? false : (drawn.add(f.title), true))))], tables = [...first.tables, ...others.flatMap((v) => v.tables.filter((t) => (tabled.has(t.caption) ? false : (tabled.add(t.caption), true))))];
  return { ...first, also, figures, tables, folds: first.folds.filter((f) => !tables.some((t) => t.caption === f.table.caption)) };
}

/** Several joints side by side as their card shows them. */
export function jointCasesView({ ask, found }: Pick<JointCased, "ask" | "found">, uncounted: Uncounted = false): JointCasesView {
  const stress = unitText(found.units.stress), length = unitText(found.units.length), force = `${unitText(found.units.force)}${found.loading === "shear" ? " of in-plane shear" : ""}`;
  const worked = found.cases.filter((c) => !c.refused), several = found.adhesives.length > 1, two = worked.length === 2, glue = (k: number) => adhesiveName({ name: found.adhesives[k] }, k);
  const measure = leads(found, ask.asks), isLoad = (m: Measure) => m !== "peak_shear", said = (m: Measure, value: number) => `${shown(value)} ${isLoad(m) ? force : stress}`;
  const at = (c: JointCase, k: number) => c.adhesives[k];
  // which loads these are (ADR-0184 amendment 47): with the bending of the overlap in them, or of the bond held flat, which the curves, the places and the ratios are of either way
  const bends = found.bending?.loads === "bent", heldFlat = found.bending ? ", with the bond held flat" : "", allFlat = bends ? "" : heldFlat;
  // a load that leads says itself what is not checked (amendment 58); a stress, or a joint sheared alone, has no peel in it
  const sheared = found.loading === "shear", leadIs = measure && isLoad(measure) && !sheared ? loadIsOf(found.bending, { ...pushedIn(worked, found), adhesive: glue }) : allFlat;

  /** The cases beside each other in one measure: the higher first, with how many times the other it is. */
  const beside = (m: Measure, k = 0): string => {
    const ranked = worked.filter((c) => typeof at(c, k)[m] === "number").sort((a, b) => Math.abs(at(b, k)[m]!) - Math.abs(at(a, k)[m]!));
    if (ranked.length < 2) return ranked.length ? one(ranked[0], m, k) : "";
    const [high, low] = [ranked[0], ranked[ranked.length - 1]], value = (c: JointCase) => said(m, Math.abs(at(c, k)[m]!)), times = found.beside[k]?.[m]?.[high.number - 1];
    if (value(high) === value(low)) return `${MEASURES[m].says} ${value(high)} in ${ranked.length === 2 ? "both" : `all ${ranked.length}`}`;
    const over = typeof times === "number" ? `${shown(times)} times ` : "against ";
    return `${one(high, m, k)}, ${over}${ranked.length === 2 ? "the" : "the lowest,"} ${value(low)} ${inCase(low)}`;
  };
  const one = (c: JointCase, m: Measure, k: number): string => `${MEASURES[m].says} ${said(m, Math.abs(at(c, k)[m]!))} ${inCase(c)}`;

  const rest: string[] = [], over = found.against ? overRange(found, ask.asks) : null, transverse = worked.length > 0 && worked.every((c) => c.adhesives.every((a) => typeof a.ratio === "number"));
  // the load an adhesive fails at is asked for: each joint is then shown at its own, where the adhesive yields before it fails
  const atFailure = !over && (ask.asks === "failure" || ask.asks === "breaks") && worked.length > 0 && worked.every((c) => at(c, 0).at_failure?.yielded.length);
  const falls = (k: number) => `With the adherends' shear through their thickness, the largest stress falls to ${listed(worked.map((c) => `${shown(at(c, k).ratio!)} of what it was ${inCase(c)}`))}${heldFlat}`;
  const lead = over ? over.lead : ask.asks === "transverse" && transverse && !several ? falls(0) : !measure ? `${worked.length} joints side by side` : several ? `${cap(MEASURES[measure].what)} of each joint, with each adhesive${leadIs}` : `${beside(measure)}${leadIs}`;
  if (over) rest.push(...over.rest);
  if (!over) rest.push(...bentBeside(worked, force, several ? glue : null), ...noLoads(worked, several ? glue : null), ...(allFlat ? ["What follows is of the bond held flat too."] : []));
  if (several && measure && !over) rest.push(...found.adhesives.map((_, k) => `${cap(glue(k))}: ${beside(measure, k)}.`));
  if (!over) {
    if (ask.asks === "transverse" && transverse && measure && !several) rest.push(`${beside(measure)}.`);
    if (ask.asks !== "transverse" && transverse && !several) rest.push(`${falls(0)}.`);
    const stated = (c: JointCase) => c.joint?.applied?.load;
    const past = bends ? worked.filter((c) => c.adhesives.some((a) => { const fails = a.expected_load ?? a.failure_load; return typeof fails === "number" && (stated(c) ?? 0) > fails; })) : worked.filter((c) => at(c, 0).basis === "load" && typeof at(c, 0).failure_load === "number" && Math.abs(at(c, 0).load!) > at(c, 0).failure_load!);
    // the same loads again under another name say nothing more
    const values = (m: Measure) => worked.map((c) => shown(Math.abs(at(c, 0)[m] ?? NaN))).join(" "), told = new Set(measure ? [values(measure)] : []);
    for (const m of [...(brittle(worked) ? [] : ["elastic_limit_load" as const]), "failure_load", "expected_load", "design_load", "peak_shear"] as const) {
      if (m === measure || told.has(values(m)) || several || !allHave(worked, m) || (bends && m === "failure_load" && measure !== m && worked.every((c) => at(c, 0).no_load || (at(c, 0).expected_load ?? Infinity) < at(c, 0).failure_load!)) || (m === "peak_shear" && worked.some((c) => at(c, 0).basis !== "load"))) continue;
      if (m === "expected_load" && worked.every((c) => at(c, 0).first === "adhesive")) continue; // the adhesive's own failure, said already
      told.add(values(m));
      rest.push(`${beside(m)}.`);
    }
    const gone = past.filter((c) => c.adhesives.every((a) => a.past_failure));
    if (bends && past.length) rest.push(`${cap(listed(past.map(caseSaid)))} ${past.length > 1 ? "fail" : "fails"} below the load stated${several ? " with one adhesive or more" : ""}${gone.length ? `, so no stress is given${gone.length < past.length ? ` for ${listed(gone.map(caseSaid))}` : ""}` : ""}.`);
    else if (past.length && !several) rest.push(`${cap(listed(past.map(caseSaid)))} ${past.length > 1 ? "fail" : "fails"} below the load stated: the stress given for ${past.length > 1 ? "them" : "it"} is what it would be if the adhesive held.`);
    if (!several) rest.push(...(atFailure ? yieldedThen(worked, { force, length }) : []), ...yieldsWhere(worked, found).map((line) => line.replace(/\.$/, `${bends ? heldFlat : ""}.`)), ...(past.length || worked.some((c) => (stated(c) ?? 0) > (at(c, 0).bent?.elastic_limit_load ?? Infinity)) ? [] : holds(worked)), ...first(worked, found), ...(ask.asks === "breaks" || ask.asks === "whole" ? partLoads(worked, found, force) : []));
    const short = worked.filter((c) => c.adhesives.some((a) => a.missing.includes("plastic_strain")));
    if ((ask.asks === "failure" || ask.asks === "breaks") && worked.some((c) => c.adhesives.some((a) => a.failure_load === null && !a.no_load))) rest.push(short.length || worked.every((c) => c.adhesives.every((a) => a.elastic_limit_load !== null))
      ? "Where the adhesive is brittle, that is the load it fails at. State its plastic shear strain, and the load it fails at past its yield is worked out too." : "State the adhesive's shear strength and its plastic shear strain, and the load it fails at is worked out too.");
  }
  if (!over && bends) rest.push(...asHeldFlat(worked, measure, force, several ? glue : null));
  const given = over ? found.against!.bending : found.bending;
  const gives = !sheared && worked.some((c) => c.adhesives.some((a) => typeof a.elastic_limit_load === "number" || typeof a.failure_load === "number" || typeof a.expected_load === "number"));
  if (worked.length && (given || gives || ["limit", "failure", "breaks", "whole"].includes(ask.asks))) rest.push(...comparedLeavesOut(given, length, (side) => partSaid(found, side), glue));
  for (const c of found.cases) if (c.refused) rest.push(`${cap(caseSaid(c))} can't be worked: ${c.refused.replace(/\.$/, "")}.`);
  // values along the bond asked for: each joint's own at its steps' ends are the table, and the joints side by side the fold
  const sideBySide = summary(found, worked, { stress, force, length, two, several, glue }), along = { title: "Every value at the steps' ends", table: ends(found, worked, { stress, force, length, several, glue }) }, placed = !over && (ask.asks === "stations" || ask.asks === "forces");
  const factors = found.adhesives.flatMap((_, k) => factorRows(worked.map((c) => ({ at: inCase(c), factor: c.safety?.factor ?? null, held: c.adhesives[k].bent?.safety ?? c.adhesives[k].safety })), force, several ? glue(k) : null));
  if (over && factors.length) factors.push("The loads over the range are given with no factor of safety applied.");
  return { ...withFactorLines({ lead, second: rest[0] ?? null, rest: rest.slice(1) }, factors, !over && ask.asks !== "transverse" && !!measure && isLoad(measure), uncounted), method: comparedMethod(given, worked.length > 1 ? "each joint worked on its own" : ""),
    figures: over ? [over.figure] : profiles(found, worked, ask.asks, { stress, force, length }, atFailure), tables: [over ? over.table : placed ? along.table : sideBySide],
    folds: [...(over ? [{ title: worked.length > 1 ? "Each joint as stated" : "The joint as stated", table: sideBySide }] : placed ? [{ title: "The joints side by side", table: sideBySide }] : []), ...(placed ? [] : [along])] };
}

/** Under loads of the bond held flat: those with the bending in them, wherever it is worked. They are the lower ones, so they stand first. */
function bentBeside(worked: JointCase[], force: string, glue: ((k: number) => string) | null): string[] {
  const each = worked.flatMap((c) => c.adhesives.flatMap((a, k) => { if (!a.bent) return []; const fails = a.bent.expected_load ?? a.bent.failure_load, where = `${inCase(c)}${glue ? `, ${glue(k)}` : ""}`;
    return [typeof fails === "number" ? `it fails at ${shown(fails)} ${force} ${where}` : typeof a.bent.elastic_limit_load === "number" ? `the elastic limit is ${shown(a.bent.elastic_limit_load)} ${force} ${where}` : `no load is known ${where}`]; }));
  return each.length ? [`With the bending of the overlap: ${each.join("; ")}.`] : [];
}
/** Under loads with the bending in them: the ones the bond held flat would give, which most textbooks print; the load at a strain is worked for that bond alone. */
function asHeldFlat(worked: JointCase[], led: Measure | null, force: string, glue: ((k: number) => string) | null): string[] {
  return worked[0].adhesives.flatMap((_, k) => { const known = worked.filter((c) => c.adhesives[k].held_flat), of = (m: keyof HeldFlat) => known.filter((c) => typeof c.adhesives[k].held_flat![m] === "number");
    const order: (keyof HeldFlat)[] = ["expected_load", "failure_load", "elastic_limit_load"], m = [...order.filter((each) => each === led), ...order].find((each) => of(each).length === known.length);
    return ([m, "design_load"] as const).flatMap((each) => { const has = each ? of(each) : []; if (!each || !has.length) return [];
      const loads = has.map((c) => shown(Math.abs(c.adhesives[k].held_flat![each]!))), same = has.length === worked.length && loads.every((load) => load === loads[0]);
      return [`${glue ? `${cap(glue(k))}, with` : "With"} the bond held flat, the ${MEASURES[each].what} would be ${same ? `${loads[0]} ${force} in ${has.length === 2 ? "both" : "each"}` : listed(has.map((c, n) => `${loads[n]} ${force} ${inCase(c)}`))}.`]; }); });
}
/** Why a joint has no load beside the others', one line for each reason. */
function noLoads(worked: JointCase[], glue: ((k: number) => string) | null): string[] {
  return worked[0]?.adhesives.flatMap((_, k) => [...new Set(worked.flatMap((c) => c.adhesives[k].no_load ?? []))].map((why) => {
    const those = `${listed(worked.filter((c) => c.adhesives[k].no_load === why).map(caseSaid))}${glue ? ` with ${glue(k)}` : ""}`;
    return why === "soft" ? `The load ${those} would fail at is not given: the adhesive is too soft there for its peel to be worked by hand, and it may peel first.`
      : `No load is given for ${those}. The overlap bends as it is pulled, which lowers it, and that can't be worked there: ${WHY_NOT_BENT[why] ?? "its bending is not worked"}.`; })) ?? [];
}

/** An adherend within a sentence, by its name or by what the load does there. */
const partSaid = (found: JointCasesFound, side: Side): string => { const name = found.adherends[side]?.trim(); return name ? (/^(?:the|each)\s/i.test(name) ? name : `the ${name}`) : side === "load_in" ? "the part the load comes in through" : "the part the load leaves through"; };

/** Where along its bond a case yields first: "both ends of the bond", "the start of the bond, where the strap ends". */
function placeSaid(c: JointCase, found: JointCasesFound): string {
  const size = c.length ?? 0, places = c.adhesives[0].yields_at, start = places.some((p) => p.x <= 1e-9 * size), end = places.some((p) => p.x >= size * (1 - 1e-9));
  const inside = places.filter((p) => p.x > 1e-9 * size && p.x < size * (1 - 1e-9)).map((p) => `the ${p.fraction < 0.5 ? "start" : "end"} of step ${p.step}`);
  const tip = (side: Side) => (found.doubler ? "" : found.adherends[side]?.trim() ? `, where ${partSaid(found, side)} ${/[^s]s$/.test(partSaid(found, side)) ? "end" : "ends"}` : `, where the load ${side === "load_out" ? "comes in" : "leaves"}`);
  const own = start && end ? ["both ends of the bond"] : start ? [`the start of the bond${tip("load_out")}`] : end ? [`the far end of the bond${tip("load_in")}`] : [];
  return listed([...own, ...inside.slice(0, 4)]);
}
function yieldsWhere(worked: JointCase[], found: JointCasesFound): string[] {
  const known = worked.filter((c) => c.adhesives[0].yields_at.length);
  if (!known.length) return [];
  const said = known.map((c) => placeSaid(c, found));
  return known.length > 1 && said.every((s) => s === said[0]) ? [`${known.length === 2 ? "Both" : "All"} ${brittle(known) ? "fail" : "yield"} first at ${said[0]}.`] : known.map((c, k) => `${cap(caseSaid(c))} ${brittle(known) ? "fails" : "yields"} first at ${said[k]}.`);
}
/** Whether each stays elastic under the load stated. */
function holds(worked: JointCase[]): string[] {
  if (!worked.every((c) => typeof c.adhesives[0].elastic === "boolean")) return [];
  const stays = worked.filter((c) => c.adhesives[0].elastic), past = worked.filter((c) => !c.adhesives[0].elastic);
  return [!past.length ? `${worked.length === 2 ? "Both stay" : "All stay"} elastic under the load stated.` : !stays.length ? `${worked.length === 2 ? "Both are" : "All are"} past their elastic limit under the load stated.`
    : `Under the load stated, ${listed(stays.map(caseSaid))} ${stays.length > 1 ? "stay" : "stays"} elastic and ${listed(past.map(caseSaid))} ${past.length > 1 ? "do" : "does"} not.`];
}
/** What goes first in each, where an adherend's strength is stated. */
function first(worked: JointCase[], found: JointCasesFound): string[] {
  const checked = worked.filter((c) => Object.keys(c.adhesives[0].breaks).length || c.adhesives[0].first === "peel");
  if (!checked.length) return [];
  const goes = checked.map((c) => { const a = c.adhesives[0]; return a.first === "peel" ? (Object.keys(a.breaks).length ? "its adhesive peels before either part breaks" : "its adhesive peels first") : a.first === "adhesive" ? "its adhesive fails before either part breaks" : a.first ? `${partSaid(found, a.first)} breaks before the adhesive fails` : a.missing.includes("plastic_strain") || a.missing.includes("shear_strength") ? "its adhesive reaches its shear strength before a part breaks" : null; });
  if (goes.every((g) => g !== null && g === goes[0])) return [`In ${checked.length === 2 ? "both" : "each"}, ${goes[0]!.replace(/^its adhesive/, "the adhesive")}.`];
  return checked.flatMap((c, k) => (goes[k] ? [`${cap(inCase(c))}, ${goes[k]}.`] : []));
}
/** The load each part breaks at in every joint, one the adhesive fails before in a bond that held that far. */
function partLoads(worked: JointCase[], found: JointCasesFound, force: string): string[] {
  return (["load_in", "load_out"] as const).flatMap((side) => {
    const known = worked.flatMap((c) => { const row = c.adhesives[0].breaks[side], load = row && (row.load ?? row.held ?? row.whole); return typeof load === "number" ? [{ c, load: shown(load) }] : []; });
    if (!known.length) return [];
    const same = known.length > 1 && known.length === worked.length && known.every((k) => k.load === known[0].load), where = same ? [`${known[0].load} ${force} in ${known.length === 2 ? "both" : "each"}`] : known.map((k) => `${k.load} ${force} ${inCase(k.c)}`);
    return [`${cap(partSaid(found, side))} would break at ${listed(where)}, if the bond held that far.`];
  });
}
/** How much of each bond has yielded at the load its adhesive fails at, and the most a longer one would carry. */
function yieldedThen(worked: JointCase[], { force, length }: { force: string; length: string }): string[] {
  const most = new Set(worked.map((c) => (typeof c.adhesives[0].longest === "number" ? shown(c.adhesives[0].longest) : null))), [longest] = most;
  return [...worked.map((c) => {
    const { yielded, elastic_length } = c.adhesives[0].at_failure!, own = yielded.map((z) => shown(z.length)), size = c.length ?? 0;
    const ends = yielded.length === 2 && own[0] === own[1] && yielded[0].from <= 1e-9 * size && yielded[1].to >= size * (1 - 1e-9);
    return `${cap(inCase(c))}, the adhesive has then yielded over ${ends ? `${own[0]} ${length} at each end` : `${listed(own)} ${length}`}, and ${shown(elastic_length)} ${length} is still elastic.`;
  }), ...(most.size === 1 && longest ? [`However long the overlap, the bond carries ${longest} ${force} at most.`] : [])];
}

type Words = { stress: string; force: string; length: string };
/** The cases as a table: up to three stand side by side, a row for each measure; more go down it, a row each. */
function summary(found: JointCasesFound, worked: JointCase[], { stress, force, length, two, several, glue }: Words & { two: boolean; several: boolean; glue: (k: number) => string }): CasesTable {
  type Row = { head: string; of: (c: JointCase, k: number) => string | null };
  const value = (v: number | null | undefined): string | null => (typeof v === "number" ? shown(Math.abs(v)) : null), side = (which: Side) => partSaid(found, which);
  const loaded = worked.some((c) => c.adhesives.some((a) => a.basis === "load")), lengths = new Set(worked.map((c) => `${c.length}/${c.steps}`)).size > 1;
  const times = (m: Measure): Row => ({ head: two ? "Ratio" : "Over the lowest", of: (c, k) => { const row = found.beside[k]?.[m]; return row && row[c.number - 1] !== null && row[c.number - 1] !== undefined && new Set(worked.map((w) => shown(row[w.number - 1] ?? 0))).size > 1 ? shown(row[c.number - 1]!) : null; } });
  const kind = (m: Measure, head: string): Row[] => [{ head, of: (c, k) => value(c.adhesives[k][m]) }, times(m)];
  const flat = found.bending ? ", held flat" : "";
  const rows: Row[] = [
    { head: "What differs", of: (c) => c.differs.join("; ") || (c.name || worked.some((w) => w.differs.length) ? "as described" : null) },
    ...(lengths ? [{ head: `Bond, ${length}`, of: (c: JointCase) => `${shown(c.length ?? 0, 6)}${(c.steps ?? 1) > 1 ? ` in ${c.steps} steps` : ""}` }] : []),
    ...(loaded ? [...kind("peak_shear", `Largest shear, ${stress}`), { head: `Where, ${length}`, of: (c: JointCase, k: number) => value(c.adhesives[k].peak_at ? positionOf(c.adhesives[k].peak_at!) : null) }] : []),
    { head: `Stress over that without the adherends' shear${flat}`, of: (c, k) => value(c.adhesives[k].ratio) },
    ...(brittle(worked) ? [] : kind("elastic_limit_load", `Yields at, ${force}`)), ...kind("failure_load", `Adhesive fails at, ${force}`), ...kind("design_load", `At the strain stated, ${force}`),
    ...(["load_in", "load_out"] as const).map((which): Row => ({ head: `Load that breaks ${side(which)}, ${force}`, of: (c, k) => { const row = c.adhesives[k].breaks[which]; return row ? value(row.load ?? row.held ?? row.whole) : null; } })),
    { head: `Adhesive peels at, ${force}`, of: (c, k) => value(c.adhesives[k].peel_load) },
    { head: `Expected to fail at, ${force}`, of: (c, k) => value(c.adhesives[k].expected_load) },
    { head: `Fails at as the overlap bends, ${force}`, of: (c, k) => value(c.adhesives[k].bent?.expected_load ?? c.adhesives[k].bent?.failure_load) },
  ];
  const lines = found.adhesives.flatMap((_, k) => rows.map((r) => ({ head: several ? `${r.head}, ${glue(k)}` : r.head, cells: worked.map((c) => r.of(c, k)) })).filter((r, n) => r.cells.some((cell) => cell !== null) && !(k && (n === 0 || r.head.startsWith("Bond,")))));
  const first = worked.find((c) => !c.differs.length), taken = first && worked.some((c) => c.differs.length) ? ` What is not stated of another one is as in ${caseSaid(first)}.` : "";
  const caption = `The joints side by side${found.bending?.loads === "flat" ? ", with the bond held flat" : ""}.${taken}`, cell = (text: string | null) => text ?? "–";
  if (worked.length <= 3) return { caption, head: ["", ...worked.map(caseName)], rows: lines.map((r) => [r.head, ...r.cells.map(cell)]) };
  return { caption, head: ["Joint", ...lines.map((r) => r.head)], rows: worked.map((c, n) => [caseName(c), ...lines.map((r) => cell(r.cells[n]))]) };
}

/** Every case at each end of its steps: the shear there and the load in each part. */
function ends(found: JointCasesFound, worked: JointCase[], { stress, force, length, several, glue }: Words & { several: boolean; glue: (k: number) => string }): CasesTable {
  return { caption: `Each joint at the ends of its steps, under the load its row gives${found.bending ? ", with the bond held flat" : ""}.`, head: ["Joint", `Load, ${force}`, `Along the bond, ${length}`, `Shear, ${stress}`, `In ${partSaid(found, "load_in")}, ${force}`, `In ${partSaid(found, "load_out")}, ${force}`],
    rows: worked.flatMap((c) => c.adhesives.flatMap((a, k) => a.boundaries.map((b, n) => [n ? "" : `${caseName(c)}${several ? `, ${glue(k)}` : ""}`, n || a.load === null ? "" : shown(Math.abs(a.load)), shown(positionOf(b)), shown(Math.abs(b.shear)), shown(b.load_in_force), shown(b.load_out_force)]))) };
}

/** The shear stress and the load handed over along every joint's bond, one line for each on one graph. */
function profiles(found: JointCasesFound, cases: JointCase[], asks: CasesAsks, { stress, force, length }: Words, atFailure = false): CasesFigure[] {
  const drawn = cases.filter((c) => c.adhesives[0].curve.length).map((c) => (!atFailure ? c : { ...c, adhesives: c.adhesives.map((a) => ({ ...a, basis: "failure" as const, load: a.at_failure!.load, curve: a.at_failure!.curve })) }));
  if (!drawn.length) return [];
  const same = drawn.every((c) => c.adhesives[0].basis === "load"), load = same ? drawn[0].adhesives[0].load : null, own = drawn.every((c) => c.adhesives[0].basis === "limit");
  const under = `${load !== null && drawn.every((c) => c.adhesives[0].load === load) ? `at ${shown(Math.abs(load))} ${force}` : own ? "each at its elastic limit" : atFailure ? "each at the load its adhesive fails at" : "each at its own load"}${found.bending ? ", bond held flat" : ""}`;
  const down = drawn.every((c) => c.adhesives[0].curve.every((p) => p.shear <= 0)), ticks = [...new Map(drawn.flatMap((c) => c.adhesives[0].boundaries.map((b) => [shown(b.x, 6), b.x] as const))).values()].sort((a, b) => a - b);
  const bounds = ticks.map((x) => ({ x, label: shown(x, 3) })), across = `${length} along the bond${found.adherends.load_out?.trim() && !found.doubler ? "" : ", from where the load comes in"}`;
  const line = (c: JointCase, k: number, y: (p: JointCasedAdhesive["curve"][number]) => number): PlotSeries => ({ name: caseName(c), color: CATEGORICAL[k % CATEGORICAL.length], points: c.adhesives[0].curve.map((p) => ({ x: p.x, y: y(p) })) });
  const strengths = new Set(drawn.map((c) => c.joint?.adhesives[0]?.shear_strength)), [strength] = strengths, adhesive = found.adhesives.length > 1 ? `, ${adhesiveName({ name: found.adhesives[0] }, 0)}` : "";
  const shear: CasesFigure = { key: "shear", title: `Shear in each bond${adhesive}`, note: `${stress}, ${under}`, series: drawn.map((c, k) => line(c, k, (p) => (down ? -p.shear : p.shear))), bounds, unit: stress, across,
    limit: strengths.size === 1 && typeof strength === "number" ? { value: strength, label: `adhesive ${brittle(cases) ? "fails" : "yields"}, ${shown(strength, 6)} ${stress}` } : null, alt: `The adhesive's shear stress along each joint's bond in ${stress}, ${under}` };
  const known = drawn.every((c) => c.adhesives[0].curve.every((p) => typeof p.load_out_force === "number")), out = partSaid(found, "load_out");
  const loads: CasesFigure = { key: "forces", title: `Load in ${out}`, note: `${force}, ${under}`, series: drawn.map((c, k) => line(c, k, (p) => p.load_out_force!)), bounds, unit: force, across, limit: null, alt: `The load in ${out} along each joint's bond in ${force}, ${under}` };
  if (atFailure) return [shear, { key: "strain", title: `Shear strain in each bond${adhesive}`, note: under, bounds, unit: "", across, limit: null, alt: `The adhesive's shear strain along each joint's bond, ${under}`,
    series: drawn.map((c, k) => ({ name: caseName(c), color: CATEGORICAL[k % CATEGORICAL.length], points: c.adhesives[0].curve.map((p, n) => ({ x: p.x, y: Math.abs(c.adhesives[0].at_failure!.strain_curve[n]) })) })) }];
  return !known ? [shear] : asks === "forces" ? [loads, shear] : [shear, loads];
}

/** The share of each adherend's thickness that shears with the bond, a third where the joint states none. */
const shareSaid = (joint: JointTable | null | undefined): string => portionSaid(joint?.transverse?.share ?? 1 / 3);
const portionSaid = (share: number): string => (Math.abs(share - 1 / 3) < 1e-9 ? "a third" : Math.abs(share - 1 / 4) < 1e-9 ? "a quarter" : `${shown(share)}`);

/** Every case over the range of one more input: how what is asked runs, a line for each on one graph, and the table of the round values. */
function overRange(found: JointCasesFound, asks: CasesAsks): { lead: string; rest: string[]; figure: CasesFigure; table: CasesTable } {
  const over = found.against!, stress = unitText(found.units.stress), force = unitText(found.units.force), unit = unitText(over.unit), worked = found.cases.filter((c) => !c.refused), bends = over.bending?.loads === "bent";
  const has = (m: Exclude<keyof Ranged, "other">) => over.rows.some((r) => worked[bends ? "some" : "every"]((c) => typeof r.cases[c.number - 1]?.[0]?.[m] === "number"));
  const order: Exclude<keyof Ranged, "other">[] = asks === "transverse" ? ["ratio", "peak_shear", "elastic_limit_load"] : asks === "failure" || asks === "breaks" ? ["expected_load", "failure_load", "elastic_limit_load", "peak_shear"] : asks === "limit" ? ["elastic_limit_load", "failure_load", "peak_shear"]
    : asks === "whole" ? ["ratio", "elastic_limit_load", "peak_shear"] : ["peak_shear", "ratio", "elastic_limit_load"];
  const m = order.find(has) ?? "elastic_limit_load", is = m === "peak_shear" ? stress : m === "ratio" ? "" : force;
  const heldFlat = over.bending && (!bends || m === "ratio") ? ", with the bond held flat" : "";
  const leadIs = m === "ratio" || m === "peak_shear" || found.loading === "shear" ? heldFlat : loadIsOf(over.bending, { ...pushedIn(worked, found), adhesive: (k) => adhesiveName({ name: found.adhesives[k] }, k) });
  const what = m === "ratio" ? "largest shear stress over the one without the adherends' shear" : MEASURES[m].what, short = m === "ratio" ? "ratio of the largest stresses" : what;
  const points = (c: JointCase) => over.rows.flatMap((r) => { const y = r.cases[c.number - 1]?.[0]?.[m]; return typeof y === "number" ? [{ x: r.value, y, round: r.round }] : []; });
  const lines = worked.map((c) => ({ c, points: points(c) })).filter((l) => l.points.length > 1);
  const way = (p: { y: number }[]) => { const steps = p.slice(1).map((q, k) => Math.sign(Number((q.y - p[k].y).toPrecision(3)))).filter((s) => s !== 0); return !steps.length ? "stays" : steps.every((s) => s > 0) ? "rises" : steps.every((s) => s < 0) ? "falls" : "turns"; };
  const ways = lines.map((l) => way(l.points)), runs = (l: typeof lines[number], as = is) => { const [a, b] = [l.points[0], l.points[l.points.length - 1]]; return `from ${withUnit(shown(a.y), as)} at ${withUnit(shown(a.x, 6), unit)} to ${withUnit(shown(b.y), as)} at ${withUnit(shown(b.x, 6), unit)}`; };
  const all = ways.length > 0 && ways.every((w) => w === ways[0]) && (ways[0] === "rises" || ways[0] === "falls");
  const alone = worked.length === 1, lead = all ? `The ${short} ${ways[0]} with the ${over.name}${alone ? "" : ` in ${lines.length === 2 ? "both" : "each"}`}${leadIs}` : `The ${short} over the ${over.name}${leadIs}`;
  const table: CasesTable = { caption: `The ${what}${alone ? "" : " of each joint"} over the ${over.name}${heldFlat}.`, head: [`${cap(over.name)}${unit ? `, ${unit}` : ""}`, ...worked.map((c) => (alone ? `${cap(short)}${is ? `, ${is}` : ""}` : `${caseName(c)}${is ? `, ${is}` : ""}`))],
    rows: over.rows.filter((r) => r.round).map((r) => [shown(r.value, 6), ...worked.map((c) => { const y = r.cases[c.number - 1]?.[0]?.[m]; return typeof y === "number" ? shown(y) : "–"; })]) };
  const turned = lines.filter((_, k) => ways[k] === "turns").map((l) => { const best = l.points.reduce((a, b) => (m === "peak_shear" || m === "ratio" ? b.y < a.y : b.y > a.y) ? b : a); return `${alone ? "It" : cap(inCase(l.c)).concat(" it")} is ${m === "peak_shear" || m === "ratio" ? "lowest" : "highest"} at ${withUnit(shown(best.x, 6), unit)}.`; });
  // the other share of each thickness in use: said for every joint, and drawn beside the one joint's own line
  const other = (c: JointCase) => over.rows.flatMap((r) => { const o = r.cases[c.number - 1]?.[0]?.other; return o ? [{ x: r.value, y: o.ratio, share: o.share }] : []; }), seconds = m === "ratio" ? lines.map((l) => ({ c: l.c, points: other(l.c) })).filter((l) => l.points.length > 1) : [];
  const secondShare = seconds.length ? [`With ${portionSaid(seconds[0].points[0].share)} of each thickness instead: ${seconds.map((l) => `${alone ? "" : `${inCase(l.c)} `}${runs({ c: l.c, points: l.points.map((p) => ({ ...p, round: true })) })}`).join("; ")}.`] : [];
  // a load asked for that a joint does not reach, as something else fails first, and values it has no load at
  const fails = !bends || m === "expected_load" || m === "ratio" ? [] : worked.flatMap((c) => { const p = over.rows.flatMap((r) => { const a = r.cases[c.number - 1]?.[0]; return typeof a?.expected_load === "number" ? [{ x: r.value, y: a.expected_load, round: r.round, less: typeof a[m] === "number" && m !== "peak_shear" && a.expected_load < a[m]! }] : []; });
    return p.length > 1 && (m === "peak_shear" || p.some((q) => q.less)) ? [`${alone ? "The joint" : cap(caseSaid(c))} is expected to fail ${runs({ c, points: p }, force)}.`] : []; });
  const bare = bends ? worked.filter((c) => over.rows.some((r) => r.round && r.cases[c.number - 1] && typeof r.cases[c.number - 1]![0].elastic_limit_load !== "number" && typeof r.cases[c.number - 1]![0].expected_load !== "number")) : [], why = over.bending?.why.map((w) => WHY_NOT_BENT[w]).find((w) => w);
  const none = bare.length && why ? [`Where ${alone ? "a value" : `a value of ${listed(bare.map(caseSaid))}`} has no load, the bending of the overlap, which lowers it, can't be worked: ${why}.`] : [];
  return { lead, rest: [...fails, ...none, ...(m === "ratio" ? [`It is the largest shear stress over the one without the adherends' shear through their thickness, ${shareSaid(worked[0]?.joint)} of each thickness shearing with the bond.`, ...secondShare] : []), ...lines.map((l) => (alone ? `It goes ${runs(l)}.` : `${caseName(l.c)}: ${runs(l)}.`)), ...turned], table,
    figure: { key: "against", wide: true, title: `${cap(short)} against the ${over.name}`, note: is, series: lines.map((l, k) => ({ name: caseName(l.c), color: CATEGORICAL[k % CATEGORICAL.length], points: l.points.map(({ x, y }) => ({ x, y })) })).concat(alone ? seconds.map((l) => ({ name: `With ${portionSaid(l.points[0].share)} of each thickness`, color: CATEGORICAL[0], points: l.points.map(({ x, y }) => ({ x, y })), dash: "3 4" })) : []),
      bounds: over.rows.filter((r) => r.round).map((r) => ({ x: r.value, label: shown(r.value, 6) })), unit: is, across: unit ? `${unit} of ${over.name}` : over.name, log: over.wide, limit: null, alt: `The ${what}${alone ? "" : " of each joint"} against the ${over.name}` } };
}
