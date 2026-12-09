/** The model's shape as a STEP file for a CAD program (ADR-0146): what the "Download model" menu offers beside the files for a solver,
 * and how the page states what the file cannot hold. Each part is one solid at its thickness, so the layup comes as a part table with
 * the file, and the page prints it. Every value is the fea package's; nothing here computes one. */
import { formatNumber } from "./number-format";
import type { BendMesh, BendStudy, HoleMesh, HoleStudy, ModelProgram, PlateMesh, PlateStudy } from "./studio-api";
import type { StudioValues } from "./studio-form";

/** What "Download model" saves: a file for the engineer's own solver (ADR-0129), or the shape for a CAD program. */
export type ModelDownload = ModelProgram | "step";
export const STEP_FILE = "step" as const;

/** One solid of the STEP file, as the API states it: lengths in `units.length` of the table, `plies` and `layup` null for a part of one
 * material, `in_model` false for a part the analysis does not carry as material (a bonded tab). */
export type ShapePart = {
  name: string; kind: string; layup: string | null; plies: number | null; ply_thickness: number | null; thickness: number;
  material: string | null; volume: number; in_model: boolean;
  /** Each listed ply's thickness, bottom first, when the plies differ (ADR-0046 amendment 10); `ply_thickness` is then null. */
  ply_thicknesses?: number[];
};
export type ShapeParts = { title: string; units: { length: string; volume: string; step: string }; parts: ShapePart[] };

/** The files the menu offers, in its order: the solver files this visitor is offered, then the shape, which is everyone's. */
export function modelDownloadsOffered(programs: ModelProgram[]): ModelDownload[] {
  return [...programs, STEP_FILE];
}

const text = (value: unknown): value is string => typeof value === "string" && value.trim() !== "";
const size = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value) && value > 0;
const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);

/** The part table the API sends with a STEP file, read from its header's JSON. Null when there is none or it is not a table of parts
 * with a name and a thickness each: the file is saved either way, and the page then prints no part lines rather than half of them. */
export function readShapeParts(raw: string | null | undefined): ShapeParts | null {
  if (!raw) return null;
  let payload: unknown;
  try { payload = JSON.parse(raw); } catch { return null; }
  if (!isObject(payload) || !isObject(payload.units) || !Array.isArray(payload.parts) || !payload.parts.length) return null;
  const { length, volume, step } = payload.units;
  if (!text(length) || !text(step)) return null;
  const parts: ShapePart[] = [];
  for (const part of payload.parts) {
    if (!isObject(part) || !text(part.name) || !size(part.thickness)) return null;
    const plies = typeof part.plies === "number" && Number.isInteger(part.plies) && part.plies > 0 ? part.plies : null;
    const each = Array.isArray(part.ply_thicknesses) && part.ply_thicknesses.length > 1 && part.ply_thicknesses.every(size)
      ? (part.ply_thicknesses as number[]) : null;
    parts.push({
      name: part.name, kind: text(part.kind) ? part.kind : "", layup: text(part.layup) ? part.layup : null, plies,
      ply_thickness: size(part.ply_thickness) ? part.ply_thickness : null, thickness: part.thickness,
      material: text(part.material) ? part.material : null, volume: size(part.volume) ? part.volume : 0, in_model: part.in_model !== false,
      ...(each ? { ply_thicknesses: each } : {}),
    });
  }
  return { title: text(payload.title) ? payload.title : "", units: { length, volume: text(volume) ? volume : `${length}³`, step }, parts };
}

const SOLIDS = "Each part is one solid at its thickness, in millimetres.";
/** Said under a STEP file once it is saved: what it holds and where the layup is, since the file holds none. */
export const STEP_FILE_NOTE = `${SOLIDS} A STEP file holds no plies, so the layup is listed here and in the file's first lines.`;
/** The same for a model of one material throughout, which has no layup to list. */
export const STEP_FILE_NOTE_ONE_MATERIAL = `${SOLIDS} The file holds the shape only, so the material is listed here and in the file's first lines.`;
/** The same when the table did not come with the file: the file's own first lines still state what each part is made of. */
export const STEP_FILE_NOTE_ALONE = `${SOLIDS} The file holds the shape only; what each part is made of is in the file's first lines.`;

