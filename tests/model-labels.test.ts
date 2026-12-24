import assert from "node:assert/strict";
import test from "node:test";
import { edgeOf, placeLabels, type Box } from "../lib/model-labels";

const ROOM: Box = { x: 0, y: 0, w: 800, h: 500 };
const apart = (a: Box, b: Box) => a.x >= b.x + b.w || b.x >= a.x + a.w || a.y >= b.y + b.h || b.y >= a.y + a.h;

test("no label over a model lies on another, on a labelled point or outside the room, for points close together and at the edges", () => {
  for (const points of [[[400, 250], [402, 252], [420, 260], [700, 300]], [[2, 2], [798, 498], [400, 498], [798, 2]], [[790, 250], [792, 270], [788, 262], [400, 40]]]) {
    const labels = points.map(([x, y], k) => ({ x, y, w: 180, h: 40, lead: k < 2 }));
    const boxes = placeLabels(labels, ROOM);
    boxes.forEach((b, i) => {
      assert.ok(b.x >= 0 && b.y >= 0 && b.x + b.w <= 800 && b.y + b.h <= 500, `label ${i} is inside the room`);
      boxes.slice(i + 1).forEach((c) => assert.ok(apart(b, c), `labels do not overlap at ${JSON.stringify(points)}`));
      labels.forEach((p) => assert.ok(apart(b, { x: p.x - 4, y: p.y - 4, w: 8, h: 8 }), "a label covers no labelled point"));
    });
  }
});

test("a label stands clear of what already lies over the model, and is brought inside a room it does not fit round its point in", () => {
  const key: Box = { x: 0, y: 0, w: 380, h: 230 };
  const [box] = placeLabels([{ x: 400, y: 250, w: 180, h: 40, lead: true }], { x: 0, y: 0, w: 500, h: 500 }, [key]);
  assert.ok(apart(box, key));
  const [tight] = placeLabels([{ x: 50, y: 20, w: 180, h: 40, lead: true }], { x: 0, y: 0, w: 200, h: 60 });
  assert.ok(tight.x >= 0 && tight.x + 180 <= 200 && tight.y >= 0 && tight.y + 40 <= 60);
});

test("a label keeps off the part of the model that is read where it can, and still stands inside the room where it cannot", () => {
  const read: Box = { x: 200, y: 200, w: 400, h: 90 }, label = { x: 400, y: 240, w: 180, h: 40, lead: true };
  assert.ok(apart(placeLabels([label], ROOM, [], [read])[0], read));
  const [b] = placeLabels([label], ROOM, [], [{ x: 0, y: 0, w: 800, h: 500 }]);
  assert.ok(b.x >= 0 && b.y >= 0 && b.x + b.w <= 800 && b.y + b.h <= 500);
});

test("the line from a point ends on the nearest edge of its label", () => {
  assert.deepEqual(edgeOf({ x: 100, y: 100, w: 50, h: 20 }, 80, 200), [100, 120]);
  assert.deepEqual(edgeOf({ x: 100, y: 100, w: 50, h: 20 }, 120, 60), [120, 100]);
});
