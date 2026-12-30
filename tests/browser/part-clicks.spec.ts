import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import { pageErrors } from "./page-errors";

// The places clicked on a part's model go with the message (ADR-0253): each a tag in the message box, Shift and click adding more; sent
// with the message in the order clicked, with the size and the position the map gives; the plan's place lit from its card before anything
// runs; and a question back keeping the places its sentence had. The API is played: a plate with two holes, and plans in its shape.
test.describe.configure({ mode: "parallel" });

const PLATE = JSON.parse(readFileSync("tests/fixtures/part-page/skin-panel-surface.json", "utf8")).read;
// the fixture's drawing is from before a drawing held its holes' outlines (ADR-0167 amendment 18): the two are added here
PLATE.drawing.holes = PLATE.map.walls[0].holes.map((h: { id: string; centre_mm: number[]; diameter_mm: number }) => ({ wall: "W1", hole: h.id,
  points: Array.from({ length: 49 }, (_, i) => [h.centre_mm[0] + (h.diameter_mm / 2) * Math.cos((i * Math.PI) / 24), h.centre_mm[1] + (h.diameter_mm / 2) * Math.sin((i * Math.PI) / 24), 0]).flat() }));
const PLAN = JSON.parse(readFileSync("tests/fixtures/planner/part-plan-proposed.json", "utf8"));
const QUESTION = JSON.parse(readFileSync("tests/fixtures/planner/part-plan-question.json", "utf8"));
const FILE = Buffer.from("ISO-10303-21;\nHEADER;\nFILE_NAME('plate');\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n");
type Pick = { is: string; wall: string; id: string | null; size: number; centre_mm: number[]; at_mm: number[] | null };
type Sent = { ask: string; picks: Pick[]; since: number };

const step = (n: number, tool: string, line: string, change: unknown) => ({ ...PLAN.steps[0], n, tool, role: "Setup", line, quote: line, change });
const plan = (ask: string, ...steps: unknown[]) => ({ ...PLAN, ask, steps });

async function open(page: Page, answers: (sent: Sent) => unknown): Promise<Sent[]> {
  const sent: Sent[] = [];
  await page.route(/\/v1\/.*/, (route) => {
    const request = route.request(), path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/part-maps") return json(PLATE);
    if (path === "/v1/part-plans") { sent.push(request.postDataJSON()); return json(answers(sent[sent.length - 1])); }
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "stand-in", stages: false });
    return json({ detail: "not played" }, 404);
  });
  await page.goto("/workspace/part");
  await expect(page.getByTestId("part-drop")).toBeVisible({ timeout: 20_000 });
  await page.getByTestId("part-file-input").setInputFiles({ name: "plate.step", mimeType: "application/step", buffer: FILE });
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true", { timeout: 20_000 });
  await page.waitForTimeout(300); // the first frame drawn
  return sent;
}

/** Where on the screen a place is: near where the framed plate shows it, moving the pointer until the model says it is on it. */
async function spot(page: Page, wanted: RegExp, dx: number, dy: number): Promise<{ x: number; y: number }> {
  const model = page.getByTestId("part-model"), box = (await model.locator("canvas").boundingBox())!;
  for (const [ax, ay] of [[0, 0], [4, 0], [-4, 0], [0, 4], [0, -4], [8, 0], [-8, 0], [0, 8], [0, -8], [12, 6], [-12, -6], [12, -6], [-12, 6]]) {
    const at = { x: box.x + box.width / 2 + dx + ax, y: box.y + box.height / 2 + dy + ay };
    await page.mouse.move(at.x, at.y);
    const on = await expect.poll(() => model.getAttribute("data-pointed"), { timeout: 1_500, intervals: [50] }).toMatch(wanted).then(() => true, () => false);
    if (on) return at;
  }
  throw new Error(`the pointer is on no ${wanted}: it is on ${await model.getAttribute("data-pointed")}`);
}
const EDGE = [/^W1 E\d$/, -116, -47] as const, HOLE = [/^W1 H\d$/, 211, 40] as const;

