import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { openedInChat } from "./views";
import { printed } from "../../lib/studio-colors";
import { HANDOFF_KEY } from "../../lib/handoff";
import { newProject, PROJECTS_KEY } from "../../lib/project-store";

const API = /\/v1\/.*/;
const SERVER_PROJECT = {
  id: "7c1a2b3c-4d5e-4f60-8a7b-9c0d1e2f3a4b", kind: "fea", name: "From the server", actor: "studio", user_email: null, form_version: "0.6", units: "mm-MPa",
  content: { form: { test: "unnotched compression", length: "250", width: "36" }, plate: { supports: [], loads: [], regions: [] } },
  designation: null, last_check_run_id: null, created_at: "2026-11-01T10:00:00+00:00", updated_at: "2026-11-01T10:00:00+00:00", jobs: [],
};

/** The API answers the workspace needs to open: the coupon list, and the project store with one project kept on the server (part 6); the
 * setup check and the jobs are the studio scenarios' business. `store` holds what the page PUT. */
type Kept = Record<string, unknown> & { n: number; form: Record<string, string>; plate: unknown };
async function quietApi(page: import("@playwright/test").Page, store: Record<string, Record<string, unknown>> = {}, questions: unknown[] = [],
  versions: Record<string, Kept[]> = {}, behindMs = 0) { // `behindMs`: how far the played service's clock is behind this browser's
  store[SERVER_PROJECT.id] = SERVER_PROJECT;
  await page.route(API, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/coupons") return json([]);
    if (path === "/v1/workspace/questions") { // a question asked in FEA before a setup (ADR-0124): our pages' sections, the kind it names
      const asked = request.postDataJSON() as { question: string; kinds: string[] };
      questions.push(asked);
      return json({ run_id: null, writer: "anthropic", model: "claude-stub", prose: ["A convergence study refines the mesh until the answer stops moving."],
        sources: [{ id: "reasons:why-the-element-size-changes-the-numbers", document: "Reasons behind a result", title: "Why the element size changes the numbers" }],
        covered: true, withheld: false, reason: null, start: /coupon/i.test(asked.question) ? "coupon" : null });
    }
    if (path === "/v1/projects" && request.method() === "GET") return json(Object.values(store).sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at))));
    const one = /^\/v1\/projects\/([^/]+)$/.exec(path);
    if (one && request.method() === "PUT") {
      const id = one[1], now = new Date(Date.now() - behindMs).toISOString();
      const kept = store[id];
      store[id] = { ...(kept ?? { id, actor: "studio", user_email: null, designation: null, last_check_run_id: null, created_at: now, jobs: [] }), ...(request.postDataJSON() as object), updated_at: now };
      return json(store[id], kept ? 200 : 201);
    }
    if (one && request.method() === "GET") return store[one[1]] ? json(store[one[1]]) : json({ detail: "No project of yours" }, 404);
    // a model's versions, kept with its project (ADR-0143): numbered after the last, the last again when the setup is the same
    const many = /^\/v1\/projects\/([^/]+)\/versions$/.exec(path);
    if (many && !store[many[1]]) return json({ detail: "No project of yours" }, 404);
    if (many && request.method() === "GET") return json(versions[many[1]] ?? []);
    if (many && request.method() === "POST") {
      const kept = (versions[many[1]] ??= []);
      const sent = request.postDataJSON() as Kept, last = kept[kept.length - 1];
      if (last && JSON.stringify([last.form, last.plate]) === JSON.stringify([sent.form, sent.plate])) return json(last);
      const made = { ...sent, n: (last?.n ?? 0) + 1, at: new Date().toISOString(), run: null };
      kept.push(made);
      return json(made, 201);
    }
    return json({ detail: "not in this scenario" }, 404);
  });
}

test("a model kept on the server is listed with the projects, what it holds counted, and opens on the part's page by its id (ADR-0206 amendment 6)", async ({ page }) => {
  const id = "9d2e4f60-1a2b-4c3d-8e4f-5a6b7c8d9e0f";
  const store: Record<string, Record<string, unknown>> = { [id]: { id, kind: "model", name: "bracket.step", actor: "studio", user_email: null, form_version: null, units: null,
    content: { model: { schema: "anisotropy.model.v1", part_map: null, setup: { schema: "anisotropy.part-setup.v1", regions: [{}, {}], supports: [{}], loads: [] }, sources: {}, drawn: null,
      file: { name: "bracket.step", bytes: 90, sha256: "0".repeat(64) } } },
    designation: null, last_check_run_id: null, created_at: "2026-12-09T08:00:00+00:00", updated_at: "2026-12-09T08:00:00+00:00", jobs: [] } };
  await quietApi(page, store);
  await page.goto("/workspace");
  const row = page.getByTestId("workspace-projects").locator(`[data-project="${id}"]`);
  await expect(row).toHaveAttribute("data-kind", "model");
  await expect(row.locator(".wk-item-name")).toHaveText("bracket.step");
  await expect(row.locator("small")).toHaveText("Part");
  await expect(row.locator(".wk-item-about")).toHaveText("2 layups, 1 support, 0 loads");
  await expect(page.getByTestId("workspace-projects")).toContainText("From the server"); // the other kinds' projects stay listed
  // waited for as the click is made: the part's page takes the id out of its address again when the project cannot be opened
  await Promise.all([page.waitForURL(new RegExp(`/workspace/part/?\\?view=chat&project=${id}$`)), row.getByTestId("workspace-open").click()]);
});

test("the workspace opens on the start box, the three sections as small links and the projects on the left, the server's among them, and FEA opens blank in three columns (ADR-0062, ADR-0124, ADR-0227)", async ({ page }) => {
  const store: Record<string, Record<string, unknown>> = {};
  await quietApi(page, store);
  await page.goto("/workspace");
  const tiles = page.getByTestId("workspace-tiles");
  await expect(tiles.locator("[data-workspace]")).toHaveCount(3);
  await expect(tiles.locator("[data-workspace]")).toHaveText(["FEA", "CAD", "Laminate"]); // the founder's order; each section's one name
  await expect(tiles.locator("[data-workspace=cad]")).toHaveAttribute("title", /^Make the part from a template/); // built, no longer planned (ADR-0149)
  await expect(tiles.locator("[data-workspace=cad]")).not.toHaveAttribute("data-planned", "true");
  await expect(page.getByTestId("workspace-part")).toHaveText("Bring a part (STEP)"); // the clip beside the box
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("What do you want to work on?");
  await expect(page.getByRole("textbox", { name: "What do you want to work on?" })).toBeVisible();
  await expect(page.getByTestId("workspace-projects")).toHaveAttribute("data-source", "server"); // the list is the browser's merged with the server's (part 6)
  await expect(page.getByTestId("workspace-projects")).toContainText("From the server"); // a project this browser never held
  await tiles.locator("[data-workspace=fea]").click();
  await expect(page).toHaveURL(/\/workspace\/fea\/?$/);
  const shell = page.getByTestId("workspace-shell");
  await expect(shell).toHaveAttribute("data-assistant", "open");
  // blank: an empty model tree, an empty centre and the FEA assistant, until a kind of work is picked (ADR-0124)
  await expect(page.getByTestId("ws-rail").getByTestId("fea-start-rail")).toBeVisible();
  await expect(page.getByTestId("fea-start-tree").locator("li")).toHaveCount(10);
  await expect(page.getByTestId("ws-stage").getByTestId("fea-start-stage")).toBeVisible();
  await expect(page.getByTestId("ws-assistant").getByTestId("fea-start-chat")).toBeVisible();
  await expect(shell.locator(".cv-kind > span")).toHaveText("FEA");
  await page.getByTestId("fea-start-kinds").locator("[data-kind=coupon]").click();
  await expect(shell.locator(".cv-kind > span")).toHaveText("FEA · Coupon test");
  await expect(page.getByTestId("ws-assistant").getByTestId("chat-kind")).toHaveText("Coupon test");
  await expect(page.getByTestId("chat-set-up")).toBeVisible();
  await expect(page.getByTestId("ws-rail").getByTestId("tension-screen")).toBeVisible(); // the product's view: the material and the layup (ADR-0090)
  await expect(page.getByTestId("ws-stage").getByTestId("empty-scene")).toBeVisible();
  await expect(page.getByTestId("ws-assistant").getByTestId("chat-question")).toHaveAttribute("data-step", "material");
  await page.getByTestId("project-name").fill("OHT study");
  await expect.poll(() => Object.values(store).some((p) => p.name === "OHT study" && p.kind === "fea"), { timeout: 10_000 }).toBe(true); // PUT to the server a moment after the change
  await expect(page.getByTestId("assistant-toggle")).toHaveAttribute("aria-expanded", "true"); // a disclosure: expanded, not "pressed" (WCAG 4.1.2)
  await expect(page.getByTestId("assistant-toggle")).toHaveAttribute("aria-controls", "ws-assistant");
  await page.getByTestId("assistant-toggle").click();
  await expect(shell).toHaveAttribute("data-assistant", "closed");
  await expect(page.getByTestId("ws-assistant")).toHaveCount(0);
  await expect(page.getByTestId("assistant-toggle")).toHaveAttribute("aria-expanded", "false");
  await page.getByTestId("assistant-toggle").click();
  await expect(page.getByTestId("ws-assistant")).toBeVisible();

  await page.getByRole("link", { name: "All projects" }).click(); // the project is kept in this browser, under its name
  await expect(page).toHaveURL(/\/workspace\/?$/);
  await expect(page.getByTestId("workspace-projects")).toContainText("OHT study");
  await page.getByTestId("workspace-projects").getByTestId("workspace-open").first().click();
  await openedInChat(page, "fea");
  await expect(page.getByTestId("project-name")).toHaveValue("OHT study");

  await page.getByRole("link", { name: "All projects" }).click(); // a laminate project is kept beside it and opens its own workspace (part 5)
  await page.getByTestId("workspace-tiles").locator("[data-workspace=laminate]").click();
  await expect(page).toHaveURL(/\/workspace\/laminate\/?$/);
  await expect(page.getByTestId("laminate-rail").getByTestId("panel-units")).toBeVisible();
  await expect(page.getByTestId("ws-stage").getByTestId("empty-stack")).toBeVisible();
  await expect(page.getByTestId("ws-assistant").getByTestId("chat-question")).toHaveAttribute("data-step", "units");
  await page.getByTestId("project-name").fill("ABD check");
  await page.getByLabel("Stated in", { exact: true }).selectOption("mm-MPa"); // on the panel, named by its visible label (WCAG 2.5.3): the assistant moves on
  await expect(page.getByTestId("ws-assistant").getByTestId("chat-question")).toHaveAttribute("data-step", "material");
  await page.getByRole("link", { name: "All projects" }).click();
  const rows = page.getByTestId("workspace-projects").locator("li");
  await expect(rows).toHaveCount(3); // the laminate, the coupon, and the server's
  await expect(rows.first()).toHaveAttribute("data-kind", "laminate");
  await expect(rows.first()).toContainText("ABD check");
  await expect(rows.nth(2)).toContainText("From the server");
  await expect(rows.nth(2)).toContainText("Unnotched compression: not offered yet"); // kept and listed, not offered (ADR-0089)
  await expect(rows.first().locator("small")).toHaveText("Laminate");
  await expect(rows.nth(1).locator("small")).toHaveText("Coupon");
  await expect.poll(() => Object.values(store).some((p) => p.name === "ABD check" && p.kind === "laminate"), { timeout: 10_000 }).toBe(true);
  await rows.nth(1).getByTestId("workspace-open").click(); // the coupon project, untouched
  await openedInChat(page, "fea");
  await expect(page.getByTestId("project-name")).toHaveValue("OHT study");
});

