/**
 * The part's page (ADR-0172): any part read from a STEP file, drawn with what each wall is, planned from the engineer's sentence and
 * solved. These are its words and colours, read from what the fea package answered (the map, its drawing, the setup's check, the
 * part-result); nothing here computes a result (ADR-0001). Pure, so `tests/part-page.test.ts` holds it.
 */
import { askedLevel, askForNumber, levelWords, multipleOf, namesLevel, quantitiesIn, type AskedLevel, type Dimension } from "./asked-level";
import type { CardVerdict } from "./wing";
import { MATERIAL_NAMES, shown } from "./wing";
import { marginRgb } from "./wing-model";
import { marginWords } from "./result-failure";
import { customerText } from "./studio-copy";
import { askedStress, inPlies, pliesWords, stressWords, type AskedStress } from "./asked-stress";
import { PART_STRESS_KEYS } from "./studio-api";
import type { PartCheck, PartFirstPlyFailure, PartLoad, PartMap, PartNotKnown, PartRegion, PartProbeHeight, PartResult, PartResultProbe, PartResultWall, PartSetup, PartSolve, PartStanding, PartStressAt, PartStressKey, PartWall, Plan } from "./studio-api";
import type { PlanAnswer } from "./plan-kinds";
import { asksOfFailure, progressiveAnswer, progressiveVerdict, progressiveWords, unitsAsked, type ProgressiveWords, type ShownIn } from "./part-progressive";

/** The quiet tones the walls are drawn in by role, in the order the roles first appear in the map: greys with a little colour, so the
 * part reads as its parts without any one of them standing out. */
export const ROLE_TONES: readonly (readonly [number, number, number])[] = [
  [128, 142, 163], [146, 158, 136], [166, 152, 138], [140, 135, 165], [134, 160, 156], [165, 139, 146],
];
/** A wall the result does not reach (no ratio): the wing's grey of no result. */
export const UNSOLVED_RGB: readonly [number, number, number] = [204, 208, 214];

/** Each role's tone, by the order the roles first appear among the walls. */
export function roleTones(map: PartMap): Map<string, readonly [number, number, number]> {
  const tones = new Map<string, readonly [number, number, number]>();
  for (const wall of map.walls) if (!tones.has(wall.role.is)) tones.set(wall.role.is, ROLE_TONES[tones.size % ROLE_TONES.length]);
  return tones;
}

/** A wall's colour once solved: its strength used, one over its lowest strength ratio, on the scale the wing's 3D view uses (red past
 * 100 %, a ply fails); grey where the result has no ratio for it. */
export function usedRgb(wall: PartResultWall | undefined): readonly [number, number, number] {
  const r = wall?.lowest_strength_ratio;
  return r === null || r === undefined || !Number.isFinite(r) || r <= 0 ? UNSOLVED_RGB : marginRgb(r - 1);
}

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
/** How a support holds its edges in words: clamped and pinned as named; an edge held in some freedoms, by them ("Held in z"); a
 * symmetry plane by its normal when the setup names it, or by the freedoms the result names (ADR-0193). */
export function holdWords(s: { holds: string; freedoms?: readonly string[]; normal?: string; moves_mm?: readonly number[] }): string {
  const moved = s.moves_mm?.some((v) => v !== 0) ? `, moved (${s.moves_mm.map((v) => shown(v, 4)).join(", ")}) mm` : ""; // ADR-0193 am. 2
  if (s.holds === "symmetry") return (s.normal ? `Symmetry plane, normal ${s.normal}` : s.freedoms?.length ? `Symmetry plane, held in ${s.freedoms.join(", ")}` : "Symmetry plane") + moved;
  if (s.holds === "held" && s.freedoms?.length) return `Held in ${s.freedoms.join(", ")}${moved}`;
  return capital(s.holds) + moved;
}

/** A wall as the page names it: its id, and the file's name for it when the file has one. */
export function wallName(wall: Pick<PartWall, "id" | "name"> | undefined, id = wall?.id ?? ""): string {
  return wall?.name ? `${id} (${wall.name})` : id;
}

/** What a wall picked on the model says: its id, the file's name for it and its role, each as the reader found it. */
export function wallWords(wall: PartWall): { title: string; lines: string[] } {
  const lines = [
    wall.name ? `Named “${wall.name}” in the file` : "No name in the file",
    `${capital(wall.role.is)}${wall.role.why ? `: ${wall.role.why}` : ""}`,
    `${capital(wall.shape.is)}, ${wall.size_mm.map((v) => shown(v, 4)).join(" × ")} mm${wall.thickness_mm ? `, ${shown(wall.thickness_mm, 3)} mm thick` : ""}`,
  ];
  return { title: wall.id, lines };
}

/** A list of walls in few words: "W1", "W1 and W2", "W1, W2 and W3", or "W1 to W9" for a run of four or more. */
export function wallList(ids: readonly string[]): string {
  if (ids.length === 0) return "–";
  const numbered = ids.map((id) => /^W(\d+)$/.exec(id)?.[1]).map(Number);
  const run = ids.length >= 4 && numbered.every((n, i) => Number.isInteger(n) && (i === 0 || n === numbered[i - 1] + 1));
  if (run) return `${ids[0]} to ${ids[ids.length - 1]}`;
  return ids.length === 1 ? ids[0] : `${ids.slice(0, -1).join(", ")} and ${ids[ids.length - 1]}`;
}

const CRITERIA: Record<string, string> = { max_stress: "maximum stress", max_strain: "maximum strain", tsai_hill: "Tsai-Hill", tsai_wu: "Tsai-Wu", hashin: "Hashin" };
/** A criterion in words. */
export const criterionWords = (id: string | null | undefined): string => (id ? CRITERIA[id] ?? id.replace(/_/g, " ") : "–");
const materialName = (id: string): string => MATERIAL_NAMES[id] ?? id;
const angle = (a: number): string => `${a < 0 ? "−" : ""}${shown(Math.abs(a), 3)}`;

/** A region's plies as a layup: the angles from side A, written once with "s" when the second half mirrors the first; a sandwich core
 * layer as "core" and its thickness (ADR-0169 amendment 14). */
export function layupWords(plies: readonly { angle_degrees: number; core?: string; thickness_mm?: number }[]): string {
  const words = plies.map((p) => (typeof p.core === "string" ? `core ${shown(p.thickness_mm ?? 0, 4)} mm` : angle(p.angle_degrees)));
  const half = words.length / 2;
  const mirrored = words.length >= 2 && words.length % 2 === 0 && words.slice(0, half).every((a, i) => a === words[words.length - 1 - i]);
  return mirrored ? `[${words.slice(0, half).join("/")}]s` : `[${words.join("/")}]`;
}

/** The setup as the model tree lists it, read-only: each region's walls and layup, each support, each load and the criterion. */
export type SetupRows = { regions: { id: string; walls: string; layup: string; detail: string }[]; supports: { id: string; holds: string; on: string }[];
  loads: { id: string; is: string; on: string }[]; probes: { id: string; on: string }[]; criterion: string;
  materials: { id: string; name: string; constants: string }[] };

type PieceRow = { id: string; wall?: string; edge?: string; hole?: string };
/** What a support or a load is on, as the tree says it: a wall, a wall's edge or hole, or a named piece of an edge or a hole (ADR-0187)
 * said by its id and where it lies, "C1 (W1 H1)"; a place the page cannot read is said by nothing, never as "undefined". */
const edgeList = (on: readonly unknown[], pieces: readonly PieceRow[] = []): string => {
  const edges = on.map((o) => {
    if (typeof o === "string") return o;
    const at = (o ?? {}) as { wall?: unknown; edge?: unknown; hole?: unknown; piece?: unknown };
    if (typeof at.piece === "string") {
      const piece = pieces.find((p) => p.id === at.piece);
      const where = piece ? [piece.wall, piece.edge ?? piece.hole].filter((x) => typeof x === "string").join(" ") : "";
      return where ? `${at.piece} (${where})` : at.piece;
    }
    return [at.wall, at.edge ?? at.hole].filter((x) => typeof x === "string").join(" ") || "–";
  });
  return edges.length > 4 ? `${edges.length} edges: ${edges.slice(0, 3).join(", ")}…` : edges.join(", ");
};

export function loadWords(load: PartLoad): string {
  if (load.is === "pressure" && typeof load.pressure_kPa === "number") {
    const sine = load.distribution === "sine" ? " at the middle, falling as a double half-sine to nothing on the sides" : "";
    const vector = (v: readonly number[]) => `(${v.map((x) => shown(x, 4)).join(", ")})`;
    // a line along directions and a fixed direction per projected area (ADR-0169 amendment 12)
    const varies = Array.isArray(load.varies) && load.varies.length
      ? `, times its factor along ${load.varies.map((v) => vector(v.along)).join(" and ")}` : "";
    const acts = load.acts && Array.isArray(load.acts.along) ? `, acting along ${vector(load.acts.along)} per projected area` : "";
    return `Pressure ${shown(load.pressure_kPa, 4)} kPa${sine}${varies}${acts}${load.pushes_on ? `, pushing on ${load.pushes_on === "side_a" ? "side A" : "side B"}` : ""}`;
  }
  if (load.is === "edge moment" && Array.isArray(load.moment_N_mm)) { // a couple spread along edges (ADR-0193 amendment 3)
    return `Edge moment (${(load.moment_N_mm as number[]).map((v) => shown(v, 4)).join(", ")}) N·mm`;
  }
  if (load.is === "acceleration" && Array.isArray(load.acceleration_m_s2)) { // its walls' own mass times it (ADR-0193 amendment 1)
    return `Acceleration (${(load.acceleration_m_s2 as number[]).map((v) => shown(v, 4)).join(", ")}) m/s²`;
  }
  if (Array.isArray(load.force_N)) return `${capital(load.is)} (${load.force_N.map((v) => shown(v, 4)).join(", ")}) N`;
  return capital(load.is);
}

/** Where a region's drawn surface lies in its stack, when not its middle (ADR-0169 amendment 15). */
export function drawnWords(at: PartRegion["drawn_at"]): string {
  if (at === undefined || at === "middle") return "";
  if (at === "side_a" || at === "side_b") return `, drawn at ${at === "side_a" ? "side A" : "side B"}'s face`;
  return `, drawn ${shown(at.from_side_a_mm, 4)} mm in from side A`;
}

export function setupRows(setup: PartSetup, check: PartCheck | null): SetupRows {
  const own = new Map((setup.materials ?? []).map((m) => [m.id, m.name] as const)); // the setup's own materials, by their names
  const pieces = (Array.isArray((setup as { pieces?: unknown }).pieces) ? (setup as { pieces?: unknown[] }).pieces : []) as PieceRow[];
  return {
    regions: setup.regions.map((r) => {
      const materials = [...new Set(r.plies.map((p) => p.core ?? p.material))].map((id) => own.get(id) ?? materialName(id)).join(", ");
      const checked = (Array.isArray(check?.regions) ? check.regions as { id?: unknown; thickness_mm?: unknown }[] : []).find((c) => c.id === r.id);
      const thickness = typeof checked?.thickness_mm === "number" ? `, ${shown(checked.thickness_mm, 4)} mm` : ""; // the check's, never added up here
      return { id: r.id, walls: wallList(r.walls), layup: `${materials} ${layupWords(r.plies)}`, detail: `${r.plies.length} plies${thickness}${drawnWords(r.drawn_at)}` };
    }),
    supports: setup.supports.map((s) => ({ id: s.id, holds: holdWords(s), on: edgeList(s.on, pieces) })),
    loads: setup.loads.map((l) => ({ id: l.id, is: loadWords(l), on: l.on ? edgeList(l.on, pieces) : `${l.wall ?? "–"} at ${at(l.at_mm)}` })),
    probes: (setup.probes ?? []).map((p) => ({ id: p.id, on: `${p.wall} at ${at(p.at_mm)}` })),
    materials: (setup.materials ?? []).map((m) => ({ id: m.id, name: m.name,
      constants: `E1 ${shown(m.E1_MPa, 4)} MPa, E2 ${shown(m.E2_MPa, 4)} MPa, G12 ${shown(m.G12_MPa, 4)} MPa, nu12 ${shown(m.nu12, 3)}`
        + (typeof m.G13_MPa === "number" ? `, G13 ${shown(m.G13_MPa, 4)} MPa` : "")
        + (typeof m.G23_MPa === "number" ? `, G23 ${shown(m.G23_MPa, 4)} MPa` : "") + "; "
        + (m.strengths_MPa ? "strengths stated" : "no strengths, so no strength ratio") })),
    criterion: setup.criterion ? capital(criterionWords(setup.criterion))
      : check?.criterion ? `${capital(criterionWords(check.criterion))} (none stated)` : "None stated yet",
  };
}

/** The walls and the edges a plan's changes touch, to light them on the model once it is approved: a layup's or a pressure's walls, a
 * support's or a force's edges ("W1:E4"). */
export function planTouches(plan: Plan): { walls: Set<string>; edges: Set<string> } {
  const walls = new Set<string>(), edges = new Set<string>();
  for (const step of plan.steps) {
    const change = step.change as { regions?: { walls?: unknown }[]; on?: unknown; wall?: unknown } | null;
    if (!change) continue;
    if (typeof change.wall === "string") walls.add(change.wall); // a point force's or a point read's one wall
    for (const region of Array.isArray(change.regions) ? change.regions : []) {
      for (const w of Array.isArray(region?.walls) ? region.walls : []) if (typeof w === "string") walls.add(w);
    }
    for (const on of Array.isArray(change.on) ? change.on : []) {
      if (typeof on === "string") walls.add(on);
      else if (on && typeof on === "object" && typeof (on as { wall?: unknown }).wall === "string" && typeof (on as { edge?: unknown }).edge === "string") {
        edges.add(`${(on as { wall: string }).wall}:${(on as { edge: string }).edge}`);
      }
    }
  }
  return { walls, edges };
}

/** The solve's stages in plain words, as the job names them; `settle`, the study of a part's holes or, on a part
 * pulled to failure, of its largest force (ADR-0169 amendment 6, ADR-0182 amendment 8, ADR-0205 amendment 4); `refine`, the study of its displacement (ADR-0182 amendment 10). */
const STAGE_WORDS: Record<string, string> = { check: "Checking the setup", mesh: "Meshing the walls", solve: "Solving", read: "Reading the result",
  settle: "Solving on more meshes until the answer settles", refine: "Refining the whole mesh until the answer settles",
  twin: "Checking with a second solver" };

