/** The wing workspace (ADR-0118): one wing description, the same one a wing file holds (ADR-0115), edited on the page and worked by
 * the engine's hand calculation on every change. Nothing here computes a result: the description is sent as it stands, the engine
 * reads it by its own rules and refuses what is wrong by name, and the page shows its numbers. What this file does is keep the
 * description (read a value, change one), say what each field is in the description's own units, write the description out as a
 * wing file, and word the engine's answer. */
import choices from "./wing-choices.json";

/** A wing description: the object a wing file's TOML reads as. Its tables and keys are the engine's (engine/src/anisotropy_engine/wing/wing_file.py). */
export type WingValue = string | number | boolean | WingValue[] | WingDescription;
export type WingDescription = { [key: string]: WingValue };

export const EXAMPLE_WING: WingDescription = choices.example as unknown as WingDescription;
/** The library's materials a wing can name, each with the bases of strengths it offers: "mean", and "B-basis" where the library holds
 * the material's B-basis strengths (ADR-0126). */
export const WING_MATERIALS: readonly { id: string; name: string; bases: string[] }[] = choices.materials;
export const WING_CORES: readonly { id: string; name: string }[] = choices.cores;
/** Every material of the library by its name, cores and adhesives with them, for a page that only names one. */
export const MATERIAL_NAMES: Readonly<Record<string, string>> = choices.names;

export type WingUnits = "SI" | "US";
export type UnitKind = "length" | "thickness" | "force" | "modulus" | "stress" | "density" | "altitude" | "moment" | "running_load"
  | "stiffness" | "mass" | "deflection";
/** The engine's labels for each kind in each system (wing_file.WING_UNITS); the page shows them, the engine converts. */
export const UNIT_LABELS: Record<WingUnits, Record<UnitKind, string>> = {
  SI: { length: "m", thickness: "mm", force: "N", modulus: "GPa", stress: "MPa", density: "kg/m³", altitude: "m", moment: "N·m",
        running_load: "N/m", stiffness: "N·m²", mass: "kg", deflection: "mm" },
  US: { length: "in", thickness: "in", force: "lb", modulus: "Msi", stress: "ksi", density: "lb/in³", altitude: "ft", moment: "lb·in",
        running_load: "lb/in", stiffness: "lb·in²", mass: "lb", deflection: "in" },
};
export const SPEED_UNITS = ["m/s", "km/h", "kt", "mph", "ft/s"] as const;

export function unitsOf(wing: WingDescription): WingUnits {
  return wing.units === "US" ? "US" : "SI";
}

// ----------------------------------------------------------------------------------------------- reading and changing values

const isTable = (value: WingValue | undefined): value is WingDescription => typeof value === "object" && value !== null && !Array.isArray(value);

/** The value at a dotted path ("envelope.speeds.cruise"), or undefined when a table or the key is not there. */
export function valueAt(wing: WingDescription, path: string): WingValue | undefined {
  let here: WingValue | undefined = wing;
  for (const key of path.split(".")) {
    if (!isTable(here)) return undefined;
    here = here[key];
  }
  return here;
}

/** Whether the wing has ribs: placed by a spacing, or listed one by one as fractions of the half span (`geometry.ribs`, ADR-0150). */
export function hasRibs(wing: WingDescription): boolean {
  return valueAt(wing, "geometry.rib_spacing") !== undefined || valueAt(wing, "geometry.ribs") !== undefined;
}

/** A new description with the value at `path` set, the tables on the way made as needed; `undefined` removes the key, and a table
 * left empty by that goes too, so an emptied optional table (a gust, an aileron) leaves the file as if never written. */
export function withValue(wing: WingDescription, path: string, value: WingValue | undefined): WingDescription {
  const [key, ...rest] = path.split(".");
  const out: WingDescription = { ...wing };
  if (rest.length === 0) {
    if (value === undefined) delete out[key];
    else out[key] = value;
    return out;
  }
  const inner = withValue(isTable(wing[key]) ? wing[key] : {}, rest.join("."), value);
  if (Object.keys(inner).length === 0) delete out[key];
  else out[key] = inner;
  return out;
}

/** Numbers typed as a list ("0, 45, -45, 0" or "[0/45/-45/0]"), or null when one of them is not a number. */
export function readNumbers(text: string): number[] | null {
  const parts = text.replace(/[[\]]/g, " ").split(/[\s,/;]+/).filter(Boolean);
  if (!parts.length) return null;
  const numbers = parts.map((p) => Number(p.replace("−", "-")));
  return numbers.every(Number.isFinite) ? numbers : null;
}

/** A typed number, or null when the text is not one. A comma for the decimal point is read as one. */
export function readNumber(text: string): number | null {
  const cleaned = text.trim().replace("−", "-").replace(/^(-?\d+),(\d+)$/, "$1.$2");
  if (!cleaned) return null;
  const value = Number(cleaned);
  return Number.isFinite(value) ? value : null;
}

// ----------------------------------------------------------------------------------------------- the wing file

/** A key TOML takes bare, or the key quoted. */
function tomlKey(key: string): string {
  return /^[A-Za-z0-9_-]+$/.test(key) ? key : JSON.stringify(key);
}