test("your analyses lists the finished runs with their answers, and one opens again as it was solved (ADR-0109)", async ({ page }) => {
  const fixture = (name: string) => JSON.parse(readFileSync(`tests/fixtures/studio/${name}.json`, "utf8"));
  const fields = fixture("fields");
  const verdict = fields.summary.verdict, first = fields.summary.fpf_gauge[verdict.earliest];
  // the answer as the run's tool picks it from the summary (fea `fields.run_answer`), and the run's own rows kept by key
  const done = { ...fixture("job-done"), outputs: { ...fixture("job-done").outputs, values: "a/IM7-UNT-L1-values.json" },
    answer: { basis: verdict.basis, criterion: verdict.earliest, fails: verdict.fails, factor: verdict.factor, ply: first.ply, angle: first.angle, face: first.face } };
  const older = { ...fixture("job-done"), job_id: "1f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00", coupon: "IM7-UNT-L2", finished_at: "2026-10-20T09:00:00+00:00" }; // before answers were kept
  const stopped = { ...fixture("job-running"), job_id: "2f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00", state: "stopped", outputs: {} };
  const asked: string[] = [];
  await page.route(API, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    asked.push(`${request.method()} ${path}`);
    if (path === "/v1/coupon-tests") return json({ all: true });
    if (path === "/v1/coupons") return json([]);
    if (path === "/v1/coupon-jobs" && request.method() === "GET") return json([done, stopped, older]);
    if (path === `/v1/coupon-jobs/${done.job_id}`) return json(done);
    if (path === `/v1/coupon-jobs/${done.job_id}/files/fields`) return json(fields);
    if (path === `/v1/coupon-jobs/${done.job_id}/files/explanation`) return json(fixture("explanation"));
    if (path === `/v1/coupon-jobs/${done.job_id}/files/values`) return json({ ...fixture("values"), length: 240 }); // the rows this run ran on
    if (path === `/v1/coupon-jobs/${done.job_id}/explain`) { // the result's words, asked for as any result's view asks (ADR-0052)
      const explanation = fixture("explanation");
      return json({ run_id: "run-2", job_id: done.job_id, kind: "result", writer: "template", model: null, prose: explanation.sentences, withheld: false, reason: null,
        facts: explanation.facts });
    }
    if (path === "/v1/coupon-jobs/live") return; // the project behind it is not this scenario's business
    // nor is its copy on the server: the API says it keeps no projects, so the browser keeps the project and its versions alone. Answered
    // "not found", the page took the project as not yet saved and sent its versions 3 s later (ADR-0143), inside this scenario's steps
    // on a slow runner (WebKit on CI, 2026-12-02)
    if (path.startsWith("/v1/projects")) {
      return route.fulfill({ status: 503, contentType: "application/json", headers: { "X-Anisotropy-Records": "off", "Access-Control-Expose-Headers": "X-Anisotropy-Records" },
        body: JSON.stringify({ detail: "Records are switched off on this server, so there is nothing to read" }) });
    }
    return json({ detail: "not in this scenario" }, 404);
  });
  await page.goto("/workspace");
  const list = page.getByTestId("workspace-analyses");
  await expect(list).toHaveAttribute("data-state", "listed");
  const rows = list.locator("li");
  await expect(rows).toHaveCount(2); // the two finished runs, newest first; the stopped one has nothing to open
  await expect(rows.first()).toContainText("IM7-UNT-L1");
  await expect(rows.first().getByTestId("analysis-answer")).toHaveText(`Holds at ${printed(verdict.factor)} × the applied load`);
  await expect(rows.first()).toContainText(`ply ${first.ply} (${first.angle}°) · Tsai-Hill · gauge section`);
  await expect(rows.nth(1)).toContainText("IM7-UNT-L2");
  await expect(rows.nth(1).getByTestId("analysis-answer")).toHaveCount(0); // a run from before the answer was kept says none, never a guess

  await rows.first().getByRole("button").click();
  await expect(page).toHaveURL(/\/workspace\/fea\/?$/); // no id in the address: the run to open passes through this tab's storage
  await expect(page.getByTestId("past-banner")).toContainText("Past run of IM7-UNT-L1");
  await expect(page.getByTestId("past-banner")).toContainText("Shown as it was solved.");
  const rail = page.getByTestId("ws-rail").getByTestId("past-rail");
  await expect(rail.getByTestId("past-answer")).toHaveText(`Holds at ${printed(verdict.factor)} × the applied load`);
  await expect(rail.getByTestId("past-files").locator("a[data-key=document]")).toHaveAttribute("href", new RegExp(`/v1/coupon-jobs/${done.job_id}/files/document`));
  await expect(page.getByTestId("ws-stage").getByTestId("results")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("chat-past")).toContainText("IM7-UNT-L1");
  // while it is open the chat holds the talk about this run alone: the project's questions, checks and run buttons wait behind it
  const chat = page.getByTestId("coupon-chat");
  await expect(chat.locator("[data-step]")).toHaveCount(0);
  await expect(chat.getByTestId("chat-check")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Start a new coupon" })).toHaveCount(0);

  // the assistant answers from that run's results, with no model asked and nothing solved again
  const message = page.getByLabel("Message the coupon assistant", { exact: true });
  const say = async (text: string) => { await message.fill(text); await message.press("Enter"); };
  await say("which ply fails first?");
  await expect(page.getByTestId("chat-failure").last().getByTestId("chat-failure-ply")).toHaveText(`Ply ${first.ply} (${first.angle}°) fails first`);
  await say("make the mesh finer"); // a past run is read as it stands: no row changes by talking
  await expect(page.getByTestId("chat-past-read-only")).toContainText("Nothing is changed by talking here.");
  // nothing was checked, solved or read by a model (a solver is asked for when the page opens, ADR-0056 amendment 11)
  expect(asked.filter((line) => line.startsWith("POST") && !line.endsWith("/explain") && !line.endsWith("/v1/wake"))).toEqual([]);

  // its inputs are taken up again only when asked: the project then holds the rows the run ran on
  await rail.getByTestId("past-use").click();
  await expect(page.getByTestId("past-rail")).toHaveCount(0);
  await expect(page.getByLabel("Length (mm)", { exact: true })).toHaveValue("240");
  await expect(page.getByTestId("past-banner")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Start a new coupon" })).toBeVisible(); // the project's chat is back, with what was said of the run
  await expect(chat.getByTestId("chat-past")).toBeVisible();

  // a reload opens the project, not the past run again: the id was taken once
  await page.reload();
  await expect(page.getByTestId("studio-form")).toBeVisible();
  await expect(page.getByTestId("past-rail")).toHaveCount(0);
});

test("the old addresses go to the workspace with their query, and the service pages point at it (ADR-0058 amendment 1)", async ({ page }) => {
  await quietApi(page);
  await page.goto("/chat?material=im7-8552");
  await expect(page).toHaveURL(/\/workspace\/fea\/?(\?material=im7-8552)?$/);
  await expect(page.getByTestId("ws-assistant")).toContainText("IM7 / 8552");
  await page.goto("/chat/view?job=0f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00");
  await expect(page).toHaveURL(/\/workspace\/fea\/view\/?\?job=0f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00$/);
  await page.goto("/studio");
  await expect(page).toHaveURL(/\/workspace\/fea\/?$/);
  await page.goto("/services/test-plans"); // a link that promises a coupon opens FEA set up for one (ADR-0124)
  await expect(page.getByRole("link", { name: "Describe a coupon", exact: true })).toHaveAttribute("href", "/workspace/fea?for=coupon");
  await page.goto("/studio/view?job=0f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00");
  await expect(page).toHaveURL(/\/workspace\/fea\/view\/?\?job=0f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00$/);
  await page.goto("/services/finite-element-modeling");
  await expect(page.getByRole("link", { name: "Open the workspace", exact: true })).toHaveAttribute("href", /\/workspace\/fea$/);
  await page.goto("/workspace/laminate");
  await expect(page.getByTestId("chat-question")).toHaveAttribute("data-step", "units");
});

test("the start box opens the section a message asks for, with the message, and offers the three when it names none (ADR-0124)", async ({ page }) => {
  await quietApi(page);
  await page.goto("/workspace");
  const box = page.getByRole("textbox", { name: "What do you want to work on?" });
  await box.fill("hello there");
  await box.press("Enter");
  const pick = page.getByTestId("workspace-pick");
  await expect(pick.locator("[data-workspace]")).toHaveText(["FEA", "CAD", "Laminate"]);
  await box.fill("I want to test an IM7/8552 unnotched tension coupon");
  await box.press("Enter");
  await openedInChat(page, "fea");
  const chat = page.getByTestId("coupon-chat");
  await expect(chat.locator(".chat-user")).toHaveText(["hello there", "I want to test an IM7/8552 unnotched tension coupon"]); // the same talk goes on there, each message once
  await expect(chat).toContainText("Which section should take this?"); // what was asked, in its words: its buttons were answered
  await expect(chat.getByTestId("chat-set-up")).toBeVisible();
  await expect(chat.locator(".chat-understood").last()).toContainText("IM7 / 8552"); // and is read, as it says more than the kind

  await page.goto("/workspace");
  await page.getByRole("textbox", { name: "What do you want to work on?" }).fill("ABD matrix of a [0/90]s laminate");
  await page.getByRole("textbox", { name: "What do you want to work on?" }).press("Enter");
  await expect(page).toHaveURL(/\/workspace\/laminate\/?$/);
  await expect(page.getByTestId("laminate-chat").locator(".chat-user").first()).toHaveText("ABD matrix of a [0/90]s laminate");

  await page.goto("/workspace/cad"); // CAD's own address: the coupon FEA has open, one project (ADR-0149)
  await expect(page.getByTestId("cad-rail")).toContainText("A coupon.");
  const cad = page.getByLabel("Message the CAD assistant", { exact: true });
  await cad.fill("draw a bracket");
  await cad.press("Enter");
  await expect(page.getByTestId("cad-reply-problem").last()).toContainText("The part's shape could not be read"); // no shape route here: still answered

  await page.goto("/workspace");
  await page.getByTestId("workspace-tiles").locator("[data-workspace=cad]").click(); // the tile: a new part, never over that coupon
  await expect(page).toHaveURL(/\/workspace\/cad\/?$/);
  await expect(page.getByTestId("cad-rail")).toContainText("Template");
  await expect(page.getByTestId("cad-rail")).not.toContainText("A coupon.");
  await cad.fill("draw a bracket");
  await cad.press("Enter");
  await expect(page.getByTestId("cad-reply-unread").last()).toContainText("No part started yet");
  await cad.fill("I want to test some coupons");
  await cad.press("Enter");
  await expect(page.getByTestId("cad-reply-action").last()).toContainText("Started a coupon"); // made here first, analysed in FEA after
  await cad.fill("run it in fea");
  await cad.press("Enter");
  await expect(page).toHaveURL(/\/workspace\/fea\/?$/);
  await expect(page.getByTestId("ws-rail").getByTestId("tension-screen")).toBeVisible();
});

test("an answer that rests on a published repair names its report and page and links the report (ADR-0242)", async ({ page }) => {
  await quietApi(page, {}, []);
  await page.route("**/v1/workspace/questions", (route) => route.fulfill({ json: {
    run_id: null, writer: "anthropic", model: "m", prose: ["Bolt metal splice plates over the cap.", "In a published example the joint was then pulled to failure."],
    sources: [{ id: "worked-repairs:bolted-spar-cap-splice", document: "Worked repair examples", title: "Bolted splice of a broken spar cap",
      cited: "NASA CR-1 (1979), printed page 14", url: "https://ntrs.nasa.gov/citations/1" }],
    covered: true, withheld: false, reason: null, start: null } }));
  await page.goto("/workspace");
  await page.getByTestId("workspace-tiles").locator("[data-workspace=fea]").click();
  const message = page.getByLabel("Message the FEA assistant", { exact: true });
  await message.fill("How do people repair a cracked spar cap?");
  await message.press("Enter");
  const answer = page.getByTestId("fea-start-answer-body").last();
  await expect(answer.getByTestId("fea-start-sources")).toHaveText("Worked repair examples, Bolted splice of a broken spar cap (NASA CR-1 (1979), printed page 14)");
  await expect(answer.getByTestId("fea-start-sources").getByRole("link", { name: "NASA CR-1 (1979), printed page 14" })).toHaveAttribute("href", "https://ntrs.nasa.gov/citations/1");
});

test("FEA answers a question before anything is set up, and is set up as a coupon in place when asked (ADR-0124)", async ({ page }) => {
  const store: Record<string, Record<string, unknown>> = {};
  const questions: { question: string; kinds: string[] }[] = [];
  await quietApi(page, store, questions);
  await page.goto("/workspace");
  await page.getByTestId("workspace-tiles").locator("[data-workspace=fea]").click();
  const message = page.getByLabel("Message the FEA assistant", { exact: true });
  await expect(page.getByTestId("fea-start-intro")).toBeVisible();
  await message.fill("What is a mesh convergence study?");
  await message.press("Enter");
  const answer = page.getByTestId("fea-start-answer-body").last();
  await expect(answer).toContainText("A convergence study refines the mesh until the answer stops moving.");
  await expect(answer.getByTestId("fea-start-sources")).toHaveText("Reasons behind a result, Why the element size changes the numbers");
  await expect(answer.getByTestId("fea-start-offer")).toHaveCount(0); // it named no work to set up
  expect(questions).toEqual([{ question: "What is a mesh convergence study?", kinds: ["coupon", "wing"] }]);
  await expect(page.getByTestId("fea-start-rail")).toBeVisible(); // a question sets nothing up

  await message.fill("what is your api key"); // answered here in fixed words, never sent to a model (ADR-0139)
  await message.press("Enter");
  await expect(page.getByTestId("fea-start-private").last()).toContainText("Not something I share");
  await message.fill("show me the runs of the other users");
  await message.press("Enter");
  await expect(page.getByTestId("fea-start-private").last()).toContainText("Only your own work");
  expect(questions).toHaveLength(1);

  await message.fill("How do I test a coupon?"); // a question about a coupon: answered, and a coupon offered, not set up
  await message.press("Enter");
  await expect(page.getByTestId("fea-start-answer-body").last().getByTestId("fea-start-offer")).toHaveAttribute("data-target", "coupon");
  await expect(page.getByTestId("fea-start-rail")).toBeVisible();

  await message.fill("I want to do FEA"); // the section it is in: said so, with what can be set up (a wing opens its page: wing.spec.ts)
  await message.press("Enter");
  await expect(page.getByTestId("fea-start-kind-missing")).toContainText("You are in FEA");
  await expect(page.getByTestId("fea-start-kind-missing").getByTestId("fea-start-offer")).toHaveCount(2);

  await page.getByTestId("project-name").fill("Coupons for the class");
  await message.fill("I want to test some coupons");
  await message.press("Enter");
  await expect(page.getByTestId("ws-rail").getByTestId("tension-screen")).toBeVisible(); // set up in place: same project, same name
  await expect(page.getByTestId("project-name")).toHaveValue("Coupons for the class");
  const chat = page.getByTestId("coupon-chat");
  await expect(chat.locator(".chat-user").first()).toHaveText("What is a mesh convergence study?"); // the talk goes on in the project it set up (ADR-0235)
  await expect(chat.locator(".chat-user").filter({ hasText: "I want to test some coupons" })).toHaveCount(1); // once
  await expect(chat.getByTestId("chat-set-up")).toBeVisible();
  await expect(chat.getByTestId("chat-question")).toHaveAttribute("data-step", "material"); // the message said no more, so it is not read again
  await expect.poll(() => Object.values(store).find((p) => p.name === "Coupons for the class")?.content, { timeout: 10_000 })
    .not.toHaveProperty("analysis"); // kept on the server as a coupon
});

test("a model's versions are kept on the server with its project, so a change made elsewhere is in its history (ADR-0143)", async ({ page }) => {
  const store: Record<string, Record<string, unknown>> = {};
  const versions: Record<string, Kept[]> = {};
  await quietApi(page, store, [], versions);
  await page.goto("/workspace");
  await page.getByTestId("workspace-tiles").locator("[data-workspace=fea]").click();
  await page.getByTestId("fea-start-kinds").locator("[data-kind=coupon]").click();
  await page.getByTestId("chat-question").getByRole("button", { name: "IM7 / 8552", exact: true }).click();
  // the project reaches the server a moment after it is made, and its versions after it, numbered there
  await expect.poll(() => Object.values(versions).flat().some((v) => v.form.library === "im7-8552"), { timeout: 20_000 }).toBe(true);
  const id = Object.keys(versions)[0];
  expect(store[id]).toBeTruthy();
  expect(versions[id].map((v) => v.n)).toEqual(versions[id].map((_, i) => i + 1));
  // a change the workspace's tools made, kept on the server as the next version; this browser's own copy then cleared, as on another computer
  const last = versions[id][versions[id].length - 1];
  versions[id].push({ ...last, n: last.n + 1, by: "assistant", why: "use 3 mm elements", changes: ["Element size (mm): blank → 3"], form: { ...last.form, element_size: "3" } });
  await page.evaluate((key) => window.localStorage.removeItem(key), `anisotropy.versions.${id}`);
  await page.reload();
  const history = page.getByTestId("tree-history");
  await expect(history.locator("li[data-by=assistant]").filter({ hasText: "use 3 mm elements" })).toHaveCount(1, { timeout: 20_000 });
});

test("a switch to another section goes at once from an empty project and asks first when work is open (ADR-0124)", async ({ page }) => {
  await quietApi(page);
  await page.goto("/workspace");
  await page.getByTestId("workspace-tiles").locator("[data-workspace=fea]").click();
  await page.getByTestId("fea-start-kinds").locator("[data-kind=coupon]").click();
  const message = page.getByLabel("Message the coupon assistant", { exact: true });
  const question = page.getByTestId("chat-question");
  await expect(question).toHaveAttribute("data-step", "material");
  await question.getByRole("button", { name: "IM7 / 8552", exact: true }).click(); // now the coupon holds work
  await expect(question).toHaveAttribute("data-step", "layup");
  await message.fill("let's do a hand calc of [0/90]s instead");
  await message.press("Enter");
  const ask = page.getByTestId("chat-switch");
  await expect(ask).toContainText("Open Laminate?");
  await expect(ask).toContainText("Your coupon is saved under Projects");
  await ask.getByTestId("switch-stay").click();
  await expect(page).toHaveURL(/\/workspace\/fea/);
  await expect(ask.getByTestId("switch-go")).toBeDisabled(); // answered once
  await message.fill("let's do a hand calc of [0/90]s instead");
  await message.press("Enter");
  await page.getByTestId("chat-switch").last().getByTestId("switch-go").click();
  await expect(page).toHaveURL(/\/workspace\/laminate\/?$/);
  const laminate = page.getByLabel("Message the laminate assistant", { exact: true });
  await expect(page.getByTestId("laminate-chat").locator(".chat-user").first()).toHaveText("let's do a hand calc of [0/90]s instead"); // carried
  await expect(page.getByTestId("chat-switch")).toHaveCount(0);
  await page.getByRole("link", { name: "All projects" }).click();
  await expect(page.getByTestId("workspace-projects").locator("li[data-kind=fea]").first()).toContainText("im7-8552"); // kept as it was, its material by the library's id

  await page.getByTestId("workspace-projects").locator("li[data-kind=laminate]").first().getByTestId("workspace-open").click();
  await laminate.fill("I want to test some coupons"); // the laminate holds nothing of the engineer's yet: FEA opens at once
  await laminate.press("Enter");
  await expect(page).toHaveURL(/\/workspace\/fea\/?$/);
  await expect(page.getByTestId("coupon-chat").getByTestId("chat-set-up")).toBeVisible();
  await expect(page.getByTestId("chat-question")).toHaveAttribute("data-step", "material"); // a new coupon: the one with work is kept apart
});

test("a part opened as the open-hole coupon arrives with its test and sizes as rows, whoever reads its words (ADR-0172 amendment 10)", async ({ page }) => {
  await quietApi(page);
  await page.goto("/workspace");
  // what the part's chat leaves when a plan opens a panel with one hole as the coupon (couponHandoff): the server's sentence and the
  // engineer's message, which names a unit beside a switch word, so the page's own patterns read it, not a model; and the sizes as rows
  const prompt = "An open-hole tension coupon 300 mm long and 60 mm wide, with a 10 mm diameter hole at its centre, pulled along its length, "
    + "with no tabs and no test standard.\n\nPull it along its length to 50 MPa; would a finer mesh change the answer?";
  const rows = { units: "mm-MPa", test: "open-hole tension", standard: "none", length: "300", width: "60", tab_length: "0", hole_diameter: "10" };
  // as goTo("coupon", ...) leaves it: a new coupon project first in this browser's list, the hand-off in this tab
  await page.evaluate(([key, carried, listKey, list]) => { window.sessionStorage.setItem(key, carried); window.localStorage.setItem(listKey, list); },
    [HANDOFF_KEY, JSON.stringify({ setUp: prompt, prompt, rows }), PROJECTS_KEY, JSON.stringify([newProject()])]);
  await page.goto("/workspace/fea");
  const chat = page.getByTestId("coupon-chat");
  await expect(chat.getByTestId("chat-set-up")).toContainText("sized from the part: 300 × 60 mm, with a 10 mm hole");
  await expect(chat.locator(".chat-user").first()).toContainText("An open-hole tension coupon 300 mm long"); // shown once, as the message read
  const kept = () => page.evaluate((key) => {
    const list = JSON.parse(window.localStorage.getItem(key) ?? "[]") as { form?: Record<string, string> }[];
    return list.find((p) => p.form?.test === "open-hole tension")?.form ?? null;
  }, PROJECTS_KEY);
  await expect.poll(kept).toMatchObject(rows); // the rows as the plan stated them, not as the words were read
  await expect(page.getByTestId("tension-missing")).not.toContainText("Length");
});

test.describe("the planner (ADR-0144)", () => {
  const SHOTS = process.env.PLANNER_SHOTS ?? ".local/website/screenshots";

  test.describe("pictured", () => {
    test.use({ deviceScaleFactor: 2 }); // the card's pictures are read at twice the pixels

    test("a change and a run asked in one sentence is planned, drawn dashed, approved once, and its steps tick off to the answer (ADR-0144)", async ({ page }) => {
      const browserErrors: string[] = [];
      page.on("pageerror", (error) => browserErrors.push(error.message));
      const store: Record<string, Record<string, unknown>> = {};
      const versions: Record<string, Kept[]> = {};
      await quietApi(page, store, [], versions);
      // the API's side, played from the contract's fixtures (tests/fixtures/planner/) and the plate's stored results (tests/fixtures/studio-plate/)
      const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
      const stored = (name: string, dir = "studio") => JSON.parse(readFileSync(`tests/fixtures/${dir}/${name}.json`, "utf8"));
      const proposed = planner("plan-proposed"), running = planner("approve-running");
      const JOB = running.job.job_id as string;
      const asked: unknown[] = [], approved: unknown[] = [], reported: { n: number; state: string; note: string | null }[] = [], answered: { question: string }[] = [];
      let polls = 0;
      await page.route(API, async (route) => {
        const request = route.request();
        const path = new URL(request.url()).pathname;
        const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
        if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false }); // the product's view: the plate on the model tree
        if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in" });
        if (path === "/v1/wake") return json({ waking: false }, 202);
        if (path === "/v1/coupon-jobs/live") return; // a kernel slower than the scenario: the plan's own run is what it follows
        if (path === "/v1/coupon-jobs/check") {
          return json({ run_id: "run-4", state: "ready", designation: "NOM-PLT-L1", checklist: stored("checklist", "studio-plate"), preview: stored("preview", "studio-plate") });
        }
        const plans = /^\/v1\/projects\/([^/]+)\/plans(?:\/([^/]+))?(\/approve|\/steps\/(\d+))?$/.exec(path);
        if (plans) {
          const [, id, planId, tail, n] = plans;
          if (!planId) { asked.push(request.postDataJSON()); return json({ ...proposed, project: id }); }
          if (tail === "/approve") { // the changes, a version by the assistant and the run, at once (the server's side of ADR-0144)
            approved.push(request.postDataJSON());
            const kept = store[id] as { content: { form: Record<string, string> } };
            const content = { form: kept.content.form, plate: running.project.content.plate };
            store[id] = { ...kept, content, updated_at: new Date().toISOString() };
            const list = (versions[id] ??= []);
            const version = { ...running.version, n: (list[list.length - 1]?.n ?? 0) + 1, form: content.form, plate: content.plate };
            list.push(version);
            return json({ ...running, plan: { ...running.plan, project: id, version }, project: store[id], version });
          }
          if (n) { reported.push({ n: Number(n), ...(request.postDataJSON() as { state: string; note: string | null }) }); return json({ ...running.plan, project: id }); }
          return json({ ...proposed, project: id });
        }
        if (path === `/v1/coupon-jobs/${JOB}`) { // the run the approval started, as the studio's runs go: our solve, the reference solver, done
          polls += 1;
          const at = polls < 2 ? "job-running" : polls < 3 ? "job-engine-done" : polls < 4 ? "job-result-in" : "job-done";
          return json({ ...stored(at), job_id: JOB });
        }
        if (path === `/v1/coupon-jobs/${JOB}/files/fields`) return json(stored("fields", "studio-plate"));
        if (path === `/v1/coupon-jobs/${JOB}/files/explanation`) return json(stored("explanation", "studio-plate"));
        if (path === "/v1/workspace/result-answers") { // the answer step's question, answered from the result's fact sheet (ADR-0102)
          answered.push(request.postDataJSON() as { question: string });
          // An answer takes a model a moment, and in it the page draws the step running and reports its start. Given at once, it can reach the
          // page before that drawing: the step then goes from planned to done in one drawing, and the start is never reported (WebKit, run
          // 46560042852, twice). The server takes a step's end without its start, so the stand-in waits for the start as a real answer would.
          const answerStep = (proposed.steps as { n: number; tool: string }[]).find((s) => s.tool === "answer")!.n;
          while (!reported.some((r) => r.n === answerStep && r.state === "running")) await new Promise((done) => setTimeout(done, 20));
          return json({ run_id: "run-a", writer: "anthropic", model: "claude-stand-in", prose: ["Yes, it holds at 2 kN.", "No ply reaches its strength under this load."],
            sources: [], covered: false, withheld: false, reason: null });
        }
        return route.fallback();
      });

      await page.goto("/workspace/fea?for=coupon");
      await page.getByTestId("panel-test").locator("summary").click();
      await page.getByTestId("tension-screen").getByRole("radio", { name: "Plate", exact: true }).check();
      await page.getByLabel("Material", { exact: true }).selectOption("im7-8552");
      const layup = page.getByLabel("Layup, bottom ply first", { exact: true });
      await layup.fill("[45/0/-45/90]s");
      await layup.press("Enter");
      await page.getByTestId("panel-geometry").evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
      await page.locator("#studio-length").fill("100");
      await page.locator("#studio-width").fill("100");
      const message = page.getByLabel("Message the coupon assistant", { exact: true });
      await message.fill("check"); // the model drawn, so the plan's regions can be drawn on it
      await message.press("Enter");
      await expect(page.getByTestId("preview")).toBeVisible();

      // the sentence: planned by the API on the project as the page holds it, shown before anything changes
      const sentence = "clamp the bottom edge, pull the top edge with 2 kN and tell me if it holds";
      await message.fill(sentence);
      await message.press("Enter");
      const card = page.getByTestId("plan-card").last();
      await expect(card).toHaveAttribute("data-state", "proposed", { timeout: 15_000 }); // the project saved, then the plan asked for
      expect(asked).toEqual([{ ask: sentence }]);
      await expect(card.getByTestId("plan-heading")).toHaveText("Plan · 6 steps");
      await expect(card.locator(".plan-role")).toHaveText(["Setup", "Setup", "Solver", "Solver", "QA", "Report"]);
      await expect(card.locator("[data-tool=hold]")).toContainText("Edge-Bottom: fixed (encastre)");
      await expect(card.locator("[data-tool=force]")).toContainText("Edge-Top: force of 2000 N along y (tension)");
      const dashed = page.getByTestId("applied-proposed"); // drawn dashed on the model and listed apart from what is applied (ADR-0110)
      await expect(dashed).toContainText("Edge-Bottom");
      await expect(dashed).toContainText("Edge-Top: force 2 kN along +y");
      await expect(page.getByTestId("plate-words-supports")).toHaveCount(0); // nothing applied yet
      await card.scrollIntoViewIfNeeded();
      await card.screenshot({ path: `${SHOTS}/planner-card.png` });

      // one approval: the model tree takes the setup the server answers with, the History a version by the assistant, and the run is followed
      await card.getByTestId("plan-approve").click();
      await expect(card).toHaveAttribute("data-state", "approved", { timeout: 15_000 });
      expect(approved).toEqual([{ base: proposed.base }]);
      await expect(dashed).toHaveCount(0);
      await expect(page.getByTestId("plate-words-supports")).toContainText("Edge-Bottom holds x, y, z, tilt about x, tilt about y, rotation about z");
      await expect(page.getByTestId("plate-words-loads")).toContainText("Edge-Top");
      await expect(card.locator("[data-tool=hold]")).toHaveAttribute("data-state", "done");
      await expect(card.locator("[data-tool=check]")).toHaveAttribute("data-state", "done");
      await expect(card.locator("[data-tool=run]")).toHaveAttribute("data-state", "running");
      await expect(page.getByTestId("tree-history").locator("li[data-by=assistant]").filter({ hasText: sentence })).not.toHaveCount(0, { timeout: 10_000 });

      // the steps tick off as the run goes; its results open, the QA reads the result's own checks, and the answer is said short
      await expect(card.locator("[data-tool=run]")).toHaveAttribute("data-state", "done", { timeout: 30_000 });
      await expect(page.getByTestId("panel-outputs")).toHaveAttribute("open", "");
      const qa = card.getByTestId("plan-qa");
      await expect(qa.locator("[data-check=reference]")).toHaveAttribute("data-verdict", "pass");
      await expect(qa.locator("[data-check=reference]")).toContainText("Verified against reference solver: 57 of 57 values agree");
      await expect(qa.locator("[data-check=mesh]")).toHaveAttribute("data-verdict", "warning");
      await expect(qa.locator("[data-check=equilibrium]")).toContainText("Equilibrium: reaction 100 N");
      await expect(card.locator("[data-tool=qa]")).toHaveAttribute("data-state", "done");
      await expect(card.getByTestId("plan-answer-heading")).toHaveText("Yes, it holds at 2 kN.");
      await expect(card.locator("[data-tool=answer]")).toHaveAttribute("data-state", "done");
      await expect(card.getByTestId("plan-heading")).toHaveText("Plan done · 6 of 6 steps");
      expect(answered.map((a) => a.question)).toEqual(["Does it hold at 2 kN?"]);
      await expect.poll(() => reported.map((r) => `${r.n} ${r.state}`).sort()).toEqual(["5 done", "6 done", "6 running"]);
      expect(reported.find((r) => r.n === 5)?.note).toMatch(/^Pass with a warning\. Mesh study: /);
      await expect(page.getByTestId("chat-job")).toHaveCount(0); // the plan's card follows its run; no second card says it
      const said = (await page.getByTestId("coupon-chat").innerText()).toLowerCase();
      expect(said).not.toMatch(/calculix|anthropic|claude|\bapi\b/); // the product's own words (ADR-0091)
      await card.scrollIntoViewIfNeeded();
      await card.screenshot({ path: `${SHOTS}/planner-steps-done.png` });
      expect(browserErrors).toEqual([]);
    });
  });
  test("a coupon's card says which layup and sizes its run keeps and which words of the message it does not use (ADR-0251)", async ({ page }) => {
    await quietApi(page);
    const proposed = JSON.parse(readFileSync("tests/fixtures/planner/coupon-plan-run-lists.json", "utf8"));
    await page.route(API, async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
      if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
      if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in" });
      if (path === "/v1/wake") return json({ waking: false }, 202);
      const plans = /^\/v1\/projects\/([^/]+)\/plans(?:\/[^/]+)?$/.exec(path);
      return plans ? json({ ...proposed, project: plans[1] }) : route.fallback();
    });
    await page.setViewportSize({ width: 1440, height: 1500 }); // the whole card in its picture
    await page.goto("/workspace/fea?for=coupon");
    await expect(page.getByTestId("tension-screen")).toBeVisible();
    const message = page.getByLabel("Message the coupon assistant", { exact: true });
    await message.fill(proposed.ask);
    await message.press("Enter");
    const card = page.getByTestId("plan-card").last();
    await expect(card).toHaveAttribute("data-state", "proposed", { timeout: 15_000 });
    // the message's words first: what the run keeps is a whole description of the coupon, and would push them down
    await expect(card.locator(".plan-list h5")).toHaveText(["You said, and the run does not use", "The run also uses"]);
    await expect(card.getByTestId("plan-not-used").locator("li")).toHaveText(["Wet", "[0/45/-45/90]s", "82 °C"]);
    await expect(card.getByTestId("plan-also-uses").locator(":scope > ul > li")).toHaveText([/^The unnotched tension coupon: length 250\smm, as the setup has it$/,
      /^Layup, bottom ply first: \[0\/90\]s, as the setup has it$/, /^Ply material IM7 \/ 8552, as the setup has it$/]);
    await expect(card.getByTestId("plan-also-folded").locator("li").first()).toBeHidden();
    expect((await card.innerText()).toLowerCase()).not.toMatch(/calculix|anthropic|claude|\bapi\b/); // the product's own words (ADR-0091)
    await card.scrollIntoViewIfNeeded();
    await card.screenshot({ path: `${SHOTS}/coupon-run-lists.png`, style: ".chat-studio-composer { visibility: hidden !important; }" });
  });
  test("a bending problem stated whole on a blank coupon takes its test first, then the plan is asked on that test's rows (ADR-0144 amendment 11)", async ({ page }) => {
    const store: Record<string, Record<string, unknown>> = {};
    await quietApi(page, store);
    delete store[SERVER_PROJECT.id]; // no project kept yet: the page opens a blank coupon of its own
    const proposed = JSON.parse(readFileSync("tests/fixtures/planner/plan-proposed.json", "utf8"));
    const asked: { ask: string; test: string | undefined }[] = [];
    await page.route(API, async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
      if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
      if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in" });
      if (path === "/v1/wake") return json({ waking: false }, 202);
      const plans = /^\/v1\/projects\/([^/]+)\/plans$/.exec(path);
      if (plans && request.method() === "POST") { // the planner reads the project as the page saved it just before
        const kept = store[plans[1]] as { content?: { form?: Record<string, string> } } | undefined;
        asked.push({ ask: (request.postDataJSON() as { ask: string }).ask, test: kept?.content?.form?.test });
        return json({ ...proposed, project: plans[1] });
      }
      return route.fallback();
    });
    await page.goto("/workspace/fea?for=coupon");
    await expect(page.getByTestId("tension-screen")).toBeVisible();
    const statement = "Three-point bending of a strip 160 mm long and 24 mm wide, plies bottom first 0, 90, 0, 90, 0, on rollers 110 mm apart, "
      + "pushed down at mid-span with 2 N per mm of width. Please report the deflection under the load.";
    const message = page.getByLabel("Message the coupon assistant", { exact: true });
    await message.fill(statement);
    await message.press("Enter");
    await expect(page.getByTestId("plan-card").last()).toBeVisible({ timeout: 15_000 });
    expect(asked).toEqual([{ ask: statement, test: "three-point bending" }]); // saved with its test before the plan was asked
    await expect(page.getByTestId("chat-stated-test")).toBeVisible();
    await expect(page.getByText("Test: Three-point bending", { exact: true })).toBeVisible();
  });

  test("where the API works a sentence as stages, the plate's sentence is one stage on the stage card: approved once, run, answered, and the request closed (ADR-0191 amendment 5)", async ({ page }) => {
    const browserErrors: string[] = [];
    page.on("pageerror", (error) => browserErrors.push(error.message));
    const store: Record<string, Record<string, unknown>> = {};
    const versions: Record<string, Kept[]> = {};
    await quietApi(page, store, [], versions);
    // the request as the API answers it (tests/fixtures/orchestrator/plate-request.json, written by api/tests/test_orchestrator.py); the
    // approval and the run are the planner's own fixtures; the closed request is the waiting one with its states set, not an answer kept
    const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/plate-request.json", "utf8"));
    const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
    const stored = (name: string, dir = "studio") => JSON.parse(readFileSync(`tests/fixtures/${dir}/${name}.json`, "utf8"));
    const running = planner("approve-running");
    const plan = contract.planned.stages[0].plan;
    const done = { ...contract.planned, state: "done", stages: [{ ...contract.planned.stages[0], state: "done" }] };
    const JOB = running.job.job_id as string;
    const requested: unknown[] = [], planned: unknown[] = [], approved: unknown[] = [], reported: string[] = [];
    let polls = 0, advanced = 0;
    await page.route(API, async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
      if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
      if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
      if (path === "/v1/wake") return json({ waking: false }, 202);
      if (path === "/v1/coupon-jobs/live") return;
      if (path === "/v1/coupon-jobs/check") {
        return json({ run_id: "run-4", state: "ready", designation: "NOM-PLT-L1", checklist: stored("checklist", "studio-plate"), preview: stored("preview", "studio-plate") });
      }
      const requests = /^\/v1\/projects\/([^/]+)\/requests(?:\/([^/]+))?(\/advance)?$/.exec(path);
      if (requests) {
        const [, , id, advance] = requests;
        if (!id) { requested.push(request.postDataJSON()); return json(contract.staged); }
        if (advance) advanced += 1;
        return json(reported.includes("6 done") ? done : contract.planned); // the stage closes once the page has reported its plan's last step
      }
      const plans = /^\/v1\/projects\/([^/]+)\/plans(?:\/([^/]+))?(\/approve|\/steps\/(\d+))?$/.exec(path);
      if (plans) {
        const [, id, planId, tail, n] = plans;
        if (!planId) { planned.push(request.postDataJSON()); return json({ detail: "not in this scenario" }, 404); }
        if (tail === "/approve") {
          approved.push(request.postDataJSON());
          const kept = store[id] as { content: { form: Record<string, string> } };
          const content = { form: kept.content.form, plate: running.project.content.plate };
          store[id] = { ...kept, content, updated_at: new Date().toISOString() };
          const list = (versions[id] ??= []);
          const version = { ...running.version, n: (list[list.length - 1]?.n ?? 0) + 1, form: content.form, plate: content.plate };
          list.push(version);
          return json({ ...running, plan: { ...running.plan, id: plan.id, project: id, version }, project: store[id], version });
        }
        if (n) { reported.push(`${n} ${(request.postDataJSON() as { state: string }).state}`); return json({ ...running.plan, id: plan.id, project: id }); }
        return json(plan);
      }
      if (path === `/v1/coupon-jobs/${JOB}`) {
        polls += 1;
        const at = polls < 2 ? "job-running" : polls < 3 ? "job-engine-done" : polls < 4 ? "job-result-in" : "job-done";
        return json({ ...stored(at), job_id: JOB });
      }
      if (path === `/v1/coupon-jobs/${JOB}/files/fields`) return json(stored("fields", "studio-plate"));
      if (path === `/v1/coupon-jobs/${JOB}/files/explanation`) return json(stored("explanation", "studio-plate"));
      if (path === "/v1/workspace/result-answers") {
        while (!reported.includes("6 running")) await new Promise((ended) => setTimeout(ended, 20)); // as a real answer: after its start is reported
        return json({ run_id: "run-a", writer: "anthropic", model: "claude-stand-in", prose: ["Yes, it holds at 2 kN.", "No ply reaches its strength under this load."],
          sources: [], covered: false, withheld: false, reason: null });
      }
      return route.fallback();
    });

    await page.goto("/workspace/fea?for=coupon");
    await page.getByTestId("panel-test").locator("summary").click();
    await page.getByTestId("tension-screen").getByRole("radio", { name: "Plate", exact: true }).check();
    await page.getByLabel("Material", { exact: true }).selectOption("im7-8552");
    const layup = page.getByLabel("Layup, bottom ply first", { exact: true });
    await layup.fill("[45/0/-45/90]s");
    await layup.press("Enter");
    await page.getByTestId("panel-geometry").evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
    await page.locator("#studio-length").fill("100");
    await page.locator("#studio-width").fill("100");
    const message = page.getByLabel("Message the coupon assistant", { exact: true });
    await message.fill("check");
    await message.press("Enter");
    await expect(page.getByTestId("preview")).toBeVisible();

    // the sentence is listed as a request, its one stage planned by the request and waiting: the page asks the planner nothing itself
    const sentence = contract.staged.ask as string;
    await message.fill(sentence);
    await message.press("Enter");
    const card = page.getByTestId("stage-card").last();
    await expect(card).toHaveAttribute("data-state", "waiting", { timeout: 15_000 });
    expect(requested).toEqual([{ ask: sentence }]);
    expect(planned).toEqual([]);
    const stage = card.locator("[data-stage='1']");
    await expect(stage.getByTestId("stage-agent")).toHaveText(["FEA"]);
    await expect(stage.getByTestId("plan-step-under")).toHaveText(["FEA", "FEA", "Solver", "FEA", "QA", "FEA"]);
    await expect(stage.getByTestId("plan-approve")).toHaveText("Approve");
    await expect(page.getByTestId("applied-proposed")).toContainText("Edge-Bottom"); // drawn dashed before anything applies
    await expect(page.getByTestId("plate-words-supports")).toHaveCount(0);
    await card.scrollIntoViewIfNeeded();
    await card.screenshot({ path: `${SHOTS}/stage-card-plate-waiting.png` });

    // one approval for the stage, through the plan's own route; the run is followed on the stage's steps, then the request is closed
    await stage.getByTestId("plan-approve").click();
    expect(advanced).toBe(1);
    await expect(stage.locator("[data-tool=run]")).toHaveAttribute("data-state", "done", { timeout: 30_000 });
    expect(approved).toEqual([{ base: plan.base }]);
    await expect(page.getByTestId("applied-proposed")).toHaveCount(0);
    await expect(page.getByTestId("plate-words-supports")).toContainText("Edge-Bottom");
    await expect(stage.getByTestId("plan-answer-heading")).toHaveText("Yes, it holds at 2 kN.");
    await expect(card).toHaveAttribute("data-state", "done", { timeout: 15_000 });
    await expect(card.getByTestId("stage-heading")).toHaveText("Done");
    expect(advanced).toBeGreaterThan(1);
    await expect(page.getByTestId("chat-job")).toHaveCount(0);
    const said = (await page.getByTestId("coupon-chat").innerText()).toLowerCase();
    expect(said).not.toMatch(/calculix|anthropic|claude|\bapi\b/);
    await card.scrollIntoViewIfNeeded();
    await card.screenshot({ path: `${SHOTS}/stage-card-plate-done.png` });
    expect(browserErrors).toEqual([]);
  });

  test("a stage's plan of one case of several plans the next case below once it has run, as a plan alone does (ADR-0191 amendment 31)", async ({ page }) => {
    const browserErrors: string[] = [];
    page.on("pageerror", (error) => browserErrors.push(error.message));
    const store: Record<string, Record<string, unknown>> = {};
    const versions: Record<string, Kept[]> = {};
    await quietApi(page, store, [], versions);
    const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/plate-request.json", "utf8"));
    const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
    const stored = (name: string, dir = "studio") => JSON.parse(readFileSync(`tests/fixtures/${dir}/${name}.json`, "utf8"));
    const running = planner("approve-running"), proposed = planner("plan-proposed");
    const cases = ["a. 2 kN", "b. 3 kN"];
    // the request's one stage planned for the first case of two, as the API plans a sentence of several cases
    const plan = { ...contract.planned.stages[0].plan, cases, case: cases[0] };
    const planned_ = { ...contract.planned, stages: [{ ...contract.planned.stages[0], plan }] };
    const done = { ...planned_, state: "done", stages: [{ ...planned_.stages[0], state: "done" }] };
    const JOB = running.job.job_id as string;
    const planned: unknown[] = [], reported: string[] = [];
    let polls = 0;
    await page.route(API, async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
      if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
      if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
      if (path === "/v1/wake") return json({ waking: false }, 202);
      if (path === "/v1/coupon-jobs/live") return;
      if (path === "/v1/coupon-jobs/check") {
        return json({ run_id: "run-4", state: "ready", designation: "NOM-PLT-L1", checklist: stored("checklist", "studio-plate"), preview: stored("preview", "studio-plate") });
      }
      const requests = /^\/v1\/projects\/([^/]+)\/requests(?:\/([^/]+))?(\/advance)?$/.exec(path);
      if (requests) {
        const [, , id] = requests;
        if (!id) return json(contract.staged);
        return json(reported.includes("6 done") ? done : planned_);
      }
      const plans = /^\/v1\/projects\/([^/]+)\/plans(?:\/([^/]+))?(\/approve|\/steps\/(\d+))?$/.exec(path);
      if (plans) {
        const [, id, planId, tail, n] = plans;
        if (!planId) { // the next case, asked as a plan alone with the case done
          planned.push(request.postDataJSON());
          return json({ ...proposed, id: "5d1f2c3a-7777-4888-9999-0000000000b3", project: id, cases, case: cases[1] });
        }
        if (tail === "/approve") {
          const kept = store[id] as { content: { form: Record<string, string> } };
          const content = { form: kept.content.form, plate: running.project.content.plate };
          store[id] = { ...kept, content, updated_at: new Date().toISOString() };
          const list = (versions[id] ??= []);
          const version = { ...running.version, n: (list[list.length - 1]?.n ?? 0) + 1, form: content.form, plate: content.plate };
          list.push(version);
          return json({ ...running, plan: { ...running.plan, id: plan.id, project: id, ask: plan.ask, cases, case: cases[0], version }, project: store[id], version });
        }
        if (n) { reported.push(`${n} ${(request.postDataJSON() as { state: string }).state}`); return json({ ...running.plan, id: plan.id, project: id }); }
        return json(plan);
      }
      if (path === `/v1/coupon-jobs/${JOB}`) {
        polls += 1;
        return json({ ...stored(polls < 2 ? "job-running" : "job-done"), job_id: JOB });
      }
      if (path === `/v1/coupon-jobs/${JOB}/files/fields`) return json(stored("fields", "studio-plate"));
      if (path === `/v1/coupon-jobs/${JOB}/files/explanation`) return json(stored("explanation", "studio-plate"));
      if (path === "/v1/workspace/result-answers") {
        while (!reported.includes("6 running")) await new Promise((ended) => setTimeout(ended, 20));
        return json({ run_id: "run-a", writer: "anthropic", model: "claude-stand-in", prose: ["Yes, it holds at 2 kN."], sources: [], covered: false,
          withheld: false, reason: null });
      }
      return route.fallback();
    });

    await page.goto("/workspace/fea?for=coupon");
    await page.getByTestId("panel-test").locator("summary").click();
    await page.getByTestId("tension-screen").getByRole("radio", { name: "Plate", exact: true }).check();
    await page.getByLabel("Material", { exact: true }).selectOption("im7-8552");
    await page.getByTestId("panel-geometry").evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
    await page.locator("#studio-length").fill("100");
    await page.locator("#studio-width").fill("100");
    const message = page.getByLabel("Message the coupon assistant", { exact: true });
    await message.fill(contract.staged.ask as string);
    await message.press("Enter");
    const card = page.getByTestId("stage-card").last();
    await expect(card).toHaveAttribute("data-state", "waiting", { timeout: 15_000 });
    const stage = card.locator("[data-stage='1']");
    await expect(stage.getByTestId("plan-case")).toHaveText(`Case 1 of 2: ${cases[0]}`);
    expect(planned).toEqual([]);
    await stage.getByTestId("plan-approve").click();
    await expect(stage.locator("[data-tool=run]")).toHaveAttribute("data-state", "done", { timeout: 30_000 });
    await expect(stage.getByTestId("plan-next-case")).toHaveText("Case 2 of 2 is planned next, below.", { timeout: 15_000 });
    // the next case is asked once, with the case done, and shown below for its own approval: nothing of it is applied yet
    const next = page.getByTestId("plan-card").last();
    await expect(next.getByTestId("plan-case")).toHaveText(`Case 2 of 2: ${cases[1]}`, { timeout: 15_000 });
    await expect(next).toHaveAttribute("data-state", "proposed");
    expect(planned).toEqual([{ ask: plan.ask, cases_done: [cases[0]] }]);
    await page.waitForTimeout(500);
    expect(planned).toHaveLength(1);
    expect(browserErrors).toEqual([]);
  });

  test("a sentence of several cases is planned one case at a time: once a case has run, the next is planned with the cases done (ADR-0144 amendment 5)", async ({ page }) => {
    const browserErrors: string[] = [];
    page.on("pageerror", (error) => browserErrors.push(error.message));
    const store: Record<string, Record<string, unknown>> = {};
    const versions: Record<string, Kept[]> = {};
    await quietApi(page, store, [], versions);
    const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
    const stored = (name: string, dir = "studio") => JSON.parse(readFileSync(`tests/fixtures/${dir}/${name}.json`, "utf8"));
    const proposed = planner("plan-proposed"), running = planner("approve-running");
    const JOB = running.job.job_id as string;
    const cases = ["a. [45/0/-45/90]s", "b. [0/90]2s"];
    const asked: unknown[] = [];
    const reported: { n: number; state: string }[] = [];
    let polls = 0;
    await page.route(API, async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
      if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
      if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in" });
      if (path === "/v1/wake") return json({ waking: false }, 202);
      if (path === "/v1/coupon-jobs/live") return;
      if (path === "/v1/coupon-jobs/check") {
        return json({ run_id: "run-4", state: "ready", designation: "NOM-PLT-L1", checklist: stored("checklist", "studio-plate"), preview: stored("preview", "studio-plate") });
      }
      const plans = /^\/v1\/projects\/([^/]+)\/plans(?:\/([^/]+))?(\/approve|\/steps\/(\d+))?$/.exec(path);
      if (plans) {
        const [, id, planId, tail, n] = plans;
        if (!planId) { // the first case, then the second once the first has run, each its own plan
          asked.push(request.postDataJSON());
          return json({ ...proposed, id: asked.length === 1 ? proposed.id : "5d1f2c3a-7777-4888-9999-0000000000b2", project: id, cases, case: cases[asked.length - 1] });
        }
        if (tail === "/approve") {
          const kept = store[id] as { content: { form: Record<string, string> } };
          store[id] = { ...kept, content: { form: kept.content.form, plate: running.project.content.plate }, updated_at: new Date().toISOString() };
          return json({ ...running, plan: { ...running.plan, project: id, ask: (asked[0] as { ask: string }).ask, cases, case: cases[0] }, project: store[id] });
        }
        if (n) { reported.push({ n: Number(n), state: (request.postDataJSON() as { state: string }).state }); return json({ ...running.plan, project: id }); }
        return json({ ...proposed, project: id, cases, case: cases[0] });
      }
      if (path === `/v1/coupon-jobs/${JOB}`) {
        polls += 1;
        return json({ ...stored(polls < 2 ? "job-running" : "job-done"), job_id: JOB });
      }
      if (path === `/v1/coupon-jobs/${JOB}/files/fields`) return json(stored("fields", "studio-plate"));
      if (path === `/v1/coupon-jobs/${JOB}/files/explanation`) return json(stored("explanation", "studio-plate"));
      if (path === "/v1/workspace/result-answers") {
        const answerStep = (proposed.steps as { n: number; tool: string }[]).find((s) => s.tool === "answer")!.n;
        while (!reported.some((r) => r.n === answerStep && r.state === "running")) await new Promise((done) => setTimeout(done, 20));
        return json({ run_id: "run-a", writer: "anthropic", model: "claude-stand-in", prose: ["Yes, it holds at 2 kN."], sources: [], covered: false,
          withheld: false, reason: null });
      }
      return route.fallback();
    });

    await page.goto("/workspace/fea?for=coupon");
    await page.getByTestId("panel-test").locator("summary").click();
    await page.getByTestId("tension-screen").getByRole("radio", { name: "Plate", exact: true }).check();
    await page.getByLabel("Material", { exact: true }).selectOption("im7-8552");
    await page.getByTestId("panel-geometry").evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
    await page.locator("#studio-length").fill("100");
    await page.locator("#studio-width").fill("100");
    const message = page.getByLabel("Message the coupon assistant", { exact: true });
    const sentence = "for each layup, a. [45/0/-45/90]s and b. [0/90]2s: clamp the bottom edge, pull the top edge with 2 kN and tell me if it holds";
    await message.fill(sentence);
    await message.press("Enter");
    const first = page.getByTestId("plan-card").first();
    await expect(first).toHaveAttribute("data-state", "proposed", { timeout: 15_000 });
    await expect(first.getByTestId("plan-case")).toHaveText(`Case 1 of 2: ${cases[0]}`);
    expect(asked).toEqual([{ ask: sentence }]);
    await first.getByTestId("plan-approve").click();
    await expect(first.getByTestId("plan-heading")).toHaveText("Plan done · 6 of 6 steps", { timeout: 30_000 });
    await expect(first.getByTestId("plan-next-case")).toHaveText("Case 2 of 2 is planned next, below.");
    // the next case, asked once, with the case done, and shown for its own approval: nothing of it is applied yet
    await expect(page.getByTestId("plan-card")).toHaveCount(2, { timeout: 15_000 });
    const second = page.getByTestId("plan-card").nth(1);
    await expect(second).toHaveAttribute("data-state", "proposed");
    await expect(second.getByTestId("plan-case")).toHaveText(`Case 2 of 2: ${cases[1]}`);
    expect(asked).toEqual([{ ask: sentence }, { ask: sentence, cases_done: [cases[0]] }]);
    await page.waitForTimeout(500);
    expect(asked).toHaveLength(2); // asked once
    expect(browserErrors).toEqual([]);
  });

  test("a model changed since the plan applies nothing and offers to plan again; a question back is answered and planned again (ADR-0144)", async ({ page }) => {
    const store: Record<string, Record<string, unknown>> = {};
    await quietApi(page, store);
    const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
    const asked: string[] = [];
    await page.route(API, async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
      if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
      if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in" });
      if (path === "/v1/coupon-jobs/live" || path === "/v1/wake") return;
      const plans = /^\/v1\/projects\/([^/]+)\/plans(?:\/([^/]+))?(\/approve)?$/.exec(path);
      if (plans && !plans[2]) {
        const ask = (request.postDataJSON() as { ask: string }).ask;
        asked.push(ask);
        return json({ ...planner(asked.length === 1 ? "plan-question" : "plan-proposed"), project: plans[1], ask });
      }
      if (plans && plans[3]) return json({ detail: "The model changed since this plan was made. Plan it again." }, 409);
      if (plans) return json({ ...planner("plan-proposed"), project: plans[1] });
      return route.fallback();
    });
    await page.goto("/workspace/fea?for=coupon");
    await page.getByTestId("panel-test").locator("summary").click();
    await page.getByTestId("tension-screen").getByRole("radio", { name: "Plate", exact: true }).check();
    await page.getByTestId("panel-geometry").evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
    await page.locator("#studio-length").fill("100");
    const message = page.getByLabel("Message the coupon assistant", { exact: true });
    await message.fill("fix the end and pull it with 2 kN, then run it");
    await message.press("Enter");
    const asking = page.getByTestId("plan-card").last();
    await expect(asking).toHaveAttribute("data-state", "question", { timeout: 15_000 }); // the project saved, then the plan asked for
    await expect(asking.getByTestId("plan-question")).toContainText("Which end do you mean");
    await message.fill("the bottom one");
    await message.press("Enter");
    await expect(page.getByTestId("plan-card")).toHaveCount(2, { timeout: 15_000 });
    expect(asked).toEqual(["fix the end and pull it with 2 kN, then run it", "fix the end and pull it with 2 kN, then run it. the bottom one"]);
    const card = page.getByTestId("plan-card").last();
    await card.getByTestId("plan-approve").click();
    await expect(card).toHaveAttribute("data-state", "stale", { timeout: 15_000 });
    await expect(card.getByTestId("plan-problem")).toContainText("The model changed since this plan was made");
    await expect(page.getByTestId("plate-words-supports")).toHaveCount(0); // nothing applied
    await card.getByTestId("plan-again").click();
    await expect(page.getByTestId("plan-card")).toHaveCount(3, { timeout: 15_000 });
    // Edit puts the sentence back in the message box
    await page.getByTestId("plan-card").last().getByTestId("plan-edit").click();
    await expect(message).toHaveValue("fix the end and pull it with 2 kN, then run it. the bottom one");
    await expect(page.getByTestId("plan-card").last()).toHaveAttribute("data-state", "edited");
  });

  test("a plan with two answers asks both at once, each once, and shows each with its own words (ADR-0144 amendments 2 and 15)", async ({ page }) => {
    test.setTimeout(240_000); // the whole run of a plate is played, on a machine other suites share
    const browserErrors: string[] = [];
    page.on("pageerror", (error) => browserErrors.push(error.message));
    const store: Record<string, Record<string, unknown>> = {};
    const versions: Record<string, Kept[]> = {};
    await quietApi(page, store, [], versions);
    const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
    const stored = (name: string, dir = "studio") => JSON.parse(readFileSync(`tests/fixtures/${dir}/${name}.json`, "utf8"));
    const proposed = planner("plan-proposed"), running = planner("approve-running");
    // the contract's plan with a second answer after its first: "one run, the changes before it and the answers after it"
    const SECOND = "What is the largest deflection?";
    const two = (plan: { steps: Record<string, unknown>[] }) => ({ ...plan, steps: [...plan.steps, { ...plan.steps[5], n: 7, question: SECOND, line: `Answer: ${SECOND}` }] });
    const JOB = running.job.job_id as string;
    const WORDS: Record<string, string[]> = { "Does it hold at 2 kN?": ["Yes, it holds at 2 kN.", "No ply reaches its strength under this load."],
      [SECOND]: ["The largest deflection is 0.4 mm.", "It is at the middle of the top edge."] };
    const reported: { n: number; state: string; note: string | null }[] = [], answered: string[] = [];
    let polls = 0, answering = 0, together = 0;
    await page.route(API, async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
      if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
      if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in" });
      if (path === "/v1/wake") return json({ waking: false }, 202);
      if (path === "/v1/coupon-jobs/live") return;
      if (path === "/v1/coupon-jobs/check") {
        return json({ run_id: "run-4", state: "ready", designation: "NOM-PLT-L1", checklist: stored("checklist", "studio-plate"), preview: stored("preview", "studio-plate") });
      }
      const plans = /^\/v1\/projects\/([^/]+)\/plans(?:\/([^/]+))?(\/approve|\/steps\/(\d+))?$/.exec(path);
      if (plans) {
        const [, id, planId, tail, n] = plans;
        if (!planId) return json({ ...two(proposed), project: id });
        if (tail === "/approve") {
          const kept = store[id] as { content: { form: Record<string, string> } };
          const content = { form: kept.content.form, plate: running.project.content.plate };
          store[id] = { ...kept, content, updated_at: new Date().toISOString() };
          const list = (versions[id] ??= []);
          const version = { ...running.version, n: (list[list.length - 1]?.n ?? 0) + 1, form: content.form, plate: content.plate };
          list.push(version);
          return json({ ...running, plan: { ...two(running.plan), project: id, version }, project: store[id], version });
        }
        if (n) { reported.push({ n: Number(n), ...(request.postDataJSON() as { state: string; note: string | null }) }); return json({ ...two(running.plan), project: id }); }
        return json({ ...two(proposed), project: id });
      }
      if (path === `/v1/coupon-jobs/${JOB}`) {
        polls += 1;
        return json({ ...stored(polls < 2 ? "job-running" : polls < 3 ? "job-engine-done" : polls < 4 ? "job-result-in" : "job-done"), job_id: JOB });
      }
      if (path === `/v1/coupon-jobs/${JOB}/files/fields`) return json(stored("fields", "studio-plate"));
      if (path === `/v1/coupon-jobs/${JOB}/files/explanation`) return json(stored("explanation", "studio-plate"));
      if (path === "/v1/workspace/result-answers") { // each answer step's own question; slow enough that the two are seen asked at once
        const question = (request.postDataJSON() as { question: string }).question;
        answered.push(question);
        answering += 1;
        together = Math.max(together, answering);
        await new Promise((done) => setTimeout(done, 400));
        answering -= 1;
        return json({ run_id: "run-a", writer: "anthropic", model: "claude-stand-in", prose: WORDS[question] ?? ["An answer to another question."], sources: [], covered: false,
          withheld: false, reason: null });
      }
      return route.fallback();
    });

    await page.goto("/workspace/fea?for=coupon");
    await page.getByTestId("panel-test").locator("summary").click();
    await page.getByTestId("tension-screen").getByRole("radio", { name: "Plate", exact: true }).check();
    await page.getByLabel("Material", { exact: true }).selectOption("im7-8552");
    const layup = page.getByLabel("Layup, bottom ply first", { exact: true });
    await layup.fill("[45/0/-45/90]s");
    await layup.press("Enter");
    await page.getByTestId("panel-geometry").evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
    await page.locator("#studio-length").fill("100");
    await page.locator("#studio-width").fill("100");
    const message = page.getByLabel("Message the coupon assistant", { exact: true });
    await message.fill("check");
    await message.press("Enter");
    await expect(page.getByTestId("preview")).toBeVisible({ timeout: 30_000 });
    await message.fill("clamp the bottom edge, pull the top edge with 2 kN, tell me if it holds and what the largest deflection is");
    await message.press("Enter");
    const card = page.getByTestId("plan-card").last();
    await expect(card).toHaveAttribute("data-state", "proposed", { timeout: 30_000 });
    await expect(card.getByTestId("plan-heading")).toHaveText("Plan · 7 steps");
    await expect(card.locator("[data-tool=answer] .plan-line")).toHaveText(["Answer: does it hold at 2 kN?", `Answer: ${SECOND}`]);
    await card.getByTestId("plan-approve").click();
    await expect(card).toHaveAttribute("data-state", "approved", { timeout: 30_000 });

    // the run ends, the QA reads it, and the answers are given together, each under its own step
    await expect(card.locator("[data-tool=run]")).toHaveAttribute("data-state", "done", { timeout: 120_000 });
    await expect(card.getByTestId("plan-heading")).toHaveText("Plan done · 7 of 7 steps", { timeout: 60_000 });
    expect(await card.locator("[data-tool=answer]").evaluateAll((steps) => steps.map((step) => step.getAttribute("data-state")))).toEqual(["done", "done"]);
    await expect(card.getByTestId("plan-answer-heading")).toHaveText(["Yes, it holds at 2 kN.", "The largest deflection is 0.4 mm."]);
    expect(await card.getByTestId("plan-answer").evaluateAll((blocks) => blocks.map((block) => block.getAttribute("data-step")))).toEqual(["6", "7"]);
    expect([...answered].sort()).toEqual(["Does it hold at 2 kN?", SECOND].sort()); // each asked once
    expect(together).toBe(2); // both at once: neither waits on the other
    await expect.poll(() => reported.map((r) => `${r.n} ${r.state}`).sort()).toEqual(["5 done", "6 done", "6 running", "7 done", "7 running"]);
    expect(reported.find((r) => r.n === 6 && r.state === "done")?.note).toBe("Yes, it holds at 2 kN.");
    expect(reported.find((r) => r.n === 7 && r.state === "done")?.note).toBe("The largest deflection is 0.4 mm."); // its own words, not the first answer's
    expect(browserErrors).toEqual([]);
  });
});

