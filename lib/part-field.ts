/** A part's result field (ADR-0223): what a done solve computed at each element and node, read from the field its job wrote beside the
 * part-result (`anisotropy.part-field.v1`, `fea/src/anisotropy_fea/part_field.py`), for the 3D view to colour the part element by element
 * in twelve bands, as Abaqus and Ansys colour a result. Nothing here computes a result: the colours come from the field, and every number
 * a label or the legend prints is the answer's own (the field's largest is checked against the answer when it is written, and a quantity
 * whose largest is not the answer's is left out of the field). */

import { ratioText } from "./part-page";
import { shown } from "./wing";

export const FIELD_SCHEMA = "anisotropy.part-field.v1";

/** The twelve bands, lowest first: Abaqus's rainbow from blue to red. */
export const BANDS = ["#0000ff", "#005dff", "#00b9ff", "#00ffe8", "#00ff8b", "#00ff2e", "#2eff00", "#8bff00", "#e8ff00", "#ffb900", "#ff5d00", "#ff0000"] as const;
/** An element with no value of what is shown (a core layer, a material with no strengths): grey, outside the bands. */
export const NO_VALUE = "#8a8d93";
/** The plain look: the solved mesh in one quiet tone. */
export const PLAIN = "#a9adb4";

type Dtype = "float32" | "uint32" | "uint16" | "uint8";
type Packed = { dtype: Dtype; shape: number[]; base64: string };

export type PartField = {
  analysis: string;
  /** which of several solves the field is: the governing load case, a sweep's first value, or a damaged part's state at that factor on the
   * loads (ADR-0237); null for one solve */
  shows: { load_case: string } | { swept: string | null; value: number; unit: string | null } | { state: string; factor: number } | null;
  /** the corner nodes (mm, the part's own axes, 3 a node) and each element's four corners; element k is element k + 1 of the model files */
  nodes: Float32Array; elements: Uint32Array; wallOf: Uint16Array; walls: string[]; element: string; elementSize: number;
  used: { percent: Float32Array; ply: Uint16Array; towardA: Uint8Array; angle: Float32Array; criterion: string | null; lowestRatio: number;
    largestPercent: number; element: number; wall: string } | null;
  moved: { mm: Float32Array; size: Float32Array; largestMm: number; node: number } | null;
  mode: { kind: "buckling" | "natural"; factor: number | null; hz: number | null; size: Float32Array; node: number } | null;
  /** on a repaired part, the shear in the adhesive under each element of the patch, percent of its strength (ADR-0237); NaN elsewhere */
  glue: { percent: Float32Array; largestPercent: number; element: number } | null;
  leftOut: string[];
};

export type Display = "used" | "adhesive" | "displacement" | "mode" | "plain";

const BYTES: Record<Dtype, number> = { float32: 4, uint32: 4, uint16: 2, uint8: 1 };

function bytesOf(text: string): Uint8Array {
  const binary = atob(text);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) out[i] = binary.charCodeAt(i);
  return out;
}

function unpack<T extends Dtype>(entry: unknown, dtype: T, width: number | null, count?: number):
  T extends "float32" ? Float32Array : T extends "uint32" ? Uint32Array : T extends "uint16" ? Uint16Array : Uint8Array {
  const packed = entry as Packed;
  if (!packed || packed.dtype !== dtype || !Array.isArray(packed.shape) || typeof packed.base64 !== "string") throw new Error(`not a ${dtype} array`);
  const [rows, columns = 1] = packed.shape;
  if ((width === null ? packed.shape.length !== 1 : packed.shape.length !== 2 || columns !== width) || (count !== undefined && rows !== count)) {
    throw new Error(`an array of shape ${packed.shape.join("×")}`);
  }
  const bytes = bytesOf(packed.base64);
  if (bytes.length !== rows * columns * BYTES[dtype]) throw new Error("an array whose bytes are not its shape");
  // little-endian as written; every browser the page runs in is little-endian
  const buffer = bytes.buffer;
  const typed = dtype === "float32" ? new Float32Array(buffer) : dtype === "uint32" ? new Uint32Array(buffer) : dtype === "uint16" ? new Uint16Array(buffer) : bytes;
  return typed as never;
}

const isRecord = (value: unknown): value is Record<string, unknown> => value !== null && typeof value === "object" && !Array.isArray(value);
const num = (value: unknown): number => {
  if (typeof value !== "number" || !Number.isFinite(value)) throw new Error("a number that is not one");
  return value;
};

