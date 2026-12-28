/** The one reading of a stated factor of safety (ADR-0136 amendment 14): `factor_words.py` in the API is its twin, and both are held to
 * tests/fixtures/repair/factor-phrases.json. The rule: a factor is counted only where every number written beside its name was read, whole,
 * as one plain number of 1 or more. A second number, a number on both sides of the name, a range, a product or words of a number that are not
 * read leave it "named": the page asks which factor is meant and counts none. Pure: it reads words, and computes no load. */

export const SMALL = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(" ");
const TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split(" ");
const PARTS: Record<string, number> = { half: 2, halve: 2, third: 3, quarter: 4, fourth: 4, fifth: 5, sixth: 6, eighth: 8, tenth: 10 };
const VULGAR: Record<string, number> = { "½": 1 / 2, "¼": 1 / 4, "¾": 3 / 4, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 1 / 8, "⅜": 3 / 8, "⅝": 5 / 8, "⅞": 7 / 8 };

// ---- the names
const NAME = String.raw`(?:\bfactors?[\s-]+of[\s-]+safety\b|\bsafety[\s-]+factors?\b|\bf\.\s?o\.\s?s\b\.?|\b[fs]\.\s?[fs]\b\.?|\b(?:fos|fs|sf)\b)`;
export const SAFETY_NAME = `${NAME}(?:\\s*\\(\\s*${NAME}\\s*\\))?`;
/** Any factor or margin, by whatever name: its number is no load, size or count. */
const ANY = String.raw`(?:${SAFETY_NAME}|\b(?:safety[\s-]+)?margins?(?:\s+of\s+safety)?\b|\b(?:(?:reserve|design|load|fitting|casting|bearing|scatter|partial|knock-?down)[\s-]+)?factors?\b|\bknock-?downs?\b)`;

// ---- the numbers. A run is every figure, word and sign of a number that stand together: it is read whole or not at all
const GLYPH = "[½¼¾⅓⅔⅛⅜⅝⅞]";
const FIGURE = String.raw`(?:[0-9]+(?:\s+|-)[0-9]+\s*/\s*[0-9]+(?![0-9/])|[0-9]+\s?${GLYPH}|${GLYPH}|[0-9]{1,3}(?:,[0-9]{3})+(?!,?[0-9])(?:\.[0-9]+)?|[0-9]+\s*/\s*[0-9]+(?![0-9/])|[0-9]+,[0-9]+(?!,?[0-9])|(?:[0-9]*\.[0-9]+|[0-9]+)(?:e[+-]?[0-9]+\b)?)`;
export const WORD = String.raw`\b(?:(?:${TENS.join("|")})(?:[\s-]+(?:${SMALL.slice(0, 9).join("|")}))?|${[...SMALL].reverse().join("|")})\b`;
const PART = String.raw`\b(?:an?[\s-]+)?(?:hal(?:f|ves)|thirds?|quarters?|fourths?|fifths?|sixths?|eighths?|tenths?)\b`;
const UNREAD = String.raw`\b(?:zero|nought|hundreds?|thousands?|dozens?|couple|twice|thrice|double|triple|quadruple|[a-z]+fold|squared|cubed|a\s+(?:bit|fraction|little))\b|[√²³]`;
const ATOM = `(?:${FIGURE}|${WORD}|${PART}|${UNREAD})`;
const JOIN = String.raw`(?:[\s-]+and[\s-]+(?=${PART}|${GLYPH}|[0-9]+\s*/\s*[0-9]|a\s+(?:bit|fraction|little)\b|${WORD}[\s-]+(?:hal(?:f|ves)|thirds?|quarters?|fourths?|fifths?|sixths?|eighths?|tenths?)\b)|\s*(?:-\s*)?\b(?:to|times|x|point)\b\s*(?:-\s*)?|\s*[-–−:/x×*·+^]+\s*|\s+|(?<![0-9])|(?![0-9]))`; // nothing between them, but never inside one row of digits
const SHARE = String.raw`(?:\s*%|\s*per\s?cent\b|\s*[x×](?![a-z0-9])|\s*-?fold\b)?`;
const runOf = (more: string): string => String.raw`${ATOM}(?:${JOIN}${ATOM})${more}${SHARE}`;
/** The number words and signs that stand together; the last group is a sign or word of a share, or of so many times. */
export const RUN = runOf("*");
/** One number of a long row, and what stands between two: each written so that a row can be read in one way only. */
const ONE = SMALL.slice(0, 9).join("|");
const IN_ROW = String.raw`(?:[0-9]{1,3}(?:,[0-9]{3})+(?!,?[0-9])(?:\.[0-9]+)?|[0-9]+,(?:[0-9]{1,2}|[0-9]{4,})(?!,?[0-9])|[0-9]*\.[0-9]+(?![0-9])|[0-9]+(?![0-9])(?:\s?${GLYPH})?|\b(?:(?:${TENS.join("|")})(?:[\s-]+(?:${ONE})|(?![\s-]+(?:${ONE})\b))|${[...SMALL].reverse().join("|")})\b)`;
const BETWEEN = String.raw`(?:\s*[-–−:/x×*·+^]+\s*|\s+(?![-–−:/x×*·+^])|\s*(?:-\s*)?\b(?:to|times|point)\b\s*(?:-\s*)?)`;
/** The same inside a longer pattern. "1.5" can be read as "1.5" or as "1" and ".5", so a pattern that fails behind a row of n numbers tries 2^n ways of `RUN`: here a run is a row of 6 to
 * 40 numbers, "10/20/30/40/50/60", or five numbers and words of any kind. 40 is so many that a pasted table is not read to its end from each of its numbers. */
