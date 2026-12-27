import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { importModel, MAX_MODEL_BYTES, MODEL_NAME_HEADER, MODEL_UNITS, readImportedModel, readImportedPull, readPreview, StudioError } from "../lib/studio-api";
import { firstSolveNote, importedPullAnswer, progressiveWords, pullStacks, pullState } from "../lib/part-progressive";
import { routeMessage } from "../lib/chat-route";
import { scene } from "./assistant-questions/harness";
import { bannedIn, bannedInAbaqusCard, importProblemWords, importText, importUnreadLines } from "../lib/studio-copy";
import { resultsOnPage } from "../components/studio/use-imported-model";
import formDefinition from "../lib/coupon-form-definition.json";

const fixture = (name: string) => JSON.parse(readFileSync(`tests/fixtures/studio-import/${name}.json`, "utf8"));
/** The API's answer for the public gripped coupon, as `studio_tool.py import` wrote its parts (ADR-0105). */
const answer = (changes: Record<string, unknown> = {}) => ({ run_id: null, ...fixture("import"), solver: "kernel", warm: true, seconds: 0.4, timings: {},
  preview: fixture("preview"), fields: fixture("fields"), explanation: fixture("explanation"), ...changes });
const refused = { run_id: "r2", state: "refused", name: "solid.inp", units: "mm-MPa", solver: "kernel", warm: true, seconds: 0.1, timings: {},
  problem: { message: "line 15: this version does not read solid elements (C3D8R). It reads flat four-node shells (S4, S4R, S4R5) and one layer of continuum shells (SC8R)", line: 15,
    unread: [{ what: "solid elements", keyword: "C3D8R", lines: [15] }] },
  reading: null, preview: null, fields: null, explanation: null };

test("the import's answer is read as the package wrote it, and other shapes are refused", () => {
  const solved = readImportedModel(answer());
  assert.equal(solved.state, "solved");
  assert.equal(solved.reading?.elements, 16);
  assert.equal(solved.reading?.layup, "[0/30/-30/30/0]s");
  assert.equal(solved.fields?.mesh.element_count, 16);
  assert.equal(solved.preview?.coupon.kind, "imported");
  assert.ok(solved.explanation?.sentences.length);
  const not = readImportedModel(refused);
  assert.deepEqual([not.state, not.problem?.line, not.reading, not.fields], ["refused", 15, null, null]);
  assert.deepEqual(not.problem?.unread, [{ what: "solid elements", keyword: "C3D8R", lines: [15] }]);
  // an answer written before the survey has no list, and an entry that is not one is left out
  assert.deepEqual(readImportedModel({ ...refused, problem: { message: "line 3: no", line: 3 } }).problem?.unread, []);
  assert.deepEqual(readImportedModel({ ...refused, problem: { message: "no", line: 3, unread: [{ what: "contact" }, { what: "contact", keyword: "*Tie", lines: [4] }] } }).problem?.unread.length, 1);
  const read = readImportedModel(answer({ state: "read", fields: null, explanation: null, problem: { message: "the stiffness matrix is singular", line: null } }));
  assert.deepEqual([read.state, read.fields, read.problem?.line], ["read", null, null]);
  assert.throws(() => readImportedModel(answer({ fields: null })), StudioError); // solved, with nothing solved
  assert.throws(() => readImportedModel(answer({ reading: null })), StudioError); // taken, with no account of what was taken
  assert.throws(() => readImportedModel({ ...refused, problem: null }), StudioError); // refused, with no reason
  assert.throws(() => readImportedModel(answer({ state: "ready" })), StudioError);
});

test("an imported model is drawn with or without a load; a coupon's preview still needs one", () => {
  const preview = fixture("preview");
  assert.equal(readPreview({ ...preview, loaded: null, loads: [] }).loaded, null);
  assert.throws(() => readPreview({ ...preview, loaded: null, coupon: { ...preview.coupon, kind: "unnotched_tension" } }), StudioError);
});

