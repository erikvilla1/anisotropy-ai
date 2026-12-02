/** The wing in 3D (results plan, slice 3; ADR-0157): its skins, spar webs and ribs built from the engine's drawing of the wing
 * (`WingViews`), each wall of the hand calculation's box coloured station by station by the lowest ply margin over every case that the
 * engine sends (`WingViews.members`, ADR-0153), the deformed shape of a chosen case at true scale, and the words of a part clicked on
 * it. Every value drawn or stated is the engine's; this file places them. Nothing here is a new result: a station's colour and label
 * are that station's own value, never one between stations, and the shape between stations is drawn straight from one to the next. */

import { marginText, shown, unitText, type WingMember, type WingMemberName, type WingReport, type WingViews } from "./wing";

/** A part of the 3D wing a click names: a wall of the box at a station (or along the span, when picked from the list), a rib, or
 * the skin ahead of or behind the box, which the hand calculation leaves out. */
export type WingPart =
  | { kind: "member"; name: WingMemberName; station: number | null }
  | { kind: "rib"; index: number }
  | { kind: "outside"; edge: "leading" | "trailing" };

export const MEMBER_NAMES: readonly WingMemberName[] = ["upper skin", "lower skin", "front web", "rear web"];
export const MEMBER_WORDS: Record<WingMemberName, string> = {
  "upper skin": "Upper skin", "lower skin": "Lower skin", "front web": "Front spar web", "rear web": "Rear spar web",
};

/** One mesh of the 3D wing. Its corners are x along the chord from the leading edge, y along the span from the root and z up, in the
 * wing file's length unit; `index` makes its triangles; `stations` gives, for each triangle, the station whose value colours it, or
 * -1 where the hand calculation works nothing; `top` marks a surface on the upper side, set aside when the wing is seen inside. */
export type WingMesh = { key: string; part: WingPart; positions: Float32Array; index: Uint32Array; stations: Int16Array; top: boolean };

/** The deformed shape of one case along the span: each station's deflection of the shear centre, in the length unit, and its twist
 * about it in radians, nose up positive (the engine's convention). */
export type WingShape = { deflection: number[]; twist: number[] };

/** How many of the wing file's length unit one of its deflection unit is: millimetres in metres, inches in inches. */
const METRES: Record<string, number> = { m: 1, mm: 1e-3, in: 0.0254, ft: 0.3048 };
export function deflectionInLength(units: Record<string, string>): number {
  const deflection = METRES[units.deflection], length = METRES[units.length];
  if (!deflection || !length) throw new Error(`no scale from ${units.deflection} to ${units.length}`);
  return deflection / length;
}

/** The shape of case `index` at true scale; null when a station has no value (nothing to draw from). */
export function caseShape(views: WingViews, units: Record<string, string>, index: number): WingShape | null {
  const c = views.cases[index];
  if (!c || c.deflection.some((v) => v === null) || c.twist.some((v) => v === null)) return null;
  const k = deflectionInLength(units);
  return { deflection: c.deflection.map((v) => (v as number) * k), twist: c.twist.map((v) => ((v as number) * Math.PI) / 180) };
}

/** Where each station's band starts and ends along the span: halfway to the stations either side, the root and the tip at the ends.
 * A band is coloured by its own station's value alone. */
export function bandEdges(stations: number[]): number[] {
  if (!stations.length) return [];
  const edges = [stations[0]];
  for (let i = 1; i < stations.length; i++) edges.push((stations[i - 1] + stations[i]) / 2);
  edges.push(stations[stations.length - 1]);
  return edges;
}

/** The station nearest a point along the span: the station a click names. */
export function stationAt(stations: number[], y: number): number {
  let best = 0;
  for (let i = 1; i < stations.length; i++) if (Math.abs(stations[i] - y) < Math.abs(stations[best] - y)) best = i;
  return best;
}

