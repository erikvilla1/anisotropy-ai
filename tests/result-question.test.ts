import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import type { Fields } from "../lib/studio-api";
import { applyMessage } from "../lib/studio-chat";
import { printed } from "../lib/studio-colors";
import { bannedIn } from "../lib/studio-copy";
import { exampleForm } from "../lib/studio-form";
import { LAMINATE_COLUMNS, PROBE_COLUMNS, probeTable } from "../lib/studio-fields";
import { readResultReading } from "../lib/studio-api";
import { answerResultQuestion, asksElement, comparisonNote, describeElement, elementWhere, extremeLines, extremesNote, extremeWords, gaugeSection, questionFrom, readFollowUp, readResultQuestion, resultOffer, RESULT_COLUMNS,
  resultUnit, thresholdVerdict, valueLines, type ElementFacts, type ResultExtremes, type ResultQuestion, type ResultValues } from "../lib/result-question";

const fields = JSON.parse(readFileSync("tests/fixtures/studio/fields.json", "utf8")) as Fields;
/** The mesh index of the element the fixture labels `Strip-1.<number>`. */
const indexOf = (number: number) => fields.mesh.element_labels.indexOf(`Strip-1.${number}`);
const values = (answer: ReturnType<typeof answerResultQuestion>): ResultValues => {
  assert.equal(answer.kind, "values");
  return answer as ResultValues;
};
const extremes = (answer: ReturnType<typeof answerResultQuestion>): ResultExtremes => {
  assert.equal(answer.kind, "extremes");
  return answer as ResultExtremes;
};

test("a question about a result names a quantity and a place; the reader holds the place and the columns, never a number of the result (ADR-0099)", () => {
  assert.deepEqual(readResultQuestion("What is the stress on ply 5 at element 1212?"), { kind: "values", element: 1212, plies: [5], columns: ["S11", "S22", "S12"] });
  assert.deepEqual(readResultQuestion("stress in ply 5"), { kind: "values", element: null, plies: [5], columns: ["S11", "S22", "S12"] });
  assert.deepEqual(readResultQuestion("longitudinal stress in ply 3 at element 125"), { kind: "values", element: 125, plies: [3], columns: ["S11"] });
  assert.deepEqual(readResultQuestion("transverse strain at el. 7"), { kind: "values", element: 7, plies: null, columns: ["E22"] });
  assert.deepEqual(readResultQuestion("shear stress and shear strain, layer 2, element #40"), { kind: "values", element: 40, plies: [2], columns: ["S12", "E12"] });
  assert.deepEqual(readResultQuestion("σ₁ and ε₂ here"), { kind: "values", element: "picked", plies: null, columns: ["S11", "E22"] });
  assert.deepEqual(readResultQuestion("S22 at this element"), { kind: "values", element: "picked", plies: null, columns: ["S22"] });
  assert.deepEqual(readResultQuestion("sigma 12 in ply 4 at element 9"), { kind: "values", element: 9, plies: [4], columns: ["S12"] });
  assert.deepEqual(readResultQuestion("von Mises stress here, ply 1"), { kind: "values", element: "picked", plies: [1], columns: ["Mises"] });
  assert.deepEqual(readResultQuestion("principal stresses at element 12"), { kind: "values", element: 12, plies: null, columns: ["Max. Principal", "Mid. Principal", "Min. Principal"] });
  assert.deepEqual(readResultQuestion("stress and strain at the selected element"),
    { kind: "values", element: "picked", plies: null, columns: ["S11", "S22", "S12", "E11", "E22", "E12"] });
  for (const question of ["stress in ply 2 at element 3", "E11 here", "tresca at element 4"]) {
    assert.ok(readResultQuestion(question)!.columns.every((c) => PROBE_COLUMNS.includes(c) && RESULT_COLUMNS[c]), question);
  }
});

test("a message that states the setup is not a question about a result, and the setup's own patterns still read it", () => {
  const setup = ["strain gauge length 50 mm", "make it [0/90]2s", "10 kN", "ply thickness 0.125", "250 x 25 mm, 56 mm tabs", "AS4/8552", "1 mm pull",
    "make ply 5 a 90", "apply a stress of 100 MPa at element 3", "what is the stress?", "run", "check", "max stress criterion", "use maximum strain and tsai-wu",
    "which ply carries the most load?", "strain gauge 25 mm max", "unnotched tension, ASTM D3039, IM7/8552, [45/0/-45/90]s, 1 mm pull"];
  for (const message of setup) assert.equal(readResultQuestion(message), null, message);
  const form = exampleForm("2026-11-16");
  for (const message of ["make it [0/90]2s", "10 kN", "250 x 25 mm, 56 mm tabs"]) assert.ok(applyMessage(form, message).understood.length, message);
});

test("the answer is the fields' own numbers at the element by its number, the same cells as the probe table", () => {
  const element = indexOf(125), k = 5;
  const answer = values(answerResultQuestion(fields, readResultQuestion("What is the stress on ply 5 at element 125?")!, null));
  assert.equal(answer.element, element);
  assert.equal(answer.label, "125");
  assert.equal(answer.instance, "Strip-1");
  assert.deepEqual(answer.columns, ["S11", "S22", "S12"]);
  assert.equal(answer.rows.length, 1);
  assert.deepEqual([answer.rows[0].ply, answer.rows[0].angle, answer.rows[0].face], [k, fields.mesh.angles[k - 1], null]);
  assert.deepEqual(answer.rows[0].values, fields.element.ply.stress_12[element][k - 1]);
  assert.deepEqual(answer.centroid, [fields.element.centroids[element][0], fields.element.centroids[element][1]]);
  assert.ok(answer.sets.every((name) => fields.mesh.element_sets[name].includes(element)));
  const table = probeTable(fields, element);
  assert.equal(answer.note, table.note);
  assert.deepEqual(answer.rows[0].values, table.rows[k - 1].values.slice(0, 3));

  const strain = values(answerResultQuestion(fields, readResultQuestion("strain at element 125")!, null));
  assert.equal(strain.rows.length, fields.mesh.plies);
  strain.rows.forEach((row, i) => assert.deepEqual(row.values, fields.element.ply.strain_12[element][i]));
  const mises = values(answerResultQuestion(fields, readResultQuestion("mises in ply 2 at element 125")!, null));
  assert.deepEqual(mises.rows[0].values, [fields.element.ply.mises[element][1]]);
});

