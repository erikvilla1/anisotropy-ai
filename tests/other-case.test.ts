import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { modelAsksResults, routeMessage, type ChatState } from "../lib/chat-route";
import { otherCase, otherCaseLines, solvedCase, type SolvedCase } from "../lib/other-case";
import { applyMessage } from "../lib/studio-chat";
import { failureAnswer, failureLevel, failureVerdict } from "../lib/result-failure";
import type { Fields } from "../lib/studio-api";
import { exampleForm } from "../lib/studio-form";
import { emptyPlate } from "../lib/studio-plate";
import { talk, type Question } from "./assistant-questions/harness";

// A question asked beside a result of another size, load, layup or material than the one solved (register VR-139, VR-140; ADR-0099
// amendment 18). The coupon: IM7/8552 [45/0/-45/90]s, 25 mm wide, pulled 1 mm, 16,220 N.
const form = { ...exampleForm("2026-11-26"), library: "im7-8552" };
const solved: SolvedCase = { sizes: { width: 25, length: 250, tab_length: 56, ply_thickness: 0.1829, thickness: 1.463, element_size: 2.5 }, angles: [45, 0, -45, 90, 90, -45, 0, 45],
  loads: [{ dimension: "length", base: 1 }, { dimension: "force", base: 16220 }], material: "IM7 / 8552", loading: "tension" };
const OTHER = `What is the largest stress if the width is 30 mm?
What is the largest stress with a width of 15 mm?
With a 15 mm width, what is the largest stress?
largest stress at 15 mm width
What would the peak stress be if it were 15 mm wide?
What is the largest stress if the length is 100 mm?
What is the largest stress at 20 kN?
What is the largest stress if I pull it 2 mm?
What is the largest stress if the ply thickness is 0.2 mm?
What is the largest stress if the layup is [0/90]2s?
Which ply fails first if the layup is [0/90]2s?
Which ply fails first with T300/5208?
What is the failure load if the width is 15 mm?
What is the reaction force if the width is 15 mm?
What is the largest displacement if the width is 15 mm?
What is the modulus if the layup is [90]8?
Is it strong enough with a width of 15 mm?
why does ply 2 fail first if the width is 15 mm?
What is the largest stress if the coupon is 10% narrower?
What is the largest stress if the width is halved?`.split("\n");
const SAME = `What is the largest stress?
What is the largest stress in ply 2?
What is the largest stress in the 90 plies?
Is ply 2 above 1000 MPa?
Does it fail at 20 kN?
Will it hold at twice the load?
Which ply fails first?
What is the reaction force?
What is the largest stress with the width of 25 mm it has?
What is the stress in the 45 degree ply?
What is the largest stress if the layup is [45/0/-45/90]s?
What is the largest stress at 1 mm?
Is the reaction above 10 kN?
What is the stress 10 mm from the hole?
Tell me if it holds
If it fails, which ply is first?`.split("\n");
for (const text of OTHER) test(`another case: ${text}`, () => assert.notEqual(otherCase(text, form, solved), null));
for (const text of SAME) test(`the case solved: ${text}`, () => assert.equal(otherCase(text, form, solved), null));

// written by a reader who had not seen the code, after the rule was built
const UNSEEN_OTHER = [
  "what would the failure load be if I made it a bit wider, say 30 mm instead of 25",
  "ply thickness 0.25 instead, whats the first ply failure now",
  "twice as thick laminate same layup, what's the modulus",
  "pull it 2 mm rather than 1 - reaction?",
  "[0/90]2s instead of the quasi-iso, stiffness?",
  "Same coupon but 40 mm tabs. Does it still hold at 16 kN",
  "if I go to 300mm long, displacement at 1mm pull",
  "with 0.125 mm plies which ply fails first",
  "what about [0/45/90/-45]s at 20mm wide",
  "same thing with T700 instead of IM7/8552, reaction at 1 mm pull"
];
const UNSEEN_SAME = [
  "what's the reaction at 1 mm pull for the 25 x 250 mm IM7/8552 coupon?",
  "does the [45/0/-45/90]s coupon hold at 16,220 N",
  "first ply to fail in the 45/0/-45/90 coupon, is it ply 3?",
  "is the stress in the 0 deg ply above 900 MPa on the solved IM7/8552 case",
  "what's the modulus of the 25mm wide, 250mm long coupon with 56 mm tabs",
  "displacement at the 1 mm pull on the 250 mm long coupon?",
  "what stress does ply 5 see in that 8-ply symmetric laminate at 16220 N",
  "stress in the +45 ply at the centre of the 25 mm coupon, plz",
  "Which ply fails first for 45/0/-45/90s at 1 mm pull? Each ply is 0.183 mm",
  "Failure check: 16220 N on the 25 mm wide IM7/8552 coupon, does the first ply fail?"
];
const state = (over: Partial<ChatState> = {}): ChatState => ({ form, solved, readOnly: false, results: true, facts: true, api: true, modelReads: true, onPlate: false, plates: false,
  plate: emptyPlate(), here: [], ready: true, step: null, about: null, thread: null, sections: true, kept: true, ...over });
