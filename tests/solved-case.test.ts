import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { modelAsksResults, routeMessage, type ChatState } from "../lib/chat-route";
import { notRun } from "../lib/not-run";
import { notRunLine, otherCase, otherCaseLines, solvedCase, type SolvedCase } from "../lib/other-case";
import type { Fields } from "../lib/studio-api";
import { exampleForm, type StudioForm } from "../lib/studio-form";
import { liveKey } from "../lib/studio-live";
import { emptyPlate } from "../lib/studio-plate";
import { workspaceValues } from "../lib/tension-screen";

// Which case is asked is read from the case solved, never from the setup on the page, which may hold a change that was typed and not run,
// refused, or never worked (register VR-679, VR-680; ADR-0099 amendment 25).
const stored = (name: string): Fields => { const held = JSON.parse(readFileSync(`tests/fixtures/${name}/fields.json`, "utf8")); return held.fields ?? held; };
/** The open-hole fixture holds no title, so it is given the one the package writes for its sizes. */
const holed: Fields = (() => {
  const held = JSON.parse(gunzipSync(readFileSync("tests/fixtures/studio-open-hole/fields.json.gz")).toString()), fields: Fields = held.fields ?? held;
  const layup = `[${fields.mesh.angles.join("/")}]`;
  return { ...fields, coupon: { kind: "open_hole_tension", title: `IM7-OHT-L1, open-hole tension: IM7 / 8552 ${layup}, 6 mm hole in 36 mm, coupled grips on 30 mm tabs, 1 mm pull` } } as Fields;
})();
const strip = stored("studio"), plate = stored("studio-plate-clamped"), bending = stored("studio-bending");
const form: StudioForm = { ...exampleForm("2026-12-27"), library: "im7-8552" };
const TYPED: Record<string, StudioForm> = {
  "as solved": form,
  "a hole": { ...form, test: "open-hole tension", hole_diameter: "6" },
  "a width and 1 mm elements": { ...form, width: "36", element_size: "1" },
  "a length and tabs": { ...form, length: "150", tab_length: "30" },
  "another layup and material": { ...form, library: "t300-5208", ply_1: "0", ply_2: "90", ply_3: "", ply_4: "" },
  "another test and pull": { ...form, test: "three-point bending", span: "60", value: "3" },
  "thicker plies": { ...form, ply_thickness: "0.25" },
};
const state = (typed: StudioForm, solved: SolvedCase | null, over: Partial<ChatState> = {}): ChatState => ({ form: typed, solved, readOnly: false, results: true, facts: true, api: true, modelReads: true, onPlate: false, plates: false,
  plate: emptyPlate(), here: [], ready: true, step: null, about: null, thread: null, sections: true, kept: true, ...over });
const fromResult = (text: string, typed: StudioForm, solved: SolvedCase | null): boolean => [{}, { modelReads: false, kept: false }].some((over) => {
  const routed = routeMessage(text, state(typed, solved, over)), { route } = routed;
  if (routed.route === "way" && routed.other) return false; // a way not checked, said with the case that is not solved and no number of this one
  return !["other-case", "plan", "unread"].includes(route) && (route !== "model" || modelAsksResults(text, typed, true, solved));
});

const NAMED = ["a 6 mm hole", "an 8 mm hole", "a hole", "the hole", "no hole", "a width of 25 mm", "a width of 36 mm", "a length of 150 mm", "a length of 250 mm", "30 mm tabs", "56 mm tabs", "1 mm elements", "2 mm elements",
  "a 60 mm span", "a 48 mm span", "0.25 mm plies", "0.1829 mm plies", "IM7/8552", "T300/5208", "the layup [0/90]s", "the layup [45/0/-45/90]s", "a pull of 3 mm", "a pull of 1 mm"];
test("what is typed and not run changes nothing of which case a question is taken to ask", () => {
  for (const [name, fields] of Object.entries({ strip, holed, plate, bending })) {
    const solved = solvedCase(fields);
    for (const words of NAMED) for (const ask of [`Does it hold with ${words}?`, `What is the largest stress with ${words}?`, `What load does it fail at with ${words}?`]) {
      const read = otherCase(ask, form, solved);
      for (const [typed, rows] of Object.entries(TYPED)) assert.deepEqual(otherCase(ask, rows, solved), read, `${name}, ${typed} typed: ${ask}`);
    }
  }
});

const HOLE = ["Does it hold with the 6 mm hole?", "What load does it fail at with a 6 mm hole?", "Does it hold with a hole?", "Does it hold with the hole?", "does it still hold now that it has a hole", "what's the safety factor with the hole",
  "will drilling a hole break it?", "does it hold with a quarter inch hole", "Which ply fails first around the hole?", "what is the stress at the edge of the hole?", "largest stress for the holed coupon", "does it hold with the notch?", "does it hold with the cut-out?",
  "What load does it fail at with an 8 mm hole?", "how much weaker is it with the hole?", "what's the Kt at the hole?"];
