import assert from "node:assert/strict";
import test from "node:test";
import { applyMessage } from "../lib/studio-chat";
import { blankForm, mergeRows, type StudioForm } from "../lib/studio-form";
import { tensionValues } from "../lib/tension-screen";

const COUPON: StudioForm = { ...blankForm(), library: "im7-8552", ply_1: "0", ply_2: "90", symmetric: "yes", standard: "none", length: "300", width: "36", tab_length: "50" };
const HOLED: StudioForm = { ...COUPON, test: "open-hole tension", hole_diameter: "6" };
const BENT: StudioForm = { ...COUPON, test: "three-point bending", span: "160", tab_length: "" };
const after = (form: StudioForm, text: string) => mergeRows(form, applyMessage(form, text).rows);

test("a load or a size said with the word tension keeps the hole in an open-hole coupon's run", () => {
  for (const text of ["tensile load 12 kN", "change the tension to 12 kN", "tension 12 kN", "a tension test at 12 kN", "pull in tension 12 kN", "IM7/8552 tension, 40 mm wide", "increase the tensile force to 12 kN", "tension of 12 kN, 50 mm tabs", "set the tension to 12 kN",
    "make the tension 12 kN", "tensile stress at the edge, 40 mm wide", "40 mm wide in tension",
    "apply a tensile load of 12 kN to the coupon", "the specimen is 40 mm wide, tension", "change the tension", "set tension with 12 kN", "tension test"]) {
    const sent = tensionValues(after(HOLED, text));
    assert.deepEqual([sent.test, sent.hole_diameter], ["open-hole tension", 6], text);
    assert.ok(!applyMessage(HOLED, text).understood.some((line) => line.startsWith("test:")), text);
    assert.match(applyMessage(HOLED, text).note ?? "", /^Test kept: open-hole tension, 6 mm hole\. Say “unnotched tension”/, text);
  }
  assert.equal(tensionValues(after(HOLED, "tensile load 12 kN")).value, 12000);
});

test("a message that names the plain tension test, another test or a coupon stated anew still changes it", () => {
  for (const text of ["make it an unnotched tension test", "make it a tension test", "change the test to tension", "switch to tension", "ASTM D3039", "use ASTM D3039", "tension with no hole", "unnotched tension, 12 kN", "change it to a plain tension coupon",
    "a 200 mm by 20 mm tension coupon of AS4/8552, [0/90]2s", "250x25mm, IM7/8552 [45/0/-45/90]2s in tension, 30 kN", "need a strip 15 mm wide under 1 kN tension",
    "plain tension test at 12 kN", "ordinary tension test, 1 mm pull", "a tensile test instead", "go back to tension", "tensile load 12 kN with layup [0/90]s"]) {
    assert.equal(after(HOLED, text).test, "unnotched tension", text);
    assert.match(applyMessage(HOLED, text).note ?? "", /^The 6 mm hole is now left out of the run\. Say “open-hole tension” to put it back\./, text); // never without a word
  }
  assert.equal(after(HOLED, "three-point bending, 80 mm span").test, "three-point bending");
});

test("a bent strip's tensile stress is no tension test, and a tensile load is", () => {
  for (const text of ["tensile stress at the bottom, 30 mm wide", "30 mm wide, the tension side cracks"]) assert.equal(after(BENT, text).test, "three-point bending", text);
  for (const text of ["tensile load 12 kN", "a tension test at 12 kN", "make it tension"]) assert.equal(after(BENT, text).test, "unnotched tension", text);
});

test("a coupon with another test, or none, is told nothing of a test kept", () => {
  for (const form of [COUPON, { ...COUPON, test: "unnotched tension" }]) for (const text of ["tensile load 12 kN", "unnotched tension", "12 kN"]) assert.equal(applyMessage(form, text).note, null, text);
  assert.equal(applyMessage(HOLED, "12 kN, 40 mm wide").note, null);
  assert.equal(after(after(HOLED, "use ASTM D3039"), "open-hole tension").hole_diameter, "6"); // the way back the note names
});
