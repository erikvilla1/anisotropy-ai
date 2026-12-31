import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { bannedIn } from "../../lib/studio-copy";
import { shown } from "../../lib/repair";
import { pageErrors } from "./page-errors";

// The patch's model jumps to its next state instead of gliding to it, as on a device that asks for reduced motion, so a test reads the
// state and not a picture on the way to it; the test of the motion itself asks for it (`page.emulateMedia`).
test.use({ reducedMotion: "reduce" });

/** A stepped patch answered in its conversation (ADR-0136 amendment 10). The planner's and the solver's answers are the API's own
 * (tests/fixtures/planner/repair-talk.json, written by api/tests/test_repair_first.py): a repair stated with a value left out, the value
 * given, and a change of one value. */
type Answer = { repair: Record<string, unknown>; report: { lap: { answer: { peak_shear: { value: number }; elastic_limit_load: number } } } };
type Swept = { sweep: unknown; rows: { value: number; elastic_limit_load: number }[] };
type Turn = { plan: { ask: string }; approved?: unknown };
const TALK = JSON.parse(readFileSync("tests/fixtures/planner/repair-talk.json", "utf-8")) as { question: Turn; stated: Turn & { answer: Answer }; changed: { preview: { repair: unknown }; answer: Answer }; unloaded: { answer: Answer }; compared: Swept; swept: Swept };
const read = (name: string) => JSON.parse(readFileSync(`tests/fixtures/repair/${name}.json`, "utf-8"));
const EXAMPLE = read("example-answer"), SOLVE = read("example-solve");

type Sent = { asked: { ask: string; repair: unknown }[]; approved: unknown[]; reported: string[]; explained: string[]; changes: unknown[]; sweeps: { quantity: string; values?: number[] }[]; solved: number; factors: number[] };
/** Plays the API: `turns` are the plans in the order they are asked for. */
async function play(page: Page, turns: Turn[], planner = true, safety = false): Promise<Sent> {
  const sent: Sent = { asked: [], approved: [], reported: [], explained: [], changes: [], sweeps: [], solved: 0, factors: [] };
  const answers = [TALK.stated.answer, TALK.changed.answer, TALK.unloaded.answer];
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request(), path = new URL(request.url()).pathname;
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: planner, stages: true, provider: "anthropic", model: "claude-stand-in" });
    if (path === "/v1/workspace/questions") {
      sent.explained.push((request.postDataJSON() as { question: string }).question);
      return reply(200, { run_id: null, writer: "anthropic", model: "claude-stand-in", prose: ["Load passes into the patch near the ends of each step, so the adhesive there shears the most."],
        sources: [{ id: "a", document: "Bonded repairs", title: "Why the shear stress peaks" }], covered: true, withheld: false, reason: null, start: null });
    }
    if (path === "/v1/repairs/analyze") {
      const { repair } = request.postDataJSON() as { repair: unknown };
      return reply(200, answers.find((a) => JSON.stringify(a.repair) === JSON.stringify(repair)) ?? { ...EXAMPLE, repair });
    }
    if (path === "/v1/repairs/changes") { sent.changes.push((request.postDataJSON() as { change: unknown }).change); return reply(200, TALK.changed.preview); }
    if (path === "/v1/repairs/sweeps") {
      const { sweep } = request.postDataJSON() as { sweep: { quantity: string; values?: number[]; load?: number; factor?: number } };
      sent.sweeps.push(sweep);
      return reply(200, sweep.values ? TALK.compared : sweep.factor ? read("example-sweep-factor") : sweep.load ? read("example-sweep") : TALK.swept);
    }
    if (path === "/v1/repairs/safety" && safety) { // what the engine answers: each load over the factor, and whether that keeps the load stated
      const asked = request.postDataJSON() as { factor: number; stated: number | null; loads: Record<string, number> };
      sent.factors.push(asked.factor);
      return reply(200, { factor: asked.factor, stated: asked.stated, loads: Object.fromEntries(Object.entries(asked.loads).map(([name, load]) => {
        const allows = Math.abs(load) / asked.factor;
        return [name, { load, allows, margin: asked.stated === null ? null : allows / Math.abs(asked.stated) - 1, kept: asked.stated === null ? null : allows >= Math.abs(asked.stated) }];
      })) });
    }
    if (path === "/v1/repairs/solve") { sent.solved += 1; return reply(200, SOLVE); }
    const plans = /^\/v1\/workspace\/repair-plans(?:\/([^/]+))?(\/approve|\/steps\/\d+)?$/.exec(path);
    if (!plans) return reply(404, { detail: "not in this scenario" });
    if (!plans[1]) { sent.asked.push(request.postDataJSON()); return reply(200, turns[sent.asked.length - 1].plan); }
    const turn = turns[sent.asked.length - 1];
    if (plans[2] === "/approve") { sent.approved.push(request.postDataJSON()); return reply(200, turn.approved); }
    if (plans[2]) sent.reported.push((request.postDataJSON() as { state: string }).state);
    return reply(200, (turn.approved as { plan: unknown }).plan);
  });
  return sent;
}
const open = async (page: Page) => { await page.goto("/workspace/repair?view=chat"); await expect(page.getByTestId("repair-chat-start")).toBeVisible(); };
const say = async (page: Page, words: string) => { const box = page.getByLabel("Message the repair assistant"); await box.fill(words); await box.press("Enter"); };
const peakOf = (answer: Answer) => `${shown(Math.abs(answer.report.lap.answer.peak_shear.value))} MPa`;
const space = (text: string) => text.replace(/\s+/g, " ");

