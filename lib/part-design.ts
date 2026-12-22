/**
 * A part's layup designed on its page (ADR-0173, ADR-0172 amendment 2): the design's stages in plain words, its answer in the chat (short
 * and plain first: designed or fell short, the walls' mass, one line per designed region, the basis), its tables in the results panel,
 * and the check the model tree reads once the layup is applied. Everything is read from the design's answer
 * (`anisotropy.part-design.v1`) and the part map; nothing here computes a result (ADR-0001). Pure, so `tests/part-design.test.ts` holds it.
 */
import { shown } from "./wing";
import { customerText } from "./studio-copy";
import { SINGULAR_PLACES, criterionWords, layupWords, partPlanAnswer, wallList, wallName } from "./part-page";
import type { PlanAnswer } from "./plan-kinds";
import type { CardVerdict } from "./wing";
import type { PartCheck, PartDesign, PartDesignJob, PartDesignRegion, PartMap } from "./studio-api";

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const plural = (word: string): string => (word.endsWith("s") ? word : `${word}s`);
const angle = (a: number): string => `${a < 0 ? "−" : ""}${shown(Math.abs(a), 3)}`;

/** The design's stages in plain words, as its job names them: the check, the mesh, then each round's solve and sizing, and for a part
 * with a hole the study of the verifying solve's holes (`settle`, ADR-0182 amendment 8). */
export function designWords(job: PartDesignJob): string {
  if (job.state === "queued") return "Waiting for a solver";
  if (job.state === "running") {
    const stage = job.stage ?? job.stages.find((s) => !job.stages_done.includes(s)) ?? "check";
    const solves = job.stages.filter((s) => /^solve \d+$/.test(s)).length;
    const round = /^(solve|size) (\d+)$/.exec(stage);
    if (round?.[1] === "solve") return `Solving, round ${round[2]}${solves ? ` of up to ${solves}` : ""}`;
    if (round?.[1] === "size") return `Sizing the layups, round ${round[2]}`;
    if (stage === "check") return "Checking the setup";
    if (stage === "mesh") return "Meshing the walls";
    if (stage === "settle") return "Refining the mesh round the holes until the answer settles";
    return capital(stage);
  }
  if (job.state === "done") return job.result?.state === "fell short" ? "Fell short" : "Designed";
  return designRefusedWords(job);
}

/** Why a design did not end done, fit to show: the design's own sentence, or, when that names a tool or a path, what to do. */
export function designRefusedWords(job: Pick<PartDesignJob, "state" | "problem" | "message">): string {
  if (job.state === "failed") return customerText(job.problem) ?? "The layup could not be designed for this part. Check that the supports hold it, then approve the plan again.";
  return customerText(job.message) ?? "The design stopped before it finished. Approve the plan again to start it again.";
}

/** A strength ratio as the page shows it, to three figures, with more when three would put it on the other side of the target: 1.4996
 * is never shown as 1.50 beside a target of 1.5. Only rounded: nothing is computed from it. */
export function ratioShown(r: number | null | undefined, target: number): string {
  if (r === null || r === undefined || !Number.isFinite(r)) return "–";
  for (let digits = 3; digits < 8; digits += 1) {
    const text = shown(r, digits);
    const back = Number(text.replace(/,/g, "").replace("−", "-"));
    if (!Number.isFinite(back) || (back >= target) === (r >= target)) return text;
  }
  return shown(r, 8);
}

/** A region's walls in words: their roles from the map, then their ids, "the skins and spars (W1 to W4)", "the panel (W1)". */
export function regionWalls(walls: readonly string[], map: PartMap | null): string {
  const roles: { role: string; n: number }[] = [];
  for (const id of walls) {
    const role = map?.walls.find((w) => w.id === id)?.role.is ?? "wall";
    const found = roles.find((r) => r.role === role);
    if (found) found.n += 1; else roles.push({ role, n: 1 });
  }
  const words = roles.map((r) => (r.n === 1 ? r.role : plural(r.role)));
  const listed = words.length > 1 ? `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}` : words[0] ?? "walls";
  return `the ${listed} (${wallList(walls)})`;
}

const many = (walls: readonly string[]) => walls.length > 1;
/** A region's layup and plies, as the tree writes a layup: "[45/−45/0/90]s, 8 plies". */
const startWords = (r: PartDesignRegion) => `${layupWords(r.start.plies)}, ${r.start.count} plies`;
const chosenWords = (r: PartDesignRegion) => `${layupWords(r.chosen.angles_degrees.map((a) => ({ angle_degrees: a })))}, ${r.chosen.count} plies`;
const unchanged = (r: PartDesignRegion) =>
  r.start.count === r.chosen.count && r.start.plies.every((p, i) => p.angle_degrees === r.chosen.angles_degrees[i]);

