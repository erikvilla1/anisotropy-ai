import assert from "node:assert/strict";
import test from "node:test";
import { aboutAnswer, aboutAsked, cadAnswerKind, cadAnswerPoints, cadFileAsked, type CadAnswer } from "../lib/chat-about";
import { routeMessage, type ChatState } from "../lib/chat-route";
import { modelFileAnswer, modelFileAsked, programNamed } from "../lib/model-file";
import { STEP_CONTROL } from "../lib/step-file";
import { bannedIn } from "../lib/studio-copy";
import { MODEL_FILE_LABELS, MODEL_FILE_OPENING } from "../lib/studio-api";
import { exampleForm, PLATE_TEST } from "../lib/studio-form";

const state = (results: boolean): ChatState => ({
  form: exampleForm("2026-11-20"), readOnly: false, results, facts: results, api: true, modelReads: true, onPlate: false, ready: true, step: null, about: null,
  thread: null, sections: true, plates: true,
});

test("a request for the model as a file is read, with the program it names (ADR-0129)", () => {
  const asked: [string, "abaqus" | "ansys" | null][] = [
    ["Download abaqus model", "abaqus"],
    ["download ansys model", "ansys"],
    ["donwload ansys modle", "ansys"], // typed fast
    ["Download the model", null],
    ["export model", null],
    ["can i get this as an ansys file?", "ansys"],
    ["export to Ansys", "ansys"],
    ["give me the inp", "abaqus"],
    ["i need the cdb", "ansys"],
    ["abaqus input file please", "abaqus"],
    ["how do i get the abaqus model", "abaqus"],
    ["send me the model for ansys", "ansys"],
    ["can I open this in ansys", "ansys"],
    ["save the model as abaqus", "abaqus"],
    ["get me the input file", null],
    ["download the model for abaqus and ansys", null], // both named: both offered
  ];
  for (const [text, program] of asked) {
    assert.deepEqual(modelFileAsked(text), { program }, text);
    for (const results of [false, true]) assert.deepEqual(routeMessage(text, state(results)), { route: "model-file", program }, text);
  }
});

test("a file coming in, work done elsewhere, a question about a file, and the report are not requests for the model's file (ADR-0129)", () => {
  for (const text of [
    "import an ansys model", "upload an abaqus model", "I have an ansys model, can I bring it in", "open my model",
    "can you run this in ansys", "how does this compare with ansys", "what is an abaqus input file", "what does abaqus call a fixed edge",
    "download the report", "download the pdf", "export the results", "download the step file",
    "which ply fails first", "change the width to 35 mm", "model the plate with a pressure", "get the modulus", "what is the model",
  ]) {
    assert.equal(modelFileAsked(text), null, text);
    for (const results of [false, true]) assert.notEqual(routeMessage(text, state(results)).route, "model-file", text);
  }
  assert.equal(programNamed("abaqus or ansys"), null);
  assert.equal(programNamed("the .cdb"), "ansys");
  assert.equal(programNamed("the inp"), "abaqus");
  assert.equal(programNamed("input"), null);
});

