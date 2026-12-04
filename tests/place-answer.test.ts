import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { asksPlace, hasHole, placeShown } from "../lib/place-answer";
import { readPlaceReading } from "../lib/studio-api";
import { bannedIn } from "../lib/studio-copy";

// A value at a place named in words (ADR-0180 amendment 1). The readings are the fea package's reader's own answers on the public
// open-hole coupon (tests/fixtures/places/open-hole-answers.json, written by fea/tests/test_places.py), as the API returns them.
const READ: Record<string, unknown> = JSON.parse(readFileSync("tests/fixtures/places/open-hole-answers.json", "utf8"));
const shown = (name: string) => placeShown(readPlaceReading(READ[name]));

test("the concentration factor is the heading, on the hole's edge, read from the run's stored result", () => {
  const kt = shown("concentration");
  assert.equal(kt.kind, "values");
  if (kt.kind !== "values") return;
  assert.match(kt.heading, /^The stress concentration factor is 4\.121$/);
  assert.equal(kt.basis, "On the edge of the 5 mm hole at (50, 150), read from the run's stored result.");
  assert.deepEqual(kt.rows, []);
  assert.match(kt.details[0], /extrapolated to the edge from 3 centroids/);
  assert.match(kt.details.at(-1)!, /^x and y are the model's own coordinates in mm/);
});

test("several places are listed in the order asked, each with its value and unit; one place is its value as the heading", () => {
  const line = shown("line");
  assert.ok(line.kind === "values");
  if (line.kind !== "values") return;
  assert.equal(line.heading, "The laminate stress along y (the mean through the thickness), at 4 places");
  assert.deepEqual(line.rows.map((r) => r.value), ["1234 MPa", "440.7 MPa", "342.6 MPa", "320.5 MPa"]);
  assert.match(line.rows[1].place, /^1\.5 hole radii from the centre of the 5 mm hole at \(50, 150\), 90 degrees from the load direction \(y\)/);
  assert.match(line.basis, /^In the model's axes \(x, y\), read from the run's stored result\.$/);
  const edge = shown("edge");
  assert.ok(edge.kind === "values" && edge.rows[0].value === "−173 MPa" && edge.rows[2].place.endsWith("90 degrees from the load direction (y)"));
  const point = shown("point");
  assert.ok(point.kind === "values" && point.heading === "Displacement magnitude: 0.3805 mm" && point.rows.length === 0);
  assert.ok(point.kind === "values" && point.basis === "At (10, 125) mm, read from the run's stored result.");
});

test("a place the result cannot answer says why in the reader's words; nothing shown names a tool", () => {
  assert.deepEqual(shown("refused"), { kind: "refused", heading: "Not read at that place",
    text: "the laminate has 1 plies, counted from 1 at the bottom; there is no ply 99" });
  for (const name of ["concentration", "line", "edge", "point", "refused"]) {
    const said = shown(name);
    const words = said.kind === "values" ? [said.heading, said.basis, ...said.details, ...said.rows.flatMap((r) => [r.place, r.value])] : [said.heading, said.text];
    assert.deepEqual(bannedIn(words.join("\n")), [], name);
  }
});

test("a question names a place by a hole, its edge, a radius, an angle, a point or a line; a result has a hole by its one hole set", () => {
  for (const asked of ["what is the Kt", "stress concentration factor at the hole", "hoop stress round the edge at 45 degrees", "stress at x = 10, y = 20",
    "sigma at (10, 20)", "values along the line from the hole to the edge", "stress 2 radii out", "tangential stress at 30°"]) assert.ok(asksPlace(asked), asked);
  for (const asked of ["which ply fails first", "where is the shear highest", "what is the stress in ply 3", "von mises at element 12"]) assert.ok(!asksPlace(asked), asked);
  const mesh = (sets: Record<string, number[]>) => ({ mesh: { node_sets: sets } }) as unknown as Parameters<typeof hasHole>[0];
  assert.ok(hasHole(mesh({ Hole: [1, 2], Grip: [3] })) && !hasHole(mesh({ Grip: [3] })) && !hasHole(mesh({ "Hole-1": [1], "Hole-2": [2] })));
});

test("a ply named by its angle is no place, and a command on an edge is the setup's", () => {
  for (const asked of ["what is the stress in the 0 degree plies", "S11 in the 45° plies", "fix the left edge", "hold the hole's edge"]) assert.ok(!asksPlace(asked), asked);
});
