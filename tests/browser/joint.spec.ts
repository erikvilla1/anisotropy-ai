import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { bannedIn } from "../../lib/studio-copy";
import { pageErrors } from "./page-errors";
import { drawnAsLegend } from "./pixels";

/** The bonded joint's page (ADR-0184), with the API played from the engine's own answers to the page's example (tests/fixtures/joint,
 * written by scripts/joint-fixtures.py and checked against the API by api/tests/test_joints_api.py). What the page sends is recorded,
 * so each test can say what was asked. */
const read = (name: string) => JSON.parse(readFileSync(`tests/fixtures/joint/${name}.json`, "utf-8"));
const LOADED = read("example-answer"), UNLOADED = read("example-limit"), TWO = read("example-two-adhesives");

type Sent = { joint?: Record<string, unknown> & { steps?: Record<string, number>[]; adhesives?: Record<string, unknown>[]; applied?: unknown } };

/** Plays the joint's route: the loaded example's answer while a load is stated, the unloaded one's otherwise (or `answerFor`'s), each
 * with the table sent as the table read; a refusal when `refuse` says so. */
async function playJoints(page: Page, refuse: (body: Sent) => string | null = () => null,
  answerFor: (body: Sent) => Record<string, unknown> = (body) => (body.joint?.applied ? LOADED : UNLOADED)): Promise<Sent[]> {
  const sent: Sent[] = [];
  await page.route(/\/v1\/.*/, (route: Route) => {
    const path = new URL(route.request().url()).pathname;
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path.endsWith("/v1/joints/analyze")) {
      const body = route.request().postDataJSON() as Sent;
      sent.push(body);
      const refused = refuse(body);
      if (refused) return reply(422, { detail: refused });
      return reply(200, { ...answerFor(body), joint: body.joint });
    }
    return reply(404, { detail: "not in this scenario" });
  });
  return sent;
}

/** The page opens with no joint stated (amendment 31): the tests of what it does with one start from its example, by its button. */
async function openExample(page: Page): Promise<void> {
  await page.goto("/workspace/joint");
  await page.getByTestId("joint-example").click();
  await openRows(page);
}

/** Opens every folded row of the model tree: at rest only the load and the steps are open (ADR-0227 amendment 4). */
async function openRows(page: Page): Promise<void> {
  await page.getByTestId("joint-rail").locator("details:not(.joint-own-moduli)").evaluateAll((all) => all.forEach((el) => { (el as HTMLDetailsElement).open = true; }));
}

/** Whether the model area offers to show something, under More: with one thing to show there is no such button. */
async function offered(page: Page, line: string): Promise<boolean> {
  const more = page.getByTestId("joint-menu-more");
  if (!await more.count()) return false;
  await more.click();
  await expect(page.locator(".st-menu-list")).toBeVisible();
  const has = await page.getByTestId(line).count() > 0;
  await page.keyboard.press("Escape");
  return has;
}

/** A line of one of the menus over the model; a list of things shown or not stays open until it is closed. */
async function fromMenu(page: Page, menu: string, line: string): Promise<void> {
  await page.getByTestId(menu).click();
  await page.locator(".st-menu-list").locator(line).click();
  await page.keyboard.press("Escape");
}

