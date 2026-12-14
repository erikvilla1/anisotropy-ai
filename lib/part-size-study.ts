/**
 * A study of one of a part's named sizes (ADR-0224): the part drawn again at each of listed values, each solved, weighed and held to the
 * engineer's rules, as the part's solve answers it (`size_study` beside the sample answered whole). Here the page reads that answer,
 * words its rows and its chart, and builds the ask a study is started with. Every number is the fea package's: nothing is computed here
 * but the values asked for and where a point sits on the chart.
 */
import { shown } from "./wing";
import type { PartSweep } from "./studio-api";

/** The samples one study draws and solves (anisotropy_fea.part_size_study.MOST_SAMPLES). */
export const MOST_SAMPLES = 10;

/** What a sample must reach to pass; a rule left out is not judged. */
export type StudyRules = { least_strength_ratio?: number; least_buckling_factor?: number; least_web_mm?: number };
export type StudyNumbers = {
  lowest_strength_ratio: number | null; wall: string | null; ply: number | null; criterion: string | null;
  largest_displacement_mm: number | null; buckling_factor: number | null; mass_g: number | null;
  /** the narrowest web round the part's holes, and the two holes (or a hole and `edge`) it lies between */
  web_mm: number | null; web_between: string[] | null; elements: number | null;
};
/** One value of the study: whether it was drawn and solved, why not when it was not, its numbers, whether it passes the rules and the
 * rules it fails or could not be judged on, in the fea package's words, and the key of its values by element when it kept them. */
export type StudySample = { value: number; drawn: boolean; solved: boolean; problem: string | null; numbers: StudyNumbers | null;
  passes: boolean | null; fails: string[]; unjudged: string[]; field: string | null };
/** A study as the part's solve answers it: the size and its unit, the rules, the lightest sample that passes (`best`, an index, null
 * for none) and the sample whose answer the solve answers whole (`shown`). */
export type SizeStudy = { size: string; unit: string; values: number[]; rules: StudyRules; best: number | null; shown: number; samples: StudySample[] };

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const numberOr = (v: unknown): number | null => (finite(v) ? v : null);
const texts = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);
const RULE_KEYS = ["least_strength_ratio", "least_buckling_factor", "least_web_mm"] as const;

function readNumbers(raw: unknown): StudyNumbers | null {
  if (!isObject(raw)) return null;
  return {
    lowest_strength_ratio: numberOr(raw.lowest_strength_ratio), wall: typeof raw.wall === "string" ? raw.wall : null,
    ply: numberOr(raw.ply), criterion: typeof raw.criterion === "string" ? raw.criterion : null,
    largest_displacement_mm: numberOr(raw.largest_displacement_mm), buckling_factor: numberOr(raw.buckling_factor),
    mass_g: numberOr(raw.mass_g), web_mm: numberOr(raw.web_mm), web_between: Array.isArray(raw.web_between) ? texts(raw.web_between) : null,
    elements: numberOr(raw.elements),
  };
}

/** The study beside a part's answer, checked for what the page reads; null for an answer that has none, or one that does not read whole
 * (a study shown in part would set samples beside each other that were not solved alike). */
export function readSizeStudy(raw: unknown): SizeStudy | null {
  if (!isObject(raw) || raw.what !== "size" || typeof raw.size !== "string" || !Array.isArray(raw.samples) || !finite(raw.shown)) return null;
  const samples: StudySample[] = [];
  for (const s of raw.samples) {
    if (!isObject(s) || !finite(s.value)) return null;
    const solved = s.solved === true;
    const numbers = readNumbers(s.numbers);
    if (solved && !numbers) return null;
    samples.push({ value: s.value, drawn: s.drawn === true, solved, problem: typeof s.problem === "string" ? s.problem : null, numbers,
      passes: typeof s.passes === "boolean" ? s.passes : null, fails: texts(s.fails), unjudged: texts(s.unjudged),
      field: typeof s.field === "string" ? s.field : null });
  }
  const best = raw.best === null || raw.best === undefined ? null : finite(raw.best) ? raw.best : NaN;
  if (Number.isNaN(best) || (best !== null && !samples[best]?.solved) || !samples[raw.shown]?.solved) return null;
  const rules: StudyRules = {};
  if (isObject(raw.rules)) for (const key of RULE_KEYS) if (finite(raw.rules[key])) rules[key] = raw.rules[key] as number;
  return { size: raw.size, unit: typeof raw.unit === "string" ? raw.unit : "", values: samples.map((s) => s.value), rules, best, shown: raw.shown, samples };
}

