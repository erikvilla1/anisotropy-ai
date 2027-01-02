/**
 * A damaged part on the part's page (ADR-0237): a place, a size and a depth of damage on one of its walls, the load the part still
 * carries with it, and the step patch that repairs it, the three states of the part side by side. These are the answer's types
 * (`anisotropy.damaged-part.v1`, read by `readPartDamageJob` in studio-api.ts), its stages in plain words, what the 3D view draws of the
 * damage before anything is solved and of the patch after, and its answer in the chat and on the results card.
 *
 * Every number is the answer's own, rounded only to be shown, or written in the unit the engineer used beside it; nothing here computes a
 * result (ADR-0001). What a repaired part carries is said as an estimate between two loads: the adhesive's elastic limit, which is not
 * the repair's strength (ADR-0136), and the fibres' load, which holds only while the bond does. Pure, so `tests/part-damage.test.ts`
 * holds it.
 */
import { shown, type CardVerdict } from "./wing";
import { customerText } from "./studio-copy";
import { bucklingLoadWords, referenceLoad, wallName, type ReferenceLoad } from "./part-page";
import { NOT_THE_STRENGTH } from "./repair";
import type { TreeRow } from "./one-tree";
import type { PartMap, PartSetup, PartSolve, Plan } from "./studio-api";

export type Side = "side_a" | "side_b";
/** What a plan's damage step asks, as the server wrote it: sent back as it is with the run, and with every later sentence. */
export type PartDamageAsk = {
  damage: { wall: string; at_mm: number[]; diameter_mm: number; depth: "through" | { plies: number; from: Side } };
  patch?: Record<string, unknown>; repaired: boolean;
};

export type DamagedStateName = "undamaged" | "damaged" | "repaired";
/** One load of a state, a factor on every load of the setup: what gives there (`is`), where (`in`), the running load where the damage
 * is and the strain there at that factor, and the setup's loads at it. `factor` is null where the state has no such load. */
export type DamagedLimit = {
  factor: number | null; is: string; in: string | null; ply: number | null; plies: number | null; angle: number | null; at_mm: number[] | null;
  compression: boolean | null; running: number | null; strain: number | null; loads: DamagedLoad[];
  /** read beside the end of a step of the patch, where it is an estimate */ besideStep?: boolean;
  /** the crack of a ply with damage part of the way through the wall and no patch, an estimate too (amendment 11) */ partWay?: boolean;
};
export type DamagedLoad = { id: string; is: string; force_N?: number[]; moment_N_mm?: number[]; pressure_kPa?: number; acceleration_m_s2?: number[] };
export type DamagedState = {
  is: DamagedStateName; starts: DamagedLimit; carries: DamagedLimit; adhesive: DamagedLimit | null; near: DamagedLimit | null; ofUndamaged: number | null; elements: number;
  /** how far, a share, a load moved when the elements where a step ends were made half as long, where that is more than a settled load does */ moves?: number;
};
export type PatchStep = { step: number; outer_radius_mm: number; from_mm: number; to_mm: number; plies: { ply: number; angle: number; material: string; thickness_mm: number }[] };
export type DamagePatch = {
  cutFrom: Side; steps: number; pliesPerStep: number | number[]; stepLength: number; across: number; withCover: number; plies: number; depth: number;
  adhesive: { name: string | null; shearModulus: number | null; shearStrength: number | null; thickness: number | null; poisson: number | null; source: string | null };
  cover: { angles: number[]; overlap: number } | null; eachStep: PatchStep[];
  /** why each value nobody stated was chosen, by its name */ suggested: Record<string, string>;
  /** the adhesive's elastic limit by hand, a running load, for a check beside the solve's */ hand: number | null;
};
export type DamagedPart = {
  damage: { wall: string; at_mm: number[]; diameter: number; through: boolean; from: Side | null; pliesLost: number; plies: number; depth: number; thickness: number };
  /** the load where the damage is, in the undamaged part at the loads as stated: a running load in N/mm, or a bending moment per width */
  there: { running: number; bending: boolean; sense: string; direction: number; strain: number | null };
  loads: DamagedLoad[]; states: DamagedState[]; criterion: string | null; heldByMatrix: boolean; pointDistance: number | null; /** the plies' materials: the library's by name, the setup's own with none */ materials: PlyMaterial[];
  patch: DamagePatch | null; noPatch: string | null; /** why this part's states have no model files, where they have none */ noFiles?: string | null; basis: string[]; notWorked: string[]; seconds: number | null;
  /** whether the elements where a step ends followed its plies: an answer worked before they did reads those loads high */ fineSteps: boolean;
};
/** The damage a kept part has (ADR-0237 amendment 2): what was asked, and the run that works it, with the setup it was started on and how
 * its loads were written. `run` is null when the last thing run on the part left the damage out. The answer itself stays the run's. */
export type KeptDamage = { asked: PartDamageAsk; inches: boolean; run: { job: string; setup: PartSetup; reference: ReferenceLoad | null } | null };
/** A damaged part as it stands (`/v1/part-damages`): a job as a part's solve is, its result the answer once done. */
export type PartDamageJob = Omit<PartSolve, "result"> & { result: DamagedPart | null };

// ------------------------------------------------------------------------------------------------------------------- reading

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const isText = (v: unknown): v is string => typeof v === "string" && v.length > 0;
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const vector = (v: unknown): number[] | null => (Array.isArray(v) && v.length === 3 && v.every((x) => num(x) !== null) ? v as number[] : null);
const texts = (v: unknown): string[] => (Array.isArray(v) ? v.filter(isText) : []);
const side = (v: unknown): Side | null => (v === "side_a" || v === "side_b" ? v : null);

/** A plan's damage step read for what the page draws and holds, or null for one that is not a damage. */
export function readDamageAsk(raw: unknown): PartDamageAsk | null {
  const d = isObject(raw) && isObject(raw.damage) ? raw.damage : null;
  const at = d ? vector(d.at_mm) : null, diameter = d ? num(d.diameter_mm) : null;
  if (!isObject(raw) || !d || !isText(d.wall) || !at || diameter === null || diameter <= 0) return null;
  const depth = d.depth === "through" ? "through" as const
    : isObject(d.depth) && num(d.depth.plies) !== null && side(d.depth.from) ? { plies: d.depth.plies as number, from: side(d.depth.from)! } : null;
  if (!depth) return null;
  return { damage: { wall: d.wall, at_mm: at, diameter_mm: diameter, depth }, ...(isObject(raw.patch) ? { patch: raw.patch } : {}), repaired: raw.repaired !== false };
}

