import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { pageErrors } from "./page-errors";

/** A bonded joint in CAD (ADR-0184 amendment 35): drawn in 3D with its sizes on it, a size changed there, shown first and then the joint's, said
 * in its conversation and answered again. Every answer is the API's own (tests/fixtures/planner/joint-double.json, written by
 * api/tests/test_joint_planner.py; tests/fixtures/joint/). */
type Joint = { steps: { length: number }[]; middle?: string };
type Turn = { plan: { ask: string }; approved: { joint: Joint; report: unknown; plan: unknown } };
const DOUBLE = JSON.parse(readFileSync("tests/fixtures/planner/joint-double.json", "utf-8")) as Record<"stated" | "check" | "longer", Turn>;
const EXAMPLE = JSON.parse(readFileSync("tests/fixtures/joint/example-answer.json", "utf-8"));
const CHECK = JSON.parse(readFileSync("tests/fixtures/joint/double-check.json", "utf-8"));

async function play(page: Page, turns: Turn[], refuse?: (joint: Joint) => string | null): Promise<{ analyzed: Joint[]; checks: number }> {
  const sent = { analyzed: [] as Joint[], checks: 0 };
  let asked = -1;
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request(), path = new URL(request.url()).pathname;
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: true, stages: true, provider: "anthropic", model: "claude-stand-in" });
    if (path === "/v1/joints/analyze") {
      const { joint } = request.postDataJSON() as { joint: Joint }, why = refuse?.(joint);
      sent.analyzed.push(joint);
      if (why) return reply(422, { detail: why });
      const known = Object.values(DOUBLE).find((t) => JSON.stringify(t.approved.joint) === JSON.stringify(joint));
      return reply(200, { ...EXAMPLE, joint, report: known ? known.approved.report : EXAMPLE.report });
    }
    if (path === "/v1/joints/check") { sent.checks += 1; return reply(200, CHECK); }
    const plans = /^\/v1\/workspace\/joint-plans(?:\/([^/]+))?(\/approve|\/steps\/\d+)?$/.exec(path);
    if (!plans) return reply(404, { detail: "not in this scenario" });
    if (!plans[1]) { asked += 1; return reply(200, turns[asked].plan); }
    return reply(200, plans[2] === "/approve" ? turns[asked].approved : turns[asked].approved.plan);
  });
  return sent;
}
const say = async (page: Page, words: string) => { const box = page.getByLabel("Message the joint assistant"); await box.fill(words); await box.press("Enter"); };
const shape = (page: Page) => page.getByTestId("joint-shape");
/** The double lap told in the chat and its CAD opened from there. */
async function toCad(page: Page, by: () => Promise<void>) {
  await page.goto("/workspace/joint?view=chat");
  await expect(page.getByTestId("joint-chat-start")).toBeVisible();
  await say(page, DOUBLE.stated.plan.ask);
  await expect(page.getByTestId("joint-next")).toBeVisible();
  await by();
  await page.waitForURL(/\/workspace\/cad\/joint/);
  await expect(shape(page)).toHaveAttribute("data-drawn", "true");
}

