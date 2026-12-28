import assert from "node:assert/strict";
import { test } from "node:test";
import { askedLevel } from "../lib/asked-level";
import { scalingAsked } from "../lib/followed-ask";
import { changesOfLoad } from "../lib/load-change";
import { talk } from "./assistant-questions/harness";

// Three kinds of question that were answered with a yes that was no answer to them (ADR-0099 amendment 27)
const said = (words: string, page: string) => talk({ ask: words, after: [], kind: "yes-no", style: "plain", route: "plan", page } as never, true).said;
const heading = (words: string, page = "results") => said(words, page).heading;
const YES_NO = /^(?:Yes|No)\b/;
const LOADS = ["5 kN", "20 kN", "twice the load", "half the load"];

for (const page of ["results", "plate-results", "bend-settled"]) {
  test(`${page}: the load it takes to break it is no question of whether it holds`, () => {
    for (const load of LOADS) for (const words of [`Does it take ${load} to break it?`, `Will it take ${load} to fail a ply?`, `Would it take ${load} to break the coupon?`, `Could it take ${load} to fail it?`, `Does it take ${load} before it fails?`, `Does it take ${load} until it breaks?`, `Does it take ${load} to load it?`,
      `Is it enough to break it at ${load}?`, `Is it ok to break at ${load}?`, `Does it fail to break at ${load}?`, `Will it survive to failure at ${load}?`, `Does it handle a breaking force of ${load}?`, `Does it take ${load}, and is that what breaks it?`]) assert.doesNotMatch(heading(words, page) ?? "", YES_NO, words);
  });
  test(`${page}: a strain too high at a multiple of the load gets no yes from a linear solve`, () => {
    for (const load of ["twice the load", "half the load", "double the load"]) for (const value of ["strain", "stress", "displacement"]) for (const words of [`Is the ${value} too much at ${load}?`, `Is the ${value} too high at ${load}?`, `Does the ${value} stay within limits at ${load}?`, `Does the ${value} stay the same at ${load}?`,
      `Does the ${value} triple at ${load}?`, `Does it tolerate the ${value} of ${load}?`, `Will the resin rupture at the ${value} of ${load}?`]) assert.doesNotMatch(heading(words, page) ?? "", YES_NO, words);
  });
}

test("the answer gives the ply that fails first and the margin at the load named", () => {
  const answer = said("Does it take 20 kN to break it?", "results");
  assert.equal(answer.heading, "Ply 4 (90°) fails first");
  assert.match(answer.lines.join(" "), /At 20 kN the coupon fails: margin of safety/);
});

test("a question of holding keeps its yes and its no beside a word of failing that is no part of what is asked", () => {
  for (const words of ["Does it take 12 kN without breaking?", "Can it take 12 kN before it breaks?", "Can it take 12 kN or does it fail?", "Is it ok at 12 kN or will it break?", "Can it carry 12 kN before first ply failure?", "Does it hold at 12 kN by the max stress failure criterion?", "Can it take 12 kN?", "Does it take 12 kN?",
    "Does it hold at 12 kN, and which ply fails first?", "Does it hold at 12 kN? Which ply fails first?", "Does it hold at 12 kN, and if not, which ply fails?", "Does it hold at 12 kN, and how close is it to failing?", "Does it hold at 12 kN, and what load would break it?", "Does it hold at 12 kN against failure?"]) assert.equal(heading(words), "Yes, the coupon holds in tension at 12 kN", words);
  assert.match(heading("Can it take 20 kN without breaking?")!, /^No, it fails/);
  assert.match(heading("Does it fail at 20 kN?")!, /^Yes, it fails/);
  assert.match(heading("Does it fail to hold 5 kN?")!, /^No, the coupon holds/);
});

const BANDS = ["±", "+/-", "+ or -", "plus or minus", "plus/minus", "give or take", "to within", "off by", "either way by", "up or down by"];
test("an amount a load may be off by is no load, on every page that judges at one", () => {
  for (const band of BANDS) {
    for (const page of ["results", "plate-results", "bend-settled"]) for (const words of [`Does it hold at the load ${band} 5 kN?`, `At the load ${band} 5 kN does it hold?`, `Does it fail at 12 kN ${band} 5 kN?`]) assert.doesNotMatch(heading(words, page) ?? "", /^(?:Yes|No)\b|at 5 kN$/, `${page}: ${words}`);
    for (const page of ["repair-plies", "repair-solved"]) for (const words of [`Does it hold at the load ${band} 40 N/mm?`, `Is it still elastic at the load ${band} 40 N/mm?`]) assert.doesNotMatch(heading(words, page) ?? "", YES_NO, `${page}: ${words}`);
  }
  assert.equal(askedLevel("Does it hold at the load ± 5 kN?").unread, "± 5 kN");
  assert.match(said("Does it hold at the load ± 5 kN?", "results").lines.join(" "), /“± 5 kN” is how far the load may be off\. Give the load it comes to/);
});

