/** A stepped patch repair's parts as solids, their edges and their faces on a cut along the load (ADR-0158 amendment 1). Each part is one of
 * the engine's rectangles of the half slice, swept about the repair's middle as a ring or a disc, or a band across the panel's width
 * (`isRound`, `cutAcross` in `lib/repair-model.ts`). The cut is the plane y = `y`: what is in front of it is taken away, and the parts' own
 * faces on it are drawn. The plane y = 0 is the one the slice is solved on. Nothing here is a result; every size is the engine's.
 *
 * Lengths are the report's, the thickness drawn `frame.k` times. */
import type { RepairRegion, RepairReport } from "./repair";
import { cutAcross, innerAt, isRound, outerAt, type RepairFrame } from "./repair-model";

/** A part's face on the cut: from `x0` to `x1` along the load and `z0` to `z1` up, not yet stretched by `frame.k`. */
export type CutFace = { region: number; x0: number; x1: number; z0: number; z1: number };

/** How far a part reaches from the middle along the load on the plane y = `y`, from its inner edge to its outer one; null where the plane
 * misses it. */
export function reachOn(report: RepairReport, g: RepairRegion, frame: RepairFrame, y: number): [number, number] | null {
  if (Math.abs(y) > frame.b) return null;
  const chord = (r: number) => Math.sqrt(Math.max(r * r - y * y, 0));
  const outer = Math.min(isRound(report, g) ? chord(g.r1) : g.r1, frame.a);
  const inner = cutAcross(report) ? g.r0 : chord(g.r0); // a flush strip's middle is cut straight across, every other hole is round
  return outer - inner > 1e-9 * frame.a ? [inner, outer] : null;
}

/** The faces of every part on the cut y = `y`, each drawn once: two where the part has a hole there, else one through the middle. */
export function cutFaces(report: RepairReport, frame: RepairFrame, y: number): CutFace[] {
  return report.regions.flatMap((g, region) => {
    const reach = reachOn(report, g, frame, y);
    if (!reach) return [];
    const [inner, outer] = reach, z = { z0: g.z0, z1: g.z1 };
    return inner > 0 ? [{ region, x0: -outer, x1: -inner, ...z }, { region, x0: inner, x1: outer, ...z }] : [{ region, x0: -outer, x1: outer, ...z }];
  });
}

/** The angles a part is drawn at, once round: every 2.5°, and every angle where its edge turns a corner or a ring meets the panel's side. */
export function roundAngles(report: RepairReport, g: RepairRegion, frame: RepairFrame): number[] {
  const full = 2 * Math.PI, out = Array.from({ length: 145 }, (_, i) => (full * i) / 144);
  const four = (t: number) => out.push(t, Math.PI - t, Math.PI + t, full - t);
  const round = isRound(report, g);
  if (!round) four(Math.atan2(frame.b, Math.min(g.r1, frame.a)));
  if (cutAcross(report) && g.r0 > 0) four(Math.atan2(frame.b, g.r0));
  for (const r of round ? [g.r0, g.r1] : [g.r0]) {
    if (r > frame.b) four(Math.asin(frame.b / r));
    if (r > frame.a) four(Math.acos(frame.a / r));
  }
  return out.sort((p, q) => p - q).filter((t, i) => i === 0 || t - out[i - 1] > 1e-9);
}

/** Triangles with the direction each faces, three corners each. */
export type Solid = { positions: Float32Array; normals: Float32Array };

/** A part as a closed solid: its top, its bottom, its outer wall and, where it has a hole, its inner wall. */
export function solidOf(report: RepairReport, g: RepairRegion, frame: RepairFrame): Solid {
  const pos: number[] = [], nor: number[] = [], T = roundAngles(report, g, frame), z0 = g.z0 * frame.k, z1 = g.z1 * frame.k;
  const at = (r: number, t: number, z: number) => [r * Math.cos(t), r * Math.sin(t), z];
  const quad = (a: number[], b: number[], c: number[], d: number[], n: number[]) => { for (const p of [a, b, c, a, c, d]) { pos.push(...p); nor.push(...n); } };
  const eps = 1e-9 * frame.a;
  for (let j = 0; j + 1 < T.length; j++) {
    const s = T[j], t = T[j + 1], mid = (s + t) / 2, os = outerAt(report, g, frame, s), ot = outerAt(report, g, frame, t), is = innerAt(report, g, frame, s), it = innerAt(report, g, frame, t);
    if (os - is < eps && ot - it < eps) continue;
    quad(at(is, s, z1), at(os, s, z1), at(ot, t, z1), at(it, t, z1), [0, 0, 1]);
    quad(at(it, t, z0), at(ot, t, z0), at(os, s, z0), at(is, s, z0), [0, 0, -1]);
    // a wall faces square to its own chord: a ring's nearly its radius, a straight edge's its one direction
    const wall = (r0: number, r1: number, way: 1 | -1) => {
      const p = at(r0, s, 0), q = at(r1, t, 0), n = [q[1] - p[1], p[0] - q[0]], long = Math.hypot(n[0], n[1]);
      if (!(long > eps)) return;
      const out = Math.sign(n[0] * Math.cos(mid) + n[1] * Math.sin(mid)) * way, normal = [(out * n[0]) / long, (out * n[1]) / long, 0];
      if (way === 1) quad([p[0], p[1], z0], [q[0], q[1], z0], [q[0], q[1], z1], [p[0], p[1], z1], normal);
      else quad([q[0], q[1], z0], [p[0], p[1], z0], [p[0], p[1], z1], [q[0], q[1], z1], normal);
    };
    wall(os, ot, 1);
    if (g.r0 > 0) wall(is, it, -1);
  }
  return { positions: Float32Array.from(pos), normals: Float32Array.from(nor) };
}

