import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { modelAsksResults, routeMessage, type ChatState } from "../lib/chat-route";
import { solvedCase } from "../lib/other-case";
import type { Fields } from "../lib/studio-api";
import { exampleForm, type StudioForm } from "../lib/studio-form";
import { emptyPlate } from "../lib/studio-plate";

// A value asked for a part changed in words is not answered from the one solved, whatever the change is called (ADR-0099 amendment 26).
const stored = (name: string): Fields => { const held = JSON.parse(readFileSync(`tests/fixtures/${name}/fields.json`, "utf8")); return held.fields ?? held; };
const form: StudioForm = { ...exampleForm("2026-12-27"), library: "im7-8552" };
const TYPED = [form, { ...form, test: "open-hole tension", hole_diameter: "6" }, { ...form, library: "t300-5208", ply_1: "0", ply_2: "90", ply_3: "", ply_4: "" }];
const RESULTS = { strip: solvedCase(stored("studio")), bending: solvedCase(stored("studio-bending")), plate: solvedCase(stored("studio-plate-clamped")) };
const answered = (text: string, typed: StudioForm, solved: (typeof RESULTS)["strip"], reads: boolean): boolean => {
  const state = { form: typed, solved, readOnly: false, results: true, facts: true, api: true, modelReads: reads, onPlate: false, plates: false, plate: emptyPlate(), here: [], ready: true, step: null, about: null, thread: null, sections: true, kept: reads } as ChatState;
  const { route } = routeMessage(text, state);
  return !["other-case", "plan", "unread", "patterns", "check"].includes(route) && (route !== "model" || modelAsksResults(text, typed, true, solved));
};

const CHANGED = [
  "What is the largest stress with voids?", "What is the largest stress when one ply is cracked?", "What is the largest stress after an impact?", "What is the largest stress if a ply is missing?",
  "What is the largest stress with a missing ply?", "What is the largest stress with one ply missing?", "What is the largest stress with ply 3 broken?", "What is the largest stress with sanded faces?",
  "What is the largest stress with a resin rich layer?", "What is the largest stress with the grips slipping?", "What is the largest stress with the tabs debonded?", "What is the largest stress when wet?",
  "What is the largest stress in service?", "What is the largest stress with the plies the other way round?", "What is the largest stress with the layup reversed?", "What is the largest stress with plies rotated?",
  "What is the largest stress with residual stress included?", "What is the largest stress with E2 doubled?", "What is the largest stress with a Poisson ratio of 0.4?", "What is the largest stress with G12 of 3 GPa?",
  "What is the largest stress with lower E2?", "What is the largest stress with no tabs?", "What is the largest stress with one tab?", "What is the largest stress with other fibres?",
  "What is the largest stress with another coupon?", "What is the largest stress with one less ply?", "What is the largest stress with only one ply?", "What is the largest stress with only 0 plies?",
  "What is the largest stress with less load?", "What is the largest stress with most of the load?", "What is the largest stress with the smallest load?",
  "What is the largest stress with bending added?", "What is the largest stress with fixed grips?", "What is the largest stress with smaller strips?",
  "What is the largest stress with the lowest modulus?", "What is the largest stress with different grips?", "What is the largest stress with all plies at 0?", "What is the largest stress with the top ply gone?",
  "What is the largest stress with the top ply failed?", "What is the largest stress after first ply failure?", "What is the largest stress once a ply has failed?", "What is the largest stress with one failed ply?",
  "What is the largest stress with failed fibres?", "What is the largest stress with uneven loading?", "What is the largest stress with an uneven pull?", "What is the largest stress with load on one side?",
  "What is the largest stress with load on one face?", "What is the largest stress with weaker plies?", "What is the largest stress with stronger plies?", "What is the largest stress with stiffer fibres?",
  "What is the largest stress with softer resin?", "What is the largest stress with a tougher matrix?", "What is the largest stress with thicker plies?", "What is the largest stress with more plies?",
  "What is the largest stress with fewer plies?", "What is the largest stress with a cheaper prepreg?", "What is the largest stress with a better laminate?", "What is the largest stress with worse grips?",
  "What is the largest stress with damaged plies?", "What is the largest stress with a wider coupon?", "What is the largest stress with looser grips?", "What is the largest stress with heavier plies?",
  "What is the largest stress with old material?", "What is the largest stress with aged resin?", "What is the largest stress with woven plies?", "What is the largest stress with clamped edges?",
  "What is the largest stress with no friction?", "What is the largest stress with a finer mesh?", "What is the largest stress with half the plies?", "What is the largest stress with the weaker material?",
  "What is the largest stress for weaker plies?", "What is the largest stress using weaker plies?", "What is the largest stress on weaker plies?", "Largest stress in a stiffer laminate?",
  "Largest stress in a laminate with weaker plies", "What is the tip displacement with weaker plies?", "Where is the largest stress with weaker plies?", "Which ply has the largest stress with softer plies?",
  "What is the reaction force with stiffer plies?", "What is the strain with lower modulus plies?", "What is the strain with a higher stiffness?", "What is the strain with a lower modulus?",
  "What is the largest stress with reduced stiffness?", "What is the largest stress with E1 reduced?", "What is the largest stress with the strength cut in half?", "What would the stress be in a weaker material?",
  "What is the largest stress with porosity?", "What is the largest stress with wavy fibres?", "What is the largest stress with better bonding?", "largest stress w/ weaker plies",
  "Weaker plies: what is the largest stress?", "What do weaker plies do to the largest stress?", "Say the plies are weaker. What is the largest stress?", "weaker plies?",
  "Why is the largest stress so high with weaker plies?", "Show the working for the largest stress with weaker plies", "What is the largest stress at lower stiffness?", "What is the largest stress when the plies are weaker?",
  "What is the largest stress for the same coupon but weaker?"];