/** Whether anything on the page, or the model that reads questions of it, would answer from the result shown. */
const fromResult = (text: string, over: Partial<ChatState> = {}): boolean => {
  const { route } = routeMessage(text, state(over));
  return !["other-case", "plan"].includes(route) && (route !== "model" || modelAsksResults(text, form, true, solved));
};
for (const text of [...OTHER, ...UNSEEN_OTHER]) test(`never answered from the result shown: ${text}`, () => {
  for (const over of [{}, { kept: false }, { modelReads: false, kept: false }]) if (over.modelReads !== false || OTHER.includes(text)) assert.equal(fromResult(text, over), false, JSON.stringify(over));
});
for (const text of [...SAME, ...UNSEEN_SAME]) test(`answered as before: ${text}`, () => assert.notEqual(routeMessage(text, state()).route, "other-case"));

test("the change offered is one the setup's own reader reads, and a past run is told it is kept as it was", () => {
  for (const [text, key, value] of [["failure load if the width is 15 mm?", "width", "15"], ["failure load if the length is 100 mm?", "length", "100"], ["failure load with 20 mm tabs?", "tab_length", "20"],
    ["failure load if the ply thickness is 0.2 mm?", "ply_thickness", "0.2"], ["largest stress at 20 kN?", "value", "20000"], ["modulus if the layup is [90]8?", "ply_1", "90"], ["which ply fails first with T300/5208?", "library", "t300-5208"]]) {
    const other = otherCase(text, form, solved);
    assert.equal(applyMessage(form, other?.ask ?? "").rows[key], value, `${text}: ${other?.ask}`);
  }
  const other = otherCase("failure load if the width is 15 mm?", form, solved)!;
  assert.deepEqual(otherCaseLines(other, false), { title: "This result is for a width of 25 mm",
    lines: ["Nothing here is solved for a width of 15 mm, so no number on the page answers that.", "To find out, say “make it 15 mm wide and run it”, then ask again."] });
  assert.match(otherCaseLines(other, true).lines[1], /kept as it was solved/);
});

