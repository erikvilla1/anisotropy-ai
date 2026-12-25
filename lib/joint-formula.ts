/** A bonded joint's formula in letters (ADR-0184 amendment 38): as the engine wrote it into the plan's step, and whether a message asks for one.
 * Nothing here writes or changes a formula. Pure, so `tests/joint-formula.test.ts` holds it. */

/** `label` and `text`, what the formula says, hold their letters between dollar signs. */
export type FormulaPart = { label: string; latex: string[]; text?: string };
export type FormulaStep = { title: string; text: string; latex: string[] };
export type JointFormula = {
  /** where the shear stress is largest, that place in letters, and why it is there; `peak` and `notes` hold their letters between dollar signs */
  lead: string; peak: string; why: string;
  results: FormulaPart[]; steps: FormulaStep[];
  /** each letter, what it is, and whether it is ours rather than the message's */
  given: { latex: string; what: string; ours: boolean }[];
  notes: string[]; assumed: string;
  /** how it was worked, where it is more than letters: with the values the message states in it (amendment 41) */
  method?: string;
  /** the letters of the free-body diagram of a short length (ADR-0238 amendment 4) */
  freeBody?: FreeBody;
};
export type FreeBody = Record<"load_out" | "load_in", { name: string; load: string }> & { shear: string; along: string };
const readFreeBody = (value: unknown): FreeBody | null => {
  const v = value as Partial<FreeBody> | null | undefined, side = (row: unknown) => { const r = row as { name?: unknown; load?: unknown } | null; return typeof r?.name === "string" && typeof r.load === "string"; };
  return typeof v === "object" && v !== null && side(v.load_out) && side(v.load_in) && typeof v.shear === "string" && typeof v.along === "string" ? (v as FreeBody) : null;
};
const GREEK: Record<string, string> = { "\\tau": "τ", "\\gamma": "γ", "\\eta": "η", "\\xi": "ξ" };
/** A letter as a drawing writes it: the letter itself and what stands under it. */
export function drawnLetter(latex: string): { base: string; sub: string } {
  const [base, sub = ""] = latex.replace(/[{}\s]/g, "").split("_");
  return { base: Object.entries(GREEK).reduce((text, [tex, letter]) => text.replaceAll(tex, letter), base), sub: Object.entries(GREEK).reduce((text, [tex, letter]) => text.replaceAll(tex, letter), sub) };
}

const isLines = (value: unknown): value is string[] => Array.isArray(value) && value.every((line) => typeof line === "string");
const rowsOf = (value: unknown, keys: string[]): boolean => Array.isArray(value) && value.length > 0 && value.every((row) => typeof row === "object" && row !== null && keys.every((key) => key in row));

/** A plan's derive step, read from its change; null when it is not one. */
export function readFormula(change: unknown): JointFormula | null {
  const c = change as Partial<JointFormula> & { action?: string } | null;
  if (typeof c !== "object" || c === null || c.action !== "derive") return null;
  if (![c.lead, c.peak, c.why, c.assumed].every((line) => typeof line === "string") || !isLines(c.notes)) return null;
  if (!rowsOf(c.results, ["label", "latex"]) || !rowsOf(c.steps, ["title", "text", "latex"]) || !rowsOf(c.given, ["latex", "what"])) return null;
  if (![...c.results!, ...c.steps!].every((row) => isLines(row.latex))) return null;
  const freeBody = readFreeBody((c as { free_body?: unknown }).free_body);
  return { lead: c.lead!, peak: c.peak!, why: c.why!, results: c.results!, steps: c.steps!, given: c.given!, notes: c.notes, assumed: c.assumed!, ...(typeof c.method === "string" ? { method: c.method } : {}), ...(freeBody ? { freeBody } : {}) };
}

/** What the card says of how a formula was worked. */
export const IN_LETTERS = "Hand calculation · linear elastic · in letters, no values";

/** A line whose letters stand between dollar signs, in its parts: words, then letters, and so on. */
export const lettered = (text: string): { text: string; math: boolean }[] => text.split("$").map((part, k) => ({ text: part, math: k % 2 === 1 })).filter((part) => part.text);

const ASKS = /\bformula(?:s|e)?\b|\b(?:governing|differential)\s+equations?\b|\bwhich\s+equations?\b|\bequations?\s+(?:for|of|that|used)\b|\bexpressions?\s+(?:for|of|in)\b|\bderiv(?:e[sd]?|ing|ation)\b|\bsymbolic(?:ally)?\b|\bclosed[- ]form\b/i;
// a joint's quantities as letters, and a number with a joint's unit beside it: as the planner's own check reads them (`joint_planner.symbols_only`)
const LETTER = /(?<![\w^])(?:E_?(?:[a-z]{1,2}|\d)?|G_?(?:[a-z]{1,2}|\d)|t_?[ias\d]|t_o|2?[cLlℓ]|N_?[xoi]y?|τ_?\w*|tau_?\w*|λ|η|[αγ]_?\w?|Δ_?T)(?![\w'’])/g;
const VALUED = /\d\s*(?:[- ]?(?:in|inch|inches|mm|cm|m|ft|mil|mils|psi|ksi|msi|pa|kpa|mpa|gpa|lbf?|lbs|kips?|n|kn|plies)\b|")/i;

/** Whether a message asks for a formula, or states a joint in letters alone: neither is a question of the numbers the page holds. */
export const asksFormula = (text: string): boolean => ASKS.test(text) || !VALUED.test(text) && new Set(text.match(LETTER) ?? []).size >= 3;
