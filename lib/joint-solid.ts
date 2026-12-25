import { BANDS } from "./part-field";
import { shown, unitText } from "./repair";

/** The solved mesh of a joint's check as the page draws it (ADR-0231 amendment 5): the report's `view`, the finest mesh's bricks on
 * their lattice with each brick's mean stresses. Every value is the solver's; the page places, colours and words. */

export type SolidRegion = "load_out" | "adhesive" | "load_in";
export type JointSolidPart = { region: SolidRegion; cells: number[]; axial: number[]; shear: number[]; peel: number[]; equivalent: number[]; shear_strain?: number[] };
export type JointSolidView = {
  xs: number[]; ys: number[]; zs: number[]; parts: JointSolidPart[];
  /** The half of a double lap that was solved (ADR-0231 amendment 6), its heights from the middle plane of the part in its middle: the
   * page draws the other half as the same turned over. */
  mirrored?: boolean;
  setup: { held: { x: number; region?: SolidRegion }; held_across: { x: number; y: number }; held_through: { z: number }; pulled: { x: number; region?: SolidRegion; traction: number } };
};

const isNumbers = (value: unknown): value is number[] => Array.isArray(value) && value.every((v) => typeof v === "number" && Number.isFinite(v));
const REGIONS: readonly SolidRegion[] = ["load_out", "adhesive", "load_in"];

/** The view as the report holds it, or null where it is not one the page can draw. */
export function readSolidView(payload: unknown): JointSolidView | null {
  if (typeof payload !== "object" || payload === null) return null;
  const p = payload as Record<string, unknown>;
  if (!isNumbers(p.xs) || !isNumbers(p.ys) || !isNumbers(p.zs) || p.xs.length < 2 || p.ys.length < 2 || p.zs.length < 2 || !Array.isArray(p.parts)) return null;
  const nx = p.xs.length - 1, ny = p.ys.length - 1, nz = p.zs.length - 1;
  for (const part of p.parts as Record<string, unknown>[]) {
    if (typeof part !== "object" || part === null || !REGIONS.includes(part.region as SolidRegion) || !isNumbers(part.cells) || part.cells.length % 3) return null;
    const count = part.cells.length / 3;
    for (const key of ["axial", "shear", "peel", "equivalent"]) if (!isNumbers(part[key]) || (part[key] as number[]).length !== count) return null;
    if (part.shear_strain !== undefined && (!isNumbers(part.shear_strain) || part.shear_strain.length !== count)) return null;
    for (let c = 0; c < part.cells.length; c += 3) {
      const [i, j, k] = [part.cells[c], part.cells[c + 1], part.cells[c + 2]];
      if (!(Number.isInteger(i) && i >= 0 && i < nx && Number.isInteger(j) && j >= 0 && j < ny && Number.isInteger(k) && k >= 0 && k < nz)) return null;
    }
  }
  const s = p.setup as Record<string, Record<string, unknown>> | undefined;
  if (p.mirrored !== undefined && typeof p.mirrored !== "boolean") return null;
  if (!s || typeof s.held?.x !== "number" || typeof s.pulled?.x !== "number" || typeof s.pulled?.traction !== "number"
    || typeof s.held_across?.y !== "number" || typeof s.held_through?.z !== "number") return null;
  return payload as JointSolidView;
}

export type SolidDisplay = "shear" | "peel" | "equivalent" | "strain" | "axial" | "materials";
export type SolidLook = "whole" | "apart";
export const SOLID_LOOKS: { id: SolidLook; label: string }[] = [{ id: "whole", label: "As built" }, { id: "apart", label: "Bondline apart" }];

/** The part the model rests on, whose lower face is at height 0: the one held, which of a double lap is the part in its middle. */
const lowerOf = (view: JointSolidView): SolidRegion => view.setup.held.region ?? "load_out";
const upperOf = (view: JointSolidView): SolidRegion => (lowerOf(view) === "load_out" ? "load_in" : "load_out");

const partOf = (view: JointSolidView, region: SolidRegion) => view.parts.find((p) => p.region === region) ?? null;

/** What can be shown: the adhesive's own stresses first, its shear strain where the report holds it, then the stress along the joint
 * in every part, and the materials alone. */