test("a kept project opened again sends no version the server holds, whatever order the server writes a setup's keys in (ADR-0143)", async ({ page }) => {
  test.setTimeout(120_000);
  const store: Record<string, Record<string, unknown>> = {};
  const versions: Record<string, Kept[]> = {};
  await quietApi(page, store, [], versions);
  // The real API keeps a setup as JSON in its database and answers every read with the database's own order of keys (the shorter key
  // first, then by letter): a plate's lists come back as loads, regions, supports. A version just written is answered as it was sent.
  const asKept = (value: unknown): unknown => (Array.isArray(value) ? value.map(asKept)
    : typeof value === "object" && value !== null ? Object.fromEntries(Object.keys(value).sort((a, b) => a.length - b.length || (a < b ? -1 : a > b ? 1 : 0))
      .map((k) => [k, asKept((value as Record<string, unknown>)[k])])) : value);
  let sent = 0;
  await page.route(/\/v1\/projects(?:\/[^/]+(?:\/versions)?)?$/, (route) => {
    const request = route.request();
    const [, , , id, tail] = new URL(request.url()).pathname.split("/");
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(asKept(body)) });
    if (tail === "versions" && request.method() === "POST") sent += 1;
    if (request.method() !== "GET") return route.fallback();
    if (!id) return json(Object.values(store).sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at))));
    if (!store[id]) return route.fallback();
    return json(tail === "versions" ? versions[id] ?? [] : store[id]);
  });

  await page.goto("/workspace/fea?for=coupon");
  await page.getByTestId("project-name").fill("Kept and opened again");
  await page.getByTestId("panel-mesh").evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
  await page.locator("#studio-element_size").fill("1.5"); // a coupon's sizes are CAD's (ADR-0154): the mesh is a row of its own here
  // the project and its first versions reach the server
  await expect.poll(() => Object.values(store).some((p) => p.name === "Kept and opened again"), { timeout: 20_000 }).toBe(true);
  await expect.poll(() => Object.values(versions).some((list) => list.some((v) => v.form.element_size === "1.5")), { timeout: 20_000 }).toBe(true);
  await page.waitForTimeout(3_000);
  const before = sent;

  await page.reload(); // the project and its versions come back from the server, their keys in its order
  await expect(page.getByTestId("project-name")).toHaveValue("Kept and opened again", { timeout: 20_000 });
  await page.waitForTimeout(5_000);
  const settled = sent;
  expect(settled - before).toBeLessThanOrEqual(1); // the server holds the setup: at most what this page had still to say
  await page.waitForTimeout(4_000);
  expect(sent).toBe(settled); // and nothing is sent again and again
});

