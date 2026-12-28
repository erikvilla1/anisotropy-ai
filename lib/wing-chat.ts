/**
 * The wing's chat (ADR-0128): what the page reads in a message by its own patterns, and how it answers from the engine's report. A change
 * of plies is read into the engine's form (`PlyChange`, `engine/src/anisotropy_engine/wing/changes.py`), every number taken from the
 * engineer's words, and the API previews it before the engineer applies it; a question about the wing is answered from the report the
 * page already holds, every number as the engine gave it; a question of why, how or which test is answered from the reference pages the
 * API's search finds. Nothing here computes a result. Pure: no React, no browser, so `tests/wing-chat.test.ts` runs it.
 */
import { asksOfPart, wayAsked, wayWords, type Way, type WayAsked } from "./way-asked";
import {
  answerWords, CHECK_NAMES, CHECK_WORDS, feShort, feShorts, type WingFeShort, marginText, ruleTitle, shown, STRENGTH_LABELS, strengthWords, UNIT_LABELS, unitsOf, unitText, valueAt, whereWords,
  type WingCase, type WingCheck, type WingCheckName, type WingDescription, type WingFeReport, type WingMemberName, type WingPart, type WingReport, type WingRule,
  type WingRuleName, type WingStrengthBasis,
} from "./wing";
import { askedLevel, askForNumber, levelWords, namesLevel, unitOf, type AskedLevel } from "./asked-level";
import { shareOffBy } from "./load-change";
import { notJudgedAt, saidBefore, statedLevels, type OwnLoads } from "./stated-level";
import { changeChecked, wingChecked } from "./ways-of-failing";
import { askedStress, inPlies, pliesWords, stressWords, type AskedStress } from "./asked-stress";
import { ANSWERS, clauses, isQuestion } from "./ask-words";
import { asksChangeToTry, NO_WING_RESULT } from "./wing-suggestion";
import { asksSearch } from "./design-search";
import { wingWorking, type ShownWorking, type WingFactors } from "./model-working";
import { asksWorking } from "./result-working";
import { listed } from "./named-case";
import { leftOfWing } from "./way-wing";
import { anyOfThem, capsAsWing, goesFirst, isCap, marginsFor, marginsForAll, marginsOf, onSides, neither, orderAsked, partsAsked, partsAsWing, sidesAsked, twoWays, wayNamed, type PartMargin as MarginOf, type PartNamed, type PartOrder, type PartSide } from "./wing-parts";
import { wingOtherCase, wingOtherCaseLines, wingSolvedFor } from "./wing-other-case";

/** Every way the wing's chat answers a message; `wing-plan` is a change of plies and a run or an answer in one sentence, planned by the
 * API where a model reads (ADR-0144, step 5). */
export const WING_ROUTES = ["wing-change", "wing-result", "wing-rules", "wing-strengths", "wing-reference", "wing-command", "wing-unread", "wing-plan", "wing-suggest", "wing-search"] as const;
export type WingRoute = (typeof WING_ROUTES)[number];

/** The parts whose plies a message may change, by the wing file's table. */
export type PlyPart = "skin" | "spar" | "spar_caps";
/** A change of plies as the engine's `PlyChange` takes it: `count` is the plies of the whole laminate, both halves; `start` and `end` are
 * fractions of the half span from the root. */
export type PlyChange = {
  action: "add_plies" | "remove_plies"; part: PlyPart; angle: number; count: number; start: number; end: number; placement: "beside" | "middle";
};
/** What a question of the results asks for. */
export type ResultTopic = "verdict" | "which" | WingCheckName | "skin" | "web" | "spar" | "caps" | "mass" | "tip_deflection" | "tip_twist" | "frequency"
  | "divergence" | "reversal" | "layup" | "stress" | "working" | "criterion" | "failure_load" | "way";

/** What a yes-or-no question asks to be so (that it holds, that it fails, that the part named goes first), null where its words say
 * neither, and the load it names. "Does the skin buckle?" of a skin that does not is answered No. */
export type AskedVerdict = { so: "holds" | "fails" | "first" | null; level: AskedLevel };

/** Several parts one question names, or a part whose turn to fail it asks for (ADR-0128 amendment 6). */
export type PartsAsked = { parts: PartNamed[]; order: PartOrder | null };

export type WingAsk = WingRead & {
  /** The message as typed, which a question of another case than the wing worked is told by (ADR-0128 amendment 5). */
  text?: string;
};
type WingRead =
  /** A change: read whole (`change`), or not (`problem`, in the page's words, and whether it asks back rather than declines). */
  | { route: "wing-change"; change: PlyChange | null; whole: boolean; problem: string | null; asks: boolean }
  // `decides`: the message asks whether the wing is safe, airworthy or may be signed off, which the engineer decides (ADR-0139)
  // `check`: for the working (ADR-0160), the one check a message names ("the formula for the web buckling margin")
  // `verdict`: what a yes-or-no question is Yes to, and the load it names (ADR-0128 amendment 2)
  // `named`: for a question of the criterion, the one the message names ("what is the tsai-wu there?"), when it names one
  // `way`: the ways of failing it names that the hand calculation does not check (ADR-0099 amendment 24)
  | { route: "wing-result"; topic: ResultTopic; yesNo: boolean; way?: WayAsked; part?: WingPart | null; decides?: boolean; core?: boolean; check?: WingCheckName; named?: string | null; verdict?: AskedVerdict; stress?: AskedStress; among?: PartsAsked }
  | { route: "wing-rules"; rules: WingRuleName[]; part: WingPart | null; limit: boolean }
  | { route: "wing-strengths"; part: WingPart | null }
  /** A question of why, how or which test: the reference pages answer it, beside the wing's own facts on what it names. */
  | { route: "wing-reference"; topic: ResultTopic | null }
  | { route: "wing-command"; command: "step" | "check" }
  | { route: "wing-unread" }
  /** A change of plies and, in the same sentence, the hand calculation, the finite element check or an answer: the API plans it (ADR-0144). */
  | { route: "wing-plan" }
  /** One change to try, asked for: the engine's rules offer it, worked by hand on a copy (ADR-0165). */
  | { route: "wing-suggest" }
  /** A search of many designs, asked for: the engine's rules combined round after round, the best 3 offered (ADR-0209). */
  | { route: "wing-search" };

export const PART_WORDS: Record<PlyPart, string> = { skin: "the skin", spar: "the spar webs", spar_caps: "the spar caps" };
const RULE_PART_WORDS: Record<WingPart, string> = { skin: "the skin", spar: "the spar webs", cap: "the spar caps", rib: "the ribs" };
const PLURAL: Record<WingPart, boolean> = { skin: false, spar: true, cap: true, rib: true };

/** A message as the patterns read it: lower case, one space, typographic signs made plain. */
function plain(text: string): string {
  return text.toLowerCase().replace(/[’‘]/g, "'").replace(/[−–—]/g, "-").replace(/º/g, "°").replace(/\s+/g, " ").trim();
}

const COUNT_WORDS: Record<string, number> = {
  a: 1, an: 1, one: 1, single: 1, two: 2, "a pair of": 2, "a couple of": 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, ten: 10, twelve: 12,
};
const COUNT = String.raw`(\d+|a pair of|a couple of|two|three|four|five|six|seven|eight|ten|twelve|one|single|an|a)`;
const ANGLE = String.raw`([+-]?\d+(?:\.\d+)?|zero|plus \d+|minus \d+)`;
const DEGREES = String.raw`(?:\s*(?:°|deg(?:ree)?s?\b|-degree\b))?`;
const PLIES = String.raw`(?:plies|ply|layers?)\b`;
// "2 0 plies", "two 0° plies", "2 x 0 deg plies", "2 more 0-degree plies"
const COUNT_ANGLE = new RegExp(String.raw`\b${COUNT}\s*(?:x|×)?\s*(?:more\s+|extra\s+|additional\s+|fewer\s+|less\s+)?${ANGLE}${DEGREES}\s*-?\s*${PLIES}`);
// "2 plies at 0°", "2 plies of 45", "two more plies at -45 degrees"
const COUNT_PLIES_AT = new RegExp(String.raw`\b${COUNT}\s*(?:more\s+|extra\s+|additional\s+|fewer\s+|less\s+)?${PLIES}\s*(?:at|of|@|oriented at)\s*${ANGLE}${DEGREES}`);
const PERCENT = String.raw`(\d+(?:\.\d+)?)\s*(?:%|percent\b|per cent\b)`;

const ADD = /\b(?:add(?:ed|ing)?|put(?:ting)?|place|insert(?:ed|ing)?|lay up|layup|more|extra|increase|reinforce|thicken(?:ing)?|thicker|beef up|stiffen)\b/;
const REMOVE = /\b(?:remov(?:e|ed|ing)|tak(?:e|en|ing) (?:out|off|away)|delet(?:e|ed|ing)|cut(?:ting)?|fewer|less|reduce|thin(?:ner)?|drop (?:\d|a |an |one|two|four|the))\b/;
// the verbs whose object is the plies; the others above may be said of a result ("reduce the stress by adding 2 plies", "increase the
// margin by removing 2")
const PUTS = /\b(?:add(?:ed|ing)?|put(?:ting)?|place|insert(?:ed|ing)?|lay up)\b/g;
const TAKES = /\b(?:remov(?:e|ed|ing)|tak(?:e|en|ing) (?:out|off|away)|delet(?:e|ed|ing))\b/g;

/** Whether the count of plies found is put in or taken out: "2 fewer 0 plies" says so itself; else the verb of plies nearest before it, or
 * the first after it; else, with no such verb, the nearest of the looser words ("thicken the skin by 2 0 plies"). */
function takesOut(text: string, found: RegExpMatchArray): boolean {
  if (/\b(?:fewer|less)\b/.test(found[0])) return true;
  const at = found.index ?? 0;
  const nearest = (puts: RegExp, takes: RegExp): boolean | null => {
    const verbs = [...[...text.matchAll(puts)].map((m) => ({ at: m.index ?? 0, out: false })), ...[...text.matchAll(takes)].map((m) => ({ at: m.index ?? 0, out: true }))]
      .sort((a, b) => a.at - b.at);
    return (verbs.filter((v) => v.at < at).pop() ?? verbs[0])?.out ?? null;
  };
  return nearest(PUTS, TAKES) ?? nearest(new RegExp(ADD, "g"), new RegExp(REMOVE, "g")) ?? false;
}

function countOf(word: string): number {
  return COUNT_WORDS[word] ?? Number(word);
}

function angleOf(word: string): number {
  if (word === "zero") return 0;
  if (word.startsWith("plus ")) return Number(word.slice(5));
  if (word.startsWith("minus ")) return -Number(word.slice(6));
  return Number(word);
}

/** The part a message names, or "rib", or null; two parts named are "both". */
function partOf(text: string): PlyPart | "rib" | "both" | null {
  const found = new Set<PlyPart | "rib">();
  if (/\b(?:spar[\s-]*caps?|caps?|flanges?)\b/.test(text)) found.add("spar_caps");
  if (/\b(?:spar[\s-]*webs?|shear[\s-]*webs?|webs?)\b/.test(text) || /\bspars?\b(?![\s-]*caps?)/.test(text)) found.add("spar");
  if (/\bskins?\b/.test(text)) found.add("skin");
  if (/\bribs?\b/.test(text)) found.add("rib");
  if (found.size > 1) return "both";
  return found.size ? [...found][0] : null;
}

const SAY_WHERE = "Say where along the half span, as a percentage: for example “from the root to 40% span”.";
const PLACE = String.raw`(?<![\w.])(\d+(?:\.\d+)?|\.\d+)`;
/** A place along the span as a length ("1 m", "20 in"), which the chat does not work out: the wing's own half span is not in the words. */
const SPAN_LENGTH = new RegExp(String.raw`\b(?:from|to|between|and|at|beyond|past|outboard of|inboard of|first|last|up to)\s+(?:the\s+)?${PLACE}\s*(?:mm|cm|m|met(?:re|er)s?|ft|feet|foot|inch(?:es)?|in(?!\s+(?:the|a|an|each|both)\b))(?![a-z0-9])`);

/** A stretch's places written as shares of the span or as a range with one per cent sign, each written as a percentage: "from 0.2 to 0.6 of
 * the half span" and "between 20 and 60%" as "from 20% to 60%" (ADR-0128 amendment 4). */
function spanPercents(text: string): string {
  const share = (n: string) => `${Number((Number(n) * 100).toPrecision(12))}%`;
  const inShare = (n: string) => Number(n) <= 1;
  return text
    .replace(new RegExp(String.raw`${PLACE}(\s*(?:to|and|-)\s*)(?=${PERCENT})`, "g"), "$1%$2")
    .replace(new RegExp(String.raw`${PLACE}(\s*(?:to|and|-)\s*)${PLACE}(?=\s*(?:of|times|x)\s+(?:the\s+)?(?:(?:wing|half|semi|full)(?:'s)?[\s-]*)*span\b)`, "g"),
      (whole, a: string, between: string, b: string) => (inShare(a) && inShare(b) ? `${share(a)}${between}${share(b)}` : whole))
    .replace(new RegExp(String.raw`${PLACE}(?=\s*(?:of|times|x)\s+(?:the\s+)?(?:(?:wing|half|semi|full)(?:'s)?[\s-]*)*span\b)`, "g"), (whole, a: string) => (inShare(a) ? share(a) : whole))
    .replace(/\b(from|between|to|and|beyond|past|outboard of|inboard of)\s+(0?\.\d+)(?![\d.%]|\s*(?:%|percent|per cent|mm|cm|m|met|in|ft|feet|deg|°|pl))/g, (_, word: string, a: string) => `${word} ${share(a)}`)
    .replace(/(\d%\s+to\s+)1(?![\d.%]|\s*(?:%|per|mm|cm|m|met|in|ft|feet|deg|°|pl))/g, "$1100%");
}

/** Where along the half span a message puts its change: from and to as fractions, the whole span when it names none, or a problem when it
 * names a place the patterns cannot put a number on ("near the root", "from 1 m"). Every number is one the message writes. */
function spanOf(message: string): { start: number; end: number; whole: boolean } | { problem: string } {
  if (/\b(?:whole|full|entire|all along the|along the whole|everywhere|root to tip|from root to tip|all the way)\b(?! span\b.*%)/.test(message)) return { start: 0, end: 1, whole: false };
  if (SPAN_LENGTH.test(message)) return { problem: `${SAY_WHERE} A length along the span is not read here.` };
  const text = spanPercents(message);
  const percents = [...text.matchAll(new RegExp(PERCENT, "g"))];
  const share = (m: RegExpMatchArray) => Number(m[1]) / 100;
  if (percents.some((m) => share(m) > 1)) return { problem: SAY_WHERE };
  // "the last 30%", "the outer 30%", "30% from the tip": counted from the tip
  if (percents.length === 1) {
    const at = percents[0].index ?? 0, before = text.slice(0, at), after = text.slice(at + percents[0][0].length), p = share(percents[0]);
    if (/\b(?:last|outer(?:most)?|outboard|final)\s+$/.test(before)) return { start: 1 - p, end: 1, whole: false };
    if (/^[^.,;\d]{0,24}?\b(?:from|of|before) the tip\b/.test(after)) return { problem: SAY_WHERE };
  }
  const places: { at: number; value: number }[] = [];
  for (const m of percents) places.push({ at: m.index ?? 0, value: share(m) });
  for (const m of text.matchAll(/\broot\b/g)) places.push({ at: m.index ?? 0, value: 0 });
  for (const m of text.matchAll(/\btip\b/g)) places.push({ at: m.index ?? 0, value: 1 });
  places.sort((a, b) => a.at - b.at);
  if (places.length >= 2) {
    const [a, b] = [places[0].value, places[places.length - 1].value];
    return { start: Math.min(a, b), end: Math.max(a, b), whole: false };
  }
  if (percents.length === 1) {
    const before = text.slice(0, percents[0].index ?? 0);
    const p = share(percents[0]);
    if (/\b(?:outboard of|outboard from|beyond|past|after|from|starting at)\s*(?:the\s+)?$/.test(before)) return { start: p, end: 1, whole: false };
    if (/\b(?:at|near|around|close to|about)\s*(?:the\s+)?$/.test(before)) return { problem: SAY_WHERE };
    return { start: 0, end: p, whole: false }; // "to 40 %", "the first 40 %", "inboard of 40 %"
  }
  if (places.length === 1 || /\b(?:near|close to|around|by|at|toward|towards)\s+the\s+(?:root|tip)\b|\binboard\b|\boutboard\b/.test(text)) return { problem: SAY_WHERE };
  return { start: 0, end: 1, whole: true };
}