/** The outline's height at x, straight between its points: where a spar meets the skin, for drawing. */
function heightAt(xs: number[], zs: number[], x: number): number {
  if (x <= xs[0]) return zs[0];
  for (let i = 1; i < xs.length; i++) {
    if (x <= xs[i]) return zs[i - 1] + ((zs[i] - zs[i - 1]) * (x - xs[i - 1])) / (xs[i] - xs[i - 1]);
  }
  return zs[zs.length - 1];
}

/** A value along the span at y, straight between the stations either side: for drawing the deformed shape only. */
function along(stations: number[], values: number[], y: number): number {
  if (y <= stations[0]) return values[0];
  for (let i = 1; i < stations.length; i++) {
    if (y <= stations[i]) return values[i - 1] + ((values[i] - values[i - 1]) * (y - stations[i - 1])) / (stations[i] - stations[i - 1]);
  }
  return values[values.length - 1];
}

/** A point of the wing moved to the case's shape: turned by the twist about the line of shear centres (at the centroid's height, where
 * the engine's section draws the shear centre) and lifted by the deflection. */
export function deformed(views: WingViews, shape: WingShape | null, x: number, y: number, z: number): [number, number, number] {
  if (!shape) return [x, y, z];
  const w = along(views.stations, shape.deflection, y), t = along(views.stations, shape.twist, y);
  const dx = x - views.shear_center, dz = z - views.centroid[1];
  const c = Math.cos(t), s = Math.sin(t);
  return [views.shear_center + dx * c + dz * s, y, views.centroid[1] + dz * c - dx * s + w];
}

/** The chordwise points of a surface from x0 to x1: the outline's own points between them and the two ends. */
function chordPoints(xs: number[], x0: number, x1: number): number[] {
  const inner = xs.filter((x) => x > x0 + 1e-12 && x < x1 - 1e-12);
  return [x0, ...inner, x1];
}

/** The chordwise extent of a wall of the box, as the hand calculation places it (a skin with spar caps reaches past the webs). */
function extent(views: WingViews, name: string): [number, number] {
  const wall = views.walls.find((w) => w.name === name);
  if (!wall) throw new Error(`the drawing has no ${name}`);
  return [Math.min(...wall.x), Math.max(...wall.x)];
}

/** A surface over the span: at each of `xs` the height `z(x)`, swept through every band. `station(k)` is the station colouring band k
 * (-1 for none). Each band has its own corners, so its colour does not run into the next. */
function sheet(views: WingViews, shape: WingShape | null, xs: number[], z: (x: number) => number, station: (band: number) => number) {
  const edges = bandEdges(views.stations);
  const positions: number[] = [], index: number[] = [], stations: number[] = [];
  for (let k = 0; k + 1 < edges.length; k++) {
    const base = positions.length / 3;
    for (const y of [edges[k], edges[k + 1]]) for (const x of xs) positions.push(...deformed(views, shape, x, y, z(x)));
    const n = xs.length;
    for (let i = 0; i + 1 < n; i++) {
      const a = base + i, b = base + i + 1, c = base + n + i + 1, d = base + n + i;
      index.push(a, b, c, a, c, d);
      stations.push(station(k), station(k));
    }
  }
  return { positions: Float32Array.from(positions), index: Uint32Array.from(index), stations: Int16Array.from(stations) };
}

/** A web over the span at x, from the lower skin to the upper. */
function web(views: WingViews, shape: WingShape | null, x: number, station: (band: number) => number) {
  const { airfoil } = views;
  const lo = heightAt(airfoil.x, airfoil.lower, x), hi = heightAt(airfoil.x, airfoil.upper, x);
  const edges = bandEdges(views.stations);
  const positions: number[] = [], index: number[] = [], stations: number[] = [];
  for (let k = 0; k + 1 < edges.length; k++) {
    const base = positions.length / 3;
    for (const y of [edges[k], edges[k + 1]]) for (const z of [lo, hi]) positions.push(...deformed(views, shape, x, y, z));
    index.push(base, base + 2, base + 3, base, base + 3, base + 1);
    stations.push(station(k), station(k));
  }
  return { positions: Float32Array.from(positions), index: Uint32Array.from(index), stations: Int16Array.from(stations) };
}

