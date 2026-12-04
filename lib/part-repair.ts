/**
 * A repair on any wall of a part, worked on the part's page (slice 6; ADR-0172 amendment 3): the part solved as it is set up, the
 * wall's largest in-plane running load within the repair's reach of the damage, the engine's stepped patch repair cut from that wall's
 * own layup along that load, and its stepped lap worked by hand (ADR-0130, ADR-0131). These are the answer's types
 * (`anisotropy.part-repair.v1`, read by `readPartRepairJob` in studio-api.ts), its stages in plain words, its answer in the chat (short
 * first: whether the adhesive stays elastic at the wall's load there, the two loads, the repair in one line, the load's direction and
 * sense, then the basis and `NOT_THE_STRENGTH`), its tables in the results panel, and the repair file handed to the repair page.
 *
 * The engine gives no strength for a repair (ADR-0136): nothing here says the repair carries a load, passes or fails, gives a margin or
 * a ratio of the two loads; "elastic limit load", never "limit load" alone. Every number is the answer's own, rounded only to be shown;
 * nothing here computes a result (ADR-0001). Pure, so `tests/part-repair.test.ts` holds it.
 */
import { shown, type CardVerdict } from "./wing";
import { customerText } from "./studio-copy";
import { layupWords, partPlanAnswer, wallName } from "./part-page";
import { inSentence, NOT_THE_STRENGTH, peakPlace, REPAIR_STORAGE_KEY, type RepairDescription, type RepairReport } from "./repair";
import type { PlanAnswer } from "./plan-kinds";
import type { PartMap, PartResult, PartSetup, PartSolve, PartWall } from "./studio-api";

/** What a part's repair step asks for (the planner's `repair`, slice 6 contract): the wall, the place, the damage, the kind, the side, the
 * steps, the cover or the patch, the adhesive. The page reads none of it: it sends it back with the repair as the server wrote it. */
export type PartRepairAsk = Record<string, unknown>;

/** The line nearest the repair's site (ADR-0175): the wall's own edge, a hole's edge (each by the map's id) or the joint with another
 * wall (no id), the walls it meets and their names, and its nearest point. */
export type PartRepairLine = { is: "edge" | "hole" | "joint"; edge: string | null; meets: string[]; names: string[]; at_mm: number[] | null };
/** Where the repair is: the point the sentence wrote (or the wall's lowest strength ratio's place, and that ratio), the nearest point of
 * the wall's mid-surface, how far the two are apart and how far they may be, and the nearest line of the wall, how far. */
export type PartRepairSite = {
  asked_mm: number[] | null; lowest_strength_ratio: boolean; strength_ratio: number | null; at_mm: number[]; off_by_mm: number | null;
  within_mm: number | null; edge_mm: number | null; edge: PartRepairLine | null;
};
/** The load at the repair: the largest in-plane running load in size among the wall's points within the repair's reach, signed (tension
 * positive), its direction from the wall's 0 degree direction, the load across it, the resultants there in the element's axes, where,
 * and how many points were within reach. */
export type PartRepairLoad = {
  running_N_per_mm: number; sense: "tension" | "compression"; direction_degrees: number; at_mm: number[] | null; across_N_per_mm: number | null;
  N_N_per_mm: number[] | null; M_N: number[] | null; points: number | null; reach_mm: number | null;
};
/** The repair as cut: its kind and side, its damage and steps, its width, and its plies in the wall's axes and in the load's. */
export type PartRepairCut = {
  kind: "flush" | "external"; cut_from: "side_a" | "side_b"; damage_diameter_mm: number; steps: number; step_length_mm: number; plies_per_step: number;
  width_mm: number; wall_stack_degrees: number[]; stack_in_load_axes_degrees: number[]; patch_in_load_axes_degrees: number[]; cover_in_load_axes_degrees: number[];
};
/** The repair worked by hand at the wall's load: the largest shear stress in the adhesive and where (the engine's words), the load at the
 * adhesive's elastic limit, and the engine's whole report, as the repair page's hand calculation has it. */
export type PartRepairHand = { largest_shear_MPa: number; at: string | null; elastic_limit_load_N_per_mm: number | null; report: RepairReport };
/** A part's repair (`anisotropy.part-repair.v1`): whether the adhesive stays elastic at the wall's load at the repair, the wall, the site,
 * the load, the repair, its repair file (the engine's own table, the repair page's), the hand calculation, what was not done, the setup
 * as solved, its check and the part-result. Only these fields are read. */
