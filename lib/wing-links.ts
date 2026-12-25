/** What links a wing's numbers to their places (ADR-0227 amendment 4), as `repair-links.ts` does for a patch: the hand calculation's station
 * nearest the pointer, its words, and the labels over the model. Every value is the engine's; none is given between two stations (ADR-0001). */
import type { ModelLabel, ModelMarksDrawn, Place } from "./model-labels";
import { CHECK_NAMES, CHECK_WORDS, shown, unitText, type WingReport, type WingViews } from "./wing";
import { checkSpot, deformed, drawnMargin, governingSpot, MEMBER_WORDS, spanPlace, type WingPart, type WingShape } from "./wing-model";

/** A place of a wing the page points at: one of its parts, or a station along its span picked on the graph. */
export type WingPlace = WingPart | { kind: "station"; station: number };

/** The station a place is at, where it is at one. */
export const stationOf = (place: WingPlace | null | undefined): number | null => (place?.kind === "member" || place?.kind === "station" ? place.station : null);

const upper = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** The lowest of the checks' margins a case has at a station, and which check it is. */
export function lowestAt(views: WingViews, index: number, station: number): { margin: number; check: typeof CHECK_NAMES[number] } | null {
  let best: { margin: number; check: typeof CHECK_NAMES[number] } | null = null;
  for (const check of CHECK_NAMES) {
    const margin = views.cases[index]?.margins[check][station];
    if (typeof margin === "number" && (!best || margin < best.margin)) best = { margin, check };
  }
  return best;
}

/** What the pointer is on, in words: a wall's own lowest margin at the station, or for a station of the graph the shown case's. */
export function wingHover(report: WingReport, views: WingViews, index: number, place: WingPlace): { head: string; note: string } | null {
  const station = stationOf(place);
  if (station === null) return null;
  const where = spanPlace(views, views.stations[station], report.units);
  if (place.kind === "member") {
    const margin = views.members?.find((m) => m.name === place.name)?.margin[station] ?? null;
    return { head: margin === null ? "No case loads it" : `Margin ${drawnMargin(margin)}`, note: `${MEMBER_WORDS[place.name]}, ${where}` };
  }
  const low = lowestAt(views, index, station);
  return low ? { head: `Margin ${drawnMargin(low.margin)}`, note: `${CHECK_WORDS[low.check]}, ${where}` } : null;
}

/** The graph's own words at a station: the shown case's lowest margin there. */
export function stationSaid(report: WingReport, views: WingViews, index: number, station: number): string {
  const low = lowestAt(views, index, station), where = upper(spanPlace(views, views.stations[station], report.units));
  return low ? `${where}: lowest ${drawnMargin(low.margin)}, ${CHECK_WORDS[low.check].toLowerCase()}` : `${where}: no margin in this case`;
}

/** Where a place is on the wing as it is drawn: a wall at its station, or the upper skin over the box at a station of the graph. */
export function wingSpot(views: WingViews, shape: WingShape | null, place: WingPlace): Place | null {
  const station = stationOf(place);
  if (station === null) return null;
  const [x, y, z] = checkSpot(views, place.kind === "member" ? place.name : "upper skin", views.stations[station], null);
  return deformed(views, shape, x, y, z);
}

/** What stands on the wing: the verdict's lowest margin, the case shown with the way it lifts, and the root that is held with the shear and
 * the moment the case puts on it. */
export function wingMarks(report: WingReport, views: WingViews, shape: WingShape | null, index: number, proposed: { at: Place; words: string } | null, picked: Place | null): ModelMarksDrawn {
  const labels: ModelLabel[] = [], spot = governingSpot(report, views), c = report.cases[index], up = c ? c.tip_deflection >= 0 : true, u = report.units;
  if (spot) labels.push({ id: "peak", at: deformed(views, shape, spot.x, spot.y, spot.z), head: spot.words, note: upper(spotWhere(report, views)), lead: true, tone: "peak", testId: "wing-spot" });
  if (proposed) labels.push({ id: "proposed", at: proposed.at, head: proposed.words, lead: true, tone: "ply", testId: "wing-proposed" });
  const over = (part: number): Place => { const [x, y, z] = checkSpot(views, up ? "upper skin" : "lower skin", part * views.half_span, null); return deformed(views, shape, x, y, z); };
  const arrows = c ? [0.3, 0.55, 0.8].map((part) => ({ at: over(part), way: [0, 0, up ? 1 : -1] as const })) : [];
  // off the wing's own colours: at its trailing edge, the case at the tip and what holds it at the root
  const corner = (y: number): Place => { const { x, lower } = views.airfoil, k = x.length - 1; return deformed(views, shape, x[k], y, lower[k]); };
  if (c) {
    labels.push({ id: "load", at: corner(views.half_span), head: `Case ${c.number}`, note: `${c.label}, load factor ${shown(c.load_factor, 3)}`, tone: "load", testId: "wing-label-load" });
    labels.push({ id: "held", at: corner(0), head: "Held at the root", note: `Shear ${shown(c.root_shear, 4)} ${unitText(u.force)}, moment ${shown(c.root_moment, 4)} ${unitText(u.moment)}`, tone: "held", testId: "wing-label-held" });
  }
  return { labels, arrows, held: [...views.spars.map((x): Place => [x, 0, views.centroid[1]])], picked };
}

function spotWhere(report: WingReport, views: WingViews): string {
  const g = report.governing, check = g && report.cases.find((c) => c.number === g.case && c.altitude === g.altitude)?.checks[g.check];
  return check && check.station !== null && g ? `${CHECK_WORDS[g.check].toLowerCase()}, ${spanPlace(views, check.station, report.units)}` : "";
}
