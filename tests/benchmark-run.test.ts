import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { BOX_LIMIT, markdown, PLAN_LIMIT, readReplies, readStatement, trimmed, type Transcript } from "../scripts/benchmark-run/transcript";
import { MAX_MESSAGE } from "../lib/studio-api";

// A benchmark's run through the product's own AI (ADR-0179): what the browser does is tried on GitHub with the real model; how a
// statement becomes a customer's messages, what a transcript keeps and how it reads are held here. No reference value is in the
// repository, so nothing here grades.

const STATEMENTS = "tests/benchmark-statements";

function folder(files: Record<string, string>): string {
  const dir = mkdtempSync(join(tmpdir(), "statement-"));
  for (const [name, text] of Object.entries(files)) writeFileSync(join(dir, name), text);
  return dir;
}

test("each statement in the repository is a customer's messages that the chat's box takes and the planner reads whole", () => {
  const ids = readdirSync(STATEMENTS, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name);
  assert.ok(ids.includes("B01-lekhnitskii-open-hole") && ids.includes("B03-pagano-cross-ply-plate"));
  for (const id of ids) {
    const statement = readStatement(join(STATEMENTS, id));
    assert.ok(statement.messages.length >= 1, id);
    for (const message of statement.messages) assert.ok([...message].length <= PLAN_LIMIT, `${id}: a message over ${PLAN_LIMIT} characters`);
    assert.deepEqual(statement.long, [], id);
  }
});