export type PartRepair = {
  state: string; says: string | null; elastic: boolean | null;
  wall: { id: string; name: string | null; region: string | null };
  site: PartRepairSite; load: PartRepairLoad; repair: PartRepairCut; repair_file: RepairDescription; hand: PartRepairHand;
  basis: string | null; not_the_strength: string | null; setup: PartSetup | null; setup_check: string | null; part_result: PartResult; seconds: number | null;
};
/** A part's repair as it stands (`/v1/part-repairs`): a job as a part's solve is, its stages the repair's (check, mesh, solve, site,
 * repair), its result the repair once done. */
export type PartRepairJob = Omit<PartSolve, "result"> & { result: PartRepair | null };

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const n = (value: number | null | undefined, digits = 4): string => shown(value, digits);
const point = (p: readonly number[] | null | undefined): string => (p ? `(${p.map((v) => n(v)).join(", ")}) mm` : "–");
const degrees = (a: number): string => `${n(a)}°`;

// ------------------------------------------------------------------------------------------------------------------ the stages

/** The repair's stages as its job names them, in plain words: the part solved, the load found at the repair, the repair worked by hand. */
export const REPAIR_STAGE_WORDS: Readonly<Record<string, string>> = {
  check: "Checking the setup", mesh: "Meshing the walls", solve: "Solving the part", site: "Finding the load at the repair", repair: "Working the repair by hand",
};

/** Why a repair did not end done, fit to show: the repair's own sentence, or, when that names a tool or a path, what to do. */
export function repairRefusedWords(job: Pick<PartRepairJob, "state" | "problem" | "message">): string {
  if (job.state === "failed") return customerText(job.problem) ?? "The repair could not be worked on this part. Check the place and the sizes, then approve the plan again.";
  return customerText(job.message) ?? "The repair stopped before it finished. Approve the plan again to start it again.";
}

/** Where a repair stands, in a few words: waiting, its stage, worked, or why it stopped. */
export function repairWords(job: PartRepairJob): string {
  if (job.state === "queued") return "Waiting for a solver";
  if (job.state === "running") {
    const stage = job.stage ?? job.stages.find((s) => !job.stages_done.includes(s)) ?? "check";
    return REPAIR_STAGE_WORDS[stage] ?? capital(stage);
  }
  if (job.state === "done") return "Worked by hand";
  return repairRefusedWords(job);
}

// ------------------------------------------------------------------------------------------------------------------ the words

/** A wall as a sentence names it: the file's name for it in lower case ("the lower skin"), or its role and id ("the skin W2"). */
export function wallCalled(id: string, map: PartMap | null, named: string | null = null): string {
  const wall = map?.walls.find((w) => w.id === id);
  const name = wall?.name ?? named;
  if (name) return `the ${/^[A-Z][a-z]/.test(name) ? name.charAt(0).toLowerCase() + name.slice(1) : name}`;
  return `the ${wall?.role.is ?? "wall"} ${id}`;
}

/** A side of a wall in words, with what the part map says it is where it says: "side A (the outer side)". A side B whose side A is the
 * outer one is the inner one, and the other way round. */
export function sideWords(wall: PartWall | undefined, side: "side_a" | "side_b"): string {
  const is = (s: unknown): string | null => (s && typeof s === "object" && typeof (s as { is?: unknown }).is === "string" ? (s as { is: string }).is : null);
  const a = is(wall?.side_a), b = is(wall?.side_b);
  const other: Record<string, string> = { outer: "inner", inner: "outer" };
  const said = side === "side_a" ? a ?? (b ? other[b] : null) : b ?? (a ? other[a] : null);
  return `${side === "side_a" ? "side A" : "side B"}${said ? ` (the ${said} side)` : ""}`;
}

/** The 0 degree direction of the wall's region, when it lies along an axis of the part: "along y". */
function zeroAlong(result: PartRepair): string | null {
  const region = result.setup?.regions.find((r) => r.id === result.wall.region);
  const zero = region?.zero_degrees;
  if (!Array.isArray(zero) || zero.length !== 3) return null;
  const k = zero.findIndex((v) => Math.abs(v) > 0.999);
  return k < 0 ? null : `along ${zero[k] < 0 ? "−" : ""}${"xyz"[k]}`;
}

