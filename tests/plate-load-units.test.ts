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
    near(force(text), 2.5 * newton / metre * 0.3, text);
    near(force(text, inches), Number((2.5 * newton / metre * 12 * IN / LBF).toPrecision(12)), text);
    near(force(`push the top edge with ${said}`), -2.5 * newton / metre * 0.2, said); // the top edge along the 200 mm width
  }
  for (const said of ["2 kN·cm^-1", "2 kN cm-1", "2 kN/(cm)", "2kN/cm", "2-kN/cm", "2 kN a cm", "2 (kN/cm)", "2 kilo-newtons per centimetre"]) near(force(`pull the right edge with ${said}`), 60000, said);
  near(force("pull the right edge with 20 pli"), 20 * LBF / IN * 0.3, "pli");
});

test("the line shows how a load per length became the total", () => {
  assert.deepEqual(read("pull the right edge with 2 kN/cm", { ...plate, length: "250" })?.done, ["Edge-Right: force of 50000 N along x (tension), 2 kN/cm on 250 mm = 50 kN in total"]);
  assert.deepEqual(read("push the right edge down with 1,200 N/m")?.done, ["Edge-Right: force of -360 N along z, 1200 N/m on 300 mm = 360 N in total"]);
  assert.deepEqual(read("pull the right edge with 20 lb/in", inches)?.done, ["Edge-Right: force of 240 lbf along x (tension), 20 lbf/in on 12 in = 240 lbf in total"]);
  // of the other system, the total is said in the plate's own unit
  assert.match(read("pull the right edge with 10 lb/in")!.done[0], /, 10 lbf\/in on 300 mm = 525\.38050486 N in total$|, 10 lbf\/in on 300 mm = 525\.3805\d* N in total$/);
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

test("what follows a number is read whole", () => {
  for (const [after, is] of [[" kn/cm", "per length"], [" kn", "force"], [" kn/m2", "stress"], [" n·m", "moment"], [" in along x", "length"], [" in tension", "none"], [" in x", "none"], [" on the edge", "none"], ["", "none"],
    [" kn/cm/s", "unknown"], [" n per mm per mm", "unknown"], [" kg", "unknown"], [" per mm", "unknown"], [" per edge", "none"], [" deg", "angle"]] as const) assert.equal(unitAfter(after).read.is, is, after);
});
