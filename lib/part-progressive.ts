// A part followed to failure, as the page says it (ADR-0171 amendment 31, ADR-0205 amendments 3 and 4): the largest force and the first
// ply failure first, then the curve, its stages and each ply's failures. Only shown: every number is the solve's own, or the solve's
// times a unit's exact size where the sentence wrote the pull in inches.

import { shown, type CardVerdict } from "./wing";
import type { PartProgressive, PartPulled, PartResult } from "./studio-api";

/** What of an answer the words of a part followed to failure are read from: a part's result, or an imported model's pull (ADR-0105
 * amendment 9), which holds the same three. */
export type Followed = Pick<PartResult, "analysis" | "progressive" | "checks"> & { mesh?: { elements: number } };
/** The laminates the plies' picture draws: a part's setup, or an imported model's sections with their plies as the file lists them. */
export type Laminates = { regions: { id: string; walls: string[]; plies: { angle_degrees: number; material: string }[] }[] };

/** The units a pull's sentence wrote it in, where they are not N and mm (the planner's `shown_in`). */
export type ShownIn = { force: string; length: string } | null;

const FORCE_IN_N: Record<string, number> = { lbf: 4.4482216152605, kip: 4448.2216152605, kN: 1000 };
const LENGTH_IN_MM: Record<string, number> = { in: 25.4, cm: 10, m: 1000 };

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const angle = (a: number): string => `${a < 0 ? "−" : ""}${shown(Math.abs(a), 3)}`;

/** A force in N, and beside it in the sentence's own unit: "36,510 N (8,207 lbf)". */
export function forceShown(n: number, units: ShownIn = null): string {
  const size = units ? FORCE_IN_N[units.force] : undefined;
  return `${shown(n, 4)} N${units && size ? ` (${shown(n / size, 4)} ${units.force})` : ""}`;
}

/** A move in mm, and beside it in the sentence's own unit: "3.131 mm (0.1233 in)". */
export function moveShown(mm: number, units: ShownIn = null): string {
  const size = units ? LENGTH_IN_MM[units.length] : undefined;
  return `${shown(mm, 4)} mm${units && size ? ` (${shown(mm / size, 4)} ${units.length})` : ""}`;
}

/** A stiffness in N/mm, and beside it in the sentence's own units: "12,310 N/mm (70,280 lbf/in)". */
export function stiffnessShown(nPerMm: number, units: ShownIn = null): string {
  const f = units ? FORCE_IN_N[units.force] : undefined, l = units ? LENGTH_IN_MM[units.length] : undefined;
  return `${shown(nPerMm, 4)} N/mm${units && f && l ? ` (${shown(nPerMm * l / f, 4)} ${units.force}/${units.length})` : ""}`;
}

/** When a stage is reached beside the largest force. */
const WHEN: Record<string, string> = { before: "before the largest force", at: "at the largest force", after: "after the largest force" };

/** One named point of the curve: what happens, the move and the force, and when beside the largest force. */
export type PullStage = { what: string; move: string; force: string; when: string; move_mm: number; force_n: number; peak: boolean;
  /** its number on the curve and in the table, from 1 in the order the solve reached them */
  n: number };
/** One ply of the laminate and each mode it failed in, in the order they began. */
export type PullPly = { ply: number; angle: string; walls: string[]; modes: { mode: string; move: string; force: string; when: string; fibre: boolean }[] };
/** A mesh of the three the largest force was read on. */
export type PullMesh = { size: string; elements: string; largest: string; at: string };

/** A part followed to failure in words. Under a moved support (`pulled`): the largest force and where, the first ply failure, the
 * stiffness it starts at, the curve's points, its stages and each ply's failures. Under loads raised: the factors on the loads. */