function tomlValue(value: WingValue): string {
  if (typeof value === "string") return JSON.stringify(value); // a JSON string is a TOML basic string: the same escapes
  if (typeof value === "number") {
    if (!Number.isFinite(value)) throw new Error("A wing file holds finite numbers only");
    return String(value);
  }
  if (typeof value === "boolean") return value ? "true" : "false";
  if (Array.isArray(value)) return `[${value.map(tomlValue).join(", ")}]`;
  // a table inside a list (a part's zones) is written inline: { start = 0, end = 0.4, half_stack = [0, 0, 45] }
  return `{ ${Object.entries(value).map(([key, v]) => `${tomlKey(key)} = ${tomlValue(v)}`).join(", ")} }`;
}

/** The description as a wing file (TOML): the plain keys of each table first, then its tables, in the order they were written, so
 * the file reads as the engine's example does. The engine reads it back as the same description. */
export function wingToml(wing: WingDescription): string {
  const lines: string[] = [];
  const write = (table: WingDescription, path: string[]) => {
    const plain = Object.entries(table).filter(([, v]) => !isTable(v));
    const tables = Object.entries(table).filter(([, v]) => isTable(v)) as [string, WingDescription][];
    if (path.length && (plain.length || !tables.length)) {
      if (lines.length) lines.push("");
      lines.push(`[${path.map(tomlKey).join(".")}]`);
    }
    for (const [key, value] of plain) lines.push(`${tomlKey(key)} = ${tomlValue(value)}`);
    for (const [key, value] of tables) write(value, [...path, key]);
  };
  write(wing, []);
  return lines.join("\n") + "\n";
}

/** The file name a wing is saved under: its title in lower case with hyphens, or "wing". */
export function wingFileName(wing: WingDescription, extension = "toml"): string {
  const title = typeof wing.title === "string" ? wing.title : "";
  const slug = title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
  return `${slug || "wing"}.${extension}`;
}

// ----------------------------------------------------------------------------------------------- the fields of each tab

/** A field of the setup: where its value sits in the description, what it is, and its unit kind (null for a pure number). A
 * `list` field holds numbers typed as a list; an `optional` one may be left empty, which removes it from the description. */
export type WingField = {
  path: string; label: string; hint?: string; unit?: UnitKind | "speed" | "area" | "per_rad" | "chord" | "deg" | "percent" | "span" | "ratio";
  optional?: boolean; list?: boolean;
};

export const GEOMETRY_FIELDS: readonly WingField[] = [
  { path: "geometry.half_span", label: "Half span", hint: "Root to tip of one side", unit: "length" },
  { path: "geometry.chord", label: "Chord", hint: "The same from root to tip", unit: "length" },
  { path: "geometry.front_spar", label: "Front spar", hint: "As a share of the chord: 0.25 is a quarter of the way back", unit: "chord" },
  { path: "geometry.rear_spar", label: "Rear spar", hint: "As a share of the chord", unit: "chord" },
  { path: "geometry.rib_spacing", label: "Rib spacing", hint: "Ribs at the root, every spacing outboard, and at the tip. Empty: no ribs", unit: "length", optional: true },
];

export const AERO_FIELDS: readonly WingField[] = [
  { path: "aerodynamics.aerodynamic_center", label: "Aerodynamic center", hint: "As a share of the chord", unit: "chord" },
  { path: "aerodynamics.pitching_moment_coefficient", label: "Pitching moment coefficient", hint: "About the aerodynamic center, nose up positive" },
  { path: "aerodynamics.lift_curve_slope", label: "Lift curve slope", hint: "The section's, per radian. Divergence and aileron reversal need it", unit: "per_rad", optional: true },
];

/** The limits the layups are judged by (ADR-0123); left empty, the usual ones. */
export const DESIGN_RULE_FIELDS: readonly WingField[] = [
  { path: "design_rules.min_percent", label: "Least share of each direction", hint: "Of 0°, +45°, −45° and 90°. Empty: 10 %", unit: "percent", optional: true },
  { path: "design_rules.max_in_a_row", label: "Most plies of one angle in a row", hint: "Empty: 4. Thicker plies call for fewer", optional: true },
  { path: "design_rules.drop_ratio", label: "Ply drop ratio", hint: "Run-out per thickness dropped where a zone ends. Empty: 20 to 1", unit: "ratio", optional: true },
  { path: "design_rules.max_dropped", label: "Most plies ending at one place", hint: "Both halves counted. Empty: 2, one each side of the middle", optional: true },
];

/** The spar caps (ADR-0125): a strip of each skin centred on each web, with its own half stack. */
export const SPAR_CAP_FIELDS: readonly WingField[] = [
  { path: "spar_caps.front_width", label: "Front cap width", hint: "Along the chord, centred on the front web", unit: "length" },
  { path: "spar_caps.rear_width", label: "Rear cap width", hint: "Along the chord, centred on the rear web", unit: "length" },
];
/** A new pair of caps: a strip a little narrower than a tenth of the chord, with the skin's plies and two more at 0°. */
export function newSparCaps(wing: WingDescription): WingDescription {
  const chord = Number(valueAt(wing, "geometry.chord")) || 1;
  const width = Number((0.1 * chord).toPrecision(2));
  const skin = valueAt(wing, "skin.half_stack");
  const stack = Array.isArray(skin) ? [0, ...(skin as number[])] : [0, 0, 45, -45];
  return { front_width: width, rear_width: width, half_stack: stack };
}

