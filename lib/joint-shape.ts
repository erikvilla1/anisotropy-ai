/** A bonded joint in CAD (ADR-0184 amendment 35): the sizes its table holds, the shape they make and the sizes written on it. Nothing here is
 * worked out about the joint's strength: every number of an answer is the engine's (ADR-0001). */

import { bentReport, notChecked, runsOnLine, adhesiveName, expectedSaid, failSaid, isDouble, JOINT_UNIT_LABELS, valueAt, type JointReport, type JointTable, type JointValue } from "./joint";
import { shown } from "./repair";

type Side = "load_in" | "load_out";
const other = (side: Side): Side => (side === "load_in" ? "load_out" : "load_in");

/** The part the drawing rests on and the one over it. A double lap's middle lies on the plane its two halves share; of a single bond it is the
 * load-out adherend, as in its solid model (ADR-0231), and under a doubler the part that runs on. */
const lowerOf = (joint: JointTable): Side => (isDouble(joint) ? joint.middle! : joint.doubler ? "load_in" : "load_out");

const capital = (text: string) => `${text[0].toUpperCase()}${text.slice(1)}`;
/** What an adherend is called where it has no name: by where it lies in a double lap, else by the load. */
export function partName(joint: JointTable, side: Side): string {
  const name = joint.adherends[side].name?.trim();
  if (!name && joint.doubler) return side === "load_in" ? "Part under it" : isDouble(joint) ? "Doublers" : "Doubler";
  return name ? capital(name) : isDouble(joint) ? (joint.middle === side ? "Middle part" : "Outer parts") : side === "load_in" ? "Load-in part" : "Load-out part";
}
/** What an adhesive is called: its name, or its number where there are several. */
const bondName = (joint: JointTable, index: number): string => {
  const name = joint.adhesives[index]?.name?.trim();
  return name ? capital(name) : joint.adhesives.length > 1 ? `Adhesive ${index + 1}` : "Bond";
};

/** A size of the joint: the place it has in the table, what it is called in a list and in a sentence, its value where it is stated, and how
 * many there are of it (a double lap has two outer parts and two bonds). */
export type JointSize = { path: string; label: string; said: string; value: number | null; two: boolean };

/** Every size of the joint, in the order it is read: along it, then through it, step by step, then each adhesive. The width is told apart
 * (`widthOf`): it is the load's, and a joint is worked without one. */
export function jointSizes(joint: JointTable): JointSize[] {
  const one = joint.steps.length === 1, double = isDouble(joint), sides: Side[] = double ? [other(joint.middle!), joint.middle!] : ["load_in", "load_out"];
  const at = (path: string, label: string, said: string, two = false): JointSize => {
    const value = valueAt(joint, path);
    return { path, label, said, value: typeof value === "number" ? value : null, two };
  };
  return [
    ...joint.steps.flatMap((_, k) => [
      at(`steps.${k}.length`, one ? (joint.doubler ? "Doubler's length" : "Overlap") : `Step ${k + 1}, length`, one ? (joint.doubler ? "the doubler's length" : "the overlap") : `step ${k + 1}'s length`),
      ...sides.map((side) => at(`steps.${k}.${side}_thickness`, one ? partName(joint, side) : `Step ${k + 1}, ${inside(partName(joint, side))}`,
        `${theirs(partName(joint, side))} thickness${one ? "" : ` in step ${k + 1}`}`, double && side !== joint.middle)),
    ]),
    ...joint.adhesives.map((_, i) => at(`adhesives.${i}.thickness`, bondName(joint, i), `${theirs(bondName(joint, i))} thickness`, double)),
  ];
}
/** A name inside a sentence: its first letter small, except where the name is written in capitals (FM 300). */
const inside = (name: string) => (/^[A-Z][a-z]/.test(name) || /^[A-Z] /.test(name) ? `${name[0].toLowerCase()}${name.slice(1)}` : name);
const theirs = (name: string) => `the ${inside(name)}${name.endsWith("s") ? "'" : "'s"}`;

