/** The working behind a wing's and a repair's answers (results plan, slice 6; ADR-0160): the steps from the engine's report to the
 * number an answer gives, each with the values put in, its formula with them in place, and the engine's own result. The page writes the
 * steps; it computes no number shown. A step is written only when it closes: its formula with the report's values gives the report's
 * result, to a relative 10⁻⁶. Values put in are written to six significant figures and results to four, as the coupon's working
 * (ADR-0103) is, and in its shape, so the same component typesets both. */
import { givenText } from "./result-working";
import type { WorkingRow, WorkingStep } from "./studio-api";
import { CHECK_WORDS, marginText, shown, unitText, type WingCase, type WingCheckName, type WingReport } from "./wing";
import { NO_FACTOR } from "./repair-safety";
import { FIRST_WORDS, inSentence, peakPlace, type RepairReport, type SliceReport } from "./repair";

/** An answer's working: what it is of, where, the steps, the same steps in plain words (what the text-only checks read), and a note. */
export type ShownWorking = { title: string; where: string; steps: WorkingStep[]; words: string[]; note: string };

export const GIVEN_FIGURES = 6;
export const RESULT_FIGURES = 4;
const CLOSES = 1e-6;
export const FIGURES_NOTE = `Values put in are shown to ${GIVEN_FIGURES} figures, results to ${RESULT_FIGURES}; every value and result is the report's.`;

/** A number as a formula writes it: plain between 10⁻⁴ and 10⁷, with a power of ten outside (`tex` in fea/src/anisotropy_fea/working.py). */
export function texNumber(value: number, figures = GIVEN_FIGURES): string {
  if (value === 0) return "0";
  const [mantissa, exponent] = value.toExponential(figures - 1).split("e");
  const power = Number(exponent);
  return power >= -4 && power < 7 ? String(Number(value.toPrecision(figures))) : `${Number(mantissa)} \\times 10^{${power}}`;
}

/** Whether a value the page put together from the report's numbers equals the report's own result. */
export const closes = (worked: number, reported: number): boolean =>
  Number.isFinite(worked) && Number.isFinite(reported) && Math.abs(worked - reported) <= CLOSES * Math.max(Math.abs(reported), 1e-12);

const row = (symbol: string, value: number, unit: string, what: string): WorkingRow => ({ symbol, value, unit, what });
const given = (value: number): string => givenText(value, GIVEN_FIGURES);
const result = (value: number): string => shown(value, RESULT_FIGURES);
const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

// ----------------------------------------------------------------------------------------------------------------- the wing

/** The ply's stress each failure mode reads, the strength it is held to and how maximum stress writes their ratio (`failure.py`). */
const MODES: Record<string, { index: 0 | 1 | 2; role: string; symbol: string; stress: string; plain: string; words: string }> = {
  "longitudinal tension": { index: 0, role: "F1t", symbol: "F_{1t}", stress: "\\sigma_1", plain: "F1t / σ1", words: "tensile strength along the fibres" },
  "longitudinal compression": { index: 0, role: "F1c", symbol: "F_{1c}", stress: "-\\sigma_1", plain: "F1c / (−σ1)", words: "compressive strength along the fibres" },
  "transverse tension": { index: 1, role: "F2t", symbol: "F_{2t}", stress: "\\sigma_2", plain: "F2t / σ2", words: "tensile strength across the fibres" },
  "transverse compression": { index: 1, role: "F2c", symbol: "F_{2c}", stress: "-\\sigma_2", plain: "F2c / (−σ2)", words: "compressive strength across the fibres" },
  "in-plane shear": { index: 2, role: "F6", symbol: "F_6", stress: "|\\tau_{12}|", plain: "F6 / |τ12|", words: "in-plane shear strength" },
};
const STRESSES = [["\\sigma_1", "σ1", "along the fibres"], ["\\sigma_2", "σ2", "across the fibres"], ["\\tau_{12}", "τ12", "in-plane shear"]] as const;
const CRITERIA: Record<string, string> = { max_stress: "maximum stress", max_strain: "maximum strain", tsai_hill: "Tsai-Hill", tsai_wu: "Tsai-Wu" };
const WING_SOURCE = "Laminate theory, 13. Wing", FAILURE_SOURCE = "Laminate theory, 5. Failure";