/** A part's zones along the span (ADR-0125): each from `start` to `end`, fractions of the half span, with its own half stack. */
export type WingZone = { start: number; end: number; half_stack: number[] };
export type ZonedPart = "skin" | "spar" | "spar_caps";
export function zonesOf(wing: WingDescription, part: ZonedPart): WingZone[] {
  const zones = valueAt(wing, `${part}.zones`);
  return Array.isArray(zones) ? (zones as unknown as WingZone[]) : [];
}
/** The part's zones replaced; none left removes the key. */
export function withZones(wing: WingDescription, part: ZonedPart, zones: WingZone[]): WingDescription {
  return withValue(wing, `${part}.zones`, zones.length ? (zones as unknown as WingValue) : undefined);
}
/** A new zone outboard of the last one: from its end (the root for the first) to 40 % further, with the part's own half stack. */
export function newZone(wing: WingDescription, part: ZonedPart): WingZone {
  const zones = zonesOf(wing, part);
  const start = zones.length ? Math.max(...zones.map((z) => z.end)) : 0;
  const stack = valueAt(wing, `${part}.half_stack`);
  return { start: Math.min(start, 0.9), end: Math.min(1, Number((Math.min(start, 0.9) + 0.4).toFixed(2))), half_stack: Array.isArray(stack) ? (stack as number[]) : [0] };
}
/** A stretch of the span in words: "root to 40 %", "40 % to tip", "20 to 40 %". */
export function spanWords(start: number, end: number): string {
  const pct = (v: number) => `${Number((100 * v).toFixed(1))}`;
  if (start === 0 && end === 1) return "root to tip";
  if (start === 0) return `root to ${pct(end)} %`;
  if (end === 1) return `${pct(start)} % to tip`;
  return `${pct(start)} to ${pct(end)} %`;
}

export const ENVELOPE_FIELDS: readonly WingField[] = [
  { path: "envelope.gross_weight", label: "Gross weight", hint: "The whole airplane", unit: "force" },
  { path: "envelope.positive_load_factor", label: "Positive load factor" },
  { path: "envelope.negative_load_factor", label: "Negative load factor" },
  { path: "envelope.altitudes", label: "Altitudes", hint: "Every case runs at each, for example 0, 3000", unit: "altitude", list: true },
  { path: "envelope.ultimate_factor", label: "Ultimate factor", hint: "Margins are at this times the limit load" },
  { path: "envelope.proof_factor", label: "Proof factor", hint: "Empty: no proof margins", optional: true },
  { path: "envelope.f12_star", label: "Tsai-Wu f₁₂*", hint: "Only for Tsai-Wu, between −1 and 1", optional: true },
];

export const SPEED_FIELDS: readonly WingField[] = [
  { path: "envelope.speeds.stall_flaps", label: "Stall, flaps extended", unit: "speed", optional: true },
  { path: "envelope.speeds.stall_clean", label: "Stall, flaps stowed", unit: "speed", optional: true },
  { path: "envelope.speeds.positive_maneuver", label: "Positive maneuver corner", unit: "speed", optional: true },
  { path: "envelope.speeds.negative_maneuver", label: "Negative maneuver corner", unit: "speed", optional: true },
  { path: "envelope.speeds.cruise", label: "Cruise", unit: "speed", optional: true },
  { path: "envelope.speeds.dive", label: "Dive", unit: "speed", optional: true },
  { path: "envelope.speeds.flutter", label: "Flutter clearance", unit: "speed", optional: true },
];

export const GUST_SPEED_FIELDS: readonly WingField[] = [
  { path: "envelope.gust.cruise_gust_speed", label: "Gust speed at cruise", unit: "speed" },
  { path: "envelope.gust.dive_gust_speed", label: "Gust speed at dive", unit: "speed" },
  { path: "envelope.gust.lift_curve_slope_per_rad", label: "Airplane lift curve slope", unit: "per_rad" },
  { path: "envelope.gust.wing_area", label: "Wing area", hint: "Both sides", unit: "area" },
];

export const GUST_FACTOR_FIELDS: readonly WingField[] = [
  { path: "envelope.gust.cruise_positive", label: "Load factor, cruise gust up" },
  { path: "envelope.gust.cruise_negative", label: "Load factor, cruise gust down" },
  { path: "envelope.gust.dive_positive", label: "Load factor, dive gust up" },
  { path: "envelope.gust.dive_negative", label: "Load factor, dive gust down" },
];

export const AILERON_FIELDS: readonly WingField[] = [
  { path: "envelope.aileron.span_start", label: "Inboard end", hint: "From the root", unit: "length" },
  { path: "envelope.aileron.span_end", label: "Outboard end", unit: "length" },
  { path: "envelope.aileron.down_delta_cl", label: "Δc_l, aileron down" },
  { path: "envelope.aileron.down_delta_cm", label: "Δc_m, aileron down" },
  { path: "envelope.aileron.up_delta_cl", label: "Δc_l, aileron up" },
  { path: "envelope.aileron.up_delta_cm", label: "Δc_m, aileron up" },
  { path: "envelope.aileron.roll_pull_up_fraction", label: "Roll pull-up", hint: "Share of the positive load factor the rolling pull-up flies at" },
];

