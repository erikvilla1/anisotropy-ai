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
const plain = (name: string, question: string) => !/upper|lower|front|rear/.test(name) && !/not fail/.test(question);
/** Whether the answer has to say yes or no: always of a part named plainly. Of one wall ("the upper skin") the check does not always say which of the two
 * it means, or the two are level: then the answer may give no yes and no no, but never a wrong one. */
const settled = (said: WingSaid, name: string, question: string) => plain(name, question) || yes(said.heading) !== null;
const yes = (heading: string): boolean | null => (/^Yes\b/.test(heading) ? true : /^No\b/.test(heading) ? false : null);
const each = (run: (wing: (typeof WINGS)[string], part: Part, name: string, title: string) => void) => {
  for (const [title, wing] of Object.entries(WINGS)) for (const part of Object.keys(wing.fails) as Part[]) for (const name of NAMES[part]) run(wing, part, name, title);
};

test("a part fails where any of its margins does, holds only where all of them do, and the two questions agree", () => {
  each((wing, part, name, title) => {
    const fails = wing.fails[part]!;
    for (const [questions, asksFail] of [[FAILS, true], [HOLDS, false]] as const) for (const question of questions) {
      const text = fill(question, name), said = ask(text, wing);
      if (settled(said, name, question)) assert.equal(yes(said.heading), fails === null ? null : asksFail ? fails : !fails, `${title}: ${text}: ${said.heading}`);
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
    if (/upper|lower|front|rear/.test(name)) return; // one wall of a part: below, "is not given the other's margin"
    const own = part === wing.first || (part === "spar" && (wing.first === "web" || wing.first === "caps"));
    for (const question of ["Does {} fail first?", "Is {} the first to fail?"]) { const text = fill(question, name), said = ask(text, wing); if (settled(said, name, question)) assert.equal(yes(said.heading), own, `${title}: ${text}: ${said.heading}`); }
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

test("of several parts in one question, all have to hold for a yes, and with \"or\" one that fails is a yes to failing", () => {
  for (const [title, wing] of Object.entries(WINGS)) for (const [a, b] of [["skin", "web"], ["skin", "spar"], ["skin", "caps"]] as const) {
    const [x, y] = [wing.fails[a], wing.fails[b]];
    if (x === undefined || y === undefined) continue;
    // the skins and the caps are checked together: of the two together it is known, whichever of them it is
    const any = x || y || ((x === null || y === null) && b !== "web") ? true : x === null || y === null ? null : false;
    for (const p of NAMES[a].slice(0, 2)) for (const q of NAMES[b].slice(0, 1)) {
      for (const text of [`Do ${p} and ${q} hold?`, `Are ${p} and ${q} ok?`, `Do both ${p} and ${q} hold?`, `Do ${q} and ${p} survive?`]) assert.equal(yes(ask(text, wing).heading), any === null ? null : !any, `${title}: ${text}`);
      for (const text of [`Does ${p} or ${q} fail?`, `Does either ${p} or ${q} break?`]) assert.equal(yes(ask(text, wing).heading), any, `${title}: ${text}`);
      if (any && !(x && y)) assert.equal(yes(ask(`Do ${p} and ${q} fail?`, wing).heading), null, `${title}: both fail?`); // one of them does: each is named with its margin
    }
  }
  assert.equal(ask("Do the skin and the spar hold?", WINGS["the skins buckle"]).heading, "No: skin buckling −0.200, at a factor of 1.5");
  assert.equal(ask("Do the skin and the web fail?", WINGS["the skins buckle"]).heading, "Lowest first: skin −0.200, web +0.238");
  assert.match(ask("Do the skin and the web hold?", WINGS["a cap breaks"]).heading, /^Not known for the skin alone: lower rear spar cap −0\.100/);
});

test("which goes first is read from the lowest margins by hand and by the check together, and of the way named", () => {
  const webThenSkin = { of: failing(W, "web buckling", -0.3), check: checked((k) => k.cases.forEach((c) => { c.skin.fe = -0.1; })) }, skinThenRib = { of: failing(W, "skin buckling", -0.3), check: checked((k) => k.cases.forEach((c) => { c.rib = -0.1; })) };
  for (const [text, wing, so] of [
    ["Does the skin fail first?", webThenSkin, false], ["Is the skin the weakest part?", webThenSkin, false], ["Does the web fail first?", webThenSkin, true], ["Does the skin buckle first?", webThenSkin, false],
    ["Does the web fail first?", skinThenRib, false], ["Does the skin fail first?", skinThenRib, true], ["Does the skin buckle first?", WINGS["the skins break"], false], ["Does the skin buckle first?", WINGS["the skins buckle"], true],
    ["Will the skin fail before the spar?", WINGS["the webs buckle"], false], ["Will the spar fail before the skin?", WINGS["the webs buckle"], true], ["Is the web weaker than the skin?", WINGS["the webs buckle"], true],
    // what is left once a part has gone is not worked, whichever is lower
    ["Will the web hold after the skin fails?", WINGS["the skins buckle"], null], ["Does the web fail after the skin fails?", WINGS["the skins buckle"], null], ["Does the skin and then the web fail?", WINGS["the skins buckle"], null], ["Does the wing fail before the skin?", WINGS["the webs buckle"], null],
    ["Is the skin weaker than the web?", WINGS["the skins break"], true], ["Is the skin stronger than the web?", WINGS["the skins break"], false],
    ["Does the skin buckle before it breaks?", WINGS["the skins buckle"], true], ["Does the skin buckle before it breaks?", WINGS["the skins break"], false],
  ] as const) assert.equal(yes(ask(text, wing).heading), so, `${text}: ${ask(text, wing).heading}`);
  assert.equal(ask("Does the skin fail first?", webThenSkin).heading, "No: web buckling first, −0.300, at a factor of 1.5");
  // the check gives one margin for the skins and the caps together, so the order of the two is not plain
  const together = { of: C, check: checked((k) => k.cases.forEach((c) => { c.skin.fe = -0.2; })) };
  assert.match(ask("Will the skin fail before the spar caps?", together).heading, /^Lowest first: skin strength −0\.200/);
  assert.match(ask("Which fails first, the skin or the web?", webThenSkin).heading, /^Lowest first: web buckling −0\.300, skin strength −0\.100/);
});

test("the spar's caps are asked of only where they are the thing asked for", () => {
  const short = WINGS["the webs buckle"], web = { of: failing(C, "web buckling", -0.2) }, rib = { of: C, check: checked((k) => k.cases.forEach((c) => { c.rib = -0.12; })) };
  for (const text of ["Do the rib caps hold?", "Does the rib flange hold?", "Is the tip cap ok?", "Is the mounting flange ok?", "Do the caps of the ribs hold?", "Does the wing hold with the tip cap on?", "Does the wing hold with the flanges as given?"]) {
    for (const wing of [short, web, rib]) assert.notEqual(yes(ask(text, wing).heading), true, `${text}: ${ask(text, wing).heading}`);
  }
  assert.notEqual(yes(ask("Does the wing fail at the load cap?", web).heading), false);
  for (const text of ["What is a cap ply?", "What are the caps for?"]) assert.equal(readWingAsk(text).route, "wing-reference", text);
  for (const text of ["Do the caps hold?", "Do the spar's flanges hold?", "Do the caps of the spars hold?"]) assert.equal(yes(ask(text, WINGS["a cap breaks"]).heading), false, text);
});

test("a question of one wall is not given the other's margin as its own", () => {
  const front = { of: failing(C, "web buckling", -0.2, "front spar") };
  assert.equal(ask("What is the smallest margin in the rear spar?", WINGS.holds).heading, "Not known for the rear spar alone: front spar +0.238");
  assert.match(ask("What is the smallest margin in the rear spar?", WINGS.holds).lines[0], /only the lower of the two, here the front spar: the rear spar's own margin is no lower, and is not given/);
  assert.equal(ask("What is the smallest margin in the front spar?", WINGS.holds).heading, "Spar: lowest margin +0.238");
  assert.equal(ask("What is the margin of the lower skin?", WINGS.holds).heading, "Not known for the lower skin alone: upper skin +0.061");
  assert.match(ask("What is the stress in the rear spar?", WINGS.holds).lines[0], /^This is the front web's.*the rear spar's own is not given/);
  assert.equal(yes(ask("Does the rear spar hold?", WINGS.holds).heading), true); // neither of the two is lower than the one that holds
  assert.equal(yes(ask("Does the rear spar fail?", front).heading), null);
  assert.equal(yes(ask("Does the rear spar fail first?", front).heading), false);
  assert.equal(yes(ask("Does the front spar fail first?", front).heading), true);
  assert.equal(yes(ask("Will the rear spar fail before the front spar?", front).heading), false);
  assert.equal(yes(ask("Do the rear spar and the skin hold?", front).heading), null);
  assert.equal(ask("Do the lower skin and the rear spar hold?", WINGS.holds).heading, "Yes: strength of the upper skin +0.061, none of them lower");
});

test("the web of the spar is the web alone, and the web and the spar are both", () => {
  const cap = WINGS["a cap breaks"], web = { of: failing(C, "web buckling", -0.2) };
  for (const name of ["the web of the spar", "the web of the rear spar", "the web in the spar", "the web part of the spar", "the web that is in the spar", "the spar's shear web"]) {
    for (const [wing, fails] of [[cap, false], [web, true]] as const) {
      assert.notEqual(yes(ask(`Does ${name} fail?`, wing).heading), !fails, `${name}: ${ask(`Does ${name} fail?`, wing).heading}`);
      assert.notEqual(yes(ask(`Does ${name} hold?`, wing).heading), fails, name);
    }
    assert.equal(yes(ask(`Does ${name} hold?`, cap).heading), true, name);
    assert.equal(yes(ask(`Does ${name} fail first?`, cap).heading), false, name);
  }
  for (const text of ["Do the webs of the spars hold?", "Does the spar hold in its web?"]) assert.equal(yes(ask(text, cap).heading), true, text);
  for (const text of ["Do the web and the spar hold?", "Does the spar hold and its web?"]) assert.equal(yes(ask(text, cap).heading), false, text);
  assert.notEqual(yes(ask("Do the caps and the web of the spar hold?", cap).heading), true);
  // with a cap the lower in every case the skin's own strength is not in the report, so the order is not plain; it was once a Yes from the cap
  assert.equal(yes(ask("Does the web of the spar fail before the skin?", cap).heading), null);
  assert.equal(yes(ask("Does the web of the spar fail before the skin?", web).heading), true);
});

test("a question of the other parts, of every case or of one case's order gets the margins, and no yes and no no", () => {
  const both = { of: failing(failing(W, "skin buckling", -0.1), "web buckling", -0.25) };
  for (const text of ["Is the skin the only part that fails?", "Does only the skin fail?", "Does the web fail last?", "Does the skin fail in every case?", "Do the skin and the web fail at the same load?", "Does the skin fail before the web in a gust?", "Does the skin fail first in a dive?", "Does the skin buckle or the web break?"]) {
    for (const wing of [both, WINGS.holds]) assert.equal(yes(ask(text, wing).heading), null, `${text}: ${ask(text, wing).heading}`);
    const said = ask(text, both);
    if (!/gust|dive/.test(text)) assert.ok([said.heading, ...said.lines].some((line) => /−0\.250/.test(line)) && [said.heading, ...said.lines].some((line) => /−0\.100/.test(line)), text);
  }
  assert.equal(yes(ask("Does the skin fail at only 1.1 times the limit load?", WINGS.holds).heading), false); // "only" of a load is the load's
});
