/**
 * The places clicked on a part's model for a message (ADR-0255): each pick as it goes with the message (its kind, wall, number, size and
 * position, as the part map writes them, and where the pointer was), the tags in the message box, which clicks an answer carries on, and
 * the places a plan would use, so the model lights them before anything runs. The server finds each place again by its size and
 * position and holds the plan to it (`api/src/anisotropy_api/part_clicks.py`). Pure, so `tests/part-clicks.test.ts` holds it; nothing
 * here computes a result (ADR-0001).
 */
import { drawnCorners, holesOf, pickKey, type PartPick } from "./part-pick";
import type { PartDrawing, PartMap, Plan } from "./studio-api";
import { shown } from "./wing";

/** One place clicked, as `PartPick` of the API's schemas reads it. */
export type ClickedPlace = { is: "wall" | "edge" | "hole" | "corner"; wall: string; id: string | null; size: number; centre_mm: number[]; at_mm: number[] | null };

/** The most places clicked for one message. */
export const MOST_CLICKS = 12;
/** The end of every question the server asks because a click could not be told: the next clicks take the place of the ones before. */
export const CLICK_AGAIN = "on the model, then send your answer.";

const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const point = (v: unknown): number[] | null => (Array.isArray(v) && v.length === 3 && v.every(finite) ? [...v] as number[] : null);

/** What the page's own pick of a clicked place is. */
export function pickOf(place: ClickedPlace): PartPick {
  if (place.is === "hole") return { wall: place.wall, hole: place.id! };
  if (place.is === "edge") return { wall: place.wall, edge: place.id! };
  if (place.is === "corner") { const [a, b] = place.id!.split("/"); return { wall: place.wall, corner: [a, b] }; }
  return { wall: place.wall };
}

export const clickKey = (place: ClickedPlace): string => pickKey(pickOf(place));

/** A pick as it goes with a message: the size and the position the map gives it, and where the pointer was on the part. Null when the
 * map gives the place no size or position: it cannot be told from another, so it is not sent. */
export function clickedPlace(map: PartMap, drawing: PartDrawing | null, pick: PartPick, at: readonly number[] | null): ClickedPlace | null {
  const wall = map.walls.find((w) => w.id === pick.wall);
  if (!wall) return null;
  const place = (is: ClickedPlace["is"], id: string | null, size: unknown, centre: unknown): ClickedPlace | null => {
    const centre_mm = point(centre);
    return finite(size) && centre_mm ? { is, wall: wall.id, id, size, centre_mm, at_mm: point(at) } : null;
  };
  if (pick.hole) {
    const hole = holesOf(wall).find((h) => h.id === pick.hole);
    return hole ? place("hole", hole.id, finite(hole.diameter_mm) ? hole.diameter_mm : Math.max(...(hole.size_mm ?? []).filter(finite)), hole.centre_mm) : null;
  }
  if (pick.edge) {
    const edge = wall.edges.find((e) => e.id === pick.edge);
    return edge ? place("edge", edge.id, edge.length_mm, edge.centre_mm) : null;
  }
  if (pick.corner) {
    const corner = drawing ? drawnCorners(drawing).find((c) => c.wall === wall.id && c.edges[0] === pick.corner![0] && c.edges[1] === pick.corner![1]) : undefined;
    return corner ? place("corner", corner.edges.join("/"), corner.angle_degrees, corner.at_mm) : null;
  }
  return place("wall", null, (wall as { area_mm2?: unknown }).area_mm2, wall.centre_mm);
}

/** Whether two clicks are the same place: a face clicked at two spots apart is two places ("put 50 N at the first spot"). */
const sameClick = (a: ClickedPlace, b: ClickedPlace): boolean => clickKey(a) === clickKey(b) && !(a.is === "wall" && a.at_mm && b.at_mm
  && Math.hypot(...a.at_mm.map((v, k) => v - b.at_mm![k])) > 0.05 * Math.sqrt(a.size));

/** The clicks once a place is clicked: it alone, or with Shift (`add`) beside the others, or taken off when it was among them. */
export function clicksAfter(clicks: readonly ClickedPlace[], place: ClickedPlace, add: boolean): ClickedPlace[] {
  if (!add) return [place];
  const without = clicks.filter((c) => !sameClick(c, place));
  return without.length < clicks.length ? without : [...clicks, place].slice(0, MOST_CLICKS);
}

/** A clicked place on its tag: what it is and its size ("Edge E3 of W1, 80 mm"). */
export function clickWords(place: ClickedPlace): string {
  if (place.is === "wall") return `Face ${place.wall}`;
  if (place.is === "corner") return `Corner of ${place.wall}, ${place.id}`;
  const size = `${shown(place.size, 4)} mm`;
  return place.is === "edge" ? `Edge ${place.id} of ${place.wall}, ${size}` : `Hole ${place.id} of ${place.wall}, ${size} across`;
}

/** The words on each tag: a face clicked at more than one spot says where each is. */
export function tagWords(clicks: readonly ClickedPlace[]): string[] {
  return clicks.map((c) => (c.is === "wall" && c.at_mm && clicks.filter((o) => clickKey(o) === clickKey(c)).length > 1
    ? `${clickWords(c)}, at (${c.at_mm.map((v) => shown(v, 3)).join(", ")}) mm` : clickWords(c)));
}

/** The clicks a message goes with: `picks`, every place the whole sentence means, in the order clicked, and `since`, where this message's
 * own words begin after an earlier one's it answers. */