for (const text of HOLE) test(`a result with no hole never answers of one, said or not: ${text}`, () => {
  for (const fields of [strip, plate]) for (const typed of Object.values(TYPED)) assert.equal(fromResult(text, typed, solvedCase(fields)), false);
});
test("the case that was solved is still answered while another is typed", () => {
  for (const typed of Object.values(TYPED)) {
    for (const text of ["Does it hold with no hole?", "Does it hold without the hole?", "does it hold at 25 mm wide?", "What is the largest stress with 56 mm tabs?", "What is the largest stress with IM7/8552?"]) assert.equal(fromResult(text, typed, solvedCase(strip)), true, text);
    for (const text of ["Does it hold with the 6 mm hole?", "Does it hold with a hole?", "What load does it fail at with a 6 mm hole?", "what is the stress at the edge of the hole?"]) assert.equal(fromResult(text, typed, solvedCase(holed)), true, text);
    for (const text of ["Does it hold with an 8 mm hole?", "Does it hold with no hole?", "Does it hold without the hole?"]) assert.equal(fromResult(text, typed, solvedCase(holed)), false, text);
  }
});

test("an element size is the one solved where the mesh solved has the counts it gives", () => {
  const same = (fields: Fields, size: string) => otherCase(`largest stress with ${size} elements`, { ...form, element_size: "1" }, solvedCase(fields)) === null;
  for (const [fields, own, others] of [[strip, ["5 mm", "0.5 cm"], ["1 mm", "2 mm", "2.5 mm", "4 mm", "6 mm", "10 mm"]], [plate, ["6.25 mm", "6.24 mm"], ["1 mm", "2 mm", "5 mm", "6 mm", "7 mm", "12.5 mm"]],
    [bending, ["2 mm"], ["1 mm", "1.5 mm", "3 mm", "4 mm"]], [holed, ["6 mm"], ["1 mm", "2 mm", "3 mm", "4 mm", "10 mm"]]] as [Fields, string[], string[]][]) {
    for (const size of own) assert.equal(same(fields, size), true, `${fields.coupon.title}: ${size}`);
    for (const size of others) assert.equal(same(fields, size), false, `${fields.coupon.title}: ${size}`);
  }
});