/** Why a solve did not end done, fit to show: the solve's own sentence (a part past the elements a solve here takes, a setup that leaves
 * the part free to move), or, when that names a tool or a path, what to do. */
export function refusedWords(job: Pick<PartSolve, "state" | "problem" | "message">): string {
  if (job.state === "failed") return customerText(job.problem) ?? "The solve could not finish this part. Check that the supports hold it, then approve the plan again.";
  return customerText(job.message) ?? "The solve stopped before it finished. Approve the plan again to start it again.";
}

/** Where a solve stands, in a few words: waiting, the stage it is at (and how far along), solved, or why it stopped. */
export function solveWords(job: PartSolve): string {
  if (job.state === "queued") return "Waiting for a solver";
  if (job.state === "running") {
    const stage = job.stage ?? job.stages.find((s) => !job.stages_done.includes(s)) ?? "check";
    const of = job.stages.length ? ` (${job.stages.indexOf(stage) + 1} of ${job.stages.length})` : "";
    return `${STAGE_WORDS[stage] ?? capital(stage)}${of}`;
  }
  if (job.state === "done") return "Solved";
  return refusedWords(job);
}

const at = (point: readonly number[] | null | undefined): string => (point ? `(${point.map((v) => shown(v, 4)).join(", ")}) mm` : "");
/** A strength ratio as the result gives it, to three figures. */
export const ratioText = (r: number | null | undefined): string => (r === null || r === undefined ? "–" : shown(r, 3));

/** A failure mode in the answer's words: an interactive criterion's mode said as what it means (ADR-0172 amendment 16). */
export function modeWords(mode: string | null | undefined): string {
  if (!mode) return "mode not given";
  return mode === "interactive" ? "its stresses acting together (an interactive criterion, no one stress alone)" : mode;
}

/** The walls by their lowest strength ratio, lowest first; a wall with none last. */
export function wallsByRatio(result: PartResult): PartResultWall[] {
  const key = (w: PartResultWall) => w.lowest_strength_ratio ?? Number.POSITIVE_INFINITY;
  return [...result.walls].sort((a, b) => key(a) - key(b));
}

/** The result in the words of the results panel: the largest displacement and where, each wall's lowest strength ratio with its ply,
 * angle and mode, each support's force and moment, and the checks that it balances as one plain line. */
/** A part solved once for each value listed of one quantity (ADR-0171 amendment 7): what was listed, that the card's numbers are the
 * first case's, and each case's row, its numbers as the solve read them. */
export type CasesWords = { heading: string; rows: { value: string; ratio: string; displacement: string; points: string[] }[] };

export type ResultWords = {
  displacement: string;
  /** every case side by side, where the part was solved once for each value listed; null otherwise */
  cases: CasesWords | null;
  probes: { id: string; where: string; moved: string }[];
  lowest: PartResultWall | null;
  /** `where` says where a wall's ratio was read when that is at a hole's edge ("at the edge of hole H1"), else it is empty. */
  walls: { id: string; name: string; ratio: string; ply: string; mode: string; where: string; lowest: boolean; coarse: boolean; unknown: boolean;
    notKnown: boolean; /** the ratio shown is read at a clamped edge or hole */ clamped: boolean }[];
  supports: { id: string; holds: string; force: string; moment: string }[];
  balance: { passed: boolean; line: string };
  /** Said when the mesh is too coarse beside a small feature to trust the stress there (ADR-0169 amendment 3); null when it is not. */
  mesh: { line: string; walls: string[] } | null;
  /** The stress at the holes (ADR-0169 amendment 6): its sentence, whether it is known, and the series the study solved; null when the
   * part has no hole or the result was solved before the check. */
  holes: HoleStress | null;
  /** Whether the displacement settled as the whole mesh was refined (ADR-0182 amendment 10); null for a result with no such study. */
  settle: DisplacementSettle | null;
  /** Said when walls solved as shells have plies at angles other than 0 and 90 degrees beside a hole or a free edge, where each ply's
   * stress can differ from laminate theory (ADR-0169 amendment 7); null when none has. It names no direction and leaves the verdict. */
  edges: { line: string; walls: string[] } | null;
  /** Said when walls curve tightly for their thickness, so the displacement may read large (ADR-0182 amendment 12); null when the
   * check passed or the result has none. */
  curved: CurvedWalls | null;
  /** Said when walls' lowest strength ratios lie beside a point where the model's stress has no single value (ADR-0182 amendment 14);
   * null when none does. */
  singular: NotKnown | null;
  /** Said when walls' lowest strength ratios are read at a clamped edge or hole, where they are less certain (ADR-0182 amendment 21);
   * null when none is. */
  clamped: AtClamp | null;
  /** Said when it is not known whether the part buckles before its plies fail (ADR-0202 amendments 5 and 7); null otherwise. */
  unbuckled: Unbuckled | null;
  /** The lowest factor on the loads that buckles the part, found beside the answer (ADR-0202 amendment 7); null where it was not. */
  beside: BucklesBeside | null;
  /** Whether a second solver agrees with the answer (ADR-0182 amendment 4); null for an answer it does not check. */
  second: SecondSolver | null;
  /** A buckling solve's factors (ADR-0171 amendment 11); null for an answer to the loads alone. */
  buckling: BucklingWords | null;
  /** A part followed to failure (ADR-0171 amendment 31); null for an answer to the loads alone. */
  progressive: ProgressiveWords | null;
  basis: string;
};

/** A buckling solve's answer in words (ADR-0171 amendment 11): the lowest factor and where its mode moves most, each mode's row, each
 * load at the lowest factor, and what linear buckling does not establish. Only shown: each number is the solve's, or a load times the
 * solve's factor. */
export type BucklingWords = { lowest: string; factor: number | null; mark: { wall: string; at_mm: number[] } | null;
  modes: { mode: number; factor: string; where: string }[]; loads: string[]; reversed: string | null; note: string };

/** The modes' setup the page solves a buckling step with: the setup's own default (`part_setup.DEFAULT_MODES`). */
export const BUCKLING_MODES = 4;

/** What linear buckling of the part as drawn does not establish (the planner's `BUCKLING_BASIS`). */
export const BUCKLING_NOTE = "Linear buckling of the part as drawn, with the loads' own stresses before it: no imperfection or large displacement, so a real part can buckle at a lower load.";

/** The setup a solve's result is compared with to say it is stale: a buckling solve's analysis and modes are the step's, not the
 * setup's, and so are a progressive solve's analysis, law and fracture energies (ADR-0171 amendment 31). */
export const solvedAs = (setup: PartSetup | Record<string, unknown>): string => {
  const { analysis, modes: _modes, ...rest } = setup as Record<string, unknown>;
  if (analysis === "buckling") return JSON.stringify(rest);
  if (analysis !== "progressive") return JSON.stringify(setup);
  const { law: _law, fracture_energies: _energies, ...stated } = rest;
  return JSON.stringify(stated);
};

export function bucklingWords(result: PartResult, map: PartMap): BucklingWords | null {
  const found = result.analysis === "buckling" ? result.buckling : undefined;
  if (!found) return null;
  const named = new Map(map.walls.map((w) => [w.id, w]));
  const place = (m: BucklingMode | undefined) => (m?.moves_most ? `${m.moves_most.how ? `${m.moves_most.how}, ` : ""}on ${wallName(named.get(m.moves_most.wall), m.moves_most.wall)} at ${at(m.moves_most.at_mm)}` : "where the result does not say");
  const first = found.modes[0];
  const f = found.lowest_factor;
  const lowest = f === null && (found.searched_to_factor ?? 1) < 1 ? "Not known: this mesh is too coarse to show whether the loads as stated buckle the part, so solve it again with smaller elements"
    : f === null
    // an answer kept from before the search was made sure of (ADR-0202 amendment 6) looked among the nearest factors alone, and says so
    ? typeof found.searched_to_factor === "number" || found.reversed_lowest_factor == null
      ? `None: the loads as stated pull more than they press, and no factor${typeof found.searched_to_factor === "number" ? ` up to ${shown(found.searched_to_factor, 4)}` : ""} on them buckles the part`
      : "None was found among the factors searched, which is not proof that the part does not buckle: solve it again to be sure"
    : `${shown(f, 4)}, mode 1 moving most ${place(first)}`;
  const loads = f === null ? [] : result.loads.filter((l) => l.force_N.some((v) => v !== 0))
    .map((l) => `${l.id} at buckling: (${vectorShown(l.force_N.map((v) => v * f))}) N, along x, y and z`);
  const reversed = found.reversed_lowest_factor === undefined || found.reversed_lowest_factor === null ? null
    : `With every load reversed, the lowest factor is ${shown(found.reversed_lowest_factor, 4)}.`;
  return { lowest, factor: f, mark: first?.moves_most ? { wall: first.moves_most.wall, at_mm: first.moves_most.at_mm } : null,
    modes: found.modes.map((m) => ({ mode: m.mode, factor: shown(m.factor, 4), where: place(m) })), loads, reversed,
    note: f !== null && f < 1 ? `The loads as stated already buckle the part: its lowest factor is below 1. ${BUCKLING_NOTE}` : BUCKLING_NOTE };
}
type BucklingMode = NonNullable<PartResult["buckling"]>["modes"][number];

/** Said under a solve's answer shown while its second solver's check still runs (ADR-0170 amendment 3). */
export const SECOND_RUNNING = "A second solver is still checking this answer.";

/** The second solver's check's name in the part-result (`part_shell.twin_check`, ADR-0182 amendment 4). */
export const TWIN_CHECK = "twin";

/** The second solver's check in the product's words (ADR-0091: no tool and no counts, as a coupon's says it): checked, differs on some
 * values, or not checked and why; and, for the details, where the two are not compared and why, so a difference beside a free edge is
 * never read as a fault of the answer. */
export type SecondSolver = { line: string; verified: boolean; apart: string | null };

/** The second solver's check of a part's answer, or null for an answer with none: one CalculiX gave (a part with a hole before
 * ADR-0182 amendment 8), or one made before the switch. */
export function secondSolver(result: PartResult): SecondSolver | null {
  const check = result.checks.find((c) => c.name === TWIN_CHECK);
  if (!check) return null;
  if (check.run === false) return { line: `Not checked by a second solver: ${check.why ?? "it could not run"}.`, verified: false, apart: null };
  const apart = check.not_compared ? `${capital(check.not_compared)}.` : null;
  return check.passed ? { line: "Checked by a second solver.", verified: true, apart }
    : { line: "A second solver differs on some values: treat this result with care.", verified: false, apart };
}

/** The buckling check's name in the part-result (`part_pressed.CHECK`): `run` false where walls are pushed and it was not checked. */
export const BUCKLING_CHECK = "buckling";
/** The mesh check's name in the part-result (`part_solve.MESH_CHECK`). */
export const MESH_CHECK = "mesh at small features";

/** The walls whose strength ratio the mesh leaves untrusted, and the check's sentence, when the mesh is too coarse beside a small
 * feature (a hole, a tight curve, a narrow wall); null when the check passed or a result made before it has none. */
export function coarseMesh(result: PartResult): { line: string; walls: string[] } | null {
  const check = result.checks.find((c) => c.name === MESH_CHECK);
  return check && !check.passed ? { line: `${capital(check.says)}.`, walls: check.walls ?? [] } : null;
}

const VERDICTS = ["pass", "warn", "fail", "not run"];

/** A result's standing (ADR-0186 amendment 1), or null for a result made before it or one the page cannot read. */
export function standingOf(result: PartResult): PartStanding | null {
  const s = result.standing as unknown;
  if (typeof s !== "object" || s === null) return null;
  const { trusted, checks } = s as { trusted?: unknown; checks?: unknown };
  if (typeof trusted !== "boolean" || !Array.isArray(checks)) return null;
  const read = checks.every((c) => typeof c === "object" && c !== null && typeof c.name === "string" && typeof c.says === "string"
    && VERDICTS.includes(c.verdict) && Array.isArray(c.walls));
  return read ? (s as PartStanding) : null;
}

/** The checks the results panel already says in lines of their own: the balance, the mesh at small features, the second solver. */
const SAID_APART = new Set(["balance", "mesh at small features", "second solver", "ultimate load"]);

/** What a result's own checks say before its numbers (ADR-0186 amendment 1), in the product's words: whether it is to be trusted; each
 * check that failed or warned, as it says it; the checks that hold, in one line; and those not run. `alerts` leaves out what the panel
 * says in lines of its own. Null for a result with no standing. */
export type StandingWords = { trusted: boolean; against: string[]; first: string | null; alerts: string[]; held: string | null; notChecked: string | null };

export function standingWords(result: PartResult): StandingWords | null {
  const standing = standingOf(result);
  if (!standing) return null;
  const against = standing.checks.filter((c) => c.verdict === "fail" || c.verdict === "warn");
  const held = standing.checks.filter((c) => c.verdict === "pass").map((c) => c.name);
  const notRun = standing.checks.filter((c) => c.verdict === "not run").map((c) => c.name);
  return {
    trusted: standing.trusted,
    against: against.map((c) => `${capital(c.says)}.`),
    first: against[0]?.says ?? null,
    alerts: against.filter((c) => !SAID_APART.has(c.name)).map((c) => `${capital(c.says)}.`),
    held: held.length ? `Checked and holding: ${listed(held)}.` : null,
    notChecked: notRun.length ? `Not checked: ${listed(notRun)}.` : null,
  };
}

