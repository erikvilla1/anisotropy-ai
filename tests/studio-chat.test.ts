import { test } from "node:test";
import assert from "node:assert/strict";
import { blankForm, buildValues, exampleForm, type StudioForm } from "../lib/studio-form";
import {
  applyMessage, couponLines, DIMENSIONED_KEYS, labelOf, layupNotation, layupRows, libraryConstants, libraryThickness, LOAD_CHIPS, missingIn, nextStep, parseLayup,
  isSwitchRequest, otherSystemValues, parseWrittenLayup, PUSH_CHIPS, readMessage, SIZE_CHIPS, stepOfKey, switchUnits, unitsNamed,
} from "../lib/studio-chat";

test("the laminate notation expands repeats, ± pairs and subscripts, and marks the lower half of a symmetric stack", () => {
  assert.deepEqual(parseLayup("[45/0/-45/90]s"), { plies: [45, 0, -45, 90], symmetric: true });
  assert.deepEqual(parseLayup("[0/90]2s"), { plies: [0, 90, 0, 90], symmetric: true });
  assert.deepEqual(parseLayup("[±45]2"), { plies: [45, -45, 45, -45], symmetric: false });
  assert.deepEqual(parseLayup("[0_2/90]s"), { plies: [0, 0, 90], symmetric: true });
  assert.deepEqual(parseLayup("[0₂/+-30]"), { plies: [0, 0, 30, -30], symmetric: false });
  assert.equal(parseLayup("45/0/-45/90"), null);
  assert.equal(parseLayup("[0/abc]"), null);
  assert.equal(parseLayup("[0]21"), null); // more plies than the form has rows
  assert.equal(parseLayup("[0]20")?.plies.length, 20);
});

test("a layup fills the ply rows and clears the ones past the stack, and reads back in the same notation", () => {
  const form = { ...exampleForm("2026-10-29"), ...layupRows(parseLayup("[0/90]")!) };
  assert.equal(form.ply_1, "0");
  assert.equal(form.ply_2, "90");
  assert.equal(form.ply_3, "");
  assert.equal(form.symmetric, "no");
  assert.equal(layupNotation(form), "[0/90]");
  assert.equal(layupNotation(exampleForm("2026-10-29")), "[45/0/-45/90]s");
});

test("one typed line states a whole coupon in form rows", () => {
  const { rows, understood } = readMessage("Open-hole tension, IM7/8552, [45/0/-45/90]s, 36 x 250 mm, 6 mm hole, 1 mm pull");
  assert.equal(rows.test, "open-hole tension");
  assert.equal(rows.library, "im7-8552");
  assert.equal(rows.ply_4, "90");
  assert.equal(rows.symmetric, "yes");
  assert.equal(rows.length, "250");
  assert.equal(rows.width, "36");
  assert.equal(rows.hole_diameter, "6");
  assert.equal(rows.control, "displacement");
  assert.equal(rows.value, "1");
  assert.ok(understood.length >= 6);
});

test("forces convert kN to the form's N, tabs, spans and standards are read, and the longest library id wins", () => {
  assert.deepEqual([readMessage("10 kN").rows.control, readMessage("10 kN").rows.value], ["force", "10000"]);
  assert.equal(readMessage("56 mm tabs").rows.tab_length, "56");
  assert.equal(readMessage("no tabs").rows.tab_length, "0");
  assert.equal(readMessage("three-point bending, span 48").rows.span, "48");
  assert.equal(readMessage("three-point bending").rows.test, "three-point bending");
  assert.equal(readMessage("per ASTM D3039").rows.standard, "ASTM D3039/D3039M-17"); // the designation the Standard list holds (ADR-0072)
  assert.deepEqual([readMessage("open hole per C1869").rows.test, readMessage("open hole per C1869").rows.standard], ["open-hole tension", "ASTM C1869-18(2023)"]);
  assert.equal(readMessage("ASTM D5766 open hole").rows.standard, undefined); // a standard we do not check leaves the row alone
  assert.equal(readMessage("AS4/8552S PW").rows.library, "as4-8552s-pw");
  assert.equal(readMessage("AS4/8552").rows.library, "as4-8552");
  assert.deepEqual(readMessage("hello there"), { rows: {}, understood: [] });
});

