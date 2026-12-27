import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { followedAsked } from "../lib/followed-ask";
import { appliedLoading, asksFailure, confirmsFailure, failureAnswer, failureLines, failureLoading, failureStepAnswer, failureVerdict, marginNote, missingLine, noFailureLine } from "../lib/result-failure";
import { readResultQuestion, questionFrom } from "../lib/result-question";
import { asksWhy } from "../lib/result-why";
import { asksWorking } from "../lib/result-working";
import { readResultReading, type Fields } from "../lib/studio-api";

const fields = JSON.parse(readFileSync("tests/fixtures/studio/fields.json", "utf8")) as Fields;
const print = (value: number) => String(Number(value.toPrecision(4)));

test("a question of which ply fails, whether it fails or at what load is told from a value, a why, a formula and a setup line (ADR-0099 amendment 1)", () => {
  for (const text of ["what is the the ply that fails", "which ply fails first?", "what ply fails", "does it fail?", "will it fail", "when does it fail",
    "at what load does it fail?", "where does it fail", "which layer breaks first", "what fails first", "first ply failure", "the first ply to fail?", "fpf",
    "will it hold?", "does the coupon hold", "what is the failure load", "what is the strength ratio?", "failure load", "is the laminate going to fail",
    "which ply fails first by tsai-wu?", "does it fail in compression?", "What Ply Is Failing"]) {
    assert.equal(asksFailure(text), true, text);
  }
  for (const text of ["stress in ply 5 at element 120", "where is the shear stress highest?", "make it [0/90]2s", "use the Tsai-Wu failure criterion",
    "add max strain failure", "finer mesh", "A. Engineer", "run", "check", "10 kN in tension", "did the run fail?", "is the mesh failing", "the upload failed, what now?",
    "which failure criteria can I use?", "what criteria are available for failure", "hold this edge", "pull it 2 mm", "tsai-hill and max stress"]) {
    assert.equal(asksFailure(text), false, text);
  }
  // the readers before it in the chat keep their own: a why, a formula and a value are not taken for it, and it is not taken for them
  assert.equal(asksWhy("why does ply 4 fail first?"), true);
  assert.equal(asksWorking("show me the formula for the failure"), true);
  for (const text of ["what is the the ply that fails", "which ply fails first?", "does it fail?"]) {
    assert.equal(asksWhy(text), false, text);
    assert.equal(asksWorking(text), false, text);
    assert.equal(readResultQuestion(text), null, text);
  }
});

test("the answer is the package's own first-ply failure: the governing criterion, or the one the message names", () => {
  const found = failureAnswer(fields, "what is the the ply that fails");
  assert.ok(found);
  const gauge = fields.summary.fpf_gauge!;
  assert.equal(found.answer.basis, "gauge");
  assert.equal(found.row.criterion, fields.summary.verdict!.earliest);
  assert.equal(found.row.ply, gauge[found.row.criterion].ply);
  assert.equal(found.row.factor, gauge[found.row.criterion].factor);
  assert.equal(found.missing, null);

  const named = failureAnswer(fields, "which ply fails first by maximum stress?");
  assert.equal(named?.row.criterion, "max_stress");
  assert.equal(named?.row.factor, gauge.max_stress.factor);

  const others = { ...fields, summary: { ...fields.summary, fpf_gauge: { tsai_hill: gauge.tsai_hill } } } as Fields;
  const missing = failureAnswer(others, "does it fail by tsai-wu?");
  assert.equal(missing?.row.criterion, "tsai_hill");
  assert.equal(missing?.missing, "Tsai-Wu");

  assert.equal(failureAnswer({ ...fields, summary: { ...fields.summary, verdict: undefined } } as Fields, "does it fail?"), null); // a result solved before the answer was written
});