test("“here” is the element clicked on the model; with none clicked the answer asks for one and gives no number", () => {
  const question = readResultQuestion("shear strain here, ply 3")!;
  const asked = answerResultQuestion(fields, question, null);
  assert.equal(asked.kind, "ask");
  const picked = indexOf(40);
  const answer = values(answerResultQuestion(fields, question, picked));
  assert.equal(answer.label, "40");
  assert.deepEqual(answer.rows[0].values, [(fields.element.ply.strain_12[picked][2] as number[])[2]]);
  assert.equal(answerResultQuestion(fields, question, fields.mesh.element_labels.length).kind, "ask", "an index outside the mesh shown is no element");
  // a ply named with no element reads the clicked element too
  assert.equal(values(answerResultQuestion(fields, readResultQuestion("stress in ply 5")!, picked)).label, "40");
});

test("a place the model does not hold is refused with what it holds", () => {
  const none = answerResultQuestion(fields, readResultQuestion("stress on ply 5 at element 1212")!, null);
  assert.deepEqual(none, { kind: "refused", text: "This model has no element 1212. Its elements are numbered 1 to 250." });
  const ply = answerResultQuestion(fields, readResultQuestion("stress on ply 9 at element 12")!, null);
  assert.deepEqual(ply, { kind: "refused", text: "This laminate has 8 plies, counted from the bottom face; there is no ply 9." });
  const twice: Fields = { ...fields, mesh: { ...fields.mesh, element_labels: fields.mesh.element_labels.map((l, i) => (i === 1 ? "Tab-1.1" : l)) } };
  const both = answerResultQuestion(twice, readResultQuestion("stress at element 1")!, null);
  assert.equal(both.kind, "refused");
  assert.match((both as { text: string }).text, /Strip-1\.1, Tab-1\.1/);
});

test("one value is said short, the value first, with its ply and element as labels; more than one is a table's (ADR-0099 amendment 2)", () => {
  const element = indexOf(125);
  const one = values(answerResultQuestion(fields, readResultQuestion("s11 in ply 2 at element 125")!, null));
  const value = (fields.element.ply.stress_12[element][1] as number[])[0];
  assert.equal(resultUnit(fields, "S11"), "MPa");
  assert.equal(resultUnit(fields, "E11"), "");
  assert.deepEqual(valueLines(one, resultUnit(fields, "S11"), printed), { headline: `σ₁ = ${printed(value)} MPa`, facts: ["ply 2 (0°)", "element 125"] });
  const strain = values(answerResultQuestion(fields, readResultQuestion("e22 in ply 2 at element 125")!, null));
  assert.equal(valueLines(strain, resultUnit(fields, "E22"), printed)?.headline, `ε₂ = ${printed((fields.element.ply.strain_12[element][1] as number[])[1])}`);
  assert.equal(valueLines(values(answerResultQuestion(fields, readResultQuestion("stress in ply 2 at element 125")!, null)), "MPa", printed), null);
  for (const column of [...PROBE_COLUMNS, ...LAMINATE_COLUMNS]) assert.deepEqual(bannedIn(`${RESULT_COLUMNS[column].symbol} ${RESULT_COLUMNS[column].words}`), [], column);
});

test("a quantity with an extreme word asks where it is largest: the end, the plies and the region are read, and an element named is a place to read instead (ADR-0100)", () => {
  assert.deepEqual(readResultQuestion("where is the shear stress highest?"), { kind: "extreme", sense: "largest", plies: null, region: "default", columns: ["S12"] });
  assert.deepEqual(readResultQuestion("minimum sigma 1 in ply 4"), { kind: "extreme", sense: "smallest", plies: [4], region: "default", columns: ["S11"] });
  assert.deepEqual(readResultQuestion("largest stress in the gauge section"), { kind: "extreme", sense: "magnitude", plies: null, region: "gauge", columns: ["S11", "S22", "S12"] });
  assert.deepEqual(readResultQuestion("peak transverse strain anywhere"), { kind: "extreme", sense: "magnitude", plies: null, region: "whole", columns: ["E22"] });
  assert.deepEqual(readResultQuestion("most compressive stress along the fibres"), { kind: "extreme", sense: "smallest", plies: null, region: "default", columns: ["S11"], sign: "compression" });
  assert.deepEqual(readResultQuestion("highest stress at element 12"), { kind: "values", element: 12, plies: null, columns: ["S11", "S22", "S12"] });
});

test("the gauge section is read from the list the package wrote, and a result solved before that list by its own rule (ADR-0108)", () => {
  // a finer mesh: the package leaves out two rows beside each tab line, where the old rule left out one
  const rows = fields.mesh.gauge_elements!.filter((e) => { const y = fields.element.centroids[e][1]; return y > 66 && y < 184; });
  assert.ok(rows.length > 0 && rows.length < fields.mesh.gauge_elements!.length);
  const narrowed = { ...fields, mesh: { ...fields.mesh, gauge_elements: rows } };
  assert.deepEqual(gaugeSection(narrowed), rows, "the written list is the gauge section, whatever the grips' node sets say");
  const answer = extremes(answerResultQuestion(narrowed, readResultQuestion("max s22")!, null));
  assert.equal(answer.elements, rows.length);
  assert.ok(answer.blocks[0].rows.every((row) => rows.includes(row.element)));
  const { gauge_elements: _, ...olderMesh } = fields.mesh;
  const older = { ...fields, mesh: olderMesh };
  assert.equal(gaugeSection(older)!.length, 130, "no list: the Gauge set less the elements at a gripped node, as that result was read (ADR-0085)");
  assert.equal(gaugeSection({ ...fields, mesh: { ...fields.mesh, gauge_elements: null } }), null, "the package wrote that there is none");
});