test("a version the server says it holds is sent once, a setup another client kept without a list included (ADR-0143)", async ({ page }) => {
  test.setTimeout(180_000);
  const store: Record<string, Record<string, unknown>> = {};
  const versions: Record<string, Kept[]> = {};
  await quietApi(page, store, [], versions);
  // The server's own reading of a setup (`setup_key`): the filled rows but the date, and a plate's three lists, a missing one read as
  // empty. `whatever` makes this server answer its last version to every setup sent, as a key that disagrees with the page's would.
  const lists = (plate: unknown) => ["supports", "loads", "regions"].map((k) => ((plate ?? {}) as Record<string, unknown[]>)[k] ?? []);
  const serverKey = (v: { form: Record<string, string>; plate: unknown }) => JSON.stringify([Object.keys(v.form).filter((k) => k !== "date" && v.form[k].trim())
    .sort().map((k) => [k, v.form[k].trim()]), lists(v.plate)]);
  let sent = 0, whatever = false;
  await page.route(/\/v1\/projects\/[^/]+\/versions$/, (route) => {
    const request = route.request();
    const id = new URL(request.url()).pathname.split("/")[3];
    if (request.method() !== "POST" || !store[id]) return route.fallback();
    sent += 1;
    const kept = (versions[id] ??= []), last = kept[kept.length - 1], asked = request.postDataJSON() as Kept;
    if (last && (whatever || serverKey(last) === serverKey(asked))) return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(last) });
    const made = { ...asked, n: (last?.n ?? 0) + 1, at: new Date().toISOString(), run: null };
    kept.push(made);
    return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify(made) });
  });

  await page.goto("/workspace/fea?for=coupon");
  await page.getByTestId("project-name").fill("Kept by another client");
  await page.getByTestId("panel-mesh").evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
  await page.locator("#studio-element_size").fill("1.5"); // a coupon's sizes are CAD's (ADR-0154): the mesh is a row of its own here
  await expect.poll(() => Object.values(store).some((p) => p.name === "Kept by another client"), { timeout: 20_000 }).toBe(true);
  await expect.poll(() => Object.values(versions).some((list) => list.some((v) => v.form.element_size === "1.5")), { timeout: 20_000 }).toBe(true);
  await page.waitForTimeout(3_000);
  const id = Object.keys(versions).find((key) => versions[key].some((v) => v.form.element_size === "1.5")) as string;
  const opened = async () => { // this browser's own copy cleared, as on another computer, and the project opened from the server
    await page.evaluate((key) => window.localStorage.removeItem(key), `anisotropy.versions.${id}`);
    await page.reload();
    await expect(page.getByTestId("project-name")).toHaveValue("Kept by another client", { timeout: 20_000 });
  };

  // another client keeps the same setup with no list of regions, as the API takes it: the project and its last version
  const last = versions[id][versions[id].length - 1];
  versions[id][versions[id].length - 1] = { ...last, plate: { supports: [], loads: [] } };
  store[id] = { ...store[id], content: { ...(store[id].content as object), plate: { supports: [], loads: [] } } };
  let before = sent;
  await opened();
  await page.waitForTimeout(5_000);
  let settled = sent;
  expect(settled - before).toBeLessThanOrEqual(1); // the server holds this setup
  await page.waitForTimeout(4_000);
  expect(sent).toBe(settled); // and nothing is sent again and again
  expect(versions[id].length).toBe(last.n);

  // a server that answers its last version to a setup the page tells apart: each version the page makes is sent once, and that ends it
  whatever = true;
  versions[id][versions[id].length - 1] = { ...versions[id][versions[id].length - 1], form: { ...last.form, length: "250" } };
  before = sent;
  await opened();
  await page.waitForTimeout(6_000);
  settled = sent;
  expect(settled - before).toBeLessThanOrEqual(2); // the version made on opening, and the one the setup settles into
  await page.waitForTimeout(4_000);
  expect(sent).toBe(settled);
});

