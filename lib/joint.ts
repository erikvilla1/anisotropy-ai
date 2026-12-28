/** A bonded joint (ADR-0184): two adherends bonded along a stepped lap, stated as the engine's table and worked by hand on the stepped
 * lap's shear-lag model (ADR-0130). This module holds the table the page edits, the answer's shape and the words the page shows; every
 * number in an answer is the engine's (ADR-0001). */

import { keptStands, type LoadStands } from "./load-stands";
import example from "./joint-example.json";
import { REPAIR_UNIT_LABELS, REPAIR_UNIT_WORDS, shown, unitText } from "./repair";
import { keptUncounted, NO_FACTOR_SAID, withFactor, type Uncounted } from "./safety-factor";

export type JointUnits = "mm-MPa" | "SI" | "US" | "psi";
export const JOINT_UNITS: readonly JointUnits[] = ["mm-MPa", "SI", "US", "psi"];
export const JOINT_UNIT_LABELS = REPAIR_UNIT_LABELS;
export const JOINT_UNIT_WORDS = REPAIR_UNIT_WORDS;

/** The joint's table as the engine reads it (`anisotropy_engine.joint`): a value the engineer has emptied is left out, and the engine
 * says what is missing. */
export type JointAdherend = { modulus?: number;
  /** Its in-plane shear modulus (amendment 22): a shear load in the joint's plane is worked with it. */
  shear_modulus?: number;
  /** Its transverse shear modulus (amendment 23): it then shears through its thickness too. */
  transverse_shear_modulus?: number;
  /** How much it stretches along the joint for each degree (amendment 24): a temperature change is worked with both adherends'. */
  thermal_expansion?: number;
  /** Its strength along the joint each way (amendment 28): the load that breaks it is worked out. */
  tension_strength?: number; compression_strength?: number; free_length?: number; name?: string;
  /** Its plies in place of that (amendment 29): the layup as written or as its angles, bottom face first, which side its plies end at from
   * step to step, and the ply, typed or the library's. The engine reads the layup, counts each step's plies and checks them. */
  layup?: string | number[]; plies_dropped_at?: "bond" | "outside"; ply_thickness?: number; library?: string; dataset?: string;
  E1?: number; E2?: number; G12?: number; nu12?: number; F1t?: number; F1c?: number; F2t?: number; F2c?: number; F6?: number };
export type JointStep = { length?: number; load_in_thickness?: number; load_out_thickness?: number; load_in_modulus?: number; load_out_modulus?: number;
  load_in_shear_modulus?: number; load_out_shear_modulus?: number; load_in_transverse_shear_modulus?: number; load_out_transverse_shear_modulus?: number;
  load_in_thermal_expansion?: number; load_out_thermal_expansion?: number; load_in_layup?: string | number[]; load_out_layup?: string | number[] };
export type JointCriterion = "max_stress" | "tsai_hill" | "tsai_wu";
export const JOINT_CRITERIA: Record<JointCriterion, string> = { max_stress: "maximum stress", tsai_hill: "Tsai-Hill", tsai_wu: "Tsai-Wu" };
/** Whether an adherend is stated by its plies (amendment 29). */
export const hasPlies = (joint: JointTable, side: "load_in" | "load_out"): boolean => joint.adherends[side].layup !== undefined;
export type JointAdhesive = { shear_modulus?: number; thickness?: number; shear_strength?: number;
  /** Stated for the bending of a single lap (amendments 46 and 47): the stress across the bondline it takes, and its modulus in tension. */
  peel_strength?: number; tensile_modulus?: number;
  /** The shear strain it takes past its elastic limit before it fails, a ratio (amendment 21); left out, it is answered up to its elastic limit. */
  plastic_strain?: number; name?: string;
  /** A shear strain its load is asked at (ADR-0238): the whole strain, or the share of the plastic one past its elastic strain. */
  design_strain?: number; design_share?: number };
export type JointTable = {
  units: JointUnits;
  /** A double lap stated whole (amendment 34): the adherend in its middle, bonded on both faces to two of the other. Its thickness is then
   * the whole of it, the other's one outer one's, and every load the whole joint's; left out, a single bond between the two. */
  middle?: "load_in" | "load_out";
  /** A doubler (amendment 40): the load-out adherend ends at both ends of the bond, and the load-in one runs on past both and carries the load there. */
  doubler?: "load_out";
  adherends: { load_in: JointAdherend; load_out: JointAdherend };
  steps: JointStep[];
  adhesives: JointAdhesive[];
  /** `width`: the width the load acts on, where it is stated; the answer then gives each load as a total on it too (amendment 9). */
  applied?: { load?: number; shear?: number; width?: number; force_on?: "joint" | "strip" | "unclear"; strip?: number };
  /** The factor of safety on the load (amendment 50); left out, none. */
  safety?: { factor?: number };
  /** Loads held while the other is raised to the elastic limit (amendment 22), each one value: a load along the joint or a shear load in
   * its plane, or a share of its own elastic limit alone. */
  held?: { load?: number; load_share?: number; shear?: number; shear_share?: number }[];
  /** The share of each adherend's thickness that shears with the bond, a third left out; and the bondline thicknesses each adhesive is
   * worked at besides its own, from the thinnest to the thickest (amendment 23). */
  transverse?: { share?: number };
  bondline?: { from?: number; to?: number; count?: number };
  /** How the adherends' plies are checked (amendment 29): maximum stress left out. */
  check?: { criterion?: JointCriterion; f12_star?: number };
  /** The temperature change the joint has seen since the adhesive set (amendment 24): the change itself, negative for cooling, or the
   * cure's and the service's temperatures. */
  temperature?: { change?: number; cure?: number; service?: number };
  /** `at`: places reported besides the stations (ADR-0184 amendment 4), each a step and how far along it, or a distance from the joint's
   * start in the table's length unit or the unit it names. The page asks for one only to answer a question, never in the table it keeps. */
  stations?: { divisions?: number; at?: JointPlace[] };
  /** The end the engineer's positions are measured from, and the position written there (amendment 12); left out, the joint's start at 0. */
  axis?: { from?: "load_in" | "load_out"; offset?: number };
};
export type JointPlace = { step: number; fraction: number } | { x: number; unit?: string };
export type JointValue = number | string;

/** The joint this page keeps: its name, which the engine never reads, its table, and whether the example was put in, so that what is still
 * its is said (`exampleJointSaid`): a value the engineer stated is theirs, also where the example has the same. */
export type KeptJoint = { title: string; joint: JointTable; example?: boolean; /** what of the messages before the joint does not count (amendment 50) */ uncounted?: Uncounted;
  /** the record of the factors stated in its conversation and not counted, in words, and whether one is open (`lib/joint-record.ts`) */ stated?: StatedKept;
  /** the width its last 3D check was given, in the units it was given in (amendment 35): it is drawn that wide in CAD, and no answer reads it */
  width?: CheckedWidth;
  /** what its load was worked out from in the conversation, for every later card to say */
  stands?: LoadStands };
export type StatedKept = { lines: string[]; open: boolean };
export type CheckedWidth = { value: number; units: JointUnits };

export const MAX_STEPS = 50;
export const MAX_ADHESIVES = 8;
export const MAX_DIVISIONS = 20;

/** The joint a new page opens with: two laminates spliced end to end over four steps with one film adhesive. Our own, in mm-MPa
 * (`lib/joint-example.json`, which scripts/joint-fixtures.py answers for the page's tests). */
export const EXAMPLE_JOINT: JointTable = example as JointTable;

/** The joint of a conversation where none is stated yet (ADR-0184 amendment 31): one step and one adhesive with no value in them, for the
 * model tree to fill in. The assistant is sent an empty table in its place, and asks for what is missing. */
export const EMPTY_JOINT: JointTable = { units: "mm-MPa", adherends: { load_in: {}, load_out: {} }, steps: [{}], adhesives: [{}] };
/** Whether no value of the joint is stated: its units alone are not one. */
export const jointEmpty = (joint: JointTable): boolean => {
  const holds = (value: unknown): boolean => (typeof value === "object" && value !== null ? Object.values(value).some(holds) : value !== undefined);
  return !holds({ ...joint, units: undefined });
};
/** The joint as it goes to the assistant: an empty table where none is stated yet. */
export const jointSent = (joint: JointTable): JointTable | Record<string, never> => (jointEmpty(joint) ? {} : joint);

export const JOINT_STORAGE_KEY = "anisotropy.joint.v1";

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);

/** The joint a browser kept as text, or null when it holds none or something else. */
export function readKeptJoint(text: string | null): KeptJoint | null {
  if (!text) return null;
  try { return keptJoint(JSON.parse(text)); } catch { return null; }
}

/** The joint a conversation keeps, or null when its values are none or something else. */
export function keptJoint(value: unknown): KeptJoint | null {
  if (!isObject(value) || !isObject(value.joint)) return null;
  const joint = value.joint;
  if (!JOINT_UNITS.includes(joint.units as JointUnits) || !isObject(joint.adherends) || !isObject(joint.adherends.load_in) || !isObject(joint.adherends.load_out)
    || !Array.isArray(joint.steps) || !joint.steps.every(isObject) || !Array.isArray(joint.adhesives) || !joint.adhesives.every(isObject)) return null;
  const stands = keptStands(value);
  return { title: typeof value.title === "string" ? value.title : "", joint: joint as unknown as JointTable, ...(typeof value.example === "boolean" ? { example: value.example } : {}),
    ...(stands ? { stands } : {}),
    ...(value.uncounted ? { uncounted: keptUncounted(value.uncounted) } : {}),
    ...(isObject(value.stated) && Array.isArray(value.stated.lines) && value.stated.lines.every((line) => typeof line === "string") ? { stated: { lines: value.stated.lines as string[], open: value.stated.open !== false } } : {}),
    ...(isObject(value.width) && typeof value.width.value === "number" && value.width.value > 0 && JOINT_UNITS.includes(value.width.units as JointUnits) ? { width: { value: value.width.value, units: value.width.units as JointUnits } } : {}) };
}

/** The value at a path of the table ("adherends.load_in.modulus", "steps.2.length", "applied.load"), or undefined. */
export function valueAt(joint: JointTable, path: string): JointValue | undefined {
  let here: unknown = joint;
  for (const key of path.split(".")) {
    if (Array.isArray(here)) here = here[Number(key)];
    else if (isObject(here)) here = here[key];
    else return undefined;
  }
  return typeof here === "number" || typeof here === "string" ? here : undefined;
}

/** The table with one value set, or left out when `value` is undefined; the load and the stations, emptied, leave their table out. */
export function withValue(joint: JointTable, path: string, value: JointValue | undefined): JointTable {
  const keys = path.split(".");
  const set = (here: unknown, depth: number): unknown => {
    const key = keys[depth];
    const last = depth === keys.length - 1;
    if (Array.isArray(here)) {
      const copy = [...here];
      const index = Number(key);
      copy[index] = last ? value : set(copy[index] ?? {}, depth + 1);
      return copy;
    }
    const copy: Record<string, unknown> = { ...(isObject(here) ? here : {}) };
    if (last) {
      if (value === undefined) delete copy[key];
      else copy[key] = value;
    } else {
      copy[key] = set(copy[key], depth + 1);
    }
    return copy;
  };
  const next = set(joint, 0) as JointTable;
  for (const table of ["applied", "safety", "stations", "transverse", "bondline", "temperature", "check"] as const) {
    const held = next[table];
    if (held && Object.keys(held).length === 0) delete next[table];
  }
  for (const side of ["load_in", "load_out"] as const) {
    if (path !== `adherends.${side}.layup` || value === undefined || hasPlies(joint, side)) continue;
    // a layup begun takes the place of the one modulus and strength of the whole (amendment 29), as a plan's description does
    const row = { ...next.adherends[side] };
    for (const key of ["modulus", "tension_strength", "compression_strength"] as const) delete row[key];
    next.adherends = { ...next.adherends, [side]: row };
    next.steps = next.steps.map((step) => Object.fromEntries(Object.entries(step).filter(([key]) => key !== `${side}_modulus`)) as JointStep);
  }
  if (next.applied?.force_on !== undefined && (path === "applied.load" || path === "applied.width")) { // typed on the page, the load is the one its field shows, per unit width (amendment 48)
    const { force_on: _, strip: __, ...typed } = next.applied;
    next.applied = typed;
  }
  if (next.applied && next.applied.load === undefined && next.applied.shear === undefined) delete next.applied; // a width is the load's: with no load there is none
  if (next.transverse && !next.adherends.load_in.transverse_shear_modulus && !next.adherends.load_out.transverse_shear_modulus) delete next.transverse; // a share of nothing
  return next;
}

const PLY_VALUES = ["layup", "plies_dropped_at", "ply_thickness", "library", "dataset", "E1", "E2", "G12", "nu12", "F1t", "F1c", "F2t", "F2c", "F6"] as const;
/** Whether an adherend holds anything of its plies, its layup or not. */
export const anyPlies = (joint: JointTable, side: "load_in" | "load_out"): boolean => PLY_VALUES.some((key) => joint.adherends[side][key] !== undefined);
/** An adherend with nothing of its plies, to be stated by one modulus again (amendment 29). */
export function withoutPlies(joint: JointTable, side: "load_in" | "load_out"): JointTable {
  const row = Object.fromEntries(Object.entries(joint.adherends[side]).filter(([key]) => !(PLY_VALUES as readonly string[]).includes(key)));
  const steps = joint.steps.map((step) => Object.fromEntries(Object.entries(step).filter(([key]) => key !== `${side}_layup`)) as JointStep);
  const next = { ...joint, adherends: { ...joint.adherends, [side]: row }, steps };
  if (!hasPlies(next, "load_in") && !hasPlies(next, "load_out")) delete next.check;
  return next;
}

/** The degrees a joint's temperatures are in. */
export const degreesOf = (units: JointUnits): string => (units === "US" || units === "psi" ? "°F" : "°C");

