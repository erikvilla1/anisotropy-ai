import { test } from "node:test";
import assert from "node:assert/strict";
import { strengthsKept, strengthsKeptWarning } from "../lib/ply-strengths";
import { blankForm, type StudioForm } from "../lib/studio-form";
import { bannedIn } from "../lib/studio-copy";

const own: StudioForm = { ...blankForm(), own_E1: "165000", own_E2: "9000", own_G12: "5000", own_nu12: "0.3", own_F1t: "2501", own_F1c: "1700" };
const you = (form: StudioForm) => ({ by: "you" as const, form });
const said = (form: StudioForm) => ({ by: "assistant" as const, form });
const softer = { ...own, own_E1: "60000" };

test("an own ply given another E1 in words keeps its strengths, and the page says so until they are stated", () => {
  const history = [you(own), said(softer)];
  assert.deepEqual(strengthsKept(history, softer), ["own_F1t", "own_F1c"]);
  const line = strengthsKeptWarning(history, softer)!;
  assert.match(line, /F1t \(2501 MPa\) and F1c \(1700 MPa\) from before are still used/);
  assert.match(line, /may be wrong and too high\. State the new ply's F1t and F1c\.$/);
  assert.deepEqual(bannedIn(line), []);
  // a later change of something else: still said
  const wider = { ...softer, width: "30" };
  assert.deepEqual(strengthsKept([...history, you(wider)], wider), ["own_F1t", "own_F1c"]);
  // one stated: the other is still said; both stated: nothing
  const one = { ...softer, own_F1t: "1200" }, both = { ...one, own_F1c: "800" };
  assert.deepEqual(strengthsKept([...history, said(one)], one), ["own_F1c"]);
  assert.equal(strengthsKeptWarning([...history, said(one), said(both)], both), null);
  // undone, the ply is its own again; gone back to, the change is said again
  assert.deepEqual(strengthsKept([...history, you(own)], own), []);
  assert.deepEqual(strengthsKept([...history, you(own), you(softer)], softer), ["own_F1t", "own_F1c"]);
});

test("each constant and the name tell another ply, a change of two messages too", () => {
  for (const [key, value] of [["own_E2", "7000"], ["own_G12", "3000"], ["own_nu12", "0.25"]]) assert.equal(strengthsKept([you(own), said({ ...own, [key]: value })], { ...own, [key]: value }).length, 2, key);
  const named = { ...own, own_name: "T300" }, other = { ...own, own_name: "GLASS" };
  assert.equal(strengthsKept([you(named), said(other)], other).length, 2);
  const then = { ...softer, own_E2: "7000" };
  assert.equal(strengthsKept([you(own), said(softer), said(then)], then).length, 2);
});

test("nothing is said where no strength is another ply's", () => {
  // stated with the new stiffness; a ply filled in; a value typed by hand; the same number written another way
  const whole = { ...softer, own_F1t: "1200", own_F1c: "800" };
  assert.deepEqual(strengthsKept([you(own), said(whole)], whole), []);
  const part = { ...own, own_E2: "", own_name: "" };
  assert.deepEqual(strengthsKept([you(part), said(own)], own), []);
  assert.deepEqual(strengthsKept([you(own), you(softer)], softer), []);
  assert.deepEqual(strengthsKept([you(own), said({ ...own, own_E1: "165000.0" })], { ...own, own_E1: "165000.0" }), []);
  // a library material: the run takes the library's own strengths; no strength held; a blank coupon
  assert.deepEqual(strengthsKept([you(own), said({ ...softer, library: "x" })], { ...softer, library: "x" }), []);
  assert.deepEqual(strengthsKept([you({ ...own, own_F1t: "", own_F1c: "" }), said({ ...softer, own_F1t: "", own_F1c: "" })], { ...softer, own_F1t: "", own_F1c: "" }), []);
  assert.equal(strengthsKeptWarning([], blankForm()), null);
  // typed and not settled yet: by hand until the history says otherwise
  assert.deepEqual(strengthsKept([you(own)], softer), []);
});

test("a waiting plan is judged on the setup it would leave", () => {
  assert.match(strengthsKeptWarning([you(own)], own, { own_E1: "60000" })!, /F1t \(2501 MPa\)/);
  assert.match(strengthsKeptWarning([you(own)], own, { own_E1: "60000", own_F1t: "2501" })!, /but the F1c \(1700 MPa\) from before is still used/);
  assert.equal(strengthsKeptWarning([you(own)], own, { width: "30" }), null);
});