export const SHORT_RUN = String.raw`(?:${IN_ROW}(?:${BETWEEN}${IN_ROW}){5,39}${SHARE}|${runOf("{0,4}")})`;

const digits = (word: string): string => { const at = SMALL.indexOf(word); return at >= 0 && at < 9 ? String(at + 1) : /^[0-9]+$/.test(word) ? word : ""; };
function plain(text: string): number | null {
  const glyph = /^([0-9]*)\s?([½¼¾⅓⅔⅛⅜⅝⅞])$/.exec(text);
  if (glyph) return Number(glyph[1] || 0) + VULGAR[glyph[2]];
  const part = /^(?:([0-9]+)(?:\s+|-))?([0-9]+)\s*\/\s*([0-9]+)$/.exec(text);
  // "3/2" is one and a half; "6/2" may be two factors, and is not read
  if (part) return Number(part[3]) === 0 || Number(part[2]) % Number(part[3]) === 0 ? null : Number(part[1] ?? 0) + Number(part[2]) / Number(part[3]);
  if (/^[1-9][0-9]{0,2}(?:,[0-9]{3})+(?:\.[0-9]+)?$/.test(text)) return Number(text.replace(/,/g, ""));
  if (/^(?:[0-9]+(?:[.,][0-9]+)?|\.[0-9]+)(?:e[+-]?[0-9]+)?$/.test(text)) { const value = Number(text.replace(",", ".")); return Number.isFinite(value) ? value : null; }
  if (SMALL.includes(text)) return SMALL.indexOf(text) + 1;
  const [ten, one, more] = text.split(" "), tens = TENS.indexOf(ten);
  return tens < 0 || more !== undefined || (one !== undefined && !digits(one)) ? null : (tens + 2) * 10 + Number(one === undefined ? 0 : digits(one));
}
/** The value of a run, whole: "3", "2.5:1", "3 to 1", "1 1/2", "two and a half", "one point five", "150 %"; null where any of it is not read. */
export function readRun(run: string): number | null {
  let text = run.toLowerCase().replace(/([a-z])\s*-\s*|\s*-\s*(?=[a-z])/g, "$1 ").replace(/\s+/g, " ").trim();
  const share = /^(.*?) ?(?:%|per ?cent)$/.exec(text);
  text = (share ? share[1] : text).replace(/ ?(?<![a-z])[x×]$/, "").replace(/ ?(?::|\bto\b) ?(?:1(?:\.0+)?|one)$/, "");
  const over = share ? 100 : 1, value = plain(text);
  if (value !== null) return value / over;
  const point = /^([a-z0-9 ]+?) point ((?:[a-z]+|[0-9]+)(?: [a-z]+)*)$/.exec(text);
  if (point) {
    const whole = plain(point[1]), after = point[2].split(" ").map(digits);
    return whole === null || !Number.isInteger(whole) || after.includes("") ? null : Number(`${whole}.${after.join("")}`) / over;
  }
  const mixed = /^([a-z0-9 ]+?) and (?:(?:(an?|[a-z]+) )?([a-z]+)|(.+))$/.exec(text), whole = mixed ? plain(mixed[1]) : null;
  if (!mixed || whole === null || !Number.isInteger(whole)) return null;
  if (mixed[4] !== undefined) { const rest = plain(mixed[4]); return rest !== null && rest > 0 && rest < 1 ? (whole + rest) / over : null; }
  const parts = PARTS[mixed[3].replace(/ves$/, "ve").replace(/s$/, "")], many = mixed[2] === undefined || /^an?$/.test(mixed[2]) ? 1 : plain(mixed[2]);
  return parts === undefined || many === null || many >= parts ? null : (whole + many / parts) / over;
}

