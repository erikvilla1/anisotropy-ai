import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { solvedForFields, solvedForLine } from "../lib/solved-for";
import type { Fields } from "../lib/studio-api";

// The case a result was solved for, said by code under every answer read from it (ADR-0099 amendment 19; register VR-176)
const stored = (name: string): Fields => { const held = JSON.parse(readFileSync(`tests/fixtures/${name}/fields.json`, "utf8")); return held.fields ?? held; };
for (const [name, line] of [
  ["studio", "Solved for: IM7 / 8552 [45/0/-45/90]s, coupled grips on 56 mm tabs, 1 mm pull, 25 mm wide, 250 mm long."],
  ["studio-bending", "Solved for: IM7 / 8552 [45/0/-45/90]s, 48 mm span, nose pushed down 1 mm, 13 mm wide, 60 mm long."],
  ["studio-plate", "Solved for: Nominal-Alloy [0], 6 supports, 1 load, 100 x 100 mm, 0.01 MPa applied."],
  ["studio-plate-clamped", "Solved for: IM7 / 8552 [45/0/-45/90]s, 1 support, 1 load, 25 x 250 mm, 10000 N applied."],
  ["studio-import", "Solved for: [0/30/-30/30/0]s, 25 x 100 mm, 1.829 mm thick, 0.8 mm applied."],
] as [string, string][]) test(`the line of ${name}`, () => assert.equal(solvedForFields(stored(name)), line));

test("the thickness is the plies' own, and a model bent in space is given no width", () => {
  const fields = stored("studio");
  assert.match(solvedForFields({ ...fields, mesh: { ...fields.mesh, ply_thickness: Array(8).fill(0.1829) } })!, /250 mm long, 1\.463 mm thick\.$/);
  assert.doesNotMatch(solvedForFields({ ...fields, mesh: { ...fields.mesh, nodes: fields.mesh.nodes.map((n, i) => [...n, i]) } })!, /wide/);
});
test("parts not known are left out, and none known gives no line", () => {
  assert.equal(solvedForLine(["a", null, " ", "b"]), "Solved for: a, b.");
  assert.equal(solvedForLine([null, undefined]), null);
});
