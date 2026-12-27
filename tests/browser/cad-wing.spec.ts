import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import { dragTo } from "./drag";

// The wing on the CAD page (ADR-0156): the example wing's shape read, a change typed in the tree or asked of the assistant shown over the
// wing and kept only on Apply, as a version of the same wing project FEA's wing page opens. The shape routes (ADR-0150) answer from the
// MCP server's fixture of the API's own answers for the example wing; the hand calculation from the engine's answer to it.

type Preview = { name: string; changes: unknown[]; answer: { ok: boolean; wing: { geometry: unknown }; shape: Record<string, unknown>; judged: unknown } };
const FIXTURE: { read: Record<string, unknown>; previews: Preview[] } = JSON.parse(readFileSync("mcp-server/tests/fixtures/wing-shape.json", "utf8"));
const ANSWER = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf8"));

/** A value as the fixture writes it: the page sends numbers as typed text and its wing's own unit, the fixture numbers without it. */
const plain = (changes: unknown) => JSON.stringify(changes, (key, value) => (key === "unit" && value === "m" ? undefined
  : typeof value === "string" && /^-?(?:\d+(?:\.\d+)?|\.\d+)$/.test(value) ? Number(value) : value));
/** A geometry as a key the fixture's wings are told apart by, whatever order its keys are in. */
const sorted = (value: unknown): unknown => (Array.isArray(value) ? value.map(sorted) : value && typeof value === "object"
  ? Object.fromEntries(Object.entries(value).sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => [k, sorted(v)])) : value);
const keyOf = (geometry: unknown) => JSON.stringify(sorted(geometry));

type Asked = { maps: unknown[]; previews: unknown[] };

async function api(page: Page): Promise<Asked> {
  const asked: Asked = { maps: [], previews: [] };
  const example = keyOf((ANSWER.wing as { geometry: unknown }).geometry);
  await page.route(/\/v1\/.*/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/wake") return json({ waking: false }, 202);
    if (path === "/v1/wings/analyze") return json(ANSWER);
    if (path === "/v1/wings/shape-map") {
      const { wing } = request.postDataJSON() as { wing: { geometry: unknown } };
      asked.maps.push(wing.geometry);
      const key = keyOf(wing.geometry);
      if (key === example) return json(FIXTURE.read);
      const after = FIXTURE.previews.find((p) => p.answer.ok && keyOf(p.answer.wing.geometry) === key);
      return after ? json({ ...after.answer.shape, judged: after.answer.judged }) : json({ detail: "no fixture for this wing" }, 500);
    }
    if (path === "/v1/wings/shape-changes") {
      const { changes } = request.postDataJSON() as { changes: unknown[] };
      asked.previews.push(changes);
      const found = FIXTURE.previews.find((p) => plain(p.changes) === plain(changes));
      return found ? json(found.answer) : json({ detail: "no fixture for this change" }, 500);
    }
    return json({ detail: "not in this scenario" }, 404);
  });
  return asked;
}