export type ProgressiveWords = {
  pulled: boolean;
  /** the answer's lead: "36,510 N at a move of 3.131 mm", or "0.78 of the loads stated" */
  largest: string;
  /** the lead's value alone and what follows it: "36,510 N" and "at a move of 3.131 mm"; "0.7829" and "of the loads stated" */
  value: string; beside: string;
  /** "17,370 N at a move of 1.411 mm"; null where no ply fails */
  first: string | null;
  stiffness: string | null;
  support: string | null;
  settled: boolean;
  /** said where the largest force or load has not settled: what the answer's own check says of it */
  unsettled: string | null;
  /** said on a card where the largest load may read high, where the break starts at one place (ADR-0205 amendment 10) */
  high: string | null;
  /** said where the part buckles before its plies fail, or that is not known: the largest load can be far above what the part carries;
   * `short` for a card, `first` where it buckles first */
  unbuckled: { line: string; short: string; first: string | null } | null;
  curve: { move_mm: number; force_n: number }[];
  stages: PullStage[];
  /** Where that first failure has spread over half of a ply, with its force and move, where it began at one point before. */
  spread: string | null;
  plies: PullPly[];
  meshes: PullMesh[];
  /** the order the plies fail in: "matrix tension in the 90° plies, then …" */
  order: string | null;
  /** the answer's own account, whole */
  says: string;
  law: string;
  /** what the law rests on and leaves out */
  note: string;
  energies: string[];
};

/** The check's name in the part-result (`part_damage.ultimate_check`). */
export const ULTIMATE_CHECK = "ultimate load";
/** The words where the part buckles before its plies fail, or where that is not known (`part_beside` and `part_pressed`, ADR-0202
 * amendments 5 and 7): the check's sentence, a short one for the card, and the factor where it buckles first. */
const unbuckledWords = (result: Followed): { line: string; short: string; first: string | null } | null => {
  const check = result.checks.find((c) => c.name === "buckling" && !c.passed);
  if (!check) return null;
  const at = check.run === true && (check.first || (check.factor ?? 2) <= 1) && check.factor
    ? `${check.settled === false ? "no more than " : ""}${shown(check.factor, 3)}` : null;
  const of = check.case ? `load case ${check.case}` : result.progressive?.raised === "moves" ? "the move stated" : "the loads stated";
  return { line: `${capital(check.says)}.`, first: at ? `It buckles first, at ${at} of ${of}` : null,
    short: at ? `It buckles first, at ${at} of ${of}.` : check.run === true ? "Whether it buckles first is not known from this mesh."
      : "It is pushed, and whether it buckles first was not checked." };
};

/** An answer kept from before it said whether its break starts at one place: read from its check of the stress at holes and from the
 * modes that began in part of its elements, so that it is never shown as settled (ADR-0205 amendment 10). */
const ONE_PLACE_WARNING = "The break starts at one place, as at a hole, a notch, a corner or a grip, where the largest load may read high, by about 70 % on one plate checked and maybe more on others, so it is not settled.";
const keptUneven = (result: Followed, found: PartProgressive): boolean =>
  found.law === "crack band" && found.break_starts_at_one_place === undefined
  && (result.checks.some((c) => c.name === "stress at holes") || (found.events_not_listed ?? 0) > 0 || found.events.some((e) => result.mesh !== undefined && e.elements !== undefined && e.elements < result.mesh.elements));

// a part's matrix energies are a crack's opening and sliding; a file states them for Hashin's tension and compression (ADR-0105 amendment 2)
const ENERGY_KEYS: [string, string][] = [["fibre_tension_kj_m2", "fibre tension"], ["fibre_compression_kj_m2", "fibre compression"],
  ["matrix_mode_one_kj_m2", "matrix mode one"], ["matrix_mode_two_kj_m2", "matrix mode two"],
  ["matrix_tension_kj_m2", "matrix tension"], ["matrix_compression_kj_m2", "matrix compression"]];

function energiesWords(found: PartProgressive): string[] {
  return (found.fracture_energies ?? []).map((e) => {
    const values = ENERGY_KEYS.flatMap(([key, name]) => (typeof e[key] === "number" ? [`${name} ${shown(e[key] as number, 4)}`] : []));
    return `${e.material}: ${values.join(", ")} kJ/m²${e.from ? `, from ${e.from}` : ", as stated"}`;
  });
}

