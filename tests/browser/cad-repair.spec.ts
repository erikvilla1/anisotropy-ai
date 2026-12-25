import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import { dragTo } from "./drag";

// The patch repair on the CAD page (ADR-0157): the repair this browser keeps read, a change typed in the tree or asked of the assistant
// shown over the repair and made the repair's only on Apply; Send to FEA opens the repair's FEA page on the same repair, whose shape it
// reads from CAD. The shape routes (ADR-0151) answer from tests/fixtures/cad/repair.json, the API's own answers; the hand calculation
// from the engine's answer to the example.

type Fixture = { reads: { repair: unknown; shape: unknown }[]; previews: { name: string; repair: unknown; changes: unknown[]; answer: Record<string, unknown> }[] };
const FIXTURE: Fixture = JSON.parse(readFileSync("tests/fixtures/cad/repair.json", "utf8"));
const ANSWER = JSON.parse(readFileSync("tests/fixtures/repair/example-answer.json", "utf8"));
const EXTERNAL = JSON.parse(readFileSync("tests/fixtures/repair/external-answer.json", "utf8"));

/** A value as a key the fixture's repairs and changes are told apart by, whatever order its keys are in. */
const sorted = (value: unknown): unknown => (Array.isArray(value) ? value.map(sorted) : value && typeof value === "object"
  ? Object.fromEntries(Object.entries(value).sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => [k, sorted(v)])) : value);
const keyOf = (value: unknown) => JSON.stringify(sorted(value));

type Asked = { maps: unknown[]; previews: unknown[] };

async function api(page: Page): Promise<Asked> {
  const asked: Asked = { maps: [], previews: [] };
  await page.route(/\/v1\/.*/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/wake") return json({ waking: false }, 202);
    if (path === "/v1/repairs/analyze") {
      const { repair } = request.postDataJSON() as { repair: Record<string, unknown> };
      return json(repair.kind === "external" ? EXTERNAL : ANSWER);
    }
    if (path === "/v1/repairs/shape-map") {
      const { repair } = request.postDataJSON() as { repair: unknown };
      asked.maps.push(repair);
      const found = FIXTURE.reads.find((r) => keyOf(r.repair) === keyOf(repair));
      return found ? json(found.shape) : json({ detail: "no fixture for this repair" }, 500);
    }
    if (path === "/v1/repairs/shape-changes") {
      const { repair, changes } = request.postDataJSON() as { repair: unknown; changes: unknown[] };
      asked.previews.push(changes);
      const found = FIXTURE.previews.find((p) => keyOf(p.changes) === keyOf(changes) && keyOf(p.repair) === keyOf(repair));
      return found ? json(found.answer) : json({ detail: "no fixture for this change" }, 500);
    }
    return json({ detail: "not in this scenario" }, 404);
  });
  return asked;
}

test("a size typed in the repair's tree is shown over the repair, applied, and sent to FEA, whose Shape step reads it from CAD (ADR-0157)", async ({ page }) => {
  const asked = await api(page);
  await page.goto("/workspace/cad/repair");
  await expect(page.getByTestId("cad-status")).toHaveAttribute("data-state", "pass");
  await expect(page.getByTestId("cad-part-words")).toHaveText("Flush: 4 steps of 12.5 mm round a 25 mm cut, 4 plies deep; 125 mm across with the cover plies; in a 300 × 200 mm panel.");
  // a page of the workspace in layout D: the model takes the window, with no header or footer of the website over it
  await expect(page.locator(".site-header, .site-footer")).toHaveCount(0);
  await expect(page.getByTestId("cad-step-list").locator("li")).toHaveCount(4);
  await expect(page.getByTestId("cad-step-1")).toHaveText("Step 1: 50 mm from the middle, patch ply 45°; cuts laminate ply 8");
  await expect(page.getByTestId("repair-scene-scale")).toHaveText("Thickness drawn 5 times over.");
  await expect(page.getByTestId("repair-scene")).toHaveAttribute("data-ground", "light"); // plain parts on a light ground, as every model (ADR-0063 amendment 6)

  const length = page.getByTestId("cad-size-panel_length");
  await expect(length).toHaveValue("300");
  await length.fill("400");
  await length.press("Enter");
  await expect(page.getByTestId("cad-change-lines")).toHaveText("Panel length (mm): 300 → 400");
  expect(asked.previews.at(-1)).toEqual([{ action: "set", size: "panel_length", value: 400 }]); // as typed: the engine converts and checks
  await expect(page.getByTestId("cad-next-panel_length")).toHaveText("→ 400 mm");
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-preview", "shown");
  await expect(page.getByTestId("sketch-ghost-key")).toBeVisible();
  await expect(page.getByTestId("cad-send-fea")).toBeDisabled(); // FEA gets the repair as applied
  await expect(page.getByTestId("cad-send-held")).toHaveText("Apply or discard the change first.");

  await page.getByTestId("cad-apply").click();
  await expect(page.getByTestId("cad-done")).toHaveText("Applied: Panel length (mm): 300 → 400.");
  await expect(length).toHaveValue("400"); // the shape read again, of the repair as applied
  await expect(page.getByTestId("cad-send-fea")).toBeEnabled();

  await page.getByTestId("cad-send-fea").click();
  await expect(page).toHaveURL(/\/workspace\/repair\/?\?c=/);
  const shape = page.getByTestId("repair-from-cad");
  await expect(shape.locator("[data-key=panel] dd")).toHaveText("400 × 200 mm");
  await expect(shape.locator("[data-key=steps] dd")).toHaveText("4");
  await expect(page.getByTestId("repair-panel-length")).toHaveCount(0); // the shape is CAD's: no box for it in FEA
  await expect(page.getByTestId("repair-applied-load")).toBeVisible(); // the load stays FEA's
  await page.getByTestId("panel-repair-damage").locator("> summary").click(); // folded at rest, its shape on the closed line
  await shape.getByTestId("edit-in-cad").click();
  await expect(page).toHaveURL(/\/workspace\/cad\/repair\/?\?c=/);
  await expect(page.getByTestId("cad-size-panel_length")).toHaveValue("400");
});