export const OWN_MATERIAL_FIELDS: readonly WingField[] = [
  { path: "material.E1", label: "E₁", unit: "modulus" }, { path: "material.E2", label: "E₂", unit: "modulus" },
  { path: "material.G12", label: "G₁₂", unit: "modulus" }, { path: "material.nu12", label: "ν₁₂" },
  { path: "material.F1t", label: "F1t", unit: "stress" }, { path: "material.F1c", label: "F1c", unit: "stress" },
  { path: "material.F2t", label: "F2t", unit: "stress" }, { path: "material.F2c", label: "F2c", unit: "stress" },
  { path: "material.F6", label: "F6", unit: "stress" },
  { path: "material.ply_thickness", label: "Ply thickness", unit: "thickness" }, { path: "material.density", label: "Density", unit: "density" },
];

/** A typed material's fields with a blank for each, to fill in. */
export const OWN_MATERIAL_KEYS = ["name", ...OWN_MATERIAL_FIELDS.map((f) => f.path.split(".")[1])];

/** A field's unit as the page prints it, in the description's units and speed unit. */
export function unitLabel(wing: WingDescription, unit: WingField["unit"]): string {
  if (!unit) return "";
  const units = unitsOf(wing);
  if (unit === "speed") return String(valueAt(wing, "envelope.speed_unit") ?? "");
  if (unit === "area") return units === "US" ? "in²" : "m²";
  if (unit === "per_rad") return "per rad";
  if (unit === "chord") return "of the chord";
  if (unit === "deg") return "°";
  if (unit === "percent") return "%";
  if (unit === "span") return "% of span";
  if (unit === "ratio") return "to 1";
  return UNIT_LABELS[units][unit];
}

/** A wing in the list of projects (ADR-0122): its size in a few words, as the description states it ("2 m half span, 0.45 m chord"). */
export function wingAbout(wing: WingDescription): string {
  const length = UNIT_LABELS[unitsOf(wing)].length;
  const part = (path: string, words: string) => {
    const value = valueAt(wing, path);
    return typeof value === "number" && Number.isFinite(value) ? `${shown(value)} ${length} ${words}` : null;
  };
  return [part("geometry.half_span", "half span"), part("geometry.chord", "chord")].filter(Boolean).join(", ") || "–";
}

/** A wing's material by its name: the library's, or the one typed in. */
export function wingMaterial(wing: WingDescription): string {
  const library = valueAt(wing, "material.library"), own = valueAt(wing, "material.name");
  if (typeof library === "string") return WING_MATERIALS.find((m) => m.id === library)?.name ?? library;
  return typeof own === "string" && own.trim() ? own : "–";
}

// ----------------------------------------------------------------------------------------------- the engine's answer

export type WingCheckName = "skin plies" | "spar plies" | "skin buckling" | "web buckling";
export const CHECK_NAMES: readonly WingCheckName[] = ["skin plies", "spar plies", "skin buckling", "web buckling"];
export const CHECK_WORDS: Record<WingCheckName, string> = {
  "skin plies": "Skin strength", "spar plies": "Spar web strength", "skin buckling": "Skin buckling", "web buckling": "Web buckling",
};

export type WingCheck = {
  strength_ratio: number | null; margin_ultimate: number | null; margin_proof: number | null; station: number | null; member: string | null;
  ply_angle: number | null; mode: string | null; point: [number, number] | null;
  /** [σ1, σ2, τ12] of the governing ply at limit load, in the stress unit; null for a buckling check, absent from a run made before
   * the engine kept it (ADR-0153). */
  ply_stress?: [number, number, number] | null;
};
export type WingCase = {
  number: number; label: string; group: string; altitude: number; speed: number; load_factor: number; aileron: string | null;
  dynamic_pressure: number; root_shear: number; root_moment: number; root_torque: number; tip_deflection: number; tip_twist: number;
  checks: Record<WingCheckName, WingCheck>;
};
/** The strengths the margins use (ADR-0126): their basis, the library dataset and report they come from, and each value in the file's
 * stress unit with its basis, page and link; "estimates" names those that are B-estimates. A typed material has no source. */
