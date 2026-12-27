/** The factor of safety, or the multiple of the load, a question asks for is the one its answer is at, however it is said: in figures or in
 * words, inside the question or in a sentence before or after it (ADR-0099 amendment 22). The wing here was worked at an ultimate factor
 * of 1.5 on limit load; its lowest strength ratio is 1.592, the webs' lowest 1.857 and the skins' lowest in buckling 1.703. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { readWingAsk, wingElsewhere } from "../lib/wing-chat";
import { banks, talk } from "./assistant-questions/harness";

const ask = (page: string, words: string) => talk({ ask: words, kind: "yes-no", style: "plain", route: "plan", page } as never, true).said;

const LEVELS: [string, number, "factor" | "load"][] = [
  ["a safety factor of 3.5", 3.5, "factor"], ["a safety factor of three and a half", 3.5, "factor"], ["a three and a half safety factor", 3.5, "factor"], ["a factor of safety of two", 2, "factor"],
  ["an FOS of four", 4, "factor"], ["a safety factor of at least three", 3, "factor"], ["a safety factor of 1.2", 1.2, "factor"], ["a safety factor of one point two five", 1.25, "factor"],
  ["twice the limit load", 2, "load"], ["three times the limit load", 3, "load"], ["1.2 times the limit load", 1.2, "load"], ["one and a half times the limit load", 1.5, "load"],
];
const VERDICTS = ["we want L, does it pass?", "We need L. Is it ok?", "The customer asks for L; does the wing hold?", "does the wing hold with L?", "Does it pass? We need L.", "with L, is it fine for the wing to pass?"];

test("the wing: a Yes or a No is the one at the factor or the load asked for", () => {
  for (const words of VERDICTS) for (const [level, value, of] of LEVELS) {
    const question = words.replace("L", level), { heading } = ask("wing", question);
    assert.equal(heading, `${1.592 >= value ? "Yes: it holds" : "No: it fails"} at ${of === "factor" ? `a factor of safety of ${value}` : `${value} × the limit load`}`, question);
  }
});

test("the wing: a question that asks whether it fails gets its own Yes or No, said after what is wanted", () => {
  assert.equal(ask("wing", "A safety factor of three is required. Does it fail?").heading, "Yes: it fails at a factor of safety of 3");
  assert.equal(ask("wing", "I need a safety factor of 1.2. Does it fail?").heading, "No: it holds at a factor of safety of 1.2");
  assert.equal(ask("wing", "we want a safety factor of two, does the skin hold?").heading, "No: it fails at a factor of safety of 2");
  assert.equal(ask("wing", "we need 1.6 times the limit load, will the web buckle?").heading, "No: it holds at 1.6 × the limit load");
});

test("the wing: a number of the present run is not given for a factor or a load it was not worked at", () => {
  const questions = ["what is the tip deflection with L?", "what is the tip twist with L?", "what is the stress in the skin with L?", "which part fails first with L?", "what is the lowest margin with L?",
    "what load does it fail at with L?", "show me the working with L"];
  for (const words of questions) for (const [level, value] of LEVELS) {
    if (value === 1.5) continue;
    const question = words.replace("L", level);
    assert.equal(ask("wing", question).kind, "other-case", question);
  }
  // a change to try is worked at the wing's own factor, so it is not offered for another
  const wing = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf8")).wing;
  const change = readWingAsk("what should I change to make it pass with a safety factor of three?");
  assert.equal(change.route, "wing-suggest");
  assert.equal(wingElsewhere(change, wing)?.kind, "other-case");
  assert.equal(ask("wing", "what is the tip deflection at ultimate load?").heading, "Not worked at the ultimate load");
});

test("the wing: a plain question, and one of the level it was worked at, keep their answers", () => {
  const kept: [string, RegExp][] = [["does it pass?", /^Yes: passes the 34 cases run, at a factor of 1\.5$/], ["does the wing fail?", /^No: passes the 34 cases run, at a factor of 1\.5$/], ["what is the lowest margin?", /^Upper skin first: \+0\.061$/],
    ["which part fails first?", /^Upper skin first/], ["which part fails first at ultimate load?", /^Upper skin first/], ["what is the lowest margin with a safety factor of 1.5?", /^Upper skin first/],
    ["what is the tip deflection?", /^Tip deflection 212 mm/], ["what is the tip deflection at limit load?", /^Tip deflection 212 mm/], ["what is the lowest margin at 3.8 g?", /^Upper skin first/],
    ["what is the stress in the skin?", /^945\.2 MPa/], ["does the web buckle?", /^No: /], ["what is the mass?", /one side of the wing$/], ["what load does it fail at?", /^First ply failure at 1\.592/]];
  for (const [question, heading] of kept) assert.match(ask("wing", question).heading, heading, question);
});

const JUDGED = /Every margin here is at the factor of safety of 1\.5 this wing was worked at: 1\.5 × limit load\./;
const WORDINGS = ["does it pass?", "is it ok?", "does the skin hold?", "will the web buckle?", "is the wing safe to fly?", "does the web fail first?", "what is the lowest margin?", "what is the margin of the web?", "which part fails first?",
  "show me the working", "what load does it fail at?", "what is the stress in the skin?", "which failure criterion governs?", "does it hold at a factor of safety of 1.2?", "does it hold at twice the limit load?"];

test("the wing: no Yes, No or margin leaves without the factor and the load it was judged at, whatever words asked for it", () => {
  const bank = banks().flatMap((b) => b.questions).filter((q) => q.page === "wing" || q.page === "wing-caps");
  let judged = 0;
  for (const q of [...bank, ...WORDINGS.map((words) => ({ ask: words, kind: "yes-no", style: "plain", route: "plan", page: "wing" }) as never)]) {
    const { route, said } = talk(q as never, false), text = [said.heading, ...(said.lines ?? [])].join(" ");
    if (/^wing-(?:rules|strengths)$/.test(route) || !["result", "working", "reference", "part"].includes(said.kind) || !/\bmargin|^(?:Yes|No)\b/i.test(text)) continue;
    judged++;
    assert.match(text, JUDGED, (q as { ask: string }).ask);
    assert.ok(said.heading.length <= 60, said.heading);
  }
  assert.ok(judged > 35, String(judged));
  assert.equal(ask("wing", "is it ok?").heading, "Yes: passes the 34 cases run, at a factor of 1.5");
});

test("the wing: a factor or a load named in an earlier message, which it was not judged at, is said beside the answer", () => {
  const after = (earlier: string, words: string) => talk({ ask: words, after: [earlier], kind: "yes-no", style: "plain", route: "plan", page: "wing" } as never, true).said.lines!.join(" ");
  for (const words of WORDINGS.slice(0, 13)) {
    assert.match(after("We need a factor of safety of 2.", words), /You said before: “We need a factor of safety of 2”\. This answer is not judged at that\./, words);
    assert.match(after("The customer wants twice the limit load.", words), /You said before: “The customer wants twice the limit load”/, words);
    for (const own of ["We need a factor of safety of 1.5.", "what is the mass?", "It must hold ultimate load."]) assert.doesNotMatch(after(own, words), /Not judged|You said before/, `${own} ${words}`);
  }
  assert.doesNotMatch(after("We need a factor of safety of 2.", "does it hold at a factor of safety of 1.2?"), /Not judged|You said before/);
  assert.doesNotMatch(after("We need a factor of safety of 2.", "what is the mass?"), /Not judged|You said before/);
});
