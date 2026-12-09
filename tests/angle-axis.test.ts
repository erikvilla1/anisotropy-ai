import { test } from "node:test";
import assert from "node:assert/strict";
import { angleReference, setsOwnAxes, turnedFromX } from "../lib/angle-axis";
import { applyMessage } from "../lib/studio-chat";
import { exampleForm } from "../lib/studio-form";

// the same table as the API's guard (api/tests/test_proposal_thickness_and_angles.py), so a model's proposal and the page's own patterns
// turn the same words the same way (ADR-0088 amendment 9)
const AXES: [string, "x" | "y" | "both" | null][] = [
  ["[0/90]s with 0 along x", "x"], ["angles are measured from the x axis", "x"], ["ply angles relative to the x-axis", "x"],
  ["0° along the width", "x"], ["0 deg along y", "y"], ["0° along the length", "y"], ["orientations from y", "y"],
  ["0 along the load", "y"], ["0 along x, and the angles from y", "both"], ["[0/90]s", null], ["the edge x = 0 is held", null],
  ["x runs along the length, with 0 along x", "y"], ["fibres along x, then along y", null],
];

test("the axis a message counts its ply angles from, as the API's guard reads it", () => {
  for (const [text, axis] of AXES) assert.equal(angleReference(text), axis, text);
  assert.ok(setsOwnAxes("Take x along the short edge and y along the long one."));
  assert.ok(!setsOwnAxes("hold the edge x = 0"));
});

test("an angle from x is the page's angle whose fibre lies there: less 90 degrees, in (-90, 90]", () => {
  for (const [stated, page] of [[0, 90], [90, 0], [45, -45], [-45, 45], [30, -60], [-30, 60], [60, -30], [15, -75]])
    assert.equal(turnedFromX(stated), page, String(stated));
  assert.ok(!Object.is(turnedFromX(90), -0));
});

test("the page's patterns turn a layup counted from x and say so, copy one from y, and set none where the axis is left open", () => {
  const form = exampleForm("2026-12-09");
  const fromX = applyMessage(form, "[0/30/-30/90] with the ply angles measured from the x axis");
  assert.deepEqual([fromX.rows.ply_1, fromX.rows.ply_2, fromX.rows.ply_3, fromX.rows.ply_4, fromX.rows.symmetric], ["90", "-60", "60", "0", "no"]);
  assert.ok(fromX.understood.some((u) => u.includes("from x, turned by 90° to this page's count from y, along the length: [90/-60/60/0]")));
  const mirrored = applyMessage(form, "[0/90]2s, 0 along x");
  assert.deepEqual([mirrored.rows.ply_1, mirrored.rows.ply_2, mirrored.rows.symmetric], ["90", "0", "yes"]);
  const fromY = applyMessage(form, "[0/30/-30/90], 0 along the length");
  assert.deepEqual([fromY.rows.ply_1, fromY.rows.ply_2], ["0", "30"]);
  for (const text of ["[0/30]s, 0 along x, angles from y", "Take x along the short edge and y along the long one. Layup [0/30/60]."]) {
    const open = applyMessage(form, text);
    assert.equal(open.rows.ply_1, undefined, text);
    assert.ok(open.understood.some((u) => u.includes("not set: say whether its angles count from x or from y")), text);
  }
});
