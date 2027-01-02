import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readPartDamageJob, readPartRead, readPlanOutput, type PartDrawing, type PartMap, type PartSetup } from "../lib/studio-api";
import type { AgentRequest } from "../lib/agent-requests";
import { approvedOnward } from "../lib/agent-requests";
import { kindReports, kindViews, readyToAnswer } from "../lib/plan-kinds";
import { partTree } from "../lib/one-tree";
import { setupMarks } from "../lib/part-links";
import { bucklingLoadWords } from "../lib/part-page";
import { displays, markWords, probeLines, readField, scaleOf } from "../lib/part-field";
import { notReadAgain, readKeptDamage, topAtSupport,
  apartWords, changedSince,
  circlePoints, damageAnswer, damagedLine, damageRows, damageSaid, damageSaidIn, damageStands, damageTree, damageVerdict, damageWaiting, damageWords, drawnAsk, drawnResult, loadName, loadShown, loadsShown, readsHigh,
  readDamageAsk, readDamagedPart, said, saysInches, stateOf, suggestedRows, type DamagedPart, type DamageSaid, type PartDamageAsk, type PartDamageJob,
} from "../lib/part-damage";
import { bannedIn } from "../lib/studio-copy";
import { shown } from "../lib/wing";

// A damaged part and its step patch on the part's page (ADR-0237), on the API's own answers: the fea library's skin panel damaged four plies
// deep and patched, with its values by element (tests/fixtures/part-page/part-damage.json), and a plate asked for in inches with a hole of
// damage right through it (part-damage-inches.json), both written by scripts/make-part-page-fixtures.py --damage from a running API; and the
// planner's plan of the first and its approval (tests/fixtures/planner/part-*-damage.json, api/tests/test_part_plans_api.py).
const fixture = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}.json`, "utf8"));
const PANEL = fixture("part-page/part-damage"), INCHES = fixture("part-page/part-damage-inches");
const READ = readPartRead(PANEL.read) as { map: PartMap; drawing: PartDrawing };
const MAP = READ.map, PLATE = INCHES.map as PartMap;
const PROPOSED = readPlanOutput(fixture("planner/part-plan-damage")), APPROVED = readPlanOutput(fixture("planner/part-approve-damage").plan);
const POLLS: PartDamageJob[] = PANEL.polls.map(readPartDamageJob);
const DONE = POLLS.at(-1)!;
const partOf = (job: PartDamageJob): DamagedPart => { assert.ok(job.result, "the answer is read"); return job.result; };
const SHALLOW = partOf(DONE), HOLE = partOf(readPartDamageJob(INCHES.done));
const SAID: DamageSaid = damageSaidIn([PROPOSED]), IN_POUNDS: DamageSaid = { reference: { value: 1, unit: "lbf", per_length: false }, inches: true };
const row = (result: DamagedPart, words: DamageSaid, id: string): string[] => damageRows(result, words).find((r) => r.id === id)!.cells.map((c) => said(c.shown));

test("a damaged part's job is read as a solve's is, its stages said in words, and an answer that cannot be read is no answer", () => {
  assert.deepEqual(POLLS.map((j) => [j.state, damageWords(j)]), [
    ["running", "Checking the setup and the damage"], ["running", "Meshing the part"], ["running", "Solving the part as it was"], ["running", "Solving it with the damage"],
    ["running", "Choosing the patch"], ["running", "Solving it with the patch"], ["done", "Solved"]]);
  assert.ok(POLLS.slice(0, -1).every((j) => j.result === null));
  assert.deepEqual(SHALLOW.states.map((s) => s.is), ["undamaged", "damaged", "repaired"]);
  assert.deepEqual([SHALLOW.damage.wall, SHALLOW.damage.diameter, SHALLOW.damage.through, SHALLOW.damage.from, SHALLOW.damage.pliesLost, SHALLOW.damage.plies], ["W1", 24, false, "side_a", 4, 16]);
  const raw = PANEL.polls.at(-1).result, states = raw.states as { is: string }[];
  assert.equal(readDamagedPart({ ...raw, state: "refused" }), null);
  assert.equal(readDamagedPart({ ...raw, states: states.filter((s) => s.is !== "damaged") }), null, "the damaged part's own load is what was asked");
  const { patch: _patch, ...rest } = raw;
  const alone = readDamagedPart({ ...rest, states: states.filter((s) => s.is !== "repaired"), no_patch: "No step fits between the damage and the hole H1." })!;
  assert.equal(alone.patch, null);
  assert.equal(damageAnswer(alone, MAP, SAID).patch, "No patch was solved. No step fits between the damage and the hole H1.", "a part with no patch that fits is still answered, with why");
});

test("a run that was refused says why once, in the chat, with its full stop; the model's key says only that", () => {
  const failed = { ...DONE, state: "failed" as const, result: null, problem: "The patch does not fit there", message: null };
  assert.equal(damageWords(failed), "The patch does not fit there.");
  assert.equal(damageStands(failed), "Not solved: the chat says why");
  assert.equal(damageStands(DONE), "Solved");
});

test("the ask is read from the plan as the server wrote it, and one that is not whole is none", () => {
  const asked = damageWaiting([PROPOSED])!;
  assert.deepEqual(asked, { asked: PANEL.asked, inches: false });
  assert.equal(damageWaiting([]), null);
  assert.deepEqual(readDamageAsk(PANEL.asked), PANEL.asked);
  for (const broken of [null, {}, { damage: { ...PANEL.asked.damage, at_mm: [1, 2] } }, { damage: { ...PANEL.asked.damage, depth: "deep" } }, { damage: { ...PANEL.asked.damage, diameter_mm: "24" } }])
    assert.equal(readDamageAsk(broken), null, JSON.stringify(broken));
  assert.equal(damageSaid(asked.asked.damage, MAP, false), "Damage 24 mm across, 4 plies deep from side A of W1 (Skin panel)");
  assert.equal(damageSaid(INCHES.asked.damage, PLATE, true), "Damage 2 in (50.8 mm) across, right through W1");
});

test("the loads are said in the engineer's own units: the sentence's inches and pounds first, a load nobody sized as the load itself", () => {
  assert.deepEqual(SAID, { reference: { value: 1, unit: "N", per_length: false }, inches: false });
  assert.equal(said(loadShown(stateOf(SHALLOW, "damaged")!.carries, SAID)), `${shown(stateOf(SHALLOW, "damaged")!.carries.factor! / 1e3)} kN`);
  const carries = stateOf(HOLE, "damaged")!.carries, pounds = carries.factor!;
  assert.equal(said(loadShown(carries, IN_POUNDS)), `${shown(pounds)} lbf (${shown((pounds * 4.4482216152605) / 1e3)} kN)`, "one pound on the setup, so its factor is the load in pounds");
  assert.equal(said(loadShown(carries, { reference: null, inches: true })), said(loadShown(carries, IN_POUNDS)), "the setup's own load at that factor is the same load");
  const perLength = { value: 1, unit: "N/mm", per_length: true };
  assert.equal(said(loadShown({ ...carries, factor: 200 }, { reference: perLength, inches: false })), bucklingLoadWords(200, perLength));
  assert.equal(loadShown({ ...carries, loads: [...carries.loads, ...carries.loads] }, { reference: null, inches: false }).value, `${shown(pounds)} × the loads`, "several loads are one factor on them all");
  assert.deepEqual([...loadsShown(carries, IN_POUNDS)], [["L1", said(loadShown(carries, IN_POUNDS))]]);
  assert.deepEqual([loadName(SHALLOW, SAID), loadName(HOLE, { reference: null, inches: true })], ["Load", "Load"]);
  for (const inches of ["a 3.5 in hole", "24\" wide", "10,000 lb/in", "a 2 inch gouge", "2 psi", "12 kips"]) assert.equal(saysInches(inches), true, inches);
  for (const not of ["a 24 mm hole in the middle", "put 2 in the wall", "4 plies in from side A", "clamped at x = 0 in the plan"]) assert.equal(saysInches(not), false, not);
  const follow = readPlanOutput({ ...fixture("planner/part-plan-damage"), ask: "Use 3 steps of 0.25 in", steps: fixture("planner/part-plan-damage").steps.slice(3) });
  assert.deepEqual(damageSaidIn([PROPOSED, follow]), { reference: SAID.reference, inches: true }, "a follow-up keeps the load of the plan before and takes the units it writes");
  const again = { ask: "Work the damaged panel and its patch again", steps: [{ change: null }] };
  assert.deepEqual(damageSaidIn([again], IN_POUNDS), IN_POUNDS, "after a reload a sentence with no unit is said as the last run was");
  assert.equal(damageSaidIn([{ ...again, ask: "Make the patch 300 mm across" }], IN_POUNDS).inches, false);
});

test("the three states stand side by side, each number the answer's own", () => {
  const states = PANEL.polls.at(-1).result.states;
  assert.deepEqual(damageRows(HOLE, IN_POUNDS).map((r) => r.name), ["First ply cracks at", "Adhesive's elastic limit", "Load it carries", "Of the undamaged part", "Running load at the damage", "Strain at the damage"]);
  const kN = (n: number) => `${shown(n / 1e3)} kN`;
  assert.deepEqual(row(SHALLOW, SAID, "starts"), states.map((s: { starts: { factor: number } }, i: number) => `${i === 1 ? "about " : ""}${kN(s.starts.factor)}`)); // four plies deep: an estimate with no patch (amendment 11)
  assert.deepEqual(row(SHALLOW, SAID, "adhesive"), ["–", "–", kN(states[2].adhesive.factor)]);
  assert.deepEqual(row(SHALLOW, SAID, "carries"), [kN(states[0].carries.factor), kN(states[1].carries.factor), `up to ${kN(states[2].carries.factor)}`]);
  const inches = INCHES.done.result.states;
  assert.deepEqual(row(HOLE, IN_POUNDS, "share"), inches.map((s: { of_undamaged: number }) => `${shown(s.of_undamaged * 100, 3)} %`));
  assert.deepEqual(row(HOLE, IN_POUNDS, "strain"), inches.map((s: { carries: { strain: number } }) => `${shown(s.carries.strain * 1e6)} µε`));
});

test("the answer leads with the load the damaged part carries, gives the patch's as an estimate, and never calls the adhesive's limit the repair's strength", () => {
  const hole = damageAnswer(HOLE, PLATE, IN_POUNDS);
  const [undamaged, damaged, repaired] = HOLE.states, load = (s: { factor: number | null }) => said(loadShown(s as never, IN_POUNDS));
  assert.equal(hole.heading, `With the damage the part carries ${load(damaged.carries)}, ${shown(damaged.ofUndamaged! * 100, 3)} % of what it carries undamaged`);
  assert.equal(hole.patch, `With the patch it carries up to ${load(repaired.carries)}, ${shown(repaired.ofUndamaged! * 100, 3)} % of the undamaged part's, if the bond holds. `
    + `The adhesive starts to yield at ${load(repaired.adhesive!)}.`);
  assert.ok(repaired.adhesive!.factor! < damaged.carries.factor! && hole.caution!.startsWith("The adhesive starts to yield below the load the damaged part carries with no patch"));
  assert.ok(undamaged.carries.factor! > repaired.carries.factor! && repaired.carries.factor! > damaged.carries.factor!);
  assert.equal(hole.notTheStrength, "The adhesive's elastic limit is not the repair's strength: the adhesive yields before it fails. No factor of safety is applied.");
  assert.deepEqual(hole.first.map((f) => f.state), ["undamaged", "damaged", "repaired"]);
  assert.match(hole.first[1].line, /^Ply 13 of 16 \(90°\) cracks, wall W1, 0\.125 mm from the damage's edge, at .* lbf .*\. Then the fibres of ply \d+ of 16 \(0°\) break, wall W1, 0\.75 mm from the damage's edge\.$/);
  assert.equal(hole.sizes, "16 steps of 1 ply, each 0.2362 in (6 mm) long, 9.087 in (230.8 mm) across, cut from side A, bonded with FM 300, 0.00787 in (0.2 mm) thick.");
  assert.equal(hole.material, "The strengths are the ones held for IM7 / 8552, not measured on your part: with your own values the loads change.");
  assert.equal(damageAnswer({ ...HOLE, materials: [{ id: "M1", name: null, values: null, nu12: null, assumed: [], source: null, strengthBasis: {} }] }, PLATE, IN_POUNDS).material, "The strengths are the ones you stated for the plies: the loads are as good as they are.");
  assert.deepEqual(damageVerdict(HOLE, IN_POUNDS), { lead: `With the damage: ${loadShown(damaged.carries, IN_POUNDS).value}, ${shown(damaged.ofUndamaged! * 100, 3)} % of the undamaged part.`,
    text: "With the patch, up to ", value: loadShown(repaired.carries, IN_POUNDS).value, after: " if the bond holds.", tone: "none" });
});

