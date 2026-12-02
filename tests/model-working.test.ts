import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { closes, repairWorking, texNumber, wingWorking, type ShownWorking } from "../lib/model-working";
import { factorsOf, readWingAsk, wingAnswer, workingAgain, type WingSaid } from "../lib/wing-chat";
import { readRepairAsk, repairAnswer, workingOf, type RepairHeld } from "../lib/repair-chat";
import { CHECK_NAMES, type WingAnswer } from "../lib/wing";
import { EXAMPLE_REPAIR, EXTERNAL_REPAIR, type RepairAnswer, type RepairBond, type RepairSolve } from "../lib/repair";
import { bannedIn } from "../lib/studio-copy";

// The working behind the wing's and the repair's answers (results plan, slice 6; ADR-0160), on the engine's answers to the example wing,
// the wing with spar caps, and the flush and external repairs by hand, solved and followed: every value put in and every result is the
// report's own, and a reader who repeats a step on a calculator, from the values as shown (six figures), meets its result within the
// rounding of those figures.
const WING: WingAnswer = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf8"));
const CAPS: WingAnswer = JSON.parse(readFileSync("tests/fixtures/wing/caps-answer.json", "utf8"));
const read = <T>(name: string): T => JSON.parse(readFileSync(`tests/fixtures/repair/${name}.json`, "utf8")) as T;
const ANSWER = read<RepairAnswer>("example-answer"), SOLVE = read<RepairSolve>("example-solve"), BOND = read<RepairBond>("example-bond");
const EXTERNAL = read<RepairAnswer>("external-answer"), EXTERNAL_SOLVE = read<RepairSolve>("external-solve");
const HAND: RepairHeld = { repair: EXAMPLE_REPAIR, report: ANSWER.report, slice: null, sliceStale: false, needs: [] };
const SOLVED: RepairHeld = { ...HAND, slice: SOLVE.report };
const FOLLOWED: RepairHeld = { ...SOLVED, bond: BOND.report };
const OUTSIDE: RepairHeld = { repair: EXTERNAL_REPAIR, report: EXTERNAL.report, slice: EXTERNAL_SOLVE.report, sliceStale: false, needs: [] };

/** A value as a step shows it, read back as a calculator would take it. */
const asShown = (value: number, figures = 6): number => Number(texNumber(value, figures));
/** A step repeated from the values as shown meets the report's result within the rounding of its two inputs to six figures (half a unit
 * in the sixth figure of each, 5 × 10⁻⁶ of it). */
const meets = (repeated: number, reported: number, what: string) =>
  assert.ok(Math.abs(repeated - reported) <= 1.1e-5 * Math.abs(reported), `${what}: ${repeated} by hand from the values shown, ${reported} reported`);
const stepOf = (w: ShownWorking, id: string) => w.steps.find((s) => s.id === id)!;

test("the wing's working: each check of each case, its stresses, strength, ratio and margins the report's own (ADR-0160)", () => {
  let worked = 0;
  for (const answer of [WING, CAPS]) {
    const factors = factorsOf(answer.wing)!;
    assert.deepEqual(factors, { ultimate: 1.5, proof: 1.25, criterion: "max_stress" });
    for (const kase of answer.report.cases) {
      for (const check of CHECK_NAMES) {
        const c = kase.checks[check];
        const w = wingWorking(answer.report, check, kase, factors);
        if (c.strength_ratio === null || c.margin_ultimate === null || !Number.isFinite(c.strength_ratio)) { assert.equal(w, null); continue; }
        assert.ok(w, `${check}, case ${kase.number}`);
        worked += 1;
        const margin = stepOf(w, "margin");
        assert.deepEqual(margin.equations.map((e) => e.result?.value), [c.margin_ultimate, c.margin_proof]);
        // MS = R / FS − 1 at the figures shown
        meets(asShown(c.strength_ratio) / 1.5, c.margin_ultimate + 1, `${check}, case ${kase.number}, MS + 1`);
        if (check === "skin plies" || check === "spar plies") {
          assert.deepEqual(stepOf(w, "stress").given.map((g) => g.value), c.ply_stress);
          const ratio = stepOf(w, "criterion");
          assert.equal(ratio.equations[0].result!.value, c.strength_ratio);
          const strength = answer.report.material.strengths.find((s) => s.role === { "longitudinal tension": "F1t", "longitudinal compression": "F1c", "transverse tension": "F2t",
            "transverse compression": "F2c", "in-plane shear": "F6" }[c.mode!])!;
          assert.equal(ratio.given[0].value, strength.value);
          const index = c.mode!.startsWith("longitudinal") ? 0 : c.mode!.startsWith("transverse") ? 1 : 2;
          meets(asShown(strength.value) / asShown(Math.abs(c.ply_stress![index])), c.strength_ratio, `${check}, case ${kase.number}, R`);
        } else {
          assert.deepEqual(stepOf(w, "buckling").given.map((g) => g.value), [c.strength_ratio]);
        }
      }
    }
  }
  assert.ok(worked > 200, `${worked} checks worked`);
});

