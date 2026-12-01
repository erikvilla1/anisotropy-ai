import { test } from "node:test";
import assert from "node:assert/strict";
import { applyProjectChanges, base64Of, MAX_STEP_BYTES, previewProjectChanges, readStepFile, readStepRead, StudioError, type StepRead } from "../lib/studio-api";
import { bannedIn } from "../lib/studio-copy";
import { changedRows, isStepName, NOT_A_STEP_NAME, sameLines, STEP_CONTROL, STEP_HINT, STEP_NOT_READ, STEP_ROWS, STEP_STALE, stepHolds, stepNotes, stepRefusal,
  stepRows, stepThen, stepThickness, stepWhy } from "../lib/step-file";

/** The service's answer for a panel of 300 by 150 by 2.5 mm with a 6.35 mm hole, read into a plate of 250 by 150 mm (ADR-0147). */
const answer = (changes: Record<string, unknown> = {}) => ({
  run_id: null, state: "read", problem: null, check: null, units: "mm-MPa", unit: "mm",
  found: { length: "300", width: "150", thickness: "2.5", hole_diameter: "6.35" }, file_unit: "inches", length_from: "longer",
  layup: { thickness: "1.46304", plies: 8, difference: "1.03696", file_is: "thicker" }, then: null,
  changes: [{ action: "row", key: "length", value: "300" }, { action: "row", key: "hole_diameter", value: "6.35" }],
  done: ["Length (mm): 250 → 300", "Hole diameter (mm): blank → 6.35"], digest: "a".repeat(64),
  content: { form: { test: "plate", length: "300", width: "150", hole_diameter: "6.35" }, plate: { supports: [], loads: [], regions: [] } }, seconds: 0.8, ...changes });
const refused = { run_id: null, state: "refused", problem: "The panel has 2 holes or cut-outs. A plate here has one round hole at its centre; several holes are not read yet.",
  check: null, changes: [], done: [], digest: null, content: null, seconds: 0.7 };
const FORM = { test: "plate", units: "mm-MPa", length: "250", width: "150" };

/** `fetch` played for one test: what was asked, and the answers in order. */
async function played<T>(answers: { status?: number; body: unknown; headers?: Record<string, string> }[], run: () => Promise<T>): Promise<{ out: T; calls: { url: string; init: RequestInit }[] }> {
  const calls: { url: string; init: RequestInit }[] = [];
  const original = globalThis.fetch;
  globalThis.fetch = (async (url: string, init: RequestInit) => {
    const next = answers[Math.min(calls.length, answers.length - 1)];
    calls.push({ url, init });
    return new Response(JSON.stringify(next.body), { status: next.status ?? 200, headers: { "Content-Type": "application/json", ...next.headers } });
  }) as typeof fetch;
  try { return { out: await run(), calls }; } finally { globalThis.fetch = original; }
}

test("the answer of a file read is taken as the service wrote it, and other shapes are refused", () => {
  const read = readStepRead(answer());
  assert.deepEqual(read.found, { length: "300", width: "150", thickness: "2.5", hole_diameter: "6.35" });
  assert.deepEqual([read.state, read.unit, read.file_unit, read.length_from], ["read", "mm", "inches", "longer"]);
  assert.deepEqual(read.layup, { thickness: "1.46304", plies: 8, difference: "1.03696", file_is: "thicker" });
  assert.deepEqual(read.changes.map((c) => c.key), ["length", "hole_diameter"]);
  assert.equal(readStepRead(answer({ found: { length: "300", width: "150", thickness: "2.5", hole_diameter: null } })).found?.hole_diameter, null);
  assert.equal(readStepRead(answer({ layup: null })).layup, null);
  // a change that is not a row's, or sets a row to something that is not text, is no change of a file's
  assert.deepEqual(readStepRead(answer({ changes: [{ action: "hold", region: "Edge-Top", dofs: [1] }, { action: "row", key: "length", value: 300 }] })).changes, []);
  const not = readStepRead(refused);
  assert.deepEqual([not.state, not.found, not.changes, not.done], ["refused", null, [], []]);
  assert.ok(not.problem?.startsWith("The panel has 2 holes"));
  // a refusal never carries a change, whatever the answer holds
  assert.deepEqual(readStepRead({ ...refused, changes: answer().changes, done: answer().done }).changes, []);
  assert.throws(() => readStepRead(answer({ state: "ready" })), StudioError);
  assert.throws(() => readStepRead(answer({ found: null })), StudioError); // read, with no sizes
  assert.throws(() => readStepRead(answer({ found: { length: "300", width: "", thickness: "2.5" } })), StudioError);
  assert.throws(() => readStepRead(null), StudioError);
});

