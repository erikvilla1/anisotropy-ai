import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { changeLine, lowestOf, previewBasis, previewRows, previewWarnings, readPlannedAsk, readWingAsk, wingAnswer, withCheck, type PlyChange, type WingChangePreview } from "../lib/wing-chat";
import type { WingAnswer, WingFeReport, WingReport } from "../lib/wing";
import { changeChecked } from "../lib/ways-of-failing";

// The wing's chat (ADR-0128): what the page reads in a message by its own patterns, and how it answers from the engine's report. The reports
// and the preview are the engine's own, written by scripts/wing-choices.py and checked against the API by api/tests/test_wings_api.py.
const EXAMPLE: WingReport = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf8")).report;
const CAPS: WingReport = JSON.parse(readFileSync("tests/fixtures/wing/caps-answer.json", "utf8")).report;
const PREVIEW: WingChangePreview = JSON.parse(readFileSync("tests/fixtures/wing/caps-preview.json", "utf8"));
const FOUNDERS: PlyChange = { action: "add_plies", part: "spar_caps", angle: 0, count: 2, start: 0, end: 0.4, placement: "beside" };

const changeOf = (message: string) => {
  const ask = readWingAsk(message);
  assert.equal(ask.route, "wing-change", `“${message}” is read as a change`);
  return ask as Extract<ReturnType<typeof readWingAsk>, { route: "wing-change" }>;
};

test("the founder's ask is read into the engine's change, every number from the words", () => {
  for (const message of ["Add 2 0 plies to the spar caps from the root to 40% span", "Add 2 0° plies to the spar caps from the root to 40% span",
    "add two 0 degree plies to the caps, root to 40 %", "please add 2 plies at 0° to the spar caps up to 40% of the span", "add 2x 0-degree plies to the spar caps from 0% to 40%"]) {
    const ask = changeOf(message);
    assert.deepEqual(ask.change, FOUNDERS, message);
    assert.equal(ask.whole, false);
  }
  assert.equal(changeLine(FOUNDERS, false), "Two 0° plies added to the spar caps from the root to 40 % of the half span.");
});

test("a change reads its part, its angle, its stretch and where the plies go, and a removal takes its verb", () => {
  assert.deepEqual(changeOf("remove 2 45 plies from the webs").change, { action: "remove_plies", part: "spar", angle: 45, count: 2, start: 0, end: 1, placement: "beside" });
  assert.equal(changeOf("remove 2 45 plies from the webs").whole, true, "no stretch named: the whole span, said so on the card");
  assert.deepEqual(changeOf("take out two -45 plies from the skin outboard of 60%").change,
    { action: "remove_plies", part: "skin", angle: -45, count: 2, start: 0.6, end: 1, placement: "beside" });
  assert.deepEqual(changeOf("add 4 plies at 0 deg to the spar caps between 10% and 50%").change, { ...FOUNDERS, count: 4, start: 0.1, end: 0.5 });
  assert.deepEqual(changeOf("add 2 90 plies to the skin in the middle").change, { action: "add_plies", part: "skin", angle: 90, count: 2, start: 0, end: 1, placement: "middle" });
  assert.equal(changeOf("what if I add 2 0 plies to the skin from 40% to the tip").change?.start, 0.4, "a question of what if is previewed too");
  assert.equal(changeOf("add 2 −45° plies to the spar web").change?.angle, -45);
});

test("the verb of the plies says which way they go, whatever is said of the result (ADR-0128 amendment 4)", () => {
  const ways: [string, PlyChange["action"]][] = [
    ["Reduce the skin stress by adding 2 0 plies to the skin", "add_plies"], ["to cut the deflection, 2 0 plies should be added to the skin", "add_plies"],
    ["thicken the skin by 2 0 plies to reduce its stress", "add_plies"], ["2 more 0 plies on the skin for less stress", "add_plies"],
    ["increase the web margin by removing 2 45 plies from the web", "remove_plies"], ["don't add, remove 2 45 plies from the skin", "remove_plies"],
    ["put 2 fewer 0 plies in the skin", "remove_plies"], ["cut 2 0 plies from the skin", "remove_plies"], ["make the skin 2 0 plies thinner", "remove_plies"],
  ];
  for (const [message, action] of ways) assert.equal(changeOf(message).change?.action, action, message);
  assert.match(changeOf("add 2 0 plies to the skin, remove 2 45 plies from the skin").problem ?? "", /^One change at a time: “2 0 plies” first/);
});

