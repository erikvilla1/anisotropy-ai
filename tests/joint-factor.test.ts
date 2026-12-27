/** A stated factor of safety in the answers of a bonded joint (ADR-0184 amendment 50). `tests/fixtures/joint-factor.json` holds plans written by hand, checked by the
 * plan's own checks and worked by the engine (api/tests/test_joint_factor_page.py); here the page answers each. The loads are those of the hand formulas and of the lap
 * worked again by a second route (engine/tests/test_joint_safety.py), not read off the page. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { bentReport, EXAMPLE_JOINT, jointLead, safetyLines, withValue, type JointReport, type JointTable } from "../lib/joint";
import { cardAnswers } from "../lib/joint-card";
import { jointCasesView } from "../lib/joint-cases";
import { askedOf, jointAnswer, type JointQuestion } from "../lib/joint-chat";
import { jointCompareView } from "../lib/joint-compare";
import { bondDesignView } from "../lib/joint-design";
import { factorOpen, keptUncounted, settles } from "../lib/safety-factor";

type Row = { joint: string; question: string; asks: JointQuestion; factor: number | "missed" | null; asked: string; unread: { quote: string; reason: string }[]; report: number };
const { reports, asked, others, beside } = JSON.parse(readFileSync("tests/fixtures/joint-factor.json", "utf8")) as { reports: JointReport[]; asked: Row[]; others: Record<string, JointReport>; beside: Record<string, unknown> };
const words = (said: { heading: string; lines: string[] }): string[] => [said.heading, ...said.lines];
const answer = (row: Row) => jointAnswer(askedOf(row.asked, row.asks), reports[row.report], row.asked, factorOpen(row.unread, [], false));
const of = (joint: string, question: string) => { const row = asked.find((r) => r.joint === joint && r.question === question); assert.ok(row, question); return answer(row); };
/** Loads in N/mm with no factor in them: the elastic limit by the second route, the failure loads by the engine's own test. */
const LIMIT = 216.71, LOAD = 200;
/** A line that says that the load is carried. */
const YES = /^Yes\b|\bholds\b(?! by itself| against creep)|stays? elastic|still elastic at|Nothing that is checked|\bkeeps it\b/;

test("every wording says the factor its loads were worked with, or that none was applied", () => {
  assert.equal(asked.length, 78);
  for (const row of asked) {
    const said = words(answer(row)), all = said.join(" "), what = `${row.joint}: ${row.question}`;
    const speaks = !["peak", "yielded"].includes(row.asks);
    if (typeof row.factor === "number") {
      assert.ok(!all.includes("No factor of safety is applied"), what);
      if (speaks) assert.match(all, new RegExp(`factor of safety of ${String(row.factor).replace(".", "\\.")}\\b`), what);
      if (speaks) assert.match(all, /Every other load and every stress here is given without the factor\./, what);
    } else if (speaks) assert.match(all, /No factor of safety is applied\.|with no factor of safety\b/, what);
    // each is said of the loads the engine held against the factor, and no other factor is spoken of
    for (const [, factor] of all.matchAll(/factor of safety of ([\d.]*\d)/g)) assert.equal(Number(factor), row.factor, what);
  }
});

test("where part of the message is not counted the answer says so first and gives no yes", () => {
  const missed = asked.filter((row) => row.factor === "missed");
  assert.equal(missed.length, 18);
  for (const row of missed) {
    const said = answer(row), what = `${row.joint}: ${row.question}`;
    // what lowers a strength is not settled by a factor stated later: the strength would stay as high as it was
    const lowered = row.unread[0].reason === "not_used";
    assert.equal(lowered, row.question.startsWith("Derate it"), what);
    const open = factorOpen(row.unread, [], false), by = (row.unread[0] as { settled_by?: unknown }).settled_by; // the same words settle it as in a bolted joint
    assert.equal(open, lowered || by === undefined ? "value" : by === "factor" ? "factor" : `factor ${by}`, what);
    assert.equal(said.lines[0], `Part of what you wrote is not counted in these loads. ${settles(open as "factor")}`, what);
    for (const line of words(said)) assert.doesNotMatch(line, YES, what);
    const card = cardAnswers([said], reports[row.report], open)[0];
    for (const line of [card.lead, card.second ?? "", ...card.rest]) assert.doesNotMatch(line, YES, what);
  }
  assert.equal(of("film", "It must hold double. Will the bond hold?").heading, "At your 200 N/mm the margin of safety is 0.0836 against its elastic limit with no factor of safety applied, but part of what you wrote is not counted");
});

