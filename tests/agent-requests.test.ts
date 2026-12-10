import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { approvedOnward, awaitsPick, currentStage, designsOf, endedWords, laterWork, factLines, modelToName, movesOn, notPlacedWords, readAgentRequest, requestEnded, stageHeading, stageMark, stageNote, statesShape } from "../lib/agent-requests";
import { asksWingPlan, asksWingStages, routeWingAsk } from "../lib/wing-chat";
import { proposalLabel, proposalOutline, stretchWords, wingProposals } from "../lib/wing-proposal";

// A request worked as stages (ADR-0191) as the page reads it, from the API's own answers (tests/fixtures/orchestrator/wing-request.json,
// written by api/tests/test_orchestrator.py), and which sentences the wing's chat sends to the stages.

const CONTRACT = JSON.parse(readFileSync("tests/fixtures/orchestrator/wing-request.json", "utf8"));
const at = (name: string) => readAgentRequest(CONTRACT[name]);

test("each answer of a request is read: its stages, the agents as shown, the plan of a working stage and the agent each step is under", () => {
  const staged = at("staged");
  assert.deepEqual(staged.stages.map((s) => [s.n, s.shown, s.onlyReads, s.approval, s.fromResult, s.state]),
    [[1, ["Optimization"], true, "none", false, "planned"], [2, ["Layup", "FEA"], false, "engineer", true, "planned"]]);
  assert.ok(movesOn(staged) && !requestEnded(staged) && currentStage(staged)?.n === 1);
  assert.deepEqual(stageHeading(staged), { heading: "Stage 1 of 2", aside: "Reading only" });
  assert.deepEqual(staged.stages.map((s) => stageMark(staged, s)), ["running", "planned"]);

  const planned = at("planned");
  const two = planned.stages[1];
  assert.equal(planned.state, "waiting");
  assert.ok(!movesOn(planned) && two.plan?.state === "proposed" && two.plan.steps.length === 3);
  assert.deepEqual(two.stepAgents, { 1: "Layup", 2: "FEA", 3: "FEA" });
  assert.deepEqual(stageHeading(planned), { heading: "Stage 2 of 2", aside: "Nothing changes until you approve" });
  assert.deepEqual(planned.stages.map((s) => stageMark(planned, s)), ["done", "waiting"]);

  const done = at("done");
  assert.ok(requestEnded(done) && currentStage(done) === null && endedWords(done) === null);
  assert.deepEqual(stageHeading(done), { heading: "Done · 2 stages", aside: "" });
  assert.throws(() => readAgentRequest({ ...CONTRACT.staged, state: "invented" }));
  assert.throws(() => readAgentRequest({ ...CONTRACT.staged, stages: [{ ...CONTRACT.staged.stages[0], shown: [] }] }));
});

test("a stage that only read shows the engine's own words and numbers, and none of the page's", () => {
  // the Optimization agent's search (ADR-0209 amendment 4): the designs found in rank, waiting for the engineer's pick, then the one picked
  const read = at("read").stages[0];
  assert.ok(awaitsPick(read) && read.state === "waiting" && read.plan === null);
  assert.deepEqual(stageHeading(at("read")), { heading: "Stage 1 of 2", aside: "Nothing changes until you pick" });
  assert.deepEqual(factLines(read), { found: "3 designs do better than the wing as it is. Pick one to go on with.", more: [read.facts!.basis as string] });
  const designs = designsOf(read);
  assert.deepEqual(designs.map((d) => [d.rank, d.passes]), [[1, true], [2, true], [3, true]]);
  assert.equal(designs[0].title, "Add 2 0° plies to the spar caps from the root to 25 % span");
  assert.match(designs[0].line, /^Lowest margin \+0\.666 to \+0\.\d{3}, for \+0\.051 kg\.$/);
  assert.match(designs[2].title, /25 % span; then add 2 0° plies to the skin/);
  const picked = at("picked").stages[0];
  assert.ok(!awaitsPick(picked) && picked.state === "done" && movesOn(at("picked")));
  assert.deepEqual(factLines(picked), { found: "You picked design 1 of 3.", more: [] });
  assert.deepEqual(designsOf(picked).map((d) => d.rank), [1]);
  assert.deepEqual(designsOf({ ...read, facts: { ...read.facts, designs: [], state: "none" } }), []);
  assert.deepEqual(factLines(at("staged").stages[0]), { found: null, more: [] });
  const none = { ...read, facts: { tool: "search_wing_designs", state: "none", designs: [], picked: null,
    reason: "None of the wings tried raises the lowest margin by more than 1 % without breaking a design rule the wing meets." } };
  assert.deepEqual(factLines(none), { found: none.facts.reason, more: [] });
  assert.ok(!awaitsPick({ ...none, state: "waiting" }));
  // the Report agent's stage (ADR-0192): the report is written, and the verdict it carries as the analysis gives it, never its words
  const written = { ...read, facts: { tool: "write_report", report: "r", title: "Example straight wing", writer: "anthropic", withheld: false,
    verdict: ["Passes the 34 cases run.", "Lowest margin +0.061 on B-basis strengths: skin strength."] } };
  assert.deepEqual(factLines(written), { found: "The report is written.", more: ["Passes the 34 cases run."] });
});

