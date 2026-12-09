import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import * as modelVersions from "../lib/model-versions";
import { afterTurn, changesBetween, comparison, MAX_VERSIONS, readVersions, saidFor, seenChanged, setupKey, withResult, withRun, withVersion, writeVersions, type ModelVersion } from "../lib/model-versions";
import { blankForm, fieldByKey } from "../lib/studio-form";
import { emptyPlate } from "../lib/studio-plate";

const at = "2026-11-18T07:40:00.000Z";
const form = { ...blankForm(), library: "im7-8552", ply_1: "45", ply_2: "0", ply_3: "-45", ply_4: "90", symmetric: "yes", element_size: "2", date: "2026-11-18" };

test("a settled change is a version, numbered, saying what changed in the rows' own labels; no change adds none (ADR-0113)", () => {
  let list = withVersion([], form, emptyPlate(), "you", null, at);
  assert.equal(list.length, 1);
  assert.deepEqual(list[0].changes, ["The setup as it started"]);
  assert.equal(withVersion(list, { ...form, date: "2026-11-19" }, emptyPlate(), "you", null, at), list, "the date is not a change");
  list = withVersion(list, { ...form, element_size: "4" }, emptyPlate(), "assistant", "use 4 mm elements", at);
  assert.equal(list[1].n, 2);
  assert.equal(list[1].by, "assistant");
  assert.equal(list[1].why, "use 4 mm elements");
  assert.deepEqual(list[1].changes, [`${fieldByKey.element_size.label}: 2 → 4`]);
  // the plies as one layup, and a plate's lists as their sentences
  const plate = { ...emptyPlate(), supports: [{ region: "Edge-Left", dofs: [1, 2, 3], value: "" }] };
  const changes = changesBetween({ form, plate: emptyPlate() }, { form: { ...form, ply_1: "0", ply_2: "90", ply_3: "", ply_4: "" }, plate });
  assert.deepEqual(changes, ["Layup: [45/0/-45/90]s → [0/90]s", "Added: Edge-Left holds x, y, z"]);
});

test("the word on who makes a change is for the first change after it, timed when the change is seen: typing's timer does not take it, and a slow page keeps it (ADR-0113, ADR-0147)", () => {
  const before = setupKey({ ...form, width: "151" }, emptyPlate()), after = setupKey({ ...form, width: "150", length: "300" }, emptyPlate());
  const said = { by: "you" as const, why: "Read from panel.step", at: 1000, key: before };
  // the timer of the width typed just before fires on the setup the word was said on: no change of its own, and the word stays
  assert.deepEqual(saidFor(said, before, 1005, 6000, 1200), { by: "you", why: null, keep: true });
  assert.equal(seenChanged(said, before, 1005), said, "the setup it was said on is not its change");
  // the change it was said for is seen a moment after, and settles whenever the page has drawn it: seven seconds here
  const seen = seenChanged(said, after, 1020);
  assert.deepEqual(seen, { ...said, seen: 1020 });
  assert.equal(seenChanged(seen, setupKey({ ...form, width: "152" }, emptyPlate()), 5000), seen, "seen once");
  assert.deepEqual(saidFor(seen, after, 8200, 6000, 1200), { by: "you", why: "Read from panel.step", keep: false });
  assert.deepEqual(saidFor({ ...seen!, by: "assistant", why: "make it 300 long" }, after, 8200, 6000, 1200), { by: "assistant", why: "make it 300 long", keep: false });
  // a word said long before the change is not for it, on either setup; and with no word the change is the engineer's
  assert.deepEqual(saidFor(seenChanged(said, after, 7000), after, 8200, 6000, 1200), { by: "you", why: null, keep: false });
  assert.deepEqual(saidFor(said, after, 7000, 6000, 1200), { by: "you", why: null, keep: false });
  assert.deepEqual(saidFor(said, before, 7000, 6000, 1200), { by: "you", why: null, keep: false });
  assert.deepEqual(saidFor(null, after, 2300, 6000, 1200), { by: "you", why: null, keep: false });
  assert.equal(seenChanged(null, after, 2300), null);
  // what the hook does with these, moment by moment, is played on the hook itself in tests/versions-hook.test.ts
});