/** Where a region's lowest strength ratio lies in the verifying solve: the wall by its id and the file's name, the ply from side A with
 * its angle, and how it fails; and, beside a point where the model's stress has no finite value, that it is not known from this model
 * there, as the part's own solve says it (lib/part-page.ts `SINGULAR_PLACES`, ADR-0173 amendment 1). */
export function whereWords(r: PartDesignRegion, map: PartMap | null): string {
  if (!r.wall) return "no ply of it is stressed";
  const ply = r.ply === null ? "" : `, ply ${r.ply}${r.angle_degrees === null ? "" : ` at ${angle(r.angle_degrees)}°`}`;
  const unknown = r.not_known ? `, ${SINGULAR_PLACES[r.not_known.is].place}: not known from this model, the stress there has no finite value` : "";
  return `${wallName(map?.walls.find((w) => w.id === r.wall), r.wall)}${ply}${r.mode ? `, ${r.mode}` : ""}${unknown}`;
}

/** Why a region that was designed falls short of the target, read from the design's own fields: no stack within the plies allowed
 * reaches it on the last sizing's loads; the layups had not settled when the design stopped; or the verifying solve gives less than the
 * sizing did. */
function shortWhy(design: PartDesign, r: PartDesignRegion): { why: string; strongest: boolean } {
  const t = shown(design.target_strength_ratio, 4);
  const last = design.rounds.at(-1)?.regions.find((e) => e.id === r.id);
  if (last && last.chosen_meets_target === false) {
    return { why: `No stack of at most ${design.most_plies} plies reaches ${t} there: this is the strongest the design found. Allow more plies, other angles or a stronger material.`, strongest: true };
  }
  if (!design.settled) {
    return { why: "The layups had not settled when the design stopped, so it was sized on loads it no longer carries. Approve the plan again to design it again.", strongest: false };
  }
  return { why: `Its sizing reached ${t} on the loads it was sized on; the verifying solve gives ${ratioShown(r.lowest_strength_ratio, design.target_strength_ratio)}.`, strongest: false };
}

/** What a design is: first ply to fail, not the ultimate strength; static and linear; a region made thinner is not checked for buckling. */
export function designBasis(design: Pick<PartDesign, "criterion">): string {
  return `Checked by the ${criterionWords(design.criterion)} criterion at the first ply to fail, not the part's ultimate strength. `
    + "Static and linear only, and a region made thinner is not checked for buckling.";
}

/** The design's answer as the chat gives it: the heading (designed, or fell short with where) and its claim in parts for the card's
 * verdict, why each region falls short, the walls' mass before and after, one line per designed region (its walls in words, its start
 * → its choice, its lowest strength ratio in the verifying solve and where), the basis, and what Apply says when the layup does not
 * reach the target. */
export type DesignAnswer = {
  state: PartDesign["state"];
  heading: string;
  claim: { subject: string; verb: string; value: string; after: string };
  why: string[];
  mass: string | null;
  regions: { id: string; line: string }[];
  basis: string;
  applyNote: string | null;
};

/** The walls' mass after the design and before it, as the setup's check gives each: "5,554 g, from 4,474 g". */
export function massWords(design: Pick<PartDesign, "mass_g">): string | null {
  const { before, after } = design.mass_g;
  return after === null ? null : before === null ? `${shown(after, 4)} g` : `${shown(after, 4)} g, from ${shown(before, 4)} g`;
}

/** The regions that fall short of the target: designed, and below it in the verifying solve or named in the design's `short`. */
const shortOf = (design: PartDesign) =>
  design.regions.filter((r) => r.designed && (r.meets_target === false || design.short.some((s) => s.where === r.id)));