// ---- what stands beside a number
const UNIT = String.raw`(?:k?n|mn|newtons?|lbf|lbs?|kips?|pounds?|kgf?|mm|cm|m|µm|um|in(?!\s+(?:the|an?|this|that|our|my|its|each|every|all|any|both|case|pure|tension|compression|bending|shear|torsion|service|use|operation|flight|total)\b)|inch(?:es)?|ft|feet|mils?|[kmg]?pa|psi|ksi|pli|deg\w*|degrees?)(?![a-z])|[°º]`;
const COUNTED = String.raw`(?:pl(?:y|ies)|steps?|layers?|holes?|bolts?|cases?|repairs?|patch(?:es)?|elements?|sides?|stages?|cycles?|points?)\b`;
const AS_LOAD = String.raw`(?:(?:of\s+)?(?:(?:the|this|that|its|our|my|applied|stated|design|limit|ultimate|proof|working|service|same|full)\s+)*(?:loads?|loading|force|pull|push|tension|limit|ultimate)\b|(?:as\s+much|that|this|it)\b)`;
export const LABEL = String.raw`\b(?:cases?|repairs?|pl(?:y|ies)|steps?|layers?|holes?|figures?|fig\.?|tables?|sections?|parts?|options?|versions?|items?|numbers?|no\.?|pages?|chapters?|examples?|problems?|days?|tests?|runs?|far|cfr|cs|ac|amendment|revision|rev|type|grade|class|zone|station|bay|wall|side|region|node|element|patch(?:es)?|laminates?|model|mesh)\s*#?\s*$|[#§]\s*$|[a-z_]-?$|[0-9]-$`;
/** What may stand between the name and its number after it: words that say no more than that this is the number. */
const LEADS = String.raw`(?:of|is|was|be|being|should|must|shall|needs?|has|at|as|now|to|set|kept|equal(?:s|ed)?|about|around|approx(?:imately)?|roughly|say|only|exactly|just|least|no\s+less\s+than|not\s+less\s+than|(?:greater|larger|higher|more)\s+than|above|over|minimum|min|which|that|an?|the|value|usual|standard|typical|normal)\b\.?|>=|[=:,(>≥≈~]`;
const AFTER = String.raw`(?:\s*(?:${LEADS}))*\s*`;
/** What may stand between a number and the name after it. */
const TILL = String.raw`[\s(=-]*(?:(?:as|for)\s+)?(?:(?:the|an?|our|my)\s+)?(?:(?:minimum|min\.?|required|overall|target|usual|standard)\s+)?`;
/** What may stand before a number that belongs to the name after it; after any other word it may number something else ("load case 1"). */
const BEFORE = String.raw`(?:^|[.,;:!?(=≥>~≈]|\b(?:an?|the|with|at|use|uses|using|apply|applying|take|assume|assuming|for|of|and|or|by|keep|want|need|needs|have|is|be|under|on|to|about|least|minimum|min|roughly|say|approximately|required|our|my|including|hold|give|given|then|but|now|than|above|over|include|usual|standard))\s*$`;
/** Words in the factor's own sentence, the factor written as "§", that repeat it or share it out: how often it counts is then not known
 * ("1.5 each for heat and for the fitting"). */
