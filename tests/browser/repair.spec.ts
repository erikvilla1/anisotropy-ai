import { BANDS } from "../../lib/part-field";
import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { openedInChat } from "./views";
import { bannedIn } from "../../lib/studio-copy";
import { coloursAt } from "./pixels";

// The patch's model jumps to its next state instead of gliding to it, as on a device that asks for reduced motion, so a test reads the
// state and not a picture on the way to it; the test of the motion itself asks for it (`page.emulateMedia`).
test.use({ reducedMotion: "reduce" });

/** The repair's page and its report (ADR-0135), with the API played from the engine's and the solver's own answers to the two examples
 * (tests/fixtures/repair, written by scripts/repair-choices.py and checked against the API by api/tests/test_repairs_api.py). What the
 * page sends is recorded, so each test can say what was asked. */
const read = (name: string) => JSON.parse(readFileSync(`tests/fixtures/repair/${name}.json`, "utf-8"));
const ANSWER = read("example-answer"), EXTERNAL = read("external-answer"), SOLVE = read("example-solve");
// the bond followed until it lets go (ADR-0140): the solver's own run of the flush example
const BOND = read("example-bond");
// the repair carried until its plies and its bond cannot hold the load (ADR-0141): the solver's own run of the flush example, as the
// job's answer once it is done, and the same on a mesh one step finer
const PLIES = read("example-plies"), PLIES_FINER = read("example-plies-finer");
// and the run two steps finer that joins the two as the last of a study (ADR-0141 amendment 7)
const PLIES_SETTLE = read("example-plies-settle");
const SETTLED = "On three meshes (6,322, 7,458 and 9,008 elements) the load held is 1,159, 1,162 and 1,184 N/mm: the meshes do not close one way, so how far the load may still move is not known from them.";
// the chat's (ADR-0136): the engine's previews of three changes, its sweep of the step length to a load, and what the solved slice of
// that sweep's pick says of it, as the API puts the two together
const STEP_CHANGE = read("example-step-change"), LENGTH_CHANGE = read("example-change"), LOAD_CHANGE = read("example-load-change"), SWEEP = { ...read("example-sweep"), check: read("example-sweep-check") };
/** One change to try for the flush example (ADR-0165 amendment 1), as the API answers it: the engine's pick, written by scripts/repair-choices.py. */
const SUGGESTION = read("example-suggestion");
/** A search of the flush example (ADR-0209), as the API answers it: written by scripts/make-optimization-exam-fixtures.py. */
const SEARCH = JSON.parse(readFileSync("tests/fixtures/optimization/repair-example-search.json", "utf-8"));
/** One section of our page "Bonded repairs", cut from the page itself as the API's search cuts it. */
function section(title: string) {
  const page = readFileSync("engine/docs/references/bonded-repairs.md", "utf-8");
  const text = page.split(/^## /m).find((part) => part.startsWith(`${title}\n`))!.slice(title.length).replace(/<!--[\s\S]*?-->/g, "").trim();
  return { id: `repairs:${title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`, document: "Bonded repairs", title, text };
}
const SHAPE = { run_id: null, step: "ISO-10303-21;\nEND-ISO-10303-21;\n", parts: { title: "Example stepped patch repair", units: { length: "mm", volume: "mm^3" },
  parts: [{ name: "Laminate ply 1 (45°)", kind: "parent", angle: 45, volume: 10972.8 }, { name: "Patch ply 1 (90°)", kind: "patch", angle: 90, volume: 89.77 },
    { name: "Adhesive on the floor", kind: "adhesive", angle: null, volume: 49.09 }], volumes: { parent: 85089, patch: 2678.8, cover: 2244.3, adhesive: 1241.5 } } };

type Sent = { repair?: Record<string, Record<string, unknown> & unknown>; toml?: string; cut_faces?: string; finer?: number; settles?: string[] };
type Reply = { status: number; body: unknown };
const solves: Sent[] = []; // what "Solve the slice" sent, in the test that runs
const shapes: Sent[] = []; // what Download STEP sent
const bonds: Sent[] = []; // what "Follow the bond" sent
/** What following the bond answers in a test: by default the solver's run of the flush example. */
const follow: { bond(body: Sent): Reply } = { bond: () => ({ status: 200, body: BOND }) };
const carries: Sent[] = []; // what "Carry the repair" sent
/** A ply run in a test: each job is looked at `looks` times while it is under way (queued, then raising the load) before it is done,
 * by default with the solver's run of the flush example on the mesh asked for; `start` may refuse. */
const carry: { looks: number; seen: Record<string, number>; start(body: Sent): Reply; done(id: string): unknown } = {
  looks: 2, seen: {}, start: (body) => ({ status: 202, body: { ...([PLIES, PLIES_FINER, PLIES_SETTLE][body.finer ?? 0]), state: "queued", stage: null, stages_done: [], finished_at: null, headline: null, report: null } }),
  done: (id) => (id === PLIES_FINER.job_id ? PLIES_FINER : id === PLIES_SETTLE.job_id ? PLIES_SETTLE : PLIES),
};
type Asked = Sent & { change?: Record<string, unknown>; sweep?: Record<string, unknown>; question?: string; about?: string };
const changes: Asked[] = []; // what the chat sent for a preview
const sweeps: Asked[] = []; // what the chat sent for a sweep
const searched: Asked[] = []; // what the chat asked of the reference pages
const suggested: Asked[] = []; // what the chat asked one change to try for
const searched_designs: Asked[] = []; // what the chat asked a search of many repairs for (ADR-0209)
/** What the chat's three addresses answer in a test: by default the engine's preview of the change read, the sweep with its pick held,
 * and the section on where the shear stress peaks. */
const chat: { change(body: Asked): Reply; sweep(body: Asked): Reply; sections: unknown[] } = { change: () => ({ status: 404, body: {} }), sweep: () => ({ status: 404, body: {} }), sections: [] };

/** Plays the three addresses of a repair. `answer` says what the hand calculation answers to a body; by default the engine's answer to
 * whichever example's kind the body states. */
async function playRepairs(page: Page, answer: (body: Sent) => Reply = (body) => ({ status: 200, body: (body.repair as Record<string, unknown> | undefined)?.kind === "external" ? EXTERNAL : ANSWER }),
  solve: (body: Sent) => Reply = () => ({ status: 200, body: SOLVE })) {
  const sent: Sent[] = [];
  solves.length = 0;
  shapes.length = 0;
  bonds.length = 0;
  follow.bond = () => ({ status: 200, body: BOND });
  carries.length = 0;
  carry.looks = 2; carry.seen = {};
  carry.start = (body) => ({ status: 202, body: { ...([PLIES, PLIES_FINER, PLIES_SETTLE][body.finer ?? 0]), state: "queued", stage: null, stages_done: [], finished_at: null, headline: null, report: null } });
  carry.done = (id) => (id === PLIES_FINER.job_id ? PLIES_FINER : id === PLIES_SETTLE.job_id ? PLIES_SETTLE : PLIES);
  changes.length = 0;
  sweeps.length = 0;
  searched.length = 0;
  suggested.length = 0;
  chat.change = (body) => ({ status: 200, body: body.change?.action === "add_steps" ? STEP_CHANGE : LENGTH_CHANGE });
  chat.sweep = () => ({ status: 200, body: SWEEP });
  chat.sections = [section("Why the shear stress peaks at the ends of a step"), section("Why more steps lower the peak")];
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const body = (request.method() === "POST" ? request.postDataJSON() : {}) as Sent;
    const reply = (r: Reply) => route.fulfill({ status: r.status, contentType: "application/json", body: JSON.stringify(r.body) });
    if (path.endsWith("/v1/repairs/analyze")) { sent.push(body); return reply(answer(body)); }
    if (path.endsWith("/v1/repairs/solve")) { solves.push(body); return reply(solve(body)); }
    if (path.endsWith("/v1/repairs/shape")) { shapes.push(body); return reply({ status: 200, body: SHAPE }); }
    if (path.endsWith("/v1/repairs/bond")) { bonds.push(body); return reply(follow.bond(body)); }
    if (path.endsWith("/v1/repairs/plies")) { carries.push(body); return reply(carry.start(body)); }
    if (/\/v1\/repairs\/plies\/[^/]+$/.test(path)) {
      const id = path.split("/").pop()!;
      const seen = (carry.seen[id] = (carry.seen[id] ?? 0) + 1);
      const done = carry.done(id) as Record<string, unknown>;
      if (seen > carry.looks) return reply({ status: 200, body: done });
      return reply({ status: 200, body: { ...done, state: seen === 1 ? "queued" : "running", stage: seen === 1 ? null : "raise", stages_done: seen === 1 ? [] : ["build", "soften"], finished_at: null, headline: null, report: null } });
    }
    if (path.endsWith("/v1/repairs/changes")) { changes.push(body); return reply(chat.change(body)); }
    if (path.endsWith("/v1/repairs/sweeps")) { sweeps.push(body); return reply(chat.sweep(body)); }
    if (path.endsWith("/v1/repairs/suggestion")) { suggested.push(body); return reply({ status: 200, body: SUGGESTION }); }
    if (path.endsWith("/v1/repairs/search")) { searched_designs.push(body); return reply({ status: 200, body: SEARCH }); }
    if (path.endsWith("/v1/workspace/theory-sections")) { searched.push(body); return reply({ status: 200, body: { run_id: null, sections: chat.sections } }); }
    return reply({ status: 404, body: { detail: "not in this scenario" } });
  });
  return sent;
}

/** The page opens with no repair stated (ADR-0136 amendment 10): the tests of what it does with one start from its example, by its button. */
async function openExample(page: Page): Promise<void> {
  await page.goto("/workspace/repair");
  await page.getByTestId("repair-start-example").click();
  await openSteps(page);
}

/** Every step of the model tree opened: only the load and the plies are open when the page opens (ADR-0227 amendment 4). */
async function openSteps(page: Page): Promise<void> {
  await expect(page.getByTestId("repair-ply-list")).toBeAttached(); // the repair worked, so the tree is at rest
  await page.getByTestId("repair-rail").locator("details").evaluateAll((all) => all.forEach((el) => { (el as HTMLDetailsElement).open = true; }));
}

/** A line of one of the menus over the model. */
async function fromMenu(page: Page, menu: "result" | "layers" | "view" | "more", line: string): Promise<void> {
  await page.getByTestId(`repair-menu-${menu}`).click();
  await page.getByTestId(line).click();
  await page.keyboard.press("Escape"); // a list of things shown or not stays open
}
async function pickPart(page: Page, label: string): Promise<void> {
  await page.getByTestId("repair-menu-more").click();
  await page.getByTestId("repair-part-pick").selectOption({ label });
  await page.keyboard.press("Escape");
}

test("a patch repair is picked at the FEA start and opens with none stated; the example is a tap away and shows the bondline worked by hand (ADR-0135)", async ({ page }) => {
  const sent = await playRepairs(page);
  await page.goto("/workspace");
  await page.getByTestId("workspace-tiles").locator("[data-workspace=fea]").click();
  await page.getByTestId("fea-start-kinds").locator("[data-kind=repair]").click();
  await expect(page).toHaveURL(/\/workspace\/repair\/?(?:\?c=[^&]*)?$/);
  await expect(page.locator(".cv-kind > span")).toHaveText("FEA · Patch repair");
  // nothing is stated, so nothing is worked and no value is shown that the engineer did not give
  await expect(page.getByTestId("repair-start-example")).toBeVisible();
  await expect(page.getByTestId("repair-applied-load")).toHaveValue("");
  await expect(page.getByTestId("repair-headline")).toHaveCount(0);
  await page.waitForTimeout(700);
  expect(sent).toEqual([]);
  await page.getByTestId("repair-start-example").click();
  await expect(page.getByTestId("project-name")).toHaveValue("Example stepped patch repair");
  await expect(page.getByTestId("repair-headline")).toHaveText("Largest bondline shear 12.65 MPa under 100 N/mm");
  await expect(page.getByTestId("repair-detail")).toHaveText("By hand, at the inner end of the ledge of step 1. The adhesive reaches its elastic limit in shear at 237.1 N/mm. Not the repair's strength: the adhesive yields before it fails. No factor of safety is applied.");
  // the card carries the verdict; the hand calculation's answer in full is under Details (results plan, slice 2)
  await expect(page.getByTestId("card-verdict")).toHaveText("The adhesive is elastic at 100 N/mm. By hand, the adhesive reaches its elastic limit at 237.1 N/mm.");
  // and says whose repair it is, over the answer, until its values are set (amendment 2)
  await expect(page.getByTestId("answer-basis")).toHaveText("This is our example repair, not yours: every value here is the example's.");
  expect(sent[0].repair).toEqual(ANSWER.repair); // the description itself, as the repair file reads
  await expect(page.getByTestId("project-status")).toHaveText("Worked by hand on every change. Kept in this browser.");
  // the repair in 3D is the stage (results plan, slice 4; ADR-0158): its bond coloured by hand until the slice is solved
  await expect(page.getByTestId("repair-stage")).toHaveAttribute("data-shows", "model");
  await expect(page.getByTestId("repair-model")).toHaveAttribute("data-source", "hand");
  await expect(page.getByTestId("repair-legend")).toContainText("Shear stress, MPa");
  await expect(page.getByTestId("repair-legend")).toContainText("100 N/mm, by hand");
  await expect(page.getByTestId("repair-legend")).toContainText("Thickness drawn 16 times.");
  await expect(page.getByTestId("repair-spot-shear")).toHaveText("Peak shear 12.65 MPa, by hand");
  await fromMenu(page, "more", "repair-show-drawings");
  // the slice as the engine cut it: every rectangle drawn, the laminate's, the patch's and the adhesive's
  const slice = page.getByTestId("repair-slice");
  await expect(slice).toBeVisible();
  await expect(slice.locator("rect[data-kind=parent]")).toHaveCount(ANSWER.report.regions.filter((g: { kind: string; r0: number }) => g.kind === "parent" && g.r0 < 78.125).length);
  expect(await slice.locator("rect[data-kind=adhesive]").count()).toBeGreaterThan(4);
  await expect(page.getByTestId("repair-slice-legend")).toContainText("patch and cover plies");
  await expect(page.getByTestId("repair-slice-caption")).toContainText("The thickness is drawn about 9 times larger than the length.");
  // the chart under it: the hand calculation alone until the slice is solved
  const chart = page.getByTestId("repair-bond-chart");
  await expect(chart.locator("polyline[data-series=hand]")).toHaveCount(1);
  await expect(chart.locator("polyline[data-series=shear]")).toHaveCount(0);
  await expect(page.getByTestId("repair-bond-chart-key")).toContainText("Shear by hand");
  await expect(page.getByTestId("repair-rows").locator("dt")).toHaveText(["Largest shear, by hand", "Where"]); // no value of a slice that is not solved
  // the answer's values in the band under the model, and what they are not; the conversation beside it (ADR-0227 amendment 2)
  await expect(page.getByTestId("repair-rows").locator("dd")).toHaveText(["12.65 MPa", "inner end of the ledge of step 1"]);
  await expect(page.getByTestId("repair-not-strength")).toHaveText("Not the repair's strength: the adhesive yields before it fails. No factor of safety is applied.");
  await expect(page.getByTestId("repair-no-chat")).toHaveCount(0);
  await expect(page.getByLabel("Message the repair assistant")).toBeVisible();
  await expect(page.getByTestId("repair-chat")).toContainText("Nothing changes until you tap Apply");
  // the details hold the hand calculation's table, the peak's row marked, and what the analysis is not
  await page.getByTestId("details-toggle").click();
  await expect(page.getByTestId("repair-lap").locator("tbody tr")).toHaveCount(5);
  await expect(page.getByTestId("repair-lap").locator("tr[data-peak=true] th")).toHaveText("Ledge of step 1");
  await expect(page.getByTestId("repair-lap")).not.toContainText("× 10"); // a zero of the arithmetic prints as 0
  await expect(page.getByTestId("repair-sizes")).toContainText("Plies removed, plies left");
  await expect(page.getByTestId("repair-limits").locator("li")).toHaveCount(9);
});