test("a stretch is read by both its ends and by how it is written; a length or a place it cannot put a number on is asked (amendment 4)", () => {
  const stretch = (words: string) => { const c = changeOf(`add 2 0 plies to the skin ${words}`).change; return c && [c.start, c.end]; };
  for (const [words, ends] of [
    ["between 20 and 60%", [0.2, 0.6]], ["from 20-60%", [0.2, 0.6]], ["from 0.2 to 0.6 of the half span", [0.2, 0.6]], ["from 0.2 to 0.6", [0.2, 0.6]],
    ["from 0.5 to 1", [0.5, 1]], ["from the root to 0.4 of the span", [0, 0.4]], ["over the last 30%", [0.7, 1]], ["over the first 30%", [0, 0.3]],
    ["from 2 to 40%", [0.02, 0.4]],
  ] as [string, number[]][]) assert.deepEqual(stretch(words), ends, words);
  for (const words of ["from 1 m to 3 m", "from 20 in to the tip", "at 40%", "30% from the tip", "from the root to 150%"]) {
    assert.match(changeOf(`add 2 0 plies to the skin ${words}`).problem ?? "", /as a percentage/, words);
  }
});

test("a change it cannot read whole asks once, with an example; one it does not make says where it is made", () => {
  const asks = (message: string, words: string) => {
    const ask = changeOf(message);
    assert.equal(ask.change, null, message);
    assert.ok(ask.problem?.includes(words), `“${message}”: ${ask.problem}`);
    return ask;
  };
  assert.equal(asks("make the spar caps thicker near the root", "How many plies, and at what angle?").asks, true);
  asks("add one 0 ply to the caps", "cannot keep the laminate symmetric");
  asks("add 2 0 plies near the root of the caps", "as a percentage");
  asks("add 2 ±45 plies to the web", "One angle at a time");
  asks("add 2 0 plies to the skin and the caps", "One part at a time");
  asks("add 2 0 plies from the root to 40%", "Which part");
  assert.equal(asks("add a rib at 60% span", "Geometry step").asks, false);
});

test("a question is never a change: rules, strengths, tests and results go to their own answers", () => {
  const routes: [string, string][] = [
    ["what allowables are you using for the spar caps?", "wing-strengths"], ["which ASTM test gives the compression allowable?", "wing-reference"],
    ["what ply drop ratio should I use?", "wing-rules"], ["how many 0° plies can I stack together?", "wing-rules"], ["does my skin meet the 10% rule?", "wing-rules"],
    ["is the spar cap laminate balanced and symmetric?", "wing-rules"], ["which part fails first", "wing-result"], ["what is the margin of safety of the web?", "wing-result"],
    ["why does the web buckle first?", "wing-reference"], ["what is the tip deflection", "wing-result"], ["whats the weight of the wing box", "wing-result"],
    ["export the STEP", "wing-command"], ["what is a B-basis value?", "wing-reference"], ["hello", "wing-unread"], ["does it pass?", "wing-result"],
  ];
  for (const [message, route] of routes) assert.equal(readWingAsk(message).route, route, message);
});