test("a word whose caller changed nothing is for no change: it is dropped when the page is next drawn, and is kept past a settle for one settling time only (ADR-0113 amendment 1)", () => {
  const before = setupKey(form, emptyPlate()), typed = setupKey({ ...form, length: "300" }, emptyPlate()), more = setupKey({ ...form, length: "3000" }, emptyPlate());
  const word = { by: "assistant" as const, why: "use IM7/8552", at: 0, key: before };
  // the page drawn after the word: still the setup it was said on, so its caller set nothing and the word is gone
  assert.equal(afterTurn(word, before, 4), null);
  assert.equal(afterTurn(null, before, 4), null);
  // drawn with another setup, it is the caller's change, seen then; drawn again later, it stays as it was seen
  assert.deepEqual(afterTurn(word, typed, 4), { ...word, seen: 4 });
  assert.deepEqual(afterTurn({ ...word, seen: 4 }, before, 900), { ...word, seen: 4 }, "a change seen and then undone is not looked for again");
  // with the word gone, the engineer's edit at 5.5 s that settles at 21.2 s is the engineer's
  assert.deepEqual(saidFor(afterTurn(word, before, 4), more, 21_200, 6000, 1200), { by: "you", why: null, keep: false });
  // a settle of the unchanged setup keeps a word only until its change has been looked for, and for one settling time: the timer of
  // a value typed just before it. A run started a moment later drops it, as before the amendment
  assert.equal(saidFor(word, before, 1000, 6000, 1200).keep, true);
  assert.equal(saidFor(word, before, 1200, 6000, 1200).keep, false);
  assert.equal(saidFor(word, before, 1300, 6000, 1200).keep, false);
  assert.equal(saidFor({ ...word, seen: 4 }, before, 500, 6000, 1200).keep, false, "its change was seen and is undone: the word is not left for another");
});

test("going back is a new version, nothing is overwritten, and the oldest go past the limit (ADR-0113)", () => {
  let list = withVersion([], form, emptyPlate(), "you", null, at);
  list = withVersion(list, { ...form, element_size: "4" }, emptyPlate(), "you", null, at);
  list = withVersion(list, list[0].form, list[0].plate, "you", "Back to version 1", at);
  assert.deepEqual(list.map((v) => v.n), [1, 2, 3]);
  assert.deepEqual(list[2].changes, [`${fieldByKey.element_size.label}: 4 → 2`]);
  for (let i = 0; i < MAX_VERSIONS + 5; i++) list = withVersion(list, { ...form, element_size: String(10 + i) }, emptyPlate(), "you", null, at);
  assert.equal(list.length, MAX_VERSIONS);
  assert.equal(list[list.length - 1].n, MAX_VERSIONS + 8);
});

test("a run marks the version it was made from, keeps its answer there, and two versions compare by setup and answer (ADR-0113)", () => {
  let list = withVersion([], form, emptyPlate(), "you", null, at);
  list = withRun(list, "job-1");
  list = withVersion(list, { ...form, element_size: "4" }, emptyPlate(), "you", null, at);
  list = withRun(withRun(list, "job-2"), "job-2");
  list = withResult(list, "job-1", { reaction: "16220 N", displacement: "1 mm", failure: "Holds, R = 1.033" });
  assert.deepEqual(list.map((v) => v.run?.job), ["job-1", "job-2"]);
  assert.equal(list[1].run?.result, null);
  const c = comparison(list[1], list[0]);
  assert.deepEqual(c.changes, [`${fieldByKey.element_size.label}: 2 → 4`]);
  assert.deepEqual(c.rows[0], ["First-ply failure", "Holds, R = 1.033", "not run"]);
});

test("versions are kept per project in this browser, and a blocked or odd store gives none (ADR-0113)", () => {
  const held = new Map<string, string>();
  const storage = { getItem: (k: string) => held.get(k) ?? null, setItem: (k: string, v: string) => void held.set(k, v) } as unknown as Storage;
  const list = withVersion([], form, emptyPlate(), "you", null, at);
  writeVersions(storage, "p1", list);
  assert.deepEqual(readVersions(storage, "p1"), list);
  assert.deepEqual(readVersions(storage, "p2"), []);
  held.set("anisotropy.versions.p3", "{not json");
  assert.deepEqual(readVersions(storage, "p3"), []);
  assert.deepEqual(readVersions(null, "p1"), []);
});

