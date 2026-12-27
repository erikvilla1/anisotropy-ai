/** What a bonded joint's numbers stand on (ADR-0184 amendment 50), under replies made by the page's own code from the engine's own reports: a load held, what raises the
 * failure load, two comparisons in one reply, a pull or a push, and a message worked in two plans. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { flowsWords, flowWords, type Reply } from "../components/workspace/joint-record";
import type { JointReport, JointTable } from "../lib/joint";
import { jointAnswer, type JointQuestion } from "../lib/joint-chat";
import { recordLines } from "../lib/joint-record";
import { standsOn } from "../lib/joint-stands";
import type { KindFlow } from "../lib/plan-kinds";

const read = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/${name}`, import.meta.url), "utf8"));
type Kept = { joint: JointTable; report: JointReport };
const HELD: Kept = read("joint/example-held.json"), PLAIN: Kept = read("joint/example-limit.json");
/** A plan worked on a joint, with the page's own answers to what it asks. */
function flow({ joint, report }: Kept, asks: JointQuestion[], more: { steps?: object[]; compared?: { name: string; path: string }[] } = {}): KindFlow {
  const answers: Record<number, unknown> = {};
  asks.forEach((ask, n) => { const said = jointAnswer(ask, report, ""); answers[n] = { state: "done", heading: said.heading, more: said.lines, note: null, asks: ask, question: "" }; });
  return { plan: { ask: "", state: "proposed", steps: more.steps ?? [] }, stage: "approved", before: null, left: null, own: { joint, report, engine_version: "" }, uncounted: false, answers } as unknown as KindFlow;
}
const linesOf = (reply: Reply | null): string[] => { assert.ok(reply); return recordLines([], reply.counted, reply.words, reply.on).map((l) => l.text); };
const lastOf = (reply: Reply | null): string => linesOf(reply).at(-1)!;
const withFactor = (kept: Kept, factor: number): Kept => ({ joint: { ...kept.joint, safety: { factor } }, report: { ...kept.report, safety: { ...(kept.report as { safety?: object }).safety, factor } } as JointReport });

test("a load held is named with its size: as held where the reply works two loads together, as not used anywhere else", () => {
  const together = lastOf(flowWords(flow(HELD, ["combined"]))), alone = lastOf(flowWords(flow(HELD, ["limit"]))), both = lastOf(flowWords(flow(HELD, ["limit", "combined"])));
  for (const line of [together, both]) assert.match(line, /Held beside the load that is raised, where a line says so: 0\.25 of the limit along the joint alone and 0\.85 of the limit along the joint alone\./);
  assert.match(alone, /0\.25 of the limit along the joint alone and 0\.85 of the limit along the joint alone are held in the model and are not used in these numbers\./);
  const held = (each: object[]) => ({ ...HELD, joint: { ...HELD.joint, held: each } }) as Kept;
  assert.match(lastOf(flowWords(flow(held([{ load: 60 }]), ["peak"]))), /A pull of 60 N\/mm along the joint is held in the model and is not used in these numbers\./);
  assert.match(lastOf(flowWords(flow(held([{ load: -60 }]), ["combined"]))), /where a line says so: a push of 60 N\/mm along the joint\./);
  assert.match(lastOf(flowWords(flow(held([{ shear: 40 }]), ["limit"]))), /40 N\/mm of in-plane shear is held in the model and is not used/);
  assert.doesNotMatch(lastOf(flowWords(flow(PLAIN, ["limit"]))), /\bheld\b/i);
});

test("with what raises the failure load, a factor of safety is said once not to be in the loads, and nowhere to be counted", () => {
  const improve = read("planner/joint-design.json").improve.plan.steps.find((s: { tool: string }) => s.tool === "improve"), step = { ...improve, change: { ...improve.change, found: { ...improve.change.found, factor: 1.5 } } };
  const reply = flowWords(flow(withFactor(PLAIN, 1.5), [], { steps: [step] })), all = [reply!.words, ...linesOf(reply)].join(" ");
  assert.match(reply!.words, /The factor of safety of 1\.5 is not in these loads\./);
  assert.equal(linesOf(reply).length, 1, "no second line of it");
  assert.match(lastOf(reply), /The factor of safety of 1\.5 is not in them\./);
  assert.doesNotMatch(all, /is counted once|not in these numbers/);
  // counted somewhere else in the same reply: said as counted where a line names it
  assert.match(lastOf({ ...reply!, words: `${reply!.words} With the factor of safety of 1.5 it allows 141 N/mm.` }), /The factor of safety of 1\.5 is counted once, on the load, and only where a line names it\./);
  // named nowhere at all
  assert.equal(linesOf({ ...reply!, words: "12 MPa" })[0], "The factor of safety of 1.5 is not in these numbers: they are at the load as stated.");
  // stresses at the load times the factor do have it
  const peak = flowWords(flow(withFactor(PLAIN, 1.5), [], { steps: [{ ...step, change: { ...step.change, found: { ...step.change.found, goal: "peak" } } }] }));
  assert.match(lastOf(peak), /counted once, on the load/);
});

