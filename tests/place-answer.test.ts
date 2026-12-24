import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { asksPlace, hasHole, placeAsked, placeShown } from "../lib/place-answer";
import { readPlaceReading } from "../lib/studio-api";
import { bannedIn } from "../lib/studio-copy";

// A value at a place named in words (ADR-0181 amendment 1). The readings are the fea package's reader's own answers on the public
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

// A plate's values at its centre or a point and a height through the thickness (ADR-0181 amendment 2). The readings are as the fea
// package's reader writes them for a height (fea/tests/test_places.py, the four-ply fixture), as the API returns them.
const reading = (answer: Record<string, unknown>) => readPlaceReading({ job_id: "j", quantity: String(answer.quantity), refused: null, answers: [{
  quantity: "sigma_x", words: "ply stress along x", unit: "MPa", place: "the middle of the model, (100, 100) mm", method: "the mean of 4 elements that share the point (each listed)",
  frame: "x and y are the model's own coordinates in mm", axes: "the model's axes (x, y)", elements: [{ element: "P.1", centroid: [99.5, 99.5] }], ...answer }] });

test("a plate's question at its centre, at a height or on its mid-plane is a place; a value asked of an element or ply is not", () => {
  for (const asked of ["how far does it deflect at the centre", "sigma_x in the centre on the bottom surface (z = -h/2)", "sigma_y at the center at z = h/3",
    "tau_yz halfway along the edge y = 0, on the mid-plane", "w at the centre", "τxz on the mid-plane at x = 0, y = 30", "U3 at the centre"]) assert.ok(asksPlace(asked), asked);
  for (const asked of ["what is τxz in ply 2 at element 120", "sigma_x in ply 4", "move the load to the middle", "put the pressure on the top surface"]) {
    assert.ok(!asksPlace(asked), asked);
  }
});

test("a value at a height says where through the thickness it was read; at an interface with no side named both faces are given", () => {
  const top = placeShown(reading({ value: -12.5, values: [-12.5, -12.5, -12.5, -12.5], ply: "z = 2 mm (0.5 of the thickness h): the top surface (ply 4, top face)" }));
  assert.ok(top.kind === "values");
  if (top.kind !== "values") return;
  assert.equal(top.heading, "Ply stress along x: −12.5 MPa");
  assert.equal(top.basis, "At the middle of the model, (100, 100) mm, at z = 2 mm (0.5 of the thickness h): the top surface (ply 4, top face), in the model's axes (x, y), read from the run's stored result.");
  const both = placeShown(reading({ value: null, values: [-8.25, -1.5], ply: "z = 1 mm (0.25 of the thickness h), the interface between ply 3 and ply 4: both faces" }));
  assert.ok(both.kind === "values" && both.heading === "Ply stress along x: −8.25 MPa on ply 3's top face, −1.5 MPa on ply 4's bottom face");
  const alike = placeShown(reading({ value: null, values: [-0.60001, -0.60002], ply: "z = 1 mm (0.25 of the thickness h), the interface between ply 3 and ply 4: both faces" }));
  assert.ok(alike.kind === "values" && alike.heading === "Ply stress along x: −0.6 MPa, the same in ply 3 and ply 4", "one printed value is said once");
  const named = placeShown(reading({ value: 12.5, ply: "ply 3, top face" }));
  assert.ok(named.kind === "values" && named.basis.includes(", in ply 3, top face, in the model's axes"));
});

test("a plan's answer step asks the place reader with the numbers its quote writes and the question left out (ADR-0181 amendment 5)", () => {
  // made up: the planner's question dropped the bracketed coordinate the engineer wrote
  const asked = placeAsked("What is the shear stress at the right edge on the mid-plane?",
    "the shear stress tau_yz on the right edge x = 300 (y = 75 mm), mid-plane");
  assert.equal(asked, "What is the shear stress at the right edge on the mid-plane? (as written: the shear stress tau_yz on the right edge x = 300 (y = 75 mm), mid-plane)");
  assert.ok(asksPlace(asked));
  // every number already in the question, or no quote: the question alone
  assert.equal(placeAsked("What is the deflection at x = 300, y = 75?", "deflection at x = 300 and y = 75"), "What is the deflection at x = 300, y = 75?");
  assert.equal(placeAsked("How far does the middle move?", null), "How far does the middle move?");
  assert.equal(placeAsked("How far does the middle move?", "how far the middle moves"), "How far does the middle move?");
});
