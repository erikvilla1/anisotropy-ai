import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { answersLater, ownRequest, type OpenQuestion } from "../lib/own-request";

// The cases and what each should do were written before the rule (VR-696)
const cases = JSON.parse(readFileSync("tests/fixtures/part-page/open-question.json", "utf8")) as {
  asks: Record<string, OpenQuestion>; alone: [string, string][]; answers: [string, string][]; later: [string, string, boolean][] };

test("while a question waits, a request about something else goes alone", () => {
  assert.deepEqual(cases.alone.filter(([open, said]) => !ownRequest(said, cases.asks[open])), []);
});

test("an answer is never taken for a request, however it is said: what is not plain is joined to the question's sentence", () => {
  assert.deepEqual(cases.answers.filter(([open, said]) => ownRequest(said, cases.asks[open])), []);
});

test("once a request went by the question, only what looks like its answer is joined to it", () => {
  assert.deepEqual(cases.later.filter(([open, said, joins]) => answersLater(said, cases.asks[open]) !== joins), []);
});
