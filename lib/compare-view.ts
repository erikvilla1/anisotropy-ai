/** A comparison as the conversation shows it (ADR-0184 amendment 32): the answer in words, the graph over the values compared and a row for
 * each. The joint's and the repair's pages each fill one from their engine's answer; nothing here computes a result (ADR-0001). */
import type { Checks } from "./load-stands";
import type { PlotMark, PlotSeries } from "@/components/workspace/card-plot";
import { shown } from "./repair";

export type CompareView = {
  lead: string; second: string | null; rest: string[]; method: string;
  /** what the reader is asked to check, right under the lead */ check?: Pick<Checks, "width" | "strengths"> | null;
  graph: { title: string; note: string; series: PlotSeries[]; bounds: { x: number; label: string }[]; unit: string; across: string; limit: { value: number; label: string } | null; marks: PlotMark[]; alt: string } | null;
  table: { caption: string; head: string[]; rows: { cells: string[]; own: boolean }[] };
  /** tables that stand under it, never folded */
  more?: { caption: string; head: string[]; rows: string[][] }[];
};

/** "20, 30 and 60" */
export const listed = (items: string[]): string => (items.length > 1 ? `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}` : items[0] ?? "");
export const withUnit = (text: string, unit: string): string => (unit ? `${text} ${unit}` : text);
export const cap = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/** How one answer runs over the values compared, in one sentence: where a larger value stops mattering when the engine found such a place,
 * how it rises or falls from the first to the last, or where it is best when it does both. `better` is the way the answer should go. */
export function runsWords(name: string, unit: string, what: string, points: { value: number; is: number }[], is: string, better: "low" | "high", flat: { from: number; every_row: boolean } | null): string {
  const first = points[0], last = points[points.length - 1], at = (v: number) => withUnit(shown(v, 6), unit), of = (v: number) => withUnit(shown(v), is);
  const falls = last.is < first.is;
  if (flat?.every_row) return `Between ${at(first.value)} and ${at(last.value)}, the ${name} hardly changes the ${what}`;
  if (flat) return `Past ${at(flat.from)}, a ${/overlap|length/.test(name) ? "longer" : "larger"} ${name} hardly ${falls ? "lowers" : "raises"} the ${what}`;
  const steps = points.slice(1).map((p, k) => Math.sign(p.is - points[k].is)).filter((s) => s !== 0);
  if (!steps.length) return `The ${name} does not change the ${what}: ${of(first.is)} at every one`;
  if (steps.every((s) => s === steps[0])) return `The ${what} ${falls ? "falls" : "rises"} from ${of(first.is)} at ${at(first.value)} to ${of(last.is)} at ${at(last.value)}`;
  const best = points.reduce((b, p) => ((better === "low" ? p.is < b.is : p.is > b.is) ? p : b));
  return `The ${what} is ${better === "low" ? "lowest" : "highest"} at ${at(best.value)}: ${of(best.is)}`;
}

// a question of how long, how thick or how many something should be, or of what a longer or a thicker one brings
const SHOULD = /\bhow\s+(?:long|short|much|many|thick|thin|big|large)\b.*\b(?:should|must|need(?:s|ed)?|do\s+(?:i|we)\s+need|is\s+enough|to\s+(?:be|use|make))\b|\bwhat\s+(?:\w+\s+){0,2}(?:length|overlap|thickness|bondline|number\s+of\s+steps)\s+(?:should|do\s+(?:i|we)\s+need|is\s+(?:best|enough))\b|\bbest\s+(?:overlap|bondline|bond\s+thickness|step\s+length)\b/i;
const WOULD = /\b(?:would|will|does|do|is|can)\b.*\b(?:longer|shorter|thicker|thinner|more|less|fewer)\b.*\b(?:help|better|worse|lower|raise|reduce|increase|change|matter|make)\b|\bhow\s+does\b.*\b(?:change|depend|vary)\b.*\b(?:with|on)\b|\bcompare\b.*\b(?:lengths|overlaps|thicknesses|bondlines)\b/i;
/** Whether a question asks what one value should be, or what more or less of it brings, and names no value itself. */
export const asksWhatItShouldBe = (text: string): boolean => !/\d/.test(text) && (SHOULD.test(text) || WOULD.test(text));