/** One more step after the last, as long and as thick as it: the engineer changes what differs. */
export function withStepAdded(joint: JointTable): JointTable {
  if (joint.steps.length >= MAX_STEPS) return joint;
  const last = joint.steps[joint.steps.length - 1] ?? {};
  return { ...joint, steps: [...joint.steps, { ...last }] };
}

export function withStepRemoved(joint: JointTable, index: number): JointTable {
  if (joint.steps.length <= 1) return joint;
  return { ...joint, steps: joint.steps.filter((_, i) => i !== index) };
}

/** One more adhesive, the last one's values with no name: each adhesive is answered on its own. */
export function withAdhesiveAdded(joint: JointTable): JointTable {
  if (joint.adhesives.length >= MAX_ADHESIVES) return joint;
  const last: JointAdhesive = { ...(joint.adhesives[joint.adhesives.length - 1] ?? {}) };
  delete last.name;
  return { ...joint, adhesives: [...joint.adhesives, last] };
}

export function withAdhesiveRemoved(joint: JointTable, index: number): JointTable {
  if (joint.adhesives.length <= 1) return joint;
  return { ...joint, adhesives: joint.adhesives.filter((_, i) => i !== index) };
}

// ----------------------------------------------------------------------------------------------- the engine's answer

/** `at`, on every place of an answer: its position on the engineer's own axis (amendment 12), beside `x` from the joint's start; absent
 * from an answer made before it was kept. */
export type JointPeak = { value: number; step: number; end: "start" | "end"; x: number; at?: number };
/** Under a load along the joint and a shear load at once (amendment 22), `shear` is the stress of both together, and `along` and `across`
 * its two parts, along the joint and across it. */
type TwoParts = { along?: number; across?: number };
export type JointStation = { x: number; at?: number; step: number; fraction: number; shear: number } & TwoParts;
export type JointBoundary = { x: number; at?: number; load_in_force: number; load_out_force: number; load_in_shear?: number; load_out_shear?: number };
/** A place asked for, answered (amendment 4): where it is, the shear stress there and each adherend's force there. */
export type JointPlaceAnswer = { x: number; at?: number; step: number; fraction: number; shear: number; load_in_force: number; load_out_force: number;
  load_in_shear?: number; load_out_shear?: number } & TwoParts;
/** The load a step's adhesive passes from the load-in adherend to the load-out one (amendment 4), with the average shear stress that is and the length its bond hands load across over (1/λ of its
 * shear lag); neither is said of two loads at once (ADR-0184 amendment 31). */
export type JointStepLoad = { step: number; load: number; shear_load?: number; average_shear?: number; transfer_length?: number };
export type JointState = { load: number; shear_load?: number; /** the load over the whole bond, and how many times that the largest is; of one load on a joint that is no doubler */ average?: { shear: number; times: number }; peak_shear: JointPeak; stations: JointStation[]; boundaries: JointBoundary[]; curve: ({ x: number; shear: number; load_in_force?: number; load_out_force?: number } & TwoParts)[];
  /** of a doubler (amendment 40), in place of the steps' loads: the most it carries, all of it passed by the bond, and where; and each step's transfer length */
  doubler_load?: { load: number; step: number; x: number; at?: number }; doubler_shear?: { load: number; step: number; x: number; at?: number }; transfer_lengths?: number[];
  step_loads?: JointStepLoad[]; places?: JointPlaceAnswer[];
  /** Of an adhesive with its plastic strain stated (amendment 21): its largest shear strain and where, the lengths that have yielded, the
   * length still elastic, and the shear strain at the curve's points. */
  peak_strain?: JointPeak; yielded?: JointYielded[]; elastic_length?: number; strain_curve?: number[] };
/** A length of the bond that has yielded: from and to, from the joint's start and as the engineer measures it, and how long it is. */
export type JointYielded = { from: number; to: number; from_at: number; to_at: number; length: number };
/** A step's end where the adhesive yields first. */
export type JointPlaceFirst = { step: number; end: "start" | "end"; x: number; at?: number;
  /** The other step boundaries that reach the limit at the same time, as both ends of a lap whose adherends are alike do. */
  also?: { step: number; end: "start" | "end"; x: number; at?: number }[] };
/** How a load along the joint and a shear load in its plane limit each other (amendment 22): each one's elastic limit alone and where the
 * adhesive yields first, with the load it fails at where it is worked to it; both limits at every step boundary, the half axes of the
 * ellipse of loads it takes there; and the limit of one with the other held, null where the one held is past its own. */
export type JointInteraction = {
  alone: Record<"load" | "shear", { limit: number; failure?: number } & JointPlaceFirst>;
  ends: ({ load: number; shear: number } & JointPlaceFirst)[];
  held: ({ held: "load" | "shear"; value: number; share: number; from: "applied" | "held"; limit: number | null } & Partial<JointPlaceFirst>)[];
};
/** An adhesive's largest shear stress under the load stated and its limits, worked one way (amendment 23). */
type Worked = { peak: number | null; limit: number | null; failure?: number };
/** What the adherends' shear through their thickness changes (amendment 23): the answer with it, without it, and with the other share of
 * each thickness in use, each with its largest stress over the one without (`ratio`) and over the average along the joint. */
export type JointTransverse = { share: number; /** the shear stress over the average along the bond, each way (ADR-0238) */ profile?: { x: number; with: number; without: number; other: number }[] } & Record<"with" | "without" | "other", Worked & { ratio: number | null; /** by what percentage it is below the one without */ lower?: number | null; over_average: number | null; share?: number; /** each step's λ without that shear over its λ with it (ADR-0238 amendment 4) */ parameter?: number[] }>;
/** One bondline thickness of the range asked for, with the ratio and the answer without the adherends' shear where they have it, and the ratio with the other share of each thickness. */
export type JointThickness = { thickness: number } & Worked & { ratio?: number | null; without?: Worked; other?: Worked & { share: number; ratio: number | null } };
/** What a temperature change does to one adhesive (amendment 24): the largest stress from it alone and where; whether that is past its
 * elastic limit, which leaves no limit to give (null with no shear strength); the loads it stays elastic between; its limit each way with
 * where it yields first and the load it fails at; the stress and the limits without the change; at every step boundary the stress from the
 * change, from the load and from both; and the stress of the change alone at the curve's points. */
export type JointTemperature = { peak: { value: number } & JointPlaceFirst; past: boolean | null; range: { from: number; to: number } | null;
  tension?: JointWay; compression?: JointWay; without: Worked;
  boundaries: ({ temperature: number; load: number; shear: number } & JointPlaceFirst)[]; curve: number[] };
type JointWay = { limit: number | null; failure?: number } & Partial<JointPlaceFirst>;
type Beside = { factor: number; /** the margin of safety: the factor less 1 */ margin?: number; percent: number; above: number };
/** The equations a joint's step loads are solved from, with their numbers (ADR-0238): under this load, each step's λ and the load `long_load` the load-out
 * adherend carries far from the ends of a long step; a row for each place two steps meet, its unknowns numbered from 1 at the joint's start; and the
 * load-out adherend's load at each place, the known ones at both ends among them. */
export type JointEquations = { load: number; constants: { step: number; lambda: number; long_load: number }[];
  rows: { after_step: number; x: number; at?: number; terms: { number: number; times: number }[]; value: number }[]; loads: number[] };
/** The load that brings the adhesive's largest shear strain to the one asked for (ADR-0238), and the joint under it; `load` is null where that is not worked. */
export type JointDesign = { strain: number; elastic: number; share: number | null; load: number | null; total?: number | null; over_limit?: Beside; reserve?: Beside | null; state?: JointState };
/** An adherend held against its strength (amendment 28): the load it breaks at and where, null where the adhesive fails before it; not
 * `checked` where no strength is stated for the load's direction. `past_limit`: the bond was worked elastic there, past its elastic limit. */
export type JointBreak = { checked: boolean; strength?: number; whole?: number | null; /** the bond's loads over what this adherend holds by itself (amendment 43) */ bond_holds?: { limit?: number; failure?: number }; /** where the adhesive fails before it: the load it would break at in a bond that held and stayed elastic (ADR-0238) */ held?: { load: number; step: number; end: "start" | "inside" | "end"; x: number; at?: number }; /** what the bond passes into a doubler as this adherend breaks (amendment 40) */ doubler_load?: number; load?: number | null; total?: number | null; reserve?: Beside | null; stress?: number;
  step?: number; end?: "start" | "inside" | "end"; x?: number; at?: number; past_limit?: boolean; other_sign_unchecked?: boolean;
  /** An adherend of plies (amendment 29): the criterion, the first ply to fail there and how, or the ply's strengths its check needs. */
  criterion?: JointCriterion; needs?: string[];
  ply?: { number: number; of: number; angle: number; mode: string; alike: boolean; stress: number[] } };
/** What fails first with one adhesive (amendment 28): the least load an adherend or the adhesive fails at and which, null where the answer
 * needs a value not stated (`missing`: an adherend's strength, the adhesive's plastic strain or its shear strength). */
export type JointBreaks = { direction: "tension" | "compression"; load: number | null; first: "load_in" | "load_out" | "adhesive" | "peel" | null; total?: number | null; reserve?: Beside | null;
  missing: ("load_in" | "load_out" | "peel" | "plastic_strain" | "shear_strength")[]; not_worked?: "shear" | "temperature"; adherends?: Record<"load_in" | "load_out", JointBreak>;
  /** With the bending of the overlap in it (amendment 47): the load the peel reaches its strength at, null where something else fails before. */
  peel?: { checked: boolean; strength?: number; load?: number | null; up_to?: number } };
/** The bending of a lap of one bond and the peel it brings, as far as the page says it: under the load stated, and what the peel was held against. */
export type JointBending = { worked: boolean; why?: string; tensile_modulus?: { value: number; stated: boolean };
  /** `soft`: an adhesive too soft for its peel to be worked; `up_to`: the load looked to, where the peel does not reach its strength. */
  peel?: { checked: boolean; why?: string; strength?: number; load?: number | null; up_to?: number };
  /** How far each part runs on alone outside the overlap, or the least it has to for these numbers to hold. */
  free_length?: Record<"load_in" | "load_out", { stated: boolean; at_least?: number; length?: number }>;
  at_load?: { load: number; peak_shear: number; peak_strain: number; peel: number | null } & Record<"load_in" | "load_out", { factor: number; moment: number; surface: number }> | null };
export type JointAdhesiveAnswer = { name: string | null; at_load: JointState | null; elastic_limit_load: number | null; at_limit: JointState | null;
  /** The elastic limit load as a total on the width stated (amendment 9); absent or null with no width or no shear strength. */
  elastic_limit_total?: number | null;
  /** The elastic limit beside the load stated (amendment 10): the limit over the load, what it is above the load as a percentage of
   * it, and by how much; absent or null with no load or no shear strength. */
  reserve?: { factor: number; margin?: number; percent: number; above: number } | null;
  /** The elastic limit beside the lowest of the joint's limits (amendment 11): how many times it, what it is above it as a percentage
   * of it, and by how much; absent or null with fewer than two limits. */
  above_lowest?: { factor: number; percent: number; above: number } | null;
  /** With its plastic strain stated (amendment 21): the strains it takes, the load it fails at, that load as a total on the width stated,
   * beside its elastic limit, beside the load stated and beside the lowest such load of the joint, the joint at it, and the load stated
   * where it is past it, which has no state of its own (`at_load` is then null). */
  strains?: { elastic: number; plastic: number; failure: number };
  failure_load?: number; failure_total?: number | null; failure_over_limit?: Beside; failure_reserve?: Beside | null; failure_above_lowest?: Beside;
  at_failure?: JointState; past_failure?: number | null;
  /** Under both loads at once, the shear load at the elastic limit, both raised together (amendment 22); `elastic_limit_load` is then the
   * load along the joint there. */
  elastic_limit_shear?: number | null; interaction?: JointInteraction;
  /** What fails first, where an adherend's strength is stated (amendment 28). */
  breaks?: JointBreaks;
  /** The load at a shear strain asked for; what a lap of one step carries however long its overlap, at its failure and at that strain; and the equations
   * its step loads come from (ADR-0238). */
  /** What the offset between the parts does to a pulled lap of one bond (amendment 46), or why it is not worked; and the answer's loads with it in
   * them, under the same names (amendment 47). Every other number is of the bond held flat. */
  bending?: JointBending; bent?: Partial<JointAdhesiveAnswer>;
  /** Each load of this answer held against the factor of safety stated (amendment 50); one that is not known is not in it. */
  safety?: JointSafety;
  design?: JointDesign; long_bond?: { failure: number; design?: number }; equations?: JointEquations;
  transverse?: JointTransverse; bondline?: JointThickness[]; temperature?: JointTemperature };
/** A load over the factor of safety: what it allows, and with a load stated the margin of safety with the factor in it and whether the factor is kept. */
export type JointHeld = { allows: number; allows_total?: number | null; allows_shear?: number | null; margin?: number; kept?: boolean };
export type JointSafety = Partial<Record<"limit" | "failure" | "breaks" | "design", JointHeld>>;
export type JointReport = {
  /** The factor of safety stated, with the load stated and that load times it (amendment 50); absent where none, or 1, is stated. */
  safety?: { factor: number; load?: number; needs?: number };
  /** Its loads have the bending of the overlap in them (`bentReport`). */
  bent?: true;
  units: { force: string; stress: string; length: string; modulus: string };
  adherends: { load_in: string | null; load_out: string | null };
  /** Of a double lap (amendment 34): the adherend in its middle, the bonds that share every load of the answer, and what each of the two
   * outside carries of the load stated; each stress is one bond's. */
  middle?: "load_in" | "load_out"; bonds?: number; load_each?: number | null; /** the joint is a doubler on an adherend that runs on (amendment 40) */ doubler?: "load_out";
  /** The load it is answered under, where the adherends state in-plane shear moduli (amendment 22): along the joint, in its plane, or both. */
  loading?: "load" | "shear" | "both";
  /** The temperature change it is worked with (amendment 24), in its own degrees, with the two temperatures where they are stated. */
  temperature?: { change: number; unit: string; cure?: number; service?: number };
  length: number;
  divisions: number;
  /** The end the positions are measured from and the position written there (amendment 12); absent from an older answer. */
  axis?: { from: "load_in" | "load_out"; offset: number };
  /** With the width the load acts on stated (amendment 9): the width, and the load stated as a total force on it with its unit. */
  width?: number | null;
  total?: { unit: string; load: number } | null;
  adhesives: JointAdhesiveAnswer[];
};
export type JointAnswer = { run_id: string | null; engine_version: string; joint: JointTable; report: JointReport };

