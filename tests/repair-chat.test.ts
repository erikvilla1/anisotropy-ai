import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  asksRepairPlan, changeLine, previewPlace, previewRows, readRepairAsk, repairAnswer, STEPS_NOT_WORKED, REPAIR_EXAMPLES, REPAIR_ROUTES, routeRepairAsk, setupOf, sweepHeading, sweepLine, sweepTable,
  type RepairAsk, type RepairChangePreview, type RepairHeld, type RepairSweepAnswer,
} from "../lib/repair-chat";
import {
  BOND_ONSET_UNSETTLED, CARRIES_IS_NOT_THE_STRENGTH, EXAMPLE_REPAIR, EXTERNAL_REPAIR, LET_GO_IS_NOT_THE_STRENGTH, NOT_THE_STRENGTH, withValue,
  type RepairAnswer, type RepairBond, type RepairPliesJob, type RepairSolve,
  plyBefore,
} from "../lib/repair";
import { NO_FACTOR } from "../lib/repair-safety";
import { atLevel, levelOf } from "../lib/repair-level";
import { bannedIn } from "../lib/studio-copy";
import { elasticSentence } from "../lib/repair-card";

import { isCard, questionAnswered } from "../lib/repair-card";
/** What a message is read as, without the message itself, which every ask answered from the result keeps (ADR-0136 amendment 13). */
const without = ({ text: _, ...ask }: RepairAsk): RepairAsk => ask;
const readAs = (...of: Parameters<typeof readRepairAsk>) => without(readRepairAsk(...of));
const routed = (...of: Parameters<typeof routeRepairAsk>) => without(routeRepairAsk(...of));

// The repair's chat (ADR-0136): what the page reads in a message by its own patterns, and how it answers from the engine's report and
// the solved slice. The answers, the previews, the sweep and its check are the engine's and the solver's own, written by
// scripts/repair-choices.py and checked against the API by api/tests/test_repairs_api.py.
const read = <T>(name: string): T => JSON.parse(readFileSync(`tests/fixtures/repair/${name}.json`, "utf8")) as T;
const ANSWER = read<RepairAnswer>("example-answer"), EXTERNAL = read<RepairAnswer>("external-answer"), SOLVE = read<RepairSolve>("example-solve");
const PREVIEW = read<RepairChangePreview>("example-change"), STEP = read<RepairChangePreview>("example-step-change");
const SWEEP: RepairSweepAnswer = { ...read<RepairSweepAnswer>("example-sweep"), check: read<RepairSweepAnswer["check"]>("example-sweep-check") };

const HAND: RepairHeld = { repair: EXAMPLE_REPAIR, report: ANSWER.report, slice: null, sliceStale: false, needs: [] };
const SOLVED: RepairHeld = { ...HAND, slice: SOLVE.report };
// the bond followed until it lets go (ADR-0140): the page that can follow it, and the page that has
const BOND = read<RepairBond>("example-bond");
const CAN_FOLLOW: RepairHeld = { ...HAND, bondNeeds: [] };
const FOLLOWED: RepairHeld = { ...SOLVED, bond: BOND.report, bondNeeds: [] };
// the repair carried until it cannot hold the load (ADR-0141): the page that can carry it, and the page that has
const PLIES = read<RepairPliesJob>("example-plies").report!, PLIES_FINER = read<RepairPliesJob>("example-plies-finer").report!,
  PLIES_SETTLE = read<RepairPliesJob>("example-plies-settle").report!;
const CAN_CARRY: RepairHeld = { ...CAN_FOLLOW, pliesNeeds: [] };
const CARRIED: RepairHeld = { ...FOLLOWED, plies: PLIES, pliesNeeds: [] };
// the example's run says why its loads are not settled values (ADR-0141 amendments 5 and 6), and the chat says it beside them
const UNSETTLED = "Matrix cracks soften side by side in 4,530 pairs of neighbouring elements along the load, each spending the crack's energy, so the loads are not settled values: they move with the mesh. A break reached elements 4.18 times larger than the smallest it softened in, which can hold a crack back and so read the load high. A break had begun by the largest load held, so that load is what this mesh gives, not a settled value: a break's load comes down as the mesh is refined, and it may read high by an amount one mesh cannot say. The break ran through elements up to 0.17 of the length over which it spends its energy.";
const ON_TOP: RepairHeld = { repair: EXTERNAL_REPAIR, report: EXTERNAL.report, slice: null, sliceStale: false, needs: [] };
const say = (message: string, held: RepairHeld = HAND) => repairAnswer(readRepairAsk(message, held.report?.kind ?? "flush"), held);

const changeOf = (message: string, kind: "flush" | "external" = "flush") => {
  const ask = readRepairAsk(message, kind);
  assert.equal(ask.route, "repair-change", `“${message}” is read as a change`);
  return ask as Extract<RepairAsk, { route: "repair-change" }>;
};
const sweepOf = (message: string, kind: "flush" | "external" = "flush") => {
  const ask = readRepairAsk(message, kind);
  assert.equal(ask.route, "repair-sweep", `“${message}” is read as a sweep`);
  return ask as Extract<RepairAsk, { route: "repair-sweep" }>;
};

test("the plan's two changes are read into the engine's form, every number and its unit from the words", () => {
  for (const message of ["Add a step", "add a step", "add one step", "one more step", "add another step please", "Can you add another step?", "what if I add a step?", "ad a step"]) {
    assert.deepEqual(changeOf(message).change, { action: "add_steps", count: 1 }, message);
  }
  for (const message of ["make each step 0.5 in", "Make each step 0.5 in.", "set the step length to 0.5 in", "make the steps 1/2 in", 'make each step 0.5"', "0.5 in steps", "0.5 inch step length"]) {
    assert.deepEqual(changeOf(message).change, { action: "set", quantity: "step_length", value: 0.5, unit: "in" }, message);
  }
  assert.equal(changeLine({ action: "set", quantity: "step_length", value: 0.5, unit: "in" }), "The step length set to 0.5 in.");
  assert.equal(changeLine({ action: "add_steps", count: 1 }), "1 step added.");
});

test("a change of the steps reads its count, its new plies' angles and whether the same plies are regrouped", () => {
  assert.deepEqual(changeOf("add 2 steps").change, { action: "add_steps", count: 2 });
  assert.deepEqual(changeOf("add a step of 45/-45", "external").change, { action: "add_steps", count: 1, angles: [45, -45] });
  assert.deepEqual(changeOf("add a step with a 0° ply").change, { action: "add_steps", count: 1, angles: [0] });
  assert.deepEqual(changeOf("remove a step").change, { action: "remove_steps", count: 1 });
  assert.deepEqual(changeOf("take off 2 steps").change, { action: "remove_steps", count: 2 });
  for (const message of ["make it 5 steps", "use 5 steps", "set the number of steps to 5", "steps: 5", "5 steps", "how about 5 steps", "I want 5 steps", "go back to 5 steps"]) {
    assert.deepEqual(changeOf(message).change, { action: "set_steps", count: 5 }, message);
  }
  assert.deepEqual(changeOf("2 plies per step").change, { action: "regroup", count: 2 });
  assert.deepEqual(changeOf("use two plies a step").change, { action: "regroup", count: 2 });
  assert.deepEqual(changeOf("cut the same plies in 2 steps").change, { action: "regroup_steps", count: 2 });
  assert.equal(changeLine({ action: "regroup_steps", count: 2 }), "The same plies cut in 2 steps.");
  assert.equal(changeLine({ action: "add_steps", count: 1, angles: [45, -45] }), "1 step added, of plies at 45°, −45°.");
});

test("a value is set by its quantity, with the unit as written or the repair's own", () => {
  const set = (message: string, kind: "flush" | "external" = "flush") => changeOf(message, kind).change;
  assert.deepEqual(set("set the step length to 10 mm"), { action: "set", quantity: "step_length", value: 10, unit: "mm" });
  assert.deepEqual(set("step length 10"), { action: "set", quantity: "step_length", value: 10 });
  assert.deepEqual(set("what if the step length were 6 mm?"), { action: "set", quantity: "step_length", value: 6, unit: "mm" });
  assert.deepEqual(set("change the bondline to 0.15 mm"), { action: "set", quantity: "bondline", value: 0.15, unit: "mm" });
  assert.deepEqual(set("make the adhesive thickness 0.006 in"), { action: "set", quantity: "bondline", value: 0.006, unit: "in" });
  assert.deepEqual(set("increase the load to 150 N/mm"), { action: "set", quantity: "load", value: 150, unit: "N/mm" });
  assert.deepEqual(set("set the load to 800 lb/in"), { action: "set", quantity: "load", value: 800, unit: "lb/in" });
  assert.deepEqual(set("load = 150"), { action: "set", quantity: "load", value: 150 });
  assert.deepEqual(set("make the hole 1 in"), { action: "set", quantity: "damage", value: 1, unit: "in" });
  assert.deepEqual(set("set the overlap to 15 mm"), { action: "set", quantity: "cover_overlap", value: 15, unit: "mm" });
  assert.deepEqual(set("set the overlap to 15 mm", "external"), { action: "set", quantity: "patch_overlap", value: 15, unit: "mm" });
  // a unit the engine has no name for, or of the wrong kind, goes to it as written: the engine refuses it in words (ADR-0002)
  assert.deepEqual(set("set the step length to 5 psi"), { action: "set", quantity: "step_length", value: 5, unit: "psi" });
  assert.deepEqual(set("set the step length to 1 ft"), { action: "set", quantity: "step_length", value: 1, unit: "ft" });
});

test("a number is read whole and a force over an area is a pressure (ADR-0136 amendment 6)", () => {
  for (const [message, quantity, value, unit] of [["set the load to 1,200 N/mm", "load", 1200, "N/mm"], ["set the load to 1 200 N/mm", "load", 1200, "N/mm"],
    ["make the step length 1 1/2 in", "step_length", 1.5, "in"], ["make each step 1 1/2 in", "step_length", 1.5, "in"], ["make the step length 1½ in", "step_length", 1.5, "in"], ["set the step length to 12,5 mm", "step_length", 12.5, "mm"]] as const) {
    assert.deepEqual(changeOf(message).change, { action: "set", quantity, value, unit }, message);
  }
  assert.equal(sweepOf("smallest repair that stays elastic at 1,200 N/mm").sweep?.load, 1200);
  assert.notEqual((readRepairAsk("set the load to 300 N/mm²", "flush") as { change?: { unit?: string } }).change?.unit, "N/mm"); // a stress is never the running load
});

test("one step's own length is never set on every step (ADR-0136 amendment 8)", () => {
  for (const message of ["set step 2 to 15 mm", "make the second step 15 mm", "make step 2 longer", "set the length of step 2 to 15 mm", "make the deepest step 0.5 in long",
    "set step 2 to 15", "step 2: 15 mm", "steps 2 and 3 to 15 mm", "make each step 10 mm except the first", "make step 2 1/2 in", "what if step 1 were 20 mm?",
    "set step 2 to 15 mm, then solve it"]) {
    const ask = changeOf(message);
    assert.equal(ask.change, null, message);
    assert.ok(!ask.asks && ask.panel === "repair-damage" && ask.problem?.startsWith("The chat sets one length for every step, so nothing was changed."), message);
    assert.ok(!asksRepairPlan(message), message);
  }
  for (const [message, value] of [["make every step 10 mm", 10], ["make the steps 10 mm", 10], ["step 2 mm", 2], ["make 2 steps 10 mm long", 10], ["one step 10 mm", 10], ["make the steps 1 1/2 in", 1.5]] as const) {
    const found = changeOf(message).change;
    assert.ok(found && found.action === "set" && found.quantity === "step_length" && found.value === value, message);
  }
  for (const message of ["make the last step 2 plies", "change step 2 to 45 degrees"]) assert.doesNotMatch((readRepairAsk(message) as { problem?: string | null }).problem ?? "", /one length for every step/, message);
});

