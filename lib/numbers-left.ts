/** The one rule that no number is dropped without a word (ADR-0136 amendment 15): given a text and the places in it that were used, every other
 * number of it that is not plainly another thing's. Whoever reads a load or a factor from a text gives an answer at it only where none is left,
 * and names what is. A number is another thing's where its own unit, count or label says so: "0.2 mm", "3 plies", "step 2", "FM 300". Numbers in
 * words count ("times three", "twice", "a third of"). Pure, so `tests/numbers-left.test.ts` holds it. */
import { NUMBER_SOURCE, WORDED_SOURCE } from "./numbers";

export type Span = { start: number; end: number };
export type NumberLeft = Span & { text: string };

const MANY = String.raw`(?:twice|thrice|half|doubl(?:e|ed|es|ing)|tripl(?:e|ed|es|ing)|trebl(?:e|ed|es|ing)|quadrupl(?:e|ed|es|ing)|halv(?:e|ed|es|ing)|[a-z]+fold)`;
const PART = String.raw`(?:an?|one|two|three)[\s-]+(?:thirds?|quarters?|fifths?|sixths?|eighths?|tenths?)`;
/** A figure stands apart from the word or the figure before it, except behind the sign that joins it to a load: "N/mm x3", "N/mm/3", "+3". */
const FIGURE = String.raw`(?:(?<![\w.,^#/±-])|(?<=(?:^|[\s(])[x×*/+−-])|(?<=\d[x×*])|(?<=/(?:mm|cm|m|in|ft)[x×*/+−-]))${NUMBER_SOURCE}`;
const ANY = new RegExp(String.raw`${FIGURE}|\b${PART}\b|${WORDED_SOURCE}|\b(?:dozens?|${MANY})\b`, "gi");
/** Letters straight behind a figure that leave it a number: "3x", "100N". Any other is a name's or an order's: "3D", "2nd". */
const STILL_A_NUMBER = /^(?:x(?![a-z])|(?:k?n|lbf?s?|kips?)(?![a-z]))/i;

const UNIT = String.raw`(?:mm|cm|m|µm|um|in(?=\s*(?:[?.,;:)]|$)|\s+(?:thick|wide|long|deep|steps?|ply|plies))|inch(?:es)?|ft|feet|mils?|deg\w*|[°º]|[kmg]?pa|psi|ksi|msi|(?:k?n|lbf?)\s*\/\s*(?:mm|m|in)\s*(?:\^?\s*2|²)|k?j\/m\w*|kg|grams?|elements?)(?![a-z/])`;
const THING = String.raw`(?:pl(?:y|ies)|steps?|layers?|holes?|bolts?|fasteners?|cases?|repairs?|patch(?:es)?|elements?|nodes?|sides?|stages?|points?|plates?|parts?|ends?|edges?|runs?|models?|mesh(?:es)?|ledges?|adherends?|laminates?|materials?|metals?|adhesives?|questions?|directions?|digits?|decimals?)\b`;
/** At most one word of its kind may stand between a count and what is counted: "3 patch plies", never "3 on the plies". */
const COUNTED = String.raw`(?:(?!(?:times|x|on|for|and|or|of|the|with|in|at|to|per|if|is|by|over|more|as|on|from)\b)[a-z]+[\s-]+)?${THING}`;
const ANOTHERS = new RegExp(String.raw`^\s*-?\s*(?:${UNIT}|${COUNTED})`, "i");
const LABEL = new RegExp(String.raw`(?:\b(?:cases?|repairs?|pl(?:y|ies)|steps?|layers?|holes?|figures?|fig\.?|tables?|sections?|parts?|options?|versions?|items?|numbers?|no\.?|pages?|chapters?|examples?|problems?|tests?|runs?|elements?|nodes?|stages?|questions?|type|grade|class|patch|laminate|model|mesh)\s*#?|[#§])\s*(?:\d+\s*(?:,|and|or|to|-|–)\s*)*$`, "i");
/** A material by its name, and a property by its symbol: "FM 300", "EA 9394", "nu12 = 0.3". */
const NAMED = /(?:\b(?:FM|EA|AF|IM|AS|HTS|HM|T|M|AL|Al|Ti|SS)[\s-]?|\b(?:nu|v|E|G|S|X|Y|Vf|rho|alpha|cte)\w{0,3}\s*=\s*|ν\w*\s*=?\s*|[Pp]oisson\S*(?:\s+ratio)?\s*(?:of|is|=)?\s*)$/;
/** "Double" and "half" of a thing that is no load: "a double lap", "half the bond", "each half". */
const DOUBLE_THING = /^[\s-]*(?:lap|strap|sided|shear|check|stepped|scarf|sweep)\b/i;
const HALF_THING = /^(?:\s+of)?(?:\s+(?:the|its|this|that|an?|my|our|each))*\s+(?!(?:loads?|loading|force|pull|push|tension|compression|that|this|it|as|of|applied|stated|present|design|limit|ultimate|again|more|times)\b)[a-z]/i;

function anothers(text: string, start: number, end: number): boolean {
  const word = text.slice(start, end), before = text.slice(Math.max(0, start - 60), start), after = text.slice(end, end + 60);
  if (/^doubl/i.test(word) && DOUBLE_THING.test(after)) return true;
  if (/^half$/i.test(word) && (HALF_THING.test(after) || /\b(?:lower|upper|other|each|one|left|right|first|second|top|bottom)\s+$/i.test(before))) return true;
  if (/^(?:an?|one|two|three)\b/i.test(word) && /\s|-/.test(word)) return HALF_THING.test(after); // "a third of the bond"
  if (new RegExp(`^${MANY}$`, "i").test(word)) return false;
  if (/^one$/i.test(word) || (/^[a-z_]/i.test(after) && !STILL_A_NUMBER.test(after))) return true; // "this one", "2nd"
  return ANOTHERS.test(after) || LABEL.test(before) || NAMED.test(before);
}

/** The numbers of `text`, in order, that lie in none of the places `used` and are not plainly another thing's. A layup in brackets has none. */
export function numbersLeft(text: string, used: readonly Span[]): NumberLeft[] {
  const open = text.replace(/\[[^\]]*\]\s?\w{0,3}/g, (all) => "~".repeat(all.length));
  return [...open.matchAll(ANY)].map((m) => ({ start: m.index, end: m.index + m[0].length, text: m[0].trim() }))
    .filter(({ start, end }) => !used.some((u) => start < u.end && end > u.start) && !anothers(open, start, end));
}