/** A reference load as it was kept, or null for none or one that does not read. */
export function readReference(r: unknown): ReferenceLoad | null {
  return isObject(r) && num(r.value) !== null && isText(r.unit) && typeof r.per_length === "boolean"
    ? { value: r.value as number, unit: r.unit, per_length: r.per_length, ...(num(r.count) !== null ? { count: r.count as number } : {}) } : null;
}

/** The damage of a kept model, or null for none or one that does not read. A run that does not read leaves the damage without its answer. */
export function readKeptDamage(raw: unknown): KeptDamage | null {
  const asked = isObject(raw) ? readDamageAsk(raw.asked) : null;
  if (!isObject(raw) || !asked) return null;
  const run = isObject(raw.run) && isText(raw.run.job) && isObject(raw.run.setup) ? raw.run : null;
  const reference = readReference(run?.reference);
  if (run && run.reference != null && !reference) return { asked, inches: raw.inches === true, run: null }; // its loads could be written wrong
  return { asked, inches: raw.inches === true, run: run ? { job: run.job as string, setup: run.setup as unknown as PartSetup, reference } : null };
}

/** What stands in place of an answer that could not be read again: the damage stays, with no load beside it. */
export const DAMAGE_NOT_READ = "The damaged part's answer could not be read again. Ask to work the damage again.";
export const notReadAgain = (job: string): PartDamageJob => ({ job_id: job, state: "stopped", stage: null, stages_done: [], stages: [], message: DAMAGE_NOT_READ, result: null, problem: null });

function readLoads(v: unknown): DamagedLoad[] {
  return (Array.isArray(v) ? v : []).filter(isObject).flatMap((l) => (isText(l.id) && isText(l.is) ? [{ id: l.id, is: l.is,
    ...(vector(l.force_N) ? { force_N: vector(l.force_N)! } : {}), ...(vector(l.moment_N_mm) ? { moment_N_mm: vector(l.moment_N_mm)! } : {}),
    ...(num(l.pressure_kPa) !== null ? { pressure_kPa: num(l.pressure_kPa)! } : {}), ...(vector(l.acceleration_m_s2) ? { acceleration_m_s2: vector(l.acceleration_m_s2)! } : {}) }] : []));
}

function readLimit(v: unknown): DamagedLimit | null {
  if (!isObject(v) || !isText(v.is)) return null;
  return { factor: num(v.factor), is: v.is, in: isText(v.in) ? v.in : null, ply: num(v.ply), plies: num(v.plies), angle: num(v.angle_degrees), at_mm: vector(v.at_mm),
    compression: typeof v.compression === "boolean" ? v.compression : null, running: num(v.running_N_per_mm) ?? num(v.moment_N), strain: num(v.strain), loads: readLoads(v.loads),
    ...(v.beside_step === true ? { besideStep: true } : {}) };
}

function readPatch(v: unknown): DamagePatch | null {
  if (!isObject(v) || !Array.isArray(v.each_step)) return null;
  const across = num(v.across_mm), steps = num(v.steps), length = num(v.step_length_mm), from = side(v.cut_from);
  if (across === null || steps === null || length === null || !from) return null;
  const eachStep = v.each_step.filter(isObject).flatMap((s): PatchStep[] => {
    const r = num(s.outer_radius_mm), a = num(s.from_mm), b = num(s.to_mm);
    return num(s.step) === null || r === null || a === null || b === null ? [] : [{ step: s.step as number, outer_radius_mm: r, from_mm: a, to_mm: b,
      plies: (Array.isArray(s.plies) ? s.plies : []).filter(isObject).map((p) => ({ ply: num(p.ply) ?? 0, angle: num(p.angle_degrees) ?? 0, material: String(p.material ?? ""),
        thickness_mm: num(p.thickness_mm) ?? 0 })) }];
  });
  if (eachStep.length !== steps) return null;
  const glue = isObject(v.adhesive) ? v.adhesive : {}, cover = isObject(v.cover) && Array.isArray(v.cover.angles_degrees) ? v.cover : null;
  return { cutFrom: from, steps, stepLength: length, across, withCover: num(v.with_cover_mm) ?? across, plies: num(v.plies) ?? 0, depth: num(v.depth_mm) ?? 0, eachStep,
    pliesPerStep: num(v.plies_per_step) ?? (Array.isArray(v.plies_per_step) ? v.plies_per_step.filter((x): x is number => num(x) !== null) : 1),
    adhesive: { name: isText(glue.name) ? glue.name : null, shearModulus: num(glue.shear_modulus_MPa), shearStrength: num(glue.shear_strength_MPa), thickness: num(glue.thickness_mm), poisson: num(glue.poisson),
      source: isText(glue.source) ? glue.source : null },
    cover: cover ? { angles: (cover.angles_degrees as unknown[]).filter((x): x is number => num(x) !== null), overlap: num(cover.overlap_mm) ?? 0 } : null,
    suggested: Object.fromEntries(Object.entries(isObject(v.suggested) ? v.suggested : {}).filter((e): e is [string, string] => isText(e[1]))),
    hand: isObject(v.hand) ? num(v.hand.elastic_limit_N_per_mm) : null };
}

const NAMES: readonly DamagedStateName[] = ["undamaged", "damaged", "repaired"];
/** The answer read for what the page shows of it, or null when it is not one: the damage, the load there and the first two states are
 * needed; a part with no patch that fits answers without the third, and says why. */
