/** A change of load said in words: "raise the load by 5 kN", "take 40 N/mm off the load", "5 kN more", "plus 5 kN" (ADR-0099 amendment 20). The amount
 * is a difference from the load a result was solved at, never a load itself: a page works from the load held, or gives no verdict. One rule
 * for every page that reads a load. Pure: it reads words, and imports nothing. */

const LOAD = String.raw`(?:(?:the|this|that|its|my|our|an?|applied|present|current|total|limit|ultimate|design|allowable|safe)\s+)*(?:loads?|loading|force|pull|push|pressure|tension|compression|displacement|stretch|extension|moment|line\s+load|running\s+load|it|this|that|things)\b`;
const UP = String.raw`(?:rais(?:e|es|ed|ing)|increas(?:e|es|ed|ing)|ris(?:e|es|ing|en)|rose|grow(?:s|n|ing)?|grew|climb(?:s|ed|ing)?|bump(?:s|ed|ing)?(?:\s+up)?|jump(?:s|ed|ing)?|boost(?:s|ed|ing)?|(?:go|goes|going|went|gone|turn(?:s|ed)?|push(?:es|ed)?|put|bring|brought|take|taken|took|move[sd]?|step(?:s|ped)?|crank(?:s|ed)?|is|are|was|gets?)\s+(?:${LOAD}\s+)?up|overload(?:s|ed|ing)?)`, MORE = "exceed(?:s|ed|ing)?|up|higher|greater|bigger|larger|heavier|more|harder";
const DOWN = String.raw`(?:reduc(?:e|es|ed|ing)|decreas(?:e|es|ed|ing)|(?<!\b(?:the|an?|this|that|its)\s+)lower(?:s|ed|ing)?|drop(?:s|ped|ping)?|fall(?:s|en|ing)?|fell|cut(?:s|ting)?|shrink(?:s|ing)?|shrunk|eas(?:e|es|ed|ing)(?:\s+off)?|back(?:s|ed)?\s+off|unload(?:s|ed|ing)?|(?:go|goes|going|went|gone|turn(?:s|ed)?|bring|brought|take|taken|took|move[sd]?|step(?:s|ped)?|is|are|was|gets?)\s+(?:${LOAD}\s+)?down)`, LESS = "down|lower|less|smaller|lighter|softer";
const ABOUT = String.raw`(?:(?:about|around|only|just|exactly|roughly|nearly|almost|another|at\s+least|at\s+most|some|say|an?|the|further|extra|additional)\s+)*`;
const RISE = String.raw`(?:increase|rise|jump|growth|overload|addition|step\s+up|margin\s+on\s+top)`, FALL = String.raw`(?:reduction|decrease|drop|cut|fall|step\s+down)`;
/** Between the word of change and "by": no other clause, and no other thing done. */
const GAP = String.raw`(?:(?!\b(?:and|or|then|but|to)\b)[^.?!;,\d]){0,48}?`;

/** "5 kN more than now" is a change; "is 5 kN more than it can take?" compares a load with a limit. */
/** A load of its own, named or solved, which an amount can stand above or under: "5 kN under the limit load". "12 kN under tension" says how the part
 * is loaded. */
const A_LOAD = String.raw`(?:what\s+(?:it|i|we|you|is)\b|(?:(?:the|this|that|its|my|our)\s+(?:(?:applied|present|current|total|limit|ultimate|proof|design|allowable|safe|failure|stated|solved|given|same)\s+)*|(?:limit|ultimate|proof|design|allowable|failure)\s+)(?:loads?|force|limit|ultimate|allowable)\b(?!\s+(?:cases?|paths?|directions?|steps?)\b))`;
const THAN_NOW = String.raw`(?!\s+than\b(?!\s+(?:now|today|before|this|that|what\s+(?:it\s+)?(?:is|i\s+)|(?:the|its|this|that|my)\s+(?:(?:applied|stated|present|current|solved)\s+)?(?:load|force|pull))\b(?!\s+(?:it|that)\s+(?:can|could|fails|breaks))))`;