export function designAnswer(design: PartDesign, map: PartMap | null): DesignAnswer {
  const t = shown(design.target_strength_ratio, 4);
  const ratio = (r: PartDesignRegion) => ratioShown(r.lowest_strength_ratio, design.target_strength_ratio);
  const designed = design.regions.filter((r) => r.designed);
  const short = shortOf(design);
  const reach = (walls: readonly string[]) => (many(walls) ? "reach" : "reaches");
  let claim: DesignAnswer["claim"];
  if (design.state === "designed" || !short.length) {
    claim = designed.length === 1 ? { subject: regionWalls(designed[0].walls, map), verb: reach(designed[0].walls), value: t, after: "" }
      : designed.length === design.regions.length ? { subject: "every region", verb: "reaches", value: t, after: "" }
      : { subject: `the ${designed.length} regions designed`, verb: "reach", value: t, after: "" };
  } else if (short.length === 1) {
    claim = { subject: regionWalls(short[0].walls, map), verb: reach(short[0].walls), value: ratio(short[0]), after: `, below ${t}` };
  } else {
    claim = { subject: `${short.length} regions`, verb: "stay below", value: t, after: "" };
  }
  const lead = design.state === "designed" || !short.length ? "Designed" : "Fell short";
  const whys = short.map((r) => ({ r, ...shortWhy(design, r) }));
  const why = whys.map(({ r, why: w }) => (short.length > 1 ? `${capital(regionWalls(r.walls, map))}: ${w}` : w));
  const weigh = massWords(design);
  const mass = weigh ? `The walls weigh ${weigh}.` : null;
  const regions = designed.map((r) => ({
    id: r.id,
    line: `${capital(regionWalls(r.walls, map))}: ${startWords(r)}${unchanged(r) ? ", unchanged" : ` → ${chosenWords(r)}`}; lowest strength ratio ${ratio(r)}, on ${whereWords(r, map)}.`,
  }));
  const strongest = whys.length > 0 && whys.every((w) => w.strongest);
  const applyNote = short.length ? `This layup does not reach ${t}${strongest ? `: it is the strongest the design found within ${design.most_plies} plies` : ""}.` : null;
  return { state: design.state, heading: `${lead}: ${claim.subject} ${claim.verb} ${claim.value}${claim.after}`, claim, why, mass, regions,
    basis: designBasis(design), applyNote };
}

/** The design's end in one line, as its step says it and reports it: the heading and the walls' mass. */
export function designedLine(design: PartDesign, map: PartMap | null = null): string {
  const said = designAnswer(design, map);
  return said.mass ? `${said.heading}. ${said.mass}` : `${said.heading}.`;
}

/** The verdict on the project card once a design is done: designed, every region at the target, or fell short, with where and by how
 * much, its one number set apart as a solve's verdict sets its own. */
export function designVerdict(design: PartDesign, map: PartMap | null): CardVerdict {
  const { claim, state } = designAnswer(design, map);
  const designed = state === "designed" || !shortOf(design).length;
  return { lead: designed ? "Designed." : "Fell short.", text: `${capital(claim.subject)} ${claim.verb} `, value: claim.value, after: `${claim.after}.`,
    tone: designed ? "holds" : "past" };
}

/** The results panel's table of the regions: each region's walls, the layup it started with, the one chosen, the walls' mass before and
 * after, its lowest strength ratio in the verifying solve and where; and, for the card, its plies before and after in a few words. */
export type DesignRow = { id: string; walls: string; start: string; chosen: string; plies: string; mass: string; ratio: string; meets: boolean | null;
  where: string };

export function designRows(design: PartDesign, map: PartMap | null): DesignRow[] {
  return design.regions.map((r) => ({
    id: r.id,
    walls: wallList(r.walls),
    start: startWords(r),
    chosen: r.designed ? (unchanged(r) ? `${chosenWords(r)}, unchanged` : chosenWords(r)) : "Not designed: kept",
    plies: unchanged(r) ? `${r.chosen.count} plies, unchanged` : `${r.start.count} → ${r.chosen.count} plies`,
    mass: r.start.mass_g !== null && r.chosen.mass_g !== null ? `${shown(r.start.mass_g, 4)} → ${shown(r.chosen.mass_g, 4)} g` : "–",
    ratio: ratioShown(r.lowest_strength_ratio, design.target_strength_ratio),
    meets: r.meets_target,
    where: whereWords(r, map),
  }));
}

/** The results panel's table of the rounds: per round and region, the plies solved, the solve's lowest strength ratio, laminate theory's
 * on that solve's resultants, the stack chosen and whether it changed. */
export type RoundRow = { round: number; id: string; walls: string; solved: string; solve: string; resultants: string; chosen: string; changed: boolean };

export function roundRows(design: PartDesign): RoundRow[] {
  const walls = new Map(design.regions.map((r) => [r.id, r.walls]));
  return design.rounds.flatMap((round) => round.regions.map((e) => ({
    round: round.round,
    id: e.id,
    walls: wallList(walls.get(e.id) ?? []),
    solved: String(e.solved_plies),
    solve: ratioShown(e.lowest_strength_ratio, design.target_strength_ratio),
    resultants: ratioShown(e.on_resultants, design.target_strength_ratio),
    chosen: `${e.chosen_stack ? layupOf(e.chosen_stack) : "–"}, ${e.chosen_plies} plies`,
    changed: e.changed,
  })).map((row) => ({ ...row, walls: row.walls === "–" ? row.id : row.walls })));
}

