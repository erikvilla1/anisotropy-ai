import { test } from "node:test";
import assert from "node:assert/strict";
import { blankForm, buildValues, exampleForm, type StudioForm } from "../lib/studio-form";
import {
  applyMessage, couponLines, DIMENSIONED_KEYS, labelOf, layupNotation, layupRows, libraryConstants, libraryThickness, LOAD_CHIPS, missingIn, nextStep, parseLayup,
  isSwitchRequest, otherSystemNote, otherSystemValues, parseWrittenLayup, PUSH_CHIPS, readMessage, SIZE_CHIPS, statedSystem, stepOfKey, switchUnits,
  unitsNamed, caseLayups, writtenLayups,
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
  // a message whose sizes mix the two systems keeps the coupon's own, guessing nothing from a word or a count (ADR-0061 amendment 2), and
  // says what it left unread
  const mixed = applyMessage(blankForm(), "a 10 x 1 inch strip of IM7/8552 [0/90]2s with a 6 mm hole");
  assert.equal(mixed.rows.units, undefined);
  assert.equal(mixed.rows.hole_diameter, "6");
  assert.match(mixed.note ?? "", /Not read: 10 x 1 inch \(US units\)/);
  // one that is all in inches switches a blank coupon, and says what it left unread
  const switched = applyMessage(blankForm(), "a 10 x 1 inch strip of IM7/8552 [0/90]2s, ply thickness 0.0072 in");
  assert.equal(switched.rows.units, "in-psi");
  assert.deepEqual([switched.rows.length, switched.rows.width, switched.rows.ply_thickness], ["10", "1", "0.0072"]);
  // nothing in the other system's units: no note, as before
  assert.equal(applyMessage(blankForm(), "Open-hole tension, IM7/8552, [45/0/-45/90]s, 36 x 250 mm, 6 mm hole, 1 mm pull").note, null);
});

/** Every length and force unit an engineer types, by system: the coupon's own is the one its rows are read in. */
const LENGTH_UNITS: Record<string, string[]> = {
  "mm-MPa": ["mm", "millimetres"], "m-Pa": ["m", "metres"], "in-psi": ["in", "inches", '"'], "in-ksi": ["in", "inches", '"'],
};
const ALL_LENGTHS = ["mm", "millimetres", "cm", "centimetres", "m", "metres", "in", "inches", '"', "ft", "feet"];
const ALL_FORCES: Record<string, string[]> = { SI: ["N", "kN", "newtons", "kilonewtons"], US: ["lbf", "lbs", "kip", "kips"] };
const SYSTEMS = ["mm-MPa", "m-Pa", "in-psi", "in-ksi"];
/** The rows a sentence states a length in, each with the words around the number. */
const LENGTH_ROWS: [string, (v: string) => string][] = [
  ["length", (v) => `a coupon ${v} long`], ["width", (v) => `the coupon is ${v} wide`], ["tab_length", (v) => `tabs ${v}`],
  ["tab_length", (v) => `${v} tabs`], ["hole_diameter", (v) => `a ${v} hole`], ["span", (v) => `span of ${v}`],
  ["ply_thickness", (v) => `ply thickness ${v}`], ["value", (v) => `a ${v} pull`], ["value", (v) => `displacement of ${v}`],
];

