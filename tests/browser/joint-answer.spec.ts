import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { bannedIn } from "../../lib/studio-copy";
import { shown } from "../../lib/repair";
import { Conversations } from "./conversations-api";
import { hydrated } from "./hydrated";
import { pageErrors } from "./page-errors";

/** A bonded joint answered in its conversation (ADR-0184 amendment 31). The planner's and the solver's answers are the API's own
 * (tests/fixtures/planner/joint-talk.json, written by api/tests/test_joint_planner.py): a joint stated with a value left out, the value
 * given, a change, and a why. */
type Report = { adhesives: { elastic_limit_load: number; bent: { elastic_limit_load: number }; at_load: { peak_shear: { value: number } } }[] };
type Compared = { joint: unknown; comparison: { rows: { value: number; current: boolean; adhesives: { peak_shear: number; least_shear: number; elastic_limit_load: number }[] }[] } };
type Turn = { plan: { id: string; ask: string; question: string | null }; approved: { joint: Record<string, unknown>; report: Report; plan: unknown } };
const TALK = JSON.parse(readFileSync("tests/fixtures/planner/joint-talk.json", "utf-8")) as Record<"question" | "stated" | "changed" | "why" | "compared", Turn> & Record<"about" | "compared", { comparison: Compared }>;
const LOADED = JSON.parse(readFileSync("tests/fixtures/joint/example-answer.json", "utf-8"));
const CHECK = JSON.parse(readFileSync("tests/fixtures/joint/held-check.json", "utf-8"));
const PLAN_CHECK = JSON.parse(readFileSync("tests/fixtures/planner/joint-plan-check.json", "utf-8")), APPROVED_CHECK = JSON.parse(readFileSync("tests/fixtures/planner/joint-approve-check.json", "utf-8"));
// a double lap told whole, its 3D check and its overlap changed (amendment 34), with the check's own report
const DOUBLE = JSON.parse(readFileSync("tests/fixtures/planner/joint-double.json", "utf-8")) as Record<"stated" | "check" | "longer", Turn>;
// a doubler on a panel that runs on past both its ends (amendment 40)
const DOUBLER = JSON.parse(readFileSync("tests/fixtures/planner/joint-doubler.json", "utf-8")) as Record<"stated", Turn>;
// a joint stated in letters and answered with its formula (amendment 38)
const FORMULA = JSON.parse(readFileSync("tests/fixtures/planner/joint-formula.json", "utf-8")) as { proposed: Turn["plan"]; approved: { joint: Record<string, unknown> } };
// what the adherends' shear does to the largest stress, with the moduli and the overlap not given (amendment 41)
const EFFECT = JSON.parse(readFileSync("tests/fixtures/planner/joint-shear-effect.json", "utf-8")) as { proposed: Turn["plan"]; approved: { joint: Record<string, unknown> } };
// two joints in one message, over a range too; a joint of three steps with its equations and the load at a strain; and one of four steps in letters (ADR-0238)
type Found = { joint: unknown; found: { cases: { adhesives: { elastic_limit_load: number }[] }[]; beside: { elastic_limit_load: number[] }[]; against: { rows: { value: number; round: boolean; cases: { elastic_limit_load: number }[][] }[] } | null } };
const SIDE = JSON.parse(readFileSync("tests/fixtures/planner/joint-cases.json", "utf-8")) as Record<"steps" | "letters", Turn> & { cases: Turn & { found: Found[] } };
const DOUBLE_CHECK = JSON.parse(readFileSync("tests/fixtures/joint/double-check.json", "utf-8"));

type Sent = { asked: { ask: string; joint: unknown }[]; approved: { joint: unknown }[]; reported: string[]; explained: string[]; checked: unknown[]; compared: { joint: unknown; path: string; values: { value: number }[] }[]; cased: { joint: unknown; cases: unknown[]; against: unknown }[] };
/** Plays the API: `turns` are the plans in the order they are asked for. */
async function play(page: Page, turns: { plan: unknown; approved?: unknown }[]): Promise<Sent> {
  const sent: Sent = { asked: [], approved: [], reported: [], explained: [], checked: [], compared: [], cased: [] };
  const reports = [...Object.values(TALK).map((t) => ("approved" in t ? t.approved : undefined)), ...Object.values(DOUBLE).map((t) => t.approved), DOUBLER.stated.approved, SIDE.cases.approved, SIDE.steps.approved, APPROVED_CHECK].filter(Boolean);
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request(), path = new URL(request.url()).pathname;
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: true, stages: true, provider: "anthropic", model: "claude-stand-in" });
    if (path === "/v1/workspace/questions") {
      sent.explained.push((request.postDataJSON() as { question: string }).question);
      return reply(200, { run_id: null, writer: "anthropic", model: "claude-stand-in", prose: ["The two parts stretch by different amounts near the ends of the overlap, so the adhesive there shears the most."],
        sources: [{ id: "a", document: "Theory", title: "Bonded joints" }], covered: true, withheld: false, reason: null, start: null });
    }
    if (path === "/v1/joints/analyze") {
      const { joint } = request.postDataJSON() as { joint: unknown };
      return reply(200, { ...LOADED, joint, report: (reports.find((r) => JSON.stringify(r.joint) === JSON.stringify(joint)) ?? LOADED).report });
    }
    if (path === "/v1/joints/compare") {
      const asked = request.postDataJSON() as Sent["compared"][number];
      sent.compared.push(asked);
      return reply(200, { ...(asked.values.length ? TALK.compared : TALK.about).comparison, joint: asked.joint });
    }
    if (path === "/v1/joints/cases") {
      const asked = request.postDataJSON() as Sent["cased"][number];
      sent.cased.push(asked);
      return reply(200, { ...SIDE.cases.found[asked.against ? 1 : 0], joint: asked.joint });
    }
    if (path === "/v1/joints/check") { sent.checked.push(request.postDataJSON()); const { headline, report } = (request.postDataJSON() as { joint: { middle?: string } }).joint.middle ? DOUBLE_CHECK : CHECK; return reply(200, { run_id: null, headline, report }); }
    const plans = /^\/v1\/workspace\/joint-plans(?:\/([^/]+))?(\/approve|\/steps\/\d+)?$/.exec(path);
    if (!plans) return reply(404, { detail: "not in this scenario" });
    if (!plans[1]) { sent.asked.push(request.postDataJSON()); return reply(200, turns[sent.asked.length - 1].plan); }
    const turn = turns[sent.asked.length - 1];
    if (plans[2] === "/approve") { sent.approved.push(request.postDataJSON()); return reply(200, turn.approved); }
    if (plans[2]) sent.reported.push((request.postDataJSON() as { state: string }).state);
    return reply(200, (turn.approved as { plan: unknown }).plan);
  });
  return sent;
}
const open = async (page: Page) => { await page.goto("/workspace/joint?view=chat"); await expect(page.getByTestId("joint-chat-start")).toBeVisible(); };
const say = async (page: Page, words: string) => { const box = page.getByLabel("Message the joint assistant"); await hydrated(box); await box.fill(words); await box.press("Enter"); };
const peakOf = (turn: Turn) => `${shown(Math.abs(turn.approved.report.adhesives[0].at_load.peak_shear.value))} MPa`;
const space = (text: string) => text.replace(/\s+/g, " ");