/** The repair in one line: its kind, its steps and their length, its width and the side it is cut from or bonded on. */
export function repairLine(result: PartRepair, map: PartMap | null): string {
  const r = result.repair;
  const wall = map?.walls.find((w) => w.id === result.wall.id);
  const plies = r.plies_per_step > 1 ? `, ${r.plies_per_step} plies a step` : "";
  const what = r.kind === "external" ? "A patch bonded on top over the hole" : "A flush repair";
  const side = r.kind === "external" ? `bonded on ${sideWords(wall, r.cut_from)}` : `cut from ${sideWords(wall, r.cut_from)}`;
  return `${what}: ${r.steps} ${r.steps === 1 ? "step" : "steps"} of ${n(r.step_length_mm)} mm${plies}, ${n(r.width_mm)} mm across, ${side}.`;
}

/** The load's sense and direction, and what follows from a compressive one: the elastic stepped lap gives the same shear either way,
 * and the wall's buckling at the repair is not checked. */
export function directionLine(result: PartRepair, map: PartMap | null): string {
  const l = result.load;
  const along = zeroAlong(result);
  const where = `${degrees(l.direction_degrees)} from ${wallCalled(result.wall.id, map, result.wall.name)}'s 0° direction${along ? ` (${along})` : ""}`;
  if (l.sense === "compression") {
    return `The load is compression, at ${where}: the elastic stepped lap gives the same shear either way, and the wall's buckling at the repair is not checked.`;
  }
  return `The load is tension, at ${where}; the repair's plies are turned to it.`;
}

/** What the answer rests on, in the repair's own sentences when they are fit to show, else the page's: the part is not solved again with
 * the repair in it; the load across and the wall's bending at the repair are not in the repair's slice; the wall is taken flat there; by
 * hand, elastic. */
export const REPAIR_BASIS = "The part is not solved again with the repair in it. The load across and the wall's bending at the repair are not in the "
  + "repair's slice, and the wall is taken flat there. By hand, elastic.";

/** The repair's answer as the chat gives it, short and plain first. */
export type PartRepairSaid = {
  elastic: boolean | null;
  /** whether the adhesive stays elastic at the wall's load at the repair */
  heading: string;
  /** the two loads: the wall's at the repair and the adhesive's elastic limit load */
  loads: string;
  /** the repair in one line */
  repair: string;
  /** the load's direction and sense */
  direction: string;
  basis: string;
  notTheStrength: string;
};

export function partRepairAnswer(result: PartRepair, map: PartMap | null): PartRepairSaid {
  const wall = wallCalled(result.wall.id, map, result.wall.name);
  const load = `${n(Math.abs(result.load.running_N_per_mm))} N/mm`;
  const limit = result.hand.elastic_limit_load_N_per_mm;
  const heading = result.elastic === null || limit === null ? "No elastic limit load: the adhesive states no shear strength"
    : result.elastic ? `The adhesive stays elastic at ${wall}'s load at the repair`
    : `The adhesive is past its elastic limit at ${wall}'s load at the repair`;
  const loads = limit === null ? `The load there is ${load}.`
    : `The load there is ${load}; the adhesive's elastic limit load is ${n(limit)} N/mm, by hand.`;
  return { elastic: limit === null ? null : result.elastic, heading, loads, repair: repairLine(result, map), direction: directionLine(result, map),
    basis: customerText(result.basis) ?? REPAIR_BASIS, notTheStrength: NOT_THE_STRENGTH };
}

/** The repair's end in one line, as its step says it and reports it. */
export function repairedLine(result: PartRepair, map: PartMap | null = null): string {
  const said = partRepairAnswer(result, map);
  return `${said.heading}. ${said.loads}`;
}

/** The verdict on the project card, as the repair page words its own: whether the adhesive is elastic at the wall's load, and the load at
 * its elastic limit by hand, set apart. */
export function partRepairVerdict(result: PartRepair): CardVerdict {
  const load = `${n(Math.abs(result.load.running_N_per_mm))} N/mm`;
  const limit = result.hand.elastic_limit_load_N_per_mm;
  if (limit === null || result.elastic === null) {
    return { lead: `${load} at the repair.`, text: "The adhesive states no shear strength, so no elastic limit load is given.", value: null, after: "", tone: "none" };
  }
  return { lead: result.elastic ? `The adhesive stays elastic at ${load}.` : `The adhesive is past its elastic limit at ${load}.`,
    text: "By hand, it reaches its elastic limit at ", value: `${n(limit)} N/mm`, after: ".", tone: result.elastic ? "holds" : "past" };
}