// Every number and every change in words counts (ADR-0099 amendment 20). Written by the rule's author, so they show what it does, not
// that it is right on wordings unseen
const STRICT_OTHER = `What is the largest stress at two thirds of the load?
What is the largest stress if the load goes up by 20%?
What is the reaction when the end moves half a millimetre?
How much force for 2 mm of pull?
What force gives 2 mm?
Does it fail with 2 mm applied?
Does it fail at seven twelfths of the load?
Does it fail if a third of the plies are 0?
Does it fail if the width is cut by a third?
What is the largest stress with a 1 mm crack?
What is the largest stress if the hole is moved 1 mm?
Does it fail with a one millimetre notch?
stress in ply 2 at a pull of 0.4 mm
max stress with a 3 mm pull
what's the largest stress for a 25 mm pull
reaction at 0.5 mm displacement
what is the reaction when stretched 2 mm
what if the coupon is 12 plies
how much load for 16 plies
stress with twelve plies
stress in ply 3 with 0.25 mm plies
largest stress at 80 C
largest stress at 120 °F
what is the failure load in wet conditions
what does T700 give for the reaction
which ply fails first in AS4/3501-6
failure load for glass fibre
failure load if E1 is 160 GPa
first ply to fail with a fibre strength of 1800 MPa
what's the reaction if the modulus is 120 GPa
largest stress if G12 = 4 GPa
strain at 12 kN
max shear stress when loaded to 25 kN
the reaction for a 300 mm long coupon
the reaction for a 300x25 mm coupon
the reaction for a 30 x 250 mm coupon
stress in a 40 mm coupon
stress with a 6 mm hole
stress concentration with a hole
stress if there were no tabs
largest stress without tabs
largest stress with thicker plies
largest stress with two extra 0 plies
largest stress if ply 3 is turned to 30 degrees
which ply fails first with [0/45/-45/90]s
which ply fails first for a 0/90 laminate
which ply fails first for a quasi-isotropic [60/0/-60]s
failure load for a wider coupon
failure load at half the width
stress in ply 2 at twice the load
stress in ply 2 at 50% more load
stress in ply 2 at 150% of the load
what's the modulus in bending
largest stress with a 1 mm mesh
largest stress with 5 mm elements
failure load of a 15mm wide strip
does it hold 20 kN with a 15 mm width
does it survive a 3 mm pull if it is 20 mm wide
if I use 20 mm of width what's the peak stress
15 mm: what's the largest stress
max stress for width 15
stress in the 0 plies for length = 150
would ply 1 break first if the 90s were 60s
what stress would I see in aluminum
ply 4 stress if we swap the 90s for 30s
what happens to the reaction at 1.2 mm
peak stress after 1000 cycles
peak stress if the load is increased by 10%
why does ply 2 fail first at a width of 40 mm
how is the modulus worked out for 0.25 mm plies
largest stress if pulled by 40 kN instead
max strain at 2% strain
tell me the reaction if the thickness was 2 mm
Suppose the strip were 18 mm across, what load breaks it?
What pull load would a 0.3 mm ply laminate take before first ply failure?
peak stress in the fibre direction if the grips were 80 mm
Give me the reaction for a stretch of 1.5 mm.
If I double the plies, what is the first-ply failure load?
would a [0]8 be stiffer
modulus for [±45]2s please
What's the max stress at -55C?
whats the reaction force at 1.5mm
how much force for 0.7 mm
how much does it stretch at 10 kN
displacement for a 10 kN load
what's the largest stress in ply 3 with a load of 8 kN
Largest stress if we go to 32 plies?
Is ply 2 above 1000 MPa at 2 mm?
which ply is worst at 12 mm width
the failure load at a 200 mm gauge length
which ply fails first using Toray T800S/3900-2
What happens to ply 1's stress when the 0s become 15s?
What is the stress concentration if there is a 1/4 inch hole?
largest stress for a 1 inch wide coupon
largest stress in a 10 inch long coupon
stress at the centre with 40 mm width
What would the stress in ply 2 be with E2 = 12 GPa
What is the Tsai-Wu index at 30 kN?
Which ply fails first if the 90 plies are removed?
failure load under a 3-point bend
tell me the reaction if the coupon is made half as long
Reaction for an 8 mm thick coupon
how strong is it with 24 plies
stiffness if I use woven fabric
the same coupon in glass: largest stress?
what is the biggest stress when the ply angle is 20 degrees
largest stress in the 60 plies
what is the reaction with [45/-45/0/90]s
what is the reaction with 45/-45/0/90
reaction for a 0/90/0 laminate
reaction for 1.2 times the displacement
stress for 3x the load
largest stress at 0.4 percent strain
What does ply 5 see at 1.8 mm?
And at 2 mm?
and for 30 mm wide?
what about 15 mm?
and with T300?
What if it's 20 wide?
largest stress width=20
does ply 1 fail at 30 kN with a 40 mm width
how far does it stretch before the first ply fails if the length is 150
why is the stress in ply 2 so high at 2 mm
how is the reaction worked out for 2 mm
explain why ply 4 fails first at 30 mm wide
what would you get with 0.13 mm thick plies
largest stress if the tabs are 30
is it stronger at 35 mm wide`.split("\n");
const STRICT_SAME = `What is the largest stress at the 1 mm pull?
What is the largest stress at 1 mm?
What is the largest stress at 1 mm of pull?
What is the largest stress with the 1 mm pull?
What is the largest stress at a pull of 1 mm?
What is the largest stress at a displacement of 1 mm?
What is the largest stress at 1 mm displacement?
What is the largest stress when it is pulled 1 mm?
What is the largest stress when it is pulled by 1 mm?
What is the largest stress when stretched 1 mm?
What is the largest stress for a one millimetre pull?
What is the largest stress under a one millimetre pull?
What is the largest stress at one millimeter?
What is the largest stress at one mm of stretch?
Does it fail at 1 mm?
Does it fail at the 1 mm pull?
Does it fail with the 1 mm pull?
Does it fail when pulled 1 mm?
Does it fail when it is pulled one millimetre?
Does it fail at a one millimetre pull?
Does it fail at one millimeter?
Does it fail under 1 mm of displacement?
Does it fail with 1 mm applied?
Does the coupon survive the 1 mm pull?
Which ply fails first at 1 mm?
Which ply fails first under the 1 mm pull?
Which ply fails first with a pull of one millimetre?
What load does the 1 mm pull need?
What force gives 1 mm?
What force does it take to stretch it 1 mm?
How much force for 1 mm of pull?
What is the reaction at 1 mm?
What is the reaction force at the 1 mm pull?
What is the reaction for one millimetre of stretch?
How big is the reaction when the end moves 1 mm?
How big is the reaction when the end moves one millimetre?
What is the stress in ply 2 after 1 mm of pull?
What is the strain at 1 mm?
Is it safe at 1 mm of extension?
What is the margin at the 1 mm pull?
How strong is it when I pull it one millimetre?
With one millimetre of pull, does anything break?
Is it strong enough for a 1 mm pull?
What is the failure index at 1.0 mm?
Why does ply 4 fail at 1 mm?
What is the largest stress at the applied displacement?
What is the largest stress at the applied 1 mm?
What is the largest stress at 16.2 kN?
What is the largest stress in the 25 mm wide coupon?
Does the 25 mm wide coupon pulled 1 mm fail?
What is the reaction of the 25 by 250 mm coupon at 1 mm?
is it 1200 MPa?
is the largest stress 1200 MPa?
why is the reaction 16.2 kN?
how did you get 16220 N?
stress in ply 2 at x = 10 mm
stress in ply 2 at x=10, y=125
stress at (10, 125)
stress 10 mm from the hole
stress 20 mm above the tab
the 5 largest stresses
top 3 plies by stress
give me the largest stress with 3 decimals
stress in ply 2 in MPa to 2 decimal places
stress in the 0 plies
stress in the 45s
stress in the 0/90 plies
compare the 45 and 90 plies
stress in the +45 and -45 plies
stress in ply 1, 2 and 3
stress in plies 1-4
stress in ply #3
stress at node 125
what's S11 in ply 4 at element 33
what is s22 in ply 3
does any ply exceed 1500 MPa
is the reaction above 10 kN
is the strain below 0.5 %
does it hold at 20 kN
does it fail at twice the load
is it safe with a safety factor of 1.5
does it hold if I pull it with 30 kN
is it strong enough if the load is 18 kN
would it hold at a 2 mm pull
what does ASTM D3039 say about the modulus
which ply carries more load
is the stress different in ply 2 and ply 3
where is the stress highest in the lower plies
is the stress in ply 1 twice as high as in ply 3
what is the stress halfway along the coupon
stress at half the length
largest stress in the 8-ply laminate
largest stress in the 25 mm wide coupon
largest stress in the 250 x 25 mm coupon
largest stress in the 25x250 coupon
largest stress in the 25 mm coupon
largest stress at the 1 mm pull
reaction at a displacement of 1 mm
reaction force for the 1 mm displacement
what is the modulus of the IM7/8552 coupon
what is the modulus of this carbon coupon
largest stress for IM7-8552
in which of the 8 plies is the stress largest
the two 90 plies, what stress do they have
stress in the outer 0° ply
stress in the 90 degree plies near the free edge
why does the 90 ply fail first
why do the 90s crack first
how is sigma 1 worked out in ply 2
what is the margin at 1 mm
if ply 3 fails what happens
if it fails, where?
can you tell me if ply 3 fails first
what is the first ply failure load
stress in the 1-2 plane
fibre direction stress, 1-direction
max stress in ply 2 with a plot
largest stress with the 56 mm tabs
largest stress with the 2.5 mm mesh
largest stress with the 0.183 mm plies
is the largest stress less than 90% of the strength
does at least one ply fail
how many of the plies are above 500 MPa
stress in ply 2, one number please
what is the poisson ratio
stress at element 1,234
is ply 7 worse than ply 2
what is the load in the coupon at 16.2 kN
largest stress in the first 2 plies
stress in the middle two plies
which two plies have the highest stress
is the peak at the 0.5 mm from the edge
What's the biggest stress anywhere in the coupon?
Which of the four different angles is worst?
At what load does the first ply fail?
At what displacement does ply 3 crack?
how much load can it carry before the first ply fails?
is the 0 ply at 1200 MPa?
Where on the 0 degree ply is the stress largest?
What are S11, S22 and S12 in ply 4?
max S22 in the 90s
Show me the top 10 elements by S11
what is the strain in the loading direction
Stress in ply 6, 5 mm in from the edge
stress in ply 2, 30 mm up from the bottom tab
stress at y = 125 mm, ply 4
stress in ply 1 at the middle
stress at mid-length
what's the stress in ply 8 near the grip
is any stress over 1 GPa
are all plies below 60% of their strength?
do any of the 45 degree plies crack before the 90 degree plies?
how close is ply 2 to failing
how much margin is left in ply 3
what's the Tsai-Wu index in ply 3
Is 16.2 kN the reaction?
so 16,220 N is the reaction, right?
what does 1182 MPa mean
the stress in ply 2 is 1182 MPa, why so high?
is 1182 MPa a lot
How does ply 1 compare with ply 8?
what's the ratio of the stress in ply 2 to ply 1
average stress across the width
what's the reaction in kN
what's the reaction in lbf
max stress in ksi
how stiff is the coupon
what's the modulus in GPa
is the modulus close to 60 GPa
does the first ply fail before 1 mm
does it reach first ply failure at 1 mm
first ply failure load for the 16-element wide mesh
largest stress with Hashin
which ply fails first by Tsai-Wu
which ply fails first with the max stress criterion
does the 25 mm x 250 mm coupon survive
is the 1 mm pull enough to break it
how much of the 16.2 kN goes through the 0 plies
what is the stress in the resin direction, 2-direction
why is ply 2 the highest and not ply 3
why is the stress in the 0 plies higher than in the 45 plies
how is 16220 N calculated
where does 16220 N come from
explain the 16.2 kN
is there any cracking at 1 mm
what's the third most loaded ply
largest shear stress between ply 1 and 2
smallest stress in the 90 plies`.split("\n");
for (const text of STRICT_OTHER) test(`a value not solved is never answered from the result: ${text}`, () => assert.equal(fromResult(text), false));
for (const text of STRICT_SAME) test(`a question of the result is still answered: ${text}`, () => assert.notEqual(routeMessage(text, state()).route, "other-case"));