test("the gauge section is the package's own: the page's extremes over it are the package's largest ply stresses, overall and ply by ply", () => {
  const written = fields.summary.ply_extremes!;
  assert.equal(written.basis, "gauge");
  assert.equal(gaugeSection(fields)!.length, 130, "the Gauge set's 140 elements less those within a quarter width of a tab line");
  assert.deepEqual(gaugeSection(fields), fields.mesh.gauge_elements, "the elements the package wrote (ADR-0108), none derived on the page");
  const same = (a: number, b: number) => Math.abs(a - b) <= 1e-8 * Math.max(Math.abs(a), Math.abs(b));
  for (const [message, column, end] of [["max s11", "S11", "tension"], ["min s11", "S11", "compression"], ["max s22", "S22", "tension"], ["min s22", "S22", "compression"],
    ["largest shear stress", "S12", "largest"]] as const) {
    const answer = extremes(answerResultQuestion(fields, readResultQuestion(message)!, null));
    assert.equal(answer.region, "the gauge section", message);
    assert.equal(answer.elements, 130);
    assert.equal(answer.atGrip, false);
    const block = answer.blocks[0];
    assert.equal(block.column, column);
    const overall = (written.overall as Record<string, Record<string, { value: number; ply: number }>>)[column][end];
    assert.ok(same(block.rows[block.best].value, overall.value), `${message}: ${block.rows[block.best].value} against ${overall.value}`);
    assert.ok([block.rows[block.best].ply, ...block.tied].includes(overall.ply), `${message}: the package's ply is the page's or tied with it`);
    block.rows.forEach((row, i) => {
      const ply = (written.plies[i] as unknown as Record<string, Record<string, { value: number } | null>>)[column][end];
      // a ply with no tension (or no compression) has no such extreme in the package; a zero shear is noise on either side
      // and the largest shear is a magnitude, which two elements across the coupon's axis hold with opposite signs
      if (ply && Math.abs(ply.value) > 1e-6) assert.ok(end === "largest" ? same(Math.abs(row.value), Math.abs(ply.value)) : same(row.value, ply.value), `${message}, ply ${row.ply}`);
    });
    // every value is a cell of the fields: nothing derived
    const cells = fields.element.ply.stress_12.map((plies) => (plies[block.rows[block.best].ply - 1] as number[])[["S11", "S22", "S12"].indexOf(column)]);
    assert.equal(block.rows[block.best].value, cells[block.rows[block.best].element]);
  }
});

test("an extreme names its end, its region and the grip edge; an unsigned quantity is read by magnitude; a region or a ply the model does not hold is refused", () => {
  const shear = extremes(answerResultQuestion(fields, readResultQuestion("where is the shear stress highest?")!, null));
  assert.equal(shear.blocks[0].sense, "magnitude", "a shear stress has no sign to speak of");
  assert.equal(extremeWords("S12", shear.blocks[0].sense), "largest |τ₁₂|");
  assert.equal(extremeWords("S11", "largest"), "largest σ₁");
  assert.equal(extremeWords("S11", "smallest"), "smallest σ₁");
  assert.deepEqual(shear.blocks[0].rows.map((r) => r.ply), [1, 2, 3, 4, 5, 6, 7, 8]);
  assert.ok(shear.blocks[0].tied.length, "the ±45° plies of a symmetric laminate tie");
  const whole = extremes(answerResultQuestion(fields, readResultQuestion("largest stress across the fibres anywhere")!, null));
  assert.equal(whole.region, "the whole model");
  assert.equal(whole.elements, fields.mesh.element_labels.length);
  assert.equal(whole.atGrip, true, "the whole model's peak is at a grip's clamped edge");
  const one = extremes(answerResultQuestion(fields, readResultQuestion("max s11 in ply 2")!, null));
  assert.deepEqual(one.blocks[0].rows.map((r) => r.ply), [2]);
  const set = extremes(answerResultQuestion(fields, { kind: "extreme", sense: "magnitude", plies: null, region: { set: "Tab-Top" }, columns: ["S11"] }, null));
  assert.equal(set.region, "the region Tab-Top");
  assert.ok(set.blocks[0].rows.every((r) => fields.mesh.element_sets["Tab-Top"].includes(r.element)));
  assert.equal(answerResultQuestion(fields, { kind: "extreme", sense: "largest", plies: null, region: { set: "Hole" }, columns: ["S11"] }, null).kind, "refused");
  assert.equal(answerResultQuestion(fields, readResultQuestion("max s11 in ply 9")!, null).kind, "refused");
  const plate: Fields = { ...fields, mesh: { ...fields.mesh, node_sets: {}, element_sets: {}, gauge_elements: null } };  // as the package writes a plate
  assert.equal(gaugeSection(plate), null);
  assert.equal(extremes(answerResultQuestion(plate, readResultQuestion("max s11")!, null)).region, "the whole model");
  assert.equal(answerResultQuestion(plate, readResultQuestion("max s11 in the gauge section")!, null).kind, "refused");
});

test("several plies are read at one element, as a comparison asks", () => {
  const answer = values(answerResultQuestion(fields, { kind: "values", element: 125, plies: [7, 2, 4], columns: ["S11"] }, null));
  assert.deepEqual(answer.rows.map((r) => r.ply), [2, 4, 7]);
});