test("a repair stated in the conversation: a value left out is asked for, then the answer comes first with its drawing, its graph and its working", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, [TALK.question, TALK.stated]);
  await open(page);
  const chat = page.getByTestId("repair-chat");
  await expect(chat.getByTestId("repair-chat-start")).toContainText("A value you leave out is asked for, never filled in.");
  await expect(chat.getByTestId("repair-next")).toHaveCount(0);

  // the adhesive's thickness left out: a question, and no number of any kind
  await say(page, TALK.question.plan.ask);
  await expect(chat.getByTestId("plan-question")).toHaveText("What is the adhesive's thickness?");
  await expect(chat.getByTestId("repair-card")).toHaveCount(0);
  expect(sent.asked[0].repair).toEqual({}); // nothing is stated, so nothing goes with the question
  expect(sent.approved).toEqual([]);

  // the value given: worked at once, asking is the approval, and the numbers are the solver's
  await say(page, "0.1 mm");
  const card = chat.getByTestId("repair-card").last();
  await expect(card).toBeVisible();
  expect(sent.asked[1].ask).toMatch(/0\.1 mm$/);
  await expect(chat.getByTestId("plan-approve")).toHaveCount(0);
  expect(space(await card.getByTestId("repair-card-lead").innerText())).toContain(`The largest shear stress is ${peakOf(TALK.stated.answer)}`);
  await expect(card).toContainText(`The adhesive stays elastic at 100 N/mm: it yields at ${shown(TALK.stated.answer.report.lap.answer.elastic_limit_load)} N/mm.`);
  await expect(card.getByTestId("repair-section")).toBeVisible();
  await expect(card.getByTestId("repair-card-bond").locator("polyline")).not.toHaveCount(0);
  await card.getByTestId("repair-card-fold-values").locator("summary").click();
  await expect(card.getByTestId("repair-card-fold-values")).toContainText("0.1 mm");
  await card.getByTestId("repair-card-fold-steps").locator("summary").click();
  await expect(card.getByTestId("repair-card-fold-steps").locator("tbody tr")).toHaveCount(4);
  await expect.poll(() => sent.reported).toEqual(["done"]);

  // a change read by the page: the same question answered for it, the answer before marked, and a way back
  await say(page, "make each step 15 mm");
  await expect(chat.getByTestId("repair-card")).toHaveCount(2);
  expect(sent.changes).toHaveLength(1);
  expect(sent.asked).toHaveLength(2); // no plan was asked for
  const now = chat.getByTestId("repair-card").last();
  expect(space(await now.getByTestId("repair-card-lead").innerText())).toContain(peakOf(TALK.changed.answer));
  await expect(now).toContainText("Before this change it was the same.");
  await expect(now.getByTestId("repair-section")).toContainText("115 mm across"); // steps this long pass the load with room left, so only the size changed
  await expect(chat.getByTestId("repair-card").first()).toHaveAttribute("data-state", "old");
  await expect(chat.getByTestId("repair-card").first()).toContainText(peakOf(TALK.stated.answer)); // it keeps the values it was worked with
  await now.getByTestId("repair-undo-change").click();
  await expect(chat.getByTestId("repair-card").first()).toHaveAttribute("data-state", "current");
  await expect(now).toHaveAttribute("data-state", "old");
  await now.getByTestId("repair-again").click(); // the same question, on the repair as it is
  await expect(chat.getByTestId("repair-card")).toHaveCount(3);
  expect(space(await chat.getByTestId("repair-card").last().getByTestId("repair-card-lead").innerText())).toContain(peakOf(TALK.stated.answer));

  // a reload keeps every answer as it was given, and works none of them again
  await page.reload();
  await expect(chat.getByTestId("repair-card")).toHaveCount(3);
  await expect(chat.getByTestId("repair-card").nth(1)).toHaveAttribute("data-state", "old");
  expect(sent.asked).toHaveLength(2);
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("a question of two parts is answered in both again after a change", async ({ page }) => {
  // the two parts as the reader may give them, each an answer of its own
  type Steps = { steps: { n: number; tool: string }[] };
  const parts = (given: unknown) => {
    const plan = given as Steps, ask = plan.steps.find((s) => s.tool === "answer")!, each = (n: number, question: string) => ({ ...ask, n, question, line: `Answer: ${question}` });
    return { ...plan, steps: [...plan.steps.filter((s) => s.tool !== "answer"), each(ask.n, "What is the largest shear stress in the adhesive?"), each(ask.n + 1, "At what load does the adhesive yield?")] };
  };
  const stated = TALK.stated, approved = stated.approved as { plan: unknown };
  await play(page, [{ ...stated, plan: parts(stated.plan), approved: { ...approved, plan: parts(approved.plan) } } as unknown as Turn]);
  await open(page);
  const heads = (n: number) => page.getByTestId("repair-card").nth(n).getByTestId("repair-card-lead");
  await say(page, TALK.stated.plan.ask);
  await expect(heads(0)).toHaveCount(2);
  await say(page, "make each step 15 mm");
  await expect(heads(1)).toHaveCount(2);
  await expect(heads(1).first()).toContainText(peakOf(TALK.changed.answer));
});

