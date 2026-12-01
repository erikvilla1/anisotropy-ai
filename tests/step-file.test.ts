import { test } from "node:test";
import assert from "node:assert/strict";
import { newProject } from "../lib/project-store";
import { applyProjectChanges, base64Of, MAX_STEP_BYTES, previewProjectChanges, readStepFile, readStepRead, RECORDS_HEADER, StudioError, type StepRead } from "../lib/studio-api";
import { bannedIn } from "../lib/studio-copy";
import { blankForm, exampleForm, PLATE_TEST, type StudioForm } from "../lib/studio-form";
import { switchUnits } from "../lib/studio-chat";
import { applyStepRead, rowsAfterApply } from "../lib/step-apply";
import { changedRows, isStepName, NOT_A_STEP_NAME, sameLines, STEP_CONTROL, STEP_HINT, STEP_MOVED, STEP_MOVED_APPLIED, STEP_NOT_READ, STEP_ROWS, STEP_STALE, STEP_WHY,
  stepAnnounced, stepChangedWords, stepControlShown, stepHolds, stepKeptWords, stepNotes, stepRefusal, stepRows, stepThen, stepThickness } from "../lib/step-file";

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
  assert.deepEqual(stepNotes(readStepRead(answer())), ["The panel is turned in the file, so its longer side is taken as the length and its shorter side as the width.",
    "The file states its sizes in inches; they are shown here in mm, the plate's unit."]);
  // a panel that lies as a plate is drawn keeps its side along y as the length even when that is the shorter one: said in so many words
  assert.deepEqual(stepNotes(readStepRead(answer({ length_from: "axes", file_unit: "millimetres" })))[0],
    "The length is the panel's side along y in the file and the width its side along x, as a plate is drawn here, whichever of the two is longer.");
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
  const said = [STEP_CONTROL, STEP_HINT, NOT_A_STEP_NAME, STEP_STALE, STEP_MOVED, STEP_MOVED_APPLIED, STEP_NOT_READ, STEP_WHY, stepHolds(readStepRead(answer())),
    stepThickness(readStepRead(answer())), ...stepNotes(readStepRead(answer())), ...stepNotes(readStepRead(answer({ length_from: "axes" }))),
    stepAnnounced("panel.step", readStepRead(answer())), refused.problem];
  for (const words of said) assert.deepEqual(bannedIn(words), [], words);
});

test("the reader's refusals and the service's two ways of saying wait are shown as they were written", async () => {
  for (const problem of [
    "The file defines its length unit as so many of another defined unit, not of a metric one (a foot as 12 inches, say). Such a unit is not read: a unit is read when it is metric, or defined as so many of a metric unit.",
    "The file holds a number that cannot be a size: it is not a number, is infinite, or is larger than 1e12. Nothing was read from it.",
    "The file's sizes could not be checked against the unit it states (inches): the corner points in its text and the shape read from it do not agree, so nothing was read from it.",
    "The file's numbers are too coarse to read the panel: its corners do not lie on its two faces, by less than 0.001 mm. Save the file with more digits and read it again.",
    "The outline is not a rectangle: its opposite sides differ by 0.5 mm (its four sides are 60 mm, 100 mm, 60.5 mm, 100 mm).",
  ]) assert.deepEqual(stepRefusal(readStepRead({ ...refused, problem })), { words: problem, check: null });
  const content = { form: FORM, plate: {} };
  for (const detail of ["A file of yours is being read already. Wait for its answer, then read the next file.", "The file reader is busy. Try again in a moment."]) {
    const told = await played([{ status: 429, body: { detail } }], () => readStepFile("http://api.test", content, new Blob(["ISO-10303-21;"])).catch((e) => e));
    assert.ok(told.out instanceof StudioError && told.out.status === 429);
    assert.equal(told.out.message, detail);
  }
});

test("a file is told by its name's ending, and the version says its sizes came from a CAD file without naming the file", () => {
  for (const name of ["panel.step", "PANEL.STP", " panel.Step "]) assert.ok(isStepName(name), name);
  for (const name of ["panel.stl", "panel.step.txt", "step", "panel.inp", ""]) assert.ok(!isStepName(name), name);
  // the reason is fixed words: a version is kept in the browser's storage and on the server, and the file's name goes to neither
  assert.equal(STEP_WHY, "Read from a CAD file");
  assert.ok(STEP_WHY.length <= 400, "a version's reason is at most 400 characters");
  assert.ok(sameLines(["a", "b"], ["a", "b"]) && !sameLines(["a"], ["a", "b"]) && !sameLines(["a", "b"], ["b", "a"]));
});

