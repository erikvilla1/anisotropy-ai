/** A load in figures with its multiple beside it (ADR-0136 amendment 15): what the reader of the load asked for (lib/repair-level.ts) and the
 * count of the numbers beside a factor of safety (lib/repair-safety.ts) both go by. Pure words: nothing is worked here. */
import { NUMBER_SOURCE } from "./numbers";
import { changesOfLoad } from "./load-change";
import type { Span } from "./numbers-left";

export const MULTIPLE = String.raw`(?:twice|thrice|double|triple|half|(?:${NUMBER_SOURCE}|two|three|four|five|six|seven|eight|nine|ten|twelve)\s*(?:(?:times|x|×)(?![\w])|%|per\s?cent\b))`;
export const LOAD_FIGURE = String.raw`(?:a\s+(?:load|push|pull)\s+of\s+)?${NUMBER_SOURCE}\s*(?:k|m)?(?:n|lbs?|lbf|kips?)\s*(?:/|per\b)\s*(?:mm|m|in\w*|cm)\b`;
/** A figure with its multiple straight before it, "twice 200 N/mm": the figure is what is multiplied. */
export const MULTIPLIED_FIGURE = new RegExp(String.raw`(?<![\w.,/^#-])(${MULTIPLE})\s+(?:of\s+)?(?:(?:the|its|a)\s+(?:(?:present\s+)?load\s+of\s+)?)?${LOAD_FIGURE}`, "i");
/** A load with its multiple behind it, "100 N/mm times 3", "100 N/mm x3", "100 N/mm (tripled)", or before it with a sign no reader takes, "3 * 100
 * N/mm": the one level as "3 times 100 N/mm", which is read whole. A size, a count or a second multiple behind the number leaves it as it is. */
const COUNT_WORD = "two|three|four|five|six|seven|eight|nine|ten|twelve";
export const MULTIPLE_BEHIND = new RegExp(String.raw`(${LOAD_FIGURE})\s*,?\s*\(?\s*(?:(?:multiplied\s+by|times)\s+|[x×*]\s*)(${NUMBER_SOURCE}|(?:${COUNT_WORD})\b)(?:\s*\))?(?=\s*(?:[?!,;:)]|\.(?!\d)|$|(?:and|or|now|then|please|too|instead|with|under|in|by|on|for|as|before|is|does|do|will|without|the|it|still)\b(?!\s+(?:a\s+)?(?:half|third|quarter|\d))))`, "gi");
/** "The load is 200 N/mm and it must take twice that": the multiple is of the load before it. A range up to it is two loads. */
export const MULTIPLE_OF_IT = new RegExp(String.raw`(?<!\b(?:between|from)\s+)(${LOAD_FIGURE})(?!\s*,?\s*(?:or|and|to|up\s+to)\s+${MULTIPLE})(\b[^.?!;]{0,80}?\s)(${MULTIPLE})(?:\s+of)?\s+(?:that|this)\b(?!\s+[a-z]*\s*(?:load|pull|push))`, "gi");
export const TURNED_BEHIND = new RegExp(String.raw`(${LOAD_FIGURE})\s*,?\s*\(?\s*(doubled|tripled|quadrupled|halved)\b(?:\s*\))?`, "gi");
export const SIGNED_BEFORE = new RegExp(String.raw`(?<![\w.,/^#-])(${NUMBER_SOURCE})\s*(?:\*|[x×](?=\d))\s*(?=${LOAD_FIGURE})`, "gi");
/** "Twice the load", "150 % of the load". */
const OF_LOAD = new RegExp(String.raw`(?<![\w.,/^#-])(${MULTIPLE})(?=\s+(?:of\s+)?(?:the|its|this|that|our|my)\s+(?:(?:applied|stated|present|design)\s+)?loads?\b)`, "gi");
const YES_NO = /\b(?:is|are|does|do|will|would|can|could)\s+(?:it|the|this|that|we|our|my|an?|any|each|one)\b/i;
/** A sweep or a search takes its load by itself, so a multiple of it is not read there. */
const SEARCHES = /\b(?:sweep|find|search|smallest|shortest|thinnest|longest|largest|best|fewest|suggest|optimi[sz]e)\b/i;
/** A multiple said of one part or for one reason may be a factor: "times 3 for the bond". */
const FOR_A_PART = /^[\s)]*(?:for|on|in|because)\b/i;
/** Where a yes or no question multiplies the load it asks at: the load's reader judges at the product, so beside a factor of safety that number is
 * read. In any other sentence it is not known to be, and stays a number nothing read. */
export function multiplesOfLoad(sentence: string): Span[] {
  if (!YES_NO.test(sentence) || SEARCHES.test(sentence)) return [];
  const spans: Span[] = [], add = (start: number, end: number) => { if (!FOR_A_PART.test(sentence.slice(end))) spans.push({ start, end }); };
  for (const m of sentence.matchAll(new RegExp(MULTIPLIED_FIGURE.source, "gi"))) if (!FOR_A_PART.test(sentence.slice(m.index + m[0].length))) spans.push({ start: m.index, end: m.index + m[1].length });
  for (const m of sentence.matchAll(OF_LOAD)) spans.push({ start: m.index, end: m.index + m[1].length });
  for (const pattern of [MULTIPLE_BEHIND, TURNED_BEHIND]) for (const m of sentence.matchAll(pattern)) add(m.index + m[1].length, m.index + m[0].length);
  for (const m of sentence.matchAll(SIGNED_BEFORE)) spans.push({ start: m.index, end: m.index + m[1].length });
  return spans;
}

/** A load said as an amount put on the load stated, "if the load rises by 200 N/mm", "200 N/mm more", or taken from it, "take 40 N/mm off the load":
 * the amount as written, its sign and what it is measured from, never the load itself (`lib/load-change.ts`, one rule for every page). "Rises to
 * 200 N/mm" is the load; null where no amount is said so. */
export const amountOnLoad = changesOfLoad(LOAD_FIGURE, true);