test("no number is read in a unit other than its own: every row, every unit, every system (ADR-0061 amendment 2)", () => {
  for (const units of SYSTEMS) {
    const own = LENGTH_UNITS[units];
    const blank = { ...blankForm(units), units };
    const stated = { ...blank, length: "9", width: "8" };
    for (const [key, words] of LENGTH_ROWS) {
      for (const unit of ALL_LENGTHS) {
        const typed = unit === '"' ? `0.56"` : `0.56 ${unit}`;
        const text = words(typed);
        const read = readMessage(text, units).rows;
        if (own.includes(unit)) {
          assert.equal(read[key], "0.56", `${units}: "${text}" is read in the coupon's own unit`);
          assert.equal(otherSystemNote(text, units), null, `${units}: "${text}" leaves nothing unread`);
        } else {
          // 0.56 cm is never 0.56 mm, 0.56 in never 0.56 mm: the number is left unread, and the chat names it as typed
          assert.ok(!Object.values(read).includes("0.56"), `${units}: "${text}" read ${JSON.stringify(read)}`);
          assert.ok(otherSystemNote(text, units)?.startsWith(`Not read: ${typed}`), `${units}: "${text}" is said unread`);
          assert.equal(applyMessage(stated, text).rows[key], undefined, `${units}: "${text}" changes no row of a stated coupon`);
        }
        // on a blank coupon a message may restate the system, and then its number is read in that system's own unit, never relabelled
        const onBlank = applyMessage(blank, text).rows;
        if (onBlank[key] === "0.56") assert.ok(LENGTH_UNITS[onBlank.units ?? units].includes(unit), `${units}: "${text}" read ${JSON.stringify(onBlank)}`);
      }
    }
    for (const [system, forces] of Object.entries(ALL_FORCES)) {
      for (const unit of forces) {
        const text = `pull it with 12 ${unit}`;
        const read = readMessage(text, units).rows;
        if (system === (units.startsWith("in-") ? "US" : "SI")) {
          const thousand = /^k/.test(unit);
          assert.equal(read.value, thousand ? "12000" : "12", `${units}: "${text}"`);
        } else {
          assert.equal(read.value, undefined, `${units}: "${text}" read ${JSON.stringify(read)}`);
          assert.match(otherSystemNote(text, units) ?? "", new RegExp(`^Not read: 12 ${unit} \\((?:SI|US) units\\)`));
        }
      }
    }
  }
});

test("a message whose sizes and loads mix the two systems keeps the coupon's system, and a strength's unit restates nothing (ADR-0061 amendment 2)", () => {
  // sizes and loads in mm and kN, a ply thickness in inches, strengths in ksi: neither system is guessed, the coupon's own is kept
  const text = "a 250 mm by 25 mm strip with 56 mm tabs, cured ply thickness 0.0072 in, F1t = 362.69 ksi, pulled with 13.35 kN";
  assert.equal(statedSystem(text, "mm-MPa"), null);
  assert.equal(statedSystem(text, "in-psi"), null);
  for (const units of SYSTEMS) assert.equal(applyMessage({ ...blankForm(units), units }, text).rows.units, undefined, units);
  const mm = applyMessage(blankForm(), text);
  assert.deepEqual([mm.rows.length, mm.rows.width, mm.rows.tab_length, mm.rows.value, mm.rows.ply_thickness], ["250", "25", "56", "13350", undefined]);
  assert.match(mm.note ?? "", /^Not read: 0\.0072 in \(US units\)/);
  // the same message on a coupon in inches: only the ply thickness is in its units; the sizes and the force are left unread and named
  const inch = applyMessage({ ...blankForm("in-psi"), units: "in-psi" }, text);
  assert.deepEqual(Object.keys(inch.rows).filter((key) => DIMENSIONED_KEYS.includes(key)), ["ply_thickness"]);
  assert.equal(inch.rows.ply_thickness, "0.0072");
  assert.match(inch.note ?? "", /^Not read: 250 mm by 25 mm, 56 mm, 13\.35 kN \(SI units\)/);
  // sizes all in one system: that system, whatever a strength is written in
  assert.equal(statedSystem("a 250 x 25 mm strip, F1t = 362 ksi", "mm-MPa"), "mm-MPa");
  assert.equal(statedSystem("a 250 x 25 mm strip, F1t = 362 ksi", "in-psi"), "mm-MPa");
  assert.equal(statedSystem("a 10 x 1 in strip, F1t = 2500 MPa", "in-ksi"), "in-ksi");
  assert.equal(applyMessage(blankForm(), "a 250 x 25 mm strip, F1t = 362 ksi").rows.units, undefined);
  // no length or force: the system the message names, as before
  assert.equal(statedSystem("use ksi", "mm-MPa"), "in-ksi");
  // a unit of the same system other than the coupon's own is left unread, never read as the coupon's
  const cm = applyMessage(blankForm(), "tabs 5.6 cm, 250 mm long");
  assert.deepEqual([cm.rows.tab_length, cm.rows.length], [undefined, "250"]);
  assert.equal(cm.note, "Not read: 5.6 cm. This coupon is stated in mm, MPa and N, and the page converts nothing: give it in those units.");
  // a size whose two numbers carry different units is two values
  assert.deepEqual(otherSystemValues("250 mm x 1 in", "mm-MPa").values, ["1 in"]);
});

