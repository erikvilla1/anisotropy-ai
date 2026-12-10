import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readSetupSearchJob, setupChainTitle, setupRows, setupSearchLines, type SetupFound } from "../lib/design-search";

// The coupon's and plate's search on the page (ADR-0209 amendment 3), on the API's own answers (scripts/make-optimization-exam-fixtures.py,
// held by api/tests/test_setup_search.py).
const forced = JSON.parse(readFileSync("tests/fixtures/optimization/coupon-forced-setup-search.json", "utf8")).job;
const far = JSON.parse(readFileSync("tests/fixtures/optimization/coupon-far-short-setup-search.json", "utf8")).job;
const print = (value: number) => value.toFixed(2);

test("a search job is read running and done, and one done with no answer is refused", () => {
  const running = readSetupSearchJob({ ...forced, state: "running", answer: null, worked: 3, rounds: 1 });
  assert.equal(running.answer, null);
  assert.equal(running.worked, 3);
  const done = readSetupSearchJob(forced);
  assert.equal(done.answer?.best.length, 3);
  assert.throws(() => readSetupSearchJob({ ...forced, answer: null }), /could not be read/);
});

test("the setups found are said in rank with R before and after and the mass they add, under the search's own basis", () => {
  const answer = readSetupSearchJob(forced).answer!;
  const lines = setupSearchLines(answer, print);
  assert.equal(lines.heading, "3 setups do better than yours");
  assert.equal(lines.basis, answer.ranked_by);
  assert.equal(lines.rows[0].title, "Add two 0° plies");
  assert.match(lines.rows[0].line, new RegExp(`^R ${print(answer.before.factor)} → ${print(answer.best[0].judged.factor)} · 25 % more mass`));
  assert.equal(lines.rows[2].title, "Add two 0° plies, three times");
  assert.match(lines.note, /^From quick previews.*9 setups solved as quick previews in 3 rounds, at most 40\.$/);
});

test("a search that finds nothing that holds says so and still offers the closest", () => {
  const answer = readSetupSearchJob(far).answer!;
  const lines = setupSearchLines(answer, print);
  assert.equal(answer.any_passes, false);
  assert.match(lines.heading, /^None of the setups tried holds at the load/);
  assert.ok(lines.rows.every((row) => row.line.endsWith("(still fails at the load)")));
});

test("a setup found goes in as the rows its changes set, never as the blanks of rows the search was not sent", () => {
  const found = forced.answer.best[1] as SetupFound;
  const page = { length: "250", width: "25", tab_length: "56", library: "im7-8552", ply_1: "45", ply_2: "0", ply_3: "-45", ply_4: "90", symmetric: "yes",
                 control: "displacement", value: "1" };
  assert.deepEqual(setupRows(page, found), { ply_5: "0", ply_6: "0" });
  const layup = { ...found, changes: found.changes.map((step) => ({ ...step, change: { kind: "layup" } })) }; // a change not written as rows
  assert.deepEqual(setupRows(page, layup), { control: "force", value: "20000", ply_5: "0", ply_6: "0" });
});

test("a chain's changes are said once each, a repeated one with how many times", () => {
  assert.equal(setupChainTitle(["Add two 0° plies", "Add two 0° plies", "Make it wider"]), "Add two 0° plies, twice; then make it wider");
  assert.equal(setupChainTitle(["Make it wider"]), "Make it wider");
});
