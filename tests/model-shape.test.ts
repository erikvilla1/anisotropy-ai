import assert from "node:assert/strict";
import test from "node:test";
import { modelFileAnswer } from "../lib/model-file";
import { modelDownloadsOffered, readShapeParts, savedLine, settledLine, settledMeshLine, settledPlateLine, shapePartLines, STEP_FILE, STEP_FILE_NOTE, STEP_FILE_NOTE_ALONE, STEP_FILE_NOTE_ONE_MATERIAL, stepFileNote, withSettledMesh, withSettledPlateMesh, withSettledRows, type ShapeParts } from "../lib/model-shape";
import { MODEL_FILE_LABELS, modelFile, StudioError, type BendStudy, type HoleStudy, type PlateStudy } from "../lib/studio-api";
import { ANALYSIS_UNAVAILABLE, bannedIn } from "../lib/studio-copy";

/** The part table as the API sends it in `X-Anisotropy-Model-Parts`: JSON in ASCII, so the cubed sign travels escaped. These are the
 * values `fea/tools/studio_tool.py model --program step` wrote for a tension coupon with bonded tabs. */
const TABBED = String.raw`{"title":"IM7-UNT-L1","units":{"length":"mm","volume":"mm³","step":"mm"},"parts":[` +
  `{"name":"Laminate","kind":"laminate","layup":"[45/0/-45/90]s","plies":8,"ply_thickness":0.18288,"thickness":1.46304,"material":"IM7-8552","volume":9144.0,"in_model":true},` +
  ["Bottom tab, top face", "Bottom tab, bottom face", "Top tab, top face", "Top tab, bottom face"].map((name) =>
    `{"name":"${name}","kind":"tab","layup":null,"plies":null,"ply_thickness":null,"thickness":1.5,"material":"E-glass/epoxy","volume":1870.94,"in_model":false}`).join(",") + "]}";

const table = (parts: Partial<ShapeParts["parts"][number]>[], length = "mm"): ShapeParts => ({
  title: "T", units: { length, volume: `${length}³`, step: "mm" },
  parts: parts.map((part) => ({ name: "Laminate", kind: "laminate", layup: "[0/90]s", plies: 4, ply_thickness: 0.125, thickness: 0.5, material: "IM7-8552", volume: 1, in_model: true, ...part })),
});

test("the menu offers the shape after the solver files this visitor is offered, to everyone, under the name CAD (STEP) (ADR-0146)", () => {
  assert.deepEqual(modelDownloadsOffered(["abaqus", "ansys"]), ["abaqus", "ansys", "step"]);
  assert.deepEqual(modelDownloadsOffered(["abaqus"]), ["abaqus", "step"]); // where the Ansys file is closed, the shape is still offered
  assert.equal(STEP_FILE, "step");
  assert.equal(MODEL_FILE_LABELS.step, "CAD (STEP)");
  assert.equal(MODEL_FILE_LABELS.abaqus, "Abaqus input file (.inp)"); // the other two keep their names (ADR-0129)
  assert.equal(MODEL_FILE_LABELS.ansys, "Ansys input file (.cdb)");
});

test("the assistant's answer still offers the two solver files alone: the shape is the menu's (ADR-0146)", () => {
  assert.deepEqual(modelFileAnswer(null, { ansys: true, readOnly: false }).offers, ["abaqus", "ansys"]);
});

test("the part table that comes with the file is read as sent, and anything else is no table at all", () => {
  const read = readShapeParts(TABBED);
  assert.ok(read);
  assert.equal(read.title, "IM7-UNT-L1");
  assert.deepEqual(read.units, { length: "mm", volume: "mm³", step: "mm" });
  assert.equal(read.parts.length, 5);
  assert.deepEqual(read.parts[0], { name: "Laminate", kind: "laminate", layup: "[45/0/-45/90]s", plies: 8, ply_thickness: 0.18288, thickness: 1.46304,
    material: "IM7-8552", volume: 9144, in_model: true });
  assert.deepEqual(read.parts[4], { name: "Top tab, bottom face", kind: "tab", layup: null, plies: null, ply_thickness: null, thickness: 1.5,
    material: "E-glass/epoxy", volume: 1870.94, in_model: false });
  for (const raw of [null, undefined, "", "not json", "[]", "{}", '{"units":{"length":"mm","step":"mm"},"parts":[]}',
    '{"units":{"length":"mm","step":"mm"},"parts":[{"name":"Laminate"}]}', // no thickness: half a line is not printed
    '{"units":{"length":"mm","step":"mm"},"parts":[{"name":"","thickness":1}]}',
    '{"units":{"step":"mm"},"parts":[{"name":"Laminate","thickness":1}]}']) assert.equal(readShapeParts(raw), null, String(raw));
});

