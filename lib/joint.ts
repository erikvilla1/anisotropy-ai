/** A bonded joint (ADR-0184): two adherends bonded along a stepped lap, stated as the engine's table and worked by hand on the stepped
 * lap's shear-lag model (ADR-0130). This module holds the table the page edits, the answer's shape and the words the page shows; every
 * number in an answer is the engine's (ADR-0001). */

import example from "./joint-example.json";
import { REPAIR_UNIT_LABELS, REPAIR_UNIT_WORDS, shown, unitText } from "./repair";

export type JointUnits = "mm-MPa" | "SI" | "US" | "psi";
export const JOINT_UNITS: readonly JointUnits[] = ["mm-MPa", "SI", "US", "psi"];
export const JOINT_UNIT_LABELS = REPAIR_UNIT_LABELS;
export const JOINT_UNIT_WORDS = REPAIR_UNIT_WORDS;

/** The joint's table as the engine reads it (`anisotropy_engine.joint`): a value the engineer has emptied is left out, and the engine
 * says what is missing. */
/** An adherend: its modulus along the load, or its plies (ADR-0184 amendment 6): a layup, bottom face first, and a ply material by the
 * library (with its ply thickness if wanted) or typed in full; with plies the modulus may be left out. */
export type JointAdherend = {
  modulus?: number; name?: string; layup?: number[]; library?: string; dataset?: string; ply_thickness?: number;
  E1?: number; E2?: number; G12?: number; nu12?: number; F1t?: number; F1c?: number; F2t?: number; F2c?: number; F6?: number;
};
export type JointStep = { length?: number; load_in_thickness?: number; load_out_thickness?: number; load_in_modulus?: number; load_out_modulus?: number;
  /** the plies a step holds where its adherend is not the whole layup (amendment 6) */
  load_in_layup?: number[]; load_out_layup?: number[] };
export type JointAdhesive = { shear_modulus?: number; thickness?: number; shear_strength?: number; name?: string };
export type JointTable = {
  units: JointUnits;
  adherends: { load_in: JointAdherend; load_out: JointAdherend };
  steps: JointStep[];
  adhesives: JointAdhesive[];
  applied?: { load?: number };
  /** `at`: places reported besides the stations (ADR-0184 amendment 4), each a step and how far along it, or a distance from the joint's
   * start in the table's length unit or the unit it names. The page asks for one only to answer a question, never in the table it keeps. */
  stations?: { divisions?: number; at?: JointPlace[] };
  /** how the adherends' plies are checked (amendment 6): maximum stress unless stated; Tsai-Wu needs f12* */
  check?: { criterion?: JointCriterion; f12_star?: number };
};
export const JOINT_CRITERIA = ["max_stress", "tsai_hill", "tsai_wu"] as const;
export type JointCriterion = (typeof JOINT_CRITERIA)[number] | "max_strain";
export const CRITERION_WORDS: Record<JointCriterion, string> = { max_stress: "maximum stress", max_strain: "maximum strain", tsai_hill: "Tsai-Hill", tsai_wu: "Tsai-Wu" };
export type JointPlace = { step: number; fraction: number } | { x: number; unit?: string };
export type JointValue = number | string;
/** What a path of the table may hold: a value, or a layup's angles. */
export type JointHeld = JointValue | number[];

/** The joint this page keeps: its name, which the engine never reads, and its table. */
export type KeptJoint = { title: string; joint: JointTable };

export const MAX_STEPS = 50;
export const MAX_ADHESIVES = 8;
export const MAX_DIVISIONS = 20;

/** The joint a new page opens with: two laminates spliced end to end over four steps with one film adhesive. Our own, in mm-MPa
 * (`lib/joint-example.json`, which scripts/joint-fixtures.py answers for the page's tests). */
export const EXAMPLE_JOINT: JointTable = example as JointTable;

export const JOINT_STORAGE_KEY = "anisotropy.joint.v1";

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);

