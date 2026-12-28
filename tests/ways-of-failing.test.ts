import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { printed } from "../lib/studio-colors";
import { failureAnswer, failureStepAnswer, judged } from "../lib/result-failure";
import { answerOf, answerStat, checkedBeside, plannedAnswer } from "../lib/studio-answer";
import type { Fields } from "../lib/studio-api";
import { withValue, type WingDescription, type WingFeReport, type WingReport, type WingViews } from "../lib/wing";
import { partWords, type WingPart } from "../lib/wing-model";
import { subjectAnswer, wingAnswer, withCheck, workingAgain, readWingAsk } from "../lib/wing-chat";
import { pliesChecked, wingChecked } from "../lib/ways-of-failing";

const read = (file: string) => JSON.parse(readFileSync(`tests/fixtures/${file}`, "utf8"));
const COUPON: Fields = read("studio/fields.json"), PLATE: Fields = read("studio-plate-clamped/fields.json");
const WING: { report: WingReport; views: WingViews; wing: WingDescription } = read("wing/example-answer.json"), CHECK: WingFeReport = read("wing/example-check.json");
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
  // no list of words says which of a model's sentences judge, so the line stands under every one
  for (const said of ["The coupon holds.", "It passes.", "The laminate ruptures.", "Yes, the coupon can carry twice the load.", "The stress in ply 4 is above its strength."]) assert.equal(checkedBeside(COUPON, [said]), PLIES, said);
  assert.equal(checkedBeside(COUPON, []), null, "a model that wrote nothing");
});

test("the line is read from the modes the result was worked by, not from a list of the page's", () => {
  assert.equal(pliesChecked(["in-plane shear", "none"], "the gauge section").split(". ")[0], "Checked: each ply's strength in the gauge section, in in-plane shear");
  const more = pliesChecked([...COUPON.element.modes, "delamination"], "the gauge section");
  assert.match(more, /in-plane shear; and delamination\. Not checked: any other way of failing, such as peel, buckling or fatigue\.$/);
});

test("every margin and verdict of a wing says what was checked, with what its finite element check adds, and the speeds apart", () => {
  const line = wingChecked(WING.report, null, WING.wing), both = wingChecked(WING.report, CHECK, WING.wing);
  assert.match(line, /^Checked: the ply strength of the skins between the spars and the spar webs and the buckling of the skins between the spars in compression and the spar webs in shear\. Not checked: the skin ahead of and behind the spars, and any other way of failing, such as the core of the skins in shear, a rib breaking, flutter,/);
  assert.match(line, /Divergence and aileron reversal are speeds, each with its own answer\.$/);
  assert.match(both, /by the finite element check also, away from the clamped root, the ribs' ply strength and the shear strength of the core of the skins, but not near a point where a spar web crosses a rib\. Not checked: the skin ahead of and behind the spars, and any other way of failing, such as a bond letting go/);
  assert.match(wingChecked({ ...WING.report, aeroelastic: null }, null, WING.wing), /a rib breaking, divergence, flutter,.*fatigue\.$/);
  assert.match(line, /a rib breaking/);
  assert.doesNotMatch(wingChecked(WING.report, null, withValue(withValue(WING.wing, "geometry.rib_spacing", undefined), "geometry.ribs", undefined)), /a rib breaking/, "a wing with no rib to break");
  for (const message of ["does it hold?", "what is the lowest margin?", "does the skin buckle?", "why does the web buckle first?", "which part fails first?", "is it safe?", "at what load does it fail?", "show me the working"]) {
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
  const core = readWingAsk("what is the core shear margin?");
  assert.ok(withCheck(wingAnswer(core, WING.report, WING.wing), core, CHECK, WING.wing, WING.report).lines.includes(both), "a margin printed with no word of a margin");
  for (const [part, own] of [[{ kind: "member", name: "upper skin", station: 0 }, true], [{ kind: "rib", index: 1 }, true], [{ kind: "outside", edge: "leading" }, true]] as [WingPart, boolean][]) {
    const words = partWords(WING.report, WING.views, part, 0), subject = { key: "k", ...words, mark: null, part: null };
    assert.equal(subjectAnswer(subject, WING.wing, [], WING.report).lines.includes(line), own, `${words.title}, by hand`);
    assert.equal(subjectAnswer(subject, WING.wing, [], WING.report, CHECK).lines.includes(both), own, `${words.title}, with the check the chat and the stage read`);
  }
  for (const ask of ["how heavy is it?", "what is the layup of the skin?", "how far does the tip bend?", "what is the first frequency?"]) assert.ok(!wingAnswer(readWingAsk(ask), WING.report, WING.wing).lines.includes(line), `${ask} judges nothing`);
});

test("a wing's core counts as checked in shear only where the check stands by its margin, and only the core it worked", () => {
  const says = (core: number | null, more: string[], drop = /(?!)/) => wingChecked(WING.report, { ...CHECK, cases: CHECK.cases.map((c) => ({ ...c, core })), not_checked: [...more, ...(CHECK.not_checked ?? []).filter((l) => !drop.test(l))] }, WING.wing);
  const NOT_SHOWN = "The core's shear margin of +0.20 is less than a finer mesh can take from it, so take the core as not shown to hold.";
  assert.match(says(0.2, [NOT_SHOWN]), /also, away from the clamped root, the ribs' ply strength\. Not shown to hold: the core of the skins in shear\. Not checked: /);
  assert.match(says(-0.2, []), /the shear strength of the core of the skins/, "one below zero is a finding");
  assert.match(says(0.6, [], /^Within/), /the shear strength of the core of the skins\. Not checked/, "no web crosses a rib");
  const webs = says(0.6, ["The core of the spar webs is not checked in shear: its shear strength is not given, so check it separately."]);
  assert.match(webs, /shear strength of the core of the skins, but.*such as the core of the spar webs in shear, a bond/);
  // the cores of both have their stiffness given and only one its strength: the one without it was not worked
  const given = says(0.6, ["The core of the spar webs is not checked in shear: its shear strength is not given, so check it separately.",
    "The core of the skins and spar webs is taken as alike in shear along and across the span: for a honeycomb, give the lower of its two stiffnesses and strengths."], /taken as alike/);
  assert.match(given, /shear strength of the core of the skins, but.*such as the core of the spar webs in shear, a bond/);
  assert.match(says(null, ["The core is not checked in shear: its strength there is not known from this answer, so check it separately."]), /away from the clamped root, the ribs' ply strength\. Not checked: .*such as the core of the skins in shear/);
  assert.doesNotMatch(wingChecked({ ...WING.report, not_checked: [] }, null, WING.wing), /\bcore\b/, "a wing with no core");
});
