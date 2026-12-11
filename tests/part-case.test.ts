import assert from "node:assert/strict";
import { test } from "node:test";
import { readCase, StudioError, type CaseRecord } from "../lib/studio-api";
import { caseBadge, caseDay, caseLine, casePulledBack, WHY_MOST } from "../lib/part-case";
import { readFileSync } from "node:fs";

// A job's sign-off as the page words it (ADR-0222): nothing while the job is open, a word or two once it is closed or withdrawn, and
// who did it and when for a sign-in that may close jobs.

const OPEN: CaseRecord = { status: "open", may_close: false, ready: false, not_ready: "This model has no finished solve yet. Solve it and check the answer, then close the job.",
  closed_by: null, closed_at: null, withdrawn_by: null, withdrawn_at: null, withdrawn_why: null, changed_since: null, remembered: false, pulled_back: [] };
const CLOSED: CaseRecord = { ...OPEN, status: "closed", may_close: true, ready: true, not_ready: null, closed_by: "engineer@example.com", closed_at: "2026-12-11T12:00:00+00:00",
  changed_since: false, remembered: true };
const WITHDRAWN: CaseRecord = { ...CLOSED, status: "withdrawn", withdrawn_by: "engineer@example.com", withdrawn_at: "2026-12-12T12:00:00+00:00",
  withdrawn_why: "The load was on the wrong face.", remembered: false };

test("an open job shows nothing: no badge beside the model and no line under the answer", () => {
  assert.equal(caseBadge(OPEN), null);
  assert.equal(caseLine(OPEN), null);
});

test("a closed job says so in a word or two, and the rest when pointed at; a model changed since says that too", () => {
  assert.deepEqual(caseBadge(CLOSED), { state: "closed", words: "Closed as verified", title: "Closed as verified on 11 December 2026. This job is remembered as a past job." });
  const changed = caseBadge({ ...CLOSED, changed_since: true });
  assert.equal(changed?.state, "changed");
  assert.equal(changed?.words, "Closed as verified · changed since");
  assert.match(changed?.title ?? "", /The model has changed since: the job remembered is the one that was closed\.$/);
  assert.equal(caseLine(CLOSED), "Closed as verified by engineer@example.com on 11 December 2026.");
  // the badge is for every owner and names nobody; the line is for a sign-in that may close jobs
  assert.doesNotMatch(JSON.stringify(caseBadge(CLOSED)), /@/);
});

test("a withdrawn job says so with its reason, and a time that does not read is left out", () => {
  assert.deepEqual(caseBadge(WITHDRAWN), { state: "withdrawn", words: "Withdrawn",
    title: "Closed as verified on 11 December 2026, then withdrawn on 12 December 2026: The load was on the wrong face." });
  assert.equal(caseLine(WITHDRAWN), "Withdrawn by engineer@example.com on 12 December 2026: The load was on the wrong face.");
  assert.equal(caseDay("not a time"), "");
  assert.equal(caseLine({ ...CLOSED, closed_at: "not a time", closed_by: null }), "Closed as verified.");
});

test("a closed job a solver fix pulls back says so, with what was wrong and the two ways out (ADR-0222 amendment 4)", () => {
  const what = "A clamped edge was left free to turn about its own line, so the part read too soft.";
  const pulled: CaseRecord = { ...CLOSED, remembered: false, pulled_back: [{ fault: "clamped-edge-free-to-turn", what }] };
  assert.deepEqual(caseBadge(pulled), { state: "pulled-back", words: "Closed as verified · pulled back",
    title: "Closed as verified on 11 December 2026. A fault in the solver was fixed after this job was solved, so it is not used as a past job until it is solved and closed again." });
  assert.equal(caseBadge({ ...pulled, changed_since: true })?.state, "pulled-back"); // solved again and not yet closed again: still pulled back
  assert.equal(casePulledBack(pulled), `A fault in the solver was fixed after this job was solved: ${what} It is not used as a past job until the model is solved again and closed again, or the job is withdrawn.`);
  assert.equal(casePulledBack(CLOSED), null);
  assert.equal(casePulledBack({ ...pulled, status: "withdrawn" }), null); // withdrawn, it is a withdrawn job like any other
  assert.equal(caseBadge({ ...pulled, status: "withdrawn", withdrawn_at: null })?.state, "withdrawn");
  // the faults are read as the service writes them, and anything else in the list is left out
  assert.deepEqual(readCase({ ...pulled, pulled_back: [{ fault: "clamped-edge-free-to-turn", found: "2026-12-11", what, record: null }, { fault: 3 }, "x"] }).pulled_back, pulled.pulled_back);
  assert.deepEqual(readCase({ ...CLOSED, pulled_back: undefined }).pulled_back, []);
});

test("the sign-off is read as the service writes it, and another shape is refused", () => {
  const read = readCase({ ...CLOSED, job: "0f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00", solver: { git_commit: "abc" }, agents: {} });
  assert.deepEqual(read, CLOSED); // the solve's id and the versions stay the record's: the page shows none of them
  assert.throws(() => readCase({ ...CLOSED, status: "signed" }), StudioError);
  assert.throws(() => readCase({ ...CLOSED, may_close: "yes" }), StudioError);
  assert.throws(() => readCase(null), StudioError);
});

test("the reason a withdrawal takes is as long as the service takes", () => {
  const api = readFileSync("api/src/anisotropy_api/case_records.py", "utf8");
  assert.equal(Number(/^WHY_MOST = (\d+)$/m.exec(api)?.[1]), WHY_MOST);
});
