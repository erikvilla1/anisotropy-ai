import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { bannedIn } from "../../lib/studio-copy";
import { Conversations, ready } from "./conversations-api";
import { pageErrors } from "./page-errors";

/** The bolted joint's conversation (ADR-0236), with the API played from the plans and answers the server wrote for its own tests
 * (api/tests/test_bolted_planner.py, tests/fixtures/planner/bolted-*.json). What the page sends is recorded. */
type Fixture = { proposed: { id: string; ask: string }; approved: { bolted: Record<string, unknown>; plan: { id: string } } };
const fixture = (name: string): Fixture => JSON.parse(readFileSync(`tests/fixtures/planner/bolted-${name}.json`, "utf-8"));
type Sent = { ask?: string; bolted?: unknown };

async function play(page: Page, names: string[], proposes = true, kept: Conversations | null = null): Promise<{ plans: Sent[]; approvals: Sent[] }> {
  const sent = { plans: [] as Sent[], approvals: [] as Sent[] }, waiting = names.map(fixture);
  let now: Fixture | undefined;
  await page.route(/\/v1\/.*/, (route: Route) => {
    const path = new URL(route.request().url()).pathname, post = route.request().method() === "POST";
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (kept && path.startsWith("/v1/conversations")) { const [status, body] = kept.call("a", route.request().method(), path, route.request().method() === "PUT" ? route.request().postDataJSON() : null); return reply(status, body); }
    if (path === "/v1/workspace/assistant") return reply(200, { proposes, provider: proposes ? "stub" : null, model: null });
    if (path === "/v1/workspace/bolted-plans" && post) { sent.plans.push(route.request().postDataJSON() as Sent); now = waiting.shift(); return now ? reply(200, now.proposed) : reply(503, { detail: "No more in this scenario" }); }
    if (/^\/v1\/workspace\/bolted-plans\/[^/]+\/approve$/.test(path)) { sent.approvals.push(route.request().postDataJSON() as Sent); return reply(200, now!.approved); }
    if (path === "/v1/workspace/questions") return reply(200, { run_id: null, writer: "stub", model: "stub", prose: ["The plate stretches most where it carries most, so the end bolts carry more."], sources: [], covered: true, withheld: false, reason: null, start: null });
    return reply(404, { detail: "not in this scenario" });
  });
  return sent;
}
async function open(page: Page) { await page.goto("/workspace/bolted"); await ready(page); await expect(page.getByTestId("bolted-start")).toBeVisible(); }
async function say(page: Page, text: string) { await page.getByLabel("Message the bolted joint assistant").fill(text); await page.keyboard.press("Enter"); }
const cards = (page: Page) => page.getByTestId("bolted-card");