test("a length or force typed in the other system's units is never read as the coupon's, and the chat says so (ADR-0061 amendment 1)", () => {
  // a coupon stated in mm: a ply thickness in inches stays unread, 25.4 times thin otherwise; the rest of the message is read
  const mm = applyMessage({ ...blankForm(), test: "open-hole tension" }, "IM7/8552 [0/90]2s, cured ply thickness 0.0072 in., 300 x 36 mm, 6 mm hole, 10 kN");
  assert.equal(mm.rows.ply_thickness, undefined);
  assert.deepEqual([mm.rows.length, mm.rows.width, mm.rows.hole_diameter, mm.rows.value], ["300", "36", "6", "10000"]);
  assert.equal(mm.note, "Not read: 0.0072 in (US units). This coupon is stated in mm, MPa and N, and the page converts nothing: give it in those units, "
    + "or say “switch to in, psi and lbf” to restate the coupon.");
  // the inch mark and "inches" are inches; a bare "in" only where it ends the number's phrase, so "4 in the middle" is no length
  assert.deepEqual(otherSystemValues('plies 0.0055 in thick, a 0.25" hole, 2 inches of tab, 4 in the middle, 45 in ply 3, 3 in', "mm-MPa").values,
    ["0.0055 in", '0.25"', "2 inches", "3 in"]);
  assert.equal(readMessage("ply thickness 0.0055 in thick").rows.ply_thickness, undefined);
  assert.equal(readMessage("ply thickness 0.18 mm").rows.ply_thickness, "0.18");
  // a coupon stated in inches: millimetres and kN stay unread, a size written "250 x 25 mm" as one value; its own units are read
  const inch = applyMessage({ ...blankForm("in-psi"), units: "in-psi" }, "a 250 x 25 mm strip, 10 x 1 in, ply thickness 0.0072 in, 2000 lbf, 10 kN");
  assert.deepEqual([inch.rows.length, inch.rows.width, inch.rows.ply_thickness, inch.rows.value], ["10", "1", "0.0072", "2000"]);
  assert.match(inch.note ?? "", /^Not read: 250 x 25 mm, 10 kN \(SI units\)\. This coupon is stated in in, psi and lbf/);
  // a message that switches a blank coupon to inches says what it left unread
  const switched = applyMessage(blankForm(), "a 10 x 1 inch strip of IM7/8552 [0/90]2s with a 6 mm hole");
  assert.equal(switched.rows.units, "in-psi");
  assert.equal(switched.rows.hole_diameter, undefined);
  assert.match(switched.note ?? "", /Not read: 6 mm \(SI units\)/);
  // nothing in the other system's units: no note, as before
  assert.equal(applyMessage(blankForm(), "Open-hole tension, IM7/8552, [45/0/-45/90]s, 36 x 250 mm, 6 mm hole, 1 mm pull").note, null);
});

test("a dog-bone's narrow section, fillets and outer radius and the strain measurement are read without a model (ADR-0062 amendment 2)", () => {
  const pick = (text: string, units?: string) => {
    const { rows } = readMessage(text, units);
    return Object.fromEntries(["narrow_width", "narrow_length", "radius", "outer_radius", "strain_device", "strain_length", "length", "width"]
      .filter((k) => rows[k] !== undefined).map((k) => [k, rows[k]]));
  };
  assert.deepEqual(pick("narrow width 13, fillet radius 76"), { narrow_width: "13", radius: "76" });
  assert.deepEqual(pick("narrow section 13 x 57 mm, 76 mm fillets, 165 x 19 mm"),
    { narrow_width: "13", narrow_length: "57", radius: "76", length: "165", width: "19" }, "the narrow section is not the coupon's size");
  assert.deepEqual(pick("narrow length = 33 mm, outer radius 25"), { narrow_length: "33", outer_radius: "25" });
  assert.deepEqual(pick("narrow section 6 mm wide"), { narrow_width: "6" });
  assert.deepEqual(pick("extensometer, gauge length 50 mm"), { strain_device: "extensometer", strain_length: "50" });
  assert.deepEqual(pick("50 mm extensometer"), { strain_device: "extensometer", strain_length: "50" });
  assert.deepEqual(pick("strain gage 5 mm"), { strain_device: "strain gauge", strain_length: "5" });
  assert.deepEqual(pick("gage length 2 in", "in-psi"), { strain_length: "2" });
  assert.deepEqual(readMessage("narrow width 13, fillet radius 76").understood, ["narrow width 13 mm", "fillet radius 76 mm"]);
  assert.equal(readMessage("radius 76").rows.radius, undefined, "a bare radius may be a hole's: only a fillet's is read");
  assert.equal(readMessage("pulled 1 mm with a 25 mm extensometer").rows.value, "1");
});

