/** Several bonded joints worked side by side, in their conversation (ADR-0238): a stepped joint and a plain one, two strap thicknesses, a repair with
 * one ply more. What is asked of the engine, and its answer in words, graphs and a table. Every number is the engine's (ADR-0001), the ratios among
 * them too. Pure, so `tests/joint-cases.test.ts` holds it. */
import type { PlotSeries } from "@/components/workspace/card-plot";
import { cap, listed, withUnit } from "./compare-view";
import { adhesiveName, positionOf, type JointTable } from "./joint";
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
export type JointCasedAdhesive = Record<Exclude<Measure, "peak_shear">, number | null> & {
  name: string | null; /** what the curve and the largest stress are at: the load stated, the case's own elastic limit, or the load its adhesive fails at */ basis: "load" | "limit" | "failure" | null;
  load: number | null; peak_shear: number | null; peak_at: { x: number; at?: number } | null; yields_at: Place[]; elastic: boolean | null;
  /** each adherend whose strength is stated: the load it breaks at, null where the adhesive fails before it, and that of the adherend alone */
  breaks: Partial<Record<Side, { load: number | null; whole: number | null }>>; first: Side | "adhesive" | null; missing: string[]; design_strain: number | null;
  /** the largest stress over the one without the adherends' shear, and over the average */ ratio: number | null; over_average: number | null;
  boundaries: { x: number; at?: number; shear: number; load_in_force: number; load_out_force: number }[]; curve: { x: number; shear: number; load_in_force?: number; load_out_force?: number }[];
};
export type JointCase = { name: string | null; number: number; differs: string[]; refused: string | null; joint: JointTable | null; length?: number; steps?: number; adhesives: JointCasedAdhesive[] };
type Ranged = { peak_shear: number | null; elastic_limit_load: number | null; failure_load: number | null; ratio: number | null };
export type JointCasesFound = {
  units: { force: string; stress: string; length: string; modulus: string }; adherends: Record<Side, string | null>; loading?: "load" | "shear" | "both"; middle?: Side; doubler?: "load_out";
  adhesives: (string | null)[]; cases: JointCase[]; /** for each adhesive, each measure of every case over the least of theirs */ beside: Partial<Record<Measure, (number | null)[]>>[];
  against: null | { path: string; name: string; unit: string; wide: boolean; rows: { value: number; round: boolean; cases: (Ranged[] | null)[] }[] };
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
  return { ...found, cases: found.cases.map((c) => ({ ...c, adhesives: c.adhesives.map((a) => ({ ...a, curve: six(a.curve) })) })),
    against: found.against && { ...found.against, rows: found.against.rows.map((row) => (row.round ? row : six(row))) } };
}

export type CasesFigure = { key: string; title: string; note: string; series: PlotSeries[]; bounds: { x: number; label: string }[]; unit: string; across: string; log?: boolean; wide?: boolean;
  limit: { value: number; label: string } | null; alt: string };
export type CasesTable = { caption: string; head: string[]; rows: string[][] };
export type JointCasesView = { lead: string; second: string | null; rest: string[]; method: string; figures: CasesFigure[]; tables: CasesTable[]; folds: { title: string; table: CasesTable }[] };

/** A case as a label names it: its own name, "as described" for the joint itself, or its place in the list. */
export const caseName = (c: JointCase): string => (c.name ? cap(c.name.replace(/^(?:the|an?)\s+(?=\S)/i, "")) : c.differs.length ? `Joint ${c.number}` : "As described");
/** The same within a sentence: "the stepped joint", "Joint P". A name of its own, one ending in a letter or a number of its own, takes no article. */
export function caseSaid(c: JointCase): string {
  if (!c.name) return c.differs.length ? `joint ${c.number}` : "the joint as described";
  const bare = c.name.replace(/^(?:the|an?)\s+(?=\S)/i, "");
  return /^[A-Z]/.test(bare) || /(?:^|\s)(?:[A-Za-z]|\d+|[ivx]+)$/.test(bare) ? bare : /^(?:my|our|your|this|that|its)\s/i.test(bare) ? bare : `the ${bare}`;
}
const its = (c: JointCase): string => (/s$/.test(caseSaid(c)) ? `${caseSaid(c)}'` : `${caseSaid(c)}'s`);

