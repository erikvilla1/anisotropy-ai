import assert from "node:assert/strict";
import { test } from "node:test";
import { leftUnread } from "../lib/way-pulled";
import { talk } from "./assistant-questions/harness";

// A yes or a no only where the page understands the whole question (ADR-0099 amendment 20; register VR-625, VR-626)
const asked = (words: string, page = "results") => talk({ ask: words, after: [], kind: "yes-no", style: "plain", route: "plan", page } as never, true);
const ask = (words: string, page = "results") => asked(words, page).said;
const VERDICT = /\b(?:holds|fails) (?:in tension )?at\b|^(?:Yes|No)\b|\bThe (?:coupon|plate) (?:holds|fails)\b/, UNSURE = "The question may mean another case";

const ANOTHER = ["Does it hold when I pull it harder?", "Does it hold once it is pulled harder?", "Does it hold when it is pulled widthwise?", "Does it hold with the load at 45 degrees?", "Is it safe to pull it harder?",
  "Is it ok to load it harder?", "Does it hold when the load is higher?", "Does it hold under a harder pull?", "Will it survive being pulled harder?", "Does it hold should I pull it harder?", "Does it hold with 12 kN across the width?",
  "Does it hold if 12 kN is applied out of plane?", "If 12 kN is hung from the middle, does it hold?", "Does it hold with 12 kN overnight?", "Does it hold with 12 kN here?", "Does it hold at 0.5 times the load at an angle?",
  "Does it hold if I pull it twice as hard?", "Does it hold with a load along y? What about along x?", "Does it hold with this load. And one along x?", "Does it hold if I pull it. And along x?", "Does it hold? I mean when it is pulled harder.",
  "I will pull it harder. Does it hold?", "Does it hold after a ply fails?", "Does it hold at the load it fails at?", "Does it hold when I don't pull it?", "Does it hold with a crack in it?", "Does it hold my part?", "Does it hold if the load is negative?",
  "Does it hold in the 90 direction?", "Does it fail when I pull it harder?", "Does it hold with the load in the 90 plies only?", "Does it hold when pulled to failure?"];
/** Words that are each known, and make another case together: a condition is read whole. */
const TOGETHER = ["Does it hold if I support the ends?", "Does it hold if I strip a ply?", "Does it hold if something loads it?", "Does it hold if the 90 ply takes the load?", "Does it hold if we also pull it?", "Does it hold with this thickness halved?",
  "Does it hold with only the 0 plies?", "Does it hold with something on it?", "Does it hold when the load goes up?", "Does it hold if the load is applied quickly?", "Does it hold with this load and that load?", "Does it fail in any other way?", "Will it hold and last?",
  "A ply has failed. Is it still safe?", "The part is already cracked, is it safe?", "Ply 4 failed. Does it hold 12 kN?", "Which ply fails first if I support the ends?"];
for (const page of ["results", "plate-results"]) for (const words of [...ANOTHER, ...TOGETHER]) test(`${page}: no yes and no no: ${words}`, () => {
  const said = ask(words, page);
  for (const line of [said.heading, ...said.lines]) assert.doesNotMatch(line.replace(/“[^”]*”/g, ""), VERDICT, line);
});

