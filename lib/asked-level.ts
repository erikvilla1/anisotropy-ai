/** The level a question of a verdict names: "does it hold at 50 kN?", "at twice the load?", "with a safety factor of 1.5?", "at limit
 * load?". A result is solved at one load, and its Yes or No is that load's; a question that names another level is answered at that
 * level or gets no Yes and no No. The page compares what the result already holds and computes no result. */
import { NUMBER_SOURCE, readNumber } from "./numbers";

/** What a unit measures, as far as a load or a movement is stated in one. */
export type Dimension = "force" | "running load" | "pressure" | "moment" | "running moment" | "acceleration" | "length" | "mass";
export type Quantity = { value: number; unit: string; dimension: Dimension; /** The value in N, N/mm, kPa, N·mm, N, m/s², mm or kg. */ base: number; words: string; /** Where in the text it is written. */ at: number };
export type AskedLevel = {
  /** The multiple of a load the question names, its factor of safety in it; 1 where it names none. */
  times: number;
  /** The load the multiple is of, where the question says: a wing's limit, proof or ultimate load. */
  of: "limit" | "proof" | "ultimate" | null;
  /** Every load, or movement, the question states with a unit. */
  quantities: Quantity[];
  /** The factor of safety stated, which `times` holds too. */
  safety: number | null;
  /** The multiple as said back: "2 × the load", or "a factor of safety of 1.5"; null where none is named. */
  words: string | null;
};

const LBF = 4.4482216152605;
const G = 9.80665;
/** Units by their words in lower case, spaces and dots taken out: what they measure and their size in the dimension's base unit. */
const UNITS: Record<string, [string, Dimension, number]> = {
  n: ["N", "force", 1], newton: ["N", "force", 1], newtons: ["N", "force", 1], kn: ["kN", "force", 1e3], mn: ["MN", "force", 1e6],
  lbf: ["lbf", "force", LBF], lb: ["lbf", "force", LBF], lbs: ["lbf", "force", LBF], pounds: ["lbf", "force", LBF],
  kip: ["kip", "force", LBF * 1e3], kips: ["kip", "force", LBF * 1e3], kgf: ["kgf", "force", G],
  "n/mm": ["N/mm", "running load", 1], "n/m": ["N/m", "running load", 1e-3], "kn/m": ["kN/m", "running load", 1], "kn/mm": ["kN/mm", "running load", 1e3],
  "lbf/in": ["lbf/in", "running load", LBF / 25.4], "lb/in": ["lbf/in", "running load", LBF / 25.4], "lbs/in": ["lbf/in", "running load", LBF / 25.4],
  pli: ["lbf/in", "running load", LBF / 25.4], "kip/in": ["kip/in", "running load", LBF * 1e3 / 25.4], "kips/in": ["kip/in", "running load", LBF * 1e3 / 25.4],
  pa: ["Pa", "pressure", 1e-3], kpa: ["kPa", "pressure", 1], mpa: ["MPa", "pressure", 1e3], gpa: ["GPa", "pressure", 1e6], psi: ["psi", "pressure", 6.894757293168361],
  ksi: ["ksi", "pressure", 6894.757293168361], bar: ["bar", "pressure", 100], mbar: ["mbar", "pressure", 0.1], atm: ["atm", "pressure", 101.325],
  "n/mm2": ["N/mm²", "pressure", 1e3], "kn/m2": ["kN/m²", "pressure", 1], "n/m2": ["N/m²", "pressure", 1e-3], "kn/mm2": ["kN/mm²", "pressure", 1e6], psf: ["psf", "pressure", 0.04788025898],
  nm: ["N·m", "moment", 1e3], nmm: ["N·mm", "moment", 1], knm: ["kN·m", "moment", 1e6], knmm: ["kN·mm", "moment", 1e3],
  lbfin: ["lbf·in", "moment", LBF * 25.4], lbin: ["lbf·in", "moment", LBF * 25.4], inlbf: ["lbf·in", "moment", LBF * 25.4], inlb: ["lbf·in", "moment", LBF * 25.4],
  lbfft: ["lbf·ft", "moment", LBF * 304.8], lbft: ["lbf·ft", "moment", LBF * 304.8], ftlbf: ["lbf·ft", "moment", LBF * 304.8], ftlb: ["lbf·ft", "moment", LBF * 304.8],
  "nmm/mm": ["N·mm/mm", "running moment", 1], "nm/m": ["N·m/m", "running moment", 1],
  g: ["g", "acceleration", G], gs: ["g", "acceleration", G], "m/s2": ["m/s²", "acceleration", 1],
  mm: ["mm", "length", 1], cm: ["cm", "length", 10], m: ["m", "length", 1e3], in: ["in", "length", 25.4], inch: ["in", "length", 25.4], inches: ["in", "length", 25.4],
  kg: ["kg", "mass", 1],
};
const J = "[\\s·.*-]?"; // what joins the two units of a moment
const UNIT_SOURCE = String.raw`(?:k?n${J}mm\/mm|n${J}m\/m|k?n\/mm(?:\^?2|²)|k?n\/m(?:\^?2|²)|m\/s(?:\^?2|²)|k?n\/m{1,2}|(?:kips?|lbf?s?|lbs)\/in(?:ch)?|k?n[·.*-]?mm?|lbf?${J}(?:in|ft)|(?:in|ft)${J}lbf?|`
  + String.raw`k?n|mn|newtons?|lbf|lbs?|pounds|kips?|kgf|kg|pli|[kmg]?pa|psi|ksi|psf|m?bar|atm|g['’]?s?|mm|cm|m|inch(?:es)?|in)(?![\w/²·^])`;