test("the words for a patch repair open its page from the FEA start, and a question about one offers it", async ({ page }) => {
  await playRepairs(page);
  await page.goto("/workspace/fea");
  const box = page.getByLabel("Message the FEA assistant");
  await box.fill("what is a scarf repair?");
  await box.press("Enter");
  // the question is answered in words (here the service has no answer for it), and the repair's page is offered under it, not opened
  await expect(page.getByTestId("fea-start-answer").last()).toBeVisible();
  await expect(page).toHaveURL(/\/workspace\/fea\/?$/);
  await box.fill("a bonded repair over an open hole");
  await box.press("Enter");
  await expect(page).toHaveURL(/\/workspace\/repair\/?(?:\?c=[^&]*)?$/); // a repair, though an open hole is a coupon's word too
  await expect(page.getByTestId("repair-start-example")).toBeVisible();
});

test("a change is worked once the typing settles, a refusal keeps the last answer in the engine's words, and the repair is kept over a reload", async ({ page }) => {
  const sent = await playRepairs(page, (body) => {
    const steps = (body.repair?.steps ?? {}) as Record<string, unknown>;
    const layup = (body.repair?.parent as Record<string, unknown> | undefined)?.layup;
    return Array.isArray(layup) && layup.length === 3 ? { status: 422, body: { detail: "4 steps of 1 plies remove 4 plies, and the laminate has 3" } } : { status: 200, body: ANSWER };
  });
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  // the drawings, not the 3D repair: under the test runner's software graphics each frame of the 3D view takes a seventh of a second,
  // and the frames drawn as the page settles would stretch the gap between two keystrokes past the time the typing takes to settle
  await fromMenu(page, "more", "repair-show-drawings");
  const before = sent.length;
  const load = page.getByTestId("repair-applied-load");
  await load.fill("12");
  await load.fill("120");
  await expect.poll(() => sent.length).toBe(before + 1); // one request for the settled value, not one a keystroke
  expect((sent.at(-1)?.repair?.applied as Record<string, unknown>).load).toBe(120);
  await load.fill("heavy");
  await expect(page.getByText("Not a number.")).toBeVisible();
  await page.waitForTimeout(600);
  expect(sent.length).toBe(before + 1); // what does not read is not sent
  await load.fill("120");
  const plies = page.getByTestId("repair-parent-layup");
  await plies.fill("45, 0, -45"); // the shape is CAD's now (ADR-0157): a laminate too thin for its steps is refused the same way
  await expect(page.getByTestId("repair-problem")).toHaveText("The repair calculation: 4 steps of 1 plies remove 4 plies, and the laminate has 3");
  await expect(page.getByTestId("repair-answer")).toContainText("The results shown are for the last repair that could be worked.");
  await expect(page.getByTestId("repair-headline")).toHaveText("Largest bondline shear 12.65 MPa under 100 N/mm");
  await expect(page.getByTestId("repair-solve-button")).toBeDisabled(); // a repair the engine refuses is not solved
  await plies.fill("45, 0, -45, 90, 90, -45, 0, 45");
  await expect(page.getByTestId("repair-problem")).toHaveCount(0);
  await page.getByTestId("project-name").fill("Skin repair at frame 12");
  await expect.poll(() => sent.at(-1)?.repair?.title).toBe("Skin repair at frame 12");
  await page.reload();
  await expect(page.getByTestId("project-name")).toHaveValue("Skin repair at frame 12"); // kept in this browser
  await expect(page.getByTestId("repair-applied-load")).toHaveValue("120");
  await page.getByTestId("repair-example").click();
  await expect(page.getByTestId("project-name")).toHaveValue("Example stepped patch repair");
});

test("the slice is solved on request: its stresses join the chart, its tables the details, and a change says the solve is of the repair as it was", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  await expect(page.getByTestId("repair-needs")).toHaveCount(0);
  await page.getByTestId("repair-solve-here").click();
  await expect(page.getByTestId("repair-rows").locator("dt")).toHaveText(["Largest shear, solved slice", "Largest peel, solved slice", "First ply at a strength", "Largest shear, by hand"]);
  await expect(page.getByTestId("repair-rows").locator("dd")).toHaveText(["11.55 MPa", "4.164 MPa", "460.3 N/mm", "12.65 MPa"]);
  // the model opens on the stress along the load of every solved element, the graph on the ply that carries the most of it
  await expect(page.getByTestId("repair-model")).toHaveAttribute("data-colour", "load");
  await expect(page.getByTestId("repair-model")).toHaveAttribute("data-elements", "6344");
  await expect(page.getByTestId("repair-spot-load")).toContainText("Largest along the load");
  await expect(page.getByTestId("repair-chart").locator("polyline[data-series]")).toHaveCount(1);
  // the graph takes the stress the model shows: the slice's shear under the hand calculation's
  await fromMenu(page, "result", "repair-colour-shear");
  await expect(page.getByTestId("repair-chart").locator("polyline[data-series]")).toHaveCount(2);
  await expect(page.getByTestId("card-verdict")).toHaveText("Elastic at 100 N/mm. The adhesive reaches its elastic limit in shear first, at 259.8 N/mm on the linear slice; by hand, 237.1 N/mm.");
  expect(solves).toHaveLength(1);
  expect(solves[0].repair).toEqual(ANSWER.repair);
  expect(solves[0].cut_faces).toBe("open");
  await expect(page.getByTestId("project-status")).toHaveText("Worked by hand and as a solved slice. Kept in this browser.");
  // the 3D repair takes the solved slice's values (ADR-0158), then the drawings one tap away
  await expect(page.getByTestId("repair-model")).toHaveAttribute("data-source", "slice");
  await expect(page.getByTestId("repair-spot-shear")).toHaveText("Peak shear 11.55 MPa, solved slice");
  await expect(page.getByTestId("repair-spot-ply")).toHaveText("First ply at a strength, 460.3 N/mm");
  await expect(page.getByTestId("repair-label-load")).toHaveText("100 N/mm");
  await expect(page.getByTestId("repair-label-held")).toHaveText("Held flat below");
  await expect(page.getByTestId("repair-spot-peel")).toHaveCount(0); // one peak at a time, the one the colours show
  await fromMenu(page, "result", "repair-colour-peel");
  await expect(page.getByTestId("repair-spot-peel")).toHaveText("Peak peel 4.164 MPa, solved slice");
  await expect(page.getByTestId("repair-chart").locator("polyline[data-series]")).toHaveCount(1);
  await fromMenu(page, "more", "repair-show-drawings");
  const chart = page.getByTestId("repair-bond-chart");
  expect(await chart.locator("polyline[data-series=shear]").count()).toBeGreaterThan(0);
  expect(await chart.locator("polyline[data-series=peel]").count()).toBeGreaterThan(0);
  await expect(page.getByTestId("repair-bond-chart-key")).toContainText("Peel, solved slice");
  await expect(page.getByTestId("repair-solve-status")).toContainText("largest peel 4.164 MPa");
  await page.getByTestId("details-toggle").click();
  await expect(page.getByTestId("repair-slice-model")).toContainText("Solved as 6,344 eight-node plane elements held flat, 38,838 equations");
  await expect(page.getByTestId("repair-two-differ")).toContainText("The two answers differ here: the adhesive's largest shear is 12.65 MPa by hand and 11.55 MPa on the slice; its elastic limit in shear 237.1 N/mm by hand and 259.8 N/mm on the slice, 10 % higher.");
  const lines = page.getByTestId("repair-slice-lines");
  await expect(lines).toContainText("Largest shear 11.55 MPa, 37.29 mm from the middle (the adhesive on the ledge of step 2); by hand 12.65 MPa.");
  await expect(lines).toContainText("The adhesive reaches its elastic limit in shear at 259.8 N/mm; by hand 237.1 N/mm. Not the repair's strength: the adhesive yields before it fails. No factor of safety is applied.");
  await expect(lines).toContainText("First ply by maximum stress: laminate ply 6 (−45°), transverse tension, at 460.3 N/mm");
  await expect(page.getByTestId("repair-boundaries").locator("tbody tr")).toHaveCount(SOLVE.report.boundaries.length);
  await expect(page.getByTestId("repair-plies").locator("tbody tr")).toHaveCount(6);
  await expect(page.getByTestId("repair-force-chart").locator("polyline[data-series=laminate]")).toHaveCount(1);
  await page.getByTestId("details-close").click();
  // the cut faces' choice belongs to the solve: changing it, or the repair, makes the solve one of the repair as it was
  await page.getByTestId("repair-cut-faces").selectOption("bonded");
  await expect(page.getByTestId("repair-slice-short")).toHaveText("The slice was solved for the repair as it was. Solve it again for this one.");
  await expect(page.getByTestId("card-verdict")).toContainText("By hand, the adhesive reaches its elastic limit at"); // a stale solve leads nothing
  await expect(chart.locator("polyline[data-series=shear]")).toHaveCount(0); // its lines would stand under a slice they do not belong to
  await page.getByTestId("repair-solve-button").click();
  await expect.poll(() => solves.length).toBe(2);
  expect(solves[1].cut_faces).toBe("bonded");
  await expect(page.getByTestId("repair-rows")).toContainText("Largest shear, solved slice");
  await page.reload();
  await expect(page.getByTestId("repair-rows")).toContainText("Largest shear, solved slice"); // the solve is kept with the repair
  await expect(page.getByTestId("repair-cut-faces")).toHaveValue("bonded");
});

/** The middle of the part of the model's area the floating panels leave clear, where the view frames the model. */
async function framedMiddle(page: Page): Promise<{ x: number; y: number }> {
  const stage = (await page.getByTestId("ws-stage").boundingBox())!;
  const free = await page.getByTestId("workspace-shell").evaluate((el) => ["l", "r", "t", "b"].map((e) => parseFloat((el as HTMLElement).style.getPropertyValue(`--free-${e}`)) || 0));
  return { x: stage.x + (free[0] + stage.width - free[1]) / 2, y: stage.y + (free[2] + stage.height - free[3]) / 2 };
}

test("at most four buttons and More stand over the model, each worked by the keyboard, and one place is shown on the model, the graph and the list (ADR-0227 amendment 4)", async ({ page }) => {
  await playRepairs(page);
  await page.goto("/workspace/repair");
  await page.getByTestId("repair-start-example").click();
  await page.getByTestId("repair-solve-here").click();
  await expect(page.getByTestId("repair-model")).toHaveAttribute("data-source", "slice");
  await expect(page.getByTestId("repair-model")).toHaveAttribute("data-drawn", "true");
  expect(await page.getByTestId("repair-model-controls").locator("button, select").count()).toBeLessThanOrEqual(5);
  // the tree is short: the load and the plies open, every other step folded under its value
  const open = await page.getByTestId("repair-rail").locator("details[open]").evaluateAll((all) => all.map((el) => el.id));
  expect(open).toEqual(["panel-repair-loads", "panel-repair-laminate"]);
  await expect(page.locator("#panel-repair-damage .ws-panel-note")).toHaveText("300 × 200 mm, 4 steps");
  await expect(page.locator("#panel-repair-adhesive .ws-panel-note")).toHaveText("Yields at 30 MPa");
  // the keyboard: opened on the choice made, moved with the arrows, chosen with Enter, and Escape goes back to the button
  const result = page.getByTestId("repair-menu-result");
  await result.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("repair-colour-load")).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await expect(page.getByTestId("repair-colour-peel")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(result).toBeFocused();
  await expect(result).toHaveText("Peel stress");
  await page.keyboard.press("ArrowDown");
  await expect(page.getByTestId("repair-colour-peel")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(result).toBeFocused();
  await expect(result).toHaveAttribute("aria-expanded", "false");
  // a row of the answer picks its place: the result it is of, the graph's point and the model's part
  await page.getByTestId("repair-rows").getByRole("button", { name: "11.55 MPa" }).click();
  await expect(result).toHaveText("Shear stress");
  await expect(page.getByTestId("repair-part")).toHaveAttribute("data-part", "Adhesive on the ledge of step 2");
  await expect(page.getByTestId("repair-chart-readout")).toContainText("mm: shear");
  // the pointer on the graph: the same solved point named on the model
  const chart = (await page.getByTestId("repair-chart").boundingBox())!;
  await page.mouse.move(chart.x + chart.width * 0.35, chart.y + chart.height * 0.5);
  const said = (await page.getByTestId("repair-chart-readout").textContent())!, [, from, value] = /^(.*): shear (.*)$/.exec(said)!;
  await expect(page.getByTestId("repair-hover")).toContainText(`Shear stress ${value}`);
  await expect(page.getByTestId("repair-hover")).toContainText(`${from} from the middle`);
  await page.mouse.click(chart.x + chart.width * 0.35, chart.y + chart.height * 0.5);
  await page.mouse.move(5, 5);
  await expect(page.getByTestId("repair-hover")).toBeHidden();
  await expect(page.getByTestId("repair-chart-readout")).toHaveText(said); // a press keeps the point
  await expect(page.getByTestId("repair-part")).toContainText(value);
  // a ply of the list: lit under the pointer, picked by a press, and let go by a second press
  const ply = page.getByTestId("repair-ply-list").getByRole("button", { name: "Patch 3 0°" });
  await expect(page.getByTestId("repair-ply-list").getByRole("button")).toHaveCount(13);
  await ply.hover();
  await expect(page.getByTestId("repair-hover")).toHaveText("Patch ply 3 (0°)");
  await ply.click();
  await expect(page.getByTestId("repair-model")).toHaveAttribute("data-picked", "Patch ply 3 (0°)");
  await expect(page.getByTestId("repair-model")).toHaveAttribute("data-inside", "false");
  await ply.click();
  await expect(page.getByTestId("repair-part")).toHaveCount(0);
});

test("the repair in 3D: a part clicked or picked names its own values, the bond coloured on the cut along the load from the hand calculation, then the solved slice (ADR-0158)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  const model = page.getByTestId("repair-model");
  await expect(model.locator("canvas")).toBeVisible();
  await expect(model).toHaveAttribute("data-drawn", "true");
  // a click in the middle of the view lands on the repair, and the words are the part's own
  const middle = await framedMiddle(page);
  await page.mouse.click(middle.x, middle.y);
  const part = page.getByTestId("repair-part");
  const name = await part.getAttribute("data-part");
  const region = ANSWER.report.regions.find((g: { name: string }) => g.name === name);
  expect(region, `the click named ${name}`).toBeTruthy();
  await expect(part.getByTestId("repair-part-title")).toHaveText(name!.replace("(-", "(−"));
  await page.getByTestId("repair-part-close").click();
  await expect(part).toHaveCount(0);
  // the adhesive picked from the list, by hand: its largest shear is the hand calculation's, and peel needs the slice
  await pickPart(page, "Adhesive on the ledge of step 1");
  await expect(part).toHaveAttribute("data-part", "Adhesive on the ledge of step 1");
  await expect(part).toContainText("Worked along the load only: its values are on the cut along the load, by hand.");
  await expect(part).toContainText("The hand calculation's largest shear is here: 12.65 MPa, at the inner end of the ledge of step 1.");
  await page.getByTestId("repair-menu-result").click();
  await expect(page.getByTestId("repair-colour-peel")).toHaveAttribute("aria-disabled", "true");
  await expect(page.getByTestId("repair-colour-peel")).toContainText("solve the slice for it"); // and why
  await page.keyboard.press("Escape");
  // solved: the slice's values, its peaks marked, and peel on its own scale
  await page.getByTestId("repair-solve-here").click();
  await expect(model).toHaveAttribute("data-source", "slice");
  await expect(part).toHaveCount(0); // a point is the values' own: new values clear it
  await pickPart(page, "Adhesive on the ledge of step 2");
  await expect(part).toContainText("The slice's largest shear is here: 11.55 MPa, a mean over 0.1 mm of bond, 37.29 mm from the middle.");
  await pickPart(page, "Laminate ply 6 (−45°)");
  await expect(part).toContainText("In the solved slice it reaches a strength by maximum stress at 460.3 N/mm, in transverse tension");
  await expect(part).toContainText("It is the first ply to reach a strength.");
  await fromMenu(page, "result", "repair-colour-peel");
  await expect(model).toHaveAttribute("data-colour", "peel");
  await expect(page.getByTestId("repair-legend")).toContainText("Peel stress, MPa");
  await expect(page.getByTestId("repair-legend")).toContainText("100 N/mm, solved slice");
  await expect(model).toHaveAttribute("data-inside", "false"); // the patch is there until it is hidden
  await fromMenu(page, "layers", "repair-inside");
  await expect(model).toHaveAttribute("data-inside", "true");
  await page.keyboard.press("Escape");
  await fromMenu(page, "layers", "repair-inside");
  await page.keyboard.press("Escape");
  await fromMenu(page, "view", "repair-look-section");
  await expect(model).toHaveAttribute("data-view", "section");
  await expect(page.getByTestId("repair-menu-result")).toHaveText("Peel stress");
  // square on to the cut, the middle of the view is the cut along the load: a click there names the point's own values
  await page.getByTestId("repair-part-close").click();
  await page.waitForTimeout(300); // the view framed
  await page.mouse.click(middle.x, middle.y);
  await expect(part).toBeVisible();
  const there = await part.getAttribute("data-part");
  expect(ANSWER.report.regions.some((g: { name: string }) => g.name === there)).toBe(true);
});

