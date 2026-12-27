/** The unit of a load on a repair is never dropped (ADR-0136 amendment 16): a load per width in a unit the engine has no name for is written in one
 * it has (`loadsSpelled`), and a number with any other unit is no load, so the page asks for one. Pure: it reads words. */
import { NUMBER_SOURCE, readNumber } from "./numbers";

/** A unit that is no load per unit width, right after a number: "2 kN", "50 kg", "120 newtons", "2 kN/ply", "3 poundals per foot". */
export const OTHER_UNIT = /^\s*-?(?:(?:(?:da|[kmµμ])?n(?:[·.*]?m{1,2})?|(?:kilo|mega|deca)?newtons?|k?lbf?s?|(?:kilo)?pounds?|poundals?|kips?|k|kgf?|kilos?|kilograms?|tons?|tonnes?|tf|g|grams?|dyn|dynes?|ozf?|ounces?|stones?|pa|kpa|bar)(?![\wµμ])|[a-zµμ·.*]+[²³\d]*\s*(?:\/|⁻|\^)|[a-z]+(?:[ -]force)?\s+per\b|(?:°|deg|degrees|[cf]\b))/;
/** A unit of a load per width with more behind it: a pressure or a stiffness, "kN/m2", "N/mm/mm"; "per ply" is a share (`shareAfter`). */
export const MORE_BEHIND = /^(?:\d|\s*[²³^/⁻])/;

const JOINING = "and|or(?!\\s+(?:so|more|less)\\s+(?:k?n|k?lbf?s?|kips?|kgf?|k|t|tons?|tonnes?)\\b)|but|with|without|then|than|at|for|please|pls|plz|thanks|thx|now|instead|to|from|under|as(?!\\s+(?:k?n|k?lbf?s?|kips?|kgf?|k|t|tons?|tonnes?)\\b)|is|are|was|were|be|has|where|when|while|which|that|if|so|because|before|after|until|vs|versus|only|again|still|also|too|ok|okay|yet|today|along|through|on|by hand|the|an|it|its|this|these|there|we|you|i|my|our|applied|acts?|acting|pulls?|pulling|goes|comes|stated|given|loads?|loading|tension|tensile|elastic|axial|axially|spanwise|remote|static|max|maximum|and/or|do|does|would|will|can|could|should|how|what|give|tell|show|solve|check|keep|make|set|add|use|change|compare|follow|carry|run|find|calculate|compute|work|let|go|any|no|all|once|here|see|ref|about|around|each|every|units?|longitudinal|one|other|same|did|am|right|correct|maybe|tomorrow|re-?run|re-?solve|redo|get|have|need|plot|preview|put|report|start|such|update|want|whatever|who|why|yes|explain|asap|cheers|mate|ta|ty|sir|thickness|temperature|adhesive|laminate|patch|modulus|width|bondline|overlap|damage|hole|skin|design|ultimate|limit|nominal|peak|uniaxial|biaxial|far|away|near|between|due|next|first|just|like|since|unless|except|into|onto|throughout|overall|everywhere|constant|uniform|rather|not|per|taken|given|[a-z]{2,}(?:ing|ly)|(?!hundred)[a-z]{3,}ed";
/** What may stand after a finished number: the end, a stop, or a joining word. Whatever else stands right after a load's number is a unit or a
 * multiplier nobody listed, "15 t", "800 #/in", "2 thousand lb/in", and is asked about. The same words are in the API's repair_load.py. */