test("the founder's spar answer: its working is τ12 against F6, then the margin, in the report's figures", () => {
  const said = wingAnswer(readWingAsk("What is the highest stress in the spar?"), WING.report, WING.wing);
  const w = said.working!;
  assert.equal(w.title, "Spar web strength +0.261, case 6");
  assert.equal(w.where, "Front spar at the root, its 45° ply, case 6 (Positive high angle of attack), by the hand calculation.");
  assert.deepEqual(w.steps.map((s) => [s.id, s.source]), [["stress", "Laminate theory, 13. Wing"], ["criterion", "Laminate theory, 5. Failure"], ["margin", "Laminate theory, 13. Wing"]]);
  assert.deepEqual(w.steps.flatMap((s) => s.equations.map((e) => e.substituted)), [
    "R = \\frac{79.0829}{41.8244} = 1.891", "MS = \\frac{1.89083}{1.5} - 1 = 0.2606", "MS_{proof} = \\frac{1.89083}{1.25} - 1 = 0.5127"]);
  assert.equal(stepOf(w, "criterion").note, "σ1 −78.4318 and σ2 15.5774 MPa are further from their own strengths.");
  assert.deepEqual(w.words, [
    "The ply's stresses at limit load: σ1 −78.4318, σ2 15.5774, τ12 −41.8244 MPa.",
    "Strength ratio by maximum stress: R = F6 / |τ12| = 79.0829 / 41.8244 = 1.891.",
    "Margin at ultimate load: MS = R / 1.5 − 1 = +0.261; at proof load R / 1.25 − 1 = +0.513.",
  ]);
  // every answer that names a check carries the working of it; one with no check (the mass) carries none
  for (const message of ["which part fails first", "does the skin pass?", "web buckling margin", "highest stress in the skin"]) {
    assert.ok(wingAnswer(readWingAsk(message), WING.report, WING.wing).working, message);
  }
  assert.equal(wingAnswer(readWingAsk("how heavy is it?"), WING.report, WING.wing).working, undefined);
});

test("a criterion other than maximum stress gets the engine's ratio, with no formula of the page's", () => {
  const kase = WING.report.cases.find((c) => c.number === 6)!;
  const w = wingWorking(WING.report, "spar plies", kase, { ultimate: 1.5, proof: null, criterion: "tsai_hill" })!;
  const ratio = stepOf(w, "criterion");
  assert.equal(ratio.title, "Strength ratio by Tsai-Hill");
  assert.deepEqual(ratio.equations, [{ formula: null, substituted: "R = 1.891", result: { symbol: "R", value: kase.checks["spar plies"].strength_ratio, unit: "-" } }]);
  assert.equal(stepOf(w, "margin").equations.length, 1, "no proof margin without a proof factor");
});

test("a step that does not close is not written: the working is left out rather than shown beside another number", () => {
  const kase = structuredClone(WING.report.cases.find((c) => c.number === 6)!);
  kase.checks["spar plies"].margin_ultimate = 0.3; // not 1.891 / 1.5 − 1
  assert.equal(wingWorking(WING.report, "spar plies", kase, factorsOf(WING.wing)!), null);
  const old = structuredClone(WING.report.cases.find((c) => c.number === 6)!);
  delete old.checks["spar plies"].ply_stress; // a run made before the engine kept a ply's stresses
  assert.equal(wingWorking(WING.report, "spar plies", old, factorsOf(WING.wing)!), null);
  assert.equal(wingWorking(WING.report, "spar plies", WING.report.cases[0], { ultimate: 2, proof: null, criterion: "max_stress" }), null, "another ultimate factor");
  assert.equal(closes(1.0000001, 1), true);
  assert.equal(closes(1.00001, 1), false);
});

