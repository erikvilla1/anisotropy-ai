import { test } from "node:test";
import assert from "node:assert/strict";
import { heldBack, limitsSummary, limitWords, proposedRange, readSizeLimits, studiable } from "../lib/size-limits";
import { readModelDesign } from "../lib/studio-api";
import { designRows } from "../lib/one-tree";

// What the engineer lets change of a library design's named sizes (ADR-0224 amendment 1), on the flat wing rib's sizes as the library
// has them. The same rules as the API's `schemas.size_limits_problem` and `size_study.check_study` (api/tests/test_size_study.py).
const SIZES = [
  { name: "chord_mm", role: "chord", value: 450, unit: "mm" },
  { name: "spar_d_mm", role: "spar hole diameter", value: 20, unit: "mm" },
  { name: "hole_d_mm", role: "lightening hole diameter", value: 30, unit: "mm" },
  { name: "hole_count", role: "number of lightening holes", value: 3, unit: "count" },
];
const VALUES = Object.fromEntries(SIZES.map((s) => [s.name, s.value]));

test("marks are read whole or not at all: only the design's sizes, each fixed or a range from below to", () => {
  assert.deepEqual(readSizeLimits({ hole_d_mm: { from: 20, to: 38 }, spar_d_mm: false }, VALUES), { hole_d_mm: { from: 20, to: 38 }, spar_d_mm: false });
  for (const wrong of [{ span_mm: false }, { hole_d_mm: { from: 38, to: 20 } }, { hole_d_mm: true }, { hole_d_mm: { from: 20 } },
    { hole_d_mm: { from: 20, to: "38" } }, { hole_d_mm: { from: 20, to: 38, step: 2 } }, [], null]) {
    assert.equal(readSizeLimits(wrong, VALUES), null, JSON.stringify(wrong));
  }
  // a kept design whose marks do not read is the design with none, never marks taken in part
  assert.deepEqual(readModelDesign({ id: "flat-wing-rib", sizes: VALUES, may_change: { hole_d_mm: { from: 20, to: 38 } } })?.may_change, { hole_d_mm: { from: 20, to: 38 } });
  assert.deepEqual(readModelDesign({ id: "flat-wing-rib", sizes: VALUES, may_change: { span_mm: false } }), { id: "flat-wing-rib", sizes: VALUES });
  // an airfoil's shares of its chord are sizes too (ADR-0215 amendment 4); a size of no known ending is not
  const shares = { ...VALUES, camber_percent: 2, camber_position_percent: 40, thickness_percent: 12 };
  assert.deepEqual(readModelDesign({ id: "flat-wing-rib", sizes: shares }), { id: "flat-wing-rib", sizes: shares });
  assert.equal(readModelDesign({ id: "flat-wing-rib", sizes: { ...VALUES, thickness_share: 12 } }), null);
});

test("a value outside what may change is held back in words; an unmarked size takes any value", () => {
  const limits = { hole_d_mm: { from: 20, to: 32 }, spar_d_mm: false as const };
  assert.equal(heldBack(limits, SIZES[2], [20, 24, 28, 32]), null);
  assert.equal(heldBack(limits, SIZES[2], [28, 36, 40]), "Lightening hole diameter may change from 20 to 32 mm on this part, and 36, 40 mm are outside that.");
  assert.equal(heldBack(limits, SIZES[1], [22]), "Spar hole diameter is fixed on this part. Mark it as one that may change first.");
  assert.equal(heldBack(limits, SIZES[0], [600]), null);
  assert.equal(heldBack(null, SIZES[1], [22]), null);
  // a study takes the lengths and angles not marked fixed
  assert.deepEqual(studiable(SIZES, limits).map((s) => s.name), ["chord_mm", "hole_d_mm"]);
  assert.deepEqual(studiable(SIZES, null).map((s) => s.name), ["chord_mm", "spar_d_mm", "hole_d_mm"]);
});

test("the tree says each size's mark beside it, and a line says what the marks come to", () => {
  const limits = { hole_d_mm: { from: 20, to: 38 }, spar_d_mm: false as const };
  const design = { name: "Flat wing rib", proposed: false, sizes: SIZES.map((s) => ({ ...s, measured: true })), limits };
  const rows = designRows(design, Object.fromEntries(SIZES.map((s) => [s.name, { source: "file" as const, quote: null }])));
  const detail = Object.fromEntries(rows.slice(1).map((r) => [r.id, r.detail]));
  assert.deepEqual(detail, { chord_mm: null, spar_d_mm: "Fixed", hole_d_mm: "May change, 20 to 38 mm", hole_count: null });
  assert.equal(designRows({ ...design, proposed: true }).slice(1).every((r) => r.detail === null), true, "a design not taken has no marks");
  assert.equal(limitWords({ from: 2, to: 4 }, "count"), "May change, 2 to 4");
  assert.equal(limitsSummary(SIZES, null), "Not asked yet: every size may change.");
  assert.equal(limitsSummary(SIZES, limits), "3 sizes may change; 1 is fixed.");
  assert.equal(limitsSummary(SIZES, { chord_mm: false, spar_d_mm: false, hole_d_mm: false, hole_count: false }), "Every size is fixed.");
  // the range proposed in the card's boxes, never kept until the engineer keeps it
  assert.deepEqual(proposedRange(SIZES[2]), { from: 21, to: 39 });
  assert.deepEqual(proposedRange(SIZES[3]), { from: 2, to: 4 });
});
