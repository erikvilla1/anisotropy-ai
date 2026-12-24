/** What links a patch repair's numbers to their places on the model (ADR-0227 amendment 4): the solved point nearest the pointer on the
 * graph, the place of a part and a point, the plies as the list beside the model draws them, the answer's rows with the place each one is
 * from, and the labels on the model. Every value and place is the engine's or the solver's; this file picks and words them, and never
 * gives a value between two solved points (ADR-0001). */
import { inSentence, peakPlace, repairRows, shown, unitText, type RepairReport, type SliceReport } from "./repair";
import { peakPart, peakSpots, plySpot, regionTitle, type BondValues, type RepairFrame, type RepairPart } from "./repair-model";
import { byElement, fieldPeak, ofPlies, plyLineOf, resultUnit, RESULT_WORDS, type RepairField, type Result } from "./repair-field";
import { reachOn } from "./cut-face";
import type { ModelMarksDrawn, ModelLabel, Place } from "./model-labels";

export type Shows = Result;

/** The solved point nearest a distance from the repair's middle, of every adhesive's line: where two are as near, as the two ends of the
 * bond that meet at a step's edge, the one with the larger stress. For a ply's result, the station of the ply `region` nearest it. Null where
 * the result has no line. */
export function nearestPoint(values: BondValues | null, r: number, key: Shows, region: number | null = null): RepairPart | null {
  if (ofPlies(key)) {
    const line = region === null ? null : plyLineOf(values, region, key);
    return line && region !== null ? { region, point: line.r.reduce((best, x, k) => (Math.abs(x - r) < Math.abs(line.r[best] - r) ? k : best), 0) } : null;
  }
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
  return (values?.lines.find((l) => l.region === part.region) ?? values?.plies.find((p) => p.region === part.region))?.r[part.point] ?? null;
}

/** Where a part is on the cut along the load: its solved point in the middle of the adhesive's thickness, or the middle of what is seen of a
 * ply, whose outer end may be the panel's. On another cut than the solved one, y = `cut`, no solved point is seen, nor a part it misses. */
export function partPlace(report: RepairReport, frame: RepairFrame, values: BondValues | null, part: RepairPart, cut = 0): Place | null {
  const g = report.regions[part.region];
  if (!g || (cut !== 0 && part.point !== null)) return null;
  const reach = cut === 0 ? [g.r0, Math.min(g.r1, frame.a)] : reachOn(report, g, frame, cut);
  return reach ? [pointR(values, part) ?? (reach[0] + reach[1]) / 2, cut, ((g.z0 + g.z1) / 2) * frame.k] : null;
}

/** A cell of the cut as a part and the point of its line: a ply's station, or the bond's point nearest the cell's middle. */
export function cellPart(values: BondValues | null, field: RepairField, region: number, cell: number): RepairPart {
  const block = field.blocks.find((b) => b.region === region);
  if (!block) return { region, point: null };
  const k = cell % block.columns, line = values?.lines.find((l) => l.region === region), at = (block.r[k] + block.r[k + 1]) / 2;
  const point = line ? (block.solved ? line.r.reduce((best, r, i) => (Math.abs(r - at) < Math.abs(line.r[best] - at) ? i : best), 0) : k) : values?.plies.some((p) => p.region === region) ? k : null;
  return { region, point, ...(block.solved ? { cell } : {}) };
}

/** A solved point's own value of the result shown and its distance from the middle, as the page writes them; null for a part with none picked,
 * and for one that has no value of that result there. */
export function pointWords(report: RepairReport, values: BondValues | null, part: RepairPart | null, key: Shows): { value: string; from: string } | null {
  const r = pointR(values, part);
  if (!part || part.point === null || r === null) return null;
  const bond = values?.lines.find((l) => l.region === part.region), v = ofPlies(key) ? plyLineOf(values, part.region, key)?.v[part.point] : (key === "peel" ? bond?.peel : bond?.shear)?.[part.point];
  return v === undefined ? null : { value: `${shown(v)} ${resultUnit(report, key)}`, from: `${shown(r)} ${unitText(report.units.length)}` };
}

/** A part's name in the middle of a line, without its article. */
const partName = (name: string) => inSentence(name).replace(/^the /, "");

/** What the pointer is on: the element's own value on the solved mesh, else the solved point's, and where it is, with the point's mean
 * through its part where that is another number; or the part's name where nothing is worked. */