test("a layup as written is read whole, brackets or none, and nothing else is (ADR-0088 amendment 7)", () => {
  assert.deepEqual(parseWrittenLayup("0, 90, 90, 0"), { plies: [0, 90, 90, 0], symmetric: false });
  assert.deepEqual(parseWrittenLayup("45/-45/0"), { plies: [45, -45, 0], symmetric: false });
  assert.deepEqual(parseWrittenLayup("[0/90]2s"), { plies: [0, 90, 0, 90], symmetric: true });
  assert.deepEqual(parseWrittenLayup("\u221230, 30"), { plies: [-30, 30], symmetric: false });
  for (const text of ["", "quasi-isotropic", "[0/90]s with a core", "0 and 90", Array(21).fill("0").join(",")]) assert.equal(parseWrittenLayup(text), null, text);
});

test("a switch of units is a short request that names the system after its verb; a setup stated with a unit is not one (ADR-0055 amendment 4)", () => {
  for (const text of ["switch to inches", "use psi", "restate in m-Pa", "work in US units", "change the units to inches", "convert everything to metric"])
    assert.equal(isSwitchRequest(text), true, text);
  for (const text of ["Use IM7/8552 at 100 MPa, a 300 mm by 25 mm strip", "use 4 mm elements", "change it to 30 mm", "in inches and psi",
    "A strip 200 mm long, E1 140 GPa, E2 10 GPa, stresses in MPa; refining the mesh would not change the answers."]) assert.equal(isSwitchRequest(text), false, text);
});

test("the size, the supports' distance and a load per unit of width are read from plain words (ADR-0055 amendment 4)", () => {
  const { rows, understood } = readMessage("A strip 180 mm long and 30 mm wide rests on two supports 120 mm apart");
  assert.deepEqual([rows.length, rows.width, rows.span], ["180", "30", "120"]);
  assert.deepEqual(understood, ["length 180 mm", "width 30 mm", "span 120 mm"]);
  assert.deepEqual([readMessage("a length of 140 mm").rows.length, readMessage("width: 22 mm").rows.width], ["140", "22"]);
  assert.deepEqual([readMessage("rollers placed 64 mm apart").rows.span, readMessage("span of 64").rows.span], ["64", "64"]);
  // a tab's, a hole's or a narrow section's size is not the coupon's
  assert.equal(readMessage("tabs 40 mm long").rows.length, undefined);
  assert.equal(readMessage("a hole 6 mm wide").rows.width, undefined);
  assert.deepEqual(readMessage("narrow section 6 mm wide").rows.width, undefined);
  // a load per unit of width is not the force: the total written beside it is, or the load times the width stated
  const across = readMessage("30 mm wide, loaded with 2 N per mm of width");
  assert.deepEqual([across.rows.control, across.rows.value], ["force", "60"]);
  assert.ok(across.understood.includes("60 N force (2 N per mm of width times the 30 mm width)"), across.understood.join("; "));
  const total = readMessage("a line load of 3 N/mm, 45 N in total, 15 mm wide");
  assert.deepEqual([total.rows.value, total.understood.at(-1)], ["45", "45 N force (3 N per mm of width, the total written)"]);
  assert.equal(readMessage("a total of 2 kN, or 50 N per mm").rows.value, "2000");
  assert.equal(readMessage("loaded with 2 N per mm of width").rows.value, undefined, "with no width or total, no force rather than a wrong one");
  assert.deepEqual([readMessage("pulled to 7 kN").rows.value, readMessage("a 250 N load, 25 mm wide").rows.value], ["7000", "250"]);
});

test("the chat asks in order and reaches the review only when every step has its rows", () => {
  const blank = { ...blankForm(), date: "2026-10-29" };
  assert.equal(nextStep(blank), "test");
  assert.equal(nextStep({ ...blank, test: "unnotched tension" }), "material");
  const example = exampleForm("2026-10-29");
  assert.equal(nextStep(example), "name"); // the engineer's name is theirs to give
  assert.equal(nextStep({ ...example, filled_by: "A. Engineer" }), "review");
  assert.deepEqual(missingIn("geometry", { ...example, test: "four-point bending", tab_length: "" }), ["span", "load_span"]);
  assert.deepEqual(missingIn("geometry", { ...example, test: "open-hole tension" }), ["hole_diameter"]);
  // the tension screen's chat asks a bending coupon its length, width and span, never a tab length: it has no tabs (ADR-0089 amendment 10)
  const strip = { ...blank, test: "three-point bending", length: "", width: "", span: "", tab_length: "" };
  assert.deepEqual(missingIn("geometry", strip, true), ["length", "width", "span"]);
  assert.deepEqual(missingIn("geometry", { ...strip, length: "80", width: "15", span: "64" }, true), []);
  assert.deepEqual(missingIn("layup", { ...example, library: "" }), ["ply_thickness"]); // own constants carry no ply thickness
  // the tension screen's chat asks an own material for its constants only: the package names it and writes its source (ADR-0090 amendment 3)
  const own = { ...example, library: "", own_name: "", own_source: "", own_E1: "80000", own_E2: "80000", own_G12: "5100", own_nu12: "0.06" };
  assert.deepEqual(missingIn("material", own, true), []);
  assert.deepEqual(missingIn("material", own), ["own_name", "own_source"]);
});

