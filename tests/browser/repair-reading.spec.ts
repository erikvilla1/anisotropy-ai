import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";

// A whole repair written in one message, read into fields, confirmed once and answered (ADR-0254 amendment 1), played from the API's own answers
// (tests/fixtures/planner/repair-reading-*.json, written by api/tests/test_repair_card.py).
const stored = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/repair-reading-${name}.json`, "utf8"));
const WHOLE = stored("on-top"), WORKED = stored("on-top-confirmed"), SCARF = stored("scarf"), SCARF_WORKED = stored("scarf-confirmed"), OPEN = stored("open");
const SHOTS = process.env.READING_SHOTS ?? ".local/website/screenshots";

type Sent = { read: { statement: string; added: string[] }[]; picked: unknown[]; confirmed: number; drafts: number; plans: { ask: string; scarf?: unknown }[] };

async function api(page: Page, answers: unknown[], confirmed: unknown = WORKED, on = true, hold = 0): Promise<Sent> {
  const sent: Sent = { read: [], picked: [], confirmed: 0, drafts: 0, plans: [] };
  await page.route(/\/v1\/.*/, async (route) => {
    const request = route.request(), path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/wake") return json({ waking: false }, 202);
    if (path === "/v1/coupons" || path === "/v1/projects") return json([]);
    if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", readings: true, repair_readings: on });
    if (path === "/v1/workspace/drafts") { sent.drafts += 1; return json({ detail: "not in this scenario" }, 404); }
    if (/\/(repair|scarf)-plans$/.test(path)) { sent.plans.push(request.postDataJSON()); return json({ detail: "not in this scenario" }, 404); }
    if (path === "/v1/workspace/repair-readings") {
      sent.read.push(request.postDataJSON());
      if (hold) await new Promise((done) => setTimeout(done, hold));
      return json(answers[Math.min(sent.read.length, answers.length) - 1]);
    }
    if (path.endsWith("/choices")) { sent.picked.push(request.postDataJSON()); return json(WHOLE); }
    if (path.endsWith("/confirm")) { sent.confirmed += 1; return json(confirmed); }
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

test.describe("a whole repair in one message", () => {
  test.use({ deviceScaleFactor: 2 });

  test("says it is reading, is shown as read with the repair drawn, and one yes answers every question", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const sent = await api(page, [WHOLE], WORKED, true, 1500);
    await type(page, WHOLE.statement);
    await expect(page.getByTestId("repair-reading-waiting")).toContainText("Reading your repair");
    const card = page.getByTestId("reading-card");
    await expect(card).toHaveAttribute("data-ready", "true");
    expect(sent.read).toEqual([{ statement: WHOLE.statement, added: [] }]);
    await expect(card.getByTestId("reading-picture").getByTestId("repair-slice")).toBeVisible();
    await expect(card.getByTestId("reading-damage")).toContainText("“30 mm hole”"); // the words beside the value
    await card.screenshot({ path: `${SHOTS}/repair-card.png` });
    await card.getByTestId("reading-confirm").click();
    const answers = page.getByTestId("repair-answers");
    await expect(answers.locator(".rd-answers > li")).toHaveCount(WORKED.answers.length);
    for (const [i, answer] of WORKED.answers.entries()) await expect(answers.locator(".rd-answers > li").nth(i)).toContainText(answer.words);
    await answers.screenshot({ path: `${SHOTS}/repair-answers.png` });
    expect([sent.confirmed, sent.read.length, errors]).toEqual([1, 1, []]);
  });

  test("a flush scarf is drawn as its own page draws it", async ({ page }) => {
    await api(page, [SCARF], SCARF_WORKED);
    await type(page, SCARF.statement);
    const card = page.getByTestId("reading-card");
    await expect(card.getByTestId("scarf-drawing")).toBeVisible();
    await card.screenshot({ path: `${SHOTS}/repair-card-scarf.png` });
  });

  test("asks for all that is missing in one go, and reads the engineer's words with the message", async ({ page }) => {
    const sent = await api(page, [OPEN, WHOLE]);
    await type(page, OPEN.statement);
    const card = page.getByTestId("reading-card");
    await expect(card).toHaveAttribute("data-ready", "false");
    await expect(card.getByTestId("reading-confirm")).toBeDisabled();
    for (const need of OPEN.card.needs) await expect(card.getByTestId(`reading-${need.field}`)).toContainText(need.words);
    await card.screenshot({ path: `${SHOTS}/repair-card-open.png` });
    await card.getByTestId("reading-words").fill("the glue has G = 700 MPa and a shear strength of 38 MPa");
    await card.getByTestId("reading-words").press("Enter");
    await expect(card).toHaveAttribute("data-ready", "true");
    expect(sent.read[1]).toEqual({ statement: OPEN.statement, added: ["the glue has G = 700 MPa and a shear strength of 38 MPa"] });
  });
});

test("with the switch off, or for a message of no repair, nothing changes", async ({ page }) => {
  const off = await api(page, [WHOLE], WORKED, false);
  await type(page, WHOLE.statement);
  await expect(page.getByTestId("workspace-pick")).toBeVisible({ timeout: 15_000 }); // as the site does today with this message and no model behind it
  expect(off.read).toEqual([]);
  await page.unrouteAll({ behavior: "ignoreErrors" });
  const none = await api(page, [{ ...WHOLE, state: "refused", card: null, reason: "no repair" }]);
  await type(page, WHOLE.statement);
  await expect(page.getByTestId("workspace-pick")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("reading-card")).toHaveCount(0);
  expect(none.read).toHaveLength(1);
});

test("the card fits a phone, with nothing scrolled sideways", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await api(page, [WHOLE]);
  await type(page, WHOLE.statement);
  await expect(page.getByTestId("reading-card")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});

test.describe("on the repair's own page", () => {
  const say = async (page: Page, words: string) => { const box = page.getByRole("textbox", { name: /^Message the/ }); await box.fill(words); await box.press("Enter"); };

  test("the first message is read on the card, words typed in the page's box reach it, and a yes there answers with the repair on the page", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const sent = await api(page, [OPEN, WHOLE], { ...WORKED, not_used: ["12 bolts nearby"] });
    await page.goto("/workspace/repair?view=chat");
    await expect(page.getByTestId("repair-chat-start")).toBeVisible();
    await say(page, OPEN.statement);
    const card = page.getByTestId("reading-card");
    await expect(card).toHaveAttribute("data-ready", "false");
    await say(page, "yes"); // not while something is still needed
    await expect(page.getByText("Something is still needed before it can be worked.")).toBeVisible();
    expect(sent.confirmed).toBe(0);
    await say(page, "the glue has G = 700 MPa, with a factor of safety of 1.5");
    await expect(card).toHaveAttribute("data-ready", "true");
    expect(sent.read[1]).toEqual({ statement: OPEN.statement, added: ["the glue has G = 700 MPa, with a factor of safety of 1.5"] });
    await say(page, "yes");
    const answers = page.getByTestId("repair-answers");
    await expect(answers.locator(".rd-answers > li")).toHaveCount(WORKED.answers.length);
    await expect(answers.getByTestId("repair-answers-caution")).toHaveText(WORKED.caution);
    await expect(answers.getByTestId("repair-answers-not-used")).toHaveText("Not used in these answers: “12 bolts nearby”.");
    await expect(answers.getByTestId("repair-answers-open")).toHaveCount(0); // it is open already
    await expect(card).toHaveCount(0);
    await expect(page.getByText("with a factor of safety of 1.5")).toBeVisible(); // kept with the message
    await page.reload(); // the answers stay, and nothing is read or worked again
    await expect(page.getByTestId("repair-answers").locator(".rd-answers > li")).toHaveCount(WORKED.answers.length);
    expect([sent.confirmed, sent.read.length, errors]).toEqual([1, 2, []]);
  });

  test("a card left open when the page closes is said, and not read again unasked", async ({ page }) => {
    const sent = await api(page, [WHOLE]);
    await page.goto("/workspace/repair?view=chat");
    await expect(page.getByTestId("repair-chat-start")).toBeVisible();
    await say(page, WHOLE.statement);
    await expect(page.getByTestId("reading-card")).toBeVisible();
    await page.reload();
    await expect(page.getByText("The page was closed before this repair was confirmed.")).toBeVisible();
    expect(sent.read).toHaveLength(1);
  });

  test("a scarf written on the stepped patch's page opens the scarf's page with its answers and its table", async ({ page }) => {
    await api(page, [SCARF], SCARF_WORKED);
    await page.goto("/workspace/repair?view=chat");
    await expect(page.getByTestId("repair-chat-start")).toBeVisible();
    await say(page, SCARF.statement);
    await page.getByTestId("reading-confirm").click();
    await page.getByTestId("repair-answers-open").click(); // answered where it was asked, then opened on its own page
    await expect(page).toHaveURL(/\/workspace\/scarf/);
    await expect(page.getByTestId("repair-answers").locator(".rd-answers > li")).toHaveCount(SCARF_WORKED.answers.length);
    await expect(page.getByTestId("repair-answers-caution")).toContainText("upper estimate");
  });

  test("the scarf's page reads its first scarf on the card, and goes on as before with the switch off or with no card", async ({ page }) => {
    const sent = await api(page, [SCARF], SCARF_WORKED);
    await page.goto("/workspace/scarf");
    await expect(page.getByTestId("scarf-start")).toBeVisible();
    await say(page, SCARF.statement);
    await expect(page.getByTestId("reading-card")).toBeVisible();
    await say(page, "yes");
    await expect(page.getByTestId("repair-answers").locator(".rd-answers > li")).toHaveCount(SCARF_WORKED.answers.length);
    expect([sent.read.length, sent.confirmed, sent.plans.length]).toEqual([1, 1, 0]);
    await say(page, "what if the slope is 1 in 40?"); // a change goes to the scarf's planner, with the scarf that was confirmed
    await expect.poll(() => sent.plans.at(-1)?.scarf).toEqual(SCARF_WORKED.table);
  });

  test("a stepped patch confirmed in the main chat or on the scarf's page opens the repair's page with its answers", async ({ page }) => {
    await api(page, [WHOLE]);
    await type(page, WHOLE.statement);
    for (const from of ["chat", "scarf"]) {
      if (from === "scarf") { await page.goto("/workspace/scarf"); await expect(page.getByTestId("scarf-start")).toBeVisible(); await say(page, WHOLE.statement); }
      await page.getByTestId("reading-confirm").click();
      await page.getByTestId("repair-answers-open").click();
      await expect(page).toHaveURL(/\/workspace\/repair/);
      await expect(page.getByTestId("repair-answers").locator(".rd-answers > li")).toHaveCount(WORKED.answers.length);
      await expect(page.getByTestId("repair-answers-open")).toHaveCount(0);
    }
  });

  for (const [where, href] of [["repair", "/workspace/repair?view=chat"], ["scarf", "/workspace/scarf"]] as const) for (const on of [true, false]) test(`the ${where} page sends a message ${on ? "with no card" : "with the switch off"} as before`, async ({ page }) => {
    const sent = await api(page, [{ ...WHOLE, state: "refused", card: null, reason: "no repair" }], WORKED, on);
    await page.goto(href);
    await expect(page.getByTestId(where === "scarf" ? "scarf-start" : "repair-chat-start")).toBeVisible();
    await say(page, WHOLE.statement);
    await expect.poll(() => sent.plans.length).toBe(1);
    expect([sent.plans[0].ask, sent.read.length]).toEqual([WHOLE.statement, on ? 1 : 0]);
    await expect(page.locator(".chat-user", { hasText: WHOLE.statement.slice(0, 40) })).toHaveCount(1); // said once
  });
});
