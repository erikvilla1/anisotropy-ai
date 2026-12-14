/**
 * What is picked on a part's model (ADR-0172 amendment 13): a wall, or a hole, an edge or a corner of one, found from the drawing the
 * reader answers beside the map (each hole's rim, each edge's curves and what they are, each corner where two edges meet, ADR-0167
 * amendment 18), and said in words as the reader found it. A hole of a part drawn from a description says the named sizes that draw it
 * (what each move became in the map, ADR-0213), so it can be changed there. Pure, so `tests/part-pick.test.ts` holds it; nothing here
 * computes a result (ADR-0001): every number is the reader's or the description's.
 */
import { shown } from "./wing";
import type { PartDrawing, PartMap, PartWall } from "./studio-api";

/** A wall, or one hole, edge or corner of it; a corner by the two edges that meet there. */
export type PartPick = { wall: string; hole?: string; edge?: string; corner?: readonly [string, string] };

/** A pick as one word for the page's attributes and keys: "W1", "W1 H2", "W1 E3" or "W1 E1/E2". */
export function pickKey(pick: PartPick | null | undefined): string {
  if (!pick) return "";
  if (pick.hole) return `${pick.wall} ${pick.hole}`;
  if (pick.edge) return `${pick.wall} ${pick.edge}`;
  if (pick.corner) return `${pick.wall} ${pick.corner.join("/")}`;
  return pick.wall;
}

/** Whether a pick is the wall itself, not a hole, an edge or a corner of it. */
export const isWall = (pick: PartPick): boolean => !pick.hole && !pick.edge && !pick.corner;

/** The drawing's holes, corners and edge kinds as the page reads them: a drawing from before they were answered has none. */
export type DrawnHole = { wall: string; hole: string; points: number[] };
export type DrawnCorner = { wall: string; edges: [string, string]; at_mm: number[]; angle_degrees: number };
export const drawnHoles = (drawing: PartDrawing): DrawnHole[] => (drawing.holes ?? []);
export const drawnCorners = (drawing: PartDrawing): DrawnCorner[] => (drawing.corners ?? []);

type Point = readonly [number, number, number];
const distance = (a: Point, b: Point): number => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

/** The distance from a point to a line of points (x, y, z after each other). */
export function lineDistance(points: readonly number[], p: Point): number {
  let best = Infinity;
  for (let i = 0; i + 5 < points.length; i += 3) {
    const a: Point = [points[i], points[i + 1], points[i + 2]], b: Point = [points[i + 3], points[i + 4], points[i + 5]];
    const ab = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], ap = [p[0] - a[0], p[1] - a[1], p[2] - a[2]];
    const long = ab[0] * ab[0] + ab[1] * ab[1] + ab[2] * ab[2];
    const t = long > 0 ? Math.max(0, Math.min(1, (ap[0] * ab[0] + ap[1] * ab[1] + ap[2] * ab[2]) / long)) : 0;
    best = Math.min(best, distance(p, [a[0] + t * ab[0], a[1] + t * ab[1], a[2] + t * ab[2]]));
  }
  if (points.length === 3) best = distance(p, [points[0], points[1], points[2]]);
  return best;
}

/** What a point on a wall picks, `within` the reach of a pointer there (mm): a corner of that wall within half as far again, then the
 * nearest of its holes' rims and its edges, else the wall itself. */
export function nearestPick(drawing: PartDrawing, wall: string, at: Point, within: number): PartPick {
  let corner: DrawnCorner | null = null, reach = 1.5 * within;
  for (const c of drawnCorners(drawing)) {
    if (c.wall !== wall || c.at_mm.length !== 3) continue;
    const d = distance(at, c.at_mm as unknown as Point);
    if (d <= reach) { corner = c; reach = d; }
  }
  if (corner) return { wall, corner: corner.edges };
  let best: PartPick | null = null;
  reach = within;
  for (const h of drawnHoles(drawing)) {
    if (h.wall !== wall) continue;
    const d = lineDistance(h.points, at);
    if (d <= reach) { best = { wall, hole: h.hole }; reach = d; }
  }
  for (const e of drawing.edges) {
    if (e.wall !== wall) continue;
    const d = lineDistance(e.points, at);
    if (d < reach) { best = { wall, edge: e.edge }; reach = d; }
  }
  return best ?? { wall };
}

