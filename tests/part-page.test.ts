import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readPartRead, readPartSolve, readPlanOutput, type PartMap, type PartRegion, type PartResult, type PartSolve, type PartSetup, type PartStanding, type PartStandingCheck } from "../lib/studio-api";
import { kindReports, kindViews, readyToAnswer, waitingWords } from "../lib/plan-kinds";
import {
  casesWords, coarseMesh, drawnWords, CURVED_CHECK, curvedWalls, DISPLACEMENT_CHECK, displacementSettle, edgeRead, holdWords, HOLE_CHECK, holeStress, layupWords,
  MESH_CHECK, atClamp, notKnown, partPeakSpot, partPlanAnswer, referenceLoad, partSpot, partVerdict, planTouches, resultWords, ROLE_TONES, roleTones, secondSolver, solvedAs,
  setupRows, SINGULAR_PLACES, solvedLine, solveWords, standingOf, standingWords, TWIN_CHECK, usedRgb, vectorShown, wallList, wallWords,
  UNSOLVED_RGB,
} from "../lib/part-page";
import { FAILS_RGB } from "../lib/wing-model";
import { bannedIn } from "../lib/studio-copy";

// The part's page (ADR-0172) on the API's own answers: the map and drawing, the solve as it was polled (tests/fixtures/part-page/, written
// by scripts/make-part-page-fixtures.py from a running API on the fea library's public parts), and the plans and approvals of the API's
// contract (tests/fixtures/planner/part-*.json, written by api/tests/test_part_plans_api.py).
const recorded = (name: string) => JSON.parse(readFileSync(`tests/fixtures/part-page/${name}.json`, "utf8"));
const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
const WING = recorded("product-wing");
const PANEL = recorded("skin-panel-surface");
const mapOf = (fixture: { read: unknown }): PartMap => { const r = readPartRead(fixture.read); assert.equal(r.state, "read"); return (r as { map: PartMap }).map; };
const polls = (fixture: { polls: unknown[] }): PartSolve[] => fixture.polls.map(readPartSolve);
const resultOf = (fixture: { polls: unknown[] }): PartResult => polls(fixture).at(-1)!.result!;

test("the map and its drawing are read as the API answered them, and a drawing the page cannot read is left out, never the map", () => {
  const read = readPartRead(WING.read);
  assert.equal(read.state, "read");
  if (read.state !== "read") return;
  assert.equal(read.map.walls.length, 9);
  assert.ok(read.drawing && read.drawing.complete && read.drawing.walls.every((w) => w.triangles.length > 0 && w.positions.length % 3 === 0));
  assert.deepEqual(read.drawing.walls.map((w) => w.id), read.map.walls.map((w) => w.id), "every wall drawn, in the map's order");
  const torn = readPartRead({ ...WING.read, drawing: { walls: [{ id: "W1", positions: "no" }], edges: [] } });
  assert.ok(torn.state === "read" && torn.drawing === null && torn.map.walls.length === 9);
  assert.deepEqual(readPartRead({ state: "refused", problem: "This file holds no surface or solid." }), { state: "refused", problem: "This file holds no surface or solid." });
  assert.throws(() => readPartRead({ state: "read", map: { walls: [{ id: "W1" }] } }));
});

test("each role has its quiet tone, in the order the roles first appear; a wall pointed at says its id, the file's name and its role", () => {
  const map = mapOf(WING);
  const tones = roleTones(map);
  assert.deepEqual([...tones.keys()], ["skin", "spar", "rib"]);
  assert.deepEqual([...tones.values()], ROLE_TONES.slice(0, 3));
  const said = wallWords(map.walls[1]);
  assert.equal(said.title, "W2");
  assert.equal(said.lines[0], "Named “Lower skin” in the file");
  assert.match(said.lines[1], /^Skin: curved, along the span/);
  assert.equal(wallWords({ ...map.walls[0], name: null }).lines[0], "No name in the file");
});

test("the solve's stages are said in plain words, and its end in one line from the result", () => {
  const seen = polls(WING).map(solveWords);
  assert.deepEqual(seen, ["Checking the setup", "Meshing the walls (2 of 4)", "Solving (3 of 4)", "Reading the result (4 of 4)", "Solved"]);
  assert.equal(solveWords({ ...polls(WING)[0], state: "queued" }), "Waiting for a solver");
  const refused: PartSolve = { ...polls(WING)[0], state: "failed", problem: "This part is past the 30,000 elements a solve here takes." };
  assert.equal(solveWords(refused), refused.problem);
  assert.equal(solvedLine(resultOf(WING)), "Solved: lowest strength ratio 16.9 on W2, ply 4; largest displacement 18.5 mm on W1; 7 walls are pushed and buckling was not checked");
  // a core's shear, by its ratio where a core states a strength and by its size where none does (ADR-0169 amendment 14)
  const core = { wall: "W1", region: "R1", ply: 3, core: "M1", largest_shear_MPa: 0.0482, at_mm: [1, 2, 0], shear_strength_MPa: 0.2, strength_ratio: 4.15 };
  assert.match(solvedLine({ ...resultOf(WING), core_shear: [core, { ...core, wall: "W2", strength_ratio: 6 }] }), /; core shear ratio 4\.15 on W1$/);
  assert.match(solvedLine({ ...resultOf(WING), core_shear: [{ ...core, shear_strength_MPa: null, strength_ratio: null }] }),
    /; core shear 0\.0482 MPa on W1, no strength stated$/);
});

test("the results panel: the largest displacement and where, each wall's lowest ratio with its ply, angle and mode, the supports, one line of balance", () => {
  const map = mapOf(WING);
  const result = resultOf(WING);
  const words = resultWords(result, map);
  assert.equal(words.displacement, "18.5 mm, on W1 (Upper skin) at (426.5, 2,000, 1.499) mm");
  assert.equal(words.lowest?.id, "W2");
  assert.deepEqual(words.walls[0], { id: "W2", name: "Lower skin", ratio: "16.9", ply: "Ply 4, 90°", mode: "transverse tension", where: "", lowest: true, coarse: false, unknown: false, notKnown: false, clamped: false });
  assert.equal(words.walls.length, 9);
  const ratios = words.walls.map((w) => result.walls.find((r) => r.id === w.id)!.lowest_strength_ratio!);
  assert.deepEqual(ratios, [...ratios].sort((a, b) => a - b), "lowest first");
  assert.equal(words.walls.find((w) => w.id === "W5")?.ratio, "1.31 × 10⁶", "a rib the load barely reaches, as the result gives it");
  assert.equal(words.supports.length, 1);
  assert.equal(words.supports[0].force, "(1.5, 0.0, −422.7) N", "each component to the largest's fourth figure, nothing added up");
  assert.equal(words.supports[0].moment, "(−422,700, 1,900, −1,500) N·mm");
  assert.deepEqual(words.balance, { passed: true, line: "The supports' reactions balance the loads, in force and in moment." });
  assert.match(words.basis, /^Maximum stress criterion, first ply to fail · 28,464 shell elements of 8\.5 mm/);
  const unbalanced = resultWords({ ...result, checks: result.checks.map((c) => (c.name === "equilibrium" ? { ...c, passed: false } : c)) }, map);
  assert.equal(unbalanced.balance.passed, false);
  // what the engineer reads names no tool: the checks' own sentences, which do, are never shown
  for (const line of [words.displacement, words.balance.line, words.basis, ...words.walls.map((w) => w.mode)]) assert.deepEqual(bannedIn(line), [], line);
});

test("a running solve's early answer is read while it runs and never once it has ended; a done solve's result is not an early one (ADR-0170 amendment 3)", () => {
  const done = PANEL.polls.at(-1) as { result: PartResult };
  const running = readPartSolve({ ...PANEL.polls[1], state: "running", stage: "twin", result: null, early: done.result });
  assert.equal(running.result, null);
  assert.deepEqual(running.early, done.result);
  assert.equal(solveWords(running).startsWith("Checking with a second solver"), true);
  assert.equal(readPartSolve({ ...PANEL.polls[1], state: "running", early: { walls: "none" } }).early, null);  // not a part-result: no early answer
  assert.equal(readPartSolve(PANEL.polls[1]).early ?? null, null);
  assert.equal(readPartSolve({ ...done, early: done.result }).early, undefined);
});

test("the second solver's check is said in the product's words: checked, differs, or not checked and why; never with a tool or a count", () => {
  // ADR-0182 amendment 4: our shell answers a part with no hole, and the job adds CalculiX's check of it on the same mesh, `twin`
  const map = mapOf(WING);
  const result = resultOf(WING);
  assert.equal(resultWords(result, map).second, null, "an answer made before the switch has no second solver's check");
  const apart = "this answer and the second solver's are not compared within two elements of a support, a force, a joint between walls or a free edge: at "
    + "the first three both solvers' stresses change with the mesh, and beside a free edge the second solver's shell model lets plies at an angle move against "
    + "each other through the thickness, so its ply stress there can differ from laminate theory by a tenth or more";
  const twin = { name: TWIN_CHECK, passed: true, says: "on the same mesh this answer's displacements are within 0.20 % of a second solver's largest", not_compared: apart };
  const checked = resultWords({ ...result, checks: [...result.checks, twin] }, map).second!;
  assert.deepEqual(checked, { line: "Checked by a second solver.", verified: true, apart: `T${apart.slice(1)}.` });
  const differs = secondSolver({ ...result, checks: [...result.checks, { ...twin, passed: false }] })!;
  assert.equal(differs.line, "A second solver differs on some values: treat this result with care.");
  assert.equal(differs.verified, false);
  const missing = secondSolver({ ...result, checks: [...result.checks, { name: TWIN_CHECK, passed: false, run: false, why: "it is not installed where this ran",
    says: "a second solver could not check this answer: it is not installed where this ran" }] })!;
  assert.deepEqual(missing, { line: "Not checked by a second solver: it is not installed where this ran.", verified: false, apart: null });
  for (const line of [checked.line, checked.apart!, differs.line, missing.line]) assert.deepEqual(bannedIn(line), [], line);
  assert.equal(solveWords({ ...polls(WING)[0], state: "running", stage: "twin", stages_done: ["check", "mesh", "solve", "read"],
    stages: ["check", "mesh", "solve", "read", "twin"] }), "Checking with a second solver (5 of 5)");
});

test("the walls are coloured by strength used, one over the lowest ratio, on the wing's scale; a ply that fails is red; a wall with none is grey", () => {
  const result = resultOf(PANEL);
  assert.notDeepEqual(usedRgb(result.walls[0]), FAILS_RGB);
  assert.deepEqual(usedRgb({ ...result.walls[0], lowest_strength_ratio: 0.8 }), FAILS_RGB);
  assert.deepEqual(usedRgb({ ...result.walls[0], lowest_strength_ratio: null }), UNSOLVED_RGB);
  assert.deepEqual(usedRgb(undefined), UNSOLVED_RGB);
});

test("the card's verdict holds above 1 and fails below it, with the wall and its ratio", () => {
  const map = mapOf(PANEL);
  const result = resultOf(PANEL);
  const holds = partVerdict(result, map);
  assert.equal(holds.tone, "holds");
  assert.equal(`${holds.lead} ${holds.text}${holds.value}${holds.after}`, "Holds. Lowest strength ratio 9.44, on W1 (Skin panel): no ply fails under the loads stated.");
  const fails = partVerdict({ ...result, walls: [{ ...result.walls[0], lowest_strength_ratio: 0.5 }] }, map);
  assert.equal(fails.tone, "past");
});

test("a mesh too coarse beside a small feature is said plainly: not Holds, not Yes, its walls' ratios can read high (ADR-0169 amendment 3)", () => {
  const map = mapOf(PANEL);
  const before = resultOf(PANEL); // solved before the check, as a result kept from then is: read as it was
  assert.equal(coarseMesh(before), null);
  assert.equal(resultWords(before, map).mesh, null);
  const check = JSON.parse(readFileSync("tests/fixtures/part-page/skin-panel-mesh-check.json", "utf8")).check;
  assert.equal(check.name, MESH_CHECK);
  const result: PartResult = { ...before, checks: [...before.checks, check] };
  const words = resultWords(result, map);
  assert.deepEqual(words.mesh?.walls, ["W1"]);
  assert.match(words.mesh?.line ?? "", /^The mesh is too coarse at 2 small features to trust the stress beside them: hole H1 of W1 \(10 mm across\) has 12 elements round it, where reading the stress beside it takes 64; /);
  assert.match(words.mesh?.line ?? "", /can read high, on the unsafe side; a finer mesh there is needed to read it\.$/);
  assert.equal(words.walls[0].coarse, true);
  assert.equal(words.balance.passed, true, "the balance is its own line, untouched");
  const verdict = partVerdict(result, map);
  assert.equal(verdict.tone, "none");
  assert.equal(`${verdict.lead} ${verdict.text}${verdict.value}${verdict.after}`,
    "Not known yet. Lowest strength ratio 9.44, on W1 (Skin panel), but the mesh is too coarse beside a small feature to trust the stress there: the strength ratio of W1 can read high.");
  assert.equal(partVerdict({ ...result, walls: [{ ...result.walls[0], lowest_strength_ratio: 0.5 }] }, map).tone, "past", "below 1 a ply fails all the same");
  const holds = partPlanAnswer("Does it hold?", result, map);
  assert.equal(holds.heading, "Not known from this mesh: the lowest strength ratio is 9.44, on W1 (Skin panel), but the strength ratio of W1 can read high.");
  assert.equal(holds.more[0], words.mesh?.line);
  const lowest = partPlanAnswer("Which wall has the lowest strength ratio?", result, map);
  assert.equal(lowest.heading, "W1 (Skin panel) has the lowest strength ratio, 9.44.");
  assert.equal(lowest.more[0], words.mesh?.line, "said first, before the ratio");
  assert.match(solvedLine(result), /; the mesh is too coarse beside a small feature, so the strength ratio of W1 can read high$/);
  const passed: PartResult = { ...before, checks: [...before.checks, { ...check, passed: true, features: [], walls: [] }] };
  assert.equal(resultWords(passed, map).mesh, null);
  assert.equal(partVerdict(passed, map).lead, "Holds.");
  for (const line of [words.mesh?.line ?? "", verdict.after, holds.heading ?? ""]) assert.deepEqual(bannedIn(line), [], line);
});