test("a joint stated in the opening chat goes to its page and is worked at once: its failure load, its drawing, the load for each way of failing and its tables", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, ["row"]), { ask } = fixture("row").proposed;
  await page.goto("/workspace");
  await page.getByLabel("What do you want to work on?").fill(ask);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/workspace\/bolted/);
  await expect(page.getByTestId("bolted-card-lead")).toHaveText(/^The joint fails at [\d,.]+\sN\/mm, by /);
  await expect(page.getByTestId("bolted-card-solved")).toHaveText(/^Solved for: double shear, plate 7\smm, straps 4\smm, 1 row of 8\smm bolts, 36\smm apart across the load\.$/);
  expect(sent.plans).toEqual([{ ask, bolted: {} }]);
  expect(sent.approvals).toHaveLength(1);
  await expect(page.getByTestId("bolted-drawing")).toBeVisible();
  await expect(page.getByTestId("failure-loads")).toBeVisible();
  await expect(page.getByTestId("bolt-loads")).toHaveCount(0); // one row shares nothing
  for (const fold of ["bolted-values", "bolted-rows", "bolted-rules", "bolted-assumptions"]) { await page.getByTestId(fold).locator("summary").click(); await expect(page.getByTestId(fold).locator("> div")).toBeVisible(); }
  await expect(page.getByTestId("workspace-title")).toHaveText("Bolted joint, 1 row of 8 mm bolts");
  expect(bannedIn(await page.getByTestId("bolted-assistant").innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("several rows show the load on each bolt, the half-joint method beside it; the next question is answered from the same answer", async ({ page }) => {
  const sent = await play(page, ["rows"]);
  await open(page);
  await say(page, fixture("rows").proposed.ask);
  await expect(page.getByTestId("bolted-card-lead")).toHaveText(/^Rows 1 and 4 carry the most/);
  await expect(page.getByTestId("bolted-card").locator(".ac-method")).toContainText("Taken for granted: one steady pull");
  await expect(page.getByTestId("bolted-card-check")).toHaveText(/^Check that this load is yours: 3,000\slb\/in on the whole joint, all its bolts and both outer plates together\.$/);
  await expect(page.getByTestId("bolted-card-values")).toBeVisible(); // the values by name, with nothing pressed
  const graph = page.getByTestId("bolt-loads");
  await expect(graph.locator("g[data-row]")).toHaveCount(4);
  await expect(graph.locator("g[data-strong=true]")).toHaveCount(2);
  await expect(page.getByTestId("bolt-loads-key")).toContainText("The half-joint method");
  await graph.evaluate((el) => el.scrollIntoView({ block: "center" })); // the words above it may leave it under the message box
  const box = (await graph.boundingBox())!;
  await page.mouse.move(box.x + box.width * 0.35, box.y + 80);
  await expect(page.getByTestId("bolt-loads-key")).toContainText(/Row 2: [\d,.]+ lb on/);
  await page.getByTestId("bolted-next").getByRole("button", { name: "Does the layout meet the design rules?" }).click();
  await expect(cards(page)).toHaveCount(2);
  await expect(cards(page).last().getByTestId("bolted-card-lead")).toHaveText(/^The layout (meets|misses)/);
  await say(page, "Why do the end bolts carry the most?");
  await expect(page.getByText("The plate stretches most where it carries most")).toBeVisible();
  expect(sent.plans).toHaveLength(1); // neither was planned
});

test("a value left out is asked for, and the answer goes with the sentence it completes", async ({ page }) => {
  const sent = await play(page, ["missing", "row"]), { ask } = fixture("missing").proposed;
  await open(page);
  await say(page, ask);
  await expect(page.getByTestId("bolted-asks").getByTestId("plan-question")).toHaveText(/^What is the spacing of the bolts across the load/);
  await expect(cards(page)).toHaveCount(0);
  await say(page, "36 mm");
  await expect(cards(page)).toHaveCount(1);
  expect(sent.plans[1].ask).toBe(`${ask} The spacing of the bolts across the load, or the joint's width and the bolts in each row: 36 mm`);
  expect(sent.plans[1].bolted).toEqual({}); // nothing half-stated is held
});

test("a patch says it is not checked against a published test, and a joint changed since marks the answer before it, with the change undone at a tap", async ({ page }) => {
  await play(page, ["patch", "row"]);
  await open(page);
  await say(page, fixture("patch").proposed.ask);
  await expect(cards(page)).toHaveCount(1);
  await expect(page.getByTestId("bolted-drawing").locator("circle.bd-hidden")).toHaveCount(1);
  await page.getByTestId("bolted-next").getByRole("button", { name: "How do the bolts share the load?" }).click();
  await expect(cards(page).last()).toContainText("not checked against a published test of a bolted patch");
  await say(page, fixture("row").proposed.ask);
  await expect(cards(page)).toHaveCount(3);
  await expect(cards(page).first()).toHaveAttribute("data-state", "old");
  await expect(cards(page).last()).toHaveAttribute("data-state", "current");
  await page.getByTestId("bolted-undo").click();
  await expect(cards(page).first()).toHaveAttribute("data-state", "current");
  await expect(cards(page).last()).toHaveAttribute("data-state", "old");
});

test("the conversation is there again after a reload, and in the list of earlier ones", async ({ page }) => {
  const server = new Conversations();
  await play(page, ["missing", "rows"], true, server);
  await open(page);
  await say(page, "A bolted joint of mine");
  await expect(page.getByTestId("bolted-asks")).toBeVisible();
  // kept in the account with nothing worked yet, under its first words
  await expect.poll(() => [...server.rows.values()].map((r) => [r.kind, r.name, (r.content as { values: unknown }).values])).toEqual([["bolted", "A bolted joint of mine", { bolted: {} }]]);
  await say(page, fixture("rows").proposed.ask);
  await expect(cards(page)).toHaveCount(1);
  await expect.poll(() => [...server.rows.values()].map((r) => r.name)).toEqual(["Bolted joint, 4 rows of 0.3125 in bolts"]);
  await page.evaluate(() => localStorage.clear()); // as on another computer
  await expect(page).toHaveURL(/\?c=/);
  await page.waitForTimeout(900);
  await page.reload();
  await ready(page);
  await expect(page.getByTestId("bolted-card-lead")).toHaveText(/^Rows 1 and 4 carry the most/);
  await expect(cards(page)).toHaveAttribute("data-state", "current");
  await expect(page.getByTestId("workspace-title")).toHaveText("Bolted joint, 4 rows of 0.3125 in bolts");
  await page.goto("/workspace");
  await expect(page.locator(".wk-side, #workspace-side").first()).toContainText("Bolted joint, 4 rows");
});

test("an example fills the message box and sends nothing; with no model reading here that is said", async ({ page }) => {
  const sent = await play(page, [], false);
  await open(page);
  await page.getByTestId("bolted-example").first().click();
  await expect(page.getByLabel("Message the bolted joint assistant")).toHaveValue(/one row of 8 mm bolts/);
  expect(sent.plans).toEqual([]);
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("bolted-chat-answer")).toContainText("Sentences can't be read here right now");
  expect(sent.plans).toEqual([]);
});

test("on a phone the answer, its drawing and its graph fit the width", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await play(page, ["rows"]);
  await open(page);
  await say(page, fixture("rows").proposed.ask);
  await expect(page.getByTestId("bolt-loads")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  for (const id of ["bolted-drawing", "bolt-loads"]) { const box = (await page.getByTestId(id).boundingBox())!; expect(box.x).toBeGreaterThanOrEqual(0); expect(box.x + box.width).toBeLessThanOrEqual(390); }
});

test("what a message asks and the answer leaves out is named under the answer, with why", async ({ page }) => {
  await play(page, []);
  const rows = JSON.parse(readFileSync("tests/fixtures/planner/bolted-rows.json", "utf-8")), unread = [{ quote: "the stiffness matrix", reason: "not_offered" }];
  await page.route(/\/v1\/workspace\/bolted-plans(\/[^/]+\/approve)?$/, (route) => route.fulfill({ status: 200, contentType: "application/json",
    body: JSON.stringify(route.request().url().endsWith("/approve") ? { ...rows.approved, plan: { ...rows.approved.plan, unread } } : { ...rows.proposed, unread }) }));
  await open(page);
  await say(page, `${rows.proposed.ask} Give the stiffness matrix too.`);
  await expect(page.getByTestId("not-answered")).toContainText("Not in this answer");
  await expect(page.getByTestId("not-answered")).toContainText("the stiffness matrix");
  await expect(page.getByTestId("not-answered")).toContainText("not worked out here yet");
});

test("a joint counted on half shows its stiffness matrix and movements, and what would lower the end bolts' load", async ({ page }) => {
  await play(page, ["half"]);
  await open(page);
  await say(page, fixture("half").proposed.ask);
  await expect(page.getByTestId("bolted-card-lead").nth(1)).toHaveText(/on half of the joint$/);
  await expect(cards(page).getByRole("table", { name: /stiffness matrix over the points/ }).locator("tbody tr")).toHaveCount(5);
  await expect(cards(page).getByRole("table", { name: "How far each point moves along the load" }).locator("tbody tr")).toHaveCount(5);
  const improve = page.getByTestId("improve-card");
  await expect(improve.getByTestId("improve-card-lead")).toHaveText(/helps most: the most loaded bolt carries/);
  await expect(improve.getByTestId("improve-bars").locator("g[data-strong]")).toHaveCount(9);
  await improve.getByTestId("improve-table").locator("summary").click();
  await expect(improve.getByTestId("compare-table").locator("tr[data-own]")).toHaveCount(1);
  expect(bannedIn(await page.getByTestId("bolted-assistant").innerText())).toEqual([]);
});

test("a patch left open is designed: the layout chosen leads, the best of each choice under it, then the load it fails at", async ({ page }) => {
  await play(page, ["design"]);
  await open(page);
  await say(page, fixture("design").proposed.ask);
  const design = page.getByTestId("bolted-design");
  await expect(design.getByTestId("bolted-design-lead")).toHaveText(/^Use a [\d.]+\smm patch of .+ on each side of the hole: it fails at/);
  await expect(design.getByTestId("compare-table").locator("tbody tr")).toHaveCount(4);
  await expect(cards(page).getByTestId("bolted-card-lead")).toHaveText(/^The bolted patch fails at/);
  await expect(page.getByTestId("bolted-drawing")).toBeVisible();
  await expect(page.getByTestId("not-in-answer")).toHaveCount(0);
});

test("holes near a plate's end with no shear strength stated: the load is the most it can be, and what is not checked is in plain sight", async ({ page }) => {
  await play(page, ["ends"]);
  await open(page);
  await say(page, fixture("ends").proposed.ask);
  await expect(page.getByTestId("bolted-card-lead")).toHaveText(/^The joint fails at no more than [\d,.]+\sN\/mm, by /);
  await expect(cards(page).last().getByText(/shear-out behind the holes of both plates is not checked/).first()).toBeVisible();
});

for (const [what, quote, ends, then] of [
  ["a factor of safety an answer does not count leaves no plain yes, nor do the button and the message after it, until one is stated", "the safety factor should be 2", { settled_by: 2 }, /^With the factor of safety of 2, it carries your /],
  ["a strength the message lowers stays not counted when a factor of safety is stated after it", "the strengths are reduced by 20 %", {}, /^The margin of safety is .* with the factor of safety of 2 if .*(?:wide with|of the width has) \d+ bolts?.*, but part of what you wrote is not counted$/]] as const) test(what, async ({ page }) => {
  await play(page, []);
  const loads = JSON.parse(readFileSync("tests/fixtures/planner/bolted-loads.json", "utf-8"));
  const of = loads.proposed.steps.find((s: { tool: string }) => s.tool === "describe"), last = loads.proposed.steps.at(-1), asks = { ...last, change: { ...last.change, asks: "failure", question: "Does it hold?" }, quote: "Does it hold?" };
  const steps = [[of, asks], [asks], [{ ...of, change: { ...of.change, whole: false, stated: [{ path: "safety.factor", value: 2, unit: null }] } }, asks]], unread = [[{ quote, reason: "no_factor", ...ends }], [], []];
  const report = { ...loads.approved.report, at_most: false, unchecked: [], asks: [], not_checked: [] }, stated = { ...report, safety: { factor: 2, allows: 1, margin: 0.225, kept: true } };
  let turn = -1;
  await page.route(/\/v1\/workspace\/bolted-plans(\/[^/]+\/approve)?$/, (route) => {
    const approve = route.request().url().endsWith("/approve");
    if (!approve) turn++;
    const plan = { ...(approve ? loads.approved.plan : loads.proposed), steps: steps[turn], unread: unread[turn] };
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(approve
      ? { ...loads.approved, plan, compared: {}, report: turn < 2 ? report : stated, bolted: turn < 2 ? loads.approved.bolted : { ...loads.approved.bolted, safety: { factor: 2 } } } : plan) });
  });
  await open(page);
  const leads = page.getByTestId("bolted-card-lead");
  await say(page, `${loads.proposed.ask} And ${quote}. Does it hold?`);
  await expect(leads.last()).toHaveText(/^The margin of safety is .* with no factor of safety applied if .*(?:wide with|of the width has) \d+ bolts?.*, but part of what you wrote is not counted$/);
  await expect(page.getByTestId("not-answered")).toContainText(quote);
  await say(page, "Does it hold?");
  await expect(leads).toHaveCount(2);
  await expect(leads.last()).toHaveText(/^The margin of safety is .* with no factor of safety applied if .*(?:wide with|of the width has) \d+ bolts?.*, but part of what you wrote is not counted$/);
  await say(page, "The safety factor is 2. Does it hold?");
  await expect(leads).toHaveCount(3);
  await expect(leads.last()).toHaveText(then);
});