/** A map's hole as the page reads it: round with its diameter, or another shape with the two sizes the reader measured. */
export type MapHole = { id: string; is: string; diameter_mm?: number; size_mm?: number[]; centre_mm: number[] };
export function holesOf(wall: PartWall): MapHole[] {
  const holes = (wall as { holes?: unknown }).holes;
  return Array.isArray(holes) ? holes.filter((h): h is MapHole => typeof h === "object" && h !== null && typeof (h as MapHole).id === "string") : [];
}

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const at = (point: readonly number[] | undefined): string => (point && point.length === 3 ? `(${point.map((v) => shown(v, 5)).join(", ")}) mm` : "");
const named = (wall: PartWall): string => (wall.name ? `${wall.id} (${wall.name})` : wall.id);
/** A few ids in words: "H2", "H2 and H3", "H2, H3 and H4". */
export const idList = (ids: readonly string[]): string => (ids.length <= 1 ? ids.join("") : `${ids.slice(0, -1).join(", ")} and ${ids[ids.length - 1]}`);

/** What an edge is from its drawn curves: straight, an arc of one radius, or curved; in pieces when it is drawn as several. */
export function edgeShape(drawing: PartDrawing | null, wall: string, edge: string): string | null {
  const lines = (drawing?.edges ?? []).filter((e) => e.wall === wall && e.edge === edge);
  if (!lines.length || lines.some((e) => typeof e.is !== "string")) return null;
  const radii = new Set(lines.map((e) => e.radius_mm));
  const shape = lines.every((e) => e.is === "straight") ? "Straight"
    : lines.every((e) => e.is === "arc") && radii.size === 1 && typeof lines[0].radius_mm === "number" ? `An arc of radius ${shown(lines[0].radius_mm, 4)} mm`
      : "Curved";
  return lines.length > 1 && shape === "Curved" ? `Curved, in ${lines.length} pieces` : shape;
}

/** What a pick says in its readout: a title and its lines, each as the reader found it; null when the map has no such thing. A wall's
 * own words are the wall readout's (`wallWords`). */
export function pickWords(map: PartMap, drawing: PartDrawing | null, pick: PartPick): { title: string; lines: string[] } | null {
  const wall = map.walls.find((w) => w.id === pick.wall);
  if (!wall) return null;
  if (pick.hole) {
    const hole = holesOf(wall).find((h) => h.id === pick.hole);
    if (!hole) return null;
    const size = hole.is === "round" && typeof hole.diameter_mm === "number" ? `Round hole, ${shown(hole.diameter_mm, 4)} mm across`
      : Array.isArray(hole.size_mm) && hole.size_mm.length === 2 ? `Hole, ${hole.size_mm.map((v) => shown(v, 4)).join(" × ")} mm across its two widest ways`
        : "Hole of another shape";
    return { title: `${hole.id} in ${named(wall)}`, lines: [size, `Its centre at ${at(hole.centre_mm)}`] };
  }
  if (pick.edge) {
    const edge = wall.edges.find((e) => e.id === pick.edge);
    if (!edge) return null;
    const shape = edgeShape(drawing, wall.id, edge.id);
    const meets = Array.isArray(edge.meets) ? edge.meets : null;
    return { title: `${edge.id} of ${named(wall)}`, lines: [
      `${shape ?? "An edge"}, ${shown(edge.length_mm, 4)} mm long`,
      ...(meets === null ? [] : [meets.length ? `Joined to ${idList(meets)}` : "A free edge: no other wall meets it"]),
      `Its middle at ${at(edge.centre_mm)}`,
    ] };
  }
  if (pick.corner) {
    const corner = drawnCorners(drawing ?? { walls: [], edges: [], triangles: 0, size_mm: 0, complete: true })
      .find((c) => c.wall === wall.id && c.edges[0] === pick.corner![0] && c.edges[1] === pick.corner![1]);
    if (!corner) return null;
    return { title: `Corner of ${named(wall)}`, lines: [`Where ${corner.edges[0]} meets ${corner.edges[1]}, at ${shown(corner.angle_degrees, 3)}°`, `At ${at(corner.at_mm)}`] };
  }
  return null;
}

/** What each move of a description became in the map it was drawn as (`features`, ADR-0213): a hole by its wall and id. */
export type PartFeatures = Record<string, { is: string; wall?: string; hole?: string } & Record<string, unknown>>;

/** A named size that draws a hole, with the design's own words for it and the other holes it sizes too. */
export type HoleSize = { name: string; role: string; value: number; unit: string; also: string[]; more: boolean };