test("a first ply that cracks earlier with the patch is said beside the load, with where and why, and as an estimate where a step ends (ADR-0237 amendment 7)", () => {
  const [undamaged, damaged, repaired] = HOLE.states, load = (l: DamagedPart["states"][number]["starts"]) => said(loadShown(l, IN_POUNDS));
  const crack = (starts: Partial<typeof repaired.starts>) => {
    const result = { ...HOLE, states: [undamaged, damaged, { ...repaired, starts: { ...repaired.starts, ...starts } }] };
    return { said: damageAnswer(result, PLATE, IN_POUNDS).crack, cell: damageRows(result, IN_POUNDS)[0].cells[2].shown.value };
  };
  const at = { ply: 18, plies: 21, angle: 90, in: "wall W1 under step 9" }, factor = 0.8 * damaged.starts.factor!;
  const early = crack({ ...at, factor, besideStep: true });
  assert.equal(early.said, `The first ply cracks earlier with the patch: at about ${load({ ...repaired.starts, factor })}, against ${load(damaged.starts)} without it. It is ply 18 of 21 (90°), wall W1 under step 9. `
    + "Where a step ends, the plies that stop there pass their load to the few left beside them. That load is an estimate: the crack may come at about half of it, or lower still where a step is several plies thick.");
  assert.ok(early.cell.startsWith("about "));
  const late = crack({ ...at, factor: 2 * damaged.starts.factor!, besideStep: true });
  assert.ok(late.said!.startsWith("With the patch the first ply cracks at about ") && late.said!.endsWith("where a step is several plies thick.") && !late.said!.includes("earlier"));
  assert.equal(crack({ ...at, factor: 2 * damaged.starts.factor!, besideStep: undefined }).said, null, "a crack that comes no earlier, away from a step, needs no word");
  assert.equal(damageAnswer({ ...HOLE, states: [undamaged, damaged] }, PLATE, IN_POUNDS).crack, null);
});

