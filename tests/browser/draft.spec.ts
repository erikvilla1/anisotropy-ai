import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import { openedInChat } from "./views";

// A first draft of a part from one sentence (ADR-0163): the start box sends a part and more to the API's draft, the template's CAD page
// shows the draft's changes over the part, Apply is the first approval, and FEA's assistant gets the words. The draft is played from the
// contract's fixtures (tests/fixtures/planner/draft-*.json); the wing's shape routes from the MCP server's fixture of the API's own answers.

type Preview = { name: string; changes: unknown[]; answer: { ok: boolean; shape: Record<string, unknown>; judged: unknown } };
const WING_SHAPE: { read: Record<string, unknown>; previews: Preview[] } = JSON.parse(readFileSync("mcp-server/tests/fixtures/wing-shape.json", "utf8"));
const ANSWER = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf8"));
const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
const plain = (changes: unknown) => JSON.stringify(changes, (key, value) => (key === "unit" && value === "m" ? undefined
  : typeof value === "string" && /^-?(?:\d+(?:\.\d+)?|\.\d+)$/.test(value) ? Number(value) : value));

const SENTENCE = "a wing with a 500 mm chord, carbon skin, check it at 4 g";
// what the API says beside this draft (ADR-0251), held to these words by api/tests/test_run_lists_draft.py
const ALSO = [
  "The wing's shape: half span 2 m, NACA 2412, spars at 25 % and 65 % of the chord, ribs every 0.5 m, the example's",
  "Skin: [0/45/-45/0]s on a core 6 mm thick (48 kg/m³, modulus 500 MPa, shear modulus 300 MPa, shear strength 1.5 MPa), the example's until set in FEA",
  "Spar webs: [45/-45/0/0]s, the example's until set in FEA",
  "Ribs: [45/-45]s, the example's until set in FEA",
  "Flight loads: gross weight 2700 N, load factors 3.8 and −1.52, altitudes 0 and 3000 m, equivalent airspeeds in m/s: stall with flaps 20, stall clean 23, cruise 50, dive 70, flutter 84, positive maneuver 44.8, negative maneuver 28.4, the example's until set in FEA",
  "Gusts: 15.24 m/s at cruise and 7.62 m/s at dive, lift slope 5 per radian on a wing area of 1.8 m², the example's until set in FEA",
  "Aileron from 1.2 to 1.9 m from the root: lift change 0.3 down and −0.3 up, moment change −0.06 and 0.06, 0.6667 of the load factor in a rolling pull-up, the example's until set in FEA",
  "Airfoil: aerodynamic center at 25 % of the chord, pitching moment coefficient −0.05, lift slope 6 per radian, the example's until set in FEA",
  "Ultimate factor 1.5, proof factor 1.25, judged by the maximum stress criterion, the example's until set in FEA",
  "Ply material IM7 / 8552 on its B-basis strengths, the example's until set in FEA",
];
const LIBRARY = [
  "IM7 / 8552, the library's (NCAMP 2019 · normalized means): E1 158.5 GPa, E2 8.963 GPa, G12 4.688 GPa, nu12 0.316; strengths F1t 2228 MPa, F1c 1504 MPa, F2t 52.33 MPa, F2c 251.3 MPa, F6 79.08 MPa (NCAMP 2019 · B-basis); 0.18288 mm a ply; density 1580 kg/m³",
];
const WET = "a wet wing with a 500 mm chord, carbon skin, check it at 4 g";
/** The contract's proposed draft, made for a chord the wing's fixture holds a preview of. */
function chordDraft() {
  const draft = planner("draft-proposed");
  const line = "Chord (m): 0.45 → 0.5 (500 mm)";
  draft.ask = SENTENCE;
  draft.steps[1] = { ...draft.steps[1], quote: "a 500 mm chord", line, change: { action: "set", size: "chord", value: "500", unit: "mm" } };
  draft.done = [line];
  draft.also_uses = [...ALSO.map((says) => ({ how: "example", says })), ...LIBRARY.map((says) => ({ how: "library", says }))];
  return draft;
}

