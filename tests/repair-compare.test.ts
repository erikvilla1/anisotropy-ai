import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { repairCompareView } from "../lib/repair-compare";
import { sweepHeading, type RepairSweepAnswer } from "../lib/repair-chat";
import { shown } from "../lib/repair";

/** A stepped patch's sweep as the conversation shows it (ADR-0136 amendment 11). The answers are the API's own, written by
 * api/tests/test_repair_first.py and engine/scripts for the repair's fixtures. */
const read = <T>(path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}.json`, "utf-8")) as T;
const TALK = read<{ compared: RepairSweepAnswer; swept: RepairSweepAnswer }>("planner/repair-talk");
const EXAMPLE = read<RepairSweepAnswer>("repair/example-sweep"), PICKED: RepairSweepAnswer = { ...EXAMPLE, check: read("repair/example-sweep-check") };

test("values listed are a row each, the engineer's own marked, and every number is the engine's", () => {
  const a = TALK.compared, view = repairCompareView(a);
  assert.deepEqual(view.table.rows.map((r) => r.cells[0]), ["3", "8", "12.5, yours", "15"]);
  assert.deepEqual(view.table.rows.map((r) => r.own), [false, false, true, false]);
  assert.deepEqual(view.table.rows.map((r) => r.cells[3]), a.rows.map((r) => shown(r.elastic_limit_load)));
  assert.equal(view.all, true, "few rows need no fold");
  assert.deepEqual(view.graph!.series[0].points, a.rows.map((r) => ({ x: r.value, y: r.elastic_limit_load })));
  assert.equal(view.lead, "Past 8 mm, a longer step length hardly raises the elastic limit load");
  assert.ok(view.second!.startsWith(`It is ${shown(a.rows[1].elastic_limit_load)} N/mm at 8 mm`), view.second!);
  assert.ok(!view.rest.some((line) => line.includes("named no values")));
  assert.equal(view.graph!.limit!.value, 100);
});

test("a question with no values is worked over a range, says so, and marks the values an answer turns on", () => {
  const a = TALK.swept, view = repairCompareView(a, true);
  assert.equal(view.all, false);
  assert.ok(view.table.rows.length < 6 && view.graph!.series[0].points.length === a.rows.length);
  assert.ok(view.table.rows.some((r) => r.own) && view.table.rows.some((r) => r.cells[0] === shown(a.flat_from!.value)));
  assert.ok(view.rest.some((line) => line.startsWith("You named no values")) && view.rest.some((line) => line.startsWith("You named no quantity")));
});

test("a load to stay elastic at leads with the pick and what its solved slice says", () => {
  const view = repairCompareView(PICKED);
  assert.equal(view.lead, sweepHeading(PICKED));
  for (const words of PICKED.check!.words) assert.ok(view.rest.includes(words), words);
  assert.ok(view.table.rows.some((r) => r.cells[0].endsWith(", the pick")));
  assert.match(view.graph!.limit!.label, /^the load asked for/);
});

test("with no load stated there is no column of a stress that was not worked, and no line for a load", () => {
  const a = TALK.compared, none = { ...a, load: null, rows: a.rows.map((r) => ({ ...r, peak_shear: null })) };
  const view = repairCompareView(none);
  assert.ok(!view.table.head.some((h) => h.startsWith("Largest shear")) && view.graph!.limit === null);
});

test("a value that could not be worked is named with its reason and left off the graph", () => {
  const a = TALK.compared, reason = "The bondline (0.3 mm) must be thinner than the plies of one step (0.1829 mm)";
  const view = repairCompareView({ ...a, rows: a.rows.map((r, k) => (k ? r : { value: r.value, current: false, elastic: null, refused: reason })), words: [a.words[0], `1 of them could not be worked. At 3 mm: ${reason}.`, ...a.words.slice(1)] });
  assert.equal(view.graph!.series[0].points.length, a.rows.length - 1);
  assert.ok(view.rest.some((line) => line.includes(reason)));
  assert.deepEqual(view.table.rows[0].cells.slice(1), view.table.head.slice(1).map(() => "-"));
});