test("a plate given another stiffness says that its old strengths are still used, over the message box, until the change is undone", async ({ page }) => {
  const row = fixture("row"), changed = JSON.parse(JSON.stringify(row)) as Fixture & { proposed: { steps: { tool: string; change: Record<string, unknown> }[] } };
  const inner = (changed.approved.bolted.members as Record<string, Record<string, unknown>>).inner, strength = inner.tension_strength as number;
  inner.modulus = 68;
  Object.assign(changed.proposed.steps.find((s) => s.tool === "describe")!.change, { whole: false, stated: [{ path: "members.inner.modulus", value: 68, unit: "GPa" }] });
  await play(page, ["row"]);
  await open(page);
  await say(page, row.proposed.ask);
  await expect(cards(page)).toHaveCount(1);
  await expect(page.getByTestId("old-values-warning")).toHaveCount(0);
  await page.route(/\/v1\/workspace\/bolted-plans(\/[^/]+\/approve)?$/, (route) => route.fulfill({ status: 200, contentType: "application/json",
    body: JSON.stringify(route.request().url().endsWith("/approve") ? changed.approved : changed.proposed) }));
  await say(page, "Make the plate another aluminium, modulus 68 GPa. What does it fail at?");
  await expect(cards(page)).toHaveCount(2);
  const warning = page.getByTestId("old-values-warning");
  await expect(warning).toBeVisible();
  await expect(warning).toContainText(`tension strength (${strength}`);
  expect(bannedIn(await warning.innerText())).toEqual([]);
  if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT });
  await page.getByTestId("bolted-undo").click();
  await expect(warning).toHaveCount(0);
});

