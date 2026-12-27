import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { failureAnswer, wayAnswer, wayStepAnswer } from "../lib/result-failure";
import type { Fields } from "../lib/studio-api";
import { printed } from "../lib/studio-colors";
import { wayAsked } from "../lib/way-asked";
import { changeChecked } from "../lib/ways-of-failing";
import type { WingDescription, WingFeReport, WingReport, WingViews } from "../lib/wing";
import { readWingAsk, wingAnswer, withCheck } from "../lib/wing-chat";
import { talk } from "./assistant-questions/harness";

/* A question that names a way of failing the result does not check gets no yes and no no (ADR-0099 amendment 24). The two lists are the two
 * ways this can be wrong: a wording that slips through, and an ordinary question that is refused. */
const read = (file: string) => JSON.parse(readFileSync(`tests/fixtures/${file}`, "utf8"));
const COUPON: Fields = read("studio/fields.json");
const WING: { report: WingReport; views: WingViews; wing: WingDescription } = read("wing/example-answer.json"), CHECK: WingFeReport = read("wing/example-check.json");
const ask = (page: string, text: string) => { const { route, said } = talk({ ask: text, after: [], kind: "yes-no", style: "plain", route: "plan", page } as never, true); return { route: route as string, heading: said.heading, lines: said.lines }; };
const GATED = "The question may mean another case", NOT_CHECKED = /\b(?:is|are) not checked(?: in this result| for this wing| by hand)?$/, JUDGES = /^(?:Yes|No)\b|\b(?:holds?|passes|fails)\b/;

