import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { asksTrust, NO_RESULT_TRUST, trustAnswer, trustOf, type MeshLine } from "../lib/trust-answer";
import { routeMessage, type ChatState } from "../lib/chat-route";
import { scene } from "./assistant-questions/harness";
import type { Fields } from "../lib/studio-api";
import { BY_DESIGN } from "../lib/studio-copy";
import { printed } from "../lib/studio-colors";

// How far a result can be trusted (ADR-0099 amendment 6), on the made-up plates the fea tests write (tests/fixtures/studio-plate-settle,
// fea/tests/test_plate_study.py): "settled", a [0]8 plate simply supported whose run settled on 1,600 elements; "corner", a [45/0/-45/90]s
// plate whose answer keeps falling at a corner of the supports.
const plate = (name: string): Fields => JSON.parse(gunzipSync(readFileSync(`tests/fixtures/studio-plate-settle/${name}.json.gz`)).toString("utf8")).fields;
const SETTLED = plate("settled"), CORNER = plate("corner");
const said = (fields: Fields, question = "", result: string | null = null, preview = false, mesh: MeshLine | null = null) =>
  trustAnswer(trustOf(fields, result, preview, mesh, printed), printed, question);

test("each value the run's study followed is given in the part page's shape: its series, settled or not, and the error estimated left", () => {
  const trust = trustOf(SETTLED, null, false, null, printed);
  assert.equal(trust.meshes, 5);
  assert.deepEqual(trust.numbers.map((n) => n.name), ["first-ply failure R", "largest deflection"]);
  const [answer, deflection] = trust.numbers;
  assert.deepEqual(answer.values, SETTLED.summary.plate_study!.series.map((m) => m.factor)); // the package's own, not recomputed
  assert.equal(answer.where, "x = 42.5, y = 97.5 mm");
  assert.equal(answer.settled, true);
  assert.equal(answer.singular, false);
  assert.equal(answer.left, SETTLED.summary.plate_study!.left_each.answer);
  assert.equal(deflection.unit, "mm");
  for (const n of trust.numbers) assert.deepEqual(Object.keys(n).sort(), ["left", "name", "says", "settled", "singular", "unit", "values", "where"]);
});

test("a value that keeps moving at a corner of the supports is not settling, and a yes-or-no question is answered No", () => {
  const trust = trustOf(CORNER, null, false, null, printed);
  assert.deepEqual(trust.numbers.map((n) => [n.settled, n.singular]), [[false, true], [true, false]]);
  const answer = trustAnswer(trust, printed, "can I trust the answer?");
  assert.equal(answer.title, "No: 1 of the 2 values followed has settled over 8 meshes.");
  assert.match(answer.lines.join(" "), /keeps falling at a corner of the supports/);
});

test("a laminate thick for a shell is the model's own limit: said under the heading, with its share, and the second solver differs by design", () => {
  const s = SETTLED.summary;
  const thick: Fields = { ...SETTLED, summary: { ...s, deflection: null, shell_thickness: { shear_share: 1.5, limit: 0.05, thick: true },
    calculix: { agree: "3 of 5 values agree", tolerance: 0.03, differs_brief: "the shear through the thickness (4 % of the largest)" } } as Fields["summary"] };
  const trust = trustOf(thick, null, false, null, printed);
  assert.deepEqual(trust.model.map((m) => m.kind), ["theory limit", "second solver"]);
  assert.equal(trust.model[0].share, 1.5);
  const answer = trustAnswer(trust, printed, "how far can I trust these values?");
  assert.equal(answer.title, "Every value followed has settled over 5 meshes.");
  assert.equal(answer.lines[0], "But the model itself limits it: the laminate is thick for a shell, so its ply stresses can be off by tens of percent.");
  // the second solver's line as the results card says it on a thick shell, with the values that differ, which the card folds
  const second = answer.lines.find((l) => l.startsWith("Second solver: ")) ?? "";
  assert.ok(second.startsWith(`Second solver: ${BY_DESIGN} A second solver, run on the first mesh (`), second);
  assert.doesNotMatch(second, /\bon on\b/);
  assert.match(second, /the shear through the thickness \(4 % of the largest\)\.$/);
  assert.equal(trustAnswer(trust, printed, "has the mesh converged?").title, "Yes for the mesh: every value followed has settled.");
});

test("a plan's answer step asks in its own words, and the same answer is given: the model's limit first on a thick laminate", () => {
  for (const ask of ["How far can each of these values be trusted at this thickness?", "How much can the answers be relied on for the deeper cases?",
    "and say what confidence you would put in every figure", "How much confidence do the stresses merit?",
    // ADR-0099 amendment 9: how close the answer sits to the true one, or whether results are good enough
    "and say how close the numbers sit to the exact solid answer", "are the numbers this shell gives good enough to design with?",
    // ADR-0099 amendment 11: whether the theory is good enough, or the values could be far off
    "is plate theory good enough here?", "say if the stresses might be way off"]) {
    assert.ok(asksTrust(ask), ask);
  }
  const s = SETTLED.summary;
  const thick: Fields = { ...SETTLED, summary: { ...s, deflection: null, shell_thickness: { shear_share: 1.5, limit: 0.05, thick: true } } as Fields["summary"] };
  const answer = trustAnswer(trustOf(thick, null, false, null, printed), printed, "How far can each of these values be trusted at this thickness?");
  assert.equal(answer.lines[0], "But the model itself limits it: the laminate is thick for a shell, so its ply stresses can be off by tens of percent.");
  assert.ok(!asksTrust("the plate relies on the edge holds") && !asksTrust("the clip may be well out of reach"));
  assert.ok(!asksTrust("is the panel strong enough for 5 kPa?") && !asksTrust("how close is the load to the edge?"));
});