test("a comparison, or what would help, asked alone says what a load worked out from the message stands on, and says it once beside an answer", async ({ page }) => {
  const words = "3 rows, 12 kN on each: 3 × 12 kN = 36 kN", cards = JSON.parse(readFileSync("tests/fixtures/planner/load-part-cards.json", "utf-8"));
  type Kept = { lines: string[]; table: unknown; report: unknown; compared: unknown[] };
  // each turn is the planner's own answer with the lines, the joint and what was worked of it as api/tests/test_load_part.py keeps them
  const turn = (kept: Kept, ask: string, answers = false) => {
    const { proposed, approved } = JSON.parse(readFileSync("tests/fixtures/planner/bolted-holes.json", "utf-8")), [describe, second] = proposed.steps, answer = { ...second, n: 3, tool: "answer", line: "Answer: does it hold?", change: { asks: "failure" } };
    const steps = [{ ...describe, line: kept.lines[0] }, { ...second, line: kept.lines[1] }, ...(answers ? [answer] : [])];
    return { proposed: { ...proposed, ask, steps }, approved: { ...approved, bolted: kept.table, report: kept.report, compared: { 2: kept.compared[0] }, plan: { ...approved.plan, steps } } } as unknown as Fixture;
  };
  const sent = [turn(cards.width, "Compare widths"), turn(cards.improve, "What would help"), turn(cards.width, "Does it hold, and compare widths", true)];
  await play(page, []);
  let now: Fixture | undefined;
  await page.route(/\/v1\/workspace\/bolted-plans/, (route) => {
    const approving = route.request().url().endsWith("/approve");
    if (!approving) now = sent.shift();
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(approving ? now!.approved : now!.proposed) });
  });
  await open(page);
  const said = page.getByTestId("bolted-chat-answer");
  await say(page, "Now each row carries 12 kN, left and right. Compare widths of 60 mm and 80 mm.");
  await expect(page.getByTestId("bolted-compare-lead")).toHaveText(/^80\smm carries the most: it fails at 36,590\sN$/);
  await expect(page.getByTestId("bolted-compare-from")).toBeVisible();
  expect((await page.getByTestId("bolted-compare-from").innerText()).replace(/\s/g, " ")).toBe(`From your message: ${words}.`);
  await say(page, "Now each row carries 12 kN, left and right. What would make it stronger?");
  await expect(page.getByTestId("improve-card-from")).toBeVisible();
  await say(page, "Now each row carries 12 kN, left and right. Does it hold? Compare widths of 60 mm and 80 mm.");
  await expect(said).toHaveCount(3);
  await expect(said.last().getByTestId("bolted-card-from")).toHaveCount(1);
  await expect(said.last().getByTestId("bolted-compare")).toHaveCount(1);
  await expect(said.last().getByTestId("bolted-compare-from")).toHaveCount(0);
  if (process.env.SHOT) await said.first().screenshot({ path: process.env.SHOT });
});

