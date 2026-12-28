import { test } from "node:test";
import assert from "node:assert/strict";
import { unitAfter } from "../lib/load-units";
import { readPlateEdit } from "../lib/plate-edits";
import { blankForm, type StudioForm } from "../lib/studio-form";
import { emptyPlate, PLATE_TEST } from "../lib/studio-plate";

// A load on a plate keeps its unit (ADR-0101 amendment 20). Every right answer here is from the units' definitions, not from the code.
const LBF = 4.4482216152605, IN = 0.0254;
const plate: StudioForm = { ...blankForm(), test: PLATE_TEST, width: "200", length: "300", hole_diameter: "20", tab_length: "40" };
const inches: StudioForm = { ...plate, units: "in-psi", width: "8", length: "12", hole_diameter: "0.8", tab_length: "1.6" };
const read = (text: string, form = plate) => readPlateEdit(text, form, emptyPlate());
const force = (text: string, form = plate) => { const l = read(text, form)?.lists.loads[0]; return l?.kind === "force" ? Number(l.total) : null; };
const pressure = (text: string, form = plate) => { const l = read(text, form)?.lists.loads[0]; return l?.kind === "pressure" ? Number(l.pressure) : null; };
const near = (got: number | null, want: number, text: string) => assert.ok(got !== null && Math.abs(got - want) <= 1e-9 * Math.abs(want), `${text}: ${got}, not ${want}`);
/** read, not done, and said why */
const asked = (text: string, why: RegExp, form = plate) => { const edit = read(text, form); assert.deepEqual(edit?.done, [], text); assert.match(edit!.notes[0], why, text); };

const FORCES: Record<string, number> = { kN: 1e3, N: 1, MN: 1e6, daN: 10, lb: LBF, lbf: LBF, kip: 1e3 * LBF, kgf: 9.80665, newtons: 1, kilonewtons: 1e3, pounds: LBF };
const LENGTHS: Record<string, number> = { mm: 1e-3, cm: 1e-2, m: 1, in: IN, inch: IN, ft: 12 * IN, metre: 1, millimeter: 1e-3 };

test("a load per length on a straight edge is the load times that edge's length, however it is written", () => {
  for (const [f, newton] of Object.entries(FORCES)) for (const [l, metre] of Object.entries(LENGTHS)) for (const joined of ["/", " / ", " per ", " for each ", " for every ", " every ", " on each ", " per linear "]) {
    const said = `2.5 ${f}${joined}${l}`, text = `pull the right edge with ${said}`; // the right edge runs along the 300 mm, or 12 in, length
    if (l === "in" && /each|every/.test(joined)) { asked(text, /each in|every in/); continue; } // "each in" at the end of the words may be a way, not a length
    near(force(text), 2.5 * newton / metre * 0.3, text);
    near(force(text, inches), Number((2.5 * newton / metre * 12 * IN / LBF).toPrecision(12)), text);
    near(force(`push the top edge with ${said}`), -2.5 * newton / metre * 0.2, said); // the top edge along the 200 mm width
  }
  for (const said of ["2 kN·cm^-1", "2 kN cm-1", "2 kN/(cm)", "2kN/cm", "2-kN/cm", "2 kN a cm", "2 (kN/cm)", "2 kilo-newtons per centimetre", "2 kN_per_cm", "2 kN per_cm", "2_kN/cm"]) near(force(`pull the right edge with ${said}`), 60000, said);
  near(force("pull the right edge with 20 pli"), 20 * LBF / IN * 0.3, "pli");
});

test("the line shows how a load per length became the total", () => {
  assert.deepEqual(read("pull the right edge with 2 kN/cm", { ...plate, length: "250" })?.done, ["Edge-Right: force of 50000 N along x (tension), 2 kN/cm on 250 mm = 50 kN in total, kept as it is if the plate's size changes later, on the whole right edge (250 mm)"]);
  assert.deepEqual(read("push the right edge down with 1,200 N/m")?.done, ["Edge-Right: force of -360 N along z, 1200 N/m on 300 mm = 360 N in total, kept as it is if the plate's size changes later, on the whole right edge (300 mm)"]);
  assert.deepEqual(read("pull the right edge with 20 lb/in", inches)?.done, ["Edge-Right: force of 240 lbf along x (tension), 20 lbf/in on 12 in = 240 lbf in total, kept as it is if the plate's size changes later, on the whole right edge (12 in)"]);
  // of the other system, the total is said in the plate's own unit
  assert.match(read("pull the right edge with 10 lb/in")!.done[0], /, 10 lbf\/in on 300 mm = 525\.3805\d* N in total, kept/);
  assert.equal(read("pull the left and top edges with 2 N/mm")?.done.length, 2); // each edge by its own length
  assert.deepEqual(read("pull the left and top edges with 2 N/mm")?.lists.loads.map((l) => (l.kind === "force" ? l.total : "")), ["-600", "400"]);
});

