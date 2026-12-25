// A part followed to failure, as the page says it (ADR-0171 amendment 31, ADR-0205 amendments 3 and 4): the largest force and the first
// ply failure first, then the curve, its stages and each ply's failures. Only shown: every number is the solve's own, or the solve's
// times a unit's exact size where the sentence wrote the pull in inches.

import { shown, type CardVerdict } from "./wing";
import type { PartProgressive, PartPulled, PartResult } from "./studio-api";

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
export type PullStage = { what: string; move: string; force: string; when: string; move_mm: number; force_n: number; peak: boolean };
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
  curve: { move_mm: number; force_n: number }[];
  stages: PullStage[];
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

const ENERGY_KEYS: [string, string][] = [["fibre_tension_kj_m2", "fibre tension"], ["fibre_compression_kj_m2", "fibre compression"],
  ["matrix_mode_one_kj_m2", "matrix mode one"], ["matrix_mode_two_kj_m2", "matrix mode two"]];

function energiesWords(found: PartProgressive): string[] {
  return (found.fracture_energies ?? []).map((e) => {
    const values = ENERGY_KEYS.flatMap(([key, name]) => (typeof e[key] === "number" ? [`${name} ${shown(e[key] as number, 4)}`] : []));
    return `${e.material}: ${values.join(", ")} kJ/m²${e.from ? `, from ${e.from}` : ", as stated"}`;
  });
}

