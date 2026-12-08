import type { Fields } from "./studio-api";
import { niceStep } from "./followed-curve";
import { hasFaces, LAMINATE_COLUMNS, PROBE_COLUMNS, probeScales, probeTable, shownValue } from "./studio-fields";

/** A ply stress through the laminate's thickness at one element (ADR-0066 amendment 5): the probe table's own values, at the element's
 * centroid with no averaging, placed at the height of each ply's faces, bottom ply first. The page draws the curve the shell's theory gives
 * between them and computes no value of its own: a membrane's ply carries one value through its thickness; a shell's in-plane stress is
 * straight through each ply; its shear through the thickness is the quadratic through the ply's two faces and its middle, which the
 * package writes for the purpose. */
export const THROUGH_COLUMNS = ["S11", "S22", "S12", "S13", "S23", "SX", "SY", "SXY", "SXZ", "SYZ"] as const;
export type ThroughColumn = (typeof THROUGH_COLUMNS)[number];
const SYMBOLS: Record<ThroughColumn, string> = { S11: "σ₁", S22: "σ₂", S12: "τ₁₂", S13: "τ₁₃", S23: "τ₂₃", SX: "σx", SY: "σy", SXY: "τxy", SXZ: "τxz", SYZ: "τyz" };
const SHEAR_THROUGH: ReadonlySet<string> = new Set(["S13", "S23", "SXZ", "SYZ"]);

export type ThroughPly = {
  ply: number; angle: number; z0: number; z1: number;
  /** The values the page holds: one for a membrane's ply, the bottom and top face for a shell's, and the middle between them for a shell's
   * shear through the thickness when the package wrote it. */
  points: { z: number; value: number; where: "ply" | "bottom" | "middle" | "top" }[];
  shape: "constant" | "straight" | "quadratic";
};
export type ThroughProfile = { column: ThroughColumn; symbol: string; unit: string; plies: ThroughPly[]; height: number; length: string;
  /** Whether the plies are drawn at their thickness, or each the same when the result does not state one thickness for every element. */
  scaled: boolean; laminate: boolean; note: string };

/** The columns a result can draw through the thickness, in the axes asked for: the fibre axes' σ₁ σ₂ τ₁₂ (τ₁₃ τ₂₃ on a shell) or the
 * laminate axes' σx σy τxy (τxz τyz on a shell). */
export function throughColumns(fields: Fields, laminate: boolean): ThroughColumn[] {
  const ply = fields.element.ply;
  const shear = laminate ? !!ply.transverse_shear_xy : !!ply.transverse_shear_12;
  return (laminate ? ["SX", "SY", "SXY", "SXZ", "SYZ"] : ["S11", "S22", "S12", "S13", "S23"]).filter((c) => !SHEAR_THROUGH.has(c) || shear) as ThroughColumn[];
}

/** One column's values through the thickness at an element, or null when the result does not hold it. */
export function throughProfile(fields: Fields, element: number, column: ThroughColumn): ThroughProfile | null {
  const laminate = (LAMINATE_COLUMNS as readonly string[]).includes(column);
  if (!throughColumns(fields, laminate).includes(column)) return null;
  const table = probeTable(fields, element);
  const at = laminate ? LAMINATE_COLUMNS.indexOf(column) : PROBE_COLUMNS.indexOf(column);
  const scales = probeScales(fields), scale = (laminate ? scales.laminate : scales.values)[at];
  const shown = (v: number | null): number => shownValue(v, scale) ?? 0;
  const thickness = fields.mesh.ply_thickness;
  const scaled = Array.isArray(thickness) && thickness.length === fields.mesh.plies && thickness.every((t) => t > 0);
  const heights = scaled ? thickness! : Array.from({ length: fields.mesh.plies }, () => 1);
  const height = heights.reduce((sum, t) => sum + t, 0);
  const faces = hasFaces(fields);
  const shear = SHEAR_THROUGH.has(column);
  const middle = shear ? (laminate ? fields.element.ply.transverse_shear_xy_middle : fields.element.ply.transverse_shear_12_middle) : undefined;
  const component = column === "S13" || column === "SXZ" ? 0 : 1;
  let z = -height / 2;
  const plies: ThroughPly[] = heights.map((t, k) => {
    const z0 = z, z1 = z + t;
    z = z1;
    const rows = table.rows.filter((r) => r.ply === k + 1);
    const value = (row: (typeof rows)[number]) => shown((laminate ? row.laminate : row.values)[at]);
    if (!faces) return { ply: k + 1, angle: fields.mesh.angles[k], z0, z1, points: [{ z: (z0 + z1) / 2, value: value(rows[0]), where: "ply" }], shape: "constant" };
    const [bottom, top] = [rows.find((r) => r.face === "bottom") ?? rows[0], rows.find((r) => r.face === "top") ?? rows[rows.length - 1]];
    const mid = middle?.[element]?.[k]?.[component];
    const points: ThroughPly["points"] = [{ z: z0, value: value(bottom), where: "bottom" },
      ...(typeof mid === "number" ? [{ z: (z0 + z1) / 2, value: shown(mid), where: "middle" as const }] : []), { z: z1, value: value(top), where: "top" }];
    return { ply: k + 1, angle: fields.mesh.angles[k], z0, z1, points, shape: points.length === 3 ? "quadratic" : "straight" };
  });
  const length = scaled ? fields.labels.length : "ply";
  const curved = plies.some((p) => p.shape === "quadratic");
  const note = [
    `Element ${table.label} at its centroid, no averaging, ${laminate ? "laminate axes x and y" : "each ply in its fibre axes"}; z from the laminate's middle, ply 1 at the bottom.`,
    !faces ? "A membrane ply carries one value through its thickness." : shear
      ? curved ? "Through each ply the shear is the parabola through its two faces and its middle, as the plies' equilibrium gives it."
        : "Drawn straight between the ply faces: solve again for the curve through each ply."
      : "Through each ply the in-plane stress is straight between its faces, as the shell's theory gives it.",
    scaled ? "" : "Each ply is drawn the same height: this result does not state one ply thickness for every element.",
  ].filter(Boolean).join(" ");
  return { column, symbol: SYMBOLS[column], unit: fields.labels.stress, plies, height, length, scaled, laminate, note };
}

