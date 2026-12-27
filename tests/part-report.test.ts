import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readPartDamageJob, readPlanOutput, type PartMap, type PartSetup } from "../lib/studio-api";
import { withRun, type DamageRun, type RunRead } from "../lib/part-changes";
import { loadShown, readDamageAsk, said, stateOf, type PartDamageAsk, type PartDamageJob } from "../lib/part-damage";
import { partReport, runsWords, tablesOf } from "../lib/part-report";
import { setupRows } from "../lib/part-page";

// The report of a damaged part (ADR-0237 amendment 4), on the API's own answer of a plate with a hole right through it. The later runs are
// that answer with values changed by hand, to hold whose number stands where: they are no solves.
const fixture = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}.json`, "utf8"));
const RAW = fixture("part-page/part-damage-inches").done;
const SETUP = fixture("planner/part-approve-damage").setup as PartSetup;
const ASKED = readDamageAsk(readPlanOutput(fixture("planner/part-plan-damage")).steps.find((s) => s.tool === "damage")!.damage) as PartDamageAsk;
const LBF = { value: 1, unit: "lbf", per_length: false };
const clone = <T>(v: T): T => JSON.parse(JSON.stringify(v));
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const answer = (id: string, change: (result: any) => void = () => undefined): PartDamageJob => { const raw = clone(RAW); raw.job_id = id; change(raw.result); return readPartDamageJob(raw); };
const run = (job: string, now: PartDamageJob | null, more: Partial<DamageRun> = {}): Omit<RunRead, "n"> => ({ job, now, asked: ASKED, inches: true, reference: LBF,
  setup: SETUP, sizes: null, at: "2026-12-27T03:00:00.000Z", ask: `work ${job}`, ...more });
const runsOf = (...given: Omit<RunRead, "n">[]): RunRead[] => given.reduce<RunRead[]>((all, r) => withRun(all, r), []);
const report = (runs: RunRead[], more: Partial<Parameters<typeof partReport>[0]> = {}) => partReport({ runs, setup: SETUP, sizes: null, sources: {}, map: null, file: "panel.STEP", ...more });
const FIRST = answer("a");
const failed: PartDamageJob = { ...FIRST, job_id: "b", state: "failed", result: null, problem: "The patch does not fit there" };
const load = (job: PartDamageJob, is: "undamaged" | "damaged" | "repaired") => said(loadShown(stateOf(job.result!, is)!.carries, { reference: LBF, inches: true }));

test("nothing is reported while no run is solved", () => {
  assert.equal(report([]), null);
  assert.equal(report(runsOf(run("a", null), run("b", failed))), null);
});

test("each run's column holds its own answer's loads, and the last solved run is the one reported", () => {
  const weaker = answer("b", (r) => { r.states[1].carries.factor *= 0.5; r.states[2].carries.factor *= 0.7; r.states[2].elements += 7; });
  const r = report(runsOf(run("a", FIRST), run("b", weaker)))!;
  assert.deepEqual([r.run, r.title, r.stands], [2, "Damage and repair of panel", []]);
  for (const [i, job] of [FIRST, weaker].entries()) {
    const v = r.columns[i].values!;
    assert.deepEqual([v.undamaged, v.damaged, v.repaired], [load(job, "undamaged"), load(job, "damaged"), `up to ${load(job, "repaired")}`]);
    assert.equal(v.mesh, `${stateOf(job.result!, "repaired")!.elements.toLocaleString("en-US")} elements`);
  }
  assert.equal(r.result, weaker.result);
  assert.ok(r.answer.heading.includes(load(weaker, "damaged")));
});

test("a run that failed or still works has no number and is said before any", () => {
  const r = report(runsOf(run("a", FIRST), run("b", failed), run("c", { ...FIRST, state: "running", stage: "mesh", result: null })))!;
  assert.equal(r.run, 1);
  assert.deepEqual(r.columns.map((c) => c.values === null), [false, true, true]);
  assert.deepEqual(r.stands, ["Run 2 was asked for after it and was not solved. The patch does not fit there. No load here includes it.",
    "Run 3 was asked for after it and is not solved yet. Meshing the part. No load here includes it."]);
  assert.deepEqual([r.runs[1].seconds, r.runs[1].elements, r.runs[1].says], [null, null, "The patch does not fit there."]);
});

test("a change not solved is said, and the setup printed is the one the run was started on", () => {
  const now = clone(SETUP); now.regions[0].plies[0].angle_degrees += 5;
  const id = SETUP.regions[0].id, support = SETUP.supports[0].id;
  const sources = { [id]: { source: "said" as const, quote: "turn the first ply" }, [support]: { source: "agent" as const, quote: null } };
  const r = report(runsOf(run("a", FIRST)), { setup: now, sources })!;
  assert.deepEqual(r.stands, ["Changed since the last run and not solved: layup. No load here includes it."]);
  const row = r.setup.find((x) => x.id === id)!;
  assert.ok(row.is.startsWith(setupRows(SETUP, null).regions[0].layup));
  assert.equal(row.from, null, "the words of a later change are not the reported run's");
  assert.equal(r.setup.find((x) => x.id === support)!.from, "The assistant, approved by you");
  assert.equal(report(runsOf(run("a", FIRST)), { sources })!.setup.find((x) => x.id === id)!.from, "You: “turn the first ply”");
  const after = report(runsOf(run("a", FIRST), run("b", failed)), { setup: now })!;
  assert.match(after.stands.at(-1)!, /^Not solved since the change of layup\./);
});

test("every value nobody stated, every basis and every limit of each run is there once, with its runs", () => {
  const other = answer("b", (r) => { r.patch.suggested = { steps: "2 plies to a step" }; r.basis = [...r.basis.slice(1), "A line of this run alone."]; r.patch.adhesive.thickness_mm = 0.3; });
  const r = report(runsOf(run("a", FIRST), run("b", other)))!;
  const lines = r.assumed.flatMap((g) => g.lines.map((l) => ({ ...l, group: g.id })));
  const has = (text: string, runs: number[]) => assert.deepEqual(lines.filter((l) => l.text.toLowerCase().includes(text.toLowerCase())).map((l) => l.runs), [runs], text);
  for (const why of Object.values(FIRST.result!.patch!.suggested)) has(why, [1]);
  has("2 plies to a step", [2]);
  has("A line of this run alone.", [2]);
  has(FIRST.result!.basis[0], [1]);
  has(FIRST.result!.basis[1], [1, 2]);
  assert.equal(lines.filter((l) => l.group === "adhesive").length, 2);
  assert.deepEqual(r.notWorked, FIRST.result!.notWorked.map((text) => ({ text, runs: [1, 2] })));
});

test("a criterion nobody stated is said as that, and the runs are named in few words", () => {
  const plain = clone(SETUP) as PartSetup; delete plain.criterion;
  const line = (setup: PartSetup) => report(runsOf(run("a", FIRST, { setup })))!.assumed.find((g) => g.id === "criterion")!.lines[0].text;
  assert.match(line(plain), /: no criterion was stated\.$/);
  assert.match(line({ ...plain, criterion: "tsai_wu" } as PartSetup), /, as stated in the setup\.$/);
  assert.deepEqual([[4], [1, 2], [1, 2, 3], [1, 2, 4]].map(runsWords), ["run 4", "runs 1 and 2", "runs 1 to 3", "runs 1, 2 and 4"]);
  assert.deepEqual(tablesOf(report(runsOf(run("a", FIRST), run("b", FIRST), run("c", FIRST), run("d", FIRST)))!.columns).map((t) => t.map((c) => c.n)), [[1, 2, 3], [4]]);
});

test("the report keeps every warning the details give, with the values nobody stated: near the supports, by hand, the side and Poisson's ratio", () => {
  const near = answer("a", (r) => { r.states[0].near_supports = { ...r.states[0].carries, factor: r.states[0].carries.factor * 0.7 }; r.patch.adhesive.poisson = 0.35; r.patch.hand = { elastic_limit_N_per_mm: 500 }; });
  const r = report(runsOf(run("a", near), run("b", answer("b", (x) => { x.patch.adhesive.poisson = 0.35; for (const state of x.states) delete state.near_supports; }))))!;
  assert.equal(r.near, null, "the reported run has none");
  const lines = (id: string) => r.assumed.find((g) => g.id === id)?.lines ?? [];
  assert.equal(lines("near").length, 1);
  assert.deepEqual(lines("near")[0].runs, [1]);
  assert.ok(lines("near")[0].text.includes(said(loadShown(stateOf(near.result!, "undamaged")!.near!, { reference: LBF, inches: true }))));
  assert.match(lines("adhesive")[0].text, /Poisson's ratio 0\.35, assumed: nobody stated it\.$/);
  const first = report(runsOf(run("a", near)))!;
  assert.ok(first.near?.startsWith("Read away from the supports") && first.hand?.startsWith("A slice through the middle worked by hand"));
  assert.match(first.answer.sizes!, /cut from side [AB]/);
  assert.ok(first.setup.some((x) => x.id === "place" && x.is.includes("centred at x")));
  assert.equal(first.rows.find((x) => x.id === "repaired")!.name, "With the patch, if the bond holds");
});

test("the supports and the loads printed are the run's own too, not the page's present ones", () => {
  const now = clone(SETUP) as PartSetup; now.supports = []; now.loads = [];
  const then = setupRows(SETUP, null), printed = report(runsOf(run("a", FIRST)), { setup: now })!.setup;
  for (const x of [...then.supports, ...then.loads]) assert.ok(printed.some((p) => p.id === x.id && p.is.includes(x.on)), x.id);
});

test("what nobody stated is printed with its value: the side cut from, the patch's plies and each material as the run took it", () => {
  const values = { E1: 158510, E2: 8963, G12: 4688, G13: 4688, G23: 2987.7, F1t: 2559, F1c: 1732, F2t: 64, F2c: 286, F6: 91 };
  const kept = (id: string, change: (result: any) => void) => answer(id, (r) => { r.patch.suggested.cut_from = "either side will do"; r.materials = [{ id: "im7-8552", name: "IM7 / 8552", nu12: 0.316, values_MPa: values, assumed: ["G13", "G23"], source: "A test report · 2019", strength_basis: { F1t: "Normalized mean", F6: "Measured mean, at 5 % strain" } }]; change(r); });
  const first = kept("a", (r) => { r.patch.cut_from = "side_a"; }), second = kept("b", (r) => { r.patch.cut_from = "side_b"; r.patch.cover = null; });
  const made = report(runsOf(run("a", first), run("b", second)))!, of = (id: string) => made.assumed.find((g) => g.id === id)!.lines.map((l) => JSON.stringify(l));
  assert.ok(of("chosen").some((l) => l.includes("side A. Either side will do")) && of("chosen").some((l) => l.includes("side B. Either side will do")));
  assert.ok(of("chosen").some((l) => l.includes("the same material and angles as the plies cut out, with no cover ply over them")));
  const material = of("material").join(" ");
  for (const said of ["IM7 / 8552, the values held in the library, in MPa: E1 158,510, E2 8,963, G12 4,688, with Poisson's ratio 0.316.", "Assumed, as nobody stated them and this record gives none: G13 4,688, taken as G12; G23 2,987.7, taken as a third of E2.",
    "A mean is not a design allowable. Source: A test report · 2019.", "along the fibers in tension 2,559 (normalized mean), in compression 1,732, across them in tension 64, in compression 286, in shear 91 (measured mean, at 5 % strain)."]) assert.ok(material.includes(said), material);
});

test("the setup says which way 0 degrees runs, which face side A is, and that the plies are listed from it", () => {
  const id = answer("a").result!.damage.wall, setup = clone(SETUP);
  const map = (along: boolean) => ({ kind: { says: "a panel" }, walls: [{ id, normal: [0, 0, 2], side_a: { along_normal: along } }] }) as unknown as PartMap;
  const row = (r: string, more: Parameters<typeof report>[1], zero = [0, 1, 0]) => { setup.regions[0].zero_degrees = zero; return report(runsOf(run("a", FIRST, { setup })), { setup, ...more })!.setup.find((x) => x.id === r)?.is; };
  const layup = setup.regions[0].id;
  assert.match(row(layup, {})!, /read as listed from side A\. 0° runs along \+y in the file's axes, and an angle turns right-handed about the way out of side A$/);
  assert.match(row(layup, {}, [0, -2, 0])!, /0° runs along −y /);
  assert.match(row(layup, {}, [3, 4, 0])!, /0° runs along \(0\.6, 0\.8, 0\) /);
  assert.equal(row("side", { map: map(true) }), `The side of ${id} that faces +z in the file's axes`);
  assert.equal(row("side", { map: map(false) }), `The side of ${id} that faces −z in the file's axes`);
  assert.equal(row("side", {}), undefined, "with no map of the part no side is guessed");
});

test("loads that read high are said above the report's first number and by their own run, with the first ply's crack in the page's words (ADR-0237 amendment 7)", () => {
  const settled = answer("b", (r) => { r.step_rows = "The first row of elements at a step's end follows its plies."; r.states[2].starts.beside_step = true; });
  const old = report(runsOf(run("a", FIRST)))!, now = report(runsOf(run("a", FIRST), run("b", settled)))!;
  assert.match(old.high!, /^The loads with the patch can read far too high/);
  assert.equal(now.high, null, "the reported run was worked since");
  assert.deepEqual(now.runs.map((r) => r.high === null), [false, true]);
  assert.match(now.runs[1].notes.join(" "), /^Run 1 was solved on a coarser mesh where a step ends/);
  assert.match(now.answer.crack!, /cracks .*at about .* That load is an estimate/);
});