test("with damage part of the way through and no patch the first ply's crack is said to be an estimate, wherever it is shown (ADR-0237 amendment 11)", () => {
  type Raw = { damage: { through: boolean }; states: { is: string; starts: { factor: number }; carries: object }[]; patch?: unknown };
  const raw = (change: (r: Raw) => void = () => {}): DamagedPart => {
    const r = JSON.parse(JSON.stringify(PANEL.polls.at(-1).result)) as Raw;
    r.states = r.states.slice(0, 2); delete r.patch; change(r);
    return readDamagedPart(r)!;
  };
  const part = raw(), [undamaged, damaged] = part.states, load = said(loadShown(damaged.starts, IN_POUNDS));
  const answer = damageAnswer(part, PLATE, IN_POUNDS);
  assert.equal(answer.crack, `With the damage the first ply cracks at about ${load}. That load is an estimate: the crack may come at about two thirds of it, or lower still.`);
  assert.deepEqual(damageRows(part, IN_POUNDS)[0].cells.map((c) => c.shown.value.startsWith("about ")), [false, true]);
  assert.ok(answer.first[1].line.includes(", at about ") && !answer.first[0].line.includes("about"));
  assert.ok(!answer.heading.includes("about"), "the load its fibres break at is not that estimate");
  assert.equal(undamaged.starts.partWay, undefined);
  // no fibres hold the load once a ply has cracked: the load carried is that crack's, so an estimate too
  const held = raw((r) => { r.states[1].carries = { ...r.states[1].starts }; });
  const said2 = damageAnswer(held, PLATE, IN_POUNDS);
  assert.ok(/carries about /.test(said2.heading) && said2.crack!.endsWith("So is the load it carries, which is that crack's."));
  assert.ok(damageVerdict(held, IN_POUNDS).lead.startsWith("With the damage: about ") && damageRows(held, IN_POUNDS).find((r) => r.id === "carries")!.cells[1].shown.value.startsWith("about "));
  // beside a patch the load without it is said to be an estimate too; damage through the wall needs no word
  const patched = raw((r) => { r.states.push({ ...JSON.parse(JSON.stringify(r.states[1])), is: "repaired" }); r.states[2].starts.factor = 0.8 * r.states[1].starts.factor; });
  assert.match(damageAnswer(patched, PLATE, IN_POUNDS).crack!, /^The first ply cracks earlier with the patch: at .*, against about .* without it\. .* The load without the patch is an estimate: the crack may come at about two thirds of it, or lower still\.$/);
  const later = raw((r) => { r.states.push({ ...JSON.parse(JSON.stringify(r.states[1])), is: "repaired" }); r.states[2].starts.factor = 2 * r.states[1].starts.factor; });
  assert.equal(damageAnswer(later, PLATE, IN_POUNDS).crack, `With no patch the first ply cracks at about ${load}. That load is an estimate: the crack may come at about two thirds of it, or lower still.`);
  assert.equal(damageAnswer(raw((r) => { r.damage.through = true; }), PLATE, IN_POUNDS).crack, null);
});

