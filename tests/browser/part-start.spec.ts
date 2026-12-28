import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import { openedInChat } from "./views";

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
  await expect(page).toHaveURL(/\/workspace\/?(\?c=[^&]*)?$/); // nothing is drawn or opened before the engineer says so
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
  await expect(page).toHaveURL(/\/workspace\/?(\?c=[^&]*)?$/);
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
  await openedInChat(page, "part");
  expect(sent.starts).toEqual([]);
  await expect(page.getByTestId("ws-assistant").locator(".chat-user")).toHaveText([statement]);
  const card = page.getByTestId("stage-card");
  await expect(card).toHaveAttribute("data-state", "waiting", { timeout: 15_000 });
  expect(requested).toEqual([{ ask: statement }]); // no part is sent, for none is held
  expect(advanced).toEqual([{}]);
  await expect(card.getByTestId("plan-steps").first()).toContainText("Draw a flat panel 320 mm long and 48 mm wide");
  expect(drawn).toEqual([]); // nothing is drawn before the engineer says so
  await expect(page.getByTestId("part-drop")).toBeVisible();

  await page.getByTestId("view-chat").click();
  await expect(page.getByTestId("workspace-shell")).toHaveAttribute("data-view", "chat");
  await card.getByTestId("plan-approve").click();
  // the drawn file is opened as one brought in, and the conversation stays: it is this request's part
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  expect(drawn).toHaveLength(1);
  expect(sent.maps).toEqual([{ file_base64: FILE.toString("base64") }]);
  await expect(page.getByTestId("ws-assistant").locator(".chat-user")).toHaveText([statement]);
  // the drawing is what was asked for, so the model shows it at once, with the chat beside it (ADR-0237 amendment 8)
  await expect(page.getByTestId("workspace-shell")).toHaveAttribute("data-view", "model");
  await expect(page).not.toHaveURL(/view=chat/);
  await expect(page.getByTestId("ws-stage")).toBeInViewport();
  await expect(card).toBeInViewport();
  // the later stage is asked for on the drawn part's map, and its plan arrives on the same card
  await expect.poll(() => advanced.length).toBeGreaterThanOrEqual(3);
  for (const step of advanced.slice(1)) expect(step.part_map).toEqual(PANEL.read.map);
  await expect(card.getByTestId("plan-steps")).toHaveCount(2);
  await expect(page.getByTestId("workspace-shell")).toHaveAttribute("data-view", "model");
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
  await openedInChat(page, "part");
  await expect(page.getByTestId("ws-assistant").locator(".chat-user")).toHaveText([plate]);
  await expect.poll(() => requested).toEqual([{ ask: plate }]);
  expect(drafts).toEqual([]);
});

test("with the plates switch off, a plate with a mass hung from a corner still goes whole to the part's page, where that place can be stated (ADR-0206 amendment 27)", async ({ page }) => {
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request-before-part.json", "utf8"));
  await api(page, () => PROPOSED);
  const requested: Record<string, unknown>[] = [], drafts: string[] = [];
  await page.route(/\/v1\/(workspace\/assistant|workspace\/drafts|part-requests.*)$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true, plates_on_model: false });
    if (path === "/v1/workspace/drafts") { drafts.push(path); return route.fulfill({ status: 500, body: "no draft is asked" }); }
    if (path === "/v1/part-requests") { requested.push(request.postDataJSON()); return json(contract.staged); }
    return json(contract.shape);
  });
  const plate = "Check a flat plate 420 mm by 260 mm, [0/90]3s IM7/8552, clamped along the left edge with a 3 kg lamp hung from the far top corner";
  await startWith(page, plate);
  await openedInChat(page, "part");
  await expect.poll(() => requested).toEqual([{ ask: plate }]);
  expect(drafts).toEqual([]);
});

for (const [what, said] of [["only drawn", "Draw a flat panel 24 in wide and 40 in long"],
  ["stated with its damage", "A flat panel 24 in wide and 40 in long has a 3.5 in hole through the middle. How much load does it still carry?"]]) {
  test(`a flat panel ${what} in the start box goes whole to the part's page, where damage and a patch can be set, with the plates switch off (ADR-0237 amendment 6)`, async ({ page }) => {
    const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request-before-part.json", "utf8"));
    await api(page, () => PROPOSED);
    const requested: Record<string, unknown>[] = [], elsewhere: string[] = [];
    await page.route(/\/v1\/(workspace\/assistant|workspace\/drafts|workspace\/readings|part-requests.*)$/, (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
      if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true, plates_on_model: false, readings: true });
      if (path === "/v1/part-requests") { requested.push(request.postDataJSON()); return json(contract.staged); }
      if (path.startsWith("/v1/part-requests")) return json(contract.shape);
      elsewhere.push(path);
      return route.fulfill({ status: 500, body: "no draft and no reading is asked" });
    });
    await startWith(page, said);
    await openedInChat(page, "part");
    await expect.poll(() => requested).toEqual([{ ask: said }]);
    expect(elsewhere).toEqual([]);
  });
}

