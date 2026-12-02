/** One change to try after a wing's or a repair's result (ADR-0165 and its amendment 1): the API's answers, as the page reads them and
 * puts them into the chat's words. The answers are the API's own (`scripts/wing-choices.py`, `scripts/repair-choices.py`, held to the
 * API by `api/tests/test_wings_api.py` and `api/tests/test_repairs_api.py`). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { asksChangeToTry, readWingSuggestion, suggestionPreview, wingSuggestionLines } from "../lib/wing-suggestion";
import { readRepairSuggestion, repairSuggestionLines, repairSuggestionPreview } from "../lib/repair-suggestion";
import { previewRows } from "../lib/wing-chat";

const fixture = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}`, "utf8"));

test("a wing's change to try leads with the change, then the lowest margin before and after and the mass it adds (ADR-0165)", () => {
  const answer = readWingSuggestion(fixture("wing/caps-suggestion.json"));
  assert.equal(answer.state, "found");
  assert.equal(answer.basis, "per_mass");
  const lines = wingSuggestionLines(answer);
  assert.equal(lines.heading, "Add 2 0° plies to the spar caps from the root to 25 % span");
  assert.equal(lines.line, "Lowest margin +0.894 → +1.114 · 0.0513 kg added, one side");
  assert.equal(lines.basis, "The most margin for the mass it adds, of the changes tried.");
  assert.match(lines.why ?? "", /^The lowest margin is longitudinal compression in the upper skin 0° ply, at the root, case 6/);
  // what else was tried, each with its margin and mass, under Details; the skin's larger rise weighs more for each kilogram
  assert.ok(lines.details.includes("Add 2 0° plies to the skin from the root to 25 % span: lowest margin +1.115, 0.0781 kg added."));
  assert.match(lines.details.at(-1) ?? "", /The finite element check confirms a change once applied\.$/);
});

test("a wing's pick is shown on the chat's own preview card, its Apply giving the wing the engine changed", () => {
  const answer = readWingSuggestion(fixture("wing/caps-suggestion.json"));
  const preview = suggestionPreview(answer);
  assert.ok(preview);
  assert.deepEqual(preview.wing, answer.suggestion?.wing);
  assert.equal(preview.words, answer.suggestion?.words);
  const rows = previewRows(preview);
  assert.deepEqual(rows[0], { label: "Lowest margin", before: "+0.894", after: "+1.114", better: true });
});

test("a wing with no change to suggest says why, and an answer that is not one is refused", () => {
  const none = readWingSuggestion({ state: "none", reason: "None of the changes tried raises the lowest margin by more than 1 %.", units: { mass: "kg" }, seconds: 0.5, tried: [] });
  assert.equal(suggestionPreview(none), null);
  assert.deepEqual(wingSuggestionLines(none), { heading: "No change to suggest", line: null, basis: "None of the changes tried raises the lowest margin by more than 1 %.",
    why: null, details: [] });
  assert.throws(() => readWingSuggestion({ state: "found", units: {}, seconds: 1 }));
  assert.throws(() => readWingSuggestion({ state: "maybe", units: {}, seconds: 1 }));
});

test("a repair's change to try names the change and its first limit by hand before and after, at the stated load (ADR-0165 amendment 1)", () => {
  const flush = readRepairSuggestion(fixture("repair/example-suggestion.json"));
  const lines = repairSuggestionLines(flush);
  assert.equal(lines.heading, "Make the bondline 0.15 mm thick");
  assert.equal(lines.line, "First limit by hand 237.1 N/mm → 290.3 N/mm · load 100 N/mm");
  assert.equal(lines.basis, "Of the changes tried, the one that raises the first limit most.");
  assert.match(lines.why ?? "", /offered up to 0\.25 mm, what a film adhesive gives\.$/);
  // the steps are long already: longer ones, one more and a longer cover each leave the limit where it was, and say so
  assert.deepEqual(lines.details.slice(0, 3), ["Make each step 18.75 mm long: first limit 237.1 N/mm.", "Cut one more step: first limit 237.1 N/mm.",
    "Make the cover plies' overlap 18.75 mm: first limit 237.1 N/mm."]);
  const preview = repairSuggestionPreview(flush);
  assert.ok(preview);
  assert.equal(preview.repair.adhesive && (preview.repair.adhesive as Record<string, unknown>).thickness, 0.15);
  // a patch bonded on top lists its plies, so no step is added to it (no angle is guessed)
  const external = repairSuggestionLines(readRepairSuggestion(fixture("repair/external-suggestion.json")));
  assert.ok(!external.details.some((d) => d.startsWith("Cut one more step")));
});

test("a change to try is asked in the engineer's words, and a change or a question of the result is not one", () => {
  for (const asked of ["suggest one change", "what should I change?", "how do I make the wing pass", "how can I raise the margin", "suggest a change to the repair",
    "any suggestions?", "how can i make the repair stronger", "recommend a design change", "where should i add plies", "what's the best change to make",
    "how do i raise the first limit", "how to get more margin per kg", "any recomendation for the patch", "suggest something"]) assert.ok(asksChangeToTry(asked), asked);
  for (const other of ["add 2 0° plies to the spar caps from the root to 40% span", "make each step 0.5 in", "what is the margin", "which part fails first",
    "what is the bondline thickness", "where is the lowest margin", "what limits the repair"]) assert.ok(!asksChangeToTry(other), other);
});
