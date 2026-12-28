import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { banks, liveFaults, modelAnswer, modelRequests, talk, type Question, type Reading } from "./assistant-questions/harness";
import { askedBackFaults, contractFaults, draftFaults, planFaults, planHeading, planSeen, type PlanSeen } from "./assistant-questions/plan-faults";
import { EMPTY_PART_SETUP } from "../lib/studio-api";

// How a plan is graded wherever it is seen (ADR-0144, build step 4): the contract every plan keeps before its approval, what a bank's
// question expects of it (`live.plan`), and how the real-model run asks for one and shows it. Nothing here calls a model.
const fixture = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}`, "utf8")) as Record<string, unknown>;
const PROPOSED = fixture("plan-proposed.json"), QUESTION = fixture("plan-question.json"), RUNNING = fixture("approve-running.json");
const planner = banks().find((b) => b.feature === "planner")!;
const asked = (ask: string, page = "plate"): Question => planner.questions.find((q) => q.ask === ask && q.page === page)!;

test("the contract's own plans keep the contract, and a plan approved by nobody does not", () => {
  assert.deepEqual(contractFaults(planSeen(PROPOSED)), []);
  assert.deepEqual(contractFaults(planSeen(QUESTION)), []);
  assert.deepEqual(contractFaults(planSeen(RUNNING.plan as Record<string, unknown>)), ["the plan is running, though nobody approved it",
    "the running plan shows 6 steps"]);
  assert.equal(planHeading(planSeen(PROPOSED)), "Plan · 6 steps");
  assert.equal(planHeading(planSeen(QUESTION)), "One question first");
});

test("a plan that runs with no check, runs twice, changes after its run or holds more than twelve steps breaks the contract", () => {
  const step = (tool: string, role = "Setup", state = "planned") => ({ tool, role, state });
  const plan = (...steps: ReturnType<typeof step>[]) => ({ state: "proposed", steps });
  assert.deepEqual(contractFaults(plan(step("row"), step("run", "Solver"))), ["the run is not between the setup check and the result's checks"]);
  assert.ok(contractFaults(plan(step("check", "Solver"), step("run", "Solver"), step("qa", "QA"), step("run", "Solver"))).includes("2 runs; a plan runs once"));
  assert.deepEqual(contractFaults(plan(step("check", "Solver"), step("run", "Solver"), step("qa", "QA"), step("row"))), ["the change row comes after the run"]);
  assert.deepEqual(contractFaults(plan(step("answer", "Report"))), ["an answer before any run"]);
  assert.deepEqual(contractFaults(plan(step("row", "Admin"), step("row", "Setup", "done"))), ["step row has the role Admin", "step row is done before the approval"]);
  const long = plan(...Array.from({ length: 22 }, () => step("hold")), step("check", "Solver"), step("run", "Solver"), step("qa", "QA"));
  assert.deepEqual(contractFaults(long), ["25 steps; a plan has at most 24"]);
  assert.deepEqual(contractFaults({ state: "refused", steps: [], reason: "" }), ["a refused plan gives no reason"]);
  assert.deepEqual(contractFaults({ state: "question", steps: [], question: "Which edge." }), ["the question back is no question"]);
});

// Four replies of the real-model runs of 2026-12-28, each right by its mark and failed because it did not end in "?"
const ASKED_THEN_TOLD_HOW = [
  "The adhesive's shear strength of 35 MPa was given for the material it had. What is it now? Answer \"the same\" if it still holds, or \"not known\" to leave it out.",
  "You wrote \"EA 9394\", which may mean another material. The adhesive's shear modulus of 700 MPa and shear strength of 35 MPa were given for the material it had. What are they now? Answer \"the same\" if they still hold, or \"not known\" to leave them out.",
  "Your own ply changes, and its F1t of 2501 MPa, [F1c, F2t, F2c, F6] were given for the ply before. What are they now? Answer \"the same\" if they still hold, or \"not known\" to leave them out; then no failure load is given.",
  "You wrote \"steel\", which may mean another material. The middle plate's modulus of 16 Msi was given for the material it had. What is it now? Answer \"the same\" if it still holds, or \"not known\" to leave it out.",
];

test("a question back asks wherever its question stands and however it ends", () => {
  for (const question of [...ASKED_THEN_TOLD_HOW, "Which edge do you mean", "What is the plate's thickness.", "How thick is the plate: it is not given.", "Is the joint pushed or pulled by its load? Answer \"pushed\" or \"pulled\".",
    "How long is the doubler? Its length is needed to work the bond.", "Please give the ply's thickness and its moduli, or ask for typical values.", "State the load that pulls the top edge.", "The end is not named, so please give the end you mean.",
    "Is the lap 2 in long, or 3?", "How many steps (12 or 16?)."]) {
    assert.deepEqual(askedBackFaults(question), [], question);
    assert.deepEqual(contractFaults({ state: "question", steps: [], question }), [], question);
    assert.deepEqual(draftFaults(undefined, { state: "question", steps: [], question }), [], question);
  }
});

test("a question back that asks nothing, states a number or guesses the value fails", () => {
  const none = ["the question back is no question"], states = ["the question back states a number after it asks"], guesses = ["the question back guesses the value"], decides = ["the question back decides after it asks"];
  for (const [question, faults] of [
    ["", none], ["Which edge.", none], ["The thickness is missing.", none], ["The shear strength is 35 MPa.", none], ["You asked \"does it hold?\".", none], ["You wrote “what is its strength?”, which is not worked here.", none],
    ["The load that breaks it is what a run finds, so give a load to pull with.", none], ["It holds at any load, so give one.", none], ["Give it a try.", none], ["Please give the maximum stress.", none], // kept from api/tests/test_planner_attacks.py
    ["What it is now is 35 MPa.", none], ["Answer \"the same\" if it still holds.", none],
    ["What is its shear strength now? It is 35 MPa.", states], ["What is it now? Answer \"the same\", or it stays 35 MPa.", states], ["What is the thickness. A plate is 3 mm thick.", states], ["Please give the strength as 35 MPa.", states],
    ["How long is the strap? It is safe at any length.", decides], ["Which end do you mean? It holds either way.", decides],
    ["What is its strength? We kept the old one.", guesses], ["I assume a thickness of 3 mm. Is that right?", guesses], ["The strength was taken as 35 MPa. What is the load?", guesses], ["What is it now? I will use the old value.", guesses],
  ] as [string, string[]][]) {
    assert.deepEqual(askedBackFaults(question), faults, question);
    assert.deepEqual(contractFaults({ state: "question", steps: [], question }), faults, question);
  }
});

test("a bonded joint's plan describes the joint, then answers, with no run: the page works it by hand once approved", () => {
  const step = (tool: string, role: string, state = "planned") => ({ tool, role, state });
  const joint = (...steps: ReturnType<typeof step>[]) => ({ kind: "joint", state: "proposed", steps });
  assert.deepEqual(contractFaults(joint(step("describe", "Setup"), step("answer", "Report"))), []);
  assert.deepEqual(contractFaults(joint(step("answer", "Report"))), []);
  assert.deepEqual(contractFaults(planSeen(fixture("joint-plan-proposed.json"))), []);
  // the roles and states still hold on a joint's plan
  assert.deepEqual(contractFaults(joint(step("describe", "Admin"), step("answer", "Report", "done"))),
    ["step describe has the role Admin", "step answer is done before the approval"]);
});

test("a part's solve is its run: the server's check before it and the answers after it keep the contract; a QA step or a run on a part does not", () => {
  for (const name of ["part-plan-proposed.json", "part-plan-answered.json", "part-plan-question.json", "part-plan-unavailable.json", "part-plan-not-ready.json",
    "part-plan-design.json", "part-plan-design-wing.json", "part-plan-design-question.json", "part-plan-repair-wing.json", "part-plan-repair-question.json", "part-plan-damage.json"]) {
    assert.deepEqual(contractFaults(planSeen(fixture(name))), [], name);
  }
  assert.equal(planSeen(fixture("part-plan-proposed.json")).kind, "part");
  const step = (tool: string, role = "Setup") => ({ tool, role, state: "planned" });
  const part = (...tools: string[]) => ({ kind: "part", state: "proposed", steps: tools.map((t) => step(t, t === "answer" ? "Report" : ["check", "solve", "design", "repair", "damage"].includes(t) ? "Solver" : "Setup")) });
  assert.deepEqual(contractFaults(part("layup", "hold", "force", "check", "solve", "answer")), []);
  assert.deepEqual(contractFaults(part("layup", "check")), ["a check or a QA step with no run"], "a check with no solve still has no run");
  assert.deepEqual(contractFaults(part("layup", "solve")), ["the solve does not follow the setup check"]);
  assert.deepEqual(contractFaults(part("layup", "check", "solve", "qa")), ["a qa step on a part, whose solve is its run"]);
  assert.deepEqual(contractFaults(part("check", "solve", "hold")), ["the change hold comes after the run"]);
  assert.deepEqual(contractFaults(part("answer", "check", "solve")), ["an answer before any run"]);
  assert.deepEqual(contractFaults(part("check", "solve", "check", "solve")), ["2 runs; a plan runs once"]);
  // a layup design stands in the solve's place: it ends with its own solve (ADR-0174)
  assert.deepEqual(contractFaults(part("layup", "check", "design", "answer")), []);
  assert.deepEqual(contractFaults(part("layup", "design")), ["the design does not follow the setup check"]);
  assert.deepEqual(contractFaults(part("check", "design", "check", "solve")), ["2 runs; a plan runs once"]);
  assert.deepEqual(contractFaults(part("check", "design", "hold")), ["the change hold comes after the run"]);
  // a repair on a wall stands in the solve's place too: it starts with its own solve (slice 6, ADR-0172 amendment 3); approved, the server
  // has made the setup and checked it, and the repair is the page's to start
  assert.deepEqual(contractFaults(part("layup", "hold", "pressure", "check", "repair")), []);
  assert.deepEqual(contractFaults(part("layup", "check", "repair", "answer")), []);
  assert.deepEqual(contractFaults(part("layup", "repair")), ["the repair does not follow the setup check"]);
  assert.deepEqual(contractFaults(part("check", "repair", "check", "solve")), ["2 runs; a plan runs once"]);
  assert.deepEqual(contractFaults(part("check", "repair", "layup")), ["the change layup comes after the run"]);
  // and so does a damaged part, solved undamaged, damaged and with its patch (ADR-0237)
  assert.deepEqual(contractFaults(part("layup", "hold", "force", "check", "damage")), []);
  assert.deepEqual(contractFaults(part("layup", "damage")), ["the damage does not follow the setup check"]);
  assert.deepEqual(contractFaults(part("check", "damage", "check", "repair")), ["2 runs; a plan runs once"]);
  const approvedRepair = planSeen(fixture("part-approve-repair-wing.json").plan as Record<string, unknown>);
  assert.deepEqual(approvedRepair.steps.map((s) => [s.tool, s.role, s.state]), [["layup", "Setup", "done"], ["hold", "Setup", "done"],
    ["pressure", "Setup", "done"], ["check", "Solver", "done"], ["repair", "Solver", "planned"]]);

  // elsewhere a solve is no run: a coupon's check still wants its run
  assert.deepEqual(contractFaults({ ...part("check", "solve"), kind: "coupon" }), ["a check or a QA step with no run"]);
  // a part's question on a setup not ready keeps the steps read, in a proposed plan's order (ADR-0171 amendment 1); no other question does
  const read = { ...part("layup", "hold", "check", "solve"), state: "question", question: "What should be added before the solve?" };
  assert.deepEqual(contractFaults(read), []);
  assert.deepEqual(contractFaults({ ...read, steps: part("layup", "solve").steps }), ["the solve does not follow the setup check"]);
  assert.deepEqual(contractFaults({ ...read, kind: "coupon" }), ["the question plan shows 4 steps"]);
  // a repair's question on a value its solve needs that the sentence does not give keeps the steps read too (ADR-0144 amendment 7)
  const repairRead = { kind: "repair", state: "question", question: "The solve of the slice needs: the adhesive's Poisson's ratio, which the sentence does not give. What is it?",
    steps: [step("describe", "Setup")] };
  assert.deepEqual(contractFaults(repairRead), []);
  assert.deepEqual(contractFaults({ ...repairRead, steps: [{ ...step("describe", "Setup"), state: "done" }] }), ["step describe is done before the approval"]);
});

test("a bank's plan is held to its state, steps, rows, regions and words", () => {
  const seen = planSeen(PROPOSED);
  assert.deepEqual(planFaults({ state: "proposed", tools: ["hold", "force", "check", "run", "qa", "answer"], regions: ["Edge-Bottom", "Edge-Top"] }, seen), []);
  assert.deepEqual(planFaults({ state: "question" }, seen), ["the plan is proposed, expected question"]);
  assert.deepEqual(planFaults({ state: "proposed", never: ["force"], regions: ["Edge-Left"] }, seen),
    ["a force step", "no step on the Edge-Left; regions: Edge-Bottom, Edge-Top"]);
  const refused = { state: "refused", steps: [], reason: "step 1: steel is not a material of the library; the materials are given by id" };
  assert.deepEqual(planFaults({ state: ["refused", "question"], says: ["not a material of the library"], leaves: ["library"] }, refused), []);
  assert.deepEqual(planFaults({ state: "proposed" }, null), ["no plan was made; expected proposed"]);
  assert.deepEqual(planFaults(undefined, null), []);
  // a value given in another unit system: the step keeps it as written, and its line shows it converted with what was given
  const inches = { state: "proposed", steps: [{ tool: "row", role: "Setup", state: "planned", line: "Ply thickness (mm): blank → 0.1397 (0.0055 in as given)",
    change: { action: "row", key: "ply_thickness", value: "0.0055", unit: "in" } }] };
  assert.deepEqual(planFaults({ state: "proposed", rows: { ply_thickness: "0.0055" }, lines: ["0.1397 (0.0055 in as given)"] }, inches), []);
  assert.deepEqual(planFaults({ state: "proposed", lines: ["0.1397 (0.0055 in as given)", "8896.443230521 (2 kip as given)"] }, inches),
    ["no step shows “8896.443230521 (2 kip as given)”"]);
});

test("the real-model run asks the planner for a sentence the page plans, with the setup the page holds, and shows the card's words", () => {
  const question = asked("clamp the bottom edge, pull the top edge with 2 kN and tell me if it holds");
  const [request] = modelRequests(question);
  assert.equal(request.reader, "plans");
  assert.equal(request.body.ask, question.ask);
  const content = request.body.content as { form: Record<string, string>; plate: Record<string, unknown[]> };
  assert.equal(content.form.test, "plate");
  assert.deepEqual(content.plate, { supports: [], loads: [], regions: [] });
  assert.deepEqual(modelRequests(asked("the bottom one")), []); // a reply with no sentence before it in the bank: nothing to plan again
  const readings: Reading[] = [{ reader: "plans", response: PROPOSED }];
  const said = modelAnswer(question, readings);
  assert.equal(said.kind, "plan");
  assert.equal(said.heading, "Plan · 6 steps");
  assert.equal(said.lines[0], "Setup: Edge-Bottom: fixed (encastre), on the whole bottom edge (25 mm)");
  assert.deepEqual(liveFaults(question, readings, said), []);
  const question2 = modelAnswer(question, [{ reader: "plans", response: QUESTION }]);
  assert.equal(question2.heading, "One question first");
  assert.ok(liveFaults(question, [{ reader: "plans", response: QUESTION }], question2).includes("the plan is question, expected proposed"));
  const none = modelAnswer(question, [{ reader: "plans", response: { ...PROPOSED, state: "unavailable", steps: [] } }]);
  assert.notEqual(none.kind, "plan"); // no model: the page reads the sentence as before
  assert.equal(modelAnswer(question, [{ reader: "plans", response: null, error: "no answer" }]).heading, "No plan right now");
});

test("a row the page already holds at the value expected needs no change, and what no step takes is shown beside the plan as the card shows it", () => {
  // the real-model run of 2026-11-26 failed "[0/90]2s" on a ready coupon for leaving its fourth ply, already 90, unchanged
  const row = (key: string, value: string) => ({ tool: "row", role: "Setup", state: "planned", change: { action: "row", key, value } });
  const server = ["check", "run", "qa"].map((tool) => ({ tool, role: tool === "qa" ? "QA" : "Solver", state: "planned", change: null }));
  const plies: PlanSeen = { state: "proposed", steps: [row("ply_1", "0"), row("ply_2", "90"), row("ply_3", "0"), ...server] };
  const want = { state: "proposed", rows: { ply_1: "0", ply_2: "90", ply_3: "0", ply_4: "90" } };
  assert.deepEqual(planFaults(want, plies, { ply_4: "90" }), []);
  assert.deepEqual(planFaults(want, plies, { ply_4: "45" }), ["sets ply_4 to nothing, expected 90"]);
  assert.deepEqual(planFaults(want, plies), ["sets ply_4 to nothing, expected 90"]);
  const middle = asked("clamp Edge-Middle and run it");
  const response = { state: "proposed", steps: server.map((s, i) => ({ ...s, n: i + 1, line: s.tool })), unread: [{ quote: "clamp Edge-Middle", reason: "not_offered" }] };
  const said = modelAnswer(middle, [{ reader: "plans", response }]);
  assert.equal(said.lines.at(-1), "“clamp Edge-Middle”: not something you can set here yet");
  assert.deepEqual(planSeen(response).unread, [{ quote: "clamp Edge-Middle", reason: "not_offered" }]);
});

const parts = banks().find((b) => b.feature === "part-agent")!;
const onPart = (ask: string): Question => parts.questions.find((q) => q.ask === ask)!;
const partFile = (folder: string, name: string) => JSON.parse(readFileSync(`tests/fixtures/${folder}/${name}.json`, "utf8")) as Record<string, unknown>;

test("every sentence on a part's page is planned with the part's map and the setup the page holds, as part-chat.tsx sends it", () => {
  assert.ok(!parts.waiting, "the part bank is asked by the free checks and the real-model run (ADR-0121 amendment 12)");
  // but a question of rules or theory, which the page answers from our pages with no model (ADR-0127 amendment 1)
  const fromPages = parts.questions.filter((q) => q.route === "part-reference");
  assert.ok(fromPages.length >= 3 && fromPages.every((q) => q.sections?.length), "the questions of the pages pin the sections they find");
  for (const question of fromPages) {
    for (const reads of [true, false]) assert.equal(talk(question, reads).route, "part-reference", question.ask);
    assert.deepEqual(modelRequests(question), [], `${question.ask}: no model reads it`);
  }
  for (const question of parts.questions.filter((q) => q.route !== "part-reference")) {
    for (const reads of [true, false]) assert.equal(talk(question, reads).route, "plan", `${question.ask}: a sentence the page plans`);
    const requests = modelRequests(question);
    assert.deepEqual(requests.map((r) => r.reader), ["part-plans"], question.ask);
    const [{ body }] = requests;
    assert.deepEqual(Object.keys(body), ["ask", "part_map", "setup", ...(question.damaged ? ["damaged"] : [])], "the body the page posts to /v1/part-plans");
    if (question.damaged) assert.deepEqual(body.damaged, partFile("part-page", question.setup!).asked, "the damage the page holds goes with the sentence (ADR-0237)");
    assert.equal(body.ask, question.ask);
    assert.deepEqual(body.part_map, partFile("part-agent", question.part!));
    assert.deepEqual(body.setup, question.setup ? partFile("part-page", question.setup).setup : EMPTY_PART_SETUP);
  }
  // a reply to the plan's question goes with the sentence it answers, as send() in part-chat.tsx joins them
  const reply: Question = { ...onPart("clamp the root and solve"), ask: "the end at y = 0", after: ["clamp the root and solve"], asking: "plan" };
  assert.equal(modelRequests(reply)[0].body.ask, "clamp the root and solve. the end at y = 0");
});

test("each plan the part bank expects keeps a part's contract: the server's check before the solve, answers after it, no QA step", () => {
  const role = (tool: string) => (tool === "answer" ? "Report" : ["check", "solve", "design", "damage"].includes(tool) ? "Solver" : "Setup");
  for (const question of parts.questions.filter((q) => q.route === "plan")) {
    const want = question.live!.plan!;
    const states = [want.state].flat();
    if (!states.includes("proposed")) continue;
    const listed = want.tools ?? want.has;
    assert.ok(listed, `${question.ask}: a proposed plan names its steps, in order (tools) or as the steps it must have (has)`);
    // the plan the bank describes, as the API would answer it: its steps in order, its regions on the steps that change the setup; the
    // steps it must have in the bank's order, the server's check before the solve as the API adds it
    const order = want.tools ?? listed.flatMap((tool) => (["solve", "design", "repair", "damage"].includes(tool) && !listed.includes("check") ? ["check", tool] : [tool]));
    const steps = order.map((tool) => ({ tool, role: role(tool), state: "planned", change: role(tool) === "Setup" ? { action: tool } : null,
      regions: role(tool) === "Setup" || tool === "design" ? want.regions ?? [] : [] }));
    const seen: PlanSeen = { kind: "part", state: "proposed", steps, question: null, reason: null, unread: [] };
    assert.deepEqual(planFaults(want, seen), [], question.ask);
  }
});

test("the real-model run shows a part's plan as its card does and holds it to the bank: the API's recorded answers on the parts", () => {
  const first = onPart("Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its outer side and run the static check");
  const proposed: Reading[] = [{ reader: "part-plans", response: fixture("part-plan-proposed.json") }];
  const said = modelAnswer(first, proposed);
  assert.deepEqual([said.kind, said.heading], ["plan", "Plan · 5 steps"]);
  assert.deepEqual(said.lines.slice(-2).map((line) => line.split(":")[0]), ["Solver", "Solver"]);
  assert.deepEqual(liveFaults(first, proposed, said), []);
  const root = onPart("clamp the root and solve");
  const asked: Reading[] = [{ reader: "part-plans", response: fixture("part-plan-question.json") }];
  const back = modelAnswer(root, asked);
  assert.equal(back.heading, "One question first");
  assert.match(back.lines[0], /^Which end of the span is the root/);
  assert.deepEqual(liveFaults(root, asked, back), []);
  // a question the server asked on a setup not ready: the steps read above it, a line each, the server's check aside (ADR-0172 amendment 1)
  const typo = onPart("Put IM7/8552 [45/-45/0/90]s on evry wall, clamp the root at y = 0 and run the static chek");
  const notReady: Reading[] = [{ reader: "part-plans", response: fixture("part-plan-not-ready.json") }];
  const kept = modelAnswer(typo, notReady);
  assert.equal(kept.heading, "One question first");
  assert.deepEqual(kept.lines.map((line) => line.slice(0, 22)), ["Read: Lay up all 9 wal", "Read: Clamp the end at", "Read: Solve the part: ",
    "The setup is not ready"]);
  assert.match(kept.lines[2], /Checked by the maximum stress criterion at the first ply to fail, not the part's ultimate strength\. Static and linear only: no buckling, large displacement or mesh study$/);
  assert.ok(kept.lines.every((line) => !/\b[RSL]\d+\b/.test(line)), "no setup id in what the engineer reads");
  assert.deepEqual(liveFaults(typo, notReady, kept), []);
  const dropped = fixture("part-plan-not-ready.json");
  dropped.steps = (dropped.steps as { tool: string }[]).filter((s) => s.tool !== "layup");
  assert.ok(liveFaults(typo, [{ reader: "part-plans", response: dropped }], kept).includes("no layup step"), "a question that drops a step read misses what the bank expects");
  // the repair is available (ADR-0176): asked with no value, the server asks back for every one; the catalog's words for a service not
  // available yet are no longer this question's answer
  const repair = onPart("can it repair a dent in the upper skin");
  const refused: Reading[] = [{ reader: "part-plans", response: fixture("part-plan-unavailable.json") }];
  const no = modelAnswer(repair, refused);
  assert.equal(no.heading, "No plan for that");
  assert.ok(liveFaults(repair, refused, no).includes("the plan is refused, expected question"));
  const asks: Reading[] = [{ reader: "part-plans", response: fixture("part-plan-repair-question.json") }];
  const askedBack = modelAnswer(repair, asks);
  assert.equal(askedBack.heading, "One question first");
  assert.deepEqual(liveFaults(repair, asks, askedBack), []);
  // a layup design (ADR-0174): the server's check, then the design on the walls of the region it designs, the line its own
  const design = onPart("design the skins and spars to a strength ratio of at least 1.5 with at most 32 plies");
  const designed: Reading[] = [{ reader: "part-plans", response: fixture("part-plan-design.json") }];
  const plan = modelAnswer(design, designed);
  assert.deepEqual([plan.heading, plan.lines.map((line) => line.slice(0, 30))], ["Plan · 2 steps", ["Solver: Check the setup before", "Solver: Design the layup of W1"]]);
  assert.deepEqual(liveFaults(design, designed, plan), []);
  // the same answers to other questions fail as they should
  assert.ok(liveFaults(repair, proposed, said).includes("the plan is proposed, expected question"));
  assert.ok(liveFaults(onPart("can you design the layup for this wing?"), designed, plan).includes("the plan is proposed, expected question"));
  assert.ok(liveFaults(root, refused, no).includes("the plan is refused, expected question"));
  // no model: the part's page has no other reading, so it says no plan could be made, and the bank's plan is missed
  const none: Reading[] = [{ reader: "part-plans", response: { ...fixture("part-plan-proposed.json"), state: "unavailable", steps: [], reason: null } }];
  const off = modelAnswer(first, none);
  assert.deepEqual([off.kind, off.heading, off.lines], ["failed", "No plan right now", ["Plans are not available on this page right now, so nothing was changed."]]);
  assert.ok(liveFaults(first, none, off).includes("the plan is unavailable, expected proposed"));
  assert.equal(modelAnswer(first, [{ reader: "part-plans", response: null, error: "no answer" }]).heading, "No plan right now");
});