test("a request that ended early says why in words fit to show", () => {
  const staged = at("staged");
  assert.equal(endedWords({ ...staged, state: "question", stages: [], question: "Which part should carry the plies?" }), "Which part should carry the plies?");
  assert.equal(endedWords({ ...staged, state: "capped", reason: "this request reached its cost limit" }), "This request reached its cost limit. Ask for what is left in a new message.");
  assert.equal(endedWords({ ...staged, state: "stopped", reason: null }), "It stopped before the end.");
  assert.equal(endedWords({ ...staged, state: "stopped", reason: "Traceback (most recent call last)" }), "It stopped before the end.");
  assert.deepEqual(stageHeading({ ...staged, state: "stopped" }), { heading: "Stopped", aside: "at stage 1 of 2" });
  // found on the live site, 2026-12-09: a stage's question back was printed twice, in its row and as the card's last line
  const asked = "Which end should be clamped?";
  const waiting = { ...staged, state: "question", question: asked, stages: staged.stages.map((s, i) => (i === 0 ? { ...s, note: asked } : { ...s, state: "skipped", note: "the stage before asked a question" })) } as typeof staged;
  assert.equal(endedWords(waiting), asked);
  assert.equal(stageNote(waiting, waiting.stages[0]), null, "said once, as the card's last line");
  assert.equal(stageNote(waiting, waiting.stages[1]), "Skipped: the stage before asked a question");
  assert.equal(stageNote({ ...waiting, state: "staged", question: null }, waiting.stages[0]), asked, "a note the card does not say is the row's");
});

test("the wing's chat sends a sentence to the stages only where the API works them, and only work for several stages", () => {
  const founder = CONTRACT.staged.ask as string;
  assert.ok(asksWingStages(founder) && !asksWingPlan(founder));
  assert.equal(routeWingAsk(founder, true, true).route, "wing-plan");
  assert.notEqual(routeWingAsk(founder, true, false).route, "wing-plan"); // with no stages it is read as it was before
  assert.notEqual(routeWingAsk(founder, false, true).route, "wing-plan"); // and with no planner
  for (const ask of ["Suggest one change, make it, and work the wing again by hand",
    "Work the wing by hand; if the tip deflection is over 150 mm add 2 0° plies to the spar caps over the whole span and work it again"]) assert.ok(asksWingStages(ask), ask);
  // one thing asked stays with the page: a question, a change alone, a run alone, a suggestion alone
  for (const ask of ["what's the lightest change that gets the lowest margin up?", "add two 0 plies to the caps root to 30 %", "run the FE check",
    "suggest a change", "what governs right now?", "is the wing ok?"]) assert.ok(!asksWingStages(ask), ask);
});

test("a stage's proposed change of plies is read from the plan's typed step, under its agent, and outlined between the spars", () => {
  const two = at("planned").stages[1];
  const [proposal, ...rest] = wingProposals(two.plan!, two.stepAgents);
  assert.equal(rest.length, 0); // the check and the answer propose nothing
  assert.deepEqual(proposal, { agent: "Layup", part: "spar_caps", start: 0, end: 0.25, change: "+2 × 0° plies", where: "the spar caps, root to 25 % span" });
  assert.equal(proposalLabel(proposal), "Layup · proposed: +2 × 0° plies in the spar caps, root to 25 % span");
  assert.equal(stretchWords(0, 1), "the whole span");
  assert.equal(stretchWords(0.4, 1), "40 % to tip");
  const views = JSON.parse(readFileSync("tests/fixtures/wing/caps-answer.json", "utf8")).views;
  const outline = proposalOutline(views, proposal);
  const [front, rear] = views.spars;
  assert.deepEqual(outline[0], outline[outline.length - 1]); // closed
  assert.ok(outline.every(([x, y]) => x >= front - 1e-9 && x <= rear + 1e-9 && y >= 0 && y <= 0.25 * views.half_span + 1e-9));
  assert.ok(outline.some(([, y]) => y === 0) && outline.some(([, y]) => Math.abs(y - 0.25 * views.half_span) < 1e-9));
  assert.deepEqual(wingProposals(at("done").stages[1].plan!, {}).map((p) => p.agent), ["Layup"]); // the reader names Layup when no agent is given
});

