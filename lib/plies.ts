/** A laminate worked by hand from the values an engineer states (ADR-0247), in words, rows and bars, from the engine's report. Every number is stated by the
 * engineer or answered by the engine (ADR-0001); this file words, orders and picks, and computes nothing else. Pure, so `tests/plies.test.ts` holds it. */
import { cap, listed, withUnit, type CompareView } from "./compare-view";
import { shown, unitText } from "./repair";

export type PliesTable = { units?: string } & Record<string, unknown>;
type Three = [number | null, number | null, number | null];
export type PlyFace = { z: number | null; strain_12: Three; strain_xy: Three; stress_12: Three; stress_xy: Three };
export type PliesOther = { criterion: string; ratio: number | null; angle: number | null; mode: string | null; stress: Three; force: number | null };
export type PliesStrength = { criterion: string; f12_star: number | null; f12_taken: boolean;
  /** the load at the first failure over the one stated; null where none is stated */ ratio: number | null;
  ply: number; angle: number; mode: string; also: number[]; stress_12: Three; load: number[]; stress: Three; gross_stress: Three; strain: Three; force: number | null; temperature_change: number | null; section: "net" | "gross";
  by_angle: { angle: number; ratio: number; mode: string; stress: number | null; force: number | null }[]; unstated: string[];
  holds: boolean | null; factor: number | null; margin: number | null; index: number | null; others: PliesOther[] };
export type PliesLast = { ratio: number | null; stress: Three; load: number[]; force: number | null; after_first: boolean; steps: { ratio: number | null; angles: number[]; mode: string; stress: Three }[]; unstated: string[] };
export type PliesReport = {
  constants: Record<string, number | null> & { expansion?: (number | null)[] | null };
  matrices: Record<"A" | "B" | "D" | "a" | "b" | "d", (number | null)[][]>;
  thickness: number | null; ply_thickness: number | null; load: (number | null)[] | null; section: { gross: number | null; net: number | null } | null; stress: Three | null; force: number | null;
  strain: { eps: Three; kappa: Three; stretch: number | null; contraction: number | null } | null;
  plies: { n: number; angle: number; faces: PlyFace[] }[] | null; hole: { wide: number | null; strip: number | null } | null;
  strength: PliesStrength | null; last: PliesLast | null; units: Record<string, string>; angles: number[]; symmetric: boolean; balanced: boolean;
  way: "force" | "resultant" | "stress" | "strain" | null; given: "net" | "gross" | null; direction: string | null; width: number | null; hole_size: number | null; length: number | null; temperature_change: number | null;
  unstated: string[]; even: boolean; assumptions: string[]; not_checked: string[];
  /** what is unlikely of the ply's own values, as the API judged them (ADR-0210) */ warnings?: string[];
};
export type PliesComparedRow = { value: number | string; refused?: string; Ex?: number | null; strain?: number | null; stretch?: number | null; peaks?: Three | null; force?: number | null;
  strength?: Pick<PliesStrength, "stress" | "gross_stress" | "force" | "load" | "ratio" | "angle" | "mode" | "criterion" | "holds" | "unstated"> | null; last?: { stress: Three; force: number | null } | null; units?: Record<string, string>; not_checked?: string[] };
export type PliesCompared = { path: string; unit?: string | null; asks?: string; rows?: PliesComparedRow[]; refused?: string };
export type PliesAsks = "strength" | "last" | "stress" | "strain" | "stiffness" | "matrices" | "section" | "hole" | "outside" | "whole";
const ASKS: readonly string[] = ["strength", "last", "stress", "strain", "stiffness", "matrices", "section", "hole", "outside", "whole"];
export const asksOf = (value: unknown): PliesAsks => (ASKS.includes(String(value)) ? value as PliesAsks : "whole");
/** What one question asks for: a result, and the plies it names by their angle. */
export type PliesAsked = { asks: PliesAsks; angles: number[] };
export const askedOf = (change: unknown): PliesAsked => {
  const c = (change && typeof change === "object" ? change : {}) as { asks?: unknown; angles?: unknown };
  return { asks: asksOf(c.asks), angles: Array.isArray(c.angles) ? c.angles.filter((a): a is number => typeof a === "number") : [] };
};

/** What an answer was worked with, kept with it in the conversation; the report is null where only a comparison was asked. */
export type PliesWorked = { table: PliesTable; report: PliesReport | null; engine_version: string };
export type PliesSaid = { lead: string; second: string | null; rest: string[] };

export const pliesEmpty = (table: PliesTable): boolean => Object.keys(table).length === 0;
export const samePlies = (a: PliesTable, b: PliesTable): boolean => JSON.stringify(a) === JSON.stringify(b);
/** The laminate a conversation holds, or an empty one. */
export function keptPlies(values: unknown): PliesTable {
  const held = values && typeof values === "object" ? (values as { laminate?: unknown }).laminate : null;
  return held && typeof held === "object" && !Array.isArray(held) ? held as PliesTable : {};
}

const row = (table: PliesTable, name: string) => (table[name] && typeof table[name] === "object" ? table[name] : {}) as Record<string, unknown>;
const unit = (report: PliesReport, key: string): string => unitText(report.units[key] ?? "").replace("degC", "°C").replace("degF", "°F");
const degrees = (angle: number): string => `${shown(angle, 4)}°`.replace(/^-/, "−");
const micro = (strain: number): string => `${shown(strain * 1e6)} microstrain`;
const isNumber = (v: number | null | undefined): v is number => typeof v === "number";
const tiny = (v: number | null | undefined, beside: number): boolean => !isNumber(v) || Math.abs(v) <= 1e-6 * Math.abs(beside);
const CRITERION: Record<string, string> = { max_stress: "maximum stress", max_strain: "maximum strain", tsai_hill: "Tsai-Hill", tsai_wu: "Tsai-Wu" };
const byCriterion = (s: { criterion: string }): string => `By ${CRITERION[s.criterion] ?? s.criterion}`;

