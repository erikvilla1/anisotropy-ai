import assert from "node:assert/strict";
import { test } from "node:test";
import { askedLevel, askForNumber, quantitiesIn } from "../lib/asked-level";
import { changeOfLoad, changesOfLoad } from "../lib/load-change";

// A change of load is a difference from the load held, never a load (ADR-0099 amendment 20; register VR-772)
const read = (words: string) => { const [q] = quantitiesIn(words); assert.ok(q, words); return changeOfLoad(words, q.at, q.end); };
const ADDED = ["Does it hold if I raise the load by 5 kN?", "if the load goes up by about 5 kN", "if the load is increased by 5 kN", "if I raise the load 5 kN", "if the load goes up 5 kN", "with the load 5 kN higher", "with 5 kN more", "with 5 kN more load", "with an extra 5 kN",
  "with another 5 kN", "with the load plus 5 kN", "at the load + 5 kN", "if I add 5 kN", "with 5 kN on top", "with 5 kN more than now", "with 5 kN more than the load", "with a 5 kN increase", "with an increase of 5 kN", "with an increase in load of 5 kN", "at 5 kN above the limit load", "5 kN over the limit", "if the load is up by 5 kN", "if I raise the load by up to 5 kN", "if I increase the pull by 0.5 mm",
  "if I bump the load up by 40 N/mm", "if I put 5 kN more on it", "if I pull 5 kN harder", "if the pressure rises by 10 kPa", "with 5 kN of load added"];
const TAKEN = ["if I reduce the load by 5 kN", "if the load drops by 5 kN", "if I take 40 N/mm off the load", "if I take 40 N/mm off", "with 5 kN less", "with the load minus 5 kN", "with 5 kN removed", "if I lower the load 5 kN", "with a 5 kN reduction", "with a drop of 5 kN", "at 5 kN below the load", "5 kN under the limit load", "if I bring the load down by 5 kN"];
const LOADS = ["Does it hold 5 kN?", "Does it hold at 5 kN?", "if I raise the load to 5 kN", "if the load goes up to 5 kN", "if I pull it by 0.5 mm", "if I stretch it by 0.5 mm", "if the grips move by 0.5 mm", "Can it take 5 kN?", "with a load of 5 kN", "with 5 kN or more", "with more than 5 kN", "with less than 5 kN",
  "with up to 5 kN", "loaded by 5 kN", "a force of 5 kN on it", "if I increase the load from 5 kN to 12 kN", "is a lower load of 5 kN fine", "Does it hold 5 kN and by how much?", "with 5 kN over the width", "if I put 5 kN on it", "if it takes 5 kN", "is 5 kN more than it can take?", "is 5 kN less than the limit?", "Does it hold 5 kN under tension?", "at 5 kN under a pull", "Is it safe at the lower 5 kN load?", "when the load exceeds 5 kN", "Is 5 kN below the failure load?", "at 5 kN under limit load", "at 5 kN under this load case", "The load is 5 kN under tension.", "Does it hold up 5 kN?", "The part must hold up 5 kN", "when I increase the pull up to 5 kN", "when the load is raised up to 5 kN", "The load is increased up to 5 kN", "with a load of 5 kN off centre", "when loaded to 5 kN off axis", "if I apply 5 kN"];
for (const words of ADDED) test(`added: ${words}`, () => assert.equal(read(words), 1));
for (const words of TAKEN) test(`taken off: ${words}`, () => assert.equal(read(words), -1));
for (const words of LOADS) test(`a load: ${words}`, () => assert.equal(read(words), null));

test("a question at a load changed by an amount is judged at no level, and is asked for the load it comes to", () => {
  const level = askedLevel("Does it hold if I raise the load by 5 kN?");
  assert.deepEqual([level.unread, level.quantities], ["5 kN more", []]);
  assert.match(askForNumber(level)!, /^“5 kN more” is a change/);
  assert.equal(askedLevel("Does it hold if I take 40 N\/mm off the load?").unread, "40 N/mm less");
  assert.equal(askedLevel("Does it hold if I raise the load by 10%?").times, 1.1);
  assert.equal(askedLevel("Does it hold if I raise the load to 5 kN?").unread, null);
});

