/** The factors of safety and the multiples of the load a talk states and an answer was not judged at (ADR-0099 amendment 22): a requirement of
 * an earlier message, and words of a requirement that are not read as a level at all ("a factor of 3 on everything", "three against
 * failure"), which are told back as they were written. The wing's, the coupon's and the plate's answers all say them. */
import { askedLevel, askForNumber, levelWords, namesLevel, type AskedLevel } from "./asked-level";
import { RUN } from "./factor-words";

/** What was stated: its level, where it is read as one number, or the engineer's own words of it. `earlier` says it is an earlier message's. */
export type Stated = { level: AskedLevel | null; words: string; earlier: boolean };

const NOT_ONE = String.raw`(?!(?:one|an?)\b(?![\s-]+(?:and|point|hundred|half|third|quarter)))`;
const NUMBER = String.raw`(?<![\w./,^#-])${NOT_ONE}(?:${RUN}|twice|double|triple|thrice)(?![\w])`;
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
const SETS = /^\s*(?:please\s+|now\s+|and\s+|then\s+|ok(?:ay)?,?\s+)*(?:(?:can|could|would)\s+you\s+)?(?:make|set|change|use|apply|add|put|pull|push|load|run|solve|try|doubl\w*|halv\w*|tripl\w*|increase|raise|reduce|lower|switch)\b/i;
const DEFINES = /\bmeans?\b|^\s*what\s+is\s+an?\b|^\s*(?:why|how)\b/i;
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

/** Everything a talk states of a level that an answer to `asked` has not taken from `asked` itself: the words of this message no reader
 * reads, the newest factor of safety of the messages `before` it (oldest first) where this one names none, and their newest multiple or
 * required load where this one names no level. The caller says which of them the answer was judged at after all. */
export function statedLevels(asked: string, before: readonly string[]): Stated[] {
  const own = askedLevel(asked), found: Stated[] = [];
  const here = own.words === null || (own.safety === null && own.unread === null && UNREAD_LEVEL[0].test(asked)) ? unreadLevel(asked) : null;
  if (here !== null) found.push({ level: null, words: here, earlier: false });
  const factorNamed = own.safety !== null || own.unread !== null || here !== null, levelNamed = namesLevel(own) || here !== null;
  let factor: Stated | null = null, load: Stated | null = null;
  for (const text of [...before].reverse()) {
    if (TAKES_BACK.test(text) && !askedLevel(text).quantities.length) break;
    const level = askedLevel(text), required = REQUIRES.test(text) && !SETS.test(text);
    const read = level.safety !== null || level.unread !== null || (level.words !== null && !SETS.test(text)) || (level.quantities.length > 0 && required);
    const stated: Stated | null = read ? { level: { ...level, quantities: required ? level.quantities : [] }, words: levelWords(level), earlier: true } : null;
    const words = level.safety === null && level.unread === null ? unreadLevel(text) : null;
    if (level.safety !== null || level.unread !== null) factor ??= stated;
    else if (words !== null && level.times === 1) factor ??= { level: null, words, earlier: true };
    else if (stated) load ??= stated;
    if (factor && load) break;
  }
  if (factor && !factorNamed) found.push(factor);
  if (load && !levelNamed) found.push(load);
  return found;
}

/** What is said of a level stated and not judged at, where the answer cannot give its verdict at it. */
export function notJudgedAt(stated: Stated): string {
  if (stated.level === null) return `Not judged at what you ${stated.earlier ? "said before" : "say"}: “${stated.words}”. Give it as one number, such as “does it hold at a factor of safety of 2?”`;
  const words = levelWords(stated.level);
  return `Not judged at ${words}${stated.earlier ? ", which you named before" : ""}. ${askForNumber(stated.level) ?? `Ask “does it hold at ${words}?”`}`;
}