const OWN: [string, RegExp][] = [["Does it hold with a force of 12 kN?", /^Yes, .* at 12 kN$/], ["Does it hold if 12 kN is applied?", /^Yes, .* at 12 kN$/], ["Does it hold if I put 12 kN on it?", /^Yes, .* at 12 kN$/],
  ["Does it hold if I pull it with a force of 12 kN?", /^Yes, .* at 12 kN$/], ["Does it hold if I pull it with about 12 kN?", /^Yes, .* at 12 kN$/], ["If I pull it with 20 kN, does it hold?", /^No, .* at 20 kN$/],
  ["Is it safe with a safety factor of 1.5 in tension?", /^It fails .* 1\.5$/], ...["Does it hold if I pull it?", "Does it hold if I pull it along y?", "Does it hold when I pull it, and by how much?", "Does it hold under the load I set?",
    "Does it hold under the load according to Tsai-Wu?", "Does it hold when pulled at both ends?", "Does it hold when I pull it or not?", "Will it break under the load, and if so where?", "Does it hold as it is?", "Does the part break, and by how much does it hold?",
    "Does it fail in the matrix?", "Does it fail by fibre failure?", "Does it hold in the tensile test?", "Does it hold everywhere?", "Does it hold for this layup?", "Does it hold according to these results?"]
    .map((words): [string, RegExp] => [words, /^(?:Yes|No), the coupon holds in tension at 1 mm, 16,?220 N$/])];
for (const [words, heading] of OWN) test(`the case solved or a load it is judged at: ${words}`, () => assert.match(ask(words).heading, heading));

test("beside words it does not know the page gives the load solved and its margin, and names the words", () => {
  const said = ask("Does it hold when I pull it harder?");
  assert.equal(said.heading, UNSURE);
  assert.match(said.lines[0], /^This page cannot tell what “when I pull it harder” would change, so it gives no yes and no no\. It is solved in tension at 1 mm, 16,?220 N\. There the margin of safety is 1\.032 \/ 1 - 1 = 0\.032\d*, by /);
  // which ply fails first is no yes or no: the ply stays the heading, and the words are named under it
  const first = ask("Which ply fails first when I pull it widthwise?");
  assert.match(first.heading, /^Ply 4 .* fails first$/);
  assert.match(first.lines[0], /^The question may mean another case: this page cannot tell what “when I pull it widthwise” would change\./);
});

test("a plate knows its own load, its axis and its way, and one that says none knows no pull", () => {
  const along = { kinds: ["tension"], axis: "y", sign: 1 } as const;
  for (const words of ["does it hold with a load along y and no load along x?", "does it hold when I pull it along +y?"]) assert.deepEqual(leftUnread(words, along), [], words);
  for (const words of ["does it hold with a load along y and one along x?", "does it hold when I pull it along -y?", "does it hold when I push it?"]) assert.notDeepEqual(leftUnread(words, along), [], words);
  assert.deepEqual(leftUnread("does it hold when I pull it?", { kinds: [] }), ["when I pull it"]);
  assert.deepEqual(leftUnread("does it hold when I pull it to 1.5 times the load?", { kinds: [] }), []); // a level of its load is compared
  const pressed = { kinds: ["bending", "a pressure", "a load across it"], axis: "z", sign: -1 } as const;
  assert.notDeepEqual(leftUnread("does it hold with no load along x and a pressure on it?", pressed), []); // which pressure is not said
  assert.deepEqual(leftUnread("does it hold with the pressure on its face?", pressed), []);
});

test("a condition put first that names the case solved is left to the reader that answers it, and is told no other case", () => {
  for (const words of ["If I pull it, does it hold?", "If I pull it along y, does it hold?"]) assert.notEqual(asked(words).route, "other-case", words);
  for (const words of ["If I pull it harder, does it hold?", "If I pull it along x, does it hold?"]) assert.equal(asked(words).route, "other-case", words);
});

test("a long message is read in a moment", () => {
  const started = Date.now();
  for (const text of ["if i pull it to the load ".repeat(500), "does it hold with the load ".repeat(500), "if the load is the load of the load ".repeat(400), "the the the ".repeat(1200), "in the ".repeat(1800)]) leftUnread(text, { kinds: ["tension"] });
  assert.ok(Date.now() - started < 4000, `${Date.now() - started} ms`);
});