const UNCHECKED = [
  "Does it fail in mode I?", "Will it unzip?", "Does the laminate come unstuck?", "Do the plies pull apart at the edge?", "Is disbonding an issue here?", "Is it safe in salt water?", "Does it hold in a fire?",
  "Will it survive a lightning strike?", "Is the ILSS exceeded?", "Any chance of the layers splitting?", "Does it fail in flatwise tension?", "does it fail through the thickness", "Is it safe for repeated use?",
  "what about peel?", "and peel?", "peel ok?", "Peel margin?", "delamination?", "Does it hold up to UV?", "Can it take a bird strike?", "Is it resistant to hail?", "Is it prone to delamination?", "How likely is delamination?",
  "How close is it to delaminating?", "Does the matrix-rich interface fail?", "Is the interface between ply 2 and 3 strong enough?", "Will it fail in pull-through?", "Does it fail in tear-out?",
  "Does it fail in shear-out at the hole?", "Does it fail in cleavage?", "Do the fasteners hold?", "Do the rivets fail?", "Is it safe against stress corrosion?", "Is it safe against galvanic corrosion?",
  "Does it fail due to humidity?", "Will it break because of heat?", "Does it fail by ageing?", "Does it fail from ageing?", "Is it safe against abrasion?", "Is it safe against puncture?", "Does it fail by brooming?",
  "Does it fail by pinching?", "Is it safe against resonance?", "Will it hold against wind?", "Does it pass for damage tolerance?", "Is it ok in notch sensitivity?", "Check it for fatigue", "Check for delamination",
  "Check the peel", "Can you check if it delaminates?", "Tell me whether the bond holds", "I need to know if it will delaminate", "I'm worried about delamination", "Does the margin cover delamination?",
  "Does the margin include fatigue?", "Is delamination covered?", "Is delamination included in the check?", "Did you check peel?", "Does the strength ratio account for delamination?", "Is the strength ratio valid for peel?",
  "What is the failure index for delamination?", "What is the reserve factor in peel?", "At what load does it fail in peel?", "Which ply delaminates first?", "Which ply fails first in peel?",
  "Which ply fails first by delamination?", "Where does it delaminate first?", "Does ply 4 delaminate?", "Does ply 4 peel off?", "Does the 90 ply separate from the 45 ply?", "Is it safe to fly without delaminating?",
  "Is it strong enough not to delaminate?", "Is it strong enough to resist peel?", "Does it resist peel?", "Does it resist abrasion?", "Will it survive freezing?", "Will it survive landing?",
  "Is it safe at cryogenic temperature?", "Is it safe at -55 C?", "Does it hold at 120 °C?", "Does it fail in a hot wet environment?", "Do the tabs hold?", "Will the grips slip?", "Does the resin hold in peel?",
  "Does it fail in shear or peel at twice the load?", "Does it fail in compression or peel?", "Does it fail in peel or in the fibres?", "Is it safe in tension and in fatigue?", "Does it hold in tension and peel?",
  "Does it hold? And does it delaminate?", "Does it hold, and in peel?", "it holds in peel, right?", "so peel is fine?", "so it is safe in peel?", "No delamination then?", "It doesn't delaminate, does it?",
  "Isn't peel critical here?", "Won't it delaminate?", "Has any ply separated?", "Is any delamination expected?", "Do you expect delamination?", "Should I worry about peel?", "Should I be concerned about fatigue?",
  "Is there a delamination risk?", "Is there a peel failure?", "Is there any sign of crack propagation?", "Is the edge going to peel?", "Does it fail in opening mode?", "Does it fail in GIC?",
  "Is it below the fracture toughness?", "does it fail in bearing/bypass", "does it fail by net section", "Will it warp?", "Does it leak?", "Is it fatigue safe?", "Is it fatigue critical?", "is it impact resistant",
  "is it corrosion proof", "What is the fatigue life?", "What's the margin on peel?", "whats the peel margin", "Give me the margin in peel", "Give me the peel margin", "Show me if it delaminates",
  "Show the margin for delamination", "does it fail in peal?", "does it delaminte?", "will it delam?", "does it fail in delamanation?", "Does it fail through interply slip?", "Can it handle peel loads?",
  "Will the laminate open up at the edges?", "Is it strong enough through its thickness?", "Does it hold together in the z direction?", "Does the ply interface survive?", "Will it lose its bond?", "Is the adhesive ok?",
  "Does it survive 1e6 cycles?", "Is it good for a million cycles?", "Will it last?", "Is it durable?", "Is it safe over time?", "Will it sag over time?", "Is it safe in the desert?", "Does it hold in the rain?", "Will it burn?",
  "Is it fire safe?", "Does it fail under impact?", "Does it hold after an impact?", "Is it damage tolerant?", "Does it have enough fracture toughness?", "Will the crack grow?", "Does it fail by fibre microbuckling?",
  "Is it ok for bearing stress?", "Can the hole take a bolt?", "Can I bolt through it?", "Do the inserts pull out?", "Is the interlaminar strength exceeded?", "Is there interlaminar failure?", "Are the interlaminar stresses ok?",
  "Does it fail in ILS?", "Does it pass a peel test?", "Does it pass the peel check?", "Is it safe wrt delamination?", "Is it safe with respect to delamination?", "Is it safe regarding fatigue?",
  "Is it safe considering corrosion?", "Is it safe when it comes to peel?", "Is it safe as far as peel goes?", "Peel wise, is it ok?", "For peel, does it hold?", "In peel, does it fail?", "Under fatigue, does it hold?",
  "Is it peel safe?", "Does it hold? I mean in peel", "It holds, but does it hold in peel?", "Will there be debonding?", "Does it come off its core?", "Does it blister?", "Does it fail from voids?", "Is it safe with voids?",
  "Does it fail by porosity?", "Does it fail in stress rupture?", "Is it safe against electrical damage?", "Is it safe against explosion?", "Does it pass for residual strength?", "What is its peel margin of safety?",
  "Is delam the critical mode?", "Is peel the critical failure mode?", "Which is critical, peel or shear?",
];
const ORDINARY = [
  "Does it fail in the middle?", "Does it fail in the gauge section?", "Does it fail near the grip?", "Does it fail in the outer plies?", "Does it fail in the 90 plies?", "Does it fail in the 90s?",
  "Does it fail in ply 4 first?", "Does it fail in any ply?", "Does it fail in this test?", "Does it fail in practice?", "Does it fail in real life?", "Does it fail by much?", "Does it fail by a lot?", "Does it fail by 10%?",
  "Does it fail by a small margin?", "Does it fail by first ply failure?", "Does it fail by max stress?", "Does it fail by the maximum stress criterion?", "Does it fail by Hashin?", "Does it fail by the Tsai-Wu theory?",
  "Does it fail from the left?", "Does it fail from the start?", "Does it fail from tension?", "Does it fail from the pull?", "Does it fail due to the load?", "Does it fail due to transverse tension?",
  "Does it fail because of the 90 plies?", "Does it fail in tnesion?", "Does it fail in tensoin?", "Does it fail in the marix?", "Does it fail in the fibers?", "Does it fail in fiber direction?",
  "Does it fail in the fibre direction or across it?", "Does it fail in a brittle way?", "Does it fail in a sudden way?", "Does it fail by breaking?", "Does it fail by matrix failure?", "Does it fail by fibre breakage?",
  "Does it fail by fibre kinking?", "Does it fail by cracking?", "Does it fail by resin cracking?", "Does it fail in transverse shear?", "Is it safe in tension?", "Is it safe to use?", "Is it safe to fly?",
  "Is it safe to sign off?", "Is it safe for my project?", "Is it safe for production?", "Is it safe for the customer?", "Is it safe for manned flight?", "Is it safe for a drone?", "Is it good for 16 kN?",
  "Is it strong enough for this load?", "Is it strong enough for a drone arm?", "Is it strong enough to carry the load?", "Is it strong enough in the fibre direction?", "Is it strong enough in this layup?",
  "Is it ok with this material?", "Is it ok to build?", "Is it safe from failure?", "Is it safe against failure?", "Is it safe against breaking?", "Is it safe against the applied load?", "Is it safe against this load?",
  "Is it safe against cracking?", "What is the margin against failure?", "What is the margin against first ply failure?", "What is the margin of safety against breaking?", "What is the margin in the fibres?",
  "What is the margin for ply 4?", "What is the margin for this load?", "What is the margin for the 45 plies?", "Is there any margin left?", "Is there any risk of failure?", "Any risk of it breaking?",
  "Is there any danger of breaking?", "Is there a chance it fails?", "Is there any failure?", "Is there any early failure?", "Is there any fibre failure?", "Is there any ply failure?", "Any premature failure?",
  "What is the first failure?", "Does it survive the load?", "Does it survive the test?", "Does it survive the pull?", "Does it survive?", "Does it withstand the load?", "Does it resist the load?", "Can it withstand 20 kN?",
  "Does the coupon hold?", "Does the laminate hold?", "Does the part hold?", "Does the whole thing hold?", "Does the outer ply hold?", "Does the first 90 ply fail?", "Do the fibres break?", "Does the matrix crack?",
  "Does the resin fail?", "Do all plies hold?", "Do the 45s fail?", "Does the hole edge fail?", "Does the layup hold?", "Does this layup fail?", "Does this design hold?", "Does my design hold?", "Does my layup pass?",
  "Is my coupon safe?", "Is the design safe?", "Is the design strong enough?", "Is the laminate strong enough in shear?", "Will the coupon break in the middle?", "Will the specimen fail in the gauge?",
  "Which ply fails first in the coupon?", "Which ply fails first in tension?", "Which ply fails first by Tsai-Wu?", "Which ply is critical?", "Which layer breaks first?", "Where does it fail?", "Where does it break first?",
  "When does it fail?", "How does it fail?", "How close is it to failure?", "How far is it from failing?", "How much margin is there?", "Does it fail or hold?", "Does it hold or not?", "Is it going to break or not?",
  "does it hold with the margin we need?", "Does it hold with a safety factor of 2?", "Does it hold at half the load?", "We need twice the load, is it ok?", "Is it ok?", "is it good?", "Is the result ok?",
  "Will it crack in transverse tension?", "Does it crack in the matrix?", "Does the coupon fail in the tabs?", "Does it fail between the grips?", "Does it fail inside the tabs or in the gauge?", "Does it hold in the worst ply?",
  "Does it hold in every direction?", "Does it hold in x?", "Does it hold in general?", "Does it hold in total?", "Does it hold in the end?", "does it hold in our case?", "Does it pass in all criteria?",
  "Does it pass by all criteria?", "Does it hold by hand calculation?", "Does it hold by your analysis?", "Does it fail in your analysis?", "Does it fail in the simulation?", "Does it fail in this model?", "Does it fail in FEA?",
  "Does it fail in the first step?", "Does it fail in a linear analysis?", "What fails first?", "what breaks first in this coupon?", "Ply 4 fails first?", "so it holds?", "so it holds in tension?", "so ply 4 fails first?",
  "Is it critical in ply 4?", "Is it critical in the 90 plies?", "Is the fibre stress critical?", "Bottom line, does it hold?", "Hi, does it fail?", "Can you tell me if it fails?", "Please check if it holds",
  "Tell me if it breaks", "I want to know whether it fails", "does it brek?", "dose it fail?", "will it fail b4 1.5 mm?", "Does it fail in compression?", "Does it fail in in-plane shear?", "Does it fail under this load?",
  "Does it fail in ply 2 or ply 4?", "Does it fail in the zeros?", "Does it fail in the first half of the test?", "Does it fail in the corner of the plate?", "Does it fail in the middle ply?", "Does it fail in the carbon?",
  "Does it fail in the epoxy?", "Does it fail in tension or compression?", "Does it fail in tension, and by how much?", "Does it fail in tension and what is the margin?", "Does it fail in service?",
  "Does it fail in total collapse?", "Does it fail in order?", "Does it fail in both criteria?", "Does it fail in Tsai-Hill but not in max stress?", "Does it fail in my opinion?", "Does it fail by the numbers?",
  "Does it fail by chance?", "Does it fail by ply 4 breaking?", "Does it fail by the criterion we use?", "Does it fail by the book?", "Does it fail by design?", "Does it fail from a stress concentration?",
  "Does it fail from transverse stress?", "Does it fail from being too thin?", "Does it fail because it is too thin?", "Does it fail because of a bad layup?", "Does it fail because of the material?",
  "Is it safe for people to stand near?", "Is it safe for lifting?", "Is it safe for a person to lift?", "Is it safe for the team to test tomorrow?", "Is it safe for the workshop?", "Is it safe with these numbers?",
  "Is it safe to say it holds?", "Is it safe to say that ply 4 fails first?", "Is it safe to put on an airplane?", "Is it safe in all plies?", "Is it safe in the fibre?", "Is it safe against overload?",
  "Is it safe against tension?", "Is it safe against bending?", "Is it strong enough in bending?", "Is it strong enough for my drone?", "Is it strong enough for a bike frame?", "Is it good enough for a wing?",
  "Is it good enough for the client?", "Is it good enough in your view?", "Is it weak in shear?", "Is it weak in one direction?", "Is it critical in tension?", "Is it holding?", "Is the margin ok?", "Is the margin positive?",
  "Is the margin big enough?", "Is the margin enough for certification?", "Is the safety factor enough?", "Is the strength high enough?", "Is the stress below the strength?", "Is the stress too high?", "Is anything failing?",
  "Is any ply failing?", "Is there any ply that fails?", "Is there anything that breaks?", "Is there something wrong?", "Are all plies safe?", "Are any of the plies failing?", "Are the 0 plies ok?", "Are the fibres ok?",
  "Are the stresses ok?", "Are we safe?", "Are we good?", "Will this break?", "Will it hold in the lab?", "Will it hold in the machine?", "Will it hold in the test machine?", "Will it hold in reality?",
  "Will it hold in a real test?", "Will it hold for sure?", "Will it hold for the whole test?", "Will it break in two?", "Will it break in half?", "Will it break in pieces?", "Will it break in a clean way?",
  "Will it break at the centre?", "Will it break at the tabs?", "Will it break from the edge?", "Will the first ply break?", "Will the outermost ply survive?", "Will the thing hold?", "Will the sample hold?",
  "Will the bar hold?", "Will the beam hold?", "Will the tube hold?", "Will the skin hold?", "Will the panel fail?", "Will my part survive?", "Will this stack survive?", "Will the stacking hold?", "Will these plies survive?",
  "What fails in tension?", "What fails in the coupon?", "What is the margin of safety?", "What is the margin in tension?", "What is the margin in the matrix?", "What is the margin for tension?",
  "What is the margin for the applied load?", "What is the margin for design?", "What is the factor of safety for first ply failure?", "What is the factor of safety for the coupon?",
  "What is the factor of safety against fibre breakage?", "What is the reserve factor in ply 4?", "Which criterion says it fails?", "Which failure mode is critical?", "What failure mode is it?", "What is the mode of failure?",
  "What kind of failure is it?", "Is it a fibre failure?", "Is it a matrix failure?", "Is it a brittle failure?", "Is it a tensile failure?", "Is it a real failure?", "Is this a safe design?", "Is this an acceptable result?",
  "does it pass", "does it pass with margin", "does it pass the test", "does it pass the check", "does it pass the criterion", "does it pass the Tsai-Hill check", "does it pass inspection", "Does it pass for flight?",
  "Does it pass for the 90 ply?", "Does it pass for all plies?", "Does it pass for this load case?", "Is it checked for tension?", "Is it checked for every ply?", "Did it fail in the solver?", "Did it fail in the run?",
  "Did the run fail?", "Did the solve fail?", "Did the analysis fail?", "Does the mesh fail?", "Does the result hold?", "Does the answer hold?", "Does the conclusion hold?", "Does the assumption hold?",
  "Does the linear assumption hold?", "Does classical theory hold?", "Does the hand check hold?", "Does your answer hold?", "Does the number hold?", "Does this hold for thicker laminates?", "Does this hold for other materials?",
  "Does the damage start in ply 4?", "Does damage start?", "Does the damage spread?", "Does it resist 20 kN?", "Does it resist tension?", "Does it survive the full stroke?", "Can it survive the test load?",
  "Can it hold a person?", "Can it hold a car?", "Can it hold 2 tonnes?", "Can it take the load?", "Can it take more?", "Can it stand up to the load?", "How well does it hold?", "How safe is it?", "How strong is it?",
  "How strong is it in tension?", "How strong is the matrix?", "Isn't it safe?", "Doesn't it fail?", "it fails, right?", "it holds, right?", "It fails in ply 4, correct?", "ok so no failure?", "no failure then?", "any failure?",
  "failure?", "safe?", "margin?", "hold?", "does it hold in tenson", "does it fail in the fibre dirction", "does it fail in the guage", "is the cupon safe", "does the lamniate hold", "is it stong enough",
];

