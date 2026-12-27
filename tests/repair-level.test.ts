/** The load, or the multiple of it, a question of a repair names or an earlier message does, and the answer at it (ADR-0136 amendment 15).
 * Asked through the page's own reading, on the repairs the repository keeps; "repair-pushed" is the example pushed at 100 N/mm, solved. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { talk } from "./assistant-questions/harness";
import type { Page } from "./assistant-questions/harness";
import { readFileSync } from "node:fs";
import { isCard, questionAnswered } from "../lib/repair-card";
import type { RepairHeld } from "../lib/repair-chat";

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
    assert.doesNotMatch(whole(said), /1,164|1,169|1,321/, words.join(" / "));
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