export type WingStrengthBasis = "B-basis" | "mean" | "typed";
export type WingMaterialShown = {
  name: string; strength_basis: WingStrengthBasis; dataset: string | null; source: string | null; estimates: string[];
  strengths: { role: string; value: number; basis?: string; key?: string; page?: number; url?: string; source_value?: number; source_unit?: string }[];
};
export type WingReport = {
  units: Record<string, string>; wing: string; passes: boolean; seconds: number; material: WingMaterialShown;
  design: {
    mass: number; mass_skins: number; mass_caps: number; mass_spars: number; mass_core: number; bending_stiffness: number; torsion_stiffness: number;
    first_bending_frequency: number; skin_modulus: number; spar_modulus: number; skin_thickness: number; spar_thickness: number;
    skin_buckling_load: number; skin_widths: number[]; spar_heights: number[]; shear_center: number; shear_shares: number[];
    centroid: number[]; enclosed_area: number; cap_modulus: number | null; cap_thickness: number | null;
    stretches: { start: number; end: number; bending_stiffness: number; torsion_stiffness: number; shear_center: number; mass_per_length: number }[];
  };
  governing: { case: number; label: string; altitude: number; check: WingCheckName; margin_ultimate: number | null } | null;
  cases: WingCase[];
  aeroelastic: {
    divergence_speed: number | null; reversal_speed: number | null; dive_speed: number | null; divergence_over_dive: number | null;
    reversal_over_dive: number | null; divergence_never: boolean; reversal_never: boolean; needs: string[];
  } | null;
  not_run: { number: number; label: string; altitude: number; needs: string }[];
  /** What the answer leaves out, a sentence each: the shear of the wing's cores (ADR-0117 amendment 3). */
  not_checked?: string[];
  rule_limits: { min_percent: number; max_in_a_row: number; drop_ratio: number; max_dropped: number };
  rules: WingRule[];
};
/** A design rule judged on one layup (ADR-0123) or at a change of layup along the span (ADR-0125): a warning when not met, never a
 * margin. `words` is the sentence the page shows. A stack's rule has the stretch it holds over, `span`, as fractions of the half
 * span; a ply drop's rule has where it is, `at`. */
export type WingRuleName = "ten_percent" | "in_a_row" | "balance" | "symmetry" | "drop_count" | "drop_ratio" | "drop_cover";
export type WingPart = "skin" | "spar" | "cap" | "rib";
export type WingRule = {
  part: WingPart; span: [number, number] | null; at: number | null; rule: WingRuleName; met: boolean; words: string; source: string;
  detail: Record<string, unknown>;
};
export const RULE_NAMES: readonly WingRuleName[] = ["ten_percent", "in_a_row", "balance", "symmetry", "drop_count", "drop_ratio", "drop_cover"];

/** A rule's name as the page prints it; the share rule is named by its limit ("10 % rule"). */
export function ruleTitle(rule: WingRuleName, limits: { min_percent: number }): string {
  if (rule === "ten_percent") return `${shown(limits.min_percent)} % rule`;
  return {
    in_a_row: "Plies of one angle in a row", balance: "Balance", symmetry: "Symmetry", drop_count: "Plies ending at one place",
    drop_ratio: "Ply drop ratio", drop_cover: "Outside ply over the drop",
  }[rule];
}

export type WingWall = { name: string; x: number[]; z: number[] };
export type WingViews = {
  half_span: number; chord: number;
  airfoil: { name: string; x: number[]; upper: number[]; lower: number[] };
  walls: WingWall[]; spars: number[]; spar_heights: number[]; shear_center: number; centroid: number[]; ribs: number[]; stations: number[];
  caps?: WingWall[]; changes?: number[];
  cases: {
    number: number; altitude: number; margins: Record<WingCheckName, (number | null)[]>; deflection: (number | null)[]; twist: (number | null)[];
    root: { name: string; load: (number | null)[]; shear_flow: (number | null)[] }[];
  }[];
  /** Each wall's plies along the span over every case (ADR-0153): at every station the lowest margin at ultimate load of its weakest
   * ply (a skin's caps included) and the case it comes from, by its number and altitude; null where no case loads it. Absent from a
   * run made before. */
  members?: WingMember[];
};
export type WingMemberName = "upper skin" | "lower skin" | "front web" | "rear web";
export type WingMember = { name: WingMemberName; margin: (number | null)[]; case: (number | null)[]; altitude: (number | null)[] };
export type WingAnswer = { run_id: string | null; engine_version: string; wing: WingDescription; report: WingReport; views: WingViews };
/** A part of the wing's shape for a CAD program (ADR-0116): the thickness to thicken its surface to, in the file's units, and how far
 * inside its surface its mid-surface lies (ADR-0125: a skin or cap face drawn on the caps' reference surface; 0 for the rest). */
export type WingShapePart = { name: string; layup: string; thickness: number | null; offset?: number; area: number; mass: number | null };
/** The wing's STEP file and its part table (ADR-0118), as the API sends them. */
export type WingShape = {
  run_id: string | null;
  step: string;
  parts: { wing: string; units: { thickness: string; area: string; mass: string; step: string }; parts: WingShapePart[]; mass: number | null };
};

/** A margin as the page prints it: a sign and three decimals, or a dash for a check nothing loads. */
export function marginText(margin: number | null | undefined): string {
  if (margin === null || margin === undefined || !Number.isFinite(margin)) return "–";
  return `${margin >= 0 ? "+" : "−"}${Math.abs(margin).toFixed(3)}`;
}

/** A value to a few significant digits, as the page prints a result; the engine's number in full stays in the answer. */
export function shown(value: number | null | undefined, digits = 4): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "–";
  if (value !== 0 && (Math.abs(value) >= 1e6 || Math.abs(value) < 1e-3)) {
    const [mantissa, exponent] = value.toExponential(digits - 1).split("e");
    return `${mantissa} × 10${superscript(Number(exponent))}`;
  }
  return Number(value.toPrecision(digits)).toLocaleString("en-US", { maximumFractionDigits: 6 }).replace("-", "−");
}