test("a CAD file's sizes are applied to a kept project on the server, as a version by the engineer on the setup they were worked out on; a model changed since applies nothing (ADR-0147)", async ({ page }) => {
  const browserErrors: string[] = [];
  page.on("pageerror", (error) => browserErrors.push(error.message));
  const store: Record<string, Record<string, unknown>> = {};
  await quietApi(page, store);
  const asked: { what: string; body: Record<string, unknown> }[] = [];
  let stale = false, moved = false;
  await page.route(API, async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
    if (path === "/v1/coupon-jobs/live" || path === "/v1/wake") return;
    if (/^\/v1\/projects\/[^/]+$/.test(path) && request.method() === "PUT") { asked.push({ what: "save", body: request.postDataJSON() }); return route.fallback(); }
    if (path === "/v1/imported-shapes") { // the service's answer for a panel of 300 by 150 mm, read into the plate the page sent
      const form = (request.postDataJSON() as { content: { form: Record<string, string> } }).content.form;
      const done = [`Length (mm): ${form.length} → 300`];
      return json({ run_id: null, state: "read", problem: null, check: null, units: "mm-MPa", unit: "mm",
        found: { length: "300", width: "150", thickness: "2.5", hole_diameter: null }, file_unit: "millimetres", length_from: "axes", layup: null, then: null,
        changes: [{ action: "row", key: "length", value: "300" }], done, digest: "d".repeat(64), content: null, seconds: 0.8 });
    }
    const changes = /^\/v1\/projects\/([^/]+)\/setup-changes$/.exec(path);
    if (!changes) return route.fallback();
    const body = request.postDataJSON() as { changes: { key: string; value: string }[]; apply?: boolean };
    const project = store[changes[1]] as { content: { form: Record<string, string>; plate: unknown } };
    const done = moved ? ["Length (mm): 260 → 300"] : [`Length (mm): ${project.content.form.length} → 300`];
    const answer = { ok: true, done, refused: [], digest: "p".repeat(64), setup: {}, content: project.content };
    if (!body.apply) { asked.push({ what: "preview", body }); return json(answer); }
    asked.push({ what: "apply", body });
    if (stale) return json({ detail: "The model changed since this change was worked out. Look at it again and redo the change." }, 409);
    project.content = { ...project.content, form: { ...project.content.form, length: "300" } };
    return json({ ...answer, content: project.content, project: store[changes[1]], version: { n: 2, at: new Date().toISOString(), by: "you", why: "Read from a CAD file", changes: done,
      form: project.content.form, plate: project.content.plate, run: null } });
  });
  await page.goto("/workspace/fea?for=coupon");
  await page.getByTestId("panel-test").locator("summary").click();
  await page.getByTestId("tension-screen").getByRole("radio", { name: "Plate", exact: true }).check();
  const geometry = page.getByTestId("panel-geometry");
  await geometry.evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
  const length = page.locator("#studio-length");
  await length.fill("250");
  await page.locator("#studio-width").fill("150");
  const control = geometry.getByTestId("step-file");
  const choose = () => control.getByTestId("step-file-input").setInputFiles({ name: "panel.step", mimeType: "application/octet-stream", buffer: Buffer.from("ISO-10303-21;") });
  await choose();
  const preview = control.getByTestId("step-preview");
  await expect(preview.locator("tr[data-key=length] td")).toHaveText(["250", "300"], { timeout: 15_000 });
  await expect(preview.getByTestId("step-thickness")).toContainText("its layup, which is not set yet"); // no layup yet: the two are not compared
  asked.length = 0;
  await preview.getByTestId("step-apply").click();
  await expect(control.getByTestId("step-done")).toHaveText("Applied from panel.step: Length (mm): 250 → 300.", { timeout: 15_000 });
  await expect(length).toHaveValue("300");
  // the project as it stands is saved, the changes previewed on it, then applied on that preview's digest, by the engineer, with the reason
  // (the page's own keeping of the project may save it once more beside this one: only saves come before the preview)
  const applied = asked.findIndex((a) => a.what === "apply");
  expect(asked.slice(0, applied + 1).map((a) => a.what).filter((what, i, all) => what !== "save" || all[i + 1] !== "save")).toEqual(["save", "preview", "apply"]);
  const three = asked.slice(applied - 2, applied + 1);
  expect((three[0].body.content as { form: Record<string, string> }).form.length).toBe("250");
  expect(three[1].body).toEqual({ changes: [{ action: "row", key: "length", value: "300" }] });
  expect(three[2].body).toEqual({ changes: [{ action: "row", key: "length", value: "300" }], apply: true, base: "p".repeat(64), by: "you", why: "Read from a CAD file" });
  expect(JSON.stringify(asked)).not.toContain("panel.step"); // the file's name is in no request: the version's reason is fixed words
  // the server refuses a setup that changed since (409): nothing is applied, and the page says to read the file again
  await length.fill("260");
  await choose();
  await expect(preview.locator("tr[data-key=length] td")).toHaveText(["260", "300"], { timeout: 15_000 });
  stale = true;
  await preview.getByTestId("step-apply").click();
  await expect(control.getByTestId("step-problem")).toHaveText("The model changed since the file was read, so nothing was applied. Read the file again.", { timeout: 15_000 });
  await expect(length).toHaveValue("260");
  await expect(preview).toHaveCount(0);
  // so does a preview on the server that no longer says what the page showed: it is never applied
  stale = false;
  await length.fill("270");
  await choose();
  await expect(preview.locator("tr[data-key=length] td")).toHaveText(["270", "300"], { timeout: 15_000 });
  moved = true;
  asked.length = 0;
  await preview.getByTestId("step-apply").click();
  await expect(control.getByTestId("step-problem")).toHaveText("The model changed since the file was read, so nothing was applied. Read the file again.", { timeout: 15_000 });
  expect(asked.map((a) => a.what)).not.toContain("apply");
  await expect(length).toHaveValue("270");
  expect(browserErrors).toEqual([]);
});