test("a change with no value is asked for one, and what the chat does not change is said", () => {
  // an amount to add is no value to set: "make the hole 5 mm bigger" set the diameter to 5 mm before (ADR-0136 amendment 1)
  for (const message of ["make the steps longer", "double the step length", "increase the bondline by 0.05 mm", "thicker bondline", "raise the load 10%",
    "make the hole 5 mm bigger", "make the hole 5 mm biger", "steps 2 mm longer please", "make the bondline 0.05 mm thinner", "add 5 mm to the step length",
    "take 0.05 mm off the bondline", "the damage is 1/4 in larger", "load 20 N/mm higher"]) {
    const ask = changeOf(message);
    assert.equal(ask.change, null, message);
    assert.ok(ask.asks && ask.problem?.startsWith("To what value?"), message);
  }
  assert.match(changeOf("make the hole 5 mm bigger").problem ?? "", /^To what value\? The chat sets the damage's diameter to the value you give and does not work one out: for example “set the damage's diameter to 30 mm”/);
  for (const [message, value] of [["make the hole 30 mm", 30], ["set the damage to 30 mm", 30], ["make the steps 15 mm long", 15], ["use a 0.2 mm bondline", 0.2]] as const) {
    const found = changeOf(message).change;
    assert.ok(found && found.action === "set" && found.value === value, `${message}: a value to set is still set`);
  }
  assert.equal(say("double the step length").kind, "ask");
  assert.match(say("double the step length").lines[0], /does not work one out: for example “set the step length to 10 mm”/);
  for (const message of ["remove the cover plies", "change the patch layup to 0/90", "use a different material", "swap the adhesive", "replace the patch plies", "switch the laminate", "add a ply"]) {
    const ask = changeOf(message);
    assert.ok(ask.change === null && !ask.asks && ask.problem?.includes("model tree on the left"), message);
    assert.equal(say(message).heading, "Not a change the chat makes");
  }
});

test("a fragment takes its question, its sweep or its change from the message before it, with the new value", () => {
  const elastic = readRepairAsk("is the adhesive still elastic at 200 N/mm");
  assert.equal(elastic.route, "repair-result");
  for (const message of ["and at 250?", "now 250", "what about 250", "at 250 N/mm"]) {
    const next = readRepairAsk(message, "flush", elastic) as Extract<RepairAsk, { route: "repair-result" }>;
    assert.equal(next.route, "repair-result", message);
    assert.equal(next.topic, (elastic as typeof next).topic, message);
    assert.equal(next.load?.value, 250, message);
  }
  assert.equal(repairAnswer(readRepairAsk("and at 250?", "flush", elastic), HAND).heading, "No, by hand: past its elastic limit at 250 N/mm");
  assert.equal(repairAnswer(elastic, HAND).heading, "Yes, by hand: still elastic at 200 N/mm");
  const swept = sweepOf("sweep step length 3 to 25 mm at 230 N/mm");
  assert.deepEqual((readRepairAsk("and at 200?", "flush", swept) as typeof swept).sweep, { quantity: "step_length", start: 3, end: 25, unit: "mm", load: 200 });
  assert.deepEqual((readRepairAsk("now 1.3 kN/mm", "flush", swept) as typeof swept).sweep, { quantity: "step_length", start: 3, end: 25, unit: "mm", load: 1.3, load_unit: "kN/mm" });
  const set = changeOf("set the bondline to 0.15 mm");
  assert.deepEqual((readRepairAsk("now 0.2 mm", "flush", set) as typeof set).change, { action: "set", quantity: "bondline", value: 0.2, unit: "mm" });
  assert.deepEqual((readRepairAsk("try 0.1", "flush", set) as typeof set).change, { action: "set", quantity: "bondline", value: 0.1 });
  // A value of another kind, a message that says more than a value, or no message before, is read on its own.
  assert.deepEqual(changeOf("200 N/mm").change, (readRepairAsk("200 N/mm", "flush", set) as typeof set).change);
  assert.deepEqual(readAs("and at 10 mm?", "flush", elastic), readAs("and at 10 mm?"));
  assert.deepEqual(changeOf("add a step", "flush").change, (readRepairAsk("add a step", "flush", elastic) as typeof set).change);
  assert.deepEqual(readAs("and at 250?"), readAs("and at 250?", "flush", undefined));
});

test("a sweep reads its quantity, its range and the load, each with its unit", () => {
  assert.deepEqual(sweepOf("sweep the step length").sweep, { quantity: "step_length" });
  assert.deepEqual(sweepOf("sweep the step length from 3 to 25 mm").sweep, { quantity: "step_length", start: 3, end: 25, unit: "mm" });
  assert.deepEqual(sweepOf("vary the bondline between 0.05 and 0.15 mm").sweep, { quantity: "bondline", start: 0.05, end: 0.15, unit: "mm" });
  assert.deepEqual(sweepOf("sweep step length 3 to 25 mm at 230 N/mm").sweep, { quantity: "step_length", start: 3, end: 25, unit: "mm", load: 230, load_unit: "N/mm" });
  assert.deepEqual(sweepOf("what is the smallest step length that keeps the adhesive elastic at 230 N/mm?").sweep, { quantity: "step_length", load: 230, load_unit: "N/mm" });
  assert.deepEqual(sweepOf("how many steps do I need for 200 N/mm").sweep, { quantity: "steps", load: 200, load_unit: "N/mm" });
  assert.deepEqual(sweepOf("compare 1, 2 and 4 steps").sweep, { quantity: "steps" });
  assert.deepEqual(sweepOf("what bondline keeps it elastic at 260 N/mm").sweep, { quantity: "bondline", load: 260, load_unit: "N/mm" });
  assert.deepEqual(sweepOf("sweep the overlap from 5 to 20 mm").sweep, { quantity: "cover_overlap", start: 5, end: 20, unit: "mm" });
  assert.deepEqual(sweepOf("sweep the overlap from 5 to 20 mm", "external").sweep, { quantity: "patch_overlap", start: 5, end: 20, unit: "mm" });
  assert.deepEqual(sweepOf("smallest repair that stays elastic at 3000 lb/in").sweep, { quantity: "step_length", load: 3000, load_unit: "lb/in" });
});

test("values listed are the sweep's own, and a question of how long or how thick is worked, never read as a load (amendment 11)", () => {
  const listed: [string, object][] = [
    ["Compare step lengths of 8, 10 and 15 mm", { quantity: "step_length", values: [8, 10, 15], unit: "mm" }],
    ["Which is better, 10 or 15 mm steps?", { quantity: "step_length", values: [10, 15], unit: "mm" }],
    ["compare 0.25 in and 0.5 in steps", { quantity: "step_length", values: [0.25, 0.5], unit: "in" }],
    ["compare step lengths of 8, 10 and 15 mm at 230 N/mm", { quantity: "step_length", values: [8, 10, 15], unit: "mm", load: 230, load_unit: "N/mm" }],
    ["Which bondline is better: 0.1 mm or 0.2 mm?", { quantity: "bondline", values: [0.1, 0.2], unit: "mm" }],
    ["How long should each step be?", { quantity: "step_length" }], ["does a longer step help?", { quantity: "step_length" }],
    ["Would a thicker bondline help?", { quantity: "bondline" }], ["How many steps should it have?", { quantity: "steps" }], ["how many plies should each step have?", { quantity: "steps" }]];
  for (const [message, sweep] of listed) assert.deepEqual(sweepOf(message).sweep, sweep, message);
  assert.deepEqual(sweepOf("compare the overlap at 10 and 20 mm", "external").sweep, { quantity: "patch_overlap", values: [10, 20], unit: "mm" });
  assert.equal(sweepOf("compare step lengths of 8 mm and 0.5 in").sweep, null, "two units are asked about");
  assert.match(sweepLine({ quantity: "step_length", values: [8, 10, 15], unit: "mm" }), /at 8, 10, 15 mm/);
});

test("the plan's sweep is run as the smallest repair whose adhesive stays elastic, never as a strength", () => {
  // "the smallest repair that brings back a strength you name": with a load, the step length is swept and the reading says so
  for (const message of ["smallest repair that stays elastic at 230 N/mm", "the smallest repair that restores a strength of 230 N/mm", "bring back 230 N/mm with the smallest repair",
    "what is the smallest repair that carries 230 N/mm"]) {
    const ask = sweepOf(message);
    assert.deepEqual(ask.sweep, { quantity: "step_length", load: 230, load_unit: "N/mm" }, message);
    assert.equal(ask.assumed, true);
    const said = say(message);
    assert.equal(said.kind, "sweep");
    assert.match(said.lines[0], /^The step length, from a fifth of its value to twice it, for the smallest repair whose adhesive is still elastic at 230 N\/mm\. No quantity was named/);
    assert.doesNotMatch(said.lines.join(" "), /strength|carr/);
  }
  assert.equal(sweepLine({ quantity: "steps", load: 200, load_unit: "N/mm" }), "The same plies in every number of steps that divides them, for the smallest repair whose adhesive is still elastic at 200 N/mm.");
  // with no load, or a strength as a share, it asks once what load, in words that give an example
  assert.match(sweepOf("smallest repair").problem ?? "", /^Smallest for what load\? Name the load per unit width/);
  assert.match(sweepOf("the smallest repair that brings back 90% of the strength").problem ?? "", /^The page has no strength to bring back\. Name a load per unit width/);
  assert.match(sweepOf("smallest repair that takes 300 MPa").problem ?? "", /not a stress/);
  assert.equal(say("smallest repair").kind, "ask");
  // a sweep that would show nothing is declined with the reason
  const load = sweepOf("sweep the load");
  assert.ok(load.sweep === null && !load.asks && load.problem?.includes("every stress grows in step with the load"));
  assert.match(sweepOf("sweep the step length from 25 to 3 mm").problem ?? "", /from its smaller value up to its larger/);
});

test("a question of the result is answered from the report, the answer as the heading and every number the engine's", () => {
  const shear = say("what is the largest shear?");
  assert.equal(shear.heading, "12.65 MPa by hand, at the inner end of the ledge of step 1");
  assert.deepEqual(shear.lines, ["The largest shear stress in the adhesive under 100 N/mm.", "The solved slice gives it too, with the peel stress.", "No factor of safety is applied."]);
  for (const message of ["where is the shear highest", "peak shear stress", "whta is the peak sheer", "what's the max shear stres", "stress in the adhesive",
    // found on the live site, 2026-12-09: "bondline" beside a stress was read as a question of the bondline's thickness
    "what is the peak shear stress in the bondline?", "tell me the peak shear stress in the bondline", "peak shear in the bondline"]) assert.equal(say(message).heading, shear.heading, message);
  for (const message of ["how thick is the bondline?", "what is the bondline thickness?", "what is the bondline?"]) assert.match(say(message).heading, /^Bondline thickness: /, message);
  const limit = say("at what load does the adhesive yield");
  assert.equal(limit.heading, "237.1 N/mm by hand");
  assert.deepEqual(limit.lines, ["The load at which the adhesive reaches its elastic limit in shear, at the inner end of the ledge of step 1.", NOT_THE_STRENGTH]);
  assert.equal(say("what is the elastic limit load").heading, limit.heading);
  assert.equal(say("how wide is the repair").heading, "125 mm across");
  assert.deepEqual(say("how deep is the cut").lines, ["4 plies cut 0.7315 mm deep; 4 plies are left under the patch.", "The laminate is 1.463 mm thick."]);
  assert.equal(say("how many steps are there").heading, "4 steps of 1 ply each");
  assert.equal(say("what is the patch layup").heading, "Patch [90/−45/0/45], deepest ply first");
  assert.equal(say("what is the patch layup", ON_TOP).heading, "Patch [0/45/−45/0/0/90], from the laminate upward");
  const forces = say("how much load does the patch carry");
  assert.equal(forces.heading, "The patch carries 53.04 of the 100 N/mm at the middle");
  assert.equal(forces.lines[0], "At the repair's middle the plies left under the patch carry the rest.");
  assert.equal(forces.lines[1], "By hand, at the inner end of each step: cover overlap 8.649, ledge of step 1 24.69, ledge of step 2 47.56, ledge of step 3 52.24, floor 53.04 N/mm.");
  assert.equal(say("how much load does the patch carry", ON_TOP).heading, "The patch carries 100 of the 100 N/mm at the hole");
  assert.equal(say("how much load does the patch carry", ON_TOP).lines[0], "At the edge of the hole the laminate ends, so the patch carries all of it.");
});