test("a model is offered what a question may name and never a value; its reading, as the guard kept it, becomes the page's typed question (ADR-0100)", () => {
  const offer = resultOffer(fields, "which ply carries the most load?", indexOf(40));
  assert.deepEqual(Object.keys(offer).sort(), ["gauge", "hole", "message", "picked", "plies", "quantities"]);
  assert.equal(offer.hole, false, "a coupon with no hole is offered no place at a hole (ADR-0181 amendment 1)");
  // a membrane coupon: no shear through the thickness, in either axes; the laminate axes' in-plane stress (ADR-0066 amendment 4)
  assert.deepEqual(offer.quantities, [...PROBE_COLUMNS.filter((c) => c !== "S13" && c !== "S23"), "SX", "SY", "SXY"]);
  assert.deepEqual(offer.plies, fields.mesh.angles.map((angle, i) => ({ ply: i + 1, angle })));
  assert.equal(offer.gauge, true);
  assert.equal(offer.picked, true);
  assert.equal(resultOffer(fields, "x", null).picked, false);
  const stressCells = new Set(fields.element.ply.stress_12.flat(2).filter((v) => Math.abs(v as number) > 1));
  assert.ok(!JSON.stringify(offer).match(/\d+\.\d{3,}/) && ![...stressCells].some((v) => JSON.stringify(offer).includes(String(v))), "no value of the results is offered");

  const most = questionFrom({ kind: "extreme", quantities: ["S11"], plies: [], element: null, here: false, sense: "magnitude", region: "default" });
  assert.deepEqual(most, { kind: "extreme", sense: "magnitude", plies: null, region: "default", columns: ["S11"] });
  const compare = questionFrom({ kind: "values", quantities: ["S12", "S11"], plies: [2, 4], element: null, here: true, sense: null, region: "default" });
  assert.deepEqual(compare, { kind: "values", element: "picked", plies: [2, 4], columns: ["S11", "S12"] });
  assert.deepEqual(questionFrom({ kind: "values", quantities: ["E22"], plies: [3], element: 40, here: false, sense: null, region: "default" }),
    { kind: "values", element: 40, plies: [3], columns: ["E22"] });
  assert.equal(questionFrom({ kind: "values", quantities: ["S33"], plies: [], element: 1, here: false, sense: null, region: "default" }), null, "a quantity the probe table does not hold");
  assert.equal(questionFrom({ kind: "extreme", quantities: ["S11"], plies: [], element: null, here: false, sense: null, region: "whole" }), null, "an extreme with no end");
  // the page judges the place again: a ply the laminate does not hold is refused, whoever read the question
  assert.equal(answerResultQuestion(fields, questionFrom({ kind: "extreme", quantities: ["S11"], plies: [12], element: null, here: false, sense: "largest", region: "gauge" })!, null).kind, "refused");

  const answer = extremes(answerResultQuestion(fields, most!, null));
  const block = answer.blocks[0], row = block.rows[block.best];
  const lines = extremeLines(block, answer.region, "MPa", printed);
  assert.deepEqual(lines, { headline: `Largest |σ₁|: ${printed(row.value)} MPa`, facts: [`ply ${row.ply} (${row.angle}°)`, `element ${row.label}`, "gauge section", `tied with ply ${block.tied[0]}`] });
  assert.deepEqual(bannedIn(`${lines.headline} ${lines.facts.join(" ")} ${answer.note}`), []);
});

test("an answer of the API that is not a reading is refused by the page", () => {
  const reading = { run_id: null, writer: "anthropic", model: "m", question: null, dropped: [], reason: null,
    request: { kind: "extreme", quantities: ["S11"], plies: [], element: null, here: false, sense: "largest", region: "gauge" } };
  assert.deepEqual(readResultReading(reading), reading);
  assert.equal(readResultReading({ ...reading, request: null }).request, null);
  for (const request of [{ ...reading.request, kind: "sum" }, { ...reading.request, plies: [1.5] }, { ...reading.request, region: "Tab-Top" }, { ...reading.request, element: "12" },
    { ...reading.request, sense: "average" }, { kind: "extreme" }]) {
    assert.throws(() => readResultReading({ ...reading, request }), /could not be read/);
  }
});

test("a question that names no element is answered at the gauge centre the package names, and says so; it asks back only for “here” with nothing clicked (ADR-0099 amendment 3)", () => {
  const centre = fields.summary.gauge_centre!;
  assert.equal(fields.mesh.element_labels[centre.element], centre.label);
  assert.ok(gaugeSection(fields)!.includes(centre.element), "the gauge centre is in the gauge section");
  const answer = values(answerResultQuestion(fields, readResultQuestion("what is the stress at ply 7")!, null));
  assert.equal(answer.place, "gauge centre");
  assert.equal(answer.element, centre.element);
  assert.equal(answer.label, centre.label.split(".").pop());
  assert.deepEqual(answer.rows.map((r) => r.ply), [7]);
  assert.deepEqual(answer.rows[0].values, (fields.element.ply.stress_12[centre.element][6] as number[]).slice(0, 3)); // the fields' own cells
  const one = values(answerResultQuestion(fields, readResultQuestion("s11 in ply 7")!, null));
  assert.deepEqual(valueLines(one, "MPa", printed)!.facts, ["ply 7 (0°)", `element ${answer.label}`, "gauge centre"]);
  // an element that is clicked, or named, is the place before the default
  assert.equal(values(answerResultQuestion(fields, readResultQuestion("stress at ply 7")!, indexOf(40))).place, "picked");
  assert.equal(values(answerResultQuestion(fields, readResultQuestion("stress at ply 7, element 40")!, null)).place, "named");
  // "here" points at the model: with nothing clicked there is nothing to read, and a model with no gauge centre has no default
  assert.equal(answerResultQuestion(fields, readResultQuestion("stress here, ply 7")!, null).kind, "ask");
  for (const none of [null, undefined, { ...centre, element: fields.mesh.element_labels.length }]) {
    const without = { ...fields, summary: { ...fields.summary, gauge_centre: none } } as Fields;
    assert.equal(answerResultQuestion(without, readResultQuestion("stress at ply 7")!, null).kind, "ask");
  }
});