test("the control is drawn on a plate where the page reaches a service, and nowhere else", () => {
  const plate = { ...blankForm(), test: PLATE_TEST };
  assert.equal(stepControlShown(plate, true), true);
  assert.equal(stepControlShown(plate, false), false, "no service to read the file");
  assert.equal(stepControlShown({ ...blankForm(), test: "unnotched tension" }, true), false, "a coupon's size is not read from a file");
  assert.equal(stepControlShown(blankForm(), true), false, "no test picked yet");
});

test("a screen reader is told what a preview holds when it appears, and nothing for a refusal, whose card is an alert", () => {
  assert.equal(stepAnnounced("panel.step", readStepRead(answer())),
    "panel.step was read. A flat panel 300 by 150 mm, 2.5 mm thick, with one round hole of 6.35 mm at its centre. Nothing changes until you apply it.");
  assert.equal(stepAnnounced("panel.step", readStepRead(answer({ changes: [], done: [] }))),
    "panel.step was read. A flat panel 300 by 150 mm, 2.5 mm thick, with one round hole of 6.35 mm at its centre. The plate already has these sizes.");
  assert.equal(stepAnnounced("panel.step", readStepRead(refused)), "");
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
    () => applyProjectChanges("http://api.test", id, changes, "b".repeat(64), STEP_WHY));
  assert.equal(applied.out.id, id);
  assert.deepEqual(JSON.parse(String(applied.calls[0].init.body)), { changes, apply: true, base: "b".repeat(64), by: "you", why: "Read from a CAD file" });
  const stale = await played([{ status: 409, body: { detail: "The model changed since this change was worked out. Look at it again and redo the change." } }],
    () => applyProjectChanges("http://api.test", id, changes, "b".repeat(64), STEP_WHY).catch((e) => e));
  assert.ok(stale.out instanceof StudioError && stale.out.status === 409);
});

// --- Apply, played request by request (lib/step-apply.ts) ---------------------------------------------------------------------------

const ID = "0f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00";
const PLATE_FORM = { ...blankForm(), ...FORM };
const project = (id: string = ID) => ({ ...newProject(PLATE_FORM, "2026-12-01T10:00:00.000Z", id), name: "Panel" });
const recordOf = (form: Record<string, string>) => ({ id: ID, kind: "fea", name: "Panel", content: { form, plate: { supports: [], loads: [], regions: [] } }, form_version: "0.9",
  units: "mm-MPa", designation: null, last_check_run_id: null, created_at: "2026-12-01T10:00:00+00:00", updated_at: "2026-12-01T10:00:01+00:00", jobs: [] });
const AFTER = { ...PLATE_FORM, length: "300", hole_diameter: "6.35" };
const previewed = { ok: true, done: answer().done, refused: [], digest: "b".repeat(64), setup: {}, content: {} };
const SERVED = [{ body: recordOf(PLATE_FORM) }, { body: previewed }, { body: { ...previewed, project: recordOf(AFTER), version: {} } }];
/** What the page shows when asked for the nth time: "same" until then. Apply asks before each request and once after the last. */
const from = (nth: number, then: "edited" | "other") => { let asked = 0; return () => (++asked >= nth ? then : "same"); };

test("Apply saves the project, previews the file's changes on it and applies them on that preview's digest, with no name of the file in any request", async () => {
  const read = readStepRead(answer());
  const { out, calls } = await played(SERVED, () => applyStepRead("http://api.test", project(), read, () => "same"));
  assert.equal(out.state, "applied");
  assert.deepEqual(out.state === "applied" && [out.project.id, out.project.form.length, out.project.form.hole_diameter], [ID, "300", "6.35"]);
  assert.deepEqual(calls.map((call) => [call.init.method, call.url]), [["PUT", `http://api.test/v1/projects/${ID}`],
    ["POST", `http://api.test/v1/projects/${ID}/setup-changes`], ["POST", `http://api.test/v1/projects/${ID}/setup-changes`]]);
  assert.deepEqual(JSON.parse(String(calls[1].init.body)), { changes: read.changes });
  assert.deepEqual(JSON.parse(String(calls[2].init.body)), { changes: read.changes, apply: true, base: "b".repeat(64), by: "you", why: "Read from a CAD file" });
  assert.equal(applyStepRead.length, 4, "Apply is given the address, the project, the answer and what is open: the file's name is not among them");
});

