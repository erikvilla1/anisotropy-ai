import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";

// The CAD page (ADR-0149): a part started from a template, its sizes changed in the tree or by asking, each change shown over the part and
// kept only on Apply, on the same project FEA opens. The shape routes (ADR-0148) answer from tests/fixtures/cad, the API's own answers for
// four setups written by scripts/make-cad-fixtures.py; the project store is played here, keeping what the page sends.

type Preview = { ok: boolean; done: string[]; refused: unknown[]; rows: { action: string; key: string; value: string }[]; shape: Record<string, unknown>; judged: unknown };
type Fixture = { setup: { form: Record<string, string> }; read: Record<string, unknown>; previews: { changes: unknown[]; preview: Preview }[] };
const FIXTURES: Fixture[] = ["coupon", "coupon-blank", "plate", "coupon-tabs"].map((name) => JSON.parse(readFileSync(`tests/fixtures/cad/${name}.json`, "utf8")));
const [, BLANK, PLATE, TABS] = FIXTURES;

/** A setup as the fixtures tell setups apart: plate or not, the material and the sizes. */
const KEYS = ["library", "length", "width", "tab_length", "hole_diameter", "tab_thickness", "tab_bevel"];
const setupKey = (form: Record<string, unknown>) => JSON.stringify([form.test === "plate", ...KEYS.map((k) => String(form[k] ?? "").trim())]);
const rowsOf = (preview: Preview) => Object.fromEntries(preview.rows.filter((r) => r.action === "row").map((r) => [r.key, r.value]));

/** The shape the API read for this setup: a fixture's setup, or one of its previews applied. */
function shapeOf(form: Record<string, unknown>): unknown {
  for (const f of FIXTURES) {
    if (setupKey(f.setup.form) === setupKey(form)) return f.read;
    for (const p of f.previews) if (p.preview.ok && setupKey({ ...f.setup.form, ...rowsOf(p.preview) }) === setupKey(form)) return { ...p.preview.shape, judged: p.preview.judged };
  }
  return null;
}
const previewOf = (form: Record<string, unknown>, changes: unknown): Preview | null =>
  FIXTURES.find((f) => setupKey(f.setup.form) === setupKey(form))?.previews.find((p) => JSON.stringify(p.changes) === JSON.stringify(changes))?.preview ?? null;

const DIGEST = "d".repeat(64);
type Asked = { shape: unknown[]; previews: unknown[]; applied: unknown[] };

/** The API the CAD page talks to: what is offered, the shape routes from the fixtures, and a project store. `keeps` false: the store keeps
 * projects but has no shape route for them, as an older API, so Apply sets the rows in this browser. */
async function api(page: Page, offered: { all: boolean; plates: boolean }, keeps = true): Promise<{ asked: Asked; store: Record<string, Record<string, unknown>> }> {
  const asked: Asked = { shape: [], previews: [], applied: [] };
  const store: Record<string, Record<string, unknown>> = {};
  const versions: Record<string, Record<string, unknown>[]> = {};
  await page.route(/\/v1\/.*/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/coupon-tests") return json({ all: offered.all, plates: offered.plates });
    if (path === "/v1/wake") return json({});
    if (path === "/v1/workspace/shape") {
      const { content } = request.postDataJSON() as { content: { form: Record<string, unknown> } };
      asked.shape.push(content.form);
      const shape = shapeOf(content.form);
      return shape ? json(shape) : json({ detail: "no fixture for this setup" }, 500);
    }
    if (path === "/v1/workspace/shape-changes") {
      const { content, changes } = request.postDataJSON() as { content: { form: Record<string, unknown> }; changes: unknown[] };
      asked.previews.push(changes);
      const preview = previewOf(content.form, changes);
      return preview ? json({ ...preview, digest: DIGEST }) : json({ detail: "no fixture for this change" }, 500);
    }
    if (path === "/v1/projects" && request.method() === "GET") return json(Object.values(store));
    const one = /^\/v1\/projects\/([^/]+)$/.exec(path);
    if (one && request.method() === "PUT") {
      const now = new Date().toISOString(), kept = store[one[1]];
      store[one[1]] = { ...(kept ?? { id: one[1], actor: "studio", user_email: null, form_version: "0.9", units: "mm-MPa", designation: null, last_check_run_id: null, created_at: now, jobs: [] }),
        ...(request.postDataJSON() as object), updated_at: now };
      return json(store[one[1]], kept ? 200 : 201);
    }
    if (one && request.method() === "GET") return store[one[1]] ? json(store[one[1]]) : json({ detail: "No project of yours" }, 404);
    const many = /^\/v1\/projects\/([^/]+)\/versions$/.exec(path);
    if (many && request.method() === "GET") return json(versions[many[1]] ?? []);
    if (many && request.method() === "POST") {
      const list = (versions[many[1]] ??= []);
      const made = { ...(request.postDataJSON() as object), n: list.length + 1, at: new Date().toISOString(), run: null };
      list.push(made);
      return json(made, 201);
    }
    const changing = /^\/v1\/projects\/([^/]+)\/shape-changes$/.exec(path);
    if (changing && keeps && store[changing[1]]) {
      const body = request.postDataJSON() as { changes: unknown[]; apply?: boolean; base?: string; by?: string; why?: string };
      const project = store[changing[1]];
      const form = (project.content as { form: Record<string, string> }).form;
      const preview = previewOf(form, body.changes);
      if (!preview) return json({ detail: "no fixture for this change" }, 500);
      if (!body.apply) return json({ ok: preview.ok, done: preview.done, refused: preview.refused, digest: DIGEST });
      if (body.base !== DIGEST) return json({ detail: "The project changed since this preview" }, 409);
      asked.applied.push({ changes: body.changes, by: body.by, why: body.why });
      store[changing[1]] = { ...project, content: { ...(project.content as object), form: { ...form, ...rowsOf(preview) } }, updated_at: new Date().toISOString() };
      return json({ ok: true, done: preview.done, refused: [], digest: DIGEST, project: store[changing[1]] });
    }
    return json({ detail: "Not Found" }, 404);
  });
  return { asked, store };
}