test("a change typed in the wing's tree is shown over the wing, applied as a version, and sent to FEA, whose Geometry reads it from CAD (ADR-0156)", async ({ page }) => {
  const asked = await api(page);
  // a wing this browser kept (the example, brought over as a project of its own), so its versions are kept from the first change
  await page.addInitScript((wing) => {
    if (!localStorage.getItem("anisotropy.projects.v1")) localStorage.setItem("anisotropy.wing.v1", JSON.stringify(wing));
  }, ANSWER.wing);
  await page.goto("/workspace/cad/wing");
  await expect(page.getByTestId("cad-part-words")).toHaveText("2 m half span, 0.45 m chord, NACA 2412, spars at 25 % and 65 % of the chord, 5 ribs.");
  await expect(page.getByTestId("cad-status")).toHaveAttribute("data-state", "pass");
  // a page of the workspace in layout D: the model takes the window, with no header or footer of the website over it
  await expect(page.locator(".site-header, .site-footer")).toHaveCount(0);
  await expect(page.getByTestId("cad-ribs").locator("[data-testid^=cad-rib-][data-where]")).toHaveCount(5);
  await expect(page.getByTestId("cad-size-front_spar")).toHaveValue("25");

  const chord = page.getByTestId("cad-size-chord");
  await chord.fill("500 mm");
  await chord.press("Enter");
  await expect(page.getByTestId("cad-change-lines")).toHaveText("Chord (m): 0.45 → 0.5 (500 mm)");
  expect(asked.previews.at(-1)).toEqual([{ action: "set", size: "chord", value: "500", unit: "mm" }]); // as typed: the API works out 0.5 m
  await expect(page.getByTestId("cad-next-chord")).toContainText("→ 0.5 m");
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-preview", "shown");
  await expect(page.getByTestId("cad-change-summary")).toContainText("Lowest margin");
  await expect(page.getByTestId("cad-send-fea")).toBeDisabled(); // FEA gets the wing as applied
  await expect(page.getByTestId("cad-send-held")).toHaveText("Apply or discard the change first.");

  await page.getByTestId("cad-apply").click();
  await expect(page.getByTestId("cad-done")).toHaveText("Applied: Chord (m): 0.45 → 0.5 (500 mm).");
  await expect(chord).toHaveValue("0.5"); // the shape read again, of the wing as applied
  await expect(page.getByTestId("cad-send-fea")).toBeEnabled();
  await page.getByTestId("panel-wing-history").locator("summary").click();
  await expect(page.getByTestId("wing-version-2")).toContainText("Shape changed in CAD");
  await expect(page.getByTestId("wing-version-2")).toContainText("Chord");

  await page.getByTestId("cad-send-fea").click();
  await expect(page).toHaveURL(/\/workspace\/wing\/?$/);
  const geometry = page.getByTestId("wing-geometry-from-cad");
  await expect(geometry.locator("[data-key=chord] dd")).toHaveText("0.5 m");
  await expect(geometry.locator("[data-key=airfoil] dd")).toHaveText("NACA 2412");
  await expect(page.getByLabel("Chord", { exact: true })).toHaveCount(0); // the shape is CAD's: no box for it in FEA
  await page.getByTestId("panel-wing-geometry").locator("> summary").click(); // folded at rest, its size on the closed line
  await geometry.getByTestId("edit-in-cad").click();
  await expect(page).toHaveURL(/\/workspace\/cad\/wing\/?$/);
  await expect(page.getByTestId("cad-size-chord")).toHaveValue("0.5");
});

test("the wing's CAD assistant shows a rib added over the wing and applies it on “apply”; a rib the API refuses and a sweep are said plainly", async ({ page }) => {
  const asked = await api(page);
  await page.goto("/workspace/cad/wing");
  await expect(page.getByTestId("cad-status")).toHaveAttribute("data-state", "pass");
  const box = page.getByLabel("Message the CAD assistant", { exact: true });

  await box.fill("add a rib at 0.8 m");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply-change").last()).toContainText("Rib added at 0.8 m (40 % of the half span): it is rib 3 of 6 from the root");
  expect(asked.previews.at(-1)).toEqual([{ action: "add_rib", at: "0.8", unit: "m" }]);
  await expect(page.getByTestId("cad-ribs-changed")).toBeVisible();
  await box.fill("apply");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply").last()).toContainText("Applied: Rib added at 0.8 m");
  await expect(page.getByTestId("cad-ribs").locator("[data-testid^=cad-rib-][data-where]")).toHaveCount(6);

  await box.fill("where are the ribs?");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply-values").last()).toContainText("6 ribs, placed one by one");

  await box.fill("add some sweep");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply-refused").last()).toContainText("Sweep isn't part of the wing template yet");
});

test("“send it to FEA and check its margins” opens the wing in FEA, whose assistant is asked the question once the wing's answer is in (ADR-0163)", async ({ page }) => {
  await api(page);
  await page.addInitScript((wing) => {
    if (!localStorage.getItem("anisotropy.projects.v1")) localStorage.setItem("anisotropy.wing.v1", JSON.stringify(wing));
  }, ANSWER.wing);
  await page.goto("/workspace/cad/wing");
  await expect(page.getByTestId("cad-status")).toHaveAttribute("data-state", "pass");
  const box = page.getByLabel("Message the CAD assistant", { exact: true });
  await box.fill("send it to FEA and check its margins");
  await box.press("Enter");
  await expect(page).toHaveURL(/\/workspace\/wing\/?$/);
  // before, a message with no number in it was not carried: FEA opened and the question was lost (found live, 2026-12-03)
  const chat = page.getByTestId("wing-chat");
  await expect(chat.locator(".chat-user")).toHaveText(["send it to FEA and check its margins", "check its margins"]); // the CAD page's talk goes on (ADR-0235), then what it asks besides going there
  await expect(chat.getByTestId("wing-chat-answer").last().getByTestId("wing-chat-heading")).toHaveText("Yes: passes the 34 cases run, at a factor of 1.5");
});