test("a finite element check that finds the wing short leads the answer, whatever the hand calculation says (ADR-0117 amendment 4)", () => {
  const check: WingFeReport = JSON.parse(readFileSync("tests/fixtures/wing/example-check.json", "utf8"));
  const wing = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf8")).wing;
  const short = (margin: number): WingFeReport => ({ ...check, cases: check.cases.map((c, i) => (i === 3 ? { ...c, core: margin } : c)) });
  const asked = (message: string, report: WingFeReport | null, of = wing) => { const ask = readWingAsk(message); return withCheck(wingAnswer(ask, EXAMPLE, of), ask, report, of, EXAMPLE); };
  assert.equal(asked("does it pass?", check).heading, "Yes: passes the 34 cases run, at a factor of 1.5", "a check that finds nothing short changes nothing");
  const no = asked("does it pass?", short(-0.2));
  assert.equal(no.heading, "No: core shear −0.200 by the finite element check");
  assert.equal(no.lines[0], "By hand, which does not work all the check does: passes the 34 cases run, at a factor of 1.5.");
  assert.equal(asked("will the wing fail?", short(-0.2)).heading, "Yes: core shear −0.200 by the finite element check");
  assert.equal(asked("which part fails first", short(-0.2)).heading, "Core shear −0.200 by the finite element check");
  assert.match(asked("does the skin hold?", short(-0.2)).heading, /^No: core shear −0\.200/);
  assert.equal(asked("does the web hold?", short(-0.2)).heading, asked("does the web hold?", null).heading, "the example's webs have no core");
  assert.match(asked("does it hold at limit load?", short(-0.2)).heading, /^Core shear −0\.200 by the finite element check, at ultimate load$/);
  assert.equal(asked("what is the tip deflection", short(-0.2)).heading, asked("what is the tip deflection", null).heading);
  // whether the core holds is the check's to say, never the hand calculation's
  assert.equal(asked("does the core hold?", null).heading, "The core's shear is not checked by hand");
  assert.match(asked("does the core hold?", null).lines[0], /the finite element check does that/);
  const core = Math.min(...check.cases.map((c) => c.core!)), every = (margin: number | null) => ({ ...check, cases: check.cases.map((c) => ({ ...c, core: margin })) });
  assert.equal(asked("does the core hold?", check).heading, `Yes: core shear +${core.toFixed(3)} by the finite element check`);
  assert.equal(asked("will the foam core fail?", check).heading, `No: core shear +${core.toFixed(3)} by the finite element check`);
  assert.equal(asked("does the honeycomb hold?", every(-0.2)).heading, "No: core shear −0.200 by the finite element check");
  const close = { ...every(0.2), not_checked: ["The core's shear margin of +0.20 is less than a finer mesh can take from it, so take the core as not shown to hold.", ...check.not_checked!] };
  assert.equal(asked("does the core hold?", close).heading, "Not shown to hold: core shear +0.200 by the finite element check");
  assert.equal(asked("does the core hold?", every(null)).heading, "The core's shear is not judged");
  const panel = { ...check, buckling: check.buckling.map((b, i) => (i ? b : { ...b, margin_ultimate: -0.3 })) };
  assert.equal(asked("does it pass?", panel).heading, `No: ${check.buckling[0].part.toLowerCase()} buckling −0.300 by the finite element check`);
});

test("a question of the results is answered from the engine's report, the number as the page prints it, its basis in one line", () => {
  const which = wingAnswer(readWingAsk("which part fails first"), EXAMPLE);
  assert.equal(which.heading, "Upper skin first: +0.061");
  assert.match(which.lines[0], /^Lowest margin \+0\.061 on B-basis strengths: skin strength, upper skin, at the root, 0° ply/);
  assert.equal(which.lines[1], "At ultimate load, on B-basis strengths, by the hand calculation of the 34 cases run.");
  assert.equal(wingAnswer(readWingAsk("does it pass?"), EXAMPLE).heading, "Yes: passes the 34 cases run, at ultimate load");
  const web = wingAnswer(readWingAsk("what is the margin of safety of the web?"), EXAMPLE);
  assert.equal(web.heading, `Web: lowest margin +${lowestOf(EXAMPLE, "spar plies")!.margin.toFixed(3)}`);
  assert.ok(web.lines.some((l) => l.startsWith("Web buckling +")) && web.lines.some((l) => l.startsWith("Spar web strength +")), "both checks of the web");
  const mass = wingAnswer(readWingAsk("whats the weight of the wing box"), EXAMPLE);
  assert.equal(mass.heading, "2.225 kg, one side of the wing");
  assert.match(mass.lines[0], /Ribs, fittings and the parts ahead of and behind the box are not counted/);
  const tip = wingAnswer(readWingAsk("what is the tip deflection"), EXAMPLE);
  const largest = EXAMPLE.cases.reduce((a, b) => (Math.abs(b.tip_deflection) > Math.abs(a.tip_deflection) ? b : a));
  assert.equal(tip.heading, `Tip deflection ${Number(largest.tip_deflection.toPrecision(4))} mm, case ${largest.number}`);
  assert.equal(wingAnswer(readWingAsk("first bending frequency?"), EXAMPLE).heading, "First bending frequency 19.43 Hz");
});