/** Angles as an engineer writes them: +30 and −30 together are ±30°. */
export function angleWords(angles: readonly number[]): string {
  const left = [...new Set(angles)], out: string[] = [];
  for (const a of left) {
    if (a !== 0 && Math.abs(a) !== 90 && left.includes(-a)) { if (!out.includes(`±${degrees(Math.abs(a))}`)) out.push(`±${degrees(Math.abs(a))}`); }
    else out.push(a > 0 && a !== 90 && left.some((b) => b < 0) ? `+${degrees(a)}` : degrees(a));
  }
  return listed(out);
}
/** "the 90° plies crack between their fibres" */
function failWords(angles: readonly number[], mode: string, single = false): string {
  const how: Record<string, [string, string]> = { "transverse tension": ["crack between their fibres", "cracks between its fibres"], "longitudinal tension": ["break along their fibres", "breaks along its fibres"], "longitudinal compression": ["fail in compression along their fibres", "fails in compression along its fibres"],
    "transverse compression": ["crush across their fibres", "crushes across its fibres"], "in-plane shear": ["fail in shear along their fibres", "fails in shear along its fibres"] };
  const [many, one] = how[mode] ?? [`fail in ${mode}`, `fails in ${mode}`];
  return single ? `the ply ${one}` : `the ${angleWords(angles)} plies ${many}`;
}
/** The way it fails, as a handbook names it, said where the sentence asks in what manner. */
const manner = (mode: string): string => ({ "transverse tension": "tension across the fibres", "transverse compression": "compression across the fibres", "longitudinal tension": "tension along the fibres", "longitudinal compression": "compression along the fibres", "in-plane shear": "in-plane shear" }[mode] ?? mode);

const AXES = ["along the load", "across the load", "in shear"], RESULTANT = ["Nx", "Ny", "Nxy", "Mx", "My", "Mxy"];
const parts = (values: readonly (number | null)[]): number[] => { const most = Math.max(...values.map((v) => Math.abs(v ?? 0))); return values.map((v, k) => (tiny(v, most) ? -1 : k)).filter((k) => k >= 0); };
const ways = (load: readonly (number | null)[]): number => new Set([...parts(load.slice(0, 3)), ...parts(load.slice(3)).map((k) => k + 3)]).size;
/** Pulled, pushed or sheared, where the load is of one kind. */
function direction(load: readonly (number | null)[]): string | null {
  if (ways(load) !== 1 || parts(load.slice(3)).length) return null;
  const [k] = parts(load.slice(0, 3));
  return k === 2 ? "in shear" : `in ${load[k]! < 0 ? "compression" : "tension"}${k === 1 ? " along y" : ""}`;
}
/** A load as the statement counts it: a total force where the width gives one, else per unit width or as a stress. */
function loadWords(report: PliesReport, at: { force: number | null; load: readonly (number | null)[]; stress: Three }): string {
  if (isNumber(at.force)) return `${shown(Math.abs(at.force))} ${unit(report, "force")}`;
  const load = at.load ?? [], whole = load.length === 6 && load.every(isNumber), bends = whole && parts(load.slice(3)).length > 0 && Math.max(...load.slice(3).map((v) => Math.abs(v!))) > 0;
  if (whole && (report.way === "resultant" || bends)) {
    const named = [...parts(load.slice(0, 3)).filter((k) => load[k] !== 0), ...parts(load.slice(3)).map((k) => k + 3).filter((k) => load[k] !== 0)];
    return named.length === 1 && named[0] < 3 ? `${shown(Math.abs(load[named[0]]!))} ${unit(report, "N")}` : listed(named.map((k) => `${RESULTANT[k]} ${shown(load[k]!)} ${unit(report, k < 3 ? "N" : "M")}`));
  }
  const held = at.stress, on = parts(held);
  return on.length === 1 ? `${shown(Math.abs(held[on[0]]!))} ${unit(report, "stress")}` : listed(on.map((k) => `${["σx", "σy", "τxy"][k]} ${shown(held[k]!)} ${unit(report, "stress")}`));
}
const net = (report: PliesReport): boolean => !!report.hole_size && !!report.width;
/** The average stress at a load, with the section it is over where there is a hole. */
function stressAt(report: PliesReport, stress: Three, gross: Three): string | null {
  const on = parts(stress);
  if (on.length !== 1 || !isNumber(stress[on[0]])) return null;
  const k = on[0], u = unit(report, "stress");
  return net(report) && isNumber(gross[k]) ? `${shown(Math.abs(stress[k]!))} ${u} over the width left beside the hole, ${shown(Math.abs(gross[k]!))} ${u} over the whole width` : `${shown(Math.abs(stress[k]!))} ${u}`;
}

const NOT_WORDS: [RegExp, string][] = [[/^failure /, ""], [/^the peak of stress/, "the peak of stress at the hole's edge"], [/^plies that part/, "plies coming apart, at an edge above all"], [/^the stress left by the cure$/, "the stress left by the cure"], [/^moisture/, "moisture, fatigue and impact"]];
/** What was not checked, said beside every load and not folded under it. */
export function cautions(report: Pick<PliesReport, "not_checked">): string[] {
  const left = report.not_checked.filter((line) => line !== "buckling").map((line) => NOT_WORDS.find(([is]) => is.test(line))?.[1] || line);
  return [...(report.not_checked.includes("buckling") ? ["Buckling is not checked, and a thin laminate that is pushed can buckle first."] : []), `Not checked: ${left.join("; ")}.`];
}
const FIRST = "This is where the first ply fails by hand calculation, not a proven strength of the laminate.";
const NOT_COUNTED = "No factor of safety is counted in this load.";
const SOONER = "The load at which it breaks beside a hole or in grips can be lower.";

/** Whether an answer leaves out a factor of safety: its own message names one the plan did not state, or the answer before did and nothing since has stated one. */
export const factorLeft = (unread: readonly { reason: string }[], table: PliesTable, anew: boolean, before: boolean): boolean =>
  unread.some((p) => p.reason === "no_factor") || before && !anew && !(table.check as { factor?: number } | undefined)?.factor;

