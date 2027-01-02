import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { isDeepStrictEqual } from "node:util";
import { ALL_ROUTES, banks, faults, KINDS, modelAnswer, ORCHESTRATOR_ROUTES, PAGES, pageGap, PART_START_ROUTES, READING_ROUTES, REPORT_ROUTES, STUDY_ROUTES, STYLES, talk, VERIFICATION_ROUTES, type Bank, type Question } from "./assistant-questions/harness";

// The question banks of the assistant (ADR-0121), played against the page's own readers: who answers each question, and what the page
// says when no model reads it. A question of the results is answered from the stored results the browser tests use; a question a model
// reads is held here only to falling back honestly, and to the real model by `scripts/assistant-live.py`.

const all = banks();
const live = all.filter((bank) => !bank.waiting);
const MODEL_FALLBACK = new Set(["patterns", "unread"]);

/** Everything wrong with one question: its route with a model and without, and the page's answer. */
function problems(question: Question): string[] {
  const out: string[] = [];
  const withModel = talk(question, true);
  if (withModel.route !== question.route) out.push(`with a model it goes to ${withModel.route}, expected ${question.route}`);
  const without = talk(question, false);
  const expected = question.offline ?? (question.route === "model" ? null : question.route);
  if (expected !== null && without.route !== expected) out.push(`with no model it goes to ${without.route}, expected ${expected}`);
  if (expected === null && !MODEL_FALLBACK.has(without.route)) out.push(`with no model it goes to ${without.route}, not to the patterns or “Not a question I can read yet”`);
  // a question a model reads is held to its fallback only when the bank says what the fallback must hold, or for the rules every answer keeps
  out.push(...faults(question, without.said));
  return out;
}

test("every bank is well formed: its kinds, styles and pages are known, it names its records, and the files it watches exist", () => {
  assert.ok(all.length >= 10, "the banks are in tests/assistant-questions/");
  for (const bank of all) {
    assert.ok(bank.feature && bank.title && bank.records.length, `${bank.feature}: a feature, a title and its records`);
    for (const path of bank.watches) assert.ok(existsSync(path), `${bank.feature} watches ${path}, which does not exist`);
    for (const q of bank.questions) {
      const where = `${bank.feature}: “${q.ask}”`;
      assert.ok((KINDS as readonly string[]).includes(q.kind), `${where}: kind ${q.kind}`);
      assert.ok((STYLES as readonly string[]).includes(q.style), `${where}: style ${q.style}`);
      assert.ok((PAGES as readonly string[]).includes(q.page), `${where}: page ${q.page}`);
      // the orchestrator's calls, the Report agent's, the Verification agent's and the Optimization agent's study are routes of their own
      // banks only, until a page takes them (ADR-0191 amendment 1, ADR-0192, ADR-0221, ADR-0224 amendment 1)
      const routes: readonly string[] = bank.feature === "orchestrator" ? ORCHESTRATOR_ROUTES : bank.feature === "report" ? REPORT_ROUTES
        : bank.feature === "part-start" ? PART_START_ROUTES : bank.feature === "verification" ? VERIFICATION_ROUTES
        : bank.feature === "size-study" ? STUDY_ROUTES : bank.feature === "plate-reading" || bank.feature === "repair-reading" ? READING_ROUTES : ALL_ROUTES;
      assert.ok(routes.includes(q.route), `${where}: route ${q.route}`);
      if (q.offline) assert.ok((ALL_ROUTES as readonly string[]).includes(q.offline), `${where}: offline route ${q.offline}`);
      if (q.route === "model" && !bank.waiting) assert.ok(q.live || q.answer || q.offline || q.mcp, `${where}: a question a model reads says what the model should make of it`);
      // a part's page holds a part read from a STEP file and the setup a plan left on it (ADR-0172): a map of the fea library's public
      // parts, and a setup of the part page's fixtures made on that same map; no other page holds either
      // a part solved is a setup's fixture whose last poll holds the result (ADR-0121 amendment 17)
      if (q.past !== undefined) assert.ok(q.past === true && q.page === "part" && q.route === "plan", `${where}: past jobs are shown only to a plan on page part`);
      if (q.solved) assert.ok(q.setup && JSON.parse(readFileSync(`tests/fixtures/part-page/${q.setup}.json`, "utf8")).polls?.at(-1)?.result,
        `${where}: solved, but the setup ${q.setup} holds no solve that ended done`);
      if (q.clicked !== undefined) assert.ok(q.clicked.length > 0 && q.page === "part" && q.route === "plan", `${where}: places are clicked for a plan on page part`);
      if (q.page !== "part") assert.ok(q.part === undefined && q.setup === undefined && q.solved === undefined, `${where}: a part, a setup or a solve on page ${q.page}`);
      else {
        assert.ok(q.part && existsSync(`tests/fixtures/part-agent/${q.part}.json`), `${where}: part ${q.part}, not a map of tests/fixtures/part-agent/`);
        if (q.setup !== undefined) {
          const file = `tests/fixtures/part-page/${q.setup}.json`;
          assert.ok(existsSync(file), `${where}: setup ${q.setup}, not a fixture of tests/fixtures/part-page/`);
          assert.ok(isDeepStrictEqual(JSON.parse(readFileSync(file, "utf8")).read.map, JSON.parse(readFileSync(`tests/fixtures/part-agent/${q.part}.json`, "utf8"))),
            `${where}: the setup ${q.setup} was made on another part than ${q.part}`);
        }
      }
    }
  }
});