/** What the service answers when a solved slice is asked for at another load (ADR-0132 amendment 5), played from the fixture's solve. */
function atLoad(load: number) {
  const f = load / 100, r = structuredClone(SOLVE.report), by = (v: number[]) => v.map((x) => x * f);
  r.load = load; r.scaled_from = 100;
  r.bond.peak_shear.value *= f; r.bond.peak_peel.value *= f;
  for (const l of r.bond.lines) { l.shear = by(l.shear); l.peel = by(l.peel); }
  for (const p of r.elements.parts) { p.along = by(p.along); p.through = by(p.through); p.shear = by(p.shear); }
  for (const p of r.plies) { p.along.load = by(p.along.load); p.along.stress = by(p.along.stress); if (p.along.used) p.along.used = by(p.along.used); }
  return { ...SOLVE, headline: `Under ${load} N/mm`, report: r };
}

test("the load's slider: a slice held flat goes with the load, worked by the service from the solve, and where it cannot it is out of date (ADR-0132 amendment 5)", async ({ page }) => {
  await playRepairs(page);
  const asked: { repair: { applied: { load: number } }; solved_for: { applied: { load: number } }; report: { load: number; scaled_from?: number } }[] = [];
  let refuse = false;
  await page.route("**/v1/repairs/scale", (route) => {
    const body = route.request().postDataJSON(); asked.push(body);
    return refuse ? route.fulfill({ status: 422, contentType: "application/json", body: JSON.stringify({ detail: "The slice is solved again" }) })
      : route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(atLoad(body.repair.applied.load)) });
  });
  await openExample(page);
  await page.getByTestId("repair-solve-here").click();
  const model = page.getByTestId("repair-model"), legend = page.getByTestId("repair-legend"), rows = page.getByTestId("repair-rows"), slider = page.getByTestId("repair-load-slider");
  await expect(model).toHaveAttribute("data-source", "slice");
  await expect(slider).toHaveAttribute("aria-valuetext", "100 N/mm");
  await slider.fill("150");
  await expect(page.locator("#repair-applied-load")).toHaveValue("150"); // the number and the slider are one value
  await expect(model).toHaveAttribute("data-source", "slice"); // the last values stay while the new ones are worked
  await expect(legend).toContainText("150 N/mm, from the slice solved at 100");
  await expect(rows).toContainText("17.32 MPa");
  await expect(page.getByTestId("repair-slice-short")).toHaveCount(0);
  // the next load is worked from the solve itself, not from a slice already worked for another load
  await slider.fill("210");
  await expect(legend).toContainText("210 N/mm");
  expect(asked.map((a) => [a.repair.applied.load, a.solved_for.applied.load, a.report.load, a.report.scaled_from])).toEqual([[150, 100, 100, undefined], [210, 100, 100, undefined]]);
  // back at the load solved, the solve itself, with nothing asked
  await slider.fill("105"); await slider.press("ArrowLeft");
  await expect(legend).toContainText("100 N/mm, solved slice");
  await expect(rows).toContainText("11.55 MPa");
  // refused: out of date, with the solve offered again
  refuse = true;
  await slider.fill("180");
  await expect(page.getByTestId("repair-slice-short")).toHaveText("The slice was solved for the repair as it was. Solve it again for this one.");
  await expect(page.getByTestId("repair-solve-here")).toHaveText("Solve the slice again");
  await expect(model).toHaveAttribute("data-source", "hand");
});

test("the cut slides through the repair with its faces drawn again, only the middle has values, and what it took is given back (ADR-0158 amendment 2)", async ({ page }) => {
  await page.addInitScript(() => { // how many buffers the page's drawings hold
    const at = window as unknown as { held: number }; at.held = 0;
    const gl = WebGL2RenderingContext.prototype, make = gl.createBuffer, drop = gl.deleteBuffer;
    gl.createBuffer = function () { at.held += 1; return make.call(this); }; gl.deleteBuffer = function (b) { if (b) at.held -= 1; drop.call(this, b); };
  });
  await playRepairs(page);
  await openExample(page);
  await page.getByTestId("repair-solve-here").click();
  const model = page.getByTestId("repair-model"), cut = page.getByTestId("repair-cut"), said = page.getByTestId("repair-cut-said"), legend = page.getByTestId("repair-legend");
  await expect(model).toHaveAttribute("data-source", "slice");
  await expect(said).toHaveText("Middle, solved here");
  await expect(page.getByTestId("repair-spot-load")).toBeVisible();
  await cut.fill("30");
  await expect(said).toHaveText("30 mm off the middle");
  await expect(model).toHaveAttribute("data-cut", "30");
  await expect(model).toHaveAttribute("data-colour", "none");
  await expect(legend).toContainText("No values on this cut");
  await expect(legend).toContainText("Only the cut through the middle is solved.");
  await expect(page.locator("[data-testid=repair-spot-load], [data-testid=repair-spot-ply]")).toHaveCount(0);
  // moved by the keyboard, and back and forth: the faces of the cuts before are gone
  await cut.focus();
  await page.keyboard.press("ArrowRight");
  await expect(said).toHaveText("32.5 mm off the middle");
  const held = () => page.evaluate(() => (window as unknown as { held: number }).held);
  const through = async () => { for (const v of [-60, -30, 15, 45, 60, 30]) { await cut.fill(String(v)); await page.waitForTimeout(60); } await page.waitForTimeout(200); return held(); };
  const first = await through(); await through(); await through();
  expect(await through()).toBeLessThanOrEqual(first);
  await cut.fill("-100");
  await expect(said).toHaveText("Whole panel");
  // a result picked, or a row of the answer, is on the cut through the middle
  await fromMenu(page, "result", "repair-colour-shear");
  await expect(said).toHaveText("Middle, solved here");
  await cut.fill("20");
  await page.getByTestId("repair-rows").getByRole("button", { name: "4.164 MPa" }).click();
  await expect(model).toHaveAttribute("data-cut", "0");
  await expect(page.getByTestId("repair-part")).toBeVisible();
});

test("pulled apart, each part goes up with its label, and a click still names the part under it; motion is left out where the device asks (ADR-0158 amendment 2)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  await page.getByTestId("repair-solve-here").click();
  const model = page.getByTestId("repair-model"), pull = page.getByTestId("repair-apart");
  await expect(model).toHaveAttribute("data-source", "slice");
  await expect(model).toHaveAttribute("data-moving", "false");
  const spot = page.getByTestId("repair-spot-load"), held = page.getByTestId("repair-label-held"), at = async (l: typeof spot) => (await l.boundingBox())!.y;
  await expect(spot).toBeVisible();
  const gap = (await at(held)) - (await at(spot));
  await pull.click();
  await expect(pull).toHaveAttribute("aria-pressed", "true");
  await expect(model).toHaveAttribute("data-moving", "false"); // at once: this device asks for reduced motion
  await expect.poll(async () => (await at(held)) - (await at(spot))).toBeGreaterThan(gap + 15);
  // the part under the pointer is the part named
  const middle = await framedMiddle(page);
  await page.mouse.click(middle.x, middle.y - 60);
  if (await page.getByTestId("repair-part").count()) expect(ANSWER.report.regions.map((g: { name: string }) => g.name)).toContain(await page.getByTestId("repair-part").getAttribute("data-part"));
  await page.getByTestId("repair-apart-slider").fill("0.5");
  await expect(page.getByTestId("repair-apart-slider-said")).toHaveText("50 %");
  await pull.click();
  await expect(page.getByTestId("repair-apart-slider")).toHaveCount(0);
  await expect(model).toHaveAttribute("data-apart", "0");
  // with motion allowed it glides, and settles
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.evaluate(() => {
    const el = document.querySelector("[data-testid=repair-model]")!, seen: string[] = []; (window as unknown as { seen: string[] }).seen = seen;
    new MutationObserver(() => seen.push(el.getAttribute("data-moving")!)).observe(el, { attributes: true, attributeFilter: ["data-moving"] });
  });
  await pull.click();
  await expect.poll(() => page.evaluate(() => (window as unknown as { seen: string[] }).seen.includes("true"))).toBe(true);
  await expect(model).toHaveAttribute("data-moving", "false");
});

test("each element on the cut has the legend's own colour for the value the pointer reads on it, whatever the result (ADR-0063 amendment 6)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  await page.getByTestId("repair-solve-here").click();
  const model = page.getByTestId("repair-model");
  await expect(model).toHaveAttribute("data-source", "slice");
  await fromMenu(page, "layers", "repair-mesh");
  await fromMenu(page, "layers", "repair-labels");
  await fromMenu(page, "view", "repair-look-section");
  const field = (values: number[][]) => { const all = values.flat(); return { low: Math.min(...all), high: Math.max(...all) }; };
  type Sent = { along: number[]; through: number[]; shear: number[] };
  const parts = SOLVE.report.elements.parts as Sent[], middle = await framedMiddle(page);
  for (const [id, scale] of [["load", field(parts.map((p) => p.along))], ["shear", field(parts.map((p) => p.shear.map(Math.abs)))], ["used", field(SOLVE.report.plies.map((p: { along: { used: number[] } }) => p.along.used.map((v) => 100 * v)))]] as const) {
    await fromMenu(page, "result", `repair-colour-${id}`);
    await page.mouse.move(5, 5);
    await page.waitForTimeout(400);
    const points = Array.from({ length: 60 }, (_, k) => ({ x: Math.round(middle.x - 150 + 27 * (k % 12)), y: Math.round(middle.y - 38 + 17 * Math.floor(k / 12)) }));
    const seen = await coloursAt(page, points); // off an edge line and off a label
    let read = 0;
    for (const [k, colour] of seen.entries()) {
      if (!colour) continue;
      await page.mouse.move(points[k].x, points[k].y);
      const text = await page.getByTestId("repair-hover").textContent(), value = /^(?:Stress along the load|Shear stress|Strength used) (−?[\d.]+)(?: MPa| %)/.exec(text ?? "");
      if (!value) continue; // outside the model, or a part with none of the result
      const v = Number(value[1].replace("−", "-")), at = (12 * (v - scale.low)) / (scale.high - scale.low);
      if (Math.abs(at - Math.round(at)) < 0.02) continue; // on the edge of a band as the value is rounded
      const want = BANDS[Math.min(11, Math.max(0, Math.floor(at)))], rgb = [1, 3, 5].map((i) => parseInt(want.slice(i, i + 2), 16));
      rgb.forEach((c, i) => expect(Math.abs(c - colour[i]), `${id} at ${points[k].x}, ${points[k].y}: ${text} is ${want}, drawn ${colour}`).toBeLessThanOrEqual(1));
      read += 1;
    }
    expect(read, `${id}: enough elements read`).toBeGreaterThan(15);
  }
});