test("the file goes as the body, the units in the address and the name in a header, never in the address", async () => {
  const calls: { url: string; init: RequestInit }[] = [];
  const original = globalThis.fetch;
  globalThis.fetch = (async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    return new Response(JSON.stringify(answer()), { status: 200, headers: { "Content-Type": "application/json" } });
  }) as typeof fetch;
  try {
    const file = new Blob(["*Heading\n"]);
    const model = await importModel("http://api.test/", file, "wing panel é.inp", "in-psi");
    assert.equal(model.state, "solved");
    assert.equal(calls[0].url, "http://api.test/v1/imported-models?units=in-psi");
    assert.equal(calls[0].init.method, "POST");
    assert.equal(calls[0].init.body, file);
    const headers = calls[0].init.headers as Record<string, string>;
    assert.equal(headers[MODEL_NAME_HEADER], "wing%20panel%20%C3%A9.inp");
    assert.equal(headers["X-Anisotropy-Actor"], "studio");
    // a file past the size is refused here, before it is sent
    await assert.rejects(() => importModel("http://api.test", { size: MAX_MODEL_BYTES + 1 } as Blob, "big.inp", "mm-MPa"), /larger than 20 MB/);
    assert.equal(calls.length, 1);
    globalThis.fetch = (async () => new Response(JSON.stringify({ detail: "This model took too long to solve here. Try a coarser mesh." }), { status: 422 })) as typeof fetch;
    await assert.rejects(() => importModel("http://api.test", file, "slow.inp", "mm-MPa"), (error: StudioError) => error.message === "This model took too long to solve here. Try a coarser mesh.");
    globalThis.fetch = (async () => new Response(JSON.stringify({ detail: "Importing a model is not offered yet." }), { status: 403 })) as typeof fetch;
    await assert.rejects(() => importModel("http://api.test", file, "m.inp", "mm-MPa"), /The model could not be imported\. Reload/);
  } finally {
    globalThis.fetch = original;
  }
});

test("the units offered for a model are the package's four", () => {
  assert.deepEqual([...MODEL_UNITS], Object.keys(formDefinition.unit_systems));
});

test("why a file was not read is said in the reader's words when they are fit to show, with its line", () => {
  assert.equal(importProblemWords(refused), "Line 15: this version does not read solid elements (C3D8R). It reads flat four-node shells (S4, S4R, S4R5) and one layer of continuum shells (SC8R)");
  // several kinds of thing that are not read: the count, and each on a line of its own with the keyword the file writes and where
  const several = [{ what: "second-order shell elements", keyword: "S8R", lines: [15] }, { what: "contact", keyword: "*Contact Pair", lines: [212, 230] },
    { what: "a tie between surfaces", keyword: "*Tie", lines: [190, 194, 198, 202, 206] }, { what: "the keyword *Thing", keyword: "*Thing", lines: [7] }];
  assert.equal(importProblemWords({ state: "refused", problem: { message: "this file holds 4 things that this version does not read: ...", line: 15, unread: several } }),
    "This file holds 4 things that are not read yet:");
  assert.deepEqual(importUnreadLines(several), ["Second-order shell elements (S8R), line 15", "Contact (*Contact Pair), lines 212 and 230",
    "A tie between surfaces (*Tie), lines 190, 194 and 198, and 2 more", "The keyword *Thing, line 7"]);
  assert.deepEqual(importUnreadLines([{ what: "the keyword *Claude", keyword: "*Claude", lines: [1] }]), []); // a banned word is not shown, whoever wrote it
  assert.equal(importProblemWords({ state: "solved", problem: null }), null);
  // words that name our own files or tools are not shown: the plain thing instead, still with the line
  assert.equal(importProblemWords({ state: "refused", problem: { message: "line 8: see fea/README.md for the supported subset", line: 8 } }),
    "This file holds something that is not read yet. The problem is on line 8.");
  assert.equal(importProblemWords({ state: "read", problem: { message: "CalculiX would be needed", line: null } }), "This model could not be solved as it stands.");
  // the engineer's own Abaqus may be named, as on the card of their own Abaqus; nothing else that is banned may
  const note = "line 106: reference node Assembly.2 is listed inside its own coupled set; it is dropped (Abaqus runs the deck as written)";
  assert.equal(importText(note), note);
  assert.deepEqual(bannedIn(note), ["Abaqus"]);
  assert.deepEqual(bannedInAbaqusCard(note), []);
  assert.equal(importText("our engine refused it"), null);
});