test("a value the repair states is read back as stated, with its unit and its step", () => {
  assert.deepEqual([say("what is the bondline thickness").heading, say("what is the bondline thickness").panel], ["Bondline thickness: 0.1 mm", "repair-adhesive"]);
  assert.equal(say("what is the step length").heading, "Step length: 12.5 mm");
  assert.equal(say("what is the adhesive's shear strength").heading, "Shear strength: 30 MPa");
  assert.equal(say("what is the load").heading, "Load per unit width: 100 N/mm");
  assert.equal(say("what is the peel strength").heading, "Peel strength: 40 MPa");
  assert.equal(say("what is the peel strength", { ...HAND, repair: withValue(EXAMPLE_REPAIR, "adhesive.peel_strength", undefined) }).heading, "Peel strength: not stated");
  // the bond's two fracture energies (ADR-0140), by the names an engineer gives them
  assert.deepEqual([say("what is the fracture energy in peel").heading, say("what is the fracture energy in peel").panel], ["Fracture energy, peel: 0.5 N/mm", "repair-adhesive"]);
  assert.equal(say("what is the shear fracture energy").heading, "Fracture energy, shear: 2 N/mm");
  assert.equal(say("what is the mode II toughness").heading, "Fracture energy, shear: 2 N/mm");
  assert.equal(say("what GIc does it use").heading, "Fracture energy, peel: 0.5 N/mm");
});

test("what only the solved slice holds is answered from it, and asked for when it is not solved", () => {
  const none = say("what is the peel stress");
  assert.deepEqual([none.kind, none.heading, none.lines[0], none.offer], ["none", "The hand calculation has no peel stress", "Solve the slice to get it: a few seconds.", "solve"]);
  assert.equal(say("what is the peel stress", { ...HAND, sliceStale: true }).lines[0], "The slice was solved for the repair as it was: solve it again for the repair as it stands.");
  const needs = say("what is the peel stress", { ...HAND, needs: [{ path: "adhesive.poisson", words: "the adhesive's Poisson's ratio" }] });
  assert.deepEqual([needs.lines[0], needs.offer], ["The solve of the slice still needs the adhesive's Poisson's ratio.", undefined]);
  const peel = say("what is the peel stress", SOLVED);
  assert.equal(peel.heading, "4.164 MPa in the solved slice");
  assert.deepEqual(peel.lines, ["The largest peel stress, 62.45 mm from the middle (the adhesive under the cover plies).", "It reaches the peel strength at 960.7 N/mm.", "The hand calculation has no peel stress.", NO_FACTOR]);
  assert.equal(say("where is the peel stress highest", SOLVED).heading, peel.heading);
  assert.equal(say("which ply fails first", SOLVED).heading, "Laminate ply 6 (−45°) at 460.3 N/mm");
  const first = say("what fails first", SOLVED);
  assert.equal(first.heading, "The adhesive's elastic limit in shear, at 259.8 N/mm");
  assert.deepEqual(first.lines, ["In the solved slice, as the load grows, the adhesive reaches its elastic limit in shear first.", NOT_THE_STRENGTH]);
  assert.equal(say("what fails first").heading, "By hand, only the adhesive's shear is worked");
  assert.equal(say("what is the largest shear?", SOLVED).lines[1], "Solved as a slice: 11.55 MPa, 37.29 mm from the middle (the adhesive on the ledge of step 2).");
  assert.equal(say("what is the elastic limit load", SOLVED).lines[1], "Solved as a slice: 259.8 N/mm.");
});

test("when the bond lets go is answered from the bond followed, never as a strength, and offered or asked for when it is not followed (ADR-0140)", () => {
  for (const message of ["when does the bond let go?", "at what load does the patch come off", "when does the adhesive fail", "what is the debond load", "bond failure load",
    "progressive failure load?", "whne does the patch debond", "does the bond break", "what is the bond's strength"]) {
    const ask = readRepairAsk(message);
    assert.deepEqual([ask.route, ask.route === "repair-result" ? ask.topic : null], ["repair-result", "bond"], message);
  }
  const fell = say("when does the bond let go?", FOLLOWED);
  assert.deepEqual([fell.kind, fell.heading, fell.panel], ["result", "The bond lets go at 1,321 N/mm in this model", "repair-solve"]);
  assert.deepEqual(fell.lines, [
    "The bond first softens at 209 N/mm, 37.35 mm from the middle (the adhesive on the ledge of step 2): the shear stress there is 30 MPa, with the bond pressed together by 12.17 MPa." + BOND_ONSET_UNSETTLED,
    "At that load 18.48 mm of the bond's 62.1 mm is softening and none has parted.",
    "Before that load, in the solved slice, laminate ply 6 (−45°) reaches a strength at 460.3 N/mm: from there the plies' damage, which this run leaves out, would change the answer.",
    LET_GO_IS_NOT_THE_STRENGTH,
  ]);
  assert.equal(say("when does the bond let go?", { ...FOLLOWED, slice: null }).lines.length, 3); // no solved slice, so nothing is said of the plies
  assert.doesNotMatch([fell.heading, ...fell.lines].join(" ").replace(LET_GO_IS_NOT_THE_STRENGTH, ""), /strength of the repair|fails at|failure load|margin|passes|carries/i);
  // where or when it starts leads with the start
  const starts = say("where does the bond soften first", FOLLOWED);
  assert.equal(starts.heading, "Bond first softens at 209 N/mm, 37.35 mm from the middle");
  assert.deepEqual(starts.lines, ["In the adhesive on the ledge of step 2: the shear stress there is 30 MPa, with the bond pressed together by 12.17 MPa.",
    `The bond lets go at 1,321 N/mm in this model. ${LET_GO_IS_NOT_THE_STRENGTH}`]);
  assert.equal(say("when does damage start in the adhesive", FOLLOWED).heading, starts.heading);
  // not followed yet: offered where it can be, what it needs where it cannot, and nothing offered where the service follows no bonds
  const offer = say("when does the bond let go?", CAN_FOLLOW);
  assert.deepEqual([offer.kind, offer.heading, offer.lines[0], offer.offer], ["none", "The bond is not followed yet", "Follow the bond to get it: about ten seconds.", "bond"]);
  assert.equal(say("when does the bond let go?", { ...CAN_FOLLOW, bondStale: true }).lines[0], "The bond was followed for the repair as it was: follow it again for the repair as it stands.");
  const needs = say("when does the bond let go?", { ...HAND, bondNeeds: [{ path: "adhesive.peel_energy", words: "the bond's fracture energy in peel" }] });
  assert.deepEqual([needs.lines[0], needs.offer, needs.panel], ["To follow it until it lets go, the repair still needs the bond's fracture energy in peel.", undefined, "repair-adhesive"]);
  assert.deepEqual([say("when does the bond let go?").offer, say("when does the bond let go?").kind], [undefined, "none"]);
  // a run that ended before the load fell names no load at which the bond lets go
  const held = say("when does the bond let go?", { ...FOLLOWED, bond: { ...BOND.report, let_go: null, ended: "steps" } });
  assert.equal(held.heading, "No load at which the bond lets go was found");
  assert.match(held.lines.join(" "), /The run reached its limit of steps before the load fell\. The largest load reached is 1,321 N\/mm\./);
  // the stresses of the slice keep their own answers
  assert.equal(say("what is the peel stress", FOLLOWED).heading, "4.164 MPa in the solved slice");
  assert.equal(say("which ply fails first", FOLLOWED).heading, "Laminate ply 6 (−45°) at 460.3 N/mm");
  // why it lets go is the pages', with the repair's own loads beside them
  const why = readRepairAsk("why does the bond let go before it has all parted?");
  assert.deepEqual([why.route, why.route === "repair-reference" ? why.topic : null], ["repair-reference", "bond"]);
  assert.deepEqual(repairAnswer(why, FOLLOWED).lines, ["Here: the bond first softens at 209 N/mm and lets go at 1,321 N/mm in this model.", NO_FACTOR]);
});

test("the bond is followed on a command, when the repair states what that needs (ADR-0140)", () => {
  for (const message of ["follow the bond", "follow the bond until it lets go", "run the bond to failure", "run a progressive failure analysis", "progressive failure", "take the bond to failure"]) {
    assert.deepEqual(readAs(message), { route: "repair-command", command: "bond" }, message);
  }
  const started = say("follow the bond", CAN_FOLLOW);
  assert.deepEqual([started.kind, started.heading, started.panel], ["bond", "Following the bond until it lets go", "repair-solve"]);
  const needs = say("follow the bond", { ...HAND, bondNeeds: [{ path: "parent.nu23", words: "the laminate ply's constants through the thickness" }] });
  assert.deepEqual([needs.kind, needs.heading, needs.panel], ["none", "The bond cannot be followed yet", "repair-solve"]);
  assert.equal(say("follow the bond").heading, "The bond cannot be followed here");
  // the slice is still solved by its own command, and a change of the bondline is still a change
  assert.deepEqual(readAs("solve the slice"), { route: "repair-command", command: "solve" });
  assert.equal(readRepairAsk("make the bondline 0.2 mm").route, "repair-change");
});

