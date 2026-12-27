import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { caseSentence, solvedForFields, solvedForLine } from "../lib/solved-for";
import { banks, talk } from "./assistant-questions/harness";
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

// the first sentence of every value read from a result is the result's own case (ADR-0099 amendment 20; register VR-374)
for (const [name, line] of [["studio", "In tension at 1 mm, 16220 N."], ["studio-bending", /^In bending at 1 mm, [\d.]+ N\.$/], ["studio-plate", /^At 0\.01 MPa/], ["studio-plate-clamped", "At the applied loads."], ["studio-import", /^At 0\.8 mm/]] as [string, string | RegExp][])
  test(`the first sentence of an answer read from ${name}`, () => { const said = caseSentence(stored(name), (v) => String(Number(v.toPrecision(4)))); if (typeof line === "string") assert.equal(said, line); else assert.match(said ?? "", line); });

test("a value opens with the loading and the load solved, whatever loading or level the question names; a verdict says them in its heading", () => {
  const ask = (words: string) => talk({ ask: words, after: [], kind: "yes-no", style: "plain", route: "plan", page: "results" } as never, true).said;
  for (const words of ["what is the largest stress?", "what is the largest stress in compression?", "what is the reaction?", "which ply fails first in bending?", "which ply fails first at 30 kN?", "what is the stress in ply 2 at the middle?"]) {
    const said = ask(words);
    if (said.kind !== "other-case") assert.match(said.opening ?? "", /^In tension at 1 mm, 16,?220 N\.$/, words);
  }
  for (const words of ["does it hold?", "does it hold at twice the load?", "is it safe?"]) { const said = ask(words); assert.equal(said.opening, undefined, words); assert.match(said.heading, / in tension at /, words); }
  let opened = 0;
  for (const q of banks().flatMap((b) => b.questions).filter((q) => q.page === "results")) {
    const { said } = talk(q as never, false);
    if (!["values", "extremes", "summary", "failure", "working", "why", "element", "trust"].includes(said.kind) || !said.lines.some((l) => l.startsWith("Solved for: "))) continue;
    opened++;
    assert.match(`${said.opening ?? ""} ${said.heading}`, /in tension at /i, q.ask);
  }
  assert.ok(opened > 20, String(opened));
});
