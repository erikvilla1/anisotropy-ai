import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { bannedIn } from "../../lib/studio-copy";

/** A project's report on the page (ADR-0192, slice 4d): the Report row last in the model tree, the report open in the middle with
 * "Back to the model" and "Download PDF", and the paper alone when printed where the API cannot typeset it; where it can (amendment 5),
 * the typeset PDF in the middle and Download PDF saving that file. The API is played from its own answers
 * (tests/fixtures/report/*.json, written by api/tests/test_report.py) and the engine's stored answer to the wing. */
const WING = JSON.parse(readFileSync("tests/fixtures/report/wing-report.json", "utf-8"));
const COUPON = JSON.parse(readFileSync("tests/fixtures/report/coupon-report.json", "utf-8"));
const CAPS = JSON.parse(readFileSync("tests/fixtures/wing/caps-answer.json", "utf-8"));
const SHOTS = process.env.PLANNER_SHOTS ?? ".local/website/screenshots";
const json = (route: Route, body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
type Written = { id: string; title: string; written_at: string; writer: string; withheld: boolean };

/** The page's API: a model reading, requests worked as stages when `stages`, and the project's reports, none until one is written
 * unless `kept`. A report asked for is `written`, or refused with `refused`'s words. What the page sends is recorded. */
async function play(page: Page, { stages, written, kept = false, refused = null, pdf = null }:
  { stages: boolean; written: Written; kept?: boolean; refused?: unknown; pdf?: string | null }) {
  const sent = { written: 0, put: 0, listed: 0, read: [] as string[], typeset: [] as string[], refused };
  let reports: Written[] = kept ? [written] : [];
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/v1/workspace/assistant") return json(route, { proposes: true, provider: "anthropic", model: "claude-stand-in", stages });
    if (path === "/v1/wake") return json(route, { waking: false }, 202);
    if (path === "/v1/wings/analyze") return json(route, { ...CAPS, wing: (request.postDataJSON() as { wing: unknown }).wing });
    if (path === "/v1/coupon-tests") return json(route, { all: true, plates: true, ansys_model: false });
    // the report typeset by the API (ADR-0192 amendment 5): its PDF when `pdf`, else the API's words for a server with no typesetter
    const typeset = /^\/v1\/projects\/[^/]+\/reports\/([^/]+)\/pdf$/.exec(path);
    if (typeset) {
      sent.typeset.push(typeset[1]);
      return pdf ? route.fulfill({ status: 200, contentType: "application/pdf", body: pdf })
        : json(route, { detail: "This server cannot typeset the report's PDF right now. Print the report from its page instead." }, 503);
    }
    const asked = /^\/v1\/projects\/([^/]+)\/reports(?:\/([^/]+))?$/.exec(path);
    if (asked) {
      if (!stages) return json(route, { detail: "Not Found" }, 404);
      const id = asked[2];
      if (id) {
        sent.read.push(id);
        const found = reports.find((r) => r.id === id);
        return found ? json(route, found) : json(route, { detail: `No report ${id} of yours` }, 404);
      }
      if (request.method() === "POST") {
        sent.written += 1;
        if (sent.refused) return json(route, sent.refused, 422);
        reports = [written, ...reports.filter((r) => r.id !== written.id)];
        return json(route, written);
      }
      sent.listed += 1;
      return json(route, reports.map(({ id: rid, title, written_at, writer, withheld }) => ({ id: rid, title, written_at, writer, withheld })));
    }
    const project = /^\/v1\/projects\/([^/]+)$/.exec(path);
    if (project) {
      if (request.method() === "PUT") sent.put += 1;
      const body = request.method() === "PUT" ? request.postDataJSON() : { kind: "wing", name: "Wing", content: { wing: CAPS.wing } };
      return json(route, { ...body, id: project[1], form_version: null, units: null, designation: null, last_check_run_id: null, created_at: "2026-12-08T09:00:00+00:00",
        updated_at: "2026-12-08T09:00:00+00:00", jobs: [] });
    }
    return json(route, { detail: "not in this scenario" }, 404);
  });
  await page.addInitScript((wing) => {
    if (window !== window.top) return; // the typeset PDF's frame has no storage of its own
    // the browser's print window is the PDF's way out: counted here, never opened
    (window as unknown as { printed: number }).printed = 0;
    window.print = () => { (window as unknown as { printed: number }).printed += 1; };
    if (sessionStorage.getItem("seeded")) return;
    sessionStorage.setItem("seeded", "1");
    if (wing) localStorage.setItem("anisotropy.wing.v1", JSON.stringify(wing));
  }, CAPS.wing);
  return sent;
}