/** What a check of the hand answer by the joint's solid model needs beside the joint (ADR-0231 amendment 4), in the table's units: a
 * plan's check step holds it as its change. */
export type JointCheckAsk = { adhesive: number; width: number; poisson_load_in: number; poisson_load_out: number; poisson_adhesive: number };
/** The check's report, as `POST /v1/joints/check` answers it: the solid under the hand calculation's assumptions held to the hand
 * answer; the joint as stated on its series of meshes (none where the first did not agree); and the two answers side by side. */
export type JointCheckReport = {
  units: { force: string; stress: string; length: string };
  adhesive: { number: number; name: string | null };
  load: number; load_is: string;
  stated: { width: number; poisson_load_in: number; poisson_load_out: number; poisson_adhesive: number };
  hand_assumptions: { agrees: boolean; agrees_within: number; largest_shear_difference: number; largest_force_difference: number; elements: number };
  solid: null | { settled: boolean; inside_settled: boolean; near_ends_settled: boolean; points_settled: boolean; capped: boolean; words: string[];
    meshes: { elements: number; nodes: number; end_size: number; largest: number; through_adhesive: number; across: number; seconds: number }[];
    values: { name: string; x: number; value: number; on_each_mesh: number[]; settled: boolean; left: number | null; last_step: number }[];
    largest_mean_shear: number; bond_carries_the_load_within: number; along: { x: number; step: number; shear: number; peel: number }[] };
  beside: null | { largest_hand_shear: number; largest_difference_inside: number; largest_difference: number;
    places: { x: number; step: number; at: "start" | "inside" | "end"; hand: number; solid: number; difference: number }[] };
  leaves_out: string;
  /** the finest mesh as a picture's data (`lib/joint-solid.ts` reads it); absent from a report made before it was kept */
  view?: unknown;
};
export type JointCheck = { run_id: string | null; headline: string; report: JointCheckReport };

/** What the check found, as the plan's card says it: the headline's first sentence for a heading, then each thing apart. */
export function jointCheckSaid(check: JointCheck): { heading: string; lines: string[] } {
  const { report } = check;
  const held = report.hand_assumptions, solid = report.solid, beside = report.beside;
  const percent = (share: number) => `${shown(Number((100 * share).toPrecision(2)))} %`; // two figures: a difference, not a result
  if (!held.agrees || !solid || !beside) {
    return { heading: "The model does not agree with the hand answer under its own assumptions", lines: [
      `Largest difference: ${percent(Math.max(held.largest_shear_difference, held.largest_force_difference))}, where ${percent(held.agrees_within)} is allowed.`,
      "So this model is not a check of the hand answer, and its other values are not given."] };
  }
  const which = report.adhesive.name ? `${report.adhesive.name}` : `adhesive ${report.adhesive.number}`;
  const bricks = solid.meshes.map((m) => m.elements.toLocaleString("en-US")).join(", ");
  return { heading: `Checked by a solid model: inside the steps within ${percent(beside.largest_difference_inside)} of the hand answer`, lines: [
    `For ${which}, at ${shown(Math.abs(report.load))} ${unitText(report.units.force)} (${report.load_is}), ${shown(report.stated.width)} ${unitText(report.units.length)} wide.`,
    `First the model itself: under the hand calculation's assumptions it agrees with the hand answer within ${percent(Math.max(held.largest_shear_difference, held.largest_force_difference))}.`,
    `Then the joint as stated, on ${solid.meshes.length} meshes of ${bricks} bricks:`,
    ...solid.words,
    `Side by side, the bond's shear differs from the hand answer by ${percent(beside.largest_difference_inside)} of the largest hand shear at most inside the steps, and by ${percent(beside.largest_difference)} at the steps' ends.`,
    report.leaves_out] };
}

/** The two answers side by side as a table (ADR-0231 amendment 5): each place with the hand answer, the solid's mean shear through the
 * bondline and across the width, and their difference as a share of the largest hand shear. */
export function besideTable(report: JointCheckReport): JointTableShown | null {
  if (!report.beside) return null;
  const stress = unitText(report.units.stress), length = unitText(report.units.length);
  return {
    caption: `The bond's shear stress by hand and by the solid model, at both ends of every step and the points that divide each into four. The difference is a share of the largest hand shear, ${shown(report.beside.largest_hand_shear)} ${stress}; it is what the hand calculation leaves out, not an error of either.`,
    head: [`From the start (${length})`, "Step", `By hand (${stress})`, `Solid model (${stress})`, "Difference"],
    rows: report.beside.places.map((row) => [shown(row.x), row.at === "inside" ? `${row.step}` : `${row.step}, ${row.at}`, shown(row.hand), shown(row.solid),
      `${row.difference > 0 ? "+" : row.difference < 0 ? "−" : ""}${shown(Number((100 * Math.abs(row.difference)).toPrecision(2)))} %`]),
  };
}

/** The meshes the solid was solved on, coarsest first, as a table. */
export function meshesTable(report: JointCheckReport): JointTableShown | null {
  if (!report.solid) return null;
  const length = unitText(report.units.length);
  return {
    caption: "The joint as stated was solved on each of these meshes, every one finer than the one before; a value has settled when the finer meshes no longer move it.",
    head: ["Mesh", "Bricks", "Corners", `Brick length at a step's end (${length})`, "Bricks through the adhesive", "Bricks across the width", "Solved in (s)"],
    rows: report.solid.meshes.map((m, i) => [`${i + 1}`, m.elements.toLocaleString("en-US"), m.nodes.toLocaleString("en-US"), shown(m.end_size, 3), `${m.through_adhesive}`, `${m.across}`, shown(m.seconds, 2)]),
  };
}

/** What the answer is, said before any number (ADR-0184). */
export const JOINT_IS = "Worked by hand on the stepped lap's shear-lag model: the adhesive only shears, evenly through its thickness, and the adherends only stretch, or shear in their plane under a shear load, and through their thickness where their transverse shear moduli are stated. A temperature change, where one is stated, stretches each by its own thermal expansion.";
/** The same for one answer: of a lap whose bending is worked, that it is (amendment 47). */
export const jointIs = (report: JointReport): string => `${JOINT_IS}${bends(report) ? ` This lap bends as it is pulled: its loads are worked again with that bending and the peel it brings, the parts as beams on the adhesive. ${[...(peelSoft(report) ? [peelNotChecked(report)] : []), ...(peelWorked(report) ? [PEEL_IS] : [])].join(" ")} ${runsOnLine(report) ?? ""}`.trimEnd() : asksRunsOn(report) ? ` ${RUNS_ON_ASKED}` : ""}`;
/** What it leaves out, said from the start, because an elastic limit load is easily read as a strength. */
export const JOINT_LEAVES_OUT: readonly string[] = [
  "Peel, and the bending from the offset between the two adherends' load paths",
  "An adhesive that yields, where its plastic strain is not stated or two loads act at once: past its elastic limit that answer no longer holds",
  "An adherend that yields, one whose strength is not stated, and what a laminate carries after its first ply fails",
  "The stress a hole or a cut raises in an adherend",
  "The stress peaks through the bondline's thickness at its ends",
  "Anything that changes across the width",
  "Buckling, of a joint that is pushed",
  "How the adhesive's values change with temperature, and its creep, which lets the stress of a temperature change fade with time",
];
/** The same for one answer: of a lap whose bending is worked, without the bending, and with peel only where nothing is stated to hold it against. */
export const jointLeavesOut = (report: JointReport): string[] => (!bends(report) ? [...JOINT_LEAVES_OUT] : [
  ...(report.adhesives.every((a) => a.bent) ? [] : ["The bending of the overlap with an adhesive it could not be worked for"]), ...(peelChecked(report) ? [] : [...(peelSoft(report) ? [`Peel${softWith(report)}: the adhesive is too soft for it to be worked by hand`] : []), ...(peelUnstated(report) ? ["What peel the adhesive takes: no peel strength is stated"] : [])]), ...JOINT_LEAVES_OUT.slice(1)]);
export const NOT_A_STRENGTH = "The elastic limit load is where the adhesive's shear stress first reaches its strength, in this model. It is not the joint's strength: peel and yielding are not in it.";
/** What a first ply's failure is (amendment 29), said wherever one is the load given. */
export const FIRST_PLY_IS = "This is where the laminate's damage begins. It may carry more after its first ply fails, which is not worked out, and the plies' own stresses from the cure are left out.";
/** What the load a joint is expected to fail at leaves out, said wherever it is (amendment 28). */
export const BREAKS_LEAVE_OUT = "Left out, and each can make the real load lower: the bending of a joint or a patch bonded on one side, peel, and the stress a hole or a cut raises in an adherend.";
/** Said of a joint that is pushed (amendment 45). */
export const BUCKLING_LEFT_OUT = "The joint is pushed, and whether it buckles first is not checked.";
/** The same of a lap worked with its bending (amendment 47). */
const bentLeaveOut = (report: JointReport): string => `Left out, and each can make the real load lower: ${peelChecked(report) ? "" : peelSoft(report) ? `peel${softWith(report)}, as the adhesive is too soft for it to be worked by hand, and ` : "peel, as no peel strength is stated, and "}the stress a hole or a cut raises in either part.`;
export const breaksLeaveOut = (report: JointReport): string => `${report.bent ? bentLeaveOut(report) : BREAKS_LEAVE_OUT}${isPushed(report) ? ` ${BUCKLING_LEFT_OUT}` : ""}`;
export const FAILURE_NOT_A_STRENGTH = "The adhesive first yields at its elastic limit, and fails where its shear strain reaches the most it takes. Neither load is the joint's strength: peel, and an adherend that breaks first, are not in them.";
/** Whether the load stated pushes the joint, or the answer is for one that does. */
export const isPushed = (report: JointReport): boolean => (loadStated(report) ?? 0) < 0 || report.adhesives.some((a) => a.breaks?.direction === "compression");
/** The ways a joint can fail that its answer does not check, in one sentence said right beside a load it is found to carry: never empty (ADR-0184
 * amendment 45), and of a lap worked with its bending what that leaves (amendment 47). `pushed`: the question asks of a push the load stated does not say. */
export function notChecked(report: JointReport, pushed = false): string {
  if (report.bent) return bentNotChecked(report, pushed);
  const open = SIDES.filter((side) => report.adhesives.some((a) => !a.breaks || a.breaks.not_worked || !a.breaks.adherends?.[side].checked));
  const each = [...(report.middle ? ["peel"] : ["bending of the overlap", "peel"]), ...(open.length === 2 ? ["whether either part breaks"] : open.map((side) => `whether ${adherendSaid(report, side)} breaks`)), ...(pushed || isPushed(report) ? ["buckling"] : [])];
  return `Not checked: ${each.length > 1 ? `${each.slice(0, -1).join(", ")} and ${each[each.length - 1]}` : each[0]}. ${each.length > 1 ? "Any of them" : "It"} can make the joint fail at less.${asksRunsOn(report) ? ` ${RUNS_ON_ASKED}` : ""}`;
}
/** Whether the bending of the overlap and its peel are worked, for one of the answer's adhesives at least. */
export const bends = (report: JointReport): boolean => report.adhesives.some((a) => a.bent);
export const peelChecked = (report: JointReport): boolean => report.adhesives.every((a) => a.bending?.peel?.checked);
export const peelSoft = (report: JointReport): boolean => report.adhesives.some((a) => a.bending?.peel?.why === "soft");
/** Of several adhesives, the ones too soft for their peel to be worked, named; nothing where it is every one. */
function softWith(report: JointReport): string {
  const soft = report.adhesives.flatMap((a, i) => (a.bending?.peel?.why === "soft" ? [adhesiveName(a, i)] : []));
  return soft.length && soft.length < report.adhesives.length ? ` with ${soft.join(" and ")}` : "";
}
const peelUnstated = (report: JointReport): boolean => report.adhesives.some((a) => !a.bending?.peel?.checked && a.bending?.peel?.why !== "soft");
const peelWorked = (report: JointReport): boolean => report.adhesives.some((a) => a.bending && a.bending.peel?.why !== "soft");
/** How far each part has to run on alone outside the overlap for the loads with the bending in them to hold, or how far it was said to; null where the
 * bending is not worked. One line, said wherever those loads are (amendment 46). */
export function runsOnLine(report: JointReport): string | null {
  const rows = report.adhesives.flatMap((a) => (a.bent && a.bending?.free_length ? [a.bending.free_length] : []));
  if (!rows.length) return null;
  const of = (side: "load_in" | "load_out") => ({ stated: rows[0][side].stated, length: rows[0][side].length ?? null, at_least: Math.max(...rows.map((r) => r[side].at_least ?? 0)) }); // of several adhesives the one that asks the most
  return runsOnSaid({ load_in: of("load_in"), load_out: of("load_out") }, unitText(report.units.length), (side) => adherendSaid(report, side));
}
export type RunsOn = Record<"load_in" | "load_out", { stated: boolean; length: number | null; at_least: number | null }>;
/** That line, of the lengths themselves; one stated that is not the same in every answer it is said of has none, and is not named. */
export function runsOnSaid(of: RunsOn, unit: string, called: (side: "load_in" | "load_out") => string): string | null {
  const open = SIDES.filter((side) => !of[side].stated && of[side].at_least !== null), said = SIDES.filter((side) => of[side].stated && of[side].length !== null);
  const list = (sides: typeof open) => sides.map((side) => `${shown((of[side].stated ? of[side].length : of[side].at_least)!, 3)} ${unit} for ${called(side)}`).join(" and ");
  return [...(open.length ? [`These loads hold where the part${open.length > 1 ? "s run" : " runs"} on, outside the overlap, at least ${list(open)}. Shorter, the joint can fail at less: state the length and it is worked with that.`] : []),
    ...(said.length ? [`Worked with the length stated outside the overlap: ${list(said)}. The far end is taken as free to turn: at a clamp, the moment in the part there is not checked.`] : [])].join(" ") || null;
}
/** Why a pulled lap of one bond has no loads with its bending in them, for the reasons that leave it a lap that bends. */
export const WHY_NOT_BENT: Partial<Record<string, string>> = { short: "the overlap is too short beside the parts' thickness", unsettled: "the calculation does not settle there",
  free_length: "one part is much stiffer than the other, so how far each runs on outside the overlap has to be stated" };