/** What each measure is, and how it is said: of one case, and of every one where they come to the same. */
const MEASURES: Record<Measure, { what: string; one: (c: JointCase) => string; all: (many: "Both" | "All") => string }> = {
  peak_shear: { what: "largest shear stress", one: (c) => `${its(c)} largest shear stress is`, all: (many) => `${many} have the same largest shear stress,` },
  elastic_limit_load: { what: "elastic limit load", one: (c) => `${its(c)} adhesive yields at`, all: (many) => `In ${many.toLowerCase()}, the adhesive yields at` },
  failure_load: { what: "load the adhesive fails at", one: (c) => `${its(c)} adhesive fails at`, all: (many) => `In ${many.toLowerCase()}, the adhesive fails at` },
  expected_load: { what: "load it is expected to fail at", one: (c) => `${caseSaid(c)} is expected to fail at`, all: (many) => `${many} are expected to fail at` },
  design_load: { what: "load at the strain stated", one: (c) => `${its(c)} adhesive reaches the strain stated at`, all: (many) => `In ${many.toLowerCase()}, the adhesive reaches the strain stated at` } };

/** The measure an answer leads with: what is asked, where every case that is worked has it. */
function leads(found: JointCasesFound, asks: CasesAsks): Measure | null {
  const worked = found.cases.filter((c) => !c.refused), has = (m: Measure) => worked.length > 0 && worked.every((c) => c.adhesives.every((a) => typeof a[m] === "number"));
  const order: Measure[] = asks === "breaks" ? ["expected_load", "failure_load", "elastic_limit_load", "peak_shear"] : asks === "failure" ? ["failure_load", "elastic_limit_load", "peak_shear"]
    : asks === "limit" ? ["elastic_limit_load", "failure_load", "peak_shear"] : asks === "whole" ? ["expected_load", "elastic_limit_load", "peak_shear"] : ["peak_shear", "elastic_limit_load"];
  // each at its own elastic limit has the same largest stress, the adhesive's strength: the loads are then what differs
  const atOwn = worked.every((c) => c.adhesives.every((a) => a.basis !== "load"));
  return order.filter((m) => m !== "peak_shear" || !atOwn).find(has) ?? (has("peak_shear") ? "peak_shear" : null);
}