/** The joint a browser kept, or null when it holds none or something else. */
export function readKeptJoint(text: string | null): KeptJoint | null {
  if (!text) return null;
  try {
    const value: unknown = JSON.parse(text);
    if (!isObject(value) || !isObject(value.joint)) return null;
    const joint = value.joint;
    if (!JOINT_UNITS.includes(joint.units as JointUnits) || !isObject(joint.adherends) || !isObject(joint.adherends.load_in) || !isObject(joint.adherends.load_out)
      || !Array.isArray(joint.steps) || !joint.steps.every(isObject) || !Array.isArray(joint.adhesives) || !joint.adhesives.every(isObject)) return null;
    return { title: typeof value.title === "string" ? value.title : "", joint: joint as unknown as JointTable };
  } catch {
    return null;
  }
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

/** A layup at a path of the table ("adherends.load_in.layup", "steps.1.load_in_layup"), or undefined. */
export function layupAt(joint: JointTable, path: string): number[] | undefined {
  let here: unknown = joint;
  for (const key of path.split(".")) {
    if (Array.isArray(here)) here = here[Number(key)];
    else if (isObject(here)) here = here[key];
    else return undefined;
  }
  return Array.isArray(here) && here.every((a) => typeof a === "number") ? here as number[] : undefined;
}

/** A layup typed as angles, bottom face first: "0, 45, -45, 90", "0/45/-45/90" or "[0/±45/90]" (±45 is 45 then -45); null when it does not
 * read. A trailing "s" mirrors it: "[0/45/-45/90]s" is the eight plies. */
export function readLayup(text: string): number[] | null {
  const trimmed = text.trim().replace(/−/g, "-");
  const mirrored = /\]\s*s$/i.test(trimmed);
  const body = trimmed.replace(/^\[/, "").replace(/\]\s*s?$/i, "");
  const parts = body.split(/[\s,/]+/).filter(Boolean);
  if (!parts.length) return null;
  const angles: number[] = [];
  for (const part of parts) {
    const pm = /^(?:±|\+-|\+\/-)(\d+(?:\.\d+)?)$/.exec(part);
    if (pm) { angles.push(Number(pm[1]), -Number(pm[1])); continue; }
    if (!/^-?\d+(?:\.\d+)?$/.test(part)) return null;
    const angle = Number(part);
    if (Math.abs(angle) > 90) return null;
    angles.push(angle);
  }
  return mirrored ? [...angles, ...[...angles].reverse()] : angles;
}

/** A layup as the page shows it: the angles, bottom face first, with a minus sign. */
export const layupText = (angles: number[] | undefined): string => (angles ?? []).map((a) => String(a).replace("-", "−")).join(", ");

/** Whether an adherend is stated by its plies (amendment 6). */
export const hasPlies = (joint: JointTable, side: "load_in" | "load_out"): boolean => Array.isArray(joint.adherends[side]?.layup);

/** The table with one value set, or left out when `value` is undefined; the load and the stations, emptied, leave their table out. */
export function withValue(joint: JointTable, path: string, value: JointHeld | undefined): JointTable {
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
  for (const table of ["applied", "stations", "check"] as const) {
    const held = next[table];
    if (held && Object.keys(held).length === 0) delete next[table];
  }
  return next;
}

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

export type JointPeak = { value: number; step: number; end: "start" | "end"; x: number };
export type JointStation = { x: number; step: number; fraction: number; shear: number };
export type JointBoundary = { x: number; load_in_force: number; load_out_force: number };
/** A place asked for, answered (amendment 4): where it is, the shear stress there and each adherend's force there. */
export type JointPlaceAnswer = { x: number; step: number; fraction: number; shear: number; load_in_force: number; load_out_force: number };
/** The load a step's adhesive passes from the load-in adherend to the load-out one (amendment 4). */
export type JointStepLoad = { step: number; load: number };
export type JointState = { load: number; peak_shear: JointPeak; stations: JointStation[]; boundaries: JointBoundary[]; curve: { x: number; shear: number }[];
  step_loads?: JointStepLoad[]; places?: JointPlaceAnswer[] };
/** One step's plies of one adherend, checked (amendment 6): the ply nearest a strength over the step's two ends, the adherend's force
 * there, the ply's place in the step's layup (from 1, bottom face first) and its stresses, its strength ratio on the load stated (or
 * one unit of load) and the load it reaches its strength at. */
export type JointPlyRow = { step: number; adherend: "load_in" | "load_out"; end: "start" | "end"; x: number; force: number; ply: number; plies: number;
  angle: number; mode: string | null; strength_ratio: number; load: number; stress: [number, number, number] };
export type JointPlies = { criterion: JointCriterion; f12_star: number | null; under: "load" | "unit"; steps: JointPlyRow[];
  first: (JointPlyRow & { name: string | null; material: string }) | null };
export type JointAdhesiveAnswer = { name: string | null; at_load: JointState | null; elastic_limit_load: number | null; at_limit: JointState | null;
  /** the adherends' plies checked, null when no adherend is stated by its plies (amendment 6) */
  plies?: JointPlies | null };
export type JointReport = {
  units: { force: string; stress: string; length: string; modulus: string };
  adherends: { load_in: string | null; load_out: string | null };
  length: number;
  divisions: number;
  adhesives: JointAdhesiveAnswer[];
};
export type JointAnswer = { run_id: string | null; engine_version: string; joint: JointTable; report: JointReport };