const listed = (items: string[]): string => (items.length === 1 ? items[0] : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`);

/** The stress-at-holes check's name in the part-result (`part_solve.HOLE_CHECK`). */
export const HOLE_CHECK = "stress at holes";

/** The stress at a part's holes as the page says it: the check's sentence; `known` when it passed (the study settled, or one mesh's
 * laminates peak no sharper than it is measured for); `walls`, those whose ratio is not known when it did not; `failsAllTheSame` when a
 * ply fails however the holes are read; and the series the study solved, each count round a hole with its elements and lowest ratio. */
export type HoleStress = { line: string; known: boolean; walls: string[]; failsAllTheSame: boolean;
  series: { round: number; elements: string; ratio: string }[]; estimate: string | null };

export function holeStress(result: PartResult): HoleStress | null {
  const check = result.checks.find((c) => c.name === HOLE_CHECK);
  if (!check) return null;
  const left = check.estimate?.left;
  return {
    line: `${capital(check.says)}.`, known: check.passed, walls: check.passed ? [] : check.walls ?? [], failsAllTheSame: check.fails_all_the_same === true,
    series: (check.series ?? []).map((e) => ({ round: e.round, elements: e.elements.toLocaleString("en-US"), ratio: ratioText(e.ratio) })),
    estimate: check.series ? (typeof left === "number" ? `${shown(100 * left, 2)} %` : "cannot be estimated: the last three do not move one way") : null,
  };
}

/** The displacement check's name in the part-result (`part_settle.DISPLACEMENT_CHECK`, ADR-0182 amendment 10). */
export const DISPLACEMENT_CHECK = "displacement";

/** The displacement as the study of a part our shell answers leaves it, its whole mesh refined (ADR-0182 amendment 10): the check's
 * sentence; `settled` when it settled; `left`, the error it estimates is left ("about 3.4 %"), null when it settled or cannot estimate
 * one; `rough` when that estimate is rough; `corners` when the joints between its walls moved it as the mesh was refined, so it is not
 * known to better than how they are modelled; `note`, the line said beside the answer when it has not settled; and the meshes it judged. */
export type DisplacementSettle = { line: string; settled: boolean; left: string | null; rough: boolean; corners: boolean; note: string | null;
  meshes: { size: string; rows: string; elements: string; largest: string }[] };

const CORNERS_NOTE = "The displacement is not known to better than how the part's corners are modelled.";

export function displacementSettle(result: PartResult): DisplacementSettle | null {
  const check = result.checks.find((c) => c.name === DISPLACEMENT_CHECK);
  if (!check) return null;
  const corners = check.corners?.passed === false;
  const rough = !corners && check.rough === true;
  const left = !check.passed && !corners && typeof check.left === "number" ? `about ${shown(100 * check.left, 2)} %` : null;
  const note = check.passed ? null
    : corners ? CORNERS_NOTE
    : left ? `The displacement has not settled: ${left} may remain${rough ? ", a rough estimate, since the meshes close on it slowly" : ""}.`
    : "The displacement is not known from this mesh: the meshes refined did not settle on it.";
  return { line: `${capital(check.says)}.`, settled: check.passed, left, rough, corners, note,
    meshes: (check.meshes ?? []).map((m) => ({ size: `${shown(m.size_mm, 3)} mm`, rows: m.rows ? String(m.rows) : "–",
      elements: m.elements.toLocaleString("en-US"), largest: `${shown(m.largest_mm, 5)} mm` })) };
}

/** The curved walls' check's name in the part-result (`part_shell.CURVED_CHECK`, ADR-0182 amendment 12). */
export const CURVED_CHECK = "curved walls";

/** Walls that curve or twist tightly for their thickness, where how our shell joins rotations inside a curved wall can let the
 * displacement read large (ADR-0182 amendment 12): the check's sentence, the note said beside the answer, the estimate ("about 1.7 %")
 * and the walls. The study of the displacement cannot see it; the second solver's check measures it. */
export type CurvedWalls = { line: string; note: string; rise: string; walls: string[] };

export function curvedWalls(result: PartResult): CurvedWalls | null {
  const check = result.checks.find((c) => c.name === CURVED_CHECK);
  if (!check || check.passed) return null;
  const walls = check.walls ?? [];
  const rise = `about ${shown(100 * (check.rise ?? 0), 2)} %`;
  const one = walls.length === 1;
  return { line: `${capital(check.says)}.`, rise, walls,
    note: `The displacement may read ${rise} large: ${wallList(walls)} ${one ? "curves" : "curve"} tightly for ${one ? "its" : "their"} thickness.` };
}

/** The walls beside whose holes and free edges each ply's stress can differ from laminate theory, and the answer's sentence: a part
 * solved as shells whose laminate there has plies at angles other than 0 and 90 degrees (ADR-0169 amendment 7). Null when no wall is
 * one, or the result was made before the answer said it. */
export function edgePlies(result: PartResult): { line: string; walls: string[] } | null {
  const said = result.edge_plies;
  return said ? { line: `${capital(said.says)}.`, walls: said.walls } : null;
}

/** An answer to the loads whose buckling is not known (ADR-0202 amendments 5 and 7): the check's sentence and its walls, and whether it
 * was looked for (`run`), its factor then one this mesh does not settle. */
export type Unbuckled = { line: string; walls: string[]; run: boolean };
export function unbuckled(result: PartResult): Unbuckled | null {
  const check = result.analysis === "buckling" ? undefined : result.checks.find((c) => c.name === BUCKLING_CHECK && !c.passed);
  if (!check || (check.run !== false && (check.first || (check.factor !== null && (check.factor ?? 0) <= 1)))) return null;
  return { line: `${capital(check.says)}.`, walls: check.walls ?? [], run: check.run !== false };
}

/** The lowest factor on the loads that buckles the part, found beside an answer that judges plies (ADR-0202 amendment 7): null where there
 * is none up to `upTo`; `first` where the part buckles before its plies fail; `of` what it multiplies, the loads or a load case. `most`
 * says the factor is not settled, so a finer mesh can only bring it lower; `sure`, the level up to which the meshes show the part does not
 * buckle; `said`, whether an answer says the buckling though another load case fails the plies sooner; `plies`, what the plies' ratio multiplies. */
export type BucklesBeside = { line: string; factor: number | null; upTo: number | null; first: boolean; passed: boolean; of: string; wall: string | null;
  most: string; sure: number; said: boolean; plies: string };
export function bucklesBeside(result: PartResult): BucklesBeside | null {
  const check = result.analysis === "buckling" ? undefined : result.checks.find((c) => c.name === BUCKLING_CHECK && c.run === true);
  if (!check || check.factor === undefined) return null;
  return { line: `${capital(check.says)}.`, factor: check.factor, upTo: check.searched_to ?? null, first: check.first === true, passed: check.passed,
    of: check.case ? `load case ${check.case}` : "the loads stated", wall: check.walls?.[0] ?? null,
    most: check.settled === false ? "no more than " : "", sure: check.factor === null ? check.searched_to ?? 0 : check.settled === false && typeof check.left !== "number" ? 0 : check.factor * (1 - (check.left ?? 0)),
    said: !check.passed || check.case_first === true, plies: check.strength_case ? ` load case ${check.strength_case}` : "" };
}

/** An answer's doubt of its buckling in a line's end: buckling before its plies fail, not known, or not checked. */
const buckleTail = (result: PartResult): string => {
  const beside = bucklesBeside(result), doubt = unbuckled(result);
  if (beside?.first) return `; it buckles first, at ${beside.most}${ratioText(beside.factor)} × ${beside.of}`;
  if (beside && beside.factor !== null && beside.factor <= 1) return `; it buckles at ${beside.most}${ratioText(beside.factor)} × ${beside.of}`;
  if (!doubt) return "";
  return doubt.run ? "; whether it buckles first is not known"
    : doubt.walls.length ? `; ${pushedWalls(doubt.walls)} ${doubt.walls.length === 1 ? "is" : "are"} pushed and buckling was not checked` : "; buckling was not checked";
};

/** The pushed walls in a line: named up to three, counted past that (the check's own sentence and the details name them). */
const pushedWalls = (walls: readonly string[]): string => (walls.length > 3 ? `${walls.length} walls` : wallList(walls));

/** Whether the answer is not known from this result's holes: the check did not pass and no ply fails all the same. */
const holesUnknown = (holes: HoleStress | null): holes is HoleStress => holes !== null && !holes.known && !holes.failsAllTheSame;

export function resultWords(result: PartResult, map: PartMap, units: ShownIn = null): ResultWords {
  const named = new Map(map.walls.map((w) => [w.id, w]));
  const d = result.displacement;
  const sorted = wallsByRatio(result);
  const lowest = sorted[0]?.lowest_strength_ratio !== null && sorted[0] ? sorted[0] : null;
  const criterion = result.walls[0]?.criterion ?? null;
  const balanced = result.checks.filter((c) => c.name === "equilibrium" || c.name === "moment equilibrium");
  const passed = balanced.length > 0 && balanced.every((c) => c.passed);
  const mesh = coarseMesh(result);
  const holes = holeStress(result);
  return {
    displacement: `${shown(d.largest_mm, 3)} mm, on ${wallName(named.get(d.wall), d.wall)} at ${at(d.at_mm)}`,
    cases: casesWords(result),
    probes: (result.probes ?? []).map((p) => ({ id: p.id, where: `${p.name ? `${p.name}, ` : ""}${wallName(named.get(p.wall), p.wall)} at ${at(p.at_mm)}`,
      moved: `(${vectorShown(p.displacement_mm)}) mm` })),
    lowest,
    walls: sorted.map((w) => ({
      id: w.id, name: named.get(w.id)?.name ?? "", ratio: ratioText(w.lowest_strength_ratio),
      ply: w.ply === null ? "–" : `Ply ${w.ply}, ${angle(w.angle_degrees ?? 0)}°`, mode: w.mode ?? "–", where: edgeRead(w), lowest: w === lowest,
      coarse: mesh?.walls.includes(w.id) ?? false, unknown: holesUnknown(holes) && holes.walls.includes(w.id), notKnown: Boolean(w.not_known),
      clamped: !w.not_known && Boolean(w.at_held_edge),
    })),
    supports: result.supports.map((s) => ({
      id: s.id, holds: holdWords(s), force: `(${vectorShown(s.force_N)}) N`, moment: `(${vectorShown(s.moment_N_mm)}) N·mm`,
    })),
    balance: passed ? { passed, line: "The supports' reactions balance the loads, in force and in moment." }
      : { passed, line: "The supports' reactions do not balance the loads: check the supports before using these numbers." },
    mesh,
    holes,
    settle: displacementSettle(result),
    edges: edgePlies(result),
    curved: curvedWalls(result),
    singular: notKnown(result),
    clamped: atClamp(result),
    unbuckled: unbuckled(result),
    beside: bucklesBeside(result),
    second: secondSolver(result),
    buckling: bucklingWords(result, map),
    progressive: progressiveWords(result, units),
    basis: `${capital(criterionWords(criterion))} criterion, first ply to fail · ${result.mesh.elements.toLocaleString("en-US")} ${elementWords(result)} of ${shown(result.mesh.element_size_mm, 3)} mm · static, linear${result.analysis === "buckling" ? ", then linear buckling" : result.analysis === "progressive" && result.progressive ? `, then followed to failure by the ${result.progressive.law}` : ""}`,
  };
}

/** The cases side by side (ADR-0171 amendment 7), each value with its unit and the numbers its solve read; null for a solve of one
 * case. Only shown: nothing is computed from the values. */
export function casesWords(result: PartResult): CasesWords | null {
  const found = result.cases;
  if (!found || !found.cases.length) return null;
  const what = found.what === "total_thickness" ? `total thickness${found.walls?.length ? ` of ${wallList(found.walls)}` : ""}`
    : `size of load ${found.load ?? ""}`.trim();
  const first = `${shown(found.cases[0].value, 4)} ${found.unit}`;
  return {
    heading: `Solved at ${found.cases.length} values of the ${what}; the numbers above are the first case's (${first}).`,
    rows: found.cases.map(({ value, numbers: n }) => ({
      value: `${shown(value, 4)} ${found.unit}`,
      ratio: n.lowest_strength_ratio === null ? "–" : `${ratioText(n.lowest_strength_ratio)} on ${n.wall}${n.ply === null ? "" : `, ply ${n.ply}`}`,
      displacement: n.largest_displacement_mm === null ? "–" : `${shown(n.largest_displacement_mm, 3)} mm`,
      points: n.points.map((p) => `${capital(p.name)}, ${p.where}: ${shown(p.value, 4)} ${p.unit}`),
    })),
  };
}

/** Where a wall's lowest strength ratio was read, when that is at a hole's edge (ADR-0169 amendment 5): the stress there is taken out
 * to the hole's edge from the points inside its elements, since a stress beside a hole is highest at its edge. Empty otherwise. */
export const holeEdge = (wall: PartResultWall): string => (wall.at_hole_edge ? `at the edge of hole ${wall.at_hole_edge}` : "");

/** Where a wall's lowest strength ratio was read when that is at an edge: a hole's (`holeEdge`), or a clamped edge's, where the strain
 * is carried to the edge from the elements behind it as a plate's is (ADR-0182 amendment 14). Empty otherwise. */
export const edgeRead = (wall: PartResultWall): string => holeEdge(wall) || (wall.at_held_edge ? "at the held edge" : "");

/** Where a point lies at which the model's stress has no single value (`part_shell.SINGULAR`), in the words a plate's held corner is said
 * in (lib/studio-answer.ts HELD_CORNER_WORDS), and what decides the stress there. */
export const SINGULAR_PLACES: Record<PartNotKnown["is"], { place: string; decides: string }> = {
  "point force": { place: "beside a point force", decides: "how the real load is spread decides" },
  "support end": { place: "where a held edge meets a free one", decides: "the real support decides" },
  "held joint": { place: "where walls meet at a held edge", decides: "the real joint decides" },
  "held corner": { place: "at a corner of a held edge", decides: "the real support decides" },
};

/** The walls whose lowest strength ratios lie beside a point where the model's stress has no single value (ADR-0182 amendment 14), and
 * the sentence that says so, one a kind of point: the number is kept in view and said to depend on the mesh, as a plate's held corner
 * is. `elsewhere` is the lowest of the walls beside no such point, so what does not depend on the mesh is still given. */
export type NotKnown = { line: string; walls: string[]; elsewhere: PartResultWall | null };

export function notKnown(result: PartResult): NotKnown | null {
  const sorted = wallsByRatio(result);
  const marked = sorted.filter((w) => w.not_known && w.lowest_strength_ratio !== null);
  if (!marked.length) return null;
  const kinds = [...new Set(marked.map((w) => w.not_known!.is))];
  const line = kinds.map((kind) => {
    const walls = marked.filter((w) => w.not_known!.is === kind);
    const one = walls.length === 1;
    const { place, decides } = SINGULAR_PLACES[kind];
    return `${capital(place)}, the lowest strength ${one ? "ratio" : "ratios"} of ${wallList(walls.map((w) => w.id))} (${walls.map((w) => ratioText(w.lowest_strength_ratio)).join(", ")}) `
      + `${one ? "is" : "are"} not known from this model: the stress there has no finite value in it and keeps rising as the mesh is refined, so ${decides} ${one ? "it" : "them"}.`;
  }).join(" ");
  const elsewhere = sorted.find((w) => !w.not_known && w.lowest_strength_ratio !== null) ?? null;
  return { line, walls: marked.map((w) => w.id), elsewhere };
}

