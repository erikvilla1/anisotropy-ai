// The reminder that a session's thread has grown long (scripts/thread-size.py): the size is the last request's, a helper's is not
// counted, and the hook speaks once at the limit and once for each step after it.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const row = (read: number, extra: object = {}) => JSON.stringify({ message: { usage: { input_tokens: 10, cache_read_input_tokens: read, cache_creation_input_tokens: 90, output_tokens: 5 } }, ...extra });
const run = (args: string[], input = "") => execFileSync("python3", ["scripts/thread-size.py", ...args], { encoding: "utf8", input });

test("a thread's size is its own last request's, whatever a helper used after it", () => {
  const at = join(mkdtempSync(join(tmpdir(), "thread-size-")), "t.jsonl");
  writeFileSync(at, [row(400_000), row(119_900), row(300_000, { isSidechain: true }), "not json with \"usage\""].join("\n"));
  assert.match(run(["--transcript", at]), /about 120,000 tokens; a fresh start is due at 200,000/);
});

test("the hook is silent under the limit, speaks once at it and again after a step, and never fails", () => {
  const at = join(mkdtempSync(join(tmpdir(), "thread-size-")), "t.jsonl");
  const hook = (read: number) => {
    writeFileSync(at, row(read));
    return run(["--hook"], JSON.stringify({ transcript_path: at, hook_event_name: "PostToolUse" }));
  };
  assert.equal(hook(150_000), "");
  const first = JSON.parse(hook(210_000));
  assert.equal(first.hookSpecificOutput.hookEventName, "PostToolUse");
  assert.match(first.hookSpecificOutput.additionalContext, /handoff note/);
  assert.equal(hook(230_000), "");
  assert.notEqual(hook(260_000), "");
  assert.equal(hook(90_000), "", "the thread was summarised");
  assert.notEqual(hook(205_000), "", "and has grown again");
  assert.equal(run(["--hook"], "{}"), "");
  assert.equal(run(["--hook"], ""), "");
});
