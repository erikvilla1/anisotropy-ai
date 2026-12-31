/** The repair's page (ADR-0135): one stepped patch repair, the same table a repair file holds (ADR-0131), edited on the page, worked by
 * the engine's hand calculation on every change (ADR-0130) and, on request, solved as a slice in CalculiX (ADR-0132), its bond followed
 * until it lets go (ADR-0140) and the whole carried until its plies and its bond cannot hold the load (ADR-0141). Nothing here
 * computes a result: the description is sent as it stands, the engine reads it by its own rules and refuses what is wrong by name, and
 * the page shows its numbers. What this file does is keep the description (its fields, its two kinds, its materials), write it out as a
 * repair file, and word the engine's and the solver's answers. */
import choices from "./repair-choices.json";
import { NO_FACTOR } from "./repair-safety";
import { shown, unitText, valueAt, wingToml, withValue, type CardVerdict, type WingDescription, type WingValue } from "./wing";

/** A repair's description: the object a repair file's TOML reads as. Its tables and keys are the engine's
 * (engine/src/anisotropy_engine/repair/repair_file.py). */
export type RepairDescription = WingDescription;
export type RepairValue = WingValue;

/** The flush example: a stepped cut filled level, with a cover ply (engine/examples/example-patch-repair.toml). */
export const EXAMPLE_REPAIR: RepairDescription = choices.example as unknown as RepairDescription;
/** The example of a patch bonded on top over a hole (engine/examples/example-external-patch-repair.toml). */
export const EXTERNAL_REPAIR: RepairDescription = choices.external as unknown as RepairDescription;
/** The library's ply materials a repair can name; `strengths` says whether the plies of that material can be checked, `woven`
 * whether its record is a woven fabric (ADR-0197). */
export const REPAIR_MATERIALS: readonly { id: string; name: string; strengths: boolean; woven: boolean }[] = choices.materials;

export type RepairKind = "flush" | "external";
export const REPAIR_KINDS: readonly { id: RepairKind; label: string; detail: string }[] = [
  { id: "flush", label: "Flush, in a stepped cut", detail: "The damage is cut out in steps and the cut is filled level with patch plies." },
  { id: "external", label: "Bonded on top, over a hole", detail: "A stepped patch is made flat and bonded on the laminate's top face." },
];
export const kindOf = (repair: RepairDescription): RepairKind => (repair.kind === "external" ? "external" : "flush");

// ----------------------------------------------------------------------------------------------- units

export type RepairUnits = "mm-MPa" | "SI" | "US" | "psi";
export type RepairUnitKind = "length" | "modulus" | "stress" | "load" | "energy" | "stiffness";
/** The engine's labels for each kind in each system (engine units.py); the page shows them, the engine converts. A fracture energy is
 * stated as a force per length, the same unit as the load per unit width (1 N/mm is 1 kJ/m²); a stiffness between two plies that may
 * part (ADR-0200) as a stress per length. */
export const REPAIR_UNIT_LABELS: Record<RepairUnits, Record<RepairUnitKind, string>> = {
  "mm-MPa": { length: "mm", modulus: "MPa", stress: "MPa", load: "N/mm", energy: "N/mm", stiffness: "MPa/mm" },
  SI: { length: "mm", modulus: "GPa", stress: "MPa", load: "N/m", energy: "N/m", stiffness: "MPa/mm" },
  US: { length: "in", modulus: "Msi", stress: "ksi", load: "lb/in", energy: "lb/in", stiffness: "ksi/in" },
  psi: { length: "in", modulus: "psi", stress: "psi", load: "lb/in", energy: "lb/in", stiffness: "psi/in" },
};
export const REPAIR_UNIT_WORDS: Record<RepairUnits, string> = {
  "mm-MPa": "mm, MPa, N/mm", SI: "mm, GPa and MPa, N/m", US: "in, Msi and ksi, lb/in", psi: "in, psi, lb/in",
};
export function unitsOf(repair: RepairDescription): RepairUnits {
  return repair.units === "SI" || repair.units === "US" || repair.units === "psi" ? repair.units : "mm-MPa";
}

// ----------------------------------------------------------------------------------------------- the fields of each step

/** A field of the setup: where its value sits in the description, what it is and its unit kind. A `list` field holds ply angles typed
 * as a list; an `optional` one may be left empty, which removes it from the description; a `whole` one is a count. */
export type RepairField = {
  path: string; label: string; hint?: string; unit?: RepairUnitKind | "deg"; optional?: boolean; list?: boolean; whole?: boolean;
};

export const DAMAGE_FIELDS: Record<RepairKind, readonly RepairField[]> = {
  flush: [
    { path: "damage.diameter", label: "Deepest cut, diameter", unit: "length", hint: "The cut round the damage at the bottom of the steps." },
    { path: "steps.count", label: "Steps", whole: true, hint: "Each step is one cut, wider than the one below." },
    { path: "steps.length", label: "Step length", unit: "length", hint: "How much wider each cut is all round: the ledge the patch bonds to. A list gives each ledge its own length, from the widest step inward." },
    { path: "steps.plies", label: "Plies in each step", whole: true, optional: true, hint: "1 unless said." },
  ],
  external: [
    { path: "damage.diameter", label: "Hole diameter", unit: "length" },
    { path: "steps.count", label: "Steps", whole: true, hint: "The patch thins toward its edge in this many steps." },
    { path: "steps.length", label: "Step length", unit: "length", hint: "The ledge of each step, at the patch's edge." },
    { path: "steps.plies", label: "Patch plies in each step", whole: true, optional: true, hint: "1 unless said." },
  ],
};
export const EXTERNAL_PATCH_FIELDS: readonly RepairField[] = [
  { path: "patch.layup", label: "Patch plies", unit: "deg", list: true, hint: "From the ply on the laminate upward: steps × plies in each step of them." },
  { path: "patch.overlap", label: "Overlap past the hole", unit: "length", hint: "How far the whole patch, its shortest plies, reaches past the hole's edge." },
];
export const FLUSH_PATCH_FIELD: RepairField = {
  path: "patch.layup", label: "Patch plies", unit: "deg", list: true, optional: true,
  hint: "Deepest ply first, one for each ply removed (above the resin, when the deepest step is filled with resin). Left empty, the patch repeats the angles of the plies removed.",
};
/** What fills a flush repair's deepest step (ADR-0199): its group of patch plies, as every step is filled unless said, or a resin cast
 * into it, stated by its Young's modulus and Poisson's ratio. */
export const POCKET_FILLS: readonly { id: "patch" | "resin"; label: string; detail: string }[] = [
  { id: "patch", label: "Patch plies", detail: "Every step holds its group of patch plies." },
  { id: "resin", label: "Resin", detail: "A resin cast into the deepest step, level with the ledge above it, with no adhesive under it or beside it. The patch's plies fill the steps above it, one group fewer, and the adhesive runs over the resin." },
];
export const POCKET_FIELDS: readonly RepairField[] = [
  { path: "pocket.E", label: "Resin's Young's modulus", unit: "modulus" },
  { path: "pocket.nu", label: "Resin's Poisson's ratio" },
];
export function pocketFill(repair: RepairDescription): "patch" | "resin" {
  return valueAt(repair, "pocket.fill") === "resin" ? "resin" : "patch";
}
/** The description with its deepest step filled with resin, keeping what the resin's table already states, or with patch plies again,
 * the resin's table gone. No resin constant is guessed: the engine asks for the ones left out. */
export function withPocket(repair: RepairDescription, fill: "patch" | "resin"): RepairDescription {
  if (fill === "patch") {
    const out: RepairDescription = { ...repair };
    delete out.pocket;
    return out;
  }
  const pocket = { ...tableOf(repair, "pocket"), fill: "resin" };
  if ("pocket" in repair) return { ...repair, pocket };
  const entries = Object.entries(repair);  // the table where the engine's file states it: after the patch, before the cover plies
  const at = entries.findIndex(([key]) => ["cover", "adhesive", "panel", "applied"].includes(key));
  entries.splice(at < 0 ? entries.length : at, 0, ["pocket", pocket]);
  return Object.fromEntries(entries);
}
export const COVER_FIELDS: readonly RepairField[] = [
  { path: "cover.layup", label: "Cover plies", unit: "deg", list: true, hint: "Lowest first: the plies laid over the filled cut." },
  { path: "cover.overlap", label: "Overlap past the widest cut", unit: "length" },
];
export const ADHESIVE_FIELDS: readonly RepairField[] = [
  { path: "adhesive.shear_modulus", label: "Shear modulus", unit: "stress" },
  { path: "adhesive.thickness", label: "Bondline thickness", unit: "length" },
  { path: "adhesive.shear_strength", label: "Shear strength", unit: "stress", optional: true, hint: "The stress at the adhesive's elastic limit. Without it no elastic limit load is given." },
  { path: "adhesive.poisson", label: "Poisson's ratio", optional: true, hint: "For the solve of the slice." },
  { path: "adhesive.peel_strength", label: "Peel strength", unit: "stress", optional: true, hint: "The stress pulling the patch off that the bond can take. With it the solved slice judges the peel stress." },
  { path: "adhesive.peel_energy", label: "Fracture energy, peel", unit: "energy", optional: true,
    hint: "To follow the bond until it lets go: the energy to part a unit area of the bond by pulling it open. 1 N/mm is 1 kJ/m²." },
  { path: "adhesive.shear_energy", label: "Fracture energy, shear", unit: "energy", optional: true, hint: "The energy to part a unit area of the bond by sliding it." },
];
/** Where the patch's plies may part from each other in the run that carries the repair until it cannot hold the load (ADR-0200): never,
 * as every run did before; between every two of the patch's plies and cover plies that lie one on the other; or only where one group of
 * plies lies on another, each step's plies one group and the cover plies one. */
export const DELAMINATION_PLACES: readonly { id: "none" | "plies" | "groups"; label: string; detail: string }[] = [
  { id: "none", label: "Never", detail: "The patch's plies stay whole between them; only the bond and the plies themselves fail." },
  { id: "plies", label: "Between any two plies", detail: "Wherever two of the patch's plies or cover plies lie one on the other, they may soften and part by the law stated below, as the bond does." },
  { id: "groups", label: "Between groups of plies", detail: "Only where one step's plies lie on another's, or the cover plies on the patch: each group stays whole within itself." },
];
/** The law between two plies that may part (ADR-0200): its strengths and energies stated, its two stiffnesses stated or left to the
 * repair, which sets them from the plies beside the line (amendment 1). */
export const DELAMINATION_FIELDS: readonly RepairField[] = [
  { path: "delamination.peel_stiffness", label: "Stiffness, peel", unit: "stiffness", optional: true, hint: "How stiffly the two plies hold together before they soften, per unit area: a stress per length. Leave both stiffnesses empty and the repair sets them from the plies beside the line, 50 E3 / t in peel and 50 G13 / t in shear, stiff enough to leave the plies as one until they soften." },
  { path: "delamination.shear_stiffness", label: "Stiffness, shear", unit: "stiffness", optional: true },
  { path: "delamination.peel_strength", label: "Peel strength", unit: "stress", hint: "The stress pulling the two plies apart at which they begin to soften." },
  { path: "delamination.shear_strength", label: "Shear strength", unit: "stress" },
  { path: "delamination.peel_energy", label: "Fracture energy, peel", unit: "energy", hint: "The energy to part a unit area between the plies by pulling them open. 1 N/mm is 1 kJ/m²." },
  { path: "delamination.shear_energy", label: "Fracture energy, shear", unit: "energy" },
];
export function delaminationPlace(repair: RepairDescription): "none" | "plies" | "groups" {
  const between = valueAt(repair, "delamination.between");
  return between === "plies" || between === "groups" ? between : "none";
}
/** The description with the patch's plies able to part where `between` says, keeping the law the table already states, or never, the
 * table gone. No value of the law is guessed: the engine asks for the ones left out. */
export function withDelamination(repair: RepairDescription, between: "none" | "plies" | "groups"): RepairDescription {
  if (between === "none") {
    const out: RepairDescription = { ...repair };
    delete out.delamination;
    return withoutLeftRanges(out);
  }
  const delamination = { ...tableOf(repair, "delamination"), between };
  if ("delamination" in repair) return { ...repair, delamination };
  const entries = Object.entries(repair);  // the table where the engine's file states it: after the adhesive, before the panel
  const at = entries.findIndex(([key]) => ["panel", "applied"].includes(key));
  entries.splice(at < 0 ? entries.length : at, 0, ["delamination", delamination]);
  return Object.fromEntries(entries);
}
/** How the panel is held under its load (ADR-0195): flat on its back face, as on its structure, or, for a strip, gripped at its two ends
 * as in a test machine and free to bend between them, the panel's length then being its free length between the grips. */
export const PANEL_HOLDS: readonly { id: "flat" | "ends"; label: string; detail: string }[] = [
  { id: "flat", label: "Held flat on its back face", detail: "As a panel on its structure nearly is: it does not bend." },
  { id: "ends", label: "Gripped at its ends, free to bend", detail: "A strip in a test machine. The panel's length is its free length between the grips; a patch on one side bends it, and its pull straightens it again." },
];
export function panelHeld(repair: RepairDescription): "flat" | "ends" {
  return valueAt(repair, "panel.held") === "ends" ? "ends" : "flat";
}
/** A gauge on a strip gripped at its ends (ADR-0196), centred on the repair, as the strip's test reads it: its length and the face it
 * reads, the back (the laminate's own face) unless said. */
export const GAUGE_FIELD: RepairField = { path: "panel.gauge", label: "Gauge length", unit: "length", optional: true,
  hint: "An extensometer's or a strain gauge's length, centred on the repair. With it the solve reads the strain over it and the modulus a test reads." };
export const GAUGE_FACES: readonly { id: "back" | "front"; label: string }[] = [
  { id: "back", label: "On the back face, the laminate's own" }, { id: "front", label: "On the front face, the repair's side" },
];
export function panelGauge(repair: RepairDescription): { length: number | null; face: "back" | "front" } {
  const length = valueAt(repair, "panel.gauge");
  return { length: typeof length === "number" ? length : null, face: valueAt(repair, "panel.gauge_face") === "front" ? "front" : "back" };
}
export const PANEL_FIELDS: readonly RepairField[] = [
  { path: "panel.length", label: "Panel length", unit: "length", optional: true, hint: "Along the load. The hand calculation does not use the panel's size; the 3D view and the solve of the slice do." },
  { path: "panel.width", label: "Panel width", unit: "length", optional: true },
  { path: "applied.load", label: "Load per unit width", unit: "load", optional: true, hint: "Tension positive. Without it the repair is described and drawn, not worked." },
];
/** A ply material typed in full: every one of these, in the file's units. */
export const TYPED_MATERIAL_FIELDS: readonly { key: string; label: string; unit?: RepairUnitKind; text?: boolean }[] = [
  { key: "name", label: "Name", text: true }, { key: "E1", label: "E1, along the fibres", unit: "modulus" }, { key: "E2", label: "E2, across them", unit: "modulus" },
  { key: "G12", label: "G12", unit: "modulus" }, { key: "nu12", label: "ν12" }, { key: "ply_thickness", label: "Cured ply thickness", unit: "length" },
];
/** The ply strengths a typed material may state, all five or none: with them the solve checks which ply fails first. */
export const STRENGTH_FIELDS: readonly { key: string; label: string }[] = [
  { key: "F1t", label: "F1t" }, { key: "F1c", label: "F1c" }, { key: "F2t", label: "F2t" }, { key: "F2c", label: "F2c" }, { key: "F6", label: "F6" },
];
/** A ply material's four fracture energies, all four or none, for a library material or one typed in full (ADR-0141): with them the
 * repair can be carried until its plies and its bond cannot hold the load. Stated as a force per length, like the bond's. */
export const ENERGY_FIELDS: readonly { key: string; label: string }[] = [
  { key: "fibre_tension_energy", label: "Fibre break, pulled" }, { key: "fibre_compression_energy", label: "Fibre break, pressed" },
  { key: "matrix_tension_energy", label: "Matrix crack, opened" }, { key: "matrix_shear_energy", label: "Matrix crack, slid" },
];
/** A woven ply's five fracture energies (ADR-0197): its warp's and its weft's breaks, each pulled and pressed, and its crack in shear
 * between the two. It has no matrix crack that opens. */
export const WOVEN_ENERGY_FIELDS: readonly { key: string; label: string }[] = [
  { key: "fibre_tension_energy", label: "Warp break, pulled" }, { key: "fibre_compression_energy", label: "Warp break, pressed" },
  { key: "weft_tension_energy", label: "Weft break, pulled" }, { key: "weft_compression_energy", label: "Weft break, pressed" },
  { key: "matrix_shear_energy", label: "Crack in shear" },
];
/** How a ply's shear yields and softens before any crack (ADR-0203), as a fabric's resin does: its yield (the first three) and its damage (the last three), each all or none, for a library material or
 * one typed in full. The effective shear stress yields at the yield stress and hardens as yield + C e^n, e the plastic shear strain so
 * far; the shear damage begins at the onset and grows as min(rate ln(r), largest), r the largest effective stress over the onset. Only
 * the run that carries the repair until its plies cannot hold the load uses it. */