test("where the deployment says so, a statement that names no section goes whole to the part's page and no pick of a section is shown; a question goes to the FEA assistant (ADR-0206 amendment 33)", async ({ page }) => {
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request-before-part.json", "utf8"));
  await api(page, () => PROPOSED);
  const requested: Record<string, unknown>[] = [];
  await page.route(/\/v1\/(workspace\/assistant|part-requests.*)$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true, start_on_model: true });
    if (path === "/v1/part-requests") { requested.push(request.postDataJSON()); return json(contract.staged); }
    return json(contract.shape);
  });
  const bracket = "I need a bracket that holds a camera on my drone";
  await startWith(page, bracket);
  await openedInChat(page, "part");
  await expect(page.getByTestId("ws-assistant").locator(".chat-user")).toHaveText([bracket]);
  await expect.poll(() => requested).toEqual([{ ask: bracket }]);
  await startWith(page, "What makes a part stiff?");
  await expect(page.getByTestId("workspace-start").getByTestId("fea-start-answer")).toBeVisible(); // by FEA's assistant, in this chat
  await expect(page.getByTestId("workspace-pick")).toHaveCount(0);
});

test("a test of a specimen said in words the start box does not read reaches the part's page, whose stage list sends it whole to the coupon page (ADR-0191 amendment 21)", async ({ page }) => {
  // the request as the API answered it (tests/fixtures/orchestrator/part-request-opens.json, written by api/tests/test_orchestrator.py)
  const opened = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request-opens.json", "utf8")).opened;
  await api(page, () => PROPOSED);
  const requested: Record<string, unknown>[] = [];
  const after: string[] = [];
  await page.route(/\/v1\/(workspace\/assistant|part-requests.*)$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
    if (path === "/v1/part-requests") { requested.push(request.postDataJSON()); return json(opened); }
    after.push(path);
    return route.fulfill({ status: 500, body: "nothing more is asked of the request" });
  });
  await startWith(page, opened.ask);
  await openedInChat(page, "fea");
  await expect.poll(() => requested).toEqual([{ ask: opened.ask }]);
  const chat = page.getByTestId("coupon-chat");
  await expect(chat.locator(".chat-user").first()).toHaveText(opened.ask); // the whole statement heads the coupon's talk, once
  expect(after).toEqual([]);
});

test("a bonded joint said in words the start box does not read reaches the part's page, whose stage list sends it whole to the joint page (ADR-0191 amendment 32)", async ({ page }) => {
  // the coupon's request as the API answered it, with the joint's page and a made-up joint in its place
  const opened = { ...JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request-opens.json", "utf8")).opened, opens: "joint",
    ask: "A brass tongue meets a glass/epoxy strip in two ledges of 12 mm, a 0.15 mm film between them. At 90 N/mm, how hard is the film worked?" };
  await api(page, () => PROPOSED);
  const requested: Record<string, unknown>[] = [];
  await page.route(/\/v1\/(workspace\/assistant|part-requests.*)$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
    if (path === "/v1/part-requests") { requested.push(request.postDataJSON()); return json(opened); }
    return route.fulfill({ status: 500, body: "nothing more is asked of the request" });
  });
  await startWith(page, opened.ask);
  await openedInChat(page, "joint");
  await expect.poll(() => requested).toEqual([{ ask: opened.ask }]);
  await expect(page.getByTestId("joint-assistant")).toContainText(opened.ask); // the whole statement is left for the joint's assistant
});