const stored = (name: string): Fields => { const held = JSON.parse(readFileSync(`tests/fixtures/${name}/fields.json`, "utf8")); return held.fields ?? held; };
test("a past run or an imported model is compared with its own width, length, tabs, span, plies and material, never with the form's", () => {
  const elsewhere = { ...exampleForm("2026-11-26"), library: "t300-5208", width: "40", length: "300", ply_1: "0", ply_2: "0" };
  for (const [name, same, other] of [
    ["studio", ["a width of 25 mm", "IM7/8552", "56 mm tabs", "a length of 250 mm"], ["a width of 40 mm", "T300/5208", "30 mm tabs", "a length of 300 mm"]],
    ["studio-bending", ["a 48 mm span"], ["a 60 mm span"]],
    ["studio-import", ["a width of 25 mm", "a 0.8 mm pull"], ["a width of 40 mm", "T300/5208"]], // it names no material, so none is known to be its own
  ] as [string, string[], string[]][]) {
    const held = solvedCase(stored(name));
    for (const words of same) assert.equal(otherCase(`largest stress with ${words}`, elsewhere, held), null, `${name}: ${words}`);
    for (const words of other) assert.notEqual(otherCase(`largest stress with ${words}`, elsewhere, held), null, `${name}: ${words}`);
  }
});