test("a blocked row leads back to the step that asks for it", () => {
  assert.equal(stepOfKey("length"), "geometry");
  assert.equal(stepOfKey("ply_7"), "layup");
  assert.equal(stepOfKey("own_E1"), "material");
  assert.equal(stepOfKey("G23"), "shear");
  assert.equal(stepOfKey("filled_by"), "name");
  assert.equal(stepOfKey("material_code"), null); // the codes are derived (ADR-0038 amendment 1); an override lives on the full form only
  assert.equal(stepOfKey("name_part"), null); // only the full form has the Abaqus names
});

test("the chat fills the same values the full form sends, and the summary shows only what is stated", () => {
  const example: StudioForm = { ...exampleForm("2026-10-29"), filled_by: "A. Engineer" };
  const typed = { ...blankForm(), date: "2026-10-29", filled_by: "A. Engineer", ...readMessage("unnotched tension IM7/8552 [45/0/-45/90]s 250 x 25 mm 56 mm tabs 1 mm pull").rows,
    size_from: example.size_from, G13: example.G13, G23: example.G23, material_code: example.material_code };
  assert.deepEqual(buildValues(typed), buildValues({ ...example, notes: "", standard: "none" }));
  const lines = Object.fromEntries(couponLines(example));
  assert.equal(lines.Layup, "[45/0/-45/90]s, 8 plies");
  assert.equal(lines.Size, "250 × 25 mm, 56 mm tabs");
  assert.equal(Object.fromEntries(couponLines(blankForm())).Material, "");
  assert.ok(libraryConstants("im7-8552")!.G12 > 0);
});

test("the summary and the labels follow the coupon's units, and the Units row leads back to the first question", () => {
  const lines = Object.fromEntries(couponLines(exampleForm("2026-10-29")));
  assert.equal(lines.Units, "mm, MPa and N");
  const inches = { ...blankForm("in-psi"), test: "unnotched tension", length: "10", width: "1", tab_length: "2.2", control: "force", value: "2000" };
  const inchLines = Object.fromEntries(couponLines(inches));
  assert.equal(inchLines.Units, "in, psi and lbf");
  assert.equal(inchLines.Size, "10 × 1 in, 2.2 in tabs");
  assert.equal(inchLines.Load, "2000 lbf force");
  assert.equal(labelOf("length"), "Length, tabs included (mm)");
  assert.equal(labelOf("length", "in-psi"), "Length, tabs included (in)");
  assert.equal(labelOf("own_E1", "in-ksi"), "E1 (ksi)");
  assert.equal(labelOf("G13", "m-Pa"), "G13 (Pa)");
  assert.equal(labelOf("value", "in-psi"), "Amount");
  assert.equal(stepOfKey("units"), "test");
  assert.ok(DIMENSIONED_KEYS.includes("length") && DIMENSIONED_KEYS.includes("own_F6") && !DIMENSIONED_KEYS.includes("element_size"));
});

test("a message is read in the coupon's units: inches and pounds for a coupon stated in in-psi", () => {
  const { rows, understood } = readMessage("unnotched tension, 10 x 1 in, 2.2 in tabs, 0.25 in hole, pulled 0.04 in", "in-psi");
  assert.deepEqual([rows.length, rows.width, rows.tab_length, rows.hole_diameter, rows.control, rows.value], ["10", "1", "2.2", "0.25", "displacement", "0.04"]);
  assert.ok(understood.includes("length 10 in") && understood.includes("0.04 in displacement"));
  assert.deepEqual([readMessage("2 kips", "in-psi").rows.control, readMessage("2 kips", "in-psi").rows.value], ["force", "2000"]);
  assert.equal(readMessage("500 lbf", "in-ksi").rows.value, "500");
  assert.equal(readMessage('10" x 1"', "in-psi").rows.length, "10");
  assert.equal(readMessage("0.25 x 0.025 m, 0.056 m tabs", "m-Pa").rows.tab_length, "0.056");
  assert.equal(readMessage("250 x 25 mm", "in-psi").rows.length, undefined); // a number in another system is not read as inches
  assert.equal(readMessage("10 x 1 in", "mm-MPa").rows.length, undefined);
});

