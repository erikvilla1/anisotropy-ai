import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { createElement, type ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { BoltedExtraCard } from "../components/workspace/bolted-answer-card";
import { boltedParts, type BoltedReport, type BoltedTable } from "../lib/bolted";
import { EMPTY_JOINT, jointParts, keptJoint, type JointTable } from "../lib/joint";
import { fromMessage, keptStands, standsAfter, type LoadStands } from "../lib/load-stands";

// What a load worked out from the message stands on is kept with the joint while that load is the joint's, and every later card says it (ADR-0236 amendment 12).
const ROWS = "3 rows, 12 kN on each: 3 × 12 kN = 36 kN", SAID = `From your message: ${ROWS}.`;
const describe = (stated: object[], whole = false, line = "Change the joint") => ({ tool: "describe", line, change: { action: "describe", stated, whole } });
const load = (value: number, worked?: string, path = "applied.force") => ({ path, value, unit: "kN", ...(worked ? { worked } : {}) });
const on = (force: number, more: object = {}): BoltedTable => ({ units: "mm-MPa", applied: { force }, ...more }) as unknown as BoltedTable;
const held = standsAfter(null, on(40000), [describe([load(36, ROWS)])], on(36000))!;
const says = (stands: LoadStands | null, table: object, rows = 3) => fromMessage([], stands, table, { row: rows });

test("the working of a stated load is kept, and said once beside the message's own", () => {
  assert.deepEqual(says(held, on(36000)), [SAID]);
  assert.deepEqual(fromMessage([`Change the joint. Worked out from your message: ${ROWS}`], held, on(36000), { row: 3 }), [SAID]);
  assert.deepEqual(fromMessage(["Change the joint. Worked out from your message: 100 mm − 20 mm = 80 mm"], held, on(36000)), [`From your message: 100 mm − 20 mm = 80 mm; ${ROWS}.`]);
});
test("a size changed, a comparison, a question or other units keep it", () => {
  const width = { path: "layout.width", value: 80, unit: "mm", worked: "100 mm − 20 mm = 80 mm" };
  assert.deepEqual(says(standsAfter(held, on(36000), [describe([width])], on(36000, { layout: { width: 80 } })), on(36000)), [SAID]);
  assert.deepEqual(says(standsAfter(held, on(36000), [{ tool: "compare", line: "Compare widths" }], on(36000)), on(36000)), [SAID]);
  assert.deepEqual(says(standsAfter(held, on(36000), [describe([{ path: "units", value: "in-psi" }])], on(8093)), on(8093)), [SAID]);
});
test("another number of rows is said under it, as the load did not change", () => {
  const [first, second, ...rest] = says(held, on(36000), 4);
  assert.equal(first, SAID);
  assert.equal(second, "That load was worked out for 3 rows. The joint now has 4 rows, and the load has not changed with that.");
  assert.deepEqual(rest, []);
  assert.match(fromMessage([], { ...held, said: [{ of: "load", worked: "2 straps, 12 kN on each: 2 × 12 kN = 24 kN" }] }, on(36000), { strap: 1 })[1], /for 2 straps\. The joint now has one bond,/);
});
test("a load stated anew ends it, one of the same value too, and so does a joint stated whole", () => {
  for (const value of [50, 36]) assert.equal(standsAfter(held, on(36000), [describe([load(value)])], on(value * 1000)), null);
  assert.equal(standsAfter(held, on(36000), [describe([load(450, undefined, "applied.load")])], { applied: { load: 450 } }), null);
  assert.equal(standsAfter(held, on(36000), [describe([], true)], on(36000)), null);
  assert.equal(standsAfter(held, on(36000), [describe([])], { units: "mm-MPa" }), null);
  const other = "4 rows, 12 kN on each: 4 × 12 kN = 48 kN";
  assert.deepEqual(says(standsAfter(held, on(36000), [describe([load(48, other)])], on(48000)), on(48000), 4), [`From your message: ${other}.`]);
  assert.deepEqual(says(held, on(40000)), []); // changed by hand on the page
});
test("a shear load stated beside it, or the bolts of another row, leaves its working", () => {
  const both = { applied: { load: 24, shear: 5 } }, first = standsAfter(null, {}, [describe([load(24, "2 straps, 12 N/mm on each: 2 × 12 N/mm = 24 N/mm", "applied.load")], true)], { applied: { load: 24 } });
  assert.equal(standsAfter(first, { applied: { load: 24 } }, [describe([load(5, undefined, "applied.shear")])], both)?.said.length, 1);
  const rows = (...loads: number[]) => ({ rows: loads.map((bolt_load) => ({ bolt_load })) }), two = standsAfter(null, {}, [describe([load(4, "a", "rows.1.bolt_load"), load(5, "b", "rows.2.bolt_load")], true)], rows(4, 5));
  assert.deepEqual(standsAfter(two, rows(4, 5), [describe([load(6, undefined, "rows.1.bolt_load")])], rows(6, 5))?.said, [{ of: "rows.2", worked: "b" }]);
  assert.equal(standsAfter(two, rows(4, 5), [describe([load(6, undefined, "rows.all.bolt_load")])], rows(6, 6)), null);
});
test("a design's load becomes the joint's with its own working, or none", () => {
  const line = "Design the joint. Worked out from your message: 2 rows, 30 kN on each: 2 × 30 kN = 60 kN";
  assert.deepEqual(says(standsAfter(held, on(36000), [{ tool: "design", line }], on(60000)), on(60000), 2), ["From your message: 2 rows, 30 kN on each: 2 × 30 kN = 60 kN."]);
  assert.equal(standsAfter(held, on(36000), [{ tool: "design", line: "Design the joint for 60 kN" }], on(60000)), null);
});
test("it is read back as it was kept, on both pages, and nothing else is", () => {
  assert.deepEqual(keptStands(JSON.parse(JSON.stringify({ bolted: on(36000), stands: held }))), held);
  for (const bad of [null, {}, { stands: "x" }, { stands: { load: held.load, said: [] } }, { stands: { load: 3, said: held.said } }]) assert.equal(keptStands(bad), null);
  assert.deepEqual(keptJoint({ title: "", joint: EMPTY_JOINT, stands: held })?.stands, held);
  assert.deepEqual(says(held, { applied: { force: 36000 }, units: "mm-MPa" }), [SAID]); // the store may give the keys in another order
  assert.deepEqual([jointParts({ middle: "load_in" } as JointTable), jointParts({} as JointTable)], [{ strap: 2 }, { strap: 1 }]);
});

type Kept = { table: BoltedTable; report: BoltedReport };
const { width } = JSON.parse(readFileSync("tests/fixtures/planner/load-part-cards.json", "utf8")) as Record<string, Kept>;
const open = (card: ReactElement) => renderToStaticMarkup(card).replace(/<details[\s\S]*?<\/details>/g, "").replace(/<[^>]+>/g, " ").replace(/\u00a0/g, " ").replace(/\s+/g, " ");
test("a size or a comparison that could not be worked says it, and how the load was taken where it stands alone", () => {
  assert.deepEqual(boltedParts(width.report), { row: 3, bolt: 6 });
  const worked = { table: width.table, report: width.report, engine_version: "test" }, refused = "No value carries that load";
  for (const out of [{ kind: "size", path: "rows.count", refused, value: 0, unit: "", sense: "least", stated: null }, { path: "layout.width", refused, rows: [] }]) {
    const card = (alone: boolean, from: string[]) => open(createElement(BoltedExtraCard, { out: out as never, worked, from, alone }));
    const text = card(true, [SAID]);
    for (const words of [refused, SAID, "taken as the load on the whole joint"]) assert.equal(text.split(words).length, 2, `${words}: ${text}`);
    assert.ok(!card(false, []).includes("taken as")); // beside the answer, which says both
  }
});
