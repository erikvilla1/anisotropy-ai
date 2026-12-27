/** A question of another joint than the one worked is never answered from it (ADR-0184 amendment 55). */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { compareAsked } from "../lib/joint-compare";
import { withSolved } from "../lib/joint-other-case";
import { jointAnswer, jointElsewhere, jointQuestion, plannedElsewhere } from "../lib/joint-chat";
import type { JointReport, JointTable } from "../lib/joint";

const held = (name: string): { joint: JointTable; report: JointReport } => JSON.parse(readFileSync(`tests/fixtures/joint/${name}.json`, "utf8"));
const LAP = held("example-answer");
const said = (question: string, { joint } = LAP) => { const compares = !!compareAsked(question, joint); return jointElsewhere(compares ? undefined : jointQuestion(question), joint, question, compares); };

const ANOTHER = [
  "What is the elastic limit load if the overlap is 64 mm?",
  "What is the peak shear stress if the overlap is doubled?",
  "What is the peak shear stress if the overlap is half as long?",
  "What is the peak shear stress with a thicker bondline?",
  "What is the peak shear stress if the adhesive is twice as thick?",
  "What is the peak shear stress if the adherends are steel?",
  "What is the elastic limit load if the adherends are aluminium?",
  "What load does it fail at with a ductile adhesive?",
  "What is the peak shear stress with an epoxy paste instead?",
  "What is the elastic limit load if the joint is twice as wide?",
  "What is the peak shear stress if the load is doubled?",
  "What is the peak shear stress at twice the load?",
  "What is the elastic limit load at minus fifty degrees?",
  "What is the elastic limit load if it is hot and wet?",
  "What is the elastic limit load with only one step?",
  "What is the elastic limit load with six steps?",
  "What is the elastic limit load if it is a double lap joint?",
  "What is the peak shear stress if the adherends are half as thick?",
  "What is the peak shear stress at 500 N/mm?",
  "What is the peak shear with a 0.3 mm bondline?",
  "How far does the shear stress drop at the middle if the overlap is halved?",
  "What force does each adherend carry if the load is 400 N/mm?",
  "What is the largest shear stress if it is pushed instead?",
  "What is the peak shear in compression?",
  "What load does it fail at with titanium plates?",
  "What is the elastic limit load with a stiffer adhesive?",
  "What is the largest shear stress with FM 300 film?",
  "What would the peak be for a 2 in overlap?",
  "What is the elastic limit load if the bond is thinner?",
  "How much can it carry without the third step?",
  "What is the peak shear stress for a single step?",
  "What is the largest shear stress when it is cold?",
  "What load can it take after hot wet ageing at 82 °C?",
  "What is the limit load for a scarf joint?",
  "How much load can it carry if it is bolted too?",
  "What is the peak if the adhesive modulus is 1000 MPa?",
  "What is the elastic limit load if the shear strength is 50 MPa?",
  "What is the largest shear stress with twelve millimetre steps?",
  "How long should the overlap be if the adherends are steel?",
  "How thick should the bondline be if the load is doubled?",
  "What is the largest shear stress with 3 mm thick adherends?",
  "What is the shear stress at the middle at twice the load?",
  "What load does the step 2 transfer if the steps are longer?",
  "What is the peak shear stress of a wider joint?",
  "What is the peak for [0/90]s laminates?",
  "What is the peak shear stress if both laminates were glass?",
  "What is the elastic limit load at half the bond thickness?",
  "What is the peak shear if there were no steps?",
  "What is the peak with double the steps?",
];
/** The same said in words alone, with no digit and no word of change the reader knows (amendment 56). */
const DESCRIBED = [
  "What is the elastic limit load once the glue has been squeezed nearly to nothing?",
  "What is the elastic limit load with a starved bondline?",
  "What is the elastic limit load if the paste went on generously?",
  "How much load does it carry elastically with a fat glue line?",
  "What is the elastic limit load when the adhesive layer is paper thin?",
  "What is the elastic limit load for a bondline full of voids?",
  "At what load does the adhesive start to yield if we bond it with a skim of paste?",
  "What is the elastic limit load for a strap joint?",
  "What is the elastic limit load of a tubular joint?",
  "What is the elastic limit load for a T-joint of the same plates?",
  "What is the elastic limit load when the plates are joined end to end?",
  "What is the elastic limit load if a third plate is sandwiched in?",
  "What is the elastic limit load with a cover plate on either side?",
  "What is the elastic limit load as a tongue-and-groove joint?",
  "What load can it carry before yielding with the steps smoothed into a ramp?",
  "What is the elastic limit load at cruise altitude?",
  "What is the elastic limit load on a desert runway?",
  "What is the elastic limit load after a winter outdoors?",
  "What is the elastic limit load in a freezer?",
  "What is the elastic limit load near the exhaust?",
  "What is the elastic limit load after years in seawater?",
  "What is the elastic limit load once the joint has soaked up humidity?",
  "What is the elastic limit load under repeated loading?",
  "What load does the joint fail at if it is pulled quickly?",
  "What load does it fail at with poor surface preparation?",
  "What is the breaking load for a joint the length of my hand?",
  "How much can it carry with a corner of the bond missing?",
  "What is the elastic limit load with the load off centre?",
  "What is the elastic limit load with a brittle glue?",
  "What is the elastic limit load of a narrow one?",
  "What is the peak shear stress in a sloppy bond?",
  "What is the peak shear stress with rounded overlap ends?",
  "Where is the shear stress highest on a curved part?",
  "What force does each adherend carry when it is overloaded sideways?",
  "What is the elastic limit load at room temperature after postcuring?",
  "What is the elastic limit load when the adherends are bent beforehand?",
  "What is the elastic limit load with the plates edge to edge?",
  "What is the elastic limit load with only the first step bonded?",
  "What is the elastic limit load with hardly any glue?",
  "What is the elastic limit load with little adhesive in the bondline?",
  "What is the elastic limit load when the load is on one side only?",
  "What is the elastic limit load of a small joint?",
  "What is the elastic limit load when some of the steps are not bonded?",
  "What is the elastic limit load with much adhesive?",
  "What is the elastic limit load once the surface is not good?",
  "What is the elastic limit load with the glue smeared on by a trainee?",
  "What is the elastic limit load for a flanged version?",
  "What is the elastic limit load when the bond is as deep as a coin?",
  "What is the elastic limit load in a joggled lap?",
  "What is the elastic limit load on Mars?",
  "What is the elastic limit load with moisture in the glue?",
  "What is the elastic limit load for a pipe coupling?",
  "What load will it hold elastically after lightning?",
  "What is the elastic limit load at the end of its life?",
  "What is the elastic limit load with the plates crossed?",
  "What is the elastic limit load if nobody clamps it during cure?",
  "What is the elastic limit load when the adhesive is not there at the middle?",
  "What is the elastic limit load for the same joint in a hot engine bay?",
  "What is the elastic limit load with the overlap ends free of adhesive?",
  "What is the elastic limit load with the load in the transverse direction?",
  "What is the elastic limit load as a lap joint with equal steps?",
  "What is the elastic limit load with the adhesive's thickness varying along the bond?",
  "What is the elastic limit load when the load is in the other direction?",
  "What is the elastic limit load when the bond is loaded near one end?",
  "What is the elastic limit load with bubbles trapped in the film?",
  "What is the elastic limit load if the glue pools at one end?",
  "What is the elastic limit load with a wedge shaped bondline?",
  "What elastic limit load would a cylindrical version have?",
  "What is the elastic limit load when the plates sit at right angles?",
  "What is the elastic limit load with both plates folded back on themselves?",
  "What is the elastic limit load at the bottom of the ocean?",
  "What is the elastic limit load after a long soak?",
  "What load does a contaminated bond take elastically?",
  "What is the elastic limit load for a patch on a hole?",
  "What is the elastic limit load midwinter in Alaska?",
  "What is the elastic limit load when cooled by liquid nitrogen?",
  "What is the elastic limit load of the joint made by hand in a garage?",
  "The glue came out twice as runny. What is the elastic limit load?",
  "The joint now lives in a steam room. What load does it fail at?",
  "What is the elastic limit load with a gap between the plates?",
  "What is the elastic limit load as a mortise joint?",
  "What is the elastic limit load with the load applied suddenly?",
  "What is the elastic limit load with the overlap cut down?",
  "What is the elastic limit load with the adhesive applied in dots?",
  "What is the elastic limit load if the sheets were mirror polished?",
  "What load would an oily bond take before yielding?",
  "What is the elastic limit load with the plates hinged?",
  "What is the elastic limit load for a joint like that on a ship's hull?",
  "What is the elastic limit load with a cavity halfway along the bond?",
  "What is the elastic limit load when the joint sits in jet fuel?",
  "What is the elastic limit load once the resin ages?",
  "What is the elastic limit load for a finger joint?",
  "What is the elastic limit load with the glue spread like butter?",
  "What is the elastic limit load in a joint with staggered ends?",
  "How much could it carry elastically with an extra strap underneath?",
  "What is the elastic limit load at dawn in the Arctic?",
  "What is the elastic limit load with the plates twisted?",
  "What is the elastic limit load when the glue is barely there?",
  "What is the elastic limit load with the adhesive in two layers?",
  "What is the elastic limit load of a ring joint?",
  "What is the elastic limit load at sea level versus orbit?",
  "Pretend the overlap shrank. What is the elastic limit load?",
  "What is the elastic limit load with the skins crimped?",
];
/** Questions of the joint worked as people put them, and its own statement said again with the question. */
const ASKED = [
  "What's the elastic limit load, please?",
  "Can you tell me the elastic limit load again?",
  "I need the elastic limit load for my report.",
  "How much can the joint take before the adhesive goes plastic?",
  "At what load does the glue begin to yield?",
  "What load makes the adhesive yield first?",
  "Is the joint safe at this load?",
  "How close are we to the elastic limit?",
  "What is the maximum shear stress in the adhesive and where does it occur?",
  "How big is the peak adhesive shear?",
  "Give me the highest shear stress in the bond.",
  "Which end of the overlap is the most stressed?",
  "What is the breaking load of this joint?",
  "How many newtons per millimetre can it carry?",
  "How far below the limit are we?",
  "Could it carry more?",
  "Does any part of the bond yield?",
  "What would you say is the weakest place in the joint?",
  "What is the ratio of the peak to the average shear stress?",
  "How much of the load has moved to the other plate by the middle?",
  "What is the shear stress halfway along?",
  "Show me the results.",
  "Summarise the result in one sentence.",
  "What failure load do you predict for the joint shown?",
  "What are the assumptions?",
  "What does the elastic limit mean here?",
  "Remind me what the peak was.",
  "Thanks, and what is the failure load?",
  "Hi, what's the maximum load per unit width that keeps the adhesive elastic?",
  "What is the reserve factor?",
  "What's the elastic limit load for this stepped joint as solved?",
  "Is the shear stress uniform along the bond?",
  "Why is the shear higher at the ends?",
  "Explain the elastic limit load to me.",
  "What is the elastic limit load in pounds per inch?",
  "How strong is it?",
  "What will fail first, the adhesive or the plates?",
  "What tension per millimetre of width will start the glue yielding?",
  "How heavily can I load this joint before it stops being elastic?",
  "What is the biggest pull it can take without permanent deformation?",
  "At which location is the adhesive under the most shear?",
  "Where should I expect failure to begin?",
  "Is there any reserve left at the present load?",
  "By how much could I raise the load before yielding?",
  "Tell me the largest adhesive stress and which step it is in.",
  "Does the bond stay elastic all the way along?",
  "What fraction of the elastic limit is the applied load?",
  "How is the load shared between the steps?",
  "Which of the four steps is most heavily loaded?",
  "What does the shear look like in the middle of the overlap?",
  "What is the lowest shear stress in the bond?",
  "Would you trust this joint at the stated load?",
  "Give the elastic limit load and the margin of safety.",
  "What is the ultimate load of the bond?",
  "How much force is left in the left laminate after the second step?",
  "What is the shear stress in the film adhesive at the end of the overlap?",
  "Our stress engineer asks for the elastic limit load of the joint.",
  "Roughly how much load can it carry?",
  "What's the limiting load, and what limits it?",
  "What load corresponds to first yield of the adhesive?",
  "How does the peak shear compare with the adhesive's strength?",
  "is it ok at this load",
  "whats the max shear and where",
  "wats the elastic limt load",
  "max load before the glue yeilds?",
  "Could you double-check the elastic limit load?",
  "Please report the joint's elastic limit as a load per unit width.",
  "How hard can we pull on it before the glue gives up?",
  "What's the most load the bond tolerates elastically?",
  "Which end is more critical and why?",
  "What load would put the adhesive right at its limit?",
  "What is the governing load of the joint?",
  "Does the adhesive survive 250 N/mm?",
  "How many times the applied load is the elastic limit?",
  "Can I quote 386 N/mm as the elastic limit?",
  "Where does the highest shear show up along the overlap?",
  "What does the bond see at the end of step 1?",
  "What's the difference between the elastic limit and the failure load?",
  "Is the elastic limit load higher than the applied load?",
  "What is the shear in the glue where the overlap begins?",
  "Which adherend carries most of the load in the middle?",
  "How comfortable is the margin at this load?",
  "I'm writing the stress report, what elastic limit load do I put in?",
  "For the joint above, what is the elastic limit load?",
  "With the numbers I gave you, what load does it fail at?",
  "At what running load does plasticity set in?",
  "What is the elastic limit load of the joint I described?",
  "In plain words, how strong is this bond?",
  "Based on the results, what load is allowed?",
  "What load can the joint sustain while staying elastic?",
  "What's the critical load for the adhesive in this configuration?",
  "How is the elastic limit load worked out?",
  "Which load brings the adhesive to its yield stress?",
  "How far can I go with the load?",
  "What is the allowable running load if I want no yielding?",
  "What does the calculation say about the elastic limit?",
  "Where does the adhesive work hardest, and how hard?",
  "What load level triggers yielding in the bond?",
  "Is the glue anywhere near its strength?",
  "How evenly is the shear spread along the bond?",
  "What is the safety margin against yielding?",
  "What is the peak shear stress for the current inputs?",
  "How many N/mm until the bond yields?",
  "What would make it fail?",
  "Just give me the number: elastic limit load.",
  "What is the largest load for which the adhesive behaves linearly?",
  "What's the shear at the free end of the overlap?",
  "Elastic limit load?",
  "Remember the joint from before? What was its elastic limit load?",
  "In MPa, what is the highest adhesive shear?",
  "What percentage of its strength is the adhesive using at the peak?",
  "Two laminates of 60 GPa are bonded over 4 steps of 8 mm with a film adhesive 0.15 mm thick, G = 700 MPa, shear strength 35 MPa. The load is 250 N/mm. What is the elastic limit load?",
  "The left laminate and the right laminate, E = 60 GPa, are joined by a stepped lap of 4 steps. The film adhesive is 0.15 mm thick and its shear modulus is 700 MPa. What is the elastic limit load?",
  "I have a stepped lap joint with a 32 mm overlap, a bondline of 0.15 mm and a load of 250 N/mm. What is the peak shear stress?",
  "A 32 mm stepped lap joint carries 250 N/mm. What load would make the adhesive yield?",
  "What is the peak shear stress at 250 N/mm with a 0.15 mm bondline and a 32 mm overlap?",
];
const THIS = [
  "What is the peak shear stress?",
  "What is the elastic limit load?",
  "Is it still elastic at this load?",
  "Where is the shear stress highest?",
  "What is the shear stress at the end of step 2?",
  "What force does each adherend carry?",
  "What is the peak shear stress at 250 N/mm?",
  "What is the peak shear stress with a bondline of 0.15 mm?",
  "What is the elastic limit load with 4 steps?",
  "What is the largest shear stress with an 8 mm step?",
  "What is the peak shear stress with the film adhesive?",
  "What is the largest shear stress with a film adhesive?",
  "What is the elastic limit load with a 32 mm overlap?",
  "What is the shear stress at 12 mm from the start?",
  "What is the shear at x = 4 mm?",
  "What is the shear stress at the middle of step 3?",
  "How much load can it carry before the adhesive yields?",
  "How much load can it carry without failing?",
  "What load can it carry without exceeding its elastic limit?",
  "Is the peak below 35 MPa?",
  "What happens if the adhesive yields?",
  "Which step carries more load?",
  "What is the margin at 250 N/mm?",
  "How much compression can it take?",
  "What is the load in each adherend at the end of the second step?",
  "How does the peak shear change with a thicker bondline?",
  "Why is the peak shear lower with a thicker bondline?",
  "How long should the overlap be?",
  "What is the average shear stress?",
  "What is the peak shear stress if the shear strength is 35 MPa?",
  "What does it leave out?",
  "What is the peak shear stress at the elastic limit load?",
  "Will it break at this load?",
  "What share of the load does each step pass?",
  "How thick should the glue be?",
  "Does the joint hold?",
  "What is the shear stress with G = 700 MPa?",
  "How much would it carry in tension?",
  "Where along the bond is it lowest?",
  "What is the peak shear at 0.25 kN/mm?",
  "What is the peak shear at 1428 lb/in?",
  "Does it stay elastic at 500 N/mm?",
];
/** A load named where the answer is a load, or compares it: answered at that load, not read as another joint. */
const COMPARED = /\b(?:limit|elastic)\b.*(?:500 N|twice the load)/;