const REPEATED = String.raw`\b(?:both\s+[^.;?!]*?\band|ditto|likewise|apiece|another|one\s+(?:more|like\s+it|the\s+same)|compound(?:s|ed)?|(?:one\s+)?on\s+top\s+of\s+(?:it|that|this|each|the\s+other|another|one)|(?:the\s+)?same\s+(?:again|size|one\s+again|for|on)|(?:once|twice|two\s+times)\s+over|each\s+(?:for|on|of|needs?|has|have|gets?|takes?|wants?))\b|§\s*,?\s*(?:(?:each|doubled|trebled|tripled)\b|(?:for|on|against)\s+[^.;?!]*?(?:\band\s+(?:for|on|against|another|one)\b|,\s*[a-z]+(?:\s+[a-z]+)?\s+(?:too|as\s+well)\b))`;
const NO_NOUN = new Set(("on for in against at and or but to if when with is are as instead please then now not no by of the over under rather each because since so that which while per from too also again better maybe i we it he "
  + "they you would should could can will does do must may did was were a an my our its this these those than until after before where what how here there total overall max min both all only again sorry").split(" "));

export const at = (source: string, text: string): RegExpExecArray | null => new RegExp(`^(?:${source})`, "i").exec(text);
export type Run = { start: number; end: number; text: string; value: number | null };
/** Every run of a text; what is written in brackets is a layup and is none. */
export function runsOf(text: string): Run[] {
  const open = text.replace(/\[[^\]]*\]/g, (all) => "~".repeat(all.length)), found: Run[] = [];
  for (const m of open.matchAll(new RegExp(RUN, "gi"))) {
    if (/[a-z_]$/i.test(open.slice(0, m.index)) && /^[0-9.]/.test(m[0])) continue; // "T300", "W18"
    found.push({ start: m.index, end: m.index + m[0].length, text: m[0], value: readRun(m[0]) });
  }
  return found;
}
/** How many characters beside a number, or a name, are looked at for what it belongs to: a long message is then read in no time. */
export const NEAR = 200;
/** Whether a number that is not the factor's own plainly belongs to something else: a load, a size, a count, a label, a multiple of the load. */
function elsewhere(run: Run, text: string): boolean {
  const before = text.slice(Math.max(0, run.start - NEAR), run.start), after = text.slice(run.end, run.end + NEAR), word = /^\s+([a-z]+)/i.exec(after)?.[1].toLowerCase();
  if (!new RegExp(`${FIGURE}|${WORD}`, "i").test(run.text) || /^one$/i.test(run.text)) return true; // "half the load", "twice the load", "this one"
  if (run.value !== null && run.value > 20 && !/%|per\s?cent/i.test(run.text)) return true;
  if (at(String.raw`\s*-?\s*${UNIT}`, after) || /^-?[a-z]/i.test(after)) return true;
  if (/(?:%|per\s?cent)$/i.test(run.text)) return !!at(String.raw`\s*${AS_LOAD}`, after);
  if (at(String.raw`\s*(?:times|x|×)?\s*${AS_LOAD}`, after) && (/[x×]$/i.test(run.text) || /^\s*(?:times|x|×)/i.test(after))) return true;
  if (new RegExp(LABEL, "i").test(before) || /\b(?:at|carry|carries|takes?|holds?|under|loads?(?:\s+(?:of|is|at|to))?)\s+$/i.test(before)) return true;
  return word !== undefined && !NO_NOUN.has(word) && word !== "times";
}
/** Whether a text holds a number that does not plainly belong to something else: beside a factor of safety it may be another one. */
export const numberApart = (text: string): boolean => runsOf(text).some((run) => !elsewhere(run, text));

export type FactorPhrase = {
  /** The factor's name and its number, with nothing before or after them, in the text as it was read. */
  start: number; end: number;
  /** The factor, where its number was read whole and nothing disputes it. */
  value: number | null;
  /** The name alone, and the number as it stands before or after it. */
  name: string; before: boolean;
};
const SENTENCE_END = /[.?!]\s|\n/g;
/** The text as every reader here takes it: "SF2" as "SF 2", every gap a single one that the API's twin knows as a gap. */
export const readable = (text: string): string => spaced(text.split(TAKEN).join("").split(LOAD_CHANGED).join(""));
/** `readable`, with the marks of what was taken left in. */
export const spaced = (text: string): string => text.replace(/[\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff\t]/g, " ").replace(/ {2,}/g, " ").replace(/\b(fos|fs|sf)(?=[0-9])/gi, "$1 ");