test("while a model is open the stage and the assistant are its; closed, the coupon's results stand", () => {
  const model = readImportedModel(answer());
  const live = { fields: model.fields, explanation: { writer: "template", facts: { a: 1 }, sentences: ["live"], setup_sentences: [] } };
  const run = { fields: null, live: live as never, liveAt: 5, fieldsAt: 0, explanation: null };
  const open = resultsOnPage(run, { open: true, model });
  assert.deepEqual([open.imported, open.live, open.fields === model.fields, open.explanation === model.explanation], [true, false, true, true]);
  // open with nothing solved (a refusal, or before a file is sent): no results to answer from, never the coupon's behind it
  assert.deepEqual(resultsOnPage(run, { open: true, model: null }), { fields: null, live: false, explanation: null, imported: true, past: false, readOnly: true });
  const closed = resultsOnPage(run, { open: false, model });
  assert.deepEqual([closed.imported, closed.live, closed.explanation?.sentences[0], closed.readOnly], [false, true, "live", false]);
  // a past run opened again (ADR-0109) has the stage as it was solved: its own fields and words, never the project's live answer behind it
  const stored = { open: true, fields: model.fields, explanation: { writer: "template", facts: { a: 2 }, sentences: ["as it was solved"], setup_sentences: [] } as never };
  const past = resultsOnPage(run, { open: false, model }, stored);
  assert.deepEqual([past.past, past.readOnly, past.live, past.imported, past.fields === model.fields, past.explanation?.sentences[0]], [true, true, false, false, true, "as it was solved"]);
  assert.equal(resultsOnPage(run, { open: true, model }, stored).imported, true); // a model being imported keeps the stage
  assert.equal(resultsOnPage(run, { open: false, model }, { ...stored, open: false }).past, false);
});

/** The API's answer for the made-up strip of fea/tests/fixtures/imported-pull, whose file states Hashin's strengths, fracture energies
 * and a boundary moved at a velocity (ADR-0105 amendment 2); fea/tests/test_imported_pull.py keeps the fixture today's answer. */
const pulled = (name: string) => JSON.parse(readFileSync(`tests/fixtures/studio-import-pull/${name}.json`, "utf8"));
const followed = (changes: Record<string, unknown> = {}) => ({ run_id: null, ...pulled("import"), solver: "kernel", warm: true, seconds: 1.2, timings: {},
  preview: pulled("preview"), fields: pulled("fields"), explanation: pulled("explanation"), pull: pulled("pull"), ...changes });