/** What the answer is, said before any number (ADR-0184). */
export const JOINT_IS = "Worked by hand on the stepped lap's shear-lag model: the adhesive only shears, evenly through its thickness, and the adherends only stretch.";
/** What it leaves out, said from the start, because an elastic limit load is easily read as a strength. */
export const JOINT_LEAVES_OUT: readonly string[] = [
  "Peel, and the bending from the offset between the two adherends' load paths",
  "An adhesive that yields: past its elastic limit the answer no longer holds",
  "The stress peaks through the bondline's thickness at its ends",
  "Anything that changes across the width",
];
export const NOT_A_STRENGTH = "The elastic limit load is where the adhesive's shear stress first reaches its strength, in this model. It is not the joint's strength: peel and yielding are not in it.";

/** An adhesive as the page names it: its own name, or its place in the list. */
export function adhesiveName(answer: { name: string | null }, index: number): string {
  return answer.name?.trim() || `Adhesive ${index + 1}`;
}

/** An adherend as the page names it. */
export function adherendName(report: JointReport, which: "load_in" | "load_out"): string {
  return report.adherends[which]?.trim() || (which === "load_in" ? "The load-in adherend" : "The load-out adherend");
}

/** Where the largest shear stress is, in words: "at the start of step 1 (0 mm)". */
export function peakPlace(peak: JointPeak, report: JointReport): string {
  return `at the ${peak.end} of step ${peak.step} (${shown(peak.x)} ${unitText(report.units.length)})`;
}

/** One line for an adhesive's answer: its largest shear stress under the load, where, and its elastic limit load. */
export function adhesiveLine(answer: JointAdhesiveAnswer, report: JointReport): string {
  const stress = unitText(report.units.stress), force = unitText(report.units.force);
  const parts: string[] = [];
  if (answer.at_load) parts.push(`largest shear stress ${shown(Math.abs(answer.at_load.peak_shear.value))} ${stress} ${peakPlace(answer.at_load.peak_shear, report)}`);
  if (answer.elastic_limit_load !== null) parts.push(`elastic limit ${shown(Math.abs(answer.elastic_limit_load))} ${force}`);
  else parts.push("no elastic limit: its shear strength is not stated");
  return parts.join("; ");
}

/** The headline: whether the adhesives stay elastic under the load stated, and the lowest elastic limit load, naming its adhesive when
 * there are several; with no load, the lowest elastic limit load alone. */
export function jointHeadline(report: JointReport): string {
  const force = unitText(report.units.force);
  const limited = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => a.elastic_limit_load !== null);
  if (!limited.length) return "Shear stress by hand: no adhesive has a shear strength, so no elastic limit is worked out";
  const lowest = limited.reduce((best, next) => (Math.abs(next.a.elastic_limit_load as number) < Math.abs(best.a.elastic_limit_load as number) ? next : best));
  const limit = `${shown(Math.abs(lowest.a.elastic_limit_load as number))} ${force}`;
  const several = report.adhesives.length > 1;
  const name = adhesiveName(lowest.a, lowest.i);
  const applied = report.adhesives[0].at_load?.load;
  if (applied === undefined) return several ? `The lowest elastic limit is ${name}'s, ${limit}` : `The adhesive's elastic limit is ${limit}`;
  const load = `${shown(Math.abs(applied))} ${force}`;
  if (Math.abs(applied) <= Math.abs(lowest.a.elastic_limit_load as number)) {
    return several ? `Every adhesive stays elastic at ${load}: the lowest elastic limit is ${name}'s, ${limit}` : `The adhesive stays elastic at ${load}: its elastic limit is ${limit}`;
  }
  return `${several ? name : "The adhesive"} is past its elastic limit at ${load}: the limit is ${limit}`;
}

/** Which load the result is shown at: the load stated, or each adhesive's own elastic limit load. */
export type JointBasis = "load" | "limit";

/** The state an adhesive is shown in: under the load stated, or at its own elastic limit load. */
export const stateOf = (answer: JointAdhesiveAnswer, basis: JointBasis): JointState | null => (basis === "load" ? answer.at_load : answer.at_limit);

/** A table of the answer as the page shows it under Details: its caption, its column heads and its rows, every cell in words. With
 * `groups`, the heads after the leading ones sit under a row of group heads, each over `span` columns, so a wide table stays narrow. */
export type JointTableShown = { caption: string; head: string[]; rows: string[][]; groups?: { label: string; span: number }[] };

/** Each adhesive the page can show at this basis, with its place in the list. */
function shownStates(report: JointReport, basis: JointBasis): { a: JointAdhesiveAnswer; i: number; state: JointState }[] {
  return report.adhesives.map((a, i) => ({ a, i, state: stateOf(a, basis) })).filter((s): s is { a: JointAdhesiveAnswer; i: number; state: JointState } => s.state !== null);
}