test("a question of another joint is told which joint was worked, with no number of its answer", () => {
  for (const question of ANOTHER) {
    if (COMPARED.test(question)) continue;
    const found = said(question);
    assert.ok(found, question);
    assert.equal(found.kind, "help", question);
    assert.match(found.lines.join(" "), /The joint worked: a single lap of 4 steps, overlap 32 mm, bondline 0\.15 mm, load 250 N\/mm\./, question);
    assert.doesNotMatch(`${found.heading} ${found.lines.join(" ")}`, /22\.66|386\.1/, question);
  }
});

test("a question of this joint, or one that states its own values back, is answered as before", () => {
  for (const question of THIS) assert.equal(said(question), null, question);
});

test("the page's answer is the refusal where it is given the joint, and the case is named with what was worked", () => {
  const answer = jointAnswer("peak", LAP.report, "What is the peak shear stress if the overlap is 64 mm?", false, LAP.joint);
  assert.equal(answer.heading, "This result is for an overlap of 32 mm");
  assert.equal(answer.lines[0], "Nothing here is worked for an overlap of 64 mm, so no number on the page answers that.");
  assert.equal(jointAnswer("limit", LAP.report, "What is the elastic limit load with six steps?", false, LAP.joint).heading, "This result is for 4 steps");
  assert.match(jointAnswer("peak", LAP.report, "What is the peak shear stress?", false, LAP.joint).heading, /^22\.66 MPa/);
});