const values = (rows: StudioForm) => workspaceValues(rows, emptyPlate(), true);
test("what the setup says that was not run is said, by the rows solved with, or by the result alone after a reload", () => {
  const ran = liveKey(values(form));
  assert.deepEqual(notRun(form, values(form), strip, ran), []);
  assert.deepEqual(notRun({ ...form, notes: "again", filled_by: "B" }, values({ ...form, notes: "again", filled_by: "B" }), strip, ran), []); // who and when change no result
  for (const [rows, words] of [[{ ...form, hole_diameter: "6", test: "open-hole tension" }, /a hole of 6 mm/], [{ ...form, width: "36" }, /a width of 36 mm/], [{ ...form, element_size: "1" }, /an element size of 1 mm/],
    [{ ...form, value: "3" }, /a displacement of 3 mm/], [{ ...form, library: "t300-5208" }, /T300 ?\/ ?5208/], [{ ...form, ply_2: "90" }, /the layup \[45\/90/], [{ ...form, G13: "3" }, /a change made since/]] as [StudioForm, RegExp][])
    assert.match(notRunLine(notRun(rows, values(rows), strip, ran)) ?? "", words);
  assert.equal(notRunLine([]), null);
  assert.deepEqual(notRun({ ...form, width: "25" }, values({ ...form, width: "25" }), strip, liveKey(values({ ...form, width: "" }))), []); // stated as the package chose it
  // "use a 6 mm hole" on a test that takes no hole: the run leaves it out, and the page says so also after that run
  const customer = { units: "mm-MPa", library: "im7-8552", ply_1: "45", ply_2: "0", ply_3: "-45", ply_4: "90", symmetric: "yes", hole_diameter: "6" }, sent = workspaceValues(customer, emptyPlate(), false);
  assert.equal(sent.hole_diameter, undefined);
  assert.deepEqual(notRun(customer, sent, strip, liveKey(sent)), ["a hole of 6 mm"]);
  // the page holds no rows: the result's own words are compared, never an element size, which a run refines
  assert.deepEqual(notRun({ ...form, width: "25", length: "250", tab_length: "56", element_size: "1" }, {}, strip, null), []);
  assert.deepEqual(notRun({ ...form, width: "36", length: "250" }, {}, strip, null), ["a width of 36 mm"]);
  assert.deepEqual(notRun({ ...form, test: "open-hole tension", hole_diameter: "6" }, {}, strip, null), ["a hole of 6 mm"]);
});

test("a question of the setup as it is now, after a change that was not run, is not answered from the result before it", () => {
  const typed = TYPED["a hole"], held = solvedCase(strip)!, solved = { ...held, notRun: notRun(typed, {}, strip, null) };
  for (const text of ["Does it hold now?", "is it still safe?", "does it hold with the change?", "what is the failure load with the new size?", "largest stress now", "reaction now?", "why does ply 4 fail first now?", "does the new one fail?", "is it ok after the change?", "does it hold like that?"]) {
    assert.equal(fromResult(text, typed, solved), false, text);
    const said = otherCaseLines(otherCase(text, typed, solved)!, false);
    assert.deepEqual([said.title, said.lines[0]], ["The change has not been run", "The result on the page was solved before the setup said a hole of 6 mm, so no number on the page answers that."], text);
    assert.equal(fromResult(text, form, held), true, `nothing changed since: ${text}`);
  }
  for (const text of ["Does it hold?", "What load does it fail at?", "Which ply fails first?"]) assert.equal(fromResult(text, typed, solved), true, text); // answered, with the case and the change said under it
  assert.match(otherCaseLines(otherCase("Does it hold with the 6 mm hole?", typed, solved)!, false).lines.at(-1)!, /^The setup on the page now says a hole of 6 mm\. That has not been run\.$/);
});

test("a hole supposed somewhere else, or filled, patched or bolted, is another case than the open hole solved at the centre", () => {
  const typed = { ...form, test: "open-hole tension", hole_diameter: "6", width: "36", length: "150", tab_length: "30" }, solved = solvedCase(holed);
  for (const said of ["a hole 3 mm from the edge", "a hole, 3 mm from the edge", "a hole at the edge", "a hole near the grip", "a hole in the tab", "a hole on each side", "a hole filled with resin", "a hole and a bolt in it", "a hole patched",
    "a hole which is filled", "a hole where the grip is", "a hole twice as big", "a hole off centre", "a hole of 6 mm at the edge", "a 6 mm hole 3 mm from the edge", "a 6 mm hole filled with resin", "the 6 mm hole near the grip", "the hole plugged", "the hole and a bolt in it",
    "the hole moved to the edge", "its hole patched", "a pin in the hole", "a rivet in the hole", "the hole bolted"])
    for (const text of [`What load does it fail at with ${said}?`, `Does it hold with ${said}?`, `What is the largest stress with ${said}?`]) assert.equal(fromResult(text, typed, solved), false, text);
  // said of the hole in a sentence after it, or later in the same one
  for (const more of ["It is near the edge.", "It's patched.", "Off centre.", "Put it by the grip.", "And one more next to it?", "It has a pin through it.", "Drilled in the tab.", "Say 3 mm from the side."])
    for (const text of [`Does it hold with a hole? ${more}`, `What load does it fail at with a hole; ${more}`, `With a hole. ${more} What load does it fail at?`]) assert.equal(fromResult(text, typed, solved), false, text);
  for (const text of ["With a hole what load does it fail at when it is filled?", "With a hole, does it hold once patched?", "With a hole, will it hold when it sits by the grip?", "Does it hold with two holes?", "Does it hold with the hole closer to the grip?",
    "Does it hold with a second 6 mm hole?"]) assert.equal(fromResult(text, typed, solved), false, text);
  for (const text of ["Where does it fail with the hole, at the edge of the hole or at the grip?", "What is the largest stress with the hole at the edge of the hole?", "Which ply fails first with the hole, near the edge of the hole or at the tab?"]) assert.equal(otherCase(text, typed, solved), null, text);
  for (const text of ["What load does it fail at if the hole is 3 mm from the edge?", "Does it hold when the hole is patched?"]) assert.equal(fromResult(text, typed, solved), false, text);
  assert.match(otherCaseLines(otherCase("Does it hold with the hole plugged?", typed, solved)!, false).title, /an open hole of 6 mm at the centre/);
  for (const text of ["Does it hold with a hole?", "With a hole, what load does it fail at?", "Does it hold with the hole?", "Does it hold with a 6 mm hole?", "Which ply fails first with the 6 mm hole?", "Which ply fails first at the hole?",
    "What is the largest stress at the edge of the hole?", "What is the largest stress around the 6 mm hole?"]) assert.equal(fromResult(text, typed, solved), true, text);
  assert.match(otherCaseLines(otherCase("Does it hold with an 8 mm hole?", typed, solved)!, false).lines.join(" "), /use an 8 mm hole/);
});

test("an imported file's heading is its author's: nothing of a hole, a material or a size is taken from it", () => {
  const imported = stored("studio-import");
  for (const title of ["Panel 7: open hole test, 6.35 mm", "Panel 7: IM7 / 8552 [0/90]s, 40 mm tabs", "coupon.inp"]) {
    const solved = solvedCase({ ...imported, coupon: { ...imported.coupon!, title } })!;
    assert.deepEqual([solved.noHole, solved.material, solved.sizes.hole_diameter, solved.sizes.tab_length], [false, null, undefined, undefined], title);
    for (const text of ["Which ply fails first at the hole?", "What is the largest stress at the hole?"]) assert.equal(otherCase(text, form, solved), null, `${title}: ${text}`);
  }
});