/** Each ply's failures, plies in the laminate's order from side A, modes in the order they began. */
function pliesOf(found: PartProgressive, units: ShownIn, walls: string[] | null = null): PullPly[] {
  const plies = new Map<number, PullPly>();
  for (const e of found.events) {
    if (walls && !e.walls.some((w) => walls.includes(w))) continue;
    const row = plies.get(e.ply) ?? { ply: e.ply, angle: angle(e.angle_degrees), walls: [], modes: [] };
    for (const w of e.walls) if (!row.walls.includes(w)) row.walls.push(w);
    if (!row.modes.some((m) => m.mode === e.mode)) {
      row.modes.push({ mode: e.mode, move: e.move_mm === undefined ? `${shown(e.factor, 4)} of the loads` : moveShown(e.move_mm, units),
        force: e.force_n === undefined ? "–" : forceShown(e.force_n, units), when: WHEN[e.when ?? ""] ?? "", fibre: e.mode.startsWith("fibre") });
    }
    plies.set(e.ply, row);
  }
  return [...plies.values()].sort((a, b) => a.ply - b.ply);
}

/** The order of failure, each mode and angle once, in the order the solve met them (its events are in that order: past the largest
 * force a move can be smaller than the one before it). */
function orderOf(found: PartProgressive): string | null {
  const said: string[] = [];
  for (const e of found.events) {
    const words = `${e.mode} in the ${angle(e.angle_degrees)}° plies`;
    if (!said.includes(words)) said.push(words);
  }
  return said.length ? said.join(", then ") : null;
}

export function progressiveWords(result: Followed, units: ShownIn = null): ProgressiveWords | null {
  const found = result.analysis === "progressive" ? result.progressive : undefined;
  if (!found) return null;
  const check = result.checks.find((c) => c.name === ULTIMATE_CHECK);
  const kept = keptUneven(result, found), reached = found.first_failure_factor !== null;
  const settled = found.ultimate_settled === true && !kept;
  const unsettled = settled ? null : kept && reached ? ONE_PLACE_WARNING : check ? `${capital(check.says)}.` : "The largest load has not settled on this mesh.";
  const high = (found.break_starts_at_one_place || kept) && reached ? "It may read high, as the break starts at one place." : null;
  const pulled: PartPulled | undefined = found.raised === "moves" ? found.moved?.[0] : undefined;
  const base = { settled, unsettled, high, unbuckled: unbuckledWords(result), plies: pliesOf(found, units), order: orderOf(found), says: kept && reached ? ONE_PLACE_WARNING : found.says, law: found.law,
    note: PROGRESSIVE_NOTES[found.law] ?? PROGRESSIVE_NOTES["ply discount"], energies: energiesWords(found) };
  if (!pulled) {
    const f = found.first_failure_factor, u = found.ultimate_factor;
    return { ...base, pulled: false, largest: u === null ? "not reached within the solves" : `${shown(u, 4)} of the loads stated`,
      value: u === null ? "–" : shown(u, 4), beside: "of the loads stated",
      first: f === null ? null : `${shown(f, 4)} of the loads stated`, spread: null, stiffness: null, support: null, curve: [], stages: [], meshes: [] };
  }
  const at = (p: { move_mm: number; force_n: number }) => `${forceShown(p.force_n, units)} at a move of ${moveShown(p.move_mm, units)}`;
  return {
    ...base, pulled: true, support: pulled.support,
    largest: at({ move_mm: pulled.at_move_mm, force_n: pulled.largest_force_n }),
    value: forceShown(pulled.largest_force_n, units), beside: `at a move of ${moveShown(pulled.at_move_mm, units)}`,
    first: pulled.first_failure ? at(pulled.first_failure) : null, spread: spreadOf(found.stages, at),
    stiffness: pulled.start_stiffness_n_per_mm === null ? null : stiffnessShown(pulled.start_stiffness_n_per_mm, units),
    curve: pulled.curve,
    stages: (found.stages ?? []).map((s, k) => ({ what: capital(s.what), move: moveShown(s.move_mm, units), force: forceShown(s.force_n, units),
      when: WHEN[s.when ?? ""] ?? "", move_mm: s.move_mm, force_n: s.force_n, peak: s.what === "the largest force", n: k + 1 })),
    meshes: (found.meshes ?? []).map((m) => ({ size: `${shown(m.size_mm, 3)} mm`, elements: m.elements.toLocaleString("en-US"),
      largest: forceShown(m.largest_force_n, units), at: moveShown(m.at_move_mm, units) })),
  };
}

/** Where the first ply failure has spread: the first stage at which a mode has begun over half of a ply, with its force and its move. The
 * first ply failure is at one point, the worst, which a finer mesh finds sooner; this is the force a test's curve bends at (ADR-0205
 * amendment 6). Null where the failure begins over the whole ply at once, or never spreads. */
