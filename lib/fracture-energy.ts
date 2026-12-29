/** A fracture energy is written in the unit of a load per width: 0.3 N/mm is 0.3 kJ/m² of a crack and also 0.3 N on each millimetre of a strip.
 * What it is of is in the words round it. A figure these words give to an energy is never read as a load, on any page (ADR-0136 amendment 18):
 * "set the peel fracture energy to 0.3 N/mm", "with GIc = 0.3 N/mm", "a toughness of 0.3 N/mm". The forms that give one are listed; beside any
 * other word the figure stays a load, "with the high toughness film, 300 N/mm", for a load left out in silence may hide a No. Pure, so `tests/fracture-energy.test.ts` holds it. */
import { NUMBER_SOURCE } from "./numbers";

/** The names of a fracture energy, and of the other values of a bond written per width. "The peel" alone names a stress as well as one. */
const NAME = String.raw`(?:mode\s+(?:i{1,3}|1|2|3|one|two|three)\s+(?:values?|figures?|numbers?|results?)|s?err|fracture\s+resistances?|energ(?:y|ies)(?:[\s-]+release(?:[\s-]+rates?)?)?|toughness(?:es)?|release\s+rates?|[gj][\s_]?\{?(?:i{1,3}|1|2|3)?\s?c\}?|g_?i{1,3}|g_f|peel\s+(?:strengths?|resistances?))`;
/** "GF" is glass fibre; only "Gf" as it is written in a book, or "G_f", is an energy. */
const GF = /(?<![A-Za-z\d])Gf(?![A-Za-z\d])/g;
const NAMES = new RegExp(String.raw`(?<![a-z\d])${NAME}(?![a-z\d])`, "gi");
/** A figure per width, as any page writes one. */
const PER_WIDTH = new RegExp(String.raw`(?<![\w.,/^#])${NUMBER_SOURCE}\s*(?:k|m)?(?:n|newtons?|lbs?|lbf|pounds?|kips?)\s*(?:/|per\b)\s*(?:mm|millimet(?:er|re)s?|m|met(?:er|re)s?|in(?:ch(?:es)?)?|cm)\b(?!\s*(?:²|\^?2))`, "gi");
/** Words between the name and the figure that give the figure to something else: the load, or what the repair does under it. */
const TO_THE_LOAD = /\b(?:loads?|loaded|loading|pull(?:s|ed|ing)?|push(?:es|ed|ing)?|tension|compression|carr(?:y|ies)|holds?|takes?|withstands?|survives?|bears?|elastic|yields?|fails?|breaks?|cracks?|lets?\s+go|under|safe|ok(?:ay)?|strong|sees?|feels?|gets?|appl(?:y|ied)|must)\b|[?;]|[.!](?=\s)/i;
/** "At" gives a figure to the load where it does not follow the name itself: "toughness at 0.3 N/mm", but "with that toughness, is it fine at 200 N/mm". */
const AT_A_LOAD = /\S.*\bat\s*$/i;
const MODE = String.raw`(?:(?:in|for)\s+(?:the\s+)?)?(?:peel|shear|opening|sliding|tearing|mode\s+(?:i{1,3}|1|2|3|one|two|three))`;
const HEDGE = String.raw`(?:(?:about|around|roughly|approximately|only|just|now|nearly|almost|some|say)\s+)*`;
/** What gives the figure to the name before it, and nothing else may stand there: "GIc 0.3 N/mm", "toughness in shear is about 1.2 N/mm", "the
 * fracture energy of the film went from 0.3 to 0.2 N/mm". */
const GIVEN = new RegExp(String.raw`^\s*\)?\s*(?:\(?G(?:_?i{1,3})?c?\)?\s*)?(?:\(?${MODE}\)?\s*|(?:of|for)\s+(?:the|our|this|its|that)\s+(?:\w+\s+)?(?:adhesive|glue|bond(?:\s*line)?|film|resin|epoxy|paste|interface|laminate|plies)\s*)*`
  + String.raw`(?:(?:values?\s+)?(?:(?:is|are|was|were|be|being|of|=|:|≈|~|equals?|equal\s+to|to|from|by|becomes?|(?:went|goes|going|drop(?:s|ped)?|f[ae]ll(?:s|en)?|ros?e?s?|change[sd]?|reduced|raised|lowered|increased|set|taken|given|measured|came\s+out|comes?\s+out)\s+(?:from|to|as|at|by|down\s+to|up\s+to)|(?:is|are|was|were)\s+(?:set|taken|given|measured|reduced|raised|lowered|changed)\s+(?:to|as|at|from))\s*)?)`
  + String.raw`${HEDGE}(?:${NUMBER_SOURCE}\s*(?:and|or|to|-|–)\s*)*$`, "i");
