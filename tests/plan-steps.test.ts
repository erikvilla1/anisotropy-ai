import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { planCase, planCount, planDrawing, planPastJobs, runCard, runLists, stepsToReport, stepViews, unreadBeside, type PlanProgress } from "../lib/plan-steps";
import { readPlanApproval, readPlanOutput, type JobStatus } from "../lib/studio-api";
import type { QaReading } from "../lib/plan-qa";

// A plan's steps as they tick off (ADR-0144): the server's at approval, the run as the page follows it, the QA and the answer the page carries.
const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
const studio = (name: string) => JSON.parse(readFileSync(`tests/fixtures/studio/${name}.json`, "utf8")) as JobStatus;
const proposed = readPlanOutput(planner("plan-proposed"));
const approval = readPlanApproval(planner("approve-running"));
const PASS: QaReading = { verdict: "pass", headline: "Pass", checks: [] };
const STOP: QaReading = { verdict: "stop", headline: "Stop: the result does not hold up", checks: [] };
const states = (views: { tool: string; state: string }[]) => Object.fromEntries(views.map((v) => [v.tool, v.state]));
const at = (p: Partial<PlanProgress>): PlanProgress => ({ approved: true, job: approval.job, qa: null, answer: null, ...p });

test("before approval every step is planned, each under its role, in the plan's order", () => {
  const views = stepViews(proposed, { approved: false, job: null, qa: null, answer: null });
  assert.ok(views.every((v) => v.state === "planned"));
  assert.deepEqual(views.map((v) => [v.n, v.role]), [[1, "Setup"], [2, "Setup"], [3, "Solver"], [4, "Solver"], [5, "QA"], [6, "Report"]]);
  assert.deepEqual(planCount(views), { done: 0, of: 6, ended: false });
});

test("once approved the setup and the check are done, and the run follows the job the server started", () => {
  const queued = stepViews(approval.plan, at({}));
  assert.deepEqual(states(queued), { hold: "done", force: "done", check: "done", run: "running", qa: "planned", answer: "planned" });
  assert.equal(queued.find((v) => v.tool === "run")?.note, "Queued");
  const running = stepViews(approval.plan, at({ job: studio("job-running") }));
  assert.equal(running.find((v) => v.tool === "run")?.state, "running");
  const done = stepViews(approval.plan, at({ job: studio("job-done") }));
  assert.deepEqual(states(done), { hold: "done", force: "done", check: "done", run: "done", qa: "running", answer: "planned" });
  assert.deepEqual(stepsToReport(done, {}), []); // the QA is reported once it is read, not while it reads
});

test("the QA and the answer tick off, each reported once it ends and the answer also as it starts", () => {
  const job = studio("job-done");
  const checked = stepViews(approval.plan, at({ job, qa: PASS }));
  assert.equal(checked.find((v) => v.tool === "qa")?.state, "done");
  assert.deepEqual(stepsToReport(checked, {}), [{ n: 5, state: "done", note: "Pass" }]);
  const asking = stepViews(approval.plan, at({ job, qa: PASS, answer: { state: "running", line: null } }));
  assert.deepEqual(stepsToReport(asking, { 5: "done" }), [{ n: 6, state: "running", note: null }]);
  const answered = stepViews(approval.plan, at({ job, qa: PASS, answer: { state: "done", line: "Yes, it holds at 2 kN." } }));
  assert.deepEqual(stepsToReport(answered, { 5: "done", 6: "running" }), [{ n: 6, state: "done", note: "Yes, it holds at 2 kN." }]);
  assert.deepEqual(stepsToReport(answered, { 5: "done", 6: "done" }), []);
  assert.deepEqual(planCount(answered), { done: 6, of: 6, ended: true });
});

test("a stopped run fails its step and skips the QA and the answer; a QA that stops skips the answer", () => {
  const stopped = { ...studio("job-running"), state: "stopped" as const };
  const views = stepViews(approval.plan, at({ job: stopped }));
  assert.deepEqual(states(views), { hold: "done", force: "done", check: "done", run: "failed", qa: "skipped", answer: "skipped" });
  assert.match(views.find((v) => v.tool === "run")?.note ?? "", /^The analysis stopped/);
  assert.deepEqual(stepsToReport(views, {}).map((r) => [r.n, r.state]), [[5, "skipped"], [6, "skipped"]]);
  const halted = stepViews(approval.plan, at({ job: studio("job-done"), qa: STOP }));
  assert.deepEqual([halted[4].state, halted[5].state], ["failed", "skipped"]);
  assert.equal(planCount(halted).ended, true);
});