test("a joint stated in the conversation: a value left out is asked for, then the answer comes first with its drawing, its graph and its working", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, [TALK.question, TALK.stated, TALK.changed]);
  await open(page);
  const chat = page.getByTestId("joint-chat");
  await expect(chat.getByTestId("joint-chat-start")).toContainText("A value you leave out is asked for, never filled in.");
  await expect(chat.getByTestId("joint-next")).toHaveCount(0);

  // the adhesive's thickness left out: a question, and no number of any kind
  await say(page, TALK.question.plan.ask);
  await expect(chat.getByTestId("plan-question")).toHaveText("What is the adhesive's thickness?");
  await expect(chat.getByTestId("joint-card")).toHaveCount(0);
  expect(sent.asked[0].joint).toEqual({}); // nothing is stated, so nothing goes with the question
  expect(sent.approved).toEqual([]);

  // the value given: worked at once, asking is the approval, and the numbers are the solver's
  await say(page, "0.2 mm");
  const card = chat.getByTestId("joint-card").last();
  await expect(card).toBeVisible();
  expect(sent.asked[1].ask).toContain(TALK.question.plan.ask);
  expect(sent.asked[1].ask).toMatch(/0\.2 mm$/);
  await expect(chat.getByTestId("plan-approve")).toHaveCount(0);
  expect(space(await card.getByTestId("joint-card-lead").innerText())).toBe(`The largest shear stress is ${peakOf(TALK.stated)}, at both ends of the overlap`);
  await expect(card).toContainText(`past its elastic limit at 300 N/mm: the limit is ${shown(TALK.stated.approved.report.adhesives[0].bent.elastic_limit_load)}`);
  await expect(card.getByTestId("joint-sketch")).toContainText("overlap 40 mm");
  await expect(card.getByTestId("joint-card-shear").locator("polyline")).toHaveCount(1);
  await expect(card.getByTestId("joint-card-shear-limit")).toContainText("adhesive yields, 35 MPa");
  await expect(card.getByTestId("joint-card-check")).toHaveText(/^Check that this load is yours: .+ on the whole joint, its one bond\.$/); // there every time (amendment 53)
  await expect(card.getByTestId("joint-card-values")).toBeVisible(); // open, with nothing pressed
  await expect(card.getByTestId("joint-card-values")).toContainText("0.2 mm");
  await card.getByTestId("joint-card-fold-values").locator("summary").click();
  await expect(card.getByTestId("joint-card-read")).toContainText("70 GPa"); // as it was written
  await card.getByTestId("joint-card-fold-steps").locator("summary").click();
  await expect(card.getByTestId("joint-card-working")).toBeVisible();
  await expect.poll(() => sent.reported).toEqual(["done"]);

  // a change: the same question answered for it, the answer before marked, and a way back
  await say(page, TALK.changed.plan.ask);
  await expect(chat.getByTestId("joint-card")).toHaveCount(2);
  const now = chat.getByTestId("joint-card").last();
  expect(space(await now.getByTestId("joint-card-lead").innerText())).toContain(peakOf(TALK.changed));
  await expect(now).toContainText(`Before this change: ${peakOf(TALK.stated)}.`);
  await expect(now.getByTestId("joint-sketch")).toContainText("overlap 50 mm");
  await expect(chat.getByTestId("joint-card").first()).toHaveAttribute("data-state", "old");
  await expect(chat.getByTestId("joint-card").first()).toContainText(peakOf(TALK.stated)); // it keeps the values it was worked with
  await expect(now).toHaveAttribute("data-state", "current");
  await now.getByTestId("joint-undo").click();
  await expect(chat.getByTestId("joint-card").first()).toHaveAttribute("data-state", "current");
  await expect(now).toHaveAttribute("data-state", "old");
  await now.getByTestId("joint-again").click(); // the same question, on the joint as it is
  await expect(chat.getByTestId("joint-card")).toHaveCount(3);
  expect(space(await chat.getByTestId("joint-card").last().getByTestId("joint-card-lead").innerText())).toContain(peakOf(TALK.stated));

  // a reload keeps every answer as it was given, and works none of them again
  const asked = sent.asked.length;
  await page.reload();
  await expect(chat.getByTestId("joint-card")).toHaveCount(3);
  await expect(chat.getByTestId("joint-card").nth(1)).toHaveAttribute("data-state", "old");
  expect(sent.asked).toHaveLength(asked);
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("why it is so is said in our pages' words over the solver's own graphs, with the load each part carries", async ({ page }) => {
  const sent = await play(page, [TALK.stated]);
  await open(page);
  await say(page, TALK.stated.plan.ask);
  const chat = page.getByTestId("joint-chat");
  await chat.getByTestId("joint-next-why").click();
  await expect(chat.getByTestId("joint-card")).toHaveCount(2);
  const card = chat.getByTestId("joint-card").last();
  await expect(card).toContainText("the adhesive there shears the most");
  await expect(card).toContainText("From our pages: Theory, Bonded joints");
  await expect(card.getByTestId("joint-card-forces").locator("polyline")).toHaveCount(2);
  expect(sent.explained).toEqual(["Why is the shear stress highest at the ends of the bond?"]);
  expect(sent.asked).toHaveLength(1); // the page knew the question: no plan was asked for
  await expect(chat.getByTestId("joint-next-why")).toHaveCount(0);
});