const sizes = (vectors: Float32Array): Float32Array => {
  const out = new Float32Array(vectors.length / 3);
  for (let i = 0; i < out.length; i++) out[i] = Math.hypot(vectors[3 * i], vectors[3 * i + 1], vectors[3 * i + 2]);
  return out;
};

/** The field as the page draws it, from the JSON the API returns; throws when it is not a field this page reads. */
export function readField(payload: unknown): PartField {
  if (!isRecord(payload) || payload.schema !== FIELD_SCHEMA || !isRecord(payload.mesh)) throw new Error("not a part's result field");
  const mesh = payload.mesh;
  const nodes = unpack(mesh.nodes_mm, "float32", 3);
  const elements = unpack(mesh.elements, "uint32", 4);
  const count = elements.length / 4, corners = nodes.length / 3;
  for (let i = 0; i < elements.length; i++) if (elements[i] >= corners) throw new Error("an element whose corner is not a node");
  const walls = Array.isArray(mesh.walls) ? mesh.walls.map(String) : [];
  const wallOf = unpack(mesh.wall_of, "uint16", null, count);
  for (let i = 0; i < wallOf.length; i++) if (wallOf[i] >= walls.length) throw new Error("an element on no wall");
  const u = payload.strength_used, m = payload.displacement, f = payload.mode;
  const used = isRecord(u) ? {
    percent: unpack(u.percent, "float32", null, count), ply: unpack(u.ply, "uint16", null, count), towardA: unpack(u.toward_side_a, "uint8", null, count),
    angle: unpack(u.angle_degrees, "float32", null, count), criterion: typeof u.criterion === "string" ? u.criterion : null,
    lowestRatio: num(u.lowest_ratio), largestPercent: num(u.largest_percent), element: num(u.element), wall: String(u.wall),
  } : null;
  const mm = isRecord(m) ? unpack(m.mm, "float32", 3, corners) : null;
  const moved = isRecord(m) && mm ? { mm, size: sizes(mm), largestMm: num(m.largest_mm), node: num(m.node) } : null;
  const shape = isRecord(f) ? unpack(f.shape, "float32", 3, corners) : null;
  const mode = isRecord(f) && shape ? {
    kind: f.kind === "natural" ? "natural" as const : "buckling" as const, factor: typeof f.factor === "number" ? f.factor : null,
    hz: typeof f.hz === "number" ? f.hz : null, size: sizes(shape), node: num(f.node),
  } : null;
  const g = payload.adhesive_used;
  const glue = isRecord(g) ? { percent: unpack(g.percent, "float32", null, count), largestPercent: num(g.largest_percent), element: num(g.element) } : null;
  if ((glue && glue.element >= count) || (used && used.element >= count) || (moved && moved.node >= corners) || (mode && mode.node >= corners)) throw new Error("a largest on no element or node");
  const shows = isRecord(payload.shows) ? payload.shows as PartField["shows"] : null;
  return {
    analysis: typeof payload.analysis === "string" ? payload.analysis : "static", shows, nodes, elements, wallOf, walls,
    element: String(mesh.element ?? ""), elementSize: typeof mesh.element_size_mm === "number" ? mesh.element_size_mm : 0,
    used, moved, mode, glue, leftOut: Array.isArray(payload.left_out) ? payload.left_out.filter((x): x is string => typeof x === "string") : [],
  };
}

/** What the Display menu offers for this field, in its order: only what the field holds, and the plain mesh. */
export function displays(field: PartField): { id: Display; label: string }[] {
  return [
    ...(field.used ? [{ id: "used" as const, label: "Strength used" }] : []),
    ...(field.glue ? [{ id: "adhesive" as const, label: "Adhesive" }] : []),
    ...(field.moved ? [{ id: "displacement" as const, label: "Displacement" }] : []),
    ...(field.mode ? [{ id: "mode" as const, label: field.mode.kind === "buckling" ? "Buckling mode 1" : "Mode 1 shape" }] : []),
    { id: "plain", label: "Mesh" },
  ];
}

/** The display shown first: strength used where the field has it, then the displacement, then the mode, else the plain mesh. */
export const firstDisplay = (field: PartField): Display => displays(field)[0].id;

export type Scale = { title: string; low: number; high: number; digits: number; unit: string; note: string | null };

/** The legend's range of what is shown: from the field's lowest to the answer's own largest, so its top is the number the answer prints;
 * null for the plain mesh. */
