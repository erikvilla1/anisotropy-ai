import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readPartRead, readPlanOutput, type PartDrawing, type PartMap, type PartResult, type PartSetup } from "../lib/studio-api";
import { partPlanAnswer, partVerdict, resultWords, solvedAs, solvedLine, standingWords } from "../lib/part-page";
import { forceShown, moveShown, progressiveAnswer, progressiveWords, pullGraph, pullNear, pullStacks, stiffnessShown, unitsAsked } from "../lib/part-progressive";
import { partMarks } from "../lib/part-links";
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
  assert.match(words.unsettled ?? "", /may read high, by about 70 % on one plate checked and maybe more on others.*has not settled: the largest force read .* within 0\.29 % of one another.*free to narrow/);
  const answer = partPlanAnswer("what is the ultimate load?", clamped, map);
  assert.match(answer.heading ?? "", /^Largest force on S2 .* N at a move of .* mm, on this mesh: not settled$/);
  assert.ok(answer.more.includes(words.unsettled!));
  const verdict = partVerdict(clamped, map);
  assert.equal(verdict.lead, "Not settled yet.");
  assert.match(verdict.after, /Not settled on 3 meshes\. It may read high, as the break starts at one place\.$/);
  // the plan's solve step says the same in one line
  assert.equal(solvedLine(clamped), `Followed to failure: largest force on S2 ${words.largest}; first ply failure at ${words.first}; the largest force has not settled and may read high`);
  assert.equal(solvedLine(free), `Followed to failure: largest force on S3 ${progressiveWords(free)!.largest}; first ply failure at ${progressiveWords(free)!.first}`);
  // the standing's own alert of the ultimate load is the card's line already: said once
  const alerts = standingWords(clamped)?.alerts ?? [];
  assert.ok(alerts.every((line) => !line.includes("largest force")));
  // past the largest force a move can be smaller than the one before: the order is the solve's, not the moves'
  assert.equal(words.order, "matrix tension in the 90° plies, then fibre tension in the 0° plies, then matrix tension in the 0° plies");
});