// The repair's own unit, and what the amount is measured from: the load held, or something else, where no load is known (ADR-0136 amendment 15)
const perWidth = changesOfLoad(String.raw`[0-9]+\s*N/mm`);
const MORE = [
  "if we go 25 N/mm higher", "if the load gets 25 N/mm bigger", "with 25 N/mm more load", "with 25 N/mm of extra load", "if someone adds 25 N/mm", "after adding another 25 N/mm",
  "if the load climbs 25 N/mm", "if the load climbs by 25 N/mm from here", "when the tension rises 25 N/mm", "with a further 25 N/mm", "with 25 N/mm added", "with 25 N/mm added to the load",
  "at 25 N/mm over the load", "at 25 N/mm beyond the stated load", "if we step the load up 25 N/mm", "if we increase it by a further 25 N/mm", "for a 25 N/mm increase",
  "for a 25 N/mm increase in load", "for a 25 N/mm rise", "if the load has gone up by 25 N/mm", "if it sees 25 N/mm on top of the load", "if the load were to increase by 25 N/mm",
  "if I add on 25 N/mm", "if we load it by 25 N/mm more", "if we load it 25 N/mm more", "by adding 25 N/mm", "with the load increased by 25 N/mm", "with the load 25 N/mm higher than stated",
  "with the load 25 N/mm up", "if the load exceeds the stated one by 25 N/mm", "if we overload it by 25 N/mm", "if we overshoot by 25 N/mm", "if the load was larger by 25 N/mm",
  "if the load is higher by 25 N/mm", "if the load rises by 40 N/mm", "if the load is raised by 40 N/mm", "if we raise the load by 40 N/mm", "if I put 40 N/mm more on it",
  "if we add 40 N/mm to the load", "at 40 N/mm more", "at 40 N/mm more than the load", "at 40 N/mm more than now", "with 40 N/mm extra", "with an extra 40 N/mm", "with another 40 N/mm on top",
  "at the load plus 40 N/mm", "if the load goes up by 40 N/mm", "if the load goes up 40 N/mm", "if the load is up 40 N/mm", "if the load is 40 N/mm higher", "if we pull 40 N/mm harder",
  "with an increase of 40 N/mm", "with an increase in load of 40 N/mm", "if I bump the load up by 40 N/mm", "if the applied load increases by 40 N/mm", "40 N/mm above the load",
  "40 N/mm over the stated load", "with the load + 40 N/mm", "if 40 N/mm is added", "if we put 40 N/mm on top", "if the load were 40 N/mm greater", "with an additional load of 40 N/mm",
  "if the pull grows by 40 N/mm", "if it carries 40 N/mm more", "if we up the load by 40 N/mm", "if the load is increased by about 40 N/mm",
];
const LESS = [
  "if we go 25 N/mm lower", "if the load gets 25 N/mm smaller", "with 25 N/mm less load", "if we relax the load by 25 N/mm", "if we let 25 N/mm off", "after taking off 25 N/mm",
  "after taking 25 N/mm off the load", "if we drop 25 N/mm off the load", "if we drop 25 N/mm", "if the load shrinks by 25 N/mm", "if we slacken it by 25 N/mm", "for a 25 N/mm decrease",
  "for a 25 N/mm drop in load", "for a 25 N/mm reduction", "if the load has come down by 25 N/mm", "if we subtract 25 N/mm from the load", "if we pull 25 N/mm less", "if we pull less by 25 N/mm",
  "if we unload it by 25 N/mm", "if the load were to fall by 25 N/mm", "with the load 25 N/mm down", "with the load 25 N/mm lower than stated", "if the load is lower by 25 N/mm",
  "if the load is less by 25 N/mm", "if we deduct 25 N/mm", "if I bring the load down by 25 N/mm", "if I bring the load down 25 N/mm", "with the load brought down 25 N/mm",
  "if we get 25 N/mm off the load", "if we get the load down by 25 N/mm", "if we cut 25 N/mm from it", "if we cut 25 N/mm", "minus 25 N/mm", "if we chop 25 N/mm off",
  "if the load is short by 25 N/mm", "if the load is 25 N/mm short", "if we dial back the load by 25 N/mm", "if I take the load down by 25 N/mm", "if I take the load down 25 N/mm",
  "if we decrease the load 25 N/mm", "if we slice 25 N/mm off of it", "if the wind takes 25 N/mm off", "if 25 N/mm of the load goes away", "if we take 40 N/mm off the load", "if we take 40 N/mm off",
  "if we take off 40 N/mm", "if we took 40 N/mm away", "if I knock 40 N/mm off the load", "if we shave 40 N/mm off it", "if we cut the load by 40 N/mm", "if 40 N/mm comes off the load",
  "if 40 N/mm is taken off the load", "with 40 N/mm off the load", "with 40 N/mm less", "at 40 N/mm less than the load", "at 40 N/mm below the load", "at 40 N/mm under the stated load",
  "if the load is 40 N/mm lower", "if the load drops by 40 N/mm", "if the load drops 40 N/mm", "if the load falls by 40 N/mm", "if we reduce the load by 40 N/mm", "if we lower the load by 40 N/mm",
  "with the load down by 40 N/mm", "with the load down 40 N/mm", "at the load minus 40 N/mm", "at the load less 40 N/mm", "if we remove 40 N/mm from the load", "if we remove 40 N/mm",
  "if we subtract 40 N/mm", "with a drop of 40 N/mm", "with a reduction in load of 40 N/mm", "with a reduction of 40 N/mm", "if we ease the load by 40 N/mm", "if we back off 40 N/mm",
  "if we back the load off by 40 N/mm", "if we trim 40 N/mm from the load", "if we dropped the load by 40 N/mm", "with the load - 40 N/mm", "if the load were 40 N/mm lighter",
  "if it loses 40 N/mm of load", "if we lose 40 N/mm of the load", "with 40 N/mm of the load removed", "with 40 N/mm of load taken off", "once 40 N/mm has been taken off",
  "when 40 N/mm has come off", "if I dial the load down by 40 N/mm", "if I dial it back by 40 N/mm", "40 N/mm short of the load",
];
const OF_ANOTHER = [
  "at 25 N/mm beyond its elastic limit", "if we take 25 N/mm off that limit", "at 25 N/mm less than 300 N/mm", "25 N/mm over the peel limit", "at 25 N/mm more than it yields at",
  "at 40 N/mm below the elastic limit", "at 40 N/mm above the limit", "at 200 N/mm more than 300 N/mm", "40 N/mm less than the bond load", "if we take 40 N/mm off the elastic limit",
  "40 N/mm under what the bond carries", "40 N/mm past the elastic limit",
];
const THE_LOAD = [
  "if the load falls to 25 N/mm", "if the load drops down to 25 N/mm", "if we cut the load to 25 N/mm", "if we raise the load up to 25 N/mm", "if the load is increased from 25 N/mm",
  "if the load goes up to 25 N/mm", "with a pull of 25 N/mm", "when pulled at 25 N/mm", "if it is loaded to 25 N/mm", "if we load it with 25 N/mm", "if we apply a load of 25 N/mm", "at just 25 N/mm",
  "at only 25 N/mm", "at about 25 N/mm", "at 25 N/mm of pull", "if I say the load is 25 N/mm", "does the bond let go before 25 N/mm", "or does it come apart at 25 N/mm",
  "does the patch come off at 25 N/mm", "does the cover peel off at 25 N/mm", "does the patch lift off at 25 N/mm", "does it break away at 25 N/mm", "does it go down at 25 N/mm",
  "does it hold up at 25 N/mm", "does it hold up under 25 N/mm", "does it stand up to 25 N/mm", "is it past the limit with 25 N/mm", "will 25 N/mm take the patch off",
  "does 25 N/mm pull the patch off", "does 25 N/mm knock the patch off", "with 25 N/mm put on it", "at 25 N/mm with the cover ply removed", "at 25 N/mm if a ply is taken off",
  "at 25 N/mm less the cover ply", "at 25 N/mm without peel", "at 25 N/mm, more or less", "at 25 N/mm or so", "at 25 N/mm once more", "at 25 N/mm any more", "at 25 N/mm any longer",
  "at 25 N/mm on the way down", "does the bond still have more to give at 25 N/mm", "at 25 N/mm rather than less", "at 40 N/mm", "at a load of 40 N/mm", "if the load is 40 N/mm",
  "if the load rises to 40 N/mm", "if we take the load to 40 N/mm", "if we take the load down to 40 N/mm", "if we take 40 N/mm", "will the repair take 40 N/mm", "does it carry 40 N/mm",
  "does it carry more than 40 N/mm", "does it hold up to 40 N/mm", "if the load is reduced to 40 N/mm", "if we lower it to 40 N/mm", "if we put 40 N/mm on it", "if I pull it with 40 N/mm",
  "40 N/mm or more", "40 N/mm or less", "at no more than 40 N/mm", "at less than 40 N/mm", "over 40 N/mm", "under 40 N/mm", "under a load of 40 N/mm", "does it fail under 40 N/mm",
  "at 3 times 40 N/mm", "does the bond let go at 40 N/mm", "is it over the limit at 40 N/mm", "what is the extra margin at 40 N/mm", "if we apply 40 N/mm to the repair", "set the load to 40 N/mm",
  "raise the load to 40 N/mm", "does the load get up to 40 N/mm", "if it is under 40 N/mm of tension", "when the load comes to 40 N/mm", "with 40 N/mm on the repair",
  "is it still elastic with 40 N/mm of load", "does it stay below the limit at 40 N/mm", "is the shear lower at 40 N/mm",
];
for (const [words, sign] of [...MORE.map((w) => [w, 1] as const), ...LESS.map((w) => [w, -1] as const)]) test(`a change of the load held: ${words}`, () => {
  const change = perWidth(`Is it still elastic ${words}?`);
  assert.deepEqual([change?.sign, change?.from], [sign, "load"]);
});
for (const words of OF_ANOTHER) test(`measured from something else: ${words}`, () => assert.equal(perWidth(`Is it still elastic ${words}?`)?.from, "other"));
for (const words of THE_LOAD) test(`the load itself: ${words}`, () => assert.equal(perWidth(`Is it still elastic ${words}?`), null));