test("the server's versions are read in their shape only, and this browser's newer ones follow them, numbered after (ADR-0143)", async () => {
  const { mergeVersions, readServerVersions, runsToSend, unsent, versionUpload } = await import("../lib/model-versions");
  let local = withVersion([], form, emptyPlate(), "you", null, at);
  local = withVersion(local, { ...form, element_size: "4" }, emptyPlate(), "you", null, at);
  local = withRun(local, "job-4");
  const server = readServerVersions([
    { n: 7, at, by: "assistant", why: "clamp the bottom edge", changes: ["Added: Edge-Bottom holds x, y, z, rx, ry, rz"], form, plate: emptyPlate(), run: null },
    { n: 8, at, by: "you", why: null, changes: ["Element size (mm): 2 → 4"], form: { ...form, element_size: "4" }, plate: emptyPlate() },
    { n: "9", at, by: "you", why: null, changes: [], form, plate: emptyPlate() }, // not a version: left out
    { n: 10, at, by: "robot", why: null, changes: [], form, plate: emptyPlate() },
  ]);
  assert.deepEqual(server.map((v) => v.n), [7, 8]);
  assert.deepEqual(readServerVersions({ detail: "no" }), []);
  // the server holds this browser's last setup: nothing to send, and the run marked here is kept on the server's version until it hears of it
  assert.deepEqual(unsent(local, server), []);
  const merged = mergeVersions(server, local);
  assert.deepEqual(merged.map((v) => [v.n, v.by, v.run?.job ?? null]), [[7, "assistant", null], [8, "you", "job-4"]]);
  assert.deepEqual(runsToSend(server, merged), [{ n: 8, job: "job-4", result: null }]);
  // a change made here after the server's last is sent, and shown numbered after it
  local = withVersion(local, { ...form, element_size: "1" }, emptyPlate(), "you", null, at);
  assert.deepEqual(unsent(local, server).map((v) => v.form.element_size), ["1"]);
  assert.deepEqual(mergeVersions(server, local).map((v) => v.n), [7, 8, 9]);
  // a server with none takes every version this browser holds; a server whose last this browser never held takes the current setup only
  assert.equal(unsent(local, []).length, 3);
  assert.deepEqual(unsent(local, [{ ...server[0], form: { ...form, element_size: "9" } }]).map((v) => v.form.element_size), ["1"]);
  assert.deepEqual(Object.keys(versionUpload(local[0])).sort(), ["by", "changes", "form", "plate", "why"]);
});

test("a setup read back from the server, its keys in the database's order, is the same setup: nothing is sent again (ADR-0143)", async () => {
  const { mergeVersions, readServerVersions, unsent } = await import("../lib/model-versions");
  // the page writes a plate's lists as supports, loads, regions; the server keeps them as JSON and answers with its own order of keys
  const mine = { supports: [{ region: "Edge-Bottom", dofs: [1, 2, 3, 4, 5, 6], value: "" }], loads: [{ region: "Edge-Top", kind: "force" as const, dof: 2, total: "2000" }], regions: [] };
  const theirs = { loads: [{ dof: 2, kind: "force", total: "2000", region: "Edge-Top" }], regions: [], supports: [{ dofs: [1, 2, 3, 4, 5, 6], value: "", region: "Edge-Bottom" }] };
  assert.equal(setupKey(form, mine), setupKey(form, theirs as never));
  // a coupon's project too: its three empty lists come back in the database's order
  assert.equal(setupKey(form, { supports: [], loads: [], regions: [] }), setupKey(form, { loads: [], regions: [], supports: [] } as never));
  assert.notEqual(setupKey(form, mine), setupKey(form, { ...mine, supports: [] })); // a list that differs is still another setup
  assert.notEqual(setupKey(form, { ...mine, supports: [{ ...mine.supports[0], dofs: [2, 1, 3, 4, 5, 6] }] }), setupKey(form, mine)); // a list's own order is the setup's
  const local = withVersion([], form, mine, "assistant", "clamp the bottom edge", at);
  const server = readServerVersions([{ n: 3, at, by: "assistant", why: "clamp the bottom edge", changes: ["Edge-Bottom: fixed (encastre)"], form, plate: theirs }]);
  assert.deepEqual(unsent(local, server), []); // the server holds it: before, the last version was sent again without end
  assert.deepEqual(mergeVersions(server, local).map((v) => v.n), [3]);
  assert.equal(withVersion(server, form, mine, "you", null, at), server); // and the page's own copy of it is no new version
});

