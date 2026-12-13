/** A value a message stated that its card did not apply keeps the page from saying the setup is ready to run (ADR-0088 amendment 12).
 * Every message and value here is made up. */
import assert from "node:assert/strict";
import test from "node:test";
import { checkTitle } from "../lib/chat-about";
import { rowsOf, statedUnset, stillUnset, unsetName } from "../lib/stated-unset";
import { labelOf } from "../lib/studio-chat";
import { blankForm, PLY_KEYS } from "../lib/studio-form";

const form = { ...blankForm(), test: "three-point bending", control: "displacement", value: "1", length: "80" };
const UNIT = { key: "force", reason: "'N per finger of width' is not a unit the engine knows" };

test("a load the guard refused is a stated value left unset, with the rows it would have set as they stand", () => {
  const [load] = statedUnset([UNIT], { length: "80" }, form);
  assert.deepEqual(load, { key: "force", reason: UNIT.reason, was: { control: "displacement", value: "1" } });
  assert.deepEqual(rowsOf("force"), ["control", "value"]);
  assert.deepEqual(rowsOf("layup"), ["symmetric", ...PLY_KEYS]);
  assert.deepEqual(rowsOf("span"), ["span"]);
});

test("a row the message never stated, or one the same card set another way, is not left unset", () => {
  const notStated = [{ key: "symmetric", reason: "the quoted words do not say the stack is mirrored: plies listed whole are not mirrored again" },
    { key: "width", reason: "proposed twice; the first stands" }, { key: "colour", reason: "not a row on offer" },
    { key: "question", reason: "too long" }, { key: "c-held-edge", reason: "the quoted words are not in the message" }];
  assert.deepEqual(statedUnset(notStated, {}, form), []);
  // the card set the load as a travel: the refused force is not what the run will miss
  assert.deepEqual(statedUnset([UNIT], { control: "displacement", value: "0.5" }, form), []);
  // a quote the model wrote in its own words may hide a stated value: it is kept
  assert.equal(statedUnset([{ key: "span", reason: "the quoted words are not in the message" }], {}, form).length, 1);
  // each row once
  assert.equal(statedUnset([UNIT, { ...UNIT, reason: "another reason" }], {}, form).length, 1);
});

test("a layup the page could not read is left unset; a mirror ticked alone does not set it", () => {
  const [layup] = statedUnset([], { symmetric: "yes" }, form, "Layup 0/90/x: not a layup the page reads");
  assert.equal(layup.key, "layup");
  assert.equal(layup.reason, "not a layup the page reads");
  assert.deepEqual(statedUnset([], { ply_1: "0" }, form, "Layup 0/90/x: not a layup the page reads"), []);
});

test("a value left unset stands until one of its rows changes, in the tree or by a later message", () => {
  const unset = statedUnset([UNIT], {}, form);
  assert.equal(stillUnset(unset, form).length, 1);
  assert.equal(stillUnset(unset, { ...form, length: "90" }).length, 1); // another row changed
  assert.deepEqual(stillUnset(unset, { ...form, control: "force", value: "150" }), []);
  assert.deepEqual(stillUnset(unset, { ...form, value: "2" }), []);
  assert.deepEqual(stillUnset([], form), []);
});

test("the chat names a row left unset as an engineer would", () => {
  const label = (key: string) => labelOf(key);
  assert.equal(unsetName("force", label), "Load");
  assert.equal(unsetName("displacement", label), "Load");
  assert.equal(unsetName("layup", label), "Layup");
  assert.equal(unsetName("ply_thickness", label), "Cured ply thickness");
});

test("a setup whose checks pass is not called ready while a stated value is unset", () => {
  assert.equal(checkTitle(true, 0, false, 1), "One value from your message is not set");
  assert.equal(checkTitle(true, 0, false, 2), "2 values from your message are not set");
  assert.equal(checkTitle(true, 0, true, 1), "Not yet: one value from your message is not set");
  assert.equal(checkTitle(true, 0, false), "Ready to run");
  assert.equal(checkTitle(true, 0, true, 0), "Yes, ready to run");
  assert.equal(checkTitle(false, 2, false, 1), "2 things to fix before running"); // what to fix comes first
});