test("a level in words is guarded as the same level in figures (ADR-0099 amendments 20 and 21)", () => {
  const read = (text: string) => otherCase(text, form, solved)?.named ?? null;
  for (const [words, figures] of [["does it hold with a factor of safety of two and a half?", "does it hold with a factor of safety of 2.5?"], ["does it hold if the load goes up by half?", "does it hold if the load goes up by 50%?"],
    ["does it hold at five and a half times the tension?", "does it hold at 5.5 times the tension?"], ["does it hold at three quarters of the load?", "does it hold at 75% of the load?"],
    ["does it hold at eleven times the load?", "does it hold at 11 times the load?"]]) { assert.equal(read(words), null, words); assert.equal(read(figures), null, figures); }
  for (const [words, figures] of [["what is the largest stress at two and a half times the load?", "what is the largest stress at 2.5 times the load?"], ["what is the largest stress at three quarters of the load?", "what is the largest stress at 75% of the load?"],
    ["does it hold with a width of two and a half inches?", "does it hold with a width of 2.5 inches?"]]) { assert.ok(read(words), words); assert.deepEqual(read(words), read(figures)); }
  // a multiple that is not read as one number is never answered from the load solved
  for (const text of ["what is the largest stress at a couple and a half times the load?", "what is the largest stress at 1.5 load?", "what is the largest stress if the width is cut in half?"]) assert.ok(read(text), text);
});

