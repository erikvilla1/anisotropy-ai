import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { printed } from "../lib/studio-colors";
import { failureAnswer, failureStepAnswer, judged } from "../lib/result-failure";
import { answerOf, answerStat, checkedBeside, plannedAnswer } from "../lib/studio-answer";
import type { Fields } from "../lib/studio-api";
import type { WingFeReport, WingReport } from "../lib/wing";
import { subjectAnswer, wingAnswer, withCheck, workingAgain, readWingAsk } from "../lib/wing-chat";
import { pliesChecked, wingChecked } from "../lib/ways-of-failing";

const read = (file: string) => JSON.parse(readFileSync(`tests/fixtures/${file}`, "utf8"));
const COUPON: Fields = read("studio/fields.json"), PLATE: Fields = read("studio-plate-clamped/fields.json");
const WING: { report: WingReport; wing: never } = read("wing/example-answer.json"), CHECK: WingFeReport = read("wing/example-check.json");
const PLIES = "Checked: each ply's strength in the gauge section, along its fibres, across them and in in-plane shear. Not checked: any other way of failing, such as plies coming apart (delamination), peel, buckling or fatigue.";

test("a coupon's and a plate's verdict says what the result checked, whatever the question, and that no other way was (ADR-0099 amendment 23)", () => {
  assert.equal(answerOf(COUPON)!.checked, PLIES);
  assert.equal(answerOf(PLATE)!.checked, PLIES.replace("the gauge section", "the whole model"));
  for (const ask of ["Does it hold?", "does it fail?", "is it safe?", "what is the margin?", "does it hold at twice the load?", "which ply fails first?"]) {
    assert.equal(judged(ask, failureAnswer(COUPON, ask)!, printed).checked, PLIES, ask);
  }
  assert.ok(failureStepAnswer("Which ply fails first?", COUPON, printed)!.more.includes(PLIES), "a plan's answer step");
  assert.ok(plannedAnswer("Does it hold?", COUPON, printed).more.includes(PLIES), "a step with no answer in words");
  assert.equal(answerStat(COUPON, printed)!.checked, PLIES);
  assert.equal(checkedBeside(COUPON, ["The coupon holds."]), PLIES, "a verdict in a model's words");
  assert.equal(checkedBeside(COUPON, ["The reaction is 16220 N."]), null, "a number that judges nothing");
});

test("the line is read from the modes the result was worked by, not from a list of the page's", () => {
  assert.equal(pliesChecked(["in-plane shear", "none"], "the gauge section").split(". ")[0], "Checked: each ply's strength in the gauge section, in in-plane shear");
  const more = pliesChecked([...COUPON.element.modes, "delamination"], "the gauge section");
  assert.match(more, /in-plane shear; and delamination\. Not checked: any other way of failing, such as peel, buckling or fatigue\.$/);
});

test("every margin and verdict of a wing says what was checked, with what its finite element check adds, and the speeds apart", () => {
  const line = wingChecked(WING.report), both = wingChecked(WING.report, CHECK);
  assert.match(line, /^Checked: the ply strength of the skins and spar webs and the buckling of the skins in compression and the spar webs in shear\. Not checked: .*a rib breaking, flutter,/);
  assert.match(line, /Divergence and aileron reversal are speeds, each with its own answer\.$/);
  assert.match(both, /also the ribs' ply strength and the core's strength in shear\. Not checked: any other way of failing, such as a bond letting go/);
  assert.match(wingChecked({ ...WING.report, aeroelastic: null }), /a rib breaking, divergence, flutter,.*fatigue\.$/);
  const old = { ...CHECK, cases: CHECK.cases.map((c) => ({ ...c, core: null })) };
  assert.doesNotMatch(wingChecked(WING.report, old), /core's strength/, "a check whose core margins are withheld");
  for (const message of ["does it hold?", "what is the lowest margin?", "does the skin buckle?", "which part fails first?", "is it safe?", "at what load does it fail?", "show me the working"]) {
    const ask = readWingAsk(message), said = wingAnswer(ask, WING.report, WING.wing);
    assert.equal(said.lines.filter((l) => l === line).length, 1, message);
    for (const check of [CHECK, { ...CHECK, cases: CHECK.cases.map((c) => ({ ...c, core: -0.2 })) }]) {
      const with_ = withCheck(said, ask, check, WING.wing, WING.report);
      assert.equal(with_.lines.filter((l) => l === both).length, 1, `${message}, with its check`);
      assert.ok(!with_.lines.includes(line), message);
    }
    const again = workingAgain(readWingAsk("show me the working"), said);
    if (again) assert.ok(again.lines.includes(line), "the working of an answer");
  }
  const subject = { key: "k", title: "Upper skin", lines: ["Lowest margin +0.061."], mark: null, part: null };
  assert.ok(subjectAnswer(subject, WING.wing, [], WING.report).lines.includes(line));
  assert.ok(!wingAnswer(readWingAsk("how heavy is it?"), WING.report, WING.wing).lines.includes(line), "a mass judges nothing");
});