/** The width the joint is drawn with: the one stated for the load, or for the 3D check that stands; else one of our own, said to be. */
export function widthOf(joint: JointTable, checked: number | null = null): { value: number; given: boolean } {
  const stated = joint.applied?.width ?? checked;
  return typeof stated === "number" && stated > 0 ? { value: stated, given: true } : { value: { "mm-MPa": 25, SI: 25, US: 1, psi: 1 }[joint.units], given: false };
}

type Point = [number, number, number];
export type ShapeBox = { part: Side | "adhesive"; x: [number, number]; z: [number, number] };
/** A size written on the model: a line between two points with the thin lines that carry it out from the shape; for a bondline, which is
 * too thin for one, a line from it to its words. */
export type ShapeSize = { path: string; text: string; from: Point; to: Point; ties: [Point, Point][]; leader: boolean; /** which way its words stand from its middle */ side: "left" | "right" | "below" | "above";
  /** written always, or only while its row is pointed at */ always: boolean };
export type JointShape = { boxes: ShapeBox[]; width: number; min: Point; max: Point; /** how many times the thickness is drawn */ scale: number; sizes: ShapeSize[] };

/** The joint's shape from its table: a block for each part in each step, each part running on past the bond at the end its load is at. The
 * thickness is drawn `scale` times over where the joint is so long that it would be a line; a whole number, said beside the drawing. Null
 * while a size it needs is not stated. `over`: the joint a change is shown over: the parts then run on as far past the bond as its own do, for
 * how far they do is ours to draw and no size of the joint. */
export function jointShape(joint: JointTable, width: number, over?: JointShape | null, adhesive = 0): JointShape | null {
  const positive = (value: unknown): value is number => typeof value === "number" && value > 0;
  const glue = joint.adhesives[adhesive]?.thickness;
  const steps = joint.steps.map((s) => ({ length: s.length, load_in: s.load_in_thickness, load_out: s.load_out_thickness }));
  if (!positive(glue) || !steps.length || !steps.every((s) => positive(s.length) && positive(s.load_in) && positive(s.load_out)) || !positive(width)) return null;
  const all = steps as { length: number; load_in: number; load_out: number }[], double = isDouble(joint), low = lowerOf(joint), up = other(low);
  const starts = all.reduce<number[]>((x, s) => [...x, x[x.length - 1] + s.length], [0]), long = starts[all.length], tail = over ? -over.min[0] : 0.45 * long;
  const height = (s: (typeof all)[number]) => (double ? s[low] / 2 : s[low]), top = Math.max(...all.map((s) => height(s) + glue + s[up]));
  const deep = double ? 2 * top : top, scale = Math.max(1, Math.ceil((long + 2 * tail) / deep / 25));
  const half: ShapeBox[] = all.flatMap((s, k): ShapeBox[] => {
    const x: [number, number] = [starts[k], starts[k + 1]], h = height(s) * scale, g = glue * scale, t = s[up] * scale;
    // the load-in part runs on before the bond, the load-out part past it; under a doubler the load-in part does both
    const run = (side: Side): [number, number] => [side === "load_in" && k === 0 ? -tail : x[0], (side === "load_out") !== !!joint.doubler && k === all.length - 1 ? long + tail : x[1]];
    return [{ part: low, x: run(low), z: [double ? -h : 0, h] }, { part: "adhesive", x, z: [h, h + g] }, { part: up, x: run(up), z: [h + g, h + g + t] }];
  });
  const boxes = double ? half.flatMap((b): ShapeBox[] => (b.part === low ? [b] : [b, { ...b, z: [-b.z[1], -b.z[0]] }])) : half;
  const ceiling = top * scale, floor = double ? -ceiling : 0;
  return { boxes, width, scale, min: [-tail, 0, floor], max: [long + tail, width, ceiling], sizes: written(joint, { all, starts, tail, low, up, glue: glue * scale, scale, ceiling, floor, long, double, adhesive }) };
}