test("why it is so is said in our pages' words over the solver's own graphs, and a question of the result asks no model", async ({ page }) => {
  const sent = await play(page, [TALK.stated]);
  await open(page);
  await say(page, TALK.stated.plan.ask);
  const chat = page.getByTestId("repair-chat");
  await chat.getByTestId("repair-next-why").click();
  await expect(chat.getByTestId("repair-card")).toHaveCount(2);
  const card = chat.getByTestId("repair-card").last();
  await expect(card).toContainText("the adhesive there shears the most");
  await expect(card.getByTestId("repair-card-forces").locator("polyline")).not.toHaveCount(0);
  expect(sent.explained).toHaveLength(1);
  await say(page, "At what load does the adhesive yield?");
  await expect(chat.getByTestId("repair-card")).toHaveCount(3);
  expect(space(await chat.getByTestId("repair-card").last().innerText())).toContain(`${shown(TALK.stated.answer.report.lap.answer.elastic_limit_load)} N/mm`);
  expect(sent.asked).toHaveLength(1); // the page knew both questions: no plan was asked for
});

test("a finite element check asks for what the slice needs, with nothing assumed and nothing asked of the model on the tap", async ({ page }) => {
  const sent = await play(page, [TALK.stated]);
  await open(page);
  await say(page, TALK.stated.plan.ask);
  const chat = page.getByTestId("repair-chat");
  await chat.getByTestId("repair-next-check").click();
  await expect(chat.getByTestId("plan-question")).toContainText("The finite element model also needs");
  await expect(chat.getByTestId("plan-question")).toContainText("Poisson's ratio");
  expect(sent.asked).toHaveLength(1);
  expect(sent.solved).toBe(0);
});

test("the example, asked for by a tap, is answered whole and its slice solved at once", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, []);
  await open(page);
  const chat = page.getByTestId("repair-chat");
  await chat.getByTestId("repair-example-chat").click();
  await expect(chat.getByTestId("repair-card")).toHaveCount(1);
  await chat.getByTestId("repair-next-check").click();
  const slice = chat.getByTestId("repair-slice-card");
  await expect(slice.getByTestId("repair-slice-plot").locator("polyline")).not.toHaveCount(0);
  expect(sent.solved).toBe(1);
  // the screen changes only when asked: the button shows the model where it was solved
  await expect(page.getByTestId("workspace-shell")).toHaveAttribute("data-view", "chat");
  await slice.getByTestId("repair-slice-show").click();
  await expect(page.getByTestId("workspace-shell")).toHaveAttribute("data-view", "model");
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("with no repair stated a question gets no number, and with no model the page says what to state", async ({ page }) => {
  await play(page, [], false);
  await open(page);
  await say(page, "What is the largest shear stress?");
  const chat = page.getByTestId("repair-chat");
  await expect(chat.getByTestId("repair-chat-heading")).toHaveText("No repair is stated yet");
  await expect(chat.getByTestId("repair-card")).toHaveCount(0);
});

