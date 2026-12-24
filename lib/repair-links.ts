/** What links a patch repair's numbers to their places on the model (ADR-0227 amendment 4): the solved point nearest the pointer on the
 * graph, the place of a part and a point, the plies as the list beside the model draws them, the answer's rows with the place each one is
 * from, and the labels on the model. Every value and place is the engine's or the solver's; this file picks and words them, and never
 * gives a value between two solved points (ADR-0001). */
import { inSentence, peakPlace, repairRows, shown, unitText, type RepairReport, type SliceReport } from "./repair";
import { peakPart, peakSpots, plySpot, regionTitle, type BondValues, type RepairFrame, type RepairPart } from "./repair-model";
import type { ModelMarksDrawn, ModelLabel, Place } from "./model-labels";

export type Shows = "shear" | "peel";

/** The solved point nearest a distance from the repair's middle, of every adhesive's line: where two are as near, as the two ends of the
 * bond that meet at a step's edge, the one with the larger stress. Null where the result has no line. */
export function nearestPoint(values: BondValues | null, r: number, key: Shows): RepairPart | null {
  let best: { part: RepairPart; gap: number; size: number } | null = null;
  for (const line of values?.lines ?? []) {
    const v = key === "peel" ? line.peel : line.shear;
    if (!v || line.r.length < 2) continue; // a cut face solved as bonded has one value for the face, not a point along the bond
    line.r.forEach((x, point) => {
      const gap = Math.abs(x - r), size = Math.abs(v[point]);
      if (!best || gap < best.gap - 1e-9 || (gap <= best.gap + 1e-9 && size > best.size)) best = { part: { region: line.region, point }, gap, size };
    });
  }
  return best ? (best as { part: RepairPart }).part : null;
}

/** The distance from the repair's middle of a part's solved point; null for a part with none picked. */
export function pointR(values: BondValues | null, part: RepairPart | null): number | null {
  if (!part || part.point === null) return null;
  return values?.lines.find((l) => l.region === part.region)?.r[part.point] ?? null;
}

/** Where a part is on the cut along the load: its solved point in the middle of the adhesive's thickness, or the middle of what is seen of a
 * ply, whose outer end may be the panel's. */
export function partPlace(report: RepairReport, frame: RepairFrame, values: BondValues | null, part: RepairPart): Place | null {
  const g = report.regions[part.region];
  if (!g) return null;
  return [pointR(values, part) ?? (g.r0 + Math.min(g.r1, frame.a)) / 2, 0, ((g.z0 + g.z1) / 2) * frame.k];
}

/** A solved point's own value of the result shown and its distance from the middle, as the page writes them; null for a part with none picked. */
export function pointWords(report: RepairReport, values: BondValues | null, part: RepairPart | null, key: Shows): { value: string; from: string } | null {
  const r = pointR(values, part), line = values?.lines.find((l) => l.region === part?.region);
  if (!part || part.point === null || r === null || !line) return null;
  const v = (key === "peel" && line.peel ? line.peel : line.shear)[part.point];
  return { value: `${shown(v)} ${unitText(report.units.stress)}`, from: `${shown(r)} ${unitText(report.units.length)}` };
}

/** A part's name in the middle of a line, without its article. */
const partName = (name: string) => inSentence(name).replace(/^the /, "");

/** What the pointer is on: the solved point's value and where it is, or the ply's name. */
export function hoverWords(report: RepairReport, values: BondValues | null, part: RepairPart, key: Shows): { head: string; note?: string } {
  const title = regionTitle(report.regions[part.region]), point = pointWords(report, values, part, key);
  return point ? { head: `${key === "peel" ? "Peel" : "Shear"} ${point.value}`, note: `${point.from} from the middle, ${partName(title)}` } : { head: title };
}

/** One ply of the list beside the model: its short name and angle, and how far it reaches along the load, from `from` to `to` as parts of
 * the length the list draws from the repair's middle. */
export type PlyRow = { region: number; name: string; title: string; angle: number | null; kind: "cover" | "patch" | "parent" | "resin"; from: number; to: number };
const NAMES = { cover: "Cover", patch: "Patch", parent: "Ply", resin: "Resin" } as const;

/** The plies from the top down, the repair's and then the laminate's, which the bond lies between. */
export function plyRows(report: RepairReport): { repair: PlyRow[]; laminate: PlyRow[] } {
  const edge = Math.max(0, ...report.regions.filter((g) => g.kind !== "parent").map((g) => g.r1)), reach = edge ? edge * 1.2 : Math.max(...report.regions.map((g) => g.r1));
  const row = (kind: PlyRow["kind"]) => report.regions.flatMap((g, region): (PlyRow & { z: number })[] => g.kind !== kind ? [] : [{
    region, name: [NAMES[kind], kind === "resin" ? null : /\bply (\d+)/.exec(g.name)?.[1]].filter(Boolean).join(" "), title: regionTitle(g), angle: g.angle, kind,
    from: Math.min(g.r0, reach) / reach, to: Math.min(g.r1, reach) / reach, z: (g.z0 + g.z1) / 2 }]).sort((a, b) => b.z - a.z);
  return { repair: [...row("cover"), ...row("patch"), ...row("resin")], laminate: row("parent") };
}