test("a load raised by an amount is judged at no load", () => {
  for (const words of ["Does it hold if I raise the load by 5 kN?", "Does it hold if the load goes up by 5 kN?", "Will it break if the load is increased by 12 kN?", "Does it hold with 12 kN more?", "Does it hold if I take 5 kN off the load?", "If I raise the load by 5 kN, does it hold?", "What is the margin if I raise the load by 5 kN?"]) {
    const said = ask(words);
    for (const line of [said.heading, ...said.lines]) assert.doesNotMatch(line.replace(/“[^”]*”/g, ""), VERDICT, `${words} ${line}`);
  }
  assert.match(ask("Does it hold if the load goes up by 5 kN?").lines[0], /^“5 kN more” is a change of the load\. Give the load it comes to, .* It is solved in tension at /);
  assert.match(ask("Does it hold if I raise the load to 12 kN?").heading, /^Yes, .* at 12 kN$/);
  for (const words of ["Does it hold 12 kN under tension?", "Does it hold up 12 kN?", "Does it hold when the load is raised up to 12 kN?"]) assert.match(ask(words).heading, /^Yes, .* at 12 kN$/, words);
  assert.match(ask("Does it hold if I raise the load by 10%?").heading, /^No, .* at 1\.1 × the load$/);
});

test("a load that stays on is one held over time", () => {
  for (const words of ["Does it hold if the load stays on?", "Does it hold if the load stays there?", "Does it hold while the load stays on?", "Does it hold as long as the load is on?", "It's already broken, is it safe?"])
    for (const line of [ask(words).heading, ...ask(words).lines]) assert.doesNotMatch(line.replace(/“[^”]*”/g, ""), VERDICT, words);
  assert.match(ask("Does it hold when the load is on?").heading, /^Yes, the coupon holds/);
});

test("ok to use the page's own things does not ask whether it holds", () => {
  for (const words of ["Is it ok to use this mesh?", "Is it ok with this mesh?", "Is it ok to use this criterion?", "Is it ok to use these plies?", "Is it ok to save?", "Is it ok to share it?"]) assert.equal(asked(words).route, "ready", words);
  for (const words of ["Is it ok to pull it harder?", "Is it ok to leave it loaded?", "Is it ok to use it as a beam?"]) assert.equal(ask(words).heading, UNSURE, words);
});

test("the load a question asks for is answered, and what is told back is what was typed", () => {
  for (const words of ["What load does it fail at?", "Which load does it break at?", "What does it fail at?"]) assert.equal(ask(words).heading, "Ply 4 (90°) fails first", words);
  assert.match(ask("Does it hold after 12 kN?").lines[0], /“after 12 kN”/);
});

test("a multiple is the load's only where it counts the load, and two of them on one load are read as none", () => {
  for (const page of ["results", "hole-results", "plate-results"]) for (const words of ["Does it hold at half the load with half the plies?", "Does it hold with half the plies at half the load?", "Does it hold at half the load with a third of its layers?", "Does it hold at half the load with twice the resin?",
    "Does it hold at 0.5 times the load with half as much matrix?", "Does it fail at twice the load with 50% of the material?", "Does it hold if I use half the laminate at half the load?", "Does it hold at three times half the load?", "Does it hold at half of three times the load?",
    "Does it hold at half the load doubled?", "Does it hold at twice the load, then halved?"]) {
    const said = ask(words, page);
    for (const line of [said.heading, ...said.lines]) assert.doesNotMatch(line.replace(/“[^”]*”/g, ""), VERDICT, `${page} ${words} ${line}`);
  }
  assert.match(ask("Does it hold at twice half the load?").heading, /^Not compared at /); // asked which load is meant
  for (const [words, level] of [["Does it hold at half the load?", "0.5"], ["Does it hold at half of the applied load?", "0.5"], ["Does it hold with the load halved?", "0.5"], ["Does it hold at 50% of the total load?", "0.5"], ["Does it fail at twice the load?", "2"]])
    assert.match(ask(words).heading, new RegExp(`^(?:Yes|No), .* at ${level.replace(".", "\\.")} × the load$`), words);
});