test("on a phone the answer fits the screen and its figures stack", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await play(page, [TALK.stated]);
  await open(page);
  await say(page, TALK.stated.plan.ask);
  const card = page.getByTestId("repair-card");
  await expect(card.getByTestId("repair-section")).toBeVisible();
  const [cut, bond] = await Promise.all([card.getByTestId("repair-section").boundingBox(), card.getByTestId("repair-card-bond").boundingBox()]);
  expect(bond!.y).toBeGreaterThan(cut!.y + cut!.height);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  await expect(page.getByLabel("Message the repair assistant")).toBeInViewport();
});

test("how long each step should be is worked at several lengths, and values named are worked as named", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, [TALK.stated]);
  await open(page);
  const chat = page.getByTestId("repair-chat");
  await say(page, TALK.stated.plan.ask);
  await expect(chat.getByTestId("repair-card")).toBeVisible();

  // the page's own next question: no model reads it, and the lengths are round ones about the engineer's
  await chat.getByTestId("repair-next-steps").click();
  const card = chat.getByTestId("repair-compare");
  await expect(card).toHaveCount(1);
  await expect(card).toContainText("Past 5 mm, a longer step length hardly raises the elastic limit load");
  await expect(card).toContainText("You named no values");
  await expect(card.getByTestId("compare-plot")).toBeVisible();
  await expect(card.getByTestId("compare-table").locator("tbody tr[data-own]")).toHaveCount(1);
  await card.getByText(`All ${TALK.swept.rows.length} values`).click();
  await expect(card.getByTestId("repair-sweep-table").locator("tbody tr")).toHaveCount(TALK.swept.rows.length);
  expect(sent.sweeps).toEqual([{ quantity: "step_length" }]);
  await expect(chat.getByTestId("repair-next-steps"), "asked already").toHaveCount(0);
  await expect(chat.getByTestId("repair-next-check"), "the other questions stay").toBeVisible();

  await say(page, "Compare step lengths of 3, 8 and 15 mm");
  await expect(card).toHaveCount(2);
  const rows = card.nth(1).getByTestId("compare-table").locator("tbody tr");
  await expect(rows).toHaveCount(TALK.compared.rows.length);
  for (const [k, row] of TALK.compared.rows.entries()) await expect(rows.nth(k)).toContainText(shown(row.elastic_limit_load));
  expect(sent.sweeps[1]).toEqual({ quantity: "step_length", values: [3, 8, 15], unit: "mm" });
  expect(sent.asked).toHaveLength(1);
  expect(bannedIn(space(await chat.innerText()))).toEqual([]);

  // the pick of a load is offered, and taken only when tapped
  await say(page, "the smallest step length that stays elastic at 230 N/mm");
  await expect(card).toHaveCount(3);
  await expect(card.nth(2).getByTestId("repair-apply")).toHaveText("Apply the pick");
  await card.nth(2).getByTestId("repair-apply").click();
  await expect(card.nth(2).getByTestId("repair-applied")).toBeVisible();
  // the comparisons before it are marked as worked for the values the repair had
  await expect(card.nth(0).getByTestId("repair-again")).toBeVisible();
  expect(errors).toEqual([]);
});

test("what a repair's answer leaves out of the message is named under it", async ({ page }) => {
  const unread = [{ quote: "What will the repair cost?", reason: "not_offered" }], stated = TALK.stated, approved = stated.approved as { plan: object };
  await play(page, [{ ...stated, plan: { ...stated.plan, unread }, approved: { ...approved, plan: { ...approved.plan, unread } } } as unknown as Turn]);
  await open(page);
  await say(page, stated.plan.ask);
  await expect(page.getByTestId("repair-card")).toHaveCount(1);
  await expect(page.getByTestId("not-answered")).toContainText("What will the repair cost?");
});