test("a bonded joint is picked at the FEA start and opens with none stated; the example is a tap away, its answer in the band under the model and what it leaves out under Details", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await playJoints(page);
  await page.goto("/workspace/fea");
  await page.getByTestId("fea-start-kinds").locator("[data-kind=joint]").click();
  await expect(page).toHaveURL(/\/workspace\/joint\/?(?:\?c=[^&]*)?$/);
  await expect(page.locator(".cv-kind > span")).toHaveText("FEA · Bonded joint");
  // nothing is stated, so nothing is worked and no value is shown that the engineer did not give
  await expect(page.getByTestId("joint-stage")).toHaveAttribute("data-state", "empty");
  await expect(page.getByTestId("joint-steps-0-length")).toHaveValue("");
  await expect(page.getByTestId("joint-headline")).toHaveCount(0);
  await page.waitForTimeout(700);
  expect(sent).toEqual([]);
  await page.getByTestId("joint-example").click();
  await expect(page.getByTestId("joint-headline")).toHaveText("The adhesive stays elastic at 250 N/mm: its elastic limit is 386.1 N/mm");
  await expect(page.getByTestId("joint-factor")).toContainText("No factor of safety is applied.");
  await expect(page.getByTestId("joint-factor")).toContainText("No other lowering of a strength or raising of a load is counted.");
  await expect(page.getByTestId("joint-rows").locator("dt")).toHaveText(["Largest shear, by hand", "Where", "Elastic limit"]);
  await expect(page.getByTestId("joint-rows").locator("dd")).toHaveText(["22.66 MPa", "start of step 1 (0 mm)", "386.1 N/mm"]);
  await expect(page.getByTestId("joint-not-strength")).toContainText("It is not the joint's strength");
  await expect(page.getByTestId("joint-drawing")).toBeVisible();
  await expect(page.getByTestId("joint-chart").locator("polyline")).toHaveCount(1);
  expect(sent.at(-1)?.joint).toEqual(JSON.parse(readFileSync("lib/joint-example.json", "utf-8")));
  // the band says beside the numbers what the limit is not; what the answer leaves out is said first under Details
  await page.getByTestId("details-toggle").click();
  const scope = page.getByTestId("joint-scope-details");
  await expect(scope).toBeVisible();
  await expect(scope).toContainText("Peel, and the bending from the offset between the two adherends' load paths");
  await expect(scope).toContainText("An adhesive that yields");
  await page.getByTestId("details-close").click();
  expect(bannedIn(await page.getByTestId("joint-assistant").innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("a change is worked at once, steps and adhesives are added, and with no load each adhesive is shown at its own limit", async ({ page }) => {
  const sent = await playJoints(page);
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  // the conversation offers what to ask of a joint nothing has been said of
  await expect(page.getByTestId("joint-chat-begin")).toContainText("Ask, or say what to change");
  await page.getByTestId("joint-steps-0-length").fill("10");
  await expect.poll(() => sent.at(-1)?.joint?.steps?.[0]?.length).toBe(10);
  const before = sent.length;
  await page.getByTestId("joint-step-add").click();
  await expect.poll(() => sent.at(-1)?.joint?.steps?.length).toBe(5);
  expect(sent.length).toBeGreaterThan(before);
  await page.getByTestId("joint-adhesive-add").click();
  await expect.poll(() => sent.at(-1)?.joint?.adhesives?.length).toBe(2);
  expect(sent.at(-1)?.joint?.adhesives?.[1]).toEqual({ shear_modulus: 700, thickness: 0.15, shear_strength: 35 });
  // the load emptied: the table leaves it out, and the page shows each adhesive at its elastic limit
  await page.getByTestId("joint-applied-load").fill("");
  await expect.poll(() => sent.at(-1)?.joint && "applied" in sent.at(-1)!.joint!).toBe(false);
  await expect(page.getByTestId("joint-headline")).toHaveText("The adhesive's elastic limit is 386.1 N/mm");
  await expect(page.getByTestId("joint-chart-at")).toHaveText("at 386.1 N/mm");
  // kept in this browser: a reload opens the same joint
  await page.reload();
  await expect(page.getByTestId("joint-steps-0-length")).toHaveValue("10");
  await expect(page.getByTestId("joint-step")).toHaveCount(5);
});

test("Details shows every adhesive's forces at the steps' boundaries and the load each step passes, in the engine's numbers (ADR-0184 amendment 5)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await playJoints(page, () => null, (body) => ((body.joint?.adhesives?.length ?? 1) > 1 ? TWO : LOADED));
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  await page.getByTestId("joint-adhesive-add").click();
  await page.getByTestId("joint-adhesives-1-name").fill("paste adhesive");
  await page.getByTestId("joint-adhesives-1-shear-modulus").fill("1100");
  await page.getByTestId("joint-adhesives-1-thickness").fill("0.25");
  await page.getByTestId("joint-adhesives-1-shear-strength").fill("30");
  await expect.poll(() => sent.at(-1)?.joint).toEqual(TWO.joint);
  await page.getByTestId("details-toggle").click();
  const forces = page.getByTestId("joint-forces");
  // each adherend heads a group, an adhesive's column under it
  await expect(forces.locator("thead th")).toHaveText(["From the start (mm)", "Boundary", "left laminate (N/mm)", "right laminate (N/mm)",
    "film adhesive", "paste adhesive", "film adhesive", "paste adhesive"]);
  await expect(forces.locator("tbody tr")).toHaveCount(5);
  await expect(forces.locator("tbody tr").nth(1).locator("td")).toHaveText(["8", "Between steps 1 and 2", "177.8", "177.9", "72.18", "72.13"]);
  // the table fits the Details column: nothing is hidden sideways
  expect(await forces.evaluate((el) => el.scrollWidth <= (el.parentElement as HTMLElement).clientWidth + 1)).toBe(true);
  const loads = page.getByTestId("joint-step-loads");
  await expect(loads.locator("thead th")).toHaveText(["Step", "film adhesive (N/mm)", "paste adhesive (N/mm)"]);
  await expect(loads.locator("tbody tr").first().locator("td")).toHaveText(["1", "72.18", "72.13"]);
  // at each elastic limit (the switch sits on the stage, under Details), both tables change to each adhesive's own limit
  await page.getByTestId("details-close").click();
  await page.getByTestId("joint-basis-limit").click();
  await page.getByTestId("details-toggle").click();
  await expect(forces.locator("caption")).toHaveText("Each adherend's force per unit width at the steps' boundaries, each adhesive at its own elastic limit load.");
  await expect(forces.locator("tbody tr").first().locator("td").nth(3)).toHaveText("339.8");
  expect(errors).toEqual([]);
});

test("a joint the engine refuses says so in its words and keeps the last answer", async ({ page }) => {
  await playJoints(page, (body) => (body.joint?.steps?.[1] && !("length" in body.joint.steps[1]) ? "Step 2 is missing: length" : null));
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  await page.getByTestId("joint-steps-1-length").fill("");
  await expect(page.getByTestId("joint-answer").getByRole("alert")).toContainText("Step 2 is missing: length");
  await expect(page.getByTestId("project-status")).toHaveAttribute("data-state", "stale");
  await expect(page.getByTestId("joint-headline")).toContainText("its elastic limit is 386.1 N/mm");
});

/** The planner's contract (tests/fixtures/planner/joint-*.json, written by api/tests/test_joint_planner.py from the API's own answers). */
const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf-8"));

test("with a model reading, a joint stated in words is planned, approved once, becomes the page's, and its question is answered and reported (ADR-0184 amendment 2)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const proposed = planner("joint-plan-proposed"), approval = planner("joint-approve");
  const sent = { asked: [] as { ask: string; joint: unknown }[], approved: [] as { joint: unknown; base: string }[], reported: [] as { n: number; state: string }[] };
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: true, provider: "anthropic", model: "claude-stand-in" });
    if (path === "/v1/joints/analyze") { // the joint the approval left is answered as the approval answered it; the example as the engine did
      const body = request.postDataJSON() as { joint: { units?: string } };
      return reply(200, { ...LOADED, joint: body.joint, report: body.joint.units === "US" ? approval.report : LOADED.report });
    }
    const plans = /^\/v1\/workspace\/joint-plans(?:\/([^/]+))?(\/approve|\/steps\/(\d+))?$/.exec(path);
    if (plans) {
      const [, planId, tail, n] = plans;
      if (!planId) { sent.asked.push(request.postDataJSON()); return reply(200, proposed); }
      if (tail === "/approve") { sent.approved.push(request.postDataJSON()); return reply(200, approval); }
      if (n) { sent.reported.push({ n: Number(n), state: (request.postDataJSON() as { state: string }).state }); return reply(200, approval.plan); }
      return reply(200, proposed);
    }
    return reply(404, { detail: "not in this scenario" });
  });
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  const chat = page.getByTestId("joint-chat");

  // a question of the result is the page's own, from the engine's answer: no plan
  const box = chat.getByLabel("Message the joint assistant");
  await box.fill("where is the shear stress highest?");
  await box.press("Enter");
  await expect(chat.getByTestId("joint-chat-heading").last()).toHaveText("22.66 MPa, at the start of step 1 (0 mm)");
  expect(sent.asked).toEqual([]);

  // a joint stated in words: planned with the joint the page holds, shown before anything changes
  await box.fill(proposed.ask);
  await box.press("Enter");
  const card = chat.getByTestId("plan-card").last();
  await expect(card).toHaveAttribute("data-state", "proposed", { timeout: 15_000 });
  expect(sent.asked).toEqual([{ ask: proposed.ask, joint: JSON.parse(readFileSync("lib/joint-example.json", "utf-8")) }]);
  await expect(card.locator("[data-tool=describe]")).toContainText("State the joint anew: in US (in, Msi, ksi, lb/in)");
  await expect(card.getByTestId("plan-approve")).toHaveText("Approve");

  // one approval: the joint the server described becomes the page's, worked by hand, and the plan's question is answered from it
  await card.getByTestId("plan-approve").click();
  await expect.poll(() => sent.approved).toEqual([{ joint: JSON.parse(readFileSync("lib/joint-example.json", "utf-8")), base: proposed.base }]);
  await expect(page.getByTestId("joint-step")).toHaveCount(3);
  await expect(card.getByTestId("plan-answer-heading")).toContainText(/ksi, at the (?:start|end) of step \d/);
  await expect.poll(() => sent.reported).toEqual([{ n: 2, state: "done" }]);
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("the answer says it is still the example's, and that a stopped request changed nothing, until a joint is approved (ADR-0184 amendment 19)", async ({ page }) => {
  const proposed = planner("joint-plan-proposed"), approval = planner("joint-approve");
  let asked = 0;
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: true, provider: "anthropic", model: "claude-stand-in" });
    if (path === "/v1/joints/analyze") {
      const body = request.postDataJSON() as { joint: { units?: string } };
      return reply(200, { ...LOADED, joint: body.joint, report: body.joint.units === "US" ? approval.report : LOADED.report });
    }
    if (path === "/v1/workspace/joint-plans") {
      asked += 1;
      return reply(200, asked === 1 ? { ...proposed, state: "refused", steps: [], reason: "The plan states a value the sentence does not." } : proposed);
    }
    if (path.endsWith("/approve")) return reply(200, approval);
    return reply(200, approval.plan);
  });
  await openExample(page);
  const basis = page.getByTestId("answer-basis");
  await expect(basis).toHaveText("This is our example joint, not yours: every value here is the example's.");
  const chat = page.getByTestId("joint-chat"), box = chat.getByLabel("Message the joint assistant");
  await box.fill(proposed.ask);
  await box.press("Enter");
  await expect(chat.getByTestId("plan-card").last()).toHaveAttribute("data-state", "refused", { timeout: 15_000 });
  await expect(basis).toContainText("Your last message changed nothing here. This is the joint as it was before it.");
  await box.fill(proposed.ask);
  await box.press("Enter");
  const card = chat.getByTestId("plan-card").last();
  await expect(card).toHaveAttribute("data-state", "proposed", { timeout: 15_000 });
  await expect(basis).not.toContainText("Your last message");
  await card.getByTestId("plan-approve").click();
  await expect(page.getByTestId("joint-step")).toHaveCount(3);
  await expect(basis).toHaveCount(0);
});