const spreadOf = (stages: PartProgressive["stages"], at: (p: { move_mm: number; force_n: number }) => string): string | null => {
  const spread = (stages ?? []).find((s) => s.what.includes("has begun over half of"));
  return spread ? `${spread.what} at ${at(spread)}` : null;
};

/** What following a part to failure rests on and leaves out, by its law, said under its answer (the planner's `PROGRESSIVE_BASIS`). */
export const PROGRESSIVE_NOTES: Record<string, string> = {
  "crack band": "Each ply fails by Hashin's modes and softens by its fracture energy over its element's size (a crack band). Small displacements, and no delamination between plies.",
  "ply discount": "Each ply fails by Hashin's modes and is discounted where it failed (a ply discount), so the ultimate load can hang on the element size. Small displacements, and no delamination between plies.",
};

/** A question that asks what a part followed to failure answers: its ultimate or largest load, its curve, its stages. */
export const ASKS_ULTIMATE = /\b(?:ultimate|peak|largest|maximum|max|highest|failure|breaking|collapse)\s+(?:load|force|pull|strength)\b|\b(?:progressive|post[-\s]?failure|last[-\s]ply)\b|\bload[-\s–](?:displacement|deflection|extension)\b|\b(?:force|load)\s+(?:against|versus|vs\.?)\s+(?:displacement|extension|move\w*)\b|\bcarr(?:y|ies)\s+(?:at\s+most|before)\b|\b(?:breaks?|ruptures?)\b|\bto\s+failure\b|\bfirst\s+(?:damage|ply\s+failure)\b|\border\s+of\s+failure\b|\bstages?\b|\bcurve\b/;
/** A question that asks the stiffness the pull starts at. */
export const ASKS_PULL_STIFFNESS = /\b(?:initial|start\w*|axial|tensile|elastic)\s+stiffness\b|\bstiffness\b/;

/** A part's sentence of its pull as an imported file's model is spoken of (ADR-0105 amendment 2). */
export const asModel = (words: string): string => words.replace(/\bthe part\b/g, "the model").replace(/\bThe part\b/g, "The model");
/** What the chat's routes need of an imported model's pull: whether one is on the page, and whether it has a start stiffness to say. */
export function pullState(pull: (Followed & { shown_in: ShownIn }) | null): { stiffness: boolean } | null {
  const words = pull ? progressiveWords(pull, pull.shown_in) : null;
  return words && words.pulled ? { stiffness: words.stiffness !== null } : null;
}

/** The card's verdict of a part followed to failure: the largest force and its move, then the first ply failure, and whether the
 * largest has settled. Under loads raised it holds where the part carries the loads stated and more, settled. */
export function progressiveVerdict(p: ProgressiveWords, factor: number | null): CardVerdict {
  const first = p.first ? ` First ply failure at ${p.first}.` : "";
  const open = (p.settled ? "" : p.meshes.length ? ` Not settled on ${p.meshes.length} meshes.` : " Not settled on this mesh.")
    + (p.high ? ` ${p.high}` : "") + (p.unbuckled ? ` ${p.unbuckled.short}` : "");
  if (p.pulled) {
    return { lead: p.settled ? "Followed to failure." : "Not settled yet.", text: `Largest force on ${p.support} `, value: p.value, after: ` ${p.beside}.${first}${open}`, tone: "none" };
  }
  const tone = factor === null || !p.settled || p.unbuckled ? "none" : factor >= 1 ? "holds" : "past";
  return { lead: factor !== null && factor < 1 ? "Fails." : p.settled ? "Followed to failure." : "Not settled yet.", text: "The part carries at most ", value: p.value,
    after: ` ${p.beside}.${first}${open}`, tone: factor !== null && factor < 1 ? "past" : tone };
}

/** Units a question names for its answer, where it names pounds or inches. */
export const unitsAsked = (question: string): ShownIn =>
  (/\b(?:lbf?|lbs|pounds?|kips?|inch(?:es)?|psi|ksi|msi)\b|\d\s*in\b/i.test(question) ? { force: "lbf", length: "in" } : null);

