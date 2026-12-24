/** The labels over a model (ADR-0227 amendment 4): what stands beside a place of it, the load on it and what holds it, and where each label
 * goes so that none lies on another. Shared by every model of the workspace. Pure, so `tests/model-labels.test.ts` holds it. */

export type Place = readonly [number, number, number];
/** A label at a place of the model: `head` is the value or the condition, `note` where it is. `lead` draws a line from the place to the label
 * and a dot on the place; without it the label stands beside the place. */
export type ModelLabel = { id: string; at: Place; head: string; note?: string; lead?: boolean; /** the part of the model it is of, which it goes with when the parts are pulled apart */ part?: number; tone?: "peak" | "ply" | "load" | "held"; testId?: string };
/** Everything drawn over a model at its places: the labels, an arrow for each place the load is on, a mark for each place that is held, and
 * the place picked. An arrow points along `way`, a direction of the model. */
export type ModelMarksDrawn = { labels: ModelLabel[]; arrows: { at: Place; way: Place }[]; held: Place[]; picked: Place | null; /** the part the place picked is on */ pickedPart?: number;
  /** the part of the model that is read for its colours, as its long edge from end to end, below and above: a label keeps off it where it can */ keep?: { low: Place; high: Place }[] };
export const NO_MARKS: ModelMarksDrawn = { labels: [], arrows: [], held: [], picked: null };

export type Box = { x: number; y: number; w: number; h: number };
const meet = (a: Box, b: Box, gap = 4): boolean => a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap;

/** Where each label's box goes, in pixels: the first place round its point that is inside `room` and clear of the labels already placed and of
 * every point, and of those the one least on `keep`; where none is, the one that lies least on them, a label counted twice a point, or the first brought inside the room. The labels are placed in the order given, so the first keeps its
 * place while the model turns, and two whose lines would cross take each other's place. `over` is what already lies over the model, `keep` what
 * of the model a label should leave to be seen, where there is a place that does. */
export function placeLabels(labels: readonly { x: number; y: number; w: number; h: number; lead: boolean }[], room: Box, over: readonly Box[] = [], keep: readonly Box[] = []): Box[] {
  const taken: Box[] = [...over], points = labels.map((l) => ({ x: l.x - 6, y: l.y - 6, w: 12, h: 12 }));
  const inside = (b: Box) => b.x >= room.x && b.y >= room.y && b.x + b.w <= room.x + room.w && b.y + b.h <= room.y + room.h;
  const held = (v: number, from: number, long: number, own: number) => Math.min(Math.max(v, from), Math.max(from, from + long - own));
  const placed = labels.map(({ x, y, w, h, lead }) => {
    const near: Box[] = [];
    if (lead) {
      for (const d of [30, 54, 84, 118, 160, 210]) for (const [sx, sy] of [[1, -1], [-1, -1], [1, 1], [-1, 1]]) near.push({ x: sx > 0 ? x + 0.6 * d : x - 0.6 * d - w, y: sy > 0 ? y + d : y - d - h, w, h });
      near.push(...near.map((b) => ({ ...b, x: held(b.x, room.x, room.w, w) }))); // in a narrow room, the same heights with the label moved in from its side
    } else for (const [dx, dy] of [[-w / 2, 10], [10, -h / 2], [-w - 10, -h / 2], [-w / 2, -h - 10], [-w / 2, 34], [-w / 2, -h - 34], [24, 24], [-w - 24, 24], [24, -h - 24], [-w - 24, -h - 24], [-w / 2, 62], [44, -h / 2], [-w - 44, -h / 2], [-w / 2, -h - 62],
      ...[20, 34, 62, 92, 124].flatMap((dy) => [-w, 0, -w - 40, 40].map((dx): [number, number] => [dx, dy]))]) near.push({ x: x + dx, y: y + dy, w, h });
    const clear = (b: Box) => inside(b) && !taken.some((t) => meet(b, t)) && !points.some((p) => meet(b, p, 0));
    const lies = (b: Box, on: readonly Box[] = [...taken, ...taken, ...points]) => on.reduce((sum, t) => sum + Math.max(0, Math.min(b.x + b.w, t.x + t.w) - Math.max(b.x, t.x)) * Math.max(0, Math.min(b.y + b.h, t.y + t.h) - Math.max(b.y, t.y)), 0);
    const best = (of: Box[], on?: readonly Box[]) => (of.length ? of.reduce((a, b) => (lies(b, on) < lies(a, on) ? b : a)) : null);
    const box = best(near.filter(clear), keep) ?? best(near.filter(inside))
      ?? { ...near[0], x: held(near[0].x, room.x, room.w, w), y: held(near[0].y, room.y, room.h, h) };
    taken.push(box);
    return box;
  });
  for (let i = 0; i < labels.length; i++) for (let j = i + 1; j < labels.length; j++) {
    const [a, b] = [labels[i], labels[j]];
    if (!a.lead || !b.lead || !crossed([a.x, a.y], edgeOf(placed[i], a.x, a.y), [b.x, b.y], edgeOf(placed[j], b.x, b.y))) continue;
    const swap = (from: Box, to: Box, x: number): Box => ({ ...from, x: to.x + to.w / 2 > x ? to.x : to.x + to.w - from.w, y: to.y });
    const [p, q] = [swap(placed[i], placed[j], a.x), swap(placed[j], placed[i], b.x)], rest = placed.filter((_, k) => k !== i && k !== j).concat(over);
    if (inside(p) && inside(q) && !meet(p, q) && !rest.some((r) => meet(p, r) || meet(q, r))) { placed[i] = p; placed[j] = q; }
  }
  return placed;
}

/** Whether two lines cross. */
function crossed(a: [number, number], b: [number, number], c: [number, number], d: [number, number]): boolean {
  const side = (p: [number, number], q: [number, number], r: [number, number]) => Math.sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]));
  return side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0;
}

/** The point of a box nearest a place, where the line from the place meets its label. */
export const edgeOf = (b: Box, x: number, y: number): [number, number] => [Math.min(Math.max(x, b.x), b.x + b.w), Math.min(Math.max(y, b.y), b.y + b.h)];
