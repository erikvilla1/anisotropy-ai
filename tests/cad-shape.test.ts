import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { blankForm } from "../lib/studio-form";
import { newProject } from "../lib/project-store";
import { StudioError } from "../lib/studio-api";
import {
  applicable, applyShapeChanges, classChanges, classWords, drawable, judgedWords, markedRows, readShapeMap, readShapePreview, sendHeld, shownSize, sketchForm,
  type ShapeChange,
} from "../lib/cad-shape";
import { routeCadAsk } from "../lib/cad-chat";

// The CAD page's reading of the shape routes (ADR-0148, ADR-0149): the shape map and its previews as the API answered them for four
// setups (tests/fixtures/cad, made from the API by the fixture script named in each file's `about`), what the page shows of them, and
// Apply as it goes on the service and in a browser with no kept project.

type Fixture = { setup: { form: Record<string, string> }; read: unknown; previews: { changes: ShapeChange[]; preview: unknown }[] };
const fixture = (name: string): Fixture => JSON.parse(readFileSync(new URL(`./fixtures/cad/${name}.json`, import.meta.url), "utf8"));
const coupon = fixture("coupon"), blank = fixture("coupon-blank"), plate = fixture("plate"), tabs = fixture("coupon-tabs");

test("a coupon with plies and no sizes reads with the sizes the standard chose, drawn from those sizes but never written back", () => {
  const shape = readShapeMap(coupon.read);
  assert.equal(shape.template, "coupon");
  assert.equal(shape.units.length, "mm");
  const length = shape.sizes.find((s) => s.key === "length")!;
  assert.deepEqual(shownSize(length), { text: "250", chosen: true });
  assert.equal(drawable(shape), true);
  const form = { ...blankForm(), ...coupon.setup.form };
  const drawn = sketchForm(form, shape);
  assert.deepEqual([drawn.length, drawn.width, drawn.tab_length], ["250", "25", "56"]);
  assert.equal(form.length, "", "the project's own row stays blank: the size is still the software's to choose");
  assert.equal(judgedWords(shape.judged), "The part can be made from these sizes.");
});

test("a blank customer coupon has no size to draw, is judged as needing its sizes, and offers the standard's classes as buttons", () => {
  const shape = readShapeMap(blank.read);
  assert.equal(drawable(shape), false);
  assert.equal(shape.judged?.state, "fail");
  assert.match(judgedWords(shape.judged), /^The part cannot be made yet: /);
  assert.ok(markedRows(shape.judged).size > 0, "the rows the check names are marked");
  const classes = shape.standard?.classes ?? [];
  assert.ok(classes.length >= 3);
  const zero = classes.find((c) => c.sizes.width === 15)!;
  assert.equal(classWords(zero.sizes, "mm"), "250 × 15 mm, 56 mm tabs");
  assert.deepEqual(classChanges(zero.sizes).map((c) => c.action === "set" && `${c.size}=${c.value}`).sort(), ["length=250", "tab_length=56", "width=15"]);
});

test("sizes set on a blank coupon are fine, and the whole part waits on what FEA sets", () => {
  const preview = readShapePreview(blank.previews[0].preview);
  assert.equal(preview.ok, true);
  assert.equal(preview.judged.state, "incomplete");
  assert.match(judgedWords(preview.judged), /^The sizes are fine\. The whole part is checked once FEA has .*its plies/);
  assert.equal(applicable(preview), true);
  assert.deepEqual(preview.rows, { length: "250", width: "15", tab_length: "56" });
  assert.equal(drawable(preview.shape), true);
});

test("a preview the check refuses, or one with a change refused, cannot be applied; the refusal is the API's own words", () => {
  const longer = readShapePreview(coupon.previews[0].preview);
  assert.equal(applicable(longer), true);
  assert.deepEqual(longer.done, ["Length (mm): blank → 300 (the chosen 250 × 1.2)"]);
  const huge = readShapePreview(coupon.previews[1].preview);
  assert.equal(huge.judged.state, "fail");
  assert.equal(applicable(huge), false);
  const narrow = readShapePreview(coupon.previews[2].preview);
  assert.equal(narrow.ok, false);
  assert.equal(applicable(narrow), false);
  assert.deepEqual(narrow.refused, [{ change: 1, reason: "Width (mm) must be above 0; it would be -5" }]);
});

test("a plate's hole and a coupon's tabs read as features with the sizes each needs", () => {
  const shape = readShapeMap(plate.read);
  assert.equal(shape.template, "plate");
  const hole = shape.features.find((f) => f.id === "hole")!;
  assert.equal(hole.on, false);
  assert.deepEqual(hole.needs, ["hole_diameter"]);
  const after = readShapePreview(plate.previews[0].preview);
  assert.equal(after.shape.features.find((f) => f.id === "hole")?.on, true);
  const tabbed = readShapeMap(tabs.read);
  assert.equal(tabbed.features.find((f) => f.id === "tabs")?.on, true);
  const off = readShapePreview(tabs.previews[0].preview);
  assert.equal(off.shape.features.find((f) => f.id === "tabs")?.on, false);
  assert.deepEqual(off.rows, { tab_thickness: "", tab_bevel: "" });
});

