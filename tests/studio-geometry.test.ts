import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { boundaryEdges, boundaryOwners, bounds, centroid, deformedHeights, deformedPositions, elementEdges, elementLoop, elementOfTriangle, fieldAttribute, gripOf, meanHeight, middleLength, nodeMeans, onMesh, outlineOf, plateMesh, quadsToTriangles, setBox, suggestedScale, vertexColors } from "../lib/studio-geometry";

const preview = JSON.parse(readFileSync("tests/fixtures/studio/preview.json", "utf8"));
const fieldsFile = JSON.parse(readFileSync("tests/fixtures/studio/fields.json", "utf8"));
const square = { nodes: [[0, 0], [1, 0], [1, 1], [0, 1], [2, 0], [2, 1]], quads: [[0, 1, 2, 3], [1, 4, 5, 2]] };

function signedArea(p: number[][], tri: number[]): number {
  const [a, b, c] = tri.map((i) => p[i]);
  return 0.5 * ((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]));
}

test("the middle length of a mesh's lines", () => {
  assert.equal(middleLength([0, 0, 0, 3, 4, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 100, 0, 0]), 5);
  assert.equal(middleLength([]), 0);
});

test("a plate's own edges are its outline on both faces and an upright at each corner, and never a line between two elements", () => {
  // two unit squares side by side: six outline edges on each face, four corners
  const nodes = [[0, 0], [1, 0], [2, 0], [0, 1], [1, 1], [2, 1]], quads = [[0, 1, 4, 3], [1, 2, 5, 4]];
  const points = outlineOf(nodes, quads, 0.5);
  assert.equal(points.length / 6, 2 * 6 + 4);
  const pairs = Array.from({ length: points.length / 6 }, (_, i) => points.slice(6 * i, 6 * i + 6));
  assert.ok(!pairs.some((p) => p[0] === 1 && p[3] === 1 && p[1] !== p[4])); // the line the two elements share
  assert.deepEqual(pairs.filter((p) => p[2] !== p[5]).map((p) => [p[0], p[1]]).sort(), [[0, 0], [0, 1], [2, 0], [2, 1]]);
});

test("two triangles per quad, keeping the counterclockwise orientation", () => {
  const triangles = quadsToTriangles(square.quads);
  assert.deepEqual(triangles, [0, 1, 2, 0, 2, 3, 1, 4, 5, 1, 5, 2]);
  for (let t = 0; t < triangles.length; t += 3) assert.ok(signedArea(square.nodes, triangles.slice(t, t + 3)) > 0);
  assert.equal(elementOfTriangle(3), 1);
  const all = quadsToTriangles(preview.mesh.quads);
  assert.equal(all.length, 6 * preview.mesh.element_count);
  for (let t = 0; t < all.length; t += 3) assert.ok(signedArea(preview.mesh.nodes, all.slice(t, t + 3)) > 0);
});

test("the boundary is the edges one quad owns", () => {
  const edges = boundaryEdges(square.quads);
  assert.equal(edges.length, 6); // a 2 by 1 strip has six outer edges
  assert.ok(!edges.some(([a, b]) => (a === 1 && b === 2) || (a === 2 && b === 1)));
  const outline = boundaryEdges(preview.mesh.quads);
  const { size } = bounds(preview.mesh.nodes);
  assert.equal(outline.length, 2 * (Math.round(size[0] / 5) + Math.round(size[1] / 5))); // 5 mm elements around a 25 by 250 mm plate
});