test("a double lap and a doubler know their own kind", () => {
  const double = held("double-lap"), doubler = held("doubler");
  assert.equal(said("What is the peak shear stress of the double lap?", double), null);
  assert.ok(said("What is the peak shear stress if it is a single lap?", double));
  assert.ok(said("What is the peak shear stress if it is a double lap?", doubler));
});

test("a plan that only answers is held to the message; one that changes the joint has read the case itself", () => {
  const answer = [{ tool: "answer" }], ask = "What is the peak shear stress if the overlap is 64 mm?", short = "What is the peak shear stress?";
  assert.ok(plannedElsewhere(answer, "peak", LAP.joint, short, ask)); // the plan's step left the case out
  assert.equal(plannedElsewhere([{ tool: "describe" }, ...answer], "peak", LAP.joint, short, ask), null);
  assert.equal(plannedElsewhere(answer, "limit", LAP.joint, "Does it stay elastic at 500 N/mm?", "Does it stay elastic at 500 N/mm?"), null);
  assert.equal(plannedElsewhere([...answer, ...answer], "peak", LAP.joint, short, "What is the peak shear stress, and does it stay elastic at 500 N/mm?"), null);
});

test("every answer read from the result says which joint was solved; a refusal and what is left out say nothing of it", () => {
  const line = "Solved for: a single lap of 4 steps, overlap 32 mm, bondline 0.15 mm, load 250 N/mm.", answer = jointAnswer("limit", LAP.report, "What is the elastic limit load?", false, LAP.joint);
  assert.equal(withSolved(answer, LAP.joint).lines.at(-1), line);
  const refused = jointAnswer("peak", LAP.report, "What is the peak shear stress if the overlap is 64 mm?", false, LAP.joint), outside = jointAnswer("outside", LAP.report, "What is the peel stress?", false, LAP.joint);
  assert.equal(withSolved(refused, LAP.joint), refused);
  assert.equal(withSolved(outside, LAP.joint), outside);
  assert.equal(withSolved(answer, undefined), answer);
});

