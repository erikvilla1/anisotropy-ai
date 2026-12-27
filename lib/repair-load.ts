/** The unit of a load on a repair is never dropped (ADR-0136 amendment 16): a load per width in a unit the engine has no name for is written in one
 * it has (`loadsSpelled`), and a number with any other unit is no load, so the page asks for one. Pure: it reads words. */
import { NUMBER_SOURCE, readNumber } from "./numbers";

/** A unit that is no load per unit width, right after a number: "2 kN", "50 kg", "120 newtons", "2 kN/ply", "3 poundals per foot". */
export const OTHER_UNIT = /^\s*-?(?:(?:(?:da|[kmµμ])?n(?:[·.*]?m{1,2})?|(?:kilo|mega|deca)?newtons?|k?lbf?s?|(?:kilo)?pounds?|poundals?|kips?|k|kgf?|kilos?|kilograms?|tons?|tonnes?|tf|g|grams?|dyn|dynes?|ozf?|ounces?|stones?|pa|kpa|bar)(?![\wµμ])|[a-zµμ·.*]+[²³\d]*\s*(?:\/|⁻|\^)|[a-z]+(?:[ -]force)?\s+per\b|(?:°|deg|degrees|[cf]\b))/;
/** A unit of a load per width with more behind it: a pressure or a stiffness, "kN/m2", "N/mm/mm". */
export const MORE_BEHIND = /^(?:\d|\s*[²³^/⁻]|\s+per\b)/;

type Side = "N" | "lb";
/** The forces and the widths a load per width is written in, each in N or lb and in mm or in: exact, by definition. */
const FORCES: [RegExp, number, Side][] = [[/^(?:n|newtons?)$/i, 1, "N"], [/^(?:kn|kilonewtons?)$/i, 1e3, "N"], [/^(?:MN|[Mm]eganewtons?)$/, 1e6, "N"], [/^(?:dan|decanewtons?)$/i, 10, "N"], [/^kgf$/i, 9.80665, "N"],
  [/^(?:lbf?s?|pounds?)$/i, 1, "lb"], [/^(?:kips?|klbf?s?|kilopounds?)$/i, 1e3, "lb"]];
const WIDTHS: [RegExp, number, Side][] = [[/^(?:mm|millimet(?:re|er)s?)$/i, 1, "N"], [/^(?:cm|centimet(?:re|er)s?)$/i, 10, "N"], [/^(?:m|met(?:re|er)s?)$/i, 1e3, "N"], [/^in(?:ch(?:es)?)?$/i, 1, "lb"], [/^(?:ft|foot|feet)$/i, 12, "lb"]];
const NEWTONS = 4.4482216152605, MILLIMETRES = 25.4; // a pound force and an inch
const NAMED_LOADS: Record<string, string> = { ppi: "lb/in", plf: "lb/ft", klf: "kip/ft" };
const FORCE = String.raw`(?:da|[kM])?n(?:ewtons?)?|kilonewtons?|meganewtons?|decanewtons?|k?lbf?s?|(?:kilo)?pounds?|kips?|kgf`, WIDTH = String.raw`mm|millimet(?:re|er)s?|cm|centimet(?:re|er)s?|met(?:re|er)s?|m|in(?:ch(?:es)?)?|ft|foot|feet`;
const PER_WIDTH = new RegExp(String.raw`(?<![\w./])(${NUMBER_SOURCE})\s*-?\s*(?:(${FORCE})(?:[ -]force)?(?:\s*\/\s*|\s+(?:per|a|an|each|every|for\s+(?:each|every))\s+(?:(?:one|each|every|linear|running)\s+)?)(${WIDTH})|(${FORCE})[\s·.*]*(${WIDTH})\s*(?:\^?\s*[-−–]1|⁻¹)|(ppi|plf|klf))(?![\w²³^/⁻µμ])(?!\s*[·*]\s*[a-z])`, "gi");

