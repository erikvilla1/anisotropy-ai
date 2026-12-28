import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { memberName, readWingAsk, subjectAnswer as wingSubjectAnswer, wingAnswer, withSubject, type WingSubject } from "../lib/wing-chat";
import { readRepairAsk, repairAnswer, subjectAnswer as repairSubjectAnswer, type RepairHeld } from "../lib/repair-chat";
import { pointsAtPick } from "../lib/ask-words";
import { checkSpot, governingSpot, partWords as wingPartWords } from "../lib/wing-model";
import { bondValues, partWords as repairPartWords, peakPart, peakSpots, repairFrame } from "../lib/repair-model";
import { EXAMPLE_REPAIR, repairVerdict, shown, type RepairAnswer, type RepairBond, type RepairSolve } from "../lib/repair";
import type { WingAnswer } from "../lib/wing";
import { bannedIn } from "../lib/studio-copy";
import { wingChecked } from "../lib/ways-of-failing";

// Answers that mark the model (results plan, slice 5; ADR-0159): the founder's questions of the wing and the repair answered from the
// engine's reports, with the steps the page took, where the answer is on the 3D model and one next step; and a part picked on the model
// as the chat's subject. The answers are the engine's and the solver's own (scripts/wing-choices.py, scripts/repair-choices.py).
const WING: WingAnswer = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf8"));
const CAPS: WingAnswer = JSON.parse(readFileSync("tests/fixtures/wing/caps-answer.json", "utf8"));
const read = <T>(name: string): T => JSON.parse(readFileSync(`tests/fixtures/repair/${name}.json`, "utf8")) as T;
const ANSWER = read<RepairAnswer>("example-answer"), SOLVE = read<RepairSolve>("example-solve"), BOND = read<RepairBond>("example-bond");
const HAND: RepairHeld = { repair: EXAMPLE_REPAIR, report: ANSWER.report, slice: null, sliceStale: false, needs: [] };
const SOLVED: RepairHeld = { ...HAND, slice: SOLVE.report };
const FOLLOWED: RepairHeld = { ...SOLVED, bond: BOND.report };

const wingSaid = (message: string, answer: WingAnswer = WING) => wingAnswer(readWingAsk(message), answer.report, answer.wing);

test("the founder's question of the spar is the web ply's stress nearest its strength, every number the engine's (ADR-0153)", () => {
  const said = wingSaid("What is the highest stress in the spar?");
  const c = WING.report.cases.find((x) => x.number === 6)!.checks["spar plies"];
  assert.equal(said.kind, "result");
  // the governing ply's stresses at limit load, as the engine keeps them: τ12 −42.58, σ1 −76.22, σ2 16.02 MPa in the front web's 45° ply
  assert.deepEqual(said.data, { topic: "stress", check: "spar plies", mode: "in-plane shear", value: Math.abs(c.ply_stress![2]), margin: c.margin_ultimate, judged_at: 1.5, checked: wingChecked(WING.report) });
  assert.equal(said.heading, `${shown(Math.abs(c.ply_stress![2]))} MPa in-plane shear, front spar at the root`);
  assert.equal(said.heading, "42.58 MPa in-plane shear, front spar at the root");
  const lines = said.lines.join(" ");
  for (const words of ["In its 45° ply", "by maximum stress", "at limit load in case 6", `${shown(c.ply_stress![0])} along the fibres`, `${shown(c.ply_stress![1])} across them`,
    "Its strength for in-plane shear: 79.08 MPa, B-estimate", `Strength ratio R ${shown(c.strength_ratio)} at limit load`, "margin +0.238 at ultimate load", "34 cases run"]) {
    assert.ok(lines.includes(words), `${words} in “${lines}”`);
  }
  // the strength the line names is the one the ratio is taken against: R = F6 / |τ12| under maximum stress
  const f6 = WING.report.material!.strengths.find((s) => s.role === "F6")!.value;
  assert.ok(Math.abs(f6 / Math.abs(c.ply_stress![2]) - c.strength_ratio!) < 1e-9);
  assert.deepEqual(said.mark, { member: "front web", station: 0, point: c.point, case: WING.report.cases.findIndex((x) => x.number === 6), shape: false });
  assert.deepEqual(said.steps, ["Read the hand calculation of the 34 cases run", "Found the spar webs' ply nearest its strength", "Marked it on the wing"]);
  assert.deepEqual(said.suggest, { label: "Preview 2 more 45° plies in the spar webs", message: "add 2 45° plies to the spar webs" });
  // the next step it offers is a change the chat reads, at the angle that carries shear
  const next = readWingAsk(said.suggest!.message!);
  assert.equal(next.route, "wing-change");
  assert.deepEqual(next.route === "wing-change" && next.change ? [next.change.part, next.change.angle, next.change.count] : null, ["spar", 45, 2]);
});

