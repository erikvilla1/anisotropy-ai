import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import type { WingDescription, WingFeReport, WingReport } from "../lib/wing";
import { readWingAsk, wingAnswer, withCheck, type WingSaid } from "../lib/wing-chat";

/* A question of a named part of the wing is judged on every margin the page has of that part, the lowest first (ADR-0128 amendment 6). The
 * wings are the two examples, made to fail in one way each, by hand or in the finite element check. */
type Answer = { report: WingReport; wing: WingDescription };
const stored = (name: string) => JSON.parse(readFileSync(`tests/fixtures/wing/${name}.json`, "utf8"));
const W: Answer = stored("example-answer"), C: Answer = stored("caps-answer"), K: WingFeReport = stored("example-check");
type CheckName = keyof WingReport["cases"][number]["checks"];
/** The wing with one check at the margin `m` in every case, on the member named. */
function failing(base: Answer, check: CheckName, m: number, member?: string): Answer {
  const made = structuredClone(base);
  for (const c of made.report.cases) Object.assign(c.checks[check], { margin_ultimate: m, strength_ratio: 1.5 * (1 + m), margin_proof: (1.5 * (1 + m)) / 1.25 - 1, ...(member ? { member } : {}) });
  made.report.passes = false;
  made.report.governing = { ...made.report.governing!, check, margin_ultimate: m };
  return made;
}
const checked = (change: (check: WingFeReport) => void): WingFeReport => { const made = structuredClone(K); change(made); return made; };
type Part = "skin" | "web" | "spar" | "caps";
/** Each wing: its answer, its check, whether each part fails (null: the page cannot know it of that part alone), the part that is lowest. */
const WINGS: Record<string, { of: Answer; check?: WingFeReport; fails: Partial<Record<Part, boolean | null>>; first?: Part | "rib" }> = {
  holds: { of: W, fails: { skin: false, web: false, spar: false }, first: "skin" },
  "holds, with its check": { of: W, check: K, fails: { skin: false, web: false, spar: false }, first: "skin" },
  "holds, with caps": { of: C, fails: { skin: false, web: false, spar: false, caps: false }, first: "skin" },
  "the skins break": { of: failing(W, "skin plies", -0.1, "upper skin"), fails: { skin: true, web: false, spar: false }, first: "skin" },
  "the skins buckle": { of: failing(W, "skin buckling", -0.2), fails: { skin: true, web: false, spar: false }, first: "skin" },
  "the webs break": { of: failing(W, "spar plies", -0.15), fails: { skin: false, web: true, spar: true }, first: "web" },
  "the webs buckle": { of: failing(W, "web buckling", -0.2), fails: { skin: false, web: true, spar: true }, first: "web" },
  "a cap breaks": { of: failing(C, "skin plies", -0.1, "lower rear spar cap"), fails: { skin: null, web: false, spar: true, caps: true }, first: "caps" },
  "the skins break beside caps": { of: failing(C, "skin plies", -0.1, "upper skin"), fails: { skin: true, web: false, spar: null, caps: null }, first: "skin" },
  "the skins buckle beside caps": { of: failing(C, "skin buckling", -0.2), fails: { skin: true, web: false, spar: false, caps: false }, first: "skin" },
  "the check finds the skins short": { of: W, check: checked((k) => k.cases.forEach((c) => { c.skin.fe = -0.12; })), fails: { skin: true, web: false, spar: false }, first: "skin" },
  "the check finds the webs short": { of: W, check: checked((k) => k.cases.forEach((c) => { c.spar.fe = -0.12; })), fails: { skin: false, web: true, spar: true }, first: "web" },
  "the check finds the skins buckled": { of: W, check: checked((k) => k.buckling.forEach((b) => { if (/skin/i.test(b.part)) b.margin_ultimate = -0.12; })), fails: { skin: true, web: false, spar: false }, first: "skin" },
  "the check finds the skins' core short": { of: W, check: checked((k) => k.cases.forEach((c) => { c.core = -0.15; })), fails: { skin: true, web: false, spar: false }, first: "skin" },
  "the check finds a rib short": { of: W, check: checked((k) => k.cases.forEach((c) => { c.rib = -0.15; })), fails: { skin: false, web: false, spar: false }, first: "rib" },
};
const NAMES: Record<Part, string[]> = { skin: ["the skin", "the skins", "the upper skin"], web: ["the web", "the spar webs", "the front spar web"], spar: ["the spars", "the front spar", "the rear spar"], caps: ["the spar caps", "the caps"] };
const FAILS = ["Does {} fail?", "Does {} break?", "Will {} fail?", "Is {} going to break?", "Does {} fail at ultimate load?", "Is {} unsafe?"];
const HOLDS = ["Does {} hold?", "Is {} safe?", "Is {} strong enough?", "Does {} survive?", "Is {} ok?", "Does {} not fail?", "Does {} hold without breaking?", "Does {} hold at ultimate load?", "Does {} pass?"];
const fill = (question: string, name: string) => { const text = question.replace("{}", name); return /s$/.test(name) ? text.replace(/^Does the/, "Do the").replace(/^Is the/, "Are the") : text; };
function ask(text: string, { of, check }: { of: Answer; check?: WingFeReport }): WingSaid {
  const asked = readWingAsk(text);
  return withCheck(wingAnswer(asked, of.report, of.wing), asked, check ?? null, of.wing, of.report);
}
/** What the page says where a word of the question is one it does not place ("the lower skin" of a wing that fails, amendment 20 of ADR-0099): no yes and no no, with
 * the low margin under it. A part named plainly is always answered. */
