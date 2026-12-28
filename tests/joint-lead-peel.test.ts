import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";
import { improveView } from "../lib/improve";
import { BUCKLING_LEFT_OUT, isPushed, loadIsOf, NOT_COMPARED, type JointReport, type JointTable } from "../lib/joint";
import { jointCasesView, type JointCased } from "../lib/joint-cases";
import { jointAnswer, jointPlaceAnswer, type JointQuestion, type JointSaid } from "../lib/joint-chat";
import { jointCompareView, type JointCompared } from "../lib/joint-compare";
import { bondDesignView, improvedUnder, pushOf, readBondDesign, readImproved } from "../lib/joint-design";

// The main sentence of a card that sets values or joints side by side, ranks inputs or chooses a length says itself that the peel of its load is not checked, and
// every answer of a pushed lap says that its peel and its buckling are not (ADR-0184 amendment 58).
const read = (name: string) => JSON.parse(readFileSync(`tests/fixtures/${name}.json`, "utf8"));
const COMPARED = read("joint-compared") as Record<string, JointCompared>, CASED = read("joint-side-by-side") as Record<string, JointCased>, DESIGN = read("planner/joint-design");
const LOAD_LEADS = /fails? at|failure load|elastic limit load|yields at|expected to fail/i, SAID = /, with (?:the bond held flat and )?(?:bending, )?peel\b.* not checked$/;

test("a load that leads a comparison, of values or of joints, says its peel is not checked, and only where it is not", () => {
  let gave = 0;
  const check = (name: string, view: { lead: string; second: string | null; rest: string[] }, peel: (string | null)[] | null | undefined) => {
    const checked = !!peel?.length && peel.every((p) => p === "checked"), leads = LOAD_LEADS.test(view.lead);
    if (leads) gave += 1;
    assert.equal(SAID.test(view.lead), leads && !checked, `${name}: ${view.lead}`);
    assert.ok(checked || [view.second, ...view.rest].some((line) => /not checked.*\bpeel\b/i.test(line ?? "")), `${name}: the peel is not said under it`);
  };
  for (const [name, c] of Object.entries(COMPARED)) for (const asks of ["whole", "peak", "limit", "failure"] as const) check(`${name}, ${asks}`, jointCompareView({ ...c, ask: { ...c.ask, asks } }), c.comparison.bending?.peel);
  for (const [name, c] of Object.entries(CASED)) for (const asks of ["whole", "peak", "limit", "failure", "breaks"] as const) check(`${name}, ${asks}`, jointCasesView({ ...c, ask: { ...c.ask, asks } }), (c.found.against ? c.found.against.bending : c.found.bending)?.peel);
  assert.ok(gave > 20, `${gave} led with a load`);
});

test("a pushed joint's comparison names its bending, peel and buckling in the main sentence", () => {
  const { pushed } = COMPARED;
  assert.match(jointCompareView({ ...pushed, ask: { ...pushed.ask, asks: "limit" } }).lead, /elastic limit load, with bending, peel and buckling not checked$/);
  assert.match(jointCompareView({ ...pushed, joint: { ...pushed.joint, middle: "load_in" }, ask: { ...pushed.ask, asks: "limit" } }).lead, /, with peel and buckling not checked$/);
  const kept = structuredClone(CASED.step); // the second of two joints is pushed
  kept.found.cases[1].joint = { ...kept.found.cases[1].joint!, applied: { load: -100 } };
  assert.match(jointCasesView(kept).lead, /, with the bond held flat, and peel and buckling not checked$/);
});

test("a joint sheared alone has no peel in the main sentence, and one of several adhesives is named", () => {
  const { pushed } = COMPARED;
  assert.doesNotMatch(jointCompareView({ ...pushed, joint: { ...pushed.joint, applied: { shear: 100 } }, ask: { ...pushed.ask, asks: "limit" } }).lead, /peel/);
  assert.equal(loadIsOf({ loads: "bent", why: [], peel: ["checked", "soft"], free_length: null }, { adhesive: (k) => `Adhesive ${k + 1}` }), ", with peel with Adhesive 2 not checked");
  assert.equal(loadIsOf({ loads: "bent", why: [], peel: ["checked"], free_length: null }), "");
});

test("a length or a patch chosen, and the input that helps most, say it in the main sentence", () => {
  const step = (of: { plan: { steps: { tool: string; change: unknown }[] } }, tool: string) => of.plan.steps.find((s) => s.tool === tool)!.change;
  const design = readBondDesign(step(DESIGN.design, "design"))!, improved = readImproved(step(DESIGN.improve, "improve"))!, pull = { pushed: false, single: true };
  assert.match(bondDesignView(design).lead, / 150\.8 N\/mm, with peel not checked$/);
  assert.match(bondDesignView(design, undefined, false, { pushed: true, single: true }).lead, /, with bending, peel and buckling not checked$/);
  const bends = (peel: "checked" | "unstated") => bondDesignView({ ...design, chosen: { ...design.chosen, plies: null }, bends: { load: 90, first: "the adhesive's peel", fails: true, why: null, peel } });
  assert.match(bends("unstated").lead, /, with the bond held flat and peel not checked$/);
  assert.match(bends("checked").lead, /, with the bond held flat$/); // the load right under it has the peel in it
  const open = { ...improved, bending: { ...improved.bending!, peel: ["unstated" as const] } };
  assert.match(improveView(open, improvedUnder(open), pull).lead, /, not [\d.,]+ N\/mm, with peel not checked$/);
  assert.doesNotMatch(improveView({ ...open, goal: "peak" }, [], pull).lead, /peel/);
  assert.doesNotMatch(improveView({ ...open, bending: undefined }).lead, /peel/); // a bolted joint's
});

