/** The factor of safety under a repair's loads (ADR-0136 amendment 14): which one an answer counts, or that it counts none. Every load the
 * repair's page gives is the load itself, so each stands beside `NO_FACTOR` until a factor is counted, and a wording not read here is still
 * seen. Pure: it reads words and says them, and computes nothing. */
import { askedLevel } from "./asked-level";

export const NO_FACTOR = "No factor of safety is applied.";
/** The factor a message states, as a number; "named" where it names one, or more than one, that is not read; undefined where it names none. */
export type SaidFactor = number | "named" | undefined;

const NAME = String.raw`(?:factors?\s+of\s+safety|safety\s+factors?|f\.?o\.?s\b\.?|\bfs\b|\bsf\b)`;
const NAMED = new RegExp(String.raw`\b${NAME}|\bmargins?\b|\bsafety\s+margins?\b|\b(?:reserve|design|load|knock-?down)\s+factors?\b|\bfactors?\s+(?:of\s+)?(?:\d|one|two|three|four|five)|\bfactored\b`, "i");
/** "with no safety factor", "without a factor of safety": none, said. */
const NONE = new RegExp(String.raw`\b(?:no|without(?:\s+(?:a|any|the))?)\s+(?:${NAME}|safety\s+margin|margin(?:\s+of\s+safety)?)(?!\s*(?:of|=|is|:)?\s*\d)`, "gi");
/** "what is the factor of safety?" asks for one and states none. */
const ASKED = new RegExp(String.raw`\b(?:what(?:'s|s)?|which|how\s+(?:much|big|large|high))\s+(?:(?:is|are|the|its|our|my|a|of)\s+)*(?:${NAME}|(?:safety\s+)?margins?(?:\s+of\s+safety)?|reserve\s+factor)`, "gi");
const COUNTS: Record<string, string> = { one: "1", two: "2", three: "3", four: "4", five: "5" };
/** "a safety factor of at least two" as the shared reader takes it: "a safety factor of 2". */
const WORDED = new RegExp(String.raw`(${NAME}\s*(?:of|=|is|:|at)?\s*)(?:(?:at\s+least|a\s+minimum\s+of|minimum|about)\s+)?(\d[\d.,]*|one|two|three|four|five)\b(?!\s+(?:and\s+a\s+(?:half|quarter)|point)\b)`, "gi");

/** The message with its factor of safety in figures, so that `askedLevel` reads it and what it multiplies. */
export const factorInFigures = (text: string): string => text.replace(WORDED, (_, name: string, count: string) => `${/\s$/.test(name) ? name : `${name} `}${COUNTS[count.toLowerCase()] ?? count}`);

export function saidFactor(message: string): SaidFactor {
  const text = factorInFigures(message).replace(NONE, " ").replace(ASKED, " ");
  if (!NAMED.test(text)) return undefined;
  const factor = askedLevel(text).safety;
  if (factor === null || factor < 1) return "named";
  // the one read, taken out with its name: a range, a second factor or a second name left beside it leaves open which one is meant
  const own = new RegExp(String.raw`\b${NAME}\s*(?:of|=|is|:|at)?\s*\d[\d.,]*(?<![.,])(?:\s*(?::|to)\s*1(?![\d.]))?|(?<![\w.])\d[\d.,]*\s+(?:as\s+)?(?:the\s+|a\s+)?${NAME}`, "i").exec(text);
  if (!own) return "named";
  const after = text.slice(own.index + own[0].length);
  if (/^\s*(?:to|or|and|-|–|\/|,)\s*\d[\d.]*(?!\s*[\d.]*\s*(?:k?n|lb|kip|mm|in\b|m\b|%|pl(?:y|ies)|steps?))/i.test(after) || /^\s*(?:%|per\s?cent)/i.test(after)) return "named";
  if (/\b(?:and|but|or|with)\s+(?:a\s+|of\s+)?\d[\d.]*\s+(?:on|for|in|against)\b/i.test(after)) return "named"; // "2 on the adhesive and 1.5 on the plies"
  return NAMED.test(`${text.slice(0, own.index)} ${after}`) ? "named" : factor;
}