export function scaleOf(field: PartField, display: Display): Scale | null {
  if (display === "used" && field.used) {
    let low = Infinity;
    for (const v of field.used.percent) if (Number.isFinite(v) && v < low) low = v;
    return { title: "Strength used", low: Number.isFinite(low) ? low : 0, high: field.used.largestPercent, digits: 4, unit: "%",
      note: "100 over each element's lowest strength ratio, its plies' faces read where the answer reads them" };
  }
  if (display === "adhesive" && field.glue) {
    return { title: "Adhesive's shear strength used", low: 0, high: field.glue.largestPercent, digits: 4, unit: "%",
      note: "The adhesive under each element of the patch, elastic: past 100 % it has begun to yield" };
  }
  if (display === "displacement" && field.moved) {
    let low = Infinity;
    for (const v of field.moved.size) if (v < low) low = v;
    return { title: "Displacement", low: Number.isFinite(low) ? low : 0, high: field.moved.largestMm, digits: 3, unit: "mm", note: "Each node's, by size" };
  }
  if (display === "mode" && field.mode) {
    return { title: field.mode.kind === "buckling" ? "Buckling mode 1" : "Mode 1 shape", low: 0, high: 1, digits: 3, unit: "",
      note: "How far each node moves in the mode, the largest 1: a shape, not a size" };
  }
  return null;
}

/** Where a value falls on the scale, 0 to 1. */
export function share(value: number, scale: Scale): number {
  const span = scale.high - scale.low;
  if (!(span > 0)) return 1;
  return Math.min(1, Math.max(0, (value - scale.low) / span));
}

/** The band of a value, 0 (lowest) to 11 (highest). */
export const bandOf = (value: number, scale: Scale): number => Math.min(BANDS.length - 1, Math.floor(share(value, scale) * BANDS.length));

/** The legend's thirteen values, the band edges from the lowest to the highest, highest first as the legend reads down: the top is the
 * answer's own number as the card writes it, and the rest share its decimals, so the column reads evenly. */
export function ticks(scale: Scale): string[] {
  const top = Math.abs(scale.high);
  const decimals = top > 0 ? Math.min(6, Math.max(0, scale.digits - 1 - Math.floor(Math.log10(top)))) : scale.digits - 1;
  const fixed = (value: number) => value.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  return Array.from({ length: BANDS.length + 1 }, (_, i) => {
    if (i === 0) return shown(scale.high, scale.digits);
    return fixed(Math.max(0, scale.high - (i * (scale.high - scale.low)) / BANDS.length));
  });
}

/** The legend's top and where it comes from, for a reader who compares it with the answer card. */
export function topNote(field: PartField, display: Display): string | null {
  if (display === "used" && field.used) return `Top: 100 / ${ratioText(field.used.lowestRatio)}, the lowest strength ratio`;
  if (display === "adhesive" && field.glue) return "Past 100 %: past the adhesive's elastic limit";
  if (display === "displacement" && field.moved) return "Top: the largest displacement";
  return null;
}

/** The words beside a mark on the part for what is shown, from the answer's own numbers; the strength used's mark is where it fails
 * first, which the page already marks. */
export function markWords(field: PartField, display: Display): { node: number; words: string } | null {
  if (display === "adhesive" && field.glue) {
    return { node: field.elements[4 * field.glue.element], words: `The adhesive is loaded most here: ${shown(field.glue.largestPercent, 4)} %` };
  }
  if (display === "displacement" && field.moved) return { node: field.moved.node, words: `Largest displacement ${shown(field.moved.largestMm, 3)} mm` };
  if (display === "mode" && field.mode) {
    return { node: field.mode.node, words: field.mode.kind === "buckling" && field.mode.factor !== null
      ? `Buckles first here, factor ${shown(field.mode.factor, 4)}` : `Moves most in mode 1${field.mode.hz !== null ? `, ${shown(field.mode.hz, 4)} Hz` : ""}` };
  }
  return null;
}

/** What the card says of a quantity the field left out because its largest would not be the answer's (the job's guard); a quantity the
 * answer itself has none of (no strengths, no displacement in a frequencies solve) is not worth a line. */
export function leftOutWords(field: PartField): string[] {
  return field.leftOut.flatMap((why) => why.startsWith("the elements' strength ratios")
    ? ["Strength used is not drawn by element: its colours would not give the answer's lowest strength ratio."]
    : why.startsWith("the corner nodes' displacements") ? ["Displacement is not drawn by element: its colours would not give the answer's largest."] : []);
}