test("the answer is three short lines: the ply, the loading with the verdict, and what it rests on, in the package's numbers", () => {
  const found = failureAnswer(fields, "which ply fails first?")!;
  const row = fields.summary.fpf_gauge!.tsai_hill;
  const loading = `${print(row.at_failure!.applied)} mm, ${print(row.at_failure!.reaction)} N`;
  const lines = failureLines(found, print);
  assert.equal(lines.headline, "Ply 4 (90°) fails first");
  assert.equal(lines.loading, `At ${print(row.factor)} × the applied load (${loading}). The coupon holds.`);
  assert.deepEqual(lines.facts, ["Tsai-Hill", "combined stresses", "element 183", "gauge section", "tied with ply 5"]);
  assert.equal(failureLoading(found.answer, found.row, print), loading);
  assert.ok(lines.headline.length + lines.loading.length < 100, "short enough to read at a glance");

  // a coupon that fails says so in the same line
  const failing = { ...found, row: { ...found.row, fails: true, factor: 0.9435 } };
  assert.match(failureLines(failing, print).loading, /^At 0\.9435 × the applied load \(.+\)\. The coupon fails\.$/);
  // a criterion that is named is the one the lines are of
  const named = failureAnswer(fields, "by max stress, which ply fails?")!;
  assert.equal(failureLines(named, print).facts[0], "Maximum stress");
  assert.match(failureLines(named, print).loading, new RegExp(`^At ${String(print(fields.summary.fpf_gauge!.max_stress.factor)).replace(".", "\\.")} ×`));
});

test("a model's reading of the kind failure is kept as read and is no question of the probe table (ADR-0100 amendment 1)", () => {
  const request = { kind: "failure", quantities: [], plies: [], element: null, here: false, sense: null, region: "default" };
  const reading = readResultReading({ run_id: null, writer: "anthropic", model: "m", request, question: null, dropped: [], reason: null });
  assert.equal(reading.request?.kind, "failure");
  assert.equal(questionFrom(reading.request!), null);
  assert.throws(() => readResultReading({ run_id: null, writer: "anthropic", model: "m", request: { ...request, kind: "verdict" }, question: null, dropped: [], reason: null }));
});

test("the applied state stands beside the failure state, both the package's, so the two are read together (ADR-0099 amendment 3)", () => {
  const found = failureAnswer(fields, "which ply fails first?")!;
  const s = fields.summary;
  const now = `${print(s.applied.value)} mm, ${print(s.reaction.value)} N`;
  const row = s.fpf_gauge!.tsai_hill;
  const failing = `${print(row.at_failure!.applied)} mm, ${print(row.at_failure!.reaction)} N`;
  const lines = failureLines(found, print);
  assert.equal(appliedLoading(found.answer, print), now);
  assert.equal(lines.applied, `Applied: ${now}.`);
  assert.equal(lines.confirmed, `At the applied ${now} no ply has failed. Ply 4 (90°) fails first at ${print(row.factor)} × that: ${failing}.`);
  // a coupon that has failed at the applied load says so, with the same two loadings
  const failed = failureLines({ ...found, row: { ...found.row, fails: true, factor: 0.9435 } }, print);
  assert.match(failed.confirmed!, /^At the applied 1 mm, \d+ N ply 4 \(90°\) has already failed: it fails first at 0\.9435 × that: /);
  // several loads scaled together have no one applied state to print: the line is left out, never made up
  const several = { ...found, answer: { ...found.answer, appliedNow: null } };
  assert.equal(failureLines(several, print).applied, null);
  assert.equal(failureLines(several, print).confirmed, null);
});

