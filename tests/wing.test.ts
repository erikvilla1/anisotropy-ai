import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  answerWords, EXAMPLE_WING, FE_STOPPED, feProgress, feWords, handAndModel, hasRibs, marginText, newSparCaps, newZone, readNumber, readNumbers, ruleTitle, spanWords,
  STRENGTH_LABELS, strengthWords, valueAt, WING_MATERIALS, wingFileName, wingToml, withValue, withZones, wingVerdict, zonesOf, type WingFeCheck, type WingMaterialShown, type WingReport,
} from "../lib/wing";

// The wing page's own words and its wing file (ADR-0118). Every number comes from the engine; these only read, write and word it.
const ANSWER = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf-8"));
const CHECK = JSON.parse(readFileSync("tests/fixtures/wing/example-check.json", "utf-8"));
/** The example with spar caps and a cap zone from the root to 40 % (ADR-0125), written by scripts/wing-choices.py like ANSWER. */
const CAPS = JSON.parse(readFileSync("tests/fixtures/wing/caps-answer.json", "utf-8"));
const STACK_RULES = ["ten_percent", "in_a_row", "balance", "symmetry"];

test("the example saves as the wing file the engine reads back as the example (api/tests/test_wings_api.py reads the same file)", () => {
  assert.equal(wingToml(EXAMPLE_WING), readFileSync("tests/fixtures/wing/example-saved.toml", "utf-8"));
  assert.equal(wingFileName(EXAMPLE_WING), "example-straight-wing.toml");
  assert.equal(wingFileName({ geometry: { half_span: 2 } }), "wing.toml");
  assert.equal(wingToml({ "two words": "a \"quoted\" title" }), '"two words" = "a \\"quoted\\" title"\n');
  assert.throws(() => wingToml({ geometry: { chord: Number.NaN } }), /finite/);
});

test("a value is set along its path, the tables made on the way, and an emptied optional table leaves the file", () => {
  const changed = withValue(EXAMPLE_WING, "geometry.half_span", 2.5);
  assert.equal(valueAt(changed, "geometry.half_span"), 2.5);
  assert.equal(valueAt(EXAMPLE_WING, "geometry.half_span"), 2); // the description is never changed in place
  const made = withValue({}, "envelope.gust.wing_area", 1.8);
  assert.deepEqual(made, { envelope: { gust: { wing_area: 1.8 } } });
  assert.deepEqual(withValue(made, "envelope.gust.wing_area", undefined), {});
  assert.equal(valueAt(EXAMPLE_WING, "geometry.half_span.more"), undefined);
});

test("typed numbers: a comma for the decimal point, the minus sign, lists in either notation, and nothing guessed", () => {
  assert.equal(readNumber(" 2,5 "), 2.5);
  assert.equal(readNumber("−1.52"), -1.52);
  assert.equal(readNumber("two"), null);
  assert.equal(readNumber(""), null);
  assert.deepEqual(readNumbers("[0/45/-45/0]"), [0, 45, -45, 0]);
  assert.deepEqual(readNumbers("0, 45, −45"), [0, 45, -45]);
  assert.equal(readNumbers("0, x"), null);
  assert.equal(readNumbers(" "), null);
});

const CORE = "The core of the skins is not checked in shear by hand: the finite element check does that. The core of the skins is taken as alike in shear along and across the span: for a honeycomb, give the lower of its two stiffnesses and strengths. Whether the thin faces of the skins wrinkle on their core, dimple into its cells, crush it or come off it is not checked.";

test("the answer is worded from the engine's report: passes or how many fail, the lowest margin and where", () => {
  const report = ANSWER.report as WingReport;
  const words = answerWords(report);
  assert.equal(words.verdict, "Passes the 34 cases run");
  assert.equal(words.detail, "Lowest margin +0.061 on B-basis strengths: skin strength, upper skin, at the root, 0° ply, longitudinal compression, 0.152 m from the leading edge, case 6 (Positive high angle of attack). " + CORE);
  assert.match(answerWords({ ...report, not_checked: [] }).detail, /\(Positive high angle of attack\)\.$/, "a wing of plies alone has nothing left out");
  const first = report.cases[0];
  const failing: WingReport = { ...report, passes: false, cases: [{ ...first, checks: { ...first.checks, "web buckling": { ...first.checks["web buckling"], margin_ultimate: -0.25 } } }, ...report.cases.slice(1)] };
  assert.equal(answerWords(failing).verdict, "Fails 1 of the 34 cases run");
  assert.equal(answerWords({ ...report, cases: [], governing: null }).verdict, "No case could run yet");
  assert.equal(marginText(-0.25), "−0.250");
  assert.equal(marginText(null), "–");
});