// What stands before a load says what it is: at, to or of its amount it is the load itself, and "down", "lower", "from", "off" or "taken" behind it belong to
// what follows. Read as a change, 240 N/mm down the span would be judged at 40 N/mm of the 280 held (register VR-861)
const amounts = changesOfLoad(String.raw`[0-9]+\s*N/mm`);
const WHOLE = [
  "if the skin takes 240 N/mm from bending", "if the skin takes 240 N/mm from the wing bending", "if the panel takes 240 N/mm from cabin pressure", "if the panel gets 240 N/mm from a gust",
  "if the panel gets 240 N/mm from the stringers", "if the patch gets 240 N/mm from the skin", "if the patch takes 240 N/mm from the skin", "if the patch takes 240 N/mm out of the skin",
  "if the skin pulls 240 N/mm from the spar", "if we pull 240 N/mm from both ends", "if we pull 240 N/mm from the left end", "if we get 240 N/mm out of the test machine",
  "if the grips pull 240 N/mm away from the hole", "if the repair has to take 240 N/mm from the wing", "when the skin takes 240 N/mm from the pull-up", "at 240 N/mm away from the hole",
  "at 240 N/mm down the span", "at 240 N/mm down the panel", "at 240 N/mm down the middle", "at 240 N/mm under the wing", "at 240 N/mm under the fuselage", "at 240 N/mm below the window",
  "at 240 N/mm lower skin load", "at 240 N/mm lower surface tension", "at 240 N/mm out of the wing box", "at 240 N/mm off the centre of the panel", "at 240 N/mm off the test rig",
  "with 240 N/mm down each side", "with 240 N/mm down the skin", "with 240 N/mm under the door frame", "with 240 N/mm taken by the skin", "with 240 N/mm taken up by the skin",
  "at 240 N/mm taken from the load table", "at 240 N/mm taken from the stress report", "at 240 N/mm taken as the design load", "if 240 N/mm is taken by the patch",
  "once 240 N/mm is taken up", "at the 240 N/mm taken in the hand calculation", "at 240 N/mm down at the root", "at 240 N/mm along the lower skin", "at 240 N/mm on the lower cover",
  "at 240 N/mm from the flap track", "at 240 N/mm out near the tip", "at 240 N/mm over the door cut", "at 240 N/mm across the lower step", "at 240 N/mm up at the tip",
  "at 240 N/mm up the span", "at 240 N/mm less than a metre from the root", "at 240 N/mm higher up the wing", "at 240 N/mm lower down the wing", "at 240 N/mm short term",
  "at 240 N/mm over ten seconds", "at 240 N/mm under a slow pull", "at 240 N/mm off a hydraulic jack", "at 240 N/mm away from the edge", "at 240 N/mm gone over twice by hand",
  "at the lower 240 N/mm case", "at the reduced 240 N/mm", "at the higher 240 N/mm", "under 240 N/mm down the middle of the panel", "when it is pulled at 240 N/mm down its length",
  "when the load goes to 240 N/mm down the span", "if the load drops to 240 N/mm from the gust case", "if the load is raised to 240 N/mm over the wing",
  "if the wing skin takes 240 N/mm from lift", "if the lower skin sees 240 N/mm from fuel weight", "if the panel feels 240 N/mm out of the wing root",
  "if the joint carries 240 N/mm from the spar", "if the actuator puts 240 N/mm on it", "if the machine pulls 240 N/mm down the coupon", "if the clamps pull 240 N/mm from each side",
  "if it sees 240 N/mm taken over the panel width", "with 240 N/mm down the span", "with 240 N/mm over the lower skin", "with 240 N/mm on the panel", "with 240 N/mm pulling from the left",
  "with a pull of 240 N/mm down the span", "for a load of 240 N/mm down the span", "at a load of 240 N/mm from the lower table", "at a line load of 240 N/mm down the skin",
  "at 240 N/mm removed from the hole", "at 240 N/mm, down from 300 last year", "at 240 N/mm lower wing skin tension", "if the lower skin is loaded by 240 N/mm",
  "if the cut panel is pulled by 240 N/mm",
];
for (const words of WHOLE) test(`the load itself: ${words}`, () => assert.equal(amounts(`Is it still elastic ${words}?`), null));
test("a word that may be either gives no load to work from", () => {
  for (const words of ["with a load of 240 N/mm lower than usual", "when it takes 240 N/mm off the wing", "if the load is 240 N/mm less rounding"]) assert.equal(amounts(`Is it still elastic ${words}?`)?.from, "other", words);
});

