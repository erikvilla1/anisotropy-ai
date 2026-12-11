/**
 * The tension coupon from its material and layup (ADR-0090): what the tension screen sends, when it has enough to send, and how it shows
 * what the software chose. The page computes nothing: the fea package (`anisotropy_fea.tension_input`) chooses every row the engineer was
 * not asked for and says why, in the checklist's `built` list.
 */
import { formatNumber } from "./number-format";
import { customerText } from "./studio-copy";
import {
  buildValues, DEFAULT_UNITS, FORM_VERSION, fieldByKey, labelFor, libraryConstantsIn, libraryOptions, libraryValuesIn, NO_STANDARD, OPEN_HOLE_TEST, PLATE_TEST, PLY_KEYS, shortHelp, unitLabels, unitsOf,
  unitWords, type Checklist,
  type FieldDefinition, type StudioForm, type StudioValues,
} from "./studio-form";
import { plateValues, type PlateLists } from "./studio-plate";

export const TENSION_INPUT = "tension";
/** The same for a plate set up on the model tree (ADR-0089 amendment 8): the package chooses the rows its engineer is not asked for. */
export const PLATE_INPUT = "plate";
export const D3039 = "ASTM D3039/D3039M-17";

/** The engineer's own material: the constants, the source, and the ply thickness the library would otherwise give; G13 and G23 optional.
 * The name and the source are the engineer's to give, and the package writes them when only the constants are (ADR-0090 amendment 3). */
export const OWN_MATERIAL_KEYS = ["own_name", "own_E1", "own_E2", "own_G12", "own_nu12", "own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6", "own_source",
  "ply_thickness", "G13", "G23"];
export const OWN_REQUIRED = ["own_E1", "own_E2", "own_G12", "own_nu12", "ply_thickness"];
/** What "Change a choice" offers besides the own material (Erik, 2026-11-11): the pull or force, the size and tabs, the element size. */
export const LOAD_KEYS = ["control", "value"];
export const SIZE_KEYS = ["length", "width", "tab_length"];
/** The same screen's coupon with a centre hole, offered since ADR-0089 amendment 9: under no standard, its size and hole set in CAD. */
export { OPEN_HOLE_TEST };
export const isOpenHole = (form: StudioForm): boolean => (form.test ?? "").trim() === OPEN_HOLE_TEST;
/** The same screen's strip on two supports, pushed down at mid-span by a force or a set travel, offered since ADR-0089 amendment 10:
 * under no standard (ASTM D7264 is not among ours yet), its length and width set in CAD, its supports under Boundary conditions. */
export const BENDING_TEST = "three-point bending";
export const isThreePoint = (form: StudioForm): boolean => (form.test ?? "").trim() === BENDING_TEST;
/** Where a bending coupon's supports stand: the span between the two support lines, and how far the strip reaches past each. */
export const SUPPORT_KEYS = ["span", "overhang"];
/** The coupon's sizes: the three of the tension coupon, an open-hole coupon's hole too, and a bending coupon's length and width (no tabs:
 * its supports and nose hold and load it). */
export const sizeKeysOf = (form: StudioForm): string[] =>
  (isOpenHole(form) ? [...SIZE_KEYS, "hole_diameter"] : isThreePoint(form) ? ["length", "width"] : SIZE_KEYS);
export const MESH_KEYS = ["element_size"];
/** The screen's own hints under its inputs (audit fea-run-6): the form's help is written for the Excel form and names the team's tools, so
 * the product view says what a value is in its own words. A row not listed here keeps the first sentence of its help. */
