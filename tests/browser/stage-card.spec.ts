import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { bannedIn } from "../../lib/studio-copy";

/** A sentence worked as stages of agents on the wing's page (ADR-0191), with the API played from its own answers
 * (tests/fixtures/orchestrator/wing-request.json, written by api/tests/test_orchestrator.py with a scripted model) and the engine's
 * stored answer to the wing. What the page sends is recorded. */
const CONTRACT = JSON.parse(readFileSync("tests/fixtures/orchestrator/wing-request.json", "utf-8"));
const CAPS = JSON.parse(readFileSync("tests/fixtures/wing/caps-answer.json", "utf-8"));
const CHECK = JSON.parse(readFileSync("tests/fixtures/wing/plan-check.json", "utf-8"));
const SHOTS = process.env.PLANNER_SHOTS ?? ".local/website/screenshots";
const ASK = CONTRACT.staged.ask as string;
const json = (route: Route, body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

/** The wing's page with a model reading, a kept wing project and, when `stages`, an API that works a sentence as stages. */
async function play(page: Page, stages: boolean) {
  const sent = { requested: [] as unknown[], advanced: 0, planned: [] as unknown[], approved: [] as unknown[], reported: [] as string[], picked: [] as unknown[] };
  const check = { done: false };
  const approval = CONTRACT.approved;
  const plan = CONTRACT.planned.stages[1].plan;
  let approved = false;
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/v1/workspace/assistant") return json(route, { proposes: true, provider: "anthropic", model: "claude-stand-in", stages });
    if (path === "/v1/wake") return json(route, { waking: false }, 202);
    if (path === "/v1/wings/analyze") return json(route, { ...CAPS, wing: (request.postDataJSON() as { wing: unknown }).wing });
    const project = /^\/v1\/projects\/([^/]+)$/.exec(path);
    if (project) {
      const body = request.method() === "PUT" ? request.postDataJSON() : { kind: "wing", name: "Wing", content: { wing: CAPS.wing } };
      return json(route, { ...body, id: project[1], form_version: null, units: null, designation: null, last_check_run_id: null, created_at: "2026-11-26T09:00:00+00:00",
        updated_at: "2026-11-26T09:00:00+00:00", jobs: [] });
    }
    const requests = /^\/v1\/projects\/([^/]+)\/requests(?:\/([^/]+))?(\/advance|\/stages\/1\/pick)?$/.exec(path);
    if (requests) {
      if (!stages) return json(route, { detail: "Not Found" }, 404);
      const [, , id, advance] = requests;
      if (!id) { sent.requested.push(request.postDataJSON()); return json(route, CONTRACT.staged); }
      if (advance?.endsWith("/pick")) { sent.picked.push(request.postDataJSON()); return json(route, CONTRACT.picked); }
      if (!advance) return json(route, approved ? CONTRACT.running : CONTRACT.planned);
      sent.advanced += 1;
      if (sent.advanced === 1) return json(route, CONTRACT.read);
      if (!approved) return json(route, CONTRACT.planned);
      // the stage closes once the page has reported its plan's last step
      return json(route, sent.reported.includes("3 done") ? CONTRACT.done : CONTRACT.running);
    }
    const plans = /^\/v1\/projects\/([^/]+)\/plans(?:\/([^/]+))?(\/approve|\/steps\/(\d+))?$/.exec(path);
    if (plans) {
      const [, , planId, tail, n] = plans;
      if (!planId) { sent.planned.push(request.postDataJSON()); return json(route, { detail: "not in this scenario" }, 404); }
      if (tail === "/approve") { approved = true; sent.approved.push(request.postDataJSON()); return json(route, approval); }
      if (n) { sent.reported.push(`${n} ${(request.postDataJSON() as { state: string }).state}`); return json(route, approval.plan); }
      return json(route, plan);
    }
    if (path === `/v1/wings/checks/${approval.plan.job}`) {
      const answer = approval.runs[0].answer;
      return json(route, check.done ? { ...answer, state: "done", stage: null, stages: ["build", "solve", "modes"], stages_done: ["build", "solve", "modes"], report: CHECK }
        : { ...answer, state: "running", stage: "solve", stages: ["build", "solve", "modes"], stages_done: ["build"] });
    }
    return json(route, { detail: "not in this scenario" }, 404);
  });
  await page.addInitScript((wing) => {
    if (sessionStorage.getItem("seeded")) return;
    sessionStorage.setItem("seeded", "1");
    localStorage.setItem("anisotropy.wing.v1", JSON.stringify(wing));
  }, CAPS.wing);
  return { sent, check };
}