test("loads read where a step of the patch or shallow damage ends are said to read high, and no other", () => {
  assert.match(readsHigh(HOLE)!, /^The loads with the patch can read far too high: the first ply's crack, the load carried and the adhesive's limit, by twice or more on some parts\./);
  assert.match(readsHigh(HOLE)!, /ask for the damage to be worked again\.$/, "the recorded answer is one worked before the correction");
  assert.equal(readsHigh({ ...HOLE, fineSteps: true }), null);
  const moving = { ...HOLE, fineSteps: true, states: HOLE.states.map((s) => (s.is === "repaired" ? { ...s, moves: 0.0932 } : s)) };
  assert.equal(readsHigh(moving), "A load where a step of the patch or the damage ends has not settled: it still moves by 9.3 % on a finer mesh, so it may read too high.");
  const unpatched = { ...HOLE, states: HOLE.states.slice(0, 2), patch: null };
  assert.equal(readsHigh({ ...unpatched, damage: { ...HOLE.damage, through: true } }), null, "a hole with no patch reads right");
  assert.match(readsHigh({ ...unpatched, damage: { ...HOLE.damage, through: false } })!, /^The loads with the damage can read too high/);
});

test("damage that takes no load is said so, the first fibres still those beside the part's own hole", () => {
  const shallow = damageAnswer(SHALLOW, MAP, SAID);
  assert.equal(shallow.heading, `The damage takes no load from the part: it carries ${said(loadShown(SHALLOW.states[1].carries, SAID))}`);
  assert.equal(shallow.caution, null);
  assert.ok(shallow.first.every((f) => f.line.includes("beside hole H2")));
  assert.equal(damageVerdict(SHALLOW, SAID).lead, `With the damage: ${loadShown(SHALLOW.states[1].carries, SAID).value}, as undamaged.`);
});