test("the page counts as one setup what the server does, a missing list read as empty: the shared fixture (ADR-0143)", () => {
  // api/tests/test_setup_tools.py holds the server's setup_key to the same file
  type Group = { name: string; setups: { form: Record<string, string>; plate?: unknown }[] };
  const held = JSON.parse(readFileSync("tests/fixtures/setup-tools/setup-keys.json", "utf8")) as { same: Group[]; different: Group[] };
  const keys = (group: Group) => new Set(group.setups.map((s) => setupKey(s.form, s.plate as never)));
  for (const group of held.same) assert.equal(keys(group).size, 1, group.name);
  for (const group of held.different) assert.equal(keys(group).size, group.setups.length, group.name);
  assert.deepEqual([held.same.length, held.different.length], [5, 3]);
  // the reviewer's case: another client kept the setup with no list of regions
  assert.equal(setupKey(form, { supports: [], loads: [] } as never), setupKey(form, emptyPlate()));
});

// The sending as components/studio/use-versions.ts makes it: each time the list it shows changes it sends again, and a sending that made
// a request sets the list anew from what the server holds. `rounds` is far more than any honest exchange needs.
async function sendings(shown: ModelVersion[], side: { list: ModelVersion[]; answered: Set<string> },
  api: { add(v: ModelVersion): Promise<unknown>; mark(run: { n: number; job: string }): Promise<unknown> }, rounds = 8): Promise<ModelVersion[]> {
  for (let round = 0; round < rounds; round++) {
    const sent = await modelVersions.sendToServer(shown, side, api);
    if (!sent) break;
    shown = modelVersions.mergeVersions(side.list, shown, side.answered);
  }
  return shown;
}
const kept = (n: number, setup: Record<string, string>, more: Partial<ModelVersion> = {}): ModelVersion =>
  ({ n, at: "2026-11-20T09:00:00.000Z", by: "you", why: null, changes: ["The setup as it started"], form: setup, plate: emptyPlate(), ...more });

test("an answer of the server's last again ends the send, whatever the page's own key makes of the two setups (ADR-0143)", async () => {
  // a key that disagrees on purpose: the server holds one width and says the page's other width is the same setup
  const theirs = kept(1, { ...form, width: "21" });
  const mine = withVersion([], { ...form, width: "20" }, emptyPlate(), "you", null, at);
  assert.notEqual(setupKey(mine[0].form, mine[0].plate), setupKey(theirs.form, theirs.plate));
  let posts = 0;
  const same = { add: async () => { posts += 1; return theirs; }, mark: async () => null };
  const side = { list: [theirs], answered: new Set<string>() };
  const shown = await sendings(mine, side, same);
  assert.equal(posts, 1, "sent once, and never again");
  assert.deepEqual(shown, [theirs]); // the server's last is the version: the history shows what the server holds
  assert.deepEqual(side.list, [theirs]);
  assert.deepEqual(modelVersions.unsent(mine, [theirs], side.answered), []);
  assert.deepEqual(modelVersions.unsent(mine, [theirs]), mine); // by the keys alone it would be sent again: the answer is what ends it

  // an answer that cannot be read ends the send too, with the server holding versions or none; it says nothing of what the server
  // holds, so the version stays in this browser (it was dropped from the history, and so from the browser's own copy, and never sent
  // again), is not sent again while the project is open, and is sent once more when the project is next opened
  for (const held of [[theirs], []]) {
    let unread = 0;
    const odd = { add: async () => { unread += 1; return { detail: "kept" }; }, mark: async () => null };
    const open = { list: held, answered: new Set<string>() };
    const still = await sendings(mine, open, odd);
    assert.equal(unread, 1);
    assert.deepEqual(still.map((v) => v.form.width), [...held.map((v) => v.form.width), "20"], "the version is still in the history");
    assert.equal(await modelVersions.sendToServer(still, open, odd), 0, "and is not sent again while the project is open");
    await sendings(still, { list: held, answered: new Set<string>() }, odd); // the project opened again
    assert.equal(unread, 2);
  }

  // a version made after it is another version and is sent, the same setup made again later included; each once
  const later = withVersion(shown, { ...form, width: "20" }, emptyPlate(), "you", null, "2026-11-21T08:00:00.000Z");
  assert.equal(later.length, 2);
  const again = await sendings(later, side, same);
  assert.equal(posts, 2);
  assert.deepEqual(again, [theirs]);

  // a send that fails is no answer: it is sent again by the next sending, and what was answered before the failure is kept
  const two = withVersion(withVersion([], form, emptyPlate(), "you", null, at), { ...form, element_size: "4" }, emptyPlate(), "you", null, at);
  const fresh = { list: [] as ModelVersion[], answered: new Set<string>() };
  let calls = 0;
  const failing = { add: async (v: ModelVersion) => { calls += 1; if (calls === 2) throw new Error("the network dropped"); return { ...v, n: fresh.list.length + 1 }; },
    mark: async () => null };
  await assert.rejects(modelVersions.sendToServer(two, fresh, failing), /the network dropped/);
  assert.deepEqual([fresh.list.length, fresh.answered.size], [1, 1]);
  assert.equal(await modelVersions.sendToServer(two, fresh, failing), 1); // the second alone
  assert.deepEqual([calls, fresh.list.map((v) => v.n)], [3, [1, 2]]);
  assert.equal(await modelVersions.sendToServer(two, fresh, failing), 0);
});

