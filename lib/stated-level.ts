/** The factors of safety and the multiples of the load a talk states and an answer was not judged at (ADR-0099 amendment 22): a requirement of
 * an earlier message, and words of a requirement that are not read as a level at all ("a factor of 3 on everything", "three against
 * failure"), which are told back as they were written. The wing's, the coupon's and the plate's answers all say them. */
import { askedLevel, askForNumber, levelWords, namesLevel, quantitiesIn, unitOf, type AskedLevel, type Quantity } from "./asked-level";
import { changeOfLoad } from "./load-change";
import { SHORT_RUN } from "./factor-words";

/** What was stated: its level, where it is read as one number, and the engineer's own words of it, which are what an answer tells back: never
 * our reading of them. `earlier` says it is an earlier message's, and `load` that it states a load as a figure, which may be the one solved. */
export type Stated = { level: AskedLevel | null; words: string; earlier: boolean; load: boolean };
/** Whether loads stated are those a result was solved with; null where the page can't tell. */
export type OwnLoads = (loads: readonly Quantity[]) => boolean | null;

const NOT_ONE = String.raw`(?!(?:one|an?)\b(?![\s-]+(?:and|point|hundred|half|third|quarter)))`;
const NUMBER = String.raw`(?<![\w./,^#-])${NOT_ONE}(?:${SHORT_RUN}|twice|double|triple|thrice)(?![\w])`;
/** A number that counts, sizes or labels something, and so states no level. */
const COUNTS = String.raw`(?!\s*-?\s*(?:pl(?:y|ies)|steps?|layers?|holes?|bolts?|cases?|elements?|ribs?|spars?|nodes?|coupons?|specimens?|parts?|criteri\w*|times\s+the\s+(?:width|length|thickness|diameter|span)|mm|cm|m|in(?!\s+[a-z])|inch(?:es)?|ft|deg\w*|°|k?n|lbf?|[kmg]?pa|psi|ksi|kg|g|radii|diameters?)\b)`;
const SAID_OF = String.raw`\b(?:factors?|reserves?|margins?|safety|overload|knock-?\s?downs?|strength\s+ratio|fos|sf)\b`;
const LABELLED = /\b(?:pl(?:y|ies)|steps?|layers?|holes?|cases?|figures?|pages?|tables?|sections?|tests?|runs?|elements?|nodes?|examples?|problems?)\s*$/i;
const OTHER_FACTOR = /\b(?:concentration|correction|intensity|conversion|shear|scale|shape|stiffness|form|notch)\s+factors?\b/i;
const TO_BREAKING = String.raw`(?:fail\w*|break\w*|ruptur\w*|collaps\w*|ultimate|strengths?|allowables?|capacity)\b`;
const UNREAD_LEVEL = [
  new RegExp(String.raw`${SAID_OF}[^.?!;\d]{0,40}?\s?(${NUMBER})${COUNTS}`, "i"),
  new RegExp(String.raw`(${NUMBER})(?:\s*:\s*1)?${COUNTS}[\s-]+(?:[\w-]+\s+){0,2}?${SAID_OF}`, "i"),
  new RegExp(String.raw`(${NUMBER})${COUNTS}\s+(?:on|against|over|to|before|under|below|of)\s+(?:(?!and\b)\w+\s+){0,3}?${TO_BREAKING}`, "i"),
  new RegExp(String.raw`\b(?:design(?:ed|ing)?|siz(?:e|ed|ing)|work(?:ed|ing)?)\s+(?:it\s+|this\s+|everything\s+|parts\s+)?(?:to|for|with|at)\s+(?:an?\s+)?(${NUMBER})${COUNTS}`, "i"),
];
const REQUIRES = /\b(?:must|needs?|needed|requires?|required|requirements?|ha(?:s|ve)\s+to|should|shall|wants?|asks?\s+for|calls?\s+for|specs?|specif\w+|customer|client|rules?|standard|regulation\w*|minimum|at\s+least|insists?|expects?|demands?|supposed)\b/i;
/** A multiple said of what the part bears or of its strength, with no word "load" beside the number: "three times what it sees". */
const MULTIPLIED = new RegExp(String.raw`(?:(${NUMBER})(?:\s*(?:times|x|×|%|per\s?cent|to\s+one|:\s?1)|-?fold)?|\b\w+fold)\s*(?!(?:the\s+|as\s+)?(?:width|length|thick\w*|diameter|span|long|wide|deep|stiff|tall|heavy|fine|pl(?:y|ies)))`, "i");
const TIMES_WORD = /\b(?:times|twice|double|triple|thrice|\w+fold|to\s+one)\b|[×%]|\d\s*x\b|:\s?1\b|\bper\s?cent\b/i;
const BORNE = /\b(?:loads?|service|expect\w*|sees?|appl\w+|working|normal|carr(?:y|ies)|tak(?:e|es)|withstand|surviv\w*|bears?|strong\w*|strengths?|limit|usage|use|duty|needed)\b/i;
const OF_A_SIZE = /\b(?:wide|width|long|length|thick\w*|diameters?|holes?|mesh|elements?|pl(?:y|ies)|deflect\w*|displace\w*|stiff\w*)\b/i;
const HALF_OF_STRENGTH = /\b(?:half|a\s+third|a\s+quarter|\d+\s*(?:%|per\s?cent))\s+(?:of\s+)?(?:\w+\s+){0,3}?(?:allowables?|strengths?|capacity|failure|breaking|what\s+(?:breaks|fails))\b/i;
/** A message that sets the model's own load, which the result was then solved with: "double the load", "pull it with 2 kN". */
const SETS = /^\s*(?:please\s+|now\s+|and\s+|then\s+|ok(?:ay)?,?\s+)*(?:(?:can|could|would)\s+you\s+)?(?:make|set|change|use|apply|add|put|pull|push|load(?!\s*(?:[:=]|(?:is|was|of|will|can)\b))|run|solve|try|doubl\w*|halv\w*|tripl\w*|increase|raise|reduce|lower|switch)\b/i;
const DEFINES = /(?<!\bi\s+)\bmeans?\b|^\s*what\s+is\s+an?\b|^\s*(?:why|how)\b/i;
const TAKES_BACK = /\b(?:forget|ignore|drop|remove|never\s+mind|leave\s+out|no\s+longer|without|no\s+need)\b[^.?!]*\b(?:factors?|safety|that|requirement|margin)\b|^\s*never\s+mind\b/i;

