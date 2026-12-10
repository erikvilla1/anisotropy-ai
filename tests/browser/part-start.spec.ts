import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";

// The start of a part from words (ADR-0206 amendment 2): a whole problem typed in the start box with no file is read for the shape of
// its part, the plan is shown under the box, and on the engineer's word the part is drawn and opened on the part's page, where the whole
// statement goes to the part's agents. Played from the contract's fixtures (tests/fixtures/planner/part-start-proposed.json, written
// from the API's own answer) and the part page's recorded panel.

const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
const PROPOSED = planner("part-start-proposed");
const STATEMENT: string = PROPOSED.ask;
const PANEL = JSON.parse(readFileSync("tests/fixtures/part-page/skin-panel-surface.json", "utf8"));
const FILE = Buffer.from("ISO-10303-21;\nHEADER;\nFILE_NAME('drawn');\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n");

type Sent = { starts: string[]; drawings: Record<string, unknown>[]; maps: Record<string, unknown>[]; plans: Record<string, unknown>[] };

async function api(page: Page, starts: (ask: string) => unknown, drawing: unknown = { ...PANEL.read, run_id: null, state: "drawn", file_base64: FILE.toString("base64") }): Promise<Sent> {
  const sent: Sent = { starts: [], drawings: [], maps: [], plans: [] };
  await page.route(/\/v1\/.*/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/wake") return json({ waking: false }, 202);
    if (path === "/v1/coupons" || (path === "/v1/projects" && request.method() === "GET")) return json([]);
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in" });
    if (path === "/v1/workspace/part-starts") { const { ask } = request.postDataJSON() as { ask: string }; sent.starts.push(ask); return json(starts(ask)); }
    if (path === "/v1/part-drawings") { sent.drawings.push(request.postDataJSON()); return json(drawing); }
    if (path === "/v1/part-maps") { sent.maps.push(request.postDataJSON()); return json(PANEL.read); }
    if (path === "/v1/part-plans") { sent.plans.push(request.postDataJSON()); return json(planner("part-plan-proposed")); }
    return json({ detail: "not in this scenario" }, 404);
  });
  return sent;
}

async function startWith(page: Page, sentence: string) {
  await page.goto("/workspace");
  const box = page.getByRole("textbox", { name: "What do you want to work on?" });
  await box.fill(sentence);
  await box.press("Enter");
  return box;
}

test("a whole problem with no file is read for its part, shown as a plan, drawn on the engineer's word and handed whole to the part's page", async ({ page }) => {
  const sent = await api(page, () => PROPOSED);
  await startWith(page, STATEMENT);
  const plan = page.getByTestId("workspace-part-start");
  await expect(plan).toContainText("The part, as read from your words");
  await expect(plan.locator("li")).toHaveText(PROPOSED.steps.map((s: { line: string }) => s.line));
  await expect(page).toHaveURL(/\/workspace\/?$/); // nothing is drawn or opened before the engineer says so
  expect(sent.starts).toEqual([STATEMENT]);
  expect(sent.drawings).toEqual([]);

  await plan.getByTestId("workspace-part-start-draw").click();
  await expect(page).toHaveURL(/\/workspace\/part\/?$/);
  expect(sent.drawings).toEqual([{ description: PROPOSED.steps[0].change.description }]); // the description as the server made it
  // the drawn file is opened as a file brought in: read by the same route, and nothing else of it is sent
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  expect(sent.maps).toEqual([{ file_base64: FILE.toString("base64") }]);
  // the statement goes whole to the part's agents, once, as if typed on the page
  await expect(page.getByTestId("ws-assistant").locator(".chat-user")).toHaveText([STATEMENT]);
  await expect.poll(() => sent.plans.length).toBe(1);
  expect(sent.plans[0].ask).toBe(STATEMENT);
  expect(sent.plans[0].part_map).toEqual(PANEL.read.map);
  // taken once: the page reloaded starts from no part, and asks nothing again
  await page.reload();
  await expect(page.getByTestId("part-drop")).toBeVisible();
  expect(sent.maps).toHaveLength(1);
});