export const SHEAR_FIELDS: readonly { key: string; label: string; unit?: RepairUnitKind }[] = [
  { key: "shear_yield", label: "Shear yield stress", unit: "stress" }, { key: "shear_hardening", label: "Hardening coefficient C", unit: "stress" },
  { key: "shear_hardening_power", label: "Hardening power n" }, { key: "shear_damage_onset", label: "Shear damage onset S", unit: "stress" },
  { key: "shear_damage_rate", label: "Shear damage rate α" }, { key: "shear_damage_most", label: "Largest shear damage" },
];
const SHEAR_KEYS = SHEAR_FIELDS.map((f) => f.key);
/** A ply's constants through the thickness, all five: a woven ply states them, a unidirectional one may give ν23 alone. */
export const THROUGH_FIELDS: readonly { key: string; label: string; unit?: RepairUnitKind }[] = [
  { key: "E3", label: "E3, through the thickness", unit: "modulus" }, { key: "G13", label: "G13", unit: "modulus" }, { key: "G23", label: "G23", unit: "modulus" },
  { key: "nu13", label: "ν13" }, { key: "nu23", label: "ν23" },
];
/** How a ply's fibres run (ADR-0197): all along 1, a unidirectional tape, or both ways, a woven fabric. A library material's record says
 * which; a typed one is a tape unless said. */
export const WEAVES: readonly { value: "tape" | "woven"; label: string }[] = [{ value: "tape", label: "Unidirectional tape" }, { value: "woven", label: "Woven fabric" }];
const EVERY_ENERGY_KEY = [...new Set([...ENERGY_FIELDS, ...WOVEN_ENERGY_FIELDS].map((f) => f.key))];

/** Whether a table's ply material is woven: as its library record says, or as the table states it (ADR-0197); the patch and the cover
 * plies of the part under them are of its material. */
export function isWoven(repair: RepairDescription, table: MaterialTable): boolean {
  const stated = tableOf(repair, table);
  if (typeof stated.library === "string") return REPAIR_MATERIALS.find((m) => m.id === stated.library)?.woven === true;
  if (stated.weave !== undefined) return stated.weave === "woven";
  if (materialMode(repair, table) === "laminate") return isWoven(repair, table === "cover" ? "patch" : "parent");
  return false;
}
const TYPED_KEYS = [...TYPED_MATERIAL_FIELDS.map((f) => f.key), ...STRENGTH_FIELDS.map((f) => f.key), "weave"];
const LIBRARY_KEYS = ["library", "dataset"];

const lowerFirst = (text: string): string => (text ? text[0].toLowerCase() + text.slice(1) : text);
const upperFirst = (text: string): string => (text ? text[0].toUpperCase() + text.slice(1) : text);
const isTable = (value: RepairValue | undefined): value is RepairDescription => typeof value === "object" && value !== null && !Array.isArray(value);
const tableOf = (repair: RepairDescription, name: string): RepairDescription => (isTable(repair[name]) ? (repair[name] as RepairDescription) : {});

/** A table that names a ply material: the laminate's, the patch's, or the cover plies' (ADR-0131 amendment 3). */
export type MaterialTable = "parent" | "patch" | "cover";

/** How a table names its ply material: by the library, typed in full, or not at all, which for the patch is the laminate's material
 * and for the cover plies the patch's (both "laminate" here: the material of the part under it). */
export function materialMode(repair: RepairDescription, table: MaterialTable): "library" | "typed" | "laminate" {
  const stated = tableOf(repair, table);
  if (typeof stated.library === "string") return "library";
  return TYPED_KEYS.some((key) => key in stated) || table === "parent" ? "typed" : "laminate";
}

/** The step lengths as the repair file states them: one number for every step, or a list of one for each ledge from the widest step
 * inward (ADR-0131 amendment 3); null when neither is stated. */
export function stepLengths(repair: RepairDescription): number | number[] | null {
  const stated = valueAt(repair, "steps.length");
  if (typeof stated === "number") return stated;
  return Array.isArray(stated) && stated.length > 0 && stated.every((v) => typeof v === "number") ? (stated as number[]) : null;
}

/** The description with a table's material named by the library: its typed constants leave the file, the rest of the table stays. */
export function withLibraryMaterial(repair: RepairDescription, table: MaterialTable, id: string): RepairDescription {
  const kept = Object.fromEntries(Object.entries(tableOf(repair, table)).filter(([key]) => !TYPED_KEYS.includes(key) && !LIBRARY_KEYS.includes(key)));
  return withoutLeftRanges({ ...repair, [table]: { library: id, ...kept } }, repair);
}

/** The description with a table's material to be typed in full: the library's name leaves the file and the constants wait to be typed,
 * so the engine says which are missing until they are. Nothing is guessed. */
export function withTypedMaterial(repair: RepairDescription, table: MaterialTable): RepairDescription {
  const kept = Object.fromEntries(Object.entries(tableOf(repair, table)).filter(([key]) => !LIBRARY_KEYS.includes(key)));
  return withoutLeftRanges({ ...repair, [table]: { name: "", ...kept } }, repair);
}

/** The description with a typed material's weave changed (ADR-0197): "woven" is written, a tape leaves the key out as the file reads it
 * unless said, and the fracture energies that belong to the other weave leave the table, so the engine asks for the new weave's. */
export function withWeave(repair: RepairDescription, table: MaterialTable, weave: "tape" | "woven"): RepairDescription {
  const own = (weave === "woven" ? WOVEN_ENERGY_FIELDS : ENERGY_FIELDS).map((f) => f.key);
  const kept = Object.fromEntries(Object.entries(tableOf(repair, table)).filter(([key]) => key !== "weave" && (!EVERY_ENERGY_KEY.includes(key) || own.includes(key))));
  return withoutLeftRanges({ ...repair, [table]: weave === "woven" ? { ...kept, weave: "woven" } : kept });
}

/** The description with the patch of the laminate's own material, or the cover plies of the patch's: the table keeps what is not a
 * material's. */
export function withLaminateMaterial(repair: RepairDescription, table: "patch" | "cover" = "patch"): RepairDescription {
  const kept = Object.fromEntries(Object.entries(tableOf(repair, table)).filter(([key]) => !TYPED_KEYS.includes(key) && !LIBRARY_KEYS.includes(key)
    && !["E3", "G13", "G23", "nu13", "nu23"].includes(key) && !EVERY_ENERGY_KEY.includes(key) && !SHEAR_KEYS.includes(key)));
  const out: RepairDescription = { ...repair, [table]: kept };
  if (table === "patch" && Object.keys(kept).length === 0) delete out.patch;
  return withoutLeftRanges(out);
}

/** The description as the other kind of repair. The laminate, the damage, the steps, the adhesive, the panel and the load stay; what
 * belongs to one kind alone is taken from that kind's example, since the two kinds state their patch differently: a patch bonded on
 * top lists its plies and its overlap and has no cover plies; a flush one needs neither. */
export function withKind(repair: RepairDescription, kind: RepairKind): RepairDescription {
  if (kindOf(repair) === kind) return repair;
  const { patch: _patch, cover: _cover, kind: _kind, ...rest } = repair;
  if (kind === "flush") return withoutLeftRanges(rest);
  const steps = tableOf(repair, "steps");
  const count = typeof steps.count === "number" ? steps.count : 1;
  const per = typeof steps.plies === "number" ? steps.plies : 1;
  const example = tableOf(EXTERNAL_REPAIR, "patch");
  const layup = Array.isArray(example.layup) && example.layup.length === count * per ? example.layup : Array.from({ length: Math.max(1, count * per) }, () => 0);
  // `kind` goes with the first keys, before the tables, so the saved file reads as the engine's example does
  const plain = Object.fromEntries(Object.entries(rest).filter(([, value]) => !isTable(value)));
  const tables = Object.fromEntries(Object.entries(rest).filter(([, value]) => isTable(value)));
  const out: RepairDescription = {};
  for (const [key, value] of Object.entries({ ...plain, kind: "external", ...tables })) {
    out[key] = value as RepairValue;
    if (key === "steps") out.patch = { layup, overlap: typeof steps.length === "number" ? steps.length : Array.isArray(steps.length) && typeof steps.length[0] === "number"
      ? steps.length[0] : (example.overlap as number), shape: "round" };
  }
  if (!("patch" in out)) out.patch = { layup, overlap: example.overlap as number, shape: "round" };
  return withoutLeftRanges(out);
}

/** `withKind`, giving back what the repair had when it was last of that kind (`before`): a flush repair's cover plies; a patch on top's
 * outline, overlap and material, and its plies while the steps still take as many. Everything else is the repair as it is now, so a
 * kind tried and put back loses nothing. */
export function withKindKept(repair: RepairDescription, kind: RepairKind, before: RepairDescription | null): RepairDescription {
  const out = withKind(repair, kind);
  if (out === repair || !before || kindOf(before) !== kind) return out;
  let kept: RepairDescription | null = null;
  if (kind === "flush" && isTable(before.cover)) kept = { cover: before.cover };
  if (kind === "external" && isTable(before.patch)) {
    const made = tableOf(out, "patch"), old = before.patch;
    const steps = tableOf(out, "steps");
    const wanted = (typeof steps.count === "number" ? steps.count : 1) * (typeof steps.plies === "number" ? steps.plies : 1);
    kept = { patch: { ...old, layup: Array.isArray(old.layup) && old.layup.length === wanted ? old.layup : made.layup } };
  }
  if (!kept) return out;
  // the kept table goes where the example has it, after the steps
  const result: RepairDescription = {};
  for (const [key, value] of Object.entries(out)) {
    if (key in kept) continue;
    result[key] = value;
    if (key === "steps") Object.assign(result, kept);
  }
  return Object.keys(kept).every((key) => key in result) ? result : { ...result, ...kept };
}

/** The values that may be stated with a low and a high beside them (ADR-0141 amendment 14), by path: the engine's list. */
export const RANGED_PATHS: ReadonlySet<string> = new Set(choices.ranged);

/** The low and the high stated for a value (ADR-0141 amendment 14), or null. The table's key is the whole path, dot and all, as the
 * repair file writes it (`"adhesive.shear_energy" = [3.0, 9.0]`), so `valueAt` and `withValue` do not reach it. */
export function rangeAt(repair: RepairDescription, path: string): [number, number] | null {
  const ends = tableOf(repair, "range")[path];
  return Array.isArray(ends) && ends.length === 2 && ends.every((v) => typeof v === "number") ? (ends as [number, number]) : null;
}

/** The description with a value's low and high stated, or taken out (null); the table goes with its last one. */
export function withRange(repair: RepairDescription, path: string, ends: [number, number] | null): RepairDescription {
  const { [path]: _was, ...others } = tableOf(repair, "range");
  const { range: _range, ...rest } = repair;
  if (ends) return "range" in repair ? { ...repair, range: { ...tableOf(repair, "range"), [path]: ends } } : { ...rest, range: { [path]: ends } };
  return Object.keys(others).length ? { ...repair, range: others } : rest;
}

/** What is wrong with a low and a high as typed beside `value`, in a few words, or empty. The engine refuses the same. */
export function rangeProblem(low: number, high: number, value: RepairValue | undefined): string {
  if (!(low > 0)) return "The low must be more than zero.";
  if (!(low < high)) return "The low must be below the high.";
  if (typeof value !== "number") return "State the value itself too.";
  return value < low || value > high ? "The value must be between its low and its high." : "";
}

/** The description without the ranges a new material or a table taken out has left behind: of a value it no longer states, or in a table
 * whose material is another than `before`, whose low and high were the old material's (`kept_ranges` in the engine). */
export function withoutLeftRanges(repair: RepairDescription, before: RepairDescription = repair): RepairDescription {
  const another = (table: string) => isTable(repair[table]) && isTable(before[table]) && ["library", "dataset", "name"].some((key) => tableOf(repair, table)[key] !== tableOf(before, table)[key]);
  return Object.keys(tableOf(repair, "range")).filter((path) => typeof valueAt(repair, path) !== "number" || another(path.split(".")[0])).reduce((out, path) => withRange(out, path, null), repair);
}

/** The repair as a repair file (TOML), which the engine reads back as the same description. */
export const repairToml = (repair: RepairDescription): string => wingToml(repair);

/** The file name a repair is saved under: its title in lower case with hyphens, or "repair". */
export function repairFileName(repair: RepairDescription, extension = "toml"): string {
  const title = typeof repair.title === "string" ? repair.title : "";
  const slug = title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
  return `${slug || "repair"}.${extension}`;
}

/** Where this browser keeps its one repair (ADR-0135): the repair file's table. The repair page reads and writes it
 * (`components/workspace/repair-context.tsx`), and the part's page writes a repair cut from a wall there (ADR-0172 amendment 3). */
export const REPAIR_STORAGE_KEY = "anisotropy.repair.v1";

/** The repair a browser's storage holds under `REPAIR_STORAGE_KEY`, as its text; null when it holds none or something else. */
export function readKeptRepair(text: string | null): RepairDescription | null {
  try {
    const value: unknown = JSON.parse(text ?? "null");
    if (value && typeof value === "object" && !Array.isArray(value) && "parent" in value) return value as RepairDescription;
  } catch { /* something else: nothing kept */ }
  return null;
}

/** A conversation's repair before anything of it is stated (ADR-0136 amendment 10): no value is filled in for the engineer. */
export const EMPTY_REPAIR: RepairDescription = {};
/** Whether nothing of the repair is stated yet: only its name, its units or where it is from. */
export const repairEmpty = (repair: RepairDescription): boolean => Object.keys(repair).every((key) => key === "units" || key === "title" || key === "source");
/** Whether a repair states how long and how wide its panel is, which its 3D view, its shape and its solve need. */
export const panelStated = (repair: RepairDescription): boolean => typeof valueAt(repair, "panel.length") === "number" && typeof valueAt(repair, "panel.width") === "number";
/** The load at the adhesive's elastic limit by hand, whether or not a load is stated, or null where the adhesive states no strength. */
export const elasticLimit = (report: RepairReport): number | null => report.lap.answer?.elastic_limit_load ?? report.lap.elastic_limit_load ?? null;

/** Whether two descriptions are the same repair, value for value. */
/** Whether a solved slice answers for `next` by going with its load (ADR-0132 amendment 5): the same repair but for its load, the panel held
 * flat, and a pull still a pull. The service works the numbers, and refuses where this is wrong. */
export function goesWithLoad(solved: RepairDescription, slice: SliceReport, next: RepairDescription): boolean {
  const from = valueAt(solved, "applied.load"), to = valueAt(next, "applied.load");
  if (typeof from !== "number" || typeof to !== "number" || !(from * to > 0) || slice.model.hold === "ends") return false;
  return sameRepair(withValue(solved, "applied.load", to), next);
}
/** The span and the step of the load's slider: from one step up to a round number past twice the load and past the load by hand at which the
 * adhesive yields, whichever is more. It keeps the span it had while the load stands inside it, so the slider does not move under a hand. */
export function loadSpan(load: number, limit: number | null, before: { max: number; step: number } | null = null): { max: number; step: number } {
  const size = Math.abs(load);
  if (before && size <= before.max && size >= before.step) return before;
  const want = Math.max(2 * size, 1.25 * Math.abs(limit ?? 0)), power = 10 ** Math.floor(Math.log10(want));
  const max = ([1, 1.5, 2, 3, 4, 5, 6, 8, 10].find((n) => n * power >= want * (1 - 1e-9)) ?? 10) * power;
  const fine = 10 ** Math.floor(Math.log10(max / 100) + 1e-9), step = ([1, 2, 5, 10].find((n) => n * fine >= (max / 100) * (1 - 1e-9)) ?? 10) * fine; // a round step, so a round load is on it
  return { max: Number(max.toPrecision(3)), step: Number(step.toPrecision(1)) };
}

export const sameRepair =(a: RepairDescription | null, b: RepairDescription | null): boolean => a !== null && b !== null && JSON.stringify(a) === JSON.stringify(b);

/** A layup as it is read aloud: "[45/0/−45/90]". */
export function layupText(angles: RepairValue | undefined): string {
  return Array.isArray(angles) ? `[${angles.map((a) => String(a).replace("-", "−")).join("/")}]` : "";
}

/** A stated value as the page prints it: a list of ply angles as a layup, a list of lengths (a step length for each ledge) in its
 * unit, a number as typed, a word as it is. */
function statedText(value: RepairValue | undefined, unit: string): string {
  if (value === undefined) return "";
  if (Array.isArray(value) && unit) return `${value.map((v) => String(v).replace(/^-/, "−")).join(", ")} ${unit}`;
  if (Array.isArray(value)) return `${layupText(value)}, ${value.length} ${value.length === 1 ? "ply" : "plies"}`;
  return `${String(value).replace(/^-/, "−")}${unit ? ` ${unit}` : ""}`;
}

/** The low and the high stated beside a value, as they follow it in a row (ADR-0141 amendment 14): "; low 3, high 9". Empty without them. */
function endsText(repair: RepairDescription, path: string): string {
  const ends = rangeAt(repair, path);
  return ends ? `; low ${ends[0]}, high ${ends[1]}` : "";
}

/** A table's ply material as rows: the library's name, or the constants typed. */
function materialRows(repair: RepairDescription, table: MaterialTable, units: Record<RepairUnitKind, string>): [string, string][] {
  const stated = tableOf(repair, table);
  const mode = materialMode(repair, table);
  if (mode === "laminate") return [["Ply material", table === "cover" ? "The patch's" : "The laminate's"]];
  const through = ["E3", "G13", "G23", "nu13", "nu23"].filter((key) => key in stated)
    .map((key): [string, string] => [key.replace("nu", "ν"), statedText(stated[key], key.startsWith("nu") ? "" : units.modulus)]);
  const woven = isWoven(repair, table);
  const energies = (woven ? WOVEN_ENERGY_FIELDS : ENERGY_FIELDS).filter((f) => f.key in stated)
    .map((f): [string, string] => [`Energy of a ${lowerFirst(f.label)}`, statedText(stated[f.key], units.energy) + endsText(repair, `${table}.${f.key}`)]);
  const weave: [string, string][] = woven ? [["Weave", "Woven fabric"]] : [];
  const shear = SHEAR_FIELDS.filter((f) => f.key in stated).map((f): [string, string] => [f.label, statedText(stated[f.key], f.unit ? units[f.unit] : "")]);
  if (mode === "library") {
    const found = REPAIR_MATERIALS.find((m) => m.id === stated.library);
    return [["Ply material", found?.name ?? String(stated.library)], ...weave, ...through, ...energies, ...shear];
  }
  const typed = TYPED_MATERIAL_FIELDS.filter((f) => f.key in stated).map((f): [string, string] => [f.label, statedText(stated[f.key], f.unit ? units[f.unit] : "")]);
  const strengths = STRENGTH_FIELDS.filter((f) => f.key in stated).map((f): [string, string] => [f.label, statedText(stated[f.key], units.stress) + endsText(repair, `${table}.${f.key}`)]);
  return [...typed, ...weave, ...through, ...strengths, ...energies, ...shear];
}