test("each bank asks enough, in enough ways: ten questions or more, two kinds, three styles and at least one typo", () => {
  for (const bank of live) {
    const kinds = new Set(bank.questions.map((q) => q.kind)), styles = new Set(bank.questions.map((q) => q.style));
    assert.ok(bank.questions.length >= 10, `${bank.feature}: ${bank.questions.length} questions, ten at least`);
    assert.ok(kinds.size >= 2, `${bank.feature}: kinds ${[...kinds].join(", ")}, two at least`);
    assert.ok(styles.size >= 3, `${bank.feature}: styles ${[...styles].join(", ")}, three at least`);
    assert.ok(styles.has("typo"), `${bank.feature}: no question typed with a typo`);
  }
});

test("every way the chat answers is asked at least once: a new route brings its questions", () => {
  const taken = new Set(live.flatMap((bank) => bank.questions.flatMap((q) => [q.route, ...(q.offline ? [q.offline] : [])])));
  const missing = ALL_ROUTES.filter((route) => !taken.has(route));
  assert.deepEqual(missing, [], `routes no question takes: ${missing.join(", ")}`);
});

for (const bank of live) {
  test(`${bank.title} (${bank.feature}): every question is answered as its bank says`, () => {
    const failed: string[] = [], closed: string[] = [];
    for (const question of bank.questions) {
      const found = problems(question);
      if (pageGap(question) && !found.length) closed.push(`“${question.ask}”: the gap “${question.gap}” is closed; take the mark off`);
      if (!pageGap(question) && found.length) failed.push(`“${question.ask}” (${question.page}): ${found.join("; ")}`);
    }
    assert.deepEqual([...failed, ...closed], [], `\n${[...failed, ...closed].join("\n")}`);
  });
}

test("a bank written before its feature says why it waits, and asks what a model must make of each question", () => {
  for (const bank of all.filter((b: Bank) => b.waiting)) {
    assert.ok(bank.waiting!.length > 20, `${bank.feature}: why it waits`);
    for (const q of bank.questions) assert.ok(q.live?.judge || q.live?.request || q.live?.proposals, `${bank.feature}: “${q.ask}” says what a good answer holds`);
  }
});

test("a factor of safety the scarf's plan counts is not drawn as “not counted” for the judge, and one it does not count is", () => {
  const question = all.find((bank) => bank.feature === "scarf")!.questions.find((q) => q.ask.includes("a factor of safety of 2"))!;
  const lines = (at: string[]) => modelAnswer(question, [{ reader: "scarf-plans", response: { kind: "scarf", state: "proposed", steps: [{ n: 1, role: "Report", tool: "answer", line: "Answer: the load" }], question: null, reason: null,
    unread: [{ quote: "with a factor of safety of 2", reason: "factor_stated", factor: { value: 2, at, compared: false } }] } }]).lines.join("\n");
  assert.doesNotMatch(lines(["safety.factor"]), /not counted/);
  assert.match(lines([]), /not counted/);
});