export const TENSION_HINTS: Record<string, string> = {
  own_name: "Letters, digits, - and _; no spaces, e.g. PREPREG-01.",
  own_E1: "Stiffness along the fibres.",
  own_E2: "Stiffness across the fibres, in the plane of the ply.",
  own_G12: "In-plane shear stiffness.",
  own_nu12: "How much the ply narrows across the fibres when stretched along them, e.g. 0.3; no unit.",
  own_F1t: "Give all five strengths, or none (then no failure check).",
  own_F1c: "Strength along the fibres in compression, as a positive number.",
  own_F2t: "Strength across the fibres in tension.",
  own_F2c: "Strength across the fibres in compression, as a positive number.",
  own_F6: "In-plane shear strength.",
  own_source: "Where these numbers come from: a datasheet and its date, or a test report.",
  ply_thickness: "The cured thickness of one ply, e.g. 0.127; or, when the plies differ, one per ply row, bottom first, e.g. 0.1, 0.1, 0.4.",
  G13: "Out-of-plane shear modulus, fibre-thickness plane. Optional: G12 is used if blank.",
  G23: "Out-of-plane shear modulus across the fibres. Optional.",
  control: "Displacement or force at the top grip.",
  value: "A positive number, e.g. 1 mm or 10000 N.",
  length: "The whole coupon, end to end, tabs included, e.g. 250.",
  width: "Across the coupon, e.g. 25.",
  tab_length: "How much of each end the grip holds, e.g. 56.",
  element_size: "Smaller is finer and slower, e.g. 2.",
  span: "Between the two support lines, e.g. 64.",
  overhang: "How far the strip reaches past each support. Leave blank to centre the supports on the strip.",
};
/** The same hints where a bending coupon's differ: its load is at the loading nose, not a grip (ADR-0089 amendment 10). */
export const BENDING_HINTS: Record<string, string> = {
  ...TENSION_HINTS,
  control: "Displacement or force at the loading nose, pushing down.",
  value: "A positive number, e.g. 1 mm or 100 N.",
  length: "The whole strip, end to end, e.g. 80.",
};
/** The hints for the coupon on the screen. */
export const hintsOf = (form: StudioForm): Record<string, string> => (isThreePoint(form) ? BENDING_HINTS : TENSION_HINTS);
/** The screen's own labels where the form's label is a code (audit fea-run-6). */
export const TENSION_LABELS: Record<string, string> = { own_nu12: "Own material: ν₁₂" };
/** A row's label on the screen: its own, else the form's in the coupon's units. */
export const tensionLabel = (key: string, units = "mm-MPa"): string =>
  TENSION_LABELS[key] ?? (fieldByKey[key] ? labelFor(fieldByKey[key], units) : key);
/** A row's label and hint where the setup check offers it in the assistant (components/studio/check-fix.tsx): the screen's own words, as
 * on the rail, unless every test is offered (the development view); a hint unfit for a customer is left out (audit fea-run-6). */
export function fixRowWords(field: FieldDefinition, units: string, allTests: boolean): { label: string; hint: string } {
  return {
    label: (!allTests && TENSION_LABELS[field.key]) || labelFor(field, units),
    hint: customerText((allTests ? undefined : TENSION_HINTS[field.key]) ?? shortHelp(field)) ?? "",
  };
}

/** Every row the screen may send: nothing else of an older project's rows goes with it. An open-hole coupon sends its test and its hole too;
 * a bending coupon its test and its supports, and neither tabs nor a standard (the package chooses none, ADR-0089 amendment 10). */
export const TENSION_KEYS = ["library", ...PLY_KEYS, "symmetric", "standard", "filled_by", ...OWN_MATERIAL_KEYS, ...LOAD_KEYS, ...SIZE_KEYS, ...MESH_KEYS];
const OPEN_HOLE_KEYS = ["test", "hole_diameter"];
const BENDING_SENT = [...TENSION_KEYS.filter((key) => key !== "tab_length" && key !== "standard"), "test", ...SUPPORT_KEYS];
const sentKeys = (form: StudioForm): string[] => (isOpenHole(form) ? [...TENSION_KEYS, ...OPEN_HOLE_KEYS] : isThreePoint(form) ? BENDING_SENT : TENSION_KEYS);

const NUMBER = /^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/;
const filled = (form: StudioForm, key: string): boolean => Boolean((form[key] ?? "").trim());