test("an answer kept from before it said where its break starts is never shown as settled where the break began in part of the part", () => {
  const before = (from: PartResult, elements?: number): PartResult => {
    const kept = structuredClone(from);
    delete kept.progressive!.break_starts_at_one_place;
    kept.progressive!.ultimate_settled = true;
    kept.progressive!.says = "The largest force had settled.";
    if (elements) for (const e of kept.progressive!.events) e.elements = elements;
    return kept;
  };
  const uneven = progressiveWords(before(free, 3))!, even = progressiveWords(before(free, free.mesh.elements))!;
  assert.ok(!uneven.settled && uneven.high && /may read high, by about 70 %/.test(uneven.unsettled ?? "") && !uneven.says.includes("had settled"));
  assert.ok(even.settled && even.high === null && even.unsettled === null);
  const holed = before(free, free.mesh.elements);
  holed.checks = [...holed.checks, { name: "stress at holes", passed: true, says: "" }];
  assert.ok(!progressiveWords(holed)!.settled, "a part with a hole");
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

test("a pull's curve is drawn from the solve's own points: up to the largest force, past it, and each stage numbered where it is reached", () => {
  const words = progressiveWords(clamped)!, pulled = clamped.progressive!.moved![0];
  const graph = pullGraph(words)!;
  assert.deepEqual([graph.force, graph.move], ["N", "mm"]);
  // every point of the curve is on one of the two lines, the largest force on both, and none is made up between them
  assert.deepEqual([...graph.rising, ...graph.falling.slice(1)], pulled.curve.map((q) => ({ x: q.move_mm, y: q.force_n })));
  assert.deepEqual(graph.rising.at(-1), { x: pulled.at_move_mm, y: pulled.largest_force_n });
  assert.deepEqual(graph.falling[0], graph.rising.at(-1));
  assert.equal(graph.reach, Math.max(...pulled.curve.map((q) => q.move_mm)));
  // the stages are numbered from 1 in the solve's order; the largest force and the fibre failure it begins with share one mark
  assert.deepEqual(words.stages.map((s) => s.n), [1, 2, 3, 4]);
  assert.deepEqual(graph.marks.map((m) => [m.text, m.peak, m.under]), [["1", false, false], ["2, 3", true, false], ["4", false, true]]);
  assert.deepEqual(graph.marks[1], { x: pulled.at_move_mm, y: pulled.largest_force_n, text: "2, 3", peak: true, under: false });
  assert.match(graph.alt, /^The force on S2 against its move, in N against mm: it rises to .* N at a move of .* mm, then falls\. 4 stages are numbered on it, as in the table of stages\.$/);
  // a pull written in inches is drawn in pounds against inches, by the units' exact sizes
  const inches = pullGraph(progressiveWords(clamped, INCHES)!, INCHES)!;
  assert.deepEqual([inches.force, inches.move], ["lbf", "in"]);
  assert.ok(Math.abs(inches.rising.at(-1)!.y - pulled.largest_force_n / 4.4482216152605) < 1e-9 && Math.abs(inches.rising.at(-1)!.x - pulled.at_move_mm / 25.4) < 1e-12);
  // loads raised have no curve of a support's force
  assert.equal(pullGraph({ ...words, pulled: false }), null);
});

test("pointing at the curve reads the solve's own nearest point: on the way up to the largest force's move, the largest force beyond it", () => {
  const words = progressiveWords(clamped)!, pulled = clamped.progressive!.moved![0];
  const first = pulled.curve[1];
  assert.deepEqual(pullNear(words, null, first.move_mm + 0.01), { x: first.move_mm, y: first.force_n,
    said: `${forceShown(first.force_n)} at a move of ${moveShown(first.move_mm)}` });
  // the strip snaps back past its largest force, so a move beyond it is nearest the largest force itself
  const beyond = pullNear(words, null, pulled.at_move_mm + 0.5)!;
  assert.equal(beyond.y, pulled.largest_force_n);
  assert.match(beyond.said, /, the largest force$/);
  const inches = pullNear(progressiveWords(clamped, INCHES)!, INCHES, first.move_mm / 25.4)!;
  assert.ok(Math.abs(inches.x - first.move_mm / 25.4) < 1e-12);
  assert.match(inches.said, /^[\d,.]+ N \([\d,.]+ lbf\) at a move of [\d.]+ mm \([\d.]+ in\)$/);
});

test("the laminate is drawn ply by ply from the setup solved: each ply sound, failed in its matrix alone, or in its fibres, with its modes", () => {
  const setup = PULLED.clamped.setup as PartSetup;
  const [stack, ...rest] = pullStacks(clamped, setup);
  assert.equal(rest.length, 0);
  assert.deepEqual([stack.region, stack.walls], ["R1", ["W1"]]);
  assert.deepEqual(stack.plies.map((q) => [q.ply, q.angle, q.state]), [[1, "0", "fibre"], [2, "90", "matrix"], [3, "0", "fibre"], [4, "90", "matrix"],
    [5, "90", "matrix"], [6, "0", "fibre"], [7, "90", "matrix"], [8, "0", "fibre"]]);
  assert.deepEqual(stack.plies.map((q) => q.degrees), setup.regions[0].plies.map((q) => q.angle_degrees));
  assert.equal(stack.says, "8 of 8 plies failed: 4 in their fibres, 4 in their matrix alone.");
  const ninety = stack.plies[1], zero = stack.plies[0];
  assert.match(ninety.said, /^Ply 2, 90°: matrix tension from a move of 1\.409 mm, before the largest force$/);
  assert.match(zero.said, /^Ply 1, 0°: fibre tension from a move of 3\.124 mm, at the largest force; matrix tension from a move of .* mm, after the largest force$/);
  // a ply no event names did not fail, and is drawn as such: here a region on a wall the events never touch
  const other = pullStacks(clamped, { ...setup, regions: [{ ...setup.regions[0], id: "R2", walls: ["W9"] }] })[0];
  assert.ok(other.plies.every((q) => q.state === "sound" && q.said.endsWith("did not fail")));
  assert.equal(other.says, "None of its 8 plies failed.");
  // nothing to draw without the setup solved, or for a solve that followed nothing to failure
  assert.deepEqual(pullStacks(clamped, null), []);
  assert.deepEqual(pullStacks({ ...clamped, analysis: undefined } as PartResult, setup), []);
  for (const q of stack.plies) assert.deepEqual(bannedIn(q.said), [], q.said);
});

test("a pull's moved support is labelled with the largest force it reaches, and no support with the first solve's reaction at the whole move", () => {
  const pulled = clamped.progressive!.moved![0];
  const drawing = PULLED.read.drawing as PartDrawing;
  const labels = partMarks(clamped, PULLED.clamped.setup as PartSetup, drawing, { spot: null, peak: null, mark: null }, { loads: true, supports: true }).labels;
  assert.deepEqual(labels.map((l) => [l.head, l.note]), [["S1: clamped", undefined], ["S2: clamped, moved", `largest force ${forceShown(pulled.largest_force_n).replace(" N", "")} N`]]);
  // the first solve's reaction is larger than any force the part reaches: it is asked for by name, and then said as what it is
  const linear = Math.hypot(...(clamped.supports[1].force_N as number[]));
  assert.ok(linear > pulled.largest_force_n);
  const answer = partPlanAnswer("what are the reactions at the supports?", clamped, map);
  assert.match(answer.note ?? "", /^These are the reactions at the whole move stated with no ply failed\. The largest force S2 reaches is 36,420 N at a move of 3\.124 mm\.$/);
});

test("asked of the first failure alone, the lead gives where it begins and where it has spread over half of a ply", () => {
  const words = progressiveWords(free)!;
  const spread = "matrix tension has begun over half of the 90 degree plies at 9,000 N at a move of 0.8 mm";
  const said = progressiveAnswer({ ...words, spread }, "what are the load and movement when the first ply fails?");
  assert.equal(said.heading, `First ply failure: ${words.first}, at the worst point of a ply; ${spread}`);
  assert.ok(!said.more.some((line) => line.includes("worst point")), "said once");
  assert.equal(progressiveAnswer({ ...words, spread: null }, "when does the first ply fail?").heading, `First ply failure: ${words.first}`);
  // asked of the peak, the first failure stays under it with where it has spread
  assert.ok(progressiveAnswer({ ...words, spread }, "what is the peak load?").more.some((line) => line.startsWith("That is at the worst point of a ply. Matrix tension")));
});

test("a part pushed to failure says first that its buckling was not checked, in the card, the step's line and every answer", () => {
  const says = "W1 is pushed by the loads, and whether the part buckles before its plies fail was not checked: a thin part can buckle at far less than this answer, so ask for the load it buckles at";
  const pushed: PartResult = { ...free, checks: [...free.checks, { name: "buckling", passed: false, run: false, walls: ["W1"], says }] };
  assert.equal(progressiveWords(free)!.unbuckled, null);
  assert.match(partVerdict(pushed, map).after, /It is pushed, and whether it buckles first was not checked\.$/);
  assert.match(solvedLine(pushed), /; W1 is pushed and buckling was not checked$/);
  for (const question of ["What is the peak load?", "When does the first damage begin?", "What is the initial stiffness?"]) {
    assert.equal(partPlanAnswer(question, pushed, map).more[0], `${says}.`, question);
  }
});

test("a part followed to failure that buckles first is answered with that, its plies' largest load under it", () => {
  const result: PartResult = { ...free, checks: [...free.checks, { name: "buckling", passed: false, run: true, walls: ["W1"], factor: 0.42, strength: 1.3, first: true, case: null,
    searched_to: null, says: "the stated moves buckle the part" }] };
  const answer = partPlanAnswer("What is the ultimate load?", result, map);
  assert.match(answer.heading ?? "", /^It buckles first, at 0\.42 of the (?:move|loads) stated$/);
  assert.match(answer.more.join(" "), /Its plies alone: /);
  assert.match(partVerdict(result, map).after, /It buckles first, at 0\.42 of the (?:move|loads) stated\.$/);
});
