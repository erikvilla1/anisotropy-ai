import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { openedInChat } from "./views";
import { bannedIn } from "../../lib/studio-copy";
import { marginText } from "../../lib/wing";

/** The wing workspace (ADR-0118), with the API played from the engine's own answer to the example wing
 * (tests/fixtures/wing/example-answer.json, written by scripts/wing-choices.py and checked against the API by
 * api/tests/test_wings_api.py). What the page sends is recorded, so each test can say what the engine was asked. */
const ANSWER = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf-8"));
/** The finite element check's report of the example wing (ADR-0119), as the fea package's tool writes it; fea/tests/test_wing_check.py
 * checks that it has the tool's shape. */
const CHECK = JSON.parse(readFileSync("tests/fixtures/wing/example-check.json", "utf-8"));
/** The engine's answer to the example with the spar caps the page adds and a cap zone from the root to 40 % (ADR-0125), written and
 * checked like ANSWER. */
const CAPS = JSON.parse(readFileSync("tests/fixtures/wing/caps-answer.json", "utf-8"));
/** The preview of "Add 2 0 plies to the spar caps from the root to 40% span" on the example with the caps the page adds (ADR-0128): it gives
 * the zone CAPS holds. Written and checked like ANSWER. */
const PREVIEW = JSON.parse(readFileSync("tests/fixtures/wing/caps-preview.json", "utf-8"));
/** One change to try for the wing with spar caps (ADR-0165), as the API answers it: the engine's pick, written by scripts/wing-choices.py. */
const SUGGESTION = JSON.parse(readFileSync("tests/fixtures/wing/caps-suggestion.json", "utf-8"));
/** A search of the example wing (ADR-0209), as the API answered it (scripts/make-optimization-exam-fixtures.py). */
const SEARCH = JSON.parse(readFileSync("tests/fixtures/optimization/wing-example-search.json", "utf-8"));
/** What the reference search answers in these tests: a section of the design rules as the API cuts it. */
const SECTION = { id: "rules:the-10-rule", document: "Design rules for laminates", title: "The 10 % rule",
  text: "Each of the four directions 0°, +45°, −45° and 90° should hold at least a tenth of the plies.\n\nThe default is 10 %, set per wing up to 25 %." };
const WINGS = /\/v1\/wings\/(analyze|shape|changes|suggestion|search|checks(\/[0-9a-f-]+)?)$|\/v1\/wake$|\/v1\/workspace\/theory-sections$/;
const CHECK_ID = "0f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00";
/** How the check stands at each look: queued when started, then running at its second stage, then done with the report. */
const LOOKS = [
  { state: "running", stage: "solve", stages_done: ["build"], report: null },
  { state: "done", stage: null, stages_done: ["build", "solve", "modes"], report: CHECK },
];
const checkAt = (look: Partial<typeof LOOKS[number]> & { state: string; message?: string | null }) => ({ job_id: CHECK_ID, wing: "Example straight wing",
  started_at: "2026-11-19T23:50:00+00:00", finished_at: null, stage: null, stages_done: [], stages: ["build", "solve", "modes"], message: null, run_id: null,
  report: null, ...look });
const SHAPE = { run_id: null, step: "ISO-10303-21;\nEND-ISO-10303-21;\n", parts: { wing: "Example straight wing", units: { thickness: "mm", area: "m^2", mass: "kg", step: "mm" },
  parts: [{ name: "Upper skin", layup: "skin", thickness: 7.463, area: 0.8652, mass: 2.249 }, { name: "Front spar", layup: "spar", thickness: 1.463, area: 0.09204, mass: 0.2128 }], mass: 2.462 } };

/** The part table of a wing with spar caps (ADR-0125): the skin's face offset inward to its mid-surface, the cap's at the reference. */
const CAPPED_SHAPE = { ...SHAPE, parts: { ...SHAPE.parts, parts: [
  { name: "Upper skin, between the caps", layup: "skin", thickness: 7.463, offset: 3.08, area: 0.3757, mass: 0.9766 },
  { name: "Upper front spar cap", layup: "cap", thickness: 1.829, offset: 0, area: 0.09017, mass: 0.2607 }], mass: 1.237 } };

type Sent = { wing?: Record<string, unknown>; toml?: string };
const shapes: Sent[] = []; // what Download STEP sent, in the test that runs
const checks: Sent[] = []; // what the finite element check was started with
const changes: (Sent & { change?: Record<string, unknown> })[] = []; // what the chat asked to preview
const searched: { question: string; about?: string }[] = []; // what the chat asked the reference pages
const suggested: Sent[] = []; // what the chat asked one change to try for
const searched_designs: Sent[] = []; // what the chat asked a search of many designs for (ADR-0209)
let looks = LOOKS; // what each look at the check answers, the last one repeated
let looked = 0;

async function playWings(page: Page, answer: (body: Sent) => { status: number; body: unknown } = () => ({ status: 200, body: ANSWER })) {
  const sent: Sent[] = [];
  shapes.length = 0;
  checks.length = 0;
  changes.length = 0;
  searched.length = 0;
  suggested.length = 0;
  looked = 0;
  await page.route(/\/v1\/.*/, (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (!WINGS.test(path)) return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "not in this scenario" }) });
    if (path.endsWith("/wake")) return route.fulfill({ status: 202, contentType: "application/json", body: JSON.stringify({ waking: false }) });
    if (path.includes("/checks")) {
      if (request.method() === "POST") {
        checks.push(request.postDataJSON() as Sent);
        return route.fulfill({ status: 202, contentType: "application/json", body: JSON.stringify(checkAt({ state: "queued", message: "queued" })) });
      }
      const look = looks[Math.min(looked++, looks.length - 1)];
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(checkAt(look)) });
    }
    if (path.endsWith("/theory-sections")) {
      searched.push(request.postDataJSON());
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ run_id: null, sections: [SECTION] }) });
    }
    const body = request.postDataJSON() as Sent;
    if (path.endsWith("/search")) {
      searched_designs.push(body);
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(SEARCH) });
    }
    if (path.endsWith("/suggestion")) {
      suggested.push(body);
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(SUGGESTION) });
    }
    if (path.endsWith("/changes")) { // the engine refuses a change to caps the wing does not have, in its own words
      changes.push(body);
      return body.wing?.spar_caps
        ? route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(PREVIEW) })
        : route.fulfill({ status: 422, contentType: "application/json", body: JSON.stringify({ detail: "The wing has no spar caps: add them on the Layup step first." }) });
    }
    if (new URL(request.url()).pathname.endsWith("/shape")) {
      shapes.push(body);
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body.wing?.spar_caps ? CAPPED_SHAPE : SHAPE) });
    }
    sent.push(body);
    const reply = answer(body);
    return route.fulfill({ status: reply.status, contentType: "application/json", body: JSON.stringify(reply.body) });
  });
  return sent;
}