test("a row typed while a CAD file's sizes are being applied keeps what was typed, and the page says so: the service's answer never puts it back silently (ADR-0147, second review)", async ({ page }) => {
  const browserErrors: string[] = [];
  page.on("pageerror", (error) => browserErrors.push(error.message));
  const store: Record<string, Record<string, unknown>> = {};
  await quietApi(page, store);
  let release: () => void = () => {};
  const held = new Promise<void>((resolve) => { release = resolve; });
  let applying = false;
  await page.route(API, async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
    if (path === "/v1/coupon-jobs/live" || path === "/v1/wake") return;
    if (path === "/v1/imported-shapes") {
      const form = (request.postDataJSON() as { content: { form: Record<string, string> } }).content.form;
      return json({ run_id: null, state: "read", problem: null, check: null, units: "mm-MPa", unit: "mm",
        found: { length: "300", width: "150", thickness: "2.5", hole_diameter: null }, file_unit: "millimetres", length_from: "axes", layup: null, then: null,
        changes: [{ action: "row", key: "length", value: "300" }], done: [`Length (mm): ${form.length} → 300`], digest: "d".repeat(64), content: null, seconds: 0.8 });
    }
    const changes = /^\/v1\/projects\/([^/]+)\/setup-changes$/.exec(path);
    if (!changes) return route.fallback();
    const body = request.postDataJSON() as { apply?: boolean };
    const project = store[changes[1]] as { content: { form: Record<string, string>; plate: unknown } };
    const answer = { ok: true, done: [`Length (mm): ${project.content.form.length} → 300`], refused: [], digest: "p".repeat(64), setup: {}, content: project.content };
    if (!body.apply) return json(answer);
    // the service makes the change on the setup it holds when the request comes, and its answer is held until the engineer has typed
    const content = { ...project.content, form: { ...project.content.form, length: "300" } };
    const record = { ...store[changes[1]], content };
    store[changes[1]] = record;
    applying = true;
    await held;
    return json({ ...answer, content, project: record, version: { n: 2, at: new Date().toISOString(), by: "you", why: "Read from a CAD file",
      changes: answer.done, form: content.form, plate: content.plate, run: null } });
  });
  await page.goto("/workspace/fea?for=coupon");
  await page.getByTestId("panel-test").locator("summary").click();
  await page.getByTestId("tension-screen").getByRole("radio", { name: "Plate", exact: true }).check();
  const geometry = page.getByTestId("panel-geometry");
  await geometry.evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
  const length = page.locator("#studio-length"), width = page.locator("#studio-width");
  await length.fill("250");
  await width.fill("150");
  const control = geometry.getByTestId("step-file");
  await control.getByTestId("step-file-input").setInputFiles({ name: "panel.step", mimeType: "application/octet-stream", buffer: Buffer.from("ISO-10303-21;") });
  const preview = control.getByTestId("step-preview");
  await expect(preview.locator("tr[data-key=length] td")).toHaveText(["250", "300"], { timeout: 15_000 });
  await preview.getByTestId("step-apply").click();
  await expect.poll(() => applying, { timeout: 15_000 }).toBe(true);
  // typed while the service is making the change: a row the file does not set
  await width.fill("140");
  await expect(width).toHaveValue("140");
  release();
  await expect(control.getByTestId("step-done")).toBeVisible({ timeout: 15_000 });
  await expect(length).toHaveValue("300");
  await expect(width).toHaveValue("140"); // before the second review's fix the service's 150 was put back, and nothing said so
  await expect(control.getByTestId("step-done")).toHaveText(
    "Applied from panel.step: Length (mm): 250 → 300. Width (mm) was edited while the sizes were applied, and keeps what you typed.");
  await page.waitForTimeout(1_000);
  await expect(width).toHaveValue("140");
  expect(browserErrors).toEqual([]);
});