test("Check with a 3D model asks for what the solid needs, with nothing assumed and nothing asked of the model on the tap, then shows both answers", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, [TALK.stated, { plan: PLAN_CHECK, approved: APPROVED_CHECK }]);
  await open(page);
  await say(page, TALK.stated.plan.ask);
  const chat = page.getByTestId("joint-chat");
  await chat.getByTestId("joint-next-check").click();
  await expect(chat.getByTestId("plan-question")).toHaveText("The 3D model also needs the joint's width and the Poisson's ratio of each part and of the adhesive. What are they?");
  expect(sent.asked).toHaveLength(1);
  await say(page, "20 mm wide, 0.28, 0.33 and 0.4 for the adhesive");
  const checked = chat.getByTestId("joint-check-card");
  await expect(checked).toContainText("No factor of safety is in these numbers.");
  await expect(checked).toContainText("Checked by a solid model: inside the steps within", { timeout: 15_000 });
  expect(sent.asked[1].ask).toBe("Check the hand answer with a 3D solid model. 20 mm wide, 0.28, 0.33 and 0.4 for the adhesive");
  expect(sent.checked).toEqual([{ joint: APPROVED_CHECK.joint, adhesive: 1, width: 20, poisson_load_in: 0.28, poisson_load_out: 0.33, poisson_adhesive: 0.4 }]);
  await expect(checked.getByTestId("joint-check-plot").locator("polyline")).toHaveCount(2);
  // the screen changes only when asked: the button shows the model where it was solved
  await expect(page.getByTestId("workspace-shell")).toHaveAttribute("data-view", "chat");
  await checked.getByTestId("joint-check-show").click();
  await expect(page.getByTestId("workspace-shell")).toHaveAttribute("data-view", "model");
  await expect(page.getByTestId("joint-solid")).toBeVisible();
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("beside the model the same sentence still waits for Approve", async ({ page }) => {
  const sent = await play(page, [TALK.stated]);
  await page.route("**/v1/workspace/assistant", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ proposes: true, provider: "anthropic", model: "claude-stand-in" }) }));
  await page.goto("/workspace/joint");
  await expect(page.getByTestId("joint-example")).toBeVisible();
  await say(page, TALK.stated.plan.ask);
  const card = page.getByTestId("joint-chat").getByTestId("plan-card").last();
  await expect(card).toHaveAttribute("data-state", "proposed", { timeout: 15_000 });
  await page.waitForTimeout(500);
  expect(sent.approved).toEqual([]);
  await card.getByTestId("plan-approve").click();
  await expect(card.getByTestId("plan-answer-heading")).toContainText(peakOf(TALK.stated));
  await expect(card.getByTestId("joint-plan-values")).toBeVisible(); // under the answer, with nothing pressed
  await expect(card.getByTestId("joint-plan-values")).toContainText("0.2 mm");
  await expect(card.getByLabel("Values used")).toHaveCount(1);
});

test("beside the model a comparison and joints side by side list their values under the answer too, with nothing pressed (ADR-0184 amendment 49)", async ({ page }) => {
  await play(page, [TALK.compared, SIDE.cases]);
  await page.route("**/v1/workspace/assistant", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ proposes: true, provider: "anthropic", model: "claude-stand-in" }) }));
  await page.goto("/workspace/joint");
  await expect(page.getByTestId("joint-example")).toBeVisible();
  const card = page.getByTestId("joint-chat").getByTestId("plan-card").last();
  await say(page, TALK.compared.plan.ask);
  await card.getByTestId("plan-approve").click();
  await expect(card.getByLabel("Your joint's values, before the ones tried here")).toBeVisible();
  await say(page, SIDE.cases.plan.ask);
  await card.getByTestId("plan-approve").click();
  await expect(card.getByRole("table").filter({ hasText: "Values each joint was worked with" })).toBeVisible();
});

test("on a phone the answer fits the screen and its figures stack", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await play(page, [TALK.stated]);
  await open(page);
  await say(page, TALK.stated.plan.ask);
  const card = page.getByTestId("joint-card");
  await expect(card.getByTestId("joint-sketch")).toBeVisible();
  const [read, shear] = await Promise.all([card.getByTestId("joint-sketch").boundingBox(), card.getByTestId("joint-card-shear").boundingBox()]);
  expect(shear!.y).toBeGreaterThan(read!.y + read!.height);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  await expect(page.getByLabel("Message the joint assistant")).toBeInViewport();
});