/** The blank coupon as the CAD page starts its template, and its one preview: the API's own answers (tests/fixtures/cad, ADR-0148). */
type CouponPreview = { ok: boolean; done: string[]; refused: unknown[]; rows: { action: string; key: string; value: string }[]; shape: Record<string, unknown>; judged: unknown };
const BLANK: { read: unknown; previews: { changes: unknown[]; preview: CouponPreview }[] } = JSON.parse(readFileSync("tests/fixtures/cad/coupon-blank.json", "utf8"));
const SIZED = Object.fromEntries(BLANK.previews[0].preview.rows.filter((r) => r.action === "row").map((r) => [r.key, r.value]));
const DIGEST = "d".repeat(64);
const COUPON = "a coupon 250 long, 15 wide, 56 tabs, IM7/8552 [0/90]2s, pull it 1 mm";
/** The contract's proposed draft as the coupon's: the blank coupon's three sizes, as the fixture's preview makes them. */
function couponDraft() {
  const draft = planner("draft-proposed");
  const [length, width, tabs] = BLANK.previews[0].preview.done;
  draft.ask = COUPON;
  draft.steps = [
    { ...draft.steps[0], line: "Start from the coupon template", change: { template: "coupon", page: "coupon" } },
    ...BLANK.previews[0].changes.map((change, i) => ({ ...draft.steps[1], n: i + 2, quote: ["250 long", "15 wide", "56 tabs"][i], line: [length, width, tabs][i], change })),
    { ...draft.steps[2], n: 5, line: "In FEA: “IM7/8552 [0/90]2s, pull it 1 mm”", change: { words: "IM7/8552 [0/90]2s, pull it 1 mm" } },
  ];
  draft.done = [length, width, tabs];
  return draft;
}

type Api = { proposes: boolean; drafts: (ask: string) => unknown; asked: string[]; applied?: unknown[] };

async function api(page: Page, scenario: Api) {
  await page.route(/\/v1\/.*/, (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path === "/v1/wake") return json({ waking: false }, 202);
    if (path === "/v1/coupons" || (path === "/v1/projects" && request.method() === "GET")) return json([]);
    if (path === "/v1/workspace/shape") { // the blank coupon, or the coupon after the draft's sizes
      const { content } = request.postDataJSON() as { content: { form: Record<string, string> } };
      const sized = Object.entries(SIZED).every(([k, v]) => content.form[k] === v);
      return json(sized ? { ...BLANK.previews[0].preview.shape, judged: BLANK.previews[0].preview.judged } : BLANK.read);
    }
    if (path === "/v1/workspace/shape-changes") {
      const { changes } = request.postDataJSON() as { changes: unknown[] };
      const found = JSON.stringify(changes) === JSON.stringify(BLANK.previews[0].changes);
      return found ? json({ ...BLANK.previews[0].preview, digest: DIGEST }) : json({ detail: "no fixture for this change" }, 500);
    }
    const kept = /^\/v1\/projects\/([^/]+)$/.exec(path);
    if (kept && request.method() === "PUT") return json({ id: kept[1], ...(request.postDataJSON() as object), created_at: new Date().toISOString(), updated_at: new Date().toISOString(), jobs: [] }, 201);
    if (/^\/v1\/projects\/[^/]+\/versions$/.test(path)) return json(request.method() === "GET" ? [] : { ...(request.postDataJSON() as object), n: 1, at: new Date().toISOString(), run: null }, 201);
    if (path === "/v1/workspace/assistant") return json({ proposes: scenario.proposes, provider: "anthropic", model: "claude-stand-in" });
    if (path === "/v1/workspace/drafts") {
      const { ask } = request.postDataJSON() as { ask: string };
      scenario.asked.push(ask);
      return json(scenario.drafts(ask));
    }
    if (path === "/v1/wings/analyze") return json(ANSWER);
    if (path === "/v1/wings/shape-map") {
      const { wing } = request.postDataJSON() as { wing: { geometry: { chord: number } } };
      if (wing.geometry.chord === 0.45) return json(WING_SHAPE.read);
      const after = WING_SHAPE.previews.find((p) => p.name === "wider")!.answer;
      return json({ ...after.shape, judged: after.judged });
    }
    if (path === "/v1/wings/shape-changes") {
      const { changes } = request.postDataJSON() as { changes: unknown[] };
      const found = WING_SHAPE.previews.find((p) => plain(p.changes) === plain(changes));
      return found ? json(found.answer) : json({ detail: "no fixture for this change" }, 500);
    }
    return json({ detail: "not in this scenario" }, 404);
  });
}

