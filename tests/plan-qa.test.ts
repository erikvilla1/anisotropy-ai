import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { qaNote, qaReady, readQa } from "../lib/plan-qa";
import { readFields, type Fields, type JobStatus } from "../lib/studio-api";
import { bannedIn } from "../lib/studio-copy";

// The QA step of a plan (ADR-0144): the result's own checks read into pass, warning or stop, with the evidence named, no number computed.
const read = (path: string) => JSON.parse(readFileSync(path, "utf8"));
const coupon = readFields(read("tests/fixtures/studio/fields.json"));
const plate = readFields(read("tests/fixtures/studio-plate/fields.json"));
const done = read("tests/fixtures/studio/job-done.json") as JobStatus;
const lines = (reading: ReturnType<typeof readQa>) => Object.fromEntries(reading.checks.map((c) => [c.id, `${c.verdict}: ${c.line}`]));
const withSummary = (fields: Fields, summary: Record<string, unknown>): Fields => ({ ...fields, summary: { ...fields.summary, ...summary } as Fields["summary"] });

test("the coupon's result: the reference solver agrees, the mesh study settled but for the answer's own R, the forces balance, read in the gauge section", () => {
  const qa = readQa(done, coupon);
  assert.deepEqual(lines(qa), {
    reference: "pass: Verified against reference solver: 57 of 57 values agree",
    mesh: "warning: Mesh study: the reaction, the gauge strain and the gauge ply stresses changed by less than 1 %; the first-ply failure R is still moving",
    equilibrium: "pass: Equilibrium: reaction 16220 N, out of balance by 1.599 × 10⁻⁹ N",
    place: "pass: Read in the gauge section, at least 6.25 mm from each tab line; an earlier failure at a grip edge, R = 1.013, is reported apart: stress there grows with a finer mesh",
  });
  assert.equal(qa.verdict, "warning");
  assert.equal(qa.headline, "Pass with a warning");
  assert.match(qaNote(qa), /^Pass with a warning\. Mesh study: /);
});

test("an open-hole coupon's mesh study names the far field and the hole's own values, and says which still move (ADR-0068 amendment 1)", () => {
  const study = coupon.summary.convergence!;
  const holed = (hole: Record<string, boolean>) => withSummary(coupon, { convergence: { ...study, steps: "coarser",
    settled: { ...study.settled!, fpf: true, fpf_gauge: true, ...hole } } });
  const settled = readQa(done, holed({ hole_kt: true, hole_edge: true, hole_across: true })).checks.find((c) => c.id === "mesh")!;
  assert.deepEqual([settled.verdict, settled.line], ["pass", "Mesh study: the reaction, the far-field strain, the far-field ply stresses, the hole's concentration factor, "
    + "the stress around the hole's edge and the stress across the width beside the hole changed by less than 1 %"]);
  const moving = readQa(done, holed({ hole_kt: true, hole_edge: true, hole_across: false })).checks.find((c) => c.id === "mesh")!;
  assert.deepEqual([moving.verdict, moving.line], ["warning", "Mesh study: the stress across the width beside the hole still moving by 1 % or more"]);
});

test("the plate's result: no second solver and no mesh study yet are warnings, the forces balance, and no answer means no place to read", () => {
  const qa = readQa({ result: null }, plate);
  assert.deepEqual(qa.checks.map((c) => [c.id, c.verdict]), [["reference", "warning"], ["mesh", "warning"], ["equilibrium", "pass"]]);
  assert.equal(qa.checks[0].line, "Reference solver: no second solver checked this result");
  assert.equal(qa.checks[1].line, "Mesh study: not studied, these values come from one mesh; the automatic mesh study refines gripped in-plane coupons only");
  assert.match(qa.checks[2].line, /^Equilibrium: reaction 100 N, out of balance by /);
  assert.equal(qa.headline, "Pass with 2 warnings");
});