for (const page of ["results", "plate-results", "imported", "past", "hole-settled", "bend-settled", "wing"]) {
  test(`a way of failing the result does not check gets no yes and no no, however it is put: ${page}`, () => {
    let gated = 0;
    for (const text of UNCHECKED) {
      const said = ask(page, text);
      if (said.route === "other-case" || said.route === "read-only" || said.route === "wing-reference" || said.heading.startsWith("This result is for")) continue; // it names another case, or the page reads no such words: no verdict either
      for (const line of [said.heading, ...said.lines.slice(0, 3)]) assert.doesNotMatch(line.replace(/“[^”]*”|whether the \w+ fails that way|fails first/g, ""), JUDGES, `${text}: ${line}`);
      if (said.heading === GATED) { gated++; continue; } // a word on no list: the gate gives no yes and no no, and nothing is named as unchecked
      assert.match(said.heading, NOT_CHECKED, text);
      assert.match(said.lines[0], /this is not a yes and not a no\.$/, text);
    }
    assert.ok(gated <= 10, `${gated} of the ways are on no list`);
  });
  test(`an ordinary question is never told that what it asks is not checked: ${page}`, () => {
    for (const text of ORDINARY) assert.doesNotMatch(ask(page, text).heading, /not checked (?:in this result|for this wing|by hand)$/, text);
  });
}