/** What the peel given is, said wherever one is given or checked (amendment 46). */
export const PEEL_IS = "The peel is for an adhesive whose Poisson's ratio is about 0.42 or less: nearer 0.5 it can be 1.3 to 1.65 times higher. It is read half the adhesive's thickness in from the overlap's end; right at the end, where a thin part meets a much thicker one, it is about 1.35 times that.";
/** Under the headline of a lap whose adhesive is too soft for its peel to be worked. */
export const PEEL_NOT_CHECKED = "The peel is not checked, as the adhesive is too soft for it to be worked by hand, and it may fail the joint first.";
/** The same for one answer: of several adhesives, the ones too soft are named, as the others' peel is worked. */
export function peelNotChecked(report: JointReport): string {
  const some = softWith(report);
  return some ? `The peel${some} is not checked, as that adhesive is too soft for it to be worked by hand, and it may fail the joint first.` : PEEL_NOT_CHECKED;
}
/** Said where the bending is left out for want of how far the parts run on: what to state. */
const RUNS_ON_ASKED = "One part is much stiffer than the other, so how the overlap bends depends on how far each runs on outside it: state both lengths and the bending is worked.";
const asksRunsOn = (report: JointReport): boolean => !report.bent && report.adhesives.some((a) => a.bending?.why === "free_length");
/** The answer with the bending of the overlap in its loads (amendment 47), the engine's own numbers under the names they have of the bond held flat; the
 * report as it is where that is not worked, and an adhesive as it is where its own did not settle. The states at the flat bond's own limits go, as they are not at these. */