type Line = [Point, Point];
const edgesOf = (shape: JointShape): Line[] => shape.boxes.filter((b) => b.part !== "adhesive").flatMap(({ x, z }) => {
  const y = [0, shape.width];
  return [...y.flatMap((v) => z.map((w): Line => [[x[0], v, w], [x[1], v, w]])), ...x.flatMap((u) => z.map((w): Line => [[u, y[0], w], [u, y[1], w]])), ...x.flatMap((u) => y.map((v): Line => [[u, v, z[0]], [u, v, z[1]]]))];
});
/** The edges of the joint as it was that the changed one no longer has: what is drawn dashed over it. An edge they share in part keeps only the
 * part that went. */
export function goneEdges(before: JointShape, after: JointShape): Line[] {
  const near = 1e-9 * (before.max[0] - before.min[0]), now = edgesOf(after), along = ([a, b]: Line) => [0, 1, 2].find((k) => Math.abs(a[k] - b[k]) > near)!;
  return edgesOf(before).flatMap((edge) => {
    const k = along(edge), rest = [0, 1, 2].filter((n) => n !== k);
    let left: [number, number][] = [[edge[0][k], edge[1][k]]];
    for (const line of now) {
      if (along(line) !== k || rest.some((n) => Math.abs(line[0][n] - edge[0][n]) > near)) continue;
      const [from, to] = [line[0][k], line[1][k]];
      left = left.flatMap(([a, b]): [number, number][] => [[a, Math.min(b, from)], [Math.max(a, to), b]]).filter(([a, b]) => b - a > near);
    }
    return left.map(([a, b]): Line => { const p = [...edge[0]] as Point, q = [...edge[0]] as Point; p[k] = a; q[k] = b; return [p, q]; });
  });
}

/** Where each size is written: the lengths under the joint, each part's thickness at its free end, the bondline's from a line. In a joint of
 * several steps the thicknesses inside it are written only while their row is pointed at: all at once they would cover it. */
function written(joint: JointTable, at: { all: { length: number; load_in: number; load_out: number }[]; starts: number[]; tail: number; low: Side; up: Side; glue: number; scale: number; ceiling: number; floor: number; long: number; double: boolean; adhesive: number }): ShapeSize[] {
  const { all, starts, tail, low, up, glue, scale, ceiling, floor, long, double } = at, unit = JOINT_UNIT_LABELS[joint.units].length, one = all.length === 1;
  const text = (value: number, two = false) => `${shown(value, 6)} ${unit}${two ? ", two" : ""}`;
  const span = ceiling - floor, under = floor - 0.4 * Math.max(span, 0.12 * long), crowded = all.length > 4;
  const out: ShapeSize[] = [];
  all.forEach((s, k) => {
    const h = (double ? s[low] / 2 : s[low]) * scale, from = starts[k], to = starts[k + 1];
    out.push({ path: `steps.${k}.length`, text: one ? `${joint.doubler ? "Doubler" : "Overlap"} ${text(s.length)}` : text(s.length), from: [from, 0, under], to: [to, 0, under], leader: false, side: "below", always: !crowded,
      ties: [[[from, 0, floor], [from, 0, under]], [[to, 0, floor], [to, 0, under]]] });
    const deep = (side: Side): [number, number] => (side === low ? [double ? -h : 0, h] : [h + glue, h + glue + s[up] * scale]);
    for (const side of [low, up]) {
      const [z0, z1] = deep(side), first = side === "load_in", end = first ? k === 0 : k === all.length - 1 && !joint.doubler; // where this part runs on past the bond
      const x = end ? (first ? -tail - 0.05 * long : long + tail + 0.05 * long) : (from + to) / 2, face = first ? -tail : long + tail;
      out.push({ path: `steps.${k}.${side}_thickness`, text: text(s[side]), from: [x, 0, z0], to: [x, 0, z1], leader: false, side: end && first ? "left" : "right", always: end || (!!joint.doubler && one),
        ties: end ? [[[face, 0, z0], [x, 0, z0]], [[face, 0, z1], [x, 0, z1]]] : [] });
    }
  });
  // the bondline from the end where nothing stands over it
  const last = all[all.length - 1], edge = up === "load_out" ? 0 : long, s = edge ? last : all[0], h = (double ? s[low] / 2 : s[low]) * scale;
  const name = bondName(joint, at.adhesive);
  out.push({ path: `adhesives.${at.adhesive}.thickness`, text: `${name.length > 18 ? "Bond" : name} ${text(joint.adhesives[at.adhesive].thickness!, double)}`, from: [edge, 0, h + glue / 2],
    to: [edge + (edge ? 1 : -1) * 0.22 * long, 0, ceiling + 0.45 * Math.max(span, 0.12 * long)], leader: true, side: "above", always: true, ties: [] });
  return out;
}

