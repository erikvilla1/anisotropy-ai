import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readPartDesignJob, readPartRead, readPlanOutput, type PartDesign, type PartDesignJob, type PartMap } from "../lib/studio-api";
import { kindReports, kindViews, readyToAnswer } from "../lib/plan-kinds";
import { layupWords, partPlanAnswer, setupRows } from "../lib/part-page";
import {
  designAnswer, designedCheck, designedLine, designPlanAnswer, designRefusedWords, designRows, designVerdict, designWords, massWords, ratioShown, regionWalls, roundRows,
  stoppedWords,
} from "../lib/part-design";
import { bannedIn } from "../lib/studio-copy";

// A part's layup designed on its page (ADR-0173, ADR-0172 amendment 2), on the design's own answer: a real anisotropy.part-design.v1 made
// by the fea package on the library's public product wing (tests/fixtures/part-page/part-design-*.json), and the plan of the API's contract
// (tests/fixtures/planner/part-*design*.json). Both are provisional until slice 5b writes them from a running API; only the contract's
// fields are read.
const fixture = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}.json`, "utf8"));
const WING = fixture("part-page/product-wing");
const MAP: PartMap = (readPartRead(WING.read) as { map: PartMap }).map;
const RUNNING: PartDesignJob[] = fixture("part-page/part-design-wing-running").polls.map(readPartDesignJob);
const DONE = readPartDesignJob(fixture("part-page/part-design-wing-done"));
const SHORT = readPartDesignJob(fixture("part-page/part-design-wing-short"));
const designOf = (job: PartDesignJob): PartDesign => { assert.ok(job.result, "the design is read"); return job.result; };

test("a design's job is read as a solve's is, and its answer for the fields the page reads; one it cannot read is no result", () => {
  assert.deepEqual(RUNNING.map((j) => [j.state, j.stage]), [["queued", null], ["running", "check"], ["running", "mesh"], ["running", "solve 1"],
    ["running", "size 1"], ["running", "solve 2"], ["running", "size 2"]]);
  assert.ok(RUNNING.every((j) => j.result === null));
  const done = designOf(DONE);
  assert.equal(done.state, "designed");
  assert.equal(done.target_strength_ratio, 1.5);
  assert.deepEqual(done.regions.map((r) => [r.id, r.walls.length, r.start.count, r.chosen.count, r.lowest_strength_ratio, r.meets_target]),
    [["R1", 4, 8, 10, 1.60791, true], ["R2", 5, 8, 8, 11.8398, true]]);
  assert.deepEqual(done.rounds.map((r) => r.round), [1, 2]);
  assert.equal(done.setup_check, "ready");
  assert.equal(done.part_result.walls.length, 9);
  assert.equal(designOf(SHORT).state, "fell short");
  const raw = fixture("part-page/part-design-wing-done");
  assert.equal(readPartDesignJob({ ...raw, result: { ...raw.result, part_result: null } }).result, null, "no verifying solve, no design");
  assert.equal(readPartDesignJob({ ...raw, result: { ...raw.result, state: "maybe" } }).result, null);
  assert.equal(readPartDesignJob({ ...raw, state: "running" }).result, null, "a result is read only once the design is done");
  assert.throws(() => readPartDesignJob({ state: "done" }));
});

test("a plan's design step keeps its request as the server wrote it, to be sent back with the design as it is", () => {
  const plan = readPlanOutput(fixture("planner/part-plan-design-wing"));
  const step = plan.steps.find((s) => s.tool === "design")!;
  assert.equal(step.role, "Solver");
  assert.deepEqual(step.design, fixture("planner/part-plan-design-wing").steps[4].design);
  assert.deepEqual(plan.steps.map((s) => s.tool), ["layup", "hold", "pressure", "check", "design", "answer"]);
  const asked = readPlanOutput(fixture("planner/part-plan-design-question"));
  assert.equal(asked.state, "question");
  assert.match(asked.question ?? "", /at most how many plies may a region have\?$/);
});

test("the API's own answers of a design job, of the public panel by the real tools, are read as the page reads the wing's", () => {
  const running = readPartDesignJob(fixture("part-page/part-design-running"));
  assert.equal(running.state, "running");
  assert.equal(running.result, null);
  assert.match(designWords(running), /^Solving, round \d of up to 4$/);
  const done = readPartDesignJob(fixture("part-page/part-design-done"));
  assert.equal(done.state, "done");
  assert.ok(done.result, "the API's done answer carries its design");
  assert.equal(done.result!.state, "designed");
  assert.deepEqual(done.result!.regions.map((r) => r.chosen.stack), ["[45/-45/0/0/90/0]s"]);
});

test("the design's stages are said in plain words as its job names them: the check, the mesh, each round's solve and sizing, the holes' study", () => {
  assert.deepEqual(RUNNING.map(designWords), ["Waiting for a solver", "Checking the setup", "Meshing the walls", "Solving, round 1 of up to 4",
    "Sizing the layups, round 1", "Solving, round 2 of up to 4", "Sizing the layups, round 2"]);
  assert.equal(designWords({ ...RUNNING[3], stages: [] }), "Solving, round 1", "no stages listed, no count");
  assert.equal(designWords({ ...RUNNING[3], stage: "settle" }), "Refining the mesh round the holes until the answer settles");
  assert.equal(designWords(DONE), "Designed");
  assert.equal(designWords(SHORT), "Fell short");
  const failed = { ...RUNNING[3], state: "failed" as const, problem: "This part is too large to design here: allow fewer plies" };
  assert.equal(designWords(failed), "This part is too large to design here: allow fewer plies");
  assert.match(designRefusedWords({ state: "failed", problem: "see /tmp/job/model.inp", message: null }), /^The layup could not be designed/);
  assert.match(designRefusedWords({ state: "stopped", problem: null, message: null }), /stopped before it finished/);
});

test("a design done is answered short and plain first: every region reaches the target, the mass, one line per region and the basis", () => {
  const said = designAnswer(designOf(DONE), MAP);
  assert.equal(said.heading, "Designed: every region reaches 1.5");
  assert.deepEqual(said.why, []);
  assert.equal(said.mass, "The walls weigh 5,554 g, from 4,474 g.");
  assert.deepEqual(said.regions.map((r) => r.line), [
    "The skins and spars (W1 to W4): [45/−45/0/90]s, 8 plies → [45/−45/0/90/0]s, 10 plies; lowest strength ratio 1.61, on W2 (Lower skin), ply 4 at 90°, transverse tension.",
    "The ribs (W5 to W9): [45/−45/0/90]s, 8 plies, unchanged; lowest strength ratio 11.8, on W6 (Rib 2), ply 4 at 90°, transverse tension.",
  ]);
  assert.equal(said.basis, "Checked by the maximum stress criterion at the first ply to fail, not the part's ultimate strength. "
    + "Static and linear only, and a region made thinner is not checked for buckling.");
  assert.equal(said.applyNote, null);
  assert.equal(designedLine(designOf(DONE), MAP), "Designed: every region reaches 1.5. The walls weigh 5,554 g, from 4,474 g.");
  assert.deepEqual(designVerdict(designOf(DONE), MAP), { lead: "Designed.", text: "Every region reaches ", value: "1.5", after: ".", tone: "holds" });
  // the words name walls, never a region's id or a tool
  const words = [said.heading, ...said.regions.map((r) => r.line), said.mass, said.basis].join("\n");
  assert.doesNotMatch(words, /\bR\d+\b/);
  assert.deepEqual(bannedIn(words), []);
});

test("a design that falls short says which walls, by how much and why, and Apply says its layup does not reach the target", () => {
  const short = designOf(SHORT);
  const said = designAnswer(short, MAP);
  assert.equal(said.heading, "Fell short: the skins and spars (W1 to W4) reach 2.57, below 4");
  assert.deepEqual(said.why, ["No stack of at most 16 plies reaches 4 there: this is the strongest the design found. Allow more plies, other angles or a stronger material."]);
  assert.equal(said.mass, "The walls weigh 8,794 g, from 4,474 g.");
  assert.equal(said.regions[0].line, "The skins and spars (W1 to W4): [45/−45/0/90]s, 8 plies → [45/−45/0/45/−45/0/90/0]s, 16 plies; lowest strength ratio 2.57, on W2 (Lower skin), ply 7 at 90°, transverse tension.");
  assert.equal(said.applyNote, "This layup does not reach 4: it is the strongest the design found within 16 plies.");
  assert.deepEqual(designVerdict(short, MAP), { lead: "Fell short.", text: "The skins and spars (W1 to W4) reach ", value: "2.57", after: ", below 4.", tone: "past" });
  assert.deepEqual(bannedIn([said.heading, ...said.why, said.applyNote].join("\n")), []);
  // two regions short are counted in the heading and each named with its why
  const both = { ...short, regions: short.regions.map((r) => ({ ...r, meets_target: false })) };
  const two = designAnswer(both, MAP);
  assert.equal(two.heading, "Fell short: 2 regions stay below 4");
  assert.equal(two.why.length, 2);
  assert.match(two.why[1], /^The ribs \(W5 to W9\): /);
  // layups that had not settled are sized on loads they no longer carry: said so, and Apply does not call it the strongest
  const unsettled = { ...short, settled: false, rounds: short.rounds.map((r) => ({ ...r, regions: r.regions.map((e) => ({ ...e, chosen_meets_target: true })) })) };
  assert.match(designAnswer(unsettled, MAP).why[0], /^The layups had not settled when the design stopped/);
  assert.equal(designAnswer(unsettled, MAP).applyNote, "This layup does not reach 4.");
});

test("a ratio is shown in the result's digits, with more where three would put it on the other side of the target", () => {
  assert.equal(ratioShown(1.60791, 1.5), "1.61");
  assert.equal(ratioShown(1.4996, 1.5), "1.4996", "never 1.50 beside a target of 1.5");
  assert.equal(ratioShown(1.5004, 1.5), "1.5", "at or past the target either way");
  assert.equal(ratioShown(11.8398, 1.5), "11.8");
  assert.equal(ratioShown(null, 1.5), "–");
  assert.equal(regionWalls(["W1", "W2", "W3", "W4"], MAP), "the skins and spars (W1 to W4)");
  assert.equal(regionWalls(["W2"], MAP), "the skin (W2)");
  assert.equal(regionWalls(["W2"], null), "the wall (W2)");
  assert.equal(massWords({ mass_g: { before: null, after: 12.5, missing: null } }), "12.5 g");
  assert.equal(massWords({ mass_g: { before: 1, after: null, missing: null } }), null);
});

test("a region whose lowest lies beside a point where the stress has no finite value says it is not known from this model, where it is read", () => {
  const raw = fixture("part-page/part-design-wing-done");
  raw.result.regions[0].not_known = { is: "held joint", walls: ["W5"] };
  raw.result.regions[1].not_known = { is: "a place we do not know", walls: [] };
  const done = designOf(readPartDesignJob(raw));
  assert.deepEqual(done.regions.map((r) => r.not_known), [{ is: "held joint", walls: ["W5"] }, null]);
  const rows = designRows(done, MAP);
  assert.equal(rows[0].where, "W2 (Lower skin), ply 4 at 90°, transverse tension, where walls meet at a held edge: not known from this model, the stress there has no finite value");
  assert.equal(rows[1].where, "W6 (Rib 2), ply 4 at 90°, transverse tension");
  assert.match(designAnswer(done, MAP).regions[0].line, /lowest strength ratio 1\.61, on W2 \(Lower skin\), .*not known from this model/);
});

test("the results panel holds each region's start, choice, mass, ratio and where, and each round as it was solved and sized", () => {
  const done = designOf(DONE);
  assert.deepEqual(designRows(done, MAP), [
    { id: "R1", walls: "W1 to W4", start: "[45/−45/0/90]s, 8 plies", chosen: "[45/−45/0/90/0]s, 10 plies", plies: "8 → 10 plies", mass: "4,320 → 5,400 g",
      ratio: "1.61", meets: true, where: "W2 (Lower skin), ply 4 at 90°, transverse tension" },
    { id: "R2", walls: "W5 to W9", start: "[45/−45/0/90]s, 8 plies", chosen: "[45/−45/0/90]s, 8 plies, unchanged", plies: "8 plies, unchanged",
      mass: "154.1 → 154.1 g", ratio: "11.8", meets: true, where: "W6 (Rib 2), ply 4 at 90°, transverse tension" },
  ]);
  assert.deepEqual(roundRows(done).map((r) => [r.round, r.id, r.walls, r.solved, r.solve, r.resultants, r.chosen, r.changed]), [
    [1, "R1", "W1 to W4", "8", "1.07", "1.07", "[45/−45/0/90/0]s, 10 plies", true],
    [1, "R2", "W5 to W9", "8", "7.7", "7.71", "[45/−45/0/90]s, 8 plies", false],
    [2, "R1", "W1 to W4", "10", "1.61", "1.61", "[45/−45/0/90/0]s, 10 plies", false],
    [2, "R2", "W5 to W9", "8", "11.8", "11.8", "[45/−45/0/90]s, 8 plies", false],
  ]);
  assert.equal(stoppedWords(done), "No region's layup changed in sizing 2, so solve 2 verifies them.");
});

test("Apply gives the tree the designed setup with the design's own thickness and mass for each region, and nothing computed", () => {
  const done = designOf(DONE);
  const before = fixture("planner/part-approve-design-wing").check.check;
  const rows = setupRows(done.setup, designedCheck(done, before));
  assert.deepEqual(rows.regions.map((r) => [r.id, r.walls, r.layup, r.detail]), [
    ["R1", "W1 to W4", "IM7 / 8552 [45/−45/0/90/0]s", "10 plies, 1.829 mm"],
    ["R2", "W5 to W9", "IM7 / 8552 [45/−45/0/90]s", "8 plies, 1.463 mm"],
  ]);
  assert.equal(rows.criterion, "Maximum stress (none stated)", "the criterion as it was");
  assert.deepEqual(rows.supports.map((s) => s.id), ["S1"], "the supports and loads are the setup's own");
  assert.equal(layupWords(done.setup.regions[0].plies), "[45/−45/0/90/0]s");
});

test("a design step ticks with the design's stages, ends with its line, is reported with its job, and its answers read the verifying solve", () => {
  const plan = readPlanOutput(fixture("planner/part-approve-design-wing").plan);
  const at = (design: PartDesignJob | null, answers = {}, designProblem: string | null = null) =>
    kindViews(plan, { approved: true, check: null, answers, design, designProblem, map: MAP });
  assert.equal(kindViews(plan, { approved: true, check: null, answers: {} })[4].state, "planned", "a design not followed stays as the server left it");
  assert.deepEqual(at(null)[4], { n: 5, role: "Solver", tool: "design", line: plan.steps[4].line, state: "planned", note: null });
  const running = at(RUNNING[3]);
  assert.deepEqual([running[4].state, running[4].note], ["running", "Solving, round 1 of up to 4"]);
  assert.deepEqual(kindReports("part", running, {}), [{ n: 5, state: "running", note: null }], "the start, with no line: the job names it");
  assert.equal(readyToAnswer(running, 6), false);
  const done = at(DONE);
  assert.deepEqual([done[4].state, done[4].note], ["done", "Designed: every region reaches 1.5. The walls weigh 5,554 g, from 4,474 g."]);
  assert.deepEqual(kindReports("part", done, { 5: "running" }), [{ n: 5, state: "done", note: done[4].note }]);
  assert.equal(readyToAnswer(done, 6), true);
  const answer = partPlanAnswer(plan.steps[5].question!, designOf(DONE).part_result, MAP);
  assert.equal(answer.heading, "W2 (Lower skin) has the lowest strength ratio, 1.61.", "asked of the design's verifying solve");
  // a design that fails, or never starts, ends its plan: the answer after it is skipped
  const failed = at({ ...RUNNING[3], state: "failed", problem: "This part is too large to design here: allow fewer plies" });
  assert.deepEqual(failed.slice(4).map((v) => [v.state, v.note]), [["failed", "This part is too large to design here: allow fewer plies"], ["skipped", null]]);
  const refused = at(null, {}, "The setup is not ready to design: it loads the part nowhere.");
  assert.deepEqual(refused.slice(4).map((v) => v.state), ["failed", "skipped"]);
  assert.deepEqual(at({ ...DONE, result: null })[4].state, "failed", "a design done whose answer cannot be read is not called designed");
});

test("a question about the design is answered from the design, any other from its verifying solve (ADR-0173 amendment 2)", () => {
  const done = designOf(DONE), short = designOf(SHORT);
  const one = designOf(readPartDesignJob(fixture("part-page/part-design-done")));
  for (const q of ["Which layup did you choose?", "What stacking sequence did it end up with?", "How many plies does it take now?", "Tell me the new laminate"]) {
    const said = designPlanAnswer(q, done, MAP);
    assert.equal(said.state, "done", q);
    assert.equal(said.heading, "The skins and spars (W1 to W4): [45/−45/0/90/0]s, 10 plies; The ribs (W5 to W9): [45/−45/0/90]s, 8 plies", q);
    assert.deepEqual([said.more[0], said.more.at(-1)], ["Designed: every region reaches 1.5.", "The walls weigh 5,554 g, from 4,474 g."]);
  }
  assert.equal(designPlanAnswer("Which layup did you choose?", one, MAP).heading, "[45/−45/0/0/90/0]s, 12 plies", "one region needs no name");
  assert.equal(designPlanAnswer("Which layup did the design choose?", one, MAP).heading, "[45/−45/0/0/90/0]s, 12 plies", "the server's own answer step (ADR-0171 amendment 29)");
  const fell = designPlanAnswer("Which layup did you choose?", short, MAP);
  assert.match(fell.more[0], /^Fell short: the skins and spars \(W1 to W4\) reach 2\.57, below 4\.$/, "a layup that falls short says so");
  assert.equal(designPlanAnswer("What do the walls weigh now?", done, MAP).heading, "The walls weigh 5,554 g, from 4,474 g.");
  assert.match(designPlanAnswer("Did it reach the target?", short, MAP).heading ?? "", /^Fell short/);
  for (const q of ["Which wall has the lowest strength ratio?", "Which ply fails first?", "Where does the layup fail first?", "Does the layup hold?",
    "At what load does the laminate fail?", "How far does the tip move?"]) {
    assert.deepEqual(designPlanAnswer(q, done, MAP), partPlanAnswer(q, done.part_result, MAP), q);
  }
});
