/**
 * Which field the viewer shows and the values behind it (ADR-0051, faces and bending since ADR-0053): a list of the fields the package
 * wrote, and for the chosen one its values per element (the result) or per node (the display average the package wrote), with its unit
 * and its words. A shell solve carries both faces of every ply, bottom then top, and the deflection, rotations, curvatures, moments and
 * transverse shear forces; a membrane solve carries one value per ply. The range of the chosen field is the package's too (ADR-0063).
 * Nothing is computed here beyond picking arrays the fea package wrote.
 */
import type { Faced, Fields } from "./studio-api";
import { CRITERION_NAMES } from "./studio-answer";

export type FieldOption = {
  id: string; label: string; unit: string; group: string;
  perPly?: boolean; perFace?: boolean; perCriterion?: boolean; signed: boolean; nodalOnly?: boolean;
  /** element values only: no display averages written (ADR-0066 amendment 2), so the averaging switch does not apply */
  elementOnly?: boolean;
};
export type FieldChoice = { id: string; ply: number; face?: number; criterion: string; averaged: boolean }; // face: 0 bottom, 1 top, when the package wrote faces
export type FieldValues = { values: (number | null)[]; by: "node" | "element"; label: string; unit: string; signed: boolean;
  /** The ends the package wrote for what is shown, or null for a job solved before the package wrote ranges. */
  range: [number, number] | null;
  /** The elements clamped inside a grip, drawn as the grip and not by value: every field but the displacement (ADR-0063 amendment 4). */
  held: number[] };

const STRESS = ["S11", "S22", "S12"] as const;

/** Whether the package wrote both faces of every ply (a shell solve). */
export function hasFaces(fields: Fields): boolean {
  return Array.isArray(fields.mesh.faces) && fields.mesh.faces.length > 0;
}

/** One ply's value from what the package wrote: the value itself, or the chosen face's when the package wrote both faces. */
export function onFace<T>(fields: Fields, value: Faced<T>, face: number): T {
  if (!hasFaces(fields)) return value as T;
  const faces = value as T[];
  return faces[Math.min(Math.max(face, 0), faces.length - 1)];
}

/** The larger of a ply's face values (a failure index), or the value itself. */
export function worstFace(fields: Fields, value: Faced<number | null>): number | null {
  if (!hasFaces(fields)) return value as number | null;
  const finite = (value as (number | null)[]).filter((v): v is number => v !== null);
  return finite.length ? Math.max(...finite) : null;
}

