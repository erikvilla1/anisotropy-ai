import { readFileSync, writeFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import { pageErrors } from "./page-errors";
import { EXAMPLE_PART, roleTones, usedRgb } from "../../lib/part-page";
import type { PartMap, PartResult } from "../../lib/studio-api";
import { shown } from "../../lib/wing";
import { drawnAsLegend } from "./pixels";

// Each test opens its own page, so CI may cut this file between two runners (ADR-0114 amendment 10); without this line Playwright keeps a
// file whole, and this one holds a fifth of the workspace's browser time.
test.describe.configure({ mode: "parallel" });

// The part's page (ADR-0172): a STEP file dropped, the part read and drawn with what each wall is, a sentence planned, approved, solved
// and its result shown. The API is played from its own answers: the map, the drawing and the solve as it was polled
// (tests/fixtures/part-page/, written by scripts/make-part-page-fixtures.py from a running API on the fea library's public parts), and
// the plans and approvals of the API's contract (tests/fixtures/planner/part-*.json, written by api/tests/test_part_plans_api.py).

type Recorded = { read: { map: unknown; drawing: { walls: { id: string }[] } }; setup: unknown; polls: Record<string, unknown>[];
  /** the values by element the solve's job kept (ADR-0223), where it kept them */
  field?: unknown;
  /** a study of a size (ADR-0224): the values by element of the samples kept, by their number from 1; the design the model names, as
   * GET /v1/designs/{id} answers it; and the part drawn again at the size picked, as POST /v1/part-redrawings answers it */
  fields?: Record<string, unknown>; design?: { id: string; recipe: Record<string, unknown>; sizes: { name: string; value: number }[] }; redrawn?: unknown;
  /** the part drawn from its description with what each move became, as POST /v1/part-drawings answers it (ADR-0172 amendment 13) */
  drawn?: unknown;
  /** the study as the page sends it */ sweep?: unknown };
const recorded = (name: string): Recorded => JSON.parse(readFileSync(`tests/fixtures/part-page/${name}.json`, "utf8"));
const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
// the sections the API finds for a question of rules or theory (ADR-0127 amendment 1), by question: written by
// scripts/make-part-page-fixtures.py --references from a running API
const REFERENCES: Record<string, unknown> = JSON.parse(readFileSync("tests/fixtures/part-page/part-references.json", "utf8")).answers;
const WING = recorded("product-wing");
const PANEL = recorded("skin-panel-surface");
const WING_STRESSES = recorded("product-wing-stresses");
// a made-up strip pulled to failure, as the fea package answers it today (written and held by fea/tests/test_part_progressive.py)
const PULLED = JSON.parse(readFileSync("tests/fixtures/part-page/pulled-strip.json", "utf8")) as {
  read: { map: unknown; drawing: { walls: { id: string }[] } }; clamped: { setup: unknown; result: Record<string, unknown> } };
// any bytes do: the API is played, and the page sends the file back as it was dropped
const FILE = Buffer.from("ISO-10303-21;\nHEADER;\nFILE_NAME('example wing');\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n");

type Asked = { maps: Record<string, unknown>[]; plans: Record<string, unknown>[]; approvals: Record<string, unknown>[];
  solves: Record<string, unknown>[]; designs: Record<string, unknown>[]; repairs: Record<string, unknown>[]; analyzed: Record<string, unknown>[];
  steps: { n: number; body: Record<string, unknown> }[]; searched: Record<string, unknown>[]; models: (string | null)[]; redrawings: Record<string, unknown>[];
  drawings: Record<string, unknown>[]; damages: Record<string, unknown>[]; states: (string | null)[] };
/** A damaged part as the API answers it (ADR-0237), with each state's values by element, or refused at its start (422). */
type Damaging = Designing & { fields?: Record<string, unknown> };
/** A layup's design as the API answers it (ADR-0173), or a repair on a wall (slice 6): polled from its start to its end, or refused at its
 * start (422) with a sentence. */
type Designing = { polls: Record<string, unknown>[] } | { refused: string };
type Repairing = Designing & { analyze?: Record<string, unknown> };

/** The API as the page meets it: the part read, each plan in turn, its approval, the solve (or the design, or the repair) started and
 * polled to its end, and the repair page's hand calculation of a repair opened there. */
async function api(page: Page, part: Recorded, plans: unknown[], approval: Record<string, unknown> | Record<string, unknown>[], polls = part.polls, design?: Designing,
  repair?: Repairing, damage?: Damaging): Promise<Asked> {
  const asked: Asked = { maps: [], plans: [], approvals: [], solves: [], designs: [], repairs: [], analyzed: [], steps: [], searched: [], models: [], redrawings: [], drawings: [], damages: [], states: [] };
  let polled = 0, designPolled = 0, repairPolled = 0, damagePolled = 0;
  const job = String(polls[0].job_id);
  const designs = design && "polls" in design ? design.polls : null;
  const designJob = designs ? String(designs[0].job_id) : null;
  const repairs = repair && "polls" in repair ? repair.polls : null;
  const repairJob = repairs ? String(repairs[0].job_id) : null;
  const damages = damage && "polls" in damage ? damage.polls : null;
  const damageJob = damages ? String(damages[0].job_id) : null;
  await page.route(/\/v1\/.*/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
      route.fulfill({ status, contentType: "application/json", headers, body: JSON.stringify(body) });
    if (path === "/v1/wake") return json({ waking: false }, 202);
    if (path === "/v1/part-maps" && request.method() === "POST") { asked.maps.push(request.postDataJSON()); return json(part.read); }
    if (path === "/v1/part-plans" && request.method() === "POST") {
      asked.plans.push(request.postDataJSON());
      return json(plans[Math.min(asked.plans.length, plans.length) - 1]);
    }
    if (/^\/v1\/part-plans\/[^/]+\/approve$/.test(path)) { asked.approvals.push(request.postDataJSON()); return json(Array.isArray(approval) ? approval[Math.min(asked.approvals.length, approval.length) - 1] : approval); }
    const step = /^\/v1\/part-plans\/[^/]+\/steps\/(\d+)$/.exec(path);
    if (step) { asked.steps.push({ n: Number(step[1]), body: request.postDataJSON() }); return json((approval as { plan: unknown }).plan); }
    if (path === "/v1/part-solves" && request.method() === "POST") {
      asked.solves.push(request.postDataJSON());
      return json(polls[0], 202, { Location: `/v1/part-solves/${job}` });
    }
    if (path === `/v1/part-solves/${job}`) { polled = Math.min(polled + 1, polls.length - 1); return json(polls[polled]); }
    if (path === `/v1/part-solves/${job}/field`) {  // the values by element the job kept (ADR-0223), or none; a study's by sample (ADR-0224)
      const sample = new URL(request.url()).searchParams.get("sample");
      const kept = sample === null ? part.field : part.fields?.[sample];
      return kept ? json(kept) : json({ detail: "This solve kept no values by element. Solve the part again to see them." }, 404);
    }
    if (part.design && path === `/v1/designs/${part.design.id}`) return json(part.design);
    if (part.redrawn && path === "/v1/part-redrawings" && request.method() === "POST") { asked.redrawings.push(request.postDataJSON()); return json(part.redrawn); }
    if (part.drawn && path === "/v1/part-drawings" && request.method() === "POST") { asked.drawings.push(request.postDataJSON()); return json(part.drawn); }
    if (path === `/v1/part-solves/${job}/model`) {  // the model solved, as the job wrote it for Abaqus or Ansys (ADR-0180)
      const program = new URL(request.url()).searchParams.get("program");
      asked.models.push(program);
      return route.fulfill({ status: 200, contentType: "text/plain", body: program === "abaqus" ? "*Heading\n A part's surfaces\n" : "/PREP7\n" });
    }
    if (path === "/v1/part-designs" && request.method() === "POST" && design) {
      asked.designs.push(request.postDataJSON());
      if ("refused" in design) return json({ detail: { problem: design.refused } }, 422);
      return json(designs![0], 202, { Location: `/v1/part-designs/${designJob}` });
    }
    if (designs && path === `/v1/part-designs/${designJob}`) { designPolled = Math.min(designPolled + 1, designs.length - 1); return json(designs[designPolled]); }
    if (path === "/v1/part-repairs" && request.method() === "POST" && repair) {
      asked.repairs.push(request.postDataJSON());
      if ("refused" in repair) return json({ detail: { state: "refused", problem: repair.refused, check: null } }, 422);
      return json(repairs![0], 202, { Location: `/v1/part-repairs/${repairJob}` });
    }
    if (repairs && path === `/v1/part-repairs/${repairJob}`) { repairPolled = Math.min(repairPolled + 1, repairs.length - 1); return json(repairs[repairPolled]); }
    if (path === "/v1/part-damages" && request.method() === "POST" && damage) {
      asked.damages.push(request.postDataJSON());
      if ("refused" in damage) return json({ detail: { state: "refused", problem: damage.refused, check: null } }, 422);
      return json(damages![0], 202, { Location: `/v1/part-damages/${damageJob}` });
    }
    if (damages && path === `/v1/part-damages/${damageJob}`) { damagePolled = Math.min(damagePolled + 1, damages.length - 1); return json(damages[damagePolled]); }
    if (damages && path === `/v1/part-damages/${damageJob}/field`) {
      const state = new URL(request.url()).searchParams.get("state"), kept = damage?.fields?.[state ?? ""];
      asked.states.push(state);
      return kept ? json(kept) : json({ detail: "This run kept no values of that state." }, 404);
    }
    if (damages && path === `/v1/part-damages/${damageJob}/model`) {
      const program = new URL(request.url()).searchParams.get("program"), state = new URL(request.url()).searchParams.get("state");
      asked.models.push([program, state].filter(Boolean).join(" "));
      if (state === "undamaged") return json({ detail: "This run kept no such file. Work the damage again to get one." }, 404);
      return route.fulfill({ status: 200, contentType: "text/plain", body: `${program} ${state ?? "patch"}` });
    }
    if (path === "/v1/repairs/analyze" && repair?.analyze) { asked.analyzed.push(request.postDataJSON()); return json(repair.analyze); }
    if (path === "/v1/workspace/theory-sections" && request.method() === "POST") {
      const body = request.postDataJSON() as { question: string };
      asked.searched.push(body);
      return json(REFERENCES[body.question] ?? { run_id: null, sections: [] });
    }
    return json({ detail: "not in this scenario" }, 404);
  });
  return asked;
}

/** The API's kept projects as the page meets them (ADR-0206 amendment 6): a model kept under its id, its file beside it with a receipt
 * only the server writes, both read back and deleted together. Set after `api`, so these paths are answered here. */
async function keeping(page: Page, signOff?: { mayClose: boolean }) {
  const kept = { projects: new Map<string, Record<string, unknown>>(), files: new Map<string, { file_base64: string; name: string }>(), saves: 0,
    cases: new Map<string, Record<string, unknown>>(), closings: [] as string[], withdrawals: [] as unknown[], faults: [] as { fault: string; what: string }[] };
  await page.route(/\/v1\/projects\/.*/, (route) => {
    const request = route.request();
    const [id, rest, act] = new URL(request.url()).pathname.slice("/v1/projects/".length).split("/");
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    // the job's sign-off (ADR-0222), as the API answers it: open until closed on a solve of the setup as it stands, withdrawn for a reason
    if (rest === "case" && signOff) {
      const project = kept.projects.get(id);
      if (!project) return json({ detail: "No such project" }, 404);
      const model = (project.content as { model: { setup: unknown; solve: { job: string; setup: unknown } | null } }).model;
      const solved = model.solve !== null && JSON.stringify(model.solve.setup) === JSON.stringify(model.setup);
      const none = { closed_by: null, closed_at: null, withdrawn_by: null, withdrawn_at: null, withdrawn_why: null, job: null, solver: null, agents: null, changed_since: null, remembered: false };
      const shown = () => {
        const record = kept.cases.get(id);
        const reason = model.solve === null ? "This model has no finished solve yet. Solve it and check the answer, then close the job."
          : solved ? null : "The setup has changed since the last solve. Solve the model again, then close the job.";
        return { ...none, ...(record ?? { status: "open" }), may_close: signOff.mayClose, ready: reason === null, not_ready: reason,
          ...(record ? { changed_since: JSON.stringify(model.setup) !== record.setup } : {}), setup: undefined,
          // a solver fault fixed since the solve pulls a closed job back out of memory (ADR-0222 amendment 4)
          pulled_back: record?.status === "closed" ? kept.faults : [], ...(record?.status === "closed" && kept.faults.length ? { remembered: false } : {}) };
      };
      if (request.method() === "GET" && act === undefined) return json(shown());
      if (request.method() === "POST" && act === "close") {
        if (!signOff.mayClose) return json({ detail: "A job is closed as verified by a reviewing engineer named to do so. Your sign-in is not one of them." }, 403);
        if (shown().not_ready) return json({ detail: shown().not_ready }, 422);
        kept.closings.push(model.solve!.job);
        kept.cases.set(id, { status: "closed", closed_by: "engineer@example.com", closed_at: "2026-12-11T12:00:00+00:00", job: model.solve!.job, remembered: true, setup: JSON.stringify(model.setup) });
        return json(shown());
      }
      if (request.method() === "POST" && act === "withdraw") {
        const record = kept.cases.get(id);
        if (record?.status !== "closed") return json({ detail: "This job is not closed, so there is nothing to withdraw." }, 409);
        kept.withdrawals.push(request.postDataJSON());
        kept.cases.set(id, { ...record, status: "withdrawn", withdrawn_by: "engineer@example.com", withdrawn_at: "2026-12-12T12:00:00+00:00",
          withdrawn_why: (request.postDataJSON() as { why: string }).why, remembered: false });
        return json(shown());
      }
    }
    const receipt = (f: { file_base64: string; name: string }) => ({ name: f.name, bytes: Buffer.from(f.file_base64, "base64").length, sha256: "0".repeat(64) });
    if (rest === "part-file") {
      if (!kept.projects.has(id)) return json({ detail: "No such project" }, 404);
      if (request.method() === "PUT") {
        const body = request.postDataJSON() as { file_base64: string; name: string };
        kept.files.set(id, body);
        const project = kept.projects.get(id)!;
        ((project.content as { model: Record<string, unknown> }).model).file = receipt(body);
        return json(receipt(body));
      }
      const file = kept.files.get(id);
      return file ? json({ ...file, ...receipt(file) }) : json({ detail: "No file is kept" }, 404);
    }
    if (rest !== undefined) return json({ detail: "not in this scenario" }, 404);
    if (request.method() === "PUT") {
      const body = request.postDataJSON() as { kind: string; name: string; content: { model: Record<string, unknown> } };
      const before = kept.projects.get(id);
      kept.saves += 1;
      const file = before ? (before.content as { model: Record<string, unknown> }).model.file : null;
      const project = { id, kind: body.kind, name: body.name, content: { model: { ...body.content.model, file: file ?? null } }, form_version: null, units: null,
        designation: null, last_check_run_id: null, created_at: "2026-12-09T08:00:00Z", updated_at: "2026-12-09T08:00:00Z", jobs: [] };
      kept.projects.set(id, project);
      return json(project);
    }
    if (request.method() === "DELETE") { kept.projects.delete(id); kept.files.delete(id); return route.fulfill({ status: 204 }); }
    const project = kept.projects.get(id);
    return project ? json(project) : json({ detail: "No such project" }, 404);
  });
  return kept;
}

/** The plate engine as the part's page meets it (ADR-0206 amendment 13): the model read as a plate's values or said to be none, the
 * plate's own check, its run started and polled to its end, and its results, played from the plate page's own public fixtures. Set
 * after `api`, so these paths are answered here. */
async function plateEngine(page: Page, plate: Record<string, unknown>) {
  const studio = (name: string, dir = "studio-plate") => JSON.parse(readFileSync(`tests/fixtures/${dir}/${name}.json`, "utf8"));
  const asked = { plates: [] as Record<string, unknown>[], checks: [] as Record<string, unknown>[], runs: [] as Record<string, unknown>[] };
  let polls = 0;
  await page.route(/\/v1\/(part-plates|coupon-jobs|coupon-tests)(\/.*)?$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/coupon-tests") return json({ all: false, plates: true, ansys_model: true });
    if (path === "/v1/part-plates") { asked.plates.push(request.postDataJSON()); return json({ run_id: null, seconds: 0.1, ...plate }); }
    if (path === "/v1/coupon-jobs/check") {
      asked.checks.push(request.postDataJSON());
      const checklist = studio("checklist");
      return json({ run_id: "run-p", state: checklist.state, designation: checklist.designation, checklist, preview: studio("preview") });
    }
    if (path === "/v1/coupon-jobs" && request.method() === "POST") { asked.runs.push(request.postDataJSON()); return json(studio("job-running", "studio"), 202); }
    if (path.endsWith("/files/fields")) return json(studio("fields"));
    if (path.endsWith("/files/explanation")) return json(studio("explanation"));
    if (/^\/v1\/coupon-jobs\/[^/]+$/.test(path)) { polls += 1; return json(studio(polls < 2 ? "job-running" : "job-done", "studio")); }
    return json({ detail: "not in this scenario" }, 404);
  });
  return asked;
}

async function drop(page: Page, name: string) {
  await page.goto("/workspace/part");
  await expect(page.getByTestId("part-drop")).toBeVisible();
  await page.getByTestId("part-file-input").setInputFiles({ name, mimeType: "application/step", buffer: FILE });
}

async function say(page: Page, sentence: string) {
  const box = page.getByLabel("Message the part assistant", { exact: true });
  await box.fill(sentence);
  await box.press("Enter");
}

/** The middle of the part of the window the floating panels leave clear, where the camera frames the part. */
async function framedMiddle(page: Page): Promise<{ x: number; y: number }> {
  const stage = (await page.getByTestId("ws-stage").boundingBox())!;
  const free = await page.getByTestId("workspace-shell").evaluate((el) => ["l", "r", "t", "b"].map((e) => parseFloat((el as HTMLElement).style.getPropertyValue(`--free-${e}`)) || 0));
  return { x: stage.x + (free[0] + stage.width - free[1]) / 2, y: stage.y + (free[2] + stage.height - free[3]) / 2 };
}