const UNIT_WORDS: Record<string, string> = { mm: " mm", degrees: "°", percent: " %", "": "" };
/** A sample's value with its unit, at most four significant figures. */
export const valueWords = (value: number, unit: string): string => `${shown(value, 4)}${UNIT_WORDS[unit] ?? ` ${unit}`}`;
const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/** The values a study is asked at: from `from` to `to`, `step` apart, both ends kept, each at most four decimals; or why not. */
export function studyValues(from: number, to: number, step: number): { values: number[] } | { problem: string } {
  if (![from, to, step].every(Number.isFinite)) return { problem: "Give the first value, the last and the step as numbers." };
  if (step <= 0) return { problem: "The step is a number above 0." };
  if (to <= from) return { problem: "The last value is larger than the first." };
  const count = Math.floor((to - from) / step + 1e-9) + 1;
  if (count > MOST_SAMPLES) return { problem: `That is ${count} values; a study solves at most ${MOST_SAMPLES}. Take a larger step.` };
  const values = Array.from({ length: count }, (_, i) => Number((from + i * step).toFixed(4)));
  if (Math.abs(values[values.length - 1] - to) > 1e-6) values.push(Number(to.toFixed(4)));
  if (values.length > MOST_SAMPLES) return { problem: `That is ${values.length} values; a study solves at most ${MOST_SAMPLES}. Take a larger step.` };
  if (values.length < 2) return { problem: "A study needs at least two values." };
  return { values };
}

/** The ask a study is started with, as the part's solve takes it: the size of the model's design, its description, the values and
 * the rules stated (a rule left blank is not sent). */
export function studyAsk(description: Record<string, unknown>, size: string, values: number[], rules: StudyRules): PartSweep {
  const stated = Object.fromEntries(Object.entries(rules).filter(([, v]) => finite(v) && v > 0)) as StudyRules;
  return { what: "size", size, description, values, ...(Object.keys(stated).length ? { rules: stated } : {}) };
}

export type StudyResult = "pass" | "fail" | "not drawn" | "not solved";
/** One row of the study's table, in the order asked: each number as the fea package answered it, worded. */
export type StudyRow = { n: number; value: string; mass: string; ratio: string; buckling: string; web: string; result: StudyResult;
  /** the result in words: passes, the rules failed, or why it was not drawn or solved */ words: string;
  best: boolean; shown: boolean; field: boolean };

/** The rows of the study's table. */
export function studyRows(study: SizeStudy): StudyRow[] {
  return study.samples.map((s, i) => {
    const n = s.numbers;
    const result: StudyResult = !s.drawn ? "not drawn" : !s.solved ? "not solved" : s.passes ? "pass" : "fail";
    const words = result === "pass" ? (s.unjudged.length ? `Passes; ${s.unjudged.join("; ")}` : "Passes")
      : result === "fail" ? capital(s.fails.join("; "))
      : result === "not drawn" ? `Not drawn: ${s.problem ?? "it cannot be drawn at this size"}`
      : `Not solved: ${s.problem ?? "its solve did not go through"}`;
    return { n: i + 1, value: valueWords(s.value, study.unit), mass: n?.mass_g === null || !n ? "–" : shown(n.mass_g, 4),
      ratio: n ? shown(n.lowest_strength_ratio, 3) : "–", buckling: n ? shown(n.buckling_factor, 3) : "–",
      web: n ? shown(n.web_mm, 3) : "–", result, words, best: study.best === i, shown: study.shown === i, field: s.field !== null };
  });
}