test.describe("pictured", () => {
  test.use({ deviceScaleFactor: 2 });

  test("the wing's report: written from the Report row, open in the middle, back to the model, and printed alone (ADR-0192, slice 4d)", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const sent = await play(page, { stages: true, written: WING.written });
    await page.goto("/workspace/wing");
    await expect(page.getByTestId("card-verdict")).toBeVisible();

    // the Report row, the tree's step before History, with nothing written yet
    const row = page.getByTestId("panel-wing-report");
    await expect(row).toBeVisible({ timeout: 15_000 });
    await expect(row.locator(".ws-panel-step")).toHaveText("11");
    await expect(page.getByTestId("panel-wing-history").locator(".ws-panel-step")).toHaveText("12");
    await expect(row.locator(".ws-panel-note")).toHaveText("not written");
    await expect(page.getByTestId("tree-tab-wing-report")).toBeVisible();
    await row.getByTestId("report-write").click();

    // the wing goes to the server as it stands, then the report is written and opens in the middle
    const view = page.getByTestId("report-view");
    await expect(view).toBeVisible({ timeout: 15_000 });
    expect(sent.put).toBeGreaterThan(0);
    expect(sent.written).toBe(1);
    const paper = view.getByTestId("agent-report");
    await expect(paper.locator(".agent-report-eyebrow")).toHaveText("Wing analysis");
    await expect(paper.getByTestId("agent-report-title")).toHaveText("Example straight wing");
    await expect(paper.locator(".agent-report-meta")).toHaveText(/^Written from this project's runs · \d{1,2} December 2026$/);
    await expect(paper.locator("section h2")).toHaveText(["1The problem", "2How it was analysed", "3Results", "4Checks", "5Limits"]);
    const verdict = WING.written.sections[2].verdict as string[];
    await expect(paper.getByTestId("agent-report-verdict").locator("p")).toHaveText(verdict);
    // the limits as code states them, at the head of the limits, so no report leaves one out
    await expect(paper.getByTestId("agent-report-limits").getByTestId("agent-report-stated").locator("li")).toHaveText(WING.written.sections[4].stated as string[]);
    await expect(paper.locator(".agent-report-equation .katex").first()).toBeVisible();
    const rows = WING.written.sections[2].rows as { label: string }[];
    await expect(paper.getByTestId("agent-report-results").locator("tbody th")).toHaveText(rows.map((r) => r.label));
    expect(bannedIn(await paper.innerText())).toEqual([]);

    // the row lists the sections, ticked
    await expect(row.locator(".ws-panel-note")).toHaveText("5 sections");
    await expect(row.getByTestId("report-row-sections").locator("li")).toHaveText(["1 The problem", "2 How it was analysed", "3 Results", "4 Checks", "5 Limits"]);
    await page.screenshot({ path: `${SHOTS}/report-view.png` });

    // Download PDF is the browser's print window, the report's title the file's name; printed, the paper alone shows
    await view.getByTestId("report-print").click();
    expect(await page.evaluate(() => (window as unknown as { printed: number }).printed)).toBe(1);
    const named = await page.evaluate(() => { window.dispatchEvent(new Event("beforeprint")); const t = document.title; window.dispatchEvent(new Event("afterprint")); return t; });
    expect(named).toBe("example-straight-wing-report");
    await page.emulateMedia({ media: "print" });
    await expect(paper).toBeVisible();
    for (const hidden of ["tree-icons", "ws-assistant", "ws-card", "ws-stage", "ws-rail"]) await expect(page.getByTestId(hidden)).toBeHidden();
    await expect(view.getByTestId("report-print")).toBeHidden();
    await page.screenshot({ path: `${SHOTS}/report-print.png`, fullPage: true });
    await page.emulateMedia({ media: "screen" });

    // back to the model, then open again from the row; Esc goes back too
    await view.getByTestId("report-back").click();
    await expect(view).toBeHidden();
    await expect(page.getByTestId("wing-model")).toBeVisible();
    await row.getByTestId("report-open").click();
    await expect(page.getByTestId("report-view")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("report-view")).toBeHidden();
    await expect(page.getByTestId("ws-rail")).toBeVisible(); // Esc went back to the model, and left the tree open
    expect(sent.written).toBe(1);
    expect(errors).toEqual([]);
  });
});