test("a STEP file dropped is drawn with each wall's role; a sentence is planned, approved, solved stage by stage and its answer shown (ADR-0172)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const approval = planner("part-approve");
  const asked = await api(page, WING, [planner("part-plan-proposed")], approval);
  await drop(page, "example-wing.step");

  // the part read and drawn: nine walls, each in its role's tone, its kind in words, and what the file does not say in the chat
  const model = page.getByTestId("part-model");
  await expect(model).toHaveAttribute("data-drawn", "true");
  await expect(model).toHaveAttribute("data-walls", "9");
  expect(asked.maps).toHaveLength(1);
  expect(Object.keys(asked.maps[0])).toEqual(["file_base64"]); // the file alone: its name goes nowhere
  expect(asked.maps[0].file_base64).toBe(FILE.toString("base64"));
  await expect(page.getByTestId("project-name")).toHaveText("example-wing.step");
  await expect(page.getByTestId("part-says")).toHaveText(/^A wing 2000 mm long along y: 2 skins meeting at a rounded edge/);
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "roles");
  await expect(page.getByTestId("part-legend").locator("li")).toHaveText(["Skin2", "Spar2", "Rib5"]);
  await expect(page.getByTestId("part-walls")).toHaveText("9 walls: 2 skins, 2 spars, 5 ribs.");
  await expect(page.getByTestId("part-open").locator("li")).toHaveCount(2);
  await expect(page.getByTestId("part-open").locator("li").first()).toContainText("Which end is the root is not in the shape");
  await expect(page.getByTestId("part-tree-walls").locator("[data-wall]")).toHaveCount(9);
  await expect(page.getByTestId("part-tree-walls").locator("[data-wall=W5]")).toHaveText("W5 · Rib 1Rib");
  // the one tree (ADR-0206 amendment 4): only what the model holds, from the file, and what a solve still needs
  await expect(page.getByTestId("part-rail").locator("details")).toHaveCount(1);
  await expect(page.getByTestId("panel-tree-geometry")).toContainText("9 walls · from the file");
  await expect(page.getByTestId("tree-needed").locator("li")).toHaveText(["A layup on the walls", "A support", "A load"]);

  // a wall clicked names itself: its id, the file's name and its role. The view's middle may fall between two walls, so the click goes
  // round it until one is picked; a pick stays where a hover would follow a pointer the camera moves under, so each spot is waited on
  // (the scene answers a click on its next frame, later on a busy machine) and none is judged from one look
  const middle = await framedMiddle(page);
  await page.waitForTimeout(300); // the first frame drawn, as the wing's spec waits
  for (const [dx, dy] of [[0, 0], [-40, 20], [40, -20], [-80, 40], [80, -40], [0, 40], [0, -40]]) {
    await page.mouse.click(middle.x + dx, middle.y + dy);
    // a click near an edge picks the edge (ADR-0172 amendment 13): the next spot is tried until a wall itself is picked
    const picked = await expect.poll(() => model.getAttribute("data-picked"), { timeout: 2_000 }).toMatch(/^W[1-9]$/).then(() => true, () => false);
    if (picked) break;
  }
  const id = await model.getAttribute("data-picked");
  expect(id).toMatch(/^W[1-9]$/);
  const wall = page.getByTestId("part-wall");
  await expect(wall).toHaveAttribute("data-wall", id!);
  await expect(wall.getByTestId("part-wall-title")).toHaveText(id!);
  await expect(wall).toContainText(/Named “[^”]+” in the file/);
  await wall.getByTestId("part-wall-close").click();
  await expect(model).toHaveAttribute("data-picked", "");

  // the sentence planned with the map (never the drawing) and the setup the page holds, shown as the plan's card
  await say(page, "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its outer side and run the static check");
  const card = page.getByTestId("plan-card");
  await expect(card).toHaveAttribute("data-state", "proposed");
  await expect(page.getByTestId("plan-heading")).toHaveText("Plan · 5 steps");
  await expect(card.locator("li[data-step]")).toHaveCount(5);
  await expect(card.locator("li[data-step='5']")).toHaveAttribute("data-tool", "solve");
  await expect(card.getByTestId("plan-past-jobs")).toHaveCount(0); // read beside no past job, so the card says nothing of one (ADR-0222 amendment 7)
  expect(asked.plans[0].part_map).toEqual(WING.read.map);
  expect(asked.plans[0].setup).toEqual({ schema: "anisotropy.part-setup.v1", regions: [], supports: [], loads: [] });
  expect(Object.keys(asked.plans[0]).sort()).toEqual(["ask", "part_map", "setup"]);
  await expect(page.getByTestId("plan-approve")).toHaveText("Approve and solve");
  // what the plan would change is listed in the tree, dashed, with the words it was read from, and fills nothing yet
  const proposedHold = page.getByTestId("part-tree-supports").locator("[data-proposed=true]");
  await expect(proposedHold).toHaveAttribute("data-source", "said");
  await expect(proposedHold).toHaveAttribute("title", "You said: “clamp the root at y = 0”");
  await expect(proposedHold.locator(".ws-tree-source")).toHaveAttribute("data-words", "you said, proposed");
  await expect(page.getByTestId("part-tree-regions").locator("[data-region]")).toHaveCount(0);
  await expect(page.getByTestId("tree-needed").locator("li")).toHaveCount(3);

  // approved: the setup the plan leaves is the part's, read-only in the tree, and what it touched is lit on the model
  await page.getByTestId("plan-approve").click();
  await expect(card).toHaveAttribute("data-state", "approved");
  expect(asked.approvals[0]).toEqual({ part_map: WING.read.map, setup: { schema: "anisotropy.part-setup.v1", regions: [], supports: [], loads: [] },
    base: planner("part-plan-proposed").base });
  await expect(page.getByTestId("part-tree-regions").locator("[data-region]")).toHaveText([
    "R1 · W1 to W4IM7 / 8552 [45/−45/0/90]s 8 plies, 1.463 mm", "R2 · W5 to W9IM7 / 8552 [45/−45/0/90]s 8 plies, 1.463 mm"]);
  await expect(page.getByTestId("part-tree-supports")).toHaveText("S1 · ClampedW1 E4, W2 E4, W3 E4, W4 E4");
  await expect(page.getByTestId("part-tree-loads")).toHaveText("L1 · Pressure 0.5 kPa, pushing on side AW2");
  await expect(page.getByTestId("part-tree-analysis").locator("dd")).toHaveText("Maximum stress");
  await expect(page.getByTestId("part-tree-analysis").locator("[data-row=criterion]")).toHaveAttribute("data-source", "rule");
  await expect(page.getByTestId("part-rail").locator("[data-proposed=true]")).toHaveCount(0);
  await expect(page.getByTestId("panel-tree-supports")).toContainText("you said");
  await expect(page.getByTestId("tree-needed")).toHaveCount(0);
  await expect(model).toHaveAttribute("data-touched", "W1 W2 W3 W4 W5 W6 W7 W8 W9");

  // the solve started with the file as it was dropped, the map and the setup the plan left; followed stage by stage in plain words
  await expect.poll(() => asked.solves.length).toBe(1);
  expect(asked.solves[0]).toEqual({ file_base64: FILE.toString("base64"), part_map: WING.read.map, setup: approval.setup });
  const solveStep = card.locator("li[data-step='5']");
  await expect(solveStep).toHaveAttribute("data-state", "running");
  await expect(page.getByTestId("project-status")).toHaveText(/^(Checking the setup|Meshing the walls \(2 of 4\)|Solving \(3 of 4\)|Reading the result \(4 of 4\))…$/);
  await expect(solveStep).toHaveAttribute("data-state", "done", { timeout: 30_000 });
  await expect(solveStep).toContainText("Solved: lowest strength ratio 16.9 on W2, ply 4; largest displacement 18.5 mm on W1; 7 walls are pushed and buckling was not checked");
  await expect(page.getByTestId("plan-heading")).toHaveText("Plan done · 5 of 5 steps");
  // the solve reported with its job as it started and as it ended, never before its job named it
  const job = String(WING.polls[0].job_id);
  await expect.poll(() => asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job}`)).toEqual([`5 running ${job}`, `5 done ${job}`]);

  // the results: the verdict, each wall by its strength used, the largest displacement and where, the lowest ratio with its ply, angle
  // and mode, the support's force and moment, and one plain line of balance
  await expect(page.getByTestId("project-status")).toHaveText("Solved. Tell the assistant what to change, and approve to solve again.");
  await expect(page.getByTestId("card-verdict")).toHaveText("No ply fails. Lowest strength ratio 16.9, on W2 (Lower skin). The loads push 7 walls, and whether the part buckles was not checked.");
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "used");
  await expect(page.getByTestId("part-legend")).toContainText("Strength used");
  await expect(page.getByTestId("part-answer-displacement")).toHaveText("Largest displacement18.5 mm, on W1 (Upper skin) at (426.5, 2,000, 1.499) mm");
  await expect(page.getByTestId("part-answer-lowest")).toHaveText("Lowest strength ratio16.9 on W2 (Lower skin): ply 4, 90°, transverse tension");
  await expect(page.getByTestId("part-answer-support")).toHaveText("S1, clampedForce (1.5, 0.0, −422.7) N · moment (−422,700, 1,900, −1,500) N·mm");
  await expect(page.getByTestId("part-balance")).toHaveText("The supports' reactions balance the loads, in force and in moment.");
  await page.getByTestId("details-toggle").click();
  const walls = page.getByTestId("part-walls-table").locator("tbody tr");
  await expect(walls).toHaveCount(9);
  await expect(walls.first()).toHaveAttribute("data-wall", "W2");
  await expect(page.getByTestId("part-basis")).toHaveText("Maximum stress criterion, first ply to fail · 28,464 shell elements of 8.5 mm · static, linear");
  // the model solved, as a file for the engineer's own Abaqus or Ansys, saved under the part's own name (ADR-0180)
  const [saved] = await Promise.all([page.waitForEvent("download"), page.getByTestId("part-model-file-abaqus").click()]);
  expect(saved.suggestedFilename()).toBe("example-wing-abaqus.inp");
  await expect(page.getByTestId("part-model-file-saved")).toContainText("Saved the Abaqus input file (.inp).");
  expect(asked.models).toEqual(["abaqus"]);
  // nothing of the solver's own checks is shown: their sentences name the tool
  await expect(page.locator("body")).not.toContainText("CalculiX");
  expect(errors).toEqual([]);
});

test("a strip pulled to failure shows its force against its move with the stages numbered, the stages in a table and each ply's failures drawn (ADR-0172 amendment 22)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  // the plan and its approval are the API's contract for this sentence (api/tests/test_part_plans_api.py), which also holds that the
  // setup they leave is the one the answer played here was solved from
  const plan = planner("part-plan-pull"), approval = planner("part-approve-pull");
  const strip: Recorded = { read: { run_id: null, state: "read", problem: null, seconds: 0.4, ...PULLED.read } as Recorded["read"], setup: PULLED.clamped.setup,
    polls: PANEL.polls.map((poll, k, all) => (k < all.length - 1 ? poll : { ...poll, message: "Followed to failure", result: PULLED.clamped.result })) };
  const asked = await api(page, strip, [plan], approval);
  await drop(page, "strip.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, "Lay up IM7/8552 [0/90]2s on the strip, clamp the end at x = 0, clamp the end at x = 200 and pull it 4 mm along x, and find the peak load and the load-displacement curve");
  const card = page.getByTestId("plan-card");
  await expect(card).toHaveAttribute("data-state", "proposed");
  await expect(card.locator("li[data-step='3']")).toHaveAttribute("data-tool", "move");
  await expect(card.locator("li[data-step='5']")).toContainText("Pull the part to failure by its support that moves");
  await page.getByTestId("plan-approve").click();
  // the solve is sent the setup the approval left with what the plan's solve step adds: followed to failure by the crack band
  await expect.poll(() => asked.solves.length).toBe(1);
  expect(asked.solves[0].setup).toEqual(PULLED.clamped.setup);
  const solveStep = card.locator("li[data-step='5']");
  await expect(solveStep).toHaveAttribute("data-state", "done", { timeout: 30_000 });
  await expect(solveStep).toContainText("Followed to failure: largest force on S2 36,420 N at a move of 3.124 mm; first ply failure at 17,180 N at a move of 1.396 mm; the largest force has not settled");

  // the answer leads with the largest force and the first ply failure, and says that the largest force has not settled
  await expect(page.getByTestId("card-verdict")).toHaveText("Not settled yet. Largest force on S2 36,420 N at a move of 3.124 mm. First ply failure at 17,180 N at a move of 1.396 mm. Not settled on 3 meshes. It may read high, as the break starts at one place.");
  await expect(page.getByTestId("part-answer-largest")).toHaveText("Largest force on S236,420 N at a move of 3.124 mm");
  await expect(page.getByTestId("part-answer-stiffness")).toHaveText("Stiffness at the start12,310 N/mm");
  await expect(page.getByTestId("part-progressive-unsettled")).toContainText("the largest force has not settled");

  // on the part, the grip that moves is labelled with the largest force it reaches; the first solve's reactions, at the whole move with
  // no ply failed, label no support, and the legend says what the colours are of
  await expect(page.getByTestId("part-label-held").locator("xpath=..")).toHaveText(["S1: clamped", "S2: clamped, movedlargest force 36,420 N"]);
  await expect(page.getByTestId("part-answer-support")).toHaveCount(0);
  await expect(page.getByTestId("part-legend-note")).toHaveText("One over each wall's lowest strength ratio, at the whole move stated with no ply failed. Red past 100 %: a ply fails before that move.");

  // the band under the part holds the curve in place of the walls' bars: the way up, the fall past the largest force, each stage numbered
  const plot = page.getByTestId("pull-plot");
  await expect(plot).toBeVisible();
  await expect(plot.locator("figcaption")).toHaveText("Force on S2 against its move N against mm, stages numbered as in Details");
  await expect(page.getByTestId("wall-plot")).toHaveCount(0);
  const curve = page.getByTestId("pull-curve");
  await expect(curve.locator("polyline")).toHaveCount(2);
  await expect(curve.locator("circle.ac-dot")).toHaveCount(3);
  await expect(curve.locator("g > circle.ac-dot + text")).toHaveText(["1", "2, 3", "4"]);
  await expect(curve).toHaveAttribute("aria-label", /^The force on S2 against its move, in N against mm: it rises to 36,420 N at a move of 3\.124 mm, then falls\. 4 stages are numbered on it/);
  await page.screenshot({ path: ".local/website/screenshots/part-pull.png" });
  // pointing at the curve reads the solve's own nearest point
  const box = (await curve.boundingBox())!;
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5);
  await expect(page.getByTestId("pull-curve-readout")).toHaveText(/^[\d,]+ N at a move of [\d.]+ mm(, the largest force)?$/);
  await page.mouse.move(box.x + box.width - 16, box.y + box.height * 0.5);
  await expect(page.getByTestId("pull-curve-readout")).toHaveText("36,420 N at a move of 3.124 mm, the largest force");

  // the details: the stages in a table numbered as on the curve, the laminate ply by ply, the three meshes and the solve's own account
  await page.getByTestId("details-toggle").click();
  await expect(page.getByTestId("part-details-heading")).toHaveText("Largest force on S2 36,420 N at a move of 3.124 mm");
  await expect(page.getByTestId("part-basis")).toHaveText(/static, linear, then followed to failure by the crack band$/);
  const stages = page.getByTestId("part-pull-stages").locator("tbody tr");
  await expect(stages).toHaveText(["1Matrix tension begins in the 90 degree plies1.409 mm17,340 Nbefore the largest force", "2The largest force3.124 mm36,420 N",
    "3Fibre tension begins in the 0 degree plies3.124 mm36,420 Nat the largest force", "4Matrix tension begins in the 0 degree plies2.113 mm24,580 Nafter the largest force"]);
  await expect(stages.nth(1)).toHaveAttribute("data-peak", "true");
  await expect(page.getByTestId("part-pull-stiffness")).toHaveText("The part starts at a stiffness of 12,310 N/mm. Its first ply failure, at the worst point of a ply, is at 17,180 N at a move of 1.396 mm.");
  const plies = page.getByTestId("part-pull-plies").locator("li[data-ply]");
  await expect(plies).toHaveCount(8);
  expect(await plies.evaluateAll((all) => all.map((li) => `${li.getAttribute("data-ply")} ${li.getAttribute("data-state")}`)))
    .toEqual(["1 fibre", "2 matrix", "3 fibre", "4 matrix", "5 matrix", "6 fibre", "7 matrix", "8 fibre"]);
  await expect(plies.nth(1)).toHaveText("290°matrix tension from 1.409 mm, 17,340 N, before the largest force");
  await expect(page.getByTestId("part-pull-plies-says")).toHaveText("8 of 8 plies failed: 4 in their fibres, 4 in their matrix alone.");
  await expect(page.getByTestId("part-pull-meshes").locator("tbody tr")).toHaveText(["3.33 mm1,32036,520 N3.133 mm", "2.22 mm2,94436,480 N3.13 mm", "1.48 mm6,52836,420 N3.124 mm"]);
  await expect(page.getByTestId("part-pull-settled")).toContainText("the largest force has not settled");
  await expect(page.getByTestId("part-pull-energies")).toContainText("im7-8552: fibre tension 81.5");
  await expect(page.getByTestId("part-pull-account")).toContainText("no delamination between plies");
  await expect(page.getByTestId("part-supports-table").locator("xpath=ancestor::section[1]/h3")).toHaveText("The supports' reactions at the whole move stated, with no ply failed");
  for (const part of ["stages", "plies", "meshes"]) {
    await page.getByTestId(`part-pull-${part}`).scrollIntoViewIfNeeded();
    await page.getByTestId(`part-pull-${part}`).screenshot({ path: `.local/website/screenshots/part-pull-${part}.png` });
  }
  await expect(page.locator("body")).not.toContainText("CalculiX");
  expect(errors).toEqual([]);
});

test("a solved job is closed as verified by a sign-in that may, and withdrawn for a reason that is asked for (ADR-0222)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await api(page, WING, [planner("part-plan-proposed")], planner("part-approve"));
  const kept = await keeping(page, { mayClose: true });
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-forget")).toBeVisible();
  const id = new URL(page.url()).searchParams.get("project")!;
  // an open job says nothing, and nothing can be closed before a solve
  await expect(page.getByTestId("part-case-badge")).toHaveCount(0);
  await expect(page.getByTestId("part-case")).toHaveCount(0);

  await say(page, "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its outer side and run the static check");
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "used", { timeout: 30_000 });
  const job = String(WING.polls[0].job_id);
  await expect.poll(() => (kept.projects.get(id)!.content as { model: { solve: { job: string } | null } }).model.solve?.job).toBe(job);

  // solved: the sign-off is offered under the answer, and closing it says so beside the model's name
  await expect(page.getByTestId("part-case")).toContainText("Checked this answer? Closed as verified, the job is remembered as a past job.");
  await page.getByTestId("part-case-close").click();
  await expect(page.getByTestId("part-case-badge")).toHaveText("Closed as verified");
  await expect(page.getByTestId("part-case-badge")).toHaveAttribute("title", "Closed as verified on 11 December 2026. This job is remembered as a past job.");
  await expect(page.getByTestId("part-case-line")).toHaveText("Closed as verified by engineer@example.com on 11 December 2026.");
  await expect(page.getByTestId("part-case-close")).toHaveCount(0); // closed on this solve: nothing more to close
  expect(kept.closings).toEqual([job]);

  // withdrawn: the reason is asked for in place, and nothing is withdrawn without one
  await page.getByTestId("part-case-withdraw").click();
  await expect(page.getByTestId("part-case-withdraw-yes")).toBeDisabled();
  await page.getByTestId("part-case-withdraw-no").click();
  await expect(page.getByTestId("part-case-ask")).toHaveCount(0);
  await page.getByTestId("part-case-withdraw").click();
  await page.getByTestId("part-case-why").fill("  The load was on the wrong face.  ");
  await page.getByTestId("part-case-withdraw-yes").click();
  await expect(page.getByTestId("part-case-badge")).toHaveText("Withdrawn");
  await expect(page.getByTestId("part-case-line")).toHaveText("Withdrawn by engineer@example.com on 12 December 2026: The load was on the wrong face.");
  expect(kept.withdrawals).toEqual([{ why: "The load was on the wrong face." }]);
  // the same solve can be closed again
  await expect(page.getByTestId("part-case-close")).toHaveText("Close as verified again");
  await page.getByTestId("part-case-close").click();
  await expect(page.getByTestId("part-case-badge")).toHaveText("Closed as verified");
  expect(kept.closings).toEqual([job, job]);

  // a reload reads the sign-off back
  await page.reload();
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-walls", "9");
  await expect(page.getByTestId("part-case-badge")).toHaveText("Closed as verified");

  // a solver fault fixed since the solve pulls the job back: the page says so, with what was wrong and the two ways out (amendment 4)
  kept.faults.push({ fault: "clamped-edge-free-to-turn", what: "A clamped edge was left free to turn about its own line, so the part read too soft." });
  await page.reload();
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-walls", "9");
  await expect(page.getByTestId("part-case-badge")).toHaveText("Closed as verified · pulled back");
  await expect(page.getByTestId("part-case-pulled")).toHaveText("A fault in the solver was fixed after this job was solved: A clamped edge was left free to turn about its own line, so the part read too soft. It is not used as a past job until the model is solved again and closed again, or the job is withdrawn.");
  await expect(page.getByTestId("part-case-withdraw")).toBeVisible();
  await expect(page.getByTestId("part-case-close")).toHaveCount(0); // not on the solve made before the fix
  await expect(page.locator("body")).not.toContainText("ADR-");
  expect(errors).toEqual([]);
});

test("a sign-in that may not close jobs is offered no sign-off, and sees a job's state only once it is closed (ADR-0222)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await api(page, WING, [planner("part-plan-proposed")], planner("part-approve"));
  const kept = await keeping(page, { mayClose: false });
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-forget")).toBeVisible();
  const id = new URL(page.url()).searchParams.get("project")!;
  await say(page, "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its outer side and run the static check");
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "used", { timeout: 30_000 });
  await expect.poll(() => (kept.projects.get(id)!.content as { model: { solve: { job: string } | null } }).model.solve?.job).toBe(String(WING.polls[0].job_id));
  await expect(page.getByTestId("part-card-answer")).toBeVisible();
  await expect(page.getByTestId("part-case")).toHaveCount(0);
  await expect(page.getByTestId("part-case-badge")).toHaveCount(0);

  // closed by an engineer since: the owner reads that it is, and who closed it is not named
  const setup = JSON.stringify((kept.projects.get(id)!.content as { model: { setup: unknown } }).model.setup);
  kept.cases.set(id, { status: "closed", closed_by: "engineer@example.com", closed_at: "2026-12-11T12:00:00+00:00", remembered: true, setup });
  await page.reload();
  await expect(page.getByTestId("part-case-badge")).toHaveText("Closed as verified");
  await expect(page.getByTestId("part-case")).toHaveCount(0);
  await expect(page.locator("body")).not.toContainText("engineer@example.com");
  expect(errors).toEqual([]);
});

test("a part read is kept as a model with its file: a reload opens it again with its setup and each row's source, and deleting it deletes both (ADR-0206 amendment 6)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const asked = await api(page, WING, [planner("part-plan-proposed")], planner("part-approve"));
  const kept = await keeping(page);
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-walls", "9");

  // kept once read: the model first, then the file as it was dropped, and the address names the project
  await expect(page.getByTestId("part-forget")).toBeVisible();
  const id = new URL(page.url()).searchParams.get("project")!;
  expect(id).toMatch(/^[0-9a-f-]{36}$/);
  expect(kept.files.get(id)).toEqual({ file_base64: FILE.toString("base64"), name: "example-wing.step" });
  const first = (kept.projects.get(id)!.content as { model: Record<string, unknown> }).model;
  expect(first.schema).toBe("anisotropy.model.v1");
  expect(first.part_map).toEqual(WING.read.map);
  expect(first.sources).toEqual({});

  // a plan approved: the model is saved again with the setup it leaves and where each row came from
  await say(page, "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its outer side and run the static check");
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-tree-supports")).toHaveText("S1 · ClampedW1 E4, W2 E4, W3 E4, W4 E4");
  await expect.poll(() => ((kept.projects.get(id)!.content as { model: { setup: { supports: unknown[] } } }).model.setup.supports.length)).toBe(1);
  const saved = (kept.projects.get(id)!.content as { model: { sources: Record<string, { source: string; quote: string | null }>; file: { name: string } } }).model;
  expect(saved.sources.S1).toEqual({ source: "said", quote: "clamp the root at y = 0" });
  expect(saved.file.name).toBe("example-wing.step"); // the file's receipt stays the server's
  // the plan's solve ended: the model names it with the setup it was solved on
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "used", { timeout: 30_000 });
  const job = String(WING.polls[0].job_id);
  await expect.poll(() => (kept.projects.get(id)!.content as { model: { solve: { job: string } | null } }).model.solve?.job).toBe(job);
  const solvedOn = (kept.projects.get(id)!.content as { model: { solve: { setup: unknown }; setup: unknown } }).model;
  expect(solvedOn.solve.setup).toEqual(solvedOn.setup);

  // a reload: the kept file is read back and read again, and the tree is as it was left, each row with its source
  await page.reload();
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-walls", "9");
  expect(asked.maps).toHaveLength(2);
  expect(asked.maps[1].file_base64).toBe(FILE.toString("base64"));
  await expect(page.getByTestId("project-name")).toHaveText("example-wing.step");
  await expect(page.getByTestId("part-tree-supports")).toHaveText("S1 · ClampedW1 E4, W2 E4, W3 E4, W4 E4");
  await expect(page.getByTestId("part-tree-supports").locator("[data-support]")).toHaveAttribute("title", "You said: “clamp the root at y = 0”");
  await expect(page.getByTestId("part-tree-loads")).toHaveText("L1 · Pressure 0.5 kPa, pushing on side AW2");
  // its last solve is read again and shown, with nothing solved anew
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "used");
  await expect(page.getByTestId("project-status")).toHaveText("Solved. Tell the assistant what to change, and approve to solve again.");
  expect(asked.solves).toHaveLength(1);
  expect(kept.projects.size).toBe(1); // opened again, not kept a second time
  const savesBefore = kept.saves;

  // deleted: asked once more in place, then the model and its file are gone and the page waits for a part
  await page.getByTestId("part-forget").click();
  await expect(page.getByTestId("part-forget-ask")).toContainText("The model and its file are deleted for good. Our locked backups keep a copy for up to 30 days.");
  await page.getByTestId("part-forget-yes").click();
  await expect(page.getByTestId("part-drop")).toBeVisible();
  expect(kept.projects.size).toBe(0);
  expect(kept.files.size).toBe(0);
  expect(kept.saves).toBe(savesBefore);
  expect(new URL(page.url()).searchParams.get("project")).toBeNull();

  // a project that is not the requester's, or deleted: said, and the page waits for a part
  await page.goto(`/workspace/part?project=${id}`);
  await expect(page.getByTestId("part-problem")).toHaveText("This project is not one of yours, or it was deleted.");
  expect(errors).toEqual([]);
});

test("a sentence worked as stages on a kept model names the model, so the request is deleted with it (ADR-0206 amendment 7)", async ({ page }) => {
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request.json", "utf8"));
  await api(page, WING, [planner("part-plan-proposed")], planner("part-approve"));
  await keeping(page);
  const requested: Record<string, unknown>[] = [], advanced: Record<string, unknown>[] = [];
  await page.route(/\/v1\/(workspace\/assistant|part-requests.*)$/, (route) => {
    const path = new URL(route.request().url()).pathname;
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
    if (path === "/v1/part-requests") { requested.push(route.request().postDataJSON()); return json(contract.staged); }
    advanced.push(route.request().postDataJSON());
    return json(contract.planned);
  });
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-forget")).toBeVisible(); // kept, so the page knows its model
  const id = new URL(page.url()).searchParams.get("project");
  await say(page, contract.staged.ask);
  await expect(page.getByTestId("stage-card")).toBeVisible();
  expect(Object.keys(requested[0]).sort()).toEqual(["ask", "part_map", "project", "setup"]);
  expect(requested[0].project).toBe(id);
  await expect.poll(() => advanced.length).toBeGreaterThan(0);
  expect(Object.keys(advanced[0]).sort()).toEqual(["part_map", "setup"]); // a step sends what the page holds, as before
});

test("a model the API does not keep leaves the page as it was: the part is read, nothing names a project, and no delete is offered", async ({ page }) => {
  await api(page, WING, [planner("part-plan-proposed")], planner("part-approve"));
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-walls", "9");
  await page.waitForTimeout(300);
  await expect(page.getByTestId("part-forget")).toHaveCount(0);
  expect(new URL(page.url()).searchParams.get("project")).toBeNull();
});

test("the part's shape checks that stand against it are said in the chat as a warning when the file is read (ADR-0208 amendment 2)", async ({ page }) => {
  const shape = JSON.parse(readFileSync("tests/fixtures/cad/exam/hole-near-edge-read.json", "utf8")).shape;
  await api(page, { ...WING, read: { ...(WING.read as Record<string, unknown>), shape } } as unknown as Recorded, [planner("part-plan-proposed")], planner("part-approve"));
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-walls", "9");
  const warning = page.getByTestId("part-chat-checks");
  await expect(warning).toHaveCount(1);
  await expect(warning.locator("h4")).toHaveText("The part's shape: one thing to look at");
  await expect(warning).toContainText("Hole H1 on W1 (10 mm across) has its centre 12 mm from edge E1");
  await expect(warning).toContainText("They do not change any result.");
});

test("the largest fibre stress is marked on the part apart from where it fails first, its value said not known where it lies at a joint (ADR-0172 amendment 9)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await api(page, WING_STRESSES, [planner("part-plan-proposed")], planner("part-approve"));
  await drop(page, "example-wing.step");
  const model = page.getByTestId("part-model");
  await expect(model).toHaveAttribute("data-drawn", "true");
  await say(page, "Lay up IM7/8552 [0/90]2s on every wall, clamp the root, 0.5 kPa of lift on the lower skin, and solve");
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("plan-heading")).toHaveText("Plan done · 5 of 5 steps", { timeout: 30_000 });
  await expect(model).toHaveAttribute("data-spot", "110.801239,1.759548,-15.455181");
  await expect(model).toHaveAttribute("data-peak", "171.628489,1.742768,32.004101");
  await expect(page.getByTestId("part-spot")).toHaveText("Fails first: W2, ply 4 (90°), ratio 17.3");
  await expect(page.getByTestId("part-peak")).toHaveText("Largest fibre stress: not known here, W1, ply 3 (0°)");
  expect(errors).toEqual([]);
});

test("an answer step is given from the result and reported; a refused solve is said as the chat's answer and its answers are skipped", async ({ page }) => {
  const approval = planner("part-approve-answered");
  const asked = await api(page, PANEL, [planner("part-plan-answered")], approval);
  await drop(page, "skin-panel.stp");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-walls", "1");
  await say(page, "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve and tell me which wall has the lowest strength ratio");
  await expect(page.getByTestId("plan-heading")).toHaveText("Plan · 6 steps");
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-touched", "W1");
  const answer = page.getByTestId("plan-answer");
  await expect(answer.getByTestId("plan-answer-heading")).toHaveText("W1 (Skin panel) has the lowest strength ratio, 9.44.", { timeout: 30_000 });
  await answer.locator("summary").click();
  await expect(answer).toContainText("not the part's ultimate strength");
  const job = String(PANEL.polls[0].job_id);
  await expect.poll(() => asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job ?? "-"}`)).toEqual([`5 running ${job}`, `5 done ${job}`, "6 done -"]);
  expect(asked.steps[2].body.note).toBe("W1 (Skin panel) has the lowest strength ratio, 9.44.");
});

