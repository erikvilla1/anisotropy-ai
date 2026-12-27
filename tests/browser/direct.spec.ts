import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import { bannedIn } from "../../lib/studio-copy";
import { pageErrors } from "./page-errors";

/** A joint's question answered directly (ADR-0248) in both joint conversations, with the API played from the answers the server wrote for
 * its own tests (api/tests/test_direct_answers_api.py, tests/fixtures/planner/direct-*.json). What the page asks is recorded in order. */
const kept = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf-8"));
type Asked = { at: string; ask: string; table?: unknown };

async function play(page: Page, on: boolean, direct: unknown[], plan: { proposed: unknown; approved: unknown } | null = null): Promise<Asked[]> {
  const asked: Asked[] = [], waiting = [...direct];
  await page.route(/\/v1\/.*/, (route) => {
    const path = new URL(route.request().url()).pathname, post = route.request().method() === "POST";
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: true, provider: "stub", model: null, direct_answers: on });
    if (post && /^\/v1\/workspace\/(?:direct-answers|bolted-plans|joint-plans)$/.test(path)) {
      const { ask, joint, bolted } = route.request().postDataJSON(), at = path.split("/").at(-1)!;
      asked.push({ at, ask, ...(joint ?? bolted ? { table: joint ?? bolted } : {}) });
      if (at !== "direct-answers") return plan ? reply(200, plan.proposed) : reply(422, { detail: "Not in this scenario." });
      const next = waiting.shift();
      return next ? reply(200, next) : reply(500, { detail: "it broke" });
    }
    if (plan && path.endsWith("/approve")) return reply(200, plan.approved);
    return reply(404, { detail: "not in this scenario" });
  });
  return asked;
}
const say = async (page: Page, text: string) => { await page.getByLabel(/^Message the (?:bolted )?joint assistant$/).fill(text); await page.keyboard.press("Enter"); };
const bolted = async (page: Page) => { await page.goto("/workspace/bolted"); await expect(page.getByTestId("bolted-start")).toBeVisible(); };
const bonded = async (page: Page) => { await page.goto("/workspace/joint?view=chat"); await expect(page.getByTestId("joint-chat-start")).toBeVisible(); };
const RIVETS = "A rivet lap joins a 0.080 in sheet to a 0.050 in sheet. The rivets are 1/4 in in diameter and allowed 40 ksi in shear. The bearing strengths are 100 ksi for the 0.080 in sheet and 70 ksi for the 0.050 in one. How many rivets does it need for 7000 lb with a factor of safety of 1.5?";
const STRAPS = "Two aluminium straps, each 30 mm wide and 2 mm thick, overlap by 25 mm and are bonded with a 0.2 mm film whose shear modulus is 900 MPa and strength 40 MPa; aluminium E = 70 GPa. They are pulled with 6 kN. What is the peak shear stress in the adhesive?";

test("a bolted question is answered at once, with what was not checked in sight; a factor the joint would leave out keeps the joint from the next question", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const asked = await play(page, true, [kept("direct-rivets"), kept("direct-rivets")]);
  await bolted(page);
  await say(page, RIVETS);
  const card = page.getByTestId("direct-card");
  await expect(card.getByTestId("direct-part").getByRole("strong").first()).toHaveText("12");
  await expect(card).toContainText("Not checked: shear-out");
  await expect(card.getByTestId("direct-assumptions").locator("summary")).toHaveText(/2 assumptions behind it/);
  await card.getByTestId("direct-working").locator("summary").click();
  await expect(card.getByTestId("direct-working")).toContainText("a factor of safety of 1.5 on the load");
  await expect(card.getByTestId("direct-again")).toBeVisible();
  expect(bannedIn(await card.innerText())).toEqual([]);
  if (process.env.DIRECT_SHOTS) await page.screenshot({ path: `${process.env.DIRECT_SHOTS}/rivets.png` });
  await say(page, "and for 9000 lb?");
  await expect(card).toHaveCount(2);
  expect(asked).toEqual([{ at: "direct-answers", ask: RIVETS }, { at: "direct-answers", ask: "and for 9000 lb?" }]);
  expect(errors).toEqual([]);
});

test("a bonded question is answered with every result alike, and the next one is planned on its joint", async ({ page }) => {
  const asked = await play(page, true, [kept("direct-bonded")]);
  await bonded(page);
  await say(page, STRAPS);
  const card = page.getByTestId("direct-card"), values = card.getByTestId("direct-part").getByRole("strong");
  await expect(values).toHaveText([/^25\.44\sMPa$/, /^37\.31\sMPa$/]);
  const sizes = await values.evaluateAll((all) => all.map((one) => getComputedStyle(one).fontSize));
  expect(new Set(sizes).size, "neither result stands out over the other").toBe(1);
  await expect(card.getByTestId("direct-again")).toHaveCount(0);
  if (process.env.DIRECT_SHOTS) await page.screenshot({ path: `${process.env.DIRECT_SHOTS}/bonded.png` });
  await say(page, "Make the overlap 40 mm");
  await expect.poll(() => asked.length).toBe(2);
  expect(asked[1].at).toBe("joint-plans");
  expect(asked[1].table).toMatchObject({ steps: [{ length: 25 }], adhesives: [{ shear_strength: 40 }], applied: { load: 200 } });
});

test("a value asked for is completed by the next message, in both conversations", async ({ page }) => {
  for (const [open, first] of [[bolted, RIVETS], [bonded, STRAPS]] as const) {
    await page.unrouteAll();
    const asked = await play(page, true, [kept("direct-asks"), kept("direct-bonded")]);
    await open(page);
    await say(page, first);
    await expect(page.getByTestId("direct-card")).toContainText("Still needed: What is each adherend's modulus?");
    await say(page, "70 GPa");
    await expect(page.getByTestId("direct-card")).toHaveCount(2);
    expect(asked.map((one) => [one.at, one.ask.endsWith("70 GPa") && one.ask.startsWith(first.slice(0, -1))])).toEqual([["direct-answers", false], ["direct-answers", true]]);
  }
});

const row = kept("bolted-row"), none = { ...kept("direct-asks"), answered: false, text: null, asks: [] };
for (const [when, on, direct, ways] of [["there is no direct answer", true, [none], ["direct-answers", "bolted-plans"]], ["the direct route fails", true, [], ["direct-answers", "bolted-plans"]],
  ["the switch is off", false, [], ["bolted-plans"]]] as const) {
  test(`where ${when} the message is planned as before, with nothing said of it`, async ({ page }) => {
    const asked = await play(page, on, [...direct], row);
    await bolted(page);
    await say(page, row.proposed.ask);
    await expect(page.getByTestId("bolted-card-lead")).toHaveText(/^The joint fails at /);
    expect(asked.map((one) => one.at)).toEqual(ways);
    await expect(page.getByTestId("direct-card")).toHaveCount(0);
    await expect(page.getByTestId("bolted-chat-answer")).toHaveCount(1);
  });
}
