/** The load, or the multiple of it, a question of a repair names or an earlier message does, and the answer at it (ADR-0136 amendment 15).
 * Asked through the page's own reading, on the repairs the repository keeps; "repair-pushed" is the example pushed at 100 N/mm, solved. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { talk } from "./assistant-questions/harness";
import type { Page } from "./assistant-questions/harness";
import { readFileSync } from "node:fs";
import { isCard, questionAnswered } from "../lib/repair-card";
import { EXAMPLE_REPAIR } from "../lib/repair";
import { readRepairAsk, type RepairHeld } from "../lib/repair-chat";
import { notAtAsked } from "../lib/repair-level";

const ask = (page: Page, ...words: string[]) => {
  const { said } = talk({ page, after: words.slice(0, -1), ask: words.at(-1)! } as Parameters<typeof talk>[0], false);
  return said as unknown as { kind: string; heading: string; lines: string[] };
};
const whole = (said: { heading: string; lines: string[] }) => [said.heading, ...said.lines].join(" ");

test("a pushed repair is judged by its own slice, whose limits are a push's", () => {
  // the solver's limits of the pushed slice: the adhesive at 259.8, the peel at 633 and the first ply at 442.9 N/mm; pulled they are 259.8, 960.7 and 460.3
  const peel = ask("repair-pushed", "does the peel reach its strength at 700 N/mm?");
  assert.equal(peel.heading, "Yes: the peel strength is reached at −700 N/mm");
  assert.match(peel.lines[0], /at a push of 633 N\/mm\.$/);
  assert.equal(ask("repair-pushed", "does the peel reach its strength at 600 N/mm?").heading, "No: the peel strength is not reached at −600 N/mm");
  assert.equal(ask("repair-pushed", "is it still elastic at 3 times the load?").heading, "No, by hand: past its elastic limit at −300 N/mm");
  assert.match(ask("repair-pushed", "what fails first at twice the load?").lines[0], /^No limit is reached at −200 N\/mm\. .* at a push of 259\.8 N\/mm\.$/);
});

test("a pull's slice and a pull's runs answer no push, and a push's slice no pull", () => {
  for (const question of ["does the peel reach its strength at -700 N/mm?", "does the peel reach its strength at a compression of 700 N/mm?"]) {
    const said = ask("repair-solved", question);
    assert.doesNotMatch(said.heading, /^(?:Yes|No)\b/, question);
    assert.equal(said.lines[0], "−700 N/mm is a push, and the loads here are a pull's.", question);
  }
  assert.equal(ask("repair-pushed", "does the peel reach its strength at a pull of 700 N/mm?").lines[0], "700 N/mm is a pull, and the loads here are a push's.");
  for (const words of [["does it carry a push of 500 N/mm?"], ["does a ply break at -500 N/mm?"], ["it must take a push of 500 N/mm", "does the bond let go?"], ["it must take 200 N/mm in compression", "does it carry it?"]]) {
    const said = ask("repair-plies", ...words);
    assert.equal(said.heading, "Not worked under a push", words.join(" / "));
    assert.doesNotMatch(whole(said), /1,159|1,164|1,321/, words.join(" / "));
  }
});

test("a load written below zero is a push, and an answer at one says buckling was not checked", () => {
  const past = ask("repair-solved", "is it elastic at -300 N/mm?");
  assert.equal(past.heading, "No, by hand: past its elastic limit at −300 N/mm");
  assert.match(past.lines.at(-1)!, /whether the panel buckles before it is reached was not checked/);
  assert.doesNotMatch(whole(ask("repair-solved", "is it elastic at 300 N/mm?")), /buckle/);
});

test("whether the bond holds or is past its limit is answered at the load, not from the pages alone", () => {
  assert.equal(ask("repair-bond", "will the bond hold at twice the load?").heading, "Yes: the bond has not let go at 200 N/mm");
  assert.equal(ask("repair", "say the load is 3 times as high", "is the adhesive past its limit?").heading, "Yes, by hand: past its elastic limit at 300 N/mm");
  assert.equal(ask("repair-bond", "will the bond hold?").heading, "Answered from our reference pages");
});

test("the page's card gives the same answer at a load as its chat, for a question the pages alone would have explained", () => {
  const read = (name: string) => JSON.parse(readFileSync(`tests/fixtures/repair/${name}.json`, "utf8"));
  const found = read("example-answer"), held: RepairHeld = { repair: found.repair, report: found.report, slice: read("example-solve").report, sliceStale: false, needs: [], bond: read("example-bond").report, bondNeeds: [], pliesNeeds: [] };
  const card = questionAnswered("will the bond hold at twice the load?", "number", held, ["will the bond hold at twice the load?"]);
  assert.equal(card.explains, false);
  assert.ok(isCard(card.found));
  assert.equal(card.found.heading, "Yes: the bond has not let go at 200 N/mm");
});

test("two loads named in one question are asked back, whichever comes last", () => {
  for (const question of ["is it still elastic at 300 and 200 N/mm?", "is it still elastic at 3 times and twice the load?", "does the bond let go between 200 and 1400 N/mm?", "does the bond let go at twice the load and at 1400 N/mm?",
    "does the bond let go at 1400 N/mm or at half the load?", "does the bond let go at 200-1400 N/mm?"]) {
    const said = ask("repair-bond", question);
    assert.doesNotMatch(said.heading, /^(?:Yes|No)\b/, question);
    assert.match(said.lines[0], /^You name .* Ask at one load at a time\.$/, question);
  }
  // one load said twice, one multiplied, and one written with its thousands apart are one load each
  assert.equal(ask("repair-bond", "does the bond let go at 200 N/mm, twice the load?").heading, "No: the bond has not let go at 200 N/mm");
  assert.equal(ask("repair-bond", "does the bond let go at twice 700 N/mm?").heading, "Yes: the bond has let go at 1,400 N/mm");
  assert.equal(ask("repair-bond", "is it still elastic at 1.5 x 200 N/mm?").heading, "No, by hand: past its elastic limit at 300 N/mm");
  assert.equal(ask("repair-bond", "does the bond let go at 1,400 N/mm?").heading, "Yes: the bond has let go at 1,400 N/mm");
  assert.equal(ask("repair-bond", "with 4 plies and 1400 N/mm, does the bond let go?").kind, "other-case"); // of another repair, whatever its load (amendment 13)
});

test("a multiple that is not read as one number is asked for, never left out", () => {
  for (const question of ["is it still elastic at twice or more the load?", "does the bond let go at several times the load?"]) {
    const said = ask("repair-bond", question);
    assert.doesNotMatch(said.heading, /^(?:Yes|No)\b/, question);
    assert.match(whole(said), /Which load do you mean by “(?:twice or more|several times) the load”\?/, question);
  }
});

test("whether the repair holds or fails, and whether it is elastic, are answered at a load the talk names", () => {
  assert.equal(ask("repair-plies", "will the repair take 600 N/mm?").heading, "Yes: the repair carries 600 N/mm");
  assert.equal(ask("repair-plies", "it must take 1300 N/mm", "will the repair fail?").heading, "Yes: the repair does not carry 1,300 N/mm");
  assert.equal(ask("repair-plies", "will the repair hold?").heading, "Answered from our reference pages");
  assert.equal(ask("repair-bond", "it must take 300 N/mm", "is it elastic?").heading, "No, by hand: past its elastic limit at 300 N/mm");
  // asked for a verdict, the page says what has not happened and no Yes
  assert.equal(ask("repair-bond", "it must take 300 N/mm", "is the adhesive ok?").heading, "The bond has not let go at 300 N/mm");
  // the load at which the bond lets go is named, under a heading at another
  assert.match(whole(ask("repair-bond", "does the bond let go at 1400 N/mm?")), / At 1,321 N\/mm 18\.48 mm of the bond's 62\.1 mm is softening/);
});

test("a multiple said before the load was set is told back, and not multiplied into the new load", () => {
  const said = ask("repair-bond", "say the load is doubled", "set the load to 100 N/mm", "does the bond let go?");
  assert.equal(said.heading, "The bond lets go at 1,321 N/mm in this model");
  assert.match(said.lines[0], /^You said before: “say the load is doubled”\. This answer is not judged at that\./);
  assert.equal(ask("repair-bond", "set the load to 100 N/mm", "say the load is doubled", "does the bond let go?").heading, "No: the bond has not let go at 200 N/mm");
});

test("a solve, a suggestion, a search and a sweep say they are of the load stated where another is named", () => {
  assert.equal(ask("repair", "say the load is doubled", "solve it").lines[0], "You said before: “say the load is doubled”. It is solved at the 100 N/mm stated, not at 200 N/mm. Set the load to solve it there.");
  const found = JSON.parse(readFileSync("tests/fixtures/repair/example-answer.json", "utf8")), held: RepairHeld = { repair: found.repair, report: found.report, slice: null, sliceStale: false, needs: [] };
  assert.equal(notAtAsked("what should I change to hold twice the load?", [], held), "This is worked at the 100 N/mm stated, not at 200 N/mm. Set the load to 200 N/mm to have it worked there.");
  assert.match(notAtAsked("what should I change?", ["it must take 300 N/mm"], held)!, /^You said before: “it must take 300 N\/mm”\. This is worked at the 100 N\/mm stated, not at 300 N\/mm\./);
  assert.equal(notAtAsked("what should I change?", ["make each step 20 mm", "the load is 100 N/mm"], held), null);
});

test("a multiple before the load is judged at the product, and a number multiplied behind it is asked about, in every question (VR-485)", () => {
  for (const at of ["3 times 100 N/mm", "three times 100 N/mm", "3 x 100 N/mm", "3 * 100 N/mm", "100 N/mm tripled"])
    assert.equal(ask("repair-solved", `Is it still elastic at ${at}?`).heading, "No, by hand: past its elastic limit at 300 N/mm", at);
  // "2 N/mm times 10" may as well be a pressure times a width: one rule for every such load, whichever page answers (amendment 16)
  for (const at of ["100 N/mm times 3", "100 N/mm times three", "100 N/mm x 3", "100 N/mm x3", "100 N/mm * 3", "100 N/mm multiplied by 3", "100 N/mm, times 3", "100 N/mm (times 3)", "2 N/mm times 10"])
    for (const [page, question] of [["repair-solved", "is it still elastic at"], ["repair-plies", "does it carry"], ["repair-plies", "will the repair take"], ["repair-bond", "does the bond let go at"]] as [Page, string][]) {
      const said = ask(page, `${question} ${at}?`);
      assert.doesNotMatch(said.heading, /^(?:Yes|No)\b|still elastic/i, `${question} ${at}`);
      assert.ok(said.lines.some((line) => line.includes(`“${at}” is not read as a load.`)), `${question} ${at}: ${whole(said)}`);
    }
  assert.equal(ask("repair-solved", "is it still elastic at 200 N/mm doubled?").heading, "No, by hand: past its elastic limit at 400 N/mm");
  const before = ask("repair-solved", "the load is 100 N/mm times 3", "is it still elastic?");
  assert.doesNotMatch(before.heading, /^(?:Yes|No)\b/);
  assert.match(before.lines[0], /^You said before: “the load is 100 N\/mm times 3”\. “100 N\/mm times 3” is not read as a load\./);
});

test("a number beside the load that was not used is named, and there is no Yes and no No", () => {
  for (const [at, left] of [["100 N/mm plus 200", "200"], ["100 N/mm with 3 on top", "3"], ["100 N/mm plus 200 %", "200"], ["300 N/mm / 3", "3"], ["300 N/mm divided by 3", "3"], ["a third of 300 N/mm", "a third"], ["100 N/mm if I multiply it by 3", "3"], ["1.5 times 3 times 100 N/mm", "1.5"], ["100 N/mm for 1000 cycles", "1000"]])
    for (const [page, question] of [["repair-solved", "is it still elastic at"], ["repair-solved", "does the peel reach its strength at"], ["repair-plies", "does it carry"], ["repair-plies", "does the bond let go at"]] as [Page, string][]) {
      const said = ask(page, `${question} ${at}?`);
      assert.doesNotMatch(said.heading, /^(?:Yes|No)\b|still elastic/i, `${question} ${at}`);
      assert.ok(said.lines.some((line) => line.includes(`“${left}” beside the load is not used.`) || line.includes(`“${left}” is not read as a load.`) || line.includes(`“${at}” is not read as a load.`)), `${question} ${at}: ${whole(said)}`);
      if (left === "1.5") continue; // stated before, the load is multiplied out, 450 N/mm
      const before = ask(page, `the load is ${at}`, `${question.replace(/ at$/, "")}${/carry$/.test(question) ? " it" : ""}?`);
      assert.doesNotMatch(before.heading, /^(?:Yes|No)\b|still elastic/i, `earlier: ${at} / ${question}: ${whole(before)}`);
    }
  for (const question of ["does the 45 degree ply stay elastic at 100 N/mm?", "is step 2 still elastic at 100 N/mm?"]) assert.match(ask("repair-solved", question).heading, /^Yes, by hand: still elastic at 100 N\/mm$/, question);
});

test("a load added to, a range up to its own multiple and a multiple said after the full stop get no Yes and no No (VR-488)", () => {
  for (const at of ["200 N/mm + 200 N/mm", "200 N/mm plus 200 N/mm", "between 100 N/mm and 2 times that", "100 N/mm or 3 times that", "from 100 N/mm to twice that"]) {
    const said = ask("repair-solved", `Is it still elastic at ${at}?`);
    assert.ok(!/^(?:Yes|No)\b/.test(said.heading) && said.lines.some((l) => /^You name .* Ask at one load at a time\./.test(l)), `${at}: ${said.heading} ${said.lines[0]}`);
  }
  assert.doesNotMatch(ask("repair-solved", "The load must be 200 N/mm. Times 2, I mean.", "is it still elastic?").heading, /^(?:Yes|No)\b/);
  assert.match(ask("repair-solved", "the load must be 3 * 100 N/mm", "is it still elastic?").heading, /^No, by hand: .* 300 N\/mm$/);
  assert.match(ask("repair-solved", "the load is 200 N/mm and it must take twice that", "is it still elastic?").heading, /^No, by hand: .* 400 N\/mm$/);
});

test("a message that says only the factor asks the question before it again, at that question's own load (VR-637)", () => {
  const asked = "Is it still elastic at 120 N/mm?";
  for (const [talk, load] of [
    [[asked, "With a factor of safety of 2?"], 240], [[asked, "And with a safety factor of 1.5?"], 180], [[asked, "Use a factor of safety of 2."], 240],
    [[asked, "With a factor of safety of 2 on the bond?"], 240], [[asked, "Is it still elastic with a factor of safety of 2?"], 240],
    [[asked, "The laminate is flat.", "With a factor of safety of 2?"], 240], [[asked, "Make the steps 15 mm long", "With a factor of safety of 2?"], 240],
    [[asked, "With a factor of safety of 1.2?", "With a factor of safety of 2?"], 240], [[asked, "The panel sees 90 N/mm.", "With a factor of safety of 2?"], 200], // the repair's own 100 N/mm, for a load said below it gives no Yes (amendment 18)
    [["With a factor of safety of 2?"], 200],
  ] as [string[], number][]) assert.ok(whole(ask("repair-solved", ...talk)).includes(`${load} N/mm`), `${talk.join(" / ")}: ${whole(ask("repair-solved", ...talk))}`);
  assert.doesNotMatch(whole(ask("repair-plies", "How much load can this repair take?", "With a factor of safety of 2?")), /The patch carries/);
  // taken out again: the same question and the same load, and no change is read from it
  assert.match(ask("repair-solved", `${asked.slice(0, -1)} with a factor of safety of 2?`, "And without a factor of safety?").heading, /^Yes, by hand: still elastic at 120 N\/mm$/);
  assert.match(whole(ask("repair-solved", "At what load does the adhesive yield with a factor of safety of 4?", "At what load does the adhesive yield with no factor of safety?")), /237\.1 N\/mm.*No factor of safety is applied/);
  assert.match(ask("repair-plies", "Does it fail at 700 N/mm?", "With a factor of safety of 2?").heading, /does not carry 1,400 N\/mm/);
});

test("an amount the load rises or falls by is added to the load stated, and never judged alone (VR-637)", () => {
  for (const [question, load] of [
    ["Is it still elastic if the load rises by 200 N/mm?", 300], ["Is it still elastic with 200 N/mm more?", 300], ["Is it still elastic with another 50 N/mm?", 150], ["Is it still elastic if the load drops by 40 N/mm?", 60],
    ["Is it still elastic if the load rises to 200 N/mm?", 200], ["Is it still elastic if the load rises by 50 N/mm with a factor of safety of 2?", 300],
  ] as [string, number][]) {
    const said = ask("repair-solved", question);
    assert.match(said.heading, new RegExp(`${load > 237.1 ? "^No" : "^Yes"}, by hand: .* ${load} N/mm$`), `${question}: ${said.heading}`);
    if (/ by |more|another/.test(question)) assert.ok(/N\/mm is the 100 N\/mm stated/.test(whole(said)), question);
  }
});

test("a load said in words that no reader takes is asked about, and the load stated is not judged in its place", () => {
  for (const at of ["three hundred N/mm", "a quarter kN/mm", "two hundred lbf/in"]) {
    const said = ask("repair-solved", `Is it still elastic at ${at}?`);
    assert.doesNotMatch(said.heading, /^(?:Yes|No)\b/, at);
    assert.ok(whole(said).includes(`“${at}” is not read as a load.`), `${at}: ${whole(said)}`);
  }
  assert.equal(ask("repair-solved", "What is the shear stress if I pull twice as hard?").kind, "other-case"); // a stress is of the load solved (amendment 13)
});

test("a change of the load is worked from the load held and never judged as the load itself: 40 N/mm off 280 N/mm is past the limit at 240", () => {
  const rd = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/repair/${name}.json`, import.meta.url), "utf8")), report = rd("example-answer").report;
  const repair = { ...EXAMPLE_REPAIR, applied: { ...(EXAMPLE_REPAIR.applied as object), load: 280 } };
  const at280 = { repair, report: { ...report, lap: { ...report.lap, load: 280 } }, slice: null, sliceStale: false, needs: [], bondNeeds: [], pliesNeeds: [] } as unknown as RepairHeld;
  const heading = (question: string) => { const { found } = questionAnswered(question, "number", at280, [question]); return `${found.heading} ${found.lines.join(" ")}`; };
  for (const words of ["if we take 40 N/mm off the load", "if we take 40 N/mm off", "with 40 N/mm off the load", "if we knock 40 N/mm off", "if 40 N/mm comes off", "at 40 N/mm below the load", "with the load down by 40 N/mm", "at the load minus 40 N/mm", "with a drop of 40 N/mm", "for a 40 N/mm reduction",
    "with 40 N/mm of the load removed", "if we ease it by 40 N/mm", "with 40 N/mm less than now"]) assert.match(heading(`Is it still elastic ${words}?`), /^No, by hand: past its elastic limit at 240 N\/mm .*240 N\/mm is the 280 N\/mm stated and 40 N\/mm less\./, words);
  for (const words of ["if we put 40 N/mm more on it", "if we add 40 N/mm", "with the load up by 40 N/mm", "with an increase of 40 N/mm", "at the load plus 40 N/mm", "at 40 N/mm over the load"]) assert.match(heading(`Is it still elastic ${words}?`), /^No, by hand: past its elastic limit at 320 N\/mm /, words);
  assert.match(heading("Is it still elastic if we take 40 N/mm off the load with a factor of safety of 2?"), /^No, by hand: past its elastic limit at 480 N\/mm /);
  // a whole load, wherever it acts and wherever it comes from, is judged at itself (register VR-861)
  for (const words of ["at 240 N/mm down the span", "if the panel takes 240 N/mm from cabin pressure", "if we pull 240 N/mm from both ends", "at 240 N/mm lower skin load", "at 240 N/mm taken from the load table", "with 240 N/mm down each side", "if the wing skin takes 240 N/mm from bending"])
    assert.match(heading(`Is it still elastic ${words}?`), /^No, by hand: past its elastic limit at 240 N\/mm (?!.*stated and)/, words);
  assert.match(heading("Use a factor of safety of 1.5. Is it still elastic at 240 N/mm down the span?"), /^No, by hand: past its elastic limit at 360 N\/mm /);
  for (const words of ["at the new lower 240 N/mm", "at a slightly reduced 240 N/mm", "at 240 N/mm drop-test load", "at 240 N/mm cut from the table", "if we cut it back to 240 N/mm", "at the reduced load: 240 N/mm"]) assert.match(heading(`Is it still elastic ${words}?`), /^No, by hand: past its elastic limit at 240 N\/mm (?!.*stated and)/, words);
  // words that may be either: no Yes and no No, and the page asks which
  for (const question of ["Is it still elastic at limit load – 240 N/mm?", "Is it still elastic at the by now reduced 240 N/mm?", "When the pressure drops 240 N/mm remains, is it still elastic?", "Is it still elastic if we drop 240 N/mm on it?", "Is it still elastic now that we reduced the load 240 N/mm will be the limit?"]) assert.match(heading(question), /^(?!Yes|No\b).*may be the whole load, or a change of the load stated\./, question);
  // measured from another load, or a share or a number with no unit: no Yes and no No
  for (const words of ["at 40 N/mm below the elastic limit", "at 40 N/mm less than 300 N/mm", "if we take 40 off the load", "with 40 more", "if we take 40 % off the load", "if we knock a third off the load"]) assert.doesNotMatch(heading(`Is it still elastic ${words}?`), /^(?:Yes|No)\b/, words);
});

test("a Yes or a No is of the thing asked, and of the elastic limit and another thing together both are said with neither", () => {
  for (const [question, says] of [
    ["Does the adhesive yield at 240 N/mm before the repair breaks?", "The elastic limit is reached and the bond has not let go at 240 N/mm"],
    ["Does the adhesive stay elastic at 240 N/mm before the patch comes off?", "The elastic limit is reached and the bond has not let go at 240 N/mm"],
    ["Is the adhesive past its elastic limit at 150 N/mm before failure?", "The elastic limit is not reached and the bond has not let go at 150 N/mm"],
    ["Does the repair carry 240 N/mm elastically?", "The elastic limit is reached and the repair carries 240 N/mm"],
    ["Does the bond let go or yield at 240 N/mm?", "The elastic limit is reached and the bond has not let go at 240 N/mm"],
    ["Does the repair carry 900 N/mm before a ply breaks?", "Plies have cracked at 900 N/mm"],
    ["Does the bond let go at 900 N/mm before the plies break?", "The bond has not let go at 900 N/mm"],
    ["Is the adhesive permanently deformed at 240 N/mm before the repair breaks?", "The bond has not let go at 240 N/mm"],
    ["Is the bond damaged at 240 N/mm?", "The bond has not let go at 240 N/mm"],
    ["Does the repair avoid yielding at 240 N/mm?", "The elastic limit is reached at 240 N/mm"],
    ["Does the glue cease to be elastic at 240 N/mm?", "By hand: past its elastic limit at 240 N/mm"],
    ["Does the repair hold 260 N/mm harmlessly?", "The repair carries 260 N/mm"],
    ["Does the repair take 260 N/mm with the glue unyielded?", "The repair carries 260 N/mm"],
    ["Is the glue changed for good at 260 N/mm? Does the bond let go?", "The bond has not let go at 260 N/mm"],
    ["Does the bond avoid letting go at 240 N/mm?", "The bond has not let go at 240 N/mm"],
    ["Is the bond free of softening at 240 N/mm?", "The bond has begun to soften at 240 N/mm"],
  ]) assert.equal(ask("repair-plies", question).heading, says, question);
  assert.ok(whole(ask("repair-plies", "Does the adhesive yield at 240 N/mm before the repair breaks?")).includes("By hand, the adhesive reaches its elastic limit in shear at 237.1 N/mm."));
  for (const [question, says] of [["Does the bond let go at 240 N/mm?", /^No: the bond has not let go/], ["Does the bond soften at 240 N/mm?", /^Yes: the bond has begun to soften/], ["Does the repair carry 240 N/mm?", /^Yes: the repair carries/], ["Does the repair hold 900 N/mm down the span?", /^Yes: the repair carries/], ["Does the adhesive yield at 200 N/mm or not?", /^No: the elastic limit is not reached/], ["Do the fibres break at 240 N/mm?", /^No: no fibres are broken/], ["Will the bond survive 500 N/mm in the lab?", /^Yes: the bond has not let go/]] as const)
    assert.match(ask("repair-plies", question).heading, says, question);
});

test("another way of loading, or a condition the page doesn't judge, is named first with no Yes and no No, and every answer says what was worked", () => {
  const worked = "Worked for one steady pull along the strip, with the material values given and no fasteners.";
  for (const [question, says, named] of [
    ["Does the repair carry 240 N/mm in bending?", "In a pull, the repair carries 240 N/mm", "in bending"],
    ["Will the repair hold 240 N/mm under cabin pressure?", "In a pull, the repair carries 240 N/mm", "under cabin pressure"],
    ["Does the repair carry 1,000 N/mm in shear?", "In a pull, the repair carries 1,000 N/mm", "in shear"],
    ["Does the bond let go at 240 N/mm of shear flow?", "In a pull, the bond has not let go at 240 N/mm", "of shear flow"],
    ["Is it still elastic at 200 N/mm in bending?", "By hand: still elastic at 200 N/mm", "in bending"],
    ["Does the repair carry 240 N/mm with fasteners?", "The repair carries 240 N/mm", "with fasteners"],
    ["Does the adhesive yield at 200 N/mm with one ledge debonded?", "The elastic limit is not reached and the bond has not let go at 200 N/mm", "with one ledge debonded"],
    ["Does the bond let go at 240 N/mm near an edge?", "The bond has not let go at 240 N/mm", "near an edge"],
  ]) { const said = ask("repair-plies", question); assert.equal(said.heading, says, question); assert.equal(said.lines[0], `“${named}” is not judged. ${worked}`, question); }
  for (const [question, says] of [["Does the repair carry 240 N/mm from wing bending?", /^Yes: the repair carries/], ["Does the bond let go at 240 N/mm in a gust?", /^No: the bond has not let go/], ["Does the adhesive reach its elastic limit in shear at 240 N/mm?", /^Yes: the elastic limit is reached/],
    ["Can it carry 300 N/mm? Use a factor of safety of 2.", /^Yes: the repair carries 600/], ["Is it still elastic at 200 N/mm?", /^Yes, by hand/]] as const) {
    const said = ask("repair-plies", question); assert.match(said.heading, says, question); assert.ok(said.lines.includes(worked), question); assert.ok(!said.lines.some((line) => line.includes("not judged")), question);
  }
});

test("a change of the load by an amount sets no load, on the page and in a sweep: the page asks for the value", () => {
  for (const words of ["And if we add 200 N/mm?", "increase the load 40 N/mm", "plus 40 N/mm", "Apply an extra 40 N/mm", "take 40 N/mm off the load"]) {
    const ask = readRepairAsk(words);
    assert.ok(ask.route === "repair-change" && ask.change === null && /^To what value\?/.test(ask.problem ?? ""), words);
  }
  for (const words of ["Sweep the step length for the smallest repair that stays elastic with 40 N/mm more", "Find the smallest repair that holds 40 N/mm more than the load"]) {
    const ask = readRepairAsk(words);
    assert.ok(ask.route === "repair-sweep" && ask.sweep === null && /^At what load/.test(ask.problem ?? ""), words);
  }
  for (const words of ["raise the load to 200 N/mm", "pull it with 200 N/mm"]) { const ask = readRepairAsk(words); assert.ok(ask.route === "repair-change" && ask.change?.action === "set" && ask.change.value === 200, words); }
});

test("a question at a load named is still held to the repair worked, and the load names no other repair (ADR-0136 amendments 13 and 15)", () => {
  for (const words of ["at twice the load without the cover ply", "at three hundred N/mm without the cover ply", "with 40 N/mm less and with 8 steps", "at 200 N/mm in compression with a longer step", "at 200 N/mm with a bondline of 0.3 mm", "if the load rises by 200 N/mm with a bondline of 0.3 mm"])
    assert.equal(ask("repair-solved", `Is it still elastic ${words}?`).kind, "other-case", words);
  for (const question of ["will the repair take 600 N/mm with 8 steps?", "will the repair take 600 N/mm without the cover ply?", "does the bond let go at 200 N/mm with a bondline of 0.3 mm?"]) assert.equal(ask("repair-plies", question).kind, "other-case", question);
  const shear = ask("repair-solved", "What is the largest shear if we take 40 N/mm off the load?");
  assert.ok(shear.kind === "other-case" && whole(shear).includes("a load of 60 N/mm") && !whole(shear).includes("12.65"), whole(shear));
});

test("words that put another load or cause to the load are quoted and asked about, and any other word leaves the question judged at that load", () => {
  for (const words of ["with 200 N/mm to spare", "with 200 N/mm from heat as well", "when 200 N/mm joins in", "with 40 N/mm not there", "if 200 N/mm is piled on", "with 40 N/mm diverted elsewhere", "with 200 N/mm of overload",
    "at 200 N/mm plus heat", "at 200 N/mm and the gust load", "with the load and also 200 N/mm", "with 200 N/mm due to the gust", "with the gust's 200 N/mm", "with 40 N/mm carried by the stringer"]) {
    const said = ask("repair-solved", `Is it still elastic ${words}?`);
    assert.doesNotMatch(said.heading, /^(?:Yes|No)\b/, `${words}: ${said.heading}`);
  }
  for (const words of ["at 200 N/mm in flight", "at 200 N/mm of tension in the skin", "at 200 N/mm near the hole", "at 200 N/mm along x", "at 200 N/mm uniaxial load", "at 200 N/mm maximum", "when 200 N/mm acts on it", "at 200 N/mm, yes or no", "if 200 N/mm is applied to it",
    "at 200 N/mm gust load", "at 200 N/mm along the span", "at 200 N/mm in a gust", "at 200 N/mm from wing bending", "at 200 N/mm due to wing bending", "at 200 N/mm again", "at 200 N/mm right", "at 200 N/mm quasi-static", "at 200 N/mm past the hole", "at 200 N/mm assuming no damage"])
    assert.equal(ask("repair-solved", `Is it still elastic ${words}?`).heading, "Yes, by hand: still elastic at 200 N/mm", words);
  // what is quoted hides no other repair
  for (const words of ["at 200 N/mm in a gust with 8 steps", "with 200 N/mm from heat as well with 8 steps"]) assert.equal(ask("repair-solved", `Is it still elastic ${words}?`).kind, "other-case", words);
});

test("a change of the load said in an earlier message is worked as one in this message is (register VR-637)", () => {
  assert.match(ask("repair-solved", "suppose the load goes up by 200 N/mm", "is the adhesive still elastic?").heading, /^No, by hand: past its elastic limit at 300 N\/mm$/);
  assert.match(ask("repair-external", "raise the load by 50 N/mm", "is the adhesive still elastic?").heading, /^No\b.* at 150 N\/mm$/);
  assert.equal(ask("repair-plies", "what if the load goes up by 50 N/mm?", "does it hold?").heading, "Yes: the repair carries 150 N/mm");
  const shear = ask("repair-solved", "suppose the load goes up by 200 N/mm", "what is the peak shear?");
  assert.match(shear.heading, /^Worked at 100 N\/mm, not at 300 N\/mm$/);
  const half = ask("repair-solved", "say the load is 200 N/mm and then half of that", "is the adhesive still elastic?");
  assert.ok(!`${half.heading} ${half.lines.join(" ")}`.includes("100 N/mm more"), half.lines.join(" "));
});

// the example held at 300 N/mm, past the 237.1 N/mm its adhesive stays elastic to: any Yes below 300 N/mm would hide it (amendment 18)
const SAID_BEFORE = ["set the peel fracture energy to 0.3 N/mm", "GIc is 0.3 N/mm and GIIc is 1.2 N/mm", "peel strength 5 N/mm", "is it still elastic at 100 N/mm?", "find the smallest repair for 60 N/mm", "which overlap stays elastic at 60 N/mm?",
  "the load was 50 N/mm before", "in service the panel carries 100 N/mm", "reduce the load to 50 N/mm", "suppose 50 N/mm", "half the load", "what happens at 40 N/mm?", "a hoist pulls 20 N/mm", "the limit load is 100 N/mm and the ultimate load is 150 N/mm", "our last repair held 90 N/mm"];

test("whatever was said before, a plain question is judged at the repair's own load or above it", () => {
  for (const before of SAID_BEFORE) for (const question of ["is it still elastic?", "does it yield?", "does the bond let go?", "does a ply break?"]) {
    const { heading } = ask("repair-past-limit", before, question), at = /at (−?[\d,.]+) N\/mm/.exec(heading), words = `${before} / ${question}: ${heading}`;
    if (/^(?:Yes|No)\b/.test(heading)) assert.ok(at && Math.abs(Number(at[1].replace(/,/g, "").replace("−", "-"))) >= 300, words);
  }
  assert.equal(ask("repair-past-limit", "reduce the load to 50 N/mm", "is it still elastic?").heading, "No, by hand: past its elastic limit at 300 N/mm");
});

test("an earlier load the answer is not judged at is named, and one that asks more of the repair still counts", () => {
  const less = whole(ask("repair-past-limit", "the load is 50 N/mm", "is it still elastic?"));
  assert.match(less, /50 N\/mm/);
  assert.match(less, /not judged at that/);
  assert.match(ask("repair-solved", "it must take 1,400 N/mm", "is it still elastic?").heading, /^No, by hand: past its elastic limit at 1,400 N\/mm$/);
});

test("a question that points back is judged at the load said, and says what the repair's own load does", () => {
  for (const words of [["the load is 200 N/mm", "is it still elastic at that load?"], ["is it still elastic?", "and at 200?"], ["is it still elastic at 300 N/mm?", "what about 200 N/mm?"], ["is it still elastic at 200 N/mm?"]]) {
    const said = ask("repair-past-limit", ...words);
    assert.equal(said.heading, "Yes, by hand: still elastic at 200 N/mm", words.join(" / "));
    assert.match(whole(said), /The repair's own load is 300 N\/mm: .*237\.1/, words.join(" / "));
  }
  assert.match(ask("repair-past-limit", "the load is 200 N/mm", "what had failed by then?").heading, /^(?!Yes|No)|300/);
});

test("a fracture energy is offered as no change of the load", () => {
  for (const words of [["with GIc = 0.3 N/mm, is it still elastic?"], ["the toughness is 0.3 N/mm", "is it still elastic?"]]) assert.doesNotMatch(whole(ask("repair-past-limit", ...words)), /(?:at|to) 0\.3 N\/mm/, words.join(" / "));
});

test("a load beside an energy's word is not lost, and a figure taken for an energy is said (amendment 18)", () => {
  for (const said of ["GF skin, 300 N/mm", "with the high toughness film, 300 N/mm", "the energy absorbing floor puts 300 N/mm into the skin", "GIc 0.3 N/mm, 300 N/mm", "toughness was checked, so now 300 N/mm", "loaded to 300 N/mm for toughness"])
    assert.equal(ask("repair-solved", said, "is it still elastic?").heading, "No, by hand: past its elastic limit at 300 N/mm", said);
  assert.match(whole(ask("repair-solved", "GIc is 0.3 N/mm", "is it still elastic?")), /Read as a fracture energy or a peel strength, and not as a load: 0\.3 N\/mm\./);
  const either = ask("repair-past-limit", "is the adhesive still elastic if the toughness, after ageing, is 0.3 N/mm?");
  assert.doesNotMatch(either.heading, /^(?:Yes|No)\b/);
  assert.match(whole(either), /Is 0\.3 N\/mm a load or a fracture energy\?/);
});

test("the largest load said stands behind a smaller one of another kind, and one put right is named", () => {
  assert.equal(ask("repair-solved", "the ultimate load is 400 N/mm", "the limit load is 90 N/mm", "is it still elastic?").heading, "No, by hand: past its elastic limit at 400 N/mm");
  assert.equal(ask("repair-solved", "the ultimate load is 270 N/mm", "the limit load is 180 N/mm", "is it still elastic?").heading, "No, by hand: past its elastic limit at 270 N/mm");
  const right = ask("repair-solved", "the load is 400 N/mm", "the load is 200 N/mm", "is it still elastic?");
  assert.equal(right.heading, "Yes, by hand: still elastic at 200 N/mm");
  assert.match(whole(right), /“the load is 400 N\/mm”\. This answer is not judged at that/);
  assert.doesNotMatch(whole(ask("repair-solved", "the ultimate load is 400 N/mm", "forget that", "is it still elastic?")), /400/);
});

test("a larger load said as a multiple, a change or a range is judged at, asked about or named, never passed over", () => {
  const limit = "the limit load is 90 N/mm", then = "is it still elastic?";
  assert.equal(ask("repair-solved", "the ultimate load is 4 times the load", limit, then).heading, "No, by hand: past its elastic limit at 400 N/mm");
  assert.equal(ask("repair-solved", "the ultimate load is 300 N/mm more than the load", limit, then).heading, "No, by hand: past its elastic limit at 400 N/mm");
  for (const said of ["the ultimate load is 3 times the limit load", "the ultimate load is between 300 and 400 N/mm", "the design load is several times the load", "the ultimate load is much higher than the load"]) {
    const found = ask("repair-solved", said, limit, then);
    assert.doesNotMatch(found.heading, /^(?:Yes|No)\b/, said);
    assert.ok(whole(found).includes(`Which load do you mean by “${said}”?`), said);
  }
  assert.match(whole(ask("repair-solved", "the load is between 300 and 400 N/mm", "the load is 150 N/mm", then)), /between 300 and 400 N\/mm”\. This answer is not judged at that/);
  assert.equal(ask("repair-solved", "the panel sees 350 N/mm", limit, then).heading, "No, by hand: past its elastic limit at 350 N/mm");
});

test("a small figure beside a crack's words is asked about, and an energy keeps its own number", () => {
  for (const question of ["is it still elastic when mode I gives 0.3 N/mm?", "does it stay elastic with 0.3 N/mm to open the crack?", "is it still elastic if it takes 0.3 N/mm to split it?"]) {
    const found = ask("repair-past-limit", question);
    assert.doesNotMatch(found.heading, /^(?:Yes|No)\b/, question);
    assert.match(whole(found), /Is 0\.3 N\/mm a load or a fracture energy\?/, question);
  }
  assert.equal(ask("repair-past-limit", "is it still elastic at 5 N/mm?").heading, "Yes, by hand: still elastic at 5 N/mm");
  assert.match(whole(ask("repair-solved", "is it still elastic at 0.3 N/mm fracture energy?")), /a fracture energy of 0\.3 N\/mm/);
});

test("no Yes stands beside a load said before that is left out in silence, however it was said", () => {
  const limit = "the limit load is 90 N/mm", then = "is it still elastic?";
  for (const said of ["ultimate: 300-400 N/mm", "the ultimate load is three hundred N/mm", "the load could triple in a gust", "gusts add 250 N/mm", "it carries between 300 and 400 N/mm", "the ultimate load is 400", "35 kN over the 100 mm width", "8000 lbf at ultimate", "700 MPa in the skin at ultimate", "50 ksi in the skin at ultimate", "the far-field stress is 90 ksi", "What matters is the 350 N/mm load", "Will see 350 N/mm in a crash", "is loaded to 350 N/mm in a crash", "can see 350 N/mm in a crash", "The skin takes 350 N/mm, right?", "350 N/mm at ultimate?", "isn't the ultimate load 350 N/mm?", "find the smallest repair for 300 N/mm, because that is my load"])
    for (const talk of [[said], [said, limit]]) {
      const found = ask("repair-solved", ...talk, then);
      assert.ok(!/^(?:Yes|No)\b/.test(found.heading) || found.lines.some((line) => line.includes(said.replace(/\?$/, ""))), `${talk.join(" / ")}: ${found.heading}`);
    }
  assert.doesNotMatch(ask("repair-solved", "the panel sees between 300 and 400 N/mm", then).heading, /^(?:Yes|No)\b/);
  for (const said of ["the best estimate of the load is 350 N/mm", "the smallest load it sees is 350 N/mm", "the sweep showed a load of 350 N/mm", "the best patch must hold 350 N/mm"]) assert.equal(ask("repair-solved", said, then).heading, "No, by hand: past its elastic limit at 350 N/mm", said);
  // what the answer names already or was taken back is not told again; a load asked about before is, for a load can be stated with a question mark
  assert.match(whole(ask("repair-solved", "is it elastic at 150 N/mm?", then)), /not judged at here: “is it elastic at 150 N\/mm”/);
  for (const talk of [["the load is 100 N/mm"], ["the load is 400 N/mm", "forget that"], ["GIc is 0.3 N/mm"], ["the overlap is 12.5 mm"], ["the adhesive modulus is 1000 MPa"]])
    assert.doesNotMatch(whole(ask("repair-solved", ...talk, then)), /Also said before/, talk.join(" / "));
});

test("a figure of a mode is a crack's energy, and no load is offered for it", () => {
  for (const question of ["And with 0.4 N/mm in mode I?", "with 0.4 N/mm for mode II, is the adhesive still elastic?", "with a mode II value of 0.4 N/mm is it still elastic?", "and at 0.4 N/mm for the crack?", "With mode I at 0.4 N/mm is it still elastic?"]) assert.doesNotMatch(whole(ask("repair-past-limit", question)), /load set to|elastic at 0\.4/, question);
});
