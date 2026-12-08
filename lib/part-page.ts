/**
 * The part's page (ADR-0172): any part read from a STEP file, drawn with what each wall is, planned from the engineer's sentence and
 * solved. These are its words and colours, read from what the fea package answered (the map, its drawing, the setup's check, the
 * part-result); nothing here computes a result (ADR-0001). Pure, so `tests/part-page.test.ts` holds it.
 */
import type { CardVerdict } from "./wing";
import { shown, WING_MATERIALS } from "./wing";
import { marginRgb } from "./wing-model";
import { customerText } from "./studio-copy";
import type { PartCheck, PartLoad, PartMap, PartNotKnown, PartResult, PartResultWall, PartSetup, PartSolve, PartWall, Plan } from "./studio-api";
import type { PlanAnswer } from "./plan-kinds";

/** The quiet tones the walls are drawn in by role, in the order the roles first appear in the map: greys with a little colour, so the
 * part reads as its parts without any one of them standing out. */
export const ROLE_TONES: readonly (readonly [number, number, number])[] = [
  [128, 142, 163], [146, 158, 136], [166, 152, 138], [140, 135, 165], [134, 160, 156], [165, 139, 146],
];
/** A wall the result does not reach (no ratio): the wing's grey of no result. */
export const UNSOLVED_RGB: readonly [number, number, number] = [92, 96, 106];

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
const materialName = (id: string): string => WING_MATERIALS.find((m) => m.id === id)?.name ?? id;
const angle = (a: number): string => `${a < 0 ? "−" : ""}${shown(Math.abs(a), 3)}`;

/** A region's plies as a layup: the angles from side A, written once with "s" when the second half mirrors the first. */
export function layupWords(plies: readonly { angle_degrees: number }[]): string {
  const angles = plies.map((p) => p.angle_degrees);
  const half = angles.length / 2;
  const mirrored = angles.length >= 2 && angles.length % 2 === 0 && angles.slice(0, half).every((a, i) => a === angles[angles.length - 1 - i]);
  return mirrored ? `[${angles.slice(0, half).map(angle).join("/")}]s` : `[${angles.map(angle).join("/")}]`;
}

/** The setup as the model tree lists it, read-only: each region's walls and layup, each support, each load and the criterion. */
export type SetupRows = { regions: { id: string; walls: string; layup: string; detail: string }[]; supports: { id: string; holds: string; on: string }[];
  loads: { id: string; is: string; on: string }[]; probes: { id: string; on: string }[]; criterion: string;
  materials: { id: string; name: string; constants: string }[] };

const edgeList = (on: readonly (string | { wall: string; edge: string })[]): string => {
  const edges = on.map((o) => (typeof o === "string" ? o : `${o.wall} ${o.edge}`));
  return edges.length > 4 ? `${edges.length} edges: ${edges.slice(0, 3).join(", ")}…` : edges.join(", ");
};

function loadWords(load: PartLoad): string {
  if (load.is === "pressure" && typeof load.pressure_kPa === "number") {
    const sine = load.distribution === "sine" ? " at the middle, falling as a double half-sine to nothing on the sides" : "";
    return `Pressure ${shown(load.pressure_kPa, 4)} kPa${sine}${load.pushes_on ? `, pushing on ${load.pushes_on === "side_a" ? "side A" : "side B"}` : ""}`;
  }
  if (Array.isArray(load.force_N)) return `${capital(load.is)} (${load.force_N.map((v) => shown(v, 4)).join(", ")}) N`;
  return capital(load.is);
}