test("with that switch off, a statement that names no section is offered the three sections as before (ADR-0206 amendment 33)", async ({ page }) => {
  await api(page, () => PROPOSED);
  const requested: string[] = [];
  await page.route(/\/v1\/(workspace\/assistant|part-requests.*)$/, (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/v1/workspace/assistant") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true }) });
    requested.push(path);
    return route.fulfill({ status: 500, body: "no request is asked" });
  });
  await startWith(page, "I need a bracket that holds a camera on my drone");
  await expect(page.getByTestId("workspace-pick").locator("[data-workspace]")).toHaveText(["FEA", "CAD", "Laminate"]);
  await expect(page).toHaveURL(/\/workspace\/?(\?c=[^&]*)?$/);
  expect(requested).toEqual([]);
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
  const wide = page.viewportSize()!;
  await page.setViewportSize({ width: 390, height: 844 });
  // the words alone would open the wing's page: the library names a design in them first, so the statement is the part page's
  await startWith(page, "Create a composite UAV wing rib with a 450 mm chord, three holes and interfaces for two spars.");
  await openedInChat(page, "part");
  const card = page.getByTestId("stage-card");
  await expect(card.getByTestId("plan-steps").first()).toContainText("Start from the library's Flat wing rib", { timeout: 15_000 });
  await card.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  // the model came up by itself; at a phone's width the drawing and the chat's box are both on the screen (ADR-0237 amendment 8)
  await expect(page.getByTestId("part-model")).toBeInViewport({ ratio: 0.5 });
  await expect(page.getByTestId("part-assistant").getByRole("textbox")).toBeInViewport({ ratio: 0.9 });
  await page.setViewportSize(wide);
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
  expect(saved[0].model.sources).toEqual({ ...use.change.sources, geometry: { source: "said", quote: contract.staged.ask } }); // and the sentence it was drawn from (ADR-0237 amendment 8)
});