test("a result whose mesh is too coarse beside a hole says so on the card and in the answer: not Holds, and its wall's ratio can read high (ADR-0169 amendment 3)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  // the skin panel's solve as recorded, with the mesh check the fea package answers for it (tests/fixtures/part-page/skin-panel-mesh-check.json)
  const check = JSON.parse(readFileSync("tests/fixtures/part-page/skin-panel-mesh-check.json", "utf8")).check;
  const last = PANEL.polls.at(-1) as { result: PartResult };
  const polls = [...PANEL.polls.slice(0, -1), { ...last, result: { ...last.result, checks: [...last.result.checks, check] } }];
  await api(page, PANEL, [planner("part-plan-answered")], planner("part-approve-answered"), polls);
  await drop(page, "skin-panel.stp");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-walls", "1");
  await say(page, "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve and tell me which wall has the lowest strength ratio");
  await page.getByTestId("plan-approve").click();
  const answer = page.getByTestId("plan-answer");
  await expect(answer.getByTestId("plan-answer-heading")).toHaveText("W1 (Skin panel) has the lowest strength ratio, 9.44.", { timeout: 30_000 });
  await answer.locator("summary").click();
  await expect(answer).toContainText("The mesh is too coarse at 2 small features to trust the stress beside them");
  await expect(page.getByTestId("card-verdict")).toHaveText("Not known yet. Lowest strength ratio 9.44, on W1 (Skin panel), but the mesh is too coarse beside a small feature to trust the stress there: the strength ratio of W1 can read high.");
  await expect(page.getByTestId("card-verdict")).toHaveAttribute("data-tone", "none");
  const mesh = page.getByTestId("part-mesh");
  await expect(mesh).toHaveAttribute("data-walls", "W1");
  await expect(mesh).toContainText("hole H2 of W1 (16 mm across) has 18 elements round it, where reading the stress beside it takes 64, and W1's lowest strength ratio lies beside it");
  await expect(page.getByTestId("part-balance")).toHaveAttribute("data-passed", "true");
  expect(errors).toEqual([]);
});

test("a strength read at a clamped edge says on the card, in the answer and in the table that it is less certain there, and the verdict stands (ADR-0182 amendment 21)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  // the skin panel's solve as recorded, its lowest marked as our shell marks one read at a clamped edge
  const last = PANEL.polls.at(-1) as { result: PartResult };
  const polls = [...PANEL.polls.slice(0, -1), { ...last, result: { ...last.result, walls: last.result.walls.map((w) => ({ ...w, at_held_edge: true })) } }];
  await api(page, PANEL, [planner("part-plan-answered")], planner("part-approve-answered"), polls);
  await drop(page, "skin-panel.stp");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-walls", "1");
  await say(page, "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve and tell me which wall has the lowest strength ratio");
  await page.getByTestId("plan-approve").click();
  const answer = page.getByTestId("plan-answer");
  await expect(answer.getByTestId("plan-answer-heading")).toHaveText("W1 (Skin panel) has the lowest strength ratio, 9.44.", { timeout: 30_000 });
  const line = "At a clamped edge or hole, the strength ratio of W1 (9.44) is less certain: the model holds the part perfectly rigidly there, and how firmly the real support holds it changes the stress.";
  await answer.locator("summary").click();
  await expect(answer).toContainText(line);
  await expect(page.getByTestId("card-verdict")).toHaveText("Holds. Lowest strength ratio 9.44, on W1 (Skin panel), at a clamped edge or hole, where the strength is less certain: no ply fails under the loads stated.");
  await expect(page.getByTestId("part-at-clamp")).toHaveText(line);
  await expect(page.getByTestId("part-walls-table").locator('tr[data-wall="W1"]')).toContainText("9.44 (less certain, at a clamp)");
  expect(errors).toEqual([]);
});

test("a solve's answer shows while its second solver's check still runs, with a line that says so and no files yet (ADR-0170 amendment 3)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  // the skin panel's solve as recorded, held at its last stage: the job gives the answer it has, with no second solver's check yet
  const last = PANEL.polls.at(-1) as { result: PartResult };
  const early = { ...last.result, checks: last.result.checks.filter((c) => c.name !== "twin"), standing: undefined };
  const polls = [...PANEL.polls.slice(0, -1), { ...PANEL.polls[1], state: "running", stage: "twin", result: null, early }];
  const asked = await api(page, PANEL, [planner("part-plan-answered")], planner("part-approve-answered"), polls);
  await drop(page, "skin-panel.stp");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-walls", "1");
  await say(page, "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve and tell me which wall has the lowest strength ratio");
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-second-running")).toHaveText("A second solver is still checking this answer.", { timeout: 30_000 });
  await expect(page.getByTestId("part-card-answer")).toContainText("9.44");
  await expect(page.getByTestId("part-balance")).toHaveAttribute("data-passed", "true");
  await expect(page.getByTestId("part-second")).toHaveCount(0);
  // the run is not done: its step still runs, no answer is given from it, and no model file is offered
  const job = String(PANEL.polls[0].job_id);
  expect(asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job ?? "-"}`)).toEqual([`5 running ${job}`]);
  await expect(page.getByTestId("plan-answer")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("a solve the API refuses as too large says its sentence in the chat, reports the solve failed with its job, and skips the answer", async ({ page }) => {
  const approval = planner("part-approve-answered");
  const refusal = "This part is too large to solve here: within the 30,000 elements of 8 plies a solve here takes, the element size would be 41 mm, "
    + "and its narrowest wall (80 mm) would be fewer than 4 elements across";
  const polls = [PANEL.polls[0], { ...PANEL.polls[1], state: "failed", stage: null, result: null, problem: refusal, message: refusal }];
  const asked = await api(page, PANEL, [planner("part-plan-answered")], approval, polls);
  await drop(page, "skin-panel.stp");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve and tell me which wall has the lowest strength ratio");
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-solve-refused")).toHaveText(refusal, { timeout: 30_000 });
  const card = page.getByTestId("plan-card");
  await expect(card.locator("li[data-step='5']")).toHaveAttribute("data-state", "failed");
  await expect(card.locator("li[data-step='6']")).toHaveAttribute("data-state", "skipped");
  const job = String(PANEL.polls[0].job_id);
  await expect.poll(() => asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job ?? "-"}`)).toEqual([`5 running ${job}`, `5 failed ${job}`, "6 skipped -"]);
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "roles"); // no result: the walls stay by role
});

test("a question back is answered in the next message and planned again; what is not offered is said in the catalog's words", async ({ page }) => {
  const asked = await api(page, WING, [planner("part-plan-question"), planner("part-plan-unavailable")], planner("part-approve"));
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, "clamp the root, put 2 kPa on W2 on its side A and solve");
  await expect(page.getByTestId("plan-question")).toHaveText(/^Which end of the span is the root/);
  await say(page, "the end at y = 0");
  await expect.poll(() => asked.plans.length).toBe(2);
  expect(asked.plans[1].ask).toBe("clamp the root, put 2 kPa on W2 on its side A and solve. the end at y = 0");
  const refused = page.getByTestId("plan-card").last();
  await expect(refused).toHaveAttribute("data-state", "refused");
  await expect(refused.getByTestId("plan-reason")).toContainText("Repair is not available for a part yet.");
  await expect(refused.getByTestId("plan-usual")).toHaveCount(0); // the part's page has no other reading to fall back on
  await expect(refused.getByTestId("plan-edit")).toBeVisible();
});

test("a request of its own goes past a plan's question, which stays open through a reload until its answer is given (ADR-0237 amendment 6)", async ({ page }) => {
  const asked = await api(page, WING, [planner("part-plan-question"), planner("part-plan-unavailable")], planner("part-approve"));
  await keeping(page);
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-forget")).toBeVisible();
  const ask = "clamp the root, put 2 kPa on W2 on its side A and solve", change = "Make the patch 90 mm across";
  await say(page, ask);
  await expect(page.getByTestId("plan-question")).toHaveText(/^Which end of the span is the root/);
  const open = page.getByTestId("part-still-open");
  await expect(open).toHaveCount(0); // the question is the last thing said: the next message answers it
  await say(page, change);
  await expect.poll(() => asked.plans.length).toBe(2);
  expect(asked.plans[1].ask).toBe(change); // alone, with nothing of the sentence that waits
  await expect(open).toContainText("Still open: Which end of the span is the root");
  if (process.env.PART_SHOTS) await page.screenshot({ path: `${process.env.PART_SHOTS}/still-open.png` });
  await page.reload();
  await expect(open).toContainText("Still open: Which end of the span is the root");
  await say(page, "Make the patch 100 mm across"); // a second one goes by it too
  await expect.poll(() => asked.plans.length).toBe(3);
  expect(asked.plans[2].ask).toBe("Make the patch 100 mm across");
  await say(page, "the end at y = 0");
  await expect.poll(() => asked.plans.length).toBe(4);
  expect(asked.plans[3].ask).toBe(`${ask}. the end at y = 0`);
  await expect(open).toHaveCount(0);
});

test("a question that a request went by can be left, and the next message is then its own (ADR-0237 amendment 6)", async ({ page }) => {
  const asked = await api(page, WING, [planner("part-plan-question"), planner("part-plan-unavailable")], planner("part-approve"));
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, "clamp the root, put 2 kPa on W2 on its side A and solve");
  await expect(page.getByTestId("plan-question")).toBeVisible();
  await say(page, "Make the patch 90 mm across");
  await page.getByTestId("part-still-open-leave").click();
  await expect(page.getByTestId("part-still-open")).toHaveCount(0);
  await say(page, "the end at y = 0");
  await expect.poll(() => asked.plans.length).toBe(3);
  expect(asked.plans[2].ask).toBe("the end at y = 0");
});

test("a plan read beside the engineer's past jobs names them on its card, a question back as a plan (ADR-0222 amendment 7)", async ({ page }) => {
  const beside = [{ job: "0d6f6f0c-2f0b-4c8e-9d0e-5f1f3a2b7c11", name: "Vent cover", closed: "2026-12-01" },
    { job: "7a1e9b52-64c3-4f0a-8b1d-2c9e0f4d6a22", name: "Hatch panel", closed: "2026-11-30" }];
  const says = "Read beside your past jobs Vent cover (closed 1 December 2026) and Hatch panel (closed 30 November 2026). No value is taken from them.";
  const asked = await api(page, WING, [{ ...planner("part-plan-question"), past_jobs: beside }, { ...planner("part-plan-proposed"), past_jobs: beside }],
    planner("part-approve"));
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, "clamp the root, put 2 kPa on W2 on its side A and solve");
  const question = page.getByTestId("plan-card").last();
  await expect(question).toHaveAttribute("data-state", "question");
  await expect(question.getByTestId("plan-past-jobs")).toHaveText(says);
  await say(page, "the end at y = 0");
  await expect.poll(() => asked.plans.length).toBe(2);
  const proposed = page.getByTestId("plan-card").last();
  await expect(proposed).toHaveAttribute("data-state", "proposed");
  await expect(proposed.getByTestId("plan-past-jobs")).toHaveText(says);
  expect(JSON.stringify(asked.plans)).not.toContain("Vent cover"); // the page sends no past job: the service reads the engineer's own
});

test("a question of rules or theory is answered from our pages, a section that names a tool left out; a sentence of a change is still planned (ADR-0127 amendment 1)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const asked = await api(page, WING, [planner("part-plan-proposed")], planner("part-approve"));
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");

  // asked of the pages, never planned: the section's title as the heading, its first paragraph, the rest under Details
  await say(page, "is the joint between the spar and the skin modelled");
  const joint = page.getByTestId("part-chat-answer").last();
  await expect(joint).toHaveAttribute("data-kind", "reference");
  await expect(joint.getByTestId("part-chat-heading")).toHaveText("Joints between walls");
  await expect(joint).toContainText("That is a rigid joint: the walls are joined as if they were one piece of material along the line");
  const details = joint.locator("details");
  await expect(details.locator("summary")).toHaveText("From our pages: Thin-walled parts, Joints between walls");
  await expect(details).not.toHaveAttribute("open", "");
  await details.locator("summary").click();
  await expect(details).toContainText("The joint's own strength is not checked.");
  await expect(details).toContainText("See also: Design rules for laminates, Spar caps and webs");
  expect(asked.searched).toEqual([{ question: "is the joint between the spar and the skin modelled", about: "part", limit: 3 }]);
  expect(asked.plans).toHaveLength(0);

  // the finite element page's own section, found first, names a tool of ours: the next one is shown
  await say(page, "how are the support reactions worked out from the element forces");
  const reactions = page.getByTestId("part-chat-answer").last();
  await expect(reactions.getByTestId("part-chat-heading")).toHaveText("Supports and loads on a part");
  await expect(reactions).not.toContainText(/CalculiX/i);

  // what the pages do not cover is said so, with what can be asked
  await say(page, "why is the sky blue?");
  const none = page.getByTestId("part-chat-answer").last();
  await expect(none.getByTestId("part-chat-heading")).toHaveText("Our pages do not cover that yet");
  await expect(none).toContainText("Ask what the check models or leaves out");

  // a sentence of a change and a run still goes to the planner, with the map and the setup the page holds
  await say(page, "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its outer side and run the static check");
  await expect(page.getByTestId("plan-card").last()).toHaveAttribute("data-state", "proposed");
  expect(asked.plans).toHaveLength(1);
  expect(asked.searched).toHaveLength(3);
  expect(errors).toEqual([]);
});

test("a solve on a setup not ready is asked back with what was read listed above the question, and nothing is approved (ADR-0172 amendment 1)", async ({ page }) => {
  const asked = await api(page, WING, [planner("part-plan-not-ready")], planner("part-approve"));
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0 and run the static check");
  const card = page.getByTestId("plan-card").last();
  await expect(card).toHaveAttribute("data-state", "question");
  // the layup, the clamp and the solve with its basis, the server's check aside, and no setup id in any of them
  const read = card.getByTestId("plan-read").locator("li");
  await expect(read).toHaveCount(3);
  await expect(read.nth(0)).toHaveText(/^Lay up all 9 walls \(W1 to W9\) with IM7 \/ 8552 \[45\/-45\/0\/90\]s/);
  await expect(read.nth(1)).toHaveText("Clamp the end at y = 0 mm, an end of the span: 4 edges of W1 to W4");
  await expect(read.nth(2)).toContainText("Checked by the maximum stress criterion at the first ply to fail, not the part's ultimate strength. Static and linear only: no buckling, large displacement or mesh study");
  await expect(card).not.toContainText(/\b[RSL]\d+\b/);
  await expect(card.getByTestId("plan-question")).toHaveText(/^The setup is not ready to solve: the setup loads the part nowhere/);
  await expect(card.getByTestId("plan-approve")).toHaveCount(0); // answered in the next message, never approved
  await expect(page.getByTestId("part-tree-regions")).toHaveCount(0); // nothing changed
  expect(asked.approvals).toHaveLength(0);
});

test("the opening chat and the FEA import both offer the one entry, Bring a part (STEP), and a file that is not STEP is refused before it is sent", async ({ page }) => {
  const asked = await api(page, WING, [], planner("part-approve"));
  await page.goto("/workspace");
  await page.getByTestId("workspace-part").click();
  await expect(page).toHaveURL(/\/workspace\/part\/?$/);
  await page.getByTestId("part-file-input").setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("hello") });
  await expect(page.getByTestId("part-problem")).toHaveText("Choose a STEP file: its name ends in .step or .stp.");
  expect(asked.maps).toHaveLength(0);
  await page.goto("/workspace/fea");
  await expect(page.getByTestId("part-open")).toHaveText("Bring a part (STEP)");
});

// A layup designed (ADR-0173, ADR-0172 amendment 2): the plan's design step, the design's job polled as a solve's is, its answer in the chat
// with Apply and Keep, its tables in the results panel. The design is a real one of the fea package on the library's public product wing
// (tests/fixtures/part-page/part-design-*.json), provisional until slice 5b records the API's own answers under the same names.
const part = (name: string) => JSON.parse(readFileSync(`tests/fixtures/part-page/${name}.json`, "utf8"));
const DESIGN_RUNNING: Record<string, unknown>[] = part("part-design-wing-running").polls;
const DESIGN_DONE = part("part-design-wing-done");
const DESIGN_SHORT = part("part-design-wing-short");
const DESIGN_ASK = "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 8 kPa on the lower skin pushing on its outer side, design the lightest layup to a strength ratio of 1.5 with at most 16 plies and tell me which wall has the lowest strength ratio";
const WING_MAP = WING.read.map as PartMap;
/** The walls' colours as the model draws them, by wall: "W1 128,142,163; W2 …". */
const colours = (tones: (id: string) => readonly number[]) => WING_MAP.walls.map((w) => `${w.id} ${tones(w.id).join(",")}`).join("; ");
const BY_ROLE = colours((id) => roleTones(WING_MAP).get(WING_MAP.walls.find((w) => w.id === id)!.role.is)!);
const usedBy = (result: PartResult) => colours((id) => usedRgb(result.walls.find((w) => w.id === id)));
const REGIONS_BEFORE = ["R1 · W1 to W4IM7 / 8552 [45/−45/0/90]s 8 plies, 1.463 mm", "R2 · W5 to W9IM7 / 8552 [45/−45/0/90]s 8 plies, 1.463 mm"];

/** The wing dropped, the design planned and approved: the page then starts the design and follows it. */
async function designed(page: Page, polls: Record<string, unknown>[], plan = planner("part-plan-design-wing"), approval = planner("part-approve-design-wing")) {
  const asked = await api(page, WING, [plan], approval, WING.polls, { polls });
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, DESIGN_ASK);
  await expect(page.getByTestId("plan-approve")).toHaveText("Approve and design");
  await page.getByTestId("plan-approve").click();
  return asked;
}

