import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { couponOffer } from "../lib/proposals";
import { heldNotRun, notUsed, rowsThatRun, whyNotUsed } from "../lib/run-rows";
import { applyMessage } from "../lib/studio-chat";
import { bannedIn } from "../lib/studio-copy";
import { blankForm, mergeRows, type StudioForm } from "../lib/studio-form";
import { workspaceValues } from "../lib/tension-screen";

const LISTS = { supports: [], loads: [], regions: [] };
const kept = JSON.parse(readFileSync("tests/fixtures/setup-tools/run-rows.json", "utf8")) as { forms: Record<string, StudioForm>; cases: [string, string, string, string[]][] };
const COUPON: StudioForm = { ...blankForm(), ...kept.forms.library };
const OWN = { own_E1: "140000", own_E2: "8000", own_G12: "4000", own_nu12: "0.31" };
const run = (form: StudioForm) => workspaceValues(form, LISTS, false);
const read = (form: StudioForm, rows: StudioForm) => rowsThatRun(form, rows, LISTS, false);

test("the page finds the rows a run does not take as the API finds them, for every row of the form (ADR-0144 amendment 44)", () => {
  const wrong = kept.cases.flatMap(([name, key, value, theirs]) => {
    const form = { ...kept.forms[name], [key]: value }, ours = notUsed(form, run(form));
    return [...ours].sort().join() === [...theirs].sort().join() ? [] : [`${name} ${key}=${value}: ${ours} not ${theirs}`];
  });
  assert.ok(kept.cases.length > 400);
  assert.deepEqual(wrong, []);
});

test("a message is offered no row that no coupon's run takes, and each it is offered reaches one", () => {
  const offered = couponOffer(COUPON, false).rows.map((r) => r.key);
  for (const key of ["strain_device", "strain_length", "criteria", "grips", "region", "tab_thickness", "narrow_width"]) assert.ok(!offered.includes(key), key);
  for (const key of ["width", "length", "tab_length", "library", "own_E1", "own_F1t", "G13", "ply_thickness", "hole_diameter", "span", "element_size", "standard", "symmetric", "test", "layup"]) assert.ok(offered.includes(key), key);
  assert.deepEqual(couponOffer(blankForm(), false).rows.map((r) => r.key).filter((key) => !/^ply_\d/.test(key)), offered.filter((key) => !/^ply_\d/.test(key)));
});