test("the stress at the holes: a study that settled is said with its series; one that did not, and one mesh past its peak, are not known (ADR-0169 amendment 6)", () => {
  // The checks of the skin panel's [0/90]2s, from the study and the solve themselves (fea/tests/part_library.py): settled within 30,000
  // elements, held to 8,000 where it does not settle, and solved once.
  const studied = JSON.parse(readFileSync("tests/fixtures/part-page/skin-panel-hole-study.json", "utf8"));
  const map = mapOf(PANEL);
  const before = resultOf(PANEL);
  assert.equal(holeStress(before), null, "a result solved before the check says nothing of it");
  const withCheck = (entry: { check: PartResult["checks"][number]; walls?: PartResult["walls"] }): PartResult =>
    ({ ...before, mesh: { ...before.mesh, element: "CPS8R" }, walls: entry.walls ?? before.walls, checks: [...before.checks, entry.check] });

  const settled = withCheck(studied.settled);
  assert.equal(studied.settled.check.name, HOLE_CHECK);
  const known = holeStress(settled)!;
  assert.equal(known.known, true);
  assert.deepEqual(known.series.map((e) => e.round), [64, 96, 144, 216, 324]);
  assert.match(known.line, /^Refined round the holes until the answer settled: the lowest strength ratio of W1 read 6\.12 at 144, 6\.087 at 216, 6\.071 at 324 elements round each hole, and the error left in the last is estimated at 0\.25 %, under the 0\.5 % taken as settled\.$/);
  assert.equal(known.estimate, "0.25 %");
  assert.equal(partVerdict(settled, map).lead, "Holds.");
  assert.equal(resultWords(settled, map).walls[0].unknown, false);

  const open = withCheck(studied.not_settled);
  const unknown = holeStress(open)!;
  assert.equal(unknown.known, false);
  assert.deepEqual(unknown.walls, ["W1"]);
  assert.match(unknown.line, /^Refined round the holes as far as 8,000 elements allow, the lowest strength ratio of W1 has not settled: it read 6\.231 at 64, 6\.182 at 91, 6\.165 at 137 elements round each hole, .* so it is not known from this mesh\.$/);
  const verdict = partVerdict(open, map);
  assert.equal(verdict.tone, "none");
  assert.equal(`${verdict.lead} ${verdict.text}${verdict.value}${verdict.after}`,
    "Not known yet. Lowest strength ratio 6.16, on W1 (Skin panel), but the stress at the holes of W1 is not known from this mesh.");
  assert.equal(resultWords(open, map).walls[0].unknown, true);
  const holds = partPlanAnswer("Does it hold?", open, map);
  assert.equal(holds.heading, "Not known from this mesh: the lowest strength ratio is 6.16, on W1 (Skin panel), but the stress at the holes of W1 is not known from it.");
  assert.equal(holds.more[0], unknown.line);
  assert.match(solvedLine(open), /; the stress at the holes of W1 is not known from this mesh$/);
  const failing: PartResult = { ...open, checks: [...before.checks, { ...studied.not_settled.check, fails_all_the_same: true }] };
  assert.notEqual(partVerdict({ ...failing, walls: [{ ...failing.walls[0], lowest_strength_ratio: 0.8 }] }, map).lead, "Not known yet.", "a ply that fails all the same fails");

  const once: PartResult = { ...before, checks: [...before.checks, studied.one_mesh.check] };
  const peak = holeStress(once)!;
  assert.equal(peak.known, false);
  assert.equal(peak.estimate, null, "one mesh has no series");
  assert.match(peak.line, /past the 4\.266 that 64 elements round a hole are measured to read within 1 %/);
  for (const line of [known.line, unknown.line, peak.line, verdict.after, holds.heading ?? ""]) assert.deepEqual(bannedIn(line), [], line);
});