export function readDamagedPart(d: unknown): DamagedPart | null {
  if (!isObject(d) || d.state !== "worked" || !isObject(d.damage) || !isObject(d.at_damage) || !Array.isArray(d.states)) return null;
  const at = vector(d.damage.at_mm), diameter = num(d.damage.diameter_mm);
  const running = num(d.at_damage.running_N_per_mm) ?? num(d.at_damage.moment_N);
  if (!at || diameter === null || !isText(d.damage.wall) || running === null) return null;
  const states: DamagedState[] = [];
  for (const name of NAMES) {
    const row = d.states.filter(isObject).find((s) => s.is === name);
    if (!row) continue;
    const starts = readLimit(row.starts), carries = readLimit(row.carries);
    if (!starts || !carries) return null;
    states.push({ is: name, starts, carries, adhesive: readLimit(row.adhesive), near: readLimit(row.near_supports), ofUndamaged: num(row.of_undamaged), elements: num(row.elements) ?? 0,
      ...(isObject(row.settle) && row.settle.settled === false && num(row.settle.moves) !== null ? { moves: num(row.settle.moves)! } : {}) });
  }
  if (states.length < 2 || states[0].is !== "undamaged" || states[1].is !== "damaged") return null;
  if (d.damage.through !== true) { // every answer kept: where the plies under the damage carry on, a ply's crack is an estimate, and the load carried where it is that crack
    states[1].starts.partWay = true;
    if (states[1].carries.is === "ply") states[1].carries.partWay = true;
  }
  return {
    damage: { wall: d.damage.wall, at_mm: at, diameter, through: d.damage.through === true, from: side(d.damage.from), pliesLost: num(d.damage.plies_lost) ?? 0,
      plies: num(d.damage.plies) ?? 0, depth: num(d.damage.depth_mm) ?? 0, thickness: num(d.damage.wall_thickness_mm) ?? 0 },
    there: { running, bending: d.at_damage.sense === "bending", sense: String(d.at_damage.sense ?? ""), direction: num(d.at_damage.direction_degrees) ?? 0, strain: num(d.at_damage.strain) },
    loads: readLoads(d.loads), states, criterion: isText(d.criterion) ? d.criterion : null, heldByMatrix: d.held_by_matrix === true, pointDistance: num(d.point_distance_mm),
    materials: (Array.isArray(d.materials) ? d.materials : []).filter(isObject).flatMap((m) => (isText(m.id) ? [{ id: m.id, name: isText(m.name) ? m.name : null, values: isObject(m.values_MPa) ? m.values_MPa as Record<string, unknown> : null, nu12: num(m.nu12),
      assumed: Array.isArray(m.assumed) ? m.assumed.filter(isText) : [], source: isText(m.source) ? m.source : null, strengthBasis: isObject(m.strength_basis) ? Object.fromEntries(Object.entries(m.strength_basis).filter((e): e is [string, string] => isText(e[1]))) : {} }] : [])), patch: states.length === 3 ? readPatch(d.patch) : null, noPatch: isText(d.no_patch) ? d.no_patch : null,
    noFiles: isText(d.no_files) ? d.no_files : null,
    fineSteps: isText(d.step_rows), basis: texts(d.basis), notWorked: texts(d.not_worked), seconds: num(d.seconds),
  };
}

// ------------------------------------------------------------------------------------------------------------------ the stages

export const DAMAGE_STAGE_WORDS: Readonly<Record<string, string>> = {
  check: "Checking the setup and the damage", mesh: "Meshing the part", undamaged: "Solving the part as it was", damaged: "Solving it with the damage",
  patch: "Choosing the patch", repaired: "Solving it with the patch",
};

/** The solver's own sentence with its full stop, which it leaves out. */
const ended = (words: string | null): string | null => (words && !/[.?!]$/.test(words) ? `${words}.` : words);

/** Why a damaged part did not end done, fit to show. */
export function damageRefusedWords(job: Pick<PartDamageJob, "state" | "problem" | "message">): string {
  if (job.state === "failed") return ended(customerText(job.problem)) ?? "The damage could not be worked on this part. Check the place and the sizes, then approve the plan again.";
  return customerText(job.message) ?? "The run stopped before it finished. Approve the plan again to start it again.";
}

/** Where the run stands, for the model's key: a refusal is said once, in the chat; an answer not read back is said here, the chat knows nothing of it. */
export const damageStands = (job: PartDamageJob): string => (job.message === DAMAGE_NOT_READ ? DAMAGE_NOT_READ.slice(0, -1) : job.state === "failed" || job.state === "stopped" ? "Not solved: the chat says why" : damageWords(job));

/** Where the run stands, in a few words. */
export function damageWords(job: PartDamageJob): string {
  if (job.state === "queued") return "Waiting for a solver";
  if (job.state === "running") {
    const stage = job.stage ?? job.stages.find((s) => !job.stages_done.includes(s)) ?? "check";
    return DAMAGE_STAGE_WORDS[stage] ?? stage;
  }
  if (job.state === "done") return "Solved";
  return damageRefusedWords(job);
}

// ------------------------------------------------------------------------------------------------------------- the loads in words

/** How the engineer wrote the ask, for its answer's units: the reference load the plan stated where the sentence gave no size, and
 * whether the sentence is in inches and pounds, whose values then stand first with the metric ones beside them. */
export type DamageSaid = { reference: ReferenceLoad | null; inches: boolean };
export const NO_WORDS: DamageSaid = { reference: null, inches: false };