test("a question back is answered in the same box with its statement; what is no part to draw is answered as before", async ({ page }) => {
  const question = "Where is the hole of “8 mm diameter hole”: at the centre of the panel, or how far across the width and along the length?";
  const sent = await api(page, (ask) => ask === STATEMENT ? { ...PROPOSED, state: "question", steps: [], question }
    : { ...PROPOSED, ask, state: "refused", steps: [], question: null, reason: "No flat panel is stated." });
  const box = await startWith(page, STATEMENT);
  const said = page.getByTestId("workspace-draft");
  await expect(said).toHaveAttribute("data-state", "question");
  await expect(said).toContainText(question);
  await box.fill("at the centre");
  await box.press("Enter");
  await expect(page.getByTestId("workspace-pick")).toBeVisible(); // as the start box answers a statement that names no section
  expect(sent.starts).toEqual([STATEMENT, `${STATEMENT.replace(/[.\s]+$/, "")}. at the centre`]);
  await expect(page.getByTestId("workspace-part-start")).toHaveCount(0);
});

test("a part the drawing refuses says why under the plan and opens nothing", async ({ page }) => {
  await api(page, () => PROPOSED, { run_id: null, state: "refused", problem: "The hole reaches outside the panel." });
  await startWith(page, STATEMENT);
  await page.getByTestId("workspace-part-start-draw").click();
  await expect(page.getByTestId("workspace-part-start-problem")).toHaveText("The hole reaches outside the panel.");
  await expect(page).toHaveURL(/\/workspace\/?$/);
});

test("where requests are worked as stages a drawn part's statement goes whole to the part's request, and a number no step uses is said under the stages (ADR-0206 amendment 3)", async ({ page }) => {
  // the request as the API answers one (tests/fixtures/orchestrator/part-request.json), with one number of the statement left over
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request.json", "utf8"));
  const sent = await api(page, () => PROPOSED);
  const requested: Record<string, unknown>[] = [];
  await page.route(/\/v1\/(workspace\/assistant|part-requests.*)$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
    if (path === "/v1/part-requests") { requested.push(request.postDataJSON()); return json({ ...contract.staged, ask: STATEMENT, not_placed: ["0.125 mm"] }); }
    return json({ ...contract.planned, ask: STATEMENT, not_placed: ["0.125 mm"] });
  });
  // a part drawn for its statement, left for the part's page as the start box leaves one where requests are not worked as stages
  await page.addInitScript(([key, statement, file]) => {
    window.sessionStorage.setItem(key, JSON.stringify({ at: Date.now(), drawn: { statement, file_base64: file } }));
  }, ["anisotropy-part-start", STATEMENT, FILE.toString("base64")]);
  await page.goto("/workspace/part");
  const card = page.getByTestId("stage-card");
  await expect(card).toHaveAttribute("data-state", "waiting", { timeout: 15_000 });
  expect(requested.map((r) => r.ask)).toEqual([STATEMENT]);
  expect(requested[0].part_map).toEqual(PANEL.read.map);
  expect(sent.plans).toEqual([]); // listed as stages, not planned beside them
  await expect(card.getByTestId("stage-not-placed")).toHaveText("Written in your message and used by no step: 0.125 mm. Say what it is for, and it is planned.");
});