const OWN = [
  "What is the largest stress with the ply and element it is in?", "Give me the max stress with its x and y position", "Show the largest stress with a table", "List the stresses with the ply numbers",
  "Which ply has the highest stress in tension?", "What is the largest stress in the outer plies?", "What is the stress in the fibre direction?", "What is the largest stress in the coupon under this load?",
  "What is the largest stress when it is loaded?", "What is the largest stress once loaded?", "What is the largest stress at the applied load?", "What is the peak stress with this layup?",
  "What is the largest stress with this material?", "What is the largest stress using Tsai-Wu?", "What is the failure index using Hashin?", "What is the failure index with the max stress criterion?",
  "What is the largest stress after the last increment?", "What is the reaction when pulled 1 mm?", "What is the displacement at full load?", "What is the largest stress in inner plies?",
  "Compare the stress in the 0 plies with the 90 plies", "What is the difference between the top and bottom ply?", "How does the stress vary with depth?", "How does the stress change through the thickness?",
  "What is the stress between plies?", "What is the largest stress near the grips?", "What is the largest stress near the tabs?", "What is the largest stress away from the grips?",
  "largest stress in ply 3 with units please", "What is the strain in the most stressed ply?", "What is the largest stress and where is it?", "What is the largest stress, but in psi?",
  "Largest stress but only in ply 2", "What is the stiffness of the laminate?", "What is the modulus of the laminate?", "How much load does the coupon carry with this setup?",
  "What stress do the plies see?", "What is the average stress in adjacent plies?", "Which plies have the lowest stress?", "What is the largest stress in the coupon's middle?",
  "What is the largest stress to report?", "What is the largest stress for my report?", "What is the largest stress in a single ply?", "Largest stress in each ply with its angle",
  "What is the largest stress of the model with the mesh shown?", "What is the largest stress on both faces?", "Where is it highest, with coordinates to 2 decimals?", "What is the largest stress when fully loaded?",
  "What is the largest stress in the weaker plies?", "What is the largest stress in the 90 plies?", "What is the largest stress with its sign?", "Largest stress with the ply it is in",
  "What is the largest stress with the current mesh?", "Why is the stress high with this layup?", "What is the failure index in the failed ply?"];

test("a value asked for a changed part is never answered from the one solved, whatever is typed on the page", () => {
  for (const [name, solved] of Object.entries(RESULTS)) for (const typed of TYPED) for (const reads of [true, false]) for (const text of CHANGED) assert.ok(!answered(text, typed, solved, reads), `${name}: ${text}`);
});

test("a question of the case solved is answered as before", () => {
  for (const typed of TYPED) for (const text of OWN) assert.ok(answered(text, typed, RESULTS.strip, true), text);
});
