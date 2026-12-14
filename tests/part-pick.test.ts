import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readPartDrawn, readPartRead, type PartDrawing, type PartMap } from "../lib/studio-api";
import { edgeShape, holeSizes, isWall, lineDistance, nearestPick, pickKey, pickWords, sameHoles, type PartFeatures } from "../lib/part-pick";

// What is picked on a part's model (ADR-0172 amendment 13), on the API's own answers for the design library's flat wing rib
// (tests/fixtures/part-page/flat-wing-rib-drawn.json, written by scripts/make-part-page-fixtures.py --drawn): the rib drawn with what each
// move became, the drawn file read with the drawing's holes, edges and corners (ADR-0167 amendment 18), and the rib drawn again.
const RIB = JSON.parse(readFileSync("tests/fixtures/part-page/flat-wing-rib-drawn.json", "utf8"));
const DESIGN = JSON.parse(readFileSync("library/designs/flat-wing-rib.json", "utf8"));
const read = readPartRead(RIB.read);
assert.equal(read.state, "read");
const { map, drawing } = read as { map: PartMap; drawing: PartDrawing };
const drawn = readPartDrawn({ ...RIB.drawn, file_base64: "c3RlcA==" });
assert.equal(drawn.state, "drawn");
const features = (drawn as { features: { features: PartFeatures } }).features.features;
const sizes = DESIGN.sizes as { name: string; role: string; value: number; unit: string }[];

test("the drawing's holes, corners and edge kinds are read as the API answered them, and one the page cannot read is left out", () => {
  assert.equal(drawing.holes!.length, 5);
  assert.ok(drawing.holes!.every((h) => h.wall === "W1" && h.points.length >= 3 * 49));
  assert.deepEqual(drawing.corners!.map((c) => c.edges), [["E1", "E3"], ["E2", "E3"]]); // the trailing edge's two corners; the nose is round
  assert.deepEqual([...new Set(drawing.edges.map((e) => `${e.edge} ${e.is}`))].sort(), ["E1 curve", "E2 curve", "E3 straight"]);
  const odd = readPartRead({ ...RIB.read, drawing: { ...RIB.read.drawing, holes: [{ wall: "W1" }, ...RIB.read.drawing.holes],
    corners: [{ wall: "W1", edges: ["E1"], at_mm: [0, 0, 0], angle_degrees: 90 }] } });
  assert.ok(odd.state === "read" && odd.drawing && odd.drawing.holes!.length === 5 && odd.drawing.corners!.length === 0);
  const before = readPartRead({ ...RIB.read, drawing: { walls: RIB.read.drawing.walls, edges: RIB.read.drawing.edges, triangles: 1, size_mm: 1, complete: true } });
  assert.ok(before.state === "read" && before.drawing && before.drawing.holes!.length === 0 && before.drawing.corners!.length === 0);
});

test("a point on a wall picks the corner within half as far again, then the nearest hole's rim or edge within the pointer's reach, else the wall", () => {
  const corner = drawing.corners![0];
  const at = corner.at_mm as [number, number, number];
  assert.deepEqual(nearestPick(drawing, "W1", [at[0] - 0.5, at[1], at[2]], 1), { wall: "W1", corner: ["E1", "E3"] });
  const hole = map.walls[0].holes as { id: string; centre_mm: number[]; diameter_mm: number }[];
  const h2 = hole.find((h) => h.id === "H2")!;
  const rim: [number, number, number] = [h2.centre_mm[0] + h2.diameter_mm / 2 + 0.3, h2.centre_mm[1], 0];
  assert.deepEqual(nearestPick(drawing, "W1", rim, 1), { wall: "W1", hole: "H2" });
  assert.deepEqual(nearestPick(drawing, "W1", rim, 0.1), { wall: "W1" }); // out of the pointer's reach: the wall
  const edge = drawing.edges.find((e) => e.edge === "E1")!;
  const on: [number, number, number] = [edge.points[30], edge.points[31] - 0.2, edge.points[32]];
  assert.deepEqual(nearestPick(drawing, "W1", on, 1), { wall: "W1", edge: "E1" });
  assert.deepEqual(nearestPick(drawing, "W2", rim, 1), { wall: "W2" }); // another wall's holes are not this wall's
  assert.equal(lineDistance([0, 0, 0, 10, 0, 0], [5, 3, 0]), 3);
  assert.equal(pickKey({ wall: "W1", corner: ["E1", "E3"] }), "W1 E1/E3");
  assert.ok(isWall({ wall: "W1" }) && !isWall({ wall: "W1", hole: "H1" }));
});