test("a layup designed: planned, approved, its rounds ticking in plain words, its answer short first; Apply gives the tree its layup and colours the walls by its verifying solve (ADR-0172 amendment 2)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const plan = planner("part-plan-design-wing");
  const approval = planner("part-approve-design-wing");
  const asked = await api(page, WING, [plan], approval, WING.polls, { polls: [...DESIGN_RUNNING, DESIGN_DONE] });
  await drop(page, "example-wing.step");
  const model = page.getByTestId("part-model");
  await expect(model).toHaveAttribute("data-drawn", "true");
  await say(page, DESIGN_ASK);

  // the design step's line as the server wrote it, after the setup and the server's check, an answer after it
  const card = page.getByTestId("plan-card");
  await expect(page.getByTestId("plan-heading")).toHaveText("Plan · 6 steps");
  const step = card.locator("li[data-step='5']");
  await expect(step).toHaveAttribute("data-tool", "design");
  await expect(step).toHaveAttribute("data-role", "Solver");
  await expect(step.locator(".plan-line")).toHaveText(plan.steps[4].line);
  await expect(page.getByTestId("plan-approve")).toHaveText("Approve and design");
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-tree-regions").locator("[data-region]")).toHaveText(REGIONS_BEFORE);

  // the design started with the file, the map, the setup the approval left and the step's request as the server wrote it
  await expect.poll(() => asked.designs.length).toBe(1);
  expect(asked.designs[0]).toEqual({ file_base64: FILE.toString("base64"), part_map: WING.read.map, setup: approval.setup, design: plan.steps[4].design });
  expect(asked.solves).toHaveLength(0);
  // its stages tick in plain words, on its step and under the part's name
  await expect(step).toHaveAttribute("data-state", "running");
  const note = step.getByTestId("plan-step-note");
  await expect(note).toHaveText("Solving, round 1 of up to 4", { timeout: 20_000 });
  await expect(page.getByTestId("project-status")).toHaveText(/^(Solving, round [12] of up to 4|Sizing the layups, round [12])…$/);
  await expect(note).toHaveText("Sizing the layups, round 1", { timeout: 10_000 });
  await expect(note).toHaveText("Solving, round 2 of up to 4", { timeout: 10_000 });
  await expect(step).toHaveAttribute("data-state", "done", { timeout: 20_000 });
  await expect(page.getByTestId("plan-heading")).toHaveText("Plan done · 6 of 6 steps");
  // reported with its job as it started and as it ended; the answer after it asked of its verifying solve
  const job = String(DESIGN_RUNNING[0].job_id);
  const line = "Designed: every region reaches 1.5. The walls weigh 5,554 g, from 4,474 g.";
  await expect.poll(() => asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job ?? "-"}`)).toEqual([`5 running ${job}`, `5 done ${job}`, "6 done -"]);
  expect(asked.steps[1].body.note).toBe(line);
  await expect(page.getByTestId("plan-answer").getByTestId("plan-answer-heading")).toHaveText("W2 (Lower skin) has the lowest strength ratio, 1.61.");

  // the answer, short and plain first: the verdict, the mass, one line per region, the basis, then Apply and Keep
  const answer = page.getByTestId("part-design-answer");
  await expect(answer).toHaveAttribute("data-state", "designed");
  await expect(answer.getByTestId("part-design-heading")).toHaveText("Designed: every region reaches 1.5");
  await expect(answer.getByTestId("part-design-mass")).toHaveText("The walls weigh 5,554 g, from 4,474 g.");
  await expect(answer.getByTestId("part-design-regions").locator("li")).toHaveText([
    "The skins and spars (W1 to W4): [45/−45/0/90]s, 8 plies → [45/−45/0/90/0]s, 10 plies; lowest strength ratio 1.61, on W2 (Lower skin), ply 4 at 90°, transverse tension.",
    "The ribs (W5 to W9): [45/−45/0/90]s, 8 plies, unchanged; lowest strength ratio 11.8, on W6 (Rib 2), ply 4 at 90°, transverse tension.",
  ]);
  await expect(answer.getByTestId("part-design-basis")).toHaveText("Checked by the maximum stress criterion at the first ply to fail, not the part's ultimate strength. Static and linear only, and a region made thinner is not checked for buckling.");
  await expect(answer.getByTestId("part-design-apply-note")).toHaveCount(0);
  await expect(step.getByTestId("plan-step-note")).toHaveCount(0); // said once, as the answer under the steps
  await expect(page.getByTestId("project-status")).toHaveText("Designed. Apply its layup or keep the current one, in the chat.");

  // the results panel: the verdict, the mass and each region's choice; the full tables under Details. Nothing applied yet
  await expect(page.getByTestId("card-verdict")).toHaveText("Designed. Every region reaches 1.5.");
  await expect(page.getByTestId("part-design-card-mass")).toHaveText("Walls' mass5,554 g, from 4,474 g");
  await expect(page.getByTestId("part-design-card-region")).toHaveText(["R1 · W1 to W48 → 10 plies, ratio 1.61", "R2 · W5 to W98 plies, unchanged, ratio 11.8"]);
  await page.getByTestId("details-toggle").click();
  await expect(page.getByTestId("part-design-table").locator("tbody tr")).toHaveText([
    "R1 · W1 to W4[45/−45/0/90]s, 8 plies→ [45/−45/0/90/0]s, 10 plies4,320 → 5,400 g1.61 on W2 (Lower skin), ply 4 at 90°, transverse tension",
    "R2 · W5 to W9[45/−45/0/90]s, 8 plies→ [45/−45/0/90]s, 8 plies, unchanged154.1 → 154.1 g11.8 on W6 (Rib 2), ply 4 at 90°, transverse tension",
  ]);
  await expect(page.getByTestId("part-rounds-table").locator("tbody tr")).toHaveText([
    "1R181.071.07[45/−45/0/90/0]s, 10 pliesYes", "1R287.77.71[45/−45/0/90]s, 8 pliesNo",
    "2R1101.611.61[45/−45/0/90/0]s, 10 pliesNo", "2R2811.811.8[45/−45/0/90]s, 8 pliesNo",
  ]);
  await page.getByTestId("details-close").click();
  await expect(page.getByTestId("part-tree-regions").locator("[data-region]")).toHaveText(REGIONS_BEFORE);
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "roles");
  await expect(model).toHaveAttribute("data-colours", BY_ROLE);

  // Apply: the designed setup is the part's, the tree's regions with it, and the walls coloured by the verifying solve; nothing else
  const supports = await page.getByTestId("part-tree-supports").textContent();
  const loads = await page.getByTestId("part-tree-loads").textContent();
  await answer.getByTestId("part-design-apply").click();
  await expect(answer.getByTestId("part-design-choice")).toHaveText("Applied: the model tree holds this layup, and the walls show the strength it uses.");
  await expect(answer.getByTestId("part-design-apply")).toHaveCount(0);
  await expect(page.getByTestId("part-tree-regions").locator("[data-region]")).toHaveText([
    "R1 · W1 to W4IM7 / 8552 [45/−45/0/90/0]s 10 plies, 1.829 mm", "R2 · W5 to W9IM7 / 8552 [45/−45/0/90]s 8 plies, 1.463 mm"]);
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "used");
  await expect(model).toHaveAttribute("data-colours", usedBy(DESIGN_DONE.result.part_result));
  await expect(page.getByTestId("part-tree-supports")).toHaveText(supports!);
  await expect(page.getByTestId("part-tree-loads")).toHaveText(loads!);
  await expect(page.getByTestId("part-tree-analysis").locator("dd")).toHaveText("Maximum stress");
  await expect(page.getByTestId("card-verdict")).toHaveText("Designed. Every region reaches 1.5.");
  await expect(page.getByTestId("part-design-card-choice")).toHaveText("Applied: the model tree holds this layup.");
  await expect(page.getByTestId("project-status")).toHaveText("Designed layup applied. Tell the assistant what to change, and approve to solve again.");
  expect([asked.plans.length, asked.approvals.length, asked.solves.length, asked.designs.length]).toEqual([1, 1, 0, 1]);
  // the next sentence is planned on the setup the design left
  await say(page, "what is the lowest strength ratio now");
  await expect.poll(() => asked.plans.length).toBe(2);
  expect(asked.plans[1].setup).toEqual(DESIGN_DONE.result.setup);
  // nothing of the design's own sentences, its engine's names or the solver's checks is shown
  await expect(page.locator("body")).not.toContainText("CalculiX");
  await expect(page.locator("body")).not.toContainText("max_stress");
  await expect(page.locator("body")).not.toContainText("in the verifying solve;");
  expect(errors).toEqual([]);
});

test("Keep the current layup changes nothing: the tree, the walls and the setup the next plan is made on stay as they were", async ({ page }) => {
  const approval = planner("part-approve-design-wing");
  const asked = await designed(page, [DESIGN_RUNNING[0], DESIGN_RUNNING[3], DESIGN_DONE]);
  const answer = page.getByTestId("part-design-answer");
  await expect(answer.getByTestId("part-design-keep")).toHaveText("Keep the current layup", { timeout: 20_000 });
  const model = page.getByTestId("part-model");
  await answer.getByTestId("part-design-keep").click();
  await expect(answer.getByTestId("part-design-choice")).toHaveText("The current layup is kept: nothing was changed.");
  await expect(answer.getByTestId("part-design-apply")).toHaveCount(0);
  await expect(page.getByTestId("part-tree-regions").locator("[data-region]")).toHaveText(REGIONS_BEFORE);
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "roles");
  await expect(model).toHaveAttribute("data-colours", BY_ROLE);
  await expect(page.getByTestId("part-design-card-choice")).toHaveText("Not applied: the current layup is kept.");
  await expect(page.getByTestId("project-status")).toHaveText("The current layup is kept. Tell the assistant what to change, and approve to solve again.");
  await say(page, "what is the lowest strength ratio now");
  await expect.poll(() => asked.plans.length).toBe(2);
  expect(asked.plans[1].setup).toEqual(approval.setup);
  expect([asked.approvals.length, asked.solves.length, asked.designs.length]).toEqual([1, 0, 1]);
});

test("a design that falls short says which walls and why, and Apply, still offered, says its layup does not reach the target", async ({ page }) => {
  // the plan as the server would write it for an unreachable strength ratio of 4, the design's own
  const plan = planner("part-plan-design-wing");
  plan.steps[4].design.target_strength_ratio = 4;
  plan.steps[4].line = plan.steps[4].line.replace("strength ratio of 1.5", "strength ratio of 4");
  const approval = planner("part-approve-design-wing");
  approval.plan.steps[4] = { ...plan.steps[4] };
  const asked = await designed(page, [DESIGN_RUNNING[0], DESIGN_RUNNING[3], DESIGN_SHORT], plan, approval);
  const answer = page.getByTestId("part-design-answer");
  await expect(answer).toHaveAttribute("data-state", "fell short", { timeout: 20_000 });
  await expect(answer.getByTestId("part-design-heading")).toHaveText("Fell short: the skins and spars (W1 to W4) reach 2.57, below 4");
  await expect(answer.getByTestId("part-design-why")).toHaveText("No stack of at most 16 plies reaches 4 there: this is the strongest the design found. Allow more plies, other angles or a stronger material.");
  await expect(answer.getByTestId("part-design-mass")).toHaveText("The walls weigh 8,794 g, from 4,474 g.");
  await expect(answer.getByTestId("part-design-regions").locator("li")).toHaveCount(2);
  await expect(answer.getByTestId("part-design-apply-note")).toHaveText("This layup does not reach 4: it is the strongest the design found within 16 plies.");
  await expect(page.getByTestId("card-verdict")).toHaveText("Fell short. The skins and spars (W1 to W4) reach 2.57, below 4.");
  await expect(page.getByTestId("card-verdict")).toHaveAttribute("data-tone", "past");
  await expect(page.getByTestId("project-status")).toHaveText("The design fell short of its target. Apply its layup or keep the current one, in the chat.");
  const job = String(DESIGN_RUNNING[0].job_id);
  await expect.poll(() => asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job ?? "-"}`)).toEqual([`5 running ${job}`, `5 done ${job}`, "6 done -"]);
  expect(asked.steps[1].body.note).toBe("Fell short: the skins and spars (W1 to W4) reach 2.57, below 4. The walls weigh 8,794 g, from 4,474 g.");
  await answer.getByTestId("part-design-apply").click();
  await expect(page.getByTestId("part-tree-regions").locator("[data-region='R1']")).toHaveText("R1 · W1 to W4IM7 / 8552 [45/−45/0/45/−45/0/90/0]s 16 plies, 2.926 mm");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-colours", usedBy(DESIGN_SHORT.result.part_result));
});

test("a design the API refuses at its start (422) says its sentence in the chat, reports its step skipped, and skips the answer after it", async ({ page }) => {
  const refusal = "This part is too large to design here: a design is meshed for the thickest stack it allows, 16 plies here: allow fewer plies";
  const asked = await api(page, WING, [planner("part-plan-design-wing")], planner("part-approve-design-wing"), WING.polls, { refused: refusal });
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, DESIGN_ASK);
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-design-refused")).toHaveText(refusal);
  const card = page.getByTestId("plan-card");
  await expect(card.locator("li[data-step='5']")).toHaveAttribute("data-state", "failed");
  await expect(card.locator("li[data-step='6']")).toHaveAttribute("data-state", "skipped");
  await expect.poll(() => asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job ?? "-"}`)).toEqual(["5 skipped -", "6 skipped -"]);
  expect(asked.designs).toHaveLength(1);
  await expect(page.getByTestId("part-design-answer")).toHaveCount(0);
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "roles");
  await expect(page.getByTestId("part-tree-regions").locator("[data-region]")).toHaveText(REGIONS_BEFORE); // the approval's setup, no more
});

// A repair on a wall (slice 6, ADR-0172 amendment 3): the plan's repair step, the repair's job polled as a solve's is, its answer in the
// chat short first, its site ringed on the part, its tables in the results panel, and Open in the repair page. The API's own answers
// on the library's public product wing at 0.5 kPa and 8 kPa (tests/fixtures/part-page/part-repair-wing-*.json, written by
// scripts/make-part-page-fixtures.py --repairs): the fea package's repair (ADR-0175) and the engine's hand calculation of its file.
const REPAIR_RUNNING: Record<string, unknown>[] = part("part-repair-wing-running").polls.slice(0, -1); // the last poll is the repair done
const REPAIR_DONE = part("part-repair-wing-done");
const REPAIR_PAST = part("part-repair-wing-past");
const REPAIR_ANALYZE = part("part-repair-wing-analyze");
const REPAIR_ASK = "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its outer side, and repair a 25 mm hole in the lower skin at x = 200 mm, y = 250 mm, z = -10 mm with a flush repair of 4 steps 12.5 mm long, bonded with an adhesive of shear modulus 1000 MPa, 0.1 mm thick, with a shear strength of 30 MPa";
const REPAIR_KEY = "anisotropy.repair.v1"; // where the repair page kept its one repair before there were conversations (ADR-0235)
const REPAIR_LINE = "The adhesive stays elastic at the lower skin's load at the repair. The load there is 26.25 N/mm; the adhesive's elastic limit load is 228.9 N/mm, by hand. No factor of safety is applied.";
/** The repairs this browser's conversations hold. */
const kept = (page: Page): Promise<Record<string, unknown>[]> => page.evaluate(() => Object.keys(localStorage).filter((key) => key.startsWith("anisotropy.conversation.v1."))
  .map((key) => JSON.parse(localStorage.getItem(key)!)).filter((copy) => copy.kind === "repair").map((copy) => copy.values.repair));

/** The wing dropped, the repair planned and approved: the page then starts the repair and follows it. */
async function repaired(page: Page, repair: Repairing, plan = planner("part-plan-repair-wing"), approval = planner("part-approve-repair-wing")) {
  const asked = await api(page, WING, [plan], approval, WING.polls, undefined, repair);
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, REPAIR_ASK);
  await expect(page.getByTestId("plan-approve")).toHaveText("Approve and repair");
  await page.getByTestId("plan-approve").click();
  return asked;
}

test("a repair on a wall: planned, approved, its stages ticking, its answer short first and its site ringed; Open in the repair page carries it there at the wall's load (ADR-0172 amendment 3)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const plan = planner("part-plan-repair-wing");
  const approval = planner("part-approve-repair-wing");
  const asked = await api(page, WING, [plan], approval, WING.polls, undefined, { polls: [...REPAIR_RUNNING, REPAIR_DONE], analyze: REPAIR_ANALYZE });
  await drop(page, "example-wing.step");
  const model = page.getByTestId("part-model");
  await expect(model).toHaveAttribute("data-drawn", "true");
  await say(page, REPAIR_ASK);

  // the repair step's line as the server wrote it, after the setup and the server's check
  const card = page.getByTestId("plan-card");
  await expect(page.getByTestId("plan-heading")).toHaveText("Plan · 5 steps");
  const step = card.locator("li[data-step='5']");
  await expect(step).toHaveAttribute("data-tool", "repair");
  await expect(step).toHaveAttribute("data-role", "Solver");
  await expect(step.locator(".plan-line")).toHaveText(plan.steps[4].line);
  await expect(card.locator("li[data-step='4'] .plan-line")).toHaveText("Check the setup before the repair");
  await expect(page.getByTestId("plan-approve")).toHaveText("Approve and repair");
  await page.getByTestId("plan-approve").click();

  // the repair started with the file, the map, the setup the approval left and the step's request as the server wrote it
  await expect.poll(() => asked.repairs.length).toBe(1);
  expect(asked.repairs[0]).toEqual({ file_base64: FILE.toString("base64"), part_map: WING.read.map, setup: approval.setup, repair: plan.steps[4].repair });
  expect([asked.solves.length, asked.designs.length]).toEqual([0, 0]);
  // its stages tick in plain words, on its step and under the part's name
  await expect(step).toHaveAttribute("data-state", "running");
  const note = step.getByTestId("plan-step-note");
  await expect(note).toHaveText("Solving the part", { timeout: 20_000 });
  await expect(page.getByTestId("project-status")).toHaveText(/^(Solving the part|Finding the load at the repair)…$/);
  await expect(note).toHaveText("Finding the load at the repair", { timeout: 10_000 });
  await expect(step).toHaveAttribute("data-state", "done", { timeout: 20_000 });
  await expect(page.getByTestId("plan-heading")).toHaveText("Plan done · 5 of 5 steps");
  // reported with its job as it started and as it ended
  const job = String(REPAIR_RUNNING[0].job_id);
  await expect.poll(() => asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job ?? "-"}`)).toEqual([`5 running ${job}`, `5 done ${job}`]);
  expect(asked.steps[1].body.note).toBe(REPAIR_LINE);

  // the answer, short and plain first: elastic or not at the wall's load, the two loads, the repair, the direction, then the basis
  const answer = page.getByTestId("part-repair-answer");
  await expect(answer).toHaveAttribute("data-elastic", "true");
  await expect(answer.getByTestId("part-repair-heading")).toHaveText("The adhesive stays elastic at the lower skin's load at the repair");
  await expect(answer.getByTestId("part-repair-loads")).toHaveText("The load there is 26.25 N/mm; the adhesive's elastic limit load is 228.9 N/mm, by hand.");
  await expect(answer.getByTestId("part-repair-line")).toHaveText("A flush repair: 4 steps of 12.5 mm, 100 mm across, cut from side A (the outer side).");
  await expect(answer.getByTestId("part-repair-direction")).toHaveText("The load is tension, at −0.7105° from the lower skin's 0° direction (along y); the repair's plies are turned to it.");
  await expect(answer.getByTestId("part-repair-basis")).toHaveText("The part is not solved again with the repair in it. The load across and the wall's bending at the repair are not in the repair's slice, and the wall is taken flat there. By hand, elastic. Not the repair's strength: the adhesive yields before it fails. No factor of safety is applied.");
  await expect(step.getByTestId("plan-step-note")).toHaveCount(0); // said once, as the answer under the steps
  await expect(page.getByTestId("project-status")).toHaveText("Repair worked by hand. Open it in the repair page to solve its slice, or tell the assistant what to change.");

  // the site ringed on the lower skin, the repair's width across, and its key under the walls'
  await expect(model).toHaveAttribute("data-ring", `W2 ${REPAIR_DONE.result.site.at_mm.join(",")} 100`);
  await expect(page.getByTestId("part-ring-note")).toHaveText("The repair, 100 mm across, on W2 (Lower skin)");
  // the results panel: the verdict, the loads, the repair and the site; the tables under Details
  await expect(page.getByTestId("card-verdict")).toHaveText("The adhesive stays elastic at 26.25 N/mm. By hand, it reaches its elastic limit at 228.9 N/mm.");
  await expect(page.getByTestId("card-verdict")).toHaveAttribute("data-tone", "holds");
  await expect(page.getByTestId("part-repair-card-row")).toHaveText(["Load at the repair26.25 N/mm, tension, −0.7105° from the 0° direction",
    "Elastic limit load228.9 N/mm, by hand", "RepairFlush, 4 × 12.5 mm, 100 mm across", "SiteW2 (Lower skin), 2.543 mm from the point given"]);
  await expect(page.getByTestId("part-repair-card-note")).toHaveText("Not the repair's strength: the adhesive yields before it fails. No factor of safety is applied.");
  await page.getByTestId("details-toggle").click();
  await expect(page.getByTestId("part-repair-site-table").locator("tbody tr")).toHaveText([
    "WallW2 (Lower skin)", "Asked at(200, 250, −10) mm", "Site on the wall(200.1, 250, −12.54) mm, 2.543 mm from the point given",
    "Nearest edge or jointThe joint with W3 (Front spar), 87.66 mm away", "Repair's reach50 mm from the site, 465 points of the wall within it",
    "Load at the repair26.25 N/mm, tension", "Its direction−0.7105° from the wall's 0° direction", "Load across it0.1403 N/mm",
    "Nx, Ny, Nxy there(26.24, 0.1443, −0.3237) N/mm", "Mx, My, Mxy there(−0.01367, −0.1896, −0.109) N·mm/mm", "Where it is largest(160.5, 223.2, −14.08) mm",
  ]);
  await expect(page.getByTestId("part-repair-table").locator("tbody tr")).toHaveText([
    "KindFlush, in a stepped cut, from side A (the outer side)", "Damage25 mm across", "Steps4 of 12.5 mm, 1 ply each", "Across100 mm",
    "Wall's layup, from side A[45/−45/0/90]s", "In the load's axes, lowest first[45.7/−44.3/0.711/−89.3]s", "Patch plies, deepest first[−89.3/0.711/−44.3/45.7]",
    "Largest bondline shear3.44 MPa, at the inner end of the ledge of step 2", "Elastic limit load228.9 N/mm",
  ]);
  await page.getByTestId("details-close").click();
  // nothing of the engine's names or the solver's checks is shown, and nothing of the repair's gives a strength or a margin
  for (const word of ["CalculiX", "max_stress", "repair_report", "repair_from_dict"]) await expect(page.locator("body")).not.toContainText(word);
  for (const id of ["part-repair-answer", "part-card-answer", "part-repair-details", "card-verdict"]) {
    for (const word of ["margin", "strong enough", "carries", "passes", "safety factor"]) await expect(page.getByTestId(id)).not.toContainText(word);
  }

  // Open in the repair page: a conversation of its own begins there with the repair file
  await answer.getByTestId("part-repair-open").click();
  await expect(page).toHaveURL(/\/workspace\/repair\/?\?c=/);
  expect(await kept(page)).toEqual([REPAIR_DONE.result.repair_file]);
  await expect(page.getByTestId("project-name")).toHaveValue(REPAIR_DONE.result.repair_file.title);
  // the repair page works the repair as it was cut, at the wall's load as its stated load
  await expect.poll(() => asked.analyzed.length).toBeGreaterThan(0);
  expect(asked.analyzed[0]).toEqual({ repair: REPAIR_DONE.result.repair_file });
  await expect(page.getByTestId("card-verdict")).toHaveText("The adhesive is elastic at 26.25 N/mm. By hand, the adhesive reaches its elastic limit at 228.9 N/mm.");
  await expect(page.getByTestId("repair-headline")).toHaveText("Largest bondline shear 3.44 MPa under 26.25 N/mm");
  expect(errors).toEqual([]);
});

test("a repair past its elastic limit at the wall's load says so plainly, with the two loads and no ratio of them", async ({ page }) => {
  // the same plan with 8 kPa for its pressure, as the server would write it, and the setup its approval leaves
  const eight = <T,>(o: T): T => JSON.parse(JSON.stringify(o).replaceAll("0.5 kPa", "8 kPa").replaceAll('"pressure_kPa":0.5', '"pressure_kPa":8'));
  const plan = eight(planner("part-plan-repair-wing"));
  const approval = eight(planner("part-approve-repair-wing"));
  expect(approval.setup).toEqual(REPAIR_PAST.result.setup);
  const ofPast = (poll: Record<string, unknown>) => ({ ...poll, job_id: REPAIR_PAST.job_id }); // the 8 kPa repair is a job of its own
  const asked = await repaired(page, { polls: [ofPast(REPAIR_RUNNING[0]), ofPast(REPAIR_RUNNING[3]), REPAIR_PAST] }, plan, approval);
  const answer = page.getByTestId("part-repair-answer");
  await expect(answer).toHaveAttribute("data-elastic", "false", { timeout: 20_000 });
  await expect(answer.getByTestId("part-repair-heading")).toHaveText("The adhesive is past its elastic limit at the lower skin's load at the repair");
  await expect(answer.getByTestId("part-repair-loads")).toHaveText("The load there is 420 N/mm; the adhesive's elastic limit load is 228.9 N/mm, by hand.");
  await expect(page.getByTestId("card-verdict")).toHaveText("The adhesive is past its elastic limit at 420 N/mm. By hand, it reaches its elastic limit at 228.9 N/mm.");
  await expect(page.getByTestId("card-verdict")).toHaveAttribute("data-tone", "past");
  const job = String(REPAIR_PAST.job_id);
  await expect.poll(() => asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job ?? "-"}`)).toEqual([`5 running ${job}`, `5 done ${job}`]);
  expect(asked.steps[1].body.note).toBe("The adhesive is past its elastic limit at the lower skin's load at the repair. The load there is 420 N/mm; the adhesive's elastic limit load is 228.9 N/mm, by hand. No factor of safety is applied.");
  expect(asked.repairs[0].setup).toEqual(REPAIR_PAST.result.setup);
  for (const word of ["1.834", "1.83", "0.5451", "0.545", "fails under", "margin"]) await expect(page.getByTestId("part-repair-answer")).not.toContainText(word);
});

test("a repair opened in the repair page takes no other's place: each has its own conversation, and opened twice it is the same one", async ({ page }) => {
  const other = { ...REPAIR_DONE.result.repair_file, title: "Skin repair, bay 3", steps: { count: 3, length: 15, plies: 1 } };
  await page.addInitScript(([key, text]) => { localStorage.setItem(key, text); }, [REPAIR_KEY, JSON.stringify(other)]); // the one repair kept before there were conversations
  const asked = await repaired(page, { polls: [REPAIR_RUNNING[0], REPAIR_RUNNING[3], REPAIR_DONE], analyze: REPAIR_ANALYZE });
  await expect(page.getByTestId("part-repair-open")).toBeVisible({ timeout: 20_000 });
  await page.getByTestId("part-repair-open").click();
  await expect(page).toHaveURL(/\/workspace\/repair\/?\?c=/);
  await expect(page.getByTestId("project-name")).toHaveValue(REPAIR_DONE.result.repair_file.title);
  await expect.poll(() => asked.analyzed.length).toBeGreaterThan(0);
  expect(asked.analyzed[0]).toEqual({ repair: REPAIR_DONE.result.repair_file });
  expect((await kept(page)).map((r) => r.title).sort()).toEqual([REPAIR_DONE.result.repair_file.title, "Skin repair, bay 3"].sort());
  // the other one is as it was, in its own conversation
  await page.getByTestId("conversation-past").click();
  await page.getByTestId("conversation-open").filter({ hasText: "Skin repair, bay 3" }).click();
  await expect(page.getByTestId("project-name")).toHaveValue("Skin repair, bay 3");
  expect(await kept(page)).toContainEqual(other);
});

test("a repair the API refuses at its start (422) says its sentence in the chat as a refused solve does, reports its step skipped, and rings nothing", async ({ page }) => {
  // a refusal of the repair's reader before any job (ADR-0175), in words of the shape it writes; a repair that does not fit at its site is
  // refused later, by its job, after the part's solve
  const refusal = "The repair reaches 150 mm from its middle, and the lower skin (W2) is 120 mm across at its narrowest: it cannot lie on that wall";
  const asked = await repaired(page, { refused: refusal });
  await expect(page.getByTestId("part-repair-refused")).toHaveText(refusal);
  await expect(page.getByTestId("part-repair-refused")).toHaveAttribute("data-state", "failed");
  const card = page.getByTestId("plan-card");
  await expect(card.locator("li[data-step='5']")).toHaveAttribute("data-state", "failed");
  await expect(card.locator("li[data-step='5']").getByTestId("plan-step-note")).toHaveCount(0); // said once, as the answer
  await expect.poll(() => asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job ?? "-"}`)).toEqual(["5 skipped -"]);
  expect([asked.repairs.length, asked.solves.length]).toEqual([1, 0]);
  await expect(page.getByTestId("part-repair-answer")).toHaveCount(0);
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-ring", "");
  await expect(page.getByTestId("part-ring-note")).toHaveCount(0);
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "roles");
});