// Another kind of loading than the result's own, and a level said in more ways (ADR-0099 amendment 20). Written by the rule's author
const OTHER_LOADINGS: Record<string, string[]> = {
  tension: ["Does it hold in compression?", "Would it survive in bending?", "Is it safe in shear?", "Does it hold under torsion?", "Will it hold when twisted?", 
    "Is it ok under pressure?", "Does it hold sideways?", "Does it hold if pulled across its width?", "What about compression, does it hold?", "Can it take the same load in compression?", "Does it fail at 16 kN in compression?",
    "Which ply fails first in bending?", "Which ply fails first under compression?", "Does it hold if I push it?", "What is the safety factor in compression?", "How strong is it in compression?", "Does it fail when bent?"],
  compression: ["Does it hold when pulled?", "Is it safe under tension?", "What load does it take in tension?", "Does it hold in bending?"],
  bending: ["Does it hold in tension?", "What force does it carry if pulled?", "Is it safe in shear?"],
  shear: ["Does it hold in tension?", "Does it hold in compression?"],
};
const OWN_LOADINGS: Record<string, string[]> = {
  tension: ["Does it hold in tension?", "Is it strong enough in tension?", "Does it hold if I pull it?", "Does it fail in shear?", "Does the matrix fail in compression?", "Does ply 3 fail in shear?", "What is the largest stress in compression?", "What is the largest shear stress?",
    "Which plies are in compression?", "Is ply 3 in compression?", "What is the shear modulus?", "Does it hold if I push the load to 30 kN?"],
  compression: ["Does it hold in compression?", "Is it ok when compressed?", "Does it hold if I push it 2 mm?", "Which plies are in tension?"],
  bending: ["Does it hold in bending?", "Is it safe in three-point bending?", "Does the compression side fail first?", "Does it hold if the nose is pushed 2 mm?"],
  shear: ["Does it hold in shear?", "Does it hold if I pull it 2 mm?"],
};
for (const [loading, asked] of Object.entries(OTHER_LOADINGS)) for (const text of asked) test(`beside a result in ${loading}, another loading: ${text}`, () => {
  const routed = routeMessage(text, state({ solved: { ...solved, loading } }));
  assert.equal(routed.route, "other-case");
  assert.deepEqual(routed.route === "other-case" && routed.other.held, [loading]);
});
test("a loading that is a way of failing no result checks is said not checked first (ADR-0099 amendment 24)", () => {
  for (const text of ["Does it survive an impact?", "Will it survive a cyclic load?", "Does it buckle?"]) assert.equal(routeMessage(text, state({ solved: { ...solved, loading: "tension" } })).route, "way", text);
});
for (const [loading, asked] of Object.entries(OWN_LOADINGS)) for (const text of asked) test(`beside a result in ${loading}, its own: ${text}`, () => assert.equal(otherCase(text, form, { ...solved, loading }), null));
test("the loading compared is the result's own, not the setup's, and one no run is of is said to have none", () => {
  const now = { ...form, test: "unnotched compression" };
  assert.equal(otherCase("Does it hold in compression?", now, { ...solved, loading: "tension" })?.named[0], "compression");
  assert.equal(otherCase("Does it hold in tension?", now, { ...solved, loading: "tension" }), null);
  assert.equal(solvedCase(stored("studio-bending"))?.loading, "bending");
  assert.match(otherCaseLines(otherCase("Does it hold under torsion?", form, solved)!, false).lines[1], /no run for torsion/);
  assert.match(otherCaseLines(otherCase("Does it hold in bending?", form, solved)!, false).lines[1], /change the setup and run it/);
});
const LEVELS_READ: [string, number][] = [["Does it hold at 2 tonnes?", 1.209], ["Can it carry 2000 kg?", 1.209], ["Does it hold at 2000 daN?", 1.233], ["Would it hold with a third more load?", 4 / 3], ["Does it hold with 10% overload?", 1.1], ["Does it hold with an overload of 10%?", 1.1],
  ["Does it hold with a 20% increase in load?", 1.2], ["Does it fail if I pull 20% harder?", 1.2], ["Assume twice the force. Is it strong enough?", 2], ["Does it hold if I pull it 2 mm?", 2], ["Will it fail when the end moves 2 mm?", 2],
  ["What is the margin of safety with a factor of 1.5?", 1.5], ["Will it make it at 115 % load?", 1.15], ["How much more load can it take?", 1]];