/** Each ply's failures, plies in the laminate's order from side A, modes in the order they began. */
function pliesOf(found: PartProgressive, units: ShownIn): PullPly[] {
  const plies = new Map<number, PullPly>();
  for (const e of found.events) {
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

export function progressiveWords(result: PartResult, units: ShownIn = null): ProgressiveWords | null {
  const found = result.analysis === "progressive" ? result.progressive : undefined;
  if (!found) return null;
  const check = result.checks.find((c) => c.name === ULTIMATE_CHECK);
  const settled = found.ultimate_settled === true;
  const unsettled = settled ? null : check ? `${capital(check.says)}.` : "The largest load has not settled on this mesh.";
  const pulled: PartPulled | undefined = found.raised === "moves" ? found.moved?.[0] : undefined;
  const base = { settled, unsettled, plies: pliesOf(found, units), order: orderOf(found), says: found.says, law: found.law,
    note: PROGRESSIVE_NOTES[found.law] ?? PROGRESSIVE_NOTES["ply discount"], energies: energiesWords(found) };
  if (!pulled) {
    const f = found.first_failure_factor, u = found.ultimate_factor;
    return { ...base, pulled: false, largest: u === null ? "not reached within the solves" : `${shown(u, 4)} of the loads stated`,
      value: u === null ? "–" : shown(u, 4), beside: "of the loads stated",
      first: f === null ? null : `${shown(f, 4)} of the loads stated`, stiffness: null, support: null, curve: [], stages: [], meshes: [] };
  }
  const at = (p: { move_mm: number; force_n: number }) => `${forceShown(p.force_n, units)} at a move of ${moveShown(p.move_mm, units)}`;
  return {
    ...base, pulled: true, support: pulled.support,
    largest: at({ move_mm: pulled.at_move_mm, force_n: pulled.largest_force_n }),
    value: forceShown(pulled.largest_force_n, units), beside: `at a move of ${moveShown(pulled.at_move_mm, units)}`,
    first: pulled.first_failure ? at(pulled.first_failure) : null,
    stiffness: pulled.start_stiffness_n_per_mm === null ? null : stiffnessShown(pulled.start_stiffness_n_per_mm, units),
    curve: pulled.curve,
    stages: (found.stages ?? []).map((s) => ({ what: capital(s.what), move: moveShown(s.move_mm, units), force: forceShown(s.force_n, units),
      when: WHEN[s.when ?? ""] ?? "", move_mm: s.move_mm, force_n: s.force_n, peak: s.what === "the largest force" })),
    meshes: (found.meshes ?? []).map((m) => ({ size: `${shown(m.size_mm, 3)} mm`, elements: m.elements.toLocaleString("en-US"),
      largest: forceShown(m.largest_force_n, units), at: moveShown(m.at_move_mm, units) })),
  };
}

/** What following a part to failure rests on and leaves out, by its law, said under its answer (the planner's `PROGRESSIVE_BASIS`). */
export const PROGRESSIVE_NOTES: Record<string, string> = {
  "crack band": "Each ply fails by Hashin's modes and softens by its fracture energy over its element's size (a crack band). Small displacements, and no delamination between plies.",
  "ply discount": "Each ply fails by Hashin's modes and is discounted where it failed (a ply discount), so the ultimate load can hang on the element size. Small displacements, and no delamination between plies.",
};

/** A question that asks what a part followed to failure answers: its ultimate or largest load, its curve, its stages. */
export const ASKS_ULTIMATE = /\b(?:ultimate|peak|largest|maximum|max|highest|failure|breaking|collapse)\s+(?:load|force|pull|strength)\b|\b(?:progressive|post[-\s]?failure|last[-\s]ply)\b|\bload[-\s–](?:displacement|deflection|extension)\b|\b(?:force|load)\s+(?:against|versus|vs\.?)\s+(?:displacement|extension|move\w*)\b|\bcarr(?:y|ies)\s+(?:at\s+most|before)\b|\b(?:breaks?|ruptures?)\b|\bto\s+failure\b|\bfirst\s+(?:damage|ply\s+failure)\b|\border\s+of\s+failure\b|\bstages?\b|\bcurve\b/;
/** A question that asks the stiffness the pull starts at. */
export const ASKS_PULL_STIFFNESS = /\b(?:initial|start\w*|axial|tensile|elastic)\s+stiffness\b|\bstiffness\b/;

/** The card's verdict of a part followed to failure: the largest force and its move, then the first ply failure, and whether the
 * largest has settled. Under loads raised it holds where the part carries the loads stated and more, settled. */
export function progressiveVerdict(p: ProgressiveWords, factor: number | null): CardVerdict {
  const first = p.first ? ` First ply failure at ${p.first}.` : "";
  const open = p.settled ? "" : p.meshes.length ? ` Not settled on ${p.meshes.length} meshes.` : " Not settled on this mesh.";
  if (p.pulled) {
    return { lead: p.settled ? "Followed to failure." : "Not settled yet.", text: `Largest force on ${p.support} `, value: p.value, after: ` ${p.beside}.${first}${open}`, tone: "none" };
  }
  const tone = factor === null || !p.settled ? "none" : factor >= 1 ? "holds" : "past";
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
export const asksOfFailure = (question: string, p: ProgressiveWords): boolean => {
  const q = question.toLowerCase();
  return ASKS_ULTIMATE.test(q) || ASKS_ORDER.test(q) || (p.stiffness !== null && ASKS_PULL_STIFFNESS.test(q) && !ASKS_BENDING.test(q));
};

/** The answer to a question on a part followed to failure (ADR-0171 amendment 31): the largest force and the first ply failure lead,
 * then the stiffness, the order of failure, what stands against the largest force, and where the curve is. A question that asks the
 * stiffness, the first failure or the order leads with that. */
export function progressiveAnswer(p: ProgressiveWords, question: string): { heading: string; more: string[]; note: string } {
  const q = question.toLowerCase();
  const largest = `${p.pulled ? `Largest force on ${p.support}` : "The part carries at most"} ${p.largest}${p.settled ? "" : p.pulled ? ", on this mesh: not settled" : ": not settled"}`;
  const first = p.first ? `First ply failure: ${p.first}` : "No ply fails within what was stated";
  const stiffness = p.stiffness ? `The part starts at a stiffness of ${p.stiffness}` : null;
  const order = p.order ? `Order of failure: ${p.order}` : null;
  const curve = p.pulled ? `The curve of ${p.support}'s force against its move, its stages and each ply's failures are in the details.` : null;
  const stages = p.stages.map((s) => `${s.what}: ${s.force} at a move of ${s.move}${s.when && !s.peak ? `, ${s.when}` : ""}.`);
  const rest = (...lead: (string | null)[]) => [...lead.flatMap((l) => (l ? [`${l}.`] : [])), ...(p.unsettled ? [p.unsettled] : []), ...(curve ? [curve] : [])];
  if (stiffness && ASKS_PULL_STIFFNESS.test(q) && !ASKS_BENDING.test(q)) return { heading: stiffness, more: rest(largest, first), note: p.note };
  if (order && ASKS_ORDER.test(q)) return { heading: order, more: [...stages, ...rest(largest)], note: p.note };
  if (p.first && ASKS_FIRST.test(q) && !/\b(?:ultimate|peak|largest|maximum)\b/.test(q)) return { heading: first, more: rest(largest, stiffness, order), note: p.note };
  return { heading: largest, more: rest(first, stiffness, order), note: p.note };
}