export function hoverWords(report: RepairReport, values: BondValues | null, part: RepairPart, key: Shows, field: RepairField | null = null): { head: string; note?: string } {
  const title = regionTitle(report.regions[part.region]), point = pointWords(report, values, part, key), unit = resultUnit(report, key), length = unitText(report.units.length);
  const block = part.cell === undefined ? null : field?.blocks.find((b) => b.region === part.region), own = block?.solved && part.cell !== undefined ? block.values?.[part.cell] : undefined;
  if (own !== undefined && block && part.cell !== undefined) {
    const k = part.cell % block.columns, mean = byElement(key) && point && block.z.length > 2 ? `; mean through it ${point.value}` : "";
    return { head: `${RESULT_WORDS[key]} ${shown(own)} ${unit}`, note: `${shown((block.r[k] + block.r[k + 1]) / 2)} ${length} from the middle, ${partName(title)}${mean}` };
  }
  return point ? { head: `${RESULT_WORDS[key]} ${point.value}`, note: `${point.from} from the middle, ${partName(title)}` } : { head: title };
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
    ...(slice.first_ply && first ? [{ is: "First ply at a strength", value: `${shown(slice.first_ply.load)} ${unitText(slice.units.force)}`, part: first.part, ...(values?.plies.some((p) => p.used) ? { shows: "used" as const } : {}) }] : []),
    ...hand.map((row): LinkedRow => ({ ...row, part: null })),
  ];
}

/** What stands on the model: the peak of the result shown (none where only the parts are), the first ply to reach a strength, the load and what holds the slice. A label's
 * value or condition is the report's; a slice that is not solved has no support to show, as the hand calculation has none. */
export function repairMarks(report: RepairReport, values: BondValues | null, slice: SliceReport | null, frame: RepairFrame, key: Shows | null, picked: Place | null, cut = 0): ModelMarksDrawn {
  const { a, b, k } = frame, length = unitText(report.units.length), force = unitText(report.units.force);
  const z0 = Math.min(...report.regions.map((g) => g.z0)) * k, body = report.regions.filter((g) => g.kind === "parent"), z1 = Math.max(...body.map((g) => g.z1)) * k, mid = (z0 + z1) / 2;
  const open = body.reduce((low, g) => (g.z0 < low.z0 ? g : low), body[0]).r0; // where a hole goes through, nothing is under its middle
  const labels: ModelLabel[] = [], peak = cut === 0 && key ? fieldPeak(report, values, slice, frame, key, ofPlies(key) ? null : peakPart(report, values, slice, key)) : null;
  if (peak) {
    const p = slice && key && !ofPlies(key) ? (key === "peel" ? slice.bond.peak_peel : slice.bond.peak_shear) : null;
    labels.push({ id: "peak", at: peak.at, head: peak.words, note: p ? `${shown(p.r)} ${length} from the middle, ${partName(p.part)}` : peak.note ?? peakPlace(report).replace(/^./, (c) => c.toUpperCase()), lead: true, part: peak.part.region, tone: "peak", testId: `repair-spot-${key}` });
  }
  const first = cut === 0 && key !== "used" ? firstPly(report, slice, frame) : null; // the most of a strength used is that ply's own label
  if (first && slice?.first_ply) labels.push({ id: "ply", at: first.at, head: `First ply at a strength, ${shown(slice.first_ply.load)} ${force}`, note: `${regionTitle(report.regions[first.part.region])}${slice.first_ply.mode ? `, ${slice.first_ply.mode}` : ""}`, lead: true, part: first.part.region, tone: "ply", testId: "repair-spot-ply" });
  const load = values?.load ?? report.lap.load, arrows: ModelMarksDrawn["arrows"] = [];
  if (load) {
    const out = load > 0 ? 1 : -1, deep = b - cut; // both ends stand from the cut to the far side: what is in front of it is taken away
    for (const y of [0.1, 0.5, 0.9]) for (const end of [1, -1] as const) arrows.push({ at: [end * a, cut + y * deep, mid], way: [end * out, 0, 0] });
    labels.push({ id: "load", at: [a, cut + 0.1 * deep, z0], head: `${shown(Math.abs(load))} ${force}${load < 0 ? ", pressed" : ""}`, tone: "load", testId: "repair-label-load" });
  }
  const held: Place[] = [];
  if (slice) {
    const ends = slice.model.hold === "ends";
    if (ends) for (const x of [a, -a]) for (const y of [cut, b]) held.push([x, y, z0]);
    else for (let i = 0; i <= 8; i++) { const x = open + ((a - open) * i) / 8; held.push([x, cut, z0]); if (x > 0) held.push([-x, cut, z0]); }
    labels.push({ id: "held", at: ends ? [a, cut, z0] : [-(open + (a - open) * 0.6), cut, z0], head: ends ? "Gripped at its ends" : "Held flat below", tone: "held", testId: "repair-label-held" });
  }
  // the repair's own part of the cut is what is read: a label stands clear of it where there is room
  const edge = Math.max(0, ...report.regions.filter((g) => g.kind !== "parent").map((g) => g.r1)), top = Math.max(...report.regions.map((g) => g.z1)) * k;
  const keep = !key || !values || !edge ? [] : Array.from({ length: 17 }, (_, i) => { const x = edge * (i / 8 - 1); return { low: [x, cut, z0] as const, high: [x, cut, top] as const }; });
  return { labels, arrows, held, picked, keep };
}