/** A next size to ask for, a quarter larger and written short ("Make the overlap 50 mm"), for a bond in one step. */
export function longerAsk(joint: JointTable): string | null {
  const now = joint.steps.length === 1 ? joint.steps[0].length : undefined;
  if (typeof now !== "number" || !(now > 0)) return null;
  const step = 10 ** Math.floor(Math.log10(now)) / 2, next = Math.max(Math.round((1.25 * now) / step), Math.floor(now / step) + 1) * step;
  return `Make the ${joint.doubler ? "doubler" : "overlap"} ${Number(next.toPrecision(3))} ${JOINT_UNIT_LABELS[joint.units].length}`;
}

/** The kind of joint, as a drawing is titled. */
export function shapeKind(joint: JointTable): string {
  if (joint.doubler) return `${isDouble(joint) ? "A doubler on each face" : "Doubler"}${joint.steps.length > 1 ? `, ${joint.steps.length} steps` : ""}`;
  const steps = joint.steps.length, kind = isDouble(joint) ? "double lap" : "lap";
  return steps > 1 ? capital(`${isDouble(joint) ? "double " : ""}stepped lap, ${steps} steps`) : isDouble(joint) ? "Double lap" : capital(`single ${kind}`);
}

/** The values a slider runs over for a size: from a quarter of it to twice and a half, in round steps, with the size itself one of them. */
export function sliderOf(value: number): { min: number; max: number; step: number } {
  const rough = value / 40, ten = 10 ** Math.floor(Math.log10(rough)), step = [1, 2, 5, 10].map((n) => n * ten).find((n) => n >= rough * 0.999)!;
  const round = (n: number) => Number(n.toPrecision(12));
  return { min: round(Math.max(step, Math.round(value / 4 / step) * step)), max: round(Math.round((2.5 * value) / step) * step), step: round(step) };
}

export type SizeChange = JointSize & { was: number | null };
/** The sizes a change shown over the joint has moved. */
export function changedSizes(before: JointTable, after: JointTable): SizeChange[] {
  const held = new Map(jointSizes(before).map((s) => [s.path, s.value]));
  return jointSizes(after).map((s) => ({ ...s, was: held.get(s.path) ?? null })).filter((s) => s.was !== s.value);
}
/** What was changed, as the conversation says it. */
export function changeSaid(changes: SizeChange[], joint: JointTable): string {
  const unit = JOINT_UNIT_LABELS[joint.units].length, each = changes.map((c) => `${c.said} to ${shown(c.value, 6)} ${unit}`);
  return `You set ${each.length > 1 ? `${each.slice(0, -1).join(", ")} and ${each[each.length - 1]}` : each[0]} in CAD`;
}

