import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { causeOf, faultList, faultsOf, summaryOf } from "../scripts/batch/faults";
import { askedBack, jobsOf, judge, shows, type Judged } from "../scripts/batch/judge";
import { missedOf, parseProblems, readProblems, type Problem } from "../scripts/batch/problem";
import { AT_ONCE_MOST, atOnce, options, personOf, runName, wakeSolvers } from "../scripts/batch/run";
import { BATCH_HEADER, carried, carries, type Call, type Said, type Turn, type Visit } from "../scripts/batch/visit";
import { SOLVER_POOL } from "../worker/solver-queue";

// A set of problems solved at once (ADR-0241). What opens the pages is tried on a private copy of the site; what reads a set, marks a
// problem and groups the faults is held here.

const JOB = "ea89b830-c34a-4fe5-be0f-b27e38b1bf0a";
const says = (text: string, more: Partial<Said> = {}): Said => ({ who: "assistant", text, folded: "", question: false, trouble: false, ...more });
const turn = (more: Partial<Turn> = {}): Turn => ({ kind: "say", sent: "run", from: 8, to: 20, still: true, path: "/workspace/fea", chat: [], notes: [], page: "", ...more });
const call = (at: number, more: Partial<Call> = {}): Call => ({ at, ms: 100, method: "GET", path: `/v1/coupon-jobs/${JOB}`, status: 200, body: null, answer: null, ...more });
const job = (at: number, state: string, message: string | null = null) => call(at, { answer: JSON.stringify({ job_id: JOB, state, message }) });
const visited = (more: Partial<Visit> = {}): Visit => ({ id: "p", person: "b1-01", began: "2026-12-26T00:00:00Z", seconds: 60, stop: "still", turns: [turn()], calls: [], pageErrors: [], ...more });
const problem = (more: Partial<Problem> = {}): Problem => ({ id: "p", statement: "words", ...more });
const solved = [job(10, "queued", "queued"), job(14, "running"), job(40, "done")];