/** What a wing's check is worked by: the factors on the limit load and the criterion the envelope names (the wing's description). */
export type WingFactors = { ultimate: number; proof: number | null; criterion: string | null };

/** The working of one check of the wing in one case, from the engine's report: the governing ply's three stresses at limit load and its
 * strength ratio (by maximum stress, the strength over the stress the mode reads), or the buckling ratio, then the margins. Null when the
 * report does not have the values (a run made before the engine kept a ply's stresses) or a step would not close. */
export function wingWorking(report: WingReport, check: WingCheckName, kase: WingCase, factors: WingFactors): ShownWorking | null {
  const c = kase.checks[check];
  const ratio = c?.strength_ratio, ms = c?.margin_ultimate;
  if (!c || ratio === null || ratio === undefined || ms === null || ms === undefined || !Number.isFinite(ratio) || !closes(ratio / factors.ultimate - 1, ms)) return null;
  const stress = unitText(report.units.stress), steps: WorkingStep[] = [], words: string[] = [];
  const at = c.station === null ? "" : c.station === 0 ? " at the root" : ` ${shown(c.station, 3)} ${unitText(report.units.length)} from the root`;
  const member = c.member ? capital(c.member) : CHECK_WORDS[check];
  const plies = check === "skin plies" || check === "spar plies";
  if (plies) {
    const s = c.ply_stress, mode = c.mode ? MODES[c.mode] : undefined;
    if (!s) return null;
    steps.push({ id: "stress", title: "The ply's stresses at limit load", source: WING_SOURCE,
      text: `The ${c.ply_angle !== null ? `${shown(c.ply_angle, 3)}° ` : ""}ply's stresses in its fibre axes, at the outer face of its outermost ply, in case ${kase.number} `
        + "at limit load. Negative is compression.",
      given: STRESSES.map(([symbol, , what], i) => row(symbol, s[i], stress, what)), equations: [] });
    words.push(`The ply's stresses at limit load: ${STRESSES.map(([, plain], i) => `${plain} ${given(s[i])}`).join(", ")} ${stress}.`);
    const strength = mode ? report.material?.strengths.find((x) => x.role === mode.role) : undefined;
    if (factors.criterion === "max_stress" && mode && strength && closes(strength.value / Math.abs(s[mode.index]), ratio)) {
      const others = [0, 1, 2].filter((i) => i !== mode.index).map((i) => `${STRESSES[i][1]} ${given(s[i])}`);
      steps.push({ id: "criterion", title: "Strength ratio by maximum stress", source: FAILURE_SOURCE,
        text: `Each stress against its own strength; the smallest ratio governs, here ${c.mode}. R is the factor on the limit load at which the ply reaches it.`,
        given: [row(mode.symbol, strength.value, stress, `${mode.words}${strength.basis ? `, ${strength.basis}` : ""}${strength.page ? `, p. ${strength.page} of its report` : ""}`)],
        equations: [{ formula: `R = \\frac{${mode.symbol}}{${mode.stress}}`, substituted: `R = \\frac{${texNumber(strength.value)}}{${texNumber(Math.abs(s[mode.index]))}} = ${texNumber(ratio, RESULT_FIGURES)}`,
          result: { symbol: "R", value: ratio, unit: "-" } }],
        note: `${others.join(" and ")} ${stress} are further from their own strengths.` });
      words.push(`Strength ratio by maximum stress: R = ${mode.plain} = ${given(strength.value)} / ${given(Math.abs(s[mode.index]))} = ${result(ratio)}.`);
    } else {
      const criterion = factors.criterion ? CRITERIA[factors.criterion] ?? factors.criterion : null;
      steps.push({ id: "criterion", title: `Strength ratio${criterion ? ` by ${criterion}` : ""}`, source: FAILURE_SOURCE,
        text: `The three stresses against the ply's strengths${criterion ? ` by ${criterion}` : ""}: R is the factor on the limit load at which the criterion reaches 1, as the engine gives it.`,
        given: [], equations: [{ formula: null, substituted: `R = ${texNumber(ratio, RESULT_FIGURES)}`, result: { symbol: "R", value: ratio, unit: "-" } }] });
      words.push(`Strength ratio${criterion ? ` by ${criterion}` : ""}: R = ${result(ratio)}.`);
    }
  } else {
    const skin = check === "skin buckling";
    steps.push({ id: "buckling", title: skin ? "The skin's buckling ratio" : "The web's buckling ratio", source: WING_SOURCE,
      text: skin ? `The skin panel's buckling load over its mean compression in case ${kase.number} at limit load: above 1 it does not buckle at limit load.`
        : `The web bay's buckling shear flow over the size of the web's mean shear flow in case ${kase.number} at limit load: above 1 it does not buckle at limit load.`,
      given: [row("R", ratio, "-", skin ? "buckling ratio of the skin" : "buckling ratio of the web")], equations: [] });
    words.push(`Buckling ratio at limit load: R = ${given(ratio)}.`);
  }
  const margin = (symbol: string, factor: number, value: number) => ({
    formula: `${symbol} = \\frac{R}{${symbol === "MS" ? "FS_{ult}" : "FS_{proof}"}} - 1`,
    substituted: `${symbol} = \\frac{${texNumber(ratio)}}{${texNumber(factor)}} - 1 = ${texNumber(value, RESULT_FIGURES)}`, result: { symbol, value, unit: "-" } });
  const proof = factors.proof !== null && c.margin_proof !== null && closes(ratio / factors.proof - 1, c.margin_proof) ? { factor: factors.proof, value: c.margin_proof } : null;
  steps.push({ id: "margin", title: "Margin at ultimate load", source: WING_SOURCE,
    text: `The ratio over the factor on the limit load, less one: zero or more holds.${proof ? " The ultimate factor's is the margin quoted." : ""}`,
    given: [row("FS_{ult}", factors.ultimate, "-", "ultimate factor"), ...(proof ? [row("FS_{proof}", proof.factor, "-", "proof factor")] : [])],
    equations: [margin("MS", factors.ultimate, ms), ...(proof ? [margin("MS_{proof}", proof.factor, proof.value)] : [])] });
  words.push(`Margin at ultimate load: MS = R / ${given(factors.ultimate)} − 1 = ${marginText(ms)}${proof ? `; at proof load R / ${given(proof.factor)} − 1 = ${marginText(proof.value)}` : ""}.`);
  return {
    title: `${CHECK_WORDS[check]} ${marginText(ms)}, case ${kase.number}`,
    where: `${member}${at}${plies && c.ply_angle !== null ? `, its ${shown(c.ply_angle, 3)}° ply` : ""}, case ${kase.number} (${kase.label}), by the hand calculation.`,
    steps, words, note: FIGURES_NOTE,
  };
}