/** What a size typed in a row or a box is: a number above zero in the joint's own unit, or why it is none. */
export function typedSize(typed: string, unit: string): number | string {
  const found = /^\s*((?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)\s*(mm|m|in)?\s*$/i.exec(typed);
  if (!found || !(Number(found[1]) > 0)) return `Give a size above zero in ${unit}.`;
  if (found[2] && found[2].toLowerCase() !== unit) return `This joint is in ${unit}. Give the size in ${unit}, or change the units in FEA.`;
  return Number(found[1]);
}

/** Why a lap that bends has no bending worked at a size, for the reasons a change of size can bring (ADR-0184 amendment 47). */
const NOT_BENT: Partial<Record<string, string>> = { short: "the overlap is too short beside the parts' thickness", unsettled: "the calculation does not settle there",
  free_length: "one part is much stiffer than the other, so how far each runs on outside the overlap has to be stated" };
const notBent = (a: JointReport["adhesives"][number]): string | undefined => (a.bent || a.bending?.worked ? undefined : NOT_BENT[a.bending?.why ?? ""]);

/** What an answer says of the joint's bond, for the card a size is changed in: the largest stress, the middle of a bond in one step, and the
 * load it stays elastic to, and the one it is expected to fail at where the parts' strengths are stated; for each adhesive. A lap that bends has no load
 * at a size its bending is not worked at: the one of the bond held flat, beside those with the bending in them, would read as a gain. */
export function shapeRows(report: JointReport): { is: string; value: string }[] {
  const several = report.adhesives.length > 1, stress = report.units.stress, force = report.units.force, bent = bentReport(report); // its loads with the bending of the overlap in them (ADR-0184 amendment 47)
  return report.adhesives.flatMap((flat, i) => {
    const a = bent.adhesives[i];
    const of = several ? `${adhesiveName(a, i)}, ` : "", said = (text: string) => (several ? `${of}${text.toLowerCase()}` : text), state = flat.at_load, rows: { is: string; value: string }[] = [];
    if (state) {
      rows.push({ is: said("Peak shear"), value: `${shown(Math.abs(state.peak_shear.value))} ${stress}` });
      const long = report.length, middle = state.boundaries.length === 2 ? state.curve.find((c) => Math.abs(c.x - state.curve[0].x - long / 2) <= 1e-6 * long) : undefined;
      if (middle) rows.push({ is: said("Middle of the bond"), value: `${shown(Math.abs(middle.shear), 3)} ${stress}` });
    }
    if (flat.bent && flat.bending?.at_load) rows.push({ is: said("Peak shear as it bends"), value: `${shown(flat.bending.at_load.peak_shear)} ${stress}` });
    if (notBent(flat)) return rows;
    if (typeof a.elastic_limit_load === "number") rows.push({ is: said("Elastic limit"), value: `${shown(a.elastic_limit_load)} ${force}` });
    if (a.breaks?.first) rows.push({ is: said(`Expected to ${failSaid(a.breaks)}`), value: expectedSaid(a, bent)! });
    return rows;
  });
}

/** What stands under those rows: why a load is not given at this size, what the loads that are given do not check, and how far the parts have to run on. */
export function shapeNotes(report: JointReport): string[] {
  const several = report.adhesives.length > 1, bent = bentReport(report), without = report.adhesives.flatMap((a, i) => { const why = notBent(a); return why && a.elastic_limit_load !== null ? [{ i, why }] : []; });
  const notes = without.map(({ i, why }) => `${several ? `${adhesiveName(report.adhesives[i], i)}: no` : "No"} load is given at this size. The overlap bends as it is pulled, which lowers it, and that can't be worked here: ${why}.`);
  const loads = report.adhesives.some((a) => !notBent(a) && (a.elastic_limit_load !== null || a.breaks?.first || a.bent?.breaks?.first)), least = runsOnLine(report);
  return [...new Set(notes), ...(loads ? [notChecked(bent), ...(least ? [least] : [])] : [])];
}

export type { JointValue };