// Damage on a wall of a part (ADR-0237): the damage drawn on the model with the plan and confirmed by approving it, the run polled as a
// solve's is, the part's load undamaged, damaged and patched side by side, the patch and each state over the model, and a follow-up that
// changes one size. The API's own answers on the library's public skin panel, damaged four plies deep (tests/fixtures/part-page/part-damage.json,
// written by scripts/make-part-page-fixtures.py --damage), and the plan and its approval (tests/fixtures/planner/part-*-damage.json).
const DAMAGE = part("part-damage");
const DAMAGED_PANEL = { ...PANEL, read: DAMAGE.read } as Recorded;
const DAMAGE_PLAN = planner("part-plan-damage"), DAMAGE_APPROVAL = planner("part-approve-damage");
const DAMAGE_STATES = DAMAGE.polls.at(-1).result.states;
const kN = (newtons: number): string => `${shown(newtons / 1e3)} kN`;

test("damage on a part: drawn before it is approved, solved in stages, its three loads side by side, the patch and each state over the model, and a follow-up keeps it (ADR-0237)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  // the follow-up's plan: the same damage, two of the patch's sizes now stated
  const again = { ...DAMAGE_PLAN, id: "5d1f2c3a-7777-4888-9999-000000000002", ask: "Make it 2 steps, each 8 mm long",
    steps: [{ ...DAMAGE_PLAN.steps[3], n: 1 }, { ...DAMAGE_PLAN.steps[4], n: 2, damage: { ...DAMAGE_PLAN.steps[4].damage, patch: { steps: 2, step_length_mm: 8 } } }], done: [] };
  const asked = await api(page, DAMAGED_PANEL, [DAMAGE_PLAN, again], DAMAGE_APPROVAL, PANEL.polls, undefined, undefined, { polls: DAMAGE.polls, fields: DAMAGE.fields });
  await drop(page, "panel.step");
  const model = page.getByTestId("part-model");
  await expect(model).toHaveAttribute("data-drawn", "true");
  await say(page, DAMAGE_PLAN.ask);

  // the damage drawn on the model and asked about, with nothing solved
  const card = page.getByTestId("plan-card");
  await expect(card.locator("li[data-step='5'] .plan-line")).toHaveText(DAMAGE_PLAN.steps[4].line);
  await expect(model).toHaveAttribute("data-place", "W1 100,40,0 24");
  await expect(page.getByTestId("part-damage-note")).toHaveText("Damage 24 mm across, 4 plies deep from side A of W1 (Skin panel). Not solved yet: approve the plan if this is the damage.");
  await expect(page.getByTestId("part-damage-confirm")).toContainText("The damage is drawn on the model.");
  await expect(page.getByTestId("part-tree-damage")).toContainText("Damage 24 mm across, 4 plies deep from side A of W1 (Skin panel)");
  expect(asked.damages).toHaveLength(0);
  await page.getByTestId("plan-approve").click();

  // the run started with the file, the map, the setup the approval left and the step's request as the server wrote it
  await expect.poll(() => asked.damages.length).toBe(1);
  expect(asked.damages[0]).toEqual({ file_base64: FILE.toString("base64"), part_map: DAMAGE.read.map, setup: DAMAGE_APPROVAL.setup, ...DAMAGE_PLAN.steps[4].damage });
  expect([asked.solves.length, asked.repairs.length]).toEqual([0, 0]);
  const step = card.locator("li[data-step='5']");
  await expect(step.getByTestId("plan-step-note")).toHaveText("Solving it with the damage", { timeout: 20_000 });
  await expect(step).toHaveAttribute("data-state", "done", { timeout: 30_000 });
  const job = String(DAMAGE.polls[0].job_id);
  await expect.poll(() => asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job ?? "-"}`)).toEqual([`5 running ${job}`, `5 done ${job}`]);

  const [undamaged, damaged, patched] = DAMAGE_STATES.map((s: { carries: { factor: number } }) => s.carries.factor);
  // the answer, short first: the damaged part's load, the patch's as an estimate, the three states side by side
  const answer = page.getByTestId("part-damage-answer");
  await expect(answer.getByTestId("part-damage-heading")).toHaveText(`The damage takes no load from the part: it carries ${kN(damaged)}.`);
  await expect(answer.getByTestId("part-damage-patch")).toHaveText(`With the patch it carries up to ${kN(patched)}, 100 % of the undamaged part's, if the bond holds. The adhesive starts to yield at ${kN(DAMAGE_STATES[2].adhesive.factor)}.`);
  // the recorded answer is one worked before the elements at a step's end followed its plies (ADR-0237 amendment 7), so it says so
  await expect(answer.getByTestId("part-damage-high")).toContainText("They were worked before this was corrected: ask for the damage to be worked again.");
  await expect(page.getByTestId("part-damage-card-high")).toBeVisible();
  await expect(answer.getByTestId("part-damage-table").locator("tr[data-row='carries']")).toHaveText(`Load it carries${kN(undamaged)}${kN(damaged)}up to ${kN(patched)}`);
  // the damage is four plies deep: the first ply's crack without the patch is an estimate (ADR-0237 amendment 11)
  await expect(answer.getByTestId("part-damage-table").locator("tr[data-row='starts'] td").nth(1)).toHaveText(/^about /);
  await expect(answer.getByTestId("part-damage-crack")).toContainText("The load without the patch is an estimate: the crack may come at about two thirds of it, or lower still.");
  await expect(answer.getByTestId("part-damage-sizes")).toHaveText("The patch: 4 steps of 1 ply, each 6 mm long, 60 mm across, cut from side A, bonded with FM 300, 0.2 mm thick.");
  await expect(answer.getByTestId("part-damage-basis")).toContainText("An estimate: the load the bond lets go at is not worked, so test the repair before you rely on it.");
  await expect(answer.getByTestId("part-damage-basis")).toContainText("not the repair's strength");
  await expect(page.getByTestId("part-card-answer")).toHaveAttribute("data-shows", "damage");

  // over the model: the patch first, then each state at the load the damaged part carries, its values read once
  const views = page.getByTestId("part-damage-views");
  await expect(model).toHaveAttribute("data-patch", "4");
  await expect(model).toHaveAttribute("data-circles", "3");
  await expect(page.getByTestId("part-patch-note")).toContainText("its thickness drawn");
  await views.getByRole("button", { name: "With the patch" }).click();
  await expect(model).toHaveAttribute("data-elements", String(DAMAGE_STATES[2].elements), { timeout: 20_000 });
  await expect(model).toHaveAttribute("data-patch", "");
  await expect(page.getByTestId("part-field-shows")).toHaveText(`With the patch, at ${kN(damaged)}: what the damaged part carries`);
  await views.getByRole("button", { name: "Damaged", exact: true }).click();
  await expect(page.getByTestId("part-field-shows")).toHaveText(`Damaged, at ${kN(damaged)}: what the damaged part carries`);
  await views.getByRole("button", { name: "With the patch" }).click();
  await expect(page.getByTestId("part-field-shows")).toHaveText(`With the patch, at ${kN(damaged)}: what the damaged part carries`);
  expect(asked.states).toEqual(["repaired", "damaged"]); // read once each

  // the details: the patch cut through its middle, its steps and what the answer rests on
  await page.getByTestId("details-toggle").click();
  await expect(page.getByTestId("part-damage-section")).toBeVisible();
  await expect(page.getByTestId("part-damage-steps").locator("tbody tr")).toHaveCount(4);
  await expect(page.getByTestId("part-damage-rests")).toContainText("Beside a hole the fibres are read 0.75 mm from its edge");
  // the patch and each state's model as files, under the part's own name and the state's; a file the run did not keep is said (amendment 5)
  const files = page.getByTestId("part-damage-files");
  await expect(files.getByRole("row")).toHaveText(["PatchCAD (STEP)", "UndamagedAbaqus (.inp)Ansys (.cdb)", "DamagedAbaqus (.inp)Ansys (.cdb)", "With the patchAbaqus (.inp)Ansys (.cdb)"]);
  for (const [key, name, holds] of [["patch", "panel-patch.step", "step patch"], ["abaqus-repaired", "panel-repaired-abaqus.inp", "abaqus repaired"], ["ansys-damaged", "panel-damaged-ansys.cdb", "ansys damaged"]]) {
    const [saved] = await Promise.all([page.waitForEvent("download"), page.getByTestId(`part-damage-file-${key}`).click()]);
    expect(saved.suggestedFilename()).toBe(name);
    expect(readFileSync(await saved.path(), "utf8")).toBe(holds);
    await expect(page.getByTestId("part-damage-file-saved")).toContainText(`Saved ${name}.`);
  }
  await page.getByTestId("part-damage-file-abaqus-undamaged").click();
  await expect(page.getByTestId("part-damage-file-problem")).toHaveText("This run kept no such file. Work the damage again to get one.");
  await expect(page.getByTestId("part-damage-file-saved")).toHaveCount(0);
  await page.getByTestId("details-close").click();
  await expect(page.getByTestId("part-tree-damage")).toContainText("4 steps, 60 mm across");
  for (const word of ["CalculiX", "max_stress", "MITC4"]) await expect(page.locator("body")).not.toContainText(word);

  // a sentence about the patch alone is planned on the damage the page holds
  await say(page, again.ask);
  await expect.poll(() => asked.plans.length).toBe(2);
  expect(asked.plans[0].damaged).toBeUndefined();
  expect(asked.plans[1].damaged).toEqual(DAMAGE_PLAN.steps[4].damage);
  expect(asked.plans[1].setup).toEqual(DAMAGE_APPROVAL.setup);
  await expect(page.getByTestId("plan-approve").last()).toBeVisible();
  expect(errors).toEqual([]);
});

