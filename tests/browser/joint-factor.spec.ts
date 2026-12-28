import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { bannedIn } from "../../lib/studio-copy";
import { pageErrors } from "./page-errors";

/** A factor of safety in a conversation about a bonded joint (ADR-0184 amendment 50): stated, kept for the next question, changed, missed, compared with and laid out
 * with. The plans and the answers are the API's own (tests/fixtures/planner/joint-factor-talk.json, written by api/tests/test_joint_factor_talk.py). The loads looked
 * for were worked another way before this test was written, the straps and the film solved as beams: the adhesive's elastic limit is 183.66, 216.71 and 301.29 N/mm at
 * 15, 25 and 60 mm. */
type Turn = { plan: { ask: string }; approved: { joint: unknown; report: unknown; plan: unknown }; comparison?: { comparison: unknown } };
const TALKS = JSON.parse(readFileSync("tests/fixtures/planner/joint-factor-talk.json", "utf-8")) as Record<"stated" | "missed" | "compared" | "laid out", Turn[]>;
const ANSWER = JSON.parse(readFileSync("tests/fixtures/joint/example-answer.json", "utf-8"));
const LOST = "Multiply the load by 3.";
const LIMIT = { 15: 183.66, 25: 216.71, 60: 301.29 };
const MINUS = /[−-]/g;

/** Plays the API with the talk's own answers, and says what the page sent. */
async function play(page: Page, turns: Turn[]) {
  const sent: { asked: { joint: unknown }[]; compared: { joint: unknown }[] } = { asked: [], compared: [] };
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request(), path = new URL(request.url()).pathname, turn = turns[sent.asked.length - 1];
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: true, stages: true, provider: "anthropic", model: "claude-stand-in" });
    if (path === "/v1/workspace/joint-plans" && JSON.stringify(request.postDataJSON()).includes(LOST)) return reply(503, { detail: "The plan could not be made. Try again." });
    if (path === "/v1/workspace/joint-plans") { sent.asked.push(request.postDataJSON()); return reply(200, turns[sent.asked.length - 1].plan); }
    if (path === "/v1/joints/compare") { sent.compared.push(request.postDataJSON()); return reply(200, turn.comparison); }
    if (path === "/v1/joints/analyze") {
      const { joint } = request.postDataJSON() as { joint: unknown }, worked = turns.find((t) => JSON.stringify(t.approved.joint) === JSON.stringify(joint));
      return worked ? reply(200, { ...ANSWER, joint, report: worked.approved.report }) : reply(404, { detail: "a joint no message of this talk left" });
    }
    if (path.endsWith("/approve")) return reply(200, turn.approved);
    if (/^\/v1\/workspace\/joint-plans\//.test(path)) return reply(200, turn.approved.plan);
    return reply(404, { detail: "not in this scenario" });
  });
  return sent;
}
const say = async (page: Page, words: string) => { const box = page.getByLabel("Message the joint assistant"); await box.fill(words); await box.press("Enter"); };
const space = (text: string) => text.replace(/\s+/g, " ").replace(MINUS, "-");
/** The number each of these words stands before, or fails saying what the answer said. */
const number = (text: string, near: RegExp) => { const found = near.exec(text); expect(found, `${near} in: ${text.slice(0, 900)}`).not.toBeNull(); return Number(found![1].replaceAll(",", "")); };
const within = (value: number, target: number) => expect(Math.abs(value / target - 1), `${value} against ${target}`).toBeLessThan(0.01);

