/** The labels over a solved part (ADR-0227 amendment 4), one kind for every model: where it fails first and its largest stress, what each
 * support carries and each load, every one a value or a condition of the result, at the place the result gives it. */
import type { ModelLabel, ModelMarksDrawn, Place } from "./model-labels";
import { loadWords } from "./part-page";
import type { PartDrawing, PartLoad, PartResult, PartSetup } from "./studio-api";
import { shown } from "./wing";

type Spot = { at: [number, number, number]; words: string };
const size = (v: readonly number[]) => Math.hypot(...v);
const place = (at: readonly number[] | undefined | null): Place | null => (at && at.length === 3 && at.every(Number.isFinite) ? [at[0], at[1], at[2]] : null);

/** Where a load with no point of its own is labelled: the middle point of the first edge it is on as it is drawn, or the drawn corner of its
 * wall nearest the wall's middle. A place for the words only: the load is on the whole of it. */
export function loadPlace(load: PartLoad | Pick<PartLoad, "on" | "wall">, drawing: PartDrawing): Place | null {
  const on = load.on?.[0], edge = on && typeof on === "object" ? drawing.edges.filter((e) => e.wall === on.wall && e.edge === on.edge) : [];
  const flat = edge.length ? edge.reduce((long, e) => (e.points.length > long.length ? e.points : long), edge[0].points) : null;
  if (flat && flat.length >= 6) {
    if (flat.length === 6) return [(flat[0] + flat[3]) / 2, (flat[1] + flat[4]) / 2, (flat[2] + flat[5]) / 2];
    const k = 3 * Math.floor(flat.length / 6);
    return [flat[k], flat[k + 1], flat[k + 2]];
  }
  const p = drawing.walls.find((w) => w.id === (typeof on === "string" ? on : on?.wall ?? load.wall))?.positions;
  if (!p?.length) return null;
  const mid = [0, 1, 2].map((a) => { let sum = 0; for (let i = a; i < p.length; i += 3) sum += p[i]; return (3 * sum) / p.length; });
  let best = 0, gap = Infinity;
  for (let i = 0; i + 2 < p.length; i += 3) { const d = Math.hypot(p[i] - mid[0], p[i + 1] - mid[1], p[i + 2] - mid[2]); if (d < gap) { gap = d; best = i; } }
  return [p[best], p[best + 1], p[best + 2]];
}

export function partMarks(result: PartResult | null, setup: PartSetup | null, drawing: PartDrawing, own: { spot: Spot | null; peak: Spot | null; mark: Spot | null }, shows: { loads: boolean; supports: boolean }): ModelMarksDrawn {
  const labels: ModelLabel[] = [], arrows: ModelMarksDrawn["arrows"] = [], held: Place[] = [];
  if (own.spot) labels.push({ id: "first", at: own.spot.at, head: own.spot.words, lead: true, tone: "peak", testId: "part-spot" });
  if (own.peak) labels.push({ id: "stress", at: own.peak.at, head: own.peak.words, lead: true, tone: "ply", testId: "part-peak" });
  if (own.mark) labels.push({ id: "mark", at: own.mark.at, head: own.mark.words, lead: true, tone: "peak", testId: "part-field-mark" });
  if (result && shows.loads) for (const load of result.loads) {
    const stated = setup?.loads.find((l) => l.id === load.id), force = stated?.is === "pressure" ? null : place(load.force_N);
    const at = place(load.at_mm) ?? place(stated?.at_mm) ?? (stated ? loadPlace(stated, drawing) : null);
    if (!at) continue;
    if (force && size(force) > 0) arrows.push({ at, way: force });
    labels.push({ id: `load ${load.id}`, at, head: `${load.id}: ${stated ? loadWords(stated) : force ? `${shown(size(force), 4)} N` : "load"}`, tone: "load", testId: "part-label-load" });
  }
  const pulled = result?.analysis === "progressive" && result.progressive?.raised === "moves" ? result.progressive.moved?.[0] : undefined;
  if (result && shows.supports) for (const s of result.supports) {
    const at = place(s.about_mm);
    if (!at) continue;
    held.push(at);
    // a part pulled to failure by a support that moves (ADR-0172 amendment 22): that support is labelled with the largest force it
    // reaches. The first solve's reactions are at the whole move stated with no ply failed, a force the part never carries, so no
    // support is labelled with one
    const note = pulled ? (s.id === pulled.support ? `largest force ${shown(pulled.largest_force_n, 4)} N` : undefined)
      : s.force_N?.length === 3 ? `carries ${shown(size(s.force_N), 4)} N` : undefined;
    labels.push({ id: `held ${s.id}`, at, head: `${s.id}: ${s.holds.toLowerCase()}${pulled && s.id === pulled.support ? ", moved" : ""}`, note, tone: "held", testId: "part-label-held" });
  }
  return { labels, arrows, held, picked: null };
}

/** The setup's own loads and supports over a damaged part (ADR-0237), which has no solve's result of its own: each load where it is on the
 * part, its size the one the model is drawn at (`sizes`, by the load's id), and each support by what it holds. */
export function setupMarks(setup: PartSetup | null, drawing: PartDrawing, sizes: ReadonlyMap<string, string>, own: { mark: Spot | null }, shows: { loads: boolean; supports: boolean }): ModelMarksDrawn {
  const labels: ModelLabel[] = [], arrows: ModelMarksDrawn["arrows"] = [], held: Place[] = [];
  if (own.mark) labels.push({ id: "mark", at: own.mark.at, head: own.mark.words, lead: true, tone: "peak", testId: "part-field-mark" });
  if (shows.loads) for (const load of setup?.loads ?? []) {
    const at = place(load.at_mm) ?? loadPlace(load, drawing), said = sizes.get(load.id);
    if (!at || !said) continue;
    const force = load.is === "pressure" ? null : place(load.force_N);
    if (force && size(force) > 0) arrows.push({ at, way: force });
    labels.push({ id: `load ${load.id}`, at, head: `${load.id}: ${said}`, tone: "load", testId: "part-label-load" });
  }
  if (shows.supports) for (const s of setup?.supports ?? []) {
    const at = loadPlace({ on: s.on } as Pick<PartLoad, "on" | "wall">, drawing);
    if (!at) continue;
    held.push(at);
    labels.push({ id: `held ${s.id}`, at, head: `${s.id}: ${s.holds.toLowerCase()}`, tone: "held", testId: "part-label-held" });
  }
  return { labels, arrows, held, picked: null };
}