test("a message that states the answer back gets a yes only when every number it states is the one the page prints, in its place (ADR-0099 amendment 3)", () => {
  const found = failureAnswer(fields, "which ply fails first?")!;
  const s = fields.summary;
  const row = s.fpf_gauge!.tsai_hill;
  const [mm, n] = [print(s.applied.value), print(s.reaction.value)];
  const [mmF, nF, factor] = [print(row.at_failure!.applied), print(row.at_failure!.reaction), print(row.factor)];
  for (const text of [
    `does it mean that once it reaches ${mm} mm it got ${n} N, but for the first ply failure its ${nF} N`,
    `so at ${mm} mm it carries ${n} N and first ply failure is at ${mmF} mm, ${nF} N?`,
    `so ply 4 fails first at ${nF} N`,
    `so ply 5 fails at ${factor} times the load?`,
    `does this mean it fails at ${Number(nF).toLocaleString("en-US")} N`,
  ]) {
    assert.equal(asksFailure(text) || /^so\b/.test(text), true, text);
    assert.equal(confirmsFailure(text, found, print), true, text);
  }
  for (const text of [
    `does it mean that at ${mm} mm it fails at ${n} N`, // the applied reaction given as the failure load
    `so at ${mmF} mm it carries ${n} N, and first ply failure is at ${nF} N`, // the failure displacement given as the applied one
    `so ply 3 fails first at ${nF} N`, // another ply
    `so it fails at 20000 N`, // a number the page does not print
    `so it has already failed at ${nF} N`, // the numbers are right and the statement is not
    `so it does not fail before ${nF} N`, // a denial is not judged by its numbers
    `does it mean it fails first`, // no number to check
    `which ply fails first at ${nF} N`, // a question, not a statement back
  ]) {
    assert.equal(confirmsFailure(text, found, print), false, text);
  }
  // with several loads scaled together there is no applied state to check a statement against
  assert.equal(confirmsFailure(`so it fails at ${nF} N`, { ...found, answer: { ...found.answer, appliedNow: null } }, print), false);
});

test("a plate's failure card says the plate holds or fails, never the coupon, and says where each criterion's own first failure is held (ADR-0108 amendment 6)", () => {
  const clamped = JSON.parse(readFileSync("tests/fixtures/studio-plate-clamped/fields.json", "utf8")) as Fields;
  const governing = failureAnswer(clamped, "which ply fails first")!;
  assert.match(failureLines(governing, print).loading, /\. The plate holds\.$/);
  assert.equal(failureVerdict("does the plate fail?", governing), "No, the plate holds at the applied loads");
  assert.equal(failureVerdict("will it hold?", governing), "Yes, the plate holds at the applied loads");
  assert.equal(failureVerdict("is it safe to fly?", governing), "The plate holds at the applied loads");
  // the maximum stress criterion does not govern here, but its first failure is beside the same clamped corner: its card says so too
  const other = failureAnswer(clamped, "which ply fails first by max stress")!;
  assert.deepEqual([other.row.criterion, other.row.earliest], ["max_stress", false]);
  assert.equal(other.row.held, "The first failure is where a held edge meets a free one: the stress there has no single value and keeps changing with the mesh, so this number depends on the mesh and the real support decides.");
  // a coupon keeps its word, and no held sentence
  const coupon = failureAnswer(fields, "which ply fails first by max stress")!;
  assert.match(failureLines(coupon, print).loading, /\. The coupon (?:holds|fails)\.$/);
  assert.ok(coupon.answer.rows.every((row) => row.held === null));
});

