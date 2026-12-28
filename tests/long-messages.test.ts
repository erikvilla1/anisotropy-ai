/** The longest message a chat page takes is read at once, whatever it holds (ADR-0144 amendment 48). Two checks, which take in a new reader by themselves: every pattern that
 * the tests of the page's readers search a text with is tried on long repeated text, and so is every function of lib/ that takes one text. */
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";
import { statedLevels } from "../lib/stated-level";
import { talk, type Question } from "./assistant-questions/harness";
import { gapsShortened } from "../lib/message-text";
import { QUICK, SIZES, TEXTS as LONG } from "./support/long-texts.mjs";

const TEXTS = LONG as Record<string, string>;
// Both are the processor's time, with room for a slower machine. A pattern that tries every split never ends, and one whose time grows with the cube of the length takes minutes.
const TIME = 3000; // ms, for the longest message; most take under 50, and the most measured was about 1000
const PATTERN_TIME = 10000; // ms, for one pattern on all the long texts together; the most measured was 3100
const ANSWER_TIME = 2000; // ms, for a whole answer with one of the longest messages; the most measured was about 700

/** The tests that send the page's readers their messages. A reader with a test of its own is added here. */
const READERS = ["asked-factor", "asked-factor-plate", "asked-level", "asked-stress", "bolted-other-case", "cad-repair", "cad-shape", "cad-wing", "carried-words", "imported-model", "joint-chat", "joint-factor",
  "joint-other-case", "laminate-chat", "load-change", "load-questions", "load-steps", "numbers-left", "other-case", "part-chat", "part-start", "plan-kinds", "plan-route", "plate-loading", "repair-chat", "repair-level",
  "repair-safety", "result-failure", "result-question", "studio-chat", "way-asked", "way-pulled", "way-wing", "wing-chat", "work-intent"];

test("no pattern a reader uses is slow on a long repeated text", async () => {
  const out = mkdtempSync(path.join(tmpdir(), "patterns-")), seen = path.join(out, "seen"), files = readdirSync("tests");
  mkdirSync(seen);
  const queue = READERS.map((name) => `${name}.test.ts`);
  assert.deepEqual(queue.filter((name) => !files.includes(name)), []);
  const run = (file: string) => new Promise<void>((done) => execFile(process.execPath, ["--import", "tsx", "--import", pathToFileURL(path.resolve("tests/support/keep-patterns.mjs")).href, `tests/${file}`],
    { env: { ...process.env, PATTERNS_OUT: out, PATTERNS_SEEN: seen, PATTERNS_MS: String(PATTERN_TIME), NODE_TEST_CONTEXT: undefined, NODE_OPTIONS: "" }, maxBuffer: 1 << 28 }, () => done())); // whether the file's own tests pass is its own run's to say
  await Promise.all([0, 1, 2, 3].map(async () => { for (let file = queue.shift(); file; file = queue.shift()) await run(file); }));
  const found = readdirSync(out).filter((name) => name.endsWith(".json")).map((name) => JSON.parse(readFileSync(path.join(out, name), "utf8")) as { tried: number; slow: { at: string; text: string; source: string }[] });
  rmSync(out, { recursive: true });
  assert.ok(found.reduce((sum, one) => sum + one.tried, 0) > 1500, "the readers' tests were not run, or their patterns not kept");
  assert.deepEqual(found.flatMap((one) => one.slow), [], "a pattern takes too long on a long message: two parts of it can take the same characters, so that every split is tried");
});

/** The names a reader's text has. */
const A_TEXT = /^export function (\w+)\((?:message|sentence|text|question|said|words|ask|asked|typed|input|statement)\w*: string(?:, \w+(?:\?:|: \w+ =| = )[^)]*)?\)/gm;

test("every reader of one text reads the longest message at once", async () => {
  const slow: string[] = [];
  let read = 0;
  for (const file of readdirSync("lib").filter((name) => name.endsWith(".ts"))) {
    const names = [...readFileSync(path.join("lib", file), "utf8").matchAll(A_TEXT)].map((m) => m[1]);
    if (!names.length) continue;
    const module = await import(pathToFileURL(path.resolve("lib", file)).href) as Record<string, (text: string) => unknown>;
    for (const name of names) {
      read += 1;
      for (const [what, long] of Object.entries(TEXTS)) for (const size of SIZES) {
        const text = `The bond carries 140 N/mm of shear. What is ${long.slice(0, size)} the load here?`, from = process.cpuUsage().user;
        module[name](text);
        const took = (process.cpuUsage().user - from) / 1000;
        if (took > TIME) { slow.push(`${file} ${name}: ${Math.round(took)} ms for ${size} characters of ${what}`); break; }
        if (size > SIZES[0] && took < QUICK) break;
      }
    }
  }
  assert.ok(read > 60, `only ${read} readers were found`);
  assert.deepEqual(slow, []);
});

test("a row of loads or of multiples said earlier is told back, however long it is", () => {
  for (const count of [2, 3, 5, 6, 7, 8, 12, 25, 40]) for (const between of ["/", "-", " / ", " to "]) for (const step of [10, 0.35]) {
    const row = Array.from({ length: count }, (_, i) => String(Math.round((i + 1) * step * 100) / 100)).join(between);
    for (const said of [`It must take ${row} kN.`, `Check it at ${row} tonnes.`, `It needs ${row} times the load.`]) assert.equal(statedLevels("Does it hold?", [said]).length, 1, said);
  }
});

test("a whole answer is quick beside a long message, in the question or said before it", () => { // one answer asks its readers many times, so each being quick is not enough
  const once = (page: string, ask: string, before: string[]) => { const from = process.cpuUsage().user; talk({ page, ask, after: before, kind: "yes-no", style: "plain", route: "plan" } as Question, true); return (process.cpuUsage().user - from) / 1000; };
  const answer = (page: string, ask: string, before: string[]) => { const took = once(page, ask, before); return took > ANSWER_TIME ? Math.min(took, once(page, ask, before)) : took; }; // a slow one is asked twice: the machine may have been busy
  const slow: string[] = [];
  for (const page of ["results", "plate-results", "wing-solved", "repair-solved"]) {
    answer(page, "Does it hold?", ["It must take 20 kN."]); // the patterns are made on the first one
    for (const [what, long] of Object.entries(TEXTS)) {
      const typed = gapsShortened(long); // as the page sends it
      const asked = answer(page, `${typed} Does it hold?`.slice(-5990), []), before = answer(page, "Does it hold?", [typed]), three = answer(page, "Does it hold?", [typed, `${typed}1`, `${typed}2`]);
      if (Math.max(asked, before) > ANSWER_TIME || three > 3 * ANSWER_TIME) slow.push(`${page}: ${Math.round(asked)} ms asked with, ${Math.round(before)} after one and ${Math.round(three)} after three of ${what}`);
    }
  }
  assert.deepEqual(slow, []);
});
