/** The level a question of a verdict names: "does it hold at 50 kN?", "at twice the load?", "with a safety factor of 1.5?", "at limit
 * load?". A result is solved at one load, and its Yes or No is that load's; a question that names another level is answered at that
 * level or gets no Yes and no No. The page compares what the result already holds and computes no result. */
import { factorPhrases, readable, SHORT_RUN, SAFETY_NAME, type FactorPhrase } from "./factor-words";
import { energyFigures, isEnergy } from "./fracture-energy";
import { changeOfLoad, loadOffBy, shareOffBy } from "./load-change";
import { readOnce } from "./message-text";
import { MIXED_WORDS_SOURCE, NUMBER_SOURCE, readNumber, readWorded, SHARE_WORDS_SOURCE, WORDED_SOURCE } from "./numbers";

/** What a unit measures, as far as a load or a movement is stated in one. */
export type Dimension = "force" | "running load" | "pressure" | "moment" | "running moment" | "acceleration" | "length" | "mass";
export type Quantity = { value: number; unit: string; dimension: Dimension; /** The value in N, N/mm, kPa, N·mm, N, m/s², mm or kg. */ base: number; words: string; /** Where in the text it is written, and where that ends. */ at: number; end: number };
export type AskedLevel = {
  /** The multiple of a load the question names, its factor of safety in it; 1 where it names none. */
  times: number;
  /** Another multiple the question names, for the answer to say beside the one judged: the smallest of several ("1.5 to 2 times the load"),
   * whose largest `times` holds, or the load it was changed from. */
  also?: number;
  /** The load the multiple is of, where the question says: a wing's limit, proof or ultimate load. */
  of: "limit" | "proof" | "ultimate" | null;
  /** Every load, or movement, the question states with a unit. */
  quantities: Quantity[];
  /** The factor of safety stated, which `times` holds too. */
  safety: number | null;
  /** The multiple as said back: "2 × the load", or "a factor of safety of 1.5"; null where none is named. */
  words: string | null;
  /** The words of a multiple or a factor of safety that cannot be read as one number ("a couple and a half times the load", "a factor of safety
   * between 1.5 and 2"), or null: the page then answers at
   * no level and asks for the number (`askForNumber`); `words` holds them too. */
  unread: string | null;
  /** That `unread` is an amount put on a load or taken off it, "5 kN more", and no load itself. */
  change?: true;
};

const LBF = 4.4482216152605;
const G = 9.80665;
/** Units by their words in lower case, spaces and dots taken out: what they measure and their size in the dimension's base unit. */
const UNITS: Record<string, [string, Dimension, number]> = {
  n: ["N", "force", 1], newton: ["N", "force", 1], newtons: ["N", "force", 1], kn: ["kN", "force", 1e3], mn: ["MN", "force", 1e6],
  lbf: ["lbf", "force", LBF], lb: ["lbf", "force", LBF], lbs: ["lbf", "force", LBF], pounds: ["lbf", "force", LBF],
  kip: ["kip", "force", LBF * 1e3], kips: ["kip", "force", LBF * 1e3], kgf: ["kgf", "force", G], dan: ["daN", "force", 10],
  "n/mm": ["N/mm", "running load", 1], "n/m": ["N/m", "running load", 1e-3], "kn/m": ["kN/m", "running load", 1], "kn/mm": ["kN/mm", "running load", 1e3],
  "lbf/in": ["lbf/in", "running load", LBF / 25.4], "lb/in": ["lbf/in", "running load", LBF / 25.4], "lbs/in": ["lbf/in", "running load", LBF / 25.4],
  "n/cm": ["N/cm", "running load", 0.1], "kn/cm": ["kN/cm", "running load", 100], "lbf/ft": ["lbf/ft", "running load", LBF / 304.8], "lb/ft": ["lbf/ft", "running load", LBF / 304.8], "lbs/ft": ["lbf/ft", "running load", LBF / 304.8],
  pli: ["lbf/in", "running load", LBF / 25.4], "kip/in": ["kip/in", "running load", LBF * 1e3 / 25.4], "kips/in": ["kip/in", "running load", LBF * 1e3 / 25.4],
  pa: ["Pa", "pressure", 1e-3], kpa: ["kPa", "pressure", 1], mpa: ["MPa", "pressure", 1e3], gpa: ["GPa", "pressure", 1e6], psi: ["psi", "pressure", 6.894757293168361],
  ksi: ["ksi", "pressure", 6894.757293168361], bar: ["bar", "pressure", 100], mbar: ["mbar", "pressure", 0.1], atm: ["atm", "pressure", 101.325],
  "n/mm2": ["N/mm²", "pressure", 1e3], "kn/m2": ["kN/m²", "pressure", 1], "n/cm2": ["N/cm²", "pressure", 10], "kn/cm2": ["kN/cm²", "pressure", 1e4], "n/m2": ["N/m²", "pressure", 1e-3], "kn/mm2": ["kN/mm²", "pressure", 1e6], psf: ["psf", "pressure", 0.04788025898],
  nm: ["N·m", "moment", 1e3], nmm: ["N·mm", "moment", 1], knm: ["kN·m", "moment", 1e6], knmm: ["kN·mm", "moment", 1e3],
  lbfin: ["lbf·in", "moment", LBF * 25.4], lbin: ["lbf·in", "moment", LBF * 25.4], inlbf: ["lbf·in", "moment", LBF * 25.4], inlb: ["lbf·in", "moment", LBF * 25.4],
  lbfft: ["lbf·ft", "moment", LBF * 304.8], lbft: ["lbf·ft", "moment", LBF * 304.8], ftlbf: ["lbf·ft", "moment", LBF * 304.8], ftlb: ["lbf·ft", "moment", LBF * 304.8],
  "nmm/mm": ["N·mm/mm", "running moment", 1], "nm/m": ["N·m/m", "running moment", 1],
  g: ["g", "acceleration", G], gs: ["g", "acceleration", G], "m/s2": ["m/s²", "acceleration", 1],
  mm: ["mm", "length", 1], cm: ["cm", "length", 10], m: ["m", "length", 1e3], in: ["in", "length", 25.4], inch: ["in", "length", 25.4], inches: ["in", "length", 25.4],
  kg: ["kg", "mass", 1], kgs: ["kg", "mass", 1], kilo: ["kg", "mass", 1], kilos: ["kg", "mass", 1], kilogram: ["kg", "mass", 1], kilograms: ["kg", "mass", 1],
  tonne: ["tonnes", "mass", 1e3], tonnes: ["tonnes", "mass", 1e3], metricton: ["tonnes", "mass", 1e3], metrictons: ["tonnes", "mass", 1e3], // a bare "ton" is one of three
};
const J = "[\\s·.*-]?"; // what joins the two units of a moment
const UNIT_SOURCE = String.raw`(?:k?n${J}mm\/mm|n${J}m\/m|k?n\/mm(?:\^?2|²)|k?n\/c?m(?:\^?2|²)|m\/s(?:\^?2|²)|k?n\/(?:cm|m{1,2})|lb(?:f|s)?\/ft|(?:kips?|lbf?s?|lbs)\/in(?:ch)?|k?n[·.*-]?mm?|lbf?${J}(?:in|ft)|(?:in|ft)${J}lbf?|`
  + String.raw`k?n|mn|newtons?|lbf|lbs?|pounds|kips?|kgf|kgs?|dan|kilo(?:gram)?s?|tonnes?|metric\s+tons?|pli|[kmg]?pa|psi|ksi|psf|m?bar|atm|g['’]?s?|mm|cm|m|inch(?:es)?|in)(?![\w/²·^])`;
const QUANTITY = new RegExp(String.raw`(?<![\w./,^-])(${NUMBER_SOURCE})\s*-?(${UNIT_SOURCE})`, "gi");

