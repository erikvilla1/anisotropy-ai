/** The places clicked on a part for a message (ADR-0255, `lib/part-clicks.ts`), on the maps the API's planner is tested on. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { answerWith, CLICK_AGAIN, clickedPlace, clickKey, clicksAfter, clicksUnused, clickWords, NO_CLICKS, planPlaceLines, planPlaces, tagWords, type ClickedPlace } from "../lib/part-clicks";
import type { PartMap, Plan } from "../lib/studio-api";

const map = JSON.parse(readFileSync("tests/fixtures/part-agent/plate-two-holes.json", "utf8")) as PartMap;
const at = (pick: Parameters<typeof clickedPlace>[2], point: number[] | null = null): ClickedPlace => clickedPlace(map, null, pick, point)!;
const E1 = at({ wall: "W1", edge: "E1" }), E2 = at({ wall: "W1", edge: "E2" }), H1 = at({ wall: "W1", hole: "H1" });
const FACE = at({ wall: "W1" }, [100, 40, 3]);
const plan = (...steps: { tool: string; change: unknown }[]) => ({ steps }) as unknown as Plan;

test("a click goes with the size and the position the map gives it, and where the pointer was", () => {
  const edge = map.walls[0].edges[0];
  assert.deepEqual(E1, { is: "edge", wall: "W1", id: "E1", size: edge.length_mm, centre_mm: edge.centre_mm, at_mm: null });
  assert.equal(H1.size, 10);
  assert.deepEqual([FACE.is, FACE.id, FACE.at_mm], ["wall", null, [100, 40, 3]]);
  assert.equal(clickedPlace(map, null, { wall: "W1", edge: "E99" }, null), null);
  const drawing = { walls: [], edges: [], triangles: 0, size_mm: 0, complete: true, corners: [{ wall: "W1", edges: ["E1", "E2"], at_mm: [0, 0, 1.5], angle_degrees: 90 }] };
  const corner = clickedPlace(map, drawing as never, { wall: "W1", corner: ["E1", "E2"] }, null)!;
  assert.deepEqual([corner.id, corner.size, clickKey(corner)], ["E1/E2", 90, "W1 E1/E2"]);
});

test("a click is alone, and with Shift is added or taken off", () => {
  assert.deepEqual(clicksAfter([E1], E2, false), [E2]);
  assert.deepEqual(clicksAfter([E1], E2, true), [E1, E2]);
  assert.deepEqual(clicksAfter([E1, E2], E1, true), [E2]);
  const face: ClickedPlace = { is: "wall", wall: "W1", id: null, size: 16000, centre_mm: [100, 40, 1.5], at_mm: [20, 30, 3] }, far = { ...face, at_mm: [120, 40, 3] };
  assert.deepEqual(clicksAfter([face], far, true), [face, far], "two spots on one face are two places");
  assert.deepEqual(clicksAfter([face, far], { ...face, at_mm: [21, 30, 3] }, true), [far], "and the same spot again takes it off");
  assert.deepEqual(tagWords([face, far, E1]), ["Face W1, at (20, 30, 3) mm", "Face W1, at (120, 40, 3) mm", "Edge E1 of W1, 80 mm"]);
  assert.deepEqual(tagWords([face, E1]), ["Face W1", "Edge E1 of W1, 80 mm"]);
  assert.equal(clicksAfter([E1], E2, true).map(clickWords).join(" | "), "Edge E1 of W1, 80 mm | Edge E2 of W1, 200 mm");
  assert.deepEqual([clickWords(H1), clickWords(FACE)], ["Hole H1 of W1, 10 mm across", "Face W1"]);
});

test("the question that asks for the click again is the one the API ends so", () => {
  const python = readFileSync("api/src/anisotropy_api/part_clicks.py", "utf8");
  assert.ok(python.includes(`CLICK_AGAIN = "${CLICK_AGAIN}"`));
});

test("an answer keeps its sentence's clicks, and a question about the clicks takes the new ones in their place", () => {
  const asked = { ask: "Pull edge E2 of W1 with 2 kN.", question: "Which way?", sent: { picks: [E2], since: 0 }, before: NO_CLICKS };
  assert.deepEqual(answerWith(asked, "Along x, and hold this edge", [E1]),
    { ask: "Pull edge E2 of W1 with 2 kN. Along x, and hold this edge", picks: [E2, E1], since: "Pull edge E2 of W1 with 2 kN".length });
  const which = { ask: "Pull this edge", question: `Which do you mean? Click only the place you mean ${CLICK_AGAIN}`, sent: { picks: [E1, E2], since: 0 }, before: NO_CLICKS };
  assert.deepEqual(answerWith(which, "this one", [E2]), { ask: "Pull this edge. this one", picks: [E2], since: 0 });
  assert.deepEqual(answerWith(which, "the first", []).picks, [E1, E2]);
});

test("the places a plan would use are lit and said, and a clicked place it does nothing at is named", () => {
  const places = planPlaces(plan({ tool: "hold", change: { on: [{ wall: "W1", edge: "E1" }, { wall: "W1", hole: "H1" }] } },
    { tool: "point_force", change: { wall: "W1", at_mm: [100, 40, 3] } }, { tool: "check", change: null }), map);
  assert.deepEqual(planPlaceLines(places, map), [{ does: "Held", where: "edge E1 of W1, 80 mm long; hole H1 of W1, 10 mm across" },
    { does: "Loaded", where: "the point (100, 40, 3) mm on W1" }]);
  assert.deepEqual(clicksUnused(places, [E1, E2, FACE, H1], map), [E2]);
  const two = { ...map, walls: [map.walls[0], { ...map.walls[0], id: "W2" }] } as PartMap;
  assert.deepEqual(planPlaces(plan({ tool: "layup", change: { regions: [{ walls: ["W1", "W2"] }] } }), two), [], "every wall is no one place");
  assert.deepEqual(clicksUnused([{ pick: { wall: "W2", edge: "E1" }, at: null, does: "Held" }], [E1], two), [], "one seam under its neighbour's number");
});