test("how long the overlap should be is worked at values about the engineer's own with no plan, and values they name are planned", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, [TALK.stated, TALK.changed, TALK.compared]);
  await open(page);
  const chat = page.getByTestId("joint-chat"), rowsOf = (from: Compared) => from.comparison.rows.map((r) =>
    [`${shown(r.value, 6)}${r.current ? ", yours" : ""}`, shown(r.adhesives[0].peak_shear), shown(r.adhesives[0].least_shear), shown(r.adhesives[0].elastic_limit_load)]);
  const tableOf = (card: ReturnType<Page["getByTestId"]>) => card.getByTestId("compare-table").locator("tbody tr").evaluateAll((rows) => rows.map((r) => [...r.children].map((c) => (c.textContent ?? "").replace(/\s+/g, " "))));
  await say(page, TALK.stated.plan.ask);
  await expect(chat.getByTestId("joint-card")).toHaveCount(1);

  // the button is the question as typed, answered from the solver at four values, with nothing asked of a model
  await chat.getByTestId("joint-next-overlap").click();
  const about = chat.getByTestId("joint-compare").first();
  await expect(about).toBeVisible();
  expect(sent.asked).toHaveLength(1);
  expect(sent.compared[0]).toMatchObject({ path: "steps.all.length", values: [], joint: TALK.stated.approved.joint });
  expect(space(await about.getByTestId("joint-compare-lead").innerText())).toBe("The largest shear stress falls from 49.9 MPa at 20 mm to 36.25 MPa at 60 mm");
  await expect(about).toContainText("You named no values, so these are round ones about yours, 40 mm.");
  expect(await tableOf(about)).toEqual(rowsOf(TALK.about.comparison)); // every number is the solver's
  await expect(about.locator("tr[data-own]")).toContainText("40, yours");
  await expect(about.getByTestId("compare-plot").locator("circle")).toHaveCount(4);
  await expect(chat.getByTestId("joint-card").first()).toHaveAttribute("data-state", "current"); // comparing changed nothing

  // the joint changed: the comparison says so, and can be asked again of it
  await say(page, TALK.changed.plan.ask);
  await expect(chat.getByTestId("joint-card")).toHaveCount(2);
  await expect(about).toHaveAttribute("data-state", "old");

  // values the engineer names go to the planner, and the solver works those beside the joint's own
  await say(page, TALK.compared.plan.ask);
  await expect(chat.getByTestId("joint-compare")).toHaveCount(2);
  expect(sent.compared[1].values.map((v) => v.value)).toEqual([20, 30, 60]);
  const named = chat.getByTestId("joint-compare").last();
  expect(await tableOf(named)).toEqual(rowsOf(TALK.compared.comparison));
  await expect(named).not.toContainText("round ones");
  await expect.poll(() => sent.reported.at(-1)).toBe("done");
  await about.getByTestId("joint-again").click();
  await expect(chat.getByTestId("joint-compare")).toHaveCount(3);
  expect(sent.compared[2].joint).toEqual(TALK.changed.approved.joint);

  await page.reload(); // kept as given
  await expect(chat.getByTestId("joint-compare")).toHaveCount(3);
  expect(sent.compared).toHaveLength(3);
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("a double lap told in one message is drawn and answered whole, checked in 3D with both its bonds, and changed", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, [DOUBLE.stated, DOUBLE.check, DOUBLE.longer]);
  await open(page);
  await say(page, DOUBLE.stated.plan.ask);
  const chat = page.getByTestId("joint-chat"), card = chat.getByTestId("joint-card").last();
  expect(space(await card.getByTestId("joint-card-lead").innerText())).toBe(`The largest shear stress is ${peakOf(DOUBLE.stated)}, at both ends of the overlap`);
  await expect(card).toContainText("The adhesive stays elastic at 600 N/mm");
  await expect(card).toContainText("loads of the whole double lap");
  const sketch = card.getByTestId("joint-sketch");
  await expect(sketch.locator('[data-part="middle"]')).toHaveCount(1);
  await expect(sketch.locator('[data-part="outer"]')).toHaveCount(2);
  for (const words of ["Inner plate 6 mm", "outer plates 3 mm", "600", "300 each", "overlap 40 mm"]) await expect(sketch).toContainText(words);
  expect(space(await card.getByTestId("joint-card-check").innerText())).toBe("Check that this load is yours: 600 N/mm on the whole joint, both outer plates together (300 N/mm on each).");
  await expect(card.getByTestId("joint-card-values")).toBeVisible();
  await expect(card.getByTestId("joint-card-values")).toContainText("Double lap, in the middle");

  await chat.getByTestId("joint-next-check").click();
  await say(page, "25 mm wide, Poisson's ratio 0.33 for the plates and 0.35 for the adhesive");
  const checked = chat.getByTestId("joint-check-card");
  await expect(checked).toContainText("No factor of safety is in these numbers.");
  await expect(checked).toContainText("Checked by a solid model", { timeout: 15_000 });
  expect(sent.checked).toEqual([{ joint: DOUBLE.stated.approved.joint, adhesive: 1, width: 25, poisson_load_in: 0.33, poisson_load_out: 0.33, poisson_adhesive: 0.35 }]);
  // the hand answer is drawn as the curve it is, not through the few places the check sets side by side
  const points = await checked.getByTestId("joint-check-plot").locator("polyline").first().getAttribute("points");
  expect(points!.trim().split(/\s+/).length).toBeGreaterThan(20);
  await checked.getByTestId("joint-check-show").click();
  await expect(page.getByTestId("joint-solid")).toBeVisible();
  await expect(page.getByTestId("joint-middle")).toHaveValue("load_in");
  await expect(page.getByText("Middle adherend's thickness")).toBeVisible();

  await page.getByTestId("view-chat").click();
  await say(page, "make the overlap 50 mm");
  const now = chat.getByTestId("joint-card").last();
  await expect(now.getByTestId("joint-sketch")).toContainText("overlap 50 mm");
  expect(space(await now.getByTestId("joint-card-lead").innerText())).toContain(peakOf(DOUBLE.longer));
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("a doubler told in one message is drawn on the panel that runs on under it, and answered with the share it takes", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await play(page, [DOUBLER.stated]);
  await open(page);
  await say(page, DOUBLER.stated.plan.ask);
  const chat = page.getByTestId("joint-chat"), card = chat.getByTestId("joint-card").last();
  expect(space(await card.getByTestId("joint-card-lead").innerText())).toMatch(/^85\.\d+ N\/mm into the reinforcing strip/);
  const sketch = card.getByTestId("joint-sketch");
  for (const words of ["aluminium panel, 2.5 mm", "reinforcing strip, 1.6 mm", "220", "doubler 90 mm"]) await expect(sketch).toContainText(words);
  await expect(chat.getByTestId("joint-next-check")).toHaveCount(0); // no solid model of one is built yet, so none is offered
  if (process.env.PLANNER_SHOTS) await card.screenshot({ path: `${process.env.PLANNER_SHOTS}/doubler-card.png` });
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("a joint told in letters is answered with its formula in those letters, with no value asked for or shown", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, [{ plan: FORMULA.proposed, approved: FORMULA.approved }, TALK.stated]);
  await open(page);
  await say(page, FORMULA.proposed.ask);
  const chat = page.getByTestId("joint-chat"), card = chat.getByTestId("joint-formula-card");
  await expect(card.getByTestId("joint-formula-card-lead")).toHaveText("The adhesive's shear stress is largest at both ends of the strap");
  await expect(card.getByTestId("joint-formulas").locator(".katex")).not.toHaveCount(0);
  await expect(card.getByTestId("joint-formulas")).toContainText("Shear stress in the adhesive");
  await expect(card.getByText("Free-body diagram")).toBeVisible();
  await expect(card.locator(".katex-error")).toHaveCount(0);
  await expect(chat.getByTestId("joint-card")).toHaveCount(0); // no joint in values, so no numbers
  expect(sent.asked[0].joint).toEqual({});
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await card.evaluate((el) => el.scrollWidth <= el.clientWidth + 1), `the card is no wider than its place at ${width}`).toBe(true);
    if (process.env.PLANNER_SHOTS) await card.screenshot({ path: `${process.env.PLANNER_SHOTS}/formula-${width}.png` });
  }
  await page.setViewportSize({ width: 1280, height: 900 });
  await card.getByTestId("joint-formula-steps").locator("summary").click();
  await expect(card.getByTestId("joint-formula-steps")).toContainText("The governing equation");
  await card.getByTestId("joint-formula-given").locator("summary").click();
  await expect(card.getByTestId("joint-formula-letters")).toContainText("the skin's modulus");
  await expect(card.getByTestId("joint-formula-letters")).toContainText("(our letter)");
  if (process.env.PLANNER_SHOTS) await card.screenshot({ path: `${process.env.PLANNER_SHOTS}/formula-open.png` });
  expect(bannedIn(await chat.innerText())).toEqual([]);

  // a joint in values stated after it is worked as before, and the formula stays; a reload keeps both
  await say(page, TALK.stated.plan.ask);
  await expect(chat.getByTestId("joint-card")).toHaveCount(1);
  await page.reload();
  await expect(chat.getByTestId("joint-card")).toHaveCount(1);
  await expect(card.locator(".katex").first()).toBeVisible();
  expect(sent.asked).toHaveLength(2);
  expect(errors).toEqual([]);
});