test("a joint stated at the FEA start opens the joint's page, and its sentence is planned there once, as typed (ADR-0184 amendment 3)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const proposed = planner("joint-plan-proposed");
  const asked: { ask: string }[] = [];
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: true, provider: "anthropic", model: "claude-stand-in" });
    if (path === "/v1/joints/analyze") return reply(200, { ...LOADED, joint: (request.postDataJSON() as Sent).joint });
    if (path === "/v1/workspace/joint-plans") { asked.push(request.postDataJSON()); return reply(200, proposed); }
    return reply(404, { detail: "not in this scenario" });
  });
  await page.goto("/workspace/fea");
  const said = "a steel strap bonded into a carbon panel with a stepped lap joint, three steps 0.4 in long, 2500 lb/in";
  const box = page.getByLabel("Message the FEA assistant");
  await box.fill(said);
  await box.press("Enter");
  await expect(page).toHaveURL(/\/workspace\/joint\/?(?:\?c=[^&]*)?$/); // a joint, though a panel is a plate's word too
  const chat = page.getByTestId("joint-chat");
  await expect(chat.getByTestId("plan-card").last()).toHaveAttribute("data-state", "proposed", { timeout: 15_000 });
  await expect(chat.locator(".chat-user").first()).toHaveText(said);
  expect(asked.map((a) => a.ask)).toEqual([said]);

  // the pick says the kind only: the page opens with no joint stated and nothing is asked
  await page.goto("/workspace/fea");
  await page.locator(".ws-start-kind[data-kind=joint]").click();
  await expect(page).toHaveURL(/\/workspace\/joint\/?(?:\?c=[^&]*)?$/);
  await expect(page.getByTestId("joint-stage")).toHaveAttribute("data-state", "empty");
  expect(asked).toHaveLength(1);

  // words that only ask for a joint head its talk, answered by the page they opened, and nothing is asked (ADR-0124 amendment 1)
  await page.goto("/workspace/fea");
  await page.getByLabel("Message the FEA assistant").fill("set up a bonded joint");
  await page.getByLabel("Message the FEA assistant").press("Enter");
  await expect(page).toHaveURL(/\/workspace\/joint\/?(?:\?c=[^&]*)?$/);
  await expect(page.getByTestId("joint-chat").locator(".chat-user").first()).toHaveText("set up a bonded joint");
  await expect(page.getByTestId("joint-chat-answer").first()).toHaveAttribute("data-kind", "opened");
  await expect(page.getByTestId("joint-chat-answer").first()).toContainText("A value you leave out is asked for, never filled in.");
  expect(asked).toHaveLength(1);
  expect(errors).toEqual([]);
});

