/** One reader of a number as an engineer types it, for every page that reads one with patterns: "1,200", "1 200", "1.2e3", "1.2 x 10^3",
 * "1 1/2", "1-1/2", "3/4", "1½" and a decimal comma ("12,5"). A number is read whole or not at all: "1,200" is never 1 or 200. */

const VULGAR: Record<string, number> = { "½": 1 / 2, "¼": 1 / 4, "¾": 3 / 4, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 1 / 8, "⅜": 3 / 8, "⅝": 5 / 8, "⅞": 7 / 8 };
const GAP = "[ \\u00a0\\u2009\\u202f]";
// a space inside a number groups its thousands ("1 200"), unless the figure before it numbers a thing: "step 2 150 mm" is step 2, 150 mm, and
// "step 2 1/2 in" is step 2, half an inch, where "each step 1 1/2 in" is one length
const NUMBERED = "(?<!(?<!\\b(?:each|every|per|all|the|of)\\s+)\\b(?:steps?|pl(?:y|ies)|layers?|cases?|elements?|holes?|walls?|regions?|nodes?|stations?|modes?|parts?|no\\.?|#)\\s*)";
const GROUPED = `\\d{1,3}(?:,\\d{3})+(?![\\d,])(?:\\.\\d+)?|${NUMBERED}[1-9]\\d{0,2}(?:${GAP}\\d{3})+(?!${GAP}?\\d|/)(?:\\.\\d+)?`;
const MIXED = `${NUMBERED}\\d+(?:${GAP}+|-)\\d+\\s*\\/\\s*\\d+(?![\\d/])|\\d+${GAP}?[½¼¾⅓⅔⅛⅜⅝⅞]|[½¼¾⅓⅔⅛⅜⅝⅞]`;
const FRACTION = "\\d+\\s*\\/\\s*\\d+(?![\\d/])";
const PLAIN = "(?:\\d+,\\d+(?![\\d,])|\\d*\\.\\d+|\\d+\\.?(?!\\d))";
const POWER = "(?:e[+-]?\\d+\\b|\\s*[x×*·]\\s*10\\s*(?:\\^\\s*[-−+]?\\d+|\\*\\*\\s*[-−+]?\\d+|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))?";

/** The source of a pattern for one unsigned number, without a capturing group, to be read by `readNumber`. */
export const NUMBER_SOURCE = `(?:${MIXED}|${GROUPED}|${FRACTION}|${PLAIN}${POWER})`;

const RAISED = "⁰¹²³⁴⁵⁶⁷⁸⁹";

/** The value of a number matched by `NUMBER_SOURCE`; NaN where it is not one. */
export function readNumber(written: string): number {
  let text = written.trim().toLowerCase().replace(/[−–]/g, "-").replace(/[\u00a0\u2009\u202f]/g, " ");
  let scale = 1;
  const power = /\s*[x×*·]\s*10\s*(?:(?:\^|\*\*)\s*([-+]?\d+)|([⁻⁺]?)([⁰¹²³⁴⁵⁶⁷⁸⁹]+))$/.exec(text);
  if (power) {
    const raised = power[1] ?? `${power[2] === "⁻" ? "-" : ""}${[...power[3]].map((c) => RAISED.indexOf(c)).join("")}`;
    scale = 10 ** Number(raised);
    text = text.slice(0, power.index);
  }
  const vulgar = /^(\d*)\s?([½¼¾⅓⅔⅛⅜⅝⅞])$/.exec(text);
  if (vulgar) return Number(vulgar[1] || 0) + VULGAR[vulgar[2]];
  const part = /^(?:(\d+)[\s-]+)?(\d+)\s*\/\s*(\d+)$/.exec(text);
  if (part) return Number(part[1] ?? 0) + Number(part[2]) / Number(part[3]);
  if (/^\d{1,3}(?:[, ]\d{3})+(?:\.\d+)?$/.test(text) && !/^0,/.test(text)) return Number(text.replace(/[, ]/g, "")) * scale;
  if (/^\d+,\d+(?:e[+-]?\d+)?$/.test(text)) text = text.replace(",", "."); // a decimal comma: thousands are three figures each
  return /^(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/.test(text) ? Number(text) * scale : NaN;
}