export function fieldOptions(fields: Fields): FieldOption[] {
  const lab = fields.labels;
  const shell = (fields.mesh.translations ?? 2) === 3;
  const faces = hasFaces(fields);
  const options: FieldOption[] = [
    { id: "u_mag", label: "Displacement |u|", unit: lab.length, group: "Displacement", signed: false, nodalOnly: true },
    { id: "u_x", label: "Displacement uₓ", unit: lab.length, group: "Displacement", signed: true, nodalOnly: true },
    { id: "u_y", label: "Displacement uᵧ", unit: lab.length, group: "Displacement", signed: true, nodalOnly: true },
  ];
  if (shell) {
    options.push({ id: "u_z", label: "Deflection w", unit: lab.length, group: "Displacement", signed: true, nodalOnly: true });
    options.push({ id: "theta_x", label: "Rotation about x", unit: lab.rotation ?? "rad", group: "Rotation", signed: true, nodalOnly: true });
    options.push({ id: "theta_y", label: "Rotation about y", unit: lab.rotation ?? "rad", group: "Rotation", signed: true, nodalOnly: true });
  }
  options.push(
    { id: "eps_x", label: "Membrane strain εx", unit: "-", group: "Strain", signed: true },
    { id: "eps_y", label: "Membrane strain εy", unit: "-", group: "Strain", signed: true },
    { id: "gamma_xy", label: "Membrane shear strain γxy", unit: "-", group: "Strain", signed: true },
    { id: "N_x", label: "Section force Nx", unit: lab.force_per_length, group: "Section force", signed: true },
    { id: "N_y", label: "Section force Ny", unit: lab.force_per_length, group: "Section force", signed: true },
    { id: "N_xy", label: "Section force Nxy", unit: lab.force_per_length, group: "Section force", signed: true },
  );
  if (fields.element.laminate_stress) { // the stress of the whole laminate, no ply to choose (ADR-0111 amendment 7); absent on an older job
    options.push(
      { id: "S_x", label: "Laminate stress σx", unit: lab.stress, group: "Laminate stress", signed: true },
      { id: "S_y", label: "Laminate stress σy", unit: lab.stress, group: "Laminate stress", signed: true },
      { id: "S_xy", label: "Laminate shear stress τxy", unit: lab.stress, group: "Laminate stress", signed: true },
    );
  }
  if (shell) {
    options.push(
      { id: "kappa_x", label: "Curvature κx", unit: lab.per_length ?? `1/${lab.length}`, group: "Curvature", signed: true },
      { id: "kappa_y", label: "Curvature κy", unit: lab.per_length ?? `1/${lab.length}`, group: "Curvature", signed: true },
      { id: "kappa_xy", label: "Twist κxy", unit: lab.per_length ?? `1/${lab.length}`, group: "Curvature", signed: true },
      { id: "M_x", label: "Moment Mx", unit: lab.moment ?? lab.force, group: "Moment", signed: true },
      { id: "M_y", label: "Moment My", unit: lab.moment ?? lab.force, group: "Moment", signed: true },
      { id: "M_xy", label: "Twisting moment Mxy", unit: lab.moment ?? lab.force, group: "Moment", signed: true },
      { id: "Q_x", label: "Transverse shear force Qx", unit: lab.force_per_length, group: "Shear force", signed: true },
      { id: "Q_y", label: "Transverse shear force Qy", unit: lab.force_per_length, group: "Shear force", signed: true },
    );
  }
  options.push(
    { id: "S11", label: "Ply stress σ₁", unit: lab.stress, group: "Ply stress", perPly: true, perFace: faces, signed: true },
    { id: "S22", label: "Ply stress σ₂", unit: lab.stress, group: "Ply stress", perPly: true, perFace: faces, signed: true },
    { id: "S12", label: "Ply shear stress τ₁₂", unit: lab.stress, group: "Ply stress", perPly: true, perFace: faces, signed: true },
    { id: "mises", label: "Ply von Mises stress", unit: lab.stress, group: "Ply stress", perPly: true, perFace: faces, signed: false },
  );
  if (fields.element.ply.transverse_shear_12) { // a shell's shear stress through the thickness (ADR-0053 amendment 2); absent on an older job
    options.push(
      { id: "S13", label: "Ply transverse shear stress τ₁₃", unit: lab.stress, group: "Ply stress", perPly: true, perFace: faces, signed: true },
      { id: "S23", label: "Ply transverse shear stress τ₂₃", unit: lab.stress, group: "Ply stress", perPly: true, perFace: faces, signed: true },
    );
  }
  if (fields.element.ply.invariants) { // what Abaqus prints beside Mises (ADR-0066 amendment 2): element values, no display averages
    for (const [id, label, signed] of INVARIANT_OPTIONS) {
      options.push({ id, label, unit: lab.stress, group: "Ply stress", perPly: true, perFace: faces, signed, elementOnly: true });
    }
  }
  // each ply's stress in the laminate axes x and y, beside its fibre axes (ADR-0066 amendment 3): read as a drawing's x and y are, with no
  // turn by the ply's angle to make; element values, no display averages
  for (const [id, label] of LAMINATE_OPTIONS.slice(0, fields.element.ply.transverse_shear_xy ? 5 : 3)) {
    options.push({ id, label, unit: lab.stress, group: "Ply stress, laminate axes", perPly: true, perFace: faces, signed: true, elementOnly: true });
  }
  options.push(
    { id: "E11", label: "Ply strain ε₁", unit: "-", group: "Ply strain", perPly: true, perFace: faces, signed: true, elementOnly: true },
    { id: "E22", label: "Ply strain ε₂", unit: "-", group: "Ply strain", perPly: true, perFace: faces, signed: true, elementOnly: true },
    { id: "E12", label: "Ply shear strain γ₁₂", unit: "-", group: "Ply strain", perPly: true, perFace: faces, signed: true, elementOnly: true },
  );
  if (Object.keys(fields.element.failure).length) {
    options.push({ id: "failure_index", label: "Failure index 1/R, worst ply", unit: "-", group: "Failure", perCriterion: true, signed: false });
    options.push({ id: "failure_index_ply", label: faces ? "Failure index 1/R of one ply, worse face" : "Failure index 1/R of one ply", unit: "-", group: "Failure",
      perCriterion: true, perPly: true, signed: false });
  }
  return options;
}