/** Which solve the colours are, when the answer holds several: the case or the swept value. */
export function showsWords(field: PartField): string | null {
  const s = field.shows;
  if (!s) return null;
  if ("state" in s) return null; // the page says a damaged part's state and load in its own words
  if ("load_case" in s) return `Shown: load case ${s.load_case}, the one that governs`;
  return `Shown: ${s.swept ?? "the swept value"} ${shown(s.value, 4)}${s.unit ? ` ${s.unit}` : ""}, the first of the sweep`;
}

const angleWords = (a: number): string => `${a < 0 ? "−" : ""}${shown(Math.abs(a), 3)}°`;

/** The probe's lines for an element pointed at, and the corner node nearest the pointer: element and node counted from 1, as in the
 * model files. The element where it fails first prints the answer's own ratio. */
export function probeLines(field: PartField, display: Display, element: number, node: number, wallName: (id: string) => string): string[] {
  const wall = field.walls[field.wallOf[element]] ?? "";
  const head = `Element ${element + 1} · ${wallName(wall)}`;
  if (display === "used" && field.used) {
    const used = field.used, p = used.percent[element];
    if (!Number.isFinite(p)) return [head, "No strength ratio: its plies have no strengths"];
    const ratio = element === used.element ? used.lowestRatio : p > 0 ? 100 / p : Infinity;
    const ply = used.ply[element];
    const angle = used.angle[element];
    return [head, `Strength used ${shown(element === used.element ? used.largestPercent : p, 4)} %`, `Strength ratio ${Number.isFinite(ratio) ? ratioText(ratio) : "no stress"}`,
      ...(ply ? [`Ply ${ply}${Number.isFinite(angle) ? ` (${angleWords(angle)})` : ""}, ${used.towardA[element] ? "toward side A" : "toward side B"}`] : [])];
  }
  if (display === "adhesive" && field.glue) {
    const p = field.glue.percent[element];
    return [head, Number.isFinite(p) ? `Adhesive under it: ${shown(p, 4)} % of its shear strength` : "No adhesive here"];
  }
  if (display === "displacement" && field.moved) {
    const value = node === field.moved.node ? field.moved.largestMm : field.moved.size[node];
    return [head, `Node ${node + 1}: ${shown(value, 3)} mm`];
  }
  if (display === "mode" && field.mode) return [head, `Node ${node + 1}: ${shown(field.mode.size[node], 3)} of the largest`];
  return [head, `${field.element} · ${shown(field.elementSize, 3)} mm`];
}

/** The corner of an element nearest a point (mm), as a node index. */
export function nearestCorner(field: PartField, element: number, at: readonly [number, number, number]): number {
  let best = field.elements[4 * element], far = Infinity;
  for (let c = 0; c < 4; c++) {
    const n = field.elements[4 * element + c];
    const d = (field.nodes[3 * n] - at[0]) ** 2 + (field.nodes[3 * n + 1] - at[1]) ** 2 + (field.nodes[3 * n + 2] - at[2]) ** 2;
    if (d < far) { far = d; best = n; }
  }
  return best;
}

/** Each drawn vertex's place on the colour strip, four a element in the order of `elements`: the element's own value for the strength
 * used (one colour an element), each corner node's for a node's value (banded across the element, as a contour). The strip is the grey
 * of no value, then the twelve bands. */
export function stripCoordinates(field: PartField, display: Display, scale: Scale | null): Float32Array {
  const count = field.elements.length / 4;
  const out = new Float32Array(4 * count);
  const strip = BANDS.length + 1;
  // within the bands' part of the strip, a hair inside its ends: a value at the lowest, read exactly on the edge of the grey texel, would
  // be drawn grey (as a pinned hole's ring was), and one at the highest would fall off the strip
  const at = (s: number) => (1.001 + Math.min(1, Math.max(0, s)) * (BANDS.length - 0.002)) / strip;
  const grey = 0.5 / strip;
  for (let e = 0; e < count; e++) {
    for (let c = 0; c < 4; c++) {
      let u = grey;
      if (scale && display === "used" && field.used) {
        const p = field.used.percent[e];
        u = Number.isFinite(p) ? at(share(p, scale)) : grey;
      } else if (scale && display === "adhesive" && field.glue) {
        const p = field.glue.percent[e];
        u = Number.isFinite(p) ? at(share(p, scale)) : grey;
      } else if (scale && display === "displacement" && field.moved) {
        u = at(share(field.moved.size[field.elements[4 * e + c]], scale));
      } else if (scale && display === "mode" && field.mode) {
        u = at(share(field.mode.size[field.elements[4 * e + c]], scale));
      }
      out[4 * e + c] = u;
    }
  }
  return out;
}