test("the project card's verdict: holds or fails, the lowest margin and where, from the report alone (results plan, slice 2)", () => {
  const cored = ANSWER.report as WingReport, report: WingReport = { ...cored, not_checked: [] };
  assert.equal(wingVerdict(cored).after, `, upper skin at the root. ${CORE}`, "a cored wing's verdict says its core is not checked");
  assert.deepEqual([wingVerdict(cored).lead, wingVerdict(cored).tone], ["Holds where checked.", "none"], "and does not say that the whole wing holds");
  const line = (v: ReturnType<typeof wingVerdict>) => `${v.lead} ${v.text}${v.value ?? ""}${v.after}`;
  assert.deepEqual(wingVerdict(report), { lead: "Holds.", text: "Lowest margin ", value: "+0.061", after: ", upper skin at the root.", tone: "holds" });
  assert.equal(line(wingVerdict(report)), "Holds. Lowest margin +0.061, upper skin at the root.");
  assert.equal(wingVerdict(report).value, marginText(report.governing?.margin_ultimate), "the engine's governing margin, as the page prints margins");
  const short = { ...CHECK, cases: CHECK.cases.map((c: { core: number }, i: number) => (i === 3 ? { ...c, core: -0.2 } : c)) };
  assert.equal(line(wingVerdict(cored, CHECK)), line(wingVerdict(cored)), "a check that finds nothing short leaves the verdict");
  assert.equal(line(wingVerdict(cored, short)), "Fails in the finite element check. Core shear −0.200.", "one that does is the verdict");
  const first = report.cases[0];
  const failing: WingReport = { ...report, passes: false, cases: [{ ...first, checks: { ...first.checks, "web buckling": { ...first.checks["web buckling"], margin_ultimate: -0.25, station: 0.75 } } }, ...report.cases.slice(1)] };
  assert.equal(line(wingVerdict(failing)), `Fails. Lowest margin −0.250, ${first.checks["web buckling"].member} 0.75 m from the root.`);
  assert.equal(wingVerdict(failing).tone, "past");
  const proof: WingReport = { ...report, passes: false, cases: [{ ...first, checks: { ...first.checks, "skin buckling": { ...first.checks["skin buckling"], margin_proof: -0.01 } } }, ...report.cases.slice(1)] };
  assert.match(line(wingVerdict(proof)), /^Fails\. Lowest proof margin −0\.010, /);
  const waiting: WingReport = { ...report, not_run: [{ number: 9, label: "Gust", altitude: 0, needs: "the gust speeds" }] };
  assert.equal(wingVerdict(waiting).lead, "Holds in the 34 cases run.", "cases waiting for inputs are not judged, so the verdict says which ran");
  assert.equal(line(wingVerdict({ ...report, cases: [], governing: null })), "No case could run yet. Every case still needs a value.");
});

test("the example's design rules come with its answer: four per layup, its laminates short of 90° plies, named by their limits (ADR-0123)", () => {
  const report = ANSWER.report as WingReport;
  assert.deepEqual(report.rule_limits, { min_percent: 10, max_in_a_row: 4, drop_ratio: 20, max_dropped: 2 });
  assert.deepEqual(report.rules.map((r) => `${r.part} ${r.rule}`), ["skin", "spar", "rib"].flatMap((part) => STACK_RULES.map((rule) => `${part} ${rule}`)));
  assert.ok(report.rules.every((r) => r.at === null && r.span?.join() === "0,1")); // one stretch each, root to tip
  assert.deepEqual(report.rules.filter((r) => !r.met).map((r) => r.part), ["skin", "spar", "rib"]); // the 10 % rule only
  assert.ok(report.rules.filter((r) => !r.met).every((r) => r.rule === "ten_percent" && r.words.includes("90°")));
  assert.equal(ruleTitle("ten_percent", report.rule_limits), "10 % rule");
  assert.equal(ruleTitle("ten_percent", { min_percent: 12.5 }), "12.5 % rule");
  assert.equal(ruleTitle("in_a_row", report.rule_limits), "Plies of one angle in a row");
  const limits = withValue(withValue(EXAMPLE_WING, "design_rules.min_percent", 15), "design_rules.max_in_a_row", 3);
  assert.match(wingToml(limits), /\[design_rules\]\nmin_percent = 15\nmax_in_a_row = 3\n/);
  assert.equal(valueAt(withValue(limits, "design_rules.min_percent", undefined), "design_rules.max_in_a_row"), 3);
  assert.equal(valueAt(withValue(withValue(limits, "design_rules.min_percent", undefined), "design_rules.max_in_a_row", undefined), "design_rules"), undefined);
});