// Every later card says what the joint's load was worked out from for as long as that load is the joint's (amendment 12): the conversations are the planner's and the engine's own, written by api/tests/test_load_part.py
const STANDS = "From your message: 3 rows, 12 kN on each: 3 × 12 kN = 36 kN.";
for (const [talk, later] of [["compared", [1]], ["wider", [1]], ["more rows", [1]], ["same load again", [0, 0]]] as const)
  test(`a load worked out from a message is said on every later card, a button's and one after a reload too: ${talk}`, async ({ page }) => {
    type Said = { ask: string; steps: Record<string, unknown>[]; table: Record<string, unknown>; report: unknown; compared: unknown };
    const { start, talks } = JSON.parse(readFileSync("tests/fixtures/planner/load-stands.json", "utf-8")) as { start: Record<string, unknown>; talks: Record<string, Said[]> };
    const holes = JSON.parse(readFileSync("tests/fixtures/planner/bolted-holes.json", "utf-8")), turns = talks[talk], last = turns.at(-1)!, compare = talks.compared[1];
    const stated = { ...turns[0], ask: "The joint.", steps: [{ ...turns[0].steps[0], line: "State the joint", change: { action: "describe", stated: [], whole: true } }], table: start, compared: {} };
    const waiting: Said[] = [stated, ...turns, { ...compare, table: last.table }, { ...compare, table: last.table }], kept = new Conversations();
    await play(page, [], true, kept);
    let now: Said | undefined, n = 0;
    await page.route(/\/v1\/workspace\/bolted-plans/, (route) => {
      const approving = route.request().url().endsWith("/approve");
      if (!approving) { now = waiting.shift(); n += 1; }
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(approving
        ? { ...holes.approved, bolted: now!.table, report: now!.report, compared: now!.compared, plan: { ...holes.approved.plan, steps: now!.steps } } : { ...holes.proposed, id: `5d1f2c3a-7777-4888-9999-00000000000${n}`, ask: now!.ask, steps: now!.steps, unread: [] }) });
    });
    await open(page);
    const said = page.getByTestId("bolted-chat-answer"), times = async () => (await said.last().innerText()).replace(/\s/g, " ").split(STANDS).length - 1;
    let count = 0;
    const next = async (words: string) => { await say(page, words); await expect(said).toHaveCount(++count); return times(); };
    expect(await next(stated.ask)).toBe(0);
    expect(await next(turns[0].ask)).toBe(1);
    for (const [k, turn] of turns.slice(1).entries()) expect(await next(turn.ask), turn.ask).toBe(later[k]);
    const holds = later.at(-1)!;
    if (talk === "more rows") await expect(said.last()).toContainText(/worked out for 3.rows\. The joint now has 4.rows, and the load has not changed/);
    if (talk === "wider") {
      await page.getByTestId("bolted-next").getByRole("button").first().click();
      await expect(said).toHaveCount(++count);
      expect(await times(), "a button").toBe(1);
      if (process.env.SHOT) await said.nth(2).screenshot({ path: process.env.SHOT });
    }
    expect(await next(compare.ask), "asked again").toBe(holds);
    await page.waitForTimeout(1500); // the conversation is kept a moment after it changes
    await page.reload(); await ready(page);
    await expect(said).toHaveCount(count);
    expect(await next(compare.ask), "after a reload").toBe(holds);
  });