export const DEFAULT_CHOICE = (fields: Fields): FieldChoice => ({
  id: Object.keys(fields.element.failure).length ? "failure_index" : (fields.mesh.translations ?? 2) === 3 ? "u_z" : "eps_y", ply: 1, face: 0,
  // the answer's earliest criterion (ADR-0085), the gauge section's on a gripped coupon; the whole model's on an older job
  criterion: fields.summary.verdict?.earliest ?? fields.summary.earliest ?? Object.keys(fields.element.failure)[0] ?? "", averaged: true,
});

/** The values of the chosen field: per node when averaged (or nodal by nature), else per element; with the range the package wrote for them. */
export function valuesFor(fields: Fields, choice: FieldChoice): FieldValues {
  const picked = pickValues(fields, choice);
  const option = fieldOptions(fields).find((o) => o.id === choice.id) ?? fieldOptions(fields)[0];
  // the grips' travel is a result at every node; a strain or a stress inside a clamped tab is the clamp's (ADR-0063 amendment 4)
  const held = option.nodalOnly ? [] : fields.mesh.held_elements ?? [];
  return { ...picked, range: rangeFor(fields, choice, picked.by), held };
}

/** The ends the package wrote for the chosen field as shown: element values or display averages, the chosen ply and face, the chosen
 * criterion (ADR-0063). Null when the package wrote none (a job solved before ranges were written) or neither end is finite. */
export function rangeFor(fields: Fields, choice: FieldChoice, by: "node" | "element"): [number, number] | null {
  const ranges = fields.ranges;
  if (!ranges) return null;
  const option = fieldOptions(fields).find((o) => o.id === choice.id) ?? fieldOptions(fields)[0];
  const k = Math.min(Math.max(choice.ply, 1), fields.mesh.plies) - 1;
  const face = Math.min(Math.max(choice.face ?? 0, 0), 1);
  const criterion = fields.element.failure[choice.criterion] ? choice.criterion : Object.keys(fields.element.failure)[0];
  const table = option.perCriterion ? (ranges[option.id]?.[criterion] as Record<string, unknown> | undefined) : ranges[option.id];
  let entry: unknown = table?.[by === "node" ? "nodal" : "element"];
  if (option.perPly && Array.isArray(entry)) {
    entry = entry[k];
    if (option.perFace && hasFaces(fields) && Array.isArray(entry) && Array.isArray(entry[0])) entry = entry[face];
  }
  return Array.isArray(entry) && entry.length === 2 && typeof entry[0] === "number" && typeof entry[1] === "number" ? [entry[0], entry[1]] : null;
}