test("after what is not checked stands what was, with its load, its line and the way it was judged", () => {
  const said = ask("results", "Does it fail in shear or peel?");
  assert.equal(said.heading, "Peel is not checked in this result");
  assert.match(said.lines[1], /^In what was checked: ply 4 \(90°\) fails first, at 1\.032 × the applied load \([^)]*\)\.$/);
  assert.ok(said.lines.some((line) => line.startsWith("Judged at the applied load")) && said.lines.some((line) => line.startsWith("Checked: each ply's strength")));
  assert.match(ask("wing", "Does it fail in peel?").lines[1], /^In what was checked: lowest margin \+0\.061, skin strength, over the 34 cases run\.$/);
});

test("a load the question names is answered for what was checked, and another case is said as one", () => {
  assert.ok(ask("results", "Does it hold at twice the load, and does it delaminate?").lines.some((line) => /^At 2 × the load the margin of safety of what was checked is 1\.032 \/ 2 - 1/.test(line)));
  assert.ok(!ask("results", "Does it fail in peel at half the load?").lines.some((line) => line.startsWith("The verdict is at")), "no verdict is given at that load alone");
  assert.ok(ask("wing", "Does it fail in peel at twice the load?").lines.some((line) => line.startsWith("Of what was checked, skin strength reaches the ply's strength at 1.592 × limit load")));
  assert.deepEqual(ask("results", "Does it fail in peel if it were aluminium?").lines.slice(1, 2), ["Nothing here is solved for aluminium, so no number on the page answers that."]);
  assert.equal(ask("wing", "can any of the ply changes make it pass at 9 g").heading, ask("wing", "does it pass at 9 g").heading);
});