test("a set is read from a list or from lines, and every fault of the file is said at once", () => {
  assert.equal(parseProblems('[{"id":"a","statement":"x"},{"id":"b","open":"/workspace/repair"}]').length, 2);
  assert.equal(parseProblems('{"id":"a","statement":"x"}\n\n{"id":"b","statement":"y"}\n').length, 2);
  assert.throws(() => parseProblems('[{"id":"a"},{"id":"a","statement":"x","open":"https://other.example"},{"id":"c","statement":"x","expect":[{"value":"12"}]}]'),
    (e: Error) => /a: it needs a statement/.test(e.message) && /used twice/.test(e.message) && /open is a page/.test(e.message) && /c: expect is a list/.test(e.message));
  assert.throws(() => parseProblems(`[{"id":"a","statement":"${"x".repeat(20_000)}"}]`), /the chat's box takes/);
  assert.throws(() => parseProblems("[]"), /no problem/);
});

test("a sealed problem never goes into a set, whether its folder, its file, its id or its own mark says so", () => {
  const dir = mkdtempSync(join(tmpdir(), "batch-"));
  mkdirSync(join(dir, "sealed-test"));
  for (const path of [join(dir, "sealed-test", "set.json"), join(dir, "held-back.json")]) {
    writeFileSync(path, '[{"id":"a","statement":"x"}]');
    assert.throws(() => readProblems(path), /sealed/);
  }
  assert.throws(() => parseProblems('[{"id":"a","statement":"x","sealed":true}]'), /sealed problem is never/);
  assert.throws(() => parseProblems('[{"id":"sealed-3","statement":"x"}]'), /sealed problem is never/);
});

test("the set the repository holds for a free run can be read, and is twenty problems of every kind it names", () => {
  const set = readProblems("scripts/batch/free-set.json");
  assert.equal(set.length, 20);
  assert.deepEqual([...new Set(set.map((p) => p.kind))].sort(), ["coupon", "joint", "plate", "repair", "wing"]);
});

test("a value is looked for beside its words and with its unit, within what the problem allows", () => {
  const page = "Largest shear, by hand\n12.65 MPa\nThe adhesive reaches its elastic limit at 237.1 N/mm.\nReaction\n10,000 N\nMoment −3.2e4 N·mm";
  assert.deepEqual(shows(page, { near: "largest shear", value: 12.7, unit: "MPa" }), { met: true, instead: null });
  assert.deepEqual(shows(page, { near: "largest shear", value: 14, unit: "MPa" }), { met: false, instead: 12.65 });
  assert.equal(shows(page, { near: "largest shear", value: 14, unit: "MPa", within: 12 }).met, true);
  assert.equal(shows(page, { value: 10000, unit: "N" }).met, true);
  assert.equal(shows(page, { value: 237.1, unit: "N" }).met, false, "N/mm is another unit than N");
  assert.equal(shows(page, { value: -32000, unit: "N·mm" }).met, true);
  assert.deepEqual(shows(page, { near: "buckling", value: 1 }), { met: false, instead: null });
});

test("a problem is right when every value stands on the page, wrong with what it shows instead, and only answered when none was named", () => {
  const seen = visited({ calls: solved, turns: [turn({ chat: [says("Results\nReaction\n10000 N")] })] });
  assert.equal(judge(problem({ expect: [{ near: "Reaction", value: 10000, unit: "N" }] }), seen).mark, "right");
  const wrong = judge(problem({ expect: [{ near: "Reaction", value: 9000, unit: "N" }] }), seen);
  assert.deepEqual([wrong.mark, wrong.step, wrong.why], ["wrong", "the answer", "it shows 10000 for Reaction 9000 N."]);
  assert.equal(judge(problem(), seen).mark, "answered");
  assert.equal(judge(problem(), visited({ turns: [turn({ chat: [says("Not read\n\nSentences can't be read here right now.")] })] })).step, "reading the problem");
});

test("a question back is told from an answer: the plan's, a field to fill, or the start page still choosing", () => {
  assert.equal(askedBack(turn({ chat: [says("The load isn't said. Which one?", { question: true })] })), "The load isn't said. Which one?");
  assert.match(askedBack(turn({ chat: [says("1 thing to fix before running\n\n1 of 13 checks passed.\n\nGeometry defined: Tab length (mm): required")] })) ?? "", /Tab length/);
  assert.equal(askedBack(turn({ chat: [says("Which units first?\n\nPick the system")] })), "Which units first? · Pick the system");
  assert.equal(askedBack(turn({ path: "/workspace", notes: ["Which section should take this?\n\nFEA"] })), "Which section should take this? · FEA");
  assert.equal(askedBack(turn({ chat: [says("Results\nReaction\n10000 N")] })), null);
  const checked = judge(problem(), visited({ calls: [call(9, { method: "POST", path: "/v1/coupon-jobs/check" })], turns: [turn({ chat: [says("2 things to fix before running\n\nx")] })] }));
  assert.deepEqual([checked.mark, checked.step], ["asked back", "checking the setup"]);
});

test("a crash says the step it stopped at: the page, a solver never given, a solve that ended badly, the site's own failure", () => {
  const at = (more: Partial<Visit>) => { const j = judge(problem({ expect: [{ value: 5 }] }), visited(more)); return [j.mark, j.step]; };
  assert.deepEqual(at({ stop: "broke", error: "no chat box", turns: [] }), ["crashed", "opening the page"]);
  assert.deepEqual(at({ stop: "time", calls: [job(10, "queued")] }), ["crashed", "waiting for a solver"]);
  assert.deepEqual(at({ stop: "time", calls: [job(10, "queued"), job(12, "running")] }), ["crashed", "solving"]);
  assert.deepEqual(at({ calls: [job(10, "queued"), job(30, "refused", "The mesh could not be made")] }), ["crashed", "solving"]);
  assert.deepEqual(at({ calls: [call(9, { method: "POST", path: "/v1/coupon-jobs/check", status: 503 })] }), ["crashed", "checking the setup"]);
  assert.deepEqual(at({ calls: [call(9, { status: 404 })] }), ["wrong", "reading the problem"], "a refusal in words is no crash");
});

test("the wait for a solver, the AI's rate limit and a repair cut off by its time are reported whatever the mark", () => {
  const waited = jobsOf([job(10, "queued"), job(80, "queued"), job(95, "running"), job(99, "done")]);
  assert.equal(Math.round((waited[0].taken ?? 0) - waited[0].asked), 85);
  const j = judge(problem({ expect: [{ value: 7 }] }), visited({ turns: [turn({ page: "7" })], calls: [job(10, "queued"), job(95, "running"), job(99, "done"),
    call(5, { answer: '{"reason":"the model is rate limited; the template\'s prose stands"}' }), call(99, { answer: '{"report":{"ended":"time"}}' })] }));
  assert.equal(j.mark, "right");
  assert.match(readFileSync("lib/repair.ts", "utf8"), /reached the time it is given/, "the page's words for a solve that ran out of time");
  assert.deepEqual(j.notes.map((n) => n.split(" ").slice(0, 4).join(" ")), ["The AI's rate limit", "It waited 85 s", "A solve reached the"]);
});

const judged = (id: string, more: Partial<Judged> = {}): Judged => ({ id, kind: "repair", mark: "right", step: null, why: null, notes: [], seconds: 50, waited: 3, solves: 1, picture: null, ...more });

test("problems that failed the same way are one fault, whatever their numbers, the commonest first", () => {
  const tab = (id: string, n: number) => judged(id, { mark: "asked back", step: "checking the setup", why: `${n} things to fix: "Tab length" ${n * 10} mm` });
  const results = [judged("a"), judged("b", { mark: "crashed", step: "solving", why: "The mesh could not be made" }), tab("c", 1), tab("d", 2), judged("e", { waited: null, notes: ["It waited 85 s for a solver"] })];
  assert.equal(causeOf(results[2]), causeOf(results[3]));
  assert.deepEqual(faultsOf(results).map((f) => f.problems), [["c", "d"], ["b"]]);
  const summary = summaryOf(results, 130);
  assert.deepEqual([summary.marks.right, summary.finished, summary.longestWait, summary.slowest], [2, 4, 3, 50]);
  const list = faultList("Set", results, 130);
  assert.match(list, /5 problems: 2 right, 2 asked back, 1 crashed/);
  assert.match(list, /1\. \*\*Asked back, checking the setup\*\* \(2: c, d\)/);
  assert.match(list, /- e: It waited 85 s/);
});

test("a rerun asks the misses alone, and a problem new to the file", () => {
  const all = ["a", "b", "c", "d"].map((id) => problem({ id }));
  assert.deepEqual(missedOf(all, [judged("a"), judged("b", { mark: "wrong" }), judged("c", { mark: "answered" })]).map((p) => p.id), ["b", "d"]);
});

test("a set never takes the solvers left to the people on the site, and its size is a setting", async () => {
  assert.equal(AT_ONCE_MOST, SOLVER_POOL - 10);
  assert.equal(options(["--problems", "set.json"]).atOnce, 20);
  assert.throws(() => options(["--problems", "set.json", "--at-once", String(AT_ONCE_MOST + 1)]), /at-once is a whole number from 1/);
  assert.throws(() => options(["--at-once", "5"]), /--problems/);
  assert.throws(() => options(["--problems", "x", "--dry"]), /not understood/);
  let now = 0, most = 0;
  const done = await atOnce([1, 2, 3, 4, 5], 2, async (n) => { most = Math.max(most, ++now); await new Promise((r) => setTimeout(r, 5)); now -= 1; return n * 2; });
  assert.deepEqual([done, most], [[2, 4, 6, 8, 10], 2]);
});

test("each problem's made-up person has a name the API takes, in the header it reads", () => {
  const access = readFileSync("api/src/anisotropy_api/access.py", "utf8");
  assert.equal(/^BATCH_HEADER = "(.*)"$/m.exec(access)?.[1].toLowerCase(), BATCH_HEADER);
  const taken = new RegExp(`^${/_BATCH_PERSON = re\.compile\(r"(.*)"\)/.exec(access)?.[1]}$`);
  assert.match(personOf(runName(), 0), taken);
  assert.match(personOf(runName(), 99), taken);
});

test("on the live site every request carries the service token, the API's the made-up person too, and the token never goes on to the bucket", () => {
  // Access gives the token no cookie on anisotropy.dev (ADR-0114 amendment 6): the first set there stopped at opening the page (ADR-0241 amendment 1)
  const token = { "cf-access-client-id": "id", "cf-access-client-secret": "secret" }, live = { token, headers: {}, ai: false }, sent = { accept: "*/*" };
  assert.ok(carries(live, "/workspace") && carries(live, "/_next/static/chunk.js") && carries(live, "/api/v1/projects"));
  assert.deepEqual(carried(live, "run7-01", "/workspace", sent), { headers: { ...sent, ...token }, apart: false });
  const api = carried(live, "run7-01", "/api/v1/coupon-jobs", sent);
  assert.deepEqual(api, { headers: { ...sent, ...token, [BATCH_HEADER]: "run7-01", "x-anisotropy-model-calls": "off" }, apart: false });
  assert.equal(carried({ ...live, ai: true }, "run7-01", "/api/v1/coupon-jobs", sent).headers["x-anisotropy-model-calls"], undefined);
  assert.equal(carried(live, "run7-01", "/api/v1/coupon-jobs/3f/files/fields", sent).apart, true);
  // a private copy: its own sign-in on the API's requests alone, its pages untouched, a file followed by the page itself
  const copy = { token: {}, headers: { "cf-access-jwt-assertion": "jwt" }, ai: false };
  assert.ok(!carries(copy, "/workspace") && carries(copy, "/api/v1/projects"));
  const file = carried(copy, "run7-01", "/api/v1/coupon-jobs/3f/files/fields", sent);
  assert.equal(file.apart, false);
  assert.equal(file.headers["cf-access-jwt-assertion"], "jwt");
});

test("a set wakes its solvers before its first problem and begins with those that are ready when the wait is over (ADR-0241 amendment 2)", async () => {
  const asking = (answers: (number | null | Error)[]) => {
    let at = 0, asks = 0;
    const ask = async () => { at += 2000; const said = answers[Math.min(asks++, answers.length - 1)]; if (said instanceof Error) throw said; return said; };
    return { ask, clock: () => at, rest: async (ms: number) => { at += ms; }, asks: () => asks };
  };
  // all awake at the second ask: the set begins then
  const quick = asking([12, 20]);
  assert.deepEqual(await wakeSolvers(quick.ask, 20, 90_000, 5000, quick.clock, quick.rest), { wanted: 20, free: 20, seconds: 9 });
  assert.equal(quick.asks(), 2);
  // the platform readies only some in time: the set begins with those, and says how many; an ask that failed is asked again
  const slow = asking([new Error("the wake-up's answer was 502"), 7, 9]);
  const began = await wakeSolvers(slow.ask, 20, 20_000, 5000, slow.clock, slow.rest);
  assert.deepEqual(began, { wanted: 20, free: 9, seconds: 23 });
  // a private copy runs its own jobs: nothing to wake and nothing waited for
  const none = asking([null]);
  assert.equal(await wakeSolvers(none.ask, 20, 90_000, 5000, none.clock, none.rest), null);
  assert.equal(none.asks(), 1);
  const list = faultList("Set", [], 60, { wanted: 20, free: 18, seconds: 41 });
  assert.match(list, /Before the first problem 18 of 20 solvers were awake and free, after 41 s of the set's time\./);
  assert.doesNotMatch(faultList("Set", [], 60), /Before the first problem/);
});
