import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";

// A stated plate problem read into fields and confirmed before anything is set up (ADR-0233), played from the contract's fixtures
// (tests/fixtures/planner/reading-*.json, written from the API's own answers) and the plate's stored results.
const stored = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}.json`, "utf8"));
const PROPOSED = stored("planner/reading-proposed"), OPEN = { ...stored("planner/reading-open"), id: "5d1f2c3a-7777-4888-9999-000000000002" }, CONFIRMED = stored("planner/reading-confirmed");
const RUNNING = stored("planner/approve-running");
const SHOTS = process.env.READING_SHOTS ?? ".local/website/screenshots";
const STATEMENT: string = PROPOSED.statement;

type Sent = { read: { statement: string; added: string[] }[]; picked: unknown[]; confirmed: number; approved: unknown[]; places: unknown[]; drafts: number };

async function api(page: Page, answers: unknown[], picked: unknown = PROPOSED): Promise<Sent> {
  const sent: Sent = { read: [], picked: [], confirmed: 0, approved: [], places: [], drafts: 0 };
  const answer = RUNNING.plan.steps.find((s: { tool: string }) => s.tool === "answer");
  const steps = RUNNING.plan.steps.map((s: { tool: string }) => (s === answer ? { ...s, question: "What is the deflection at the center?", read: { place: { point: "centre" }, quantity: "U3" } } : s));
  const project = { ...RUNNING.project, id: CONFIRMED.project };
  let polls = 0;
  await page.route(/\/v1\/.*/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/wake") return json({ waking: false }, 202);
    if (path === "/v1/coupons") return json([]);
    if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", readings: true });
    if (path === "/v1/workspace/drafts") { sent.drafts += 1; return json({ detail: "not in this scenario" }, 404); }
    if (path === "/v1/workspace/readings") { sent.read.push(request.postDataJSON()); return json(answers[Math.min(sent.read.length, answers.length) - 1]); }
    if (path.endsWith("/choices")) { sent.picked.push(request.postDataJSON()); return json(picked); }
    if (path.endsWith("/confirm")) { sent.confirmed += 1; return json(CONFIRMED); }
    if (path === `/v1/projects/${CONFIRMED.project}/plans/${CONFIRMED.plan}/approve`) {
      sent.approved.push(request.postDataJSON());
      return json({ ...RUNNING, project, plan: { ...RUNNING.plan, id: CONFIRMED.plan, project: CONFIRMED.project, steps } });
    }
    if (path === "/v1/projects" && request.method() === "GET") return json([]);
    if (path === `/v1/projects/${CONFIRMED.project}`) return json(project);
    if (path === `/v1/coupon-jobs/${RUNNING.job.job_id}`) { polls += 1; return json({ ...stored(polls < 2 ? "studio/job-running" : "studio/job-done"), job_id: RUNNING.job.job_id }); }
    if (path.endsWith("/files/fields")) return json(stored("studio-plate/fields"));
    if (path.endsWith("/files/explanation")) return json(stored("studio-plate/explanation"));
    if (path.endsWith("/at")) {
      sent.places.push(request.postDataJSON());
      return json({ job_id: RUNNING.job.job_id, quantity: "U3", answers: [{ quantity: "U3", words: "displacement out of the plane (z)", value: -5.638, unit: "mm", place: "the middle of the model, (150, 150) mm", elements: [], method: "interpolated", axes: "the model's axes (x, y)", frame: "" }] });
    }
    return json({ detail: "not in this scenario" }, 404);
  });
  return sent;
}

async function type(page: Page, sentence: string) {
  await page.goto("/workspace");
  const box = page.getByRole("textbox", { name: "What do you want to work on?" });
  await box.fill(sentence);
  await box.press("Enter");
}

test.describe("a stated plate problem", () => {
  test.use({ deviceScaleFactor: 2 });

  test("is shown as read, confirmed once, and opens its project on the run with the asked value read at its place", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const sent = await api(page, [PROPOSED]);
    await type(page, STATEMENT);
    const card = page.getByTestId("reading-card");
    await expect(card).toHaveAttribute("data-ready", "true");
    expect(sent.read).toEqual([{ statement: STATEMENT, added: [] }]);
    expect(sent.drafts).toBe(0);
    await expect(card.locator("dt")).toHaveText([/^Size/, /^Plies/, /^0° direction/, /^Material/, /^Supports/, /^Loads/, /^Units/, /^Places/, /^Asked/]);
    await expect(card.getByTestId("reading-layup")).toContainText("[0/90/90/0]");
    await expect(card.getByTestId("reading-material")).toHaveAttribute("data-state", "assumed"); // what is taken is marked, never slipped in
    await expect(card.getByTestId("reading-picture")).toHaveAttribute("data-zero", "x");
    await expect(card.getByTestId("reading-stack").locator("em")).toHaveText(["0°", "90°", "90°", "0°"]);
    await card.screenshot({ path: `${SHOTS}/reading-card.png` });

    await card.getByRole("button", { name: "Mid-thickness only" }).click(); // a pick, taken by the server with no new reading
    await expect.poll(() => sent.picked).toEqual([{ choices: { through: "no" } }]);
    expect(sent.read).toHaveLength(1);
    expect(sent.confirmed).toBe(0);

    await card.getByTestId("reading-confirm").click();
    await expect(page).toHaveURL(/\/workspace\/fea/, { timeout: 15_000 });
    expect(sent.approved).toEqual([{ base: CONFIRMED.base }]);
    const plan = page.getByTestId("plan-card").last();
    await expect(page.getByTestId("coupon-chat").locator(".chat-user").first()).toContainText("A square laminate 300 mm x 300 mm");
    await expect(plan).toHaveAttribute("data-state", "approved");
    await expect(plan.locator("[data-tool=run]")).toHaveAttribute("data-state", "done", { timeout: 30_000 });
    await expect(plan.getByTestId("plan-answer-heading")).toContainText("5.638 mm");
    expect(sent.places).toEqual([{ place: { point: "centre" }, quantity: "U3" }]);
    expect(errors).toEqual([]);
  });

  test("with something open waits: the engineer's words are read with the statement, and only then can it be confirmed", async ({ page }) => {
    const sent = await api(page, [OPEN, PROPOSED]);
    await type(page, STATEMENT);
    const card = page.getByTestId("reading-card");
    await expect(card).toHaveAttribute("data-ready", "false");
    await expect(card.getByTestId("reading-supports")).toHaveAttribute("data-state", "missing");
    await expect(card.getByRole("button", { name: "Clamped all round" })).toBeVisible();
    await expect(card.getByTestId("reading-confirm")).toBeDisabled();
    await card.screenshot({ path: `${SHOTS}/reading-open.png` });
    await card.getByTestId("reading-words").fill("the edges are simply supported");
    await card.getByTestId("reading-words").press("Enter");
    await expect(card).toHaveAttribute("data-ready", "true");
    expect(sent.read[1]).toEqual({ statement: STATEMENT, added: ["the edges are simply supported"] });
    await expect(card.getByTestId("reading-confirm")).toBeEnabled();
  });

  test("that is about no plate goes on as before", async ({ page }) => {
    const sent = await api(page, [{ ...PROPOSED, state: "refused", card: null, reason: "no plate" }]);
    await type(page, STATEMENT);
    await expect.poll(() => sent.drafts).toBe(1);
    await expect(page.getByTestId("reading-card")).toHaveCount(0);
  });
});

test("the card fits a phone, with nothing cut or scrolled sideways", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await api(page, [PROPOSED]);
  await type(page, STATEMENT);
  const card = page.getByTestId("reading-card");
  await expect(card).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  expect(await card.evaluate((el) => [...el.querySelectorAll("*")].filter((e) => e.getBoundingClientRect().right > el.getBoundingClientRect().right + 1).length)).toBe(0);
  await card.screenshot({ path: `${SHOTS}/reading-card-phone.png` });
});
