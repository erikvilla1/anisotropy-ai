/** What makes a number of a message a load (ADR-0136 amendment 14): a load's unit, or the word load beside it, and never in a sentence that
 * speaks of a factor unless its unit says so. Any other bare number is asked about: "use 1.5 each for heat and for the fitting as a factor of
 * safety" sets no load of 1.5. Pure: it reads words, and computes nothing. */

/** A sentence that speaks of a factor or a margin, by whatever name: a number in it with no unit is no load and no size. */
export const SPEAKS_OF_FACTOR = /\bfactor(?:s|ed|ing)?\b|\bsafety\b|\bmargins?\b|\bknock-?downs?\b|\breserves?\b|\ballowances?\b|\bin hand\b|\bf\.?\s?o\.?\s?s\b|\b[fs]\.?\s?[fs]\b/i;

const LOAD_WORD = String.raw`(?:loads?|loading|pull|tension)`;
const BEFORE = new RegExp(String.raw`\b${LOAD_WORD}(?:'s)?(?:\s+(?:per|unit|width|on|in|across|along|the|this|that|its|it|our|my|a|an|plate|panel|repair|laminate|patch|part|slice|is|was|be|should|must|would|will|were|to|at|of|now|up|down|back|about|around|only|just|equals?|value|stated|applied|instead|as))*\s*[=:]?\s*$`);
const AFTER = new RegExp(String.raw`^\s*(?:(?:as|for|is|of)\s+)?(?:(?:the|a|its|my|our|this)\s+)?(?:(?:applied|stated|new)\s+)?${LOAD_WORD}\b`);
/** A unit that is no load per unit width: the number before it is no bare one ("2 kN", "50 kg", "120 newtons"). */
const OTHER_UNIT = /^\s*-?(?:[km]?n|newtons?|kilonewtons?|lbf?s?|pounds?|kips?|kgf?|kilos?|tons?|tonnes?|g)\b(?!\/)/;

/** Whether the bare number standing from `at` to `end` in a sentence is said to be a load, by the word beside it. */
export const saidAsLoad = (sentence: string, at: number, end: number): boolean =>
  !SPEAKS_OF_FACTOR.test(sentence) && !OTHER_UNIT.test(sentence.slice(end)) && (BEFORE.test(sentence.slice(0, at)) || AFTER.test(sentence.slice(end)));

const SIZE_BESIDE = /\b(?:steps?|ledges?|overlaps?|bond ?lines?|damage|hole|diameter|thickness|lengths?)\b([^,.;:\d]*)$/;
/** Whether a bare number is a size's: any in a sentence with no factor in it, else only one right after the size it sets. */
export function saidAsSize(sentence: string, at: number): boolean {
  if (!SPEAKS_OF_FACTOR.test(sentence)) return true;
  const beside = sentence.slice(0, at).match(SIZE_BESIDE);
  return beside !== null && !SPEAKS_OF_FACTOR.test(beside[1]);
}

/** A change asked for by a verb on the quantity itself, "raise the load", or by a word of its size, "a longer step". */
export const CHANGES_IT = new RegExp(String.raw`\b(?:set|make|change|increase|decrease|reduce|raise|lower|bump|double|halve|triple|shorten|lengthen|thicken|thin|widen|grow|shrink|add|remove|drop|move|switch)\s+`
  + String.raw`(?:(?:the|this|that|its|my|our|each|every|all|both|applied|stated|patch|cover|adhesive|bond|a|an|another|one)(?:'s)?\s+)*(?:${LOAD_WORD}|steps?|ledges?|overlaps?|bond\s?-?lines?|damage|hole|diameter)\b(?!\s+(?:factor|safety|margin))`
  + String.raw`|\b(?:longer|shorter|thicker|thinner|bigger|smaller|wider|narrower)\b`);

/** What the page says of a number it reads as no load. */
export const notALoad = (said: string): string =>
  `“${said}” is not read as a load. Write a load with its unit, “100 N/mm”, or with the word load, “a load of 100”. Write a factor as “a factor of safety of 2”.`;

/** A bare number put on something, "allow 1.5 for heat", "take 1.5 on wear": a factor said without its name, or a value of nothing the page
 * holds. A question beside it is not answered as though it were not there. */
export const PUT_ON = /\b(?:use|using|take|allow|put|apply|hold|keep|assume|with|add|include)\s+(\d+(?:\.\d+)?)\s+(?:each\s+|more\s+|extra\s+)?(?:on|for)\s+(?!(?:each|every|all|the)?\s*(?:steps?|ledges?|overlaps?|loads?|bond ?lines?|damage|hole|diameter)\b)/;