test("each solid has one line: its name, its layup as the coupon writes it, its plies, its thickness and its material", () => {
  const lines = shapePartLines(readShapeParts(TABBED)!);
  assert.equal(lines.length, 5);
  assert.equal(lines[0], "Laminate: [45/0/-45/90]s, 8 plies of 0.1829 mm, 1.463 mm thick, IM7-8552.");
  assert.equal(lines[1], "Bottom tab, top face: 1.5 mm thick, E-glass/epoxy. Drawn as stated. The analysis grips this length and does not include the tab's material.");
  assert.equal(new Set(lines).size, 5, "the lines are the list's keys: each is its own");
  // one material and no plies; one ply; a material that was not stated; inches
  assert.deepEqual(shapePartLines(table([{ name: "Coupon", kind: "coupon", layup: null, plies: null, ply_thickness: null, thickness: 3.2, material: "Nylon 6" }])),
    ["Coupon: one material, 3.2 mm thick, Nylon 6."]);
  assert.deepEqual(shapePartLines(table([{ layup: "[0]", plies: 1, ply_thickness: 1, thickness: 1 }])), ["Laminate: [0], 1 ply of 1 mm, 1 mm thick, IM7-8552."]);
  assert.deepEqual(shapePartLines(table([{ name: "Top tab, top face", kind: "tab", layup: null, plies: null, ply_thickness: null, thickness: 1.5, material: null, in_model: false }]))[0]
    .startsWith("Top tab, top face: 1.5 mm thick, material not stated. Drawn as stated."), true);
  assert.deepEqual(shapePartLines(table([{ ply_thickness: 0.0072, thickness: 0.0288 }], "in")), ["Laminate: [0/90]s, 4 plies of 0.0072 in, 0.0288 in thick, IM7-8552."]);
});

test("a laminate whose plies differ lists each ply's thickness from the bottom (ADR-0046 amendment 10)", () => {
  const raw = JSON.stringify({ title: "T", units: { length: "mm", volume: "mm³", step: "mm" }, parts: [
    { name: "Laminate", kind: "laminate", layup: "[0/90/0]", plies: 3, ply_thickness: null, ply_thicknesses: [0.2, 0.6, 0.2], thickness: 1,
      material: "IM7-8552", volume: 1, in_model: true }] });
  const read = readShapeParts(raw)!;
  assert.deepEqual(read.parts[0].ply_thicknesses, [0.2, 0.6, 0.2]);
  assert.deepEqual(shapePartLines(read), ["Laminate: [0/90/0], 3 plies of 0.2/0.6/0.2 mm from the bottom, 1 mm thick, IM7-8552."]);
  assert.equal(readShapeParts(raw.replace("[0.2,0.6,0.2]", "[0.2,-1,0.2]"))!.parts[0].ply_thicknesses, undefined); // a list that is not sizes is left out
});

