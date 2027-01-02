/** The one reader of the case a question names (ADR-0099 amendment 18): another size, layup, material, load, temperature or arrangement than
 * the result on the page was worked with, in digits or in words. Each page gives it what its own result holds (`HeldCase`); a value stated
 * back as the result has it is no other case. The coupon's chat uses it through `lib/other-case.ts`, the wing's through
 * `lib/wing-other-case.ts`. Pure: it reads words and computes no result. */
import { askedLevel, unitOf, type Dimension } from "./asked-level";
import { LAYUP_ENDS } from "./layup-notation";
import { NUMBER_SOURCE, readNumber } from "./numbers";

/** A size a page's result holds: the words that name it before its value (`noun`) and after it (`after`), its units by their size in one
 * base unit, the unit a bare number is in (`own`), and what the result has (`now`, in the base unit; any of them is the result's own). */
export type HeldSize = {
  name: string; noun: string; after: string; units: Record<string, number>; own: string; now: number[]; words: string | null;
  /** Whether a number with no unit beside these words is this size. */
  bare?: RegExp; /** The change as a request, "#" for the value. */ say?: string | null;
  /** A number with one of its units is this size with no word beside it ("at 6 g"). */
  alone?: boolean;
  /** Whether the result has a value that is not in `now`, in the base unit: an element size the mesh solved stands for. */
  fits?: (value: number) => boolean;
};
export type Put = (name: string, now: string | null, ask: string | null) => void;
/** What a page's result was worked with, as far as the page holds it. What is not held is never taken as the same. */
export type HeldCase = {
  sizes: HeldSize[];
  /** The laminates the result has, whole, for the part asked about, and how they are said; `plies` reads one as written. */
  layups: number[][]; layupWords: string | null; plies: (written: string) => number[] | null; layupAsk?: (written: string) => string;
  /** A material of the page's own list the question names, and whether it is the result's; null where it names none. */
  material: (text: string) => { name: string; same: boolean; ask: string | null } | null;
  materialWords: string | null;
  /** The loads the result was worked at; null where the page's answer compares a load named with its own. */
  loads: { dimension: Dimension; base: number }[] | null;
  /** The question is one of failure, whose answer compares a load named. */
  fails: boolean;
  /** The question speaks of the result's own numbers, as one of why or of the working does: a load in it is no other case. */
  own?: boolean;
  /** Anything else the page reads in the words left. */
  also?: (rest: string, put: Put) => void;
  /** Every number and every change in words counts, save these: the phrases with a number that name no case ("case 6", "at 40 % span"), and
   * the names of the materials the result has. For a page whose answers are all read by its own patterns. */
  strict?: { plain: RegExp[]; materials: string[]; /** What stands where a phrase was read, so words on its two sides are not read as one; a space where not given. */ gap?: string };
};
/** `named`: what the question names and the result does not have; `held`: the same of the result, where known; `ask`: the change as a
 * request with a run, where the page can word it. */
export type OtherCase = { /** Asked beside a plate or an imported model. */ plate?: boolean; named: string[]; held: string[]; ask: string | null;
  /** The words that could not be read as part of a question of the case solved, where nothing else names another one. */ unread?: string[];
  /** What the setup on the page says that was not run; the same list as `named` where the question asks only of that ("does it hold now?"). */ waiting?: string[];
  /** What a message stated and the setup did not take ("hole diameter"); the same list as `named` where the question asks only of that. */ refused?: string[] };

export const LENGTH_MM: Record<string, number> = { mm: 1, millimeters: 1, millimetres: 1, cm: 10, m: 1000, in: 25.4, inch: 25.4, inches: 25.4 };
export const NUMBER_UNIT = (units: Record<string, number>): string =>
  String.raw`(${NUMBER_SOURCE})\s*-?\s*(${Object.keys(units).sort((a, b) => b.length - a.length).map((u) => u.replace(/[/^.]/g, "\\$&")).join("|")})?(?![\w/])`;