const ANY = String.raw`(?:${NAME}|(?:safety\s+)?margins?(?:\s+of\s+safety)?|(?:(?:reserve|design|load|knock-?down)\s+)?factors?)`;
const FIGURE = String.raw`\d[\d.,]*(?<![.,])(?:\s?[½¼¾⅓⅔⅛⅜⅝⅞]|(?:\s+\d+)?\s*/\s*\d+)?(?:\s*(?::|to|or|and|-|–)\s*\d[\d.]*(?!\s*[\d.]*\s*(?:k?n|lb|kip|mm|in|m|pl(?:y|ies)|steps?)\b))?(?:\s*(?:%|per\s?cent))?`;
const PHRASE = new RegExp(String.raw`(?:,\s*)?(?:\b(?:with|using|at|for|and|under|including|given)\s+)?(?:\b(?:an?|the|my|our)\s+)?(?:\b${ANY}\s*(?:of|=|is|:|at)?\s*(?:at\s+least\s+|about\s+)?${FIGURE}|(?<![\w.])${FIGURE}\s+(?:as\s+)?(?:the\s+|an?\s+)?${ANY}\b)`, "gi");
/** The message without its factors and margins, so that no figure of theirs is read as a load, a size or a count. */
export const withoutFactor = (text: string): string => factorInFigures(text).replace(PHRASE, " ").replace(/\s+([?.!,;])/g, "$1").replace(/ {2,}/g, " ").replace(/^[\s.,;]+(?!\d)/, "").trim();

const NOT_READ = `${NO_FACTOR} You name a factor or a margin that is not counted here: state it as “a factor of safety of 2”.`;
const print = (value: number): string => String(Number(value.toPrecision(6)));

/** The line under a repair's loads: that none is counted, or what the one stated did. `judged` is the load an answer judged with the factor in it. */
export function factorLine(factor: SaidFactor, judged?: string | null): string {
  if (factor === undefined) return NO_FACTOR;
  if (factor === "named") return NOT_READ;
  return judged ? `The factor of safety of ${print(factor)} is in the ${judged} judged here. The loads the repair reaches are given without it.`
    : `The factor of safety of ${print(factor)} is not counted: these are the loads the repair reaches, not the loads it allows.`;
}

/** Whether a line is the one on a factor the message states: a card keeps it whatever else it sets anew. */
export const saysStated = (line: string): boolean => line === NOT_READ || /^The factor of safety of \d/.test(line);

/** A sentence that ends with `NO_FACTOR`, for a message that states a factor: what became of that one in its place. */
export const withFactorSaid = (sentence: string, factor: SaidFactor): string => sentence.split(NO_FACTOR).join(factorLine(factor));

/** The line under a sweep, or a change picked, for the message it was asked with. `counted` is the factor the engine counted in it: its pick is
 * held to the load named times that one, and `target` is that product. Without it the pick is held to the load itself, and a factor is not in it. */
export function pickFactorLine(factor: SaidFactor, target?: string | null, counted?: number | null): string {
  if (typeof counted === "number") return `The factor of safety of ${print(counted)} is counted: ${target ? `the pick is held to ${target}, the load named times the factor` : "each allowed load is the elastic limit load over the factor"}. The elastic limit loads are given without it.`;
  return typeof factor === "number" && target ? `The factor of safety of ${print(factor)} is not counted: the pick is held to ${target} itself.` : factorLine(factor);
}

/** An answer's lines with one line on the factor: first where the message states one, in place of each `NO_FACTOR`; else `NO_FACTOR` once, last. */
export function withFactorLine(lines: readonly string[], factor: SaidFactor, judged?: string | null): string[] {
  const without = (line: string) => line.split(NO_FACTOR).join("").replace(/ {2,}/g, " ").trim();
  if (factor !== undefined) return [factorLine(factor, judged), ...lines.map(without).filter((line) => line !== "")];
  const last = lines.findLastIndex((line) => line.includes(NO_FACTOR));
  return last < 0 ? [...lines, NO_FACTOR] : lines.map((line, i) => (i === last ? line : without(line))).filter((line) => line !== "");
}