/** A message read as a change of plies: whole, or with what is missing in the page's words. Null when the message is not a change. */
function changeOf(text: string): WingAsk | null {
  const adds = ADD.test(text), removes = REMOVE.test(text);
  const plies = /\bpl(?:y|ies)\b|\blayers?\b/.test(text);
  const part = partOf(text);
  const asking = /^(?:what|which|how|why|does|do|is|are|can i|should)\b/.test(text) && !/^(?:what if|what happens if|what would happen if|can you|could you)\b/.test(text);
  if (!(adds || removes) || asking || (!plies && part === null)) return null;
  const change = (problem: string, asks = true): WingAsk => ({ route: "wing-change", change: null, whole: false, problem, asks });
  if (part === "rib") return change("The chat changes the plies of the skin, the spar webs and the spar caps. The ribs are spaced evenly: set their spacing on the Geometry step.", false);
  if (part === "both") return change("One part at a time: the skin, the spar webs or the spar caps. Send each change as its own message.");
  if (part === null) return change("Which part: the skin, the spar webs or the spar caps? For example “add 2 0° plies to the spar caps”.");
  if (/±|\+\/-|plus or minus|plus-minus/.test(text)) {
    return change("One angle at a time: send “add 2 45° plies” and then “add 2 -45° plies”, so each change can be checked before the next.");
  }
  const found = text.match(COUNT_ANGLE) ?? text.match(COUNT_PLIES_AT);
  if (!found) return change(`How many plies, and at what angle? For example “${adds || !removes ? "add" : "remove"} 2 0° plies to ${PART_WORDS[part]} from the root to 40% span”.`);
  const each = [COUNT_ANGLE, COUNT_PLIES_AT].map((pattern) => [...text.matchAll(new RegExp(pattern, "g"))]).find((all) => all.length > 1);
  if (each) return change(`One change at a time: “${each[0][0]}” first, then “${each[1][0]}”, so each can be checked before the next.`);
  const count = countOf(found[1]), angle = angleOf(found[2]);
  if (!Number.isFinite(angle) || angle < -90 || angle > 180) return change(`${found[2]}° is not a ply angle: give one from −90° to 180°.`);
  if (count % 2) {
    return change(`${count} ${count === 1 ? "ply" : "plies"} cannot keep the laminate symmetric: plies go in pairs, one on each side of its middle (one on each face of a sandwich). Ask for ${count + 1}.`);
  }
  if (count > 40) return change(`${count} plies at once is more than the chat changes: 40 at most.`);
  const span = spanOf(text);
  if ("problem" in span) return change(span.problem);
  if (span.end - span.start < 1e-9) return change("The stretch is empty: say where it starts and where it ends, for example “from the root to 40% span”.");
  const placement = /\b(?:in|at|to) the (?:middle|centre|center|mid-?plane)\b|\bnext to the core\b|\bon the inside\b/.test(text) ? "middle" : "beside";
  return { route: "wing-change", whole: span.whole, problem: null, asks: false,
    change: { action: takesOut(text, found) ? "remove_plies" : "add_plies", part, angle, count, start: span.start, end: span.end, placement } };
}

const RULE_WORDS: [WingRuleName, RegExp][] = [
  ["ten_percent", /\b(?:10|ten)\s*(?:%|percent|per cent)(?:\s*rule)?|\bpercentage rule\b|\beach direction\b/],
  ["in_a_row", /\bin a row\b|\bconsecutive\b|\bstack(?:ed)? together\b|\bgroup(?:ed|ing)?\b|\bcluster(?:ed|ing)?\b|\bblock(?:ed|ing)?\b|\bnext to each other\b/],
  ["balance", /\bbalanc/],
  ["symmetry", /\bsymmetr/],
  ["drop_ratio", /\bdrop(?:-?off)? ratio\b|\bramp\b|\btaper\b|\brun-?out\b|\bply drops?\b|\bdrop-?offs?\b/],
  ["drop_count", /\b(?:plies )?(?:end|ending|dropped|drop) at (?:one|a|the same) (?:place|station|point)\b|\bdropped at once\b|\bper drop\b/],
  ["drop_cover", /\b(?:cover|covering|outside|outer) ply\b/],
];

const RULE_PARTS: [WingPart, RegExp][] = [
  ["cap", /\b(?:spar[\s-]*caps?|caps?)\b/], ["spar", /\b(?:spar[\s-]*webs?|webs?)\b|\bspars?\b(?![\s-]*caps?)/], ["skin", /\bskins?\b/], ["rib", /\bribs?\b/],
];

function rulePart(text: string): WingPart | null {
  return RULE_PARTS.find(([, pattern]) => pattern.test(text))?.[0] ?? null;
}

/** How a message is answered on the wing's page: a change of plies previewed, a question of the results, the design rules or the strengths
 * answered from the report, a question of why, how or which test answered from the reference pages, a command, or "not read". */
export function readWingAsk(message: string): WingAsk {
  const read = wayOf(message, readOf(message));
  return FROM_RESULT.has(read.route) ? { ...read, text: message } : read;
}

/** The answers that give the wing's verdict or a margin, and those a question of a way of failing may be left to. */
const VERDICTS = new Set<ResultTopic>(["verdict", "which", "skin", "web", "spar", "caps", "criterion", "failure_load", ...CHECK_NAMES]);
const YES_NO = /^\s*(?:(?:and|so|but|then)\s+)?(?:does|do|did|is|are|will|would|can|could|has|have)\b/i;

/** A question of whether the wing has, or bears, a way of failing it is not checked for is read as that question, whatever words of a verdict,
 * a stress or a reason stand with it (ADR-0099 amendment 24). */
function wayOf(message: string, read: WingRead): WingRead {
  const judges = read.route === "wing-result" && (VERDICTS.has(read.topic) || (read.topic === "stress" && read.yesNo));
  const crack = read.route === "wing-result" && read.topic === "frequency" && /\bmode[\s-](?:ii?i?|[123])\b|\bopening\s+mode\b|\b(?:critical|failure|governing)\b[^.?!]*\bmode\b/i.test(message); // a way of failing, not of vibrating
  if (!judges && !crack && read.route !== "wing-unread" && !(read.route === "wing-reference") && !(read.route === "wing-strengths" && YES_NO.test(message))) return read;
  if (read.route === "wing-result" && read.core && !wayAsked(message.replace(/\bshear\w*/gi, " "), { of: "wing" }, true)) return read; // the core's shear has its own answer
  const text = plain(message), way = wayAsked(message, { of: "wing" }, judges);
  // "is core shear a problem?" is the question of the core that "does the core hold in shear?" is
  if (!way && !judges && /\bcores?\b.*\bshear|\bshear\w*.*\bcores?\b/.test(text) && asksOfPart(message)) return { route: "wing-result", topic: "verdict", yesNo: YES_NO.test(message), core: true, verdict: { so: soAsked(text, false), level: askedLevel(text) } };
  if (!way) return read;
  return { route: "wing-result", topic: "way", yesNo: YES_NO.test(message), way, verdict: { so: soAsked(text, false), level: askedLevel(text) }, ...(DECIDES.test(text) ? { decides: true } : {}) };
}

/** The routes that answer from the wing on the page, or offer a change of it. */
const FROM_RESULT = new Set<WingRoute>(["wing-result", "wing-rules", "wing-strengths", "wing-reference", "wing-suggest", "wing-search"]);

/** A part said to be in a state it was not worked in, "with a crushed core". */
const MADE_SO = /\b(?:with|for|of)\s+(?:an?\s+|the\s+|its\s+)?(?:[a-z]+ed|broken|missing)\s+[a-z]/i;
/** What is said of a question that names another case than the wing on the page, whatever reader took it; null where it names none. */
export function wingElsewhere(ask: WingAsk, wing: WingDescription | null): WingSaid | null {
  if (!wing || !ask.text || (ask.route === "wing-reference" && !ask.topic)) return null;
  if (ask.route === "wing-result" && ask.topic === "way") { // said with the way that is not checked (`wayAnswer`), but a value asked of a changed wing is not answered beside it
    const changed = ask.yesNo ? null : wingOtherCase(ask.text, wing, true, false), words = changed && (changed.unread || MADE_SO.test(ask.text)) ? wingOtherCaseLines(changed, wing) : null;
    return words && said("other-case", words.heading, words.lines, { named: changed!.named });
  }
  const compared = comparesLevel(ask);
  const other = wingOtherCase(ask.text, wing, ask.route !== "wing-rules" && ask.route !== "wing-strengths", compared);
  if (!other) return compared ? null : notWorkedAt(ask, wing);
  const words = wingOtherCaseLines(other, wing);
  // a question of why keeps our pages' answer, without this wing's numbers beside it
  return ask.route === "wing-reference" ? said("reference", "Answered from our reference pages", [words.lines[0]], { topic: ask.topic })
    : said("other-case", words.heading, words.lines, { named: other.named });
}

/** Whether an answer is compared at the load or the factor of safety its question names: a verdict, but not of which part goes first. */
const comparesLevel = (ask: WingAsk): boolean => ask.route === "wing-result" && !!ask.verdict && ask.verdict.so !== "first" && namesLevel(ask.verdict.level);
/** The answers whose numbers are a load's: the first three are at limit load, the others say the ratio on limit load and the margin at ultimate. */
const AT_LIMIT = new Set<string>(["tip_deflection", "tip_twist", "stress"]), OF_A_LOAD = new Set<string>([...AT_LIMIT, "which", "criterion", "failure_load", "working", "verdict", "skin", "web", "spar", "caps", ...CHECK_NAMES]);

/** What is said where a question names a load or a factor of safety that its answer is neither worked at nor compared with, whatever words
 * name it; null where the answer is at that load. A level dropped would give the present load's number as if it were the one asked for
 * (ADR-0099 amendment 22). */
function notWorkedAt(ask: WingAsk, wing: WingDescription | null): WingSaid | null {
  if (!ask.text || (ask.route === "wing-result" ? !OF_A_LOAD.has(ask.topic) : ask.route !== "wing-suggest" && ask.route !== "wing-search")) return null;
  const level = askedLevel(ask.text), factors = factorsOf(wing), ultimate = factors?.ultimate ?? null;
  if (level.words === null) return null; // a load with its unit is told from the wing's own in `wingOtherCase`
  const same = (a: number | null, b: number | null) => a !== null && b !== null && Math.abs(a - b) <= 0.005 * b;
  const onLimit = level.of === "ultimate" ? (ultimate === null ? null : level.times * ultimate) : level.of === "proof" ? (factors?.proof ? level.times * factors.proof : null) : level.times;
  const factor = level.of === null && level.safety !== null && level.times === level.safety && same(level.safety, ultimate);
  if (level.unread === null && (factor || same(onLimit, 1) || (!AT_LIMIT.has(ask.route === "wing-result" ? ask.topic : "") && level.of === "ultimate" && level.times === 1))) return null;
  const at = levelWords(level);
  return said("other-case", `Not worked at ${at}`.length <= 60 ? `Not worked at ${at}` : "Not worked at the load named",
    [askForNumber(level) ?? `The wing's loads and stresses are at limit load${ultimate === null ? "" : ` and its margins at ultimate load, ${shown(ultimate)} times it`}. No number on the page is at ${at}.`,
      "Ask whether it holds there, or change the ultimate factor or the load factors on the Loads step and work the wing again."], { named: [at] });
}

/** A question a plan asks of the wing its own steps have changed: the change of plies it speaks of is in that wing already ("the lowest
 * margin after adding 2 plies"), so it is no other case there. */
export function readPlannedAsk(question: string): WingAsk {
  const plies = /\b(?:(?:after|with|by|once|when|if|now\s+that)\s+)?(?:(?:the|you|we|i)\s+)?(?:(?:add|remov)(?:e|ed|es|ing)?|added|extra|new)\b[^,;?.]*\b(?:pl(?:y|ies)|layers?|change)\b(?:[^,;?.]*\b(?:skins?|webs?|spars?|caps?|span|root|tip)\b)?/gi;
  const ask = readWingAsk(question);
  return ask.text ? { ...ask, text: question.replace(plies, " ") } : ask;
}

function readOf(message: string): WingRead {
  const text = plain(message);
  // "what should I change?", "how do I make the wing pass?" (ADR-0165); "where should I add plies?" names no change, so it asks for one
  const change = changeOf(text), toTry = asksChangeToTry(message);
  if (change && !(toTry && change.route === "wing-change" && change.change === null)) return change;
  if (asksSearch(message)) return { route: "wing-search" };
  if (toTry) return { route: "wing-suggest" };
  // "show me the working", "how was that calculated?" (results plan, slice 6; ADR-0160): the steps behind an answer, of the part named
  if (asksWorking(text)) {
    const named = topicOf(text);
    return { route: "wing-result", topic: "working", yesNo: false, part: rulePart(text),
      ...(named && (CHECK_NAMES as readonly string[]).includes(named) ? { check: named as WingCheckName } : {}) };
  }
  if (/\b(?:step|cad)\b/.test(text) && /\b(?:export|download|save|get|give|make|send)\b/.test(text)) return { route: "wing-command", command: "step" };
  if (/\b(?:finite element|fe|fea) (?:check|model|run)\b|\bcheck (?:it )?with (?:the )?(?:finite element|fe)\b/.test(text) && /\b(?:run|start|check)\b/.test(text)) {
    return { route: "wing-command", command: "check" };
  }
  if (/\bastm\b|\btest methods?\b|\b(?:which|what) tests?\b|\bd\d{4}\b|\btested\b/.test(text)) return { route: "wing-reference", topic: null };
  // "what is a B-basis value?", "what does B-estimate mean?": a definition, from the pages; "what is the margin of the web?" is the wing's
  if (DEFINING.test(text) || /\bwhat does (?:a |an |the )?[\w\s-]+ mean\b/.test(text)) return { route: "wing-reference", topic: null };
  if (/\ballowables?\b|\b[ab][\s-]?basis\b|\bbasis\b|\bdesign values?\b|\bstrengths? (?:do|did|are|were) (?:you|we) us|\b(?:which|what) strengths?\b|\bmaterial (?:values|data|properties)\b/.test(text)) {
    return { route: "wing-strengths", part: rulePart(text) };
  }
  // "with a 10% tolerance", "10% either way": how far the load may be off, and no rule of the plies
  const said = shareOffBy(text), off = said && (SPREADS.test(text) || (SAYS_A_LOAD.test(text) && !HAS_TEN.test(text))) ? said : null, ruled = off && !/\brules?\b/.test(text) ? `${text.slice(0, off.start)} ${text.slice(off.end)}` : text;
  const rules = RULE_WORDS.filter(([rule, pattern]) => pattern.test(ruled) && !(rule === "ten_percent" && SAYS_A_LOAD.test(ruled) && !OF_PLIES.test(ruled) && !HAS_TEN.test(ruled))).map(([rule]) => rule);
  const allRules = /\bdesign rules?\b|\b(?:the|all) rules\b/.test(text);
  if (rules.length || allRules) {
    const limit = /^(?:what|how many|how much|how long|how steep|which)\b|\b(?:max(?:imum)?|min(?:imum)?|limit|should i use|allowed|can i)\b/.test(text)
      && !/^(?:does|do|is|are)\b|\b(?:meet|meets|pass|passes|satisf|comply|follow)/.test(text);
    return { route: "wing-rules", rules: rules.length ? rules : [...RULE_NAMES_CHECKED], part: rulePart(text), limit };
  }
  const yesNo = /^(?:does|do|is|are|will|would|can|did|has|have)\b/.test(text);
  // "we want a safety factor of 3, does it pass?": the question comes after what is wanted, and what it asks to be so is in its own words
  const asked = yesNo ? text : /[.,;:!?]\s+(?:(?:and|so|but|then)\s+)?((?:does|do|is|are|will|would|can|did|has|have)\b[^?]*)/.exec(text)?.[1] ?? null;
  const topic = topicOf(text);
  if (topic === "layup" && !/\bwhy\b/.test(text)) return { route: "wing-result", topic, yesNo, part: rulePart(text) };
  if (/\bwhy\b|\bhow (?:does|do|is|are|can|should)\b|\bexplain\b/.test(text)) return { route: "wing-reference", topic };
  if (topic === "stress") {
    const stress = askedStress(text);
    return { route: "wing-result", topic, yesNo, part: rulePart(text), ...(stress ? { stress } : {}) };
  }
  if (topic === "criterion") return { route: "wing-result", topic, yesNo, named: criterionNamed(text) };
  if (topic) {
    const decides = topic === "verdict" && DECIDES.test(text), judged = topic === "verdict" || ["skin", "web", "spar", "caps"].includes(topic) || (CHECK_NAMES as readonly string[]).includes(topic);
    const level = askedLevel(text);
    const parts = partsAsked(text), order = asked !== null || parts.length > 1 ? orderAsked(text, parts) : null;
    return { route: "wing-result", topic, yesNo, ...(parts.length > 1 || order ? { among: { parts, order } } : {}), ...(decides ? { decides: true } : {}), ...(topic === "verdict" && CORE.test(text) ? { core: true } : {}),
      ...(judged && (asked !== null || decides || namesLevel(level)) ? { verdict: { so: order ? "first" : asked === null && !decides ? null : soAsked(asked ?? text, parts.length > 0), level } } : {}) };
  }
  if (/\?$/.test(text) || /^(?:what|how|when|where|which|should)\b/.test(text)) return { route: "wing-reference", topic: null };
  return { route: "wing-unread" };
}