test("a place is answered for the joint last worked, and says so where the page's joint has changed since (ADR-0184 amendment 61)", async ({ page }) => {
  const AT = read("example-at"), asked: { applied?: { load?: number }; adhesives?: { thickness?: number }[] }[] = [];
  let slow = false;
  await page.route(/\/v1\/.*/, async (route: Route) => {
    const path = new URL(route.request().url()).pathname, reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: false, provider: null, model: null });
    if (path !== "/v1/joints/analyze") return reply(404, { detail: "not in this scenario" });
    const { joint } = route.request().postDataJSON() as { joint: (typeof asked)[number] & { stations?: { at?: unknown } } };
    if (joint.stations?.at) { asked.push(joint); if (slow) await new Promise((done) => setTimeout(done, 1500)); return reply(200, { ...AT, joint }); }
    return joint.applied?.load === 3000 ? reply(503, { detail: "The service is busy." }) : reply(200, { ...LOADED, joint });
  });
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  const chat = page.getByTestId("joint-chat"), box = chat.getByLabel("Message the joint assistant"), last = chat.getByTestId("joint-chat-answer").last();
  const say = async (text: string) => { await box.fill(text); await box.press("Enter"); };
  const PLACE = "what is the shear stress at the middle of step 2?", SINCE = "The joint on the page has been changed since, and this is not an answer for it.";
  await say(PLACE);
  await expect(last).toContainText("Solved for:");
  await expect(last).not.toContainText(SINCE);
  const solved = /Solved for: a single lap of 4 steps, overlap 32\smm, bondline 0\.15\smm, load 250\sN\/mm\./;
  await expect(last).toContainText(solved);

  slow = true; // the bondline is changed while the place is worked
  await say(PLACE);
  await expect.poll(() => asked.length).toBe(2);
  await page.locator("#joint-adhesives-0-thickness").fill("0.03");
  await expect(chat.getByTestId("joint-chat-answer")).toHaveCount(2);
  await expect(last).toContainText(solved);
  await expect(last).toContainText(SINCE);
  expect(asked[1].adhesives?.[0].thickness).toBe(0.15);
  slow = false;
  await say(PLACE); // the page has worked the change by now: it is the joint answered
  await expect(last).toContainText(/bondline 0\.03\smm/);
  await expect(last).not.toContainText(SINCE);

  await page.getByTestId("joint-applied-load").fill("3000"); // the service cannot work this one
  await expect(page.getByTestId("joint-headline")).toContainText("updating for your last change");
  await say(PLACE);
  await expect(last).toContainText(SINCE);
  await expect(last).toContainText(/load 250\sN\/mm/);
  await expect(last).not.toContainText("3000");
  expect(asked.at(-1)?.applied?.load).toBe(250);
  await say("what is the shear stress at the middle of step 2 now?");
  await expect(chat.getByTestId("joint-chat-heading").last()).toHaveText("The change has not been worked");
  await expect(last).not.toContainText("MPa");
  await say("what is the shear stress at the middle of step 2 at 3000 N/mm?");
  await expect(last).not.toContainText("MPa");
  await say("what is the peak shear stress?");
  await expect(last).toContainText(/load 250\sN\/mm/);
  await expect(last).toContainText(SINCE);
});

test("a factor of safety set on the page and not worked yet is in no answer of the joint last worked, and a factor written before it stays not counted there (ADR-0184 amendments 50 and 61)", async ({ page }) => {
  await page.route(/\/v1\/.*/, async (route: Route) => {
    const path = new URL(route.request().url()).pathname, reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: false, provider: null, model: null });
    if (path !== "/v1/joints/analyze") return reply(404, { detail: "not in this scenario" });
    const { joint } = route.request().postDataJSON() as { joint: { safety?: { factor?: number } } };
    return joint.safety?.factor ? reply(503, { detail: "The service is busy." }) : reply(200, { ...LOADED, joint });
  });
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  const chat = page.getByTestId("joint-chat"), box = chat.getByLabel("Message the joint assistant"), last = chat.getByTestId("joint-chat-answer").last();
  const say = async (text: string) => { await box.fill(text); await box.press("Enter"); };
  await say("Does it stay elastic?");
  await expect(last).toContainText("Yes, it stays elastic at 250 N/mm, with no factor of safety");
  await say("Use a factor of safety of 2 on the load."); // nobody reads it here, so it is counted nowhere
  await page.locator("#joint-safety-factor").fill("2");
  await expect(page.getByTestId("joint-headline")).toContainText("updating for your last change");
  await say("Does it stay elastic?");
  await expect(last).toContainText("The joint on the page has been changed since, and this is not an answer for it.");
  await expect(last).not.toContainText("Yes");
  await expect(last).toContainText(/factor of safety/i);
});

test("a question at a place is worked out there by hand on the joint the page holds, which stays as it was; a place off the joint says so (ADR-0184 amendment 4)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const AT = read("example-at");
  const sent: Sent[] = [];
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: false, provider: null, model: null });
    if (path === "/v1/joints/analyze") {
      const body = request.postDataJSON() as Sent & { joint: { stations?: { at?: { x?: number }[] } } };
      sent.push(body);
      const at = body.joint.stations?.at;
      if (at?.[0]?.x === 40) return reply(422, { detail: "Place 1, x = 40 mm, is not on the joint: it runs from 0 to 32 mm" });
      return reply(200, { ...(at ? AT : LOADED), joint: body.joint });
    }
    return reply(404, { detail: "not in this scenario" });
  });
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  const chat = page.getByTestId("joint-chat");
  const box = chat.getByLabel("Message the joint assistant");
  const before = sent.length;
  await box.fill("what is the shear stress at the middle of step 2?");
  await box.press("Enter");
  await expect(chat.getByTestId("joint-chat-heading").last()).toHaveText("4.773 MPa, at the middle of step 2 (12 mm)");
  await expect(chat.getByTestId("joint-chat-answer").last()).toContainText("the right laminate 99.37 N/mm");
  const asked = sent.slice(before);
  expect(asked).toHaveLength(1);
  expect((asked[0].joint as { stations?: unknown }).stations).toEqual({ at: [{ step: 2, fraction: 0.5 }] });
  await expect(page.getByTestId("joint-headline")).toBeVisible(); // the page's own answer stays: the place was asked of a copy

  await box.fill("and the shear at 40 mm?");
  await box.press("Enter");
  await expect(chat.getByTestId("joint-chat-heading").last()).toHaveText("That place can't be answered");
  await expect(chat.getByTestId("joint-chat-answer").last()).toContainText("is not on the joint: it runs from 0 to 32 mm");
  expect(errors).toEqual([]);
});