test("undoing a new load brings back what the one before it was worked out from", async ({ page }) => {
  type Said = { ask: string; steps: unknown[]; table: Record<string, unknown>; report: unknown; compared: unknown };
  const { talks } = JSON.parse(readFileSync("tests/fixtures/planner/load-stands.json", "utf-8")) as { talks: Record<string, Said[]> };
  const holes = JSON.parse(readFileSync("tests/fixtures/planner/bolted-holes.json", "utf-8")), [load, whole, compare] = talks["same load again"];
  const other = { ...whole, table: { ...whole.table, applied: { force: 50000 } } }, waiting = [load, other, { ...compare, table: other.table }, compare];
  await play(page, []);
  let now: Said | undefined;
  await page.route(/\/v1\/workspace\/bolted-plans/, (route) => {
    const approving = route.request().url().endsWith("/approve");
    if (!approving) now = waiting.shift();
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(approving
      ? { ...holes.approved, bolted: now!.table, report: now!.report, compared: now!.compared, plan: { ...holes.approved.plan, steps: now!.steps } } : { ...holes.proposed, ask: now!.ask, steps: now!.steps, unread: [] }) });
  });
  await open(page);
  const said = page.getByTestId("bolted-chat-answer"), times = async () => (await said.last().innerText()).replace(/\s/g, " ").split(STANDS).length - 1;
  await say(page, load.ask); await expect(said).toHaveCount(1);
  await say(page, other.ask); await expect(said).toHaveCount(2);
  expect(await times()).toBe(0);
  await page.getByTestId("bolted-undo").click(); await expect(said).toHaveCount(3);
  waiting.shift();
  await say(page, compare.ask); await expect(said).toHaveCount(4);
  expect(await times()).toBe(1);
});