function pickValues(fields: Fields, choice: FieldChoice): Omit<FieldValues, "range" | "held"> {
  const option = fieldOptions(fields).find((o) => o.id === choice.id) ?? fieldOptions(fields)[0];
  const k = Math.min(Math.max(choice.ply, 1), fields.mesh.plies) - 1;
  const face = Math.min(Math.max(choice.face ?? 0, 0), 1);
  const criterion = fields.element.failure[choice.criterion] ? choice.criterion : Object.keys(fields.element.failure)[0];
  const faceWord = option.perFace && hasFaces(fields) ? `, ${fields.mesh.faces![face]} face` : "";
  const plyWord = option.perPly ? ` (ply ${k + 1}, ${fields.mesh.angles[k]}°${faceWord})` : "";
  const critWord = option.perCriterion ? `, ${CRITERION_NAMES[criterion] ?? criterion.replace("_", " ")}` : "";
  const label = `${option.label}${plyWord}${critWord}`;
  const nodal = (values: (number | null)[]): Omit<FieldValues, "range" | "held"> => ({ values, by: "node", label, unit: option.unit, signed: option.signed });
  const element = (values: (number | null)[]): Omit<FieldValues, "range" | "held"> => ({ values, by: "element", label, unit: option.unit, signed: option.signed });
  const n = fields.nodal, e = fields.element;
  const column = (rows: (number | null)[][] | undefined, i: number): (number | null)[] => (rows ?? []).map((row) => row[i]);
  switch (option.id) {
    case "u_mag": return nodal(n.magnitude);
    case "u_x": return nodal(n.displacement.map((u) => u[0]));
    case "u_y": return nodal(n.displacement.map((u) => u[1]));
    case "u_z": return nodal(n.displacement.map((u) => u[2] ?? 0));
    case "theta_x": return nodal(column(n.rotation, 0));
    case "theta_y": return nodal(column(n.rotation, 1));
    case "eps_x": case "eps_y": case "gamma_xy": {
      const i = ["eps_x", "eps_y", "gamma_xy"].indexOf(option.id);
      return choice.averaged ? nodal(column(n.averages.strain, i)) : element(column(e.strain, i));
    }
    case "N_x": case "N_y": case "N_xy": {
      const i = ["N_x", "N_y", "N_xy"].indexOf(option.id);
      return choice.averaged ? nodal(column(n.averages.section_force, i)) : element(column(e.section_force, i));
    }
    case "S_x": case "S_y": case "S_xy": {
      const i = ["S_x", "S_y", "S_xy"].indexOf(option.id);
      return choice.averaged && n.averages.laminate_stress ? nodal(column(n.averages.laminate_stress, i)) : element(column(e.laminate_stress, i));
    }
    case "kappa_x": case "kappa_y": case "kappa_xy": {
      const i = ["kappa_x", "kappa_y", "kappa_xy"].indexOf(option.id);
      return choice.averaged && n.averages.curvature ? nodal(column(n.averages.curvature, i)) : element(column(e.curvature, i));
    }
    case "M_x": case "M_y": case "M_xy": {
      const i = ["M_x", "M_y", "M_xy"].indexOf(option.id);
      return choice.averaged && n.averages.moment ? nodal(column(n.averages.moment, i)) : element(column(e.moment, i));
    }
    case "Q_x": case "Q_y": {
      const i = ["Q_x", "Q_y"].indexOf(option.id);
      return choice.averaged && n.averages.shear_force ? nodal(column(n.averages.shear_force, i)) : element(column(e.shear_force, i));
    }
    case "S11": case "S22": case "S12": {
      const i = STRESS.indexOf(option.id);
      return choice.averaged
        ? nodal(n.averages.ply_stress_12.map((plies) => onFace(fields, plies[k], face)[i]))
        : element(e.ply.stress_12.map((plies) => onFace(fields, plies[k], face)[i]));
    }
    case "S13": case "S23": {
      const i = choice.id === "S13" ? 0 : 1;
      const averages = n.averages.ply_transverse_shear_12;
      return choice.averaged && averages
        ? nodal(averages.map((plies) => onFace(fields, plies[k] as Faced<(number | null)[]>, face)[i]))
        : element((e.ply.transverse_shear_12 ?? []).map((plies) => onFace(fields, plies[k] as Faced<number[]>, face)[i]));
    }
    case "SX": case "SY": case "SXY": {
      const i = LAMINATE_COLUMNS.indexOf(option.id);
      return element(e.ply.stress_xy.map((plies) => onFace(fields, plies[k], face)[i]));
    }
    case "SXZ": case "SYZ": {
      const i = option.id === "SXZ" ? 0 : 1;
      return element((e.ply.transverse_shear_xy ?? []).map((plies) => onFace(fields, plies[k] as Faced<number[]>, face)[i]));
    }
    case "tresca": case "max_principal": case "mid_principal": case "min_principal": case "pressure":
      return element((e.ply.invariants?.[option.id] ?? []).map((plies) => onFace(fields, plies[k], face)));
    case "E11": case "E22": case "E12": {
      const i = ["E11", "E22", "E12"].indexOf(option.id);
      return element(e.ply.strain_12.map((plies) => onFace(fields, plies[k], face)[i]));
    }
    case "mises": return choice.averaged
      ? nodal(n.averages.ply_mises.map((plies) => onFace(fields, plies[k], face)))
      : element(e.ply.mises.map((plies) => onFace(fields, plies[k], face)));
    case "failure_index": return choice.averaged && n.averages.failure_index[criterion]
      ? nodal(n.averages.failure_index[criterion]) : element(e.failure[criterion].element_index);
    case "failure_index_ply": return element(e.failure[criterion].index.map((plies) => worstFace(fields, plies[k])));
    default: return element(column(e.strain, 1));
  }
}