test("a statement with a STEP file starts on the part page with the file; one without starts in the start box, as a customer does", () => {
  const b01 = readStatement(join(STATEMENTS, "B01-lekhnitskii-open-hole"));
  assert.equal(b01.page, "/workspace/part");
  assert.equal(b01.step?.name, "plate-240x1440-hole6.step");
  assert.ok(b01.step!.bytes.subarray(0, 13).toString() === "ISO-10303-21;");
  assert.equal(b01.messages.length, 3);
  assert.match(b01.messages[0], /^I have a flat composite plate, 240 mm wide/);
  const b03 = readStatement(join(STATEMENTS, "B03-pagano-cross-ply-plate"));
  assert.equal(b03.page, "/workspace");
  assert.equal(b03.step, null);
  const b06 = readStatement(join(STATEMENTS, "B06-nasa-tailored-wing-box"));
  assert.equal(b06.page, "/workspace/part");
  assert.equal(b06.step?.name, "wing-box.step");
  assert.equal(b06.messages.length, 1, "B06 fits one message, so it is sent whole");
  assert.match(b06.messages[0], /^# A composite box under a load at one corner/);
});

test("the split adds no word: the messages joined are the frozen statement's text", () => {
  for (const id of ["B01-lekhnitskii-open-hole", "B03-pagano-cross-ply-plate", "B06-nasa-tailored-wing-box"]) {
    const raw = readFileSync(join(STATEMENTS, id, "statement.md"), "utf-8");
    const words = (text: string) => text.replace(/^\s*---\s*$/gm, "").split(/\s+/).filter(Boolean);
    assert.deepEqual(words(readStatement(join(STATEMENTS, id)).messages.join("\n\n")), words(raw), id);
  }
});

test("a statement's message may be as long as one message to the assistant (ADR-0144 amendment 4), so one that fits is sent whole", () => {
  assert.equal(BOX_LIMIT, MAX_MESSAGE);
  assert.equal(PLAN_LIMIT, MAX_MESSAGE);
});

test("the runner's answers follow the statement's messages, and a message the box would cut is refused before anything starts", () => {
  const dir = folder({ "statement.md": "First part.\n\n---\n\nSecond part.\n" });
  assert.deepEqual(readStatement(dir, ["  It is 10 mm thick. ", ""]).messages, ["First part.", "Second part.", "It is 10 mm thick."]);
  const long = folder({ "statement.md": "x".repeat(BOX_LIMIT + 1) });
  assert.throws(() => readStatement(long), new RegExp(`takes ${BOX_LIMIT}`));
  assert.deepEqual(readStatement(folder({ "statement.md": "y".repeat(PLAN_LIMIT) })).long, []); // the box and the planner take one size
  assert.throws(() => readStatement(folder({ "statement.md": "a", "a.step": "1", "b.stp": "2" })), /one at most/);
  assert.throws(() => readStatement(folder({ "statement.md": "a", "run.json": "{\"page\": \"https://example.com\"}" })), /path of the workspace/);
  assert.equal(readStatement(folder({ "statement.md": "a", "run.json": "{\"page\": \"/workspace/fea?for=coupon\"}" })).page, "/workspace/fea?for=coupon");
});

test("replies are a JSON list of strings, and nothing is no reply", () => {
  assert.deepEqual(readReplies(""), []);
  assert.deepEqual(readReplies(undefined), []);
  assert.deepEqual(readReplies("[\"10 mm\", \"yes\"]"), ["10 mm", "yes"]);
  assert.throws(() => readReplies("{\"a\": 1}"), /JSON list/);
  assert.throws(() => readReplies("[1]"), /JSON list/);
});

test("a transcript keeps the API's numbers and words but not a file's text or a drawing's thousands of points", () => {
  const cut = trimmed({ file_base64: "Q".repeat(5000), plan: { steps: [{ tool: "solve", line: "Solve it" }] }, points: Array.from({ length: 1000 }, (_, i) => i),
    sigma: 123.4 }, 4000, 400) as Record<string, unknown>;
  assert.match(cut.file_base64 as string, /^<5000 characters, sha256 [0-9a-f]{16}>$/);
  assert.deepEqual(cut.plan, { steps: [{ tool: "solve", line: "Solve it" }] });
  assert.equal((cut.points as unknown[]).length, 401);
  assert.equal((cut.points as unknown[]).at(-1), "<600 more of 1000>");
  assert.equal(cut.sigma, 123.4);
});

test("the transcript reads in order: each message sent, the AI's answer and plan card, then what an approval changed", () => {
  const card = { stage: "proposed", heading: "Plan · 2 steps", steps: [{ tool: "check", role: "Solver", state: "pending", line: "Check the setup" },
    { tool: "solve", role: "Solver", state: "pending", line: "Solve it" }], question: null, reason: null };
  const asked = { who: "customer" as const, text: "Solve it", folded: "", plan: null };
  const t: Transcript = { statement: "B00-example", commit: "abc1234", started: "2026-12-04T18:00:00Z", ended: "2026-12-04T18:10:00Z",
    stop: "every message sent and the page standing still", turns: [
      { n: 1, kind: "message", sent: "Solve it", seconds: 20, timedOut: false, page: "/workspace/part", outside: "",
        chat: [asked, { who: "assistant", text: "Plan · 2 steps", folded: "", plan: card }], screenshot: "screens/01-message.jpg" },
      { n: 2, kind: "approve", sent: "", seconds: 300, timedOut: false, page: "/workspace/part", outside: "Lowest strength ratio 9.441",
        chat: [asked, { who: "assistant", text: "Plan done", folded: "", plan: { ...card, stage: "approved", heading: "Plan done · 2 of 2 steps",
          steps: card.steps.map((s) => ({ ...s, state: "done" })) } }], screenshot: null },
    ] };
  const md = markdown(t);
  assert.ok(md.indexOf("> Solve it") < md.indexOf("Plan card (proposed)"));
  assert.ok(md.indexOf("Plan card (proposed)") < md.indexOf("## 2. Approve pressed"));
  assert.ok(md.indexOf("## 2. Approve pressed") < md.indexOf("Plan card (approved): Plan done · 2 of 2 steps"));
  assert.match(md, /- \[done\] Solver: Solve it/);
  assert.match(md, /Lowest strength ratio 9\.441/);
  assert.equal(md.match(/> Solve it/g)?.length, 1);
});

test("a STEP file dropped is a turn of its own, with what the page read of it", () => {
  const read = { who: "assistant" as const, text: "Plate, 1 walls\nA flat panel 1440 x 240 mm", folded: "", plan: null };
  const md = markdown({ statement: "B00-example", commit: "abc1234", started: "", ended: "", stop: "", turns: [
    { n: 1, kind: "file", sent: "plate.step", seconds: 2, timedOut: false, page: "/workspace/part", outside: "", chat: [read], screenshot: null }] });
  assert.match(md, /## 1\. File dropped: plate\.step \(2 s, \/workspace\/part\)/);
  assert.match(md, /A flat panel 1440 x 240 mm/);
  assert.doesNotMatch(md, /> plate\.step/);
});

test("a message typed in the workspace's start box is a turn of its own, with what the box said under it", () => {
  assert.equal(readStatement(folder({ "statement.md": "a" })).page, "/workspace");
  const asked = { who: "assistant" as const, text: "One question first\nHow thick is the plate?", folded: "", plan: null };
  const md = markdown({ statement: "B00-example", commit: "abc1234", started: "", ended: "", stop: "a question back: answer it in the next run's replies",
    turns: [{ n: 1, kind: "start", sent: "A square plate under a sine load", seconds: 9, timedOut: false, page: "/workspace", outside: "",
      chat: [asked], screenshot: null }] });
  assert.match(md, /## 1\. Typed in the start box \(9 s, \/workspace\)/);
  assert.match(md, /> A square plate under a sine load/);
  assert.match(md, /How thick is the plate\?/);
});
