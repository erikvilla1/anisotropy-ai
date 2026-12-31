import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  LONG_FOR_CRACK_SHORT, meshGives, middleBreakWords, MIDDLE_BREAK, OLD_BREAK, OLD_BREAK_OTHER,
  ADHESIVE_FIELDS, answerWords, bondModelWords, bondNeedsWords, bondWords, CARRIES_IS_NOT_THE_STRENGTH, DAMAGE_FIELDS, ENERGY_FIELDS, EXAMPLE_REPAIR, EXTERNAL_REPAIR, inSentence, kindOf, layupText, LET_GO_IS_NOT_THE_STRENGTH, BOND_ONSET_UNSETTLED, LIMITS, materialMode, modelWords, needsWords, NOT_THE_STRENGTH, peakPlace, PLIES_NO_ANSWER, pliesNotChecked, pliesFinerLine, pliesLine, pliesSettleLine, settleWords,
  patchOffWords, pliesModelWords, pliesNeedsWords, pliesProgress, panelSlipWords, pliesWords, wholeWords, plyBefore, plyName,
  REPAIR_MATERIALS, REPAIR_UNIT_LABELS, repairFileName, repairVerdict, repairRows, repairToml, sameRepair, sentence, shown, sliceWords, SHEAR_FIELDS, statedGroups, stepLengths, twoAnswersDiffer, unitsOf, valueAt, withKind, withKindKept, withLaminateMaterial, withLibraryMaterial,
  withTypedMaterial, withValue, WHY_TWO_ANSWERS, PANEL_HOLDS, panelHeld, GAUGE_FACES, GAUGE_FIELD, gaugeWords, isWoven, orderWords, overStrip, panelGauge, withWeave, WOVEN_ENERGY_FIELDS, pocketFill, withPocket, POCKET_FIELDS, PART_WORDS, DELAMINATION_FIELDS, DELAMINATION_PLACES, delaminationPlace, withDelamination, type PliesEvent, type RepairAnswer, type RepairBond, type RepairDescription, type PliesReport, type RepairPliesJob, type RepairSolve,
} from "../lib/repair";

// The repair page's own words and its repair file (ADR-0135). Every number comes from the engine or the solver, in the answers
// scripts/repair-choices.py writes and api/tests/test_repairs_api.py checks; these only read, write and word them.
const read = <T>(name: string): T => JSON.parse(readFileSync(`tests/fixtures/repair/${name}.json`, "utf-8")) as T;
const ANSWER = read<RepairAnswer>("example-answer"), EXTERNAL = read<RepairAnswer>("external-answer");
const SOLVE = read<RepairSolve>("example-solve"), EXTERNAL_SOLVE = read<RepairSolve>("external-solve");
const BOND = read<RepairBond>("example-bond"), EXTERNAL_BOND = read<RepairBond>("external-bond");
const PLIES = read<RepairPliesJob>("example-plies"), PLIES_FINER = read<RepairPliesJob>("example-plies-finer"), PLIES_SETTLE = read<RepairPliesJob>("example-plies-settle");

test("each example saves as the repair file the engine reads back as the example (api/tests/test_repairs_api.py reads the same files)", () => {
  assert.equal(repairToml(EXAMPLE_REPAIR), readFileSync("tests/fixtures/repair/example-saved.toml", "utf-8"));
  assert.equal(repairToml(EXTERNAL_REPAIR), readFileSync("tests/fixtures/repair/external-saved.toml", "utf-8"));
  assert.equal(repairFileName(EXAMPLE_REPAIR), "example-stepped-patch-repair.toml");
  assert.equal(repairFileName({}, "step"), "repair.step");
  assert.deepEqual(ANSWER.repair, EXAMPLE_REPAIR); // the engine's answer is to the description the page holds
  assert.deepEqual(EXTERNAL.repair, EXTERNAL_REPAIR);
});

test("the two kinds: a description says which it is, and changing kind keeps what both share and takes the rest from the other's example", () => {
  assert.equal(kindOf(EXAMPLE_REPAIR), "flush");
  assert.equal(kindOf(EXTERNAL_REPAIR), "external");
  assert.equal(unitsOf(EXAMPLE_REPAIR), "mm-MPa");
  const onTop = withKind(EXAMPLE_REPAIR, "external");
  assert.equal(kindOf(onTop), "external");
  assert.equal(valueAt(onTop, "cover.layup"), undefined); // a patch on top has no cover plies
  assert.deepEqual(valueAt(onTop, "parent.layup"), valueAt(EXAMPLE_REPAIR, "parent.layup"));
  assert.equal(valueAt(onTop, "adhesive.thickness"), valueAt(EXAMPLE_REPAIR, "adhesive.thickness"));
  assert.equal((valueAt(onTop, "patch.layup") as number[]).length, 4); // one ply for each of the example's four steps: nothing the steps do not hold
  assert.equal(valueAt(onTop, "patch.overlap"), 12.5);
  assert.deepEqual(Object.keys(onTop).slice(0, 4), ["title", "source", "units", "kind"]); // the kind before the tables, as the engine's example
  const back = withKind(EXTERNAL_REPAIR, "flush");
  assert.equal(kindOf(back), "flush");
  assert.equal(back.patch, undefined); // a flush patch repeats the plies removed unless it says otherwise
  assert.equal(withKind(EXAMPLE_REPAIR, "flush"), EXAMPLE_REPAIR); // the same kind changes nothing
  assert.deepEqual(DAMAGE_FIELDS.flush.map((f) => f.path), DAMAGE_FIELDS.external.map((f) => f.path));
});

test("a kind tried and put back loses nothing: the cover plies come back, and the patch on top keeps its outline and plies while the steps take as many", () => {
  const onTop = withKind(EXAMPLE_REPAIR, "external");
  const back = withKindKept(onTop, "flush", EXAMPLE_REPAIR);
  assert.deepEqual(back.cover, EXAMPLE_REPAIR.cover);
  assert.deepEqual(Object.keys(back), Object.keys(EXAMPLE_REPAIR)); // the cover after the steps, as the example has it
  assert.equal(withKindKept(onTop, "flush", null).cover, undefined); // nothing kept: as withKind
  const strip = { ...onTop, patch: { ...(onTop.patch as Record<string, unknown>), shape: "strip", layup: [0, 90, 90, 0] } } as RepairDescription;
  const again = withKindKept(back, "external", strip);
  assert.deepEqual(again.patch, strip.patch);
  assert.deepEqual(Object.keys(again), Object.keys(onTop));
  const more = withValue(back, "steps.count", 6); // six steps take six plies: the four kept do not fit, the outline does
  const six = withKindKept(more, "external", strip).patch as Record<string, unknown>;
  assert.equal(six.shape, "strip");
  assert.equal((six.layup as number[]).length, 6);
});

test("a ply material is the library's, typed in full, or the laminate's own; changing how it is named guesses no constant", () => {
  assert.equal(materialMode(EXAMPLE_REPAIR, "parent"), "library");
  assert.equal(materialMode(EXAMPLE_REPAIR, "patch"), "laminate");
  assert.equal(materialMode(EXTERNAL_REPAIR, "patch"), "laminate"); // its patch states plies and an overlap, no material
  const typed = withTypedMaterial(EXAMPLE_REPAIR, "parent");
  assert.equal(materialMode(typed, "parent"), "typed");
  assert.equal(valueAt(typed, "parent.library"), undefined);
  assert.equal(valueAt(typed, "parent.E1"), undefined); // waits to be typed: the engine names what is missing
  assert.deepEqual(valueAt(typed, "parent.layup"), valueAt(EXAMPLE_REPAIR, "parent.layup"));
  const library = withLibraryMaterial(withValue(typed, "parent.E1", 150000), "parent", REPAIR_MATERIALS[0].id);
  assert.equal(valueAt(library, "parent.library"), REPAIR_MATERIALS[0].id);
  assert.equal(valueAt(library, "parent.E1"), undefined);
  const patched = withLibraryMaterial(EXTERNAL_REPAIR, "patch", REPAIR_MATERIALS[0].id);
  assert.equal(materialMode(patched, "patch"), "library");
  assert.deepEqual(withLaminateMaterial(patched), EXTERNAL_REPAIR);
  assert.ok(REPAIR_MATERIALS.some((m) => m.id === "im7-8552" && m.strengths));
});

test("cover plies are the patch's material unless they name their own, and steps may each have their own length (ADR-0131 amendment 3)", () => {
  assert.equal(materialMode(EXAMPLE_REPAIR, "cover"), "laminate"); // the patch's, said as the material under it
  const sheet = withTypedMaterial(EXAMPLE_REPAIR, "cover");
  assert.equal(materialMode(sheet, "cover"), "typed");
  assert.deepEqual(valueAt(sheet, "cover.layup"), valueAt(EXAMPLE_REPAIR, "cover.layup"));
  const typed = withValue(withValue(sheet, "cover.E1", 70000), "cover.ply_thickness", 0.1);
  assert.deepEqual(withLaminateMaterial(typed, "cover"), EXAMPLE_REPAIR); // back to the patch's: the cover keeps its plies and overlap
  assert.equal(stepLengths(EXAMPLE_REPAIR), 12.5);
  const ledged = withValue(EXAMPLE_REPAIR, "steps.length", [15, 11, 13]);
  assert.deepEqual(stepLengths(ledged), [15, 11, 13]);
  const groups = statedGroups(withValue(typed, "steps.length", [15, 11, 13]));
  const rows = Object.fromEntries(groups.flatMap((g) => g.rows.map(([label, value]) => [`${g.title}: ${label}`, value])));
  assert.equal(rows["Damage and steps: Step length"], "15, 11, 13 mm");
  assert.equal(rows["Cover plies: E1, along the fibres"], "70000 MPa");
  assert.equal(statedGroups(EXAMPLE_REPAIR).find((g) => g.title === "Cover plies")?.rows[0].join(": "), "Ply material: The patch's");
});

test("when the solved slice and the hand calculation differ, the page says both, by how much and why (ADR-0135 amendment 1)", () => {
  const slice = SOLVE.report;
  assert.equal(twoAnswersDiffer(slice), "The two answers differ here: the adhesive's largest shear is 12.65 MPa by hand and 11.55 MPa on the slice; "
    + "its elastic limit in shear 237.1 N/mm by hand and 259.8 N/mm on the slice, 10 % higher. " + WHY_TWO_ANSWERS);
  assert.ok(WHY_TWO_ANSWERS.includes("bars joined by an adhesive in shear") && WHY_TWO_ANSWERS.includes("peel stress"));
  const same = { ...slice, hand: { peak_shear: slice.bond.peak_shear.value * 1.005, elastic_limit_load: (slice.elastic_limit_load ?? 0) * 0.995 } };
  assert.equal(twoAnswersDiffer(same), null, "within 1 % in both, nothing is said");
  const noLimit = { ...slice, hand: { ...slice.hand, elastic_limit_load: null } };
  assert.equal(twoAnswersDiffer(noLimit), "The two answers differ here: the adhesive's largest shear is 12.65 MPa by hand and 11.55 MPa on the slice. " + WHY_TWO_ANSWERS);
});

