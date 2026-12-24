/** How the repair's model is taken apart and cut on the screen (ADR-0158 amendment 2): how far each part is lifted, and the places the cut
 * may stand. Nothing here is a result: the repair keeps every size it has. */
import { shown, unitText, type RepairRegion, type RepairReport } from "./repair";
import type { RepairFrame } from "./repair-model";

/** How far each part goes up when the repair is pulled apart, in the order the parts are stacked: the laminate stays, and what lies lowest on
 * it goes up least. The adhesive of one step goes up as one, its ledge and its cut face. Each stands clear of the one under it, and a repair
 * of many plies stays within a view of it. */
export function liftsOf(report: RepairReport, frame: RepairFrame): number[] {
  const group = (g: RepairRegion, region: number) => (g.kind === "adhesive" || g.kind === "resin" ? `${g.kind}|${g.step}` : String(region));
  const low = new Map<string, number>();
  report.regions.forEach((g, region) => { if (g.kind !== "parent") low.set(group(g, region), Math.min(low.get(group(g, region)) ?? Infinity, g.z0)); });
  const order = [...low].sort((a, b) => a[1] - b[1]).map(([key]) => key), edge = Math.max(0, ...report.regions.filter((g) => g.kind !== "parent").map((g) => g.r1));
  const each = order.length ? Math.min(0.12 * edge, (1.6 * edge) / order.length) : 0;
  return report.regions.map((g, region) => (g.kind === "parent" ? 0 : each * (order.indexOf(group(g, region)) + 1)));
}

/** The places the cut may stand, from the panel's own front edge, where nothing is cut, to near its far one. The middle, where the slice is
 * solved, is one of them. */
export const cutSpan = (frame: RepairFrame) => ({ min: -frame.b, max: 0.9 * frame.b, step: frame.b / 40 });
/** A place of the slider as the plane of the cut: exactly the middle where it stands there, and just in front of the panel where nothing is
 * cut. */
export function cutAt(frame: RepairFrame, value: number): number {
  const { step } = cutSpan(frame), n = Math.round(value / step);
  return n === 0 ? 0 : n <= -40 ? -1.001 * frame.b : n * step;
}
export const isWhole = (frame: RepairFrame, cut: number): boolean => cut <= -frame.b;
/** Where the cut is, in the page's words. */
export function cutWords(report: RepairReport, frame: RepairFrame, cut: number, solved: boolean): string {
  if (isWhole(frame, cut)) return "Whole panel";
  return cut === 0 ? (solved ? "Middle, solved here" : "Through the middle") : `${shown(Math.abs(cut), 3)} ${unitText(report.units.length)} off the middle`;
}
/** The legend of a cut that is not the solved one. */
export const offCutNotes = (frame: RepairFrame, solved: boolean): string[] => [
  solved ? "Only the cut through the middle is solved. Move the cut back to it to see the values." : "The values are on the cut through the middle. Move the cut back to it to see them.",
  frame.k === 1 ? "True thickness." : `Thickness drawn ${frame.k} times.`];