/** The verbs that open the second half of a planned request on a wing: a run, the check, an answer, or another change. */
const WING_STEP_VERBS = String.raw`re-?run|run|check|analy[sz]e|work|solve|tell|show|give|let|see|find|report|add|remove|take|put`;
/** The hand calculation, the finite element check or a run of either, asked in words. */
const WING_RUNS = /\b(?:re-?)?run\b|\banaly[sz](?:e|is)\b|\bhand calc(?:ulation)?\b|\bwork (?:it|the wing|that)\b|\bcheck\b|\bfinite[- ]element\b|\bfea?\b|\bsolve\b/;

/** Whether a sentence asks for a change of plies and, in the same breath, the hand calculation, the finite element check or an answer
 * ("add 2 0-degree plies to the spar caps and run the check"): the API plans it where a model reads (ADR-0144, step 5). A change alone
 * ("add 2 0 plies to the spar caps from the root to 40% span") stays with the page's patterns and the Apply tap, and a question is never
 * a plan. */
export function asksWingPlan(message: string): boolean {
  const text = plain(message);
  if (isQuestion(text)) return false;
  const parts = clauses(text, WING_STEP_VERBS);
  const changed = parts.findIndex((part) => changeOf(part) !== null);
  return changed >= 0 && parts.some((part, i) => i !== changed && (WING_RUNS.test(part) || ANSWERS.test(part)));
}

/** A change the sentence leaves to the engine to choose: "raise the lowest margin for the least added mass", "the lightest fix". */
const LEAVES_THE_CHANGE = /\b(?:raise|increase|improve|lift|fix)\b[^,;]*\b(?:lowest|worst|governing|negative)?\s*margins?\b|\b(?:lightest|least[- ](?:added[- ])?(?:mass|weight))\b/;

/** Whether a sentence is work for more than one stage of agents (ADR-0191): not a question, more than one clause, one of them a change
 * of plies or a change left to the engine to choose (asked as a change to try, or as the margin to raise), and another a run, a
 * check, an answer or a change. Where the API works requests as stages, such a sentence is listed there first. */
export function asksWingStages(message: string): boolean {
  const text = plain(message);
  if (isQuestion(text)) return false;
  const parts = clauses(text, `${WING_STEP_VERBS}|suggest|raise|make|apply|if`);
  if (parts.length < 2) return false;
  const changes = (part: string) => changeOf(part) !== null || asksChangeToTry(part) || LEAVES_THE_CHANGE.test(part);
  const first = parts.findIndex(changes);
  return first >= 0 && parts.some((part, i) => i !== first && (WING_RUNS.test(part) || ANSWERS.test(part) || changes(part)));
}

/** Who answers a message on the wing's page: the planner first, for a change and a run or an answer in one sentence, where a model reads
 * and the wing is a project the API keeps (`planner`), and, where the API works requests as stages (`stages`), for a sentence that is
 * work for several stages; then the page's own patterns (`readWingAsk`). */
export function routeWingAsk(message: string, planner: boolean, stages = false): WingAsk {
  return planner && (asksWingPlan(message) || (stages && asksWingStages(message))) ? { route: "wing-plan" } : readWingAsk(message);
}

/** Whether the wing is safe, airworthy, certified or may be signed off: answered with the margins, never with a Yes (ADR-0139). */
const DECIDES = /\b(?:un)?safe(?:ly)?\b|\bairworth|\bcertif|\bstrong enough\b|\bgood to go\b|\bsign(?:ed|s)?[\s-]+(?:it\s+|this\s+)?off\b|\bfly\b/;
const FAILING = String.raw`(?:fail|buckl|break|broke|crack|crush|collaps|snap|ruptur|cripp?l|wrinkl)\w*`;
const SO_FIRST = /\bfirst\b|\bgovern|\bcritical\b|\bweakest\b|\bworst\b|\blowest\b/;
const SO_FAILS = new RegExp(String.raw`\b${FAILING}|\bnegative\b|\bbelow (?:zero|0)\b|\bunsafe\b|\boverload|\btoo (?:thin|weak)\b`);
const NOT_FAILS = new RegExp(String.raw`(?:\b(?:not|never|without|no|against|before|resists?|fail(?:s|ed)?\s+to)|n't)\s+(?:\w+\s+)?${FAILING}`, "g");
const CORE = /\b(?:core|honeycomb|foam)\b/; // a part of the wing only its finite element check works (ADR-0117 amendment 4)
const SO_HOLDS = /\b(?:hold|pass|surviv|withst|resist|stay|meet)\w*|\b(?:ok|okay|fine|safe|safely|strong|enough|positive|adequate|sufficient|good|carry|take|bear)\b/;

const HAS_TEN = /\b(?:has|have|there\s+is|is\s+there|are\s+there|there\s+are|keeps?|kept)\b[^,;?]*\b(?:10|ten)\s*(?:%|per)|\bthe\s+(?:10|ten)\s*(?:%|per)/, SPREADS = /±|\+\s*\/|\b(?:toleranc|error|scatter|spread|uncertain|variation|variability|deviat|band|leeway|inaccura|fluctuat|give or take|plus or minus|by\s+(?:about\s+|up\s+to\s+)?(?:10|ten)\s*(?:%|per))/;
/** What a question of the 10 % rule speaks of beside it. A 10 % beside a load alone is the load's. */
const OF_PLIES = /\b(?:rules?|pl(?:y|ies)|directions?|angles?|orientations?|layups?|laminates?|stack\w*|fib(?:re|er)s?|meets?|satisf\w+|compl(?:y|ies))\b|°|\bdeg/, SAYS_A_LOAD = /\b(?:loads?|loading|pull\w*|push\w*|lift|weight|gusts?|pressure|force)\b/;

/** "Does it need twice the load to fail?" asks which load breaks it, not whether that load does. */
const TAKES_TO_FAIL = /\b(?:needs?|requires?|takes?|took|needed|required)\b/;

/** What a yes-or-no question asks to be so: "will the spar break?" that it fails, "does the skin hold without buckling?" that it holds,
 * "does it pass or fail?" neither. */
function soAsked(text: string, ofPart: boolean): AskedVerdict["so"] {
  if (!ofPart && SO_FIRST.test(text)) return "first"; // what a question of a part compares is read in `orderAsked`
  const plainly = text.replace(NOT_FAILS, " hold ");
  const holds = SO_HOLDS.test(plainly), fails = SO_FAILS.test(plainly);
  return holds === fails || (fails && TAKES_TO_FAIL.test(plainly)) ? null : holds ? "holds" : "fails";
}