test("the file goes as base64 beside the plate's setup, and its name is never sent", async () => {
  const bytes = new Uint8Array(70_000).map((_, i) => i % 251);
  const file = new File([bytes], "wing panel é (rev B).step");
  const content = { form: FORM, plate: { supports: [], loads: [], regions: [] } };
  const { out, calls } = await played([{ body: answer() }], () => readStepFile("http://api.test/", content, file));
  assert.equal(out.state, "read");
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "http://api.test/v1/imported-shapes");
  assert.equal(calls[0].init.method, "POST");
  const sent = JSON.parse(String(calls[0].init.body));
  assert.deepEqual(Object.keys(sent).sort(), ["content", "file_base64"]);
  assert.deepEqual(sent.content, content);
  assert.deepEqual(new Uint8Array(Buffer.from(sent.file_base64, "base64")), bytes);
  assert.equal(sent.file_base64, Buffer.from(bytes).toString("base64"));
  const everything = JSON.stringify([calls[0].url, calls[0].init.headers, calls[0].init.body]);
  assert.ok(!everything.includes("wing panel") && !everything.includes("rev B"));
  assert.equal(base64Of(new Uint8Array([])), "");
});

test("a file over the limit, or an empty one, is refused before anything is sent", async () => {
  assert.equal(MAX_STEP_BYTES, 5_000_000);
  const content = { form: FORM, plate: {} };
  const large = await played([{ body: answer() }], () => readStepFile("http://api.test", content, new Blob([new Uint8Array(MAX_STEP_BYTES + 1)])).catch((e) => e));
  assert.ok(large.out instanceof StudioError && large.out.message === "This file is larger than 5 MB, the largest CAD file read.");
  assert.equal(large.calls.length, 0);
  const empty = await played([{ body: answer() }], () => readStepFile("http://api.test", content, new Blob([])).catch((e) => e));
  assert.ok(empty.out instanceof StudioError && empty.out.message === "This file is empty." && empty.calls.length === 0);
  const full = await played([{ body: answer() }], () => readStepFile("http://api.test", content, new Blob([new Uint8Array(MAX_STEP_BYTES)])));
  assert.equal(full.calls.length, 1);
});

test("the preview shows each size row as it is and as the file would set it, and says which change", () => {
  const read = readStepRead(answer());
  assert.deepEqual([...STEP_ROWS], ["length", "width", "hole_diameter"]);
  assert.deepEqual(stepRows(read, FORM), [
    { key: "length", label: "Length (mm)", before: "250", after: "300", changes: true },
    { key: "width", label: "Width (mm)", before: "150", after: "150", changes: false },
    { key: "hole_diameter", label: "Hole diameter (mm)", before: "blank", after: "6.35", changes: true }]);
  const none = readStepRead(answer({ found: { length: "250", width: "150", thickness: "2.5", hole_diameter: null }, changes: [{ action: "row", key: "hole_diameter", value: "" }] }));
  assert.deepEqual(stepRows(none, { ...FORM, hole_diameter: "6" })[2], { key: "hole_diameter", label: "Hole diameter (mm)", before: "6", after: "blank", changes: true });
  const inches = readStepRead(answer({ units: "in-psi", unit: "in" }));
  assert.equal(stepRows(inches, { ...FORM, units: "in-psi" })[0].label, "Length (in)");
  assert.deepEqual(stepRows(readStepRead(refused), FORM), []);
  assert.equal(stepHolds(read), "A flat panel 300 by 150 mm, 2.5 mm thick, with one round hole of 6.35 mm at its centre.");
  assert.equal(stepHolds(none), "A flat panel 250 by 150 mm, 2.5 mm thick, with no hole.");
  assert.deepEqual(changedRows(read.changes), { length: "300", hole_diameter: "6.35" });
  assert.deepEqual(changedRows([{ action: "row", key: "thickness", value: "2.5" }, { action: "row", key: "library", value: "x" }, { action: "hold", key: "length", value: "1" }]), {},
    "a thickness, another row or another kind of change is never a file's to set");
});

test("the file's thickness stands beside the layup's, the difference in plain words, and is never a change", () => {
  const not = "The thickness is not changed: a plate's thickness is the sum of its plies, set under Layup.";
  assert.equal(stepThickness(readStepRead(answer())), `The file is 2.5 mm thick and the layup is 1.46304 mm (8 plies): the file is 1.03696 mm thicker. ${not}`);
  const thinner = answer({ found: { length: "300", width: "150", thickness: "1", hole_diameter: null }, layup: { thickness: "1.46304", plies: 8, difference: "0.46304", file_is: "thinner" } });
  assert.equal(stepThickness(readStepRead(thinner)), `The file is 1 mm thick and the layup is 1.46304 mm (8 plies): the file is 0.46304 mm thinner. ${not}`);
  const same = answer({ found: { length: "300", width: "150", thickness: "1.46304", hole_diameter: null }, layup: { thickness: "1.46304", plies: 8, difference: "0", file_is: "the same" } });
  assert.equal(stepThickness(readStepRead(same)), "The file is 1.46304 mm thick, the same as the layup (8 plies).");
  assert.equal(stepThickness(readStepRead(answer({ layup: null }))),
    `The file is 2.5 mm thick. The plate's thickness comes from its layup, which is not set yet, so the two are not compared. ${not}`);
  assert.ok(!readStepRead(answer()).changes.some((c) => c.key === "thickness"));
});