for (const [text, times] of LEVELS_READ) test(`judged at its level: ${text}`, () => {
  assert.notEqual(routeMessage(text, state()).route, "other-case");
  const read = failureLevel(text, failureAnswer(stored("studio"), text)!.answer).times;
  assert.ok(read !== null && Math.abs(read - times) < 2e-3, `${read}`);
});
for (const text of ["Does it hold with 10% overload and 4 plies?", "Does it hold at twice the load and half the thickness?", "Does it hold if I pull it 2 mm at 15 mm wide?", "Does it hold if the thickness is doubled?", "Does it hold at 2 tonnes with a 6 mm hole?", "Assume twice the force on a wider strip. Does it hold?"])
  test(`a level beside another case is still another case: ${text}`, () => assert.notEqual(otherCase(text, form, solved), null));

// Register VR-428 to VR-433: a load per width was dropped, and the question answered at the load solved
const PER_WIDTH: [string, number, string][] = [["Does it fail at 50 kN/cm?", 125000, "Yes, it fails in tension at 50 kN/cm (125 kN over the 25 mm width)"], ["Does it hold at 1 kN/cm?", 2500, "Yes, the coupon holds in tension at 1 kN/cm (2.5 kN over the 25 mm width)"],
  ["Does it hold at 1 kN per cm of width?", 2500, "Yes, the coupon holds"], ["Does it hold at 1000 N/mm?", 25000, "No, it fails in tension at 1000 N/mm (25 kN over the 25 mm width)"], ["Does it hold at 1000 newtons per millimetre?", 25000, "No, it fails"], ["Does it hold at 5000 lbf/in?", 5000 * 4.4482216 / 25.4 * 25, "No, it fails"]];
for (const [text, newtons, verdict] of PER_WIDTH) test(`a load per width is judged over the coupon's width: ${text}`, () => {
  assert.equal(routeMessage(text, state()).route, "failure");
  const found = failureAnswer(stored("studio"), text)!, times = failureLevel(text, found.answer).times!;
  assert.ok(Math.abs(times * 16222.04 / newtons - 1) < 1e-3, `${times}`);
  assert.ok(failureVerdict(text, found)!.startsWith(verdict), failureVerdict(text, found)!);
});
for (const text of ["Max stress at 5 kN/cm?", "What is the largest stress at 700 N/mm?", "Largest stress at 5 kN per cm?", "Does it hold at 2 kN per ply?", "Does it hold at 30 kN/foot?"])
  test(`a load per width or per anything is never dropped: ${text}`, () => assert.equal(routeMessage(text, state()).route, "other-case"));
test("a load per area, or per width where there is no one width, is not compared", () => {
  for (const [name, text] of [["studio", "Does it hold at 200 N per square mm?"], ["studio", "Does it hold at 5 kN/cm2?"], ["studio-plate-clamped", "Does it hold at 1 kN/cm?"]]) {
    const found = failureAnswer(stored(name), text)!;
    assert.match(failureVerdict(text, found)!, /^Not compared at /, text);
  }
});

