/** The patch repair in 3D (results plan, slice 4; ADR-0158 and its amendment 1): the bond's values, the solved slice's plies and elements,
 * the panel's frame and the words of a part clicked on it. The values are the solved slice's when it is solved for the repair as it is
 * (ADR-0132), else the hand calculation's shear along the lap (`RepairViews.lap`, ADR-0135). Every value stated is the engine's or the
 * solver's; this file places them, and `lib/cut-face.ts` and `lib/repair-field.ts` draw and colour them. A point's words are that point's
 * own value, never a value between points. */

import { inSentence, peakPlace, shown, unitText, valueAt, CRITERION_WORDS, type RegionKind, type RepairDescription, type RepairRegion, type RepairReport, type RepairViews, type SliceElements, type SliceReport } from "./repair";

/** The values along the bond on one adhesive rectangle (`region`, its index in the report's regions): at each point `r` from the
 * repair's middle, the shear stress and, where the slice is solved, the peel stress (null by hand), in the report's stress unit. */
export type BondLine = { region: number; r: number[]; shear: number[]; peel: number[] | null };
/** A ply's values in the solved slice at each of its stations `r` from the repair's middle, each the mean through the ply: its stress along
 * the load, its stress along its fibres, and the part of its strength used, null where its material has no strengths. */
export type PlyLine = { region: number; r: number[]; load: number[]; stress: number[]; used: number[] | null };
/** The values the model colours: the solved slice's or the hand calculation's, at the load they are worked at. `plies` and `elements` are
 * the solved slice's (ADR-0132 amendment 4), empty and null by hand and for a slice solved before they were kept. */
export type BondValues = { source: "slice" | "hand"; load: number; lines: BondLine[]; plies: PlyLine[]; elements: SliceElements | null };

/** The bond's values for the repair: the solved slice's when it is given (pass it only when it is of the repair as it is), else the
 * hand calculation's shear along the lap, each step's points on the adhesive rectangle it lies on; null when no load is stated. */
export function bondValues(report: RepairReport, views: RepairViews, slice: SliceReport | null): BondValues | null {
  const adhesive = (name: string) => report.regions.findIndex((g) => g.kind === "adhesive" && g.name === name);
  if (slice) {
    const lines: BondLine[] = [];
    for (const line of slice.bond.lines) {
      const region = adhesive(line.name);
      if (region >= 0 && line.r.length) lines.push({ region, r: line.r, shear: line.shear, peel: line.peel });
    }
    // the adhesive on a cut face solved as bonded: the stress across the face and along it, one value for the face
    for (const face of slice.bond.cut_faces) {
      const region = adhesive(face.name);
      if (region >= 0) { const g = report.regions[region]; lines.push({ region, r: [(g.r0 + g.r1) / 2], shear: [face.shear], peel: [face.normal] }); }
    }
    const mesh = slice.elements ?? null, plies: PlyLine[] = [];
    if (mesh) for (const ply of slice.plies) {
      const region = report.regions.findIndex((g) => g.name === ply.name), along = ply.along;
      if (region >= 0 && along) plies.push({ region, r: along.load.map((_, k) => (mesh.r[along.column + k] + mesh.r[along.column + k + 1]) / 2), load: along.load, stress: along.stress, used: along.used ?? null });
    }
    return { source: "slice", load: slice.load, lines, plies, elements: mesh };
  }
  const lap = views.lap, steps = report.lap.steps;
  if (!lap || report.lap.load === undefined || !steps.length || lap.r.length % steps.length !== 0) return null;
  // each step of the lap has the same number of points, both its ends among them (`repair_views`), from the repair's edge inward
  const each = lap.r.length / steps.length;
  const chunks: { region: number; r: number[]; shear: number[] }[] = [];
  for (let k = 0; k < steps.length; k++) {
    const r = lap.r.slice(k * each, (k + 1) * each), shear = lap.shear.slice(k * each, (k + 1) * each);
    const lo = Math.min(...r), hi = Math.max(...r);
    let region = -1, most = 0;
    report.regions.forEach((g, i) => {
      if (g.kind !== "adhesive") return;
      const over = Math.min(hi, g.r1) - Math.max(lo, g.r0);
      if (over > most) { most = over; region = i; }
    });
    if (region < 0) continue;
    const order = r.map((_, i) => i).reverse(); // from the middle outward
    chunks.push({ region, r: order.map((i) => r[i]), shear: order.map((i) => shear[i]) });
  }
  // one rectangle may hold several steps (a patch bonded on top has one layer of adhesive under all of them): their points in order
  // along the bond, the inner step's first, so the two ends that meet at a step's edge keep their own sides of it
  const lines: BondLine[] = [];
  for (const chunk of chunks.sort((p, q) => p.r[0] - q.r[0])) {
    const line = lines.find((l) => l.region === chunk.region);
    if (line) { line.r.push(...chunk.r); line.shear.push(...chunk.shear); } else lines.push({ region: chunk.region, r: [...chunk.r], shear: [...chunk.shear], peel: null });
  }
  return { source: "hand", load: report.lap.load, lines, plies: [], elements: null };
}