const before = (words: string): RegExp => new RegExp(String.raw`\b(?:${words})\s*$`, "i"), after = (words: string): RegExp => new RegExp(String.raw`^\s*(?:of\s+(?:the\s+)?(?:load|force|pull)\s+|(?:load|force|pull)\s+)?(?:${words})\b`, "i");
const RULES: [RegExp, RegExp, 1 | -1][] = [
  // "raise the load by 5 kN", "the load goes up by 5 kN", "raise the load 5 kN"
  [before(String.raw`(?:${UP}|${MORE})\b${GAP}\bby\s+(?:up\s+to\s+)?${ABOUT}`), /^/, 1], [before(String.raw`(?:${DOWN}|${LESS})\b${GAP}\bby\s+(?:up\s+to\s+)?${ABOUT}`), /^/, -1],
  [before(String.raw`${UP}\s+(?:${LOAD}\s+)?(?:up\s+)?${ABOUT}`), /^/, 1], [before(String.raw`${DOWN}\s+(?:${LOAD}\s+)?(?:down\s+)?${ABOUT}`), /^/, -1],
  // "an increase of 5 kN", "a 5 kN increase"
  [before(String.raw`${RISE}\s+(?:(?:in|to|on)\s+${LOAD}\s+)?(?:of|by)\s+${ABOUT}`), /^/, 1], [before(String.raw`${FALL}\s+(?:(?:in|to|on)\s+${LOAD}\s+)?(?:of|by)\s+${ABOUT}`), /^/, -1],
  [/$/, after(RISE), 1], [/$/, after(FALL), -1],
  // "plus 5 kN", "the load + 5 kN", "another 5 kN", "an extra 5 kN", "if I add 5 kN"
  [before(String.raw`(?:plus|add(?:s|ed|ing)?|another|extra|additional|further|on\s+top\s+of)\s+${ABOUT}`), /^/, 1], [before(String.raw`(?:minus|subtract(?:s|ed|ing)?|remov(?:e|es|ed|ing)|deduct(?:s|ed|ing)?|shed(?:s|ding)?)\s+${ABOUT}`), /^/, -1],
  [new RegExp(String.raw`\b${LOAD}\s*[+]\s*$`, "i"), /^/, 1], [new RegExp(String.raw`\b${LOAD}\s+[-−–]\s+$`, "i"), /^/, -1],
  // "5 kN more", "5 kN on top", "5 kN above the load", "40 N/mm off the load"
  [/$/, after(String.raw`(?:more|extra|higher|greater|bigger|larger|heavier|harder|additional|further)\b${THAN_NOW}|added|on\s+top|(?:above|over|beyond|past|in\s+excess\s+of)\s+${A_LOAD}`), 1],
  [/$/, after(String.raw`(?:less|lower|smaller|lighter|softer)\b${THAN_NOW}|removed|(?:taken\s+)?off(?=\s+(?:of\s+)?(?:${LOAD}|what)|\s*(?:[?.!,;]|$))|taken\s+away|short\s+of(?=\s+${A_LOAD})|(?:below|under(?=\s+(?:the|this|that|its|my|our|what)\b))\s+${A_LOAD}`), -1],
];

/** Whether the amount written from `at` to `end` in the text is added to a load (1) or taken off one (-1); null where it is a load itself. */
export function changeOfLoad(text: string, at: number, end: number): 1 | -1 | null {
  const lead = text.slice(Math.max(0, at - 120), at), rest = text.slice(end, end + 60);
  if (/^\s*(?:(?:so|and)\s+)?(?:is|are|was)\s+$/i.test(lead)) return null; // "is 12 kN below the failure load?" compares a load
  return RULES.find(([ahead, behind]) => ahead.test(lead) && behind.test(rest))?.[2] ?? null;
}