export type ThroughLayout = {
  width: number; height: number; left: number; right: number; top: number; bottom: number;
  /** each ply's band, bottom first, with its label when the band is tall enough to hold one */
  bands: { ply: number; y0: number; y1: number; label: string | null }[];
  path: string;
  dots: { x: number; y: number; title: string; ply: number; where: string }[];
  xTicks: { x: number; label: string }[]; yTicks: { y: number; label: string }[];
  zero: number | null;
};

/** The point of the quadratic through (0, a), (0.5, m), (1, b) at t. */
const quadratic = (a: number, m: number, b: number, t: number) => a * (1 - t) * (1 - 2 * t) + 4 * m * t * (1 - t) + b * t * (2 * t - 1);

/** The profile laid out for drawing, z upward and the value across, the plies as bands. */
export function throughLayout(profile: ThroughProfile, print: (value: number) => string, width = 360, height = 260): ThroughLayout {
  const left = 58, right = 64, top = 10, bottom = 34;
  const values = profile.plies.flatMap((p) => p.points.map((q) => q.value));
  // the quadratic can bulge past its three points: its extreme inside a ply is in the range too
  for (const p of profile.plies) if (p.shape === "quadratic") for (let i = 1; i < 16; i += 1) values.push(quadratic(p.points[0].value, p.points[1].value, p.points[2].value, i / 16));
  let lo = Math.min(0, ...values), hi = Math.max(0, ...values);
  if (!(hi > lo)) [lo, hi] = [-1, 1];
  const step = niceStep(hi - lo, 4);
  lo = Math.floor(lo / step + 1e-9) * step;
  hi = Math.ceil(hi / step - 1e-9) * step;
  const sx = (v: number) => left + ((width - left - right) * (v - lo)) / (hi - lo);
  const sy = (z: number) => height - bottom - ((height - top - bottom) * (z + profile.height / 2)) / profile.height;
  const segments: string[] = [];
  for (const p of profile.plies) {
    const pts: [number, number][] = p.shape === "constant" ? [[p.points[0].value, p.z0], [p.points[0].value, p.z1]]
      : p.shape === "straight" ? [[p.points[0].value, p.z0], [p.points[p.points.length - 1].value, p.z1]]
      : Array.from({ length: 17 }, (_, i) => [quadratic(p.points[0].value, p.points[1].value, p.points[2].value, i / 16), p.z0 + ((p.z1 - p.z0) * i) / 16]);
    segments.push(pts.map(([v, z], i) => `${i ? "L" : "M"}${sx(v).toFixed(1)},${sy(z).toFixed(1)}`).join(" "));
  }
  const unit = profile.unit ? ` ${profile.unit}` : "";
  const place = (z: number) => (profile.scaled ? `z = ${print(Number(z.toPrecision(6)))} ${profile.length}` : "");
  const dots = profile.plies.flatMap((p) => p.points.map((q) => ({ x: sx(q.value), y: sy(q.z), ply: p.ply, where: q.where,
    title: [`ply ${p.ply} (${p.angle}°)${q.where === "ply" ? "" : `, ${q.where === "middle" ? "middle" : `${q.where} face`}`}`, place(q.z), `${profile.symbol} ${print(q.value)}${unit}`].filter(Boolean).join(", ") })));
  const bands = profile.plies.map((p) => {
    const y0 = sy(p.z0), y1 = sy(p.z1);
    return { ply: p.ply, y0, y1, label: y0 - y1 >= 11 ? `${p.ply} · ${p.angle}°` : null };
  });
  const xTicks = Array.from({ length: Math.round((hi - lo) / step) + 1 }, (_, i) => lo + i * step).map((v) => ({ x: sx(v), label: print(Number(v.toPrecision(6))) }));
  const zs = [-profile.height / 2, 0, profile.height / 2];
  const yTicks = profile.scaled ? zs.map((z) => ({ y: sy(z), label: print(Number(z.toPrecision(6))) })) : [];
  return { width, height, left, right, top, bottom, bands, path: segments.join(" "), dots, xTicks, yTicks, zero: lo < 0 && hi > 0 ? sx(0) : null };
}