const ASKS_ORDER = /\b(?:order|sequence|stages?)\b|\bwhich\s+plies\b|\bwhat\s+fails?\s+(?:next|last|after)\b/;
const ASKS_FIRST = /\bfirst\s+(?:damage|ply|failure|crack\w*)\b|\bonset\b|\binitiat\w+\b|\b(?:begins?|starts?)\s+to\s+(?:fail|crack|soften)\b/;
const ASKS_BENDING = /\b(?:bending|flexural|flexure|beam)\b|\bei\b/;

/** Whether a question on a part followed to failure asks what following it found: its largest force or load, its curve, its first
 * failure, the order its plies fail in, or the stiffness a pull starts at. Anything else is the static answer's to say. */
export const asksOfFailure = (question: string, p: Pick<ProgressiveWords, "stiffness">): boolean => {
  const q = question.toLowerCase();
  return ASKS_ULTIMATE.test(q) || ASKS_ORDER.test(q) || (p.stiffness !== null && ASKS_PULL_STIFFNESS.test(q) && !ASKS_BENDING.test(q));
};

/** Under a value read from the fields of an imported model that was followed to failure (ADR-0105 amendment 2): the fields are its
 * first solve, at the whole move the file states with no ply failed, which the model may not reach; the pull's largest force is beside it. */
export const firstSolveNote = (p: ProgressiveWords): string =>
  `From the model’s first solve, at the whole move stated with no ply failed. Followed to failure, its largest force is ${p.largest}${p.settled ? "" : ", not settled"}.${p.high ? ` ${p.high}` : ""}`;

/** A question of the first failure in a customer's plainer words, or of the peak alone ("is the peak settled?"), beside those above. */
const ASKS_FIRST_PLAINLY = /\bfails?\s+first\b|\bfirst\s+(?:to\s+)?fail\w*\b|\bwhen\s+(?:does|will|did)\s+(?:it|the\s+\w+)\s+(?:first\s+)?(?:fail|break|crack)\b/;
const HOW_STIFF = /\bhow\s+stiff\b/;
const ASKS_PEAK_ALONE = /\b(?:peak|ultimate)\b(?!\s+(?:stress|strain|displacement|deflection|index|value)\w*)/;
/** Whether a question on an imported model followed to failure is the pull's to answer (ADR-0105 amendment 2): what `asksOfFailure`
 * reads, and the first failure or the peak asked plainly. The model's fields beside the pull are its first solve, with no ply failed,
 * so their first ply failure is another criterion's on another state; a question that names a criterion or asks why is still theirs. */
export const asksOfPull = (question: string, p: Pick<ProgressiveWords, "stiffness">): boolean => {
  const q = question.toLowerCase();
  return asksOfFailure(question, p) || ASKS_FIRST.test(q) || ASKS_FIRST_PLAINLY.test(q) || ASKS_PEAK_ALONE.test(q) || (p.stiffness !== null && HOW_STIFF.test(q));
};

/** The answer to a question on a part followed to failure (ADR-0171 amendment 31): the largest force and the first ply failure lead,
 * then the stiffness, the order of failure, what stands against the largest force, and where the curve is. A question that asks the
 * stiffness, the first failure or the order leads with that; the first failure's lead gives both where it begins, at one point, and where
 * it has spread, since the point's own force falls on a finer mesh (ADR-0205 amendment 6). With `short`, for a heading of few characters, the
 * second is the first line under it. */