test("the hole the result has, or its having none, is the case solved, and whatever else is told of the hole is another", () => {
  for (const words of ["Does it fail at the hole?", "Will it break at the hole?", "Does it fail at the edge of the hole?", "Does it fail because of the hole?"]) assert.match(ask(words, "hole-results").heading, /^Yes, it fails in tension at 1 mm, /, words);
  for (const words of ["Does the coupon hold with the hole?", "Does it hold with a hole?", "Does it hold around the hole?", "Does it hold with the open hole in the middle?"]) assert.match(ask(words, "hole-results").heading, /^No, it fails in tension at 1 mm, /, words);
  assert.match(ask("Is it strong enough around the hole?", "hole-results").heading, /^It fails in tension at 1 mm, /);
  assert.match(ask("Does it hold 2 kN with the hole?", "hole-results").heading, /^Yes, the coupon holds in tension at 2 kN$/);
  for (const words of ["Does it hold with no hole?", "Does the coupon hold without a hole?", "Does it hold when there is no hole?"]) assert.match(ask(words).heading, /^Yes, the coupon holds in tension at 1 mm, /, words);
  // filled, moved, a second one, or loaded by a pin
  for (const words of ["Does it hold with the hole filled?", "Does it hold with resin in the hole?", "Does it hold with the hole in the tabs?", "Does it hold with a hole? In the tabs.", "Does it hold with the hole twice as big?", "Does it hold with half the hole?", "Does it hold with the hole and a hole?", "Does it hold with the hole loaded?",
    "Does it hold with the 6 mm hole pulled at 2 kN?", "Does it hold with 2 kN at the hole?", "Does it hold with the load at the 6 mm hole?", "Does it hold with the hole with 2 kN on it?", "Does it hold when I pull it at the hole?", "Does it hold with no hole?"]) {
    const said = ask(words, "hole-results");
    for (const line of [said.heading, ...said.lines]) assert.doesNotMatch(line.replace(/“[^”]*”/g, ""), VERDICT, `${words} ${line}`);
  }
  for (const words of ["Does it hold with the hole?", "Does it fail at the hole?"]) assert.doesNotMatch(ask(words).heading, VERDICT, words); // the example has none
});

test("two loads in one question are never multiplied, and one counted from the other gets no yes and no no", () => {
  for (const page of ["results", "plate-results", "bend-settled"]) for (const [words, second] of [["Does it hold at 20 kN? And at half that?", "half that"], ["Does it hold with a force of 20 kN and at half the load?", "half the load"], ["Does it hold at half the load and at 20 kN?", "half the load"],
    ["Does it hold at 20 kN? Does it hold at half that?", "half that"], ["Does it hold at twice the load? And at twice that?", "twice that"], ["Does it hold at twice the load, then at 1.5 times that?", "1.5 times that"], ["Does it hold at 1.2 times the load and at 120% of that?", "120% of that"],
    ["Does it hold at twice the load? And at 20% more?", "20% more"]]) {
    const { heading, lines } = ask(words, page);
    assert.ok(/^Not compared at /.test(heading) && heading.endsWith(`“${second}”`), `${page} ${words} ${heading}`);
    assert.match(lines.join(" "), /Which load do you mean by/, words);
  }
  // a load that is told, and one level asked of it; and multiples that are all of the load solved
  assert.match(ask("The load is 12 kN. Does it hold at twice that?").heading, /^No, .* at 12 kN with 2 × the load$/);
  assert.match(ask("If I pull it with 12 kN, does it hold at half that?").heading, /^Yes, .* at 12 kN with 0\.5 × the load$/);
  assert.match(ask("Does it hold at half the load and at twice the load?").heading, /^No, .* at 2 × the load$/);
  assert.match(ask("Does it hold at 12 kN with a factor of 1.2?").heading, /^Yes, .* factor of safety of 1\.2$/);
  assert.match(ask("Does it hold at half the load I gave?").heading, /^Yes, .* at 0\.5 × the load$/);
});