function strengthSaid(report: PliesReport, uncounted = false): PliesSaid {
  const s = report.strength;
  if (!s) return { lead: "That needs the ply's strengths", second: "State them along and across the fibres in tension and in compression, and in shear.", rest: cautions(report) };
  const single = report.angles.length === 1, fails = failWords([s.angle, ...s.also], s.mode, single), criterion = CRITERION[s.criterion] ?? s.criterion;
  const f12 = s.criterion === "tsai_wu" ? s.f12_taken ? [`Tsai-Wu's interaction term was not stated, so F12* = ${shown(s.f12_star ?? 0)} is taken.`] : [`With F12* = ${shown(s.f12_star ?? 0)}.`] : [];
  if (s.temperature_change !== null) {
    const change = Math.abs(s.temperature_change), way = s.temperature_change < 0 ? "Cooling" : "Heating";
    return { lead: `${way} by ${shown(change)} ${unit(report, "delta_T")} is where ${fails}`, second: `Yours changes by ${shown(Math.abs(report.temperature_change ?? 0))} ${unit(report, "delta_T")}, so ${s.holds ? "every ply holds" : "it cracks before it is there"}: the strength ratio is ${shown(s.ratio!)} by ${criterion}.`, rest: [...f12, FIRST, ...cautions(report)] };
  }
  const load = report.way === "strain" ? null : loadWords(report, s), way = direction(s.load), own = report.load && report.way !== "strain" ? loadWords(report, { force: report.force, load: report.load, stress: report.section && parts(report.stress ?? [null, null, null]).length === 1 && parts(report.stress!)[0] === 0 ? [report.section.gross, 0, 0] : report.stress! }) : null;
  const several = ways(s.load) > 1, average = stressAt(report, s.stress, s.gross_stress);
  const strained = `${micro(s.strain[0] ?? 0)}`;
  const lead = load === null ? `The first ply fails at a strain of ${strained}: ${fails}` : several && s.ratio !== null ? `The first ply fails at ${shown(s.ratio)} times your load: ${fails}` : `The first ply fails at ${load}${way ? ` ${way}` : ""}: ${fails}`;
  const factor = s.factor === null ? "" : ` with the factor of ${shown(s.factor)} asked for`, open = !uncounted ? "" : s.factor === null ? ", with no factor of safety counted" : ", but your message names another factor too";
  const second = s.ratio === null ? `It fails in ${manner(s.mode)}, by ${criterion}.`
    : `${own ? `Your ${several ? "load" : own}` : "Your strain"} ${s.holds ? `is below that${factor}` : s.ratio >= 1 ? `is below that, but not${factor}` : "is more than that, so a ply fails"}${s.ratio >= 1 ? open : ""}: the strength ratio is ${shown(s.ratio)} by ${criterion}.`;
  const [s1, s2, t12] = s.stress_12, u = unit(report, "stress");
  return {
    lead, second,
    rest: [...(several && s.ratio !== null && load ? [`That load is ${load}.`] : []),
      ...(average && !several ? [`The average stress in the laminate there is ${average}.`] : []),
      ...(s.ratio === null ? [] : [`The way it fails is ${manner(s.mode)}.`]),
      ...(isNumber(s.margin) && s.ratio !== null ? [`The margin of safety is ${shown(s.margin).replace(/^-/, "−")}${factor}${open}.`] : uncounted ? [s.factor === null ? NOT_COUNTED : "Your message names another factor too."] : []),
      ...([s1, s2, t12].every(isNumber) ? [`In that ply as it fails: σ1 ${shown(s1!)}, σ2 ${shown(s2!)} and τ12 ${shown(t12!)} ${u}.`] : []), ...f12,
      ...(s.others.length ? [`Other criteria give ${s.ratio !== null ? "ratios of " : ""}${listed(s.others.map((o) => `${isNumber(o.ratio) && s.ratio !== null ? shown(o.ratio) : loadWords(report, { force: o.force, load: [], stress: o.stress })} by ${CRITERION[o.criterion]}`))}.`] : []),
      report.last?.after_first ? `${FIRST} It may carry more after that: ask what it carries once its first ply has failed.` : FIRST, ...(net(report) ? [SOONER] : []), ...cautions(report)],
  };
}

function lastSaid(report: PliesReport, uncounted = false): PliesSaid {
  const l = report.last;
  if (!l) return { lead: "That needs the ply's strengths", second: "State them along and across the fibres in tension and in compression, and in shear.", rest: cautions(report) };
  const load = loadWords(report, l), way = direction(l.load), average = net(report) ? null : stressAt(report, l.stress, l.stress), single = report.angles.length === 1;
  const steps = l.steps.map((step) => `${listed(parts(step.stress).map((k) => `${shown(Math.abs(step.stress[k]!))} ${unit(report, "stress")}`))}: ${failWords(step.angles, step.mode, single)}.`);
  return {
    lead: l.after_first ? `By estimate it carries ${load}${way ? ` ${way}` : ""} after its first ply has failed` : `It carries no more once its first ply fails, at ${load}${way ? ` ${way}` : ""}`,
    second: average && isNumber(l.force) ? `That is an average stress of ${average}.` : l.ratio === null ? null : `That is ${shown(l.ratio)} times your load.`,
    rest: [...(uncounted ? [NOT_COUNTED] : []), ...steps.slice(0, 6).map((line, k) => (k ? line : `${net(report) ? "Over the width left beside the hole, at " : "At "}${line}`)).map((line, k) => (k ? `At ${line}` : line)), "It is an estimate by maximum stress: a ply that cracks keeps its stiffness along the fibres only, where a real one still carries some load between its cracks.", ...(net(report) ? [SOONER] : []), ...cautions(report)],
  };
}