test("places clicked are tags in the message box, Shift adds more, and they go with the message; the plan lights its place before it runs", async ({ page }) => {
  test.setTimeout(120_000);
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await open(page, ({ picks }) => plan(`Hold edge ${picks[0].id} of W1 and hole H1 of W1`, step(1, "hold", "Hold it", { action: "hold", on: [{ wall: "W1", edge: picks[0].id }], holds: "clamped" })));
  const edge = await spot(page, ...EDGE), hole = await spot(page, ...HOLE);
  const model = page.getByTestId("part-model"), tags = page.getByTestId("part-tags");
  await expect(tags).toHaveCount(0);
  await page.mouse.click(edge.x, edge.y);
  await expect(tags.getByTestId("part-tag")).toHaveCount(1);
  await page.keyboard.down("Shift");
  await page.mouse.click(hole.x, hole.y);
  await page.keyboard.up("Shift");
  await expect(tags.getByTestId("part-tag")).toHaveCount(2);
  await expect(tags).toContainText(/1Edge E\d of W1, (80|200) mm.*2Hole H\d of W1, 1[06] mm across/);
  await expect(model).toHaveAttribute("data-clicked", /^W1 E\d; W1 H\d$/);
  // a click on nothing leaves the tags; the cross takes one off; Shift and a click puts it back
  await tags.getByTestId("part-tag-remove").last().click();
  await expect(tags.getByTestId("part-tag")).toHaveCount(1);
  await page.keyboard.down("Shift");
  await page.mouse.click(hole.x, hole.y);
  await page.keyboard.up("Shift");
  await expect(tags.getByTestId("part-tag")).toHaveCount(2);
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/tags.png` });

  await page.getByLabel("Message the part assistant", { exact: true }).fill("Hold these");
  await page.getByLabel("Message the part assistant", { exact: true }).press("Enter");
  await expect.poll(() => sent.length).toBe(1);
  expect(sent[0]).toMatchObject({ ask: "Hold these", since: 0 });
  expect(sent[0].picks.map((p) => p.is)).toEqual(["edge", "hole"]);
  const written = PLATE.map.walls[0].edges.find((e: { id: string }) => e.id === sent[0].picks[0].id);
  expect(sent[0].picks[0]).toMatchObject({ wall: "W1", size: written.length_mm, centre_mm: written.centre_mm });
  expect(sent[0].picks[0].at_mm).toHaveLength(3);
  await expect(tags).toHaveCount(0); // they went with the message, whose bubble shows them
  await expect(page.getByTestId("part-tags-sent").getByTestId("part-tag")).toHaveCount(2);
  await expect(model).toHaveAttribute("data-picked", ""); // and nothing but the plan's own place stays lit
  const card = page.getByTestId("plan-card");
  await expect(card.getByTestId("part-plan-places")).toContainText(/Held\s*edge E\d of W1/);
  await expect(card.getByTestId("part-plan-unused")).toContainText(/hole H\d of W1.*does nothing there/);
  await expect(model).toHaveAttribute("data-planned", `W1 ${sent[0].picks[0].id}`);
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/card.png` });
  // edited, the sentence comes back with its places
  await card.getByTestId("plan-edit").click();
  await expect(tags.getByTestId("part-tag")).toHaveCount(2);
  await expect(model).toHaveAttribute("data-planned", "");
  expect(errors).toEqual([]);
});

test("an answer to a question keeps the places of its sentence; one that asks for the click again takes the new place instead", async ({ page }) => {
  test.setTimeout(120_000);
  const asks = ["Which way does the pull go?", "Which place do you mean? Click it on the model, then send your answer."];
  const sent = await open(page, ({ ask }) => ({ ...QUESTION, ask, question: asks[Math.min(sent.length, 2) - 1] }));
  const edge = await spot(page, ...EDGE), hole = await spot(page, ...HOLE);
  const send = async (text: string) => { await page.getByLabel("Message the part assistant", { exact: true }).fill(text); await page.getByLabel("Message the part assistant", { exact: true }).press("Enter"); };
  const tag = page.getByTestId("part-tags").getByTestId("part-tag"); // the scene answers a click on its next frame
  await page.mouse.click(edge.x, edge.y);
  await expect(tag).toHaveCount(1);
  await send("Pull this edge with 2 kN");
  await expect(page.getByTestId("plan-question")).toHaveCount(1);
  await send("along x");
  await expect.poll(() => sent.length).toBe(2);
  expect(sent[1]).toMatchObject({ ask: "Pull this edge with 2 kN. along x", since: "Pull this edge with 2 kN".length });
  expect(sent[1].picks).toEqual(sent[0].picks);
  await expect(page.getByTestId("plan-question")).toHaveCount(2);
  await page.mouse.click(hole.x, hole.y);
  await expect(tag).toHaveCount(1);
  await send("this one");
  await expect.poll(() => sent.length).toBe(3);
  expect(sent[2].picks.map((p) => p.is)).toEqual(["edge", "hole"]); // the sentence's own, and the new one in the place of none
  expect(sent[2].since).toBe("Pull this edge with 2 kN".length);
});
