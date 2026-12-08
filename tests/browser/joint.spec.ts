import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { bannedIn } from "../../lib/studio-copy";
import { pageErrors } from "./page-errors";

/** The bonded joint's page (ADR-0184), with the API played from the engine's own answers to the page's example (tests/fixtures/joint,
 * written by scripts/joint-fixtures.py and checked against the API by api/tests/test_joints_api.py). What the page sends is recorded,
 * so each test can say what was asked. */
const read = (name: string) => JSON.parse(readFileSync(`tests/fixtures/joint/${name}.json`, "utf-8"));
const LOADED = read("example-answer"), UNLOADED = read("example-limit");

type Sent = { joint?: Record<string, unknown> & { steps?: Record<string, number>[]; adhesives?: Record<string, unknown>[]; applied?: unknown } };

/** Plays the joint's route: the loaded example's answer while a load is stated, the unloaded one's otherwise, each with the table sent
 * as the table read; a refusal when `refuse` says so. */
async function playJoints(page: Page, refuse: (body: Sent) => string | null = () => null): Promise<Sent[]> {
  const sent: Sent[] = [];
  await page.route(/\/v1\/.*/, (route: Route) => {
    const path = new URL(route.request().url()).pathname;
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path.endsWith("/v1/joints/analyze")) {
      const body = route.request().postDataJSON() as Sent;
      sent.push(body);
      const refused = refuse(body);
      if (refused) return reply(422, { detail: refused });
      const answer = body.joint?.applied ? LOADED : UNLOADED;
      return reply(200, { ...answer, joint: body.joint });
    }
    return reply(404, { detail: "not in this scenario" });
  });
  return sent;
}

test("a bonded joint is picked at the FEA start and opens on the example, saying what the answer leaves out before any number", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await playJoints(page);
  await page.goto("/workspace/fea");
  await page.getByTestId("fea-start-kinds").locator("[data-kind=joint]").click();
  await expect(page).toHaveURL(/\/workspace\/joint\/?$/);
  await expect(page.locator(".cv-kind > span")).toHaveText("FEA · Bonded joint");
  const scope = page.getByTestId("joint-stage").getByTestId("joint-scope");
  await expect(scope).toContainText("Peel, and the bending from the offset between the two adherends' load paths");
  await expect(scope).toContainText("An adhesive that yields");
  await expect(page.getByTestId("joint-headline")).toHaveText("The adhesive stays elastic at 250 N/mm: its elastic limit is 386.1 N/mm");
  await expect(page.getByTestId("joint-adhesive-line")).toHaveText("largest shear stress 22.66 MPa at the start of step 1 (0 mm); elastic limit 386.1 N/mm.");
  await expect(page.getByTestId("joint-not-strength")).toContainText("It is not the joint's strength");
  await expect(page.getByTestId("joint-drawing")).toBeVisible();
  await expect(page.getByTestId("joint-chart").locator("polyline")).toHaveCount(1);
  expect(sent.at(-1)?.joint).toEqual(JSON.parse(readFileSync("lib/joint-example.json", "utf-8")));
  // the scope is said first: above the drawing in the stage, and first in the assistant
  const [scopeTop, drawingTop] = await Promise.all([scope.boundingBox(), page.getByTestId("joint-drawing").boundingBox()]);
  expect(scopeTop!.y).toBeLessThan(drawingTop!.y);
  await expect(page.getByTestId("joint-assistant").getByTestId("joint-scope-assistant")).toBeVisible();
  expect(bannedIn(await page.getByTestId("joint-assistant").innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("a change is worked at once, steps and adhesives are added, and with no load each adhesive is shown at its own limit", async ({ page }) => {
  const sent = await playJoints(page);
  await page.goto("/workspace/joint");
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  await page.getByTestId("joint-steps-0-length").fill("10");
  await expect.poll(() => sent.at(-1)?.joint?.steps?.[0]?.length).toBe(10);
  const before = sent.length;
  await page.getByTestId("joint-step-add").click();
  await expect.poll(() => sent.at(-1)?.joint?.steps?.length).toBe(5);
  expect(sent.length).toBeGreaterThan(before);
  await page.getByTestId("joint-adhesive-add").click();
  await expect.poll(() => sent.at(-1)?.joint?.adhesives?.length).toBe(2);
  expect(sent.at(-1)?.joint?.adhesives?.[1]).toEqual({ shear_modulus: 700, thickness: 0.15, shear_strength: 35 });
  // the load emptied: the table leaves it out, and the page shows each adhesive at its elastic limit
  await page.getByTestId("joint-applied-load").fill("");
  await expect.poll(() => sent.at(-1)?.joint && "applied" in sent.at(-1)!.joint!).toBe(false);
  await expect(page.getByTestId("joint-headline")).toHaveText("The adhesive's elastic limit is 386.1 N/mm");
  await expect(page.getByTestId("joint-chart-key")).toContainText("film adhesive at 386.1 N/mm");
  // kept in this browser: a reload opens the same joint
  await page.reload();
  await expect(page.getByTestId("joint-steps-0-length")).toHaveValue("10");
  await expect(page.getByTestId("joint-step")).toHaveCount(5);
});

test("a joint the engine refuses says so in its words and keeps the last answer", async ({ page }) => {
  await playJoints(page, (body) => (body.joint?.steps?.[1] && !("length" in body.joint.steps[1]) ? "Step 2 is missing: length" : null));
  await page.goto("/workspace/joint");
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  await page.getByTestId("joint-steps-1-length").fill("");
  await expect(page.getByTestId("joint-answer").getByRole("alert")).toContainText("Step 2 is missing: length");
  await expect(page.getByTestId("project-status")).toHaveAttribute("data-state", "stale");
  await expect(page.getByTestId("joint-headline")).toContainText("its elastic limit is 386.1 N/mm");
});
