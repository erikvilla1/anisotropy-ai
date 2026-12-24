/** What links a bonded joint's numbers to their places (ADR-0227 amendment 4), as `repair-links.ts` does for a patch: the solved column of
 * bricks or the hand calculation's own point nearest the pointer, where it is on the solid model, and the labels on it. Every value is the
 * solver's or the engine's; this file picks and words them, and gives none between two points (ADR-0001). */
import type { JointCheck } from "./joint";
import { solidMarks, type JointSolidView, type SolidDisplay, type SolidPlacing } from "./joint-solid";
import type { ModelLabel, ModelMarksDrawn, Place } from "./model-labels";
import { shown, unitText } from "./repair";

/** A place along the bond, `x` from its start in the joint's unit of length: always a point the answer holds. */
export type JointPlace = { x: number };

/** The point of a line nearest a distance along the bond; of two as near, the one with the larger value. Null for a line with none. */
export function nearestOn<P extends { x: number }>(points: readonly P[], x: number, size: (p: P) => number): P | null {
  let best: P | null = null;
  for (const p of points) {
    const gap = Math.abs(p.x - x), held: number = best ? Math.abs(best.x - x) : Infinity;
    if (gap < held - 1e-9 || (gap <= held + 1e-9 && best && Math.abs(size(p)) > Math.abs(size(best)))) best = p;
  }
  return best;
}

type Report = JointCheck["report"];
type Column = NonNullable<Report["solid"]>["along"][number];

/** The solid model's column of adhesive bricks nearest a distance along the bond. */
export const nearestColumn = (report: Report, x: number): Column | null => nearestOn(report.solid?.along ?? [], x, (p) => p.shear);

/** The column with the largest of what is shown: the shear either way, or the peel that pulls the bond apart; none for what the report
 * gives no mean of. */
export function largestColumn(report: Report, display: SolidDisplay): Column | null {
  const along = report.solid?.along ?? [];
  if (!along.length || (display !== "shear" && display !== "peel")) return null;
  return along.reduce((best, p) => (display === "peel" ? p.peel > best.peel : Math.abs(p.shear) > Math.abs(best.shear)) ? p : best);
}

/** Where a column is on the model as it is drawn: on the near side, in the middle of the adhesive's thickness, `k` the times the thickness is drawn. */
export function columnPlace(view: JointSolidView, place: SolidPlacing, k: number, x: number): Place | null {
  const glue = view.parts.find((p) => p.region === "adhesive");
  if (!glue) return null;
  let low = Infinity, high = -Infinity;
  for (let c = 0; c < glue.cells.length; c += 3) {
    const i = glue.cells[c];
    if (x < view.xs[i] - 1e-6 || x > view.xs[i + 1] + 1e-6) continue;
    low = Math.min(low, view.zs[glue.cells[c + 2]]); high = Math.max(high, view.zs[glue.cells[c + 2] + 1]);
  }
  if (!(high > low)) return null;
  // opened, the adhesive is drawn thicker about its own middle and lifted halfway to the part over it, as the skins are placed
  return [x, view.ys[0], ((low + high) / 2 + place.lift / 2) * k];
}

/** A column's own values in words, for the model and the graph alike. */
export function columnWords(report: Report, column: Column): { head: string; note: string; line: string } {
  const stress = unitText(report.units.stress), length = unitText(report.units.length);
  return { head: `Shear ${shown(Math.abs(column.shear))} ${stress}`, note: `${shown(column.x)} ${length} along the bond, peel ${shown(column.peel)} ${stress}`,
    line: `${shown(column.x)} ${length}: shear ${shown(Math.abs(column.shear))} ${stress}, 3D model` };
}

/** What stands on the solid model: the largest of the stress shown, the load and what holds it, each a value or condition of the report. */
export function jointMarks(view: JointSolidView, report: Report, place: SolidPlacing, k: number, display: SolidDisplay, shows: { load: boolean; supports: boolean }, picked: JointPlace | null): ModelMarksDrawn {
  const at = (p: readonly [number, number, number]): Place => [p[0], p[1], p[2] * k], set = solidMarks(view, place), labels: ModelLabel[] = [];
  const stress = unitText(report.units.stress), most = largestColumn(report, display), spot = most && columnPlace(view, place, k, most.x);
  if (most && spot) labels.push({ id: "peak", at: spot, head: `Largest ${display} ${shown(display === "peel" ? most.peel : Math.abs(most.shear))} ${stress}`, note: `${shown(most.x)} ${unitText(report.units.length)} along the bond, mean through it and across`, lead: true, tone: "peak", testId: "joint-spot-peak" });
  if (shows.load && set.pulled.length) labels.push({ id: "load", at: at(set.pulled[0]), head: `${shown(Math.abs(report.load))} ${unitText(report.units.force)}`, tone: "load", testId: "joint-label-load" });
  if (shows.supports && set.held.length) labels.push({ id: "held", at: at(set.held[0]), head: "Held here", tone: "held", testId: "joint-label-held" });
  const mark = picked && columnPlace(view, place, k, picked.x);
  return { labels, arrows: [], held: [], picked: mark }; // the pull's arrows and the holds stand in the scene itself, each turned the way it acts
}