test.describe("pictured", () => {
  test.use({ deviceScaleFactor: 2 });

  test("a sentence is worked as stages: the reading stage shows what it found with no tap, the working stage is approved once, and the request ends (ADR-0191)", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const { sent, check } = await play(page, true);
    await page.goto("/workspace/wing");
    await expect(page.getByTestId("card-verdict")).toBeVisible();
    const chat = page.getByTestId("wing-chat");
    const box = chat.getByLabel("Message the wing assistant");
    await box.fill(ASK);
    await box.press("Enter");

    // listed, the first stage's search read at once, waiting for the engineer to pick one of the designs it found (ADR-0209 amendment 4)
    const card = chat.getByTestId("stage-card").last();
    await expect(card).toHaveAttribute("data-state", "waiting", { timeout: 15_000 });
    expect(sent.requested).toEqual([{ ask: ASK }]);
    const [one, two] = [card.locator("[data-stage='1']"), card.locator("[data-stage='2']")];
    await expect(card.getByTestId("stage-heading")).toHaveText("Stage 1 of 2");
    await expect(card.getByTestId("stage-aside")).toHaveText("Nothing changes until you pick");
    await expect(one).toHaveAttribute("data-state", "waiting");
    await expect(one.getByTestId("stage-found")).toHaveText("3 designs do better than the wing as it is. Pick one to go on with.");
    const designs = one.getByTestId("stage-designs").locator("li");
    await expect(designs).toHaveCount(3);
    await expect(designs.first()).toContainText("Add 2 0° plies to the spar caps from the root to 25 % span");
    await expect(designs.first()).toContainText("Lowest margin +0.666 to +0.894, for +0.051 kg.");
    await expect(designs.nth(2)).toContainText("Add 2 0° plies to the spar caps from the root to 25 % span; then add 2 0° plies to the skin");
    await expect(one.getByTestId("stage-pick")).toHaveCount(3);
    await expect(two.getByTestId("plan-approve")).toHaveCount(0);
    expect(sent.advanced).toBe(1);
    await card.scrollIntoViewIfNeeded();
    await card.screenshot({ path: `${SHOTS}/stage-card-pick.png`, style: ".chat-studio-composer { visibility: hidden !important; }" });

    // the engineer picks the first: the stage ends with it, and the second stage is planned on it, waiting for the engineer
    await designs.first().getByTestId("stage-pick").click();
    await expect(card.getByTestId("stage-heading")).toHaveText("Stage 2 of 2", { timeout: 15_000 });
    expect(sent.picked).toEqual([{ rank: 1 }]);
    expect(sent.planned).toEqual([]); // the stage's plan is the request's, never asked of the planner by the page
    await expect(card.getByTestId("stage-heading")).toHaveText("Stage 2 of 2");
    await expect(card.getByTestId("stage-aside")).toHaveText("Nothing changes until you approve");
    await expect(one).toHaveAttribute("data-state", "done");
    await expect(one.getByTestId("stage-agent")).toHaveText(["Optimization"]);
    await expect(one.getByTestId("stage-found")).toHaveText("You picked design 1 of 3.");
    await expect(one.getByTestId("stage-designs").locator("li")).toHaveCount(1);
    await expect(one.getByTestId("stage-pick")).toHaveCount(0);
    await expect(one.getByTestId("stage-read-only")).toBeVisible();
    await expect(two.getByTestId("stage-agent")).toHaveText(["Layup", "FEA"]);
    await expect(two.getByTestId("plan-step-under")).toHaveText(["Layup", "FEA", "FEA"]);
    await expect(two.locator("[data-tool=add_plies]")).toContainText("Two 0° plies added to the spar caps from the root to 25 % of the half span");
    await expect(two.getByTestId("plan-approve")).toHaveText("Approve");
    await expect(card.getByTestId("plan-approve")).toHaveCount(1);
    // the change the stage proposes is drawn dashed on the wing and in the tree's rows of the part, under the agent's name; the wing is unchanged
    await expect(page.getByTestId("wing-proposed")).toHaveText("Layup · proposed: +2 × 0° plies in the spar caps, root to 25 % span");
    await expect(page.getByTestId("wing-model")).toHaveAttribute("data-proposed", "1");
    await expect(page.getByTestId("wing-proposed-badge")).toHaveText("Layup · 1 change");
    await expect(page.getByTestId("wing-proposed-spar_caps")).toContainText("Proposed, not applied");
    await expect(page.getByTestId("wing-proposed-spar_caps")).toContainText("+2 × 0° plies");
    await card.scrollIntoViewIfNeeded();
    await card.screenshot({ path: `${SHOTS}/stage-card-waiting.png`, style: ".chat-studio-composer { visibility: hidden !important; }" });
    await page.getByTestId("wing-proposed-spar_caps").scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${SHOTS}/stage-card-page.png` });

    // one approval for the stage, through the plan's own route; its steps tick off under their agents
    await two.getByTestId("plan-approve").click();
    await expect(two.locator("[data-tool=add_plies]")).toHaveAttribute("data-state", "done", { timeout: 15_000 });
    expect(sent.approved).toEqual([{ base: CONTRACT.planned.stages[1].plan.base }]);
    await expect(two.locator("[data-tool=check]")).toHaveAttribute("data-state", "running");
    await expect(card).toHaveAttribute("data-state", "waiting");
    await expect(page.getByTestId("wing-proposed")).toHaveCount(0); // approved: no longer a proposal
    await expect(page.getByTestId("wing-proposed-badge")).toHaveCount(0);

    // the check ends, the answer is given, both are reported, and the page asks the request to close the stage: done
    check.done = true;
    await expect(two.locator("[data-tool=answer]")).toHaveAttribute("data-state", "done", { timeout: 15_000 });
    await expect(card).toHaveAttribute("data-state", "done", { timeout: 15_000 });
    await expect(card.getByTestId("stage-heading")).toHaveText("Done · 2 stages");
    await expect(two).toHaveAttribute("data-state", "done");
    expect(sent.reported.sort()).toEqual(["2 done", "3 done"]);
    expect(bannedIn(await chat.innerText())).toEqual([]);
    await card.scrollIntoViewIfNeeded();
    await card.screenshot({ path: `${SHOTS}/stage-card-done.png`, style: ".chat-studio-composer { visibility: hidden !important; }" });
    expect(errors).toEqual([]);
  });
});

test("Change on a waiting stage: the next message is planned into the stage, and the new plan takes the old one's place (ADR-0191 amendment 7)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  // the request waiting and after the change, as the API answered them (tests/fixtures/orchestrator/wing-change.json)
  const change = JSON.parse(readFileSync("tests/fixtures/orchestrator/wing-change.json", "utf-8"));
  const changes: unknown[] = [];
  let refuse = true;
  await play(page, true);
  await page.route(/\/v1\/projects\/[^/]+\/requests(\/.*)?$/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path.endsWith("/change")) {
      changes.push(request.postDataJSON());
      if (refuse) { refuse = false; return json(route, { detail: "That change could not be planned, so the stage is as it was. Which part do you mean?" }, 422); }
      return json(route, change.changed);
    }
    if (path.endsWith("/requests")) return json(route, { ...change.waiting, state: "staged", stages: change.waiting.stages.map((s: object) => ({ ...s, state: "planned", plan: null, facts: null })) });
    return json(route, changes.length > 1 ? change.changed : change.waiting);
  });
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const chat = page.getByTestId("wing-chat");
  const box = chat.getByLabel("Message the wing assistant");
  await box.fill(ASK);
  await box.press("Enter");
  const card = chat.getByTestId("stage-card").last();
  await expect(card).toHaveAttribute("data-state", "waiting", { timeout: 15_000 });
  const two = card.locator("[data-stage='2']");
  await expect(two.locator("[data-tool=add_plies]")).toContainText("Two 0° plies");
  await expect(two.getByTestId("plan-edit")).toHaveText("Change");

  // Change, then kept as it is: nothing is asked
  await two.getByTestId("plan-edit").click();
  await expect(two.getByTestId("stage-changing")).toBeVisible();
  await two.getByTestId("stage-keep").click();
  await expect(two.getByTestId("stage-changing")).toHaveCount(0);

  // a change the planner could not plan leaves the stage as it was, with the reason
  await two.getByTestId("plan-edit").click();
  await box.fill("more plies there");
  await box.press("Enter");
  await expect(card.getByTestId("stage-problem")).toContainText("Which part do you mean?");
  await expect(two.locator("[data-tool=add_plies]")).toContainText("Two 0° plies");
  await expect(two.getByTestId("plan-approve")).toBeEnabled();

  // the change planned: the stage's plan is the new one, the change is said in the engineer's words, and the dashed proposal follows
  const more = change.changed.stages[1].changes[0] as string;
  await two.getByTestId("plan-edit").click();
  await box.fill(more);
  await box.press("Enter");
  await expect(two.getByTestId("stage-changed")).toHaveText(`Changed by you: “${more}”`);
  await expect(two.locator("[data-tool=add_plies]")).toContainText("Four 0° plies");
  await expect(card.getByTestId("stage-problem")).toHaveCount(0);
  await expect(card.getByTestId("plan-approve")).toHaveCount(1);
  await expect(page.getByTestId("wing-proposed")).toContainText("+4 × 0° plies");
  expect(changes).toEqual([{ change: "more plies there" }, { change: more }]);
  expect(bannedIn(await chat.innerText())).toEqual([]);
  await card.scrollIntoViewIfNeeded();
  await card.screenshot({ path: `${SHOTS}/stage-card-changed.png`, style: ".chat-studio-composer { visibility: hidden !important; }" });
  expect(errors).toEqual([]);
});

test("one approval a request: the engineer approves the first working stage, and the next one is approved by the page as its plan arrives (ADR-0191 amendment 8)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  // two working stages, made from the API's own answer: the contract's working stage twice, the second with a plan id of its own
  const base = CONTRACT.planned.stages[1];
  const second = "00000000-0000-4000-8000-0000000000b2";
  const JOB2 = "00000000-0000-4000-8000-0000000000c2";
  const stageOf = (n: number, state: string, plan: object | null) => ({ ...base, n, id: `00000000-0000-4000-8000-00000000000${n}`, from_result: n === 2, state, plan, facts: null });
  const at = (state: string, one: [string, boolean], two: [string, boolean]) => ({ ...CONTRACT.planned, state,
    stages: [stageOf(1, one[0], one[1] ? base.plan : null), stageOf(2, two[0], two[1] ? { ...base.plan, id: second } : null)] });
  const approved: string[] = [], reported: string[] = [];
  let closed = 0;
  const { check } = await play(page, true);
  check.done = true;
  await page.route(/\/v1\/projects\/[^/]+\/(requests|plans)(\/.*)?$/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const plan = /\/plans\/([^/]+)(\/approve|\/steps\/(\d+))?$/.exec(path);
    if (plan) {
      const [, id, tail, n] = plan;
      const job = id === second ? JOB2 : CONTRACT.approved.plan.job; // each stage's approval starts a check of its own
      const runs = CONTRACT.approved.runs.map((r: { answer?: { job_id?: string } }) => (r.answer?.job_id ? { ...r, answer: { ...r.answer, job_id: job } } : r));
      if (tail === "/approve") { approved.push(id); return json(route, { ...CONTRACT.approved, runs, plan: { ...CONTRACT.approved.plan, id, job } }); }
      if (n) { reported.push(`${id === second ? 2 : 1}:${n} ${(request.postDataJSON() as { state: string }).state}`); return json(route, { ...CONTRACT.approved.plan, id, job }); }
      return json(route, { ...base.plan, id });
    }
    if (path.endsWith("/requests")) return json(route, at("staged", ["planned", false], ["planned", false]));
    if (reported.includes("2:3 done")) return json(route, at("done", ["done", true], ["done", true]));
    if (reported.includes("1:3 done")) { // the first stage closes (working), then the next step plans the second
      closed += 1;
      return json(route, closed === 1 ? at("working", ["done", true], ["planned", false]) : at("waiting", ["done", true], ["waiting", true]));
    }
    return json(route, at("waiting", ["waiting", true], ["planned", false]));
  });
  await page.route(`**/v1/wings/checks/${JOB2}`, (route: Route) => json(route, { ...CONTRACT.approved.runs[0].answer, job_id: JOB2, state: "done", stage: null,
    stages: ["build", "solve", "modes"], stages_done: ["build", "solve", "modes"], report: CHECK }));
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const chat = page.getByTestId("wing-chat");
  const box = chat.getByLabel("Message the wing assistant");
  await box.fill(ASK);
  await box.press("Enter");
  const card = chat.getByTestId("stage-card").last();
  await expect(card).toHaveAttribute("data-state", "waiting", { timeout: 15_000 });
  const one = card.locator("[data-stage='1']");
  await expect(one.getByTestId("plan-approve")).toHaveText("Approve");
  await expect(one.getByTestId("stage-once")).toBeVisible(); // said before the tap: it covers the stage to come
  expect(approved).toEqual([]);

  await one.getByTestId("plan-approve").click();
  // the second stage is planned, approved by the page with no tap, carried and closed
  await expect(card).toHaveAttribute("data-state", "done", { timeout: 30_000 });
  expect(approved).toEqual([base.plan.id, second]);
  await expect(card.locator("[data-stage='2']")).toHaveAttribute("data-state", "done");
  await expect(card.getByTestId("plan-approve")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("where the API works no stages, the same sentence is read as before and no request is asked (ADR-0191)", async ({ page }) => {
  const { sent } = await play(page, false);
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const chat = page.getByTestId("wing-chat");
  const box = chat.getByLabel("Message the wing assistant");
  await box.fill(ASK);
  await box.press("Enter");
  await expect(chat.locator(".chat-message, [data-testid=wing-said], h4").last()).toBeVisible({ timeout: 15_000 });
  await expect(chat.getByTestId("stage-card")).toHaveCount(0);
  expect(sent.requested).toEqual([]);
});

test("a repair's sentence is worked as a stage on the repair the page holds, approved once, and closed on the repair the plan left (ADR-0191 amendment 10)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  // the request as the API answered it (tests/fixtures/orchestrator/repair-request.json), its stage carrying the planner's own plan
  // and approval of the longer sentence (tests/fixtures/planner/), and the engine's stored answers to the repair
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/repair-request.json", "utf-8"));
  const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf-8"));
  const stored = (name: string) => JSON.parse(readFileSync(`tests/fixtures/repair/${name}.json`, "utf-8"));
  const proposed = planner("repair-plan-answered"), approval = planner("repair-approve-answered");
  const agents = Object.fromEntries(proposed.steps.map((s: { n: number }) => [String(s.n), "Repair"]));
  const staged = { ...contract.staged, ask: proposed.ask };
  const at = (state: string, stage: string, plan: unknown) => ({ ...contract.planned, ask: proposed.ask, state,
    stages: [{ ...contract.planned.stages[0], state: stage, plan, step_agents: agents }] });
  const sent = { requested: [] as { ask: string; repair: unknown }[], advanced: [] as unknown[], planned: 0, approved: [] as unknown[], reported: [] as string[],
    analyzed: [] as unknown[] };
  let approved = false;
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/v1/workspace/assistant") return json(route, { proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
    if (path === "/v1/repairs/analyze") { sent.analyzed.push((request.postDataJSON() as { repair: unknown }).repair); return json(route, stored("example-answer")); }
    if (path === "/v1/repairs/sweeps") return json(route, { ...stored("example-sweep"), check: null });
    if (path === "/v1/workspace/repair-requests") { sent.requested.push(request.postDataJSON()); return json(route, staged); }
    if (path === `/v1/workspace/repair-requests/${staged.id}/advance`) {
      sent.advanced.push((request.postDataJSON() as { repair: unknown }).repair);
      if (!approved) return json(route, at("waiting", "waiting", proposed));
      const ended = sent.reported.includes("5 done");
      const plan = { ...approval.plan, steps: approval.plan.steps.map((s: { n: number }) => (s.n === 5 && ended ? { ...s, state: "done" } : s)) };
      return json(route, ended ? at("done", "done", plan) : at("waiting", "waiting", plan));
    }
    const plans = /^\/v1\/workspace\/repair-plans(?:\/([^/]+))?(\/approve|\/steps\/(\d+))?$/.exec(path);
    if (plans) {
      const [, planId, tail, n] = plans;
      if (!planId) { sent.planned += 1; return json(route, proposed); }
      if (tail === "/approve") { sent.approved.push(request.postDataJSON()); approved = true; return json(route, approval); }
      if (n) { sent.reported.push(`${n} ${(request.postDataJSON() as { state: string }).state}`); return json(route, approval.plan); }
      return json(route, approved ? approval.plan : proposed);
    }
    return json(route, { detail: "not in this scenario" }, 404);
  });
  await page.goto("/workspace/repair");
  const box = page.getByLabel("Message the repair assistant");
  await expect(box).toBeVisible();
  await expect.poll(() => sent.analyzed.length).toBeGreaterThan(0);
  await box.fill(proposed.ask);
  await box.press("Enter");

  // the sentence is listed as stages with the repair the page holds, and its stage planned on that repair; nothing is planned beside it
  const chat = page.getByTestId("repair-chat");
  const card = chat.getByTestId("stage-card");
  await expect(card).toHaveAttribute("data-state", "waiting", { timeout: 15_000 });
  expect(sent.requested).toEqual([{ ask: proposed.ask, repair: sent.analyzed.at(-1) }]);
  expect(sent.advanced).toEqual([sent.requested[0].repair]);
  expect(sent.planned).toBe(0);
  await expect(card.getByTestId("stage-heading")).toHaveText("One stage");
  await expect(card.getByTestId("stage-aside")).toHaveText("Nothing changes until you approve");
  await expect(card.getByTestId("stage-agent")).toHaveText(["Repair"]);
  const plan = card.getByTestId("plan-card");
  await expect(plan).toHaveAttribute("data-in-stage", "true");
  await expect(plan.getByTestId("plan-step-under")).toHaveText(["Repair", "Repair", "Repair", "Repair", "Repair"]);
  await expect(plan.getByTestId("plan-approve")).toHaveText("Approve");
  await expect(plan.getByTestId("plan-edit")).toHaveText("Change");
  await expect(card.getByTestId("stage-once")).toHaveCount(0); // one working stage: its approval covers nothing more
  await card.scrollIntoViewIfNeeded();
  await card.screenshot({ path: `${SHOTS}/stage-card-repair-waiting.png`, style: ".chat-studio-composer { visibility: hidden !important; }" });

  // approved once: the server works the sweep, the pick, the solve and the bond; the page answers, reports, and the stage is closed
  // with the repair the plan left
  await plan.getByTestId("plan-approve").click();
  await expect(card).toHaveAttribute("data-state", "done", { timeout: 20_000 });
  expect(sent.approved).toEqual([{ repair: sent.requested[0].repair, base: proposed.base }]);
  expect(sent.reported).toContain("5 done");
  expect(sent.advanced.at(-1)).toEqual(approval.repair);
  await expect(card.getByTestId("stage-heading")).toHaveText("Done");
  await expect(card.locator("li[data-stage='1']")).toHaveAttribute("data-mark", "done");
  await expect(card.getByTestId("plan-run-sweep").getByTestId("repair-sweep-heading")).toHaveText("Step length 4 mm: still elastic at 300 N/mm");
  await expect(card.getByTestId("plan-answer-heading")).toHaveText("The adhesive's elastic limit in shear, at 259.8 N/mm");
  await expect(chat.getByTestId("repair-preview")).toHaveCount(0); // no change is suggested unasked inside a request
  expect(bannedIn(await chat.innerText())).toEqual([]);
  await page.setViewportSize({ width: 1440, height: 2400 });
  await card.scrollIntoViewIfNeeded();
  await card.screenshot({ path: `${SHOTS}/stage-card-repair-done.png`, style: ".chat-studio-composer { visibility: hidden !important; }" });
  expect(errors).toEqual([]);
});