test("a load beside a multiple is one load only in a closed list of forms, wherever the load stands", () => {
  const two = ["At 20 kN, does it hold? And at half that?", "The load is 20 kN. Does it hold? And at half that?", "We need 20 kN. Does it hold, or only at half that?", "Does it hold at 20 kN as well as half that?", "Does it hold when it goes from 20 kN to half that?",
    "The load is 20 kN. Does it hold at that value or at half that?", "The load is 20 kN. Is it safe at half that? And at the full load?", "The load is 20 kN. Does it hold at half that or all of it?", "The load is 20 kN. Does it hold as it did at half the load?",
    "Our load is 20 kN. Is the coupon safe today? It was safe at half the load.", "It took half the load. Now 20 kN. Does it hold?", "Does it hold at 20 kN with 50% less, and as is?", "Does it hold at 20 kN half the load?", "Is it safe at 20 kN with or without 50% less?",
    "20 kN: does it hold? Half that: does it hold?"];
  for (const page of ["results", "bend-settled"]) for (const words of two) assert.doesNotMatch(ask(words, page).heading, VERDICT, `${page} ${words}`);
  // counted from the first multiple, not from the load solved
  for (const words of ["Does it hold at twice the load? And if the load rises by 50%?", "Does it hold at twice the load and at a load twice as high?", "Does it hold at twice the load? And at 50% more load?", "Does it hold at twice the load? And at a load 50% higher?", "Does it hold at twice the load (and twice that)?",
    // however the first one is written (register VR-942)
    "Does it hold at 2x and at twice that?", "At 2x it holds. Does it hold at twice that?", "Does it hold at 200 percent? And at twice that?", "Does it hold at twice the full load? And at twice that?", "Does it hold at twice what I applied? And at twice that?", "Does it hold at 100% more, and at twice that?",
    "Does it hold at twice as much? And at twice that?", "Does it hold at 2x? And at half as much again?", "Does it hold at twice the load, and at 150% of that load?", "Does it hold at 2x and at that load doubled?", "Does it hold at twice the load? And at 1.5 times the same load?",
    // a bare change belongs to the level before it (register VR-955)
    "Does it hold at 2x? And if I raise it 50%?", "Does it hold at 2x? And if we go up 50%?", "Does it hold at 2x, and at +50%?", "Does it hold at 2x? And if I scale it 1.5 times?", "Does it hold at twice the load? And at 1.5 times these loads?", "Does it hold at 2x? And at its double?", "Does it hold at 2x? And at the double?"])
    assert.match(ask(words, "bend-settled").heading, /^Not compared at /, words);
  assert.doesNotMatch(ask("At 20 kN does it still hold, does it hold at half that?", "results").heading, VERDICT);
  assert.match(ask("Does it hold at half this load and at twice this load?", "bend-settled").heading, /^Yes, .* at 2 × the load$/);
  const one: [string, RegExp][] = [["Does it hold if the 8 kN load is doubled?", /^Yes, .* at 8 kN with 2 × the load$/], ["If the load is 8 kN does it hold at 1.5 times the load?", /^Yes, .* at 8 kN with 1\.5 × the load$/], ["Does it hold at 8 kN with 20% more?", /^Yes, .* at 8 kN with 1\.2 × the load$/], ["At 12 kN, does it hold at twice that?", /^No, .* at 12 kN with 2 × the load$/], ["We need 12 kN. Will it hold at half that?", /^Yes, .* at 12 kN with 0\.5 × the load$/],
    ["The load on the coupon is 12 kN: will the coupon survive half of that load?", /^Yes, .* at 12 kN with 0\.5 × the load$/], ["The customer asks for 8 kN. Does it hold at 1.5 times that?", /^Yes, .* at 8 kN with 1\.5 × the load$/], ["The load is 12 kN, does it hold at twice the load or not?", /^No, .* at 12 kN with 2 × the load$/]];
  for (const [words, heading] of one) assert.match(ask(words, "results").heading, heading, words);
});