test("nothing the page says of a damaged part names a tool, a file or a word the site does not use", () => {
  for (const [result, map, words] of [[SHALLOW, MAP, SAID], [HOLE, PLATE, IN_POUNDS]] as const) {
    const answer = damageAnswer(result, map, words), verdict = damageVerdict(result, words);
    const all = [answer.heading, answer.patch, answer.caution, answer.notTheStrength, ...answer.first.map((f) => f.line), answer.sizes, answer.material, damagedLine(result, map, words), verdict.lead,
      verdict.text, ...result.basis, ...result.notWorked, ...suggestedRows(result.patch!).flatMap((r) => [r.name, r.why]), ...damageRows(result, words).map((r) => r.name)].join("\n");
    assert.deepEqual(bannedIn(all), []);
    assert.ok(!/undefined|NaN|null/.test(all), all);
  }
  assert.deepEqual(suggestedRows(HOLE.patch!).map((r) => r.id), ["adhesive", "bondline", "cut_from", "steps", "step_length"], "nothing was stated of the patch, so each size says why");
});

test("the plan's damage step follows its run: running with its stage, done with the loads, and failed in the run's own words", () => {
  const plan = { ...APPROVED, steps: [...APPROVED.steps, { ...APPROVED.steps[4], n: 6, tool: "answer", role: "Report" as const, question: "Is it safe?", state: "planned" as const, note: null }] };
  const at = (damage: PartDamageJob | null, damageProblem: string | null = null) =>
    kindViews(plan, { approved: true, check: null, answers: {}, solve: null, damage, damageProblem, damageSaid: SAID, map: MAP });
  assert.deepEqual([at(null)[4].state, at(null)[4].note], ["planned", null]);
  const running = at(POLLS[3]);
  assert.deepEqual([running[4].state, running[4].note], ["running", "Solving it with the damage"]);
  assert.deepEqual(kindReports("part", running, {}), [{ n: 5, state: "running", note: null }]);
  assert.equal(readyToAnswer(running, 6), false);
  const done = at(DONE);
  assert.deepEqual([done[4].state, done[4].note], ["done", damagedLine(SHALLOW, MAP, SAID)]);
  assert.equal(readyToAnswer(done, 6), true);
  const edge = "The damage reaches the wall's edge. Damage at an edge is not worked yet.";
  assert.deepEqual(at({ ...POLLS[3], state: "failed", problem: edge }).slice(4).map((v) => [v.state, v.note]), [["failed", edge], ["skipped", null]]);
  assert.deepEqual(at(null, edge).slice(4).map((v) => [v.state, v.note]), [["failed", edge], ["skipped", null]]);
  assert.equal(at({ ...POLLS[3], state: "stopped", message: null })[4].note, "The run stopped before it finished. Approve the plan again to start it again.");
  assert.equal(at({ ...DONE, result: null })[4].state, "failed", "a run done whose answer cannot be read is not called worked");
});