test("spar caps and zones: the page adds caps from the skin, a zone outboard of the last, and saves the zones inline (ADR-0125)", () => {
  const caps = newSparCaps(EXAMPLE_WING);
  assert.deepEqual(caps, { front_width: 0.045, rear_width: 0.045, half_stack: [0, 0, 45, -45, 0] }); // a tenth of the chord, one more 0° outside
  const capped = { ...EXAMPLE_WING, spar_caps: caps };
  const first = newZone(capped, "spar_caps");
  assert.deepEqual(first, { start: 0, end: 0.4, half_stack: [0, 0, 45, -45, 0] }); // from the root, with the part's own plies
  const zoned = withZones(capped, "spar_caps", [{ ...first, half_stack: [0, 0, 0, 45, -45, 0] }]);
  assert.deepEqual(zoned, CAPS.wing); // what the browser test sends, and the engine's answer to it
  assert.deepEqual(newZone(zoned, "spar_caps"), { start: 0.4, end: 0.8, half_stack: [0, 0, 45, -45, 0] });
  assert.deepEqual(newZone(withZones(zoned, "spar_caps", [{ start: 0.7, end: 0.95, half_stack: [0] }]), "spar_caps").start, 0.9); // room for a stretch
  assert.equal(zonesOf(EXAMPLE_WING, "skin").length, 0);
  assert.equal(valueAt(withZones(zoned, "spar_caps", []), "spar_caps.zones"), undefined); // none left, the key goes
  assert.match(wingToml(zoned), /\n\[spar_caps\]\nfront_width = 0\.045\nrear_width = 0\.045\nhalf_stack = \[0, 0, 45, -45, 0\]\n/);
  assert.match(wingToml(zoned), /\nzones = \[\{ start = 0, end = 0\.4, half_stack = \[0, 0, 0, 45, -45, 0\] \}\]\n/);
  assert.equal(spanWords(0, 1), "root to tip");
  assert.equal(spanWords(0, 0.4), "root to 40 %");
  assert.equal(spanWords(0.4, 1), "40 % to tip");
  assert.equal(spanWords(0.2, 0.4), "20 to 40 %");
  assert.equal(spanWords(0.125, 0.5), "12.5 to 50 %");
});

test("the caps' rules come for each stretch and at each ply drop, every one met but the 10 % rule, with the run-out (ADR-0125)", () => {
  const report = CAPS.report as WingReport;
  const cap = report.rules.filter((r) => r.part === "cap");
  assert.deepEqual(cap.map((r) => `${r.span?.join("-") ?? `at ${r.at}`} ${r.rule}`), [
    ...STACK_RULES.map((rule) => `0-0.4 ${rule}`), ...STACK_RULES.map((rule) => `0.4-1 ${rule}`), "at 0.4 drop_count", "at 0.4 drop_ratio", "at 0.4 drop_cover",
  ]);
  assert.deepEqual(cap.filter((r) => !r.met).map((r) => r.rule), ["ten_percent", "ten_percent"]);
  const ratio = cap.find((r) => r.rule === "drop_ratio");
  assert.equal(ratio?.words, "The plies ending at 40 % of the span need 7.32 mm of run-out at 20 to 1; the thicker side runs 800 mm.");
  assert.equal(ruleTitle("drop_count", report.rule_limits), "Plies ending at one place");
  assert.equal(ruleTitle("drop_ratio", report.rule_limits), "Ply drop ratio");
  assert.equal(ruleTitle("drop_cover", report.rule_limits), "Outside ply over the drop");
  assert.deepEqual(report.design.stretches.map((s) => [s.start, s.end]), [[0, 0.8], [0.8, 2]]); // in metres, the change at 40 % of 2 m
  assert.ok(report.design.stretches[0].bending_stiffness > report.design.stretches[1].bending_stiffness);
  assert.ok(report.design.mass_caps > 0);
  assert.deepEqual(CAPS.views.changes, [0.8]);
  assert.deepEqual(CAPS.views.caps.map((c: { name: string }) => c.name), ["upper front spar cap", "lower front spar cap", "upper rear spar cap", "lower rear spar cap"]);
});