export function solidDisplays(view: JointSolidView): { id: SolidDisplay; label: string }[] {
  const glue = partOf(view, "adhesive");
  return [
    ...(glue ? [{ id: "shear" as const, label: "Adhesive shear stress" }, { id: "peel" as const, label: "Adhesive peel stress" },
      { id: "equivalent" as const, label: "Adhesive equivalent stress" }] : []),
    ...(glue?.shear_strain ? [{ id: "strain" as const, label: "Adhesive shear strain" }] : []),
    { id: "axial", label: "Stress along the joint" }, { id: "materials", label: "Materials" },
  ];
}

/** A part's bricks' values of what is shown, or null where that part is drawn plain. */
export function shownValues(part: JointSolidPart, display: SolidDisplay): number[] | null {
  if (display === "axial") return part.axial;
  if (display === "materials" || part.region !== "adhesive") return null;
  return display === "shear" ? part.shear : display === "peel" ? part.peel : display === "equivalent" ? part.equivalent : part.shear_strain ?? null;
}

export type SolidScale = { title: string; unit: string; low: number; high: number; note: string };

/** The twelve bands' ends for what is shown: the lowest and the highest brick, with zero kept in a scale that does not cross it. */
export function solidScale(view: JointSolidView, display: SolidDisplay, stressUnit: string): SolidScale | null {
  if (display === "materials") return null;
  let low = Infinity, high = -Infinity;
  for (const part of view.parts) for (const v of shownValues(part, display) ?? []) { if (v < low) low = v; if (v > high) high = v; }
  if (!(high > low)) return null;
  if (low > 0) low = 0;
  if (high < 0) high = 0;
  const unit = display === "strain" ? "" : unitText(stressUnit);
  const each = "Each brick's mean. ";
  const words: Record<Exclude<SolidDisplay, "materials">, [string, string]> = {
    shear: ["Adhesive shear stress", `${each}Highest near each step's ends; at a square corner the value at a point keeps rising as the mesh is refined.`],
    peel: ["Adhesive peel stress", `${each}Through the bondline's thickness: pulling apart where it is above zero, pressing together below.`],
    equivalent: ["Adhesive equivalent stress", `${each}The von Mises stress of the adhesive, an isotropic material.`],
    strain: ["Adhesive shear strain", `${each}The shear stress over the adhesive's shear modulus: elastic, no yielding in this model.`],
    axial: ["Stress along the joint", `${each}The load passes from one adherend to the other step by step.`],
  };
  return { title: words[display][0], unit, low, high, note: words[display][1] };
}

/** The legend's thirteen values, the band edges, highest first. */
export function solidTicks(scale: SolidScale): string[] {
  return Array.from({ length: BANDS.length + 1 }, (_, i) => shown(scale.high - (i * (scale.high - scale.low)) / BANDS.length, 3));
}

export const bandOfValue = (value: number, scale: SolidScale): number =>
  Math.min(BANDS.length - 1, Math.max(0, Math.floor(((value - scale.low) / (scale.high - scale.low)) * BANDS.length)));

/** The parts' own colours where no result is shown, the same in every joint and patch, and the quiet tones they take beside one, so that
 * only a value is in colour (ADR-0063 amendment 6). */
export const SOLID_PLAIN: Record<SolidRegion, string> = { load_out: "#6f9bc8", adhesive: "#e2a83b", load_in: "#b8bec7" };
export const SOLID_QUIET: Record<SolidRegion, string> = { load_out: "#ccd0d6", adhesive: "#b3b0a8", load_in: "#ccd0d6" };

/** How the parts are placed. As built, every brick where it is. Bondline apart: the load-in adherend lifted off, and the adhesive
 * drawn `glue` times its thickness in the opening, so the bondline can be seen; said beside the picture. */
export type SolidPlacing = { lift: number; glue: number };
export const GLUE_DRAWN = 5;