test("a plan the server stopped at its check fails the check and skips the run", () => {
  const plan = { ...approval.plan, state: "stopped" as const, steps: approval.plan.steps.map((s) => (s.tool === "check" ? { ...s, state: "failed" as const, note: "Width: missing" }
    : s.tool === "run" ? { ...s, state: "planned" as const } : s)) };
  const views = stepViews(plan, at({ job: null }));
  assert.deepEqual(states(views), { hold: "done", force: "done", check: "failed", run: "skipped", qa: "skipped", answer: "skipped" });
  assert.equal(views.find((v) => v.tool === "check")?.note, "Width: missing");
});

test("the plan's supports and loads are drawn before anything applies, a pull by its sense along the edge's outward normal", () => {
  assert.deepEqual(planDrawing(proposed), {
    supports: [{ region: "Edge-Bottom", dofs: [1, 2, 3, 4, 5, 6] }],
    loads: [{ region: "Edge-Top", kind: "force", dof: 2, value: "2", unit: "kN" }],
  });
  const step = (change: Record<string, unknown>) => ({ ...proposed.steps[0], change: { action: "force", value: "2", unit: "kN", ...change } });
  const drawn = planDrawing({ steps: [step({ region: "Edge-Left", sense: "tension" }), step({ region: "Edge-Bottom", sense: "compression" }),
    step({ region: "Edge-Right", sense: "compression" }), step({ region: "Face", sense: "tension" }), step({ region: "Edge-Top", dof: 3, value: "-5" }),
    { ...proposed.steps[0], change: { action: "pressure", region: "Face", value: "0.01", unit: "MPa" } },
    { ...proposed.steps[0], change: { action: "row", key: "width", value: "30", unit: "mm" } }] });
  assert.deepEqual(drawn?.loads.map((l) => [l.region, l.kind, l.dof, l.value]), [["Edge-Left", "force", 1, "-2"], ["Edge-Bottom", "force", 2, "2"],
    ["Edge-Right", "force", 1, "-2"], ["Edge-Top", "force", 3, "-5"], ["Face", "pressure", null, "0.01"]]);
  assert.equal(planDrawing({ steps: [{ ...proposed.steps[0], change: { action: "row", key: "width", value: "30" } }] }), null);
});

test("a plan of one case of several says which, and names the cases done and the next once it has run (ADR-0144 amendment 5)", () => {
  const cases = ["a. [0/45/90]s", "b. [45/-45]s", "c. [90]s"];
  assert.deepEqual(planCase({ cases, case: cases[1] }), { n: 2, of: 3, words: cases[1], done: cases.slice(0, 2), next: cases[2] });
  assert.deepEqual(planCase({ cases, case: cases[2] })?.next, null);
  assert.equal(planCase({ cases: [], case: null }), null);
  assert.equal(planCase({ cases: [cases[0]], case: cases[0] }), null, "one case is none");
  assert.equal(planCase({ cases, case: "d. [0]s" }), null, "a case not among the cases");
});