test("the repair's working: the slice's peak, the adhesive's strength, each limit and the hand calculation beside it, the report's own", () => {
  for (const held of [SOLVED, OUTSIDE]) {
    const slice = held.slice!, hand = held.report!.lap.answer!;
    const w = workingOf(held)!;
    assert.deepEqual(w.steps.map((s) => s.id), ["peak", "elastic", "hand", "first"]);
    assert.deepEqual(stepOf(w, "peak").given.map((g) => g.value), [slice.load, Math.abs(slice.bond.peak_shear.value), 30]);
    assert.equal(stepOf(w, "elastic").equations[0].result!.value, slice.elastic_limit_load);
    assert.equal(stepOf(w, "hand").equations[0].result!.value, hand.elastic_limit_load);
    const first = stepOf(w, "first");
    assert.deepEqual(first.equations.map((e) => e.result!.value), [slice.peel_limit_load, slice.first_ply!.load, slice.first!.load]);
    // N τp / τmax, N σp / σpeel and N R from the values as shown give the results as shown
    meets(asShown(slice.load) * 30 / asShown(Math.abs(slice.bond.peak_shear.value)), slice.elastic_limit_load!, "the slice's elastic limit");
    meets(asShown(held.report!.lap.load!) * 30 / asShown(Math.abs(hand.peak_shear.value)), hand.elastic_limit_load!, "the elastic limit by hand");
    meets(asShown(slice.load) * 40 / asShown(slice.bond.peak_peel.value), slice.peel_limit_load!, "the peel limit");
    meets(asShown(slice.load) * asShown(slice.first_ply!.strength_ratio!), slice.first_ply!.load, "the first ply");
  }
  const w = workingOf(SOLVED)!;
  assert.equal(w.title, "First limit 260.8 N/mm");
  assert.deepEqual(w.words, [
    "Largest shear in the solved slice: τmax 11.5046 MPa under N 100 N/mm; the adhesive's shear strength τp 30 MPa.",
    "Load at the adhesive's elastic limit: N τp / τmax = 100 × 30 / 11.5046 = 260.8 N/mm.",
    "By hand: τmax 12.5766 MPa, at the inner end of the ledge of step 1; N τp / τmax = 100 × 30 / 12.5766 = 238.5 N/mm.",
    "Peel: N σp / σpeel = 100 × 40 / 4.11249 = 972.6 N/mm.",
    "First ply, laminate ply 6 (−45°): N R = 100 × 4.66069 = 466.1 N/mm.",
    "First as the load grows: the adhesive reaches its elastic limit in shear, at 260.8 N/mm.",
  ]);
  // by hand alone, before a slice is solved; and with the bond followed, said to have no formula
  const byHand = workingOf(HAND)!;
  assert.equal(byHand.title, "Elastic limit 238.5 N/mm by hand");
  assert.deepEqual(byHand.steps.map((s) => [s.id, s.source]), [["peak", "Laminate theory, 16. Stepped lap bond"], ["elastic", "Laminate theory, 16. Stepped lap bond"]]);
  assert.ok(workingOf(FOLLOWED)!.words.at(-1)!.startsWith("The bond followed is worked step by step as the load grows"));
  // no shear strength stated: no elastic limit, so no working
  assert.equal(repairWorking({ report: ANSWER.report, slice: null, shearStrength: null, peelStrength: null, runs: { bond: false, plies: false } }), null);
});

test("'show me the working' is read on both pages, and the repair's 'steps' stay the patch's", () => {
  for (const message of ["show me the working", "how was that calculated?", "give me the formula for the web buckling margin", "prove it", "derive the margin of the skin",
    "how did you get +0.059?", "step by step please"]) {
    const ask = readWingAsk(message);
    assert.equal(ask.route === "wing-result" && ask.topic, "working", message);
  }
  for (const message of ["show me the working", "how was the elastic limit calculated?", "give me the formulas", "show the math behind 260.8", "show me the calculation step by step"]) {
    const ask = readRepairAsk(message);
    assert.equal(ask.route === "repair-result" && ask.topic, "working", message);
  }
  for (const message of ["what are the steps?", "how many steps", "add a step", "give me the patch analysis", "what is the step length?"]) {
    const ask = readRepairAsk(message);
    assert.notEqual(ask.route === "repair-result" && ask.topic, "working", message);
  }
  // the wing's other questions are read as before
  assert.equal(readWingAsk("export the STEP file").route, "wing-command");
  assert.equal(readWingAsk("what is the highest stress in the spar?").route === "wing-result" && (readWingAsk("what is the highest stress in the spar?") as { topic: string }).topic, "stress");
});