const sentences = (text: string): string[] => text.split(/(?<=[.!?;])\s+(?=\S)|\n+/).map((s) => s.trim()).filter(Boolean);

/** The sentence whose words state a requirement on the load or the strength that no reader of a level reads, or null. */
export function unreadLevel(text: string): string | null {
  for (const sentence of sentences(text)) {
    if (DEFINES.test(sentence)) continue;
    const said = UNREAD_LEVEL.some((pattern) => { const m = pattern.exec(sentence); return m !== null && !LABELLED.test(sentence.slice(0, m.index + m[0].indexOf(m[1]))); });
    if ((said && !OTHER_FACTOR.test(sentence))
      || (REQUIRES.test(sentence) && !SETS.test(sentence) && !OF_A_SIZE.test(sentence) && ((TIMES_WORD.test(sentence) && BORNE.test(sentence) && MULTIPLIED.test(sentence)) || HALF_OF_STRENGTH.test(sentence)))) {
      const plain = sentence.replace(/[.!?;,\s]+$/, "");
      return plain.length <= 90 ? plain : `${plain.slice(0, 87).replace(/\s+\S*$/, "")}…`;
    }
  }
  return null;
}

/** A figure in a unit of force is a load whatever stands beside it. In a unit of other things too it needs its words: a pressure is a load, a
 * stress or a strength is none, and MPa and ksi are a load only where one is named; a length is one only as a movement, a mass is one but where
 * it is what the part weighs, and "g" is grams beside "weighs". */