/** The first ply to reach a strength in the solved slice, as a part and a place; null where none is checked. */
export function firstPly(report: RepairReport, slice: SliceReport | null, frame: RepairFrame): { part: RepairPart; at: Place } | null {
  const first = slice?.first_ply;
  if (!first) return null;
  const region = report.regions.findIndex((g) => g.name === first.name);
  if (region < 0) return null;
  const g = report.regions[region], ply = Number(/\bply (\d+)/.exec(g.name)?.[1]);
  const spot = first.r !== null && Number.isFinite(ply) ? plySpot(report, frame, { kind: g.kind, ply, r: first.r }) : null;
  const at = spot?.at ?? partPlace(report, frame, null, { region, point: null });
  return at ? { part: spot?.part ?? { region, point: null }, at } : null;
}

/** The answer's rows with the place on the model each value is from: with a solved slice its two peaks and the first ply to reach a strength,
 * and the hand calculation's peak beside them; with none, the hand calculation's. */
export type LinkedRow = { is: string; value: string; part: RepairPart | null; shows?: Shows };
export function linkedRows(report: RepairReport, values: BondValues | null, slice: SliceReport | null, frame: RepairFrame): LinkedRow[] {
  if (!slice) return repairRows(report, null, false).map((row, k) => ({ ...row, part: k === 0 ? peakPart(report, values, null, "shear") : null, ...(k === 0 ? { shows: "shear" as const } : {}) }));
  const rows = repairRows(report, slice, false), solved = rows.filter((row) => row.is.includes("solved slice")), hand = rows.filter((row) => row.is.includes("by hand"));
  const first = firstPly(report, slice, frame);
  return [
    ...solved.map((row): LinkedRow => { const shows: Shows = row.is.includes("peel") ? "peel" : "shear"; return { ...row, part: peakPart(report, values, slice, shows), shows }; }),
    ...(slice.first_ply && first ? [{ is: "First ply at a strength", value: `${shown(slice.first_ply.load)} ${unitText(slice.units.force)}`, part: first.part }] : []),
    ...hand.map((row): LinkedRow => ({ ...row, part: null })),
  ];
}

/** What stands on the model: the peak of the result shown, the first ply to reach a strength, the load and what holds the slice. A label's
 * value or condition is the report's; a slice that is not solved has no support to show, as the hand calculation has none. */
export function repairMarks(report: RepairReport, values: BondValues | null, slice: SliceReport | null, frame: RepairFrame, key: Shows, picked: Place | null): ModelMarksDrawn {
  const { a, b, k } = frame, length = unitText(report.units.length), force = unitText(report.units.force);
  const z0 = Math.min(...report.regions.map((g) => g.z0)) * k, body = report.regions.filter((g) => g.kind === "parent"), z1 = Math.max(...body.map((g) => g.z1)) * k, mid = (z0 + z1) / 2;
  const open = body.reduce((low, g) => (g.z0 < low.z0 ? g : low), body[0]).r0; // where a hole goes through, nothing is under its middle
  const labels: ModelLabel[] = [], peak = peakSpots(report, values, slice, frame).find((s) => s.key === key);
  if (peak) {
    const p = slice ? (key === "peel" ? slice.bond.peak_peel : slice.bond.peak_shear) : null;
    labels.push({ id: "peak", at: peak.at, head: peak.words, note: p ? `${shown(p.r)} ${length} from the middle, ${partName(p.part)}` : peakPlace(report).replace(/^./, (c) => c.toUpperCase()), lead: true, tone: "peak", testId: `repair-spot-${key}` });
  }
  const first = firstPly(report, slice, frame);
  if (first && slice?.first_ply) labels.push({ id: "ply", at: first.at, head: `First ply at a strength, ${shown(slice.first_ply.load)} ${force}`, note: `${regionTitle(report.regions[first.part.region])}${slice.first_ply.mode ? `, ${slice.first_ply.mode}` : ""}`, lead: true, tone: "ply", testId: "repair-spot-ply" });
  const load = values?.load ?? report.lap.load, arrows: ModelMarksDrawn["arrows"] = [];
  if (load) {
    const out = load > 0 ? 1 : -1;
    // the quarter in front of the cut is taken away, so the end at +a stands from the cut to the far side only
    for (const y of [0.12, 0.5, 0.88]) arrows.push({ at: [a, y * b, mid], way: [out, 0, 0] });
    for (const y of [-0.75, 0, 0.75]) arrows.push({ at: [-a, y * b, mid], way: [-out, 0, 0] });
    labels.push({ id: "load", at: [a, 0.12 * b, z0], head: `${shown(Math.abs(load))} ${force}${load < 0 ? ", pressed" : ""}`, tone: "load", testId: "repair-label-load" });
  }
  const held: Place[] = [];
  if (slice) {
    const ends = slice.model.hold === "ends";
    if (ends) held.push([a, 0, z0], [-a, -b, z0], [-a, b, z0]);
    else for (let i = 0; i <= 8; i++) held.push([open + ((a - open) * i) / 8, 0, z0]);
    labels.push({ id: "held", at: ends ? [a, 0, z0] : [open + (a - open) * 0.3, 0, z0], head: ends ? "Gripped at its ends" : "Held flat below", tone: "held", testId: "repair-label-held" });
  }
  return { labels, arrows, held, picked };
}