const three = (v: Three, u: string): string => `σ1 ${shown(v[0]!)}, σ2 ${shown(v[1]!)} and τ12 ${shown(v[2]!)} ${u}`;
type Plied = { angle: number; faces: PlyFace[] };
/** One of each angle's plies, where every ply of an angle is stressed alike; each ply by itself where they are not. */
function distinct(report: PliesReport): Plied[] {
  const seen = new Map<number, Plied>();
  for (const ply of report.plies ?? []) if (!seen.has(ply.angle)) seen.set(ply.angle, ply);
  return [...seen.values()].sort((a, b) => Math.abs(a.angle) - Math.abs(b.angle) || b.angle - a.angle);
}
function stressSaid(report: PliesReport, angles: readonly number[]): PliesSaid {
  if (!report.plies) return { lead: "The plies' stress depends on the load", second: "State the load, a stress or a strain.", rest: [] };
  const u = unit(report, "stress"), all = distinct(report), named = angles.length ? all.filter((p) => angles.includes(p.angle)) : all, own = named.length ? named : all;
  const where = [...(report.given === "net" ? ["This takes the load over the width left beside the hole, as you state it, without the peak at its edge."] : net(report) ? ["This is away from the hole. Beside it the stress is higher."] : []),
    ...(report.temperature_change !== null ? [`With the stress left by a temperature change of ${shown(report.temperature_change)} ${unit(report, "delta_T")}.`] : [])];
  const single = report.angles.length === 1;
  if (!report.even) {
    const faces = report.plies.filter((p) => !angles.length || angles.includes(p.angle)).flatMap((p) => p.faces.map((f, k) => ({ p, f, k }))).filter((x) => isNumber(x.f.stress_12[0]));
    const most = faces.reduce((b, x) => (Math.abs(x.f.stress_12[0]!) > Math.abs(b.f.stress_12[0]!) ? x : b), faces[0]);
    return { lead: `The largest stress along the fibres is ${shown(most.f.stress_12[0]!)} ${u}, in the ${degrees(most.p.angle)} ply number ${most.p.n}`, second: `At its ${most.k ? "top" : "bottom"} face: ${three(most.f.stress_12, u)}.`, rest: ["The stress changes through the thickness; the table gives both faces of every ply.", ...where] };
  }
  const [first, ...more] = own, line = (p: Plied) => `${cap(single ? "the ply" : `the ${angles.length === 1 && p.angle > 0 && report.angles.includes(-p.angle) ? "+" : ""}${degrees(p.angle)} plies`)}`;
  return own.length === 1 ? { lead: `${line(first)} ${single ? "carries" : "carry"} ${three(first.faces[0].stress_12, u)}`, second: "σ1 is along the fibres, σ2 across them and τ12 in shear.", rest: where }
    : { lead: `${line(first)} carry ${three(first.faces[0].stress_12, u)}`, second: "σ1 is along the fibres, σ2 across them and τ12 in shear.", rest: [...more.map((p) => `${line(p)}: ${three(p.faces[0].stress_12, u)}.`), ...where] };
}

function strainSaid(report: PliesReport): PliesSaid {
  const s = report.strain;
  if (!s || !isNumber(s.eps[0])) return { lead: "The strain depends on the load", second: "State the load, or a stress over the laminate.", rest: [] };
  const [x, y, xy] = s.eps, most = Math.max(...s.eps.map((v) => Math.abs(v ?? 0))), length = unit(report, "length"), far = net(report) ? " away from the hole" : "";
  const lead = tiny(x, most) ? (isNumber(xy) && !tiny(xy, most) ? `The laminate shears by ${micro(xy)}` : `The laminate strains ${micro(y ?? 0)} across the load`) : `The laminate strains ${micro(x)} along the load${far}`;
  return {
    lead: lead.replace(" -", " −"), second: `That is ${shown((tiny(x, most) ? xy || y || 0 : x) * 100)} %.`,
    rest: [...(isNumber(y) && !tiny(x, most) ? [`Across the load it is ${micro(y)}.`] : []), ...(isNumber(xy) && !tiny(xy, most) && !tiny(x, most) ? [`In shear it is ${micro(xy)}, because the layup couples a pull with shear.`] : []),
      ...(isNumber(s.stretch) ? [`Over its ${shown(report.length!)} ${length} it stretches by ${shown(s.stretch)} ${length}.`] : []),
      ...(s.kappa.some((k) => isNumber(k) && k !== 0) ? [`It also bends and twists: curvatures ${s.kappa.map((k) => shown(k ?? 0)).join(", ")} ${unit(report, "kappa")}.`] : []),
      ...(net(report) ? ["This is what a gauge far from the hole reads: it takes the load over the whole width."] : []).filter(() => report.given !== "net"),
      ...(report.temperature_change !== null ? ["The part from the temperature change is in it."] : [])],
  };
}

function stiffnessSaid(report: PliesReport): PliesSaid {
  const c = report.constants, m = unit(report, "modulus"), some = (key: string, words: string, u = m) => (isNumber(c[key]) ? [`${words} ${withUnit(shown(c[key]!), u)}`] : []);
  if (!isNumber(c.Ex)) return { lead: "Its modulus needs more of the ply's values", second: null, rest: [] };
  const others = [...some("Ey", "Ey"), ...some("Gxy", "Gxy"), ...some("nu_xy", "νxy", "")], coupled = !tiny(c.eta_xs, 1) || !tiny(c.eta_ys, 1), e = report.constants.expansion;
  return {
    lead: `The laminate's modulus along the load, Ex, is ${shown(c.Ex)} ${m}`, second: others.length ? `${listed(others)}.` : null,
    rest: [...(coupled ? ["It is not balanced, so a pull also shears it."] : []), ...(report.symmetric ? [] : ["The layup is not symmetric: these are for a laminate free to bend and twist as it is pulled."]),
      ...(report.symmetric && report.angles.length > 1 && new Set(report.angles).size > 1 ? [listed([...some("bending_Ex", "In bending its modulus is"), ...some("bending_Ey", "across the load")])].filter(Boolean).map((line) => `${line}.`) : []),
      ...(Array.isArray(e) && isNumber(e[0]) && isNumber(e[1]) ? [`It expands by ${shown(e[0])} along the load and ${shown(e[1])} across it, in ${unit(report, "alpha")}.`] : [])],
  };
}