test("what an answer leaves out of the message is named under it, in the message's own words", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const unread = [{ quote: "What does the joint weigh?", reason: "not_offered" }, { quote: "a finite element check of it", reason: "check_values" }];
  const approved = TALK.stated.approved as { plan: object };
  await play(page, [{ plan: { ...TALK.stated.plan, unread }, approved: { ...approved, plan: { ...approved.plan, unread } } }, TALK.changed]);
  await open(page);
  await say(page, TALK.stated.plan.ask);
  const chat = page.getByTestId("joint-chat"), left = chat.getByTestId("not-answered");
  await expect(chat.getByTestId("joint-card")).toHaveCount(1);
  await expect(left).toContainText("Not in this answer");
  await expect(left).toContainText("What does the joint weigh?");
  await expect(left).toContainText("not worked out here yet, so it is not in the answer");
  await expect(left).toContainText("the finite element check also needs the width to model");
  if (process.env.PLANNER_SHOTS) await page.screenshot({ path: `${process.env.PLANNER_SHOTS}/not-answered.png`, fullPage: true });
  await say(page, TALK.changed.plan.ask); // nothing left out of this one, so nothing more is said
  await expect(chat.getByTestId("joint-card")).toHaveCount(2);
  await expect(left).toHaveCount(1);
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("a ratio that needs no modulus, overlap or load is answered from the values the message gives", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await play(page, [{ plan: EFFECT.proposed, approved: EFFECT.approved }]);
  await open(page);
  await say(page, EFFECT.proposed.ask);
  const chat = page.getByTestId("joint-chat"), card = chat.getByTestId("joint-formula-card");
  await expect(card.getByTestId("joint-formula-card-lead")).toContainText(/falls to 0\.\d+ of what it is without the adherends' shear: a factor of \d\.\d+, or \d+(\.\d+)?\s% lower/);
  await expect(card).toContainText("No factor of safety is in these numbers."); // worked with the values stated
  await expect(card).toContainText("of a long bond, from the values stated");
  await expect(card.getByTestId("joint-formulas")).toContainText("With a quarter of each thickness");
  await expect(card.locator(".katex-error")).toHaveCount(0);
  await card.getByTestId("joint-formula-given").locator("summary").click();
  await expect(card.getByTestId("joint-formula-letters")).toContainText("the adhesive's shear modulus, 880 MPa");
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await card.evaluate((el) => el.scrollWidth <= el.clientWidth + 1), `the card is no wider than its place at ${width}`).toBe(true);
    if (process.env.PLANNER_SHOTS) await card.screenshot({ path: `${process.env.PLANNER_SHOTS}/effect-${width}.png` });
  }
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("two joints told in one message are answered side by side: their loads, the ratio, one graph for both, and the range asked for", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, [SIDE.cases, TALK.changed]);
  await open(page);
  await say(page, SIDE.cases.plan.ask);
  const chat = page.getByTestId("joint-chat"), cards = chat.getByTestId("joint-cases");
  await expect(cards).toHaveCount(2);
  const [each, over] = SIDE.cases.found.map((f) => f.found), limit = (k: number) => shown(each.cases[k].adhesives[0].elastic_limit_load);
  expect(space(await cards.first().getByTestId("joint-cases-lead").innerText())).toBe(`The adhesive yields at ${limit(1)} N/mm in Joint Q, ${shown(each.beside[0].elastic_limit_load[1])} times the ${limit(0)} N/mm in Joint P, with peel not checked`);
  await expect(cards.first()).toContainText("The bending of the overlap is in these loads"); // the thicker strap is worse of a bond held flat, and better as the lap bends (ADR-0184 amendment 47)
  await expect(cards.first().getByTestId("cases-shear").locator("polyline")).toHaveCount(2);
  await expect(cards.first().getByTestId("cases-forces").locator("polyline")).toHaveCount(2);
  await expect(cards.first().getByTestId("compare-table").first()).toContainText("Joint Q");
  // every value each joint was worked with stands open under the answer, by name (ADR-0184 amendment 49)
  for (const card of [cards.first(), cards.last()]) {
    const own = card.getByTestId("compare-table").filter({ hasText: "Values each joint was worked with" }), same = card.getByTestId("compare-table").filter({ hasText: "The same in every joint" });
    await expect(own).toBeVisible();
    await expect(own.locator("thead")).toContainText("Joint Q");
    await expect(same).toContainText("shear strength");
  }
  await expect(cards.last().getByTestId("cases-against").locator("polyline")).toHaveCount(2);
  for (const row of over.against!.rows.filter((r) => r.round)) await expect(cards.last().getByTestId("compare-table").first()).toContainText(shown(row.cases[1][0].elastic_limit_load));
  // each is asked of the engine once, on the joint the plan left, with what differs in it
  expect(sent.cased).toHaveLength(2);
  expect(sent.cased.map((c) => c.cases.length)).toEqual([2, 2]);
  expect(JSON.stringify(sent.cased[0].joint)).toBe(JSON.stringify(SIDE.cases.approved.joint));
  await expect.poll(() => sent.reported.filter((state) => state === "done")).toHaveLength(2);
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: process.env.PLANNER_SHOTS ? 3200 : 900 }); // a shot holds the whole card
    for (const [k, name] of ["each", "range"].entries()) {
      expect(await cards.nth(k).evaluate((el) => el.scrollWidth <= el.clientWidth + 1), `the card is no wider than its place at ${width}`).toBe(true);
      if (process.env.PLANNER_SHOTS) await cards.nth(k).screenshot({ path: `${process.env.PLANNER_SHOTS}/cases-${name}-${width}.png` });
    }
  }
  await page.setViewportSize({ width: 1280, height: 900 });
  expect(bannedIn(await chat.innerText())).toEqual([]);

  // a reload keeps both, and a joint changed since marks them old, with a way to work them again on the joint as it is
  await page.reload();
  await expect(cards).toHaveCount(2);
  expect(sent.cased).toHaveLength(2);
  await say(page, TALK.changed.plan.ask);
  await expect(cards.first()).toHaveAttribute("data-state", "old");
  await cards.first().getByTestId("joint-again").click();
  await expect(cards).toHaveCount(3);
  await expect(cards.last()).toHaveAttribute("data-state", "current");
  expect(errors).toEqual([]);
});