/** Several joints side by side as their card shows them. */
export function jointCasesView({ ask, found }: Pick<JointCased, "ask" | "found">): JointCasesView {
  const stress = unitText(found.units.stress), length = unitText(found.units.length), force = `${unitText(found.units.force)}${found.loading === "shear" ? " of in-plane shear" : ""}`;
  const worked = found.cases.filter((c) => !c.refused), several = found.adhesives.length > 1, two = worked.length === 2, glue = (k: number) => adhesiveName({ name: found.adhesives[k] }, k);
  const measure = leads(found, ask.asks), isLoad = (m: Measure) => m !== "peak_shear", said = (m: Measure, value: number) => `${shown(value)} ${isLoad(m) ? force : stress}`;
  const at = (c: JointCase, k: number) => c.adhesives[k];

  /** The cases beside each other in one measure: the higher first, with how many times the other it is. */
  const beside = (m: Measure, k = 0): string => {
    const ranked = worked.filter((c) => typeof at(c, k)[m] === "number").sort((a, b) => Math.abs(at(b, k)[m]!) - Math.abs(at(a, k)[m]!));
    if (ranked.length < 2) return ranked.length ? one(ranked[0], m, k) : "";
    const [high, low] = [ranked[0], ranked[ranked.length - 1]], value = (c: JointCase) => said(m, Math.abs(at(c, k)[m]!)), times = found.beside[k]?.[m]?.[high.number - 1];
    if (value(high) === value(low)) return `${MEASURES[m].all(ranked.length === 2 ? "Both" : "All")} ${value(high)}`;
    const over = typeof times === "number" ? `${shown(times)} times ` : "against ";
    return `${one(high, m, k)}, ${over}${ranked.length === 2 ? its(low) : `the lowest, ${its(low)}`} ${value(low)}`;
  };
  const one = (c: JointCase, m: Measure, k: number): string => cap(`${MEASURES[m].one(c)} ${said(m, Math.abs(at(c, k)[m]!))}`);

  const rest: string[] = [], over = found.against ? overRange(found, ask.asks) : null, transverse = worked.length > 0 && worked.every((c) => c.adhesives.every((a) => typeof a.ratio === "number"));
  const falls = (k: number) => `With the adherends' shear through their thickness, the largest stress falls to ${listed(worked.map((c) => `${shown(at(c, k).ratio!)} of what it was in ${caseSaid(c)}`))}`;
  const lead = over ? over.lead : ask.asks === "transverse" && transverse && !several ? falls(0) : !measure ? `${worked.length} joints side by side` : several ? `${cap(MEASURES[measure].what)} of each joint, with each adhesive` : beside(measure);
  if (over) rest.push(...over.rest);
  if (several && measure && !over) rest.push(...found.adhesives.map((_, k) => `${cap(glue(k))}: ${beside(measure, k)}.`));
  if (!over) {
    if (ask.asks === "transverse" && transverse && measure && !several) rest.push(`${beside(measure)}.`);
    if (ask.asks !== "transverse" && transverse && !several) rest.push(`${falls(0)}.`);
    for (const m of ["elastic_limit_load", "failure_load", "expected_load", "design_load", "peak_shear"] as const) {
      if (m === measure || several || !worked.every((c) => typeof at(c, 0)[m] === "number") || (m === "peak_shear" && worked.some((c) => at(c, 0).basis !== "load"))) continue;
      if (m === "expected_load" && worked.every((c) => at(c, 0).first === "adhesive")) continue; // the adhesive's own failure, said already
      rest.push(`${beside(m)}.`);
    }
    if (!several) rest.push(...yieldsWhere(worked, found), ...holds(worked), ...first(worked, found));
    const short = worked.filter((c) => c.adhesives.some((a) => a.missing.includes("plastic_strain")));
    if ((ask.asks === "failure" || ask.asks === "breaks") && worked.some((c) => c.adhesives.some((a) => a.failure_load === null))) rest.push(short.length || worked.every((c) => c.adhesives.every((a) => a.elastic_limit_load !== null))
      ? "Past that load the adhesive yields. State its plastic shear strain, and the load it fails at is worked out too." : "State the adhesive's shear strength and its plastic shear strain, and the load it fails at is worked out too.");
  }
  for (const c of found.cases) if (c.refused) rest.push(`${cap(caseSaid(c))} can't be worked: ${c.refused.replace(/\.$/, "")}.`);
  const tables = [...(over ? [over.table] : []), summary(found, worked, { stress, force, length, two, several, glue })];
  return { lead, second: rest[0] ?? null, rest: rest.slice(1), method: "Hand calculation · shear lag · each joint worked on its own · peel not included",
    figures: over ? [over.figure] : profiles(found, worked, ask.asks, { stress, force, length }), tables: over ? [tables[0]] : tables,
    folds: [...(over ? [{ title: "Each joint as stated", table: tables[1] }] : []), { title: "Every value at the steps' ends", table: ends(found, worked, { stress, force, length, several, glue }) }] };
}

/** An adherend within a sentence, by its name or by what the load does there. */
const partSaid = (found: JointCasesFound, side: Side): string => { const name = found.adherends[side]?.trim(); return name ? (/^(?:the|each)\s/i.test(name) ? name : `the ${name}`) : side === "load_in" ? "the part the load comes in through" : "the part the load leaves through"; };