/** What the description states, grouped as the page's steps are, for the report: every value as it was typed, with its unit. A value
 * left out is not listed, so the report says only what the file says. */
export function statedGroups(repair: RepairDescription): { title: string; rows: [string, string][] }[] {
  const kind = kindOf(repair), units = REPAIR_UNIT_LABELS[unitsOf(repair)];
  const rows = (fields: readonly RepairField[]): [string, string][] => fields.filter((f) => valueAt(repair, f.path) !== undefined)
    .map((f) => [f.label, statedText(valueAt(repair, f.path), f.unit && f.unit !== "deg" ? units[f.unit] : "") + endsText(repair, f.path)]);
  const kindWords = REPAIR_KINDS.find((k) => k.id === kind);
  const groups: { title: string; rows: [string, string][] }[] = [
    { title: "Repair", rows: [["Kind", kindWords ? kindWords.label : kind], ["Units", REPAIR_UNIT_WORDS[unitsOf(repair)]]] },
    { title: "Laminate", rows: [...materialRows(repair, "parent", units), ["Plies, bottom ply first", statedText(valueAt(repair, "parent.layup"), "")]] },
    { title: kind === "external" ? "Hole and steps" : "Damage and steps", rows: rows(DAMAGE_FIELDS[kind]) },
    { title: "Patch", rows: [...materialRows(repair, "patch", units), ...rows(kind === "external" ? EXTERNAL_PATCH_FIELDS : [FLUSH_PATCH_FIELD]),
      ...(kind === "external" && typeof valueAt(repair, "patch.shape") === "string" ? [["Shape", String(valueAt(repair, "patch.shape"))] as [string, string]] : [])] },
    ...(kind === "flush" && pocketFill(repair) === "resin" ? [{ title: "Deepest step", rows: [["Filled with", typeof valueAt(repair, "pocket.name") === "string" ? `${valueAt(repair, "pocket.name")} (resin)` : "Resin"] as [string, string], ...rows(POCKET_FIELDS)] }] : []),
    ...(kind === "flush" && valueAt(repair, "cover.layup") !== undefined ? [{ title: "Cover plies", rows: [...materialRows(repair, "cover", units), ...rows(COVER_FIELDS)] }] : []),
    { title: "Adhesive", rows: rows(ADHESIVE_FIELDS) },
    ...(delaminationPlace(repair) !== "none" ? [{ title: "Plies parting", rows: [["Between", DELAMINATION_PLACES.find((d) => d.id === delaminationPlace(repair))?.label ?? ""] as [string, string],
      ...rows(DELAMINATION_FIELDS)] }] : []),
    { title: "Panel and load", rows: [...rows(PANEL_FIELDS), ...rows([GAUGE_FIELD]),
      ...(panelGauge(repair).length !== null ? [["Gauge on", `the ${panelGauge(repair).face} face`] as [string, string]] : [])] },
  ];
  return groups.filter((g) => g.rows.length > 0);
}

// ----------------------------------------------------------------------------------------------- the engine's answer

export type RegionKind = "parent" | "patch" | "cover" | "adhesive" | "resin";
/** One rectangle of the half slice (ADR-0131): `r` from the repair's middle, `z` from the laminate's bottom face, in the file's length. */
export type RepairRegion = { kind: RegionKind; name: string; r0: number; r1: number; z0: number; z1: number; angle: number | null; step: number | null };
export type LapStep = { name: string; length: number; patch_thickness: number; patch_modulus: number; laminate_thickness: number; laminate_modulus: number };
export type LapAnswer = {
  units: { force: string; stress: string; length: string };
  lambda_length: number[]; shared_forces: number[]; boundary_forces: number[]; shear_at_ends: [number, number][];
  peak_shear: { value: number; step: number; end: "start" | "end" };
  adherend_stresses: [number, number][]; elastic_limit_load?: number;
};
export type RepairReport = {
  units: { length: string; area: string; volume: string; modulus: string; force: string; stress: string };
  kind: RepairKind; patch_shape: "round" | "strip";
  sizes: { thickness: number; patch_thickness: number; depth: number; through: boolean; plies_removed: number; plies_left: number; cut_radii: number[];
    patch_diameter: number; repair_diameter: number };
  patch_layup: number[]; regions: RepairRegion[];
  /** what each part measures; with no panel stated, nothing of the laminate's extent (ADR-0136 amendment 10) */
  areas: Partial<Record<RegionKind, number>>; volumes: Partial<Record<RegionKind, number>>; bond_lengths: Record<string, number>;
  /** `elastic_limit_load` here where no load is stated: the load the adhesive takes to its elastic limit (ADR-0136 amendment 10) */
  lap: { ends_at_the_middle: boolean; steps: LapStep[]; load?: number; answer?: LapAnswer; elastic_limit_load?: number };
  /** what the answer leaves out, a sentence each: the buckling of a pushed panel (ADR-0141 amendment 11) */
  not_checked?: string[];
  /** the library's typical published values the repair is worked with, where the sentence asked for them (ADR-0240) */
  from_library?: { of: string; name: string; citation: string; page: number; conditions: string; values: { is: string; value: number; unit: string }[] }[];
};
export type RepairViews = {
  /** to the panel's end, or null where the panel's length is not stated */
  half_length: number | null; outer: number; boundaries: { name: string; r: number }[];
  lap?: { r: number[]; shear: number[]; patch_force: number[] };
};
export type SolveNeed = { path: string; words: string };
/** `bond_needs` is what following the bond until it lets go still needs (ADR-0140); an analysis service that does not follow bonds
 * yet leaves it out, and the page then offers no such run. `ply_needs` is the same for carrying the repair until its plies and its
 * bond cannot hold the load (ADR-0141). */
export type RepairAnswer = { run_id: string | null; engine_version: string; repair: RepairDescription; report: RepairReport; views: RepairViews; needs: SolveNeed[];
  bond_needs?: SolveNeed[]; ply_needs?: SolveNeed[];
  /** the Repair agent's own checks of the hand calculation (ADR-0208), which the chat says as warnings (amendment 2); read by `readOwnChecks` */
  standing?: unknown };

export type SlicePeak = { value: number; r: number; part: string };
/** A ply at every station the solved slice has of it (ADR-0132 amendment 4), each the mean through its thickness, from the mesh's line
 * `column` outward: its stress along the load, its stress along its fibres, and the part of its strength used, absent where its material has
 * no strengths. */
export type PlyAlong = { column: number; load: number[]; stress: number[]; used?: number[] };
/** The solved mesh (ADR-0132 amendment 4): its lines along the load and through the thickness, and each part's own elements, one layer
 * after another from the bottom, `columns` in a layer, from line `column` and line `layer`. */
export type SliceElements = { r: number[]; z: number[]; parts: { name: string; column: number; layer: number; columns: number; along: number[]; through: number[]; shear: number[] }[] };
export type SlicePly = { along?: PlyAlong; name: string; kind: RegionKind; angle: number; strength_ratio: number | null; mode: string | null; r: number | null; stress: number[] | null };
/** The solved slice (ADR-0132), as `slice_report` gives it in the file's units. */
export type SliceReport = {
  units: { length: string; stress: string; force: string }; load: number;
  /** the load the slice was solved at, where this answer is that solve worked for another load (ADR-0132 amendment 5) */
  scaled_from?: number;
  model: { solver: string; element: string; elements: number; nodes: number; equations: number | null; seconds: number; element_size: number; fine_size: number;
    hold: string; cut_faces: "open" | "bonded"; width?: "far_field" | "free"; strip_width?: number };
  checks: { equilibrium: number; far_field: number };
  /** A strip gripped at its ends (ADR-0195): how far the repair's middle moves through the thickness, towards the patch's side positive,
   * and, when the second solve was run beside ours, how far it is from ours on the two peaks and the deflection, each a fraction. */
  deflection?: number;
  twin?: { peak_shear: number; peak_peel: number; deflection: number; gauge?: number; solver: string; seconds: number };
  /** A gripped strip's gauge (ADR-0196): the strain it reads under this load, and the chord modulus between two of its strains, the
   * load over the laminate's thickness, with the two loads it is found at. */
  gauge?: { length: number; face: "back" | "front"; strain: number; modulus: number; modulus_unit: string; from: number; to: number; thickness: number;
    loads: number[] };
  bond: { peak_shear: SlicePeak; peak_peel: SlicePeak; mean_over: number;
    lines: { name: string; step: number | null; r: number[]; shear: number[]; peel: number[] }[];
    cut_faces: { name: string; step: number | null; normal: number; shear: number }[] };
  /** `resin`: a pocket's resin (ADR-0199), only when the repair has one. */
  forces: { r: number[]; patch: number[]; laminate: number[]; adhesive: number[]; resin?: number[] };
  boundaries: { name: string; r: number; patch: number; laminate: number; adhesive: number; hand_patch: number; resin?: number }[];
  hand: { peak_shear: number; elastic_limit_load: number | null };
  elastic_limit_load: number | null; peel_limit_load: number | null; criterion: string;
  /** absent from a slice solved before its elements were kept */
  elements?: SliceElements;
  plies: SlicePly[]; first_ply: (SlicePly & { load: number }) | null; first: { what: "adhesive" | "peel" | "ply"; load: number } | null;
};
export type RepairSolve = { run_id: string | null; headline: string; report: SliceReport };
/** One stretch of the flat bondline in a followed bond: the adhesive's shear and peel stress and its damage (0 whole, 1 parted) at
 * every pair of points along it, and how much of it is softening and has parted. */
export type BondRunLine = { name: string; step: number | null; r: number[]; shear: number[]; peel: number[]; damage: number[];
  length: number; softening_length: number; parted_length: number };
/** A state of a followed bond: the load per unit width, how far the panel's end has moved, the energy spent in the bond, and how much
 * of the bond is softening and has parted (`damaged_length` is the two together: the bond past its strength). */
export type BondRunState = { load: number; end_movement: number; spent: number; softening_length: number; parted_length: number; damaged_length: number;
  gauge_strain?: number };
/** A gripped strip's gauge as a run states it (ADR-0196): its length and face, and the laminate's thickness a load is read over as a stress. */
export type RunGauge = { length: number; face: "back" | "front"; thickness: number };
/** A repair's bond followed until it lets go (ADR-0140), as `bond_report` gives it in the file's units. `let_go` is null when the run
 * ended before the load fell, and `ended` then says how ("gone", "steps", "stalled" or "time"). */
export type BondReport = {
  units: { length: string; stress: string; force: string; energy: string; stiffness: string };
  model: { solver: string; element: string; elements: number; nodes: number; pairs: number; bond_length: number; element_size: number; fine_size: number;
    seconds: number; states: number; solves: number; steps_cut: number; width?: "far_field" | "free"; hold?: "ends"; gauge?: RunGauge; strip_width?: number };
  law: { peel_stiffness: number; shear_stiffness: number; peel_strength: number; shear_strength: number; peel_energy: number; shear_energy: number;
    onset_opening: number; onset_slip: number; final_opening: number; final_slip: number };
  checks: { far_field: number; equilibrium: number };
  onset: { part: string; step: number | null; r: number; load: number; shear: number; peel: number; lines: BondRunLine[] };
  let_go: (BondRunState & { lines: BondRunLine[] }) | null;
  largest: BondRunState;
  last: BondRunState & { most_damaged: { part: string; step: number | null; r: number; damage: number } };
  ended: string;
  /** Every settled state of the path, from no load: the load, the movement of the panel's end, the length of bond past its strength and
   * the length parted. */
  curve: { end_movement: number[]; load: number[]; damaged_length: number[]; parted_length: number[]; gauge_strain?: number[] };
};
export type RepairBond = { run_id: string | null; headline: string; report: BondReport };
/** Where an element of a ply is: the kind of part, the ply's number in it and its angle, and its distance from the repair's middle. */
export type PliesPlace = { kind: RegionKind; ply: number; angle: number; r: number };
export type PliesCrack = "fibre_tension" | "fibre_compression" | "matrix" | "weft_tension" | "weft_compression" | "shear" | "shear_yield" | "shear_softening";
/** A ply's shear yielding and softening (ADR-0203): no crack, so none goes through, and the plies do not give by it. */
export const BENDING: readonly PliesCrack[] = ["shear_yield", "shear_softening"];
/** One step of the order in which a repair fails as its load is raised (ADR-0141 amendment 2): what first happened, and where, at the
 * load held at which it was first seen; it began after `after`, the load held before (null: the first softening, found at its own
 * load). A ply's place is its element's; the bond's is the pair's stretch and its distance from the middle. */
export type PliesEvent = { what: "bond_softens" | "bond_parts" | "delamination_softens" | "delamination_parts" | PliesCrack; load: number; after: number | null;
  place: PliesPlace | { part: string; step: number | null; r: number } | null;
  /** False for a break (ADR-0141 amendment 6): the load it begins at is not known from the model, only that it has begun by `load`. */
  known?: boolean };
/** A repair carried until its plies and its bond cannot hold the load (ADR-0141), in the repair file's units: the model, what first
 * softens and at what load, the largest load held and the smallest not held (null when the run's time came before one was found),
 * how the search `ended` ("closed", "levels" or "time"), what had failed at the largest load held, and every load held on the way. */
export type PliesReport = {
  units: { system: string; length: string; force: string; stress: string };
  model: { elements: number; pairs: number; element_size: number; fine_size: number; bond_length: number; longest_element: number; solves: number; flipped_holds?: number; seconds: number;
    width?: "far_field" | "free"; hold?: "ends"; gauge?: RunGauge; strip_width?: number;
    /** Where the patch's plies may part (ADR-0200): the length along which two of them lie one on the other, all such lengths together. */
    interface_length?: number };
  /** `known` false (ADR-0141 amendment 6): a break, whose load it begins at is not known from the model (`BREAK_BEGINS_UNKNOWN`). */
  onset: { load: number; what: string; crack?: "bond" | "fibre" | "matrix" | "weft" | "shear" | "shear_yield" | "shear_softening" | "delamination"; place?: PliesPlace | null;
    known?: boolean;
    /** Where the repair was carried twice (`load.whole`), the first softening of its other run, where that comes at a lower load. */
    beside?: { load: number; what: string; plies: "whole" | "free" } };
  /** Where the repair was carried twice, the lower of the loads at which the two runs' bonds first part (ADR-0200 amendment 2): of the
   * run with the patch's `plies` whole or free, which `sets` the load held or does not. Null where neither parts by the load given. */
  patch_off?: { load: number; after: number | null; plies: "whole" | "free"; sets: boolean } | null;
  load: { held: number; not_held: number | null; spread: number | null; why: string; end_movement: number;
    /** With a gauge (ADR-0196): the strain it reads at the largest load held, and that load over the laminate's thickness. */
    gauge_strain?: number; nominal_stress?: number;
    /** With a gauge, read with the plies' own laws (ADR-0141 amendment 3): the chord modulus between two strains, as a test reads it. */
    chord?: { from: number; to: number; modulus: number; modulus_unit: string };
    /** A round repair's whole panel comes apart across its width at no more than `load`, along a line at `line` degrees to the load
     * through the hole (ADR-0141 amendment 13); it sets the load where `why` is "panel". Absent for a strip and for an older run. */
    panel?: { load: number; line: number; width: number };
    /** Where the patch's plies may part (ADR-0200 amendment 2): the same repair with them whole. The lower of the two loads is given;
     * `sets` where that is the whole patch's. Absent for a repair whose plies may not part and for an older run. */
    whole?: { held: number; not_held: number | null; ended: string; why: string; sets: boolean; seconds: number };
    /** The repair breaks over the middle of the hole and the model read the load high there (ADR-0141 amendment 15): a stored run's only, false
     * since the whole slice is carried (amendment 16), and absent for a run made before it was looked for. */
    middle_break?: boolean;
    /** Fibres break in the patch or over the hole: what a run said in its place under the wider warning (amendment 17), a stored run's only. */
    patch_break?: boolean;
    /** A break across the fibres, or a woven ply's weft, began, and from there on the whole slice was carried and not its half (amendment 16). */
    whole_slice?: boolean };
  ended: string;
  at_held: { bond: { softening: number; parted: number; length: number }; elements: number;
    plies: { crack: PliesCrack; elements: number; through: number; worst: PliesPlace }[];
    /** Where the patch's plies may part (ADR-0200): how much of that length is softening and has parted. */
    delamination?: { softening: number; parted: number; length: number } };
  levels: { load: number; end_movement: number; bond_parted: number; bond_softening: number; matrix_cracked: number; fibre_broken: number; gauge_strain?: number;
    delamination_parted?: number; delamination_softening?: number }[];
  order?: PliesEvent[];
  checks: { equilibrium: number };
  /** What keeps the loads from being settled values (ADR-0141 amendment 6): pairs of neighbouring elements along the load whose matrix
   * cracks soften side by side, and how much larger the largest element a break softened in is than the smallest, and whether that is
   * past the ratio at which a larger element can hold a crack back. */
  unsettled?: { matrix_side_by_side: number; break_path_ratio: number; break_path_coarser: boolean;
    /** A break had begun by the largest load held (ADR-0141 amendment 6): that load is what this mesh gives, and may read high. */
    break_set?: boolean; break_band_ratio?: number;
    /** The smallest share of its own strength a crack in the bond was given to run through elements too long for it (ADR-0141 amendment
     * 10); 1 where every element is short enough, absent for a run that predates it. */
    crack_strength_share?: number };
  /** The same panel without its repair, carried alike (ADR-0141 amendment 3): its loads, first softening, the load at which its fibres
   * first break (null when only at the load it does not hold), its gauge's chord modulus, and the repair's load and modulus as shares. */
  unrepaired?: { held: number; not_held: number | null; why: string; ended: string; onset: { load: number; what: string }; fibres_break: number | null;
    share: number; modulus?: number; modulus_share?: number };
  /** Why the panel without its repair was not carried, when it was not. */
  unrepaired_not_carried?: string;
  /** A run made as the last of a study (ADR-0141 amendment 7): the same repair on each mesh, coarsest first, in the report's units; the
   * spread of the load held across them; and how far it may still move with the mesh (`left`, a fraction of the load; null where the
   * meshes do not close one way), from the last three. */
  study?: { meshes: { element_size: number; elements: number; held: number; not_held: number | null; ended: string; middle_break?: boolean; whole_slice?: boolean }[]; spread: number | null;
    estimate: { left: number | null; order: number | null; monotone: boolean; oscillating: boolean; settled: boolean; unfinished?: boolean } | null };
  /** The repair carried at the low and the high it states for the values nobody measured (ADR-0141 amendment 14). */
  range?: PliesRange;
  /** The adhesives whose typical published values the repair works with, where it states no low and high for them (amendment 14). */
  typical?: string[];
};
/** One of the runs beside the stated one (`run_of` in anisotropy_fea.repair_range): one ranged value alone at its low or its high, with
 * its `path` where others have a range too, or all of them moved "together", each to the end `ends` says. A run that could not be carried
 * says why (`refused`) and nothing else. */