test("a later stage that holds a damage waits for the engineer's own word, though the request was approved", () => {
  const stage = (plan: unknown) => ({ stages: [{ n: 2, state: "waiting", onlyReads: false, plan }], state: "waiting" }) as unknown as AgentRequest;
  const flows = { 2: { stage: "proposed", problem: null } };
  assert.deepEqual(approvedOnward(stage(PROPOSED), true, flows), [], "the damage is drawn and confirmed before it is solved");
  assert.deepEqual(approvedOnward(stage({ ...PROPOSED, steps: PROPOSED.steps.slice(0, 4) }), true, flows), [2]);
});

test("the model tree lists the damage proposed, then the damage held with its patch", () => {
  const model = { map: MAP, setup: PANEL.setup, check: null, fileName: "panel.step", drawn: false, sources: {}, proposals: [] };
  const rows = (damage: ReturnType<typeof damageTree>) => partTree({ ...model, damage }).groups.find((g) => g.id === "damage")?.rows.map((r) => [r.label, r.value, r.proposed, r.source]);
  assert.equal(rows(damageTree(null, null, MAP)), undefined, "no damage, no group");
  assert.deepEqual(rows(damageTree(null, damageWaiting([PROPOSED]), MAP)), [["Proposed", "Damage 24 mm across, 4 plies deep from side A of W1 (Skin panel)", true, "said"]]);
  const asked = PANEL.asked as PartDamageAsk;
  assert.deepEqual(rows(damageTree({ asked, result: null, inches: false }, null, MAP)), [["On W1 (Skin panel)", "24 mm across, 4 plies deep", false, "said"]]);
  assert.deepEqual(rows(damageTree({ asked, result: SHALLOW, inches: false }, null, MAP)), [["On W1 (Skin panel)", "24 mm across, 4 plies deep", false, "said"], ["Step patch", "4 steps, 60 mm across", false, "rule"]]);
});

test("the tree says the patch's width is the engineer's where they stated it, and only the steps our rule's", () => {
  const asked = PANEL.asked as PartDamageAsk, { across: _across, step_length: _length, ...why } = HOLE.patch!.suggested;
  const rows = (suggested: Record<string, string>) => damageTree({ asked, result: { ...HOLE, patch: { ...HOLE.patch!, suggested } }, inches: false }, null, MAP).slice(1).map((r) => [r.label, r.source]);
  assert.deepEqual(rows(HOLE.patch!.suggested), [["Step patch", "rule"]], "nothing stated of it");
  assert.deepEqual(rows(why), [["Step patch", "said"], ["Its steps", "rule"]]);
  const { steps: _steps, plies_per_step: _per, ...rest } = why;
  assert.deepEqual(rows(rest), [["Step patch", "said"]], "an adhesive nobody named makes neither size ours");
});

test("the colours of a state say where their top is only when it is higher than the state's first crack allows", () => {
  const at = (name: "undamaged" | "damaged") => HOLE.states.find((s) => s.is === name)!.starts.factor! / HOLE.states.find((s) => s.is === "damaged")!.carries.factor!;
  assert.equal(topAtSupport(HOLE, "undamaged", at("undamaged")), false);
  assert.equal(topAtSupport(HOLE, "undamaged", at("undamaged") / 1.5), true); // the demo's panel: 112 % at the clamped corner, 74 % at its first crack
  assert.equal(topAtSupport(HOLE, "damaged", at("damaged")), false);
  assert.equal(topAtSupport(HOLE, "undamaged", null), false);
});