test("the loads allowed and the margins are right, and the factor is counted once", () => {
  for (const row of asked.filter((r) => typeof r.factor === "number")) {
    const line = safetyLines(reports[row.report])[0], factor = row.factor as number, by = /([\d.,]+) N\/mm \([\d,]+ N on the width\) by its elastic limit(?:, so 200 N\/mm does not keep it)? \(margin of safety ([−\d.]+)\)/.exec(line);
    assert.ok(by, line);
    assert.ok(Math.abs(Number(by[1]) - LIMIT / factor) < 0.01 * LIMIT / factor, line);
    assert.ok(Math.abs(Number(by[2].replace("−", "-")) - (LIMIT / factor / LOAD - 1)) < 0.002, line);
    assert.equal(line.includes("does not keep it"), row.joint === "breaks" ? factor > 1.05 : LIMIT / factor < LOAD, line);
    assert.ok(!words(answer(row)).join(" ").match(/\b(?:800|441|1,600) N\/mm/), row.question); // the factor taken twice
  }
  const headings: [string, string, string][] = [
    ["film", "What is the margin of safety with a factor of safety of 1.5?", "The margin of safety is −0.278 against its elastic limit with the factor of safety of 1.5"],
    ["film", "What is the largest load it can carry with a factor of safety of 2?", "108.4 N/mm (3,251 N on the width) allowed with the factor of safety of 2, by its elastic limit"],
    ["film", "Will the bond hold with a factor of safety of 2?", "It does not keep the factor of safety of 2 at 200 N/mm: its elastic limit allows 108.4 N/mm"],
    ["film", "The factor of safety is 2. Will the bond hold?", "No, it is not elastic at 400 N/mm, your 200 N/mm with the factor of safety of 2"],
    ["film", "Will the bond hold with a safety factor of 2?", "No, it is not elastic at 400 N/mm, a factor of safety of 2"],
    ["film", "The factor of safety is 1.05. Will the bond hold?", "What is checked holds at 210 N/mm, your 200 N/mm with the factor of safety of 1.05"],
    ["film", "The factor of safety is 1.05. Is it still elastic at twice the load?", "No, it is not elastic at 420 N/mm, your 400 N/mm, 2 × the load, with the factor of safety of 1.05"],
    ["film", "What is the elastic limit load? The factor of safety is 2.", "216.7 N/mm, the elastic limit load, before the factor of safety"],
    ["film", "Will the bond hold?", "What is checked holds at 200 N/mm, with no factor of safety"],
    ["breaks", "What is the allowable load with a factor of safety of 2?", "111.1 N/mm (3,332 N on the width) allowed with the factor of safety of 2, by the load the joint is expected to fail at"],
    ["breaks", "The factor of safety is 2. Will the bond hold?", "The joint fails before 400 N/mm, your 200 N/mm with the factor of safety of 2"],
    ["breaks", "The factor of safety is 2. What fails first?", "222.2 N/mm, where the load-in adherend breaks first, before the factor of safety"],
  ];
  for (const [joint, question, heading] of headings) assert.equal(of(joint, question).heading, heading);
});

test("a yes is given only where the load times the factor is carried", () => {
  // what each joint takes with the bending in it: the adhesive's limit, the load it fails at where it yields, the straps' own
  const takes: Record<string, number> = { film: LIMIT, yields: 559.15, breaks: 222.16 };
  for (const row of asked.filter((r) => r.factor !== "missed" && /^(?:.*\. )?Will the bond hold/.test(r.question))) {
    const { heading } = answer(row), carried = takes[row.joint] >= LOAD * ((row.factor as number | null) ?? 1);
    assert.equal(/^What is checked holds/.test(heading), carried, `${row.joint}: ${row.question}: ${heading}`);
  }
});

test("a factor in the question beside the joint's own is not taken with it", () => {
  const held = reports[1]; // held at 2
  assert.match(jointAnswer("limit", held, "Will the bond hold with a factor of safety of 1.5?").heading, /^No, it is not elastic at 300 N\/mm, a factor of safety of 1\.5$/);
  assert.match(jointAnswer("limit", held, "Will the bond hold with a factor of safety of 2?").heading, /at 400 N\/mm, a factor of safety of 2$/);
});