test("the patch analysis is answered, its largest shear marked on the 3D repair, and a point clicked becomes what the chat is about (ADR-0159)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  const model = page.getByTestId("repair-model");
  await expect(model).toHaveAttribute("data-drawn", "true");
  const part = page.getByTestId("repair-part");
  // by hand: the founder's words are answered, not read as a change; the hand calculation's peak is marked on the cut along the load
  const hand = await ask(page, "Give me the patch analysis");
  await expect(hand.getByTestId("repair-chat-heading")).toHaveText("Adhesive elastic at 100 N/mm; limit 237.1 N/mm by hand");
  await expect(hand.getByTestId("chat-steps").locator("li")).toHaveText(["Read the hand calculation", "Checked the adhesive's shear along the lap", "Marked the largest shear on the cut along the load"]);
  await expect(model).toHaveAttribute("data-colour", "shear");
  await expect(part).toHaveAttribute("data-part", "Adhesive on the ledge of step 1");
  await expect(part).toContainText("The hand calculation's largest shear is here: 12.65 MPa, at the inner end of the ledge of step 1.");
  await expect(hand.getByTestId("chat-suggest")).toHaveCount(0); // by hand its next step is the solve it offers
  await hand.getByTestId("repair-chat-solve").click();
  await expect(model).toHaveAttribute("data-source", "slice");
  await expect(part).toHaveCount(0); // new values clear the point
  // solved: the slice's first limit and peaks, its largest shear marked on the ledge of step 2, one more step offered
  const solved = await ask(page, "give me the patch analysis");
  await expect(solved.getByTestId("repair-chat-heading")).toHaveText("Elastic at 100 N/mm; first limit at 259.8 N/mm");
  await expect(solved).toContainText("Largest peel 4.164 MPa, 62.45 mm from the middle");
  await expect(part).toHaveAttribute("data-part", SOLVE.report.bond.peak_shear.part);
  await expect(part).toContainText(`The slice's largest shear is here: ${Number(Math.abs(SOLVE.report.bond.peak_shear.value).toPrecision(4))} MPa`);
  await page.getByTestId("repair-part-close").click();
  await solved.getByTestId("chat-show-mark").click();
  await expect(part).toHaveAttribute("data-part", SOLVE.report.bond.peak_shear.part);
  await expect(solved.getByTestId("chat-suggest")).toHaveText("Preview one more step");
  // the point asked about from the model: its own values in the chat, and "here" is that point until it is cleared
  const title = await part.getByTestId("repair-part-title").innerText();
  await part.getByTestId("repair-part-ask").click();
  const subject = page.getByTestId("chat-subject");
  await expect(subject).toContainText(`About: ${title}`);
  await expect(page.getByTestId("repair-chat-answer").last().getByTestId("repair-chat-heading")).toHaveText(title);
  const here = await ask(page, "what's the shear here?");
  await expect(here.getByTestId("repair-chat-heading")).toHaveText(title);
  await expect(here).toContainText("along the load: shear");
  await page.getByTestId("chat-subject-clear").click();
  await expect(subject).toHaveCount(0);
  const peak = await ask(page, "what's the shear here?");
  await expect(peak.getByTestId("repair-chat-heading")).not.toHaveText(title);
});