test("a report already written is the row's on opening, and where requests are not worked as stages there is no Report row", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const sent = await play(page, { stages: true, written: WING.written, kept: true });
  await page.goto("/workspace/wing");
  const row = page.getByTestId("panel-wing-report");
  await expect(row.locator(".ws-panel-note")).toHaveText("5 sections", { timeout: 15_000 });
  await expect(row.getByTestId("report-write")).toHaveText("Write it again");
  expect(sent.listed).toBeGreaterThan(0);
  expect(sent.read).toContain(WING.written.id);
  await row.getByTestId("report-open").click();
  await expect(page.getByTestId("report-view").getByTestId("agent-report-title")).toHaveText("Example straight wing");
  await page.getByTestId("report-back").click();
  await expect(page.getByTestId("report-view")).toHaveCount(0);
  // a report written as a request's stage opens from its card's "Open the report" (lib/agent-reports.ts, announceReport)
  await page.evaluate((id) => window.dispatchEvent(new CustomEvent("ws:report", { detail: { id, open: true } })), WING.written.id as string);
  await expect(page.getByTestId("report-view")).toBeVisible();
  expect(sent.written).toBe(0);
  expect(errors).toEqual([]);
});

test("with requests not worked as stages the wing's tree has no Report row", async ({ page }) => {
  await play(page, { stages: false, written: WING.written });
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  await expect(page.getByTestId("panel-wing-history")).toBeAttached();
  await expect(page.getByTestId("panel-wing-report")).toHaveCount(0);
});

test("a coupon with no finished run of the model as it stands: the Report row says so in the API's words, and a coupon's report reads in its page's words", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const sent = await play(page, { stages: true, written: COUPON.written, refused: COUPON.refused });
  await page.goto("/workspace/fea?for=coupon");
  const row = page.getByTestId("panel-report");
  await expect(row).toBeVisible({ timeout: 15_000 });
  await row.getByTestId("report-write").click();
  await expect(row.getByTestId("report-problem")).toHaveText(COUPON.refused.detail);
  await expect(page.getByTestId("report-view")).toHaveCount(0);
  expect(sent.written).toBe(1);
  expect(sent.put).toBeGreaterThan(0);

  // once there is a run, the report is written; its verdict is the coupon page's own words
  sent.refused = null;
  await row.getByTestId("report-write").click();
  const paper = page.getByTestId("report-view").getByTestId("agent-report");
  await expect(paper.locator(".agent-report-eyebrow")).toHaveText("Coupon test", { timeout: 15_000 });
  await expect(paper.getByTestId("agent-report-verdict").locator("p").first()).toHaveText("Holds, R = 1.032.");
  await expect(paper.getByTestId("agent-report-results").locator("tr[data-row=reaction] td")).toHaveText("16220 N");
  await expect(row.getByTestId("report-problem")).toHaveCount(0);
  expect(bannedIn(await paper.innerText())).toEqual([]);
  await page.screenshot({ path: `${SHOTS}/report-view-coupon.png` });
  expect(errors).toEqual([]);
});

test("where the API typesets the report, the middle shows its PDF and Download PDF saves that file under the report's title (ADR-0192 amendment 5)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const pdf = "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj "
    + "3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n";
  const sent = await play(page, { stages: true, written: WING.written, kept: true, pdf });
  await page.goto("/workspace/wing");
  const row = page.getByTestId("panel-wing-report");
  await expect(row.locator(".ws-panel-note")).toHaveText("5 sections", { timeout: 15_000 });
  await row.getByTestId("report-open").click();
  const view = page.getByTestId("report-view");
  await expect(view).toHaveAttribute("data-paper", "pdf", { timeout: 15_000 });
  expect(sent.typeset).toEqual([WING.written.id]);
  await expect(view.getByTestId("report-pdf")).toHaveAttribute("src", /^blob:/);
  await expect(view.getByTestId("report-pdf")).toHaveAttribute("title", "Example straight wing: report");
  await expect(view.getByTestId("agent-report")).toHaveCount(0);
  await expect(view.getByTestId("report-print")).toHaveCount(0);
  const saving = page.waitForEvent("download");
  await view.getByTestId("report-download").click();
  const saved = await saving;
  expect(saved.suggestedFilename()).toBe("example-straight-wing-report.pdf");
  expect(await page.evaluate(() => (window as unknown as { printed: number }).printed)).toBe(0);
  await view.getByTestId("report-back").click();
  await expect(view).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("while the PDF is typeset the report shows as the page sets it, and a server with no typesetter leaves it so, printed by the browser", async ({ page }) => {
  const sent = await play(page, { stages: true, written: WING.written, kept: true });
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("panel-wing-report").locator(".ws-panel-note")).toHaveText("5 sections", { timeout: 15_000 });
  await page.getByTestId("panel-wing-report").getByTestId("report-open").click();
  const view = page.getByTestId("report-view");
  await expect(view).toHaveAttribute("data-paper", "html");
  expect(sent.typeset).toEqual([WING.written.id]);
  await expect(view.getByTestId("agent-report-title")).toHaveText("Example straight wing");
  await expect(view.getByTestId("report-typesetting")).toHaveCount(0);
  await view.getByTestId("report-print").click();
  expect(await page.evaluate(() => (window as unknown as { printed: number }).printed)).toBe(1);
});