/** A part's real edges behind the cut y = `y`, as pairs of points: round its top and its bottom, up each corner of its outside, and round
 * its faces on the cut. */
export function edgesOf(report: RepairReport, region: number, frame: RepairFrame, y: number): Float32Array {
  const g = report.regions[region], out: number[] = [], T = roundAngles(report, g, frame), levels = [g.z0 * frame.k, g.z1 * frame.k], eps = 1e-9 * frame.a;
  const line = (p: number[], q: number[]) => { // what of it lies behind the cut
    if (p[1] < y - eps && q[1] < y - eps) return;
    const meet = (from: number[], to: number[]) => { const f = (y - from[1]) / (to[1] - from[1]); return from.map((v, k) => v + (to[k] - v) * f); };
    out.push(...(p[1] < y - eps ? meet(q, p) : p), ...(q[1] < y - eps ? meet(p, q) : q));
  };
  const ring = (radius: (t: number) => number) => {
    for (let j = 0; j + 1 < T.length; j++) for (const z of levels) {
      const [p, q] = [T[j], T[j + 1]].map((t) => [radius(t) * Math.cos(t), radius(t) * Math.sin(t), z]);
      if (Math.hypot(q[0] - p[0], q[1] - p[1]) > eps) line(p, q);
    }
  };
  ring((t) => outerAt(report, g, frame, t));
  if (g.r0 > 0) ring((t) => innerAt(report, g, frame, t));
  const up = (x: number, w: number) => { if (w >= y - eps) out.push(x, w, levels[0], x, w, levels[1]); };
  const corners = [...(isRound(report, g) ? [] : [Math.min(g.r1, frame.a)]), ...(cutAcross(report) && g.r0 > 0 ? [g.r0] : [])];
  for (const x of corners) for (const w of [-frame.b, frame.b]) { up(x, w); up(-x, w); }
  const reach = y > -frame.b + eps ? reachOn(report, g, frame, y) : null; // at the panel's own front edge nothing is cut
  if (reach) {
    const [inner, outer] = reach;
    for (const [x0, x1] of inner > 0 ? [[-outer, -inner], [inner, outer]] : [[-outer, outer]]) {
      for (const z of levels) out.push(x0, y, z, x1, y, z);
      out.push(x0, y, levels[0], x0, y, levels[1], x1, y, levels[0], x1, y, levels[1]);
    }
  }
  return Float32Array.from(out);
}

/** The float written where a face has no value: any real one is above it. */
export const NO_VALUE = -1e30;
/** A part's face on the cut as triangles, two for each cell of a block of values, both halves of the slice: each corner has its cell's own
 * value and its place in the cell, from 0 to 1 each way (−1 where the cell is not an element, so no mesh line is drawn). `cells` is each
 * pair of triangles' cell and its middle; empty where the face has no cells. */
export type Cap = { positions: Float32Array; values: Float32Array; corners: Float32Array; cells: { index: number; at: [number, number, number] }[] };
export type CapBlock = { r: readonly number[]; z: readonly number[]; columns: number; values: readonly number[] | null; solved: boolean };

/** A part's face on the cut y = `y`: the block's cells on the plane the slice is solved on, y = 0, the face plain anywhere else. The half
 * slice is solved, so each cell is drawn twice, the second its mirror image. */
export function capOf(report: RepairReport, region: number, frame: RepairFrame, y: number, block: CapBlock | null): Cap {
  const pos: number[] = [], val: number[] = [], uv: number[] = [], cells: Cap["cells"] = [];
  const quad = (x0: number, x1: number, z0: number, z1: number, value: number, element: boolean) => {
    const p = [[x0, z0, 0, 0], [x1, z0, 1, 0], [x1, z1, 1, 1], [x0, z1, 0, 1]];
    for (const i of [0, 1, 2, 0, 2, 3]) { pos.push(p[i][0], y, p[i][1]); val.push(value); if (element) uv.push(p[i][2], p[i][3]); else uv.push(-1, -1); }
  };
  if (block && y === 0) {
    const layers = block.z.length - 1;
    for (const side of [1, -1] as const) for (let j = 0; j < layers; j++) for (let i = 0; i < block.columns; i++) {
      const index = j * block.columns + i, a = side * block.r[i], b = side * block.r[i + 1], z0 = block.z[j] * frame.k, z1 = block.z[j + 1] * frame.k;
      if (a === b) continue;
      quad(a, b, z0, z1, block.values?.[index] ?? NO_VALUE, block.solved);
      cells.push({ index, at: [(a + b) / 2, y, (z0 + z1) / 2] });
    }
  } else for (const f of cutFaces(report, frame, y)) if (f.region === region) quad(f.x0, f.x1, f.z0 * frame.k, f.z1 * frame.k, NO_VALUE, false);
  return { positions: Float32Array.from(pos), values: Float32Array.from(val), corners: Float32Array.from(uv), cells };
}
/** The cell a triangle of the face belongs to; null where it has none. */
export const cellAt = (cap: Cap, face: number) => cap.cells[Math.floor(face / 2)] ?? null;