test("another project opened between Apply's requests gets nothing of this one, and nothing is applied unless the service had made the change already", async () => {
  const read = readStepRead(answer());
  for (const [nth, requests] of [[1, 0], [2, 1], [3, 2]] as const) {
    const { out, calls } = await played(SERVED, () => applyStepRead("http://api.test", project(), read, from(nth, "other")));
    assert.deepEqual(out, { state: "moved", kept: null }, `another project open when asked for the ${nth}th time`);
    assert.equal(calls.length, requests);
    assert.ok(!calls.some((call) => String(call.init.body ?? "").includes('"apply"')), "the change is not made for a project that is no longer open");
  }
  // the change was made on the service for the project the file was read for, and the other project was opened before the answer came
  const late = await played(SERVED, () => applyStepRead("http://api.test", project(), read, from(4, "other")));
  assert.equal(late.out.state, "moved");
  assert.deepEqual(late.out.state === "moved" && late.out.kept && [late.out.kept.id, late.out.kept.form.length], [ID, "300"], "it is the first project's, to keep as that project");
  assert.equal(late.calls.length, 3);
});

test("a row edited between Apply's requests applies nothing, and a row edited while the change is being made keeps what was typed over the service's answer", async () => {
  const read = readStepRead(answer());
  for (const [nth, requests] of [[1, 0], [2, 1], [3, 2]] as const) {
    const { out, calls } = await played(SERVED, () => applyStepRead("http://api.test", project(), read, from(nth, "edited")));
    assert.deepEqual(out, { state: "stale" }, `the setup edited when asked for the ${nth}th time`);
    assert.equal(calls.length, requests);
  }
  const late = await played(SERVED, () => applyStepRead("http://api.test", project(), read, from(4, "edited")));
  assert.equal(late.out.state, "applied", "the version is kept on the service: its setup is the project's");
  // the second review: the page put the service's rows in whole, and a value typed while the change was being made vanished. The rows
  // edited meanwhile keep what was typed, a row the file set among them; every other row is the service's
  const served: Record<string, string> = late.out.state === "applied" ? late.out.project.form : {};
  const typed = { ...PLATE_FORM, width: "140", length: "280" };
  const after = rowsAfterApply<Record<string, string>>(served, PLATE_FORM, typed);
  assert.deepEqual(after.kept.sort(), ["length", "width"]);
  assert.deepEqual([after.rows.length, after.rows.width, after.rows.hole_diameter], ["280", "140", "6.35"], "typed, typed, and the file's");
  assert.deepEqual(rowsAfterApply<Record<string, string>>(served, PLATE_FORM, PLATE_FORM), { rows: served, kept: [] }, "nothing typed: the service's rows as they are");
  assert.equal(stepKeptWords(["width"], PLATE_FORM), "Width (mm) was edited while the sizes were applied, and keeps what you typed.");
  assert.equal(stepKeptWords(["length", "width"], PLATE_FORM), "Length (mm) and Width (mm) were edited while the sizes were applied, and keep what you typed.");
  assert.deepEqual(bannedIn(stepKeptWords(["length", "width"], PLATE_FORM)), []);
});

test("the units or the test changed while the file's sizes were being applied keep nothing of the file, and the page says to read it again", () => {
  // the third review's units-race.ts: a new plate, its sizes blank, sized from a file of 300 by 100 mm with a 6 mm hole; "switch to
  // inches" in the chat while the last request ran. Every row changed meanwhile, the units among them, was laid over the service's rows:
  // a plate 300 inches long, and the page said the units "keep what you typed"
  const before = { ...exampleForm("2026-12-01"), test: PLATE_TEST, units: "mm-MPa", length: "", width: "", hole_diameter: "" } as Record<string, string>;
  const served = { ...before, length: "300", width: "100", hole_diameter: "6" };
  const now = switchUnits(before as StudioForm, "in-psi").form as Record<string, string>;
  const after = rowsAfterApply(served, before, now);
  assert.equal(after.stale, "units");
  assert.deepEqual(after.rows, now, "the rows as they are on the page now: none of the file's millimetres under inches");
  assert.deepEqual([after.rows.units, after.rows.length, after.rows.width, after.rows.hole_diameter], ["in-psi", "", "", ""]);
  assert.deepEqual(after.kept, []);
  const tested = rowsAfterApply(served, before, { ...before, test: "unnotched tension" });
  assert.equal(tested.stale, "test");
  assert.deepEqual(tested.rows, { ...before, test: "unnotched tension" });
  assert.equal(stepChangedWords("units"), "The units changed while the file's sizes were being applied, so they are not kept here: read the file again.");
  assert.equal(stepChangedWords("test"), "The test changed while the file's sizes were being applied, so they are not kept here: read the file again.");
  assert.deepEqual(bannedIn(stepChangedWords("units")), []);
  assert.equal(rowsAfterApply(served, before, { ...before, width: "90" }).stale, undefined, "another row typed meanwhile is kept as typed, as before");
});