const OF_MATERIAL = /\b(?:strengths?|stress(?:es)?|modul\w*|stiffness|allowables?|yield|toughness|E\d*|G\d*)\b/i;
const MOVEMENT = /\b(?:pull\w*|stretch\w*|displac\w*|extension|extend\w*|travel|movement)\b/i;
const AIRCRAFT = /\b(?:aircraft|air\s?planes?|aeroplanes?|gliders?|drones?|gross|take-?\s?off|all-?up)\b/i;
const PRESSED = /\b(?:pressures?|loads?|loaded|loading|applied|suction)\b/i;
const ACCELERATION = new RegExp(String.raw`(${NUMBER})\s*-?g['’]?s?\b(?![·.*/]?\w)`, "gi");
const GRAMS = /\bweighs?\b|\bmass(?:es)?\b|\bgrams?\b|\bdensit\w*/i;
const HAS_LOAD = /\b(?:hang\w*|hung|loads?|loading|forces?|weight|weighs|tension|compression|moment|torque|pressure|lift|thrust|sees?|carr(?:y|ies)|withstand|bears?|supports?|holds?|takes?|survives?|resists?|pull(?:s|ed)?|push(?:es|ed)?)\b/i;
/** A load written with its unit in words, or with none beside the word load: told back as written, since no reader reads it. */
const UNREAD_LOAD = [
  new RegExp(String.raw`(${NUMBER})(?:\s+of)?(?:\s+an?)?\s*-?\s*(?:(?:kilo|mega|deca)?-?newtons?|kips?|k?n|lbf|(?:pounds?|kilos?|tons?|tonnes?)\s*-?\s*force|gees?)\b(?!\s*(?:thick|wide|long))`, "i"),
  new RegExp(String.raw`(${NUMBER})(?:\s+of)?(?:\s+an?)?\s*-?\s*(?:(?:metric\s+)?tonnes?|tons?|t|kilo(?:gram(?:me)?)?s?|kgs?|pounds?|lbs?|(?:kilo)?pascals?|bars?|atmospheres?)\b(?!\s*(?:thick|wide|long|per\b|\/))`, "i"),
  new RegExp(String.raw`\b(?:loads?|forces?|pull|push|tension|compression|moment|torque|thrust|pressure)\s+(?:(?:is|are|was|be|of|at|to|about|around|nearly|roughly|up|reach(?:es)?|will|can|would|might|get|gets|go|goes|as|high|=|:)\s+)*(${NUMBER})${COUNTS}(?!\s*(?:°|degrees?|cycles?|times|and\b|ends?|sides?|edges?|corners?|points?|places?|directions?))`, "i"),
];
const NOT_A_LOAD = /\b(?:factors?|cases?|steps?|cycles?|cells?)\b/i;

/** The loads a sentence states as figures, an acceleration in g among them. */
function loadsIn(sentence: string, pageReads: boolean): Quantity[] {
  const loads = quantitiesIn(sentence).filter(({ dimension, unit, at, end }) => (pageReads || changeOfLoad(sentence, at, end) === null) && (dimension === "pressure" ? !OF_MATERIAL.test(sentence) && (!/^(?:[MG]Pa|ksi|k?N\/mm²)$/.test(unit) || PRESSED.test(sentence)) : dimension === "length" ? MOVEMENT.test(sentence)
    : dimension === "mass" ? !GRAMS.test(sentence) || AIRCRAFT.test(sentence) : unit !== "g" && !OF_MATERIAL.test(sentence)));
  if (GRAMS.test(sentence)) return loads;
  for (const m of sentence.matchAll(ACCELERATION)) {
    const value = Number(m[1].replace(",", ".")), [unit, dimension, size] = unitOf("g")!;
    if (Number.isFinite(value)) loads.push({ value, unit, dimension, base: value * size, words: `${m[1]} ${unit}`, at: m.index, end: m.index + m[0].length });
  }
  return loads;
}

/** Whether a sentence states a load no reader reads: a unit of force in words, a mass that is not the part's own, or a bare number beside the word load. */
const unreadLoad = (sentence: string): boolean => !NOT_A_LOAD.test(sentence) && !OF_MATERIAL.test(sentence)
  && (UNREAD_LOAD[0].test(sentence) || (UNREAD_LOAD[1].test(sentence) && (!GRAMS.test(sentence) || AIRCRAFT.test(sentence))) || (HAS_LOAD.test(sentence) && UNREAD_LOAD[2].test(sentence)));

/** A sentence of the engineer's as it is told back, cut around its first number where it is long. */
function quoted(sentence: string): string {
  const plain = sentence.replace(/\s+/g, " ").replace(/[.!?;,\s]+$/, "");
  if (plain.length <= 110) return plain;
  const at = Math.max(0, plain.search(new RegExp(NUMBER, "i"))), from = Math.max(0, Math.min(at - 50, plain.length - 105)), to = Math.min(plain.length, from + 105);
  const cut = plain.slice(from, to).replace(from > 0 ? /^\S*\s+/ : /^/, "").replace(to < plain.length ? /\s+\S*$/ : /$/, "");
  return `${from > 0 ? "…" : ""}${cut}${to < plain.length ? "…" : ""}`;
}

