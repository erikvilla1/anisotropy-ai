import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";

// A whole repair written in one message, read into fields, confirmed once and answered (ADR-0254 amendment 1), played from the API's own answers
// (tests/fixtures/planner/repair-reading-*.json, written by api/tests/test_repair_card.py).
const stored = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/repair-reading-${name}.json`, "utf8"));
const WHOLE = stored("on-top"), WORKED = stored("on-top-confirmed"), SCARF = stored("scarf"), SCARF_WORKED = stored("scarf-confirmed"), OPEN = stored("open");
const SHOTS = process.env.READING_SHOTS ?? ".local/website/screenshots";

type Sent = { read: { statement: string; added: string[] }[]; picked: unknown[]; confirmed: number; drafts: number };

async function api(page: Page, answers: unknown[], confirmed: unknown = WORKED, on = true, hold = 0): Promise<Sent> {
  const sent: Sent = { read: [], picked: [], confirmed: 0, drafts: 0 };
  await page.route(/\/v1\/.*/, async (route) => {
    const request = route.request(), path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/wake") return json({ waking: false }, 202);
    if (path === "/v1/coupons" || path === "/v1/projects") return json([]);
    if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", readings: true, repair_readings: on });
    if (path === "/v1/workspace/drafts") { sent.drafts += 1; return json({ detail: "not in this scenario" }, 404); }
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