const DEFINING = /^(?:what's|whats|what is|what are)\s+(?:a |an )?(?:b-basis|a-basis|b-estimates?|allowables?|basis values?|design values?|ply drops?|run-?outs?|margins? of safety|buckling|shear flow|spar caps?|10 ?% rule|balance|symmetry)\b/;
const RULE_NAMES_CHECKED: WingRuleName[] = ["ten_percent", "in_a_row", "balance", "symmetry", "drop_count", "drop_ratio", "drop_cover"];

function topicOf(text: string): ResultTopic | null {
  if (/\blay-?ups?\b|\bstacking sequence\b|\bstacks?\b(?! together)|\bply angles\b|\bwhat plies\b|\bhow many plies (?:does|do|are|is)\b/.test(text)) return "layup";
  if (/\bdiverg/.test(text)) return "divergence";
  if (/\breversal\b/.test(text)) return "reversal";
  if (/\bfrequenc|\bnatural\b|\bvibrat|\bhz\b|\bmodes?\b/.test(text)) return "frequency";
  if (/\btwist/.test(text)) return "tip_twist";
  if (/\bdeflect|\bdisplace|\bhow (?:far|much) (?:does )?(?:it|the (?:tip|wing)) (?:bend|move)|\btip (?:moves|travel)/.test(text)) return "tip_deflection";
  if (/\bmass\b|\bweight\b|\bweigh(?:s)?\b|\bheavy\b|\bkg\b/.test(text)) return "mass";
  // "which failure criterion governs?", "what is the tsai-wu there?": the criterion the plies are checked by, and its value (ADR-0128)
  if (/\bcriteri(?:on|a)\b|\bfailure index\b|\btsai[\s-]*(?:wu|hill)\b|\bmax(?:imum)?[\s-]*strain\b/.test(text)) return "criterion";
  // "what load does the wing fail at?", "at what load does it fail": the factor on the limit load at which the lowest check reaches its
  // strength or buckles, not the verdict
  if (/\b(?:what|which) loads?\b[^?]*\b(?:fail|break|buckl)|\bat what load\b|\b(?:fail(?:ure|ing)?|breaking) loads?\b|\bloads? (?:at which|it|the wing) (?:fails?|breaks?)\b/.test(text)) {
    return "failure_load";
  }
  // "what is the highest stress in the spar?", "how stressed is the skin": a ply's stresses, not a buckling load or a margin alone
  if (/\bstress(?:es|ed)?\b|\bstess\b|\bstrees\b/.test(text) && !/\bbuckl|\bstress concentration/.test(text)) return "stress";
  const part = partsAsked(text)[0] ?? null, way = wayNamed(text); // "fail" and "break" ask of every margin of the part
  if (/\bwhich (?:part|check|member)\b|\bwhat (?:part|check) (?:fails|governs)\b|\bfails? first\b|\bgovern|\bcritical\b|\bweakest\b|\blowest margin\b|\bsmallest margin\b|\bworst\b/.test(text) && !part) {
    return "which";
  }
  if (part === "caps") return "caps";
  if (part) return way === null ? part : part === "skin" ? (way === "buckling" ? "skin buckling" : "skin plies") : way === "buckling" ? "web buckling" : "spar plies";
  if (/\bmargins?\b|\bpass(?:es)?\b|\bfail(?:s)?\b|\b(?:un)?safe\b|\bok(?:ay)?\b|\bhold(?:s)?\b|\bstrong enough\b|\bverdict\b|\bairworth|\bcertif|\bsign(?:ed|s)?[\s-]+(?:it\s+|this\s+)?off\b|\bgood to go\b/.test(text)) return "verdict";
  return null;
}

// --------------------------------------------------------------------------------------------------------- the page's answers

/** Where an answer points on the 3D wing (results plan, slice 5; ADR-0159): a wall of the box at a place along the span and a point of
 * its section, the case the answer is about (its index in the report's cases), and whether that case's deformed shape is shown. Every
 * value is the report's; the stage turns them into a part picked, a spot and a view. */
export type WingMark = {
  member: WingMemberName | null; station: number | null; point: [number, number] | null; case: number | null; shape: boolean;
};
/** One next step an answer offers (ADR-0159): a message the chat sends when it is tapped, read and previewed as any message, or a step
 * of the model tree opened. It carries no number: the preview or the step gives them. */
export type WingSuggest = { label: string; message?: string; panel?: string };

/** What the chat says: its kind, the answer as the heading, the lines under it (the basis first), and what it read; for an answer about
 * a part of the wing, the steps the page took to find it, where it is on the model and one next step (ADR-0159), and the working behind
 * its number, from the report (ADR-0160). */
export type WingSaid = {
  kind: string; heading: string; lines: string[]; data: Record<string, unknown>; panel?: string;
  steps?: string[]; mark?: WingMark; suggest?: WingSuggest; working?: ShownWorking;
  /** the wing the answer was read from, said under it by code (ADR-0099 amendment 19) */
  solvedFor?: string;
};

const said = (kind: string, heading: string, lines: string[] = [], data: Record<string, unknown> = {}, panel?: string): WingSaid =>
  ({ kind, heading, lines, data, ...(panel ? { panel } : {}) });

/** A wall of the box as the 3D wing names it, from the check's member: a spar cap sits on the skin of its side. */
export function memberName(member: string | null): WingMemberName | null {
  if (!member) return null;
  if (/\bcap\b/.test(member) || /\bskin\b/.test(member)) return /^upper\b/.test(member) ? "upper skin" : /^lower\b/.test(member) ? "lower skin" : null;
  if (/\bfront\b/.test(member)) return "front web";
  if (/\brear\b/.test(member)) return "rear web";
  return null;
}

/** The mark of a check in a case: its wall, its place along the span and its point in the section. */
function checkMark(report: WingReport, found: { case: WingCase }, check: WingCheck): WingMark {
  return { member: memberName(check.member), station: check.station, point: check.point, case: report.cases.indexOf(found.case), shape: false };
}

/** The ply's stress each failure mode reads, and the strength it is held to, by the engine's mode names (`failure.py`). */
const MODE_STRESS: Record<string, { index: 0 | 1 | 2; role: string; words: string }> = {
  "longitudinal tension": { index: 0, role: "F1t", words: "tension along the fibres" },
  "longitudinal compression": { index: 0, role: "F1c", words: "compression along the fibres" },
  "transverse tension": { index: 1, role: "F2t", words: "tension across the fibres" },
  "transverse compression": { index: 1, role: "F2c", words: "compression across the fibres" },
  "in-plane shear": { index: 2, role: "F6", words: "in-plane shear" },
};
const CRITERION_WORDS: Record<string, string> = { max_stress: "maximum stress", max_strain: "maximum strain", tsai_hill: "Tsai-Hill", tsai_wu: "Tsai-Wu" };
/** The criterion a message names, as the description keys it; null when it names none ("which failure criterion governs?"). */
function criterionNamed(text: string): string | null {
  return /\btsai[\s-]*wu\b/.test(text) ? "tsai_wu" : /\btsai[\s-]*hill\b/.test(text) ? "tsai_hill" : /\bmax(?:imum)?[\s-]*strain\b/.test(text) ? "max_strain"
    : /\bmax(?:imum)?[\s-]*stress (?:criteri|by)\b/.test(text) ? "max_stress" : null;
}

/** The one next step for what governs a check: plies at the angle that carries the load the mode names, or the step of the model tree
 * that holds what usually raises a buckling margin. General, as the assistant's "what usually raises it"; the preview gives the numbers. */
function suggestFor(check: WingCheckName, mode: string | null, member: string | null): WingSuggest | null {
  const part = check === "spar plies" || check === "web buckling" ? "the spar webs" : member && /\bcap\b/.test(member) ? "the spar caps" : "the skin";
  if (check === "skin buckling") return { label: "Open Geometry: ribs closer together shorten the panel", panel: "wing-geometry" };
  if (check === "web buckling" || mode === "in-plane shear") return { label: `Preview 2 more 45° plies in ${part}`, message: `add 2 45° plies to ${part}` };
  if (mode && mode.startsWith("longitudinal")) return { label: `Preview 2 more 0° plies in ${part}`, message: `add 2 0° plies to ${part}` };
  return { label: "Open Layup", panel: "wing-layup" };
}

/** What the page did to answer, in the words the mockup shows: what it read, what it found, and, when it points at the model, that. */
const readSteps = (report: WingReport, found: string, marked: boolean): string[] =>
  [`Read the hand calculation of the ${report.cases.length} case${report.cases.length === 1 ? "" : "s"} run`, found, ...(marked ? ["Marked it on the wing"] : [])];

/** The lowest ultimate margin of one check over every case run, with the case and where; null when nothing loads it. */
export function lowestOf(report: WingReport, check: WingCheckName): { margin: number; case: WingCase } | null {
  let best: { margin: number; case: WingCase } | null = null;
  for (const c of report.cases) {
    const m = c.checks[check]?.margin_ultimate;
    if (m !== null && m !== undefined && Number.isFinite(m) && (!best || m < best.margin)) best = { margin: m, case: c };
  }
  return best;
}

function caseWords(c: WingCase): string {
  return `case ${c.number} (${c.label})`;
}

function checkLine(report: WingReport, check: WingCheckName): string {
  const found = lowestOf(report, check);
  if (!found) return `${CHECK_WORDS[check]}: nothing loads it in the cases run.`;
  return `${CHECK_WORDS[check]} ${marginText(found.margin)}: ${whereWords(found.case.checks[check], report.units)}, ${caseWords(found.case)}.`;
}

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/** The basis of every margin, in one line (criterion 5): ultimate load, the strengths' basis, the hand calculation. */
function basisLine(report: WingReport): string {
  const basis = strengthWords(report.material);
  return `At ultimate load${basis ? `, on ${basis}` : ""}, by the hand calculation of the ${report.cases.length} case${report.cases.length === 1 ? "" : "s"} run.`;
}

/** Said under the margins when the wing is asked whether it is safe or may fly: the checks run are not a decision to build or fly it. */
const DECIDED_BY_ENGINEER = "Whether it may be built or flown is the engineer's call: these are the checks run, on the strengths shown.";

/** What the wing's checks are worked by, from its description: the factors on the limit load and the criterion; null without the
 * ultimate factor. */
export function factorsOf(wing: WingDescription | null): WingFactors | null {
  if (!wing) return null;
  const ultimate = valueAt(wing, "envelope.ultimate_factor"), proof = valueAt(wing, "envelope.proof_factor"), criterion = valueAt(wing, "envelope.criterion");
  return typeof ultimate === "number" ? { ultimate, proof: typeof proof === "number" ? proof : null, criterion: typeof criterion === "string" ? criterion : null } : null;
}

/** An answer about a check, with what the page did to find it, where it is on the model, one next step (ADR-0159) and the working of
 * its number (ADR-0160). */
function pointed(answer: WingSaid, report: WingReport, check: WingCheckName, found: { case: WingCase }, steps: string, wing: WingDescription | null): WingSaid {
  const c = found.case.checks[check];
  const mark = checkMark(report, found, c);
  const suggest = suggestFor(check, c.mode, c.member);
  const factors = factorsOf(wing), working = factors ? wingWorking(report, check, found.case, factors) : null;
  return { ...answer, steps: readSteps(report, steps, mark.member !== null), ...(mark.member !== null ? { mark } : {}), ...(suggest ? { suggest } : {}),
    ...(working ? { working } : {}) };
}

/** The answer to "show me the working" (ADR-0160): the working itself, its heading what it is of, its lines the same steps in words. */
export function workingSaid(working: ShownWorking, from: Pick<WingSaid, "mark" | "data"> = { data: {} }): WingSaid {
  return { ...said("working", `${working.title}: the working`, [working.where, ...working.words], { topic: "working", ...("check" in from.data ? { check: from.data.check } : {}) }),
    working, ...(from.mark ? { mark: from.mark } : {}) };
}

/** "Show me the working" after an answer that has one, naming no part: that answer's working, not the wing's governing check's. */
export function workingAgain(ask: WingAsk, last: WingSaid | null, before: readonly string[] = []): WingSaid | null {
  if (ask.route !== "wing-result" || ask.topic !== "working" || ask.part || !last?.working) return null;
  const at = last.data.judged_at; // the factor that answer was judged at, though the wing was changed since
  return judgedAt(workingSaid(last.working, last), ask.text ?? "", null, before, typeof last.data.checked === "string" ? last.data.checked : null, typeof at === "number" ? at : null);
}

/** The Yes or No of a question about one margin, the lowest of the checks it is of (ADR-0128 amendment 2), and what is so there. The
 * margin is at ultimate load; a load the question names is judged by the check's strength ratio, which is on the limit load. "Twice the
 * load" names neither limit nor ultimate, so it is answered only where both give one answer. `yes` null: the words ask neither, or the
 * load named cannot be compared (`unlike`). */
function wingVerdict(asked: AskedVerdict | undefined, check: WingCheck, wing: WingDescription | null): { yes: boolean | null; fails: boolean; at: string | null; unlike: boolean; ask?: string } {
  const level = asked?.level, at = level && namesLevel(level) ? levelWords(level) : null;
  let fails = (check.margin_ultimate ?? 0) < 0, unlike = false;
  if (level && at) {
    const factors = factorsOf(wing), ratio = check.strength_ratio, ultimate = factors?.ultimate ?? null, proof = factors?.proof ?? null;
    const multiple = level.of === "limit" || (level.of === null && level.safety !== null && level.times === level.safety) ? [level.times]
      : level.of === "proof" ? [proof === null ? null : level.times * proof] : level.of === "ultimate" ? [ultimate === null ? null : level.times * ultimate]
      : [level.times, ultimate === null ? null : level.times * ultimate];
    const failing = multiple.map((m) => (m === null || ratio === null ? null : ratio < m));
    if (level.unread !== null || level.quantities.length || failing.some((f) => f === null || f !== failing[0])) unlike = true;
    else fails = failing[0]!;
  }
  const so = asked?.so ?? null;
  return { yes: unlike || so === null || so === "first" ? null : so === "fails" ? fails : !fails, fails, at, unlike, ...(level && askForNumber(level) ? { ask: askForNumber(level)! } : {}) };
}

/** The heading of a verdict at a load the question names, and the line beside it: at what multiple of limit load the check goes. */
function atLevel(v: ReturnType<typeof wingVerdict>, check: WingCheck, name: WingCheckName): { heading: string; line: string } {
  const lead = v.yes === null ? "" : v.yes ? "Yes: " : "No: ";
  const words = `it ${v.fails ? "fails" : "holds"} at ${v.at}`;
  return { heading: v.unlike ? `Not compared at ${v.at}` : lead ? lead + words : capital(words),
    line: v.ask ?? (check.strength_ratio === null ? "Nothing loads it in the cases run."
      : `${CHECK_WORDS[name]} ${name.endsWith("buckling") ? "buckles the panel" : "reaches the ply's strength"} at ${shown(check.strength_ratio)} × limit load.`) };
}

/** Whether a wing's core holds, by its check: the core's lowest margin in shear, said to hold only where the check's own words do not say
 * that a finer mesh could take it (`core_words` in the check). */
function coreSaid(said: WingSaid, asked: AskedVerdict | undefined, check: WingFeReport): WingSaid {
  const level = asked?.level, so = level && namesLevel(level) && !(level.of === "ultimate" && level.times === 1) ? null : asked?.so ?? null; // the margins are at ultimate load
  const margins = check.cases.map((c) => c.core).filter((m): m is number => m !== null), left = check.not_checked ?? [];
  if (!margins.length) return { ...said, heading: "The core's shear is not judged", lines: left };
  const low = Math.min(...margins), found = `core shear ${marginText(low)}${level && namesLevel(level) ? " at ultimate load" : ""} by the finite element check`;
  const holds = low < 0 ? false : left.some((line) => line.startsWith("The core's shear margin")) ? null : true;
  const yes = so === "fails" ? holds === null ? null : !holds : so === "holds" ? holds : null;
  const heading = holds === null ? `Not shown to hold: ${found}` : yes === null ? capital(found) : `${yes ? "Yes" : "No"}: ${found}`;
  return { ...said, heading, lines: left };
}

/** An answer that the hand calculation gives as holding, where the finite element check of the same wing finds a margin under nothing
 * (ADR-0117 amendment 4): the check works what the hand calculation leaves out, a core's shear, so its finding leads and the hand's follows.
 * Any other answer, and a check that finds nothing short, leave it as it was. */
export function withCheck(said: WingSaid, ask: WingAsk, check: WingFeReport | null, wing: WingDescription | null, report: WingReport | null): WingSaid {
  const answer = check && report && ask.route === "wing-result" && ask.topic === "way" && said.kind === "result" ? wayChecked(said, ask, check, report, wing) : checkSaid(said, ask, check, wing, report), hand = said.data.checked;
  const at = factorsOf(wing)?.ultimate ?? null, checked = report && check ? wingChecked(report, check, wing) : typeof hand === "string" ? hand : null;
  if (answer !== said) return judgedAt({ ...answer, lines: answer.lines.filter((line) => line !== JUDGED_AT(at) && line !== hand) }, ask.text ?? "", wing, [], checked, at);
  return checked && typeof hand === "string" ? { ...said, data: { ...said.data, checked }, lines: said.lines.map((line) => (line === hand ? checked : line)) } : said;
}
function checkSaid(said: WingSaid, ask: WingAsk, check: WingFeReport | null, wing: WingDescription | null, report: WingReport | null): WingSaid {
  if (!check || said.kind !== "result" || ask.route !== "wing-result") return said;
  if (ask.among) return report ? { ...said, ...whollyRead(partsAnswer(ask, ask.among, report, check, wing), ask, wing) } : said;
  const named = partNamed(ask);
  if (named) return partChecked(said, ask, named, check, wing);
  if (!["verdict", "which"].includes(ask.topic)) return said;
  if (ask.core && check.core_shear_worked && check.not_checked?.length) return coreSaid(said, ask.verdict, check);
  const short = feShort(check), hand = typeof said.data.margin === "number" ? said.data.margin : null;
  if (!short || (hand !== null && hand < short.margin)) return said; // the hand calculation's own lowest is lower still: it leads already
  const found = `${short.what} ${marginText(short.margin)} by the finite element check`;
  const so = ask.topic === "which" || ask.verdict?.so === "first" || ask.decides ? null : ask.verdict ? ask.verdict.so : ask.topic === "verdict" ? "holds" : null;
  const level = ask.verdict?.level, other = level && namesLevel(level) && !(level.of === "ultimate" && level.times === 1); // the check's margins are at ultimate load
  // a wing that holds does so in every case and place, one the check finds short does not: what names one of them ("at cruise") is then not read
  const unread = said.data.left || !so && !other || !ask.text ? said : unreadSaid(said, leftOfWing(ask.text, { of: partAsked(ask.topic), holds: false, member: null, caps: wing !== null && hasSparCaps(wing) }), ask.text);
  if (unread.data.left) return { ...unread, lines: [unread.lines[0], `${capital(found)}, at ultimate load.`, ...unread.lines.slice(1)] }; // no yes and no no there either
  const heading = other ? `${capital(found)}, at ultimate load` : so === "holds" ? `No: ${found}` : so === "fails" ? `Yes: ${found}` : capital(found);
  return { ...said, heading, lines: [`By hand, which does not work all the check does: ${said.heading.replace(/^(Yes|No): /, "")}.`, ...said.lines] };
}

/** A part of the wing a question names, whose own margins judge it: a spar is its web and, on a wing with caps, its caps. */
const PART_NAMES: Record<PartNamed, string> = { skin: "skin", web: "web", spar: "spar", caps: "spar caps" };
/** "rear spar": the part with the side the question names. */
const sideName = (sides: readonly PartSide[], part: PartNamed): string => [...sides, PART_NAMES[part]].join(" ");
/** Said where the wall a question names is not the one a margin is of: the engine names the lower of the two in each case, and no more is known. */
const otherSide = (sides: readonly PartSide[], part: PartNamed, member: string | null): string =>
  `In each case the page names only the lower of the two${member ? `, here the ${member}` : ""}: the ${sideName(sides, part)}'s own margin is no lower, and is not given.`;
const PART_CHECKS: Record<PartNamed, readonly WingCheckName[]> = { skin: ["skin plies", "skin buckling"], web: ["spar plies", "web buckling"], spar: ["spar plies", "web buckling", "skin plies"], caps: ["skin plies"] };
/** The part an answer of this topic is about, and the one check it asks for where it names one ("does the skin buckle?"). */
function partNamed(ask: Extract<WingAsk, { route: "wing-result" }>): { part: PartNamed; only: WingCheckName | null } | null {
  if (ask.topic === "skin" || ask.topic === "web" || ask.topic === "spar" || ask.topic === "caps") return { part: ask.topic, only: null };
  if (!(CHECK_NAMES as readonly string[]).includes(ask.topic)) return null;
  return { part: ask.topic.startsWith("skin") ? "skin" : partsAsked(ask.text ?? "")[0] === "spar" ? "spar" : "web", only: ask.topic as WingCheckName };
}
type PartMargin = { check: WingCheckName; margin: number; case: WingCase };
/** A part's margins by the hand calculation. The engine checks the skins and the spar caps together and names the lower of the two, so a
 * margin of that check is the part's `own` only where the part is the one named; the other's is not lower than it, and no more is known. */
function partMargins(report: WingReport, part: PartNamed, checks: readonly WingCheckName[]): { own: PartMargin | null; shared: PartMargin | null } {
  let own: PartMargin | null = null, shared: PartMargin | null = null;
  for (const check of checks) for (const c of report.cases) {
    const worked = c.checks[check], margin = worked?.margin_ultimate;
    if (margin === null || margin === undefined || !Number.isFinite(margin)) continue;
    const mine = check !== "skin plies" || (part === "skin" ? !isCap(worked.member) : isCap(worked.member)), found = { check, margin, case: c };
    if (mine && (!own || margin < own.margin)) own = found;
    if (!mine && (!shared || margin < shared.margin)) shared = found;
  }
  return { own, shared };
}
const TOGETHER = "The skins and the spar caps are checked together, and only the lower of the two is named.";

/** The answer about a part the question names: judged on every margin the page has of it, the lowest first, so that it holds only where all
 * of them do (ADR-0128 amendment 6). A question of one check ("does the skin buckle?") is answered for that one, and names another of the
 * part's margins that falls short beside it, never with a Yes that it holds. */
function partAnswer(ask: Extract<WingAsk, { route: "wing-result" }>, { part, only }: { part: PartNamed; only: WingCheckName | null }, report: WingReport, wing: WingDescription | null): WingSaid {
  const name = PART_NAMES[part], caps = wing ? hasSparCaps(wing) : hasCaps(report);
  const all = PART_CHECKS[part].filter((c) => part !== "spar" || c !== "skin plies" || caps), checks = only ? [only] : all; // a spar without caps is its web
  if (part === "caps" && !caps && wing) return said("result", "This wing has no spar caps", ["Each of its spars is a web alone: ask of the web, the skins or the whole wing."], { topic: ask.topic });
  const { own, shared } = partMargins(report, part, checks);
  if (!own && !shared) return said("none", only ? `${CHECK_WORDS[only]}: nothing loads it yet` : `Nothing loads the ${part === "caps" ? name : `${name}s`} yet`);
  if (part === "caps" && /\bbuckl/i.test(ask.text ?? "")) return said("result", "The buckling of the spar caps is not checked", [checkLine(report, "skin plies"), TOGETHER], { topic: ask.topic });
  const judge = (m: PartMargin | null) => (m ? wingVerdict(ask.verdict, m.case.checks[m.check], wing) : null);
  const mine = judge(own), theirs = judge(shared), notKnown = !mine?.fails && !!theirs?.fails;
  // where all hold, the lowest of them stands, shared or not, but a spar's caps never lend it a skin's
  const low = (notKnown ? shared : mine?.fails || !shared || (own && (part === "spar" || own.margin <= shared.margin)) ? own : shared)!, v = judge(low)!;
  const words = only ? CHECK_WORDS[only].toLowerCase() : `${low === shared && part !== "spar" ? (part === "caps" ? "skin and spar cap" : "skin") : low.check === "skin plies" && part !== "skin" ? "spar cap" : part === "skin" ? "skin" : "web"} margin`;
  const lines = [...checks.map((c) => checkLine(report, c)), ...(checks.includes("skin plies") && (part !== "skin" || isCap(low.case.checks[low.check].member)) ? [TOGETHER] : []),
    ...(part === "skin" && !only ? report.not_checked ?? [] : []), basisLine(report)];
  const answer = (heading: string, first: string[] = []) => pointed(said("result", heading, [...first, ...lines], { topic: ask.topic, check: low.check, margin: low.margin, ...(notKnown ? { notKnown: true } : {}) }), report, low.check, low,
    only ? `Found the lowest ${CHECK_WORDS[only].toLowerCase()} margin` : `Found the ${part === "skin" ? "skins'" : part === "caps" ? "spar caps'" : "spar webs'"} lowest margin`, wing);
  const alone = `${only ? CHECK_WORDS[only] : capital(name)}: ${only ? "" : "lowest margin "}${marginText(low.margin)}`;
  const at = v.at ? atLevel(v, low.case.checks[low.check], low.check) : null, member = low.case.checks[low.check].member, sides = sidesAsked(ask.text ?? "", part);
  const elsewhere = !notKnown && low === own && onSides(member, sides) === false; // the margin is of the part's other wall
  if (elsewhere) lines.unshift(otherSide(sides, part, member));
  if (notKnown) return answer(`Not known for the ${name} alone: ${low.case.checks[low.check].member ?? "skin"} ${marginText(low.margin)}`, at ? [at.line] : []);
  const other = only && !v.fails && !v.unlike ? partMargins(report, part, all.filter((c) => c !== only)).own : null;
  if (other && judge(other)!.fails) return answer(butShort(v.at ? `${CHECK_WORDS[only!]} holds at ${v.at}` : v.yes === false ? `No: ${words} ${marginText(low.margin)}` : `${CHECK_WORDS[only!]} ${marginText(low.margin)}`,
    `${other.check === "skin plies" && part === "spar" ? "spar cap strength" : CHECK_WORDS[other.check].toLowerCase()} ${v.at ? "does not" : marginText(other.margin)}`), [...(at ? [at.line] : []), checkLine(report, other.check)]);
  if (elsewhere && v.yes === null) return answer(`Not known for the ${sideName(sides, part)} alone: ${member} ${marginText(low.margin)}`, at ? [at.line] : []);
  return at ? answer(at.heading, [at.line]) : answer(!ask.verdict || v.yes === null ? alone : `${v.yes ? "Yes" : "No"}: ${words} ${marginText(low.margin)}`);
}
/** The answer to a question of several parts, or of which goes first, on every margin the page has of them, by hand and by the finite element
 * check where there is one (ADR-0128 amendment 6). With "and" every part has to hold, with "or" one that fails is a yes. What goes first is said
 * only where the margins put it there; else, and where the words leave the yes open, the lowest margins are listed in order. */
function partsAnswer(ask: Extract<WingAsk, { route: "wing-result" }>, { parts, order }: PartsAsked, report: WingReport, check: WingFeReport | null, wing: WingDescription | null): WingSaid {
  const caps = wing ? hasSparCaps(wing) : hasCaps(report), text = ask.text ?? "", mixed = !order && twoWays(text), way = mixed ? null : wayNamed(text), so = mixed ? null : ask.verdict?.so ?? null;
  const asked = [...new Set([...parts, ...(order?.of.parts ?? []), ...(order?.than && order.than !== "all" ? order.than.parts : [])])];
  if (asked.includes("caps") && !caps && wing) return said("result", "This wing has no spar caps", ["Each of its spars is a web alone: ask of the web, the skins or the whole wing."], { topic: ask.topic });
  const cored = (["skin", "spar"] as const).filter((key) => hasCore(wing, key)).map((key) => (key === "skin" ? "skin" as const : "web" as const));
  const all = marginsOf(report, check, caps, cored), sided = !!order?.of.sides?.length || (!!order && !!order.than && order.than !== "all" && !!order.than.sides?.length) || (!order && parts.some((part) => sidesAsked(text, part).length));
  const what = (m: MarginOf) => (sided && m.hand && m.member ? `${m.what.replace(/^(?:skin|spar cap|spar(?= web)) /, "")} of the ${m.member}` : m.what), by = (m: MarginOf) => `${what(m)} ${marginText(m.margin)}${m.hand ? "" : " by the finite element check"}`;
  const together = caps && asked.some((part) => part !== "web") ? [TOGETHER] : [];
  const answer = (heading: string, low: MarginOf, lines: string[]): WingSaid => {
    const whole = said("result", heading, [...lines, ...together, basisLine(report)], { topic: ask.topic, margin: low.margin, ...(low.hand ? { check: low.hand.check } : {}) });
    return low.hand ? pointed(whole, report, low.hand.check, low.hand, "Compared the margins of the parts named", wing) : whole;
  };
  /** Each kind of margin once, at its lowest: "web buckling −0.300, skin strength −0.100 by the finite element check". */
  const inOrder = (from: readonly MarginOf[]): MarginOf[] => from.filter((m, i) => from.findIndex((n) => what(n) === what(m) && !n.hand === !m.hand) === i);
  const list = (from: readonly MarginOf[]) => `Lowest first: ${inOrder(from).map(by).join(", ")}.`;
  if (!all.length) return said("none", "Nothing loads the wing's parts yet");
  if (order) {
    const first = parts.length > 1 && order.than === "all" ? null : goesFirst(all, order), mine = marginsFor(all, order.of).own[0];
    const others = order.than === "all" || !order.than ? marginsFor(all, order.of, true).own : marginsFor(all, order.than).own;
    if (first !== null && so === "first" && ask.verdict) {
      return first ? answer(`Yes: ${by(mine)}, ${order.than === "all" ? "the lowest of all" : others[0] ? `before ${what(others[0])} ${marginText(others[0].margin)}` : "the lower of the two"}`, mine, [list(all)])
        : answer(`No: ${what(others[0])} first, ${marginText(others[0].margin)}${others[0].hand ? "" : " by the finite element check"}`, others[0], [list(all)]);
    }
    const both = order.than === "all" || !order.than ? null : marginsForAll(all, [order.of, order.than]), named = both ? all.filter((m) => both.own.includes(m) || both.maybe.includes(m)) : parts.length > 1 ? marginsForAll(all, parts.map((part) => ({ parts: [part], way }))).own : all, two = inOrder(named).slice(0, 2);
    return answer(`Lowest first: ${two.map((m) => `${what(m)} ${marginText(m.margin)}`).join(", ")}`, two[0], [list(all), ...(ask.verdict ? [order.than ? "The margins do not say plainly which of the two goes first." : "The lowest margin of each, over all the cases run and with no part of the wing failed: that alone does not answer the question."] : [])]);
  }
  const things = (by: typeof way) => parts.map((part) => ({ parts: [part], way: by, sides: sidesAsked(text, part) })), { own, maybe } = marginsForAll(all, things(way)), level = ask.verdict?.level, at = !!level && namesLevel(level), plain = !at || (level!.of === "ultimate" && level!.times === 1);
  if (!own.length && !maybe.length) return said("none", "Nothing loads these parts yet");
  const judge = (m: MarginOf) => (m.hand ? wingVerdict(ask.verdict, m.hand.case.checks[m.hand.check], wing) : null), falls = (m: MarginOf): boolean | null => { const v = judge(m); return v ? (v.unlike ? null : v.fails) : plain || m.margin >= 0 ? m.margin < 0 : null; };
  const eachOf = things(way).map((thing) => ({ part: thing.parts[0], sides: thing.sides, ...marginsFor(all, thing) })), fails = own.some((m) => falls(m) === true), unsure = [...own, ...maybe].some((m) => falls(m) === null) || (!fails && maybe.some((m) => falls(m)));
  const holds = !fails && !unsure, allFail = eachOf.every((one) => one.own.some((m) => falls(m) === true)), low = own[0] && !(holds && maybe[0] && maybe[0].margin < own[0].margin) ? own[0] : maybe[0], v = judge(low); // what holds is said with the lowest margin it can have
  const yes = neither(text) || (so !== "holds" && so !== "fails") ? null : holds ? so === "holds" : allFail || (fails && anyOfThem(text) === (so === "fails")) ? so === "fails" : null;
  const lines = [list([...own, ...maybe].sort((a, b) => a.margin - b.margin)), ...(parts.includes("skin") && !check ? report.not_checked ?? [] : [])];
  const beyond = way && !fails ? marginsForAll(all, things(null)).own.find((m) => falls(m) === true) : undefined;
  const named = v?.at && low.hand ? atLevel({ ...v, yes }, low.hand.case.checks[low.hand.check], low.hand.check) : null;
  // a part whose own margin the page does not know, beside one that falls short in the same check, is said to be so and not given the higher number
  const each = eachOf.map(({ part, sides, own: mine, maybe: other }) => ({ name: sideName(sides, part), margin: mine[0] && (falls(mine[0]) || !other.some((m) => falls(m))) ? mine[0].margin : null })).sort((a, b) => (a.margin ?? Infinity) - (b.margin ?? Infinity));
  const heading = named && (v!.unlike || yes !== null) ? named.heading : yes !== null ? `${yes ? "Yes" : "No"}: ${by(low)}${!holds ? "" : own.includes(low) ? ", the lowest of them" : ", none of them lower"}`
    : !fails && unsure && maybe[0] ? `Not known for the ${listed(each.filter((one) => one.margin === null).map((one) => one.name))} alone: ${maybe[0].hand ? maybe[0].hand.case.checks[maybe[0].hand.check].member ?? maybe[0].what : maybe[0].what} ${marginText(maybe[0].margin)}`
    : `Lowest first: ${each.map(({ name, margin }) => `${name} ${margin === null ? "not known alone" : marginText(margin)}`).join(", ")}`;
  return answer(beyond ? butShort(heading, `${beyond.what} ${marginText(beyond.margin)}`) : heading, low, [...(named ? [named.line] : []), ...lines]);
}
/** Whether a part of the wing is a sandwich with a core. */
const hasCore = (wing: WingDescription | null, key: "skin" | "spar"): boolean => { const layup = wing?.[key]; return typeof layup === "object" && layup !== null && !Array.isArray(layup) && Number((layup as Record<string, unknown>).core_thickness) > 0; };

/** One check that holds beside another of the same part that does not: both in the heading, and no Yes. */
const butShort = (holds: string, short: string): string => `${holds.replace(/^Yes: (.)/, (_, letter: string) => letter.toUpperCase()).replace(/, at a factor of [\d.,]+$/, "")}, but ${short}`;
const hasCaps = (report: WingReport): boolean => report.cases.some((c) => isCap(c.checks["skin plies"]?.member ?? null));

/** The same with the finite element check of this wing, whose finding leads where it is the lower (ADR-0117 amendment 4). */
function partChecked(answer: WingSaid, ask: Extract<WingAsk, { route: "wing-result" }>, { part, only }: { part: PartNamed; only: WingCheckName | null }, check: WingFeReport, wing: WingDescription | null): WingSaid {
  const caps = !!wing && hasSparCaps(wing), cored = (["skin", "spar"] as const).filter((key) => hasCore(wing, key));
  if (part === "caps" && !caps) return answer;
  const side = part === "skin" ? "skin" : "spar";
  /** Whether a finding is the part's own, null where it is one of two parts' or walls' and the check does not say which. */
  const sides = sidesAsked(ask.text ?? "", part), owns = (f: WingFeShort): boolean | null => { const mine = ofPart(f); return mine && !onSides(f.of, sides) ? null : mine; };
  const ofPart = (f: WingFeShort): boolean | null => f.of === "skin" ? (caps ? (part === "web" ? false : null) : part === "skin") : f.of === "web" ? part === "web" || part === "spar"
    : f.of === "core" ? (part === "caps" || !cored.includes(side) ? false : cored.length === 1 || null) : f.of === "rib" ? false : part !== "caps" && f.of.includes(side);
  const kind = (f: WingFeShort): boolean => !only || (only.endsWith("buckling") ? f.what.endsWith("buckling") : f.of === "skin" || f.of === "web");
  const all = feShorts(check), hand = typeof answer.data.margin === "number" ? answer.data.margin : null, handFalls = hand !== null && hand < 0 && !answer.data.notKnown;
  const by = (f: WingFeShort) => `${f.what} ${marginText(f.margin)} by the finite element check`, beside = `By hand, which does not work all the check does: ${answer.heading.replace(/^(Yes|No): /, "")}.`;
  // a part that holds does so in every case and place, one the check finds short does not: what names one of them ("at cruise") is then not read
  const led = (heading: string): WingSaid => {
    const unread = answer.data.left || !/^(?:Yes|No)\b/.test(heading) || !ask.text ? answer : unreadSaid(answer, leftOfWing(partRead(ask), { of: partAsked(ask.topic), holds: false, member: null, caps }), ask.text);
    if (!unread.data.left) return { ...answer, heading, lines: [beside, ...answer.lines] };
    return { ...unread, lines: [unread.lines[0], `${capital(heading.replace(/^(?:Yes|No): /, ""))}, at ultimate load.`, ...unread.lines.slice(1)] }; // no yes and no no there either
  };
  const level = ask.verdict?.level, other = level && namesLevel(level) && !(level.of === "ultimate" && level.times === 1), so = ask.verdict?.so ?? null; // the check's margins are at ultimate load
  const short = all.find((f) => kind(f) && owns(f)), unsure = all.find((f) => kind(f) && owns(f) === null), beyond = only ? all.find((f) => !kind(f) && owns(f) !== false) : undefined; // one that may be the part's own is named too
  if (short && !(handFalls && hand! < short.margin)) return led(other ? `${capital(by(short))}, at ultimate load` : so === "holds" ? `No: ${by(short)}` : so === "fails" ? `Yes: ${by(short)}` : capital(by(short)));
  if (handFalls) return answer;
  if (unsure) return led(`Not known for the ${sideName(sides, part)} alone: ${unsure.what} ${marginText(unsure.margin)}`);
  return beyond && !answer.data.notKnown ? { ...answer, heading: butShort(answer.heading, `${beyond.what} ${marginText(beyond.margin)}`), lines: [`${capital(by(beyond))}, at ultimate load.`, ...answer.lines] } : answer;
}

/** The lowest margin of what the hand calculation checked, which stands under every answer about a way it does not check. */
const lowestChecked = (report: WingReport): string | null => (report.governing ? `In what was checked: lowest margin ${marginText(report.governing.margin_ultimate)}, ${CHECK_WORDS[report.governing.check].toLowerCase()}, over the ${report.cases.length} cases run.` : null);

/** What is said of a way of failing the wing is not checked for: that it is not, neither a yes nor a no, then what was found in what was
 * checked. Where the question names another wing too, that is said in place of this one's verdict. */
function wayAnswer(ask: Extract<WingAsk, { route: "wing-result" }>, report: WingReport, wing: WingDescription | null, ways: readonly Way[] = ask.way?.ways ?? []): WingSaid {
  const words = wayWords(ways, "wing", ways.every((way) => way.by) ? "by hand" : "for this wing"), g = report.governing;
  const other = wing && ask.way ? wingOtherCase(ask.way.rest, wing, true, comparesLevel(ask)) : null;
  // a load or a factor of safety the question names is answered for what was checked, as its verdict would be without the way
  const worked = g && report.cases.find((c) => c.number === g.case && c.altitude === g.altitude)?.checks[g.check];
  const v = worked && comparesLevel(ask) ? wingVerdict(ask.verdict, worked, wing) : null, at = v?.at && worked && g ? atLevel({ ...v, yes: null }, worked, g.check) : null;
  const level = !at || other ? [] : [v!.unlike ? `${at.heading}. ${at.line}` : `Of what was checked, ${at.line.charAt(0).toLowerCase()}${at.line.slice(1)}`];
  const found = other && wing ? [wingOtherCaseLines(other, wing).lines[0]] : g ? [lowestChecked(report)!] : [];
  return said("result", words.heading, [words.line, ...(ways.some((way) => way.by) ? ["The finite element check works that: start it under the results."] : []), ...found, ...level, ...(ask.decides ? [DECIDED_BY_ENGINEER] : [])],
    { topic: "way", ways: ways.map((way) => way.name), ...(g && !other ? { margin: g.margin_ultimate } : {}) });
}

/** Words of something besides the ribs that could hold or fail. */
const OF_ANOTHER_PART = /\b(?:wings?|skins?|webs?|spars?|caps?|flanges?|cores?|panels?|box|it|they|everything|anything|all\s+(?:parts|of\s+it)|the\s+rest|others?|parts?|structure|pl(?:y|ies)|stringers?)\b/i;
/** The same with the finite element check of this wing: a rib's strength and flutter are its to answer, and a margin it finds short leads what
 * was checked. */
function wayChecked(said: WingSaid, ask: Extract<WingAsk, { route: "wing-result" }>, check: WingFeReport, report: WingReport | null, wing: WingDescription | null): WingSaid {
  if (!report || !ask.way) return said;
  const ribs = check.cases.map((c) => c.rib).filter((m): m is number => m !== null), speeds = (check.flutter?.altitudes ?? []).filter((a) => a.speed !== null);
  const works = (way: Way) => (way.by === "rib" && ribs.length > 0) || (way.by === "flutter" && !!check.flutter);
  const left = ask.way.ways.filter((way) => !works(way)), worked = ask.way.ways.filter(works), found: string[] = [];
  if (worked.some((way) => way.by === "rib")) {
    const low = Math.min(...ribs), level = ask.verdict?.level, plain = !level || !namesLevel(level);
    const unread = leftOfWing((ask.text ?? "").replace(/\b(?:(?:the|any|all|a|of|its)\s+)*ribs?\b/gi, "the wing"), { of: "wing", holds: low >= 0, member: null, caps: false }).length > 0; // a word not understood gets no yes and no no
    const more = OF_ANOTHER_PART.test((ask.text ?? "").replace(/\bwing(?:['’]?s)?\s+(?=ribs?\b)/gi, "")); // a yes of the ribs would be read as one of the skins too
    const so = plain && !unread && !more && !left.length ? ask.verdict?.so : null;
    const words = `rib strength ${marginText(low)} by the finite element check`;
    found.push(so === "holds" ? `${low < 0 ? "No" : "Yes"}: ${words}` : so === "fails" ? `${low < 0 ? "Yes" : "No"}: ${words}` : `${capital(words)}, at ultimate load`);
  }
  if (worked.some((way) => way.by === "flutter")) {
    const slow = speeds.length ? speeds.reduce((a, b) => (b.speed! < a.speed! ? b : a)) : null, u = check.units;
    found.push(slow ? `Lowest flutter speed ${shown(slow.speed)} ${unitText(u.speed)} by the finite element check` : "No flutter found by the finite element check at the altitudes run");
  }
  const short = feShort(check), all = wayAnswer({ ...ask, way: { ...ask.way, ways: left } }, report, wing, left), base = left.length || !found.length ? all : null;
  const falls = short ? [`By the finite element check it falls short: ${short.what} ${marginText(short.margin)}.`] : [];
  if (!base) return { ...said, heading: found[0], lines: [...found.slice(1).map((line) => `${line}.`), ...falls, ...[lowestChecked(report)].filter((line) => line !== null && !all.lines.includes(line)) as string[], ...all.lines.slice(1)], data: { topic: "way", ways: [] } };
  return { ...base, lines: [base.lines[0], ...found.map((line) => `${line}.`), ...falls, ...base.lines.slice(1)] };
}

function resultAnswer(ask: Extract<WingAsk, { route: "wing-result" }>, report: WingReport, wing: WingDescription | null): WingSaid {
  const u = report.units, d = report.design;
  if (!report.cases.length && ["way", "verdict", "which", ...CHECK_NAMES, "skin", "web", "spar", "caps", "tip_deflection", "tip_twist", "stress", "working", "criterion", "failure_load"].includes(ask.topic)) {
    return said("none", "No case could run yet", ["Every case still needs a value: the list under the results says which."], {}, "wing-loads");
  }
  const g = report.governing;
  switch (ask.topic) {
    case "way": return wayAnswer(ask, report, wing);
    case "verdict": case "which": {
      const words = answerWords(report);
      if (!g) return said("none", words.verdict, [words.detail]);
      // whether the core holds is never the hand calculation's to say: the check's, where there is one (`withCheck`)
      if (ask.core && report.not_checked?.length) return said("result", "The core's shear is not checked by hand", report.not_checked, { topic: ask.topic });
      const governing = report.cases.find((c) => c.number === g.case && c.altitude === g.altitude);
      const check = governing?.checks[g.check];
      const member = check?.member ? capital(check.member) : CHECK_WORDS[g.check];
      const v = ask.topic === "verdict" && check ? wingVerdict(ask.decides && ask.verdict ? { ...ask.verdict, so: null } : ask.verdict ?? { so: "holds", level: askedLevel("") }, check, wing) : null;
      const named = v?.at && check ? atLevel(v, check, g.check) : null;
      const heading = ask.topic === "which" ? `${member} first: ${marginText(g.margin_ultimate)}`
        : named ? named.heading : ask.decides || v!.yes === null ? words.verdict : `${v!.yes ? "Yes" : "No"}: ${words.verdict.charAt(0).toLowerCase()}${words.verdict.slice(1)}`;
      const answer = said("result", heading, [...(named ? [named.line] : []), words.detail, basisLine(report), ...(ask.decides ? [DECIDED_BY_ENGINEER] : [])],
        { topic: ask.topic, check: g.check, margin: g.margin_ultimate });
      return governing ? pointed(answer, report, g.check, { case: governing }, "Found the part with the lowest margin", wing) : answer;
    }
    case "skin": case "web": case "spar": case "caps": case "skin plies": case "spar plies": case "skin buckling": case "web buckling":
      return ask.among ? partsAnswer(ask, ask.among, report, null, wing) : partAnswer(ask, partNamed(ask)!, report, wing);
    case "stress": return stressAnswer(ask.part ?? null, report, wing, ask.stress);
    case "criterion": return criterionAnswer(ask.named ?? null, report, wing);
    case "failure_load": return failureLoadAnswer(report, wing);
    case "working": return workingAnswer(ask.part ?? null, ask.check ?? null, report, wing);
    case "mass": {
      const parts = [`skins ${shown(d.mass_skins, 3)}`, ...(d.mass_caps ? [`spar caps ${shown(d.mass_caps, 3)}`] : []), `spar webs ${shown(d.mass_spars, 3)}`,
        ...(d.mass_core ? [`core ${shown(d.mass_core, 3)}`] : [])];
      return said("result", `${shown(d.mass)} ${unitText(u.mass)}, one side of the wing`,
        [`The box between the spars: ${parts.join(", ")} ${unitText(u.mass)}. Ribs, fittings and the parts ahead of and behind the box are not counted.`,
          "From the plies' and the core's density, by the hand calculation."], { topic: "mass", value: d.mass });
    }
    case "tip_deflection": case "tip_twist": {
      const key = ask.topic;
      const top = report.cases.reduce((a, b) => (Math.abs(b[key]) > Math.abs(a[key]) ? b : a));
      const unit = unitText(key === "tip_deflection" ? u.deflection : u.twist);
      const what = key === "tip_deflection" ? "Tip deflection" : "Tip twist";
      // the case's shape at true scale on the model, the root fixed: how far the tip goes is seen where it goes (ADR-0159)
      return {
        ...said("result", `${what} ${shown(top[key])} ${unit}, ${`case ${top.number}`}`,
          [`The largest of the ${report.cases.length} cases run: ${caseWords(top)}, at limit load, by the hand calculation.`], { topic: key, value: top[key], case: top.number }),
        steps: readSteps(report, `Found the case with the largest tip ${key === "tip_deflection" ? "deflection" : "twist"}`, false).concat("Showed its shape on the wing, at true scale"),
        mark: { member: null, station: null, point: null, case: report.cases.indexOf(top), shape: true },
        suggest: { label: "Which part fails first?", message: "which part fails first?" },
      };
    }
    case "frequency":
      return said("result", `First bending frequency ${shown(d.first_bending_frequency)} ${unitText(u.frequency)}`,
        ["One side of the wing, by the hand calculation. The finite element check works the vibration modes in full."], { topic: "frequency", value: d.first_bending_frequency });
    case "layup": return layupAnswer(null, null); // answered from the description, by wingAnswer
    case "divergence": case "reversal": {
      const a = report.aeroelastic;
      const speed = ask.topic === "divergence" ? a?.divergence_speed : a?.reversal_speed;
      const never = ask.topic === "divergence" ? a?.divergence_never : a?.reversal_never;
      const over = ask.topic === "divergence" ? a?.divergence_over_dive : a?.reversal_over_dive;
      const what = ask.topic === "divergence" ? "Divergence" : "Aileron reversal";
      if (!a || (speed === null && !never)) return said("none", `${what} not worked yet`, [a?.needs.length ? `It needs: ${a.needs.join(", ")}.` : "It needs the wing's aerodynamic values on the Loads step."], {}, "wing-loads");
      if (never) return said("result", `${what}: none at any speed`, ["By the hand calculation of the wing's stiffness and its aerodynamic values."], { topic: ask.topic });
      return said("result", `${what} at ${shown(speed)} ${unitText(u.speed)}`,
        [`${over !== null && over !== undefined ? `${shown(over)} times the dive speed` : "The dive speed is not set"}, by the hand calculation.`], { topic: ask.topic, value: speed });
    }
  }
}

/** Whether a failure mode's stress is the one asked for, by its direction and its sign. */
function isMode(asked: AskedStress, mode: string): boolean {
  const index = MODE_STRESS[mode]?.index;
  return (!asked.component || index === { fibre: 0, transverse: 1, shear: 2, through: 3 }[asked.component])
    && (!asked.sense || (index !== 2 && MODE_STRESS[mode].words.startsWith(asked.sense)));
}

/** The stress of the ply nearest its strength (results plan, slice 5; ADR-0159): the lowest margin of the ply checks of the part named
 * (the skin with its spar caps, or the spar webs; both when none is named) over every case, and that ply's stresses at limit load as the
 * engine keeps them where the check governs (ADR-0153). The heading is the stress its failure mode reads, by size, in the mode's words:
 * the stress nearest its strength, which need not be the largest of the three. Every number is the report's. */
function stressAnswer(part: WingPart | null, report: WingReport, wing: WingDescription | null, asked?: AskedStress): WingSaid {
  if (part === "rib") {
    return said("none", "A rib's own stresses are not worked", ["The hand calculation takes the ribs as the ends of the bays the skins and webs buckle in; it does not work a rib's own load. The finite element check models them."]);
  }
  const checks: WingCheckName[] = part === "spar" ? ["spar plies"] : part === "skin" || part === "cap" ? ["skin plies"] : ["skin plies", "spar plies"];
  const found = checks.map((check) => ({ check, low: lowestOf(report, check) })).filter((x) => x.low);
  if (!found.length) return said("none", "Nothing loads those plies yet");
  const { check, low } = found.reduce((a, b) => (b.low!.margin < a.low!.margin ? b : a));
  const c = low!.case.checks[check];
  const stress = c.ply_stress, mode = c.mode ? MODE_STRESS[c.mode] : undefined;
  if (!stress || !mode) {
    return said("none", "This answer has no ply stresses", ["It was worked before the engine kept a ply's stresses: work the wing again to see them."], { topic: "stress" });
  }
  const u = report.units, unit = unitText(u.stress);
  const at = c.station === null ? "" : c.station === 0 ? " at the root" : ` ${shown(c.station, 3)} ${unitText(u.length)} from the root`;
  const criterion = CRITERION_WORDS[String((wing?.envelope as Record<string, unknown> | undefined)?.criterion ?? "")];
  const strength = report.material?.strengths.find((s) => s.role === mode.role);
  const basis = strengthWords(report.material);
  // the value, what it is and the part it is in; where along the span too, unless the heading would pass 60 characters, when the place
  // along the span opens the first line instead (criterion 8)
  const value = `${shown(Math.abs(stress[mode.index]))} ${unit} ${mode.words}, ${c.member ?? CHECK_WORDS[check].toLowerCase()}`;
  const heading = `${value}${at}`.length <= 60 ? `${value}${at}` : value;
  const lines = [
    `${heading === value && at ? `${at.trim()[0].toUpperCase()}${at.trim().slice(1)}, in` : "In"} its ${c.ply_angle !== null ? `${shown(c.ply_angle, 3)}° ` : ""}ply, the stress nearest its strength${criterion ? ` by ${criterion}` : ""}, at limit load in ${caseWords(low!.case)}.`,
    `The ply's three stresses: ${shown(stress[0])} along the fibres, ${shown(stress[1])} across them and ${shown(stress[2])} in-plane shear, in ${unit}; negative is compression.`,
    `${strength ? `Its strength for ${mode.words}: ${shown(strength.value)} ${unit}${strength.basis ? `, ${strength.basis}` : ""}. ` : ""}Strength ratio R ${shown(c.strength_ratio)} at limit load; margin ${marginText(c.margin_ultimate)} at ultimate load.`,
    ...(part === "cap" && !/\bcap\b/.test(c.member ?? "") ? [`The spar caps are checked with the skins: this ply is in the ${c.member}.`] : []),
    `By the hand calculation of the ${report.cases.length} case${report.cases.length === 1 ? "" : "s"} run${basis ? `, on ${basis}` : ""}.`,
  ];
  // a stress of another direction, sign or ply is not kept apart: it is said so, with that ply's own, and never answered with this one
  // (ADR-0128 amendment 3)
  if (asked && !(inPlies(asked, null, c.ply_angle) && isMode(asked, c.mode!))) {
    const index = asked.component === "fibre" ? 0 : asked.component === "transverse" ? 1 : asked.component === "shear" ? 2 : null, plies = pliesWords(asked);
    const own = index !== null && !plies ? [`In the ply nearest its strength it is ${shown(stress[index])} ${unit}${index === 2 ? "" : "; negative is compression"}.`] : [];
    return said("none", `The largest ${stressWords(asked)}${plies ? ` in ${plies}` : ""} is not kept`, [
      "The hand calculation keeps the stresses of the ply nearest its strength, not the largest of each stress in each ply.", ...own, `That ply: ${heading}.`, ...lines], { topic: "stress" });
  }
  const whose = part === "spar" ? "the spar webs' ply" : part === "skin" || part === "cap" ? "the skin's ply" : "the ply";
  return pointed(said("result", heading, lines,
    { topic: "stress", check, mode: c.mode, value: Math.abs(stress[mode.index]), margin: c.margin_ultimate }), report, check, low!, `Found ${whose} nearest its strength`, wing);
}

/** The lowest strength check of the plies (the skin with its spar caps, and the spar webs) over every case: the check a failure
 * criterion gives; null when nothing loads the plies. */
function lowestPlies(report: WingReport): { check: WingCheckName; low: { margin: number; case: WingCase } } | null {
  const found = (["skin plies", "spar plies"] as WingCheckName[]).map((check) => ({ check, low: lowestOf(report, check) }));
  return found.reduce<{ check: WingCheckName; low: { margin: number; case: WingCase } } | null>((a, b) => (b.low && (!a || b.low.margin < a.low.margin) ? { check: b.check, low: b.low } : a), null);
}

/** Where a check governs, in a few words: the member, the place along the span, the ply and its mode. */
function placeWords(c: WingCheck, report: WingReport): string {
  const at = c.station === null ? null : c.station === 0 ? "at the root" : `${shown(c.station, 3)} ${unitText(report.units.length)} from the root`;
  return [c.member, at, c.ply_angle !== null ? `${shown(c.ply_angle, 3)}° ply` : null, c.mode].filter(Boolean).join(", ");
}

/** "Which failure criterion governs, and what is its value there?" (ADR-0128 amendment): the criterion the wing's plies are checked by,
 * from its description, and its strength ratio where the plies come nearest their strength, with the margin at ultimate load. A
 * criterion named that is not the wing's is said so first, with where it is chosen. Every number is the report's. */
function criterionAnswer(named: string | null, report: WingReport, wing: WingDescription | null): WingSaid {
  const key = factorsOf(wing)?.criterion ?? null, words = key ? CRITERION_WORDS[key] ?? key : null;
  const found = lowestPlies(report);
  if (!found) return said("none", "Nothing loads the plies yet");
  const c = found.low.case.checks[found.check];
  const g = report.governing;
  const where = placeWords(c, report);
  const value = `strength ratio ${shown(c.strength_ratio)}, ${c.member ?? CHECK_WORDS[found.check].toLowerCase()}`;
  const other = named && key && named !== key;
  const heading = other ? `Not by ${CRITERION_WORDS[named]}: this wing is checked by ${words}` : `${capital(words ?? "The wing's criterion")}: ${value}`;
  const lines = [
    ...(other ? [`By ${words}: ${value}. Choose the failure criterion on the Loads step to check it by ${CRITERION_WORDS[named]}.`] : []),
    `${capital(where)}, at limit load in ${caseWords(found.low.case)}; margin ${marginText(c.margin_ultimate)} at ultimate load.`,
    ...(g && g.check !== found.check && g.check.endsWith("buckling") ? [`${CHECK_WORDS[g.check]} governs the wing, ${marginText(g.margin_ultimate)}: a buckling check, not a ply criterion.`] : []),
    basisLine(report),
  ];
  return pointed(said("result", heading, lines, { topic: "criterion", check: found.check, criterion: key, value: c.strength_ratio, margin: c.margin_ultimate }),
    report, found.check, found.low, "Found the plies nearest their strength", wing);
}

/** "What load does the wing fail at?" (ADR-0128 amendment): the factor on the limit load at which the governing check reaches its
 * strength (a ply) or buckles, its strength ratio as the report keeps it, in the case it governs, with the margin at ultimate load.
 * Never a verdict: the question is of a load. */
function failureLoadAnswer(report: WingReport, wing: WingDescription | null): WingSaid {
  const g = report.governing;
  const governing = g ? report.cases.find((c) => c.number === g.case && c.altitude === g.altitude) : undefined;
  const c = g && governing ? governing.checks[g.check] : undefined;
  if (!g || !governing || !c || c.strength_ratio === null || !Number.isFinite(c.strength_ratio)) {
    return said("none", "No check is loaded in the cases run", ["Nothing reaches its strength or buckles at any factor on these loads."]);
  }
  const buckles = g.check.endsWith("buckling");
  const heading = `${buckles ? "Buckles" : "First ply failure"} at ${shown(c.strength_ratio)} × limit load`;
  const factors = factorsOf(wing);
  const lines = [
    `${capital(placeWords(c, report))}, in ${caseWords(governing)}: ${buckles ? "the panel buckles" : "the ply reaches its strength"} at ${shown(c.strength_ratio)} times that case's limit load${factors ? `, against the ultimate load at ${shown(factors.ultimate)} times it` : ""}.`,
    `Margin ${marginText(c.margin_ultimate)} at ultimate load, the lowest of every check.`,
    basisLine(report),
  ];
  return pointed(said("result", heading, lines, { topic: "failure_load", check: g.check, value: c.strength_ratio, margin: c.margin_ultimate }),
    report, g.check, { case: governing }, `Found the check that ${buckles ? "buckles" : "fails"} first`, wing);
}

/** "Show me the working" (results plan, slice 6; ADR-0160): the working of the check named, else of the lowest margin of the part named
 * (the skin's checks, or the spar webs'), else of the whole wing's governing check, every value and result the report's. */
function workingAnswer(part: WingPart | null, check: WingCheckName | null, report: WingReport, wing: WingDescription | null): WingSaid {
  if (part === "rib") return said("none", "A rib's own stresses are not worked", ["The hand calculation takes the ribs as the ends of the bays the skins and webs buckle in; it does not work a rib's own load."]);
  const checks: readonly WingCheckName[] = check ? [check] : part === "spar" ? ["spar plies", "web buckling"] : part === "skin" || part === "cap" ? ["skin plies", "skin buckling"] : CHECK_NAMES;
  const found = checks.map((check) => ({ check, low: lowestOf(report, check) })).filter((x) => x.low);
  if (!found.length) return said("none", "Nothing loads those parts yet");
  const { check: worked, low } = found.reduce((a, b) => (b.low!.margin < a.low!.margin ? b : a));
  const factors = factorsOf(wing), working = factors ? wingWorking(report, worked, low!.case, factors) : null;
  if (!working) return said("none", "No working for this answer", ["It was worked before the engine kept a ply's stresses: work the wing again to see its working."], { topic: "working" });
  const answer = pointed(workingSaid(working, { data: { check: worked } }), report, worked, low!,
    check ? `Found the lowest ${CHECK_WORDS[worked].toLowerCase()} margin` : part ? `Found the ${part === "spar" ? "spar webs'" : "skin's"} lowest margin` : "Found the part with the lowest margin", wing);
  return { ...answer, steps: [...(answer.steps ?? []), "Wrote out its working from the report"] };
}

/** What the wing's own report says of what a question of why names, so the reason is read beside the numbers it is about: the check's
 * lowest margin, and what governs when that is another check (criterion 6: "why does the web buckle first?" of a wing whose skin governs). */
function whyFacts(topic: ResultTopic, report: WingReport): string[] {
  if (topic === "stress") {
    const found = stressAnswer(null, report, null);
    return found.kind === "result" ? [`Here: ${found.heading}.`] : [];
  }
  const checks:WingCheckName[] = topic === "skin" || topic === "web" || topic === "spar" || topic === "caps" ? [...PART_CHECKS[topic]]
    : (CHECK_NAMES as readonly string[]).includes(topic) ? [topic as WingCheckName] : [];
  const g = report.governing;
  const lines = checks.map((c) => checkLine(report, c));
  if (g && (topic === "which" || topic === "verdict" || checks.length)) {
    lines.push(checks.includes(g.check) ? `${CHECK_WORDS[g.check]} governs this wing.` : `${CHECK_WORDS[g.check]} governs this wing, not ${checks.map((c) => CHECK_WORDS[c].toLowerCase()).join(" or ")}: ${marginText(g.margin_ultimate)}.`);
  }
  return lines;
}

const LAYUP_TABLES: [WingPart, string][] = [["skin", "skin"], ["spar", "spar"], ["cap", "spar_caps"], ["rib", "rib"]];

/** The layups of the wing as its description holds them: each part's laminate and its zones along the span, a sandwich with its core. */
function layupAnswer(part: WingPart | null, wing: WingDescription | null): WingSaid {
  if (!wing) return said("none", "The wing is being read", ["Ask again once its answer is shown."]);
  const stack = (value: unknown) => (Array.isArray(value) ? `[${value.join("/")}]s` : "–");
  const lines: string[] = [];
  let heading = "";
  for (const [name, table] of LAYUP_TABLES) {
    if (part !== null && name !== part) continue;
    const t = wing[table];
    if (typeof t !== "object" || t === null || Array.isArray(t)) continue;
    const zones = Array.isArray(t.zones) ? (t.zones as unknown as { start: number; end: number; half_stack: number[] }[]) : [];
    const core = typeof t.core === "string" || typeof t.core_thickness === "number";
    const label = capital(RULE_PART_WORDS[name].replace(/^the /, ""));
    const own = `${stack(t.half_stack)}${core ? ", each face of a sandwich round its core" : ""}`;
    lines.push(`${label}: ${own}${zones.length ? ", outside its zones" : ""}.`);
    for (const z of zones) lines.push(`${label}, ${spanText(z.start, z.end)}: ${stack(z.half_stack)}.`);
    if (!heading) heading = `${label}: ${stack(t.half_stack)}${zones.length ? ` and ${zones.length} zone${zones.length === 1 ? "" : "s"}` : ""}`;
  }
  if (!lines.length) return part === "cap" ? said("none", "No spar caps on this wing yet", ["Add them on the Layup step."], {}, "wing-layup")
    : said("none", "No such part on this wing");
  if (part === null) heading = "The wing's layups";
  return said("result", heading, [...lines, "Each is the outer half from the outside in; the other half mirrors it."], { topic: "layup", part }, "wing-layup");
}

function rulesAnswer(ask: Extract<WingAsk, { route: "wing-rules" }>, report: WingReport): WingSaid {
  const limits = report.rule_limits;
  const judged = report.rules.filter((r) => ask.rules.includes(r.rule) && (ask.part === null || r.part === ask.part));
  const where = (r: WingRule) => `${capital(RULE_PART_WORDS[r.part].replace(/^the /, ""))}${r.span && (r.span[0] > 1e-9 || r.span[1] < 1 - 1e-9) ? `, ${spanText(r.span[0], r.span[1])}` : ""}${r.at !== null ? `, at ${shown(100 * r.at, 3)} % of the half span` : ""}`;
  const unmet = judged.filter((r) => !r.met), metRules = judged.filter((r) => r.met);
  const lines = judged.length > 4
    ? [...unmet.map((r) => `${where(r)}: ${r.words}`), ...(metRules.length ? [`Met: the other ${metRules.length} judgement${metRules.length === 1 ? "" : "s"}, listed on the Layup step.`] : [])]
    : judged.map((r) => `${where(r)}: ${r.words}`);
  if (ask.limit) {
    const rule = ask.rules[0];
    const limit = rule === "ten_percent" ? `At least ${shown(limits.min_percent)} % of the plies in each direction`
      : rule === "in_a_row" ? `At most ${limits.max_in_a_row} plies of one angle in a row`
      : rule === "drop_ratio" ? `A run-out ${shown(limits.drop_ratio)} times the thickness dropped`
      : rule === "drop_count" ? `At most ${limits.max_dropped} plies ending at one place` : null;
    if (limit) {
      const missed = judged.filter((r) => !r.met);
      return said("rule-limit", limit, [
        `This wing's limit, set in the Design rules box of the Layup step and checked ${rule.startsWith("drop") ? "at every change of layup along the span" : "on every layup"}.`,
        judged.length ? (missed.length ? `Not met: ${[...new Set(missed.map(where))].join("; ")}.` : "Every layup of this wing meets it.") : "No ply drop on this wing yet: its layups do not change along the span.",
      ], { rules: ask.rules, limit: true }, "wing-layup");
    }
  }
  if (!judged.length) {
    const part = ask.part ? RULE_PART_WORDS[ask.part] : "this wing";
    if (ask.part === "cap") return said("none", "No spar caps on this wing yet", ["Add them on the Layup step; the rules then judge their layup too."], {}, "wing-layup");
    return said("none", `Nothing to judge on ${part.replace(/^the /, "")}`,
      [ask.rules.every((r) => r.startsWith("drop")) ? "A ply drop is where a layup changes along the span; this wing's layups do not change." : "The rules judge the layups of the skin, the spar webs, the spar caps and the ribs."]);
  }
  const met = judged.every((r) => r.met);
  const parts = [...new Set(judged.map((r) => r.part))];
  const named = ask.rules.filter((r) => judged.some((j) => j.rule === r));
  let heading: string;
  if (parts.length === 1) {
    const part = parts[0], plural = PLURAL[part];
    const failed = named.filter((r) => judged.some((j) => j.rule === r && !j.met));
    heading = met ? `Yes: ${RULE_PART_WORDS[part]} ${plural ? "meet" : "meets"} ${ruleList(named, limits)}`
      : `No: ${RULE_PART_WORDS[part]} ${plural ? "miss" : "misses"} ${ruleList(failed, limits)}`;
  } else {
    const missing = parts.filter((p) => judged.some((j) => j.part === p && !j.met));
    heading = met ? `Yes: every part meets ${ruleList(named, limits)}` : `No: ${missing.length} of ${parts.length} parts miss a rule`;
  }
  if (heading.length > 60) heading = met ? "Yes: every rule asked is met" : "No: not every rule asked is met";
  return said("rules", heading, [...lines, "A rule not met is a warning: no margin changes with it."], { rules: named, part: ask.part, met }, "wing-layup");
}

/** Rules as a heading names them: "the 10 % rule", "balance and symmetry". */
function ruleList(rules: WingRuleName[], limits: WingReport["rule_limits"]): string {
  const name = (r: WingRuleName) => (r === "ten_percent" ? `the ${ruleTitle(r, limits)}` : r === "balance" ? "balance" : r === "symmetry" ? "symmetry" : `the rule on ${ruleTitle(r, limits).toLowerCase()}`);
  const names = rules.map(name);
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}` : names[0] ?? "the rules";
}

function spanText(start: number, end: number): string {
  const at = (f: number) => (f < 1e-9 ? "the root" : f > 1 - 1e-9 ? "the tip" : `${shown(100 * f, 3)} %`);
  return `from ${at(start)} to ${at(end)}`;
}

function strengthsAnswer(ask: Extract<WingAsk, { route: "wing-strengths" }>, report: WingReport): WingSaid {
  const m = report.material;
  if (!m) return said("none", "No strengths to show yet");
  const basis = m.strength_basis === "B-basis" ? "B-basis strengths" : m.strength_basis === "mean" ? "Test-mean strengths" : "The strengths typed in";
  const lines = m.strengths.map((s) => `${STRENGTH_LABELS[s.role] ?? s.role} ${shown(s.value)} ${unitText(report.units.stress)}${s.basis ? `, ${s.basis}` : ""}${s.page ? `, p. ${s.page}` : ""}`);
  if (ask.part) lines.unshift(`Every part uses the same ply material, so ${RULE_PART_WORDS[ask.part]} use these.`);
  if (m.estimates.length) lines.push(`${m.estimates.map((r) => (STRENGTH_LABELS[r] ?? r).toLowerCase()).join(" and ")}: B-estimates, since the report recommends no B-basis value for them.`.replace(/^./, (c) => c.toUpperCase()));
  if (m.strength_basis === "mean") lines.push("Test means are not design values: half of all production is weaker. Choose B-basis on the Material step for design.");
  if (m.source) lines.push(`From: ${m.source}${m.dataset ? ` (${m.dataset})` : ""}.`);
  return said("strengths", `${basis} of ${m.name}`, lines, { basis: m.strength_basis }, "wing-material");
}

/** The page's own answer to a message, from the engine's report: nothing here asks the API. A change is shown as read, before the API
 * previews it; a question of why answers with the reference pages the component fetches (`kind` "reference"). */
export function wingAnswer(ask: WingAsk, report: WingReport | null, wing: WingDescription | null = null, before: readonly string[] = []): WingSaid {
  const answer = answerOrOther(ask, report, wing);
  return ask.route === "wing-rules" || ask.route === "wing-strengths" ? answer : judgedAt(answer, ask.text ?? "", wing, before, report && wingChecked(report, null, wing));
}

/** Words of a judgment, or a margin as `marginText` prints it: a sign and a number, which is no ply's angle and no value with a unit. */
const OF_A_JUDGMENT = /\bmargins?\b|^(?:Yes|No)\b|(?:^|[\s(])[+−-]\d[\d.,]*(?![\d.,]*\s*(?:[°/\]%]|pl(?:y|ies)\b|deg|mm\b|m\b|in\b|ft\b|[kM]?N\b|lb|[kMG]?Pa\b|[km]si\b))/i;
/** The one place every Yes, No and margin of a wing leaves by (ADR-0099 amendment 22): it says the factor of safety and the load it was
 * judged at, whatever words asked for it. A factor or a load named in an earlier message (`before`, the engineer's own, oldest first) that
 * is not that one is said to be left out, since the wing was not judged at it. `checked` is the line of what the wing's run checked of the
 * ways it can fail, under every such answer (amendment 23). An answer that judges nothing is left as it is. */
function judgedAt(answer: WingSaid, asked: string, wing: WingDescription | null, before: readonly string[], checked: string | null, ultimate = factorsOf(wing)?.ultimate ?? null): WingSaid {
  const own = ownLoads(wing);
  if (!["result", "working", "part", "reference"].includes(answer.kind)) return answer;
  if (typeof answer.data.margin !== "number" && !answer.working && ![answer.heading, ...answer.lines].some((line) => OF_A_JUDGMENT.test(line))) return answer;
  const basis = JUDGED_AT(ultimate);
  if (answer.lines.includes(basis)) return answer;
  // "Yes: passes the 34 cases run" is a Yes at the wing's own factor; one compared at a level the question names has it in its words
  const at = ultimate === null ? ", at ultimate load" : `, at a factor of ${shown(ultimate)}`, yes = /^(?:Yes|No|Passes)\b/.test(answer.heading) && !/ at /.test(answer.heading);
  const heading = yes && (answer.heading + at).length <= 60 ? answer.heading + at : answer.heading;
  const same = (a: number) => ultimate !== null && Math.abs(a - ultimate) <= 0.005 * ultimate;
  // the wing's own factor, or its ultimate load, is the level it was judged at; a load stated as a figure that is not the wing's own is told
  // back beside what the wing was worked at, since the page does not know what of the wing it is
  const others = statedLevels(asked, before, own.same).flatMap((s) => {
    if (s.load || (s.earlier && s.level?.quantities.length && own.same(s.level.quantities) !== true)) return [`${saidBefore(s)} ${own.words}`];
    const level = s.level, taken = level !== null && level.unread === null && (level.words === null
      || (level.of === "ultimate" && level.times === 1) || (level.of === null && level.safety !== null && level.times === level.safety && same(level.safety)));
    return taken ? [] : [notJudgedAt(level ? { ...s, level: { ...level, quantities: [] } } : s)];
  });
  return { ...answer, heading, data: { ...answer.data, judged_at: ultimate, ...(checked ? { checked } : {}) }, lines: [...others, ...answer.lines, basis, ...(checked ? [checked] : [])] };
}

/** The loads a wing was worked at that a message may state: its gross weight and its limit load factors, and the words of them. */
function ownLoads(wing: WingDescription | null): { same: OwnLoads; words: string } {
  const at = (path: string): number | null => { const v = wing && valueAt(wing, path); return typeof v === "number" ? v : null; };
  const weight = at("envelope.gross_weight"), up = at("envelope.positive_load_factor"), down = at("envelope.negative_load_factor"), unit = wing ? UNIT_LABELS[unitsOf(wing)].force : "N";
  const force = weight === null ? null : weight * (unitOf(unit)?.[2] ?? 1), g = 9.80665;
  const close = (a: number, b: number) => Math.abs(a - b) <= 0.005 * Math.max(Math.abs(a), Math.abs(b));
  const stated = [...(weight === null ? [] : [`a gross weight of ${shown(weight)} ${unit}`]), ...(up === null ? [] : [`a limit load factor of ${shown(up)}`])];
  return { same: (loads) => loads.every((q) => (q.dimension === "acceleration" ? [up, down].some((n) => n !== null && close(Math.abs(n) * g, q.base))
    : force !== null && ((q.dimension === "force" && close(force, q.base)) || (q.dimension === "mass" && close(force, q.base * g))))),
    words: stated.length ? `This wing was worked at ${stated.join(" and ")}, and at no other load.` : "This wing was worked at the loads of its own steps." };
}
const JUDGED_AT = (ultimate: number | null): string => (ultimate === null ? "Every margin here is at ultimate load."
  : `Every margin here is at the factor of safety of ${shown(ultimate)} this wing was worked at: ${shown(ultimate)} × limit load.`);

/** Said of an answer read from a wing the steps no longer state, refused or still being worked (ADR-0128 amendment 5): the wing it was worked
 * from is the one it is said of, and the line says so. */
export function beforeTheChange(answer: WingSaid): WingSaid {
  if (!answer.solvedFor && !["other-case", "part"].includes(answer.kind)) return answer;
  return { ...answer, lines: [WING_STEPS_NOT_WORKED, ...answer.lines.filter((line) => !line.startsWith("To find out"))] };
}
export const WING_STEPS_NOT_WORKED = "The steps have changed since, and the wing they state now is not worked: this is for the wing before that change.";

/** A heading that says whether the wing or a part of it holds. */
const SAYS_SO = /^(?:Yes|No|Passes|Fails)\b|\bit (?:holds|fails) at\b/i;
/** A question of whether the wing holds with a word in it the page did not understand ("in a storm", "when it is loaded at 45 degrees") gets no
 * yes and no no (ADR-0099 amendment 20): the margins as they were worked, and that the question may mean another case. */
function whollyRead(answer: WingSaid, ask: WingAsk, wing: WingDescription | null): WingSaid {
  const judged = ask.route === "wing-result" && ask.verdict !== undefined, text = ask.text ?? "", ofLoads = ask.route === "wing-rules" && !/\brules?\b/i.test(text) && /\b(?:load|gust|fl(?:y|ight)|pull|push|h(?:e|o)ld|fail|br(?:ea|o)k|buckl|surviv|carr|lift|peel|crack|safe)\w*/i.test(text);
  if (answer.data.topic === "way") return answer; // it says no yes and no no already
  if (!ask.text || answer.kind !== "result" && !ofLoads || !(SAYS_SO.test(answer.heading) || (judged && typeof answer.data.margin === "number" && !/^Not /.test(answer.heading)))) return answer;
  const margin = typeof answer.data.margin === "number" ? answer.data.margin : null, topic = ask.route === "wing-result" ? ask.topic : "";
  const level = ask.route === "wing-result" && ask.verdict && namesLevel(ask.verdict.level), fails = /\bit fails at\b/i.test(answer.heading) || (!level && margin !== null && margin < 0);
  return unreadSaid(answer, leftOfWing(ask.route === "wing-result" ? partRead(ask) : ask.text, { of: ask.route === "wing-result" && ask.among ? "wing" : partAsked(topic), holds: !fails && !(ask.route === "wing-result" && ask.among?.order), member: answer.mark?.member ?? null, caps: wing !== null && hasSparCaps(wing) }), ask.text);
}
/** The question as the gate reads it: the spar caps, where they are the part asked of, are judged as the wing is, and "the strength of the
 * skin" is the skin, since its strength is then the check that answers. */
function partRead(ask: Extract<WingAsk, { route: "wing-result" }>): string {
  const text = ask.text ?? "";
  if (ask.among) return partsAsWing(text);
  return ask.topic === "caps" ? capsAsWing(text) : ask.topic.endsWith("plies") ? text.replace(/\b(?:the\s+)?strength\s+of\s+|\s+strength\b/gi, "") : text;
}
const partAsked = (topic: string) => /^skin/.test(topic) ? "skin" as const : /^(?:web|spar)/.test(topic) ? "web" as const : "wing" as const;
/** The answer without its yes or no where words of the question were `left` unread. */
function unreadSaid(answer: WingSaid, left: string[], text: string): WingSaid {
  const level = askedLevel(text);
  return !left.length ? answer : { ...answer, heading: "The question may mean another case", data: { ...answer.data, left },
    lines: [level.change ? askForNumber(level)! : `This page does not know what ${listed(left.map((words) => `“${words}”`))} would mean for this wing, so it gives no yes and no no.`, ...answer.lines] };
}

/** A stress, a working or a criterion's value is of the one wall that governs: where the question names the other, the first line says so. */
function ofTheWallNamed(answer: WingSaid, ask: WingAsk): WingSaid {
  if (ask.route !== "wing-result" || !["stress", "working", "criterion"].includes(ask.topic) || !answer.mark?.member || !ask.text) return answer;
  const part = partsAsked(ask.text)[0], sides = part ? sidesAsked(ask.text, part) : [], member = answer.mark.member;
  return part && onSides(member, sides) === false ? { ...answer, lines: [`This is the ${member}'s, the lowest there is: the ${sideName(sides, part)}'s own is not given.`, ...answer.lines] } : answer;
}

/** The answer with the wing it was read from, or what is said of a question of another wing. */
function answerOrOther(ask: WingAsk, report: WingReport | null, wing: WingDescription | null): WingSaid {
  const elsewhere = report ? wingElsewhere(ask, wing) : null; // a question of another wing is not answered from this one
  if (elsewhere) return elsewhere;
  const answer = ofTheWallNamed(whollyRead(answerOf(ask, report, wing), ask, wing), ask), read = ["wing-result", "wing-rules", "wing-strengths"].includes(ask.route) || (ask.route === "wing-reference" && answer.lines.length > 0);
  const solvedFor = wing && report && read && answer.kind !== "none" ? wingSolvedFor(wing) : null;
  return solvedFor ? { ...answer, solvedFor } : answer;
}

function answerOf(ask: WingAsk, report: WingReport | null, wing: WingDescription | null): WingSaid {
  switch (ask.route) {
    case "wing-change":
      if (!ask.change) return said(ask.asks ? "ask" : "refused", ask.asks ? "One question" : "Not a change the chat makes", [ask.problem ?? ""]);
      return said("preview", "Preview of a change", [changeLine(ask.change, ask.whole)], { change: ask.change });
    case "wing-command":
      return ask.command === "step"
        ? said("said", "Download STEP is in Shape for CAD", ["It builds the wing's surfaces, every part named and cut where its layup changes."], { command: "step" }, "wing-shape")
        : said("said", "The finite element check is under the results", ["Start it there: it checks the wing as it stands, in the background."], { command: "check" });
    case "wing-reference":
      return said("reference", "Answered from our reference pages", report && ask.topic ? whyFacts(ask.topic, report) : [], { topic: ask.topic });
    case "wing-plan":
      return said("plan", "A plan to approve", ["Nothing changes until you approve it."]);
    case "wing-search": // the page asks the API, which searches within its bounds (ADR-0209); these are its first words
      return report ? said("search", "Searching for better designs…", []) : said("search", NO_WING_RESULT.heading, [NO_WING_RESULT.line]);
    case "wing-suggest": // the page asks the API, which works each change on a copy (ADR-0165); these are its first words
      return report ? said("suggestion", "Finding one change to try…", []) : said("suggestion", NO_WING_RESULT.heading, [NO_WING_RESULT.line]);
    case "wing-unread":
      return said("redirect", "Not a question I can read yet", ["Ask “which part fails first?”, “does the skin meet the 10% rule?” or “add 2 0° plies to the spar caps from the root to 40% span”."]);
    default:
      if (!report) return said("none", "The wing is being worked", ["Ask again once its answer is shown."]);
      if (ask.route === "wing-result") return ask.topic === "layup" ? layupAnswer(ask.part ?? null, wing) : resultAnswer(ask, report, wing);
      if (ask.route === "wing-rules") return rulesAnswer(ask, report);
      return strengthsAnswer(ask, report);
  }
}

/** A part picked on the 3D wing that the chat is about until it is cleared (results plan, slice 5; ADR-0159): the part's key, its words as
 * the model gives them (`partWords` in `lib/wing-model.ts`), where it is, and what a question of the results that names no part takes as
 * its part ("skin" for a skin, "spar" for a web, "rib" for a rib; null for the skin outside the box). */
export type WingSubject = { key: string; title: string; lines: string[]; mark: WingMark | null; part: WingPart | null };

/** The chat's answer about the part picked: its title and its own values, as the model's words give them, and where it is. `check` is the
 * finite element check of this same wing, where the page holds one, so the line of what was checked is the chat's and the stage's. */
export function subjectAnswer(subject: WingSubject, wing: WingDescription | null = null, before: readonly string[] = [], report: WingReport | null = null, check: WingFeReport | null = null): WingSaid {
  return judgedAt({ ...said("part", subject.title, subject.lines, { part: subject.key }), ...(subject.mark ? { mark: subject.mark } : {}) }, "", wing, before, report && wingChecked(report, check, wing));
}

/** A question of the stresses that names no part takes the part picked on the model: "what is the highest stress?" with the front web picked
 * asks for the spar webs'. Every other reading stays as it was: a question that names a part, or asks of the whole wing, is about that. */
export function withSubject(ask: WingAsk, subject: WingSubject | null): WingAsk {
  if (!subject || ask.route !== "wing-result" || (ask.topic !== "stress" && ask.topic !== "working") || ask.part) return ask;
  return { ...ask, part: subject.part };
}

/** A change as the page read it, before the engine words it: what the engineer checks the reading by. */
export function changeLine(change: PlyChange, whole: boolean): string {
  const count = { 2: "Two", 4: "Four", 6: "Six", 8: "Eight", 10: "Ten", 12: "Twelve" }[change.count] ?? String(change.count);
  const angle = `${change.angle > 0 && change.angle !== 90 ? "+" : ""}${change.angle}°`.replace("-", "−");
  const verb = change.action === "add_plies" ? "added to" : "taken from";
  const tip = change.end > 1 - 1e-9, root = change.start < 1e-9;
  const span = whole ? "along the whole span (say a stretch to change only part of it)" : root && tip ? "along the whole span"
    : tip ? `from ${shown(100 * change.start, 3)} % of the half span to the tip` : `${spanText(change.start, change.end)} of the half span`;
  return `${count} ${angle} plies ${verb} ${PART_WORDS[change.part]} ${span}${change.placement === "middle" ? ", at the middle" : ""}.`;
}

/** Whether the wing has spar caps, so the page offers a change to them only then. */
export function hasSparCaps(wing: WingDescription): boolean {
  return typeof wing.spar_caps === "object" && wing.spar_caps !== null && !Array.isArray(wing.spar_caps);
}

/** A row of the preview's table: a quantity as it is and as changed, in the report's units. */
export type PreviewRow = { label: string; before: string; after: string; better: boolean | null };

export type WingSummary = {
  passes: boolean; governing: { case: number; label: string; check: WingCheckName; margin_ultimate: number | null } | null;
  lowest: Partial<Record<WingCheckName, number>>; mass: number; tip_deflection: number; first_bending_frequency: number;
  /** the basis of the strengths the margins use (ADR-0126) */
  strength_basis?: WingStrengthBasis | null;
};

/** The API's preview of a change (ADR-0128), as the page reads it. */
export type WingChangePreview = {
  run_id: string | null; engine_version: string; change: PlyChange; words: string; wing: WingDescription;
  before: WingSummary; after: WingSummary; units: Record<string, string>; rules: WingRule[];
};

/** The preview's table: the lowest margin, each check's lowest margin, the mass, the largest tip deflection and the first bending
 * frequency, before and after, each as the engine gave it; `better` says which way it moved for the wing (null: unchanged or no way). */
export function previewRows(p: WingChangePreview): PreviewRow[] {
  const u = p.units;
  const margin = (s: WingSummary) => s.governing?.margin_ultimate ?? null;
  const rows: PreviewRow[] = [{ label: "Lowest margin", before: marginText(margin(p.before)), after: marginText(margin(p.after)), better: moved(margin(p.before), margin(p.after), 1) }];
  for (const check of CHECK_NAMES) {
    const a = p.before.lowest[check] ?? null, b = p.after.lowest[check] ?? null;
    if (a === null && b === null) continue;
    rows.push({ label: CHECK_WORDS[check], before: marginText(a), after: marginText(b), better: moved(a, b, 1) });
  }
  rows.push({ label: `Mass, one side (${unitText(u.mass)})`, before: shown(p.before.mass), after: shown(p.after.mass), better: moved(p.before.mass, p.after.mass, -1) });
  rows.push({ label: `Largest tip deflection (${unitText(u.deflection)})`, before: shown(p.before.tip_deflection), after: shown(p.after.tip_deflection), better: moved(p.before.tip_deflection, p.after.tip_deflection, -1) });
  rows.push({ label: `First bending frequency (${unitText(u.frequency)})`, before: shown(p.before.first_bending_frequency), after: shown(p.after.first_bending_frequency), better: null });
  return rows;
}

function moved(before: number | null, after: number | null, good: 1 | -1): boolean | null {
  if (before === null || after === null || Math.abs(after - before) <= 1e-12 * Math.max(1, Math.abs(before))) return null;
  return (after - before) * good > 0;
}

/** What the preview's margins rest on, as the verdict says it: "Margins at ultimate load, on B-basis strengths.", and what they checked. */
export function previewBasis(p: WingChangePreview): string {
  const basis = p.after.strength_basis ? strengthWords({ strength_basis: p.after.strength_basis } as Parameters<typeof strengthWords>[0]) : "";
  return `Margins at ultimate load${basis ? `, on ${basis}` : ""}. ${changeChecked(p.after.lowest, p.wing)}`;
}

/** The rules of the part changed that the change leaves unmet, in the page's sentence each. */
export function previewWarnings(p: WingChangePreview): string[] {
  return p.rules.filter((r) => !r.met).map((r) => `${capital(RULE_PART_WORDS[r.part].replace(/^the /, ""))}${r.at !== null ? ` at ${shown(100 * r.at, 3)} %` : r.span && (r.span[0] > 1e-9 || r.span[1] < 1 - 1e-9) ? `, ${spanText(r.span[0], r.span[1])}` : ""}: ${r.words}`);
}

/** What the wing's conversation opens with, before anything is said, and the questions it offers. */
export const WING_BEGIN = "Every answer is read from the hand calculation of this wing, and a change you ask for is shown before it is made.";
export const WING_ASKS = ["Which part fails first?", "How far does the tip bend?", "What should I change?"];
