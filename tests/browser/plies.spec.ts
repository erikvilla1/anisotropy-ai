import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { bannedIn } from "../../lib/studio-copy";
import { Conversations, ready } from "./conversations-api";
import { pageErrors } from "./page-errors";

/** The conversation of a laminate worked by hand (ADR-0247), with the API played from the plans and answers the server wrote for its own tests
 * (api/tests/test_plies_planner.py, tests/fixtures/planner/plies-*.json). What the page sends is recorded. */
type Fixture = { proposed: { id: string; ask: string }; approved: { laminate: Record<string, unknown> } };
const fixture = (name: string): Fixture => JSON.parse(readFileSync(`tests/fixtures/planner/plies-${name}.json`, "utf-8"));
type Sent = { ask?: string; laminate?: unknown; about?: string };

async function play(page: Page, names: string[], proposes = true, kept: Conversations | null = null): Promise<{ plans: Sent[]; questions: Sent[] }> {
  const sent = { plans: [] as Sent[], questions: [] as Sent[] }, waiting = names.map(fixture);
  let now: Fixture | undefined;
  await page.route(/\/v1\/.*/, (route: Route) => {
    const path = new URL(route.request().url()).pathname, post = route.request().method() === "POST";
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (kept && path.startsWith("/v1/conversations")) { const [status, body] = kept.call("a", route.request().method(), path, route.request().method() === "PUT" ? route.request().postDataJSON() : null); return reply(status, body); }
    if (path === "/v1/workspace/assistant") return reply(200, { proposes, provider: proposes ? "stub" : null, model: null });
    if (path === "/v1/workspace/plies-plans" && post) { sent.plans.push(route.request().postDataJSON() as Sent); now = waiting.shift(); return now ? reply(200, now.proposed) : reply(503, { detail: "No more in this scenario" }); }
    if (/^\/v1\/workspace\/plies-plans\/[^/]+\/approve$/.test(path)) return reply(200, now!.approved);
    if (path === "/v1/workspace/questions") { sent.questions.push(route.request().postDataJSON() as Sent); return reply(200, { run_id: null, writer: "stub", model: "stub", prose: ["The plies across the load are weakest, so they crack first."], sources: [], covered: true, withheld: false, reason: null, start: null }); }
    return reply(404, { detail: "not in this scenario" });
  });
  return sent;
}
async function open(page: Page) { await page.goto("/workspace/plies"); await ready(page); await expect(page.getByTestId("plies-start")).toBeVisible(); }
async function say(page: Page, text: string) { await page.getByLabel("Message the laminate assistant").fill(text); await page.keyboard.press("Enter"); }
const cards = (page: Page) => page.getByTestId("plies-card");

test("a laminate stated in the opening chat goes to its page and is worked at once: its first ply's failure, its drawing, the loads and its tables, with no length asked for", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, ["strength"]), { ask } = fixture("strength").proposed;
  await page.goto("/workspace");
  await page.getByLabel("What do you want to work on?").fill(ask);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/workspace\/plies/);
  await expect(page.getByTestId("plies-card-lead")).toHaveText(/^The first ply fails at [\d.]+\skN in tension: the ±60° plies crack between their fibres$/);
  expect(sent.plans).toEqual([{ ask, laminate: {} }]);
  await expect(cards(page)).toContainText("not a proven strength of the laminate");
  await expect(page.getByTestId("plies-drawing")).toBeVisible();
  await expect(page.getByTestId("plies-loads").locator("g[data-strong=true]")).toHaveCount(1);
  for (const fold of ["plies-moduli", "plies-matrices", "plies-values", "plies-assumptions"]) { await page.getByTestId(fold).locator("summary").click(); await expect(page.getByTestId(fold).locator("> div")).toBeVisible(); }
  await expect(page.getByTestId("workspace-title")).toHaveText("[0/60/-60]s laminate");
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/strength.png`, fullPage: true });
  expect(bannedIn(await page.getByTestId("plies-assistant").innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("every part of a message is answered in turn, the next question from the same answer, and one of why from our pages, the laminate's own first", async ({ page }) => {
  const sent = await play(page, ["hole"]);
  await open(page);
  await say(page, fixture("hole").proposed.ask);
  await expect(page.getByTestId("plies-card-lead")).toHaveText([/^The average stress over the width left beside the hole is 18\.75\sksi$/, /^The \+45° plies carry σ1 /, /^The first ply fails at /]);
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/hole.png`, fullPage: true });
  const next = page.getByTestId("plies-next").getByRole("button").first();
  await next.click();
  await expect(cards(page)).toHaveCount(2);
  await say(page, "Why do the plies across the load crack first?");
  await expect(page.getByText("The plies across the load are weakest, so they crack first.")).toBeVisible();
  expect(sent.questions).toHaveLength(1);
  expect(sent.plans).toHaveLength(1);
});

test("a value left out is asked for and the answer read with what was said, and layups are compared", async ({ page }) => {
  const sent = await play(page, ["missing", "stress", "compare"]), { ask } = fixture("missing").proposed;
  await open(page);
  await say(page, ask);
  await expect(page.getByTestId("plies-asks").getByTestId("plan-question")).toContainText("the ply's modulus across its fibres");
  await expect(cards(page)).toHaveCount(0);
  await say(page, "9.5 GPa and 0.31");
  await expect(page.getByTestId("plies-card-lead").first()).toHaveText(/^The laminate strains [\d,.]+\smicrostrain along the load$/);
  expect(sent.plans[1].ask).toContain(ask);
  expect(sent.plans[1].laminate).toEqual({});
  await expect(page.getByTestId("plies-card").getByRole("table").first()).toBeVisible();
  for (const fold of ["plies-strain", "plies-values"]) { await page.getByTestId(fold).locator("summary").click(); await expect(page.getByTestId(fold).locator("> div")).toBeVisible(); }
  await say(page, fixture("compare").proposed.ask);
  await expect(page.getByTestId("plies-compare")).toContainText("is the stiffest");
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/compare.png`, fullPage: true });
});

test("the conversation is there again after a reload, and in the list of earlier ones", async ({ page }) => {
  const server = new Conversations();
  await play(page, ["strength"], true, server);
  await open(page);
  await say(page, fixture("strength").proposed.ask);
  await expect(cards(page)).toHaveCount(1);
  await expect.poll(() => [...server.rows.values()].map((r) => [r.kind, r.name])).toEqual([["plies", "[0/60/-60]s laminate"]]);
  await expect(page).toHaveURL(/\?c=/);
  await page.waitForTimeout(900);
  await page.reload();
  await ready(page);
  await expect(cards(page)).toHaveAttribute("data-state", "current");
  await page.goto("/workspace");
  await expect(page.locator(".wk-side, #workspace-side").first()).toContainText("[0/60/-60]s laminate");
});

test("an example fills the message box and sends nothing; with no model reading here that is said", async ({ page }) => {
  const sent = await play(page, [], false);
  await open(page);
  await page.getByTestId("plies-example").first().click();
  await expect(page.getByLabel("Message the laminate assistant")).toHaveValue(/\[.+\]/);
  expect(sent.plans).toEqual([]);
  await page.keyboard.press("Enter");
  await expect(page.getByText("Sentences can't be read here right now")).toBeVisible();
});