/** Where along its bond a case yields first: "both ends of its bond", "the end where the strap ends". */
function placeSaid(c: JointCase, found: JointCasesFound): string {
  const size = c.length ?? 0, places = c.adhesives[0].yields_at, start = places.some((p) => p.x <= 1e-9 * size), end = places.some((p) => p.x >= size * (1 - 1e-9));
  const inside = places.filter((p) => p.x > 1e-9 * size && p.x < size * (1 - 1e-9)).map((p) => `the ${p.fraction < 0.5 ? "start" : "end"} of its step ${p.step}`);
  const tip = (side: Side) => (found.doubler ? "" : found.adherends[side]?.trim() ? `, where ${partSaid(found, side)} ends` : `, where the load ${side === "load_out" ? "comes in" : "leaves"}`);
  const own = start && end ? ["both ends of its bond"] : start ? [`the start of its bond${tip("load_out")}`] : end ? [`the far end of its bond${tip("load_in")}`] : [];
  return listed([...own, ...inside.slice(0, 4)]);
}
function yieldsWhere(worked: JointCase[], found: JointCasesFound): string[] {
  const known = worked.filter((c) => c.adhesives[0].yields_at.length);
  if (!known.length) return [];
  const said = known.map((c) => placeSaid(c, found));
  return known.length > 1 && said.every((s) => s === said[0]) ? [`${known.length === 2 ? "Both yield" : "All yield"} first at ${said[0]}.`] : known.map((c, k) => `${cap(caseSaid(c))} yields first at ${said[k]}.`);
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
  const checked = worked.filter((c) => Object.keys(c.adhesives[0].breaks).length);
  if (!checked.length) return [];
  const goes = checked.map((c) => { const a = c.adhesives[0]; return a.first === "adhesive" ? "its adhesive fails before either part breaks" : a.first ? `${partSaid(found, a.first)} breaks before the adhesive fails` : a.missing.includes("plastic_strain") || a.missing.includes("shear_strength") ? "its adhesive reaches its shear strength before a part breaks" : null; });
  if (goes.every((g) => g !== null && g === goes[0])) return [`In ${checked.length === 2 ? "both" : "each"}, ${goes[0]!.replace(/^its adhesive/, "the adhesive")}.`];
  return checked.flatMap((c, k) => (goes[k] ? [`In ${caseSaid(c)}, ${goes[k]}.`] : []));
}

type Words = { stress: string; force: string; length: string };
/** The cases as a table: up to three stand side by side, a row for each measure; more go down it, a row each. */
function summary(found: JointCasesFound, worked: JointCase[], { stress, force, length, two, several, glue }: Words & { two: boolean; several: boolean; glue: (k: number) => string }): CasesTable {
  type Row = { head: string; of: (c: JointCase, k: number) => string | null };
  const value = (v: number | null | undefined): string | null => (typeof v === "number" ? shown(Math.abs(v)) : null), side = (which: Side) => cap(partSaid(found, which));
  const loaded = worked.some((c) => c.adhesives.some((a) => a.basis === "load")), lengths = new Set(worked.map((c) => `${c.length}/${c.steps}`)).size > 1;
  const times = (m: Measure): Row => ({ head: two ? "Ratio" : "Over the lowest", of: (c, k) => { const row = found.beside[k]?.[m]; return row && row[c.number - 1] !== null && row[c.number - 1] !== undefined && new Set(worked.map((w) => shown(row[w.number - 1] ?? 0))).size > 1 ? shown(row[c.number - 1]!) : null; } });
  const kind = (m: Measure, head: string): Row[] => [{ head, of: (c, k) => value(c.adhesives[k][m]) }, times(m)];
  const rows: Row[] = [
    { head: "What differs", of: (c) => c.differs.join("; ") || (c.name || worked.some((w) => w.differs.length) ? "as described" : null) },
    ...(lengths ? [{ head: `Bond, ${length}`, of: (c: JointCase) => `${shown(c.length ?? 0, 6)}${(c.steps ?? 1) > 1 ? ` in ${c.steps} steps` : ""}` }] : []),
    ...(loaded ? [...kind("peak_shear", `Largest shear, ${stress}`), { head: `Where, ${length}`, of: (c: JointCase, k: number) => value(c.adhesives[k].peak_at ? positionOf(c.adhesives[k].peak_at!) : null) }] : []),
    { head: "Stress over that without the adherends' shear", of: (c, k) => value(c.adhesives[k].ratio) },
    ...kind("elastic_limit_load", `Yields at, ${force}`), ...kind("failure_load", `Adhesive fails at, ${force}`), ...kind("design_load", `At the strain stated, ${force}`),
    ...(["load_in", "load_out"] as const).map((which): Row => ({ head: `${side(which)} breaks at, ${force}`, of: (c, k) => { const row = c.adhesives[k].breaks[which]; return row ? value(row.load ?? row.whole) : null; } })),
    { head: `Expected to fail at, ${force}`, of: (c, k) => value(c.adhesives[k].expected_load) },
  ];
  const lines = found.adhesives.flatMap((_, k) => rows.map((r) => ({ head: several ? `${r.head}, ${glue(k)}` : r.head, cells: worked.map((c) => r.of(c, k)) })).filter((r, n) => r.cells.some((cell) => cell !== null) && !(k && (n === 0 || r.head.startsWith("Bond,")))));
  const caption = "The joints side by side.", cell = (text: string | null) => text ?? "–";
  if (worked.length <= 3) return { caption, head: ["", ...worked.map(caseName)], rows: lines.map((r) => [r.head, ...r.cells.map(cell)]) };
  return { caption, head: ["Joint", ...lines.map((r) => r.head)], rows: worked.map((c, n) => [caseName(c), ...lines.map((r) => cell(r.cells[n]))]) };
}