/** Whether the coupon is the engineer's own material: no library material picked. */
export const isOwnMaterial = (form: StudioForm): boolean => !filled(form, "library");
/** Whether an own material is set: no library material picked and one of its own rows given, as the agents apply one with no name
 * (the package then names it). A blank form, or one whose library pick was cleared, is not. */
export const ownMaterialBegun = (form: StudioForm): boolean => isOwnMaterial(form) && OWN_MATERIAL_KEYS.some((key) => key.startsWith("own_") && filled(form, key));
/** Whether the picked library material's record gives no ply thickness, so the engineer gives it: the screen then shows the box (the
 * library holds nine such records, AS4/8552 among them). An id the library does not hold is left to the setup check. */
export function needsPlyThickness(form: StudioForm): boolean {
  if (isOwnMaterial(form)) return false;
  const picked = libraryOptions.find((m) => m.id === (form.library ?? "").trim());
  return picked !== undefined && picked.thickness === null;
}
/** Whether the standard is D3039 or none. A form that names no test yet is a new one: D3039, whatever the blank form's Standard row says;
 * the screen's two choices write the test with the standard, so a choice of none is kept. A bending coupon is under none: D3039 is a
 * tension standard. */
export const underD3039 = (form: StudioForm): boolean =>
  !(form.test ?? "").trim() || (!isThreePoint(form) && (form.standard ?? "").trim() !== NO_STANDARD);
/** Rows whose blank-form default is left to the software when unchanged, so the choice and its reason appear under How we built it: the
 * element size, and a bending coupon's overhang, which the package then works out from its length and span (ADR-0089 amendment 10). */
const LEFT_AT_DEFAULT = ["element_size", "overhang"];
/** Whether `key` is a row left to the software at its blank-form default, which `tensionValues` does not send. */
const atDefault = (form: StudioForm, key: string, units: string): boolean => LEFT_AT_DEFAULT.includes(key)
  && (form[key] ?? "").trim() === String(fieldByKey[key]?.defaults?.[units] ?? fieldByKey[key]?.default ?? "");

/** The form as the model tree shows it (ADR-0090 amendment 1): a row left to the software at its blank-form default, and not sent, reads
 * blank once the latest check names a different value for it, so its box shows the value in use as its placeholder and its step's line
 * names it. A bending strip 10 mm wide is meshed at 1 mm, not at the blank form's 2 mm. */
export function shownForm(form: StudioForm, inUse: Record<string, string>): StudioForm {
  const units = unitsOf(form);
  const blanked = LEFT_AT_DEFAULT.filter((key) => atDefault(form, key, units) && inUse[key] && Number(inUse[key]) !== Number(form[key]));
  return blanked.length ? { ...form, ...Object.fromEntries(blanked.map((key) => [key, ""])) } : form;
}

/** What is still missing before the screen can build: the material, the layup, and with no standard the size. Empty when ready. */
export function tensionMissing(form: StudioForm): string[] {
  const missing: string[] = [];
  if (isOwnMaterial(form)) {
    if (!OWN_MATERIAL_KEYS.some((key) => filled(form, key))) missing.push("the material"); // a name typed alone begins it too
    else for (const key of OWN_REQUIRED) if (!filled(form, key)) missing.push(tensionLabel(key));
  } else if (needsPlyThickness(form) && !filled(form, "ply_thickness")) missing.push(fieldByKey.ply_thickness?.label ?? "ply_thickness");
  if (!filled(form, "ply_1") || !filled(form, "symmetric")) missing.push("the layup");
  if (!underD3039(form)) for (const key of sizeKeysOf(form)) if (!filled(form, key)) missing.push(fieldByKey[key]?.label ?? key);
  if (isThreePoint(form) && !filled(form, "span")) missing.push(fieldByKey.span?.label ?? "span");
  return missing;
}
export const tensionReady = (form: StudioForm): boolean => tensionMissing(form).length === 0;