test("a new wing opens on the example and shows the engine's answer, drawings and every case (ADR-0118)", async ({ page }) => {
  const sent = await playWings(page);
  await page.goto("/workspace");
  await page.getByTestId("workspace-tiles").locator("[data-workspace=fea]").click(); // a wing is FEA work (ADR-0118 amendment 1)
  await page.getByTestId("fea-start-kinds").locator("[data-kind=wing]").click();
  await expect(page).toHaveURL(/\/workspace\/wing\/?$/);
  await expect(page.locator(".cv-kind > span")).toHaveText("FEA · Wing analysis");
  // the card carries the verdict; the answer in full is under Details (results plan, slice 2)
  await expect(page.getByTestId("card-verdict")).toHaveText("Holds where checked. Lowest margin +0.061, upper skin at the root. The core of the skins is not checked in shear by hand: the finite element check does that. The core of the skins is taken as alike in shear along and across the span: for a honeycomb, give the lower of its two stiffnesses and strengths. Whether the thin faces of the skins wrinkle on their core, dimple into its cells, crush it or come off it is not checked.");
  await expect(page.getByTestId("card-verdict")).toHaveAttribute("data-tone", "none"); // its core is not checked (ADR-0117 amendment 3)
  const answer = page.getByTestId("wing-answer");
  await expect(answer).toBeHidden();
  await expect(answer.locator("h2")).toHaveText("Passes the 34 cases run"); // under Details, so not by its role
  await expect(answer).toContainText("Lowest margin +0.061 on B-basis strengths: skin strength, upper skin, at the root, 0° ply, longitudinal compression");
  expect(sent[0].wing).toEqual(ANSWER.wing); // the description itself, as the wing file reads
  // the stage is the wing in 3D, with the verdict's spot marked on it; the drawings are one tap away (ADR-0162)
  await expect(page.getByTestId("wing-model")).toBeVisible();
  await expect(page.getByTestId("wing-spot")).toHaveText("Lowest margin +0.061");
  await expect(page.getByTestId("wing-legend")).toContainText("Strength used at ultimate load");
  await fromMenu(page, "more", "Drawings");
  await expect(page.getByTestId("wing-model")).toHaveCount(0);
  await expect(page.getByTestId("wing-planform")).toBeVisible();
  await expect(page.getByTestId("wing-section")).toBeVisible();
  await expect(page.getByTestId("wing-margin-chart")).toBeVisible();
  await expect(page.getByTestId("wing-cases").locator("tbody tr")).toHaveCount(34);
  await expect(page.getByTestId("wing-cases").locator("tr[data-governing=true]")).toHaveCount(1);
  await expect(page.getByTestId("wing-design")).toContainText("front web 57 %, rear web 34 %, curved skins the rest");
  await expect(page.getByTestId("wing-design")).toContainText("0.1858 m from the leading edge");
  await expect(page.getByTestId("wing-explain")).toContainText("Skin strength governs");
  await expect(page.getByTestId("wing-status")).toHaveText("Worked 34 cases in 0.050 s.");
  await expect(page.getByTestId("wing-not-run")).toHaveCount(0);
  // another case redraws the views from its own row of the answer
  await fromMenu(page, "result", "8 Negative high angle of attack, 0 m");
  await expect(page.getByTestId("wing-views-note")).toContainText("Case 8, Negative high angle of attack");
});

/** A line of one of the menus over the wing (ADR-0227 amendment 4); a list of things shown or not stays open until it is closed. */
async function fromMenu(page: Page, menu: "result" | "layers" | "view" | "more", line: string): Promise<void> {
  await page.getByTestId(`wing-menu-${menu}`).click();
  await page.locator(".st-menu-list").getByText(line, { exact: true }).click();
  await page.keyboard.press("Escape");
}
async function pickPart(page: Page, name: string): Promise<void> {
  await page.getByTestId("wing-menu-more").click();
  await page.getByTestId("wing-part-pick").selectOption(name);
  await page.keyboard.press("Escape");
}

/** The middle of the part of the window the model is framed in (ADR-0134 amendment 1): where the camera puts the middle of the wing. */
async function framedMiddle(page: Page): Promise<{ x: number; y: number }> {
  const stage = (await page.getByTestId("ws-stage").boundingBox())!;
  const free = await page.getByTestId("workspace-shell").evaluate((el) => ["l", "r", "t", "b"].map((e) => parseFloat((el as HTMLElement).style.getPropertyValue(`--free-${e}`)) || 0));
  return { x: stage.x + (free[0] + stage.width - free[1]) / 2, y: stage.y + (free[2] + stage.height - free[3]) / 2 };
}

test("the wing in 3D: a part clicked names its own station's lowest ply margin and case, as the engine's answer holds them (ADR-0162)", async ({ page }) => {
  await playWings(page);
  await page.goto("/workspace/wing");
  const model = page.getByTestId("wing-model");
  await expect(model).toBeVisible();
  await expect(page.getByTestId("wing-stage")).toHaveAttribute("data-shows", "model");
  await expect(model.locator("canvas")).toBeVisible();
  // the middle of the view is the middle of the wing: the upper skin of the box, about half way out
  const middle = await framedMiddle(page);
  await page.waitForTimeout(300); // the first frame drawn
  await page.mouse.click(middle.x, middle.y);
  const part = page.getByTestId("wing-part");
  await expect(part).toHaveAttribute("data-part", "upper skin");
  const station = Number(await part.getAttribute("data-station"));
  const member = ANSWER.views.members.find((m: { name: string }) => m.name === "upper skin");
  const y = ANSWER.views.stations[station];
  expect(y).toBeGreaterThan(0.4);
  expect(y).toBeLessThan(1.6);
  const label = ANSWER.report.cases.find((c: { number: number; altitude: number }) => c.number === member.case[station] && c.altitude === member.altitude[station]).label;
  await expect(part.getByTestId("wing-part-title")).toHaveText("Upper skin");
  await expect(part).toContainText(`${y} m from the root: lowest ply margin ${marginText(member.margin[station])} at ultimate load, case ${member.case[station]}, ${label}, at 0 m.`);
  await expect(part).toContainText("Along the span its lowest is +0.061, at the root, in case 6, Positive high angle of attack, at 0 m.");
  await expect(model).toHaveAttribute("data-picked", "upper skin");
  // a wall picked from the list over the model says its lowest along the span: the spar's is the report's spar check
  await pickPart(page, "front web");
  await expect(part.getByTestId("wing-part-title")).toHaveText("Front spar web");
  const spar = ANSWER.report.cases[5].checks["spar plies"];
  await expect(part).toContainText(`Along the span its lowest is ${marginText(spar.margin_ultimate)}, at the root, in case 6, Positive high angle of attack, at 0 m.`);
  // the governing case's deformed shape at true scale, from the report's own tip values
  await fromMenu(page, "layers", "Bent shape");
  await expect(model).toHaveAttribute("data-shape", "6");
  const six = ANSWER.report.cases[5];
  await expect(page.getByTestId("wing-shape-words")).toHaveText(`Case 6 at true scale: the tip rises ${Number(six.tip_deflection.toPrecision(4))} mm and twists ${Number(six.tip_twist.toPrecision(3))}° nose up.`);
  await fromMenu(page, "result", "8 Negative high angle of attack, 0 m");
  await expect(model).toHaveAttribute("data-shape", "8");
  await expect(page.getByTestId("wing-shape-words")).toContainText("Case 8 at true scale: the tip drops");
  await fromMenu(page, "layers", "See inside");
  await expect(model).toHaveAttribute("data-inside", "true");
  await page.getByTestId("wing-part-close").click();
  await expect(part).toHaveCount(0);
  await expect(model).toHaveAttribute("data-picked", "");
});