test("a joint described in words alone is not answered from the one worked, and the words not read are said (amendment 56)", () => {
  for (const question of DESCRIBED) {
    const found = said(question);
    assert.ok(found, question);
    assert.equal(found.kind, "help", question);
    assert.doesNotMatch(`${found.heading} ${found.lines.join(" ")}`, /22\.66|386\.1/, question);
  }
  const lines = said("What is the elastic limit load of a tubular joint?")!.lines;
  assert.equal(lines[0], "“tubular” could not be read as part of a question about the joint worked, so no number is given: it may describe another joint.");
  assert.match(lines[2], /^If you mean this joint, ask again without that word\./);
});

test("a question of the joint worked keeps its answer however it is put, with its own values said back", () => {
  for (const question of ASKED) assert.equal(said(question), null, question);
});

test("a value said back beside another size's name is another joint", () => {
  for (const question of ["What is the peak shear stress with a 32 mm bondline?", "What is the peak shear stress with a 0.15 mm overlap?", "What is the elastic limit load with 8 steps of 8 mm?"]) assert.ok(said(question), question);
});

test("the joint's own kind is no other: a doubler is a patch, a double lap has straps", () => {
  assert.equal(said("What load does the patch take?", held("doubler")), null);
  assert.equal(said("What is the peak shear stress under each strap?", held("double-lap")), null);
  assert.ok(said("What is the elastic limit load for a strap joint?"));
});