/** The values file the screen sends: its own rows only, numbers parsed, blanks left out, and `"input": "tension"` so the fea package
 * chooses the rest. A library material sends no own constants; an own material sends no library id. */
/** The engineer's own G13 and G23, typed for a library material too when they have measured them (ADR-0111 amendment 5). */
export const TRANSVERSE_KEYS = ["G13", "G23"];
/** The rows of the own material a library material sends too, when given: the ply thickness the library may lack, and G13 and G23. */
const LIBRARY_TOO = ["ply_thickness", ...TRANSVERSE_KEYS];
/** The hints under the G13 and G23 fields of a library material: a blank field keeps the estimate shown. */
export const TRANSVERSE_HINTS: Record<string, string> = {
  G13: "Shear in the plane of the fibres and the thickness. Leave blank for the estimate.",
  G23: "Shear across the fibres, through the thickness. Leave blank for the estimate.",
};

export function tensionValues(form: StudioForm): StudioValues {
  const values: StudioValues = { form_version: FORM_VERSION, input: TENSION_INPUT };
  const units = unitsOf(form);
  // every number sent is in the coupon's units, and the package chooses the rest in them too (ADR-0090 amendment 2); mm-MPa goes unsaid,
  // so the package's choice of it, with its reason, stays under How we built it
  if (units !== DEFAULT_UNITS) values.units = units;
  const own = isOwnMaterial(form);
  for (const key of sentKeys(form)) {
    if (own ? key === "library" : OWN_MATERIAL_KEYS.includes(key) && !LIBRARY_TOO.includes(key)) continue;
    if (key === "standard" && !(form.test ?? "").trim()) continue; // a new form: the package chooses D3039
    const text = (form[key] ?? "").trim();
    if (!text) continue;
    if (atDefault(form, key, units)) continue;
    const kind = fieldByKey[key]?.kind;
    values[key] = (kind === "number" || kind === "whole" || kind === "angle") && NUMBER.test(text) ? Number(text) : text;
  }
  return values;
}

/** The values file of a plate set up on the model tree: every row the form shows for a plate, its supports, loads and regions, and
 * `"input": "plate"`, so the package chooses what the engineer is not asked for (who and when, the element size left blank, G13 and G23
 * of a library material), each with its reason (ADR-0089 amendment 8). The full form sends a plate without it, and is asked for every row. */
export function plateTreeValues(form: StudioForm, lists: Record<string, unknown[]>): StudioValues {
  return { ...buildValues(form, lists), input: PLATE_INPUT };
}

/** The values the workspace sends for the project as it stands, by every path that sends them (the tree's Run analysis, the chat, the
 * live solve, the model's file), so they are one model: with every test offered (`allTests`, the development view) every row, as the full
 * form states it; else the tension screen's own rows, or a plate's with what the package chooses for it. */
export function workspaceValues(form: StudioForm, lists: PlateLists, allTests: boolean): StudioValues {
  if (form.test === PLATE_TEST) return allTests ? buildValues(form, plateValues(lists)) : plateTreeValues(form, plateValues(lists));
  return allTests ? buildValues(form) : tensionValues(form);
}
/** Whether a plate on the model tree has what it needs to be built: its material, layup and size, something held and a load. */
export function plateTreeReady(form: StudioForm, lists: PlateLists): boolean {
  const tabs = fieldByKey.tab_length?.label; // a plate's tabs are optional
  return tensionMissing(form).every((m) => m === tabs) && lists.supports.length > 0 && (lists.loads.length > 0 || lists.supports.some((s) => s.value.trim() !== ""));
}

export type BuiltRow = { row: string; value: unknown; reason: string };
export type BuiltLine = { key: string; label: string; value: string; reason: string };

/** The rows "Model settings" shows: the engineering choices (audit fea-run-15), and an own material's name and source when the package
 * wrote them (ADR-0090 amendment 3), since the engineer would otherwise type them. Who set the coupon up, the day, where its size is
 * recorded from and the grip region are the record's bookkeeping, kept in the checklist and the package, not shown here. */