function superscript(n: number): string {
  const digits = "⁰¹²³⁴⁵⁶⁷⁸⁹";
  return `${n < 0 ? "⁻" : ""}${String(Math.abs(n)).split("").map((d) => digits[Number(d)]).join("")}`;
}

/** An engine unit label as the page prints it: "N*m^2" as "N·m²". */
export const unitText = (label: string): string => label.replace(/\*/g, "·").replace("^2", "²").replace("^3", "³");

/** Where a check governs, in words: the part, the station and, for a ply check, the ply, how it fails and the point on the section. */
export function whereWords(check: WingCheck, units: Record<string, string>): string {
  const parts: string[] = [];
  if (check.member) parts.push(check.member);
  if (check.station !== null) parts.push(check.station === 0 ? "at the root" : `${shown(check.station, 3)} ${unitText(units.length)} from the root`);
  if (check.ply_angle !== null) parts.push(`${check.ply_angle}° ply`);
  if (check.mode) parts.push(check.mode.replace(/_/g, " "));
  if (check.point) parts.push(`${shown(check.point[0], 3)} ${unitText(units.length)} from the leading edge`);
  return parts.join(", ");
}

/** A ply strength's name in words, by the engine's role. */
export const STRENGTH_LABELS: Record<string, string> = {
  F1t: "Tension along the fibres", F1c: "Compression along the fibres", F2t: "Tension across the fibres", F2c: "Compression across the fibres",
  F6: "In-plane shear",
};

/** The basis of the strengths the margins use, in words (ADR-0126): "B-basis strengths", "test-mean strengths, not design values". */
export function strengthWords(material: WingMaterialShown | undefined): string {
  if (!material) return "";
  if (material.strength_basis === "B-basis") return "B-basis strengths";
  if (material.strength_basis === "mean") return "test-mean strengths, not design values";
  return "the strengths typed in";
}

/** What a wing's answer leaves out, in the engine's sentences, to follow its own words; empty for a wing with no core. */
const notChecked = (report: { not_checked?: string[] }): string => (report.not_checked ?? []).map((line) => ` ${line}`).join("");

/** The answer in one line and its facts, worded from the engine's report: what governs, where, and in which case, on which strengths. */
export function answerWords(report: WingReport): { verdict: string; detail: string; facts: string[] } {
  const ran = report.cases.length;
  const waiting = report.not_run.length;
  if (!report.governing || !ran) {
    return { verdict: "No case could run yet", detail: "Every case still needs a value. The list under the results says which.", facts: [] };
  }
  const g = report.governing;
  const governing = report.cases.find((c) => c.number === g.case && c.altitude === g.altitude);
  const check = governing?.checks[g.check];
  const failing = report.cases.filter((c) => CHECK_NAMES.some((n) => (c.checks[n].margin_ultimate ?? 0) < 0)).length;
  const verdict = report.passes ? `Passes the ${ran} case${ran === 1 ? "" : "s"} run` : `Fails ${failing} of the ${ran} case${ran === 1 ? "" : "s"} run`;
  const basis = strengthWords(report.material);
  const detail = `Lowest margin ${marginText(g.margin_ultimate)}${basis ? ` on ${basis}` : ""}: ${CHECK_WORDS[g.check].toLowerCase()}${check ? `, ${whereWords(check, report.units)}` : ""}, case ${g.case} (${g.label}).${notChecked(report)}`;
  const facts = [`${ran} case${ran === 1 ? "" : "s"} run`];
  if (waiting) facts.push(`${waiting} waiting for inputs`);
  return { verdict, detail, facts };
}

/** The verdict the project card carries (results plan, slice 2): one short sentence, its lead in bold and one number set apart, every
 * word and number picked from the engine's report. The full answer stays under Details and with the assistant. */
export type CardVerdict = { lead: string; text: string; value: string | null; after: string; tone: "holds" | "past" | "none" };

/** Where a check is along the span, in a few words: "at the root" or "0.75 m from the root". */
function stationWords(check: WingCheck, units: Record<string, string>): string {
  if (check.station === null) return "";
  return check.station === 0 ? "at the root" : `${shown(check.station, 3)} ${unitText(units.length)} from the root`;
}

/** The wing's verdict on the project card: holds or fails, the lowest margin at ultimate load and the part and station it is at
 * ("Holds. Lowest margin +0.061, upper skin at the root."). A wing whose ultimate margins all hold but a proof margin does not is
 * said to fail on that proof margin. Cases still waiting for inputs are named, since they are not judged. Where the finite
 * element check of the same wing (`model`) finds a margin under nothing and the hand calculation none, the check's is the verdict. */