test("other joints: double laps, both loads, a temperature change, two adhesives and a bond with nothing to hold", () => {
  const lead = (name: string, asks: JointQuestion, question: string) => jointAnswer(asks, others[name], question);
  assert.equal(lead("double", "limit", "What is the largest load it can carry?").heading, "419.2 N/mm allowed with the factor of safety of 1.5, by its elastic limit");
  assert.equal(lead("double at 2", "limit", "What is the largest load it can carry?").heading, "314.4 N/mm allowed with the factor of safety of 2, by its elastic limit");
  assert.match(lead("both loads", "limit", "Will the bond hold?").lines[0], /allows 388 N\/mm along the joint with 97\.01 N\/mm of in-plane shear .* does not keep it \(margin of safety −0\.0299\)\.$/);
  assert.equal(jointLead(others["both loads"]).startsWith("It does not keep the factor of safety of 1.5 at 400 N/mm along the joint with 100 N/mm of in-plane shear"), true);
  // the change itself is not multiplied: 317.3, where a change taken 1.5 times would leave 266.3
  assert.equal(lead("colder", "limit", "What is the largest load it can carry?").heading, "317.3 N/mm allowed with the factor of safety of 1.5, by its elastic limit");
  assert.equal(lead("colder", "limit", "How much compression can it take?").heading, "317.3 N/mm in compression allowed with the factor of safety of 1.5, by its elastic limit");
  assert.equal(lead("colder, no load", "limit", "What is the largest load it can carry?").lines[0], "With the factor of safety of 1.5 its elastic limit allows 317.3 N/mm in tension and 317.3 N/mm in compression.");
  assert.deepEqual(safetyLines(others["two adhesives"]), ["film: with the factor of safety of 1.5 it allows 419.2 N/mm by its elastic limit (margin of safety 0.048).",
    "paste: with the factor of safety of 1.5 it allows 383 N/mm by its elastic limit, so 400 N/mm does not keep it (margin of safety −0.0424)."]);
  assert.equal(jointLead(others["two adhesives"]), "It does not keep the factor of safety of 1.5 at 400 N/mm with paste: its elastic limit allows 383 N/mm");
  // both stay elastic at 320 and neither keeps 2: the weaker is named, and no question of the whole joint is led by "stays elastic"
  const missed = "It does not keep the factor of safety of 2 at 320 N/mm with paste: its elastic limit allows 287.3 N/mm";
  assert.equal(jointLead(others["two adhesives, neither"]), missed);
  for (const [asks, question] of [["whole", "Is the joint safe?"], ["whole", "Will the bond hold?"], ["whole", "How does the bond do?"], ["whole", "Is the joint safe at 320 N/mm?"]] as [JointQuestion, string][])
    assert.equal(lead("two adhesives, neither", asks, question).heading, missed, question);
  for (const question of ["Is the joint safe?", "Will the bond hold?"]) assert.doesNotMatch(lead("two adhesives, neither", "limit", question).heading, /^(?:Yes|What is checked holds|Every adhesive)/, question);
  assert.deepEqual(safetyLines(others["no strength"]), ["With the factor of safety of 1.5 no load is given: there is none here to hold against it."]);
  for (const asks of ["limit", "whole"] as const) assert.doesNotMatch(words(lead("no strength", asks, "Will the bond hold?")).join(" "), /What is checked holds|keeps it/);
});

test("a lap that bends is held to the factor with the bending in its loads, never as the bond held flat", () => {
  for (const report of reports.filter((r) => r.safety)) {
    const flat = report.adhesives[0].safety!.limit!, bent = bentReport(report).adhesives[0].safety!.limit!;
    assert.ok(bent.allows < flat.allows);
    if (report.safety!.factor === 1.5) assert.ok(flat.kept && !bent.kept && jointLead(report).startsWith("It does not keep the factor of safety of 1.5"));
  }
});