test("one approval a request: once approved, each later working stage whose plan is proposed is the page's to approve (ADR-0191 amendment 8)", () => {
  const planned = at("planned");
  const stage = (n: number, state: string, plan: boolean) => ({ ...planned.stages[1], n, state, onlyReads: false, plan: plan ? planned.stages[1].plan : null });
  const request = { ...planned, state: "waiting", stages: [stage(1, "done", true), stage(2, "waiting", true), stage(3, "planned", false)] } as typeof planned;
  const flows = { 2: { stage: "proposed", problem: null } };
  assert.deepEqual(approvedOnward(request, false, flows), [], "nothing before the engineer's approval");
  assert.deepEqual(approvedOnward(request, true, flows), [2]);
  assert.deepEqual(approvedOnward(request, true, { 2: { stage: "approving", problem: null } }), [], "sent once");
  assert.deepEqual(approvedOnward(request, true, { 2: { stage: "proposed", problem: "The plan could not be approved. Try again." } }), [], "a refusal waits for the engineer");
  assert.equal(laterWork(request, 2), true);
  assert.equal(laterWork(request, 3), false);
});

test("a repair's request is read with no project (ADR-0191 amendment 10), and one with neither a project nor a null is not", () => {
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/repair-request.json", "utf8"));
  const planned = readAgentRequest(contract.planned);
  assert.deepEqual([planned.kind, planned.project, planned.state, planned.stages[0].shown, planned.stages[0].plan?.kind], ["repair", null, "waiting", ["Repair"], "repair"]);
  assert.deepEqual(Object.values(planned.stages[0].stepAgents), ["Repair", "Repair", "Repair"]);
  const { project: _, ...none } = contract.planned;
  assert.throws(() => readAgentRequest(none));
});

test("a part's request is read with no project and its steps under Layup, FEA and the check's own role (ADR-0191 amendment 11)", () => {
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request.json", "utf8"));
  const planned = readAgentRequest(contract.planned);
  assert.deepEqual([planned.kind, planned.project, planned.state, planned.stages[0].shown, planned.stages[0].plan?.kind], ["part", null, "waiting", ["Layup", "FEA"], "part"]);
  assert.deepEqual(Object.values(planned.stages[0].stepAgents), ["Layup", "FEA", "FEA", "Solver", "FEA"]);
});

test("a request asked before its part has the CAD agent's stage first, and is named once on the model its drawn part became (ADR-0206 amendments 9 and 10)", () => {
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request-before-part.json", "utf8"));
  const shape = readAgentRequest(contract.shape);
  assert.deepEqual([shape.project, shape.state, shape.stages.map((s) => statesShape(s)), shape.stages[0].plan?.kind], [null, "waiting", [true, false], "draft"]);
  assert.deepEqual(Object.values(shape.stages[0].stepAgents), ["CAD", "CAD"]);
  // named with the next step once the page holds the part and knows the model; not before, and not again once the request says so
  assert.equal(modelToName(shape, "m-1", true), "m-1");
  assert.equal(modelToName(shape, "m-1", false), null);
  assert.equal(modelToName(shape, null, true), null);
  const named = readAgentRequest(contract.planned);
  assert.ok(named.project);
  assert.equal(modelToName(named, "m-1", true), null);
  // a request asked on a part brought in is named when it is asked (amendment 7), never afterwards
  const brought = readAgentRequest(JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request.json", "utf8")).planned);
  assert.equal(modelToName(brought, "m-1", true), null);
});

test("a bonded joint's request is read with no project and its steps under FEA (ADR-0191 amendment 11)", () => {
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/joint-request.json", "utf8"));
  const planned = readAgentRequest(contract.planned);
  assert.deepEqual([planned.kind, planned.project, planned.state, planned.stages[0].shown, planned.stages[0].plan?.kind], ["joint", null, "waiting", ["FEA"], "joint"]);
  assert.deepEqual(Object.values(planned.stages[0].stepAgents), ["FEA", "FEA"]);
});

test("a number the sentence writes and no step uses is said under the stages; none, or not counted, says nothing (ADR-0206 amendment 3)", () => {
  const staged = at("staged");
  assert.deepEqual(staged.notPlaced, []);
  assert.equal(notPlacedWords(staged), null);
  const one = readAgentRequest({ ...CONTRACT.staged, not_placed: ["37.5 kN"] });
  assert.equal(notPlacedWords(one), "Written in your message and used by no step: 37.5 kN. Say what it is for, and it is planned.");
  const two = readAgentRequest({ ...CONTRACT.staged, not_placed: ["37.5 kN", "[0/90]4s"] });
  assert.equal(notPlacedWords(two), "Written in your message and used by no step: 37.5 kN, [0/90]4s. Say what they are for, and they are planned.");
  const older = readAgentRequest({ ...CONTRACT.staged, not_placed: null });
  assert.equal(older.notPlaced, null);
  assert.equal(notPlacedWords(older), null);
});