async function start(page: Page, turns: Turn[]) {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, turns);
  await page.goto("/workspace/joint?view=chat");
  await expect(page.getByTestId("joint-chat-start")).toBeVisible();
  const chat = page.getByTestId("joint-chat"), cards = chat.getByTestId("joint-card");
  return { chat, cards, sent, errors,
    /** Sends a message and gives its answer's lead and whole text. */
    ask: async (words: string) => {
      const n = await cards.count();
      await say(page, words);
      await expect(cards).toHaveCount(n + 1);
      const card = cards.nth(n);
      return { card, lead: space(await card.getByTestId("joint-card-lead").innerText()), text: space(await card.innerText()) };
    },
    done: async () => {
      const text = space(await chat.innerText());
      expect(text).not.toContain("may not be counted"); // the warning every answer carried before the factor was applied
      expect(bannedIn(text)).toEqual([]);
      // under every reply that gives a load: what its numbers stand on, and that nothing else is counted
      const cards = await chat.locator('[data-testid="joint-card"],[data-testid="joint-compare"],[data-testid="joint-cases"],[data-testid="joint-design"]').count(), records = await chat.getByTestId("joint-factor-record").allInnerTexts();
      expect(cards).toBeGreaterThan(0);
      expect(records.length).toBeGreaterThan(0);
      for (const each of records) {
        expect(space(each)).toMatch(/These numbers stand on (?:a strength|strengths) of .*\d (?:MPa|ksi|psi) for .* in shear.*, and (?:a (?:pull|push) of [\d.,]+ (?:N\/mm|lb\/in)|no stated load)/);
        expect(space(each)).toMatch(/(?:The factor of safety of [\d.]+ is (?:counted once, on the load|not in them)|The factor of safety of each joint is counted once|No factor of safety is counted)/);
        expect(space(each)).toContain("No other lowering of a strength or raising of a load is counted.");
      }
      for (const width of [1280, 390]) { // and every answer fits its place, on a phone too
        await page.setViewportSize({ width, height: 844 });
        const wide = await chat.locator('[data-testid="joint-card"],[data-testid="joint-compare"],[data-testid="joint-design"]').evaluateAll((all) => all.filter((el) => el.scrollWidth > el.clientWidth + 1).length);
        expect(wide, `answers wider than their place at ${width}`).toBe(0);
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
      }
      expect(errors).toEqual([]);
    } };
}

test("a factor of safety stated once is in every answer after it, and a new one takes its place", async ({ page }) => {
  const talk = await start(page, TALKS.stated);
  const largest = await talk.ask(TALKS.stated[0].plan.ask);
  within(number(largest.lead, /([\d.,]+) N\/mm/), LIMIT[25] / 2);
  expect(largest.lead).toContain("allowed with the factor of safety of 2");
  expect(largest.text).toMatch(/200 N\/mm does not keep it \(margin of safety -0\.458\)/);
  expect(largest.text).toContain("Every other load and every stress here is given without the factor.");

  // the next question names no factor and the page answers it by itself: the joint holds the factor, and the load without it says so
  const fails = await talk.ask("What load does it fail at?");
  expect(talk.sent.asked).toHaveLength(1);
  within(number(fails.lead, /([\d.,]+) N\/mm/), LIMIT[25]);
  expect(fails.lead).toContain("before the factor of safety");
  within(number(fails.text, /With the factor of safety of 2 it allows ([\d.,]+) N\/mm/), LIMIT[25] / 2);

  // another factor: held against the load with that one in it
  const holds = await talk.ask(TALKS.stated[1].plan.ask);
  expect(talk.sent.asked[1].joint).toMatchObject({ safety: { factor: 2 } });
  expect(holds.lead).toContain("holds at 210 N/mm, your 200 N/mm with the factor of safety of 1.05");
  within(number(holds.text, /With the factor of safety of 1\.05 it allows ([\d.,]+) N\/mm/), LIMIT[25] / 1.05);
  expect(Math.abs(number(holds.text, /margin of safety (-?[\d.]+)\)/) - (LIMIT[25] / 210 - 1))).toBeLessThan(0.01);
  expect(holds.text).not.toContain("factor of safety of 2 ");

  const kept = space(await talk.cards.nth(2).getByTestId("joint-card-lead").innerText());
  await page.reload(); // kept as given
  await expect(talk.cards).toHaveCount(3);
  expect(space(await talk.cards.nth(2).getByTestId("joint-card-lead").innerText())).toBe(kept);
  expect(space(await talk.cards.first().getByTestId("joint-card-lead").innerText())).toBe(largest.lead);
  await talk.done();
});