test("a stress asked of the skin, of no part, of the caps or of the ribs, and loose typing", () => {
  const skin = wingSaid("highest stress in the skin");
  // its place along the span would take the heading past 60 characters, so it opens the first line
  assert.equal(skin.heading, "945.2 MPa compression along the fibres, upper skin");
  assert.ok(skin.lines[0].startsWith("At the root, in its 0° ply, the stress nearest its strength"), skin.lines[0]);
  // R = F1c / |σ1| under maximum stress, the strength the line names
  const s = WING.report.cases.find((x) => x.number === 6)!.checks["skin plies"];
  const f1c = WING.report.material!.strengths.find((x) => x.role === "F1c")!.value;
  assert.ok(Math.abs(f1c / Math.abs(s.ply_stress![0]) - s.strength_ratio!) < 1e-9);
  assert.ok(skin.lines.join(" ").includes(`Its strength for compression along the fibres: ${shown(f1c)} MPa`));
  assert.equal(skin.mark?.member, "upper skin");
  assert.deepEqual(skin.suggest, { label: "Preview 2 more 0° plies in the skin", message: "add 2 0° plies to the skin" });
  // no part named: the ply nearest its strength of the whole box, which is the skin's in the example
  assert.equal(wingSaid("whats the max stress").heading, skin.heading);
  assert.equal(wingSaid("how stressed is the spar web").heading, "42.58 MPa in-plane shear, front spar at the root");
  // the caps are checked with the skins; on the wing with caps the cap's own ply is named, its mark on the skin of its side
  const caps = wingSaid("what is the stress in the spar caps", CAPS);
  assert.equal(caps.kind, "result");
  const kept = CAPS.report.cases.map((c) => c.checks["skin plies"]).reduce((a, b) => (b.margin_ultimate! < a.margin_ultimate! ? b : a));
  assert.ok(caps.heading.endsWith(kept.member!) || caps.heading.endsWith(`${kept.member} at the root`), caps.heading);
  assert.ok(caps.heading.length <= 60, caps.heading);
  assert.equal(caps.mark?.member, memberName(kept.member));
  const ribs = wingSaid("stress in the ribs");
  assert.equal(ribs.kind, "none");
  assert.ok(ribs.lines[0].includes("does not work a rib's own load"));
  // a buckling question stays a buckling question
  assert.equal(readWingAsk("does the web buckle").route === "wing-result" && (readWingAsk("does the web buckle") as { topic: string }).topic, "web buckling");
});

test("which part fails first and the tip's bend mark the model: the governing wall at its station, the case's shape at true scale", () => {
  const which = wingSaid("which part fails first");
  assert.equal(which.heading, "Upper skin first: +0.061");
  const g = WING.report.governing!;
  const check = WING.report.cases.find((c) => c.number === g.case && c.altitude === g.altitude)!.checks[g.check];
  assert.deepEqual(which.mark, { member: "upper skin", station: check.station, point: check.point, case: WING.report.cases.findIndex((c) => c.number === g.case && c.altitude === g.altitude), shape: false });
  // the mark sits where the verdict's spot is drawn
  const spot = governingSpot(WING.report, WING.views)!;
  assert.deepEqual(checkSpot(WING.views, which.mark!.member!, which.mark!.station!, which.mark!.point), [spot.x, spot.y, spot.z]);
  const tip = wingSaid("How far does the tip bend?");
  assert.equal(tip.heading, "Tip deflection 212 mm, case 6");
  const top = WING.report.cases.reduce((a, b) => (Math.abs(b.tip_deflection) > Math.abs(a.tip_deflection) ? b : a));
  assert.deepEqual(tip.mark, { member: null, station: null, point: null, case: WING.report.cases.indexOf(top), shape: true });
  assert.equal(tip.steps?.at(-1), "Showed its shape on the wing, at true scale");
  assert.deepEqual(tip.suggest, { label: "Which part fails first?", message: "which part fails first?" });
  // a skin buckling answer points to the step that holds what raises it, not to a change of plies
  const buckling = wingSaid("what is the skin buckling margin");
  assert.deepEqual(buckling.suggest, { label: "Open Geometry: ribs closer together shorten the panel", panel: "wing-geometry" });
  // a web with no point kept sits on its own spar, not between the spars
  assert.equal(checkSpot(WING.views, "front web", 0, null)[0], WING.views.spars[0]);
});

