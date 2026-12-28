/** A bonded patch designed from its rules, what makes a bond stronger, and the letters of a free-body diagram
 * (ADR-0238 amendment 4), from the plans the API writes. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { improveView } from "../lib/improve";
import { bondStepsTable, improvedUnder, readBondDesign, readImproved } from "../lib/joint-design";
import { drawnLetter, readFormula } from "../lib/joint-formula";
import { comparedMethod } from "../lib/joint-compare";
import { shown } from "../lib/repair";
import { bannedIn } from "../lib/studio-copy";
import { bondDesignView } from "./without-factor";

const kept = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/planner/${name}.json`, import.meta.url), "utf8"));
const DESIGN = kept("joint-design");
const change = (plan: { steps: { tool: string; change: unknown }[] }, tool: string) => plan.steps.find((s) => s.tool === tool)!.change;

test("a patch designed from its rules says the plies, the steps, the size, the load and what fails first, all the engine's", () => {
  const found = readBondDesign(change(DESIGN.design.plan, "design"))!, view = bondDesignView(found);
  assert.ok(found.need?.met && found.chosen.load >= found.need.load);
  assert.ok(view.lead.startsWith(`Use ${found.chosen.plies} plies, ${found.chosen.name}, in ${found.steps.length} steps on each side of the damage`), view.lead);
  assert.ok(view.lead.includes(shown(found.chosen.load)) && view.second!.includes(shown(found.chosen.long, 4)));
  assert.match(view.rest.join(" "), /150\.8 N\/mm is above the 150 N\/mm asked for, in what is checked\. It fails first by the adhesive reaching its shear strength\./);
  assert.match(view.rest.join(" "), /It leaves out peel/);
  assert.equal(view.table.rows.filter((r) => r.own).length, 1);
  assert.equal(view.graph!.series.length, 2, "a line for each material offered");
  assert.equal(bondStepsTable(found).rows.length, found.steps.length);
  const short = bondDesignView({ ...found, need: { load: 999, met: false, any: false } });
  assert.match(short.rest[0], /^150\.8 N\/mm is below the 999 N\/mm asked for: nothing tried carries it\.$/);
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

test("what the numbers of the inputs tried are of is said: bent, held flat, or not given and why (ADR-0184 amendment 47)", () => {
  const found = readImproved(change(DESIGN.improve.plan, "improve"))!, under = improvedUnder(found).join(" ");
  assert.match(under, /^An overlap cut into steps is not tried: .*The bending of the overlap is in these loads\. .*These loads hold where the parts run on/);
  assert.ok(!improveView(found, improvedUnder(found)).lead.includes("held flat"));
  assert.equal(comparedMethod(found.bending, "each input tried by itself"), "Hand calculation · shear lag with the overlap's bending · each input tried by itself · peel not included");
  // two values with no load, one input with none at all
  const [top, second, ...others] = found.rows, open = { ...found, rows: [{ ...top, options: [{ value: top.options[0].value, no_load: "soft" }, top.options[1]] }, { ...second, best: null, gain: 0, matters: null, options: second.options.map(({ value }) => ({ value, no_load: "short" })) }, ...others] };
  const view = improveView(open, improvedUnder(open));
  assert.match(view.rest.join(" "), /No load is given for the .+ at .+, as the adhesive is too soft there/);
  assert.match(view.rest.join(" "), /No load is given for the .+ and the .+, as the bending can't be worked there: the overlap is too short/);
  assert.equal(view.bars.length, found.rows.length - 1);
  const hot = improvedUnder({ ...found, rows: [{ ...top, options: [{ value: top.options[0].value, no_load: "temperature" }, top.options[1]] }, second, ...others] }).join(" ");
  assert.match(hot, /No load is given for the .+ at .+, as the temperature change alone takes the adhesive past its elastic limit there/);
  assert.deepEqual(bannedIn(hot), []);
  assert.equal(view.table.rows.filter((r) => r.cells.includes("Not given") && r.cells.includes("–")).length, 3);
  const flat = { ...found, steps_not_tried: false, bending: { loads: "flat" as const, why: ["short"], peel: null, free_length: null } }, held = improveView(flat, improvedUnder(flat));
  assert.ok(held.lead.endsWith(", with the bond held flat"), held.lead);
  assert.match(held.rest.join(" "), /fails at less, and that can't be worked here: the overlap is too short/);
  const before = { ...found, bending: undefined, steps_not_tried: undefined };
  assert.match(improvedUnder(before).join(" "), /^Not checked, .*bending of a lap with one bond, peel/);
  for (const v of [view, held]) for (const line of [v.lead, v.second ?? "", ...v.rest, ...v.bars.map((b) => b.said), ...v.table.rows.flatMap((r) => r.cells)]) { assert.deepEqual(bannedIn(line), [], line); assert.doesNotMatch(line, /undefined|NaN|null/, line); }
});

test("a lap designed says that its length is chosen with the bond held flat, and what it fails at as it bends", () => {
  const chosen = { name: "", plies: null, lengths: [40], overlap: 40, long: 40, load: 900, first: "the plate breaking", fails: true, area: 120, chosen: true };
  const found = readBondDesign({ action: "design", found: { chosen, options: [chosen], worked: 3, steps: [{ length: 40, plies: null, thickness: 3 }], by_plies: [], need: { load: 500, met: true, any: true }, aim: "lightest", damage: null, longest: null, width: null, ledge: null, drop: null,
    by_transfer: [], most: 900, stiffness: 1, units: { length: "mm", force: "N/mm" }, bends: { load: 340, first: "the plate breaking", fails: true, why: null, peel: "unstated" } } })!, view = bondDesignView(found);
  assert.equal(view.lead, "Overlap the parts by 40 mm: it fails at 900 N/mm, with the bond held flat and peel not checked");
  assert.equal(view.second, "It bends as it is pulled, and with that it fails at 340 N/mm, first by the plate breaking. That is below the 500 N/mm asked for: the length is chosen with the bond held flat. Its peel is not checked.");
  assert.doesNotMatch(view.rest.join(" "), /above the 500/); // held flat it carries it, and it bends
  assert.match(bondDesignView({ ...found, bends: { load: null, first: null, fails: false, why: "short" } }).second!, /fails at less, and that can't be worked here: the overlap is too short/);
  assert.ok(!bondDesignView({ ...found, bends: undefined }).lead.includes("held flat"));
});

test("a formula carries the letters of its free-body diagram, and a drawing writes them without TeX", () => {
  const formula = readFormula(change(kept("joint-formula").proposed.plan ?? kept("joint-formula").proposed, "derive"))!;
  assert.ok(formula.freeBody && formula.freeBody.load_in.load && formula.freeBody.shear);
  assert.deepEqual(drawnLetter("\\tau_{a}"), { base: "τ", sub: "a" });
  assert.deepEqual(drawnLetter("N_s"), { base: "N", sub: "s" });
});

test("a bond sized by the rule its message gives says its shortest length first, and what each part of it is for", () => {
  const chosen = { name: "", plies: null, lengths: [58.509], overlap: 58.509, long: 58.509, load: 640, first: "steel sheet breaking", fails: true, area: 58.5, chosen: true };
  const rule = { develops: 640, first: "load_in", passes: 246.154, plastic: 8.20513, elastic: 21.0494, times: 3, each: 29.2545, doubler: true, bonds: 1, most: 1052.5 };
  const found = readBondDesign({ action: "design", found: { chosen, options: [chosen], worked: 1, steps: [{ length: 58.509, plies: null, thickness: 1 }], by_plies: [], need: null, aim: "strongest", damage: null, longest: null, width: null, ledge: null, drop: null,
    by_transfer: [], most: 640, stiffness: 0.6, units: { length: "mm", force: "N/mm" }, rule } })!, view = bondDesignView(found);
  assert.equal(view.lead, `The doubler needs ${shown(29.2545, 4)} mm from its middle to its edge, ${shown(58.509, 4)} mm in all, with peel not checked`);
  assert.match(view.second!, /^The plastic zone takes 8\.205 mm and the elastic zone, 3\/λ, takes 21\.05 mm\.$/);
  assert.match(view.rest[0], /^The most the bond has to pass into the doubler is 246\.\d N\/mm, the doubler's share of the joint's 640 N\/mm, set by steel sheet breaking\.$/);
  assert.equal(view.rest[1], `A bond long enough can pass ${shown(1052.5)} N/mm before its adhesive fails, ${shown(1052.5 / 246.154, 3)} times that.`);
  assert.equal(view.table.rows.at(-1)!.cells[1], shown(29.2545, 4));
  const lap = bondDesignView({ ...found, chosen: { ...chosen, overlap: 40 }, rule: { ...rule, doubler: false, first: null, passes: 300, plastic: 10, each: 31.05 } });
  assert.equal(lap.lead, "The overlap needs to be 40 mm, with peel not checked");
  assert.ok(lap.second!.includes("longer than their sum") && lap.rest[0] === "It has to pass 300 N/mm, the load asked for.");
});

test("what would lower the largest stress, or raise the load, says that no factor of safety is in its numbers", () => {
  const found = readImproved(change(DESIGN.improve.plan, "improve"))!;
  const said = (goal: string, factor?: number) => improvedUnder({ ...found, goal, factor } as typeof found).filter((line) => /factor of safety/i.test(line));
  assert.deepEqual(said("limit"), ["The numbers here have no factor of safety in them. The order of the changes is the same with any."]);
  assert.deepEqual(said("peak"), ["No factor of safety is in these stresses: they are at the load stated."]);
  assert.deepEqual(said("peak", 1.5), ["The factor of safety of 1.5 is in these stresses: they are at the load stated times it."]);
  assert.deepEqual(said("limit", 1.5), ["The factor of safety of 1.5 is not in these loads. The order of the changes is the same with it."]);
  assert.equal(improvedUnder(found, "factor")[0], "Part of what you wrote is not counted in this. To settle it, state the factor of safety.");
});

test("the joint's own shear is compared with the bond laid out for it, in words that name the kind", () => {
  const found = readBondDesign(change(DESIGN.design.plan, "design"))!;
  const under = (load: number, met: boolean) => { const view = bondDesignView({ ...found, need: { load, kind: "shear", met, any: met, stated: true, factor: 2, needs: 2 * load } }); return [view.lead, view.second, ...view.rest].join(" "); };
  const past = Math.ceil(found.chosen.load);
  assert.match(under(past, false), new RegExp(`is below the ${shown(2 * past)} N/mm of in-plane shear needed, the ${shown(past)} N/mm stated with the factor of safety of 2: nothing tried carries it`));
  assert.match(under(1, true), /Whether either part breaks under a shear load in its plane is not checked\./);
  assert.match(under(1, true), /is above the 2 N\/mm of in-plane shear needed, the 1 N\/mm stated with the factor of safety of 2/);
});