test("a preview, a result with no study and no result at all each say so, never a verdict of the mesh", () => {
  assert.equal(said(SETTLED, "", null, true).title, "Not known from a preview");
  const none: Fields = { ...SETTLED, summary: { ...SETTLED.summary, plate_study: null, deflection: null } as Fields["summary"] };
  const answer = said(none, "is it converged?", null, false, { verdict: "warning", line: "Mesh study: not run for this result" });
  assert.equal(answer.title, "Not known: no mesh study of this result.");
  assert.deepEqual(answer.lines, ["Mesh study: not run for this result."]);
  assert.equal(NO_RESULT_TRUST.title, "No result to judge yet");
});

test("every heading stays short, the meshes named only where it fits", () => {
  for (const fields of [SETTLED, CORNER]) {
    for (const question of ["how far can I trust these values?", "can I trust it?", "has the mesh converged?"]) {
      assert.ok(said(fields, question).title.length <= 60, said(fields, question).title);
    }
  }
});

test("a question of trust is read in its many forms, and a change or a value is not", () => {
  for (const ask of ["how far can I trust these values?", "can we trust the stresses", "how accurate is R", "has the mesh converged?", "is it mesh independent",
    "mesh sensitivity?", "what's the error bar on these numbers", "convergence?", "how sure are you of the deflection"]) assert.ok(asksTrust(ask), ask);
  for (const ask of ["what is the stress in ply 2", "which ply fails first", "make it 30 mm wide", "show me the deflection"]) assert.ok(!asksTrust(ask), ask);
  const state: ChatState = scene({ ask: "", page: "plate-settled", kind: "what-is", style: "plain" } as never, false).state;
  assert.equal(routeMessage("how far can I trust these values?", state).route, "trust");
  assert.equal(routeMessage("how far can i trsut this", state).route, "trust");
  assert.notEqual(routeMessage("trust me, change the width to 30 mm", state).route, "trust");
});

test("whether the elements or the theory suit the part, and how large the error may be, are the trust question (ADR-0099 amendment 15)", () => {
  for (const text of ["is shell theory appropriate for this door?", "Are plate elements suitable here?", "comment on the validity of shell elements", "can the model be believed?",
    "how big could the error be?"]) assert.equal(asksTrust(text), true, text);
  for (const text of ["use shell elements of 2 mm", "suggest a suitable layup", "how big is the plate?"]) assert.equal(asksTrust(text), false, text);
});

test("a plate thin for a shell is told how well shell theory holds, in the heading, unless the mesh alone is asked about (ADR-0099 amendment 16)", () => {
  const s = SETTLED.summary;
  const thin = (share: number, more: object = {}): Fields => ({ ...SETTLED, summary: { ...s, deflection: null, shell_thickness: { shear_share: share, limit: 0.05, thick: false }, ...more } as Fields["summary"] });
  const answer = said(thin(0.0004), "Can a shell model be trusted here?");
  assert.equal(answer.title, "Yes: shell theory holds to about 1 %; the mesh settled.");
  assert.match(answer.lines.join(" "), /Thin for a shell: .* stores 0\.04 % as much energy as its bending, so shell theory gives .* within about 1 % of a solid model/);
  assert.equal(said(thin(0.0004), "how far can a shell be trusted for it?").title, "Shell theory holds to about 1 %; the mesh settled.");
  assert.equal(said(thin(0.02), "how accurate are these?").title, "Shell theory holds to a few percent; the mesh settled.");
  for (const share of [0.0004, 0.02]) for (const ask of ["can I trust it?", "How far can this result be trusted?"]) assert.ok(said(thin(share), ask).title.length <= 60);
  // the mesh alone; a hole, whose edge stress is local; a mesh not settled; a result that says nothing of its thickness
  assert.equal(said(thin(0.0004), "has the mesh converged?").title, "Yes: every value followed has settled over 5 meshes.");
  assert.doesNotMatch(said(thin(0.0004, { hole_edge: { value: 1, element: 0, label: "1", xy: [0, 0] } }), "how accurate is it?").title, /theory/);
  assert.doesNotMatch(said({ ...CORNER, summary: { ...CORNER.summary, deflection: null } as Fields["summary"] }, "how accurate is it?").title, /theory/);
  assert.doesNotMatch(said(thin(0.0004, { shell_thickness: null }), "how accurate is it?").title, /theory/);
});