test("a joint of three steps shows the equations its loads come from, and the load at a strain asked for with both its curves", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await play(page, [SIDE.steps, SIDE.letters]);
  await open(page);
  await say(page, SIDE.steps.plan.ask);
  const chat = page.getByTestId("joint-chat"), card = chat.getByTestId("joint-card");
  const film = (SIDE.steps.approved.report as unknown as { adhesives: { equations: { loads: number[]; constants: { lambda: number; long_load: number }[] }; design: { load: number } }[] }).adhesives[0];
  await expect(card.getByTestId("joint-card-answer")).toHaveCount(2);
  await expect(card.getByTestId("joint-card-lead").first()).toContainText(`${shown(film.equations.loads[1])} and ${shown(film.equations.loads[2])} N/mm`);
  await expect(card.getByTestId("joint-card-lead").last()).toContainText(`${shown(film.design.load)} N/mm`);
  for (const c of film.equations.constants) await expect(card.getByTestId("joint-card-constants")).toContainText(shown(c.long_load));
  await expect(card.getByTestId("joint-card-equations").locator(".katex")).toHaveCount(3);
  await expect(card.locator(".katex-error")).toHaveCount(0);
  await expect(card.getByTestId("joint-card-shear")).toBeVisible();
  await expect(card.getByTestId("joint-card-strain")).toBeVisible();
  // the same joint's equations in letters, for any number of steps
  await say(page, SIDE.letters.plan.ask);
  const formula = chat.getByTestId("joint-formula-card");
  await expect(formula.getByTestId("joint-formulas")).toContainText("where steps 2 and 3 meet");
  await expect(formula.locator(".katex-error")).toHaveCount(0);
  await expect(formula.getByTestId("joint-formulas")).not.toContainText("$");
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: process.env.PLANNER_SHOTS ? 3200 : 900 }); // a shot holds the whole card
    for (const [name, one] of [["steps", card], ["letters", formula]] as const) {
      expect(await one.evaluate((el) => el.scrollWidth <= el.clientWidth + 1), `the ${name} card is no wider than its place at ${width}`).toBe(true);
      if (process.env.PLANNER_SHOTS) await one.screenshot({ path: `${process.env.PLANNER_SHOTS}/${name}-${width}.png` });
    }
  }
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("a joint told while the model cannot be asked is not called unreadable (ADR-0238 amendment 4)", async ({ page }) => {
  await play(page, [TALK.stated]);
  await page.route(/\/v1\/workspace\/joint-plans$/, (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...TALK.stated.plan, state: "unavailable", steps: [] }) }));
  await open(page);
  await say(page, TALK.stated.plan.ask);
  const chat = page.getByTestId("joint-chat");
  await expect(chat).toContainText("Sentences can't be read here right now");
  await expect(chat).not.toContainText("Not a question I can read here");
});

test("a patch asked to be designed is answered with its plies, steps and size, and what would raise a joint's load with each input tried (ADR-0238 amendment 4)", async ({ page }) => {
  const errors: string[] = [], made = JSON.parse(readFileSync("tests/fixtures/planner/joint-design.json", "utf-8"));
  page.on("pageerror", pageErrors(errors));
  await play(page, [made.design, made.improve]);
  await open(page);
  await say(page, made.design.plan.ask);
  const chat = page.getByTestId("joint-chat"), card = chat.getByTestId("joint-design");
  await expect(card).toContainText("on each side of the damage");
  await expect(card).toContainText("N/mm is above the 150 N/mm asked for, in what is checked, with no factor of safety applied.");
  await expect(chat.getByTestId("joint-card")).toHaveCount(1); // the patch chosen is the joint on the page, answered as any other
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await card.evaluate((el) => el.scrollWidth <= el.clientWidth + 1), `the card is no wider than its place at ${width}`).toBe(true);
  }
  await page.setViewportSize({ width: 1280, height: 900 });
  await say(page, made.improve.plan.ask);
  await expect(chat.getByTestId("improve-card")).toContainText("helps most");
  await expect(chat.getByTestId("improve-card")).toContainText("The numbers here have no factor of safety in them.");
  await expect(chat.getByTestId("improve-card")).toContainText("shear lag with the overlap's bending"); // not the bond held flat's loads
  expect(bannedIn(await chat.innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("adhesives compared by their stiffness are said to share the strength the joint already had (ADR-0144 amendment 42)", async ({ page }) => {
  const swapped = JSON.parse(JSON.stringify(TALK.compared).replaceAll('"steps.all.length"', '"adhesives.1.shear_modulus"')) as Turn;
  await play(page, [TALK.stated, swapped]);
  await open(page);
  await say(page, TALK.stated.plan.ask);
  await expect(page.getByTestId("joint-card")).toHaveCount(1);
  await expect(page.getByTestId("old-values-warning")).toHaveCount(0);
  await say(page, "Compare three adhesives by their shear modulus");
  await expect(page.getByTestId("joint-compare")).toHaveCount(1);
  const warning = page.getByTestId("old-values-warning");
  await expect(warning).toContainText("This comparison varies adhesive 1, but uses the shear strength");
  expect(bannedIn(await warning.innerText())).toEqual([]);
  if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT });
});