test("a follow-up names only what changes, and takes its ply, place and quantity from the question before it (ADR-0099 amendment 3)", () => {
  const first = readResultQuestion("show me the stress in ply 4 at element 120")!;
  assert.deepEqual(first, { kind: "values", element: 120, plies: [4], columns: ["S11", "S22", "S12"] });
  const second = readFollowUp("now in ply 5", first)!;
  assert.deepEqual(second, { kind: "values", element: 120, plies: [5], columns: ["S11", "S22", "S12"] });
  const third = readFollowUp("sigma 1", second)!;
  assert.deepEqual(third, { kind: "values", element: 120, plies: [5], columns: ["S11"] });
  assert.deepEqual(readFollowUp("and at element 400", third), { kind: "values", element: 400, plies: [5], columns: ["S11"] });
  assert.deepEqual(readFollowUp("von misses", third), { kind: "values", element: 120, plies: [5], columns: ["Mises"] });
  assert.deepEqual(readFollowUp("what about the transverse strain?", third), { kind: "values", element: 120, plies: [5], columns: ["E22"] });
  assert.deepEqual(readFollowUp("same for ply 2", third), { kind: "values", element: 120, plies: [2], columns: ["S11"] });
  // the element clicked stays the element clicked
  assert.deepEqual(readFollowUp("ply 6", { kind: "values", element: "picked", plies: [4], columns: ["S12"] }), { kind: "values", element: "picked", plies: [6], columns: ["S12"] });
  // after "where is it highest", a ply or a quantity asks where again; an element named is a place to read
  const highest: ResultQuestion = { kind: "extreme", sense: "largest", plies: null, region: "gauge", columns: ["S12"] };
  assert.deepEqual(readFollowUp("now in ply 5", highest), { ...highest, plies: [5] });
  assert.deepEqual(readFollowUp("sigma 2", highest), { ...highest, columns: ["S22"] });
  assert.deepEqual(readFollowUp("at element 12", highest), { kind: "values", element: 12, plies: null, columns: ["S12"] });
  // with no question before it, the place is the page's default and the quantity the ply's three stresses
  assert.deepEqual(readFollowUp("ply 5", null), { kind: "values", element: null, plies: [5], columns: ["S11", "S22", "S12"] });
  assert.deepEqual(readFollowUp("sigma 1", null), { kind: "values", element: null, plies: null, columns: ["S11"] });
});

test("a follow-up is a few words of place and quantity alone: a line of the setup, or anything with another word in it, is not one", () => {
  for (const text of ["make ply 5 a 30", "remove ply 5", "rotate ply 3 to 45", "ply 5 is 90 degrees", "ply 5 at 45", "30 wide", "run", "check", "finer mesh", "tsai-wu", "max stress criterion",
    "IM7/8552", "[0/90]2s", "why", "hello", "ply 5 thickness 0.2", "sigma 1 limit 2000", "use sigma 1"]) {
    assert.equal(readFollowUp(text, { kind: "values", element: 120, plies: [4], columns: ["S11"] }), null, text);
  }
  // the follow-ups the chat reads change no row of the setup
  for (const text of ["now in ply 5", "sigma 1", "and at element 400", "von misses", "same for ply 2"]) {
    assert.deepEqual(applyMessage(exampleForm("2026-11-18"), text).understood, [], text);
  }
});

test("a question of what an element is asks for no quantity: it is told from a value, and read for the element named, clicked, spoken of last, or any (ADR-0099 amendment 3)", () => {
  assert.deepEqual(asksElement("what does element 376 represent"), { element: 376 });
  assert.deepEqual(asksElement("What is element 12?"), { element: 12 });
  assert.deepEqual(asksElement("where is element 40"), { element: 40 });
  assert.deepEqual(asksElement("what is this element"), { element: "picked" });
  assert.deepEqual(asksElement("what is an element?"), { element: null });
  assert.deepEqual(asksElement("what are the elements"), { element: null });
  assert.deepEqual(asksElement("no, what does it represent"), { element: "last" });
  for (const text of ["what is the stress at element 376", "what is ply 4 at element 12", "element 376", "show element 12", "what does it cost", "what is the modulus", "which ply fails first",
    "stress in ply 5", "which is worse here, tension or compression?", "which is worse at element 12, tension or compression?", "what is here", "what is the load on element 12",
    "where is the gauge section", "what does the colour mean", "what is the mesh size"]) {
    assert.equal(asksElement(text), null, text);
  }
  assert.equal(readResultQuestion("what does element 376 represent"), null);
});

test("what an element is comes from the mesh the package wrote: its number, its centre and whether it is in the gauge section or at a grip", () => {
  const facts = (answer: ReturnType<typeof describeElement>): ElementFacts => {
    assert.equal(answer.kind, "element");
    return answer as ElementFacts;
  };
  const centre = fields.summary.gauge_centre!;
  const inGauge = facts(describeElement(fields, 123, null));
  assert.deepEqual({ count: inGauge.count, element: inGauge.element, label: inGauge.label, where: inGauge.where }, { count: 250, element: centre.element, label: "123", where: "gauge" });
  assert.deepEqual(inGauge.centroid!.map((v) => Number(printed(v))), centre.xy.map((v) => Number(printed(v))));
  assert.ok(inGauge.sets.includes("Gauge"));
  const gripped = new Set(fields.mesh.node_sets["Grip-Bottom"]);
  const atGrip = fields.mesh.quads.findIndex((nodes, i) => nodes.some((n) => gripped.has(n)) && !gaugeSection(fields)!.includes(i) && fields.mesh.element_sets.Gauge.includes(i));
  assert.ok(atGrip >= 0, "the fixture has an element on the tab line");
  assert.equal(facts(describeElement(fields, Number(fields.mesh.element_labels[atGrip].split(".").pop()), null)).where, "grip");
  assert.equal(facts(describeElement(fields, "picked", indexOf(40))).label, "40");
  // elements in general, and "this element" with none clicked: how many there are, and no place
  for (const general of [describeElement(fields, null, null), describeElement(fields, "picked", null)]) {
    assert.deepEqual(general, { kind: "element", count: 250, element: null, label: null, centroid: null, where: null, sets: [], plate: false });
  }
  assert.deepEqual(describeElement(fields, 1212, null), { kind: "refused", text: "This model has no element 1212. Its elements are numbered 1 to 250." });
});