test("the words may stand behind the amount, and the amount may be a share of the load (repair and wing)", () => {
  for (const amount of ["40 N/mm", "10%"]) for (const off of [`at the load, ${amount} either way`, `at the load, ${amount} each way`, `at the load, ${amount} give or take`, `at the load, ${amount} on either side`, `at the load with a ${amount} tolerance`, `at the load with ${amount} error`, `with ${amount} of scatter in the load`,
    `if the load changes by ${amount}`, `if the load changes by ${amount} in either direction`, `if the load is ${amount} off`, `at the load, ${amount} up or down`, `within ${amount} of the load`, `at ±${amount}`, `when the load is uncertain by ${amount}`]) {
    for (const words of [`Is the adhesive still elastic ${off}?`, `Does the repair hold ${off}?`]) assert.doesNotMatch(heading(words, "repair-plies") ?? "", /^(?:Yes|No)\b|repair carries/, words);
    if (amount === "10%") assert.doesNotMatch(heading(`Does the wing hold ${off}?`, "wing") ?? "", /^(?:Yes|No)\b|miss/, off);
  }
  for (const beside of ["at the load with 40 N/mm precision", "with a 40 N/mm change in the load", "in a 40 N/mm window around the load", "with the load measured to 40 N/mm", "with 40 N/mm of slop in the load", "if the load is 40 N/mm different", "at the load, 40 N/mm one way or the other", "at the load, 40 N/mm +/-", "at the load, 40 N/mm more or 40 N/mm less"]) assert.doesNotMatch(heading(`Is it still elastic ${beside}?`, "repair-plies") ?? "", YES_NO, beside);
  for (const said of ["if the load is 40 N/mm", "if the load is backed off to 40 N/mm", "with the load at 40 N/mm", "at a load of 40 N/mm", "at 40 N/mm instead of the load stated", "at the load we expect, 40 N/mm", "at the load the customer gave, 40 N/mm", "at the load given as 40 N/mm", "at the load (40 N/mm)", "when the load finally reaches 40 N/mm", "with 40 N/mm each way"]) assert.match(heading(`Is it still elastic ${said}?`, "repair-plies")!, /^Yes, by hand: still elastic at 40 N/, said);
  for (const words of ["Does the skin meet the 10% rule?", "Does every part have 10% in each direction?", "Does the spar have 10%?", "Does the skin have 10% each way?", "Is there 10% in both directions?", "Is the 10% kept under load?"]) assert.match(heading(words, "wing")!, YES_NO, words);
  for (const words of ["Is it still elastic at 40 N/mm on each side?", "Is it still elastic at 40 N/mm more or less?"]) assert.match(heading(words, "repair-plies")!, /^Yes, by hand/, words);
});

test("the angles of a layup are no load that is off, and a load stated alone is still judged", () => {
  const read = changesOfLoad(String.raw`[0-9]+\s*kN`);
  for (const words of ["does it hold at 5 kN?", "the ±45 plies at 5 kN", "[±45/0]s at 5 kN", "does it hold 5 kN?"]) assert.equal(read(words), null, words);
  for (const words of ["Does the coupon hold at 5 kN?", "Is it good to 5 kN?"]) assert.match(heading(words)!, /^Yes, .* at 5 kN$/, words);
  assert.match(heading("Is it still elastic at 40 N/mm?", "repair-plies")!, /^Yes, by hand/);
});

test("the wing: the load it needs to fail gets no yes, and a load up by 10 % is not the 10 % rule", () => {
  for (const words of ["Does it require twice the load to fail it?", "Does the skin need twice the load to fail?"]) assert.doesNotMatch(heading(words, "wing") ?? "", YES_NO, words);
  assert.match(heading("Does it fail at twice the load?", "wing")!, /^Yes: it fails/);
  assert.doesNotMatch(heading("Does it fail to break at twice the load?", "wing") ?? "", /^Yes/); // it asks whether it stays whole
  assert.doesNotMatch(heading("Does it hold at the load varying by 10%?", "wing") ?? "", YES_NO);
  assert.match(heading("Does it meet the 10% rule?", "wing")!, YES_NO);
});

test("which questions of a changed load a linear solve decides", () => {
  for (const words of ["Does the stress double if I double the load?", "Is the strain proportional to the load?", "Does the stress in ply 4 scale to twice the load?", "Does doubling the load double the strain?", "If the load is halved does the stress halve?", "Is it still linear at twice the load?"]) assert.equal(scalingAsked(words), "exact", words);
  for (const words of ["Does the stress go up at twice the load?", "Does the stress go down at half the load?", "Does it matter if I use twice the load?"]) assert.equal(scalingAsked(words), "grows", words);
  for (const words of ["Does the stress triple if I double the load?", "Does half the load double the stress?", "Does the stress go up at half the load?", "Does the strain matter at twice the load?", "Does twice the load double the stress and break it?", "Is the stress under control at twice the load?"]) assert.equal(scalingAsked(words), null, words);
});

test("with nonlinear geometry the no is of the same questions alone", () => {
  assert.equal(heading("Does the stress double at twice the load?", "plate-followed"), "No: with nonlinear geometry it does not scale");
  assert.equal(heading("Is the stress too high at twice the load?", "plate-followed"), "With nonlinear geometry it does not scale");
});