export const IS = String.raw`(?:\s+(?:of|is|was|were|are|be|being|becomes?|equals?|to|about|only|just|exactly|at)|\s*[=:])*\s*`;
export const same = (a: number, b: number): boolean => Math.abs(a - b) <= 0.005 * Math.max(Math.abs(a), Math.abs(b));
export const alike = (a: number[], b: number[]): boolean => a.length === b.length && a.every((v, i) => ((v - b[i]) % 180 + 180) % 180 === 0);
export const listed = (parts: string[]): string => parts.length < 2 ? parts.join("") : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}`;
/** Words that ask of the setup as it stands after a change: "does it hold now?", "with the new width", "does it still hold?". */
const NOW_ASKED = /\b(?:now|still|new|changed?|changes|updated?|modified|modifications?|edit(?:ed)?|current(?:ly)?|latest|any\s?more|this\s+time|then|(?:with|like|after|for)\s+(?:that|this|it|those|these)|as\s+(?:typed|set(?:\s+up)?|it\s+(?:is|stands)))\b(?!\s+(?:result|run|answer|solve)\b)/i;
export const asksOfNow = (text: string): boolean => NOW_ASKED.test(text);
/** A comparison of the answer with a number ("is it above 10 kN?") names no load of its own. */
const COMPARED = /\b(?:above|over|more\s+than|greater\s+than|higher\s+than|exceed\w*|beyond|below|less\s+than|lower\s+than|reach\w*)\s+[-−]?\d/i;
/** "if" as "whether" ("tell me if it holds"), and a condition that is only the answer's own verdict ("if it fails, where?"). */
const WHETHER = /\b(?:tell\s+me|see|know|check|ask|wonder(?:ing)?|sure|say|show\s+me)\s+if\b/i;
const VERDICT = /^\s*(?:it|this|that|the\s+\w+|any\s+ply|ply\s+\d+|so|not|any|possible)?\s*(?:does(?:n't)?|will|is|was|not)*\s*(?:fails?|failed|failing|breaks?|holds?|cracks?|passes|safe|ok|so|not|any|possible)?\s*[,?.!]*\s*(?=$|[,;]|\b(?:which|what|where|when|how|why|at)\b)/i;
const CONDITION = /\b(?:if|suppos(?:e|ing)|assum(?:e|ing)|imagin(?:e|ing))\b(.*)$/i;
/** A size, a stiffness or a share changed in words, with no value to compare. */
const RESIZED = /\b(?:narrower|wider|longer|shorter|thicker|thinner|stiffer|(?:half|twice|double|triple)\s+(?:as\s+|the\s+|its\s+)?(?:wide|long|thick|width|length|thickness)|(?:width|length|thickness|hole|span)\s+(?:is\s+|was\s+|were\s+)?(?:halved|doubled|tripled))\b/i;
const OTHER_MATERIAL = /\b(?:made\s+(?:of|from|in|out\s+of)|with|in|for|of|from|were|was|using)\s+(?:an?\s+)?(alumini?um|steel|titanium|(?:[es]-?)?glass(?:\s*\/\s*epoxy)?|kevlar|aramid|flax|boron)\b/i;
/** The pull stated with the coupon between ("pull it 2 mm"), which the reader of levels leaves alone. */
const PULLED = new RegExp(String.raw`\b(?:pull|stretch|load|push)(?:ed|ing)?\s+(?:it|this|the\s+\w+)\s+(?:by\s+|to\s+|with\s+|at\s+)?(${NUMBER_SOURCE})\s*-?(mm|cm|in(?:ch(?:es)?)?|k?N|lbf?)\b`, "i");
/** Another case said with no value: something in another's place, or taken away, or the air it is in. */
const REPLACED = /\b(?:instead|rather\s+than|in\s+place\s+of)\b|\bwithout\s+(?:the\s+|any\s+|its\s+)?(?:tabs?|hole|notch|grips?|bevel)\b|\b(?:hot|cold|wet|humid)\b(?!\s*(?:spot|zone))/i;
const HOT = /(?:-|−)?\d+(?:\.\d+)?\s*(?:°\s*[CF]\b|degrees?\s+(?:C\b|F\b|celsius|fahrenheit)|℃|℉)/;


// ------------------------------------------------------------------------------------- a page that answers by its own patterns alone

/** A number beside a size's words that is of something else: "the hole at 100 N/mm". */
const OTHER_UNIT = /^\s*-?\s*(?:%|°|k?n\b|lbf?\b|[kmg]?pa\b|[km]?si\b|psi\b|g\b|degrees?\b|plies\b|ply\b|steps?\b|times\b|x\b)/i;
const COUNTS: Record<string, number> = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12, fifteen: 15, sixteen: 16, twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, eighty: 80, hundred: 100 };
const UNIT_WORDS = String.raw`(?:mm|cm|m|in|ft|g|gs|kn|n|lbs?|lbf|kg|kt|mph|°|millimet(?:er|re)s?|centimet(?:er|re)s?|met(?:er|re)s?|inch(?:es)?|foot|feet|newtons?|pounds?|kilograms?|kilos?|knots?|degrees?|percent|per\s+cent|times|plies|ply|layers?|steps?|ribs?|spars?|webs?|bolts?|laps?)\b`;
const COUNTED = new RegExp(String.raw`\b(${Object.keys(COUNTS).join("|")})(?=[\s-]+${UNIT_WORDS})`, "gi");
const LEFT = new RegExp(String.raw`(?<![\w./])[-+−±]?\s*(${NUMBER_SOURCE})(?!(?:st|nd|rd|th|d)\b)\s*-?\s*(%|[a-z°µ]+(?:\/[a-z]+²?)?)?`, "i");
const LEFT_UNIT = /^(?:%|°[cf]?|mm|cm|m|in|inch(?:es)?|ft|feet|foot|met(?:er|re)s?|k?n|lbf?s?|pounds?|kg|g|m\/s|km\/h|kt|knots?|mph|ft\/s|k?n\/m{1,2}|lbf?\/in|[kmg]?pa|psi|[km]si|degrees?|plies|ply|layers?|steps?|ribs?|spars?|times|x)$/i;
/** A material by its maker's code, alone or fibre and resin: "T300/5208", "AS4/3501-6", "EA 9394". */
const CODE = /\b(?!d\d{4}\b)(?:[a-z]{1,4}-?\d{3,4}[a-z]{0,2}|as4c?|im\d{1,2}|ims\d{2}|m\d{2}j|(?:ea|fm|af|fms?|redux)\s?\d{2,4})(?:\s*\/\s*[a-z]*[\d][\w-]*)?(?!\s*(?:(?:mm|n|m|g)\b|%))\b|\b\d{4}(?:-\d+)?\s*\/\s*[a-z]+\s?\d{2,4}\b/gi;
const STUFF = /\b(alumini?um|steel|titanium|magnesium|(?:[es]-?)?glass|fib(?:er|re)glass|carbon|kevlar|aramid|flax|boron|balsa|nomex|plywood|wood(?:en)?)\b/gi;
/** A change said with no value: more or less of something, something in another's place, taken away or put in, or the air it is in. */
export const CHANGED = new RegExp([
  /\b(?:thicker|thinner|longer|shorter|wider|narrower|deeper|shallower|taller|heavier|lighter|stiffer|softer|faster|slower)\b(?!\s+than\s+the\b)/.source,
  /\b(?:bigger|larger|smaller|higher|lower|greater|more|fewer|less|extra|additional)\s+(?:loads?|weight|speed|span|chord|core|plies|ply|ribs?|spars?|caps?|webs?|steps?|overlap|patch|hole|damage|bondline|adhesive|wing|temperature|load\s+factor)\b/.source,
  /\b(?:twice|thrice|doubl(?:e|ed|ing)|tripl(?:e|ed|ing)|quadrupl(?:e|ed|ing)|halv(?:e|ed|ing))\b(?!\s+(?:lap|strap|shear))/.source,
  /\bhalf\s+(?:as|the|its|that|this)\b(?!\s+(?:half\s+|semi-?)?(?:span|length)\b)|\ba\s+(?:half|third|quarter)\s+(?:of\s+the|less|more|again)\b/.source,
  /\b(?:instead|rather\s+than|in\s+place\s+of|other\s+than)\b/.source,
  /\bwithout\b(?!\s+(?:it\s+|any\s+\w+\s+)?(?:\w*(?:buckl|fail|break|crack|yield)\w*|a\s+problem))|\b(?:with|had|has|were|was|if\s+there\s+(?:is|are|were))\s+no\s+(?!margin|problem|failure)/.source,
  /\bwith\s+an?\s+(?!margin\b|reserve\b|factor\b|safety\b|check\b)[a-z]/.source,
  /\b(?:another|(?:a\s+)?different)\s+(?!parts?\b|checks?\b|cases?\b|ways?\b|members?\b|place\b|margin\b|mode\b|question\b)[a-z]/.source,
  /\b(?:adding|removing|changing|replacing|swapping|switching|increasing|reducing|raising|lowering|moving|doubling)\b/.source,
  /\b(?:replaced|swapped|switched|removed|added|deleted)\b/.source,
  /\b(?:hot|cold|wet|humid(?:ity)?|moist(?:ure)?|soaked|cryogenic|frozen|freezing|aged)\b(?!\s*(?:spot|zone))|\b(?:high|low|elevated|service|different|sub-?zero)\s+temperatures?\b|\b(?:after|under|in)\s+(?:fatigue|an?\s+impact|impact)\b/.source,
].join("|"), "i");
const JOINING = /\b(?:the|this|that|an?|is|are|was|were|be|and|with|of|its|it|we|i|our|my|still|kept|stays?|has|have|had|at|for|same|wing|repair|joint|now|only|just|as|shown|given|here)\b|[^a-z0-9]/gi;
const CLAUSE_END = /[,?;]|\.(?=\s|$)|\b(?:which|what|where|how|does|do|will|would|can|when)\b/i;
const squeezed = (name: string): string => name.toLowerCase().replace(/[^a-z0-9]/g, "");

/** The case a question names that is not the one the result was worked with, or null where it names none. */
export function namedCase(text: string, page: HeldCase): OtherCase | null {
  const named: string[] = [], held: string[] = [], asks: (string | null)[] = [], strict = page.strict;
  let read = 0, rest = text; // how many values the question states, the same as the result's or not; the text with those taken out
  const put: Put = (name, now, ask) => { named.push(name); if (now) held.push(now); asks.push(ask); };
  const gap = strict?.gap ?? " ", blank = (words: string) => { rest = rest.replace(words, gap.repeat(words.length)); };
  if (strict) {
    rest = rest.replace(COUNTED, (word) => String(COUNTS[word.toLowerCase()]));
    for (const plain of strict.plain) rest = rest.replace(plain, (words) => gap.repeat(words.length));
  }

  for (const size of page.sizes) {
    const value = NUMBER_UNIT(size.units);
    const m = new RegExp(String.raw`\b(?:${size.noun})${IS}${value}`, "i").exec(rest) ?? new RegExp(String.raw`(?<![\w.])${value}[\s-]*(?:${size.after})`, "i").exec(rest)
      ?? (size.alone ? new RegExp(String.raw`(?<![\w.])${value.replace(/\)\?(?=\(\?!)/, ")")}`, "i").exec(rest) : null);
    if (!m) continue;
    if (!m[2] && (!(size.bare ?? /^/).test(m[0]) || (/\d$/.test(m[0]) && OTHER_UNIT.test(rest.slice(m.index + m[0].length))))) continue; // a bare number beside a noun is no size
    read++;
    blank(m[0]);
    const said = readNumber(m[1]) * (size.units[(m[2] ?? size.own).toLowerCase()] ?? size.units[size.own] ?? 1);
    if (size.now.some((now) => same(now, said)) || size.fits?.(said)) continue;
    const unit = m[2] ? (m[2].toLowerCase() in LENGTH_MM ? m[2].toLowerCase() : m[2]) : size.own, words = `${m[1].trim()}${unit ? ` ${unit}` : ""}`;
    put(`${size.name} of ${words}`, size.words, size.say?.replace("#", words).replace(/\ba (?=(?:8|11|18)(?:\D|$))/, "an ") ?? null);
  }

  const layup = new RegExp(String.raw`\[[^\]]*\d[^\]]*\]${LAYUP_ENDS}`, "i").exec(rest);
  const asked = layup && !/^\s*(?:pl(?:y|ies)|layers?)\b/i.test(rest.slice(layup.index + layup[0].length)) ? page.plies(layup[0].trim()) : null;
  if (layup && asked) {
    read++;
    const words = layup[0].replace(/\s+/g, "");
    if (strict) blank(layup[0]);
    if (!page.layups.some((now) => alike(asked, now))) put(`the layup ${words}`, page.layupWords, page.layupAsk?.(words) ?? null);
  } else if (/\b(?:cross-?\s?ply|quasi-?\s?isotropic|unidirectional|angle-?\s?ply)\b/i.test(rest)) put("another layup", null, null);

  const library = page.material(text), other = strict ? null : OTHER_MATERIAL.exec(rest);
  if (library) {
    read++;
    if (!library.same) put(library.name, page.materialWords, library.ask);
  } else if (other && !(page.materialWords ?? "").toLowerCase().includes(other[1].toLowerCase())) put(other[1].toLowerCase(), page.materialWords, null);
  if (strict) {
    const own = strict.materials.map(squeezed);
    for (const [found] of [...rest.matchAll(CODE), ...rest.matchAll(STUFF)]) {
      if (own.some((name) => name.includes(squeezed(found)))) read++;
      else if (!library || library.same) put(found.trim(), page.materialWords, null);
      blank(found);
    }
  }

  page.also?.(rest, put);
  const hot = HOT.exec(rest);
  if (hot) { put(hot[0].trim(), null, null); blank(hot[0]); }

  // the load: a question of failure, of why or of the working speaks of the result's own numbers, or compares the level itself
  const level = askedLevel(rest), times = level.times; // a value at a factor of safety is another load's too (ADR-0099 amendment 22)
  if (page.loads) {
    const loads = level.quantities.filter((q) => q.dimension === "force" || q.dimension === "length" || q.dimension === "running load"), own = page.loads;
    if (loads.length) read++;
    const pulled = loads.length ? null : PULLED.exec(rest), pull = pulled ? unitOf(pulled[2]) : undefined;
    if (pulled && pull) {
      read++;
      const base = readNumber(pulled[1]) * pull[2];
      if (!page.fails && !own.some((l) => l.dimension === pull[1] && same(l.base, base))) put(`${pulled[1].trim()} ${pull[0]}`, null, pull[1] === "force" ? `pull it with ${pulled[1].trim()} ${pull[0]}` : null);
    }
    if (!page.fails && !page.own && !COMPARED.test(rest)) {
      for (const q of loads) {
        if (own.some((l) => l.dimension === q.dimension && same(l.base, q.base))) continue;
        put(q.words, null, q.dimension === "force" ? `pull it with ${q.words}` : null);
      }
      if (level.unread !== null) put(level.words!, null, null);
      else if (!same(times, 1)) put(level.safety !== null ? level.words! : `${Number(times.toPrecision(4))} × the load`, null, null);
    }
  }
  if (strict && page.loads) for (const q of level.quantities) { // compared above, or by the answer itself: no number left unread
    if (page.fails || page.own || page.loads.some((l) => l.dimension === q.dimension && same(l.base, q.base))) blank(new RegExp(`${q.words.split(" ")[0].replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*-?\\s*[a-z²·/]+`, "i").exec(rest)?.[0] ?? "");
  }

  if (!strict && !named.length && RESIZED.test(rest)) put("another size", null, null);
  if (!strict && !named.length && REPLACED.test(rest)) put("another case", null, null);
  if (strict && !named.length) {
    const left = LEFT.exec(rest);
    // a number with a unit is said back; one with none, or one the page cannot place, is another case all the same
    if (left && left[2] && LEFT_UNIT.test(left[2])) put(`${/^[-−]/.test(left[0].trim()) ? "−" : ""}${left[1].trim()} ${left[2]}`, null, null);
    else if (left) put("another case", null, null);
    else if (CHANGED.test(rest)) put("another case", null, null);
  }
  const condition = CONDITION.exec(strict ? rest : text);
  if (!named.length && condition && condition[1].trim() && !WHETHER.test(text) && !VERDICT.test(gap === " " ? condition[1] : condition[1].replace(new RegExp(`${gap}+`, "g"), "it"))) {
    if (strict ? condition[1].split(CLAUSE_END)[0].replace(JOINING, "") : !read && !(page.fails && level.words)) put("another case", null, null);
  }
  if (!named.length) return null;
  const known = held.length === named.length;
  return { named, held: known ? held : [], ask: asks.every((a) => a !== null) ? `${asks.join(" and ")} and run it` : null };
}