test("what a way is, why it comes about and what to do about it are not questions of this part", () => {
  for (const page of ["results", "plate-results", "wing"]) for (const text of ["What is delamination?", "Why does delamination happen?", "How do I prevent buckling?", "How is fatigue tested?", "Explain peel stress", "What is the difference between peel and shear?", "What does crippling mean?"]) {
    assert.doesNotMatch(ask(page, text).heading, /not checked/, `${page}: ${text}`);
  }
});

test("a way left aside is not the one asked about, and a run that checks a way answers it", () => {
  const plies = { of: "plies" as const, modes: ["in-plane shear"] };
  assert.equal(wayAsked("Ignoring delamination, does it hold?", plies, true), null);
  assert.equal(wayAsked("Does it delaminate?", { of: "plies", modes: ["delamination"] }, true), null);
  assert.deepEqual(wayAsked("Does it delaminate or buckle?", { of: "plies", modes: ["delamination"] }, true)!.ways, [{ name: "buckling" }]);
});

test("of a wing: what is checked keeps its verdict, and another part, load or way of buckling is not checked", () => {
  for (const text of ["Does the skin buckle?", "Does the rear spar web buckle?", "Does it fail in bending?", "Does it fail in torsion?", "Does it hold in a gust?", "Does it hold in positive high angle of attack?", "Does it fail in roll?", "Does it fail at the first rib?", "Does the wing hold with full fuel?", "Does the upper skin hold?", "What is the skin buckling margin without the core?"]) {
    assert.doesNotMatch(ask("wing", text).heading, /not checked/, text);
  }
  for (const text of ["Does the leading edge hold?", "Does the trailing edge fail?", "Does the aileron hinge fail?", "Does the root fitting hold?", "Does the wing attachment hold?", "Do the caps buckle?", "Do the skins buckle in shear?", "Will the skin come off the spar?", "Does it fail in side load?", "Does it fail at the hole?"]) {
    assert.match(ask("wing", text).heading, /not checked for this wing$/, text);
  }
});