/** A project kept in this browser before the page opens, set up as a fixture's setup. */
async function keptProject(page: Page, name: string, form: Record<string, string>) {
  await page.addInitScript(([title, rows]) => {
    if (window.sessionStorage.getItem("seeded")) return; // once: a reload keeps what the page wrote since
    window.sessionStorage.setItem("seeded", "yes");
    const now = new Date().toISOString();
    window.localStorage.setItem("anisotropy.projects.v1", JSON.stringify([{ id: "local-cad-1", kind: "fea", name: title, form: { units: "mm-MPa", ...rows },
      plate: { supports: [], loads: [], regions: [] }, specimens: [], analysis: "coupon", created: now, updated: now }]));
  }, [name, form] as const);
}

test("a customer starts a coupon, gives it the standard's sizes by asking, sees them over the part, applies them, sends it to FEA, and goes back to it from there (ADR-0149, ADR-0154)", async ({ page }) => {
  const { asked, store } = await api(page, { all: false, plates: false });
  await page.goto("/workspace/cad");
  const cards = page.getByTestId("cad-template-cards");
  await expect(cards.locator("[data-template]")).toHaveCount(1); // a coupon only: a plate is not offered to a customer
  const box = page.getByLabel("Message the CAD assistant", { exact: true });
  await box.fill("make it 20% longer");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply-unread").last()).toContainText("No part started yet");

  await box.fill("a coupon");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply-action").last()).toContainText("Started a coupon");
  await expect(page.getByTestId("cad-status")).toHaveAttribute("data-state", "fail"); // no sizes yet: the check says what it needs
  await expect(page.getByTestId("cad-send-fea")).toBeDisabled(); // a part the check refuses is not sent to FEA (ADR-0154)
  await expect(page.getByTestId("cad-send-fea")).toHaveAttribute("title", /^The part can't go to FEA yet\. Length \(mm\): required/);
  await expect(page.getByTestId("cad-empty")).toContainText("No length and width yet");
  await expect(page.getByTestId("cad-empty-classes").getByRole("button")).toHaveCount(3); // the standard's own sizes, one press each
  expect((asked.shape.at(-1) as Record<string, string>).test).toBe("unnotched tension"); // the coupon the template names

  await box.fill("length 250, width 15, tab length 56");
  await box.press("Enter");
  const shown = page.getByTestId("cad-reply-change").last();
  await expect(shown.getByTestId("cad-reply-lines").locator("li")).toHaveText(["Length (mm): blank → 250", "Width (mm): blank → 15", "Tab length (mm): blank → 56"]);
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-preview", "shown"); // drawn over the part: here, a part where there was none
  await expect(page.getByTestId("cad-change-judged")).toHaveAttribute("data-state", "incomplete");
  await expect(page.getByTestId("cad-next-length")).toHaveText("→ 250 mm");
  await expect(page.getByTestId("cad-size-length")).toHaveValue(""); // nothing changes until Apply
  // FEA gets the part as applied: Send to FEA waits, and the assistant asks for the change to be applied or put away first (ADR-0154)
  await expect(page.getByTestId("cad-send-fea")).toBeDisabled();
  await expect(page.getByTestId("cad-send-held")).toHaveText("Apply or discard the change first.");
  await box.fill("send it to FEA");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply-ask").last().locator("h4")).toHaveText("Apply the change shown first");
  await expect(page).toHaveURL(/\/workspace\/cad\/?$/, { timeout: 15_000 });
  await expect.poll(() => Object.keys(store).length).toBe(1); // the project is kept on the service as it was, without the change
  expect(JSON.stringify(Object.values(store)[0].content)).not.toContain("250");

  await shown.getByTestId("cad-chat-apply").click();
  await expect(page.getByTestId("cad-done")).toContainText("Applied");
  await expect(page.getByTestId("cad-size-length")).toHaveValue("250");
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-preview", "none");
  await expect(page.getByTestId("cad-part-words")).toHaveText("15 × 250 mm, 56 mm held by each grip.");
  await expect(shown.getByTestId("cad-chat-apply")).toHaveCount(0); // the chips go with the change they applied
  expect(asked.applied).toEqual([{ changes: BLANK.previews[0].changes, by: "assistant", why: "length 250, width 15, tab length 56" }]);
  const kept = Object.values(store)[0].content as { form: Record<string, string> };
  expect([kept.form.length, kept.form.width, kept.form.tab_length]).toEqual(["250", "15", "56"]);

  await box.fill("can it be made?");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply-yes-no").last().locator("h4")).toHaveText("Yes, the sizes are fine");

  await expect(page.getByTestId("cad-send-fea")).toBeEnabled();
  await expect(page.getByTestId("cad-send-held")).toHaveCount(0);
  await page.getByTestId("cad-send-fea").click();
  await expect(page).toHaveURL(/\/workspace\/fea\/?$/, { timeout: 15_000 }); // another page: its first visit is fetched
  const open = await page.evaluate(() => JSON.parse(window.localStorage.getItem("anisotropy.projects.v1") ?? "[]")[0]);
  expect([open.analysis, open.form.length, open.form.width]).toEqual(["coupon", "250", "15"]); // the same project, the part as applied

  // FEA's Geometry tab is the part CAD sent, read only, and Edit in CAD goes back to the same part (ADR-0154)
  const geometry = page.getByTestId("panel-geometry");
  await expect(geometry.locator(".ws-panel-note")).toHaveText("250 × 15 mm, 56 mm tabs");
  await geometry.evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
  const sent = geometry.getByTestId("geometry-from-cad");
  await expect(sent.locator("dt")).toHaveText(["Length", "Width", "Tab length"]);
  await expect(sent.locator("dd")).toHaveText(["250 mm", "15 mm", "56 mm"]);
  await expect(geometry.locator("input")).toHaveCount(0); // no size is changed here
  await expect(sent.getByTestId("from-cad-zones")).toContainText("one zone, the laminate");
  await sent.getByTestId("edit-in-cad").click();
  await expect(page).toHaveURL(/\/workspace\/cad\/?$/, { timeout: 15_000 });
  await expect(page.getByTestId("cad-size-length")).toHaveValue("250");
  await expect(page.getByTestId("cad-size-width")).toHaveValue("15");
  expect(Object.keys(store)).toHaveLength(1); // one project throughout
});

test("FEA's Geometry tab leaves a coupon's sizes to the standard until checked, and its assistant opens CAD on the same coupon with the message (ADR-0154)", async ({ page }) => {
  const { asked } = await api(page, { all: false, plates: true });
  await keptProject(page, "Coupon from FEA", FIXTURES[0].setup.form);
  await page.goto("/workspace/fea");
  const geometry = page.getByTestId("panel-geometry");
  await geometry.evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
  const sent = geometry.getByTestId("geometry-from-cad");
  await expect(sent.locator("dd")).toHaveText(["standard", "standard", "standard"]); // no check has run: the standard chooses them
  await expect(sent.getByTestId("from-cad-none")).toHaveCount(0);

  const message = page.getByLabel("Message the coupon assistant", { exact: true });
  await message.fill("make it 20% longer in CAD"); // the coupon holds work, and CAD opens on it at once: nothing is left behind
  await message.press("Enter");
  await expect(page).toHaveURL(/\/workspace\/cad\/?$/, { timeout: 15_000 });
  await expect(page.getByTestId("project-name")).toHaveValue("Coupon from FEA");
  await expect(page.getByTestId("cad-reply-change").last().getByTestId("cad-reply-lines").locator("li")).toHaveText(["Length (mm): blank → 300 (the chosen 250 × 1.2)"]);
  expect(asked.previews).toEqual([[{ action: "scale", size: "length", factor: "1.2" }]]); // the message carried, read by CAD's own reader
  await expect(page.getByTestId("cad-send-fea")).toBeDisabled(); // the change is shown, not applied
  const projects = await page.evaluate(() => JSON.parse(window.localStorage.getItem("anisotropy.projects.v1") ?? "[]").length);
  expect(projects).toBe(1); // the same project: no new one was started for CAD
});

test("a size typed in the tree, a feature taken off and a size refused each show over the part or say why; Discard keeps the part (ADR-0149)", async ({ page }) => {
  await api(page, { all: true, plates: true });
  await keptProject(page, "Tabbed coupon", TABS.setup.form);
  await page.goto("/workspace/cad");
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-preview", "none");
  await expect(page.getByTestId("cad-part-words")).toContainText("bonded tabs 1.5 mm thick at 7°");
  await expect(page.getByTestId("cad-feature-tabs")).toHaveAttribute("data-on", "true");

  const width = page.getByTestId("cad-size-width");
  await width.fill("wide");
  await width.press("Enter");
  await expect(page.locator(".cad-size[data-key=width] .studio-field-error")).toHaveText("Type a number.");
  await width.fill("0");
  await width.press("Enter");
  await expect(page.locator(".cad-size[data-key=width] .studio-field-error")).toHaveText("Width (mm) must be above 0; it would be 0");
  await expect(page.getByTestId("cad-change")).toHaveCount(0); // a refused change shows nothing over the part
  await width.fill("25");
  await width.press("Enter");
  await expect(page.getByTestId("cad-change-lines").locator("li")).toHaveText(["Width (mm): 15 → 25"]);
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-preview", "shown");
  await page.getByTestId("cad-discard").click();
  await expect(page.getByTestId("cad-done")).toHaveText("Put away; nothing changed.");
  await expect(width).toHaveValue("15");

  await page.getByTestId("cad-remove-tabs").click();
  await expect(page.getByTestId("cad-change-lines").locator("li")).toHaveText(["Tab thickness (mm): 1.5 → blank", "Tab bevel angle (deg): 7 → blank"]);
  await expect(page.getByTestId("cad-feature-tabs")).toContainText("taken off in the change shown");
  await expect(page.getByTestId("cad-part-words")).not.toContainText("bonded tabs");
  await page.getByTestId("cad-discard").click();
  await expect(page.getByTestId("cad-part-words")).toContainText("bonded tabs 1.5 mm thick at 7°");
});

test("a coupon's sizes are dragged on the part: redrawn while a dot moves, sent once when it is let go and shown over the part; a key steps a dot (ADR-0155)", async ({ page }) => {
  const { asked } = await api(page, { all: true, plates: true });
  await keptProject(page, "Tabbed coupon", TABS.setup.form);
  await page.goto("/workspace/cad");
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-preview", "none");
  const width = page.getByTestId("cad-handle-width");
  await expect(width).toHaveAttribute("aria-valuenow", "15");
  await expect(page.getByTestId("cad-handle-length")).toHaveAttribute("aria-valuenow", "250");
  await expect(page.getByTestId("cad-handle-tab_length")).toHaveAttribute("aria-valuenow", "56");
  await expect(page.getByTestId("cad-handles-hint")).toHaveText("Drag a dot to change a size.");

  // the width's dot taken and dragged out to 25 mm: the part is redrawn at each step, and nothing is sent until it is let go
  const sent = asked.previews.length;
  await expect(width).toBeVisible(); // placed over its point once the view is drawn
  await width.hover(); // and still, once the view is framed
  const box = (await width.boundingBox())!;
  const y = box.y + box.height / 2;
  let x = box.x + box.width / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-dragging", "width");
  const valueNow = async () => Number(await width.getAttribute("aria-valuenow"));
  await page.mouse.move(x + 20, y); // the dot follows the pointer across the face: how many millimetres a pixel is in this view
  const perPixel = ((await valueNow()) - 15) / 20;
  expect(perPixel).toBeGreaterThan(0);
  x += 10 / perPixel;
  await page.mouse.move(x, y);
  for (let i = 0; i < 80 && (await valueNow()) !== 25; i++) {
    x += (await valueNow()) < 25 ? 0.25 : -0.25;
    await page.mouse.move(x, y);
  }
  await expect(width).toHaveAttribute("aria-valuenow", "25");
  await expect(page.getByTestId("cad-handle-value")).toHaveText("Width 25 mm");
  await expect(page.getByTestId("sketch-ghost-key")).toBeVisible(); // the part as it is, dashed under the part dragged
  expect(asked.previews.length).toBe(sent);
  await page.mouse.up();
  await expect(page.getByTestId("cad-change-lines").locator("li")).toHaveText(["Width (mm): 15 → 25"]);
  expect(asked.previews.slice(sent)).toEqual([[{ action: "set", size: "width", value: "25" }]]); // one typed change, on release
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-preview", "shown");
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-dragging", "none");
  await expect(page.getByTestId("cad-next-width")).toHaveText("→ 25 mm");
  await page.getByTestId("cad-discard").click();
  await expect(width).toHaveAttribute("aria-valuenow", "15");

  // the keyboard: ten steps up with Shift and the arrow, Enter sends it
  await width.focus();
  await width.press("Shift+ArrowRight");
  await expect(page.getByTestId("cad-handle-value")).toHaveText("Width 25 mm");
  expect(asked.previews.length).toBe(sent + 1);
  await width.press("Enter");
  await expect(page.getByTestId("cad-change-lines").locator("li")).toHaveText(["Width (mm): 15 → 25"]);
  expect(asked.previews.slice(sent + 1)).toEqual([[{ action: "set", size: "width", value: "25" }]]);

  // Escape puts the dot back where it was, and nothing is sent
  await page.getByTestId("cad-discard").click();
  await width.focus();
  for (let i = 0; i < 4; i++) await width.press("ArrowLeft");
  await expect(page.getByTestId("cad-handle-value")).toHaveText("Width 11 mm");
  await width.press("Escape");
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-dragging", "none");
  await expect(width).toHaveAttribute("aria-valuenow", "15");
  expect(asked.previews.length).toBe(sent + 2);
});

test("a plate's hole is added from its feature row and applied in this browser where the service has no shape route (ADR-0149)", async ({ page }) => {
  const { asked } = await api(page, { all: false, plates: true }, false);
  await keptProject(page, "Plate", PLATE.setup.form);
  await page.goto("/workspace/cad");
  await expect(page.getByTestId("cad-template-now")).toContainText("A flat plate");
  await expect(page.getByTestId("cad-feature-hole")).toHaveAttribute("data-on", "false");
  await page.getByTestId("cad-add-hole").click();
  await page.getByTestId("cad-add-hole-show").click();
  await expect(page.getByTestId("cad-feature-hole").locator(".studio-field-error")).toHaveText("Give the hole diameter.");
  await page.getByTestId("cad-new-hole_diameter").fill("20");
  await page.getByTestId("cad-add-hole-show").click();
  await expect(page.getByTestId("cad-change-lines").locator("li")).toHaveText(["Hole diameter (mm): blank → 20"]);
  await expect(page.getByTestId("cad-part-words")).toContainText("a 20 mm hole");
  await expect(page.getByTestId("cad-part").getByTestId("sketch-ghost-key")).toBeVisible(); // the plate as it is, dashed under the change
  await page.getByTestId("cad-apply").click();
  await expect(page.getByTestId("cad-done")).toContainText("Applied");
  await expect(page.getByTestId("cad-feature-hole")).toHaveAttribute("data-on", "true");
  await expect(page.getByTestId("cad-size-hole_diameter")).toHaveValue("20");
  expect(asked.previews).toEqual([PLATE.previews[0].changes]);
  const open = await page.evaluate(() => JSON.parse(window.localStorage.getItem("anisotropy.projects.v1") ?? "[]")[0]);
  expect(open.form.hole_diameter).toBe("20");
  // a question of the part's sizes is answered from the shape the API read
  const box = page.getByLabel("Message the CAD assistant", { exact: true });
  await box.fill("what's the hole diameter?");
  await box.press("Enter");
  await expect(page.getByTestId("cad-reply-values").last().locator("h4")).toHaveText("Hole diameter: 20 mm");
});