/** The note for the table that came with the file: the layup where a part has plies, the material where none has, and the file's own
 * first lines where no table came. */
export function stepFileNote(table: ShapeParts | null): string {
  if (!table) return STEP_FILE_NOTE_ALONE;
  return table.parts.some((part) => part.plies !== null && part.layup !== null) ? STEP_FILE_NOTE : STEP_FILE_NOTE_ONE_MATERIAL;
}

/** One line per solid, in the file's order: its name as the CAD program shows it, then its layup, ply count, thickness and material. A
 * layup is printed as the coupon writes it. */
export function shapePartLines(table: ShapeParts): string[] {
  const unit = table.units.length;
  const shown = (value: number) => `${formatNumber(value, { zeros: false })} ${unit}`;
  return table.parts.map((part) => {
    const material = part.material ?? "material not stated";
    const thick = `${shown(part.thickness)} thick`;
    if (!part.in_model) return `${part.name}: ${thick}, ${material}. Drawn as stated. The analysis grips this length and does not include the tab's material.`;
    if (part.plies === null || part.layup === null) return `${part.name}: one material, ${thick}, ${material}.`;
    const of = part.ply_thickness !== null ? ` of ${shown(part.ply_thickness)}`
      : part.ply_thicknesses ? ` of ${part.ply_thicknesses.map((t) => formatNumber(t, { zeros: false })).join("/")} ${unit} from the bottom` : "";
    const plies = `${part.plies} ${part.plies === 1 ? "ply" : "plies"}${of}`;
    return `${part.name}: ${part.layup}, ${plies}, ${thick}, ${material}.`;
  });
}

/** The values a file for a solver is written from beside a run's answer (ADR-0129 amendment 7): an open-hole coupon's run refines the
 * rows round its hole until its answer settles, and its answer, fields and files are on the rows it ends on (ADR-0030 amendment 13), so
 * those rows go into the values in place of the ones it began on: nodes round the hole, rings and the rings' growth. Only where the
 * values' own rows are the ones the run began on (left to the default, or typed as they were), so a file asked for after the rows were
 * changed is the model as it now stands. `study` is the hole study of the answer the page shows, null for a live answer, which is on the
 * rows as they stand. `rows` is null where nothing was put in. The page computes nothing: the rows are the run's. */
export function withSettledRows(values: StudioValues, study: HoleStudy | null | undefined): { values: StudioValues; rows: (HoleMesh & { ring?: number }) | null } {
  const rows = study?.rows;
  if (!study || !rows || typeof rows.growth !== "number") return { values, rows: null };
  // the study can widen the refined ring round the hole as well (ADR-0030 amendment 15): its ring then goes into the values too
  const widened = study.ring && typeof rows.ring === "number" && rows.ring !== study.ring.built ? rows.ring : null;
  if (rows.nodes === study.first.nodes && rows.rings === study.first.rings && widened === null) return { values, rows: null }; // it settled where it began
  const began = (key: string, first: number) => values[key] === undefined || values[key] === first;
  if (!began("hole_circumferential", study.first.nodes) || !began("hole_radial", study.first.rings)) return { values, rows: null };
  if (widened !== null && !began("hole_ring", study.ring!.built)) return { values, rows: null };
  const { ring: _ring, ...kept } = rows; // the ring is named in the saved line only where the study widened it
  return { values: { ...values, hole_circumferential: rows.nodes, hole_radial: rows.rings, hole_growth: rows.growth, ...(widened !== null ? { hole_ring: widened } : {}) },
    rows: widened !== null ? { ...kept, ring: widened } : kept };
}

/** The same for a bending coupon (ADR-0030 amendment 16): its run refines the whole mesh until its answer and its bend settle, so the
 * columns across the width and the rows in each span between the supports and the nose it ends on go into the values as "Your Abaqus mesh"
 * (`mesh_nx`, `mesh_partitions`, `mesh_seeds`), with the element size left out, since the form takes one of the two and a size alone could
 * round to other rows. Only where the values give no mesh of their own or the one the run began on. `mesh` is null where nothing was put in. */