test("the preview says which side became the length, the file's unit, and what the check would then stop at", () => {
  assert.deepEqual(stepNotes(readStepRead(answer())), ["The panel is turned in the file, so its longer side is read as the length.",
    "The file states its sizes in inches; they are shown here in mm, the plate's unit."]);
  assert.deepEqual(stepNotes(readStepRead(answer({ length_from: "axes", file_unit: "millimetres" })))[0],
    "The panel lies in the file as a plate is drawn here, so its side along y is the length and its side along x the width.");
  assert.equal(stepThen(readStepRead(answer())), null);
  const then = readStepRead(answer({ then: { message: "the nodes around the hole must leave the inner square inside the width", rows: ["Nodes around the hole"] } }));
  assert.equal(stepThen(then), "With these sizes the setup check would stop at: the nodes around the hole must leave the inner square inside the width");
});

test("a refusal says what the file holds, the check's own words when the check refused the sizes, and never a word the page bans", () => {
  assert.deepEqual(stepRefusal(readStepRead(refused)), { words: refused.problem, check: null });
  const checked = readStepRead({ ...refused, problem: "The file holds a flat panel of 100 by 60 mm, and this plate's own check does not accept those sizes.",
    check: { state: "fail", message: "the two tabs, 120 mm, must be shorter than the length, 100 mm", rows: ["Length (mm)"] } });
  assert.equal(stepRefusal(checked).check, "the two tabs, 120 mm, must be shorter than the length, 100 mm");
  // words that name a folder, a tool or an error's trace are not shown: the plain thing is said instead
  for (const problem of ["could not read /srv/live/step-x1/shape.step", "Traceback (most recent call last)", "studio_tool.py failed", "the engine stopped"]) {
    assert.equal(stepRefusal(readStepRead({ ...refused, problem })).words, STEP_NOT_READ);
  }
  assert.equal(stepRefusal(readStepRead({ ...refused, problem: null })).words, STEP_NOT_READ);
  const said = [STEP_CONTROL, STEP_HINT, NOT_A_STEP_NAME, STEP_STALE, STEP_NOT_READ, stepWhy("panel.step"), stepHolds(readStepRead(answer())),
    stepThickness(readStepRead(answer())), ...stepNotes(readStepRead(answer())), refused.problem];
  for (const words of said) assert.deepEqual(bannedIn(words), [], words);
});

test("a file is told by its name's ending, and the version says where its sizes came from", () => {
  for (const name of ["panel.step", "PANEL.STP", " panel.Step "]) assert.ok(isStepName(name), name);
  for (const name of ["panel.stl", "panel.step.txt", "step", "panel.inp", ""]) assert.ok(!isStepName(name), name);
  assert.equal(stepWhy("panel rev B.step"), "Read from panel rev B.step");
  assert.equal(stepWhy(""), "Read from a CAD file");
  assert.ok(stepWhy("x".repeat(1000)).length <= 400, "a version's reason is at most 400 characters");
  assert.ok(sameLines(["a", "b"], ["a", "b"]) && !sameLines(["a"], ["a", "b"]) && !sameLines(["a", "b"], ["b", "a"]));
});

test("the changes are previewed on the kept project and applied on its digest, by the engineer, with the reason", async () => {
  const changes = readStepRead(answer()).changes;
  const id = "0f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00";
  const record = { id, kind: "fea", name: "Panel", content: { form: { ...FORM, length: "300" }, plate: {} }, form_version: "0.9", units: "mm-MPa", designation: null,
    last_check_run_id: null, created_at: "2026-12-01T10:00:00+00:00", updated_at: "2026-12-01T10:00:01+00:00", jobs: [] };
  const preview = await played([{ body: { ok: true, done: answer().done, refused: [], digest: "b".repeat(64), setup: {}, content: {} } }],
    () => previewProjectChanges("http://api.test", id, changes));
  assert.deepEqual(preview.out, { ok: true, done: answer().done, digest: "b".repeat(64), refused: [] });
  assert.equal(preview.calls[0].url, `http://api.test/v1/projects/${id}/setup-changes`);
  assert.deepEqual(JSON.parse(String(preview.calls[0].init.body)), { changes });
  const applied = await played([{ body: { ok: true, done: answer().done, refused: [], digest: "b".repeat(64), setup: {}, content: {}, project: record, version: {} } }],
    () => applyProjectChanges("http://api.test", id, changes, "b".repeat(64), "Read from panel.step"));
  assert.equal(applied.out.id, id);
  assert.deepEqual(JSON.parse(String(applied.calls[0].init.body)), { changes, apply: true, base: "b".repeat(64), by: "you", why: "Read from panel.step" });
  const stale = await played([{ status: 409, body: { detail: "The model changed since this change was worked out. Look at it again and redo the change." } }],
    () => applyProjectChanges("http://api.test", id, changes, "b".repeat(64), "Read from panel.step").catch((e) => e));
  assert.ok(stale.out instanceof StudioError && stale.out.status === 409);
});