test("with stages on, a statement with no file goes whole to the part's page, whose first stage states the shape; approved, the part is drawn, opened and the next stage is planned on it (ADR-0206 amendment 9)", async ({ page }) => {
  // the request as the API answered each step (tests/fixtures/orchestrator/part-request-before-part.json, written by api/tests/test_orchestrator.py)
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request-before-part.json", "utf8"));
  const sent = await api(page, () => PROPOSED);
  const requested: Record<string, unknown>[] = [], advanced: Record<string, unknown>[] = [], drawn: string[] = [];
  const shapeDone = { ...contract.shape, stages: contract.shape.stages.map((s: { n: number; plan: { steps: object[] } | null }) => (s.n === 1 && s.plan
    ? { ...s, plan: { ...s.plan, state: "done", steps: s.plan.steps.map((step) => ({ ...step, state: "done" })) } } : s)) };
  await page.route(/\/v1\/(workspace\/assistant|part-requests.*)$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
    if (path === "/v1/part-requests") { requested.push(request.postDataJSON()); return json(contract.staged); }
    if (path.endsWith("/stages/1/draw")) { drawn.push(path); return json({ ...PANEL.read, run_id: null, state: "drawn", file_base64: FILE.toString("base64") }); }
    if (request.method() === "GET") return json(shapeDone);
    advanced.push(request.postDataJSON());
    if (!drawn.length) return json(contract.shape);
    return json(advanced.filter((a) => "part_map" in a).length === 1 ? contract.drawn : contract.planned);
  });
  const statement: string = contract.staged.ask;
  await startWith(page, statement);
  // no plan under the start box and no part drawn there: the statement is the part page's
  await expect(page).toHaveURL(/\/workspace\/part\/?$/);
  expect(sent.starts).toEqual([]);
  await expect(page.getByTestId("ws-assistant").locator(".chat-user")).toHaveText([statement]);
  const card = page.getByTestId("stage-card");
  await expect(card).toHaveAttribute("data-state", "waiting", { timeout: 15_000 });
  expect(requested).toEqual([{ ask: statement }]); // no part is sent, for none is held
  expect(advanced).toEqual([{}]);
  await expect(card.getByTestId("plan-steps").first()).toContainText("Draw a flat panel 320 mm long and 48 mm wide");
  expect(drawn).toEqual([]); // nothing is drawn before the engineer says so
  await expect(page.getByTestId("part-drop")).toBeVisible();

  await card.getByTestId("plan-approve").click();
  // the drawn file is opened as one brought in, and the conversation stays: it is this request's part
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  expect(drawn).toHaveLength(1);
  expect(sent.maps).toEqual([{ file_base64: FILE.toString("base64") }]);
  await expect(page.getByTestId("ws-assistant").locator(".chat-user")).toHaveText([statement]);
  // the later stage is asked for on the drawn part's map, and its plan arrives on the same card
  await expect.poll(() => advanced.length).toBeGreaterThanOrEqual(3);
  for (const step of advanced.slice(1)) expect(step.part_map).toEqual(PANEL.read.map);
  await expect(card.getByTestId("plan-steps")).toHaveCount(2);
  expect(sent.plans).toEqual([]);
});

test("where the deployment says so, a plate stated with its sizes in the start box goes whole to the part's page and no first draft is asked (ADR-0206 amendment 16)", async ({ page }) => {
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request-before-part.json", "utf8"));
  await api(page, () => PROPOSED);
  const requested: Record<string, unknown>[] = [], drafts: string[] = [];
  await page.route(/\/v1\/(workspace\/assistant|workspace\/drafts|part-requests.*)$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true, plates_on_model: true });
    if (path === "/v1/workspace/drafts") { drafts.push(path); return route.fulfill({ status: 500, body: "no draft is asked" }); }
    if (path === "/v1/part-requests") { requested.push(request.postDataJSON()); return json(contract.staged); }
    return json(contract.shape);
  });
  const plate = "Analyse a flat plate 300 mm by 200 mm, [0/45/-45/90]s IM7/8552, simply supported on all edges under 10 kPa";
  await startWith(page, plate);
  await expect(page).toHaveURL(/\/workspace\/part\/?$/);
  await expect(page.getByTestId("ws-assistant").locator(".chat-user")).toHaveText([plate]);
  await expect.poll(() => requested).toEqual([{ ask: plate }]);
  expect(drafts).toEqual([]);
});