export const SHOWN_BUILT = ["test", "units", "standard", "width", "length", "tab_length", "overhang", "strain_device", "strain_length", "grips", "control", "value",
  "element_size", "own_name", "own_source", "G13", "G23", "criteria"];
/** The package's values in words, not codes (audit fea-run-12): "nodal" grips hold every node of each tab, which an engineer calls clamped. */
const VALUE_WORDS: Record<string, Record<string, string>> = {
  grips: { nodal: "Clamped", coupling: "Through a reference point" },
  criteria: { all: "All", none: "None" },
  control: { displacement: "Displacement", force: "Force" },
  strain_device: { extensometer: "Extensometer", "strain gauge": "Strain gauge" },
};

/** The number the software chose for each row left blank, from the latest check's `built` list, by row: what a blank field under Change
 * settings stands for, shown as its placeholder so the size, the load and the mesh read as values in use, not as nothing (ADR-0090
 * amendment 1). The page chooses none of them; with no check yet there are none. */
export function valuesInUse(checklist: Checklist | null): Record<string, string> {
  return Object.fromEntries((checklist?.built ?? []).filter((b) => typeof b.value === "number")
    .map((b) => [b.row, formatNumber(b.value as number, { zeros: false })]));
}

/** The checklist's list of what the software chose, as lines: the row's label in the coupon's units, the value in words, and why; only the
 * engineering rows, in the order the package chose them. The value row is labelled by its loading type ("Applied displacement (mm)"). */
export function builtLines(checklist: Checklist | null, units = "mm-MPa"): BuiltLine[] {
  const built: BuiltRow[] = (checklist?.built ?? []).filter((b) => SHOWN_BUILT.includes(b.row));
  const lab = unitLabels(units);
  const control = String(built.find((b) => b.row === "control")?.value ?? "");
  return built.map((b) => {
    const field = fieldByKey[b.row];
    const label = b.row === "value" && (control === "displacement" || control === "force")
      ? `Applied ${control} (${lab[control === "force" ? "force" : "length"]})` : tensionLabel(b.row, units);
    const value = typeof b.value === "number" ? `${b.value}${field?.unit && !/\(/.test(label) ? ` ${lab[field.unit] ?? ""}` : ""}`
      : b.row === "units" ? unitWords(String(b.value)) : b.row === "test" ? sentenceCase(String(b.value))
        : VALUE_WORDS[b.row]?.[String(b.value)] ?? String(b.value);
    return { key: b.row, label, value, reason: b.reason };
  });
}
/** A name for the material copied out of a library record: the record's id in capitals, as a name the decks accept (a letter first, then
 * letters, digits, - and _). An id that starts with a digit, as "7781-5245c" does, takes an M in front. */
export function ownNameFromLibrary(id: string): string {
  const cleaned = id.toUpperCase().replace(/[^A-Za-z0-9_-]/g, "-").slice(0, 79);
  return /^[A-Za-z]/.test(cleaned) ? cleaned : `M${cleaned}`;
}

/** The chosen library material's values copied into the engineer's own rows (ADR-0111 amendment 6), so a material picked from the library
 * can be edited rather than only read. Every constant goes across exactly as the engine wrote it, never as the four figures the page
 * prints, so copying and changing nothing changes no number; G13 and G23 carry the estimates the coupon was already built with, and the
 * source names the record the numbers came from. The coupon then holds the engineer's own constants, as one typed from the start does: the
 * library's record is no longer cited, because the numbers are no longer only its own. Null when no library material is chosen. */