test("a factor said another way is named as not counted, no answer says yes meanwhile, and stating it settles it", async ({ page }) => {
  const talk = await start(page, TALKS.missed);
  for (const words of [TALKS.missed[0].plan.ask, "What is the margin of safety?"]) { // the doubt stays for the next question
    const { lead, text } = await talk.ask(words);
    expect(text).toContain("Part of what you wrote is not counted in these loads. If it is a factor of safety of 2, state it as one.");
    expect(text).toContain("No factor of safety is applied.");
    expect(Math.abs(number(text, /margin of safety (?:is|against the elastic limit is) (-?[\d.]+)/) - (LIMIT[25] / 200 - 1))).toBeLessThan(0.01);
    expect(lead).not.toMatch(/\bholds\b|^Yes/);
  }
  const settled = await talk.ask(TALKS.missed[1].plan.ask);
  expect(settled.lead).toMatch(/^No, .*400 N\/mm, your 200 N\/mm with the factor of safety of 2/);
  expect(settled.text).toMatch(/margin of safety -0\.458/);
  expect(settled.text).not.toContain("not counted");
  await talk.done();
});

test("a message that got no answer stays named under every later answer, after a reload too, until the engineer leaves it out", async ({ page }) => {
  const talk = await start(page, TALKS.stated), record = talk.chat.getByTestId("joint-factor-record"), named = `This message was not worked, so a factor of safety in it is not counted: “${LOST}”`;
  await talk.ask(TALKS.stated[0].plan.ask);
  await expect(record).toHaveCount(1); // the answer itself says the one factor stated, and under it stands what its numbers stand on
  await expect(record.getByTestId("joint-leave-out")).toHaveCount(0);
  await say(page, LOST);
  await expect(talk.chat.getByTestId("plan-failed")).toBeVisible();
  const { text, lead } = await talk.ask("Does it stay elastic?");
  await expect(record.last()).toContainText(named);
  expect(text).toContain("Part of what you wrote is not counted");
  expect(lead).not.toMatch(/\bholds\b|stays elastic|^Yes/);
  await page.reload();
  await expect(record.last()).toContainText(named);
  const n = await talk.cards.count();
  await record.last().getByTestId("joint-leave-out").click();
  await expect(talk.cards).toHaveCount(n + 1);
  await expect(talk.chat.getByTestId("joint-left-out")).toContainText(LOST);
  expect(await talk.cards.last().innerText()).not.toContain("Part of what you wrote is not counted");
  await expect(record.filter({ hasText: named })).toHaveCount(1); // the earlier answer keeps what it said
  await talk.done();
});

test("overlaps compared under a factor of safety are each held against it", async ({ page }) => {
  const talk = await start(page, TALKS.compared);
  await talk.ask(TALKS.compared[0].plan.ask);
  await say(page, TALKS.compared[1].plan.ask);
  const compare = talk.chat.getByTestId("joint-compare");
  await expect(compare).toHaveCount(1); // the three overlaps are values to try and no places along the bond
  expect(talk.sent.compared).toHaveLength(1);
  expect(talk.sent.compared[0].joint).toMatchObject({ safety: { factor: 2 } });
  const text = space(await compare.innerText());
  const allowed = /With the factor of safety of 2, its elastic limit allows ([\d.]+) N\/mm at 15 mm, ([\d.]+) N\/mm at 25 mm and ([\d.]+) N\/mm at 60 mm\. The load stated does not keep it at 15 mm, at 25 mm or at 60 mm\./.exec(text);
  expect(allowed, text).not.toBeNull();
  [LIMIT[15], LIMIT[25], LIMIT[60]].forEach((limit, n) => within(Number(allowed![n + 1]), limit / 2));
  await expect(compare.getByTestId("compare-table").locator("tbody tr")).toHaveCount(3);
  await talk.done();
});

test("a bond laid out for a load and a factor of safety says what it had to carry and never that it does where it does not", async ({ page }) => {
  const talk = await start(page, TALKS["laid out"]);
  await say(page, TALKS["laid out"][0].plan.ask);
  const card = talk.chat.getByTestId("joint-design");
  await expect(card).toBeVisible();
  const text = space(await card.innerText());
  within(number(text, /With the factor of safety of 1\.5 it allows ([\d.,]+) N\/mm/), 133.63);
  expect(text).toContain("300 N/mm needed, the 200 N/mm stated with the factor of safety of 1.5");
  expect(text).not.toMatch(/above the 300/); // 311.6 N/mm held flat is above it, and the bond bends
  await talk.done();
});