test("a factor of safety the engine cannot work is said right under the load it is not counted in, and sets no load (ADR-0136 amendment 14)", async ({ page }) => {
  const sent = await play(page, [], false);
  await open(page);
  const cards = page.getByTestId("repair-chat").getByTestId("repair-card");
  await page.getByTestId("repair-example-chat").click();
  await expect(cards).toHaveCount(1);
  await expect(cards.first()).toContainText("No factor of safety is applied.");
  await say(page, "At what load does the adhesive yield with a factor of safety of 2?");
  await expect(cards).toHaveCount(2);
  await expect(cards.last()).toContainText("The factor of safety of 2 is not counted: these are the loads the repair reaches, not the loads it allows.");
  expect(sent.changes).toEqual([]);
});

test("a factor that is not read, or a bare number after one, is asked about, and the reply answers the question before (ADR-0136 amendment 14)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, [], false, true), limit = EXAMPLE.report.lap.answer.elastic_limit_load as number;
  await open(page);
  const chat = page.getByTestId("repair-chat"), cards = chat.getByTestId("repair-card"), headings = chat.getByTestId("repair-chat-heading");
  await page.getByTestId("repair-example-chat").click();
  await expect(cards).toHaveCount(1);
  // a range is no factor: no load and no yes, only the question
  await say(page, "At what load does the adhesive yield with a factor of safety between 1.5 and 2?");
  await expect(headings.last()).toHaveText("Which factor of safety?");
  await expect(cards).toHaveCount(1);
  await say(page, "2");
  await expect(cards).toHaveCount(2);
  await expect(cards.last().getByTestId("repair-card-lead")).toHaveText(new RegExp(`^${shown(limit / 2)}\\sN/mm allowed with a factor of safety of 2`));
  // a bare number after it is asked about, and the factor before counts until the engineer says yes
  await say(page, "make it 4");
  await expect(headings.last()).toHaveText("Is 4 the factor of safety?");
  await say(page, "no");
  await expect(headings.last()).toHaveText("The factor of safety stays 2");
  await say(page, "make it 4");
  await say(page, "yes");
  await expect(cards).toHaveCount(3);
  await expect(cards.last().getByTestId("repair-card-lead")).toContainText(`${shown(limit / 4)}`);
  // a sweep waits for its factor too, and then runs with it
  await say(page, "the smallest step length that stays elastic at 115 N/mm with a safety factor of 1.5 to 2");
  await expect(headings.last()).toHaveText("Which factor of safety?");
  expect(sent.sweeps).toEqual([]);
  await say(page, "2");
  await expect(chat.getByTestId("repair-compare")).toContainText("The factor of safety of 2 is counted: the pick is held to 230 N/mm");
  expect(sent.sweeps.at(-1)).toMatchObject({ load: 115, factor: 2 });
  expect(sent.changes, "nothing was changed by a bare number").toEqual([]);
  expect(bannedIn(space(await chat.innerText()))).toEqual([]);
  expect(errors).toEqual([]);
});

test("a plan whose factor of safety is not read asks for it, and the reply plans it with that factor (ADR-0136 amendment 14)", async ({ page }) => {
  const ask = "Give each step 4, 8 and 12 mm at 150 N/mm with a safety factor of 2 on the adhesive and 1.5 on the plies, then solve the best one and draw it";
  const question = "Which factor of safety? The factor or the margin you name is not read as one factor of safety. State it as one number, “a factor of safety of 2”, or write “no factor of safety”.";
  const asking = (words: string) => ({ plan: { ...TALK.question.plan, ask: words, question } });
  const sent = await play(page, [asking(ask), asking(`${ask}. for the adhesive`), TALK.stated]);
  await open(page);
  const chat = page.getByTestId("repair-chat"), questions = chat.getByTestId("plan-question");
  await say(page, ask);
  await expect(questions).toHaveText(question);
  await expect(chat.getByTestId("repair-card")).toHaveCount(0);
  // no answer to it: the planner asks again, and still nothing is worked
  await say(page, "for the adhesive");
  await expect(questions).toHaveCount(2);
  expect(sent.asked[1].ask).toBe(`${ask}. for the adhesive`);
  await say(page, "2");
  await expect(chat.getByTestId("repair-card")).toHaveCount(1);
  expect(sent.asked[2].ask).toBe(`${ask}. for the adhesive. Count a factor of safety of 2 and no other.`);
});