async function startWith(page: Page, sentence: string) {
  await page.goto("/workspace");
  const box = page.getByRole("textbox", { name: "What do you want to work on?" });
  await box.fill(sentence);
  await box.press("Enter");
  return box;
}

test("a part and an analysis in one sentence is drafted: the wing's CAD page shows the draft over the wing, and Apply sends it to FEA with the words (ADR-0163)", async ({ page }) => {
  const scenario: Api = { proposes: true, drafts: () => chordDraft(), asked: [] };
  await api(page, scenario);
  await startWith(page, SENTENCE);
  await openedInChat(page, "cad/wing");
  expect(scenario.asked).toEqual([SENTENCE]);
  const chat = page.getByTestId("cad-chat");
  await expect(chat.locator(".chat-user")).toHaveText([SENTENCE]); // the sentence heads the talk, once
  await expect(chat.getByTestId("cad-draft-lines")).toHaveText(
    ["Start from the wing template", "Chord (m): 0.45 → 0.5 (500 mm)", "In FEA: “carbon skin, check it at 4 g”"].join(""));
  await expect(chat.getByTestId("cad-reply-change")).toContainText("Chord (m): 0.45 → 0.5 (500 mm)"); // shown over the wing, nothing applied yet
  await expect(page.getByTestId("cad-part")).toHaveAttribute("data-preview", "shown");
  await expect(page).toHaveURL(/\/workspace\/cad\/wing\/?$/);

  await chat.getByTestId("cad-chat-apply").click(); // the first approval: the shape
  await expect(page).toHaveURL(/\/workspace\/wing\/?$/);
  await expect(page.getByTestId("wing-chat").locator(".chat-user")).toHaveText([SENTENCE, "carbon skin, check it at 4 g"]); // the CAD page's talk goes on (ADR-0235), and FEA's assistant reads the words
  expect(scenario.asked).toHaveLength(1);
});

test("a first draft says which sizes are the example's and what the message says that it leaves out, before Apply (ADR-0251)", async ({ page }) => {
  await api(page, { proposes: true, drafts: () => ({ ...chordDraft(), ask: WET, not_used: ["wet"] }), asked: [] });
  await startWith(page, WET);
  await openedInChat(page, "cad/wing");
  const draft = page.getByTestId("cad-draft");
  await expect(draft.getByTestId("plan-not-used")).toHaveText("You said, and the draft does not useWet");
  await expect(draft.getByTestId("plan-also-uses").getByRole("heading")).toHaveText("The draft also has");
  await expect(draft.getByTestId("plan-also-uses").locator(":scope > ul > li")).toHaveText(ALSO.map((says) => says.replace(/\s/g, " ")));
  await expect(draft.getByTestId("plan-also-folded").locator("li")).toHaveCount(LIBRARY.length);
  await expect(draft.getByTestId("plan-check-message")).toBeVisible();
  await expect(page.getByTestId("cad-chat-apply")).toBeVisible();
  if (process.env.PLANNER_SHOTS) await page.screenshot({ path: `${process.env.PLANNER_SHOTS}/draft-run-lists.png` });
});