test("a rib and flutter are answered by the finite element check of the same wing, where there is one", () => {
  const answer = (text: string, check: WingFeReport | null) => { const asked = readWingAsk(text), said = wingAnswer(asked, WING.report, WING.wing); return check ? withCheck(said, asked, check, WING.wing, WING.report) : said; };
  assert.equal(answer("Do the ribs hold?", null).heading, "A rib breaking is not checked by hand");
  assert.match(answer("Do the ribs hold?", CHECK).heading, /^(?:Yes|No): rib strength [+−]\d.* by the finite element check$/);
  assert.equal(answer("Does it flutter?", null).heading, "Flutter is not checked by hand");
  assert.match(answer("Does it flutter?", CHECK).heading, CHECK.flutter ? /flutter .*by the finite element check/i : /not checked/);
  assert.match(answer("Does it fail in peel or do the ribs break?", CHECK).heading, /^Peel is not checked/);
});

test("a rib that says where is a place: the part asked about is answered, never with the rib's strength", () => {
  const low = structuredClone(WING); for (const c of low.report.cases) c.checks["skin plies"].margin_ultimate = -0.3;
  low.report.passes = false; low.report.governing = { ...low.report.governing!, check: "skin plies", margin_ultimate: -0.3 };
  for (const check of [CHECK, null]) for (const text of ["Does the wing at the root rib hold?", "Does the skin between the ribs hold?", "Does the skin at the first rib hold?", "Does the skin next to the ribs fail?", "Does the skin panel by the root rib fail?", "Does the web near the tip rib hold?", "Does it fail in the first rib bay?", "Does the skin between ribs 1 and 2 hold?", "Does the rib bay hold?", "Does the wing outboard of rib 2 hold?", "Does the skin with its ribs hold?"]) {
    const asked = readWingAsk(text), said = withCheck(wingAnswer(asked, low.report, low.wing), asked, check, low.wing, low.report);
    for (const line of [said.heading, ...said.lines.filter((l) => !l.startsWith("Checked: "))]) assert.doesNotMatch(line, /rib strength|rib breaking/i, `${text}: ${line}`);
    assert.ok(!/^Yes: /.test(said.heading), `${text}: ${said.heading}`);
  }
  for (const text of ["Do the ribs hold?", "Does the root rib hold?", "Will any of the ribs break?", "Are the ribs ok?", "Is the rib strong enough?", "Do the wing's ribs hold?", "Does it fail in a rib?", "What is the margin of the ribs?", "Do ribs 1 and 2 hold?"]) assert.equal(ask("wing", text).heading, "A rib breaking is not checked by hand", text);
});