test("an answer that names a part marks it on the 3D wing, and a part clicked becomes what the chat is about (ADR-0159)", async ({ page }) => {
  await playWings(page);
  await page.goto("/workspace/wing");
  const model = page.getByTestId("wing-model");
  await expect(model).toBeVisible();
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const chat = page.getByTestId("wing-chat");
  const box = chat.getByLabel("Message the wing assistant");
  const ask = async (message: string) => { await box.fill(message); await box.press("Enter"); return chat.getByTestId("wing-chat-answer").last(); };
  const part = page.getByTestId("wing-part");
  // the verdict beside the model and in the chat says what was checked (ADR-0099 amendment 23)
  await expect(page.getByTestId("wing-card-checked")).toHaveText(/^Checked: the ply strength of the skins between the spars and the spar webs and the buckling .* Not checked: the skin ahead of and behind the spars, and any other way of failing, /);
  await expect(await ask("does it hold?")).toContainText("Not checked: the skin ahead of and behind the spars, and any other way of failing, such as the core of the skins in shear, a rib breaking");
  await expect(await ask("does it fail in peel?")).toContainText("Peel is not checked for this wing"); // neither yes nor no (ADR-0099 amendment 24)

  // the founder's question: the spar's ply stress nearest its strength, its steps, the web marked on the model with its numbers
  const spar = ANSWER.report.cases[5].checks["spar plies"];
  const stress = await ask("What is the highest stress in the spar?");
  await expect(stress.getByTestId("wing-chat-heading")).toHaveText(`${Math.abs(Number(spar.ply_stress[2].toPrecision(4)))} MPa in-plane shear, front spar at the root`);
  await expect(stress.getByTestId("chat-steps").locator("li")).toHaveText(["Read the hand calculation of the 34 cases run", "Found the spar webs' ply nearest its strength", "Marked it on the wing"]);
  await expect(model).toHaveAttribute("data-picked", "front web");
  await expect(model).toHaveAttribute("data-inside", "true"); // the web is inside the box: the upper faces set aside to show it
  await expect(part.getByTestId("wing-part-title")).toHaveText("Front spar web");
  await expect(part).toContainText(`Along the span its lowest is ${marginText(spar.margin_ultimate)}, at the root, in case 6`);
  // the mark is shown again on a tap, after the part was closed
  await page.getByTestId("wing-part-close").click();
  await expect(model).toHaveAttribute("data-picked", "");
  await stress.getByTestId("chat-show-mark").click();
  await expect(model).toHaveAttribute("data-picked", "front web");
  // its one next step is a change the chat previews
  await expect(stress.getByTestId("chat-suggest")).toHaveText("Preview 2 more 45° plies in the spar webs");

  // the tip's bend shows its case's shape at true scale
  const tip = await ask("How far does the tip bend?");
  await expect(tip.getByTestId("wing-chat-heading")).toHaveText("Tip deflection 212 mm, case 6");
  await expect(model).toHaveAttribute("data-shape", "6");
  await expect(tip.getByTestId("chat-suggest")).toHaveText("Which part fails first?");
  await tip.getByTestId("chat-suggest").click();
  await expect(chat.getByTestId("wing-chat-answer").last().getByTestId("wing-chat-heading")).toHaveText("Upper skin first: +0.061");
  await expect(model).toHaveAttribute("data-picked", "upper skin");
  await expect(model).toHaveAttribute("data-inside", "false");

  // a part asked about from the model: its own numbers in the chat, and the questions after it are about it until it is cleared
  await pickPart(page, "front web");
  await expect(part.getByTestId("wing-part-title")).toHaveText("Front spar web");
  await part.getByTestId("wing-part-ask").click();
  await expect(chat.getByTestId("chat-subject")).toContainText("About: Front spar web");
  const told = chat.getByTestId("wing-chat-answer").last();
  await expect(told.getByTestId("wing-chat-heading")).toHaveText("Front spar web");
  await expect(chat.locator(".chat-user").last()).toHaveText("Tell me about the front spar web");
  const here = await ask("what's the stress here?");
  await expect(here.getByTestId("wing-chat-heading")).toHaveText(`${Math.abs(Number(spar.ply_stress[2].toPrecision(4)))} MPa in-plane shear, front spar at the root`);
  const its = await ask("its margin?");
  await expect(its.getByTestId("wing-chat-heading")).toHaveText("Front spar web");
  await chat.getByTestId("chat-subject-clear").click();
  await expect(chat.getByTestId("chat-subject")).toHaveCount(0);
  const whole = await ask("what's the max stress");
  await expect(whole.getByTestId("wing-chat-heading")).toHaveText("945.2 MPa compression along the fibres, upper skin");
  expect(bannedIn(await chat.innerText())).toEqual([]);
});