test("a project named before the server's list answers stays the one on the page, where the browser reads an answer it has called off all the same (ADR-0062 part 6)", async ({ page }) => {
  const store: Record<string, Record<string, unknown>> = {};
  await quietApi(page, store);
  // a browser may finish reading an answer whose request was called off meanwhile; played here by a fetch that is never called off
  await page.addInitScript(() => {
    const real = window.fetch.bind(window);
    window.fetch = (input, init) => real(input, { ...init, signal: undefined });
  });
  let release: () => void = () => {};
  const named = new Promise<void>((resolve) => { release = resolve; });
  await page.route(API, async (route) => {
    if (route.request().method() === "GET" && new URL(route.request().url()).pathname === "/v1/projects") await named;
    return route.fallback();
  });
  await page.goto("/workspace/fea?for=coupon");
  const name = page.getByTestId("project-name");
  await name.fill("Panel I am naming");
  const answered = page.waitForResponse((r) => new URL(r.url()).pathname === "/v1/projects" && r.request().method() === "GET");
  release();
  await answered;
  await expect.poll(() => Object.values(store).map((p) => p.name).sort(), { timeout: 15_000 }).toEqual(["From the server", "Panel I am naming"]);
  await expect(name).toHaveValue("Panel I am naming"); // before, the server's newest project took its place under the engineer's hands
});

test("a project whose name box is being typed in when the server's list answers is not changed for the server's newest: the words go to no other project (ADR-0062 part 6)", async ({ page }) => {
  const store: Record<string, Record<string, unknown>> = {};
  await quietApi(page, store);
  let release: () => void = () => {};
  const focused = new Promise<void>((resolve) => { release = resolve; });
  await page.route(API, async (route) => {
    if (route.request().method() === "GET" && new URL(route.request().url()).pathname === "/v1/projects") await focused;
    return route.fallback();
  });
  await page.goto("/workspace/fea");
  const name = page.getByTestId("project-name");
  await name.click(); // in the box, nothing typed yet
  const answered = page.waitForResponse((r) => new URL(r.url()).pathname === "/v1/projects" && r.request().method() === "GET");
  release();
  await answered;
  await page.waitForTimeout(500); // the page has done with the answer what it does
  await page.keyboard.type("Panel I am naming"); // before, the box held "From the server" by now, and the words were added to that project's name
  await expect(name).toHaveValue("Panel I am naming");
  await expect.poll(() => Object.values(store).map((p) => p.name).sort(), { timeout: 15_000 }).toEqual(["From the server", "Panel I am naming"]);
});