type RangeEnds = Record<string, "low" | "high">;
export type RangeRun = { which: "low" | "high" | "together"; path: string | null; ends?: RangeEnds } & ({ refused: string } | {
  held: number; not_held: number | null; ended: string; why: string; gives: Gives; onset: number | null;
  patch_off: { load: number; after: number | null } | null; of_mesh: boolean; middle_break: boolean; elements: number; element_size: number; seconds: number });
export type RangeEnd = { held: number; which: "stated" | "low" | "high" | "together"; path: string | null; ends?: RangeEnds; open: boolean; of_mesh: boolean };
/** What those runs give (anisotropy_fea.repair_range.range_of): the lowest and the highest load any run held, with the run each is of;
 * their spread over the stated load (`moves`); the values that move it on their own, the most first (`decides`); and the earliest load
 * of all the runs at which the bond first parts and at which anything first softens. `runs` is empty on a finer mesh, which carries the
 * values as stated alone; `low` is null unless every run at the ends found to hold less was carried. It is the lowest of the runs made
 * and no more: `middle_break` where any of the runs breaks over the middle of the hole, where each may read high (amendment 15); `missed` counts the combinations of the ends whose run was not made, or was cut below it, and which may hold less. */
export type PliesRange = {
  values: { path: string; name: string; low: number; stated: number; high: number; unit: string }[]; runs: RangeRun[];
  low: RangeEnd | null; high: RangeEnd | null; moves: number | null; missed: number; decides: string[]; middle_break?: boolean; patch_break?: boolean;
  patch_off: { load: number; after: number | null } | null; onset: number | null };
/** A ply run as the analysis service has it (ADR-0141 amendment 1): a job, queued or running with its stage, then done with its
 * report, refused with the reason, or stopped with what to do. `finer` is how many steps finer than its own mesh it was made on. */
export type RepairPliesJob = {
  job_id: string; state: "queued" | "running" | "done" | "stopped" | "refused"; repair: string | null; finer: number; started_at: string;
  finished_at: string | null; stage: string | null; stages_done: string[]; stages: string[]; message: string | null; run_id: string | null;
  headline: string | null; report: PliesReport | null;
  /** The same repair's runs on its own mesh and one step finer that a run two steps finer joins as the last of a study (ADR-0141 amendment 7). */
  settles?: string[] | null;
};
export type RepairShape = { run_id: string | null; step: string;
  parts: { title: string; units: { length: string; volume: string }; parts: { name: string; kind: RegionKind; angle: number | null; volume: number }[]; volumes: Record<RegionKind, number> } };

// ----------------------------------------------------------------------------------------------- words

export const PART_WORDS: Record<RegionKind, string> = { parent: "Laminate", patch: "Patch", cover: "Cover plies", adhesive: "Adhesive", resin: "Resin in the pocket" };
/** What reaches its limit first as the load grows, in the solver tool's own words (anisotropy_fea.repair_model.FIRST_WORDS). */
export const FIRST_WORDS: Record<"adhesive" | "peel" | "ply", string> = {
  adhesive: "the adhesive reaches its elastic limit in shear", peel: "the bondline's peel stress reaches the peel strength", ply: "a ply reaches a strength",
};
export const CRITERION_WORDS: Record<string, string> = { max_stress: "maximum stress", tsai_hill: "Tsai-Hill" };
/** The sentence that stands beside every limit load of the adhesive (ADR-0130): it is not a strength. */
export const NOT_THE_STRENGTH = `Not the repair's strength: the adhesive yields before it fails. ${NO_FACTOR}`;
/** The short form, at the end of a run's one line (`card`); `cardAlone` is that line where the sentence is said once for several. */
export const NOT_STRENGTH_SHORT = `Not the repair's strength. ${NO_FACTOR}`;
export const cardAlone = (card: string): string => (card.endsWith(` ${NOT_STRENGTH_SHORT}`) ? card.slice(0, -NOT_STRENGTH_SHORT.length - 1) : card);

/** A name of the engine's inside a sentence: "Ledge of step 2" as "the ledge of step 2", "The whole patch" as "the whole patch",
 * "Adhesive on the floor" as "the adhesive on the floor", "Between patch plies 2 and 3" as "between patch plies 2 and 3"; a ply's name ("Laminate ply 6 (−45°)") keeps no article. */
