import assert from "node:assert/strict";
import { test } from "node:test";
import { quantitiesIn } from "../lib/asked-level";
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
