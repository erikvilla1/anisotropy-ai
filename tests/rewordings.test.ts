import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { routeWorkspace } from "../lib/draft";
import { startWay } from "../lib/part-start";
import { applyMessage } from "../lib/studio-chat";
import { blankForm } from "../lib/studio-form";

// The free rewording bank (ADR-0121 amendment 18): made-up coupon tests, each said in many ways (`scripts/rewordings.py`), run through
// the start box's words and the coupon page's own reader with no model. The API's side (the coupon planner's checks keep a right plan of
// every case) is `api/tests/test_rewordings.py`.

type Row = { key: string; value: string; unit: string | null };
type Case = { id: string; test: string; sentence: string; rows: Row[] };
const { cases } = JSON.parse(readFileSync("tests/rewordings/coupon-tests.cases.json", "utf8")) as { cases: Case[] };
const TESTS = ["three-point bending", "unnotched tension", "open-hole tension"];
const bools = [true, false];
const SETTINGS = bools.flatMap((staged) => bools.flatMap((plates) => bools.flatMap((platesOnModel) => bools.map((startOnModel) =>
  ({ staged, plates, platesOnModel, startOnModel })))));

test("the bank says each test it holds in hundreds of ways, every sentence its own", () => {
  for (const name of TESTS) assert.ok(cases.filter((c) => c.test === name).length >= 120, name);
  assert.equal(new Set(cases.map((c) => c.sentence)).size, cases.length);
});

test("with a model reading, no phrasing of a coupon test is opened anywhere but the coupon page, the one model or a coupon's first draft", () => {
  const wrong: string[] = [];
  for (const says of SETTINGS) for (const c of cases) {
    const ask = routeWorkspace(c.sentence, { modelReads: true, plates: says.plates });
    const way = startWay(c.sentence, ask, { modelReads: true, ...says });
    // the part's page and the one model are where the orchestrator opens a coupon test's own page (ADR-0191 amendment 21); a first draft
    // is the tension template's, so only a tension test may take it
    const right = way === "part" || way === "model" || way === "part-or-draft"
      || (way === "open" && ask.route === "workspace-open" && ask.target === "coupon")
      || (way === "draft" && ask.route === "draft" && ask.page === "coupon" && c.test === "unnotched tension");
    if (!right) wrong.push(`${c.id} ${way}${ask.route === "workspace-open" ? ` ${ask.target}` : ""} (${JSON.stringify(says)}): ${c.sentence}`);
  }
  assert.deepEqual(wrong.slice(0, 5), []);
});

test("with no model, a phrasing of a coupon test opens the coupon page or asks which section; it never opens another one", () => {
  const wrong: string[] = [];
  for (const says of SETTINGS) for (const c of cases) {
    const ask = routeWorkspace(c.sentence, { modelReads: false, plates: says.plates });
    const way = startWay(c.sentence, ask, { modelReads: false, ...says });
    if (way === "open" && !(ask.route === "workspace-open" && ask.target === "coupon")) wrong.push(`${c.id} ${JSON.stringify(ask)}: ${c.sentence}`);
    if (way === "draft" || way === "part") wrong.push(`${c.id} ${way} with no model: ${c.sentence}`);
  }
  assert.deepEqual(wrong.slice(0, 5), []);
});

test("the coupon page's own reader never sets a wrong test or a wrong number from any phrasing", () => {
  const wrong: string[] = [];
  const read = { test: 0, rows: 0, stated: 0 };
  for (const c of cases) {
    const { rows } = applyMessage({ ...blankForm(), date: "" }, c.sentence);
    if (rows.test) read.test++;
    if (rows.test && rows.test !== c.test) wrong.push(`${c.id} test read "${rows.test}": ${c.sentence}`);
    for (const r of c.rows) {
      if (r.key === "control") continue;
      read.stated++;
      const got = rows[r.key];
      if (got === undefined || got === "") continue;
      read.rows++;
      const said = Number(r.value) * (r.unit === "kN" ? 1000 : 1); // the page keeps a force in newtons
      if (Number(got) !== said) wrong.push(`${c.id} ${r.key} read ${got}, said ${r.value} ${r.unit}: ${c.sentence}`);
    }
  }
  assert.deepEqual(wrong.slice(0, 5), []);
  // what the reader leaves is the planner's to read; it is not let to fall away unseen
  assert.ok(read.test >= 0.95 * cases.length, `the test is read from ${read.test} of ${cases.length}`);
  assert.ok(read.rows >= 0.95 * read.stated, `${read.rows} of ${read.stated} stated rows read`);
});