export function bentReport(report: JointReport): JointReport {
  if (report.bent || !bends(report)) return report;
  const all = report.adhesives.every((a) => a.bent);
  return { ...report, bent: true, adhesives: report.adhesives.map((a) => (!a.bent ? { ...a, above_lowest: null, failure_above_lowest: undefined } : { ...a, breaks: undefined, ...a.bent, at_limit: null, at_failure: undefined, design: undefined, long_bond: undefined,
    ...(all ? {} : { above_lowest: null, failure_above_lowest: undefined }), at_load: typeof a.bent.past_failure === "number" ? null : a.at_load })) };
}
/** Said under loads with the bending in them: what they would be without it, which is the answer of a lap kept from bending and of most textbooks. */
export function heldFlatLine(report: JointReport): string {
  const each = report.adhesives.map((a, i) => { const least = a.breaks?.first && a.breaks.first !== "adhesive" ? `, and ${whatFirst(a.breaks, report)} at ${loadSaid(report, a.breaks.load!)}` : "";
    return `${report.adhesives.length > 1 ? `${adhesiveName(a, i)}: ` : ""}${[...(a.elastic_limit_load === null ? [] : [`elastic limit ${loadSaid(report, a.elastic_limit_load)}`]), ...(typeof a.failure_load === "number" ? [`adhesive fails at ${loadSaid(report, a.failure_load)}`] : [])].join(", ") || "no limit without the adhesive's shear strength"}${least}`; });
  return `A single lap bends as it is pulled, and that is in these loads. Held flat it would be: ${each.join("; ")}.`;
}
/** Said under an answer of the bond held flat, such as its shear stress: what the bending makes of it. */
export function bendsLine(report: JointReport): string {
  const bent = bentReport(report), stress = unitText(report.units.stress);
  const each = bent.adhesives.map((a, i) => { if (!a.bent) return [`the bending is not worked with ${adhesiveName(a, i)}`];
    const at = a.bending?.at_load;
    const said = [...(at ? [`the largest shear stress is ${shown(at.peak_shear)} ${stress}${at.peel === null ? "" : ` and the largest peel ${shown(at.peel)} ${stress}`} at ${loadSaid(report, at.load)}`] : []),
      ...(a.elastic_limit_load === null ? [] : [`the elastic limit is ${limitSaid(a, bent)}`]), ...(a.breaks?.first ? [`${whatFirst(a.breaks, bent)} at ${expectedSaid(a, bent)}`] : [])];
    return said.length ? [`${report.adhesives.length > 1 ? `with ${adhesiveName(a, i)} ` : ""}${said.length > 1 ? `${said.slice(0, -1).join(", ")} and ${said[said.length - 1]}` : said[0]}`] : []; }).flat();
  return `This is of the bond held flat. A single lap bends as it is pulled${each.length ? `, and with that ${each.join("; ")}` : ", which raises the stress at the bond's ends"}. ${runsOnLine(report) ?? ""}`.trimEnd();
}
function bentNotChecked(report: JointReport, pushed = false): string {
  const open = SIDES.filter((side) => report.adhesives.some((a) => !a.breaks?.adherends?.[side].checked)), stress = unitText(report.units.stress);
  const most = report.adhesives.flatMap((a) => (a.bending?.at_load ? [a.bending.at_load] : [])).sort((x, y) => (y.peel ?? 0) - (x.peel ?? 0))[0];
  const flat = report.adhesives.filter((a) => !a.bent).map((a) => adhesiveName(a, report.adhesives.indexOf(a)));
  const faces = report.adhesives.some((a) => SIDES.some((side) => a.breaks?.adherends?.[side].other_sign_unchecked)), unknown = report.adhesives.some((a) => typeof a.failure_load !== "number");
  const each = [...(flat.length ? [`bending of the overlap with ${flat.join(" and ")}`] : []), ...(peelChecked(report) ? [] : [`peel${peelSoft(report) ? `${softWith(report)}, as the adhesive is too soft for it to be worked by hand` : most && most.peel !== null ? `, which is ${shown(most.peel)} ${stress} at ${loadSaid(report, most.load)}` : ""}`]),
    ...(open.length === 2 ? ["whether either part breaks"] : open.map((side) => `whether ${adherendSaid(report, side)} breaks`)),
    ...(faces ? ["the face of a part that is pushed as it bends, as its strength in compression is not stated"] : [])];
  const push = pushed ? " A push is not worked with the bending, nor whether the joint buckles: state the load as a push for what is." : "";
  if (!each.length) return `The bending of the overlap, its peel, the adhesive${unknown ? " up to its elastic limit" : ""} and both parts are checked; the stress a hole or a cut raises in a part is not.${push}`;
  return `Not checked: ${each.length > 1 ? `${each.slice(0, -1).join("; ")}; and ${each[each.length - 1]}` : each[0]}. ${each.length > 2 ? "Any of them" : each.length > 1 ? "Either" : "It"} can make the joint fail at less.${push}`;
}
/** The same under loads set side by side, one value or one joint against another, where each may leave out something else (amendment 45). */
export const NOT_COMPARED = "Not checked, and any of them can make a joint fail at less: bending of a lap with one bond, peel, a part whose strength is not stated, and buckling where the joint is pushed.";
/** What loads set side by side are of (`loads_of`, amendment 47), as a comparison and joints side by side give it; an answer kept from before has none. */
export type LoadsOf = { loads: "bent" | "flat"; why: string[]; peel: ("checked" | "soft" | "unstated" | null)[] | null; free_length: RunsOn | null };
/** What stands under loads set side by side: what they do not check, that they are of the bond held flat where they are, and how far the parts have to run on. */
export function comparedLeavesOut(of: LoadsOf | null | undefined, unit: string, called: (side: "load_in" | "load_out") => string, adhesive: (k: number) => string): string[] {
  if (!of) return [NOT_COMPARED];
  if (of.loads === "flat") { const why = of.why.map((w) => WHY_NOT_BENT[w]).find((w) => w);
    return [`These are of the bond held flat, at every one alike. A lap with one bond bends as it is pulled and fails at less${why ? `, and that can't be worked here: ${why}` : ""}.`, NOT_COMPARED]; }
  const peel = of.peel ?? [], named = (is: string) => peel.flatMap((p, k) => (p === is ? [k] : [])), who = (ks: number[]) => (ks.length < peel.length ? ` with ${ks.map(adhesive).join(" and ")}` : "");
  const soft = named("soft"), unstated = named("unstated"), least = of.free_length ? runsOnSaid(of.free_length, unit, called) : null;
  const open = [...(soft.length ? [`peel${who(soft)}, as the adhesive is too soft for it to be worked by hand`] : []), ...(unstated.length ? [`peel${who(unstated)}, as no peel strength is stated`] : []), "a part whose strength is not stated"];
  return [`The bending of the overlap is in these loads. Not checked, and any of them can make a joint fail at less: ${open.join("; ")}; and the stress a hole or a cut raises.`, ...(named("checked").length ? [PEEL_IS] : []), ...(least ? [least] : [])];
}
/** The end of a main sentence that gives a load of a lap, or the length or patch chosen for one (amendment 58): what that load is of and what it does not
 * check. `of`: what the loads are of; `flat` where that one is of the bond held flat; `pushed` where the joint is, and there `single` where its overlap bends, which no push is worked with; `adhesive` names each of several. */
export function loadIsOf(of: LoadsOf | null | undefined, { flat = of?.loads === "flat", pushed = false, single = false, adhesive }: { flat?: boolean; pushed?: boolean; single?: boolean; adhesive?: (k: number) => string } = {}): string {
  const peel = of?.loads === "bent" && of.peel?.length ? of.peel : null, open = peel?.flatMap((p, k) => (p === "checked" ? [] : [k])) ?? null;
  const some = open && open.length && open.length < peel!.length && adhesive ? ` with ${open.map(adhesive).join(" and ")}` : "", unchecked = open === null || open.length > 0;
  const left = [...(pushed && single && !flat ? ["bending"] : []), ...(unchecked ? [`peel${some}`] : []), ...(pushed ? ["buckling"] : [])], said = left.length ? `${left.length > 2 ? `${left.slice(0, -1).join(", ")} and ${left[left.length - 1]}` : left.join(" and ")} not checked` : "";
  return flat || said ? `, with ${[...(flat ? ["the bond held flat"] : []), ...(said ? [said] : [])].join(left.length > 1 ? ", and " : " and ")}` : "";
}
/** What the loads of an answer are not, said under them: of the elastic limit alone, or with the load the adhesive fails at beside it. */
/** What the adherends' shear through their thickness leaves uncertain (amendment 23): near the bond's end the stress is above the answer with it. */
export const THROUGH_BOUNDS = "Within about an adherend's thickness of the bond's end the stress is above the answer with the adherends' shear and below the one without it: the largest stress and each limit lie between the two. The one without is the safer limit.";
/** What the stress of a temperature change is (amendment 24). */
export const TEMPERATURE_IS = "The stress from the temperature change and the stress from the load add with their signs, so the change can help at one end of the bond and hurt at the other, and the limit in tension is not the limit in compression. The adhesive keeps the values stated at every temperature.";
export const notAStrength = (report: JointReport): string => (report.adhesives.some((a) => a.breaks?.first) ? breaksLeaveOut(report) : report.bent ? `These are the adhesive's loads, not the joint's strength. ${notChecked(report)}` : `${report.adhesives.some((a) => typeof a.failure_load === "number") ? FAILURE_NOT_A_STRENGTH : NOT_A_STRENGTH}${isPushed(report) ? ` ${BUCKLING_LEFT_OUT}` : ""}`)
  + (report.adhesives.some((a) => a.transverse) ? ` ${withoutLine(report)}` : "")
  + (report.temperature ? " The stress from the temperature change is in every limit here." : "");
/** The limits without the adherends' shear, said wherever a limit worked with it is. */
function withoutLine(report: JointReport): string {
  const said = report.adhesives.flatMap((a, i) => (a.transverse && a.transverse.without.limit !== null ? [`${report.adhesives.length > 1 ? `${adhesiveName(a, i)}'s ` : ""}${loadSaid(report, a.transverse.without.limit)}`] : []));
  return said.length ? `Worked with the adherends' shear through their thickness; without it the elastic limit is ${said.join(", ")}${report.loading === "both" ? ", with the shear load by the same factor" : ""}, and the limit lies between the two.`
    : "Worked with the adherends' shear through their thickness: at the bond's ends the stress is above this.";
}
/** The load stated on the joint, whether or not each adhesive carries it. */
export function loadStated(report: JointReport): number | undefined {
  for (const a of report.adhesives) { if (a.at_load) return a.at_load.load === 0 && report.temperature ? undefined : a.at_load.load; if (typeof a.past_failure === "number") return a.past_failure; }
  return undefined;
}
/** The shear load stated in the joint's plane beside a load along it, where both act (amendment 22). */
const shearStated = (report: JointReport): number | undefined => report.adhesives.find((a) => a.at_load)?.at_load?.shear_load;
/** A load of the joint as it is said, with its unit: the load along the joint, a shear load named as one, or both at once. */
export function loadSaid(report: JointReport, load: number, shear?: number | null): string {
  const unit = unitText(report.units.force), one = `${shown(Math.abs(load))} ${unit}`;
  if (report.loading === "shear") return `${one} of in-plane shear`;
  return report.loading === "both" && typeof shear === "number" ? `${one} along the joint with ${shown(Math.abs(shear))} ${unit} of in-plane shear` : one;
}
/** An adhesive's elastic limit as it is said. */
export const limitSaid = (answer: JointAdhesiveAnswer, report: JointReport): string => loadSaid(report, answer.elastic_limit_load as number, answer.elastic_limit_shear);
/** A state's load as it is said, with the temperature change where there is one (amendment 24), which acts with no load too. */
export const stateLoadSaid = (state: JointState, report: JointReport): string => (!report.temperature ? loadSaid(report, state.load, state.shear_load)
  : state.load === 0 ? "no load, after the temperature change alone" : `${loadSaid(report, state.load, state.shear_load)}${state.load < 0 ? " of compression" : ""} with the temperature change`);
/** A step's end and every other that shares it, in words: "the start of step 1 (0 mm) and the end of step 4 (32 mm)". */
function endsSaid(place: Partial<JointPlaceFirst>, report: JointReport): string {
  const each = [place as JointPlaceFirst, ...(place.also ?? [])].map((p) => `the ${p.end} of step ${p.step} (${positionSaid(p, report)})`);
  return each.length === 1 ? each[0] : `${each.slice(0, -1).join(", ")} and ${each[each.length - 1]}`;
}
/** Where the adhesive yields first, in words. */
export const yieldsFirst = (place: Partial<JointPlaceFirst>, report: JointReport): string => `yields first at ${endsSaid(place, report)}${place.also?.length ? ", at once" : ""}`;
/** The same as a heading: the step's end alone, its position said under it. */
export function endsFirst(place: JointPlaceFirst): string {
  const each = [place, ...(place.also ?? [])].map((p) => `step ${p.step}'s ${p.end}`);
  const said = each.length > 2 ? `${each.length} step boundaries` : each.join(" and ");
  return `${said[0].toUpperCase()}${said.slice(1)} ${each.length > 1 ? "yield" : "yields"} first`;
}
/** Where a state's shear stress is largest, every step's end that reaches it (amendment 22). */
export function largestAt(state: JointState): JointPlaceFirst {
  const most = Math.abs(state.peak_shear.value) * (1 - 1e-9);
  const also = state.stations.filter((s) => (s.fraction === 0 || s.fraction === 1) && Math.abs(s.shear) >= most && Math.abs(s.x - state.peak_shear.x) > 1e-9)
    .map((s) => ({ step: s.step, end: s.fraction === 0 ? "start" as const : "end" as const, x: s.x, ...(s.at === undefined ? {} : { at: s.at }) }));
  return { ...state.peak_shear, ...(also.length ? { also } : {}) };
}
/** A shear strain as it is said: the ratio, to three figures. */
export const strainSaid = (value: number): string => shown(Math.abs(value), 3);

/** An adhesive as the page names it: its own name, or its place in the list. */
export function adhesiveName(answer: { name: string | null }, index: number): string {
  return answer.name?.trim() || `Adhesive ${index + 1}`;
}

/** An adherend as the page names it. */
export function adherendName(report: JointReport, which: "load_in" | "load_out"): string {
  if (report.doubler && !report.adherends[which]?.trim()) return which === "load_in" ? "The part under the doubler" : report.middle ? "The doublers" : "The doubler";
  return report.adherends[which]?.trim() || (report.middle ? (report.middle === which ? "The middle adherend" : "The outer adherends") : which === "load_in" ? "The load-in adherend" : "The load-out adherend");
}
/** What the loads and the stresses of a double lap are of (amendment 34), or null for a single bond. */
export const wholeSaid = (report: Pick<JointReport, "middle" | "doubler">): string | null => (report.middle
  ? report.doubler ? "There is a doubler on each face, so half of it is worked: every load given is the whole joint's, and the shear stress is in each of its two bonds."
    : "It is a double lap, the same on both sides, so half of it is worked: every load given is the whole joint's, and the shear stress is in each of its two bonds." : null);
/** The same as one word before a joint's kind: "double lap". */
/** Its straps, as a load worked out from one strap's counts them. */
export const jointParts = (joint: Pick<JointTable, "middle">): { strap: number } => ({ strap: isDouble(joint) ? 2 : 1 });
export const isDouble = (joint: Pick<JointTable, "middle">): boolean => joint.middle === "load_in" || joint.middle === "load_out";

/** A place's position as the engineer measures it (amendment 12): the engine's `at`, or the distance from the start in an older answer. */
export const positionOf = (place: { x: number; at?: number }): number => place.at ?? place.x;
/** Whether the positions are the engineer's own and not distances from the joint's start. */
export const ownAxis = (report: JointReport): boolean => !!report.axis && (report.axis.from !== "load_in" || report.axis.offset !== 0);
/** A position with its unit, said as the engineer's own where it is: "12 mm", "x = 12 mm as you measure it". */
export function positionSaid(place: { x: number; at?: number }, report: JointReport): string {
  const at = `${shown(positionOf(place))} ${unitText(report.units.length)}`;
  return ownAxis(report) ? `${at} as you measure it` : at;
}
/** The head of a table's column of positions. */
export function positionHead(report: JointReport): string {
  const length = unitText(report.units.length);
  if (!ownAxis(report)) return `From the start (${length})`;
  return `Position as you measure it (${length}), from ${adherendName(report, report.axis!.from).replace(/^(?:The )?/, "the ")}'s full-load end`;
}

/** Where the largest shear stress is, in words: "at the start of step 1 (0 mm)". */
export function peakPlace(peak: JointPeak, report: JointReport): string {
  return `at the ${peak.end} of step ${peak.step} (${positionSaid(peak, report)})`;
}

/** The load the bond passes into the doubler in a state, which is the most the doubler carries (amendment 40): "900 lbf/in"; null for a lap. */
export const takenSaid = (state: JointState | null | undefined, report: JointReport): string | null =>
  (state?.doubler_load ? `${shown(Math.abs(state.doubler_load.load))} ${unitText(report.units.force)}` : null);
/** The doubler as it is named within a sentence, two of them on a double lap: "the doubler", "the two doublers together". */
export const doublerSaid = (report: JointReport): string => (report.middle ? "the two doublers together" : adherendSaid(report, "load_out"));
/** What the bond passes into the doubler with one adhesive, a line for each load it is worked at (amendment 40). */
export function doublerLines(answer: JointAdhesiveAnswer, report: JointReport): string[] {
  if (!report.doubler) return [];
  const into = doublerSaid(report), row = answer.breaks?.adherends?.load_in, sides = (state: JointState) => largestAt(state).also?.some((p) => p.end === "end");
  const out: string[] = [], first = answer.at_load ?? answer.at_limit;
  if (answer.at_load) out.push(`Under ${stateLoadSaid(answer.at_load, report)} the bond passes ${takenSaid(answer.at_load, report)} into ${into}, over its one end, and back out over the other.`);
  if (row?.checked && typeof row.load === "number" && typeof row.doubler_load === "number") out.push(`When ${adherendSaid(report, "load_in")} breaks the bond is passing ${shown(row.doubler_load)} ${unitText(report.units.force)} into ${into}.`);
  if (answer.at_failure) out.push(`The most the bond can pass into ${into} before the adhesive fails is ${takenSaid(answer.at_failure, report)}.`);
  else if (answer.at_limit) out.push(`At the adhesive's elastic limit the bond passes ${takenSaid(answer.at_limit, report)} into ${into}.`);
  if (first && sides(first)) out.push("The shear stress is as large at both ends of the bond, the other way at each.");
  return out;
}

/** An adherend as it is named within a sentence: "the load-in adherend", "the patch". */
export function adherendSaid(report: JointReport, which: "load_in" | "load_out"): string {
  const name = adherendName(report, which), outer = report.middle !== undefined && report.middle !== which;
  if (outer && (!report.adherends[which]?.trim() || /[^s]s$/i.test(name))) return report.adherends[which]?.trim() ? `each of the ${name.replace(/^the\s+/i, "")}` : report.doubler ? "each doubler" : "each outer adherend"; // the two of a double lap
  return /^the\b/i.test(name) ? `the${name.slice(3)}` : `the ${name}`;
}
const sentence = (words: string): string => words.charAt(0).toUpperCase() + words.slice(1);
const SIDES = ["load_in", "load_out"] as const;
/** What fails first, in words: "the patch breaks first", "ply 3 (90°) of the patch fails first", "the adhesive fails first". */
export function whatFirst(breaks: JointBreaks, report: JointReport): string | null {
  if (!breaks.first) return null;
  if (breaks.first === "adhesive") return "the adhesive fails first";
  if (breaks.first === "peel") return "the adhesive peels first";
  const { ply } = breaks.adherends![breaks.first], who = adherendSaid(report, breaks.first);
  return !ply ? `${who} breaks first` : ply.alike ? `${who} (its plies all at ${angleSaid(ply.angle)}) breaks first` : `${plySaid(ply)} of ${who} fails first`;
}
/** That and where: "the patch breaks first, at the end of step 3 (45 mm)". */
export function breaksFirst(breaks: JointBreaks, report: JointReport): string | null {
  const what = whatFirst(breaks, report);
  if (what && report.bent) return breaks.first === "peel" ? `${what}, at the overlap's end` : breaks.first === "adhesive" ? what : `${what}, at its surface where it bends beside the overlap`;
  return !what || breaks.first === "adhesive" || breaks.first === "peel" ? what : `${what}, ${breakPlace(breaks.adherends![breaks.first!], report)}`;
}
const angleSaid = (angle: number): string => `${shown(angle)}°`;
const plySaid = (ply: NonNullable<JointBreak["ply"]>): string => `ply ${ply.number} (${angleSaid(ply.angle)})`;
/** How a ply fails, in words. */
const MODE_WORDS: Record<string, string> = { "longitudinal tension": "in tension along its fibres", "longitudinal compression": "in compression along its fibres",
  "transverse tension": "in tension across its fibres", "transverse compression": "in compression across its fibres", "in-plane shear": "in shear in its plane" };
/** Whether what fails first is one ply of a laminate, and the joint starts to fail there; plies all alike fail together, and the laminate breaks (amendment 29). */
export const firstIsPly = (breaks: JointBreaks | undefined): boolean => Boolean(breaks?.first && breaks.first !== "adhesive" && breaks.first !== "peel" && breaks.adherends![breaks.first].ply && !breaks.adherends![breaks.first].ply!.alike);
/** "fail", or "start failing" where a laminate's first ply goes. */
export const failSaid = (breaks: JointBreaks | undefined): string => (firstIsPly(breaks) ? "start failing" : "fail");
const breakPlace = (row: Pick<JointBreak, "end" | "step" | "x" | "at">, report: JointReport): string =>
  `${row.end === "inside" ? `inside step ${row.step}` : `at the ${row.end} of step ${row.step}`} (${positionSaid({ x: row.x!, at: row.at }, report)})`;
/** The load the joint is expected to fail at with one adhesive, as it is said; null where it is not worked out. */
export const expectedSaid = (answer: JointAdhesiveAnswer, report: JointReport): string | null =>
  (answer.breaks?.first ? `${loadSaid(report, answer.breaks.load as number)}${answer.breaks.direction === "compression" ? " of compression" : ""}` : null);
/** What the bond holds as a part of what an adherend holds by itself (amendment 43): a joint's efficiency, at the adhesive's elastic limit and where it fails. */
export function bondHolds(answer: JointAdhesiveAnswer, report: JointReport, side: "load_in" | "load_out"): string | null {
  const row = answer.breaks?.adherends?.[side], part = row?.bond_holds;
  if (!part || typeof row?.whole !== "number") return null;
  const said = [["limit", "reaches its elastic limit"], ["failure", "fails"]].flatMap(([key, words]) => (typeof part[key as "limit" | "failure"] === "number" ? [`${words} at ${shown(part[key as "limit" | "failure"]! * 100, 3)} %`] : []));
  return said.length ? `The adhesive ${said.join(" and ")} of what ${adherendSaid(report, side)} holds by itself, ${loadSaid(report, row.whole)}` : null;
}
/** What fails first with one adhesive, a sentence each (amendment 28): that, each adherend's own load, the adhesive's, and what is not
 * checked or missing. */
export function breakLines(answer: JointAdhesiveAnswer, report: JointReport): string[] {
  const b = answer.breaks;
  if (!b) return [];
  const bent = report.bent;
  if (b.not_worked) return [b.not_worked === "shear" ? "The adherends' strengths are not checked under a shear load in the joint's plane: they are for a load along it."
    : "The temperature change alone takes the adhesive past its elastic limit, and the load anything breaks at is not worked from there."];
  const stress = unitText(report.units.stress);
  const out: string[] = [], first = breaksFirst(b, report);
  if (first) out.push(`Expected to ${failSaid(b)} at ${expectedSaid(answer, report)}: ${first}.`);
  if (firstIsPly(b)) out.push(FIRST_PLY_IS);
  if (first && b.reserve) out.push(b.reserve.factor >= 1 ? `That is ${shown(b.reserve.factor)} times the load stated.` : `The load stated is past it, by ${shown(Math.abs(b.reserve.above))} ${unitText(report.units.force)}.`);
  const beyond = !b.first && b.missing.some((m) => m === "plastic_strain" || m === "shear_strength");
  if (beyond) {
    out.push(b.missing.includes("shear_strength") ? "No expected failure load: the adhesive's shear strength is not stated, so it is not known whether it fails first."
      : `Where the adhesive is brittle, the joint fails there, at ${limitSaid(answer, report)}. With its plastic shear strain stated, the load past its yield is worked out too.`);
  }
  for (const side of SIDES) {
    const row = b.adherends![side], who = sentence(adherendSaid(report, side));
    if (!row.checked) out.push(row.needs?.length ? `${who} is not checked: its ply's ${row.needs.length === 5 ? "strengths are" : `${row.needs.join(row.needs.length === 2 ? " and " : ", ")} ${row.needs.length === 1 ? "is" : "are"}`} not stated.`
      : `${who} is not checked: its strength in ${b.direction} is not stated.`);
    else if (typeof row.load !== "number") out.push(row.held ? `${who} does not break before the adhesive fails: it would at ${loadSaid(report, row.held.load)}, ${breakPlace(row.held, report)}, if the bond held that far and stayed elastic.`
      : `${who} does not break before the adhesive fails.`);
    else if (row.ply) {
      const [along, across, shear] = row.ply.stress.map((s) => shown(s)), held = beyond ? ", if the bond held that far and stayed elastic" : "";
      out.push(`${who}: ${row.ply.alike ? `its ${angleSaid(row.ply.angle)} plies` : `its first ply, ${plySaid(row.ply)} of the ${row.ply.of} there from the bottom face,`} ${beyond ? "would fail" : `fail${row.ply.alike ? "" : "s"}`} at ${loadSaid(report, row.load)}, ${breakPlace(row, report)}, ${MODE_WORDS[row.ply.mode] ? `${MODE_WORDS[row.ply.mode]} by ${JOINT_CRITERIA[row.criterion!]}` : `by ${JOINT_CRITERIA[row.criterion!]}`}${held}. Its stresses there: ${along} along its fibres, ${across} across them and ${shear} in shear, in ${stress}.`);
    } else if (bent) out.push(`${who} ${beyond ? "would break" : "breaks"} at ${loadSaid(report, row.load)}, where the pull and the bending beside the overlap bring its surface to its strength, ${shown(row.strength!)} ${stress}${beyond ? ", if the adhesive held that far" : ""}.`);
    else out.push(`${who} ${beyond ? "would break" : "breaks"} at ${loadSaid(report, row.load)}, ${breakPlace(row, report)}, where its stress reaches ${shown(Math.abs(row.stress!))} ${stress}${beyond ? ", if the bond held that far and stayed elastic" : ""}.`);
    const holds = bondHolds(answer, report, side);
    if (holds) out.push(`${holds}.`);
    if (row.other_sign_unchecked && bent) out.push(`${who}'s other face is pushed as it bends, and its strength in compression is not stated, so that is not checked.`);
    else if (row.other_sign_unchecked) out.push(`${who} also carries ${(row.stress ?? 0) < 0 ? "tension" : "compression"} at that load, and its strength in ${(row.stress ?? 0) < 0 ? "tension" : "compression"} is not stated, so that is not checked.`);
  }
  if (typeof answer.failure_load === "number") out.push(`The adhesive fails${bent ? " in shear" : ""} at ${loadSaid(report, answer.failure_load)}.`);
  if (b.peel?.checked) out.push(typeof b.peel.load === "number" ? `The peel at the overlap's end reaches its strength, ${shown(b.peel.strength!)} ${stress}, at ${loadSaid(report, b.peel.load)}${answer.bending?.tensile_modulus?.stated === false ? ", worked with three times its shear modulus as its modulus in tension, as none is stated" : ""}.` : typeof answer.failure_load === "number" && (b.peel.up_to === undefined || b.peel.up_to >= answer.failure_load) ? "The peel does not reach its strength before the adhesive fails in shear." : `The peel does not reach its strength at any load it was looked for at${b.peel.up_to === undefined ? "" : `, up to ${loadSaid(report, b.peel.up_to)}`}.`, PEEL_IS);
  return out;
}

/** An adhesive's answer and its report with the bending of the overlap in their loads, where that is worked. */
const bentOne = (answer: JointAdhesiveAnswer, report: JointReport): [JointAdhesiveAnswer, JointReport] => { const i = report.adhesives.indexOf(answer), bent = bentReport(report); return i < 0 ? [answer, report] : [bent.adhesives[i], bent]; };
/** One line for an adhesive's answer: its largest shear stress under the load, where, and its elastic limit load. */
export function adhesiveLine(answer: JointAdhesiveAnswer, report: JointReport): string {
  [answer, report] = bentOne(answer, report);
  const stress = unitText(report.units.stress), force = unitText(report.units.force);
  const parts: string[] = [];
  if (typeof answer.past_failure === "number") parts.push(`fails below the ${loadSaid(report, answer.past_failure)} stated`);
  const bent = report.bent && answer.bending?.at_load;
  if (answer.at_load) parts.push(`largest shear stress ${shown(Math.abs(answer.at_load.peak_shear.value))} ${stress} ${peakPlace(answer.at_load.peak_shear, report)}${bent ? ` held flat, ${shown(bent.peak_shear)} ${stress} as it bends${bent.peel === null ? "" : `, with ${shown(bent.peel)} ${stress} of peel`}` : ""}`);
  const ways = waysSaid(answer, report, "limit"), failing = waysSaid(answer, report, "failure"); // a temperature change gives each way its own limit (amendment 24)
  if (answer.temperature?.past) parts.push("past its elastic limit from the temperature change alone");
  else if (ways) parts.push(`elastic limit ${ways}`);
  else if (answer.elastic_limit_load !== null) parts.push(`elastic limit ${limitSaid(answer, report)}`);
  else parts.push("no elastic limit: its shear strength is not stated");
  if (failing) parts.push(`fails at ${failing}`);
  else if (typeof answer.failure_load === "number") parts.push(`${answer.breaks ? "the adhesive fails" : "fails"} at ${loadSaid(report, answer.failure_load)}`);
  if (answer.breaks?.first) parts.push(`the joint is expected to ${failSaid(answer.breaks)} at ${expectedSaid(answer, report)}, where ${whatFirst(answer.breaks, report)}`);
  const yielded = !(report.bent && answer.bent) && answer.at_load && yieldedLength(answer.at_load); // how far a bond yields as it bends is not in the answer
  if (yielded) parts.push(`yielded over ${shown(yielded)} of its ${shown(report.length)} ${unitText(report.units.length)} at the load stated`);
  return parts.join("; ");
}

/** An adhesive's answer as rows, what each is and its value: the same numbers `adhesiveLine` says in one sentence, for the band under the
 * model (ADR-0227 amendment 2). With the check of this adhesive by its solid model, that model's largest shear beside the hand's. */
export function adhesiveRows(answer: JointAdhesiveAnswer, report: JointReport, check: JointCheck | null = null): { is: string; value: string }[] {
  [answer, report] = bentOne(answer, report);
  const stress = unitText(report.units.stress), rows: { is: string; value: string }[] = [];
  const ways = waysSaid(answer, report, "limit"), failing = waysSaid(answer, report, "failure"), solid = check?.report.solid;
  if (typeof answer.past_failure === "number") rows.push({ is: "The load stated", value: `${loadSaid(report, answer.past_failure)}, past its failure` });
  if (answer.at_load) rows.push({ is: "Largest shear, by hand", value: `${shown(Math.abs(answer.at_load.peak_shear.value))} ${stress}` });
  if (report.bent && answer.bending?.at_load) rows.push({ is: "As the overlap bends", value: `${shown(answer.bending.at_load.peak_shear)} ${stress}` }, ...(answer.bending.at_load.peel === null ? [] : [{ is: "Largest peel", value: `${shown(answer.bending.at_load.peel)} ${stress}` }]));
  if (answer.at_load) rows.push({ is: "Where", value: peakPlace(answer.at_load.peak_shear, report).replace(/^at the /, "") });
  if (solid) rows.push({ is: "Largest shear, 3D model", value: `${shown(solid.largest_mean_shear)} ${stress}` });
  rows.push({ is: "Elastic limit", value: answer.temperature?.past ? "past it from the temperature change alone" : ways || (answer.elastic_limit_load !== null ? limitSaid(answer, report) : "needs its shear strength") });
  if (answer.at_load?.doubler_load) rows.push({ is: "Passed into the doubler", value: takenSaid(answer.at_load, report)! });
  if (failing || typeof answer.failure_load === "number") rows.push({ is: answer.breaks ? "The adhesive fails at" : "Fails at", value: failing || loadSaid(report, answer.failure_load as number) });
  if (answer.breaks?.first) rows.push({ is: `Expected to ${failSaid(answer.breaks)} at`, value: `${expectedSaid(answer, report)}${report.adhesives.length > 1 ? `: ${whatFirst(answer.breaks, report)}` : ""}` }); // of one adhesive the headline says what
  const yielded = !(report.bent && answer.bent) && answer.at_load && yieldedLength(answer.at_load); // how far a bond yields as it bends is not in the answer
  if (yielded) rows.push({ is: "Yielded over", value: `${shown(yielded)} of ${shown(report.length)} ${unitText(report.units.length)}` });
  return rows;
}

/** How much of the bond has yielded in a state, in the joint's unit of length; 0 where none has or the state does not say. */
export const yieldedLength = (state: JointState): number => (state.yielded ?? []).reduce((sum, zone) => sum + zone.length, 0);

/** Whether a load is an adhesive's elastic limit to the digits the page prints: at it, neither under it nor past it, as a repair's card
 * says (ADR-0184 amendment 26). A load given as the rounded limit is a hair over it in the full number. */
export const atLimit = (answer: JointAdhesiveAnswer, load: number): boolean =>
  answer.elastic_limit_load !== null && shown(Math.abs(load)) === shown(Math.abs(answer.elastic_limit_load));

/** The headline: whether the adhesives stay elastic under the load stated, and the lowest elastic limit load, naming its adhesive when
 * there are several; with no load, the lowest elastic limit load alone. */
export function jointHeadline(report: JointReport): string {
  report = bentReport(report);
  if (!report.temperature) return `${headline(report)}${report.bent && peelSoft(report) ? softWith(report) ? `; the peel${softWith(report)} is not checked` : "; its peel is not checked" : ""}`;
  const past = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => a.temperature?.past), several = report.adhesives.length > 1;
  if (past.length) {
    const who = several ? past.map(({ a, i }) => adhesiveName(a, i)).join(" and ") : "the adhesive";
    return `The temperature change alone takes ${who} past ${past.length > 1 ? "their" : "its"} elastic limit`
      + (several ? "" : `: ${shown(Math.abs(past[0].a.temperature!.peak.value))} ${unitText(report.units.stress)} with no load`);
  }
  const ways = several ? null : waysSaid(report.adhesives[0], report, "limit"), failing = several ? null : waysSaid(report.adhesives[0], report, "failure");
  if (loadStated(report) === undefined && ways) return `After the temperature change, the adhesive's elastic limit is ${ways}${failing ? `, and it fails at ${failing}` : ""}`;
  const said = headline(report);
  return `After the temperature change, ${/^(?:The|Every|Both|Shear)\b/.test(said) ? said.charAt(0).toLowerCase() + said.slice(1) : said}`;
}
/** The headline of a joint whose adherends' strengths are stated (amendment 28): the load it is expected to fail at and what fails first,
 * the least of the adhesives' where there are several; null where one of them has no such load. */
function breakHeadline(report: JointReport): string | null {
  const several = report.adhesives.length > 1, applied = loadStated(report);
  if (!report.adhesives.every((a) => a.breaks?.first)) {
    // no expected load, but the load stated is past what an adherend takes: said before whether the bond stays elastic
    const broken = applied === undefined ? undefined : SIDES.find((side) => report.adhesives.some((a) => { const load = a.breaks?.adherends?.[side].load; return typeof load === "number" && load < Math.abs(applied); }));
    return broken ? `${report.middle ? sentence(adherendSaid(report, broken)) : adherendName(report, broken)} is past its ${report.adhesives.some((a) => a.breaks?.adherends?.[broken].ply && !a.breaks!.adherends![broken].ply!.alike) ? "first ply's " : ""}strength at ${loadSaid(report, applied!)}, worked with the bond elastic` : null;
  }
  const low = report.adhesives.map((a, i) => ({ a, i })).reduce((best, next) => (next.a.breaks!.load! < best.a.breaks!.load! ? next : best));
  const left = SIDES.filter((side) => !low.a.breaks!.adherends![side].checked).map((side) => adherendSaid(report, side));
  const said = expectedSaid(low.a, report), first = `${breaksFirst(low.a.breaks!, report)}${left.length ? `; ${left.join(" and ")} is not checked` : ""}`, over = applied !== undefined && Math.abs(applied) > low.a.breaks!.load!;
  const fail = failSaid(low.a.breaks);
  if (over) return `The joint ${fail === "fail" ? "fails" : "starts to fail"} before ${loadSaid(report, applied!)}: ${several ? `with ${adhesiveName(low.a, low.i)} ` : ""}it is expected to ${fail} at ${said}, where ${first}`;
  return `${several ? `The lowest load it is expected to ${fail} at is with ${adhesiveName(low.a, low.i)}, ${said}` : `The joint is expected to ${fail} at ${said}`}: ${first}`;
}
function headline(report: JointReport): string {
  const force = unitText(report.units.force), breaks = breakHeadline(report);
  if (breaks) return breaks;
  const limited = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => a.elastic_limit_load !== null);
  if (!limited.length) return "Shear stress by hand: no adhesive has a shear strength, so no elastic limit is worked out";
  const lowest = limited.reduce((best, next) => (Math.abs(next.a.elastic_limit_load as number) < Math.abs(best.a.elastic_limit_load as number) ? next : best));
  const limit = limitSaid(lowest.a, report);
  const several = report.adhesives.length > 1;
  const name = adhesiveName(lowest.a, lowest.i);
  const applied = loadStated(report);
  const worked = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => typeof a.failure_load === "number"); // to the load they fail at (amendment 21)
  const fails = !several && worked.length ? loadSaid(report, worked[0].a.failure_load as number) : null;
  if (applied === undefined) return several ? `The lowest elastic limit is ${name}'s, ${limit}` : `The adhesive's elastic limit is ${limit}${fails ? `, and it fails at ${fails}` : ""}`;
  const load = loadSaid(report, applied, shearStated(report));
  const failed = worked.filter(({ a }) => typeof a.past_failure === "number");
  if (failed.length) {
    if (!several) return `The adhesive fails before ${load}: it fails at ${fails}, and its elastic limit is ${limit}`;
    const first = failed.reduce((best, next) => ((next.a.failure_load as number) < (best.a.failure_load as number) ? next : best));
    return `${failed.map(({ a, i }) => adhesiveName(a, i)).join(" and ")} ${failed.length === 1 ? "fails" : "fail"} before ${load}: ${failed.length === 1 ? "it" : adhesiveName(first.a, first.i)} fails at ${shown(first.a.failure_load as number)} ${force}`;
  }
  if (report.loading !== "both" && atLimit(lowest.a, applied)) {
    return `${several ? name : "The adhesive"} is at its elastic limit at ${load}${several ? ", the lowest of the joint's" : ""}${fails ? `, and it fails at ${fails}` : ""}`;
  }
  if (Math.abs(applied) <= Math.abs(lowest.a.elastic_limit_load as number)) {
    return several ? `Every adhesive stays elastic at ${load}: the lowest elastic limit is ${name}'s, ${limit}` : `The adhesive stays elastic at ${load}: its elastic limit is ${limit}${fails ? `, and it fails at ${fails}` : ""}`;
  }
  // with several past it, the headline says so: naming only the lowest read as if the others still held (amendment 11)
  const past = limited.filter(({ a }) => Math.abs(applied) > Math.abs(a.elastic_limit_load as number)).length;
  if (several && past > 1) {
    const all = past === report.adhesives.length;
    const who = all ? (past === 2 ? "Both adhesives are" : "Every adhesive is") : `${past} of the ${report.adhesives.length} adhesives are`;
    return `${who} past ${all && past > 2 ? "its" : "their"} elastic limit at ${load}: the lowest limit is ${name}'s, ${limit}`;
  }
  if (fails) return `The adhesive has yielded at ${load} but does not fail in shear: its elastic limit is ${limit}, and it fails at ${fails}`;
  return `${several ? name : "The adhesive"} is past its elastic limit at ${load}: the limit is ${limit}`;
}

/** One adhesive's limit beside the lowest of the joint's, or null where there is nothing to compare or it is the lowest (ADR-0184
 * amendment 11): "11.5 % above Film's (27.6 N/mm more)". Asked by what percentage one adhesive carries more, the number is given. */
export function aboveLowestLine(answer: JointAdhesiveAnswer, report: JointReport): string | null {
  const c = answer.above_lowest;
  if (!c || !(c.above > 0)) return null;
  const lowest = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => a.above_lowest && !(a.above_lowest.above > 0));
  const than = lowest.length === 1 ? `${adhesiveName(lowest[0].a, lowest[0].i)}'s` : "the lowest";
  return `${shown(c.percent)} % above ${than}${report.loading === "both" ? "" : ` (${shown(c.above)} ${unitText(report.units.force)} more)`}`;
}

/** The elastic limit beside the load stated, one sentence, or null with no load or no limit (ADR-0184 amendment 10): asked for the
 * reserve, the margin or by what factor the load is under the limit, the engineer is given the number, not left to divide. */
export function reserveLine(answer: JointAdhesiveAnswer, report: JointReport): string | null {
  const r = answer.reserve;
  if (!r) return null;
  const both = report.loading === "both"; // both loads raised or let down together: the factor and the percentage say it, one load's difference does not
  const times = `${shown(r.factor)} times the load${both ? "s" : ""} stated`;
  if (both) return r.factor >= 1 ? `${times}: a reserve of ${shown(r.percent)} % on both together` : `${times}: both would come down by ${shown(Math.abs(r.percent))} % to sit at it`;
  if (shown(r.factor) === shown(1)) return "the load stated, with no reserve left";
  const by = `${shown(Math.abs(r.above))} ${unitText(report.units.force)}`;
  // past the limit, what the load would come down by to sit at it, as a share of the load (amendment 13)
  return r.factor >= 1 ? `${times}: a reserve of ${shown(r.percent)} %, ${by} above it${NO_FACTOR_SAID.replace(" ", ", ")}` : `${times}: the load is ${by} over it, and would come down by ${shown(Math.abs(r.percent))} % to sit at it`;
}

/** What each load held against the factor of safety is, in words. */
const HELD_BY = { limit: "its elastic limit", failure: "the load the adhesive fails at", breaks: "the load the joint is expected to fail at", design: "the load at the strain asked for" } as const;
export const heldBy = (key: keyof JointSafety, answer?: JointAdhesiveAnswer): string => (key === "breaks" && firstIsPly(answer?.breaks) ? "the load its first ply fails at" : HELD_BY[key]);
/** The load allowed with the factor, as it is said, with its total on a width stated. */
export const allowsSaid = (held: JointHeld, report: JointReport): string => `${loadSaid(report, held.allows, held.allows_shear)}${typeof held.allows_total === "number" && report.total ? ` (${shown(held.allows_total)} ${report.total.unit} on the width)` : ""}`;
export const NO_FACTOR = "No factor of safety is applied.";
const HELD_FIRST = ["breaks", "failure", "limit"] as const;
/** The loads of an adhesive's answer that are held against the factor, the joint's own first; the adhesive's failure is not said twice where it is the joint's. */
export const heldKeys = (answer: JointAdhesiveAnswer): (typeof HELD_FIRST)[number][] => HELD_FIRST.filter((key) => answer.safety?.[key] && !(key === "failure" && answer.safety.breaks && answer.breaks?.first === "adhesive"));
/** What the joint allows with the factor of safety stated, with the margin and whether the load stated keeps it, a sentence for each adhesive; or that no factor is
 * applied (amendment 50). Of a lap that bends, its loads with the bending in them. A load with nothing held against the factor is said not to be. */
export function safetyLines(report: JointReport): string[] {
  report = bentReport(report);
  const { safety } = report;
  if (!safety) return [NO_FACTOR];
  const several = report.adhesives.length > 1, stated = loadStated(report), out = withFactor(safety.factor).trim();
  return report.adhesives.map((a, i) => {
    const who = several ? `${adhesiveName(a, i)}: ` : "", ways = stated === undefined ? a.temperature : undefined, keys = heldKeys(a);
    if (!keys.length) return `${who}${several ? out : sentence(out)} no load is given: there is none here to hold against it.`;
    const pull = ways?.tension?.limit, push = ways?.compression?.limit, unit = unitText(report.units.force);
    if (typeof pull === "number" && typeof push === "number") return `${who}${several ? out : sentence(out)} its elastic limit allows ${shown(pull / safety.factor)} ${unit} in tension and ${shown(push / safety.factor)} ${unit} in compression.`;
    const each = keys.map((key) => { const held = a.safety![key]!, margin = held.margin === undefined ? "" : ` (margin of safety ${shown(held.margin, 3)})`;
      return `${allowsSaid(held, report)} by ${heldBy(key, a)}${held.kept === false && stated !== undefined ? `, so ${loadSaid(report, stated, shearStated(report))} does not keep it` : ""}${margin}`; });
    return `${who}${several ? out : sentence(out)} it allows ${each.join("; ")}.`;
  });
}
/** What stands before the headline where the load stated is carried and the factor of safety on it is not kept: the headline alone would read as if all were well. */
export function factorHeadline(report: JointReport): string | null {
  report = bentReport(report);
  const { safety } = report, stated = loadStated(report);
  if (!safety || stated === undefined) return null;
  const alone = (a: JointAdhesiveAnswer, key: (typeof HELD_FIRST)[number]) => (key === "breaks" ? a.breaks?.reserve : key === "failure" ? a.failure_reserve : a.reserve)?.factor ?? 1;
  const rows = report.adhesives.flatMap((a, i) => heldKeys(a).filter((key) => a.safety![key]!.kept === false).map((key) => ({ a, i, key })));
  const held = (r: (typeof rows)[number]) => Math.abs(r.a.safety![r.key]!.allows), worst = HELD_FIRST.flatMap((key) => rows.filter((r) => r.key === key).sort((x, y) => held(x) - held(y)))[0]; // the lowest of the adhesives
  if (!worst || alone(worst.a, worst.key) < 1 || report.adhesives.some((a) => typeof a.past_failure === "number")) return null;
  return `It does not keep the factor of safety of ${shown(safety.factor)} at ${loadSaid(report, stated, shearStated(report))}${report.adhesives.length > 1 ? ` with ${adhesiveName(worst.a, worst.i)}` : ""}: ${heldBy(worst.key, worst.a)} allows ${loadSaid(report, worst.a.safety![worst.key]!.allows, worst.a.safety![worst.key]!.allows_shear)}`;
}
/** The headline as a page leads with it. */
export const jointLead = (report: JointReport): string => factorHeadline(report) ?? jointHeadline(report);

/** The load the adhesive fails at beside its elastic limit and beside the load stated, one sentence each (amendment 21); none where it is
 * not worked to it. */
export function failureLines(answer: JointAdhesiveAnswer, report: JointReport): string[] {
  if (typeof answer.failure_load !== "number") return [];
  const force = unitText(report.units.force), over = answer.failure_over_limit, reserve = answer.failure_reserve;
  const out = over && answer.elastic_limit_load !== null ? [`That is ${shown(over.factor)} times its elastic limit, ${shown(Math.abs(answer.elastic_limit_load))} ${force}.`] : [];
  if (reserve) out.push(reserve.factor >= 1 ? `It is ${shown(reserve.factor)} times the load stated, ${shown(reserve.above)} ${force} above it.`
    : `The load stated is past it: ${shown(Math.abs(reserve.above))} ${force} over.`);
  if (answer.breaks?.first && answer.breaks.first !== "adhesive") out.push(`The joint is expected to ${failSaid(answer.breaks)} before that, at ${expectedSaid(answer, report)}: ${breaksFirst(answer.breaks, report)}.`);
  return out;
}

/** The lengths of a state's bond that have yielded and what is still elastic, one sentence, or null where none has (amendment 21). */
export function yieldedSaid(state: JointState, report: JointReport): string | null {
  const length = unitText(report.units.length), zones = state.yielded ?? [];
  if (!zones.length) return null;
  const SHOWN = 6; // a joint of many steps yields at many of them: the chart shades every one
  const each = zones.slice(0, SHOWN).map((z) => `from ${shown(z.from_at)} to ${shown(z.to_at)} ${length}${zones.length > 1 ? ` (${shown(z.length)} ${length})` : ""}`);
  const listed = zones.length > SHOWN ? `${each.join(", ")} and at ${zones.length - SHOWN} more places` : each.length > 1 ? `${each.slice(0, -1).join(", ")} and ${each[each.length - 1]}` : each[0];
  const elastic = state.elastic_length ?? 0;
  return `yielded ${listed}; ${elastic > 1e-9 * report.length ? `${shown(elastic)} of the ${shown(report.length)} ${length} is still elastic` : "none of it is still elastic"}`;
}

/** An adhesive's elastic limit, or the load it fails at, each way after a temperature change (amendment 24): "345 N/mm in tension and 172
 * N/mm in compression"; null with no change, or where it has none. */
export function waysSaid(answer: JointAdhesiveAnswer, report: JointReport, which: "limit" | "failure"): string | null {
  const pull = answer.temperature?.tension?.[which], push = answer.temperature?.compression?.[which], unit = unitText(report.units.force);
  return typeof pull === "number" && typeof push === "number" ? `${shown(pull)} ${unit} in tension and ${shown(push)} ${unit} in compression` : null;
}
/** The temperature change as it is said: "a cooling of 140 °C, from 120 to −20 °C". */
export function changeSaid(report: JointReport): string {
  const t = report.temperature!, unit = t.unit === "degF" ? "°F" : "°C";
  return `${t.change < 0 ? "cooling" : "heating"} of ${shown(Math.abs(t.change))} ${unit}${t.cure === undefined || t.service === undefined ? "" : `, from ${shown(t.cure)} to ${shown(t.service)} ${unit}`}`;
}
const signed = (value: number): string => `${value > 0 ? "+" : ""}${shown(value)}`;
/** What a temperature change does to one adhesive, a sentence each (amendment 24): the stress it leaves with no load, what it and the load
 * give at the bond's two ends, and each way's limits beside those without it. */
export function temperatureLines(answer: JointAdhesiveAnswer, report: JointReport): string[] {
  const t = answer.temperature;
  if (!t) return [];
  const stress = unitText(report.units.stress), force = unitText(report.units.force), pull = t.tension, push = t.compression;
  const change = changeSaid(report), alone = `The ${change}${change.includes(",") ? "," : ""} puts ${shown(Math.abs(t.peak.value))} ${stress} in the adhesive with no load, at ${endsSaid(t.peak, report)}.`;
  const ends = loadStated(report) === undefined ? [] : [t.boundaries[0], t.boundaries[t.boundaries.length - 1]]
    .map((b) => `At ${endsSaid(b, report)}: ${signed(b.temperature)} ${stress} from the change and ${signed(b.load)} ${stress} from the load, ${signed(b.shear)} ${stress} together.`);
  if (t.past) return [alone, ...ends, "That is past its elastic limit before any load, so no limit and no load it fails at is worked out."];
  const ways = waysSaid(answer, report, "limit"), failing = waysSaid(answer, report, "failure"), without = t.without;
  return [alone, ...ends, ...(ways ? [`Its elastic limit is ${ways}; without the change it is ${shown(without.limit!)} ${force} either way.`,
    endsSaid(pull!, report) === endsSaid(push!, report) ? `Either way it ${yieldsFirst(pull!, report)}.` : `In tension it ${yieldsFirst(pull!, report)}; in compression it ${yieldsFirst(push!, report)}.`] : []),
    ...(failing ? [`It fails at ${failing}; without the change, at ${shown(without.failure!)} ${force}.`] : [])];
}
/** The stress at every step boundary from the change, from the load and from both, a table for each adhesive (amendment 24). */
export function temperatureTable(answer: JointAdhesiveAnswer, index: number, report: JointReport): JointTableShown | null {
  const t = answer.temperature, stress = unitText(report.units.stress), loaded = loadStated(report) !== undefined;
  if (!t) return null;
  return {
    caption: `${adhesiveName(answer, index)}'s shear stress at the steps' boundaries, from the temperature change${loaded ? ", from the load stated and from both" : " alone"}. Its sign is the way it shears.`,
    head: [positionHead(report), "Boundary", `From the change (${stress})`, ...(loaded ? [`From the load (${stress})`, `Both (${stress})`] : [])],
    rows: t.boundaries.map((b, k) => [shown(positionOf(b)), boundaryName(k, t.boundaries.length - 1), ...[b.temperature, ...(loaded ? [b.load, b.shear] : [])].map((v) => shown(v))]),
  };
}

const shareSaid = (share: number): string => (Math.abs(share - 1 / 3) < 1e-3 ? "a third" : Math.abs(share - 1 / 4) < 1e-9 ? "a quarter" : `${shown(share)}`);
/** The shear parameter by name (ADR-0238 amendment 4): how many times λ falls when the adherends shear too, with the share worked and with the other. */
function parameterLine(t: JointTransverse): string[] {
  const own = t.with.parameter, other = t.other.parameter;
  if (!own?.length || !other?.length) return [];
  const each = (values: number[]) => (values.every((v) => Math.abs(v - values[0]) < 1e-9 * v) ? shown(values[0]) : values.map((v, k) => `${shown(v)} in step ${k + 1}`).join(", "));
  return [`The shear parameter α = √(1 + (Ga/ta) · share · (t₁/G₁ + t₂/G₂)) is ${each(own)} with ${shareSaid(t.share)} of each thickness and ${each(other)} with ${shareSaid(t.other.share!)}: λ is that many times smaller than without that shear.`];
}
/** What the adherends' shear through their thickness changes for one adhesive, a sentence each (amendment 23). */
export function transverseLines(answer: JointAdhesiveAnswer, report: JointReport): string[] {
  const t = answer.transverse;
  if (!t) return [];
  const stress = unitText(report.units.stress);
  const said = (w: Worked & { over_average: number | null }) => [...(w.peak === null ? [] : [`largest shear stress ${shown(w.peak)} ${stress}`]), ...(w.over_average === null ? [] : [`${shown(w.over_average)} times the average`]),
    ...(w.limit === null ? [] : [`elastic limit ${loadSaid(report, w.limit)}`]), ...(typeof w.failure === "number" ? [`fails at ${loadSaid(report, w.failure)}`] : [])].join(", ");
  return [`With it, ${shareSaid(t.share)} of each thickness shearing with the bond: ${said(t.with)}.`, `Without it: ${said(t.without)}.`,
    ...(t.with.ratio === null ? [] : [`The largest stress with it is ${shown(t.with.ratio)} times the one without${lowerSaid(t)}.`]), `With ${shareSaid(t.other.share!)} of each thickness instead, as some texts take: ${said(t.other)}.`, ...parameterLine(t)];
}
/** ", 52.1 % lower", of the largest stress with the adherends' shear beside the one without; nothing where it is not lower. */
export const lowerSaid = (t: JointTransverse): string => (typeof t.with.lower === "number" && t.with.lower > 0 ? `, ${shown(t.with.lower, 3)} % lower` : "");
/** One bondline thickness of the range, in words. */
export function thicknessLine(row: JointThickness, report: JointReport): string {
  const parts = [...(row.peak === null ? [] : [`largest shear stress ${shown(row.peak)} ${unitText(report.units.stress)}`]), ...(row.limit === null ? [] : [`elastic limit ${loadSaid(report, row.limit)}`]),
    ...(typeof row.failure === "number" ? [`fails at ${loadSaid(report, row.failure)}`] : []), ...(typeof row.ratio === "number" ? [`stress ${shown(row.ratio)} times that without the adherends' shear${typeof row.other?.ratio === "number" ? ` (${shown(row.other.ratio)} with ${shareSaid(row.other.share)} of each thickness)` : ""}`] : [])];
  return `At ${shown(row.thickness)} ${unitText(report.units.length)}: ${parts.join(", ")}`;
}
/** The rows of a range said in words: its two ends and three between, of the many the chart draws. */
export const thicknessesSaid = (rows: JointThickness[]): JointThickness[] => (rows.length <= 5 ? rows : [0, 1, 2, 3, 4].map((k) => rows[Math.round((k * (rows.length - 1)) / 4)]));

/** What the two loads' elastic limits are not (amendment 22). */
export const COMBINED_IS = "The adhesive yields where its two shear stresses together reach its shear strength, by von Mises' rule. Past that, the two loads at once are not worked, and none of these is the joint's strength.";

/** What only `combinedLines` says: a load held while the other is raised, which no other answer works. */
export const HELD_SAID = /\bheld \(\S+ of its own limit\)/;
/** How the load along the joint and the shear load in its plane limit each other for one adhesive, a sentence each (amendment 22): each
 * alone, one with the other held, and both raised together, each with the end that yields first. */
export function combinedLines(answer: JointAdhesiveAnswer, report: JointReport): string[] {
  const both = answer.interaction;
  if (!both) return [];
  const unit = unitText(report.units.force), said = (value: number) => `${shown(Math.abs(value))} ${unit}`;
  const name = (which: "load" | "shear") => (which === "load" ? "along the joint" : "of in-plane shear");
  // the end that yields first is said once where every limit has the same one
  const places = [both.alone.shear, both.alone.load, ...both.held.filter((row) => row.limit !== null), ...(report.loading === "both" && answer.at_limit ? [largestAt(answer.at_limit)] : [])].map((row) => yieldsFirst(row, report));
  const one = places.every((place) => place === places[0]), first = (row: Partial<JointPlaceFirst>) => (one ? "" : `; it ${yieldsFirst(row, report)}`);
  const out = (["shear", "load"] as const).map((which) => `${which === "shear" ? "In-plane shear alone" : "Load along the joint alone"}: ${said(both.alone[which].limit)}${first(both.alone[which])}.`);
  for (const row of both.held) {
    const other = row.held === "load" ? "shear" : "load";
    const held = `With ${said(row.value)} ${name(row.held)} held (${shown(row.share)} of its own limit)`;
    out.push(row.limit === null ? `${held}: nothing is left, since that is past its own limit, ${said(both.alone[row.held].limit)}.`
      : `${held}: ${said(row.limit)} ${name(other)}${first(row)}.`);
  }
  if (report.loading === "both" && answer.reserve && answer.at_limit) out.push(`Both raised together: ${shown(answer.reserve.factor)} times the loads stated, ${limitSaid(answer, report)}${first(largestAt(answer.at_limit))}.`);
  if (one) out.push(`Each time it ${places[0]}.`);
  return out;
}

/** The largest shear stress under the two loads stated, with each load's own part of it, which act at right angles in the bond. */
export function combinedStress(answer: JointAdhesiveAnswer, report: JointReport): { lead: string; parts: string } | null {
  const state = answer.at_load, stress = unitText(report.units.stress);
  if (report.loading !== "both" || !state) return null;
  const most = (key: "along" | "across") => Math.max(...state.stations.map((s) => Math.abs(s[key] ?? 0)));
  return { lead: `The largest shear stress is ${shown(Math.abs(state.peak_shear.value))} ${stress} with both loads on`,
    parts: `The load along the joint alone gives at most ${shown(most("along"))} ${stress}, and the in-plane shear alone ${shown(most("across"))} ${stress}. The two act at right angles, so they add as the sides of a right angle do.` };
}

/** The loads as totals on the width stated, one line, or null with no width (ADR-0184 amendment 9): an engineer who gave the pull as a
 * force on a width reads the answer the same way, "On the 30 mm width: 4,500 N applied; the elastic limit is 9,120 N". */
export function jointTotals(report: JointReport): string | null {
  report = bentReport(report);
  if (report.width === undefined || report.width === null || !report.total) return null;
  const unit = report.total.unit;
  const said = (value: number) => `${shown(Math.abs(value))} ${unit}`;
  const limited = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => typeof a.elastic_limit_total === "number");
  const limits = !limited.length ? "" : report.adhesives.length === 1 ? `; the elastic limit is ${said(limited[0].a.elastic_limit_total as number)}`
    : `; elastic limits: ${limited.map(({ a, i }) => `${adhesiveName(a, i)} ${said(a.elastic_limit_total as number)}`).join(", ")}`;
  const failing = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => typeof a.failure_total === "number");
  const failures = !failing.length ? "" : report.adhesives.length === 1 ? `, and ${failing[0].a.breaks ? "the adhesive" : "it"} fails at ${said(failing[0].a.failure_total as number)}`
    : `; fails at: ${failing.map(({ a, i }) => `${adhesiveName(a, i)} ${said(a.failure_total as number)}`).join(", ")}`;
  const breaking = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => typeof a.breaks?.total === "number");
  const expected = !breaking.length ? "" : report.adhesives.length === 1 ? `; the joint is expected to ${failSaid(breaking[0].a.breaks)} at ${said(breaking[0].a.breaks!.total as number)}`
    : `; the joint is expected to fail at: ${breaking.map(({ a, i }) => `${adhesiveName(a, i)} ${said(a.breaks!.total as number)}`).join(", ")}`;
  return `On the ${shown(report.width)} ${unitText(report.units.length)} width: ${said(report.total.load)} applied${limits}${failures}${expected}`;
}

