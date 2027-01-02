/** What a message sent on the part's page does while a plan's question waits (ADR-0237 amendment 6). A plan that asks back holds the
 * sentence it was asked of, and the next message is joined to it as its answer. A message that is plainly a request of its own ("Make
 * the patch 13 in across", while the thickness of a ply is asked for) goes alone, and the question stays open. When it is not plain,
 * the message is joined, as it always was: an answer taken for a request would be lost.
 * Pure: `tests/own-request.test.ts` runs it in Node. */

import { isQuestion } from "./ask-words";

/** The things of a part a message can be about, each by the words that name it. */
const THINGS: Record<string, RegExp> = {
  patch: /\b(?:patch(?:es)?|repairs?)\b/i,
  damage: /\b(?:damag\w*|holes?|cracks?|dents?|burns?|deep|depth)\b/i,
  material: /\b(?:materials?|prepregs?|fabrics?|alumini?um|steel|titanium)\b|\b[a-z]{1,3}\d{1,4}[a-z]?\/\d{3,4}/i,
  plies: /\b(?:pl(?:y|ies)|lay-?ups?|layers?|laminates?|stacking)\b|\[[-+±\d]/i,
  load: /\b(?:loads?|loaded|forces?|pressure|pull(?:s|ed)?|push(?:es|ed)?|press(?:es|ed)?)\b|\d\s*(?:k?N|lbf?|kips?|[kM]?Pa|psi)\b/i,
  support: /\b(?:supports?|supported|clamp(?:s|ed)?|held|hold|fix(?:ed)?|pinned|rollers?)\b/i,
  adhesive: /\b(?:adhesives?|glues?|bond[\s-]?lines?)\b/i,
  mesh: /\b(?:mesh|elements?)\b/i,
  report: /\breport\b/i,
};
const thingsIn = (text: string): string[] => Object.keys(THINGS).filter((thing) => THINGS[thing].test(text));

const LEAD = String.raw`^\s*(?:(?:now|then|next|also|and|ok(?:ay)?|please|first|let'?s|(?:can|could|would|will)\s+you)[\s,]+)*`;
/** A word of change opens it: "make the patch", "now change the load", "can you add". */
const CHANGES = new RegExp(`${LEAD}(?:change|make|add|remove|replace|swap|switch|move|set|solve|draw|delete|increase|reduce|raise|lower)\\b`, "i");
/** Something said to be otherwise than it was: "The hole is 4 in across now, not 3.5 in". */
const NOW_OTHERWISE = new RegExp(`${LEAD}the\\s+[^.;]{2,40}?\\s(?:is|are|should\\s+be)\\s[^.;]*\\b(?:now|not|instead)\\b`, "i");
/** Other words that ask for work, or for nothing, and answer no question when they name nothing it asks about. */
const NO_ANSWER = new RegExp(`${LEAD}(?:solve|run|show|undo|work|try|compare|open|print|thanks?|great|nice|good)\\b`, "i");

/** The words that only ask to work or solve again what the page holds, with no value in them: "Work the damaged panel and its patch
 * again", ", then solve it". They name what was worked before, not what the message is about (ADR-0237 amendment 9). */
const ONLY_AGAIN = /(^|[.;,!]\s*|\s)(?:(?:and|then|now|please|also)[\s,]+)*(?:re-?)?(?:work|solve|run|do|check|analy[sz]e|calculate)\b(?!\s+out\b)(?:(?![.;,!?\d]|\band\s+(?:make|change|set|add)\b).)*?\bagain\b/gi;
/** What a message is about: its words without those, unless it says nothing else. */
const itsOwnWords = (message: string): string => { const rest = message.replace(ONLY_AGAIN, "$1"); return /[a-z]/i.test(rest) ? rest : message; };

/** The question that waits: the sentence it was asked of, and its words. */
export type OpenQuestion = { ask: string; question: string };

const asksForWork = (message: string): boolean => CHANGES.test(message) || NOW_OTHERWISE.test(message) || isQuestion(message);

/** Whether a message is a request of its own while a question waits: it opens with a word of change, says something is otherwise now, or
 * asks something, and every thing it names is one neither the question nor its sentence names. What it only asks to work again is not
 * a thing it names: "Add two more plies. Work the damaged panel again" is about plies. */
export function ownRequest(message: string, open: OpenQuestion): boolean {
  const own = itsOwnWords(message);
  const named = thingsIn(own);
  const held = thingsIn(`${open.ask} ${open.question}`);
  return named.length > 0 && asksForWork(own) && !named.some((thing) => held.includes(thing));
}

/** Whether a message answers a question that a request has gone by. It is no longer the last thing said, so the message must look like
 * its answer: no request, and either about what the question asks, or short and about nothing else ("0.0075 in", "yes"). */
export function answersLater(message: string, open: OpenQuestion): boolean {
  if (asksForWork(message)) return false;
  const named = thingsIn(message);
  if (named.length) { const asked = thingsIn(open.question); return named.every((thing) => asked.includes(thing)); }
  return !NO_ANSWER.test(message) && message.trim().split(/\s+/).length <= 8;
}