export function wingVerdict(report: WingReport, model: WingFeReport | null = null): CardVerdict {
  const ran = report.cases.length;
  if (!report.governing || !ran) return { lead: "No case could run yet.", text: "Every case still needs a value.", value: null, after: "", tone: "none" };
  const waiting = report.not_run.length;
  const g = report.governing;
  let check = report.cases.find((c) => c.number === g.case && c.altitude === g.altitude)?.checks[g.check];
  let margin = g.margin_ultimate, kind = "Lowest margin";
  if (report.passes === false && margin !== null && margin >= 0) {
    // the lowest ultimate margin holds, so a margin below zero is elsewhere (a proof margin): name the lowest of them all
    for (const c of report.cases) {
      for (const name of CHECK_NAMES) {
        for (const [value, words] of [[c.checks[name].margin_ultimate, "Lowest margin"], [c.checks[name].margin_proof, "Lowest proof margin"]] as const) {
          if (value !== null && value < (margin as number)) { margin = value; check = c.checks[name]; kind = words; }
        }
      }
    }
  }
  const short = report.passes && model ? feShort(model) : null;
  if (short) return { lead: "Fails in the finite element check.", text: `${short.what[0].toUpperCase()}${short.what.slice(1)} `, value: marginText(short.margin), after: ".", tone: "past" };
  // a wing with a core whose shear nothing checks is not said to hold, only what was checked (ADR-0117 amendment 3)
  const open = report.passes && (report.not_checked ?? []).length > 0;
  const lead = report.passes ? `Holds${open ? " where checked" : ""}${waiting ? ` in the ${ran} case${ran === 1 ? "" : "s"} run` : ""}.` : "Fails.";
  const where = check ? [check.member, stationWords(check, report.units)].filter(Boolean).join(" ") : "";
  return { lead, text: `${kind} `, value: marginText(margin), after: `${where ? `, ${where}` : ""}.${notChecked(report)}`, tone: open ? "none" : report.passes ? "holds" : "past" };
}

// ------------------------------------------------------------------------------- the finite element check (ADR-0119)

/** One value by the hand calculation and by the finite element model. */
export type HandAndModel = { hand: number | null; fe: number | null };
/** Where a lowest margin is: the case, the check and, for the model's, the part, the point and the ply. */
export type FeWhere = {
  case: number; label: string; altitude: number; check: string; margin_ultimate: number | null;
  part?: string | null; station?: number | null; chord?: number | null; ply_angle?: number | null; mode?: string | null;
};
/** The check's report as the API sends it, in the wing file's units: the model's numbers beside the hand calculation's. */
export type WingFeReport = {
  wing: string;
  /** The strengths both margins use (ADR-0126); a check made before it was reported has none. */
  strength_basis?: WingStrengthBasis;
  units: Record<string, string>;
  model: { elements: number; nodes: number; element_size: number; skins: string; equations: number | null };
  seconds: { build: number; static: number; modes: number; total: number };
  root_zone: number;
  lowest: FeWhere; lowest_hand: FeWhere; lowest_root: FeWhere;
  cases: { number: number; label: string; altitude: number; tip_deflection: HandAndModel; tip_twist: HandAndModel; skin: HandAndModel;
    spar: HandAndModel; rib: number | null; core: number | null; root: HandAndModel }[];
  not_run: number;
  /** What neither the model nor the hand calculation checks, a sentence each (ADR-0117 amendment 3). */
  not_checked?: string[];
  /** The report holds the core's shear and its softness (ADR-0117 amendment 4); one made before has its panels' buckling left out by the API. */
  core_shear_worked?: boolean;
  /** Each panel was read under its load where it stands, a long one as an endless plate (ADR-0117 amendment 5); an earlier report's go in the API. */
  panels_by_stretch?: boolean;
  modes: { number: number; frequency: number; kind: string; part: string }[];
  beam: { shear_center: HandAndModel; torsion_stiffness: HandAndModel; first_bending_frequency: HandAndModel; mass_per_length: number; center_of_mass: number };
  divergence_speed: HandAndModel | null;
  flutter: null | { required: number | null; airspeed: string; bending_frequency: number; torsion_frequency: number;
    altitudes: { altitude: number; speed: number | null; frequency: number | null; times_required: number | null }[] };
  buckling: { case: number; label: string; altitude: number; part: string; station: number; factor: number; margin_ultimate: number | null;
    hand_skin: number | null; hand_web: number | null }[];
};
export type FeCheckState = "queued" | "running" | "done" | "stopped" | "refused";
/** The check as it stands, as the API sends it. */
export type WingFeCheck = {
  job_id: string; state: FeCheckState; wing: string | null; started_at: string; finished_at: string | null; stage: string | null;
  stages_done: string[]; stages: string[]; message: string | null; run_id: string | null; report: WingFeReport | null;
};

/** The check's steps in words, by the tool's names for them. */
export const FE_STAGES: Record<string, string> = { build: "Building the model", solve: "Solving the flight loads", modes: "Vibration modes and flutter" };
/** The model's checks in words. */
export const FE_CHECK_WORDS: Record<string, string> = {
  "skin plies": "skin strength", "spar plies": "spar web strength", "rib plies": "rib strength", "core shear": "core shear",
};
/** What a stop says when the service sends no words of its own. */
export const FE_STOPPED = "The check could not be finished. Start it again; if it keeps failing, contact us.";

/** Where the check stands, in one line. */
export function feProgress(check: WingFeCheck): string {
  if (check.state === "queued") return "Waiting to start…";
  if (check.state === "running") {
    const at = check.stage ? check.stages.indexOf(check.stage) : -1;
    return check.stage && at >= 0 ? `${FE_STAGES[check.stage] ?? "Working"} (${at + 1} of ${check.stages.length})…` : "Starting…";
  }
  if (check.state === "done" && check.report) return `Checked in ${Math.max(1, Math.round(check.report.seconds.total))} s.`;
  return check.message ?? FE_STOPPED;
}

