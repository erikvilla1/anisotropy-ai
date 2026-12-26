// Main takes the result of a pull request's run only when that run passed every test on the very same content (ADR-0114 amendment 11).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { find, notPassed, proves, treeName } from "../scripts/ci-tested-tree.mjs";

const GREEN = { id: 7, path: ".github/workflows/tests.yml", event: "pull_request", status: "completed", conclusion: "success", repository: { id: 1 }, head_repository: { id: 1 }, html_url: "u" };
const NAME = "tested-abc";
const api = (runs: object[], name = NAME, more: object = {}) => {
  let asked = 0;
  return async (path: string) => path.startsWith("actions/artifacts") ? { artifacts: [{ name, expired: false, workflow_run: { id: 7 }, ...more }] } : runs[Math.min(asked++, runs.length - 1)];
};
const now = async () => {};

test("only a whole green run of this repository's own pull request counts", () => {
  assert.ok(proves(GREEN));
  assert.ok(proves({ ...GREEN, path: ".github/workflows/tests.yml@refs/pull/1/merge" }));
  for (const other of [{ path: ".github/workflows/other.yml" }, { event: "push" }, { event: "workflow_dispatch" }, { status: "in_progress", conclusion: null }, { conclusion: "failure" },
    { conclusion: "cancelled" }, { conclusion: "skipped" }, { head_repository: { id: 2 } }, { head_repository: null }, { repository: undefined, head_repository: undefined }])
    assert.equal(proves({ ...GREEN, ...other }), false, JSON.stringify(other));
  assert.equal(proves(undefined), false);
});

test("the run is found by the content's hash, waited for while it ends, and otherwise nothing is", async () => {
  assert.equal((await find(NAME, api([GREEN]), now))?.id, 7);
  assert.equal(await find(NAME, api([GREEN], "tested-other"), now), null, "another content's name");
  assert.equal(await find(NAME, api([GREEN], NAME, { expired: true }), now), null);
  assert.equal(await find(NAME, async () => ({ artifacts: [] }), now), null);
  assert.equal(await find(NAME, async () => ({}), now), null);
  const ending = { ...GREEN, status: "in_progress", conclusion: null };
  assert.equal((await find(NAME, api([ending, ending, GREEN]), now))?.id, 7);
  assert.equal(await find(NAME, api([ending]), now), null, "it does not wait for ever");
  assert.equal(await find(NAME, api([{ ...GREEN, conclusion: "failure" }]), now), null);
  await assert.rejects(find(NAME, async () => { throw new Error("503"); }, now)); // the script then says false, and everything runs
  assert.match(treeName(), /^tested-[0-9a-f]{40,64}$/);
});

test("no job of the Tests workflow is forgotten: each may be left out on main, and each must pass before its content counts as tested", () => {
  const jobs = readFileSync(".github/workflows/tests.yml", "utf8").split(/^jobs:$/m)[1].split(/^(?=  [\w-]+:$)/m).slice(1).map((text) => ({ name: text.match(/^  ([\w-]+):/)![1], text }));
  const tests = jobs.filter(({ name }) => name !== "same" && name !== "tested");
  assert.ok(tests.length >= 13);
  for (const { name, text } of tests) {
    assert.match(text, /^    needs: same$/m, name);
    assert.match(text, /^    if: \$\{\{ !cancelled\(\) && needs\.same\.outputs\.tested != 'true'/m, name);
  }
  const last = jobs.find(({ name }) => name === "tested")!.text;
  assert.deepEqual(last.match(/^    needs: \[(.*)\]$/m)![1].split(", ").sort(), tests.map(({ name }) => name).sort());
  assert.match(last, /^    if: \$\{\{ !cancelled\(\) && github\.event_name == 'pull_request' && github\.base_ref == 'main' \}\}$/m);
  assert.ok(last.includes("NEEDS: ${{ toJSON(needs) }}"));
  assert.equal(last.match(/if: steps\.tree\.outputs\.name != ''/g)?.length, 2, "nothing is left behind without a name");
});

test("content counts as tested only when every job passed, and `same`, which runs on main alone, is not one of them", () => {
  const all = (result: string) => ({ same: { result: "skipped" }, lint: { result: "success" }, fea: { result } });
  assert.deepEqual(notPassed(all("success")), []);
  for (const result of ["failure", "cancelled", "skipped"]) assert.deepEqual(notPassed(all(result)), [`fea ${result}`]);
  assert.equal(notPassed({}).length, 1);
  assert.equal(notPassed({ same: { result: "skipped" } }).length, 1);
});