test("the repair's CAD assistant shows two steps added over the repair and applies them on “apply”; it reads the depth of the cut and refuses a scarf", async ({ page }) => {
  const asked = await api(page);
  await page.goto("/workspace/cad/repair");
  await expect(page.getByTestId("cad-status")).toHaveAttribute("data-state", "pass");
  const box = page.getByLabel("Message the CAD assistant", { exact: true });

  await box.fill("add two steps");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply-change").last()).toContainText("Steps: 4 → 6");
  expect(asked.previews.at(-1)).toEqual([{ action: "add_steps", count: 2 }]);
  await expect(page.getByTestId("cad-steps-changed")).toBeVisible();
  await expect(page.getByTestId("cad-change-worked")).toContainText("Laminate plies cut");
  await box.fill("apply");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply").last()).toContainText("Applied: Steps: 4 → 6");
  await expect(page.getByTestId("cad-step-list").locator("li")).toHaveCount(6);

  await box.fill("how deep is the cut?");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply-values").last().locator("h4")).toHaveText(/^Depth of the cut: /);

  await box.fill("make it a scarf repair");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply-refused").last()).toContainText("A scarf isn't in the repair template yet");
});

test("a change the repair cannot be made with is shown in the chat with its reason, the next step and Ignore, never Apply (site check cad-repair-shape#23)", async ({ page }) => {
  const asked = await api(page);
  await page.goto("/workspace/cad/repair");
  await expect(page.getByTestId("cad-status")).toHaveAttribute("data-state", "pass");
  const box = page.getByLabel("Message the CAD assistant", { exact: true });
  await box.fill("use a 0.2 mm bondline");
  await box.press("Enter");
  const shown = page.getByTestId("cad-reply-change").last();
  await expect(shown.locator("h4")).toHaveText("Shown, but the repair can't be made with it");
  expect(asked.previews.at(-1)).toEqual([{ action: "set", size: "bondline", value: 0.2, unit: "mm" }]);
  await expect(shown).toContainText("must be thinner than the plies of one step");
  await expect(shown).toContainText("Say a further change that makes it fit, or Ignore it to put it away.");
  await expect(shown.getByTestId("cad-chat-apply")).toHaveCount(0);
  await shown.getByTestId("cad-chat-ignore").click();
  await expect(shown.getByTestId("cad-chat-ignore")).toHaveCount(0); // the chip goes with the change it put away
  await expect(page.getByTestId("cad-change")).toHaveCount(0);
});

test("a bondline the check refuses is shown but cannot be applied; the other kind is a patch on top whose outline can be a strip, and put back loses nothing (ADR-0157)", async ({ page }) => {
  const asked = await api(page);
  await page.goto("/workspace/cad/repair");
  await expect(page.getByTestId("cad-status")).toHaveAttribute("data-state", "pass");
  const bondline = page.getByTestId("cad-size-bondline");
  await bondline.fill("0.2 mm");
  await bondline.press("Enter");
  await expect(page.getByTestId("cad-change")).toHaveAttribute("data-state", "refused"); // the answer shown, so the change was asked
  expect(asked.previews.at(-1)).toEqual([{ action: "set", size: "bondline", value: 0.2, unit: "mm" }]);
  await expect(page.getByTestId("cad-change-judged")).toHaveText(/^The repair cannot be made yet: The bondline \(0\.2 mm\) must be thinner than the plies of one step/);
  await expect(page.getByTestId("cad-apply")).toBeDisabled();
  await expect(page.getByTestId("cad-repair-kind")).toBeDisabled(); // the kind waits for the change shown
  await page.getByTestId("cad-discard").click();
  await expect(page.getByTestId("cad-done")).toHaveText("Put away; nothing changed.");

  await page.getByTestId("cad-repair-kind").selectOption("external");
  await expect(page.getByTestId("cad-part-words")).toContainText("On top: 4 steps of 12.5 mm over a 25 mm hole");
  await expect(page.getByTestId("cad-size-patch_overlap")).toBeVisible();
  await expect(page.getByTestId("cad-cover")).toHaveCount(0); // a patch on top has no cover plies
  await page.getByTestId("cad-repair-kind").selectOption("flush"); // and put back, the cover plies it had come back
  await expect(page.getByTestId("cad-cover")).toHaveAttribute("data-on", "true");
  await expect(page.getByTestId("cad-part-words")).toContainText("125 mm across with the cover plies");
  await page.getByTestId("cad-repair-kind").selectOption("external");
  await expect(page.getByTestId("cad-size-patch_overlap")).toBeVisible();
  await page.getByTestId("cad-outline-toggle").click();
  await expect(page.getByTestId("cad-change-lines")).toHaveText("Patch outline: round → strip across the panel's width");
  expect(asked.previews.at(-1)).toEqual([{ action: "feature", feature: "strip", on: true }]);
  await expect(page.getByTestId("cad-apply")).toBeEnabled();
});

