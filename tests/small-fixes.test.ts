// Which small fixes go to main together (ADR-0047 amendment 5): scripts/small-fixes.mjs.
import { test } from "node:test";
import assert from "node:assert/strict";
import { alone, group, LINES, MOST } from "../scripts/small-fixes.mjs";

const pull = (number: number, files: Record<string, number>, more: object = {}) =>
  ({ number, base: "main", draft: false, files: Object.entries(files).map(([filename, additions]) => ({ filename, additions, deletions: 0 })), ...more });

test("what goes alone", () => {
  assert.equal(alone(pull(1, { "lib/a.ts": 20, "docs/decisions/ADR-0001-a.md": 900, "changes/a.md": 1 })), null, "documents do not count");
  assert.equal(alone(pull(1, { "lib/a.ts": LINES - 1 })), null);
  assert.match(alone(pull(1, { "lib/a.ts": LINES }))!, /150 lines/);
  assert.match(alone(pull(1, { "fea/src/anisotropy_fea/shell.py": 1 }))!, /computes a result/);
  assert.equal(alone(pull(1, { "fea/tests/test_shell.py": 9 })), null, "a solver's test computes nothing a customer is given");
  for (const rule of ["AGENTS.md", ".github/workflows/tests.yml"]) assert.match(alone(pull(1, { [rule]: 1 }))!, /everything else goes by/);
  assert.equal(alone(pull(1, { "docs/agents/subagents/merge-desk.md": 300 })), null, "words");
  assert.match(alone(pull(1, { "lib/a.ts": 1 }, { draft: true }))!, /draft/);
  assert.match(alone(pull(1, { "lib/a.ts": 1 }, { base: "claude/x" }))!, /claude\/x/);
});

test("up to four go together, none with a file in common, in the order they came", () => {
  const { taken, left } = group([pull(1, { "a.ts": 1 }), pull(2, { "b.ts": 1 }), pull(3, { "a.ts": 1, "c.ts": 1 }), pull(4, { "engine/src/anisotropy_engine/clt.py": 1 }),
    pull(5, { "c.ts": 1 }), pull(6, { "d.ts": 1 }), pull(7, { "e.ts": 1 })]);
  assert.deepEqual(taken, [1, 2, 5, 6]);
  assert.equal(taken.length, MOST);
  assert.deepEqual(left.map(({ number }) => number), [3, 4, 7]);
  assert.match(left[0].why, /a\.ts, as #1/);
  assert.match(left[1].why, /alone/);
  assert.match(left[2].why, /next group/);
  assert.deepEqual(group([]).taken, []);
});