const BENT = held("lap-bends");
/** The peel, the bending or the moment of another joint than the pulled single lap worked, 25 mm at 320 N/mm (amendment 56). */
const BENT_ELSEWHERE = [
  "What is the peel stress if the overlap is 50 mm?",
  "How large is the peel with a 40 mm overlap?",
  "What is the bending moment with a 0.5 mm bondline?",
  "What is the peel stress if the bondline is thicker?",
  "What is the peel if the overlap is twice as long?",
  "What is the largest moment if the plates are 5 mm thick?",
  "How much peel is there with steel plates?",
  "What is the peel stress with aluminium adherends?",
  "What is the bending moment at 500 N/mm?",
  "What is the peel stress if the load is doubled?",
  "What is the peel stress in a double lap?",
  "What peel does a stepped lap see?",
  "What is the peel stress if it is a scarf joint?",
  "What is the peel with a softer adhesive?",
  "What is the peel stress with an epoxy film?",
  "What is the peel when it is hot and wet?",
  "What is the bending moment at -50 °C?",
  "What is the peel stress at a lower load?",
  "How big is the peel if the plates are thinner?",
  "What is the peel stress if the adhesive modulus is 1000 MPa?",
  "What is the largest peel for [0/90]s laminates?",
  "What is the bending stress in a joint of titanium?",
  "What is the peel stress if it is bolted too?",
  "What does the bending do to a 60 mm lap?",
  "What is the peel stress when it is pushed?",
  "What peel load can it take?",
  "Does it hold a bending moment of 50 N·m/m?",
  "What load does it fail at under bending?",
  "What is the peel stress if a moment is applied?",
  "What is the peel of a tapered lap?",
  "What is the peel stress with rounded corners?",
  "What is the peel stress in a pipe coupling?",
  "What is the peel stress at 1 kN/mm?",
  "What is the bending moment if the overlap is 2 in?",
  "What is the peel stress with no fillet?",
  "How does peel look for a joint with a joggle?",
  "What moment does the upper plate see if it is 6 mm thick?",
  "What is the peel after ten years outdoors?",
  "What is the surface stress from bending if the overlap is halved?",
  "What assumptions does it make on the peel if the overlap is 50 mm?",
  "Would the peel stress be lower with a 35 mm overlap?",
  "If I use a 0.1 mm glue line, how much peel do I get?",
  "Peel stress for 3000 N/mm?",
  "What is the peel stress in the same joint made of carbon?",
  "And the moment for a 5 in overlap?",
  "How much does a 10 mm thick plate bend at the overlap?",
  "Tell me the peel if both plates were 1 mm.",
  "What is the bending moment in a butt strap joint?",
  "What peel stress would a paste adhesive of 5 GPa see?",
  "What is the peel at half the load?",
  "What is the moment under three times the load?",
  "What is the peel stress at 100 °C?",
  "What is the surface stress with bending for a 4 mm plate?",
  "Is the peel worse with a brittle adhesive?",
  "What is the peel stress in the repair patch of a wing?",
  "Does the peel drop if I taper the ends?",
  "How much peel does a T-joint see?",
  "What is the largest bending moment if the plates are made stiffer?",
  "What is the peel stress if the load is off centre?",
  "What is the peel stress with only half the bond stuck?",
];
/** The same of the lap worked. */
const BENT_HERE = [
  "What is the peel stress?",
  "How large is the peel?",
  "What is the largest peel stress and where is it?",
  "What is the bending moment?",
  "What moment does the upper plate see?",
  "What moment does the lower plate carry?",
  "How much does the overlap bend?",
  "Is the bending included?",
  "Does it count the bending of the overlap?",
  "Is peel checked?",
  "Is peel included in this result?",
  "What is the peel stress at the end of the overlap?",
  "What is the peel stress with a 25 mm overlap?",
  "What is the peel at 320 N/mm?",
  "How big is the bending moment at the edge of the overlap?",
  "What is the stress at the surface of the plates with the bending?",
  "Does the joint peel?",
  "Will it peel?",
  "Is the peel a problem here?",
  "Can the peel make it fail?",
  "What about peel?",
  "And the peel?",
  "What about the bending?",
  "Show me the peel stress.",
  "Give me the bending moment in the plates.",
  "What is the maximum peel in MPa?",
  "How was the peel worked out?",
  "How is the bending worked out?",
  "Why does it bend?",
  "Why is there peel?",
  "What is the peel stress in the adhesive?",
  "What is the cleavage stress at the ends?",
  "What is the peel stress under the applied load?",
  "What is the largest moment in the adherends?",
  "What does the bending do to the stress in the plates?",
  "Is the peel higher than the shear?",
  "Which is larger, the peel or the shear stress?",
  "What is the bending stress in the upper plate?",
  "Is the bending of the plates taken into account?",
  "Does the model consider peel and bending?",
  "Tell me the peel at the overlap's end.",
  "What peel stress does the glue see?",
  "Any peel in this joint?",
  "What is the biggest bending moment beside the overlap?",
  "How high does the peel stress get?",
  "Is there a peel stress, and how large is it?",
  "What is the bending moment per width?",
  "Where is the peel largest?",
  "What stress does the bending put at the plate's surface?",
  "Did you include peel?",
  "Have you counted the bending?",
  "What is the peel stress of this lap joint?",
  "What is the peel stress with the 0.2 mm bondline?",
  "Is the peel stress above the shear stress?",
  "How do you work out the peel?",
  "What is the peel stress under 320 N/mm?",
  "Explain the bending.",
  "Does this answer cover peel?",
  "What is the peel stress for the single lap?",
];
test("the peel and the bending of another joint are not answered from the one worked, and those of the one worked are", () => {
  const ask = (question: string) => jointAnswer(jointQuestion(question), BENT.report, question, false, BENT.joint);
  for (const question of BENT_ELSEWHERE) { const found = ask(question); assert.equal(found.kind, "help", question); assert.doesNotMatch(`${found.heading} ${found.lines.join(" ")}`, /66\.63|317\.3|318\.2|298\.7|54\.1/, question); }
  for (const question of BENT_HERE) assert.equal(ask(question).kind, "answer", question);
});

test("what a bent lap leaves out, and a part's own stress, give no length or stress of it for another size", () => {
  const ask = (question: string) => jointAnswer(jointQuestion(question), BENT.report, question, false, BENT.joint).kind;
  for (const question of ["What assumptions does it make if the overlap is 50 mm?", "What is the peak tensile stress in the upper adherend if the overlap is 50 mm?"]) assert.equal(ask(question), "help", question);
  for (const question of ["What does it leave out?", "Is fatigue included?", "What are its limitations?", "What is the largest tensile stress in the lower plate?"]) assert.equal(ask(question), "answer", question);
});