test("the panel's end is dragged out and the cut's edge stepped by the keyboard: nothing sent while a dot moves, one typed change when it is let go (ADR-0155 amendment 1)", async ({ page }) => {
  const asked = await api(page);
  await page.goto("/workspace/cad/repair");
  await expect(page.getByTestId("cad-status")).toHaveAttribute("data-state", "pass");
  await expect(page.getByTestId("cad-handles-hint")).toHaveText("Drag a dot to change a size, drag beside it to turn");
  const length = page.getByTestId("cad-handle-panel_length");
  await expect(length).toHaveAttribute("aria-valuenow", "300");
  await expect(page.getByTestId("cad-handle-step_length")).toHaveAttribute("aria-valuenow", "12.5");
  await expect(page.getByTestId("cad-handle-cover_overlap")).toHaveAttribute("aria-valuenow", "12.5");

  // the panel's end, out along the load: its middle stays, so the end moves half the length. The load's direction on the screen is from
  // the cut's dot to the end's, 137.5 mm apart on the middle line
  await expect(length).toBeVisible();
  await length.hover();
  const centre = async (id: string) => { const b = (await page.getByTestId(id).boundingBox())!; return [b.x + b.width / 2, b.y + b.height / 2]; };
  const [xd, yd] = await centre("cad-handle-damage");
  const [x, y] = (await centre("cad-handle-panel_length")).map(Math.round);
  const mm = [(x - xd) / 137.5, (y - yd) / 137.5];
  const sent = asked.previews.length;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-dragging", "panel_length");
  expect(await dragTo(page, length, [x, y], [mm[0] / 2, mm[1] / 2], 400)).toBe(400); // the end moves half what the length does
  await expect(page.getByTestId("cad-handle-value")).toHaveText("Panel length 400 mm");
  expect(asked.previews.length).toBe(sent);
  await page.mouse.up();
  await expect(page.getByTestId("cad-change-lines")).toHaveText("Panel length (mm): 300 → 400");
  expect(asked.previews.slice(sent)).toEqual([[{ action: "set", size: "panel_length", value: 400 }]]);
  await page.getByTestId("cad-discard").click();

  // the cut's edge by the keyboard: ten steps of half a millimetre on its diameter, then Enter
  const damage = page.getByTestId("cad-handle-damage");
  await damage.focus();
  await damage.press("Shift+ArrowRight");
  await expect(page.getByTestId("cad-handle-value")).toHaveText("Deepest cut, diameter 30 mm");
  await damage.press("Enter");
  await expect(page.getByTestId("cad-change-lines")).toHaveText("Deepest cut, diameter (mm): 25 → 30");
  expect(asked.previews.at(-1)).toEqual([{ action: "set", size: "damage", value: 30 }]);
  await expect(page.getByTestId("cad-apply")).toBeEnabled();
});

test("the step length's slider shows each length over the repair, worked by hand, in the place of the last, and back where it was leaves no change (ADR-0157 amendment)", async ({ page }) => {
  const asked = await api(page);
  await page.goto("/workspace/cad/repair");
  const slider = page.getByTestId("cad-step-slider"), said = page.getByTestId("cad-step-slider-said"), change = page.getByTestId("cad-change-lines");
  await expect(said).toHaveText("12.5 mm");
  await expect(page.getByTestId("cad-part-summary")).toBeVisible();
  await slider.fill("16");
  await expect(said).toHaveText("16 mm"); // before the change is worked out
  await expect(change).toHaveText("Step length (mm): 12.5 → 16");
  await expect(page.getByTestId("cad-part-summary")).toContainText("Largest shear, by hand"); // the change is worked by hand before it is applied
  await slider.fill("18.5");
  await expect(change).toHaveText("Step length (mm): 12.5 → 18.5");
  expect(asked.previews.at(-1)).toEqual([{ action: "set", size: "step_length", value: 18.5 }]);
  await slider.fill("12.5");
  await expect(page.getByTestId("cad-change")).toHaveCount(0);
  await slider.fill("16");
  await page.getByTestId("cad-apply").click();
  await expect(page.getByTestId("cad-done")).toHaveText("Applied: Step length (mm): 12.5 → 16.");
  await expect(said).toHaveText("16 mm");
});