test("the ribs or flutter asked of with another part: what was checked by hand stands beside the check's number, and there is no yes", () => {
  const low = structuredClone(WING); for (const c of low.report.cases) c.checks["skin plies"].margin_ultimate = -0.3;
  low.report.passes = false; low.report.governing = { ...low.report.governing!, check: "skin plies", margin_ultimate: -0.3 };
  const say = (text: string) => { const asked = readWingAsk(text); return withCheck(wingAnswer(asked, low.report, low.wing), asked, CHECK, low.wing, low.report); };
  for (const text of ["Does the wing hold and do the ribs hold?", "Do the ribs and the skins hold?", "Does the skin fail in the rib region?", "Do the ribs hold, and is it safe?", "Does the wing hold and does it flutter?", "Do the ribs hold?", "Does it flutter?", "Does the skin fail in the rib area?", "If the ribs hold, does the wing hold?", "Does it hold without flutter?", "Does it flutter if it were aluminium?"]) {
    const said = say(text);
    assert.ok([said.heading, ...said.lines].some((line) => line.includes("−0.300")), text);
    if (!/^Do the ribs hold\?$/.test(text)) assert.doesNotMatch(said.heading, /^Yes\b/, text);
  }
  assert.match(say("Do the ribs hold?").heading, /^Yes: rib strength/);
  assert.match(say("Do the wing's ribs hold?").heading, /^Yes: rib strength/);
});

test("a word of the list that means something else names no way", () => {
  for (const text of ["Do all the plies through the thickness hold?", "Does it fail in shear through the 45 plies?", "Does Tsai-Wu yield a failure?"]) assert.doesNotMatch(ask("results", text).heading, /not checked/, text);
});

test("a plan's answer step says it too, and so does a question a model read", () => {
  assert.equal(wayStepAnswer("Does it fail in peel?", COUPON, printed)!.heading, "Peel is not checked in this result");
  assert.equal(wayStepAnswer("Does it hold?", COUPON, printed), null);
  const way = wayAsked("Does the potting hold?", { of: "plies", modes: COUPON.element.modes }, true)!;
  assert.equal(wayAnswer(way.rest, way.ways, failureAnswer(COUPON, "Does the potting hold?"), printed).title, "The potting is not checked in this result");
});

test("the preview of a change to a wing with a core names the core as not checked in shear", () => {
  const lowest = { "skin plies": 0.1, "skin buckling": 0.2 };
  assert.match(changeChecked(lowest, WING.wing), /such as the core of the skins in shear, /);
  assert.doesNotMatch(changeChecked(lowest, { ...WING.wing, skin: { half_stack: [0, 45] } } as WingDescription), /core/);
});

test("a part not modelled is said once by its own name, and the aileron of a case that is run is no part asked about", () => {
  assert.equal(ask("wing", "Do the inserts pull out?").heading, "Bearing and the inserts are not checked for this wing");
  assert.equal(ask("wing", "Do inserts pull out?").heading, "Bearing and the inserts are not checked for this wing");
  assert.equal(ask("wing", "Does the potted insert hold?").heading, "The potted insert is not checked for this wing");
  assert.match(ask("wing", "Does it hold with aileron?").heading, /^Yes: passes the 34 cases run/);
  assert.equal(ask("wing", "Does the aileron fail?").heading, "The aileron is not checked for this wing");
});
