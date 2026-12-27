/** What makes a number of a message a load (ADR-0136 amendment 14): a load's unit, or the word load beside it, and never in a sentence that
 * speaks of a factor unless its unit says so. Any other bare number is asked about: "use 1.5 each for heat and for the fitting as a factor of
 * safety" sets no load of 1.5. A load per width in a unit the engine has no name for is written in one it has (`loadsSpelled`), and any other unit
 * is never dropped. Pure: it reads words. */
import { NUMBER_SOURCE, readNumber } from "./numbers";

/** A sentence that speaks of a factor or a margin, by whatever name: a number in it with no unit is no load and no size. */
export const SPEAKS_OF_FACTOR = /\bfactor(?:s|ed|ing)?\b|\bsafety\b|\bmargins?\b|\bknock-?downs?\b|\breserves?\b|\ballowances?\b|\bin hand\b|\bf\.?\s?o\.?\s?s\b|\b[fs]\.?\s?[fs]\b/i;

const LOAD_WORD = String.raw`(?:loads?|loading|pull|tension)`;
const BEFORE = new RegExp(String.raw`\b${LOAD_WORD}(?:'s)?(?:\s+(?:per|unit|width|on|in|across|along|the|this|that|its|it|our|my|a|an|plate|panel|repair|laminate|patch|part|slice|is|was|be|should|must|would|will|were|to|at|of|now|up|down|back|about|around|only|just|equals?|value|stated|applied|instead|as))*\s*[=:]?\s*$`);
const AFTER = new RegExp(String.raw`^\s*(?:(?:as|for|is|of)\s+)?(?:(?:the|a|its|my|our|this)\s+)?(?:(?:applied|stated|new)\s+)?${LOAD_WORD}\b`);
/** A unit that is no load per unit width: the number before it is no bare one ("2 kN", "50 kg", "120 newtons", "2 kN/ply"). */
export const OTHER_UNIT = /^\s*-?(?:(?:(?:da|[kmµμ])?n(?:[·.*]?m{1,2})?|(?:kilo|mega|deca)?newtons?|lbf?s?|pounds?|kips?|k|kgf?|kilos?|kilograms?|tons?|tonnes?|tf|g|grams?|dyn|dynes?|ozf?|ounces?|pa|kpa|bar)(?![\wµμ])|[a-zµμ·.*]+[²³\d]*\s*(?:\/|⁻|\^)|(?:°|deg|degrees|[cf]\b))/;

/** Whether the bare number standing from `at` to `end` in a sentence is said to be a load, by the word beside it. */
export const saidAsLoad = (sentence: string, at: number, end: number): boolean =>
  !SPEAKS_OF_FACTOR.test(sentence) && !OTHER_UNIT.test(sentence.slice(end)) && (BEFORE.test(sentence.slice(0, at)) || AFTER.test(sentence.slice(end)));

/** The forces and the widths a load per width is written in, each in N or lb and in mm or in: exact, by definition. */
const FORCES: [RegExp, number, "N" | "lb"][] = [[/^(?:n|newtons?)$/i, 1, "N"], [/^(?:kn|kilonewtons?)$/i, 1e3, "N"], [/^(?:MN|[Mm]eganewtons?)$/, 1e6, "N"], [/^(?:dan|decanewtons?)$/i, 10, "N"], [/^kgf$/i, 9.80665, "N"],
  [/^(?:lbf?s?|pounds?)$/i, 1, "lb"], [/^kips?$/i, 1e3, "lb"]];