/** Which load the result is shown at: the load stated, each adhesive's own elastic limit load, the load each fails at (amendment 21), or the one that
 * brings it to the shear strain asked for (ADR-0238). */
export type JointBasis = "load" | "limit" | "failure" | "design";

/** The state an adhesive is shown in: under the load stated, at its own elastic limit load, at the load it fails at, or at the strain asked for. */
export const stateOf = (answer: JointAdhesiveAnswer, basis: JointBasis): JointState | null =>
  (basis === "load" ? answer.at_load : basis === "limit" ? answer.at_limit : basis === "design" ? answer.design?.state ?? null : answer.at_failure ?? null);

/** A table of the answer as the page shows it under Details: its caption, its column heads and its rows, every cell in words. With
 * `groups`, the heads after the leading ones sit under a row of group heads, each over `span` columns, so a wide table stays narrow. */
export type JointTableShown = { caption: string; head: string[]; rows: string[][]; groups?: { label: string; span: number }[] };

/** Each adhesive the page can show at this basis, with its place in the list. */
function shownStates(report: JointReport, basis: JointBasis): { a: JointAdhesiveAnswer; i: number; state: JointState }[] {
  return report.adhesives.map((a, i) => ({ a, i, state: stateOf(a, basis) })).filter((s): s is { a: JointAdhesiveAnswer; i: number; state: JointState } => s.state !== null);
}

