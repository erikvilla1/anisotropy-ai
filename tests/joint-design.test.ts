/** A bonded patch designed from its rules, what makes a bond stronger, and the letters of a free-body diagram
 * (ADR-0238 amendment 4), from the plans the API writes. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { improveView } from "../lib/improve";
import { bondDesignView, bondStepsTable, readBondDesign, readImproved } from "../lib/joint-design";
import { drawnLetter, readFormula } from "../lib/joint-formula";
import { shown } from "../lib/repair";

const kept = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/planner/${name}.json`, import.meta.url), "utf8"));
const DESIGN = kept("joint-design");
const change = (plan: { steps: { tool: string; change: unknown }[] }, tool: string) => plan.steps.find((s) => s.tool === tool)!.change;

test("a patch designed from its rules says the plies, the steps, the size, the load and what fails first, all the engine's", () => {
  const found = readBondDesign(change(DESIGN.design.plan, "design"))!, view = bondDesignView(found);
  assert.ok(found.need?.met && found.chosen.load >= found.need.load);
  assert.ok(view.lead.startsWith(`Use ${found.chosen.plies} plies, ${found.chosen.name}, in ${found.steps.length} steps on each side of the damage`), view.lead);
  assert.ok(view.lead.includes(shown(found.chosen.load)) && view.second!.includes(shown(found.chosen.long, 4)));
  assert.match(view.rest.join(" "), /That is above the 150 N\/mm asked for\. It fails first by the adhesive reaching its shear strength\./);
  assert.match(view.rest.join(" "), /It leaves out peel/);
  assert.equal(view.table.rows.filter((r) => r.own).length, 1);
  assert.equal(view.graph!.series.length, 2, "a line for each material offered");
  assert.equal(bondStepsTable(found).rows.length, found.steps.length);
  const short = bondDesignView({ ...found, need: { load: 999, met: false, any: false } });
  assert.match(short.rest[0], /^That is below the 999 N\/mm asked for: nothing tried carries it\.$/);
  assert.ok(!view.rest.some((line) => line.includes("its ply's")) && bondDesignView({ ...found, ply_aside: true }).rest.some((line) => line.includes("not by its ply's")));
  assert.equal(readBondDesign({ action: "design", found: { chosen: {} } }), null);
  assert.equal(readBondDesign(null), null);
});

test("what raises a bond's load is ranked from the engine's own trials", () => {
  const found = readImproved(change(DESIGN.improve.plan, "improve"))!, view = improveView(found);
  assert.equal(found.goal, "limit", "no plastic strain is stated, so the elastic limit is what is raised");
  assert.ok(view.lead.includes("helps most: the adhesive yields at") && view.lead.includes(shown(found.present)), view.lead);
  assert.equal(view.bars.length, found.rows.length);
  const peak = improveView({ ...found, goal: "peak", rows: found.rows.map((r) => ({ ...r, best: null })) });
  assert.equal(peak.lead, "No one change lowers the largest shear stress by itself");
  assert.equal(readImproved({ action: "derive" }), null);
});

test("a formula carries the letters of its free-body diagram, and a drawing writes them without TeX", () => {
  const formula = readFormula(change(kept("joint-formula").proposed.plan ?? kept("joint-formula").proposed, "derive"))!;
  assert.ok(formula.freeBody && formula.freeBody.load_in.load && formula.freeBody.shear);
  assert.deepEqual(drawnLetter("\\tau_{a}"), { base: "τ", sub: "a" });
  assert.deepEqual(drawnLetter("N_s"), { base: "N", sub: "s" });
});