test("a run marked on a version is sent once, whatever the server answers (ADR-0143)", async () => {
  const theirs = kept(1, form);
  const mine = withRun(withVersion([], form, emptyPlate(), "you", null, at), "job-1");
  let marks = 0;
  const side = { list: [theirs], answered: new Set<string>() };
  await sendings(mine, side, { add: async () => theirs, mark: async () => { marks += 1; return { detail: "noted" }; } }); // an answer nobody reads
  assert.equal(marks, 1);
  // its answer, read later, is another thing to say and is sent once too
  const answered = withResult(mine, "job-1", { reaction: "1 N", displacement: "1 mm", failure: "holds" });
  await sendings(answered, side, { add: async () => theirs, mark: async () => { marks += 1; return { detail: "noted" }; } });
  assert.equal(marks, 2);
  // an answer that is read is kept on the server's list, as before
  const read = { list: [theirs], answered: new Set<string>() };
  await sendings(mine, read, { add: async () => theirs, mark: async (run) => ({ ...theirs, run: { job: run.job, result: null } }) });
  assert.equal(read.list[0].run?.job, "job-1");
});

test("a reason longer than the server keeps is cut at a word, so a long message never holds back the versions after it (ADR-0113 amendment 2)", async () => {
  const { versionUpload, whyKept, WHY_LIMIT } = await import("../lib/model-versions");
  const schemas = readFileSync("api/src/anisotropy_api/schemas.py", "utf8");
  const limit = /class ModelVersionInput[\s\S]*?why: [^\n]*max_length=(\d+)/.exec(schemas);
  assert.equal(Number(limit?.[1]), WHY_LIMIT, "the page's limit is the API's");
  assert.equal(whyKept(null), null);
  assert.equal(whyKept("set the width to 30 mm"), "set the width to 30 mm");
  const long = Array.from({ length: 120 }, (_, i) => `word${i}`).join(" ");
  const cut = whyKept(long)!;
  assert.ok(cut.length <= WHY_LIMIT, String(cut.length));
  assert.ok(cut.endsWith("…") && long.startsWith(cut.slice(0, -1)) && long[cut.length - 1] === " ", cut.slice(-20));
  assert.equal(whyKept("x".repeat(WHY_LIMIT + 50))!.length, WHY_LIMIT, "no space to cut at: cut at the limit");
  const version = { by: "engineer", why: long, changes: [], form, plate: emptyPlate() } as unknown as ModelVersion;
  assert.equal(versionUpload(version).why, cut);
});