test("a question of another joint is told which joint was worked, and one of this joint is answered (ADR-0184 amendment 55)", async ({ page }) => {
  await play(page, [TALK.stated]);
  await open(page);
  const chat = page.getByTestId("joint-chat");
  await say(page, TALK.stated.plan.ask);
  await expect(chat.getByTestId("joint-card")).toHaveCount(1);
  for (const [n, question] of ["What is the peak shear stress if the overlap is doubled?", "What is the elastic limit load with titanium plates?", "How long should the overlap be if the load is doubled?", "What is the shear stress at the middle with a thicker bondline?"].entries()) {
    await say(page, question);
    await expect(chat.getByText(/^The joint worked: /)).toHaveCount(n + 1);
  }
  await expect(chat.getByTestId("joint-card")).toHaveCount(1); // no answer card for any of them
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/joint-other-case.png` });
  await say(page, "What is the peak shear stress?");
  await expect(chat.getByTestId("joint-card")).toHaveCount(2);
  await expect(chat.getByTestId("joint-card").last().getByTestId("joint-card-values")).toBeVisible(); // the values used say which joint (amendment 54)
  await expect(chat.getByText(/^Solved for: /)).toHaveCount(0); // and it is not said twice
});

for (const [tool, testId, told] of [["improve", "improve-card", "values"], ["design", "joint-design", "tables"], ["design", "joint-design", "values"]] as const) {
  test(`the ${tool} card with its ${told}, with no answer card beside it, keeps its own joint's values once another joint is on the page (ADR-0184 amendment 49)`, async ({ page }) => {
    const alone = JSON.parse(readFileSync("tests/fixtures/planner/joint-design.json", "utf-8"))[tool];
    for (const plan of [alone.plan, alone.approved.plan]) plan.steps = plan.steps.filter((s: { tool: string }) => s.tool !== "answer"); // no answer card beside it
    if (tool === "design" && told === "values") for (const step of alone.approved.plan.steps) delete step.change?.found?.each; // a design that names no joint for each option
    await play(page, [alone, DOUBLE.stated]);
    await open(page);
    await say(page, alone.plan.ask);
    const card = page.getByTestId(testId);
    if (told === "values") await expect(card.getByTestId(`${testId}-values`)).toBeVisible(); // open, with nothing pressed
    else await expect(card.getByRole("table").filter({ hasText: "strength in tension" }).first()).toBeVisible();
    if (tool === "improve") await expect(card.getByLabel("Your joint's values, before the ones tried here")).toBeVisible();
    const before = space(await card.innerText());
    await say(page, "Now a double lap instead, both straps of steel.");
    await expect(page.getByTestId("joint-card-check")).toBeVisible();
    expect(space(await card.innerText())).toBe(before); // its own values and method still, none of the new joint's
  });
}

// A lap that bends, asked about its bending: the answer is of the kind that once went without its values (ADR-0184 amendment 49)
const LAP_BENDS = JSON.parse(readFileSync("tests/fixtures/joint/lap-bends.json", "utf-8")) as { joint: Record<string, unknown>; report: Report };
const bendingTurn = (question: string, asks = "outside"): Turn => {
  const steps = [{ ...(TALK.stated.plan as unknown as { steps: { tool: string }[] }).steps.find((s) => s.tool === "describe")!, n: 1 }, { n: 2, kind: "result", tool: "answer", line: "Answer from the result", question, change: { asks, form: "number" }, state: "planned", note: null }];
  return { plan: { ...TALK.stated.plan, ask: question, steps } as unknown as Turn["plan"],
    approved: { ...TALK.stated.approved, ...LAP_BENDS, plan: { ...(TALK.stated.approved.plan as object), ask: question, steps: steps.map((s) => (s.tool === "describe" ? { ...s, state: "done" } : s)) } } };
};
const TOLD = "Two plates bonded over 60 mm, a single lap, 3 mm thick each, pulled by 100 N/mm.";
const bends = (page: Page) => page.route("**/v1/joints/analyze", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...LOADED, report: LAP_BENDS.report, joint: (route.request().postDataJSON() as { joint: unknown }).joint }) }));
const PLANNED_BESIDE = { status: 200, contentType: "application/json", body: JSON.stringify({ proposes: true, provider: "anthropic", model: "claude-stand-in" }) };

for (const question of ["What is the peel stress?", "How large is the bending moment?", "How much does the overlap bend?", "What load does it fail at, with the bending counted?"]) {
  test(`the values stand open under an answer on the bending: ${question} (ADR-0184 amendment 49)`, async ({ page }) => {
    await play(page, [bendingTurn(question), bendingTurn(question)]);
    await bends(page);
    await open(page);
    await say(page, `${TOLD} ${question}`);
    const talk = page.getByTestId("joint-card").last();
    await expect(talk).toContainText("fail at");
    await expect(talk.locator("section").filter({ hasText: "Values used" })).toBeVisible();
    await page.route("**/v1/workspace/assistant", (route) => route.fulfill(PLANNED_BESIDE));
    await page.goto("/workspace/joint");
    const card = page.getByTestId("joint-chat").getByTestId("plan-card").last();
    await say(page, `${TOLD} ${question}`);
    await card.getByTestId("plan-approve").click();
    await expect(card.getByTestId("joint-plan-values")).toBeVisible();
    await expect(card.getByTestId("joint-plan-values")).toContainText("modulus");
  });
}

test("a bonded comparison asked alone says what a load worked out from the message stands on", async ({ page }) => {
  const turn = structuredClone(TALK.compared) as unknown as Turn & { plan: { steps: { n: number; tool: string; line: string }[] }; approved: { plan: { steps: unknown[] } } }, stated = (TALK.stated.plan as unknown as { steps: object[] }).steps[0];
  turn.plan.steps = [{ ...stated, n: 9, line: "Change the joint: the load 24 kN. Worked out from your message: 2 straps, 12 kN on each: 2 × 12 kN = 24 kN" } as never, ...turn.plan.steps.filter((s) => s.tool === "compare")];
  turn.approved.plan.steps = turn.plan.steps;
  await play(page, [TALK.stated, turn]);
  await open(page);
  await say(page, TALK.stated.plan.ask);
  await expect(page.getByTestId("joint-card")).toHaveCount(1);
  await say(page, "Now each strap carries 12 kN. Compare three overlaps.");
  await expect(page.getByTestId("joint-compare-from").first()).toBeVisible();
  expect((await page.getByTestId("joint-compare-from").first().innerText()).replace(/\s/g, " ")).toBe("From your message: 2 straps, 12 kN on each: 2 × 12 kN = 24 kN.");
});