/** The edges of a line's bands along its rectangle's cut, from `from` to `to`: each point's band reaches halfway to its neighbours, the
 * first and the last to the cut's ends. */
export function bandEdges(r: readonly number[], from: number, to: number): number[] {
  const edges = [from];
  for (let i = 1; i < r.length; i++) edges.push(Math.min(Math.max((r[i - 1] + r[i]) / 2, from), to));
  edges.push(to);
  return edges;
}

/** How the panel is drawn: its half length `a` along the load (x), its half width `b` across it (y), and `k`, how many times larger the
 * thickness is drawn than the plan. */
export type RepairFrame = { a: number; b: number; k: number };

/** The panel's frame for a repair: its size from the description (the report's rectangles reach the panel's end along the load), and
 * the thickness drawn larger by a power of two that makes it about a fifth of the half length, so the plies can be seen and clicked. */
export function repairFrame(report: RepairReport, views: RepairViews, repair: RepairDescription): RepairFrame {
  const a = views.half_length ?? Math.max(...report.regions.map((g) => g.r1)); // no panel stated: as far as the slice is drawn
  const width = valueAt(repair, "panel.width");
  const b = typeof width === "number" && width > 0 ? width / 2 : a;
  const thick = Math.max(...report.regions.map((g) => g.z1)) - Math.min(...report.regions.map((g) => g.z0));
  const k = thick > 0 ? Math.max(1, 2 ** Math.round(Math.log2((0.18 * a) / thick))) : 1;
  return { a, b, k };
}

/** A rectangle of the slice swept about the repair's middle (a ring or a disc) or, for a laminate ply and the parts of a strip patch, a
 * band across the panel's whole width less the disc of its r0, as the engine's volumes take them (`section.py`). */
export function isRound(report: RepairReport, g: RepairRegion): boolean {
  return g.kind !== "parent" && !(report.patch_shape === "strip" && (cutAcross(report) || g.kind === "patch" || g.kind === "adhesive"));
}

/** A flush strip (ADR-0131 amendment 4): every part is a band across the panel's whole width, its middle from −r0 to r0 cut out
 * straight across the width, not as a disc. */
export function cutAcross(report: RepairReport): boolean {
  return report.kind === "flush" && report.patch_shape === "strip";
}

/** The distance from the middle at angle `t` to the edge of the rectangle of half sides `hx` along x and `hy` along y. */
function rectEdge(t: number, hx: number, hy: number): number {
  const c = Math.abs(Math.cos(t)), s = Math.abs(Math.sin(t));
  return Math.min(c > 1e-12 ? hx / c : Infinity, s > 1e-12 ? hy / s : Infinity);
}

/** How far a rectangle's part reaches from the middle at angle `t`: its r1 for a ring, the band's edge for a band, never past the panel. */
export function outerAt(report: RepairReport, g: RepairRegion, frame: RepairFrame, t: number): number {
  return Math.min(rectEdge(t, frame.a, frame.b), isRound(report, g) ? g.r1 : rectEdge(t, g.r1, frame.b));
}