export type Readout = { title: string; rows: [string, string][] };

/** Tresca, the principal stresses and the pressure (ADR-0066 amendment 2): comparison quantities, not a composite's failure criterion;
 * shown with the plain names of ADR-0091. */
export const INVARIANT_OPTIONS: [string, string, boolean][] = [
  ["tresca", "Ply Tresca stress", false],
  ["max_principal", "Ply max. principal stress", true],
  ["mid_principal", "Ply mid. principal stress", true],
  ["min_principal", "Ply min. principal stress", true],
  ["pressure", "Ply pressure stress", true],
];

/** Each ply's stress in the laminate axes x and y (ADR-0066 amendment 3), by the names Ansys gives them: σx σy τxy, and a shell's shear
 * through the thickness τxz τyz. The fibre axes turn with each ply; these do not, so a ply's τxz is read as a drawing's, with no sign to
 * work out from the ply's angle. */
export const LAMINATE_COLUMNS = ["SX", "SY", "SXY", "SXZ", "SYZ"];
const LAMINATE_OPTIONS: [string, string][] = [
  ["SX", "Ply stress σx"], ["SY", "Ply stress σy"], ["SXY", "Ply shear stress τxy"],
  ["SXZ", "Ply transverse shear stress τxz"], ["SYZ", "Ply transverse shear stress τyz"],
];

/** The columns of the probe table by their CSV names: the stresses in each ply's material axes, the invariants, the strains. The page
 * heads them with the symbols of `PROBE_HEADS` (ADR-0091). */
export const PROBE_COLUMNS = ["S11", "S22", "S12", "Mises", "Tresca", "Max. Principal", "Mid. Principal", "Min. Principal", "Pressure", "E11", "E22", "E12",
  "S13", "S23"];
/** The probe's columns that carry the stress unit; the strains are pure numbers. */
const PROBE_STRESS = new Set(["S11", "S22", "S12", "Mises", "Tresca", "Max. Principal", "Mid. Principal", "Min. Principal", "Pressure", "S13", "S23"]);

/** `values` by `PROBE_COLUMNS`, in the ply's fibre axes; `laminate` by `LAMINATE_COLUMNS`, the same ply in the laminate axes (ADR-0066
 * amendment 3), τxz and τyz null where the result has no shear through the thickness. */
export type ProbeRow = { ply: number; angle: number; face: string | null; values: (number | null)[]; laminate: (number | null)[] };
/** `note` says how the fibre-axes columns are read, `laminateNote` the laminate-axes ones. */
export type ProbeTable = { element: string; instance: string; label: string; centroid: [number, number]; rows: ProbeRow[]; note: string;
  laminateNote: string };

/** Every ply of one element, as a composite shell's probe shows it (ADR-0066 amendment 2): the element's own number in its
 * instance, the centroid's value (no averaging), each ply in its material axes, S11 S22 S12, Mises, Tresca, the principal stresses, the
 * pressure, the strains, and a shell's shear stress through the thickness S13 and S23 (ADR-0053 amendment 2). A membrane coupon has one
 * value per ply, the same at the ply's bottom, middle and top section points; a bending coupon has its two faces. S13 and S23 are not
 * modelled by the membrane kernel and are not shown as numbers. */
