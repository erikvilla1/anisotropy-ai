/**
 * The part's sizes in the engineer's own unit (ADR-0237 amendment 8). The server writes a part's own line and a plan's lines in
 * millimetres; for an engineer who wrote inches the page puts the inches first and keeps the millimetres after them. Words alone: nothing
 * sent to the server is rewritten. Pure, so `tests/part-inches.test.ts` holds it.
 */
import type { Sources } from "./one-tree";
import { METRIC_LENGTH, saysInches } from "./part-damage";
import { shown } from "./wing";

/** The source kept for the part's own shape where it was drawn from the engineer's words: the sentence that asked for it. */
export const DRAWN_FROM = "geometry";

const NUMBER = String.raw`\d[\d,]*(?:\.\d+)?`;
/** Sizes together before one unit, "1016 x 609.6 mm", and one size said of a thing, "88.9 mm across" or
 * "4.065 mm now". A coordinate ("y = 1016 mm") and millimetres already in brackets after their inches are neither. */
const TOGETHER = new RegExp(String.raw`(?<![\d.(=] ?)\b${NUMBER}(?: x ${NUMBER})+ mm\b(?!\))`, "g");
const SAID_OF = new RegExp(String.raw`(?<![\d.(=x] ?)\b(${NUMBER}) mm(?= (?:across|long|wide|deep|thick|in diameter|now)\b)`, "g");
/** Millimetres as inches, with the fewest digits that give the printed millimetres back. */
function inches(mm: string): string {
  const plain = mm.replaceAll(",", ""), places = plain.split(".")[1]?.length ?? 0, value = Number(plain) / 25.4;
  const back = (digits: number) => (Number(shown(value, digits).replaceAll(",", "")) * 25.4).toFixed(places) === Number(plain).toFixed(places);
  return shown(value, [3, 4, 5, 6, 7].find(back) ?? 8);
}

export function inchesFirst(text: string, first: boolean): string {
  if (!first) return text;
  return text.replace(TOGETHER, (sizes) => `${sizes.slice(0, -3).split(" x ").map(inches).join(" x ")} in (${sizes})`)
    .replace(SAID_OF, (_all, mm: string) => `${inches(mm)} in (${mm} mm)`);
}

/** Whether the words the part was drawn and set up from give its sizes in inches: some do and none in millimetres, centimetres or metres. */
export function writtenInInches(sources: Sources): boolean {
  const quotes = Object.values(sources).flatMap((s) => (s.source === "said" && s.quote ? [s.quote] : []));
  return quotes.some(saysInches) && !quotes.some((q) => METRIC_LENGTH.test(q));
}