test("the plate is a closed surface: both faces and a wall per boundary edge, four vertices per element face", () => {
  const plate = plateMesh(square.nodes, square.quads, 0.5);
  assert.equal(plate.elementCount, 2);
  assert.equal(plate.vertexNode.length, 4 * 2 + 4 * 2 + 4 * 6);
  assert.equal(plate.positions.length, 3 * plate.vertexNode.length);
  assert.equal(plate.positions[2], 0.25);
  assert.equal(plate.positions[3 * 8 + 2], -0.25);
  assert.equal(plate.topTriangles, 4);
  assert.equal(plate.triangles.length, 3 * (4 + 4 + 2 * 6));
  const at = (v: number) => [plate.positions[3 * v], plate.positions[3 * v + 1]];
  const area = (tri: number[]) => signedArea(tri.map(at), [0, 1, 2]);
  for (let t = 0; t < 12; t += 3) assert.ok(area(plate.triangles.slice(t, t + 3)) > 0); // the top face, seen from +z
  for (let t = 12; t < 24; t += 3) assert.ok(area(plate.triangles.slice(t, t + 3)) < 0); // the bottom face, reversed
  assert.deepEqual(plate.vertexElement.slice(0, 8), [0, 0, 0, 0, 1, 1, 1, 1]);
  assert.deepEqual(boundaryOwners(square.quads).sort(), [0, 0, 0, 1, 1, 1]);
  const big = plateMesh(preview.mesh.nodes, preview.mesh.quads, preview.geometry.thickness);
  assert.equal(big.triangles.length, 3 * (2 * 2 * preview.mesh.element_count + 2 * boundaryEdges(preview.mesh.quads).length));
  const smooth = vertexColors(plate, "node", square.nodes.flatMap((_, i) => [i, i, i]));
  assert.deepEqual(smooth.slice(0, 6), [0, 0, 0, 1, 1, 1]);
  const flat = vertexColors(plate, "element", [0.1, 0.1, 0.1, 0.9, 0.9, 0.9]);
  assert.deepEqual(flat.slice(0, 3), [0.1, 0.1, 0.1]);
  assert.deepEqual(flat.slice(12, 15), [0.9, 0.9, 0.9]);
  assert.equal(elementLoop(square.nodes, square.quads[1], 0.25).length, 4);
  assert.equal(elementEdges(square.nodes, square.quads, 0.25).length, 7);
});

test("deformed positions and the display scale", () => {
  const moved = deformedPositions(square.nodes, square.nodes.map(() => [1, 2]), 10);
  assert.deepEqual(moved[0], [10, 20]);
  const scale = suggestedScale(fieldsFile.mesh.nodes, fieldsFile.nodal.magnitude);
  const largest = Math.max(...fieldsFile.nodal.magnitude);
  assert.ok(scale * largest >= 10 && scale * largest <= 50, `${scale}`); // about a tenth of 250 mm, rounded to one digit
  assert.equal(suggestedScale(square.nodes, [0, 0]), 1);
});

test("where a set sits", () => {
  assert.deepEqual(centroid(square.nodes, [0, 1, 2, 3]), [0.5, 0.5]);
  assert.deepEqual(setBox(square.nodes, [4, 5]), { min: [2, 0], max: [2, 1] });
  assert.equal(setBox(square.nodes, []), null);
  const grip = setBox(preview.mesh.nodes, preview.mesh.node_sets["Grip-Bottom"])!;
  assert.deepEqual(grip.min, [0, 0]);
  assert.equal(grip.max[1], preview.geometry.tab_length);
});

test("node means agree with the package's display averages", () => {
  const means = nodeMeans(square.quads, 6, [1, 3]);
  assert.deepEqual(means, [1, 2, 2, 1, 3, 3]);
  // the package leaves the elements clamped inside a grip out of its averages (ADR-0063 amendment 4)
  const held = new Set<number>(fieldsFile.mesh.held_elements);
  const free = (_: unknown, e: number) => !held.has(e);
  const epsY = fieldsFile.element.strain.map((row: number[]) => row[1]).filter(free);
  const ours = nodeMeans(fieldsFile.mesh.quads.filter(free), fieldsFile.mesh.node_count, epsY);
  const theirs = fieldsFile.nodal.averages.strain.map((row: (number | null)[]) => row[1]);
  for (let i = 0; i < ours.length; i++) {
    if (ours[i] === null) assert.equal(theirs[i], null);
    else assert.ok(Math.abs(ours[i]! - theirs[i]!) <= 1e-9 * Math.max(1, Math.abs(ours[i]!)), `node ${i}`);
  }
});