test("two comparisons in one reply are both named, and one of them that tries the factor keeps its rule", () => {
  const { comparison } = read("joint-compared.json").length ? read("joint-compared.json")[0] : Object.values(read("joint-compared.json"))[0] as { comparison: { name: string; path: string } };
  const made = flow(PLAIN, ["limit"]), of = (over: object[]) => ({ ...made, answers: { ...made.answers, ...Object.fromEntries(over.map((o, k) => [k + 1, { state: "done", heading: "", more: [], note: null, compared: { ask: { asks: "limit" }, joint: PLAIN.joint, engine_version: "", comparison: { ...comparison, ...o } } }])) } }) as unknown as KindFlow;
  const thick = { name: "the adhesive's thickness", path: "adhesives.1.thickness" }, long = { name: "the overlap", path: "steps.all.length" }, factor = { name: "the factor of safety", path: "safety.factor" };
  assert.match(lastOf(flowWords(of([thick, long]))), /with each value compared \(the adhesive's thickness; the overlap\) in its place/);
  for (const each of [[factor, long], [long, factor]]) {
    assert.match(lastOf(flowWords(of(each))), /with each value compared \(the overlap\) in its place/);
    assert.match(lastOf(flowWords(of(each))), /The factor of safety of each joint is counted once, on its load, and no other\./);
  }
});

test("a load along the joint is a pull or a push wherever the line names one, and in-plane shear is neither", () => {
  const at = (applied: JointTable["applied"], more: Partial<Parameters<typeof standsOn>[0]> = {}) => standsOn({ joints: [{ ...PLAIN.joint, applied }], ...more }, null, false);
  assert.match(at({ load: 120 }), /, and a pull of 120 N\/mm and no in-plane shear, as the model has them\./);
  assert.match(at({ load: -120 }), /, and a push of 120 N\/mm and no in-plane shear, as the model has them\./);
  assert.match(at({ load: -120, shear: -50 }), /, and a push of 120 N\/mm with 50 N\/mm of in-plane shear, as/);
  assert.match(at({ shear: 50 }), /, and 50 N\/mm of in-plane shear and no pull or push, as/);
  assert.match(at(undefined), /, and no stated load, so that a limit along the joint is for a pull, as/);
  assert.match(standsOn({ joints: [{ ...PLAIN.joint, applied: undefined, temperature: { change: -60 } } as JointTable] }, null, false), /, and no stated load, as/);
  const row = (...all: number[]) => [{ name: "the load along the joint", path: "applied.load", rows: all.map((value) => ({ value })) }];
  assert.match(at({ load: 120 }, { varied: row(100, 200) }), /\(the load along the joint, each a pull\)/);
  assert.match(at({ load: -120 }, { varied: row(-100, -200) }), /\(the load along the joint, each a push\)/);
  assert.match(at({ load: 120 }, { varied: row(-100, 200) }), /\(the load along the joint, a pull or a push as its sign says\)/);
  // asked of a bond laid out: the way the joint's own load goes, as the engine lays it out
  const design = read("planner/joint-design.json").design.plan.steps.find((s: { tool: string }) => s.tool === "design"), asked = { ...design, change: { ...design.change, found: { ...design.change.found, need: { load: 150, met: true, any: true } } } };
  assert.match(lastOf(flowWords(flow(PLAIN, [], { steps: [asked] }))), /a pull of 150 N\/mm asked of the bond/);
  assert.match(lastOf(flowWords(flow({ ...PLAIN, joint: { ...PLAIN.joint, applied: { load: -250 } } }, [], { steps: [asked] }))), /a push of 250 N\/mm and a push of 150 N\/mm asked of the bond/);
});

test("a message worked in two plans names both joints, and a bond laid out in one material says that it has values of its own", () => {
  const loaded: Kept = { ...PLAIN, joint: { ...PLAIN.joint, applied: { load: 120 } } }, weak: Kept = { ...PLAIN, joint: { ...PLAIN.joint, applied: { load: 90 }, adhesives: PLAIN.joint.adhesives.map((a) => ({ ...a, shear_strength: 17 })) } }, one = flow(loaded, ["limit"]), two = flow(weak, ["limit"]);
  const line = lastOf(flowsWords([one, two])), strength = PLAIN.joint.adhesives[0].shear_strength;
  assert.match(line, new RegExp(`${strength} MPa or 17 MPa for .* in shear`)); assert.match(line, /a pull of 120 N\/mm or a pull of 90 N\/mm/);
  assert.match(lastOf(flowsWords([flow(PLAIN, ["limit"]), two])), /, and no stated load or a pull of 90 N\/mm and no in-plane shear, as/);
  assert.deepEqual(flowsWords([one]), flowWords(one));
  assert.equal(flowsWords([]), null);
  const design = read("planner/joint-design.json").design.plan.steps.find((s: { tool: string }) => s.tool === "design"), found = design.change.found;
  const single = { ...design, change: { ...design.change, found: { ...found, options: found.options.filter((o: { name: string }) => o.name === found.options[0].name) } } };
  assert.match(lastOf(flowWords(flow(PLAIN, [], { steps: [single] }))), /and on the values stated for each material tried/);
});

test("the line names a load asked of a bond by the kind its limit is of, and one kept from before the kind was told apart gets no yes", () => {
  const step = read("planner/joint-design.json").design.plan.steps.find((s: { tool: string }) => s.tool === "design"), sheared = { ...PLAIN, joint: { ...PLAIN.joint, applied: { shear: 120 } }, report: { ...PLAIN.report, loading: "shear" } } as Kept;
  const asked = (kind?: string) => ({ ...step, change: { ...step.change, found: { ...step.change.found, need: { load: 120, met: true, any: true, ...(kind ? { kind } : {}) } } } });
  const said = (kept: Kept, kind?: string) => flowWords(flow(kept, [], { steps: [asked(kind)] }))!;
  assert.match(lastOf(said(sheared, "shear")), / and an in-plane shear of 120 N\/mm asked of the bond and no pull or push, as the model has them/); // one load, named once
  assert.doesNotMatch(lastOf(said(sheared, "shear")), /120 N\/mm of in-plane shear/);
  assert.match(lastOf(said(PLAIN, "load")), /a pull of 120 N\/mm asked of the bond/);
  assert.match(said(sheared, "shear").words, / is above the 120 N\/mm /);
  assert.ok(!/ is above the /.test(said(sheared).words) && /held against the limit in in-plane shear alone, so nothing is said of it here/.test(said(sheared).words));
  assert.doesNotMatch(lastOf(said(sheared)), /a pull of/);
});

test("the kind of load that nothing here has is said to be missing, whatever a message said of it", () => {
  const at = (applied: JointTable["applied"], more: Partial<Parameters<typeof standsOn>[0]> = {}, joint: object = {}) => standsOn({ joints: [{ ...PLAIN.joint, applied, ...joint } as JointTable], ...more }, 1.6, true);
  // a pull and a shear of the same size, of which the plan read one: the line shows which
  assert.match(at({ load: 200 }), /a pull of 200 N\/mm and no in-plane shear, as/);
  assert.match(at({ shear: 200 }), /200 N\/mm of in-plane shear and no pull or push, as/);
  assert.match(at(undefined, { need: [{ load: 200, unit: "N/mm" }] }), /a pull of 200 N\/mm asked of the bond and no in-plane shear, as/);
  // and no kind is said to be missing that is on the joint, held on it or compared
  for (const said of [at({ load: 200, shear: 50 }), at({ load: 200 }, {}, { held: [{ shear: 50 }] }), at({ load: 200 }, {}, { held: [{ shear_share: 0.4 }] }), at({ load: 200 }, { varied: [{ name: "the in-plane shear", path: "applied.shear" }] }), at({ load: 200 }, { need: [{ load: 90, unit: "N/mm", shear: true }] }), at(undefined)])
    assert.doesNotMatch(said, /and no (?:in-plane shear|pull or push)/);
});