const ENDS = new RegExp(String.raw`^(?:\s*$|\s*[.,;:?!)\]”’|…](?!\d)|\s+(?:[-–—&+→•=<>]|--|=>)\s(?!\s*(?:(?:da|[km])?n|k?lbf?s?|kips?|kgf?|k|t)\b(?!\s*(?:=|:|\d)))|\s*\(\s*(?:[\d~≈=]|[a-z]\w*\s*[=:])|(?:\s+|\s*\(\s*)(?:(?:${JOINING})(?![\w/·*^-])|(?:over|across|by)\b(?!\s+(?:an?\s+)?[\d.])|(?:in|of)\s+(?:loads?|loading|tension|compression|pull|shear|bending|the|this|that|its|my|our|both|one|order|which|case|line|place|steps?|total)\b))`);
/** A share of the load, "per ply", "for each bolt", "a ply", "of width per ply": the number before it is not the whole load. What a study runs over
 * ("each step length", "every time") and a source ("per the drawing") are none; a word on neither list is asked about. */
const STUDY = String.raw`(?:of\s+)?(?:(?:the|these|those|this|that|our|my|your|a)\s+)?(?:(?:(?:(?:step|ply|overlap|bond\s*line|adhesive|patch|hole|damage|load)\s+)?(?:lengths?|thickness(?:es)?|sizes?|values?|diameters?|cases?|angles?)|(?:(?:test|design|stress|project|material|customer|client)\s+)?(?:runs?|times?|one|stud(?:y|ies)|sweeps?|solves?|checks?|designs?|iterations?|mesh(?:es)?|variants?|options?|materials?|angles?|directions?|sections?|drawings?|spec(?:s|ification)?|reports?|standards?|plan|sheet|figure|table|notes?|manual|request|procedure|test|number|way|discussion|advice|email|astm|iso|din|sacma))\b|(?:unit\s+)?(?:of\s+)?width\b)`;
/** "150 N/mm, each ply": the words end there, or give only the ply's own thickness. "150 N/mm, each ply is 0.2 mm" starts the next item. */
const EACH_THING = String.raw`\s*[,|]\s*(?:(?:for|in|on)\s+)?(?:each|every)\s+(?:(?:ply|plies|layers?|laminas?|bolts?|fasteners?|rivets?|patch|steps?|ledges?)(?=\s*(?:$|[.;)?!](?!\d)|\|(?!\s*\d)))|(?:ply|layer|lamina)(?=\s+of\s+[\d.]))`;
const SHARE = new RegExp(String.raw`^(?:\s+(?:of\s+(?:(?:the|its|patch|panel|joint|laminate|repair)\s+)*(?:width|edge)|wide|of\s+run|run)\b)?(?:${EACH_THING}|\s*\(?\s*per\b(?!\s+${STUDY})|\s*[,|]\s*per\b(?!\s+${STUDY})(?=\s+[^\s,;:?!.)|=]+(?![^\s,;:?!.)|=])(?!\s*(?:=|:|\d)|\s+(?:of|is|are|has|have|with)\b))|(?:\s+|\s*\(\s*)(?:(?:for|in|on)\s+(?:each|every)\b|(?:each|every)\b(?!\s+[^\s,;:?!.)|=]+(?:\s+[^\s,;:?!.)|=]+)?\s*(?:=|:|\s(?:is(?!\s+it\b)|are|has|have)\b)))(?!\s+(?:${STUDY}|(?:side|end|edge|repair)\b))|\s*,\s*(?:for|in|on)\s+(?:each|every)\b(?!\s+(?:${STUDY}|(?:side|end|edge|repair)\b))(?=\s+[^\s,;:?!.)|=]+(?![^\s,;:?!.)|=])(?!\s*(?:=|:|\d)|\s+(?:of|is|are|has|have|with)\b))|\s*[,(]?\s+an?\s+(?:ply|plies|layers?|laminas?|bolts?|fasteners?|rivets?|patch|sides?|faces?|steps?|ledges?|rows?)\b(?!\s*(?:=|:|\d)|\s+(?:of|is|are|has|have|with)\b))(?:\s+[^\s,;:?!.)|]+)?`);
/** "the load per ply is 50 N/mm": the share is said before the number. */
const SHARED = /\bloads?\s+(?:per|(?:for|in|on)\s+(?:each|every))\s+(?:ply|plies|layers?|laminas?|bolts?|fasteners?|rivets?|patch|sides?|faces?|steps?|ledges?|rows?)\b[^\d.;]*$/;
/** After a comma only a unit is looked for: "15, tonnes". */
const AFTER_COMMA = /^\s*,\s*(?=t(?=\s*(?:[.,;)|?!]|$))|(?:mt|te|tonf|cwt|kp|psf|ksf|atm|(?:metric|short|long|us)\s+ton\w*|#\S*|thousand|hundred|million)(?![a-z])(?!\s*(?:=|:|\d)|\s+(?:is|are|of)\b))[^\s,;:?!]*(?:\s+ton\w*)?/, A_CELL = /^\s*\|\s*([^\s|\d.,;]{1,3})\s*(?:\|(?!\s*\d)|[.;](?!\d)|$)/;
/** "2, in kN", "2 measured in kN": a unit after "in" that is no load per width. */
const APART = /^\s*[,(]?\s*(?:(?:measured|given|stated|expressed|written|all|both)\s+)?in\s+/;
const A_COUNT = /^\s*-?\s*(?:steps?|stepped|ply|plies|layers?|ledges?|rows?|bolts?)\b/, A_NAME = /\b(?:steps?|ledges?|ply|plies|layers?|cases?|factors?(?: of safety)?|ratio)\s*(?:of|is|=)?\s*#?\s*$/;
/** More than the load stands there: "3 kN/cm x 25 mm", "2 kN/m**2", "150 N/mil". */
const MORE = /^(?:\s*(?:\*{1,2}|×|·)\s*(?:[\d.(]|(?:mm|cm|m|in|ft)\b)[^\s,;:?!]*|\s*(?:x|times|multiplied by)\s*[\d.]+|[a-zµμ]+)/;
/** Whether the words before a number say it is a share of the load, "the load per ply is". Lower case. */
export const sharedBefore = (before: string): boolean => SHARED.test(before);
/** What stands after a load per width and makes it another value than the load, " per ply", " x 25"; null where nothing does. Lower case. */
export const shareAfter = (rest: string): string | null => (SHARE.exec(rest) ?? MORE.exec(rest))?.[0] ?? null;
/** What stands right after a load's bare number, lower case, and is no end of it: a unit, a multiplier, a share. Null where the number is
 * finished there; undefined where it is no value at all, "2 steps", "step 2". */
export function unfinished(before: string, rest: string): string | null | undefined {
  if (A_COUNT.test(rest) || A_NAME.test(before)) return undefined;
  const share = SHARE.exec(rest)?.[0] ?? null, apart = APART.exec(rest)?.[0];
  if (share !== null) return share;
  if (SHARED.test(before)) return "";
  const beside = (AFTER_COMMA.exec(rest) ?? A_CELL.exec(rest))?.[0]; // "15, tonnes", a table's "15 | t"
  if (beside !== undefined) return beside.replace(/\s*\|?$/, "");
  if (/^\s*,/.test(rest) && OTHER_UNIT.test(rest.replace(/^\s*,/, "")) && !/^\s*,\s*(?:[a-z]+(?:[ -]force)?\s+per\b|[a-zµμ/·]+(?:\s*(?:=|:|\d)|\s+(?:is|are|of)\b)|[nkgcf]\s+[a-z(])/.test(rest)) return /^\s*,\s*[^\s,;:?!]*/.exec(rest)![0];
  if (apart !== undefined) { const unit = `0 ${rest.slice(apart.length)}`; if (OTHER_UNIT.test(unit.slice(1)) && !PER_WIDTH_AT.test(unit)) return apart + /^[^\s,;:?!]*/.exec(rest.slice(apart.length))![0]; if (PER_WIDTH_AT.test(unit)) return null; }
  return ENDS.test(rest) ? null : /^\s*(?:\([^)]*\)|[^\s,;:?!]*(?:\s+(?:tons?|tonnes?)\b)?)/.exec(rest)![0];
}

/** The unit in words of its own, "units: kN", "the unit of the load is kN/cm", and after it, "kN is the unit", ", N total". */
const UNIT_IS = /\b(?:load\s+(?:(?:is|being)\s+)?in\s+|(?:load\s+)?units?(?:\s+(?:of|for)\s+(?:the\s+)?(?:load|force))?\b\s*(?:[:=|]|[-–]>?|→|(?:is|are|in|of|being)\b)?\s*(?:total\s+)?)[(\['‘“"*]*/gi;
const IS_UNIT = /(?:^|(?<=[\s(]))([^\s,;|()]+(?:\s+per\s+[a-z]+)?)\s+(?:(?:is|are|as|being)\s+(?:(?:the|its|my|our)\s+)?(?:load\s+)?units?\b|units?\b|(?:is|are)\s+meant\b|(?:(?:in\s+)?total|altogether|overall|in\s+all|all\s+told)\b(?=\s*(?:$|[.,;)|?!])))/gi;
/** Words that name no quantity; the marks a clause ends at; another unit behind a force, which names a system of units ("N, MPa, mm"); a share
 * ("N/ply"); a unit or a count a number has of its own; "table 3" and "step 12". */
const ONLY = /^(?:[\s.,;:|()\[\]>→–-]|(?:and|with|in|the|its|where|all|measured|given|stated|expressed|are|is|my|our|it|load|force)\b)*$/i, MARK = /[.,](?!\d)|[;:|()]/g;
const LISTED = /^\s*(?:[,;\/&|·.-]|and\b)?\s*(?:and\s+)?(?:mm|cm|m|in(?!\s+(?:all|total))|inch(?:es)?|ft|feet|(?:milli|centi)?met(?:re|er)s?|s|ms|sec(?:onds?)?|[kmg]?pa|(?:mega|giga|kilo)?pascals?|[km]?si|psi|kg|g|tonnes?|t|[km]?n|newtons?)(?![\w\/²³^]|\s*(?:=|:|\d))/i;
const FOR_A_PART = /^\s*(?:\/\s*(?:mm|cm|m|in)\s*)?(?:\/|per\b|for\s+each\b)\s*(?:ply|plies|layer|lamina|bolt|fastener|rivet|side|face|step|ledge|row)\b/i;
const HAS_UNIT = /^\s*-?\s*(?:(?:mm|cm|m|in|inch(?:es)?|ft|mils?|µm|um|s|kg|°\s*[cf]?|c|f|k|deg\w*|[kmg]?pa|[km]?si|psi|[km]?n|lbf?|kips?|steps?|stepped|ply|plies|layers?|ledges?|rows?|bolts?)(?![a-z])|[%"°])/i;
const A_PLACE = /\b(?:steps?|ledges?|ply|plies|layers?|cases?|fig(?:ure)?|tables?|problem|example|part|rows?|no|number|ref(?:erence)?|page|sheet|section|run)\.?\s*#?\s*$/i;
const FORCE_ALONE = /^(?:(?:da|[kmµμ])?n(?:ewtons?)?|(?:kilo|mega|deca)newtons?|k?lbf?s?|(?:kilo)?pounds?|poundals?|kips?|k|kgf?|kilos?|kilograms?|tons?|tonnes?|tf|grams?|dyn|dynes?|ozf?|ounces?|stones?)(?![\wµμ²³^])/i;
/** The unit a message gives its load in words of its own, where the load's number ends at `end`: `said` as written, and `sure` where it is a load per
 * width that is surely the load's. Null where it names none, a system of units, or another quantity's. The same rule is `_apart` in the API's repair_load.py. */
export function unitApart(message: string, end: number): { said: string; sure: boolean } | null {
  const perWidth = (words: string): string | null => { const found = PER_WIDTH_AT.exec(`0 ${words}`)?.[0]; return found ? found.slice(2).trim() : null; };
  const list = new RegExp(String.raw`^(?:\s*(?:,\s*(?:and|or)?|to|and|or|through|-)\s*${NUMBER_SOURCE})+`, "i").exec(message.slice(end))?.[0].length ?? 0;
  const places = [...[...message.matchAll(UNIT_IS)].map((m) => ({ m, at: m.index + m[0].length, after: true })), ...[...message.matchAll(IS_UNIT)].map((m) => ({ m, at: m.index, after: false }))];
  for (const { m, at, after } of places) {
    const rest = message.slice(at), line = perWidth(rest), force = line ? null : FORCE_ALONE.exec(rest)?.[0];
    if (!line && !force) continue;
    if (!after && /^n\s+(?:in\s|total|overall|altogether|all\s)/.test(rest)) continue; // "n total" is a count
    if (!after && /\d\s*-?\s*$/.test(message.slice(0, at))) continue; // "2 kg in total"
    if (force) {
      const more = rest.slice(force.length), large = /^(?:kn|kilonewtons?|kips?)$/i.test(force); // "kN, mm" is no N/mm
      if (!FOR_A_PART.test(more) && (/^\s*(?:[=:/^²³]|\d)/.test(more) || (!large && (LISTED.test(more) || /^\s*[,(]\s*(?:per|(?:for\s+)?(?:each|every))\s+(?:mm|millimet)/i.test(more))))) continue;
    }
    const share = line ? shareAfter(rest.slice(line.length).toLowerCase()) : FOR_A_PART.exec(rest.slice(force!.length))?.[0] ?? null;
    const said = (line ?? force!) + (share ?? ""), found = { said, sure: line !== null && share === null };
    const since = end <= m.index ? end + (end + list <= m.index ? list : 0) : 0, between = message.slice(since, m.index);
    if (since && ONLY.test(between)) return found;
    if (!ONLY.test(between.slice(Math.max(0, ...[...between.matchAll(MARK)].map((x) => x.index + 1))))) continue; // "toughness units: lbf/in"
    if (/\bload\b/i.test(m[0])) return found;
    const numbers = [...message.matchAll(new RegExp(String.raw`(?<![\w.])${NUMBER_SOURCE}`, "gi"))].filter((n) => n.index >= since && n.index < m.index);
    if (numbers.some((n) => !HAS_UNIT.test(message.slice(n.index + n[0].trimEnd().length)) && !A_PLACE.test(message.slice(0, n.index)))) continue; // "peel strength 4, unit: N/cm"
    return { said, sure: false };
  }
  return null;
}

type Side = "N" | "lb";
/** The forces and the widths a load per width is written in, each in N or lb and in mm or in: exact, by definition. */
const FORCES: [RegExp, number, Side][] = [[/^(?:n|newtons?)$/i, 1, "N"], [/^(?:kn|kilonewtons?)$/i, 1e3, "N"], [/^(?:MN|[Mm]eganewtons?)$/, 1e6, "N"], [/^(?:dan|decanewtons?)$/i, 10, "N"], [/^kgf$/i, 9.80665, "N"],
  [/^(?:lbf?s?|pounds?)$/i, 1, "lb"], [/^(?:kips?|klbf?s?|kilopounds?)$/i, 1e3, "lb"]];
const WIDTHS: [RegExp, number, Side][] = [[/^(?:mm|millimet(?:re|er)s?)$/i, 1, "N"], [/^(?:cm|centimet(?:re|er)s?)$/i, 10, "N"], [/^(?:m|met(?:re|er)s?)$/i, 1e3, "N"], [/^in(?:ch(?:es)?)?$/i, 1, "lb"], [/^(?:ft|foot|feet)$/i, 12, "lb"]];
const NEWTONS = 4.4482216152605, MILLIMETRES = 25.4; // a pound force and an inch
const NAMED_LOADS: Record<string, string> = { ppi: "lb/in", plf: "lb/ft", klf: "kip/ft" };
const FORCE = String.raw`(?:da|[kM])?n(?:ewtons?)?|kilonewtons?|meganewtons?|decanewtons?|k?lbf?s?|(?:kilo)?pounds?|kips?|kgf`, WIDTH = String.raw`mm|millimet(?:re|er)s?|cm|centimet(?:re|er)s?|met(?:re|er)s?|m|in(?:ch(?:es)?)?|ft|foot|feet`;
const PER_WIDTH = new RegExp(String.raw`(?<![\w./])(${NUMBER_SOURCE})\s*-?\s*(?:(${FORCE})(?:[ -]force)?(?:\s*\/\s*|\s+(?:per|a|an|each|every|for\s+(?:each|every))\s+(?:(?:one|each|every|linear|running)\s+)?)(${WIDTH})|(${FORCE})[\s·.*]*(${WIDTH})\s*(?:\^?\s*[-−–]1|⁻¹)|(ppi|plf|klf))(?![\w²³^/⁻µμ])(?!\s*[·*]\s*[a-z])`, "gi");

const PER_WIDTH_AT = new RegExp(`^(?:${PER_WIDTH.source})`, "i");
/** "2, in kN/cm", "200 measured in N/mm": the unit after "in" is the number's. */
const AFTER_IN = new RegExp(String.raw`(?<![\w./])(${NUMBER_SOURCE})\s*,?\s+(?:(?:measured|given|stated|expressed|written)\s+)?in\s+(?=(?:(?:${FORCE})(?:[ -]force)?(?:\s*\/\s*|\s+per\s+)(?:${WIDTH})|ppi|plf|klf)(?![\w²³^/⁻]))`, "gi");

const forceOf = (word: string) => FORCES.find(([name]) => name.test(word)), widthOf = (word: string) => WIDTHS.find(([name]) => name.test(word));

/** A unit written in brackets after its number, "2 (kN/cm)", or before it, "the load in kN/cm to 2", "load (kN) = 2". */
const IN_BRACKETS = new RegExp(String.raw`(?<![\w./])(${NUMBER_SOURCE})\s*[([]\s*((?:${FORCE}|k|kg|ppi|pli|plf|klf)(?![a-z])[^)\]\d]*[²³\d]?)\s*[)\]]`, "gi");
const BEFORE = new RegExp(String.raw`\b(load(?:s|ing)?)\s*,?\s*(?:in\s+|[([]\s*)((?:${FORCE}|k|kg|ppi|pli|plf|klf)(?![a-z])(?:\s*\/\s*[a-z]+[²³\d]?|\s+(?:per|for\s+each|for\s+every)\s+[a-z]+)?)\s*[)\]]?\s*,?(\s*(?:to|=|:|of|is|at|as)?\s*)(${NUMBER_SOURCE})(?![\w.]|\s*(?:${FORCE}|k|kg|mm|cm|m|in)(?![a-z]))`, "gi");
/** "150, units: kN/cm": a load per width named right after the only number of a message, and with no other quantity, stands with it. */
const NAMED_AFTER = new RegExp(String.raw`(?<![\w./])(${NUMBER_SOURCE})\s*[,;.(|]?\s*(?:(?:with|in|the)\s+)?(?:load\s+)?units?(?:\s+of\s+(?:the\s+)?load)?\s*(?:[:=]|(?:is|are|in|of)\b)?\s*(?=(?:(?:${FORCE})(?:[ -]force)?(?:\s*\/\s*|\s+per\s+)(?:${WIDTH})|ppi|pli|plf|klf)(?![\w²³^/⁻]))`, "gi");
const onlyLoad = (message: string): boolean => (message.match(/\d[\d.,]*/g) ?? []).length === 1 && !/\b(?:tough\w*|strength|stiff\w*|energy|modul\w*|weight|preload)\b/i.test(message);
const besideNumber = (message: string): string => (onlyLoad(message) ? message.replace(NAMED_AFTER, "$1 ") : message).replace(AFTER_IN, "$1 ").replace(IN_BRACKETS, "$1 $2").replace(BEFORE, "$1 $3$4 $2");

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