const UNSURE = "The question may mean another case", plain = (name: string, question: string) => !/upper|lower|front|rear/.test(name) && !/not fail/.test(question);
const yes = (heading: string): boolean | null => (/^Yes\b/.test(heading) ? true : /^No\b/.test(heading) ? false : null);
const each = (run: (wing: (typeof WINGS)[string], part: Part, name: string, title: string) => void) => {
  for (const [title, wing] of Object.entries(WINGS)) for (const part of Object.keys(wing.fails) as Part[]) for (const name of NAMES[part]) run(wing, part, name, title);
};

test("a part fails where any of its margins does, holds only where all of them do, and the two questions agree", () => {
  each((wing, part, name, title) => {
    const fails = wing.fails[part]!;
    for (const [questions, asksFail] of [[FAILS, true], [HOLDS, false]] as const) for (const question of questions) {
      const text = fill(question, name), said = ask(text, wing);
      if (said.heading !== UNSURE || plain(name, question)) assert.equal(yes(said.heading), fails === null ? null : asksFail ? fails : !fails, `${title}: ${text}: ${said.heading}`);
      if (fails !== false) assert.ok([said.heading, ...said.lines].some((line) => /−0\./.test(line)), `${title}: ${text}`);
    }
  });
});

test("a question of one check names another of the part's margins that falls short, and says no Yes beside it", () => {
  each((wing, part, name, title) => {
    if (!wing.fails[part]) return;
    for (const question of ["Does {} buckle?", "Does {} hold without buckling?", "Is {} safe against buckling?", "Do the plies of {} fail?", "Is the strength of {} enough?"]) {
      const text = question.startsWith("Do the plies") || question.startsWith("Is the strength") ? question.replace("{}", name) : fill(question, name), said = ask(text, wing);
      assert.ok([said.heading, ...said.lines].some((line) => /−0\./.test(line)), `${title}: ${text}: ${said.heading}`);
      if (/hold|safe|enough/.test(text)) assert.doesNotMatch(said.heading, /^Yes/, `${title}: ${text}`);
    }
  });
  const buckled = WINGS["the skins buckle"], broken = WINGS["the skins break"];
  assert.equal(ask("Does the skin strength hold?", buckled).heading, "Skin strength +0.061, but skin buckling −0.200");
  assert.equal(ask("Does the skin buckle?", broken).heading, "No: skin buckling +0.136, but skin strength −0.100");
  assert.equal(ask("Does the skin buckle?", WINGS["the check finds the skins short"]).heading, "No: skin buckling +0.136, but skin strength −0.120");
});

test("a part fails first only where the lowest margin of all, the check's among them, is its own", () => {
  each((wing, part, name, title) => {
    const own = part === wing.first || (part === "spar" && (wing.first === "web" || wing.first === "caps"));
    for (const question of ["Does {} fail first?", "Is {} the first to fail?"]) { const text = fill(question, name), said = ask(text, wing); if (said.heading !== UNSURE || plain(name, question)) assert.equal(yes(said.heading), own, `${title}: ${text}: ${said.heading}`); }
  });
});

test("at a load the question names, every margin of the part is judged at it", () => {
  // the skins buckle at 1.2 times limit load and break at 1.592 times it
  const buckled = WINGS["the skins buckle"];
  for (const [words, fails] of [["the limit load", false], ["ultimate load", true], ["1.3 times the limit load", true], ["1.1 times the limit load", false], ["twice the limit load", true]] as const) {
    assert.equal(yes(ask(`Does the skin fail at ${words}?`, buckled).heading), fails, words);
    assert.equal(yes(ask(`Does the skin hold at ${words}?`, buckled).heading), !fails, words);
  }
  assert.equal(ask("Does the skin strength hold at 1.3 times the limit load?", buckled).heading, "Skin strength holds at 1.3 × the limit load, but skin buckling does not");
});

test("the skins and the spar caps are checked together, so neither is given the other's margin", () => {
  assert.match(ask("Does the skin fail?", WINGS["a cap breaks"]).heading, /^Not known for the skin alone: lower rear spar cap −0\.100/);
  assert.match(ask("Do the spar caps fail?", WINGS["the skins break beside caps"]).heading, /^Not known for the spar caps alone: upper skin −0\.100/);
  assert.equal(ask("Do the spar caps hold?", WINGS.holds).heading, "This wing has no spar caps");
  assert.match(ask("Do the spar caps buckle?", WINGS["holds, with caps"]).heading, /not checked/);
});