export function setupRows(setup: PartSetup, check: PartCheck | null): SetupRows {
  const own = new Map((setup.materials ?? []).map((m) => [m.id, m.name] as const)); // the setup's own materials, by their names
  return {
    regions: setup.regions.map((r) => {
      const materials = [...new Set(r.plies.map((p) => p.material))].map((id) => own.get(id) ?? materialName(id)).join(", ");
      const checked = (Array.isArray(check?.regions) ? check.regions as { id?: unknown; thickness_mm?: unknown }[] : []).find((c) => c.id === r.id);
      const thickness = typeof checked?.thickness_mm === "number" ? `, ${shown(checked.thickness_mm, 4)} mm` : ""; // the check's, never added up here
      return { id: r.id, walls: wallList(r.walls), layup: `${materials} ${layupWords(r.plies)}`, detail: `${r.plies.length} plies${thickness}` };
    }),
    supports: setup.supports.map((s) => ({ id: s.id, holds: capital(s.holds), on: edgeList(s.on) })),
    loads: setup.loads.map((l) => ({ id: l.id, is: loadWords(l), on: l.on ? edgeList(l.on) : `${l.wall ?? "–"} at ${at(l.at_mm)}` })),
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

/** The solve's stages in plain words, as the job names them; `settle`, the study of a part's holes (ADR-0169 amendment 6, ADR-0182
 * amendment 8); `refine`, the study of its displacement (ADR-0182 amendment 10). */
const STAGE_WORDS: Record<string, string> = { check: "Checking the setup", mesh: "Meshing the walls", solve: "Solving", read: "Reading the result",
  settle: "Refining the mesh round the holes until the answer settles", refine: "Refining the whole mesh until the displacement settles",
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

/** The walls by their lowest strength ratio, lowest first; a wall with none last. */
export function wallsByRatio(result: PartResult): PartResultWall[] {
  const key = (w: PartResultWall) => w.lowest_strength_ratio ?? Number.POSITIVE_INFINITY;
  return [...result.walls].sort((a, b) => key(a) - key(b));
}

/** The result in the words of the results panel: the largest displacement and where, each wall's lowest strength ratio with its ply,
 * angle and mode, each support's force and moment, and the checks that it balances as one plain line. */
export type ResultWords = {
  displacement: string;
  probes: { id: string; where: string; moved: string }[];
  lowest: PartResultWall | null;
  /** `where` says where a wall's ratio was read when that is at a hole's edge ("at the edge of hole H1"), else it is empty. */
  walls: { id: string; name: string; ratio: string; ply: string; mode: string; where: string; lowest: boolean; coarse: boolean; unknown: boolean;
    notKnown: boolean }[];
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
  /** Whether a second solver agrees with the answer (ADR-0182 amendment 4); null for an answer it does not check. */
  second: SecondSolver | null;
  basis: string;
};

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

/** The mesh check's name in the part-result (`part_solve.MESH_CHECK`). */
export const MESH_CHECK = "mesh at small features";

/** The walls whose strength ratio the mesh leaves untrusted, and the check's sentence, when the mesh is too coarse beside a small
 * feature (a hole, a tight curve, a narrow wall); null when the check passed or a result made before it has none. */
export function coarseMesh(result: PartResult): { line: string; walls: string[] } | null {
  const check = result.checks.find((c) => c.name === MESH_CHECK);
  return check && !check.passed ? { line: `${capital(check.says)}.`, walls: check.walls ?? [] } : null;
}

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

/** The displacement check's name in the part-result (`part_mesh_study.DISPLACEMENT_CHECK`, ADR-0182 amendment 10). */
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

/** Whether the answer is not known from this result's holes: the check did not pass and no ply fails all the same. */
const holesUnknown = (holes: HoleStress | null): holes is HoleStress => holes !== null && !holes.known && !holes.failsAllTheSame;

export function resultWords(result: PartResult, map: PartMap): ResultWords {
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
    probes: (result.probes ?? []).map((p) => ({ id: p.id, where: `${p.name ? `${p.name}, ` : ""}${wallName(named.get(p.wall), p.wall)} at ${at(p.at_mm)}`,
      moved: `(${vectorShown(p.displacement_mm)}) mm` })),
    lowest,
    walls: sorted.map((w) => ({
      id: w.id, name: named.get(w.id)?.name ?? "", ratio: ratioText(w.lowest_strength_ratio),
      ply: w.ply === null ? "–" : `Ply ${w.ply}, ${angle(w.angle_degrees ?? 0)}°`, mode: w.mode ?? "–", where: edgeRead(w), lowest: w === lowest,
      coarse: mesh?.walls.includes(w.id) ?? false, unknown: holesUnknown(holes) && holes.walls.includes(w.id), notKnown: Boolean(w.not_known),
    })),
    supports: result.supports.map((s) => ({
      id: s.id, holds: capital(s.holds), force: `(${vectorShown(s.force_N)}) N`, moment: `(${vectorShown(s.moment_N_mm)}) N·mm`,
    })),
    balance: passed ? { passed, line: "The supports' reactions balance the loads, in force and in moment." }
      : { passed, line: "The supports' reactions do not balance the loads: check the supports before using these numbers." },
    mesh,
    holes,
    settle: displacementSettle(result),
    edges: edgePlies(result),
    curved: curvedWalls(result),
    singular: notKnown(result),
    second: secondSolver(result),
    basis: `${capital(criterionWords(criterion))} criterion, first ply to fail · ${result.mesh.elements.toLocaleString("en-US")} ${elementWords(result)} of ${shown(result.mesh.element_size_mm, 3)} mm · static, linear`,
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
  const lowest = wallsByRatio(result)[0];
  const d = result.displacement;
  const ratio = lowest && lowest.lowest_strength_ratio !== null ? `lowest strength ratio ${ratioText(lowest.lowest_strength_ratio)} on ${lowest.id}, ply ${lowest.ply}; ` : "";
  const coarse = coarseMesh(result);
  const unknown = unknownPast(holeStress(result), coarse);
  const moving = displacementSettle(result);
  const curved = curvedWalls(result);
  const singular = notKnown(result);
  return `Solved: ${ratio}largest displacement ${shown(d.largest_mm, 3)} mm on ${d.wall}`
    + (moving && !moving.settled ? (moving.corners ? "; the displacement is not known to better than how the part's corners are modelled"
      : moving.left ? `; the displacement has not settled: ${moving.left} may remain` : "; the displacement is not known from this mesh") : "")
    + (curved ? `; the displacement may read ${curved.rise} large where ${wallList(curved.walls)} ${curved.walls.length === 1 ? "curves" : "curve"} tightly for ${curved.walls.length === 1 ? "its" : "their"} thickness` : "")
    + (coarse ? `; the mesh is too coarse beside a small feature, so the strength ratio of ${wallList(coarse.walls)} can read high` : "")
    + (unknown.length ? `; the stress at the holes of ${wallList(unknown)} is not known from this mesh` : "")
    + (singular ? `; the lowest strength ratio of ${wallList(singular.walls)} is not known from this model, beside a point where the stress has no finite value` : "");
}

/** The walls whose stress at the holes is not known, past those the mesh check already names: a wall is named once in a line. */
const unknownPast = (holes: HoleStress | null, coarse: { walls: string[] } | null): string[] =>
  (holesUnknown(holes) ? holes.walls.filter((w) => !(coarse?.walls ?? []).includes(w)) : []);

/** The verdict on the project card: the lowest strength ratio, and whether a ply fails under the loads stated. */
export function partVerdict(result: PartResult, map: PartMap): CardVerdict {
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
    const elsewhere = notKnown(result)?.elsewhere ?? null;
    const other = elsewhere ? ` Elsewhere the lowest is ${ratioText(elsewhere.lowest_strength_ratio)}, on ${wallName(map.walls.find((w) => w.id === elsewhere.id), elsewhere.id)}.` : "";
    return { lead: "Not known from this model.", text: "Lowest strength ratio ", value: ratioText(r),
      after: `, on ${where}, ${SINGULAR_PLACES[lowest.not_known.is].place}: the stress there has no finite value.${other}`, tone: "none" };
  }
  return r >= 1
    ? { lead: "Holds.", text: "Lowest strength ratio ", value: ratioText(r), after: `, on ${where}: no ply fails under the loads stated.`, tone: "holds" }
    : { lead: "A ply fails.", text: "Lowest strength ratio ", value: ratioText(r), after: `, on ${where}: below 1, a ply fails under the loads stated.`, tone: "past" };
}

/** What a strength ratio is not: said beside every answer that gives one. */
export const FIRST_PLY = "The strength ratio is the factor on the loads at which the first ply reaches its strength by the criterion: it is not the part's ultimate strength.";

/** An answer step given from the result (ADR-0172), the way a repair's are given from its own: the question read for what it asks of
 * the result, and the numbers the result holds. A question the result does not answer says so, with what can be asked. */
export function partPlanAnswer(question: string, result: PartResult, map: PartMap): PlanAnswer {
  const q = question.toLowerCase();
  const words = resultWords(result, map);
  const lowest = words.lowest;
  const where = lowest ? wallName(map.walls.find((w) => w.id === lowest.id), lowest.id) : "";
  const edge = lowest ? edgeRead(lowest) : "";
  const ratioLine = lowest ? `${where}: ${ratioText(lowest.lowest_strength_ratio)}, ply ${lowest.ply} at ${angle(lowest.angle_degrees ?? 0)}°, ${lowest.mode ?? "mode not given"}, by ${criterionWords(lowest.criterion)}${edge ? `, read ${edge}` : ""}.` : "";
  const more = words.walls.filter((w) => !w.lowest).map((w) => `${w.name ? `${w.id} (${w.name})` : w.id}: ${w.ratio}, ${w.ply.toLowerCase()}, ${w.mode}`);
  const coarse = words.mesh;
  const holes = holesUnknown(words.holes) ? words.holes : null;
  const said = [...(holes ? [holes.line] : []), ...(coarse ? [coarse.line] : []), ...(words.singular ? [words.singular.line] : []),
    ...(words.edges ? [words.edges.line] : [])];
  const spot = lowest?.not_known ? SINGULAR_PLACES[lowest.not_known.is].place : "";
  if (/\b(holds?|fails?|safe|survives?|breaks?|ok)\b/.test(q) && lowest) {
    const r = lowest.lowest_strength_ratio ?? 0;
    const heading = holes ? `Not known from this mesh: the lowest strength ratio is ${ratioText(r)}, on ${where}, but the stress at the holes of ${wallList(holes.walls)} is not known from it.`
      : r < 1 ? `No: the lowest strength ratio is ${ratioText(r)}, on ${where}, below 1.`
      : coarse ? `Not known from this mesh: the lowest strength ratio is ${ratioText(r)}, on ${where}, but the strength ratio of ${wallList(coarse.walls)} can read high.`
      : spot ? `Not known from this model: the lowest strength ratio, ${ratioText(r)}, is on ${where}, ${spot}, where the stress has no finite value.`
      : `Yes: the lowest strength ratio is ${ratioText(r)}, on ${where}.`;
    return { state: "done", heading, more: [...said, ratioLine, ...more], note: FIRST_PLY };
  }
  if (/(strength|ratio|weak|critical|lowest|most loaded|reserve|margin)/.test(q) && lowest) {
    return { state: "done", heading: `${where} has the lowest strength ratio, ${ratioText(lowest.lowest_strength_ratio)}.`,
      more: [...said, ratioLine, ...more], note: FIRST_PLY };
  }
  if (/(displac|deflect|move|tip|bend|sag|twist|point)/.test(q)) {
    const largest = `The largest displacement is ${words.displacement}.`;
    const probes = words.probes.map((p) => `${p.id}, ${p.where}: ${p.moved} along x, y and z.`);
    const moving = [...(words.settle?.note ? [words.settle.note] : []), ...(words.curved ? [words.curved.note] : [])];
    if (probes.length === 1) return { state: "done", heading: probes[0], more: [...moving, largest], note: "Static, linear: the displacement scales with the loads." };
    if (probes.length) return { state: "done", heading: "How far each point read moves, along x, y and z:", more: [...moving, ...probes, largest], note: "Static, linear: the displacement scales with the loads." };
    return { state: "done", heading: largest, more: moving, note: "Static, linear: the displacement scales with the loads." };
  }
  if (/(reaction|support|root|clamp|force|moment)/.test(q) && words.supports.length) {
    return { state: "done", heading: words.supports.map((s) => `${s.id}: ${s.force}`).join("; "),
      more: words.supports.map((s) => `${s.id} moment: ${s.moment}`).concat(words.balance.line), note: null };
  }
  return { state: "failed", heading: "This is not answered from the result yet",
    more: ["Ask which wall has the lowest strength ratio, whether it holds, the largest displacement, how far a point read moves, or the supports' reactions."], note: null };
}

/** The example part the page offers before a file is brought (ADR-0172 amendment 4): a C-channel of our own drawing, 400 mm long, a
 * 60 mm web and two 30 mm flanges, as three surfaces. It is read by the service as any file is; nothing about it is known ahead. */
export const EXAMPLE_PART = {
  path: "/examples/c-channel.step",
  name: "example-c-channel.step",
  says: "a C-channel, 400 mm long",
  request: "IM7/8552 [45/-45/0/90]s on every wall, clamp the end at x = 0, 200 N in -z on the end at x = 400, solve",
} as const;