test("the engine's members are the 3D wing's walls: a spar cap on the skin of its side", () => {
  assert.equal(memberName("upper skin"), "upper skin");
  assert.equal(memberName("lower front spar cap"), "lower skin");
  assert.equal(memberName("front spar"), "front web");
  assert.equal(memberName("rear spar"), "rear web");
  assert.equal(memberName(null), null);
});

test("a part picked on the wing is the chat's subject: its own words, and a stress asked of no part takes it", () => {
  const station = 3;
  const words = wingPartWords(WING.report, WING.views, { kind: "member", name: "rear web", station }, 5);
  const subject: WingSubject = { key: "rear web", title: words.title, lines: words.lines, part: "spar",
    mark: { member: "rear web", station: WING.views.stations[station], point: null, case: 5, shape: false } };
  const said = wingSubjectAnswer(subject);
  assert.equal(said.kind, "part");
  assert.equal(said.heading, "Rear spar web");
  assert.deepEqual(said.lines, [...words.lines, "Every margin here is at ultimate load."]);
  assert.equal(wingSubjectAnswer(subject, WING.wing).lines.at(-1), "Every margin here is at the factor of safety of 1.5 this wing was worked at: 1.5 × limit load.");
  assert.deepEqual(said.mark, subject.mark);
  const asked = withSubject(readWingAsk("what is the highest stress?"), subject);
  assert.equal(asked.route === "wing-result" && asked.part, "spar");
  // a question that names its own part, or asks of the whole wing, is not changed
  assert.equal((withSubject(readWingAsk("highest stress in the skin"), subject) as { part: string }).part, "skin");
  assert.deepEqual(withSubject(readWingAsk("which part fails first"), subject), readWingAsk("which part fails first"));
  for (const message of ["what is its margin", "tell me about it", "and here?", "the stress here", "what about this part", "this one", "more"]) assert.ok(pointsAtPick(message), message);
  for (const message of ["which part fails first", "does it hold", "what is the tip deflection", "add 2 0° plies to the skin"]) assert.ok(!pointsAtPick(message), message);
});

test("the founder's patch analysis is answered, not read as a change; commands and reports stay what they were", () => {
  for (const message of ["Give me the patch analysis", "give me the patch analysis", "patch analysis", "summarize the repair", "what are the results", "how does the repair look?", "give me an overview"]) {
    assert.deepEqual(readRepairAsk(message), { route: "repair-result", topic: "analysis", text: message }, message);
  }
  assert.deepEqual(readRepairAsk("run a progressive failure analysis"), { route: "repair-command", command: "bond" });
  assert.deepEqual(readRepairAsk("run a Hashin damage analysis"), { route: "repair-command", command: "plies" });
  assert.deepEqual(readRepairAsk("give me the report"), { route: "repair-command", command: "report" });
  assert.equal(readRepairAsk("add a step").route, "repair-change");
});