export function withSettledMesh(values: StudioValues, study: BendStudy | null | undefined): { values: StudioValues; mesh: BendMesh | null } {
  const mesh = study?.mesh, first = study?.first;
  if (!study || !mesh || !first || mesh.elements === first.elements) return { values, mesh: null }; // no study, or it settled where it began
  const numbers = (v: unknown): number[] | null => (v === undefined || v === null || String(v).trim() === "" ? null
    : (Array.isArray(v) ? v : String(v).split(/[\s,]+/).filter(Boolean)).map(Number));
  const nx = numbers(values.mesh_nx), seeds = numbers(values.mesh_seeds);
  const same = (a: number[] | null, b: number[]) => a === null || (a.length === b.length && a.every((v, i) => v === b[i]));
  if (!same(nx, [first.nx]) || !same(seeds, first.y_seeds)) return { values, mesh: null }; // a mesh of their own since: the model as it stands
  const { element_size: _size, ...rest } = values; // eslint-disable-line @typescript-eslint/no-unused-vars
  return { values: { ...rest, mesh_nx: mesh.nx, mesh_partitions: mesh.partitions.join(", "), mesh_seeds: mesh.y_seeds.join(", ") }, mesh };
}

/** The same for a plate (ADR-0030 amendment 17): its run refines the whole mesh until its answer and its largest deflection settle, so the
 * columns across the width and the rows along the length it ends on go into the values as "Your Abaqus mesh", the rows in two equal
 * segments either side of a partition line at mid-length (the study's counts are even, so the line is a node row of that mesh anyway),
 * with the element size left out. Only where the values give no mesh of their own. `mesh` is null where nothing was put in. */
export function withSettledPlateMesh(values: StudioValues, study: PlateStudy | null | undefined): { values: StudioValues; mesh: PlateMesh | null } {
  const mesh = study?.mesh, first = study?.first;
  if (!study || !mesh || !first || mesh.elements === first.elements || mesh.ny % 2 !== 0) return { values, mesh: null };
  const given = ["mesh_nx", "mesh_partitions", "mesh_seeds"].some((key) => values[key] !== undefined && values[key] !== null && String(values[key]).trim() !== "");
  const length = Number(values.length);
  if (given || !Number.isFinite(length) || length <= 0) return { values, mesh: null }; // a mesh of their own: the model as it stands
  const { element_size: _size, ...rest } = values; // eslint-disable-line @typescript-eslint/no-unused-vars
  return { values: { ...rest, mesh_nx: mesh.nx, mesh_partitions: String(length / 2), mesh_seeds: `${mesh.ny / 2}, ${mesh.ny / 2}` }, mesh };
}

/** What the page adds once a plate's file is saved: that its mesh is the one the answer was found on. */
export function settledPlateLine(mesh: PlateMesh): string {
  return `Its mesh is the one the answer settled on: ${mesh.nx} elements across the width, ${mesh.ny} along the length.`;
}

/** What the page adds once a bending coupon's file is saved: that its mesh is the one the answer was found on. */
export function settledMeshLine(mesh: BendMesh): string {
  return `Its mesh is the one the answer settled on: ${mesh.nx} elements across the width, ${mesh.y_seeds.reduce((a, b) => a + b, 0)} along the strip.`;
}

/** What the page adds once such a file is saved: that its mesh round the hole is the one the answer was found on, with its refined ring
 * where the study widened it (ADR-0030 amendment 15). */
export function settledLine(rows: HoleMesh & { ring?: number }): string {
  return `Its mesh round the hole is the one the answer settled on: ${rows.nodes} nodes round it, ${rows.rings} rings`
    + (typeof rows.ring === "number" ? `, a refined ring of ${rows.ring} hole radii.` : ".");
}

/** What the page says once a file is saved: the file's kind, not its name (the name carries the coupon's). */
export function savedLine(file: ModelDownload, label: string): string {
  return file === STEP_FILE ? "Saved the STEP file." : `Saved the ${label}.`;
}