// A level named beside a check, a run, a why or a question of trust (ADR-0099 amendment 20; register VR-475 to VR-477)
const said = (ask: string, page = "results") => { const { route, said: answer } = talk({ page, ask, kind: "yes-no", style: "plain", route: "plan" } as Question, true); return { route, heading: answer.heading, lines: answer.lines ?? [] }; };
const AT_A_LEVEL: [string, string, RegExp][] = [
  ["results", "Check it at 3/4 of the load.", /^The coupon holds in tension at 0\.75 × the load$/], ["results", "Can you check it at 20 kN?", /^The coupon fails in tension at 20 kN$/],
  ["results", "Is it ok at twice the load?", /^No, it fails in tension at 2 × the load$/], ["results", "Is it ok at half a millimetre?", /^Yes, the coupon holds in tension at 0\.5 mm$/],
  ["plate-results", "Check it at half the load.", /^The plate holds at 0\.5 × the load$/], ["results", "Does it hold at half the pressure?", /^Yes, the coupon holds in tension at 0\.5 × the load$/],
  ["results", "Will it hold if I use a safety factor of 2 on the load?", /^No, it fails in tension at a factor of safety of 2$/], ["results", "Is it ok with a factor of 2?", /^No, it fails in tension at a factor of safety of 2$/],
  ["results", "Does it hold at a safety factor of 2 in tension?", /^No, it fails in tension at a factor of safety of 2$/]];
for (const [page, ask, heading] of AT_A_LEVEL) test(`${page}: the answer names the level asked: ${ask}`, () => { const answer = said(ask, page); assert.equal(answer.route, "failure"); assert.match(answer.heading!, heading); });
for (const ask of ["Run it at twice the load", "How far can I trust the result at half the load?", "Does it hold at nine tenths of what it carries now?", "What is the largest stress at nine tenths of what it carries now?"])
  test(`a level nothing is solved at is said so: ${ask}`, () => assert.equal(said(ask).route, "other-case"));
test("a check of the setup says the level or the number it judges nothing at, with no Yes and no word that it is ready", () => {
  for (const [page, ask, line] of [["results", "Is the setup ok at twice the load?", /^Nothing is judged at 2 × the load: /], ["ready", "Is it ready at twice the load?", /^Nothing is judged at 2 × the load: /],
    ["ready", "Check it at 3/4 of the load.", /^Nothing is judged at 0\.75 × the load: /], ["ready", "Is the setup ok at 0.75P?", /^Not used: the number in “Is the setup ok at 0\.75P”/]] as const) {
    const answer = said(ask, page);
    assert.equal(answer.heading, "The setup is checked as it stands", ask);
    assert.match(answer.lines[0], line);
  }
  assert.equal(said("Is it ready to run?", "ready").heading, "Yes, ready to run");
  assert.equal(said("Run it 3 times").route, "run"); // a count of runs is no load
});
for (const page of ["results", "plate-results"]) for (const ask of ["Does it hold at 0.75P?", "Is it ok at 0.75P?", "Check it at 0.75P.", "What is the largest stress at 0.75P?", "What is the margin at 0.75P?", "Run it at 0.75P", "How far can I trust the result at 0.75P?"])
  test(`${page}: a load written with a letter gets no Yes and is said back: ${ask}`, () => {
    const answer = said(ask, page);
    assert.equal(answer.route, "other-case");
    assert.match(answer.lines[0], /^Nothing here is solved for a load of 0\.75P/);
  });
test("a question of why it fails may say the load its first ply fails at; at another load or of another case it is not answered so", () => {
  for (const ask of ["Why does it fail at 1.032 mm?", "Why does ply 4 fail at 16.74 kN?"]) assert.equal(said(ask).route, "why", ask);
  for (const ask of ["Why is the stress so high at 1.032 mm?", "Why does it fail at 1.032 mm if it is 15 mm wide?"]) assert.equal(said(ask).route, "other-case", ask);
  const other = said("Why does it fail at 3 mm?");
  assert.equal(other.route, "failure");
  assert.ok(other.lines.some((line) => line.startsWith("At 3 mm the coupon fails")), other.lines.join("\n"));
});