/** The lowest strength ratio away from every point where the model's stress has no finite value (ADR-0172 amendment 17): a not-known
 * wall's own lowest away from its point (ADR-0182 amendment 20) or another wall's lowest, whichever is lower, in words: its ratio, the
 * wall, the ply and where. Null where no wall is not known, or nothing is read away from such a point. */
export function lowestElsewhere(result: PartResult, map: PartMap): { ratio: number; words: string } | null {
  const sorted = wallsByRatio(result);
  if (!sorted.some((w) => w.not_known)) return null;
  const found = [
    ...sorted.filter((w) => w.not_known && w.away && w.away.lowest_strength_ratio !== null).map((w) => ({ wall: w, read: w.away! })),
    ...sorted.filter((w) => !w.not_known && w.lowest_strength_ratio !== null).map((w) => ({ wall: w, read: w as NonNullable<PartResultWall["away"]> })),
  ].sort((a, b) => a.read.lowest_strength_ratio! - b.read.lowest_strength_ratio!);
  const best = found[0];
  if (!best) return null;
  const wall = map.walls.find((w) => w.id === best.wall.id);
  const name = wallName(wall, best.wall.id) + (!wall?.name && map.walls.length === 1 ? " (the part's one wall)" : "");
  const { read } = best;
  const place = read.at_held_edge ? ", at a held edge" : read.at_hole_edge ? `, at the edge of hole ${read.at_hole_edge}` : read.at_mm ? `, at ${at(read.at_mm)}` : "";
  const ply = read.ply !== null ? `, ply ${read.ply} (${angle(read.angle_degrees ?? 0)}°)` : "";
  return { ratio: read.lowest_strength_ratio!, words: `${ratioText(read.lowest_strength_ratio)}, on ${name}${ply}${place}` };
}

/** The walls whose lowest strength ratio is read at a clamped edge or hole (ADR-0182 amendment 21), and the sentence that says it is less
 * certain: the model's clamp gives nowhere, a real support gives a little, and how much changes the stress right there. Where a wall's
 * lowest is not known, its lowest away from that point is the one said. No number changes, and the verdict stands. Null where none is. */
export type AtClamp = { line: string; walls: string[] };

export function atClamp(result: PartResult): AtClamp | null {
  const read = wallsByRatio(result).map((w) => ({ id: w.id, at: w.not_known ? w.away ?? null : w }))
    .filter((w) => w.at?.at_held_edge && w.at.lowest_strength_ratio !== null);
  if (!read.length) return null;
  const one = read.length === 1;
  return { walls: read.map((w) => w.id),
    line: `At a clamped edge or hole, the strength ${one ? "ratio" : "ratios"} of ${wallList(read.map((w) => w.id))} (${read.map((w) => ratioText(w.at!.lowest_strength_ratio)).join(", ")}) `
      + `${one ? "is" : "are"} less certain: the model holds the part perfectly rigidly there, and how firmly the real support holds it changes the stress.` };
}

/** What a line that gives one wall's ratio adds where it is read at a clamp (ADR-0182 amendment 21). */
const CLAMP_SHORT = "at a clamped edge or hole, where the strength is less certain";

/** The elements a part was solved with, in words: shell elements, or, for a flat part loaded only in its plane (ADR-0169 amendment 5),
 * plane-stress elements of the laminate as one layer in its plane. */
const elementWords = (result: PartResult): string =>
  (result.mesh.element === "CPS8R" ? "plane-stress elements, the laminate as one layer in its plane," : "shell elements");

/** A vector's components as the page shows them: each to the place of the largest component's fourth figure, so a component that is
 * the solver's residue beside the others (a reaction of 10⁻⁶ N beside one of 400 N) reads 0, as an engineer reads it. Only rounded:
 * nothing is computed from the values. */
export function vectorShown(values: readonly number[], figures = 4): string {
  const largest = Math.max(...values.map((v) => (Number.isFinite(v) ? Math.abs(v) : 0)));
  if (!(largest > 0)) return values.map((v) => shown(v, figures)).join(", ");
  const place = Math.floor(Math.log10(largest)) - (figures - 1);
  return values.map((v) => {
    if (!Number.isFinite(v)) return "–";
    const rounded = Math.round(v / 10 ** place) * 10 ** place;
    const text = (Object.is(rounded, -0) || rounded === 0 ? 0 : rounded).toLocaleString("en-US", { minimumFractionDigits: Math.max(0, -place), maximumFractionDigits: Math.max(0, -place) });
    return text.replace("-", "−");
  }).join(", ");
}

/** A solve's result in one line, as the plan's solve step says it and reports it. */
export function solvedLine(result: PartResult): string {
  // a part followed to failure is said by its largest force or load, and whether that has settled (ADR-0172 amendment 22)
  const followed = progressiveWords(result);
  const buckles = buckleTail(result);
  if (followed) {
    return `Followed to failure: ${followed.pulled ? `largest force on ${followed.support}` : "the part carries at most"} ${followed.largest}`
      + `${followed.first ? `; first ply failure at ${followed.first}` : ""}${followed.settled ? "" : `; the largest ${followed.pulled ? "force" : "load"} has not settled${followed.high ? " and may read high" : ""}`}${buckles}`;
  }
  const lowest = wallsByRatio(result)[0];
  const d = result.displacement;
  const ratio = lowest && lowest.lowest_strength_ratio !== null ? `lowest strength ratio ${ratioText(lowest.lowest_strength_ratio)} on ${lowest.id}, ply ${lowest.ply}${!lowest.not_known && lowest.at_held_edge ? `, ${CLAMP_SHORT}` : ""}; ` : "";
  const coarse = coarseMesh(result);
  const unknown = unknownPast(holeStress(result), coarse);
  const cases = result.cases?.cases ?? [];  // a part solved once for each value listed: the line is the first case's (ADR-0171 amendment 7)
  const head = cases.length > 1 ? `Solved ${cases.length} cases; the first, at ${shown(cases[0].value, 4)} ${result.cases?.unit ?? ""}: ` : "Solved: ";
  const moving = displacementSettle(result);
  const curved = curvedWalls(result);
  const singular = notKnown(result);
  return `${head}${ratio}largest displacement ${shown(d.largest_mm, 3)} mm on ${d.wall}`
    + (moving && !moving.settled ? (moving.corners ? "; the displacement is not known to better than how the part's corners are modelled"
      : moving.left ? `; the displacement has not settled: ${moving.left} may remain` : "; the displacement is not known from this mesh") : "")
    + (curved ? `; the displacement may read ${curved.rise} large where ${wallList(curved.walls)} ${curved.walls.length === 1 ? "curves" : "curve"} tightly for ${curved.walls.length === 1 ? "its" : "their"} thickness` : "")
    + (coarse ? `; the mesh is too coarse beside a small feature, so the strength ratio of ${wallList(coarse.walls)} can read high` : "")
    + (unknown.length ? `; the stress at the holes of ${wallList(unknown)} is not known from this mesh` : "")
    + (singular ? `; the lowest strength ratio of ${wallList(singular.walls)} is not known from this model, beside a point where the stress has no finite value` : "")
    + buckles + coreWords(result);
}

/** The cores' shear in the line (ADR-0169 amendment 14): the lowest ratio to a core's shear strength, or the largest shear where no
 * core states a strength. */
function coreWords(result: PartResult): string {
  const rows = result.core_shear ?? [];
  if (!rows.length) return "";
  const rated = rows.filter((r) => r.strength_ratio !== null);
  if (rated.length) {
    const low = rated.reduce((a, b) => ((b.strength_ratio as number) < (a.strength_ratio as number) ? b : a));
    return `; core shear ratio ${ratioText(low.strength_ratio as number)} on ${low.wall}`;
  }
  const high = rows.reduce((a, b) => (b.largest_shear_MPa > a.largest_shear_MPa ? b : a));
  return `; core shear ${shown(high.largest_shear_MPa, 3)} MPa on ${high.wall}, no strength stated`;
}

/** The walls whose stress at the holes is not known, past those the mesh check already names: a wall is named once in a line. */
const unknownPast = (holes: HoleStress | null, coarse: { walls: string[] } | null): string[] =>
  (holesUnknown(holes) ? holes.walls.filter((w) => !(coarse?.walls ?? []).includes(w)) : []);

/** The verdict on the project card: the lowest strength ratio, and whether a ply fails under the loads stated. */
export function partVerdict(result: PartResult, map: PartMap, units: ShownIn = null): CardVerdict {
  // a part followed to failure leads with what it carries at most, not with the first ply's ratio (ADR-0171 amendment 31)
  const followed = progressiveWords(result, units);
  if (followed) return progressiveVerdict(followed, result.progressive?.ultimate_factor ?? null);
  const lowest = wallsByRatio(result)[0];
  if (!lowest || lowest.lowest_strength_ratio === null) {
    const why = result.strength_ratios_missing ? ` ${result.strength_ratios_missing.charAt(0).toUpperCase()}${result.strength_ratios_missing.slice(1)}.` : "";
    return { lead: "Solved.", text: `No wall has a strength ratio in this result.${why}`, value: null, after: "", tone: "none" };
  }
  const r = lowest.lowest_strength_ratio;
  const where = wallName(map.walls.find((w) => w.id === lowest.id), lowest.id);
  const coarse = coarseMesh(result);
  const holes = holeStress(result);
  // The stress at a hole not settled, or one mesh's past the peak it is measured for: not known, unless a ply fails all the same.
  if (holesUnknown(holes)) {
    return { lead: "Not known yet.", text: "Lowest strength ratio ", value: ratioText(r),
      after: `, on ${where}, but the stress at the holes of ${wallList(holes.walls)} is not known from this mesh.`, tone: "none" };
  }
  // A ratio read on a mesh too coarse beside a small feature reads high: below 1 a ply still fails, but 1 or more is not known to hold.
  if (coarse && r >= 1) {
    return { lead: "Not known yet.", text: "Lowest strength ratio ", value: ratioText(r),
      after: `, on ${where}, but the mesh is too coarse beside a small feature to trust the stress there: the strength ratio of ${wallList(coarse.walls)} can read high.`, tone: "none" };
  }
  // The lowest beside a point where the stress has no single value: kept in view, said not known from this model, and the lowest elsewhere given.
  if (lowest.not_known) {
    const elsewhere = lowestElsewhere(result, map);
    const other = elsewhere ? ` Away from it the lowest is ${elsewhere.words}.` : "";
    return { lead: "Not known from this model.", text: `Lowest strength ratio by ${criterionWords(lowest.criterion)} `, value: ratioText(r),
      after: `, on ${where}, ${SINGULAR_PLACES[lowest.not_known.is].place}: the stress there has no finite value.${other}`, tone: "none" };
  }
  // It buckles before its plies fail, or under the loads stated (ADR-0202 amendment 7): that is said, not the plies' ratio alone.
  const beside = bucklesBeside(result);
  if (beside?.factor && (beside.first || (beside.factor <= 1 && r >= 1))) {
    return beside.factor <= 1
      ? { lead: "It buckles.", text: `The loads stated buckle the part at ${beside.most}`, value: ratioText(beside.factor),
        after: ` × ${beside.of}${beside.wall ? `, moving most on ${beside.wall}` : ""}. Its plies alone would carry ${ratioText(r)} ×${beside.plies}.`, tone: "past" }
      : { lead: "Buckles first.", text: `The part buckles at ${beside.most}`, value: ratioText(beside.factor),
        after: ` × ${beside.of}, before its first ply fails at ${ratioText(r)} ×${beside.plies}. A real part, not perfectly straight, can buckle lower.`, tone: "none" };
  }
  // An answer its own checks do not stand behind (ADR-0186 amendment 1): below 1 a ply still fails, but 1 or more is not known to hold.
  const standing = standingWords(result);
  if (standing && !standing.trusted && r >= 1) {
    const n = standing.against.length;
    return { lead: "Not known yet.", text: "Lowest strength ratio ", value: ratioText(r),
      after: `, on ${where}, but ${n === 1 ? "one of its own checks stands" : `${n} of its own checks stand`} against trusting it: ${standing.first}.`, tone: "none" };
  }
  // Pushed walls whose buckling was not checked: no ply fails, but it is not said to hold (ADR-0202 amendment 5).
  const pushed = unbuckled(result);
  const clamp = lowest.at_held_edge ? `, ${CLAMP_SHORT}` : "";
  if (pushed && r >= 1) {
    return { lead: "No ply fails.", text: "Lowest strength ratio ", value: ratioText(r),
      after: `, on ${where}${clamp}. ${pushed.run ? "Whether the part buckles before that is not known from this mesh"
        : pushed.walls.length ? `The loads push ${pushedWalls(pushed.walls)}, and whether the part buckles was not checked` : "Whether the part buckles was not checked"}.`, tone: "none" };
  }
  return r >= 1
    ? { lead: "Holds.", text: "Lowest strength ratio ", value: ratioText(r), after: `, on ${where}${clamp}: no ply fails under the loads stated.`, tone: "holds" }
    : { lead: "A ply fails.", text: "Lowest strength ratio ", value: ratioText(r), after: `, on ${where}${clamp}: below 1, a ply fails under the loads stated.`, tone: "past" };
}

/** Where the part fails first, marked on its 3D view once solved (ADR-0172 amendment 8), as the wing's view marks its lowest margin: the
 * lowest strength ratio's wall and point, and its words beside the mark. Null when no wall has a ratio or the result gives no point. */
export function partSpot(result: PartResult): { wall: string; at: [number, number, number]; words: string } | null {
  const lowest = wallsByRatio(result)[0];
  if (!lowest || lowest.lowest_strength_ratio === null || !lowest.at_mm || lowest.at_mm.length !== 3) return null;
  // short, so it stays beside its mark: the wall by its id, which the model tree and the answer name in full
  return { wall: lowest.id, at: [lowest.at_mm[0], lowest.at_mm[1], lowest.at_mm[2]],
           words: `Fails first: ${lowest.id}, ply ${lowest.ply} (${angle(lowest.angle_degrees ?? 0)}°), ratio ${ratioText(lowest.lowest_strength_ratio)}` };
}