test("a deflection lifts the plate, its edges and its frames (ADR-0053)", () => {
  assert.equal(deformedHeights([[0.1, 0.2], [0.3, 0.4]], 2), null); // a membrane solve has no third component
  const heights = deformedHeights([[0, 0, -1], [0, 0, -0.5], [0, 0, 0], [0, 0, 0.25], [0, 0, 0], [0, 0, 0]], 2)!;
  assert.deepEqual(heights, [-2, -1, 0, 0.5, 0, 0]);
  const flat = plateMesh(square.nodes, square.quads, 1);
  const lifted = plateMesh(square.nodes, square.quads, 1, undefined, heights);
  assert.equal(lifted.positions.length, flat.positions.length);
  assert.equal(lifted.positions[2], flat.positions[2] - 2); // the first vertex stands on node 0, lifted by -2
  assert.equal(elementLoop(square.nodes, square.quads[0], 0.5, heights)[3][2], 0.5 + 0.5); // node 3
  assert.equal(elementEdges(square.nodes, square.quads, 0.5, heights)[0][0][2], 0.5 - 2);
  assert.equal(meanHeight(heights, [0, 1]), -1.5);
  assert.equal(meanHeight(null, [0, 1]), 0);
});

test("one float per vertex for the results material, smooth by node or flat by element, a missing value below every real one (ADR-0063)", () => {
  const unit = plateMesh([[0, 0], [1, 0], [1, 1], [0, 1]], [[0, 1, 2, 3]], 0.1);
  const smooth = fieldAttribute(unit, "node", [1, 2, null, 4], -9);
  assert.equal(smooth.length, unit.positions.length / 3);
  assert.deepEqual([...smooth.slice(0, 4)], [1, 2, -9, 4]);
  const flat = fieldAttribute(unit, "element", [7], -9);
  assert.ok(flat.every((v) => v === 7));
});

test("a clamped tab is drawn as its grip and in the grip's grey, a held edge as before (ADR-0063 amendment 4)", () => {
  // a strip 10 wide and 100 long, nodes every 5 along x and every 10 along y; the bottom 20 is a tab
  const nodes = Array.from({ length: 33 }, (_, k) => [5 * (k % 3), 10 * Math.floor(k / 3)]);
  const model = { min: [0, 0], size: [10, 100] };
  const tab = nodes.map((_, k) => k).filter((k) => nodes[k][1] <= 20);
  const edge = nodes.map((_, k) => k).filter((k) => nodes[k][0] === 0);
  const top = nodes.map((_, k) => k).filter((k) => nodes[k][1] >= 80);
  assert.deepEqual(gripOf(nodes, tab, [1, 2, 3, 4, 5, 6], model), { box: { min: [0, 0], max: [10, 20] }, axis: 1, outer: -1 });
  assert.equal(gripOf(nodes, top, [1, 3, 4, 5, 6], model)?.outer, 1); // the moving grip, at the far end
  assert.equal(gripOf(nodes, tab, [3], model), null); // held out of plane only: a support, not a grip
  assert.equal(gripOf(nodes, edge, [1, 2, 3], model), null); // an edge: a line, not a clamped area
  const quads = [[0, 1, 4, 3], [1, 2, 5, 4], [3, 4, 7, 6]];
  const mesh = plateMesh(nodes, quads, 1);
  const values = fieldAttribute(mesh, "node", nodes.map((_, k) => k), -1, [0], -3);
  mesh.vertexElement.forEach((e, i) => assert.equal(values[i], e === 0 ? -3 : mesh.vertexNode[i]));
  assert.deepEqual([...fieldAttribute(mesh, "element", [7, 8, 9], -1)].slice(0, 4), [7, 7, 7, 7]); // nothing held: as before
});

test("a region keeps only the node numbers on the mesh drawn, so a region read for another mesh draws no node that is not there", () => {
  const whole = { nodes: [0, 5], label: "Edge-Left" };
  assert.equal(onMesh(whole, 6), whole); // nothing to drop: the same object, so nothing is drawn again
  assert.deepEqual(onMesh({ nodes: [0, 5, 6, 288, -1, 1.5], label: "Face" }, 6), { nodes: [0, 5], label: "Face" });
  assert.equal(setBox(square.nodes, onMesh({ nodes: [288] }, square.nodes.length).nodes), null);
});