test("a load per length with no length to use, or not over a whole edge, is asked about and never taken as a total", () => {
  asked("push the hole along x with 2 kN/cm", /load per length, and Hole has no one length/);
  asked("push the face down with 3 kN/m", /Face has no one length/);
  asked("pull the right edge with 2 kN/cm", /the plate has no length yet/, { ...plate, length: "" });
  asked("pull the top edge with 2 kN/cm", /the plate has no width yet/, { ...plate, width: "" });
  for (const text of ["pull the right edge with 3 kN/cm over half of it", "pull the right edge with 3 kN/cm over 100 mm", "pull the right edge with a triangular load of 3 kN/cm"]) asked(text, /part of an edge, or changing along it/);
  for (const text of ["pull the right edge with a line load of 40", "put a running load of 40 N in tension on the right edge", "pull the right edge with 40 N per unit length", "apply a load of Nx = 40 on the right edge",
    "pull the right edge with 2 kN, per cm", "pull the right edge with 2 kN pr cm", "pull the right edge with 2 kN-per-cm", "pull the right edge with 2 kN of load per cm"]) asked(text, /without both its units/);
  for (const text of ["pull the right edge with 3 kN per 10 mm", "pull the right edge with 3 kN/ply", "pull the right edge with 3 kN/s", "pull the right edge with a load of 40 per mm"]) asked(text, /is not a load this page reads/);
});

test("a pressure is a pressure in any unit, on an area alone", () => {
  const P: Record<string, number> = { "kN/m2": 1e3, "kN/m²": 1e3, "kN/m^2": 1e3, "N/mm2": 1e6, "N/cm2": 1e4, "lb/in^2": LBF / IN ** 2, psf: LBF / (12 * IN) ** 2, bar: 1e5, mbar: 100, atm: 101325,
    "kN per square metre": 1e3, "lb per sq ft": LBF / (12 * IN) ** 2, "newtons per millimetre squared": 1e6, kPa: 1e3, ksi: 1e3 * LBF / IN ** 2, "kN·m^-2": 1e3 };
  for (const [unit, pascal] of Object.entries(P)) {
    near(pressure(`press the face down with 2.5 ${unit}`), Number((2.5 * pascal / 1e6).toPrecision(12)), unit);
    asked(`pull the right edge with 2.5 ${unit}`, /acts on an area, and Edge-Right is an edge/);
  }
  asked("a pressure of 500 N on the face", /500 N is a force, not a pressure/);
});

test("a unit the page does not read is asked about, never taken in the page's own", () => {
  asked("pull the right edge with 200 kg", /^200 kg is a mass, not a force\. It weighs 1961\.33 N:/);
  for (const unit of ["tons", "gf", "oz", "stone", "%", "dyn", "k", "mn", "kN/m³"]) asked(`pull the right edge with a load of 2 ${unit}`, /not a load this page reads/);
  for (const unit of ["ft", "mils", "µm", "%", "mm/mm", "mm per mm", "mm²"]) asked(`move the right edge 0.5 ${unit} along x`, /not a distance this page reads/);
  for (const unit of ["rad/m", "deg per mm", "turns"]) asked(`rotate the right edge 0.5 ${unit} about y`, /not a turn this page reads/);
  assert.equal(force("pull the right edge with 2 mN"), 0.002);
  assert.equal(force("pull the right edge with 2 MN"), 2e6);
  asked("press the face with 2 mPa", /2 mPa is not a pressure this page reads/);
});

test("a plain total stays that total", () => {
  for (const text of ["pull the right edge with 2 kN", "pull the right edge with 2 kN in total", "pull the right edge with 2 kN at an angle", "pull the right edge with a uniformly distributed load of 2 kN", "apply a load of 2000 in tension on the right edge",
    "put a force of 2000 in x on the right edge", "pull the right edge with 2 [kN]"]) assert.equal(force(text), 2000, text);
  assert.deepEqual(read("pull the left and right edges with 2 kN per edge")?.lists.loads.map((l) => (l.kind === "force" ? l.total : "")), ["-2000", "2000"]);
  near(force("apply 500 lb in tension on the right edge"), Number((500 * LBF).toPrecision(12)), "lb in tension is no moment");
});