test("with no end distance stated, the shear-out load says that it is without the last holes and the most it can be, and the words fit a phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await play(page, ["last"]);
  await open(page);
  await say(page, fixture("last").proposed.ask);
  const bars = page.getByTestId("failure-loads"), marked = bars.locator("g", { hasText: "without the last holes" });
  await expect(marked).toHaveCount(2);
  for (const words of await marked.allTextContents()) expect(words).toMatch(/≤ [\d,.]+$/);
  await expect(bars.locator("g", { hasText: "≤" })).toHaveCount(2);
  await expect(bars).toHaveAttribute("aria-label", /Shear-out [^:]+, without the last holes: at most [\d,.]+/);
  await expect(page.getByTestId("bolted-card")).toContainText(/Shear-out behind the holes in [^:]+, without the last holes: at most [\d,.]+\sN\/mm/);
  const box = (await bars.boundingBox())!;
  for (const text of await bars.locator("text").all()) { const at = (await text.boundingBox())!; expect(at.x + at.width).toBeLessThanOrEqual(box.x + box.width + 1); }
  if (process.env.SHOT) await bars.locator("..").screenshot({ path: process.env.SHOT });
});

/** Plays the server for one joint: each message in turn gets the plan given for it, and the joint is worked as it was unless the turn changes it. */
type Step = { tool: string; quote?: string; change: Record<string, unknown> };
type Turn = { asks: string; describe?: Record<string, unknown>; unread?: unknown[]; bolted?: Record<string, unknown> };
async function talkOf(page: Page, name: string, turns: Turn[]): Promise<{ plans: Sent[]; approvals: Sent[]; ask: string }> {
  const { proposed, approved } = fixture(name) as Fixture & { proposed: { steps: Step[] } }, sent = { plans: [] as Sent[], approvals: [] as Sent[], ask: proposed.ask };
  const state = proposed.steps.find((s) => s.tool === "describe")!, answer = proposed.steps.find((s) => s.tool === "answer")!;
  await play(page, []);
  await page.route(/\/v1\/workspace\/bolted-plans(\/[^/]+\/approve)?$/, (route) => {
    const approve = route.request().url().endsWith("/approve");
    (approve ? sent.approvals : sent.plans).push(route.request().postDataJSON() as Sent);
    const turn = turns[sent.plans.length - 2]; // the first message states the joint
    const steps = !turn ? proposed.steps : [...(turn.describe ? [{ ...state, change: { ...state.change, ...turn.describe } }] : []), { ...answer, change: { ...answer.change, asks: turn.asks, question: sent.plans.at(-1)!.ask } }];
    const plan = { ...(approve ? approved.plan : proposed), ask: sent.plans.at(-1)!.ask, steps, unread: turn?.unread ?? [] };
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(approve ? { ...approved, plan, compared: {}, bolted: turn?.bolted ?? approved.bolted } : plan) });
  });
  await open(page);
  await say(page, sent.ask);
  await expect(cards(page)).toHaveCount(1);
  return sent;
}

test("a question of another joint gets no number and nothing is worked; one of this joint is answered, and the page's own buttons still are", async ({ page }) => {
  const sent = await talkOf(page, "row", [{ asks: "failure" }, { asks: "failure" }, { asks: "failure" }]);
  await say(page, "What load does it fail at with 10 mm bolts?");
  const held = page.getByTestId("bolted-chat-answer").last();
  await expect(held).toHaveAttribute("data-kind", "said");
  await expect(held.locator("h4")).toHaveText("This result is for the joint as it was worked");
  await expect(held).toContainText(/a bolt diameter of 10\smm/);
  await expect(held).toContainText(/The joint worked: .*8\smm bolts/);
  await expect(held).not.toContainText(/N\/mm/); // no load of the joint that was worked
  expect(bannedIn(await held.innerText())).toEqual([]);
  if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT });
  await say(page, "What load does it fail at if the straps are steel?");
  await expect(page.getByTestId("bolted-chat-answer")).toHaveCount(3);
  await expect(page.getByTestId("bolted-chat-answer").last()).toContainText(/steel/);
  await expect(cards(page)).toHaveCount(1);
  expect(sent.plans).toHaveLength(3);
  expect(sent.approvals).toHaveLength(1); // only the joint itself
  await say(page, "What load does it fail at with the 8 mm bolts?");
  await expect(cards(page)).toHaveCount(2);
  await expect(page.getByTestId("not-answered")).toHaveCount(0);
  expect(sent.approvals).toHaveLength(2);
  await page.getByTestId("bolted-next").getByRole("button").first().click();
  await expect(cards(page)).toHaveCount(3);
  await expect(page.getByTestId("bolted-card-values")).toHaveCount(3); // every answer says the values it was worked with
});