function glueColumns(view: JointSolidView): Map<number, { base: number; thick: number }> {
  const columns = new Map<number, { base: number; thick: number }>();
  const glue = partOf(view, "adhesive");
  if (!glue) return columns;
  const tops = new Map<number, number>();
  for (let c = 0; c < glue.cells.length; c += 3) {
    const i = glue.cells[c], k = glue.cells[c + 2];
    const found = columns.get(i);
    if (!found || view.zs[k] < found.base) columns.set(i, { base: view.zs[k], thick: 0 });
    tops.set(i, Math.max(tops.get(i) ?? -Infinity, view.zs[k + 1]));
  }
  for (const [i, column] of columns) column.thick = (tops.get(i) ?? column.base) - column.base;
  return columns;
}

export function placing(view: JointSolidView, look: SolidLook): SolidPlacing {
  if (look === "whole") return { lift: 0, glue: 1 };
  const thick = Math.max(0, ...[...glueColumns(view).values()].map((c) => c.thick));
  const whole = view.zs[view.zs.length - 1] - view.zs[0];
  return { lift: Math.max(2 * GLUE_DRAWN * thick, 0.6 * whole), glue: GLUE_DRAWN };
}

export type SolidSkin = {
  region: SolidRegion;
  /** four corners a face, so a face can hold its brick's one colour */
  positions: Float32Array; index: Uint32Array;
  /** each face's brick, as its place in the part's lists */
  brick: Uint32Array;
  /** the faces' edges as line segments: the mesh as it was solved */
  edges: Float32Array;
  /** the faces where the adhesive meets an adherend (the adhesive's part only): four corners a face */
  bonded: Float32Array;
};

/** Each part's outer faces: a brick's face is drawn where no brick of the same part lies behind it, so the parts can be lifted apart
 * and still be closed. */
export function solidSkins(view: JointSolidView, place: SolidPlacing): SolidSkin[] {
  const { xs, ys, zs } = view;
  const ny = ys.length - 1, nz = zs.length - 1;
  const key = (i: number, j: number, k: number) => (i * (ny + 2) + j + 1) * (nz + 2) + k + 1;
  const owner = new Map<number, SolidRegion>();
  for (const part of view.parts) for (let c = 0; c < part.cells.length; c += 3) owner.set(key(part.cells[c], part.cells[c + 1], part.cells[c + 2]), part.region);
  const columns = glueColumns(view);
  const lower = lowerOf(view);
  const height = (region: SolidRegion, i: number, z: number): number => {
    if (region === lower) return z;
    if (region !== "adhesive") return z + place.lift;
    const column = columns.get(i);
    if (!column) return z;
    return column.base + (z - column.base) * place.glue + (place.lift - (place.glue - 1) * column.thick) / 2;
  };
  const FACES: [number, number, number][] = [[-1, 0, 0], [1, 0, 0], [0, -1, 0], [0, 1, 0], [0, 0, -1], [0, 0, 1]];
  return view.parts.map((part) => {
    const positions: number[] = [], brick: number[] = [], bonded: number[] = [];
    for (let c = 0, b = 0; c < part.cells.length; c += 3, b++) {
      const i = part.cells[c], j = part.cells[c + 1], k = part.cells[c + 2];
      const x = [xs[i], xs[i + 1]], y = [ys[j], ys[j + 1]], z = [height(part.region, i, zs[k]), height(part.region, i, zs[k + 1])];
      for (const [di, dj, dk] of FACES) {
        const behind = owner.get(key(i + di, j + dj, k + dk));
        if (behind === part.region || (view.mirrored && dk < 0 && k === 0)) continue; // of a double lap the other half lies behind its middle plane
        let corners: number[];
        if (di) { const X = x[di > 0 ? 1 : 0]; corners = [X, y[0], z[0], X, y[1], z[0], X, y[1], z[1], X, y[0], z[1]]; }
        else if (dj) { const Y = y[dj > 0 ? 1 : 0]; corners = [x[0], Y, z[0], x[1], Y, z[0], x[1], Y, z[1], x[0], Y, z[1]]; }
        else { const Z = z[dk > 0 ? 1 : 0]; corners = [x[0], y[0], Z, x[1], y[0], Z, x[1], y[1], Z, x[0], y[1], Z]; }
        positions.push(...corners);
        brick.push(b);
        if (part.region === "adhesive" && dk && behind) bonded.push(...corners);
      }
    }
    if (view.mirrored) { // the other half, the same turned over
      const over = (points: number[]) => points.concat(points.map((v, n) => (n % 3 === 2 ? -v : v)));
      const [allPositions, allBonded] = [over(positions), over(bonded)];
      return skinOf(part.region, allPositions, [...brick, ...brick], allBonded);
    }
    return skinOf(part.region, positions, brick, bonded);
  });
}