/** A rib at y: the airfoil's outline filled, lower to upper at each of its points. */
function rib(views: WingViews, shape: WingShape | null, y: number) {
  const { airfoil } = views;
  const positions: number[] = [], index: number[] = [], stations: number[] = [];
  airfoil.x.forEach((x, i) => { positions.push(...deformed(views, shape, x, y, airfoil.lower[i]), ...deformed(views, shape, x, y, airfoil.upper[i])); });
  for (let i = 0; i + 1 < airfoil.x.length; i++) {
    const a = 2 * i, b = 2 * i + 1, c = 2 * i + 3, d = 2 * i + 2;
    index.push(a, d, c, a, c, b);
    stations.push(-1, -1);
  }
  return { positions: Float32Array.from(positions), index: Uint32Array.from(index), stations: Int16Array.from(stations) };
}

/** The wing's meshes: the box's two skins and two webs, coloured by station; the skin ahead of the box and behind it, and the ribs,
 * which carry no colour; all in the case's shape when one is given, else as built. */
export function wingMeshes(views: WingViews, shape: WingShape | null): WingMesh[] {
  const { airfoil } = views;
  const zUpper = (x: number) => heightAt(airfoil.x, airfoil.upper, x), zLower = (x: number) => heightAt(airfoil.x, airfoil.lower, x);
  const chord = airfoil.x[airfoil.x.length - 1];
  const members = new Map((views.members ?? []).map((m) => [m.name, m]));
  const coloured = (name: WingMemberName) => (k: number) => (members.get(name)?.margin[k] ?? null) === null ? -1 : k;
  const none = () => -1;
  const meshes: WingMesh[] = [];
  for (const [name, z, top] of [["upper skin", zUpper, true], ["lower skin", zLower, false]] as const) {
    const [x0, x1] = extent(views, name);
    meshes.push({ key: name, part: { kind: "member", name, station: null }, top, ...sheet(views, shape, chordPoints(airfoil.x, x0, x1), z, coloured(name)) });
    meshes.push({ key: `${top ? "upper" : "lower"} leading edge`, part: { kind: "outside", edge: "leading" }, top,
      ...sheet(views, shape, chordPoints(airfoil.x, 0, x0), z, none) });
    meshes.push({ key: `${top ? "upper" : "lower"} trailing edge`, part: { kind: "outside", edge: "trailing" }, top,
      ...sheet(views, shape, chordPoints(airfoil.x, x1, chord), z, none) });
  }
  for (const name of ["front web", "rear web"] as const) {
    const [x] = extent(views, name);
    meshes.push({ key: name, part: { kind: "member", name, station: null }, top: false, ...web(views, shape, x, coloured(name)) });
  }
  views.ribs.forEach((y, index) => meshes.push({ key: `rib ${index}`, part: { kind: "rib", index }, top: false, ...rib(views, shape, y) }));
  return meshes;
}

/** Strength used at ultimate load for a margin there: the share of the strength the ultimate load takes, 1 / (1 + margin), which is
 * how the colour scale reads (no number is stated from it). Null where nothing loads the wall. */
export function strengthUsed(margin: number | null): number | null {
  return margin === null || !Number.isFinite(margin) ? null : 1 / (1 + margin);
}

/** The colour scale of strength used, 0 to 100 %, as the approved mockup draws it (navy, blue, teal, yellow, orange, red); past 100 %
 * the wall fails and is drawn in the critical red. */
export const USED_STOPS: readonly [number, readonly [number, number, number]][] = [
  [0, [38, 70, 120]], [0.25, [45, 125, 190]], [0.5, [70, 185, 175]], [0.7, [225, 205, 95]], [0.85, [240, 150, 55]], [1, [225, 75, 60]],
];
export const FAILS_RGB: readonly [number, number, number] = [230, 103, 103];
export const NOT_WORKED_RGB: readonly [number, number, number] = [92, 96, 106];
export const NO_LOAD_RGB: readonly [number, number, number] = [58, 61, 68];