const WIDTHS: [RegExp, number, "N" | "lb"][] = [[/^(?:mm|millimet(?:re|er)s?)$/i, 1, "N"], [/^(?:cm|centimet(?:re|er)s?)$/i, 10, "N"], [/^(?:m|met(?:re|er)s?)$/i, 1e3, "N"], [/^in(?:ch(?:es)?)?$/i, 1, "lb"], [/^(?:ft|foot|feet)$/i, 12, "lb"]];
const NAMED_LOADS: Record<string, string> = { ppi: "lb/in", plf: "lb/ft", klf: "kip/ft" };
const FORCE = String.raw`(?:da|[kM])?n(?:ewtons?)?|kilonewtons?|meganewtons?|decanewtons?|lbf?s?|pounds?|kips?|kgf`, WIDTH = String.raw`mm|millimet(?:re|er)s?|cm|centimet(?:re|er)s?|met(?:re|er)s?|m|in(?:ch(?:es)?)?|ft|foot|feet`;
const PER_WIDTH = new RegExp(String.raw`(?<![\w./-])(${NUMBER_SOURCE})\s*-?\s*(?:(${FORCE})(?:[ -]force)?(?:\s*\/\s*|\s+(?:per|a|an|each|every|for\s+(?:each|every))\s+(?:(?:one|each|every|linear|running)\s+)?)(${WIDTH})|(${FORCE})[\s·.*]*(${WIDTH})\s*(?:\^?\s*[-−–]1|⁻¹)|(ppi|plf|klf))(?![\w²³^/⁻µμ])(?!\s*[·*]\s*[a-z])`, "gi");
/** The message with each load per width in a unit the engine has: "2 kN per metre" as "2 kN/m", "20 N/cm" as "2 N/mm". The number is the
 * person's wherever the unit only needs its engine's name. */
export function loadsSpelled(message: string): string {
  return message.replace(PER_WIDTH, (all: string, number: string, slashForce?: string, slashWidth?: string, powerForce?: string, powerWidth?: string, named?: string) => {
    const [f, w] = named ? NAMED_LOADS[named.toLowerCase()].split("/") : [slashForce ?? powerForce!, slashWidth ?? powerWidth!];
    const force = FORCES.find(([word]) => word.test(f)), width = WIDTHS.find(([word]) => word.test(w)), value = readNumber(number);
    if (!force || !width || !Number.isFinite(value)) return all;
    const [, size, system] = force, [, long, across] = width, own = system === "N" ? { 1: "N/mm", 1e-3: "N/m", 1e3: "kN/mm" }[size / long] : { 1: "lb/in", 1e3: "kip/in" }[size / long];
    if (system === across && own) return `${number} ${size === 1e3 && long === 1e3 ? "kN/m" : own}`;
    const perMm = system === across ? size / long : system === "N" ? size / (long * 25.4) : size * 25.4 / long; // N across inches, or lb across millimetres
    return `${Number((value * perMm).toPrecision(12))} ${system === "N" ? "N/mm" : "lb/in"}`;
  });
}
/** A unit of a load per width with more behind it: a pressure or a stiffness, "kN/m2", "N/mm/mm". */
export const MORE_BEHIND = /^\s*(?:[²³\d^/⁻]|per\b)/;
/** A question or a sweep whose one bare number is the load it is judged at, "is it still elastic at 200?", and nothing of another kind after it. */
export const ELASTIC_AT = new RegExp(String.raw`\belastic\b(?:\s+(?:limit|even|in|shear|and|safe))*\s+at\s+${NUMBER_SOURCE}\s*(?=$|[?!,;]|\.(?!\d)|(?:now|then|please|too|instead)\b)`, "i");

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

const A_FORCE = /\d\s*-?(?:(?:da|[kM])?n|(?:kilo|mega|deca)?newtons?|lbf?s?|pounds?|kips?|kgf)$/i;
/** What the page says of a number it reads as no load. */
export const notALoad = (said: string): string => A_FORCE.test(said)
  ? `“${said}” is a whole force, and the load here is a force for each unit of width. Divide it by the width it acts across and write it with its unit, “100 N/mm”.`
  : `“${said}” is not read as a load. Write a load with its unit, “100 N/mm”, or with the word load, “a load of 100”. Write a factor as “a factor of safety of 2”.`;

/** A bare number put on something, "allow 1.5 for heat", "take 1.5 on wear": a factor said without its name, or a value of nothing the page
 * holds. A question beside it is not answered as though it were not there. */
export const PUT_ON = /\b(?:use|using|take|allow|put|apply|hold|keep|assume|with|add|include)\s+(\d+(?:\.\d+)?)\s+(?:each\s+|more\s+|extra\s+)?(?:on|for)\s+(?!(?:each|every|all|the)?\s*(?:steps?|ledges?|overlaps?|loads?|bond ?lines?|damage|hole|diameter)\b)/;
/** Whether a person's message speaks of a factor, by its name or as a bare number put on something: after it a bare number may be one too. */
export const mayStateFactor = (message: string): boolean => SPEAKS_OF_FACTOR.test(message) || PUT_ON.test(message.toLowerCase());