/** A part's faces as the page draws them: four corners each, their edges, and which brick each is of. */
function skinOf(region: SolidRegion, positions: number[], brick: number[], bonded: number[]): SolidSkin {
  const faces = brick.length;
  const index = new Uint32Array(6 * faces), edges = new Float32Array(24 * faces);
  for (let f = 0; f < faces; f++) {
    index.set([4 * f, 4 * f + 1, 4 * f + 2, 4 * f, 4 * f + 2, 4 * f + 3], 6 * f);
    for (let e = 0; e < 4; e++) {
      const a = 12 * f + 3 * e, b = 12 * f + 3 * ((e + 1) % 4);
      edges.set([positions[a], positions[a + 1], positions[a + 2], positions[b], positions[b + 1], positions[b + 2]], 24 * f + 6 * e);
    }
  }
  return { region, positions: new Float32Array(positions), index, brick: new Uint32Array(brick), edges, bonded: new Float32Array(bonded) };
}

/** Each face's colour for what is shown, as red, green and blue from 0 to 255 at each of its four corners: its brick's band, or the
 * part's own tone where that part has no value of what is shown. */
export function skinColours(view: JointSolidView, skin: SolidSkin, display: SolidDisplay, scale: SolidScale | null): Uint8Array {
  const part = partOf(view, skin.region)!;
  const values = scale ? shownValues(part, display) : null;
  const rgb = (hex: string): [number, number, number] => [parseInt(hex.slice(1, 3), 16), parseInt(hex.slice(3, 5), 16), parseInt(hex.slice(5, 7), 16)];
  const bands = BANDS.map(rgb), plain = rgb((scale ? SOLID_QUIET : SOLID_PLAIN)[skin.region]);
  const colours = new Uint8Array(12 * skin.brick.length);
  for (let f = 0; f < skin.brick.length; f++) {
    const c = values && scale ? bands[bandOfValue(values[skin.brick[f]], scale)] : plain;
    for (let v = 0; v < 4; v++) colours.set(c, 12 * f + 3 * v);
  }
  return colours;
}

export type SolidMarks = {
  /** where the pull's arrows start, on the pulled part's end face; they point away from the joint, `way` along it */
  pulled: [number, number, number][];
  way: 1 | -1;
  /** where the end face is held along the joint, on the other part's far end */
  held: [number, number, number][];
  /** where the outer face is held through the thickness; none of a double lap, whose middle plane its other half holds */
  through: [number, number, number][];
  /** the line held across the width, at mid-width of the held end */
  across: [[number, number, number], [number, number, number]];
};

/** Where the supports and the load are drawn, from the report's setup and the bricks that reach each end. */
export function solidMarks(view: JointSolidView, place: SolidPlacing): SolidMarks {
  const { xs, ys, zs } = view;
  const span = (region: SolidRegion, column: number): [number, number] => {
    const part = partOf(view, region);
    let low = Infinity, high = -Infinity;
    if (part) for (let c = 0; c < part.cells.length; c += 3) if (part.cells[c] === column) { low = Math.min(low, zs[part.cells[c + 2]]); high = Math.max(high, zs[part.cells[c + 2] + 1]); }
    return Number.isFinite(low) ? [low, high] : [zs[0], zs[zs.length - 1]];
  };
  const width = ys[ys.length - 1] - ys[0];
  const across = [0.2, 0.5, 0.8].map((f) => ys[0] + f * width);
  const grid = ([low, high]: [number, number], x: number, lift: number): [number, number, number][] =>
    across.flatMap((y) => [0.3, 0.7].map((f): [number, number, number] => [x, y, low + f * (high - low) + lift]));
  const way = view.setup.pulled.x > view.setup.held.x ? 1 : -1, ends = way > 0 ? [0, xs.length - 2] : [xs.length - 2, 0]; // the columns at the held end and the pulled one
  const both = (points: [number, number, number][]) => (view.mirrored ? points.concat(points.map(([x, y, z]): [number, number, number] => [x, y, -z])) : points);
  const [heldLow, heldHigh] = span(lowerOf(view), ends[0]);
  const along = [0.1, 0.3, 0.5, 0.7, 0.9].map((f) => xs[0] + f * (xs[xs.length - 1] - xs[0]));
  const under = new Set<number>(); // the columns with a brick on the outer face
  for (const part of view.parts) for (let c = 0; c < part.cells.length; c += 3) if (part.cells[c + 2] === 0) under.add(part.cells[c]);
  const column = (x: number) => Math.max(0, Math.min(xs.length - 2, xs.findIndex((v) => v > x) - 1));
  return {
    pulled: both(grid(span(upperOf(view), ends[1]), view.setup.pulled.x, place.lift)), way,
    held: both(grid([heldLow, heldHigh], view.setup.held.x, 0)),
    through: view.mirrored ? [] : along.filter((x) => under.has(column(x))).map((x): [number, number, number] => [x, ys[0] + width / 2, view.setup.held_through.z]),
    across: [[view.setup.held_across.x, view.setup.held_across.y, view.mirrored ? -heldHigh : heldLow], [view.setup.held_across.x, view.setup.held_across.y, heldHigh]],
  };
}