/** A station's colour from its margin, as red, green and blue from 0 to 255. */
export function marginRgb(margin: number | null): readonly [number, number, number] {
  const used = strengthUsed(margin);
  if (used === null) return NO_LOAD_RGB;
  if (used > 1) return FAILS_RGB;
  for (let i = 0; i + 1 < USED_STOPS.length; i++) {
    const [t0, c0] = USED_STOPS[i], [t1, c1] = USED_STOPS[i + 1];
    if (used <= t1) {
      const f = (used - t0) / (t1 - t0);
      return [0, 1, 2].map((j) => c0[j] + (c1[j] - c0[j]) * f) as unknown as [number, number, number];
    }
  }
  return USED_STOPS[USED_STOPS.length - 1][1];
}

/** The legend's bar, 0 to 100 % strength used. */
export const USED_GRADIENT = `linear-gradient(to right, ${USED_STOPS.map(([t, c]) => `rgb(${c.join(",")}) ${t * 100}%`).join(", ")})`;

/** A margin as the engine's drawing holds it, to four significant digits at most: three decimals up to 10, fewer above, so a margin
 * of 399.4 near the tip is not printed with digits the drawing does not have. */
export function drawnMargin(margin: number | null | undefined): string {
  if (margin === null || margin === undefined || !Number.isFinite(margin) || Math.abs(margin) < 10) return marginText(margin);
  return `${margin >= 0 ? "+" : "−"}${shown(Math.abs(margin), 4)}`;
}

/** A place along the span in words. */
export function spanPlace(views: WingViews, y: number, units: Record<string, string>): string {
  if (y === 0) return "at the root";
  if (y === views.half_span) return "at the tip";
  return `${shown(y, 3)} ${unitText(units.length)} from the root`;
}

/** A case named by its number and altitude, as the report lists it: "case 6, Positive high angle of attack, at 0 m". */
export function caseWords(report: WingReport, number: number, altitude: number): string {
  const c = report.cases.find((r) => r.number === number && r.altitude === altitude);
  return c ? `case ${number}, ${c.label}, at ${shown(altitude, 5)} ${report.units.altitude}` : `case ${number}`;
}

/** The station of a wall's lowest margin along the span: the first station holding it. */
function lowestOf(member: WingMember): number | null {
  let best: number | null = null;
  member.margin.forEach((m, i) => { if (m !== null && (best === null || m < (member.margin[best] as number))) best = i; });
  return best;
}

/** The words of a part clicked on the model or picked from its list: its name and its own values, every one the engine's. A wall says
 * its lowest ply margin at the station clicked and the case it comes from, then its lowest along the span; a rib says how the hand
 * calculation uses it and the lowest buckling margins of the bays either side in the case shown; the skin ahead of or behind the box
 * says that the hand calculation leaves it out. */