test("a question back is said under the start box and answered there; a refusal says why and opens the work without a draft on request (ADR-0163)", async ({ page }) => {
  const asked = planner("draft-question");
  const scenario: Api = { proposes: true, asked: [], drafts: (ask) => ask === "a 2 m wing, check it at 3 g" ? { ...asked, ask }
    : { ...asked, ask, state: "refused", question: null, reason: "The wing it makes: the aileron must lie between the root and the tip." } };
  await api(page, scenario);
  const box = await startWith(page, "a 2 m wing, check it at 3 g");
  const said = page.getByTestId("workspace-draft");
  await expect(said).toHaveAttribute("data-state", "question");
  await expect(said).toContainText("One question first");
  await expect(said).toContainText("Do you mean the span tip to tip or the half span?");
  await expect(page).toHaveURL(/\/workspace\/?(\?c=[^&]*)?$/);
  await expect(box).toHaveValue("");

  await box.fill("tip to tip");
  await box.press("Enter");
  await expect(said).toHaveAttribute("data-state", "refused");
  expect(scenario.asked).toEqual(["a 2 m wing, check it at 3 g", "a 2 m wing, check it at 3 g. tip to tip"]); // the answer goes with its sentence
  await expect(said).toContainText("No first draft for that");
  await expect(said).toContainText("the aileron must lie between the root and the tip");
  await said.getByTestId("workspace-draft-as-before").click();
  await openedInChat(page, "wing"); // as the start box opens a wing without a draft (ADR-0124)
  // with its words: the sentence and the answer to the question, for the wing's chat to read (ADR-0124 amendment 1)
  await expect(page.getByTestId("wing-chat").locator(".chat-user").last()).toHaveText("a 2 m wing, check it at 3 g. tip to tip");
});

test("with no model reading, the start box opens the work as before and asks for no draft (ADR-0163, ADR-0124)", async ({ page }) => {
  const scenario: Api = { proposes: false, asked: [], drafts: () => chordDraft() };
  await api(page, scenario);
  await startWith(page, SENTENCE);
  await openedInChat(page, "wing");
  expect(scenario.asked).toEqual([]);
  await expect(page.getByTestId("wing-chat").locator(".chat-user").first()).toHaveText(SENTENCE); // the words came with it (ADR-0124 amendment 1)
});

test("a coupon and its test in one sentence: the CAD page starts the coupon template, shows the draft's sizes over it, and Apply sends it to FEA with the words (ADR-0163)", async ({ page }) => {
  const scenario: Api = { proposes: true, drafts: () => couponDraft(), asked: [] };
  await api(page, scenario);
  await startWith(page, COUPON);
  await openedInChat(page, "cad");
  const chat = page.getByTestId("cad-chat");
  await expect(chat.locator(".chat-user")).toHaveText([COUPON]);
  await expect(chat.getByTestId("cad-draft-lines").locator("li")).toHaveText(["Start from the coupon template", ...BLANK.previews[0].preview.done,
    "In FEA: “IM7/8552 [0/90]2s, pull it 1 mm”"]);
  await expect(chat.getByTestId("cad-hello")).toHaveCount(0); // the draft starts the template: no question of which part
  await expect(chat.getByTestId("cad-reply-change").getByTestId("cad-reply-lines").locator("li")).toHaveText(BLANK.previews[0].preview.done);
  await expect(page.getByTestId("cad-rail")).toContainText("A coupon."); // the template started, its sizes shown over it and not applied yet

  await chat.getByTestId("cad-chat-apply").click();
  await expect(page).toHaveURL(/\/workspace\/fea\/?$/);
  // what was said in CAD comes along with the project (ADR-0235), then the words the draft sent
  await expect(page.getByTestId("coupon-chat").locator(".chat-user")).toHaveText([COUPON, "IM7/8552 [0/90]2s, pull it 1 mm"]);
  await expect(page.getByTestId("ws-rail").getByTestId("tension-screen")).toBeVisible(); // the same coupon, its sizes from CAD
});