test("a load worked out from a message is said on every later card for as long as it is the joint's: a check, a change, its undo, a comparison and a reload", async ({ page }) => {
  const words = "2 straps, 12 kN on each: 2 × 12 kN / 40 mm = 600 N/mm", SAID = `From your message: ${words}.`;
  type Told = { steps: { tool: string; line: string; change: { stated: { path: string; worked?: string }[] } }[] };
  const turn = structuredClone(DOUBLE.stated) as unknown as { plan: Told; approved: { plan: Told } }, described = turn.plan.steps.find((s) => s.tool === "describe")!;
  described.line += `. Worked out from your message: ${words}`;
  described.change.stated.find((e) => e.path === "applied.load")!.worked = words;
  turn.approved.plan.steps.find((s) => s.tool === "describe")!.line = described.line;
  const kept = new Conversations();
  await play(page, [turn, DOUBLE.check, DOUBLE.longer, DOUBLE.longer] as never);
  await page.route(/\/v1\/conversations/, (route) => { const r = route.request(); const [status, body] = kept.call("a", r.method(), new URL(r.url()).pathname, r.method() === "PUT" ? r.postDataJSON() : null); return route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) }); });
  await open(page);
  const said = page.getByTestId("joint-chat-answer"), times = async () => space(await said.last().innerText()).split(SAID).length - 1;
  const next = async (ask: string, count: number, card: string) => { await say(page, ask); await expect(said).toHaveCount(count); await expect(said.last().getByTestId(card)).toBeVisible({ timeout: 15_000 }); return times(); };
  expect(await next(DOUBLE.stated.plan.ask, 1, "joint-card")).toBe(1);
  expect(await next(DOUBLE.check.plan.ask, 2, "joint-check-card"), "a check").toBe(1);
  expect(await next(DOUBLE.longer.plan.ask, 3, "joint-card"), "a change").toBe(1);
  if (process.env.SHOT) await said.last().screenshot({ path: process.env.SHOT });
  await said.last().getByTestId("joint-undo").click();
  await say(page, "How long should the overlap be?"); // compared by the page itself
  await expect(said.last().getByTestId("joint-compare")).toBeVisible();
  expect(await times(), "a comparison after the undo").toBe(1);
  await page.waitForTimeout(1500); // the conversation is kept a moment after it changes
  const count = await said.count();
  await page.reload();
  await expect(said).toHaveCount(count);
  expect(await next(DOUBLE.longer.plan.ask, count + 1, "joint-card"), "after a reload").toBe(1);
});

test("a load worked out from a message is said on a button's answer, and no longer once a new load is told or typed on the joint; the line under every answer names the load it was worked at", async ({ page }) => {
  const words = "2 straps, 12 kN on each: 2 × 12 kN / 40 mm = 600 N/mm", SAID = `From your message: ${words}.`;
  type Told = { ask: string; steps: { tool: string; line: string; change: { stated: { path: string; value?: unknown; worked?: string }[] } }[] };
  type Double = { plan: Told; approved: { plan: Told } };
  const worked = structuredClone(DOUBLE.stated) as unknown as Double, described = worked.plan.steps.find((s) => s.tool === "describe")!;
  described.line += `. Worked out from your message: ${words}`;
  described.change.stated.find((e) => e.path === "applied.load")!.worked = words;
  worked.approved.plan.steps.find((s) => s.tool === "describe")!.line = described.line;
  const LOADS = JSON.parse(readFileSync("tests/fixtures/planner/joint-double-loads.json", "utf-8")) as Record<"500" | "450", { joint: unknown; report: unknown }>;
  const fresh = structuredClone(DOUBLE.stated) as unknown as Double;
  for (const plan of [fresh.plan, fresh.approved.plan]) plan.steps.find((s) => s.tool === "describe")!.line = "Change the joint: the load 500 N/mm";
  Object.assign(fresh.approved, LOADS["500"]);
  await play(page, [worked, fresh, DOUBLE.longer] as never);
  await page.route("**/v1/joints/analyze", (route) => { // the table's own answer, at the load it was sent with
    const { joint } = route.request().postDataJSON() as { joint: { applied: { load: number } } };
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...LOADED, ...(LOADS[String(joint.applied.load) as "500"] ?? DOUBLE.stated.approved), joint }) });
  });
  await open(page);
  const said = page.getByTestId("joint-chat-answer"), last = async () => space(await said.last().innerText());
  const line = (load: string, each: string) => `Check that this load is yours: ${load} on the whole joint, both outer plates together (${each} on each).`;
  await say(page, worked.plan.ask);
  await expect(page.getByTestId("joint-card")).toBeVisible();
  expect(await last()).toContain(SAID);
  expect(await last()).toContain(line("600 N/mm", "300 N/mm"));
  await page.getByTestId("joint-next-overlap").click();
  await expect(said.last().getByTestId("joint-compare")).toBeVisible();
  expect(await last(), "a button").toContain(SAID);
  expect(await last(), "a button").toContain("Check that this load is yours: 600 N/mm on the whole joint, both outer plates together.");
  await say(page, "Now the joint carries 500 N/mm.");
  await expect(page.getByTestId("joint-card")).toHaveCount(2);
  expect(await last(), "a new load").not.toContain("From your message");
  expect(await last(), "a new load").toContain(line("500 N/mm", "250 N/mm"));
  await page.getByTestId("joint-next-fea").click();
  await page.getByTestId("joint-applied-load").fill("450");
  await expect(page.getByTestId("joint-headline-check")).toHaveText(line("450 N/mm", "225 N/mm").replace(/ N/g, "\u00a0N"));
});

test("what the joint's calculation leaves out tells no load, and stands without the values", async ({ page }) => {
  await play(page, [bendingTurn("What does it leave out?")]);
  await bends(page);
  await open(page);
  await say(page, `${TOLD} What does it leave out?`);
  const talk = page.getByTestId("joint-card").last();
  await expect(talk).toContainText("Not in this calculation");
  await expect(talk.locator("section").filter({ hasText: "Values used" })).toHaveCount(0);
});

test("a question at a place answered in text beside the model ends with the values (ADR-0184 amendment 49)", async ({ page }) => {
  await play(page, []);
  await page.route("**/v1/workspace/assistant", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ proposes: false, provider: null, model: null }) }));
  const at = JSON.parse(readFileSync("tests/fixtures/joint/example-at.json", "utf-8"));
  await page.route("**/v1/joints/analyze", (route) => { const { joint } = route.request().postDataJSON() as { joint: { stations?: unknown } }; return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...(joint.stations ? at : LOADED), joint }) }); });
  await page.goto("/workspace/joint");
  await page.getByTestId("joint-example").click();
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  await say(page, "What is the shear stress at 5 mm?");
  await expect(page.getByTestId("joint-chat-answer").last()).toContainText("Values used.");
});