/** The box the picture frames: the lattice's ends, with the lift. */
export function solidBox(view: JointSolidView, place: SolidPlacing): { min: [number, number, number]; max: [number, number, number] } {
  const { xs, ys, zs } = view;
  const top = zs[zs.length - 1] + place.lift;
  return { min: [xs[0], ys[0], view.mirrored ? -top : zs[0]], max: [xs[xs.length - 1], ys[ys.length - 1], top] };
}

export type SolidSetupLine = { key: "supports" | "load" | "bonding"; label: string; words: string };

/** The model's setup in words, each thing apart: how it is held, how it is loaded, and how its parts are joined. */
export function solidSetupWords(view: JointSolidView, report: { load: number; load_is: string; units: { force: string; stress: string } },
  names: { load_in: string; load_out: string }): SolidSetupLine[] {
  const lower = (name: string) => (name.startsWith("The ") ? `the ${name.slice(4)}` : name);
  const of = (name: string) => `${name}${name.endsWith("s") ? "'" : "'s"}`;
  const held = names[lowerOf(view) as "load_in" | "load_out"], pulled = names[upperOf(view) as "load_in" | "load_out"];
  return [
    { key: "supports", label: "Supports", words: view.mirrored
      ? `${of(held)} end face is held along the joint, and one line at its mid-width across the width. The joint is the same on both sides of ${of(lower(held))} middle plane, so half of it was solved with that plane held through the thickness; the other half is drawn as the same.`
      : `${of(held)} end face is held along the joint. Its outer face is held through the thickness, and one line at mid-width of the held end is held across the width.` },
    { key: "load", label: "Load", words: `Tension of ${shown(Math.abs(report.load))} ${unitText(report.units.force)} (${report.load_is}) on ${of(lower(pulled))} end face${view.mirrored ? "s together" : ""}, as an even pull of ${shown(Math.abs(view.setup.pulled.traction))} ${unitText(report.units.stress)}.` },
    { key: "bonding", label: "Bonding", words: "The adhesive's bricks share their corners with both adherends: bonded, with no sliding and no contact to open. Before each riser a gap is left free of adhesive." },
  ];
}

/** How many bricks each part has, as the legend lists them. */
export function solidCounts(view: JointSolidView): Record<SolidRegion, number> {
  const counts: Record<SolidRegion, number> = { load_out: 0, adhesive: 0, load_in: 0 };
  for (const part of view.parts) counts[part.region] = part.cells.length / 3;
  return counts;
}

/** How many times its real thickness the model is drawn: 1 until the joint is more than forty times as long as it is thick, then a
 * whole number that brings it back to about twenty-five; said beside the picture when it is not 1. */
export function thicknessDrawn(view: JointSolidView): number {
  const long = view.xs[view.xs.length - 1] - view.xs[0], thick = (view.zs[view.zs.length - 1] - view.zs[0]) * (view.mirrored ? 2 : 1);
  return thick > 0 && long / thick > 40 ? Math.ceil(long / thick / 25) : 1;
}