function sectionSaid(report: PliesReport): PliesSaid {
  const s = report.section, u = unit(report, "stress");
  if (!s || !isNumber(s.gross)) return { lead: "The average stress depends on the load", second: "State the load it carries.", rest: [] };
  const rest = [...(isNumber(report.thickness) ? [`The laminate is ${shown(report.thickness)} ${unit(report, "length")} thick, ${report.angles.length} ${report.angles.length === 1 ? "ply" : "plies"}.`] : [])];
  if (!isNumber(s.net)) return { lead: `The average stress in the laminate is ${shown(s.gross)} ${u}`, second: null, rest };
  return report.given === "net" ? { lead: `The average stress over the width left beside the hole is ${shown(s.net)} ${u}`, second: `Over the whole width it is ${shown(s.gross)} ${u}.`, rest: [...rest, "Neither holds the peak at the hole's edge."] }
    : { lead: `The average stress is ${shown(s.gross)} ${u} over the whole width and ${shown(s.net)} ${u} beside the hole`, second: "The first is the gross section's and the second the net section's.", rest: [...rest, "Neither holds the peak at the hole's edge."] };
}

function holeSaid(report: PliesReport): PliesSaid {
  const h = report.hole;
  if (!h || !isNumber(h.wide)) return { lead: "The peak at a hole needs its size and a layup that is even about its middle", second: null, rest: [] };
  const peak = h.strip ?? h.wide, rest = [...(isNumber(h.strip) ? [`In a very wide plate it would be ${shown(h.wide)} times.`] : ["This is for a very wide plate. State the width for a strip."]),
    "The laminate is taken as one material that stays elastic. In a real one the plies crack at the edge and the peak falls, so do not hold this stress against a strength."];
  return { lead: `The stress peaks at the hole's edge at ${shown(peak)} times the average far from it`, second: null, rest };
}

/** The words of an answer: what was asked, first and large. `uncounted`: a factor of safety was named and is not counted. */
export function pliesSaid({ asks, angles }: PliesAsked, report: PliesReport, uncounted = false): PliesSaid[] {
  switch (asks) {
    case "strength": return [strengthSaid(report, uncounted)];
    case "last": return [lastSaid(report, uncounted)];
    case "stress": return [stressSaid(report, angles)];
    case "strain": return [strainSaid(report)];
    case "stiffness": return [stiffnessSaid(report)];
    case "matrices": return [{ lead: "The stiffness matrices are in the table", second: `A in ${unit(report, "A")}, B in ${unit(report, "B")} and D in ${unit(report, "D")}.`, rest: report.symmetric ? ["The layup is symmetric, so B is zero."] : [] }];
    case "section": return [sectionSaid(report)];
    case "hole": return [holeSaid(report)];
    case "outside": return [{ lead: "What this assumes and leaves out", second: null, rest: [...report.assumptions, ...report.not_checked.map((line) => `Not checked: ${line}.`)] }];
    case "whole": return report.strength ? [strengthSaid(report, uncounted)] : report.strain ? [strainSaid(report), stressSaid(report, angles)] : [stiffnessSaid(report)];
  }
}
/** What each question asks for, answered in turn: two that lead with the same words are one, and a line is said once. */
export function pliesAnswers(asked: readonly PliesAsked[], report: PliesReport, uncounted = false): PliesSaid[] {
  const out: PliesSaid[] = [], told = new Set<string>();
  for (const said of asked.flatMap((a) => pliesSaid(a, report, uncounted))) if (!out.some((s) => s.lead === said.lead)) out.push(said);
  return out.map((s, k) => ({ ...s, rest: [...(k ? [] : report.warnings ?? []), ...s.rest].filter((line) => !told.has(line) && !!told.add(line)) }));
}
export function pliesMethod(report: PliesReport | null, asked: readonly PliesAsked[] = []): string {
  const by = report?.strength && asked.some((a) => a.asks === "strength" || a.asks === "whole") ? `, the first ply by ${CRITERION[report.strength.criterion]}` : "";
  return `Classical laminate theory, worked by hand${by}.`;
}

export type PlyBar = { words: string; load: number; strong: boolean };
/** The load the plies of each angle fail at, the lowest first, with what it is in. */
export function pliesBars(report: PliesReport): { bars: PlyBar[]; unit: string; stated: number | null } | null {
  const s = report.strength;
  if (!s || s.by_angle.length < 2) return null;
  const forced = s.by_angle.every((r) => isNumber(r.force)), value = (r: PliesStrength["by_angle"][number]) => (forced ? r.force : r.stress);
  if (!s.by_angle.every((r) => isNumber(value(r))) || ways(s.load) !== 1) return null;
  const stated = forced ? report.force : s.section === "net" ? null : report.section?.gross ?? null;
  return { unit: unit(report, forced ? "force" : "stress"), stated: isNumber(stated) ? Math.abs(stated) : null, bars: s.by_angle.map((r) => ({ words: `${degrees(r.angle)} plies: ${manner(r.mode)}`, load: Math.abs(value(r)!), strong: r.ratio <= s.ratio! * (1 + 1e-6) || r.ratio === s.by_angle[0].ratio })) };
}

