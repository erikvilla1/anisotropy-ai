import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readPartDamageJob, readPlanOutput, type PartSetup } from "../lib/studio-api";
import { changesOf, keptRuns, loadsBefore, MOST_RUNS, readRuns, unsolvedChange, withRun, type DamageRun, type RunRead } from "../lib/part-changes";
import { loadShown, readDamageAsk, said, stateOf, type PartDamageAsk, type PartDamageJob } from "../lib/part-damage";

// The list of changes of a damaged part (ADR-0237 amendment 3), on the API's own answer of a plate asked for in inches with a hole right
// through it. The later runs are that answer with values changed by hand, to hold what the list says of two runs: they are no solves.
const fixture = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}.json`, "utf8"));
const RAW = fixture("part-page/part-damage-inches").done;
const SETUP = fixture("planner/part-approve-damage").setup as PartSetup;
const ASKED = readDamageAsk(readPlanOutput(fixture("planner/part-plan-damage")).steps.find((s) => s.tool === "damage")!.damage) as PartDamageAsk;
const clone = <T>(v: T): T => JSON.parse(JSON.stringify(v));
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const answer = (id: string, change: (result: any) => void = () => undefined): PartDamageJob => { const raw = clone(RAW); raw.job_id = id; change(raw.result); return readPartDamageJob(raw); };
const run = (job: string, now: PartDamageJob | null, more: Partial<DamageRun> = {}): Omit<RunRead, "n"> => ({ job, now, asked: ASKED, inches: true, reference: { value: 1, unit: "lbf", per_length: false },
  setup: SETUP, sizes: null, at: "2026-12-27T03:00:00.000Z", ask: "work the damage", ...more });
const runsOf = (...given: Omit<RunRead, "n">[]): RunRead[] => given.reduce<RunRead[]>((all, r) => withRun(all, r), []);
const FIRST = answer("a");
const load = (job: PartDamageJob, is: "undamaged" | "damaged" | "repaired") => said(loadShown(stateOf(job.result!, is)!.carries, { reference: { value: 1, unit: "lbf", per_length: false }, inches: true }));

test("the first run says what it was worked on and its own loads, with nothing before it", () => {
  const [first] = changesOf(runsOf(run("a", FIRST)));
  assert.equal(first.state, "solved");
  assert.equal(first.against, null);
  assert.equal(first.seconds, FIRST.result!.seconds);
  assert.deepEqual(first.sizes.map((r) => r.id), ["damage", "patch", "layup", "material", "mesh"]);
  assert.deepEqual(first.loads.slice(0, 3).map((r) => r.is), [load(FIRST, "undamaged"), load(FIRST, "damaged"), `up to ${load(FIRST, "repaired")}`]);
  assert.ok([...first.sizes, ...first.loads].every((r) => r.was === null));
});

test("a later run names only what differs, its loads beside the ones before, each its own answer's", () => {
  const wider = answer("b", (r) => { r.patch.across_mm *= 1.1; r.states[2].carries.factor *= 0.9; });
  const changes = changesOf(runsOf(run("a", FIRST), run("b", wider)));
  assert.deepEqual(changes[1].sizes.map((r) => r.id), ["patch"]);
  assert.deepEqual(changes[1].notes, []);
  const longer = changesOf(runsOf(run("a", FIRST), run("b", answer("b", (r) => { r.patch.step_length_mm = 25.4; r.patch.adhesive.thickness_mm = 0.3; }))))[1].notes;
  assert.match(longer.join(), /^The patch's step length went from .* to 1 in \(25\.4 mm\) and adhesive changed\.$/);
  const patched = changes[1].loads.find((r) => r.id === "repaired")!;
  assert.deepEqual([patched.was, patched.is], [`up to ${load(FIRST, "repaired")}`, `up to ${load(wider, "repaired")}`]);
  assert.equal(changes[1].loads.find((r) => r.id === "damaged")!.was, null);
  assert.deepEqual([...loadsBefore(changes, "b").keys()], ["repaired"]);
  assert.equal(loadsBefore(changes, "a").size, 0);
});

test("a run that failed has no loads and says why, and the next is held against the last one solved", () => {
  const failed: PartDamageJob = { ...FIRST, job_id: "b", state: "failed", result: null, problem: "The patch does not fit there" };
  const changes = changesOf(runsOf(run("a", FIRST), run("b", failed), run("c", answer("c", (r) => { r.states[1].carries.factor *= 1.2; }))));
  assert.deepEqual([changes[1].state, changes[1].loads, changes[1].says], ["unsolved", [], "The patch does not fit there."]);
  assert.equal(changes[2].against, 1);
  const working = changesOf(runsOf(run("a", { ...FIRST, state: "running", stage: "mesh", result: null }), run("b", null)));
  assert.deepEqual(working.map((c) => [c.state, c.says, c.loads.length]), [["working", "Meshing the part", 0], ["working", "Reading its answer", 0]]);
});

test("a suggested patch made another way is said with the answer's own reason, and a stated one is not", () => {
  const before = answer("a", (r) => { r.patch.plies_per_step = 1; r.patch.suggested.steps = "one ply to a step"; });
  const thick = (suggested: boolean) => answer("b", (r) => {
    r.patch.plies_per_step = [1, 2]; r.patch.steps = 2; r.patch.each_step = r.patch.each_step.slice(0, 2);
    if (suggested) r.patch.suggested.steps = "2 plies to a step, so that 21 plies take no more than 20 steps"; else delete r.patch.suggested.steps;
  });
  const notes = (job: PartDamageJob) => changesOf(runsOf(run("a", before), run("b", job)))[1].notes.join(" ");
  assert.match(notes(thick(true)), /became 2 steps of 1 to 2 plies \(2 plies to a step, so that 21 plies take no more than 20 steps\)\. Thicker steps put more load on each ledge/);
  assert.doesNotMatch(notes(thick(false)), /Nobody stated/);
});

test("loads that changed, plies that changed order and a change not solved are each said", () => {
  const turned = clone(SETUP); turned.regions[0].plies[0].angle_degrees += 5;
  const pulled = clone(SETUP) as PartSetup & { loads: unknown[] }; pulled.loads = [];
  const note = (setup: PartSetup) => changesOf(runsOf(run("a", FIRST), run("b", answer("b"), { setup })))[1].notes;
  assert.deepEqual(note(turned), ["The order, the angles or the thickness of some plies changed."]);
  assert.deepEqual(note(pulled), ["The loads of the setup changed, so the two runs' loads are not of the same loading."]);
  const runs = runsOf(run("a", FIRST, { sizes: { width_mm: 100 } }));
  assert.equal(unsolvedChange(runs, SETUP, { width_mm: 100 }), null);
  assert.equal(unsolvedChange(runs, turned, { width_mm: 120 }), "Changed since the last run and not solved: layup and width. No load here includes it.");
});

test("the model keeps which run and never its loads, the newest that fit, and reads them again", () => {
  let runs: RunRead[] = [];
  for (let k = 0; k < MOST_RUNS + 3; k += 1) runs = withRun(runs, run(`j${k}`, FIRST));
  const kept = keptRuns(runs);
  assert.deepEqual([kept.length, kept[0].n, kept.at(-1)!.n], [MOST_RUNS, 4, MOST_RUNS + 3]);
  assert.ok(kept.every((r) => !("now" in r)));
  assert.deepEqual(readRuns(clone(kept)), kept);
  assert.deepEqual(readRuns([{ ...kept[0], asked: null }, kept[1], { ...kept[2], reference: { value: "1" } }, "x"]).map((r) => r.n), [5]);
  assert.deepEqual(readRuns(undefined), []);
});

test("a patched load read beside a step's end says about, and loads that read high say so by their run (ADR-0237 amendment 7)", () => {
  type Raw = { step_rows?: string; states: { settle?: { settled: boolean; moves: number }; adhesive: { factor: number } | null; carries: { factor: number; beside_step?: boolean } }[] };
  // the adhesive still elastic at the load carried, so that load is no "up to"
  const elastic = (r: Raw) => { r.states[2].adhesive!.factor = 2 * r.states[2].carries.factor; };
  const fine = (r: Raw) => { r.step_rows = "The first row of elements at a step's end follows its plies."; };
  const beside = answer("b", (r) => { fine(r); elastic(r); r.states[2].carries.beside_step = true; });
  const patched = (job: PartDamageJob) => changesOf(runsOf(run("a", job)))[0].loads.find((l) => l.id === "repaired")!.is;
  assert.equal(patched(beside), `about ${load(beside, "repaired")}`);
  assert.equal(patched(answer("b", (r) => { fine(r); elastic(r); })), load(beside, "repaired"));
  assert.equal(patched(answer("b", fine)), `up to ${load(FIRST, "repaired")}`);

  const settled = answer("b", (r) => { fine(r); r.states[2].carries.factor *= 0.9; }), moving = answer("c", (r) => { fine(r); r.states[2].settle = { settled: false, moves: 0.0932 }; });
  const [old, now, last] = changesOf(runsOf(run("a", FIRST), run("b", settled), run("c", moving)));
  assert.match(old.high!, /^The loads with the patch can read far too high/);
  assert.equal(now.high, null);
  assert.match(last.high!, /has not settled: it still moves by 9\.3 %/);
  assert.deepEqual([old.apart, now.apart, last.apart], [false, true, false]);
  assert.ok(now.notes.includes("Run 1 was solved on a coarser mesh where a step ends, so part of the difference between the two runs' loads comes from the mesh and not from the change."));
  assert.deepEqual(last.notes, []);
  assert.equal(loadsBefore([old, now], "b").size, 0, "the card strikes through no load read on another mesh");
  assert.deepEqual([...loadsBefore([old, now, last], "c").keys()], ["repaired"]);
});