test("past the peak beside a hole its mesh is measured for, a coupon that reads as holding is not known to hold: no Yes or No, and why (ADR-0030 amendment 12)", () => {
  const peaked = (fails: boolean) => ({ ...fields, summary: { ...fields.summary, hole_peak: { peak: 5.4583, measured_to: 4.2194, beyond: true },
    verdict: { ...fields.summary.verdict!, fails },
    fpf_gauge: { ...fields.summary.fpf_gauge!, tsai_hill: { ...fields.summary.fpf_gauge!.tsai_hill, fails } } } }) as Fields;
  const found = failureAnswer(peaked(false), "which ply fails first?")!;
  assert.notEqual(found.answer.holePeak, null);
  const lines = failureLines(found, print);
  assert.match(lines.loading, /^At [0-9.]+ × the applied load \(.+\)\. The coupon reads as holding, but whether it holds is not known from this mesh\.$/);
  assert.equal(lines.notKnown, "Beside the hole this laminate's stress peaks at 5.458 times the far stress, past the 4.219 the mesh round the hole is measured for: a peak this sharp is read low, so R can read high.");
  assert.equal(failureVerdict("does it fail?", found), "Not known from this mesh");
  assert.equal(failureVerdict("does the coupon hold?", found), "Not known from this mesh");
  // a ply that fails at the applied loading fails all the same, and an ordinary coupon still holds
  const failing = failureAnswer(peaked(true), "which ply fails first?")!;
  assert.equal(failureLines(failing, print).notKnown, null);
  assert.equal(failureVerdict("does it fail?", failing), "Yes, it fails in tension at 1 mm, 16,220 N");
  const plain = failureAnswer(fields, "which ply fails first?")!;
  assert.equal(failureLines(plain, print).notKnown, null);
  assert.equal(failureVerdict("does it fail?", plain), "No, the coupon holds in tension at 1 mm, 16,220 N");
});

test("a criterion named that the result does not hold is said so; Tsai-Wu says it needs f12* and where it is given (ADR-0099 amendment)", () => {
  assert.match(missingLine("Tsai-Wu"), /^Tsai-Wu is not in this result: it is worked when the interaction term f12\* is given under Layup and material/);
  assert.equal(missingLine("Maximum strain"), "Maximum strain is not in this result, so the governing criterion is shown.");
});

test("a verdict asked at a load, a multiple of it or a safety factor is that level's, and none where the two cannot be compared (ADR-0099 amendment 12)", () => {
  const found = failureAnswer(fields, "does it fail?")!; // holds: 1.032 × the applied 1 mm, 16,220 N
  for (const [text, said] of [["Will it hold at 50 kN?", "No, it fails in tension at 50 kN"], ["Will it hold at 10 kN?", "Yes, the coupon holds in tension at 10 kN"], ["will it break at 4,000 lbf?", "Yes, it fails in tension at 4,000 lbf"],
    ["does it hold at 2 mm?", "No, it fails in tension at 2 mm"], ["Does it hold at twice the load?", "No, it fails in tension at 2 × the load"], ["if I double the load, does it fail?", "Yes, it fails in tension at 2 × the load"],
    ["Does it hold with a safety factor of 1.5?", "No, it fails in tension at a factor of safety of 1.5"], ["will it hold at 1 mm?", "Yes, the coupon holds in tension at 1 mm, 16,220 N"],
    ["is it safe at 20 kN?", "It fails in tension at 20 kN"], ["does it hold at 100 MPa?", "Not compared at 100 MPa"], ["does it fail?", "No, the coupon holds in tension at 1 mm, 16,220 N"],
    // another loading, or a level in words the page does not read: the answer still says the case it is of (amendment 20)
    ["does it hold in compression?", "Yes, the coupon holds in tension at 1 mm, 16,220 N"], ["is it safe if you twist it hard?", "The coupon holds in tension at 1 mm, 16,220 N"], ["at what load does it fail?", null]] as const) {
    assert.equal(failureVerdict(text, found), said, text);
  }
  // the line under it says that its own verdict is at the applied load, only where the heading's is not
  assert.match(failureLines(found, print, "will it hold at 50 kN?").loading, /The coupon holds at the applied load\.$/);
  assert.match(failureLines(found, print, "does it fail?").loading, /The coupon holds\.$/);
});

test("a hold asked at a multiple of the load is the verdict's question, never a question of scaling (ADR-0099 amendment 12)", () => {
  assert.equal(followedAsked("does it hold at twice the load?", true), null);
  assert.equal(followedAsked("if I double the pressure does the stress double?", true), "scales");
});