test("the bond is set against the plies with the earlier named first, a fragment asks where, and a fracture energy is never read as the load (ADR-0140)", () => {
  // "does the bond fail before the plies?" opens with No where a ply of the solved slice comes first (criterion 1)
  assert.deepEqual(readAs("does the bond fail before the plies?"), { route: "repair-result", topic: "bond", plies: "yes-no" });
  assert.deepEqual(readAs("which fails first, the bond or the plies"), { route: "repair-result", topic: "bond", plies: "which" });
  const no = say("does the bond fail before the plies?", FOLLOWED);
  assert.equal(no.heading, "No: a ply reaches a strength first, at 460.3 N/mm");
  assert.match(no.lines[0], /^Laminate ply 6 \(−45°\), in the solved slice\. The bond lets go later in this model, at 1,321 N\/mm, with every ply kept elastic\.$/);
  assert.equal(no.lines[1], "The bond first softens at 209 N/mm and goes on carrying load while it softens.");
  assert.equal(say("which fails first, the bond or the plies", FOLLOWED).heading, "A ply reaches a strength first, at 460.3 N/mm");
  // a bond that lets go below the first ply's load says Yes, and still not as a strength
  const weak = { ...BOND.report, let_go: { ...BOND.report.let_go!, load: 400 } };
  const yes = say("does the bond fail before the plies?", { ...FOLLOWED, bond: weak });
  assert.equal(yes.heading, "Yes: the bond lets go first in this model, at 400 N/mm");
  assert.match(yes.lines.join(" "), /reaches a strength at 460\.3 N\/mm.*Not the repair's strength/);
  // without the slice there is nothing to set it against, and the solve is offered
  const alone = say("does the bond fail before the plies?", { ...FOLLOWED, slice: null });
  assert.deepEqual([alone.kind, alone.offer], ["none", "solve"]);
  assert.match(alone.heading, /^The bond lets go at 1,321 N\/mm in this model; the plies' loads are not worked here$/);
  // "and where?" after a question of the bond is where it first softens
  const asked = readRepairAsk("when does the bond let go?");
  assert.deepEqual(readAs("and where?", "flush", asked), { route: "repair-result", topic: "bond", onset: true });
  assert.equal(readRepairAsk("and where?", "flush").route, "repair-reference");
  // more of the words a user has for it
  for (const message of ["how much of the bond has failed", "has the adhesive failed", "will the adhesive fail"]) assert.equal((readRepairAsk(message) as { topic?: string }).topic, "bond", message);
  assert.deepEqual(readAs("what is the damage initiation load"), { route: "repair-result", topic: "bond", onset: true });
  // a fracture energy is written in the load's unit: the chat changes neither energy and never reads one as the load
  for (const message of ["set the peel fracture energy to 0.3 N/mm", "make GIIc 3", "change the shear toughness to 2.5 N/mm"]) {
    const read = readRepairAsk(message);
    assert.equal(read.route, "repair-change", message);
    const refused = repairAnswer(read, HAND);
    assert.deepEqual([refused.kind, refused.heading, refused.panel], ["refused", "Not a change the chat makes", "repair-adhesive"], message);
  }
  assert.deepEqual((readRepairAsk("set the load to 0.3 N/mm") as { change: unknown }).change, { action: "set", quantity: "load", value: 0.3, unit: "N/mm" });
});

test("a question that asks for a verdict is told the page gives none, with what it does give", () => {
  for (const message of ["is it strong enough?", "what is the strength of the repair", "does it pass", "will it hold", "what is the margin", "is the repair safe", "what is the failure load", "does it restore the strength?"]) {
    const said = say(message, SOLVED);
    assert.equal(said.kind, "verdict", message);
    assert.equal(said.heading, "This page gives no strength or verdict", message);
    assert.equal(said.lines[0], "By hand, the adhesive reaches its elastic limit in shear at 237.1 N/mm; the load stated is 100 N/mm.");
    assert.equal(said.lines[1], "In the solved slice, the adhesive reaches its elastic limit in shear first, at 259.8 N/mm.");
    assert.match(said.lines[2], /^Neither is a failure load/);
  }
  // with the bond followed, the load at which it lets go is given too, and still no verdict (ADR-0140)
  const followed = say("is it strong enough?", FOLLOWED);
  assert.deepEqual([followed.kind, followed.heading], ["verdict", "This page gives no strength or verdict"]);
  assert.deepEqual(followed.lines.slice(2), ["With the bond followed, it lets go at 1,321 N/mm in this model.",
    "None of these is the repair's strength: the plies are not checked for damage, and what the analysis leaves out is listed under the results.", NO_FACTOR]);
  // with a load named in the repair's unit, the page compares it with the engine's limit load: still not a verdict
  assert.equal(say("can it carry 200 N/mm?").lines[0], "By hand, the adhesive is still elastic at 200 N/mm: it reaches that limit at 237.1 N/mm.");
  assert.equal(say("will it fail at 300 N/mm").lines[0], "By hand, the adhesive is past its elastic limit at 300 N/mm: it reaches that limit at 237.1 N/mm.");
  assert.equal(say("can it carry 1500 lb/in?").lines[0], "By hand, the adhesive is past its elastic limit at 262.7 N/mm: it reaches that limit at 237.1 N/mm.", "a load per width is compared in the repair's own unit (amendment 16)");
  assert.equal(say("is it strong enough?").offer, "solve");
  // a yes or no about the elastic limit opens with it
  assert.equal(say("is the adhesive still elastic at 200 N/mm?").heading, "Yes, by hand: still elastic at 200 N/mm");
  assert.equal(say("is the adhesive still elastic at 200 N/mm?").lines[0], "The adhesive reaches its elastic limit in shear at 237.1 N/mm, at the inner end of the ledge of step 1.");
  assert.equal(say("does it stay elastic at 250 N/mm").heading, "No, by hand: past its elastic limit at 250 N/mm");
  assert.equal(say("is the adhesive still elastic?").heading, "Yes, by hand: still elastic at 100 N/mm");
  assert.equal(say("is the adhesive still elastic at 1500 lb/in").heading, "No, by hand: past its elastic limit at 262.7 N/mm");
});

test("a question of why, how or what a thing is goes to the reference pages, beside the repair's own number", () => {
  const why = say("why does the shear peak at the ends of a step?");
  assert.deepEqual([why.kind, why.lines], ["reference", ["Here: 12.65 MPa by hand, at the inner end of the ledge of step 1."]]);
  assert.deepEqual(say("why is it not the strength").lines, ["Here: the adhesive reaches its elastic limit at 237.1 N/mm by hand.", NO_FACTOR]);
  assert.deepEqual(say("what is peel stress?", SOLVED).lines, ["Here: 4.164 MPa in the solved slice (the adhesive under the cover plies)."]);
  for (const message of ["what is peel stress?", "what are cover plies for", "what does the pick mean", "explain shear lag", "should I add a step?",
    "how does the bondline thickness change the shear", "what is the difference between a flush and an external patch", "is there a rule for step length?"]) {
    assert.equal(readRepairAsk(message).route, "repair-reference", message);
  }
  assert.equal(readRepairAsk("what is the peel stress").route, "repair-result", "with its article it asks for this repair's value");
});

const GAVE = "What gives is not settled by this run: at that load 15.12 mm of the bond is past its strength and still carrying, none has parted, and the plies are cracked with no fibres broken through. The slice comes apart before 1,164 N/mm, and the run does not say which lets go first.";

test("the load the repair carries is answered from the run with the plies damaging, with the load it does not carry, never as a strength (ADR-0141)", () => {
  // asked as a load, however it is named: the largest, the maximum, the ultimate, the failure load, how much it takes
  const asks = ["what is the largest load it carries", "whats teh max load", "ultimate load?", "what is the failure load", "how much load can the repair take",
    "how much can it carry", "what load does it carry before it fails", "load capacity", "when does the repair fail"];
  for (const message of asks) assert.deepEqual(readAs(message), { route: "repair-result", topic: "carries" }, message);
  const carries = say("what is the largest load it carries", CARRIED);
  assert.deepEqual([carries.kind, carries.heading, carries.panel, carries.offer], ["result", "This mesh gives 1,159 N/mm in this model", "repair-solve", undefined]);
  assert.deepEqual(carries.lines, ["It holds 1,159 N/mm and does not hold 1,164 N/mm.", "The first softening is at 208 N/mm: the bond." + BOND_ONSET_UNSETTLED,
    GAVE, UNSETTLED, CARRIES_IS_NOT_THE_STRENGTH]);
  assert.deepEqual(carries.data, { held: PLIES.load.held, not_held: PLIES.load.not_held, onset: PLIES.onset.load });
  // with a second run on a finer mesh, how far the load moved is said
  assert.ok(say("max load", { ...CARRIED, pliesFiner: PLIES_FINER }).lines.includes("On a mesh a fifth finer (7,458 elements against 6,322) that mesh gives 1,162 N/mm: the load moves 0.31 % between the two meshes."));
  // settled on three meshes (ADR-0141 amendment 7): the loads on the three and how far the load may still move, after the finer mesh's
  assert.ok(say("max load", { ...CARRIED, pliesFiner: PLIES_FINER, pliesSettle: PLIES_SETTLE }).lines.includes("On a mesh a fifth finer (7,458 elements against 6,322) that mesh gives 1,162 N/mm: the load moves 0.31 % between the two meshes. On three meshes (6,322, 7,458 and 9,008 elements) the load held is 1,159, 1,162 and 1,184 N/mm: the meshes do not close one way, so how far the load may still move is not known from them."));
  // a run whose time came first gives a floor, said as one
  const floor = say("what is the largest load", { ...CARRIED, plies: { ...PLIES, load: { ...PLIES.load, not_held: null, spread: null }, ended: "time" } });
  assert.equal(floor.heading, "This mesh gives at least 1,159 N/mm in this model");
  assert.match(floor.lines[0], /^The run reached the time it is given before it found a load the slice cannot hold/);
  // not carried yet: the offer to start it; under way: what it is doing; changed since: said; what it still needs: named, with its step
  const offer = say("what is the largest load it carries", CAN_CARRY);
  assert.deepEqual([offer.kind, offer.heading, offer.lines, offer.offer], ["none", "The repair is not carried to that load yet", ["Carry the repair until it cannot hold the load to get it: a few minutes."], "plies"]);
  const running = say("what is the maximum load", { ...CAN_CARRY, pliesRunning: "Carrying the repair: raising the load…" });
  assert.deepEqual([running.heading, running.lines, running.offer], ["The repair is being carried now", ["Carrying the repair: raising the load…", "Ask again when it is done: the Solve step shows it."], undefined]);
  assert.deepEqual(say("max load", { ...CAN_CARRY, pliesStale: true }).lines, ["It was carried as it was: carry it again for the repair as it stands."]);
  const needs = say("what load does it carry before it fails", { ...ON_TOP, pliesNeeds: EXTERNAL.ply_needs });
  assert.deepEqual([needs.heading, needs.lines, needs.panel, needs.offer],
    ["The repair is not carried to that load yet", ["To carry the repair until it cannot hold the load, it still needs the laminate ply's four fracture energies."], "repair-laminate", undefined]);
  assert.equal(say("max load", { ...CAN_CARRY, pliesNeeds: [{ path: "patch.F1t", words: "the patch ply's strengths" }] }).panel, "repair-patch");
  assert.equal(say("max load", { ...CAN_CARRY, pliesNeeds: [{ path: "adhesive.peel_energy", words: "the bond's fracture energy in peel" }] }).panel, "repair-adhesive");
  // where the analysis service makes no such run, the question is one of a verdict, as before
  assert.equal(say("what is the largest load it carries").heading, "This page gives no strength or verdict");
  // other loads keep their own answers: the adhesive's elastic limit, the bond's, the force in the patch, a sweep's pick, a load to set
  assert.equal(say("what is the elastic limit load", CARRIED).heading, "237.1 N/mm by hand");
  assert.equal(say("what load does the bond let go at", CARRIED).heading, "The bond lets go at 1,321 N/mm in this model");
  assert.equal(say("what is the bond failure load", CARRIED).heading, "The bond lets go at 1,321 N/mm in this model");
  assert.equal(say("how much does the patch carry", CARRIED).heading, "The patch carries 53.04 of the 100 N/mm at the middle");
  assert.deepEqual(readAs("largest load that stays elastic"), { route: "repair-result", topic: "elastic" });
  assert.equal(readRepairAsk("can it carry 200 N/mm?").route === "repair-result" && (readRepairAsk("can it carry 200 N/mm?") as { topic: string }).topic, "verdict");
  assert.equal(readRepairAsk("set the load to 300 N/mm").route, "repair-change");
});

test("what had failed at that load is the run's own counts, a yes or no opens with it, and the bond is set against the plies by them (ADR-0141)", () => {
  const failed = say("what had failed by then", CARRIED);
  assert.equal(failed.heading, "At 1,159 N/mm plies have cracked and the bond is softening");
  assert.deepEqual(failed.lines, [
    "15.12 mm of the bond's 62.1 mm is past its strength and still carrying, and none has parted.",
    "13 of the 6,322 elements of ply are broken across the fibres, 0 of them through; the worst is in patch ply 4 (45°), 37.41 mm from the middle.",
    "4,556 of the 6,322 elements of ply are cracked along the fibres, 39 of them through; the worst is in laminate ply 4 (90°), 13.69 mm from the middle.",
    GAVE,
    `This mesh gives 1,159 N/mm in this model. ${CARRIES_IS_NOT_THE_STRENGTH}`,
  ]);
  for (const message of ["which plies crack", "what gives", "where is the matrix cracking", "what breaks in the plies"]) assert.equal(say(message, CARRIED).heading, failed.heading, message);
  assert.deepEqual(readAs("do the fibres break"), { route: "repair-result", topic: "carries", failed: true, crack: "fibre" });
  assert.equal(say("do the fibers break", CARRIED).heading, "Yes: fibres are broken in 13 elements at 1,159 N/mm");
  assert.equal(say("does the matrix crack?", CARRIED).heading, "Yes: the matrix is cracked in 4,556 elements at 1,159 N/mm");
  const whole = { ...CARRIED, plies: { ...PLIES, at_held: { ...PLIES.at_held, plies: PLIES.at_held.plies.filter((row) => row.crack === "matrix") } } };
  assert.equal(say("do the fibres break", whole).heading, "No: no fibres are broken at 1,159 N/mm");
  const nothing = { ...CARRIED, plies: { ...PLIES, at_held: { ...PLIES.at_held, bond: { ...PLIES.at_held.bond, softening: 0 }, plies: [] } } };
  assert.equal(say("what had failed", nothing).heading, "Nothing had failed at 1,159 N/mm, the largest load held");
  const softening = { ...CARRIED, plies: { ...PLIES, at_held: { ...PLIES.at_held, plies: [] } } };
  assert.equal(say("what had failed", softening).heading, "At 1,159 N/mm the bond is softening and nothing has parted");
  const both = { ...CARRIED, plies: { ...PLIES, at_held: { ...PLIES.at_held, bond: { ...PLIES.at_held.bond, parted: 3 } } } };
  assert.equal(say("what had failed", both).heading, "At 1,159 N/mm the bond and the plies have begun to fail");
  assert.equal(say("does the bond fail before the plies", both).heading, "The bond and the plies have both begun to fail");
  // the bond against the plies: the carried run answers it, whether or not the bond alone was followed
  const before = say("does the bond fail before the plies", CARRIED);
  assert.equal(before.heading, "This run does not settle which gives first");
  assert.equal(before.lines[0], GAVE);
  assert.equal(before.lines[1], "This mesh gives 1,159 N/mm in this model. It holds 1,159 N/mm and does not hold 1,164 N/mm.");
  assert.deepEqual(before.lines.slice(-2), [UNSETTLED, CARRIES_IS_NOT_THE_STRENGTH]);
  assert.equal(say("what fails first, the bond or the plies", { ...CARRIED, bond: null }).heading, before.heading);
  const broken = { ...CARRIED, bond: null, plies: { ...PLIES, at_held: { ...PLIES.at_held, plies: PLIES.at_held.plies.map((row) => ({ ...row, through: 5 })) } } };
  assert.equal(say("does the bond fail before the plies", broken).heading, "No: the plies give first in this model; no bond has parted");
  assert.equal(say("what fails first, the bond or the plies", broken).heading, "The plies give first in this model; no bond has parted");
  assert.equal(say("what had failed", broken).heading, "At 1,159 N/mm plies have cracked and no bond has parted");
  // a ply that only yields in shear has not failed: no crack, no broken fibre, and it does not give first
  const yields = { ...CARRIED, bond: null, plies: { ...PLIES, at_held: { ...PLIES.at_held, plies: [{ ...PLIES.at_held.plies[0], crack: "shear_yield" as const }] } } };
  assert.equal(say("do the fibres break", yields).heading, "No: no fibres are broken at 1,159 N/mm");
  assert.equal(say("what had failed", yields).heading, "At 1,159 N/mm the bond is softening and nothing has parted");
  const parted = { ...CARRIED, plies: { ...PLIES, at_held: { ...PLIES.at_held, bond: { ...PLIES.at_held.bond, parted: 3 }, plies: [] } } };
  assert.equal(say("does the bond fail before the plies", parted).heading, "Yes: the bond gives first in this model; no ply has failed");
  // the verdict lists the carried load with the rest, and still gives none
  const verdict = say("is it strong enough", CARRIED);
  assert.equal(verdict.heading, "This page gives no strength or verdict");
  assert.ok(verdict.lines.includes(`With the plies damaging as well, this mesh gives 1,159 N/mm in this model and not 1,164 N/mm; a break had begun by then, so it may read high.`));
  assert.equal(verdict.lines.at(-2), "None of these is the repair's strength: plies parting from each other are not followed, and what the analysis leaves out is listed under the results.");
  assert.equal(verdict.data.carries, PLIES.load.held);
});

test("the repair is carried on a command, when it states what that needs, and one run at a time (ADR-0141)", () => {
  for (const message of ["carry it until it cannot hold the load", "carry the repair", "run the ply damage", "carry it again", "follow the damage in the plies", "load it until it cannot hold"]) {
    assert.deepEqual(readAs(message), { route: "repair-command", command: "plies" }, message);
  }
  const started = say("carry the repair", CAN_CARRY);
  assert.deepEqual([started.kind, started.heading, started.panel], ["plies", "Carrying the repair until it cannot hold the load", "repair-solve"]);
  assert.deepEqual(started.lines, ["A few minutes, nine at most; it goes on if you leave the page. Details and the Solve step show it when it is done."]);
  const already = say("carry the repair", { ...CAN_CARRY, pliesRunning: "Carrying the repair: building the model…" });
  assert.deepEqual([already.kind, already.heading], ["none", "The repair is being carried already"]);
  const needs = say("carry the repair until it cannot hold the load", { ...ON_TOP, pliesNeeds: EXTERNAL.ply_needs });
  assert.deepEqual([needs.kind, needs.heading, needs.panel], ["none", "The repair cannot be carried yet", "repair-laminate"]);
  assert.equal(say("carry the repair").heading, "The repair cannot be carried to that load here");
  // a question of it is not a command, and the bond's own run keeps its words
  assert.equal(readRepairAsk("how long does it take to carry the repair?").route === "repair-command", false);
  assert.deepEqual(readAs("follow the bond"), { route: "repair-command", command: "bond" });
});

test("a command is started or pointed to, and what cannot be read is said with examples", () => {
  for (const message of ["solve the slice", "solve it", "Solve", "run the finite element check", "please solve the slice"]) assert.deepEqual(readAs(message), { route: "repair-command", command: "solve" }, message);
  assert.equal(say("solve the slice").kind, "solve");
  assert.deepEqual([say("solve the slice", { ...HAND, needs: [{ path: "adhesive.poisson", words: "the adhesive's Poisson's ratio" }] }).kind], ["none"]);
  assert.deepEqual([say("open the report").offer, say("open the report").panel], ["report", "repair-report"]);
  assert.equal(say("download the step file").heading, "The STEP file is built in Report and shape");
  for (const message of ["undo", "undo that", "revert", "go back"]) assert.deepEqual(readAs(message), { route: "repair-command", command: "undo" }, message);
  for (const message of ["hello", "thanks", "asdf"]) {
    assert.equal(readRepairAsk(message).route, "repair-unread", message);
    assert.deepEqual(say(message).lines, [REPAIR_EXAMPLES]);
  }
  assert.equal(say("what is the largest shear?", { ...HAND, report: null }).heading, "The repair is being worked");
  const unloaded = { ...ANSWER.report, lap: { ...ANSWER.report.lap, load: undefined, answer: undefined } };
  assert.deepEqual([say("what is the largest shear?", { ...HAND, report: unloaded }).heading, say("is it strong enough", { ...HAND, report: unloaded }).panel], ["No load stated yet", "repair-loads"]);
});

test("every route is reached, and no answer names a tool or calls a number a strength", () => {
  const messages: Record<(typeof REPAIR_ROUTES)[number], string> = {
    "repair-change": "add a step", "repair-sweep": "sweep the step length", "repair-result": "what is the largest shear?", "repair-reference": "why does the shear peak?",
    "repair-command": "solve the slice", "repair-unread": "hello", "repair-plan": "add a step and solve the slice", "repair-suggest": "what should I change?", "repair-search": "find me a better repair",
  };
  // a planned request goes to the planner only where a model reads (ADR-0144, step 5); the rest read the same with or without one
  for (const route of REPAIR_ROUTES) assert.equal(routeRepairAsk(messages[route], "flush", undefined, true).route, route);
  const asked = ["what is the largest shear?", "what is the elastic limit load", "what is the peel stress", "what fails first", "which ply fails first", "how wide is the repair",
    "how much load does the patch carry", "is it strong enough?", "can it carry 200 N/mm?", "is the adhesive still elastic at 200 N/mm?", "add a step", "double the step length",
    "smallest repair", "sweep the load", "solve the slice", "open the report", "hello", "why is it not the strength", "what is the largest load it carries", "which plies crack",
    "does the bond fail before the plies", "carry the repair"];
  for (const held of [HAND, SOLVED, ON_TOP, CAN_CARRY, CARRIED]) {
    for (const message of asked) {
      const said = say(message, held);
      const text = [said.heading, ...said.lines].join("\n");
      assert.deepEqual(bannedIn(text), [], `${message}: ${text}`);
      assert.doesNotMatch(text.replace(NOT_THE_STRENGTH, "").replace(CARRIES_IS_NOT_THE_STRENGTH, "").replace(LET_GO_IS_NOT_THE_STRENGTH, "").replace(/None of these is the repair's strength/g, "").replace(/no strength|gives no strength or verdict|Not judged|peel strength|shear strength|no strength to bring back/g, ""),
        /\bthe repair's strength\b|\bstrength of the repair\b|\bmargin\b|\bwill (?:fail|hold)\b|\bis safe\b|\bpasses\b/, `${message}: ${text}`);
    }
  }
});

test("a preview's table sets the repair as it is beside the repair as changed, in the engine's numbers", () => {
  assert.equal(PREVIEW.words, "The step length goes from 12.5 mm to 12.7 mm (0.5 in as written).");
  assert.deepEqual(previewRows(PREVIEW), [
    { label: "Steps", before: "4 of 1 ply", after: "4 of 1 ply", better: null },
    { label: "Repair width (mm)", before: "125", after: "126.2", better: null },
    { label: "Load (N/mm)", before: "100", after: "100", better: null },
    { label: "Largest shear (MPa)", before: "12.65", after: "12.65", better: null },
    { label: "Elastic limit load (N/mm)", before: "237.1", after: "237.1", better: null },
  ]);
  // where the largest shear is stands under the table in a sentence: stays, or moves from one place to another
  assert.equal(previewPlace(PREVIEW), "The largest shear stays at the inner end of the ledge of step 1.");
  assert.equal(previewPlace({ ...PREVIEW, after: { ...PREVIEW.after, peak_shear: { ...PREVIEW.after.peak_shear!, name: "Ledge of step 2", end: "start" } } }),
    "The largest shear moves from the inner end of the ledge of step 1 to the outer end of the ledge of step 2.");
  assert.equal(previewPlace({ ...PREVIEW, after: { ...PREVIEW.after, peak_shear: null } }), null);
  // a change that moves a number is marked the better or the worse way: a thicker bondline lowers the shear
  assert.deepEqual(previewRows({ ...PREVIEW, after: { ...PREVIEW.after, peak_shear: { ...PREVIEW.after.peak_shear!, value: 10.27 }, elastic_limit_load: 292.1 } }).filter((r) => r.better !== null)
    .map((r) => [r.after, r.better]), [["10.27", true], ["292.1", true]]);
  assert.equal(STEP.words, "Five steps in place of four: the cut goes five plies deep, and three plies of the laminate's eight are left under the patch; the patch takes the angles of the plies removed.");
  const rows = previewRows(STEP);
  assert.deepEqual(rows.slice(0, 2), [{ label: "Steps", before: "4 of 1 ply", after: "5 of 1 ply", better: null }, { label: "Repair width (mm)", before: "125", after: "150", better: null }]);
  assert.deepEqual(bannedIn([PREVIEW.words, STEP.words, ...rows.flatMap((r) => [r.label, r.before, r.after])].join("\n")), []);
});

test("a sweep's heading is its pick, its table marks the pick and the repair as it stands, and its words are the engine's", () => {
  assert.equal(sweepHeading(SWEEP), "Step length 4 mm: still elastic at 230 N/mm");
  const table = sweepTable(SWEEP);
  assert.deepEqual(table.head, ["Step length (mm)", "Width (mm)", "Largest shear (MPa)", "Elastic limit load (N/mm)", "Elastic at 230 N/mm"]);
  assert.equal(table.rows.length, 24);
  assert.deepEqual(table.rows[0], { cells: ["3", "68", "13.22", "226.9", "No"], refused: null, pick: false, current: false, elastic: false });
  assert.deepEqual(table.rows[1], { cells: ["4", "74", "12.92", "232.2", "Yes"], refused: null, pick: true, current: false, elastic: true });
  assert.deepEqual(table.rows.filter((row) => row.current).map((row) => row.cells[0]), ["12.5"]);
  const last = table.rows[table.rows.length - 1];
  assert.ok(last.cells.length === 1 && last.cells[0] === "25" && last.refused?.startsWith("The repair is"));
  assert.equal(SWEEP.words[2], "The smallest of these whose adhesive is still elastic at 230 N/mm: a step length of 4 mm, the repair 74 mm across. Its adhesive reaches its elastic limit at 232.2 N/mm.");
  assert.deepEqual(SWEEP.cautions, ["Not the repair's strength: the adhesive yields before it fails, and the hand calculation has no peel stress.",
    "A short step that keeps the adhesive elastic in this model is not a rule for choosing a step length."]);
  assert.ok(SWEEP.check?.holds === true && SWEEP.check.words[2] === "That is at or above the 230 N/mm named: the slice holds the pick.");
  assert.deepEqual(bannedIn([...SWEEP.words, ...SWEEP.cautions, ...(SWEEP.check?.words ?? []), sweepHeading(SWEEP), ...table.head].join("\n")), []);
  // the pick is the hand calculation's: where its solved slice does not hold it, or is too close to say, the heading says so
  assert.equal(sweepHeading({ ...SWEEP, check: { state: "solved", holds: false, close: false, words: [] } }), "Step length 4 mm by hand; the slice says no");
  assert.equal(sweepHeading({ ...SWEEP, check: { state: "solved", holds: null, close: true, words: [] } }), "Step length 4 mm by hand; too close in the slice");
  assert.equal(sweepHeading({ ...SWEEP, check: { state: "failed", holds: null, words: [] } }), "Step length 4 mm: still elastic at 230 N/mm");
  assert.equal(sweepHeading({ ...SWEEP, pick: null, picked: null, target: 300 }), "None of these stays elastic at 300 N/mm");
  assert.equal(sweepHeading({ ...SWEEP, pick: null, picked: null, target: null }), "23 values of the step length worked by hand");
  const steps = { ...SWEEP, quantity: { name: "steps" as const, words: "the number of steps", unit: "" }, pick: 0, rows: [{ ...SWEEP.rows[1], value: 2, steps: 2, plies_per_step: 2 }] };
  assert.equal(sweepHeading(steps), "2 steps of 2 plies: still elastic at 230 N/mm");
  assert.deepEqual([sweepTable(steps).head[0], sweepTable(steps).rows[0].cells[0]], ["Steps", "2 of 2 plies"]);
});

test("where a repair fails first and in which ply is read from the run that carried it, the plies' stress is a ply's, and each is marked (ADR-0136 amendment)", () => {
  const first = say("where does the repair fail first and in which ply?", CARRIED);
  assert.equal(first.heading, "The bond softens first, at 208 N/mm", "the carried run's first softening, not the elastic slice's first ply");
  assert.ok(first.lines.some((l) => l.startsWith("The plies first crack between 274.8 and 316 N/mm")), "the loads the plies first crack between, from the run's levels");
  assert.ok(first.lines.some((l) => /laminate ply 6 \(−45°\) reach a strength first, at 460\.3 N\/mm/.test(l)), "the elastic slice's first ply beside it");
  assert.deepEqual(first.mark, { ply: { kind: "parent", ply: 4, r: PLIES.at_held.plies[1].worst.r }, words: "Worst crack at 1,159 N/mm: Laminate ply 4 (90°)" });
  // the elastic slice alone: its first ply, marked
  const slice = say("which ply fails first", SOLVED);
  assert.equal(slice.heading, "Laminate ply 6 (−45°) at 460.3 N/mm");
  assert.ok(slice.mark && "ply" in slice.mark && slice.mark.ply.ply === 6);
  const plies = say("whats the largest stress in the plies", SOLVED);
  assert.equal(plies.heading, "13.92 MPa tension across the fibres, laminate ply 6 (−45°)");
  assert.ok(!plies.lines.join(" ").includes("in the adhesive"));
  assert.ok(plies.mark && "ply" in plies.mark);
  assert.equal(say("whats the largest stress in the plies").kind, "none", "by hand the plies are not checked: the slice gives them");
  assert.deepEqual(say("where is the max stress and how big is it?", SOLVED).mark, { peak: "shear" });
  assert.deepEqual(say("what is the peel stress?", SOLVED).mark, { peak: "peel" });
});

test("grips, a gauge or a weave stated in a sentence go to the plan, and with no model nothing starts without them (ADR-0219)", () => {
  const gripped = "Grip the strip at its ends 200 mm apart, read the strain over a 40 mm gauge on the back face, and carry it until it cannot hold the load";
  assert.deepEqual(readAs(gripped), { route: "repair-unread", states: ["held", "gauge"] }, "the run never starts with the grips and the gauge dropped");
  assert.equal(asksRepairPlan(gripped), true);
  assert.deepEqual(readAs("read the strain over a 40 mm gauge on the front face"), { route: "repair-unread", states: ["gauge"] });
  assert.deepEqual(readAs("make the patch plies a woven fabric"), { route: "repair-unread", states: ["weave"] });
  assert.deepEqual(readAs("mount it in the test machine grips and put an extensometer on the back face"), { route: "repair-unread", states: ["held", "gauge"] });
  assert.equal(asksRepairPlan("make the step length 12 mm and grip it at its ends"), true, "a change with grips is one plan");
  // a question of them is asked, never planned; a command without them is as before
  for (const asked of ["what is a gauge length", "what strain does the gauge read?", "is the laminate woven?", "explain the grips"]) {
    assert.deepEqual(setupOf(asked), [], asked);
    assert.equal(asksRepairPlan(asked), false, asked);
  }
  assert.deepEqual(readAs("carry it until it cannot hold the load"), { route: "repair-command", command: "plies" });
  assert.deepEqual(setupOf("the gauge modulus"), [], "a gauge named with no length and nothing done to it states nothing");
  const said = repairAnswer(readRepairAsk(gripped), {} as RepairHeld);
  assert.equal(said.kind, "redirect");
  assert.equal(said.heading, "Grips and a gauge are set in the steps");
  assert.equal(said.panel, "repair-loads");
  assert.match(said.lines[0], /“How the panel is held” to “Gripped at its ends, free to bend”/);
  assert.equal(said.lines.at(-1), "Nothing was changed or started from this message.");
  const woven = repairAnswer(readRepairAsk("the patch is a plain weave fabric"), {} as RepairHeld);
  assert.equal(woven.heading, "A ply's weave is set in the steps");
  assert.equal(woven.panel, "repair-laminate");
});

test("whether the adhesive stays elastic is judged at the load the question names, a multiple of the load stated too (ADR-0136 amendment 5)", () => {
  // 100 N/mm stated, elastic to 237.1 N/mm
  for (const [text, said] of [["is it still elastic?", "Yes, by hand: still elastic at 100 N/mm"], ["is the adhesive elastic at three times the load?", "No, by hand: past its elastic limit at 300 N/mm"],
    ["is it still elastic at 1,200 N/mm?", "No, by hand: past its elastic limit at 1,200 N/mm"], ["is it still elastic at a load of 200?", "Yes, by hand: still elastic at 200 N/mm"],
    ["is it past its elastic limit at 200 N/mm?", "No, by hand: still elastic at 200 N/mm"], ["is it past its elastic limit at three times the load?", "Yes, by hand: past its elastic limit at 300 N/mm"],
    ["is it still elastic at 2 kN?", "The adhesive reaches its elastic limit at 237.1 N/mm by hand"]] as const) assert.equal(say(text).heading, said, text);
  assert.equal(say("does it hold at three times the load?").lines[0], "By hand, the adhesive is past its elastic limit at 300 N/mm: it reaches that limit at 237.1 N/mm.");
});

test("an answer worked with the library's typical values names them, their source and page, and says they are not for design (ADR-0240)", () => {
  const from_library = [{ of: "the adhesive", name: "Film A", citation: "A public report, 2002", page: 14, conditions: "Room temperature, dry", values: [{ is: "shear modulus", value: 0.12, unit: "Msi" }] }];
  const held: RepairHeld = { ...HAND, report: { ...ANSWER.report, from_library } }, line = "Worked with typical published values, not design values: Film A for the adhesive, shear modulus 0.12 Msi (A public report, 2002, p. 14).";
  assert.equal(say("What is the largest shear stress?", held).lines.at(-1), line);
  assert.ok(!say("What is the largest shear stress?").lines.some((l) => /typical/i.test(l)));
  assert.deepEqual(bannedIn(line), []);
});

test("what a repair carries under a push is never answered with the load it carries under a pull (ADR-0141 amendment 11)", () => {
  for (const question of ["What is the largest compressive load it can carry?", "How much compression can it carry before it fails?", "At what push does the bond let go?",
    "How much can it carry in compression?", "What compressive load makes it fail?"]) {
    const answer = say(question, CARRIED);
    assert.equal(answer.heading, "Not worked under a push", question);
    assert.ok(answer.lines[0].includes("under a pull alone"));
    for (const line of [answer.heading, ...answer.lines]) assert.deepEqual(bannedIn(line), [], line);
  }
  assert.notEqual(say("What is the largest load it can carry?", CARRIED).heading, "Not worked under a push");
  // a push past the elastic limit is past it, whatever its sign
  const limit = ANSWER.report.lap.answer!.elastic_limit_load!;
  const pushed: RepairHeld = { ...HAND, report: { ...ANSWER.report, lap: { ...ANSWER.report.lap, load: -5 * limit } } };
  assert.match(say("Is the adhesive still elastic?", pushed).heading, /^No, by hand: past its elastic limit at −/);
  assert.match(say("Is the repair strong enough at twice this load?", pushed).lines[0], /^By hand, the adhesive is past its elastic limit at −/);
  assert.match(elasticSentence(pushed.report!)!, /^The adhesive is past its elastic limit at −/);
  const light: RepairHeld = { ...HAND, report: { ...ANSWER.report, lap: { ...ANSWER.report.lap, load: -0.4 * limit } } };
  assert.match(say("Is the repair strong enough at twice this load?", light).lines[0], /^By hand, the adhesive is still elastic at −/);
  assert.match(elasticSentence(light.report!)!, /^The adhesive stays elastic at −/);
});

test("a load set in compression is previewed as a push, below zero, and never as a pull (VR-534)", () => {
  const set = (message: string, before?: RepairAsk) => { const ask = readRepairAsk(message, "flush", before); return ask.route === "repair-change" && ask.change?.action === "set" ? ask.change.value : null; };
  for (const message of ["Set the load to 150 N/mm in compression", "set a compressive load of 150 N/mm", "make the load a push of 150 N/mm", "push it with 150 N/mm", "set the load to -150 N/mm", "set the load to −150 N/mm", "load 150 N/mm in compression"]) assert.equal(set(message), -150, message);
  for (const message of ["Set the load to 150 N/mm", "set the load to 150 N/mm in tension", "The compressive strength is 1200 MPa. Set the load to 150 N/mm."]) assert.equal(set(message), 150, message);
  const both = readRepairAsk("set the load to 150 N/mm in compression, not in tension");
  assert.ok(both.route === "repair-change" && !both.change && both.asks && /pull or a push/.test(both.problem!));
  const push = readRepairAsk("set the load to 150 N/mm in compression");
  assert.equal(set("make it 200 N/mm", push), -200); // the change before it was a push
  assert.equal(set("set the load to 200 N/mm in tension", push), 200);
  assert.equal(set("make each step 15 mm in compression"), 15); // a size has no sense
});

test("a question of another repair than the one worked is never answered from this one (ADR-0136 amendment 13)", () => {
  for (const question of [
    "What is the largest shear stress if the overlap per step is 25 mm?", "What is the largest shear stress if each step is 6 mm?", "What is the largest shear stress with 8 steps?",
    "What is the elastic limit with a bondline of 0.3 mm?", "What is the largest shear stress if the bondline is twice as thick?", "What is the largest shear stress at 200 N/mm?",
    "What is the largest shear stress at twice the load?", "What is the peel stress at 200 N/mm?", "What is the elastic limit if the patch is T300/5208?",
    "What is the elastic limit with a paste adhesive?", "What is the elastic limit if the adhesive is EA 9394?", "What is the largest shear stress if the laminate is [0/90]2s?",
    "How much load can it carry if the damage is 50 mm across?", "What is the largest shear stress if the hole is twice as big?", "When does the bond let go if each step is 6 mm?",
    "How much load can it carry at 82 degrees C?", "What is the elastic limit if it is hot and wet?", "Which ply fails first if the patch is all zeros?",
    "Is the repair strong enough if the panel is 100 mm wide?", "What would the peak shear be with a 6 mm step?", "How much load can it carry with five steps?",
    "What is the elastic limit with 0.3 mm of adhesive?", "What is the peak shear stress if the load is doubled?", "Which ply fails first in a [0/90]2s laminate?",
    "What is the peel stress with a stiffer adhesive?", "What is the elastic limit if the adhesive modulus is 3 GPa?", "When does the bond let go with a shear strength of 40 MPa?",
    "What is the largest shear without the cover ply?", "What is the elastic limit if the laminate is glass?", "How much load can it carry with a 2 in hole?",
    "What is the largest shear stress in compression?", "What is the peel stress at 1 kN/m2?",
    "What is the elastic limit at minus fifty degrees?", "How much load does the patch carry at 250 N/mm?", "What is the largest shear stress after fatigue?",
    "Does it stay elastic if the bondline is thinner?", "What fails first with two plies per step?", "What is the elastic limit if the patch is steel?",
    "What is the peak shear if it is a patch bonded on top?", "What is the largest shear stress with the steps half as long?",     "Is it strong enough with one more step?", "What should I change if the hole is 60 mm?", "What is the elastic limit of a scarf repair?",
    "What is the peak shear if the panel is 50 mm wide?", "How much load can the repair carry if I use AS4/8552?", "What is the largest shear stress if the overlap is 20 mm?",
    "What is the elastic limit when the glue is Hysol EA 9309?", "Show me the working for a 0.25 mm bondline", "What is the largest shear with a 1 mm thick laminate?"]) {
    const said = say(question, CARRIED);
    assert.equal(said.kind, "other-case", question);
    assert.doesNotMatch([said.heading, ...said.lines].join(" "), /12\.65|11\.55|237\.1|4\.164|1,321|1,164|\b209\b|\b208\b/, question);
    assert.ok(!isCard(questionAnswered(question, "number", CARRIED).found), question);
  }
  assert.equal(say("What is the largest shear stress if each step is 6 mm?").heading, "This result is for a step length of 12.5 mm");
  assert.match(say("What is the largest shear stress if each step is 6 mm?").lines[1], /4 steps each 12\.5 mm.*bondline 0\.1 mm.*load 100 N\/mm/, "the repair it is for is said");
  assert.equal(say("What is the largest shear stress with 8 steps?").heading, "This result is for a step count of 4");
  // how a part of it gives is no other repair where the question is of its strength, and hides none named beside it
  assert.equal(say("Is the patch strong enough if its plies split?", CARRIED).kind, "verdict");
  assert.equal(say("Is the patch strong enough if its plies split and each step is 6 mm?", CARRIED).kind, "other-case");
  assert.equal(say("What is the elastic limit if its plies split?", CARRIED).kind, "other-case");
});

test("a question that names no other repair, or states this one's own values back, keeps its answer and says which repair it is for", () => {
  for (const [question, plainly] of [
    ["What is the largest shear stress with 4 steps?", "What is the largest shear stress?"], ["What is the elastic limit with a bondline of 0.1 mm?", "What is the elastic limit?"], ["What is the largest shear stress at 100 N/mm?", "What is the largest shear stress?"],
    ["What is the peel stress with 12.5 mm steps?", "What is the peel stress?"], ["Which ply fails first in the IM7/8552 laminate?", "Which ply fails first?"], ["What is the largest shear stress with the 25 mm hole?", "What is the largest shear stress?"],
    ["How much load can it carry with the 1 GPa adhesive modulus?", "How much load can it carry?"], ["What is the largest shear stress in the [45/0/-45/90]s laminate?", "What is the largest shear stress?"], ["What is the peak shear stress under 100 N/mm?", "What is the peak shear stress?"],
    ["What is the largest shear stress if each step is 0.4921 in?", "What is the largest shear stress?"]] as const) {
    assert.deepEqual([say(question, CARRIED).kind, say(question, CARRIED).heading], [say(plainly, CARRIED).kind, say(plainly, CARRIED).heading], question);
    assert.notEqual(say(question, CARRIED).kind, "other-case", question);
    assert.match(say(question, CARRIED).solvedFor ?? "", /^Solved for: a flush repair, deepest cut 25 mm, 4 steps each 12\.5 mm, .*load 100 N\/mm\.$/, question);
  }
  assert.match(say("does it stay elastic at 400 N/mm?").heading, /^No, by hand: .* at 400 N\/mm$/, "a load the answer is given at is no other case");
  const first = readRepairAsk("does it stay elastic with 8 steps?");
  assert.equal(repairAnswer(readRepairAsk("and at 400 N/mm?", "flush", first), HAND).kind, "other-case", "a fragment asks of the case the message before it named");
});

test("a plan's question of the repair its own steps left is answered, and one that names a case the steps left out is not (ADR-0136 amendment 13)", () => {
  assert.ok(isCard(questionAnswered("What is the largest shear stress after adding a step?", "number", HAND, "", true).found));
  assert.ok(!isCard(questionAnswered("What is the largest shear stress if each step is 6 mm?", "number", HAND, "", true).found));
});

test("a repair stated and asked about in one sentence is answered once it is the one worked, and not where one value differs (ADR-0136 amendment 13)", () => {
  const stated = (question: string, planned: boolean | "changed" = true) => questionAnswered(question, "number", CARRIED, "", planned).found, skin = "IM7/8552 skin [45/0/-45/90]s";
  for (const planned of [true, false]) for (const question of [
    `What is the largest shear stress in a flush repair with ${skin}, 25 mm damage, 4 steps of 12.5 mm, a 0.1 mm bondline, G = 1 GPa, at 100 N/mm?`,
    `What is the peak adhesive shear for a flush patch on a [45/0/-45/90]s skin, 25 mm hole, 4 steps, 12.5 mm a step, film 0.1 mm thick, G 1000 MPa, pulled at 100 N/mm?`,
    "What is the largest shear stress with 4 steps of 1 ply and 12.5 mm?", "What is the largest shear stress if the glue is 0.1 mm?"]) assert.ok(isCard(stated(question, planned)), `${planned}: ${question}`);
  assert.ok(isCard(stated("What is the largest shear stress with a 25 mm hole, 12.5 mm steps and a 0.1 mm bondline of 1 GPa?")), "a value the reader cannot place among this repair's own");
  for (const question of [
    `What is the largest shear stress in a flush repair with ${skin}, 25 mm damage, 4 steps of 12.5 mm, a 0.3 mm bondline, G = 1 GPa, at 100 N/mm?`,
    `What is the largest shear stress in a flush repair with ${skin}, 25 mm damage, 4 steps of 12.5 mm, a 0.1 mm bondline, G = 1 GPa, at twice the load?`,
    `What is the largest shear stress in a flush repair with ${skin}, 25 mm damage, 4 steps of 12.5 mm, a 0.1 mm bondline and a fracture energy of 3 kJ/m2?`,
    `What is the largest shear stress in a flush repair with ${skin}, 25 mm damage, 4 steps of 12.5 mm, a 0.1 mm bondline, at 82 °C?`,
    "What is the largest shear stress with 4 steps of 2 plies and 12.5 mm?", "What is the largest shear stress with 4 steps of 15 mm?", "What is the largest shear stress with a film of 0.3 mm?"]) {
    assert.ok(!isCard(stated(question)), question);
    assert.ok(!isCard(stated(question, false)), question);
  }
});

test("a change in words that a plan's own step made is no other case, and a question answered before is answered anew after a change (ADR-0136 amendment 13)", () => {
  const found = (question: string, planned: boolean | "changed" | "again") => isCard(questionAnswered(question, "number", CARRIED, "", planned).found);
  for (const question of ["What is the largest shear if the load is doubled?", "What is the largest shear stress with the bondline halved?", "What is the largest shear with one more step?", "What is the largest shear stress with 1.5 times the load?"]) {
    assert.ok(found(question, "changed"), question);
    assert.ok(!found(question, true), `a plan that only answers: ${question}`);
    assert.ok(!found(question, false), question);
  }
  for (const question of ["What is the largest shear stress if each step is 6 mm?", "What is the largest shear stress at 82 °C?", "What is the largest shear stress with a titanium patch?"]) assert.ok(!found(question, "changed"), `left out by the plan: ${question}`);
  assert.ok(found("What is the largest shear stress at 80 N/mm?", "again"), "the load just changed to 100 N/mm");
});

const refused = (question: string, held = CARRIED): boolean => {
  const found = say(question, held);
  return found.kind === "other-case" || (found.kind === "reference" && /^Nothing here|^The question names another case/.test(found.lines[0] ?? ""));
};

test("a load the answer is given at, a stress it is set beside and this repair's own values said back are no other case, whatever words stand round them (ADR-0136 amendment 13)", () => {
  for (const question of [
    "Does it stay elastic under a load of 180 N/mm?", "Is it still elastic when loaded to 220 N/mm?", "Is the glue still elastic when we pull it up to 180 N/mm?",
    "Would it stay elastic if somebody raised the load to 150 N/mm?", "Will it stay elastic at a design load of 150 N/mm?", "Is it elastic at 1.8 times the stated load?",
    "Is it safe at double the load?", "Is it safe with a factor of safety of 1.5?", "Does it hold with a safety factor of 2?", "Will the joint hold once the load reaches 230 N/mm?",
    "Can it take a pull of 200 N/mm?", "Does it stay elastic when pulled with 1000 lb/in?", "Will it hold a load of 90 N/mm?", "What fails first when I increase the load?",
    "Which ply cracks first as the load increases?", "When does the bond let go if I load it gradually?", "How much load can it carry if I pull it until failure?",
    "At what load does the bond start to soften if the load is raised?", "Is the peak shear stress lower than 35 MPa?", "Does the shear stress exceed 25 MPa?",
    "Is the peel stress anywhere close to its 40 MPa strength?", "Is the shear stress past the 30 MPa shear strength?", "How far is the largest shear stress from 30 MPa?",
    "Is the peel stress less than half the shear stress?", "Does the largest shear stay within the adhesive's strength of 30 MPa?", "How near is the peel stress to 40 MPa?",
    "Is the shear stress well below 4 ksi?", "What is the elastic limit with an adhesive modulus of 1 GPa?", "What is the largest shear stress with a bondline of 0.1 mm?",
    "What is the peel stress with a 0.1 mm thick bondline?", "What is the largest shear stress with a cover ply?", "What is the elastic limit with an IM7/8552 laminate?",
    "What is the largest shear stress with an overlap of 12.5 mm?", "What is the peel stress with a 25 mm hole?", "What is the largest shear stress for this repair, with a chart?",
    "Show me the peel stress with a graph", "What is the elastic limit if the steps are 12.5 mm each?", "What is the largest shear stress if the hole is 25 mm wide?",
    "What is the largest shear stress with a load of 100 N/mm?", "What is the peel stress when I pull it with 100 N/mm?", "What is the largest shear stress at the stated load?",
    "What is the largest shear stress with four steps of 12.5 mm?", "What is the elastic limit with a shear strength of 30 MPa?", "What is the largest shear stress with a [90/-45/0/45] patch?",
    "What is the elastic limit with 4 plies removed?", "What is the largest shear stress in the glue, with a short summary?", "If nothing is changed, what is the elastic limit?",
    "Is it elastic without any change?", "Does the bond let go before 500 N/mm?", "What is the peel stress near the hole?", "Where is the shear highest?", "What is the largest shear stress in ksi?",
    "How much does the patch carry?", "Is it strong enough?",
  ]) assert.ok(!refused(question), question);
  assert.match(say("Does it stay elastic with a load of 200 N/mm?").heading, /^Yes, by hand: still elastic at 200 N\/mm$/);
  assert.match(say("Is it elastic at 3 times the stated load?").heading, /^No, by hand: .* at 300 N\/mm$/);
  const higher = say("Does it stay elastic if the applied load is 1.5 times higher?"); // a multiple the reader of the load leaves is not answered at the load stated: the page asks for it (amendment 15)
  assert.ok(higher.kind === "other-case" || (!/^(?:Yes|No)\b/.test(higher.heading) && higher.lines.some((line) => line.includes("“1.5 times” is not read as a load"))), higher.heading);
  assert.doesNotMatch(say("What had failed at 800 N/mm?").heading, /at 100 N\/mm/); // judged at the load named, from the runs the page holds
});

test("and another case beside that load, stress or value is still another case (ADR-0136 amendment 13)", () => {
  for (const question of [
    "Does it stay elastic at 200 N/mm with a thicker bondline?", "Does it stay elastic at 200 N/mm if the steps are 8 mm?", "Does it stay elastic with a load of 200 N/mm and a 0.3 mm bondline?",
    "Is it safe if I load it to 200 N/mm at 82 °C?", "Is it safe if I load it to 150 N/mm with a tapered patch?", "Will it hold 200 N/mm if one step is missing?",
    "Will it hold if I load it sideways?", "Does it stay elastic when the load is doubled and the overlap is 6 mm?", "Is the shear stress under 30 MPa with 8 steps?",
    "Is the shear stress under 30 MPa if the load is doubled?", "Is the peel stress below 40 MPa at 300 N/mm?", "Is the shear below 30 MPa with a 2 GPa adhesive?",
    "Is the peel stress under 40 MPa with a glass patch?", "What is the largest shear under 50 MPa of pressure?", "What is the largest shear stress with a 2000 MPa adhesive?",
    "What is the largest shear stress with an adhesive of 700 MPa?", "What is the elastic limit with a strength of 45 MPa?", "What is the elastic limit with a 45 MPa adhesive strength?",
    "What is the elastic limit with half the adhesive strength?", "What is the elastic limit with a shear strength of 20 MPa?", "What is the largest shear with a [0/90]2s laminate?",
    "What is the largest shear with a 45/0/45/0 patch?", "What is the largest shear with a T300/5208 patch?", "What is the largest shear with a step of 8 mm?",
    "What is the largest shear if the laminate has 4 plies?", "What is the elastic limit with 6 plies removed?", "What is the largest shear with two cover plies?",
    "What is the largest shear without a cover ply?", "What is the largest shear if I load it to 180 N/mm?", "What is the largest shear if the glue is 0.25 mm thick?",
    "What is the largest shear if the damage is 40 mm across?", "What is the peel stress if I keep pulling harder?", "What fails first if I use a softer adhesive?",
    "What fails first with an unbonded step?", "Which ply fails first if the patch is glass?", "When does the bond let go if the bondline is doubled?", "How much load can it carry after impact?",
    "How much load can it carry with wet adhesive?", "What is the elastic limit with a flush patch 6 plies thick?", "What is the peel stress with a patch on top?",
    "Does it stay elastic if the bond line doubles?", "What is the largest shear stress with 20 % more load?", "What is the peak shear when the load is raised to 150 N/mm?",
  ]) assert.ok(refused(question), question);
});

test("a result is said of the repair it was worked from, not of the one the steps state since (ADR-0136 amendment 13)", () => {
  const steps = structuredClone(EXAMPLE_REPAIR) as typeof EXAMPLE_REPAIR & { applied: { load: number } };
  steps.applied.load = 300;
  const behind: RepairHeld = { ...HAND, steps };
  const now = say("What is the largest shear stress?", behind);
  assert.match(now.solvedFor ?? "", /load 100 N\/mm\.$/);
  assert.equal(now.lines[0], STEPS_NOT_WORKED);
  assert.ok(!refused("What is the largest shear stress at 100 N/mm?", behind), "the load it was worked at");
  const asked = say("What is the largest shear stress at 300 N/mm?", behind);
  assert.equal(asked.kind, "other-case");
  assert.ok(asked.lines.includes(STEPS_NOT_WORKED) && !asked.lines.some((line) => line.startsWith("To find out")), "the change is in the steps already");
  assert.ok(!say("What is the largest shear stress?", HAND).lines.includes(STEPS_NOT_WORKED));
});

test("what is joined to a load in one condition is another case, and so is a property that moves to a stress (ADR-0136 amendment 13)", () => {
  for (const question of [
    "Does it stay elastic if the load is 200 N/mm and there is no cover ply?", "Does it stay elastic when the load is 200 N/mm and the adhesive is brittle?", "Is it safe if I pull it to 200 N/mm and the surface was not cleaned?",
    "Does it stay elastic if the load doubles and the adhesive is a paste?", "Does it stay elastic if the load is 200 N/mm, and the panel is curved?", "Will it hold with a load of 200 N/mm and a brittle adhesive?",
    "Does it hold if the load is 200 N/mm and the repair is bolted too?", "Does it stay elastic if the load drops to 50 N/mm and the glue is thinner?", "Does it stay elastic at 200 N/mm if the modulus drops?", "Does it stay elastic at 200 N/mm with a cut from 30 to 40 mm?", "Does it stay elastic if the cut grows from 25 to 40 mm at 200 N/mm?", "Does it stay elastic if the load is 200 N/mm but there is a void?", "Does it stay elastic once the load is 200 N/mm and the bondline is 0.3 mm?",
    "Is the shear still below the strength after the strength drops to 10 MPa?", "Does the shear stay under 30 MPa as the modulus goes to 2000 MPa?", "Would a modulus nearer 2000 MPa take the shear over 30 MPa?",
    "Is the shear under 30 MPa while the adhesive modulus is up at 2000 MPa?", "Will the shear stay below an allowable reduced to 10 MPa?", "Does the shear stay under 30 MPa in an adhesive that is 2000 MPa stiff?",
  ]) assert.ok(refused(question), question);
  for (const question of [
    "Is it safe if I pull it to 200 N/mm and hold it there?", "Is it safe if I pull it to 200 N/mm and nothing else changes?", "Is it still elastic if I lower the load from 3 to 1.2 times the load?", "Does it stay elastic if I lower the load from 300 to 200 N/mm?", "Does it stay elastic if the pull is cut to 50 N/mm?", "Does it hold if the load is 200 N/mm and by how much?", "Is it safe if the load is 200 N/mm and stays there?", "Does it stay elastic if the load is 200 N/mm and the steps stay the same?",
    "Does it hold if the load is 200 N/mm and what is the margin?", "Will it hold with a load of 200 N/mm and the same steps?", "Does it stay elastic if the load is 200 N/mm and the bondline is 0.1 mm?",
    "Is the shear below the strength and under 30 MPa?", "Is the shear below the strength by at least 5 MPa?", "Is the shear in the adhesive over 30 MPa?",
  ]) assert.ok(!refused(question), question);
});

test("a run asked for says nothing of what it is solved for before it is run: the page says it beside the run's own numbers (ADR-0136 amendment 13)", () => {
  const steps = structuredClone(EXAMPLE_REPAIR) as typeof EXAMPLE_REPAIR & { applied: { load: number } };
  steps.applied.load = 300;
  for (const held of [HAND, { ...HAND, steps }]) {
    const run = say("solve the slice", held);
    assert.equal(run.kind, "solve");
    assert.equal(run.solvedFor, undefined);
    assert.ok(!run.lines.includes(STEPS_NOT_WORKED));
  }
});

test("a search or a change to try is told apart from a goal and from another repair (ADR-0136 amendment 13)", () => {
  for (const goal of ["What should I change to get the shear under 10 MPa?", "Find a better repair that holds 300 N/mm"]) assert.equal(say(goal, HAND).heading, "This search takes no goal of its own", goal);
  const other = say("What should I change if the hole is 60 mm?", HAND);
  assert.equal(other.kind, "other-case");
  assert.ok(other.lines.some((line) => line.startsWith("The repair worked: a flush repair, deepest cut 25 mm")), other.lines.join(" "));
});

test("a load in a unit the engine has no name for is read in one it has before the question is held to the repair (ADR-0136 amendments 13 and 16)", () => {
  assert.ok(refused("What is the largest shear stress at 3 kN/cm?"), "another load");
  assert.ok(!refused("What is the largest shear stress at 1 kN/cm?"), "the load worked, 100 N/mm");
  assert.ok(!refused("Is it still elastic at 3 kN/cm?"), "judged at the load named");
  assert.ok(refused("Is it still elastic at 3 kN/cm with 8 steps?"));
  assert.ok(!refused("Is it still elastic at 2 kN?"), "the page asks for the load with its unit");
});

test("a part said to change with no value, one left out and one joined to a load by \"or\" are another case (ADR-0136 amendment 13)", () => {
  for (const question of [
    "Does it stay elastic with the overlap reduced at 200 N/mm?", "Does it stay elastic at 200 N/mm when the overlap drops?", "Does it stay elastic at 200 N/mm with the modulus lowered?", "What is the largest shear with the bondline thickened?",
    "Is it safe if it takes 200 N/mm, no cover ply?", "Does it stay elastic with the cover ply left off?", "Does it stay elastic minus the cover ply?", "Does it stay elastic with the hole enlarged?", "Is it safe if the load is 200 N/mm or the glue is brittle?",
    "Is it safe if the load is 200 N/mm and stays there for a year?", "Is it safe if the load is 200 N/mm and I leave everything else alone but the hole?", "Is the shear still under 30 MPa now that the strength of the glue has sunk to 10 MPa?",
  ]) assert.ok(refused(question), question);
  // the repair shown, asked about from place to place, or with a word more behind "no"
  for (const question of ["Show the shear as the thickness changes along the patch", "What is the shear at the edge, as the thickness drops off?", "What is the largest shear, no patch bending?", "What is the largest shear, no adhesive data given?", "Does it stay elastic at 200 N/mm or so?"]) assert.ok(!refused(question), question);
});

test("what comes first in the slice says which plies were not held to a strength (ADR-0136 amendment 19)", () => {
  const report = { ...SOLVE.report, first: { what: "adhesive" as const, load: SOLVE.report.elastic_limit_load! }, plies: SOLVE.report.plies.map((p) => (p.kind === "parent" ? { ...p, strength_ratio: null } : p)) };
  for (const question of ["What reaches its limit first?", "Is the adhesive still elastic?"]) {
    const said = repairAnswer(readRepairAsk(question) as Extract<RepairAsk, { route: "repair-result" }>, { ...HAND, slice: report });
    assert.match(said.lines.join(" "), /The laminate's plies were not checked, as no strengths are stated for them/, question);
  }
});

test("the bond is not said to go before the plies while a ply was held to no strength (ADR-0136 amendment 19)", () => {
  const bond = { ...BOND.report, let_go: { ...BOND.report.let_go!, load: 465 } }; // between the laminate's 460.3 N/mm and the patch's 469.1
  const patch = SOLVE.report.plies.filter((p) => p.kind === "patch").sort((a, b) => a.strength_ratio! - b.strength_ratio!)[0];
  const load = patch.strength_ratio! * SOLVE.report.load, open = { ...SOLVE.report, first: { what: "ply" as const, load }, first_ply: { ...SOLVE.report.first_ply!, ...patch, load } as typeof SOLVE.report.first_ply,
    plies: SOLVE.report.plies.map((p) => (p.kind === "parent" ? { ...p, strength_ratio: null, mode: null } : p)) };
  const say = (question: string, slice: typeof SOLVE.report, followed: typeof BOND.report = bond) => repairAnswer(readRepairAsk(question, "flush") as Extract<RepairAsk, { route: "repair-result" }>, { ...HAND, slice, bond: followed, bondNeeds: [] });
  const line = /The laminate's plies were not checked, as no strengths are stated for them/;
  for (const question of ["Does the bond fail before the plies?", "Which fails first, the bond or the plies?"]) {
    assert.match(say(question, SOLVE.report).heading, /ply reaches a strength first, at 460\.3/i, question);
    const said = say(question, open);
    assert.equal(said.heading, "Which comes first is not known: not every ply was checked", question);
    assert.match(said.lines[0], line);
    const later = say(question, open, BOND.report); // the bond lets go long after a ply that was checked: that still stands, with what was left out
    assert.match(later.heading, /ply reaches a strength first, at 469\.1/i);
    assert.match(later.lines.join(" "), line);
  }
  assert.match(plyBefore(bond, open), line);
  assert.match(plyBefore(bond, open), /^Whether a ply fails before that load is not known\. /);
  assert.match(plyBefore(BOND.report, open), /reaches a strength at 469\.1.*were not checked/);
  const held: RepairHeld = { ...HAND, slice: open, bond, bondNeeds: [] }, at = (question: string, over = held) => {
    const ask = { ...readRepairAsk(question, "flush"), level: { question, before: [] } } as unknown as RepairAsk;
    return atLevel(ask, repairAnswer(ask, over), over, levelOf(ask, over));
  };
  const asked = "What is the first ply to reach its strength at 465 N/mm?";
  const said = at(asked), full = [said.heading, ...said.lines].join(" ");
  assert.match(full, /no ply that was checked reaches a strength at 465 N\/mm/i);
  assert.match(full, line);
  assert.match(repairAnswer(readRepairAsk("What does fails first mean?", "flush") as RepairAsk, { ...HAND, slice: open }).lines.join(" "), line);
});