/** Every case at each end of its steps: the shear there and the load in each part. */
function ends(found: JointCasesFound, worked: JointCase[], { stress, force, length, several, glue }: Words & { several: boolean; glue: (k: number) => string }): CasesTable {
  return { caption: "Each joint at the ends of its steps, under the load its row gives.", head: ["Joint", `Load, ${force}`, `Along the bond, ${length}`, `Shear, ${stress}`, `In ${partSaid(found, "load_in")}, ${force}`, `In ${partSaid(found, "load_out")}, ${force}`],
    rows: worked.flatMap((c) => c.adhesives.flatMap((a, k) => a.boundaries.map((b, n) => [n ? "" : `${caseName(c)}${several ? `, ${glue(k)}` : ""}`, n || a.load === null ? "" : shown(Math.abs(a.load)), shown(positionOf(b)), shown(Math.abs(b.shear)), shown(b.load_in_force), shown(b.load_out_force)]))) };
}

/** The shear stress and the load handed over along every joint's bond, one line for each on one graph. */
function profiles(found: JointCasesFound, worked: JointCase[], asks: CasesAsks, { stress, force, length }: Words): CasesFigure[] {
  const drawn = worked.filter((c) => c.adhesives[0].curve.length);
  if (!drawn.length) return [];
  const same = drawn.every((c) => c.adhesives[0].basis === "load"), load = same ? drawn[0].adhesives[0].load : null, own = drawn.every((c) => c.adhesives[0].basis === "limit");
  const under = load !== null && drawn.every((c) => c.adhesives[0].load === load) ? `at ${shown(Math.abs(load))} ${force}` : own ? "each at its elastic limit" : "each at its own load";
  const down = drawn.every((c) => c.adhesives[0].curve.every((p) => p.shear <= 0)), ticks = [...new Map(drawn.flatMap((c) => c.adhesives[0].boundaries.map((b) => [shown(b.x, 6), b.x] as const))).values()].sort((a, b) => a - b);
  const bounds = ticks.map((x) => ({ x, label: shown(x, 3) })), across = `${length} along the bond${found.adherends.load_out?.trim() && !found.doubler ? "" : ", from where the load comes in"}`;
  const line = (c: JointCase, k: number, y: (p: JointCasedAdhesive["curve"][number]) => number): PlotSeries => ({ name: caseName(c), color: CATEGORICAL[k % CATEGORICAL.length], points: c.adhesives[0].curve.map((p) => ({ x: p.x, y: y(p) })) });
  const strengths = new Set(drawn.map((c) => c.joint?.adhesives[0]?.shear_strength)), [strength] = strengths, adhesive = found.adhesives.length > 1 ? `, ${adhesiveName({ name: found.adhesives[0] }, 0)}` : "";
  const shear: CasesFigure = { key: "shear", title: `Shear in each bond${adhesive}`, note: `${stress}, ${under}`, series: drawn.map((c, k) => line(c, k, (p) => (down ? -p.shear : p.shear))), bounds, unit: stress, across,
    limit: strengths.size === 1 && typeof strength === "number" ? { value: strength, label: `adhesive yields, ${shown(strength, 6)} ${stress}` } : null, alt: `The adhesive's shear stress along each joint's bond in ${stress}, ${under}` };
  const known = drawn.every((c) => c.adhesives[0].curve.every((p) => typeof p.load_out_force === "number")), out = partSaid(found, "load_out");
  const loads: CasesFigure = { key: "forces", title: `Load in ${out}`, note: `${force}, ${under}`, series: drawn.map((c, k) => line(c, k, (p) => p.load_out_force!)), bounds, unit: force, across, limit: null, alt: `The load in ${out} along each joint's bond in ${force}, ${under}` };
  return !known ? [shear] : asks === "forces" ? [loads, shear] : [shear, loads];
}