/** A stack in the design's words written as the page writes a layup: a minus sign for a negative angle. */
const layupOf = (stack: string): string => stack.replace(/(^|[[/])-/g, "$1−");

/** How the loop ended, in its own words when they are fit to show: "no region's layup changed in sizing 2, so solve 2 verifies them". */
export function stoppedWords(design: Pick<PartDesign, "stopped">): string | null {
  const said = customerText(design.stopped);
  return said ? `${capital(said)}.` : null;
}

/** The check the model tree reads once a designed layup is applied: the designed setup is ready by its check (the design's answer says
 * so), each region's thickness and mass as the design gives them, and the criterion as it was checked before. No number is computed. */
export function designedCheck(design: PartDesign, before: PartCheck | null): PartCheck {
  return {
    state: design.setup_check ?? "ready", problems: [], notes: [], criterion: design.criterion ?? before?.criterion ?? null, criterion_stated: before?.criterion_stated ?? false,
    regions: design.regions.map((r) => ({ id: r.id, walls: r.walls, plies: r.chosen.count, thickness_mm: r.chosen.thickness_mm, mass_g: r.chosen.mass_g })),
    mass_g: design.mass_g.after,
  };
}

// ------------------------------------------------------------------------------------------------------------------ an answer step

/** A result word: a question that comes to one before it names a layup asks for the result ("what stress is in the plies"). */
const RESULT_WORD = "(?:ratios?|fail\\w*|stress\\w*|strains?|strength|holds?|buckl\\w*|deflect\\w*|displac\\w*|loads?|margins?|moves?|reactions?)";
const ASKS_LAYUP = new RegExp(`\\b(?:which|what|show|give|name|list|tell|describe|how)\\b(?:(?!\\b${RESULT_WORD}\\b).)*?`
  + "\\b(?:lay-?\\s?ups?|stacks?|stacking|laminates?|ply\\s+(?:angles?|orientations?)|orientations?|(?:many|number\\s+of|count\\s+of)\\s+(?:\\w+\\s+)?(?:plies|layers)|thick(?:ness\\w*)?)\\b", "i");
const ASKS_MASS = /\b(?:weigh\w*|weights?|mass(?:es)?|heavier|lighter)\b/i;
const ASKS_TARGET = /\btargets?\b|\bdid\s+(?:it|the\s+design)\s+(?:work|succeed|make\s+it)\b/i;

/** An answer step of a design's plan (ADR-0173 amendment 2): a question about the design (the layup it chose, how many plies, the
 * walls' mass, whether it reached its target) is answered from the design; any other is asked of its verifying solve, as a solve's
 * answer steps are. A design that fell short says so beside its layup. */
export function designPlanAnswer(question: string, design: PartDesign, map: PartMap,
  steps?: readonly { change: Record<string, unknown> | null }[]): PlanAnswer {
  const said = designAnswer(design, map);
  const lines = said.regions.map((r) => r.line);
  const chosen = design.regions.filter((r) => r.designed);
  const kept = design.regions.filter((r) => !r.designed);
  const keptLine = kept.length ? [`Not designed, kept as laid up: ${kept.map((r) => regionWalls(r.walls, map)).join("; ")}.`] : [];
  if (ASKS_LAYUP.test(question) && chosen.length) {
    const one = chosen.length === 1 ? chosen[0] : null;
    return { state: "done", heading: one ? `${layupWords(one.chosen.angles_degrees.map((a) => ({ angle_degrees: a })))}, ${one.chosen.count} plies${unchanged(one) ? ", as it was" : ""}`
      : chosen.map((r) => `${capital(regionWalls(r.walls, map))}: ${chosenWords(r)}`).join("; "),
      more: [`${said.heading}.`, ...said.why, ...lines, ...keptLine, ...(said.mass ? [said.mass] : [])], note: said.basis };
  }
  if (ASKS_MASS.test(question) && said.mass) return { state: "done", heading: said.mass, more: [`${said.heading}.`, ...lines, ...keptLine], note: null };
  if (ASKS_TARGET.test(question)) {
    return { state: "done", heading: `${said.heading}.`, more: [...said.why, ...lines, ...keptLine], note: said.basis };
  }
  return partPlanAnswer(question, design.part_result, map, steps);
}