test("naming another system switches the coupon when nothing dimensioned is stated, and refuses the message once it is", () => {
  assert.equal(unitsNamed("in inches and psi"), "in-psi");
  assert.equal(unitsNamed("use ksi"), "in-ksi");
  assert.equal(unitsNamed("metres and pascals"), "m-Pa");
  assert.equal(unitsNamed("back to mm"), null); // a bare mm or in is not a statement of the system
  assert.equal(unitsNamed("in millimetres"), "mm-MPa");
  const blank = { ...blankForm(), date: "2026-10-29" };
  const fresh = applyMessage(blank, "unnotched tension, IM7/8552, 10 x 1 inch, 2.2 in tabs, 0.04 in pull");
  assert.equal(fresh.rows.units, "in-psi");
  assert.deepEqual([fresh.rows.length, fresh.rows.tab_length, fresh.rows.value, fresh.rows.element_size], ["10", "2.2", "0.04", blankForm("in-psi").element_size]);
  assert.equal(fresh.understood[0], "units: in, psi and lbf");
  assert.equal(fresh.note, null);
  const stated = { ...exampleForm("2026-10-29"), filled_by: "A. Engineer" };
  const refused = applyMessage(stated, "pull it 0.04 inches");
  assert.deepEqual(refused.rows, {});
  assert.match(refused.note ?? "", /names in, psi and lbf, but this coupon is stated in mm, MPa and N/);
  const switched = applyMessage(stated, "switch to inches and psi");
  assert.equal(switched.rows.units, "in-psi");
  assert.equal(switched.rows.length, ""); // the mm numbers do not survive: the page converts nothing
  assert.equal(switched.rows.G13, "");
  assert.match(switched.note ?? "", /cleared Length, tabs included, Width, Tab length/);
  assert.equal(applyMessage(stated, "make it [0/90]2s").rows.ply_1, "0"); // no system named: read as before
  const { form, cleared } = switchUnits(stated, "m-Pa");
  assert.equal(form.units, "m-Pa");
  assert.equal(form.element_size, "0.002");
  assert.ok(cleared.includes("length") && cleared.includes("value") && !cleared.includes("ply_1"));
  assert.deepEqual(switchUnits(stated, "furlongs"), { form: stated, cleared: [] });
});

test("the library's constants and the chips come per system from the engine's table", () => {
  const mm = libraryConstants("im7-8552")!, psi = libraryConstants("im7-8552", "in-psi")!, ksi = libraryConstants("im7-8552", "in-ksi")!;
  assert.ok(Math.abs(mm.G12 - 4688.43) < 0.01);
  assert.ok(Math.abs(psi.G12 - 680000) < 1); // 4688.43 MPa is 0.68 Msi
  assert.ok(Math.abs(ksi.G12 - 680) < 1e-3);
  assert.ok(Math.abs(libraryThickness({ ...blankForm("in-psi"), library: "im7-8552" })! - 0.0072) < 1e-9);
  assert.equal(libraryThickness({ ...blankForm(), library: "im7-8552" }), 0.18288);
  assert.equal(libraryThickness(blankForm()), null);
  for (const units of ["mm-MPa", "m-Pa", "in-psi", "in-ksi"]) {
    assert.ok(SIZE_CHIPS[units].rows.length && LOAD_CHIPS[units].length === 3 && PUSH_CHIPS[units].length === 3, units);
  }
  assert.equal(LOAD_CHIPS["in-psi"][2].value, "2000");
});

test("one ply's angle is read by its number, its mirror with it, and a number that is not an angle is not (ADR-0121 amendment 5)", () => {
  const form = exampleForm("2026-11-20"); // [45/0/-45/90]s
  assert.deepEqual(applyMessage(form, "change ply 3 to 30 degrees"), { rows: { ply_3: "30" }, understood: ["ply 3: 30° and its mirror, ply 6"], note: null });
  assert.deepEqual(applyMessage(form, "ply 6 = -30°").rows, { ply_3: "-30" }); // the mirror of ply 3 in eight
  for (const text of ["stress in ply 3 at element 120", "ply 9 to 30", "ply 3 to 95", "change ply 3 to 30 mm", "show me ply 4"])
    assert.deepEqual(applyMessage(form, text).rows, {}, text);
});