const RULE_WORDS: Record<keyof StudyRules, (v: number) => string> = {
  least_strength_ratio: (v) => `a strength ratio of at least ${shown(v, 4)}`,
  least_buckling_factor: (v) => `a buckling factor of at least ${shown(v, 4)}`,
  least_web_mm: (v) => `at least ${shown(v, 4)} mm of web round its holes`,
};
/** The rules in a sentence, or that none was stated. */
export function rulesWords(rules: StudyRules): string {
  const said = RULE_KEYS.filter((k) => rules[k] !== undefined).map((k) => RULE_WORDS[k](rules[k]!));
  return said.length ? `Each size must reach ${said.length > 1 ? `${said.slice(0, -1).join(", ")} and ${said.at(-1)}` : said[0]}.` : "No rule was stated: every size solved passes.";
}

/** The study in short, for the answer card: how many sizes, how many pass, and the pick; and which size the answer above is at. */
export function studyWords(study: SizeStudy): { counts: string; pick: string; answerAt: string } {
  const solved = study.samples.filter((s) => s.solved).length, passing = study.samples.filter((s) => s.solved && s.passes).length;
  const all = study.samples.length;
  const counts = `${all} sizes, ${solved} solved, ${passing} ${passing === 1 ? "passes" : "pass"}`;
  const best = study.best === null ? null : study.samples[study.best];
  const pick = best ? `Lightest that passes: ${valueWords(best.value, study.unit)}${best.numbers?.mass_g === null || !best.numbers ? "" : `, ${shown(best.numbers.mass_g, 4)} g`}`
    : passing ? "The sizes that pass have no known mass, so none is picked as the lightest" : "No size passes the rules";
  const at = study.samples[study.shown];
  return { counts, pick, answerAt: `The answer above is at ${valueWords(at.value, study.unit)}${study.best === study.shown ? ", the lightest that passes" : ", the first size solved"}.` };
}

/** Where each sample sits on the chart of mass against the size: x and y in [0, 1] across the plot (y up), with a mass's ticks; a sample
 * not drawn or with no mass sits on the baseline with no y. Null when fewer than two samples have a mass. */
export function studyChart(study: SizeStudy): { points: { n: number; x: number; y: number | null; result: StudyResult }[]; ticks: number[]; low: number; high: number } | null {
  const masses = study.samples.map((s) => (s.solved ? s.numbers?.mass_g ?? null : null));
  const known = masses.filter((m): m is number => m !== null);
  if (known.length < 2) return null;
  const values = study.samples.map((s) => s.value);
  const vLow = Math.min(...values), vHigh = Math.max(...values);
  const { ticks, low, high } = niceTicks(Math.min(...known), Math.max(...known));
  const rows = studyRows(study);
  return {
    points: study.samples.map((s, i) => ({ n: i + 1, x: vHigh === vLow ? 0.5 : (s.value - vLow) / (vHigh - vLow),
      y: masses[i] === null ? null : (masses[i]! - low) / (high - low), result: rows[i].result })),
    ticks, low, high,
  };
}

/** Round ticks that hold `low` to `high`: three to six of them, 1, 2 or 5 times a power of ten apart. */
export function niceTicks(low: number, high: number): { ticks: number[]; low: number; high: number } {
  const span = high - low || Math.abs(high) || 1;
  const raw = span / 4;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * power).find((s) => span / s <= 5) ?? 10 * power;
  const first = Math.floor(low / step) * step, last = Math.max(Math.ceil(high / step) * step, first + step); // two ticks at least
  const ticks: number[] = [];
  for (let t = first; t <= last + step / 1e6; t += step) ticks.push(Number(t.toPrecision(12)));
  return { ticks, low: first, high: last };
}
