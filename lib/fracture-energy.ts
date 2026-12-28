/** A fracture energy is written in the unit of a load per width: 0.3 N/mm is 0.3 kJ/m² of a crack and also 0.3 N on each millimetre of a strip.
 * What it is of is in the words round it. A figure these words claim is never read as a load, on any page (ADR-0136 amendment 18): "set the
 * peel fracture energy to 0.3 N/mm", "with GIc = 0.3 N/mm", "a toughness of 0.3 N/mm". Pure, so `tests/fracture-energy.test.ts` holds it. */
import { NUMBER_SOURCE } from "./numbers";

/** The names of a fracture energy, and of the other values of a bond written per width. "The peel" alone names a stress as well as one. */
const NAME = String.raw`(?:energ(?:y|ies)(?:[\s-]+release(?:[\s-]+rates?)?)?|toughness(?:es)?|release\s+rates?|[gj][\s_]?\{?(?:i{1,3}|1|2|3)?\s?c\}?|g_?(?:i{1,3}|f)|peel\s+(?:strengths?|resistances?))`;
const NAMES = new RegExp(String.raw`(?<![a-z\d])${NAME}(?![a-z\d])`, "gi");
/** A figure per width, as any page writes one. */
const PER_WIDTH = new RegExp(String.raw`(?<![\w.,/^#])${NUMBER_SOURCE}\s*(?:k|m)?(?:n|newtons?|lbs?|lbf|pounds?|kips?)\s*(?:/|per\b)\s*(?:mm|millimet(?:er|re)s?|m|met(?:er|re)s?|in(?:ch(?:es)?)?|cm)\b(?!\s*(?:²|\^?2))`, "gi");
/** Words between the name and the figure that give the figure to something else: the load, or what the repair does under it. */
const TO_THE_LOAD = /\b(?:loads?|loaded|loading|pull(?:s|ed|ing)?|push(?:es|ed|ing)?|tension|compression|carr(?:y|ies)|holds?|takes?|withstands?|survives?|bears?|elastic|yields?|fails?|breaks?|cracks?|lets?\s+go|under|safe|ok(?:ay)?|strong|sees?|feels?|gets?|appl(?:y|ied)|must)\b|[?;]|[.!](?=\s)/i;
/** "At" gives a figure to the load where it does not follow the name itself: "toughness at 0.3 N/mm", but "with that toughness, is it fine at 200 N/mm". */
const AT_A_LOAD = /\S.*\bat\s*$/i;
/** What stands between two figures of one list: "0.3 and 1.2 N/mm", "0.3 N/mm in peel and 1.2 N/mm in shear", "from 0.3 N/mm to 0.5 N/mm". */
const LISTED = /^\s*(?:\(?(?:in|for|of)\s+(?:the\s+)?(?:peel|shear|opening|sliding|tearing|mode\s+\w+)\)?\s*)?(?:,|;|and|or|to|then|-|–|&|\/|instead\s+of|rather\s+than|not|from|by|,\s*and)?\s*(?:(?:in|for|of)\s+(?:the\s+)?(?:peel|shear|opening|sliding|tearing|mode\s+\w+)\s*(?:to|of|is|=|:)?\s*)?$/i;
/** The name behind its figure: "0.3 N/mm of toughness", "a 0.3 N/mm peel fracture energy". */
const NAMED_BEHIND = new RegExp(String.raw`^\s*\(?(?:of\s+|as\s+(?:the\s+|its\s+)?|for\s+(?:the\s+|its\s+)?)?(?:(?:the|its|adhesive|bond|glue|critical|strain|total|cohesive|interlaminar|delamination|mode\s+\w+|peel|shear|opening|sliding|fracture)(?:['’]s)?\s+)*${NAME}(?![a-z])`, "i");
const LOAD_BEHIND = /^\s*(?:of\s+)?(?:(?:the|applied|design|limit|ultimate|steady)\s+)*(?:loads?|pull|push|tension|compression)\b/i;

export type EnergySpan = { start: number; end: number };

/** The figures per width of a text that its words give to a fracture energy, in the order written. */
export function energyFigures(text: string): EnergySpan[] {
  const names = [...text.matchAll(NAMES)].map((m) => ({ start: m.index, end: m.index + m[0].length })), found: EnergySpan[] = [];
  if (!names.length) return found;
  let last: EnergySpan | null = null;
  for (const m of text.matchAll(PER_WIDTH)) {
    const start = m.index, end = start + m[0].length, after = text.slice(end);
    if (LOAD_BEHIND.test(after)) { last = null; continue; }
    const name = names.findLast((n) => n.end <= start), between = name && text.slice(name.end, start);
    const follows = between !== undefined && !TO_THE_LOAD.test(between) && !AT_A_LOAD.test(between);
    // another figure stands between the name and this one: it is the energy's too only where the two are a list
    const own = follows && (!last || last.end <= name!.start ? !new RegExp(PER_WIDTH.source, "i").test(between!) : LISTED.test(text.slice(last.end, start)));
    if (own || NAMED_BEHIND.test(after)) { last = { start, end }; found.push(last); }
    else last = null;
  }
  return found;
}

/** Whether the figure at a place of a text is a fracture energy's. */
export const isEnergy = (spans: readonly EnergySpan[], at: number): boolean => spans.some((s) => at >= s.start && at < s.end);

/** The text with its fracture energies' figures left out, and their names kept. */
export const withoutEnergies = (text: string): string => energyFigures(text).reduceRight((out, { start, end }) => `${out.slice(0, start)}${out.slice(end)}`, text);