test("a plate held by its supports has no grips whatever its node sets are named: an element and an extreme are placed by the package's held marks (ADR-0108 amendment 6)", () => {
  const clamped = JSON.parse(readFileSync("tests/fixtures/studio-plate-clamped/fields.json", "utf8")) as Fields;
  const followed = JSON.parse(readFileSync("tests/fixtures/studio-followed/fields.json", "utf8")) as Fields;
  // the plate's model names Grip- node sets, so a reading by the sets' names would say grip; the package's mark says it has none
  for (const plate of [clamped, followed]) assert.ok(plate.mesh.node_sets["Grip-Bottom"]?.length && plate.mesh.touching_held !== undefined);
  assert.deepEqual([clamped.mesh.at_held_corners, clamped.mesh.touching_held], [[0, 3], [0, 1, 2, 3]]);
  const facts = (number: number) => describeElement(clamped, number, null) as ElementFacts;
  assert.deepEqual([facts(1).where, facts(2).where, facts(10).where], ["held corner", "held edge", null]);
  assert.ok([1, 2, 10].every((n) => facts(n).plate));
  assert.equal(elementWhere(facts(1), []), "beside a point where a held edge meets a free one, where the stress has no single value and keeps changing with the mesh");
  assert.equal(elementWhere(facts(2), []), "at a held edge, where the stress changes as the mesh is refined");
  assert.equal(elementWhere(facts(10), []), "away from what the supports hold");
  assert.equal(elementWhere({ where: null, plate: false }, []), "outside the gauge section"); // a coupon keeps its words
  assert.equal((describeElement(fields, 1, null) as ElementFacts).plate, false);
  // the largest σ₂ of the clamped strip is beside its clamped corner; the followed plate's largest σ₁ is at a held edge; neither at a grip
  const sigma2 = extremes(answerResultQuestion(clamped, readResultQuestion("where is sigma 2 highest")!, null));
  assert.deepEqual([sigma2.region, sigma2.atGrip, sigma2.atHeld, sigma2.blocks[0].rows[sigma2.blocks[0].best].element], ["the whole model", false, "corner", 0]);
  assert.equal(extremesNote(sigma2), "Beside a point where a held edge meets a free one, so it has no single value and keeps changing with the mesh.");
  const sigma1 = extremes(answerResultQuestion(followed, readResultQuestion("max sigma 1")!, null));
  assert.deepEqual([sigma1.atGrip, sigma1.atHeld], [false, "edge"]);
  assert.equal(extremesNote(sigma1), "At a held edge, so it changes as the mesh is refined: solve again with a smaller element size before relying on it.");
  const away = extremes(answerResultQuestion(clamped, readResultQuestion("max sigma 1")!, null)); // σ₁ peaks away from the clamp
  assert.deepEqual([away.atGrip, away.atHeld, extremesNote(away)], [false, null, null]);
  // a coupon is read at its grips as before, and its note is the grip's
  const coupon = extremes(answerResultQuestion(fields, readResultQuestion("largest stress across the fibres anywhere")!, null));
  assert.deepEqual([coupon.atGrip, coupon.atHeld], [true, null]);
  assert.equal(extremesNote(coupon), "At a grip edge, so it grows with a finer mesh. Ask for the gauge section.");
  for (const words of [elementWhere(facts(1), []), elementWhere(facts(2), []), extremesNote(sigma2)!, extremesNote(sigma1)!]) assert.doesNotMatch(words, /grip|gauge/);
});

test("a question about the gauge section of a plate held by its supports is refused in a plate's words, a coupon's as before (fifth review, m3)", () => {
  const clamped = JSON.parse(readFileSync("tests/fixtures/studio-plate-clamped/fields.json", "utf8")) as Fields;
  const followed = JSON.parse(readFileSync("tests/fixtures/studio-followed/fields.json", "utf8")) as Fields;
  for (const plate of [clamped, followed]) {
    assert.deepEqual(answerResultQuestion(plate, readResultQuestion("max sigma 2 in the gauge section")!, null),
      { kind: "refused", text: "A plate held by its supports has no gauge section. Ask for the whole model, or name an element." });
  }
  const bending = JSON.parse(readFileSync("tests/fixtures/studio-bending/fields.json", "utf8")) as Fields; // a coupon without grips keeps its words
  assert.deepEqual(answerResultQuestion(bending, readResultQuestion("max sigma 2 in the gauge section")!, null),
    { kind: "refused", text: "This model has no gauge section between grips. Ask for the whole model, or name an element." });
});

test("a quantity that is no failure measure of a composite ply is given with one line that says so", () => {
  const note = comparisonNote(["Mises"]);
  assert.match(note!, /not composite failure criteria/);
  for (const columns of [["Tresca"], ["S11", "Max. Principal"], ["Min. Principal"]]) assert.equal(comparisonNote(columns), note);
  for (const columns of [["S11", "S22", "S12"], ["E11"], []]) assert.equal(comparisonNote(columns), null);
  assert.deepEqual(bannedIn(note!), []);
  assert.deepEqual(readResultQuestion("von misses in ply 3")!.columns, ["Mises"]); // typed loosely
});