test("the finite element check is worded from its report: both lowest margins, where the model's is, and its root (ADR-0119)", () => {
  const at = (look: Partial<WingFeCheck>): WingFeCheck => ({ job_id: "j", state: "running", wing: "w", started_at: "", finished_at: null, stage: null,
    stages_done: [], stages: ["build", "solve", "modes"], message: null, run_id: null, report: null, ...look });
  assert.equal(feProgress(at({ state: "queued" })), "Waiting to start…");
  assert.equal(feProgress(at({ stage: null })), "Starting…");
  assert.equal(feProgress(at({ stage: "build" })), "Building the model (1 of 3)…");
  assert.equal(feProgress(at({ stage: "modes" })), "Vibration modes and flutter (3 of 3)…");
  assert.equal(feProgress(at({ state: "done", report: CHECK })), "Checked in 21 s.");
  assert.equal(feProgress(at({ state: "refused", message: "The wing has ribs but no rib layup" })), "The wing has ribs but no rib layup");
  assert.equal(feProgress(at({ state: "stopped" })), FE_STOPPED);
  const words = feWords(CHECK);
  assert.equal(words.headline, "Away from the clamped root (from 0.046 m out): lowest margin +0.094 by the finite element model, +0.116 by the hand calculation, on B-basis strengths.");
  assert.equal(words.where, "The model's: skin strength, upper skin, 0.0611 m from the root, 0.139 m from the leading edge, 0° ply, longitudinal compression, "
    + "case 6 (Positive high angle of attack). Both are read from 0.046 m out, one web height from the root. The core's lowest margin in shear is +0.445.");
  assert.deepEqual(words.left, ["Within 22 mm of each point where a spar web crosses a rib, about 2 % of the core, its shear is not judged: it is highest there and the model cannot settle it. Fill or strengthen the core there, or check it separately.",
    "The core of the skins is taken as alike in shear along and across the span: for a honeycomb, give the lower of its two stiffnesses and strengths.",
    "Whether the thin faces of the skins wrinkle on their core, dimple into its cells, crush it or come off it is not checked."], "the core's shear is the check's own (ADR-0117 amendment 4)");
  assert.match(words.root, /At the root itself the model's lowest is −0\.486 \(core shear, upper skin, case 6\)\.$/);
  // a panel that buckles below the lowest strength margin is said beside it; the core, when it is the lowest, is said once
  const soft = { ...CHECK, buckling: CHECK.buckling.map((b: { margin_ultimate: number }, k: number) => (k === 0 ? { ...b, margin_ultimate: -0.873 } : b)), lowest: { ...CHECK.lowest, check: "core shear", mode: "core shear", ply_angle: null, margin_ultimate: 0.02 } };
  assert.match(feWords(soft).where, /^The model's: core shear, upper skin, .* A panel buckles before that: margin −0\.873, upper skin, /);
  assert.doesNotMatch(feWords(soft).where, /The core's lowest margin/);
  assert.equal(handAndModel({ hand: 0.15379, fe: null }, marginText), "+0.154\u00a0· –");
});

test("the margins say which strengths they use, and only a material with B-basis strengths offers them (ADR-0126)", () => {
  const im7 = WING_MATERIALS.find((m) => m.id === "im7-8552")!;
  assert.deepEqual(im7.bases, ["mean", "B-basis"]);
  assert.ok(WING_MATERIALS.filter((m) => m.id !== "im7-8552").every((m) => m.bases.join() === "mean"));
  assert.equal(valueAt(EXAMPLE_WING, "material.strengths"), "B-basis");
  const material = ANSWER.report.material as WingMaterialShown;
  assert.equal(strengthWords(material), "B-basis strengths");
  assert.equal(strengthWords({ ...material, strength_basis: "mean" }), "test-mean strengths, not design values");
  assert.equal(strengthWords({ ...material, strength_basis: "typed" }), "the strengths typed in");
  assert.deepEqual(material.estimates, ["F1c", "F6"]);
  assert.deepEqual(material.strengths.map((r) => r.role), ["F1t", "F1c", "F2t", "F2c", "F6"]);
  assert.equal(STRENGTH_LABELS.F6, "In-plane shear");
});

test("a wing has ribs by a spacing or listed one by one, and none without either (ADR-0150)", () => {
  assert.equal(hasRibs(EXAMPLE_WING), true);
  const listed = withValue(withValue(EXAMPLE_WING, "geometry.rib_spacing", undefined), "geometry.ribs", [0, 0.4, 1]);
  assert.equal(hasRibs(listed), true);
  assert.equal(hasRibs(withValue(listed, "geometry.ribs", undefined)), false);
});