/** The results card's rows, short: the load at the repair with its sense and direction, the elastic limit load, the repair, the site. */
export function repairCardRows(result: PartRepair, map: PartMap | null): { id: string; name: string; value: string }[] {
  const l = result.load, r = result.repair, s = result.site;
  const limit = result.hand.elastic_limit_load_N_per_mm;
  const wall = map?.walls.find((w) => w.id === result.wall.id);
  return [
    { id: "load", name: "Load at the repair", value: `${n(Math.abs(l.running_N_per_mm))} N/mm, ${l.sense}, ${degrees(l.direction_degrees)} from the 0° direction` },
    { id: "limit", name: "Elastic limit load", value: limit === null ? "None: no shear strength stated" : `${n(limit)} N/mm, by hand` },
    { id: "repair", name: "Repair", value: `${r.kind === "external" ? "On top" : "Flush"}, ${r.steps} × ${n(r.step_length_mm)} mm, ${n(r.width_mm)} mm across` },
    { id: "site", name: "Site", value: `${wallName(wall, result.wall.id)}${s.off_by_mm !== null ? `, ${n(s.off_by_mm)} mm from the point given` : ""}` },
  ];
}

/** The results panel's table of the site and its load: the wall, the point asked and the site found, the nearest edge, the repair's
 * reach and the points within it, the load with its sense, direction and the load across it, the resultants there and where. */
export function siteRows(result: PartRepair, map: PartMap | null): { id: string; name: string; value: string }[] {
  const s = result.site, l = result.load;
  const wall = map?.walls.find((w) => w.id === result.wall.id);
  const others = (s.edge?.meets ?? []).map((id) => wallName(map?.walls.find((w) => w.id === id), id)).join(" and ");
  const line = !s.edge ? "" : s.edge.is === "joint" ? `The joint with ${others}`
    : `${s.edge.is === "hole" ? "A hole's edge" : "Its edge"}${s.edge.edge ? ` ${s.edge.edge}` : ""}${others ? `, where it meets ${others}` : ""}`;
  const rows = [
    { id: "wall", name: "Wall", value: wallName(wall, result.wall.id) },
    { id: "asked", name: "Asked at", value: s.lowest_strength_ratio ? "Where the wall's strength ratio is lowest" : point(s.asked_mm) },
    { id: "site", name: "Site on the wall", value: `${point(s.at_mm)}${s.off_by_mm !== null && !s.lowest_strength_ratio ? `, ${n(s.off_by_mm)} mm from the point given` : ""}` },
    { id: "edge", name: "Nearest edge or joint", value: line && s.edge_mm !== null ? `${line}, ${n(s.edge_mm)} mm away` : "–" },
    { id: "reach", name: "Repair's reach", value: l.reach_mm === null ? "–" : `${n(l.reach_mm)} mm from the site${l.points !== null ? `, ${l.points.toLocaleString("en-US")} points of the wall within it` : ""}` },
    { id: "load", name: "Load at the repair", value: `${n(Math.abs(l.running_N_per_mm))} N/mm, ${l.sense}` },
    { id: "direction", name: "Its direction", value: `${degrees(l.direction_degrees)} from the wall's 0° direction` },
    { id: "across", name: "Load across it", value: l.across_N_per_mm === null ? "–" : `${n(l.across_N_per_mm)} N/mm` },
    { id: "resultants", name: "Nx, Ny, Nxy there", value: l.N_N_per_mm ? `(${l.N_N_per_mm.map((v) => n(v)).join(", ")}) N/mm` : "–" },
    { id: "moments", name: "Mx, My, Mxy there", value: l.M_N ? `(${l.M_N.map((v) => n(v)).join(", ")}) N·mm/mm` : "–" },
    { id: "at", name: "Where it is largest", value: point(l.at_mm) },
  ];
  return rows.filter((r) => r.value !== "–");
}

const stackWords = (angles: readonly number[]): string => (angles.length ? layupWords(angles.map((a) => ({ angle_degrees: a }))) : "none");

/** The results panel's rows of the repair as cut and worked: its kind and side, the damage, the steps, its width, the wall's layup from
 * side A and in the load's axes from the lowest ply up, the patch and the cover, the largest bondline shear and where, and the elastic
 * limit load. */