test("damage the API refuses at its start (422) says its sentence in the chat, reports its step skipped, and the damage stays drawn nowhere as solved (ADR-0237)", async ({ page }) => {
  const refusal = "The damage reaches 12 mm from its middle, and an edge of wall W1 is 9 mm away: damage at an edge, a hole or a joint is not worked yet";
  const asked = await api(page, DAMAGED_PANEL, [DAMAGE_PLAN], DAMAGE_APPROVAL, PANEL.polls, undefined, undefined, { refused: refusal });
  await drop(page, "panel.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, DAMAGE_PLAN.ask);
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-damage-refused")).toHaveText(refusal);
  await expect(page.getByTestId("part-damage-refused")).toHaveAttribute("data-state", "failed");
  await expect.poll(() => asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job ?? "-"}`)).toEqual(["5 skipped -"]);
  await expect(page.getByTestId("part-damage-answer")).toHaveCount(0);
  await expect(page.getByTestId("part-damage-views")).toHaveCount(0);
});

/** A second plan on the damaged panel, and its approval: a new layup alone, or with a solve of the part after it. */
const LAID = DAMAGE_APPROVAL.setup.regions[0];
const RELAID = { ...DAMAGE_APPROVAL.setup, regions: [{ ...LAID, plies: LAID.plies.map((p: object) => ({ ...p, material: "as4-8552" })) }] };
const LAY_AGAIN = { ...DAMAGE_PLAN.steps[0], line: "Lay up W1 with AS4 / 8552 [45/-45/0/90]2s", quote: "AS4/8552 [45/-45/0/90]2s" };
const relaid = (solves: boolean) => {
  const steps = [LAY_AGAIN, ...(solves ? [{ ...DAMAGE_PLAN.steps[3], n: 2 }, { ...planner("part-plan-proposed").steps[4], n: 3 }] : [])];
  const plan = { ...DAMAGE_PLAN, id: "5d1f2c3a-7777-4888-9999-000000000003", ask: `Lay up W1 with AS4/8552 [45/-45/0/90]2s${solves ? " and solve it" : ""}`, steps, done: [] };
  return { plan, approval: { ...DAMAGE_APPROVAL, setup: RELAID, plan: { ...plan, state: solves ? "running" : "done", approved_at: DAMAGE_APPROVAL.plan.approved_at,
    steps: steps.map((s) => ({ ...s, state: s.tool === "solve" ? "planned" : "done" })) } } };
};
const DAMAGED_KN = kN(DAMAGE_STATES[1].carries.factor);
const REFUSED = "The patch does not fit on the wall.";
/** The damage worked, then a second plan approved. `refused`: the run that a change of the plies starts by itself (amendment 8) is refused, so the change stays unsolved. */
async function damagedThen(page: Page, next: { plan: { ask: string }; approval: Record<string, unknown>; refused?: boolean }, last?: { plan: unknown; approval: Record<string, unknown> }, keep?: (page: Page) => Promise<unknown>) {
  const asked = await api(page, DAMAGED_PANEL, [DAMAGE_PLAN, next.plan, ...(last ? [last.plan] : [])], [DAMAGE_APPROVAL, next.approval, ...(last ? [last.approval] : [])],
    PANEL.polls, undefined, undefined, { polls: DAMAGE.polls, fields: DAMAGE.fields });
  if (keep) await keep(page);
  await drop(page, "panel.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, DAMAGE_PLAN.ask);
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-damage-answer")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("card-verdict")).toContainText(DAMAGED_KN);
  if (next.refused) await page.route("**/v1/part-damages", (route) => route.fulfill({ status: 422, contentType: "application/json", body: JSON.stringify({ detail: { state: "refused", problem: REFUSED, check: null } }) }));
  await say(page, next.plan.ask);
  if (next.refused) await expect(page.getByTestId("part-damage-again")).toBeVisible();
  await expect(page.getByTestId("plan-approve")).toBeInViewport(); // the plan that has just come is on the screen under its message, with no scrolling
  await page.getByTestId("plan-approve").click();
  await expect.poll(() => asked.approvals.length).toBe(2);
  if (next.refused) { await expect(page.getByTestId("part-damage-refused")).toContainText(REFUSED); await page.unroute("**/v1/part-damages"); }
  return asked;
}

test("a damaged part whose layup changed shows none of the old loads as its own: the card, the model, the tree and the details wait for a new solve, and the old answer says it is old (ADR-0237 amendment 1)", async ({ page }) => {
  const next = { ...relaid(false), refused: true };
  const again = { plan: { ...DAMAGE_PLAN, id: "5d1f2c3a-7777-4888-9999-000000000004", ask: "Work the damage again" }, approval: { ...DAMAGE_APPROVAL, setup: RELAID } };
  const asked = await damagedThen(page, next, again);
  if (process.env.PART_SHOTS) await page.screenshot({ path: `${process.env.PART_SHOTS}/damage-layup-changed.png` });
  await expect(page.getByTestId("part-damage-stands")).toHaveText("Not solved since the change of material. The loads of the damaged part were worked before it, so they are not shown here. Ask to work the damage again.");
  await expect(page.getByTestId("part-stage")).not.toContainText(DAMAGED_KN);
  await expect(page.getByTestId("part-card-answer")).not.toContainText(DAMAGED_KN);
  await expect(page.getByTestId("part-damage-views")).toHaveCount(0);
  await expect(page.getByTestId("part-damage-section")).toHaveCount(0);
  await expect(page.getByTestId("part-damage-note")).toContainText("Not solved since the change of material.");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-place", "W1 100,40,0 24"); // the damage itself is still the part's
  await expect(page.getByTestId("part-tree-damage")).toContainText("24 mm across, 4 plies deep");
  await expect(page.getByTestId("part-tree-damage")).not.toContainText("Step patch");
  await expect(page.getByTestId("cv-badge")).toHaveText("Ready to solve");
  await expect(page.getByTestId("project-status")).toContainText("Not solved since the change of material.");
  await expect(page.getByTestId("part-damage-answer").getByTestId("part-damage-old")).toHaveText("Worked before the change of material: these are not the loads of the part as it is now.");
  // the list of changes and the report say the change is not solved, and the report keeps the setup its run was started on (amendment 4)
  await page.getByTestId("details-toggle").first().click();
  await expect(page.getByTestId("part-changes-waiting")).toHaveText("Changed since the last run and not solved: material. No load here includes it.");
  await page.getByTestId("part-changes").getByTestId("part-report-open").click();
  await expect(page.getByTestId("part-report-stands")).toHaveText("Changed since the last run and not solved: material. No load here includes it.");
  expect(await page.getByTestId("part-report").evaluate((paper) => Boolean(paper.querySelector("[data-testid=part-report-stands]")!.compareDocumentPosition(paper.querySelector("section")!) & 4))).toBe(true); // before every number
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("part-report")).toHaveCount(0);
  // worked again, the answer is the part's again, and the first one still says it is old
  await say(page, again.plan.ask);
  expect(asked.plans[2].damaged).toEqual(DAMAGE_PLAN.steps[4].damage);
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("card-verdict")).toContainText(DAMAGED_KN, { timeout: 30_000 });
  await expect(page.getByTestId("part-damage-stands")).toHaveCount(0);
  await expect(page.getByTestId("part-damage-views")).toBeVisible();
});

test("a new material works the damaged part again by itself, once, as the plan said before it was approved (ADR-0237 amendment 8)", async ({ page }) => {
  const asked = await damagedThen(page, relaid(false), undefined, keeping);
  await expect.poll(() => asked.damages.length).toBe(2);
  expect(asked.damages[1]).toEqual({ ...asked.damages[0], setup: RELAID }); // the same damage and patch on the new plies, no value added
  await expect(page.getByTestId("part-damage-stands")).toHaveCount(0);
  await expect(page.getByTestId("card-verdict")).toContainText(DAMAGED_KN, { timeout: 30_000 });
  await expect(page.getByTestId("part-damage-answer")).toHaveCount(2);
  await expect(page.getByTestId("part-damage-again")).toHaveCount(0);
  await page.waitForTimeout(1500);
  expect(asked.damages).toHaveLength(2);
  // opened again, the first run's answer says over its loads that a later one follows, and the last one's does not
  await page.reload();
  await expect(page.getByTestId("card-verdict")).toContainText(DAMAGED_KN, { timeout: 30_000 });
  const said = page.getByTestId("chat-kept").filter({ hasText: "The damage takes no load from the part" });
  await expect(said).toHaveCount(2);
  await expect(said.first().getByTestId("chat-kept-note")).toHaveText("An earlier run. The loads of the last one are further down.");
  await expect(said.last().getByTestId("chat-kept-note")).toHaveCount(0);
});

test("a reload brings back the damage, the patch and their answer, and a sentence then changes them (ADR-0237 amendment 2)", async ({ page }) => {
  const wider = { ...DAMAGE_PLAN.steps[4], damage: { ...DAMAGE_PLAN.steps[4].damage, damage: { ...DAMAGE_PLAN.steps[4].damage.damage, diameter_mm: 30 } } };
  const again = { ...DAMAGE_PLAN, id: "5d1f2c3a-7777-4888-9999-000000000005", ask: "The damage is 30 mm across", steps: DAMAGE_PLAN.steps.map((s: object, i: number) => (i === 4 ? wider : s)) };
  const asked = await api(page, DAMAGED_PANEL, [DAMAGE_PLAN, again], [DAMAGE_APPROVAL], PANEL.polls, undefined, undefined, { polls: DAMAGE.polls, fields: DAMAGE.fields });
  const kept = await keeping(page);
  await drop(page, "panel.step");
  await expect(page.getByTestId("part-forget")).toBeVisible();
  const id = new URL(page.url()).searchParams.get("project")!;
  await say(page, DAMAGE_PLAN.ask);
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("card-verdict")).toContainText(DAMAGED_KN, { timeout: 30_000 });
  const model = () => (kept.projects.get(id)!.content as { model: { damage: { asked: unknown; run: { job: string; setup: unknown } | null } | null } }).model;
  await expect.poll(() => model().damage?.run?.job).toBe(String(DAMAGE.polls[0].job_id));
  expect(model().damage!.asked).toEqual(DAMAGE_PLAN.steps[4].damage);
  const shows = async () => ({ card: await page.getByTestId("part-card-answer").innerText(), verdict: await page.getByTestId("card-verdict").innerText(), tree: await page.getByTestId("part-tree-damage").innerText(), badge: await page.getByTestId("cv-badge").innerText() });
  await expect(page.getByTestId("cv-badge")).toHaveText("Solved");
  const before = await shows();
  await page.reload();
  await expect(page.getByTestId("card-verdict")).toContainText(DAMAGED_KN, { timeout: 30_000 });
  expect(await shows()).toEqual(before);
  // the list of changes (amendment 3) holds the run after the reload, its loads read from the run again and kept nowhere
  await page.getByTestId("details-toggle").click();
  const change = page.getByTestId("part-change");
  await expect(change).toHaveCount(1);
  await expect(change).toContainText(DAMAGE_PLAN.ask);
  await expect(change.locator("[data-row='damaged']")).toHaveText(`Damaged${DAMAGED_KN}`);
  const listed = (kept.projects.get(id)!.content as { model: { damage_runs: Record<string, unknown>[] } }).model.damage_runs;
  expect(listed.map((r) => Object.keys(r).sort())).toEqual([["ask", "asked", "at", "inches", "job", "n", "reference", "setup", "sizes"]]);
  expect(before.tree).toContain("Step patch");
  await expect(page.getByTestId("part-damage-views")).toBeVisible();
  await expect(page.getByTestId("part-damage-stands")).toHaveCount(0);
  expect(asked.damages).toHaveLength(1); // read again, not worked again
  // the report (amendment 4): the run's own loads, each under the run they are read from, and what was assumed
  await page.getByTestId("part-changes").getByTestId("part-report-open").click();
  const report = page.getByTestId("part-report");
  await expect(report).toHaveAttribute("data-run", "1");
  // this recorded answer was worked before the mesh at a step's end was corrected: said before every number, and by its run in the list (amendment 7)
  await expect(page.getByTestId("part-report-high")).toContainText("The loads with the patch can read far too high");
  expect(await report.evaluate((paper) => Boolean(paper.querySelector("[data-testid=part-report-high]")!.compareDocumentPosition(paper.querySelector("section")!) & 4))).toBe(true);
  await expect(page.getByTestId("part-change-high")).toHaveCount(1);
  await expect(report.locator("[data-testid=part-report-columns] [data-row='damaged'] td[data-run='1']")).toHaveText(DAMAGED_KN);
  for (const line of DAMAGE.polls.at(-1)!.result.basis as string[]) await expect(report.locator("[data-group='basis']")).toContainText(line);
  await expect(report.locator("[data-section='record']")).toContainText(String(DAMAGE.polls[0].job_id));
  await expect(page.getByTestId("part-report-stands")).toHaveCount(0);
  if (process.env.PART_SHOTS) await page.screenshot({ path: `${process.env.PART_SHOTS}/damage-report.png` });
  await page.getByTestId("part-report-back").click();
  await say(page, again.ask);
  await expect.poll(() => asked.plans.length).toBe(2);
  expect(asked.plans[1].damaged).toEqual(DAMAGE_PLAN.steps[4].damage);
  await expect(page.getByTestId("part-damage-waits")).toContainText("not solved yet"); // the card asks for no layup, support or load that is set (amendment 8)
  await expect(page.getByTestId("part-card-answer")).not.toContainText("Tell the assistant what to do with it");
  // a run that fails stands in the list and the report with its reason and no load
  const lost = { ...DAMAGE.polls[0], job_id: "00000000-0000-4000-8000-00000000dead" };
  await page.route("**/v1/part-damages", (route) => route.fulfill({ status: 202, contentType: "application/json", body: JSON.stringify(lost) }));
  await page.route(`**/v1/part-damages/${lost.job_id}`, (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...lost, state: "failed", result: null, problem: "The patch does not fit on the wall" }) }));
  await page.getByTestId("plan-approve").last().click();
  const second = page.locator("[data-testid=part-change][data-n='2']");
  await expect(second).toHaveAttribute("data-state", "unsolved", { timeout: 30_000 });
  await page.getByTestId("details-toggle").click();
  await expect(second).toBeVisible();
  await expect(second).toContainText("Not solved, so it has no loads. The patch does not fit on the wall.");
  await expect(second).not.toContainText("kN");
  await page.getByTestId("part-changes").getByTestId("part-report-open").click();
  await expect(page.getByTestId("part-report-stands")).toContainText("Run 2 was asked for after it and was not solved. The patch does not fit on the wall. No load here includes it.");
  await expect(report.locator("[data-testid=part-report-columns] td[data-run='2']").filter({ hasText: "kN" })).toHaveCount(0);
});

for (const solves of [false, true]) {
  test(`a reload after ${solves ? "a plain solve of" : "a new material on"} a damaged part still says what the page said before it (ADR-0237 amendment 2)`, async ({ page }) => {
    let kept!: Awaited<ReturnType<typeof keeping>>;
    await damagedThen(page, { ...relaid(solves), refused: !solves }, undefined, async (on) => { kept = await keeping(on); });
    const id = new URL(page.url()).searchParams.get("project")!;
    const said = page.getByTestId("part-damage-stands");
    await expect(said).toBeVisible({ timeout: 30_000 });
    if (solves) await expect(page.getByTestId("card-verdict")).toBeVisible({ timeout: 30_000 });
    const before = await said.innerText();
    await expect.poll(() => { const m = (kept.projects.get(id)!.content as { model: { damage: { run: unknown } | null; solve: unknown } }).model; return [m.damage !== null, m.damage?.run != null, m.solve !== null]; })
      .toEqual([true, !solves, solves]);
    await page.reload();
    await expect(said).toHaveText(before, { timeout: 30_000 });
    await expect(page.getByTestId("part-card-answer")).not.toContainText(DAMAGED_KN);
  });
}

test("a damaged part whose answer cannot be read again after a reload keeps the damage and says so, with no load (ADR-0237 amendment 2)", async ({ page }) => {
  await api(page, DAMAGED_PANEL, [DAMAGE_PLAN], [DAMAGE_APPROVAL], PANEL.polls, undefined, undefined, { polls: DAMAGE.polls, fields: DAMAGE.fields });
  const kept = await keeping(page);
  await drop(page, "panel.step");
  await expect(page.getByTestId("part-forget")).toBeVisible();
  const id = new URL(page.url()).searchParams.get("project")!;
  await say(page, DAMAGE_PLAN.ask);
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("card-verdict")).toContainText(DAMAGED_KN, { timeout: 30_000 });
  await expect.poll(() => (kept.projects.get(id)!.content as { model: { damage: { run: unknown } | null } }).model.damage?.run != null).toBe(true);
  await page.route("**/v1/part-damages/*", (route) => route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "No such run." }) }));
  await page.reload();
  await expect(page.getByTestId("part-tree-damage")).toContainText("24 mm across, 4 plies deep");
  await expect(page.getByTestId("part-damage-note")).toContainText("The damaged part's answer could not be read again. Ask to work the damage again");
  await expect(page.getByTestId("cv-badge")).toHaveText("Ready to solve");
  await expect(page.getByTestId("part-stage")).not.toContainText(DAMAGED_KN);
});

test("a plain solve of a damaged part says the damage is not in it, on the card, in the tree, the details and the chat (ADR-0237 amendment 1)", async ({ page }) => {
  const asked = await damagedThen(page, relaid(true));
  await expect.poll(() => asked.solves.length).toBe(1);
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "used", { timeout: 30_000 });
  if (process.env.PART_SHOTS) await page.screenshot({ path: `${process.env.PART_SHOTS}/damage-plain-solve.png` });
  const words = "The damage is left out of this answer: 24 mm across on W1 (Skin panel). What is shown is the part without it. Ask to work the damage for the load the damaged part carries.";
  await expect(page.getByTestId("part-damage-stands")).toHaveText(words);
  await expect(page.getByTestId("project-status")).toHaveText("Solved without the damage. Ask to work the damage for the load the damaged part carries.");
  await expect(page.getByTestId("part-tree-damage")).toContainText("24 mm across, 4 plies deep");
  await expect(page.getByTestId("part-tree-damage")).toContainText("Not in the answer shown");
  await expect(page.getByTestId("part-damage-without")).toContainText("Without the damage: this run is of the part as undamaged.");
  await page.getByTestId("details-toggle").click();
  await expect(page.getByTestId("part-details").getByTestId("part-damage-left-out")).toHaveText(words);
});

/** Pictures of the part's page beside the wing's at the same window sizes, for a review: taken only when PART_SHOTS names the folder they
 * go to. Each page is shown as an engineer leaves it: the part solved, the wing worked on its example. */
test("a flat panel is offered the plate engine: the server states it as a plate, the plate's own check and run follow, and its results sit in the details", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const approval = planner("part-approve-answered");
  await api(page, PANEL, [planner("part-plan-answered")], approval);
  const values = { form_version: "0.10", input: "plate", test: "plate", length: 200, width: 100, angles: [90, 0, 90, 0], symmetric: "yes" };
  const plate = await plateEngine(page, { state: "plate", values, reasons: [], left_out: ["its probes, the points where the part's solve reads a displacement"],
    problem: null, check: null });
  await drop(page, "skin-panel.stp");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-walls", "1");
  await expect(page.getByTestId("part-plate-offer")).toHaveCount(0); // nothing is held or loaded yet: there is no problem to solve
  await say(page, "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve and tell me which wall has the lowest strength ratio");
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("plan-answer").getByTestId("plan-answer-heading")).toContainText("lowest strength ratio", { timeout: 30_000 });
  await expect(page.getByTestId("part-plate-run")).toHaveText("Solve it as a plate too");
  await page.getByTestId("part-plate-run").click();
  const results = page.getByTestId("part-plate-results");
  await expect(results).toBeVisible();
  await expect(results.getByTestId("job-results")).toHaveAttribute("data-job", /.+/);
  await expect(results.getByTestId("part-plate-left-out")).toContainText("its probes");
  await expect(results.getByText("Loading results…")).toHaveCount(0, { timeout: 30_000 }); // the plate engine's own results view took its place
  await expect(results.getByTestId("job-results").locator("canvas, table").first()).toBeVisible();
  // the plate's answer stays inside its own panel: the part's answer card is still the part's alone
  await expect(page.getByTestId("part-card-answer")).toHaveCount(1);
  await expect(page.getByTestId("part-card-answer").locator("xpath=..")).not.toContainText("Deflection w");
  // the page sent the model and its setup as it holds them, then the server's values unchanged to the plate's own check and run
  expect(plate.plates).toHaveLength(1);
  expect(Object.keys(plate.plates[0]).sort()).toEqual(["part_map", "setup"]);
  expect((plate.checks[0] as { values: unknown }).values).toEqual(values);
  expect(plate.runs[0]).toMatchObject({ values, run_by: "studio", pdf: false });
  await expect(page.getByTestId("part-plate-run")).toHaveText("Solve it as a plate again");
  if (process.env.PART_SHOTS) { await results.scrollIntoViewIfNeeded(); await page.setViewportSize({ width: 1440, height: 1400 }); await page.waitForTimeout(1500); await page.screenshot({ path: `${process.env.PART_SHOTS}/part-plate.png` }); }
  expect(errors).toEqual([]);
});

test("a panel the plate engine does not take is said in the server's sentences and nothing is run", async ({ page }) => {
  const approval = planner("part-approve-answered");
  await api(page, PANEL, [planner("part-plan-answered")], approval);
  const plate = await plateEngine(page, { state: "no plate", values: null, reasons: ["L1 is a force at a point, and a plate's forces are on edges"], left_out: [],
    problem: null, check: null });
  await drop(page, "skin-panel.stp");
  await say(page, "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve and tell me which wall has the lowest strength ratio");
  await page.getByTestId("plan-approve").click();
  await page.getByTestId("part-plate-run").click();
  await expect(page.getByTestId("part-plate-said")).toHaveText("L1 is a force at a point, and a plate's forces are on edges");
  await expect(page.getByTestId("part-plate-results")).toHaveCount(0);
  expect(plate.checks).toEqual([]);
  expect(plate.runs).toEqual([]);
});

/** The joint's hand calculation as the part's page meets it (ADR-0206 amendment 21): the model read as the joint's table or said to
 * be none, and the table worked by the joint's own route, played from the joint page's public fixture. Set after `api`. */
async function jointEngine(page: Page, joint: Record<string, unknown>) {
  const asked = { joints: [] as Record<string, unknown>[], worked: [] as Record<string, unknown>[] };
  await page.route(/\/v1\/(part-joints|joints\/analyze)$/, (route) => {
    const request = route.request();
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (new URL(request.url()).pathname === "/v1/part-joints") { asked.joints.push(request.postDataJSON()); return json({ run_id: null, seconds: 0.1, ...joint }); }
    asked.worked.push(request.postDataJSON());
    return json(JSON.parse(readFileSync("tests/fixtures/joint/example-answer.json", "utf8")));
  });
  return asked;
}

const BOND = [{ id: "J1", is: "bonded", walls: ["W1", "W2"], adhesive: { thickness_mm: 0.15, shear_modulus_mpa: 700, poisson_ratio: 0.35 } }];
const BONDED_ASK = "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve and tell me which wall has the lowest strength ratio";

test("a part whose setup bonds walls is offered the joint's hand calculation: the server states the table, the joint's own route works it, and its sentences sit in the details", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const approval = planner("part-approve-answered");
  approval.setup = { ...approval.setup, connections: BOND }; // the setup as an approved plan leaves it, with a bond stated
  await api(page, PANEL, [planner("part-plan-answered")], approval);
  const values = JSON.parse(readFileSync("tests/fixtures/joint/example-answer.json", "utf8")).joint;
  const joint = await jointEngine(page, { state: "joint", values, reasons: [], left_out: ["the adhesive's Poisson's ratio: the hand calculation works the adhesive in shear alone"],
    problem: null, check: null });
  await drop(page, "skin-panel.stp");
  await expect(page.getByTestId("part-joint-offer")).toHaveCount(0); // no bond is stated yet
  await say(page, BONDED_ASK);
  await page.getByTestId("plan-approve").click();
  await expect(page.getByTestId("part-joint-work")).toHaveText("Work the bond by hand too", { timeout: 30_000 });
  await expect(page.getByTestId("part-tree-connections").locator("[data-connection='J1']")).toContainText("W2 on W1"); // the bond is a row of the tree
  await page.getByTestId("part-joint-work").click();
  const worked = page.getByTestId("part-joint-worked");
  await expect(worked).toBeVisible();
  await expect(worked.getByTestId("part-joint-headline")).toContainText("its elastic limit is");
  await expect(worked.getByTestId("part-joint-factor")).toContainText("No factor of safety is applied.");
  await expect(worked.getByTestId("part-joint-factor")).toContainText("No other lowering of a strength or raising of a load is counted.");
  await expect(worked.getByTestId("part-joint-line")).toHaveCount(1);
  await expect(worked.getByTestId("part-joint-left-out")).toContainText("Poisson's ratio");
  // the page sent the model and its setup as it holds them, then the server's table unchanged to the joint's own route
  expect(joint.joints).toHaveLength(1);
  expect(Object.keys(joint.joints[0]).sort()).toEqual(["part_map", "setup"]);
  expect((joint.joints[0].setup as { connections: unknown }).connections).toEqual(BOND);
  expect(joint.worked).toEqual([{ joint: values }]);
  await expect(page.getByTestId("part-joint-work")).toHaveText("Work the bond by hand again");
  if (process.env.PART_SHOTS) { await worked.scrollIntoViewIfNeeded(); await page.screenshot({ path: `${process.env.PART_SHOTS}/part-joint.png` }); }
  expect(errors).toEqual([]);
});

test("bonded walls that are no joint worked by hand are said in the server's sentences and nothing is worked", async ({ page }) => {
  const approval = planner("part-approve-answered");
  approval.setup = { ...approval.setup, connections: BOND };
  await api(page, PANEL, [planner("part-plan-answered")], approval);
  const joint = await jointEngine(page, { state: "no joint", values: null, reasons: ["W1 and W2 are not of one width across the load, and a joint worked by hand is per unit width"],
    left_out: [], problem: null, check: null });
  await drop(page, "skin-panel.stp");
  await say(page, BONDED_ASK);
  await page.getByTestId("plan-approve").click();
  await page.getByTestId("part-joint-work").click();
  await expect(page.getByTestId("part-joint-said")).toHaveText("W1 and W2 are not of one width across the load, and a joint worked by hand is per unit width");
  await expect(page.getByTestId("part-joint-worked")).toHaveCount(0);
  expect(joint.worked).toEqual([]);
});

// the library's angle solved once, and the values by element its job kept beside the answer (ADR-0223): written together by
// scripts/make-part-page-fixtures.py --field from a running API, so the colours and the card come from the same solve
const ANGLE = recorded("angle-field");

/** A kept model whose last solve ended done (ADR-0206 amendment 6), opened from its address: its file read again, its solve read
 * again, and the solve's values by element when `field` is kept. */
async function keptSolve(page: Page, part: Recorded) {
  const done = part.polls.at(-1)!;
  const asked = await api(page, part, [], {}, [done, done]); // read once and done, as a kept solve is
  const kept = await keeping(page);
  const id = "0b6f6c0e-6a43-4d3e-9a52-8d2f5b1c7e10";
  const file = { file_base64: FILE.toString("base64"), name: "angle.step" };
  kept.files.set(id, file);
  kept.projects.set(id, { id, kind: "model", name: "angle.step", form_version: null, units: null, designation: null, last_check_run_id: null,
    created_at: "2026-12-11T04:00:00Z", updated_at: "2026-12-11T04:00:00Z", jobs: [],
    content: { model: { schema: "anisotropy.model.v1", part_map: part.read.map, setup: part.setup, sources: {}, solve: { job: String(done.job_id), setup: part.setup },
      file: { name: file.name, bytes: FILE.length, sha256: "0".repeat(64) } } } });
  await page.goto(`/workspace/part?project=${id}`);
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  return asked;
}

test("a solve's values by element colour the part in twelve bands, its legend topped by the card's own number; Display shows each the field holds and a probe reads an element (ADR-0223)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await keptSolve(page, ANGLE);
  const model = page.getByTestId("part-model");
  const result = ANGLE.polls.at(-1)!.result as PartResult;
  await expect(model).toHaveAttribute("data-field", "used");
  await expect(model).toHaveAttribute("data-elements", String(result.mesh.elements));
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "field");
  await expect(page.getByTestId("part-legend")).toContainText(`${result.mesh.elements.toLocaleString("en-US")} elements`);
  await expect(page.getByTestId("part-field-left-out")).toHaveCount(0);

  // strength used: the top of the bands is 100 over the lowest ratio the card prints, where the card says it fails first
  const ratio = (await page.getByTestId("part-answer-lowest").locator("dd").textContent())!.split(" ")[0];
  const lowest = Math.min(...result.walls.map((w) => w.lowest_strength_ratio ?? Infinity));
  await expect(page.getByTestId("part-field-top")).toHaveText(Number((100 / lowest).toPrecision(4)).toString());
  await expect(page.getByTestId("part-field-top-note")).toHaveText(`Top: 100 / ${ratio}, the lowest strength ratio`);
  await expect(page.getByTestId("part-field-legend").locator(".part-field-legend-v span")).toHaveCount(13);
  await expect(page.getByTestId("part-spot")).toContainText(`ratio ${ratio}`);
  await drawnAsLegend(page, model, page.getByTestId("part-field-legend"), 60);

  // a probe: the element under the pointer, its wall and its values, pointed at where the part fails first (its mark's place on the view)
  const frame = (await model.boundingBox())!;
  const mark = await page.locator(".part-model .ml-dot[data-tone=peak]").first().evaluate((el) => [Number(el.getAttribute("cx")), Number(el.getAttribute("cy"))]);
  await page.mouse.move(frame.x + mark[0] - 3, frame.y + mark[1] + 3);
  await page.mouse.move(frame.x + mark[0] - 2, frame.y + mark[1] + 2);
  await expect(page.getByTestId("part-field-probe")).toContainText(/^Element \d+ · W\d/);
  await expect(page.getByTestId("part-field-probe")).toContainText("Strength used");

  // displacement: the top is the card's largest, marked where the card says
  await page.getByTestId("part-field-display").click();
  await expect(page.getByRole("menuitemradio")).toHaveText(["Strength used", "Displacement", "Mesh"]);
  await page.getByRole("menuitemradio", { name: "Displacement" }).click();
  await expect(model).toHaveAttribute("data-field", "displacement");
  const largest = (await page.getByTestId("part-answer-displacement").locator("dd").textContent())!.split(" mm")[0];
  await expect(page.getByTestId("part-field-top")).toHaveText(largest);
  await expect(page.getByTestId("part-field-mark")).toHaveText(`Largest displacement ${largest} mm`);
  await expect(page.getByTestId("part-spot")).toHaveCount(0); // where it fails first belongs to the strength

  // the plain mesh: no bands, no legend; and the edges can be put away
  await page.getByTestId("part-field-display").click();
  await page.getByRole("menuitemradio", { name: "Mesh", exact: true }).click();
  await expect(model).toHaveAttribute("data-field", "plain");
  await expect(page.getByTestId("part-field-legend")).toHaveCount(0);
  await page.getByTestId("part-menu-layers").click();
  await expect(page.getByTestId("part-field-edges")).toHaveAttribute("aria-checked", "true");
  await page.getByTestId("part-field-edges").click();
  await expect(page.getByTestId("part-field-edges")).toHaveAttribute("aria-checked", "false");
  expect(errors).toEqual([]);
});

test("a solve that kept no values by element is drawn as before, each wall in its strength used, and nothing is said of it", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await keptSolve(page, { ...ANGLE, field: undefined });
  await expect(page.getByTestId("part-legend")).toHaveAttribute("data-shows", "used");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-field", "");
  await expect(page.getByTestId("part-field-display")).toHaveCount(0);
  expect(errors).toEqual([]);
});

const SHOTS = process.env.PART_SHOTS;
const SIZES = [{ width: 1440, height: 900 }, { width: 1568, height: 717 }, { width: 390, height: 844 }];

async function solvedPart(page: Page) {
  await api(page, WING, [planner("part-plan-proposed")], planner("part-approve"));
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
}

async function workedWing(page: Page) {
  const answer = readFileSync("tests/fixtures/wing/example-answer.json", "utf8");
  await page.route(/\/v1\/.*/, (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/v1/wake") return route.fulfill({ status: 202, contentType: "application/json", body: JSON.stringify({ waking: false }) });
    if (path === "/v1/wings/analyze") return route.fulfill({ status: 200, contentType: "application/json", body: answer });
    return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "not in this scenario" }) });
  });
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  await expect(page.getByTestId("wing-model")).toHaveAttribute("data-drawn", "true");
}

/** Where the shell's panels sit and how their words are set, written beside each picture so two pages can be compared by the numbers. */
async function measure(page: Page, path: string) {
  const seen = await page.evaluate(() => {
    const at = (selector: string) => {
      const el = document.querySelector<HTMLElement>(selector);
      if (!el || !el.offsetParent) return null;
      const box = el.getBoundingClientRect();
      const style = getComputedStyle(el);
      return { x: Math.round(box.x), y: Math.round(box.y), width: Math.round(box.width), height: Math.round(box.height),
        font: `${style.fontSize} ${style.fontWeight} ${style.lineHeight}`, color: style.color, background: style.backgroundColor };
    };
    const places: Record<string, string> = { tree: "#ws-rail", stage: "[data-testid=ws-stage]", card: "[data-testid=ws-card]",
      chat: "[data-testid=ws-assistant]", tabs: ".cv-sheet-tabs", title: ".cv-title > *", kind: "[data-testid=cv-kind]", verdict: "[data-testid=card-verdict]",
      legend: ".cv-view .cv-legend", legendTitle: ".cv-view .cv-legend-title", answer: ".cv-answer", heading: ".cv-chat .wing-assistant > h3",
      composer: ".cv-chat .chat-studio-composer", treeRow: "#ws-rail .ws-tree-values > div", treeHeading: "#ws-rail .ws-panel-title", treeBody: "#ws-rail .ws-panel-body" };
    return Object.fromEntries(Object.entries(places).map(([name, selector]) => [name, at(selector)]));
  });
  writeFileSync(path, `${JSON.stringify(seen, null, 1)}\n`);
}

for (const size of SIZES) {
  test.describe(`pictured at ${size.width}x${size.height}`, () => {
    test.skip(!SHOTS, "set PART_SHOTS to the folder the pictures go to");
    test.use({ viewport: size, deviceScaleFactor: 1 });
    const phone = size.width < 700;
    const at = `${size.width}x${size.height}`;
    const settle = (page: Page) => page.waitForTimeout(600); // the camera's framing and the panels' fades

    test(`the part's page, read and solved, at ${at}`, async ({ page }) => {
      await solvedPart(page);
      await settle(page);
      await page.screenshot({ path: `${SHOTS}/part-read-${at}.png` });
      if (phone) await page.getByTestId("sheet-chat").click();
      await say(page, "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its outer side and run the static check");
      await page.getByTestId("plan-approve").click();
      await expect(page.getByTestId("plan-heading")).toHaveText("Plan done · 5 of 5 steps", { timeout: 30_000 });
      await settle(page);
      await page.screenshot({ path: `${SHOTS}/part-solved-${at}.png` }); // on a phone the shell turns to the results as they arrive
      await measure(page, `${SHOTS}/part-solved-${at}.json`);
      if (phone) {
        await page.getByTestId("sheet-chat").click();
        await settle(page);
        await page.screenshot({ path: `${SHOTS}/part-solved-chat-${at}.png` });
      }
    });

    test(`the part's layup designed, its answer and its tables, at ${at}`, async ({ page }) => {
      test.skip(phone, "the design is planned in the chat, which a phone opens as a sheet: pictured on the wide sizes");
      await designed(page, [DESIGN_RUNNING[0], DESIGN_DONE]);
      await expect(page.getByTestId("part-design-answer")).toBeVisible({ timeout: 20_000 });
      await page.getByTestId("part-design-answer").scrollIntoViewIfNeeded();
      await settle(page);
      await page.screenshot({ path: `${SHOTS}/part-designed-${at}.png` });
      await page.getByTestId("details-toggle").click();
      await settle(page);
      await page.screenshot({ path: `${SHOTS}/part-designed-details-${at}.png` });
    });

    test(`the part's repair, its answer and its ring, then the repair page it opens, at ${at}`, async ({ page }) => {
      test.skip(phone, "the repair is planned in the chat, which a phone opens as a sheet: pictured on the wide sizes");
      await repaired(page, { polls: [REPAIR_RUNNING[0], REPAIR_DONE], analyze: REPAIR_ANALYZE });
      await expect(page.getByTestId("part-repair-answer")).toBeVisible({ timeout: 20_000 });
      await page.getByTestId("part-repair-answer").scrollIntoViewIfNeeded();
      await settle(page);
      await page.screenshot({ path: `${SHOTS}/part-repaired-${at}.png` });
      await page.getByTestId("details-toggle").click();
      await settle(page);
      await page.screenshot({ path: `${SHOTS}/part-repaired-details-${at}.png` });
      await page.getByTestId("details-close").click();
      await page.getByTestId("part-repair-open").click();
      await expect(page).toHaveURL(/\/workspace\/repair\/?\?c=/);
      await expect(page.getByTestId("card-verdict")).toBeVisible();
      await settle(page);
      await page.screenshot({ path: `${SHOTS}/part-repair-opened-${at}.png` });
    });

    test(`the rib's size study, its answer and its overview, at ${at}`, async ({ page }) => {
      await studiedRib(page);
      await expect(page.getByTestId("part-study")).toBeVisible();
      await settle(page);
      await page.screenshot({ path: `${SHOTS}/part-study-${at}.png` }); // on a wide screen the study's overview is open under the model
      await measure(page, `${SHOTS}/part-study-${at}.json`);
      if (phone) await page.getByTestId("sheet-card").click();
      await page.getByTestId("details-toggle").click(); // closes it on a wide screen, opens it on a phone
      await settle(page);
      await page.screenshot({ path: `${SHOTS}/part-study-toggled-${at}.png` });
    });

    test(`the wing's page, worked, at ${at}`, async ({ page }) => {
      await workedWing(page);
      await settle(page);
      await page.screenshot({ path: `${SHOTS}/wing-${at}.png` });
      await measure(page, `${SHOTS}/wing-${at}.json`);
      if (phone) {
        await page.getByTestId("sheet-chat").click();
        await settle(page);
        await page.screenshot({ path: `${SHOTS}/wing-chat-${at}.png` });
      }
    });
  });
}