type Move = { id: string } & Record<string, unknown>;
const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
/** A size stated as itself alone: `{"size": name}`, no factor or number added. */
const alone = (v: unknown): string | null => (isRecord(v) && Object.keys(v).length === 1 && typeof v.size === "string" ? v.size : null);

/** The sizes a move states as themselves, in the order they come, and every size it uses at all. */
function sizesIn(value: unknown, own: string[], all: Set<string>): void {
  const one = alone(value);
  if (one) { if (!own.includes(one)) own.push(one); all.add(one); return; }
  if (isRecord(value)) {
    if (typeof value.size === "string") all.add(value.size);
    for (const v of Object.values(value)) sizesIn(v, own, all);
  } else if (Array.isArray(value)) for (const v of value) sizesIn(v, own, all);
}

const movesOf = (description: Record<string, unknown> | null): Move[] =>
  (Array.isArray(description?.moves) ? description.moves : []).filter((m): m is Move => isRecord(m) && typeof m.id === "string");
/** The move a feature is: itself, or the move it is a copy of ("lightening.2" of "lightening"). */
const moveOf = (moves: Move[], feature: string): Move | undefined =>
  moves.find((m) => m.id === feature) ?? moves.find((m) => m.id === feature.replace(/\.\d+$/, ""));

/**
 * The named sizes that draw a hole: those its move states as themselves (a diameter, a place, a count, a spacing), each with the
 * design's words and value, and the other holes it sizes too (`more`: and other parts of the shape). Null when the drawing's features
 * do not name the hole (a part read from a file no description draws, or features not read yet); an empty list for a hole its move
 * draws at numbers of its own.
 */
export function holeSizes(pick: PartPick, description: Record<string, unknown> | null, features: PartFeatures | null,
  sizes: readonly { name: string; role: string; value: number; unit: string }[]): HoleSize[] | null {
  if (!pick.hole || !description || !features) return null;
  const holes = Object.entries(features).filter(([, f]) => f.is === "hole" && typeof f.wall === "string" && typeof f.hole === "string");
  const mine = holes.find(([, f]) => f.wall === pick.wall && f.hole === pick.hole);
  const moves = movesOf(description);
  const move = mine ? moveOf(moves, mine[0]) : undefined;
  if (!mine || !move) return null;
  const own: string[] = [];
  sizesIn(Object.fromEntries(Object.entries(move).filter(([key]) => key !== "id" && key !== "in")), own, new Set());
  const uses = new Map(moves.map((m) => { const all = new Set<string>(); sizesIn(m, [], all); return [m.id, all] as const; }));
  const holeMoves = new Set(holes.map(([feature]) => moveOf(moves, feature)?.id));
  return own.flatMap((name) => {
    const about = sizes.find((s) => s.name === name);
    if (!about) return [];
    const also = holes.filter(([feature, f]) => feature !== mine[0] && uses.get(moveOf(moves, feature)?.id ?? "")?.has(name))
      .map(([, f]) => (f.wall === pick.wall ? f.hole! : `${f.wall} ${f.hole}`));
    const more = moves.some((m) => !holeMoves.has(m.id) && uses.get(m.id)?.has(name));
    return [{ name, role: about.role, value: about.value, unit: about.unit, also, more }];
  });
}

/** Whether two maps hold the same holes: the same walls, each with the same holes at the same centres and of the same sizes, to 0.01
 * mm. The features of a description drawn again are the part's only when its drawing is the part as the page holds it. */
export function sameHoles(a: PartMap, b: PartMap): boolean {
  if (a.walls.length !== b.walls.length) return false;
  const near = (x: readonly number[] | undefined, y: readonly number[] | undefined) =>
    Array.isArray(x) && Array.isArray(y) && x.length === y.length && x.every((v, i) => Math.abs(v - y[i]) <= 0.01);
  return a.walls.every((wall, i) => {
    const other = b.walls[i], mine = holesOf(wall), theirs = holesOf(other);
    return wall.id === other.id && mine.length === theirs.length && mine.every((h, k) => h.id === theirs[k].id && h.is === theirs[k].is
      && near(h.centre_mm, theirs[k].centre_mm) && (h.diameter_mm === undefined ? near(h.size_mm, theirs[k].size_mm)
        : typeof theirs[k].diameter_mm === "number" && Math.abs(h.diameter_mm - (theirs[k].diameter_mm as number)) <= 0.01));
  });
}