export function inSentence(name: string): string {
  const text = name.replace(/\((-)/, "(−");
  if (/^(The|Between) /.test(text)) return lowerFirst(text);
  return /^(Laminate|Patch|Cover) ply /.test(text) ? lowerFirst(text) : `the ${lowerFirst(text)}`;
}

/** A line of words closed as a sentence: the solver tool's headline ends without a full stop. */
export const sentence = (text: string): string => (/[.!?]$/.test(text.trim()) ? text.trim() : `${text.trim()}.`);

/** Where the hand calculation's largest shear stress is: an end of a step of the lap, the outer one toward the repair's edge. */
export function peakPlace(report: RepairReport): string {
  const answer = report.lap.answer;
  if (!answer) return "";
  const step = report.lap.steps[answer.peak_shear.step - 1];
  return `at the ${answer.peak_shear.end === "start" ? "outer" : "inner"} end of ${step ? inSentence(step.name) : "the lap"}`;
}

/** The hand calculation's answer in the page's short form: a heading, one sentence and a line of facts. No strength, no verdict
 * (ADR-0135): the largest shear stress in the adhesive under the stated load, and the load at its elastic limit. */
export function answerWords(report: RepairReport): { headline: string; detail: string; facts: string[] } {
  const u = report.units, sizes = report.sizes, lap = report.lap;
  const length = unitText(u.length);
  const what = report.kind === "external"
    ? `${report.patch_layup.length}-ply ${report.patch_shape === "strip" ? "strip" : "round"} patch on top, ${shown(sizes.patch_diameter)} ${length} ${report.patch_shape === "strip" ? "long" : "across"}`
    : `${sizes.plies_removed} ${sizes.plies_removed === 1 ? "ply" : "plies"} cut in ${sizes.cut_radii.length} ${sizes.cut_radii.length === 1 ? "step" : "steps"}${sizes.through ? ", through every ply" : ""}, `
      + (report.patch_shape === "strip" ? `a strip ${shown(sizes.repair_diameter)} ${length} long cut straight across the panel` : `${shown(sizes.repair_diameter)} ${length} across`);
  const facts = [what, `laminate ${shown(sizes.thickness)} ${length} thick`];
  const answer = lap.answer;
  const stress = unitText(u.stress), force = unitText(u.force);
  if (!answer || lap.load === undefined) {
    if (lap.elastic_limit_load !== undefined) {
      return { headline: `The adhesive reaches its elastic limit at ${shown(lap.elastic_limit_load)} ${force}`,
        detail: `By hand, with no load stated. ${NOT_THE_STRENGTH} State a load per unit width, under Panel and load, for the stress it makes.`, facts };
    }
    return { headline: "No load stated yet", detail: "The repair is described and drawn. State a load per unit width, under Panel and load, to work the bondline.", facts };
  }
  const limit = answer.elastic_limit_load === undefined
    ? "The adhesive states no shear strength, so no elastic limit load is given."
    : `The adhesive reaches its elastic limit in shear at ${shown(answer.elastic_limit_load)} ${force}. ${NOT_THE_STRENGTH}`;
  const left = (report.not_checked ?? []).map((line) => ` ${line}`).join(""); // a pushed panel's buckling (ADR-0141 amendment 11)
  return {
    headline: `Largest bondline shear ${shown(Math.abs(answer.peak_shear.value))} ${stress} under ${shown(lap.load)} ${force}`,
    detail: `By hand, ${peakPlace(report)}. ${limit}${left}`,
    facts,
  };
}

/** The repair's verdict on the project card (results plan, slice 2): whether it is elastic at the load it is given, and the first limit
 * the most complete model run so far reaches, named for that model. Pass only the runs made for the repair as it is now: a stale one
 * is left out. In order: the repair carried with its plies damaging (its first softening, bond or ply), the bond followed (its onset,
 * or a ply of the solved slice at a strength before it), the solved slice (its first limit, linear), and the hand calculation (the
 * adhesive's elastic limit). Every load is the engine's or the solver's; this picks the first and words it. Where the repair states a
 * low and a high for a value (ADR-0141 amendment 14), the first softening is the earliest of every run made with them, and until those
 * runs say it the repair is elastic with its values as stated and no more: `repair`, its description, says whether it states any. */
export function repairVerdict(report: RepairReport, runs: { slice?: SliceReport | null; bond?: BondReport | null; plies?: PliesReport | null; repair?: RepairDescription | null } = {}): CardVerdict {
  const load = report.lap.load, answer = report.lap.answer;
  const force = unitText(report.units.force);
  if (load === undefined || !answer) {
    return report.lap.elastic_limit_load === undefined ? { lead: "No load stated yet.", text: "State a load per unit width to work the bondline.", value: null, after: "", tone: "none" }
      : { lead: "No load stated yet.", text: "By hand, the adhesive reaches its elastic limit at ", value: `${shown(report.lap.elastic_limit_load)} ${force}`, after: ".", tone: "none" };
  }
  const { slice = null, bond = null, plies = null } = runs;
  const plyFirst = (name: string) => `${upperFirst(inSentence(name))} reaches its strength first, at `;
  const ahead = (line: string) => (line ? ` ${line}` : "");
  let first: { load: number; text: string; after: string; whole: boolean } | null = null;
  if (plies) {
    const o = plies.onset;
    const what = o.crack === "delamination" ? "The patch's plies start to part from each other first, at "
      : o.crack && o.crack !== "bond" && o.place ? `${upperFirst(ONSET_WORDS[o.crack])} in ${inSentence(plyName(o.place))} starts first, at `
        : "The bond starts to soften first, at ";
    // a break's load it begins at is not known from the model (ADR-0141 amendment 6): the card names what starts first, with no load
    const early = earliestOnset(plies), sooner = early !== null && (o.known === false || early < o.load);
    if (o.known === false && (early === null || Math.abs(load) < early)) return { lead: `${shown(load)} ${force} stated.`, text: `${what.replace(/, at $/, "")}; ${BREAK_BEGINS_UNKNOWN}.`, value: null, after: "", tone: "none" };
    first = !sooner || early === null ? { load: o.load, text: what, after: ".", whole: true }
      : { load: early, text: plies.range?.onset === early ? "Over the low and the high stated, the earliest it starts to soften is at "
        : `With the patch's plies ${o.beside ? PLIES_RUN_WORDS[o.beside.plies] : "whole"} it starts to soften first, at `, after: ".", whole: true };
  } else if (bond) {
    const ply = slice?.first_ply ?? null, open = slice ? ahead(pliesNotChecked(slice)) : "";
    first = ply && slice?.units.force === bond.units.force && ply.load < bond.onset.load
      ? { load: ply.load, text: plyFirst(ply.name), after: ` on the solved slice.${open}`, whole: true }
      : { load: bond.onset.load, text: "The bond starts to soften first, at ", after: `.${open}`, whole: true };
  } else if (slice?.first) {
    const f = slice.first;
    const text = f.what === "ply" && slice.first_ply ? plyFirst(slice.first_ply.name)
      : f.what === "peel" ? "The adhesive reaches its peel strength first, at " : "The adhesive reaches its elastic limit in shear first, at ";
    // the hand calculation's own limit beside the slice's when the two differ, so the card never names one answer as if it were the only one
    const hand = slice.hand.elastic_limit_load;
    const byHand = f.what === "adhesive" && hand !== null && slice.units.force === report.units.force && apart(hand, f.load) ? `; by hand, ${shown(hand)} ${force}` : "";
    first = { load: f.load, text, after: ` on the linear slice${byHand}.${ahead(pliesNotChecked(slice))}`, whole: true };
  } else if (answer.elastic_limit_load !== undefined) {
    first = { load: answer.elastic_limit_load, text: "By hand, the adhesive reaches its elastic limit at ", after: ".", whole: false };
  }
  if (!first) return { lead: `${shown(load)} ${force} stated.`, text: "The adhesive states no strength, so no limit is given.", value: null, after: "", tone: "none" };
  // a load the same as the limit to the digits the card prints is at the limit: neither under it nor past it
  // a push is a load below zero and a limit a size: the sizes are compared
  const size = Math.abs(load);
  const at = shown(size) === shown(first.load);
  const elastic = size < first.load && !at;
  // elastic with the values as stated is all that is known where the low and the high were not worked to a first softening
  const unsure = elastic && (plies ? rangeUnsure(plies) : softensOnRange(runs.repair ?? null));
  const left = (unsure ? " With the low and the high stated it may be sooner." : "") + (report.not_checked ?? []).map((line) => ` ${line}`).join("");
  const lead = unsure ? `${first.whole ? "Elastic" : "The adhesive is elastic"} at ${shown(load)} ${force} with its values as stated.` : first.whole ? (at ? `At its first limit at ${shown(load)} ${force}.` : elastic ? `Elastic at ${shown(load)} ${force}.` : `Past its first limit at ${shown(load)} ${force}.`)
    : (at ? `The adhesive is at its elastic limit at ${shown(load)} ${force}.` : elastic ? `The adhesive is elastic at ${shown(load)} ${force}.`
      : `The adhesive is past its elastic limit at ${shown(load)} ${force}.`);
  return { lead, text: first.text, value: `${shown(first.load)} ${force}`, after: `${first.after}${left}`, tone: !elastic ? "past" : left ? "none" : "holds" };
}

/** Whether a repair states a low and a high for a value the first softening rests on: a strength, or the adhesive's modulus or thickness.
 * A fracture energy is spent only after it. */
function softensOnRange(repair: RepairDescription | null): boolean {
  return repair !== null && Object.keys(tableOf(repair, "range")).some((path) => !path.endsWith("_energy"));
}

/** Whether two answers for one quantity differ by more than 1 % of the first: the page then says so. */
function apart(a: number, b: number): boolean {
  return Math.abs(a - b) > 0.01 * Math.abs(a);
}

/** Why the hand calculation and the solved slice of one repair give answers of their own (ADR-0135 amendment 1). */
export const WHY_TWO_ANSWERS = "They are two models of one repair: the hand calculation treats the patch and the laminate as bars joined by an adhesive "
  + "in shear, while the slice solves the cut through the repair as a solid, with the plies' shear through their thickness, the peel stress "
  + "and the free ends of each bondline, so its peaks and its limit are its own.";

/** When the solved slice and the hand calculation of the same repair differ by more than 1 % in the adhesive's largest shear or its elastic
 * limit in shear, what the page says (ADR-0135 amendment 1): both values, by how much the limit differs, and why the two differ; null when
 * they agree. It words the slice's report (which carries the hand calculation's values) and computes only the difference. */
export function twoAnswersDiffer(slice: SliceReport): string | null {
  const stress = unitText(slice.units.stress), force = unitText(slice.units.force);
  const handShear = Math.abs(slice.hand.peak_shear), sliceShear = Math.abs(slice.bond.peak_shear.value);
  const handLimit = slice.hand.elastic_limit_load, sliceLimit = slice.elastic_limit_load;
  const limits = handLimit !== null && sliceLimit !== null && apart(handLimit, sliceLimit);
  if (!apart(handShear, sliceShear) && !limits) return null;
  const parts = [`the adhesive's largest shear is ${shown(handShear)} ${stress} by hand and ${shown(sliceShear)} ${stress} on the slice`];
  if (limits) {
    const by = Math.round((100 * (sliceLimit - handLimit)) / handLimit);
    parts.push(`its elastic limit in shear ${shown(handLimit)} ${force} by hand and ${shown(sliceLimit)} ${force} on the slice, ${Math.abs(by)} % ${by > 0 ? "higher" : "lower"}`);
  }
  return `The two answers differ here: ${parts.join("; ")}. ${WHY_TWO_ANSWERS}`;
}

/** The sentence that stands beside the load at which a followed bond lets go (ADR-0140): it is not a strength either. */
export const LET_GO_IS_NOT_THE_STRENGTH = `Not the repair's strength: the plies are not checked for damage, and the load follows the fracture energies stated. ${NO_FACTOR}`;

/** What following the bond until it lets go still needs, as one sentence, or empty when it can be followed. */
export function bondNeedsWords(needs: readonly SolveNeed[]): string {
  if (!needs.length) return "";
  return `To follow the bond until it lets go, the repair still needs ${needs.map((n) => n.words).join("; ")}.`;
}

/** The sentence that stands beside the load a repair carries with its plies damaging (ADR-0141): still not a strength. */
export const CARRIES_IS_NOT_THE_STRENGTH = `Not the repair's strength: plies parting from each other are not followed, and the load follows the fracture energies stated. ${NO_FACTOR}`;

/** What carrying the repair until it cannot hold the load still needs, as one sentence, or empty when it can be carried. The plies'
 * strengths and energies are named as the page's fields name them, not by the repair file's keys. */
export function pliesNeedsWords(needs: readonly SolveNeed[]): string {
  if (!needs.length) return "";
  // each ply material by its own table: the cover plies may have one of their own (ADR-0131 amendment 3), named as the engine names it
  const whose = (path: string) => (path.startsWith("patch.") ? "the patch ply's" : path.startsWith("cover.") ? "the cover ply's" : "the laminate ply's");
  const words = needs.map((n) => (/\.fibre_tension_energy$/.test(n.path) ? `${whose(n.path)} four fracture energies`
    : /\.F1t$/.test(n.path) ? `${whose(n.path)} five strengths` : n.words));
  return `To carry the repair until it cannot hold the load, it still needs ${words.join("; ")}.`;
}

/** What a ply run is doing, for the button and the status while it is under way. */
export const PLIES_STAGE_WORDS: Record<string, string> = {
  build: "building the model", soften: "carrying it to its first softening", raise: "raising the load", close: "closing in on the largest load it holds",
  ends: "carrying it at the low and the high stated",
};
export function pliesProgress(job: RepairPliesJob): string {
  if (job.state === "queued") return "Waiting to start…";
  if (job.state !== "running") return "";
  const words = job.stage ? PLIES_STAGE_WORDS[job.stage] : null;
  return words ? `Carrying the repair: ${words}…` : "Carrying the repair…";
}

/** A ply run that ended without an answer, when the service gave no reason. */
export const PLIES_NO_ANSWER = "The run ended without an answer. Start it again.";

/** A ply run in one line, wherever the page reads it: under way with its stage, ended without an answer with the reason (`alert`),
 * made for the repair as it was (`stale`), or done with its load and the sentence that it is not the repair's strength. */
export function pliesLine(job: RepairPliesJob, stale: boolean): { alert: boolean; text: string } {
  if (job.state === "queued" || job.state === "running") return { alert: false, text: pliesProgress(job) };
  if (job.state !== "done" || !job.report) return { alert: true, text: job.message ?? PLIES_NO_ANSWER };
  if (stale) return { alert: false, text: "The repair was carried as it was; it has changed since." };
  const words = pliesWords(job.report);
  return { alert: false, text: `${words.headline}. ${words.short}` };
}

/** The third run of a repair, two steps finer, that settles its load on three meshes (ADR-0141 amendment 7), in one line: under way,
 * ended without an answer, or the loads on the three meshes and how far the load may still move. */
export function pliesSettleLine(settle: RepairPliesJob): { alert: boolean; text: string } {
  if (settle.state === "queued") return { alert: false, text: "Settling on three meshes: waiting to start…" };
  if (settle.state === "running") return { alert: false, text: `Settling on three meshes: ${PLIES_STAGE_WORDS[settle.stage ?? ""] ?? "carrying the repair"} on the finest…` };
  if (settle.state !== "done" || !settle.report) return { alert: true, text: `The run that settles the load ended without an answer. ${settle.message ?? "Start it again."}` };
  return { alert: false, text: settleWords(settle.report) || "The finest run did not join the two coarser runs, so the load is not settled. Settle it again." };
}

/** Said beside the settle button (ADR-0141 amendment 7): what settling does and what it takes. */
export const SETTLE_OFFER = "One mesh does not settle this load: it is what this mesh gives. Settling carries the same repair on a mesh two steps finer, "
  + "about as long again as the run on the finer mesh, and from the three meshes says about how much the load may still move with the mesh.";

/** A study on three meshes in words (ADR-0141 amendment 7, the fea report's `estimate_words`): the load held on each mesh, finest last,
 * and how much of it may still move with the mesh, or that the meshes do not close one way. A mesh whose run was stopped before it found
 * the mesh's load is said to have, and the study then settles nothing (amendment 16), whatever estimate an older report holds. Empty for a
 * run that is not the last of a study. The load is still what the meshes give, never the repair's strength. */
export function settleWords(report: PliesReport): string {
  const study = report.study;
  if (!study || study.meshes.length < 3 || !study.estimate) return "";
  const force = unitText(report.units.force), meshes = study.meshes;
  const list = (values: string[]) => `${values.slice(0, -1).join(", ")} and ${values[values.length - 1]}`;
  const left = study.estimate.left;
  const high = after(meshes.some((mesh) => mesh.middle_break) ? MIDDLE_BREAK : middleBreakWords(report));
  const done = meshes.filter(runFinished), short = meshes.filter((mesh) => !runFinished(mesh));
  if (short.length) {
    const sizes = (some: typeof meshes) => listed(some.map((mesh) => mesh.elements.toLocaleString("en-US"))), loads = (some: typeof meshes) => listed(some.map((mesh) => shown(mesh.held)));
    return `${done.length ? `With ${sizes(done)} elements the load held is ${loads(done)} ${force}. ` : ""}`
      + `With ${sizes(short)} the ${short.length > 1 ? "runs" : "run"} did not finish: ${loads(short)} ${force} is the most ${short.length > 1 ? "they were" : "it was"} found to hold by then, not that mesh's load. `
      + `So the load is not settled, and how far it may still move is not known.${high}`;
  }
  return `On three meshes (${list(meshes.map((mesh) => mesh.elements.toLocaleString("en-US")))} elements) the load held is `
    + `${list(meshes.map((mesh) => shown(mesh.held)))} ${force}`
    + (left === null ? ": the meshes do not close one way, so how far the load may still move is not known from them."
      : `: about ${shown(100 * left, 2)} % of the load on the finest may still move with the mesh.`)
    + high;
}
/** Whether a run brought the load it holds and the one it does not near each other, and so found its mesh's load. */
const runFinished = (run: { ended: string }): boolean => run.ended === "closed";

/** The second run of a repair, on a finer mesh, in one line: under way, ended without an answer, or how far the load moved. */
export function pliesFinerLine(job: RepairPliesJob, finer: RepairPliesJob): { alert: boolean; text: string } {
  if (finer.state === "queued") return { alert: false, text: "On the finer mesh: waiting to start…" };
  if (finer.state === "running") return { alert: false, text: `On the finer mesh: ${PLIES_STAGE_WORDS[finer.stage ?? ""] ?? "carrying the repair"}…` };
  if (finer.state !== "done" || !finer.report || !job.report) return { alert: true, text: `The run on the finer mesh ended without an answer. ${finer.message ?? "Start it again."}` };
  return { alert: false, text: `${pliesWords(job.report, finer.report).mesh}${after(middleBreakWords(job.report))}` };
}

export const CRACK_WORDS: Record<PliesCrack, string> = {
  fibre_tension: "broken across the fibres", fibre_compression: "crushed along the fibres", matrix: "cracked along the fibres",
  weft_tension: "broken across the weft", weft_compression: "crushed along the weft", shear: "cracked in shear",
  shear_yield: "yielded in shear", shear_softening: "softened in shear",
};
/** What a ply's first softening is, by the crack the run names (a woven ply's weft and its crack in shear, ADR-0197; a ply's shear
 * yielding and softening, ADR-0203). */
const ONSET_WORDS: Record<"fibre" | "matrix" | "weft" | "shear" | "shear_yield" | "shear_softening", string> = {
  fibre: "a break across the fibres", matrix: "a crack along the fibres", weft: "a break across the weft", shear: "a crack in shear",
  shear_yield: "the shear yielding", shear_softening: "the shear softening",
};
/** A ply by its part, its number and its angle, as the slice names its plies: "Laminate ply 4 (90°)". */
export function plyName(place: PliesPlace): string {
  const part = place.kind === "parent" ? "Laminate" : place.kind === "patch" ? "Patch" : "Cover";
  return `${part} ply ${place.ply} (${place.angle < 0 ? "−" : ""}${shown(Math.abs(place.angle))}°)`;
}

/** A break (the fibres', or a woven ply's weft's) begins where its most strained point reaches the strength (ADR-0141 amendment 6); at a
 * corner or the end of a cut that strain grows as the mesh is refined, so the load it begins at is not known from the model. */
export const BREAK_BEGINS_UNKNOWN = "the load it begins at is not known from this model: a break begins where its most strained point reaches the strength, "
  + "and at a corner or the end of a cut that strain grows as the mesh is refined";

const EVENT_WORDS: Record<PliesEvent["what"], string> = {
  bond_softens: "the bond first softens", bond_parts: "the bond first parts", matrix: "is the first to crack along its fibres",
  delamination_softens: "the patch's plies first soften between two of them", delamination_parts: "the patch's plies first part from each other",
  fibre_tension: "is the first to break across its fibres", fibre_compression: "is the first to be crushed along its fibres",
  weft_tension: "is the first to break across its weft", weft_compression: "is the first to be crushed along its weft", shear: "is the first to crack in shear",
  shear_yield: "is the first to yield in shear", shear_softening: "is the first to soften in shear",
};
/** Why a load is not held where the whole panel, not the slice, sets it (ADR-0141 amendment 13, the fea report's `slip_words`). */
export function panelSlipWords(report: PliesReport): string {
  const panel = report.load.panel;
  if (!panel || report.load.why !== "panel") return "";
  return `the whole panel, ${shown(panel.width)} ${unitText(report.units.length)} wide with its hole, holds no more: its plies would part along a line at `
    + `${Math.round(panel.line)}° to the load, through the hole from side to side. That limit is worked by hand from the plies' strengths, and the panel may hold less`;
}
const NOT_HELD_WORDS: Record<string, string> = { parted: "the slice comes apart under it" };
/** A load whose hold ran out of turns with its damage still growing (ADR-0200): nothing is known of it, so the load held is a least. */
const CUT_OFF_WORDS = "its damage was still growing when the hold's turns ran out, so whether the slice holds it this run does not say";

/** The order in which a repair fails as its load is raised (ADR-0141 amendment 2), one line for each first: the first softening at its
 * own load, each other between the two loads held it was found between, and where; then the load it does not hold, and why. Empty
 * for a run that predates the order. */
export function orderWords(report: PliesReport): string[] {
  const force = unitText(report.units.force), length = unitText(report.units.length);
  if (!report.order) return [];
  const lines = report.order.map((event) => {
    const place = event.place, from = place ? `, ${shown(place.r)} ${length} from the middle` : "";
    const what = !place || !("kind" in place) ? `${EVENT_WORDS[event.what]}${from}${place ? ` (${inSentence(place.part)})` : ""}`
      : `${inSentence(plyName(place))} ${EVENT_WORDS[event.what]}${from}`;
    if (event.known === false) return `${upperFirst(what)}; ${BREAK_BEGINS_UNKNOWN}.`;
    return event.after === null ? `At ${shown(event.load)} ${force}, ${what}.` : `Between ${shown(event.after)} and ${shown(event.load)} ${force}, ${what}.`;
  });
  const off = patchOffWords(report);
  if (off) lines.push(off);
  const notHeld = report.load.not_held;
  const why = NOT_HELD_WORDS[report.load.why] ?? panelSlipWords(report);
  if (notHeld !== null && report.load.why === "solves") lines.push(`At ${shown(notHeld)} ${force}, ${CUT_OFF_WORDS}.`);
  else if (notHeld !== null) lines.push(`It does not hold ${shown(notHeld)} ${force}${why ? `: ${why}` : ""}.`);
  return lines;
}

/** The spread of the loads, over the stated one, past which the ranged values decide it (`repair_range.MOVES`). */
const RANGE_MOVES = 0.05;

/** Whether the values a repair states a low and a high for decide its load (ADR-0141 amendment 14): its low and high loads are then said
 * wherever its load is. */
export function rangeDecides(report: PliesReport): boolean {
  return !!report.range?.low && (report.range.moves ?? 0) > RANGE_MOVES;
}

/** The load to go by and the numbers beside it, for a message's data: the low one where the ranged values decide it, and the earliest
 * softening of any run, null where a break of the stated run begins first at a load not known. */
export function carriedData(report: PliesReport): Record<string, number | null> {
  const load = report.load, range = report.range, low = rangeDecides(report) ? (range?.low ?? null) : null, onset = earliestOnset(report);
  if (!low || !range) return { held: load.held, not_held: load.not_held, onset };
  const run = low.which === "stated" ? load : range.runs.find((one) => one.which === low.which && one.path === low.path && "held" in one && one.held === low.held);
  return { held: low.held, not_held: run && "not_held" in run ? run.not_held : null, high: range.high?.held ?? null, onset };
}

/** The first softening at the lowest load of every run made: the stated one, its other run where the patch's plies may part (ADR-0200),
 * and those of the values stated with a low and a high. Null where the stated run's own begins at a load not known and no other's is lower. */
function earliestOnset(report: PliesReport): number | null {
  const o = report.onset;
  const known = [o.known === false ? null : o.load, o.beside?.load, report.range?.onset].filter((load): load is number => typeof load === "number");
  const first = known.length ? Math.min(...known) : null;
  return o.known === false && first !== null && first >= o.load ? null : first;
}

/** Whether some run of the values' low and high does not say at what load it first softens: it was not made, was refused, or began with a
 * break whose load is not known. Nothing is then said of the repair but with its values as stated. */
function rangeUnsure(report: PliesReport): boolean {
  const range = report.range;
  return !!range && (!range.runs.length || range.runs.some((run) => "refused" in run || run.onset === null));
}

const listed = (names: readonly string[]): string => (names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`);
/** A run that ended before the load it holds and the one it does not were brought near: what it held is the least it carries (`is_open`). */
const runOpen = (run: { not_held: number | null; why: string; ended: string }): boolean => run.not_held === null || run.why === "solves" || run.ended !== "closed";
/** The value the load rests on, or the values together where no one of them was seen to decide it alone. */
function restsOn(range: PliesRange): string {
  const one = range.values.length === 1 ? range.values[0] : range.values.find((value) => value.path === range.decides[0]);
  return one ? one.name : `${listed(range.values.map((value) => value.name))} together`;
}
const measured = (range: PliesRange): string => (range.values.length === 1 || range.decides.length ? "it is measured" : "they are measured");
const spanText = (range: PliesRange): string => `${range.low?.open ? "at least " : ""}${shown(range.low?.held)} to ${range.high?.open ? "at least " : ""}${shown(range.high?.held)}`;

/** The ends a run took: "the adhesive's thickness at its high, 0.8 mm, and the laminate's ... at its low, 200 MPa". */
const rangeEndsBare = (range: PliesRange, ends: RangeEnds): string => {
  const said = range.values.flatMap((value) => (ends[value.path] ? [`${value.name} at its ${ends[value.path]}, ${shown(value[ends[value.path]])} ${unitText(value.unit)}`] : []));
  return `${[...(said.length > 1 ? [said.slice(0, -1).join(", ")] : []), ...said.slice(-1)].join(", and ")}`;
};
const rangeEnds = (range: PliesRange, ends: RangeEnds): string => `${rangeEndsBare(range, ends)},`;
/** The values the low load was carried with, since it is the lowest of the runs made and of nothing else. */
function lowOf(range: PliesRange): string {
  const low = range.low;
  if (!low || low.which === "stated") return `with the ${range.values.length === 1 ? "value" : "values"} as stated`;
  const ends = low.ends ?? (range.values.length === 1 ? { [range.values[0].path]: low.which as "low" | "high" } : {});
  return `with ${rangeEndsBare(range, ends)}${low.path !== null ? ", the rest as stated" : ""}`;
}
/** Said beside the load to go by where some combination of the ends is not known to hold it (`missed`); empty otherwise. */
function missedWords(range: PliesRange): string {
  const of = 2 ** range.values.length;
  return range.missed ? ` ${range.missed} of the ${of} combinations of the lows and the highs ${range.missed === 1 ? "was" : "were"} not carried that far, and may hold less.` : "";
}

/** What the values stated with a low and a high do to the load (ADR-0141 amendment 14, the fea report's `range_words`), in the page's
 * numbers: what each end carries, the value the load rests on and the low load as the one to go by; that they do not decide it; or that
 * the runs were not made. For an adhesive's typical values with no range, that they were not measured (`typical_words`). Empty otherwise. */
export function rangeWords(report: PliesReport): string {
  const range = report.range, force = unitText(report.units.force);
  if (!range) return report.typical?.length ? `The adhesive's values are the typical ones published for ${listed(report.typical)}, not measured on this repair: state a low and a high beside them to see how far the load moves.` : "";
  const names = listed(range.values.map((value) => value.name)), one = range.values.length === 1;
  if (!range.runs.length) return `The repair states a low and a high for ${names}; this run did not carry them, so its load is of the ${one ? "value" : "values"} as stated alone.`;
  const carries = (run: RangeRun | undefined): string => (!run || "refused" in run ? `it was not carried${run && "refused" in run ? ` (${run.refused})` : ""}`
    : `it carries ${runOpen(run) ? "at least " : ""}${shown(run.held)} ${force}`);
  const low = range.low, high = range.high;
  let line: string;
  if (one) {
    const value = range.values[0], said = (which: "low" | "high") => `at its ${which} value, ${shown(value[which])} ${unitText(value.unit)}, ${carries(range.runs.find((run) => run.which === which))}`;
    line = `With ${names} ${said("low")}, and ${said("high")}.`;
  } else {
    const together = range.runs.filter((run) => run.which === "together");
    const held = together.flatMap((run) => ("refused" in run ? [] : [run])).sort((a, b) => a.held - b.held), missed = low ? undefined : together.find((run) => "refused" in run);
    const told: RangeRun[] = [...(missed ? [missed] : []), ...held.slice(0, 1), ...held.slice(1).slice(-1)];
    line = `${names[0].toUpperCase()}${names.slice(1)} were each moved to their low and their high alone, then all together: ${held.length} of the ${2 ** range.values.length} combinations of those ends ${held.length === 1 ? "was" : "were"} carried.`
      + told.map((run) => ` With ${rangeEnds(range, run.ends ?? {})} ${carries(run)}.`).join("")
      + (together.length ? "" : " Too many of them did not show which of their ends holds less, so they were not carried together.");
  }
  const breaks = rangeBreaks(report), middle = breaks ? ` ${breaks === "middle" ? RANGE_MIDDLE_BREAK : OLD_RANGE_BREAK}` : "";
  if (!low) return `${line} Not every run the low load needs was made: no low load is given, and the repair may carry less.${middle}`;
  const cut = range.runs.some((run) => !("refused" in run) && runOpen(run) && run.held < low.held)
    ? " A run whose time came below that load does not say whether its values would lower it." : "";
  const only = middle + (one ? " Only the low and the high were carried: a value between them was not, and may hold less."
    : " Only the lows and the highs were carried: values between them were not, and may hold less.") + missedWords(range);
  if (!rangeDecides(report)) {
    return `${line}${cut} The highest load of these runs is ${shown(100 * (range.moves ?? 0), 2)} % of the load above the lowest${high?.open || range.missed || breaks ? "" : `, so in them ${one ? "that value does" : "those values do"} not decide it`}.${only}`;
  }
  const of = low.which === "stated" ? " The lowest is with the values as stated."
    : low.path !== null && low.ends ? ` The lowest is with ${rangeEnds(range, low.ends)} the rest as stated.` : "";
  return `${line}${cut}${of} The load rests on ${restsOn(range)}: until ${measured(range)}, go by the low load, ${low.open ? "at least " : ""}${shown(low.held)} ${force}, the lowest of the runs made.${only}`;
}

/** What gives, by a run's own counts at the largest load it held (`gives_of` in anisotropy_fea.repair_range). With none of the bond
 * parted the plies give only where fibres are broken through, where the patch's plies have parted, or where the bond is nowhere past
 * its strength: plies that are only cracked beside a bond past its strength do not say which lets go (`unsettled`). The plies' shear
 * yielding or softening is not a failure. */
type Gives = "panel" | "both" | "bond" | "plies" | "unsettled" | null;
export function givesOf(report: PliesReport): Gives {
  const { bond, delamination, plies } = report.at_held, split = (delamination?.parted ?? 0) > 0;
  const begun = plies.filter((row) => !BENDING.includes(row.crack));
  if (report.load.why === "panel") return "panel";
  if (bond.parted > 1e-9 * bond.length) return begun.length || split ? "both" : "bond";
  if (!begun.length && !split) return null;
  const through = begun.some((row) => row.through > 0 && row.crack !== "matrix" && row.crack !== "shear");
  return split || through || bond.softening <= 1e-9 * bond.length ? "plies" : "unsettled";
}
const GIVES_WORDS = { panel: "the whole panel gives instead", both: "the bond and the plies both begin to fail instead", bond: "the bond gives instead", plies: "the plies give instead",
  unsettled: "the run does not settle whether the bond or the plies give" } as const;
/** Where a run at the low or the high values fails another way than the stated one does: said, since what gives then rests on them too.
 * A run that settles it is named before one that does not. */
export function givesOtherwise(report: PliesReport): string {
  const mine = givesOf(report), range = report.range;
  const others = (range?.runs ?? []).flatMap((run) => ("refused" in run || run.gives === null || run.gives === mine ? [] : [run]));
  const other = others.find((run) => run.gives !== "unsettled") ?? others[0];
  if (!range || !other || !other.gives) return "";
  const name = other.path === null ? null : range.values.find((value) => value.path === other.path)?.name;
  const at = name ? `${name} alone at its ${other.which}` : other.which === "together" ? rangeEnds(range, other.ends ?? {}).replace(/,$/, "")
    : `${range.values[0].name} at its ${other.which}`;
  return `With ${at}, ${GIVES_WORDS[other.gives]}.`;
}

/** When the bond first parts before the largest load held, the patch starts to come off there, an engineer's design load for a
 * repair: that load, and how much of the bond has parted at the largest load held; where all of it has, the load held is what the
 * panel carries at its cut with the patch off, not the repair's. The fea report's `patch_off_words`, in the page's numbers. Where a run at
 * the low or the high values parts earlier (ADR-0141 amendment 14), that load is said first. */
export function patchOffWords(report: PliesReport): string {
  const force = unitText(report.units.force), length = unitText(report.units.length);
  const twice = report.patch_off, parts = twice === undefined ? report.order?.find((event) => event.what === "bond_parts") : twice;
  const last = report.levels.at(-1), range = report.range, early = range?.patch_off ?? null;
  const at = (off: { load: number; after: number | null }) => (off.after === null ? `at ${shown(off.load)} ${force}` : `between ${shown(off.after)} and ${shown(off.load)} ${force}`);
  const mine = parts && last && report.model.bond_length !== undefined;
  const earlier = early && (!mine || early.load < parts.load) ? `The earliest the patch starts to come off, over the low and the high stated, is ${at(early)}.` : "";
  if (!mine) return earlier && `${earlier} With its values as stated, the bond does not part by the largest load held.`;
  const starts = `${earlier ? `${earlier} With its values as stated, it` : range ? "With its values as stated, the patch" : "The patch"} starts to come off ${at(parts)}`;
  const first = `where the bond first parts${twice ? ` with the patch's plies ${PLIES_RUN_WORDS[twice.plies]}` : ""}`;
  const held = `the largest load held${twice && !twice.sets ? " in the run that sets it" : ""}`;
  if (last.bond_parted >= report.model.bond_length * (1 - 1e-9))
    return `${starts}, ${first}; at ${held} all of its bond has parted, so that load is what the panel carries at its cut with the patch off, not the repair's.`;
  return `${starts}, ${first}; at ${held} ${twice && !last.bond_parted ? "none" : `${shown(last.bond_parted, 3)} ${length}`} of its ${shown(report.model.bond_length, 3)} ${length} of bond has parted.`;
}

/** Whether a crack in the bond ran through elements too long for its own strength (ADR-0141 amendment 10): one mesh does not settle the load. */
function longForCrack(report: PliesReport): boolean {
  return (report.unsettled?.crack_strength_share ?? 1) < 1;
}

/** Whether the largest load held is only what its mesh gives, so that finer meshes are to settle it: a break had begun by it (ADR-0141
 * amendment 6), or a crack in the bond ran through elements too long for it (amendment 10). */
export function meshGives(report: PliesReport | null | undefined): boolean {
  return !!report && (report.unsettled?.break_set === true || longForCrack(report));
}

/** A sentence set after another, or nothing. */
const after = (words: string): string => (words ? ` ${words}` : "");
/** Said beside a load stored before the whole slice was carried (ADR-0141 amendment 16), of a repair that breaks over the middle of the hole:
 * the model charged that break too much energy (amendment 15, the fea report's `MIDDLE_BREAK_WORDS`). Never beside a new run's. */
export const MIDDLE_BREAK = "This load may be too high, by about 16 % in the worst case found so far and possibly by more: the repair breaks over the middle of the hole, "
  + "where the model this run used gave a break more energy than it has. Carry the repair again for a corrected load.";
/** The breaks the model charged so: across the fibres, or across a woven ply's weft. */
const BREAKS: readonly PliesCrack[] = ["fibre_tension", "fibre_compression", "weft_tension", "weft_compression"];

/** The same beside the low and the high load of a range, where any of a stored range's runs breaks there: a run read high may hold less than the lowest. */
export const RANGE_MIDDLE_BREAK = "The low and the high load may be too high, by about 16 % in the worst case found so far and possibly by more: in at least one of these runs the "
  + "repair breaks over the middle of the hole, where the model these runs used gave a break more energy than it has. Carry the repair again for corrected loads.";
/** The same beside the stated load alone, where it is another run of the range that breaks there. */
const RANGE_MIDDLE_BREAK_ELSEWHERE = "With one of its low or high values the repair breaks over the middle of the hole, where the model these runs used may read the load too high, by about 16 % "
  + "in the worst case found so far and possibly by more: it may carry less with it. Carry the repair again for a corrected load.";
/** The same beside such a run whose fibres break anywhere else (amendment 16): the half it was carried on breaks both its sides at once, which holds more than one
 * break alone. Whether the run said that it broke over the middle hung on the size of its load steps, so it is given the one worst case found. */
export const OLD_BREAK = "This load may be too high, by about 16 % in the worst case found so far and possibly by more: the repair breaks across its fibres, "
  + "and the model this run used can hold such a break back. Carry the repair again for a corrected load.";
/** The same where the lower of two runs' loads is given and the other run's breaks were not kept: read high, it may be the lower one. */
export const OLD_BREAK_OTHER = "This load may be too high, by about 16 % in the worst case found so far and possibly by more: it is the lower of two runs' loads, and if the other "
  + "breaks across its fibres the model it used can hold that break back. Carry the repair again for a corrected load.";
/** The same beside the low and the high load of a range one of whose runs breaks so. */
export const OLD_RANGE_BREAK = "The low and the high load may be too high, by about 16 % in the worst case found so far and possibly by more: at least one of these runs breaks across its "
  + "fibres, and the model these runs used can hold such a break back. Carry the repair again for corrected loads.";
/** The same beside the stated load alone, where it is another run of the range that breaks so. */
const OLD_RANGE_BREAK_ELSEWHERE = "With one of its low or high values the repair breaks across its fibres, where the model these runs used may read the load too high, by about 16 % "
  + "in the worst case found so far and possibly by more: it may carry less with it. Carry the repair again for a corrected load.";

/** Whether a run was made before the whole slice was carried (ADR-0141 amendment 16): every run since says whether it was. */
function beforeWhole(report: PliesReport): boolean {
  return report.load.whole_slice === undefined;
}

/** The warning beside a stored ply run's load whose fibres, or a woven ply's weft, had begun to break by it: only a run made before the whole slice was
 * carried has one, whatever it said of the middle of the hole, since its half can hold a break back wherever it begins. Where none had begun by the load
 * held, the half was exact, and nothing is owed. Empty for every run since. */
export function middleBreakWords(report: PliesReport): string {
  if (!beforeWhole(report)) return "";
  const breaks = report.at_held.plies.filter((row) => BREAKS.includes(row.crack));
  if (report.load.middle_break || breaks.some((row) => row.worst.r <= report.model.element_size / 2)) return MIDDLE_BREAK;
  return breaks.length || report.load.patch_break || report.unsettled?.break_set ? OLD_BREAK : report.load.whole ? OLD_BREAK_OTHER : "";
}

/** The warning of a stored range's loads: over the middle of the hole, elsewhere, or none. A run at an end keeps no list of its breaks: one whose load is only
 * what its mesh gives and whose plies had begun to fail may have one. */
function rangeBreaks(report: PliesReport): "middle" | "elsewhere" | null {
  const range = report.range;
  if (!range) return null;
  if (range.middle_break) return "middle";
  if (!beforeWhole(report) || !range.runs.length) return null; // a finer mesh carries no range: its own words say it
  const breaks = range.runs.some((run) => !("refused" in run) && run.of_mesh && run.gives !== null && run.gives !== "bond");
  return breaks || range.patch_break || middleBreakWords(report) ? "elsewhere" : null;
}

/** The warning of the load to go by (`carriedData`), as it is said beside it, or nothing: of the stated load, of a range's low and high, or of another run of
 * the range that may hold less. A stored run with none of its own takes that of its finer meshes, named as theirs. While one stands, no answer says that the
 * repair carries a load or keeps a factor (ADR-0136 amendment 15). */
export function loadWarned(report: PliesReport, finer: PliesReport | null = null, settled: PliesReport | null = null): string {
  const others = rangeBreaks(report), high = middleBreakWords(report);
  if (rangeDecides(report) && others) return others === "middle" ? RANGE_MIDDLE_BREAK : OLD_RANGE_BREAK;
  if (high) return high;
  if (others) return others === "middle" ? RANGE_MIDDLE_BREAK_ELSEWHERE : OLD_RANGE_BREAK_ELSEWHERE;
  if (!beforeWhole(report)) return ""; // carried since the correction: an older mesh beside it says nothing of its load
  const mesh = [settled, finer].find((run) => run && (middleBreakWords(run) || run.study?.meshes.some((one) => one.middle_break)));
  return mesh ? `On a finer mesh it gives ${shown(mesh.load.held)} ${unitText(mesh.units.force)}. ${middleBreakWords(mesh) || MIDDLE_BREAK}` : "";
}

/** The finer mesh that holds the least of those the page has beside a run, where that is known to be less than the run holds: the load it holds, and in words.
 * A run stopped early says so only by a load it does not hold that this one does; stopped with none, or out of turns, it says nothing. Null where no finer
 * mesh holds less. No answer says that a load over it is carried (ADR-0136 amendment 15). */
export function lowerMesh(report: PliesReport, finer: PliesReport | null = null, settled: PliesReport | null = null): { held: number; words: string } | null {
  const force = unitText(report.units.force), own = report.load.held;
  const meshes = [finer, settled].flatMap((run) => (run && run.units.force === report.units.force ? [{ ...run.load, ended: run.ended }, ...(run.study?.meshes.slice(1, -1) ?? []).map((mesh) => ({ ...mesh, why: "" }))] : []));
  const low = meshes.filter((run) => run.not_held !== null && run.why !== "solves" && (runFinished(run) ? run.held : run.not_held) < own).sort((a, b) => a.held - b.held)[0];
  if (!low) return null;
  const as = report.range ? `, with its values as stated, where this one holds ${shown(own)} ${force}` : "";
  return { held: low.held, words: `On a finer mesh it holds ${shown(low.held)} ${force} and does not hold ${shown(low.not_held)} ${force}${as}.` };
}

/** A line without those warnings, for an answer that has said the one that counts before anything else. */
export const withoutLoadWarned = (line: string): string => [MIDDLE_BREAK, OLD_BREAK, OLD_BREAK_OTHER, RANGE_MIDDLE_BREAK, OLD_RANGE_BREAK, RANGE_MIDDLE_BREAK_ELSEWHERE, OLD_RANGE_BREAK_ELSEWHERE]
  .reduce((text, words) => text.split(` ${words}`).join(""), line);

/** What keeps a ply run's loads from being settled values, in words (the fea report's `unsettled_words`, ADR-0141 amendment 6): matrix
 * cracks softening side by side, each spending the crack's energy, and a break run into elements large enough to hold it back. Empty
 * when neither holds, or for a run that predates the check. */
export function unsettledWords(report: PliesReport): string {
  const found = report.unsettled, words: string[] = [];
  if (!found) return "";
  if (found.matrix_side_by_side) words.push(`Matrix cracks soften side by side in ${found.matrix_side_by_side.toLocaleString("en-US")} pairs of neighbouring elements along the load, `
    + "each spending the crack's energy, so the loads are not settled values: they move with the mesh.");
  if (found.break_path_coarser) words.push(`A break reached elements ${shown(found.break_path_ratio, 3)} times larger than the smallest it softened in, which can hold `
    + "a crack back and so read the load high.");
  if (found.break_set) words.push("A break had begun by the largest load held, so that load is what this mesh gives, not a settled value: a break's load "
    + "comes down as the mesh is refined, and it may read high by an amount one mesh cannot say. The break ran through elements "
    + `up to ${shown(found.break_band_ratio ?? 0, 2)} of the length over which it spends its energy.`);
  if (longForCrack(report)) words.push("Some elements are too long for a crack in the bond to run through at the bond's own strength, so there its strength was "
    + `lowered, to ${Math.round(100 * (found.crack_strength_share as number))} % of its own at the least, and its fracture energy kept. The largest load held is what this mesh `
    + "gives, not a settled value: a finer mesh says how far it moves.");
  return words.join(" ");
}

/** Said beside a ply run's loads where a break had begun by the largest load held (ADR-0141 amendment 6). */
export const BREAK_SET_SHORT = "A break had begun by then, so these loads are what this mesh gives and may read high.";
/** The same where only the bond's crack ran through elements too long for it (ADR-0141 amendment 10). */
export const LONG_FOR_CRACK_SHORT = "The mesh is coarse for the bond's crack, so these loads are what this mesh gives, not settled values.";

/** The same where it is so of a run at the low or the high values alone (ADR-0141 amendment 14). */
const RANGE_MESH_SHORT = "One of these loads is what this mesh gives, not a settled value.";

/** How the slice is held, when the run says: a strip gripped at its ends and free to bend between them, stiffened by its own pull
 * (ADR-0195), or held flat on its back face, as every slice was before. */
function heldWords(hold: string | undefined): string {
  return hold === "ends" ? "gripped at their ends and free to bend, stiffened by the pull" : "held flat";
}

/** How the slice strains across the width, when the run says: a strip's every station free across it (ADR-0132 amendment 3), or nothing
 * for the far field's strain, which every slice used before. */
function acrossWords(width: "far_field" | "free" | undefined): string {
  return width === "free" ? ", every station free across the width" : "";
}

/** The model of a ply run in one line: what was carried and how its check came out. No tool is named (ADR-0091). */
export function pliesModelWords(report: PliesReport): string {
  const m = report.model, length = unitText(report.units.length);
  return `Carried as ${m.elements.toLocaleString("en-US")} eight-node plane elements ${heldWords(m.hold)}${acrossWords(m.width)}, none longer than ${shown(m.element_size, 3)} ${length} `
    + `(a crack can soften in an element up to ${shown(m.longest_element, 3)} ${length}), with the bond as ${m.pairs.toLocaleString("en-US")} pairs of points, `
    + `through ${report.levels.length} loads held and ${m.solves.toLocaleString("en-US")} solves, in ${shown(m.seconds, 3)} s. `
    + `At the largest load held the forces along the load add up to the load within ${report.checks.equilibrium.toExponential(1)} of it.`
    + flippedWords(m.flipped_holds);
}

/** How many holds ended with a crack at the point of closing passing between open and closed, both states at rest and alike
 * (`Holder.hold`, ADR-0141 amendment 4); nothing when none did, or for a run made before it was counted. */
function flippedWords(count: number | undefined): string {
  if (!count) return "";
  const holds = count === 1 ? "One load was held" : `${count.toLocaleString("en-US")} loads were held`;
  return ` ${holds} with a crack at the point of closing passing between open and closed, the damage growing in neither and the two alike within 1 %.`;
}

/** Which of a repair's two runs a load is of (ADR-0200 amendment 2). */
const PLIES_RUN_WORDS = { whole: "whole", free: "free to part" } as const;

/** Whether a run was made before a repair whose patch's plies may part was given the lower of two loads (ADR-0200 amendment 2): its load
 * is the one with them free to part, which can be the higher. */
function beforeLower(report: PliesReport): boolean {
  return report.model.interface_length !== undefined && !report.load.whole;
}

/** Which of the two loads is given where the patch's plies may part (ADR-0200 amendment 2); empty for any other run. */
export function wholeWords(report: PliesReport): string {
  const whole = report.load.whole, force = unitText(report.units.force);
  if (!whole) return beforeLower(report) ? "This run was made with the patch's plies free to part alone, which can read higher than the same repair with them whole. Carry it again to be given the lower of the two loads." : "";
  if (whole.sets) return "This is the load with the patch's plies whole. Free to part they hold it too, and any more they would hold rests on the strengths stated between the plies, so it is not given.";
  const least = whole.not_held === null || whole.why === "solves" ? "at least " : "";
  const carries = `With the patch's plies whole it carries ${least}${shown(whole.held)} ${force}`;
  if (report.load.not_held === null || report.load.why === "solves") return `${carries}. With them free to part the run stopped at the load given, before it found whether they hold that load too, so the lower of the two may be higher than the load given.`;
  return `${carries}; the lower load, with them free to part, is given.`;
}

/** A ply run in the page's words (ADR-0141): the load the slice carries in this model as the short form, with the load it does not
 * carry beside it; what first softens; what had failed at the largest load held, from the run's own counts; what gives; and how far
 * the load moves on a finer mesh when a second run was made (`finer`, for the same repair), and with a third (`settled`, two steps
 * finer, the last of a study) how much of it may still move (ADR-0141 amendment 7). Where values nobody measured decide the load
 * (amendment 14) the heading and the card give the low load to the high one, and what is the stated run's alone says so. The load is
 * never called the repair's strength, and a run whose time came first says so. */
export function pliesWords(report: PliesReport, finer: PliesReport | null = null, settled: PliesReport | null = null): { headline: string; short: string; card: string; bracket: string;
  softens: string; failed: string[]; gives: string; mesh: string; gauge: string; panel: string; unsettled: string; range: string; warned: string } {
  const force = unitText(report.units.force), length = unitText(report.units.length);
  const load = report.load, at = report.at_held, onset = report.onset;
  const open = load.not_held === null, slips = panelSlipWords(report);
  const cutOff = !open && load.why === "solves";  // the smallest load not held is only where a hold ran out of turns (ADR-0200)
  // where a break had begun, the load is what this mesh gives, never the answer (ADR-0141 amendment 6)
  // or the bond's crack ran through elements too long for it (amendment 10)
  const range = report.range, decides = rangeDecides(report);
  const breakSet = report.unsettled?.break_set === true, ofMesh = meshGives(report) || (decides && !!(range?.low?.of_mesh || range?.high?.of_mesh));
  const stated = range && (!range.runs.length || !range.low || (!decides && (range.missed || rangeBreaks(report)))) ? ", with its values as stated" : "";
  const headline = `${ofMesh ? "This mesh gives" : "The slice carries"} ${decides && range ? spanText(range) : `${open || cutOff ? "at least " : ""}${shown(load.held)}`} ${force} in this model${stated}`;
  const asStated = (text: string) => (range ? `With its values as stated, ${lowerFirst(text)}` : text); // what is of the stated run alone
  const cut = report.ended === "time" ? " The run reached the time it is given before the two were brought nearer."
    : report.ended === "levels" ? " The run reached its limit of loads tried before the two were brought nearer." : "";
  const high = after(middleBreakWords(report));
  const loads = open
    ? "The run reached the time it is given before it found a load the slice cannot hold: it holds this load, and how much more this run does not say. A shorter panel makes a model it finishes."
    : cutOff ? `It holds ${shown(load.held)} ${force}${overStrip(load.held, report.model.strip_width, report.units)}. At ${shown(load.not_held as number)} ${force}, ${CUT_OFF_WORDS}.`
    : `It holds ${shown(load.held)} ${force}${overStrip(load.held, report.model.strip_width, report.units)} and does not hold ${shown(load.not_held as number)} ${force}`
      + `${overStrip(load.not_held as number, report.model.strip_width, report.units)}${slips ? `: ${slips}` : ""}.${cut}`;
  const bracket = `${loads}${high}`;
  const g = report.model.gauge;
  const gauge = g && load.gauge_strain !== undefined && load.nominal_stress !== undefined
    ? `At the largest load held its ${shown(g.length)} ${length} gauge on the ${g.face} face reads ${shown(100 * load.gauge_strain, 4)} % strain, and the load over the `
      + `laminate's ${shown(g.thickness, 4)} ${length} thickness is ${shown(load.nominal_stress)} ${unitText(report.units.stress)}.`
    : "";
  const what = onset.crack === "delamination" ? onset.what
    : onset.crack && onset.crack !== "bond" && onset.place
      ? `${ONSET_WORDS[onset.crack]} in ${inSentence(plyName(onset.place))}, ${shown(onset.place.r)} ${length} from the middle` : "the bond";
  // the plies first part where the shorter ends, a corner whose stress grows with the mesh (ADR-0200): its load is the mesh's, not the model's
  const corner = onset.crack === "delamination"
    ? " That is where the shorter ply ends, a corner whose stress grows as the mesh is refined, so this load moves with the mesh: it is not a settled value."
    : what === "the bond" ? BOND_ONSET_UNSETTLED : "";
  const other = onset.beside ? ` With the patch's plies ${PLIES_RUN_WORDS[onset.beside.plies]} it is at ${shown(onset.beside.load)} ${force}: ${onset.beside.what}.` : "";
  const early = range?.onset ?? null;
  const earliest = early !== null && early < Math.min(onset.known === false ? Infinity : onset.load, onset.beside?.load ?? Infinity) ? ` The earliest of the runs at the low and the high stated is at ${shown(early)} ${force}.` : "";
  const softens = asStated(onset.known === false ? `The first softening is ${what}; ${BREAK_BEGINS_UNKNOWN}.` : `The first softening is at ${shown(onset.load)} ${force}: ${what}.${corner}`) + other + earliest;
  const which = wholeWords(report);
  const none = (value: number) => Math.abs(value) < 1e-9 * at.bond.length;
  const failed: string[] = [];
  if (!none(at.bond.softening) || !none(at.bond.parted)) {
    failed.push(`${shown(at.bond.softening)} ${length} of the bond's ${shown(at.bond.length)} ${length} is past its strength and still carrying, and `
      + `${none(at.bond.parted) ? "none has parted" : `${shown(at.bond.parted)} ${length} has parted`}.`);
  }
  const between = at.delamination;
  const parted = !!between && !none(between.parted);
  if (between && (parted || !none(between.softening))) {
    failed.push(`Of the ${shown(between.length)} ${length} along which the patch's plies lie one on another, ${parted ? `${shown(between.parted)} ${length} has parted` : "none has parted"}`
      + ` and ${shown(between.softening)} ${length} is past its strength and still holding.`);
  }
  for (const row of at.plies) {
    const through = BENDING.includes(row.crack) ? "" : `, ${row.through.toLocaleString("en-US")} of them through`;
    failed.push(`${row.elements.toLocaleString("en-US")} of the ${at.elements.toLocaleString("en-US")} elements of ply are ${CRACK_WORDS[row.crack]}`
      + `${through}; the worst is in ${inSentence(plyName(row.worst))}, ${shown(row.worst.r)} ${length} from the middle.`);
  }
  if (!failed.length) failed.push(slips ? "Nothing had failed in the slice at that load: the whole panel sets it."
    : "Nothing had failed yet at that load: the slice came apart within one step of it.");
  const gave = givesOf(report), inRun = report.patch_off && !report.patch_off.sets ? " in the run that sets it" : "";
  const giving = gave === "panel" ? "What gives is the whole panel across its width, not the slice."
    : gave === "bond" ? "What gives is the bond: no ply has begun to fail at that load."
    : gave === "both" ? "The bond and the plies have both begun to fail at that load."
    : gave === "plies" ? (none(at.bond.softening) ? `What gives is the plies: no part of the bond is past its strength at that load${inRun}.`
      : `The plies fail first: at that load${inRun} ${parted ? "the patch's plies have parted from each other" : "fibres are broken through"}, and no part of the bond has parted.`)
    : gave === "unsettled" ? `What gives is not settled by this run: at that load${inRun} ${shown(at.bond.softening)} ${length} of the bond is past its strength and still carrying, none has parted, and the plies are cracked with no fibres broken through.`
      + (open || cutOff ? "" : ` The slice comes apart before ${shown(load.not_held as number)} ${force}, and the run does not say which lets go first.`) : "";
  const gives = [giving && asStated(giving), givesOtherwise(report)].filter(Boolean).join(" ");
  const panel = unrepairedWords(report);
  let mesh = "This is one mesh. Carry it on a finer one to see how far the load moves with the mesh.";
  if (finer && beforeLower(finer) !== beforeLower(report)) {
    mesh = "The two meshes were not carried alike: one run gives the lower of two loads, the other was made before that. Carry the repair again on its own mesh to see how far the load moves.";
  } else if (finer && beforeWhole(finer) !== beforeWhole(report) && (middleBreakWords(finer) || middleBreakWords(report))) {
    mesh = "The two meshes were not carried alike: one run was made before a break across the fibres was corrected, and its load may be too high. Carry the repair again on both meshes to see how far the load moves.";
  } else if (finer) {
    const moved = Math.abs(finer.load.held - load.held) / load.held;
    const verb = meshGives(finer) ? "that mesh gives" : "it carries"; // such a load is what a mesh gives, never an answer
    mesh = `${range ? "With its values as stated, on" : "On"} a mesh a fifth finer (${finer.model.elements.toLocaleString("en-US")} elements against ${report.model.elements.toLocaleString("en-US")}) ${verb} `
      + `${finer.load.not_held === null ? "at least " : ""}${shown(finer.load.held)} ${force}: the load moves ${shown(100 * moved, 2)} % between the two meshes.`
      + (moved > 0.02 ? " That is more than 2 %: read the load with it in mind." : "");
    // a run stopped before it found its mesh's load says nothing of how far the load moves between the two (amendment 16)
    if (!runFinished(finer) || !runFinished(report)) {
      const both = !runFinished(finer) && !runFinished(report);
      mesh = `${range ? "With its values as stated, on" : "On"} a mesh a fifth finer (${finer.model.elements.toLocaleString("en-US")} elements against ${report.model.elements.toLocaleString("en-US")}) ${verb} `
        + `${runFinished(finer) ? "" : "at least "}${shown(finer.load.held)} ${force}. ${both ? "Neither run finished" : `The run on ${runFinished(finer) ? "the first" : "that"} mesh did not finish`}, `
        + "so how far the load moves between the two meshes is not known.";
    }
    if (!high) mesh += after(middleBreakWords(finer));
    const settledWords = settled ? settleWords(settled) : "", said = high || middleBreakWords(finer); // once beside the load is enough
    if (settledWords) mesh += ` ${said ? [MIDDLE_BREAK, OLD_BREAK, OLD_BREAK_OTHER].reduce((text, words) => text.replace(` ${words}`, ""), settledWords) : settledWords}`;
  }
  // beside the load the heading, the short form and the card give: the range's where it gives the low and the high load
  const others = rangeBreaks(report), warned = decides && others ? ` ${others === "middle" ? RANGE_MIDDLE_BREAK : OLD_RANGE_BREAK}` : high;
  const flag = breakSet ? ` ${BREAK_SET_SHORT}` : longForCrack(report) ? ` ${LONG_FOR_CRACK_SHORT}` : ofMesh ? ` ${RANGE_MESH_SHORT}` : "";
  const line = rangeWords(report);
  const words = {
    headline, bracket: asStated(which ? `${bracket} ${which}` : bracket), softens, failed, gives, mesh, gauge, panel, unsettled: unsettledWords(report), range: line, warned,
  };
  if (decides && range) return { ...words, short: `${restingWords(range, force)}${warned}${flag} ${CARRIES_IS_NOT_THE_STRENGTH}`,
    card: `${ofMesh ? "this mesh gives" : "it carries"} ${spanText(range)} ${force} in this model. ${restingWords(range, force)}${warned}${flag} ${NOT_STRENGTH_SHORT}` };
  // no low load is given: the stated one stands alone, and says so
  const alone = (stated && (!range?.low || range.missed) ? " Not every run of its low and high values was made, and it may carry less with them." : "")
    + (others && !high ? ` ${others === "middle" ? RANGE_MIDDLE_BREAK_ELSEWHERE : OLD_RANGE_BREAK_ELSEWHERE}` : "");
  return { ...words,
    short: `${open || cutOff ? loads : `It does not carry ${shown(load.not_held as number)} ${force}${slips ? `: ${slips}` : ""}.${cut}`}${high}${flag}${alone} ${CARRIES_IS_NOT_THE_STRENGTH}`,
    card: (stated ? "with its values as stated, " : "") + (ofMesh ? meshCard(open, cutOff, load, force, breakSet) : open ? `it carries at least ${shown(load.held)} ${force} in this model; the run's time came before a load it cannot hold was found. ${NOT_STRENGTH_SHORT}`
      : cutOff ? `it carries at least ${shown(load.held)} ${force} in this model; at ${shown(load.not_held as number)} ${force} the run could not tell. ${NOT_STRENGTH_SHORT}`
      : `it carries ${shown(load.held)} ${force} in this model and not ${shown(load.not_held as number)} ${force}${slips ? ", where the panel beside the hole gives" : ""}. ${NOT_STRENGTH_SHORT}`)
      .replace(` ${NOT_STRENGTH_SHORT}`, (last) => `${high}${alone}${last}`),
  };
}

/** What a load between a low and a high rests on, with the load to go by, what it was carried with, and what may hold less. */
function restingWords(range: PliesRange, force: string): string {
  return `It rests on ${restsOn(range)}: until ${measured(range)}, go by the low load, ${range.low?.open ? "at least " : ""}${shown(range.low?.held)} ${force}, the lowest of the runs made, ${lowOf(range)}.${missedWords(range)}`;
}

/** The card's line for a run whose largest load is only what its mesh gives (`meshGives`), never the answer, and why. */
function meshCard(open: boolean, cutOff: boolean, load: PliesReport["load"], force: string, breakSet: boolean): string {
  const gives = open ? `this mesh gives at least ${shown(load.held)} ${force} in this model`
    : cutOff ? `this mesh gives at least ${shown(load.held)} ${force} in this model; at ${shown(load.not_held as number)} ${force} the run could not tell`
      : `this mesh gives ${shown(load.held)} ${force} in this model and not ${shown(load.not_held as number)} ${force}`;
  return `${gives}; ${breakSet ? "a break had begun by then, so it may read high" : "the mesh is coarse for the bond's crack, so it is not a settled value"}. ${NOT_STRENGTH_SHORT}`;
}

/** The same panel without its repair, carried alike (ADR-0141 amendment 3), in the page's words: what it carries in this model, the share
 * of it the repair carries, and with a gauge the two chord moduli; or why it was not carried. Empty for a run made before it was. */
export function unrepairedWords(report: PliesReport): string {
  const why = report.unrepaired_not_carried;
  if (why) return `The panel without its repair was not carried: ${why.charAt(0).toLowerCase()}${why.slice(1)}${/[.!?]$/.test(why) ? "" : "."}`;
  const p = report.unrepaired;
  if (!p) return "";
  const force = unitText(report.units.force);
  const least = p.not_held === null || p.why === "solves";
  const carries = least ? `at least ${shown(p.held)} ${force}` : `${shown(p.held)} ${force} and not ${shown(p.not_held as number)} ${force}`;
  const chord = report.load.chord;
  const moduli = p.modulus !== undefined && chord && p.modulus_share !== undefined
    ? ` Its gauge reads a modulus of ${shown(p.modulus, 4)} ${unitText(chord.modulus_unit)} from ${shown(100 * chord.from, 2)} to ${shown(100 * chord.to, 2)} % strain; `
      + `the repaired strip's reads ${shown(chord.modulus, 4)} ${unitText(chord.modulus_unit)}, ${shown(100 * p.modulus_share, 3)} % of it.`
    : "";
  const high = middleBreakWords(report) ? " If the repair's load is too high, this share is too high by as much." : "";
  const flat = report.model.hold === "ends" ? ", held flat (a symmetric strip with nothing bonded on stays flat under its pull)," : ",";
  return `The same panel without its repair, with the same plies${flat} carries ${carries} in this model: the repair${report.range ? ", with its values as stated," : ""} carries `
    + `${least ? "at most " : ""}${shown(100 * p.share, 3)} % of it.${high}${moduli}`;
}

/** How a run that found no load at which the bond lets go ended, in the page's words (the run's own `ended`). */
const ENDED_WORDS: Record<string, string> = {
  gone: "The whole bond parted and the load never fell.",
  steps: "The run reached its limit of steps before the load fell.",
  stalled: "The path could not be followed further.",
  time: "The run reached the time it is given before the load fell; a shorter panel, longer steps or fewer plies make a model it finishes.",
};

/** The bond first softens where its stress peaks, near the end of a ledge or of the patch; that load moved by up to a few percent
 * between meshes (ADR-0140 amendment 5), so the page never shows it as settled (ADR-0200). */
export const BOND_ONSET_UNSETTLED = " It is read where the bond's stress peaks, near the end of a ledge or of the patch, and it moves with the mesh by up to a few percent: it is not a settled value.";

/** The model of a followed bond in one line: what was followed and how its two checks came out. No tool is named (ADR-0091). */
export function bondModelWords(report: BondReport): string {
  const m = report.model, length = unitText(report.units.length);
  return `Followed as ${m.elements.toLocaleString("en-US")} eight-node plane elements ${heldWords(m.hold)}${acrossWords(m.width)}, with the bond as ${m.pairs.toLocaleString("en-US")} pairs of points `
    + `along its ${shown(m.bond_length)} ${length}, through ${m.states} states of growing damage, in ${shown(m.seconds, 2)} s. `
    + `The forces along the load add up to the load within ${report.checks.equilibrium.toExponential(1)} of it; far from the repair the strain is the laminate theory's within ${report.checks.far_field.toExponential(1)}.`;
}

/** A followed bond in the page's words (ADR-0140): the load at which it lets go in this model as the short form, where and at what
 * load it first softens, how much of it is softening and has parted when it lets go, how far the run went on, and the adhesive's
 * numbers the answer follows. The load is never called the repair's strength. */
export function bondWords(report: BondReport): { headline: string; short: string; card: string; softens: string; onsetStress: string; letsGo: string; extent: string;
  after: string; law: string } {
  const u = report.units, stress = unitText(u.stress), force = unitText(u.force), length = unitText(u.length), energy = unitText(u.energy);
  const onset = report.onset, fell = report.let_go, last = report.last, law = report.law;
  const none = (value: number) => Math.abs(value) < 1e-9 * report.model.bond_length;
  const pressed = onset.peel < 0;
  const onsetStress = `the shear stress there is ${shown(Math.abs(onset.shear))} ${stress}, ${pressed ? `with the bond pressed together by ${shown(-onset.peel)} ${stress}` : `with a peel stress of ${shown(onset.peel)} ${stress}`}.`;
  const softens = `The bond first softens at ${shown(onset.load)} ${force}, ${shown(onset.r)} ${length} from the middle (${inSentence(onset.part)}): ${onsetStress}${BOND_ONSET_UNSETTLED}`;
  const lawWords = `The bond starts to soften at ${shown(law.shear_strength)} ${stress} in shear and ${shown(law.peel_strength)} ${stress} in peel, `
    + `and has parted once ${shown(law.shear_energy)} ${energy} in shear or ${shown(law.peel_energy)} ${energy} in peel is spent on it.`;
  if (!fell) {
    const why = ENDED_WORDS[report.ended] ?? "The run ended before the load fell.";
    return {
      headline: "No load at which the bond lets go was found", short: `${why} The largest load reached is ${shown(report.largest.load)} ${force}. ${NO_FACTOR}`,
      card: `no load at which it lets go was found. ${why} The largest load reached is ${shown(report.largest.load)} ${force}. ${NO_FACTOR}`, softens, onsetStress,
      letsGo: `${why} The largest load reached is ${shown(report.largest.load)} ${force}, with ${shown(report.largest.softening_length)} ${length} of the bond softening.`,
      extent: "", after: "", law: lawWords,
    };
  }
  const parted = none(fell.parted_length) ? "none has parted" : `${shown(fell.parted_length)} ${length} has parted`;
  return {
    headline: `The bond lets go at ${shown(fell.load)} ${force} in this model`,
    short: `It first softens at ${shown(onset.load)} ${force}. ${LET_GO_IS_NOT_THE_STRENGTH}`,
    card: `it first softens at ${shown(onset.load)} ${force} and lets go at ${shown(fell.load)} ${force} in this model. ${NOT_STRENGTH_SHORT}`,
    softens, onsetStress,
    letsGo: `In this model the bond lets go at ${shown(fell.load)} ${force}${overStrip(fell.load, report.model.strip_width, u)}: the load grows no further, and falls as the bond parts. `
      + `The panel's end has then moved ${shown(fell.end_movement)} ${length}`
      + (report.model.gauge && fell.gauge_strain !== undefined ? `, and its ${shown(report.model.gauge.length)} ${length} gauge on the ${report.model.gauge.face} face reads ${shown(100 * fell.gauge_strain, 4)} % strain.` : "."),
    extent: `At that load ${shown(fell.softening_length)} ${length} of the bond's ${shown(report.model.bond_length)} ${length} is softening and ${parted}.`,
    after: none(last.parted_length) ? "" : `The run went on until the load had fallen to ${shown(last.load)} ${force}; by then ${shown(last.parted_length)} ${length} had parted, `
      + `first ${shown(last.most_damaged.r)} ${length} from the middle (${inSentence(last.most_damaged.part)}).`,
    law: lawWords,
  };
}

/** What the solved slice says comes before the load at which a followed bond lets go (ADR-0140): the run leaves the plies' damage out,
 * so where the elastic slice has a ply at a strength at a lower load, the page says so beside the bond's load. Empty when there is no
 * such ply and every ply was checked, no solved slice or no load at which the bond lets go. Both loads are the solver's; this only sets them side by side. */
export function plyBefore(bond: BondReport, slice: SliceReport | null): string {
  const fell = bond.let_go, ply = slice?.first_ply ?? null;
  if (!fell || !slice || bond.units.force !== slice.units.force) return "";
  const open = pliesNotChecked(slice), before = ply && ply.load < fell.load
    ? `Before that load, in the solved slice, ${inSentence(ply.name)} reaches a strength at ${shown(ply.load)} ${unitText(bond.units.force)}: from there the plies' damage, which this run leaves out, would change the answer.` : "";
  return [before, open && `${before ? "" : "Whether a ply fails before that load is not known. "}${open}`].filter(Boolean).join(" ");
}

/** What a solve of the slice still needs, as one sentence, or empty when it can be solved. */
export function needsWords(needs: readonly SolveNeed[]): string {
  if (!needs.length) return "";
  return `The solve of the slice still needs ${needs.map((n) => n.words).join("; ")}.`;
}

/** The model of a solved slice in one line: what was solved and how its two checks came out. The page names no tool (ADR-0091), so the
 * solver's own name, which the report holds as `model.solver`, is not said. */
export function modelWords(report: SliceReport): string {
  const m = report.model, length = unitText(report.units.length);
  const gripped = m.hold === "ends" && report.deflection !== undefined
    ? ` Gripped, the strip bends: its middle moves ${shown(Math.abs(report.deflection), 3)} ${length} ${report.deflection < 0 ? "away from" : "towards"} the patch's side.`
      + (report.twin ? ` A second solve that follows the strip as it turns is within ${(100 * Math.max(report.twin.peak_shear, report.twin.peak_peel, report.twin.deflection, report.twin.gauge ?? 0)).toFixed(1)} % of this one on the largest stresses and the bend${report.twin.gauge !== undefined ? ", and on the gauge's strain" : ""}.` : "")
    : "";
  const moved = report.scaled_from === undefined ? "" : ` Solved at ${shown(report.scaled_from)} ${unitText(report.units.force)} and worked for this load: a slice held flat goes with its load.`;
  return `Solved as ${m.elements.toLocaleString("en-US")} eight-node plane elements ${heldWords(m.hold)}${acrossWords(m.width)}${m.equations ? `, ${m.equations.toLocaleString("en-US")} equations` : ""}, `
    + `elements ${shown(m.fine_size, 3)} to ${shown(m.element_size, 3)} ${length} long, in ${shown(m.seconds, 2)} s. `
    + `The forces along the load add up to the load within ${report.checks.equilibrium.toExponential(1)} of it; far from the repair the strain is the laminate theory's within ${report.checks.far_field.toExponential(1)}.`
    + gripped;
}

/** A repair's answer as rows of a name and a value, for the band under the model (ADR-0227 amendment 2): the hand calculation's, and
 * beside it the solved slice's where one stands for this repair; the loads at the elastic limit are left to the verdict where one is over the rows. Every value is the engine's or the solver's. */
export function repairRows(report: RepairReport, slice: SliceReport | null = null, limits = true): { is: string; value: string }[] {
  const stress = unitText(report.units.stress), force = unitText(report.units.force), answer = report.lap.answer, rows: { is: string; value: string }[] = [];
  if (answer && report.lap.load !== undefined) {
    rows.push({ is: "Largest shear, by hand", value: `${shown(Math.abs(answer.peak_shear.value))} ${stress}` }, { is: "Where", value: peakPlace(report).replace(/^at the /, "") });
  }
  if (slice) {
    const u = unitText(slice.units.stress);
    rows.push({ is: "Largest shear, solved slice", value: `${shown(Math.abs(slice.bond.peak_shear.value))} ${u}` }, { is: "Largest peel, solved slice", value: `${shown(slice.bond.peak_peel.value)} ${u}` });
  }
  if (!limits) return rows;
  const limit = answer?.elastic_limit_load ?? report.lap.elastic_limit_load;
  if (limit !== undefined) rows.push({ is: slice ? "Elastic limit, by hand" : "Elastic limit", value: `${shown(limit)} ${force}` });
  if (slice && slice.elastic_limit_load !== null) rows.push({ is: "Elastic limit, solved slice", value: `${shown(slice.elastic_limit_load)} ${unitText(slice.units.force)}` });
  return rows;
}

/** The plies a solved slice held to no strength, their materials stating none, as a sentence to stand beside its first limit: one of them may reach
 * its strength before it (ADR-0136 amendment 19). Empty where every ply was checked. */
export function pliesNotChecked(report: SliceReport): string {
  const left = report.plies.filter((p) => p.strength_ratio === null).map((p) => p.kind), whose = (["parent", "patch", "cover"] as const).filter((kind) => left.includes(kind));
  if (!whose.length) return "";
  if (!report.plies.some((p) => p.strength_ratio !== null)) return "No ply is checked: the materials state no strengths.";
  const names = whose.map((kind) => (kind === "cover" ? "the cover plies" : kind === "parent" ? "the laminate's plies" : "the patch's plies"));
  return `${upperFirst(names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0])} were not checked, as no strengths are stated for them, so one may reach its strength sooner.`;
}

/** The solved slice beside the hand calculation, as the lines the page lists: the bondline's two peaks, each a mean over a square of
 * adhesive (ADR-0132), the three limit loads there are, and what comes first. */
export function sliceWords(report: SliceReport): { shear: string; peel: string; limit: string; ply: string; first: string; gauge: string } {
  const u = report.units, stress = unitText(u.stress), force = unitText(u.force), length = unitText(u.length);
  const bond = report.bond;
  const where = (peak: SlicePeak) => `${shown(peak.r)} ${length} from the middle (${inSentence(peak.part)})`;
  return {
    shear: `Largest shear ${shown(Math.abs(bond.peak_shear.value))} ${stress}, ${where(bond.peak_shear)}; by hand ${shown(report.hand.peak_shear)} ${stress}.`,
    peel: `Largest peel ${shown(bond.peak_peel.value)} ${stress}, ${where(bond.peak_peel)}`
      + (report.peel_limit_load !== null ? `; it reaches the peel strength at ${shown(report.peel_limit_load)} ${force}.` : "; not judged: the adhesive states no peel strength."),
    limit: report.elastic_limit_load === null ? `The adhesive states no shear strength, so no elastic limit load is given.${report.first ? ` ${NO_FACTOR}` : ""}`
      : `The adhesive reaches its elastic limit in shear at ${shown(report.elastic_limit_load)} ${force}; by hand ${shown(report.hand.elastic_limit_load)} ${force}. ${NOT_THE_STRENGTH}`,
    ply: report.first_ply === null ? "No ply is checked: the materials state no strengths."
      : `First ply by ${CRITERION_WORDS[report.criterion] ?? report.criterion}: ${inSentence(report.first_ply.name)}, ${report.first_ply.mode ?? ""}, at ${shown(report.first_ply.load)} ${force}`
        + (report.first_ply.r !== null ? `, ${shown(report.first_ply.r)} ${length} from the middle.` : ".") + (pliesNotChecked(report) ? ` ${pliesNotChecked(report)}` : ""),
    first: report.first === null ? "" : `First, ${FIRST_WORDS[report.first.what]}, at ${shown(report.first.load)} ${force}${overStrip(report.first.load, report.model.strip_width, u)}.`,
    gauge: gaugeWords(report),
  };
}

/** A load per unit width on a strip as the force over the strip's whole width (ADR-0196), as a test machine reads it, in brackets; empty
 * for a round repair. N/mm times mm is N, shown in kN from a thousand on; lb/in times in is lb. */
export function overStrip(load: number, width: number | undefined, units: { force: string; length: string }): string {
  if (width === undefined) return "";
  const force = unitText(units.force).split("/")[0], total = load * width;
  const shownForce = force === "N" && Math.abs(total) >= 1000 ? `${shown(total / 1000)} kN` : `${shown(total)} ${force}`;
  return ` (${shownForce} over the strip's ${shown(width)} ${unitText(units.length)} width)`;
}

/** A gripped strip's gauge in words (ADR-0196): the strain it reads under the solved load and the chord modulus a test reads, the load
 * over the laminate's thickness between two of its strains; empty when the strip states no gauge. */
export function gaugeWords(report: SliceReport): string {
  const g = report.gauge;
  if (!g) return "";
  const length = unitText(report.units.length), percent = (value: number) => `${shown(100 * value, 2)} %`;
  return `Its ${shown(g.length)} ${length} gauge on the ${g.face} face reads ${shown(100 * g.strain, 4)} % strain under this load. From ${percent(g.from)} to `
    + `${percent(g.to)} strain, the load over the laminate's ${shown(g.thickness, 4)} ${length} thickness gives a modulus of ${shown(g.modulus, 4)} ${unitText(g.modulus_unit)}, `
    + `as a test reads it (the gauge reads ${percent(g.from)} at ${shown(g.loads[0])} and ${percent(g.to)} at ${shown(g.loads[1])} ${unitText(report.units.force)}).`;
}

/** What the analysis is not, said on the page and in the report (ADR-0130, ADR-0132): the same list wherever a number is read. */
export const LIMITS: readonly string[] = [
  "The hand calculation treats the patch and the laminate as bars joined by an adhesive in shear. It leaves out the peel stress, bending, and shear through the plies' thickness.",
  "The solved slice is one plane through the repair's middle, along the load, held flat on its back face, or, for a strip gripped at its ends, free to bend between the grips and stiffened by its own pull. Beside a round repair it does not hold the panel, which carries load round it; a strip cut straight across the panel has no panel beside it, and each of its stations is free across the width, alike through the thickness, so a narrow strip's curl across its width as it bends is left out.",
  "Both are elastic. The load at the adhesive's elastic limit is where the adhesive starts to yield, not where the repair fails.",
  "A followed bond is the same slice with the adhesive as a line that softens and parts while every ply stays elastic. The plies are not checked for damage, so the load at which the bond lets go is not the repair's strength, and it follows the bond's strengths and fracture energies as stated.",
  "A repair carried until it cannot hold the load is the same slice once more, with each ply able to break across its fibres and crack along them as well as the bond softening. The patch's plies part from each other only where the repair says they may, by the law it states, and the laminate's own plies never do; crushing across the fibres is not followed, cracks along the fibres go on multiplying where a real laminate's stop, and the load follows the strengths and fracture energies as stated: the load it carries in this model is not the repair's strength.",
  "Following the bond or carrying the repair to its end is worked for a pull alone. A pushed repair's stresses and first limit are worked, not its strength, and whether its panel buckles is not checked.",
  "A laminate with more plies at an angle than at its opposite shears as it is pulled. The hand calculation lets it; the solved slice holds it from that and says so; following the bond or carrying the repair to its end is not done for it, since it would read too strong.",
  "Largest bondline stresses in the slice are means over a square of adhesive as long as the bondline is thick: at a corner the stress itself grows with the mesh.",
  "Cure stresses, moisture, temperature, fatigue and the quality of the bond are not in either.",
];

export { shown, unitText, valueAt, withValue };