test("the criterion and the load it fails at are answered from the report, not with the verdict, and marked (ADR-0128 amendment)", () => {
  const whole: WingAnswer = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf8"));
  const ask = (message: string) => wingAnswer(readWingAsk(message), whole.report, whole.wing);
  const skin = whole.report.cases.find((c) => c.number === 6)!.checks["skin plies"];
  const r = Number(skin.strength_ratio!.toPrecision(4));
  for (const message of ["which failure criterion governs, and what is its value there?", "what criterion is used", "whats the failure index"]) {
    const said = ask(message);
    assert.equal(said.heading, `Maximum stress: strength ratio ${r}, upper skin`, message);
    assert.ok(said.mark?.member === "upper skin", `${message}: marked on the wing`);
  }
  const other = ask("what is the tsai-wu there?");
  assert.equal(other.heading, "Not by Tsai-Wu: this wing is checked by maximum stress");
  assert.match(other.lines[0], /Choose the failure criterion on the Loads step to check it by Tsai-Wu\./);
  for (const message of ["what load does the wing fail at?", "at what load does it fail", "whats the failure load"]) {
    const said = ask(message);
    assert.equal(said.heading, `First ply failure at ${r} × limit load`, message);
    assert.ok(!/^(?:Yes|No)\b/.test(said.heading));
    assert.match(said.lines[1], /^Margin \+0\.061 at ultimate load/);
  }
  // a verdict and a question of the stress keep their own answers
  assert.equal(ask("does it pass?").heading, "Yes: passes the 34 cases run, at a factor of 1.5");
  assert.match(ask("where is the max stress and how big is it?").heading, /^945\.2 MPa compression along the fibres/);
});

test("a question of a rule answers yes or no from the wing's own rules, or gives the wing's limit and where it is set", () => {
  const ten = wingAnswer(readWingAsk("does my skin meet the 10% rule?"), EXAMPLE);
  assert.equal(ten.heading, "No: the skin misses the 10 % rule");
  assert.deepEqual(ten.lines[0], "Skin: No plies at 90°: each of 0°, +45°, −45° and 90° should have at least 10 %.");
  const caps = wingAnswer(readWingAsk("is the spar cap laminate balanced and symmetric?"), CAPS);
  assert.equal(caps.heading, "Yes: the spar caps meet balance and symmetry");
  assert.ok(caps.lines.some((l) => l.startsWith("Spar caps, from the root to 40 %: ")), "each stretch of the caps");
  assert.equal(wingAnswer(readWingAsk("is the spar cap laminate balanced and symmetric?"), EXAMPLE).heading, "No spar caps on this wing yet");
  const drop = wingAnswer(readWingAsk("what ply drop ratio should I use?"), CAPS);
  assert.equal(drop.heading, "A run-out 20 times the thickness dropped");
  assert.match(drop.lines[0], /Design rules box of the Layup step and checked at every change of layup along the span/);
  assert.equal(drop.lines[1], "Every layup of this wing meets it.");
  assert.equal(wingAnswer(readWingAsk("what ply drop ratio should I use?"), EXAMPLE).lines[1], "No ply drop on this wing yet: its layups do not change along the span.");
  assert.equal(wingAnswer(readWingAsk("how many 0° plies can I stack together?"), EXAMPLE).heading, "At most 4 plies of one angle in a row");
});

test("the strengths are named with their basis, page and report, and the estimates say why", () => {
  const said = wingAnswer(readWingAsk("what allowables are you using for the spar caps?"), EXAMPLE);
  assert.equal(said.heading, "B-basis strengths of IM7 / 8552");
  assert.equal(said.lines[0], "Every part uses the same ply material, so the spar caps use these.");
  assert.ok(said.lines.includes("Compression along the fibres 1,504 MPa, B-estimate, p. 46"));
  assert.ok(said.lines.some((l) => l.startsWith("Compression along the fibres and in-plane shear: B-estimates")));
  assert.ok(said.lines.some((l) => l.startsWith("From: Hexcel 8552 IM7")));
});

test("a question of why names the wing's own facts on what it asks, and says when another check governs", () => {
  const said = wingAnswer(readWingAsk("why does the web buckle first?"), EXAMPLE);
  assert.equal(said.kind, "reference");
  assert.match(said.lines[0], /^Web buckling \+\d\.\d{3}: front spar/);
  assert.match(said.lines[1], /^Skin strength governs this wing, not web buckling: \+0\.061\.$/);
});