test("one share on each edge is no load per inch: after each, an in before a direction is the word (solver review, 2026-12-27)", () => {
  const each = (text: string) => read(text)?.lists.loads.map((l) => (l.kind === "force" ? l.total : ""));
  assert.deepEqual(each("pull the left and right edges with 2 kN each in tension"), ["-2000", "2000"]);
  assert.deepEqual(each("put 500 N each in x on the left and right edges"), ["500", "500"]);
  assert.deepEqual(each("load the top and bottom edges with 3 kN each in the y direction"), ["3000", "3000"]);
  assert.deepEqual(each("push the right edge with 2 kN for each in x"), ["2000"]);
  assert.deepEqual(each("pull the left and right edges with 2 kN each way"), ["-2000", "2000"]);
  assert.deepEqual(each("pull the left and right edges with 2 kN each in opposite directions"), ["-2000", "2000"]);
  assert.deepEqual(read("move the left and right edges 1 mm each in x")?.lists.supports.map((s) => s.value), ["1", "1"]);
  // after per or a slash, and where an edge follows, an in is inches; anything else is asked
  for (const said of ["300 lb/in tension", "300 lbf per in tension", "300 lbf for each in of the edge"]) near(force(`apply ${said} in tension on the right edge`), 300 * LBF / IN * 0.3, said);
  for (const said of ["every in there", "every in", "for each in", "each in length", "every in along the edge"]) asked(`push the right edge with 2 kN ${said}`, /not a load this page reads/);
  // an "in" after each with nothing of the edge's length is the way a push acts, on two edges or more, and the line says so
  for (const said of ["each in", "each in.", "each in, please", "each in for now", "each in along x", "each in to the plate", "on each in to the plate", "each in on both edges"]) {
    const edit = read(`push the left and right edges with 2 kN ${said}`);
    assert.deepEqual(edit?.lists.loads.map((l) => (l.kind === "force" ? Math.abs(Number(l.total)) : "")), [2000, 2000], said);
    for (const line of edit!.done) assert.match(line, /"each in" read as (?:inward|a direction) on each edge and not per inch/, said);
  }
  assert.doesNotMatch(read("pull the left and right edges with 2 kN each in tension")!.done[0], /read as/);
  // on one edge, or with a pull, it is no push inward: asked
  for (const text of ["push the right edge with 300 lb each in", "pull the right edge with 300 lb each in", "pull the left and right edges with 300 lb each in"]) asked(text, /each in the total on each edge, or a load for each inch\?/);
  for (const said of ["300 lb each in of the edge", "300 lb each in of its length", "300 lb each inch"]) near(force(`pull the right edge with ${said}`), 300 * LBF / IN * 0.3, said);
  assert.equal(force("push the right edge 2 kN in"), -2000); // no moment
  asked("apply a moment of 2 kN in on the right edge", /moment is not offered/);
});

test("a move is never made a force, and a number that can be either is asked about (solver review, 2026-12-27)", () => {
  const moved = (text: string) => { const s = read(text, inches)?.lists.supports[0]; return s ? s.value : null; };
  assert.equal(moved("move the right edge 0.05 in compression"), "-0.05");
  assert.equal(moved("displace the top edge 0.05 in tension"), "0.05");
  assert.equal(moved("stretch the right edge 0.05 in tension"), "0.05");
  for (const text of ["move the right edge 0.05 in compression", "move the right edge 0.1 in x"]) asked(text, /inches, or 0\.\d+ mm\?/); // on a plate in mm it can be either
  for (const form of [plate, inches]) for (const text of ["apply 0.05 in tension at the top edge", "load the right edge 0.05 in tension", "0.05 in compression, right edge", "put 0.02 in total in x on the right edge"]) asked(text, /a distance or a force\?/, form);
  assert.equal(force("displace the right edge with a force of 2000 in x"), 2000);
});

