import { test } from "node:test";
import assert from "node:assert/strict";
import { modelAsksResults, routeMessage, type ChatState } from "../lib/chat-route";
import { otherCase, otherCaseLines, type SolvedCase } from "../lib/other-case";
import { applyMessage } from "../lib/studio-chat";
import { exampleForm } from "../lib/studio-form";
import { emptyPlate } from "../lib/studio-plate";

// A question asked beside a result of another size, load, layup or material than the one solved (register VR-139, VR-140; ADR-0099
// amendment 18). The coupon: IM7/8552 [45/0/-45/90]s, 25 mm wide, pulled 1 mm, 16,220 N.
const form = { ...exampleForm("2026-11-26"), library: "im7-8552" };
const solved: SolvedCase = { sizes: { width: 25, length: 250, tab_length: 56, ply_thickness: 0.1829, thickness: 1.463, element_size: 2.5 }, angles: [45, 0, -45, 90, 90, -45, 0, 45],
  loads: [{ dimension: "length", base: 1 }, { dimension: "force", base: 16220 }] };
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