export function repairRows(result: PartRepair, map: PartMap | null): { id: string; name: string; value: string }[] {
  const r = result.repair, h = result.hand;
  const wall = map?.walls.find((w) => w.id === result.wall.id);
  const peak = h.report?.lap?.answer ? peakPlace(h.report) : h.at ? `at ${inSentence(h.at)}` : "";
  return [
    { id: "kind", name: "Kind", value: `${r.kind === "external" ? "Patch bonded on top" : "Flush, in a stepped cut"}, ${r.kind === "external" ? "on" : "from"} ${sideWords(wall, r.cut_from)}` },
    { id: "damage", name: r.kind === "external" ? "Hole" : "Damage", value: `${n(r.damage_diameter_mm)} mm across` },
    { id: "steps", name: "Steps", value: `${r.steps} of ${n(r.step_length_mm)} mm, ${r.plies_per_step} ${r.plies_per_step === 1 ? "ply" : "plies"} each` },
    { id: "width", name: "Across", value: `${n(r.width_mm)} mm` },
    { id: "wall-stack", name: "Wall's layup, from side A", value: stackWords(r.wall_stack_degrees) },
    { id: "stack", name: "In the load's axes, lowest first", value: stackWords(r.stack_in_load_axes_degrees) },
    ...(r.patch_in_load_axes_degrees.length ? [{ id: "patch", name: "Patch plies, deepest first", value: stackWords(r.patch_in_load_axes_degrees) }] : []),
    ...(r.cover_in_load_axes_degrees.length ? [{ id: "cover", name: "Cover plies, lowest first", value: stackWords(r.cover_in_load_axes_degrees) }] : []),
    { id: "shear", name: "Largest bondline shear", value: `${n(h.largest_shear_MPa)} MPa${peak ? `, ${peak}` : ""}` },
    { id: "limit", name: "Elastic limit load", value: h.elastic_limit_load_N_per_mm === null ? "None: no shear strength stated" : `${n(h.elastic_limit_load_N_per_mm)} N/mm` },
  ];
}

// ------------------------------------------------------------------------------------------------------------------ an answer step

/** What a question about the repair asks, by its words: whether it holds (a strength, a margin, a factor), which the check does not
 * give; or the repair itself (its adhesive, its load, its elastic limit). */
const VERDICT = /(strong enough|strength|margin|safety factor|reserve factor|will it hold|does it hold|hold up|\bholds?\b|\bsafe\b|\bok\b)/i;
const ABOUT_REPAIR = /(repair|adhesive|bond|patch|elastic|limit|steps?|scarf|flush|shear)/i;

/** An answer step of a repair's plan given from the repair (ADR-0172 amendment 3): a question about the repair is answered with its lead
 * and its two loads; one that asks whether it holds is told what the check gives instead (the adhesive's elastic limit load beside the
 * wall's load, not a strength or margin); any other is asked of the part solved as it is set up, as a solve's answer steps are. */
export function repairPlanAnswer(question: string, result: PartRepair, map: PartMap): PlanAnswer {
  const said = partRepairAnswer(result, map);
  if (VERDICT.test(question) && ABOUT_REPAIR.test(question)) {
    return { state: "done", heading: "The check gives the adhesive's elastic limit load beside the wall's load, not a strength or margin.",
      more: [`${said.heading}.`, said.loads], note: NOT_THE_STRENGTH };
  }
  if (ABOUT_REPAIR.test(question)) return { state: "done", heading: `${said.heading}.`, more: [said.loads, said.repair, said.direction], note: NOT_THE_STRENGTH };
  return partPlanAnswer(question, result.part_result, map);
}

// ------------------------------------------------------------------------------------------------------------------ the repair page

/** The repair file written where the repair page keeps its one repair (`REPAIR_STORAGE_KEY`, ADR-0135), as the engine's table: the
 * repair page then opens it and works it at its stated load. False where the browser's storage is blocked. */
export function writeRepairFile(storage: Pick<Storage, "setItem"> | null, file: RepairDescription): boolean {
  if (!storage) return false;
  try { storage.setItem(REPAIR_STORAGE_KEY, JSON.stringify(file)); return true; } catch { return false; }
}

/** What Open in the repair page says before it replaces another repair the repair page keeps: its title, when it has one. */
export function replaceWords(kept: RepairDescription): string {
  const title = typeof kept.title === "string" && kept.title.trim() ? `“${kept.title.trim()}”` : "another repair";
  return `The repair page keeps ${title}. Opening this repair there replaces it.`;
}