/** Every place a readable text names a factor or a margin with a number beside it. Only a factor of safety is given a value. */
export function factorPhrases(text: string): FactorPhrase[] {
  const runs = runsOf(text).filter((run) => !(/^one$/i.test(run.text) && /\bthe\s+(?:(?!(?:is|of|was|be|at|to|as|factors?|safety|margin)\b)[a-z-]+\s+){0,2}$/i.test(text.slice(Math.max(0, run.start - 40), run.start)))), found: FactorPhrase[] = [], stops = [...text.matchAll(SENTENCE_END)].map((s) => s.index + 1);
  for (const m of text.matchAll(new RegExp(ANY, "gi"))) {
    const from = m.index, to = from + m[0].length, rest = text.slice(to, to + NEAR);
    const lead = at(AFTER, rest)![0].length, loose = at(String.raw`${AFTER}(?:(?:between|from|less\s+than|below|under|up\s+to|not)\s+)?${AFTER}`, rest)![0].length;
    const next = runs.find((r) => r.start === to + lead || r.start === to + loose);
    const last = runs.findLast((r) => r.end <= from && r.end >= from - NEAR && at(`${TILL}$`, text.slice(r.end, from)));
    if (!next && !last) continue;
    let end = next?.end ?? to, value: number | null = null;
    const own = next && !last ? next : last && !next ? last : null, safety = new RegExp(`^${SAFETY_NAME}$`, "i").test(m[0]);
    if (safety && own && own.value !== null && own.value >= 1) {
      const after = text.slice(own.end, own.end + NEAR), ahead = text.slice(Math.max(0, own.start - NEAR), own.start), sure = own === last ? new RegExp(BEFORE, "i").test(ahead) && !new RegExp(LABEL, "i").test(ahead)
        : own.start === to + lead && !at(String.raw`\s*-?\s*(?:${UNIT}|${COUNTED})|-?[a-z0-9_]|\s*[-–−:/^+*]\s*[0-9a-z]|[.,][0-9]|\s*plus\b`, after)
          && !(/\band\b/i.test(own.text) && at(String.raw`\s*(?:times|of|the|this|that|its|our|loads?)\b`, after)) && !(/%|per\s?cent/i.test(own.text) && at(String.raw`\s*[a-z]*\s*(?:more|extra|higher|greater|less|lower|margin|over|above)\b`, after));
      const low = Math.max(0, ...stops.filter((s) => s <= Math.min(from, own.start))), high = Math.min(text.length, ...stops.filter((s) => s > Math.max(to, own.end)));
      const sentence = `${text.slice(low, Math.min(from, own.start))}§${text.slice(Math.max(to, own.end), high)}`;
      if (sure && !new RegExp(REPEATED, "i").test(sentence) && runs.every((r) => r === own || r.end <= low || r.start >= high || elsewhere(r, text))) value = own.value;
    }
    // a range, or a second number put beside the first, goes with it where the factor's words are taken out
    if (next && value === null) for (let more; (more = runs.find((r) => r.start > end && r.start < end + NEAR && /^\s*(?:,|or|and|to|-|–)\s*$/i.test(text.slice(end, r.start)) && !at(String.raw`\s*-?\s*(?:${UNIT}|${COUNTED})|\s+(?:on|for|against|in)\b`, text.slice(r.end, r.end + NEAR))));) end = more.end;
    found.push({ start: last ? last.start : from, end, value, name: m[0], before: !!last });
  }
  return found;
}

// ---- every number accounted for: once a factor is counted, a number is let go only where it has a reader, never because it is not known
/** Put behind a number that a change or a plan carried out took: `messagesOf` writes it, `readable` takes it away, and only `numbersLeft` sees it. */
export const TAKEN = "\u2063";
/** Put at the end of the message behind which a change of the load was carried out: the load of the repair then holds what was said up to there
 * (`talked` in `lib/repair-level.ts`). `messagesOf` writes it, and `readable` takes it away. */
export const LOAD_CHANGED = "\u2064";