test("a sentence that changes a named size of the model's design is a stage of its own: approved, the part is drawn again on the same model, its set-up carried and what could not be carried said (ADR-0215)", async ({ page }) => {
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request-before-part.json", "utf8"));
  const sent = await api(page, () => PROPOSED);
  const sizes = { chord_mm: 450, hole_count: 3, hole_d_mm: 30 };
  const description = { schema: "anisotropy.drawn-part.v2", sizes, moves: [] };
  const larger = { ...description, sizes: { ...sizes, chord_mm: 500 } };
  const step = { n: 1, role: "Geometry", regions: [], question: null, state: "proposed", note: null };
  const use = { ...step, tool: "use_design", line: "Start from the library's Flat wing rib, with the chord 450 mm", quote: "wing rib",
    change: { description, sha256: "0".repeat(64), design: { id: "flat-wing-rib", sizes }, proposed: ["hole_d_mm"],
      sources: { chord_mm: { source: "said", quote: "450 mm chord" }, hole_count: { source: "said", quote: "three holes" }, hole_d_mm: { source: "agent", quote: null } },
      shown: { name: "Flat wing rib", sizes: [{ name: "chord_mm", role: "the chord", unit: "mm" }, { name: "hole_count", role: "how many lightening holes", unit: "count" },
        { name: "hole_d_mm", role: "the diameter of each lightening hole", unit: "mm" }] } } };
  const resize = { ...step, tool: "change_size", line: "Change the chord from 450 mm to 500 mm", quote: "chord 500 mm",
    change: { size: "chord_mm", was: 450, becomes: 500, sizes: larger.sizes, from: description, description: larger, sha256: "1".repeat(64), design: { id: "flat-wing-rib", sizes: larger.sizes } } };
  type StageIn = { n: number; state: string; plan: { steps: object[] } | null };
  // each request is its shape stage alone: the first states the design, the second changes one of its sizes
  const only = (id: string, of: object, state: "proposed" | "done") => ({ ...contract.shape, id, state: state === "done" ? "done" : "waiting",
    stages: (contract.shape.stages as StageIn[]).filter((s) => s.n === 1).map((s) => ({ ...s, state: state === "done" ? "done" : "waiting",
      plan: { ...s.plan, state, steps: [{ ...of, state }] }, step_agents: { 1: "CAD" } })) });
  const FIRST: string = contract.shape.id, SECOND = "7c1b6d1e-5a0f-4a53-9d55-0c2f5b6f1a11";
  const asked: Record<string, unknown>[] = [], drawn: { path: string; body: Record<string, unknown> }[] = [];
  const saved: { model: { design: unknown; drawn: unknown; sources: Record<string, unknown> } }[] = [];
  await page.route(/\/v1\/(workspace\/assistant|part-requests.*|designs\/find|projects\/.*)$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
    if (path === "/v1/designs/find") return json({ run_id: null, designs: [{ design: "flat-wing-rib", name: "Flat wing rib", named: "wing rib" }] });
    if (path.startsWith("/v1/projects/")) {
      if (request.method() !== "PUT") return json({ detail: "not in this scenario" }, 404);
      if (path.endsWith("/part-file")) return json({});
      const body = request.postDataJSON() as { kind: string; name: string; content: (typeof saved)[number] };
      saved.push(body.content);
      return json({ id: path.split("/")[3], kind: body.kind, name: body.name, content: body.content, form_version: null, units: null, designation: null,
        last_check_run_id: null, created_at: "2026-12-10T08:00:00Z", updated_at: "2026-12-10T08:00:00Z", jobs: [] });
    }
    if (path === "/v1/part-requests") {
      const body = request.postDataJSON() as Record<string, unknown>;
      asked.push(body);
      return json({ ...contract.staged, id: body.design ? SECOND : FIRST, ask: body.ask, stages: contract.staged.stages.slice(0, 1) });
    }
    const [id, of] = path.includes(SECOND) ? [SECOND, resize] : [FIRST, use];
    const done = drawn.some((d) => d.path.includes(id));
    if (path.endsWith("/stages/1/draw")) {
      drawn.push({ path, body: request.postDataJSON() as Record<string, unknown> });
      const file = { ...PANEL.read, run_id: null, state: "drawn", file_base64: FILE.toString("base64") };
      return json(id === FIRST ? file : { ...file, description: larger, design: { id: "flat-wing-rib", sizes: larger.sizes },
        setup: { schema: "anisotropy.part-setup.v1", regions: [], supports: [], loads: [] }, not_found: [{ in: "loads", id: "load-1", was: "The load on edge 4", says: "No edge of the part drawn again is where that one was." }] });
    }
    return json(only(id, of, done ? "done" : "proposed"));
  });
  await startWith(page, "Create a composite UAV wing rib with a 450 mm chord and three holes.");
  const cards = page.getByTestId("stage-card");
  await expect(cards.first().getByTestId("plan-steps").first()).toContainText("Start from the library's Flat wing rib", { timeout: 15_000 });
  await cards.first().getByTestId("plan-approve").click();
  await expect(page.locator('[data-size="chord_mm"]')).toContainText("450");
  await expect(page).toHaveURL(/project=/);

  // the sentence goes with the design the model names: its id, its sizes and the description that draws it
  const box = page.getByRole("textbox", { name: "Message the part assistant" });
  await box.fill("Make the chord 500 mm");
  await box.press("Enter");
  await expect(cards.last().getByTestId("plan-steps").first()).toContainText("Change the chord from 450 mm to 500 mm", { timeout: 15_000 });
  expect(asked).toHaveLength(2);
  expect(asked[1].design).toEqual({ id: "flat-wing-rib", sizes, description });
  expect(asked[1].part_map).toEqual(PANEL.read.map);
  expect(drawn).toHaveLength(1); // nothing is drawn again before the engineer says so
  const read = sent.maps.length;
  await cards.last().getByTestId("plan-approve").click();
  // drawn again on the map and the set-up the page holds, the new file read as the part's
  await expect(page.locator('[data-size="chord_mm"]')).toContainText("500");
  expect(drawn[1].body.part_map).toEqual(PANEL.read.map);
  expect(drawn[1].body.setup).toMatchObject({ regions: [], supports: [], loads: [] });
  expect(sent.maps.length).toBe(read + 1);
  await expect(page.locator('[data-size="chord_mm"]')).toHaveAttribute("data-source", "said");
  await expect(page.locator('[data-size="hole_d_mm"]')).toHaveAttribute("data-proposed", "true");
  // what the new shape could not take is said, never dropped in silence; both conversations stay
  const checks = page.getByTestId("part-chat-checks").last();
  await expect(checks).toContainText("Not carried over to the part drawn again");
  await expect(checks).toContainText("The load on edge 4: No edge of the part drawn again is where that one was.");
  await expect(cards).toHaveCount(2);
  // the same model is saved again with the sizes as drawn and where the changed one came from
  await expect.poll(() => (saved.at(-1)?.model.design as { sizes: { chord_mm: number } } | undefined)?.sizes.chord_mm).toBe(500);
  expect(saved.at(-1)?.model.drawn).toEqual(larger);
  expect(saved.at(-1)?.model.sources.chord_mm).toEqual({ source: "said", quote: "chord 500 mm" });
  expect(new Set(drawn.map((d) => d.path)).size).toBe(2);
});

for (const [state, title] of [["unavailable", "Your message was not read"], ["capped", "Today's requests are used"]] as const) {
  test(`with no part and the request ${state}, the page says the message was not read and asks for no file`, async ({ page }) => {
    const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request-before-part.json", "utf8"));
    await api(page, () => PROPOSED);
    await page.route(/\/v1\/(workspace\/assistant|part-requests.*)$/, (route) => {
      const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
      if (new URL(route.request().url()).pathname === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
      return json({ ...contract.staged, stages: [], state, reason: state === "capped" ? "the day's limit of planned requests for this sign-in is reached" : "the model answered with an error (400): 'request_id': 'req_01'" });
    });
    await startWith(page, STATEMENT);
    await expect(page).toHaveURL(/\/workspace\/part\/?(\?[^#]*)?$/);
    const chat = page.getByTestId("ws-assistant");
    await expect(chat).toContainText(title);
    await expect(chat).not.toContainText("STEP file first");
    await expect(chat).not.toContainText("req_01");
  });
}