test("a model followed to failure brings its pull: the largest force, the curve, the stages and each ply, in the solve's own numbers", () => {
  const model = readImportedModel(followed());
  assert.equal(model.state, "solved");
  assert.deepEqual([model.reading?.procedure, model.reading?.materials[0].softens], ["explicit", true]);
  assert.deepEqual(model.reading?.moves, [{ set: "Pulled", dof: 1, move: 3, amplitude: null, velocity: 2, over: 1.5 }]);
  const pull = model.pull;
  assert.ok(pull);
  const words = progressiveWords(pull, pull.shown_in);
  assert.ok(words?.pulled);
  const found = pull.progressive.moved![0];
  // every number said is one the solve wrote, to four figures
  assert.equal(words.value, `${Number(found.largest_force_n!.toPrecision(4)).toLocaleString("en-US")} N`);
  assert.equal(words.largest, "19,760 N at a move of 1.751 mm");
  assert.equal(words.first, "10,390 N at a move of 0.8006 mm");
  assert.equal(words.stiffness, "12,980 N/mm");
  assert.equal(words.support, "Pulled");
  assert.equal(words.settled, false); // the file's own mesh alone
  assert.match(words.unsettled ?? "", /read on the file's own mesh alone, and not checked on finer ones/);
  assert.equal(words.order, "matrix tension in the 90° plies, then matrix tension in the 45° plies, then matrix tension in the −45° plies, then fibre tension in the 0° plies");
  assert.equal(words.curve.length, pull.progressive.moved![0].curve.length);
  // one energy for each of Hashin's modes, as the file states them
  assert.deepEqual(words.energies, ["Invented-Tape: fibre tension 120, fibre compression 90, matrix tension 1.5, matrix compression 2.5 kJ/m², from the file"]);
  // the plies are the file's, bottom first, under its section's name
  const stacks = pullStacks(pull, pull, pull.shown_in);
  assert.equal(stacks.length, 1);
  assert.deepEqual(stacks[0].plies.map((p) => p.angle), ["45", "0", "−45", "90", "90", "−45", "0", "45"]);
  assert.equal(importText(pull.first_solve), pull.first_solve); // fit to show as written
  assert.doesNotMatch(pull.progressive.says, /\bthe part\b/i); // spoken of as a model
  // an answer with no pull, or one this page cannot draw, has none
  assert.equal(readImportedModel(answer()).pull, null);
  assert.equal(readImportedModel(followed({ pull: { progressive: {} } })).pull, null);
  assert.equal(readImportedPull({ ...pulled("pull"), shown_in: { force: "lbf" } })?.shown_in, null);
});

test("on a model followed to failure the chat's questions of its failure are the pull's; every other is still the fields'", () => {
  const state = (pull: { stiffness: boolean } | null) => ({ ...scene({ ask: "", kind: "value", style: "plain", page: "imported-pull", route: "pull" } as never, false).state, pull });
  const on = state({ stiffness: true });
  for (const ask of ["what is the peak load", "ultimate load?", "largest force it carries", "load-displacement curve", "when does it first fail", "which ply fails first",
    "what order do the plies fail in", "how stiff is it", "start stiffness", "is the peak settled"]) assert.equal(routeMessage(ask, on).route, "pull", ask);
  assert.equal(routeMessage("where is the stress highest", on).route, "value");
  assert.equal(routeMessage("what is the peak stress", on).route, "value");
  assert.equal(routeMessage("which ply fails first by tsai-wu", on).route, "failure"); // a criterion named is the fields' to answer
  assert.equal(routeMessage("why does ply 4 fail first", on).route, "why");
  assert.equal(routeMessage("change the width to 30", on).route, "read-only");
  assert.equal(routeMessage("what is the bending stiffness", on).route === "pull", false);
  // with no pull on the page nothing goes to one
  for (const ask of ["what is the peak load", "which ply fails first", "how stiff is it"]) assert.notEqual(routeMessage(ask, state(null)).route, "pull", ask);
  assert.equal(pullState(null), null);
  assert.deepEqual(pullState(readImportedPull(pulled("pull"))), { stiffness: true });
  // the answer's title fits a chat's heading, and the whole sentence follows where it was cut
  const words = progressiveWords(readImportedPull(pulled("pull"))!, null)!;
  for (const ask of ["what is the peak load", "what order do the plies fail in", "when does it first fail", "how stiff is it"]) {
    const said = importedPullAnswer(words, ask);
    assert.ok(said.title.length <= 60, said.title);
    assert.doesNotMatch([said.title, ...said.lines].join(" "), /\bthe part\b/i);
  }
  assert.deepEqual(importedPullAnswer(words, "what is the peak load").lines[0], "Largest force on Pulled 19,760 N at a move of 1.751 mm, on this mesh: not settled.");
  // the first failure is at one point; the answer says beside it where the crack has spread over its ply (ADR-0205 amendment 6)
  assert.match(importedPullAnswer(words, "when does it first fail").lines.join(" "),
    /That is at the worst point of a ply\. Matrix tension has begun over half of the 90 degree plies at [\d,]+ N at a move of [\d.]+ mm\./);
  assert.match(firstSolveNote(words), /first solve, at the whole move stated with no ply failed.*largest force is 19,760 N at a move of 1.751 mm, not settled\. It may read high, as the break starts at one place\.$/);
});