/** The words of a message that name the level read from it: its first sentence that names one by itself, else all of it. */
const wordsOf = (text: string, pageReads: boolean): string => quoted(sentences(text).find((s) => { const l = askedLevel(s, pageReads); return l.words !== null || l.unread !== null; }) ?? text);

/** The last load a message states as a figure, in its own words. `sets` says that it is told to the model, which a result is then solved with. */
function loadStated(text: string, pageReads: boolean): { stated: Stated; loads: Quantity[]; sets: boolean } | null {
  for (const sentence of sentences(text).reverse()) {
    if (DEFINES.test(sentence)) continue;
    const loads = loadsIn(sentence, pageReads), sets = SETS.test(sentence), level = askedLevel(sentence, pageReads);
    if (loads.length) return { stated: { level: { ...level, quantities: loads }, words: quoted(sentence), earlier: true, load: true }, loads, sets };
    if (!sets && unreadLoad(sentence)) return { stated: { level: null, words: quoted(sentence), earlier: true, load: true }, loads, sets };
  }
  return null;
}

/** Everything a talk states of a level that an answer to `asked` has not taken from `asked` itself: the words of this message no reader
 * reads, the newest factor of safety of the messages `before` it (oldest first) where this one names none, and their newest multiple and
 * newest load as a figure where this one names no level. A load is left out only where it is the result's `own`, or where it was told to the
 * model and another one told later is: what was said and not carried on is always named. The caller says which of them the answer was judged
 * at after all. `pageReads` is `askedLevel`'s: the page works a change of the load itself, in an earlier message as in this one. */
export function statedLevels(asked: string, before: readonly string[], own: OwnLoads = () => null, pageReads = false): Stated[] {
  const now = askedLevel(asked, pageReads), found: Stated[] = [];
  const here = now.words === null || (now.safety === null && now.unread === null && UNREAD_LEVEL[0].test(asked)) ? unreadLevel(asked) : null;
  if (here !== null) found.push({ level: null, words: here, earlier: false, load: false });
  const factorNamed = now.safety !== null || now.unread !== null || here !== null, levelNamed = namesLevel(now) || here !== null;
  let factor: Stated | null = null, multiple: Stated | null = null, load: Stated | null = null, dropped = false, solved = false;
  for (const text of [...before].reverse()) {
    const level = askedLevel(text, pageReads), said = loadStated(text, pageReads), takesBack = TAKES_BACK.test(text) || DROPS.test(text);
    if (takesBack && !said) { if (TAKES_BACK.test(text)) break; continue; }
    if (takesBack) { dropped = true; continue; }
    const words = level.safety === null && level.unread === null ? unreadLevel(text) : null;
    if (level.safety !== null || level.unread !== null) factor ??= { level: { ...level, quantities: said?.loads ?? [] }, words: wordsOf(text, pageReads), earlier: true, load: false };
    else if (words !== null && level.times === 1 && !said) factor ??= { level: null, words, earlier: true, load: false };
    else if (level.words !== null && !SETS.test(text)) multiple ??= { level: { ...level, quantities: said?.loads ?? [] }, words: wordsOf(text, pageReads), earlier: true, load: false };
    if (!said || load || dropped) continue;
    const same = said.loads.length ? own(said.loads) : null;
    if (same) solved ||= said.sets;
    else if (!said.sets || (same === false && !solved)) load = said.stated;
  }
  if (factor && !factorNamed) found.push(factor);
  if (multiple && !levelNamed) found.push(multiple);
  if (load && !levelNamed && !found.some((s) => s.words === load!.words)) found.push(load);
  return found;
}
const DROPS = /\b(?:forget|ignore|never\s+mind|disregard|scrap)\b/i;

/** How an answer opens on something an earlier message states: with the engineer's own words of it. */
export const saidBefore = (stated: Stated): string => `You said before: “${stated.words}”.`;

/** What is said of a level stated and not judged at, where the answer cannot give its verdict at it. */
export function notJudgedAt(stated: Stated): string {
  if (stated.earlier) return `${saidBefore(stated)} This answer is not judged at that. ${stated.level === null || stated.level.unread !== null ? "To have it judged there, ask again with it as one number in figures." : "To have it judged there, say it in the question itself."}`;
  if (stated.level === null) return `Not judged at what you say: “${stated.words}”. Give it as one number, such as “does it hold at a factor of safety of 2?”`;
  const words = levelWords(stated.level);
  return `Not judged at ${words}. ${askForNumber(stated.level) ?? `Ask “does it hold at ${words}?”`}`;
}