test("one strength of your own beside a library material is stopped with why, and the rest of the message goes in", () => {
  const { rows, stopped } = read(COUPON, { own_F1t: "1800", width: "30" });
  assert.deepEqual(rows, { width: "30" });
  assert.deepEqual(stopped.map((s) => s.key), ["own_F1t"]);
  assert.match(stopped[0].reason, /library's own values.*E1, E2, G12 and nu12/);
  assert.deepEqual(read(COUPON, { library: "im7-8552", ...OWN }).stopped.length, 4, "a library material named with the ply keeps its place");
  assert.deepEqual(read({ ...COUPON, library: "", ...OWN }, { own_F1t: "1800" }), { rows: { own_F1t: "1800" }, stopped: [] });
});

test("a whole ply of your own takes the library material's place, and no strength of a ply before it stays", () => {
  const { rows, stopped } = read({ ...COUPON, own_F1t: "2400" }, { ...OWN, own_F6: "90" });
  assert.deepEqual(stopped, []);
  const values = run(mergeRows({ ...COUPON, own_F1t: "2400" }, rows));
  assert.deepEqual([values.library, values.own_E1, values.own_F1t, values.own_F6], [undefined, 140000, undefined, 90]);
  const held = { ...COUPON, library: "", ...OWN, own_F1t: "2400" };
  assert.equal(read(held, { ...OWN, own_E1: "40000" }).rows.own_F1t, "", "another own ply");
  assert.ok(!("own_F1t" in read(held, OWN).rows), "the same ply said again");
  assert.deepEqual(read(COUPON, { own_E1: "140000", own_G12: "4000" }).stopped.map((s) => s.key), ["own_E1", "own_G12"], "a part of a ply is no ply");
});

test("a row another test takes names that test, and goes in with it; a row no run takes is said to be never used", () => {
  const { stopped } = read(COUPON, { hole_diameter: "6" });
  assert.match(stopped[0].reason, /open-hole tension/);
  assert.deepEqual(read(COUPON, { test: "open-hole tension", hole_diameter: "6" }).stopped, []);
  assert.match(whyNotUsed("strain_device", COUPON), /never used/);
  for (const key of ["own_F1t", "hole_diameter", "strain_device"]) assert.deepEqual(bannedIn(whyNotUsed(key, COUPON)), []);
});

test("a standard said before a test is picked brings the tension test with it, as the screen's two choices do", () => {
  const { rows, stopped } = read({ ...COUPON, test: "", standard: "" }, { standard: "none" });
  assert.deepEqual([stopped, run(mergeRows({ ...COUPON, test: "", standard: "" }, rows)).standard], [[], "none"]);
});

const HOLED: StudioForm = { ...COUPON, test: "open-hole tension", standard: "none", hole_diameter: "6", width: "36" };
const BENT: StudioForm = { ...COUPON, test: "three-point bending", standard: "none", span: "160", tab_length: "" };
const after = (form: StudioForm, text: string) => mergeRows(form, read(form, applyMessage(form, text).rows).rows);

test("a load or a size said with the word tension keeps the hole in an open-hole coupon's run (ADR-0144 amendment 47)", () => {
  for (const text of ["tensile load 12 kN", "change the tension to 12 kN", "tension 12 kN", "a tension test at 12 kN", "pull in tension 12 kN", "IM7/8552 tension, 40 mm wide", "increase the tensile force to 12 kN", "tension of 12 kN, 50 mm tabs", "set the tension to 12 kN",
    "make the tension 12 kN", "tensile stress at the edge, 40 mm wide", "40 mm wide in tension"]) {
    const next = after(HOLED, text), sent = run(next);
    assert.deepEqual([sent.test, sent.hole_diameter], ["open-hole tension", 6], text);
    assert.ok(!applyMessage(HOLED, text).understood.some((line) => line.startsWith("test:")), text);
  }
  for (const text of ["make it an unnotched tension test", "make it a tension test", "change the test to tension", "switch to tension", "ASTM D3039", "tension with no hole", "unnotched tension, 12 kN", "change it to a plain tension coupon",
    "a 200 mm by 20 mm tension coupon of AS4/8552, [0/90]2s", "250x25mm, IM7/8552 [45/0/-45/90]2s in tension, 30 kN", "need a strip 15 mm wide under 1 kN tension"]) { // a coupon stated anew has no hole, and the hole held is said
    assert.equal(after(HOLED, text).test, "unnotched tension", text);
    assert.deepEqual(heldNotRun(after(HOLED, text), run(after(HOLED, text))).map((row) => row.keys[0]), ["hole_diameter"], text);
  }
  assert.equal(after(HOLED, "three-point bending, 80 mm span").test, "three-point bending");
});

test("a bent strip's tensile stress is no tension test, and a tensile load is", () => {
  for (const text of ["tensile stress at the bottom, 30 mm wide", "30 mm wide, the tension side cracks"]) assert.equal(after(BENT, text).test, "three-point bending", text);
  for (const text of ["tensile load 12 kN", "a tension test at 12 kN", "make it tension"]) assert.equal(after(BENT, text).test, "unnotched tension", text);
});

test("what the setup still holds and its run leaves out is listed, with its value and why, and nothing else is", () => {
  const left = (form: StudioForm) => heldNotRun(form, run(form)).map((row) => row.named);
  for (const form of [COUPON, HOLED, BENT, blankForm(), { ...COUPON, library: "", ...OWN, own_F1t: "2400" }, { ...COUPON, tab_length: "0" }, { ...BENT, tab_length: "0" }]) assert.deepEqual(left(form), []);
  assert.deepEqual(heldNotRun({ ...COUPON, hole_diameter: "6" }, run({ ...COUPON, hole_diameter: "6" })),
    [{ keys: ["hole_diameter"], named: "Hole diameter, 6 mm", reason: "the unnotched tension test takes none. The open-hole tension test does" }]);
  assert.deepEqual(left(after(HOLED, "ASTM D3039")), ["Hole diameter, 6 mm"]);
  assert.deepEqual(left(after({ ...HOLED, tab_length: "50" }, "three-point bending, 80 mm span")).sort(), ["Hole diameter, 6 mm", "Tab length, 50 mm"]);
  assert.deepEqual(left(after(BENT, "make it a tension test")), ["Support span, 160 mm"]);
  assert.deepEqual(left({ ...COUPON, own_E1: "150000", own_F1t: "1800" }), ["Your own ply’s E1 150000, F1t 1800"]);
  // whatever a test leaves behind is on the list: every row of the four that no run of the setup sends
  for (const form of [COUPON, HOLED, BENT]) for (const key of ["hole_diameter", "span", "tab_length", "own_E1", "own_F6"]) {
    const next = { ...form, [key]: "7" };
    assert.equal(heldNotRun(next, run(next)).some((row) => row.keys.includes(key)), !(key in run(next)), `${form.test} ${key}`);
  }
  assert.deepEqual(bannedIn(JSON.stringify(heldNotRun({ ...COUPON, hole_diameter: "6", span: "80", own_E1: "150000" }, run(COUPON)))), []);
});