export function partWords(report: WingReport, views: WingViews, part: WingPart, caseIndex: number): { title: string; lines: string[] } {
  const u = report.units;
  if (part.kind === "outside") {
    return {
      title: part.edge === "leading" ? "Leading edge skin" : "Trailing edge skin",
      lines: [`The hand calculation works the box between the spars and leaves the skin ${part.edge === "leading" ? "ahead of" : "behind"} it out, so it has no margin here. The finite element check models it.`],
    };
  }
  if (part.kind === "rib") {
    const y = views.ribs[part.index];
    const title = y === 0 ? "Root rib" : y === views.half_span ? "Tip rib" : `Rib ${shown(y, 3)} ${unitText(u.length)} from the root`;
    const lines = ["The hand calculation takes the ribs as the ends of the bays the skins and webs buckle in; it does not work a rib's own load."];
    const c = views.cases[caseIndex];
    if (c) {
      const before = part.index > 0 ? views.ribs[part.index - 1] : y, after = part.index + 1 < views.ribs.length ? views.ribs[part.index + 1] : y;
      const near = views.stations.map((s, i) => (s >= before && s <= after ? i : -1)).filter((i) => i >= 0);
      const lowest = (values: (number | null)[]) => {
        const held = near.map((i) => values[i]).filter((v): v is number => v !== null);
        return held.length ? Math.min(...held) : null;
      };
      const skin = lowest(c.margins["skin buckling"]), webs = lowest(c.margins["web buckling"]);
      if (skin !== null || webs !== null) {
        lines.push(`In the bay${before !== y && after !== y ? "s either side" : ""}, ${caseWords(report, c.number, c.altitude)}: skin buckling lowest ${drawnMargin(skin)}, web buckling lowest ${drawnMargin(webs)} at ultimate load.`);
      }
    }
    return { title, lines };
  }
  const member = views.members?.find((m) => m.name === part.name);
  const title = MEMBER_WORDS[part.name];
  if (!member) return { title, lines: ["This run was made before the walls' margins were sent; work the wing again to see them."] };
  const lines: string[] = [];
  if (part.station !== null) {
    const i = part.station, m = member.margin[i], number = member.case[i], altitude = member.altitude[i];
    const place = spanPlace(views, views.stations[i], u);
    lines.push(m === null || number === null
      ? `${upper(place)}: no case loads it.`
      : `${upper(place)}: lowest ply margin ${drawnMargin(m)} at ultimate load, ${altitude === null ? `case ${number}` : caseWords(report, number, altitude)}.`);
  }
  const low = lowestOf(member);
  if (low !== null) {
    const number = member.case[low], altitude = member.altitude[low];
    lines.push(`Along the span its lowest is ${drawnMargin(member.margin[low])}, ${spanPlace(views, views.stations[low], u)}, in ${number === null ? "no case" : altitude === null ? `case ${number}` : caseWords(report, number, altitude)}.`);
  }
  return { title, lines };
}

const upper = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** The deformed shape in words, from the report's own tip values: "Case 6 at true scale: the tip rises 207.7 mm and twists 1.09° nose up." */
export function shapeWords(report: WingReport, caseIndex: number): string {
  const c = report.cases[caseIndex];
  if (!c) return "";
  const u = report.units;
  const rise = c.tip_deflection >= 0 ? "rises" : "drops", turn = c.tip_twist >= 0 ? "nose up" : "nose down";
  return `Case ${c.number} at true scale: the tip ${rise} ${shown(Math.abs(c.tip_deflection), 4)} ${unitText(u.deflection)} and twists ${shown(Math.abs(c.tip_twist), 3)}° ${turn}.`;
}

/** Where the verdict's lowest margin is on the model: the governing check's station and point, on the outer face of a skin (the
 * engine's point is on the skin's mid-surface) or on the web. Null when the report names no point. */
export function governingSpot(report: WingReport, views: WingViews): { x: number; y: number; z: number; words: string } | null {
  const g = report.governing;
  if (!g) return null;
  const check = report.cases.find((c) => c.number === g.case && c.altitude === g.altitude)?.checks[g.check];
  if (!check || check.station === null) return null;
  const [x, y, z] = checkSpot(views, check.member ?? "", check.station, check.point);
  return { x, y, z, words: `Lowest margin ${marginText(g.margin_ultimate)}` };
}

/** Where a check's point sits on the wing, x along the chord, y along the span and z up: on the skin's surface for a skin or a spar cap
 * (the engine's member names, "upper skin", "lower front spar cap"), at the web's own point for a web, the middle of the box at the
 * station when no point is kept. The governing spot and a mark of the chat (results plan, slice 5; ADR-0159) both sit here. */
export function checkSpot(views: WingViews, member: string, station: number, point: [number, number] | null): [number, number, number] {
  const [front, rear] = views.spars;
  const { airfoil } = views;
  const web = !/^(?:upper|lower)\b/.test(member) ? (/\bfront\b/.test(member) ? front : /\brear\b/.test(member) ? rear : null) : null;
  const x = point ? point[0] : web ?? (front + rear) / 2;
  const z = member.startsWith("upper") ? heightAt(airfoil.x, airfoil.upper, x)
    : member.startsWith("lower") ? heightAt(airfoil.x, airfoil.lower, x)
      : point ? point[1] : views.centroid[1];
  return [x, station, z];
}