/** The plies' stress, a row for each angle where every ply of it is stressed alike, else one for each ply's two faces. */
export function stressTable(report: PliesReport, angles: readonly number[] = []): CompareView["table"] | null {
  if (!report.plies) return null;
  const u = unit(report, "stress"), cells = (f: PlyFace) => f.stress_12.map((v) => (isNumber(v) ? shown(v) : "–"));
  return report.even ? { caption: "The stress in the plies", head: ["Plies", `σ1 (${u})`, `σ2 (${u})`, `τ12 (${u})`], rows: distinct(report).map((p) => ({ own: angles.includes(p.angle), cells: [degrees(p.angle), ...cells(p.faces[0])] })) }
    : { caption: "The stress in each ply, at its two faces", head: ["Ply", "Face", `σ1 (${u})`, `σ2 (${u})`, `τ12 (${u})`], rows: report.plies.flatMap((p) => p.faces.map((f, k) => ({ own: angles.includes(p.angle), cells: [`${p.n}, ${degrees(p.angle)}`, k ? "top" : "bottom", ...cells(f)] }))) };
}
/** Each ply's strains along and across its fibres, beside the laminate's. */
export function strainTable(report: PliesReport): CompareView["table"] | null {
  if (!report.plies || !report.even) return null;
  const cells = (f: PlyFace) => f.strain_12.map((v) => (isNumber(v) ? shown(v * 1e6) : "–"));
  return { caption: "The strain in the plies, in microstrain", head: ["Plies", "ε1", "ε2", "γ12"], rows: distinct(report).map((p) => ({ own: false, cells: [degrees(p.angle), ...cells(p.faces[0])] })) };
}
export function matricesTable(report: PliesReport): CompareView["table"] | null {
  const of = report.matrices, full = (["A", "B", "D"] as const).filter((k) => of[k]?.every((r) => r.every(isNumber)));
  return full.length ? { caption: "The stiffness matrices", head: ["Matrix", "x", "y", "xy"], rows: full.flatMap((k) => of[k].map((r, n) => ({ own: false, cells: [n ? "" : `${k} (${unit(report, k)})`, ...r.map((v) => shown(v!))] }))) } : null;
}
export function constantsTable(report: PliesReport): CompareView["table"] | null {
  const c = report.constants, m = unit(report, "modulus"), rows: [string, string, string][] = [["Ex, along the load", "Ex", m], ["Ey, across the load", "Ey", m], ["Gxy, in shear", "Gxy", m], ["νxy", "nu_xy", ""], ["νyx", "nu_yx", ""], ["Ex in bending", "bending_Ex", m], ["Ey in bending", "bending_Ey", m]];
  const held = rows.filter(([, key]) => isNumber(c[key]));
  return held.length ? { caption: "The laminate's moduli", head: ["What", "Value"], rows: held.map(([is, key, u]) => ({ own: false, cells: [is, withUnit(shown(c[key]!), u)] })) } : null;
}

const LAYUP_ROWS: [string, string, "length" | "modulus" | "stress" | "strain" | "alpha" | "none"][] = [["layup", "Layup, bottom ply first", "none"], ["name", "Ply", "none"], ["library", "Library material", "none"], ["ply_thickness", "Ply thickness", "length"], ["thickness", "Laminate thickness", "length"], ["E1", "E1", "modulus"], ["E2", "E2", "modulus"], ["G12", "G12", "modulus"], ["nu12", "ν12", "none"],
  ["F1t", "Strength along the fibres, tension", "stress"], ["F1c", "Strength along the fibres, compression", "stress"], ["F2t", "Strength across the fibres, tension", "stress"], ["F2c", "Strength across the fibres, compression", "stress"], ["F6", "Shear strength", "stress"],
  ["eps1t", "Strain at failure along the fibres, tension", "strain"], ["eps1c", "Strain at failure along the fibres, compression", "strain"], ["eps2t", "Strain at failure across the fibres, tension", "strain"], ["eps2c", "Strain at failure across the fibres, compression", "strain"], ["gamma12", "Shear strain at failure", "strain"], ["alpha1", "Expansion along the fibres", "alpha"], ["alpha2", "Expansion across the fibres", "alpha"]];
const TABLE_UNITS: Record<string, { length: string; modulus: string; stress: string; force: string; N: string; M: string; alpha: string; temperature: string }> = { // the units a table is kept in (engine/src/anisotropy_engine/units.py)
  "SI": { length: "mm", modulus: "GPa", stress: "MPa", force: "N", N: "N/m", M: "N·m/m", alpha: "1/°C", temperature: "°C" },
  "mm-MPa": { length: "mm", modulus: "MPa", stress: "MPa", force: "N", N: "N/mm", M: "N·mm/mm", alpha: "1/°C", temperature: "°C" },
  "US": { length: "in", modulus: "Msi", stress: "ksi", force: "lb", N: "lb/in", M: "lb·in/in", alpha: "1/°F", temperature: "°F" },
  "psi": { length: "in", modulus: "psi", stress: "psi", force: "lb", N: "lb/in", M: "lb·in/in", alpha: "1/°F", temperature: "°F" },
};
const OTHER_ROWS: [string, string, string, string][] = [["strip", "width", "Width", "length"], ["strip", "hole", "Hole", "length"], ["strip", "length", "Length", "length"], ["applied", "force", "Force", "force"], ["applied", "Nx", "Nx", "N"], ["applied", "Ny", "Ny", "N"], ["applied", "Nxy", "Nxy", "N"], ["applied", "Mx", "Mx", "M"], ["applied", "My", "My", "M"], ["applied", "Mxy", "Mxy", "M"],
  ["applied", "sx", "Stress along the load", "stress"], ["applied", "sy", "Stress across the load", "stress"], ["applied", "sxy", "Shear stress", "stress"], ["applied", "ex", "Strain along the load", "strain"], ["applied", "ey", "Strain across the load", "strain"], ["applied", "gxy", "Shear strain", "strain"], ["applied", "direction", "Direction", "none"], ["applied", "section", "The load is taken over", "none"],
  ["temperature", "cure", "Cure temperature", "temperature"], ["temperature", "service", "Temperature in use", "temperature"], ["temperature", "change", "Temperature change", "temperature"], ["check", "criterion", "Checked by", "none"], ["check", "f12_star", "Tsai-Wu's F12*", "none"], ["check", "factor", "Factor of safety", "none"]];