test("a plain total is asked about only where a word near it hints at a length, a part or a share of many (solver review of 354ba99)", () => {
  for (const text of ["put a lineload of 40 N in tension on the right edge", "pull the right edge with 40 N linear", "pull the right edge with 40 N lineic"]) asked(text, /without both its units/);
  asked("put a force intensity of 2 kN in tension on the right edge", /"intensity" is not clear/);
  asked("put a load flux of 2 kN in tension on the right edge", /"flux" is not clear/);
  // the same with no unit after the number, which stands in the plate's own
  for (const name of ["density", "distribution"]) asked(`pull the right edge with a load ${name} of 40`, new RegExp(`Is 40 the total force on Edge-Right\\? "${name}" is not clear here. Say "a total force of 40 N"`));
  asked("pull with a load density on the right edge of 40 N", /"density" is not clear/);
  // the direction or the edge said between the force and its number is no other name for it
  for (const text of ["apply a force in x of 500 N to the right edge", "put a force in the x direction of 500 N on the right edge", "apply a load on the right edge of 500 N in tension"]) assert.equal(force(text), 500, text);
  for (const said of ["a running tension of 40 N", "a line tension of 40 N", "a smeared load of 40 N", "a specific load of 40 N", "a unit load of 40 N", "a stress resultant of 40 N", "a traction of 40 N", "a shear flow of 40 N", "40 N along the line", "40 N at every node",
    "40 N in total at every node", "40 N times the length", "a nodal force of 40 N"]) asked(`pull the right edge with ${said}`, /is not clear here|without both its units/);
  asked("pull the right edge with 2 kN per edge length", /not a load this page reads|without both its units/);
  // and every other word is read, listed or not
  assert.equal(force("a tensile force of 2 kN acts on the right edge"), 2000);
  for (const said of ["2 kN net", "2 kN exactly", "2 kN gradually", "2 kN until failure", "2 kN preload", "a load P of 2 kN", "a resultant of 2 kN", "2 kN apiece", "2 kN per the drawing", "2 kN per ASTM D3039", "2 kN per test plan", "2 kN in a linear elastic analysis",
    "2 kN along the line of action", "2 kN zigzag", "2 kN in traction", "2 kN over its whole length", "2 kN max", "2 kN as the first load"]) assert.equal(force(`pull the right edge with ${said}`), 2000, said);
  for (const where of ["near the corner", "at a point", "except at the corners", "by the notch"]) asked(`pull the right edge with 2 kN/cm ${where}`, /may mean another load/);
  for (const text of ["pull the right edge with 2 kN thanks", "pull the right edge with 2 kN static load", "pull the right edge with a total zigzag force of 2 kN"]) assert.equal(force(text), 2000, text);
  assert.equal(force("pull the right edge with 2 kN/cm evenly over its whole length please"), 60000);
});

test("a total said over a part of an edge, or to change along it, is asked about (VR-499)", () => {
  for (const said of ["over half of it", "on the top half", "near the corner", "in the middle", "at one end", "except the corners", "at mid-height", "on a strip", "in total over a third of it", "tapering to zero", "above the hole's centre", "on the upper part"]) {
    const edit = read(`pull the right edge with 2 kN ${said}`);
    assert.ok(edit === null || (edit.done.length === 0 && /the total on the whole of Edge-Right\?/.test(edit.notes[0])), `${said}: ${JSON.stringify(edit)}`); // null: another region is named, so the AI is asked and the API's check holds
  }
  asked("pull the middle of the right edge with 2 kN", /Is 2 kN the total on the whole of Edge-Right\? "middle"/);
  asked("pull the right edge with a load of 2000 over half of it", /Is 2000 the total .*"a total force of 2000 N on the whole edge"/);
  assert.equal(force("pull the right edge with a total force of 2 kN on the whole edge"), 2000); // what the question says to write
  for (const said of ["near failure", "above the design load now", "through the centre line", "at the end of the test"]) assert.equal(force(`pull the right edge with 2 kN ${said}`), 2000, said);
});

test("what follows a number is read whole", () => {
  for (const [after, is] of [[" kn/cm", "per length"], [" kn", "force"], [" kn/m2", "stress"], [" n·m", "moment"], [" in along x", "length"], [" in tension", "none"], [" in x", "none"], [" on the edge", "none"], ["", "none"],
    [" kn/cm/s", "unknown"], [" n per mm per mm", "unknown"], [" kg", "unknown"], [" per mm", "unknown"], [" per edge", "none"], [" each way", "none"], [" each in tension", "none"], [" each in", "none"], [" kn each in", "force"], [" kn every in", "unknown"], [" kn each in of the edge", "per length"], [" deg", "angle"]] as const) assert.equal(unitAfter(after).read.is, is, after);
});