export function probeTable(fields: Fields, element: number): ProbeTable {
  const e = fields.element;
  const [instance, label] = (() => {
    const full = fields.mesh.element_labels[element];
    const dot = full.lastIndexOf(".");
    return dot >= 0 ? [full.slice(0, dot), full.slice(dot + 1)] : ["", full];
  })();
  const faces = hasFaces(fields) ? fields.mesh.faces! : [null];
  const rows: ProbeRow[] = [];
  for (let k = 0; k < fields.mesh.plies; k += 1) {
    faces.forEach((faceName, f) => {
      const stress = onFace(fields, e.ply.stress_12[element][k], f);
      const strain = onFace(fields, e.ply.strain_12[element][k], f);
      const invariant = (name: string): number | null => (e.ply.invariants?.[name] ? onFace(fields, e.ply.invariants[name][element][k], f) : null);
      const through = e.ply.transverse_shear_12 ? onFace(fields, e.ply.transverse_shear_12[element][k] as Faced<number[]>, f) : null;
      const inPlane = onFace(fields, e.ply.stress_xy[element][k], f);
      const across = e.ply.transverse_shear_xy ? onFace(fields, e.ply.transverse_shear_xy[element][k] as Faced<number[]>, f) : null;
      rows.push({ ply: k + 1, angle: fields.mesh.angles[k], face: faceName, values: [
        stress[0], stress[1], stress[2], onFace(fields, e.ply.mises[element][k], f),
        invariant("tresca"), invariant("max_principal"), invariant("mid_principal"), invariant("min_principal"), invariant("pressure"),
        strain[0], strain[1], strain[2], through ? through[0] : null, through ? through[1] : null,
      ], laminate: [inPlane[0], inPlane[1], inPlane[2], across ? across[0] : null, across ? across[1] : null] });
    });
  }
  const note = hasFaces(fields)
    ? `Element centroid, no averaging, fibre axes, bottom and top face of each ply.${e.ply.transverse_shear_12 ? " S13 and S23 from the shear forces by the plies' equilibrium." : ""}`
    : "Element centroid, no averaging, fibre axes; the same through each ply's thickness. S13 and S23 are not modelled (membrane state).";
  const laminateNote = hasFaces(fields)
    ? `Element centroid, no averaging, laminate axes x and y, bottom and top face of each ply.${e.ply.transverse_shear_xy ? " τxz and τyz from the shear forces by the plies' equilibrium." : ""}`
    : "Element centroid, no averaging, laminate axes x and y; the same through each ply's thickness. τxz and τyz are not modelled (membrane state).";
  return { element: fields.mesh.element_labels[element], instance, label, centroid: [e.centroids[element][0], e.centroids[element][1]], rows, note,
    laminateNote };
}

/** Below this share of a quantity's largest size anywhere in the model, a value of the ply table is the solve's round-off and is shown as
 * 0: the package writes nine figures, so nothing smaller is resolved beside the largest (a symmetric plate in bending writes some 3 × 10⁻¹⁷
 * at its mid-plane, ADR-0066 amendment 3). The CSV keeps the numbers as written. */
export const ROUND_OFF = 1e-9;

/** A ply table's value as shown: 0 when it is round-off beside its quantity's largest size in the model (`ROUND_OFF`), else itself. */
export function shownValue(value: number | null, scale: number): number | null {
  return value !== null && Math.abs(value) < ROUND_OFF * scale ? 0 : value;
}

const SCALES = new WeakMap<Fields, { values: number[]; laminate: number[] }>();

/** Each probe column's largest size over every element, ply and face of the model, in the order of `PROBE_COLUMNS` and of
 * `LAMINATE_COLUMNS`: the scale `shownValue` judges round-off by. Read once per result. */
export function probeScales(fields: Fields): { values: number[]; laminate: number[] } {
  const known = SCALES.get(fields);
  if (known) return known;
  const values = PROBE_COLUMNS.map(() => 0), laminate = LAMINATE_COLUMNS.map(() => 0);
  // a vector per ply (its components last) or per ply and face; a scalar per ply, or per ply and face
  const vector = (into: number[], at: number, x: unknown): void => {
    if (!Array.isArray(x)) return;
    if (Array.isArray(x[0])) { for (const face of x) vector(into, at, face); return; }
    x.forEach((v, i) => { if (typeof v === "number") into[at + i] = Math.max(into[at + i], Math.abs(v)); });
  };
  const scalar = (into: number[], at: number, x: unknown): void => {
    if (typeof x === "number") into[at] = Math.max(into[at], Math.abs(x));
    else if (Array.isArray(x)) for (const face of x) scalar(into, at, face);
  };
  const ply = fields.element.ply;
  const each = (arrays: unknown[][] | undefined, visit: (x: unknown) => void) => { for (const plies of arrays ?? []) for (const x of plies) visit(x); };
  each(ply.stress_12, (x) => vector(values, 0, x));
  each(ply.mises, (x) => scalar(values, 3, x));
  ["tresca", "max_principal", "mid_principal", "min_principal", "pressure"].forEach((name, i) => each(ply.invariants?.[name], (x) => scalar(values, 4 + i, x)));
  each(ply.strain_12, (x) => vector(values, 9, x));
  each(ply.transverse_shear_12, (x) => vector(values, 12, x));
  each(ply.stress_xy, (x) => vector(laminate, 0, x));
  each(ply.transverse_shear_xy, (x) => vector(laminate, 3, x));
  const scales = { values, laminate };
  SCALES.set(fields, scales);
  return scales;
}