/** Where the largest fibre stress is, marked on the part once solved with it (ADR-0172 amendment 9), apart from where it fails first: the
 * part's largest along the fibres by size, its value and ply beside the mark, or that its value is not known from this model where it
 * lies at a singular place. Null in a result made before the solve kept it, or where it lies within one element of where it fails first. */
export function partPeakSpot(result: PartResult): { wall: string; at: [number, number, number]; words: string } | null {
  const fibre = [largestStress(result, "sigma1_tension"), largestStress(result, "sigma1_compression")].filter((f): f is NonNullable<typeof f> => !!f);
  if (!fibre.length) return null;
  const lead = fibre.reduce((best, next) => (Math.abs(next.at.MPa) > Math.abs(best.at.MPa) ? next : best));
  if (lead.at.at_mm.length !== 3) return null;
  const point: [number, number, number] = [lead.at.at_mm[0], lead.at.at_mm[1], lead.at.at_mm[2]];
  const first = partSpot(result);
  // within one element of where it fails first, one mark stands for both (only compared: the points are the solve's)
  if (first && Math.hypot(...first.at.map((v, k) => v - point[k])) <= result.mesh.element_size_mm) return null;
  const value = lead.at.value_known ? `${shown(Math.abs(lead.at.MPa), 4)} MPa ${lead.at.MPa >= 0 ? "tension" : "compression"}` : "not known here";
  return { wall: lead.wall.id, at: point, words: `Largest fibre stress: ${value}, ${lead.wall.id}, ply ${lead.at.ply} (${angle(lead.at.angle_degrees)}°)` };
}

/** What a strength ratio is not: said beside every answer that gives one. */
export const FIRST_PLY = "The strength ratio is the factor on the loads at which the first ply reaches its strength by the criterion: it is not the part's ultimate strength.";

/** Questions of a result, as the part's answer reads them (ADR-0172 amendment 8). A question of yes or no opens with its verb ("does it
 * hold?"); a question of where opens with its word ("where does it fail first?") and is never answered Yes or No. */
/** A question of the part's buckling: its load, its factor, whether or where it buckles (ADR-0171 amendment 11). */
const ASKS_BUCKLING = /\bbuckl\w*|\bcrippl\w*|\beigen\s*(?:value|buckl)\w*/;
/** A question of the bending stiffness a deflection implies (ADR-0172 amendment 21): "what EI does the tip deflection imply?" */
const ASKS_STIFFNESS = /\b(?:bending|flexural|flexure|effective|implied|apparent|equivalent|beam)\s+(?:stiffness|rigidity)\b|\b(?:stiffness|rigidity)\s+in\s+bending\b|\bei\b/;
const ASKS_VERDICT = /^\s*(?:does|do|did|will|would|is|are|can|could|should)\b[^?]*\b(?:holds?|fails?|safe|survives?|breaks?|ok|okay|pass(?:es)?)\b/;
// a level met, asked of a stated factor of safety ("does the lowest ratio reach the factor of safety of 1.5?"): a verdict too (ADR-0171
// amendment 19)
const ASKS_LEVEL_MET = /^\s*(?:does|do|did|will|would|is|are|can|could)\b[^?]*\b(?:reach(?:es)?|meets?|exceeds?|satisf(?:y|ies)|clears?|achieves?|stays?\s+above)\b/;
const ASKS_STRESS = /\b(?:max(?:imum)?|largest|highest|peak|biggest|greatest|most)\b[^?]*\bstress(?:es)?\b|\bstress(?:es)?\b[^?]*\b(?:max(?:imum)?|largest|highest|peak|biggest)\b|\bvon\s*mis+es\b/;
const ASKS_CRITERION = /\bcriteri(?:on|a)\b|\bfailure\s+index\b|\btsai|\bhill\b|\bhashin\b|\bmax(?:imum)?[\s-]+st(?:ress|rain)\s+criteri/;
// a load at failure asked in its own words, a pull or a pressure as well as a load (ADR-0171 amendment 19)
const ASKS_LOAD = /\bmargins?\b|\breserve\b|\bsafety\s+factor\b|\bfactor\s+of\s+safety\b|\b(?:what|which|at\s+what)\s+(?:total\s+|applied\s+|edge\s+|end\s+|uniform\s+|running\s+)?(?:load|pull|push|force|tension|compression|pressure|moment|weight)\b|\bload\b[^?]*\bfails?\b|\bfails?\b[^?]*\bload\b|\bfailure\s+(?:load|pressure|pull|force)\b|\b(?:load|pressure|pull|force)\s+at\s+(?:first[\s-]+ply\s+)?failure\b|\bhow\s+much\b[^?]*\b(?:take|carry|withstand|bear)\b/;
const ASKS_WHERE = /\b(?:where|which\s+ply|what\s+ply|which\s+wall|first\s+ply|fails?\s+first|first\s+to\s+fail|frist|weak(?:est)?|critical|governs?|governing)\b|\bfails?\b/;
const ASKS_RATIO = /strength|ratio|lowest|most loaded/;
// a criterion named by its words ("by maximum stress", "the max strain criterion") asks by what the ratio is judged, not for the
// largest stress (ADR-0172 amendment 12): it is taken out before a question is read as asking a stress
// (ADR-0172 amendment 12); and its name before the ratio it judges ("the lowest maximum-stress strength ratio", "the max stress
// failure index", ADR-0171 amendment 19)
const CRITERION_NAMED = /\b(?:by|using|with|per|under|to|on)\s+(?:the\s+)?max(?:imum)?[\s-]+st(?:ress|rain)(?:\s+(?:criteri(?:on|a)|theory|failure\s+criteri(?:on|a)))?\b|\bmax(?:imum)?[\s-]+st(?:ress|rain)\s+(?:criteri(?:on|a)|theory)\b|\bmax(?:imum)?[\s-]+st(?:ress|rain)(?=[\s-]+(?:strength|ratios?|reserve|failure\s+(?:index|indices|ratio)|margins?|safety)\b)/g;
// a factor of safety the question states ("a factor of safety of 1.5", "FoS = 2", "with 1.5 as the safety factor"), or the least
// ratio it asks for ("at least 1.5"): the level a ratio is judged against, and the margin of safety beside it, ratio / factor - 1
const SAFETY_STATED = /\b(?:factor\s+of\s+safety|safety\s+factor|f\.?o\.?s\.?|fs|sf)\s*(?:of|=|is|:)?\s*(\d+(?:\.\d+)?)\b|\b(\d+(?:\.\d+)?)\s+(?:as\s+)?(?:the\s+|a\s+)?(?:factor\s+of\s+safety|safety\s+factor)\b/;
const AT_LEAST = /\b(?:at\s+least|no\s+less\s+than|not\s+below|above|over|greater\s+than|>=?)\s*(\d+(?:\.\d+)?)\b/;
// a verdict asked as whether something fails ("does any ply fail") is answered Yes when it fails, where one asked as whether it holds
// is answered Yes when it holds
const ASKS_FAILS = /\b(?:fails?|failing|failure|breaks?|ruptures?|cracks?|yields?)\b/;

/** The factor of safety a question states, or the least ratio it asks for: null where it states neither. */
export function safetyAsked(question: string): { factor: number; stated: boolean } | null {
  const q = question.toLowerCase();
  const stated = SAFETY_STATED.exec(q);
  const value = stated ? Number(stated[1] ?? stated[2]) : null;
  if (value !== null && value > 0) return { factor: value, stated: true };
  const least = AT_LEAST.exec(q.replace(CRITERION_NAMED, " "));
  return least && /ratio|strength|safety|reserve/.test(q) && Number(least[1]) > 0 ? { factor: Number(least[1]), stated: false } : null;
}

/** A criterion named in a question, by the result's own ids. */
function criterionAsked(q: string): string | null {
  if (/\btsai[\s-]*wu\b/.test(q)) return "tsai_wu";
  if (/\btsai[\s-]*hill\b/.test(q)) return "tsai_hill";
  if (/\bhashin\b/.test(q)) return "hashin";
  if (/\bmax(?:imum)?[\s-]+strain\b/.test(q)) return "max_strain";
  if (/\bmax(?:imum)?[\s-]+stress\s+criteri/.test(q)) return "max_stress";
  return null;
}
/** Why a criterion asked is not the result's, and what to ask instead. */
function criterionNot(asked: string, solved: string): string {
  if (asked === "tsai_wu") return `Tsai-Wu needs the interaction term f12*, measured or assumed: ask to solve it by Tsai-Wu with the f12* you take; this result is by ${criterionWords(solved)}.`;
  if (asked === "hashin") return `Hashin is not offered on a part; this result is by ${criterionWords(solved)}.`;
  return `This result is by ${criterionWords(solved)}: ask to solve it by ${criterionWords(asked)} to read that criterion.`;
}

/** Each stress a wall's `largest_stress` holds, in words (ADR-0198 amendment 3). */
const STRESS_WORDS: Record<PartStressKey, string> = { sigma1_tension: "along the fibres, in tension", sigma1_compression: "along the fibres, in compression",
  sigma2_tension: "across the fibres, in tension", sigma2_compression: "across the fibres, in compression", tau12: "in-plane shear" };

/** The part's largest of one stress over its walls, by size, with its wall; with `known`, only a value known from this model, not one at
 * a singular place, which is the mesh's. Null where no wall holds one. Only compared: every value is the solve's. */
export function largestStress(result: PartResult, key: PartStressKey, known = false): { wall: PartResultWall; at: PartStressAt } | null {
  const found = result.walls.flatMap((wall) => { const at = wall.largest_stress?.[key]; return at && (!known || at.value_known) ? [{ wall, at }] : []; });
  return found.length ? found.reduce((best, next) => (Math.abs(next.at.MPa) > Math.abs(best.at.MPa) ? next : best)) : null;
}

/** Why a value is not known from this model, as the solve says it, in two parts: the place ("at the joint where W2 meets W3") and what
 * to do instead ("read a probe a short distance off, ..."); the whole of it as the place where it does not read so. */
export function singularWhy(why: string | undefined): { place: string; instead: string } {
  const text = why ?? "it lies at a place where a ply's stress has no finite value in this model";
  const place = /^(?:it|the lowest strength ratio) lies (.+?), where /.exec(text)?.[1] ?? text;
  const instead = /;\s*([^;]+)$/.exec(text)?.[1] ?? "";
  return { place, instead };
}

/** Where one of the largest stresses is, in words: its wall, ply and place, and why its value is not known where it is not. */
function stressPlace(found: { wall: PartResultWall; at: PartStressAt }, map: PartMap): string {
  const where = wallName(map.walls.find((w) => w.id === found.wall.id), found.wall.id);
  const place = found.at.at_hole_edge ? `at the edge of hole ${found.at.at_hole_edge}` : `at ${at(found.at.at_mm)}`;
  return `${where}, ply ${found.at.ply} (${angle(found.at.angle_degrees)}°), ${place}`;
}

/** A stress's value as the page shows it: its size in MPa, its sign said by the words beside it, and shear with its sign. */
const stressValue = (key: PartStressKey, MPa: number): string => `${key === "tau12" ? shown(MPa, 4).replace("-", "−") : shown(Math.abs(MPa), 4)} MPa`;

/** Which of the stresses the result keeps a question asks for: those of the direction and the sign it names. */
function stressKeys(asked: AskedStress): PartStressKey[] {
  const of = asked.component === "shear" ? /^tau12/ : asked.component === "fibre" ? /^sigma1/ : asked.component === "transverse" ? /^sigma2/ : asked.sense ? /^sigma/ : /./;
  return PART_STRESS_KEYS.filter((key) => of.test(key) && (!asked.sense || key === "tau12" || key.endsWith(asked.sense)));
}

/** The largest of the stress a question names, on the walls and in the plies it names (ADR-0198 amendment 5): the result keeps each wall's
 * largest of five stresses, so one asked of a ply is answered where that ply holds the largest, and said not to be kept where another
 * does. Null where the question names no stress, ply or wall. */
function askedStressAnswer(question: string, result: PartResult, map: PartMap): PlanAnswer | null {
  const named = new Set([...question.matchAll(/\bw(\d+)\b/g)].map((m) => `W${m[1]}`));
  for (const wall of map.walls) if (wall.name && question.includes(wall.name.toLowerCase()) && map.walls.length > 1) named.add(wall.id);
  const asked = askedStress(question) ?? (named.size && map.walls.length > 1 ? { component: null, sense: null, plies: null, angles: null } : null);
  if (!asked) return null;
  const walls = result.walls.filter((wall) => !named.size || named.has(wall.id));
  if (!walls.length) return null;
  const note = "Each ply's stress, read on both its faces, in the fibre axes.";
  if (asked.component === "through") {
    return { state: "failed", heading: "The largest shear through the thickness is not in this result",
      more: ["The result keeps each wall's largest stress along the fibres, across them and in in-plane shear.", "Ask to read a point at a height: it gives the shear through the thickness there."], note: null, mark: null };
  }
  const on = { ...result, walls };
  const line = (key: PartStressKey, f: { wall: PartResultWall; at: PartStressAt }) =>
    `${capital(STRESS_WORDS[key])}: ${stressValue(key, f.at.MPa)}, ${stressPlace(f, map)}${f.at.value_known ? "" : ", not known from this model (the mesh's value)"}.`;
  const kept = stressKeys(asked).flatMap((key) => { const f = largestStress(on, key); return f ? [{ key, ...f }] : []; });
  const inside = kept.filter((f) => inPlies(asked, f.at.ply, f.at.angle_degrees));
  const plies = pliesWords(asked), walled = named.size ? ` on ${wallList(walls.map((w) => w.id))}` : "";
  const what = `${stressWords(asked)}${plies ? ` in ${plies}` : ""}`;
  const other = () => largestStress(on, "sigma1_tension") ?? largestStress(on, "sigma1_compression");
  if (!kept.length) {
    return { state: "done", heading: `No ${what}${walled} in this result`, more: [...[other()].flatMap((f) => (f ? [line(f.at.MPa >= 0 ? "sigma1_tension" : "sigma1_compression", f)] : []))], note, mark: null };
  }
  // the one that leads: along the fibres where the question names no direction, as the page's own answer does
  const first = (list: typeof kept) => list.filter((f) => f.key.startsWith("sigma1")).length ? list.filter((f) => f.key.startsWith("sigma1")) : list;
  const lead = first(kept).reduce((best, next) => (Math.abs(next.at.MPa) > Math.abs(best.at.MPa) ? next : best));
  if (!inside.includes(lead)) {
    return { state: "failed", heading: `The largest ${what} is not kept in this result`,
      more: [`The result keeps each wall's largest over all its plies, and that is in another: ${line(lead.key, lead).replace(/^./, (c) => c.toLowerCase())}`,
        ...inside.map((f) => line(f.key, f)), "Ask to read a point: it gives every ply's stresses there."], note, mark: null };
  }
  const why = singularWhy(lead.at.why);
  return { state: "done", heading: lead.at.value_known ? `${stressValue(lead.key, lead.at.MPa)} ${STRESS_WORDS[lead.key]}, on ${lead.wall.id}` : `${capital(why.place)}: not known from this model`,
    more: [lead.at.value_known ? `${stressPlace(lead, map)}; marked on the part.`
      : `The largest ${what}${walled} lies there. This mesh gives ${stressValue(lead.key, lead.at.MPa)}, ${stressPlace(lead, map)}, but the number grows as the mesh is refined.`,
    ...(!lead.at.value_known && why.instead ? [`${capital(why.instead)}.`] : []), ...inside.filter((f) => f !== lead).map((f) => line(f.key, f))],
    note, mark: { wall: lead.wall.id, at_mm: lead.at.at_mm } };
}