test("a plan's step of the peel is held to its joint, and the peel asked beside another answer does not hold that one back", () => {
  const one = [{ tool: "answer" }], ask = "What is the peel stress if the overlap is 50 mm?", both = "What is the elastic limit load, and what is the peel stress?";
  assert.ok(plannedElsewhere(one, "outside", BENT.joint, ask, ask, BENT.report));
  assert.ok(plannedElsewhere(one, "outside", BENT.joint, "What is the peel stress?", ask, BENT.report));
  assert.equal(plannedElsewhere([...one, ...one], "limit", BENT.joint, "What is the elastic limit load?", both, BENT.report), null);
});

test("a stress, a peel, a strain or a force asked for at a multiple of the load is not given at the load stated (VR-342)", () => {
  // the lap's values at 200 N/mm, 19.82 MPa of shear and 44.75 MPa of peel, were given for twice the load, where 35 and 80.17 are right
  const { joint, report } = JSON.parse(readFileSync("tests/fixtures/joint/lap-bends-holds.json", "utf8"));
  const asked = [["peak", "what is the peak shear at twice the load?"], ["outside", "what is the largest peel at twice the load?"], ["yielded", "how much has yielded at 3 times the load?"], ["yielded", "what is the largest shear strain at 3 times the load?"],
    ["stations", "what is the shear stress at every station at twice the load?"], ["forces", "what force does each plate carry at twice the load?"]] as const;
  for (const [asks, question] of asked) for (const kind of new Set([asks, jointQuestion(question)])) {
    const said = jointAnswer(kind, report, question, false, joint);
    const lines = [said.heading, ...said.lines].join(" ");
    assert.equal(said.kind, "help", `${question}: ${said.heading}`);
    assert.doesNotMatch(lines, /19\.82|44\.75|0\.0248|Nothing has yielded/, question);
  }
  assert.match(jointAnswer("peak", report, "what is the peak shear?", false, joint).heading, /^19\.82 MPa/);
});