test("a joint stated again with the values it has is no change: a question of another one is held back there too, and one of this joint is answered", async ({ page }) => {
  const again = { whole: false, stated: [{ path: "bolt.diameter", value: 8, unit: "mm" }] };
  const sent = await talkOf(page, "row", [{ asks: "failure", describe: again }, { asks: "failure", describe: again, unread: [{ quote: "8 mm bolts", reason: "held_already" }] }]);
  await say(page, "With the 8 mm bolts, what load does it fail at if the plate is 10 mm thick?");
  await expect(page.getByTestId("bolted-chat-answer").last()).toContainText(/10\smm/);
  await expect(page.getByTestId("bolted-chat-answer").last()).toHaveAttribute("data-kind", "said");
  await expect(cards(page)).toHaveCount(1);
  await say(page, "With the 8 mm bolts, what load does it fail at?");
  await expect(cards(page)).toHaveCount(2);
  await expect(page.getByTestId("not-answered")).toHaveCount(0); // its own number said back is nothing left out
  expect(sent.approvals).toHaveLength(3);
});

const LOWERED = "the strengths are reduced by 20 %", NOT_COUNTED = /part of what you wrote is not counted/i;
for (const [what, before, held] of [
  ["a message held back leaves what an earlier one did not count on the answers after it", [{ asks: "failure", describe: { whole: false, stated: [] }, unread: [{ quote: LOWERED, reason: "no_factor" }], bolted: undefined }], []],
  ["a strength lowered in a message that is held back is not counted in the answers after it either", [], [{ quote: LOWERED, reason: "no_factor" }]]] as [string, Turn[], unknown[]][]) test(what, async ({ page }) => {
  const table = JSON.parse(JSON.stringify(fixture("row").approved.bolted)) as Record<string, unknown>;
  const changed = { ...table, applied: { ...(table.applied as object | undefined), load: 100 } };
  const first = before.map((turn) => ({ ...turn, bolted: changed })), now = first.length ? changed : table;
  await talkOf(page, "row", [...first, { asks: "failure", unread: held, bolted: now }, { asks: "failure", bolted: now }]);
  const answer = page.getByTestId("bolted-chat-answer");
  if (first.length) { await say(page, `The load is 100 N/mm and ${LOWERED}. Does it hold?`); await expect(cards(page)).toHaveCount(2); await expect(cards(page).last()).toContainText(NOT_COUNTED); }
  const worked = await cards(page).count();
  await say(page, held.length ? `Now ${LOWERED}. Does it hold?` : "Does it hold with 10 mm bolts?");
  await expect(answer).toHaveCount(worked + 1);
  await expect(answer.last()).toHaveAttribute("data-kind", "said");
  await say(page, "Does it hold?");
  await expect(cards(page)).toHaveCount(worked + 1);
  await expect(cards(page).last()).toContainText(NOT_COUNTED);
  await page.getByTestId("bolted-next").getByRole("button").first().click();
  await expect(cards(page)).toHaveCount(worked + 2);
});

for (const [name, id] of [["row", "bolted-card"], ["holes", "bolted-compare"], ["ends", "bolted-card"], ["design", "bolted-design"]] as const) {
  test(`the strengths are named right under the lead, outside any fold, and asked about, on a phone too: ${name}`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await play(page, [name]);
    await open(page);
    await say(page, fixture(name).proposed.ask);
    const line = page.getByTestId(`${id}-check`).first(), table = fixture(name).approved.bolted as { members: Record<string, Record<string, number>>; bolt: Record<string, number> };
    await expect(line).toBeVisible();
    const text = (await line.innerText()).replace(/\s/g, " "), held = [...Object.values(table.members), table.bolt].flatMap((part) => ["tension", "bearing", "shear"].flatMap((kind) => (typeof part[`${kind}_strength`] === "number" ? [[kind, part[`${kind}_strength`]] as const] : [])));
    expect(text).toMatch(/^(?:Every load here is on [^.]+\. )?Check that .*these strengths are yours: /); // what the loads are on comes first (amendment 12)
    expect(held.length).toBeGreaterThan(0);
    for (const [kind, value] of held) expect(text).toMatch(new RegExp(`${Number(value.toPrecision(4)).toLocaleString("en-US")} \\S+ in ${kind}`)); // read from the joint's own table
    expect(await line.evaluate((e) => e.closest("details") === null && e.scrollWidth <= e.clientWidth + 1)).toBe(true);
    const lead = await page.getByTestId(`${id}-lead`).first().boundingBox(), at = await line.boundingBox();
    expect(at!.y - (lead!.y + lead!.height)).toBeGreaterThanOrEqual(-1);
    expect(at!.y - (lead!.y + lead!.height)).toBeLessThan(40);
  });
}
