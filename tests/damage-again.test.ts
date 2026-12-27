import { test } from "node:test";
import assert from "node:assert/strict";
import type { Stage } from "../lib/agent-requests";
import { damageWorked, gaveLoads, saidBefore, worksAgain } from "../lib/damage-again";
import type { RunRead } from "../lib/part-changes";
import type { PartSetup, Plan } from "../lib/studio-api";

// Whether a change of the plies also works the damaged part again (ADR-0237 amendment 8).
const plan = (...tools: string[]) => ({ steps: tools.map((tool, i) => ({ n: i + 1, tool })) }) as unknown as Plan;
const stage = (n: number, agents: string[], held: Plan | null = null) => ({ n, agents, plan: held }) as unknown as Stage;
const run = (state: string, result: unknown) => ({ now: { state, result } }) as unknown as RunRead;

test("a plan that only changes the plies works the damage again, and any other plan is left as it is", () => {
  for (const tools of [["layup"], ["material"], ["add_plies"], ["change_material"], ["add_plies", "change_material", "check"]]) assert.equal(worksAgain(plan(...tools), null, null, true), "last", tools.join());
  for (const tools of [[], ["check"], ["layup", "check", "damage"], ["layup", "solve"], ["layup", "design"], ["layup", "force"], ["hold"], ["probe"], ["answer"], ["layup", "answer"], ["coupon"], ["change_size"]]) {
    assert.equal(worksAgain(plan(...tools), null, null, true), null, tools.join() || "no step");
  }
  assert.equal(worksAgain(plan("layup"), null, null, false), null, "no damage was solved");
});

test("in a request of several stages it is worked once, after the last, and never where a later stage runs something itself", () => {
  const two = [stage(1, ["layup"]), stage(2, ["composite"])];
  assert.equal(worksAgain(plan("add_plies"), two, 1, true), "later");
  assert.equal(worksAgain(plan("change_material"), two, 2, true), "last");
  assert.equal(worksAgain(plan("add_plies"), [...two, stage(3, ["repair"])], 1, true), null);
  assert.equal(worksAgain(plan("add_plies"), [stage(1, ["layup", "composite", "repair"])], 1, true), null);
  assert.equal(worksAgain(plan("add_plies"), [stage(1, ["layup"]), stage(2, ["composite"], plan("change_material", "damage"))], 1, true), null);
  assert.equal(worksAgain(plan("add_plies"), [stage(1, [])], 1, true), null);
});

test("the damage counts as worked only while its last run was solved and nothing left it out since", () => {
  const solved = run("done", {}), asked = {} as never;
  assert.equal(damageWorked([solved], null), true);
  assert.equal(damageWorked([solved], { is: "changed", what: "material" }), true, "an earlier change not solved is in the new run too");
  assert.equal(damageWorked([solved], { is: "left_out", asked, inches: true }), false);
  assert.equal(damageWorked([solved], { is: "lost", asked, inches: true }), false);
  for (const last of [run("failed", null), run("running", null), run("done", null)]) assert.equal(damageWorked([solved, last], null), false);
  assert.equal(damageWorked([], null), false);
});

test("a run asked with no unit and no load is said as the last run was, its reference load only on the loads it was given for", () => {
  const setup = { regions: [], supports: [], loads: [{ id: "L1", value: 1 }] } as unknown as PartSetup, reference = { value: 1, unit: "lbf", per_length: false };
  const last = [{ inches: true, reference, setup }];
  assert.deepEqual(saidBefore(last, setup, false), { reference, inches: true });
  assert.deepEqual(saidBefore(last, { ...setup, loads: [] }, false), { reference: null, inches: true });
  assert.deepEqual(saidBefore([], setup, true), { reference: null, inches: true });
});

test("an answer said before the part was opened again is known by its first line, in each of the words the page gives it", () => {
  const text = (words: string) => [{ kind: "heading", text: "Done" }, { kind: "text", text: words }];
  for (const words of ["With the damage the part carries 132,900 lbf (591 kN), 37.2 % of what it carries undamaged.", "The damage takes no load from the part: it carries 190.2 kN, as it does undamaged.",
    "These loads break no fibres of the damaged part."]) assert.equal(gaveLoads(text(words)), true, words);
  for (const words of ["Damage in W1: 4 in (101.6 mm) across, right through the wall. Work the load the part carries undamaged, with the damage, and with a step patch.", "The damaged part could not be worked."])
    assert.equal(gaveLoads(text(words)), false, words);
});