export function progressiveAnswer(p: ProgressiveWords, question: string, short = false): { heading: string; more: string[]; note: string } {
  const q = question.toLowerCase();
  const largest = `${p.pulled ? `Largest force on ${p.support}` : "The part carries at most"} ${p.largest}${p.settled ? "" : p.pulled ? ", on this mesh: not settled" : ": not settled"}`;
  const first = p.first ? `First ply failure: ${p.first}` : "No ply fails within what was stated";
  const spread = p.first && p.spread ? `That is at the worst point of a ply. ${capital(p.spread)}` : null;
  const stiffness = p.stiffness ? `The part starts at a stiffness of ${p.stiffness}` : null;
  const order = p.order ? `Order of failure: ${p.order}` : null;
  const curve = p.pulled ? `The curve of ${p.support}'s force against its move, its stages and each ply's failures are in the details.` : null;
  const stages = p.stages.map((s) => `${s.what}: ${s.force} at a move of ${s.move}${s.when && !s.peak ? `, ${s.when}` : ""}.`);
  // a pushed part's buckling not checked is said first: it can put the largest load far too high (ADR-0202 amendment 5)
  const rest = (...lead: (string | null)[]) => [...(p.unbuckled ? [p.unbuckled.line] : []), ...lead.flatMap((l) => (l ? [`${l}.`] : [])), ...(p.unsettled ? [p.unsettled] : []), ...(curve ? [curve] : [])];
  if (stiffness && (ASKS_PULL_STIFFNESS.test(q) || HOW_STIFF.test(q)) && !ASKS_BENDING.test(q)) return { heading: stiffness, more: rest(largest, first, spread), note: p.note };
  if (order && ASKS_ORDER.test(q)) return { heading: order, more: [...stages, ...rest(largest)], note: p.note };
  if (p.first && (ASKS_FIRST.test(q) || ASKS_FIRST_PLAINLY.test(q)) && !/\b(?:ultimate|peak|largest|maximum)\b/.test(q)) {
    return p.spread && !short ? { heading: `${first}, at the worst point of a ply; ${p.spread}`, more: rest(largest, stiffness, order), note: p.note }
      : { heading: first, more: rest(spread, largest, stiffness, order), note: p.note };
  }
  // where it buckles first, that is the load it carries, and its plies' largest is said under it (ADR-0202 amendment 7)
  if (p.unbuckled?.first) return { heading: p.unbuckled.first, more: rest(`Its plies alone: ${largest.charAt(0).toLowerCase()}${largest.slice(1)}`, first, spread, stiffness, order), note: p.note };
  return { heading: largest, more: rest(first, spread, stiffness, order), note: p.note };
}

/** The same answer as the workspace chat says it of an imported model (ADR-0105 amendment 2): spoken of as a model, under a title short
 * enough for a chat's heading (60 characters), with the whole sentence first below it where the title had to be cut. */
export function importedPullAnswer(p: ProgressiveWords, question: string): { title: string; lines: string[]; note: string } {
  const said = progressiveAnswer(p, question, true);
  const heading = asModel(said.heading), more = said.more.map(asModel);
  if (heading.length <= 60) return { title: heading, lines: more, note: said.note };
  const title = heading.startsWith("Order of failure") ? "Order of failure" : heading.startsWith("First ply failure") ? "First ply failure"
    : heading.startsWith("Largest force") ? `Largest force ${p.value}${p.settled ? "" : ": not settled"}` : "Start stiffness";
  return { title: title.length <= 60 ? title : "Largest force", lines: [`${heading}.`, ...more], note: said.note };
}

/** A pull's curve as a graph draws it (ADR-0172 amendment 22): the support's force against its move on the way up to the largest
 * force and past it, and each stage's number where it is reached (stages reached at one point share a mark). In N and mm, or in the
 * units the pull's sentence wrote: the solve's own points, times a unit's exact size. */
export type PullGraph = { force: string; move: string; rising: { x: number; y: number }[]; falling: { x: number; y: number }[];
  /** `under` where the stage is reached past the largest force: its number is written under the falling line, clear of the rising one */
  marks: { x: number; y: number; text: string; peak: boolean; under: boolean }[];
  /** the largest move the curve reaches */
  reach: number; alt: string };

const sizes = (units: ShownIn): { f: number; l: number; force: string; move: string } => {
  const f = units ? FORCE_IN_N[units.force] : undefined, l = units ? LENGTH_IN_MM[units.length] : undefined;
  return units && f && l ? { f, l, force: units.force, move: units.length } : { f: 1, l: 1, force: "N", move: "mm" };
};
/** The curve's point of the largest force: the first of them. */
const topOf = (curve: { force_n: number }[]): number => curve.reduce((best, p, k) => (p.force_n > curve[best].force_n ? k : best), 0);