test("the project card's verdict: elastic at the load or not, and the first limit of the most complete model run so far (results plan, slice 2)", () => {
  const line = (v: ReturnType<typeof repairVerdict>) => `${v.lead} ${v.text}${v.value ?? ""}${v.after}`;
  const report = ANSWER.report, slice = SOLVE.report, bond = BOND.report;
  assert.equal(line(repairVerdict(report)), "The adhesive is elastic at 100 N/mm. By hand, the adhesive reaches its elastic limit at 237.1 N/mm.");
  assert.equal(line(repairVerdict(report, { slice })),
    "Elastic at 100 N/mm. The adhesive reaches its elastic limit in shear first, at 259.8 N/mm on the linear slice; by hand, 237.1 N/mm.");
  const agree = { ...slice, hand: { ...slice.hand, elastic_limit_load: 259.0 } };
  assert.equal(line(repairVerdict(report, { slice: agree })), "Elastic at 100 N/mm. The adhesive reaches its elastic limit in shear first, at 259.8 N/mm on the linear slice.",
    "within 1 %, one answer");
  assert.equal(slice.first?.load, slice.elastic_limit_load, "the slice's first limit is its adhesive's");
  assert.deepEqual(repairVerdict(report, { slice, bond }), { lead: "Elastic at 100 N/mm.", text: "The bond starts to soften first, at ", value: "209 N/mm", after: ".", tone: "holds" });
  assert.equal(line(repairVerdict(report, { bond })), "Elastic at 100 N/mm. The bond starts to soften first, at 209 N/mm.");
  assert.ok(PLIES.state === "done" && PLIES.report);
  assert.equal(line(repairVerdict(report, { slice, bond, plies: PLIES.report })), "Elastic at 100 N/mm. The bond starts to soften first, at 208 N/mm.");
  // a ply of the slice at its strength before the bond's onset comes first, since the bond's run leaves the plies' damage out
  const early = { ...slice, first_ply: slice.first_ply ? { ...slice.first_ply, load: 150 } : null };
  assert.equal(line(repairVerdict(report, { slice: early, bond })), "Elastic at 100 N/mm. Laminate ply 6 (−45°) reaches its strength first, at 150 N/mm on the solved slice.");
  const heavy = { ...report, lap: { ...report.lap, load: 220 } };
  assert.equal(repairVerdict(heavy, { bond }).lead, "Past its first limit at 220 N/mm.");
  assert.equal(repairVerdict(heavy, { bond }).tone, "past");
  assert.equal(repairVerdict({ ...report, lap: { ...report.lap, load: 300 } }).lead, "The adhesive is past its elastic limit at 300 N/mm.");
  // a load stated at the limit itself, the same to the digits the card prints, is at it, whichever side the last digit falls
  const limit = report.lap.answer!.elastic_limit_load!;
  for (const load of [limit, limit * (1 + 1e-9), limit * (1 - 1e-9)]) {
    const v = repairVerdict({ ...report, lap: { ...report.lap, load } });
    assert.deepEqual([v.lead, v.tone], [`The adhesive is at its elastic limit at ${shown(limit)} N/mm.`, "past"]);
  }
  const atSlice = { ...report, lap: { ...report.lap, load: slice.first!.load * (1 + 1e-9) } };
  assert.equal(repairVerdict(atSlice, { slice }).lead, `At its first limit at ${shown(slice.first!.load)} N/mm.`);
  assert.equal(line(repairVerdict({ ...report, lap: { ends_at_the_middle: report.lap.ends_at_the_middle, steps: report.lap.steps } })), "No load stated yet. State a load per unit width to work the bondline.");
  for (const v of [repairVerdict(report), repairVerdict(report, { slice }), repairVerdict(report, { bond })]) assert.doesNotMatch(line(v), /strength of the repair|fails at|failure load|margin|passes/i);
});

test("the hand calculation's answer in the page's short form: the largest shear under the stated load and the adhesive's limit, never a strength", () => {
  const words = answerWords(ANSWER.report);
  assert.equal(words.headline, "Largest bondline shear 12.65 MPa under 100 N/mm");
  assert.equal(words.detail, `By hand, at the inner end of the ledge of step 1. The adhesive reaches its elastic limit in shear at 237.1 N/mm. ${NOT_THE_STRENGTH}`);
  assert.deepEqual(words.facts, ["4 plies cut in 4 steps, 125 mm across", "laminate 1.463 mm thick"]);
  assert.equal(peakPlace(ANSWER.report), "at the inner end of the ledge of step 1");
  const onTop = answerWords(EXTERNAL.report);
  assert.equal(onTop.headline, "Largest bondline shear 21.33 MPa under 100 N/mm");
  assert.match(onTop.detail, /^By hand, at the inner end of the whole patch\. The adhesive reaches its elastic limit in shear at 140\.7 N\/mm\./);
  assert.deepEqual(onTop.facts, ["6-ply round patch on top, 105 mm across", "laminate 1.463 mm thick"]);
  for (const text of [words.headline, words.detail, onTop.headline, onTop.detail]) assert.doesNotMatch(text.replace(NOT_THE_STRENGTH, ""), /strength of the repair|fails at|failure load|margin|passes/i);
  // with no load the repair is described and drawn, and the page says what is missing
  const { answer: _answer, load: _load, ...lap } = ANSWER.report.lap;
  const described = answerWords({ ...ANSWER.report, lap });
  assert.equal(described.headline, "No load stated yet");
  assert.match(described.detail, /State a load per unit width/);
  // an adhesive that states no shear strength gets no limit load
  const { elastic_limit_load: _limit, ...noLimit } = ANSWER.report.lap.answer!;
  assert.match(answerWords({ ...ANSWER.report, lap: { ...ANSWER.report.lap, answer: noLimit } }).detail, /states no shear strength, so no elastic limit load is given\.$/);
});

test("the engine's names read inside a sentence, and a headline closes as one", () => {
  assert.equal(inSentence("Ledge of step 2"), "the ledge of step 2");
  assert.equal(inSentence("The whole patch"), "the whole patch");
  assert.equal(inSentence("Laminate ply 6 (-45°)"), "laminate ply 6 (−45°)");
  assert.equal(layupText([45, 0, -45, 90]), "[45/0/−45/90]");
  assert.equal(sentence("Under 100 N/mm: largest bondline shear 11.55 MPa"), "Under 100 N/mm: largest bondline shear 11.55 MPa.");
  assert.equal(sentence("Done. "), "Done.");
});

test("what a solve of the slice still needs is one sentence, and nothing when it can be solved", () => {
  assert.equal(needsWords(ANSWER.needs), "");
  assert.equal(needsWords([{ path: "adhesive.poisson", words: "the adhesive's Poisson's ratio" }, { path: "applied.load", words: "a load per unit width that is not zero" }]),
    "The solve of the slice still needs the adhesive's Poisson's ratio; a load per unit width that is not zero.");
});