test("the units switched there and back while the file's sizes were being applied keep nothing of the file, and lay no blank over them (fourth review, m1)", () => {
  // the fourth review's units-race.ts: millimetres, inches and millimetres again while the last request ran. The units began and ended
  // the same, so the rows the switch blanked were laid over the service's 300 and 100 as typed, and the page said "keep what you typed"
  const sized = { ...exampleForm("2026-12-01"), test: PLATE_TEST, units: "mm-MPa", length: "250", width: "36", hole_diameter: "" } as Record<string, string>;
  const served = { ...sized, length: "300", width: "100", hole_diameter: "6" };
  const back = switchUnits(switchUnits(sized as StudioForm, "in-psi").form, "mm-MPa").form as Record<string, string>;
  assert.equal(back.units, sized.units);
  const after = rowsAfterApply(served, sized, back, "units"); // the page says the units changed meanwhile (`switchedSince`)
  assert.equal(after.stale, "units");
  assert.deepEqual([after.rows, after.kept], [back, []], "the rows as they are on the page: none of the file's, and nothing said to be typed");
  assert.equal(rowsAfterApply(served, sized, sized, "test").stale, "test");
});

test("a preview the service no longer gives, a setup changed there, a fault and a service with no projects each come to their own end", async () => {
  const read = readStepRead(answer());
  const run = (answers: Parameters<typeof played>[0], which = project()) => played(answers, () => applyStepRead("http://api.test", which, read, () => "same"));
  const other = await run([SERVED[0], { body: { ...previewed, done: ["Length (mm): 250 → 301"] } }]);
  assert.deepEqual([other.out, other.calls.length], [{ state: "stale" }, 2], "the preview no longer says what was shown");
  const refusedThere = await run([SERVED[0], { body: { ...previewed, ok: false, done: [], refused: [{ reason: "no such row" }] } }]);
  assert.deepEqual([refusedThere.out, refusedThere.calls.length], [{ state: "stale" }, 2]);
  const changed = await run([SERVED[0], SERVED[1], { status: 409, body: { detail: "The model changed since this change was worked out. Look at it again and redo the change." } }]);
  assert.deepEqual(changed.out, { state: "stale" });
  const fault = await run([{ status: 500, body: { detail: "Internal Server Error" } }]);
  assert.equal(fault.out.state, "problem");
  assert.ok(fault.out.state === "problem" && fault.out.words.length > 0 && fault.calls.length === 1);
  // no project is kept on the service (records off, or a service that has no such address): the rows are set in the browser
  const off = await run([{ status: 503, body: { detail: "Records are switched off on this server, so there is nothing to read" }, headers: { [RECORDS_HEADER]: "off" } }]);
  assert.deepEqual([off.out, off.calls.length], [{ state: "local", rows: { length: "300", hole_diameter: "6.35" } }, 1]);
  const none = await run([{ status: 404, body: { detail: "Not Found" } }]);
  assert.deepEqual(none.out, { state: "local", rows: { length: "300", hole_diameter: "6.35" } });
  const here = await run(SERVED, project("local-1"));
  assert.deepEqual([here.out, here.calls.length], [{ state: "local", rows: { length: "300", hole_diameter: "6.35" } }, 0], "a project kept in this browser alone");
  const gone = await played([{ status: 404, body: { detail: "Not Found" } }], () => applyStepRead("http://api.test", project(), read, from(2, "other")));
  assert.deepEqual(gone.out, { state: "moved", kept: null }, "and no row is set in another project");
});