const VALUE_WORDS: Record<string, string> = { net: "the width left beside the hole", gross: "the whole width", tension_across: "tension along y", compression_across: "compression along y", ...CRITERION };
/** Every value stated, in words, then the sizes as worked. */
export function pliesValues(table: PliesTable, report: PliesReport | null): { is: string; value: string }[] {
  const units = TABLE_UNITS[String(table.units)] ?? TABLE_UNITS["mm-MPa"], out: { is: string; value: string }[] = [];
  const add = (is: string, value: unknown, kind: string) => {
    if (typeof value === "number") out.push({ is, value: kind === "strain" ? micro(value) : kind === "modulus" && units.modulus === "MPa" ? `${shown(value / 1000, 6)} GPa` : withUnit(shown(value, 6), kind === "none" ? "" : units[kind as keyof typeof units]) });
    else if (typeof value === "string") out.push({ is, value: VALUE_WORDS[value] ?? value });
    else if (Array.isArray(value)) out.push({ is, value: `[${value.join("/")}]` });
  };
  for (const [key, words, kind] of LAYUP_ROWS) add(words, row(table, "laminate")[key], kind);
  for (const [of, key, words, kind] of OTHER_ROWS) add(words, row(table, of)[key], kind);
  if (report && isNumber(report.thickness) && !row(table, "laminate").thickness) out.push({ is: "Laminate as worked", value: `${report.angles.length} ${report.angles.length === 1 ? "ply" : "plies"}, ${shown(report.thickness)} ${unit(report, "length")} thick` });
  return out;
}

const COMPARED: Record<string, string> = { "laminate.layup": "layup", "laminate.ply_thickness": "ply thickness", "laminate.thickness": "thickness", "laminate.nu12": "ν12", "strip.width": "width", "strip.hole": "hole", "strip.length": "length", "applied.force": "force", "applied.sx": "stress", "applied.ex": "strain", "temperature.change": "temperature change", "temperature.service": "temperature in use", "temperature.cure": "cure temperature", "check.criterion": "criterion", "check.factor": "factor of safety" };
export const comparedName = (path: string): string => COMPARED[path] ?? LAYUP_ROWS.find(([key]) => path === `laminate.${key}`)?.[1].replace(/^(Strength|Strain|Shear|Expansion)/, (w) => w.toLowerCase()) ?? path.split(".").at(-1)!;
type Weighed = { what: string; title: string; of: (r: PliesComparedRow) => number | null | undefined; unit: string; better: "high" | "low"; most: string; least: string };
/** Several values of one input side by side, by what the question asks: the load, a stress, the strain or the modulus. */
export function pliesCompareView(compared: PliesCompared, report: PliesReport | null = null): CompareView | null {
  const rows = (compared.rows ?? []).filter((r) => !r.refused);
  if (compared.refused || !rows.length) return null;
  const units = (rows[0].units ?? {}), u = (key: string) => unitText(units[key] ?? ""), asks = asksOf(compared.asks), name = comparedName(compared.path), of = compared.unit ? unitText(compared.unit).replace("degC", "°C").replace("degF", "°F") : "";
  const at = (r: PliesComparedRow): string => (typeof r.value === "number" ? withUnit(shown(r.value, 6), of) : VALUE_WORDS[r.value] ?? r.value), forced = rows.every((r) => isNumber(r.strength?.force)), lastForced = rows.every((r) => isNumber(r.last?.force));
  const strong: Weighed = { what: "first ply fails at", title: "Load the first ply fails at", of: (r) => { const v = forced ? r.strength?.force : r.strength?.stress.find((s) => isNumber(s) && s !== 0); return isNumber(v) ? Math.abs(v) : null; }, unit: u(forced ? "force" : "stress"), better: "high", most: "holds the most before its first ply fails", least: "The least" };
  const stiff: Weighed = { what: "Ex", title: "Modulus along the load", of: (r) => r.Ex, unit: u("modulus"), better: "high", most: "is the stiffest", least: "The least stiff" };
  const strained: Weighed = { what: "strain", title: "Strain along the load", of: (r) => (isNumber(r.strain) ? r.strain * 1e6 : null), unit: "microstrain", better: "low", most: "strains the least", least: "The most" };
  const stressed: Weighed = { what: "largest σ1", title: "Largest stress along the fibres", of: (r) => (isNumber(r.peaks?.[0]) ? Math.abs(r.peaks![0]!) : null), unit: u("stress"), better: "low", most: "has the lowest stress along its fibres", least: "The highest" };
  const lasting: Weighed = { what: "carries in the end", title: "Load carried after the first ply", of: (r) => { const v = lastForced ? r.last?.force : r.last?.stress.find((s) => isNumber(s) && s !== 0); return isNumber(v) ? Math.abs(v) : null; }, unit: u(lastForced ? "force" : "stress"), better: "high", most: "carries the most by this estimate", least: "The least" };
  const order: Weighed[] = asks === "stiffness" || asks === "matrices" ? [stiff] : asks === "strain" ? [strained, stiff] : asks === "stress" ? [stressed, strained, stiff] : asks === "last" ? [lasting, strong] : [strong, strained, stiff];
  const lead = order.find((w) => rows.every((r) => isNumber(w.of(r)))), columns = [strong, lasting, stressed, strained, stiff].filter((w) => (w !== lasting || asks === "last") && rows.some((r) => isNumber(w.of(r))));
  if (!lead) return null;
  const is = (r: PliesComparedRow) => lead.of(r)!, best = rows.reduce((b, r) => ((lead.better === "high" ? is(r) > is(b) : is(r) < is(b)) ? r : b)), least = rows.reduce((b, r) => ((lead.better === "high" ? is(r) < is(b) : is(r) > is(b)) ? r : b));
  const flat = Math.abs(is(best) - is(least)) <= 0.005 * Math.max(Math.abs(is(best)), Math.abs(is(least))), numeric = rows.every((r) => typeof r.value === "number"), sorted = numeric ? [...rows].sort((a, b) => Number(a.value) - Number(b.value)) : rows;
  const fails = lead === strong ? [...new Set(rows.map((r) => (r.strength ? failWords([r.strength.angle], r.strength.mode) : "")))].filter(Boolean) : [];
  const told = new Set(report?.not_checked ?? []), left = [...new Set(rows.flatMap((r) => r.not_checked ?? []))].filter((line) => !told.has(line));
  return {
    lead: flat ? `The ${name} changes little here: about ${withUnit(shown(is(best)), lead.unit)} at every value` : `${cap(at(best))} ${lead.most}: ${withUnit(shown(is(best)), lead.unit)}`,
    second: flat || rows.length < 2 ? null : `${lead.least} is ${withUnit(shown(is(least)), lead.unit)}, at ${at(least)}.`,
    rest: [...(fails.length ? [fails.length === 1 ? `At every value ${fails[0]} first.` : "What fails first is in the table."] : []), ...(lead === strong || lead === lasting ? [FIRST, ...cautions({ not_checked: left })].filter((line) => line !== "Not checked: .") : [])],
    method: pliesMethod(null),
    graph: numeric && rows.length > 2 && !flat ? { title: lead.title, note: lead.unit, unit: lead.unit, across: withUnit(name, of && `(${of})`), limit: null, marks: [{ x: Number(best.value), y: is(best), text: shown(is(best)), under: true }], series: [{ name: cap(name), color: "#3987e5", points: sorted.map((r) => ({ x: Number(r.value), y: is(r) })) }],
      bounds: sorted.map((r) => ({ x: Number(r.value), label: shown(Number(r.value), 6) })), alt: `${lead.title} against the ${name}` } : null,
    table: { caption: `The laminate at each ${name}`, head: [cap(name), ...columns.map((w) => cap(withUnit(w.what, `(${w.unit})`))), ...(columns.includes(strong) ? ["What fails first"] : [])],
      rows: (compared.rows ?? []).map((r) => ({ own: !flat && r === best, cells: r.refused ? [at(r), r.refused, ...columns.slice(1).map(() => ""), ...(columns.includes(strong) ? [""] : [])] : [at(r), ...columns.map((w) => { const v = w.of(r); return isNumber(v) ? shown(v) : "–"; }), ...(columns.includes(strong) ? [r.strength ? `${degrees(r.strength.angle)} plies, ${manner(r.strength.mode)}` : "–"] : [])] })) },
  };
}