/** One figure put in the place of another: "from 0.3 N/mm to 0.5 N/mm", "0.3 N/mm, not 0.5 N/mm". */
const REPLACED = /^\s*,?\s*(?:to|down\s+to|up\s+to|or|not|instead\s+of|rather\s+than)\s+$/i;
/** The next of a list, which needs the mode it is of, or a name of more than one: "0.3 N/mm in peel and 1.2 N/mm in shear", "GIc and GIIc are 0.3 N/mm and 1.2 N/mm". */
const NEXT = new RegExp(String.raw`^\s*\(?(${MODE})?\)?\s*(?:,|;|&|and|,\s*and|or|then)\s*(${MODE}\s*(?:is|=|:|to|of)?)?\s*$`, "i");
const MODE_BEHIND = new RegExp(String.raw`^\s*\(?${MODE}\b`, "i");
/** The name behind its figure: "0.3 N/mm of toughness", "a 0.3 N/mm peel fracture energy"; not "a 300 N/mm toughness panel". */
const NAMED_BEHIND = new RegExp(String.raw`^\s*\(?(?:of\s+|as\s+(?:the\s+|its\s+)?)?(?:(?:the|its|adhesive|bond|glue|critical|strain|total|cohesive|interlaminar|delamination|mode\s+\w+|peel|shear|opening|sliding|fracture)(?:['’]s)?\s+)*${NAME}(?=\s*(?:$|[?!.,;:)])|\s+(?:in|for|of|and|or|is|does|do|will|would|with|it|the|at|to|on|instead|now)\b)`, "i");
/** A mode is a crack's: "0.4 N/mm in mode I" is its energy, whatever it is called. "In shear" may be a load's. */
const OF_A_MODE = /^\s*\(?(?:(?:(?:in|for)\s+)?mode\s+(?:i{1,3}|1|2|3|one|two|three)\b|for\s+(?:the\s+|a\s+)?crack\w*)/i;
const MODE_BEFORE = /\bmode\s+(?:i{1,3}|1|2|3|one|two|three)\s*(?:(?:is|was)\s+)?(?:(?:at|of|about)\s+|[=:]\s*)?$/i;
const LOAD_BEHIND = /^\s*(?:of\s+)?(?:(?:the|applied|design|limit|ultimate|steady)\s+)*(?:loads?|pull|push|tension|compression)\b/i;

export type EnergySpan = { start: number; end: number };
const namesIn = (text: string): EnergySpan[] => [...text.matchAll(NAMES), ...text.matchAll(GF)].map((m) => ({ start: m.index, end: m.index + m[0].length })).sort((a, b) => a.start - b.start);

/** The figures per width of a text that its words give to a fracture energy, in the order written. */
export function energyFigures(text: string): EnergySpan[] {
  const names = namesIn(text), found: EnergySpan[] = [];
  let last: EnergySpan | null = null, several = false;
  for (const m of text.matchAll(PER_WIDTH)) {
    const start = m.index, end = start + m[0].length, after = text.slice(end, end + 200);
    if (LOAD_BEHIND.test(after)) { last = null; continue; }
    const at = names.findLastIndex((n) => n.end <= start), name = names[at], between = name && text.slice(name.end, start);
    let own = between !== undefined && between.length <= 120 && GIVEN.test(between);
    if (own) several = /s$/i.test(text.slice(name.start, name.end)) || (at > 0 && /^\s*(?:,|and|&|\/)\s*$/i.test(text.slice(names[at - 1].end, name.start)));
    else if (last && start - last.end <= 60) {
      const gap = text.slice(last.end, start), next = NEXT.exec(gap);
      own = REPLACED.test(gap) || (next !== null && (several || next[2] !== undefined || (next[1] !== undefined && MODE_BEHIND.test(after))));
    }
    if (own || NAMED_BEHIND.test(after) || OF_A_MODE.test(after) || MODE_BEFORE.test(text.slice(Math.max(0, start - 40), start))) { last = { start, end }; found.push(last); }
    else last = null;
  }
  return found;
}

/** Whether a figure per width stands behind an energy's name with no word of the load between, and is not plainly given to it: "a high toughness
 * film, 0.3 N/mm". It is read as a load, and gives no Yes where it would ask less of the part than its own load does. */
export function mayBeEnergy(text: string): string | null {
  const names = namesIn(text), spans = energyFigures(text);
  for (const m of text.matchAll(PER_WIDTH)) {
    const name = names.findLast((n) => n.end <= m.index), between = name && text.slice(name.end, m.index);
    if (!isEnergy(spans, m.index) && ((between !== undefined && !TO_THE_LOAD.test(between) && !AT_A_LOAD.test(between)) || new RegExp(String.raw`^\s*(?:[a-z]+\s+){0,3}${NAME}(?![a-z])`, "i").test(text.slice(m.index + m[0].length, m.index + m[0].length + 80)))) return m[0];
  }
  return null;
}

/** Whether the figure at a place of a text is a fracture energy's. */
export const isEnergy = (spans: readonly EnergySpan[], at: number): boolean => spans.some((s) => at >= s.start && at < s.end);

/** The text with its fracture energies' figures left out, and their names kept. */
export const withoutEnergies = (text: string): string => energyFigures(text).reduceRight((out, { start, end }) => `${out.slice(0, start)}${out.slice(end)}`, text);