test("a question of another wing is told which wing the result is for, and one that states this wing's values back is answered (ADR-0128 amendment 5)", async ({ page }) => {
  await playWings(page);
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const chat = page.getByTestId("wing-chat");
  const box = chat.getByLabel("Message the wing assistant");
  const ask = async (message: string) => { await box.fill(message); await box.press("Enter"); return chat.getByTestId("wing-chat-answer").last(); };
  for (const question of ["What is the lowest margin if the half span is 3 m?", "What is the skin buckling margin without the core?", "What should I change if the half span is 3 m?"]) {
    const told = await ask(question);
    await expect(told).toHaveAttribute("data-kind", "other-case");
    await expect(told).toContainText("The wing worked: half span 2 m");
    await expect(told).not.toContainText("+0.");
  }
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/wing-other-case.png` });
  await expect((await ask("How far does the tip bend with the 2 m half span?")).getByTestId("wing-chat-heading")).toHaveText("Tip deflection 212 mm, case 6");
});

test("an answer's working is one tap under it, typeset from the report, and \"how was that calculated?\" shows it (ADR-0160)", async ({ page }) => {
  await playWings(page);
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const chat = page.getByTestId("wing-chat");
  const box = chat.getByLabel("Message the wing assistant");
  const ask = async (message: string) => { await box.fill(message); await box.press("Enter"); return chat.getByTestId("wing-chat-answer").last(); };

  // the founder's spar answer: its working folded under it, then shown on a tap, every value the report's
  const stress = await ask("What is the highest stress in the spar?");
  const working = stress.getByTestId("chat-working");
  await expect(working.getByTestId("chat-working-toggle")).toHaveText("Show the working");
  await expect(working.getByTestId("chat-working-step")).toHaveCount(0);
  await working.getByTestId("chat-working-toggle").click();
  await expect(working.getByTestId("chat-working-toggle")).toHaveText("Hide the working");
  await expect(working.getByTestId("chat-working-step")).toHaveCount(3);
  await expect(working.getByTestId("chat-working-where")).toHaveText("Front spar at the root, its 45° ply, case 6 (Positive high angle of attack), by the hand calculation.");
  await expect(working.getByTestId("chat-working-value")).toHaveText(["−76.2191 MPa", "16.0247 MPa", "−42.5824 MPa", "79.0829 MPa", "1.5", "1.25"]);
  await expect(working.getByTestId("chat-working-equation").first()).toContainText("1.857");
  await expect(working.getByTestId("chat-working-source")).toHaveText(["From: Laminate theory, 13. Wing.", "From: Laminate theory, 5. Failure.", "From: Laminate theory, 13. Wing."]);

  // asked for in words after it: the same answer's working, open
  const again = await ask("how was that calculated?");
  await expect(again.getByTestId("wing-chat-heading")).toHaveText("Spar web strength +0.238, case 6: the working");
  await expect(again.getByTestId("chat-working")).toHaveAttribute("data-open", "true");
  await expect(again.getByTestId("chat-working-toggle")).toHaveCount(0);
  await expect(again.getByTestId("chat-working-step")).toHaveCount(3);
  // a check named: its own working
  const web = await ask("give me the formula for the web buckling margin");
  await expect(web.getByTestId("wing-chat-heading")).toHaveText("Web buckling +1.573, case 6: the working");
  await expect(web.getByTestId("chat-working-step")).toHaveCount(2);
  expect(bannedIn(await chat.innerText())).toEqual([]);
});

test("a change is worked once the typing settles, a value that is not a number is not sent, and a refusal keeps the last answer", async ({ page }) => {
  const sent = await playWings(page, (body) => {
    const envelope = body.wing?.envelope as Record<string, unknown> | undefined;
    return envelope?.gross_weight === 0.1 ? { status: 422, body: { detail: "The gross weight is too small for any case to fly" } } : { status: 200, body: ANSWER };
  });
  await page.clock.install(); // the page's timers on a clock the test can hold; it runs as the wall clock does until held below
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  // the charts, not the 3D wing: under the test runner's software graphics each frame of the 3D view takes a seventh of a second, and
  // the frames drawn as the page settles would stretch the gap between two keystrokes past the time the typing takes to settle
  // (ADR-0162, ADR-0158)
  await expect(page.getByTestId("wing-model")).toHaveAttribute("data-drawn", "true");
  await fromMenu(page, "more", "Drawings");
  const before = sent.length;
  // the shape is CAD's (ADR-0156); every other value of the wing is typed here
  const weight = page.getByLabel("Gross weight");
  // the page's clock held while the two values are typed: on a busy runner the gap between two fills passed the time the typing takes
  // to settle (WING_SETTLE_MS, 350 ms), and 28 was sent first (2026-12-02); then the clock runs past it once. It is held a second
  // ahead of the page's own time, as the page's clock runs on while the test asks it the time: WebKit on a runner took more than
  // 10 ms over that, and a clock cannot be held in its past (main, 2026-12-04). Nothing is typed yet, so the second jumped fires no change.
  await page.clock.pauseAt(await page.evaluate(() => Date.now() + 1_000));
  await weight.fill("28");
  await weight.fill("2800");
  expect(sent.length).toBe(before); // nothing sent while the typing has not settled
  await page.clock.runFor(1_000); // past the 350 ms the typing takes to settle
  await page.clock.resume();
  await expect.poll(() => sent.length).toBe(before + 1); // one request for the settled value, not one a keystroke
  expect((sent.at(-1)?.wing?.envelope as Record<string, unknown>).gross_weight).toBe(2800);
  await weight.fill("two");
  await expect(page.getByText("Not a number.")).toBeVisible();
  await page.waitForTimeout(600);
  expect(sent.length).toBe(before + 1);
  await weight.fill("0.1");
  await expect(page.getByTestId("wing-problem")).toContainText("The gross weight is too small for any case to fly");
  await expect(page.getByTestId("wing-answer")).toContainText("The results below are for the last wing that could be worked.");
  await expect(page.getByTestId("wing-stage")).toHaveAttribute("data-state", "stale");
  // the wing is kept in this browser: a reload shows the last values typed
  await page.reload();
  await expect(page.getByLabel("Gross weight")).toHaveValue("0.1");
});

test("the wing saves as a wing file and a wing file opens through the engine", async ({ page }) => {
  const sent = await playWings(page);
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByTestId("panel-wing").locator("> summary").click(); // folded at rest
  await page.getByTestId("wing-save").click();
  const file = await download;
  expect(file.suggestedFilename()).toBe("example-straight-wing.toml");
  const text = readFileSync(await file.path(), "utf-8");
  expect(text).toContain('title = "Example straight wing"\n');
  expect(text).toContain("[geometry]\nhalf_span = 2\nchord = 0.45\nairfoil = \"naca-2412\"\n");
  expect(text).toContain("[envelope.speeds]\nstall_flaps = 20\n");
  expect(text).toContain("half_stack = [0, 45, -45, 0]");
  await page.getByTestId("wing-file").setInputFiles({ name: "mine.toml", mimeType: "text/plain", buffer: Buffer.from(text) });
  await expect(page.getByTestId("wing-file-note")).toHaveText("mine.toml opened.");
  expect(sent.at(-1)?.toml).toBe(text); // the file's text, read by the engine's own reader
});

test("missing speeds leave their cases out, listed with what they need, and the assistant says what governs", async ({ page }) => {
  const report = { ...ANSWER.report, cases: ANSWER.report.cases.slice(5, 6), not_run: [{ number: 3, label: "Cruise", altitude: 0, needs: "the cruise speed" }] };
  const views = { ...ANSWER.views, cases: ANSWER.views.cases.slice(5, 6) };
  await playWings(page, () => ({ status: 200, body: { ...ANSWER, report, views } }));
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("wing-answer").locator("h2")).toHaveText("Passes the 1 case run");
  await expect(page.getByTestId("card-verdict")).toHaveText("Holds where checked in the 1 case run. Lowest margin +0.061, upper skin at the root. The core of the skins is not checked in shear by hand: the finite element check does that. The core of the skins is taken as alike in shear along and across the span: for a honeycomb, give the lower of its two stiffnesses and strengths. Whether the thin faces of the skins wrinkle on their core, dimple into its cells, crush it or come off it is not checked.");
  await expect(page.getByTestId("wing-not-run")).toContainText("3 Cruise at 0 m: needs the cruise speed");
  await expect(page.getByTestId("wing-rows")).toContainText("1, 1 waiting for inputs"); // said in the band, beside the answer
});

test("Download STEP saves the shape the API built from the wing as it stands, and lists each part's thickness (ADR-0116, ADR-0118)", async ({ page }) => {
  await playWings(page);
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  await page.getByTestId("panel-wing-shape").locator("summary").click();
  const download = page.waitForEvent("download");
  await page.getByTestId("wing-step").click();
  const file = await download;
  expect(file.suggestedFilename()).toBe("example-straight-wing.step");
  expect(readFileSync(await file.path(), "utf-8")).toBe(SHAPE.step);
  expect(shapes.at(-1)?.wing).toEqual(ANSWER.wing);
  await expect(page.getByTestId("wing-step-note")).toHaveText("example-straight-wing.step saved: 2 parts, in millimetres.");
  await expect(page.getByTestId("wing-parts").locator("tbody tr")).toHaveCount(2);
  await expect(page.getByTestId("wing-parts")).toContainText("Front spar1.4630.213");
  await expect(page.getByTestId("wing-parts")).not.toContainText("Offset");
});

test("with spar caps the part table gives each face's offset to its mid-surface and says how to use it (ADR-0125)", async ({ page }) => {
  const sent = await playWings(page, (body) => ({ status: 200, body: body.wing?.spar_caps ? CAPS : ANSWER }));
  await page.goto("/workspace/wing");
  await page.getByTestId("wing-spar_caps").getByTestId("wing-add-caps").click();
  await expect.poll(() => sent.at(-1)?.wing?.spar_caps).toBeDefined();
  await page.getByTestId("panel-wing-shape").locator("summary").click();
  const download = page.waitForEvent("download");
  await page.getByTestId("wing-step").click();
  await download;
  expect(shapes.at(-1)?.wing?.spar_caps).toEqual({ front_width: 0.045, rear_width: 0.045, half_stack: [0, 0, 45, -45, 0] });
  await expect(page.getByTestId("wing-parts").locator("thead")).toContainText("Offset inward, mm");
  await expect(page.getByTestId("wing-parts")).toContainText("Upper skin, between the caps7.4633.08");
  await expect(page.getByTestId("wing-parts-hint")).toContainText("move each part inward by its offset");
});

test("the finite element check runs in the background, shows its stage, then sets the model beside the hand calculation (ADR-0119)", async ({ page }) => {
  looks = LOOKS;
  await playWings(page);
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  await page.getByTestId("panel-wing-fe").locator("summary").click();
  await page.getByTestId("wing-fe-start").click();
  await expect(page.getByTestId("wing-fe-status")).toHaveText("Solving the flight loads (2 of 3)…");
  await expect(page.getByTestId("wing-fe-start")).toBeDisabled();
  expect(checks[0].wing).toEqual(ANSWER.wing); // the description as it stands
  await expect(page.getByTestId("wing-fe-headline")).toHaveText("Away from the clamped root (from 0.046 m out): lowest margin +0.094 by the finite element model, +0.116 by the hand calculation, on B-basis strengths.");
  await expect(page.getByTestId("wing-fe")).toContainText("skin strength, upper skin, 0.0611 m from the root, 0.139 m from the leading edge, 0° ply, longitudinal compression, case 6");
  await expect(page.getByTestId("wing-fe-status")).toHaveText(`Checked in ${Math.round(CHECK.seconds.total)} s.`);
  await expect(page.getByTestId("panel-wing-fe")).toHaveAttribute("data-state", "pass");
  await expect(page.getByTestId("wing-fe-cases").locator("tbody tr")).toHaveCount(34);
  await expect(page.getByTestId("wing-fe-cases").locator("tr[data-governing=true]")).toHaveCount(1);
  await expect(page.getByTestId("wing-fe-beam")).toContainText("First bending frequency19.4 · 19.3 Hz");
  await expect(page.getByTestId("wing-fe-flutter")).toContainText("× the flutter speed asked for");
  await expect(page.getByTestId("wing-fe-buckling").locator("tbody tr")).toHaveCount(CHECK.buckling.length);
  // a change makes the check one of an earlier wing; it stays, marked so, and is kept through a reload
  await page.getByLabel("Gross weight").fill("2800");
  await expect(page.getByTestId("wing-fe")).toHaveAttribute("data-state", "stale");
  await expect(page.getByTestId("wing-fe-status")).toContainText("The wing has changed since");
  await page.getByLabel("Gross weight").fill("2700");
  await expect(page.getByTestId("wing-fe")).toHaveAttribute("data-state", "current");
  await page.reload();
  await expect(page.getByTestId("wing-fe-short")).toBeVisible(); // the check's headline in the card; its tables under Details (ADR-0134)
});

test("a check the model cannot make says why, in the words it was refused with (ADR-0119)", async ({ page }) => {
  looks = [{ state: "refused", stage: null, stages_done: ["build"], report: null, message: "The wing has ribs but no rib layup: add a [rib] table with its half_stack" } as never];
  await playWings(page);
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  await page.getByTestId("panel-wing-fe").locator("summary").click();
  await page.getByTestId("wing-fe-start").click();
  await expect(page.getByTestId("wing-fe-status")).toHaveText("The wing has ribs but no rib layup: add a [rib] table with its half_stack");
  await expect(page.getByTestId("wing-fe-start")).toHaveText("Check again");
  await expect(page.getByTestId("wing-fe-headline")).toHaveCount(0);
});

test("a wing is a project: listed with the others, each opened as it was left, its changes kept as versions to go back to (ADR-0122)", async ({ page }) => {
  looks = LOOKS;
  await playWings(page);
  await page.goto("/workspace");
  await page.getByRole("textbox", { name: "What do you want to work on?" }).fill("design a wing"); // the start box opens it (ADR-0124)
  await page.getByRole("textbox", { name: "What do you want to work on?" }).press("Enter");
  await openedInChat(page, "wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const history = page.getByTestId("panel-wing-history");
  await expect(history.locator(".ws-panel-note")).toHaveText("version 1"); // the wing as it started
  await page.getByTestId("project-name").fill("First wing");
  await expect(history.locator(".ws-panel-note")).toHaveText("version 2");
  await page.getByLabel("Gross weight").fill("2800"); // the shape is CAD's (ADR-0156): a value FEA holds
  await expect(history.locator(".ws-panel-note")).toHaveText("version 3");
  await history.locator("summary").click();
  await expect(page.getByTestId("wing-version-1")).toContainText("The wing as it started");
  await expect(page.getByTestId("wing-version-2")).toContainText("Name: Example straight wing → First wing");
  await expect(page.getByTestId("wing-version-3")).toContainText("Gross weight: 2700 → 2800");
  await page.getByTestId("wing-restore-2").click(); // going back is a version of its own
  await expect(page.getByLabel("Gross weight")).toHaveValue("2700");
  await expect(page.getByTestId("wing-version-4")).toContainText("Back to version 2");
  await expect(page.getByTestId("wing-version-4")).toContainText("Gross weight: 2800 → 2700");
  await expect(page.getByTestId("project-name")).toHaveValue("First wing");
  // the check names the wing project it is made for
  await page.getByTestId("panel-wing-fe").locator("summary").click();
  await page.getByTestId("wing-fe-start").click();
  await expect(page.getByTestId("wing-fe-short")).toBeVisible(); // the check's headline in the card; its tables under Details (ADR-0134)
  expect((checks[0] as Record<string, unknown>).project_id).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/);
  await expect(page.getByTestId("wing-version-4")).toContainText("Checked: Away from the clamped root (from 0.046 m out): lowest margin +0.094");

  await page.goto("/workspace");
  const first = page.getByTestId("workspace-projects").locator("li[data-kind=wing]");
  await expect(first).toHaveCount(1);
  await expect(first).toContainText("First wing");
  await expect(first.locator("small")).toHaveText("Wing");
  await expect(first).toContainText("2 m half span, 0.45 m chord");
  await expect(first).toContainText("IM7 / 8552");
  await page.getByTestId("workspace-tiles").locator("[data-workspace=fea]").click();
  await page.getByTestId("fea-start-chat").getByRole("textbox").fill("set up a wing analysis"); // the FEA assistant opens it
  await page.getByTestId("fea-start-chat").getByRole("textbox").press("Enter");
  await expect(page).toHaveURL(/\/workspace\/wing\/?$/); // a second wing starts from the example, since the first holds work
  await expect(page.getByTestId("project-name")).toHaveValue("Example straight wing");
  await page.getByLabel("Gross weight").fill("3000");
  await expect(page.getByTestId("panel-wing-history").locator(".ws-panel-note")).toHaveText("version 2");
  await page.goto("/workspace");
  await expect(page.getByTestId("workspace-projects").locator("li[data-kind=wing]")).toHaveCount(2);
  await page.getByTestId("workspace-projects").locator("li[data-kind=wing]", { hasText: "First wing" }).getByTestId("workspace-open").click();
  await openedInChat(page, "wing");
  await expect(page.getByTestId("project-name")).toHaveValue("First wing");
  await expect(page.getByLabel("Gross weight")).toHaveValue("2700");
  await expect(page.getByTestId("wing-fe-short")).toBeVisible(); // its check comes back with it
  await expect(page.getByTestId("panel-wing-history").locator(".ws-panel-note")).toHaveText("version 4");
});

test("a wing this browser kept before wings were projects becomes the first wing project, its check with it (ADR-0122)", async ({ page }) => {
  looks = [LOOKS[1]];
  await playWings(page);
  const old = { ...ANSWER.wing, title: "Kept wing" };
  await page.addInitScript(([wing, check]) => {
    if (sessionStorage.getItem("seeded")) return;
    sessionStorage.setItem("seeded", "1");
    localStorage.setItem("anisotropy.wing.v1", JSON.stringify(wing));
    localStorage.setItem("anisotropy.wing-check.v1", JSON.stringify(check));
  }, [old, { jobId: CHECK_ID, wing: old }] as const);
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("project-name")).toHaveValue("Kept wing");
  await expect(page.getByTestId("wing-fe-short")).toBeVisible(); // the check's headline in the card; its tables under Details (ADR-0134)
  expect(await page.evaluate(() => localStorage.getItem("anisotropy.wing.v1"))).toBeNull();
  await page.goto("/workspace");
  await expect(page.getByTestId("workspace-projects").locator("li[data-kind=wing]")).toContainText("Kept wing");
});

test("each layup shows its design rules, met or a warning, and the limits typed go with the wing (ADR-0123)", async ({ page }) => {
  const allMet = { ...ANSWER, report: { ...ANSWER.report, rule_limits: { min_percent: 10, max_in_a_row: 3 },
    rules: ANSWER.report.rules.map((r: { met: boolean }) => ({ ...r, met: true })) } };
  const sent = await playWings(page, (body) => ({ status: 200, body: (body.wing?.design_rules as Record<string, unknown> | undefined)?.max_in_a_row === 3 ? allMet : ANSWER }));
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const layup = page.getByTestId("panel-wing-layup");
  await expect(layup).toHaveAttribute("data-state", "warn");
  await expect(layup.locator("summary")).toContainText("3 design rules not met");
  const skin = page.getByTestId("wing-rule-skin-ten_percent");
  await expect(skin).toHaveAttribute("data-met", "false");
  await expect(skin).toContainText("10 % rule");
  await expect(skin).toContainText("No plies at 90°");
  await expect(skin).toContainText("MIL-HDBK-17-3F");
  await expect(page.getByTestId("wing-rule-spar-in_a_row")).toContainText("At most 4 plies of one angle in a row; the limit is 4.");
  await expect(page.getByTestId("wing-rules-rib").locator("li")).toHaveCount(4);
  await page.getByLabel("Most plies of one angle in a row").fill("3");
  await expect.poll(() => (sent.at(-1)?.wing?.design_rules as Record<string, unknown> | undefined)?.max_in_a_row).toBe(3);
  await expect(layup).toHaveAttribute("data-state", "pass");
  await expect(layup.locator("summary")).toContainText("rules met");
  await page.getByLabel("Most plies of one angle in a row").fill("");
  await expect.poll(() => sent.at(-1)?.wing?.design_rules).toBeUndefined(); // emptied, the usual limits again
});

test("spar caps are added over the webs, a zone along the span changes their plies, and the rules come for each stretch and the drop (ADR-0125)", async ({ page }) => {
  const sent = await playWings(page, (body) => ({ status: 200, body: body.wing?.spar_caps ? CAPS : ANSWER }));
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const caps = page.getByTestId("wing-spar_caps");
  await caps.getByTestId("wing-add-caps").click();
  await expect.poll(() => sent.at(-1)?.wing?.spar_caps).toEqual({ front_width: 0.045, rear_width: 0.045, half_stack: [0, 0, 45, -45, 0] });
  await expect(caps.getByLabel("Front cap width")).toHaveValue("0.045");
  await caps.getByTestId("wing-add-zone-spar_caps").click();
  const zone = caps.getByTestId("wing-spar_caps-zone-0");
  await expect(zone.getByTestId("wing-spar_caps-zone-0-start")).toHaveValue("0");
  await expect(zone.getByTestId("wing-spar_caps-zone-0-end")).toHaveValue("40");
  await zone.getByTestId("wing-spar_caps-zone-0-half_stack").fill("0, 0, 0, 45, −45, 0");
  await expect.poll(() => sent.at(-1)?.wing).toEqual(CAPS.wing); // one more 0° ply each side of the middle, root to 40 %
  await expect(caps.getByTestId("wing-rules-cap-0-40")).toContainText("From root to 40 %");
  await expect(caps.getByTestId("wing-rules-cap-40-100")).toContainText("From 40 % to tip");
  const drop = caps.getByTestId("wing-rules-cap-at-40");
  await expect(drop).toContainText("Ply drop at 40 % of the span");
  await expect(drop.locator("li")).toHaveCount(3);
  await expect(caps.getByTestId("wing-rule-cap-at-40-drop_ratio")).toHaveAttribute("data-met", "true");
  await expect(caps.getByTestId("wing-rule-cap-at-40-drop_ratio")).toContainText("7.32 mm of run-out at 20 to 1");
  await expect(caps.getByTestId("wing-rule-cap-at-40-drop_cover")).toContainText("The outside ply runs on");
  await expect(page.getByTestId("wing-rules-skin").locator("li")).toHaveCount(4); // the skin itself does not change
  await fromMenu(page, "more", "Drawings");
  await expect(page.getByTestId("wing-section").getByTestId("wing-cap-upper-front-spar-cap")).toBeAttached();
  await expect(page.getByTestId("wing-planform").locator("line.wing-change")).toHaveCount(1);
  await expect(page.getByTestId("wing-design")).toContainText("spar caps 1.13");
  await expect(page.getByTestId("wing-design")).toContainText("from root to 40 %; ");
  await zone.getByTestId("wing-spar_caps-zone-0-remove").click();
  await expect.poll(() => (sent.at(-1)?.wing?.spar_caps as Record<string, unknown> | undefined)?.zones).toBeUndefined();
  await caps.getByTestId("wing-remove-caps").click();
  await expect.poll(() => sent.at(-1)?.wing?.spar_caps).toBeUndefined();
  await expect(caps.getByTestId("wing-add-caps")).toBeVisible();
});

test("the margins use the material's B-basis strengths, each shown with its basis and its report's page, and test means are a choice labelled as such (ADR-0126)", async ({ page }) => {
  const MEANS = { ...ANSWER, report: { ...ANSWER.report, material: { ...ANSWER.report.material, strength_basis: "mean", dataset: "NCAMP 2019 · measured means", estimates: [] } } };
  const sent = await playWings(page, (body) => ({ status: 200, body: (body.wing?.material as Record<string, unknown> | undefined)?.strengths === "B-basis" ? ANSWER : MEANS }));
  await page.goto("/workspace/wing");
  const answer = page.getByTestId("wing-answer");
  await expect(answer).toContainText("on B-basis strengths");
  expect((sent[0].wing?.material as Record<string, unknown>).strengths).toBe("B-basis");
  const material = page.getByTestId("panel-wing-material");
  await material.locator("summary").click();
  await expect(page.getByTestId("wing-material-strengths")).toHaveValue("B-basis");
  const table = page.getByTestId("wing-strengths");
  await expect(table).toContainText("The margins use B-basis strengths, from Hexcel 8552 IM7 unidirectional prepreg");
  const f1t = table.locator("tr[data-role=F1t]");
  await expect(f1t).toContainText("Tension along the fibres");
  await expect(f1t).toContainText("2,228"); // 323.09 ksi in MPa
  await expect(f1t).toContainText("B-basis");
  await expect(f1t.getByRole("link", { name: "p. 35" })).toHaveAttribute("href", /NCP-RP-2009-028.*#page=35$/);
  await expect(table.locator("tr[data-role=F1c]")).toContainText("B-estimate");
  await expect(table.locator("tr[data-role=F1c]").getByRole("link", { name: "p. 46" })).toBeVisible();
  await expect(table).toContainText("Compression along the fibres and In-plane shear: B-estimates.");
  // test means: the file says nothing, and the answer says what they are
  await page.getByTestId("wing-material-strengths").selectOption("mean");
  await expect.poll(() => (sent.at(-1)?.wing?.material as Record<string, unknown>).strengths).toBeUndefined();
  await expect(answer).toContainText("on test-mean strengths, not design values");
  // another material offers its means only; coming back to IM7 / 8552 brings its B-basis strengths again
  await page.getByTestId("wing-material-library").selectOption("t650-5320-1");
  await expect(page.getByTestId("wing-material-strengths")).toHaveCount(0);
  await expect.poll(() => sent.at(-1)?.wing?.material).toEqual({ library: "t650-5320-1" });
  await page.getByTestId("wing-material-library").selectOption("im7-8552");
  await expect.poll(() => sent.at(-1)?.wing?.material).toEqual({ library: "im7-8552", strengths: "B-basis" });
});

test("the wing's chat answers from the wing's own numbers and pages, and previews a change that changes the wing only on Apply (ADR-0128)", async ({ page }) => {
  const sent = await playWings(page, (body) => ({ status: 200, body: body.wing?.spar_caps ? CAPS : ANSWER }));
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const chat = page.getByTestId("wing-chat");
  const box = chat.getByLabel("Message the wing assistant");
  const ask = async (message: string) => { await box.fill(message); await box.press("Enter"); return chat.getByTestId("wing-chat-answer").last(); };

  const rule = await ask("does my skin meet the 10% rule?");
  await expect(rule.getByTestId("wing-chat-heading")).toHaveText("No: the skin misses the 10 % rule");
  await expect(rule).toContainText("Skin: No plies at 90°");
  await expect(rule.locator("summary")).toHaveText("Why: Design rules, The 10 % rule"); // the page explains, the wing's rule judges
  expect(searched.at(-1)).toEqual({ question: "does my skin meet the 10% rule?", about: "wing", limit: 2 });
  const which = await ask("which part fails first");
  await expect(which.getByTestId("wing-chat-heading")).toHaveText("Upper skin first: +0.061");
  const crit = await ask("which failure criterion governs, and what is its value there?");
  await expect(crit.getByTestId("wing-chat-heading")).toHaveText("Maximum stress: strength ratio 1.592, upper skin");
  const load = await ask("what load does the wing fail at?");
  await expect(load.getByTestId("wing-chat-heading")).toHaveText("First ply failure at 1.592 × limit load");

  const refused = await ask("Add 2 0 plies to the spar caps from the root to 40% span");
  await expect(refused.getByRole("alert")).toHaveText("The wing has no spar caps: add them on the Layup step first."); // the engine's words alone
  await page.getByTestId("wing-spar_caps").getByTestId("wing-add-caps").click();
  await expect.poll(() => sent.at(-1)?.wing?.spar_caps).toBeTruthy();
  const previewed = await ask("Add 2 0 plies to the spar caps from the root to 40% span");
  await expect(previewed.getByTestId("wing-preview-words")).toHaveText(PREVIEW.words);
  await expect(previewed.getByTestId("wing-preview-basis")).toHaveText(/^Margins at ultimate load, on B-basis strengths\. Checked: the ply strength of the skins between the spars, the spar caps and the spar webs /);
  expect(changes.at(-1)?.change).toEqual({ action: "add_plies", part: "spar_caps", angle: 0, count: 2, start: 0, end: 0.4, placement: "beside" });
  const table = previewed.getByTestId("wing-preview-table");
  await expect(table.locator("tbody tr").first()).toContainText("Lowest margin");
  await expect(table.locator("tbody tr").first().locator("td").last()).toHaveAttribute("data-better", "true");
  expect(sent.at(-1)?.wing?.spar_caps).not.toHaveProperty("zones"); // nothing changes before Apply
  await previewed.getByTestId("wing-apply").click();
  await expect.poll(() => sent.at(-1)?.wing).toEqual(CAPS.wing); // the zone the change gives, worked at once
  await expect(previewed).toContainText("Applied as a new version");
  await expect(page.getByTestId("wing-spar_caps").getByTestId("wing-spar_caps-zone-0-end")).toHaveValue("40");
  const history = page.getByTestId("panel-wing-history");
  await history.locator("summary").click();
  const newest = page.getByTestId("wing-history").locator("li[data-by]").first();
  await expect(newest).toHaveAttribute("data-by", "assistant");
  await expect(newest).toContainText("the assistant: “Add 2 0 plies to the spar caps from the root to 40% span”");
  await expect(newest).toContainText("Spar cap zones along the span: blank → root to 40 % [0/0/0/45/-45/0]s");
});

test("words carried from the CAD page are asked once the wing's answer is in, so they are answered from it (ADR-0163)", async ({ page }) => {
  const sent = await playWings(page);
  // the engine's first answer is slow to come, as on a service just woken: played after the routes above, so it is asked first
  await page.route(/\/v1\/wings\/analyze$/, async (route) => { await new Promise((done) => setTimeout(done, 1500)); await route.fallback(); });
  // a wing project this browser keeps, and the words a first draft applied on the CAD page left for FEA (lib/handoff.ts)
  await page.addInitScript((wing) => {
    if (sessionStorage.getItem("seeded")) return;
    sessionStorage.setItem("seeded", "1");
    localStorage.setItem("anisotropy.wing.v1", JSON.stringify(wing));
    sessionStorage.setItem("composite-scope-handoff", JSON.stringify({ prompt: "in IM7/8552, check its margins", setUp: "" }));
  }, ANSWER.wing);
  await page.goto("/workspace/wing");
  const chat = page.getByTestId("wing-chat");
  await expect(chat.locator(".chat-user")).toHaveText(["in IM7/8552, check its margins"]);
  // before, they were answered while the answer was on its way: "The wing is being worked. Ask again once its answer is shown."
  await expect(chat.getByTestId("wing-chat-answer").last().getByTestId("wing-chat-heading")).toHaveText("Yes: passes the 34 cases run, at a factor of 1.5");
  await expect(chat).not.toContainText("The wing is being worked");
  expect(sent.length).toBeGreaterThan(0);
  expect(await page.evaluate(() => sessionStorage.getItem("composite-scope-handoff"))).toBeNull(); // read once
});

test("one change to try is asked in words: the engine's pick with its margins and mass, the others under Details, and Apply works the wing it gives (ADR-0165)", async ({ page }) => {
  const sent = await playWings(page, (body) => ({ status: 200, body: body.wing?.spar_caps ? CAPS : ANSWER }));
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  await page.getByTestId("wing-spar_caps").getByTestId("wing-add-caps").click();
  await expect.poll(() => sent.at(-1)?.wing?.spar_caps).toBeTruthy();
  const chat = page.getByTestId("wing-chat");
  const box = chat.getByLabel("Message the wing assistant");
  await box.fill("How far does the tip bend?"); // something said before, so the talk is longer than its column
  await box.press("Enter");
  await expect(chat.getByTestId("wing-chat-answer").last()).toBeVisible();
  await box.fill("what should I change?");
  await box.press("Enter");
  const card = chat.getByTestId("wing-suggestion");
  await expect(card.getByTestId("wing-chat-heading")).toHaveText("Add 2 0° plies to the spar caps from the root to 25 % span");
  await expect(card.getByTestId("wing-suggestion-margins")).toHaveText("Lowest margin +0.894 → +1.114 · 0.0513 kg added, one side");
  await expect(card.getByTestId("wing-suggestion-basis")).toHaveText("The most margin for the mass it adds, of the changes tried.");
  // the message is brought to the top of the column once its answer has grown it, so the answer
  // is read from its first line (before, the column stayed where it was when the message was sent, the answer and its Apply below it)
  await expect.poll(() => page.evaluate(() => {
    const message = [...document.querySelectorAll('[data-testid="wing-chat"] .chat-user')].at(-1)!;
    const column = message.closest(".wing-chat-scroll")!;
    // within a pixel of the 40 its style leaves above it: Firefox scrolls to a whole pixel, so a message at a fraction of one rests up to one off
    const top = message.getBoundingClientRect().top - column.getBoundingClientRect().top;
    return column.scrollTop > 0 ? (Math.abs(top - 40) <= 1 ? "at the top" : `${top} px down`) : "not scrolled";
  })).toBe("at the top");
  expect(suggested.at(-1)?.wing).toEqual(sent.at(-1)?.wing); // the wing as it stands, and nothing else
  await expect(card.getByTestId("wing-preview-words")).toHaveText(SUGGESTION.suggestion.words);
  await expect(card.getByTestId("wing-preview-table").locator("tbody tr").first().locator("td").last()).toHaveAttribute("data-better", "true");
  await card.locator("summary", { hasText: "Details" }).click();
  await expect(card).toContainText("Add 2 0° plies to the skin from the root to 25 % span: lowest margin +1.115, 0.0781 kg added.");
  expect(sent.at(-1)?.wing).not.toEqual(SUGGESTION.suggestion.wing); // nothing changes before Apply
  await card.getByTestId("wing-apply").click();
  await expect.poll(() => sent.at(-1)?.wing).toEqual(SUGGESTION.suggestion.wing); // the wing the engine changed, worked again
  await expect(card).toContainText("Applied as a new version");
});

test("a search for better designs offers the best 3 in their rank, previews the first, previews another on a tap, and Apply works the one shown (ADR-0209)", async ({ page }) => {
  const sent = await playWings(page);
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const chat = page.getByTestId("wing-chat");
  const box = chat.getByLabel("Message the wing assistant");
  await box.fill("Search for better designs");
  await box.press("Enter");
  const card = chat.getByTestId("wing-search");
  await expect(card.getByTestId("wing-chat-heading")).toHaveText("3 designs do better than yours");
  await expect(card.getByTestId("wing-search-basis")).toHaveText(SEARCH.ranked_by);
  const designs = card.getByTestId("wing-search-designs").locator("li");
  await expect(designs).toHaveCount(3);
  await expect(designs.first()).toHaveAttribute("data-picked", "true");
  await expect(card.getByTestId("wing-preview-words")).toHaveText(SEARCH.best[0].words.join(" "));
  await expect(card.getByTestId("wing-search-note")).toContainText("40 designs worked by hand in 3 rounds, at most 40; the bound stopped the search");
  expect(searched_designs.at(-1)?.wing).toEqual(sent.at(-1)?.wing); // the wing as it stands, and nothing else
  await designs.nth(1).getByTestId("wing-search-show").click();
  await expect(designs.nth(1)).toHaveAttribute("data-picked", "true");
  await expect(card.getByTestId("wing-preview-words")).toHaveText(SEARCH.best[1].words.join(" "));
  expect(sent.at(-1)?.wing).not.toEqual(SEARCH.best[1].design); // nothing changes before Apply
  await card.getByTestId("wing-apply").click();
  await expect.poll(() => sent.at(-1)?.wing).toEqual(SEARCH.best[1].design); // the design shown, worked again
});

test("the wing workspace names no tool, no machinery and no record, with every panel open, the shape built and the check made (ADR-0091, ADR-0118, ADR-0119)", async ({ page }) => {
  looks = LOOKS;
  await playWings(page);
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("card-verdict")).toBeVisible();
  const folded = page.locator("details.ws-panel:not([open]) > summary");
  while (await folded.count()) await folded.first().click(); // every folded panel opened, one at a time
  const download = page.waitForEvent("download");
  await page.getByTestId("wing-step").click();
  await download;
  await expect(page.getByTestId("wing-parts")).toBeVisible();
  await page.getByTestId("wing-fe-start").click();
  await expect(page.getByTestId("wing-fe-short")).toBeVisible(); // the check's headline in the card; its tables under Details (ADR-0134)
  const words = await page.evaluate(() => {
    const main = document.querySelector("main") ?? document.body;
    const attributes = [...main.querySelectorAll("[aria-label], [title], [placeholder]")]
      .flatMap((el) => ["aria-label", "title", "placeholder"].map((name) => el.getAttribute(name) ?? ""));
    const hrefs = [...main.querySelectorAll("a[href]")].map((a) => a.getAttribute("href") ?? "");
    return [document.title, main.textContent ?? "", ...attributes, ...hrefs].join("\n");
  });
  expect(bannedIn(words)).toEqual([]);
});

test("where the newest steps cannot be worked, an answer is said of the wing it was worked from (ADR-0128 amendment 5)", async ({ page }) => {
  await playWings(page, (body) => ((body.wing?.envelope as Record<string, unknown> | undefined)?.gross_weight === 27000
    ? { status: 422, body: { detail: "The wing is too heavy to be worked." } } : { status: 200, body: ANSWER }));
  await page.goto("/workspace/wing");
  const chat = page.getByTestId("wing-chat"), box = page.getByLabel("Message the wing assistant"), answers = chat.getByTestId("wing-chat-answer");
  const ask = async (message: string) => { const n = await answers.count(); await box.fill(message); await box.press("Enter"); await expect(answers).toHaveCount(n + 1); return answers.last(); };
  await expect(page.getByLabel("Gross weight")).toHaveCount(1);
  await page.waitForLoadState("networkidle");
  await expect(await ask("What is the lowest margin?")).not.toContainText("The steps have changed since");
  await page.getByTestId("wing-rail").locator("details").evaluateAll((all) => all.forEach((el) => { (el as HTMLDetailsElement).open = true; }));
  const weight = page.getByLabel("Gross weight");
  await weight.fill("27000");
  await weight.blur();
  await expect(page.getByText("The wing is too heavy to be worked.").first()).toBeVisible();
  const said = await ask("What is the lowest margin?");
  await expect(said).toContainText("The steps have changed since");
  await expect(said).not.toContainText("27000");
  await expect(said).not.toContainText("27,000");
});