test("a question of another repair is told which repair the result is for, and an answer says which repair it was read from (ADR-0136 amendment 13)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  for (const question of ["What is the elastic limit with a bondline of 0.3 mm?", "What is the largest shear stress at twice the load?", "What should I change if the hole is 60 mm?"]) {
    const told = await ask(page, question);
    await expect(told).toHaveAttribute("data-kind", "other-case");
    await expect(told).toContainText("The repair worked: a flush repair, deepest cut 25 mm, 4 steps each 12.5 mm");
    await expect(told).not.toContainText("12.65");
    await expect(told).not.toContainText("237.1");
  }
  const answer = await ask(page, "What is the largest shear stress with 4 steps?");
  await expect(answer.getByTestId("repair-chat-heading")).toContainText("12.65 MPa");
  await expect(answer.getByTestId("chat-solved-for")).toContainText("Solved for: a flush repair, deepest cut 25 mm, 4 steps each 12.5 mm");
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/repair-other-case.png` });
});

test("the plies' largest stress and the first ply are answered as a ply's and marked on that ply of the 3D repair (ADR-0136 amendment)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  const model = page.getByTestId("repair-model");
  await expect(model).toHaveAttribute("data-drawn", "true");
  const hand = await ask(page, "Give me the patch analysis");
  await hand.getByTestId("repair-chat-solve").click();
  await expect(model).toHaveAttribute("data-source", "slice");
  const part = page.getByTestId("repair-part");
  const plies = await ask(page, "whats the largest stress in the plies");
  await expect(plies.getByTestId("repair-chat-heading")).toHaveText("13.92 MPa tension across the fibres, laminate ply 6 (−45°)");
  await expect(part).toHaveAttribute("data-part", SOLVE.report.first_ply.name);
  await page.getByTestId("repair-part-close").click();
  const first = await ask(page, "where is the max stress and how big is it?");
  await expect(first.getByTestId("repair-chat-heading")).toContainText("by hand");
  await expect(part).toHaveAttribute("data-part", SOLVE.report.bond.peak_shear.part);
});

test("the repair's limits are worked out one tap under the answer, the slice's with the hand calculation beside it (ADR-0160)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("repair-model")).toHaveAttribute("data-drawn", "true");
  // by hand: the elastic limit as the load stated scaled, asked for in words
  const hand = await ask(page, "how was the elastic limit calculated?");
  await expect(hand.getByTestId("repair-chat-heading")).toHaveText("Elastic limit 237.1 N/mm by hand: the working");
  await expect(hand.getByTestId("chat-working-step")).toHaveCount(2);
  await expect(hand.getByTestId("chat-working-value")).toHaveText(["100 N/mm", "12.6529 MPa", "30 MPa"]);
  await expect(hand.getByTestId("chat-working-equation")).toContainText("237.1");
  // solved: the analysis carries its working one tap deeper, the slice's limits and the hand calculation's beside them
  const analysis = await ask(page, "Give me the patch analysis");
  await analysis.getByTestId("repair-chat-solve").click();
  await expect(page.getByTestId("repair-model")).toHaveAttribute("data-source", "slice");
  const solved = await ask(page, "give me the patch analysis");
  await solved.getByTestId("chat-working-toggle").click();
  await expect(solved.getByTestId("chat-working-step")).toHaveCount(4);
  await expect(solved.getByTestId("chat-working-where")).toHaveText("Under 100 N/mm, by the solved slice with the hand calculation beside it.");
  await expect(solved.getByTestId("chat-working-source")).toHaveText(["From: Finite element theory, 11.2 What is read back.", "From: Finite element theory, 11.2 What is read back.",
    "From: Laminate theory, 16. Stepped lap bond.", "From: Finite element theory, 11.2 What is read back."]);
  await expect(solved.getByTestId("chat-working-equation").nth(1)).toContainText("237.1");
  const shown = await ask(page, "show me the working");
  await expect(shown.getByTestId("repair-chat-heading")).toHaveText("First limit 259.8 N/mm: the working");
  await expect(shown.getByTestId("chat-working")).toHaveAttribute("data-open", "true");
  expect(bannedIn(await page.getByTestId("repair-chat").innerText())).toEqual([]);
});

test("a solve that cannot be made says so and keeps the page as it was, and a repair that lacks what the solve needs says what", async ({ page }) => {
  await playRepairs(page, (body) => {
    const adhesive = (body.repair?.adhesive ?? {}) as Record<string, unknown>;
    return { status: 200, body: adhesive.poisson === undefined ? { ...ANSWER, repair: body.repair, needs: [{ path: "adhesive.poisson", words: "the adhesive's Poisson's ratio" }] } : ANSWER };
  }, () => ({ status: 503, body: { detail: "The slice cannot be solved right now. Try again in a minute." } }));
  await openExample(page);
  await page.getByTestId("repair-solve-here").click();
  await expect(page.getByTestId("repair-solve-problem")).toHaveText("Analysis is unavailable right now. Your inputs are kept; try again in a minute, and contact us if it continues.");
  await expect(page.getByTestId("repair-rows").locator("dt")).toHaveText(["Largest shear, by hand", "Where"]); // no value of a slice that is not solved
  await page.getByTestId("repair-adhesive-poisson").fill("");
  await expect(page.getByTestId("repair-needs")).toHaveText("The solve of the slice still needs the adhesive's Poisson's ratio.");
  await expect(page.getByTestId("repair-solve-button")).toBeDisabled();
  await expect(page.getByTestId("repair-solve-here")).toHaveCount(0);
  await expect(page.getByTestId("repair-slice-short")).toHaveText("The solve of the slice still needs the adhesive's Poisson's ratio.");
});

test("the bond is followed until it lets go on request: the load in this model joins the card, the path and the bond's state the details and the report, never as a strength (ADR-0140)", async ({ page }) => {
  const sent = await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  await expect(page.getByTestId("repair-bond-short")).toHaveCount(0); // nothing is said of a run that was not made
  await expect(page.getByTestId("repair-bond-needs")).toHaveCount(0);
  await page.getByTestId("repair-bond-here").click();
  await expect(page.getByTestId("repair-bond-short")).toHaveText("Bond followed: it first softens at 209 N/mm and lets go at 1,321 N/mm in this model. Not the repair's strength. No factor of safety is applied.");
  await expect(page.getByTestId("card-verdict")).toHaveText("Elastic at 100 N/mm. The bond starts to soften first, at 209 N/mm.");
  expect(bonds).toHaveLength(1);
  expect(bonds[0].repair).toEqual(ANSWER.repair); // the description itself, and nothing else: the load is what the run finds
  expect(Object.keys(bonds[0])).toEqual(["repair"]);
  await expect(page.getByTestId("repair-bond-here")).toHaveCount(0); // followed for this repair: nothing to follow again
  await expect(page.getByTestId("repair-bond-status")).toContainText("The bond lets go at 1,321 N/mm in this model.");
  await page.getByTestId("details-toggle").click();
  const section = page.getByTestId("repair-bond-section");
  await expect(section.getByRole("heading", { level: 3 })).toHaveText("The bond followed until it lets go");
  await expect(page.getByTestId("repair-bond-model")).toContainText("Followed as 3,045 eight-node plane elements held flat, with the bond as 319 pairs of points along its 62.1 mm");
  const lines = page.getByTestId("repair-bond-lines");
  await expect(lines).toContainText("The bond first softens at 209 N/mm, 37.35 mm from the middle (the adhesive on the ledge of step 2)");
  await expect(lines).toContainText("In this model the bond lets go at 1,321 N/mm: the load grows no further, and falls as the bond parts.");
  await expect(lines).toContainText("At that load 18.48 mm of the bond's 62.1 mm is softening and none has parted.");
  await expect(page.getByTestId("repair-bond-not")).toHaveText("Not the repair's strength: the plies are not checked for damage, and the load follows the fracture energies stated. No factor of safety is applied.");
  await expect(page.getByTestId("repair-bond-table").locator("tbody tr")).toHaveCount(BOND.report.let_go.lines.length);
  await expect(page.getByTestId("repair-bond-table").locator("tbody tr").first()).toContainText("Adhesive on the floor");
  // the path: every settled state as a point of one line, the two loads marked and named
  const curve = page.getByTestId("repair-load-curve");
  await expect(curve.locator("polyline[data-series=load]")).toHaveCount(1);
  expect((await curve.locator("polyline[data-series=load]").getAttribute("points"))!.trim().split(" ")).toHaveLength(BOND.report.curve.load.length);
  await expect(curve.locator("[data-mark=onset] text")).toHaveText("first softens, 209 N/mm");
  await expect(curve.locator("[data-mark=let-go] text")).toHaveText("lets go, 1,321 N/mm");
  await curve.hover();
  await expect(page.getByTestId("repair-load-curve-key")).toContainText(/N\/mm with [\d.]+ mm of the bond past its strength; the panel's end has moved [\d.]+ mm/);
  // the adhesive's shear along the bond, as it first softens and as it lets go
  const spread = page.getByTestId("repair-let-go-chart");
  expect(await spread.locator("polyline[data-series=let-go]").count()).toBe(BOND.report.let_go.lines.length);
  expect(await spread.locator("polyline[data-series=onset]").count()).toBe(BOND.report.onset.lines.length);
  // the slice was not solved, so nothing is said of the plies beside the bond's load
  await expect(page.getByTestId("repair-bond-ply-before")).toHaveCount(0);
  expect(bannedIn(await section.innerText())).toEqual([]); // no tool and no machinery named (ADR-0091)
  await page.getByTestId("details-close").click();
  // the chat answers from the run, and still gives no verdict
  const fell = await ask(page, "when does the bond let go?");
  await expect(fell.getByTestId("repair-chat-heading")).toHaveText("The bond lets go at 1,321 N/mm in this model");
  await expect(fell).toContainText("Not the repair's strength");
  const verdict = await ask(page, "is it strong enough?");
  await expect(verdict.getByTestId("repair-chat-heading")).toHaveText("This page gives no strength or verdict");
  await expect(verdict).toContainText("With the bond followed, it lets go at 1,321 N/mm in this model.");
  // the report has it, as its own section, while it belongs to the repair
  await page.goto("/workspace/repair/report");
  await expect(page.getByTestId("repair-report")).toHaveAttribute("data-state", "ready");
  await expect(page.getByTestId("repair-report-bond-line")).toHaveText("Bond followed: it first softens at 209 N/mm and lets go at 1,321 N/mm in this model. Not the repair's strength. No factor of safety is applied.");
  await expect(page.getByRole("heading", { level: 2 })).toHaveText(["Summary", "1. The repair as stated", "2. The repair as measured", "3. The bondline by hand", "4. The bond followed until it lets go", "5. What these numbers are not"]);
  await expect(page.getByTestId("repair-report-bond").getByTestId("repair-load-curve")).toBeVisible();
  await expect(page.getByTestId("repair-report-stated")).toContainText("Fracture energy, shear");
  expect(bannedIn(await page.locator("main").innerText())).toEqual([]);
  await page.getByTestId("repair-report-back").click();
  // kept with the repair over a reload; a change makes it a run of the repair as it was
  await expect(page.getByTestId("repair-bond-short")).toContainText("lets go at 1,321 N/mm in this model");
  // with the slice solved too, the page says a ply reaches a strength in it before the bond lets go
  await page.getByTestId("repair-solve-here").click();
  await expect(page.getByTestId("repair-rows")).toContainText("Largest shear, solved slice");
  await page.getByTestId("details-toggle").click();
  await expect(page.getByTestId("repair-bond-ply-before")).toHaveText("Before that load, in the solved slice, laminate ply 6 (−45°) reaches a strength at 460.3 N/mm: from there the plies' damage, which this run leaves out, would change the answer.");
  await page.getByTestId("details-close").click();
  await page.getByTestId("repair-applied-load").fill("120");
  await expect.poll(() => (sent.at(-1)?.repair?.applied as Record<string, unknown>).load).toBe(120);
  await expect(page.getByTestId("repair-bond-short")).toHaveText("The bond was followed for the repair as it was. Follow it again for this one.");
  await expect(page.getByTestId("repair-bond-here")).toHaveText("Follow the bond again");
  const stale = await ask(page, "when does the bond let go?");
  await expect(stale.getByTestId("repair-chat-heading")).toHaveText("The bond is not followed yet");
  await stale.getByTestId("repair-chat-bond").click();
  await expect.poll(() => bonds.length).toBe(2);
  expect((bonds[1].repair?.applied as Record<string, unknown>).load).toBe(120);
  await expect(page.getByTestId("repair-bond-short")).toContainText("Bond followed:");
});

test("a bond that cannot be followed says what it needs or why, and the chat starts a run by its words (ADR-0140)", async ({ page }) => {
  const needs = [{ path: "adhesive.peel_energy", words: "the bond's fracture energy in peel" }];
  await playRepairs(page, (body) => {
    const adhesive = (body.repair?.adhesive ?? {}) as Record<string, unknown>;
    return { status: 200, body: adhesive.peel_energy === undefined ? { ...ANSWER, repair: body.repair, bond_needs: needs } : ANSWER };
  });
  follow.bond = () => ({ status: 422, body: { detail: "The panel is too short for the far field: the strain at its end is not the laminate theory's" } });
  await openExample(page);
  await page.getByTestId("repair-bond-here").click();
  await expect(page.getByTestId("repair-bond-problem")).toHaveText("The bond's run: The panel is too short for the far field: the strain at its end is not the laminate theory's");
  await expect(page.getByTestId("repair-bond-short")).toHaveCount(0);
  // the fields are the repair file's: the two energies, in the load's unit
  await expect(page.getByTestId("repair-adhesive-shear-energy")).toHaveValue("2");
  await page.getByTestId("repair-adhesive-peel-energy").fill("");
  await expect(page.getByTestId("repair-bond-needs")).toHaveText("To follow the bond until it lets go, the repair still needs the bond's fracture energy in peel.");
  await expect(page.getByTestId("repair-bond-button")).toBeDisabled();
  await expect(page.getByTestId("repair-bond-here")).toHaveCount(0);
  const refused = await ask(page, "follow the bond");
  await expect(refused.getByTestId("repair-chat-heading")).toHaveText("The bond cannot be followed yet");
  await expect(refused).toContainText("It still needs the bond's fracture energy in peel.");
  await page.getByTestId("repair-adhesive-peel-energy").fill("0.5");
  await expect(page.getByTestId("repair-bond-button")).toBeEnabled(); // once the engine has read the repair again
  await expect(page.getByTestId("repair-bond-needs")).toHaveCount(0);
  follow.bond = () => ({ status: 200, body: BOND });
  const started = await ask(page, "follow the bond until it lets go");
  await expect(started.getByTestId("repair-chat-followed")).toContainText("The bond lets go at 1,321 N/mm in this model");
  await expect(started.getByTestId("repair-chat-followed")).toContainText("Not the repair's strength");
  // a question of the run is answered from it: where it starts, and set against the plies once the slice is solved
  const where = await ask(page, "where does the bond soften first");
  await expect(where.getByTestId("repair-chat-heading")).toHaveText("Bond first softens at 209 N/mm, 37.35 mm from the middle");
  const alone = await ask(page, "does the bond fail before the plies?");
  await expect(alone.getByTestId("repair-chat-heading")).toHaveText("The bond lets go at 1,321 N/mm in this model; the plies' loads are not worked here");
  const energy = await ask(page, "set the peel fracture energy to 0.3 N/mm");
  await expect(energy.getByTestId("repair-chat-heading")).toHaveText("Not a change the chat makes");
  // a service that follows no bonds: the page offers no run
  await page.unrouteAll({ behavior: "wait" });
  const { bond_needs: _none, ...older } = ANSWER;
  await playRepairs(page, () => ({ status: 200, body: older }));
  await page.reload();
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  await expect(page.getByTestId("repair-bond-button")).toHaveCount(0);
  await expect(page.getByTestId("repair-bond-here")).toHaveCount(0);
});

test("the repair is carried until it cannot hold the load as a job: its stage while it runs, then the two loads on the card, in the details, the report and the chat, never as a strength (ADR-0141)", async ({ page }) => {
  const sent = await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  await expect(page.getByTestId("repair-plies-short")).toHaveCount(0); // nothing is said of a run that was not made
  await expect(page.getByTestId("repair-plies-needs")).toHaveCount(0);
  carry.looks = 1e9; // under way until the test lets it end
  await page.getByTestId("repair-plies-here").click();
  // the job is started with the description alone, and the page says what it is doing while it looks again
  await expect(page.getByTestId("repair-plies-short")).toHaveText("Carrying the repair: raising the load…");
  expect(carries).toHaveLength(1);
  expect(carries[0].repair).toEqual(ANSWER.repair);
  expect(Object.keys(carries[0]).sort()).toEqual(["finer", "repair"]);
  expect(carries[0].finer).toBe(0);
  await expect(page.getByTestId("repair-plies-here")).toBeDisabled();
  await expect(page.getByTestId("repair-plies-here")).toHaveText("Carrying the repair…");
  const waiting = await ask(page, "what is the largest load it carries");
  await expect(waiting.getByTestId("repair-chat-heading")).toHaveText("The repair is being carried now");
  // it goes on over a reload: the job is kept with the repair, and looked at again
  await page.reload();
  await expect(page.getByTestId("repair-plies-short")).toHaveText("Carrying the repair: raising the load…");
  expect(carries).toHaveLength(1); // not started twice
  carry.looks = 0;
  await expect(page.getByTestId("repair-plies-short")).toHaveText("Carried with the plies damaging: this mesh gives 1,159 N/mm in this model and not 1,164 N/mm; a break had begun by then, so it may read high. Not the repair's strength. No factor of safety is applied.");
  await expect(page.getByTestId("repair-plies-here")).toHaveCount(0); // carried for this repair: nothing to carry again here
  await expect(page.getByTestId("repair-plies-status")).toHaveText("This mesh gives 1,159 N/mm in this model. It does not carry 1,164 N/mm. A break had begun by then, so these loads are what this mesh gives and may read high. Not the repair's strength: plies parting from each other are not followed, and the load follows the fracture energies stated. No factor of safety is applied.");
  await expect(page.getByTestId("repair-plies-button")).toHaveText("Carry the repair again");
  // the details: the model, the two loads, what had failed, every load held, and that this is one mesh
  await page.getByTestId("details-toggle").click();
  const section = page.getByTestId("repair-plies-section");
  await expect(section.getByRole("heading", { level: 3 })).toHaveText("The repair carried until it cannot hold the load");
  await expect(page.getByTestId("repair-plies-model")).toContainText("Carried as 6,322 eight-node plane elements held flat, none longer than 0.361 mm (a crack can soften in an element up to 0.903 mm), with the bond as 489 pairs of points");
  const lines = page.getByTestId("repair-plies-lines");
  await expect(lines).toContainText("The first softening is at 208 N/mm: the bond.");
  await expect(lines).toContainText("This mesh gives 1,159 N/mm in this model. It holds 1,159 N/mm and does not hold 1,164 N/mm.");
  await expect(page.getByTestId("repair-plies-failed").locator("li")).toHaveText([
    "15.12 mm of the bond's 62.1 mm is past its strength and still carrying, and none has parted.",
    "13 of the 6,322 elements of ply are broken across the fibres, 0 of them through; the worst is in patch ply 4 (45°), 37.41 mm from the middle.",
    "4,556 of the 6,322 elements of ply are cracked along the fibres, 39 of them through; the worst is in laminate ply 4 (90°), 13.69 mm from the middle.",
  ]);
  await expect(lines).toContainText("What gives is not settled by this run: at that load 15.12 mm of the bond is past its strength and still carrying, none has parted");
  await expect(page.getByTestId("repair-plies-mesh")).toHaveText("This is one mesh. Carry it on a finer one to see how far the load moves with the mesh.");
  await expect(page.getByTestId("repair-plies-not")).toHaveText("Not the repair's strength: plies parting from each other are not followed, and the load follows the fracture energies stated. No factor of safety is applied.");
  const rows = page.getByTestId("repair-plies-table").locator("tbody tr");
  await expect(rows).toHaveCount(PLIES.report.levels.length);
  await expect(rows.last().locator("th, td")).toHaveText(["1,159", "2.04", "15.12", "0", "4,556", "13"]);
  // the curve: every load held as a point of one line, the first softening and the largest load named, the load not held dashed
  const curve = page.getByTestId("repair-held-curve");
  expect((await curve.locator("polyline[data-series=held]").getAttribute("points"))!.trim().split(" ")).toHaveLength(PLIES.report.levels.length + 1);
  await expect(curve.locator("[data-mark=level]")).toHaveCount(PLIES.report.levels.length);
  await expect(curve.locator("[data-mark=onset] text")).toHaveText("first softens, 208 N/mm");
  await expect(curve.locator("[data-mark=held] text")).toHaveText("holds 1,159, not 1,164 N/mm (dashed)");
  await expect(curve.locator("[data-mark=not-held]")).toHaveCount(1);
  await curve.hover();
  await expect(page.getByTestId("repair-held-curve-key")).toContainText(/Held at [\d,.]+ N\/mm: the panel's end has moved [\d.]+ mm/);
  expect(bannedIn(await section.innerText())).toEqual([]); // no tool and no machinery named (ADR-0091)
  await page.getByTestId("details-close").click();
  // a second run, on a finer mesh, is asked for under Solve and says how far the load moved
  const solvePanel = page.locator("#panel-repair-solve"); // the chat's answer above may have opened it already
  if (!(await solvePanel.evaluate((panel) => (panel as HTMLDetailsElement).open))) await solvePanel.locator("> summary").click();
  carry.looks = 1;
  await page.getByTestId("repair-plies-finer-button").click();
  await expect(page.getByTestId("repair-plies-finer-status")).toHaveText("On a mesh a fifth finer (7,458 elements against 6,322) that mesh gives 1,162 N/mm: the load moves 0.31 % between the two meshes.");
  expect(carries).toHaveLength(2);
  expect(carries[1].finer).toBe(1);
  await expect(page.getByTestId("repair-plies-finer-button")).toHaveText("Carry it on the finer mesh again");
  // a break set the load, so it is offered settled on three meshes: the run two steps finer joins the two done runs (ADR-0141 amendment 7)
  await expect(page.getByTestId("repair-plies-settle-offer")).toContainText("One mesh does not settle this load: it is what this mesh gives.");
  await page.getByTestId("repair-plies-settle-button").click();
  await expect(page.getByTestId("repair-plies-settle-status")).toHaveText(SETTLED);
  expect(carries).toHaveLength(3);
  expect(carries[2].finer).toBe(2);
  expect(carries[2].settles).toEqual([PLIES.job_id, PLIES_FINER.job_id]);
  await expect(page.getByTestId("repair-plies-settle-button")).toHaveText("Settle on three meshes again");
  await expect(page.getByTestId("repair-plies-settle-offer")).toHaveCount(0);
  await page.getByTestId("details-toggle").click();
  await expect(page.getByTestId("repair-plies-mesh")).toContainText("the load moves 0.31 % between the two meshes");
  await expect(page.getByTestId("repair-plies-mesh")).toContainText(SETTLED);
  await page.getByTestId("details-close").click();
  // the chat answers from the run: the load with what it does not carry, what had failed, a yes or no, and still no verdict
  const most = await ask(page, "what is the largest load it carries");
  await expect(most.getByTestId("repair-chat-heading")).toHaveText("This mesh gives 1,159 N/mm in this model");
  await expect(most).toContainText("It holds 1,159 N/mm and does not hold 1,164 N/mm.");
  await expect(most).toContainText("the load moves 0.31 % between the two meshes");
  await expect(most).toContainText(SETTLED);
  await expect(most).toContainText("Not the repair's strength");
  const fibres = await ask(page, "do the fibres break");
  await expect(fibres.getByTestId("repair-chat-heading")).toHaveText("Yes: fibres are broken in 13 elements at 1,159 N/mm");
  const first = await ask(page, "does the bond fail before the plies?");
  await expect(first.getByTestId("repair-chat-heading")).toHaveText("This run does not settle which gives first");
  const verdict = await ask(page, "is it strong enough?");
  await expect(verdict.getByTestId("repair-chat-heading")).toHaveText("This page gives no strength or verdict");
  await expect(verdict).toContainText("With the plies damaging as well, this mesh gives 1,159 N/mm in this model and not 1,164 N/mm; a break had begun by then, so it may read high.");
  // the report has it as its own section, with the finer mesh beside it
  await page.goto("/workspace/repair/report");
  await expect(page.getByTestId("repair-report")).toHaveAttribute("data-state", "ready");
  await expect(page.getByTestId("repair-report-plies-line")).toHaveText("Carried with the plies damaging: this mesh gives 1,159 N/mm in this model and not 1,164 N/mm; a break had begun by then, so it may read high. Not the repair's strength. No factor of safety is applied.");
  await expect(page.getByRole("heading", { level: 2 })).toHaveText(["Summary", "1. The repair as stated", "2. The repair as measured", "3. The bondline by hand", "4. The repair carried until it cannot hold the load", "5. What these numbers are not"]);
  const printed = page.getByTestId("repair-report-plies");
  await expect(printed.getByTestId("repair-held-curve")).toBeVisible();
  await expect(printed.getByTestId("repair-plies-mesh")).toContainText("On a mesh a fifth finer (7,458 elements against 6,322) that mesh gives 1,162 N/mm");
  await expect(printed.getByTestId("repair-plies-mesh")).toContainText(SETTLED);
  await expect(page.getByTestId("repair-report-stated")).toContainText("Energy of a fibre break, pulled");
  await expect(page.getByTestId("repair-limits")).toContainText("the load it carries in this model is not the repair's strength");
  expect(bannedIn(await page.locator("main").innerText())).toEqual([]);
  await page.getByTestId("repair-report-back").click();
  // a change makes it a run of the repair as it was: said on the card and in the chat, and carried again from the chat
  await expect(page.getByTestId("card-verdict")).toBeVisible(); // the page has its conversation: until then nothing can be typed (ADR-0235)
  await page.getByTestId("repair-applied-load").fill("120");
  await expect.poll(() => (sent.at(-1)?.repair?.applied as Record<string, unknown>).load).toBe(120);
  await expect(page.getByTestId("repair-plies-short")).toHaveText("The repair was carried as it was. Carry it again for this one.");
  await expect(page.getByTestId("repair-plies-here")).toHaveText("Carry the repair again");
  await expect(page.getByTestId("repair-plies-finer-button")).toHaveCount(0); // a finer mesh is offered for a run of this repair only
  await expect(page.getByTestId("repair-plies-settle-button")).toHaveCount(0); // and so is settling it
  const stale = await ask(page, "what is the largest load it carries");
  await expect(stale.getByTestId("repair-chat-heading")).toHaveText("The repair is not carried to that load yet");
  await expect(stale).toContainText("It was carried as it was: carry it again for the repair as it stands.");
  carry.looks = 0;
  await stale.getByTestId("repair-chat-plies").click();
  await expect.poll(() => carries.length).toBe(4);
  expect((carries[3].repair?.applied as Record<string, unknown>).load).toBe(120);
  await expect(page.getByTestId("repair-plies-short")).toContainText("Carried with the plies damaging:");
});

test("a value nobody measured takes a low and a high, which are sent with the repair, and its load is then said from the low to the high (ADR-0141 amendment 14)", async ({ page }) => {
  const sent = await playRepairs(page);
  await openExample(page);
  const id = "repair-adhesive-shear-energy", value = ANSWER.repair.adhesive.shear_energy as number;
  await page.getByTestId(`${id}-range`).click();
  await page.getByTestId(`${id}-low`).fill(String(value / 2));
  await expect(page.getByTestId(`${id}-range`)).toContainText("Give both, as numbers.");
  await page.getByTestId(`${id}-high`).fill(String(value * 0.9));
  await expect(page.getByTestId(`${id}-range`)).toContainText("The value must be between its low and its high.");
  await page.getByTestId(`${id}-high`).fill(String(value * 2));
  await expect(page.getByTestId(`${id}-range`).getByRole("alert")).toHaveCount(0);
  await expect.poll(() => (sent.at(-1)?.repair as Record<string, unknown> | undefined)?.range).toEqual({ "adhesive.shear_energy": [value / 2, value * 2] });
  // the run's own answer with a made-up low and high round it
  const run = { path: null, ended: "closed", why: "held", gives: "bond", onset: 80, patch_off: { load: 600, after: 590 }, of_mesh: false, elements: 1, element_size: 1, seconds: 1 };
  const end = { path: null, open: false, of_mesh: false };
  const range = { values: [{ path: "adhesive.shear_energy", name: "the adhesive's fracture energy in shear", low: value / 2, stated: value, high: value * 2, unit: "N/mm" }],
    runs: [{ ...run, which: "low", held: 700, not_held: 710 }, { ...run, which: "high", held: 1300, not_held: 1310, gives: "plies" }],
    low: { ...end, which: "low", held: 700 }, high: { ...end, which: "high", held: 1300 }, moves: 0.52, missed: 0, decides: ["adhesive.shear_energy"], patch_off: { load: 600, after: 590 }, onset: 80 };
  if (process.env.SHOTS) await page.locator("#panel-repair-adhesive").screenshot({ path: `${process.env.SHOTS}/0-fields.png` });
  carry.looks = 0;
  carry.done = () => ({ ...PLIES, report: { ...PLIES.report, range } });
  await page.getByTestId("repair-plies-here").click();
  await expect(page.getByTestId("repair-plies-short")).toContainText("this mesh gives 700 to 1,300 N/mm in this model. It rests on the adhesive's fracture energy in shear: until it is measured, go by the low load, 700 N/mm, the lowest of the runs made, with the adhesive's fracture energy in shear at its low");
  await expect(page.getByTestId("card-verdict")).toContainText("Past its first limit at 100 N/mm.");
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/1-page.png` });
  await page.getByTestId("details-toggle").click();
  await expect(page.getByTestId("repair-plies-range")).toContainText("at its low value");
  await expect(page.getByTestId("repair-plies-order")).toContainText("The earliest the patch starts to come off, over the low and the high stated, is between 590 and 600 N/mm.");
  const said = await ask(page, "what is the largest load it carries");
  await expect(said.getByTestId("repair-chat-heading")).toHaveText("This mesh gives 700 to 1,300 N/mm in this model");
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/2-details.png` });
});

test("settling a break-set load on three meshes carries it one step finer first when no such run is done, then two steps finer (ADR-0141 amendment 7)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  carry.looks = 0;
  await page.getByTestId("repair-plies-here").click();
  await expect(page.getByTestId("repair-plies-short")).toContainText("this mesh gives 1,159 N/mm");
  const solvePanel = page.locator("#panel-repair-solve");
  if (!(await solvePanel.evaluate((panel) => (panel as HTMLDetailsElement).open))) await solvePanel.locator("> summary").click();
  carry.looks = 1;
  await page.getByTestId("repair-plies-settle-button").click();
  await expect(page.getByTestId("repair-plies-settle-status")).toHaveText(SETTLED);
  expect(carries.map((sent) => sent.finer)).toEqual([0, 1, 2]);
  expect(carries[1].settles).toBeUndefined();
  expect(carries[2].settles).toEqual([PLIES.job_id, PLIES_FINER.job_id]);
  await expect(page.getByTestId("repair-plies-finer-status")).toContainText("On a mesh a fifth finer (7,458 elements against 6,322)");
  // it is kept over a reload, and not started again
  await page.reload();
  if (!(await solvePanel.evaluate((panel) => (panel as HTMLDetailsElement).open))) await solvePanel.locator("> summary").click();
  await expect(page.getByTestId("repair-plies-settle-status")).toHaveText(SETTLED);
  expect(carries).toHaveLength(3);
});
test("a ply run that is refused or stopped says why, a repair that lacks what it needs says what, and the chat starts one by its words (ADR-0141)", async ({ page }) => {
  await playRepairs(page);
  const queued = { ...PLIES, state: "queued", stage: null, stages_done: [], finished_at: null, headline: null, report: null };
  // refused at the door: the service's own sentence, and the page as it was
  carry.start = () => ({ status: 422, body: { detail: "The slice would have 52,000 elements, more than the 40,000 a run is given: a shorter panel makes a model it carries" } });
  await openExample(page);
  await page.getByTestId("repair-plies-here").click();
  await expect(page.getByTestId("repair-plies-problem-here")).toContainText("The slice would have 52,000 elements, more than the 40,000 a run is given");
  await expect(page.getByTestId("repair-plies-short")).toHaveCount(0);
  // stopped on the way: the job's own message, as an alert, and the run can be started again
  carry.start = () => ({ status: 202, body: queued });
  carry.done = () => ({ ...queued, state: "stopped", finished_at: PLIES.finished_at, message: "The run was stopped at the time it is given (540 s) before it held any load. A shorter panel makes a model it finishes." });
  carry.looks = 0;
  await page.getByTestId("repair-plies-here").click();
  await expect(page.getByTestId("repair-plies-short")).toHaveText("The run was stopped at the time it is given (540 s) before it held any load. A shorter panel makes a model it finishes.");
  await expect(page.getByTestId("repair-plies-short")).toHaveAttribute("role", "alert");
  await expect(page.getByTestId("repair-plies-here")).toHaveText("Carry the repair again");
  // the chat starts one by its words and shows it when it is done
  carry.done = (id) => (id === PLIES_FINER.job_id ? PLIES_FINER : PLIES);
  carry.seen = {};
  carry.looks = 1;
  const started = await ask(page, "carry it until it cannot hold the load");
  await expect(started.getByTestId("repair-chat-carried")).toContainText("This mesh gives 1,159 N/mm in this model");
  await expect(started.getByTestId("repair-chat-carried")).toContainText("It holds 1,159 N/mm and does not hold 1,164 N/mm.");
  await expect(started.getByTestId("repair-chat-carried")).toContainText("Not the repair's strength");
  // the fields are the repair file's: four energies for a typed or a library ply, all or none
  const energies = page.getByTestId("repair-parent-energies");
  await expect(energies.locator("input")).toHaveCount(4);
  await expect(energies.locator("input").first()).toHaveValue("80");
});

test("the other kind of repair, a patch bonded on top, has its own steps and its own answer", async ({ page }) => {
  const sent = await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("panel-repair-cover")).toBeVisible();
  await page.getByTestId("repair-example-external").click();
  await expect(page.getByTestId("repair-headline")).toHaveText("Largest bondline shear 21.33 MPa under 100 N/mm");
  expect(sent.at(-1)?.repair).toEqual(EXTERNAL.repair);
  await expect(page.getByTestId("repair-kind")).toHaveValue("external");
  await expect(page.getByTestId("panel-repair-cover")).toHaveCount(0); // a patch on top has no cover plies
  await expect(page.getByTestId("repair-patch-layup")).toHaveValue("0, 45, -45, 0, 0, 90");
  await expect(page.getByTestId("repair-from-cad").locator("[data-key=patch_overlap] dd")).toHaveText("15 mm");
  await expect(page.getByTestId("repair-cut-faces")).toHaveCount(0); // nothing is cut in steps
  await fromMenu(page, "more", "repair-show-drawings");
  await expect(page.getByTestId("repair-slice-caption")).toContainText("inward to the hole's edge, 12.5 mm from the middle");
  // changing the kind keeps the laminate and takes what only the other kind states from its example
  await page.getByTestId("repair-kind").selectOption("flush");
  await expect.poll(() => (sent.at(-1)?.repair as Record<string, unknown>).kind).toBeUndefined();
  expect((sent.at(-1)?.repair as Record<string, unknown>).patch).toBeUndefined();
  expect((sent.at(-1)?.repair?.parent as Record<string, unknown>).layup).toEqual([45, 0, -45, 90, 90, -45, 0, 45]);
});

test("the repair is saved as a repair file and opened from one through the engine, and its solids download as a STEP file", async ({ page }) => {
  const sent = await playRepairs(page, (body) => body.toml !== undefined
    ? (body.toml.includes("kind = \"external\"") ? { status: 200, body: EXTERNAL } : { status: 422, body: { detail: "The repair has tables it does not read: wing" } })
    : { status: 200, body: ANSWER });
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const saving = page.waitForEvent("download");
  await page.getByTestId("repair-save").click();
  const saved = await saving;
  expect(saved.suggestedFilename()).toBe("example-stepped-patch-repair.toml");
  expect(readFileSync(await saved.path(), "utf-8")).toBe(readFileSync("tests/fixtures/repair/example-saved.toml", "utf-8"));
  const file = page.getByTestId("repair-file");
  await file.setInputFiles({ name: "wrong.toml", mimeType: "text/plain", buffer: Buffer.from("title = \"A wing\"\n[wing]\n") });
  await expect(page.getByTestId("repair-file-note")).toHaveText("wrong.toml was not opened: The repair calculation: The repair has tables it does not read: wing");
  await expect(page.getByTestId("project-name")).toHaveValue("Example stepped patch repair"); // a file the engine refuses changes nothing
  await file.setInputFiles({ name: "on-top.toml", mimeType: "text/plain", buffer: readFileSync("tests/fixtures/repair/external-saved.toml") });
  await expect(page.getByTestId("repair-file-note")).toHaveText("on-top.toml opened.");
  await expect(page.getByTestId("project-name")).toHaveValue("Example patch bonded on top");
  await expect(page.getByTestId("repair-headline")).toHaveText("Largest bondline shear 21.33 MPa under 100 N/mm");
  expect(sent.filter((s) => s.toml !== undefined)).toHaveLength(2);
  expect(sent.filter((s) => s.repair && (s.repair as Record<string, unknown>).kind === "external")).toHaveLength(0); // the opened file's answer is not asked for twice
  const stepping = page.waitForEvent("download");
  await page.getByTestId("repair-step").click();
  const step = await stepping;
  expect(step.suggestedFilename()).toBe("example-patch-bonded-on-top.step");
  expect(shapes[0].repair).toEqual(EXTERNAL.repair);
  await expect(page.getByTestId("repair-step-note")).toHaveText("example-patch-bonded-on-top.step saved: 3 solids, in millimetres.");
  await expect(page.getByTestId("repair-solids").locator("tbody tr")).toHaveCount(4);
});

test("the report lays the repair out for paper: what is stated, the slice, the hand calculation and the solved slice that belongs to it", async ({ page }) => {
  const sent = await playRepairs(page);
  await openExample(page);
  await page.getByTestId("repair-solve-here").click();
  await expect(page.getByTestId("repair-rows")).toContainText("Largest shear, solved slice");
  const opening = page.context().waitForEvent("page");
  await page.getByTestId("repair-report-link").click();
  const report = await opening;
  await playRepairs(report);
  await report.reload(); // the new tab asked before its API was played
  await expect(report.getByTestId("repair-report")).toHaveAttribute("data-state", "ready");
  await expect(report.getByTestId("repair-report-title")).toHaveText("Example stepped patch repair");
  await report.evaluate(() => window.dispatchEvent(new Event("beforeprint")));
  await expect(report).toHaveTitle("example-stepped-patch-repair-report"); // while it prints: the name the browser offers for the PDF
  await report.evaluate(() => window.dispatchEvent(new Event("afterprint")));
  await expect(report).toHaveTitle(/Patch repair report/);
  const summary = report.getByTestId("repair-report-summary");
  await expect(summary).toContainText("Largest bondline shear 12.65 MPa under 100 N/mm.");
  await expect(summary).toContainText("Not the repair's strength: the adhesive yields before it fails. No factor of safety is applied.");
  await expect(report.getByTestId("repair-report-solve-line")).toContainText("Solved slice: Under 100 N/mm: largest bondline shear 11.55 MPa");
  await expect(report.getByRole("heading", { level: 2 })).toHaveText(["Summary", "1. The repair as stated", "2. The repair as measured", "3. The bondline by hand", "4. The solved slice", "5. What these numbers are not"]);
  const stated = report.getByTestId("repair-report-stated");
  await expect(stated).toContainText("IM7 / 8552");
  await expect(stated).toContainText("[45/0/−45/90/90/−45/0/45], 8 plies");
  await expect(stated).toContainText("100 N/mm");
  await expect(report.getByTestId("repair-slice")).toBeVisible();
  await expect(report.getByTestId("repair-lap").locator("tbody tr")).toHaveCount(5);
  await expect(report.getByTestId("repair-bond-chart").locator("polyline[data-series=peel]").first()).toBeVisible();
  await expect(report.getByTestId("repair-plies").locator("tbody tr")).toHaveCount(6);
  await expect(report.getByTestId("repair-limits").locator("li")).toHaveCount(9);
  await expect(report.getByTestId("repair-report-bond")).toHaveCount(0); // the bond was not followed, so the report has no section for it
  await expect(report.getByTestId("repair-report-print")).toBeEnabled();
  // on paper: the page's own buttons and the site's header are not printed, and the sheet is white
  await report.emulateMedia({ media: "print" });
  await expect(report.getByTestId("repair-report-print")).toBeHidden();
  await expect(report.locator(".site-header")).toBeHidden();
  expect(await report.getByTestId("repair-report").evaluate((el) => getComputedStyle(el).backgroundColor)).toBe("rgb(255, 255, 255)");
  await report.emulateMedia({ media: "screen" });
  // the report names no tool and no machinery either (ADR-0091)
  expect(bannedIn(await report.locator("main").innerText())).toEqual([]);
  await report.close();
  // a repair changed since its slice was solved: the report leaves the solve out and says so
  await page.getByTestId("repair-applied-load").fill("120");
  await expect.poll(() => (sent.at(-1)?.repair?.applied as Record<string, unknown>).load).toBe(120);
  await page.goto("/workspace/repair/report");
  await expect(page.getByTestId("repair-report-solve-line")).toHaveText("The slice was solved for an earlier state of this repair, so its results are left out of this report.");
  await expect(page.getByTestId("repair-report-slice")).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 2 })).toHaveCount(5);
  await page.getByTestId("repair-report-back").click();
  await expect(page).toHaveURL(/\/workspace\/repair\/?\?c=/);
});

/** Sends one message in the repair's chat and gives its answer: the last one in the chat. */
test("words typed in the start box reach the repair's chat through the FEA start: read when they say more than a repair, at the head of its talk when they only ask for one (ADR-0124 amendment 1)", async ({ page }) => {
  await playRepairs(page);
  const sentence = "a bonded patch repair of a carbon skin with 4 steps, pulled at 300 N/mm";
  for (const [typed, read] of [[sentence, true], ["set up a patch repair", false]] as const) {
    await page.goto("/workspace");
    const box = page.getByRole("textbox", { name: "What do you want to work on?" });
    await box.fill(typed);
    await box.press("Enter");
    await openedInChat(page, "repair");
    const chat = page.getByTestId("repair-chat");
    await expect(chat.locator(".chat-user").first()).toHaveText(typed); // the words came with it
    const answer = chat.getByTestId("repair-chat-answer").first();
    if (read) await expect(answer).not.toHaveAttribute("data-kind", "opened"); // read by the chat as typed there
    else await expect(answer.getByTestId("repair-chat-heading")).toHaveText("Patch repair"); // the page they opened answers them
  }
});

async function ask(page: Page, message: string) {
  const box = page.getByLabel("Message the repair assistant");
  const answers = page.getByTestId("repair-chat-answer");
  const before = await answers.count();
  await box.fill(message);
  await box.press("Enter");
  await expect(answers).toHaveCount(before + 1);
  return answers.last();
}

test("“add a step” and “make each step 0.5 in” are previewed by the engine on a copy, applied by a tap and undone (ADR-0136)", async ({ page }) => {
  const sent = await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const worked = sent.length;
  const added = await ask(page, "Add a step");
  await expect(added).toHaveAttribute("data-kind", "preview");
  await expect(added.getByTestId("repair-preview-words")).toHaveText(STEP_CHANGE.words);
  // the page sent the repair as it stands and the change as it read it; every number of the preview is the engine's
  expect(changes).toHaveLength(1);
  expect(changes[0].repair).toEqual(ANSWER.repair);
  expect(changes[0].change).toEqual({ action: "add_steps", count: 1 });
  const table = added.getByTestId("repair-preview-table");
  await expect(table.locator("tbody tr").nth(0)).toHaveText("Steps4 of 1 ply5 of 1 ply");
  await expect(table.locator("tbody tr").nth(1)).toHaveText("Repair width (mm)125150");
  await expect(table.locator("tbody tr")).toHaveCount(5); // steps, width, load, largest shear, elastic limit load
  await expect(added.getByTestId("repair-preview-place")).toHaveText("The largest shear stays at the inner end of the ledge of step 1.");
  await expect(added.getByRole("heading")).toHaveText("Preview: not applied yet");
  expect(await table.evaluate((el) => el.scrollWidth <= el.parentElement!.clientWidth + 1)).toBe(true); // the table fits the chat's column
  // nothing has changed yet: the repair is still the example, and it was not worked again
  await expect(page.getByTestId("repair-from-cad").locator("[data-key=steps] dd")).toHaveText("4");
  expect(sent.length).toBe(worked);
  await added.getByTestId("repair-apply").click();
  await expect(added.getByTestId("repair-applied")).toContainText("Applied: the repair is worked again.");
  await expect(page.getByTestId("repair-from-cad").locator("[data-key=steps] dd")).toHaveText("5");
  await expect.poll(() => sent.at(-1)?.repair).toEqual(STEP_CHANGE.repair); // the changed repair is worked by hand like any other
  await added.getByTestId("repair-undo").click();
  await expect(added.getByTestId("repair-undone")).toHaveText("Undone: the repair is as it was.");
  await expect(page.getByTestId("repair-from-cad").locator("[data-key=steps] dd")).toHaveText("4");
  // the plan's other change, with its unit: the engine converts it, the page does not
  const longer = await ask(page, "make each step 0.5 in");
  await expect(longer.getByTestId("repair-preview-words")).toHaveText("The step length goes from 12.5 mm to 12.7 mm (0.5 in as written).");
  expect(changes[1].change).toEqual({ action: "set", quantity: "step_length", value: 0.5, unit: "in" });
  await longer.getByTestId("repair-apply").click();
  await expect(page.getByTestId("repair-from-cad").locator("[data-key=step_length] dd")).toHaveText("12.7 mm");
  const undone = await ask(page, "undo");
  await expect(undone.getByTestId("repair-chat-heading")).toHaveText("Undone");
  await expect(undone).toContainText("The repair is as it was before “make each step 0.5 in”.");
  await expect(page.getByTestId("repair-from-cad").locator("[data-key=step_length] dd")).toHaveText("12.5 mm");
  // a change the engine refuses is said in its words and changes nothing; a change with no value asks for one and sends nothing
  chat.change = () => ({ status: 422, body: { detail: "9 steps of 1 plies remove 9 plies, and the laminate has 8" } });
  const refused = await ask(page, "make it 9 steps");
  await expect(refused.getByTestId("repair-chat-problem")).toHaveText("The preview of the repair's change: 9 steps of 1 plies remove 9 plies, and the laminate has 8");
  await expect(refused.getByTestId("repair-apply")).toHaveCount(0);
  const vague = await ask(page, "thicker bondline");
  await expect(vague).toContainText("To what value?");
  expect(changes).toHaveLength(3);
});

test("a load keeps the unit it is written in: 2 kN/cm is previewed as 200 N/mm, 3 kN/cm is judged at 300 N/mm, and 2 kN is asked about (ADR-0136 amendment 16)", async ({ page }) => {
  const sent = await playRepairs(page);
  chat.change = () => ({ status: 200, body: LOAD_CHANGE });
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const worked = sent.length;
  // a question is judged at the load it names, on the right side of the limit
  const past = await ask(page, "is it still elastic at 3 kN/cm?");
  await expect(past.getByTestId("repair-chat-heading")).toHaveText("No, by hand: past its elastic limit at 300 N/mm");
  await expect(past).toContainText("237.1 N/mm");
  // a whole force is no load per width: no Yes or No, nothing sent, and the page asks
  const force = await ask(page, "is it still elastic at 2 kN?");
  await expect(force.getByTestId("repair-chat-heading")).not.toHaveText(/^(?:Yes|No)\b/);
  await expect(force).toContainText("“2 kN” is a whole force");
  const asked = await ask(page, "set the load to 2 kN");
  await expect(asked).toContainText("“2 kN” is a whole force, and the load here is a force for each unit of width.");
  await expect(asked.getByTestId("repair-preview-table")).toHaveCount(0);
  await expect(asked.getByTestId("repair-apply")).toHaveCount(0);
  expect(changes).toHaveLength(0);
  // a load per width in a unit the engine has no name for is sent in one it has, and the preview shows the engine's own numbers
  const set = await ask(page, "set the load to 2 kN/cm");
  await expect(set).toHaveAttribute("data-kind", "preview");
  expect(changes).toHaveLength(1);
  expect(changes[0].change).toEqual({ action: "set", quantity: "load", value: 200, unit: "N/mm" });
  await expect(set.getByTestId("repair-preview-words")).toHaveText(LOAD_CHANGE.words);
  await expect(set.getByTestId("repair-preview-table").locator("tbody tr", { hasText: /^Load/ })).toHaveText("Load (N/mm)100200");
  expect(sent.length).toBe(worked); // nothing changes before Apply
  await set.getByTestId("repair-apply").click();
  await expect.poll(() => (sent.at(-1)?.repair as { applied?: { load?: number } } | undefined)?.applied?.load).toBe(200);
});

test("a search for better repairs offers what it found in rank with the first limit and the width, previews the first, and Apply works it (ADR-0209)", async ({ page }) => {
  const sent = await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const worked = sent.length;
  const answer = await ask(page, "find me a better repair");
  const card = answer.getByTestId("repair-search");
  await expect(card.getByTestId("repair-chat-heading")).toHaveText("1 repair does better than yours");
  await expect(card.getByTestId("repair-search-basis")).toHaveText(SEARCH.ranked_by);
  await expect(card.getByTestId("repair-search-designs").locator("li")).toHaveText(["Make the bondline 0.15 mm thickFirst limit by hand 237.1 N/mm → 290.3 N/mm · 125 mm across"]);
  await expect(card.getByTestId("repair-search-note")).toContainText("8 repairs worked by hand in 2 rounds, at most 40.");
  expect(searched_designs.at(-1)?.repair).toEqual(ANSWER.repair); // the repair as it stands, and nothing else
  await expect(card.getByTestId("repair-preview-words")).toHaveText(SEARCH.best[0].words.join(" "));
  expect(sent.length).toBe(worked); // nothing changes before Apply
  await card.getByTestId("repair-apply").click();
  await expect.poll(() => sent.at(-1)?.repair).toEqual(SEARCH.best[0].design); // the repair found, worked by hand
});

test("the repair's own checks that stand against it are said once in the chat as a warning, and again only after they clear (ADR-0208 amendment 2)", async ({ page }) => {
  const short = JSON.parse(readFileSync("tests/fixtures/repair/exam/short-steps-answer.json", "utf-8")).standing;
  const trough = short.checks.find((c: { name: string }) => c.name === "elastic trough");
  let warns = true;
  await playRepairs(page, () => ({ status: 200, body: { ...ANSWER, standing: warns ? short : ANSWER.standing } }));
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const warning = page.getByTestId("repair-chat-checks");
  await expect(warning).toHaveCount(1);
  await expect(warning.locator("h4")).toHaveText("The repair's own checks: one thing to look at");
  await expect(warning).toContainText(trough.says);
  await expect(warning).toContainText("They do not change its numbers.");
  // worked again with the check still standing: nothing more is said
  await ask(page, "what is peel stress?");
  await expect(warning).toHaveCount(1);
});

test("one change to try is asked in words: the engine's pick with the first limit before and after, the others under Details, and Apply works it (ADR-0165 amendment 1)", async ({ page }) => {
  const sent = await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const worked = sent.length;
  const answer = await ask(page, "what should I change?");
  const card = answer.getByTestId("repair-suggestion");
  await expect(card.getByTestId("repair-chat-heading")).toHaveText("Make the bondline 0.15 mm thick");
  await expect(card.getByTestId("repair-suggestion-limits")).toHaveText("First limit by hand 237.1 N/mm → 290.3 N/mm · load 100 N/mm");
  await expect(card.getByTestId("repair-suggestion-basis")).toHaveText("Of the changes tried, the one that raises the first limit most.");
  await expect(card).toContainText("offered up to 0.25 mm");
  expect(suggested.at(-1)?.repair).toEqual(ANSWER.repair); // the repair as it stands, and nothing else
  await expect(card.getByTestId("repair-preview-words")).toHaveText(SUGGESTION.suggestion.words);
  await card.locator("summary", { hasText: "Details" }).click();
  await expect(card).toContainText("Make each step 18.75 mm long: first limit 237.1 N/mm.");
  expect(sent.length).toBe(worked); // nothing changes before Apply
  await card.getByTestId("repair-apply").click();
  await expect.poll(() => sent.at(-1)?.repair).toEqual(SUGGESTION.suggestion.repair); // the repair the engine changed, worked by hand
  await expect(card.getByTestId("repair-applied")).toContainText("Applied: the repair is worked again.");
  await expect(page.getByTestId("repair-from-cad").locator("[data-key=bondline] dd")).toHaveText("0.15 mm");
});

test("a sweep names the smallest repair whose adhesive stays elastic at the load, held to its solved slice, and never calls it a strength (ADR-0136)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const swept = await ask(page, "sweep the step length from 3 to 25 mm for the smallest repair that stays elastic at 230 N/mm");
  await expect(swept).toHaveAttribute("data-kind", "sweep");
  await expect(swept.getByTestId("repair-sweep-heading")).toHaveText("Step length 4 mm: still elastic at 230 N/mm");
  await expect(swept.getByTestId("repair-sweep-heading")).toHaveText(/^Step length 4\u00a0mm: still elastic at 230\u00a0N\/mm$/); // each number on one line with its unit
  expect(sweeps[0].repair).toEqual(ANSWER.repair);
  expect(sweeps[0].sweep).toEqual({ quantity: "step_length", start: 3, end: 25, unit: "mm", load: 230, load_unit: "N/mm" });
  expect(sweeps[0].cut_faces).toBe("open");
  // the answer is one sentence; what was swept, the value not worked and the flat stretch are folded under it with the table
  await expect(swept.getByTestId("repair-sweep-words"))
    .toHaveText(["The smallest of these whose adhesive is still elastic at 230 N/mm: a step length of 4 mm, the repair 74 mm across. Its adhesive reaches its elastic limit at 232.2 N/mm."]);
  // the pick solved as a slice: what the solver says of it, and whether the slice holds it
  const check = swept.getByTestId("repair-sweep-check");
  await expect(check).toHaveAttribute("data-holds", "true");
  await expect(check).toHaveText("The pick solved as a slice under 100 N/mm: largest bondline shear 11.76 MPa, largest peel stress 4.168 MPa. As the load grows, the adhesive reaches its elastic limit in shear first, at 255 N/mm. That is at or above the 230 N/mm named: the slice holds the pick.");
  await expect(swept.getByTestId("repair-sweep-caution")).toHaveText([
    "Not the repair's strength: the adhesive yields before it fails, and the hand calculation has no peel stress.",
    "A short step that keeps the adhesive elastic in this model is not a rule for choosing a step length.",
  ]);
  // every value is in the details, the pick and the repair as it stands marked, a value the engine could not work said so
  await swept.locator("details.chat-details > summary").click();
  const rows = swept.getByTestId("repair-sweep-table").locator("tbody tr");
  await expect(rows).toHaveCount(SWEEP.rows.length);
  await expect(rows.nth(0)).toHaveText("36813.22226.9No");
  await expect(swept.locator("tr[data-pick=true]")).toHaveText("4 (pick)7412.92232.2Yes");
  await expect(swept.locator("tr[data-current=true] th")).toHaveText("12.5 (as it is)");
  await expect(rows.last()).toContainText("Not worked: The repair is 200 mm across");
  await expect(swept.getByTestId("repair-sweep-rest")).toHaveText([
    "The step length from 3 mm to 25 mm, 24 values, each worked by hand under 100 N/mm.",
    "1 of them could not be worked. At 25 mm: The repair is 200 mm across, so the panel must be longer and wider than that (it is 300 mm by 200 mm).",
    "From 6 mm up the elastic limit load stays within 1 % of 237.1 N/mm: past it, the step length no longer changes it.",
  ]);
  const words = await swept.innerText();
  expect(words).not.toMatch(/\bstrong\b|\bsafe\b|\bmargin\b|\bdesign\b|\bcarries\b|restores?\b/i);
  expect(words.match(/strength/gi)).toHaveLength(1); // only in "Not the repair's strength"
  expect(bannedIn(words)).toEqual([]);
  // the pick is applied like any change, and undone
  await swept.getByTestId("repair-apply").click();
  await expect(page.getByTestId("repair-from-cad").locator("[data-key=step_length] dd")).toHaveText("4 mm");
  await swept.getByTestId("repair-undo").click();
  await expect(page.getByTestId("repair-from-cad").locator("[data-key=step_length] dd")).toHaveText("12.5 mm");
  // a pick whose slice could not be solved says it is not checked; a pick the slice does not hold says so
  chat.sweep = () => ({ status: 200, body: { ...SWEEP, check: { state: "failed", holds: null, words: ["The pick's slice could not be solved right now, so the pick is not checked by a solved slice."] } } });
  const unchecked = await ask(page, "smallest repair that stays elastic at 230 N/mm");
  expect(sweeps[1].sweep).toEqual({ quantity: "step_length", load: 230, load_unit: "N/mm" });
  await expect(unchecked.getByTestId("repair-sweep-check")).toHaveAttribute("data-holds", "unchecked");
  await expect(unchecked.getByTestId("repair-sweep-check")).toHaveText("The pick's slice could not be solved right now, so the pick is not checked by a solved slice.");
  // a pick its solved slice does not hold, or is too close to say, is headed as the hand calculation's and no more
  const NEAR = "That is within 2 % of the 230 N/mm named, as far as a finer mesh may move a slice's number: too close to say whether the slice holds the pick.";
  chat.sweep = () => ({ status: 200, body: { ...SWEEP, check: { state: "solved", holds: null, close: true, words: [NEAR] } } });
  const near = await ask(page, "sweep the step length 3 to 25 mm at 230 N/mm");
  await expect(near.getByTestId("repair-sweep-heading")).toHaveText("Step length 4 mm by hand; too close in the slice");
  await expect(near.getByTestId("repair-sweep-check")).toHaveAttribute("data-holds", "close");
  await expect(near.getByTestId("repair-sweep-check")).toHaveText(NEAR);
  chat.sweep = () => ({ status: 200, body: { ...SWEEP, check: { state: "solved", holds: false, close: false, words: ["That is below the 230 N/mm named: the slice does not hold the pick."] } } });
  const below = await ask(page, "sweep the step length 3 to 25 mm at 230 N/mm");
  await expect(below.getByTestId("repair-sweep-heading")).toHaveText("Step length 4 mm by hand; the slice says no");
  await expect(below.getByTestId("repair-sweep-check")).toHaveAttribute("data-holds", "false");
  chat.sweep = () => ({ status: 422, body: { detail: "The repair states no load per unit width, so no value can be picked for a load" } });
  const refused = await ask(page, "sweep the bondline for 230 N/mm");
  await expect(refused.getByTestId("repair-chat-problem")).toHaveText("The sweep: The repair states no load per unit width, so no value can be picked for a load");
});

test("asked at another load, the chat answers there where the page holds the run, and says so of what is worked at the load stated (ADR-0136 amendment 15)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const less = await ask(page, "is it still elastic if we take 40 N/mm off the load?"); // a change of the load, never the load
  await expect(less.getByTestId("repair-chat-heading")).toHaveText("Yes, by hand: still elastic at 60 N/mm");
  const two = await ask(page, "is it still elastic at 300 and 200 N/mm?"); // of two loads neither is taken without a word
  await expect(two.getByTestId("repair-chat-heading")).toHaveText("The adhesive reaches its elastic limit at 237.1 N/mm by hand");
  await expect(two).toContainText("You name 300 and 200 N/mm. Ask at one load at a time.");
  const shear = await ask(page, "what is the largest shear at twice the load?");
  await expect(shear.getByTestId("repair-chat-heading")).toHaveText("This result is for the repair as it was worked"); // a stress is of the load solved (amendment 13)
  await expect(shear).toContainText("Of which load: the 100 N/mm stated"); // other loads were spoken of since (amendment 17)
  await expect(shear).not.toContainText("12.65");
  // a load said before goes with the questions after it, and with the cards whose numbers it does not move
  await ask(page, "it must take 300 N/mm"); // offered as a change, and not applied
  const elastic = await ask(page, "is it still elastic?");
  await expect(elastic.getByTestId("repair-chat-heading")).toHaveText("No, by hand: past its elastic limit at 300 N/mm");
  const change = await ask(page, "what should I change?");
  await expect(change.getByTestId("repair-suggestion-limits")).toContainText("load 100 N/mm");
  await expect(change.getByTestId("repair-chat-not-at")).toContainText("This is worked at the 100 N/mm stated, not at 300 N/mm. Set the load to 300 N/mm to have it worked there.");
  const solved = await ask(page, "solve it");
  await expect(solved.getByTestId("repair-chat-solved")).toBeVisible();
  await expect(solved.getByTestId("repair-chat-not-at")).toContainText("not at 300 N/mm");
});

test("a load changed in the form holds what was said of it before, which is not put on it again (ADR-0136 amendment 17)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  await ask(page, "suppose the load is doubled");
  const before = await ask(page, "is it still elastic?");
  await expect(before.getByTestId("repair-chat-heading")).toHaveText("Yes, by hand: still elastic at 200 N/mm");
  await page.getByRole("textbox", { name: /^Load per unit width/ }).fill("200");
  // the API played here answers every load with the example's own report, of 100 N/mm: that load as it is, and not twice it
  await expect((await ask(page, "is it still elastic?")).getByTestId("repair-chat-heading")).toHaveText("Still elastic at 100 N/mm");
  // changed while the chat is hidden, it is known when the chat is back
  await ask(page, "suppose the load is doubled");
  await page.getByRole("button", { name: "Hide the chat" }).click();
  await page.getByRole("textbox", { name: /^Load per unit width/ }).fill("300");
  await page.getByRole("button", { name: "Show the chat" }).click();
  await expect((await ask(page, "is it still elastic?")).getByTestId("repair-chat-heading")).toHaveText("Still elastic at 100 N/mm");
});

test("the chat answers a question from the page's own results, gives no verdict, takes why from our pages and says what it cannot read (ADR-0136)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const shear = await ask(page, "whta is the peak sheer?");
  await expect(shear.getByTestId("repair-chat-heading")).toHaveText("12.65 MPa by hand, at the inner end of the ledge of step 1");
  await expect(shear).toContainText("The largest shear stress in the adhesive under 100 N/mm.");
  const verdict = await ask(page, "is it strong enough?");
  await expect(verdict).toHaveAttribute("data-kind", "verdict");
  await expect(verdict.getByTestId("repair-chat-heading")).toHaveText("This page gives no strength or verdict");
  await expect(verdict).toContainText("By hand, the adhesive reaches its elastic limit in shear at 237.1 N/mm; the load stated is 100 N/mm.");
  // a yes or no by hand, and a fragment after it that takes its question from the message before
  const elastic = await ask(page, "is the adhesive still elastic at 200 N/mm?");
  await expect(elastic.getByTestId("repair-chat-heading")).toHaveText("Yes, by hand: still elastic at 200 N/mm");
  const next = await ask(page, "and at 250?");
  await expect(next.getByTestId("repair-chat-heading")).toHaveText("No, by hand: past its elastic limit at 250 N/mm");
  await expect(next).toContainText("The adhesive reaches its elastic limit in shear at 237.1 N/mm, at the inner end of the ledge of step 1.");
  // what only the solved slice holds is offered, solved from the chat, and then answered from it
  const peel = await ask(page, "what is the peel stress?");
  await expect(peel.getByTestId("repair-chat-heading")).toHaveText("The hand calculation has no peel stress");
  await peel.getByTestId("repair-chat-solve").click();
  await expect(page.getByTestId("repair-rows")).toContainText("Largest shear, solved slice");
  expect(solves).toHaveLength(1);
  const solved = await ask(page, "what is the peel stress?");
  await expect(solved.getByTestId("repair-chat-heading")).toHaveText("4.164 MPa in the solved slice");
  await expect(solved).toContainText("62.45 mm from the middle (the adhesive under the cover plies)");
  const first = await ask(page, "which ply fails first");
  await expect(first.getByTestId("repair-chat-heading")).toHaveText("Laminate ply 6 (−45°) at 460.3 N/mm");
  // a question of why is answered from our own page, beside the repair's own number, and no model is asked
  const why = await ask(page, "why does the shear stress peak at the ends of a step?");
  await expect(why).toHaveAttribute("data-kind", "reference");
  await expect(why.getByTestId("repair-chat-heading")).toHaveText("Why the shear stress peaks at the ends of a step");
  await expect(why).toContainText("The adhesive moves load from the laminate into the patch.");
  await expect(why).toContainText("Here: 12.65 MPa by hand, at the inner end of the ledge of step 1.");
  await expect(why.locator("details.chat-details > summary")).toHaveText("From our pages: Bonded repairs, Why the shear stress peaks at the ends of a step");
  expect(searched.at(-1)).toMatchObject({ question: "why does the shear stress peak at the ends of a step?", about: "repair" });
  chat.sections = [];
  const none = await ask(page, "why is the sky blue?");
  await expect(none.getByTestId("repair-chat-heading")).toHaveText("Our pages do not cover that yet");
  const unread = await ask(page, "make it lighter");
  await expect(unread.getByTestId("repair-chat-heading")).toHaveText("Not a message I can read yet");
  await expect(unread).toContainText("“add a step”");
  expect(changes).toHaveLength(0);
  expect(bannedIn(await page.getByTestId("repair-chat").innerText())).toEqual([]);
});

test("the repair's page names no tool, no machinery and no record, with every panel open, the slice solved and the solids built (ADR-0091)", async ({ page }) => {
  await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const folded = page.locator("details.ws-panel:not([open]) > summary");
  while (await folded.count()) await folded.first().click(); // every folded panel opened, one at a time
  await page.getByTestId("repair-solve-button").click();
  await expect(page.getByTestId("repair-rows")).toContainText("Largest shear, solved slice");
  const download = page.waitForEvent("download");
  await page.getByTestId("repair-step").click();
  await download;
  await expect(page.getByTestId("repair-solids")).toBeVisible();
  const words = await page.evaluate(() => {
    const main = document.querySelector("main") ?? document.body;
    const attributes = [...main.querySelectorAll("[aria-label], [title], [placeholder]")]
      .flatMap((el) => ["aria-label", "title", "placeholder"].map((name) => el.getAttribute(name) ?? ""));
    const hrefs = [...main.querySelectorAll("a[href]")].map((a) => a.getAttribute("href") ?? "");
    return [document.title, main.textContent ?? "", ...attributes, ...hrefs].join("\n");
  });
  expect(bannedIn(words)).toEqual([]);
  // and it gives no verdict: the adhesive's limit is never called the repair's strength
  expect(words).not.toMatch(/\bpasses\b|\bfails at\b|margin of safety|failure load of|strength of the repair/i);
});

test("on a phone the repair's drawings fill the screen and its answer is in the sheet under them, with nothing wider than the screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await playRepairs(page);
  await openExample(page);
  await expect(page.getByTestId("repair-model")).toBeVisible();
  await fromMenu(page, "more", "repair-show-drawings");
  await expect(page.getByTestId("repair-slice")).toBeVisible();
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.goto("/workspace/repair/report");
  await expect(page.getByTestId("repair-report-summary")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("a factor of safety said in the talk is said once beside every load of the results, the details and the report, before and after a reload (ADR-0136 amendment 14)", async ({ page }) => {
  test.slow();
  await playRepairs(page);
  await openExample(page);
  await page.getByTestId("repair-bond-here").click();
  await expect(page.getByTestId("repair-bond-status")).toContainText("lets go at 1,321 N/mm");
  await page.getByTestId("repair-plies-here").click();
  await expect(page.getByTestId("repair-plies-here")).toHaveCount(0, { timeout: 20_000 });
  const line = /The factor of safety of 2 is not counted: these are the loads the repair reaches, not the loads it allows\./g;
  const once = async (id: string) => {
    await expect(page.getByTestId(id), id).toContainText("The factor of safety of 2");
    const text = (await page.getByTestId(id).innerText()).replace(/\s+/g, " ");
    expect(text.match(line), `${id}: ${text}`).toHaveLength(1);
    expect(text, id).not.toContain("No factor of safety is applied");
  };
  await expect(page.getByTestId("repair-not-strength")).toContainText("No factor of safety is applied.");
  // two factors in one sentence, now that the page holds a load it carries: which one is asked, and no load is given
  const which = await ask(page, "Use 1.5 each for heat and for the fitting as a factor of safety. What is the largest load it can carry?");
  await expect(which.getByTestId("repair-chat-heading")).toHaveText("Which factor of safety?");
  await expect(which).not.toContainText("N/mm");
  expect(changes, "no load is set").toEqual([]);
  await ask(page, "2");
  for (const when of ["as said", "after a reload"]) {
    if (when !== "as said") await page.reload();
    await once("repair-not-strength");
    await page.getByTestId("details-toggle").click();
    for (const id of ["repair-detail", "repair-bond-not", "repair-plies-not"]) await once(id);
    await page.getByTestId("details-close").click();
  }
  await page.goto("/workspace/repair/report");
  for (const when of ["as opened", "after a reload"]) {
    if (when !== "as opened") await page.reload();
    await expect(page.getByTestId("repair-report")).toHaveAttribute("data-state", "ready");
    for (const id of ["repair-report-bond-line", "repair-report-plies-line", "repair-bond-not", "repair-plies-not"]) await once(id);
    const summary = page.getByTestId("repair-report-summary").locator("p").first();
    expect((await summary.innerText()).replace(/\s+/g, " ").match(line), await summary.innerText()).toHaveLength(1);
  }
  await expect(page.locator("main")).not.toContainText("No factor of safety is applied");
});

test("where the newest steps cannot be worked, an answer is said of the repair it was worked from (ADR-0136 amendment 13)", async ({ page }) => {
  await playRepairs(page, (body) => ((body.repair?.applied as Record<string, unknown> | undefined)?.load === 300
    ? { status: 503, body: { detail: "busy" } } : { status: 200, body: ANSWER }));
  await openExample(page);
  await expect(await ask(page, "What is the largest shear stress?")).not.toContainText("The steps have changed since");
  const load = page.getByTestId("repair-applied-load");
  await load.fill("300");
  await load.blur();
  await expect(page.getByText("The results shown are for the last repair that could be worked.").first()).toBeVisible();
  const plain = await ask(page, "What is the largest shear stress?");
  await expect(plain).toContainText("12.65 MPa");
  await expect(plain).toContainText("The steps have changed since");
  await expect(plain).toContainText("load 100 N/mm.");
  await expect(plain).not.toContainText("load 300 N/mm");
  const asked = await ask(page, "What is the largest shear stress at 300 N/mm?");
  await expect(asked).toContainText("Nothing here is worked for a load of 300 N/mm");
  await expect(asked).not.toContainText("12.65");
});

test("a run asked for in the chat is said of the repair it was solved for, also when it follows a new load or the hand calculation refused that load (ADR-0136 amendment 13)", async ({ page }) => {
  const load = (body: Sent) => (body.repair?.applied as Record<string, number>).load;
  const solved = (at: number) => ({ status: 200, body: at === 100 ? SOLVE : atLoad(at) });
  let refused = false;
  await playRepairs(page, (body) => (refused && load(body) === 200 ? { status: 503, body: { detail: "busy" } } : { status: 200, body: ANSWER }), (body) => solved(load(body)));
  await page.route("**/v1/repairs/scale", (route) => {
    const { status, body } = solved(load(route.request().postDataJSON()));
    return route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
  });
  await openExample(page);
  const field = page.getByTestId("repair-applied-load");
  const set = async (to: string) => { await field.fill(to); await field.blur(); };
  await set("200");
  await ask(page, "solve the slice");
  const slice = page.getByTestId("repair-chat-answer").first();
  await expect(slice).toContainText("Largest shear 23.1 MPa");
  await expect(slice.getByTestId("chat-solved-for")).toHaveText(/load 200\sN\/mm\.$/);
  await set("100"); // the slice follows the load, and its line with it
  await expect(slice).toContainText("Largest shear 11.55 MPa");
  await expect(slice.getByTestId("chat-solved-for")).toHaveText(/load 100\sN\/mm\.$/);
  // the bond, followed for the repair as it stands; after a change it shows no number, so no line
  const bond = await ask(page, "follow the bond until it lets go");
  await expect(bond).toContainText("lets go at");
  await expect(bond.getByTestId("chat-solved-for")).toHaveText(/load 100\sN\/mm\.$/);
  refused = true;
  await set("200");
  await expect(slice).toContainText("Largest shear 23.1 MPa");
  await expect(slice.getByTestId("chat-solved-for")).toHaveText(/load 200\sN\/mm\.$/);
  await expect(bond).toContainText("The repair changed since");
  await expect(bond.getByTestId("chat-solved-for")).toHaveCount(0);
});