test("the answer offers the files this visitor may have, says to compare the Ansys file's reaction, and stays in the product's words (ADR-0129, ADR-0091)", () => {
  const all = modelFileAnswer(null, { ansys: true, readOnly: false });
  assert.equal(all.title, "Download the model");
  assert.deepEqual(all.offers, ["abaqus", "ansys"]);
  assert.match(all.lines.join(" "), /Compare the Ansys file's reaction with the one shown here/);

  const one = modelFileAnswer("abaqus", { ansys: true, readOnly: false });
  assert.deepEqual(one.offers, ["abaqus"]);
  assert.doesNotMatch(one.lines.join(" "), /Ansys/);

  // a customer: the Ansys file is not offered yet, and the answer says so instead of handing over the other file in silence
  assert.deepEqual(modelFileAnswer(null, { ansys: false, readOnly: false }).offers, ["abaqus"]);
  const notYet = modelFileAnswer("ansys", { ansys: false, readOnly: false });
  assert.equal(notYet.title, "Not as an Ansys file yet");
  assert.deepEqual(notYet.offers, ["abaqus"]);

  // an imported model or a past run: its rows are not the setup's, so no file is offered
  const readOnly = modelFileAnswer("ansys", { ansys: true, readOnly: true });
  assert.deepEqual(readOnly.offers, []);
  assert.match(readOnly.lines[0], /imported model or a past run/);

  for (const answer of [all, one, notYet, readOnly]) {
    for (const sentence of [answer.title, ...answer.lines, ...answer.offers.map((p) => MODEL_FILE_LABELS[p])]) assert.deepEqual(bannedIn(sentence), [], sentence);
    assert.ok(answer.lines.length <= 2, answer.title);
  }
});

test("how the downloaded file opens in the engineer's own program is answered in fixed words, and so is the error a job gives when only its mesh came in (ADR-0129 amendment 5)", () => {
  const asked: [string, string | null][] = [
    ["how do I open the inp in abaqus", "model-file-open"], ["how do i import this model into Abaqus?", "model-file-open"],
    ["where do I load the downloaded file in abaqus cae", "model-file-open"], ["how do I run it in abaqus", "model-file-open"],
    ["THIS MODEL HAS EITHER INCORRECT OR NO ELEMENT DEFINITIONS", "model-file-open"], ["abaqus says no element definitions", "model-file-open"],
    ["why is the imported model empty in abaqus", "model-file-open"], ["why won't the job run in abaqus after I import the file", "model-file-open"],
    // a request for the file, a model brought in here, what a file is and a question of the results are read by others
    ["what is an abaqus input file", "model-file-what"], ["import an abaqus model", null], ["why is ply 4 in compression", null],
    ["how does this compare with abaqus", null], ["what element type does abaqus use", null],
  ];
  for (const [text, topic] of asked) assert.equal(aboutAsked(text), topic, text);
  assert.deepEqual(modelFileAsked("can I open this in Abaqus?"), { program: "abaqus" }); // still an offer of the file
  for (const text of ["how do I open the inp in abaqus", "abaqus says no element definitions"]) assert.equal(modelFileAsked(text), null, text);
  const form = exampleForm("2026-11-25");
  const said = aboutAnswer("model-file-open", "how do I open the inp in abaqus", { form, results: false, readOnly: false });
  assert.equal(said.title, "Open it with File > Import > Model");
  assert.match(said.lines.join(" "), /File > Import > Part brings in the mesh only/);
  assert.match(said.lines.join(" "), /download the model/);
  assert.ok(!aboutAnswer("model-file-open", "", { form, results: true, readOnly: true }).lines.some((line) => /download the model/.test(line)));
  for (const line of [said.title, ...said.lines, MODEL_FILE_OPENING.abaqus ?? ""]) assert.deepEqual(bannedIn(line), [], line); // the customer's words (ADR-0091)
  assert.match(MODEL_FILE_OPENING.abaqus ?? "", /^Open it with File > Import > Model/);
  assert.equal(MODEL_FILE_OPENING.ansys, undefined); // its menus were not tried with the file: nothing is said
});

test("what a model file is, where the report is and a model brought in from another program are answered in fixed words, and are no request for a file (ADR-0129 amendment 1)", () => {
  const asked: [string, string | null][] = [
    ["what is an abaqus input file", "model-file-what"], ["whats a cdb file", "model-file-what"], ["what is a deck?", "model-file-what"],
    ["download the report", "report"], ["where is the pdf", "report"], ["how do i get the report", "report"],
    ["import an ansys model", "bring-in"], ["can i upload a nastran file?", "bring-in"],
    // a value asked for with the verb "report", a question of why, a load and an Abaqus file brought in are read by others
    ["report the stress in ply 3", null], ["why is the report empty", null], ["load 10 kN", null], ["import an abaqus model", null], ["what is in the report", null],
  ];
  for (const [text, topic] of asked) {
    assert.equal(aboutAsked(text), topic, text);
    assert.equal(modelFileAsked(text), null, text);
  }
  const form = exampleForm("2026-11-20");
  const report = aboutAnswer("report", "download the report", { form, results: false, readOnly: false });
  assert.equal(report.title, "The report is under Files");
  assert.ok(report.lines.some((line) => line.includes("no result yet")));
  for (const topic of ["model-file-what", "report", "bring-in"] as const) {
    const said = aboutAnswer(topic, "import an ansys model", { form, results: true, readOnly: false });
    for (const line of [said.title, ...said.lines]) assert.deepEqual(bannedIn(line), [], line); // the customer's words (ADR-0091)
    assert.ok(![said.title, ...said.lines].some((line) => /nastran/i.test(line)), topic); // another program is not named back
  }
});

test("on a plate a flat panel's CAD file is pointed to the Geometry step in fixed words, and a file asked for is not (ADR-0147)", () => {
  const brought = ["import a step file", "can I import a CAD file?", "inport a step fiel", "can i upload a .stp", "where do I load a CAD file",
    "use my cad file for the plate size", "read the geometry from panel.step", "does it read step files", "load my solidworks part", "can I import an iges file",
    "is my step file stored"];
  for (const text of brought) {
    assert.equal(aboutAsked(text, false, true), "step-in", text);
    assert.notEqual(aboutAsked(text), "step-in", `${text}: a coupon's page has no such control`);
    assert.notEqual(aboutAsked(text, true, true), "step-in", `${text}: an imported model or a past run is not changed`);
    assert.equal(modelFileAsked(text), null, text);
  }
  // a file asked for, another section, a plate's own words and a model of a program that is not read are read as before
  for (const text of ["download the cad", "export a step file", "can I get a STEP file of this plate?", "open CAD", "step file", "is it ready to run?",
    "load the top edge with 10 kN", "what is an analysis step", "import a model"]) assert.notEqual(aboutAsked(text, false, true), "step-in", text);
  assert.equal(aboutAsked("import an ansys model", false, true), "bring-in");
  const c = { form: exampleForm("2026-12-01"), results: false, readOnly: false };
  const control = "“Read from a CAD file (STEP)”";
  // the heading says what is read, and "Yes" opens it only for the plain question of whether a file can be brought in
  assert.equal(aboutAnswer("step-in", "import a step file", c).title, "A flat rectangular panel's size is read under Geometry");
  assert.equal(aboutAnswer("step-in", "can I import a CAD file?", c).title, "Yes: a flat rectangular panel's size is read under Geometry");
  assert.equal(aboutAnswer("step-in", "can i upload a .stp", c).title, "Yes: a flat rectangular panel's size is read under Geometry");
  assert.equal(aboutAnswer("step-in", "does it read step files", c).title, "Yes: a flat rectangular panel's size is read under Geometry");
  assert.equal(aboutAnswer("step-in", "can I import a step file that is in inches?", c).title, "Yes: a flat rectangular panel's size is read under Geometry");
  assert.equal(aboutAnswer("step-in", "can I import a step file of my part", c).title, "A flat rectangular panel's size is read under Geometry");
  assert.equal(aboutAnswer("step-in", "load my solidworks part", c).title, "Save it as a STEP file, then read it under Geometry");
  assert.equal(aboutAnswer("step-in", "can I import an iges file", c).title, "No, but a STEP file of it is read under Geometry");
  assert.equal(aboutAnswer("step-in", "does it read the thickness from the step file too", c).title, "No: the thickness stays the layup's");
  assert.equal(aboutAnswer("step-in", "is my step file stored", c).title, "No: the file is read and not stored");
  assert.equal(STEP_CONTROL, "Read from a CAD file (STEP)", "the answer names the control by the words the Geometry step shows");
  for (const text of brought) {
    const said = aboutAnswer("step-in", text, c);
    for (const line of [said.title, ...said.lines]) assert.deepEqual(bannedIn(line), [], line); // the customer's words (ADR-0091)
    assert.ok(![said.title, ...said.lines].some((line) => /solidworks|iges/i.test(line)), text); // another program or format is not named back
    if (text !== "is my step file stored") {
      assert.ok(said.lines.some((line) => line.includes("changes nothing until you apply it")), text);
      assert.ok(said.lines.some((line) => line.includes(control)), `${text}: the control is named`);
    }
  }
});

const onPlate = (over: Partial<ChatState> = {}): ChatState => ({ ...state(false), form: { ...exampleForm("2026-12-01"), test: PLATE_TEST }, onPlate: true, ...over });

test("an analysis step's words are not a CAD file's: “load step” and “read the step time” are answered as before the file was read (ADR-0147)", () => {
  // the review of the first build: each of these was answered with the CAD-file card, and the Geometry step opened
  const asBefore: [string, ReturnType<typeof routeMessage>][] = [
    ["is the load step linear or nonlinear", { route: "followed", ask: "is-on" }],
    ["add a second load step", { route: "model" }],
    ["load step 2 results", { route: "model" }],
    ["read the step time", { route: "model" }],
    ["load the step part with 10 kN", { route: "model" }],
    // found beside them: the same routes as the commit before the file was read (a6c8f29)
    ["in the analysis step model the load as a pressure", { route: "model" }],
    ["does the load step use nonlinear geometry", { route: "followed", ask: "is-on" }],
    ["read step 1", { route: "model" }],
    ["load step", { route: "model" }],
    ["import the step time from the last run", { route: "model" }],
    ["upload step 2", { route: "model" }],
    ["take the first step", { route: "model" }],
    ["use a static step", { route: "model" }],
    ["open the analysis step", { route: "model" }],
    // found after the first fix, each caught by "step" after import or upload, or by "a step part": the routes of a6c8f29 again
    ["import the step from my abaqus file", { route: "model" }],
    ["import the step with nlgeom on", { route: "followed", ask: "on" }],
    ["can I import the step from abaqus", { route: "model" }],
    ["how do I import the step", { route: "model" }],
    ["import a step load", { route: "model" }],
    ["import a step of 10 kN", { route: "model" }],
    ["upload the step from the old run", { route: "model" }],
    ["load a step part with 10 kN", { route: "model" }],
    ["load a step geometry", { route: "model" }],
    ["can I use a step model", { route: "model" }],
  ];
  for (const [text, route] of asBefore) {
    assert.equal(cadFileAsked(text), null, text);
    assert.notEqual(aboutAsked(text, false, true), "step-in", text);
    assert.deepEqual(routeMessage(text, onPlate()), route, text);
  }
  // a file's word beside "step" is still a file: after load and read too; and "step" as the last word after import or upload
  for (const text of ["load a step file", "read my .stp", "load panel.step", "read the STEP file of the panel", "import a step", "upload my stp", "can I import a STEP?",
    "import my step", "can I import STEP files", "load my CAD file", "read the size from my cad"]) {
    assert.deepEqual(routeMessage(text, onPlate()), { route: "about", topic: "step-in" }, text);
  }
});

test("what a CAD file is not read for is said so: a curved panel, a wing, the layup, the material, several holes (ADR-0147)", () => {
  const c = { form: { ...exampleForm("2026-12-01"), test: PLATE_TEST }, results: false, readOnly: false };
  const asked: [string, CadAnswer, string][] = [
    ["can I import a step file of a curved panel", "shape", "No: only a flat rectangular panel is read"],
    ["can I import a step file of a wing", "shape", "No: only a flat rectangular panel is read"],
    ["import my bracket's step file", "shape", "Only a flat rectangular panel is read"],
    ["can I read the layup from my cad file", "layup", "No: a CAD file holds no layup"],
    ["does the cad file keep the layup", "layup", "No: a CAD file holds no layup"],
    ["read the plies from the step file", "layup", "A CAD file holds no layup"],
    ["can I use my cad file to set the material", "material", "No: the material is not read from a CAD file"],
    ["take the mesh from my cad file", "setup", "Only the size is read from a CAD file"],
    ["can I import a step file of a panel with four holes", "holes", "Not yet: one round hole at the panel's centre is read"],
    ["import a step file with a hole off centre", "holes", "One round hole at the panel's centre is read"],
    ["is my step file stored", "kept", "No: the file is read and not stored"],
    ["does it keep my cad file", "kept", "No: the file is read and not stored"],
  ];
  for (const [text, kind, title] of asked) {
    assert.deepEqual(routeMessage(text, onPlate()), { route: "about", topic: "step-in" }, text);
    assert.equal(cadAnswerKind(text), kind, text);
    const said = aboutAnswer("step-in", text, c);
    assert.equal(said.title, title, text);
    assert.ok(!/^yes/i.test(said.title), `${text}: nothing of the kind is read, so the answer does not open with Yes`);
    for (const line of [said.title, ...said.lines]) assert.deepEqual(bannedIn(line), [], line);
    // the Geometry step is opened only for an answer that sends the engineer to its control
    assert.equal(cadAnswerPoints(kind), kind === "shape" || kind === "holes", text);
  }
  for (const kind of ["thickness", "other-file", "yes", "read"] as const) assert.ok(cadAnswerPoints(kind), kind);
  // what the record of a reading keeps is said whole, and the file's name is not sent (the first build said "only the file's size and a checksum")
  const kept = aboutAnswer("step-in", "is my step file stored", c).lines.join(" ");
  assert.ok(!/only the file's size/.test(kept), kept);
  for (const words of ["its name is not sent", "the file's size and a checksum of it", "the sizes read from it", "the unit it states", "for a file that is refused, the sentence that says why"]) {
    assert.ok(kept.includes(words), words);
  }
});

test("the chat points to the CAD-file control only where the control is on the page: a plate, with an API (ADR-0147)", () => {
  assert.deepEqual(routeMessage("import a step file", onPlate()), { route: "about", topic: "step-in" });
  assert.notDeepEqual(routeMessage("import a step file", onPlate({ api: false })), { route: "about", topic: "step-in" }, "no API: the control is not drawn");
  assert.notDeepEqual(routeMessage("import a step file", state(false)), { route: "about", topic: "step-in" }, "a coupon has no such control");
  assert.notDeepEqual(routeMessage("import a step file", onPlate({ readOnly: true })), { route: "about", topic: "step-in" }, "an imported model or a past run");
});

const CAD_SECTION = { route: "section", target: "cad" } as const;

test("the CAD-file answer needs a file's word: a program named alone, a solver's load step file and a solver's words are answered as before the file was read (ADR-0147, second review)", () => {
  // the second review: each of these took the CAD-file answer, and the first five said "No" or opened the Geometry step for nothing.
  // The routes are those of the commit before the file was read (a6c8f29), run on the same plate
  const asBefore: [string, ReturnType<typeof routeMessage>][] = [
    ["can I use solidworks simulation instead", { route: "about", topic: "other-program" }],
    ["can I import my ansys load step files", { route: "about", topic: "bring-in" }],
    ["should I use fusion 360 for this", { route: "model" }],
    ["use rhino", { route: "model" }],
    ["can I use inventor", { route: "model" }],
    ["can I use catia instead", { route: "model" }],
    ["use solidworks", CAD_SECTION],
    // a solver's file of one load step, or a step file of a solver's model: never this plate's CAD file
    ["import ansys load step files", { route: "about", topic: "bring-in" }],
    ["can I upload a load step file from ansys", { route: "about", topic: "bring-in" }],
    ["import a step file from ansys workbench", { route: "about", topic: "bring-in" }],
    ["can i use a nastran step file", { route: "about", topic: "other-program" }],
    ["read the load step file", CAD_SECTION],
    ["load step file", CAD_SECTION],
    ["load the step file from abaqus", CAD_SECTION],
    ["import the inp and its step file", CAD_SECTION],
    // a CAD program, with no file: the CAD section, as before
    ["can I use my cad program", CAD_SECTION],
    ["read the results in my cad program", CAD_SECTION],
    ["use my cad program to check the mesh", CAD_SECTION],
  ];
  for (const [text, route] of asBefore) {
    assert.equal(cadFileAsked(text), null, text);
    assert.notEqual(aboutAsked(text, false, true), "step-in", text);
    assert.deepEqual(routeMessage(text, onPlate()), route, text);
  }
  // a program's or a format's file, plainly a file: a STEP file of it is what is read
  const c = { form: { ...exampleForm("2026-12-01"), test: PLATE_TEST }, results: false, readOnly: false };
  for (const [text, title] of [
    ["load my solidworks part", "Save it as a STEP file, then read it under Geometry"],
    ["can I take my creo model", "No, but a STEP file of it is read under Geometry"],
    ["can I bring in a panel from CATIA?", "No, but a STEP file of it is read under Geometry"],
    ["can you open an stl", "No, but a STEP file of it is read under Geometry"],
    ["can I bring in a dxf", "No, but a STEP file of it is read under Geometry"],
    ["can i import a parasolid file", "No, but a STEP file of it is read under Geometry"],
    ["upload an stl of my panel", "Save it as a STEP file, then read it under Geometry"],
    ["can I import an iges file", "No, but a STEP file of it is read under Geometry"],
  ]) {
    assert.deepEqual(routeMessage(text, onPlate()), { route: "about", topic: "step-in" }, text);
    assert.equal(cadAnswerKind(text), "other-file", text);
    assert.equal(aboutAnswer("step-in", text, c).title, title, text);
  }
  // a STEP file loaded or read, with "a", "my" or "the" before it, is still one
  for (const text of ["load a step file", "load my step file", "read the step file", "import a step file with 2 holes", "can I import a step file of a 300 x 100 mm panel?",
    "load my step file of a 250 mm panel", "import a step file of a 300 x 100 mm panel"]) {
    assert.deepEqual(routeMessage(text, onPlate()), { route: "about", topic: "step-in" }, text);
  }
});

test("the plate's own STEP file asked of in a CAD program is pointed to “Download model”, then “CAD (STEP)”, and never answered No (ADR-0146, second review)", () => {
  const c = { form: { ...exampleForm("2026-12-01"), test: PLATE_TEST }, results: false, readOnly: false };
  const ours = ["can I open the STEP file in my CAD program?", "how do I open the downloaded step file in solidworks", "can I open it in onshape",
    "open the step file in catia", "can I open the exported step file in catia", "use the step file you made in my cad program", "open the step file you exported",
    "can I open this plate in fusion 360"];
  for (const text of ours) {
    assert.deepEqual(routeMessage(text, onPlate()), { route: "about", topic: "step-in" }, text);
    assert.equal(cadAnswerKind(text), "ours", text);
    const said = aboutAnswer("step-in", text, c);
    const yesNo = /^(?:can|could)\b/i.test(text);
    assert.equal(said.title, `${yesNo ? "Yes: save" : "Save"} it with “Download model”, then “${MODEL_FILE_LABELS.step}”`, text);
    assert.ok(!/^no\b/i.test(said.title), `${text}: the product writes the file, so the answer is not No`);
    assert.ok(said.lines.some((line) => line.includes("for your own CAD program")), text);
    assert.ok(said.lines.some((line) => line.includes("The plate is one solid at its thickness, in millimetres")), text);
    assert.ok(said.lines.some((line) => line.includes("in the file's first lines")), `${text}: where the layup the file cannot hold is`);
    for (const line of [said.title, ...said.lines]) assert.deepEqual(bannedIn(line), [], line);
    assert.ok(![said.title, ...said.lines].some((line) => /solidworks|onshape|catia|fusion/i.test(line)), `${text}: the program is not named back`);
    assert.equal(cadAnswerPoints("ours"), false, "the Geometry step is not opened: nothing is read there");
  }
  // a file of the engineer's own, brought in here, is not the plate's own file
  for (const text of ["import a step file made in solidworks", "load the step file I made in catia", "import the step file from onshape",
    "use the plate with my cad model"]) {
    assert.notEqual(cadAnswerKind(text), "ours", text);
  }
});

test("a change with its value that names a CAD file is read as that change, never dropped for the CAD-file answer or the CAD section (second review)", () => {
  // the second review: each was answered "A flat rectangular panel's size is read under Geometry", and the commit before the file was
  // read offered the CAD section (a6c8f29); either way the value was dropped. Each now goes where the same change with no file named goes
  const pairs: [string, string][] = [
    ["use a 6 mm hole as in the cad file", "use a 6 mm hole"],
    ["load the top edge with 10 kN as in my cad model", "load the top edge with 10 kN"],
    ["use a 6 mm hole like in my cad model", "use a 6 mm hole"],
    ["use the width 36 mm from my cad model", "use the width 36 mm"],
    ["use length 300 and width 100 from the cad model", "use length 300 and width 100"],
    ["take the length from the cad drawing: 300 mm", "take the length 300 mm"],
    ["use 4 mm elements as in my cad model", "use 4 mm elements"],
    ["set the hole to 6 mm as in the cad file", "set the hole to 6 mm"],
    ["make the width 36 mm like in my cad file", "make the width 36 mm"],
    ["use width 36 mm from the cad drawing", "use width 36 mm"],
    ["fix the bottom edge and load the top with 5 kN like in the cad model", "fix the bottom edge and load the top with 5 kN"],
    ["load my cad file with 10 kN on the top edge", "load the top edge with 10 kN"],
  ];
  for (const [named, plain] of pairs) {
    for (const reads of [true, false]) {
      const route = routeMessage(named, onPlate({ modelReads: reads }));
      assert.notDeepEqual(route, { route: "about", topic: "step-in" }, named);
      assert.notDeepEqual(route, CAD_SECTION, named);
      assert.deepEqual(route, routeMessage(plain, onPlate({ modelReads: reads })), `${named}: as “${plain}”, ${reads ? "with" : "without"} a model`);
    }
  }
});

test("the CAD-file answer takes only a file brought in, what is read or kept, and the plate's own STEP file; the third review's phrases are answered as asked (ADR-0147)", () => {
  const c = { form: { ...exampleForm("2026-12-01"), test: PLATE_TEST }, results: false, readOnly: false };
  const answered = (text: string) => { const said = aboutAnswer("step-in", text, c); return { title: said.title, text: [said.title, ...said.lines].join("\n") }; };
  // a change with its value naming a file by its name: the value is read as the same change with no file named, as at a6c8f29, and a
  // file's name is no value and no word of bringing it in
  for (const [text, route] of [["use a 6 mm hole as in panel.step", { route: "plate-edit" }], ["use the hole of 6 mm from panel.stp", { route: "plate-edit" }],
    ["use length 300 mm from my panel.step", { route: "model" }]] as const) {
    assert.deepEqual(routeMessage(text, onPlate()), route, text);
  }
  for (const text of ["read panel2.step", "upload panel_300.stp", "load panel-2.step"]) assert.deepEqual(routeMessage(text, onPlate()), { route: "about", topic: "step-in" }, text);
  // "keep" with a row for its object keeps a row: the file is brought in, and the answer says how to keep the row
  const keepRow = "Apply sets every row the preview shows changing; to keep one as it is, type its value again after applying.";
  for (const [text, title] of [
    ["import the step file but keep the width", "A flat rectangular panel's size is read under Geometry"],
    ["keep the width and import the step file", "A flat rectangular panel's size is read under Geometry"],
    ["read the step file and keep the hole", "A flat rectangular panel's size is read under Geometry"],
    ["import a step file, but keep the length at 250", "A flat rectangular panel's size is read under Geometry"],
    ["can I import a step file and keep the current width", "Yes: a flat rectangular panel's size is read under Geometry"],
  ]) {
    assert.deepEqual(routeMessage(text, onPlate()), { route: "about", topic: "step-in" }, text);
    assert.equal(cadAnswerKind(text), "read", text);
    assert.equal(answered(text).title, title, text);
    assert.ok(answered(text).text.includes(keepRow), text);
    assert.ok(!answered(text).text.includes("not stored"), `${text}: a row kept is not the file kept`);
  }
  assert.ok(!answered("import a step file").text.includes(keepRow), "said only where a row is to be kept");
  // the file kept, asked as it is asked: where, how long, deleted, or kept
  for (const [text, title] of [
    ["keep my step file", "The file is read and not stored"],
    ["can you keep my step file for later", "No: the file is read and not stored"],
    ["is the step file kept after reading", "No: the file is read and not stored"],
    ["do you store the step file I uploaded", "No: the file is read and not stored"],
    ["where is my step file stored", "Nowhere: the file is removed as soon as it is read"],
    ["how long is my step file kept", "Only while it is read, then it is removed"],
    ["is the step file deleted after reading", "Yes: the file is removed as soon as it is read"],
  ]) {
    assert.deepEqual(routeMessage(text, onPlate()), { route: "about", topic: "step-in" }, text);
    assert.equal(cadAnswerKind(text), "kept", text);
    assert.equal(answered(text).title, title, text);
  }
  // loads, supports, forces and pressures are not read from a file: said so, and the steps they are set in named; "load" as a verb is not one
  for (const text of ["can I import the supports from my cad file", "can I import a step file with the loads", "import a step file with a 10 kN load",
    "can I import the forces from my cad model", "can I import a step file with pressure on it", "can I read supports from the step file", "can I import the loads from a step file"]) {
    assert.deepEqual(routeMessage(text, onPlate()), { route: "about", topic: "step-in" }, text);
    assert.equal(cadAnswerKind(text), "setup", text);
    assert.match(answered(text).title, /^(?:No: only|Only) the size is read from a CAD file$/, text);
    assert.ok(answered(text).text.includes("Boundary conditions, Loads and Mesh"), text);
    assert.equal(cadAnswerPoints("setup"), false);
  }
  for (const text of ["load my step file", "can I load the step file", "load a step file"]) assert.notEqual(cadAnswerKind(text), "setup", text);
  // the plate's own STEP file in a CAD program, asked of the file or of the program
  for (const text of ["does the step file open in solidworks", "will the step file open in catia", "would the step file open in fusion 360", "will solidworks open the step file",
    "can solidworks open the step file", "can catia read the step file", "is the step file readable in solidworks"]) {
    assert.deepEqual(routeMessage(text, onPlate()), { route: "about", topic: "step-in" }, text);
    assert.equal(cadAnswerKind(text), "ours", text);
    assert.equal(answered(text).title, `Yes: save it with “Download model”, then “${MODEL_FILE_LABELS.step}”`, text);
  }
  // none of these brings a file in, asks what is read or kept, or asks of the plate's own file: each is routed as at a6c8f29
  for (const [text, route] of [
    ["load-step file", CAD_SECTION], ["the load-step file", CAD_SECTION], // a solver's file of one load step, with a hyphen
    ["does the downloaded step file keep the layup", { route: "model" }], // the file this page saved, which lists the layup in its first lines (ADR-0146)
    ["can solidworks open a step file", CAD_SECTION], // whether a program opens such files at all
    ["use the part from the cad section", CAD_SECTION], ["take the geometry from the cad section", CAD_SECTION], ["use the cad model I made in the cad section", CAD_SECTION],
    ["open the cad model", CAD_SECTION], ["open the cad drawing", CAD_SECTION], ["use the cad geometry", CAD_SECTION],
  ] as const) {
    assert.equal(cadFileAsked(text), null, text);
    assert.deepEqual(routeMessage(text, onPlate()), route, text);
  }
  // a hole not at the centre is said to be refused
  assert.equal(cadAnswerKind("can I import a step file of a plate with a hole that is not centred"), "holes");
});

test("a file exported, saved or downloaded is brought in, a file read back or brought back in is brought in, and a file's row kept is no file kept (ADR-0147, fourth review)", () => {
  const c = { form: { ...exampleForm("2026-12-01"), test: PLATE_TEST }, results: false, readOnly: false };
  const read = "A flat rectangular panel's size is read under Geometry";
  // the slice's core use: an engineer's own STEP file, which their CAD program exported or saved, brought in here. The fourth review: told
  // that a model from that program "cannot be brought in yet", offered the CAD section, which does not read it, or told to save it with
  // "Download model"; "exported" was read as asking for a file, "back in" and "read back" as no word of bringing one in
  for (const text of ["can I import a step file exported from solidworks", "can I import a step file I exported from solidworks", "import a step file exported from catia",
    "upload the step file exported from fusion 360", "can I upload a step file exported from creo", "upload a step file exported from creo",
    "can I import a step file exported from my cad program", "I have a step file exported from my cad program, can I import it", "can I read a stp exported from inventor",
    "can I import a step file saved from solidworks", "can I import a step file I saved in solidworks", "read back the downloaded step file", "load the downloaded step file back",
    "can I read the downloaded step file back in", "read back the saved step file", "can I read the step file you exported back in", "can I import the exported step file back",
    "read the exported step file back in", "import the exported step file", "upload the exported step file", "can I upload the step file I exported",
    "re-import the exported step file", "import the step file I downloaded", "can I import the step file I saved", "can I bring the exported step back in",
    "does the exported step file read back", "will the exported step file read back in", "load the exported step file",
    // a row of the file kept is not the file kept (m2)
    "keep the step file's width", "keep my step file's sizes"]) {
    assert.deepEqual(routeMessage(text, onPlate()), { route: "about", topic: "step-in" }, text);
    assert.equal(cadAnswerKind(text), "read", text);
    const said = aboutAnswer("step-in", text, c);
    assert.equal(said.title, read, text);
    assert.ok(!/not stored|cannot be brought in|Download model/.test([said.title, ...said.lines].join("\n")), text);
  }
  // a file asked for is still sent out, the file kept is still kept, and the plate's own file opened in a CAD program is still pointed to "Download model"
  for (const text of ["export a step file", "can I export the step file", "download the step file", "save the plate as a step file"]) {
    assert.equal(cadFileAsked(text), null, text);
  }
  for (const text of ["keep my step file", "is the step file kept after reading", "do you store the step file I uploaded"]) assert.equal(cadAnswerKind(text), "kept", text);
  for (const text of ["open the step file you exported in solidworks", "how do I open the downloaded step file in solidworks"]) assert.equal(cadAnswerKind(text), "ours", text);
  assert.deepEqual(routeMessage("does the downloaded step file keep the layup", onPlate()), { route: "model" }, "the file this page saved, asked of with no word of bringing it in");
});