test("the solved slice beside the hand calculation: the two peaks, the limit loads and what comes first, the limit never called a strength", () => {
  const words = sliceWords(SOLVE.report);
  assert.equal(words.shear, "Largest shear 11.55 MPa, 37.29 mm from the middle (the adhesive on the ledge of step 2); by hand 12.65 MPa.");
  assert.equal(words.peel, "Largest peel 4.164 MPa, 62.45 mm from the middle (the adhesive under the cover plies); it reaches the peel strength at 960.7 N/mm.");
  assert.match(sliceWords({ ...SOLVE.report, peel_limit_load: null }).peel, /; not judged: the adhesive states no peel strength\.$/);
  assert.equal(words.limit, `The adhesive reaches its elastic limit in shear at 259.8 N/mm; by hand 237.1 N/mm. ${NOT_THE_STRENGTH}`);
  assert.match(words.ply, /^First ply by maximum stress: laminate ply 6 \(−45°\), transverse tension, at 460\.3 N\/mm, 37\.46 mm from the middle\.$/);
  assert.equal(words.first, "First, the adhesive reaches its elastic limit in shear, at 259.8 N/mm.");
  assert.match(modelWords(SOLVE.report), /^Solved as 6,344 eight-node plane elements held flat, 38,838 equations, elements [\d.]+ to [\d.]+ mm long, in 3 s\. /);
  assert.doesNotMatch(modelWords(SOLVE.report), /calculix/i); // the page names no tool (ADR-0091)
  const onTop = sliceWords(EXTERNAL_SOLVE.report);
  assert.match(onTop.shear, /^Largest shear 13\.49 MPa, .*; by hand 21\.33 MPa\.$/);
  assert.match(onTop.limit, /at 222\.5 N\/mm; by hand 140\.7 N\/mm\. Not the repair's strength/);
  // the headline the solver tool writes is the same answer
  assert.match(SOLVE.headline, /largest bondline shear 11\.55 MPa \(hand calculation 12\.65\), largest peel 4\.164 MPa/);
});

test("the report lists what the description states, grouped as the page's steps, and only what it states", () => {
  const groups = statedGroups(EXAMPLE_REPAIR);
  assert.deepEqual(groups.map((g) => g.title), ["Repair", "Laminate", "Damage and steps", "Patch", "Cover plies", "Adhesive", "Panel and load"]);
  const rows = Object.fromEntries(groups.flatMap((g) => g.rows.map(([name, value]) => [`${g.title}: ${name}`, value])));
  assert.equal(rows["Repair: Kind"], "Flush, in a stepped cut");
  assert.equal(rows["Laminate: Ply material"], "IM7 / 8552");
  assert.equal(rows["Laminate: ν23"], "0.45");
  // the ply's four fracture energies (ADR-0141), as the file states them
  assert.deepEqual(["fibre break, pulled", "fibre break, pressed", "matrix crack, opened", "matrix crack, slid"].map((name) => rows[`Laminate: Energy of a ${name}`]),
    ["80 N/mm", "80 N/mm", "0.3 N/mm", "0.8 N/mm"]);
  assert.equal(rows["Laminate: Plies, bottom ply first"], "[45/0/−45/90/90/−45/0/45], 8 plies");
  assert.equal(rows["Damage and steps: Step length"], "12.5 mm");
  assert.equal(rows["Damage and steps: Plies in each step"], undefined); // left out of the file, so left out of the report
  assert.equal(rows["Patch: Ply material"], "The laminate's");
  assert.equal(rows["Cover plies: Cover plies"], "[45], 1 ply");
  assert.equal(rows["Adhesive: Shear modulus"], "1000 MPa");
  assert.equal(rows["Adhesive: Peel strength"], "40 MPa");
  assert.equal(rows["Adhesive: Fracture energy, peel"], "0.5 N/mm");
  assert.equal(rows["Adhesive: Fracture energy, shear"], "2 N/mm");
  const without = statedGroups(withValue(withValue(EXAMPLE_REPAIR, "adhesive.peel_energy", undefined), "adhesive.shear_energy", undefined));
  assert.ok(!without.flatMap((g) => g.rows).some(([name]) => /Fracture energy/.test(name))); // left out of the file, so left out of the report
  assert.equal(rows["Panel and load: Load per unit width"], "100 N/mm");
  const onTop = statedGroups(EXTERNAL_REPAIR);
  assert.deepEqual(onTop.map((g) => g.title), ["Repair", "Laminate", "Hole and steps", "Patch", "Adhesive", "Panel and load"]);
  assert.deepEqual(onTop[3].rows, [["Ply material", "The laminate's"], ["Patch plies", "[0/45/−45/0/0/90], 6 plies"], ["Overlap past the hole", "15 mm"], ["Shape", "round"]]);
});

test("two descriptions are the same repair value for value, and the limits are said the same wherever a number is read", () => {
  assert.ok(sameRepair(EXAMPLE_REPAIR, JSON.parse(JSON.stringify(EXAMPLE_REPAIR))));
  assert.ok(!sameRepair(EXAMPLE_REPAIR, withValue(EXAMPLE_REPAIR, "applied.load", 120)));
  assert.ok(!sameRepair(null, EXAMPLE_REPAIR));
  assert.equal(LIMITS.length, 9);
  assert.ok(LIMITS.some((line) => /worked for a pull alone/.test(line) && /whether its panel buckles is not checked/.test(line)));
  assert.ok(LIMITS.some((line) => /shears as it is pulled/.test(line) && /is not done for it, since it would read too strong/.test(line)));
  assert.ok(LIMITS.some((line) => /the laminate's own plies never do; crushing across the fibres is not followed/.test(line) && /the load it carries in this model is not the repair's strength/.test(line)));
  assert.ok(LIMITS.some((line) => /not where the repair fails/.test(line)));
  assert.ok(LIMITS.some((line) => /the load at which the bond lets go is not the repair's strength/.test(line)));
});

test("the bond followed until it lets go, in the page's words: the load in this model, where it first softens, never a strength (ADR-0140)", () => {
  const words = bondWords(BOND.report);
  assert.equal(words.headline, "The bond lets go at 1,321 N/mm in this model");
  assert.equal(words.short, `It first softens at 209 N/mm. ${LET_GO_IS_NOT_THE_STRENGTH}`);
  assert.equal(words.card, "it first softens at 209 N/mm and lets go at 1,321 N/mm in this model. Not the repair's strength. No factor of safety is applied.");
  assert.equal(words.softens, "The bond first softens at 209 N/mm, 37.35 mm from the middle (the adhesive on the ledge of step 2): the shear stress there is 30 MPa, with the bond pressed together by 12.17 MPa." + BOND_ONSET_UNSETTLED);
  assert.equal(words.letsGo, "In this model the bond lets go at 1,321 N/mm: the load grows no further, and falls as the bond parts. The panel's end has then moved 2.24 mm.");
  assert.equal(words.extent, "At that load 18.48 mm of the bond's 62.1 mm is softening and none has parted.");
  assert.equal(words.after, "The run went on until the load had fallen to 1,159 N/mm; by then 1.323 mm had parted, first 35.5 mm from the middle (the adhesive on the ledge of step 2).");
  assert.equal(words.law, "The bond starts to soften at 30 MPa in shear and 40 MPa in peel, and has parted once 2 N/mm in shear or 0.5 N/mm in peel is spent on it.");
  assert.match(bondModelWords(BOND.report), /^Followed as 3,045 eight-node plane elements held flat, with the bond as 319 pairs of points along its 62\.1 mm, through 43 states of growing damage, in 10 s\. /);
  assert.doesNotMatch(bondModelWords(BOND.report), /anisotropy_fea|solver|moose|calculix/i); // the page names no tool (ADR-0091)
  for (const text of Object.values(words)) assert.doesNotMatch(text.replace(LET_GO_IS_NOT_THE_STRENGTH, ""), /strength of the repair|the repair fails|failure load|margin|passes|carries the load/i);
  // the patch bonded on top: softens first at the patch's edge
  const onTop = bondWords(EXTERNAL_BOND.report);
  assert.equal(onTop.headline, "The bond lets go at 866.9 N/mm in this model");
  assert.match(onTop.softens, /^The bond first softens at 170\.7 N\/mm, 52\.5 mm from the middle \(the adhesive under the patch\): the shear stress there is /);
  // a run that ended before the load fell names no such load
  const held = bondWords({ ...BOND.report, let_go: null, ended: "stalled" });
  assert.equal(held.headline, "No load at which the bond lets go was found");
  assert.equal(held.short, "The path could not be followed further. The largest load reached is 1,321 N/mm. No factor of safety is applied.");
  assert.equal(held.extent, "");
  assert.equal(held.card, "no load at which it lets go was found. The path could not be followed further. The largest load reached is 1,321 N/mm. No factor of safety is applied.");
  // a run cut short by its time says so, and what makes a model it finishes (ADR-0140 amendment 4)
  assert.equal(bondWords({ ...BOND.report, let_go: null, ended: "time" }).short,
    "The run reached the time it is given before the load fell; a shorter panel, longer steps or fewer plies make a model it finishes. The largest load reached is 1,321 N/mm. No factor of safety is applied.");
  // the path's states: the load, the panel's end and the bond past its strength, one of each a state, the last three never falling
  const curve = BOND.report.curve;
  assert.deepEqual([curve.end_movement.length, curve.damaged_length.length, curve.parted_length.length], [curve.load.length, curve.load.length, curve.load.length]);
  assert.ok(curve.damaged_length.every((v, i) => i === 0 || v >= curve.damaged_length[i - 1]));
  assert.equal(BOND.report.let_go!.damaged_length, BOND.report.let_go!.softening_length + BOND.report.let_go!.parted_length);
  // beside the bond's load: a ply of the solved slice that reaches a strength at a lower one, since the run leaves the plies' damage out
  assert.equal(plyBefore(BOND.report, SOLVE.report), "Before that load, in the solved slice, laminate ply 6 (−45°) reaches a strength at 460.3 N/mm: from there the plies' damage, which this run leaves out, would change the answer.");
  assert.equal(plyBefore(BOND.report, null), "");
  assert.equal(plyBefore(BOND.report, { ...SOLVE.report, first_ply: null }), "");
  assert.equal(plyBefore(BOND.report, { ...SOLVE.report, first_ply: { ...SOLVE.report.first_ply!, load: 2000 } }), "");
  assert.equal(plyBefore({ ...BOND.report, let_go: null }, SOLVE.report), "");
  // what following the bond needs is one sentence, and the answer says there is nothing more to state for the examples
  assert.deepEqual([ANSWER.bond_needs, EXTERNAL.bond_needs], [[], []]);
  assert.equal(bondNeedsWords([]), "");
  assert.equal(bondNeedsWords([{ path: "adhesive.peel_energy", words: "the bond's fracture energy in peel" }, { path: "adhesive.shear_energy", words: "the bond's fracture energy in shear" }]),
    "To follow the bond until it lets go, the repair still needs the bond's fracture energy in peel; the bond's fracture energy in shear.");
  // a fracture energy is stated as a force per length, the load's unit in every system
  assert.deepEqual(ADHESIVE_FIELDS.slice(5).map((f) => [f.path, f.unit, f.optional]), [["adhesive.peel_energy", "energy", true], ["adhesive.shear_energy", "energy", true]]);
  for (const system of ["mm-MPa", "SI", "US", "psi"] as const) assert.equal(REPAIR_UNIT_LABELS[system].energy, REPAIR_UNIT_LABELS[system].load);
});

test("the repair carried until it cannot hold the load, in the page's words: what it carries in this model and what it does not, what had failed, never a strength (ADR-0141)", () => {
  const report = PLIES.report!, words = pliesWords(report);
  assert.equal(words.headline, "This mesh gives 1,159 N/mm in this model");
  assert.equal(words.bracket, "It holds 1,159 N/mm and does not hold 1,164 N/mm.");
  assert.equal(words.short, `It does not carry 1,164 N/mm. A break had begun by then, so these loads are what this mesh gives and may read high. ${CARRIES_IS_NOT_THE_STRENGTH}`);
  assert.equal(words.card, "this mesh gives 1,159 N/mm in this model and not 1,164 N/mm; a break had begun by then, so it may read high. Not the repair's strength. No factor of safety is applied.");
  assert.equal(words.softens, "The first softening is at 208 N/mm: the bond." + BOND_ONSET_UNSETTLED);
  assert.deepEqual(words.failed, [
    "15.12 mm of the bond's 62.1 mm is past its strength and still carrying, and none has parted.",
    "13 of the 6,322 elements of ply are broken across the fibres, 0 of them through; the worst is in patch ply 4 (45°), 37.41 mm from the middle.",
    "4,556 of the 6,322 elements of ply are cracked along the fibres, 39 of them through; the worst is in laminate ply 4 (90°), 13.69 mm from the middle.",
  ]);
  assert.equal(words.gives, "What gives is not settled by this run: at that load 15.12 mm of the bond is past its strength and still carrying, none has parted, and the plies are cracked with no fibres broken through. The slice comes apart before 1,164 N/mm, and the run does not say which lets go first.");
  assert.equal(words.mesh, "This is one mesh. Carry it on a finer one to see how far the load moves with the mesh.");
  assert.equal(words.panel, "", "a run made before the panel without its repair was carried says nothing of it");
  // the bond's crack in elements too long for it (ADR-0141 amendment 10): what the mesh gives, never a settled load, with no break begun
  const coarse = { ...report, unsettled: { matrix_side_by_side: 0, break_path_ratio: 1, break_path_coarser: false, break_set: false, break_band_ratio: 0, crack_strength_share: 0.273 } };
  const long = pliesWords(coarse);
  assert.equal(long.headline, "This mesh gives 1,159 N/mm in this model");
  assert.equal(long.unsettled, "Some elements are too long for a crack in the bond to run through at the bond's own strength, so there its strength was lowered, to 27 % of its own at the "
    + "least, and its fracture energy kept. The largest load held is what this mesh gives, not a settled value: a finer mesh says how far it moves.");
  assert.equal(long.short, `It does not carry 1,164 N/mm. ${LONG_FOR_CRACK_SHORT} ${CARRIES_IS_NOT_THE_STRENGTH}`);
  assert.equal(long.card, "this mesh gives 1,159 N/mm in this model and not 1,164 N/mm; the mesh is coarse for the bond's crack, so it is not a settled value. Not the repair's strength. No factor of safety is applied.");
  assert.deepEqual([meshGives(coarse), meshGives(report), meshGives(null)], [true, true, false]);
  const short = { ...coarse, unsettled: { ...coarse.unsettled, crack_strength_share: 1 } };
  assert.deepEqual([meshGives(short), pliesWords(short).headline, pliesWords(short).unsettled], [false, "The slice carries 1,159 N/mm in this model", ""]);
  // a break over the middle of the hole (ADR-0141 amendment 15): every place that gives the load says it may be too high, once
  const over = { ...report, load: { ...report.load, middle_break: true, whole_slice: undefined } }, loud = pliesWords(over);
  const times = (text: string) => text.split(MIDDLE_BREAK).length - 1;
  const job = { state: "done", report: over } as RepairPliesJob, calm = { state: "done", report } as RepairPliesJob;
  for (const text of [loud.bracket, loud.short, loud.card, pliesLine(job, false).text, pliesFinerLine(job, job).text]) assert.equal(times(text), 1, text);
  for (const text of [pliesFinerLine(job, calm).text, pliesFinerLine(calm, job).text]) assert.match(text, /^The two meshes were not carried alike: .* its load may be too high\./, "a stored run and a corrected one are not set beside each other");
  assert.match(loud.card, /Not the repair's strength\. No factor of safety is applied\.$/);
  assert.equal(times(pliesWords(over, over).mesh), 0, "said beside the load already");
  for (const text of [words.bracket, words.short, words.card, words.mesh]) assert.equal(times(text), 0);
  const timeUp = pliesWords({ ...over, load: { ...over.load, not_held: null } });
  assert.deepEqual([times(timeUp.bracket), times(timeUp.short), times(timeUp.card)], [1, 1, 1]);
  const shares = { held: 1650, not_held: 1657, why: "parted", ended: "closed", onset: { load: 624, what: "a crack" }, fibres_break: 1441, share: 0.7 };
  assert.match(pliesWords({ ...over, unrepaired: shares }).panel, /If the repair's load is too high, this share is too high by as much/);
  assert.doesNotMatch(pliesWords({ ...report, unrepaired: shares }).panel, /too high/);
  // a run that carried the whole slice from such a break (amendment 16) owes no warning, wherever its worst break is; a stored one says to carry it again
  const whole = { ...report, load: { ...report.load, middle_break: false, whole_slice: true }, at_held: { ...report.at_held, plies: [{ ...report.at_held.plies[0], crack: "fibre_tension" as const,
    worst: { ...report.at_held.plies[0].worst, r: 0 } }] } };
  assert.equal(middleBreakWords(whole), "");
  for (const text of [pliesWords(whole).bracket, pliesWords(whole).short, pliesWords(whole).card, pliesWords(whole).mesh]) assert.doesNotMatch(text, /too high/);
  assert.match(MIDDLE_BREAK, /Carry the repair again for a corrected load\.$/);
  // a run stored before the whole slice was carried is read from its breaks, whatever it says of the middle: across the fibres or the weft anywhere warns, along the fibres never
  const stored = (more: object, crack = "matrix", r = 30) => { const { whole_slice: _, ...load } = report.load;
    return { ...report, load: { ...load, ...more }, unsettled: { ...report.unsettled!, break_set: crack !== "matrix" },
      at_held: { ...report.at_held, plies: [{ ...report.at_held.plies[0], crack, worst: { ...report.at_held.plies[0].worst, r } }] } } as PliesReport; };
  for (const said of [{ middle_break: false }, { middle_break: undefined }]) {
    for (const crack of ["fibre_tension", "fibre_compression", "weft_tension", "weft_compression"]) {
      assert.equal(middleBreakWords(stored(said, crack)), OLD_BREAK);
      assert.equal(middleBreakWords(stored(said, crack, report.model.element_size / 2)), MIDDLE_BREAK);
    }
    assert.equal(middleBreakWords(stored(said)), "", "no break had begun: the half was exact up to there");
  }
  assert.equal(middleBreakWords(stored({ middle_break: undefined, patch_break: true })), OLD_BREAK, "a run made under the wider warning keeps one");
  const edge = stored({ middle_break: false }, "fibre_tension"), edgeWords = pliesWords(edge);
  for (const text of [edgeWords.bracket, edgeWords.short, edgeWords.card, pliesLine({ state: "done", report: edge } as RepairPliesJob, false).text]) assert.equal(text.split(OLD_BREAK).length - 1, 1, text);
  assert.match(pliesWords(edge, report).mesh, /^The two meshes were not carried alike: .* may be too high\. Carry the repair again on both meshes/);
  const other = { held: 1.02 * report.load.held, not_held: 1.03 * report.load.held, ended: "closed", why: "parted", sets: false, seconds: 1 };
  assert.equal(middleBreakWords(stored({ middle_break: false, whole: other })), OLD_BREAK_OTHER, "the other of two runs, read high, may be the lower one");
  assert.equal(middleBreakWords({ ...edge, load: { ...edge.load, whole_slice: true } }), "");
  // the same panel without its repair, carried alike (ADR-0141 amendment 3): the share of it the repair carries, and the two moduli
  const panel = { held: 1650, not_held: 1657, why: "parted", ended: "closed", onset: { load: 624, what: "a crack" }, fibres_break: 1441, share: 1185 / 1650 };
  const withPanel = pliesWords({ ...report, unrepaired: panel }).panel;
  assert.equal(withPanel, "The same panel without its repair, with the same plies, carries 1,650 N/mm and not 1,657 N/mm in this model: the repair carries 71.8 % of it.");
  const gripped = { ...report, model: { ...report.model, hold: "ends" as const }, load: { ...report.load, chord: { from: 0.001, to: 0.003, modulus: 42000, modulus_unit: "MPa" } },
    unrepaired: { ...panel, not_held: null, modulus: 48000, modulus_share: 0.875 } };
  assert.equal(pliesWords(gripped).panel, "The same panel without its repair, with the same plies, held flat (a symmetric strip with nothing bonded on stays flat under its pull), "
    + "carries at least 1,650 N/mm in this model: the repair carries at most 71.8 % of it. Its gauge reads a modulus of 48,000 MPa from 0.1 to 0.3 % strain; "
    + "the repaired strip's reads 42,000 MPa, 87.5 % of it.");
  assert.equal(pliesWords({ ...report, unrepaired_not_carried: "Its laminate is not symmetric, so pulled while gripped at its ends it would bend" }).panel,
    "The panel without its repair was not carried: its laminate is not symmetric, so pulled while gripped at its ends it would bend.");
  for (const text of [withPanel, pliesWords(gripped).panel]) assert.doesNotMatch(text, /\bstrength\b|failure load|ultimate|efficiency/i);
  assert.match(pliesModelWords(report), /^Carried as 6,322 eight-node plane elements held flat, none longer than 0\.361 mm \(a crack can soften in an element up to 0\.903 mm\), with the bond as 489 pairs of points, through 15 loads held and 1,248 solves, in 260 s\. /);
  assert.doesNotMatch(pliesModelWords(report), /anisotropy_fea|solver|moose|calculix/i); // the page names no tool (ADR-0091)
  // holds ended with a closing crack passing between open and closed are counted (ADR-0141 amendment 4); none, or a run made before, adds nothing
  assert.match(pliesModelWords(report), / One load was held with a crack at the point of closing passing between open and closed, the damage growing in neither and the two alike within 1 %\.$/);
  assert.doesNotMatch(pliesModelWords({ ...report, model: { ...report.model, flipped_holds: 0 } }), /closing/);
  assert.match(pliesModelWords({ ...report, model: { ...report.model, flipped_holds: 2 } }), / 2 loads were held with a crack at the point of closing passing between open and closed, the damage growing in neither and the two alike within 1 %\.$/);
  assert.match(pliesModelWords({ ...report, model: { ...report.model, flipped_holds: 1 } }), / One load was held with a crack/);
  for (const text of [words.headline, words.bracket, words.short, words.card, words.softens, words.gives, words.mesh, ...words.failed]) {
    assert.doesNotMatch(text.replace(CARRIES_IS_NOT_THE_STRENGTH, "").replace("Not the repair's strength.", ""), /strength of the repair|the repair fails|failure load|margin|passes|ultimate|\bstrength\b(?! and still)/i);
  }
  // the run's own numbers: the loads held rise to the largest, the end moves a little more than the undamaged laminate's would and
  // never away from it, and the counts at the largest load are the last level's
  const levels = report.levels, last = levels.at(-1)!;
  assert.equal(last.load, report.load.held);
  assert.equal(last.end_movement, report.load.end_movement);
  assert.ok(levels.every((l, i) => i === 0 || l.load > levels[i - 1].load));
  const elastic = levels[0].end_movement / levels[0].load; // before anything softens
  assert.ok(levels.every((l) => l.end_movement >= elastic * l.load * (1 - 1e-6) && l.end_movement < 1.1 * elastic * l.load));
  assert.equal(report.at_held.plies.find((row) => row.crack === "matrix")!.elements, last.matrix_cracked);
  assert.equal(report.at_held.plies.find((row) => row.crack === "fibre_tension")!.elements, last.fibre_broken);
  assert.ok(report.load.not_held! > report.load.held && (report.load.not_held! - report.load.held) / report.load.held <= 0.005);
  assert.ok(report.model.element_size <= 0.4 * report.model.longest_element * (1 + 1e-9));
  // a second run on a finer mesh says how far the load moved, and flags a move above 2 %
  const finer = PLIES_FINER.report!;
  assert.equal(PLIES_FINER.finer, 1);
  assert.equal(pliesWords(report, finer).mesh, "On a mesh a fifth finer (7,458 elements against 6,322) that mesh gives 1,162 N/mm: the load moves 0.31 % between the two meshes.");
  assert.match(pliesWords(report, { ...finer, load: { ...finer.load, held: 1100 } }).mesh, /that mesh gives 1,100 N\/mm: the load moves 5\.1 % between the two meshes\. That is more than 2 %: read the load with it in mind\.$/);
  // what first softens is named by its ply when it is a ply
  const place = { kind: "parent" as const, ply: 4, angle: 90, r: 51.2 };
  assert.equal(plyName({ kind: "patch", ply: 3, angle: -45, r: 1 }), "Patch ply 3 (−45°)");
  assert.equal(pliesWords({ ...report, onset: { load: 150, what: "a ply", crack: "matrix", place } }).softens, "The first softening is at 150 N/mm: a crack along the fibres in laminate ply 4 (90°), 51.2 mm from the middle.");
  assert.equal(pliesWords({ ...report, onset: { load: 150, what: "a ply", crack: "fibre", place: { ...place, ply: 2, angle: 0 } } }).softens, "The first softening is at 150 N/mm: a break across the fibres in laminate ply 2 (0°), 51.2 mm from the middle.");
  // what gives is read from the counts: the bond alone, both, or nothing yet
  const bondOnly = pliesWords({ ...report, at_held: { ...report.at_held, bond: { ...report.at_held.bond, parted: 2.5 }, plies: [] } });
  assert.equal(bondOnly.gives, "What gives is the bond: no ply has begun to fail at that load.");
  assert.deepEqual(bondOnly.failed, ["15.12 mm of the bond's 62.1 mm is past its strength and still carrying, and 2.5 mm has parted."]);
  assert.equal(pliesWords({ ...report, at_held: { ...report.at_held, bond: { ...report.at_held.bond, parted: 2.5 } } }).gives, "The bond and the plies have both begun to fail at that load.");
  // cracks along the fibres beside a bond past its strength do not say which lets go; fibres broken through, or a bond nowhere past its strength, do
  const counts = (more: { softening?: number; through?: number; crack?: "matrix" | "fibre_tension" }) => pliesWords({ ...report, at_held: { ...report.at_held, bond: { ...report.at_held.bond, softening: more.softening ?? 25.3 },
    plies: [{ crack: more.crack ?? "matrix", elements: 706, through: more.through ?? 0, worst: place }] } }).gives;
  for (const through of [0, 39]) assert.match(counts({ through }), /^What gives is not settled by this run: at that load 25\.3 mm of the bond is past its strength and still carrying, none has parted/);
  assert.match(counts({ crack: "fibre_tension" }), /^What gives is not settled by this run/);
  assert.equal(counts({ crack: "fibre_tension", through: 3 }), "The plies fail first: at that load fibres are broken through, and no part of the bond has parted.");
  assert.equal(counts({ softening: 0 }), "What gives is the plies: no part of the bond is past its strength at that load.");
  assert.doesNotMatch(pliesWords({ ...report, load: { ...report.load, not_held: null }, ended: "time" }).gives, /comes apart/);
  const nothing = pliesWords({ ...report, at_held: { ...report.at_held, bond: { ...report.at_held.bond, softening: 0, parted: 0 }, plies: [] } });
  assert.deepEqual([nothing.failed, nothing.gives], [["Nothing had failed yet at that load: the slice came apart within one step of it."], ""]);
  // a run whose time came first: the load it holds is a floor and is said as one, and a search cut short says so beside its two loads
  const open = pliesWords({ ...report, load: { ...report.load, not_held: null, spread: null }, ended: "time" });
  assert.equal(open.headline, "This mesh gives at least 1,159 N/mm in this model");
  assert.equal(open.bracket, "The run reached the time it is given before it found a load the slice cannot hold: it holds this load, and how much more this run does not say. A shorter panel makes a model it finishes.");
  assert.equal(open.card, "this mesh gives at least 1,159 N/mm in this model; a break had begun by then, so it may read high. Not the repair's strength. No factor of safety is applied.");
  assert.equal(pliesWords({ ...report, ended: "time" }).bracket, "It holds 1,159 N/mm and does not hold 1,164 N/mm. The run reached the time it is given before the two were brought nearer.");
  assert.equal(pliesWords({ ...report, ended: "levels" }).short, `It does not carry 1,164 N/mm. The run reached its limit of loads tried before the two were brought nearer. A break had begun by then, so these loads are what this mesh gives and may read high. ${CARRIES_IS_NOT_THE_STRENGTH}`);
});

test("a load the whole panel sets, and not the slice, says the panel's width, its line and that it may hold less", () => {
  const report = PLIES.report!, held = { ...report, load: { ...report.load, held: 188.4, not_held: 189, why: "panel", panel: { load: 189, line: 45, width: 91 } } };
  const why = "the whole panel, 91 mm wide with its hole, holds no more: its plies would part along a line at 45° to the load, through the hole from side to side. "
    + "That limit is worked by hand from the plies' strengths, and the panel may hold less";
  assert.equal(panelSlipWords(held), why);
  assert.equal(pliesWords(held).bracket, `It holds 188.4 N/mm and does not hold 189 N/mm: ${why}.`);
  assert.equal(orderWords(held).at(-1), `It does not hold 189 N/mm: ${why}.`);
  // a limit the slice does not reach is not spoken of
  assert.equal(panelSlipWords({ ...held, load: { ...held.load, why: "parted" } }), "");
});

test("the order in which a repair fails, in the page's words: the first softening at its own load, each other first between the two loads held it was found between, then the load it does not hold (ADR-0141 amendment 2)", () => {
  const report = PLIES.report!;
  // the example's own run: its bond softens first, then its laminate's 90 degree ply cracks, then a patch ply's fibres break
  assert.deepEqual(orderWords(report), [
    "At 208 N/mm, the bond first softens, 37.34 mm from the middle (the adhesive on the ledge of step 2).",
    "Between 274.8 and 316 N/mm, laminate ply 5 (90°) is the first to crack along its fibres, 24.96 mm from the middle.",
    "Patch ply 4 (45°) is the first to break across its fibres, 37.41 mm from the middle; the load it begins at is not known from this model: a break begins where its most strained point reaches the strength, and at a corner or the end of a cut that strain grows as the mesh is refined.",
    "It does not hold 1,164 N/mm: the slice comes apart under it.",
  ]);
  const order: PliesEvent[] = [
    { what: "matrix", load: 52.66, after: null, place: { kind: "parent", ply: 3, angle: 90, r: 8.964 } },
    { what: "bond_softens", load: 105.8, after: 92.02, place: { part: "Adhesive on the ledge of step 1", step: 1, r: 8.856 } },
    { what: "fibre_compression", load: 480, after: 468.7, place: { kind: "patch", ply: 2, angle: -45, r: 4 } },
    { what: "bond_parts", load: 485, after: 480, place: { part: "Adhesive on the ledge of step 1", step: 1, r: 9.1 } },
  ];
  assert.deepEqual(orderWords({ ...report, order }), [
    "At 52.66 N/mm, laminate ply 3 (90°) is the first to crack along its fibres, 8.964 mm from the middle.",
    "Between 92.02 and 105.8 N/mm, the bond first softens, 8.856 mm from the middle (the adhesive on the ledge of step 1).",
    "Between 468.7 and 480 N/mm, patch ply 2 (−45°) is the first to be crushed along its fibres, 4 mm from the middle.",
    "Between 480 and 485 N/mm, the bond first parts, 9.1 mm from the middle (the adhesive on the ledge of step 1).",
    "The patch starts to come off between 480 and 485 N/mm, where the bond first parts; at the largest load held 0 mm of its 62.1 mm of bond has parted.",
    "It does not hold 1,164 N/mm: the slice comes apart under it.",
  ]);
  // the patch's coming off is an engineer's design load for a repair: said beside the order, and where all the bond has parted
  // the load held is the panel's at its cut, not the repair's
  const levels = report.levels.map((level, k) => k === report.levels.length - 1 ? { ...level, bond_parted: 20.5 } : level);
  assert.equal(patchOffWords({ ...report, order, levels }), "The patch starts to come off between 480 and 485 N/mm, where the bond first parts; at the largest load held 20.5 mm of its 62.1 mm of bond has parted.");
  const off = report.levels.map((level, k) => k === report.levels.length - 1 ? { ...level, bond_parted: report.model.bond_length } : level);
  assert.match(patchOffWords({ ...report, order, levels: off }), /all of its bond has parted, so that load is what the panel carries at its cut with the patch off, not the repair's\.$/);
  assert.equal(patchOffWords(report), "", "the example's bond never parts first");
  // a hold cut off with its damage still growing says nothing of its load (ADR-0200): the load held is a least
  assert.equal(orderWords({ ...report, order, load: { ...report.load, why: "solves" } }).at(-1),
    "At 1,164 N/mm, its damage was still growing when the hold's turns ran out, so whether the slice holds it this run does not say.");
  const cutOff = pliesWords({ ...report, load: { ...report.load, why: "solves" } });
  assert.equal(cutOff.headline, "This mesh gives at least 1,159 N/mm in this model");
  assert.equal(cutOff.bracket, "It holds 1,159 N/mm. At 1,164 N/mm, its damage was still growing when the hold's turns ran out, so whether the slice holds it this run does not say.");
  assert.equal(cutOff.card, "this mesh gives at least 1,159 N/mm in this model; at 1,164 N/mm the run could not tell; a break had begun by then, so it may read high. Not the repair's strength. No factor of safety is applied.");
  assert.ok(cutOff.short.startsWith(cutOff.bracket) && !/does not carry/.test(cutOff.short));
  assert.equal(orderWords({ ...report, order, load: { ...report.load, not_held: null, spread: null } }).length, 5);
  assert.deepEqual(orderWords({ ...report, order: undefined }), [], "a run from before the order has none");
});

test("a woven ply (ADR-0197): the library's fabrics are woven by their record, a typed ply says so, its energies are its warp's, its weft's and its crack in shear, and its cracks are worded as its own", () => {
  const woven = REPAIR_MATERIALS.filter((m) => m.woven).map((m) => m.id);
  assert.ok(woven.includes("as4-8552s-pw") && !woven.includes("im7-8552"));
  const fabric = { ...EXAMPLE_REPAIR, parent: { library: "as4-8552s-pw", layup: [0, 90] } };
  assert.equal(isWoven(fabric, "parent"), true);
  assert.equal(isWoven(fabric, "patch"), true, "the patch is of the laminate's own ply unless said");
  assert.equal(isWoven(EXAMPLE_REPAIR, "parent"), false);
  // a typed ply turned woven keeps its warp's energies and its crack in shear, and loses the matrix crack that opens
  const typed = { ...EXAMPLE_REPAIR, parent: { name: "A fabric", E1: 60000, E2: 60000, G12: 4000, nu12: 0.05, ply_thickness: 0.2, layup: [0, 90],
    fibre_tension_energy: 60, fibre_compression_energy: 50, matrix_tension_energy: 0.3, matrix_shear_energy: 1.5 } };
  const turned = withWeave(typed, "parent", "woven");
  assert.deepEqual(turned.parent, { name: "A fabric", E1: 60000, E2: 60000, G12: 4000, nu12: 0.05, ply_thickness: 0.2, layup: [0, 90],
    fibre_tension_energy: 60, fibre_compression_energy: 50, matrix_shear_energy: 1.5, weave: "woven" });
  assert.equal(isWoven(turned, "parent"), true);
  assert.deepEqual(withWeave({ ...turned, parent: { ...(turned.parent as object), weft_tension_energy: 55 } }, "parent", "tape").parent,
    { name: "A fabric", E1: 60000, E2: 60000, G12: 4000, nu12: 0.05, ply_thickness: 0.2, layup: [0, 90], fibre_tension_energy: 60, fibre_compression_energy: 50,
      matrix_shear_energy: 1.5 });
  assert.deepEqual(WOVEN_ENERGY_FIELDS.map((f) => f.key), ["fibre_tension_energy", "fibre_compression_energy", "weft_tension_energy", "weft_compression_energy", "matrix_shear_energy"]);
  assert.ok(statedGroups(turned).some((group) => group.rows.some(([label, value]) => label === "Weave" && value === "Woven fabric")));
  // its cracks, in the run's words
  const report = PLIES.report!, place = { kind: "parent" as const, ply: 2, angle: 45, r: 6.5 };
  assert.equal(pliesWords({ ...report, onset: { load: 150, what: "a ply", crack: "shear", place } }).softens,
    "The first softening is at 150 N/mm: a crack in shear in laminate ply 2 (45°), 6.5 mm from the middle.");
  assert.equal(pliesWords({ ...report, onset: { load: 150, what: "a ply", crack: "weft", place: { ...place, angle: 0 } } }).softens,
    "The first softening is at 150 N/mm: a break across the weft in laminate ply 2 (0°), 6.5 mm from the middle.");
  const at = { ...report.at_held, plies: [{ crack: "shear" as const, elements: 12, through: 3, worst: place }, { crack: "weft_tension" as const, elements: 2, through: 0, worst: place }] };
  const failed = pliesWords({ ...report, at_held: at }).failed.join(" ");
  assert.match(failed, /are cracked in shear/);
  assert.match(failed, /are broken across the weft/);
  assert.deepEqual(orderWords({ ...report, order: [{ what: "shear", load: 100, after: null, place }, { what: "weft_compression", load: 300, after: 280, place }] }).slice(0, 2), [
    "At 100 N/mm, laminate ply 2 (45°) is the first to crack in shear, 6.5 mm from the middle.",
    "Between 280 and 300 N/mm, laminate ply 2 (45°) is the first to be crushed along its weft, 6.5 mm from the middle.",
  ]);
});

test("the deepest step is filled with patch plies unless a resin is stated, by its modulus and Poisson's ratio, in its own table (ADR-0199)", () => {
  assert.equal(pocketFill(EXAMPLE_REPAIR), "patch");
  const cast = withPocket(EXAMPLE_REPAIR, "resin");
  assert.equal(pocketFill(cast), "resin");
  assert.deepEqual(cast.pocket, { fill: "resin" }); // no resin constant is guessed: the engine asks for the ones left out
  assert.deepEqual(Object.keys(cast).slice(Object.keys(cast).indexOf("steps")), ["steps", "pocket", "cover", "adhesive", "panel", "applied"]);
  assert.deepEqual(POCKET_FIELDS.map((f) => f.path), ["pocket.E", "pocket.nu"]);
  const stated = withValue(withValue(cast, "pocket.E", 3800), "pocket.nu", 0.35);
  assert.match(repairToml(stated), /\n\[pocket\]\nfill = "resin"\nE = 3800\nnu = 0\.35\n\n\[cover\]/);
  assert.deepEqual(withPocket(stated, "resin").pocket, { fill: "resin", E: 3800, nu: 0.35 }); // chosen again, it keeps what it states
  assert.deepEqual(withPocket(stated, "patch"), EXAMPLE_REPAIR);
  const group = statedGroups(stated).find((g) => g.title === "Deepest step");
  assert.ok(group && group.rows[0][0] === "Filled with" && group.rows[0][1] === "Resin" && group.rows.length === 3);
  assert.equal(statedGroups({ ...stated, pocket: { fill: "resin", name: "An epoxy" } }).find((g) => g.title === "Deepest step")!.rows[0][1], "An epoxy (resin)");
  assert.equal(statedGroups(EXAMPLE_REPAIR).find((g) => g.title === "Deepest step"), undefined);
  assert.equal(PART_WORDS.resin, "Resin in the pocket");
});

test("the patch's plies may part from each other where the repair says, by a law stated in full, and the run's words say where and how much (ADR-0200)", () => {
  assert.equal(delaminationPlace(EXAMPLE_REPAIR), "none");
  assert.deepEqual(DELAMINATION_PLACES.map((d) => d.id), ["none", "plies", "groups"]);
  const parting = withDelamination(EXAMPLE_REPAIR, "plies");
  assert.equal(delaminationPlace(parting), "plies");
  assert.deepEqual(parting.delamination, { between: "plies" }); // the page fills in nothing of the law: the engine asks for the ones it needs
  assert.deepEqual(Object.keys(parting).slice(Object.keys(parting).indexOf("adhesive")), ["adhesive", "delamination", "panel", "applied"]);
  assert.deepEqual(DELAMINATION_FIELDS.map((f) => f.path.split(".")[1]), ["peel_stiffness", "shear_stiffness", "peel_strength", "shear_strength", "peel_energy", "shear_energy"]);
  assert.deepEqual(DELAMINATION_FIELDS.filter((f) => f.optional).map((f) => f.path.split(".")[1]), ["peel_stiffness", "shear_stiffness"],
    "the two stiffnesses may be left empty together, and the repair sets them from the plies beside the line");
  assert.equal(REPAIR_UNIT_LABELS["mm-MPa"].stiffness, "MPa/mm");
  assert.equal(REPAIR_UNIT_LABELS.US.stiffness, "ksi/in");
  let stated = withDelamination(parting, "groups");
  for (const [key, value] of [["peel_stiffness", 1e6], ["shear_stiffness", 1e6], ["peel_strength", 60], ["shear_strength", 90], ["peel_energy", 0.3], ["shear_energy", 1]] as const) {
    stated = withValue(stated, `delamination.${key}`, value);
  }
  assert.match(repairToml(stated), /\n\[delamination\]\nbetween = "groups"\npeel_stiffness = 1000000\n/);
  assert.deepEqual(withDelamination(stated, "plies").delamination, { ...(stated.delamination as object), between: "plies" }, "changed again, it keeps the law");
  assert.deepEqual(withDelamination(stated, "none"), EXAMPLE_REPAIR);
  const group = statedGroups(stated).find((g) => g.title === "Plies parting");
  assert.ok(group && group.rows[0][0] === "Between" && group.rows[0][1] === "Between groups of plies" && group.rows.length === 7);
  assert.deepEqual(group!.rows.slice(1).map(([, value]) => value.split(" ").at(-1)), ["MPa/mm", "MPa/mm", "MPa", "MPa", "N/mm", "N/mm"]);
  assert.equal(statedGroups(EXAMPLE_REPAIR).find((g) => g.title === "Plies parting"), undefined);
  // the run's words: the plies parting first, what had parted, and the order
  const report = PLIES.report!;
  const first = { ...report, onset: { load: 78.89, what: "the patch's plies parting, between patch plies 3 and 4", crack: "delamination" as const, place: null } };
  assert.equal(pliesWords(first).softens, "The first softening is at 78.89 N/mm: the patch's plies parting, between patch plies 3 and 4. That is where the shorter ply "
    + "ends, a corner whose stress grows as the mesh is refined, so this load moves with the mesh: it is not a settled value.");
  const line = (v: ReturnType<typeof repairVerdict>) => `${v.lead} ${v.text}${v.value ?? ""}${v.after}`;
  assert.equal(line(repairVerdict(ANSWER.report, { plies: first })), "Past its first limit at 100 N/mm. The patch's plies start to part from each other first, at 78.89 N/mm.");
  const at = { ...report.at_held, plies: [], bond: { ...report.at_held.bond, parted: 0 }, delamination: { softening: 1.89, parted: 4.87, length: 124.6 } };
  const words = pliesWords({ ...report, at_held: at });
  assert.ok(words.failed.includes("Of the 124.6 mm along which the patch's plies lie one on another, 4.87 mm has parted and 1.89 mm is past its strength and still holding."));
  assert.equal(words.gives, "The plies fail first: at that load the patch's plies have parted from each other, and no part of the bond has parted.");
  // which of the two loads is given, with the plies whole or free to part (ADR-0200 amendment 2)
  const whole = { held: 1185, not_held: 1190, ended: "closed", why: "parted", sets: false, seconds: 200 };
  const given = (one: Partial<typeof whole>) => pliesWords({ ...report, load: { ...report.load, whole: { ...whole, ...one } } }).bracket;
  assert.match(given({}), / With the patch's plies whole it carries 1,185 N\/mm; the lower load, with them free to part, is given\.$/);
  assert.match(given({ why: "solves" }), /it carries at least 1,185 N\/mm; the lower load/);
  assert.match(given({ sets: true }), / This is the load with the patch's plies whole\. Free to part they hold it too, .*so it is not given\.$/);
  assert.equal(wholeWords(report), "");
  const before = { ...report, model: { ...report.model, interface_length: 124.6 } };
  assert.match(wholeWords(before), /^This run was made with the patch's plies free to part alone, which can read higher .* Carry it again/);
  // a run the clock stopped has not found the lower load
  const stopped = wholeWords({ ...report, load: { ...report.load, not_held: null, whole } });
  assert.match(stopped, /it carries 1,185 N\/mm\. With them free to part the run stopped at the load given, .* the lower of the two may be higher than the load given\.$/);
  // runs from before and after are not set beside each other
  const after = { ...before, load: { ...report.load, whole } };
  assert.match(pliesWords(before, after).mesh, /^The two meshes were not carried alike/);
  assert.match(pliesWords(after, after).mesh, /^On a mesh a fifth finer/);
  // the other run's first softening, and the lower of the two loads at which the patch starts to come off
  const beside = pliesWords({ ...after, onset: { load: 300, what: "the bond", crack: "bond", beside: { load: 78.89, what: "the patch's plies parting, between patch plies 3 and 4", plies: "free" } } });
  assert.match(beside.softens, / With the patch's plies free to part it is at 78\.89 N\/mm: the patch's plies parting, between patch plies 3 and 4\.$/);
  const off = { load: 211.1, after: 183.6, plies: "whole" as const, sets: true };
  assert.match(patchOffWords({ ...after, patch_off: off }), /^The patch starts to come off between 183\.6 and 211\.1 N\/mm, where the bond first parts with the patch's plies whole; at the largest load held /);
  assert.match(patchOffWords({ ...after, patch_off: { ...off, plies: "free", sets: false } }), /with the patch's plies free to part; at the largest load held in the run that sets it /);
  assert.equal(patchOffWords({ ...after, patch_off: null }), "");
  // the load given lies between the two the other run's bond was found between: "no part has parted" is said of the run that sets the load
  const whole_ = { ...after, patch_off: { ...off, sets: false }, at_held: { ...at, bond: { ...at.bond, parted: 0 } } };
  assert.match(pliesWords(whole_).gives, /^The plies fail first: at that load in the run that sets it the patch's plies have parted/);
  assert.equal(pliesWords({ ...report, at_held: { ...at, delamination: { softening: 0, parted: 0, length: 124.6 } } }).failed.some((f) => /lie one on another/.test(f)), false);
  assert.deepEqual(orderWords({ ...report, order: [
    { what: "delamination_softens", load: 78.89, after: null, place: { part: "Between patch plies 3 and 4", step: null, r: 37.4 } },
    { what: "delamination_parts", load: 848.1, after: 737.5, place: { part: "Between patch plies 3 and 4", step: null, r: 37.32 } },
  ] }).slice(0, 2), [
    "At 78.89 N/mm, the patch's plies first soften between two of them, 37.4 mm from the middle (between patch plies 3 and 4).",
    "Between 737.5 and 848.1 N/mm, the patch's plies first part from each other, 37.32 mm from the middle (between patch plies 3 and 4).",
  ]);
  assert.equal(inSentence("Between patch ply 4 and cover ply 1"), "between patch ply 4 and cover ply 1");
});

test("a ply run is a job: one line while it is under way, when it ends without an answer, when the repair has changed, and when it is done (ADR-0141 amendment 1)", () => {
  const queued: RepairPliesJob = { ...PLIES, state: "queued", stage: null, stages_done: [], finished_at: null, headline: null, report: null };
  const running: RepairPliesJob = { ...queued, state: "running", stage: "raise", stages_done: ["build", "soften"] };
  assert.deepEqual(PLIES.stages, ["build", "soften", "raise", "close"]);
  assert.deepEqual([PLIES.state, PLIES.finer, PLIES.stages_done], ["done", 0, PLIES.stages]);
  assert.equal(pliesProgress(queued), "Waiting to start…");
  assert.deepEqual(PLIES.stages.map((stage) => pliesProgress({ ...running, stage })), [
    "Carrying the repair: building the model…", "Carrying the repair: carrying it to its first softening…", "Carrying the repair: raising the load…",
    "Carrying the repair: closing in on the largest load it holds…",
  ]);
  assert.equal(pliesProgress({ ...running, stage: null }), "Carrying the repair…");
  assert.equal(pliesProgress(PLIES), "");
  assert.deepEqual(pliesLine(running, false), { alert: false, text: "Carrying the repair: raising the load…" });
  assert.deepEqual(pliesLine(PLIES, false), { alert: false, text: `This mesh gives 1,159 N/mm in this model. It does not carry 1,164 N/mm. A break had begun by then, so these loads are what this mesh gives and may read high. ${CARRIES_IS_NOT_THE_STRENGTH}` });
  assert.deepEqual(pliesLine(PLIES, true), { alert: false, text: "The repair was carried as it was; it has changed since." });
  // refused or stopped: the service's own sentence, and one of the page's when it gave none
  const refused: RepairPliesJob = { ...queued, state: "refused", message: "The slice would have 52,000 elements, more than the 40,000 a run is given: a shorter panel makes a model it carries" };
  assert.deepEqual(pliesLine(refused, false), { alert: true, text: refused.message });
  assert.deepEqual(pliesLine({ ...queued, state: "stopped", message: null }, false), { alert: true, text: PLIES_NO_ANSWER });
  assert.deepEqual(pliesLine({ ...PLIES, report: null }, false), { alert: true, text: PLIES_NO_ANSWER });
  // the second run, on a finer mesh
  assert.deepEqual(pliesFinerLine(PLIES, { ...queued, finer: 1 }), { alert: false, text: "On the finer mesh: waiting to start…" });
  assert.deepEqual(pliesFinerLine(PLIES, { ...running, finer: 1, stage: "close" }), { alert: false, text: "On the finer mesh: closing in on the largest load it holds…" });
  assert.deepEqual(pliesFinerLine(PLIES, { ...running, finer: 1, stage: null }), { alert: false, text: "On the finer mesh: carrying the repair…" });
  assert.deepEqual(pliesFinerLine(PLIES, { ...refused, finer: 1 }), { alert: true, text: `The run on the finer mesh ended without an answer. ${refused.message}` });
  assert.deepEqual(pliesFinerLine(PLIES, { ...queued, state: "stopped", finer: 1 }), { alert: true, text: "The run on the finer mesh ended without an answer. Start it again." });
  assert.deepEqual(pliesFinerLine(PLIES, PLIES_FINER), { alert: false, text: "On a mesh a fifth finer (7,458 elements against 6,322) that mesh gives 1,162 N/mm: the load moves 0.31 % between the two meshes." });
  // the third, two steps finer, joins the two as a study and says how much of the load may still move (ADR-0141 amendment 7); the
  // example's load rises a little less at the second step, so the meshes say how much
  const SETTLED = "On three meshes (6,322, 7,458 and 9,008 elements) the load held is 1,159, 1,162 and 1,184 N/mm: the meshes do not close one way, so how far the load may still move is not known from them.";
  assert.deepEqual(pliesSettleLine({ ...queued, finer: 2 }), { alert: false, text: "Settling on three meshes: waiting to start…" });
  assert.deepEqual(pliesSettleLine({ ...running, finer: 2, stage: "close" }), { alert: false, text: "Settling on three meshes: closing in on the largest load it holds on the finest…" });
  assert.deepEqual(pliesSettleLine({ ...refused, finer: 2 }), { alert: true, text: `The run that settles the load ended without an answer. ${refused.message}` });
  assert.deepEqual(pliesSettleLine(PLIES_SETTLE), { alert: false, text: SETTLED });
  assert.deepEqual(PLIES_SETTLE.settles, [PLIES.job_id, PLIES_FINER.job_id]);
  assert.equal(pliesWords(PLIES.report!, PLIES_FINER.report!, PLIES_SETTLE.report!).mesh, `${pliesFinerLine(PLIES, PLIES_FINER).text} ${SETTLED}`);
  assert.equal(pliesWords(PLIES.report!, null, PLIES_SETTLE.report!).mesh, "This is one mesh. Carry it on a finer one to see how far the load moves with the mesh.");
  assert.equal(settleWords(PLIES_FINER.report!), ""); // a run that is no study's last says nothing of one
  assert.deepEqual(pliesSettleLine({ ...PLIES_SETTLE, report: { ...PLIES_SETTLE.report!, study: undefined } }),
    { alert: false, text: "The finest run did not join the two coarser runs, so the load is not settled. Settle it again." });
  const study = PLIES_SETTLE.report!.study!;
  const closing = { ...PLIES_SETTLE.report!, study: { ...study, estimate: { ...study.estimate!, left: 0.0236 } } };
  assert.equal(settleWords(closing), "On three meshes (6,322, 7,458 and 9,008 elements) the load held is 1,159, 1,162 and 1,184 N/mm: about 2.4 % of the load on the finest may still move with the mesh.");
  const open = { ...closing, study: { ...closing.study, estimate: { ...study.estimate!, left: null } } }; // steps that grow, or turn back
  assert.equal(settleWords(open), "On three meshes (6,322, 7,458 and 9,008 elements) the load held is 1,159, 1,162 and 1,184 N/mm: the meshes do not close one way, so how far the load may still move is not known from them.");
  const timed = { ...closing, study: { ...closing.study, meshes: [...study.meshes.slice(0, 2), { ...study.meshes[2], not_held: null, ended: "time" }] } };
  // a run stopped before it found its mesh's load (ADR-0141 amendment 16): never set beside the others, whatever the estimate stored says
  const cutShort = "With 6,322 and 7,458 elements the load held is 1,159 and 1,162 N/mm. With 9,008 the run did not finish: 1,184 N/mm is the most it was found to hold by then, "
    + "not that mesh's load. So the load is not settled, and how far it may still move is not known.";
  assert.equal(settleWords(timed), cutShort);
  assert.equal(settleWords({ ...timed, study: { ...timed.study, meshes: timed.study.meshes.map((mesh) => ({ ...mesh, not_held: mesh.not_held ?? 1230 })) } }), cutShort);
  const slow: RepairPliesJob = { ...PLIES_FINER, report: { ...PLIES_FINER.report!, ended: "time" } };
  assert.equal(pliesFinerLine(PLIES, slow).text, "On a mesh a fifth finer (7,458 elements against 6,322) that mesh gives at least 1,162 N/mm. The run on that mesh did not finish, "
    + "so how far the load moves between the two meshes is not known.");
  // what a run still needs, in the page's words for its fields: the example needs nothing, the patch on top states no fracture energies
  assert.deepEqual(ANSWER.ply_needs, []);
  assert.equal(pliesNeedsWords([]), "");
  assert.equal(pliesNeedsWords(EXTERNAL.ply_needs!), "To carry the repair until it cannot hold the load, it still needs the laminate ply's four fracture energies.");
  assert.equal(pliesNeedsWords([{ path: "patch.F1t", words: "the patch ply's strengths" }, { path: "patch.fibre_tension_energy", words: "x" }, { path: "adhesive.peel_energy", words: "the bond's fracture energy in peel" }]),
    "To carry the repair until it cannot hold the load, it still needs the patch ply's five strengths; the patch ply's four fracture energies; the bond's fracture energy in peel.");
  // cover plies of their own material are named as the cover's, never as the laminate's a second time
  assert.equal(pliesNeedsWords([{ path: "parent.F1t", words: "x" }, { path: "patch.F1t", words: "x" }, { path: "cover.F1t", words: "the cover ply's strengths" },
    { path: "cover.fibre_tension_energy", words: "x" }]),
    "To carry the repair until it cannot hold the load, it still needs the laminate ply's five strengths; the patch ply's five strengths; the cover ply's five strengths; the cover ply's four fracture energies.");
  assert.deepEqual(ENERGY_FIELDS.map((f) => f.key), ["fibre_tension_energy", "fibre_compression_energy", "matrix_tension_energy", "matrix_shear_energy"]);
});

test("a strip gripped at its ends says so, how far it bends and how near the solve that follows its turns is; a panel held flat says neither", () => {
  assert.deepEqual(PANEL_HOLDS.map((h) => h.id), ["flat", "ends"]);
  assert.equal(panelHeld(EXAMPLE_REPAIR), "flat");
  assert.equal(panelHeld(withValue(EXAMPLE_REPAIR, "panel.held", "ends")), "ends");
  const report = SOLVE.report;
  const gripped = { ...report, model: { ...report.model, hold: "ends" as const }, deflection: -0.0975,
    twin: { peak_shear: 0.0011, peak_peel: 0.0017, deflection: 0.0012, solver: "CalculiX", seconds: 15 } };
  const words = modelWords(gripped);
  assert.match(words, /^Solved as 6,344 eight-node plane elements gripped at their ends and free to bend, stiffened by the pull, /);
  assert.match(words, / Gripped, the strip bends: its middle moves 0\.0975 mm away from the patch's side\. A second solve that follows the strip as it turns is within 0\.2 % of this one on the largest stresses and the bend\.$/);
  assert.doesNotMatch(words, /calculix/i); // the page names no tool (ADR-0091), the twin's included
  assert.doesNotMatch(modelWords(report), /Gripped|bends/);
  assert.match(modelWords({ ...gripped, twin: undefined }), /the patch's side\.$/);
  assert.match(bondModelWords({ ...BOND.report, model: { ...BOND.report.model, hold: "ends" } }), /^Followed as 3,045 eight-node plane elements gripped at their ends and free to bend, stiffened by the pull, /);
});

test("a gripped strip's gauge is stated on the load's step and read as its test reads it: its strain, the chord modulus and the force over the strip", () => {
  // ADR-0196. The numbers are the solver's for the example made a strip 26 mm wide, gripped, under 100 N/mm, its 50 mm gauge on the back
  // face (fea/tests/test_repair_gauge.py builds the same strip).
  const strip = withValue(withValue(EXAMPLE_REPAIR, "panel.held", "ends"), "panel.gauge", 50);
  assert.deepEqual(panelGauge(EXAMPLE_REPAIR), { length: null, face: "back" });
  assert.deepEqual(panelGauge(strip), { length: 50, face: "back" });
  assert.deepEqual(panelGauge(withValue(strip, "panel.gauge_face", "front")), { length: 50, face: "front" });
  assert.equal(GAUGE_FIELD.path, "panel.gauge");
  assert.deepEqual(GAUGE_FACES.map((f) => f.id), ["back", "front"]);
  const panel = statedGroups(strip).find((g) => g.title === "Panel and load")!;
  assert.deepEqual(panel.rows.slice(-2), [["Gauge length", "50 mm"], ["Gauge on", "the back face"]]);
  const report = { ...SOLVE.report, model: { ...SOLVE.report.model, hold: "ends" as const, strip_width: 26 }, deflection: -0.0975,
    gauge: { length: 50, face: "back" as const, strain: 0.0011169052425254583, modulus: 63148.42990163087, modulus_unit: "MPa", from: 0.001, to: 0.003,
      thickness: 1.46304, loads: [89.26347553105063, 274.0408332976147] },
    twin: { peak_shear: 0.0011, peak_peel: 0.0017, deflection: 0.0012, gauge: 0.0007, solver: "CalculiX", seconds: 15 } };
  assert.equal(gaugeWords(report), "Its 50 mm gauge on the back face reads 0.1117 % strain under this load. From 0.1 % to 0.3 % strain, the load over the laminate's "
    + "1.463 mm thickness gives a modulus of 63,150 MPa, as a test reads it (the gauge reads 0.1 % at 89.26 and 0.3 % at 274 N/mm).");
  assert.equal(sliceWords(report).gauge, gaugeWords(report));
  assert.equal(gaugeWords(SOLVE.report), "");
  assert.match(modelWords(report), /within 0\.2 % of this one on the largest stresses and the bend, and on the gauge's strain\.$/);
  assert.equal(sliceWords(report).first, "First, the adhesive reaches its elastic limit in shear, at 259.8 N/mm (6.754 kN over the strip's 26 mm width).");
  assert.equal(overStrip(1185, 26, { force: "N/mm", length: "mm" }), " (30.81 kN over the strip's 26 mm width)");
  assert.equal(overStrip(20, 26, { force: "N/mm", length: "mm" }), " (520 N over the strip's 26 mm width)");
  assert.equal(overStrip(6000, 1.5, { force: "lb/in", length: "in" }), " (9,000 lb over the strip's 1.5 in width)");
  assert.equal(overStrip(1185, undefined, { force: "N/mm", length: "mm" }), "");
  const plies = PLIES.report!;
  const gauged = { ...plies, model: { ...plies.model, hold: "ends" as const, strip_width: 26, gauge: { length: 50, face: "back" as const, thickness: 1.46304 } },
    load: { ...plies.load, gauge_strain: 0.0091, nominal_stress: plies.load.held / 1.46304 },
    levels: plies.levels.map((level, i) => ({ ...level, gauge_strain: 0.001 * (i + 1) })) };
  const words = pliesWords(gauged);
  assert.equal(words.bracket, "It holds 1,159 N/mm (30.13 kN over the strip's 26 mm width) and does not hold 1,164 N/mm (30.26 kN over the strip's 26 mm width).");
  assert.equal(words.gauge, "At the largest load held its 50 mm gauge on the back face reads 0.91 % strain, and the load over the laminate's 1.463 mm thickness is 792 MPa.");
  assert.equal(pliesWords(plies).gauge, "");
});

test("a ply whose shear yields and softens (ADR-0203): six fields, all or none, kept with the material, and its yielding worded as no crack", () => {
  assert.deepEqual(SHEAR_FIELDS.map((f) => f.key), ["shear_yield", "shear_hardening", "shear_hardening_power", "shear_damage_onset", "shear_damage_rate", "shear_damage_most"]);
  assert.deepEqual(SHEAR_FIELDS.map((f) => f.unit ?? null), ["stress", "stress", null, "stress", null, null]);
  const law = { shear_yield: 40, shear_hardening: 1000, shear_hardening_power: 0.5, shear_damage_onset: 30, shear_damage_rate: 0.3, shear_damage_most: 0.6 };
  const stated = { ...EXAMPLE_REPAIR, parent: { ...(EXAMPLE_REPAIR.parent as object), ...law } };
  const rows = statedGroups(stated).flatMap((group) => group.rows.map((row) => row.join(": ")));
  assert.ok(rows.includes("Shear yield stress: 40 MPa") && rows.includes("Hardening power n: 0.5") && rows.includes("Largest shear damage: 0.6"));
  const patched = { ...EXAMPLE_REPAIR, patch: { name: "A fabric", E1: 60000, E2: 60000, G12: 4000, nu12: 0.05, ply_thickness: 0.2, ...law } };
  assert.equal(withLaminateMaterial(patched).patch, undefined, "the patch of the laminate's own ply keeps no shear law of its own");
  const report = PLIES.report!, place = { kind: "patch" as const, ply: 3, angle: 45, r: 12.5 };
  assert.equal(pliesWords({ ...report, onset: { load: 90, what: "a ply", crack: "shear_softening", place } }).softens,
    "The first softening is at 90 N/mm: the shear softening in patch ply 3 (45°), 12.5 mm from the middle.");
  const at = { ...report.at_held, bond: { ...report.at_held.bond, parted: 3 },
    plies: [{ crack: "shear_yield" as const, elements: 40, through: 0, worst: place }, { crack: "shear_softening" as const, elements: 60, through: 0, worst: place }] };
  const words = pliesWords({ ...report, at_held: at });
  assert.ok(words.failed.includes("40 of the 6,322 elements of ply are yielded in shear; the worst is in patch ply 3 (45°), 12.5 mm from the middle."), words.failed.join(" | "));
  assert.equal(words.gives, "What gives is the bond: no ply has begun to fail at that load.");
  assert.deepEqual(orderWords({ ...report, order: [{ what: "shear_softening", load: 90, after: null, place }, { what: "shear_yield", load: 140, after: 120, place }] }).slice(0, 2), [
    "At 90 N/mm, patch ply 3 (45°) is the first to soften in shear, 12.5 mm from the middle.",
    "Between 120 and 140 N/mm, patch ply 3 (45°) is the first to yield in shear, 12.5 mm from the middle.",
  ]);
});

test("a repair's answer as rows: the hand calculation's, the solved slice's beside it, and the limits only where no verdict says them", () => {
  assert.deepEqual(repairRows(ANSWER.report), [{ is: "Largest shear, by hand", value: "12.65 MPa" }, { is: "Where", value: "inner end of the ledge of step 1" }, { is: "Elastic limit", value: "237.1 N/mm" }]);
  assert.deepEqual(repairRows(ANSWER.report, SOLVE.report).map((r) => `${r.is}: ${r.value}`), ["Largest shear, by hand: 12.65 MPa", "Where: inner end of the ledge of step 1", "Largest shear, solved slice: 11.55 MPa",
    "Largest peel, solved slice: 4.164 MPa", "Elastic limit, by hand: 237.1 N/mm", "Elastic limit, solved slice: 259.8 N/mm"]);
  assert.equal(repairRows(ANSWER.report, SOLVE.report, false).length, 4);
  // with no load stated there is no stress to give, and the elastic limit stands alone
  assert.deepEqual(repairRows({ ...ANSWER.report, lap: { ...ANSWER.report.lap, load: undefined, answer: undefined, elastic_limit_load: 237.1 } } as typeof ANSWER.report), [{ is: "Elastic limit", value: "237.1 N/mm" }]);
});

test("a pushed repair's load is judged by its size, says its buckling was not checked, and is not followed to its end (ADR-0141 amendment 11)", () => {
  const PUSHED = "The load is a push, and whether the panel buckles before it is reached was not checked.";
  const at = (load: number) => ({ ...ANSWER.report, ...(load < 0 ? { not_checked: [PUSHED] } : {}), lap: { ...ANSWER.report.lap, load } });
  const limit = ANSWER.report.lap.answer!.elastic_limit_load!;
  assert.equal(repairVerdict(at(limit * 0.5)).tone, "holds");
  const within = repairVerdict(at(-limit * 0.5)), past = repairVerdict(at(-limit * 5));
  assert.match(within.lead, /^The adhesive is elastic at −/);
  assert.equal(within.tone, "none", "a pushed panel is never said to hold while its buckling was not checked");
  assert.ok(within.after.endsWith(PUSHED));
  assert.match(past.lead, /^The adhesive is past its elastic limit at −/);
  assert.equal(past.tone, "past");
  assert.ok(answerWords(at(-limit)).detail.endsWith(PUSHED));
  assert.doesNotMatch(answerWords(at(limit)).detail, /push/);
  const pull = "a pull, since this run follows a pull alone and the load stated is a push, under which plies can crush and the panel can buckle first";
  assert.equal(bondNeedsWords([{ path: "applied.load", words: pull }]), `To follow the bond until it lets go, the repair still needs ${pull}.`);
});

test("a slice that held only some plies to a strength says which it did not, beside the first limit it gives", () => {
  assert.equal(pliesNotChecked(SOLVE.report), ""); // the library's ply has its strengths
  const some = { ...SOLVE.report, plies: SOLVE.report.plies.map((p) => (p.kind === "patch" || p.kind === "cover" ? { ...p, strength_ratio: null, mode: null } : p)) };
  const line = "The patch's plies and the cover plies were not checked, as no strengths are stated for them, so one may reach its strength sooner.";
  assert.equal(pliesNotChecked(some), line);
  assert.ok(sliceWords(some).ply.endsWith(line) && repairVerdict(ANSWER.report, { slice: some }).after.includes(line));
  assert.equal(repairVerdict(ANSWER.report, { slice: SOLVE.report }).after.includes("not checked"), false);
  const none = { ...some, plies: some.plies.map((p) => ({ ...p, strength_ratio: null })), first_ply: null };
  assert.equal(sliceWords(none).ply, "No ply is checked: the materials state no strengths.");
});
