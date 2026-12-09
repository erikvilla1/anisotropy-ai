import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readReport, readReportList, reportEyebrow, reportFileName, rowValue, writtenDay, writtenLine } from "../lib/agent-reports";
import { readAgentRequest, reportOf } from "../lib/agent-requests";

// A project's report (ADR-0192) as the page reads it, from the API's own answers (tests/fixtures/report/*.json, written by
// api/tests/test_report.py), and the words the page puts around it.

const fixture = (name: string) => JSON.parse(readFileSync(`tests/fixtures/report/${name}.json`, "utf8"));
const WING = fixture("wing-report");
const COUPON = fixture("coupon-report");

test("a wing's report is read: its five sections in order, the verdict in the results, the theory with its equations and each table", () => {
  const report = readReport(WING.written);
  assert.equal(report.kind, "wing");
  assert.equal(report.title, "Example straight wing");
  assert.deepEqual(report.sections.map((s) => s.key), ["problem", "method", "results", "checks", "limits"]);
  assert.deepEqual(report.sections.map((s) => s.heading), ["The problem", "How it was analysed", "Results", "Checks", "Limits"]);
  const results = report.sections[2];
  assert.ok(results.verdict[0].startsWith("Passes the "), "the verdict is the analysis's own line");
  assert.ok(report.sections.every((s) => s.key === "results" || s.verdict.length === 0), "the verdict is in the results alone");
  const limits = report.sections[4];
  assert.ok(limits.stated[0].startsWith("No finite element check of this wing"), "the limits as code states them head their section");
  assert.ok(report.sections.every((s) => s.key === "limits" || s.stated.length === 0), "and nowhere else");
  const method = report.sections[1];
  assert.ok(method.theory.length > 0 && method.theory.every((t) => t.cited && t.equations.length > 0));
  assert.ok(results.rows.length > 0 && results.rows.every((r) => r.label && r.value));
  assert.equal(report.writer, "template");
  assert.equal(report.withheld, false);
});

test("a coupon's report holds its verdict in the coupon page's words, and its rows print value and unit", () => {
  const report = readReport(COUPON.written);
  assert.equal(report.kind, "coupon");
  const results = report.sections.find((s) => s.key === "results")!;
  assert.deepEqual(results.verdict[0], "Holds, R = 1.032.");
  const reaction = results.rows.find((r) => r.id === "reaction")!;
  assert.equal(rowValue(reaction), "16220 N");
  const where = results.rows.find((r) => r.id === "first_ply_where")!;
  assert.equal(rowValue(where), where.value, "a row with no unit is its value alone");
});

test("a report kept before the limits were placed by code reads with none stated; a stated line that is not text is refused", () => {
  const before = { ...WING.written, sections: WING.written.sections.map(({ stated: _, ...s }: Record<string, unknown>) => s) };
  assert.ok(readReport(before).sections.every((s) => s.stated.length === 0));
  const broken = { ...WING.written, sections: WING.written.sections.map((s: Record<string, unknown>) => ({ ...s, stated: [1] })) };
  assert.throws(() => readReport(broken), /could not be read/);
});

test("the reports' list is read, newest first as the API gives it", () => {
  const list = readReportList(WING.listed);
  assert.deepEqual(list.map((r) => [r.id, r.writer, r.withheld]), [[WING.written.id, "template", false]]);
});

test("an answer that is not a report is refused, not shown", () => {
  assert.throws(() => readReport({ ...WING.written, kind: "laminate" }), /could not be read/);
  assert.throws(() => readReport({ ...WING.written, sections: [{ key: "summary", heading: "Summary" }] }), /could not be read/);
  assert.throws(() => readReport(COUPON.refused), /could not be read/);
  assert.throws(() => readReportList({ detail: "Not Found" }), /could not be read/);
});

test("the words around the report: the kind over the title, who wrote it and when, and the PDF's name", () => {
  const report = readReport(WING.written);
  assert.equal(reportEyebrow("wing"), "Wing analysis");
  assert.equal(reportEyebrow("coupon"), "Coupon test");
  assert.equal(reportEyebrow("plate"), "Plate analysis");
  assert.equal(writtenDay("2026-12-08T09:40:00+00:00"), "8 December 2026");
  assert.equal(writtenDay("not a time"), "");
  assert.ok(writtenLine(report).startsWith("Written from this project's runs · "), "the template's words are code's, not the agent's");
  assert.ok(writtenLine({ ...report, writer: "model" }).startsWith("Written by the Report agent from this project's runs · "));
  assert.equal(reportFileName("Example straight wing"), "example-straight-wing-report");
  assert.equal(reportFileName("Café wing: rev. 2 / final"), "cafe-wing-rev-2-final-report");
  assert.equal(reportFileName("   "), "project-report");
});

test("a Report agent's stage names the report it wrote once it is done, and no other stage names one", () => {
  const request = readAgentRequest({
    id: "r", kind: "wing", project: "p", ask: "write the report", state: "done", calls: 1, most_calls: 12,
    stages: [
      { n: 1, id: "s1", agents: ["report"], shown: ["Report"], does: "Writes the report", state: "done", only_reads: true, approval: "none",
        facts: { tool: "write_report", report: "rep-1", title: "Wing", writer: "model", withheld: false, verdict: ["Passes the 34 cases run."] } },
      { n: 2, id: "s2", agents: ["optimization"], shown: ["Optimization"], does: "Suggests a change", state: "done", only_reads: true, approval: "none",
        facts: { tool: "suggest_wing_change", report: "not-a-report" } },
    ],
  });
  assert.deepEqual(request.stages.map(reportOf), ["rep-1", null]);
  assert.equal(reportOf({ ...request.stages[0], state: "planned" }), null, "a stage not yet done names none");
});
