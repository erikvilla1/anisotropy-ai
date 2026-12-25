/** What the patch repair's model colours on its cut along the load (ADR-0158 amendment 1): the solved mesh, one value for each element, or,
 * where the slice is not solved, the hand calculation's shear along the bond. Every value is the solver's or the engine's as the report
 * gives it (ADR-0132 amendment 4); this file picks which are drawn, finds the largest of them and words them. It works out none. */
import { shown, unitText, type RepairReport, type SliceReport } from "./repair";
import { bandEdges, peakSpots, regionTitle, type BondValues, type PlyLine, type RepairFrame, type RepairPart } from "./repair-model";

/** The results the model can show, in the order its menu lists them. */
export type Result = "shear" | "peel" | "load" | "fibres" | "used";
export const RESULTS: readonly Result[] = ["shear", "peel", "load", "fibres", "used"];
export const RESULT_WORDS: Record<Result, string> = { shear: "Shear stress", peel: "Peel stress", load: "Stress along the load", fibres: "Stress along the fibres", used: "Strength used" };
/** Whether a result is a ply's, one value for each of its stations, or the bond's and every element's. */
export const ofPlies = (result: Result): result is "load" | "fibres" | "used" => result !== "shear" && result !== "peel";
/** Whether a result is an element's own value, or a ply's mean through its thickness at each station. */
export const byElement = (result: Result): boolean => result !== "fibres" && result !== "used";

/** Why a result cannot be shown for the repair as it is worked; null where it can. */
export function resultGap(result: Result, values: BondValues | null): string | null {
  if (!values) return "No load is stated, so nothing is worked";
  if (result === "shear") return null;
  if (values.source === "hand") return result === "peel" ? "The hand calculation has no peel: solve the slice for it" : "The hand calculation takes the plies together: solve the slice for it";
  if (result === "peel") return null;
  if (!values.elements || !values.plies.length) return "This slice was solved before its plies were kept: solve it again";
  if (result === "used" && !values.plies.some((p) => p.used)) return "The materials state no strengths";
  return null;
}

/** One part's values on the cut, a block of cells: `columns` along the load between the lines `r`, from the middle outward, and one layer
 * after another between the lines `z`. `values` is null where the part is solved but has none of the result shown; `solved`, that the cells
 * are the solved mesh's own elements. */
export type FieldBlock = { region: number; r: number[]; z: number[]; columns: number; values: number[] | null; solved: boolean };
export type RepairField = { result: Result; unit: string; low: number; high: number; blocks: FieldBlock[] };

const plyValues = (ply: PlyLine, result: "load" | "fibres" | "used"): number[] | null => (result === "load" ? ply.load : result === "fibres" ? ply.stress : ply.used?.map((v) => 100 * v) ?? null);
/** A ply's values of a result at its stations; null where it has none. */
export const plyLineOf = (values: BondValues | null, region: number, result: Result): { r: number[]; v: number[] } | null => {
  const ply = ofPlies(result) ? values?.plies.find((p) => p.region === region) : undefined, v = ply && ofPlies(result) ? plyValues(ply, result) : null;
  return ply && v ? { r: ply.r, v } : null;
};

/** The unit a result is written in. */
export const resultUnit = (report: RepairReport, result: Result): string => (result === "used" ? "%" : unitText(report.units.stress));

/** What the cut shows of a result: the solved mesh, or the bond's bands where no mesh is kept or none is solved. `bondOnly` leaves the
 * plies plain in the bond's own two results. Null where nothing is worked. */
export function repairField(report: RepairReport, values: BondValues | null, frame: RepairFrame, result: Result, bondOnly = false): RepairField | null {
  if (!values) return null;
  const blocks: FieldBlock[] = [], mesh = values.elements;
  if (mesh) {
    for (const part of mesh.parts) {
      const region = report.regions.findIndex((g) => g.name === part.name);
      if (region < 0) continue;
      const bond = report.regions[region].kind === "adhesive", layers = part.along.length / part.columns, own = { load: part.along, shear: part.shear, peel: part.through };
      let found: number[] | null = null;
      if (byElement(result)) found = !bondOnly || bond || ofPlies(result) ? own[result as "load" | "shear" | "peel"] : null;
      else { const line = plyLineOf(values, region, result); if (line) found = part.along.map((_, i) => line.v[i % part.columns]); }
      if (found && result === "shear") found = found.map(Math.abs); // its size: its sign is the direction along the load
      blocks.push({ region, r: mesh.r.slice(part.column, part.column + part.columns + 1), z: mesh.z.slice(part.layer, part.layer + layers + 1), columns: part.columns, values: found, solved: true });
    }
  } else {
    for (const line of values.lines) {
      const g = report.regions[line.region], v = result === "peel" ? line.peel : line.shear;
      blocks.push({ region: line.region, r: bandEdges(line.r, g.r0, Math.min(g.r1, frame.a)), z: [g.z0, g.z1], columns: line.r.length, values: v && (result === "shear" ? v.map(Math.abs) : v), solved: false });
    }
  }
  let low = Infinity, high = -Infinity;
  for (const block of blocks) for (const v of block.values ?? []) { if (v < low) low = v; if (v > high) high = v; }
  return low <= high ? { result, unit: resultUnit(report, result), low, high, blocks } : null;
}

