import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { readWingAsk, wingElsewhere } from "../lib/wing-chat";

// A value asked for a wing changed in words is not answered from the wing worked, whatever the change is called (ADR-0128 amendment 7).
const { wing } = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf8"));
const refused = (text: string): boolean => wingElsewhere(readWingAsk(text), wing) !== null;

const CHANGES = ["weaker plies", "stronger spars", "damaged ribs", "voids in the skin", "worse bonding", "woven skins", "a missing rib", "looser joints", "weaker material", "cracked caps", "a crushed core", "one rib missing", "the rear spar gone", "wet skins", "softer foam", "poor joints", "less stiff ribs", "water in the core", "a dent in the skin", "ice on the wing"];

test("a value asked for a changed wing is never answered from the wing worked", () => {
  for (const change of CHANGES) for (const text of [`What is the tip deflection with ${change}?`, `What is the largest stress in the skin with ${change}?`, `What is the smallest margin with ${change}?`]) assert.ok(refused(text), text);
  for (const text of ["How do I get the smallest margin with cracked caps?", "What is the tip deflection for weaker plies?", "What is the tip deflection when the skins are weaker?", "What is the tip deflection after ageing?", "What is the smallest margin once a rib has cracked?", "Say the caps are cracked. What is the smallest margin?", "What is the margin of a wing with cracked caps?",
    "What is the smallest margin with a dent in the skin?",
    "What is the smallest margin with recycled fibres?",
    "What is the tip deflection with fuel inside?",
    "What is the tip deflection with a winglet?",
    "What is the tip deflection with an engine on it?",
    "What is the smallest margin with a hole in the web?",
    "What is the smallest margin with metal ribs?",
    "What is the smallest margin with a balsa core?",
    "What is the smallest margin with bird strike?",
    "What is the smallest margin with icing?",
    "What is the smallest margin after lightning strike?",
    "What is the tip deflection with flaps down?",
    "What is the smallest margin with swept wings?",
    "What is the smallest margin with a taper?",
    "What is the smallest margin with an extra spar?",
    "What is the tip deflection with fewer ribs?",
    "What is the smallest margin with corrugated webs?",
    "What is the smallest margin with poor glue in the cap joint?",
    "What is the smallest margin when the core gets wet?",
    "What is the smallest margin after ten years in service?",
    "What is the largest stress with skins debonded from the ribs?",
    "What is the smallest margin in turbulence?",
    "What is the smallest margin with tougher resin?"]) assert.ok(refused(text), text);
});

test("a question of the wing worked is answered as before", () => {
  for (const text of [
    "What is the tip deflection with the load applied?",
    "What is the deflection for the present layup?",
    "What is the tip deflection with the 2 m half span?",
    "How far does the tip bend with the 2 m half span?",
    "is there a rib design for a wing built on a box spar?",
    "What is the smallest margin with its load case?",
    "What is the smallest margin for each part?",
    "What is the smallest margin in the skin?",
    "What is the smallest margin at the root?",
    "What is the smallest margin with the factor of safety?",
    "What is the largest stress in the caps at limit load?",
    "What is the tip twist with the gust case?",
    "What is the tip deflection under limit load?",
    "What is the reserve factor for shear buckling?",
    "What is the margin for skin buckling?",
    "What is the margin for web buckling?",
    "What is the smallest margin with this material?",
    "What is the margin on the lower skin?",
    "What is the margin in the front spar?",
    "What is the margin in the rear spar?",
    "What is the margin of the inner ribs?",
    "Which rib has the smallest margin?",
    "What is the largest strain in the upper cap with its station?",
    "What is the smallest margin when it is loaded to ultimate?",
    "What is the smallest margin in cruise?",
    "What is the first natural frequency with units?",
    "What is the weight of the wing with the core?",
    "What is the tip deflection when the wing is at its dive speed?",
    "What is the tip deflection compared with the half span?",
    "What is the deflection as a percent of span?",
    "What is the smallest margin with my inputs?",
    "What is the smallest margin with the default settings?",
    "What is the tip deflection when the wing is loaded?",
    "What is the tip deflection with the wing as I set it up?",
    "What is the smallest margin using Tsai-Wu?",
    "What is the smallest margin using your method?",
    "What is the smallest margin and where is it?",
    "Which part governs with the smallest margin?",
    "What is the smallest margin among the ribs?",
    "What is the smallest margin for the spar caps?",
    "What is the smallest margin for each check?",
    "What is the margin for core shear?",
    "What is the margin in the upper skin at the tip?",
    "What is the largest stress in the spar with units in ksi?",
    "What is the tip deflection in inches?",
    "What is the tip deflection as a percentage of half span?",
    "What is the twist at the tip under the gust?",
    "What is the tip deflection under the critical load case?",
    "What is the largest strain under limit load?",
    "What is the reserve factor under ultimate load?",
    "What is the smallest margin in positive manoeuvre?",
    "What is the smallest margin at dive speed?",
    "What is the margin for wrinkling of the skin?",
    "What is the smallest margin with respect to buckling?",
    "What is the weight with everything included?",
    "What is the first frequency with its mode?",
    "What is the deflection when pulling up at limit?",
    "What is the smallest margin with the ribs I have?",
    "What is the smallest margin with this foam core?",
    "What is the smallest margin with this skin layup?",
    "What is the largest stress near the root rib?",
    "What is the largest stress on the front spar?",
    "What is the smallest margin before flutter?",
    "Is the margin okay with the regulations?",
    "How does the smallest margin compare with the allowable?",
    "How do I raise the smallest margin?", "How can we improve the smallest margin with this material?",
    "What is the largest stress in outboard bays?",
    "What is the stress in thin parts of the skin?",
    "What is the margin of the most critical part?",
    "What is the tip deflection with its place?", "What is the smallest margin with the ply it is in?", "What is the largest stress in the skin with its station?",
  ]) assert.ok(!refused(text), text);
});

test("the answer says which words it could not take, and which wing was worked", () => {
  const said = wingElsewhere(readWingAsk("What is the smallest margin with cracked caps?"), wing)!;
  assert.match(said.lines[0], /^“with cracked caps” could not be read as part of a question about the wing worked, so no number is given: it may describe another one\.$/);
  assert.match(said.lines[1], /^The wing worked: half span /);
});