test("a change the check refuses is shown but cannot be applied, and a rib moved by typing its place is sent as typed (ADR-0156)", async ({ page }) => {
  const asked = await api(page);
  await page.goto("/workspace/cad/wing");
  await expect(page.getByTestId("cad-status")).toHaveAttribute("data-state", "pass");
  const rear = page.getByTestId("cad-size-rear_spar");
  await rear.fill("95");
  await rear.press("Enter");
  await expect(page.getByTestId("cad-change")).toHaveAttribute("data-state", "refused");
  expect(asked.previews.at(-1)).toEqual([{ action: "set", size: "rear_spar", value: "95", unit: "%" }]); // a share typed in %
  await expect(page.getByTestId("cad-change-judged")).toHaveAttribute("data-state", "fail");
  await expect(page.getByTestId("cad-apply")).toBeDisabled();
  await page.getByTestId("cad-discard").click();
  await expect(page.getByTestId("cad-done")).toHaveText("Put away; nothing changed.");

  const third = page.getByTestId("cad-rib-at-3");
  await third.fill("0.8");
  await third.press("Enter");
  await expect(page.getByTestId("cad-change-lines")).toHaveText(/^Rib 3 moved from 1 m \(50 % of the half span\) to 0\.8 m/);
  expect(asked.previews.at(-1)).toEqual([{ action: "move_rib", rib: 3, at: "0.8" }]);
  await expect(page.getByTestId("cad-rib-remove-1")).toHaveCount(0); // the root's rib stays
});

test("a rib is dragged along the half span: drawn where its dot is while it moves, sent once as the rib moved when let go; a key steps a spar (ADR-0155 amendment 1)", async ({ page }) => {
  const asked = await api(page);
  await page.goto("/workspace/cad/wing");
  await expect(page.getByTestId("cad-status")).toHaveAttribute("data-state", "pass");
  await expect(page.getByTestId("cad-handles-hint")).toHaveText("Drag a dot to change a size, a spar or a rib");
  const rib = page.getByTestId("cad-handle-rib-3");
  await expect(rib).toHaveAttribute("aria-valuenow", "1");
  await expect(page.getByTestId("cad-handle-front_spar")).toHaveAttribute("aria-valuenow", "25");
  await expect(page.getByTestId("cad-handle-rib-1")).toHaveCount(0); // the root's rib and the tip's stay where they are
  await expect(page.getByTestId("cad-handle-rib-5")).toHaveCount(0);

  // the span's direction on the screen, from the dots of the ribs either side of rib 3, a metre apart
  await expect(rib).toBeVisible();
  await rib.hover();
  const centre = async (id: string) => { const b = (await page.getByTestId(id).boundingBox())!; return [b.x + b.width / 2, b.y + b.height / 2]; };
  const [x2, y2] = await centre("cad-handle-rib-2"), [x4, y4] = await centre("cad-handle-rib-4");
  const metre = [x4 - x2, y4 - y2];
  const [x, y] = (await centre("cad-handle-rib-3")).map(Math.round);
  const sent = asked.previews.length;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-dragging", "rib-3");
  expect(await dragTo(page, rib, [x, y], metre, 0.8)).toBe(0.8);
  await expect(page.getByTestId("cad-handle-value")).toHaveText("Rib 3 0.8 m");
  expect(asked.previews.length).toBe(sent); // nothing is sent while the dot moves
  await page.mouse.up();
  await expect(page.getByTestId("cad-change-lines")).toHaveText(/^Rib 3 moved from 1 m \(50 % of the half span\) to 0\.8 m/);
  expect(asked.previews.slice(sent)).toEqual([[{ action: "move_rib", rib: 3, at: "0.8", unit: "m" }]]); // one typed change, on release
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-dragging", "none");
  await page.getByTestId("cad-discard").click();
  await expect(rib).toHaveAttribute("aria-valuenow", "1");

  // a spar by the keyboard: thirty steps of 1 % aft, then Enter; the check refuses a rear spar at 95 %
  const rear = page.getByTestId("cad-handle-rear_spar");
  await rear.focus();
  for (let i = 0; i < 3; i++) await rear.press("Shift+ArrowRight");
  await expect(page.getByTestId("cad-handle-value")).toHaveText("Rear spar 95 %");
  await rear.press("Enter");
  await expect(page.getByTestId("cad-change")).toHaveAttribute("data-state", "refused");
  expect(asked.previews.at(-1)).toEqual([{ action: "set", size: "rear_spar", value: "95", unit: "%" }]);
  await page.getByTestId("cad-discard").click();

  // Escape puts a dot back, and nothing is sent
  const front = page.getByTestId("cad-handle-front_spar");
  await front.focus();
  await front.press("Shift+ArrowRight");
  await expect(page.getByTestId("cad-handle-value")).toHaveText("Front spar 35 %");
  await front.press("Escape");
  await expect(front).toHaveAttribute("aria-valuenow", "25");
  expect(asked.previews.length).toBe(sent + 2);
});