/** Every case over the range of one more input: how what is asked runs, a line for each on one graph, and the table of the round values. */
function overRange(found: JointCasesFound, asks: CasesAsks): { lead: string; rest: string[]; figure: CasesFigure; table: CasesTable } {
  const over = found.against!, stress = unitText(found.units.stress), force = unitText(found.units.force), unit = unitText(over.unit), worked = found.cases.filter((c) => !c.refused);
  const has = (m: keyof Ranged) => over.rows.some((r) => worked.every((c) => typeof r.cases[c.number - 1]?.[0]?.[m] === "number"));
  const order: (keyof Ranged)[] = asks === "transverse" ? ["ratio", "peak_shear", "elastic_limit_load"] : asks === "failure" || asks === "breaks" ? ["failure_load", "elastic_limit_load", "peak_shear"] : asks === "limit" ? ["elastic_limit_load", "failure_load", "peak_shear"]
    : asks === "whole" ? ["ratio", "elastic_limit_load", "peak_shear"] : ["peak_shear", "ratio", "elastic_limit_load"];
  const m = order.find(has) ?? "elastic_limit_load", is = m === "peak_shear" ? stress : m === "ratio" ? "" : force;
  const what = m === "ratio" ? "largest shear stress over the one without the adherends' shear" : MEASURES[m].what, short = m === "ratio" ? "ratio of the largest stresses" : what;
  const points = (c: JointCase) => over.rows.flatMap((r) => { const y = r.cases[c.number - 1]?.[0]?.[m]; return typeof y === "number" ? [{ x: r.value, y, round: r.round }] : []; });
  const lines = worked.map((c) => ({ c, points: points(c) })).filter((l) => l.points.length > 1);
  const way = (p: { y: number }[]) => { const steps = p.slice(1).map((q, k) => Math.sign(Number((q.y - p[k].y).toPrecision(3)))).filter((s) => s !== 0); return !steps.length ? "stays" : steps.every((s) => s > 0) ? "rises" : steps.every((s) => s < 0) ? "falls" : "turns"; };
  const ways = lines.map((l) => way(l.points)), runs = (l: typeof lines[number]) => { const [a, b] = [l.points[0], l.points[l.points.length - 1]]; return `from ${withUnit(shown(a.y), is)} at ${withUnit(shown(a.x, 6), unit)} to ${withUnit(shown(b.y), is)} at ${withUnit(shown(b.x, 6), unit)}`; };
  const all = ways.length > 0 && ways.every((w) => w === ways[0]) && (ways[0] === "rises" || ways[0] === "falls");
  const lead = all ? `The ${short} ${ways[0]} with the ${over.name} in ${lines.length === 2 ? "both" : "each"}` : `The ${short} over the ${over.name}`;
  const table: CasesTable = { caption: `The ${what} of each joint over the ${over.name}.`, head: [`${cap(over.name)}${unit ? `, ${unit}` : ""}`, ...worked.map((c) => `${caseName(c)}${is ? `, ${is}` : ""}`)],
    rows: over.rows.filter((r) => r.round).map((r) => [shown(r.value, 6), ...worked.map((c) => { const y = r.cases[c.number - 1]?.[0]?.[m]; return typeof y === "number" ? shown(y) : "–"; })]) };
  const turned = lines.filter((_, k) => ways[k] === "turns").map((l) => { const best = l.points.reduce((a, b) => (m === "peak_shear" || m === "ratio" ? b.y < a.y : b.y > a.y) ? b : a); return `${cap(its(l.c))} is ${m === "peak_shear" || m === "ratio" ? "lowest" : "highest"} at ${withUnit(shown(best.x, 6), unit)}.`; });
  return { lead, rest: [...(m === "ratio" ? ["It is the largest shear stress over the one without the adherends' shear through their thickness."] : []), ...lines.map((l) => `${cap(caseSaid(l.c))}: ${runs(l)}.`), ...turned], table,
    figure: { key: "against", wide: true, title: `${cap(short)} against the ${over.name}`, note: is, series: lines.map((l, k) => ({ name: caseName(l.c), color: CATEGORICAL[k % CATEGORICAL.length], points: l.points.map(({ x, y }) => ({ x, y })) })),
      bounds: over.rows.filter((r) => r.round).map((r) => ({ x: r.value, label: shown(r.value, 6) })), unit: is, across: unit ? `${unit} of ${over.name}` : over.name, log: over.wide, limit: null, alt: `The ${what} of each joint against the ${over.name}` } };
}