const forceOf = (word: string) => FORCES.find(([name]) => name.test(word)), widthOf = (word: string) => WIDTHS.find(([name]) => name.test(word));

/** A unit written in brackets after its number, "2 (kN/cm)", or before it, "the load in kN/cm to 2", "load (kN) = 2". */
const IN_BRACKETS = new RegExp(String.raw`(?<![\w./])(${NUMBER_SOURCE})\s*[([]\s*((?:${FORCE}|k|kg|ppi|pli|plf|klf)(?![a-z])[^)\]\d]*[²³\d]?)\s*[)\]]`, "gi");
const BEFORE = new RegExp(String.raw`\b(load(?:s|ing)?)\s*,?\s*(?:in\s+|[([]\s*)((?:${FORCE}|k|kg|ppi|pli|plf|klf)(?![a-z])(?:\s*\/\s*[a-z]+[²³\d]?|\s+(?:per|for\s+each|for\s+every)\s+[a-z]+)?)\s*[)\]]?\s*,?(\s*(?:to|=|:|of|is|at|as)?\s*)(${NUMBER_SOURCE})(?![\w.]|\s*(?:${FORCE}|k|kg|mm|cm|m|in)(?![a-z]))`, "gi");
const besideNumber = (message: string): string => message.replace(IN_BRACKETS, "$1 $2").replace(BEFORE, "$1 $3$4 $2");

/** The message with each load per width in a unit the engine has: "2 kN per metre" as "2 kN/m", "20 N/cm" as "2 N/mm". The number is the
 * person's wherever the unit only needs its engine's name. */
export function loadsSpelled(message: string): string {
  return besideNumber(message).replace(PER_WIDTH, (all: string, number: string, slashForce?: string, slashWidth?: string, powerForce?: string, powerWidth?: string, named?: string) => {
    const [f, w] = named ? NAMED_LOADS[named.toLowerCase()].split("/") : [slashForce ?? powerForce!, slashWidth ?? powerWidth!];
    const force = forceOf(f), width = widthOf(w), value = readNumber(number);
    if (!force || !width || !Number.isFinite(value)) return all;
    const [, size, system] = force, [, long, across] = width, own = system === "N" ? { 1: "N/mm", 1e-3: "N/m", 1e3: "kN/mm" }[size / long] : { 1: "lb/in", 1e3: "kip/in" }[size / long];
    if (system === across && own) return `${number} ${size === 1e3 && long === 1e3 ? "kN/m" : own}`;
    const per = system === across ? size / long : system === "N" ? size / (long * MILLIMETRES) : (size * MILLIMETRES) / long; // N across inches, or lb across millimetres
    return `${Number((value * per).toPrecision(12))} ${system === "N" ? "N/mm" : "lb/in"}`;
  });
}

/** A load per width as a load in another unit of one, "2 kN/m" in N/mm; null where either is no load per width ("2 kN"). */
export function loadIn(value: number, unit: string, to: string): number | null {
  const size = (written: string): number | null => {
    const [f, w, more] = written.split("/"), force = forceOf(f), width = w === undefined || more !== undefined ? undefined : widthOf(w);
    return force && width ? (force[1] * (force[2] === "lb" ? NEWTONS : 1)) / (width[1] * (width[2] === "lb" ? MILLIMETRES : 1)) : null;
  };
  const from = size(unit), into = size(to);
  return unit === to ? value : from === null || into === null ? null : Number(((value * from) / into).toPrecision(12));
}

const A_FORCE = /\d\s*-?(?:(?:da|[kM])?n|(?:kilo|mega|deca)?newtons?|k?lbf?s?|(?:kilo)?pounds?|kips?|kgf)$/i;
/** What the page says of a number whose unit is no load per width. */
export const notALoad = (said: string): string => A_FORCE.test(said)
  ? `“${said}” is a whole force, and the load here is a force for each unit of width. Divide it by the width it acts across and write it with its unit, “100 N/mm”.`
  : `“${said}” is not read as a load. Write a load with its unit, “100 N/mm”.`;
