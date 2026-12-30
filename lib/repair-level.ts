/** The multiple of the load, or the load, a question of a stepped repair names, or an earlier message of the talk does, and the answer at it
 * (ADR-0136 amendment 15): "does the bond let go at twice the load?", "say the load is doubled". The load asked for is held against what the
 * engine and the solver already gave: the page compares, and multiplies nothing but the load itself (ADR-0001). A value of the load solved is
 * never given for another load without saying so. Pure, so `tests/repair-level.test.ts` holds it. */
import { readable } from "./factor-words";
import { askedOf, notJudged, otherLoading, YES_NO } from "./asked-of";
import { levelNamed, askForNumber, levelInFigures, quantitiesIn, type AskedLevel, type Quantity } from "./asked-level";
import { energyFigures, mayBeEnergy, withoutEnergies } from "./fracture-energy";
import { FRAMED } from "./load-change";
import { bareChange, commands, compares, goesOn, ofOther, ofSize, signedAmount, onceMore, percentStep, speaksOfLoad, turnsAway, mayTakeBack, takesBack, takesPlace, unreadStep, type SaidStep } from "./load-steps";
import { amountOnLoad, LOAD_FIGURE, MULTIPLE, MULTIPLE_BEHIND, MULTIPLE_OF_IT, MULTIPLIED_FIGURE, SIGNED_BEFORE, TURNED_BEHIND } from "./load-multiple";
import { NUMBER_SOURCE, readNumber } from "./numbers";
import { numbersLeft, type Span } from "./numbers-left";
import { carriedData, elasticLimit, loadWarned, lowerMesh, pliesNotChecked, shown, unitText, withoutLoadWarned, type PliesReport } from "./repair";
import type { RepairAsk, RepairHeld, RepairSaid } from "./repair-chat";
import { ELASTIC_AT, loadIn, loadsSpelled, notALoad, saidAsLoad, shareAfter, sharedBefore, SPEAKS_OF_FACTOR } from "./repair-load";
import { recordOf, saidFactor, SENTENCES, withoutFactor } from "./repair-safety";
import { LOAD_CHANGED } from "./factor-words";
import { notJudgedAt, saidBefore, statedLevels, type Stated } from "./stated-level";

/** The words a level is read from: the question, and the person's messages before it, oldest first. */
export type LevelSaid = { question: string; before: readonly string[]; /** the same with the searches in it, for what is named beside an answer */ all?: readonly string[] };
/** The level an answer is asked at. */
export type RepairAt = {
  /** The load asked for with every factor of safety counted, in the repair's own unit; null where the page can't compare it. */
  load: number | null;
  /** The same without the factor of safety: what a stress would be worked at. */
  plain: number | null;
  /** The multiple of the load solved, and the load named, that `plain` was read from. */
  times: number; named: number | null;
  /** How `plain` was put together, where an amount was put on the load stated: "the 100 N/mm stated and 200 N/mm more". */
  sum?: string;
  /** What a range of multiples, or a multiple changed to another, comes to, "the larger end of 1.2 to 3 times the load" (ADR-0099 amendment 20). */
  range?: string;
  /** `load` in words, with what it is made of: "400 N/mm (2 times 200 N/mm)". */
  words: string;
  /** What to say where the load can't be compared. */
  problem: string | null;
  /** The earlier message it is from, and what else was said and is not judged at. */
  stated: Stated | null; others: Stated[];
  /** What was said right behind the load and is not counted in it, "allow for the wind": named with the answer. */
  aside?: string[];
};
type ResultAsk = Extract<RepairAsk, { route: "repair-result" }>;

const same = (a: number, b: number): boolean => Math.abs(a - b) <= 0.005 * Math.max(Math.abs(a), Math.abs(b));
export const PUSH = /\b(?:push(?:ed|es|ing)?|compress(?:ed|es|ing|ion|ive(?:ly)?)|in\s+compression)\b(?!\s+(?:strength|failure|stress|modulus))/i;
export const PULL = /\b(?:pull(?:ed|s|ing)?|tension|tensile)\b(?!\s+(?:strength|failure|stress))/i;
/** A load named by what it is for, which the repair states no number of. */
const NAMED_LOAD = /\b(?:at|under|to|for|hold|holds|carry|take|takes)\s+(?:the\s+|its\s+)?(?:design\s+)?(ultimate|proof|limit)\s+loads?\b/i;
const OF_MATERIAL = /\b(?:strengths?|stress(?:es)?|modul\w*|stiffness)\b/i;
const BARE_AT = new RegExp(String.raw`\b(?:at|under)\s+([-−]?${NUMBER_SOURCE})(?=\s*(?:$|[?!,;]|\.(?!\d)|(?:now|then|please|too|instead)\b))`, "i");
const BARE = new RegExp(NUMBER_SOURCE, "gi");