test("every heading is short, and none names a tool or a file", () => {
  for (const message of ["which part fails first", "does it pass?", "what is the margin of safety of the web?", "whats the weight of the wing box",
    "does the wing meet the design rules?", "is the spar cap laminate balanced and symmetric?", "what allowables are you using?", "export the STEP", "hello",
    "make the spar caps thicker near the root", "divergence speed", "does the spar web meet the 10% rule"]) {
    for (const report of [EXAMPLE, CAPS]) {
      const said = wingAnswer(readWingAsk(message), report);
      assert.ok(said.heading.length <= 60, `“${message}”: ${said.heading}`);
      assert.doesNotMatch([said.heading, ...said.lines].join("\n"), /calculix|abaqus|claude|\.toml|\.py\b/i);
    }
  }
});

test("the preview's table and warnings are the engine's numbers, which way each moved, and the changed part's unmet rules", () => {
  const rows = previewRows(PREVIEW);
  assert.equal(rows[0].label, "Lowest margin");
  assert.equal(rows[0].better, true, "two 0° plies in the caps raise the lowest margin");
  const mass = rows.find((r) => r.label.startsWith("Mass"))!;
  assert.equal(mass.better, false, "and add mass");
  assert.equal(mass.before, String(Number(PREVIEW.before.mass.toPrecision(4))));
  const unmet = PREVIEW.rules.filter((r) => !r.met);
  assert.equal(previewWarnings(PREVIEW).length, unmet.length);
  previewWarnings(PREVIEW).forEach((w, i) => assert.ok(w.startsWith("Spar caps") && w.endsWith(unmet[i].words), w));
  assert.equal(previewBasis(PREVIEW), `Margins at ultimate load, on B-basis strengths. ${changeChecked(PREVIEW.after.lowest, PREVIEW.wing)}`, "the basis the verdict names, under the sentence");
  assert.equal(PREVIEW.words, "Two 0° plies added to the spar caps from the root to 40 % of the half span, beside the 0° plies: [0/0/0/45/-45/0]s there.");
});

test("a yes-or-no question of the wing is answered as it is asked, and at the load it names (ADR-0128 amendment 2)", () => {
  const wing = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf8")).wing;
  const say = (message: string) => wingAnswer(readWingAsk(message), EXAMPLE, wing).heading;
  for (const [text, said] of [["Does the skin buckle?", "No: skin buckling +0.136, at a factor of 1.5"], ["Will the spar break?", "No: spar web strength +0.238, at a factor of 1.5"], ["Does the wing fail?", "No: passes the 34 cases run, at a factor of 1.5"],
    ["does it pass?", "Yes: passes the 34 cases run, at a factor of 1.5"], ["is the web ok?", "Yes: web margin +0.238, at a factor of 1.5"], ["does the skin hold without buckling?", "Yes: skin buckling +0.136, at a factor of 1.5"], ["is the skin margin negative?", "No: skin margin +0.061, at a factor of 1.5"],
    ["does it pass or fail?", "Passes the 34 cases run, at a factor of 1.5"], ["does the web fail first?", "No: skin strength first, +0.061, at a factor of 1.5"],
    // first ply failure is at 1.592 × limit load, and ultimate is 1.5 × it
    ["Does it hold at limit load?", "Yes: it holds at the limit load"], ["Does it hold at twice the limit load?", "No: it fails at 2 × the limit load"], ["does it fail at twice the limit load?", "Yes: it fails at 2 × the limit load"],
    ["does it hold at 1.2 times the ultimate load?", "No: it fails at 1.2 × the ultimate load"], ["does it hold with a safety factor of 1.5?", "Yes: it holds at a factor of safety of 1.5"],
    ["does it hold at three times the load?", "No: it fails at 3 × the load"], ["is it safe at twice the limit load?", "It fails at 2 × the limit load"],
    // 1.2 × holds of the limit load and fails of the ultimate, and a load of its own is no multiple of either
    ["does it hold at 1.2 times the load?", "Not compared at 1.2 × the load"], ["does it hold at 5 kN?", "Not compared at 5 kN"]] as const) {
    assert.equal(say(text), said, text);
  }
  assert.ok(wingAnswer(readWingAsk("does it hold at 5 kN?"), EXAMPLE, wing).lines.includes("Skin strength reaches the ply's strength at 1.592 × limit load."));
});