test("a plan's step of the first ply to fail names the criterion, the load and the margin, with no model (ADR-0099 amendment 17)", () => {
  const row = (criterion: string) => fields.summary.fpf_gauge![criterion];
  const hill = failureStepAnswer("Which ply fails first by Tsai-Hill, and at what load?", fields, print)!;
  assert.equal(hill.heading, `Ply ${row("tsai_hill").ply} (${row("tsai_hill").angle}°) fails first by Tsai-Hill, at ${print(row("tsai_hill").at_failure!.applied)} mm`);
  assert.ok(hill.more[0].includes("The coupon holds.") && !hill.more.some((line) => /factor of safety|earlier/.test(line)));

  // the factor of safety wanted: kept or not, and the margin at it, by the criterion named; the one that governs is said beside it
  const wanted = (factor: string) => failureStepAnswer(`Which ply fails first by maximum stress, and at how many times the load? A factor of safety of ${factor} is wanted.`, fields, print)!;
  const ratio = row("max_stress").factor;
  assert.match(wanted("1.5").heading, new RegExp(`fails first by maximum stress, at ${print(ratio)} × the load$`));
  assert.ok(wanted("1.5").more.includes("The coupon does not keep the factor of safety of 1.5 wanted.") && wanted("1").more.includes("The coupon keeps the factor of safety of 1 wanted."));
  assert.ok(wanted("1").more.includes(`Margin of safety at a factor of safety of 1: ${print(ratio)} / 1 - 1 = ${print(ratio - 1)}, by maximum stress.`));
  assert.ok(wanted("1").more.some((line) => line.startsWith("Tsai-Hill is reached earlier, at ")));

  // a criterion the result does not hold is said so and never named as the one it was judged by
  const wu = failureStepAnswer("Which ply fails first by Tsai-Wu, and at what load?", fields, print)!;
  assert.ok(!wu.heading.includes("Tsai-Wu") && wu.more.includes(missingLine("Tsai-Wu")));

  // with nonlinear geometry nothing scales: no load at failure, no margin
  const curved = failureStepAnswer("Which ply fails first by maximum stress, and at how many times the load? A factor of safety of 1.5 is wanted.",
    JSON.parse(readFileSync("tests/fixtures/studio-followed/fields.json", "utf8")) as Fields, print)!;
  assert.ok(!/×/.test(curved.heading) && curved.heading.endsWith("by maximum stress") && !curved.more.some((line) => line.startsWith("Margin")));

  // any other question is answered as before
  for (const text of ["Why does ply 4 fail first?", "Which ply fails first by Hashin, and at what load?", "Which ply fails first and what is the deflection?", "Does it hold at 2 kN?"]) {
    assert.equal(failureStepAnswer(text, fields, print), null, text);
  }
  assert.equal(failureStepAnswer("Which ply fails first?", { ...fields, summary: { ...fields.summary, fpf: {}, fpf_gauge: undefined, verdict: null } } as unknown as Fields, print), null);
});

test("a margin of safety asked at a stated factor is worked, and without one is said not to be (ADR-0099 amendment 17)", () => {
  const found = failureAnswer(fields, "what is the margin of safety?")!;
  assert.match(marginNote("what is the margin of safety with a factor of safety of 1.5?", found, print)!, /^Margin of safety at a factor of safety of 1\.5: /);
  assert.match(marginNote("what is the margin of safety?", found, print)!, /^No margin of safety is worked out here/);
});

test("a result solved with no strengths says why it holds no failure load and what gives one, never to run it again as it is (ADR-0144 amendment 45)", () => {
  const without = (more: object) => ({ ...fields, summary: { ...fields.summary, fpf: {}, fpf_gauge: {}, earliest: null, verdict: null, ...more } }) as unknown as Fields;
  assert.equal(failureAnswer(without({}), "What is the failure load?"), null);
  assert.match(noFailureLine(without({}))!, /^This result cannot say whether a ply fails, or at what load: it was solved without ply strengths .* Give F1t, F1c, F2t, F2c and F6 /);
  assert.match(noFailureLine(without({ isotropic: true }))!, /isotropic material are not worked out/);
  assert.equal(noFailureLine(fields), null);
});