test("the shear stress through the thickness is read as S13 and S23, in words or by symbol, and offered only where the result holds it (ADR-0053 amendment 2)", () => {
  assert.deepEqual(readResultQuestion("what is the interlaminar shear stress at element 12"), { kind: "values", element: 12, plies: null, columns: ["S13", "S23"] });
  assert.deepEqual(readResultQuestion("transverse shear stress at element 3"), { kind: "values", element: 3, plies: null, columns: ["S13", "S23"] });
  assert.deepEqual(readResultQuestion("τ₁₃ at element 4"), { kind: "values", element: 4, plies: null, columns: ["S13"] });
  assert.deepEqual(readResultQuestion("tau13 in ply 2 at element 5"), { kind: "values", element: 5, plies: [2], columns: ["S13"] });
  assert.deepEqual(readResultQuestion("TSHR23 at element 9"), { kind: "values", element: 9, plies: null, columns: ["S23"] });
  // τxz is the laminate axes' own column, never the ply's τ₁₃ or τ₂₃ (ADR-0066 amendment 4)
  assert.deepEqual(readResultQuestion("τxz at element 7 ply 2"), { kind: "values", element: 7, plies: [2], columns: ["SXZ"] });
  // "transverse" alone is still across the fibres, and tau alone the in-plane shear
  assert.deepEqual(readResultQuestion("transverse strain at el. 7"), { kind: "values", element: 7, plies: null, columns: ["E22"] });
  assert.deepEqual(readResultQuestion("what is tau at element 3"), { kind: "values", element: 3, plies: null, columns: ["S12"] });
  assert.deepEqual(readResultQuestion("where is the interlaminar shear highest"), { kind: "extreme", sense: "largest", plies: null, region: "default", columns: ["S13", "S23"] });
  assert.equal(RESULT_COLUMNS.S13.symbol, "τ₁₃");
  assert.ok(!resultOffer(fields, "interlaminar shear at element 3", null).quantities.some((q) => ["S13", "S23", "SXZ", "SYZ"].includes(q))); // a membrane coupon holds none
  const shell = JSON.parse(readFileSync("tests/fixtures/studio-plate/fields.json", "utf8")) as Fields;
  const older = structuredClone(shell); // a shell solved before the stress was written
  shell.element.ply.transverse_shear_12 = shell.element.strain.map((_, e) => shell.mesh.angles.map((_, k) => [[0, 0], [e + 0.5, -(k + 0.25)]]));
  assert.deepEqual(resultOffer(shell, "interlaminar shear at element 3", null).quantities.slice(-5), ["S13", "S23", "SX", "SY", "SXY"]); // τxz, τyz: not written here
  // where the results hold it, its extreme is the written value; asked of results that hold none, the page says why, never a column of
  // blanks nor another field's extreme in its place
  const top = extremes(answerResultQuestion(shell, readResultQuestion("largest tau13")!, null));
  assert.equal(top.blocks[0].column, "S13");
  assert.equal(top.blocks[0].rows[top.blocks[0].best].value, shell.mesh.element_labels.length - 0.5);
  const why = (f: Fields, ask: string) => { const a = answerResultQuestion(f, readResultQuestion(ask)!, null); return a.kind === "refused" ? a.text : a.kind; };
  assert.match(why(fields, "interlaminar shear stress at element 123"), /membrane result.*not modelled/);
  assert.match(why(older, "largest tau13"), /Run the analysis again/);
  assert.match(why(older, "where is the transverse shear stress highest"), /Run the analysis again/);
  const mixed = values(answerResultQuestion(fields, readResultQuestion("s11 and tau13 at element 123")!, null)); // beside another quantity it is blank
  assert.deepEqual(mixed.columns, ["S11", "S13"]);
  assert.ok(mixed.rows.every((r) => typeof r.values[0] === "number" && r.values[1] === null));
});

test("a ply's stress in the laminate axes is read by its symbol, its plane or its Ansys name, never as the ply's own (ADR-0066 amendment 4)", () => {
  const read = (ask: string) => readResultQuestion(ask)?.columns;
  // τxz is not τ₁₃ or τ₂₃: on a 0° ply, whose fibres run along y, τ₁₃ is τyz and τ₂₃ is −τxz
  for (const [ask, columns] of [["τxz at element 7 ply 2", ["SXZ"]], ["tau xz in ply 2 at element 7", ["SXZ"]], ["SXZ at element 5", ["SXZ"]],
    ["txz at element 5", ["SXZ"]], ["tau_yz at element 5", ["SYZ"]], ["shear stress xz in ply 2 at element 7", ["SXZ"]], ["the yz shear at element 7", ["SYZ"]],
    ["sigma x in ply 3 at element 4", ["SX"]], ["σy at element 2", ["SY"]], ["sx and sy at element 4", ["SX", "SY"]], ["tau xy at element 3", ["SXY"]],
    ["σxy at element 3", ["SXY"]], ["xy shear in ply 2 at el 4", ["SXY"]], ["s11 and tau xz at element 9", ["S11", "SXZ"]]] as [string, string[]][]) {
    assert.deepEqual(read(ask), columns, ask);
  }
  // the fibre axes keep their words: tau alone, τ₁₃, interlaminar shear, a plain stress
  assert.deepEqual(read("what is tau at element 3"), ["S12"]);
  assert.deepEqual(read("interlaminar shear at element 4"), ["S13", "S23"]);
  assert.deepEqual(read("stress at element 4"), ["S11", "S22", "S12"]);
  assert.deepEqual(readResultQuestion("where is τxz largest"), { kind: "extreme", sense: "magnitude", plies: null, region: "default", columns: ["SXZ"] });
  assert.deepEqual(readFollowUp("now tau xz", { kind: "values", element: 7, plies: [2], columns: ["S11"] }), { kind: "values", element: 7, plies: [2], columns: ["SXZ"] });
  assert.deepEqual(questionFrom({ kind: "values", quantities: ["SXZ", "S13"], plies: [2], element: 7, here: false, sense: null, region: "default" }),
    { kind: "values", element: 7, plies: [2], columns: ["S13", "SXZ"] });

  // the values are the laminate-axes arrays the package wrote, with the laminate axes' note
  const centre = fields.summary.gauge_centre!.element;
  const label = Number(fields.mesh.element_labels[centre].split(".").pop());
  const sx = values(answerResultQuestion(fields, readResultQuestion(`sigma x in ply 2 at element ${label}`)!, null));
  assert.deepEqual(sx.rows[0].values, [(fields.element.ply.stress_xy[centre][1] as number[])[0]]);
  assert.match(sx.note, /laminate axes x and y/);
  assert.equal(valueLines(sx, "MPa", printed)?.headline, `σx = ${printed((fields.element.ply.stress_xy[centre][1] as number[])[0])} MPa`);
  const mixed = values(answerResultQuestion(fields, readResultQuestion(`s11 and sy in ply 2 at element ${label}`)!, null));
  assert.deepEqual(mixed.rows[0].values, [(fields.element.ply.stress_12[centre][1] as number[])[0], (fields.element.ply.stress_xy[centre][1] as number[])[1]]);
  assert.match(mixed.note, /fibre axes.*σx, σy, τxy, τxz and τyz are in the laminate axes x and y/);
  assert.match((answerResultQuestion(fields, readResultQuestion("τxz at element 123")!, null) as { text: string }).text, /membrane result.*not modelled/);

  // a shell: τxz and τyz per ply and face, offered once the package wrote them, and their extreme the written value
  const shell = JSON.parse(readFileSync("tests/fixtures/studio-plate/fields.json", "utf8")) as Fields;
  assert.ok(!resultOffer(shell, "τxz at element 3", null).quantities.includes("SXZ")); // solved before they were written
  shell.element.ply.transverse_shear_12 = shell.element.strain.map(() => shell.mesh.angles.map(() => [[0, 0], [0, 0]]));
  shell.element.ply.transverse_shear_xy = shell.element.strain.map((_, e) => shell.mesh.angles.map(() => [[0, 0], [-(e + 0.5), e + 0.25]]));
  assert.deepEqual(resultOffer(shell, "τxz at element 3", null).quantities.slice(-5), ["SX", "SY", "SXY", "SXZ", "SYZ"]);
  const e = shell.mesh.element_labels.findIndex((l) => l.split(".").pop() === "3");
  const tau = values(answerResultQuestion(shell, readResultQuestion("τxz at element 3")!, null));
  assert.deepEqual(tau.rows.map((r) => [r.face, r.values[0]]), [["bottom", 0], ["top", -(e + 0.5)]]);
  assert.match(tau.note, /laminate axes x and y, bottom and top face of each ply\. τxz and τyz from the shear forces/);
  const top = extremes(answerResultQuestion(shell, readResultQuestion("where is τxz largest")!, null));
  assert.equal(top.blocks[0].column, "SXZ");
  assert.equal(top.blocks[0].sense, "magnitude"); // a shear: its size, whatever end is asked
  assert.equal(top.blocks[0].rows[top.blocks[0].best].value, -(shell.mesh.element_labels.length - 0.5));
  assert.equal(top.note, "Element centroids, no averaging, laminate axes x and y.");
  assert.equal(extremeLines(top.blocks[0], top.region, "MPa", printed).headline.startsWith("Largest |τxz|"), true);
});

