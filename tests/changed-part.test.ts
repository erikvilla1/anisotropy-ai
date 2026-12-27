import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { modelAsksResults, routeMessage, type ChatState } from "../lib/chat-route";
import { otherCase, otherCaseLines, solvedCase } from "../lib/other-case";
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
  "What is the largest stress with less load?", "What is the largest stress with most of the load?", "What is the largest stress with the smallest load?", "What is the largest stress with bending added?",
  "What is the largest stress with fixed grips?", "What is the largest stress with smaller strips?", "What is the largest stress with the lowest modulus?", "What is the largest stress with different grips?",
  "What is the largest stress with all plies at 0?", "What is the largest stress with the top ply gone?", "What is the largest stress with the top ply failed?", "What is the largest stress after first ply failure?",
  "What is the largest stress once a ply has failed?", "What is the largest stress with one failed ply?", "What is the largest stress with failed fibres?", "What is the largest stress with uneven loading?",
  "What is the largest stress with an uneven pull?", "What is the largest stress with load on one side?", "What is the largest stress with load on one face?", "What is the largest stress with weaker plies?",
  "What is the largest stress with stronger plies?", "What is the largest stress with stiffer fibres?", "What is the largest stress with softer resin?", "What is the largest stress with a tougher matrix?",
  "What is the largest stress with thicker plies?", "What is the largest stress with more plies?", "What is the largest stress with fewer plies?", "What is the largest stress with a cheaper prepreg?",
  "What is the largest stress with a better laminate?", "What is the largest stress with worse grips?", "What is the largest stress with damaged plies?", "What is the largest stress with a wider coupon?",
  "What is the largest stress with looser grips?", "What is the largest stress with heavier plies?", "What is the largest stress with old material?", "What is the largest stress with aged resin?",
  "What is the largest stress with woven plies?", "What is the largest stress with clamped edges?", "What is the largest stress with no friction?", "What is the largest stress with a finer mesh?",
  "What is the largest stress with half the plies?", "What is the largest stress with the weaker material?", "What is the largest stress for weaker plies?", "What is the largest stress using weaker plies?",
  "How can I see the largest stress with weaker plies?", "How do I get the largest stress with weaker plies?", "How should I read the largest stress with voids?", "How would we find the largest strain with a softer resin?",
  "What is the largest stress on weaker plies?", "Largest stress in a stiffer laminate?", "Largest stress in a laminate with weaker plies", "What is the tip displacement with weaker plies?",
  "Where is the largest stress with weaker plies?", "Which ply has the largest stress with softer plies?", "What is the reaction force with stiffer plies?", "What is the strain with lower modulus plies?",
  "What is the strain with a higher stiffness?", "What is the strain with a lower modulus?", "What is the largest stress with reduced stiffness?", "What is the largest stress with E1 reduced?",
  "What is the largest stress with the strength cut in half?", "What would the stress be in a weaker material?", "What is the largest stress with porosity?", "What is the largest stress with wavy fibres?",
  "What is the largest stress with better bonding?", "largest stress w/ weaker plies", "Weaker plies: what is the largest stress?", "What do weaker plies do to the largest stress?",
  "Say the plies are weaker. What is the largest stress?", "weaker plies?", "Why is the largest stress so high with weaker plies?", "Show the working for the largest stress with weaker plies",
  "What is the largest stress at lower stiffness?", "What is the largest stress when the plies are weaker?", "What is the largest stress for the same coupon but weaker?", "What is the largest stress with recycled fibres?",
  "What is the largest stress with cheaper carbon?", "What is the largest stress with a tapered coupon?", "What is the largest stress with rounded edges?", "What is the largest stress with a curved specimen?",
  "What is the largest stress with sharp corners?", "What is the largest stress with hybrid plies?", "What is the largest stress with stitched plies?", "What is the largest stress with toughened epoxy?",
  "What is the largest stress with a metal core?", "What is the largest stress with foam?", "What is the largest stress with a countersink?", "What is the largest stress with sinusoidal loading?",
  "What is the largest stress with a faster pull?", "What is the largest stress with the load offset?", "What is the largest stress with one grip rotated?", "What is the largest stress with manufacturing defects?",
  "What is the largest stress with a lay-up error?", "What is the largest stress with lower quality material?", "What is the largest stress with bio-based resin?", "What is the largest stress with the fibres misplaced?",
  "What is the largest stress with less fibre?", "What is the largest stress with a lower fibre volume?", "What is the largest stress with resin pockets?", "What is the largest stress when dropped?",
  "What is the largest stress when immersed in fuel?", "What is the largest stress in winter?", "What is the largest stress at altitude?", "What is the largest stress under vibration?",
  "What is the largest stress at high temperature?", "What is the largest stress after 1000 cycles?", "What is the largest stress after ten years?", "What is the largest stress in a sandwich panel?",
  "What is the largest stress with the outer plies in the middle?", "What is the largest stress with every ply at the same angle?", "What is the largest stress with the fibres across the load?", "What is the largest stress after the first ply fails?",
  "What is the largest stress after a ply breaks?", "What is the largest stress if the load is at the center?", "What is the largest stress with the load at the middle?", "What is the largest stress with non-linear material behaviour?",
  "The plies are weaker. What is the largest stress?", "The resin is tougher. What is the largest stress?", "Let the plies be weaker. What is the largest stress?", "Pretend the resin is brittle. What is the largest stress?",
  "Take a tougher resin. What is the largest stress?", "Take weaker plies. What is the largest stress?", "Largest stress weaker plies", "Peak stress in the damaged state",
  "Peak stress in the repaired coupon", "Peak stress provided the plies are weaker", "Peak stress as long as the plies are weaker", "Peak stress were the plies weaker",
  "Peak stress had the plies been weaker", "Peak stress should the plies be weaker", "Peak stress in case the plies are weaker", "Peak stress unless the plies are weaker",
  "Peak stress under weaker plies", "Peak stress because of porosity", "Peak stress due to a void", "Peak stress including residual stress",
  "Peak stress including thermal stress", "Peak stress ignoring the resin", "Peak stress ignoring the 90 plies", "Peak stress plus thermal load",
  "Peak stress on a colder day", "Peak stress during cure", "Peak stress before cure", "Peak stress until it breaks",
  "Peak stress as the plies get weaker", "Peak stress as the resin softens", "Peak stress as it heats up", "How about weaker plies?",
  "What about weaker plies?", "What about a tougher resin?"];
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
  "What is the largest stress with the current mesh?", "Why is the stress high with this layup?", "What is the failure index in the failed ply?", "What is the largest stress with respect to the ply axes?",
  "What is the largest stress when I hover over the middle?", "What is the largest stress, given the boundary conditions?", "What is the largest stress with the boundary conditions I set?", "What is the largest stress when all is said and done?",
  "What is the largest stress for a quick sanity check?", "What is the largest stress in the picture?", "What is the largest stress with this setup in place?", "What is the largest stress when the coupon is pulled by its ends?",
  "What is the largest stress when the ends are pulled?", "What is the largest stress with the bottom end held and the top pulled?", "What is the largest stress once the load is on?", "What is the largest stress under tension?",
  "What is the largest stress under the load?", "What is the largest stress under this pull?", "What is the largest stress under these conditions?", "What is the largest stress during the test?",
  "What is the largest stress before failure?", "What is the largest stress before it breaks?", "What is the largest stress on a ply basis?", "What is the largest stress on an element?",
  "What is the largest stress including the tabs?", "What is the largest stress including the grip region?", "What is the largest stress excluding the grips?", "What is the largest stress ignoring the ends?",
  "What is the largest stress in the stiff plies?", "What is the largest stress in the stiffest ply?", "What is the largest stress in the weak direction?", "What is the largest stress with positive sign?",
  "What is the largest tensile stress with its load step?", "What is the largest stress with the mesh I picked?", "What is the largest stress with my mesh?", "What about ply 3?",
  "What about the 90 plies?", "What about the largest strain?", "What about shear?", "How about in ply 2?",
  "What about the bottom face?", "What about the edges?", "And the strain, but for ply 4?", "What is the strain when it carries the full load?",
  "What is the stress when the load is at its peak?", "What is the stress as a fraction of strength?", "What is the stress as a percentage of the allowable?", "Give the largest stress as a table",
  "What is the thermal stress?", "What is the largest stress due to the load?", "What is the largest stress due to the pull?", "What is the largest stress because of the grips?",
  "What is the highest stress for ply 1 with the outer face up?", "What is the largest stress with the stress concentration at the tabs?", "What is the peak stress near the thick end?", 
  "What is the largest stress if any?", "What is the largest stress with two decimals?", "What is the largest stress when I pull it like this?", "What is the largest stress when stretched like this?",
  "What is the largest stress for comparison with the hand calculation?", "What is the largest stress with the load I gave?", "What is the largest stress with my inputs?", "What is the largest stress with the settings I chose?",
  "What is the largest stress with the default settings?", "What is the largest stress with everything as it is?", "What is the largest stress with this carbon fibre?", "What is the largest stress with this carbon epoxy?",
  "What is the largest stress using your solver?", "What is the largest stress using CalculiX?", "What is the largest stress using FEA?", "What is the largest stress using classical lamination theory?",
  "What is the largest stress using the shell model?", "What is the largest stress using the averaged values?", "What is the largest stress using nodal averaging?", "What is the largest stress after solving?",
  "What is the largest stress after the analysis finished?", "What is the largest stress when the analysis is done?", "What is the largest stress when you look at all plies?", "What is the largest stress when you compare all the plies?",
  "What is the largest stress when viewed from the top?", "What is the largest stress when averaged over the width?", "What is the largest stress when considering all plies?", "What is the largest stress when I look near the tab?",
  "What is the largest stress when measured in the ply axes?", "What is the largest stress when measured along the fibre?", "What is the largest stress given these inputs?", "What is the largest stress but not at the corner?",
  "What is the largest stress in off-axis plies?", "What is the largest stress in angled plies?", "What is the largest stress in various plies?", "What is the largest stress in different plies?",
  "What is the largest stress in particular plies?", "What is the largest stress in certain layers?", "What is the largest stress in consecutive plies?", "What is the largest stress in remaining plies?",
  "What is the largest stress in carbon fibres?", "Which ply is the worst when it comes to shear?", "Where is the largest stress when looking from above?", "Where is the largest stress with regard to the free edge?",
  "Give me the largest stress with a short explanation", "Give me the largest stress with context", "Give me the largest stress using plain words", "Why is the stress largest at the edge when the load is uniform?",
  "Why is the stress larger in the 0 plies when they are all pulled the same?", "Why is there transverse stress when I only pull along x?", "Why is the reaction so low with this stiff material?", "When you say largest stress, which direction is it?",
  "Is that stress high for carbon fibre?", "How does the largest stress compare with the strength?", "How does the largest stress compare with the strength of the material?", "How does the largest stress compare with the allowable?",
  "How does the largest stress compare with theory?", "What stress do I get when I click on element 20?", "What is the largest strain with the ply it occurs in?", "What is the largest strain with the corresponding stress?",
  "What is the largest stress with the associated strain?", "What is the largest stress with the matching ply?", "What is the largest stress with the grips clamped as they are?", "What is the largest stress with the grips coupled?",
  "What is the largest stress with coupled grips?"];

test("a value asked for a changed part is never answered from the one solved, whatever is typed on the page", () => {
  for (const [name, solved] of Object.entries(RESULTS)) for (const typed of TYPED) for (const reads of [true, false]) for (const text of CHANGED) assert.ok(!answered(text, typed, solved, reads), `${name}: ${text}`);
});

test("a question of the case solved is answered as before", () => {
  // not refused as another case: a question the page answers in no way of its own still goes to the model
  for (const typed of TYPED) for (const text of OWN) assert.notEqual(otherCase(text, typed, RESULTS.strip)?.named[0], "another case", text);
});

test("the answer says which words it could not take, and never that another case was asked of", () => {
  const { lines } = otherCaseLines(otherCase("What is the largest stress with weaker plies?", form, RESULTS.strip)!, false);
  assert.match(lines[0], /^“with weaker plies” could not be read as part of a question about the case solved, so no number is given: it may describe another one\.$/);
});
