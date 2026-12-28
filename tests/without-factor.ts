/** The bonded joint answers with the words "no factor of safety applied" taken off, for the tests of everything else they say. Each is first held to have said it:
 * an answer that gives a load, a margin or a verdict and speaks of no factor fails here (ADR-0184 amendment 50). The factor's own words: joint-factor.test.ts. */
import assert from "node:assert/strict";
import * as cards from "../lib/joint-card";
import * as cases from "../lib/joint-cases";
import * as chat from "../lib/joint-chat";
import * as compare from "../lib/joint-compare";
import * as design from "../lib/joint-design";

const VERDICT = /\bstays? elastic (?:at|under|with)\b|^(?:Yes|No), |\bholds at\b|^Nothing that is checked fails at/;
const strip = (line: string): string => line.replace(/,? with no factor of safety(?: applied)?/g, "").replace(/(^|\s)No factor of safety is applied\.(?=\s|$)/g, "").trim();
/** Any answer, without those words, wherever they stand in it. */
export function bare<T>(value: T): T {
  if (typeof value === "string") return strip(value) as T;
  if (Array.isArray(value)) return value.map((each) => bare(each)).filter((each, i) => each !== "" || value[i] === "") as T;
  return value && typeof value === "object" ? Object.fromEntries(Object.entries(value).map(([key, each]) => [key, bare(each)])) as T : value;
}
const said = (words: string[], what: string): void => { if (words.some((line) => VERDICT.test(line))) assert.match(words.join(" "), /factor of safety/, `${what} says nothing of the factor of safety`); };

export const jointAnswer: typeof chat.jointAnswer = (...given) => {
  const answer = chat.jointAnswer(...given);
  if (given[1] && answer.kind === "answer") {
    const words = [answer.heading, ...answer.lines];
    if (["limit", "failure", "breaks"].includes(answer.asks ?? "")) assert.match(words.join(" "), /factor of safety/, `"${given[2]}" says nothing of the factor of safety`);
    said(words, `"${given[2]}"`);
  }
  return bare(answer);
};
export const jointCompareView: typeof compare.jointCompareView = (...given) => { const view = compare.jointCompareView(...given); said([view.lead, view.second ?? "", ...view.rest], "a comparison"); return bare(view); };
export const jointCasesView: typeof cases.jointCasesView = (...given) => { const view = cases.jointCasesView(...given); said([view.lead, view.second ?? "", ...view.rest], "side by side joints"); return bare(view); };
export const bondDesignView: typeof design.bondDesignView = (...given) => { const view = design.bondDesignView(...given); assert.match(JSON.stringify(view), /factor of safety/); return bare(view); };
export const cardWords: typeof cards.cardWords = (...given) => bare(cards.cardWords(...given));
export const cardAnswers: typeof cards.cardAnswers = (...given) => bare(cards.cardAnswers(...given));
