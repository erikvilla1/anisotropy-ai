import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { against, asLine, checksToWarn, readOwnChecks } from "../lib/agent-checks";

// The agents' own checks said as warnings in the chat (ADR-0208 amendment 2), on the API's own answers: a repair whose shear never falls
// low in its steps (tests/fixtures/repair/exam/short-steps-answer.json) and a part whose hole sits near an edge
// (tests/fixtures/cad/exam/hole-near-edge-read.json).
const repair = JSON.parse(readFileSync("tests/fixtures/repair/exam/short-steps-answer.json", "utf8"));
const part = JSON.parse(readFileSync("tests/fixtures/cad/exam/hole-near-edge-read.json", "utf8"));
const example = JSON.parse(readFileSync("tests/fixtures/repair/example-answer.json", "utf8"));

test("a repair's checks that stand against it are said once, in the engine's own sentences, with what they are", () => {
  const found = readOwnChecks(repair.standing);
  assert.ok(found);
  const { warning, warned } = checksToWarn(found, new Set(), "repair");
  assert.ok(warning);
  assert.equal(warning.heading, "The repair's own checks: one thing to look at");
  assert.deepEqual(warning.names, ["elastic trough"]);
  assert.equal(warning.lines[0], repair.standing.checks.find((c: { name: string }) => c.name === "elastic trough").says);
  assert.match(warning.note, /do not change its numbers/);
  assert.deepEqual([...warned], ["elastic trough"]);
  // the same check still standing after a change is not said again; cleared, and back, it is
  assert.equal(checksToWarn(found, warned, "repair").warning, null);
  const cleared = checksToWarn(readOwnChecks(example.standing), warned, "repair");
  assert.equal(cleared.warning, null);
  assert.equal(cleared.warned.size, 0);
  assert.ok(checksToWarn(found, cleared.warned, "repair").warning);
});

test("a part's shape checks are said as lines of their own, a pass or a check not run never", () => {
  const { warning } = checksToWarn(readOwnChecks(part.shape), new Set(), "part");
  assert.ok(warning);
  assert.equal(warning.heading, "The part's shape: one thing to look at");
  assert.match(warning.lines[0], /^Hole H1 on W1 .* edge's\.$/);
  assert.deepEqual(against(readOwnChecks(example.standing)), []);
  assert.equal(asLine("a sentence."), "A sentence.");
});

test("an answer with no checks, or checks the page cannot read, says nothing", () => {
  assert.equal(readOwnChecks(undefined), null);
  assert.equal(readOwnChecks({ checks: [{ name: "x" }] }), null);
  assert.equal(checksToWarn(null, new Set(["x"]), "part").warning, null);
  assert.equal(checksToWarn(null, new Set(["x"]), "part").warned.size, 0);
});