test("a factor of safety stated in the talk is in the load asked for, the slice's loads and a sweep's pick (ADR-0136 amendment 14)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, [], false, true), limit = EXAMPLE.report.lap.answer.elastic_limit_load as number;
  await open(page);
  const chat = page.getByTestId("repair-chat"), cards = chat.getByTestId("repair-card");
  await page.getByTestId("repair-example-chat").click();
  await expect(cards).toHaveCount(1);
  expect(sent.factors, "none is stated, so none is asked for").toEqual([]);

  await say(page, "At what load does the adhesive yield with a factor of safety of 2?");
  await expect(cards).toHaveCount(2);
  await expect(cards.last().getByTestId("repair-card-lead")).toHaveText(new RegExp(`^${shown(limit / 2)}\\sN/mm allowed with a factor of safety of 2`));
  await expect(cards.last()).toContainText(`The factor of safety of 2 is in the ${shown(limit / 2)} N/mm: ${shown(limit)} N/mm`);
  await expect(cards.last()).toContainText("Without the factor: ");
  await expect(cards.last()).not.toContainText("not counted");

  // stated in an earlier message, it holds for the question after it
  await say(page, "At what load does the adhesive yield?");
  await expect(cards).toHaveCount(3);
  await expect(cards.last().getByTestId("repair-card-lead")).toContainText(`${shown(limit / 2)}`);
  // another one stated later takes its place, and the first is named
  await say(page, "At what load does the adhesive yield with a factor of safety of 4?");
  await expect(cards).toHaveCount(4);
  await expect(cards.last().getByTestId("repair-card-lead")).toContainText(`${shown(limit / 4)}`);
  await expect(cards.last()).toContainText("The factor of safety of 2 also stated is not in it.");
  await say(page, "At what load does the adhesive yield with no factor of safety?");
  await expect(cards).toHaveCount(5);
  await expect(cards.last()).toContainText("No factor of safety is applied.");
  await expect(cards.last().getByTestId("repair-card-lead")).toContainText(`${shown(limit)}`);

  // the slice's own card
  const slice = SOLVE.report as { first: { load: number } };
  await say(page, "solve the slice with a factor of safety of 2");
  await expect(chat.getByTestId("repair-slice-card")).toContainText(`${shown(slice.first.load / 2)} N/mm for`);
  await expect(chat.getByTestId("repair-slice-card")).not.toContainText("not counted");

  // a sweep's pick is held to the load named times the factor
  await say(page, "the smallest step length that stays elastic at 115 N/mm with a factor of safety of 2");
  await expect(chat.getByTestId("repair-compare")).toContainText("The factor of safety of 2 is counted: the pick is held to 230 N/mm");
  expect(sent.sweeps.at(-1)).toMatchObject({ load: 115, factor: 2 });
  expect(bannedIn(space(await chat.innerText()))).toEqual([]);
  expect(errors).toEqual([]);
});

test("two factors in one sentence, or a factor said as an order, set no load and are asked about (ADR-0136 amendment 14)", async ({ page }) => {
  const sent = await play(page, [], false, true), limit = EXAMPLE.report.lap.answer.elastic_limit_load as number;
  await open(page);
  const chat = page.getByTestId("repair-chat"), cards = chat.getByTestId("repair-card"), headings = chat.getByTestId("repair-chat-heading");
  await page.getByTestId("repair-example-chat").click();
  await expect(cards).toHaveCount(1);
  await say(page, "Use 1.5 each for heat and for the fitting as a factor of safety. At what load does the adhesive yield?");
  await expect(headings.last()).toHaveText("Which factor of safety?");
  await expect(cards, "no load is given").toHaveCount(1);
  await say(page, "2");
  await expect(cards).toHaveCount(2);
  await expect(cards.last()).toContainText("factor of safety of 2");
  await expect(cards.last()).toContainText(`${shown(limit / 2)}`);

  expect(sent.changes, "no load is set").toEqual([]);
});

test("“use a load factor of 1.5” asks which factor, and the reply counts from there (ADR-0136 amendment 14)", async ({ page }) => {
  const sent = await play(page, [], false, true);
  await open(page);
  const chat = page.getByTestId("repair-chat"), headings = chat.getByTestId("repair-chat-heading");
  await page.getByTestId("repair-example-chat").click();
  await expect(chat.getByTestId("repair-card")).toHaveCount(1);
  await say(page, "Use a load factor of 1.5");
  await expect(headings.last()).toHaveText("Which factor of safety?");
  await say(page, "1.5");
  await expect(chat).toContainText("A factor of safety of 1.5 counts from here");
  await expect(headings.filter({ hasText: "Which factor of safety?" }), "it is not asked again").toHaveCount(1);
  expect(sent.changes).toEqual([]);
});