export type AskClicks = { picks: ClickedPlace[]; since: number };
export const NO_CLICKS: AskClicks = { picks: [], since: 0 };

/** What a question back leaves to its answer: the sentence as the server holds it, the clicks sent with it and the ones it had before its
 * own words. */
export type AskedClicks = { ask: string; question: string; sent: AskClicks; before: AskClicks };

/** The sentence and the clicks an answer to a question goes with. A question about the clicks themselves is answered by new ones in
 * their place, read with the words they were for; any other keeps the places its sentence had and adds the new ones. */
export function answerWith(asked: AskedClicks, message: string, clicks: readonly ClickedPlace[]): { ask: string } & AskClicks {
  const first = asked.ask.replace(/[.\s]+$/, "");
  const ask = `${first}. ${message}`;
  if (asked.question.endsWith(CLICK_AGAIN)) {
    return { ask, picks: clicks.length ? [...asked.before.picks, ...clicks] : [...asked.sent.picks], since: Math.min(asked.before.since, first.length) };
  }
  return { ask, picks: [...asked.sent.picks, ...clicks], since: first.length };
}

/** One place a plan would use: the pick it lights, a point where the step is at one, and what goes there. */
export type PlanPlace = { pick: PartPick; at: number[] | null; does: string };

const DOES: Record<string, string> = { hold: "Held", force: "Loaded", moment: "Loaded", move: "Moved", pressure: "Loaded", point_force: "Loaded", probe: "Read", free: "Freed",
  unload: "Load taken off", layup: "Laid up", add_plies: "Plies added", change_material: "New material" };
const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const texts = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);

/** The places the steps of a plan would change or read, in order. A step on every wall of the part lights none: it is no one place. */
export function planPlaces(plan: Plan, map: PartMap): PlanPlace[] {
  const out: PlanPlace[] = [];
  for (const step of plan.steps) {
    const change = step.change as unknown, does = DOES[step.tool];
    if (!does || !isObject(change)) continue;
    const at = point(change.at_mm);
    const walls = new Set([...texts(change.on), ...texts(change.walls), ...(typeof change.wall === "string" ? [change.wall] : []),
      ...(Array.isArray(change.regions) ? change.regions : []).flatMap((r) => (isObject(r) ? texts(r.walls) : []))]);
    if (walls.size < map.walls.length || map.walls.length === 1 || at) for (const wall of walls) out.push({ pick: { wall }, at, does });
    for (const on of Array.isArray(change.on) ? change.on : []) {
      if (!isObject(on) || typeof on.wall !== "string") continue;
      if (typeof on.hole === "string") out.push({ pick: { wall: on.wall, hole: on.hole }, at: null, does });
      else if (typeof on.edge === "string") out.push({ pick: { wall: on.wall, edge: on.edge }, at: null, does });
    }
  }
  const seen = new Set<string>();
  return out.filter((p) => { const key = `${p.does}|${pickKey(p.pick)}|${p.at ?? ""}`; return seen.has(key) ? false : (seen.add(key), true); });
}

/** A plan's places in words, one line for each thing done there: "Held: edge E1 of W1, 80 mm long". */
export function planPlaceLines(places: readonly PlanPlace[], map: PartMap): { does: string; where: string }[] {
  const by = new Map<string, string[]>();
  for (const { pick, at, does } of places) {
    const wall = map.walls.find((w) => w.id === pick.wall);
    const edge = pick.edge ? wall?.edges.find((e) => e.id === pick.edge) : undefined, hole = pick.hole && wall ? holesOf(wall).find((h) => h.id === pick.hole) : undefined;
    const where = at ? `the point (${at.map((v) => shown(v, 5)).join(", ")}) mm on ${pick.wall}`
      : pick.edge ? `edge ${pick.edge} of ${pick.wall}${edge ? `, ${shown(edge.length_mm, 4)} mm long` : ""}`
        : pick.hole ? `hole ${pick.hole} of ${pick.wall}${finite(hole?.diameter_mm) ? `, ${shown(hole!.diameter_mm!, 4)} mm across` : ""}` : `face ${pick.wall}`;
    by.set(does, [...(by.get(does) ?? []), where]);
  }
  return [...by].map(([does, all]) => ({ does, where: all.length > 4 ? `${all.slice(0, 3).join("; ")} and ${all.length - 3} more` : all.join("; ") }));
}

/** The clicked places a plan does nothing at: neither the place, nor the same seam under its neighbour's number, nor a point on it. */
export function clicksUnused(places: readonly PlanPlace[], clicks: readonly ClickedPlace[], map: PartMap): ClickedPlace[] {
  const near = (a: readonly number[], b: readonly number[]) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]) <= 0.1;
  return clicks.filter((click, i) => clicks.findIndex((c) => clickKey(c) === clickKey(click)) === i && !places.some(({ pick, at }) => {
    if (pickKey(pick) === clickKey(click)) return true;
    if (at) return near(at, click.is === "wall" && click.at_mm ? click.at_mm : click.centre_mm);
    const edge = click.is === "edge" && pick.edge ? map.walls.find((w) => w.id === pick.wall)?.edges.find((e) => e.id === pick.edge) : undefined;
    return !!edge && point(edge.centre_mm) !== null && near(edge.centre_mm, click.centre_mm) && Math.abs(edge.length_mm - click.size) <= 0.1;
  }));
}
