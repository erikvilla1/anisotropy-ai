import { test, expect, type Page } from "@playwright/test";
import { readFileSync, writeFileSync } from "node:fs";

// An own ply changed in words, its old strengths left out as "not known" (ADR-0144 amendment 45), through the real API, our engine,
// CalculiX and the package. Only the model's reading of the first message is played. STUDIO_LIVE=1, this machine only.
test.skip(!process.env.STUDIO_LIVE, "set STUDIO_LIVE=1 for the API on this machine");

const API = "http://127.0.0.1:8000";
const WORDINGS = JSON.parse(readFileSync("tests/fixtures/setup-tools/ply-wordings.json", "utf8")) as (string | null)[][];
const STRENGTHS = { own_F1t: "2501", own_F1c: "1700", own_F2t: "64", own_F2c: "286", own_F6: "92" };
const OWN_PLY = { own_name: "PREPREG-01", own_E1: "165000", own_E2: "9000", own_G12: "5000", own_nu12: "0.3", ...STRENGTHS };
/** The laminate's modulus along the pull in GPa, by plain laminate theory worked apart from the product, for the E1 each wording states. */
const THEORY = { 6: "22.07", 9: "83.77", 10: "27.07" };

async function say(page: Page, words: string) {
  const box = page.getByLabel("Message the coupon assistant", { exact: true });
  await box.fill(words);
  await box.press("Enter");
}

// the strengths are kept first: the same coupon, run again without them, must not take them from its earlier run
for (const [n, answer] of [[6, "the same"], [6, "not known"], [9, "not known"], [10, "not known"]] as const) {
  test(`wording ${n}, answered "${answer}", solved for real`, async ({ page }) => {
    test.setTimeout(280_000);
    const [ask, key, written, unit, quote, , value] = WORDINGS[n - 1] as string[];
    const name = `${n}-${answer.replace(" ", "-")}`, shot = process.env.SHOT;
    const sent: Record<string, unknown>[] = [], files: Record<string, string> = {};
    page.on("request", (r) => { if (r.method() === "POST" && /coupon-jobs|solve/.test(r.url())) sent.push({ url: r.url(), body: r.postDataJSON() }); });
    page.on("response", async (r) => {
      if (/\/v1\/coupon-jobs\//.test(r.url()) && /json|text/.test(r.headers()["content-type"] ?? "")) files[r.url().split("/v1/")[1]] = await r.text().catch(() => "");
    });
    await page.route(`${API}/v1/workspace/assistant`, (route) => route.fulfill({ json: { proposes: true, provider: "anthropic", model: "claude-stand-in" } }));
    await page.route(`${API}/v1/workspace/proposals`, (route) => {
      const said = String((route.request().postDataJSON() as Record<string, unknown>).message);
      return route.fulfill({ json: { run_id: "run-1", writer: "anthropic", model: "claude-stand-in", conditions: [], reason: null, dropped: [], question: null, supports: [], loads: [], unread: [],
        proposals: said === ask ? [{ key, label: key, value, unit: "MPa", written_value: written, written_unit: unit, quote }] : [] } });
    });
    const at = "2026-12-01T00:00:00.000Z";
    const form = { units: "mm-MPa", input: "tension", ply_1: "45", ply_2: "0", ply_3: "-45", ply_4: "90", symmetric: "yes", ply_thickness: "0.18", ...OWN_PLY };
    await page.addInitScript((list) => window.localStorage.setItem("anisotropy.projects.v1", list),
      JSON.stringify([{ id: "local-own-ply", kind: "fea", name: "Own ply", form, plate: { supports: [], loads: [], regions: [] }, specimens: [], analysis: "coupon", created: at, updated: at }]));
    await page.goto("/workspace/fea?for=coupon");
    await say(page, ask);
    await expect(page.getByTestId("chat-ply-strengths")).toBeVisible({ timeout: 60_000 });
    await say(page, answer);
    await expect(page.getByTestId("chat-ply-settled")).toBeVisible();
    for (const [row, was] of Object.entries(STRENGTHS)) await expect(page.locator(`#studio-${row}`)).toHaveValue(answer === "the same" ? was : "");
    await expect(page.locator(`#studio-${key}`)).toHaveValue(value);
    await expect(page.getByTestId("results")).toBeVisible({ timeout: 60_000 }); // the preview, our engine alone
    if (shot) await page.screenshot({ path: `${shot}/${name}-preview.png` });
    await page.getByTestId("build-button").click(); // the run: our engine, CalculiX and the package
    await expect(page.getByTestId("job-progress")).toBeVisible({ timeout: 60_000 });
    await expect(page.getByTestId("job-progress")).toHaveAttribute("data-state", "done", { timeout: 150_000 });
    if (shot) await page.screenshot({ path: `${shot}/${name}-solved.png` });
    const before = await page.locator("body").innerText();
    const asked = ["What is the failure load?", "Which ply fails first?", "Does it fail at 20 kN?"];
    for (const [i, words] of asked.entries()) {
      await say(page, words);
      await page.waitForTimeout(2500);
      if (shot) await page.screenshot({ path: `${shot}/${name}-asked-${i + 1}.png` });
    }
    await say(page, "What is the modulus?"); // the stiffness is still answered
    await expect(page.locator('[data-testid="chat-summary"][data-quantity="modulus"]')).toContainText(THEORY[n]);
    if (shot) await page.screenshot({ path: `${shot}/${name}-asked-modulus.png` });
    if (shot) writeFileSync(`${shot}/${name}.json`, JSON.stringify({ sent, files, page: before, after: await page.locator("body").innerText() }, null, 1));
    const run = sent.filter((s) => /\/coupon-jobs(\/live)?$/.test(String(s.url))).map((s) => JSON.stringify(s.body)).join("\n");
    expect(run).toContain(value);
    if (answer === "the same") return expect(page.getByTestId("chat-failure")).toHaveCount(asked.length);
    for (const was of Object.keys(STRENGTHS)) expect(run).not.toMatch(new RegExp(`"${was}":\\s*"?[0-9]`));
    await expect(page.getByTestId("chat-failure")).toHaveCount(0);
    await expect(page.getByTestId("chat-failure-none")).toHaveCount(asked.length);
    await expect(page.getByTestId("chat-failure-none").last()).toContainText("This result cannot say whether a ply fails, or at what load: it was solved without ply strengths");
  });
}