const QUANTITY = new RegExp(String.raw`(?<![\w./,^-])(${NUMBER_SOURCE})\s*-?(${UNIT_SOURCE})`, "gi");

/** A unit as written, by `UNITS`; undefined where it is not one of a load or a movement. */
export function unitOf(written: string): [string, Dimension, number] | undefined {
  if (written === "mN" || written === "mPa") return undefined;
  return UNITS[written.toLowerCase().replace(/²|\^2/g, "2").replace(/inch$/, "in").replace(/[\s·.*'’-]/g, "")];
}

// a length is a level only as a movement: "at 2 mm", "pulled 2 mm", never a place or a size ("50 mm from the root", "a 10 mm hole")
const MOVED = /(?:\b(?:at|to|under|pull(?:ed)?(?:\s+by)?|stretch(?:ed)?(?:\s+by)?|displace(?:d)?(?:\s+by)?|displacement\s+of|travel\s+of|extension\s+of)\s+(?:an?\s+)?)$/i;
const PLACED = /^\s*(?:from|off|away|above|below|along|across|in(?:to|side)?|out|outboard|inboard|deep|thick|wide|long|tall|high|diameter|radius|hole|plate|ply|plies|steps?|mesh|elements?)\b/i;
// a mass is a level only as a weight borne: "hold 50 kg"
const BORNE = /\b(?:hold|carry|take|bear|support|withstand|at|under|with)\s+(?:an?\s+)?$/i;

const COUNTS: Record<string, number> = { a: 1, an: 1, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
const PARTS: Record<string, number> = { half: 2, halve: 2, third: 3, quarter: 4, fourth: 4, fifth: 5, sixth: 6, seventh: 7, eighth: 8, ninth: 9, tenth: 10 };
const COUNT = "(?:one|two|three|four|five|six|seven|eight|nine|ten)", PART = "(?:half|halves|third|quarter|fourth|fifth|sixth|seventh|eighth|ninth|tenth)s?";
const SHARE_IN_WORDS = String.raw`(?:(?:${COUNT}|\d+)\s+and\s+(?:an?|${COUNT})[\s-]+${PART}|(?:an?|${COUNT})[\s-]+${PART}|half)`;
/** The value of a number or a share in words: "one and a half", "two thirds", "half", "three". */
function inWords(written: string): number {
  const words = written.toLowerCase().split(/[\s-]+/).filter((w) => w !== "and");
  const count = (w: string) => COUNTS[w] ?? Number(w), part = (w: string) => 1 / PARTS[w.replace(/s$/, "")];
  if (words.length === 3) return count(words[0]) + count(words[1]) * part(words[2]);
  return words.length === 2 ? count(words[0]) * part(words[1]) : PARTS[words[0]] ? part(words[0]) : count(words[0]);
}
const figure = (value: number): string => String(Number(value.toFixed(4)));

const UNIT_WORDS: [RegExp, string][] = [[/^millimet(?:er|re)s?$/i, "mm"], [/^centimet(?:er|re)s?$/i, "cm"], [/^kilonewtons?$/i, "kN"]];
const IN_WORDS = new RegExp(String.raw`(?<![\w./-])(?:(${SHARE_IN_WORDS}|${COUNT})[\s-]+(?:of\s+)?(?:an?\s+)?)?\b(millimet(?:er|re)s?|centimet(?:er|re)s?|kilonewtons?|newtons?|mm|cm|kn|kips?|inch(?:es)?)\b(?!\s*\/)`, "gi");
/** The text with a load or a movement written in words put in figures ("half a millimetre" is "0.5 mm"), as long as before, so a place in
 * it is the same place in the text as typed. */
export const inFigures = (text: string): string => text.replace(IN_WORDS, (whole, said: string | undefined, unit: string) =>
  `${said ? `${figure(inWords(said))} ` : ""}${UNIT_WORDS.find(([word]) => word.test(unit))?.[1] ?? unit}`.padEnd(whole.length));

/** Every load, or movement, a text states with a unit, in the order written. */
export function quantitiesIn(typed: string): Quantity[] {
  const text = inFigures(typed), found: Quantity[] = [];
  for (const m of text.matchAll(QUANTITY)) {
    const value = readNumber(m[1]), unit = unitOf(m[2]);
    if (!unit || !Number.isFinite(value)) continue;
    const before = text.slice(0, m.index), after = text.slice(m.index + m[0].length);
    if (unit[1] === "length" && !(MOVED.test(before) && !PLACED.test(after))) continue;
    if ((unit[1] === "mass" || unit[0] === "g") && !BORNE.test(before)) continue;
    found.push({ value, unit: unit[0], dimension: unit[1], base: value * unit[2], words: `${m[1].trim()} ${unit[0]}`, at: m.index });
  }
  return found;
}

const WORDS: Record<string, number> = { half: 0.5, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
const LOAD = String.raw`(?:(?:applied|stated|present|current|design|given|same|limit|proof|ultimate|total|service|working|operating)\s+)*(?:loads?|loading|pressure|force|pull|push|tension|compression|displacement|moment|limit|ultimate|proof)\b`;
const OF_IT = String.raw`(?=\s*(?:(?:as\s+much|as\s+high|as\s+big|as\s+hard|the|this|that|its|my|our|of\s+the|of\s+this|of\s+that|of)\s+)*(?:${LOAD}|as\s+much\b|(?:that|this|it|now)\s*(?:[?.!,;]|$)|[?.!,;]|$))`;
const TIMES = new RegExp(String.raw`(?<![\w./,^-])(${NUMBER_SOURCE}|half|one|two|three|four|five|six|seven|eight|nine|ten)\s*(?:times\b|[x×](?!\s*\d))${OF_IT}`, "i");
const ONCE_WORD = new RegExp(String.raw`(?<!\bby\s)\b(twice|thrice|half|a\s+quarter(?:\s+of)?|doubl(?:e|ed|es|ing)|tripl(?:e|ed|es|ing)|quadrupl(?:e|ed|es|ing)|halv(?:e|ed|es|ing))\b${OF_IT}`, "i");
const TURNED = new RegExp(String.raw`\b${LOAD}\s+(?:(?:is|was|were|are|gets?|goes|be)\s+)?(doubled|tripled|quadrupled|halved|doubles|triples)\b`, "i");
const SHARE = new RegExp(String.raw`(?<![\w./,^-])(${NUMBER_SOURCE})\s*(?:%|per\s?cent\b)\s*(?:of\s+(?:the\s+|this\s+|that\s+|its\s+)?${LOAD}|(more|higher|greater|extra|additional|over(?:load)?|above|less|lower|below|under)\b)`, "i");
const SAFETY = new RegExp(String.raw`\b(?:factors?\s+of\s+safety|safety\s+factors?|f\.?o\.?s\.?|fs|sf)\s*(?:of|=|is|:|at)?\s*(${NUMBER_SOURCE})(?![\w%])|(?<![\w./,^-])(${NUMBER_SOURCE})\s+(?:as\s+)?(?:the\s+|a\s+)?(?:factor\s+of\s+safety|safety\s+factor)\b`, "i");

const AMOUNT = String.raw`(?:${SHARE_IN_WORDS}|${NUMBER_SOURCE}\s*(?:%|per\s?cent\b))`, UP = String.raw`(?:up|increas\w+|rais\w+|grow\w*|ris\w+|higher|greater|bigger|larger|more)`, DOWN = String.raw`(?:down|decreas\w+|reduc\w+|lower\w*|cut|drop\w*|fall\w*|less|smaller)`;
const percent = (amount: string): string => /%|cent/i.test(amount) ? amount.replace(/\s*(?:%|per\s?cent)/i, "%") : `${figure(100 * inWords(amount))}%`;
const BY = new RegExp(String.raw`(\b${LOAD}\s+(?:\w+\s+){0,3}?|\b)(${UP}|${DOWN})\s+((?:the\s+|this\s+|that\s+|its\s+)?${LOAD}\s+)?by\s+(${AMOUNT})(?!\s*(?:mm|k?n)\b)`, "gi"), RISES = new RegExp(`^${UP}$`, "i");
const AGAIN = new RegExp(String.raw`(?<![\w./-])(${SHARE_IN_WORDS})\s+(?:as\s+(?:much|big|high|hard)(?:\s+${LOAD})?\s+again|again\s+as\s+(?:much|big|high|hard))\b`, "gi");
const MORE = new RegExp(String.raw`(?<![\w./-])(${SHARE_IN_WORDS})\s+(?:of\s+)?(?=(?:more|higher|greater|extra|additional|less|lower)\s*(?:${LOAD}|than\b|[?.!,;]|$))`, "gi");
const SAYS_LOAD = new RegExp(String.raw`\b${LOAD}`, "i"), SHARE_OF = new RegExp(String.raw`(?<![\w./-]|\bby\s)(${SHARE_IN_WORDS})(?:\s+(?:times|of))?${OF_IT}`, "gi");
const FIGURE_OF = new RegExp(String.raw`(?<![\w./,^-])(\d*\.\d+|\d+\s*\/\s*\d+|[½¼¾⅓⅔⅛⅜⅝⅞])\s+(?:of\s+)?(?=(?:the\s+|this\s+|that\s+|its\s+)?${LOAD})`, "gi");
/** The text with a share of the load, or a change of it, put as "0.6667 times the load" or "33.33% more". */
const sharesInFigures = (text: string): string => text
  .replace(BY, (whole, before: string, way: string, after: string | undefined, amount: string) => before || after ? `${before}${percent(amount)} ${RISES.test(way) ? "more" : "less"}` : whole)
  .replace(AGAIN, (_, amount: string) => `${percent(amount)} more`).replace(MORE, (_, amount: string) => `${percent(amount)} `)
  .replace(SHARE_OF, (whole, amount: string, at: number, all: string) => SAYS_LOAD.test(all) || /\b(?:as|this|that|it|now)\b/i.test(all.slice(at + whole.length)) ? `${figure(inWords(amount))} times` : whole).replace(FIGURE_OF, "$1 times ");

function timesOf(typed: string): number | null {
  const text = sharesInFigures(typed);
  const times = TIMES.exec(text);
  if (times) return WORDS[times[1].toLowerCase()] ?? readNumber(times[1]);
  const once = (ONCE_WORD.exec(text)?.[1] ?? TURNED.exec(text)?.[1])?.toLowerCase();
  if (once) return /^(?:twice|doubl)/.test(once) ? 2 : /^(?:thrice|tripl)/.test(once) ? 3 : /^quadr/.test(once) ? 4 : /quarter/.test(once) ? 0.25 : 0.5;
  const share = SHARE.exec(text);
  if (!share) return null;
  const part = readNumber(share[1]) / 100, side = share[2]?.toLowerCase();
  return !side ? part : /^(?:less|lower|below|under)$/.test(side) ? 1 - part : 1 + part;
}

const print = (value: number): string => String(Number(value.toPrecision(4)));

/** The level a question names; `times` 1, no quantity and no words where it names none. */
export function askedLevel(text: string): AskedLevel {
  const safe = SAFETY.exec(text);
  const safety = safe ? readNumber(safe[1] ?? safe[2]) : null;
  const rest = safe ? text.replace(safe[0], " ") : text;
  const times = timesOf(rest);
  const of = /\bultimate\b(?!\s+(?:strength|stress|tensile))/i.test(rest) ? "ultimate" : /\bproof\b/i.test(rest) ? "proof" : /\blimit\s+loads?\b|\bthe\s+limit\b/i.test(rest) ? "limit" : null;
  const held = safety !== null && safety > 0 ? safety : null;
  const words = [...(times !== null ? [`${print(times)} × the ${of ? `${of} ` : ""}load`] : of ? [`the ${of} load`] : []), ...(held !== null ? [`a factor of safety of ${print(held)}`] : [])];
  return { times: (times ?? 1) * (held ?? 1), of, quantities: quantitiesIn(rest), safety: held, words: words.length ? words.join(" and ") : null };
}

/** Whether a question names a level of its own: a multiple, a factor of safety or a load with its unit. */
export const namesLevel = (level: AskedLevel): boolean => level.words !== null || level.quantities.length > 0;

/** Two values one as good as the other, as an engineer types them back: within half a percent. */
const same = (a: number, b: number): boolean => Math.abs(a - b) <= 0.005 * Math.max(Math.abs(a), Math.abs(b));

/** The level a question names as a multiple of the load a result is solved at: a load stated is compared with the result's own of the
 * same kind (`applied`, in the dimension's base unit; one load, or several of one size). Null where it cannot be: a load of another
 * kind, one load named of several, or two. Every load of the result stated back is the result's own level. `together` says the values are
 * one state's, which grow together (a displacement and its reaction); separate loads are not, so one of them named is no level. */
export function multipleOf(level: AskedLevel, applied: readonly { dimension: Dimension; base: number }[], together = true): number | null {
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