export function pullGraph(p: ProgressiveWords, units: ShownIn = null): PullGraph | null {
  if (!p.pulled || p.curve.length < 2) return null;
  const { f, l, force, move } = sizes(units);
  const at = (q: { move_mm: number; force_n: number }) => ({ x: q.move_mm / l, y: q.force_n / f });
  const top = topOf(p.curve);
  const marks: PullGraph["marks"] = [];
  for (const s of p.stages) {
    const here = at(s), same = marks.find((m) => m.x === here.x && m.y === here.y);
    if (same) { same.text += `, ${s.n}`; same.peak ||= s.peak; } else marks.push({ ...here, text: String(s.n), peak: s.peak, under: s.when === WHEN.after });
  }
  return { force, move, rising: p.curve.slice(0, top + 1).map(at), falling: p.curve.slice(top).map(at), marks,
    reach: Math.max(...p.curve.map((q) => q.move_mm)) / l,
    alt: `The force on ${p.support} against its move, in ${force} against ${move}: it rises to ${p.largest}${p.curve.length - 1 > top ? ", then falls" : ""}.${
      p.stages.length ? ` ${p.stages.length} stage${p.stages.length === 1 ? " is" : "s are"} numbered on it, as in the table of stages.` : ""}` };
}

/** The curve's own point nearest a move pointed at on the graph: on the way up where the move is no more than the largest force's,
 * past the largest force beyond it. Never a value between two points. */
export function pullNear(p: ProgressiveWords, units: ShownIn, x: number): { x: number; y: number; said: string } | null {
  if (!p.pulled || !p.curve.length) return null;
  const { f, l } = sizes(units), top = topOf(p.curve);
  const from = x * l <= p.curve[top].move_mm ? 0 : top, to = from === 0 ? top : p.curve.length - 1;
  let best = from;
  for (let k = from; k <= to; k += 1) if (Math.abs(p.curve[k].move_mm - x * l) < Math.abs(p.curve[best].move_mm - x * l)) best = k;
  const q = p.curve[best];
  return { x: q.move_mm / l, y: q.force_n / f,
    said: `${forceShown(q.force_n, units)} at a move of ${moveShown(q.move_mm, units)}${best === top ? ", the largest force" : best > top ? ", past the largest force" : ""}` };
}

/** One ply of a laminate drawn: how far it failed, the modes it failed in and the whole of it in words. */
export type PullStackPly = { ply: number; angle: string; degrees: number; material: string; state: "sound" | "matrix" | "fibre"; modes: PullPly["modes"]; said: string };
/** A region's laminate with what following the part to failure found in each ply (ADR-0172 amendment 22): the plies in the layup's
 * order, ply 1 first, each sound, failed in its matrix alone, or in its fibres. */
export type PullStack = { region: string; walls: string[]; plies: PullStackPly[]; says: string };

/** Each region's laminate as the setup solved holds it, with each ply's failures on that region's walls. A region none of whose
 * plies failed is drawn too: that they did not fail is part of the answer. */
export function pullStacks(result: Followed, setup: Laminates | null, units: ShownIn = null): PullStack[] {
  const found = result.analysis === "progressive" ? result.progressive : undefined;
  if (!found || !setup) return [];
  return setup.regions.filter((r) => r.plies.length).map((r) => {
    const failed = pliesOf(found, units, r.walls);
    const plies = r.plies.map((ply, k): PullStackPly => {
      const modes = failed.find((row) => row.ply === k + 1)?.modes ?? [];
      const state = modes.some((m) => m.fibre) ? "fibre" : modes.length ? "matrix" : "sound";
      const began = modes.map((m) => `${m.mode} from ${m.force === "–" ? m.move : `a move of ${m.move}`}${m.when ? `, ${m.when}` : ""}`);
      return { ply: k + 1, angle: angle(ply.angle_degrees), degrees: ply.angle_degrees, material: ply.material, state, modes,
        said: `Ply ${k + 1}, ${angle(ply.angle_degrees)}°: ${began.length ? began.join("; ") : "did not fail"}` };
    });
    const fibre = plies.filter((q) => q.state === "fibre").length, matrix = plies.filter((q) => q.state === "matrix").length;
    const parts = [...(fibre ? [`${fibre} in ${fibre === 1 ? "its" : "their"} fibres`] : []), ...(matrix ? [`${matrix} in ${matrix === 1 ? "its" : "their"} matrix alone`] : [])];
    return { region: r.id, walls: r.walls, plies,
      says: fibre + matrix ? `${fibre + matrix} of ${plies.length} plies failed: ${parts.join(", ")}.` : `None of its ${plies.length} plies failed.` };
  });
}