/** The legend's thirteen values, highest first: the edges of its twelve even bands from the lowest value drawn to the highest. */
export function fieldTicks(field: Pick<RepairField, "low" | "high">): string[] {
  const values = Array.from({ length: 13 }, (_, i) => field.high - (i * (field.high - field.low)) / 12);
  const small = 5e-4 * Math.max(Math.abs(field.low), Math.abs(field.high));
  return values.map((v) => shown(Math.abs(v) < small ? 0 : v, 3)); // a band's edge a rounding from none is written as none
}
/** Which of the twelve bands holds a value, as the model's colours take it. */
export const fieldBand = (value: number, field: Pick<RepairField, "low" | "high">): number => Math.max(0, Math.min(11, Math.floor((12 * (value - field.low)) / (field.high - field.low || 1))));

/** Where a result is largest, as the report has it: the bond's own peak for its shear and peel (a mean over a stated length), the element
 * with the largest stress along the load, or the ply and station with the largest stress along its fibres or the most of its strength
 * used. */
export type FieldPeak = { part: RepairPart; at: [number, number, number]; r: number; value: number; words: string; note: string | null };
export function fieldPeak(report: RepairReport, values: BondValues | null, slice: SliceReport | null, frame: RepairFrame, result: Result, bondPeak: RepairPart | null): FieldPeak | null {
  if (!values || resultGap(result, values)) return null;
  const length = unitText(report.units.length), unit = resultUnit(report, result), place = (r: number, region: number) => `${shown(r)} ${length} from the middle, ${regionTitle(report.regions[region]).replace(/^./, (c) => c.toLowerCase())}`;
  if (!ofPlies(result)) {
    const spot = peakSpots(report, values, slice, frame).find((s) => s.key === result), peak = slice ? (result === "peel" ? slice.bond.peak_peel : slice.bond.peak_shear) : null;
    return spot && bondPeak ? { part: bondPeak, at: spot.at, r: spot.at[0], value: peak?.value ?? report.lap.answer?.peak_shear.value ?? 0, words: spot.words, note: peak ? place(peak.r, bondPeak.region) : null } : null;
  }
  let best: { region: number; k: number; r: number; z: number; v: number } | null = null;
  const take = (region: number, k: number, r: number, z: number, v: number) => { if (!best || Math.abs(v) > Math.abs(best.v)) best = { region, k, r, z, v }; };
  if (result === "load" && values.elements) {
    for (const block of repairField(report, values, frame, "load")?.blocks ?? []) block.values?.forEach((v, i) => {
      const k = i % block.columns, layer = Math.floor(i / block.columns);
      take(block.region, k, (block.r[k] + block.r[k + 1]) / 2, (block.z[layer] + block.z[layer + 1]) / 2, v);
    });
  } else for (const ply of values.plies) plyValues(ply, result)?.forEach((v, k) => { const g = report.regions[ply.region]; take(ply.region, k, ply.r[k], (g.z0 + g.z1) / 2, v); });
  if (!best) return null;
  const { region, k, r, z, v } = best as { region: number; k: number; r: number; z: number; v: number };
  const point = values.plies.some((p) => p.region === region) ? k : null;
  return { part: { region, point }, at: [r, 0, z * frame.k], r, value: v, note: place(r, region),
    words: result === "used" ? `Most strength used, ${shown(v)} %` : result === "fibres" ? `Largest along the fibres, ${shown(v)} ${unit}` : `Largest along the load, ${shown(v)} ${unit}` };
}

/** The legend's words: what is shown and in what unit, the load and what worked it, and what its colours are. */
export function fieldWords(report: RepairReport, values: BondValues | null, slice: SliceReport | null, field: RepairField | null, frame: RepairFrame, result: Result): { title: string; from: string; note: string[] } {
  const drawn = frame.k === 1 ? "True thickness." : `Thickness drawn ${frame.k} times.`;
  if (!values || !field) return { title: "The bond is not worked", from: "", note: ["No load is stated.", drawn] };
  const force = unitText(report.units.force), note: string[] = [];
  if (!values.elements) note.push(values.source === "hand" ? "Color on the bond only: by hand, nothing else is worked." : "Solve the slice again to see its elements and its plies.");
  else note.push(byElement(result) ? "One color for each element." : "One color for each station of a ply, the mean through it.", "Only this cut is solved, so the rest is plain.");
  if (slice && values.elements && !ofPlies(result)) {
    const peak = Math.abs((result === "peel" ? slice.bond.peak_peel : slice.bond.peak_shear).value);
    if (field.high > peak * 1.005) note.push(`The label is a mean over ${shown(slice.bond.mean_over, 3)} ${unitText(report.units.length)} of bond. A single element reads up to ${shown(field.high, 3)}.`);
  }
  if (result === "used") note.push("At 100 % a ply reaches a strength.");
  if (result === "peel") note.push("Tension pulls the patch off.");
  return { title: `${RESULT_WORDS[result]}, ${field.unit}`, from: `${shown(values.load)} ${force}, ${values.source !== "slice" ? "by hand" : slice?.scaled_from === undefined ? "solved slice" : `from the slice solved at ${shown(slice.scaled_from)}`}`, note: [...note, drawn] };
}