const DIR = "tests/fixtures/joint/", KINDS: (JointQuestion | undefined)[] = [undefined, "peak", "limit", "failure", "design", "breaks", "equations", "yielded", "combined", "transverse", "bondline", "temperature", "forces", "steps", "stations", "whole"];
const PLAIN = ["Does it hold?", "What load does it fail at?", "What breaks first?", "What is the elastic limit?", "Is it still elastic?", "What is the margin of safety?", "What is the largest shear stress?", "What force does each part carry at the elastic limit?"];
type Kept = { name: string; joint: JointTable; report: JointReport };
const KEPT: Kept[] = readdirSync(DIR).map((name) => ({ name, ...JSON.parse(readFileSync(DIR + name, "utf8")) })).filter((k) => k.joint && k.report?.adhesives && k.report.loading !== "shear");
const all = (said: JointSaid) => [said.heading, ...said.lines];
const givesLoad = (said: JointSaid) => said.kind === "answer" && (/^(?:yes|no),/i.test(said.heading) || all(said).some((line) => /\d\s*(?:N\/mm|N|lb\/in|lb)(?![\w/])/.test(line) && /fail|break|elastic|yield|\bholds?\b|margin|reserve|surviv/i.test(line)));

test("no answer that gives a load of a pushed lap leaves without its peel and its buckling said as not checked", () => {
  let gave = 0;
  for (const k of KEPT) {
    const report = structuredClone(k.report); // turned round: what a push is known by
    for (const a of report.adhesives) { if (a.at_load && typeof a.at_load.load === "number") a.at_load.load = -Math.abs(a.at_load.load); if (a.breaks) a.breaks.direction = "compression"; }
    if (!isPushed(report)) continue;
    const joint = { ...k.joint, applied: { ...k.joint.applied, ...(k.joint.applied?.load ? { load: -Math.abs(k.joint.applied.load) } : {}) } };
    for (const question of PLAIN) for (const said of [...KINDS.map((asks) => jointAnswer(asks, report, question, false, joint)), jointPlaceAnswer(report, question)]) {
      if (!givesLoad(said)) continue;
      const where = `${k.name}, "${question}": ${all(said).join(" | ")}`;
      gave += 1;
      assert.ok(report.adhesives.every((a) => a.bending?.peel?.checked) || all(said).some((line) => /peel/i.test(line) && /not (?:checked|worked|in (?:it|them)\b)|left out/i.test(line)), where);
      assert.ok(all(said).some((line) => /buckl/i.test(line) && /not checked|\bnor whether\b/i.test(line)), where);
      for (const is of [(line: string) => line.startsWith("Not checked: "), (line: string) => line === BUCKLING_LEFT_OUT]) assert.ok(said.lines.filter(is).length <= 1, `${where}, said twice`);
    }
  }
  assert.ok(gave > 500, `${gave} answers gave a load`);
  assert.match(NOT_COMPARED, /peel.*buckling/);
});

test("a bond laid out or made stronger for a shear in its plane alone says nothing of peel, which only a load along it brings (amendments 58 and 60)", () => {
  const step = (of: { plan: { steps: { tool: string; change: unknown }[] } }, tool: string) => of.plan.steps.find((s) => s.tool === tool)!.change;
  const design = readBondDesign(step(DESIGN.design, "design"))!, found = readImproved(step(DESIGN.improve, "improve"))!;
  assert.match(bondDesignView(design).lead, /peel not checked/);
  assert.doesNotMatch(bondDesignView({ ...design, need: { load: 100, met: true, any: true, kind: "shear" } }).lead, /peel|buckling/);
  // the kind stands beside the load in the main sentence and in the yes under it, not only in the line at the end (amendment 60)
  const sheared = bondDesignView({ ...design, need: { load: 100, met: true, any: true, kind: "shear" } });
  assert.match(sheared.lead, /N\/mm of in-plane shear$/);
  assert.match(sheared.rest.join(" "), /is above the 100 N\/mm of in-plane shear asked for/);
  assert.doesNotMatch(JSON.stringify(bondDesignView({ ...design, need: { load: 100, met: true, any: true, kind: "load" } })), /in-plane shear/);
  assert.doesNotMatch(bondDesignView(design, undefined, false, pushOf({ loading: "shear", adhesives: [] } as never)).lead, /peel|buckling/);
  assert.match(improveView(found, [], { pushed: false, single: true }).lead, /peel/);
  assert.doesNotMatch(improveView(found, [], { pushed: false, single: true, sheared: true }).lead, /peel|buckling/);
});