test("a plan says which past jobs it was read beside, by name and day closed, and a plan shown none says nothing (ADR-0222 amendment 7)", () => {
  const vent = { job: "1f0c", name: "Vent cover", closed: "2026-12-01" }, hatch = { job: "2a9d", name: "Hatch panel", closed: "2026-11-30" };
  assert.equal(planPastJobs({ past_jobs: [] }), null);
  assert.equal(planPastJobs({ past_jobs: [vent] }),
    "Read beside your past job Vent cover (closed 1 December 2026). No value is taken from them.");
  assert.equal(planPastJobs({ past_jobs: [vent, hatch] }),
    "Read beside your past jobs Vent cover (closed 1 December 2026) and Hatch panel (closed 30 November 2026). No value is taken from them.");
  // a job with no name or a day that does not read is still named as one, never left out: the engineer is told every job shown
  assert.match(planPastJobs({ past_jobs: [{ job: "3b", name: null, closed: "soon" }, vent, hatch] }) ?? "",
    /^Read beside your past jobs a job with no name, Vent cover \(closed 1 December 2026\) and Hatch panel \(closed 30 November 2026\)\./);
  // the plan as the service answers it: an entry that names no job is not one, and a plan from before the field reads as shown none
  const read = readPlanOutput({ ...proposed, past_jobs: [vent, { name: "no job" }, "x", { job: "4c", name: 7, closed: null }] });
  assert.deepEqual(read.past_jobs, [vent, { job: "4c", name: null, closed: null }]);
  assert.deepEqual(readPlanOutput(proposed).past_jobs, []);
});

test("a part's plan says what the run also uses and what the message says that it does not, and never drops a line (ADR-0251)", () => {
  const plan = readPlanOutput(planner("part-plan-run-lists"));
  const said = runLists(plan)!;
  assert.deepEqual(said.uses.map((line) => line.replace(/, kept from before$/, "")), ["A 2 kN pull (+x) on the end at x = 200 mm", "Clamped on the end at x = 0 mm",
    "The layup of W1: IM7 / 8552 [0/90]2s, 0.18288 mm a ply, 0 degrees along x"]);
  assert.equal(said.folded?.summary, "And the library's values and standard settings (3)");
  assert.equal(said.unusedHeading, "You said, and the run does not use");
  assert.deepEqual(said.unused, ["Wet", "Safety factor of 1.5"]);
  // only folded lines: one line alone; nothing at all: no list, as every plan kept before the lists reads
  assert.equal(runLists({ ...plan, also_uses: plan.also_uses.slice(3), not_used: [] })?.folded?.summary, "The run also uses the library's values and standard settings (3)");
  assert.equal(runLists(readPlanOutput(planner("plan-proposed"))), null);
  // the message's words stand first where what the run keeps is a whole description, and last on a part's card
  assert.equal(said.unusedFirst, false);
  assert.equal(runLists(readPlanOutput(planner("coupon-plan-run-lists")))?.unusedFirst, true);
  // a plan with no run says so of itself, and a way the page does not know stands open
  assert.equal(runLists({ ...plan, steps: plan.steps.filter((s) => s.role !== "Solver") })?.unusedHeading, "You said, and the plan does not use");
  assert.deepEqual(runLists(readPlanOutput({ ...planner("part-plan-run-lists"), also_uses: [{ how: "a new way", says: "A value" }] }))?.uses, ["A value"]);
});

test("a wing's card holds the message whole, its values by where they came from, and none where the pieces are not the message (ADR-0251 amendment 2)", () => {
  const kept = planner("wing-plan-run-card"), plan = readPlanOutput(kept), said = runCard(plan)!;
  assert.equal(said.pieces.map((p) => p.text).join(""), plan.ask);
  assert.deepEqual(said.groups.map((g) => g.how), ["differs", "plan", "message", "change", "before"]);
  assert.deepEqual(said.folded.map((f) => f.groups.map((g) => g.how)), [["example"], ["library", "software"]]);
  assert.equal(said.groups.concat(...said.folded.map((f) => f.groups)).reduce((n, g) => n + g.rows.length, 0), kept.run_card.uses.length);
  assert.equal(readPlanOutput({ ...kept, ask: `${kept.ask} now` }).run_card, null);
  assert.equal(readPlanOutput({ ...kept, run_card: { ...kept.run_card, uses: [{ how: "a new way", what: "A", value: "B" }] } }).run_card?.uses[0].how, "plan");
  // words the run took a value from are not also said to be left out; words it took nothing from keep their reason
  const unread = [{ quote: "Add 2 0-degree plies", reason: "not_offered" as const }, { quote: "a gross weight of 3000 N", reason: "not_offered" as const }];
  assert.deepEqual(unreadBeside({ ...plan, unread }).map((u) => u.quote), ["a gross weight of 3000 N"]);
  assert.equal(runCard(readPlanOutput(planner("part-plan-run-lists"))), null);
});