test("on a coupon its grips hold, a length said of its tabs is its tab length; a thickness or a bevel is of bonded tabs, refused with an example", () => {
  const none = readShapeMap(blank.read); // a first draft's coupon, its tab length still to give (the whole flow run live, 2026-12-03)
  const route = (text: string) => routeCadAsk(text, none, { blank: false, pending: false, plates: false });
  const tabLength = (value: string) => ({ route: "cad-change", changes: [{ action: "set", size: "tab_length", value, unit: "mm" }] });
  for (const said of ["56 mm tabs", "56mm tabs", "add 56 mm tabs", "tabs of 56 mm", "tabs 56 mm", "56 mm long tabs", "tab length 56 mm"]) {
    assert.deepEqual(route(said), tabLength("56"), said);
  }
  assert.deepEqual(route("length 250, width 25, 56 mm tabs"), { route: "cad-change", changes: [
    { action: "set", size: "length", value: "250" }, { action: "set", size: "width", value: "25" }, ...tabLength("56").changes] });
  for (const said of ["tabs 1.5 mm thick", "1.5 mm thick tabs", "add tabs with a 7° bevel"]) {
    const read = route(said);
    assert.equal(read.route, "cad-refused", said);
    assert.match((read as { reason: string }).reason, /^Bonded tabs aren't offered on this coupon\. .* for example: “56 mm tabs”\.$/, said);
  }
  assert.equal(route("make the tabs 5 mm longer").route, "cad-change", "a change by an amount stays a change of the size there");
});

test("an answer that is not a shape is refused in plain words, and the reason goes to the console only", () => {
  const warn = console.warn;
  console.warn = () => {};
  try {
    assert.throws(() => readShapeMap({ template: "wing" }), (e: unknown) => e instanceof StudioError && e.message === "The part's shape could not be read. Try again.");
    assert.throws(() => readShapePreview({ ok: true }), (e: unknown) => e instanceof StudioError && e.message === "The preview could not be read. Try again.");
  } finally { console.warn = warn; }
});

test("the check's words: each state in one line, the answer first", () => {
  assert.equal(judgedWords(null), "Checking the shape…");
  assert.match(judgedWords({ state: "warn", problems: [{ item: "Geometry valid", state: "warn", message: "the tabs are short", rows: [] }], waiting_on: [] }),
    /^The part can be made, with a warning: the tabs are short\.$/);
  assert.equal(judgedWords({ state: "unchecked", problems: [], waiting_on: [] }), "The shape could not be checked just now. Try again in a minute.");
});

test("the part goes to FEA as applied and only when the check does not refuse it: Send to FEA and the assistant say the same (ADR-0154)", () => {
  const sized = readShapeMap(coupon.read), none = readShapeMap(blank.read);
  assert.equal(sendHeld(sized, 0), null, "a part whose sizes are fine goes, though FEA has still to fill it");
  assert.equal(sendHeld(null, 0), null, "a part not read yet goes too: FEA checks it itself");
  const pending = sendHeld(sized, 1) ?? "";
  assert.match(pending, /^Apply the change shown first\. /);
  const refused = sendHeld(none, 0) ?? "";
  assert.match(refused, /^The part can't go to FEA yet\. Length \(mm\): required/);
  assert.ok(refused.endsWith("."));
  const route = (text: string, shape = sized, pendingNow = false) => routeCadAsk(text, shape, { blank: false, pending: pendingNow, plates: false });
  assert.deepEqual(route("send it to FEA"), { route: "cad-section", target: "fea" });
  // a bonded joint has no shape here: its own FEA page reads it, even beside a panel (ADR-0184 amendment 3)
  assert.deepEqual(routeCadAsk("a carbon panel bonded to a steel strap with a stepped lap joint", null, { blank: true, pending: false, plates: true }),
    { route: "cad-section", target: "joint" });
  assert.deepEqual(route("send it to FEA", sized, true), { route: "cad-ask", question: pending }, "a change shown: apply or put away first");
  assert.deepEqual(route("run it in fea", none), { route: "cad-refused", reason: refused });
  assert.deepEqual(route("apply", sized, true), { route: "cad-apply" }, "apply still applies the change shown");
});

// ------------------------------------------------------------------------------------------------------------------ Apply

const ID = "0f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e01";
const FORM = { ...blankForm(), ...coupon.setup.form };
const recordOf = (form: Record<string, string>) => ({ id: ID, kind: "fea", name: "Coupon", content: { form, plate: { supports: [], loads: [], regions: [] } }, form_version: "0.9",
  units: "mm-MPa", designation: null, last_check_run_id: null, created_at: "2026-12-01T10:00:00+00:00", updated_at: "2026-12-01T10:00:01+00:00", jobs: [] });
const LONGER = coupon.previews[0];

async function withAnswers<T>(answers: { status?: number; body: unknown }[], run: () => Promise<T>): Promise<{ out: T; asked: { method: string; url: string; body: unknown }[] }> {
  const original = globalThis.fetch;
  const asked: { method: string; url: string; body: unknown }[] = [];
  globalThis.fetch = (async (url: string, init?: RequestInit) => {
    asked.push({ method: init?.method ?? "GET", url: String(url), body: init?.body ? JSON.parse(String(init.body)) : null });
    const answer = answers[asked.length - 1] ?? { status: 500, body: {} };
    return new Response(JSON.stringify(answer.body), { status: answer.status ?? 200, headers: { "Content-Type": "application/json" } });
  }) as typeof fetch;
  try { return { out: await run(), asked }; } finally { globalThis.fetch = original; }
}

test("Apply on a kept project saves it, previews the change once more, and applies it on that preview's digest, by whom and why", async () => {
  const project = newProject(FORM, "2026-12-01T10:00:00.000Z", ID);
  const preview = readShapePreview(LONGER.preview);
  const again = { ok: true, done: preview.done, digest: "c".repeat(64), refused: [] };
  const { out, asked } = await withAnswers([{ body: recordOf(FORM) }, { body: again }, { body: { ...again, project: recordOf({ ...FORM, length: "300" }) } }],
    () => applyShapeChanges("http://api.test", project, LONGER.changes, preview, "assistant", "make it 20 % longer", () => "same"));
  assert.deepEqual(asked.map((a) => `${a.method} ${new URL(a.url).pathname}`), [
    `PUT /v1/projects/${ID}`, `POST /v1/projects/${ID}/shape-changes`, `POST /v1/projects/${ID}/shape-changes`]);
  assert.deepEqual(asked[2].body, { changes: LONGER.changes, apply: true, base: "c".repeat(64), by: "assistant", why: "make it 20 % longer" });
  assert.equal(out.state, "applied");
  assert.equal(out.state === "applied" && out.project.kind === "fea" && out.project.form.length, "300");
});

test("Apply refuses when the service's preview no longer says what was shown, or the setup moved under it (409): nothing is applied", async () => {
  const project = newProject(FORM, "2026-12-01T10:00:00.000Z", ID);
  const preview = readShapePreview(LONGER.preview);
  const moved = await withAnswers([{ body: recordOf(FORM) }, { body: { ok: true, done: ["Length (mm): 250 → 260"], digest: "d".repeat(64) } }],
    () => applyShapeChanges("http://api.test", project, LONGER.changes, preview, "you", "Shape changed in CAD", () => "same"));
  assert.equal(moved.out.state, "stale");
  assert.equal(moved.asked.length, 2, "no apply was sent");
  const stale = await withAnswers([{ body: recordOf(FORM) }, { body: { ok: true, done: preview.done, digest: "e".repeat(64) } }, { status: 409, body: { detail: "stale" } }],
    () => applyShapeChanges("http://api.test", project, LONGER.changes, preview, "you", "Shape changed in CAD", () => "same"));
  assert.equal(stale.out.state, "stale");
});

test("Apply where the service keeps no project sets the preview's rows in this browser; a page that moved on gets nothing", async () => {
  const preview = readShapePreview(LONGER.preview);
  const local = newProject(FORM, "2026-12-01T10:00:00.000Z", "local-1");
  const { out, asked } = await withAnswers([], () => applyShapeChanges("http://api.test", local, LONGER.changes, preview, "you", "Shape changed in CAD", () => "same"));
  assert.equal(asked.length, 0, "a project the service never kept is not sent");
  assert.deepEqual(out, { state: "local", rows: { length: "300" } });
  const project = newProject(FORM, "2026-12-01T10:00:00.000Z", ID);
  const off = await withAnswers([{ status: 404, body: { detail: "Not Found" } }],
    () => applyShapeChanges("http://api.test", project, LONGER.changes, preview, "you", "Shape changed in CAD", () => "same"));
  assert.deepEqual(off.out, { state: "local", rows: { length: "300" } }, "an API with no projects route: the rows are set here");
  const gone = await withAnswers([], () => applyShapeChanges("http://api.test", project, LONGER.changes, preview, "you", "Shape changed in CAD", () => "other"));
  assert.deepEqual(gone.out, { state: "moved", kept: null });
  const edited = await withAnswers([], () => applyShapeChanges("http://api.test", project, LONGER.changes, preview, "you", "Shape changed in CAD", () => "edited"));
  assert.deepEqual(edited.out, { state: "stale" });
});