test("a margin asked for is no level of the load: the page asks which factor of safety is meant (register VR-958)", () => {
  for (const words of ["Does it hold at twice the load with a 1.5x margin?", "Does it hold at twice the load with a 1.5x margin of safety?", "Does it hold with at least 1.5x margin at twice the load?", "Does it hold at twice the load with a margin of 1.5x?", "Does it hold at twice the load with a 1.5 load factor?", "Does it hold at twice the load with a double margin?",
    "Does it hold at 2x? And with a 50% margin?", "Does it hold at 2x by 1.5x?"]) {
    const { heading, lines } = ask(words, "bend-settled");
    assert.match(heading, /^Not compared at /, words); assert.match(lines.join(" "), /Which (?:factor of safety|load) do you mean by/, words);
  }
  for (const words of ["Does it hold at twice the load with a reserve of 50%?", "Does it hold at twice the load with 50% in hand?"]) assert.doesNotMatch(ask(words, "bend-settled").heading, VERDICT, words);
  // whatever the verb, and whatever the amount is of (register VR-967)
  for (const words of ["Can it handle twice the load with a 1.5x margin?", "Does it cope with twice the load at a 1.5x margin?", "Will it give way at twice the load with a 1.5x margin?", "Will it make it to twice the load with a 1.5x margin?", "Does it hold up at twice the load by 1.5x?", "Does it hold at twice the load with 1.5x extra?", "Does it hold at twice the load with a 1.5x ratio?",
    "Can it take twice the load with 1.5x as strong?", "Can it handle twice the load with 1.5 times what is needed?"]) assert.match(ask(words, "bend-settled").heading, /^Not compared at /, words);
  // "by" a length or a force is the pull itself, its number read whole
  for (const [words, heading] of [["Does it hold if I pull it by 0.9 mm?", /^Yes, .* at 0\.9 mm$/], ["Does it hold if I pull it by 1.5 mm?", /^No, .* at 1\.5 mm$/], ["Does it hold up if I pull it by 0.9 mm?", /^Yes, .* at 0\.9 mm$/], ["Does it hold if I pull it by one millimetre?", /^Yes, .* at 1 mm, /], ["Does it hold when the end moves by 0.9 mm?", /^Yes, .* at 0\.9 mm$/], ["Can it handle twice the load?", /^No, .* at 2 × the load$/], ["Does it make it to twice the load?", /^No, .* at 2 × the load$/]] as const) assert.match(ask(words, "results").heading, heading, words);
  assert.match(ask("Does it hold at twice the load with a 1.5x safety factor?", "bend-settled").heading, /^No, .* at 2 × the load and a factor of safety of 1\.5$/);
  assert.match(ask("Does it hold if I raise the load by 50%?", "bend-settled").heading, /^Yes, .* at 1\.5 × the load$/);
  assert.match(ask("Does it hold at twice the load, and with what margin?", "bend-settled").heading, /^Yes, .* at 2 × the load$/);
});