/** A unit as written, by `UNITS`; undefined where it is not one of a load or a movement. */
export function unitOf(written: string): [string, Dimension, number] | undefined {
  if (written === "mN" || written === "mPa") return undefined;
  return UNITS[written.toLowerCase().replace(/²|\^2/g, "2").replace(/inch$/, "in").replace(/[\s·.*'’-]/g, "")];
}

// a length is a level only as a movement: "at 2 mm", "pulled 2 mm", never a place or a size ("50 mm from the root", "a 10 mm hole")
const MOVED = /(?:\b(?:at|to|under|(?:pull|push|stretch|displac|elongat|extend)(?:e?d|ing|e)?(?:\s+(?:it|this|(?:the|its|one)\s+(?:coupon|specimen|strip|sample|laminate|part|ends?|grips?|nose)))?(?:\s+by)?|(?:ends?|grips?|jaws?|crosshead)\s+(?:is\s+|are\s+)?mov(?:es?|ed|ing)(?:\s+by)?|displacement\s+of|travel\s+of|extension\s+of)\s+(?:an?\s+)?)$/i;
const MOVES = /^\s*(?:of\s+)?(?:pull|stretch|displacement|extension|elongation|travel)\b/i;
const PLACED = /^\s*(?:from|off|away|above|below|along|across|in(?:to|side)?|out|outboard|inboard|deep|thick|wide|long|tall|high|diameter|radius|hole|plate|ply|plies|steps?|mesh|elements?)\b/i;
// a mass is a level only as a weight borne: "hold 50 kg"
const BORNE = /\b(?:hold|carry|take|bear|support|withstand|survive|resist|at|under|with|hang|put)\s+(?:an?\s+)?$|^\s*(?:will|would|does|do|can|could)\s+$/i;
const HUNG = /^\s*(?:loads?|on\s+it|hanging|hung)\b/i;

const print = (value: number): string => String(Number(value.toPrecision(4)));
const figure = (said: string): string => { const value = readWorded(said); return Number.isFinite(value) ? print(value) : said; };
const UNIT_WORDS: [RegExp, string][] = [[/^millimet(?:er|re)s?$/i, "mm"], [/^centimet(?:er|re)s?$/i, "cm"], [/^kilonewtons?$/i, "kN"]];
const IN_WORDS = new RegExp(String.raw`(?:(${WORDED_SOURCE}|${SHARE_WORDS_SOURCE})[\s-]+(?:of\s+)?(?:an?\s+)?)?\b(millimet(?:er|re)s?|centimet(?:er|re)s?|kilonewtons?|newtons?|mm|cm|kn|kips?|inch(?:es)?)\b(?!\s*\/)`, "gi");
/** A force said of each length or area, "2 kN per cm of width", is the unit written with a stroke: it is never the force alone. */
const PER = /\b(k?n|(?:kilo)?newtons?|lbf|lbs?|pounds|kips?)\s+(?:per|(?:for|on|over)\s+(?:each|every))\s+(square\s+)?(mm|cm|m|in|ft|millimet(?:er|re)|centimet(?:er|re)|met(?:er|re)|inch|foot)\b(\s*(?:²|\^2|2\b|squared\b))?(?:\s+of\s+(?:the\s+|its\s+)?(?:coupon\s+)?width\b)?/gi;
const LENGTHS: [RegExp, string][] = [[/^milli/i, "mm"], [/^centi/i, "cm"], [/^met/i, "m"], [/^inch/i, "in"], [/^foot/i, "ft"]];
const stroked = (text: string): string => text.replace(PER, (whole, force: string, square: string, length: string, squared: string) =>
  `${/^kilo/i.test(force) ? "kN" : /^newton/i.test(force) ? "N" : /^(?:pound|lb)/i.test(force) ? "lbf" : force}/${LENGTHS.find(([word]) => word.test(length))?.[1] ?? length}${square || squared ? "²" : ""}`.padEnd(whole.length));
/** The text with a load or a movement written in words put in figures ("half a millimetre" is "0.5 mm"), as long as before, so a place in
 * it is the same place in the text as typed. */
export const unitsInFigures = (text: string): string => stroked(text).replace(IN_WORDS, (whole, said: string | undefined, unit: string) =>
  `${said ? `${figure(said)} ` : ""}${UNIT_WORDS.find(([word]) => word.test(unit))?.[1] ?? unit}`.padEnd(whole.length));

/** Every load, or movement, a text states with a unit, in the order written. */
export function quantitiesIn(typed: string): Quantity[] {
  const text = unitsInFigures(typed), found: Quantity[] = [], energies = energyFigures(text);
  for (const m of text.matchAll(QUANTITY)) {
    const value = readNumber(m[1]), unit = unitOf(m[2]);
    if (!unit || !Number.isFinite(value)) continue;
    if (unit[1] === "running load" && isEnergy(energies, m.index)) continue; // a fracture energy has a load's unit and is none
    const before = text.slice(0, m.index), after = text.slice(m.index + m[0].length);
    if (unit[1] === "length" && !((MOVED.test(before) || MOVES.test(after)) && !PLACED.test(after))) continue;
    if ((unit[1] === "mass" || unit[0] === "g") && !BORNE.test(before) && !(unit[1] === "mass" && HUNG.test(after))) continue;
    found.push({ value, unit: unit[0], dimension: unit[1], base: value * unit[2], words: `${m[1].trim()} ${unit[0]}`, at: m.index, end: m.index + m[0].trimEnd().length });
  }
  return found;
}

const WORDS: Record<string, number> = { half: 0.5, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
const LOAD = String.raw`(?:(?:applied|stated|present|current|design|given|same|limit|proof|ultimate|total|service|working|operating)\s+)*(?:loads?|loading|pressure|force|pull|push|tension|compression|displacement|moment|limit|ultimate|proof)\b`;
const PRESENT_ONE = String.raw`(?:applied|stated|present|current|given|same)\s+one\b`;
const OF_IT = String.raw`(?=\s*(?:(?:as\s+much|as\s+high|as\s+big|as\s+hard|the|this|that|its|my|our|of\s+the|of\s+this|of\s+that|of)\s+)*(?:${LOAD}|${PRESENT_ONE}|as\s+much\b|(?:that|this|it|now)\s*(?:[?.!,;]|$)|[?.!,;]|$))`;
const TIMES = new RegExp(String.raw`(?<![\w./,^-])(${NUMBER_SOURCE}|half|one|two|three|four|five|six|seven|eight|nine|ten)\s*(?:times\b|[x×](?!\s*\d))(?:\s+(?:more|higher|greater|larger|bigger)(?=\s+(?:the\s+)?${LOAD}))?${OF_IT}`, "i");
const ONCE_WORD = new RegExp(String.raw`\b(twice|thrice|half|a\s+quarter(?:\s+of)?|doubl(?:e|ed|es|ing)|tripl(?:e|ed|es|ing)|quadrupl(?:e|ed|es|ing)|halv(?:e|ed|es|ing))\b${OF_IT}`, "i");
const TURNED = new RegExp(String.raw`\b${LOAD}\s+(?:(?:is|was|were|are|gets?|goes|be)\s+)?(doubled|tripled|quadrupled|halved|doubles|triples)\b`, "i");
const SHARE = new RegExp(String.raw`(?<![\w./,^-])(${NUMBER_SOURCE})\s*(?:%|per\s?cent\b)\s*(?:of\s+(?:the\s+|this\s+|that\s+|its\s+)?${LOAD}|${LOAD}(?!\s+(?:margin|reserve|increase|reduction|drop|rise|decrease|factor|change|step|sharing))|(more|higher|greater|extra|additional|over(?:load)?|above|less|lower|below|under)\b)`, "i");
const MIXED_WORDS = new RegExp(MIXED_WORDS_SOURCE, "gi");
/** "Three halves of the load" is 1.5 times it: "halves" after a number is no verb that halves the load. */
const HALVES = /\b(three|five|seven|nine|[3579])[\s-]+halves\b(?:\s+of\b)?/gi;
/** "At 3/4 load": a fraction in figures beside the load is a share of it, never a load whose unit is left out. "1 1/2 load" is asked
 * about, as "1.5 load" is (amendment 21). */
const FRACTION_BESIDE = new RegExp(String.raw`(?<![\w./,[(+±−-]|\d\s)([1-9]\d?\/(?:[2-9]|1[026]))\s+(?=${LOAD}(?!\s+(?:cases?|steps?|factors?|paths?|cells?)\b))`, "gi");
/** A number in words where it is a level's: before times, percent or a unit of load. A factor of safety's is read by its own reader. */
const WORDED_LEVELS = [
  new RegExp(String.raw`${WORDED_SOURCE}(?=\s*-?(?:times(?=\s+\w)|per\s?cent|%|k?n|mn|newtons?|lbf|lbs?|pounds|kips?|kgf|kgs?|dan|kilo(?:gram)?s?|tonnes?|metric\s+tons?|pli|[kmg]?pa|psi|ksi)(?![\w/]))`, "gi"),
];
/** Half as much more: "half again as much", "half as much again", "half as much load again", "a load and a half". */
const HALF_MORE = [
  new RegExp(String.raw`(?:\b(?:an?|one)[\s-]+)?\bhalf\s+(?:as\s+(?:much|high|big|large|great)\s+(?:${LOAD}\s+)?)?(?:again|more)\b(?:\s+(?:as\s+(?:much|high|big|large|great)|the))?`, "i"),
  new RegExp(String.raw`(?<=\b(?:at|with|under|to|for|take|carry|hold|bear)\s+)(?:an?|one|the)\s+${LOAD}\s+and\s+(?:an?\s+|one[\s-]+)?half\b`, "i"),
  new RegExp(String.raw`\b(?:increas\w*|rais\w*|rises?|risen|grows?|grown|goes\s+up|up)\b[^.?!;]*?\bby\s+(?:an?\s+|one[\s-]+)?half\b`, "i"),
];
const LESS_BY_HALF = /\b(?:reduc\w*|cut|lower\w*|drop\w*|decreas\w*|falls?|fallen|fell|shrinks?|down|less|split)\b[^.?!;]*\b(?:by|in)\s+(?:an?\s+|one[\s-]+)?$/i;
const ANOTHER_MULTIPLE = /\b(?:twice|thrice|times|doubl\w*|tripl\w*|quadrupl\w*|per\s?cent)\b|[%×]/i;
const A_NUMBER_BEFORE = new RegExp(String.raw`(?:[\d½¼¾⅓⅔⅛⅜⅝⅞%]|\b(?:${Object.keys(WORDS).join("|")}|eleven|twelve|\w+teen|\w+ty|hundred|thousand|million|point|couple|few|several|twice|thrice)|[^\s.,;:?!]\s+(?:and|plus)|[^\s.,;:?!]\s*[&+])[\s-]*$`, "i");
// "half" with no load after it is a share of the load only after a word that puts the part at it: "at half?", never "the top half?"
const PUT_AT = /(?:^|[,;:.?!]|\b(?:at|to|about|around|only|just|with|under|for|or|than|is|was|were|are|be|it|hold|take|carry|bear|times|roughly|nearly|over|load|loads))\s*$/i;

// "half the load again", "half the load more": half as much on top, or the same thing twice; the page asks
const MORE_AFTER = new RegExp(String.raw`^\s*(?:(?:of|the|this|that|its|my|our)\s+)*(?:${LOAD}|it)\s+(?:again|more|extra|on\s+top|added)\b`, "i");

/** What "half" (or "a quarter") says where it is written: a share of the load standing alone, part of a number that is not read, or no level. */
function shareAt(text: string, at: number, end: number): "share" | "unread" | "none" {
  const before = text.slice(0, at).replace(/\b(?:an?|one)[\s-]+$/i, ""), after = text.slice(end);
  if (A_NUMBER_BEFORE.test(before) || MORE_AFTER.test(after)) return "unread";
  if (LESS_BY_HALF.test(before)) return SAYS_LOAD.test(text) || OF_WHAT_IT_IS.test(before) ? "share" : "none";
  if (/\bby\s+$/i.test(before)) return "unread";
  return /^\s*(?:[?.!,;]|$)/.test(after) && !PUT_AT.test(before) ? "none" : "share";
}

/** A range of multiples written with a dash, "1.5-2 times". */
const DASHED = /(?<![\w./,^-])(\d+(?:\.\d+)?)\s*[-–]\s*(?=\d+(?:\.\d+)?\s*(?:times\b|[x×](?!\s*\d)))/gi;
/** One word with the space or dash behind it, as the last thing said. */
const LAST_WORD = /(?<![^\s.,;:?!])[^\s.,;:?!]+[\s-]+$/;
/** The words of a number that is not read, with what they are of: "a couple and a half times the load". */
const unreadWords = (text: string, at: number, end: number): string => {
  let from = at;
  for (let words = 0; words < 3; words++) from -= LAST_WORD.exec(text.slice(0, from))?.[0].length ?? 0; // one by one: a pattern of all three tries every split of a row of dashes
  return text.slice(from, end).trim();
};

/** A text with the numbers of a level in figures, "two and a half" as "2.5", and "half again as much" as "1.5 times as much", so that no
 * "half" that belongs to a number is left to be read as half the load; `unread`, where one is said of the load and cannot be read. */
function inFigures(text: string): { text: string; mixed: number[]; unread: string | null } {
  const mixed: number[] = [];
  let read = text.replace(HALVES, (_, count: string) => `${print((WORDS[count.toLowerCase()] ?? Number(count)) / 2)} times`)
    .replace(FRACTION_BESIDE, (_, share: string) => `${print(readNumber(share))} times the `).replace(MIXED_WORDS, (said) => { mixed.push(Number(figure(said))); return figure(said); });
  for (const words of WORDED_LEVELS) read = read.replace(words, figure);
  // "between twice and half the load" is the same range as the other way round, and its "half" is no part of a number before it
  read = read.replace(DASHED, "$1 to ").replace(/\b(between|from)\s+(twice|double)\s+(and|to)\s+half\b/gi, "$1 half $3 twice");
  for (const more of HALF_MORE) {
    const found = more.exec(read);
    if (!found) continue;
    const said = found[0], rest = read.slice(0, found.index) + " " + read.slice(found.index + said.length);
    if (ANOTHER_MULTIPLE.test(rest) || A_NUMBER_BEFORE.test(read.slice(0, found.index)) && !/\band\s*$/i.test(read.slice(0, found.index))) return { text: rest, mixed, unread: unreadWords(read, found.index, found.index + said.length) };
    if (more === HALF_MORE[2] && !new RegExp(String.raw`\b${LOAD}`, "i").test(read)) continue;
    read = read.replace(said, () => (/\bthe$/i.test(said) ? "1.5 times the" : /\bas\s+\w+$/i.test(said) ? "1.5 times as much" : "1.5 times the load"));
  }
  return { text: read, mixed, unread: null };
}
const A_SAFETY_FACTOR = new RegExp(`^(?:${SAFETY_NAME})$`, "i");
/** The unit or the noun that makes a number beside the name a load, a size or a count; "in" before a word is no inch ("2 in tension"). */
const COUNT_OR_UNIT = new RegExp(String.raw`^(?!\s+in\s+[a-z])(?:\s*-?\s*(?:${UNIT_SOURCE}|°|deg)|\s*-?\s*(?:plies|ply|steps?|layers?|holes?|bolts?|cases?|elements?)\b)`, "i");
/** "The margin of safety with a factor of 1.5": a factor stated beside a margin of safety is the factor of safety, and is read as one. */
const OF_A_MARGIN = /\bmargins?\s+of\s+safety\b|\bsafety\s+margins?\b/i;
const HOLDING = /\b(?:holds?|survives?|pass(?:es)?|fails?|strong\s+enough|ok|okay|fine|adequate|acceptable|safe)\b/i;
const factorsNamed = (question: string): string => { const text = readable(question); return OF_A_MARGIN.test(text) || HOLDING.test(text) ? text.replace(/\b(with|at|for|under|using)\s+a\s+factor\s+of\s+(?=\d|one\b|two\b|three\b|four\b)/i, "$1 a safety factor of ") : text; };
/** Where a readable text states a factor of safety, by the one reader of a factor (`lib/factor-words.ts`). A number beside the name that is a
 * load, a size or a count is none of it: "what is the safety factor at 50 kN?" states no factor. */
const factorsIn = (text: string): FactorPhrase[] => factorPhrases(text).filter((phrase) => A_SAFETY_FACTOR.test(phrase.name)
  && (phrase.value !== null || phrase.before || !COUNT_OR_UNIT.test(text.slice(phrase.end)) && !quantitiesIn(text).some((q) => q.at >= phrase.start && q.at < phrase.end)));
/** Another number put in the place of the factor in a sentence of its own: "a safety factor of 2. No, 3." */
const PUT_RIGHT = new RegExp(String.raw`(?:^|[.;?!,]\s*)(?:no|sorry|actually|i\s+mean|rather|or\s+rather|make\s+(?:it|that))\b[\s,:]*(?:${SHORT_RUN})\s*(?:[.;?!,]|$)`, "i");
/** The text without its factors of safety; the factor stated, where it is read as one number; and its words where it is not: a range, two
 * factors, a factor below one. */
function factorOf(question: string): { rest: string; safety: number | null; unread: string | null } {
  const text = factorsNamed(question), found = factorsIn(text);
  let rest = text;
  for (const { start, end } of [...found].reverse()) rest = `${rest.slice(0, start)} ${rest.slice(end)}`;
  const values = [...new Set(found.map((phrase) => phrase.value))], sure = values.length === 1 && values[0] !== null && !PUT_RIGHT.test(rest);
  return { rest, safety: sure ? values[0] : null, unread: found.length && !sure ? found.filter((p) => p.value === null || values.length > 1 || found.length === 1).map((p) => text.slice(p.start, p.end).trim()).join("” and “") : null };
}
/** A fraction in figures said of a load or before its unit, "3/4 of the load", "3/4 mm": a number, never two plies of a layup. */
const FRACTION_OF = new RegExp(String.raw`(?<![\w./,[(+±−-]|\d\s)(?:\d{1,3}[\s-]+)?[1-9]\d?\/(?:[2-9]|1[026])(?=\s*-?\s*(?:times\b|[x×]|(?:of\s+)?(?:(?:the|this|that|its)\s+)?${LOAD}|${UNIT_SOURCE}))`, "gi");
/** A text with every level it names written in figures, for a reader that looks for another case by its digits: "a safety factor of three
 * and a half" and "a safety factor of 3.5" are then the same question (ADR-0099 amendment 22). */
export function levelInFigures(question: string): string {
  let text = factorsNamed(question);
  for (const { start, end, value, name } of factorsIn(text).reverse()) if (value !== null) text = `${text.slice(0, start)}${name} of ${print(value)}${text.slice(end)}`;
  const read = inFigures(text);
  return (read.unread === null ? read.text : text).replace(FRACTION_OF, (written) => print(readNumber(written)));
}
/** What a factor of safety is brought in with and what it is said to be on: "if I use a", "on the load", "against first ply failure". */
const BROUGHT_IN = /(?:\b(?:if|when|once|and)\s+(?:i|we|you)\s+(?:were\s+to\s+)?(?:use|used|apply|applied|add|added|take|took|want|wanted|need|needed|assume|assumed|include|included|put|ask\s+for)\s+)(?:an?\s+|the\s+)?$/i;
const SAID_ON = new RegExp(String.raw`^\s+(?:on|over|against|applied\s+to)\s+(?:(?:the|its|that|this)\s+)?(?:first[- ]ply\s+)?(?:${LOAD}|failure\b)`, "i");
/** A text without the words of its factors of safety, for a reader that leaves them to the answer. */
export function withoutFactors(question: string): string {
  let text = factorsNamed(question);
  for (const { start, end } of factorsIn(text).reverse()) text = `${text.slice(0, start).replace(BROUGHT_IN, "")} ${text.slice(end).replace(SAID_ON, "")}`;
  return text;
}
// a mixed number said of the load with nothing that ties it: "at two and a half?", "two and a half the load", or times something that is no size;
// one a ratio is held to is the ratio's
const OF_A_SIZE = String.raw`\s+(?:(?:as|the|its|a|their|of|hole|bolt|ply|bond|total)\s+)*(?:thick\w*|diamet\w*|wid\w*|leng\w*|long\w*|deep\w*|depth|tall\w*|height|radius|span|chord|overlap|stiff\w*|size|spacing|pitch)\b`;
const LEFT_OF_LOAD = (value: number): RegExp => new RegExp(String.raw`(?<![\w./,^-])${print(value).replace(".", "\\.")}(?![\w.])(?:${OF_IT}|\s*times\b(?!${OF_A_SIZE}))`, "i");
const OF_A_RATIO = /\b(?:ratio|ind(?:ex|ices)|(?:margins?|reserve)\b[^.?!;]*\b(?:above|over|below|under|than|exceed\w*|reach\w*))\b[^.?!;]*$/i;

// a number with no unit right before the load: "at 1.5 limit load" and "at 0.9 of the load" are that multiple; "at 1.5 load" may be one or a load whose unit is left out,
// so the page asks. "2 loads", "2 load cases" and "1.5 kN load" are none of these
const BESIDE_LOAD = new RegExp(String.raw`(?<=\b(?:at|to|under|with|for|by|hold|carry|take|bear|survive|withstand|of)\s+(?:an?\s+|the\s+|about\s+|only\s+)?)(${NUMBER_SOURCE})\s+(of\s+)?(?:(?:the|this|that|its|my|our)\s+)?(?=${LOAD})(?!(?:\w+\s+){0,2}(?:loads|forces|moments|pressures)\b|(?:\w+\s+){0,2}loads?\s+(?:cases?|steps?|factors?|paths?|combinations?|cells?)\b)(?:(?:applied|stated|total|design)\s+)*(limit|ultimate|proof)?`, "i");

// a change of the load by a share or a percentage, "goes up by a third", "a third more load"; the same said of a width is no level
const AMOUNT = String.raw`(?:${SHARE_WORDS_SOURCE}|${NUMBER_SOURCE}\s*(?:%|per\s?cent\b))`, UP = String.raw`(?:up|increas\w+|rais\w+|grow\w*|ris\w+|higher|greater|bigger|larger|more)`, DOWN = String.raw`(?:down|decreas\w+|reduc\w+|lower\w*|cut|drop\w*|fall\w*|less|smaller)`;
const percentOf = (amount: string): string => /%|cent/i.test(amount) ? amount.replace(/\s*(?:%|per\s?cent)/i, "%") : `${print(100 * readWorded(amount))}%`;
const BY = new RegExp(String.raw`(\b${LOAD}\s+(?:\w+\s+){0,3}?|\b)(${UP}|${DOWN})\s+((?:the\s+|this\s+|that\s+|its\s+)?${LOAD}\s+)?by\s+(${AMOUNT})(?!\s*(?:mm|k?n)\b)`, "gi"), RISES = new RegExp(`^${UP}$`, "i");
const AGAIN = new RegExp(String.raw`(?<![\w./-])(${SHARE_WORDS_SOURCE})\s+(?:as\s+(?:much|big|high|hard)(?:\s+${LOAD})?\s+again|again\s+as\s+(?:much|big|high|hard))\b`, "gi");
const MORE = new RegExp(String.raw`(?<![\w./-])(${SHARE_WORDS_SOURCE})\s+(?:of\s+)?(?=(?:more|higher|greater|extra|additional|less|lower)\s*(?:${LOAD}|than\b|[?.!,;]|$))`, "gi");
const SAYS_LOAD = new RegExp(String.raw`\b${LOAD}`, "i"), SHARE_OF = new RegExp(String.raw`(?<![\w./-]|\bby\s)(${SHARE_WORDS_SOURCE})(?:\s+(?:times|of))?${OF_IT}`, "i");
const FIGURE_OF = new RegExp(String.raw`(?<![\w./,^-])(${NUMBER_SOURCE})\s+of\s+(?:(?:the|this|that|its)\s+)?(?=${LOAD})`, "i");
/** A change of the load said as a noun: "an overload of 10%", "a 20% increase in load", "a load reduction of a fifth", "pull 20% harder". */
const RISE = "(?:increase|rise|overload|growth)", FALL = "(?:reduction|decrease|drop|cut)";
const CHANGE_OF = new RegExp(String.raw`\b(?:an?\s+|the\s+)?(?:(${LOAD})\s+)?(?:(overload(?:ed|ing)?)(?:\s+(?:it|this))?|(?:(${RISE})|${FALL})(?:\s+(?:in|of)\s+(?:the\s+)?(${LOAD}))?)\s+(?:of|by)\s+(${AMOUNT})`, "gi");
const CHANGE_BY = new RegExp(String.raw`(${AMOUNT})\s+(?:(${LOAD})\s+)?(?:(${RISE})|${FALL})\b(?:\s+(?:in|of)\s+(?:the\s+)?(${LOAD}))?`, "gi");
const HARDER = new RegExp(String.raw`\b((?:pull|load|stretch|push)\w*\s+(?:(?:it|this)\s+)?)(${AMOUNT})\s+(?:harder|further)\b`, "gi");
const changesInFigures = (text: string): string => text
  .replace(CHANGE_OF, (whole, load: string, over: string, up: string, of: string, amount: string) => over || load || of ? `${percentOf(amount)} ${over || up ? "more" : "less"} load` : whole)
  .replace(CHANGE_BY, (whole, amount: string, load: string, up: string, of: string) => load || of || /over/i.test(up ?? "") ? `${percentOf(amount)} ${up ? "more" : "less"} load` : whole)
  .replace(HARDER, (_, pull: string, amount: string) => `${pull}${percentOf(amount)} more`)
  .replace(BY, (whole, before: string, way: string, after: string | undefined, amount: string) => before || after ? `${before}${percentOf(amount)} ${RISES.test(way) ? "more" : "less"}` : whole)
  .replace(AGAIN, (_, amount: string) => `${percentOf(amount)} more`).replace(MORE, (_, amount: string) => `${percentOf(amount)} `);
// "cut by half" is the load's where a load is named, or "it" is what is cut; "the width is cut by half" is no level
const OF_WHAT_IT_IS = new RegExp(String.raw`\b(?:it|this|that)\s+(?:\w+\s+){0,2}?${DOWN}\s+(?:by|in)\s+$|${DOWN}\s+(?:it|this|that)\s+(?:by|in)\s+$`, "i");

/** The multiple of a load in a text, by its place in it; `text` is what `changesInFigures` makes of the text typed. */
type Multiple = { value: number; also?: number; at: number; end: number; read?: { at: number; end: number }[] } | { unread: string } | null;
/** Another multiple joined to the one read, on either side of it: "1.5 to 2 times", "between half and twice", "0.5 times the load to 3 times
 * the load", "3 or 1.2 times". The part is asked to bear each, so the largest is the level, in whatever order they stand. */
const A_MULTIPLE = String.raw`(${NUMBER_SOURCE}|half|twice|double|one|two|three|four|five|six|seven|eight|nine|ten)\s*(%|per\s?cent\b|times\b|[x×])?`;
const ITS_LOAD = String.raw`(?:\s*(?:of\s+)?(?:(?:the|its|this|that)\s+)?(?:applied\s+|design\s+)?${LOAD}|\s*as\s+much)?`, JOINED = String.raw`\s*(?:,\s*)?(?:(?:up|down)\s+)?(?:to|and|or|,|[-–])\s+(?:(?:at|by|with|under|about|around|roughly)\s+)*`;
const JOINED_BEFORE = new RegExp(String.raw`(?<![\w./,^-])${A_MULTIPLE}${ITS_LOAD}${JOINED}$`, "i");
const JOINED_AFTER = new RegExp(String.raw`^${ITS_LOAD}${JOINED}${A_MULTIPLE}${OF_IT}`, "i"); // "twice the load and half the thickness" names one multiple of the load
/** A number that counts or measures something else, so the multiple joined to it stands alone: "a width of 20 and 2 times", "ply 3 to 2 times". Any other number beside a multiple is read as one too, so the verdict is at the largest. */
const COUNTS_ELSE = /\b(?:pl(?:y|ies)|layers?|elements?|nodes?|cases?|steps?|holes?|bolts?|widths?|lengths?|heights?|depths?|thickness(?:es)?|radius|radii|diameters?|angles?|spacings?|pitch|sizes?|numbers?|temperatures?)\s*(?:(?:of|is|at|to|=|:)\s*)?$/i;
/** "If I lower the load from 3 to 1.2 times", "the load drops from 3 to 1.2 times": one load, the one it is changed to. Read only where the
 * change is said of the load itself, right before "from"; a load that goes, moves or is ramped from one to another passes through both. */
const CHANGED = String.raw`(?:lower(?:s|ed|ing)?|reduc(?:e|es|ed|ing)|decreas(?:e|es|ed|ing)|drop(?:s|ped|ping)?|falls?|fell|falling|cut(?:s|ting)?|rais(?:e|es|ed|ing)|increas(?:e|es|ed|ing)|rises?|rose|rising|grows?|grew|growing)`;
const CHANGED_FROM = new RegExp(String.raw`\b(?:${CHANGED}\s+(?:(?:the|this|that|its|my|our)\s+)?${LOAD}|(?:the|this|that|its|my|our)\s+${LOAD}\s+(?:(?:is|was|gets|got|has|been|being)\s+)*${CHANGED})\s+(?:(?:up|down)\s+)?from\s+$`, "i");
/** The load itself named beside a multiple, "or the full load". */
const FULL_LOAD = new RegExp(String.raw`\b(?:and|or|to|then|also)\s+(?:(?:also|at|under|with)\s+)*the\s+(?:full|whole|applied)\s+load\b`, "i");
/** A number joined to a multiple in a way that is not read, "3 through 1.2 times", "from triple to 1.2 times", "2.5 to as little as 1.2 times": the page asks, and never answers at the one it could read. */
const UNREAD_BEFORE = new RegExp(String.raw`(?<![\w./,^-])((?:${NUMBER_SOURCE}|${WORDED_SOURCE}|half|twice|thrice|double|triple|quadruple|(?:a|one|two|three)\s+(?:half|thirds?|quarters?|fifths?)|eleven|twelve)(?:\s*(?:%|per\s?cent\b|times\b|[x×]))?(?:\s+(?:that|it|this)\b)?${ITS_LOAD}(?:\s*(?:(?:down|up|right)\s+)?(?:to|through|thru|until|till|and|or)\b|\s*(?:[–—→]|\.{2,}|…)|\s[-/]+>?\s)\s*(?:(?:at|by|with|under|about|around|roughly|only|just|even|merely|as|little|much|low|high|down|up)\s+)*)$`, "i");
/** The load itself as one end of a range, "from the load down to 0.5 times it". */
const LOAD_BEFORE_IT = new RegExp(String.raw`\b(?:from|between|at|under)\s+(?:(?:the|this|that|its)\s+)?${LOAD}${JOINED}$`, "i");
function multipleIn(text: string): Multiple {
  const found = oneMultiple(text);
  if (!found || "unread" in found) return found;
  const said = text.slice(found.at, found.end), percent = /%|cent/i.test(said), side = percent ? /\b(more|higher|greater|extra|additional|over|above|less|lower|below|under)\w*\s*$/i.exec(said)?.[1].toLowerCase() : undefined;
  const valueOf = (words: string, unit: string | undefined): number => {
    const word = words.toLowerCase(), value = /^(?:twice|double)$/.test(word) ? 2 : WORDS[word] ?? readNumber(words);
    const share = /^(?:%|per)/i.test(unit ?? "") || (percent && !unit && !WORDS[word] && !/^(?:twice|double)$/.test(word)) ? value / 100 : null;
    return share === null ? value : !side ? share : /^(?:less|lower|below|under)$/.test(side) ? 1 - share : 1 + share;
  };
  const values = [found.value];
  let { at, end } = found;
  for (let other = JOINED_BEFORE.exec(text.slice(0, at)); other && (other[2] || /^(?:twice|double|half)$/i.test(other[1]) || !COUNTS_ELSE.test(text.slice(0, other.index))); other = JOINED_BEFORE.exec(text.slice(0, at))) { values.unshift(valueOf(other[1], other[2])); at = other.index; }
  for (let other = JOINED_AFTER.exec(text.slice(end)); other && (other[2] || /^(?:twice|double|half)$/i.test(other[1])); other = JOINED_AFTER.exec(text.slice(end))) { values.push(valueOf(other[1], other[2])); end += other[0].length; }
  const changed = values.length > 1 && CHANGED_FROM.test(text.slice(0, at)), beside = [changed ? values[values.length - 1] : null, ...(changed ? [] : values)].filter((value) => value !== null);
  // however else a second multiple is joined ("and also at 3 times the load"), it counts too; one that is not read makes the level unread
  let rest = `${text.slice(0, at)}${"¤".repeat(end - at)}${text.slice(end)}`;
  const each = [{ at, end }];
  for (let other = oneMultiple(rest); other; other = oneMultiple(rest)) {
    if ("unread" in other) return other;
    beside.push(other.value);
    each.push({ at: other.at, end: other.end });
    rest = `${rest.slice(0, other.at)}${"¤".repeat(other.end - other.at)}${rest.slice(other.end)}`;
  }
  const joined = UNREAD_BEFORE.exec(text.slice(0, at));
  if (joined && !COUNTS_ELSE.test(text.slice(0, joined.index))) return { unread: `${joined[1]}${text.slice(at, end)}`.replace(/\s+/g, " ").trim() };
  if (FULL_LOAD.test(rest) || LOAD_BEFORE_IT.test(text.slice(0, at))) beside.push(1);
  const high = Math.max(...beside), low = Math.min(...beside, ...values), also = low < high ? low : changed ? Math.max(...values) : high;
  return { value: high, ...(also !== high ? { also } : {}), at, end, read: each };
}
function oneMultiple(text: string): Multiple {
  const read = (value: number, found: { index: number; 0: string }): Multiple => ({ value, at: found.index, end: found.index + found[0].length });
  const times = TIMES.exec(text);
  if (times) {
    if (times[1].toLowerCase() === "half" && shareAt(text, times.index, times.index + times[0].length) === "unread") return { unread: unreadWords(text, times.index, times.index + times[0].length) };
    return read(WORDS[times[1].toLowerCase()] ?? readNumber(times[1]), times);
  }
  const said = ONCE_WORD.exec(text), end = said ? said.index + said[0].length : 0;
  const share = said && /half|quarter/i.test(said[1]) ? shareAt(text, said.index, end) : "share";
  if (said && share === "unread") return { unread: unreadWords(text, said.index, end) };
  const by = share === "none" || !said ? TURNED.exec(text) : said, once = by?.[1].toLowerCase();
  if (by && once) return read(/^(?:twice|doubl)/.test(once) ? 2 : /^(?:thrice|tripl)/.test(once) ? 3 : /^quadr/.test(once) ? 4 : /quarter/.test(once) ? 0.25 : 0.5, by);
  const percent = SHARE.exec(text);
  if (!percent) {
    const part = SHARE_OF.exec(text), stop = part ? part.index + part[0].length : 0;
    if (part && (SAYS_LOAD.test(text) || /\b(?:as|this|that|it|now)\b/i.test(text.slice(stop)))) {
      const says = shareAt(text, part.index, stop);
      if (says !== "none") return says === "share" ? read(readWorded(part[1]), part) : { unread: unreadWords(text, part.index, stop) };
    }
    const of = FIGURE_OF.exec(text);
    if (of && readNumber(of[1]) <= 1) return read(readNumber(of[1]), of);
    const beside = BESIDE_LOAD.exec(text);
    return !beside ? null : beside[3] || (beside[2] && readNumber(beside[1]) <= 1) ? read(readNumber(beside[1]), beside) : { unread: `${beside[1].trim()} ${/^\w+/.exec(text.slice(beside.index + beside[0].length))?.[0] ?? "load"}` };
  }
  const part = readNumber(percent[1]) / 100, side = percent[2]?.toLowerCase();
  return read(!side ? part : /^(?:less|lower|below|under)$/.test(side) ? 1 - part : 1 + part, percent);
}

/** The load a multiple is said of, right after it or before it in the same clause; never a width that is doubled. */
const LOAD_AFTER = new RegExp(String.raw`^\s*(?:(?:as|the|this|that|its|of|same)\s+)*(?:${LOAD}|${PRESENT_ONE}|much\b)`, "i"), LOAD_BEFORE = new RegExp(String.raw`\b(?:(?:if|when|with)\s+)?(?:(?:the|this|that|its)\s+)?${LOAD}\s+(?:(?!and\b|or\b|with\b|but\b|if\b|when\b|once\b)[a-z]+\s+){0,3}$`, "i");
/** A text without the words of the level read in it, the loads stated and the multiple, for a reader that leaves the level to the answer:
 * whatever else stands there, a number not read too, is still read. A multiple not said of a load, as a width doubled, is left. */
export function withoutLevel(question: string): string {
  let text = changesInFigures(inFigures(question).text);
  const blank = (at: number, end: number): void => { text = `${text.slice(0, at)}${"¤".repeat(end - at)}${text.slice(end)}`; };
  const found = multipleIn(text), quantities = quantitiesIn(text);
  if (found && "unread" in found || !found && !quantities.length) return question;
  text = unitsInFigures(text);
  if (found) {
    const after = LOAD_AFTER.exec(text.slice(found.end)), before = LOAD_BEFORE.exec(text.slice(0, found.at));
    if (after || before || SAYS_LOAD.test(text.slice(found.at, found.end))) blank(before ? before.index : found.at, found.end + (after?.[0].length ?? 0));
  }
  for (const q of quantities) blank(q.at, q.end);
  return text;
}

/** The level a question names; `times` 1, no quantity and no words where it names none. */
/** A multiple counted from what was named before it, "half that", "twice as much", "20% more". */
const FROM_BEFORE = /^(?:\s*(?:of\s+)?(?:that|it|those|these|them|this(?!\s+(?:applied\s+|present\s+|same\s+)?(?:loads?|loading|force|pull|push|pressure|displacement)\b))\b|\s*(?:again\s+)?as\s+(?:much|high|big|large|hard)\b(?!\s+(?!(?:loads?|force|pull|and|or|again|as|does|will|is|at|with)\b)[a-z])|\s*(?:more|less|higher|lower|extra)\b)/i;
/** The words that open a question, those that tell a load before one, and those by which a second load can stand beside a first. */
const OPENS_IT = String.raw`(?:(?:do|does|did|will|would|can|could|is|are|should|shall|may|might|has|have)(?:n['’]t)?)\b`;
const TELLS_IT = String.raw`(?:(?:the|this|that|its|our|my|your|a|an|which|with|if|when|where|say|suppose|assume|given|for|at|under|and\s+the)\s+)*`;
const TOLD_LOAD = new RegExp(String.raw`^\s*(?:(?:(?:ok|okay|so|now|hi|hello|please)\b,?\s*)*)(?:${TELLS_IT}(?:(?:maximum|max|peak|service|working|operating|design|limit|proof|ultimate|applied|axial|total|expected|tensile|bending|pull|pulling|test)\s+)*(?:loads?|loading|force|pull|tension|pressure|displacement|moment)?(?:\s+on\s+(?:it|(?:the|this)\s+(?:coupon|specimen|plate|part|laminate)))?\s*(?:(?:is|was|of|equals|=|:|will\s+be|being)\s+)?|(?:(?:if|when|say|suppose|assume|given)\s+(?:that\s+)?)?(?:i|we|you|they)(?:['’](?:ll|re|m)|\s+(?:am|are))?\s+(?:(?:will|would|can|have\s+to|need\s+to|are\s+going\s+to)\s+)?(?:pull|load|push|bend|apply|put|expect|need|want|have|use|stretch|pulling|loading|applying|pulled|loaded|applied|used|had)(?:\s+(?:it|this|the\s+(?:coupon|specimen|plate|part|laminate)))?(?:\s+(?:with|to|at|by|under))?\s*(?:(?:a|an|the)\s+(?:load|force|pull|tension)\s+of\s+)?|(?:the|our|my)\s+(?:customer|client|team|drawing|spec(?:ification)?|requirement)\s+(?:needs|wants|requires|gives|says|is|asks\s+for)\s+(?:a\s+load\s+of\s+)?|(?:(?:if|when|say|suppose|assume|given)\s+(?:that\s+)?)?(?:it|this|the\s+(?:coupon|specimen|plate|part|laminate))\s+(?:is|was|gets|sees|carries|takes|must\s+(?:carry|take|hold)|needs\s+to\s+(?:carry|take|hold)|has\s+to\s+(?:carry|take|hold))\s+(?:(?:pulled|loaded|pushed|bent)\s+)?(?:(?:with|to|at|by|under)\s+)?)(?:(?:about|around|roughly|exactly)\s+)?$`, "i");
const BESIDE = /[,;:/&+()]|\b(?:and|or|but|also|then|plus|both|while|between|from|to|as\s+well|not|only|just|even|again|or\s+rather|versus|vs|with)\b/i;
/** What may stand between a load told and its question: "in tension", "on the coupon", never a question of its own. */
const AFTER_TOLD = /^\s*(?:(?:in|on|of|to|for|along|from|with|by|the|this|our|my|a|an|its|it|is|was|as|at|load|force|pull|limit|design|service|working|applied|axial|total|tension|compression|bending|shear|service|flight|coupon|specimen|plate|part|laminate|strip|beam|grips?|ends?|length|width|direction|x|y|0|only|so|far|now|here|today|max|maximum|each|end)\s*)*$/i;
/** The one question that follows a load told, up to its multiple: "does it hold at", "will the coupon fail in tension with". */
const ASKS_AT = new RegExp(String.raw`^${OPENS_IT}\s+(?:(?:it|this|that|we|the|this|my|our|all|any|every|a|ply|plies|\d+|coupon|specimen|plate|part|laminate|layup|wing|joint|hole|first|top|bottom|outer|inner|of|fibres?|fibers?|matrix|resin|still|really|be|remain|stay|stand|withstand|resist|hold|holds|fail|fails|break|breaks|crack|yield|survive|take|carry|bear|support|safe|unsafe|ok|okay|fine|sound|strong|enough|good|up|in|by|under|at|with|to|if|when|loaded|pulled|bending|tension|compression|shear|load|loads|a|the)\s+)*$`, "i");
/** Whether a load in figures and a multiple are said as one load. A closed list, and all else asks which of two is meant, since a page that takes two
 * loads for one says yes at their product: "1.5 times 12 kN", "12 kN doubled", "8 kN with 20% more"; and "The load is 12 kN. Does it hold at twice
 * that?", a load told, then the one question of the message, which asks of the multiple and of nothing beside it. */
function saidAsOne(text: string, q: { at: number; end: number }, one: { at: number; end: number }): boolean {
  const said = text.slice(one.at, one.end);
  if (one.at < q.end && one.end > q.at) return true;
  if (one.end <= q.at) return /^\s*(?:(?:of|the|a|than|x|×|load|force|pull|applied)\s+)*$/i.test(text.slice(one.end, q.at)) && !/\?/.test(text.slice(0, one.at)) && endsThere(text.slice(q.end));
  const between = text.slice(q.end, one.at), after = text.slice(one.end), added = /\b(?:more|less|higher|lower|extra|greater|additional|over(?:load)?|above|below|under)\b/i.test(said) || /^\s*(?:more|less|higher|lower|extra)\b/i.test(after);
  if ((/^\s*$/.test(between) && !/\b(?:load|that|it|this)\b/i.test(`${said}${after.slice(0, 12)}`)) || (added && /^\s*(?:with|plus)\s+(?:an?\s+(?:extra\s+)?)?$/i.test(between))) return !/\?/.test(text.slice(0, q.at)) && endsThere(after);
  const told = /^([^?.!;,:]*)(?:[.!;,:]|\s[-–—]\s)\s*(?:(?:ok|okay|so|now|please|then|tell\s+me|and\s+i\s+ask)\b,?\s*)?([^]*)$/i.exec(between), before = text.slice(0, q.at);
  const straight = /^\s*(?:\b(?:load|force|pull)\b\s*)?([^,.;:?!]*)$/i.exec(between);
  if (straight && !/[?.!;,:]/.test(before) && TOLD_LOAD.test(before) && ASKS_AT.test(straight[1]) && endsThere(after)) return true; // "if the load is 8 kN does it hold at 1.5 times the load?"
  if (TURNED.test(text.slice(q.end)) && /^\s*(?:(?:load|force|pull)\s+)?(?:(?:is|was|gets)\s+)?$/i.test(between)) return !/\?/.test(before) && endsThere(after); // "if the 8 kN load is doubled"
  return told !== null && !/\?/.test(before) && TOLD_LOAD.test(before.split(/[.!;](?!\d)/).pop()!) && AFTER_TOLD.test(told[1]) && !BESIDE.test(told[1].replace(/\b(?:to|with|from)\s+(?:it|the\s+(?:coupon|specimen|plate|part|laminate|left|right|end|ends|top))\b/gi, "")) && ASKS_AT.test(told[2]) && endsThere(after);
}
/** Whether nothing stands beside a load to the end of the message, neither a second one nor a second question; a thank you does not count. */
const endsThere = (after: string): boolean => !/[?!;:]\s*\S|\.\s+\S|[,/&+()]|\b(?:and|or|but|also|then|plus|both|while|as\s+well|not|only|just|even|again|versus|vs)\b/i.test(after.replace(/(?:[?.!]|,)\s*(?:thanks?|thank\s+you|please)\b[^?]*\??\s*$/i, "").replace(/\bor\s+(?:not|(?:does|will|is)\s+it\s+(?:fail|break|not))\b/i, ""));
/** The words of a second load that is counted from a first one, or that stands beside a load in figures, null where the question names one load or
 * several multiples of the load solved. "Does it hold at 20 kN? And at half that?" and "at twice the load and at 1.5 times that" ask of two loads,
 * and neither of them is their product. */
function secondLoad(text: string, safety = false): string | null {
  const times: { at: number; end: number; back: boolean }[] = [];
  let rest = text;
  for (let found = oneMultiple(rest); found && !("unread" in found) && times.length < 6; found = oneMultiple(rest)) {
    const said = text.slice(found.at, found.end), before = text.slice(0, found.at);
    const own = THAT_LOAD.test(before) || (/\b(?:its|the)\s+$/i.test(before) && !NAMES_LOAD.test(text.slice(found.end))) || /\b(?:(?:that|those)(?:\s+(?:same\s+)?(?:loads?|force|pull|level))?|it|this|as\s+much|more|less|higher|lower|extra|additional|greater)\s*$/i.test(said) || GOES_UP.test(before) || (/\bthen\s+(?:at\s+)?$/i.test(before) && /[\d%]|times/i.test(said) && !/\bload\b/i.test(`${said}${text.slice(found.end, found.end + 20)}`));
    times.push({ at: found.at, end: found.end, back: own || FROM_BEFORE.test(text.slice(found.end)) || SAME_LOAD.test(text.slice(found.at)) });
    rest = `${rest.slice(0, found.at)}${"¤".repeat(found.end - found.at)}${rest.slice(found.end)}`;
  }
  // "120% of that", "(and twice that)", "a load twice as high": counted from what was named before, read as no multiple of the load
  for (const { index, 0: said } of text.matchAll(COUNTED_BACK)) if (!(SIZE_OF.test(text.slice(index + said.length)) && !OF_A_LOAD.test(text.slice(0, index))) && !times.some((one) => one.at < index + said.length && one.end > index)) times.push({ at: index, end: index + said.length, back: true });
  // "if I raise it 50%", "with +50%": a change with neither "by" nor "more"
  for (const { index, 0: said } of text.matchAll(BARE_CHANGE)) {
    const end = index + said.length, read = times.find((one) => one.at < end && one.end > index);
    if (!read) times.push({ at: index, end, back: true });
    else if (!read.back && !NAMES_LOAD.test(text.slice(read.end)) && !SAYS_LOAD.test(text.slice(read.at, read.end))) Object.assign(read, { at: Math.min(read.at, index), back: true });
  }
  times.sort((a, b) => a.at - b.at);
  const words = ({ at, end }: { at: number; end: number }): string => `${text.slice(at, end)}${FROM_BEFORE.exec(text.slice(end))?.[0] ?? /^\s*(?:of\s+)?(?:the\s+)?(?:applied\s+)?load\b/i.exec(text.slice(end))?.[0] ?? ""}`.replace(/\s+/g, " ").trim();
  // once any level stands before it, however that one is written, what "that" or "more" counts from is not the load solved
  const stated = quantitiesIn(text);
  const chained = times.find((one) => {
    if (!one.back) return false;
    const until = text.slice(0, one.at).replace(GOES_UP, "").length;
    const before = [...text.slice(0, until)].map((letter, i) => (stated.some((q) => i >= q.at && i < q.end) ? " " : letter)).join("");
    return safety || LEVEL_NAMED.test(before.replace(NO_LEVEL, " ").replace(SAME_LOAD.test(text.slice(one.at)) ? OF_THIS : /$^/, " "));
  });
  if (chained) return words(chained);
  for (const q of quantitiesIn(text)) for (const one of times) if (!saidAsOne(text, q, one)) return words(one);
  return null;
}
/** A bare change of what was named before, "raise it 50%", "up another 20%", "+50%", "add a half". */
const BARE_CHANGE = new RegExp(String.raw`(?:\b(?:${CHANGED}|go(?:es|ing)?|went|add(?:s|ed|ing)?|up|down|plus|minus|another|further|extra|additional|on\s+top|take|push(?:ed)?|bring|put|boost(?:ed)?|multipl(?:y|ied)|mak(?:e|es|ing)|made|bump(?:ed)?|scale[ds]?|chang(?:e|ed)|over|above|beyond)\b(?:\s+(?:it|this|that|them|the|its|my|our|a|an|by|up|down|on|off|with|to|another|further|extra|additional|about|roughly|${LOAD}))*\s*|[+±−]\s*)(?:${NUMBER_SOURCE}\s*(?:%|per\s?cent\b|times\b|[x×])|half\b(?!\s+(?:the|of|my|our|its|this)\b))`, "gi");
/** "at double the load", "at the double of the load": what follows names the load. */
const NAMES_LOAD = new RegExp(String.raw`^\s*(?:(?:of|the|this|my|our|applied)\s+)*${LOAD}`, "i");
/** "that load doubled", "the new load halved". */
const THAT_LOAD = new RegExp(String.raw`\b(?:that|those|these|such\s+an?|the\s+(?:same|new))\s+(?:${LOAD}\s+(?:(?:is|was|gets|once)\s+)*)?$`, "i");
/** "twice this load", "1.5 times the same load": the load solved, unless another level stands before it that is not said of this load too. */
const A_SHARE = String.raw`(?:${NUMBER_SOURCE}\s*(?:%|per\s?cent\b|times\b|[x×])|half|twice|thrice|double|triple|(?:an?|one|two|three)\s+(?:half|thirds?|quarters?|fifths?|tenths?))\s+(?:of\s+)?(?:this|the\s+same)\s+(?:applied\s+|present\s+)?${LOAD}`;
const SAME_LOAD = new RegExp(`^${A_SHARE}`, "i"), OF_THIS = new RegExp(A_SHARE, "gi");
/** Anything that may be a level of its own, in figures or in words, and the numbers that are none: a ply's, an angle's, a layup's. */
const LEVEL_NAMED = /\d|%|\b(?:per\s?cent|hundred|times|[a-z]*fold|half|halv\w+|twice|thrice|doubl\w+|tripl\w+|trebl\w+|quadrupl\w+|(?:two|three|four|five|six|seven|eight|nine|ten)|thirds?|quarters?|fifths?|tenths?|as\s+much|again|(?:rais|increas|reduc|lower|decreas)\w+)\b/i;
const NO_LEVEL = /\b(?:pl(?:y|ies)|layers?|laminas?|steps?|elements?|cases?|figures?)\s+(?:no\.?\s*|number\s+)?\d+\b|\[[^\]]*\]\s*\w*|[±+-]?\d+(?:\.\d+)?\s*(?:°|deg(?:rees?)?\b)|\b\d+\s+(?:plies|layers|laminas)\b/gi;
/** "half as much again" after any level: read as 1.5 times before the levels are, so it is looked for in the question as typed. */
const MORE_OF_IT = new RegExp(String.raw`(?:${NUMBER_SOURCE}\s*(?:%|per\s?cent)|half|(?:an?|one|two|three)\s+(?:half|thirds?|quarters?|fifths?|tenths?))\s+(?:as\s+(?:much|high)\s+(?:load\s+)?)?again\b|\bhalf\s+more\b`, "i");
function countedOn(question: string): string | null {
  const found = MORE_OF_IT.exec(question), before = found ? question.slice(0, found.index).replace(NO_LEVEL, " ") : "";
  return found && LEVEL_NAMED.test(before) ? found[0] : null;
}
/** "a hole twice as large" is the size of a hole; "a load twice as large", "and twice as large" of a load. */
const SIZE_OF = /^\s+(?:again\s+)?as\s+(?:high|big|large|hard)\b/i, OF_A_LOAD = new RegExp(String.raw`(?:${LOAD}|\b(?:at|and|or|then|by|with|if)|[,;?])\s*$`, "i");
const COUNTED_BACK = new RegExp(String.raw`(?<![\w.])(?:(?:${NUMBER_SOURCE}|two|three|four|five|ten)\s*(?:%|per\s?cent\b|times\b|[x×])|half|twice|thrice|double|triple|quadruple|(?:an?|one|two|three)\s+(?:half|thirds?|quarters?|fifths?|tenths?))(?=\s+(?:(?:of\s+)?(?:that|it|those|these|them|this(?!\s+(?:applied\s+|present\s+|same\s+)?${LOAD}))\b|(?:again\s+)?as\s+(?:much|high|big|large|hard)\b|more\b|again\b|over\b))`, "gi");
/** "if the load rises by 50%": a change, which is counted from what was named before it. */
const GOES_UP = new RegExp(String.raw`\b${CHANGED}\s+(?:(?:the|this|that|it|its|my|our)\s+)?(?:${LOAD}\s+)?(?:(?:by|with|another)\s+)*$`, "i");

/** A change counted from a load named before it, "at twice the load? And at 20% more?": more than which of them is not said. */
const MORE_AGAIN = /(?:\b(?:and|or|then|also)\b|[?.;,])\s+(?:(?:and|or|then|also|at|with|by|under|about|even)\s+)*((?:(?:\d[\d.,]*\s*(?:%|per\s?cent)|(?:an?|one|two|three)\s+(?:half|thirds?|quarters?|fifths?|tenths?)|half)\s+(?:(?:as\s+much\s+)?again|more|less|higher|lower|extra)))\b(?!\s+(?:than|of|(?:the\s+)?(?:loads?|force|pull)\b))/i;
function moreAgain(text: string): string | null {
  const found = MORE_AGAIN.exec(text), before = found ? text.slice(0, found.index) : "";
  return found && !/\b(?:more|less|higher|lower|extra)\b/i.test(before) && (oneMultiple(before) !== null || quantitiesIn(before).length) ? found[1] : null;
}

/** A number that belongs to a word of margin, "a 1.5x margin", "a reserve of 50%", "at least 50% headroom": how much strength is asked to be left,
 * and no level of the load. Which factor of safety it comes to is not said, a margin of 0.5 or a factor of 0.5, so the page asks. */
const MARGIN_WORD = String.raw`(?:margins?|reserves?|factors?|allowances?|headroom|buffers?|cushions?|leeway|slack|surplus|contingency|knock-?downs?|safety|in\s+hand|(?:to\s+)?spare|left|overload\s+capacity)`;
const AN_AMOUNT = String.raw`(?:(?<![\w./,^-])(?:${NUMBER_SOURCE}|${WORDED_SOURCE}|(?:an?|one|two|three)\s+(?:half|thirds?|quarters?|fifths?|tenths?)|one|two|three|four|five|ten)(?:\s*(?:%|per\s?cent\b|times\b|[x×](?![\w])|-?fold\b))?|\b(?:half|twice|double|triple|quadruple|two-?fold|three-?fold|a\s+(?:half|third|quarter)))`;
const A_MARGIN = new RegExp(String.raw`${AN_AMOUNT}(?:\s+as)?(?:\s+the)?(?:[\s(-]+(?!(?:the|an?|what|which|how|is|are|does|do|will|with|at|and|or|for|by|its|that|this|if|when|to|in|on|of|from|than|plies|ply|mm|kn|n|mpa)\b)[a-z]+\)?){0,3}?[\s-]+${MARGIN_WORD}\b(?!\s+(?:side|edge|end|wall|ply|hand))|\b(?:margins?|reserves?|factors?|allowances?|headroom|buffers?|cushions?|leeway|slack|surplus|contingency|knock-?downs?)(?:\s+(?:of|for)\s+safety)?[\s(:=]+(?:(?:of|is|be|being|at\s+least|at\s+minimum|no\s+less\s+than|not\s+less\s+than|not\s+below|more\s+than|above|over|about|around|roughly|minimum|equal\s+to|a|an|up\s+to|that\s+is)\s+)*${AN_AMOUNT}(?![.,]?\d)(?!\s*(?:(?:of|the|this|that|its|applied)\s+)*${LOAD})`, "i");
/** "Does it hold at 2x by 1.5x?": by how much it holds, where nothing in the sentence is changed by it. */
const BY_AMOUNT = new RegExp(String.raw`\bby\s+(?:(?:at\s+least|about|around|over|more\s+than|a\s+factor\s+of|an?)\s+)*${AN_AMOUNT}(?![.,]?\d)(?!\s*(?:an?\s+|of\s+an?\s+)?${UNIT_SOURCE}\b)`, "gi");
const IS_CHANGED = new RegExp(String.raw`\b(?:${CHANGED}|up|down|off|go(?:es|ing)?|multipl\w+|scal(?:e|es|ed|ing)|chang\w+|boost\w*|bump\w*|exceed\w*|overload\w*|more|less|higher|lower|greater|bigger|larger|smaller|divid\w+|factored|widen\w*|thicken\w*|grow\w*|shrink\w*|push\w*|add\w*|extend\w*)\b`, "i");
/** A question for a value and for nothing that holds or fails, "what is a margin of 1.5?". */
const FOR_A_VALUE = /\b(?:what|which|how|why|explain|show|tell|mean|give\s+me|list)\b/i, YES_NO = new RegExp(String.raw`(?:^|[?.!,;:]\s*|\b(?:and|or|but|so|then|if|whether)\s+)${OPENS_IT}|\b(?:if|whether)\s+(?:it|the)\b`, "i");
const HOLDS_UP = /\b(?:hold|stand|keep|held|stood|end)(?:s|ing)?\s+up\b/gi;
/** What may follow an amount that is a level of the load: the load, a word that counts from it, the end, or a word that begins something else. An
 * amount before any other word ("1.5x extra", "1.5x as strong", "a 1.5x ratio") is of that word, and is asked about. */
const AFTER_A_LEVEL = new RegExp(String.raw`^(?:\s*(?:$|[?.!,;:()/&+–—-])|\s+(?:${LOAD}|(?:extra|additional|further)\s+(?:applied\s+)?${LOAD}|(?:load|nominal|now|again|harder|enough|sufficient|increases?|rises?|reductions?|decreases?|drops?|step|jump|cut|half|twice|double|triple|one|two|three|more|less|higher|lower|greater|bigger|larger|smaller|overload\w*|above|below|over(?!head)|under|too|also|please|thanks|as\s+(?:much|high|big|large|hard|it|we|i|they|you)|first|instead|only|still|either|applied|stated|given|present|current|same|full|whole|limit|ultimate|proof|design|service|working|what\s+(?:i|we|you|it|they)|than|`
  + String.raw`the|its|this|that|these|those|it|them|my|our|your|their|an?|of|in|on|at|by|to(?!\s+(?:go|spare)\b)|from|with|without|for|under|until|till|through|per|and|or|but|then|plus|minus|while|if|when|once|because|since|so|not|do|does|did|will|would|can|could|is|are|was|were|be|being|has|have|should|shall|may|might|hold\w*|fail\w*|break\w*|surviv\w*|safe|ok|yes|no|pl(?:y|ies)|layers?|times|[x×])\b)|\s*[x×]\s*\d|\s+\d|\s*-?(?:an?\s+)?${UNIT_SOURCE}\b)`, "i");
/** An amount of the part itself, "half the resin", "at 50% span", "the half wing": the readers of another case and of a place have it. */
const OF_THE_PART = /^\s*-?\s*(?:as\s+(?!strong|good|safe|tough|sturdy|capable|resistant|sound)[a-z]+|(?:narrow|wid|thick|thin|long|short|stiff|soft|light|heavi|fin|coars|deep|tall|small|larg|bigg)er|(?:many|few|resins?|epoxy|matrix|fib(?:er|re)s?|carbon|glass|material|laminates?|lay-?ups?|stacks?|coupons?|plates?|specimens?|parts?|panels?|strips?|samples?|models?|wings?|spars?|skins?|ribs?|webs?|caps?|cores?|foam|joints?|bonds?|bolts?|holes?|semi-?span|span\w*|chord\w*|thick\w*|wid\w*|long\w*|leng\w*|height|tall\w*|deep\w*|depth|diameter|radius|area|section|grips?|tabs?|mesh|elements?|stiff\w*|modulus|way|cycles?|of\s+(?:the\s+)?way))\b/i;
const A_LEVEL = new RegExp(String.raw`(?<![\w./,^-])(?:(?:${NUMBER_SOURCE}|two|three|four|five|ten|(?:an?|one|two|three)\s+(?:half|thirds?|quarters?))\s*(?:%|per\s?cent\b|times\b|[x×](?![\w]))|(?:half|twice|double|triple|quadruple)\b)`, "gi");
/** An amount of any kind once a level is read: a level's, a share in words, "a factor two" and a bare "one and a half". */
const ANY_AMOUNT = new RegExp(String.raw`${A_LEVEL.source}|\b(?:an?|one|two|three)\s+(?:half|thirds?|quarters?|fifths?|tenths?)\b|\ba\s+factor\s+(?:of\s+)?(?:${NUMBER_SOURCE}|two|three|four|five|ten)\b`, "gi");
/** "At 2x it holds. Does it hold at ...?": a level told to have held, which is not asked about. */
const TOLD_IT_HOLDS = /^\s+(?:the\s+load\s+)?(?:it|the\s+(?:part|coupon|plate|specimen))\s+(?:already\s+)?(?:holds|held|passes|passed|survives|survived)\s*[.;!](?!\d)/i;
const OF_ITS_LOAD = new RegExp(String.raw`^\s+(?:(?:of|the|a|its|this|that|my|our)\s+)*${LOAD}\s*(?:[?.!,;]|$)`, "i");
/** An amount behind "with" and nothing else, "with 1.5x", "with at least double". */
const WITH_IT = /\b(?:with|leaving|having|keeping)\s+(?:(?:at\s+least|a|an|about|around|over|more\s+than|still|also|only|some)\s+)*$/i;
/** What joins one level to another, "at 2x and 3x", "at 2x? And 3x"; "at twice the load on 1.5x" is not joined. */
const JOINS = /[,;:?.!/&+–—-]|\b(?:and|or|to|then|but|also|even|versus|vs|until|till|through|while|if|when)\b/i;
/** An amount of what is said right after it, which the other readers have: "half of the width", "twice the thickness". */
const SAYS_WHICH = new RegExp(String.raw`^\s+(?:(?:of|the|this|that|its|my|our)\s+)+(?!(?:failure|break\w*|strengths?|allowables?|limits?|capacity|it|load\w*|need\w*)\b)[a-z]{3,}`, "i");
/** An amount of uncertainty or of confidence, "5% uncertainty", "a factor two for uncertainty", "confidence 95%". */
const SO_MUCH = String.raw`(?:\d+(?:[.,]\d+)?\s*(?:%|per\s?cent\b|times\b|[x×])?|half|twice|double|triple|(?:two|three|four|five|ten)\s+times|(?:an?|one|two|three)\s+(?:third|quarter|fifth|tenth)s?|(?:a\s+)?factor\s+(?:of\s+)?(?:two|three|\d+(?:\.\d+)?))`;
export const AMOUNT_OF_IT = new RegExp(String.raw`(?<![\w.])${SO_MUCH}\s+(?:of\s+)?(?:\w+\s+){0,2}?(?:uncertaint(?:y|ies)|confidence)\b|\b(?:uncertaint(?:y|ies)|confidence)\s+(?:\w+\s+){0,2}?${SO_MUCH}(?![\w.])`, "gi");
/** The words of a question of the result, whose uncertainty is its own, and those of a question of whether the part holds. */
const OF_THE_RESULT = /\b(?:results?|values?|numbers?|answers?|solutions?|models?|mesh\w*|analysis|calculations?|predictions?|margins?|deflections?|stress(?:es)?|strains?|accura\w*|trust\w*|rel(?:y|ied)|right|correct|sure|certain|known?|settled|converged|how|what)\b/i;
const OF_THE_PART_HOLDING = /\b(?:hold(?:s|ing)?|surviv\w*|pass(?:es)?|fail\w*|break\w*|crack\w*|snap\w*|strong|safe|ok|okay|fine|adequate|acceptable|enough|take|handle|withstand\w*|cope\w*|stand|bear|support|carry\s+(?:it|the)|give\s+(?:way|in)|make\s+it|last|intact)\b/i;
/** An amount of uncertainty the part is asked to bear, or null: only where the question asks whether the part holds, or names a load for it. */
export function uncertaintyToBear(text: string): string | null {
  const found = text.match(AMOUNT_OF_IT);
  if (!found || OF_THE_RESULT.test(text)) return null;
  const rest = text.replace(AMOUNT_OF_IT, " ");
  return OF_THE_PART_HOLDING.test(rest) || multipleIn(changesInFigures(inFigures(rest).text)) !== null || /\d\s*(?:x|×|times)(?![\w])|\b(?:twice|double|triple)\b/i.test(rest) || quantitiesIn(rest).length ? found[0].trim() : null;
}
function marginAsked(text: string, figured: string): string | null {
  if (FOR_A_VALUE.test(text) && !HOLDING.test(text) && !YES_NO.test(text)) return null;
  const bear = uncertaintyToBear(text);
  if (bear !== null) return bear;
  // an uncertainty of the result is no amount of the load or of the part
  const own = (whole: string): string => whole.replace(AMOUNT_OF_IT, (words) => "¤".repeat(words.length));
  [text, figured] = [own(text), own(figured)];
  const margin = A_MARGIN.exec(text), stated = quantitiesIn(text);
  if (margin) return margin[0].trim();
  for (const by of text.matchAll(BY_AMOUNT)) {
    const end = by.index + by[0].length;
    if (stated.some((q) => q.at < end && q.end > by.index)) continue; // "pull it by 0.9 mm" is the load
    if (!IS_CHANGED.test(text.slice(0, by.index).split(/[?.!;](?!\d)/).pop()!.replace(HOLDS_UP, ""))) return by[0].trim();
  }
  // once a level is read, an amount that was not read with it is none of it, whatever small word follows it ("with 1.5x to failure"): no answer
  // would name it, so none is given. A second one that stands only behind "with" is of no load that it names.
  const typed = changesInFigures(figured), level = multipleIn(typed), read = level && "value" in level ? [...(level.read ?? [])].sort((a, b) => a.at - b.at) : [];
  const top = level && "value" in level ? level.value : 0;
  if (read.length) for (const amount of typed.matchAll(ANY_AMOUNT)) {
    const end = amount.index + amount[0].length, after = typed.slice(end), before = typed.slice(0, amount.index), mine = read.find((one) => one.at < end && one.end > amount.index);
    if (OF_THE_PART.test(after) || TOLD_IT_HOLDS.test(after) || quantitiesIn(typed).some((q) => q.at < end && q.end > amount.index)) continue;
    if (!mine && read.some((one) => one.at >= end && /^\s*(?:of\s+)?$/.test(typed.slice(end, one.at)))) continue; // "three times half the load" is of another case
    // "at 1.5x, 2x and 2.2x": one of a row of levels, or one more share of the load, under the largest,
    // which is the one answered
    const next = read.find((one) => one.at >= end && /^\s*(?:,\s*(?:and|or)|,|and|or)\s+(?:at\s+)?$/i.test(typed.slice(end, one.at))) ?? OF_ITS_LOAD.test(after), alone = next ? oneMultiple(amount[0]) : null;
    if (!mine && alone && "value" in alone && alone.value <= top) continue;
    const beside = !mine ? !SAYS_WHICH.test(after) : mine !== read[0] && amount.index <= mine.at + 1 && !NAMES_LOAD.test(after) && !OF_ITS_LOAD.test(after) && !SAYS_LOAD.test(typed.slice(mine.at, mine.end))
      && ((WITH_IT.test(before) && !WITH_IT.test(typed.slice(0, read[0].at))) || !JOINS.test(typed.slice(read[read.indexOf(mine) - 1].end, mine.at)));
    if (beside) return `${amount[0]}${/^(?:\s+[\w-]+){0,2}/.exec(after)![0]}`.trim();
  }
  // a number said with a half stands in figures by now, "one and a half million"
  const loads = quantitiesIn(figured);
  for (const amount of figured.matchAll(A_LEVEL)) {
    const after = figured.slice(amount.index + amount[0].length);
    if (!AFTER_A_LEVEL.test(after) && !OF_THE_PART.test(after) && !loads.some((q) => q.at < amount.index + amount[0].length && q.end > amount.index)) return `${amount[0]}${/^\s*(?:as\s+)?[\w-]*/.exec(after)![0]}`.trim();
  }
  return null;
}

/** An amount that is how far a load may be off, "the load ± 5 kN", "5 kN either way", with the amount written "¤". */
const OFF = loadOffBy("¤");
/** What says so stands beside the amount: only so many characters round it are read, so that a table of loads is not read whole for each of its numbers. */
const NEAR = 240;
/** `pageReads` is for a page that reads a change of the load, a second load and a margin by itself, and asks back in its own words (`levelNamed`). */
function levelOf(question: string, pageReads: boolean): AskedLevel {
  const factor = factorOf(question), figures = inFigures(factor.rest), rest = figures.text;
  const found = multipleIn(changesInFigures(rest)), times = found && "value" in found ? found.value : null, stated = quantitiesIn(rest);
  // "raise the load by 5 kN" states no load: 5 kN is what is added to one (`lib/load-change.ts`)
  const steady = unitsInFigures(rest).replace(HOLDS_UP, (words) => "-".repeat(words.length)); // the "up" of "hold up" raises no load
  const changes = stated.map((q) => (pageReads ? null : changeOfLoad(steady, q.at, q.end))), quantities = stated.filter((_, i) => changes[i] === null), i = changes.findIndex((sign) => sign !== null);
  const off = stated.map((q) => OFF(`${steady.slice(Math.max(0, q.at - NEAR), q.at)}¤${steady.slice(q.end, q.end + NEAR)}`)), share = pageReads ? shareOffBy(steady) : null, out = off.find((o) => o?.sure);
  const changed = pageReads ? share?.phrase ?? out?.phrase.replace("¤", stated[off.indexOf(out)].words) ?? null : i < 0 ? null : off[i] ? `± ${stated[i].words}` : `${stated[i].words} ${changes[i]! > 0 ? "more" : "less"}`;
  const left = figures.mixed.find((value) => !same(value, times ?? NaN) && !stated.some((q) => same(q.value, value)) && LEFT_OF_LOAD(value).test(rest) && !OF_A_RATIO.test(rest.slice(0, LEFT_OF_LOAD(value).exec(rest)!.index)));
  const unread = changed ?? factor.unread ?? figures.unread ?? (pageReads ? null : marginAsked(factor.rest, rest)) ?? (found && "unread" in found ? found.unread : left !== undefined ? print(left) : found && !pageReads ? moreAgain(rest) ?? countedOn(question) ?? secondLoad(changesInFigures(rest), factor.safety !== null) : null);
  const of = /\bultimate\b(?!\s+(?:strength|stress|tensile))/i.test(rest) ? "ultimate" : /\bproof\b/i.test(rest) ? "proof" : /\blimit\s+loads?\b|\bthe\s+limit\b/i.test(rest) ? "limit" : null;
  const held = factor.safety;
  const words = [...(times !== null ? [`${print(times)} × the ${of ? `${of} ` : ""}load`] : of ? [`the ${of} load`] : []), ...(held !== null ? [`a factor of safety of ${print(held)}`] : [])];
  if (unread !== null) return { times: held ?? 1, of, quantities, safety: held, words: `“${unread}”`, unread, ...(changed ? { change: true as const } : {}) };
  const also = found && "value" in found && found.also !== undefined ? { also: found.also * (held ?? 1) } : {};
  return { times: (times ?? 1) * (held ?? 1), ...also, of, quantities, safety: held, words: words.length ? words.join(" and ") : null, unread: null };
}

/** The level a question names. One answer asks it many times. */
export const askedLevel = readOnce(levelOf, (level) => ({ ...level, quantities: [...level.quantities] }));

/** The level as the repair page takes it. It works a changed load from the load held and names two loads itself (`lib/repair-level.ts`, ADR-0136
 * amendment 15), so neither makes the level unread here. */
export const levelNamed = (question: string): AskedLevel => askedLevel(question, true);

/** Whether a question names a level of its own: a multiple, a factor of safety or a load with its unit. */
export const namesLevel = (level: AskedLevel): boolean => level.words !== null || level.quantities.length > 0;

const NAMES_A_FACTOR = new RegExp(`${SAFETY_NAME}|\\b${MARGIN_WORD}\\b`, "i");
/** What a page asks where the multiple of a question is not read as one number, or null where it is. */
export const askForNumber = (level: AskedLevel): string | null => (level.unread === null ? null
  : level.change ? `“${level.unread}” is ${/ (?:more|less)$/.test(level.unread) ? "a change of the load" : "how far the load may be off"}. Give the load it comes to${level.unread.includes("%") ? "" : ", such as 12 kN"}, or the multiple of it, such as 1.2 times the load.`
  : NAMES_A_FACTOR.test(level.unread) ? `Which factor of safety do you mean by “${level.unread}”? Give one number, such as a factor of safety of 2.`
  : `Which load do you mean by “${level.unread}”? Give it in figures, such as 2.5 times the load or a factor of safety of 2.5.`);

/** Two values one as good as the other, as an engineer types them back: within half a percent. */
const same = (a: number, b: number): boolean => Math.abs(a - b) <= 0.005 * Math.max(Math.abs(a), Math.abs(b));

/** The level a question names as a multiple of the load a result is solved at: a load stated is compared with the result's own of the
 * same kind (`applied`, in the dimension's base unit; one load, or several of one size). Null where it cannot be: a load of another
 * kind, one load named of several, or two. Every load of the result stated back is the result's own level. `together` says the values are
 * one state's, which grow together (a displacement and its reaction); separate loads are not, so one of them named is no level. */
export function multipleOf(level: AskedLevel, applied: readonly { dimension: Dimension; base: number }[], together = true): number | null {
  if (level.unread !== null) return null;
  if (!level.quantities.length) return level.times;
  const matches = (q: Quantity) => applied.some((a) => a.dimension === q.dimension && same(a.base, q.base));
  if (level.quantities.every(matches)) return level.times;
  if (level.quantities.length > 1) return null;
  const [asked] = level.quantities;
  const own = applied.filter((a) => a.dimension === asked.dimension && a.base > 0);
  if (!own.length || !(together ? own : applied).every((a) => a.dimension === asked.dimension && same(a.base, own[0].base))) return null;
  return own[0].base > 0 ? (asked.base / own[0].base) * level.times : null;
}

/** The level in the words of the question: "50 kN", "2 × the load", "50 kN with a factor of safety of 1.5". */
export function levelWords(level: AskedLevel): string {
  const loads = level.quantities.map((q) => q.words).join(" and ");
  return loads && level.words ? `${loads} with ${level.words}` : loads || level.words || "the applied load";
}