test("the joint told in the chat opens in CAD, a size is shown there first, then used, said and answered again, and is there after a reload", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, [DOUBLE.stated]);
  await toCad(page, () => page.getByTestId("joint-next-cad").click());

  // the same joint, whole: the middle once, an outer part and a bond on each side of it, with its sizes on the drawing and in the tree
  await expect(shape(page)).toHaveAttribute("data-blocks", "5");
  for (const text of ["Overlap 40 mm", "6 mm", "3 mm", "Bond 0.2 mm, two"]) await expect(page.getByTestId("joint-sizes").locator("text", { hasText: text }).first()).toHaveText(text);
  await expect(page.locator("#panel-shape")).toContainText("Double lap");
  await expect(page.getByTestId("cad-size-steps-0-length")).toHaveValue("40");
  await expect(page.getByTestId("cad-width")).toHaveText("not given");
  await expect(page.getByTestId("joint-opened-in-cad")).toHaveText("Drawn from the values in this conversation. The width isn't given, so it's drawn 25 mm wide.");
  await expect(page.getByTestId("cad-size-rows")).toHaveText("Peak shear29.3 MPaMiddle of the bond1.18 MPaElastic limit716.7 N/mm");
  await expect(page.getByTestId("joint-answer-headline").or(page.getByTestId("joint-card").locator("h3")).first()).toContainText("29.3 MPa");

  // 50 mm on the slider: shown over the joint, which stays as it is
  await page.getByTestId("cad-size-slider").fill("50");
  await expect(shape(page)).toHaveAttribute("data-ghost", "true");
  await expect(page.getByTestId("cad-next-steps-0-length")).toHaveText("→ 50 mm");
  await expect(page.getByTestId("cad-size-rows")).toContainText("717.2 N/mm");
  await expect(page.getByTestId("cad-size-steps-0-length")).toHaveValue("40");
  await page.getByTestId("cad-size-keep").click(); // Keep 40 mm
  await expect(shape(page)).toHaveAttribute("data-ghost", "false");
  await expect(page.getByTestId("cad-size-rows")).toContainText("716.7 N/mm");
  await expect(page.getByTestId("joint-set-in-cad")).toHaveCount(0);

  // typed in the tree instead, and used: the conversation says it and answers the question again on the joint as it is now
  const box = page.getByTestId("cad-size-steps-0-length");
  await box.fill("50"); await box.press("Enter");
  await expect(page.getByTestId("cad-size-use")).toHaveText("Use 50 mm");
  await page.getByTestId("cad-size-use").click();
  await expect(box).toHaveValue("50");
  await expect(page.getByTestId("joint-set-in-cad")).toContainText("You set the overlap to 50 mm in CAD");
  await expect(page.getByTestId("joint-card")).toHaveCount(2);
  await expect(page.getByTestId("joint-card").last()).toContainText("717.2 N/mm");
  expect(sent.analyzed.at(-1)!.steps[0].length).toBe(50);

  // still there after the page is opened again
  await page.waitForTimeout(600);
  await page.reload();
  await expect(page.getByTestId("cad-size-steps-0-length")).toHaveValue("50");
  await expect(page.getByTestId("joint-set-in-cad")).toContainText("You set the overlap to 50 mm in CAD");
  // and taken back
  await page.getByTestId("joint-set-undo").click();
  await expect(page.getByTestId("cad-size-steps-0-length")).toHaveValue("40");
  await expect(page.getByTestId("joint-set-undo")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("a question of two parts is answered in both again, after a size set in CAD and after a change told in the chat", async ({ page }) => {
  // the two parts as the reader may give them, each an answer of its own
  const parts = (given: unknown) => {
    const plan = given as { steps: object[] }, [set, ask] = plan.steps, each = (n: number, question: string, asks: string) => ({ ...ask, n, question, line: `Answer: ${question}`, change: { asks, form: "number" } });
    return { ...plan, steps: [set, each(2, "What is the peak shear in the bond?", "peak"), each(3, "Does it yield?", "limit")] };
  };
  const two = { ...DOUBLE.stated, plan: parts(DOUBLE.stated.plan), approved: { ...DOUBLE.stated.approved, plan: parts(DOUBLE.stated.approved.plan) } } as unknown as Turn;
  const back = { ...DOUBLE.longer, plan: { ...DOUBLE.longer.plan, id: "5d1f2c3a-7777-4888-9999-000000000017" } } as Turn;
  await play(page, [two, back]);
  const heads = (n: number) => page.getByTestId("joint-card").nth(n).getByTestId("joint-card-lead");
  await toCad(page, () => page.getByTestId("joint-next-cad").click());
  await expect(heads(0)).toHaveCount(2);
  await page.getByTestId("cad-size-slider").fill("50");
  await page.getByTestId("cad-size-use").click();
  await expect(heads(1)).toHaveCount(2);
  await expect(heads(1).first()).toContainText("The largest shear stress is");
  await expect(heads(1).last()).toContainText("elastic");
  // the same change told in the chat, from the joint as it was
  await page.getByTestId("joint-set-undo").click();
  await page.getByTestId("view-chat").click();
  await say(page, DOUBLE.longer.plan.ask);
  await expect(heads(2)).toHaveCount(2);
  await expect(heads(2).first()).toContainText("The largest shear stress is");
  await expect(heads(2).last()).toContainText("elastic");
  // and kept whole
  await page.waitForTimeout(600);
  await page.reload();
  await expect(heads(2)).toHaveCount(2);
});

test("'show me in CAD' and 'show it in FEA' open the views with nothing asked of the model, and the 3D check run once stays with the joint", async ({ page }) => {
  const sent = await play(page, [DOUBLE.stated, DOUBLE.check]);
  await toCad(page, () => say(page, "Show me in CAD"));
  await say(page, DOUBLE.check.plan.ask);
  await page.getByTestId("plan-approve").click(); // beside the model a sentence waits for Approve, as in FEA
  await expect(page.getByTestId("cad-width")).toHaveText("25 mm"); // the width the check was given
  await expect(page.getByTestId("joint-opened-in-cad")).toHaveText("Drawn from the values in this conversation.");
  await say(page, "show it in FEA");
  await page.waitForURL(/\/workspace\/joint(\?|$)/);
  await expect(page.getByTestId("joint-solid")).toBeVisible();
  await page.getByTestId("view-cad").click();
  await expect(page.getByTestId("cad-width")).toHaveText("25 mm");
  expect(sent.checks).toBe(1);
  // and the width it was given stays after the page is opened again and the joint has changed
  await page.getByTestId("cad-size-slider").fill("50");
  await page.getByTestId("cad-size-use").click();
  await expect(page.getByTestId("joint-set-in-cad")).toBeVisible();
  await page.waitForTimeout(600);
  await page.reload();
  await expect(page.getByTestId("cad-size-steps-0-length")).toHaveValue("50");
  await expect(page.getByTestId("cad-width")).toHaveText("25 mm");
});

test("a size the engine refuses can't be used, and its reason is told in the engine's words", async ({ page }) => {
  await play(page, [], (joint) => (joint.steps[0].length > 15 ? "Step 1 is longer than this calculation covers." : null));
  await page.goto("/workspace/cad/joint");
  await expect(page.getByTestId("cad-empty")).toContainText("No joint yet");
  await page.getByTestId("cad-joint-example").click();
  await expect(shape(page)).toHaveAttribute("data-blocks", "12"); // four steps, two parts and their bond in each
  await page.getByTestId("cad-size-slider").fill("20");
  await expect(page.getByTestId("cad-size-refused")).toHaveText("Step 1 is longer than this calculation covers.");
  await expect(page.getByTestId("cad-size-use")).toBeDisabled();
  const typed = page.getByTestId("cad-size-steps-0-length");
  await typed.fill("two"); await typed.press("Enter");
  await expect(page.getByTestId("cad-rail").getByRole("alert")).toHaveText("Give a size above zero in mm.");
  await typed.press("Escape");
  // another size of the joint, with two changed at once
  await page.getByTestId("cad-size-slider").fill("10");
  await page.getByTestId("cad-size-pick").selectOption("adhesives.0.thickness");
  await page.getByTestId("cad-size-slider").fill("0.2");
  await expect(page.getByTestId("cad-size-use")).toHaveText("Use these 2 sizes");
  await page.getByTestId("cad-size-use").click();
  await expect(page.getByTestId("joint-set-in-cad")).toContainText("You set step 1's length to 10 mm and the film adhesive's thickness to 0.2 mm in CAD");
});

test("on a phone the drawing is over the sizes, and what was changed is in the chat when it is opened", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await play(page, [DOUBLE.stated]);
  await toCad(page, () => page.getByTestId("joint-next-cad").click());
  await page.getByTestId("sheet-card").click();
  await page.getByTestId("cad-size-slider").fill("50");
  await page.getByTestId("cad-size-use").click();
  await page.getByTestId("sheet-chat").click();
  await expect(page.getByTestId("joint-set-in-cad")).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