test("a bending coupon's mesh study is its run's study of the mesh, not the table's note that it covers gripped coupons only", () => {
  const bend = JSON.parse(readFileSync("tests/fixtures/studio-bending/bend-studies.json", "utf8"));
  const notCovered = { ...coupon.summary.convergence!, studied: false, reason: "these values come from one mesh; the automatic mesh study refines gripped in-plane coupons only" };
  const settled = readQa(done, withSummary(coupon, { convergence: notCovered, bend_study: bend.settled })).checks.find((c) => c.id === "mesh")!;
  assert.deepEqual([settled.verdict, settled.line], ["pass", "Mesh study: the mesh was refined until the answer and the force on the loading nose settled: 5 meshes, from 180 to 5016 elements, within an estimated 0.4199 %"]);
  const open = readQa(done, withSummary(coupon, { convergence: notCovered, bend_study: bend.unsettled })).checks.find((c) => c.id === "mesh")!;
  assert.equal(open.verdict, "warning");
  assert.match(open.line, /^Mesh study: the mesh was refined to the finest the element limit allows \(6 meshes, from 180 to 1080 elements\) and the answer and the force on the loading nose did not both settle/);
});

test("a plate's mesh study is its run's study of the mesh, in its own words; at a corner of the supports it is a warning that says why (ADR-0030 amendment 17)", () => {
  const notCovered = { ...coupon.summary.convergence!, studied: false, reason: "these values come from one mesh; the automatic mesh study refines gripped in-plane coupons only" };
  const mesh = { size: 4.938, nx: 40, ny: 40, elements: 1600 }, first = { size: 25, nx: 8, ny: 8, elements: 64 };
  const series = [{ size: 7.407, elements: 784, factor: 2.0012, deflection: 14.992 }, { size: 4.938, elements: 1600, factor: 1.9982, deflection: 14.996 }];
  const study = { on: "factor", settled: true, corner: false, where: null, left: 0.0043, left_each: { answer: 0.0043, deflection: 0.00029 }, mark: 0.005,
    mesh, first, meshes: 5, at_the_limit: false, most: 40000, series };
  const settled = readQa(done, withSummary(plate, { convergence: notCovered, plate_study: study })).checks.find((c) => c.id === "mesh")!;
  assert.deepEqual([settled.verdict, settled.line], ["pass", "Mesh study: the mesh was refined until the answer and the plate's largest deflection settled: 5 meshes, from 64 to 1600 elements, within an estimated 0.43 %"]);
  const corner = readQa(done, withSummary(plate, { convergence: notCovered, plate_study: { ...study, settled: false, corner: true, at_the_limit: true } }))
    .checks.find((c) => c.id === "mesh")!;
  assert.equal(corner.verdict, "warning");
  assert.match(corner.line, /^Mesh study: the mesh was refined to the finest the element limit allows \(5 meshes, from 64 to 1600 elements\): the plate's largest deflection settled, but the answer keeps falling at a corner of the supports/);
});

test("a result whose forces do not balance stops the plan; a slight imbalance is a warning", () => {
  const off = readQa(done, withSummary(coupon, { equilibrium_residual: 50 }));
  assert.equal(off.verdict, "stop");
  assert.equal(off.headline, "Stop: the result does not hold up");
  assert.equal(qaNote(off), "Stop: the result does not hold up. Equilibrium: reaction 16220 N, out of balance by 50 N.");
  assert.equal(readQa(done, withSummary(coupon, { equilibrium_residual: 1 })).checks.find((c) => c.id === "equilibrium")?.verdict, "warning");
  const unloaded = readQa(done, withSummary(coupon, { reaction: { ...coupon.summary.reaction, value: 0 } }));
  assert.equal(unloaded.checks.find((c) => c.id === "equilibrium")?.line, "Equilibrium: no reaction to balance the loads against");
});

test("a reference solver that differs, an earlier failure away from a grip and a first failure at a held edge are each named", () => {
  const differs = readQa({ result: "50 of 57 recorded values agree with the reference" }, coupon);
  assert.equal(differs.checks[0].verdict, "warning");
  assert.equal(differs.checks[0].line, "Reference solver check: 50 of 57 values agree");
  const verdict = coupon.summary.verdict!;
  const elsewhere = readQa(done, withSummary(coupon, { verdict: { ...verdict, outside_earlier: { ...verdict.outside_earlier!, touches_grip: false, near_tab: false } } }));
  assert.equal(elsewhere.checks.find((c) => c.id === "place")?.verdict, "warning");
  const corner = readQa(done, withSummary(coupon, { verdict: { ...verdict, basis: "whole", outside_earlier: null }, fpf: { ...coupon.summary.fpf, [verdict.earliest]: { ...coupon.summary.fpf[verdict.earliest], touches_grip: true } } }));
  assert.equal(corner.checks.find((c) => c.id === "place")?.verdict, "warning");
});

test("a plate's first failure where a held edge meets a free one, or at a held edge, is a warning in the words of the answer card (ADR-0108 amendment 6)", () => {
  // the strip clamped at one end and pulled: answered over its whole model, as on main, its first failure in the element at a clamped corner
  const strip = readFields(read("tests/fixtures/studio-plate-clamped/fields.json"));
  assert.deepEqual(readQa(done, strip).checks.find((c) => c.id === "place"), { id: "place", verdict: "warning",
    line: "Read in the whole model; the first failure is where a held edge meets a free one: the stress there has no single value and keeps changing with the mesh, so this number depends on the mesh and the real support decides" });
  // the clamped plate under pressure, its shape followed, fails first beside a clamped edge: it bends, so the stress there is finite
  const followed = readFields(read("tests/fixtures/studio-followed/fields.json"));
  const edge = readQa(done, followed).checks.find((c) => c.id === "place")!;
  assert.deepEqual(edge, { id: "place", verdict: "warning",
    line: "Read in the whole model; the first failure is at a held edge, where the stress changes as the mesh is refined: solve again with a smaller element size before relying on it" });
  for (const line of [edge.line, readQa(done, strip).checks.find((c) => c.id === "place")!.line]) assert.doesNotMatch(line, /grip|without limit|grows|away from/);
  // the same plate solved linear fails first at its middle, which touches no held node: nothing to warn of
  const linear = readFields(read("tests/fixtures/studio-followed/linear-fields.json"));
  assert.deepEqual(readQa(done, linear).checks.find((c) => c.id === "place"), { id: "place", verdict: "pass", line: "Read in the whole model" });
  // the marks alone decide: the first failure's marks taken off, it passes
  const earliest = strip.summary.verdict!.earliest;
  const unmarked = withSummary(strip, { fpf: { ...strip.summary.fpf, [earliest]: { ...strip.summary.fpf[earliest], touches_held: false, at_held_corner: false } } });
  assert.equal(readQa(done, unmarked).checks.find((c) => c.id === "place")?.verdict, "pass");
});

test("the QA waits for the run to end and the mesh study it wrote; no line names a tool or a vendor", () => {
  assert.equal(qaReady({ state: "running", outputs: { fields: "f" } }, coupon), false);
  assert.equal(qaReady({ state: "done", outputs: { fields: "f" } }, null), false);
  assert.equal(qaReady({ state: "done", outputs: { fields: "f", convergence: "c" } }, withSummary(coupon, { convergence: null })), false);
  assert.equal(qaReady({ state: "done", outputs: { fields: "f", convergence: "c" } }, coupon), true);
  assert.equal(qaReady({ state: "done", outputs: { fields: "f" } }, plate), true);
  for (const qa of [readQa(done, coupon), readQa({ result: null }, plate)]) {
    for (const c of qa.checks) assert.deepEqual(bannedIn(c.line), [], c.line);
    assert.deepEqual(bannedIn(qaNote(qa)), []);
  }
});