test("an amount the answer would not name stops the yes and the no, whatever small word follows it (register VR-976)", () => {
  for (const words of ["Does it hold at twice the load with 1.5x to failure?", "Does it hold at twice the load with 1.5 times below failure?", "Can it handle twice the load with double at every ply?", "Does it hold at twice the load and 1.5x by Tsai-Hill?", "Does it hold at twice the load with 1.5x to be safe?", "Does it hold at twice the load with 1.5x?",
    "Does it hold at twice the load on 1.5x?", "Does it hold at twice the load with a third to failure?", "Does it hold at 1.5x, 3x and 2x?", "Does it hold at 200 percent? And at 1.5 times?", "Does it hold at twice the load with 1.5x uncertainty?", "Does it hold at 2x? And with double confidence?"]) assert.match(ask(words, "bend-settled").heading, /^Not compared at /, words);
  for (const [words, heading] of [["Does it hold at 1.5x, 2x and 2.2x?", /^Yes, .* at 2\.2 × the load$/], ["Does it hold with 1.5x and with 2x?", /^Yes, .* at 2 × the load$/], ["Does it hold at half the load or twice the load?", /^Yes, .* at 2 × the load$/], ["At 2x it holds. Does it hold at 1.5x?", /^Yes, .* at 1\.5 × the load$/], ["Is the uncertainty under 2%?", /^Yes: every value followed has settled/]] as const) assert.match(ask(words, "bend-settled").heading, heading, words);
});

test("a multiple of the load that gives a multiple of something is a question of scaling, whatever the verb (register VR-976)", () => {
  for (const words of ["Does twice the load bend it twice as far?", "Does twice the load give double?", "Does twice the load double the peak?", "Does twice the pull double the force?", "Does it matter if I use twice the load?", "Does twice the load come out at double?"]) assert.equal(ask(words, "bend-settled").heading, "Yes: the solve is linear", words);
  for (const words of ["Does twice the load crush it?", "Does it make it to twice the load?", "Does it get through twice the load with a 1.5x index?", "Does twice the load leave twice the strength in hand?", "Will it give way at twice the load with double in all plies?"]) assert.notEqual(ask(words, "bend-settled").heading, "Yes: the solve is linear", words);
});

test("a word of giving in said of a stress, or an uncertainty of the result, refuses no ordinary question (register VR-979)", () => {
  for (const words of ["Does the stress scale up to twice the load?", "Is it linear up to twice the load?", "Does twice the load yield twice the stress?", "Does twice the load make it bend more?"]) assert.equal(ask(words, "bend-settled").heading, "Yes: the solve is linear", words);
  // these ask something else, or may, so they are told the solve is linear with no yes
  for (const words of ["Does the stress split evenly at twice the load?", "Is scaling allowed at twice the load?", "Does the strength stay the same at twice the load?"]) assert.equal(ask(words, "bend-settled").heading, "The solve is linear", words);
  for (const words of ["Will the coupon collapse under the stress of twice the load?", "Does it snap under the strain of twice the load?", "Does it yield at twice the load?"]) assert.doesNotMatch(ask(words, "bend-settled").heading, /^(?:Yes|No)\b/, words);
  for (const words of ["Can I trust it with 5% uncertainty?", "Is it accurate with 5% uncertainty?", "Is it correct to 5% uncertainty?", "Is there a 5% uncertainty?", "Is this right with 95% confidence?"]) assert.match(ask(words, "bend-settled").heading, /^Yes: every value followed has settled/, words);
  for (const words of ["Does it hold at twice the load with 1.5x uncertainty?", "Is it strong enough with 1.5x uncertainty?", "Will it break with 10% uncertainty on the load?"]) assert.doesNotMatch(ask(words, "bend-settled").heading, /^(?:Yes|No)\b/, words);
});

test("the hole that was solved may stand first, with its own size, or be said to be open", () => {
  assert.match(ask("At the hole, does it hold at 2 kN?", "hole-results").heading, /^Yes, .* at 2 kN$/);
  assert.match(ask("Near the hole, does it fail?", "hole-results").heading, /^Yes, it fails in tension at 1 mm, /);
  for (const words of ["Does it hold with a hole of 6 mm?", "Does it hold? The hole is open."]) assert.match(ask(words, "hole-results").heading, /^No, it fails in tension at 1 mm, /, words);
  for (const words of ["Does it hold with a hole of 6 mm at the edge?", "Does it hold with a hole of 8 mm?", "At the hole, 2 kN is put. Does it hold?"]) assert.doesNotMatch(ask(words, "hole-results").heading, VERDICT, words);
});