/** Where a rectangle's part starts from the middle at angle `t`: its r0 (a ring's inner edge, or the disc a step cuts from a band), or,
 * for a flush strip, the straight cut across the width at r0; never past its own outer edge. */
export function innerAt(report: RepairReport, g: RepairRegion, frame: RepairFrame, t: number): number {
  const inner = cutAcross(report) && g.r0 > 0 ? rectEdge(t, g.r0, frame.b) : g.r0;
  return Math.min(inner, outerAt(report, g, frame, t));
}

/** A part a click names: a rectangle of the slice, and the point of its line that was clicked on the cut along the load: of its bond line for
 * an adhesive, of its stations for a ply of the solved slice (null off the cut, or when picked from the list). `cell` is the solved element
 * under the pointer, in its own part's order. */
export type RepairPart = { region: number; point: number | null; cell?: number };

/** A rectangle's name as the page writes it: the minus sign of an angle as a minus. */
export const regionTitle = (g: RepairRegion): string => g.name.replace(/\((-)/, "(−");

const KIND_WORDS: Record<RegionKind, string> = { parent: "laminate", patch: "patch", cover: "cover", adhesive: "adhesive", resin: "resin" };

/** The words of a part clicked or picked: what it is, and its own values from the bond's line or the solved slice's plies. */
export function partWords(report: RepairReport, values: BondValues | null, slice: SliceReport | null, part: RepairPart): { title: string; lines: string[] } {
  const g = report.regions[part.region];
  const length = unitText(report.units.length), stress = unitText(report.units.stress), force = unitText(report.units.force);
  const title = regionTitle(g);
  const from = (r: number) => (r === 0 ? "at the middle" : `${shown(r)} ${length} from the middle`);
  if (g.kind === "resin") {
    const reach = isRound(report, g) ? `${shown(2 * g.r1)} ${length} across` : `a band ${shown(2 * g.r1)} ${length} long across the panel's width`;
    return { title, lines: [`Resin cast into the deepest step, ${shown(g.z1 - g.z0, 3)} ${length} thick, ${reach}, with the adhesive over it.`,
      "It is not a ply: no ply's criterion reads it, and the repair states no strength of it."] };
  }
  if (g.kind !== "adhesive") {
    const angle = g.angle === null ? "" : `${String(g.angle).replace("-", "−")}° `;
    const reach = g.kind === "parent" ? (g.r0 > 0 ? `cut ${shown(2 * g.r0)} ${length} ${cutAcross(report) ? "long straight across the panel's width at the middle" : "across at the middle"}, out to the panel's edges` : "whole across the panel")
      : isRound(report, g) ? `${shown(2 * g.r1)} ${length} across` : `a band ${shown(2 * g.r1)} ${length} long across the panel's width`;
    const lines = [`A ${angle}${KIND_WORDS[g.kind]} ply, ${shown(g.z1 - g.z0, 3)} ${length} thick, ${reach}.`];
    const ply = slice?.plies.find((p) => p.name === g.name) ?? null;
    if (!slice) lines.push("The hand calculation takes the plies together as bars; solve the slice for this ply's stresses.");
    else if (!ply || ply.strength_ratio === null) lines.push("Not checked in the solved slice: the materials state no strengths.");
    else {
      lines.push(`In the solved slice it reaches a strength by ${CRITERION_WORDS[slice.criterion] ?? slice.criterion} at ${shown(ply.strength_ratio * slice.load)} ${force}`
        + `${ply.mode ? `, in ${ply.mode}` : ""}${ply.r !== null ? `, ${from(ply.r)}` : ""}; it is linear, so that is ${shown(ply.strength_ratio)} times the ${shown(slice.load)} ${force} applied.`);
      if (slice.first_ply?.name === g.name) lines.push("It is the first ply to reach a strength.");
    }
    const own = values?.plies.find((p) => p.region === part.region), i = part.point;
    if (own && i !== null && i >= 0 && i < own.r.length) {
      lines.push(`${from(own.r[i])[0].toUpperCase()}${from(own.r[i]).slice(1)}, the mean through the ply at ${shown(slice!.load)} ${force}: ${shown(own.load[i])} ${stress} along the load, ${shown(own.stress[i])} ${stress} along its fibres`
        + `${own.used ? `, ${shown(100 * own.used[i])} % of its strength used` : ""}.`);
    }
    return { title, lines };
  }
  if (!values) return { title, lines: ["No load is stated, so the bond is not worked."] };
  const line = values.lines.find((l) => l.region === part.region) ?? null;
  const how = values.source === "slice" ? "in the solved slice" : "by hand";
  if (!line) {
    return { title, lines: [values.source === "slice"
      ? "The solved slice leaves the adhesive on the cut faces open, so it carries nothing there. Solve with the cut faces bonded for its stresses."
      : "The hand calculation's lap runs along the ledges, so this adhesive has no stress by hand."] };
  }
  const lines: string[] = [];
  const i = part.point;
  if (i !== null && i >= 0 && i < line.r.length) {
    lines.push(`${from(line.r[i])[0].toUpperCase()}${from(line.r[i]).slice(1)}, along the load: shear ${shown(line.shear[i])} ${stress}`
      + `${line.peel ? `, peel ${shown(line.peel[i])} ${stress}` : ""} at ${shown(values.load)} ${force}, ${how}.`);
  } else lines.push(`Worked along the load only: its values are on the cut along the load, ${how}.`);
  const largest = (v: readonly number[], size: (x: number) => number) => v.reduce((best, x, k) => (size(x) > size(v[best]) ? k : best), 0);
  if (values.source === "slice" && slice) {
    const bond = slice.bond;
    const mean = `a mean over ${shown(bond.mean_over, 3)} ${length} of bond`;
    if (bond.peak_shear.part === g.name) lines.push(`The slice's largest shear is here: ${shown(Math.abs(bond.peak_shear.value))} ${stress}, ${mean}, ${from(bond.peak_shear.r)}.`);
    else { const k = largest(line.shear, Math.abs); lines.push(`Its largest shear: ${shown(Math.abs(line.shear[k]))} ${stress}, ${from(line.r[k])}.`); }
    if (bond.peak_peel.part === g.name) lines.push(`The slice's largest peel is here: ${shown(bond.peak_peel.value)} ${stress}, ${mean}, ${from(bond.peak_peel.r)}.`);
    else if (line.peel) { const k = largest(line.peel, (x) => x); lines.push(`Its largest peel: ${shown(line.peel[k])} ${stress}, ${from(line.r[k])}.`); }
  } else {
    const answer = report.lap.answer;
    const k = largest(line.shear, Math.abs);
    const peak = answer && Math.abs(Math.abs(line.shear[k]) - Math.abs(answer.peak_shear.value)) <= 1e-9 * Math.abs(answer.peak_shear.value);
    lines.push(peak ? `The hand calculation's largest shear is here: ${shown(Math.abs(answer!.peak_shear.value))} ${stress}, ${peakPlace(report)}.`
      : `Its largest shear by hand: ${shown(Math.abs(line.shear[k]))} ${stress}, ${from(line.r[k])}.`);
    lines.push("The hand calculation has no peel stress: solve the slice for it.");
  }
  return { title, lines };
}

/** The places the card's numbers come from, marked on the cut along the load: the largest shear and, where the slice is solved, the
 * largest peel, each in the middle of its adhesive's thickness, with its words. */
export function peakSpots(report: RepairReport, values: BondValues | null, slice: SliceReport | null, frame: RepairFrame):
  { key: "shear" | "peel"; at: [number, number, number]; words: string }[] {
  if (!values) return [];
  const stress = unitText(report.units.stress);
  const middle = (name: string) => { const g = report.regions.find((h) => h.kind === "adhesive" && h.name === name); return g ? ((g.z0 + g.z1) / 2) * frame.k : null; };
  if (values.source === "slice" && slice) {
    const out: { key: "shear" | "peel"; at: [number, number, number]; words: string }[] = [];
    const s = slice.bond.peak_shear, p = slice.bond.peak_peel;
    const zs = middle(s.part), zp = middle(p.part);
    if (zs !== null) out.push({ key: "shear", at: [s.r, 0, zs], words: `Peak shear ${shown(Math.abs(s.value))} ${stress}, solved slice` });
    if (zp !== null) out.push({ key: "peel", at: [p.r, 0, zp], words: `Peak peel ${shown(p.value)} ${stress}, solved slice` });
    return out;
  }
  const answer = report.lap.answer;
  if (!answer) return [];
  // the hand calculation's largest shear, at the point of the lap that holds it
  let best: { line: BondLine; k: number } | null = null;
  for (const line of values.lines) line.shear.forEach((v, k) => { if (!best || Math.abs(v) > Math.abs(best.line.shear[best.k])) best = { line, k }; });
  if (!best) return [];
  const { line, k } = best as { line: BondLine; k: number };
  const g = report.regions[line.region];
  return [{ key: "shear", at: [line.r[k], 0, ((g.z0 + g.z1) / 2) * frame.k], words: `Peak shear ${shown(Math.abs(answer.peak_shear.value))} ${stress}, by hand` }];
}

/** A ply at a distance from the repair's middle, as a part and a point of the 3D repair (ADR-0136 amendment): the rectangle of that ply
 * (laminate, patch or cover, by its number) that holds the distance, else the nearest one of that ply, at the middle of its thickness.
 * Null when the repair has no such ply. */
export function plySpot(report: RepairReport, frame: RepairFrame, ply: { kind: RegionKind; ply: number; r: number }): { part: RepairPart; at: [number, number, number] } | null {
  let best: { region: number; gap: number } | null = null;
  for (const [region, g] of report.regions.entries()) {
    if (g.kind !== ply.kind || Number(/\bply (\d+)/.exec(g.name)?.[1]) !== ply.ply) continue;
    const gap = ply.r < g.r0 ? g.r0 - ply.r : ply.r > g.r1 ? ply.r - g.r1 : 0;
    if (!best || gap < best.gap) best = { region, gap };
  }
  if (!best) return null;
  const g = report.regions[best.region];
  return { part: { region: best.region, point: null }, at: [Math.min(Math.max(ply.r, g.r0), g.r1), 0, ((g.z0 + g.z1) / 2) * frame.k] };
}

/** The part and point a peak is at (results plan, slice 5; ADR-0159), so an answer that names it picks it on the model: the solved slice's
 * peak in its own adhesive, at the point of that adhesive's line nearest where the report puts it; the hand calculation's largest shear at
 * the point of the lap that holds it, as `peakSpots` marks it. The peel by hand is none: the hand calculation has no peel. */
export function peakPart(report: RepairReport, values: BondValues | null, slice: SliceReport | null, key: "shear" | "peel"): RepairPart | null {
  if (!values) return null;
  if (values.source === "slice" && slice) {
    const peak = key === "shear" ? slice.bond.peak_shear : slice.bond.peak_peel;
    const region = report.regions.findIndex((g) => g.kind === "adhesive" && g.name === peak.part);
    if (region < 0) return null;
    const line = values.lines.find((l) => l.region === region);
    if (!line) return { region, point: null };
    let k = 0;
    line.r.forEach((r, i) => { if (Math.abs(r - peak.r) < Math.abs(line.r[k] - peak.r)) k = i; });
    return { region, point: k };
  }
  if (key !== "shear") return null;
  let best: { line: BondLine; k: number } | null = null;
  for (const line of values.lines) line.shear.forEach((v, k) => { if (!best || Math.abs(v) > Math.abs(best.line.shear[best.k])) best = { line, k }; });
  if (!best) return null;
  const found = best as { line: BondLine; k: number };
  return { region: found.line.region, point: found.k };
}