/** The bending or the peel asked to be counted: whether it holds, then a load beside the question it is without that, then what stays as it was, then other joints. */
const COUNTED_HOLDS = [
  "Does it hold with the bending counted?",
  "Is it safe with the bending counted?",
  "Is it strong enough when the bending is included?",
  "Does the joint hold if you count the bending?",
  "With the bending counted, does it hold?",
  "Is the joint safe once the bending is taken into account?",
  "Does it still hold with bending included?",
  "Will it hold when bending is considered?",
  "Counting the bending, is it strong enough?",
  "Can the joint take the load with the bending counted?",
  "Does it hold the load, bending included?",
  "Is it OK with the bending of the overlap counted?",
  "Does the lap hold with its bending accounted for?",
  "So does it hold with the bending in it?",
  "Would the joint survive the pull if bending is included?",
  "Is my joint strong enough after counting the bending?",
  "If you take bending into account, is it safe?",
  "Is it safe, considering that the overlap bends?",
  "Taking bending into account, will it take the load?",
  "Is it safe to use with the bending counted?",
  "Does the joint hold up with the bending taken into account?",
  "Is this joint okay when bending is counted?",
  "Can it carry the load once we include the bending?",
  "Will the lap survive, counting its own bending?",
  "Is the overlap strong enough with bending considered?",
  "Now with bending included, is it safe?",
];
const COUNTED_LOADS: [string, string][] = [
  ["What load does it fail at with the bending counted?", "What load does it fail at?"],
  ["What is the failure load with the bending included?", "What is the failure load?"],
  ["At what load does the joint fail when bending is counted?", "At what load does the joint fail?"],
  ["Including the bending, what load does it fail at?", "What load does it fail at?"],
  ["What load breaks the joint if the bending is taken into account?", "What load breaks the joint?"],
  ["How much load can it carry before it fails, counting the bending?", "How much load can it carry before it fails?"],
  ["Will the joint fail with the bending counted?", "Will the joint fail?"],
  ["Does it fail when you include bending?", "Does it fail?"],
  ["What is the failure load, considering the bending?", "What is the failure load?"],
  ["What is the failure load allowing for bending?", "What is the failure load?"],
  ["What breaks first with the bending counted?", "What breaks first?"],
  ["Which part fails first when the bending is included?", "Which part fails first?"],
  ["What is the elastic limit with the bending counted?", "What is the elastic limit?"],
  ["What is the elastic limit load including the bending?", "What is the elastic limit load?"],
  ["What is the elastic limit load if you account for bending?", "What is the elastic limit load?"],
  ["With bending taken into account, what is the elastic limit load?", "What is the elastic limit load?"],
  ["What is the margin of safety with the bending counted?", "What is the margin of safety?"],
  ["What is the margin of safety, including bending?", "What is the margin of safety?"],
  ["What load does the adhesive yield at with the bending included?", "What load does the adhesive yield at?"],
  ["What is the strength of the joint with the bending of the overlap included?", "What is the strength of the joint?"],
  ["What is the ultimate load when you take the bending into account?", "What is the ultimate load?"],
  ["What does it fail at once bending is accounted for?", "What does it fail at?"],
  ["Does the joint break under 320 N/mm with the bending counted?", "Does the joint break under 320 N/mm?"],
  ["At what pull does it fail with the joint's bending counted?", "At what pull does it fail?"],
  ["What load can the joint take with the bending effects included?", "What load can the joint take?"],
  ["What's the failure load with bending factored in?", "What's the failure load?"],
  ["When does it fail, bending counted?", "When does it fail?"],
  ["How much can it carry before failure when you allow for the bending?", "How much can it carry before failure?"],
  ["Give me the failure load with the bending counted.", "Give me the failure load."],
  ["Show the elastic limit load with bending included.", "Show the elastic limit load."],
  ["What's the elastic limit once you count the bending in?", "What's the elastic limit?"],
  ["With the overlap's bending included, where does it break first?", "Where does it break first?"],
  ["What's the breaking load of the joint, bending considered?", "What's the breaking load of the joint?"],
  ["How far is it from failing with the bending counted?", "How far is it from failing?"],
  ["Which plate breaks first when you include the bending?", "Which plate breaks first?"],
  ["What reserve does it have to the elastic limit with bending counted?", "What reserve does it have to the elastic limit?"],
  ["Is it past its elastic limit with the bending counted?", "Is it past its elastic limit?"],
  ["What is the load at failure when the bending is taken into consideration?", "What is the load at failure?"],
  ["Allowing for bending, at what load does it break?", "At what load does it break?"],
  ["What force makes it fail with the bending accounted for?", "What force makes it fail?"],
  ["Tell me the load it breaks at with bending included.", "Tell me the load it breaks at."],
  ["How much pull can it take before it breaks with the bending counted?", "How much pull can it take before it breaks?"],
  ["Does the upper plate break with the bending counted?", "Does the upper plate break?"],
  ["What load reaches the elastic limit with the bending counted?", "What load reaches the elastic limit?"],
  ["Up to what load is it elastic with the bending included?", "Up to what load is it elastic?"],
  ["What is my margin to failure, bending included?", "What is my margin to failure?"],
  ["If bending is considered, what is the failing load?", "What is the failing load?"],
  ["How close is it to its elastic limit when you consider the bending?", "How close is it to its elastic limit?"],
  ["Does the glue fail when the bending is counted?", "Does the glue fail?"],
];
const NOT_TAKEN = [
  "Does it hold if the bond is held flat?",
  "Does it hold without the bending?",
  "What load does it fail at ignoring the bending?",
  "What is the elastic limit with the bending neglected?",
  "What load does it fail at with no bending counted?",
  "What is the failure load if you don't count the bending?",
  "Is it safe with bending?",
  "Does it hold in bending?",
  "What load does it fail at under bending?",
  "What is the failure load with a bending moment of 200 N·mm/mm?",
  "Does it hold with the peel counted?",
  "What load does it fail at including the peel?",
  "Does it fail in peel or shear?",
  "What is the failure load with the bending and the peel counted?",
  "How much lower is the failure load with the bending counted?",
  "Does the failure load include the bending?",
  "Does the elastic limit account for bending?",
  "What is the largest peel stress with the bending counted?",
  "What is the failure load with the bending counted but not the peel?",
  "How does the elastic limit change with the bending counted?",
  "What load does it fail at with bending left out?",
  "Does it hold if you leave the bending out?",
  "Is it safe if I bend it?",
  "Does it hold when it is bent by hand?",
  "What is the failure load of the flat joint, not counting bending?",
  "What is the elastic limit if bending is not included?",
  "Is the bending counted in the failure load?",
  "What does counting the bending change?",
  "Does it survive with the peel taken into account?",
  "Does it hold a bending load of 50 N?",
  "What load does it fail at if bending is ignored?",
  "Does it hold with bending excluded?",
  "Is it safe to leave the bending out?",
  "Does the margin include the bending?",
  "Was the bending counted when you gave the failure load?",
  "Is it safe if the plates are bent before bonding?",
  "How far off is the elastic limit if bending isn't counted?",
  "What load does it fail at with the peel included?",
  "Does it fail by bending or by shear?",
  "Can it hold a bending load too?",
];
const COUNTED_ELSEWHERE = [
  "Does it hold with the bending counted if the overlap is 50 mm?",
  "What load does it fail at with the bending counted and a 0.5 mm bondline?",
  "With the bending counted, what is the elastic limit if the overlap is 40 mm?",
  "What is the failure load with steel plates, bending included?",
  "What is the elastic limit counting the bending for a double lap?",
  "With the bending counted and the plates twice as thick, does it hold?",
  "Would it hold with bending considered if the glue were stiffer?",
  "What load does it fail at with the bending counted at 80 °C?",
  "Does it hold with the bending counted if the overlap is halved?",
  "What is the margin of safety including bending with an epoxy film?",
  "With 5 mm plates and bending included, what load does it fail at?",
  "What is the failure load counting the bending with a stepped lap?",
  "Does it hold with the bending counted once the bondline is thicker?",
  "What is the elastic limit load with the bending counted for 30 mm?",
  "Is a 60 mm overlap safe with the bending counted?",
  "What load does a scarf joint fail at with the bending counted?",
  "Is it strong enough with the bending counted when the joint is wet?",
  "What is the failure load with the bending counted if it is pushed instead?",
  "Does it hold with the bending counted if I make the overlap 35 mm?",
  "What load does it fail at, bending included, with titanium plates?",
  "With bending counted, is a double lap strong enough?",
  "What is the elastic limit with the bending counted and a softer adhesive?",
  "If the glue line were half as thick, does it hold with the bending counted?",
  "What is the failure load with the bending counted after a year in water?",
  "Does it hold with the bending counted if one plate is thinner?",
  "What load does it fail at with the bending counted and two bolts added?",
  "Is it strong enough with the bending counted for a 10 mm overlap?",
  "What's the breaking load with bending considered if the lap is tapered?",
  "Will it hold with the bending counted if the glue is only 0.1 mm thick?",
  "What is the failing load with bending included for carbon plates?",
  "Does it hold with the bending counted when the lap is doubled in length?",
  "If the plates were 6 mm, is it safe with bending included?",
  "What load breaks a double strap joint with bending counted?",
  "Is it okay with bending counted in a cold climate?",
  "What is the elastic limit with bending counted if the glue has a modulus of 1 GPa?",
  "Does it survive with the bending counted under fatigue?",
  "With the bending counted and rounded ends, what load does it fail at?",
  "What load does it fail at with the bending counted if the two plates are unlike?",
];
test("the bending asked to be counted is answered with the loads that have it in them, and with no load where the result has none", () => {
  const lap = held;
  const ask = (at: { joint: JointTable; report: JointReport }, question: string, asks = jointQuestion(question)) => jointAnswer(asks, at.report, question, false, at.joint);
  for (const at of [BENT, lap("lap-bends-peel")]) {
    for (const question of COUNTED_HOLDS) assert.deepEqual(ask(at, question), ask(at, "Will the joint fail?"), question);
    for (const [question, plain] of COUNTED_LOADS) { assert.equal(ask(at, plain).kind, "answer", plain); assert.deepEqual(ask(at, question), ask(at, plain), question); }
    for (const question of COUNTED_ELSEWHERE) assert.equal(ask(at, question).kind, "help", question);
  }
  // how strong it is leads with the load it fails at, and a peel nobody checked stands first under it
  const strong = ask(BENT, "How strong is the joint with the bending counted?");
  assert.match(strong.heading, /^298\.7 N\/mm/); assert.match(strong.lines.join(" "), /peel, as no peel strength is stated/);
  assert.match(ask(lap("lap-bends-holds"), "Does it hold with the bending counted?").lines[0], /^Not checked: peel/);
  // the peel is counted only where its strength is stated
  assert.match(ask(lap("lap-bends-peel"), "What load does it fail at with the peel counted?").heading, /^175\.6 N\/mm/);
  for (const question of NOT_TAKEN) { const said = ask(lap("lap-bends-holds"), question); assert.ok(said.kind === "help" || !["limit", "failure", "breaks"].includes(said.asks ?? ""), question); }
  for (const name of ["double-lap", "double-lap-breaks", "example-breaks", "lap-unlike", "double-strap", "example-two-breaks"]) for (const question of [...COUNTED_HOLDS, ...COUNTED_LOADS.map(([q]) => q)])
    for (const asks of [jointQuestion(question), "limit", "failure", "breaks", "whole"] as const) { const said = ask(lap(name), question, asks); assert.ok(said.kind === "help" || said.asks === "outside", `${name}, ${asks}: ${question}`); }
});