test("a material's strength or modulus with its value is no test asked for (ADR-0061 amendment 2)", () => {
  const testOf = (text: string) => readMessage(text).rows.test;
  assert.equal(testOf("IM7/8552, strengths F1t = 362.69 ksi, F2c = 41.44 ksi, in-plane shear 13.22 ksi, ASTM D3039"), "unnotched tension");
  assert.equal(testOf("in-plane shear 13.22 ksi"), undefined);
  assert.equal(testOf("compressive strength = 1500 MPa, a 250 x 25 mm tension coupon"), "unnotched tension");
  assert.equal(testOf("tensile modulus of 160 GPa, shear modulus G12 = 5.2 GPa, three-point bending"), "three-point bending");
  assert.equal(testOf("interlaminar shear strength 90 MPa, D3039"), "unnotched tension");
  // the test's own words still name it
  assert.equal(testOf("I want the tension modulus of three laminates"), "unnotched tension");
  assert.equal(testOf("a compression test at 100 MPa"), "unnotched compression");
  assert.equal(testOf("an in-plane shear test"), "in-plane shear");
  assert.equal(testOf("I need the compressive strength of this laminate"), "unnotched compression");
});

test("phrasings the rewording bank found are read right: a holed strip pulled, a run-on span, a ply's thickness, the supports' names (ADR-0121 amendment 18)", () => {
  const testOf = (text: string) => readMessage(text).rows.test;
  // a strip pulled with a hole through it is the open-hole test, however its test is named; one said to be unnotched stays plain
  assert.equal(testOf("a strip 250 mm x 32 mm, a 5 mm hole at its centre, loaded in tension to 11 kN"), "open-hole tension");
  assert.equal(testOf("a notched tension test, hole diameter 6.35 mm"), "open-hole tension");
  assert.equal(testOf("a tensile coupon, Ø6 at mid-length"), "open-hole tension");
  assert.equal(testOf("an unnotched tension coupon; the grips have a 6 mm hole"), "unnotched tension");
  assert.equal(testOf("a tension coupon with no hole"), "unnotched tension");
  assert.equal(testOf("a V-notched beam shear test"), "in-plane shear", "a notched shear beam is no open hole");
  // a number already a named size's is not the span
  assert.equal(readMessage("ply thickness 0.25 mm span 88 mm").rows.span, "88");
  assert.equal(readMessage("each ply 0.15 mm span 96 mm").rows.span, "96");
  assert.equal(readMessage("an 88 mm span, 0.25 mm plies").rows.span, "88");
  // a ply's thickness however it is put
  for (const text of ["0.2 mm per ply", "ply thickness 0.2 mm", "0.2 mm plies", "plies 0.2 mm thick", "each ply 0.2 mm", "plies of 0.2 mm", "0.2 mm thick plies"])
    assert.equal(readMessage(`[0/90]2s, ${text}`).rows.ply_thickness, "0.2", text);
  assert.equal(readMessage("2 mm thick, 16 plies").rows.ply_thickness, undefined, "a laminate's thickness is no ply's");
  // the supports by the names engineers give them
  for (const text of ["resting on two pins 64 mm apart", "between two knife edges 64 mm apart", "on two cylinders 64 mm apart", "simply supported over 64 mm"])
    assert.equal(readMessage(text).rows.span, "64", text);
});