test("the example part is fetched from the site's own files and read as a dropped file is, and the chat writes an example request on a tap (ADR-0172 amendment 4)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const asked = await api(page, PANEL, [planner("part-plan-proposed")], planner("part-approve"));
  await page.goto("/workspace/part");
  await page.getByTestId("part-example").click();
  await expect(page.getByTestId("part-read")).toBeVisible();
  expect(asked.maps).toHaveLength(1); // the service read it: the page knows nothing of the example ahead
  await expect(page.getByTestId("part-rail-caption")).toHaveText(EXAMPLE_PART.name);
  // the file sent is the site's own, a STEP file whole
  const sent = readFileSync("public/examples/c-channel.step", "utf8");
  expect(sent.startsWith("ISO-10303-21;")).toBe(true);
  expect(JSON.stringify(asked.maps[0])).toContain(Buffer.from(sent).toString("base64").slice(0, 64));
  await page.getByTestId("part-example-request").click();
  await expect(page.getByLabel("Message the part assistant", { exact: true })).toHaveValue(EXAMPLE_PART.request);
  expect(errors).toEqual([]);
});

test("a part's sentence is worked as a stage on the map and the setup the page holds, approved once, solved, and closed on the setup the plan left (ADR-0191 amendment 11)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  // the request as the API answered it (tests/fixtures/orchestrator/part-request.json, written by api/tests/test_orchestrator.py), its
  // stage carrying the planner's own plan and approval of the same sentence
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-request.json", "utf8"));
  const proposed = planner("part-plan-proposed"), approval = planner("part-approve");
  const at = (state: string, stage: string, plan: unknown) => ({ ...contract.planned, state, stages: [{ ...contract.planned.stages[0], state: stage, plan }] });
  const asked = await api(page, WING, [proposed], approval);
  const sent = { requested: [] as Record<string, unknown>[], advanced: [] as Record<string, unknown>[] };
  const job = String(WING.polls[0].job_id);
  const solved = () => asked.steps.some((s) => s.n === 5 && s.body.state === "done");
  await page.route(/\/v1\/(workspace\/assistant|part-requests.*)$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
    if (path === "/v1/part-requests") { sent.requested.push(request.postDataJSON()); return json(contract.staged); }
    sent.advanced.push(request.postDataJSON());
    if (!asked.approvals.length) return json(at("waiting", "waiting", proposed));
    const plan = { ...approval.plan, state: solved() ? "done" : "running", steps: approval.plan.steps.map((s: { n: number }) => (s.n === 5 && solved() ? { ...s, state: "done" } : s)) };
    return json(solved() ? at("done", "done", plan) : at("waiting", "waiting", plan));
  });
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, contract.staged.ask);

  // the sentence is listed as stages with the map and the setup the page holds, and its stage planned on them; no plan is asked beside it
  const empty = { schema: "anisotropy.part-setup.v1", regions: [], supports: [], loads: [] };
  const card = page.getByTestId("stage-card");
  await expect(card).toHaveAttribute("data-state", "waiting", { timeout: 15_000 });
  expect(sent.requested).toEqual([{ ask: contract.staged.ask, part_map: WING.read.map, setup: empty }]);
  expect(sent.advanced).toEqual([{ part_map: WING.read.map, setup: empty }]);
  expect(asked.plans).toEqual([]);
  await expect(card.getByTestId("stage-heading")).toHaveText("One stage");
  await expect(card.getByTestId("stage-agent")).toHaveText(["Layup", "FEA"]);
  const plan = card.getByTestId("plan-card");
  await expect(plan).toHaveAttribute("data-in-stage", "true");
  await expect(plan.getByTestId("plan-step-under")).toHaveText(["Layup", "FEA", "FEA", "Solver", "FEA"]);
  await expect(plan.getByTestId("plan-approve")).toHaveText("Approve");
  await expect(plan.getByTestId("plan-edit")).toHaveText("Change");
  await card.scrollIntoViewIfNeeded();
  await card.screenshot({ path: `${process.env.PLANNER_SHOTS ?? ".local/website/screenshots"}/stage-card-part-waiting.png`, style: ".chat-studio-composer { visibility: hidden !important; }" });

  // approved once: the server makes the changes and checks the setup, the page solves and reports, and the stage is closed with the
  // setup the plan left
  await plan.getByTestId("plan-approve").click();
  await expect.poll(() => asked.solves.length).toBe(1);
  expect(asked.approvals).toEqual([{ part_map: WING.read.map, setup: empty, base: proposed.base }]);
  await expect(card).toHaveAttribute("data-state", "done", { timeout: 40_000 });
  await expect.poll(() => asked.steps.map((s) => `${s.n} ${s.body.state} ${s.body.job}`)).toEqual([`5 running ${job}`, `5 done ${job}`]);
  expect(sent.advanced.at(-1)).toEqual({ part_map: WING.read.map, setup: approval.setup });
  await expect(card.getByTestId("stage-heading")).toHaveText("Done");
  await expect(card.locator("li[data-stage='1']")).toHaveAttribute("data-mark", "done");
  await expect(card.locator("li[data-step='5']")).toContainText("Solved: lowest strength ratio 16.9 on W2");
  await expect(page.getByTestId("card-verdict")).toHaveText("No ply fails. Lowest strength ratio 16.9, on W2 (Lower skin). The loads push 7 walls, and whether the part buckles was not checked.");
  await expect(page.locator("body")).not.toContainText("CalculiX");
  expect(errors).toEqual([]);
});

// ------------------------------------------------------------------------------------------- a result held against a stated value (ADR-0221)

/** The requests of a Verification agent's stage as the API answers them (tests/fixtures/orchestrator/part-verification*.json, written
 * by api/tests/test_verification_stage.py on made-up parts): the sentence listed, then each call in turn answered by `next`. */
async function verifying(page: Page, staged: unknown, next: (path: string, body: Record<string, unknown>) => unknown) {
  const sent: { path: string; body: Record<string, unknown> }[] = [];
  await page.route(/\/v1\/(workspace\/assistant|part-requests.*)$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/workspace/assistant") return json({ proposes: true, provider: "anthropic", model: "claude-stand-in", stages: true });
    if (path === "/v1/part-requests") return json(staged);
    const body = request.postDataJSON() as Record<string, unknown>;
    sent.push({ path: path.replace(/^\/v1\/part-requests\/[^/]+/, ""), body });
    return json(next(path.replace(/^\/v1\/part-requests\/[^/]+/, ""), body));
  });
  return sent;
}

test("a value stated from a test is held against the result: the pass rule is confirmed first, a round's step is approved like any plan, and cannot match is said plainly (ADR-0221 amendment 1)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-verification.json", "utf8"));
  const empty = { schema: "anisotropy.part-setup.v1", regions: [], supports: [], loads: [] };
  const study = contract.fix.stages[0].plan;
  const approval = { ...contract.approved, setup: empty };
  const asked = await api(page, WING, [], approval);
  const solved = () => asked.steps.some((s) => s.n === 2 && s.body.state === "done");
  const running = { ...contract.fix, stages: [{ ...contract.fix.stages[0], plan: contract.approved.plan }] };
  const sent = await verifying(page, contract.staged, (path) => (path === "/stages/1/round" ? contract.fix
    : !asked.approvals.length ? contract.proposed : solved() ? contract.ended : running));
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, contract.staged.ask);

  // the rule is stated in lines and waits: nothing is compared, and no plan is asked for
  const card = page.getByTestId("stage-card");
  await expect(card).toHaveAttribute("data-state", "waiting", { timeout: 15_000 });
  await expect(card.getByTestId("stage-agent")).toHaveText(["Verification"]);
  await expect(card.getByTestId("stage-aside")).toHaveText("Nothing is compared until you confirm");
  await expect(card.getByTestId("verification-rule").locator("li")).toHaveText(contract.proposed.stages[0].verification.rule.lines);
  await expect(card.getByTestId("verification-round")).toHaveCount(0);
  await expect(card.getByTestId("plan-card")).toHaveCount(0);
  expect(sent).toEqual([{ path: "/advance", body: { part_map: WING.read.map, setup: empty } }]);
  await card.scrollIntoViewIfNeeded();
  await card.screenshot({ path: `${process.env.PLANNER_SHOTS ?? ".local/website/screenshots"}/stage-card-verification-rule.png`, style: ".chat-studio-composer { visibility: hidden !important; }" });

  // confirmed: the first round is worked by the server, and the one step it offers is a plan that waits for its own approval
  await card.getByTestId("verification-confirm").click();
  await expect(card.getByTestId("verification-round")).toHaveText("Round 1 of 3");
  await expect(card.getByTestId("verification-verdict")).toHaveText("Not matched yet: the line does not hold.");
  expect(sent.at(-1)).toEqual({ path: "/stages/1/round", body: { part_map: WING.read.map, setup: empty } });
  const plan = card.getByTestId("plan-card");
  await expect(plan).toHaveAttribute("data-in-stage", "true");
  await expect(plan.getByTestId("plan-approve")).toBeVisible();
  await expect(card.getByTestId("verification-step")).toHaveText("One step, on your approval: Solve the part on three meshes, each finer, to see whether this value has settled.");
  await expect(card.getByTestId("verification-without")).toBeVisible();
  await expect(card.getByTestId("stage-aside")).toHaveText("Nothing changes until you approve");
  await page.waitForTimeout(1500);
  expect(asked.approvals).toEqual([]); // never approved by the page itself
  await card.scrollIntoViewIfNeeded();
  await card.screenshot({ path: `${process.env.PLANNER_SHOTS ?? ".local/website/screenshots"}/stage-card-verification-step.png`, style: ".chat-studio-composer { visibility: hidden !important; }" });

  // approved: the page carries the study as a solve and reports it; the round after reads it and ends the stage with its answer
  await plan.getByTestId("plan-approve").click();
  await expect.poll(() => asked.solves.length).toBe(1);
  expect(asked.approvals).toEqual([{ part_map: WING.read.map, setup: empty, base: study.base }]);
  expect(asked.solves[0].mesh_study).toBe(true);
  await expect(card).toHaveAttribute("data-state", "done", { timeout: 40_000 });
  await expect(card.getByTestId("verification-round")).toHaveText("Round 2 of 3");
  await expect(card.getByTestId("verification-verdict")).toContainText("Cannot match: the line does not hold");
  await expect(card.getByTestId("verification-confirm")).toHaveCount(0);
  await expect(card.getByTestId("verification-without")).toHaveCount(0);
  await expect(card.getByTestId("stage-read-only")).toHaveText("Read only: nothing was changed.");
  await expect(card.locator("li[data-stage='1']")).toHaveAttribute("data-mark", "done");
  await card.scrollIntoViewIfNeeded();
  await card.screenshot({ path: `${process.env.PLANNER_SHOTS ?? ".local/website/screenshots"}/stage-card-verification-ended.png`, style: ".chat-studio-composer { visibility: hidden !important; }" });
  expect(errors).toEqual([]);
});

test("a pass rule is changed in the message box before it is confirmed; a round's question is checked further to the round limit, and a step is left out on a tap (ADR-0221 amendment 1)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const contract = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-verification-question.json", "utf8"));
  const stepped = JSON.parse(readFileSync("tests/fixtures/orchestrator/part-verification.json", "utf8"));
  const empty = { schema: "anisotropy.part-setup.v1", regions: [], supports: [], loads: [] };
  const asked = await api(page, WING, [], {});
  const changed = { ...contract.proposed, stages: [{ ...contract.proposed.stages[0], changes: ["the load was 0.5 lbf"] }] };
  let rounds = 0;
  const sent = await verifying(page, contract.staged, (path) => (path === "/stages/1/change" ? changed
    : path === "/stages/1/round" ? [contract.asked, contract.further, contract.ended][rounds++] : contract.proposed));
  await drop(page, "example-wing.step");
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await say(page, contract.staged.ask);
  const card = page.getByTestId("stage-card");
  await expect(card.getByTestId("verification-confirm")).toBeVisible({ timeout: 15_000 });

  // Change: the next message is the engineer's word to the stage, sent with the map and the setup; the rule is stated again
  await card.getByTestId("verification-change").click();
  await expect(card.getByTestId("stage-changing")).toContainText("nothing is compared until you confirm");
  await say(page, "the load was 0.5 lbf");
  await expect(card.getByTestId("stage-changed")).toHaveText("Said by you: “the load was 0.5 lbf”");
  expect(sent.at(-1)).toEqual({ path: "/stages/1/change", body: { part_map: WING.read.map, setup: empty, change: "the load was 0.5 lbf" } });
  expect(asked.plans).toEqual([]);

  // confirmed: round 1 asks one question, in the server's words; checking further works the next round, to the limit
  await card.getByTestId("verification-confirm").click();
  await expect(card.getByTestId("verification-round")).toHaveText("Round 1 of 3");
  await expect(card.getByTestId("verification-further")).toBeVisible();
  await expect(card.getByTestId("verification-question")).toHaveText("Is the target, or a size, a thickness or a load of the model, stated in another unit than you meant?");
  await expect(card.getByTestId("verification-more")).not.toContainText("One question");
  await expect(card.getByTestId("stage-aside")).toHaveText("Waiting for you");
  await card.scrollIntoViewIfNeeded();
  await card.screenshot({ path: `${process.env.PLANNER_SHOTS ?? ".local/website/screenshots"}/stage-card-verification-question.png`, style: ".chat-studio-composer { visibility: hidden !important; }" });
  await card.getByTestId("verification-further").click();
  await expect(card.getByTestId("verification-round")).toHaveText("Round 2 of 3");
  await card.getByTestId("verification-further").click();
  await expect(card).toHaveAttribute("data-state", "done");
  await expect(card.getByTestId("verification-round")).toHaveText("Round 3 of 3");
  await expect(card.getByTestId("verification-verdict")).toHaveText("Not matched after 3 rounds, the most one verification takes.");
  await expect(card.getByTestId("verification-further")).toHaveCount(0);
  expect(sent.filter((s) => s.path === "/stages/1/round").length).toBe(3);

  // a second sentence: the step a round offers is left out on a tap, its plan put away, and the stage ends without it
  let left = 0;
  await page.unroute(/\/v1\/(workspace\/assistant|part-requests.*)$/);
  const again = await verifying(page, stepped.staged, (path) => (path === "/stages/1/round" ? [stepped.fix, stepped.ended][left++] : stepped.proposed));
  await say(page, stepped.staged.ask);
  const second = page.getByTestId("stage-card").last();
  await second.getByTestId("verification-confirm").click();
  await expect(second.getByTestId("plan-approve")).toBeVisible();
  await second.getByTestId("verification-without").click();
  await expect(second).toHaveAttribute("data-state", "done");
  await expect(second.getByTestId("plan-card")).toHaveCount(0);
  await expect(second.getByTestId("verification-verdict")).toContainText("Cannot match");
  expect(again.filter((s) => s.path === "/stages/1/round").length).toBe(2);
  expect(asked.approvals).toEqual([]);
  expect(errors).toEqual([]);
});

// ------------------------------------------------------------------------------------------- a part matched to a library design (ADR-0215)

const MATCH = { design: "lightened-plate", name: "Lightened plate", kind: "plate",
  drawn: { schema: "anisotropy.drawn-part.v2", sizes: { length_mm: 400, width_mm: 150, hole_count: 3 }, moves: [] },
  sizes: [{ name: "length_mm", role: "the plate's length, along y", value: 400, unit: "mm", measured: true },
    { name: "width_mm", role: "the plate's width, across x", value: 150, unit: "mm", measured: true },
    { name: "hole_count", role: "how many lightening holes", value: 3, unit: "count", measured: false }] };

/** The design library as the part's page meets it: the read part held against it, and a design read by its id. Set after `api`. */
async function library(page: Page, match: typeof MATCH | null) {
  const asked = { matches: [] as Record<string, unknown>[], designs: [] as string[] };
  await page.route(/\/v1\/(part-matches|designs\/.*)$/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/part-matches") {
      asked.matches.push(request.postDataJSON());
      return json({ run_id: null, state: match ? "matched" : "none", match, held: 2, problem: null, seconds: 0.4 });
    }
    asked.designs.push(path.slice("/v1/designs/".length));
    return match && path.endsWith(`/${match.design}`) ? json({ id: match.design, name: match.name, sizes: match.sizes.map(({ name, role, unit }) => ({ name, role, unit, value: 1, came_from: "rule" })) })
      : json({ detail: "No such design" }, 404);
  });
  return asked;
}

test("a file that is a library design is proposed as it with its named sizes, dashed; taken, the model names it and a reload shows it again (ADR-0215)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await api(page, PANEL, [planner("part-plan-proposed")], planner("part-approve"));
  const kept = await keeping(page);
  const asked = await library(page, MATCH);
  await drop(page, "plate.step");
  await expect(page.getByTestId("part-forget")).toBeVisible();
  await expect(page).toHaveURL(/[?&]project=/); // the model is kept before it is read back
  const id = new URL(page.url()).searchParams.get("project")!;

  // proposed: the part's map alone was sent, the rows are dashed and say who proposes, and the model names no design yet
  const rows = page.getByTestId("part-tree-design").locator("[data-row]");
  await expect(rows).toHaveCount(4);
  expect(asked.matches).toEqual([{ part_map: PANEL.read.map }]);
  await expect(rows.nth(0)).toHaveText("This part isLightened plate");
  await expect(rows.nth(1)).toHaveText("The plate's length, along y400 mm");
  await expect(rows.nth(3)).toHaveText("How many lightening holes3");
  for (const n of [0, 1, 2, 3]) await expect(rows.nth(n)).toHaveAttribute("data-proposed", "true");
  await expect(page.getByTestId("part-design-offer")).toBeVisible();
  // and said where the engineer talks, with the same two answers
  const said = page.getByTestId("part-read-design");
  await expect(said).toHaveAttribute("data-proposed", "true");
  await expect(said).toContainText("It reads as the library's Lightened plate. 2 of its 3 named sizes are read off your file; the other is proposed as the design has it.");
  await expect(page.getByTestId("part-read-design-take")).toBeVisible();
  expect((kept.projects.get(id)!.content as { model: { design: unknown } }).model.design ?? null).toBeNull();

  // taken: the rows are the model's, a size the file's shape gave is from the file, and the model is saved naming the design
  await page.getByTestId("part-design-take").click();
  await expect(page.getByTestId("part-design-offer")).toHaveCount(0);
  await expect(said).not.toHaveAttribute("data-proposed", "true");
  await expect(said).toContainText("This part is the library's Lightened plate. Name a size and its new value to change it");
  await expect(page.getByTestId("part-read-design-take")).toHaveCount(0);
  await expect(page.locator('[data-size="length_mm"]')).toHaveAttribute("data-source", "file");
  await expect(page.locator('[data-size="hole_count"]')).toHaveAttribute("data-source", "agent");
  await expect.poll(() => (kept.projects.get(id)!.content as { model: { design: unknown } }).model.design)
    .toEqual({ id: "lightened-plate", sizes: { length_mm: 400, width_mm: 150, hole_count: 3 } });
  expect((kept.projects.get(id)!.content as { model: { drawn: unknown } }).model.drawn).toEqual(MATCH.drawn);

  // a reload: the kept model names its design, read again from the library by its id for what each size is; nothing is proposed anew
  await page.reload();
  await expect(page.locator('[data-size="length_mm"]')).toHaveText("The plate's length, along y400 mm");
  await expect(page.getByTestId("part-design-offer")).toHaveCount(0);
  expect(asked.matches).toHaveLength(1);
  expect(asked.designs).toEqual(["lightened-plate"]);
  expect(errors).toEqual([]);
});

// a part no design of the library is, rebuilt from its own file as named sizes (ADR-0226)
const REBUILT = { design: "rebuilt-from-your-file", name: "Your part, rebuilt from its file", kind: "plate", source: "file", notes: [],
  drawn: { schema: "anisotropy.drawn-part.v2", sizes: { width_mm: 80, length_mm: 200, hole_a_diameter_mm: 16, hole_a_y_mm: 150, hole_b_diameter_mm: 10, hole_b_y_mm: 50 }, moves: [] },
  sizes: [{ name: "width_mm", role: "the part's width, across it (x)", value: 80, unit: "mm", measured: true },
    { name: "length_mm", role: "the part's length, along it (y)", value: 200, unit: "mm", measured: true },
    { name: "hole_a_diameter_mm", role: "the diameter of hole A", value: 16, unit: "mm", measured: true },
    { name: "hole_a_y_mm", role: "where hole A's centre is, along the part (y)", value: 150, unit: "mm", measured: true },
    { name: "hole_b_diameter_mm", role: "the diameter of hole B", value: 10, unit: "mm", measured: true },
    { name: "hole_b_y_mm", role: "where hole B's centre is, along the part (y)", value: 50, unit: "mm", measured: true }] };

test("a file no design is, rebuilt from itself as named sizes, is proposed dashed as the agent's; taken, they are the file's and a reload says them from their names (ADR-0226)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await api(page, PANEL, [planner("part-plan-proposed")], planner("part-approve"));
  const kept = await keeping(page);
  const asked = await library(page, REBUILT as unknown as typeof MATCH);
  await drop(page, "bracket.step");
  await expect(page.getByTestId("part-forget")).toBeVisible();
  await expect(page).toHaveURL(/[?&]project=/);
  const id = new URL(page.url()).searchParams.get("project")!;

  // proposed: every row dashed and the agent's, the offer says the drawing was checked against the file
  const rows = page.getByTestId("part-tree-design").locator("[data-row]");
  await expect(rows).toHaveCount(7);
  await expect(rows.nth(0)).toHaveText("This part isYour part, rebuilt from its file");
  await expect(rows.nth(3)).toHaveText("The diameter of hole A16 mm");
  for (const n of [0, 1, 2, 3, 4, 5, 6]) await expect(rows.nth(n)).toHaveAttribute("data-proposed", "true");
  await expect(page.locator('[data-size="width_mm"]')).toHaveAttribute("data-source", "agent");
  await expect(page.getByTestId("part-design-offer")).toContainText("The CAD agent rebuilt your file as named sizes and drew it again: it is your part to within 0.01 mm.");
  await expect(page.getByTestId("part-design-leave")).toHaveText("Not now");
  const said = page.getByTestId("part-read-design");
  await expect(said).toContainText("No design of the library is this part, so the CAD agent rebuilt it from your file as 6 named sizes and drew it again");
  await expect(said).not.toContainText("thick"); // a surface's sizes need no note; a solid file's say its thickness
  if (process.env.REBUILT_SHOTS) await page.screenshot({ path: `${process.env.REBUILT_SHOTS}/rebuilt-proposed.png` });

  // taken: the sizes are the file's, and the model is saved naming the rebuilt part and the description that draws it
  await page.getByTestId("part-design-take").click();
  await expect(page.getByTestId("part-design-offer")).toHaveCount(0);
  await expect(said).toContainText("This part is your file, rebuilt as 6 named sizes. Name a size and its new value to change it");
  await expect(page.locator('[data-size="width_mm"]')).toHaveAttribute("data-source", "file");
  await expect.poll(() => (kept.projects.get(id)!.content as { model: { design: unknown } }).model.design)
    .toEqual({ id: "rebuilt-from-your-file", sizes: REBUILT.drawn.sizes });
  if (process.env.REBUILT_SHOTS) await page.screenshot({ path: `${process.env.REBUILT_SHOTS}/rebuilt-taken.png` });

  // a reload: no library design is read for it; each size is said from its name, as the API says it
  await page.reload();
  await expect(page.locator('[data-size="hole_b_diameter_mm"]')).toHaveText("The diameter of hole B10 mm");
  await expect(page.getByTestId("part-design-offer")).toHaveCount(0);
  expect(asked.matches).toHaveLength(1);
  expect(asked.designs).toEqual([]);
  expect(errors).toEqual([]);
});