/** Where one of the model's lowest margins is, in words: the part, the point, the ply and how it fails. */
export function feWhereWords(where: FeWhere, units: Record<string, string>): string {
  const parts: string[] = [];
  if (where.part) parts.push(where.part.toLowerCase());
  if (where.station !== null && where.station !== undefined) parts.push(`${shown(where.station, 3)} ${unitText(units.length)} from the root`);
  if (where.chord !== null && where.chord !== undefined) parts.push(`${shown(where.chord, 3)} ${unitText(units.length)} from the leading edge`);
  if (where.ply_angle !== null && where.ply_angle !== undefined) parts.push(`${where.ply_angle}° ply`);
  if (where.mode && where.mode !== where.check) parts.push(where.mode.replace(/_/g, " "));
  return parts.join(", ");
}

/** The check in a few lines, from its report: the lowest margin by the model and by the hand calculation away from the clamped root, where
 * the model's is, and what the model says at the root itself, where its clamp raises the stresses. Every number is the report's. */
export function feWords(report: WingFeReport): { headline: string; where: string; root: string; left: string[] } {
  const fe = report.lowest, hand = report.lowest_hand, root = report.lowest_root;
  const length = unitText(report.units.length);
  const cores = report.cases.map((c) => c.core).filter((margin): margin is number => margin !== null);
  const core = cores.length && fe.check !== "core shear" ? ` The core's lowest margin in shear is ${marginText(Math.min(...cores))}.` : "";
  // a panel that buckles below the lowest strength margin comes first (ADR-0117 amendment 4)
  const panel = report.buckling.reduce<WingFeReport["buckling"][number] | null>((low, b) => (b.margin_ultimate !== null && b.margin_ultimate < (low?.margin_ultimate ?? fe.margin_ultimate ?? Infinity) ? b : low), null);
  const buckles = panel ? ` A panel buckles before that: margin ${marginText(panel.margin_ultimate!)}, ${panel.part.toLowerCase()}, ${shown(panel.station, 3)} ${length} from the root, case ${panel.case} (${panel.label}).` : "";
  return {
    // the place comes first: the hand calculation's lowest here is not the page's, which is read at the root itself
    headline: `Away from the clamped root (from ${shown(report.root_zone, 3)} ${length} out): lowest margin ${marginText(fe.margin_ultimate)} by the finite `
      + `element model, ${marginText(hand.margin_ultimate)} by the hand calculation`
      + `${report.strength_basis ? `, on ${strengthWords({ strength_basis: report.strength_basis } as WingMaterialShown)}` : ""}.`,
    where: `The model's: ${FE_CHECK_WORDS[fe.check] ?? fe.check}, ${feWhereWords(fe, report.units)}, case ${fe.case} (${fe.label}). `
      + `Both are read from ${shown(report.root_zone, 3)} ${length} out, one web height from the root.${core}${buckles}`,
    root: `The model holds the root fully clamped, which raises the stresses within about one web height of it; a real root gives a little. `
      + `At the root itself the model's lowest is ${marginText(root.margin_ultimate)} (${FE_CHECK_WORDS[root.check] ?? root.check}, ${(root.part ?? "").toLowerCase()}, case ${root.case}).`,
    left: report.not_checked ?? [], // what neither checks, in the engine's sentences
  };
}

/** Where the check finds less than nothing of a margin at ultimate load, its lowest: what it is of, in words, and the margin. Null where nothing in it is short. */
export function feShort(report: WingFeReport): WingFeShort | null {
  return feShorts(report)[0] ?? null;
}
/** A margin under nothing the finite element check found: what it is, and the part it is `of` ("skin", "web", "rib", "core", or the part a
 * panel that buckles is on, in lower case). The skin's is the skins' and the spar caps' together. */
export type WingFeShort = { what: string; margin: number; of: string };
/** All of them, the lowest first. */
export const feShorts = (report: WingFeReport): WingFeShort[] => feMargins(report).filter((f) => f.margin < 0);
/** Every margin of the finite element check, short or not, the lowest first. */
export function feMargins(report: WingFeReport): WingFeShort[] {
  const found: { what: string; margin: number | null; of: string }[] = [
    ...report.cases.flatMap((c) => [{ what: "skin strength", margin: c.skin.fe, of: "skin" }, { what: "spar web strength", margin: c.spar.fe, of: "web" }, { what: "rib strength", margin: c.rib, of: "rib" }, { what: "core shear", margin: c.core, of: "core" }]),
    ...report.buckling.map((b) => ({ what: `${b.part.toLowerCase()} buckling`, margin: b.margin_ultimate, of: `buckling of the ${b.part.toLowerCase()}` })),
  ];
  return found.filter((f): f is WingFeShort => f.margin !== null).sort((a, b) => a.margin - b.margin);
}

/** The hand calculation's and the model's values side by side, as a cell prints them: a narrow cell breaks after the dot. */
export function handAndModel(pair: HandAndModel, print: (value: number | null) => string): string {
  return `${print(pair.hand)}\u00a0· ${print(pair.fe)}`;
}