/** The probe table as a CSV, the columns by their common FE names with the units, the numbers as the package wrote them: the fibre axes'
 * columns, then the laminate axes' (ADR-0066 amendment 3). */
export function probeCsv(fields: Fields, table: ProbeTable): string {
  const lab = fields.labels;
  const head = ["Element", "Ply", "Angle (deg)", ...(table.rows.some((r) => r.face) ? ["Face"] : []),
    ...PROBE_COLUMNS.map((c) => `${c} (${PROBE_STRESS.has(c) ? lab.stress : "-"})`), ...LAMINATE_COLUMNS.map((c) => `${c} (${lab.stress})`)];
  const cell = (v: number | null) => (v === null || v === undefined ? "" : String(v));
  const lines = table.rows.map((r) => [table.element, String(r.ply), String(r.angle), ...(r.face ? [r.face] : []), ...r.values.map(cell),
    ...r.laminate.map(cell)].join(","));
  return [head.join(","), ...lines].join("\n") + "\n";
}

/** What one element holds, for the readout beside the picked element: its strains, section forces (and, when it bends, its curvatures,
 * moments and shear forces), and the chosen ply's stresses and ratio, on the chosen face when the package wrote faces. */
export function elementReadout(fields: Fields, element: number, choice: FieldChoice, print: (v: number | null) => string): Readout {
  const lab = fields.labels, e = fields.element;
  const k = Math.min(Math.max(choice.ply, 1), fields.mesh.plies) - 1;
  const face = Math.min(Math.max(choice.face ?? 0, 0), 1);
  const faces = hasFaces(fields);
  const plyName = `Ply ${k + 1} (${fields.mesh.angles[k]}°)${faces ? `, ${fields.mesh.faces![face]} face` : ""}`;
  const rows: [string, string][] = [
    ["Centroid (x, y)", `${print(e.centroids[element][0])}, ${print(e.centroids[element][1])} ${lab.length}`],
    ["εx, εy, γxy", e.strain[element].map(print).join(", ")],
    [`Nx, Ny, Nxy (${lab.force_per_length})`, e.section_force[element].map(print).join(", ")],
  ];
  if (e.laminate_stress) rows.push([`Laminate σx, σy, τxy (${lab.stress})`, e.laminate_stress[element].map(print).join(", ")]);
  if (e.curvature && e.moment && e.shear_force) {
    rows.push([`κx, κy, κxy (${lab.per_length ?? `1/${lab.length}`})`, e.curvature[element].map(print).join(", ")]);
    rows.push([`Mx, My, Mxy (${lab.moment ?? lab.force})`, e.moment[element].map(print).join(", ")]);
    rows.push([`Qx, Qy (${lab.force_per_length})`, e.shear_force[element].map(print).join(", ")]);
  }
  rows.push([`${plyName} σ₁, σ₂, τ₁₂ (${lab.stress})`, onFace(fields, e.ply.stress_12[element][k], face).map(print).join(", ")]);
  rows.push([`${plyName} von Mises (${lab.stress})`, print(onFace(fields, e.ply.mises[element][k], face))]);
  for (const [criterion, failure] of Object.entries(e.failure)) {
    const ratio = onFace(fields, failure.ratio[element][k], face);
    const index = onFace(fields, failure.index[element][k], face);
    const mode = onFace(fields, failure.mode[element][k], face);
    const name = CRITERION_NAMES[criterion] ?? criterion.replace("_", " ");
    rows.push([`${name}: ply ${k + 1}${faces ? ` ${fields.mesh.faces![face]} face` : ""} R, 1/R, mode`,
      `${print(ratio)}, ${print(index)}, ${e.modes[mode]}`]);
    const worst = failure.worst_face ? ` (${failure.worst_face[element]} face)` : "";
    rows.push([`${name}: worst ply of the element`, `ply ${failure.worst_ply[element]}${worst}, 1/R = ${print(failure.element_index[element])}`]);
  }
  return { title: `Element ${fields.mesh.element_labels[element].split(".").pop()}`, rows };
}