// Words that describe the load may stand between, and a noun of change behind it may be its name (register VR-872)
const DESCRIBED = [
  "at a slightly lower 240 N/mm", "at a much lower 240 N/mm", "at a slightly reduced 240 N/mm", "at a much reduced 240 N/mm", "at the slightly lower 240 N/mm",
  "at a much reduced load, 240 N/mm", "at a somewhat smaller 240 N/mm", "at a far smaller 240 N/mm", "at only a reduced 240 N/mm", "at the new lower 240 N/mm",
  "at the new reduced 240 N/mm", "at our new, lower 240 N/mm", "at the now lower 240 N/mm", "if the load is a lower 240 N/mm", "if the load is the smaller 240 N/mm",
  "with a new lower load 240 N/mm", "for reduced load 240 N/mm", "for the reduced load case 240 N/mm", "at 240 N/mm cut-out edge load", "at 240 N/mm cut edge load",
  "at 240 N/mm drop-test load", "at 240 N/mm drop test load", "at 240 N/mm cut from the table", "at 240 N/mm cut load", "at 240 N/mm fall-back load", "at 240 N/mm reduction load case",
  "if the reduced section carries 240 N/mm", "if the lower skin carries 240 N/mm", "if a smaller load, 240 N/mm, acts", "if the load eases to 240 N/mm",
  "if the load is relaxed to about 240 N/mm", "if the load is backed off to 240 N/mm", "when the load has dropped to about 240 N/mm", "when it has come down to 240 N/mm",
  "at 240 N/mm, down from 280 N/mm", "at 240 N/mm, down from the load stated", "at 240 N/mm instead of the load stated", "at 240 N/mm rather than the full load",
  "at 240 N/mm, less than the load stated", "at 240 N/mm, which is lower", "at 240 N/mm, lower than before", "at 240 N/mm (lower than before)", "at the recently lowered 240 N/mm",
  "at a more modest 240 N/mm", "at an even smaller 240 N/mm", "under the freshly cut 240 N/mm", "at the dropped-down 240 N/mm", "at our trimmed 240 N/mm", "for the raised 240 N/mm",
  "with the increased 240 N/mm", "with a relaxed 240 N/mm", "to the decreased 240 N/mm", "at the less severe 240 N/mm", "at the higher, 240 N/mm load", "at the lower of the two, 240 N/mm",
  "at the reduced load of 240 N/mm", "at the reduced load (240 N/mm)", "at the lower load, i.e. 240 N/mm", "at the lower load: 240 N/mm", "when it carries the reduced 240 N/mm",
  "when it sees a lower 240 N/mm", "once it takes the smaller 240 N/mm", "if it is down to a mere 240 N/mm", "if the load comes back to 240 N/mm", "if we drop it to roughly 240 N/mm",
  "if we bring it back down to 240 N/mm", "if we cut it back to 240 N/mm", "if we settle on a lower 240 N/mm", "if the lowered load is 240 N/mm", "if the reduced load is 240 N/mm",
  "if the drop load is 240 N/mm", "if the load after the cut is 240 N/mm", "at 240 N/mm drop load", "at 240 N/mm rise-and-hold load", "at 240 N/mm increase-rate load",
  "at 240 N/mm jump-start load", "at 240 N/mm cut-off load", "at 240 N/mm dip load", "at 240 N/mm step load", "at 240 N/mm step down test load", "at 240 N/mm fall arrest load",
  "at 240 N/mm cutback rating", "at 240 N/mm growth case", "at 240 N/mm raise case", "at 240 N/mm gone through twice", "at 240 N/mm lost in the noise", "at 240 N/mm shed from the flap",
  "at 240 N/mm short of nothing", "at 240 N/mm off peak", "at 240 N/mm less peel", "at 240 N/mm smaller bay", "at 240 N/mm added over the bay", "at 240 N/mm extra-wide panel",
  "at 240 N/mm more or less exactly", "at 240 N/mm further inboard", "at 240 N/mm under the lower cover", "with 240 N/mm past the last frame", "with 240 N/mm below the floor line",
  "with 240 N/mm above the door",
];
for (const words of DESCRIBED) test(`the load itself, described: ${words}`, () => assert.equal(amounts(`Is it still elastic ${words}?`), null));
// A change is worked only from a closed list of whole forms; any other reading as one is not sure, and the page asks which is meant
test("only a whole form of a change is sure", () => {
  for (const words of ["if we take 40 N/mm off the load", "if we lower the load by 40 N/mm", "if the load drops by 40 N/mm", "with 40 N/mm less than now", "with a drop of 40 N/mm", "for a 40 N/mm reduction in load", "with the load down by 40 N/mm", "at the load minus 40 N/mm", "with an extra 40 N/mm", "if a gust adds 40 N/mm"]) assert.equal(amounts(`Is it still elastic ${words}?`)?.sure, true, words);
  for (const words of ["Is it still elastic at limit load – 240 N/mm?", "Lower load 240 N/mm. Is it still elastic?", "Cut load 240 N/mm. Is it still elastic?", "Is it still elastic at the by now reduced 240 N/mm?", "Is it still elastic at a load step of 240 N/mm?", "Is it still elastic with the fairing taken away 240 N/mm acts?",
    "When the pressure drops 240 N/mm remains, is it still elastic?", "Once the fairing is taken off 240 N/mm is the load.", "Is it still elastic if we drop 240 N/mm on it?", "Is it still elastic if the stringer sheds 240 N/mm into the skin?", "Is it still elastic if the load drops 40 N/mm?", "Is it still elastic if we lower the load 40 N/mm?",
    "Is it still elastic now that we reduced the load 240 N/mm will be the limit?", "Is it still elastic with the load less 240 N/mm will act?"]) assert.equal(amounts(words)?.sure, false, words);
});