/** Which load a table is at, in words. */
function basisWords(basis: JointBasis, several: boolean, first: string): string {
  if (basis === "load") return several ? "under the load stated, with each adhesive" : "under the load stated";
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
export function forcesTable(report: JointReport, basis: JointBasis): JointTableShown | null {
  const states = shownStates(report, basis);
  if (!states.length) return null;
  const several = states.length > 1;
  const force = unitText(report.units.force), length = unitText(report.units.length);
  const boundaries = states[0].state.boundaries;
  const sides = ["load_in", "load_out"] as const;
  const named = (which: (typeof sides)[number]) => `${adherendName(report, which)} (${force})`;
  return {
    caption: `Each adherend's force per unit width at the steps' boundaries, ${basisWords(basis, several, adhesiveName(states[0].a, states[0].i))}.`,
    head: [`From the start (${length})`, "Boundary", ...(several ? sides.flatMap(() => states.map((s) => adhesiveName(s.a, s.i))) : sides.map(named))],
    rows: boundaries.map((b, k) => [shown(b.x), boundaryName(k, boundaries.length - 1),
      ...sides.flatMap((which) => states.map((s) => shown(s.state.boundaries[k]?.[`${which}_force`])))]),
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
    caption: `The load each step passes from ${adherendName(report, "load_in").replace(/^The /, "the ")} to ${adherendName(report, "load_out").replace(/^The /, "the ")}, per unit width, ${basisWords(basis, several, adhesiveName(states[0].a, states[0].i))}.`,
    head: ["Step", ...states.map((s) => (several ? `${adhesiveName(s.a, s.i)} (${force})` : `Load passed (${force})`))],
    rows: loads.map((l, k) => [String(l.step), ...states.map((s) => shown(s.state.step_loads?.[k]?.load))]),
  };
}

/** What the ply check leaves out, said with every answer from it (amendment 6). */
export const PLY_CHECK_IS = "The plies are checked in-plane, the adherend held flat as the lap holds it: the bending from the load path's offset and the stresses through the plies' thickness at the bondline's ends are not in this check.";

/** A ply's place in words (amendment 6): "ply 4 (90°) of the right laminate". */
export function plyPlace(row: JointPlyRow, report: JointReport): string {
  const name = adherendName(report, row.adherend);
  return `ply ${row.ply} (${String(row.angle).replace("-", "−")}°) of ${/^the\b/i.test(name) ? `the${name.slice(3)}` : `the ${name}`}`;
}

/** The ply check the page shows: the first adhesive's, as each adhesive passes the load its own way (amendment 6). */
export const pliesOf = (report: JointReport): JointPlies | null => report.adhesives[0]?.plies ?? null;

/** One line for the answer card (amendment 6): the first ply to reach its strength, at what load, where and by which criterion. */
export function firstPlyLine(report: JointReport): string | null {
  const check = pliesOf(report);
  const first = check?.first;
  if (!check || !first) return null;
  const F = unitText(report.units.force), L = unitText(report.units.length);
  return `First ply to fail: ${plyPlace(first, report)}, at ${shown(first.load)} ${F}, at the ${first.end} of step ${first.step} (${shown(first.x)} ${L}): `
    + `${first.mode ?? "its strength"} by ${CRITERION_WORDS[check.criterion] ?? check.criterion}`;
}

/** Each step's plies of each adherend, checked at both the step's ends (amendment 6), under Details: the ply nearest its strength, the
 * adherend's force there, the mode, the strength ratio on the load stated and the load the ply reaches its strength at. */
export function pliesTable(report: JointReport): JointTableShown | null {
  const check = pliesOf(report);
  if (!check || !check.steps.length) return null;
  const F = unitText(report.units.force), L = unitText(report.units.length);
  const onLoad = check.under === "load";
  const criterion = CRITERION_WORDS[check.criterion] ?? check.criterion;
  return {
    caption: `Each step's plies, checked at both its ends by ${criterion}${onLoad ? ", under the load stated" : ""}: the ply nearest its strength in each adherend, with the load it reaches it at.`,
    head: ["Step", `End (${L} from the start)`, "Adherend", `Force (${F})`, "Ply", "Mode", ...(onLoad ? ["Strength ratio"] : []), `Fails at (${F})`],
    rows: check.steps.map((r) => [String(r.step), `${r.end}, ${shown(r.x)}`, adherendName(report, r.adherend), shown(Math.abs(r.force)),
      `${r.ply} of ${r.plies} (${String(r.angle).replace("-", "−")}°)`, r.mode ?? "", ...(onLoad ? [shown(r.strength_ratio)] : []), shown(r.load)]),
  };
}
