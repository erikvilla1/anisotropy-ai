/** What the sentences of a repair's talk do to the load, one after the other (ADR-0136 amendment 17): "suppose the load is 200 N/mm", then "add
 * 50 N/mm", then "double it". A load in figures takes the place of the one before it, a change is put on it and a multiple multiplies it. Where
 * the words may as well count from another load, a change said twice, one supposed in the place of the last or one put right, the page asks. Pure:
 * it reads words, and `lib/repair-level.ts` works the loads. */
import { LOAD_FIGURE } from "./load-multiple";

/** What a sentence does to the load: names one, changes it by an amount, or multiplies it. */
export type StepKind = "set" | "change" | "times";
export type SaidStep = { kind: StepKind; words: string; /** The amount or the multiple, with its sign, so that one said twice is known. */ size: number };

/** Words that say a step goes on from the one before it: "another 80 N/mm", "then double it", "double that". */
const GOES_ON = /\b(?:another|again|further|then|next|also|too|as\s+well|on\s+top|additional(?:ly)?|extra|besides|once\s+more|still\s+more|in\s+addition|after\s+(?:that|this)|from\s+there|(?:doubl\w+|tripl\w+|quadrupl\w+|halv\w+|twice|half|times|multipl\w+)\s+(?:of\s+)?(?:that|this|it))\b/i;
/** Words that put an amount to what is there, whatever stood before them. */
const ADDS = /\b(?:add(?:s|ed|ing)?|put(?:s|ting)?|pil(?:e|es|ed|ing)|plus)\b/i;
/** A step that is only tried: it may stand in the place of the one before it. */
const SUPPOSED = /\b(?:if|suppos\w+|say|assum\w+|imagin\w+|(?:what|how)\s+about|would|could|might|maybe|perhaps)\b|\?\s*$/i;
/** A requirement states no load the repair is at, so a change behind it may be of the load stated. */
const REQUIRED = /\b(?:must|ha(?:s|ve)\s+to|needs?|should|shall|require\w*|at\s+least|minimum)\b/i;
/** One put right, taken back or meant in another way: the step before it no longer stands as it was said. */
const PUT_RIGHT = /\b(?:instead|rather|i\s+mean|i\s+meant|meant|sorry|correction|actually|wrong|mistake|not|n't|only|just)\b|^\W*(?:no|nope|oops|wait)\b/i;
/** An amount that is said to be all of it, "50 N/mm more in all". */
const IN_ALL = /\b(?:in\s+(?:all|total)|altogether|overall|total(?:ly|s|ling)?|all\s+told|both\s+together|combined|so\s+far|by\s+now)\b/i;
/** The whole sentences that take back what was said of the load: "forget that", "undo the last change", "back to the stated load". One that says
 * "before" or "drop" of anything else, "keep the steps as before", takes nothing back. */
const LEAD_OFF = String.raw`^\W*(?:(?:no|ok(?:ay)?|sorry|actually|and|now|then|so|please|well|just|let['’]?s|let\s+us|we|i|you|can|could|never\s*mind)\W+)*`, SHUT_OFF = String.raw`(?:[\s,;.!]+(?:please|again|then|now|for\s+now|instead|thanks?|thank\s+you|altogether))*\W*$`;
const TAKES_BACK = [
  new RegExp(String.raw`${LEAD_OFF}(?:never\s*mind|(?:forget|ignore|disregard|scrap|drop)\s+(?:(?:my|the|that|this)\s+)?(?:(?:last|previous|earlier)\s+)?(?:message|sentence|idea|thought|remark|request)|(?:forget|ignore|disregard)\s+what\s+(?:i|we)\s+(?:just\s+)?said)${SHUT_OFF}`, "i"),
  new RegExp(String.raw`${LEAD_OFF}(?:forget|ignore|never\s*mind|disregard|scrap|drop)(?:\s+about)?(?:\s+(?:it|this|that|all\s+(?:of\s+)?that|(?:(?:the|that|this|my)\s+)?(?:(?:last|load|extra|added|earlier|previous)\s+)*(?:change|increase|decrease|rise|addition|doubling)))${SHUT_OFF}`, "i"),
  new RegExp(String.raw`${LEAD_OFF}(?:(?:go|going|come|put\s+(?:it|the\s+load)|take\s+(?:it|the\s+load)|set\s+(?:it|the\s+load)|it\s+(?:is|goes)|the\s+load\s+(?:is|goes))\s+)?(?:back|return|revert|reset)(?:\s+(?:it|the\s+load))?\s+to\s+(?:the\s+)?(?:(?:stated|original|first|old|initial|solved)(?:\s+(?:load|one|value|pull))?|load\s+(?:stated|solved|we\s+had))${SHUT_OFF}`, "i"),
];
/** One that may drop the subject and not the load, "never mind", "drop it", or go back to the first load said and not the one stated. */
export const mayTakeBack = (words: string): boolean => !/\b(?:load|value|pull|change|increase|decrease|rise|addition|doubling|stated|solved)\b/i.test(words) && /\b(?:never\s*mind|drop|scrap|first|original|initial|old)\b/i.test(words);
export const takesBack = (words: string): boolean => TAKES_BACK.some((form) => form.test(words));
/** A step measured from a load said or stated before, "100 N/mm less than before", "half the stated load", or that explains the one just said,
 * "that is 50 N/mm more", "so 25 % less": it may compare that load, and is then no step on it. */
export const compares = (words: string): boolean => ofWhole(words) || /^\W*(?:in\s+other\s+words|meaning|which\s+means|namely|i\.?e\.?)\b/i.test(words) || /^\W*(?:which|so)\b(?!\s+(?:then\s+|now\s+|please\s+)?(?:add|raise|increase|lower|reduce|take|put|double|halve|triple|make|drop|cut|multiply|bring)\b)/i.test(words)
  || /^\W*(?:it|the\s+load)\s+(?:was|used\s+to\s+be|had\s+been)\b/i.test(words) || /\b(?:than|of|to|on|onto|from|off|the)\s+(?:(?:the|it|was|what|we|had|load|value)\s+)*(?:before|stated|original(?:ly)?|earlier|previous(?:ly)?|initial(?:ly)?|first|old|usual|solved|last)\b|\b(?:the\s+)?(?:stated|original|earlier|previous|initial|first|old|usual|solved|last)\s+(?:load|one|value|pull)\b/i.test(words);

/** A step told to the page, "add 50 N/mm", "then double it", and not one that tells what happened, "it dropped by 100 N/mm". */
export const commands = (words: string): boolean => !/\b(?:was|were|has|have|had|been)\b/i.test(words) && /^\W*(?:(?:and|now|then|so|ok(?:ay)?|please|let['’]?s|let\s+us|next|also|suppose|say|just)\W+)*(?:add|raise|increase|lower|reduce|decrease|take|put|double|triple|quadruple|halve|make|drop|cut|multiply|scale|bring|another|plus|minus|twice|half|times|\d)/i.test(words);

/** A load by itself, with no word that says it is the load: "30 N/mm", "make it 30 N/mm", which behind a change may be another amount of it. */
const ALONE = new RegExp(String.raw`^\W*(?:(?:yes|yeah|yep|right|no|nope|oops|wait|sorry|ok(?:ay)?|and|but|so|then|now|actually|say|maybe|perhaps|rather|well|just|only|about|around|roughly|like|make|use|try|take|i\s+mean(?:t)?|(?:make|say|call|use|try)\s+(?:it|that|this)|it(?:['’]s|\s+(?:is|was|should\s+be))|that(?:['’]s|\s+(?:is|was))|not\s+${LOAD_FIGURE})\W+)*${LOAD_FIGURE}(?:\W+(?:instead|then|please|rather|now|it\s+is|not\s+${LOAD_FIGURE}|that\s+is|i\s+mean(?:t)?))*\W*$`, "i");
const NOUN = String.raw`(?:loads?|loading|pull|push|tension|force|it|that|this)`, OF_THE = String.raw`(?:(?:the|an?|its|our|my|new|applied|stated|design|limit|ultimate|proof|line|running|full|whole|total|actual|real|overall|same|constant|steady)\s+)*`;
const LEADS_IN = String.raw`^\W*(?:(?:no|nope|oops|wait|sorry|ok(?:ay)?|and|but|so|then|now|actually|well|please|instead|let['’]s|let|say|suppose|supposing|assume|assuming|imagine|consider|try|take|use|set|make|change|put|bring|raise|lower|reduce|increase|cut|drop|keep|leave|have|what\s+if|if|with|at|under|for|we|i|you|to|i\s+mean(?:t)?)\W+)*`;
const TAIL = String.raw`(?:\W+(?:now|then|instead|please|again|in\s+(?:tension|compression|all|total)|of\s+(?:load|pull|tension)|loads?|pull|push|on\s+it|altogether|overall|for\s+now|from\s+now\s+on|from\s+here|not\s+${LOAD_FIGURE}))*\W*$`;
/** The whole forms of a sentence that says what the load is: "the load is 300 N/mm", "raise it to 300 N/mm", "it must take 300 N/mm". Any other
 * sentence with a load in it may as well be of a part of it, "there is also a gust of 50 N/mm". */
const SAYS_THE_LOAD = [
  new RegExp(String.raw`${LEADS_IN}${OF_THE}${NOUN}\s*(?:(?:is|was|were|be|are|now|only|just|still|goes|went|rises|falls|drops|becomes?|comes?|gets?|has|have|gone|risen|up|down|back|should|must|will|would|to|at|of|as|about|around|roughly|exactly|pulled|pushed|${NOUN})\s+|[=:]\s*)+${LOAD_FIGURE}${TAIL}`, "i"),
  new RegExp(String.raw`${LEADS_IN}${OF_THE}(?:a\s+)?(?:load|pull|push)\s+of\s+${LOAD_FIGURE}${TAIL}`, "i"),
  new RegExp(String.raw`${LEADS_IN}(?:(?:the|our|this|a|bonded|stepped|whole)\s+)*(?:repair|panel|joint|skin|strip|it|we|i)?\s*(?:(?:must|has\s+to|have\s+to|needs?\s+to|should|shall|will|is\s+to)\s+)?(?:now\s+)?(?:carry|carries|take|takes|hold|holds|withstand|withstands|support|supports|survive|survives|bear|bears|see|sees|pull\s+(?:it\s+)?(?:at|to|with)|is\s+(?:pulled|loaded)\s+(?:at|to|with|by))\s+(?:(?:about|around|at\s+least|only|just)\s+)?${LOAD_FIGURE}${TAIL}`, "i"),
];
/** Whether a load in figures, behind something said of the load, takes its place. One by itself, "300 N/mm", does where only a load stood there;
 * behind a change it may be another amount of it, unless it is the load the change came to (`restated`). */
export const takesPlace = (words: string, changed: boolean, restated: boolean): boolean => SAYS_THE_LOAD.some((form) => form.test(words)) || ((!changed || restated) && ALONE.test(words) && !signedAmount(words));
/** "+50 N/mm", "pile on 80 N/mm": an amount put to the load, whatever stands before it. */
export const signedAmount = (words: string): boolean => /^\W*?[+](?=\s*\d)|^\W*(?:(?:and|then|now|please|we|i)\W+)*(?:pile|tack|stack|throw|heap|chuck|slap|add|plus)\b/i.test(words);

const alike = (a: number, b: number): boolean => Math.abs(a - b) <= 0.005 * Math.max(Math.abs(a), Math.abs(b));

/** Whether a change or a multiple is plainly put on the load the talk has come to, whose steps since its last load in figures are `before`; `set`
 * is the sentence of that load, or null where the talk goes by the load solved. */
export function goesOn(step: SaidStep, before: readonly SaidStep[], set: string | null): boolean {
  const { words } = step;
  if (PUT_RIGHT.test(words) || IN_ALL.test(words)) return false;
  if (REQUIRED.test(words) || (set !== null && REQUIRED.test(set) && !before.length)) return false;
  if (GOES_ON.test(words)) return true;
  if (SUPPOSED.test(words)) return false;
  const last = before.at(-1);
  if (!last) return true; // the first change of a load just stated
  if (before.some((one) => one.kind === step.kind && alike(one.size, step.size))) return false; // said again, or once more
  if (step.kind === "times") return false; // "the load is doubled" behind a change may be of the load stated
  if (last.kind === "times") return true; // "suppose the load is doubled", "add 50 N/mm"
  return step.size > 0 ? ADDS.test(words) || before.every((one) => one.size < 0) : before.every((one) => one.kind === "change" && one.size > 0);
}

/** Another thing a message may change, so that "increase it to 20" behind it is of that. */
const OTHER_THING = /\b(?:steps?|overlaps?|lengths?|thick\w*|pl(?:y|ies)|lay-?ups?|patch(?:es)?|adhesives?|glues?|bond\w*|widths?|mesh\w*|modul\w*|strengths?|stiffness|angles?|materials?|temperatures?|holes?|radius|diameters?|mm|MPa|GPa|ksi|psi|inch(?:es)?|degrees?)\b/i;
const LOAD_WORD = /\b(?:loads?|loading|pull|push|tension|compression)\b/i;
const VERB = String.raw`(?:rais|increas|lower|reduc|decreas|drop|cut|bump|boost|lift|step|push|pull|turn|crank|bring|tak|put|mak|go|scal|multipl|divid|doubl|tripl|trebl|quadrupl|halv)\w*`;
/** A change of the load in words no reader takes a number from: "raise it to 300", "a bit more", "increase the load", "double it twice". */
const CHANGED_SOMEHOW = new RegExp(String.raw`\b${VERB}\s+(?:up\s+|down\s+)?(?:it|that|this|the\s+(?:[a-z]+\s+)?(?:load|pull|push|tension))\b|\b(?:load|pull|push|tension|it)\s+(?:is\s+|gets?\s+|goes\s+|was\s+|then\s+)*(?:doubl|tripl|trebl|quadrupl|halv|rais|ris|increas|lower|reduc|decreas|drop|fall|grow|up\b|down\b)\w*|^\W*(?:(?:and|then|now|even|still|a|the|some|much|slightly|bit|little|lot|make|it|that|go|same)\W+)*(?:more|less|higher|lower|harder|again)\b`, "i");
const BARELY = new RegExp(String.raw`^\W*(?:(?:please|now|and|then|ok(?:ay)?|so|can|could|would|you|we|let['’]s)\W+)*${VERB}\s+(?:up\s+|down\s+)?(?:it|that|this|the\s+(?:[a-z]+\s+)?(?:load|pull|push|tension))(?:\s+(?:up|down|please|now|then|too))*\W*$`, "i");
/** An amount with no unit, "add 50", "another 50", "50 more", "+50". */
const BARE_AMOUNT = /^\W*(?:(?:please|now|and|then|ok(?:ay)?|so|with|make\s+it|a|say)\W+)*(?:(?:add|plus|up|down|minus|another|extra|less|more|take|raise|lower|increase|reduce|drop|cut|go(?:es)?|it|goes)\s+(?:(?:up|down|by|off|on|another|an|extra|about|around|the|load|it)\s+)*\d[\d.,]*|\+\s*\d[\d.,]*|\d[\d.,]*\s+(?:more|less|extra|on\s+top|higher|lower|off|up|down))(?:\s+(?:more|less|on\s+top|off|to\s+(?:it|that)|please|again|then|now))*\W*$/i;
const A_NUMBER = /(?<![\w./-])\d[\d.,]*(?:\s*%)?(?![\w/.-]*[a-z/°])/i;
/** Words that may say more of the load in a way nothing here reads: a number that is no size, one more thing, a cause of load.
 * Asked about, so a load said before is never judged with a part of what was said of it left out without a word. */
const MAY_SAY_MORE = /(?<![\w./-])[-+]?\d[\d.,]*(?:\s*%)?(?![\w/.-]*[a-z/°])|\b(?:more|less|again|extra|added|adds?|additional(?:ly)?|besides|also|too|as\s+well|on\s+top|plus|minus|twice|times|double\w*|triple\w*|half|halv\w*|percent|per\s+cent|quarter|third|gusts?|manoeuv\w*|maneuv\w*|weight|overload\w*|heavier|harder|higher|lower|bigger|smaller|undo|cancel|revert|up|down|instead)\b/i;
/** Words of number, of how many carry it and of what was said of it before: "another sixty", "each engine gives that", "two of them". */
const COUNTS = /\b(?:that|them|those|these|each|every|both|either|per|apiece|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen|(?:twen|thir|for|fif|six|seven|eigh|nine)ty|hundreds?|thousands?|dozens?|couple|pair|several|many|few|part|rest|give\s+or\s+take|or\s+so|max\w*|min(?:imum)?|peaks?|worst|average|mean|nominal|at\s+once|together|combined|shared?s?|split|spread|total|tolerance|uncertain\w*|wrong|chang(?:e|es|ed|ing)|factor(?:s|ed)?|knock-?\s?down|dynamic|static)\b/i;
const NO_MORE_LOAD = /\b(?:one\s+)?(?:more|less|another|one|other)\s+(?:details?|info\w*|words?|help|about|on|explanation|precise\w*|accurate\w*|questions?|things?)\b|\bonce\s+again\b|\bthanks?\b|\bthat(?:['’]s|\s+(?:is|was|looks?|sounds?|makes|helps?))\s+(?:(?:all|very|really|so|quite)\s+)?(?:a\s+lot|the\s+worst\s+case|high|right|good|great|fine|ok(?:ay)?|clear|helpful|useful|sense|correct|nice|perfect|it|for\s+now)\b|\b(?:for|about|after|before|like|of)\s+(?:that|those|these)\b/gi;
/** Whole sentences that leave the load as it is: "keep the load", "the load is steady", "nothing else changed", "everything else as before". */
const STANDS = /^\W*(?:(?:and|but|so|ok(?:ay)?|please|now|we|just)\W+)*(?:(?:keep|leave|hold)\s+(?:it|that|the\s+load)(?:\s+(?:there|constant|steady|fixed|as\s+(?:it\s+is|is|before)|the\s+same|like\s+that|at\s+that))?|(?:it|that|the\s+load)\s+(?:is|stays?|remains?)\s+(?:steady|static|constant|fixed|the\s+same|unchanged|applied\s+(?:slowly|once|along\s+the\s+(?:strip|fibres?)))|(?:at\s+|use\s+|keep\s+|with\s+)?(?:the\s+)?(?:same|that|this)\s+load|say\s+(?:that|it)\s+again|the\s+load\s+(?:is|was|were|has\s+been)\s+(?:measured|calculated|given|known)|the\s+load\s+(?:does\s+not|doesn['’]t)\s+change|i\s+changed\s+nothing\s+else|(?:nothing|no\s+thing)\s+else\s+(?:has\s+)?chang\w*|(?:keep\s+)?(?:everything|all|the\s+rest)(?:\s+else)?\s+(?:(?:is|stays?|remains?)\s+)?(?:as\s+(?:it\s+(?:is|was)|before|is)|the\s+same|unchanged|constant))\W*$/i;
/** A change by a bare number said with no load named before it, "add 50", "raise it to 300": the page could not read it, and it is asked about. */
export const bareChange = (words: string): boolean => /\d/.test(words) && !OTHER_THING.test(words) && (BARE_AMOUNT.test(words) || CHANGED_SOMEHOW.test(words) || /\d\s*times\s+(?:as|what|its)\b/i.test(words) || /^\W*(?:(?:and|now|then|ok|please)\W+)*(?:make|set|put|try|use|take|say)\s+(?:it\s+|the\s+load\s+)?(?:to\s+|at\s+)?\d[\d.,]*(?:\s+instead)?\W*$/i.test(words));
/** Words that say nothing: "ok", "great, thank you", "good morning". */
const SETTLED = /\b(?:ok(?:ay)?|yes|yeah|yep|no|thank\s+you|thanks?|great|good|fine|right|nice|cool|perfect|interesting|hello|hi|hey|dear|morning|afternoon|evening|please|sure|got\s+it|understood|i\s+see|alright|well|now|and|so|then|very|much|a\s+lot|be\s+brief)\b/gi;
/** What a sentence with no load, no change and no multiple that is read says of the load, behind something said of it: `no` nothing, `bare` that it
 * is changed, with the amount still to come ("raise the load"), `some` what may be a change and is not read, and `aside` any other words said right
 * behind the load, "allow for the wind": the answer names them as not counted, for no list of the words that matter is ever whole. `loadLast`: the load was what
 * the talk spoke of last. `asks`: the sentence asks for something, and says so of the load only in the words of a change. */
export function unreadStep(words: string, loadLast: boolean, asks: boolean): "no" | "bare" | "some" | "aside" {
  if (!/[a-z0-9]/i.test(words.replace(SETTLED, " ").replace(NO_MORE_LOAD, " "))) return "no";
  const load = LOAD_WORD.test(words), other = OTHER_THING.test(words);
  if (!load && other) return "no";
  if (CHANGED_SOMEHOW.test(words) && (load || loadLast)) return BARELY.test(words) ? "bare" : "some";
  if (loadLast && BARE_AMOUNT.test(words)) return "some";
  if (STANDS.test(words)) return "no";
  const rest = words.replace(NO_MORE_LOAD, " ");
  if (asks) return loadLast && A_NUMBER.test(words) ? "some" : "no"; // "230 perhaps?"
  if (!(load || loadLast)) return "no";
  return load || MAY_SAY_MORE.test(rest) || COUNTS.test(rest) ? "some" : "aside";
}
/** "That is half of it": the load said is a share of the whole, or the whole is a share of it. */
export const ofWhole = (words: string): boolean => /^\W*(?:(?:and|but|so|well|no|sorry)\W+)*(?:that|this|these|those)(?:['’]s|\s+(?:is|was|are|were|would\s+be))\b/i.test(words);
/** Whether a multiple is of another thing than the load, "make the overlap twice as long". */
export const ofOther = (words: string): boolean => OTHER_THING.test(words) && !LOAD_WORD.test(words);
/** A question of a size, "what is the bondline?", behind which "halve it" is of that size. */
export const ofSize = (words: string): boolean => /\b(?:bondline|overlaps?|lengths?|thick\w*|widths?|steps?|lay-?ups?|patch(?:es)?|holes?|radius|diameters?|modul\w*)\b/i.test(words) && !LOAD_WORD.test(words) && !/\b(?:elastic|yield\w*|hold|carry|fail\w*|break|shear|peel|stress\w*)\b/i.test(words);
/** Whether "it" and "that" behind a sentence may be another thing than the load, "how deep is the cut?", "the taper is 1:30": whatever it is about
 * is neither the load, nor what the load does to the repair. */
export const turnsAway = (words: string): boolean | null => LOAD_WORD.test(words) ? false : /^\W*(?:(?:and|so|but|ok(?:ay)?|then|now)\W+)*(?:(?:what|how|which|where|why|who|tell|show|list|explain)\b|(?:the|its|our|my|this|each|every|an?)\s+(?!(?:strip|repair|panel|same|rest)\b)[a-z]+)/i.test(words) || !(/\b(?:elastic|yield\w*|hold\w*|carr(?:y|ies)|fail\w*|break\w*|surviv\w*|safe\w*|strong)\b/i.test(words) || STANDS.test(words) || !/[a-z0-9]/i.test(words.replace(SETTLED, " ").replace(NO_MORE_LOAD, " "))) || null;
/** Whether a sentence speaks of the load (true) or of another thing of the repair (false); null where of neither. */
export const speaksOfLoad = (words: string): boolean | null => (LOAD_WORD.test(words) ? true : OTHER_THING.test(words) ? false : null);
/** "Double it again", as its multiple is read: `goesOn` reads the "again". */
export const onceMore = (text: string): string => text.replace(/\s+(?:again|once\s+more|one\s+more\s+time)\b/gi, "");
const PERCENT = String.raw`(?:an?\s+|another\s+|the\s+|about\s+|around\s+|some\s+|extra\s+|additional\s+|further\s+)*(\d[\d.,]*\s*(?:%|per\s?cent\b))`, IT = String.raw`(?:\s+(?:it|that|this|the\s+(?:[a-z]+\s+)?(?:load|pull|push|tension)))?`;
const LED = String.raw`^\W*(?:(?:please|now|and|then|ok(?:ay)?|so|next|with|say|suppose|we|you|i|let['’]s|it|that|the\s+load|gets?|goes|is)\W+)*`, SHUT = String.raw`(?:\s+(?:more|extra|on\s+top|on|off|again|please|now|then|(?:of|to|from|on|off)\s+(?:it|that|this|the\s+load)))*\W*$`;
const PERCENT_ON = [
  [new RegExp(String.raw`${LED}(?:(?:add(?:s|ed)?|plus|put|and|with|up|increas\w*|rais\w*|ris\w*|grow\w*|climb\w*|bump\w*|boost\w*|push|bring|lift\w*)${IT}\s+)(?:up\s+)?(?:by\s+)?${PERCENT}${SHUT}`, "i"), "rises"],
  [new RegExp(String.raw`${LED}(?:(?:take(?:s|n)?|minus|less|down|cut\w*|reduc\w*|lower\w*|decreas\w*|drop\w*|eas\w*|knock|fall\w*|trim\w*|bring)${IT}\s+)(?:down\s+|off\s+)?(?:by\s+)?${PERCENT}${SHUT}`, "i"), "falls"],
  [new RegExp(String.raw`${LED}(?:an?\s+|another\s+)?(?:(?:extra|additional|further|another)\s+)+(\d[\d.,]*\s*(?:%|per\s?cent\b))${SHUT}`, "i"), "rises"],
] as const;
const TIMES_IT = new RegExp(String.raw`${LED}(?:(?:multiply|scale|factor)(?:\s+(?:it|that|this|the\s+(?:[a-z]+\s+)?(?:load|pull|push)))?(?:\s+up)?\s+(?:by|with)|times|[x×*])\s*(\d+(?:\.\d+)?|two|three|four|five|ten)\W*$`, "i"), WORDED: Record<string, string> = { two: "2", three: "3", four: "4", five: "5", ten: "10" };
/** A percent put on the load or taken off it, "plus 20 %", "increase it by 50 %", "an extra 10 %", in the words its reader takes; any other text
 * as it stands. "Add 20 % off" and the like say both ways and are left. */
export function percentStep(text: string): string {
  const times = TIMES_IT.exec(text);
  if (times) return `${WORDED[times[1].toLowerCase()] ?? times[1]} times the load`; // "multiply it by 1.25", "x1.25"
  for (const [form, way] of PERCENT_ON) {
    const m = form.exec(text);
    if (m) return /\boff\b/i.test(text) && way === "rises" ? text : `the load ${way} by ${m[1]}`;
  }
  return text;
}