test("a hole, an edge and a corner say what they are as the reader found them, and something the map does not hold says nothing", () => {
  assert.deepEqual(pickWords(map, drawing, { wall: "W1", hole: "H1" }), { title: "H1 in W1", lines: ["Round hole, 20 mm across", "Its centre at (112.5, 0, 0) mm"] });
  const trailing = pickWords(map, drawing, { wall: "W1", edge: "E3" })!;
  assert.equal(trailing.title, "E3 of W1");
  assert.match(trailing.lines[0], /^Straight, 1\.13\d? mm long$/);
  assert.equal(trailing.lines[1], "A free edge: no other wall meets it");
  assert.match(pickWords(map, drawing, { wall: "W1", edge: "E1" })!.lines[0], /^Curved, 458\.8 mm long$/);
  const corner = pickWords(map, drawing, { wall: "W1", corner: ["E1", "E3"] })!;
  assert.equal(corner.title, "Corner of W1");
  assert.match(corner.lines[0], /^Where E1 meets E3, at 98(\.\d+)?°$/);
  assert.equal(pickWords(map, drawing, { wall: "W1", hole: "H9" }), null);
  assert.equal(pickWords(map, drawing, { wall: "W7", edge: "E1" }), null);
  const arcs: PartDrawing = { ...drawing, edges: [{ wall: "W1", edge: "E5", points: [0, 0, 0, 1, 1, 0], is: "arc", radius_mm: 5 }] };
  assert.equal(edgeShape(arcs, "W1", "E5"), "An arc of radius 5 mm");
  assert.equal(edgeShape({ ...drawing, edges: drawing.edges.map(({ is: _is, ...e }) => e) }, "W1", "E1"), null); // a drawing from before
});

test("a hole drawn from named sizes offers each size its move states as itself, with the design's words and the other holes it sizes", () => {
  const description = DESIGN.recipe;
  const front = holeSizes({ wall: "W1", hole: "H1" }, description, features, sizes)!;
  assert.deepEqual(front.map((s) => [s.name, s.value, s.also, s.more]), [["spar_d_mm", 20, ["H5"], false], ["front_spar_at_mm", 112.5, [], false]]);
  assert.equal(front[0].role, "the diameter of each spar hole");
  const lightening = holeSizes({ wall: "W1", hole: "H3" }, description, features, sizes)!;
  assert.deepEqual(lightening.map((s) => [s.name, s.also]), [["hole_d_mm", ["H2", "H4"]], ["first_hole_at_mm", ["H2", "H4"]],
    ["hole_count", ["H2", "H4"]], ["hole_pitch_mm", ["H2", "H4"]]]);
  // a size the move states with a factor or a number added is not offered alone; a hole its move draws at numbers is offered none
  const stated = { ...description, moves: description.moves.map((m: { id: string }) => (m.id === "front-spar"
    ? { ...m, shape: { is: "round", diameter_mm: 20 }, at_mm: [{ size: "front_spar_at_mm", plus: 5 }, 0] } : m)) };
  assert.deepEqual(holeSizes({ wall: "W1", hole: "H1" }, stated, features, sizes), []);
  // the chord sizes the outline too, so a hole whose place followed it would say so
  const chord = { ...description, moves: description.moves.map((m: { id: string }) => (m.id === "rear-spar" ? { ...m, at_mm: [{ size: "chord_mm" }, 0] } : m)) };
  assert.deepEqual(holeSizes({ wall: "W1", hole: "H5" }, chord, features, sizes)!.find((s) => s.name === "chord_mm")!.more, true);
  assert.equal(holeSizes({ wall: "W1", hole: "H1" }, description, null, sizes), null); // features not read
  assert.equal(holeSizes({ wall: "W1", hole: "H9" }, description, features, sizes), null);
  assert.equal(holeSizes({ wall: "W1", edge: "E1" }, description, features, sizes), null);
});

test("the features of a description drawn again are the part's only when the drawing holds the part's own holes", () => {
  const featured = (drawn as { features: { map: PartMap } }).features.map;
  assert.ok(sameHoles(featured, map));
  const again = readPartDrawn({ ...RIB.redrawn, file_base64: "c3RlcA==" });
  assert.ok(again.state === "drawn" && again.features && again.again);
  assert.ok(!sameHoles(again.features!.map, map)); // the lightening holes drawn 25 mm across are not the part's 30 mm ones
  assert.deepEqual(holeSizes({ wall: "W1", hole: "H3" }, again.again!.description, again.features!.features, sizes)!.map((s) => s.name)[0], "hole_d_mm");
  const moved = { ...map, walls: map.walls.map((w) => ({ ...w, holes: (w.holes as { centre_mm: number[] }[]).map((h) => ({ ...h, centre_mm: [h.centre_mm[0] + 1, ...h.centre_mm.slice(1)] })) })) };
  assert.ok(!sameHoles(featured, moved as PartMap));
});