const OTHER_WING = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf8")).wing;
const answered = (question: string, wing = OTHER_WING) => wingAnswer(readWingAsk(question), EXAMPLE, wing);

test("a question of another wing than the one worked is never answered from this one (ADR-0128 amendment 5)", () => {
  for (const question of [
    "How far does the tip bend if the half span is 3 m?", "What is the lowest margin if the half span is 3 m?", "Which part fails first if the span is doubled?", "What is the skin buckling margin with a chord of 0.6 m?",
    "What is the lowest margin at 6 g?", "What is the lowest margin if the load factor is 6?", "Does it hold at 6 g?", "What is the lowest margin with a gross weight of 4000 N?", "How far does the tip bend if the weight is doubled?",
    "How far does the tip bend if the skin is T300/5208?", "What is the lowest margin if the material is glass?", "What is the tip deflection if the skin is [0/90]s?", "What is the skin buckling margin with a 10 mm core?",
    "What is the skin buckling margin without the core?", "What is the divergence speed if the chord is 0.6 m?", "What is the web margin if the ribs are 1 m apart?", "What is the lowest margin at 82 degrees C?", "How heavy is it if the half span is 3 m?",
    "What is the first natural frequency if the skin is twice as thick?", "Does the skin buckle at 90 m/s?",
    "What would the tip deflection of a 3 metre wing be?", "What is the lowest margin if I add 2 0 plies to the skin?", "Would a steel skin buckle?", "What is the skin buckling margin with a thicker core?", "What is the tip deflection with a 10 ft half span?",
    "Which part fails first with eight ribs?", "What is the lowest margin when it is hot and wet?", "What is the lowest margin at six g?", "Does it hold if the dive speed is 50 m/s?", "does it pass if the skin is [45/-45/0/0]s?",
    "show me the working if the chord is 0.6 m", "What is the lowest margin at twice the load?", "Does it hold at twice the limit load if the chord is 0.6 m?", "What should I change if the half span is 3 m?"]) {
    const said = answered(question);
    assert.equal(said.kind, "other-case", question);
    assert.ok(![said.heading, ...said.lines].join(" ").match(/\+0\.061|\+0\.136|212 mm|291\.4|2\.225|19\.43|\+0\.238/), question);
  }
  assert.equal(answered("How far does the tip bend if the half span is 3 m?").heading, "This result is for a half span of 2 m");
  assert.match(answered("How far does the tip bend if the half span is 3 m?").lines[1], /half span 2 m, chord 0\.45 m/, "the wing it is for is said");
});

test("a question that names no other wing, or states this one's own values back, keeps its answer", () => {
  for (const [question, plainly] of [
    ["What is the lowest margin with the 2 m half span?", "What is the lowest margin?"], ["What is the lowest margin with a half span of 200 cm?", "What is the lowest margin?"], ["What is the lowest margin at 3.8 g?", "What is the lowest margin?"],
    ["How far does the tip bend with the chord at 450 mm?", "How far does the tip bend?"], ["What is the skin buckling margin with the 6 mm core?", "What is the skin buckling margin?"],
    ["What is the lowest margin if the material is IM7/8552?", "What is the lowest margin?"], ["If the half span is 2 m, which part fails first?", "Which part fails first?"], ["What is the deflection with ribs 0.5 m apart?", "What is the deflection?"],
    ["What is the lowest margin at ultimate load?", "What is the lowest margin?"], ["how did you get 212 mm of tip deflection?", "how did you get the tip deflection?"]] as const) {
    assert.deepEqual([answered(question).kind, answered(question).heading], [answered(plainly).kind, answered(plainly).heading], question);
    assert.notEqual(answered(question).kind, "other-case", question);
    assert.match(answered(question).solvedFor ?? "", /^Solved for: half span 2 m, chord 0\.45 m, .*limit load factor 3\.8, IM7/, "the wing it was read from is said under it");
  }
});

test("a plan's question of the wing its own steps changed is answered, and one that names a case the steps left out is not", () => {
  const planned = (question: string) => wingAnswer(readPlannedAsk(question), EXAMPLE, OTHER_WING).kind;
  assert.equal(planned("What is the lowest margin after adding 2 0° plies to the spar caps?"), "result");
  assert.equal(planned("What is the lowest margin if the half span is 3 m?"), "other-case");
});