test("the working of an answer: shown again for the answer before it, else the check named or the governing one", () => {
  const spar = wingAnswer(readWingAsk("What is the highest stress in the spar?"), WING.report, WING.wing);
  const again = workingAgain(readWingAsk("how was that calculated?"), spar)!;
  assert.equal(again.kind, "working");
  assert.equal(again.heading, "Spar web strength +0.261, case 6: the working");
  assert.deepEqual(again.mark, spar.mark);
  assert.equal(workingAgain(readWingAsk("show the working for the skin"), spar), null, "a part named is that part's");
  assert.equal(workingAgain(readWingAsk("which part fails first"), spar), null, "not a request for the working");
  const governing = wingAnswer(readWingAsk("show me the working"), WING.report, WING.wing);
  assert.equal(governing.heading, "Skin strength +0.059, case 6: the working");
  assert.deepEqual(governing.steps, ["Read the hand calculation of the 34 cases run", "Found the part with the lowest margin", "Marked it on the wing", "Wrote out its working from the report"]);
  assert.equal(wingAnswer(readWingAsk("show the working for the ribs"), WING.report, WING.wing).kind, "none");
  const repair = repairAnswer(readRepairAsk("show me the working"), SOLVED);
  assert.equal(repair.kind, "working");
  assert.equal(repair.heading, "First limit 260.8 N/mm: the working");
  assert.deepEqual(repair.mark, { peak: "shear" });
  // the repair's answers about its limits carry the working one tap deeper; a question of its size does not
  for (const message of ["give me the patch analysis", "what is the elastic limit", "what is the peel stress?", "which ply fails first?"]) {
    assert.ok(repairAnswer(readRepairAsk(message), SOLVED).working, message);
  }
  assert.equal(repairAnswer(readRepairAsk("how big is the repair?"), SOLVED).working, undefined);
});

test("every formula is one the typesetter reads, and no working names a tool (ADR-0091)", async () => {
  const katex = (await import("katex")).default;
  const workings: ShownWorking[] = [workingOf(SOLVED)!, workingOf(HAND)!, workingOf(FOLLOWED)!, workingOf(OUTSIDE)!];
  for (const answer of [WING, CAPS]) {
    for (const kase of answer.report.cases.slice(0, 6)) {
      for (const check of CHECK_NAMES) { const w = wingWorking(answer.report, check, kase, factorsOf(answer.wing)!); if (w) workings.push(w); }
    }
  }
  for (const w of workings) {
    for (const step of w.steps) {
      for (const row of step.given) katex.renderToString(row.symbol, { throwOnError: true, strict: "error" });
      for (const equation of step.equations) {
        if (equation.formula) katex.renderToString(equation.formula, { displayMode: true, throwOnError: true, strict: "error" });
        katex.renderToString(equation.substituted, { displayMode: true, throwOnError: true, strict: "error" });
      }
      assert.deepEqual(bannedIn(`${step.title}\n${step.text}\n${step.source}\n${step.note ?? ""}\n${step.given.map((g) => g.what).join("\n")}`), [], step.title);
    }
    assert.deepEqual(bannedIn([w.title, w.where, ...w.words, w.note].join("\n")), [], w.title);
  }
});

test("an answer's heading stays within 60 characters", () => {
  const said: WingSaid[] = ["show me the working", "show the working for the spar", "give me the formula for the web buckling margin", "how is the skin buckling margin calculated"]
    .map((m) => wingAnswer(readWingAsk(m), CAPS.report, CAPS.wing));
  for (const s of [...said, repairAnswer(readRepairAsk("show me the working"), SOLVED), repairAnswer(readRepairAsk("show me the working"), HAND)]) {
    assert.ok(s.heading.length <= 60, s.heading);
  }
});