/** Which load a table is at, in words. */
export function basisWords(basis: JointBasis, several: boolean, first: string, report?: JointReport): string {
  if (basis === "load" && report?.temperature) return `${loadStated(report) === undefined ? "after the temperature change alone" : "under the load stated and the temperature change"}${several ? ", with each adhesive" : ""}`;
  if (basis === "load") return several ? "under the load stated, with each adhesive" : "under the load stated";
  if (basis === "failure") return several ? "each adhesive at the load it fails at" : `at the load ${first} fails at`;
  if (basis === "design") return several ? "each adhesive at the shear strain asked for" : `at the load that brings ${first} to the shear strain asked for`;
  return several ? "each adhesive at its own elastic limit load" : `at ${first}'s elastic limit load`;
}

/** A step boundary in words: the joint's start, between two steps, or its far end. */
export function boundaryName(k: number, steps: number): string {
  if (k === 0) return "Start of step 1";
  if (k >= steps) return `End of step ${steps}`;
  return `Between steps ${k} and ${k + 1}`;
}

/** Each adherend's force per unit width at every step boundary, for every adhesive shown (ADR-0184 amendment 5): with several, each
 * adherend heads its group and each adhesive a column under it, so the same adherend's forces stand side by side. The adherends' forces
 * add up to the load at every boundary. */