test("a value set against a number takes the number whole and in the value's own unit (ADR-0099 amendment 13)", () => {
  const verdict = (text: string) => {
    const question = readResultQuestion(text)!;
    const answer = answerResultQuestion(fields, question, null);
    return thresholdVerdict(text, answer, resultUnit(fields, question.columns[0]), printed);
  };
  for (const [text, says] of [
    ["is σ₁ in ply 2 at element 125 above 2,000 MPa?", "No, 1182 MPa is not above 2,000 MPa"],
    ["is σ₁ in ply 2 at element 125 above 1 000 MPa?", "Yes, 1182 MPa is above 1 000 MPa"],
    ["is σ₁ in ply 2 at element 125 above 1.1 GPa?", "Yes, 1182 MPa is above 1.1 GPa"],
    ["is σ₁ in ply 2 at element 125 below 200 ksi?", "Yes, 1182 MPa is below 200 ksi"],
    ["is σ₁ in ply 2 at element 125 above 1000 N/mm²?", "Yes, 1182 MPa is above 1000 MPa"],
    ["is σ₁ in ply 2 at element 125 above 1000?", "Yes, 1182 MPa is above 1000 MPa"],
  ] as const) assert.equal(verdict(text), says, text);
  const strain = (limit: string) => verdict(`is ε₁ in ply 2 at element 125 above ${limit}?`);
  assert.match(strain("0.5%")!, /^Yes, 0\.00\d+ is above 0\.5 %$/);
  assert.match(strain("5000 microstrain")!, /^Yes, .* is above 5000 microstrain$/);
  assert.match(strain("2 %")!, /^No, .* is not above 2 %$/);
  assert.match(strain("0.02")!, /^No, .* is not above 0\.02$/);
  // a share of another value, or a number of another quantity, is no number to set it against
  for (const limit of ["1/2 of the strength", "80% of the strength", "0.5%", "10 kN", "3 mm"]) assert.equal(verdict(`is σ₁ in ply 2 at element 125 above ${limit}?`), null, limit);
  assert.equal(strain("100 MPa"), null);
});

test("the stress asked is the one answered: its sign, and its plies by number or by angle (ADR-0099 amendment 14)", () => {
  assert.deepEqual(readResultQuestion("largest compressive stress"), { kind: "extreme", sense: "smallest", plies: null, region: "default", columns: ["S11", "S22"], sign: "compression" });
  assert.deepEqual(readResultQuestion("largest stress in the 90 degree plies"), { kind: "extreme", sense: "magnitude", plies: null, region: "default", columns: ["S11", "S22", "S12"], angles: [90] });
  assert.deepEqual(readResultQuestion("stress in plies 2 and 3 at element 125"), { kind: "values", element: 125, plies: [2, 3], columns: ["S11", "S22", "S12"] });
  const across = extremes(answerResultQuestion(fields, readResultQuestion("largest stress in the 90 degree plies")!, null));
  assert.deepEqual([...new Set(across.blocks.flatMap((b) => b.rows.map((r) => r.angle)))], [90]);
  assert.deepEqual([...new Set(extremes(answerResultQuestion(fields, readResultQuestion("largest stress in the 45 plies")!, null)).blocks[0].rows.map((r) => r.angle))].sort(), [-45, 45]);
  assert.deepEqual(values(answerResultQuestion(fields, readResultQuestion("stress in the 0 degree plies at element 125")!, null)).rows.map((r) => r.ply), [2, 7]);
  const squeezed = extremes(answerResultQuestion(fields, readResultQuestion("largest compressive stress")!, null)).blocks[0];
  assert.equal(extremeLines(squeezed, "the gauge section", "MPa", printed).headline, "Smallest σ₁: −364.8 MPa");
  const none = extremes(answerResultQuestion(fields, readResultQuestion("largest compressive stress along the fibres in ply 2")!, null)).blocks[0];
  assert.match(extremeLines(none, "the gauge section", "MPa", printed).headline, /^No compression in σ₁: the smallest is \d/);
  const missing = answerResultQuestion(fields, readResultQuestion("largest stress in the 30 degree plies")!, null);
  assert.ok(missing.kind === "refused" && /no ply at 30°/.test(missing.text));
});