/** The face at the lowest ratio's three stresses, in one line (ADR-0198 amendment 3); empty when the result does not give them. On a
 * reference load (ADR-0171 amendments 16, 19) they are said to be that load's, and the ratio times them the stresses at failure
 * (ADR-0172 amendment 16). */
function faceStresses(wall: PartResultWall | null, ref: ReferenceLoad | null = null): string {
  const face = wall?.lowest_face;
  if (!face || face.stress_MPa.length !== 3) return "";
  // a stress the solver leaves as residue beside the others (10⁻¹⁵ MPa beside 10⁻³) reads 0, as an engineer reads it (ADR-0172 am. 17)
  const largest = Math.max(...face.stress_MPa.map((v) => Math.abs(v)));
  // and a small one is written out as a decimal, not with a power of ten, down to a millionth of an MPa
  const said4 = (v: number) => (Math.abs(v) >= 1e-6 && Math.abs(v) < 1e-3
    ? Number(v.toPrecision(4)).toLocaleString("en-US", { maximumFractionDigits: 12 }) : shown(v, 4)).replace("-", "−");
  const [s1, s2, t12] = face.stress_MPa.map((v) => (Math.abs(v) <= largest * RESIDUE ? "0" : said4(v)));
  const under = ref ? ` under the reference load of ${ref.value} ${ref.unit}${ref.count && ref.count > 1 ? ` on each of ${ref.count} loads` : ""} (the strength ratio times them at failure)` : "";
  const said = `Its stresses there${under}: ${s1} MPa along the fibres, ${s2} MPa across them and ${t12} MPa in-plane shear`;
  return face.value_known === false ? `${said}: the mesh's values, as it lies ${singularWhy(face.why).place.replace(/^it lies /, "")}, where a ply's stress has no finite value in this model.` : `${said}.`;
}

/** A share of a value's largest below which the solver's residue beside it reads 0. */
const RESIDUE = 5e-5;

/** A vector along one of the part's axes in words, "71,770 N along −y", or null where it has more than one component (the others the
 * solver's residue, `RESIDUE`, aside). */
function oneAxis(values: readonly number[], unit: string, along: "along" | "about"): string | null {
  const largest = Math.max(...values.map((v) => Math.abs(v)));
  const big = values.map((v, k) => [v, k] as const).filter(([v]) => Math.abs(v) > largest * RESIDUE);
  if (big.length !== 1) return null;
  const [v, k] = big[0];
  return `${shown(Math.abs(v), 4)} ${unit} ${along} ${v < 0 ? "−" : "+"}${"xyz"[k]}`;
}

/** A load at first ply failure in its own kind (ADR-0198 amendment 3): each value is the solve's, the load stated times the ratio; one
 * along a single axis said so, "71,770 N along −y on L1" (ADR-0172 amendment 17). */
function failingLoad(load: PartFirstPlyFailure["loads"][number]): string {
  if (load.pressure_kPa !== undefined) return `${shown(load.pressure_kPa, 4)} kPa on ${load.id}`;
  const one = (values: readonly number[], unit: string, along: "along" | "about", vector: string) =>
    { const said = oneAxis(values, unit, along); return said ? `${said} on ${load.id}` : `(${vectorShown(values)}) ${unit} on ${load.id}, ${vector}`; };
  if (load.force_N) return one(load.force_N, "N", "along", "along x, y and z");
  if (load.moment_N_mm) return one(load.moment_N_mm, "N·mm", "about", "about x, y and z");
  if (load.acceleration_m_s2) return one(load.acceleration_m_s2, "m/s²", "along", "along x, y and z");
  return load.id;
}

/** An answer step given from the result (ADR-0172), the way a repair's are given from its own: the question read for what it asks of
 * the result, and the numbers the result holds. Where it fails first, by which criterion and at what factor on the loads is answered
 * with the wall, the ply, its angle, the mode and the point the lowest ratio is at, and the point is marked on the part (amendment 7).
 * A question the result does not answer says so, with what can be asked. */
/** A reference load a buckling plan states where the sentence asks the load that buckles the part and gives no size of it (ADR-0171
 * amendment 16): 1 of the unit the sentence asks it in, per length or a force. The factor on it is that load, in that unit. */
export type ReferenceLoad = { value: number; unit: string; per_length: boolean; count?: number };
const FORCE_IN_N: Record<string, number> = { N: 1, kN: 1000, lbf: 4.4482216152605 };
const LENGTH_IN_MM: Record<string, number> = { mm: 1, cm: 10, m: 1000, in: 25.4 };

/** The reference load a plan's steps state, or null for none or for several that differ. Several the same (a part pulled from both
 * ends, one reference pull at each, ADR-0172 amendment 15) are one, with their `count`: the factor is the load on each. */
export function referenceLoad(steps: readonly { change: Record<string, unknown> | null }[] | undefined): ReferenceLoad | null {
  const found = (steps ?? []).map((s) => s.change?.reference).filter((r): r is ReferenceLoad =>
    !!r && typeof r === "object" && typeof (r as ReferenceLoad).value === "number" && typeof (r as ReferenceLoad).unit === "string");
  if (found.length === 0) return null;
  const [first] = found;
  const same = found.every((r) => r.value === first.value && r.unit === first.unit && !!r.per_length === !!first.per_length);
  return !same ? null : found.length === 1 ? first : { ...first, count: found.length };
}

/** " on each of its 2 loads" where a reference stands for several, or "". */
function eachOf(ref: ReferenceLoad): string {
  return ref.count && ref.count > 1 ? ` on each of its ${ref.count} loads` : "";
}

const PRESSURE_IN_KPA: Record<string, number> = { kPa: 1, Pa: 0.001, MPa: 1000, psi: 6.894757293168361, bar: 100, mbar: 0.1 };

/** The load found on a reference load (the load that buckles the part, or at which its first ply fails, ADR-0171 amendment 19): the
 * factor times it, in its unit, and in N/mm, N or kPa beside it when its unit is another. */
export function bucklingLoadWords(factor: number, ref: ReferenceLoad): string {
  const value = factor * ref.value;
  const kpa = PRESSURE_IN_KPA[ref.unit];
  if (kpa !== undefined) return `${shown(value, 4)} ${ref.unit}${ref.unit !== "kPa" ? ` (${shown(value * kpa, 4)} kPa)` : ""}`;
  const [force, length] = ref.unit.split("/");
  const n = FORCE_IN_N[force];
  const mm = ref.per_length ? LENGTH_IN_MM[length] : 1;
  const si = n === undefined || mm === undefined ? null : value * n / mm;
  const siUnit = ref.per_length ? "N/mm" : "N";
  return `${shown(value, 4)} ${ref.unit}${si !== null && ref.unit !== siUnit ? ` (${shown(si, 4)} ${siUnit})` : ""}`;
}

/** The level a verdict's question names against the loads the part is solved at (ADR-0172 amendment 18): each load as the solve holds it
 * (its size at first failure over the ratio), and as the plan's steps quote it ("a 100 N/mm pull"). `times` is null where the two cannot
 * be compared, as one of several loads named at another size. */
function verdictLevel(question: string, result: PartResult, steps?: readonly { change: Record<string, unknown> | null }[]): { asked: AskedLevel; times: number | null; other: boolean } {
  const asked = askedLevel(question);
  const failure = result.first_ply_failure;
  const size = (values: readonly number[]) => Math.hypot(...values) / failure!.ratio;
  const load = (dimension: Dimension, base: number) => ({ dimension, base });
  const solved = (failure?.ratio ? failure.loads : []).flatMap((l) => (l.pressure_kPa !== undefined ? [load("pressure", Math.abs(l.pressure_kPa) / failure!.ratio)]
    : l.force_N ? [load("force", size(l.force_N))] : l.moment_N_mm ? [load("moment", size(l.moment_N_mm))]
    : l.acceleration_m_s2 ? [load("acceleration", size(l.acceleration_m_s2))] : []));
  const quotes = (steps ?? []).flatMap((s) => (s.change && "quote" in s && typeof s.quote === "string" ? [s.quote] : []));
  const quoted = quotes.flatMap(quantitiesIn).filter((x) => x.dimension !== "length");
  const loads = asked.quantities.filter((x) => x.dimension !== "length");
  const level = { ...asked, quantities: loads };
  // "at limit load" is the loads stated only where the sentence that stated them calls them so
  const unlike = asked.of !== null && !loads.length && !quotes.some((said) => askedLevel(said).of === asked.of);
  const times = unlike ? null : multipleOf(level, solved, false) ?? multipleOf(level, quoted, false);
  return { asked: level, times, other: namesLevel(level) && (times === null || Math.abs(times - 1) > 0.005) };
}

