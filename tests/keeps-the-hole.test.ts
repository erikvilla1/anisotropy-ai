import assert from "node:assert/strict";
import test from "node:test";
import { unusedLine } from "../lib/chat-about";
import { routeMessage, type ChatState } from "../lib/chat-route";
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
  // the hole named is the one the setup then holds: a size given with a test that takes none is not kept
  assert.match(applyMessage(HOLED, "unnotched tension, 8 mm hole").note ?? "", /^The 6 mm hole is now left out/);
  assert.match(applyMessage(HOLED, "use inches, tension 1000 lbf").note ?? "", /^Test kept: open-hole tension\. /);
  assert.equal(after(after(HOLED, "use ASTM D3039"), "open-hole tension").hole_diameter, "6"); // the way back the note names
});

test("a run is started at once only as the setup stands", () => {
  const route = (text: string, over: Partial<ChatState> = {}) => routeMessage(text, { form: HOLED, readOnly: false, results: false, facts: false, api: true, modelReads: false, onPlate: false, plates: false, here: [], ready: true, step: null, about: null, thread: null, sections: true, kept: false, ...over } as ChatState).route;
  for (const text of ["run it", "run", "solve it", "go ahead", "run it again", "run the open-hole tension test", "run and tell me if it holds",
    // the setup said back, and what is wanted of the answer
    "run it with this setup", "run it with the current setup", "run it under this load", "go with the defaults", "run it with the hole", "run it as is", "run it with no changes", "run it with the load and layup above", "run it with what you have",
    "run it and see which ply fails in compression", "run it and check the compression side", "run it and plot the bending moment", "solve for the tensile stress", "solve for the shear stress around the hole"]) assert.equal(route(text), "run", text);
  // a change named with the run is read and said, and the run waits
  for (const text of ["run a plain tension test", "solve the unnotched tension test", "run a tension test", "run it in tension", "run a compression test", "run with a finer mesh", "run a plain tension test and see if it holds", "run a plain tension test if you can"]) assert.equal(route(text), "patterns", text);
  for (const text of ["run it without the hole", "run it with the grips free", "run an unnotched test", "run a fatigue test", "run it wet", "run it, tabs off", "run the control, no hole", "run it as if there was no hole", "run the wing"]) assert.equal(route(text), "check", text); // said not to be read
  // "I want" ends the run only where what is wanted is of the answer
  for (const text of ["run it, I want the largest strength", "run it, I want to see which ply fails in compression", "run it, I want to know if it holds", "run it, I need the bending moment", "run it, I want the load it breaks at", "go ahead, we would like to know the failure load", "run it, I need it now",
    "run it asap", "run it as quickly as possible", "run it when ready", "run it once more", "run it, I want the stress around the edge of the hole", "run it, we want to know the breaking load", "run it with these parameters", "run it exactly as it is", "run it anyway"]) assert.equal(route(text), "run", text);
  for (const text of ["run it, but I want a plain tension test", "run it, we need it in compression", "run it, I want a finer mesh", "run it, I want to see the stress with a finer mesh", "run it, I want to know how it does in a plain tension test"]) assert.equal(route(text), "patterns", text);
  for (const text of ["run it, I want it without the hole", "run it, I'd like it without the hole", "run it, I want to see it without the hole", "run it, I want the stress without the hole", "run it, I want the hole gone", "run it, I want to know the strength of the unnotched coupon", "run it, I want it wet",
    "run it, I want the grips free", "run it quickly without the hole", "run it, I want to know if it holds without the hole",
    "run it when I have set the load", "run it when the load is set", "run it when the material is chosen", "run it when I say", "run it and see, I want no hole", "run it but show it without the hole", "run it, I want the results and take the hole out", "run it, I want the strength in aluminum", "run it, I want the results of a bending test", "run it, I want the strength with the hole filled", "run it once I have set the load", "run it like the last test", "run it like the first one", "run it with the parameters I gave first", "run it with the same parameters as the first test"]) assert.equal(route(text), "check", text);
  assert.equal(unusedLine("“run it wet”"), "Not read: “run it wet”. The setup is checked as it stands.");
  assert.notEqual(route("give me the largest tensile stress", { kept: true, modelReads: true, results: true }), "plan"); // no run asked
  // kept in an account, the planner reads it, and its card is approved first
  for (const text of ["run a tension test", "run a plain tension test"]) assert.equal(route(text, { kept: true, modelReads: true }), "plan", text);
});
