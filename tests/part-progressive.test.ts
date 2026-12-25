import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readPartRead, readPlanOutput, type PartMap, type PartResult, type PartSetup } from "../lib/studio-api";
import { partPlanAnswer, partVerdict, resultWords, solvedAs, standingWords } from "../lib/part-page";
import { forceShown, moveShown, progressiveWords, stiffnessShown, unitsAsked } from "../lib/part-progressive";
import { bannedIn } from "../lib/studio-copy";

// A part followed to failure on the part's page (ADR-0171 amendment 31): the two pulls of a made-up strip the fea package answers today
// (tests/fixtures/part-page/pulled-strip.json, written and held to the solve by fea/tests/test_part_progressive.py), with clamped grips
// (not settled) and free to narrow (settled). Every number said is the solve's own, or the solve's times a unit's exact size.
const PULLED = JSON.parse(readFileSync("tests/fixtures/part-page/pulled-strip.json", "utf8"));
const map = ((): PartMap => { const r = readPartRead({ state: "read", map: PULLED.read.map }); assert.equal(r.state, "read"); return (r as { map: PartMap }).map; })();
const clamped = PULLED.clamped.result as PartResult, free = PULLED.free.result as PartResult;
const INCHES = { force: "lbf", length: "in" };

test("a pull's answer leads with the largest force and the first ply failure, then the stiffness, the order of failure and the curve", () => {
  const words = progressiveWords(free);
  assert.ok(words && words.pulled && words.settled && words.unsettled === null);
  const pulled = free.progressive!.moved![0];
  assert.equal(words.largest, `${forceShown(pulled.largest_force_n)} at a move of ${moveShown(pulled.at_move_mm)}`);
  assert.equal(words.first, `${forceShown(pulled.first_failure!.force_n)} at a move of ${moveShown(pulled.first_failure!.move_mm)}`);
  assert.equal(words.stiffness, stiffnessShown(pulled.start_stiffness_n_per_mm!));
  assert.equal(words.order, "matrix tension in the 90° plies, then fibre tension in the 0° plies");
  assert.deepEqual(words.curve, pulled.curve);
  assert.equal(words.stages.filter((s) => s.peak).length, 1);
  assert.equal(words.plies.length, 8, "every ply of [0/90]2s failed in some mode");
  assert.ok(words.plies.every((p) => p.modes.length >= 1 && p.modes.some((m) => m.fibre) === (p.angle === "0")));
  assert.equal(words.meshes.length, 3);
  assert.match(words.energies[0], /^im7-8552: fibre tension 81\.5, .* kJ\/m², from Camanho/);
  const answer = partPlanAnswer("What is the peak load and when does the first damage begin?", free, map);
  assert.equal(answer.state, "done");
  assert.equal(answer.heading, `Largest force on S3 ${words.largest}`);
  assert.equal(answer.more[0], `First ply failure: ${words.first}.`);
  assert.equal(answer.more[1], `The part starts at a stiffness of ${words.stiffness}.`);
  assert.equal(answer.more[2], `Order of failure: ${words.order}.`);
  assert.match(answer.more.at(-1) ?? "", /^The curve of S3's force against its move, its stages and each ply's failures are in the details\.$/);
  assert.match(answer.note ?? "", /softens by its fracture energy.*no delamination between plies/);
  assert.match(resultWords(free, map).basis, /static, linear, then followed to failure by the crack band$/);
  assert.deepEqual(partVerdict(free, map), { lead: "Followed to failure.", text: "Largest force on S3 ", value: forceShown(pulled.largest_force_n),
    after: ` at a move of ${moveShown(pulled.at_move_mm)}. First ply failure at ${words.first}.`, tone: "none" });
  for (const line of [answer.heading ?? "", ...answer.more, answer.note ?? ""]) assert.deepEqual(bannedIn(line), [], line);
});

test("a largest force that has not settled is never said as settled: the heading, the card and the lines under it say so and why", () => {
  const words = progressiveWords(clamped);
  assert.ok(words && !words.settled);
  assert.match(words.unsettled ?? "", /has not settled: the largest force read .* within 0\.14 % of one another.*free to narrow/);
  const answer = partPlanAnswer("what is the ultimate load?", clamped, map);
  assert.match(answer.heading ?? "", /^Largest force on S3 .* N at a move of .* mm, on this mesh: not settled$/);
  assert.ok(answer.more.includes(words.unsettled!));
  const verdict = partVerdict(clamped, map);
  assert.equal(verdict.lead, "Not settled yet.");
  assert.match(verdict.after, /Not settled on 3 meshes\.$/);
  // the standing's own alert of the ultimate load is the card's line already: said once
  const alerts = standingWords(clamped)?.alerts ?? [];
  assert.ok(alerts.every((line) => !line.includes("largest force")));
  // past the largest force a move can be smaller than the one before: the order is the solve's, not the moves'
  assert.equal(words.order, "matrix tension in the 90° plies, then fibre tension in the 0° plies, then matrix tension in the 0° plies");
});