export function partPlanAnswer(question: string, result: PartResult, map: PartMap,
  steps?: readonly { change: Record<string, unknown> | null }[]): PlanAnswer {
  const q = question.toLowerCase();
  const qs = q.replace(CRITERION_NAMED, " "); // the question with the criterion's own name taken out, read for a stress asked
  const safety = safetyAsked(q);
  // a part followed to failure (ADR-0171 amendment 31): the plan that followed it, or a question on its largest force, its first
  // failure, its curve or its order of failure, is answered from the pull, in the units the plan's sentence or the question names
  const followed = (steps ?? []).map((s) => (s as { progressive?: { shown_in?: ShownIn } }).progressive).find((x) => x !== undefined && x !== null);
  const words = resultWords(result, map, followed?.shown_in ?? unitsAsked(question));
  if (words.progressive && (followed || asksOfFailure(question, words.progressive)) && !ASKS_BUCKLING.test(q)) {
    const said = progressiveAnswer(words.progressive, question);
    return { state: "done", heading: said.heading, more: said.more, note: said.note };
  }
  const lowest = words.lowest;
  // a load solved at a reference (1 of the unit asked) is the ratio times it: the ratio is then given to the load's four figures in
  // every answer, so the ratio and the load found agree (ADR-0172 amendment 17)
  const reference = referenceLoad(steps);
  const ratioOf = (x: number | null | undefined): string => (reference && x !== null && x !== undefined ? shown(x, 4) : ratioText(x));
  const wall = lowest ? map.walls.find((w) => w.id === lowest.id) : undefined;
  // a wall the file names nothing is said as the part's one wall, where it is the only one (ADR-0172 amendment 16)
  const where = lowest ? wallName(wall, lowest.id) + (!wall?.name && map.walls.length === 1 ? " (the part's one wall)" : "") : "";
  const edge = lowest ? edgeRead(lowest) : "";
  const point = lowest?.at_mm ? at(lowest.at_mm) : "";
  const plyNamed = lowest ? `ply ${lowest.ply} (${angle(lowest.angle_degrees ?? 0)}°)` : "";
  const criterion = criterionWords(lowest?.criterion);
  const mode = modeWords(lowest?.mode);
  const ratioLine = lowest ? `${where}: ${ratioOf(lowest.lowest_strength_ratio)}, ply ${lowest.ply} at ${angle(lowest.angle_degrees ?? 0)}°, ${mode}, by ${criterion}${edge ? `, read ${edge}` : ""}.` : "";
  // the place the lowest ratio is at, in one line, and the mark on the part that goes with it
  const placeLine = lowest ? `${capital(mode)} by ${criterion}, ${edge || (point ? `at ${point}` : "at a point the result does not give")}${point ? "; marked on the part" : ""}.` : "";
  const mark = lowest?.at_mm ? { wall: lowest.id, at_mm: lowest.at_mm } : null;
  const more = words.walls.filter((w) => !w.lowest).map((w) => `${w.name ? `${w.id} (${w.name})` : w.id}: ${w.ratio}, ${w.ply.toLowerCase()}, ${w.mode}`);
  const coarse = words.mesh;
  const holes = holesUnknown(words.holes) ? words.holes : null;
  const said = [...(holes ? [holes.line] : []), ...(coarse ? [coarse.line] : []), ...(words.singular ? [words.singular.line] : []),
    ...(words.clamped ? [words.clamped.line] : []), ...(words.edges ? [words.edges.line] : [])];
  const spot = lowest?.not_known ? SINGULAR_PLACES[lowest.not_known.is].place : "";
  const away = spot ? lowestElsewhere(result, map) : null;
  const awayLine = away ? [`Away from it the lowest is ${away.words}.`] : [];
  // The answer's own checks open what is said of its numbers (ADR-0186 amendment 1): what stands against it, or what holds; the
  // stress at the holes and the plies at an angle beside them are said after them, the mesh check being one of the standing's own.
  const standing = standingWords(result);
  const checked = [...(standing
    ? [...(standing.trusted ? [standing.held ?? ""].filter(Boolean) : standing.against), ...(holes ? [holes.line] : []), ...(words.singular ? [words.singular.line] : []),
      ...(words.clamped ? [words.clamped.line] : []), ...(words.edges ? [words.edges.line] : [])]
    : said)];
  const beside = words.beside;
  const buckling = words.unbuckled?.line ?? (beside?.said ? beside.line : null); // said beside every answer (ADR-0202 am. 5 and 7)
  const buckles = buckling && !checked.includes(buckling) ? [buckling] : [];
  checked.push(...buckles);
  const r = lowest?.lowest_strength_ratio ?? 0;
  // buckling asked (ADR-0171 amendment 11): the lowest factor on the loads, where its mode moves most and each load at it, from a
  // buckling solve; a static result says buckling was not checked, and what to ask
  if (ASKS_BUCKLING.test(q)) {
    const b = words.buckling;
    if (!b && beside) { // the factor found beside the answer (ADR-0202 amendment 7)
      const f = beside.factor;
      const heading = f === null ? (beside.passed ? `No: no factor up to ${shown(beside.upTo ?? 0, 3)} on ${beside.of} buckles the part` : "Not known: this check could not show whether the part buckles")
        : f <= 1 ? `Yes: it buckles at ${beside.most}${ratioText(f)} × ${beside.of}` : `It buckles at ${beside.most}${ratioText(f)} × ${beside.of}${beside.first ? ", before its first ply fails" : ""}`;
      return { state: "done", heading, more: [beside.line, "Ask for the load it buckles at for its shape, its next modes and a second solver's check."], note: BUCKLING_NOTE };
    }
    if (!b) return { state: "failed", heading: "Buckling was not checked: this result is the static answer to the loads",
      more: ["Ask for the part's buckling, such as “find the load it buckles at”, and it is solved with its buckling."], note: null };
    if (b.factor === null) return { state: "done", heading: b.lowest, more: [b.reversed ?? ""].filter(Boolean), note: b.note };
    const ref = referenceLoad(steps);
    if (ref) {
      const load = bucklingLoadWords(b.factor, ref);
      return { state: "done", heading: `The ${ref.per_length ? "running load" : "load"} that buckles it: ${load}${eachOf(ref)}`,
        more: [`Lowest buckling factor ${b.lowest}, on a reference load of ${ref.value} ${ref.unit}${ref.count && ref.count > 1 ? ` on each of ${ref.count} loads` : ""}: the load that buckles the part is the factor times it.`,
          "Marked on the part.", ...b.modes.slice(1).map((m) => `Mode ${m.mode}: factor ${m.factor}, moving most ${m.where}.`),
          ...(b.reversed ? [b.reversed] : [])],
        note: b.note, mark: b.mark };
    }
    const heading = b.factor < 1 ? `Yes: the loads stated buckle the part, at ${shown(b.factor, 4)} of their size`
      : `The loads times ${shown(b.factor, 4)} buckle the part`;
    return { state: "done", heading,
      more: [`Lowest buckling factor ${b.lowest}; marked on the part.`, ...b.loads, ...b.modes.slice(1).map((m) => `Mode ${m.mode}: factor ${m.factor}, moving most ${m.where}.`),
        ...(b.reversed ? [b.reversed] : [])],
      note: b.note, mark: b.mark };
  }
  // the bending stiffness the deflection implies (ADR-0172 amendment 21): the solve's own EI of the strip as a beam, the formula, its
  // values and what it counts, or why this part has no one EI
  if (ASKS_STIFFNESS.test(q)) return stiffnessAnswer(result);
  // how far each value can be trusted, where the solve was a mesh study (ADR-0189 amendment 2): each value's series and whether it
  // settled, then what the model leaves out beside the mesh
  const study = result.mesh_study;
  if (/\b(trust|trusted|settled?|converge\w*|accurate|accuracy|mesh\s+(?:study|fine))\b/.test(q) && study && study.numbers.length) {
    const judged = [...study.numbers, ...(study.read ?? [])];
    const weighed = judged.filter((n) => !n.small);
    const held = weighed.filter((n) => n.settled).length;
    const heading = held === weighed.length ? `Every value followed has settled over ${study.meshes.length} meshes.`
      : `${held} of the ${weighed.length} values followed ${held === 1 ? "has" : "have"} settled over ${study.meshes.length} meshes.`;
    return { state: "done", heading,
      more: [...judged.map((n) => n.says), ...(study.model ?? []).map((m) => `${m.kind === "second solver" ? "Second solver" : "Model"}: ${m.says}`),
        ...(words.clamped ? [words.clamped.line] : [])],
      note: "Each value judged by the coupon's settle rule: settled when three meshes move one way and the error estimated left is under 0.5 %." };
  }
  if (/\b(trust|trusted|checks?|checked|sure|reliable|confident|accurate|believe)\b/.test(q) && standing) {
    const heading = standing.trusted ? "Yes: every check of its own that ran holds."
      : `Not yet: ${standing.against.length === 1 ? "one of its own checks stands" : `${standing.against.length} of its own checks stand`} against it.`;
    return { state: "done", heading, more: [...(standing.trusted ? [] : standing.against), ...[words.clamped?.line, standing.held, standing.notChecked].filter((l): l is string => !!l)],
      note: null };
  }
  // a criterion the result is not by: said so, with the governing one's answer below it
  const asked = criterionAsked(q);
  if (asked && lowest && asked !== lowest.criterion) {
    return { state: "done", heading: `Not by ${criterionWords(asked)}: this result is by ${criterion}`, more: [criterionNot(asked, lowest.criterion), ratioLine, ...checked],
      note: FIRST_PLY, mark };
  }
  if ((ASKS_VERDICT.test(q) || (safety?.stated && ASKS_LEVEL_MET.test(q))) && lowest) {
    // judged at the level the question names, or the loads stated: a factor of safety, a multiple of the load or a load of its own ("at
    // 20 kN", ADR-0172 amendment 18); Yes and No answer the question as asked, whether it fails or holds
    const named = verdictLevel(question, result, steps);
    const level = named.times === null ? null : named.asked.safety === null && safety ? named.times * safety.factor : named.times;
    // it buckles at or under the level asked, before its plies fail there (ADR-0202 amendment 7)
    const buckled = level !== null && beside?.factor && !/\b(?:ply|plies|strength ratio|lamina(?:te)?)\b/.test(q) && beside.factor <= level && beside.factor <= Math.max(r, 1) ? beside : null;
    const fails = level !== null && r < level;
    // it buckles above that level by its factor, and the meshes do not show it stays above
    const close = !buckled && !fails && level !== null && beside?.first && beside.factor && level > beside.sure && !/\b(?:ply|plies|strength ratio|lamina(?:te)?)\b/.test(q) ? beside : null;
    const asksFail = ASKS_FAILS.test(q.replace(/\b(?:factor\s+of\s+safety|safety\s+factor|failure\s+criteri\w*)\b/g, " "));
    const said = `the lowest strength ratio is ${ratioOf(r)}, on ${where}`;
    // asked of a ply or its strength ratio, a pushed part's answer stands and says beside it that buckling was not checked; asked whether
    // the part holds, it is not known (ADR-0202 amendment 5)
    const ofPlies = /\b(?:ply|plies|strength ratio|lamina(?:te)?)\b/.test(q);
    if (level === null) {
      const loads = (result.first_ply_failure?.value_known ? result.first_ply_failure.loads.map(failingLoad) : []);
      return { state: "done", heading: `Not compared at ${levelWords(named.asked)}: ${said} at the loads stated.`,
        more: [...[askForNumber(named.asked)].filter((l): l is string => l !== null), `First ply failure at ${loads.length ? `${loads.join("; ")}: ` : ""}${ratioOf(r)} × the load${loads.length === 1 ? " stated" : "s stated, all together"}.`,
          ...checked, ratioLine, ...more], note: FIRST_PLY, mark };
    }
    const at = !named.other || (named.asked.safety !== null && !named.asked.quantities.length && level === named.asked.safety) ? null : levelWords(named.asked);
    const factor = shown(level, 3);
    const verdict = level === 1 ? `${fails === asksFail ? "Yes" : "No"}: ${said}${fails ? ", below 1" : ""}.`
      : at ? `${fails === asksFail ? "Yes" : "No"}: ${fails ? `a ply fails at ${at}` : `no ply fails at ${at}`}; ${said}.`
      : asksFail ? (fails ? `Yes: a ply fails at a factor of safety of ${factor}` : `No: no ply fails at a factor of safety of ${factor}`)
      : fails ? `No: it does not hold at a factor of safety of ${factor}` : `Yes: it holds at a factor of safety of ${factor}`;
    const against = at && named.asked.quantities.length ? [`${capital(at)} is ${factor} × the load stated.`] : [];
    const heading = buckled ? `${asksFail ? "Yes" : "No"}: it buckles at ${buckled.most}${ratioText(buckled.factor)} × ${buckled.of}${level === 1 ? "" : at ? `, under ${at}` : `, under a factor of safety of ${factor}`}`
      : close ? `Not known yet: it buckles at ${close.most || "about "}${ratioText(close.factor)} × ${close.of}, and a finer mesh can bring that lower`
      : holes ? `Not known from this mesh: the lowest strength ratio is ${ratioOf(r)}, on ${where}, but the stress at the holes of ${wallList(holes.walls)} is not known from it.`
      : fails ? verdict
      : coarse ? `Not known from this mesh: the lowest strength ratio is ${ratioOf(r)}, on ${where}, but the strength ratio of ${wallList(coarse.walls)} can read high.`
      : spot ? `Not known from this model: the lowest strength ratio by ${criterion}, ${ratioOf(r)}, is on ${where}, ${spot}, where the stress has no finite value.`
      : standing && !standing.trusted ? `Not known yet: the lowest strength ratio is ${ratioOf(r)}, on ${where}, but its own checks do not stand behind it yet.`
      : words.unbuckled && !ofPlies ? (words.unbuckled.run ? "Not known yet: no ply fails, but whether it buckles first is not known" : "Not known yet: no ply fails, but buckling was not checked")
      : words.unbuckled && !asksFail && level !== 1 && !at ? `Yes: no ply fails at a factor of safety of ${factor}`
      : verdict;
    const unsaid = (buckled || close || (words.unbuckled && !ofPlies && heading.startsWith("Not known yet: no ply"))) && !fails ? [`${capital(said)}: no ply fails${at ? ` at ${at}` : level === 1 ? " under the loads stated" : ` at a factor of safety of ${factor}`}.`] : [];
    return { state: "done", heading, more: [...unsaid, ...(unsaid.length ? buckles : []), ...against, ...(safety ? [marginWords(r, safety.factor, criterion)] : []), ...checked.filter((line) => !unsaid.length || !buckles.includes(line)), ...(spot && !fails ? awayLine : []), ratioLine, ...more],
      note: FIRST_PLY, mark };
  }
  // the stresses at a height through a point read (ADR-0198 amendment 4): each height asked, the ply that holds it (both plies on an
  // interface, where the in-plane stress jumps), in the wall's 0 and 90 degree directions, and the transverse shear there
  const heightsRead = (result.probes ?? []).filter((p) => (p.at_heights ?? []).length);
  if (heightsRead.length && /(sigma|σ|\btau\b|τ|stress)/.test(qs) && !/\b(largest|highest|maximum|max|peak|biggest|greatest)\b/.test(qs)) {
    const lines = heightsRead.flatMap((p) => (p.at_heights ?? []).map((h) => probeHeightLine(p, h)));
    return { state: "done", heading: lines.length === 1 ? lines[0] : "The stresses at the heights asked, in the wall's 0 and 90 degree directions:",
      more: lines.length === 1 ? [] : lines,
      note: "Static, linear. In-plane stresses from the element's four points, linear through each ply; the transverse shear from the plies' equilibrium in cylindrical bending." };
  }
  // the largest stress (ADR-0198 amendment 3): the part's largest along the fibres leads, then across them and in shear, each with its
  // wall, ply and place; the one leading is marked. A value at a singular place is said not to be known, with what to read instead.
  const fibre = [largestStress(result, "sigma1_tension"), largestStress(result, "sigma1_compression")].filter((f): f is NonNullable<typeof f> => !!f);
  const particular = ASKS_STRESS.test(qs) && fibre.length && !/\bvon\s*mis+es\b/.test(q) ? askedStressAnswer(qs, result, map) : null;
  if (particular) return particular;
  if (ASKS_STRESS.test(qs) && fibre.length) {
    const lead = fibre.reduce((best, next) => (Math.abs(next.at.MPa) > Math.abs(best.at.MPa) ? next : best));
    const sign = (f: { at: PartStressAt }): PartStressKey => (f.at.MPa >= 0 ? "sigma1_tension" : "sigma1_compression");
    const sense = (key: PartStressKey) => (key === "sigma1_tension" ? "tension" : "compression");
    const unknown = !lead.at.value_known;
    const why = singularWhy(lead.at.why);
    // where the largest lies at a singular place, its value is the mesh's: the largest away from such places is given beside it
    const knownFibre = [largestStress(result, "sigma1_tension", true), largestStress(result, "sigma1_compression", true)].filter((f): f is NonNullable<typeof f> => !!f);
    const away = unknown && knownFibre.length ? knownFibre.reduce((best, next) => (Math.abs(next.at.MPa) > Math.abs(best.at.MPa) ? next : best)) : null;
    // the same size in tension and in compression, as a laminate bent about its middle has it on its two faces: both are the largest,
    // said together, each with its place (ADR-0172 amendment 14)
    const other = fibre.find((f) => sign(f) !== sign(lead));
    const alike = !unknown && !!other && other.at.value_known && stressValue(sign(other), other.at.MPa) === stressValue(sign(lead), lead.at.MPa);
    const lines = PART_STRESS_KEYS.filter((key) => key !== sign(lead) && !(alike && key === sign(other!)))
      .map((key) => ({ key, found: largestStress(result, key) }))
      .filter((r): r is { key: PartStressKey; found: NonNullable<ReturnType<typeof largestStress>> } => !!r.found)
      .map(({ key, found }) => `${capital(STRESS_WORDS[key])}: ${stressValue(key, found.at.MPa)}, ${stressPlace(found, map)}${found.at.value_known ? "" : ", not known from this model (the mesh's value)"}.`);
    const misses = /\bvon\s*mis+es\b/.test(q) ? ["Von Mises is not a failure measure for a composite ply: each ply is judged along and across its fibres and in shear."] : [];
    const tension = alike ? (sign(lead) === "sigma1_tension" ? lead : other!) : lead;
    const compression = alike ? (tension === lead ? other! : lead) : lead;
    const onWalls = alike && tension.wall.id !== compression.wall.id ? `${tension.wall.id} and ${compression.wall.id}` : lead.wall.id;
    const heading = unknown ? `${capital(why.place)}: not known from this model`
      : alike ? `${stressValue(sign(lead), lead.at.MPa)} along the fibres, the same in tension and in compression, on ${onWalls}`
      : `${stressValue(sign(lead), lead.at.MPa)} along the fibres, in ${sense(sign(lead))}, on ${lead.wall.id}`;
    const placed = alike ? [`In tension: ${stressPlace(tension, map)}; marked on the part.`, `In compression: ${stressPlace(compression, map)}.`]
      : [`${stressPlace(lead, map)}; marked on the part.`];
    return { state: "done", heading,
      more: [
        ...(unknown ? [`The largest fibre stress lies there. This mesh gives ${stressValue(sign(lead), lead.at.MPa)} in ${sense(sign(lead))}, ${stressPlace(lead, map)}, but a ply's stress has no finite value at that place: the number grows as the mesh is refined.`,
          ...(why.instead ? [`${capital(why.instead)}.`] : [])] : placed),
        ...(away ? [`Away from such places, the largest is ${stressValue(sign(away), away.at.MPa)} along the fibres in ${sense(sign(away))}, ${stressPlace(away, map)}.`] : []),
        ...lines, ...misses, ...(lowest ? [`A ply's stress is nearest its strength on ${where}, ${plyNamed}: strength ratio ${ratioOf(r)}.`] : [])],
      note: "Each ply's stress, read on both its faces, in the fibre axes.", mark: { wall: tension.wall.id, at_mm: tension.at.at_mm } };
  }
  // the largest stress in a result made before the solve kept it: said so, with where a ply's stress is nearest its strength
  if (ASKS_STRESS.test(qs)) {
    return { state: "failed", heading: "The largest stress is not in this result yet",
      more: [...(lowest ? [`A ply's stress is nearest its strength on ${where}, ${plyNamed}: strength ratio ${ratioOf(r)}; ${placeLine.charAt(0).toLowerCase()}${placeLine.slice(1)}`] : []),
        "Ask where it fails first, or the strength ratio there."], note: null, mark };
  }
  if (ASKS_CRITERION.test(q) && !ASKS_LOAD.test(qs) && lowest) {
    return { state: "done", heading: `${capital(criterion)}: strength ratio ${ratioOf(r)}, on ${lowest.id}`,
      more: [...checked.filter((line) => !buckles.includes(line)), `${where}, ${plyNamed}: ${placeLine.charAt(0).toLowerCase()}${placeLine.slice(1)}`, ...buckles, ...[faceStresses(lowest, referenceLoad(steps))].filter(Boolean), ...more], note: FIRST_PLY, mark };
  }
  const failure = result.first_ply_failure ?? null;
  if (ASKS_LOAD.test(q) && lowest && failure) {
    const margin = safety ? [marginWords(r, safety.factor, criterion)]
      : /\bmargins?\b|\bsafety\b/.test(q) ? ["No margin of safety is worked out here: no factor of safety is stated."] : [];
    const loads = failure.loads.map(failingLoad);
    const why = singularWhy(failure.why);
    // a load the sentence gave no size of, stated as 1 of the unit it asks in (ADR-0171 amendment 19): the ratio is that load
    const stated = referenceLoad(steps);
    const ref = stated && loads.length === (stated.count ?? 1) ? stated : null;
    const kind = ref ? (PRESSURE_IN_KPA[ref.unit] !== undefined ? "pressure" : ref.per_length ? "running load" : "load") : "";
    const early = beside?.first && beside.factor ? beside.factor : null; // it buckles before that ply fails (ADR-0202 amendment 7)
    const plyLine = !failure.value_known ? `Not known: first ply fails ${why.place}`
      : ref ? `The ${kind} at which the first ply fails: ${bucklingLoadWords(failure.ratio, ref)}${eachOf(ref)}`
      : loads.length === 1 ? `First ply failure at ${loads[0].replace(/, (?:along|about) x, y and z$/, "")}` : `First ply failure at ${ratioOf(failure.ratio)} × every applied load`;
    const heading = early === null ? plyLine : ref ? `The ${kind} at which it buckles, before a ply fails: ${beside?.most ?? ""}${bucklingLoadWords(early, ref)}${eachOf(ref)}`
      : `It buckles first, at ${beside?.most ?? ""}${ratioOf(early)} × ${beside?.of === "the loads stated" ? "every applied load" : beside?.of}`;
    // the basis in one plain line: what was solved, the ply that fails first and by what (ADR-0172 amendment 17)
    const basis = `From the whole part solved, static and linear: the first ply to fail is ${plyNamed} of ${where}, by ${criterion}.`;
    return { state: "done", heading,
      more: [...(early === null ? [] : [beside?.line ?? "", `Its plies alone: ${plyLine.charAt(0).toLowerCase()}${plyLine.slice(1)}.`]), ...(ref && failure.value_known ? [`Strength ratio ${shown(failure.ratio, 4)} by ${criterion} on a reference ${kind} of ${ref.value} ${ref.unit}${ref.count && ref.count > 1 ? ` on each of ${ref.count} loads` : ""}: the ${kind} at which the first ply fails is the ratio times it.`] : []),
        basis,
        ...checked.filter((line) => early === null || line !== beside?.line),
        ...(!failure.value_known ? [`This mesh gives ${loads.join("; ")}, ${ratioOf(failure.ratio)} × the load${loads.length === 1 ? "" : "s"} stated.`]
          : loads.length === 1 ? [`${capital(loads[0])}: ${ratioOf(failure.ratio)} × the load stated.`] : loads.map((l) => `${capital(l)}.`)),
        ...failure.supports_moved.map((s) => `${s.id} moves (${vectorShown(s.moves_mm)}) mm along x, y and z.`),
        ...(r < 1 ? ["Below 1: a ply fails at the loads stated."] : []),
        `${where}, ${plyNamed}: ${placeLine.charAt(0).toLowerCase()}${placeLine.slice(1)}`,
        ...(failure.value_known ? [] : [`This mesh's load is not the part's: a ply's stress has no finite value there, and the number grows as the mesh is refined.${why.instead ? ` ${capital(why.instead)}.` : ""}`]),
        ...margin, "Static, linear: the loads at failure are the loads stated times the strength ratio."],
      note: FIRST_PLY, mark };
  }
  if (ASKS_LOAD.test(q) && lowest) {
    const margin = safety ? [marginWords(r, safety.factor, criterion)]
      : /\bmargins?\b|\bsafety\b/.test(q) ? ["No margin of safety is worked out here: no factor of safety is stated."] : [];
    const early = beside?.first && beside.factor ? beside.factor : null;
    const plyLine = `First ply failure at ${ratioOf(r)} × every applied load`;
    return { state: "done", heading: early === null ? plyLine : `It buckles first, at ${beside?.most ?? ""}${ratioOf(early)} × ${beside?.of === "the loads stated" ? "every applied load" : beside?.of}`,
      more: [...(early === null ? [] : [beside?.line ?? "", `${plyLine}.`]), ...checked.filter((line) => early === null || line !== beside?.line), ...(r < 1 ? ["Below 1: a ply fails at the loads stated."] : []), `${where}, ${plyNamed}: ${placeLine.charAt(0).toLowerCase()}${placeLine.slice(1)}`, ...margin, "Static, linear: the loads at failure are the loads stated times the strength ratio."],
      note: FIRST_PLY, mark };
  }
  if (ASKS_RATIO.test(q) && !/\b(?:where|fails?|frist|ply)\b/.test(q) && lowest) {
    // a level asked ("at least 1.5", a factor of safety) is answered Yes or No against it, with the margin of safety
    // the lowest beside a point where the stress has no finite value leads with not known, and the lowest away from it is given
    const heading = safety ? `${r >= safety.factor ? "Yes" : "No"}: the lowest strength ratio, ${ratioOf(r)}, is ${r >= safety.factor ? "at least" : "below"} ${shown(safety.factor, 3)}`
      : spot ? `Not known from this model: the lowest strength ratio by ${criterion}, ${ratioOf(r)}, is on ${where}, ${spot}, where the stress has no finite value.`
      : `${where} has the lowest strength ratio, ${ratioOf(r)}.`;
    return { state: "done", heading, more: [...(safety ? [marginWords(r, safety.factor, criterion)] : []), ...checked, ...awayLine, ratioLine, ...more], note: FIRST_PLY, mark };
  }
  if (ASKS_WHERE.test(q) && lowest) {
    const early = beside?.first ? beside : null;
    const plyLine = `${where} fails first: ${plyNamed}`;
    return { state: "done", heading: early ? `It buckles before any ply fails${early.wall ? `, moving most on ${early.wall}` : ""}` : plyLine,
      more: [...(early ? [early.line, `Of its plies, ${plyLine}.`] : []), ...checked.filter((line) => !buckles.includes(line)), `Strength ratio ${ratioOf(r)}${r < 1 ? ", below 1: it fails at the loads stated" : ""}. ${placeLine}`, ...(early ? [] : buckles), ...[faceStresses(lowest, referenceLoad(steps))].filter(Boolean), ...more], note: FIRST_PLY, mark };
  }
  if (/(displac|deflect|move|tip|bend|sag|droop|sink|sunk|dip|drop|sway|twist|point)/.test(q) || /\bhow\s+(?:far|much)\b.*\b(?:go|give|gives)\b/.test(q)) {
    const largest = `The largest displacement is ${words.displacement}.`;
    const probes = words.probes.map((p) => `${p.id}, ${p.where}: ${p.moved} along x, y and z.`);
    const moving = [...(words.settle?.note ? [words.settle.note] : []), ...(words.curved ? [words.curved.note] : [])];
    if (probes.length === 1) return { state: "done", heading: probes[0], more: [...moving, largest], note: "Static, linear: the displacement scales with the loads." };
    if (probes.length) return { state: "done", heading: "How far each point read moves, along x, y and z:", more: [...moving, ...probes, largest], note: "Static, linear: the displacement scales with the loads." };
    return { state: "done", heading: largest, more: moving, note: "Static, linear: the displacement scales with the loads." };
  }
  if (/(reaction|support|root|clamp|force|moment)/.test(q) && words.supports.length) {
    return { state: "done", heading: words.supports.map((s) => `${s.id}: ${s.force}`).join("; "),
      more: words.supports.map((s) => `${s.id} moment: ${s.moment}`).concat(words.balance.line),
      // a pull's first solve is linear at the whole move stated: its reactions are not a force the part reaches
      note: words.progressive?.pulled ? `These are the reactions at the whole move stated with no ply failed. The largest force ${words.progressive.support} reaches is ${words.progressive.largest}.` : null };
  }
  return { state: "failed", heading: "This is not answered from the result yet",
    more: [`Ask which wall has the lowest strength ratio, where it fails first, by which criterion, at what load, whether it holds, the largest displacement, how far a point read moves, the supports' reactions${standing ? ", or whether its checks hold" : ""}.`], note: null };
}