test("what the page says of a STEP file states where the layup is and stays in the product's words (ADR-0146, ADR-0091)", () => {
  assert.match(STEP_FILE_NOTE, /one solid at its thickness, in millimetres/);
  assert.match(STEP_FILE_NOTE, /holds no plies, so the layup is listed here and in the file's first lines/);
  assert.equal(stepFileNote(readShapeParts(TABBED)), STEP_FILE_NOTE);
  // a coupon of one material has no layup to list: the note names the material, as its part line does
  const plastic = table([{ name: "Coupon", kind: "coupon", layup: null, plies: null, ply_thickness: null, thickness: 3.2, material: "Nylon 6" }]);
  assert.equal(stepFileNote(plastic), STEP_FILE_NOTE_ONE_MATERIAL);
  assert.equal(STEP_FILE_NOTE_ONE_MATERIAL, "Each part is one solid at its thickness, in millimetres. The file holds the shape only, so the material is listed here and in the file's first lines.");
  assert.doesNotMatch(STEP_FILE_NOTE_ONE_MATERIAL, /layup|plies/);
  // a plastic coupon with tabs is still one material and no layup; a laminate beside a part without plies still has its layup listed
  assert.equal(stepFileNote(table([{ layup: null, plies: null }, { name: "Top tab, top face", kind: "tab", layup: null, plies: null, in_model: false }])), STEP_FILE_NOTE_ONE_MATERIAL);
  assert.equal(stepFileNote(table([{}, { name: "Top tab, top face", kind: "tab", layup: null, plies: null, in_model: false }])), STEP_FILE_NOTE);
  // no table came with the file (it is left out past the header's limit): the note lists nothing "here" and is true of either model
  assert.equal(stepFileNote(null), STEP_FILE_NOTE_ALONE);
  assert.equal(STEP_FILE_NOTE_ALONE, "Each part is one solid at its thickness, in millimetres. The file holds the shape only; what each part is made of is in the file's first lines.");
  assert.doesNotMatch(STEP_FILE_NOTE_ALONE, /here|layup/);
  assert.equal(savedLine("step", MODEL_FILE_LABELS.step), "Saved the STEP file.");
  assert.equal(savedLine("ansys", MODEL_FILE_LABELS.ansys), "Saved the Ansys input file (.cdb)."); // as before (ADR-0129)
  const said = [MODEL_FILE_LABELS.step, STEP_FILE_NOTE, STEP_FILE_NOTE_ONE_MATERIAL, STEP_FILE_NOTE_ALONE, savedLine("step", MODEL_FILE_LABELS.step), ...shapePartLines(readShapeParts(TABBED)!)];
  for (const line of said) {
    assert.deepEqual(bannedIn(line), [], line);
    assert.doesNotMatch(line, /[—–]/, line); // no dash used as punctuation
  }
});

test("the page asks for the shape as it asks for the other files, and reads the name and the part table from the answer's headers", async () => {
  const calls: { url: string; init: RequestInit }[] = [];
  const original = globalThis.fetch;
  const step = "ISO-10303-21;\nHEADER;\n";
  try {
    globalThis.fetch = (async (url: string, init: RequestInit) => {
      calls.push({ url, init });
      return new Response(step, { status: 200, headers: { "Content-Type": "model/step", "X-Anisotropy-Model-File": "IM7-UNT-L1.step", "X-Anisotropy-Model-Parts": TABBED } });
    }) as typeof fetch;
    const file = await modelFile("http://api.test/", { test: "unnotched tension" }, "step");
    assert.equal(calls[0].url, "http://api.test/v1/coupon-jobs/model?program=step");
    assert.equal(calls[0].init.method, "POST");
    assert.deepEqual(JSON.parse(String(calls[0].init.body)), { values: { test: "unnotched tension" } });
    assert.equal(file.name, "IM7-UNT-L1.step");
    assert.equal(file.text, step);
    assert.equal(file.parts?.parts.length, 5);
    // a solver file has no part table, whatever the answer carries; a STEP file without its name or table is still saved, under a plain name
    assert.equal((await modelFile("http://api.test", {}, "abaqus")).parts, null);
    globalThis.fetch = (async () => new Response(step, { status: 200 })) as typeof fetch;
    const bare = await modelFile("http://api.test", {}, "step");
    assert.deepEqual({ name: bare.name, parts: bare.parts }, { name: "model.step", parts: null });
    // a shape that cannot be drawn is said in the service's words; where the shape cannot be built at all, the outage line
    const refusal = "This model cannot be drawn as a STEP file yet: The tabs cannot be drawn: they are 60 mm long and the dog-bone's full width ends 20 mm from each end, so they reach the fillet, where their outline is not stated.";
    globalThis.fetch = (async () => new Response(JSON.stringify({ detail: refusal }), { status: 422 })) as typeof fetch;
    await assert.rejects(() => modelFile("http://api.test", {}, "step"), (error: StudioError) => error.message === refusal && error.status === 422);
    assert.deepEqual(bannedIn(refusal), []);
    globalThis.fetch = (async () => new Response(JSON.stringify({ detail: "The shape builder is not installed here" }), { status: 503 })) as typeof fetch;
    await assert.rejects(() => modelFile("http://api.test", {}, "step"), (error: StudioError) => error.message === ANALYSIS_UNAVAILABLE && error.status === 503);
  } finally {
    globalThis.fetch = original;
  }
});

/** A run's hole study as the fields' summary writes it (ADR-0030 amendment 13): it began on the default rows and settled on finer ones. */
const STUDY: HoleStudy = {
  settled: true, left: 0.004890842, mark: 0.005, meshes: 7, at_the_limit: true, most: 40000,
  first: { nodes: 64, rings: 12, elements: 14228 }, rows: { nodes: 256, rings: 49, elements: 39252, growth: 1.0225762 },
  series: [{ nodes: 176, rings: 32, elements: 26820, factor: 1.0988834 }, { nodes: 256, rings: 49, elements: 39252, factor: 1.0936318 }],
};
const OHT = { form_version: "0.10", test: "open-hole tension", width: 36, length: 300, hole_diameter: 6, element_size: 2 };

test("beside a run's answer a solver's file is on the rows round the hole the answer settled on, so it is the mesh the answer came from (ADR-0129 amendment 7)", () => {
  // the rows left to the default: the run began on the default rows and its files are on the settled ones
  const settled = withSettledRows(OHT, STUDY);
  assert.deepEqual(settled.values, { ...OHT, hole_circumferential: 256, hole_radial: 49, hole_growth: 1.0225762 });
  assert.deepEqual(settled.rows, STUDY.rows);
  assert.equal(settledLine(STUDY.rows), "Its mesh round the hole is the one the answer settled on: 256 nodes round it, 49 rings.");
  assert.deepEqual(bannedIn(settledLine(STUDY.rows)), []);
  // the rows typed as the run began on them: the same, and every other row is left as it was
  const typed = { ...OHT, hole_circumferential: 64, hole_radial: 12, hole_ring: 2 };
  assert.deepEqual(withSettledRows(typed, STUDY).values, { ...typed, hole_circumferential: 256, hole_radial: 49, hole_growth: 1.0225762 });
});

test("where the run widened the refined ring round the hole, a solver's file is on that ring too and the saved line names it (ADR-0030 amendment 15)", () => {
  const widened: HoleStudy = { ...STUDY, rows: { nodes: 216, rings: 40, elements: 13424, growth: 1.0749358, ring: 4 },
    ring: { built: 2, used: 4, checked: 8, moved: -0.00087, held: true, checks: 2 } };
  const settled = withSettledRows(OHT, widened);
  assert.deepEqual(settled.values, { ...OHT, hole_circumferential: 216, hole_radial: 40, hole_growth: 1.0749358, hole_ring: 4 });
  assert.equal(settledLine(settled.rows!), "Its mesh round the hole is the one the answer settled on: 216 nodes round it, 40 rings, a refined ring of 4 hole radii.");
  assert.deepEqual(bannedIn(settledLine(settled.rows!)), []);
  // a ring typed other than the one the run began on: the file is the model as it now stands
  assert.deepEqual(withSettledRows({ ...OHT, hole_ring: 3 }, widened), { values: { ...OHT, hole_ring: 3 }, rows: null });
  // a run that kept its ring: the rows go in and the ring is not named
  const kept: HoleStudy = { ...STUDY, rows: { ...STUDY.rows, ring: 2 }, ring: { built: 2, used: 2, checked: 4, moved: 0.0015, held: true, checks: 1 } };
  assert.deepEqual(withSettledRows(OHT, kept).rows, STUDY.rows);
  assert.deepEqual(withSettledRows(OHT, kept).values, { ...OHT, hole_circumferential: 256, hole_radial: 49, hole_growth: 1.0225762 });
});

test("a file is the model as it stands wherever the answer shown is not a run's settled one (ADR-0129 amendment 7)", () => {
  // a live answer, or no answer: the page passes no study
  assert.deepEqual(withSettledRows(OHT, null), { values: OHT, rows: null });
  assert.deepEqual(withSettledRows(OHT, undefined), { values: OHT, rows: null });
  // rows changed since the run: the file is the model as it now stands
  const changed = { ...OHT, hole_circumferential: 96, hole_radial: 12 };
  assert.deepEqual(withSettledRows(changed, STUDY), { values: changed, rows: null });
  assert.deepEqual(withSettledRows({ ...OHT, hole_radial: 18 }, STUDY), { values: { ...OHT, hole_radial: 18 }, rows: null });
  // a run that settled where it began, and a study written without the rings' growth: nothing to put in
  const atOnce = { ...STUDY, rows: { ...STUDY.first, growth: 1.0954451 } };
  assert.deepEqual(withSettledRows(OHT, atOnce), { values: OHT, rows: null });
  const noGrowth = { ...STUDY, rows: { nodes: 256, rings: 49, elements: 39252 } };
  assert.deepEqual(withSettledRows(OHT, noGrowth), { values: OHT, rows: null });
});

/** A run's study of a bending coupon's mesh as the fields' summary writes it (ADR-0030 amendment 16): it began on the size's mesh and
 * settled on a finer one. */
const BENT: BendStudy = {
  on: "factor", bend: "deflection", settled: true, left: 0.00074, mark: 0.005, meshes: 3, at_the_limit: false, most: 40000,
  first: { size: 1.25, nx: 8, y_seeds: [8, 16, 16, 8], partitions: [10, 30, 50], elements: 384 },
  mesh: { size: 0.555555556, nx: 18, y_seeds: [18, 36, 36, 18], partitions: [10, 30, 50], elements: 1944 },
  series: [{ size: 1.25, elements: 384, factor: 4.3949, bend_value: 0.76345 }, { size: 0.83333, elements: 864, factor: 4.3922, bend_value: 0.7639 },
    { size: 0.55556, elements: 1944, factor: 4.391, bend_value: 0.7641 }],
};
const STRIP = { form_version: "0.10", input: "tension", test: "three-point bending", width: 10, length: 60, span: 40, element_size: 1.25 };

test("beside a run's answer a bending coupon's file is on the mesh the answer settled on, as its own rows rather than a size (ADR-0030 amendment 16)", () => {
  // the size the run began on: the file states the settled columns and rows, and no size beside them, since the form takes one of the two
  const settled = withSettledMesh(STRIP, BENT);
  const { element_size: _size, ...rest } = STRIP; // eslint-disable-line @typescript-eslint/no-unused-vars
  assert.deepEqual(settled.values, { ...rest, mesh_nx: 18, mesh_partitions: "10, 30, 50", mesh_seeds: "18, 36, 36, 18" });
  assert.deepEqual(settled.mesh, BENT.mesh);
  assert.equal(settledMeshLine(BENT.mesh), "Its mesh is the one the answer settled on: 18 elements across the width, 108 along the strip.");
  assert.deepEqual(bannedIn(settledMeshLine(BENT.mesh)), []);
  // its own mesh typed as the run began on it: the same
  const typed = { ...rest, mesh_nx: 8, mesh_partitions: "10, 30, 50", mesh_seeds: "8,16,16,8" };
  assert.deepEqual(withSettledMesh(typed, BENT).mesh, BENT.mesh);
  // a mesh of its own since the run, a live answer, or a run that settled where it began: the model as it stands
  const changed = { ...STRIP, mesh_nx: 10, mesh_seeds: "10, 20, 20, 10" };
  assert.deepEqual(withSettledMesh(changed, BENT), { values: changed, mesh: null });
  assert.deepEqual(withSettledMesh(STRIP, null), { values: STRIP, mesh: null });
  assert.deepEqual(withSettledMesh(STRIP, { ...BENT, mesh: BENT.first }), { values: STRIP, mesh: null });
});

/** A run's study of a plate's mesh as the fields' summary writes it (ADR-0030 amendment 17): it began on the size's mesh and settled on a
 * finer one. */
const PLATED: PlateStudy = {
  on: "factor", settled: true, corner: false, where: [42.5, 97.5], left: 0.0043, left_each: { answer: 0.0043, deflection: 0.00029 }, mark: 0.005,
  meshes: 5, at_the_limit: false, most: 40000, first: { size: 25, nx: 8, ny: 8, elements: 64 }, mesh: { size: 4.938, nx: 40, ny: 40, elements: 1600 },
  series: [{ size: 11.11, elements: 324, factor: 2.0116, deflection: 14.982 }, { size: 7.407, elements: 784, factor: 2.0012, deflection: 14.992 },
    { size: 4.938, elements: 1600, factor: 1.9982, deflection: 14.996 }],
};
const PLATE_ROWS = { form_version: "0.10", input: "plate", test: "plate", width: 200, length: 200, element_size: 25 };

test("beside a run's answer a plate's file is on the mesh the answer settled on: its columns, and its rows in two halves either side of mid-length, as the run's own spec states them (ADR-0030 amendment 17)", () => {
  const settled = withSettledPlateMesh(PLATE_ROWS, PLATED);
  const { element_size: _size, ...rest } = PLATE_ROWS; // eslint-disable-line @typescript-eslint/no-unused-vars
  assert.deepEqual(settled.values, { ...rest, mesh_nx: 40, mesh_partitions: "100", mesh_seeds: "20, 20" });
  assert.deepEqual(settled.mesh, PLATED.mesh);
  assert.equal(settledPlateLine(PLATED.mesh), "Its mesh is the one the answer settled on: 40 elements across the width, 40 along the length.");
  assert.deepEqual(bannedIn(settledPlateLine(PLATED.mesh)), []);
  // a mesh of their own, a live answer, or a run that settled where it began: the model as it stands
  const own = { ...PLATE_ROWS, mesh_nx: 10, mesh_partitions: "50", mesh_seeds: "4, 12" };
  assert.deepEqual(withSettledPlateMesh(own, PLATED), { values: own, mesh: null });
  assert.deepEqual(withSettledPlateMesh(PLATE_ROWS, null), { values: PLATE_ROWS, mesh: null });
  assert.deepEqual(withSettledPlateMesh(PLATE_ROWS, { ...PLATED, mesh: PLATED.first }), { values: PLATE_ROWS, mesh: null });
});
