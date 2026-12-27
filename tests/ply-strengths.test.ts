import { test } from "node:test";
import assert from "node:assert/strict";
import shared from "./fixtures/setup-tools/ply-strengths.json";
import { strengthsAnswer, strengthsKept, strengthsKeptWarning, strengthsLeft, strengthsQuestion } from "../lib/ply-strengths";
import { blankForm, type StudioForm } from "../lib/studio-form";
import { bannedIn } from "../lib/studio-copy";
import { givesOtherPly, routeMessage, type ChatState } from "../lib/chat-route";
import { emptyPlate } from "../lib/studio-plate";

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

test("the page reads a change, asks and reads the answer as the API does", () => {
  for (const [name, rows, left, question] of shared.changes as [keyof typeof shared.forms, StudioForm, string[], string | null][]) {
    const before = shared.forms[name] as StudioForm, after = { ...before, ...rows };
    assert.deepEqual(strengthsLeft(before, after, Object.keys(rows)), left, `${name} ${JSON.stringify(rows)}`);
    if (left.length) assert.equal(strengthsQuestion(left, after), question);
  }
  for (const [said, meant] of shared.answers as [string, string | null][]) assert.equal(strengthsAnswer(said), meant, said);
});

test("the warning goes quiet once the engineer said that the strengths still hold", () => {
  const with_ = (why: string) => [you(own), { ...said(softer), why }];
  for (const why of ["Set E1 to 60000 MPa and run it. the same", "Set E1 to 60000 MPa. They still hold."]) assert.deepEqual(strengthsKept(with_(why), softer), [], why);
  for (const why of ["Set E1 to 60000 MPa and run it", "Set E1 to 60000 MPa. not known", "the same", "Set E1 to 60000 MPa. The same as the glass one"]) assert.equal(strengthsKept(with_(why), softer).length, 2, why);
  // another change after it is asked about anew
  const then = { ...softer, own_E2: "7000" };
  assert.equal(strengthsKept([...with_("Set E1 to 60000 MPa. the same"), { ...said(then), why: "E2 is 7000 MPa" }], then).length, 2);
});

test("a question that gives the ply another constant or strength is no question of the result before it", () => {
  const form = { ...own, units: "mm-MPa" };
  for (const said of ["With E1 at 60 GPa, is it strong enough? Run it.", "Does it fail with an E1 of 60 GPa?", "what if E1 = 60000, which ply fails first?", "with F1t of 1,200 MPa does it hold?", "E1 at 23 Msi, does it fail?"]) assert.equal(givesOtherPly(said, form), true, said);
  for (const said of ["is it strong enough at 60 GPa?", "with E1 of 165 GPa, does it fail?", "which ply fails first?", "what is the F1t of ply 2?", "does ply 2 fail at 10 kN?"]) assert.equal(givesOtherPly(said, form), false, said);
  const library = { ...blankForm(), library: "im7-8552" }; // its E1 is 158.5 GPa
  assert.equal(givesOtherPly("with E1 at 60 GPa, does it hold?", library), true);
  assert.equal(givesOtherPly("with E1 at 158.5 GPa, does it hold?", library), false);
});

test("on the page that question is read as a change, whose strengths are asked for; a past run is only said to be another case", () => {
  const form = { ...own, units: "mm-MPa", width: "25" };
  const at = (over: Partial<ChatState>): ChatState => ({ form, solved: null, readOnly: false, results: true, facts: true, api: true, modelReads: true, onPlate: false, plates: false,
    plate: emptyPlate(), here: [], ready: true, step: null, about: null, thread: null, sections: true, kept: false, ...over });
  for (const said of ["Does it fail with an E1 of 60 GPa?", "what is the failure load if E1 is 60 GPa?"]) {
    assert.equal(routeMessage(said, at({})).route, "model", said);
    assert.equal(routeMessage(said, at({ kept: true })).route, "plan", said);
    assert.equal(routeMessage(said, at({ readOnly: true })).route, "other-case", said);
    assert.equal(routeMessage(said, at({ modelReads: false })).route, "other-case", said);
  }
});