test("the displacement as the whole mesh is refined: one that settled adds nothing beside the answer; one that did not says the error left, rough where the meshes close slowly, or that it is not known, or not known to better than the part's corners where its joints moved it (ADR-0182 amendment 10)", () => {
  // The study's own checks on two parts of our own (written from part_settle.settle on fea/tests' parts): the 200 mm [0/90]2s plate
  // pinned under a pressure settles; the rib-less box clamped at its root and pushed up at a tip corner closes at order 0.45 and stops
  // at the ceiling of its 14-ply covers, and held at its joints as on its first mesh its finest moves by 0.68 %.
  const studied = JSON.parse(readFileSync("tests/fixtures/part-page/displacement-study.json", "utf8"));
  const map = mapOf(PANEL);
  const before = resultOf(PANEL);
  assert.equal(displacementSettle(before), null, "a result solved before the study says nothing of it");
  const withCheck = (check: PartResult["checks"][number]): PartResult => ({ ...before, checks: [...before.checks, check] });

  const plate = withCheck(studied.plate.check);
  assert.equal(studied.plate.check.name, DISPLACEMENT_CHECK);
  const settled = displacementSettle(plate)!;
  assert.deepEqual([settled.settled, settled.left, settled.corners, settled.note], [true, null, false, null]);
  assert.equal(studied.plate.check.corners.passed, true, "a plate has no joint to move it");
  assert.deepEqual(settled.meshes.map((m) => [m.size, m.elements]), [["4.4 mm", "2,116"], ["2.93 mm", "4,900"], ["1.96 mm", "10,816"]]);
  assert.match(settled.line, /^Refined whole, its elements 1\.5 times smaller at each step, until the displacement settled: the largest displacement read 5\.2072 mm, 5\.2096 mm, 5\.2115 mm with elements of 4\.4, 2\.93, 1\.96 mm, and the error left in the last is estimated at 0\.42 % of it, under the 0\.5 % taken as settled\.$/);
  assert.doesNotMatch(solvedLine(plate), /settled|not known/);

  const box = withCheck(studied.box.check);
  const joined = displacementSettle(box)!;
  assert.deepEqual([joined.settled, joined.left, joined.rough, joined.corners], [false, null, false, true]);
  assert.equal(joined.note, "The displacement is not known to better than how the part's corners are modelled.");
  assert.deepEqual(joined.meshes.map((m) => [m.rows, m.largest]), [["22", "1.1466 mm"], ["32", "1.1504 mm"], ["48", "1.1535 mm"]]);
  assert.match(joined.line, /^Refined whole: the largest displacement more than 15 mm from a point force read .* past the 0\.5 %: where walls meet, our shell's joint loosens as the elements shrink, .* not known to better than how the part's corners are modelled\.$/);
  assert.doesNotMatch(joined.line, /estimated|may remain/, "no error left is said where the joints moved it");
  assert.match(solvedLine(box), /; the displacement is not known to better than how the part's corners are modelled$/);
  assert.equal(resultWords(box, map).settle?.note, joined.note);
  assert.equal(partPlanAnswer("How far does the tip move?", box, map).more[0], joined.note);
  assert.equal(partVerdict(box, map).lead, partVerdict(before, map).lead, "the strength's verdict is the stress's, not the displacement's");

  // The same series where its joints had not moved it: the error left the study estimated, rough, or none it could estimate.
  const series = { ...studied.box.check, corners: undefined, left: studied.box.check.corners.left, rough: studied.box.check.corners.rough };
  const open = displacementSettle(withCheck(series))!;
  assert.deepEqual([open.settled, open.left, open.rough, open.corners], [false, "about 3.6 %", true, false]);
  assert.equal(open.note, "The displacement has not settled: about 3.6 % may remain, a rough estimate, since the meshes close on it slowly.");
  assert.match(solvedLine(withCheck(series)), /; the displacement has not settled: about 3\.6 % may remain$/);
  const unknown = displacementSettle(withCheck({ ...series, left: null }))!;
  assert.equal(unknown.note, "The displacement is not known from this mesh: the meshes refined did not settle on it.");
  assert.match(solvedLine(withCheck({ ...series, left: null })), /; the displacement is not known from this mesh$/);
  for (const line of [settled.line, joined.line, joined.note!, open.note!, unknown.note!]) assert.deepEqual(bannedIn(line), [], line);
  assert.equal(solveWords({ ...polls(WING)[0], state: "running", stage: "refine", stages_done: ["check", "mesh", "solve", "read"],
    stages: ["check", "mesh", "solve", "read", "settle", "refine", "twin"] }), "Refining the whole mesh until the answer settles (6 of 7)");
});

test("walls that curve tightly for their thickness: the displacement may read large, said beside the answer with the walls; a check that passed adds nothing (ADR-0182 amendment 12)", () => {
  // The check's own words on the twisted beams of fea/tests/test_facet_shell.py (part_shell.curved_walls_check): 0.32 thick, one wall
  // and two, past the 1 % mark at 3.2 %; 0.0032 thick, which passes.
  const curved = JSON.parse(readFileSync("tests/fixtures/part-page/curved-walls.json", "utf8"));
  const map = mapOf(PANEL);
  const before = resultOf(PANEL);
  assert.equal(curvedWalls(before), null, "a result solved before the check says nothing of it");
  const withCheck = (check: PartResult["checks"][number]): PartResult => ({ ...before, checks: [...before.checks, check] });

  assert.equal(curved.thin.name, CURVED_CHECK);
  assert.equal(curvedWalls(withCheck(curved.thin)), null);
  assert.equal(solvedLine(withCheck(curved.thin)), solvedLine(before));
  assert.equal(resultWords(withCheck(curved.thin), map).curved, null);

  const one = curvedWalls(withCheck(curved.thick))!;
  assert.deepEqual([one.rise, one.walls], ["about 3.2 %", ["W1"]]);
  assert.equal(one.note, "The displacement may read about 3.2 % large: W1 curves tightly for its thickness.");
  assert.match(one.line, /^W1 curves tightly for its thickness, .* about 3\.2 % larger than the part's: an estimate from the walls' curvature, which the second solver's check measures\.$/);
  assert.match(solvedLine(withCheck(curved.thick)), /; the displacement may read about 3\.2 % large where W1 curves tightly for its thickness$/);
  assert.equal(resultWords(withCheck(curved.thick), map).curved?.note, one.note);
  assert.equal(partPlanAnswer("How far does the tip move?", withCheck(curved.thick), map).more[0], one.note);
  assert.equal(partVerdict(withCheck(curved.thick), map).lead, partVerdict(before, map).lead, "the strength's verdict is the stress's, not the displacement's");

  const two = curvedWalls(withCheck(curved.two))!;
  assert.equal(two.note, "The displacement may read about 3.2 % large: W1 and W2 curve tightly for their thickness.");
  assert.match(solvedLine(withCheck(curved.two)), /; the displacement may read about 3\.2 % large where W1 and W2 curve tightly for their thickness$/);
  for (const line of [one.line, one.note, two.line, two.note]) assert.deepEqual(bannedIn(line), [], line);
});

test("a ratio read at a clamped edge says so; one beside a point where the stress has no single value is kept, said not known from this model, and the lowest elsewhere given (ADR-0182 amendment 14)", () => {
  // Our shell's own entries (tests/fixtures/part-page/held-edges.json): the product's example wing at 8.5 mm, its lower skin's lowest
  // where the front spar and the root rib meet its clamped root, and a square plate clamped all round, read at its clamped edge.
  const held = JSON.parse(readFileSync("tests/fixtures/part-page/held-edges.json", "utf8"));
  const map = mapOf(WING);
  const before = resultOf(WING);
  assert.equal(notKnown(before), null, "a result solved before the reading says nothing of it");
  const wing: PartResult = { ...before, walls: held.wing.walls };
  const said = notKnown(wing)!;
  assert.deepEqual(said.walls, ["W2", "W3", "W4"]);
  assert.equal(said.elsewhere?.id, "W1");
  assert.equal(said.line, "Where walls meet at a held edge, the lowest strength ratios of W2, W3 and W4 (17.2, 19.9, 29.2) are not known from this model: the stress "
    + "there has no finite value in it and keeps rising as the mesh is refined, so the real joint decides them.");
  const verdict = partVerdict(wing, map);
  assert.deepEqual([verdict.lead, verdict.value, verdict.tone], ["Not known from this model.", "17.2", "none"]);
  assert.equal(verdict.after, ", on W2 (Lower skin), where walls meet at a held edge: the stress there has no finite value. Away from it the lowest is 20.4, on W1 (Upper skin), ply 3 (0°), at a held edge.");
  const words = resultWords(wing, map);
  assert.equal(words.singular?.line, said.line);
  assert.deepEqual(words.walls.map((w) => [w.id, w.notKnown, w.where]).slice(0, 4),
    [["W2", true, ""], ["W3", true, ""], ["W1", false, "at the held edge"], ["W4", true, ""]]);
  assert.match(solvedLine(wing), /; the lowest strength ratio of W2, W3 and W4 is not known from this model, beside a point where the stress has no finite value; 7 walls are pushed and buckling was not checked$/);
  const asked = partPlanAnswer("Does it hold?", wing, map);
  assert.equal(asked.heading, "Not known from this model: the lowest strength ratio by maximum stress, 17.2, is on W2 (Lower skin), where walls meet at a held edge, where the stress has no finite value.");
  assert.equal(asked.more[0], said.line);
  for (const line of [said.line, verdict.after, asked.heading]) assert.deepEqual(bannedIn(line), [], line);

  const plate: PartResult = { ...before, walls: held.plate.walls };
  assert.equal(notKnown(plate), null);
  assert.equal(edgeRead(held.plate.walls[0]), "at the held edge");
  assert.equal(partVerdict(plate, mapOf(PANEL)).lead, "No ply fails."); // `before` is a wing whose loads push its walls (ADR-0202 amendment 5)
  const point = { ...held.plate.walls[0], at_held_edge: undefined, not_known: { is: "point force", walls: [] } };
  assert.match(notKnown({ ...before, walls: [point] })!.line, /^Beside a point force, the lowest strength ratio of W1 \(4\.94\) is not known from this model: .* so how the real load is spread decides it\.$/);
  for (const [is, place] of Object.entries(SINGULAR_PLACES)) assert.deepEqual(bannedIn(place.place), [], is);
});

test("a strength ratio read at a clamped edge or hole is said to be less certain on every answer that gives it, and no number or verdict changes (ADR-0182 amendment 21)", () => {
  const held = JSON.parse(readFileSync("tests/fixtures/part-page/held-edges.json", "utf8"));
  const before = resultOf(PANEL), map = mapOf(PANEL);
  const clamped: PartResult = { ...before, walls: held.plate.walls };
  const free: PartResult = { ...before, walls: [{ ...held.plate.walls[0], at_held_edge: undefined }] };
  assert.equal(atClamp(free), null, "a ratio read elsewhere says nothing of it");
  const said = atClamp(clamped)!;
  assert.deepEqual(said, { walls: ["W1"], line: "At a clamped edge or hole, the strength ratio of W1 (4.94) is less certain: the model holds the part perfectly rigidly there, "
    + "and how firmly the real support holds it changes the stress." });
  const words = resultWords(clamped, map);
  assert.equal(words.clamped?.line, said.line);
  assert.deepEqual([words.walls[0].clamped, words.walls[0].ratio, resultWords(free, map).walls[0].clamped], [true, "4.94", false]);
  // the verdict keeps its lead, its value and its tone, and its sentence says it beside the wall
  const clause = ", at a clamped edge or hole, where the strength is less certain";
  for (const ratio of [4.93798, 0.8]) {
    const at = (r: PartResult): PartResult => ({ ...r, walls: [{ ...r.walls[0], lowest_strength_ratio: ratio }] });
    const [a, b] = [partVerdict(at(clamped), map), partVerdict(at(free), map)];
    assert.deepEqual([a.lead, a.value, a.tone], [b.lead, b.value, b.tone]);
    assert.equal(a.after.replace(clause, ""), b.after);
    assert.ok(a.after.includes(clause), a.after);
  }
  assert.ok(solvedLine(clamped).includes(`${clause};`) && !solvedLine(free).includes(clause));
  for (const ask of ["Does it hold?", "Which wall has the lowest strength ratio?", "What load does it fail at?", "Where does it fail first?", "What is the margin of safety at a factor of safety of 1.5?"]) {
    const [a, b] = [partPlanAnswer(ask, clamped, map), partPlanAnswer(ask, free, map)];
    assert.equal(a.heading, b.heading, ask);
    assert.equal(a.more.filter((line) => line === said.line).length, 1, `${ask}: ${a.more.join(" | ")}`);
    assert.ok(!b.more.includes(said.line), ask);
  }
  // asked whether it can be trusted, its checks may all hold: the clamp is said before them
  const standing: PartStanding = { schema: "anisotropy.part-standing.v1", trusted: true, opening: "", checks: [{ name: "balance", verdict: "pass", says: "the reactions balance the loads", walls: [] }] };
  const trusted = partPlanAnswer("Can I trust this?", { ...clamped, standing }, map);
  assert.deepEqual([trusted.heading, trusted.more[0]], ["Yes: every check of its own that ran holds.", said.line]);
  // the example wing: a wall whose lowest is not known has the lowest away from that point said, where that is at the clamp
  const wing: PartResult = { ...resultOf(WING), walls: held.wing.walls };
  assert.deepEqual(atClamp(wing)?.walls, held.wing.walls.filter((w: PartResult["walls"][number]) => w.at_held_edge).map((w: PartResult["walls"][number]) => w.id));
  const away = { lowest_strength_ratio: 19.53, ply: 4, angle_degrees: 0, at_mm: [0, 20, 0], mode: "fibre tension", at_held_edge: true };
  const beside = { ...clamped, walls: [{ ...clamped.walls[0], at_held_edge: undefined, not_known: { is: "point force" as const, walls: [] }, away }] };
  assert.match(atClamp(beside)!.line, /of W1 \(19\.5\) is less certain/);
  assert.equal(resultWords(beside, map).walls[0].clamped, false, "the table's own number is the one not known");
  assert.deepEqual(bannedIn(said.line), []);
  assert.deepEqual(bannedIn(clause), []);
});

test("a ratio read at a hole's edge says so, and a part solved as one layer in its plane says its elements plainly (ADR-0169 amendment 5)", () => {
  const map = mapOf(PANEL);
  const before = resultOf(PANEL);
  assert.equal(resultWords(before, map).walls[0].where, "", "a result read before the hole's edge was read says nothing of it");
  const result: PartResult = { ...before, mesh: { ...before.mesh, element: "CPS8R" }, walls: [{ ...before.walls[0], at_hole_edge: "H1" }] };
  const words = resultWords(result, map);
  assert.equal(words.walls[0].where, "at the edge of hole H1");
  assert.match(words.basis, /^Maximum stress criterion, first ply to fail · [\d,]+ plane-stress elements, the laminate as one layer in its plane, of [\d.]+ mm · static, linear$/);
  const lowest = partPlanAnswer("Which wall has the lowest strength ratio?", result, map);
  assert.match(lowest.more[0], /, by maximum stress, read at the edge of hole H1\.$/);
  for (const line of [words.basis, words.walls[0].where, lowest.more[0]]) assert.deepEqual(bannedIn(line), [], line);
});

test("a wall solved as shells with plies at an angle says beside its holes and free edges each ply's stress can differ, and the verdict stands (ADR-0169 amendment 7)", () => {
  // The skin panel quasi-isotropic, clamped at both ends and pressed, so solved as shells: its answer from the solve itself
  // (fea/tests/part_library.py), its lowest ratio away from where the sentence speaks of.
  const pressed = JSON.parse(readFileSync("tests/fixtures/part-page/skin-panel-edge-plies.json", "utf8")).pressed;
  const map = mapOf(PANEL);
  const before = resultOf(PANEL);
  assert.equal(resultWords(before, map).edges, null, "a result solved before the sentence says nothing of it");
  const result: PartResult = { ...before, mesh: pressed.mesh, walls: pressed.walls, checks: pressed.checks, edge_plies: pressed.edge_plies };
  const words = resultWords(result, map);
  assert.equal(words.edges?.line, "W1 has plies at angles other than 0 and 90 degrees, and beside its holes and free edges each ply's stress "
    + "comes from a shell model that lets those plies move against each other through the thickness: it can differ from laminate theory by a tenth or more.");
  assert.deepEqual(words.edges?.walls, ["W1"]);
  assert.equal(partVerdict(result, map).lead, "Holds.", "it names no direction, so the verdict is left as it is");
  const lowest = partPlanAnswer("Which wall has the lowest strength ratio?", result, map);
  assert.equal(lowest.more[0], words.edges?.line, "said first, before the ratio");
  const holds = partPlanAnswer("Does it hold?", result, map);
  assert.match(holds.heading ?? "", /^Yes: the lowest strength ratio is 6\.74, on W1/);
  assert.equal(holds.more[0], words.edges?.line);
  assert.doesNotMatch(words.edges?.line ?? "", /\b(low|high|safe|unsafe|conservative)\b/i, "no direction");
  assert.deepEqual(bannedIn(words.edges?.line ?? ""), [], "no tool named");
});

test("the setup is listed read-only: each region's walls and layup, each support, each load, the criterion as checked", () => {
  const approval = planner("part-approve");
  const rows = setupRows(approval.setup as PartSetup, approval.check.check);
  assert.deepEqual(rows.regions.map((r) => [r.id, r.walls, r.layup, r.detail]), [
    ["R1", "W1 to W4", "IM7 / 8552 [45/−45/0/90]s", "8 plies, 1.463 mm"],
    ["R2", "W5 to W9", "IM7 / 8552 [45/−45/0/90]s", "8 plies, 1.463 mm"],
  ]);
  assert.deepEqual(setupRows(approval.setup as PartSetup, null).regions.map((r) => r.detail), ["8 plies", "8 plies"], "a thickness only as the check gives it");
  assert.deepEqual(rows.supports, [{ id: "S1", holds: "Clamped", on: "W1 E4, W2 E4, W3 E4, W4 E4" }]);
  assert.deepEqual(rows.loads, [{ id: "L1", is: "Pressure 0.5 kPa, pushing on side A", on: "W2" }]);
  const sine = { ...approval.setup, loads: [{ ...(approval.setup as PartSetup).loads[0], distribution: "sine" }] } as PartSetup;
  assert.deepEqual(setupRows(sine, null).loads, [{ id: "L1", is: "Pressure 0.5 kPa at the middle, falling as a double half-sine to nothing on the sides, pushing on side A", on: "W2" }]);
  const { pushes_on: _side, ...first } = (approval.setup as PartSetup).loads[0];
  const lift = { ...approval.setup, loads: [{ ...first, varies: [{ along: [0, 1, 0], points: [[0, 1], [500, 0]] }],
    acts: { along: [0, 0, 1], per: "projected area" } }] } as PartSetup; // a line along a direction, per projected area (ADR-0169 am. 12)
  assert.deepEqual(setupRows(lift, null).loads, [{ id: "L1", is: "Pressure 0.5 kPa, times its factor along (0, 1, 0), acting along (0, 0, 1) per projected area", on: "W2" }]);
  assert.deepEqual(setupRows({ ...approval.setup, supports: [{ id: "S1", on: [{ wall: "W1", edge: "E4" }], holds: "simply supported" }] } as PartSetup, null).supports,
    [{ id: "S1", holds: "Simply supported", on: "W1 E4" }], "a simple support is said as itself");
  // a support on a named piece of a hole, on a hole and on a place the page cannot read: said, never "undefined"
  const pinned = { ...approval.setup, pieces: [{ id: "C1", wall: "W1", hole: "H1" }],
    supports: [{ id: "S1", on: [{ piece: "C1" }, { piece: "C9" }, { wall: "W2", hole: "H2" }, {}], holds: "pinned" }] } as unknown as PartSetup;
  assert.equal(setupRows(pinned, null).supports[0].on, "C1 (W1 H1), C9, W2 H2, –");
  assert.equal(rows.criterion, "Maximum stress (none stated)");
  const panel = planner("part-approve-answered");
  assert.deepEqual(setupRows(panel.setup, panel.check.check).loads, [{ id: "L1", is: "Edge force (2,000, 0, 0) N", on: "W1 E2" }]);
  assert.equal(layupWords([{ angle_degrees: 0 }, { angle_degrees: 90 }, { angle_degrees: 45 }]), "[0/90/45]");
  // where a region's drawn surface lies in its stack, said only when not its middle (ADR-0169 amendment 15)
  assert.deepEqual([undefined, "middle", "side_a", "side_b", { from_side_a_mm: 1.5 }].map((at) => drawnWords(at as PartRegion["drawn_at"])),
    ["", "", ", drawn at side A's face", ", drawn at side B's face", ", drawn 1.5 mm in from side A"]);
  // a sandwich core layer by its thickness, and a stack mirrored about two core layers still written once (ADR-0169 amendment 14)
  assert.equal(layupWords([{ angle_degrees: 0 }, { angle_degrees: 0, core: "M1", thickness_mm: 10 }, { angle_degrees: 0 }]), "[0/core 10 mm/0]");
  assert.equal(layupWords([{ angle_degrees: 45 }, { angle_degrees: 0, core: "M1", thickness_mm: 5 }, { angle_degrees: 0, core: "M1", thickness_mm: 5 },
    { angle_degrees: 45 }]), "[45/core 5 mm]s");
  assert.equal(wallList(["W1"]), "W1");
  assert.equal(wallList(["W1", "W3"]), "W1 and W3");
  assert.equal(wallList(["W2", "W5", "W7"]), "W2, W5 and W7");
});

test("an approved plan lights the walls it lays up and loads and the edges it holds", () => {
  const plan = readPlanOutput(planner("part-approve").plan);
  const touched = planTouches(plan);
  assert.deepEqual([...touched.walls].sort(), ["W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8", "W9"]);
  assert.deepEqual([...touched.edges].sort(), ["W1:E4", "W2:E4", "W3:E4", "W4:E4"]);
  const panel = planTouches(readPlanOutput(planner("part-approve-answered").plan));
  assert.deepEqual([...panel.edges].sort(), ["W1:E2", "W1:E4"]);
});

test("a part's plan is projectless; its solve is the page's run, followed stage by stage and reported with its job as it starts and as it ends", () => {
  const proposed = readPlanOutput(planner("part-plan-answered"));
  assert.equal(proposed.kind, "part");
  assert.equal(proposed.project, null);
  assert.equal(waitingWords(proposed), "The changes and the setup's check run now: a moment. Stay on this page.");
  const plan = readPlanOutput(planner("part-approve-answered").plan);
  const run = polls(PANEL);
  const at = (solve: PartSolve | null, answers = {}) => kindViews(plan, { approved: true, check: null, answers, solve });
  assert.deepEqual(at(null).map((v) => `${v.tool} ${v.state}`), ["layup done", "hold done", "force done", "check done", "solve planned", "answer planned"]);
  const running = at(run[1]);
  assert.deepEqual([running[4].state, running[4].note], ["running", "Solving (3 of 4)"]);
  assert.deepEqual(kindReports("part", running, {}), [{ n: 5, state: "running", note: null }], "the start, with no line: the job names it");
  assert.equal(readyToAnswer(running, 6), false);
  const done = at(run.at(-1)!);
  assert.deepEqual([done[4].state, done[4].note], ["done", "Solved: lowest strength ratio 9.44 on W1, ply 7; largest displacement 0.0483 mm on W1"]);
  assert.equal(readyToAnswer(done, 6), true);
  assert.deepEqual(kindReports("part", done, { 5: "running" }).map((r) => [r.n, r.state]), [[5, "done"]]);
  const refused = at({ ...run[0], state: "failed", problem: "This part is past the 30,000 elements a solve here takes." });
  assert.deepEqual(refused.slice(4).map((v) => v.state), ["failed", "skipped"], "an answer after a refused solve is skipped");
  const never = kindViews(plan, { approved: true, check: null, answers: {}, solve: null, solveProblem: "Another solve is running." });
  assert.deepEqual([never[4].state, never[4].note], ["failed", "Another solve is running."]);
  // a wing's or a repair's plan, which names no solve to follow, is shown as before
  assert.equal(kindViews(plan, { approved: true, check: null, answers: {} })[4].state, "planned");
});

test("an answer step is given from the result, its numbers the result's, with what a strength ratio is not", () => {
  const map = mapOf(PANEL);
  const result = resultOf(PANEL);
  const lowest = partPlanAnswer("Which wall has the lowest strength ratio?", result, map);
  assert.equal(lowest.state, "done");
  assert.equal(lowest.heading, "W1 (Skin panel) has the lowest strength ratio, 9.44.");
  assert.equal(lowest.more[0], "W1 (Skin panel): 9.44, ply 7 at 90°, transverse tension, by maximum stress.");
  assert.match(lowest.note ?? "", /not the part's ultimate strength/);
  assert.equal(partPlanAnswer("Does it hold?", result, map).heading, "Yes: the lowest strength ratio is 9.44, on W1 (Skin panel).");
  assert.equal(partPlanAnswer("how far does the end move", result, map).heading, "The largest displacement is 0.0483 mm, on W1 (Skin panel) at (200, 40, 0) mm.");
  assert.match(partPlanAnswer("what are the reactions at the support", result, map).heading ?? "", /^S1: \(−2,000, /);
  const other = partPlanAnswer("what colour is it", result, map);
  assert.equal(other.state, "failed");
  assert.match(other.more[0], /^Ask which wall has the lowest strength ratio/);
});

test("a force at a point and the points read are listed with their walls and points, shown in the results and answered from them", () => {
  const map = mapOf(PANEL);
  const setup: PartSetup = { schema: "anisotropy.part-setup.v1", regions: [], supports: [],
    loads: [{ id: "L1", is: "point force", wall: "W1", at_mm: [200, 80, 0], force_N: [0, 0, 50] }],
    probes: [{ id: "P1", wall: "W1", at_mm: [200, 0, 0] }, { id: "P2", wall: "W1", at_mm: [100, 0, 0] }] };
  const rows = setupRows(setup, null);
  assert.deepEqual(rows.loads, [{ id: "L1", is: "Point force (0, 0, 50) N", on: "W1 at (200, 80, 0) mm" }]);
  assert.deepEqual(rows.probes, [{ id: "P1", on: "W1 at (200, 0, 0) mm" }, { id: "P2", on: "W1 at (100, 0, 0) mm" }]);
  assert.deepEqual(setupRows({ ...setup, probes: undefined }, null).probes, [], "a setup that reads no point");
  const plan = readPlanOutput({ ...planner("part-approve-answered").plan, steps: [
    { n: 1, role: "Setup", tool: "point_force", line: "A force", change: { action: "point force", wall: "W1", at_mm: [200, 80, 0], force_N: [0, 0, 50] } },
  ] });
  assert.deepEqual([...planTouches(plan).walls], ["W1"], "a point force lights its wall");

  const result: PartResult = { ...resultOf(PANEL), probes: [
    { id: "P1", name: "tip", wall: "W1", at_mm: [200, 0, 0], off_mm: 0, displacement_mm: [0.000012, -0.0004, 1.2345] },
    { id: "P2", name: null, wall: "W1", at_mm: [100, 0, 0], off_mm: 0, displacement_mm: [0, 0, 0.4321] }] };
  const words = resultWords(result, map);
  assert.deepEqual(words.probes, [{ id: "P1", where: "tip, W1 (Skin panel) at (200, 0, 0) mm", moved: "(0.000, 0.000, 1.235) mm" },
    { id: "P2", where: "W1 (Skin panel) at (100, 0, 0) mm", moved: "(0.0000, 0.0000, 0.4321) mm" }]);
  const both = partPlanAnswer("how far do the points move?", result, map);
  assert.equal(both.heading, "How far each point read moves, along x, y and z:");
  assert.deepEqual(both.more, ["P1, tip, W1 (Skin panel) at (200, 0, 0) mm: (0.000, 0.000, 1.235) mm along x, y and z.",
    "P2, W1 (Skin panel) at (100, 0, 0) mm: (0.0000, 0.0000, 0.4321) mm along x, y and z.",
    "The largest displacement is 0.0483 mm, on W1 (Skin panel) at (200, 40, 0) mm."]);
  const one = partPlanAnswer("what is the tip deflection", { ...result, probes: result.probes!.slice(0, 1) }, map);
  assert.equal(one.heading, "P1, tip, W1 (Skin panel) at (200, 0, 0) mm: (0.000, 0.000, 1.235) mm along x, y and z.");
  assert.deepEqual(one.more, ["The largest displacement is 0.0483 mm, on W1 (Skin panel) at (200, 40, 0) mm."]);
  for (const line of [...both.more, one.heading ?? ""]) assert.deepEqual(bannedIn(line), [], line);
});

test("a strip's bending stiffness is answered from its own deflection, and a part no one EI describes says so (ADR-0172 am. 20)", () => {
  const map = mapOf(PANEL);
  const strip: PartResult = { ...resultOf(PANEL), probes: [{ id: "P1", name: null, wall: "W1", at_mm: [200, 40, 0], off_mm: 0, displacement_mm: [0, 0, -2.5] }],
    implied_stiffness: { EI_N_mm2: 12_800_000, EI_N_m2: 12.8, deflection_mm: 2.5, at_mm: [200, 40, 0], probe: "P1", length_mm: 200, width_mm: 80,
      force_N: 12, moment_N_mm: 0, formula: "F L^3 / (3 delta)" } };
  for (const question of ["What EI does the tip deflection imply?", "what is its flexural rigidity", "work out the bending stiffness from the droop",
    "What bending stiffness EI does the deflection give?"]) {
    const read = partPlanAnswer(question, strip, map);
    assert.equal(read.state, "done");
    assert.equal(read.heading, "The deflection implies a bending stiffness EI of 1.280 × 10⁷ N·mm² (12.8 N·m²).");
    assert.equal(read.more[0], "EI = F L³ / (3 δ), with F = 12 N, L = 200 mm and δ = 2.5 mm at P1, (200, 40, 0) mm.");
    for (const line of [read.heading, ...read.more, read.note ?? ""]) assert.deepEqual(bannedIn(line), [], line);
  }
  const other = partPlanAnswer("what EI does it imply?", { ...strip, implied_stiffness: { ...strip.implied_stiffness!, formula: null, probe: null, force_N: 0, moment_N_mm: 400 } }, map);
  assert.equal(other.more[0], "From beam theory for these supports and loads, with M = 400 N·mm, L = 200 mm and δ = 2.5 mm at (200, 40, 0) mm.");
  const none = partPlanAnswer("what is its bending stiffness", resultOf(PANEL), map);
  assert.equal(none.state, "failed");
  assert.match(none.heading ?? "", /^No single bending stiffness EI/);
  assert.match(partPlanAnswer("what is the tip deflection", strip, map).heading ?? "", /^P1, /, "a deflection asked is still a deflection");
});

test("the stresses at a height through a point read are answered in the wall's directions, both plies on an interface (ADR-0198 am. 4)", () => {
  const map = mapOf(PANEL);
  const result: PartResult = { ...resultOf(PANEL), probes: [
    { id: "P1", name: null, wall: "W1", at_mm: [100, 40, 0], off_mm: 0, displacement_mm: [0, 0, 1.2],
      at_heights: [
        { asked: "0.5 of the thickness", height_mm: 0.7315, on_interface: false, transverse_shear_MPa: [0, 0],
          plies: [{ ply: 1, angle_degrees: 0, stress_MPa: [512.3, 4.1, 0.2], stress_wall_MPa: [512.3, 4.1, 0.2] }] },
        { asked: "0.25 of the thickness", height_mm: 0.36575, on_interface: true, transverse_shear_MPa: [1.234, 0.001],
          plies: [{ ply: 2, angle_degrees: 90, stress_MPa: [3.9, 20.5, -0.1], stress_wall_MPa: [20.5, 3.9, 0.1] },
            { ply: 3, angle_degrees: 0, stress_MPa: [256.1, 2.0, 0.1], stress_wall_MPa: [256.1, 2.0, 0.1] }] }] }] };
  const read = partPlanAnswer("what is sigma_x in the middle of the panel on the top face?", result, map);
  assert.equal(read.state, "done");
  assert.equal(read.heading, "The stresses at the heights asked, in the wall's 0 and 90 degree directions:");
  assert.deepEqual(read.more, [
    "P1 at (100, 40, 0) mm, 0.5 of the thickness (0.7315 mm from the middle), ply 1 (0°): σx 512.3, σy 4.1, τxy 0.2 MPa; τxz 0, τyz 0 MPa.",
    "P1 at (100, 40, 0) mm, 0.25 of the thickness (0.3658 mm from the middle), between plies 2 (90°) / 3 (0°): σx 20.5 / 256.1, σy 3.9 / 2, τxy 0.1 / 0.1 MPa; τxz 1.234, τyz 0.001 MPa."]);
  const largest = partPlanAnswer("what is the largest stress?", result, map);
  assert.notEqual(largest.heading, read.heading, "the largest stress is still the part's, not a point's");
});

test("how far each value can be trusted is answered from the mesh study, value by value, with what the model leaves out (ADR-0189 am. 2)", () => {
  const map = mapOf(PANEL);
  const number = (name: string, settled: boolean, says: string, small = false) => ({ name, where: null, unit: "", values: [1, 1, 1], settled,
    singular: false, left: settled ? 0.001 : 0.02, small, says });
  const result: PartResult = { ...resultOf(PANEL), mesh_study: {
    meshes: [{ element_size_mm: 2.8, elements: 2000 }, { element_size_mm: 1.867, elements: 4500 }, { element_size_mm: 1.244, elements: 10000 }],
    numbers: [number("lowest strength ratio", true, "The lowest strength ratio read 2.008, 2.003, 2.002 and has settled.")],
    read: [number("sigma_x of ply 1", false, "The sigma_x of ply 1 at P1 read 515.7, 507, 503.1 MPa and has not settled."),
      number("tau_yz", false, "The tau_yz at P1 read 0, 0, 0 MPa: small beside the others read there, so its change is not judged.", true)],
    model: [{ kind: "theory limit", says: "The transverse shear at a point is estimated from its element's shear forces." }],
    settled: false, says: "" } };
  const read = partPlanAnswer("how far can each of these numbers be trusted?", result, map);
  assert.equal(read.heading, "1 of the 2 values followed has settled over 3 meshes.");
  assert.deepEqual(read.more, ["The lowest strength ratio read 2.008, 2.003, 2.002 and has settled.",
    "The sigma_x of ply 1 at P1 read 515.7, 507, 503.1 MPa and has not settled.",
    "The tau_yz at P1 read 0, 0, 0 MPa: small beside the others read there, so its change is not judged.",
    "Model: The transverse shear at a point is estimated from its element's shear forces."]);
});

test("a part solved at listed thicknesses shows each case side by side, and its numbers above are the first case's (ADR-0171 am. 7)", () => {
  const numbers = (r: number, d: number, points: { name: string; where: string; unit: string; value: number }[] = []) => ({
    lowest_strength_ratio: r, wall: "W1", ply: 2, criterion: "max_stress", largest_displacement_mm: d, displaced_wall: "W1", points });
  const plain = resultOf(PANEL);
  assert.equal(casesWords(plain), null);
  const result: PartResult = { ...plain, cases: { what: "total_thickness", unit: "mm", walls: ["W1"], values: [1, 2],
    cases: [{ value: 1, numbers: numbers(1.5, 0.8, [{ name: "how far P1 moves", where: "P1 on W1", unit: "mm", value: 0.4 }]) },
      { value: 2, numbers: numbers(3.1, 0.1, [{ name: "how far P1 moves", where: "P1 on W1", unit: "mm", value: 0.05 }]) }] } };
  const words = casesWords(result);
  assert.equal(words?.heading, "Solved at 2 values of the total thickness of W1; the numbers above are the first case's (1 mm).");
  assert.deepEqual(words?.rows.map((r) => [r.value, r.ratio, r.displacement]), [["1 mm", "1.5 on W1, ply 2", "0.8 mm"], ["2 mm", "3.1 on W1, ply 2", "0.1 mm"]]);
  assert.deepEqual(words?.rows[1].points, ["How far P1 moves, P1 on W1: 0.05 mm"]);
  assert.match(solvedLine(result), /^Solved 2 cases; the first, at 1 mm: /);
  assert.equal(resultWords(result, mapOf(PANEL)).cases?.rows.length, 2);
});

test("a vector is shown to the place of its largest component's fourth figure, so a solver's residue reads 0", () => {
  assert.equal(vectorShown([1.499, 1.271e-6, -422.7]), "1.5, 0.0, −422.7");
  assert.equal(vectorShown([-422700, 1914, -1499]), "−422,700, 1,900, −1,500");
  assert.equal(vectorShown([0, -50, -100]), "0.0, −50.0, −100.0");
  assert.equal(vectorShown([0.00123, 0, 0]), "0.001230, 0.000000, 0.000000");
  assert.equal(vectorShown([0, 0, 0]), "0, 0, 0", "all zero: each as it is");
  assert.equal(vectorShown([-1e-9, 2, 0]), "0.000, 2.000, 0.000", "never a minus zero");
});

test("a ply material the setup states is named in the layup and listed with its constants, and a result with no ratio says why", () => {
  const map = mapOf(PANEL);
  const setup: PartSetup = { schema: "anisotropy.part-setup.v1", supports: [], loads: [],
    materials: [{ id: "M1", name: "our tape", E1_MPa: 150000, E2_MPa: 9000, G12_MPa: 5000, nu12: 0.3 }],
    regions: [{ id: "R1", walls: ["W1"], plies: [0, 90, 90, 0].map((a) => ({ material: "M1", angle_degrees: a, thickness_mm: 0.15 })) }] };
  const rows = setupRows(setup, null);
  assert.equal(rows.regions[0].layup, "our tape [0/90]s");
  assert.deepEqual(rows.materials, [{ id: "M1", name: "our tape", constants: "E1 150,000 MPa, E2 9,000 MPa, G12 5,000 MPa, nu12 0.3; no strengths, so no strength ratio" }]);
  const sheared = setupRows({ ...setup, materials: [{ ...setup.materials![0], G13_MPa: 5000, G23_MPa: 3000 }] }, null);
  assert.equal(sheared.materials[0].constants, "E1 150,000 MPa, E2 9,000 MPa, G12 5,000 MPa, nu12 0.3, G13 5,000 MPa, G23 3,000 MPa; "
    + "no strengths, so no strength ratio", "the transverse shear moduli when stated (ADR-0168 amendment 3)");
  assert.deepEqual(setupRows({ ...setup, materials: undefined }, null).materials, [], "a setup of library materials alone");
  const result: PartResult = { ...resultOf(PANEL), walls: resultOf(PANEL).walls.map((w) => ({ ...w, lowest_strength_ratio: null, ply: null })),
    strength_ratios_missing: "M1 states no strengths, so its plies have no strength ratio" };
  const verdict = partVerdict(result, map);
  assert.equal(verdict.text, "No wall has a strength ratio in this result. M1 states no strengths, so its plies have no strength ratio.");
  assert.deepEqual(bannedIn(verdict.text), []);
});

// A standing as the part job writes it (fea part_standing, ADR-0186 amendment 1): each check's verdict, in the order it is said.
const standing = (trusted: boolean, verdicts: Record<string, [string, string, string[]?]>): PartStanding => ({
  schema: "anisotropy.part-standing.v1", trusted, opening: "...", situations: [],
  checks: Object.entries(verdicts).map(([name, [verdict, says, walls]]) => ({ name, verdict: verdict as PartStandingCheck["verdict"], says, walls: walls ?? [] })),
});
const SOUND = {
  balance: ["pass", "the supports' reactions balance the loads in force and in moment"],
  held: ["pass", "the supports hold the part against every rigid motion"],
  "mesh at small features": ["pass", "at 2.8 mm every hole has the elements round it"],
  "second solver": ["not run", "the part has a hole, and its answer comes from the solver that would check it"],
  "singular point": ["pass", "no wall's lowest strength ratio lies at a point force, the end of a held edge or a joint at an angle"],
  linear: ["pass", "the largest displacement, 0.0483 mm on W1, is small enough for a linear answer"],
  shell: ["pass", "every wall is at least 10 times as wide as its laminate is thick"],
  "hand value": ["not run", "no hand value is worked for a part of any shape yet"],
} satisfies Record<string, [string, string, string[]?]>;

test("a result's own checks open what is said of it: a trusted one says what holds, one they stand against is not known yet (ADR-0186 amendment 1)", () => {
  const map = mapOf(PANEL);
  const before = resultOf(PANEL);
  assert.equal(standingOf(before), null, "a result made before the standing is read as it was");
  assert.equal(standingWords(before), null);
  assert.equal(standingOf({ ...before, standing: { trusted: "yes", checks: [] } as unknown as PartStanding }), null, "one the page cannot read is left out");
  const trusted: PartResult = { ...before, standing: standing(true, SOUND) };
  const said = standingWords(trusted)!;
  assert.deepEqual(said.against, []);
  assert.equal(said.held, "Checked and holding: balance, held, mesh at small features, singular point, linear and shell.");
  assert.equal(said.notChecked, "Not checked: second solver and hand value.");
  assert.equal(partVerdict(trusted, map).lead, "Holds.");
  const holds = partPlanAnswer("Does it hold?", trusted, map);
  assert.equal(holds.heading, "Yes: the lowest strength ratio is 9.44, on W1 (Skin panel).");
  assert.equal(holds.more[0], said.held, "what its checks found, before the ratio");
  const trust = partPlanAnswer("can I trust this result?", trusted, map);
  assert.equal(trust.heading, "Yes: every check of its own that ran holds.");
  assert.deepEqual(trust.more, [said.held, said.notChecked]);

  const sharp: PartResult = { ...before, standing: standing(false, { ...SOUND, "singular point": ["warn",
    "W1's lowest strength ratio lies at the point force L2: a stress there can rise each time the mesh is refined, so the value may be the mesh's, not the part's", ["W1"]] }) };
  const against = standingWords(sharp)!;
  assert.deepEqual(against.alerts, against.against, "a check the panel says nowhere else is its own alert");
  const verdict = partVerdict(sharp, map);
  assert.equal(verdict.tone, "none");
  assert.equal(`${verdict.lead} ${verdict.text}${verdict.value}${verdict.after}`,
    "Not known yet. Lowest strength ratio 9.44, on W1 (Skin panel), but one of its own checks stands against trusting it: W1's lowest strength ratio lies at the point force L2: a stress there can rise each time the mesh is refined, so the value may be the mesh's, not the part's.");
  assert.equal(partVerdict({ ...sharp, walls: [{ ...sharp.walls[0], lowest_strength_ratio: 0.5 }] }, map).tone, "past", "below 1 a ply fails all the same");
  const answer = partPlanAnswer("Is it safe?", sharp, map);
  assert.equal(answer.heading, "Not known yet: the lowest strength ratio is 9.44, on W1 (Skin panel), but its own checks do not stand behind it yet.");
  assert.equal(answer.more[0], against.against[0], "what stands against it first");
  assert.equal(partPlanAnswer("how sure is this answer?", sharp, map).heading, "Not yet: one of its own checks stands against it.");
  for (const line of [verdict.after, answer.heading ?? "", ...against.against]) assert.deepEqual(bannedIn(line), [], line);

  const twinDiffers: PartResult = { ...before, standing: standing(false, { ...SOUND, "second solver": ["warn", "a second solver differs on some values: treat this answer with care", ["W1"]] }) };
  assert.deepEqual(standingWords(twinDiffers)!.alerts, [], "the second solver has its own line in the panel");
});

test("a support says how it holds: clamped and pinned as named, an edge held in some freedoms by them, a symmetry plane by its normal (ADR-0193)", () => {
  assert.equal(holdWords({ holds: "clamped" }), "Clamped");
  assert.equal(holdWords({ holds: "pinned" }), "Pinned");
  assert.equal(holdWords({ holds: "held", freedoms: ["z"] }), "Held in z");
  assert.equal(holdWords({ holds: "symmetry", normal: "x" }), "Symmetry plane, normal x");
  assert.equal(holdWords({ holds: "symmetry", freedoms: ["x", "ry", "rz"] }), "Symmetry plane, held in x, ry, rz"); // as the result names it
  assert.equal(holdWords({ holds: "held", freedoms: ["z"], moves_mm: [0, 0, -2] }), "Held in z, moved (0, 0, −2) mm"); // ADR-0193 am. 2
});

test("an acceleration of the part's own mass is listed by its acceleration, as the setup states it (ADR-0193 amendment 1)", () => {
  const setup: PartSetup = { schema: "anisotropy.part-setup.v1", regions: [], supports: [],
    loads: [{ id: "L1", is: "acceleration", on: ["W1"], acceleration_m_s2: [0, 0, -9.81] }] };
  assert.deepEqual(setupRows(setup, null).loads, [{ id: "L1", is: "Acceleration (0, 0, −9.81) m/s²", on: "W1" }]);
  const bent: PartSetup = { ...setup, loads: [{ id: "L2", is: "edge moment", on: [{ wall: "W1", edge: "E2" }], moment_N_mm: [0, 600, 0] }] };
  assert.deepEqual(setupRows(bent, null).loads, [{ id: "L2", is: "Edge moment (0, 600, 0) N·mm", on: "W1 E2" }]); // ADR-0193 am. 3
});

test("the four result questions are answered from the result: where it fails first, by which criterion, at what load, and the largest stress said honestly (ADR-0172 amendment 8)", () => {
  const map = mapOf(WING);
  const result = resultOf(WING);
  // where: never Yes or No, the wall, the ply, its angle, the mode, the criterion and the point the result gives, marked on the part
  const where = partPlanAnswer("where does it fail first and in which ply?", result, map);
  assert.equal(where.heading, "W2 (Lower skin) fails first: ply 4 (90°)");
  assert.equal(where.more[0], "Strength ratio 16.9. Transverse tension by maximum stress, at (110.8, 1.76, −15.46) mm; marked on the part.");
  assert.deepEqual(where.mark, { wall: "W2", at_mm: result.walls.find((w) => w.id === "W2")!.at_mm });
  assert.equal(partPlanAnswer("which ply fails first?", result, map).heading, where.heading);
  assert.equal(partPlanAnswer("whats the weakest spot", result, map).heading, where.heading);
  // the criterion and its value there
  const criterion = partPlanAnswer("which failure criterion governs and what is its value there?", result, map);
  assert.equal(criterion.heading, "Maximum stress: strength ratio 16.9, on W2");
  assert.match(criterion.more[0], /^W2 \(Lower skin\), ply 4 \(90°\): transverse tension by maximum stress, at \(110\.8/);
  // a criterion the result is not by: Tsai-Wu needs f12*, which a setup cannot state; another is asked by solving again
  const wu = partPlanAnswer("what is the tsai wu there?", result, map);
  assert.equal(wu.heading, "Not by Tsai-Wu: this result is by maximum stress");
  assert.match(wu.more[0], /f12\*/);
  assert.match(partPlanAnswer("what does tsai-hill give?", result, map).more[0], /ask to solve it by Tsai-Hill/);
  // the load it fails at: the ratio on every applied load; no margin of safety without a factor of safety
  const load = partPlanAnswer("what is the margin and what load fails it?", result, map);
  assert.equal(load.heading, "First ply failure at 16.9 × every applied load");
  assert.ok(load.more.includes("No margin of safety is worked out here: no factor of safety is stated."));
  assert.equal(partPlanAnswer("at what load does it fail", result, map).heading, load.heading);
  // the largest stress is not kept in a part's result: said so, with where a ply's stress is nearest its strength
  const stress = partPlanAnswer("where is the max stress and how big is it?", result, map);
  assert.equal(stress.state, "failed");
  assert.equal(stress.heading, "The largest stress is not in this result yet");
  assert.match(stress.more[0], /nearest its strength on W2 \(Lower skin\), ply 4 \(90°\): strength ratio 16\.9/);
  // a question of yes or no keeps its verdict, and the ratio's own question its heading
  // asked whether it fails, a ratio above 1 is No (ADR-0172 amendment 12: it was Yes, read as the answer to whether it holds)
  // and on a wing whose loads push its walls it is not known until its buckling is checked (ADR-0202 amendment 5); no ply fails either way
  assert.equal(partPlanAnswer("does it fail?", result, map).heading, "Not known yet: no ply fails, but buckling was not checked");
  assert.equal(partPlanAnswer("does any ply fail?", result, map).heading, "No: the lowest strength ratio is 16.9, on W2 (Lower skin).");
  assert.match(partPlanAnswer("which wall has the lowest strength ratio?", result, map).heading ?? "", /has the lowest strength ratio, 16\.9\.$/);
  for (const a of [where, criterion, wu, load, stress]) {
    assert.ok((a.heading ?? "").length <= 60, a.heading ?? "");
    for (const line of [a.heading ?? "", ...a.more]) assert.deepEqual(bannedIn(line), [], line);
  }
});

test("where it fails first is marked on the part once solved, with its words beside the mark (ADR-0172 amendment 8)", () => {
  const map = mapOf(WING);
  const result = resultOf(WING);
  const spot = partSpot(result);
  assert.deepEqual(spot?.at, result.walls.find((w) => w.id === "W2")!.at_mm);
  assert.equal(spot?.words, "Fails first: W2, ply 4 (90°), ratio 16.9");
  assert.equal(partSpot({ ...result, walls: result.walls.map((w) => ({ ...w, lowest_strength_ratio: null })) }), null, "no ratio, no mark");
  assert.equal(partSpot({ ...result, walls: result.walls.map((w) => ({ ...w, at_mm: null })) }), null, "no point, no mark");
});

// Each wall's largest ply stresses and the loads at first ply failure (ADR-0172 amendment 9, read from ADR-0198 amendment 3's fields): the
// example parts solved again with them (product-wing-stresses, skin-panel-stresses), and a result made before them still answered.
const WING_STRESSES = recorded("product-wing-stresses");
const PANEL_STRESSES = recorded("skin-panel-stresses");

test("the largest stress is the part's largest along the fibres, with its wall, ply and place, and the others beside it", () => {
  const said = partPlanAnswer("where is the max stress and how big is it?", resultOf(PANEL_STRESSES), mapOf(PANEL_STRESSES));
  assert.equal(said.heading, "188.5 MPa along the fibres, in tension, on W1");
  assert.equal(said.more[0], "W1 (Skin panel), ply 1 (0°), at the edge of hole H2; marked on the part.");
  assert.ok(said.more.includes("Along the fibres, in compression: 44.1 MPa, W1 (Skin panel), ply 2 (90°), at the edge of hole H2."));
  assert.ok(said.more.includes("In-plane shear: −11.87 MPa, W1 (Skin panel), ply 1 (0°), at the edge of hole H2."));
  assert.deepEqual(said.mark, { wall: "W1", at_mm: [150.077901, 47.999621, 0.54864] });
  // asked as von Mises, it says what a ply is judged by
  assert.ok(partPlanAnswer("what is the max von mises stress?", resultOf(PANEL_STRESSES), mapOf(PANEL_STRESSES)).more.some((l) => l.startsWith("Von Mises is not a failure measure")));
});

test("a largest fibre stress the same in tension and in compression, as a bent laminate's two faces have it, is said once with both places", () => {
  // the panel's own result with its compression peak made the size of its tension peak, on the other face (ADR-0172 amendment 14)
  const result = resultOf(PANEL_STRESSES);
  const bent = { ...result, walls: result.walls.map((w) => w.largest_stress?.sigma1_tension && w.largest_stress.sigma1_compression ? {
    ...w, largest_stress: { ...w.largest_stress, sigma1_compression: { ...w.largest_stress.sigma1_compression, MPa: -w.largest_stress.sigma1_tension.MPa, ply: 8 } } } : w) };
  const said = partPlanAnswer("what is the peak stress near the hole?", bent, mapOf(PANEL_STRESSES));
  assert.equal(said.heading, "188.5 MPa along the fibres, the same in tension and in compression, on W1");
  assert.equal(said.more[0], "In tension: W1 (Skin panel), ply 1 (0°), at the edge of hole H2; marked on the part.");
  assert.equal(said.more[1], "In compression: W1 (Skin panel), ply 8 (90°), at the edge of hole H2.");
  assert.ok(!said.more.some((l) => l.startsWith("Along the fibres")), "the fibre stress is not said again under the heading");
  assert.deepEqual(said.mark, { wall: "W1", at_mm: [150.077901, 47.999621, 0.54864] });
  // a compression peak a little smaller is the next line, as before
  const near = { ...result, walls: result.walls.map((w) => w.largest_stress?.sigma1_tension && w.largest_stress.sigma1_compression ? {
    ...w, largest_stress: { ...w.largest_stress, sigma1_compression: { ...w.largest_stress.sigma1_compression, MPa: -0.99 * w.largest_stress.sigma1_tension.MPa } } } : w) };
  assert.equal(partPlanAnswer("what is the peak stress near the hole?", near, mapOf(PANEL_STRESSES)).heading, "188.5 MPa along the fibres, in tension, on W1");
});

test("a largest stress at a singular place is said not to be known from this model, at its place, with the mesh's value and what to do", () => {
  const said = partPlanAnswer("where is the max stress and how big is it?", resultOf(WING_STRESSES), mapOf(WING_STRESSES));
  assert.equal(said.heading, "At the joint where W1 meets W5: not known from this model");
  assert.match(said.more[0], /^The largest fibre stress lies there\. This mesh gives 81 MPa in compression, W1 \(Upper skin\), ply 3 \(0°\), .* the number grows as the mesh is refined\.$/);
  assert.equal(said.more[1], "Read a probe a short distance off, or give the real radius or bearing area.");
  assert.ok(said.more.filter((l) => l.endsWith("not known from this model (the mesh's value).")).length >= 1);
});

test("the load at first ply failure is the solve's, in the load's own kind; at a singular place it is said to be the mesh's", () => {
  const panel = partPlanAnswer("at what load does the first ply fail?", resultOf(PANEL_STRESSES), mapOf(PANEL_STRESSES));
  assert.equal(panel.heading, "First ply failure at 12,140 N along +x on L1");
  assert.ok(panel.more.includes("12,140 N along +x on L1: 6.07 × the load stated."));
  const wing = partPlanAnswer("what is the margin and what load fails it?", resultOf(WING_STRESSES), mapOf(WING_STRESSES));
  assert.equal(wing.heading, "Not known: first ply fails at the joint where W2 meets W3");
  assert.ok(wing.more.includes("This mesh gives 8.625 kPa on L1, 17.3 × the load stated."));
  assert.ok(wing.more.includes("No margin of safety is worked out here: no factor of safety is stated."));
  // a result made before the solve kept them is answered as before
  assert.equal(partPlanAnswer("what is the margin and what load fails it?", resultOf(WING), mapOf(WING)).heading, "First ply failure at 16.9 × every applied load");
  assert.equal(partPlanAnswer("where is the max stress?", resultOf(WING), mapOf(WING)).heading, "The largest stress is not in this result yet");
});

test("where it fails first gives the three stresses of the face there, and the largest fibre stress is marked apart when it lies elsewhere", () => {
  const said = partPlanAnswer("where does it fail first?", resultOf(PANEL_STRESSES), mapOf(PANEL_STRESSES));
  assert.ok(said.more.includes("Its stresses there: −2.95 MPa along the fibres, 10.55 MPa across them and 0.9565 MPa in-plane shear."));
  const wing = partPlanAnswer("where does it fail first?", resultOf(WING_STRESSES), mapOf(WING_STRESSES));
  assert.ok(wing.more.some((l) => /^Its stresses there: .*: the mesh's values, as it lies at the joint where W2 meets W3, where a ply's stress has no finite value in this model\.$/.test(l)));
  assert.deepEqual(partPeakSpot(resultOf(WING_STRESSES)), { wall: "W1", at: [171.628489, 1.742768, 32.004101], words: "Largest fibre stress: not known here, W1, ply 3 (0°)" });
  assert.equal(partPeakSpot(resultOf(PANEL_STRESSES)), null, "within one element of where it fails first: one mark stands for both");
  assert.equal(partPeakSpot(resultOf(WING)), null, "a result made before the solve kept it");
  // Tsai-Wu now says where f12* goes
  assert.match(partPlanAnswer("what is the tsai-wu there?", resultOf(WING_STRESSES), mapOf(WING_STRESSES)).more[0], /ask to solve it by Tsai-Wu with the f12\* you take/);
});

// A buckling solve's answer (ADR-0171 amendment 11): made up here on the recorded panel's static answer, since every number is only
// shown (a load at buckling is the load as applied times the solve's own factor). Not a recorded solve.
const bucklingOn = (result: PartResult, lowest: number | null): PartResult => ({ ...result, analysis: "buckling",
  buckling: { lowest_factor: lowest, reversed_lowest_factor: lowest === null ? 2.5 : null,
    modes: lowest === null ? [] : [
      { mode: 1, factor: lowest, moves_most: { wall: "W1", at_mm: [100, 40, 0], how: "across the wall" } },
      { mode: 2, factor: lowest * 2.6, moves_most: { wall: "W1", at_mm: [50, 40, 0], how: "across the wall" } }] } });

test("a buckling solve's answer gives its lowest factor, where it moves most and each load at it, and says what it leaves out", () => {
  const map = mapOf(PANEL), base = resultOf(PANEL);
  const words = resultWords(bucklingOn(base, 3.2), map);
  assert.ok(words.buckling);
  assert.match(words.buckling.lowest, /^3\.2, mode 1 moving most across the wall, on W1.* at \(100, 40, 0\) mm$/);
  assert.equal(words.buckling.modes.length, 2);
  assert.match(words.basis, /static, linear, then linear buckling$/);
  const answer = partPlanAnswer("At what load does it buckle?", bucklingOn(base, 3.2), map);
  assert.equal(answer.state, "done");
  assert.equal(answer.heading, "The loads times 3.2 buckle the part");
  const loaded = base.loads.filter((l) => l.force_N.some((v) => v !== 0));
  assert.ok(loaded.length > 0);
  assert.ok(answer.more.some((line) => line.startsWith(`${loaded[0].id} at buckling: (${vectorShown(loaded[0].force_N.map((v) => v * 3.2))}) N`)));
  assert.deepEqual(answer.mark, { wall: "W1", at_mm: [100, 40, 0] });
  assert.match(answer.note ?? "", /a real part can buckle at a lower load/);
  const below = partPlanAnswer("does the panel buckle?", bucklingOn(base, 0.62), map);
  assert.equal(below.heading, "Yes: the loads stated buckle the part, at 0.62 of their size");
  const none = partPlanAnswer("what is the buckling factor?", bucklingOn(base, null), map);
  // kept from before the search was made sure of (ADR-0202 amendment 6): never worded as a proof
  assert.match(none.heading ?? "", /^None was found among the factors searched, which is not proof/);
  const sure = bucklingOn(base, null);
  sure.buckling = { ...sure.buckling!, searched_to_factor: 1000 };
  assert.equal(partPlanAnswer("what is the buckling factor?", sure, map).heading,
    "None: the loads as stated pull more than they press, and no factor up to 1,000 on them buckles the part");
  assert.ok(none.more.includes("With every load reversed, the lowest factor is 2.5."));
  sure.buckling = { ...sure.buckling!, searched_to_factor: 0.4 }; // none found, on a mesh that could not show one (amendment 7)
  assert.match(partPlanAnswer("what is the buckling factor?", sure, map).heading ?? "", /^Not known: this mesh is too coarse/);
  const statics = partPlanAnswer("what is the buckling load?", base, map);
  assert.equal(statics.state, "failed");
  assert.equal(statics.heading, "Buckling was not checked: this result is the static answer to the loads");
  assert.equal(resultWords(base, map).buckling, null);
});

test("a buckling load asked with no size is the factor times the plan's reference load, in the unit asked (ADR-0171 amendment 16)", () => {
  const map = mapOf(PANEL), base = resultOf(PANEL);
  const steps = [{ change: { action: "force", reference: { value: 1, unit: "lbf/in", per_length: true } } }, { change: null }];
  assert.deepEqual(referenceLoad(steps), { value: 1, unit: "lbf/in", per_length: true });
  const answer = partPlanAnswer("What running load buckles it?", bucklingOn(base, 1234.5), map, steps);
  assert.equal(answer.heading, "The running load that buckles it: 1,235 lbf/in (216.2 N/mm)");
  assert.match(answer.more[0], /^Lowest buckling factor 1,235, .* on a reference load of 1 lbf\/in: the load that buckles the part is the factor times it\.$/);
  const force = partPlanAnswer("what load buckles it?", bucklingOn(base, 3.2), map, [{ change: { reference: { value: 1, unit: "kN", per_length: false } } }]);
  assert.equal(force.heading, "The load that buckles it: 3.2 kN (3,200 N)");
  assert.equal(partPlanAnswer("what load buckles it?", bucklingOn(base, 3.2), map, []).heading, "The loads times 3.2 buckle the part");
});

test("a buckling solve is compared with the page's setup without its analysis, so its result is not called stale", () => {
  const setup: PartSetup = { schema: "anisotropy.part-setup.v1", regions: [], supports: [], loads: [] };
  assert.equal(solvedAs({ ...setup, analysis: "buckling", modes: 4 }), solvedAs(setup));
  assert.notEqual(solvedAs({ ...setup, analysis: "frequencies", modes: 6 }), solvedAs(setup));
});

test("a part plan's buckling step is read with its analysis, and no other step carries one", () => {
  const raw = planner("part-approve").plan;
  const steps = raw.steps.map((s: Record<string, unknown>) => (s.tool === "solve" ? { ...s, analysis: "buckling" } : { ...s, analysis: "buckling" }));
  const plan = readPlanOutput({ ...raw, steps });
  assert.equal(plan.steps.find((s) => s.tool === "solve")?.analysis, "buckling");
  assert.ok(plan.steps.filter((s) => s.tool !== "solve").every((s) => s.analysis === undefined));
});

test("a ratio asked by a criterion's name is the ratio, and a stated factor of safety gives the margin and the verdict at it (ADR-0172 amendment 12)", () => {
  const map = mapOf(WING);
  const result = resultOf(WING); // its lowest strength ratio is 16.9 by maximum stress, on W2
  // "by maximum stress" names the criterion: the answer is the ratio and names it, not the largest stress
  assert.equal(partPlanAnswer("What is the lowest strength ratio by maximum stress?", result, map).heading,
    "W2 (Lower skin) has the lowest strength ratio, 16.9.");
  assert.equal(partPlanAnswer("lowest strength ratio using the max stress criterion", result, map).heading, "Maximum stress: strength ratio 16.9, on W2");
  assert.equal(partPlanAnswer("what is the maximum stress?", result, map).heading, "The largest stress is not in this result yet"); // a stress still is
  // a least ratio or a factor of safety asked: Yes or No against it, with the margin of safety, ratio / factor - 1
  const least = partPlanAnswer("Is the lowest strength ratio by maximum stress at least 1.5?", result, map);
  assert.equal(least.heading, "Yes: the lowest strength ratio, 16.9, is at least 1.5");
  assert.equal(least.more[0], "Margin of safety at a factor of safety of 1.5: 16.9 / 1.5 - 1 = 10.3, by maximum stress.");
  assert.match(partPlanAnswer("is the lowest ratio at least 20?", result, map).heading ?? "", /^No: the lowest strength ratio, 16\.9, is below 20$/);
  // asked whether a ply fails, at a stated factor of safety: No above it, Yes below it, with the margin
  const fails = partPlanAnswer("Does any ply fail by maximum stress with a factor of safety of 1.5?", result, map);
  assert.equal(fails.heading, "No: no ply fails at a factor of safety of 1.5");
  assert.equal(fails.more[0], "Margin of safety at a factor of safety of 1.5: 16.9 / 1.5 - 1 = 10.3, by maximum stress.");
  const high = partPlanAnswer("does any ply fail with a safety factor of 20?", result, map);
  assert.equal(high.heading, "Yes: a ply fails at a factor of safety of 20");
  assert.match(high.more[0], /= −0\.154, by maximum stress: negative/);
  assert.match(partPlanAnswer("does it hold with FoS = 20?", result, map).heading ?? "", /^No: it does not hold at a factor of safety of 20$/);
  // the load answer gives the margin at the factor stated, and says none is worked out only where none is stated
  assert.ok(partPlanAnswer("what is the margin of safety with a factor of safety of 1.5?", result, map).more
    .includes("Margin of safety at a factor of safety of 1.5: 16.9 / 1.5 - 1 = 10.3, by maximum stress."));
  assert.ok(partPlanAnswer("what is the margin?", result, map).more.includes("No margin of safety is worked out here: no factor of safety is stated."));
});

test("a criterion named before the ratio it judges is the criterion, and a level asked to be reached is a verdict (ADR-0171 amendment 19)", () => {
  const map = mapOf(WING), result = resultOf(WING); // its lowest strength ratio is 16.9 by maximum stress, on W2
  const reach = partPlanAnswer("Does the lowest maximum-stress strength ratio reach the factor of safety of 1.5?", result, map);
  assert.equal(reach.heading, "Yes: no ply fails at a factor of safety of 1.5"); // its plies alone: buckling is said beside it
  assert.ok(reach.more.some((line) => line.includes("whether the part buckles before these loads are reached was not checked")));
  assert.equal(reach.more[0], "Margin of safety at a factor of safety of 1.5: 16.9 / 1.5 - 1 = 10.3, by maximum stress.");
  assert.match(partPlanAnswer("does the max stress strength ratio meet a safety factor of 20?", result, map).heading ?? "",
    /^No: it does not hold at a factor of safety of 20$/);
  assert.equal(partPlanAnswer("What is the lowest maximum-stress strength ratio?", result, map).heading, "W2 (Lower skin) has the lowest strength ratio, 16.9.");
  assert.equal(partPlanAnswer("what is the maximum stress?", result, map).heading, "The largest stress is not in this result yet"); // a stress still is
});

test("a part pulled from both ends by one reference pull at each is answered with the pull on each, never as a factor on every load (ADR-0172 amendment 15)", () => {
  const map = mapOf(PANEL_STRESSES), base = resultOf(PANEL_STRESSES);
  const failure = base.first_ply_failure!;
  const both = { ...base, first_ply_failure: { ...failure, ratio: 71800,
    loads: [{ id: "L1", is: "edge force", force_N: [-71800, 0, 0] }, { id: "L2", is: "edge force", force_N: [71800, 0, 0] }] } } as PartResult;
  const pull = { change: { action: "force", reference: { value: 1, unit: "N", per_length: false } } };
  assert.deepEqual(referenceLoad([pull, pull]), { value: 1, unit: "N", per_length: false, count: 2 });
  const said = partPlanAnswer("At what total pull does the first ply fail?", both, map, [pull, pull]);
  assert.equal(said.heading, "The load at which the first ply fails: 71,800 N on each of its 2 loads");
  assert.match(said.more[0], /^Strength ratio 71,800 by .* on a reference load of 1 N on each of 2 loads: the load at which the first ply fails is the ratio times it\.$/);
  // references that differ are not one: the answer stays the factor on every load
  const other = { change: { action: "force", reference: { value: 1, unit: "kN", per_length: false } } };
  assert.equal(referenceLoad([pull, other]), null);
  assert.equal(partPlanAnswer("At what total pull does the first ply fail?", both, map, [pull, other]).heading,
    "First ply failure at 71,800 × every applied load");
});

test("on a reference load the stresses at the failing ply are said to be that load's, an interactive mode is said in words, and a part's one wall with no name is said so (ADR-0172 amendment 16)", () => {
  const base = resultOf(PANEL_STRESSES), named = mapOf(PANEL_STRESSES);
  const map = { ...named, walls: named.walls.map((w) => ({ ...w, name: null })) } as typeof named;
  const pull = { change: { action: "force", reference: { value: 1, unit: "N", per_length: false } } };
  const said = partPlanAnswer("Where does it fail first?", base, map, [pull, pull]);
  assert.equal(said.heading, "W1 (the part's one wall) fails first: ply 2 (90°)");
  assert.ok(said.more.some((l) => /^Its stresses there under the reference load of 1 N on each of 2 loads \(the strength ratio times them at failure\): −2\.95 MPa along the fibres/.test(l)), said.more.join("\n"));
  const plain = partPlanAnswer("Where does it fail first?", base, named);
  assert.ok(plain.more.some((l) => /^Its stresses there: −2\.95 MPa along the fibres/.test(l)), "with no reference load the stresses are the loads' own");
  const interactive = { ...base, walls: base.walls.map((w) => ({ ...w, mode: "interactive" })) } as PartResult;
  assert.match(partPlanAnswer("Where does it fail first?", interactive, named).more.join("\n"),
    /Its stresses acting together \(an interactive criterion, no one stress alone\) by /);
});

test("a load at failure asked in a pull's words is the load answer, on a reference load in the unit asked (ADR-0171 amendment 19)", () => {
  const result = resultOf(PANEL_STRESSES), map = mapOf(PANEL_STRESSES); // first ply failure at 6.07 x the load stated, (12,140, 0, 0) N
  const pull = partPlanAnswer("At what total pull does the first ply fail?", result, map);
  assert.equal(pull.heading, "First ply failure at 12,140 N along +x on L1");
  const lbf = [{ change: { action: "force", reference: { value: 1, unit: "lbf", per_length: false } } }];
  const found = partPlanAnswer("At what total pull does the first ply fail?", result, map, lbf);
  assert.equal(found.heading, "The load at which the first ply fails: 6.071 lbf (27.01 N)");
  assert.match(found.more[0], /^Strength ratio 6\.071 by .* on a reference load of 1 lbf: the load at which the first ply fails is the ratio times it\.$/);
  const psi = [{ change: { action: "pressure", reference: { value: 1, unit: "psi", per_length: false } } }];
  assert.match(partPlanAnswer("what pressure can it take?", result, map, psi).heading ?? "", /^The pressure at which the first ply fails: 6.071 psi \(41.8\d kPa\)$/);
});

test("a droop or a sink is a displacement asked; a lowest ratio beside a point force leads with not known and gives the wall's own lowest away from it; on a reference load every answer gives the ratio to the load's four figures (ADR-0172 amendment 17)", () => {
  const result = resultOf(PANEL_STRESSES), named = mapOf(PANEL_STRESSES);
  for (const q of ["How far does the free end droop?", "how much does that corner droop?", "How far does the middle sink?"]) {
    const answer = partPlanAnswer(q, result, named);
    assert.equal(answer.state, "done", q);
    assert.match(answer.heading ?? "", /^The largest displacement is /, q);
  }
  // one wall, its lowest beside a point force, and its own lowest away from it, as our shell reads it (ADR-0182 amendment 20)
  const map = { ...named, walls: named.walls.map((w) => ({ ...w, name: null })) } as typeof named;
  const wall = { ...result.walls[0], lowest_strength_ratio: 16.5, not_known: { is: "point force" as const, walls: [] },
    away: { lowest_strength_ratio: 19.53, ply: 4, angle_degrees: 0, at_mm: [0, 20, 0], mode: "fibre tension", at_held_edge: true } };
  const beside: PartResult = { ...result, walls: [wall] };
  const asked = partPlanAnswer("What is the lowest strength ratio?", beside, map);
  assert.equal(asked.heading, "Not known from this model: the lowest strength ratio by maximum stress, 16.5, is on W1 (the part's one wall), beside a point force, where the stress has no finite value.");
  assert.ok(asked.more.includes("Away from it the lowest is 19.5, on W1 (the part's one wall), ply 4 (0°), at a held edge."), asked.more.join("\n"));
  assert.match(partVerdict(beside, map).after, /Away from it the lowest is 19\.5, on W1 \(the part's one wall\), ply 4 \(0°\), at a held edge\.$/);
  const known: PartResult = { ...result, walls: [{ ...wall, not_known: null, away: null }] };
  assert.equal(partPlanAnswer("What is the lowest strength ratio?", known, map).heading, "W1 (the part's one wall) has the lowest strength ratio, 16.5.");
  // on a reference load the ratio is the load in its unit: given to four figures in every answer, as the load is
  const pull = { change: { action: "force", reference: { value: 1, unit: "N", per_length: false } } };
  const where = partPlanAnswer("Which ply fails first?", result, named, [pull]);
  assert.ok(where.more.some((l) => /^Strength ratio 6\.071\b/.test(l)), where.more.join("\n"));
  assert.ok(!partPlanAnswer("Which ply fails first?", result, named).more.some((l) => /^Strength ratio 6\.071\b/.test(l)), "with no reference, three figures");
  // the load answer says its basis in one plain line, and a stress that is the solver's residue beside the others reads 0
  const load = partPlanAnswer("At what total pull does the first ply fail?", result, named, [pull]);
  assert.ok(load.more.includes("From the whole part solved, static and linear: the first ply to fail is ply 2 (90°) of W1 (Skin panel), by maximum stress."), load.more.join("\n"));
  const residue = { ...result, walls: result.walls.map((w) => ({ ...w, lowest_face: w.lowest_face && { ...w.lowest_face, stress_MPa: [-0.00358, 7.922e-4, 7.5e-15] } })) } as PartResult;
  assert.ok(partPlanAnswer("Which ply fails first?", residue, named).more.some((l) => /: −0\.00358 MPa along the fibres, 0\.0007922 MPa across them and 0 MPa in-plane shear\.$/.test(l)));
});

test("whether a part holds is judged at the load, the multiple or the factor of safety the question names, and not at a load it cannot be compared with (ADR-0172 amendment 18)", () => {
  const result = resultOf(PANEL_STRESSES)!, skin = mapOf(PANEL_STRESSES);
  const say = (question: string, steps?: Parameters<typeof partPlanAnswer>[3], of = result) => partPlanAnswer(question, of, skin, steps)!;
  // 2 kN stated, the first ply fails at 6.07 × it
  for (const [text, opens] of [["Does it hold?", "Yes: the lowest strength ratio is 6.07"], ["Does it hold at 2 kN?", "Yes: the lowest strength ratio is 6.07"], ["Does it hold at 20 kN?", "No: a ply fails at 20 kN;"], ["does it fail at 20 kN?", "Yes: a ply fails at 20 kN;"],
    ["Does it hold at 10,000 N?", "Yes: no ply fails at 10,000 N;"], ["Does it fail at ten times the load?", "Yes: a ply fails at 10 × the load;"], ["does it hold at a factor of safety of 1.5?", "Yes: it holds at a factor of safety of 1.5"],
    ["Does it hold at 5 kPa?", "Not compared at 5 kPa: "], ["does it hold 50 mm from the root?", "Yes: the lowest"]] as const) {
    assert.ok(say(text).heading!.startsWith(opens), `${text}: ${say(text).heading}`);
  }
  assert.equal(say("Does it hold at 20 kN?").more[0], "20 kN is 10 × the load stated.");
  // a running load is compared with the one the plan's step quotes
  const pulled = [{ change: { load: {} }, quote: "pull the end with 40 N/mm" }];
  assert.ok(say("Does it hold at 40 N/mm?", pulled).heading!.startsWith("Yes: the lowest"));
  assert.ok(say("Does it hold at 400 N/mm?", pulled).heading!.startsWith("No: a ply fails at 400 N/mm;"));
  // one of two loads at another size is no multiple of both; both together at twice their size are
  const two = { ...result, first_ply_failure: { ...result.first_ply_failure!, loads: [...result.first_ply_failure!.loads, { id: "L2", is: "pressure", pressure_kPa: 6.07124 }] } } as PartResult;
  assert.ok(say("Does it hold at 20 kN?", undefined, two).heading!.startsWith("Not compared at 20 kN: "));
  assert.ok(say("Does it hold at ten times the loads?", undefined, two).heading!.startsWith("No: a ply fails at 10 × the load;"));
});

test("a part whose loads push a wall is never said to hold while its buckling was not checked", () => {
  const map = mapOf(PANEL), before = resultOf(PANEL);
  const says = "W1 is pushed by the loads, and whether the part buckles before these loads are reached was not checked: a thin part can buckle at far less than this answer, so ask for the load it buckles at";
  const walls = before.walls.map((w) => ({ ...w, lowest_strength_ratio: 4.94, not_known: undefined }));
  const plain: PartResult = { ...before, walls, checks: before.checks.filter((c) => c.name.includes("equilibrium")) };
  const pushed: PartResult = { ...plain, checks: [...plain.checks, { name: "buckling", passed: false, run: false, walls: ["W1"], says }],
    standing: { schema: "anisotropy.part-standing.v1", trusted: true, opening: "", checks: [{ name: "buckling", verdict: "warn", says, walls: ["W1"] }] } };
  assert.equal(partVerdict(plain, map).lead, "Holds.");
  const verdict = partVerdict(pushed, map);
  assert.deepEqual([verdict.lead, verdict.value, verdict.tone], ["No ply fails.", "4.94", "none"]);
  assert.match(verdict.after, /\. The loads push W1, and whether the part buckles was not checked\.$/);
  assert.match(solvedLine(pushed), /; W1 is pushed and buckling was not checked$/);
  assert.equal(resultWords(plain, map).unbuckled, null);
  assert.deepEqual(standingWords(pushed)?.alerts, [`${says}.`]);
  const held = partPlanAnswer("Does it hold?", pushed, map);
  assert.equal(held.heading, "Not known yet: no ply fails, but buckling was not checked");
  assert.ok(held.more[0].startsWith("The lowest strength ratio is 4.94"), held.more[0]);
  assert.match(partPlanAnswer("Does it hold?", plain, map).heading ?? "", /^Yes: /);
  assert.ok(partPlanAnswer("At what load does it fail?", pushed, map).more.includes(`${says}.`));
  // a ply that fails at the loads stated is still said: buckling could only make it worse
  const fails = { ...pushed, walls: walls.map((w) => ({ ...w, lowest_strength_ratio: 0.8 })) };
  assert.equal(partVerdict(fails, map).lead, "A ply fails.");
  for (const line of [verdict.after, held.heading ?? "", solvedLine(pushed), says]) assert.deepEqual(bannedIn(line), [], line);
});

test("a part that buckles before its plies fail is answered with that load first, and one that does not is said to be checked", () => {
  const map = mapOf(PANEL), before = resultOf(PANEL);
  const walls = before.walls.map((w) => ({ ...w, lowest_strength_ratio: 4.94, not_known: undefined }));
  const plain: PartResult = { ...before, walls, first_ply_failure: undefined, checks: before.checks.filter((c) => c.name.includes("equilibrium")) };
  const beside = (factor: number | null, more: object): PartResult => ({ ...plain, checks: [...plain.checks, { name: "buckling", passed: false, run: true, walls: ["W1"],
    factor, strength: 4.94, first: false, searched_to: null, case: null, says: "the part buckles there", ...more }] });
  const say = (question: string, result: PartResult) => partPlanAnswer(question, result, map);
  const first = beside(2.1, { first: true }), under = beside(0.158, { first: true });
  const verdict = partVerdict(first, map), past = partVerdict(under, map);
  assert.deepEqual([verdict.lead, verdict.value, verdict.tone], ["Buckles first.", "2.1", "none"]);
  assert.deepEqual([past.lead, past.value, past.tone], ["It buckles.", "0.158", "past"]);
  assert.match(solvedLine(first), /; it buckles first, at 2\.1 × the loads stated$/);
  assert.equal(say("What load does it fail at?", first).heading, "It buckles first, at 2.1 × every applied load");
  assert.ok(say("What load does it fail at?", first).more.includes("First ply failure at 4.94 × every applied load."));
  assert.equal(say("Where does it fail first?", first).heading, "It buckles before any ply fails, moving most on W1");
  assert.equal(say("Will it buckle?", first).heading, "It buckles at 2.1 × the loads stated, before its first ply fails");
  assert.equal(say("Will it buckle?", under).heading, "Yes: it buckles at 0.158 × the loads stated");
  assert.equal(say("Does it hold?", under).heading, "No: it buckles at 0.158 × the loads stated");
  assert.match(say("Does it hold?", first).heading ?? "", /^Yes: /);
  assert.equal(say("Does it hold with a factor of safety of 3?", first).heading, "No: it buckles at 2.1 × the loads stated, under a factor of safety of 3");
  assert.match(say("Does any ply fail?", under).heading ?? "", /^No: /); // asked of its plies, they are answered, the buckling beside them
  assert.ok(say("Does any ply fail?", under).more.includes("The part buckles there."));
  // found past the plies' load and shown to hold on coarser meshes, or none at all: checked, and nothing doubted
  const after = beside(6.15, { passed: true }), none = beside(null, { passed: true, searched_to: 49.4, walls: [] });
  for (const result of [after, none]) assert.equal(partVerdict(result, map).lead, "Holds.");
  assert.equal(say("Will it buckle?", none).heading, "No: no factor up to 49.4 on the loads stated buckles the part");
  assert.equal(solvedLine(after), solvedLine(plain));
  // found past it on one mesh alone: not known
  const unsure = beside(5.0, {});
  assert.equal(say("Does it hold?", unsure).heading, "Not known yet: no ply fails, but whether it buckles first is not known");
  assert.match(solvedLine(unsure), /; whether it buckles first is not known$/);
  assert.match(partVerdict(unsure, map).after, /Whether the part buckles before that is not known from this mesh\.$/);
  // a ply that fails sooner than the part buckles still leads
  const sooner = { ...beside(0.9, {}), walls: walls.map((w) => ({ ...w, lowest_strength_ratio: 0.65 })) };
  assert.equal(partVerdict(sooner, map).lead, "A ply fails.");
  // a factor its meshes do not settle is the most it can be, and holds nothing under it; one settled holds up to the error left in it
  const most = beside(2.1, { first: true, settled: false, left: null }), close = beside(2.1, { first: true, settled: true, left: 0.04 });
  assert.equal(say("What load does it fail at?", most).heading, "It buckles first, at no more than 2.1 × every applied load");
  assert.equal(say("Will it buckle?", most).heading, "It buckles at no more than 2.1 × the loads stated, before its first ply fails");
  assert.match(solvedLine(most), /; it buckles first, at no more than 2\.1 × the loads stated$/);
  assert.equal(partVerdict(most, map).text, "The part buckles at no more than ");
  assert.equal(say("Does it hold with a factor of safety of 1.5?", most).heading, "Not known yet: it buckles at no more than 2.1 × the loads stated, and a finer mesh can bring that lower");
  assert.equal(say("Does it hold with a factor of safety of 3?", most).heading, "No: it buckles at no more than 2.1 × the loads stated, under a factor of safety of 3");
  const wide = beside(2.1, { first: true, settled: false, left: 0.3 }); // not settled, with its error known: it holds under what that leaves
  assert.match(say("Does it hold?", wide).heading ?? "", /^Yes: /);
  assert.match(say("Does it hold with a factor of safety of 1.5?", wide).heading ?? "", /^Not known yet: it buckles at no more than 2\.1/);
  assert.equal(say("Does it hold?", close).heading, say("Does it hold?", plain).heading);
  assert.equal(say("Does it hold with a factor of safety of 1.5?", close).heading, "Yes: it holds at a factor of safety of 1.5");
  assert.equal(say("Does it hold with a factor of safety of 2.05?", close).heading, "Not known yet: it buckles at about 2.1 × the loads stated, and a finer mesh can bring that lower");
  // none found on a mesh too coarse for the waves it could buckle in
  const coarse = beside(null, { settled: false, searched_to: 0.4, walls: [] });
  assert.equal(say("Will it buckle?", coarse).heading, "Not known: this check could not show whether the part buckles");
  assert.equal(say("Does it hold?", coarse).heading, "Not known yet: no ply fails, but whether it buckles first is not known");
  // one load case fails the plies far sooner than another buckles the part: the plies lead, and the buckling is said beside them
  const other = { ...beside(1.75, { passed: true, settled: true, case: "LC2", strength: 0.373, strength_case: "LC1", case_first: true }), walls: walls.map((w) => ({ ...w, lowest_strength_ratio: 0.373 })) };
  assert.equal(partVerdict(other, map).lead, "A ply fails.");
  assert.doesNotMatch(solvedLine(other), /buckles/);
  assert.equal(say("What load does it fail at?", other).heading, "First ply failure at 0.373 × every applied load");
  assert.match(say("Does it hold?", other).heading ?? "", /^No: the lowest strength ratio is 0\.373/);
  assert.match(say("Where does it fail first?", other).heading ?? "", /fails first: ply/);
  assert.equal(say("Will it buckle?", other).heading, "It buckles at 1.75 × load case LC2");
  assert.ok(say("Does it hold?", other).more.includes("The part buckles there."));
  for (const line of [verdict.after, past.after, solvedLine(first), solvedLine(unsure), say("Will it buckle?", under).heading ?? ""]) assert.deepEqual(bannedIn(line), [], line);
});