export const PLIES_START = ["Say the layup, the ply's moduli and thickness, and the load, a stress or a strain. For a strip, also its width and any hole.",
  "You get its stiffness, its strain, the stress in each ply or the load its first ply fails at. Only what your question needs is asked for, never filled in.",
  "It holds away from edges, grips and holes. To work the part itself with a mesh, use Finite element analysis."];
export const PLIES_EXAMPLES: { title: string; say: string }[] = [
  { title: "Where the first ply fails", say: "A [0/60/-60]s laminate has 0.125 mm plies: E1 145 GPa, E2 9.5 GPa, G12 5.2 GPa, nu12 0.31, strengths 2100, 1300, 55, 210 and 90 MPa. A 25 mm wide strip is pulled along 0. At what load does the first ply fail, and how?" },
  { title: "Stress in the plies", say: "A [0/90]2s laminate of 0.2 mm plies is pulled with 300 N/mm along 0. E1 is 40 GPa, E2 9 GPa, G12 4 GPa and nu12 0.27. What are the strain and the stress in the 90 plies?" },
  { title: "Two layups compared", say: "E1 is 160 GPa, E2 9 GPa, G12 5.5 GPa and nu12 0.3, and each ply is 0.13 mm. How do the laminate moduli of [0/45/-45/90]s and [0/0/45/-45]s compare?" },
];

/** What a conversation is called in the list of earlier ones. */
export function pliesTitle(table: PliesTable): string {
  const layup = row(table, "laminate").layup, said = typeof layup === "string" ? layup : Array.isArray(layup) ? `[${layup.join("/")}]` : "";
  return said ? `${said.length > 28 ? `${said.slice(0, 27)}…` : said} laminate` : "Laminate by hand";
}
/** What can be asked next of an answer that stands, answered from the engine's report the page holds. */
export function pliesNext(report: PliesReport, asked: readonly PliesAsks[]): { asks: PliesAsks; say: string }[] {
  const whole = asked.includes("whole"), all: { asks: PliesAsks; say: string; when: boolean }[] = [
    { asks: "strength", say: "What load does the first ply fail at?", when: !!report.strength && !whole },
    { asks: "last", say: "What does it carry after the first ply fails?", when: !!report.last?.after_first && !!report.strength },
    { asks: "stress", say: "What is the stress in each ply?", when: !!report.plies && isNumber(report.plies[0]?.faces[0]?.stress_12[0]) && !(whole && !report.strength) },
    { asks: "strain", say: "How much does it strain?", when: isNumber(report.strain?.eps[0]) && !(whole && !report.strength) },
    { asks: "stiffness", say: "What is its modulus?", when: isNumber(report.constants.Ex) },
    { asks: "outside", say: "What is not checked?", when: true },
  ];
  return all.filter((q) => q.when && !asked.includes(q.asks)).slice(0, 3).map(({ asks, say }) => ({ asks, say }));
}
/** A question of why or of what a word means, which our own pages answer; one with a number in it is about this laminate. */
export const asksWhy = (message: string): boolean => !/\d/.test(message) && /^\s*(?:why\b|explain\b|what (?:is|does|are) (?:a |an |the )?(?:classical )?(?:laminate theory|lamination theory|first ply failure|strength ratio|margin of safety|failure index|tsai[- ]?(?:wu|hill)|maximum (?:stress|strain)|symmetric|balanced|quasi-isotropic|free edge|residual stress(?:es)?|(?:abd|stiffness) matri(?:x|ces))\b[^,]*\??\s*$)/i.test(message);