export function forcesTable(report: JointReport, basis: JointBasis, kind: "force" | "shear" = "force"): JointTableShown | null {
  const states = shownStates(report, basis);
  if (!states.length || (kind === "shear" && report.loading !== "both")) return null; // the shear load beside the force, where both act
  const several = states.length > 1;
  const force = unitText(report.units.force);
  const boundaries = states[0].state.boundaries;
  const sides = ["load_in", "load_out"] as const;
  const named = (which: (typeof sides)[number]) => `${adherendName(report, which)} (${force})`;
  return {
    caption: `Each adherend's ${kind === "shear" || report.loading === "shear" ? "in-plane shear load" : "force"} per unit width at the steps' boundaries, ${basisWords(basis, several, adhesiveName(states[0].a, states[0].i), report)}.`,
    head: [positionHead(report), "Boundary", ...(several ? sides.flatMap(() => states.map((s) => adhesiveName(s.a, s.i))) : sides.map(named))],
    rows: boundaries.map((b, k) => [shown(positionOf(b)), boundaryName(k, boundaries.length - 1),
      ...sides.flatMap((which) => states.map((s) => shown(s.state.boundaries[k]?.[`${which}_${kind}`])))]),
    ...(several ? { groups: sides.map((which) => ({ label: named(which), span: states.length })) } : {}),
  };
}

/** The load each step's adhesive passes from the load-in adherend to the load-out one, per unit width, a column for each adhesive
 * shown (ADR-0184 amendment 5); each column adds up to its load. None when an answer does not report it. */
export function stepLoadsTable(report: JointReport, basis: JointBasis): JointTableShown | null {
  const states = shownStates(report, basis);
  if (!states.length || states.some((s) => !s.state.step_loads?.length)) return null;
  const several = states.length > 1;
  const force = unitText(report.units.force);
  const loads = states[0].state.step_loads as JointStepLoad[];
  return {
    caption: `The load each step passes from ${adherendName(report, "load_in").replace(/^The /, "the ")} to ${adherendName(report, "load_out").replace(/^The /, "the ")}, per unit width, ${basisWords(basis, several, adhesiveName(states[0].a, states[0].i), report)}.`,
    head: ["Step", ...states.map((s) => (several ? `${adhesiveName(s.a, s.i)} (${force})` : `Load passed (${force})`))],
    rows: loads.map((l, k) => [String(l.step), ...states.map((s) => shown(s.state.step_loads?.[k]?.load))]),
  };
}