/** 1456000 as "1.456 × 10⁶": four figures and a power of ten, for a value too large to read written out. */
function powerOfTen(value: number): string {
  const [figures, power] = value.toExponential(3).split("e");
  return `${figures} × 10${[...String(Number(power))].map((c) => (c === "-" ? "⁻" : "⁰¹²³⁴⁵⁶⁷⁸⁹"[Number(c)])).join("")}`;
}

/** The bending stiffness EI a strip's deflection implies (ADR-0198 amendment 6), as the solve worked it. */
function stiffnessAnswer(result: PartResult): PlanAnswer {
  const s = result.implied_stiffness;
  if (!s) return { state: "failed", heading: "No single bending stiffness EI is worked out for this part",
    more: ["One EI describes a flat strip with no hole, held at its ends alone and loaded normal to itself. For any other part, ask how far a point moves."], note: null };
  const formula = s.formula?.replace(/\^2/g, "²").replace(/\^3/g, "³").replace(/delta/g, "δ").replace(/\s\/\s/, " / ");
  const load = [...(s.force_N ? [`F = ${shown(s.force_N, 4)} N`] : []), ...(s.moment_N_mm ? [`M = ${shown(s.moment_N_mm, 4)} N·mm`] : [])];
  const values = `${[...load, `L = ${shown(s.length_mm, 4)} mm`].join(", ")} and δ = ${shown(s.deflection_mm, 4)} mm at ${s.probe ? `${s.probe}, ` : ""}${at(s.at_mm)}`;
  return { state: "done", heading: `The deflection implies a bending stiffness EI of ${powerOfTen(s.EI_N_mm2)} N·mm² (${shown(s.EI_N_m2, 4)} N·m²).`,
    more: [formula ? `EI = ${formula}, with ${values}.` : `From beam theory for these supports and loads, with ${values}.`,
      `It is the whole ${shown(s.width_mm, 4)} mm width's, and counts all of the deflection as bending, the part from transverse shear included.`],
    note: "Static, linear. A stiffness only: it says nothing of the strip's strength." };
}

/** One height read through a point (ADR-0198 amendment 4) in a line: where, the ply or the two plies of an interface, sigma_x, sigma_y
 * and tau_xy in the wall's 0 and 90 degree directions (both plies' on an interface, below / above), and tau_xz and tau_yz. */
export function probeHeightLine(probe: PartResultProbe, h: PartProbeHeight): string {
  const mpa = (v: number) => `${Number(v.toPrecision(4))}`;
  const plies = h.plies.map((p) => `${p.ply} (${angle(p.angle_degrees)}°)`).join(" / ");
  const component = (k: number) => h.plies.map((p) => mpa(p.stress_wall_MPa[k])).join(" / ");
  const shear = h.transverse_shear_MPa ? `; τxz ${mpa(h.transverse_shear_MPa[0])}, τyz ${mpa(h.transverse_shear_MPa[1])} MPa` : "";
  return `${probe.id}${probe.name ? ` (${probe.name})` : ""} at ${at(probe.at_mm)}, ${h.asked} (${mpa(h.height_mm)} mm from the middle), `
    + `${h.on_interface ? "between plies" : "ply"} ${plies}: σx ${component(0)}, σy ${component(1)}, τxy ${component(2)} MPa${shear}.`;
}

/** The example part the page offers before a file is brought (ADR-0172 amendment 4): a C-channel of our own drawing, 400 mm long, a
 * 60 mm web and two 30 mm flanges, as three surfaces. It is read by the service as any file is; nothing about it is known ahead. */
export const EXAMPLE_PART = {
  path: "/examples/c-channel.step",
  name: "example-c-channel.step",
  says: "a C-channel, 400 mm long",
  request: "IM7/8552 [45/-45/0/90]s on every wall, clamp the end at x = 0, 200 N in -z on the end at x = 400, solve",
} as const;