test("a shape stage stated as a library design names the design on the drawn model: sizes said are the engineer's, the rest stay dashed proposals (ADR-0215)", async ({ page }) => {
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request-before-part.json", "utf8"));
  await api(page, () => PROPOSED);
  const description = { schema: "anisotropy.drawn-part.v2", sizes: { chord_mm: 450, hole_count: 3, hole_d_mm: 30 }, moves: [] };
  const use = { n: 1, role: "Geometry", tool: "use_design", line: "Start from the library's Flat wing rib, with the chord 450 mm; how many lightening holes 3. 1 of its sizes you did not give stay as the design has them, as proposals",
    quote: "wing rib", regions: [], question: null, state: "proposed", note: null,
    change: { description, sha256: "0".repeat(64), design: { id: "flat-wing-rib", sizes: description.sizes }, proposed: ["hole_d_mm"],
      sources: { chord_mm: { source: "said", quote: "450 mm chord" }, hole_count: { source: "said", quote: "three holes" }, hole_d_mm: { source: "agent", quote: null } },
      shown: { name: "Flat wing rib", sizes: [{ name: "chord_mm", role: "the chord", unit: "mm" }, { name: "hole_count", role: "how many lightening holes", unit: "count" },
        { name: "hole_d_mm", role: "the diameter of each lightening hole", unit: "mm" }] } } };
  type StageIn = { n: number; plan: { steps: object[] } | null };
  const withDesign = (request: { stages: StageIn[] }, state: string) => ({ ...request, stages: request.stages.map((s) => (s.n === 1 && s.plan
    ? { ...s, plan: { ...s.plan, state, steps: [{ ...use, state }] }, step_agents: { 1: "CAD" } } : s)) });
  const saved: { model: { design: unknown; drawn: unknown; sources: unknown } }[] = [];
  let drawn = 0;
  await page.route(/\/v1\/(workspace\/assistant|part-requests.*|designs\/find|projects\/.*)$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
    if (path === "/v1/designs/find") return json({ run_id: null, designs: [{ design: "flat-wing-rib", name: "Flat wing rib", named: "wing rib" }] });
    if (path.startsWith("/v1/projects/")) {
      if (request.method() === "PUT") { saved.push((request.postDataJSON() as { content: (typeof saved)[number] }).content); return json({ detail: "not kept in this scenario" }, 503); }
      return json({ detail: "not in this scenario" }, 404);
    }
    if (path === "/v1/part-requests") return json(contract.staged);
    if (path.endsWith("/stages/1/draw")) { drawn += 1; return json({ ...PANEL.read, run_id: null, state: "drawn", file_base64: FILE.toString("base64") }); }
    if (request.method() === "GET") return json(withDesign(contract.shape, "done"));
    return json(drawn ? contract.drawn : withDesign(contract.shape, "proposed"));
  });
  // the words alone would open the wing's page: the library names a design in them first, so the statement is the part page's
  await startWith(page, "Create a composite UAV wing rib with a 450 mm chord, three holes and interfaces for two spars.");
  await expect(page).toHaveURL(/\/workspace\/part\/?$/);
  const card = page.getByTestId("stage-card");
  await expect(card.getByTestId("plan-steps").first()).toContainText("Start from the library's Flat wing rib", { timeout: 15_000 });
  await card.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  // the model names the design; nothing is offered, for the engineer approved the plan that stated it
  const rows = page.getByTestId("part-tree-design").locator("[data-row]");
  await expect(rows).toHaveCount(4);
  await expect(page.getByTestId("part-design-offer")).toHaveCount(0);
  await expect(rows.nth(0)).toContainText("Flat wing rib");
  await expect(page.locator('[data-size="chord_mm"]')).toHaveAttribute("data-source", "said");
  await expect(page.locator('[data-size="chord_mm"]')).not.toHaveAttribute("data-proposed", "true");
  await expect(page.locator('[data-size="hole_d_mm"]')).toHaveAttribute("data-proposed", "true");
  // kept with the model from its first save: the design by its id with every size, the description that draws it, and each size's source
  await expect.poll(() => saved.length).toBeGreaterThan(0);
  expect(saved[0].model.design).toEqual({ id: "flat-wing-rib", sizes: description.sizes });
  expect(saved[0].model.drawn).toEqual(description);
  expect(saved[0].model.sources).toEqual(use.change.sources);
});