test("a coupon with no test yet takes the test its statement makes without naming it; one with a test keeps it (ADR-0121 amendment 18)", () => {
  const blank = { ...blankForm(), date: "" };
  assert.equal(applyMessage(blank, "a strip on two rollers 64 mm apart, 150 N at mid-span").rows.test, "three-point bending");
  assert.equal(applyMessage(blank, "a strip 250 mm x 25 mm, pulled to 10 kN").rows.test, "unnotched tension");
  assert.equal(applyMessage(blank, "a strip 250 mm x 36 mm, a 6 mm hole, pulled to 10 kN").rows.test, "open-hole tension");
  assert.equal(applyMessage(blank, "250 mm x 25 mm, 10 kN").rows.test, undefined, "no supports and no pull: no test");
  assert.equal(applyMessage(blank, "two supports 88 mm apart, two loading noses 24 mm apart").rows.test, undefined, "two noses: four-point, asked");
  assert.deepEqual(applyMessage(blank, "simply supported over 88 mm").understood.slice(0, 2), ["test: three-point bending", "span 88 mm"]);
  for (const test of ["open-hole tension", "four-point bending"]) {
    const kept = { ...blankForm(), date: "", test };
    assert.equal(applyMessage(kept, "pull it 1 mm").rows.test, undefined, test);
    assert.equal(applyMessage(kept, "span of 64").rows.test, undefined, test);
  }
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
  // said in words too (ADR-0088 amendment 11)
  for (const said of ["2 N for each mm of width", "2 N for every millimetre", "2 N every mm"]) {
    assert.deepEqual(readMessage(`30 mm wide, loaded with ${said}`).rows.value, "60", said);
  }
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

test("a message of several layups reads none of them, and the chat names them (ADR-0144 amendment 13)", () => {
  const form = { ...blankForm(), date: "2026-12-09" };
  const text = "A strip 200 mm long and 20 mm wide. Layups: a. [0/90]2s; b. [30/-30]2s; c. [±45/0₂/±45/0₄/±45/90₂/±45/0₄/±45/0₂]s, "
    + "a layup longer than the form's rows. What I need, for each layup: the largest stress.";
  // every layup written whole counts, once each and in the message's order, however many plies it has
  assert.deepEqual(writtenLayups(text), ["[0/90]2s", "[30/-30]2s", "[±45/0₂/±45/0₄/±45/90₂/±45/0₄/±45/0₂]s"]);
  assert.deepEqual(writtenLayups("[0/90]2s, that is [0/90/0/90]s"), ["[0/90]2s"]);
  assert.deepEqual(caseLayups(text), writtenLayups(text));
  const read = applyMessage(form, text);
  assert.equal(read.rows.ply_1, undefined);
  assert.equal(read.rows.symmetric, undefined);
  assert.equal(read.understood.some((line) => line.startsWith("layup")), false);
  assert.deepEqual([read.rows.length, read.rows.width], ["200", "20"]); // the rest of the message is read as before
  assert.match(read.note ?? "", /^Layups not read: \[0\/90\]2s, \[30\/-30\]2s, \[±45/);
  assert.match(read.note ?? "", /holds one layup at a time/);
  // several layups are cases however they are listed: with "each" or "both", "for all three", "layups a to d", a table
  assert.deepEqual(caseLayups("[0/90]2s and [45/-45]2s, both pulled with 5 kN"), ["[0/90]2s", "[45/-45]2s"]);
  assert.deepEqual(caseLayups("Pull [0/90]2s, [30/-30]2s and [0/±45/90]s with 5 kN and give me the largest stress for all three."),
    ["[0/90]2s", "[30/-30]2s", "[0/±45/90]s"]);
  assert.deepEqual(caseLayups("Layups a to d: a [0/90]2s, b [30/-30]2s, c [0/±45/90]s, d [90/0]2s. Report the largest stress."),
    ["[0/90]2s", "[30/-30]2s", "[0/±45/90]s", "[90/0]2s"]);
  assert.deepEqual(caseLayups("| Layup | Force |\n| --- | --- |\n| [0/90]2s | 5 kN |\n| [30/-30]2s | 4 kN |\nGive the largest stress."),
    ["[0/90]2s", "[30/-30]2s"]);
  // one layup changed into another is one case, and one layup is read as before
  for (const change of ["change the layup from [0/90]2s to [45/-45]2s", "make it [45/-45]2s instead of [0/90]2s", "[0/90]2s → [45/-45]2s",
    "replace [0/90]2s with [45/-45]2s and run it"]) assert.deepEqual(caseLayups(change), [], change);
  assert.equal(applyMessage(form, "change the layup from [0/90]2s to [45/-45]2s").rows.ply_1, "0");
  assert.equal(applyMessage(form, "[45/0/-45/90]s, each ply 0.125 mm").rows.ply_1, "45");
  assert.equal(applyMessage(form, "[45/0/-45/90]s, each ply 0.125 mm").note, null);
});