/** "The load is 3 times as high": a multiple of the load, whose reader looks for the word load behind it. */
const TIMES_AS_MUCH = new RegExp(String.raw`(${NUMBER_SOURCE}|two|three|four|five|six|ten)\s*(?:times|x|×)\s+(?:as\s+(?:high|large|big|great|much)(?:\s+as\s+(?:it\s+is|now|this|that))?|(?:higher|larger|bigger|greater|more)|its\s+(?:present\s+)?value|what\s+it\s+is(?:\s+now)?)(?!\s+(?:as\s+)?the\b)`, "gi");
/** A load written below zero, "at -300 N/mm", "a load of −300": the page's own way of a push, so it is read as one. */
const BELOW_ZERO = new RegExp(String.raw`(^|[\s(])[-−]\s?(?=${NUMBER_SOURCE}\s*(?:k|m)?(?:n|lbs?|lbf|kips?)\s*(?:/|per\b))|(\bload\s+(?:(?:is|was|of|to|at|becomes?)\s+)?)[-−]\s?(?=\d)`, "gi");
/** A message with its loads spelled as the engine does and each number said to be a load given the repair's unit, as the page reads one. */
function withUnits(text: string, unit: string): string {
  const spelled = loadsSpelled(text.replace(BELOW_ZERO, (_, before = "", load = "") => `${before}${load}a push of `)).replace(TIMES_AS_MUCH, (all: string, number: string) => (/\bloads?\b/i.test(text) ? `${number} times the load` : all)), found = [...spelled.matchAll(BARE)].filter((m) => {
    const end = m.index + m[0].length;
    return !/[\w./,^#-]/.test(spelled[m.index - 1] ?? " ") && /^(?:$|[\s?!,;.)])/.test(spelled.slice(end)) && !/^\s*(?:\*|times|x\b|×|%|percent|per cent|[kmg]?n\b|[kmg]?pa\b|(?:k|m)?n\/|lb|kip|psi|ksi|mm\b|in\b|cm\b|m\b|of\b|loads?\s+(?:cases?|steps?|paths?)\b)/i.test(spelled.slice(end)) && saidAsLoad(spelled.toLowerCase(), m.index, end);
  });
  return multipleFirst(found.reduceRight((out, m) => `${out.slice(0, m.index + m[0].length)} ${unit}${out.slice(m.index + m[0].length)}`, spelled));
}

/** The loads of a level: its figures that are no movement, no size and no stress. */
const loadsOf = (level: AskedLevel, text: string): Quantity[] => level.quantities.filter((q) => q.dimension !== "length" && q.dimension !== "mass" && !(q.dimension === "pressure" && OF_MATERIAL.test(text)));

/** Two levels named together: "between 200 and 1400 N/mm", "twice or 3 times the load", "at twice the load and at 1400 N/mm", "at 1400 N/mm and at
 * half the load". The readers give one of them, or their product, so the page asks for one. A load and what multiplies it, "the load is 200 N/mm
 * and it must take twice the load", is one level. */
const TOGETHER = String.raw`\s*(?:,\s+(?:(?:and|or|then)\s+)?|(?:and|or|to|then|versus|vs\.?|through)\s+(?:then\s+|also\s+)?)(?:(?:at|under|for|with|to)\s+)?`;
const TWO_LEVELS = [
  new RegExp(String.raw`(?<![\w.,/^#-])(?<!\b(?:steps?|pl(?:y|ies)|layers?|cases?)\s+)(${NUMBER_SOURCE})(?:${TOGETHER}|\s*[-–]\s*)(${LOAD_FIGURE})`, "i"),
  new RegExp(String.raw`(?<![\w.,/^#-])(?<!\b(?:steps?|pl(?:y|ies)|layers?|cases?)\s+)(${NUMBER_SOURCE}|two|three|four|five|six)(?:${TOGETHER}|\s*[-–]\s*)(${MULTIPLE})(?=\s+(?:the|its|this|that|as)\b)`, "i"),
  new RegExp(String.raw`(?<![\w.,/^#-])(${MULTIPLE}(?:\s+(?:of\s+)?(?:the|its|this)\s+(?:\w+\s+)?loads?)?)${TOGETHER}(${MULTIPLE}(?!\s*(?:it|that)\b)|${LOAD_FIGURE})`, "i"),
  new RegExp(String.raw`(?<![\w.,/^#-])(${LOAD_FIGURE})${TOGETHER}(${MULTIPLE})(?!\s*(?:it|that)\b)`, "i"),
];
const TURNED_TO: Record<string, string> = { doubled: "2", tripled: "3", quadrupled: "4", halved: "0.5" };
const multipleFirst = (text: string): string => text.replace(MULTIPLE_OF_IT, "$2$3 $1").replace(MULTIPLE_BEHIND, "$2 times $1").replace(TURNED_BEHIND, (_, load: string, turned: string) => `${TURNED_TO[turned.toLowerCase()]} times ${load}`).replace(SIGNED_BEFORE, "$1 times ");
/** A multiple said of a load the sentence names in figures beside it, "at 200 N/mm, twice the load": one load said twice, where they agree. */
const OF_THE_LOAD = /\s*(?:of\s+)?(?:(?:the|its|this|that|my|our)\s+)?(?:(?:applied|stated|present|design)\s+)?loads?\b/i;
/** The numbers of a text beside the load read from it that were not used: its figures, its multiple and nothing else were (`numbersLeft`). */
function unusedIn(text: string, level: AskedLevel): string[] {
  const read = levelInFigures(text), used: Span[] = quantitiesIn(read).map((q) => ({ start: q.at, end: q.at + q.words.length - q.unit.length - 1 }));
  const multiplied = MULTIPLIED_FIGURE.exec(read), times = multiplied ? multipleOf(multiplied[1]) : level.times;
  if (multiplied) used.push({ start: multiplied.index, end: multiplied.index + multiplied[1].length });
  const left = numbersLeft(read, used, "load");
  if (!multiplied && times !== 1) { // the one the reader took: "3 times the load", "50 % more", "a load halved"
    const makes = (words: string): boolean => { const n = SAID[words.toLowerCase()] ?? TURNED[words.toLowerCase().slice(0, 4)] ?? figureOf(words); return [n, n / 100, 1 + n / 100, 1 - n / 100].some((v) => same(v, times)); };
    const at = left.findIndex((n) => makes(n.text));
    if (at >= 0) left.splice(at, 1);
  }
  return left.map((n) => n.text);
}
const TURNED: Record<string, number> = { doub: 2, trip: 3, treb: 3, quad: 4, halv: 0.5 };
const notUsed = (left: readonly string[], unit: string): string => `${left.map((n) => `“${n}”`).join(" and ")} beside the load ${left.length > 1 ? "are" : "is"} not used. Give the load asked for as one number, in ${unitText(unit)}.`;
/** A multiple said of the load that no reader reads as one, "twice or more the load": asked for, so it is never left out without a word. */
const UNREAD_MULTIPLE = new RegExp(String.raw`(?:\b(?:twice|thrice|doubl\w+|tripl\w+|quadrupl\w+)\b|(?:${NUMBER_SOURCE}|\b(?:two|three|four|five|six|seven|eight|nine|ten|twelve|several|many|a\s+few))\s+times\b)(?:\s+(?:or\s+(?:more|so)|and\s+more|about|even|of|the|its|this|that|present|stated|design|applied)){0,5}\s+loads?\b|\bload\s+(?:is\s+|were\s+|was\s+|gets?\s+)?(?:doubl|tripl|quadrupl)\w+`, "i");
const SAID: Record<string, number> = { twice: 2, double: 2, thrice: 3, triple: 3, half: 0.5, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, twelve: 12 };
const figureOf = (words: string): number => { const m = new RegExp(NUMBER_SOURCE, "i").exec(words); return m ? readNumber(m[0]) : NaN; };
const multipleOf = (words: string): number => (SAID[/^[a-z]+/i.exec(words.trim())?.[0].toLowerCase() ?? ""] ?? figureOf(words)) * (/^[^a-z]*(?:%|per\s?cent)/i.test(words) ? 0.01 : 1);
/** A load with another added to it or taken from it, whether or not they are alike, and a range up to a multiple of its own start. */
const SUMMED = new RegExp(String.raw`(?<![\w.,/^#-])(${LOAD_FIGURE})\s*(?:\+|−|-|plus|minus|and\s+another|on\s+top\s+of)\s*(${LOAD_FIGURE})`, "i");
const UP_TO_ITS_MULTIPLE = new RegExp(String.raw`(${LOAD_FIGURE})\s*,?\s+(?:and|or|to|up\s+to)\s+(${MULTIPLE}\s+(?:of\s+)?(?:that|it|this))\b`, "i");
/** The two levels a text names together, as written; null where it names one, or one of them twice ("at 200 N/mm, twice the load"). */
function twoLevels(text: string, own: number | undefined): [string, string] | null {
  const size = (words: string): number => (new RegExp(`^${MULTIPLE}`, "i").test(words) && own !== undefined ? multipleOf(words) * Math.abs(own) : figureOf(words));
  const parted = SUMMED.exec(text) ?? UP_TO_ITS_MULTIPLE.exec(text);
  if (parted) return [parted[1].trim(), parted[2].trim()];
  for (const pattern of TWO_LEVELS) {
    const m = pattern.exec(text);
    if (m && !same(size(m[1]), size(m[2]))) return [m[1].trim(), m[2].trim()];
  }
  return null;
}

/** Words beside a load that put another load, cause or share to it, or say that it is not all there: it may be the whole load or a part of it, so
 * the page asks. Any other word says where the load acts or where it comes from, and the question is judged at that load, named in the first line. */
const WORDS_TO = (n: string) => String.raw`(?:\s+(?!(?:with|without|if|when|while|does|do|is|will|and|or|but|so)\b)[a-z0-9'’-]+){${n}}?`, A_CAUSE = String.raw`(?:gusts?|heat|heating|thermal|bending|pressure|torsion|twist\w*|shear|loads?|pull|push|weight)`;
const ADDS_BEHIND = [ // whatever stands before the load
  new RegExp(String.raw`^\s*(?:plus|\+|(?:and|along\s+with|together\s+with|on\s+top\s+of|besides)\s+(?:(?:an?|the|its|our|some|another|also)\s+)*(?:(?!${A_CAUSE}\b)[a-z]+\s+)?${A_CAUSE})(?:\s+(?!\d)[a-z]+)?\b`, "i"),
  new RegExp(String.raw`^\s+(?:from|due\s+to|caused\s+by|because\s+of|coming\s+from)\b${WORDS_TO("1,5")}\s+(?:as\s+well|too|also|besides|in\s+addition|on\s+top)\b`, "i"),
  new RegExp(String.raw`^\s+(?:not\s+(?:there|on\s+it|counted|included)|missing|of\s+(?:overload|relief|surplus|savings?|margin|reserve)|(?:in|to|as)\s+(?:reserve|hand|spare)|(?:or\s+so\s+)?besides)\b`, "i"),
], ADDS_UNFRAMED = [ // "if 200 N/mm is piled on", never "at 200 N/mm"
  new RegExp(String.raw`^${WORDS_TO("1,6")}\s+(?:as\s+well|too|also|besides|in\s+addition|on\s+top)\b`, "i"),
  new RegExp(String.raw`^${WORDS_TO("0,5")}(?:\s+(?:is|are|was|has|goes|gets?|got|comes?|being|been))*\s+(?:piled|stacked|tacked|thrown|lumped|combined|included|superimposed|superposed|join(?:s|ed)?|creeps?|added|diverted|bypass\w*|elsewhere|missing)(?:\s+(?:on|in|to|up|along))?\b`, "i"),
  new RegExp(String.raw`^${WORDS_TO("0,3")}\s+(?:in|into|through|by|on|to)\s+(?:the\s+|an?\s+)?(?:stringers?|stiffeners?|frames?|spars?|ribs?|doublers?|(?:other|next)\s+[a-z]+)\b`, "i"), // another part has it
  new RegExp(String.raw`^\s+(?:drops?|falls?|goes|comes|gets?|leaks?|bleeds?)\s+(?:out|away|along|off)\b`, "i"),
];
const OF_A_CAUSE = new RegExp(String.raw`^\s+(?:of|from|for|due\s+to|caused\s+by|because\s+of|to\s+cover)\s+(?:(?:the|an?|some)\s+)?(?:residual\s+[a-z]+|(?!(?:loads?|pull|push)\b)${A_CAUSE})\b`, "i");
const ADDS_BEFORE = new RegExp(String.raw`\b(?:also(?:\s+(?:have|has|gets?|sees?|feels?))?|besides|contribut\w+|brings?(?:\s+in)?|puts?\s+in|chips?\s+in|add(?:s|ed|ing)?|the\s+load(?:\s+[a-z]+){0,2}\s*,?\s*(?:and|then|and\s+then)(?:\s+also)?|(?:surplus|margin|savings?|spare|reserve|share|part)\s+of|${A_CAUSE}['’]s|(?:extra|additional|added|further|another|second)\s+(?:load|pull|push|tension|force),?)\s+(?:(?:an?|its|the|another|about|some)\s+)*$`, "i");
/** The first load of a text that such words stand beside, with them, as written; null where there is none. */
function addedTo(text: string): string | null {
  for (const m of text.matchAll(new RegExp(LOAD_FIGURE, "gi"))) {
    const before = text.slice(0, m.index), rest = text.slice(m.index + m[0].length), framed = FRAMED.test(before), lead = framed ? null : ADDS_BEFORE.exec(before);
    if (lead) return `${lead[0].trimStart()}${m[0]}`.trim();
    for (const pattern of framed ? ADDS_BEHIND : [...ADDS_BEHIND, ...ADDS_UNFRAMED]) { const behind = pattern.exec(rest); if (behind) return `${m[0]}${behind[0]}`.trim(); }
    const cause = /\b(?:with|and|plus)\s+(?:about\s+)?$/i.test(before) ? OF_A_CAUSE.exec(rest) : null; // "with 200 N/mm due to the gust", where "at 200 N/mm from bending" is the load
    if (cause) return `${m[0]}${cause[0]}`;
    if (!framed && /\b(?:with|have|has|put|get|gets|add)\s+$/i.test(before) && /^\s+(?:as\s+well|too)\b/i.test(rest)) return `${m[0]}${/^\s+(?:as\s+well|too)\b/i.exec(rest)![0]}`;
  }
  return null;
}
const RANGED = new RegExp(String.raw`\b(?:from|between)\b|(?:${NUMBER_SOURCE}|${MULTIPLE})\s*(?:-|–|(?:down\s+|up\s+)?to)\s*${MULTIPLE}`, "i");
const TWO_NAMED = "You name ";
type Read = Pick<RepairAt, "plain" | "times" | "named" | "problem" | "sum" | "range" | "aside">;
/** A level read against the repair: null where the text names none. A number beside the load that the reading did not use is named, and the
 * load is then not known: no Yes or No is given at a part of what was asked. */
function against(level: AskedLevel, text: string, held: RepairHeld, settled: readonly string[] = [], from = held.report!.lap.load): Read | null {
  const read = readAgainst(level, text, held, from);
  if (!read || read.problem !== null) return read;
  const left = unusedIn(text, level);
  if (read.range !== undefined) { const at = left.findIndex((n) => same(SAID[n.toLowerCase()] ?? figureOf(n), level.also!)); if (at >= 0) left.splice(at, 1); }
  for (const number of settled) { const at = left.indexOf(number); if (at >= 0) left.splice(at, 1); }
  return left.length ? { plain: null, times: 1, named: null, problem: notUsed(left, held.report!.units.force) } : read;
}
/** `own` is the load a change or a multiple counts from: the one solved, or the one the talk has come to (`talked`). */
function readAgainst(level: AskedLevel, text: string, held: RepairHeld, own = held.report!.lap.load): Read | null {
  const report = held.report!, unit = report.units.force, loads = loadsOf(level, text);
  const none = (problem: string): Read => ({ plain: null, times: 1, named: null, problem });
  if (level.unread !== null) return none(askForNumber(level)!);
  // a range of multiples is judged at its larger end, and a multiple changed to another at the second, as on every page (ADR-0099 amendment 20)
  if (level.also !== undefined && !loads.length && own !== undefined && RANGED.test(text)) {
    const plain = (PUSH.test(text) || (own < 0 && !PULL.test(text)) ? -1 : 1) * Math.abs(own) * level.times, ends = `${shown(Math.min(level.also, level.times))} to ${shown(Math.max(level.also, level.times))} times the load`;
    return { plain, times: level.times, named: null, problem: null, range: level.also < level.times ? `the larger end of ${ends}` : `what ${shown(level.also)} times the load is changed to` };
  }
  const two = twoLevels(text, own);
  if (two) return none(`${TWO_NAMED}${two[0]} and ${two[1]}. Ask at one load at a time.`);
  if (!loads.length && level.times === 1) {
    const kind = NAMED_LOAD.exec(text)?.[1].toLowerCase();
    return kind ? none(`The repair states one load${own === undefined ? "" : `, ${shown(own)} ${unitText(unit)}`}, and none by the name of ${kind} load. Give the ${kind} load in ${unitText(unit)}.`) : null;
  }
  const signed = (load: number): number => { // a load said without its sense is of the sense solved
    const push = PUSH.test(text) || (own !== undefined && own < 0 && !PULL.test(text));
    return push ? -Math.abs(load) : load;
  };
  if (!loads.length) return own === undefined ? none("No load is stated, so a multiple of it is no load yet.") : { plain: signed(own * level.times), times: level.times, named: null, problem: null };
  if (loads.length > 1 && !loads.every((q) => same(q.base, loads[0].base))) return none(`${TWO_NAMED}${loads.map((q) => q.words).join(" and ")}. Ask at one load at a time.`);
  const q = loads[0], base = own === undefined ? undefined : quantitiesIn(`${Math.abs(own)} ${unit}`)[0]?.base;
  if (own !== undefined && level.times === 1 && !MULTIPLIED_FIGURE.test(text) && !amountOnLoad(text) && q.dimension === "running load" && base !== undefined && same(q.base, base)) return { plain: signed(own), times: 1, named: null, problem: null };
  const value = q.dimension === "running load" ? loadIn(q.value, q.unit, unit) : null; // by the units' own definitions (amendment 16)
  if (value === null) return none(notALoad(q.words));
  const amount = amountOnLoad(text);
  if (amount) { // "if the load rises by 200 N/mm": the load stated and that much more, never 200 N/mm
    if (!amount.sure && amount.from === "load") return none(`“${amount.phrase.trim()}” may be the whole load, or a change of the load stated. Give the load asked for as one number, in ${unitText(unit)}.`);
    const said = `${shown(value)} ${unitText(unit)} ${amount.sign > 0 ? "more" : "less"}`;
    if (loads.length > 1) return none(`You name more than one amount. Give the load asked for as one number, in ${unitText(unit)}.`); // "rises by 80 N/mm and then by another 80 N/mm"
    if (amount.from === "other" || own === undefined || level.times !== 1 || MULTIPLIED_FIGURE.test(text) || (own < 0 ? PULL : PUSH).test(text)) return none(`“${said}” than which load? Give the load asked for as one number, in ${unitText(unit)}.`);
    const size = Math.abs(own) + amount.sign * value;
    if (size <= 0) return none(`${said} than the ${shown(own)} ${unitText(unit)} stated leaves no load. Give the load asked for as one number, in ${unitText(unit)}.`);
    const plain = own < 0 ? -size : size;
    return { plain, times: 1, named: plain, problem: null, sum: `the ${shown(own)} ${unitText(unit)} stated and ${said}` };
  }
  // "200 N/mm from heat as well": it may be put on the load stated, so no Yes and no No is given
  const joined = own === undefined || same(value, Math.abs(own)) ? null : addedTo(text);
  if (joined) return none(`“${joined}” is not read: it may be the whole load, or a change of the load stated. Give the load asked for as one number, in ${unitText(unit)}.`);
  const before = MULTIPLIED_FIGURE.exec(text), times = before ? multipleOf(before[1]) : own !== undefined && same(value, Math.abs(own) * level.times) ? 1 : level.times; // "at 200 N/mm, twice the load" says one load twice
  return { plain: signed(value * times), times, named: signed(value), problem: null };
}

/** A load in figures that is not the whole load, or not a load alone, as it is written: a share of it, "50 N/mm per ply", or a number multiplied
 * behind it, "2 N/mm times 10", which may as well be a size it was not divided by (amendment 16). One written before it, "3 times 100 N/mm", is read. */
function shareOfLoad(text: string): string | null {
  const spelled = loadsSpelled(text), behind = new RegExp(MULTIPLE_BEHIND.source, "i").exec(spelled);
  if (behind) return behind[0].trim();
  for (const m of spelled.matchAll(new RegExp(String.raw`(?<![\w.,/^#-])${LOAD_FIGURE}`, "gi"))) {
    const share = shareAfter(spelled.slice(m.index + m[0].length).toLowerCase());
    if (share !== null || sharedBefore(spelled.slice(0, m.index).toLowerCase())) return `${m[0]}${share ?? ""}`.trim();
  }
  return null;
}

/** A load per width whose number is in words no reader takes, "three hundred N/mm", "a quarter kN/mm". */
const IN_WORDS = /\b(?:(?:an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|dozen|half|third|quarter|and|point|zero)[\s-]+)+(?:k|m)?(?:n|lbs?|lbf|kips?)\s*(?:\/|per\b)\s*(?:mm|m|in\w*|cm)\b/i;
/** "What is the shear stress if I pull twice as hard?": the load is asked for as a multiple in words, whatever the question. */
const SCALED = /^(?:twice|thrice|doubl\w+|tripl\w+|trebl\w+|quadrupl\w+|[a-z]+fold)$/i, PULLED = /\b(?:loads?|loaded|loading|pull\w*|push\w*|tension|gusts?|force)\b/i;

/** The numbers a factor of safety that is not read as one number is said with, "2 against yield and 3 against failure": the page asks which factor
 * counts (amendment 14), so they are not named again as numbers beside the load. */
function ofTheFactor(question: string): string[] {
  if (saidFactor(question) !== "named") return [];
  const said = question.slice(Math.max(0, question.search(SPEAKS_OF_FACTOR))), load = said.search(new RegExp(LOAD_FIGURE, "i"));
  return numbersLeft(load < 0 ? said : said.slice(0, load), [], "load").map((n) => n.text);
}

/** The bare number a question ends on, "does the bond let go at 200?": a load in the repair's unit, as `ELASTIC_AT` reads one, and asked about
 * where it may as well be a multiple. What `ELASTIC_AT` matches is a load here only where the page `taken` it as one: a factor in the talk asks. */
function bareAt(question: string, held: RepairHeld, taken: boolean): Read | null {
  const m = ELASTIC_AT.test(question) && !taken ? null : BARE_AT.exec(question), below = !!m && /^[-−]/.test(m[1]), value = m ? readNumber(m[1].replace(/^[-−]/, "")) : NaN;
  if (!m || !Number.isFinite(value) || (below && value <= 90 && /\b(?:ply|plies|layers?)\b/i.test(question)) || /\b(?:ply|plies|angle|degrees?|step|°)\W+(?:\w+\W+){0,2}$/i.test(question.slice(0, m.index))) return null;
  const own = held.report!.lap.load, unit = unitText(held.report!.units.force);
  if (value <= 20) return { plain: null, times: 1, named: null, problem: `Is “${m[1]}” a load or a multiple of the load? Write “${m[1]} ${unit}” or “${m[1]} times the load”.` };
  const load = below || PUSH.test(question) || (own !== undefined && own < 0 && !PULL.test(question)) ? -value : value;
  return own !== undefined && same(load, own) ? { plain: own, times: 1, named: null, problem: null } : { plain: load, times: 1, named: load, problem: null };
}

const SUPPOSES = /\b(?:say|suppose|supposing|assume|assuming|imagine|if|must|ha(?:s|ve)\s+to|needs?\s+to|should|shall|require\w*)\b/i;
const REQUIRES = /\b(?:must|ha(?:s|ve)\s+to|needs?|should|shall|require\w*|at\s+least|minimum)\b/i;
/** A sentence that asks for an answer or a run, which it was given then: no statement about the load of a later question. */
const ASKS = /^(?:(?:so|and|then|ok(?:ay)?|now|please|but)[\s,]+)*(?:does|do|did|is|are|will|would|can|could|has|have|what|how|when|where|which|why|who|show|let\s+me\s+see|give(?!\s+or\s+take)|tell|find|sweep|solve|run|follow|compare|plot|list|(?:also\s+)?check|explain|search)\b/i;

/** A message that sets the load the repair is solved at, as the page's own tap says it. */
const SETS_LOAD = /^\W*(?:(?:please|now|and|then|ok(?:ay)?|so)\W+)*(?:set|change|make|raise|increase|reduce|lower|put|apply|use|solve|run)\b/i;

/** A load stated with its multiple, "the load is 3 times 100 N/mm", as the load it states: else its figure alone is held to be the load solved. */
const multipliedOut = (text: string): string => text.replace(new RegExp(MULTIPLIED_FIGURE.source, "gi"), (all: string, multiple: string) =>
  all.slice(multiple.length).trimStart().replace(/^of\s+/i, "").replace(new RegExp(NUMBER_SOURCE), (n) => `${Number((multipleOf(multiple) * readNumber(n)).toPrecision(12))}`));
/** The numbers an earlier sentence puts beside its load and no reader used, "100 N/mm with 3 on top". Only the load's own clause is looked at, and
 * one that goes on from it: a description names many numbers that are none of the load's. */
const GOES_ON = /^\s*(?:(?:and|or|but|then)\s+)?(?:times|plus|minus|more|less|multiplied|divided|increased|raised|with|on\s+top|again|[x×*/+])(?![a-z])/i;
function besideLoad(read: string): string[] {
  const clauses = read.split(/[,;]\s+/).reduce<string[]>((all, clause) => (all.length && GOES_ON.test(clause) ? [...all.slice(0, -1), `${all.at(-1)}, ${clause}`] : [...all, clause]), []);
  return clauses.flatMap((clause) => { const level = levelNamed(clause); return loadsOf(level, clause).some((q) => q.dimension === "running load") ? unusedIn(clause, level) : []; });
}

const SENSE = /\b(?:a\s+)?(?:push|pull)\s+of\s+(?=[-−]?\s*\d)|\s+(?:in|under)\s+(?:compression|tension)\b|\b(?:in|under)\s+(?:a\s+)?(?:push|pull)\b/gi;
const FROM_ONE = new RegExp(String.raw`\bfrom\s+(?:${LOAD_FIGURE}|${MULTIPLE}|${NUMBER_SOURCE})\s+(?=(?:down\s+|up\s+)?to\b)`, "gi");
const BARE_LOAD = new RegExp(String.raw`\b(?:an?\s+|the\s+)?(?:load|pull|push)\s+of\s+${NUMBER_SOURCE}(?!\s*[a-z%°/.\d])`, "gi");
const TWO_LOADS = new RegExp(String.raw`(?<![\w.,/^#-])(?:${LOAD_FIGURE}|${NUMBER_SOURCE})\s*(?:-|–|,|and|or|to|,\s*(?:and|or))\s*(?=${LOAD_FIGURE})`, "gi");
/** Where a load was: one plain figure, which the reader of another case takes out with the words round it. */
const A_LOAD = "200 N/mm", SAID_TWICE = new RegExp(String.raw`(${LOAD_FIGURE})(?:\s*,)?\s*(?:(?:or|and|to|at|is|of)\s+)*${LOAD_FIGURE}`, "gi");
const TWO_TIMES = new RegExp(String.raw`(?<![\w.,/^#-])(?:between\s+)?(?:${NUMBER_SOURCE}|${MULTIPLE})\s*(?:-|–|and|or|to)\s*(?=${MULTIPLE})`, "gi");
/** "If the skin takes 240 N/mm": the load, said of what it pulls. */
const LOADED_WITH = new RegExp(String.raw`\b(?:if|when|once|while)\s+(?:(?:the|our|its|my|this)\s+)?(?:(?:wing|fuselage|tail|lower|upper|outer|inner|bottom|top|repaired|whole|flush)\s+)?(?:skin|panel|laminate|patch|repair|joint|part|plate|strip|structure|grips?|jaws?|clamps?|machine|actuator|jack|rig|ends?|we|i|you|it)\s+(?:(?:has|have)\s+to\s+|must\s+|only\s+|just\s+)?(?:takes?|sees?|gets?|carr(?:y|ies)|feels?|pulls?|puts?|holds?|bears?|is\s+(?:pulled|loaded)\s+(?:at|to|with|by))\s+(${LOAD_FIGURE})(?:\s+(?:away\s+from|out\s+of|from|off)\s+(?:the\s+)?(?:skin|spar|hole|wing|stringers?|frames?|ends?|sides?)\b)?(?!\s+back\b)`, "gi");
/** "If we cut it back to roughly 240 N/mm", "at the new lower load: 240 N/mm": the load, said of where it goes or how it compares. */
const BROUGHT_TO = new RegExp(String.raw`\b(?:if|when|once|after)\s+(?:(?:the|its|our)\s+)?(?:(?:applied|new|limit|design)\s+)?(?:load|pull|tension|it|we|i|you|they)\s+(?:comes?|drops?|cuts?|brings?|eases?|backs?|goes|go|settles?|is|falls?|lowers?|raises?|reduces?|rises?|gets?|turns?|dials?|(?:is|was|has|gets|got)\s+(?:relaxed|backed|dropped|cut|reduced|lowered|raised|brought|eased|taken|turned|come|gone|fallen|risen))(?:\s+(?:it|the\s+load|back|down|up|off|again|out))*\s+(?:to|at|on)\s+(?:(?:a|an|the|about|around|roughly|some|only|just|mere|new|lower|higher|smaller|larger|reduced|raised|slightly|much)\s+)*(${LOAD_FIGURE})`, "gi");
const COMPARING = new RegExp(String.raw`\b(at|under|with|for)\s+(?:(?:the|an?|our|its)\s+)?(?:(?:new|slightly|much|somewhat|far|even|more|less|by|now|then),?\s+)*(?:lower(?:ed)?|higher|smaller|larger|greater|reduced|raised|increased|decreased|relaxed|eased|trimmed|cut|modest|severe)(?:\s+(?:load|pull|tension))?\s*(?:[:,(]\s*)?(?:(?:i\.?e\.?|that\s+is|of|now),?\s+)?(${LOAD_FIGURE})`, "gi");
const TIMES_IT = new RegExp(String.raw`(?<![\w.,/^#-])${MULTIPLE}(?:\s+(?:of\s+)?(?:that|it|(?:(?:the|its|this|our|my)\s+)?(?:(?:applied|stated|present)\s+)?load))?(?![\w/])(?!\s+(?:of\s+)?(?:(?:the|its|our|my|this|that|each|every|an?)\s+)?(?!(?:load|pull|push|and|or|with|without|in|if|when|is|are|does|will|instead|then|now|on|under|at|for|applied|by)\b)[a-z])`, "gi");
/** The words of a question the page answers at the load it names, with that load as one plain figure: its multiple, its sense and what the page
 * quotes as not read are the load reader's, and name no other repair (amendment 13). */
export function withoutLoadAsked(text: string, quoted: readonly string[], loads = true): string {
  const kept: string[] = [], hidden = energyFigures(text).reduceRight((left, { start, end }) => `${left.slice(0, start)}⟦${"x".repeat(kept.push(text.slice(start, end)))}⟧${left.slice(end)}`, text); // a fracture energy is no load, and keeps its number
  return withoutLoads(hidden, quoted, loads).replace(/⟦(x+)⟧/g, (_, n: string) => kept[n.length - 1]);
}
function withoutLoads(text: string, quoted: readonly string[], loads: boolean): string {
  let out = loadsSpelled(text);
  const change = amountOnLoad(out);
  if (change) out = out.replace(change.phrase, `at ${change.words}`);
  for (const words of quoted) out = out.replace(new RegExp(words.trim().split(/\s+/).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+"), "i"), /\b(?:k?n|lbf?|kips?)\s*(?:\/|per\b)/i.test(words) ? A_LOAD : " ");
  if (quoted.length) out = out.replace(/\b(?:if|when)\s+(?:i|we|you)\s+multiply\s+(?:it|that|the\s+load)\s+by\b/i, " ");
  if (!loads) return out.replace(/ {2,}/g, " ");
  out = out.replace(new RegExp(MULTIPLE_BEHIND.source, "gi"), "$1").replace(new RegExp(TURNED_BEHIND.source, "gi"), "$1").replace(new RegExp(SIGNED_BEFORE.source, "gi"), "");
  return multipliedOut(out).replace(SENSE, " ").replace(FROM_ONE, "").replace(/(?<![\w\d.,])[-−]\s*(?=\d[\d.,]*\s*(?:k?n\/m|lbf?\/in|pli))/gi, "").replace(TWO_TIMES, "").replace(TIMES_IT, A_LOAD).replace(BARE_LOAD, A_LOAD).replace(TWO_LOADS, "").replace(SAID_TWICE, "$1").replace(LOADED_WITH, "at $1").replace(BROUGHT_TO, "at $1").replace(COMPARING, "$1 $2").replace(/\s+(?=[?,.!;])/g, "").replace(/ {2,}/g, " ");
}

/** The sentences of a message, each as the reader takes it and as it was written, and whether it asks for an answer or a run. */
const sentencesOf = (message: string, unit: string): { read: string; written: string; asks: boolean }[] => readable(message).replace(/\bi\.\s?e\.?(?!\w)/gi, "ie").replace(MEANT_BEHIND, ", ").split(SENTENCES).flatMap((sentence) => {
  const written = sentence.trim();
  return written ? [{ read: multipliedOut(withUnits(withoutFactor(withoutEnergies(written)), unit)), written, asks: (/\?$/.test(written) || ASKS.test(written)) && !SUPPOSES.test(written) }] : [];
});
/** What the person said before that may state a level, message by message, with each sentence as the reader takes it and as it was written. */
function sayings(before: readonly string[], held: RepairHeld, counts?: number): { read: string; written: string }[][] {
  const unit = held.report!.units.force;
  const all = before.map((message) => sentencesOf(message, unit).flatMap(({ read, written, asks }) => {
    const level = levelNamed(read), only = level.words !== null && level.times === 1 && level.unread === null && !loadsOf(level, read).length; // "the limit load" names a load and no level
    return asks || only || !read ? [] : [{ read, written }];
  }));
  // the load the repair is solved at was stated last: a load of an older description, change or supposition is no longer meant
  const own = ownLoads(held, counts), stated = all.findLastIndex((message) => message.some(({ read }) => { const loads = loadsOf(levelNamed(read), read); return loads.length > 0 && !amountOnLoad(read) && own(loads) === true; }));
  const carried = before.findLastIndex((message) => message.includes(LOAD_CHANGED)), last = Math.max(stated, carried + 1); // a change of the load carried out holds what was said up to it
  return all.map((message, i) => (i >= last ? message : message.filter(({ read }) => (REQUIRES.test(read) && !(i <= carried && amountOnLoad(read))) || !loadsOf(levelNamed(read), read).length)));
}
/** "The load must be 200 N/mm. Times 3, I mean": the multiple belongs to the sentence before it. */
const MEANT_BEHIND = /[?.!]\s+(?=(?:times|multiplied\s+by|doubled|tripled|quadrupled|halved)\b)/gi;
/** Whether loads stated are the load solved; or are it once the factor of safety is in it ("the load is 50 N/mm and the factor is 2", solved at
 * 100 N/mm), which may be how it was set: it is not guessed at, and the answer says which load the factor multiplies (amendment 14). */
const ownLoads = (held: RepairHeld, counts = 1) => (loads: readonly Quantity[]): boolean | null => {
  const own = held.report?.lap.load, base = own === undefined ? undefined : quantitiesIn(`${Math.abs(own)} ${held.report!.units.force}`)[0]?.base;
  return base === undefined ? null : loads.every((q) => q.dimension === "running load" && (same(q.base, base) || same(q.base * counts, base)));
};

/** What a question of the repair asks about: its own change or multiple of the load was answered then, and is no statement about the load. */
const ABOUT_REPAIR = /\b(?:adhesive|glue|bond\w*|elastic\w*|plastic\w*|yield\w*|hold(?:s|ing)?|carr(?:y|ies)|surviv\w*|withstand|fail\w*|break\w*|crack\w*|let(?:s|ting)?\s+go|shear|peel|stress\w*|strength|limit|margin|safe\w*|ok(?:ay)?|enough|pl(?:y|ies)|fib(?:re|er)s?|matrix|soften\w*|happens?|repair|patch)\b/i;
/** Where the talk has brought the load, sentence by sentence (`lib/load-steps.ts`). */
type Talked = { /** null where `problem` asks */ load: number | null; problem: string | null; /** how it was put together */ sum: string; said: string[]; /** sentences behind the load that are not counted in it, named with the answer */ aside: string[]; last: AskedLevel | null; steps: number; /** what was said of the load before `said` was taken back */ back: boolean; taken: string; /** a problem of a step, and not of the load stated alone */ asks: boolean };
/** The load the talk has come to: the one solved, until a load in figures takes its place; each change is put on it and each multiple multiplies
 * it, in the order said. Where a step may as well count from another load, `problem` names both loads and asks. `asked`: a load that an earlier
 * question named counts too, for what "the load" means in this one. */
function talked(before: readonly string[], held: RepairHeld, counts: number | undefined, asked = false): Talked {
  const report = held.report!, unit = report.units.force, force = unitText(unit), own = report.lap.load, isOwn = ownLoads(held, counts), one = `Give the load asked for as one number, in ${force}.`;
  type From = { load: number | undefined; base: string; parts: string[] };
  const solved = (): From => ({ load: own, base: `the ${own === undefined ? "" : shown(own)} ${force} stated`, parts: [] });
  const summed = ({ base, parts }: From): string => `${[base, ...parts.slice(0, -1)].join(", ")}${parts.length ? ` and ${parts.at(-1)}` : ""}`;
  let at = solved(), start = at, set: string | null = null, steps: SaidStep[] = [], said: string[] = [], aside: string[] = [], last: AskedLevel | null = null, problem: string | null = null, loadLast = true, itLoad = true, back = false, meant: number | null = null, taken = "", waits: string | null = null;
  const anew = (from: From, words: string | null, level: AskedLevel | null, why: string | null = null) => { at = from; start = from; set = words; steps = []; aside = []; said = words === null ? [] : [words]; last = level; problem = why; waits = null; back = false; meant = null; };
  /** The state with one more step on it. */
  const put = (from: From, read: Read, kind: SaidStep["kind"], times: number): From => {
    const load = read.plain!, more = Math.abs(load) - Math.abs(from.load!);
    if (kind === "change") return { load, base: from.base, parts: [...from.parts, `${shown(Math.abs(more))} ${force} ${more > 0 ? "more" : "less"}`] };
    return { load, base: `${shown(times)} times ${from.parts.length ? `${shown(from.load!)} ${force} (${summed(from)})` : from.base}`, parts: [] };
  };
  for (const message of before) {
    for (const { read: whole, written, asks } of sentencesOf(message, unit)) {
      const again = onceMore(whole), read = again !== whole && (amountOnLoad(again)?.sure || (levelNamed(whole).times === 1 && levelNamed(again).times !== 1)) ? percentStep(again) : percentStep(whole);
      const level = levelNamed(read), loads = loadsOf(level, read).filter((q) => q.dimension === "running load" || q.dimension === "force"), amount = loads.length ? amountOnLoad(read) : null, kind = amount ? "change" : loads.length ? "set" : "times";
      if (takesBack(written)) { // "forget that": what one thing said did is undone; of two, which one is not known
        if (said.length && (mayTakeBack(written) || (!(loadLast && itLoad) && speaksOfLoad(written) === null))) { problem ??= `“${quote(written)}” may be of the load, or of something else said before it. ${one}`; said.push(written); } // "never mind"; "what is peel?", "forget it"
        else if (steps.length + (set === null ? 0 : 1) > 1) problem = `“${quote(written)}” may be of all that was said of the load, or of the last of it. ${one}`; else { anew(solved(), null, null); back = true; taken = written; }
        continue;
      }
      if (!loads.length && level.times === 1) itLoad = !(turnsAway(written) ?? !itLoad); // what "it" is, behind this sentence
      if (asks && (kind === "set" ? !asked : ABOUT_REPAIR.test(written))) {
        // "what about 300 N/mm?", "can you set the load to 300 N/mm?": asked for and not carried out, it may be the load meant from here on
        const other = kind === "set" && !ABOUT_REPAIR.test(written) ? readAgainst(level, read, held, at.load)?.plain ?? null : null;
        if (ofSize(written)) loadLast = false; // "what is the bondline?", "halve it"
        const named = kind === "set" ? readAgainst(level, read, held, at.load)?.plain ?? null : null;
        if (named !== null) meant = named;
        if (other !== null && at.load !== undefined && !same(other, at.load)) { problem ??= `“${quote(written)}” may be the load from there on. ${one}`; said.push(written); }
        continue;
      }
      if (!loads.length && level.times === 1 && level.unread === null && !UNREAD_MULTIPLE.test(read)) { // no step that is read
        const unread = !said.length ? (!asks && loadLast && bareChange(withoutFactor(written)) ? "some" : "no") : !(asks && ABOUT_REPAIR.test(written)) ? unreadStep(withoutFactor(written), loadLast, /\?$/.test(written) || ASKS.test(written)) : "no";
        loadLast = speaksOfLoad(written) ?? loadLast;
        if (unread === "bare") waits = written;
        else if (unread === "some") { problem ??= `“${quote(written)}” is not read as a load. ${one}`; said.push(written); }
        else if (unread === "aside") aside.push(written);
        continue;
      }
      if (kind === "times" && ofOther(written)) { if (said.length) aside.push(written); loadLast = false; continue; }
      if (kind === "times" && !(loadLast && itLoad) && speaksOfLoad(written) === null) { problem ??= `“${quote(written)}” may be of the load, or of what was said before it. ${one}`; said.push(written); continue; } // "the overlap is 12.5 mm", "halve it"
      loadLast = itLoad = true;
      waits = null;
      if (kind === "set") {
        const found = readAgainst(level, read, held, at.load), beside = besideLoad(read), share = shareOfLoad(written);
        const bad = share !== null ? notALoad(share) : found?.problem ?? (beside.length ? notUsed(beside, unit) : null), load = found?.plain ?? null;
        if (!said.length && signedAmount(read) || said.length && load !== null && at.load !== undefined && load * at.load < 0 || said.length && !takesPlace(read, steps.length > 0 || problem !== null, problem === null && load !== null && at.load !== undefined && same(load, at.load))) {
          problem = `“${quote(written)}” may be the whole load, or a part or a change of it. ${one}`;
          said.push(written);
          continue;
        }
        if (isOwn(loads) === true) anew(solved(), null, null);
        else if (bad === null && load !== null) anew({ load, base: `the ${shown(load)} ${force} you said`, parts: [] }, written, level);
        else anew({ load: undefined, base: "", parts: [] }, written, level, bad ?? one);
        continue;
      }
      if (set !== null || steps.length) { // "the load is 300 N/mm", "that is 100 N/mm less than before": the same load told again, or it asks
        const told = problem === null && at.load !== undefined && own !== undefined ? against(level, read, held, [], own)?.plain ?? null : null, again = told !== null && same(told, at.load!), other = compares(written);
        if (again && other) continue;
        if (other || (again && set !== null && !commands(written))) problem ??= `“${quote(written)}” may be of the load said, or say how it came to be. ${one}`; // "it dropped by 100 N/mm", with 400 stated
      }
      said.push(written); last = level;
      if (meant !== null && at.load !== undefined && !same(meant, at.load)) problem ??= `“${quote(written)}” may be of ${shown(at.load)} ${force}, or of the ${shown(meant)} ${force} asked at before. ${one}`;
      const size = amount ? amount.sign * (loadIn(loads[0].value, loads[0].unit, unit) ?? NaN) : level.times, step: SaidStep = { kind, words: written, size };
      if (problem === null) {
        const found = against(level, read, held, [], at.load);
        if (!found || found.problem !== null || found.plain === null || level.also !== undefined) problem = found?.problem ?? one;
        else if ((set === null && !steps.length) || goesOn(step, steps, set)) at = put(at, found, kind, found.times);
        else {
          const from = steps.length ? start : solved(), other = from.load === undefined ? null : against(level, read, held, [], from.load), next = put(at, found, kind, found.times);
          const words = (one: From): string => `${shown(one.load!)} ${force} (${summed(one)})`;
          if (other?.plain != null && same(other.plain, found.plain)) at = next;
          else problem = `Which load do you mean: ${other?.plain != null ? `${words(put(from, other, kind, other.times))} or ` : ""}${words(next)}? ${one}`;
        }
      }
      steps.push(step);
    }
    if (message.includes(LOAD_CHANGED)) anew(solved(), null, null); // the change was carried out: the load solved holds what was said up to here
  }
  if (waits !== null) { problem ??= `“${quote(waits)}” is not read as a load. ${one}`; said.push(waits); }
  return { load: problem === null ? at.load ?? null : null, problem, sum: summed(at), said, aside, last, steps: steps.length, back, taken, asks: problem !== null && set === null };
}
const quote = (words: string, most = 70): string => { const plain = words.replace(/\s+/g, " ").replace(/[.!?;,\s]+$/, ""); return plain.length <= most ? plain : `${plain.slice(0, most - 3).replace(/\s+\S*$/, "")}…`; };

/** What the person said before of the load, with what was said right behind it and is not counted. */
function toldBack(at: RepairAt & { stated: Stated }): string {
  const aside = at.aside ?? [], more = aside.length - 2;
  return aside.length ? `${saidBefore(at.stated)} Not counted in the load: ${aside.slice(0, 2).map((words) => `“${quote(words)}”`).join(more > 0 ? ", " : " and ")}${more > 0 ? ` and ${more} more` : ""}.` : saidBefore(at.stated);
}

/** Words that point back to a load said before: "is it elastic at that load?", "does it hold then?". */
const POINTS_BACK = new RegExp(String.raw`\b(?:at|with|under|for|by|to|carry|carries|takes?|holds?|withstands?|bears?|supports?)\s+(?:that|those|such\s+an?)\s+(?:(?:same|new|lower|higher|other|last)\s+)?(?:loads?|pull|push|tension|value|level|figure|number|one)\b|\b(?:at|with|under|for|by|to|carry|carries|takes?|holds?|withstands?|bears?|supports?)\s+the\s+(?:same|last|previous|earlier|other|new)\s+(?:loads?|pull|push|value|level|figure|one)\b`
  + String.raw`|\b(?:load|pull|push|value|figure|one)\s+(?:(?:that|which)\s+)?(?:i|we)\s+(?:(?:have|had|['’]ve|just)\s+)*(?:said|say|named|gave|given|mention(?:ed)?|asked|told|wrote|typed)\b|\b(?:at|with|under|for|by|carry|take|hold|withstand)\s+(?:that|those)(?=\s*(?:$|[?!.,;]|(?:now|too|then|please|instead|as\s+well)\b))`
  + String.raw`|\bin\s+that\s+case\b|\b(?<!\bby\s+)(?:then|there)\s*[?!.]*\s*$`, "i");
export const pointsBack = (question: string): boolean => POINTS_BACK.test(question);
/** A question whose answer is a load: "when does the bond let go?", behind which "that load" is the page's answer and none the person said. */
const ASKS_A_LOAD = /\b(?:what|which|how\s+(?:much|high|big|large|hard))\b[^?]*\b(?:loads?|limit|carr(?:y|ies)|hold|take)\b|\bwhen\b|\b(?:largest|biggest|highest|maximum|max|elastic|breaking|failure)\s+(?:load|limit)\b/i;
/** "And at 200?", "what about 300 N/mm?", "and at twice the load?": a load and nothing else. */
const ONLY_A_LOAD = new RegExp(String.raw`^\W*(?:(?:and|so|then|but|ok(?:ay)?|now|or|(?:what|how)\s+about|what\s+if\s+it\s+(?:is|were|was))\W+)*((?:at|with|under|for)\s+)?((${LOAD_FIGURE})|${MULTIPLE}\s+(?:of\s+)?(?:the|that|its|this)(?:\s+load)?|(${NUMBER_SOURCE}))\s*(?:instead|then|now|too|as\s+well)?\W*$`, "i");
/** The question before such a message, asked again at its load: "is it still elastic?", "and at 200 N/mm?". Null where the message says more, or where
 * what stands before it is no question answered yes or no. A bare number needs its "at", and one up to 20 may be a multiple, so it is left. */
export function askedAt(message: string, talk: readonly string[]): string | null {
  const m = ONLY_A_LOAD.exec(message), [, at, words, figure, bare] = m ?? [];
  if (!m || !(/\?\s*$/.test(message) || /^\W*(?:and|(?:what|how)\s+about)\b/i.test(message)) || (bare !== undefined && (!at || readNumber(bare) <= 20))) return null;
  const said = (talk.at(-1) === message ? talk.slice(0, -1) : talk).map((text) => text.replace(LOAD_CHANGED, "").trim()), last = said.findLast((text) => !ONLY_A_LOAD.test(text));
  const asked = last === undefined ? undefined : readable(last).split(SENTENCES).map((s) => s.trim()).filter(Boolean).at(-1);
  if (!asked || !/\?$/.test(asked) || !YES_NO.test(asked)) return null;
  const question = asked.replace(/[\s?.!,;]+$/, ""), named = new RegExp(LOAD_FIGURE, "i").exec(question), before = new RegExp(String.raw`\s+(?:at|under|with|for)\s+(?:${LOAD_FIGURE}|${NUMBER_SOURCE}(?!\s*[\w%°/])|${MULTIPLE}\s+(?:of\s+)?(?:the|its|this)\s+load|(?:that|this|the|the\s+same)\s+(?:\w+\s+)?load|that)(?=\s|$)`, "i").exec(question);
  const unit = figure === undefined && bare !== undefined && named ? ` ${/[a-z].*$/i.exec(named[0].replace(/^(?:a\s+)?(?:load|push|pull)\s+of\s+/i, ""))![0]}` : "", load = `${words}${unit}`;
  if (before) return `${question.slice(0, before.index)} at ${load}${question.slice(before.index + before[0].length)}?`;
  if (named) return `${question.slice(0, named.index)}${load}${question.slice(named.index + named[0].length)}?`; // "does it carry 300 N/mm?"
  return `${question} at ${load}?`;
}
/** The load a question points back to where the talk stated none: the one an earlier question was asked at, "does it hold at 900 N/mm?"; or a question
 * back. Null where only the load solved was named, or where nothing was said before. */
function pointedAt(before: readonly string[], held: RepairHeld): { found: Read; words: string } | null {
  const report = held.report!, unit = report.units.force, which = { plain: null, times: 1, named: null, problem: `Which load do you mean? Give it as one number, in ${unitText(unit)}.` };
  for (const message of [...before].reverse()) {
    for (const { read, written } of sentencesOf(message, unit).reverse()) {
      const level = levelNamed(read);
      if (level.words !== null || loadsOf(level, read).length) return { found: against(level, read, held) ?? which, words: quote(written) };
      if (ASKS_A_LOAD.test(written)) return { found: which, words: quote(written) };
    }
    if (message.includes(LOAD_CHANGED)) return null; // the load solved is the one set there
  }
  return null;
}

/** What a crack is spoken of with, where no energy is named: "when mode I gives 0.3 N/mm", "0.3 N/mm to open the crack". */
const OF_A_CRACK = /\bmode\s+(?:i{1,3}|1|2|3|one|two|three)\b|\bcrack\w*|\bpeel\w*|\bfractur\w*|\bdelaminat\w*|\b(?:dcb|enf|elf|mmb)\b|\btear\w*|\btough\w*|\bcohesive\b/i;
const PLAIN_LOAD = new RegExp(String.raw`\b(?:at|under|carr(?:y|ies)|takes?|holds?|sees?|loads?(?:ed)?\s+(?:of|to|is|at|with|by)|(?:pull|push|tension|compression)(?:ed)?\s+(?:of|at|with|by))\s+(?:only\s+|just\s+|about\s+)?$`, "i");
/** The figure of a question that may be a fracture energy by its size: under a tenth of the repair's own load, beside a crack's words, or in no
 * place a load has. Null where it is plainly a load, "at 5 N/mm". */
function smallFigure(question: string, own: number): string | null {
  for (const m of question.matchAll(new RegExp(LOAD_FIGURE, "gi"))) {
    const before = question.slice(0, m.index), after = question.slice(m.index + m[0].length), crack = OF_A_CRACK.test(question);
    const value = NUMBER_AT.exec(m[0]), small = value !== null && readNumber(value[0]) < own / 10;
    if (small && (crack || /^\s+to\s+[a-z]/i.test(after) || !(PLAIN_LOAD.test(before) || /^\s*(?:loads?|pull|push|tension|compression)\b/i.test(after) || /^\s*(?:a\s+)?(?:load|pull|push)\s+of\b/i.test(m[0])))) return m[0];
  }
  return null;
}
const NUMBER_AT = new RegExp(NUMBER_SOURCE, "i");
/** What a load is of, where its words say: two loads of two kinds stand side by side, and the later takes nothing from the earlier. */
const LOAD_KIND = /\b(ultimate|limit|proof|design|crash|gust|landing|cruise|service|fatigue|burst|peak|max(?:imum)?|worst|emergency|static|must|has\s+to|have\s+to|needs?|requires?|required|requirement)\b/i;
const OF_A_KIND = /\b(?:ultimate|limit|proof|design|crash|gust|landing|cruise|service|fatigue|burst|peak|max(?:imum)?|other|last|first|previous)\s+(?:load|one|case|pull|push)\b(?![^.;]*\b(?:is|are|was|=)\b)/i;
const MORE_THAN = /\b(?:higher|larger|greater|bigger|more|above|over|beyond)\b(?:\s+than)?\s+(?:the|that|this|its|it)\b/i;
const PUTS_RIGHT = /\b(?:sorry|oops|i\s+mean(?:t)?|actually|correction|rather|instead|wrong|scratch)\b|^\W*no\b/i;
/** The largest load the talk stated of the repair over `than`, since a load was last set or taken back. It still stands behind a later one where it is
 * of a kind of its own, "the ultimate load is 400 N/mm", "the limit load is 90 N/mm"; behind "the load is 400", "the load is 200" it is one put
 * right, which the answer names (amendment 18). Null where none is larger. */
function mostSaid(before: readonly string[], held: RepairHeld, than: number): { plain: number; words: string; stands: boolean; asks: boolean } | null {
  const unit = held.report!.units.force;
  let all: { plain: number; words: string; kind: string | null; asks: boolean }[] = [];
  for (const message of before) {
    for (const { read, written, asks } of sentencesOf(message, unit)) {
      if (takesBack(written)) { all = []; continue; }
      const level = levelNamed(read);
      const kind = LOAD_KIND.exec(written)?.[1].toLowerCase() ?? null, loads = loadsOf(level, read).filter((q) => q.dimension === "running load"), multiple = level.times !== 1 || level.also !== undefined || UNREAD_MULTIPLE.test(read) || amountOnLoad(read) !== null || MORE_THAN.test(read);
      if (asks || (kind === null && amountOnLoad(read) !== null) || (!loads.length && !(multiple && kind !== null))) continue; // a change of the load, or a multiple of no kind, is worked where the talk is (amendment 17)
      const found = against(level, read, held), plain = found?.problem === null ? found.plain : null;
      // a multiple of another load than the repair's own ("3 times the limit load"), a range or two loads give none that is known: asked about
      const sure = plain !== null && !(multiple && OF_A_KIND.test(read)), sizes = loads.map((q) => Math.abs(loadIn(q.value, q.unit, unit) ?? 0));
      const size = sure ? plain! : Math.max(...sizes, multiple ? Number.MAX_VALUE : 0);
      all.push({ plain: size, words: quote(written, 110), kind, asks: !sure });
    }
    if (message.includes(LOAD_CHANGED)) all = [];
  }
  const most = all.reduce<(typeof all)[number] | null>((a, b) => (Math.abs(b.plain) > (a ? Math.abs(a.plain) : than) && !same(Math.abs(b.plain), than) ? b : a), null);
  if (!most) return null;
  const later = all.slice(all.indexOf(most) + 1);
  return { plain: most.plain, words: most.words, asks: most.asks, stands: !later.some((one) => one.kind === most.kind || PUTS_RIGHT.test(one.words)) };
}
const PER_WIDTH_UNIT = /(?:\b|\d)(?:[kmg]?n|(?:kilo)?newtons?|lbs?|lbf|pounds?|kips?)\s*(?:\/|per\b|\ba\b)\s*(?:mm|cm|m|in|inch|millimet(?:er|re)|met(?:er|re)|centimet(?:er|re))\b(?!\s*(?:²|\^?2))|\bpli\b/i;
const SCALES_LOAD = /\b(?:twice|thrice|doubl\w*|tripl\w*|quadrupl\w*|times|half|halv\w*|per\s*cent|percent|fold)\b|\d\s*(?:%|x\b|×)/i;
/** A whole force or a stress, which may be the load told another way: "35 kN over the width", "700 MPa in the skin"; not a value of a material. */
const WHOLE_FORCE = /\d\s*-?\s*(?:[kmg]?n|(?:kilo)?newtons?|lbs?|lbf|pounds?|kips?|kgf?|tonnes?|tons?)\b/i, STRESS = /\d\s*-?\s*(?:[kmg]pa|[km]?psi|[km]si|n\s*\/\s*mm\s*(?:²|\^?2)|bar)(?![a-z])/i;
const MATERIALS_VALUE = /\b(?:modul\w+|stiffness\w*|strengths?|allowables?|poisson\w*|e\d*|g\d*|yields?|adhesive|glue|film|resin|epoxy|prepreg)\b/i;
/** A number beside a word of the load, with no unit or a whole force's, "the ultimate load is 400", "a pull of 60 kN", or in words. */
const BARE_NUMBER = /(?<![\w./-])\d[\d.,]*(?![\d.,]*\s*-?\s*(?:mm|cm|m\b|in\b|inch|mils?\b|°|deg|steps?|pl(?:y|ies)|[kmg]?pa\b|[km]?psi|[km]si\b|c\b|f\b|hours?|cycles?|days?|years?|repairs?|ledges?))|\b(?:hundred|thousand)\b/i;
const LOAD_WORD = /\b(?:loads?|loaded|loading|pull\w*|push\w*|tension|compression|gusts?)\b/i;
/** Every sentence of the talk that speaks of a load by a figure per width or a multiple, and that neither the answer names nor was judged at. The
 * readers know a closed list of forms, and another form is always found: so what they pass over is named here, and no Yes stands beside a load
 * left out in silence (amendment 18). A load an earlier question named is told too, for a load can be stated with a question mark; what was taken back or set since is not told again. */
export function loadsLeftOut(ask: RepairAsk, held: RepairHeld, at: RepairAt | null, lines: readonly string[]): string | null {
  if ((ask.route !== "repair-result" && ask.route !== "repair-reference") || !ask.level || !held.report) return null;
  const unit = held.report.units.force, judged = at?.plain ?? held.report.lap.load, told = lines.join(" ");
  let left: string[] = [];
  for (const message of ask.level.all ?? ask.level.before) {
    for (const { written } of sentencesOf(message.replace(LOAD_CHANGED, " "), unit)) {
      if (takesBack(written)) { left = []; continue; }
      const text = withoutEnergies(written), figure = PER_WIDTH_UNIT.test(text) || WHOLE_FORCE.test(text) || (STRESS.test(text) && (LOAD_WORD.test(text) || LOAD_KIND.test(text) || !MATERIALS_VALUE.test(text))) || (LOAD_WORD.test(text) && BARE_NUMBER.test(text)), scaled = SCALES_LOAD.test(text) && LOAD_WORD.test(text);
      if (!(figure || scaled)) continue;
      const figures = quantitiesIn(text).filter((q) => q.dimension === "running load").map((q) => loadIn(q.value, q.unit, unit));
      const same_ = !scaled && figures.length > 0 && figures.length === (text.match(new RegExp(PER_WIDTH_UNIT.source, "gi")) ?? []).length && !/\b(?:between|from|to|and|or|add\w*|more|less|plus|minus)\b|\d\s*[-–]\s*\d/i.test(text) && judged !== undefined && figures.every((n) => n !== null && same(Math.abs(n), Math.abs(judged)));
      const words = quote(written, 90);
      if (!same_ && !told.includes(quote(written, 60).replace(/…$/, "")) && !left.includes(words)) left.push(words);
    }
    if (message.includes(LOAD_CHANGED)) left = [];
  }
  if (!left.length) return null;
  const named = left.slice(-5), more = left.length - named.length;
  return `Also said before, and not judged at here: ${named.map((w) => `“${w}”`).join(", ")}${more ? ` and ${more} more` : ""}. To have a load judged, ask again with it as one number, in ${unitText(unit)}.`;
}
/** The figures of the talk and the question that were taken for a fracture energy and not for a load, told with the answer so that none is left
 * out in silence. Null where there is none. */
export function energiesTold(ask: RepairAsk): string | null {
  if ((ask.route !== "repair-result" && ask.route !== "repair-reference") || !ask.level) return null;
  const { before, question } = ask.level, from = before.findLastIndex((message) => message.includes(LOAD_CHANGED)) + 1;
  const figures = [...new Set([...before.slice(from), question].flatMap((text) => energyFigures(text).map(({ start, end }) => text.slice(start, end).replace(/\s+/g, " "))))];
  if (!figures.length) return null;
  const shownOnes = figures.slice(-3), more = figures.length - shownOnes.length;
  return `Read as a fracture energy or a peel strength, and not as a load: ${shownOnes.join(", ")}${more ? ` and ${more} more` : ""}.`;
}

/** The level an answer is judged at: the question's own; else the repair's own load. What the talk said of the load before counts in the place of the
 * repair's own only where the question points back to it, or where it asks more of the repair ("it must take 1,400 N/mm"), so that no warning is lost:
 * a load below the repair's own never gives it a Yes that the repair's own load does not have (amendment 18). It is then named as not judged at. */
export function levelOf(ask: RepairAsk, held: RepairHeld): RepairAt | null {
  let at = levelSaid(ask, held);
  const own = held.report?.lap.load;
  if (own === undefined || (ask.route !== "repair-result" && ask.route !== "repair-reference") || !ask.level || (at && !at.stated)) return at;
  const { counts } = recordOf(ask.safety), force = unitText(held.report!.units.force), back = POINTS_BACK.test(ask.level.question);
  const words = (load: number, times: readonly number[], of: number): string => `${shown(load)} ${force}${times.length ? ` (${times.map((n) => `${shown(n)} times `).join("")}${shown(of)} ${force})` : ""}`;
  if (back) {
    const said = pointedAt(ask.level.before, held);
    if (said && !(at?.plain != null && said.found.plain !== null && same(at.plain, said.found.plain)) && !(at?.stated && at.stated.words.includes(said.words))) {
      const { plain, times, named } = said.found, load = plain === null ? null : plain * (counts ?? 1);
      return { ...said.found, load, words: load === null ? "" : words(load, [...(counts === undefined ? [] : [counts]), ...(times === 1 ? [] : [times])], named ?? own), stated: { level: null, words: said.words, earlier: true, load: true }, others: [] };
    }
    return at;
  }
  const most = at?.plain === null ? null : mostSaid(ask.level.before, held, Math.max(Math.abs(own), Math.abs(at?.plain ?? 0)));
  if (most && !at?.stated?.words.includes(quote(most.words, 110))) {
    const load = most.plain * (counts ?? 1), stated = { level: null, words: most.words, earlier: true, load: true }, rest = [...(at?.stated ? [at.stated] : []), ...(at?.others ?? [])].filter((s) => !s.words.includes(most.words));
    if (most.stands && most.asks) return { load: null, plain: null, times: 1, named: null, words: "", stated, others: rest, problem: `Which load do you mean by “${quote(most.words)}”? Give it as one number, in ${force}.` };
    if (most.stands) return { load, plain: most.plain, times: 1, named: most.plain, problem: null, words: words(load, counts === undefined ? [] : [counts], most.plain), stated, others: rest };
    if (at && !at.others.some((s) => s.words.includes(most.words))) at = { ...at, others: [...at.others, stated] };
  }
  if (!at || at.plain === null || Math.abs(at.plain) > Math.abs(own) || same(Math.abs(at.plain), Math.abs(own))) return at;
  const load = own * (counts ?? 1);
  return { load, plain: own, times: 1, named: null, problem: null, words: words(load, counts === undefined ? [] : [counts], own), stated: null, others: [at.stated!, ...at.others] };
}

/** The level the question or the talk before it names, whatever load the repair has: the question's own, else what was said last. Null where neither
 * names one. */
function levelSaid(ask: RepairAsk, held: RepairHeld): RepairAt | null {
  if ((ask.route !== "repair-result" && ask.route !== "repair-reference" && ask.route !== "repair-command") || !ask.level || !held.report) return null;
  const { before } = ask.level, question = withoutEnergies(ask.level.question), report = held.report, force = unitText(report.units.force);
  const { counts } = recordOf("safety" in ask ? ask.safety : undefined);
  const worded = (found: Read, stated: Stated | null, others: Stated[]): RepairAt => {
    const load = found.plain === null ? null : found.plain * (counts ?? 1), over = [counts, found.times === 1 ? undefined : found.times].filter((n) => n !== undefined);
    const words = load === null ? "" : `${shown(load)} ${force}${over.length ? ` (${over.map((n) => `${shown(n)} times `).join("")}${shown(found.named ?? report.lap.load!)} ${force})` : ""}`;
    return { ...found, load, words: found.sum && load !== null ? `${shown(load)} ${force} (${counts === undefined ? found.sum : `${shown(counts)} times ${shown(found.plain!)} ${force}, ${found.sum}`})` : words, stated, others };
  };
  const asked = withUnits(withoutFactor(question), report.units.force);
  const topic = ask.route === "repair-command" ? null : ask.topic;
  const share = shareOfLoad(question);
  if (share !== null) return worded({ plain: null, times: 1, named: null, problem: notALoad(share) }, null, []);
  const spelled = IN_WORDS.exec(asked);
  if (spelled) return worded({ plain: null, times: 1, named: null, problem: notALoad(spelled[0].trim()) }, null, []);
  const own = against(levelNamed(asked), asked, held, ofTheFactor(question)) ?? (topic === "plystress" ? null : bareAt(asked, held, "load" in ask && ask.load !== undefined));
  const relative = own?.problem === null && (own.sum !== undefined || own.range !== undefined || (own.times !== 1 && own.named === null));
  if (own && relative && report.lap.load !== undefined) { // of the load stated, unless the talk has come to another since
    const talk = talked(before, held, counts, true), stated = `the ${shown(report.lap.load)} ${force} stated`, one = `Give the load asked for as one number, in ${force}.`;
    if (talk.load === null || !same(talk.load, report.lap.load)) {
      const other = talk.load === null ? "the one said before" : `${shown(talk.load)} ${force}`, times = (load: number): string => `${shown(load * own.times)} ${force}`;
      return worded({ plain: null, times: 1, named: null, problem: own.sum !== undefined ? `More or less than which load: ${stated}, or ${other}? ${one}`
        : own.range !== undefined || talk.load === null ? `Of which load: ${stated}, or ${other}? ${one}`
        : `${shown(own.times)} times which load: ${stated}, which makes ${times(report.lap.load)}, or ${other}, which makes ${times(talk.load)}? ${one}` }, null, []);
    }
  }
  const doubtful = own?.plain != null && report.lap.load !== undefined && Math.abs(own.plain) < Math.abs(report.lap.load) ? mayBeEnergy(question) ?? smallFigure(question, Math.abs(report.lap.load)) : null;
  if (doubtful) return worded({ plain: null, times: 1, named: null, problem: `Is ${doubtful.trim()} a load or a fracture energy? Give the load asked for as one number, in ${force}.` }, null, []);
  if (own) return worded(own, null, []);
  const unread = topic === null && ask.route === "repair-reference" ? null : UNREAD_MULTIPLE.exec(asked);
  if (unread && report.lap.load !== undefined) return worded({ plain: null, times: 1, named: null, problem: `Which load do you mean by “${unread[0]}”? Give it in figures, such as 2.5 times the load.` }, null, []);
  const loose = topic !== null && saidFactor(question) !== "named" && !quantitiesIn(asked).length ? numbersLeft(levelInFigures(asked), [], "load").map((n) => n.text).filter((n) => YES_NO.test(asked) || (SCALED.test(n) && PULLED.test(asked))) : [];
  if (loose.length && report.lap.load !== undefined) return worded({ plain: null, times: 1, named: null, problem: `${loose.map((n) => `“${n}”`).join(" and ")} ${loose.length > 1 ? "are" : "is"} not used. Give a load as one number with its unit, such as “200 ${force}”.` }, null, []);
  const said = sayings(before, held, counts), found = statedLevels(asked, said.map((message) => message.map((s) => s.read).join(" ")).filter(Boolean), ownLoads(held, counts), true).filter((s) => s.earlier);
  // the newest load said, with a number beside it that was not used, is no load known: said so, whatever load is solved
  const newest = said.flat().findLast(({ read }) => loadsOf(levelNamed(read), read).some((q) => q.dimension === "running load")), left = newest ? besideLoad(newest.read) : [];
  const shared = newest ? shareOfLoad(newest.written) : null;
  if (newest && (left.length || shared !== null)) {
    const words = newest.written.replace(/\s+/g, " ").replace(/[.!?;,\s]+$/, "");
    return worded({ plain: null, times: 1, named: null, problem: shared !== null ? notALoad(shared) : notUsed(left, report.units.force) }, { level: null, words: words.length <= 110 ? words : `${words.slice(0, 107).replace(/\s+\S*$/, "")}…`, earlier: true, load: true }, []);
  }
  // more than one thing said of the load: worked one on the other in the order said, or asked about; never the last of them alone
  const talk = talked(before, held, counts);
  if (talk.said.length > 1 || (talk.said.length > 0 && (talk.asks || talk.back || !found.length))) {
    const words = talk.said.map((s) => quote(s)).join("”, then “"), others = found.filter((s) => !talk.said.some((said) => quote(said, 110).includes(s.words.replace(/^…|…$/g, "")) || s.words.includes(quote(said))));
    if (talk.load === null) return worded({ plain: null, times: 1, named: null, problem: talk.problem }, { level: null, words, earlier: true, load: true }, others);
    return worded({ plain: talk.load, times: 1, named: talk.load, problem: null, sum: talk.sum, aside: talk.aside }, { level: talk.last, words, earlier: true, load: true }, others);
  }
  if (talk.back && !talk.said.length) return report.lap.load === undefined ? null : worded({ plain: report.lap.load, times: 1, named: null, problem: null }, { level: null, words: quote(talk.taken), earlier: true, load: true }, []); // "forget that": said, for it is judged at the load stated again
  if (!found.length) return null;
  // told back as it was written: the reader's text has the factors taken out and the units put in
  const told = found.map((s): Stated => {
    const core = s.words.replace(/^…|…$/g, ""), from = said.flat().findLast(({ read }) => read.replace(/\s+/g, " ").includes(core));
    const text = from?.written.replace(/\s+/g, " ").replace(/[.!?;,\s]+$/, "");
    return text && text.length <= 110 ? { ...s, words: text } : s;
  });
  // a multiple said before the load was set is of the load before it ("say the load is doubled", then "set the load to 200 N/mm"): it is told
  // back and not multiplied into the new one, which may well hold it already
  const solvedAt = ownLoads(held, counts), carried = before.findLastIndex((message) => message.includes(LOAD_CHANGED)) + 1, set = Math.max(carried, said.findLastIndex((message) => message.some(({ read, written }) => { const loads = loadsOf(levelNamed(read), read); return SETS_LOAD.test(written) && loads.length > 0 && solvedAt(loads) === true; })));
  const older = (s: Stated, i: number): boolean => !s.load && !s.level?.quantities.length && said.findLastIndex((message) => message.some(({ read }) => read.replace(/\s+/g, " ").includes(found[i].words.replace(/^…|…$/g, "")))) < set;
  const read = told.map((s, i) => worded((s.level && !older(s, i) && against(s.level, found[i].words, held)) || { plain: null, times: 1, named: null, problem: null }, s, []));
  const at = read.reduce((a, b) => (Math.abs(b.load ?? 0) > Math.abs(a.load ?? 0) ? b : a)); // of two, the larger is judged and the other named
  return { ...at, others: told.filter((s) => s !== at.stated), aside: talk.aside };
}

const PLIES_BREAK = /\b(?:pl(?:y|ies)|fib(?:er|re)s?|matrix|laminate)\b[^?]*\b(?:fail\w*|break\w*|broke\w*|crack\w*|split\w*|damag\w*)\b/i;
const CARRIED = /\b(?:carr(?:y|ies)|holds?|tak(?:e|es)|withstands?|supports?|survives?|bears?)\b/i;
/** "Is it still elastic at 200 N/mm past the hole?" asks whether it is elastic, whatever else is past something. */
export const STAYS_ELASTIC = /\b(?:still|stays?|remains?)\s+elastic\b/i;
const LIMIT_NAMED = /\b(?:limit|elastic|yield\w*)\b/i, PAST_LIMIT = /\b(?:past|beyond|over|above|exceed\w*|yield\w*|reach\w*|pass(?:es|ed)?)\b/i;
const BOND_NAMED = /\b(?:bond(?:s|ed|\s?line)?|adhesive|glue(?:\s?line)?)\b/i;
/** "Is it elastic?", which with no load asks what the word means here, and with one said before asks it of the repair. */
const IS_IT_ELASTIC = /^\W*(?:(?:so|and|then|but|ok(?:ay)?)\W+)*(?:is|will|would|does|do|are)\s+(?:it|this|that|(?:the|my|our|this)\s+repair)\b[^?]*\belastic\b/i;
/** "Will the repair take 600 N/mm?", which goes to the pages where it names no load. */
const REPAIR_HOLDS = /\b(?:will|would|does|do|can|could)\s+(?:it|this|that|(?:the|my|our|this)\s+(?:repair|patch))\s+(?:still\s+)?(?:carry|hold|take|withstand|support|survive|bear|fail|break|give\s+way|come\s+apart)\b/i;
/** The question an answer at a level is of. Asked yes or no at a load, "does a ply break at 300 N/mm?", "will the bond hold at twice the load?"
 * and "does it carry 900 N/mm?" are of the runs the page holds, where without a load the pages or the hand calculation answer. */
function askedOfRuns(ask: RepairAsk, held: RepairHeld): RepairAsk {
  if ((ask.route !== "repair-result" && ask.route !== "repair-reference") || !ask.level) return ask;
  const { question } = ask.level, text = withoutFactor(question), runs = held.plies && !held.pliesStale;
  const broken = (): Partial<ResultAsk> => ({ failed: true, ...(/\bfib(?:er|re)s?\b/i.test(text) ? { crack: "fibre" as const } : /\bmatrix\b|\bcrack/i.test(text) ? { crack: "matrix" as const } : {}) });
  const rest = { route: "repair-result" as const, level: ask.level, ...(ask.text !== undefined ? { text: ask.text } : {}), ...(ask.safety !== undefined ? { safety: ask.safety } : {}) };
  if (!YES_NO.test(text) || (ask.route === "repair-result" && ask.pushed)) return ask;
  if (ask.topic === null) { // read as a question of what a thing is, where at a load it asks what has become of the bond there
    if (REPAIR_HOLDS.test(text)) return { ...rest, topic: runs ? "carries" : "verdict" };
    if (!BOND_NAMED.test(text) && !IS_IT_ELASTIC.test(text)) return ask;
    if (LIMIT_NAMED.test(text)) return { ...rest, topic: "elastic", ...(PAST_LIMIT.test(text) && !STAYS_ELASTIC.test(text) ? { past: true as const } : {}) };
    return HOLDS.test(text) || FAILS.test(text) ? { ...rest, topic: "bond" } : ask;
  }
  if (ask.topic === "carries" && !(ask.route === "repair-result" && ask.failed) && PLIES_BREAK.test(text)) return { ...rest, topic: "carries", ...broken() };
  if (ask.topic === "verdict" && BOND_NAMED.test(text) && (held.bond || runs) && !LIMIT_NAMED.test(text)) return held.bond ? { ...rest, topic: "bond" } : ask;
  if (ask.topic === "verdict" && (CARRIED.test(text) || REPAIR_HOLDS.test(text)) && runs) return { ...rest, topic: "carries" };
  return ask.route === "repair-reference" && ["bond", "carries", "peel", "limit", "first", "ply"].includes(ask.topic) ? { ...rest, topic: ask.topic } : ask;
}

/** A question as the page answers it: of the runs where it names a load that can be read. */
export function runsAsked(ask: RepairAsk, held: RepairHeld): RepairAsk {
  const at = levelOf(ask, held);
  return at && at.load !== null ? askedOfRuns(ask, held) : ask;
}

/** The question with its level in it: of the runs where they answer it (`askedOfRuns`), a question of the elastic limit or of a verdict judged at
 * an earlier message's level, and one of the load carried, where no such run is made, answered as a verdict. */
export function putIn(asked: RepairAsk, at: RepairAt | null, held: RepairHeld): RepairAsk {
  const ask = at && at.load !== null ? askedOfRuns(asked, held) : asked;
  if (!at || ask.route !== "repair-result") return ask;
  // the runs that follow a repair to its end raise a pull, so a push named is not answered from them, wherever it was said
  if ((ask.topic === "bond" || ask.topic === "carries") && at.load !== null && at.load < 0 && !((held.report!.lap.load ?? 1) < 0)) return { ...ask, pushed: true };
  const alone = ask.topic === "carries" && !ask.pushed && !held.plies && (held.pliesNeeds ?? null) === null;
  const { counts } = recordOf(ask.safety), judges = ask.topic === "elastic" || ask.topic === "verdict";
  const left = !ask.load && ask.times === undefined && !ask.unread, turned = at.plain !== null && at.plain < 0 && (ask.load?.value ?? -1) > 0; // a load the question names and its reader left, or took without its sense
  const unsaid = at.problem !== null && !ask.unread && (!at.stated || at.stated.level === null); // of an earlier message, a number beside its load that was not used
  const named = ask.load && (ask.load.unit ? loadIn(ask.load.value, ask.load.unit, held.report!.units.force) ?? NaN : ask.load.value), read = (named ?? held.report!.lap.load ?? NaN) * (ask.times ?? 1), other = !at.stated && at.named !== null && at.times !== 1 && at.load !== null && !same(Math.abs(read), Math.abs(at.load)); // "1.5 x 200 N/mm", of which its reader takes the 200
  if (!alone && !(judges && (other || unsaid || at.sum !== undefined || at.range !== undefined || at.stated || left || turned || (counts !== undefined && at.load !== null)))) return ask; // with a factor its multiple is read apart: half the load times 2 is no level left out
  const { load: _, times: _t, unread: _u, ...rest } = ask, times = at.times * (counts ?? 1);
  if (judges && unsaid) return { ...rest, unread: at.stated ? `${saidBefore(at.stated)} ${at.problem!}` : at.problem! }; // of two loads its own reader takes the last, and of a multiple not read none
  if (at.plain === null) return alone ? { ...ask, topic: "verdict", ...(at.stated || !at.problem ? {} : { unread: at.problem }) } : ask;
  const load = at.named !== null ? { load: { value: at.named } } : at.plain < 0 !== (held.report!.lap.load ?? 1) < 0 ? { load: { value: at.plain / at.times } } : {};
  return { ...rest, topic: alone ? "verdict" : ask.topic, ...load, ...(times === 1 && counts === undefined ? {} : { times }) };
}

/** What a comparison gives: whether what was asked about has happened at the load (null where it is not known), in words, and what it rests on. */
type Judged = { happened: boolean | null; words: string; rests: string[] };

/** The run with the plies damaging held against a load: whether the repair carries it. Of a repair with a low and a high, the low one. Where the
 * load it holds may be too high (`loadWarned`), it is not known to carry a load under it: `warned`, and the words say so. Nor is it where a finer mesh
 * holds less (`lowerMesh`); of a range, whose low is carried on the first mesh alone, by as much less as the finer one holds of the stated values. */
function carriedAt(load: number, plies: PliesReport, held: RepairHeld): { carried: boolean | null; words: string; warned: string } {
  const run = carriedData(plies), force = unitText(plies.units.force), low = typeof run.high === "number" ? ", with the values stated at their low" : "";
  const next = typeof run.not_held === "number" ? ` and does not hold ${shown(run.not_held)} ${force}` : "";
  const carried = load <= run.held! ? true : typeof run.not_held === "number" && load < run.not_held ? null : false;
  const warned = carried ? loadWarned(plies, held.pliesFiner, held.pliesSettle) : "";
  if (warned) return { carried: null, warned, words: `The run with the plies damaging gives ${shown(run.held!)} ${force}${next}${low}. ${warned}` };
  const lower = carried ? lowerMesh(plies, held.pliesFiner, held.pliesSettle) : null, less = lower !== null && load > run.held! * (lower.held / plies.load.held);
  return { carried: less ? null : carried, warned, words: `Carried with its plies damaging, the repair holds ${shown(run.held!)} ${force}${next}${low}.${less ? ` ${lower.words}` : ""}` };
}

/** What had failed at a load, from the levels the run was solved at: known where the one at or under it and the one at or over it agree. */
function failedAt(load: number, plies: PliesReport, crack: "fibre" | "matrix" | undefined, size: string, finer: readonly (PliesReport | null | undefined)[] = []): Judged {
  const force = unitText(plies.units.force), levels = [...plies.levels].sort((a, b) => a.load - b.load);
  const under = levels.findLast((l) => l.load <= load), over = levels.find((l) => l.load >= load);
  const has = (l: PliesReport["levels"][number]): boolean => (crack !== "fibre" && l.matrix_cracked > 0) || (crack !== "matrix" && l.fibre_broken > 0) || (!crack && (l.delamination_parted ?? 0) > 0);
  const as = plies.range ? " This is the run with the values as stated." : "";
  const yes = crack === "matrix" ? "the matrix is cracked" : crack === "fibre" ? "fibres are broken" : "plies have cracked", no = crack === "matrix" ? "no matrix is cracked" : crack === "fibre" ? "no fibres are broken" : "no ply has cracked";
  const rests = (l: PliesReport["levels"][number], what: string) => [`The run with the plies damaging was solved at ${shown(l.load)} ${force}, and ${what} there.${as}`];
  if (under && has(under)) return { happened: true, words: `${yes} at ${size}`, rests: rests(under, yes) };
  // a finer mesh of the page where it has happened leaves it open
  const other = over && !has(over) ? finer.flatMap((run) => (run && run.units.force === plies.units.force ? [failedAt(load, run, crack, size)] : [])).find((one) => one.happened) : undefined;
  if (other) return { happened: null, words: `it is not settled at ${size}`, rests: [...rests(over!, no), other.rests[0].replace(/^The run/, "On a finer mesh the run")] };
  if (over && !has(over)) return { happened: false, words: `${no} at ${size}`, rests: rests(over, no) };
  if (under && over) return { happened: null, words: `it is not settled at ${size}`, rests: [`In the run with the plies damaging, ${no} at ${shown(under.load)} ${force} and ${yes} at ${shown(over.load)} ${force}. ${size} is between the two.${as}`] };
  return { happened: null, words: `it is not known at ${size}`, rests: under ? [`The run with the plies damaging ends at ${shown(under.load)} ${force}, where ${no}.${as}`] : [] };
}

const reached = (load: number, limit: number | null | undefined): boolean | null => (typeof limit !== "number" || (load < 0) !== (limit < 0) ? null : Math.abs(load) >= Math.abs(limit));

/** What a card worked at the load stated says where the question, or the talk before it, names another: a suggestion's, a search's and a sweep's
 * numbers, which no comparison moves. Null where none is named. */
export function notAtAsked(question: string, before: readonly string[], held: RepairHeld): string | null {
  const own = held.report?.lap.load, at = own === undefined ? null : levelOf({ route: "repair-command", command: "solve", level: { question, before } }, held);
  if (!at || own === undefined || (at.plain !== null && same(at.plain, own))) return null;
  const force = unitText(held.report!.units.force), told = at.stated ? `${toldBack({ ...at, stated: at.stated })} ` : "";
  return `${told}This is worked at the ${shown(own)} ${force} stated${at.plain === null ? `. ${at.problem ?? ""}`.trimEnd() : `, not at ${shown(at.plain)} ${force}. Set the load to ${shown(at.plain)} ${force} to have it worked there.`}`;
}

/** What was asked about held against the load. Null where the page holds nothing to compare with. */
function judge(ask: Extract<RepairAsk, { route: "repair-result" | "repair-reference" }>, held: RepairHeld, load: number): Judged | null {
  const report = held.report!, force = unitText(report.units.force), size = `${shown(load)} ${force}`, unit = report.units.force;
  const slice = held.slice?.units.force === unit ? held.slice : null, bond = held.bond?.units.force === unit ? held.bond : null, plies = held.plies && !held.pliesStale && held.plies.units.force === unit ? held.plies : null;
  const more = ask.route === "repair-result" ? ask : null, open = slice !== null && pliesNotChecked(slice) !== ""; // open: a ply held to no strength may be past it
  const limit = (at: number | null | undefined, yes: string, no: string, rests: (at: string) => string): Judged | null => {
    const past = reached(load, at);
    return past === null ? null : { happened: past, words: `${past ? yes : no} at ${size}`, rests: [rests(load < 0 ? `a push of ${shown(Math.abs(at!))} ${force}` : `${shown(at!)} ${force}`)] };
  };
  /** A limit of the solved slice, which the solver gives as a size: it holds in the sense the slice was solved in, and not in the other, where
   * another ply gives way first and the peel turns over. */
  const sliced = (at: number | null | undefined): number | null => (!slice || typeof at !== "number" ? null : slice.load < 0 ? -at : at);
  /** The hand calculation is elastic and its shear is of the same size pushed as pulled, so its limit holds in either sense. */
  const own = elasticLimit(report), byHand = own === null ? null : load < 0 ? -Math.abs(own) : Math.abs(own);
  switch (ask.topic) {
    case "bond": {
      if (!bond || load < 0) return null;
      const softened = bond.onset.load <= load, fell = bond.let_go?.load ?? null;
      if (more?.onset) return limit(bond.onset.load, "the bond has begun to soften", "the bond has not begun to soften", (at) => `It first softens at ${at}.`);
      const soft = softened ? `By ${size} it has begun to soften: that starts at ${shown(bond.onset.load)} ${force}.` : `It has not begun to soften: that starts at ${shown(bond.onset.load)} ${force}.`;
      if (fell !== null) return fell <= load ? { happened: true, words: `the bond has let go at ${size}`, rests: [`With every ply kept elastic, it lets go at ${shown(fell)} ${force}.`] }
        : { happened: false, words: `the bond has not let go at ${size}`, rests: [`With every ply kept elastic, it lets go at ${shown(fell)} ${force}.`, soft] };
      return load <= bond.largest.load ? { happened: false, words: `the bond has not let go at ${size}`, rests: [`It was followed to ${shown(bond.largest.load)} ${force} and had not let go there.`, soft] }
        : { happened: null, words: `it is not known at ${size}`, rests: [`The bond was followed to ${shown(bond.largest.load)} ${force} and had not let go there.`] };
    }
    case "carries": {
      if (load < 0 && !more?.failed) return null;
      if (more?.failed) return plies && load > 0 ? failedAt(load, plies, more.crack, size, [held.pliesFiner, held.pliesSettle]) : limit(sliced(slice?.first_ply?.load), "a ply reaches a strength", open ? "no ply that was checked reaches a strength" : "no ply reaches a strength", (at) => `In the solved slice, the first ply reaches a strength at ${at}.`);
      if (!plies) return null;
      const { carried, words, warned } = carriedAt(load, plies, held);
      return { happened: carried === null ? null : !carried, words: warned ? `the repair is not shown to carry ${size}` : carried === null ? `it is not settled at ${size}` : `the repair ${carried ? "carries" : "does not carry"} ${size}`, rests: [words] };
    }
    case "ply": return plies && load > 0 ? failedAt(load, plies, undefined, size, [held.pliesFiner, held.pliesSettle]) : limit(sliced(slice?.first_ply?.load), "a ply reaches a strength", open ? "no ply that was checked reaches a strength" : "no ply reaches a strength", (at) => `In the solved slice, the first ply reaches a strength at ${at}.`);
    case "first": return limit(slice?.first ? sliced(slice.first.load) : byHand, "the first limit is reached", slice?.first && open ? "no limit that was checked is reached" : "no limit is reached", (at) => (slice?.first ? `In the solved slice, the first limit is reached at ${at}.` : `By hand, the adhesive reaches its elastic limit in shear at ${at}.`));
    case "peel": return limit(sliced(slice?.peel_limit_load), "the peel strength is reached", "the peel strength is not reached", (at) => `In the solved slice, the peel stress reaches the peel strength at ${at}.`);
    case "shear": case "limit": {
      return limit(byHand, "the elastic limit is reached", "the elastic limit is not reached", (at) => `By hand, the adhesive reaches its elastic limit in shear at ${at}.`);
    }
    default: return null;
  }
}

const HOLDS = /\b(?:hold(?:s|ing)?|surviv\w*|withstand\w*|ok(?:ay)?|safe\w*|enough|intact|stay\w*|last|tak(?:e|es)|carr(?:y|ies)|fine|resist\w*|keep\w*|sound|good|strong)\b/i;
const FAILS = /\b(?:let(?:s|ting)?\s+go|lets?\s+loose|fail\w*|break\w*|broke\w*|crack\w*|reach\w*|exceed\w*|past|soften\w*|yield\w*|part(?:s|ed|ing)?|peels?\s+off|debond\w*|damag\w*|delaminat\w*|come\s+(?:off|apart|loose)|give\s+way|separat\w*|disbond\w*|split\w*)\b/i;
const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const ELASTIC_NAMED = /\b(?:elastic\w*|plastic\w*|yield\w*)\b/i;
/** Words that ask for more than the page compares: "is the bond ok?", "is it strong enough?". Told what has not happened, and never Yes. */
const FOR_A_VERDICT = /\b(?:ok(?:ay)?|safe\w*|enough|fine|sound|good|strong|pass(?:es)?)\b/i;
/** Answers that do not depend on the load. */
const LOADLESS: ReadonlySet<string> = new Set(["size", "steps", "layup", "stated"]);
/** Answers that are a value at the load solved, which no comparison gives at another. */
const VALUES: ReadonlySet<string> = new Set(["shear", "peel", "plystress", "forces", "analysis", "working"]);
/** What the engine says of a repair solved under a push, for an answer at one asked for (ADR-0141 amendment 11). */
const BUCKLING = "The load is a push, and whether the panel buckles before it is reached was not checked.";
/** What is said to hold at a load: neither a Yes nor a No says so of a repair whose load carried may be too high. */
const HOLDING: ReadonlySet<string> = new Set(["bond", "carries", "failed", "fibre", "matrix", "ply"]);
const LOAD_GIVEN = /\d\s*(?:k?N|lbf?|kips?)\/(?:mm|m|in)\b|\d\s*(?:[MG]Pa|psi|ksi|Msi)\b/;

/** An answer at the load asked for: its Yes or No at that load where the page holds the run that gives it; else the answer as it was worked, with
 * the load it was worked at and that it is not the one asked for. */
export function atLevel(ask: RepairAsk, as: RepairSaid, held: RepairHeld, at: RepairAt | null): RepairSaid {
  if (!at || !held.report) return as;
  const report = held.report, force = unitText(report.units.force), own = report.lap.load, given = LOAD_GIVEN.test([as.heading, ...as.lines].join(" "));
  const runs = held.plies && !held.pliesStale && held.plies.units.force === report.units.force ? held.plies : null;
  const carry = runs && at.load !== null && at.load > 0 ? carriedAt(at.load, runs, held) : null, doubt = carry?.warned ? [carry.words] : [];
  // the warning is said before anything else, and once
  const answer = doubt.length ? { ...as, lines: as.lines.map(withoutLoadWarned) } : as;
  const set = at.plain === null ? null : { label: `Set the load to ${shown(at.plain)} ${force}`, message: `set the load to ${shown(at.plain).replace(/,/g, "").replace(/−/g, "-")} ${report.units.force}` };
  if (ask.route === "repair-command") {
    if (ask.command !== "solve" || answer.kind !== "solve" || own === undefined || (at.plain !== null && same(at.plain, own))) return answer;
    return { ...answer, lines: [`${at.stated ? `${toldBack({ ...at, stated: at.stated })} ` : ""}It is solved at the ${shown(own)} ${force} stated${at.plain === null ? `. ${at.problem ?? ""}`.trimEnd() : `, not at ${shown(at.plain)} ${force}. Set the load to solve it there.`}`, ...answer.lines], ...(set ? { suggest: set } : {}) };
  }
  if ((ask.route !== "repair-result" && ask.route !== "repair-reference") || (ask.topic !== null && LOADLESS.has(ask.topic)) || answer.kind === "ask") return answer;
  const withBuckling = (lines: string[]): string[] => (at.load !== null && at.load < 0 && !lines.some((line) => /\bbuckle/.test(line)) ? [...lines, BUCKLING] : lines);
  // an earlier message is told back in the person's words, before the line that judges at it
  const wrap = (heading: string, first: string[], rest: readonly string[], more: Partial<RepairSaid> = {}): RepairSaid => {
    const [lead, ...others] = at.stated ? [[toldBack({ ...at, stated: at.stated }), ...first.slice(0, 1)].join(" "), ...first.slice(1)] : first, kept = !at.stated && at.others.length > 0; // the repair's own load kept: what was said is named first
    return { ...answer, ...more, heading, lines: withBuckling([...(kept ? at.others.map(notJudgedAt) : []), ...(lead ? [lead] : []), ...(/^(?:Yes|No)\b|elastic (?:at|limit)/.test(heading) ? ownLine() : []), ...others, ...rest, ...(kept ? [] : at.others.map(notJudgedAt))]) };
  };
  /** The repair's own load, and what has become of it there, under an answer judged at another (amendment 18). */
  const ownLine = (): string[] => {
    const factor = at.load !== null && at.plain ? at.load / at.plain : 1;
    if (own === undefined || at.load === null || at.plain === null || same(at.plain, own) || (ask.route !== "repair-result" && ask.route !== "repair-reference")) return [];
    const load = own * factor, there = judge(ask.topic === "elastic" || ask.topic === "verdict" ? { ...ask, topic: "limit" } : ask, held, load);
    return [`The repair's own load is ${shown(own)} ${force}${same(factor, 1) ? "" : `, and ${shown(factor)} times that is ${shown(load)} ${force}`}${there ? `: ${there.words}` : ""}.`];
  };
  if (answer.kind === "none" && at.stated && at.load !== null && at.load < 0 && ask.route === "repair-result" && ask.pushed) return wrap(answer.heading, [], answer.lines);
  // it gives no value, so none is of another load; a load asked at that is not read whole is still named
  if (!given && answer.kind !== "result" && answer.kind !== "verdict") return at.problem && ask.route === "repair-reference" && YES_NO.test(ask.level?.question ?? "") ? wrap(answer.heading, [at.problem], answer.lines) : answer;
  if (at.load === null || at.plain === null) {
    if (at.problem && answer.lines.some((line) => line.endsWith(at.problem!))) return answer; // the elastic and the verdict answers say it themselves
    if (ask.route === "repair-result" && ask.topic === "elastic" && !at.stated) return answer;
    return wrap(/^(?:Yes|No)\b[^:]{0,12}: /.test(answer.heading) ? capital(answer.heading.replace(/^[^:]*: /, "")) : answer.heading, at.problem ? [at.problem] : at.stated ? [notJudgedAt(at.stated).slice(saidBefore(at.stated).length + 1)] : [], answer.lines);
  }
  const size = `${shown(at.load)} ${force}`, over = carry && carry.carried !== true && !doubt.length ? carry : null;
  const summed = at.sum !== undefined && (ask.topic === "elastic" || ask.topic === "verdict") ? [`${shown(at.plain)} ${force} is ${at.sum}.`] : at.range !== undefined ? [`${shown(at.plain)} ${force} is ${at.range}.`]
    : at.times !== 1 && at.named === null && own !== undefined && (ask.topic === "elastic" || ask.topic === "verdict") ? [`${shown(at.plain)} ${force} is ${shown(at.times)} times the ${shown(own)} ${force} stated.`] : []; // which load was multiplied
  const first = [...(over ? [`The repair ${over.carried === null ? "is not shown to carry" : "does not carry"} ${at.words}. ${over.words}`] : []), ...summed]; // said before anything else
  // another way of loading, or a condition the page doesn't judge, is named before the answer, which is of the load as it was worked
  const said = withoutFactor(ask.level!.question), loading = otherLoading(said) ?? (at.stated ? otherLoading(at.stated.words) : null), named = ask.topic === "elastic" || ask.topic === "verdict" ? loading : loading ?? notJudged(said);
  const worked = `Worked for one steady ${at.load < 0 ? "push" : "pull"} along the strip, with the material values given and no fasteners.`;
  const aside = [...doubt, ...(named ? [`“${named}” is not judged. ${worked}`] : [])], basis = named ? [] : [worked];
  const judged = { ...answer.data, judged: at.words, level: true, ...(doubt.length ? { doubt: true } : {}) };
  if (ask.topic === "elastic" || ask.topic === "verdict") {
    const heading = over && answer.data.elastic === true ? capital(`the repair ${over.carried === null ? "is not shown to carry" : "does not carry"} ${size}`) : answer.heading;
    if (!first.length && !aside.length && !at.stated && !at.others.length) return { ...answer, lines: withBuckling([...ownLine(), ...answer.lines, ...basis]) };
    if (named) return wrap(capital(heading.replace(/^(?:Yes|No)(?:, |: )/, "")), [...aside, ...first], heading === answer.heading ? answer.lines : [`${answer.heading}.`, ...answer.lines], { data: { ...answer.data, level: true } });
    return wrap(heading, [...doubt, ...first], [...(heading === answer.heading ? [] : [`${answer.heading}.`]), ...answer.lines, ...basis], { data: { ...answer.data, level: true } });
  }
  const question = withoutFactor(ask.level!.question), result = ask.route === "repair-result" ? ask : null;
  const value = ask.topic !== null && VALUES.has(ask.topic) && !((ask.topic === "peel" || ask.topic === "shear") && YES_NO.test(question) && !(result?.step !== undefined));
  if (value || ask.topic === null) { // a value at the load solved, which rests on no load carried: its lines as they stand
    const answer = as;
    if (own !== undefined && same(at.plain, own)) return first.length || at.others.length ? wrap(answer.heading, first, answer.lines, { data: { ...answer.data, level: true } }) : answer;
    if (own === undefined) return wrap(answer.heading, [...first, `Not worked at ${shown(at.plain)} ${force}. Set the load to it to have it worked there.`], answer.lines, { ...(set ? { suggest: set } : {}) });
    const led = `At ${shown(own)} ${force}: ${answer.heading}`, short = led.length <= 60 && ask.route === "repair-result" && answer.kind === "result";
    const line = `Worked at the ${shown(own)} ${force} stated, not at ${shown(at.plain)} ${force}. Set the load to ${shown(at.plain)} ${force} to have it worked there.`;
    return wrap(short ? led : ask.route === "repair-result" ? `Worked at ${shown(own)} ${force}, not at ${shown(at.plain)} ${force}` : answer.heading, [...first, line],
      short || ask.route !== "repair-result" ? answer.lines : [`${answer.heading.replace(/\.$/, "")}.`, ...answer.lines], { data: { ...answer.data, level: true }, ...(set ? { suggest: set } : {}) });
  }
  const found = judge(ask, held, at.load);
  if (!found) {
    const pushed = (own ?? 0) < 0;
    const pull = at.load < 0 === pushed ? "not a load this answer can be judged at" : pushed ? "a pull, and the loads here are a push's" : "a push, and the loads here are a pull's";
    return wrap(answer.heading, [...doubt, ...first, `${capital(at.words)} is ${pull}.`], answer.lines, { data: { ...answer.data, level: true }, ...(set ? { suggest: set } : {}) });
  }
  const whole = size === at.words ? "" : `${capital(at.words)} is the load judged at.`;
  const pushed = over && found.happened !== true;
  const asked = result?.topic === "bond" && result.onset ? "onset" : result?.topic === "carries" && result.failed ? (result.crack ?? "failed") : ask.topic!;
  // a Yes or a No is of the thing judged, and is given only where the question asks of that and of nothing else
  const of = askedOf(question), fits = of !== null && loading === null && of.judged.has(asked);
  // asked of the elastic limit and held against something else: both are said, with no Yes and no No
  const elastic = !fits && !["limit", "shear", "first"].includes(asked) && ELASTIC_NAMED.test(question) ? judge({ ...ask, topic: "limit" } as typeof ask, held, at.load) : null;
  const both = elastic && !pushed ? `${elastic.words.replace(` at ${size}`, "")}${found.happened === null ? ` at ${size}` : ` and ${found.words}`}` : null;
  const head = both ?? (pushed ? `the repair ${over.carried === null ? "is not shown to carry" : "does not carry"} ${size}` : found.words);
  const failed = result?.topic === "carries" && result.failed; // its heading is of the largest load held, which is another load
  const leads = failed || YES_NO.test(question);
  const yes = !fits || pushed || found.happened === null || (!found.happened && (FOR_A_VERDICT.test(question) || (doubt.length > 0 && HOLDING.has(asked)))) ? "" : of.happens === found.happened ? "Yes: " : "No: ";
  const heading = loading ? `In a ${at.load < 0 ? "push" : "pull"}, ${head}` : !leads || answer.kind === "none" ? answer.heading : yes ? `${yes}${head}` : capital(head);
  const lead = heading === answer.heading ? [...aside, ...first, `${capital(found.words)}. ${doubt.includes(found.rests[0]) ? "" : found.rests[0] ?? ""}`.trim()] : [...aside, ...first, ...(pushed ? [`${capital(found.words)}.`] : []), ...(whole && !first.length ? [whole] : []), ...(elastic ? [`${pushed ? `${capital(elastic.words)}. ` : ""}${elastic.rests[0]}`] : []), ...found.rests.filter((r) => r !== over?.words && !doubt.includes(r))];
  const loads = answer.heading.match(/\d[\d,.]*(?= (?:k?N|lbf?|kips?)\/)/g) ?? [], told = heading === answer.heading || (loads.length > 0 && loads.every((load) => lead.some((line) => line.includes(load))));
  // under a heading at the load asked for, "at that load" would be read as that one: it is the load the bond lets go at
  const rest = ask.topic === "bond" && heading !== answer.heading && loads.length ? answer.lines.map((line) => line.replace(/^(At|Before) that load\b/, `$1 ${loads[0]} ${force}`)) : answer.lines;
  const once = rest.filter((line) => !/^It holds \d/.test(line) || !lead.some((l) => l.includes(line.slice((doubt.length ? "It holds " : "It ").length).replace(/\.$/, "")))); // said by the line that judges
  return wrap(heading, [...lead, ...basis], told ? once : [`${doubt.length ? capital(answer.heading.replace(/^(?:Yes|No): /, "")) : answer.heading}.`, ...once], { data: judged }); // the heading it had is said under the new one, once
}
