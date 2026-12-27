import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readPartRead, readPartRepairJob, readPlanOutput, type PartMap } from "../lib/studio-api";
import { kindReports, kindViews, readyToAnswer } from "../lib/plan-kinds";
import {
  directionLine, partRepairAnswer, partRepairVerdict, REPAIR_BASIS, REPAIR_STAGE_WORDS, repairCardRows, repairedLine, repairLine, repairPlanAnswer,
  repairRefusedWords, repairRows, repairWords, sideWords, siteRows, wallCalled, type PartRepair, type PartRepairJob,
} from "../lib/part-repair";
import { answerWords, EXAMPLE_REPAIR, NOT_THE_STRENGTH, readKeptRepair, repairVerdict, sameRepair, type RepairReport } from "../lib/repair";
import { bannedIn } from "../lib/studio-copy";

// A repair on any wall of a part, worked on the part's page (ADR-0172 amendment 3), on the API's own answers: the product wing of the
// fea library's public parts repaired through POST /v1/part-repairs at 0.5 kPa and at 8 kPa, the repair cut from its lower skin and
// worked by the engine's own repair_report (tests/fixtures/part-page/part-repair-wing-*.json, scripts/make-part-page-fixtures.py
// --repairs), and the planner's plan and approval of it (tests/fixtures/planner/part-*repair-wing.json, api/tests/test_part_plans_api.py).
const fixture = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}.json`, "utf8"));
const WING = fixture("part-page/product-wing");
const MAP: PartMap = (readPartRead(WING.read) as { map: PartMap }).map;
const POLLS: PartRepairJob[] = fixture("part-page/part-repair-wing-running").polls.map(readPartRepairJob);
const RUNNING = POLLS.slice(0, -1); // the polls while it ran: the last is the repair done
const DONE = readPartRepairJob(fixture("part-page/part-repair-wing-done"));
const PAST = readPartRepairJob(fixture("part-page/part-repair-wing-past"));
const repairOf = (job: PartRepairJob): PartRepair => { assert.ok(job.result, "the repair is read"); return job.result; };
/** The done repair as a compressive load would leave it: the same numbers, the load's sign and sense turned. */
const COMPRESSED: PartRepair = (() => {
  const r = repairOf(DONE);
  return { ...r, load: { ...r.load, running_N_per_mm: -r.load.running_N_per_mm, sense: "compression" } };
})();

/** Every word the page shows of a repair, but `NOT_THE_STRENGTH` itself (which names the failure it is not). */
function everyWord(result: PartRepair): string {
  const said = partRepairAnswer(result, MAP), verdict = partRepairVerdict(result);
  return [
    said.heading, said.loads, said.repair, said.direction, said.basis, repairedLine(result, MAP),
    verdict.lead, verdict.text, verdict.value ?? "", verdict.after,
    ...[repairCardRows, siteRows, repairRows].flatMap((rows) => rows(result, MAP).flatMap((r) => [r.name, r.value])),
  ].join("\n");
}

test("a repair's job is read as a solve's is, and its answer for the fields the page reads; one it cannot read is no result", () => {
  assert.deepEqual(RUNNING.map((j) => [j.state, j.stage]), [["running", null], ["running", "check"], ["running", "mesh"], ["running", "solve"], ["running", "site"]],
    "the check and the hand working take a second or so each, and the polls caught the others");
  assert.ok(RUNNING.every((j) => j.result === null));
  assert.deepEqual(POLLS.at(-1), DONE, "the last poll is the repair done");
  const done = repairOf(DONE);
  assert.deepEqual([done.state, done.elastic, done.wall], ["checked", true, { id: "W2", name: "Lower skin", region: "R1" }]);
  assert.deepEqual([done.load.running_N_per_mm, done.load.sense, done.load.direction_degrees, done.load.points, done.load.reach_mm],
    [26.2478, "tension", -0.710532, 465, 50]);
  assert.deepEqual([done.repair.kind, done.repair.cut_from, done.repair.steps, done.repair.step_length_mm, done.repair.width_mm], ["flush", "side_a", 4, 12.5, 100]);
  assert.deepEqual([done.hand.largest_shear_MPa, done.hand.elastic_limit_load_N_per_mm], [3.4396, 228.932]);
  assert.equal(done.repair_file.applied && (done.repair_file.applied as { load: number }).load, 26.2478, "the repair file states the wall's load");
  assert.equal(done.part_result.walls.length, 9);
  assert.deepEqual([repairOf(PAST).elastic, repairOf(PAST).load.running_N_per_mm], [false, 419.965]);
  const raw = fixture("part-page/part-repair-wing-done");
  assert.equal(readPartRepairJob({ ...raw, result: { ...raw.result, part_result: null } }).result, null, "no part solved, no repair");
  assert.equal(readPartRepairJob({ ...raw, result: { ...raw.result, repair_file: null } }).result, null, "no repair file, no repair");
  assert.equal(readPartRepairJob({ ...raw, result: { ...raw.result, elastic: "yes" } }).result, null);
  assert.equal(readPartRepairJob({ ...raw, state: "running" }).result, null, "a result is read only once the repair is done");
  assert.throws(() => readPartRepairJob({ state: "done" }));
});

test("a repair cut from a pushed wall opens as a push, one stored with its size alone too, and a pulled one is as it was", () => {
  const raw = fixture("part-page/part-repair-wing-done");
  const loadOf = (sense: string, running: number, stated: number) => repairOf(readPartRepairJob({ ...raw, result: { ...raw.result,
    load: { ...raw.result.load, sense, running_N_per_mm: running }, repair_file: { ...raw.result.repair_file, applied: { load: stated } } } })).repair_file.applied;
  assert.deepEqual(loadOf("compression", -26.2478, 26.2478), { load: -26.2478 }, "stored before the push was kept");
  assert.deepEqual(loadOf("compression", -26.2478, -26.2478), { load: -26.2478 });
  assert.deepEqual(loadOf("tension", 26.2478, 26.2478), { load: 26.2478 });
});

test("a plan's repair step keeps its request as the server wrote it, to be sent back with the repair as it is", () => {
  const plan = readPlanOutput(fixture("planner/part-plan-repair-wing"));
  assert.deepEqual(plan.steps.map((s) => [s.tool, s.role]), [["layup", "Setup"], ["hold", "Setup"], ["pressure", "Setup"], ["check", "Solver"], ["repair", "Solver"]]);
  const step = plan.steps[4];
  assert.deepEqual(step.repair, fixture("planner/part-plan-repair-wing").steps[4].repair);
  assert.deepEqual(step.regions, ["W2"]);
  assert.match(step.line, /^Repair the lower skin \(W2\): a 25 mm hole at x = 200 mm, y = 250 mm, z = -10 mm, a flush repair in 4 steps of 12\.5 mm\. /);
  assert.equal(readPlanOutput({ ...fixture("planner/part-plan-repair-wing"), steps: [{ ...fixture("planner/part-plan-repair-wing").steps[3], repair: { wall: "W2" } }] })
    .steps[0].repair, undefined, "only a repair step carries a repair");
});

test("the repair's stages are said in plain words as its job names them: the check, the mesh, the part solved, the load found, the hand", () => {
  assert.deepEqual(RUNNING.map(repairWords), ["Checking the setup", "Checking the setup", "Meshing the walls", "Solving the part", "Finding the load at the repair"],
    "the first poll names no stage yet: the first not done, the check");
  assert.equal(repairWords({ ...RUNNING[0], state: "queued" }), "Waiting for a solver");
  assert.equal(repairWords({ ...RUNNING[3], stage: "repair" }), "Working the repair by hand");
  assert.deepEqual(Object.keys(REPAIR_STAGE_WORDS), fixture("part-page/part-repair-wing-running").polls[1].stages);
  assert.equal(repairWords(DONE), "Worked by hand");
  assert.equal(repairWords({ ...RUNNING[2], stage: null, stages_done: ["check", "mesh"] }), "Solving the part", "the first stage not done");
  const failed: PartRepairJob = { ...RUNNING[3], state: "failed", problem: "The point is 140 mm from the lower skin: give a point on the wall." };
  assert.equal(repairWords(failed), "The point is 140 mm from the lower skin: give a point on the wall.");
  assert.equal(repairRefusedWords({ state: "failed", problem: "Traceback in /srv/anisotropy_fea/part_repair.py", message: null }),
    "The repair could not be worked on this part. Check the place and the sizes, then approve the plan again.", "a path is never echoed");
  assert.equal(repairRefusedWords({ state: "stopped", problem: null, message: null }),
    "The repair stopped before it finished. Approve the plan again to start it again.");
  assert.equal(repairRefusedWords({ state: "stopped", problem: null, message: "The repair stopped before it finished. Try again in a minute; if it keeps stopping, contact us." }),
    "The repair stopped before it finished. Try again in a minute; if it keeps stopping, contact us.");
});

test("a repair done is answered short and plain first: elastic or not at the wall's load, the two loads, the repair, the direction, the basis", () => {
  assert.deepEqual(partRepairAnswer(repairOf(DONE), MAP), {
    elastic: true,
    heading: "The adhesive stays elastic at the lower skin's load at the repair",
    loads: "The load there is 26.25 N/mm; the adhesive's elastic limit load is 228.9 N/mm, by hand.",
    repair: "A flush repair: 4 steps of 12.5 mm, 100 mm across, cut from side A (the outer side).",
    direction: "The load is tension, at −0.7105° from the lower skin's 0° direction (along y); the repair's plies are turned to it.",
    basis: REPAIR_BASIS, // the server's own names the engine's method in words the page does not show
    notTheStrength: NOT_THE_STRENGTH,
  });
  const past = partRepairAnswer(repairOf(PAST), MAP);
  assert.deepEqual([past.elastic, past.heading, past.loads], [false, "The adhesive is past its elastic limit at the lower skin's load at the repair",
    "The load there is 420 N/mm; the adhesive's elastic limit load is 228.9 N/mm, by hand."]);
  assert.equal(repairedLine(repairOf(DONE), MAP), "The adhesive stays elastic at the lower skin's load at the repair. The load there is 26.25 N/mm; "
    + "the adhesive's elastic limit load is 228.9 N/mm, by hand. No factor of safety is applied.");
  // a compressive load: its size, the same shear either way, and the buckling not checked
  const compressed = partRepairAnswer(COMPRESSED, MAP);
  assert.equal(compressed.loads, "The load there is 26.25 N/mm; the adhesive's elastic limit load is 228.9 N/mm, by hand.");
  assert.equal(compressed.direction, "The load is compression, at −0.7105° from the lower skin's 0° direction (along y): the elastic stepped lap gives "
    + "the same shear either way, and the wall's buckling at the repair is not checked.");
  // a basis that names a tool or a path is not shown; the page's own is
  assert.equal(partRepairAnswer({ ...repairOf(DONE), basis: "Worked by anisotropy_fea/part_repair.py" }, MAP).basis, REPAIR_BASIS);
  // an adhesive with no shear strength has no elastic limit load, and none is said
  const none = partRepairAnswer({ ...repairOf(DONE), elastic: null, hand: { ...repairOf(DONE).hand, elastic_limit_load_N_per_mm: null } }, MAP);
  assert.deepEqual([none.elastic, none.heading, none.loads], [null, "No elastic limit load: the adhesive states no shear strength", "The load there is 26.25 N/mm."]);
});

test("the repair in one line names its kind, steps, width and side by the part map's words", () => {
  const done = repairOf(DONE);
  const lower = MAP.walls.find((w) => w.id === "W2");
  assert.equal(sideWords(lower, "side_a"), "side A (the outer side)");
  assert.equal(sideWords(lower, "side_b"), "side B (the inner side)");
  assert.equal(sideWords(undefined, "side_b"), "side B");
  assert.equal(wallCalled("W2", MAP), "the lower skin");
  assert.equal(wallCalled("W2", null, "Lower skin"), "the lower skin");
  assert.equal(repairLine({ ...done, repair: { ...done.repair, cut_from: "side_b", plies_per_step: 2 } }, MAP),
    "A flush repair: 4 steps of 12.5 mm, 2 plies a step, 100 mm across, cut from side B (the inner side).");
  assert.equal(repairLine({ ...done, repair: { ...done.repair, kind: "external", steps: 1, width_mm: 75 } }, MAP),
    "A patch bonded on top over the hole: 1 step of 12.5 mm, 75 mm across, bonded on side A (the outer side).");
  assert.equal(directionLine({ ...done, setup: null }, MAP), "The load is tension, at −0.7105° from the lower skin's 0° direction; the repair's plies are turned to it.",
    "no axis named where the setup does not give the region's 0° direction");
});

test("the project card's verdict is the repair page's: elastic or past at the wall's load, and the elastic limit load by hand set apart", () => {
  assert.deepEqual(partRepairVerdict(repairOf(DONE)), { lead: "The adhesive stays elastic at 26.25 N/mm.", text: "By hand, it reaches its elastic limit at ",
    value: "228.9 N/mm", after: ".", tone: "holds" });
  assert.deepEqual(partRepairVerdict(repairOf(PAST)), { lead: "The adhesive is past its elastic limit at 420 N/mm.", text: "By hand, it reaches its elastic limit at ",
    value: "228.9 N/mm", after: ".", tone: "past" });
  assert.deepEqual(repairCardRows(repairOf(DONE), MAP), [
    { id: "load", name: "Load at the repair", value: "26.25 N/mm, tension, −0.7105° from the 0° direction" },
    { id: "limit", name: "Elastic limit load", value: "228.9 N/mm, by hand" },
    { id: "repair", name: "Repair", value: "Flush, 4 × 12.5 mm, 100 mm across" },
    { id: "site", name: "Site", value: "W2 (Lower skin), 2.543 mm from the point given" },
  ]);
});

test("the results panel holds the site and its load, and the repair as cut and worked by hand, in the answer's own numbers", () => {
  assert.deepEqual(siteRows(repairOf(DONE), MAP).map((r) => [r.name, r.value]), [
    ["Wall", "W2 (Lower skin)"],
    ["Asked at", "(200, 250, −10) mm"],
    ["Site on the wall", "(200.1, 250, −12.54) mm, 2.543 mm from the point given"],
    ["Nearest edge or joint", "The joint with W3 (Front spar), 87.66 mm away"],
    ["Repair's reach", "50 mm from the site, 465 points of the wall within it"],
    ["Load at the repair", "26.25 N/mm, tension"],
    ["Its direction", "−0.7105° from the wall's 0° direction"],
    ["Load across it", "0.1403 N/mm"],
    ["Nx, Ny, Nxy there", "(26.24, 0.1443, −0.3237) N/mm"],
    ["Mx, My, Mxy there", "(−0.01367, −0.1896, −0.109) N·mm/mm"],
    ["Where it is largest", "(160.5, 223.2, −14.08) mm"],
  ]);
  assert.deepEqual(repairRows(repairOf(DONE), MAP).map((r) => [r.name, r.value]), [
    ["Kind", "Flush, in a stepped cut, from side A (the outer side)"],
    ["Damage", "25 mm across"],
    ["Steps", "4 of 12.5 mm, 1 ply each"],
    ["Across", "100 mm"],
    ["Wall's layup, from side A", "[45/−45/0/90]s"],
    ["In the load's axes, lowest first", "[45.7/−44.3/0.711/−89.3]s"],
    ["Patch plies, deepest first", "[−89.3/0.711/−44.3/45.7]"],
    ["Largest bondline shear", "3.44 MPa, at the inner end of the ledge of step 2"],
    ["Elastic limit load", "228.9 N/mm"],
  ]);
  // a repair at the wall's lowest strength ratio says so, and gives no distance from a point not written
  const lowest = { ...repairOf(DONE), site: { ...repairOf(DONE).site, asked_mm: null, lowest_strength_ratio: true, edge: null, edge_mm: null } };
  const rows = siteRows(lowest, MAP);
  assert.equal(rows.find((r) => r.id === "asked")?.value, "Where the wall's strength ratio is lowest");
  assert.equal(rows.find((r) => r.id === "site")?.value, "(200.1, 250, −12.54) mm");
  assert.equal(rows.find((r) => r.id === "edge"), undefined, "no edge given, no row");
});

test("no repair's words give a strength, a margin, a ratio of its two loads, or the limit load alone, and none names a tool or a path", () => {
  for (const result of [repairOf(DONE), repairOf(PAST), COMPRESSED]) {
    const text = everyWord(result);
    assert.doesNotMatch(text, /\b(carr(y|ies|ied)|pass(es|ed)?|fail(s|ed)?|margin|safety factor|reserve factor|strong enough|strength of the repair)\b/i, text);
    assert.doesNotMatch(text.replace(/elastic limit load/gi, ""), /limit load/i, "the elastic limit load, never the limit load alone");
    assert.doesNotMatch(text.replaceAll("No factor of safety is applied.", ""), /%|\btimes\b|\bratio\b|\bfactor\b/i, "no ratio of the two loads");
    const load = Math.abs(result.load.running_N_per_mm), limit = result.hand.elastic_limit_load_N_per_mm!;
    for (const ratio of [load / limit, limit / load]) {
      for (const digits of [2, 3, 4]) assert.ok(!text.includes(ratio.toPrecision(digits)), `no ratio ${ratio.toPrecision(digits)} in ${text}`);
    }
    assert.deepEqual(bannedIn(text), [], "no tool, path or code word");
  }
  for (const words of [...Object.values(REPAIR_STAGE_WORDS), ...RUNNING.map(repairWords)]) {
    assert.doesNotMatch(words, /\b(carr(y|ies)|pass(es)?|fail(s)?|margin|strong enough)\b|limit load/i, words);
  }
});

test("an answer step after a repair answers a question about the repair from it, never with a strength, and any other from the part solved", () => {
  const done = repairOf(DONE);
  const verdict = repairPlanAnswer("Is the repair strong enough? What is its margin?", done, MAP);
  assert.deepEqual(verdict, { state: "done", heading: "The check gives the adhesive's elastic limit load beside the wall's load, not a strength or margin.",
    more: ["The adhesive stays elastic at the lower skin's load at the repair.", "The load there is 26.25 N/mm; the adhesive's elastic limit load is 228.9 N/mm, by hand."],
    note: NOT_THE_STRENGTH }, "the contract's sentence for a verdict word, and no number read from it");
  const about = repairPlanAnswer("What load does the adhesive see at the repair?", done, MAP);
  assert.deepEqual([about.heading, about.more.length, about.note], ["The adhesive stays elastic at the lower skin's load at the repair.", 3, NOT_THE_STRENGTH]);
  const part = repairPlanAnswer("Which wall has the lowest strength ratio?", done, MAP);
  assert.equal(part.heading, "Not known from this model: the lowest strength ratio by maximum stress, 17.2, is on W2 (Lower skin), where walls meet at a held edge, where the stress has no finite value.", "asked of the part solved as it is set up");
});

test("a repair step ticks with the repair's stages, ends with its line, is reported with its job, and a refused one skips what follows", () => {
  const plan = readPlanOutput(fixture("planner/part-approve-repair-wing").plan);
  const asked = { ...plan, steps: [...plan.steps, { n: 6, role: "Explainer", tool: "answer", line: "Answer: does the adhesive stay elastic?",
    quote: null, regions: [], change: null, question: "Does the adhesive stay elastic at the repair?", state: "planned", note: null }] } as typeof plan;
  const at = (repair: PartRepairJob | null, repairProblem: string | null = null) =>
    kindViews(asked, { approved: true, check: null, answers: {}, solve: null, repair, repairProblem, map: MAP });
  assert.equal(kindViews(asked, { approved: true, check: null, answers: {} })[4].state, "planned", "a repair not followed stays as the server left it");
  assert.deepEqual(at(null)[4], { n: 5, role: "Solver", tool: "repair", line: plan.steps[4].line, state: "planned", note: null });
  const running = at(RUNNING.at(-1)!); // the last poll while it ran: the load being found
  assert.deepEqual([running[4].state, running[4].note], ["running", "Finding the load at the repair"]);
  assert.deepEqual(kindReports("part", running, {}), [{ n: 5, state: "running", note: null }], "the start, with no line: the job names it");
  assert.equal(readyToAnswer(running, 6), false);
  const done = at(DONE);
  assert.deepEqual([done[4].state, done[4].note], ["done", repairedLine(repairOf(DONE), MAP)]);
  assert.deepEqual(kindReports("part", done, { 5: "running" }), [{ n: 5, state: "done", note: done[4].note }]);
  assert.equal(readyToAnswer(done, 6), true);
  const failed = at({ ...RUNNING[3], state: "failed", problem: "The point is 140 mm from the lower skin: give a point on the wall." });
  assert.deepEqual(failed.slice(4).map((v) => [v.state, v.note]), [["failed", "The point is 140 mm from the lower skin: give a point on the wall."], ["skipped", null]]);
  const refused = at(null, "The setup is not ready for a repair: it loads the part nowhere.");
  assert.deepEqual(refused.slice(4).map((v) => [v.state, v.note]), [["failed", "The setup is not ready for a repair: it loads the part nowhere."], ["skipped", null]]);
  const stopped = at({ ...RUNNING[3], state: "stopped", message: null });
  assert.deepEqual(stopped[4].note, "The repair stopped before it finished. Approve the plan again to start it again.");
  assert.deepEqual(at({ ...DONE, result: null })[4].state, "failed", "a repair done whose answer cannot be read is not called worked");
});

test("the repair file the page hands on is one the repair page reads, and works at the wall's load", () => {
  const file = repairOf(DONE).repair_file;
  assert.deepEqual(readKeptRepair(JSON.stringify(file)), file, "read back as the repair page reads it");
  assert.equal(readKeptRepair(null), null);
  assert.equal(readKeptRepair("not json"), null);
  assert.equal(readKeptRepair("[1, 2]"), null);
  assert.equal(readKeptRepair(JSON.stringify({ title: "no parent" })), null);
  assert.ok(!sameRepair(EXAMPLE_REPAIR, file), "the repair page's example is another repair");
  // the repair page's hand calculation of that file, as POST /v1/repairs/analyze answers it, at the stated load
  const analyze = fixture("part-page/part-repair-wing-analyze");
  assert.deepEqual(analyze.repair, file, "the repair page works the file as written");
  const report = analyze.report as RepairReport;
  assert.deepEqual(report, repairOf(DONE).hand.report, "the repair page's hand calculation is the part page's");
  assert.equal(report.lap.load, 26.2478);
  assert.deepEqual(repairVerdict(report), { lead: "The adhesive is elastic at 26.25 N/mm.", text: "By hand, the adhesive reaches its elastic limit at ",
    value: "228.9 N/mm", after: ".", tone: "holds" });
  assert.equal(answerWords(report).headline, "Largest bondline shear 3.44 MPa under 26.25 N/mm");
});

test("a factor of safety stated with a repair of the part is said not to be counted, in the question or beside it (ADR-0136 amendment 14)", () => {
  const line = "The factor of safety of 2 is not counted: these are the loads the repair reaches, not the loads it allows. Check your message for any other factor, margin or reduction: it is not in these loads either.";
  for (const given of [repairPlanAnswer("Will the repair hold with a safety factor of 2?", repairOf(DONE), MAP),
    repairPlanAnswer("Does the adhesive stay elastic?", repairOf(DONE), MAP, "Repair the lower skin. The factor of safety is 2. Does the adhesive stay elastic?")]) {
    assert.equal(given.more[0], line);
    assert.ok(!`${given.more.join(" ")} ${given.note}`.includes("No factor of safety"));
  }
});