test("the patch analysis: the card's verdict, short, as the heading, the numbers of every run made, the peak shear marked, one next step", () => {
  const ask = readRepairAsk("Give me the patch analysis");
  // by hand: the hand calculation's numbers, the offer to solve, and the largest shear marked
  const hand = repairAnswer(ask, HAND);
  const handVerdict = repairVerdict(ANSWER.report);
  assert.equal(hand.heading, "Adhesive elastic at 100 N/mm; limit 237.1 N/mm by hand");
  assert.equal(hand.lines[0], `${handVerdict.text}${handVerdict.value}${handVerdict.after}`, "the card's own sentence follows");
  assert.ok(hand.lines[1].startsWith("Largest bondline shear 12.65 MPa under 100 N/mm, by hand, at the inner end of the ledge of step 1"));
  assert.equal(hand.offer, "solve");
  assert.deepEqual(hand.mark, { peak: "shear" });
  assert.equal(hand.suggest, undefined);
  // solved: the slice's limit beside the hand's, its peaks, its first ply, and one more step offered
  const solved = repairAnswer(ask, SOLVED);
  assert.equal(solved.heading, "Elastic at 100 N/mm; first limit at 259.8 N/mm");
  assert.equal(solved.lines[0], "The adhesive reaches its elastic limit in shear at 259.8 N/mm; by hand 237.1 N/mm.", "the limit line says what the card says");
  const lines = solved.lines.join(" ");
  for (const words of ["elastic limit in shear at 259.8 N/mm; by hand 237.1 N/mm", "Largest shear 11.55 MPa, 37.29 mm from the middle", "Largest peel 4.164 MPa",
    "laminate ply 6 (−45°), transverse tension, at 460.3 N/mm", "Not the repair's strength"]) assert.ok(lines.includes(words), `${words} in “${lines}”`);
  assert.deepEqual(solved.steps, ["Read the hand calculation and the solved slice", "Checked the adhesive, the plies and the bond", "Marked the largest shear on the cut along the load"]);
  assert.deepEqual(solved.suggest, { label: "Preview one more step", message: "add a step" });
  assert.equal(readRepairAsk(solved.suggest!.message).route, "repair-change");
  // with the bond followed, the card's first limit is its onset, as the founder chose (2026-12-01)
  const followed = repairAnswer(ask, FOLLOWED);
  assert.equal(followed.heading, "Elastic at 100 N/mm; first limit at 209 N/mm");
  assert.equal(followed.lines[0], "The bond starts to soften first, at 209 N/mm.");
  assert.ok(followed.lines.some((l) => l === "With the bond followed, it first softens at 209 N/mm and lets go at 1,321 N/mm in this model."));
  assert.deepEqual(followed.lines.slice(-2), ["None of these is the repair's strength: what the analysis leaves out is listed under the results.", "No factor of safety is applied."]);
  for (const said of [hand, solved, followed]) {
    assert.deepEqual(bannedIn([said.heading, ...said.lines, ...(said.steps ?? [])].join("\n")), []);
    assert.ok(said.heading.length <= 60, said.heading);
  }
  assert.equal(repairAnswer(ask, { ...HAND, report: { ...ANSWER.report, lap: { ...ANSWER.report.lap, load: undefined } } }).heading, "Adhesive limit 237.1 N/mm by hand; no load stated");
});

test("the peak an answer marks is the part and point the report puts it at, on the cut along the load", () => {
  const frame = repairFrame(ANSWER.report, ANSWER.views, EXAMPLE_REPAIR);
  const solved = bondValues(ANSWER.report, ANSWER.views, SOLVE.report)!;
  const part = peakPart(ANSWER.report, solved, SOLVE.report, "shear")!;
  const region = ANSWER.report.regions[part.region];
  assert.equal(region.name, SOLVE.report.bond.peak_shear.part);
  const line = solved.lines.find((l) => l.region === part.region)!;
  const gap = (r: number) => Math.abs(r - SOLVE.report.bond.peak_shear.r);
  assert.equal(gap(line.r[part.point!]), Math.min(...line.r.map(gap)), "the point of the line nearest the report's peak");
  assert.ok(gap(line.r[part.point!]) < 0.05, `${line.r[part.point!]} beside the peak's ${SOLVE.report.bond.peak_shear.r} mm`);
  // its words are the point's own, and the slice's peak is named there
  const words = repairPartWords(ANSWER.report, solved, SOLVE.report, part);
  assert.ok(words.lines.join(" ").includes("11.55 MPa"), words.lines.join(" "));
  const spot = peakSpots(ANSWER.report, solved, SOLVE.report, frame).find((s) => s.key === "shear")!;
  assert.equal(spot.at[0], SOLVE.report.bond.peak_shear.r);
  const peel = peakPart(ANSWER.report, solved, SOLVE.report, "peel")!;
  assert.equal(ANSWER.report.regions[peel.region].name, SOLVE.report.bond.peak_peel.part);
  // by hand: the point of the lap that holds the largest shear, the inner end of the ledge of step 1; no peel by hand
  const hand = bondValues(ANSWER.report, ANSWER.views, null)!;
  const handPart = peakPart(ANSWER.report, hand, null, "shear")!;
  assert.equal(ANSWER.report.regions[handPart.region].name, "Adhesive on the ledge of step 1");
  const handLine = hand.lines.find((l) => l.region === handPart.region)!;
  assert.equal(Math.abs(handLine.shear[handPart.point!]), Math.max(...hand.lines.flatMap((l) => l.shear.map(Math.abs))));
  assert.equal(peakPart(ANSWER.report, hand, null, "peel"), null);
  // a part asked about from the model: its own words as the chat's answer
  const said = repairSubjectAnswer({ key: `${part.region}|${part.point}`, title: words.title, lines: words.lines, part });
  assert.deepEqual([said.kind, said.heading, said.lines], ["part", words.title, words.lines]);
});