test("“is it still elastic at 200?” is judged at 200 while no factor is spoken of, and asked about after one (ADR-0136 amendment 14)", async ({ page }) => {
  await play(page, [], false, true);
  await open(page);
  const chat = page.getByTestId("repair-chat"), cards = chat.getByTestId("repair-card");
  await page.getByTestId("repair-example-chat").click();
  await expect(cards).toHaveCount(1);
  await say(page, "is it still elastic at 200?");
  await expect(cards).toHaveCount(2);
  await expect(cards.last().getByTestId("repair-card-lead")).toContainText("200");
  await say(page, "The factor of safety is 2.");
  // the message that says only the factor asks the question before it again, whose bare 200 may now be a factor
  await expect(chat.getByText(/“200” is not read as a load/)).toHaveCount(1);
  await say(page, "is it still elastic at 200?");
  await expect(chat.getByText(/“200” is not read as a load/).last()).toBeVisible();
  await expect(cards.last().getByTestId("repair-card-lead")).toHaveText(new RegExp(`^The adhesive reaches its elastic limit at ${shown(EXAMPLE.report.lap.answer.elastic_limit_load as number)}\\s`));
});

test("a load keeps its unit: the page changes the load to what was written, or asks (ADR-0136 amendment 14)", async ({ page }) => {
  const sent = await play(page, [], false, true);
  await open(page);
  const chat = page.getByTestId("repair-chat");
  await page.getByTestId("repair-example-chat").click();
  await expect(chat.getByTestId("repair-card")).toHaveCount(1);
  for (const asked of ["2 kN", "2k", "2 kN/m2"]) {
    await say(page, `set the load to ${asked}`);
    await expect(chat).toContainText(`“${asked}” is`);
  }
  expect(sent.changes, "nothing is proposed for a unit that is no load per width").toEqual([]);
  await say(page, "set the load to 2 kN/cm");
  await expect.poll(() => sent.changes.length).toBe(1);
  expect(sent.changes[0]).toMatchObject({ action: "set", quantity: "load", value: 200, unit: "N/mm" });
  await say(page, "set the load to 2 lb/ft");
  await expect.poll(() => sent.changes.length).toBe(2);
  const small = sent.changes[1] as { value: number; unit: string };
  expect(small.unit).toBe("lb/in");
  expect(small.value).toBeCloseTo(2 / 12, 4);
});

test("a ply given another material: what was taken out stands over the box with its numbers, and the load to failure asked for is said not to be worked (ADR-0136 amendment 19)", async ({ page }) => {
  const change = "Change the laminate's E1 to 43 GPa", asks = "What load does it carry until it fails?", stated = TALK.stated, approved = stated.approved as { plan: { steps: object[] } };
  const before = EXAMPLE.repair as { parent: Record<string, unknown> }, unread = [{ quote: asks, reason: "no_strengths" }];
  const parent = { layup: before.parent.layup, name: "The laminate ply as described", E1: 43000, E2: 9000, G12: 5000, nu12: 0.3, ply_thickness: 0.18, nu23: 0.45 };
  const steps = [{ ...approved.plan.steps[0], quote: change, change: { action: "describe", stated: [{ path: "parent.E1", value: 43, text: null, unit: "GPa" }] } }];
  const plan = { ...stated.plan, ask: `${change}. ${asks}`, unread, steps };
  await play(page, [{ plan, approved: { ...approved, plan: { ...approved.plan, ask: plan.ask, unread, steps }, repair: { ...before, parent } } } as unknown as Turn]);
  await open(page);
  await page.getByTestId("repair-example-chat").click();
  await expect(page.getByTestId("repair-card")).toHaveCount(1);
  await expect(page.getByTestId("old-values-warning")).toHaveCount(0);
  await say(page, plan.ask);
  await expect(page.getByTestId("old-values-warning")).toContainText("The material of the laminate changed, so the fibre tension energy (80 N/mm)");
  await expect(page.getByTestId("not-answered")).toContainText("not worked until the strengths and fracture energies of the plies' material are stated");
  if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT });
  await page.getByTestId("repair-undo-change").click();
  await expect(page.getByTestId("old-values-warning")).toHaveCount(0);
});