test("the damage is drawn where it was stated before anything is solved, and each step's ring once the patch is", () => {
  const asked = PANEL.asked as PartDamageAsk;
  assert.deepEqual(drawnAsk(asked, MAP), { wall: "W1", at: [100, 40, 0], normal: [0, 0, 1], diameter: 24, through: false, circles: [], steps: [] });
  assert.deepEqual(drawnAsk({ ...asked, patch: { across_mm: 70 } }, MAP)!.circles, [70], "a width the engineer stated is drawn with it");
  assert.deepEqual(drawnAsk({ ...asked, damage: { ...asked.damage, depth: { plies: 4, from: "side_b" } } }, MAP)!.normal.map((v) => v + 0), [0, 0, -1], "on the side it is on");
  assert.equal(drawnAsk({ ...asked, damage: { ...asked.damage, wall: "W9" } }, MAP), null);
  const solved = drawnResult(SHALLOW, MAP)!;
  assert.deepEqual(solved.circles, [60, 48, 36], "the deepest step ends at the damage's own edge");
  assert.equal(solved.steps.length, 4);
  const ring = circlePoints([100, 40, 0], [0, 0, 1], 60);
  assert.ok(ring.every((p) => Math.abs(Math.hypot(p[0] - 100, p[1] - 40) - 30) < 1e-9 && p[2] === 0));
  assert.ok(Math.hypot(...ring[0].map((v, k) => v - ring.at(-1)![k])) < 1e-9, "closed");
});

test("each state's field reads as a solve's does: the damaged part's plies used up, and the adhesive under the patch alone", () => {
  const damaged = readField(PANEL.fields.damaged), repaired = readField(PANEL.fields.repaired);
  const carried = SHALLOW.states[1].carries.factor!;
  assert.deepEqual([damaged.shows, repaired.shows], [{ state: "damaged", factor: carried }, { state: "repaired", factor: carried }], "both at the load the damaged part carries, so they compare");
  assert.deepEqual(displays(damaged).map((d) => d.id), ["used", "displacement", "plain"]);
  assert.deepEqual(displays(repaired).map((d) => d.id), ["used", "adhesive", "displacement", "plain"]);
  const glue = repaired.glue!, scale = scaleOf(repaired, "adhesive")!;
  assert.equal(scale.high, glue.largestPercent);
  assert.ok(Math.abs(glue.largestPercent - (100 * carried) / SHALLOW.states[2].adhesive!.factor!) < 1e-4 * glue.largestPercent, "the most drawn is that load over the answer's elastic limit");
  assert.equal(markWords(repaired, "adhesive")!.words, `The adhesive is loaded most here: ${shown(glue.largestPercent, 4)} %`);
  assert.ok(probeLines(repaired, "adhesive", glue.element, repaired.elements[4 * glue.element], (id) => id).includes(`Adhesive under it: ${shown(glue.largestPercent, 4)} % of its shear strength`));
  const bare = Array.from(glue.percent).findIndex((p) => !Number.isFinite(p));
  assert.ok(bare >= 0 && probeLines(repaired, "adhesive", bare, repaired.elements[4 * bare], (id) => id).includes("No adhesive here"));
  assert.throws(() => readField({ ...PANEL.fields.repaired, adhesive_used: { ...PANEL.fields.repaired.adhesive_used, element: 1e9 } }));
});

test("the part's loads and supports are marked on the damaged part, each load at the size it is drawn at", () => {
  const sizes = loadsShown(SHALLOW.states[1].carries, SAID);
  const marks = setupMarks(PANEL.setup, READ.drawing, sizes, { mark: null }, { loads: true, supports: true });
  assert.deepEqual(marks.labels.map((l) => l.head), [`L1: ${sizes.get("L1")}`, "S1: clamped"]);
  assert.deepEqual([marks.arrows.length, marks.held.length], [1, 1]);
  assert.deepEqual(setupMarks(PANEL.setup, READ.drawing, sizes, { mark: null }, { loads: false, supports: false }).labels, []);
  assert.deepEqual(setupMarks(PANEL.setup, READ.drawing, new Map(), { mark: null }, { loads: true, supports: false }).labels, [], "a load with no size to say is not marked");
});