test("asked to work a part its file draws as a solid, the chat says to take the sizes rebuilt from it, and puts the message back to be sent on that drawing (ADR-0237)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const ask = "clamp the end at x = 0, pull the other; there is a 20 mm hole right through the middle. How much can it carry?";
  const solid = { ...planner("part-plan-proposed"), ask, state: "refused", steps: [], question: null,
    reason: "This part is drawn as solids (W1): this solve takes walls drawn as surfaces at their mid-thickness, and solids are not solved yet." };
  const asked = await api(page, PANEL, [solid], planner("part-approve"));
  await keeping(page);
  await library(page, REBUILT as unknown as typeof MATCH);
  await drop(page, "bracket.step");
  await expect(page.getByTestId("part-design-offer")).toBeVisible();
  const box = page.getByRole("textbox", { name: "Message the part assistant" });
  await box.fill(ask);
  await box.press("Enter");
  const first = page.getByTestId("part-solid-first");
  await expect(first).toContainText("draw the part at its walls' mid-thickness, which can be solved");
  await expect(first).toContainText("x across the part and y along it");
  await first.getByTestId("part-solid-take").click();
  await expect(page.getByTestId("part-design-offer")).toHaveCount(0);
  await expect(first).toHaveCount(0);
  await expect(box).toHaveValue(ask);
  expect(asked.plans).toHaveLength(1); // nothing is sent until the engineer sends it
  expect(errors).toEqual([]);
});

test("taking a rebuilt part's sizes moves the model onto the drawing that proved it, its setup carried and what was not said (ADR-0226 amendment 1)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await api(page, PANEL, [planner("part-plan-proposed")], planner("part-approve"));
  const kept = await keeping(page);
  const motion = { rotation: [[0, 1, 0], [-1, 0, 0], [0, 0, 1]], shift_mm: [0, 0, 0] };
  await library(page, { ...REBUILT, motion } as unknown as typeof MATCH);
  const drawnFile = Buffer.from("ISO-10303-21; the drawing").toString("base64");
  const redrawn: Record<string, unknown>[] = [];
  await page.route(/\/v1\/part-redrawings$/, (route) => {
    redrawn.push(route.request().postDataJSON());
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
      run_id: null, state: "drawn", description: REBUILT.drawn, file_base64: drawnFile, bytes: 25, sha256: "cd".repeat(32), map: PANEL.read.map,
      drawing: null, seconds: 0.6, setup: { schema: "anisotropy.part-setup.v1", regions: [], supports: [], loads: [] }, design: { id: REBUILT.design, sizes: REBUILT.drawn.sizes },
      not_found: [{ in: "supports", id: "S2", was: { id: "S2" }, says: "Its freedoms z, rx name the file's axes, which the drawing's axes are not" }] }) });
  });
  await drop(page, "bracket.step");
  await expect(page).toHaveURL(/[?&]project=/); // the model is kept before its sizes can move it
  const id = new URL(page.url()).searchParams.get("project")!;
  await expect(page.getByTestId("part-read-design")).toContainText("Use them and the part is that drawing from here on, in its own axes: x across it, y along it.");

  await page.getByTestId("part-design-take").click();
  await expect.poll(() => redrawn.length).toBe(1);
  expect(redrawn[0]).toMatchObject({ description: REBUILT.drawn, sizes: {}, design: REBUILT.design, part_map: PANEL.read.map, motion });
  // the part is read again from the drawing, the model's kept file is the drawing now, and what did not go onto it is said
  await expect(page.getByTestId("part-design-not-carried")).toContainText("S2: Its freedoms z, rx name the file's axes");
  await expect(page.getByTestId("part-read-design")).toContainText("This part is your file, rebuilt as 6 named sizes. Name a size and its new value to change it");
  await expect.poll(() => kept.files.get(id)?.file_base64).toBe(drawnFile);
  await expect.poll(() => (kept.projects.get(id)!.content as { model: { design: unknown } }).model.design)
    .toEqual({ id: "rebuilt-from-your-file", sizes: REBUILT.drawn.sizes });
  expect(errors).toEqual([]);
});

test("a proposed design not taken is put away and the model names none; a part that is no design shows no design at all (ADR-0215)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await api(page, PANEL, [planner("part-plan-proposed")], planner("part-approve"));
  const kept = await keeping(page);
  await library(page, MATCH);
  await drop(page, "plate.step");
  await expect(page.getByTestId("part-design-offer")).toBeVisible();
  await expect(page).toHaveURL(/[?&]project=/); // the model is kept before it is read back
  const id = new URL(page.url()).searchParams.get("project")!;
  await page.getByTestId("part-read-design-leave").click(); // answered in the chat, as it can be in the tree
  await expect(page.getByTestId("part-tree-design")).toHaveCount(0);
  await expect(page.getByTestId("part-read-design")).toHaveCount(0);
  expect((kept.projects.get(id)!.content as { model: { design: unknown } }).model.design ?? null).toBeNull();

  await page.unroute(/\/v1\/(part-matches|designs\/.*)$/);
  const none = await library(page, null);
  await drop(page, "other.step");
  await expect(page.getByTestId("part-forget")).toBeVisible();
  await expect.poll(() => none.matches.length).toBe(1);
  await expect(page.getByTestId("part-tree-design")).toHaveCount(0);
  expect(errors).toEqual([]);
});

// The design library's flat wing rib, its lightening holes studied from 20 to 40 mm against three rules, solved by the API's own job:
// written by scripts/make-part-page-fixtures.py --study from a running API, so the card, the table, the chart and the part come from one study
const RIB_STUDY = recorded("rib-study");

/** The rib kept with its study solved (ADR-0224), opened again from the projects. */
async function studiedRib(page: Page) {
  const done = RIB_STUDY.polls.at(-1)!;
  const asked = await api(page, RIB_STUDY, [], {}, [done, done]);
  const kept = await keeping(page);
  const id = "5a1f3c2e-7b4d-4e8a-9c61-0d2e3f4a5b6c";
  const file = { file_base64: Buffer.from("ISO-10303-21;\nEND-ISO-10303-21;\n").toString("base64"), name: "rib.step" };
  kept.files.set(id, file);
  const design = RIB_STUDY.design!;
  kept.projects.set(id, { id, kind: "model", name: "rib.step", form_version: null, units: null, designation: null, last_check_run_id: null,
    created_at: "2026-12-11T04:00:00Z", updated_at: "2026-12-11T04:00:00Z", jobs: [],
    content: { model: { schema: "anisotropy.model.v1", part_map: RIB_STUDY.read.map, setup: RIB_STUDY.setup, sources: {}, solve: { job: String(done.job_id), setup: RIB_STUDY.setup },
      design: { id: design.id, sizes: Object.fromEntries(design.sizes.map((s) => [s.name, s.value])) }, drawn: design.recipe,
      file: { name: file.name, bytes: 32, sha256: "0".repeat(64) } } } });
  await page.goto(`/workspace/part?project=${id}`);
  const model = page.getByTestId("part-model");
  await expect(model).toHaveAttribute("data-drawn", "true");
  return { done, asked, design, model };
}

test("a study of a size: the card offers each size and the lightest that passes, a size picked shows its own part and numbers, the details hold the table and the chart, and Take draws the model at it (ADR-0224)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const { done, asked, design, model } = await studiedRib(page);
  type Sample = { value: number; solved: boolean; passes: boolean; fails: string[]; numbers: { mass_g: number; lowest_strength_ratio: number; buckling_factor: number; web_mm: number; elements: number } };
  const study = (done.result as { size_study: { best: number; shown: number; samples: Sample[] } }).size_study;
  const best = study.samples[study.best];
  // the card: every size with its result, the lightest that passes picked, and its numbers as the study answered them
  const card = page.getByTestId("part-study");
  await expect(card).toHaveAttribute("data-picked", String(study.shown + 1));
  await expect(page.getByTestId("part-study-counts")).toHaveText(`6 sizes, 6 solved, 4 pass. Lightest that passes: ${best.value} mm, ${Number(best.numbers.mass_g.toPrecision(4))} g.`);
  const picks = page.getByTestId("part-study-pick");
  await expect(picks).toHaveCount(6);
  await expect(picks.nth(study.best)).toHaveAttribute("data-best", "true");
  await expect(picks.nth(4)).toHaveAttribute("data-result", "fail");
  await expect(page.getByTestId("part-study-numbers")).toContainText(`${Number(best.numbers.mass_g.toPrecision(4))} g`);
  await expect(page.getByTestId("part-study-result")).toHaveText("ResultPasses");
  // the part shown is the sample's own mesh, coloured by its values by element
  await expect(model).toHaveAttribute("data-elements", String(best.numbers.elements));
  await expect(page.getByTestId("part-field-shows")).toHaveText(`Shown: the diameter of each lightening hole at ${best.value} mm`);
  // a size that fails a rule, picked: its own part and the rule it fails, in the study's words
  await picks.nth(5).click();
  const last = study.samples[5];
  await expect(model).toHaveAttribute("data-elements", String(last.numbers.elements));
  await expect(page.getByTestId("part-study-result")).toHaveText(`Result${last.fails[0].charAt(0).toUpperCase()}${last.fails[0].slice(1)}`);
  await expect(page.getByTestId("part-study-numbers")).toContainText(`${Number(last.numbers.web_mm.toPrecision(3))} mm`);
  // a size whose values by element were not kept here keeps the model's own walls
  await picks.nth(0).click();
  await expect(model).toHaveAttribute("data-field", "");
  // the details, open under the model as the study's answer shows (ADR-0227): the rules, every size's row and the chart, a row picked as a button is
  await expect(page.getByTestId("ws-details")).toBeVisible();
  await expect(page.getByTestId("part-study-rules")).toContainText("Each size must reach a strength ratio of at least 1, a buckling factor of at least 1 and at least 5 mm of web round its holes.");
  const rows = page.getByTestId("part-study-row");
  await expect(rows).toHaveCount(6);
  await expect(rows.nth(study.best)).toContainText("Lightest pass");
  await expect(rows.nth(4)).toHaveAttribute("data-result", "fail");
  await expect(page.getByTestId("part-study-point")).toHaveCount(6);
  await rows.nth(study.best).click();
  await expect(card).toHaveAttribute("data-picked", String(study.best + 1));
  await expect(page.getByTestId("part-details")).toContainText(`at ${best.value} mm, the lightest size that passes`);
  await page.getByTestId("details-toggle").click();
  // Take: the part drawn again at that size, the setup carried over, the size the engineer's own
  await page.getByTestId("part-study-take").click();
  await expect.poll(() => asked.redrawings.length).toBe(1);
  expect(asked.redrawings[0]).toMatchObject({ sizes: { hole_d_mm: best.value }, design: design.id });
  await expect(page.getByTestId("part-study")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("a study started by hand: offered once the model names a design and its setup can be solved, the sizes from first to last a step apart and the rules sent with the design's description, and its answer shown as it ends (ADR-0224)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const asked = await api(page, RIB_STUDY, [], {});
  const kept = await keeping(page);
  const id = "6b2a4d3f-8c5e-4f9b-8d72-1e3f4a5b6c7d";
  const file = { file_base64: Buffer.from("ISO-10303-21;\nEND-ISO-10303-21;\n").toString("base64"), name: "rib.step" };
  kept.files.set(id, file);
  const design = RIB_STUDY.design!;
  kept.projects.set(id, { id, kind: "model", name: "rib.step", form_version: null, units: null, designation: null, last_check_run_id: null,
    created_at: "2026-12-11T04:00:00Z", updated_at: "2026-12-11T04:00:00Z", jobs: [],
    content: { model: { schema: "anisotropy.model.v1", part_map: RIB_STUDY.read.map, setup: RIB_STUDY.setup, sources: {}, solve: null,
      design: { id: design.id, sizes: Object.fromEntries(design.sizes.map((s) => [s.name, s.value])) }, drawn: design.recipe,
      file: { name: file.name, bytes: 32, sha256: "0".repeat(64) } } } });
  await page.goto(`/workspace/part?project=${id}`);
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  await page.getByTestId("part-study-open").click();
  const form = page.getByTestId("part-study-form");
  await form.getByTestId("part-study-size").selectOption("hole_d_mm");
  await form.getByTestId("part-study-from").fill("20");
  await form.getByTestId("part-study-to").fill("40");
  await form.getByTestId("part-study-step").fill("1");
  await expect(form.getByTestId("part-study-values")).toHaveText("That is 21 values; a study solves at most 10. Take a larger step.");
  await expect(form.getByTestId("part-study-run")).toBeDisabled();
  await form.getByTestId("part-study-step").fill("4");
  await expect(form.getByTestId("part-study-values")).toHaveText("6 sizes: 20, 24, 28, 32, 36, 40 mm");
  await form.getByTestId("part-study-buckling").fill("1");
  await form.getByTestId("part-study-web").fill("5");
  await form.getByTestId("part-study-run").click();
  await expect.poll(() => asked.solves.length).toBe(1);
  expect(asked.solves[0].sweep).toEqual(RIB_STUDY.sweep);
  await expect(page.getByTestId("part-study")).toHaveAttribute("data-picked", "4", { timeout: 30_000 }); // polled every two seconds to its end
  await expect(page.getByTestId("part-study-form")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("what may change: asked under the design once it is the model's, each size fixed or free within a range, kept with the model and held by the study's form (ADR-0224 amendment 1)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  await api(page, RIB_STUDY, [], {});
  const kept = await keeping(page);
  const id = "7c3b5e4a-9d6f-4a0c-9e83-2f4a5b6c7d8e";
  const file = { file_base64: Buffer.from("ISO-10303-21;\nEND-ISO-10303-21;\n").toString("base64"), name: "rib.step" };
  kept.files.set(id, file);
  const design = RIB_STUDY.design!;
  kept.projects.set(id, { id, kind: "model", name: "rib.step", form_version: null, units: null, designation: null, last_check_run_id: null,
    created_at: "2026-12-11T04:00:00Z", updated_at: "2026-12-11T04:00:00Z", jobs: [],
    content: { model: { schema: "anisotropy.model.v1", part_map: RIB_STUDY.read.map, setup: RIB_STUDY.setup, sources: {}, solve: null,
      design: { id: design.id, sizes: Object.fromEntries(design.sizes.map((s) => [s.name, s.value])) }, drawn: design.recipe,
      file: { name: file.name, bytes: 32, sha256: "0".repeat(64) } } } });
  await page.goto(`/workspace/part?project=${id}`);
  await expect(page.getByTestId("part-model")).toHaveAttribute("data-drawn", "true");
  // not asked yet: every size may change, and the card asks
  await expect(page.getByTestId("part-limits-summary")).toHaveText("Which sizes may change? A study or a change in words then moves only those, within their range.");
  await page.getByTestId("part-limits-open").click();
  const form = page.getByTestId("part-limits-form");
  await expect(form.locator("[data-limit]")).toHaveCount(design.sizes.length);
  const row = (name: string) => form.locator(`[data-limit="${name}"]`);
  for (const name of ["chord_mm", "spar_d_mm", "front_spar_at_mm", "rear_spar_at_mm"]) await row(name).getByTestId("part-limits-fixed").click();
  await row("hole_d_mm").getByTestId("part-limits-from").fill("20");
  await row("hole_d_mm").getByTestId("part-limits-to").fill("10");
  await expect(form.getByTestId("part-limits-problem")).toContainText("the range's first value is below its last");
  await expect(form.getByTestId("part-limits-keep")).toBeDisabled();
  await row("hole_d_mm").getByTestId("part-limits-to").fill("36");
  await form.getByTestId("part-limits-keep").click();
  // the tree says each mark beside its size, and the model is kept with them
  await expect(page.locator('[data-size="spar_d_mm"]')).toContainText("Fixed");
  await expect(page.locator('[data-size="hole_d_mm"]')).toContainText("May change, 20 to 36 mm");
  await expect(page.getByTestId("part-limits-summary")).toContainText("fixed.");
  await expect.poll(() => ((kept.projects.get(id)?.content as { model: { design: { may_change?: Record<string, unknown> } } }).model.design.may_change ?? {}).hole_d_mm)
    .toEqual({ from: 20, to: 36 });
  const marks = (kept.projects.get(id)?.content as { model: { design: { may_change: Record<string, unknown> } } }).model.design.may_change;
  expect(marks.spar_d_mm).toBe(false);
  // the study's form offers only the sizes that may change, from the range given, and holds a value outside it back in words
  await page.getByTestId("part-study-open").click();
  const study = page.getByTestId("part-study-form");
  const offered = await study.getByTestId("part-study-size").locator("option").evaluateAll((options) => options.map((o) => (o as HTMLOptionElement).value));
  expect(offered).not.toContain("spar_d_mm");
  expect(offered).not.toContain("chord_mm");
  expect(offered).toContain("hole_d_mm");
  await study.getByTestId("part-study-size").selectOption("hole_d_mm");
  await expect(study.getByTestId("part-study-from")).toHaveValue("20");
  await expect(study.getByTestId("part-study-to")).toHaveValue("36");
  await expect(study.getByTestId("part-study-step")).toHaveValue("3");
  await study.getByTestId("part-study-step").fill("4");
  await study.getByTestId("part-study-to").fill("40");
  await expect(study.getByTestId("part-study-values")).toHaveText("The diameter of each lightening hole may change from 20 to 36 mm on this part, and 40 mm is outside that.");
  await expect(study.getByTestId("part-study-run")).toBeDisabled();
  expect(errors).toEqual([]);
});

// The design library's flat wing rib drawn with what each move became, its file read with the drawing's holes, edges and corners
// (ADR-0167 amendment 18), and drawn again with its lightening holes 25 mm across: written by scripts/make-part-page-fixtures.py --drawn
const RIB_DRAWN = JSON.parse(readFileSync("tests/fixtures/part-page/flat-wing-rib-drawn.json", "utf8"));

test("a hole pointed at names itself; clicked on a part drawn from named sizes, it offers the sizes that draw it and draws the part again at one given there (ADR-0172 amendment 13)", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const stand = Buffer.from("ISO-10303-21;\nEND-ISO-10303-21;\n").toString("base64");
  const design = RIB_STUDY.design!;
  const setup = { schema: "anisotropy.part-setup.v1", regions: [], supports: [], loads: [] };
  const rib: Recorded = { read: RIB_DRAWN.read, setup, polls: [{ job_id: "none", state: "queued" }], design,
    drawn: { ...RIB_DRAWN.drawn, run_id: null, file_base64: stand }, redrawn: { ...RIB_DRAWN.redrawn, run_id: null, file_base64: stand } };
  const asked = await api(page, rib, [], {});
  const kept = await keeping(page);
  const id = "7c3b5e4a-9d6f-4a0c-9e83-2f4a5b6c7d8e";
  kept.files.set(id, { file_base64: stand, name: "rib.step" });
  kept.projects.set(id, { id, kind: "model", name: "rib.step", form_version: null, units: null, designation: null, last_check_run_id: null,
    created_at: "2026-12-13T21:00:00Z", updated_at: "2026-12-13T21:00:00Z", jobs: [],
    content: { model: { schema: "anisotropy.model.v1", part_map: RIB_DRAWN.read.map, setup, sources: {}, solve: null,
      design: { id: design.id, sizes: Object.fromEntries(design.sizes.map((s) => [s.name, s.value])) }, drawn: design.recipe,
      file: { name: "rib.step", bytes: 32, sha256: "0".repeat(64) } } } });
  await page.goto(`/workspace/part?project=${id}`);
  const model = page.getByTestId("part-model");
  await expect(model).toHaveAttribute("data-drawn", "true");
  await expect(model).toHaveAttribute("data-holes", "5");
  await expect(model).toHaveAttribute("data-corners", "2");
  await page.waitForTimeout(300); // the first frame drawn
  // the pointer moved across the framed part until it is on one of the three lightening holes: where they fall on the screen is the
  // view's framing; each spot is given a frame to answer
  const middle = await framedMiddle(page);
  let on: { x: number; y: number } | null = null;
  for (let row = -6; row <= 6 && !on; row++) {
    for (let col = -20; col <= 20 && !on; col++) {
      const spot = { x: middle.x + 12 * col, y: middle.y + 10 * row };
      await page.mouse.move(spot.x, spot.y);
      const pointed = await expect.poll(() => model.getAttribute("data-pointed"), { timeout: 120, intervals: [40] }).toMatch(/^W1 H[2-4]$/).then(() => true, () => false);
      if (pointed) on = spot;
    }
  }
  expect(on).not.toBeNull();
  const hole = (await model.getAttribute("data-pointed"))!.split(" ")[1];
  const readout = page.getByTestId("part-picked");
  await expect(readout).toHaveAttribute("data-pick", `W1 ${hole}`);
  await expect(readout.getByTestId("part-picked-title")).toHaveText(`${hole} in W1`);
  await expect(readout).toContainText("Round hole, 30 mm across");
  await expect(readout.getByTestId("part-picked-sizes")).toHaveCount(0); // pointed at, it only names itself
  // clicked: the sizes that draw it, read once from the description drawn with what each move became
  await page.mouse.click(on!.x, on!.y);
  await expect(model).toHaveAttribute("data-picked", `W1 ${hole}`);
  await expect(readout.getByTestId("part-picked-sizes")).toHaveAttribute("data-state", "sizes");
  expect(asked.drawings).toEqual([{ description: design.recipe }]);
  const diameter = readout.locator('[data-size="hole_d_mm"]');
  await expect(diameter).toContainText("The diameter of each lightening hole");
  await expect(diameter.getByTestId("part-picked-size-value")).toHaveValue("30");
  await expect(diameter).toContainText(`Also sizes ${["H2", "H3", "H4"].filter((h) => h !== hole).join(" and ")}.`);
  await expect(readout.getByTestId("part-picked-size")).toHaveCount(4);
  await expect(diameter.getByTestId("part-picked-size-draw")).toBeDisabled(); // nothing changed yet
  // a size given there draws the part again at it, the setup carried over, as a size taken from a study is
  await diameter.getByTestId("part-picked-size-value").fill("25");
  await diameter.getByTestId("part-picked-size-draw").click();
  await expect.poll(() => asked.redrawings.length).toBe(1);
  expect(asked.redrawings[0]).toMatchObject({ sizes: { hole_d_mm: 25 }, design: design.id, description: design.recipe });
  // the tree's size is the one drawn: the model names the design at 25 mm, the engineer's own from here on
  await expect(page.getByTestId("part-tree-design").locator('[data-size="hole_d_mm"]')).toContainText("25");
  await expect(page.getByTestId("part-tree-design").locator('[data-size="hole_d_mm"]')).toHaveAttribute("data-source", "said");
  expect(errors).toEqual([]);
});