// --------------------------------------------------------------------------------------------------------------- the repair

const SLICE_SOURCE = "Finite element theory, 11.2 What is read back", LAP_SOURCE = "Laminate theory, 16. Stepped lap bond";
const N_SHEAR = "N_{\\text{shear}} = N\\,\\frac{\\tau_p}{\\tau_{\\max}}";

/** What a repair's working is worked from: the hand calculation, the solved slice when it belongs to the repair as it stands, the
 * adhesive's two strengths as the description states them, in the report's units, and whether a followed bond or a run with the plies
 * damaging is held beside them (their loads have no formula to show). */
export type RepairWorkingFrom = {
  report: RepairReport; slice: SliceReport | null; shearStrength: number | null; peelStrength: number | null; runs: { bond: boolean; plies: boolean };
};

/** The working of the repair's limits: the largest shear along the bondline and the load at the adhesive's elastic limit, of the solved
 * slice with the hand calculation's beside it, then the peel and first ply limits and which comes first; the hand calculation's alone
 * before a slice is solved. Every value is the report's; the model is linear, so each limit is the load stated scaled. Null without a
 * limit that closes. */
export function repairWorking({ report, slice, shearStrength, peelStrength, runs }: RepairWorkingFrom): ShownWorking | null {
  const answer = report.lap.answer, load = report.lap.load;
  if (!answer || load === undefined || shearStrength === null) return null;
  const stress = unitText(report.units.stress), force = unitText(report.units.force), length = unitText(report.units.length);
  const handPeak = Math.abs(answer.peak_shear.value), handLimit = answer.elastic_limit_load;
  const hand = handLimit !== undefined && closes(load * shearStrength / handPeak, handLimit) ? handLimit : null;
  const handPlace = peakPlace(report);
  const steps: WorkingStep[] = [], words: string[] = [];
  const limitEquation = (n: number, peak: number, limit: number) => ({ formula: N_SHEAR,
    substituted: `N_{\\text{shear}} = ${texNumber(n)} \\times \\frac{${texNumber(shearStrength)}}{${texNumber(peak)}} = ${texNumber(limit, RESULT_FIGURES)}`,
    result: { symbol: "N_{\\text{shear}}", value: limit, unit: force } });
  const elasticText = "Elastic, so the stresses grow with the load: the largest shear reaches the shear strength at the load stated times their ratio. "
    + "The adhesive starts to yield there; it is not the repair's strength. " + NO_FACTOR;
  const sliced = slice && slice.elastic_limit_load !== null && slice.units.force === report.units.force && slice.units.stress === report.units.stress
    && closes(slice.load * shearStrength / Math.abs(slice.bond.peak_shear.value), slice.elastic_limit_load) ? slice : null;
  if (sliced) {
    const peak = Math.abs(sliced.bond.peak_shear.value), limit = sliced.elastic_limit_load!;
    steps.push({ id: "peak", title: "The largest shear in the bond", source: SLICE_SOURCE,
      text: `The solved slice's largest shear along the bondline under the load stated, ${shown(sliced.bond.peak_shear.r)} ${length} from the middle `
        + `(${inSentence(sliced.bond.peak_shear.part)}), a mean over a square of adhesive.`,
      given: [row("N", sliced.load, force, "load per unit width stated"), row("\\tau_{\\max}", peak, stress, "largest shear along the bondline"),
        row("\\tau_p", shearStrength, stress, "the adhesive's shear strength, where it starts to yield")], equations: [] });
    steps.push({ id: "elastic", title: "Load at the adhesive's elastic limit", source: SLICE_SOURCE, text: elasticText, given: [], equations: [limitEquation(sliced.load, peak, limit)] });
    words.push(`Largest shear in the solved slice: τmax ${given(peak)} ${stress} under N ${given(sliced.load)} ${force}; the adhesive's shear strength τp ${given(shearStrength)} ${stress}.`,
      `Load at the adhesive's elastic limit: N τp / τmax = ${given(sliced.load)} × ${given(shearStrength)} / ${given(peak)} = ${result(limit)} ${force}.`);
    if (hand !== null) {
      steps.push({ id: "hand", title: "By hand, beside it", source: LAP_SOURCE,
        text: `The patch and the laminate as bars joined by adhesive in shear; its largest shear is ${handPlace}. It leaves out peel and bending.`,
        given: [row("\\tau_{\\max}", handPeak, stress, "largest shear by hand")], equations: [limitEquation(load, handPeak, hand)] });
      words.push(`By hand: τmax ${given(handPeak)} ${stress}, ${handPlace}; N τp / τmax = ${given(load)} × ${given(shearStrength)} / ${given(handPeak)} = ${result(hand)} ${force}.`);
    }
    const equations: WorkingStep["equations"] = [], rows: WorkingRow[] = [], limits: string[] = [];
    const peel = sliced.bond.peak_peel.value, peelLimit = sliced.peel_limit_load;
    if (peelStrength !== null && peelLimit !== null && peel > 0 && closes(sliced.load * peelStrength / peel, peelLimit)) {
      rows.push(row("\\sigma_{\\text{peel},\\max}", peel, stress, `largest peel stress, ${inSentence(sliced.bond.peak_peel.part)}`), row("\\sigma_p", peelStrength, stress, "the bond's peel strength"));
      equations.push({ formula: "N_{\\text{peel}} = N\\,\\frac{\\sigma_p}{\\sigma_{\\text{peel},\\max}}",
        substituted: `N_{\\text{peel}} = ${texNumber(sliced.load)} \\times \\frac{${texNumber(peelStrength)}}{${texNumber(peel)}} = ${texNumber(peelLimit, RESULT_FIGURES)}`,
        result: { symbol: "N_{\\text{peel}}", value: peelLimit, unit: force } });
      limits.push("N_{\\text{peel}}");
      words.push(`Peel: N σp / σpeel = ${given(sliced.load)} × ${given(peelStrength)} / ${given(peel)} = ${result(peelLimit)} ${force}.`);
    }
    const ply = sliced.first_ply;
    if (ply && ply.strength_ratio !== null && closes(sliced.load * ply.strength_ratio, ply.load)) {
      rows.push(row("R_{\\text{ply}}", ply.strength_ratio, "-", `strength ratio of ${inSentence(ply.name)}, the lowest of the plies${ply.mode ? `, ${ply.mode}` : ""}`));
      equations.push({ formula: "N_{\\text{ply}} = N\\,R_{\\text{ply}}", substituted: `N_{\\text{ply}} = ${texNumber(sliced.load)} \\times ${texNumber(ply.strength_ratio)} = ${texNumber(ply.load, RESULT_FIGURES)}`,
        result: { symbol: "N_{\\text{ply}}", value: ply.load, unit: force } });
      limits.push("N_{\\text{ply}}");
      words.push(`First ply, ${inSentence(ply.name)}: N R = ${given(sliced.load)} × ${given(ply.strength_ratio)} = ${result(ply.load)} ${force}.`);
    }
    const first = sliced.first;
    if (equations.length && first) {
      equations.push({ formula: `N_{\\text{first}} = \\min(N_{\\text{shear}}, ${limits.join(", ")})`, substituted: `N_{\\text{first}} = ${texNumber(first.load, RESULT_FIGURES)}`,
        result: { symbol: "N_{\\text{first}}", value: first.load, unit: force } });
      steps.push({ id: "first", title: "What comes first", source: SLICE_SOURCE,
        text: `The same scaling for the peel stress and for the weakest ply. The lowest load comes first: ${FIRST_WORDS[first.what]}.`,
        given: rows, equations });
      words.push(`First as the load grows: ${FIRST_WORDS[first.what]}, at ${result(first.load)} ${force}.`);
    }
  } else if (hand !== null) {
    steps.push({ id: "peak", title: "The largest shear in the bond, by hand", source: LAP_SOURCE,
      text: `The patch and the laminate as bars joined by adhesive in shear; its largest shear is ${handPlace}. It leaves out peel and bending.`,
      given: [row("N", load, force, "load per unit width stated"), row("\\tau_{\\max}", handPeak, stress, "largest shear by hand"),
        row("\\tau_p", shearStrength, stress, "the adhesive's shear strength, where it starts to yield")], equations: [] });
    steps.push({ id: "elastic", title: "Load at the adhesive's elastic limit", source: LAP_SOURCE, text: elasticText, given: [], equations: [limitEquation(load, handPeak, hand)] });
    words.push(`Largest shear by hand: τmax ${given(handPeak)} ${stress} under N ${given(load)} ${force}, ${handPlace}; the adhesive's shear strength τp ${given(shearStrength)} ${stress}.`,
      `Load at the adhesive's elastic limit: N τp / τmax = ${given(load)} × ${given(shearStrength)} / ${given(handPeak)} = ${result(hand)} ${force}.`);
  } else return null;
  const later = runs.bond || runs.plies
    ? ` ${runs.bond && runs.plies ? "The bond followed and the run with the plies damaging are" : runs.bond ? "The bond followed is" : "The run with the plies damaging is"} `
      + "worked step by step as the load grows, so the loads they give have no formula to show."
    : "";
  if (later) words.push(later.trim());
  return {
    title: sliced ? (sliced.first ? `First limit ${result(sliced.first.load)} ${force}` : `Elastic limit ${result(sliced.elastic_limit_load!)} ${force}`)
      : `Elastic limit ${result(hand!)} ${force} by hand`,
    where: sliced ? `Under ${shown(sliced.load)} ${force}, by the solved slice with the hand calculation beside it.` : `Under ${shown(load)} ${force}, by the hand calculation; the solved slice adds the peel stress and each ply.`,
    steps, words, note: `${FIGURES_NOTE}${later}`,
  };
}