test("a pull written in inches is also said in pounds and inches, by the units' exact sizes", () => {
  const pulled = free.progressive!.moved![0];
  assert.equal(forceShown(4448.2216152605, INCHES), "4,448 N (1,000 lbf)");
  assert.equal(moveShown(2.54, INCHES), "2.54 mm (0.1 in)");
  assert.equal(stiffnessShown(175.126835, INCHES), "175.1 N/mm (1,000 lbf/in)");
  const words = progressiveWords(free, INCHES)!;
  assert.ok(words.largest.includes(` (${(pulled.largest_force_n / 4.4482216152605).toPrecision(4).replace(/^(\d)(\d{3})$/, "$1,$2")} lbf)`), words.largest);
  assert.match(words.stiffness ?? "", / N\/mm \([\d,.]+ lbf\/in\)$/);
  // the plan's own step carries the units; a later question that names pounds or inches is answered in them too
  const steps = [{ change: null, progressive: { setup: { analysis: "progressive" }, shown_in: INCHES } }];
  assert.match(partPlanAnswer("solve it", free, map, steps).heading ?? "", /lbf\) at a move of .* in\)$/);
  assert.match(partPlanAnswer("what is the peak load in lbf?", free, map).heading ?? "", /lbf\)/);
  assert.doesNotMatch(partPlanAnswer("what is the peak load?", free, map).heading ?? "", /lbf/);
  assert.deepEqual(unitsAsked("how many pounds does it carry"), INCHES);
  assert.equal(unitsAsked("how many newtons does it carry in the end"), null);
});

test("a question on the stiffness, the first failure or the order leads with that; any other is the static answer's", () => {
  const words = progressiveWords(free)!;
  assert.equal(partPlanAnswer("what is the initial stiffness?", free, map).heading, `The part starts at a stiffness of ${words.stiffness}`);
  assert.equal(partPlanAnswer("when does first damage begin?", free, map).heading, `First ply failure: ${words.first}`);
  const order = partPlanAnswer("in what order do the plies fail?", clamped, map);
  assert.equal(order.heading, `Order of failure: ${progressiveWords(clamped)!.order}`);
  assert.ok(order.more.some((line) => /^Matrix tension begins in the 90 degree plies: .* N at a move of .* mm, before the largest force\.$/.test(line)));
  assert.match(partPlanAnswer("what is the largest displacement?", free, map).heading ?? "", /^The largest displacement is 4 mm/);
  assert.match(partPlanAnswer("what is the bending stiffness?", free, map).heading ?? "", /^(?!The part starts)/);
});

test("a result of the loads alone has no progressive words, and a progressive solve's own keys do not make the setup stale", () => {
  const { progressive: _p, analysis: _a, ...statics } = free;
  assert.equal(progressiveWords(statics as PartResult), null);
  assert.equal(resultWords(statics as PartResult, map).progressive, null);
  const setup = PULLED.free.setup as PartSetup;
  const { analysis: _an, law: _law, ...page } = setup as Record<string, unknown>;
  assert.equal(solvedAs(setup), solvedAs(page as PartSetup));
  assert.equal(solvedAs({ ...setup, fracture_energies: [{ material: "im7-8552", fibre_tension_kj_m2: 80 }] }), solvedAs(page as PartSetup));
  assert.notEqual(solvedAs({ ...setup, supports: [] }), solvedAs(page as PartSetup));
});

test("a plan's progressive step is read with its setup keys and units, and a step that is not one carries none", () => {
  const plan = (step: Record<string, unknown>) => readPlanOutput({ id: "p1", kind: "part", project: null, ask: "pull it to failure", state: "proposed",
    steps: [{ n: 1, tool: "solve", line: "Follow it to failure", ...step }], done: [], base: null, question: null, unread: [], reason: null, writer: "model",
    model: null, job: null, version: null, requests_left: null, created_at: "2026-12-25T00:00:00Z", approved_at: null }).steps[0];
  const follows = { setup: { analysis: "progressive", law: "crack band" }, shown_in: INCHES };
  assert.deepEqual(plan({ analysis: "progressive", progressive: follows }).progressive, follows);
  assert.equal(plan({ analysis: "progressive", progressive: follows }).analysis, "progressive");
  assert.deepEqual(plan({ analysis: "progressive", progressive: { setup: { analysis: "progressive" }, shown_in: "inches" } }).progressive?.shown_in, null);
  assert.equal(plan({ analysis: "progressive" }).analysis, undefined, "no setup keys: not a progressive step the page can solve");
  assert.equal(plan({ analysis: "buckling" }).progressive, undefined);
});
