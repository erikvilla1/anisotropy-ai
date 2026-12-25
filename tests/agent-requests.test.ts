import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { approvedOnward, currentStage, endedWords, laterWork, factLines, modelToName, movesOn, notPlacedWords, readAgentRequest, requestEnded, stageHeading, stageMark, stageNote, statesShape, unreadWords, verificationAsks, verificationRound } from "../lib/agent-requests";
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
  const read = at("read").stages[0];
  const { found, more } = factLines(read);
  assert.equal(found, "Add 2 0° plies to the spar caps from the root to 25 % span");
  assert.equal(more[0], read.facts!.why);
  assert.match(more[1], /^Lowest margin \+0\.666 to \+0\.\d{3}, for \+0\.051 kg\.$/);
  assert.deepEqual(factLines(at("staged").stages[0]), { found: null, more: [] });
  const none = { ...read, facts: { state: "none", reason: "No change of plies within the limits raises the lowest margin.", change: null, why: "x" } };
  assert.deepEqual(factLines(none), { found: "No change of plies within the limits raises the lowest margin.", more: [] });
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

test("a request asked before its part that is a page's own work names that page and lists nothing; any other page is read as none (ADR-0191 amendment 21)", () => {
  const opened = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request-opens.json", "utf8")).opened;
  const read = readAgentRequest(opened);
  assert.deepEqual([read.state, read.opens, read.stages, read.question], ["done", "coupon", [], null]);
  assert.equal(readAgentRequest({ ...opened, opens: "wing" }).opens, null, "a page the page does not know opens nothing");
  assert.equal(readAgentRequest({ ...opened, opens: "joint" }).opens, "joint", "a bonded joint asked on its own goes to the joint's page (amendment 32)");
  assert.equal(readAgentRequest({ ...opened, opens: undefined }).opens, null, "an older answer opens nothing");
  assert.equal(at("staged").opens, null);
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

// A Verification agent's stage (ADR-0221 amendment 1) as the page reads it, from the API's own answers at each of its moments
// (tests/fixtures/orchestrator/part-verification*.json, written by api/tests/test_verification_stage.py on made-up parts).
const VERIFIED = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-verification.json", "utf8"));
const QUESTIONED = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-verification-question.json", "utf8"));

test("a verification stage waits for the engineer at its rule, then at the step a round offers; the page never approves that step by itself", () => {
  const proposed = readAgentRequest(VERIFIED.proposed);
  const stage = proposed.stages[0];
  assert.deepEqual([stage.shown, stage.onlyReads, stage.approval, stage.state, stage.plan], [["Verification"], true, "engineer", "waiting", null]);
  assert.deepEqual(stage.verifying?.lines, VERIFIED.proposed.stages[0].verification.rule.lines);
  assert.ok(/reads within 3 % of 140 MPa/.test(stage.verifying!.lines[0]));
  assert.deepEqual([verificationAsks(stage), verificationRound(stage)], ["confirm", null]);
  assert.deepEqual(stageHeading(proposed), { heading: "One stage", aside: "Nothing is compared until you confirm" });
  assert.equal(stageMark(proposed, stage), "waiting");
  assert.deepEqual(factLines(stage), { found: null, more: [] });

  const fix = readAgentRequest(VERIFIED.fix);
  const offered = fix.stages[0];
  assert.equal(verificationAsks(offered), "step");
  assert.equal(offered.plan?.state, "proposed");
  assert.deepEqual(stageHeading(fix), { heading: "One stage", aside: "Nothing changes until you approve" });
  const round = verificationRound(offered)!;
  assert.deepEqual([round.round, round.verdict], ["Round 1 of 3", "Not matched yet: the line does not hold."]);
  assert.equal(round.step, "Solve the part on three meshes, each finer, to see whether this value has settled.");
  assert.deepEqual([round.compared.length, round.question, round.more.some((line) => line.includes(round.step!))], [1, null, false]);
  assert.ok(/: ours 127 MPa, the target 140 MPa, -9.3 %: outside 3 %\.$/.test(round.compared[0]));
  // one approval a request covers working stages only: a verification's step waits for its own tap, even in a request approved before
  assert.deepEqual(approvedOnward(fix, true, { 1: { stage: "proposed", problem: null } }), []);
  // approved and running: the stage waits on the step, and offers nothing
  const running = readAgentRequest({ ...VERIFIED.fix, stages: [{ ...VERIFIED.fix.stages[0], plan: VERIFIED.approved.plan }] });
  assert.equal(verificationAsks(running.stages[0]), null);

  const ended = readAgentRequest(VERIFIED.ended);
  const last = ended.stages[0];
  assert.deepEqual([ended.state, last.state, verificationAsks(last)], ["done", "done", null]);
  assert.equal(verificationRound(last)?.round, "Round 2 of 3");
  assert.ok(verificationRound(last)?.verdict?.startsWith("Cannot match:"));
  assert.deepEqual(stageHeading(ended), { heading: "Done", aside: "" });
});

test("a round's question is checked further from the stage, to the round limit; a question before any rule is answered in the message box", () => {
  const asked = readAgentRequest(QUESTIONED.asked);
  assert.equal(verificationAsks(asked.stages[0]), "further");
  assert.equal(verificationRound(asked.stages[0])!.question, "Is the target, or a size, a thickness or a load of the model, stated in another unit than you meant?");
  assert.ok(!verificationRound(asked.stages[0])!.more.some((line) => line.startsWith("One question:")), "the question is said once");
  assert.deepEqual(stageHeading(asked), { heading: "One stage", aside: "Waiting for you" });
  const ended = readAgentRequest(QUESTIONED.ended);
  assert.deepEqual([verificationAsks(ended.stages[0]), verificationRound(ended.stages[0])?.round], [null, "Round 3 of 3"]);
  assert.equal(verificationRound(ended.stages[0])?.verdict, "Not matched after 3 rounds, the most one verification takes.");

  const before = QUESTIONED.proposed.stages[0];
  const asking = readAgentRequest({ ...QUESTIONED.proposed, stages: [{ ...before, note: "Which point is the tip?", verification: { ...before.verification, rule: null, question: "Which point is the tip?" } }] });
  assert.deepEqual([verificationAsks(asking.stages[0]), asking.stages[0].verifying?.lines], ["answer", []]);
  assert.equal(stageNote(asking, asking.stages[0]), "Which point is the tip?");
  // any other stage holds no verification
  assert.equal(at("staged").stages[0].verifying, null);
  assert.equal(verificationAsks(at("staged").stages[0]), null);
});

test("a sentence never read is said as that, with nothing of the service's own error; one answered is left to the page", () => {
  const away = unreadWords({ state: "unavailable", reason: "the model answered with an error (400): 'request_id': 'req_01'" });
  assert.equal(away?.title, "Your message was not read");
  assert.doesNotMatch(away?.text ?? "", /req_01|400|STEP/);
  assert.deepEqual(unreadWords(null), away);
  assert.equal(unreadWords({ state: "capped", reason: "the day's limit of planned requests for this sign-in is reached" })?.text,
    "The day's limit of planned requests for this sign-in is reached. You can ask again after midnight UTC.");
  assert.equal(unreadWords({ state: "refused", reason: "no part work is stated" }), null);
  assert.equal(unreadWords({ state: "staged", reason: null }), null);
});