test("a joint stated in words is worked as a stage on the table the page holds, approved once, answered, and closed on the joint the plan left (ADR-0191 amendment 11)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  // the request as the API answered it (tests/fixtures/orchestrator/joint-request.json, written by api/tests/test_orchestrator.py), its
  // stage carrying the planner's own plan and approval of the same sentence
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/joint-request.json", "utf-8"));
  const proposed = planner("joint-plan-proposed"), approval = planner("joint-approve");
  const example = JSON.parse(readFileSync("lib/joint-example.json", "utf-8"));
  const at = (state: string, stage: string, plan: unknown) => ({ ...contract.planned, state, stages: [{ ...contract.planned.stages[0], state: stage, plan }] });
  const sent = { requested: [] as unknown[], advanced: [] as { joint: unknown }[], planned: 0, approved: [] as unknown[], reported: [] as string[] };
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
    if (path === "/v1/joints/analyze") {
      const body = request.postDataJSON() as { joint: { units?: string } };
      return reply(200, { ...LOADED, joint: body.joint, report: body.joint.units === "US" ? approval.report : LOADED.report });
    }
    if (path === "/v1/workspace/joint-requests") { sent.requested.push(request.postDataJSON()); return reply(200, contract.staged); }
    if (path === `/v1/workspace/joint-requests/${contract.staged.id}/advance`) {
      sent.advanced.push(request.postDataJSON());
      if (!sent.approved.length) return reply(200, at("waiting", "waiting", proposed));
      const ended = sent.reported.includes("2 done");
      const plan = { ...approval.plan, state: ended ? "done" : "running", steps: approval.plan.steps.map((s: { n: number }) => (s.n === 2 && ended ? { ...s, state: "done" } : s)) };
      return reply(200, ended ? at("done", "done", plan) : at("waiting", "waiting", plan));
    }
    const plans = /^\/v1\/workspace\/joint-plans(?:\/([^/]+))?(\/approve|\/steps\/(\d+))?$/.exec(path);
    if (plans) {
      const [, planId, tail, n] = plans;
      if (!planId) { sent.planned += 1; return reply(200, proposed); }
      if (tail === "/approve") { sent.approved.push(request.postDataJSON()); return reply(200, approval); }
      if (n) { sent.reported.push(`${n} ${(request.postDataJSON() as { state: string }).state}`); return reply(200, approval.plan); }
      return reply(200, sent.approved.length ? approval.plan : proposed);
    }
    return reply(404, { detail: "not in this scenario" });
  });
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  const chat = page.getByTestId("joint-chat");
  const box = chat.getByLabel("Message the joint assistant");
  await box.fill(contract.staged.ask);
  await box.press("Enter");

  // the sentence is listed as stages with the table the page holds, and its stage planned on it; no plan is asked beside it
  const card = chat.getByTestId("stage-card");
  await expect(card).toHaveAttribute("data-state", "waiting", { timeout: 15_000 });
  expect(sent.requested).toEqual([{ ask: contract.staged.ask, joint: example }]);
  expect(sent.advanced).toEqual([{ joint: example }]);
  expect(sent.planned).toBe(0);
  await expect(card.getByTestId("stage-heading")).toHaveText("One stage");
  await expect(card.getByTestId("stage-agent")).toHaveText(["FEA"]);
  const plan = card.getByTestId("plan-card");
  await expect(plan).toHaveAttribute("data-in-stage", "true");
  await expect(plan.getByTestId("plan-step-under")).toHaveText(["FEA", "FEA"]);
  await expect(plan.getByTestId("plan-edit")).toHaveText("Change");

  // approved once: the joint the server described becomes the page's, the page answers and reports, and the stage is closed with it
  await plan.getByTestId("plan-approve").click();
  await expect(card).toHaveAttribute("data-state", "done", { timeout: 20_000 });
  expect(sent.approved).toEqual([{ joint: example, base: proposed.base }]);
  expect(sent.reported).toEqual(["2 done"]);
  expect(sent.advanced.at(-1)).toEqual({ joint: approval.joint });
  await expect(page.getByTestId("joint-step")).toHaveCount(3);
  await expect(card.getByTestId("stage-heading")).toHaveText("Done");
  await expect(card.getByTestId("plan-answer-heading")).toContainText(/ksi, at the (?:start|end) of step \d/);
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("a check of the hand answer by the solid model is planned with what the sentence states, run by the page after the approval, and said with its three things apart (ADR-0231 amendment 4)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const proposed = planner("joint-plan-check"), approval = planner("joint-approve-check");
  const check = JSON.parse(readFileSync("tests/fixtures/joint/held-check.json", "utf-8"));
  const sent = { checked: [] as unknown[], reported: [] as { n: number; state: string }[] };
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: true, provider: "anthropic", model: "claude-stand-in" });
    if (path === "/v1/joints/analyze") {
      const body = request.postDataJSON() as { joint: { steps: unknown[] } };
      return reply(200, { ...LOADED, joint: body.joint, report: body.joint.steps.length === approval.joint.steps.length ? approval.report : LOADED.report });
    }
    if (path === "/v1/joints/check") { sent.checked.push(request.postDataJSON()); return reply(200, { run_id: null, headline: check.headline, report: check.report }); }
    const plans = /^\/v1\/workspace\/joint-plans(?:\/([^/]+))?(\/approve|\/steps\/(\d+))?$/.exec(path);
    if (plans) {
      const [, planId, tail, n] = plans;
      if (!planId) return reply(200, proposed);
      if (tail === "/approve") return reply(200, approval);
      if (n) { sent.reported.push({ n: Number(n), state: (request.postDataJSON() as { state: string }).state }); return reply(200, approval.plan); }
      return reply(200, proposed);
    }
    return reply(404, { detail: "not in this scenario" });
  });
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  const chat = page.getByTestId("joint-chat");
  const box = chat.getByLabel("Message the joint assistant");
  await box.fill(proposed.ask);
  await box.press("Enter");
  const card = chat.getByTestId("plan-card").last();
  await expect(card).toHaveAttribute("data-state", "proposed", { timeout: 15_000 });
  // the plan shows what the solid is made with, for the one approval: nothing of it is assumed
  await expect(card.locator("[data-tool=check]")).toContainText("width 20 mm; Poisson's ratios 0.28 (load-in adherend), 0.33 (load-out adherend), 0.4 (adhesive)");
  expect(sent.checked).toEqual([]);
  await card.getByTestId("plan-approve").click();
  // the page runs the check on the joint the plan left, with the step's values, and says what it found
  await expect.poll(() => sent.checked, { timeout: 15_000 }).toEqual([{ joint: approval.joint, adhesive: 1, width: 20, poisson_load_in: 0.28, poisson_load_out: 0.33, poisson_adhesive: 0.4 }]);
  await expect(card.getByTestId("plan-answer-heading").first()).toContainText("Checked by a solid model: inside the steps within");
  await expect(card).toContainText("First the model itself: under the hand calculation's assumptions it agrees with the hand answer within");
  await expect(card).toContainText("is not known from this model");
  await expect.poll(() => [...sent.reported].sort((a, b) => a.n - b.n)).toEqual([{ n: 1, state: "done" }, { n: 2, state: "done" }]);
  // the page shows the model as it was solved and the two answers side by side (ADR-0231 amendment 5)
  const finest = check.report.solid.meshes.at(-1).elements;
  const solid = page.getByTestId("joint-solid");
  await expect(solid).toHaveAttribute("data-bricks", String(finest));
  await expect(solid).toHaveAttribute("data-display", "shear");
  await expect(page.getByTestId("joint-solid-legend")).toContainText("Adhesive shear stress, MPa");
  await drawnAsLegend(page, page.getByTestId("joint-solid"), page.getByTestId("joint-solid-legend"), 8);
  await expect(page.getByTestId("joint-solid-setup")).toContainText("Tension of 150 N/mm (the load stated)");
  await expect(solid).toHaveAttribute("data-look", "apart"); // it opens with the bond in sight
  await expect(page.getByTestId("joint-solid-apart-note")).toContainText("Adhesive drawn 5× its thickness");
  await page.getByTestId("joint-solid-look").click();
  await expect(solid).toHaveAttribute("data-look", "whole");
  await fromMenu(page, "joint-solid-layers", '[data-testid="joint-solid-bonding"]');
  await expect(page.getByTestId("joint-solid-setup")).toContainText("bonded, with no sliding");
  await fromMenu(page, "joint-solid-display", "[data-pick=materials]");
  await expect(page.getByTestId("joint-solid-legend")).toContainText("Adhesive ·");
  await fromMenu(page, "joint-solid-display", "[data-pick=peel]");
  await expect(page.getByTestId("joint-solid-legend")).toContainText("Adhesive peel stress, MPa");
  await expect(page.getByTestId("joint-beside-chart").locator("polyline[data-series]")).toHaveCount(2);
  await expect(page.getByTestId("joint-check-line")).toContainText("Checked by a solid model: inside the steps within");
  // once the joint changes, the check is no longer this joint's
  await page.getByTestId("joint-step").first().locator("input").first().fill("13");
  await expect(page.getByTestId("joint-check-stale")).toBeVisible();
  await expect(solid).toHaveCount(0);
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("an adhesive with a plastic strain is worked to the load it fails at: the headline, its yielded lengths, its strain and the three states", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const YIELDS = read("example-yields"), PAST = read("example-past-failure");
  const sent = await playJoints(page, () => null, (body) => {
    if (!body.joint?.adhesives?.[0]?.plastic_strain) return LOADED;
    return (body.joint.applied as { load: number }).load > 1000 ? PAST : YIELDS;
  });
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  await expect(page.getByTestId("joint-basis-failure")).toHaveCount(0);
  await expect(page.getByTestId("joint-strain-chart")).toHaveCount(0);
  await page.getByTestId("joint-applied-load").fill("700");
  await page.getByTestId("joint-adhesives-0-plastic-strain").fill("0.12");
  await expect.poll(() => sent.at(-1)?.joint?.adhesives?.[0]?.plastic_strain).toBe(0.12);
  await expect(page.getByTestId("joint-headline")).toHaveText("The adhesive has yielded at 700 N/mm but does not fail in shear: its elastic limit is 386.1 N/mm, and it fails at 909.3 N/mm");
  await expect(page.getByTestId("joint-not-strength")).toContainText("Neither load is the joint's strength");
  await expect(page.getByTestId("joint-chart").locator("[data-zone]")).toHaveCount(2);
  await fromMenu(page, "joint-menu-more", '[data-testid="joint-show-strain"]');
  await expect(page.getByTestId("joint-strain-chart").locator("polyline")).toHaveCount(1);
  await expect(page.getByTestId("joint-yielded")).toContainText("28 of the 32 mm is still elastic");
  await page.getByTestId("joint-basis-failure").click();
  await expect(page.getByTestId("joint-chart").locator("[data-zone]")).toHaveCount(5);
  await expect(page.getByTestId("joint-yielded")).toContainText("The largest shear strain is 0.17; the adhesive yields at 0.05 and fails at 0.17");
  await page.getByTestId("joint-basis-limit").click();
  await expect(page.getByTestId("joint-strain-chart")).toHaveCount(0);
  // past the load it fails at there is no state under the load: the joint is shown where it fails, and said so
  await page.getByTestId("joint-basis-load").click();
  await page.getByTestId("joint-applied-load").fill("5000");
  await expect(page.getByTestId("joint-headline")).toHaveText("The adhesive fails before 5,000 N/mm: it fails at 909.3 N/mm, and its elastic limit is 386.1 N/mm");
  await expect(page.getByTestId("joint-basis-load")).toHaveCount(0);
  await expect(page.getByTestId("joint-basis-failure")).toHaveAttribute("aria-pressed", "true");
  expect(errors).toEqual([]);
});