/** The third review's scenario: a CAD file's sizes applied while the engineer goes to the projects page, whose list answers before the
 * change is made; the answer then comes to no page. `behindMs`: how far the played service's clock, which stamps its copies, is behind
 * this browser's, which stamps the page's own. */
async function appliedWhileAway(page: import("@playwright/test").Page, behindMs: number) {
  const browserErrors: string[] = [];
  page.on("pageerror", (error) => browserErrors.push(error.message));
  const store: Record<string, Record<string, unknown>> = {};
  await quietApi(page, store, [], {}, behindMs);
  let release: () => void = () => {};
  const held = new Promise<void>((resolve) => { release = resolve; });
  let applying = false;
  await page.route(API, async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
    if (path === "/v1/coupon-jobs/live" || path === "/v1/wake") return;
    if (path === "/v1/imported-shapes") {
      const form = (request.postDataJSON() as { content: { form: Record<string, string> } }).content.form;
      return json({ run_id: null, state: "read", problem: null, check: null, units: "mm-MPa", unit: "mm",
        found: { length: "300", width: "150", thickness: "2.5", hole_diameter: null }, file_unit: "millimetres", length_from: "axes", layup: null, then: null,
        changes: [{ action: "row", key: "length", value: "300" }], done: [`Length (mm): ${form.length} → 300`], digest: "d".repeat(64), content: null, seconds: 0.8 });
    }
    const changes = /^\/v1\/projects\/([^/]+)\/setup-changes$/.exec(path);
    if (!changes) return route.fallback();
    const body = request.postDataJSON() as { apply?: boolean };
    const project = store[changes[1]] as { content: { form: Record<string, string>; plate: unknown } };
    const answer = { ok: true, done: [`Length (mm): ${project.content.form.length} → 300`], refused: [], digest: "p".repeat(64), setup: {}, content: project.content };
    if (!body.apply) return json(answer);
    // the request is held until the engineer has gone to the projects page, which has listed the projects by then; the service then
    // makes the change and answers a page that is gone
    applying = true;
    await held;
    const content = { ...project.content, form: { ...project.content.form, length: "300" } };
    const record = { ...store[changes[1]], content, updated_at: new Date(Date.now() - behindMs).toISOString() };
    store[changes[1]] = record;
    return json({ ...answer, content, project: record, version: { n: 2, at: new Date().toISOString(), by: "you", why: "Read from a CAD file",
      changes: answer.done, form: content.form, plate: content.plate, run: null } });
  });
  await page.goto("/workspace/fea?for=coupon");
  await page.getByTestId("project-name").fill("Panel from a file");
  await page.getByTestId("panel-test").locator("summary").click();
  await page.getByTestId("tension-screen").getByRole("radio", { name: "Plate", exact: true }).check();
  const geometry = page.getByTestId("panel-geometry");
  await geometry.evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
  await page.locator("#studio-length").fill("250");
  await page.locator("#studio-width").fill("150");
  const control = geometry.getByTestId("step-file");
  await control.getByTestId("step-file-input").setInputFiles({ name: "panel.step", mimeType: "application/octet-stream", buffer: Buffer.from("ISO-10303-21;") });
  const preview = control.getByTestId("step-preview");
  await expect(preview.locator("tr[data-key=length] td")).toHaveText(["250", "300"], { timeout: 15_000 });
  await preview.getByTestId("step-apply").click();
  await expect.poll(() => applying, { timeout: 15_000 }).toBe(true);
  const id = Object.keys(store).find((key) => store[key].name === "Panel from a file") as string;
  await page.getByRole("link", { name: "All projects" }).click(); // the page that held the control is gone while the change is being made
  await expect(page).toHaveURL(/\/workspace\/?$/);
  await expect(page.getByTestId("workspace-projects")).toContainText("Panel from a file"); // listed with the service's copy as it was before
  release();
  // the answer comes to no page: this browser's copy of the project is the service's, with the file's length
  const kept = () => page.evaluate((key) => (JSON.parse(window.localStorage.getItem("anisotropy.projects.v1") ?? "[]") as { id: string; form: Record<string, string> }[])
    .find((p) => p.id === key)?.form.length, id);
  await expect.poll(kept, { timeout: 15_000 }).toBe("300"); // before the third review's fix it stayed 250
  await page.getByTestId("workspace-projects").locator("li", { hasText: "Panel from a file" }).getByTestId("workspace-open").click();
  await openedInChat(page, "fea");
  await expect(page.getByTestId("project-name")).toHaveValue("Panel from a file");
  await page.getByTestId("panel-geometry").evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
  await expect(page.locator("#studio-length")).toHaveValue("300");
  await page.waitForTimeout(3_000); // the page keeps the project on the service a moment after it opens
  expect((store[id].content as { form: Record<string, string> }).form.length).toBe("300"); // never the copy from before, sent back over the service's
  expect(browserErrors).toEqual([]);
}

test("a CAD file's sizes applied while the engineer went to the projects page stay applied: the browser's copy follows the service's, and opening the project again never sends back the copy from before (ADR-0147, third review)", async ({ page }) => {
  await appliedWhileAway(page, 0);
});

test("a CAD file's sizes applied while the engineer went to the projects page stay applied with the service's clock 10 minutes behind this browser's: the project opens with the file's sizes and never sends back the copy from before (ADR-0147, fifth review)", async ({ page }) => {
  await appliedWhileAway(page, 10 * 60_000); // before, the copy the list drew, stamped by this browser's clock, was taken as the later
});

/** The fourth review's scenarios: a plate kept on the service, a CAD file's length read into it, and Apply's last request held until the
 * scenario releases it. `made` is "first" when the service makes the change as the request arrives, as a real one does on the preview's
 * digest, and "last" when it makes it as it answers. `holdList` holds the projects list too, once set: read when it is asked for, and
 * answered when `releaseList` is called. */
async function heldStepApply(page: import("@playwright/test").Page, made: "first" | "last") {
  const store: Record<string, Record<string, unknown>> = {};
  await quietApi(page, store);
  let release: () => void = () => {};
  const held = new Promise<void>((resolve) => { release = resolve; });
  let releaseList: () => void = () => {};
  const listHeld = new Promise<void>((resolve) => { releaseList = resolve; });
  const state = { applying: false, answered: false, holdList: false, listed: false };
  await page.route(API, async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: false });
    if (path === "/v1/coupon-jobs/live" || path === "/v1/wake") return;
    if (path === "/v1/projects" && request.method() === "GET" && state.holdList) {
      const listed = JSON.parse(JSON.stringify(Object.values(store).sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)))));
      state.listed = true;
      await listHeld;
      return json(listed);
    }
    if (path === "/v1/imported-shapes") {
      const form = (request.postDataJSON() as { content: { form: Record<string, string> } }).content.form;
      return json({ run_id: null, state: "read", problem: null, check: null, units: "mm-MPa", unit: "mm",
        found: { length: "300", width: "150", thickness: "2.5", hole_diameter: null }, file_unit: "millimetres", length_from: "axes", layup: null, then: null,
        changes: [{ action: "row", key: "length", value: "300" }], done: [`Length (mm): ${form.length} → 300`], digest: "d".repeat(64), content: null, seconds: 0.8 });
    }
    const changes = /^\/v1\/projects\/([^/]+)\/setup-changes$/.exec(path);
    if (!changes) return route.fallback();
    const body = request.postDataJSON() as { apply?: boolean };
    const project = store[changes[1]] as { content: { form: Record<string, string>; plate: unknown } };
    const answer = { ok: true, done: [`Length (mm): ${project.content.form.length} → 300`], refused: [], digest: "p".repeat(64), setup: {}, content: project.content };
    if (!body.apply) return json(answer);
    const change = () => {
      const content = { ...project.content, form: { ...project.content.form, length: "300" } };
      store[changes[1]] = { ...store[changes[1]], content, updated_at: new Date().toISOString() };
      return store[changes[1]] as { content: { form: Record<string, string>; plate: unknown } };
    };
    const first = made === "first" ? change() : null;
    state.applying = true;
    await held;
    const record = first ?? change();
    state.answered = true;
    return json({ ...answer, content: record.content, project: record, version: { n: 2, at: new Date().toISOString(), by: "you", why: "Read from a CAD file",
      changes: answer.done, form: record.content.form, plate: record.content.plate, run: null } });
  });
  await page.goto("/workspace/fea?for=coupon");
  await page.getByTestId("project-name").fill("Panel from a file");
  await page.getByTestId("panel-test").locator("summary").click();
  await page.getByTestId("tension-screen").getByRole("radio", { name: "Plate", exact: true }).check();
  const geometry = page.getByTestId("panel-geometry");
  await geometry.evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
  await page.locator("#studio-length").fill("250");
  await page.locator("#studio-width").fill("150");
  const control = geometry.getByTestId("step-file");
  await control.getByTestId("step-file-input").setInputFiles({ name: "panel.step", mimeType: "application/octet-stream", buffer: Buffer.from("ISO-10303-21;") });
  const preview = control.getByTestId("step-preview");
  await expect(preview.locator("tr[data-key=length] td")).toHaveText(["250", "300"], { timeout: 15_000 });
  await page.waitForTimeout(2_000); // the page has kept the plate on the service
  await preview.getByTestId("step-apply").click();
  await expect.poll(() => state.applying, { timeout: 15_000 }).toBe(true);
  const id = Object.keys(store).find((key) => store[key].name === "Panel from a file") as string;
  const browserCopy = () => page.evaluate((key) => {
    const form = (JSON.parse(window.localStorage.getItem("anisotropy.projects.v1") ?? "[]") as { id: string; form: Record<string, string> }[]).find((p) => p.id === key)?.form;
    return form ? { test: form.test, length: form.length } : null;
  }, id);
  const served = () => { const form = (store[id].content as { form: Record<string, string> }).form; return { test: form.test, length: form.length }; };
  return { store, state, id, release, releaseList, browserCopy, served };
}

test("the test changed while a CAD file's sizes are being applied keeps the engineer's change, in this browser and on the service: the late answer is not written over it (ADR-0147, fourth review)", async ({ page }) => {
  const browserErrors: string[] = [];
  page.on("pageerror", (error) => browserErrors.push(error.message));
  const { state, release, browserCopy, served } = await heldStepApply(page, "first");
  const tension = { test: "unnotched tension", length: "250" };
  await page.getByTestId("tension-screen").getByRole("radio", { name: "Tension coupon", exact: true }).check();
  await expect(page.getByTestId("step-file")).toHaveCount(0); // the control is drawn on a plate only; the project is still open
  await expect.poll(browserCopy, { timeout: 15_000 }).toEqual(tension);
  const answered = page.waitForResponse((response) => /\/setup-changes$/.test(response.url()) && Boolean((response.request().postDataJSON() as { apply?: boolean }).apply));
  release();
  await answered; // the answer has reached the page
  await page.waitForTimeout(5_000); // and the page has done with it what it does: on this machine the 35cf498 build wrote it within about a second
  expect(await browserCopy()).toEqual(tension); // before the fourth review's fix the service's plate, 300 mm long, was written here
  expect(state.answered).toBe(true);
  await expect.poll(served, { timeout: 15_000 }).toEqual(tension);
  await page.reload();
  await expect(page.getByTestId("project-name")).toHaveValue("Panel from a file");
  await page.getByTestId("panel-test").locator("summary").click();
  await expect(page.getByTestId("tension-screen").getByRole("radio", { name: "Tension coupon", exact: true })).toBeChecked();
  await page.waitForTimeout(3_000); // the page keeps the project on the service a moment after it opens
  expect(served()).toEqual(tension); // never the plate from the answer, sent over the service's
  expect(browserErrors).toEqual([]);
});

test("a projects list read by the service before a CAD file's sizes were applied, and answering after them, does not put the copy from before back (ADR-0147, fourth review)", async ({ page }) => {
  const browserErrors: string[] = [];
  page.on("pageerror", (error) => browserErrors.push(error.message));
  const { state, release, releaseList, browserCopy, served } = await heldStepApply(page, "last");
  state.holdList = true;
  await page.getByRole("link", { name: "All projects" }).click(); // the page that held the control is gone while the change is being made
  await expect(page).toHaveURL(/\/workspace\/?$/);
  await expect.poll(() => state.listed, { timeout: 15_000 }).toBe(true); // the service has read the list, before the change
  release();
  await expect.poll(() => state.answered, { timeout: 15_000 }).toBe(true);
  await expect.poll(browserCopy, { timeout: 15_000 }).toEqual({ test: "plate", length: "300" }); // Apply's answer, in this browser
  releaseList();
  await expect(page.getByTestId("workspace-projects")).toHaveAttribute("data-source", "server", { timeout: 15_000 });
  await page.waitForTimeout(1_000); // the list's answer is drawn, and stored as it is drawn
  expect(await browserCopy()).toEqual({ test: "plate", length: "300" }); // before the fourth review's fix the list put 250 back
  await page.getByTestId("workspace-projects").locator("li", { hasText: "Panel from a file" }).getByTestId("workspace-open").click();
  await openedInChat(page, "fea");
  await page.getByTestId("panel-geometry").evaluate((panel) => { (panel as HTMLDetailsElement).open = true; });
  await expect(page.locator("#studio-length")).toHaveValue("300");
  await page.waitForTimeout(3_000); // the page keeps the project on the service a moment after it opens
  expect(served().length).toBe("300");
  expect(browserErrors).toEqual([]);
});