// ADR-0184 amendment 62: a part of another joint, said without "the"
test("a value asked for weaker, thicker or stronger parts gets no number of the joint worked, and the joint's own weaker part does", () => {
  for (const question of [ "What is the peak shear stress for weaker adherends?", "What is the peak shear stress for stronger adherends?", "What is the peak shear stress for stiffer adherends?", "What is the peak shear stress for softer glue?", "What is the peak shear stress for thicker plates?", "What is the peak shear stress for thinner plates?", "What is the peak shear stress in weaker glue?", "What is the peak shear stress in thicker glue?", "What is the peak shear stress in thinner bondlines?", "What is the peak shear stress in longer overlaps?", "What is the peak shear stress of weaker joints?", "What is the peak shear stress of a weaker joint?", "What is the peak shear stress for shorter overlaps?", "What is the peak shear stress for wider joints?", "What is the peak shear stress between weaker adherends?", "What is the peak shear stress between thicker plates?", "What is the peak shear stress on weaker adherends?", "What is the peak shear stress at longer laps?", "What is the peak shear stress for weak adherends?", "What is the peak shear stress for thick plates?", "What is the peak shear stress for thin skins?", "What is the peak shear stress for strong glue?", "What is the peak shear stress for slightly weaker adherends?", "What is the peak shear stress for much thicker plates?", "What is the peak shear stress for some weaker adherends?", "What is the elastic limit load for weaker adherends?", "What is the elastic limit load for stronger glue?", "What is the elastic limit load for longer overlaps?", "What is the elastic limit load for thicker adherends?", "What is the elastic limit load of weaker joints?", "What is the elastic limit load with weaker adherends?", "How much load is carried for weaker plates?", "Where is the peak shear stress for weaker adherends?", "Which step is worked hardest for thicker plates?", "Which step carries the most load for weaker adherends?", "What is the average shear stress for longer laps?", "What is the average shear stress for weaker laminates?", "What margin is left for weaker adherends?", "What is the shear at the end for thinner laminates?", "Peak shear for weaker adherends", "What is the peak shear stress with thin adherends?", "What is the peak shear stress with weak adherends?", "What is the peak shear stress for short overlaps?", "Weaker adherends: what is the peak shear?" ]) assert.ok(said(question), question);
  for (const question of [ "What is the peak shear stress in the weaker adherend?", "What is the peak shear stress for the weaker side?", "Which adherend is weaker?", "Is the bond weaker than the plates?", "Is the glue stronger than the adherends?", "Is the adhesive weaker than the laminates?", "What is the elastic limit load for this joint?", "What is the elastic limit load for the weaker adherend?", "What is the peak shear stress in the glue?", "What is the peak shear stress for the whole joint?", "What is the peak shear stress for each step?", "What is the peak shear stress for every step?", "Where is the peak shear stress for this joint?", "Which end of the bond is worked hardest?", "Which step is worked hardest?", "What is the average shear stress for the bond?", "What is the average shear stress in the overlap?", "How much load does each step carry?", "What is the peak shear stress for my adherends?", "What is the peak shear stress for these adherends?", "What is the peak shear stress for both adherends?", "What is the peak shear stress between the adherends?", "What is the shear at the thin end?", "What is the shear at the thick end?", "Does the joint fail in the weaker adherend first?", "Does it fail in the glue or in the plates?", "Is it the glue or the adherend that is weaker?", "What is the elastic limit load of the joint?", "How does the peak shear stress in this joint compare to other joints?", "Is this shear typical of good joints?", "What is the force in thin adherend?", "Why is the shear higher at the ends of the overlap?", "What is the peak shear stress in both plates?" ]) assert.equal(said(question), null, question);
});