test("a shear load beside the load along the joint: the two parts of the stress, the envelope with the end that yields first, and the shear each adherend carries", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const BOTH = read("example-both"), HELD = read("example-held");
  const sent = await playJoints(page, () => null, (body) => {
    if (!(body.joint?.applied as { shear?: number } | undefined)?.shear) return (body.joint?.adherends as { load_in: { modulus: number } }).load_in.modulus === 90000 ? HELD : LOADED;
    return BOTH;
  });
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  await expect(page.getByTestId("joint-two-loads")).toHaveCount(0);
  await page.getByTestId("joint-adherends-load-in-shear-modulus").fill("12000");
  await page.getByTestId("joint-adherends-load-out-shear-modulus").fill("24000");
  await page.getByTestId("joint-applied-shear").fill("120");
  await expect.poll(() => sent.at(-1)?.joint?.applied).toEqual({ load: 250, shear: 120 });
  await expect(page.getByTestId("joint-headline")).toContainText("250 N/mm along the joint with 120 N/mm of in-plane shear");
  await expect(page.getByTestId("joint-chart").locator("[data-part]")).toHaveCount(2);
  await fromMenu(page, "joint-menu-more", '[data-testid="joint-show-both"]');
  await expect(page.getByTestId("joint-envelope").locator("[data-end]")).toHaveCount(1);
  await expect(page.getByTestId("joint-envelope-load")).toHaveCount(1);
  await expect(page.getByTestId("joint-combined")).toContainText("Both raised together: 0.9193 times the loads stated");
  await page.getByTestId("details-toggle").click();
  await expect(page.getByTestId("joint-shear-forces").locator("tbody tr").nth(1).locator("td")).toHaveText(["8", "Between steps 1 and 2", "66.66", "53.34"]);
  await page.getByTestId("details-close").click();
  // with the pull held on other laminates, the two ends each govern part of the envelope
  await page.getByTestId("joint-adherends-load-in-modulus").fill("90000");
  await page.getByTestId("joint-applied-shear").fill("");
  await expect(page.getByTestId("joint-envelope").locator("[data-end]")).toHaveCount(2);
  await expect(page.getByTestId("joint-envelope").locator("[data-case]")).toHaveCount(2);
  await expect(page.getByTestId("joint-combined")).toContainText("it yields first at the end of step 4");
  expect(bannedIn(await page.getByTestId("joint-two-loads").innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("the adherends' shear through their thickness and a range of bondlines: both answers side by side, and each adhesive against the thickness", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const THICK = read("example-transverse"), BONDLINES = read("example-bondlines");
  const sent = await playJoints(page, () => null, (body) => {
    if (!(body.joint?.bondline as { to?: number } | undefined)?.to) return LOADED;
    return (body.joint?.adherends as { load_out: { transverse_shear_modulus?: number } }).load_out.transverse_shear_modulus ? THICK : BONDLINES;
  });
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  await page.getByTestId("joint-bondline-from").fill("0.05");
  await page.getByTestId("joint-bondline-to").fill("1");
  await fromMenu(page, "joint-menu-more", '[data-testid="joint-show-bondline"]');
  await expect(page.getByTestId("joint-bondline-chart").locator("polyline")).toHaveCount(1);
  await expect(page.getByTestId("joint-bondline-ratio")).toHaveCount(0);
  expect(await offered(page, "joint-show-transverse")).toBe(false);
  await expect(page.getByTestId("joint-transverse-share")).toHaveCount(0);
  await page.getByTestId("joint-adherends-load-in-transverse-shear-modulus").fill("4000");
  await page.getByTestId("joint-adherends-load-out-transverse-shear-modulus").fill("3500");
  await expect.poll(() => sent.at(-1)?.joint?.bondline).toEqual({ from: 0.05, to: 1 });
  await fromMenu(page, "joint-menu-more", '[data-testid="joint-show-transverse"]');
  await expect(page.getByTestId("joint-transverse")).toContainText("The largest stress with it is 0.7457 times the one without");
  await expect(page.getByTestId("joint-transverse")).toContainText("The one without is the safer limit");
  await expect(page.getByTestId("joint-transverse-share")).toBeVisible();
  await fromMenu(page, "joint-menu-more", '[data-testid="joint-show-bondline"]');
  await expect(page.getByTestId("joint-bondline-chart").locator("polyline")).toHaveCount(2);
  await expect(page.getByTestId("joint-bondline-ratio").locator("polyline")).toHaveCount(2); // the ratio with a third of each thickness, and with a quarter
  await expect(page.getByTestId("joint-not-strength")).toContainText("without it the elastic limit is 386.1 N/mm");
  expect(bannedIn(await page.getByTestId("joint-stage").innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("a temperature change beside the load: its own part of the stress, each way's limit, and the fields it is stated in", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const COOLED = read("example-cooled"), ALONE = read("example-cooled-alone");
  const sent = await playJoints(page, () => null, (body) => {
    const joint = body.joint as { temperature?: { service?: number }; applied?: { load?: number } } | undefined;
    return joint?.temperature?.service === undefined ? LOADED : joint.applied?.load === undefined ? ALONE : COOLED;
  });
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  expect(await offered(page, "joint-show-temperature")).toBe(false);
  await page.getByTestId("joint-adherends-load-in-thermal-expansion").fill("2e-6");
  await page.getByTestId("joint-adherends-load-out-thermal-expansion").fill("9e-6");
  await page.getByTestId("joint-temperature-cure").fill("120");
  await expect(page.getByTestId("joint-temperature-change")).toHaveCount(0);
  await page.getByTestId("joint-temperature-service").fill("-20");
  await expect.poll(() => sent.at(-1)?.joint?.temperature).toEqual({ cure: 120, service: -20 });
  expect((sent.at(-1)?.joint?.adherends as { load_out: object }).load_out).toMatchObject({ thermal_expansion: 9e-6 });
  await fromMenu(page, "joint-menu-more", '[data-testid="joint-show-temperature"]');
  await expect(page.getByTestId("joint-temperature")).toContainText("The cooling of 140 °C, from 120 to −20 °C, puts 11.72 MPa in the adhesive with no load");
  await expect(page.getByTestId("joint-temperature")).toContainText("345.1 N/mm in tension and 172 N/mm in compression");
  await expect(page.getByTestId("joint-chart").locator("[data-part=temperature]")).toHaveCount(1);
  await expect(page.getByTestId("joint-basis-load")).toHaveText("Under the load and the change");
  // with no load the change's own stress is shown, and nothing is drawn beside it
  await page.getByTestId("joint-applied-load").fill("");
  await expect(page.getByTestId("joint-headline")).toContainText("After the temperature change, the adhesive's elastic limit is 345.1 N/mm in tension");
  await expect(page.getByTestId("joint-basis-load")).toHaveText("After the temperature change");
  await expect(page.getByTestId("joint-chart").locator("[data-part=temperature]")).toHaveCount(0);
  expect(bannedIn(await page.getByTestId("joint-stage").innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("with the adherends' strengths stated the joint's expected failure load leads, with what fails first and what is not checked", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const BREAKS = read("example-breaks"), MISSING = read("example-breaks-missing");
  const sent = await playJoints(page, () => null, (body) => {
    const sides = body.joint?.adherends as Record<"load_in" | "load_out", { tension_strength?: number }> | undefined;
    if (sides?.load_out.tension_strength === undefined) return LOADED;
    return sides.load_in.tension_strength === undefined ? MISSING : BREAKS;
  });
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  expect(await offered(page, "joint-show-breaks")).toBe(false);
  await page.getByTestId("joint-adherends-load-out-tension-strength").fill("260");
  await fromMenu(page, "joint-menu-more", '[data-testid="joint-show-breaks"]');
  await expect(page.getByTestId("joint-breaks")).toContainText("is not checked: its strength in tension is not stated");
  await page.getByTestId("joint-adherends-load-in-tension-strength").fill("500");
  await expect.poll(() => (sent.at(-1)?.joint?.adherends as { load_in: object } | undefined)?.load_in).toMatchObject({ tension_strength: 500 });
  await expect(page.getByTestId("joint-headline")).toHaveText("The joint is expected to fail at 450.4 N/mm: the right laminate breaks first, at the end of step 1 (8 mm)");
  await expect(page.getByTestId("joint-breaks")).toContainText("Expected to fail at 450.4 N/mm: the right laminate breaks first, at the end of step 1 (8 mm).");
  await expect(page.getByTestId("joint-breaks")).toContainText("the bending of a joint or a patch bonded on one side");
  expect(bannedIn(await page.getByTestId("joint-stage").innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("an adherend stated by its plies leads with the first ply to fail, and goes back to one modulus", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const PLIES = read("example-plies");
  const sent = await playJoints(page, () => null, (body) => (body.joint?.adherends as { load_out: { F6?: number } } | undefined)?.load_out.F6 === undefined ? LOADED : PLIES);
  await openExample(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  await page.getByTestId("joint-load-out-plies").locator("summary").click();
  await page.getByTestId("joint-adherends-load-out-layup").fill("[0/45/-45/90]s");
  await expect(page.getByTestId("joint-adherends-load-out-modulus")).toHaveValue("");
  await page.getByTestId("joint-adherends-load-out-plies-dropped-at").selectOption("bond");
  for (const [key, value] of Object.entries({ "ply-thickness": "0.25", E1: "150000", E2: "9000", G12: "5000", nu12: "0.3", F1t: "1900", F1c: "1300", F2t: "55", F2c: "190", F6: "85" })) {
    await page.getByTestId(`joint-adherends-load-out-${key}`).fill(value);
  }
  await expect.poll(() => (sent.at(-1)?.joint?.adherends as { load_out: object } | undefined)?.load_out).toMatchObject({ layup: "[0/45/-45/90]s", plies_dropped_at: "bond", E1: 150000, F6: 85 });
  await expect(page.getByTestId("joint-headline")).toHaveText("The joint is expected to start failing at 659.5 N/mm: ply 2 (90°) of the right laminate fails first, at the end of step 3 (24 mm)");
  await fromMenu(page, "joint-menu-more", '[data-testid="joint-show-breaks"]');
  await expect(page.getByTestId("joint-breaks")).toContainText("in tension across its fibres by maximum stress");
  await expect(page.getByTestId("joint-breaks")).toContainText("This is where the laminate's damage begins");
  expect(bannedIn(await page.getByTestId("joint-stage").innerText())).toEqual([]);
  await page.getByTestId("joint-check-criterion").selectOption("tsai_wu");
  await expect.poll(() => (sent.at(-1)?.joint as { check?: object } | undefined)?.check).toEqual({ criterion: "tsai_wu" });
  await page.getByTestId("joint-load-out-no-plies").click();
  await expect(page.getByTestId("joint-check-criterion")).toHaveCount(0);
  await expect.poll(() => (sent.at(-1)?.joint?.adherends as { load_out: object } | undefined)?.load_out).toEqual({ name: "right laminate" });
  expect(errors).toEqual([]);
});