/** Whether a sentence gives its sizes or its loads in inches, pounds or psi: "3.5 in hole", "10,000 lb/in", "2 psi", "24\" wide". */
export const saysInches = (text: string): boolean => /\d\s*(?:in|inch|inches)\b(?!\s+(?:the|a|an|its|this|that|my|our|total|all)\b)|\d\s*["”]|\b(?:lbf?|lbs|pounds?|kips?|psi|ksi)\b/i.test(text);

/** A length in millimetres, centimetres or metres. */
export const METRIC_LENGTH = /\d\s*(?:mm|cm|m)\b/;
const METRIC = /\d\s*(?:mm|cm|m|N|kN|MN|kPa|MPa|Pa|bar)\b/;
const LOADING: ReadonlySet<unknown> = new Set(["force", "point force", "moment", "pressure", "acceleration", "unload"]);

/** How the loads the part holds were written, from the conversation's plans in their order, the last the one being approved: the reference
 * load of the last plan that stated a load, if it stated one, and the units of the last sentence that gave any. `before` is what holds
 * where no plan here says: a part opened again has its conversation no more, and its last run still says how it was asked. */
export function damageSaidIn(plans: readonly { ask: string; steps: readonly { change: Record<string, unknown> | null }[] }[], before: DamageSaid = NO_WORDS): DamageSaid {
  let out = before;
  for (const plan of plans) {
    if (plan.steps.some((s) => LOADING.has(s.change?.action))) out = { ...out, reference: referenceLoad(plan.steps) };
    if (saysInches(plan.ask)) out = { ...out, inches: true };
    else if (METRIC.test(plan.ask)) out = { ...out, inches: false };
  }
  return out;
}

const LBF = 4.4482216152605, INCH = 25.4, PSI_KPA = 6.894757293168361;
export type Shown = { value: string; beside: string | null };
const both = (metric: string, english: string, inches: boolean): Shown => (inches ? { value: english, beside: metric } : { value: metric, beside: null });

/** A force in newtons as the page writes one: kN from ten thousand newtons up. */
const newtons = (n: number): string => (Math.abs(n) >= 1e4 ? `${shown(n / 1e3)} kN` : `${shown(n)} N`);
export const lengthShown = (mm: number, inches: boolean, digits = 4): Shown => both(`${shown(mm, digits)} mm`, `${shown(mm / INCH, digits)} in`, inches);
export const runningShown = (perMm: number, bending: boolean, inches: boolean): Shown => (bending ? { value: `${shown(perMm)} N·mm/mm`, beside: null }
  : both(`${shown(perMm)} N/mm`, `${shown(perMm / LBF * INCH)} lb/in`, inches));
export const strainShown = (strain: number | null): string => (strain === null ? "–" : `${shown(strain * 1e6)} µε`);
/** A length with the other unit after it, as a sentence writes it. */
export const said = (s: Shown): string => (s.beside ? `${s.value} (${s.beside})` : s.value);

/** The loads of a limit in the engineer's own terms: the load asked for, where the sentence gave none; the one load of the setup; or,
 * for several, the factor on them all. */
export function loadShown(limit: DamagedLimit, words: DamageSaid): Shown {
  if (limit.factor === null) return { value: "–", beside: null };
  if (words.reference) {
    // a load nobody gave a unit for is found in newtons: written as every other force, in pounds first for a sentence in inches
    if (words.reference.unit === "N" && !words.reference.per_length) return forceShown(limit.factor * words.reference.value, words.inches);
    if (words.reference.unit === "lbf" && !words.reference.per_length) return forceShown(limit.factor * words.reference.value * LBF, true);
    const text = bucklingLoadWords(limit.factor, words.reference), cut = text.indexOf(" (");
    return cut < 0 ? { value: text, beside: null } : { value: text.slice(0, cut), beside: text.slice(cut + 2, -1) };
  }
  if (limit.loads.length !== 1) return { value: `${shown(limit.factor)} × the loads`, beside: null };
  return oneLoad(limit.loads[0], words.inches) ?? { value: `${shown(limit.factor)} × the load`, beside: null };
}

const forceShown = (n: number, inches: boolean): Shown => both(newtons(n), `${shown(n / LBF)} lbf`, inches);
/** One load of a limit by its size. */
function oneLoad(load: DamagedLoad, inches: boolean): Shown | null {
  if (load.force_N) return forceShown(Math.hypot(...load.force_N), inches);
  if (load.pressure_kPa !== undefined) { const p = Math.abs(load.pressure_kPa); return both(`${shown(p)} kPa`, `${shown(p / PSI_KPA)} psi`, inches); }
  if (load.moment_N_mm) return { value: `${shown(Math.hypot(...load.moment_N_mm) / 1e3)} N·m`, beside: null };
  if (load.acceleration_m_s2) return { value: `${shown(Math.hypot(...load.acceleration_m_s2))} m/s²`, beside: null };
  return null;
}

/** Each load of the setup at a limit, for its label on the model: the load as asked where the setup has one, each by its own size where
 * it has several. */
export function loadsShown(limit: DamagedLimit, words: DamageSaid): ReadonlyMap<string, string> {
  return new Map(limit.loads.flatMap((load) => {
    const at = limit.loads.length === 1 ? loadShown(limit, words) : oneLoad(load, words.inches);
    return at ? [[load.id, said(at)] as const] : [];
  }));
}

/** What the loads of the table are, over it: "Load on the edge", "Pressure", "Load", or the factor on them all. */
export function loadName(result: DamagedPart, words: DamageSaid): string {
  if (words.reference) return words.reference.per_length ? "Running load" : /psi|Pa|bar/.test(words.reference.unit) ? "Pressure" : "Load";
  if (result.loads.length !== 1) return "Factor on every load";
  return result.loads[0].pressure_kPa !== undefined ? "Pressure" : "Load";
}

// ------------------------------------------------------------------------------------------------------------- the answer's words

const degrees = (a: number): string => `${a < 0 ? "−" : ""}${shown(Math.abs(a), 3)}°`;
const percent = (share: number): string => `${shown(share * 100, 3)} %`;
export const stateOf = (result: DamagedPart, name: DamagedStateName): DamagedState | null => result.states.find((s) => s.is === name) ?? null;
export const STATE_WORDS: Record<DamagedStateName, string> = { undamaged: "Undamaged", damaged: "Damaged", repaired: "With the patch" };

/** A side of the wall: "side A (the outer side)" is said by the part's map; here the letter alone is enough beside the drawing. */
const sideText = (s: Side): string => (s === "side_a" ? "side A" : "side B");

/** The damage in words, for the step's line, the ring's note and the tree: "a hole 88.9 mm across through W1". */
export function damageSaid(ask: PartDamageAsk["damage"], map: PartMap | null, inches: boolean): string {
  const across = said(lengthShown(ask.diameter_mm, inches));
  const wall = wallName(map?.walls.find((w) => w.id === ask.wall), ask.wall);
  return ask.depth === "through" ? `Damage ${across} across, right through ${wall}`
    : `Damage ${across} across, ${ask.depth.plies} ${ask.depth.plies === 1 ? "ply" : "plies"} deep from ${sideText(ask.depth.from)} of ${wall}`;
}

/** What of a setup changed since a damaged part was worked on it, in the page's words, or null when nothing its loads hang on did
 * (amendment 1). A point where a displacement is read moves no load, so it does not count; anything not named here does, as the setup. */
export function changedSince(before: PartSetup, now: PartSetup): string | null {
  const layup = (s: PartSetup) => s.regions.map((r) => ({ ...r, plies: r.plies.map(({ material: _material, ...ply }) => ply) }));
  const rest = ({ regions: _regions, materials: _materials, supports: _supports, loads: _loads, criterion: _criterion, probes: _probes, ...others }: PartSetup) => others;
  const same = (a: unknown, b: unknown) => ordered(a) === ordered(b);
  // plies added or taken out of the same materials change the layup and no material
  const kinds = (r: PartSetup["regions"][number]) => [...new Set(r.plies.map((p) => p.material))].sort();
  const sameMaterials = same(before.materials ?? [], now.materials ?? []) && before.regions.length === now.regions.length && before.regions.every((r, i) => {
    const other = now.regions[i];
    return r.plies.length === other.plies.length ? same(r.plies.map((p) => p.material), other.plies.map((p) => p.material)) : same(kinds(r), kinds(other));
  });
  const names = [
    ...(sameMaterials ? [] : ["material"]), ...(same(layup(before), layup(now)) ? [] : ["layup"]),
    ...(same(before.supports, now.supports) ? [] : ["supports"]), ...(same(before.loads, now.loads) ? [] : ["loads"]),
    ...(same(before.criterion ?? null, now.criterion ?? null) ? [] : ["failure criterion"]), ...(same(rest(before), rest(now)) ? [] : ["setup"])];
  return names.length ? (names.length === 1 ? names[0] : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`) : null;
}

/** A value as text with every object's keys in one order, so the same setup written twice reads the same. */
const ordered = (value: unknown): string => JSON.stringify(value, (_key, v) => (isObject(v) ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))) : v)) ?? "";

/** What stands between the damage on the part and what the page shows (amendment 1). `changed`: its loads were worked before that changed,
 * so they are no longer the part's. `left_out`: the run shown was started without the damage. `lost`: the part was drawn again and the
 * damage did not come with it. */
export type DamageApart = { is: "changed"; what: string } | { is: "left_out" | "lost"; asked: PartDamageAsk; inches: boolean };

export const notSince = (what: string): string => `Not solved since the change of ${what}.`;
export const WORK_AGAIN = "Ask to work the damage again.";
export const ASK_DAMAGED = "Ask to work the damage for the load the damaged part carries.";

/** The same said on the card and in the details, whole: what is not shown, or not in what is shown, and what to do about it. */
export function apartWords(apart: DamageApart, map: PartMap | null): string {
  if (apart.is === "changed") return `${notSince(apart.what)} The loads of the damaged part were worked before it, so they are not shown here. ${WORK_AGAIN}`;
  const across = `${said(lengthShown(apart.asked.damage.diameter_mm, apart.inches))} across`;
  if (apart.is === "lost") return `The damage was not carried over to the part as it is drawn now: ${across}. Nothing shown here includes it. State it again to work it.`;
  const wall = wallName(map?.walls.find((w) => w.id === apart.asked.damage.wall), apart.asked.damage.wall);
  return `The damage is left out of this answer: ${across} on ${wall}. What is shown is the part without it. ${ASK_DAMAGED}`;
}

/** The patch's steps and width with whose they are: one line where both are the engineer's or both our rule's, else the stated one apart. */
function patchRows(patch: DamagePatch, inches: boolean): [string, string, string, "said" | "rule"][] {
  const across = `${said(lengthShown(patch.across, inches))} across`, steps = `${patch.steps} ${patch.steps === 1 ? "step" : "steps"}`;
  const ours = (...names: string[]) => names.some((name) => name in patch.suggested);
  // a width that follows from the stated length of the steps is no choice of ours, nor is a number of steps that follows from the plies stated for each
  const width = ours("across", "step_length") ? "rule" as const : "said" as const, count = ours("steps", "plies_per_step") ? "rule" as const : "said" as const;
  return width === count ? [["patch", "Step patch", `${steps}, ${across}`, width]]
    : [["patch", "Step patch", across, width], ["patch steps", "Its steps", steps, count]];
}

/** The damage and its patch as the model tree lists them: the damage approved with the patch once solved, and the damage a waiting plan
 * proposes. */
export function damageTree(held: { asked: PartDamageAsk; result: DamagedPart | null; inches: boolean; note?: string | null } | null, waiting: { asked: PartDamageAsk; inches: boolean } | null, map: PartMap | null): TreeRow[] {
  const row = (id: string, label: string, value: string, more: Partial<TreeRow> = {}): TreeRow => ({ id, numbered: false, label, value, detail: null, source: "said", quote: null, proposed: false, ...more });
  const where = (d: PartDamageAsk["damage"]) => `On ${wallName(map?.walls.find((w) => w.id === d.wall), d.wall)}`;
  const size = (d: PartDamageAsk["damage"], inches: boolean) => `${said(lengthShown(d.diameter_mm, inches))} across, ${d.depth === "through" ? "right through" : `${d.depth.plies} ${d.depth.plies === 1 ? "ply" : "plies"} deep`}`;
  const patch = held?.result?.patch;
  return [
    ...(held ? [row("damage", where(held.asked.damage), size(held.asked.damage, held.inches), { detail: held.note ?? null })] : []),
    ...(patch ? patchRows(patch, held!.inches).map(([id, label, value, source]) => row(id, label, value, { source })) : []),
    ...(waiting ? [row("damage proposed", "Proposed", `${damageSaid(waiting.asked.damage, map, waiting.inches)}`, { proposed: true })] : []),
  ];
}

const plyWords = (limit: DamagedLimit): string => (limit.ply === null ? "a ply"
  : `ply ${limit.ply}${limit.plies ? ` of ${limit.plies}` : ""}${limit.angle === null ? "" : ` (${degrees(limit.angle)})`}`);
const whereWords = (limit: DamagedLimit): string => (limit.in ? `, ${limit.in}` : "");
export const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/** What gives at a limit and where, in one clause: "Ply 3 of 19 (90°) cracks, wall W1, away from the damage". */
export function limitWords(limit: DamagedLimit): string {
  if (limit.factor === null) return "Nothing gives under these loads";
  if (limit.is === "buckling") return "The walls buckle before any fibre breaks";
  if (limit.is === "adhesive") return `The adhesive reaches its elastic limit${limit.in ? `, ${limit.in.replace(/^the adhesive /, "")}` : ""}`;
  if (limit.is === "fibres") return `The fibres of ${plyWords(limit)} break${limit.compression ? " in compression" : ""}${whereWords(limit)}`;
  return `${capital(plyWords(limit))} cracks${whereWords(limit)}`;
}

/** The first thing to give in a state: the first ply, or on a repair the adhesive where it comes first. */
export function firstToGive(state: DamagedState): DamagedLimit {
  const { starts, adhesive } = state;
  return adhesive && adhesive.factor !== null && (starts.factor === null || adhesive.factor < starts.factor) ? adhesive : starts;
}

/** The warning beside an answer whose loads may read too high, or null. An answer worked before the elements where a step of the patch ends
 * followed its plies (`fineSteps`) read those loads on too coarse a mesh, and where damage goes part of the way through the wall too; with
 * damage through the wall and no patch it read right. An answer worked since says itself where a load has not settled. */
export function readsHigh(result: DamagedPart): string | null {
  if (result.fineSteps) {
    const moves = Math.max(...result.states.map((s) => s.moves ?? 0));
    return moves > 0 ? `A load where a step of the patch or the damage ends has not settled: it still moves by ${shown(100 * moves, 2)} % on a finer mesh, so it may read too high.` : null;
  }
  if (stateOf(result, "repaired")) {
    return "The loads with the patch can read far too high: the first ply's crack, the load carried and the adhesive's limit, by twice or more on some parts. They were worked before this was corrected: ask for the damage to be worked again.";
  }
  return result.damage.through ? null
    : "The loads with the damage can read too high: the first ply's crack and the load carried, by a third or more on some parts. They were worked before this was corrected: ask for the damage to be worked again.";
}

/** Whether the damage takes load from the part: less than one part in two hundred is within what the solve can tell. */
export const lowered = (result: DamagedPart): boolean => (stateOf(result, "damaged")?.ofUndamaged ?? 0) < 0.995;

/** Whether a state's load holds only while the adhesive does, which has yielded before it. */
const whileBonded = (s: DamagedState): boolean => s.adhesive?.factor != null && s.carries.factor !== null && s.adhesive.factor < s.carries.factor;
const isEstimate = (limit: DamagedLimit): boolean => (limit.besideStep === true || limit.partWay === true) && limit.factor !== null;
const about = (limit: DamagedLimit, load: Shown): Shown => (isEstimate(limit) ? { value: `about ${load.value}`, beside: load.beside } : load);
/** The load a state carries as every place writes it: "up to" where it holds only while the bond does, "about" where it is an estimate: read beside a step's
 * end, or the crack of a ply where damage ends part of the way through. */
export const upTo = (s: DamagedState, load: Shown): Shown => (whileBonded(s) ? { value: `up to ${load.value}`, beside: load.beside } : about(s.carries, load));

export type DamageRow = { id: string; name: string; cells: { state: DamagedStateName; shown: Shown }[] };
/** The answer side by side, one column a state: the first ply's crack, the adhesive's elastic limit, the load carried, the share of the
 * undamaged part's, and the strain where the damage is at the load carried. */
export function damageRows(result: DamagedPart, words: DamageSaid): DamageRow[] {
  const cell = (f: (s: DamagedState) => Shown) => result.states.map((s) => ({ state: s.is, shown: f(s) }));
  const none: Shown = { value: "–", beside: null };
  const repaired = stateOf(result, "repaired");
  return [
    { id: "starts", name: "First ply cracks at", cells: cell((s) => about(s.starts, loadShown(s.starts, words))) },
    ...(repaired?.adhesive ? [{ id: "adhesive", name: "Adhesive's elastic limit", cells: cell((s) => (s.adhesive ? loadShown(s.adhesive, words) : none)) }] : []),
    { id: "carries", name: "Load it carries", cells: cell((s) => upTo(s, loadShown(s.carries, words))) },
    { id: "share", name: "Of the undamaged part", cells: cell((s) => ({ value: s.ofUndamaged === null ? "–" : percent(s.ofUndamaged), beside: null })) },
    { id: "running", name: result.there.bending ? "Bending at the damage" : "Running load at the damage",
      cells: cell((s) => (s.carries.running === null ? none : runningShown(s.carries.running, result.there.bending, words.inches))) },
    { id: "strain", name: "Strain at the damage", cells: cell((s) => ({ value: strainShown(s.carries.strain), beside: null })) },
  ];
}

/** The patch in one line: "19 steps of 1 ply, each 6 mm long, 304.9 mm across, cut from side A, bonded with FM 300, 0.2 mm thick". */
export function patchLine(patch: DamagePatch, inches: boolean): string {
  const per = typeof patch.pliesPerStep === "number" ? `of ${patch.pliesPerStep} ${patch.pliesPerStep === 1 ? "ply" : "plies"}` : `of ${patch.pliesPerStep.join(", ")} plies`;
  const glue = patch.adhesive;
  return `${patch.steps} ${patch.steps === 1 ? "step" : "steps"} ${per}${patch.steps > 1 ? `, each ${said(lengthShown(patch.stepLength, inches))} long` : ""}, `
    + `${said(lengthShown(patch.across, inches))} across, cut from ${sideText(patch.cutFrom)}, bonded with ${glue.name ?? "the adhesive stated"}`
    + `${glue.thickness === null ? "" : `, ${said(lengthShown(glue.thickness, inches, 3))} thick`}`
    + `${patch.cover ? `, ${patch.cover.angles.length} cover ${patch.cover.angles.length === 1 ? "ply" : "plies"} over it` : ""}.`;
}

const SUGGESTED_NAMES: Record<string, string> = { steps: "Steps", plies_per_step: "Plies a step", step_length: "Step length", across: "Width", adhesive: "Adhesive", bondline: "Bond line",
  cut_from: "Side", cover: "Cover plies" };
/** The values nobody stated and why each was chosen, in the answer's own words; the side cut from with the side itself, as its reason names none. */
export const suggestedRows = (patch: DamagePatch): { id: string; name: string; why: string }[] => Object.entries(patch.suggested)
  .map(([id, why]) => ({ id, name: SUGGESTED_NAMES[id] ?? id.replace(/_/g, " "), why: `${id === "cut_from" ? `${patch.cutFrom === "side_a" ? "side A" : "side B"}. ` : ""}${why.charAt(0).toUpperCase()}${why.slice(1)}` }));

/** A ply's material as a run took it: its values in MPa by the engine's names, null in an answer of before they were kept. */
export type PlyMaterial = { id: string; name: string | null; values: Record<string, unknown> | null; nu12: number | null;
  /** of G13 and G23, the ones no one stated and no record gives */ assumed: string[]; source: string | null; /** what the source says each strength is, by the engine's names */ strengthBasis: Record<string, string> };
const ELASTIC: [string, string][] = [["E1", "E1"], ["E2", "E2"], ["G12", "G12"], ["G13", "G13"], ["G23", "G23"]];
const RULES: Record<string, string> = { G13: "as G12", G23: "as a third of E2" };
const STRONG: [string, string][] = [["F1t", "along the fibers in tension"], ["F1c", "in compression"], ["F2t", "across them in tension"], ["F2c", "in compression"], ["F6", "in shear"]];

/** Each ply material's values as the run took them, a line a material: nothing for a run that kept none. */
export function materialValueLines(result: DamagedPart): string[] {
  return result.materials.flatMap((m) => {
    if (!m.values) return [];
    const is = (key: string) => { const b = m.strengthBasis[key]; return b ? ` (${/^[A-Z][a-z]/.test(b) ? b.charAt(0).toLowerCase() + b.slice(1) : b})` : ""; }; // "B-estimate" keeps its capital
    const of = (pairs: [string, string][]) => pairs.flatMap(([key, name]) => { const v = num(m.values![key]); return v === null ? [] : [`${name} ${v.toLocaleString("en-US", { maximumSignificantDigits: 5 })}${is(key)}`]; });
    const elastic = of(ELASTIC.filter(([key]) => !m.assumed.includes(key))), strong = of(STRONG);
    const assumed = ELASTIC.flatMap(([key, name]) => (m.assumed.includes(key) ? of([[key, name]]).map((v) => `${v}, taken ${RULES[key]}`) : []));
    return [[`${m.name ? `${m.name}, the values held in the library` : `${m.id}, your own material`}, in MPa: ${elastic.join(", ")}${m.nu12 === null ? "" : `, with Poisson's ratio ${m.nu12}`}.`,
      ...(assumed.length ? [`Assumed, as nobody stated ${assumed.length > 1 ? "them" : "it"}${m.name ? ` and this record gives ${assumed.length > 1 ? "none" : "no value"}` : ""}: ${assumed.join("; ")}.`] : []),
      ...(strong.length ? [`Strengths, in MPa: ${strong.join(", ")}.${Object.values(m.strengthBasis).some((b) => /\bmean\b/i.test(b)) ? " A mean is not a design allowable." : ""}`] : []),
      ...(m.source ? [`Source: ${m.source}.`] : [])].join(" ")];
  });
}

/** Beside a state's colours where their top is not the first crack the table gives: the loads leave the supports and the loaded edges out. */
export const AT_SUPPORT = "The largest strength used is beside a support or a loaded edge, where the stress belongs to how the edge is held in the model. The loads of the table are read away from there.";
/** Whether a state's colours reach higher than its first crack allows: `lowestRatio` is the field's, at the load the damaged part carries. */
export function topAtSupport(result: DamagedPart, state: DamagedStateName, lowestRatio: number | null): boolean {
  const starts = stateOf(result, state)?.starts.factor ?? null, carries = stateOf(result, "damaged")?.carries.factor ?? null;
  return starts !== null && carries !== null && carries > 0 && lowestRatio !== null && lowestRatio < 0.99 * (starts / carries);
}

/** The materials whose strengths the answer rests on, said as what they are: the library's own values or the engineer's, not the part's. */
export function materialLine(result: DamagedPart): string {
  const held = result.materials.flatMap((m) => (m.name ? [m.name] : []));
  if (result.materials.length && !held.length) return "The strengths are the ones you stated for the plies: the loads are as good as they are.";
  return `The strengths are the ones held for ${held.length ? held.join(" and ") : "the plies' material"}, not measured on your part: with your own values the loads change.`;
}

/** What the model reads near a support or a loaded edge, where the loads are not taken, a state at a time; null where nothing gives there first. */
export function nearLine(result: DamagedPart, words: DamageSaid): string | null {
  const near = result.states.flatMap((s) => (s.near ? [`${STATE_WORDS[s.is]}: ${limitWords(s.near).charAt(0).toLowerCase()}${limitWords(s.near).slice(1)} near one at ${said(loadShown(s.near, words))}`] : []));
  return near.length ? `Read away from the supports and the loaded edges. ${near.join(". ")}. There the stress belongs to how the edge is held in the model, not to the part.` : null;
}

/** The adhesive's elastic limit by hand beside the solve's, or null where there is no hand calculation. */
export function handLine(result: DamagedPart, words: DamageSaid): string | null {
  const hand = result.patch?.hand ?? null, glue = stateOf(result, "repaired")?.adhesive;
  const running = (perMm: number | null) => (perMm === null ? "–" : said(runningShown(perMm, result.there.bending, words.inches)));
  return hand === null || !glue ? null : `A slice through the middle worked by hand reaches the adhesive's elastic limit at ${running(hand)}; the round patch solved in the part reaches it at ${running(glue.running)}.`;
}

export const ESTIMATE = "An estimate: the load the bond lets go at is not worked, so test the repair before you rely on it.";

export type DamageAnswer = {
  heading: string;
  /** what the patch gives, or why there is none */ patch: string | null;
  /** the first ply's crack where it is an estimate, or comes earlier with the patch than without it */ crack: string | null;
  /** what the adhesive's limit says against the damaged part's load, where it is the lower */ caution: string | null;
  notTheStrength: string | null;
  /** what gives first, a line a state */ first: { state: DamagedStateName; line: string }[];
  sizes: string | null; material: string;
};

/** The answer as the chat gives it, short and plain first: the load the damaged part carries and its share, what the patch gives as an
 * estimate between two loads, what gives first in each state, and the patch's sizes. */
export function damageAnswer(result: DamagedPart, map: PartMap | null, words: DamageSaid): DamageAnswer {
  const damaged = stateOf(result, "damaged")!, repaired = stateOf(result, "repaired");
  const carries = said(about(damaged.carries, loadShown(damaged.carries, words)));
  const share = damaged.ofUndamaged;
  const heading = damaged.carries.factor === null ? "These loads break no fibres of the damaged part"
    : !lowered(result) ? `The damage takes no load from the part: it carries ${carries}${share !== null && share > 1.005 ? "" : ", as it does undamaged"}`
    : `With the damage the part carries ${carries}${share === null ? "" : `, ${percent(share)} of what it carries undamaged`}`;
  let patch: string | null = null, caution: string | null = null;
  if (repaired) {
    const top = said(loadShown(repaired.carries, words)), glue = repaired.adhesive;
    const of = repaired.ofUndamaged === null ? "" : `, ${percent(repaired.ofUndamaged)} of the undamaged part's`;
    if (glue && whileBonded(repaired)) {
      patch = `With the patch it carries up to ${top}${of}, if the bond holds. The adhesive starts to yield at ${said(loadShown(glue, words))}.`;
      if (damaged.carries.factor !== null && glue.factor! < damaged.carries.factor && lowered(result)) {
        caution = "The adhesive starts to yield below the load the damaged part carries with no patch, so what the patch adds rests on what the adhesive takes past its elastic limit.";
      }
    } else {
      patch = `With the patch it carries ${repaired.carries.besideStep ? "about " : ""}${top}${of}: the adhesive is still elastic there.`;
    }
  } else if (result.noPatch) {
    patch = `No patch was solved. ${customerText(result.noPatch) ?? "The patch asked for does not fit there."}`;
  }
  return { heading, patch, crack: [repaired ? crackWithPatch(damaged, repaired, words) : null, crackWithDamage(damaged, repaired, words)].filter(Boolean).join(" ") || null, caution, notTheStrength: repaired?.adhesive ? `The adhesive's elastic limit is ${NOT_THE_STRENGTH.charAt(0).toLowerCase()}${NOT_THE_STRENGTH.slice(1)}` : null,
    first: result.states.map((s) => ({ state: s.is, line: `${limitWords(firstToGive(s))}, at ${said(about(firstToGive(s), loadShown(firstToGive(s), words)))}. ${carriedBy(s)}`.trim() })),
    sizes: result.patch ? patchLine(result.patch, words.inches) : null, material: materialLine(result) };
}

/** The first ply's crack with the patch beside the one without it: a patch can crack a ply earlier, where one of its steps ends, though the
 * part carries more. Null where it cracks no earlier and is no estimate. */
function crackWithPatch(damaged: DamagedState, repaired: DamagedState, words: DamageSaid): string | null {
  const before = damaged.starts, after = repaired.starts;
  if (after.factor === null) return null;
  const earlier = before.factor !== null && after.factor < 0.995 * before.factor;
  if (!earlier && !after.besideStep) return null;
  const load = `${after.besideStep ? "about " : ""}${said(loadShown(after, words))}`;
  const why = after.besideStep ? " Where a step ends, the plies that stop there pass their load to the few left beside them." : "";
  const lead = earlier ? `The first ply cracks earlier with the patch: at ${load}, against ${said(about(before, loadShown(before, words)))} without it.` : `With the patch the first ply cracks at ${load}.`;
  return `${lead} It is ${plyWords(after)}${whereWords(after)}.${earlier ? why : ""}${after.besideStep ? " That load is an estimate: the crack may come at about half of it, or lower still where a step is several plies thick." : ""}`;
}

/** The first ply's crack with damage part of the way through the wall and no patch: an estimate, which can read too high. */
function crackWithDamage(damaged: DamagedState, repaired: DamagedState | null, words: DamageSaid): string | null {
  const crack = damaged.starts;
  if (!crack.partWay || crack.factor === null) return null;
  const load = said(about(crack, loadShown(crack, words))), after = repaired?.starts.factor ?? null;
  const beside = after !== null && after < 0.995 * crack.factor; // the sentence on the patch has just said this load beside its own
  const lead = beside ? "The load without the patch is an estimate:" : `${repaired ? "With no patch" : "With the damage"} the first ply cracks at ${load}. That load is an estimate:`;
  const carried = damaged.carries.partWay ? " So is the load it carries, which is that crack's." : "";
  return `${lead} the crack may come at about two thirds of it, or lower still.${carried}`;
}

/** What ends the load a state carries, after what gives first. */
function carriedBy(state: DamagedState): string {
  const c = state.carries;
  if (c.factor === null) return "";
  if (c.is === "ply") return "No fibres hold this load once a ply has cracked, so that is all it carries.";
  const words = limitWords(c);
  return `Then ${words.charAt(0).toLowerCase()}${words.slice(1)}.`;
}

/** The end of the run in one line, as its step says it and reports it. */
export function damagedLine(result: DamagedPart, map: PartMap | null, words: DamageSaid): string {
  const answer = damageAnswer(result, map, words);
  return [answer.heading, answer.patch].filter(Boolean).join(". ").replace(/\.\.$/, ".");
}

/** The verdict on the results card: the load the damaged part carries, and what the patch gives after it. */
export function damageVerdict(result: DamagedPart, words: DamageSaid): CardVerdict {
  const damaged = stateOf(result, "damaged")!, repaired = stateOf(result, "repaired");
  const share = damaged.ofUndamaged === null ? "" : `, ${percent(damaged.ofUndamaged)} of the undamaged part`;
  return { lead: `With the damage: ${about(damaged.carries, loadShown(damaged.carries, words)).value}${lowered(result) ? share : ", as undamaged"}.`, text: repaired ? "With the patch, up to " : "",
    value: repaired ? loadShown(repaired.carries, words).value : null, after: repaired ? " if the bond holds." : "", tone: "none" };
}

// --------------------------------------------------------------------------------------------------------- what the 3D view draws

/** The place on the model: circles in the wall's plane round the damage's middle, and the damage filled where it goes right through. */
export type DamageDrawn = {
  wall: string; at: [number, number, number]; normal: [number, number, number]; diameter: number; through: boolean;
  /** each step's outer circle, the widest first; empty before a patch is solved, or the width the engineer stated, alone */ circles: number[];
  /** the patch's steps as solids on the side it is cut from, once solved; `normal` then points to that side */ steps: PatchStep[];
};

const unit = (v: number[]): [number, number, number] | null => { const n = Math.hypot(...v); return n > 0 ? [v[0] / n, v[1] / n, v[2] / n] : null; };

/** The way out of a flat wall on a side of it, from the part's map; null for a wall the map gives no normal of. */
export function outOf(map: PartMap | null, wall: string, from: Side): [number, number, number] | null {
  const found = map?.walls.find((w) => w.id === wall) as Record<string, unknown> | undefined;
  const normal = found ? vector(found.normal) : null, own = normal ? unit(normal) : null;
  if (!found || !own) return null;
  const along = isObject(found[from]) ? (found[from] as { along_normal?: unknown }).along_normal : undefined;
  const same = typeof along === "boolean" ? along : from === "side_a";
  return same ? own : [-own[0], -own[1], -own[2]];
}

/** The damage a plan proposes, drawn on the model before anything is solved, with the patch's width where the engineer stated it. */
export function drawnAsk(ask: PartDamageAsk, map: PartMap | null): DamageDrawn | null {
  const { damage, patch } = ask;
  const normal = outOf(map, damage.wall, damage.depth === "through" ? "side_a" : damage.depth.from);
  if (!normal) return null;
  const across = isObject(patch) ? num(patch.across_mm) : null;
  return { wall: damage.wall, at: damage.at_mm as [number, number, number], normal, diameter: damage.diameter_mm, through: damage.depth === "through",
    circles: across !== null && across > damage.diameter_mm ? [across] : [], steps: [] };
}

/** The damage and the patch solved, drawn on the model. */
export function drawnResult(result: DamagedPart, map: PartMap | null): DamageDrawn | null {
  const { damage, patch } = result;
  const normal = outOf(map, damage.wall, patch?.cutFrom ?? damage.from ?? "side_a");
  if (!normal) return null;
  return { wall: damage.wall, at: damage.at_mm as [number, number, number], normal, diameter: damage.diameter, through: damage.through,
    circles: (patch?.eachStep ?? []).map((s) => 2 * s.outer_radius_mm).filter((d) => d > damage.diameter * 1.0001), steps: patch?.eachStep ?? [] };
}

/** A circle in a plane as a closed line of points, for the model's view. */
export function circlePoints(at: readonly number[], normal: readonly number[], diameter: number, segments = 96): [number, number, number][] {
  const n = unit([...normal]) ?? [0, 0, 1];
  const seed = Math.abs(n[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0];
  const u = unit([n[1] * seed[2] - n[2] * seed[1], n[2] * seed[0] - n[0] * seed[2], n[0] * seed[1] - n[1] * seed[0]])!;
  const v = [n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0]];
  const r = diameter / 2;
  return Array.from({ length: segments + 1 }, (_, k) => {
    const a = (2 * Math.PI * k) / segments, c = r * Math.cos(a), s = r * Math.sin(a);
    return [0, 1, 2].map((i) => at[i] + c * u[i] + s * v[i]) as [number, number, number];
  });
}

/** The damage of the last plan still waiting for the engineer's word, as it says it; a sentence that gives no size ("work it again") is
 * said in the unit the part was described in, `inches`. */
export function damageWaiting(proposals: readonly Plan[], inches = false): { asked: PartDamageAsk; inches: boolean } | null {
  return proposals.flatMap((plan) => plan.steps.flatMap((s) => {
    const asked = s.tool === "damage" ? readDamageAsk(s.damage) : null;
    return asked ? [{ asked, inches: saysInches(plan.ask) || (inches && !METRIC.test(plan.ask)) }] : [];
  })).at(-1) ?? null;
}