test("comparisons, joints side by side and a bond laid out say it too", () => {
  const joint = { units: "mm-MPa", adherends: { load_in: {}, load_out: {} }, steps: [{}], adhesives: [{}], applied: { load: 200 } } as unknown as JointTable;
  type Compared = Parameters<typeof jointCompareView>[0];
  const compare = (name: string, open: "factor" | false = false) => jointCompareView({ ask: { path: "steps.all.length", values: [], between: false, asks: "limit" }, joint, comparison: beside[name], engine_version: "" } as Compared, open);
  const several = compare("compared");
  assert.match(several.lead, /, before the factor of safety$/);
  assert.equal(several.second, "With the factor of safety of 1.5, its elastic limit allows 122.4 N/mm at 15 mm, 144.5 N/mm at 25 mm and 200.9 N/mm at 60 mm. The load stated does not keep it at 15 mm or at 25 mm, and does at 60 mm.");
  assert.equal(compare("compared with none").rest.at(-1), "No factor of safety is applied.");
  const open = compare("compared with none", "factor");
  assert.ok(open.second!.startsWith("Part of what you wrote is not counted in these loads.") && ![open.lead, ...open.rest].some((line) => YES.test(line)));
  type Cases = Parameters<typeof jointCasesView>[0];
  const cases = (name: string, uncounted: "factor" | false = false) => jointCasesView({ ask: { cases: [], against: null, asks: "limit" }, found: beside[name] } as unknown as Cases, uncounted);
  assert.equal(cases("cases").second, "With the factor of safety of 1.5, its elastic limit allows 144.5 N/mm in the joint as described and 198.6 N/mm in the thicker film. The load stated does not keep it in the joint as described or in the thicker film.");
  assert.match(cases("cases, own factors").second!, /^With each joint's own factor of safety, its elastic limit allows 419\.2 N\/mm in the joint as described \(1\.5\) and 314\.4 N\/mm in at 2 \(2\)\. The load stated does not keep it in at 2,/);
  const unsettled = cases("cases", "factor");
  assert.ok(unsettled.second!.startsWith("Part of what you wrote") && ![unsettled.lead, ...unsettled.rest].some((line) => /stays? elastic/.test(line)));
  type Design = Parameters<typeof bondDesignView>[0];
  const free = bondDesignView(beside.designed as Design), carries = bondDesignView(beside["designed to carry"] as Design), line = (view: typeof free) => [view.second ?? "", ...view.rest].join(" ");
  assert.match(line(free), /With the factor of safety of 1\.5 it allows 133\.6 N\/mm\./);
  // the joint's own load, where none is asked of the bond, is held against it: 300 N/mm is carried held flat (311.6) and not with the bending (200.4)
  assert.match(free.second!, /with that the adhesive reaches its strength at 200\.4 N\/mm.*That is below the 300 N\/mm needed, the 200 N\/mm stated with the factor of safety of 1\.5: the length is chosen with the bond held flat\./);
  assert.doesNotMatch(line(free), /above the 300/); // no line under it says the opposite
  assert.match(line(free), /among those that carry it, with the bond held flat, and are within 5 %/);
  assert.doesNotMatch(line(bondDesignView(beside.designed as Design, undefined, "factor")), / is above the /);
  assert.match(line(bondDesignView(beside["designed, too much"] as Design)), /311\.6 N\/mm is below the 600 N\/mm needed, the 400 N\/mm stated with the factor of safety of 1\.5: nothing tried carries it\./);
  const plain = line(bondDesignView(beside["designed, no factor"] as Design)); // 200.4 bent and 200 stated
  assert.match(plain, /311\.6 N\/mm is above the 200 N\/mm stated, with the bond held flat, with no factor of safety applied\./);
  assert.doesNotMatch(plain, / is below the /);
  const unloaded = line(bondDesignView(beside["designed, no load"] as Design));
  assert.match(unloaded, /it allows 133\.6 N\/mm\./);
  assert.doesNotMatch(unloaded, / is (?:above|below) the /);
  assert.doesNotMatch(line(free), /No factor of safety/);
  assert.match(line(carries), /That is below the 180 N\/mm needed, the 120 N\/mm asked for with the factor of safety of 1\.5: the length is chosen with the bond held flat\./);
  assert.match(line(carries), /it allows 115\.5 N\/mm\./);
  assert.doesNotMatch(line(bondDesignView(beside["designed to carry"] as Design, undefined, "factor")), / is above the /);
  assert.match(line(bondDesignView({ ...(beside["designed, no load"] as Design), factor: undefined })), /No factor of safety is applied\./);
});

test("the factor is taken off with the tree's own box, and what was not counted stays open until it is settled", () => {
  const table = withValue(EXAMPLE_JOINT, "safety.factor", 1.5);
  assert.equal(table.safety?.factor, 1.5);
  assert.equal("safety" in withValue(table, "safety.factor", undefined), false);
  const left = [{ quote: "It must hold double", reason: "no_factor", settled_by: "factor" as const }], step = (value: number) => [{ tool: "describe", change: { stated: [{ path: "safety.factor", value }] } }];
  assert.equal(factorOpen(left, [], false), "factor");
  assert.equal(factorOpen([], [], "factor"), "factor"); // a later question alone settles nothing
  assert.equal(factorOpen([], step(1.5), "factor", 1.5), "factor"); // nor the factor it already had
  assert.equal(factorOpen([], step(2), "factor", 1.5), false);
  assert.deepEqual([keptUncounted("factor"), keptUncounted(undefined), keptUncounted("another word")], ["factor", false, "both"]);
});