// ADR-0237 amendment 1: an answer worked before a change is not the part's, and damage left out of a run is said
const HELD = fixture("planner/part-approve-damage").setup as PartSetup;
const plied = (ply: object): PartSetup => ({ ...HELD, regions: HELD.regions.map((r) => ({ ...r, plies: r.plies.map((p) => ({ ...p, ...ply })) })) });

test("what changed since a damaged part was worked is named by what of the setup it is; the same setup in another order, or a point only read, is no change", () => {
  const turned = Object.fromEntries(Object.entries(HELD).reverse()) as PartSetup;
  assert.equal(changedSince(HELD, turned), null);
  assert.equal(changedSince(HELD, { ...HELD, probes: [{ id: "P1", wall: "W1", at_mm: [1, 2, 0] }] }), null);
  assert.equal(changedSince(HELD, plied({ material: "as4-8552" })), "material");
  assert.equal(changedSince(HELD, plied({ thickness_mm: 0.2 })), "layup");
  assert.equal(changedSince(HELD, { ...HELD, regions: HELD.regions.map((r) => ({ ...r, plies: [...r.plies, r.plies[0]] })) }), "layup", "a ply more of the same material is no other material");
  assert.equal(changedSince(HELD, { ...HELD, regions: HELD.regions.map((r) => ({ ...r, plies: [...r.plies, { ...r.plies[0], material: "as4-8552" }] })) }), "material and layup");
  assert.equal(changedSince(HELD, { ...HELD, supports: [], loads: [] }), "supports and loads");
  assert.equal(changedSince(HELD, { ...HELD, criterion: "tsai_wu" }), "failure criterion");
  assert.equal(changedSince(HELD, { ...HELD, temperature_C: 80 }), "setup", "a value nobody named here still counts");
  // a material of the engineer's own put right under the same name: the plies read the same and the answer is still old
  const own = (E1_MPa: number): PartSetup => ({ ...HELD, materials: [{ id: "own", name: "own", E1_MPa, E2_MPa: 9e3, G12_MPa: 5e3, nu12: 0.3 }] });
  assert.equal(changedSince(own(150e3), own(120e3)), "material");
});

test("damage left out of a run, or lost as the part was drawn again, is said with its size, in the engineer's unit", () => {
  const asked = damageWaiting([PROPOSED])!.asked;
  assert.equal(apartWords({ is: "left_out", asked, inches: true }, MAP),
    "The damage is left out of this answer: 0.9449 in (24 mm) across on W1 (Skin panel). What is shown is the part without it. Ask to work the damage for the load the damaged part carries.");
  assert.equal(apartWords({ is: "lost", asked, inches: false }, null),
    "The damage was not carried over to the part as it is drawn now: 24 mm across. Nothing shown here includes it. State it again to work it.");
  // the patch was sized for the part as it was: the tree lists the damage alone, with why
  const rows = damageTree({ asked, result: null, inches: false, note: "Not in the answer shown" }, null, MAP);
  assert.deepEqual(rows.map((r) => [r.id, r.detail]), [["damage", "Not in the answer shown"]]);
});

test("a kept damage is read back whole, and one whose run or reference does not read keeps the damage with no answer beside it (ADR-0237 amendment 2)", () => {
  const asked = { damage: { wall: "W1", at_mm: [1, 2, 0], diameter_mm: 24, depth: "through" as const }, patch: { across_mm: 300 }, repaired: true };
  const run = { job: "j1", setup: { regions: [] }, reference: { value: 1, unit: "lbf", per_length: false } };
  assert.deepEqual(readKeptDamage({ asked, inches: true, run }), { asked, inches: true, run });
  assert.deepEqual(readKeptDamage({ asked, inches: false, run: { ...run, reference: null } }), { asked, inches: false, run: { ...run, reference: null } });
  assert.deepEqual(readKeptDamage({ asked, inches: true, run: null }), { asked, inches: true, run: null });
  // a reference that does not read would write the loads for the wrong load: the answer is left out
  assert.equal(readKeptDamage({ asked, inches: true, run: { ...run, reference: { value: "1", unit: "lbf" } } })?.run, null);
  assert.equal(readKeptDamage({ asked, inches: true, run: { job: 3, setup: {} } })?.run, null);
  for (const none of [null, undefined, "a hole", {}, { asked: { damage: { wall: "W1" } }, inches: true, run }]) assert.equal(readKeptDamage(none), null);
  assert.equal(notReadAgain("j1").result, null);
});
