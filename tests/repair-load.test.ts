/** The unit of a load on a repair is never dropped (ADR-0136 amendment 16): "is it still elastic at 3 kN/cm?" was answered Yes at 3 N/mm. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { questionAnswered } from "../lib/repair-card";
import { readRepairAsk, type RepairHeld } from "../lib/repair-chat";
import { loadIn } from "../lib/repair-load";

const fixture = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/repair/${name}.json`, import.meta.url), "utf8"));
const HELD = { repair: fixture("example-answer").repair, report: fixture("example-answer").report, slice: fixture("example-solve").report, sliceStale: false, needs: [] } as unknown as RepairHeld;
const set = (load: string) => { const ask = readRepairAsk(`Set the load to ${load}`); return ask.route === "repair-change" && ask.change?.action === "set" ? [ask.change.value, ask.change.unit] : null; };
const asked = (load: string) => { const { heading, lines } = questionAnswered(`is it still elastic at ${load}?`, "number", HELD, [`is it still elastic at ${load}?`]).found; return { heading, lines }; };

test("a load per width in any unit is written in one the engine has, by the unit's own definition", () => {
  for (const [load, value, unit] of [["2 N/mm", 2, "N/mm"], ["2 kN per metre", 2, "kN/m"], ["1,200 kN per metre", 1200, "kN/m"], ["2 kN/m of width", 2, "kN/m"], ["2 N/cm", 0.2, "N/mm"], ["2 kN/cm", 200, "N/mm"], ["-3 kN/cm", null, null],
    ["2 MN/m", 2, "kN/mm"], ["2 kN·m⁻¹", 2, "kN/m"], ["2 N mm^-1", 2, "N/mm"], ["2 pounds per inch", 2, "lb/in"], ["6 lb/ft", 0.5, "lb/in"], ["3 kip/ft", 250, "lb/in"], ["2 klbf/in", 2, "kip/in"], ["2 kN/in", 78.7401574803, "N/mm"], ["2 kgf/mm", 19.6133, "N/mm"]] as const) {
    if (value === null) { const push = set(load); assert.ok(push === null || Math.abs(push[0] as number) === 300, load); continue; }
    assert.deepEqual(set(load), [value, unit], load);
  }
});
test("a unit in brackets, or written before the number, is the load's", () => {
  for (const said of ["Set the load to 2 (kN/cm)", "Set the load to 2 [kN/cm]", "Set the load in kN/cm to 2", "Set the load (kN/cm) to 2"]) { const ask = readRepairAsk(said); assert.deepEqual(ask.route === "repair-change" && ask.change, { action: "set", quantity: "load", value: 200, unit: "N/mm" }, said); }
  for (const said of ["Set the load to 2 (kN)", "Set the load (kN) to 2", "Set the load in kN to 2"]) { const ask = readRepairAsk(said); assert.ok(ask.route === "repair-change" && !ask.change && ask.asks, said); }
  assert.equal(asked("3 (kN/cm)").heading, "No, by hand: past its elastic limit at 300 N/mm");
  assert.equal(asked("a load in kN/cm of 3").heading, "No, by hand: past its elastic limit at 300 N/mm");
  const inTension = readRepairAsk("Set the load in tension to 150 N/mm"); assert.ok(inTension.route !== "repair-change" || !inTension.change || (inTension.change as { value?: number }).value === 150);
});
test("a number whose unit is no load per width is asked about, never taken without it", () => {
  for (const load of ["2 kN", "2kN", "300 N", "50 lb", "3 kips", "2k", "50 kg", "50 kg/mm", "2 kN/m2", "2 kN/m²", "2 kN/cm²", "20 MPa", "2 kN per ply", "2 N/mm/mm", "2 mN/mm", "2 N·m", "2 stone per foot", "2 kN over 25 mm"]) {
    const ask = readRepairAsk(`Set the load to ${load}`), sweep = readRepairAsk(`sweep the step length from 5 to 20 mm at ${load}`), said = asked(load);
    assert.ok(ask.route === "repair-change" && !ask.change && ask.asks, load);
    assert.ok(sweep.route === "repair-sweep" && !sweep.sweep && sweep.asks, load);
    assert.doesNotMatch(said.heading, /^(?:Yes|No)\b/, load);
    assert.match(said.lines.join(" "), /is a whole force|is not read as a load/, load);
  }
  const force = readRepairAsk("Set the load to 2 kN");
  assert.ok(force.route === "repair-change" && force.problem?.startsWith("“2 kN” is a whole force"));
  for (const message of ["Set the load to 2 kN and the step length to 10 mm", "Set the step length to 10 mm and the load to 2 kN"]) { const both = readRepairAsk(message); assert.ok(both.route === "repair-change" && !both.change && both.asks, message); }
});
test("whether it stays elastic is judged at the load named, and the answer names it in the repair's unit", () => {
  for (const [load, heading] of [["3 kN/cm", "No, by hand: past its elastic limit at 300 N/mm"], ["2 kN/cm", "Yes, by hand: still elastic at 200 N/mm"], ["230 kN/m", "Yes, by hand: still elastic at 230 N/mm"], ["1500 lb/in", "No, by hand: past its elastic limit at 262.7 N/mm"],
    ["12000 lb/ft", "Yes, by hand: still elastic at 175.1 N/mm"], ["200", "Yes, by hand: still elastic at 200 N/mm"]] as const) assert.equal(asked(load).heading, heading, load);
});
test("one load per width is written in the unit of another, and nothing else is", () => {
  assert.equal(loadIn(1, "kip/in", "N/mm"), 175.126835246);
  assert.equal(loadIn(2, "kN/m", "N/mm"), 2);
  assert.equal(loadIn(2, "kN", "N/mm"), null);
  assert.equal(loadIn(2, "kN/m/m", "N/mm"), null);
});
test("a word or a sign right after the load's number that is neither a unit known here nor a joining word is asked about", () => {
  for (const load of ["15 t", "15t", "15 metric tons", "15 MT", "3 kgs", "3 cwt", "800 #/in", "2 thousand lb/in", "2 hundred N/mm", "2 full kN", "2 measured in kN", "2, in kN", "2 or so kN", "2 - kN", "150'000 N/m", "150 N/mil"]) {
    const ask = readRepairAsk(`Set the load to ${load}`), sweep = readRepairAsk(`sweep the step length from 5 to 20 mm at ${load}`), said = asked(load);
    assert.ok(ask.route === "repair-change" && !ask.change && ask.asks, load);
    assert.ok(sweep.route === "repair-sweep" && !sweep.sweep && sweep.asks, load);
    assert.doesNotMatch(said.heading, /^(?:Yes|No)\b/, load);
  }
  assert.doesNotMatch(asked("2 in kN").heading, /^(?:Yes|No)\b/);
  assert.doesNotMatch(asked("150 %").heading, /^(?:Yes|No)\b/);
});
test("a share of the load, or a load times something, is not the load", () => {
  for (const load of ["50 N/mm per ply", "50 N/mm for each ply", "50 N/mm each ply", "50 N/mm on every ply", "50 N/mm per bolt", "2 kN per m of width per ply", "50 per ply", "3 kN/cm x 25 mm", "2 kN/m**2", "2 N/mm times 10"]) {
    assert.doesNotMatch(asked(load).heading, /^(?:Yes|No)\b/, load);
    assert.equal(set(load), null, load);
  }
});
test("a load before an ordinary word is read as before", () => {
  for (const [load, value, unit] of [["150N/mm", 150, "N/mm"], ["1.5kN/cm", 150, "N/mm"], ["150 N/mm of width", 150, "N/mm"], ["150 N/mm per unit width", 150, "N/mm"], ["150 N/mm per the drawing", 150, "N/mm"], ["150, in N/mm", 150, "N/mm"], ["2, in kN/cm", 200, "N/mm"], ["150 N/mm and solve it", 150, "N/mm"], ["150 N/mm on each side", 150, "N/mm"]] as const) assert.deepEqual(set(load), [value, unit], load);
  for (const load of ["150", "150.", "150. Thanks", "150 and solve it", "150 please", "150 instead", "150 or more", "150 for the same patch", "150 across the width", "150 uniaxial tension", "150 applied to the panel", "150 holding the steps", "150 per spec", "150 (limit load)", "150 — solve it"]) assert.deepEqual(set(load), [150, undefined], load);
});
test("a line's end or a tab ends a load's number, and a unit in the next cell is its unit", () => {
  for (const load of ["150\nthickness 0.2 mm", "150\nN steps of the plan", "150\tfrom the test"]) { const ask = readRepairAsk(`is it still elastic at ${load}`); assert.ok(ask.route !== "repair-result" || !/0\.2/.test(ask.unread ?? ""), load); }
  assert.deepEqual(set("150\nThanks"), [150, undefined]);
  assert.equal(set("15\tt"), null);
});
test("what a study runs over and a source are no share of the load; a thing that carries load is one, in brackets and after a comma too", () => {
  assert.equal(asked("150 N/mm for each step length").heading, "Yes, by hand: still elastic at 150 N/mm");
  for (const load of ["150 N/mm in each case", "150 N/mm for each run", "150 N/mm every time", "150 N/mm per design", "150 N/mm per section 3", "150 N/mm per our discussion", "150 (limit load)", "150 N/mm*"]) assert.equal(set(load)?.[0], 150, load);
  for (const load of ["15 (tonnes)", "15 (t)", "15(t)", "15 (metric tons)", "80 (#/in)", "15, tonnes", "15, t", "15 as tonnes", "50 N/mm (each ply)", "50 N/mm, for each ply", "50 N/mm a ply", "50 N/mm per frame"]) {
    assert.equal(set(load), null, load);
    assert.doesNotMatch(asked(load).heading, /^(?:Yes|No)\b/, load);
  }
});
test("the next item of a statement is never the load's unit or share", () => {
  for (const load of ["150 N/mm. Each ply is 0.2 mm thick.", "150 N/mm. A patch of 8 plies", "150 N/mm, a patch of 8 plies", "150 N/mm, a step of 12 mm", "150 N/mm\nEach ply is 0.2 mm"]) {
    const ask = readRepairAsk(`is it still elastic at ${load}?`); // some of these name another repair, which the answer then says (amendment 13)
    assert.ok(ask.route === "repair-result" && ask.topic === "elastic" && ask.load?.value === 150 && !ask.unread, load);
  }
  // a second bare number beside a load with no unit may be a factor of either, so the page asks (amendment 14), and quotes only the load
  for (const load of ["150, t = 0.2 mm", "150, k = 2", "150, N = 8", "150, T is 23 C", "150\nt = 0.2 mm", "150\n0.2 mm glue"]) { const said = asked(load); assert.doesNotMatch(said.heading, /^(?:Yes|No)\b/, load); assert.ok(said.heading.startsWith("This result is for ") || /is not read as a load/.test(said.lines.join(" ")), load); }
});
test("a unit or a share in words of its own is the load's", () => {
  for (const load of ["150, units: kN", "150\nUnit: kN", "150. Units: kN.", "150, the unit of the load is kN", "150, kN is the unit", "150, kN are meant", "150, kN total", "150, units: tonnes", "150, step 12 mm, units: kN", "150 N/mm, each ply", "150 N/mm\neach ply", "150 N/mm, for each ply of 0.2 mm"]) {
    assert.equal(set(load), null, load);
    assert.doesNotMatch(asked(load).heading, /^(?:Yes|No)\b/, load);
  }
  for (const load of ["150, SI units", "150, units: N, mm, MPa", "150, units as before", "150 per unit width", "150 N/mm, each ply is 0.2 mm thick", "150, units: N/mm"]) assert.equal(set(load)?.[0], 150, load);
  assert.equal(set("3, units: kN/cm"), null);
});
test("a unit that stands with another number or quantity never makes or converts a load", () => {
  // two numbers in a change are one question, and only the load's own number is ever the load
  for (const load of ["150 as in table 3. Units: N/mm.", "150 for case 2, units: N/mm", "150, ref 7, units kN/m", "150, peel strength 4, unit: N/cm", "150, step 12, units: kN/cm", "100, 150 and 200, units: N/cm"]) assert.equal(set(load), null, load);
  for (const load of ["150, units: N, MPa, mm", "150, units: newtons and millimetres", "150, units: N; MPa; mm", "150, units: N (per mm of width)", "150, stiffness units: kN/cm"]) assert.equal(set(load)?.[0], 150, load);
  for (const message of ["set the adhesive G to 4, units: N/cm", "set the peel to 4, units: N/cm", "is it still elastic at step 3, units: N/mm?"]) assert.deepEqual({ ...readRepairAsk(message), text: null }, { ...readRepairAsk(message.replace(/,? units.*(?=\?)|, units.*/, "")), text: null }, message); // but for the words the reading carries
});