export function ownFromLibrary(form: StudioForm): StudioForm | null {
  const id = (form.library ?? "").trim();
  const units = unitsOf(form);
  const picked = libraryOptions.find((m) => m.id === id);
  const v = libraryValuesIn(id, units);
  // the moduli as the rows hold them (MPa, not the GPa the step prints): `library_constants`, written by the engine in every system
  const c = libraryConstantsIn(id, units);
  if (!picked || !v || !c) return null;
  const text = (x: number | null): string => (x === null ? "" : String(x));
  return {
    library: "",
    own_name: ownNameFromLibrary(id),
    own_E1: text(c.E1), own_E2: text(c.E2), own_G12: text(c.G12), own_nu12: text(v.nu12),
    ...(v.strengths
      ? { own_F1t: text(v.strengths.F1t), own_F1c: text(v.strengths.F1c), own_F2t: text(v.strengths.F2t), own_F2c: text(v.strengths.F2c), own_F6: text(v.strengths.F6) }
      : { own_F1t: "", own_F1c: "", own_F2t: "", own_F2c: "", own_F6: "" }),
    // the ply thickness the library gives, if any; a record without one leaves the row for the engineer, as picking it does
    ply_thickness: (form.ply_thickness ?? "").trim() || text(c.ply_thickness),
    // the values the coupon was already built with: the engineer's own if they gave them, else the estimates, now theirs to change
    G13: (form.G13 ?? "").trim() || text(v.estimates.G13), G23: (form.G23 ?? "").trim() || text(v.estimates.G23),
    own_source: `${picked.name} from our library, edited here${picked.source ? ` · ${picked.source}` : ""}`,
  };
}

/** One constant of the chosen material as the Material step shows it: its symbol, its value with the unit, and whether it is an estimate. */
export type ValueLine = { key: string; label: string; value: string; estimate?: boolean };

/** The chosen library material's constants, shown under the choice in the Material step (ADR-0111 amendment 4), as the engine wrote them
 * in the coupon's system (`library_values`): the stiffness column (E1, E2, G12, nu12, and the ply thickness when the library gives one)
 * and the strength column, null for a material the library gives no strengths for. Null for the engineer's own material, whose values
 * are the fields they typed, and before a material is chosen. The page converts nothing; it only prints by the one number rule. */
export function libraryValueLines(form: StudioForm, { ownTransverse = false }: { ownTransverse?: boolean } = {}): {
  stiffness: ValueLine[]; strengths: ValueLine[] | null; transverse: { estimates: Record<string, string>; rule: string };
} | null {
  if (isOwnMaterial(form)) return null;
  const units = unitsOf(form);
  const v = libraryValuesIn(form.library, units);
  if (!v) return null;
  const lab = unitLabels(units);
  const n = (x: number) => formatNumber(x, { zeros: false });
  const line = (key: string, label: string, value: string, estimate = false): ValueLine => ({ key, label, value, ...(estimate ? { estimate } : {}) });
  // G13 and G23 the library does not give: the estimates, marked, unless the engineer gives their own in the fields (ADR-0111 amendment 5)
  const transverse = ownTransverse ? [] : [line("G13", "G13", `${n(v.G13)} ${lab.modulus}`, true), line("G23", "G23", `${n(v.G23)} ${lab.modulus}`, true)];
  const stiffness = [
    line("E1", "E1", `${n(v.E1)} ${lab.modulus}`), line("E2", "E2", `${n(v.E2)} ${lab.modulus}`), line("G12", "G12", `${n(v.G12)} ${lab.modulus}`),
    ...transverse, line("nu12", "ν12", n(v.nu12)),
    ...(v.ply_thickness === null ? [] : [line("ply_thickness", "Ply", `${n(v.ply_thickness)} ${lab.length}`)]),
  ];
  const strengths = v.strengths
    ? (["F1t", "F1c", "F2t", "F2c", "F6"] as const).map((role) => line(role, role, `${n(v.strengths![role])} ${lab.stress}`)) : null;
  return { stiffness, strengths, transverse: { estimates: { G13: n(v.estimates.G13), G23: n(v.estimates.G23) }, rule: v.transverse_rule } };
}

const sentenceCase = (text: string): string => (text ? text.charAt(0).toUpperCase() + text.slice(1) : text);
