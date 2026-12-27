/** The bonded joint's chat (ADR-0184 amendment 2): where a model reads, a sentence that states the joint, or changes it, is planned by
 * the API with the joint the page holds (`POST /v1/workspace/joint-plans`) and shown on a plan's card; a question of the result the page
 * holds is answered from the engine's answer by the page's own patterns, model or not. With no model, a sentence the patterns do not read
 * is said plainly, with what to do instead. Every number is the engine's (ADR-0001): this file words the report and computes nothing. */
import { askedLevel, levelWords, quantitiesIn, unitOf as unitOfLoad } from "./asked-level";
import { askedStep, askedStress } from "./asked-stress";
import { factorPhrases, readable } from "./factor-words";
import { asksFormula } from "./joint-formula";
import { jointOtherCase, jointOtherCaseLines } from "./joint-other-case";
import { shown, unitText } from "./repair";
import { NEARLY, NO_FACTOR_SAID, settles, UNCOUNTED, withFactor, type Uncounted } from "./safety-factor";
import { allowsSaid, factorHeadline, heldBy, safetyLines, type JointSafety, BUCKLING_LEFT_OUT, isPushed, peelChecked, bends, bendsLine, bentReport, runsOnLine, peelSoft, PEEL_IS, peelNotChecked, heldFlatLine, combinedStress, lowerSaid, adherendSaid, doublerLines, doublerSaid, takenSaid, failSaid, firstIsPly, breaksLeaveOut, notChecked, bondHolds, breakLines, expectedSaid, whatFirst, atLimit, temperatureLines, TEMPERATURE_IS, waysSaid, COMBINED_IS, combinedLines, THROUGH_BOUNDS, thicknessesSaid, thicknessLine, transverseLines, limitSaid, loadSaid, endsFirst, largestAt, stateLoadSaid, yieldsFirst, aboveLowestLine, adhesiveLine, adhesiveName, adherendName, jointHeadline, jointTotals, reserveLine, JOINT_IS, JOINT_LEAVES_OUT, jointIs, jointLeavesOut, peakPlace, positionSaid, failureLines, loadStated, notAStrength, NOT_A_STRENGTH, strainSaid, yieldedLength, yieldedSaid, type JointPlace, type JointPlaceFirst, type JointPlaceAnswer, type JointReport, type JointTable, type JointState, type JointBasis } from "./joint";

/** Who answers (amendment 4 adds `joint-place`: a question at a place the stations do not hold, asked of the engine at that place). */
export const JOINT_ROUTES = ["joint-plan", "joint-answer", "joint-place", "joint-help"] as const;
export type JointRoute = (typeof JOINT_ROUTES)[number];
/** What a question of the result asks: where the shear stress is largest, the elastic limit load, the load the adhesive fails at and how
 * much of it has yielded (amendment 21), the load the joint is expected to fail at and what breaks first (amendment 28), how a load along the joint and a shear load in its plane limit each other (amendment 22), what the adherends' shear through their thickness and the bondline's thickness change (amendment 23), what a temperature change does (amendment 24), each adherend's force at the steps'
 * ends, the load each step passes, the shear stress at every station, the values at a place named in words, what the calculation
 * leaves out, or the answer whole; and, as the plan's reader alone says (ADR-0238), the equations the step loads come from, and the load at a shear
 * strain asked for. */
export type JointQuestion = "peak" | "limit" | "failure" | "design" | "breaks" | "equations" | "yielded" | "combined" | "transverse" | "bondline" | "temperature" | "forces" | "steps" | "stations" | "place" | "outside" | "whole";
export type JointAsk = { route: JointRoute; text: string; asks?: JointQuestion };
export type JointSaid = { kind: "answer" | "help" | "opened"; heading: string; lines: string[]; asks?: JointQuestion;
  /** the heading says a load is carried; taken off again before an answer leaves this file (amendment 50) */ holds?: true };

// "stressed" too: "where is the adhesive most highly stressed?" asks for the largest shear stress and its place (amendment 10)
const PEAK = /\b(?:peak|largest|highest|maximum|max|biggest|greatest|most|worst)\b.*\b(?:shear|stress(?:es|ed)?|tau)\b|\b(?:shear|stress(?:es|ed)?|tau)\b.*\b(?:peak|largest|highest|maximum|max|most|hardest)\b|\bwhere\b.*\b(?:shear|stress(?:es|ed)?|tau)\b|\bcritical\s+(?:point|place|location|station)\b|\b(?:work(?:s|ing|ed)?|load(?:ed)?)\s+(?:the\s+)?hardest\b|\bhardest[- ]worked\b/i;
// the reserve, the margin or the factor of the limit over the load stated is the limit's question too (amendment 10)
// and so is the load that takes the adhesive to its strength or allowable, in those words, or whether the load stays below it (amendment 11)
const LIMIT = /\belastic(?:ally)?\b|\bcan\s+(?:take|carry|hold|bear|stand|withstand)\b|\blimit\s+load\b|\bhow\s+much\s+(?:load|force|tension|compression)\b|\bwhat\s+load\b|\breserve\b|\bmargin\b|\bheadroom\b|\bby\s+what\s+factor\b|\b(?:safety|reserve)\s+factor\b|\bfactor\s+of\s+safety\b|\b(?:to|reach(?:es|ing)?|up\s+to)\s+(?:its|their|the)\s+(?:own\s+)?(?:shear\s+)?(?:strength|allowable)\b|\bstays?\s+(?:below|under|within)\b|\bwhat\s+(?:running\s+load|pull|tension)\b|\b(?:come|comes|brought|bring)\s+down\b|\bback(?:ed)?\s+off\b|\btoo\s+(?:much|high)\b|\b(?:first\s+)?takes?\s+the\s+(?:adhesive|glue|bond)\b/i;
/** The load the adhesive fails at (amendment 21), in the words for a failure; an adherend's own failure is not in the calculation. */
const FAILURE = /\bfail(?:s|ed|ing|ure)?\b|\bbreaks?\b|\bbreaking\b|\bultimate\s+(?:load|strength|capacity)\b|\b(?:bond|joint)(?:['’]s)?\s+strength\b|\bstrength\s+of\s+the\s+(?:bond|joint)\b/i;
/** What fails first, or an adherend's own failure (amendment 28): "what breaks first", "does the patch fail before the glue", "how will the repair
 * fail", "the failure mode". */
const BREAKS = /\b(?:which|what|first)\s+pl(?:y|ies)\b|\bpl(?:y|ies)\b[^.?]*\b(?:fail\w*|break\w*|crack\w*|strength)\b|\b(?:fail\w*|break\w*|crack\w*)\b[^.?]*\bpl(?:y|ies)\b|\b(?:what|which|who)\b[^.?]*\b(?:fails?|breaks?|gives?(?:\s+(?:out|way))?|goes|lets?\s+go)\s+first\b|\b(?:failure|failing)\s+modes?\b|\bmodes?\s+of\s+failure\b|\bhow\s+(?:does|do|will|would)\b[^.?]*\b(?:fail|break)\b|\bexpected\s+(?:failure|to\s+(?:fail|break))\b|\b(?:adherends?|panel|patch|skin|sheet|plate|laminate|parent|strap|doubler|metal)s?\b[^.?]*\b(?:fail\w*|break\w*|strength)\b|\b(?:fail\w*|break\w*)\s+(?:in\s+)?(?:the\s+)?(?:adherends?|panel|patch|skin|sheet|plate|laminate|parent|strap|doubler|metal)s?\b/i;
/** Adhesives compared, which is the adhesive's own failure: "which adhesive fails first?". */
const WHICH_ADHESIVE = /\bwhich\s+one\b|\b(?:which|what)\s+(?:one\s+)?(?:of\s+(?:the|these|those)\s+)?(?:\w+\s+)?(?:adhesive|glue|bond|film|paste)s?\b/i;
/** A failure asked of the adhesive alone, not of the joint. */
const OF_THE_BOND = /\b(?:adhesive|bond(?:[- ]?line)?|glue|film)\b/i;
/** How much of the adhesive has yielded, where, and its shear strain (amendment 21). */
const YIELDED = /\b(?:plastic|yield(?:ed|ing)?)\s+(?:zones?|regions?|lengths?|parts?|areas?|size)\b|\b(?:how\s+(?:much|far|long|big|large)|where|what\s+(?:length|part|share))\b.*\b(?:yield(?:s|ed|ing)?|plastic)\b|\bhas\b.*\byielded\b|\belastic\s+(?:zones?|regions?|trough|middle|core)\b|\b(?:shear|adhesive|bond)\s+strains?\b|\bstrains?\b.*\b(?:adhesive|bond(?:line)?|film|glue)\b/i;
/** The two loads at once, or one's limit with the other held (amendment 22): "the envelope", "under combined shear and tension", "how much
 * shear can it take with the tension held?", "von Mises". */
const COMBINED = /\b(?:shear\s+and\s+(?:the\s+)?(?:tension|compression|pull|push|load)|(?:tension|compression|pull|push|load)\s+and\s+(?:the\s+)?(?:in-plane\s+)?shear)\b[^.?]*\b(?:together|at\s+once|at\s+the\s+same\s+time|interact\w*|combine\w*)\b|\b(?:combined|both)\s+loads?\b|\bloads?\s+(?:combined|together|at\s+once)\b|\bcombined\s+(?:in[- ]plane\s+)?(?:shear|tension|loading|stress)\b|\benvelope\b|\binteraction\b|\bvon\s+mises\b|\bshear\b[^.?]*\b(?:with|under|besides?)\s+(?:the\s+|a\s+)?(?:tension|pull|axial|load\s+along)|\b(?:tension|pull|axial\s+load|load\s+along\s+the\s+joint)\b[^.?]*\b(?:with|under|besides?)\s+(?:the\s+|an?\s+)?(?:in[- ]plane\s+)?shear\b|\bwith\b[^.?]*\b(?:tension|shear|load|pull)\s+held\b|\bin[- ]plane\s+shear\b[^.?]*\blimit|\blimit\b[^.?]*\bin[- ]plane\s+shear\b/i;
/** Whether a question over the range of bondlines asks how far the adherends' shear lowers the largest stress: its answer and its graph are then that ratio. */
export function asksBondlineRatio(report: JointReport, question: string): boolean {
  const rows = report.adhesives[0]?.bondline ?? [];
  return rows.length > 0 && [rows[0], rows[rows.length - 1]].every((r) => typeof r.ratio === "number") && (ASKS_RATIO.test(question) || TRANSVERSE.test(question));
}

/** The answer against the bondline's thickness (amendment 23): "how does the peak change with the bond thickness", "a thicker bondline". */
const BONDLINE = /\b(?:bond(?:[- ]?line)?|adhesive|glue(?:[- ]?line)?|film)(?:'s)?\s+thickness(?:es)?\b(?=[^?]*\b(?:range|vary|varies|changes?|affects?|effect)\b)|\b(?:chang\w*|var(?:y|ies)|against|versus|vs\.?|affect\w*|effect|depends?|function|over|range)\b[^.?]*\b(?:bond(?:[- ]?line)?|adhesive|glue(?:[- ]?line)?|film)(?:'s)?\s+thickness(?:es)?\b|\b(?:thicker|thinner)\s+(?:bond(?:[- ]?line)?|adhesive|glue(?:[- ]?line)?|film)\b/i;
/** The adherends' shear through their thickness (amendment 23): "what does transverse shear change", "without the adherends' shear". */
const TRANSVERSE = /\btransverse(?:ly)?[- ]shear\b|\bshear\w*\s+(?:deform\w+\s+)?through\s+(?:the|their|its)\s+thickness(?:es)?\b|\bthrough[- ](?:the[- ])?thickness\s+shear\b|\bwith(?:out)?\s+the\s+adherends'?\s+(?:own\s+)?shear\b|\bvolkersen\b/i;
/** A temperature change (amendment 24), and the words that ask for its own part of the answer and not for the answer after it: "how much of
 * the peak is thermal", "what does the cooldown do", "with no load on it", "without the temperature change". */
const TEMPERATURE = /\b(?:temperature|thermal(?:ly)?|cur(?:e|ed|ing)|cool(?:s|ed|ing)?(?:[- ]?down)?|heat(?:s|ed|ing)?|residual|expansions?|expand\w*|cold|hot)\b/i;
const TEMPERATURE_OWN = /\b(?:how\s+much\s+of|part|share|from|due\s+to|caused?|causes|alone|by\s+itself|on\s+its\s+own|(?:do|does)\s+(?:the\s+|a\s+)?(?:temperature|thermal|cool\w*|heat\w*|cur\w*)|effects?|affects?|without|before\s+any\s+load|no\s+load|unloaded|matters?|contribut\w*|adds?|helps?|hurts?|residual|(?:thermal|cure)\s+(?:shear\s+)?stress(?:es)?)\b/i;
/** Where the adhesive yields first, alone or beside the load it yields at (amendment 22): the elastic limit's question. */
const YIELDS_WHERE = /\b(?:where|which\s+(?:end|side|step)|(?:at\s+)?what\s+(?:end|side|place))\b/i;
const YIELDS_FIRST = /\b(?:where|which\s+(?:end|side|step)|what\s+(?:end|side|place))\b[^.?]*\b(?:first\b[^.?]*\byield|yield\w*\s+(?:first|start|begin)|yielding\s+\w*\s*(?:start|begin|initiat))/i;
/** The load yielding starts at is the elastic limit's question, not one the calculation leaves out (amendment 21). */
const YIELD_LOAD = /\b(?:what|which|how\s+much)\s+(?:load|force|pull)\b.*\byield(?:s|ing)?\b|\b(?:start|begin|first)\w*\s+(?:to\s+)?yield/i;
/** What the calculation leaves out (ADR-0184): asked of, it is said plainly, never answered from the shear-lag model. */
const OUTSIDE = /\bpeel|\bbending\b|\bplastic|\byield|\bfatigue\b|\bthrough\s+(?:the|its)\s+thickness\b|\bresidual\b|\bcreep\b|\b(?:leaves?|left|leaving)\s+out\b|\blimitations?\b|\bassumptions?\b|\bnot\s+(?:included?|modell?ed|model|covered|cover|considered|consider|captured?|accounted\s+for|account\s+for|take\s+into\s+account|taken\s+into\s+account)\b|\bunaccounted\b|\bneglect|\b(?:what|which|anything)\b.*\bignor|\bshortcomings?\b|\bweakness(?:es)?\b|\bcaveats?\b|\bblind\s+(?:to|spots?)\b|\bdoes\s*n[o']t\s+(?:see|know|include|capture|cover|model)\b/i;
const FORCES = /\bforces?\b|\bload\s+(?:in|on)\s+(?:each|both|the)\s+(?:adherend|side|part)s?\b|\bcarr(?:y|ies|ying|ied)\b|\btransfer|\bhow\s+much\s+of\s+the\s+(?:load|pull|tension)\b|\bpass(?:ed|es)?\s+(?:in)?to\b|\b(?:taken|takes|picked|picks)\s+up\b|\b(?:still|left|remain(?:s|ing)?)\s+in\b/i;
/** The load each step's adhesive passes from one adherend to the other (amendment 4): "how much load does each step transfer?", "which
 * step carries the most?", "what does step 2 pass?". */
const STEPS = /\b(?:each|every|per|which)\s+step\b.*\b(?:transfer|pass|share|takes?|carr)|\bsteps?\s+\d+\b.*\b(?:transfer|pass|share|takes?)\b|\b(?:transfer|pass(?:es)?|share)\b.*\b(?:each|every|per)\s+step\b|\bload\s+per\s+step\b/i;
/** The shear stress at every station: along the bondline, its distribution or profile, at each point. */
const STATIONS = /\b(?:every|each|all(?:\s+the)?)\s+(?:stations?|points?|places?)\b|\b(?:start|beginning|ends?|middles?|mid-?points?|mid[- ]?lengths?|mid-?way|half-?way|centre|center|quarter[- ]?points?|thirds?)\b[^.?]*\b(?:every|each|all(?:\s+the)?)(?:\s+(?:one\s+)?of\s+(?:the|its|their)(?:\s+\w+)?)?\s+steps?\b|\balong\s+the\s+(?:joint|bond(?:line)?|lap|overlap|adhesive)\b|\bdistribution\b|\b(?:profile|curve)\b|\b(?:every|each|all(?:\s+the)?)\s+(?:change|transition)s?\s+(?:of|in|between)\s+(?:the\s+)?steps?\b|\b(?:every|each|all(?:\s+the)?)\s+step\s+(?:change|transition|boundar(?:y|ies)|end)s?\b/i;
/** A change asked for, which a place question never is. */
const CHANGES = /\b(?:make|change|set|add|remove|use|instead|increase|decrease|double|halve)\b/i;
/** A quantity of the result: what a place question without a question's form still asks for. */
const QUANTITY = /\b(?:shear|stress|tau|forces?|loads?|tension|carr(?:y|ies|ying|ied))\b/i;
/** A question that asks which adhesive, and whether for the higher or the lower limit: "which of the two gives the higher load?",
 * "which adhesive reaches its limit first?", "compare the two: which is better?". */
const WHICH = /\bwhich\b|\bwhat\s+adhesive\b|\bwho\b|\bcompar/i;
const HIGHER = /\b(?:high(?:er|est)|great(?:er|est)|larg(?:er|est)|bigg(?:er|est)|more|most|better|best|strong(?:er|est)|later?|last)\b/i;
const LOWER = /\b(?:low(?:er|est)|small(?:er|est)|less|least|worse|worst|weak(?:er|est)|first|earl(?:ier|iest)|soon(?:er|est))\b/i;

/** The answer at the elastic limit, not under the load stated: "at its elastic limit", "at each adhesive's elastic limit load". */
const AT_LIMIT = /\b(?:at|on\s+reaching)\s+(?:its|the|their|each(?:\s+[\w-]+)?['’]s|[\w-]+['’]s)\s+(?:own\s+)?(?:elastic\s+)?limits?\b|\bat\s+(?:the\s+)?elastic\s+limits?\b/i;
/** The answer at the load the adhesive fails at: "at failure", "when it fails", "at the ultimate load" (amendment 21). */
const AT_FAILURE = /\b(?:at|on|upon|just\s+before)\s+(?:the\s+|its\s+)?(?:point\s+of\s+)?(?:failure|failing|break(?:ing)?|ultimate|the\s+load\s+it\s+fails\s+at)(?:\s+loads?)?\b|\bwhen\s+(?:it|the\s+(?:adhesive|bond|joint))\s+(?:fails|breaks)\b/i;
/** The state a question asks for in its own words: at the failure, at the elastic limit, or neither. */
type StateAsked = "limit" | "failure" | "design" | null;
/** Whether a question names the strain the joint states a load at: by its value, by its part of the plastic strain, or as an allowable one (ADR-0238 amendment 1). */
function designAsked(question: string, report: JointReport): boolean {
  const designed = report.adhesives.flatMap((a) => (a.design?.state ? [a.design] : []));
  if (!designed.length || AT_FAILURE.test(question) || AT_LIMIT.test(question)) return false;
  const numbers = [...question.matchAll(/(?<![\w.])(\d*\.?\d+)(?![\d.])\s*(%)?(?!\s*(?:in|inch|inches|mm|cm|m|mils?|[km]?si|[kmg]?pa|lb|n|kn)\b)/gi)].map((m) => Number(m[1]) / (m[2] ? 100 : 1)), near = (value: number | null) => value !== null && numbers.some((n) => Math.abs(n - value) <= 0.005 * value);
  return designed.some((d) => near(d.share) || near(d.strain)) || /\b(?:allowable|allowed|design|permitted|that|stated)\s+(?:shear\s+)?strain\b/i.test(question);
}
const stateAsked = (question: string): StateAsked => (AT_FAILURE.test(question) ? "failure" : AT_LIMIT.test(question) ? "limit" : null);
/** The state a question of what has yielded is answered in and drawn at: at the strain it names, as its words say, and with no load stated at the failure. */
const yieldedIn = (question: string, report: JointReport): StateAsked => (designAsked(question, report) ? "design" : stateAsked(question) ?? (loadStated(report) === undefined ? "failure" : null));
/** A question without the words that name the state it is asked in. */
const withoutState = (text: string): string => text.replace(new RegExp(`(?:${AT_LIMIT.source})(?:\\s+loads?)?`, "gi"), " ").replace(new RegExp(AT_FAILURE.source, "gi"), " ");
/** A step's named place: "the middle of step 2", "step 3's end", "halfway along step 1". */
const STEP_N = "(?:step\\s+(\\d+)|(?:the\\s+)?(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|last|final|\\d+(?:st|nd|rd|th))\\s+step)";
const STEP_AT = "(start|beginning|end|midd?le|centre|center|mid-?point|mid-?way|half-?way)";
const STEP_PLACE = new RegExp(`\\b${STEP_AT}\\s+(?:of|along|through|down)\\s+${STEP_N}\\b|\\b${STEP_N}(?:'s)?\\s+${STEP_AT}\\b`, "i");
const ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"];
/** The step a match of `STEP_PLACE` names, by its number or its ordinal ("the first step", "the last step", "the 3rd step"). */
const stepNamed = (digits: string | undefined, ordinal: string | undefined, steps: number): number =>
  digits !== undefined ? Number(digits) : /^(?:last|final)$/i.test(ordinal ?? "") ? Math.max(1, steps) : /^\d/.test(ordinal ?? "") ? parseInt(ordinal!, 10) : ORDINALS.indexOf((ordinal ?? "").toLowerCase()) + 1;
const stepPlace = (named: RegExpExecArray | RegExpMatchArray, steps: number): JointPlace =>
  ({ step: stepNamed(named[2] ?? named[4], named[3] ?? named[5], steps), fraction: FRACTIONS[(named[1] ?? named[6]).toLowerCase()] });
const FRACTIONS: Record<string, number> = { start: 0, beginning: 0, end: 1, middle: 0.5, midle: 0.5, centre: 0.5, center: 0.5, midpoint: 0.5, "mid-point": 0.5,
  halfway: 0.5, "half-way": 0.5, midway: 0.5, "mid-way": 0.5 }; // "midle" too (criterion 10)
/** The joint's own ends: its start, where the load-out adherend's tip is, and its far end. */
const JOINT_END = /\b(?:the\s+)?joint'?s\s+(start|far\s+end|end)\b|\b(?:the\s+)?(start|far\s+end|end)\s+of\s+the\s+(?:joint|lap|bond(?:line)?|overlap)\b|\b(tip)\b/i;
/** The middle of the whole bond (amendment 37): "at the middle of the joint", "mid-overlap", "its value at the middle", "x = L/2". One
 * step's middle, or a part's, is another place. */
const BOND_NAMES = "(?:joint|lap|bond(?:\\s*line)?|overlap|doubler|patch|strap|splice|adhesive|film|glue(?:\\s*line)?)(?:\\s+(?:joint|line|length|area))?";
const MIDDLE_AT = "(?:middle|midle|cent(?:re|er)|mid-?point|mid-?length)";
const JOINT_MIDDLE = new RegExp(`\\b(?:${MIDDLE_AT}|mid-?way|half-?way)\\s+(?:of|along|through|down)\\s+(?:the\\s+|its\\s+)?(?:whole\\s+|entire\\s+)?${BOND_NAMES}\\b|\\b${BOND_NAMES}(?:'s)?\\s+${MIDDLE_AT}\\b`
  + `|\\bmid-?\\s?(?:joint|lap|bond(?:line)?|overlap|length|span)\\b|\\b(?:at|in)\\s+(?:the|its)\\s+(?:very\\s+)?${MIDDLE_AT}\\b(?!\\s+(?:of|step|adherend|plate|part|pl(?:y|ies)|laminate|one)\\b)|\\bx\\s*=\\s*[lcℓ]\\s*/\\s*2\\b`, "i");
/** The bond's ends named beside its middle: "at the ends and at the middle". */
const BOTH_ENDS = /\b(?:ends|(?:each|either)\s+end)\b/i;
/** Whether a question names the middle of the whole bond, and no step of its own. */
export const namesMiddle = (question: string): boolean => JOINT_MIDDLE.test(question) && !STEP_PLACE.test(question) && !EVERY_PLACE.test(question);
/** The bond's middle, as `withPlaceAsked` puts it on the joint's own steps. */
const MIDDLE: JointPlace = { step: 0, fraction: 0.5 };

/** A distance from the joint's start: "x = 12", "at 12 mm", "0.3 in from the start". A number with no length unit is a place only after
 * "x =", so "at 250 N/mm" is a load and never a place. */
const LENGTHS = "(mm|cm|in|inch(?:es)?|m)";
const X_IS = new RegExp(`\\b[xz]\\s*=\\s*(\\d+(?:\\.\\d+)?|\\.\\d+)\\s*(?:${LENGTHS}\\b)?`, "i");
/** Another letter for the distance, as the engineer's own sketch names it ("s = 12 mm", "d = 0.5 in"): a place only with a length unit
 * written, so "E = 70 GPa" or "t = 2" never is (amendment 11). */
const LETTER_IS = new RegExp(`\\b[a-z]\\s*=\\s*(\\d+(?:\\.\\d+)?|\\.\\d+)\\s*${LENGTHS}\\b(?!\\s*\\/)(?!\\s+(?:thick|long|wide)\\b)`, "i");
const AT_LENGTH = new RegExp(`\\b(?:at|from)\\s+(\\d+(?:\\.\\d+)?|\\.\\d+)\\s*${LENGTHS}\\b(?!\\s*\\/)(?!\\s+(?:steps?|the|each|every|of|this|that|thick|long|wide)\\b)`, "i");
const LENGTH_FROM = new RegExp(`(\\d+(?:\\.\\d+)?|\\.\\d+)\\s*${LENGTHS}\\s+(?:from|along)\\s+(?:the\\s+)?(?:joint'?s\\s+)?(?:start|tip|beginning)\\b`, "i");

/** Several positions asked at once, as a sketch's letter gives them (amendment 12): "at x = 2, 5 and 11", "by s = 3 mm, by s = 7 mm
 * and by s = 9 mm". One letter, each number a position, the unit written after any of them the unit of all. */
const NUM = "(?:\\d+(?:\\.\\d+)?|\\.\\d+)";
const POSITION_LIST = new RegExp(`\\b(?:([xzsd])\\s*=|(stations?|positions?|distances?))\\s*(${NUM}(?:\\s*${LENGTHS}\\b)?(?:\\s*(?:,\\s*and|,|and|&)\\s*${NUM}(?:\\s*${LENGTHS}\\b)?(?![\\d.]*\\s*(?:[a-z%]*\\/|k?n\\b|lbf?\\b|kips?\\b|[mgk]?pa\\b|[mk]?si\\b|psi\\b)))*)`, "gi");

/** The positions a question lists, each as the engine takes it; fewer than two is no list (`jointPlace` reads one place). */
export function jointPositions(text: string): JointPlace[] {
  const found: { x: number; unit?: string }[] = [];
  let letter: string | undefined;
  for (const match of text.matchAll(POSITION_LIST)) {
    const name = (match[1] ?? "x").toLowerCase(); // "stations 0.5, 1.2 and 2.0": the positions' own word, read as x is
    if (letter !== undefined && name !== letter) return []; // two letters: not one axis
    letter = name;
    for (const part of match[3].matchAll(new RegExp(`(${NUM})(?:\\s*${LENGTHS}\\b)?`, "gi"))) found.push({ x: Number(part[1]), ...(unitOf(part[2]) ? { unit: unitOf(part[2]) } : {}) });
  }
  const unit = found.find((place) => place.unit)?.unit;
  if (found.length < 2 || found.length > 20 || (letter !== "x" && letter !== "z" && !unit)) return [];
  return found.map((place) => (unit ? { x: place.x, unit } : { x: place.x }));
}

const unitOf = (written: string | undefined): string | undefined => written === undefined ? undefined : /^inch/i.test(written) ? "in" : written.toLowerCase();

/** A size the bond is given, never a place along it: "with an overlap at 15, 25 and 60 mm" and not "in the overlap at 15 mm". */
const SIZE_AT = /\b((?:with|for|of)\s+(?:(?:an?|the|its|their)\s+)?(?:overlaps?|laps?|bonds?|bond\s+lengths?)|\ban\s+overlap|\boverlaps)\s+at\s+(?=\d)/gi;
/** A place along the joint named in words (amendment 4), as the engine takes it: a step and how far along it, or a distance from the
 * joint's start with the unit written beside it (none: the table's own). `steps` is the joint's number of steps, for its far end. */
export function jointPlace(text: string, steps: number): JointPlace | undefined {
  text = text.replace(SIZE_AT, "$1 of ");
  const named = STEP_PLACE.exec(text);
  if (named) return stepPlace(named, steps);
  const end = JOINT_END.exec(text);
  if (end) return /end/i.test(end[1] ?? end[2] ?? "") ? { step: Math.max(1, steps), fraction: 1 } : { step: 1, fraction: 0 };
  if (namesMiddle(text)) return steps === 1 ? { step: 1, fraction: 0.5 } : MIDDLE;
  const distance = X_IS.exec(text) ?? AT_LENGTH.exec(text) ?? LENGTH_FROM.exec(text) ?? LETTER_IS.exec(text);
  if (!distance) return undefined;
  const unit = unitOf(distance[2]);
  return unit ? { x: Number(distance[1]), unit } : { x: Number(distance[1]) };
}

/** Distances written after "at": "at 3 mm and at 9 mm", "at 0, 7 and 15 from the root". */
const AT_LIST = new RegExp(`\\bat\\s+(${NUM}(?:\\s*${LENGTHS}\\b)?(?:\\s*(?:,\\s*and|,|and|&)\\s*(?:at\\s+)?${NUM}(?:\\s*${LENGTHS}\\b)?)*)`, "gi");
/** What makes a number after "at" something other than a distance: a unit of another kind, or the words of a size or a count. */
const NOT_A_DISTANCE = /^(?:\s*(?:[a-z%]*\/|%|k?n\b|lbf?\b|kips?\b|[mgk]?pa\b|[mk]?si\b|psi\b|°|deg)|[\d.]|\s+(?:steps?|thick|long|wide|times|plies|ply|parts?|percent)\b)/i;
const MEASURED = /^\s*(?:from|along|measured|in\s+from)\b/i;

/** Every place a question names (amendment 16), in the order written: positions as a sketch's letter lists them, distances after "at"
 * (each with its unit, or the unit one of them carries, or none when the list is measured "from" somewhere: the joint's own unit and
 * axis), and steps' named places ("midway down the last step"). One place when it names one. `loose` takes bare numbers after "at" as
 * distances too. */
export function jointPlaces(text: string, steps: number, loose = false): JointPlace[] {
  text = text.replace(SIZE_AT, "$1 of ");
  const found: { index: number; place: JointPlace }[] = [];
  const listed = jointPositions(text);
  if (listed.length) found.push(...listed.map((place, k) => ({ index: (text.search(POSITION_LIST_ONE) + 1 || 1) - 1 + k * 1e-3, place })));
  else for (const match of text.matchAll(AT_LIST)) {
    const after = text.slice(match.index! + match[0].length);
    // the list's last number with another kind of unit behind it is the load it is asked at ("at 7 and at 15, at 90 N/mm"), not a distance
    const other = NOT_A_DISTANCE.test(after);
    const parts = [...match[1].matchAll(new RegExp(`(${NUM})(?:\\s*${LENGTHS}\\b)?`, "gi"))].map((part) => ({ x: Number(part[1]), unit: unitOf(part[2]) }));
    if (other) parts.pop();
    if (!parts.length) continue;
    const unit = parts.find((part) => part.unit)?.unit;
    // bare numbers are distances only as a list measured from somewhere, or (`loose`) when the plan's reader said the question asks at a place
    if (!unit && !loose && !(parts.length >= 2 && !other && MEASURED.test(after))) continue;
    found.push(...parts.map((part, k) => ({ index: match.index! + k * 1e-3, place: unit ? { x: part.x, unit } : { x: part.x } })));
  }
  for (const match of text.matchAll(new RegExp(STEP_PLACE.source, "gi"))) found.push({ index: match.index!, place: stepPlace(match, steps) });
  if (!found.length && namesMiddle(text)) {
    const middle = steps === 1 ? { step: 1, fraction: 0.5 } : MIDDLE;
    return BOTH_ENDS.test(text) ? [{ step: 1, fraction: 0 }, middle, { step: Math.max(1, steps), fraction: 1 }] : [middle];
  }
  if (!found.length) { const one = jointPlace(text, steps); return one ? [one] : []; }
  const seen = new Set<string>();
  return found.sort((a, b) => a.index - b.index).map((f) => f.place).filter((place) => { const key = JSON.stringify(place); return seen.has(key) ? false : (seen.add(key), true); }).slice(0, 20);
}
const POSITION_LIST_ONE = new RegExp(POSITION_LIST.source, "i");

const words = (text: string): number => text.trim().split(/\s+/).filter(Boolean).length;
/** A question at a place: short, no change asked for, a question's form or a quantity named, and no more numbers than a place takes; a
 * sentence that states a joint and asks at a place in its last words is the planner's. */
function asksAtPlace(text: string): boolean {
  const numbers = (text.match(/\d+(?:\.\d+)?/g) ?? []).length;
  // a list of positions is a question of those places: its numbers are the positions, with the load it is asked at beside them
  const places = jointPlaces(text, 1);
  const listed = places.length >= 2 ? places.length : 0;
  if (listed) return numbers <= listed + 2 && words(text) <= 40 && !CHANGES.test(text) && !EVERY_PLACE.test(text) && (QUESTION.test(text.trim()) || QUANTITY.test(text));
  return jointPlace(text, 1) !== undefined && numbers <= 2 && words(text) <= 20 && !CHANGES.test(text) && !EVERY_PLACE.test(text) &&
    (QUESTION.test(text.trim()) || QUANTITY.test(text));
}
/** Places asked along every or each step (or at every station): a question of many places, never one, even when it also names the
 * joint's start (ADR-0184 amendment 7). */
const EVERY_PLACE = /\b(?:every|each|all(?:\s+the)?)(?:\s+(?:one\s+)?of\s+(?:the|its|their)(?:\s+\w+)?)?\s+(?:steps?|stations?|points?|places?|boundar(?:y|ies))\b/i;

/** A yes or no asked from the other side (amendment 13): "is 300 N/mm more than it can take?", "does it exceed the limit?", "is that
 * too much?". Yes then means past the limit. */
const OVER = /\b(?:more\s+than|exceed(?:s|ed|ing)?|too\s+(?:much|high)|over(?:load(?:ed|s)?)?|past|beyond|above)\b/i;
const YES_NO = /^(?:is|are|does|do|will|would|can|could|has|have)\b/i;
const QUESTION = /\?\s*$|^(?:what|where|which|how|is|does|do|can|tell|show|give)\b/i;
/** A sentence that states a value or asks for a change: a number, or a word that changes the joint. */
const STATES = /\d|\b(?:make|change|set|add|remove|use|thicker|thinner|longer|shorter|stiffer|softer|another|instead|steps?)\b/i;

/** A question of the result in the page's patterns, or none. */
export function jointQuestion(text: string): JointQuestion | undefined {
  const stated = withoutState(text); // "at failure" and "at the elastic limit" name the state asked in, not the question
  if (COMBINED.test(stated) && !/\bforces?\b|\bpeel\b/i.test(stated)) return "combined";
  if (BONDLINE.test(stated)) return "bondline";
  if (TRANSVERSE.test(stated) && !/\b(?:stress|strength|modulus)\s+in\s+(?:the|each)\s+(?:adherend|laminate|pl)/i.test(stated)) return "transverse";
  const heat = TEMPERATURE.test(stated) && !/\bcreep\b/i.test(stated);
  if (heat && TEMPERATURE_OWN.test(stated)) return "temperature";
  if (YIELDS_FIRST.test(stated)) return "limit"; // where it starts, not how far it has gone
  if (YIELDED.test(stated)) return "yielded"; // before what is left out, which yielding is where no plastic strain is stated
  if (YIELD_LOAD.test(stated) && !FAILURE.test(stated)) return "limit";
  if (OUTSIDE.test(stated)) return heat ? "temperature" : "outside";
  if (BREAKS.test(stated) && !FORCES.test(stated) && !WHICH_ADHESIVE.test(stated)) return "breaks";
  if (asksAtPlace(text) && !(namesMiddle(text) && PEAK.test(text))) return "place"; // the largest and the middle: the largest leads, and the middle stands under it
  if (STEPS.test(text)) return "steps"; // before the limit's "how much load"
  if (PEAK.test(text)) return "peak";
  // "at the elastic limit (load)" names the state a quantity is asked in, not the question: the shear along the joint or the forces
  // "at the elastic limit load" are those, answered at the limit (ADR-0184 amendment 6)
  const asked = stated;
  const stations = STATIONS.test(asked) && /\b(?:shear|stress|tau)\b/i.test(asked);
  if (FAILURE.test(asked) || (FAILURE.test(text) && !stations && !FORCES.test(asked) && /\b(?:load|force|pull|much)\b/i.test(asked))) return "failure";
  if (LIMIT.test(asked) || (LIMIT.test(text) && !stations && !FORCES.test(asked))) return "limit";
  if (stations) return "stations";
  if (FORCES.test(asked)) return "forces";
  if (/\b(?:result|answer|summary|summari[sz]e|how\s+does\s+it\s+do)\b/i.test(text)) return "whole";
  return heat ? "temperature" : undefined;
}

/** A choice among the adhesives asked for: "which should stay", "which one should I use", "the better choice", "paste or film?". */
const CHOOSE = /\b(?:keep|stay|choose|chosen|choice|pick|select|use|prefer|recommend|go\s+with|better|best|suit(?:s|ed|able)?)\b/i;

const JOINT_QUESTIONS: readonly JointQuestion[] = ["peak", "limit", "failure", "design", "breaks", "equations", "yielded", "combined", "transverse", "bondline", "temperature", "forces", "steps", "stations", "place", "outside", "whole"];

/** A question whose own answer leads and that names the bond's middle beside it: "what are its largest value and its value at the middle?". */
export const middleToo = (asks: JointQuestion | undefined, question: string): boolean => (asks === "peak" || asks === "stations" || asks === "whole") && namesMiddle(question);
/** An answer with what the engine gives at the bond's middle under it (`there`, `jointPlaceAnswer`'s). */
export const withMiddle = (said: JointSaid, there: JointSaid): JointSaid => (said.kind === "answer" && there.kind === "answer" ? { ...said, lines: [`${there.heading}.`, ...said.lines] } : said);

/** What a plan's answer step asks for (ADR-0184 amendment 15). The place the page's own patterns read in the question comes first: it
 * is asked of the engine there. Otherwise what the plan's reader said the question asks (`said`, the step's `asks`), whatever its words;
 * a place it names that the patterns cannot read is answered at the steps' ends, the shear stress or the forces as the question
 * names. With nothing said (a plan kept before this), the page's patterns as before. */
export function askedOf(question: string, said: unknown): JointQuestion | undefined {
  const read = jointQuestion(question);
  if (read === "place") return read;
  const asks = JOINT_QUESTIONS.find((kind) => kind === said);
  if (asks === undefined) return read;
  // the reader says it asks at a place: every place the question names is asked of the engine (amendment 16); none readable, the steps' ends
  if (asks === "place") return jointPlaces(question, 1, true).length ? "place" : /\b(?:shear|stress|tau)\b/i.test(question) ? "stations" : "forces";
  return asks;
}

/** A check of the hand answer by a model of the joint: "a finite element check", "verify it with FE", "a 3D model", "a solid model". */
export const ASKS_CHECK = /\bfinite[- ]elements?\b|\bfea?\b|\b3[- ]?d\s+(?:model|solid|check|analysis)\b|\bsolid\s+model\b|\bcalculix\b/i;

/** What would make the joint stronger, or its stress lower, asked of the joint with no value to try: every input is then tried (ADR-0238 amendment 4). */
export const ASKS_BETTER = /^\s*(?:and\s+|so\s+)?(?:how\s+(?:(?:can|could|do|would|should|might)\s+(?:i|we|you|one|it)|to)|what\s+(?:can|could|would|should|will)(?:\s+(?:i|we|you|one))?)\b[^?]*\b(?:lower|reduce|improve|increase|raise|stronger|strengthen)\b/i;

/** Two questions in one message: a second question mark's worth, or a second question joined on ("..., and what is ...?"). */
const JOINED = /\?\s*(?=\S)|(?:,|;|\band\b)\s+(?:and\s+)?(?=(?:what|where|which|how|by\s+how|at\s+what|is|are|does|do|will|would|can|could)\b)/i;
/** Whether a message asks two things the page would answer differently: its parts read as different answers, or one of them as none
 * ("what is the margin and what load fails it?" is the limit twice, and stays the page's). */
export function asksSeveral(text: string): boolean {
  const parts = text.split(JOINED).map((part) => part.trim()).filter((part) => part.length > 3);
  if (parts.length < 2) return false;
  // the margin and the load it fails at are one answer: the failure's gives the elastic limit and the load stated beside it
  const kinds = parts.map((part) => jointQuestion(part)).map((kind) => (kind === "failure" || kind === "breaks" ? "limit" : kind));
  return kinds.some((kind) => kind === undefined || kind !== kinds[0]);
}

/** Who answers a message: the API's planner for a sentence that states or changes the joint, or any sentence the patterns do not read,
 * where a model reads (`modelReads`); the page for a question of the result it reads; otherwise what can be asked. */
export function routeJointAsk(text: string, modelReads: boolean): JointAsk {
  // a check of the hand answer by a finite element model is the planner's, whatever else the sentence names: it plans the check with
  // the width and the Poisson's ratios stated, or asks for them (ADR-0231 amendment 4). With no model to read it, what can be asked.
  // so is a formula, or a joint stated in letters: the page's patterns would answer it with the numbers of the joint it holds (amendment 38)
  if (ASKS_CHECK.test(text) || asksFormula(text) || (ASKS_BETTER.test(text) && !/\d/.test(text) && modelReads)) return modelReads ? { route: "joint-plan", text } : { route: "joint-help", text };
  const asks = jointQuestion(text);
  if (asks === "place") return { route: "joint-place", text, asks }; // asked of the engine at that place, model or not
  const inWords = factorPhrases(readable(text)).some((f) => f.value !== null); // "a factor of safety of two and a half" states a value as 2.5 does (amendment 50)
  const bare = `${text.replace(/\bsteps?\s+\d+\b/gi, "step")}${inWords ? " 1" : ""}`; // "step 2" names a step, not a value
  // two questions in one message are the planner's where a model reads: one answer for each (amendment 15); the page's patterns
  // would answer the first they read and drop the other
  if (asks && QUESTION.test(text.trim()) && !/\d/.test(bare) && !(modelReads && asksSeveral(text))) return { route: "joint-answer", text, asks };
  if (modelReads) return { route: "joint-plan", text };
  if (asks && !STATES.test(bare)) return { route: "joint-answer", text, asks };
  return { route: "joint-help", text };
}

const force = (report: JointReport) => unitText(report.units.force);
/** The loads as totals on the width stated, as a line of an answer; none with no width. */
const onWidth = (report: JointReport): string[] => { const totals = jointTotals(report); return totals ? [`${totals}.`] : []; };
const stress = (report: JointReport) => unitText(report.units.stress);

/** "Is the elastic limit more than twice the load?": the limit is what is asked to be over, so Yes means within it. */
const LIMIT_OVER = /\blimit\b(?:\s+load)?\s+(?:still\s+)?(?:be\s+)?(?:more\s+than|exceed\w*|past|beyond|above|over|higher\s+than|greater\s+than)\b/i;

/** A stress a question names as a part's own ("when the skin reaches 75 ksi"), which is no load to compare. */
const AS_A_STRENGTH = /\b(?:reach(?:es|ed|ing)?|strength|breaks?\s+at|yields?\s+at|stress(?:ed)?\s+(?:is|of|to|at))\b[^.?]*\d\s*(?:psi|ksi|msi|[kmg]?pa)\b/i;

/** The load a question of the limit is judged at (amendment 17): the one stated on the joint, or the one the question names, a load per
 * width or a multiple of the load stated. `words` says the multiple; `unlike` a load of another kind, which is not compared. */
function loadAsked(question: string, report: JointReport, plain = false): { load: number | undefined; words: string | null; unlike: string | null } {
  const { safety } = report;
  if (!safety || plain) return levelAsked(question, report);
  // the joint's factor of safety is on whatever load is judged, once: a question that names one of its own is judged with that (amendment 50)
  const level = askedLevel(question), named = levelAsked(question, report);
  if (level.safety !== null || named.load === undefined) return named;
  const own = named.words === null && !level.quantities.length, held = `the factor of safety of ${shown(safety.factor)}`;
  return { ...named, load: own && safety.needs !== undefined ? safety.needs : Math.abs(named.load) * safety.factor, words: `your ${loadSaid(report, named.load)}${named.words ? `, ${named.words},` : ""} with ${held}` };
}
/** A load is past another: by more than the last bits, as one of exactly what is allowed is kept. */
const over = (load: number, most: number): boolean => Math.abs(load) > Math.abs(most) * (1 + NEARLY);
/** At the elastic limit to the digits printed; with a factor of safety only where the factor is kept, as the margin beside it is then not below 0. */
const levelWith = (a: JointReport["adhesives"][number], load: number, report: JointReport): boolean => atLimit(a, load) && !(report.safety && over(load, a.elastic_limit_load!));
/** The load as the question names it, the joint's own factor of safety not in it. */
function levelAsked(question: string, report: JointReport): { load: number | undefined; words: string | null; unlike: string | null } {
  const stated = loadStated(report), unit = unitOfLoad(force(report));
  const level = askedLevel(question), quantities = level.quantities.filter((q) => q.dimension !== "length" && !(q.dimension === "pressure" && AS_A_STRENGTH.test(question)));
  if (!quantities.length && level.words === null) return { load: stated, words: null, unlike: null };
  const asked = { ...level, quantities }, size = unit ? unit[2] : NaN;
  if ((level.of !== null && level.times !== 1) || level.unread !== null) return { load: undefined, words: null, unlike: levelWords(asked) };
  const [one] = quantities;
  if (report.loading === "both" && quantities.length) return { load: undefined, words: null, unlike: levelWords(asked) }; // one load named, and two act
  if (quantities.length === 1 && one.dimension === unit?.[1]) return { load: (one.base / size) * level.times, words: level.safety ? `with ${level.words}` : null, unlike: null };
  if (quantities.length) return { load: undefined, words: null, unlike: levelWords(asked) };
  return level.times === 1 ? { load: stated, words: null, unlike: null } : { load: stated === undefined ? undefined : Math.abs(stated) * level.times, words: level.words, unlike: null };
}

/** The state an adhesive is answered in: under the load stated, else at its elastic limit load; at its elastic limit, or at the load it
 * fails at, first when the question asks there. A load stated past the one it fails at has no state: it is answered where it fails. */
function stateOf(report: JointReport, index: number, asked: StateAsked = null): { state: JointState; at: string } | null {
  const a = report.adhesives[index];
  const past = typeof a.past_failure === "number";
  const atFailure = a.at_failure ? { state: a.at_failure, at: `at the load it fails at, ${stateLoadSaid(a.at_failure, report)}${past ? `, before the ${shown(Math.abs(a.past_failure!))} ${force(report)} stated` : ""}` } : null;
  if ((asked === "failure" || (past && asked === null)) && atFailure) return atFailure;
  const atLimit = a.at_limit ? { state: a.at_limit, at: `at its elastic limit, ${stateLoadSaid(a.at_limit, report)}` } : null;
  if (asked === "limit" && atLimit) return atLimit;
  if (asked === "design" && a.design?.state) return { state: a.design.state, at: `at ${stateLoadSaid(a.design.state, report)}, where its shear strain is ${strainSaid(a.design.strain)}` };
  if (a.at_load) return { state: a.at_load, at: `at ${stateLoadSaid(a.at_load, report)}` };
  return atLimit;
}

/** The load a question's answer is drawn at: the one its words are answered at, as `stateOf` picks it; a load asked for, the failure's or a strain's, is
 * the load it is drawn at (ADR-0238). */
export function basisOf(report: JointReport, question: string, asks?: JointQuestion): JointBasis {
  const a = report.adhesives[0];
  if (asks === "design" && a.design?.state) return "design";
  if (asks === "failure" && a.at_failure && !YES_NO.test(question.trim())) return "failure";
  if (asks === "equations" && a.equations && !(a.at_load && sameLoad(a.at_load.load, a.equations.load))) return "limit";
  const state = stateOf(report, 0, asks === "yielded" ? yieldedIn(question, report) : stateAsked(question))?.state;
  if (state && state === a.design?.state) return "design";
  return state && state === a.at_load ? "load" : state && state === a.at_failure ? "failure" : "limit";
}

/** Where a place is, in words: "at the middle of step 2 (12 mm)", "at 12.7 mm, in step 2". */
export function placeWords(place: { x: number; at?: number; step: number; fraction: number }, report: JointReport): string {
  const at = positionSaid(place, report), first = report.adhesives[0], ends = (first?.at_load ?? first?.at_limit ?? first?.at_failure)?.boundaries ?? [], steps = ends.length - 1;
  if (Math.abs(place.fraction - 0.5) < 1e-9 && steps === 1 || ![0, 0.5, 1].includes(place.fraction) && ends.length && Math.abs(place.x - Math.max(...ends.map((b) => b.x)) / 2) < 1e-9) return `at the middle of the bond (${at})`;
  if (place.fraction === 0) return `at the start of step ${place.step} (${at})`;
  if (place.fraction === 1) return `at the end of step ${place.step} (${at})`;
  if (Math.abs(place.fraction - 0.5) < 1e-9) return `at the middle of step ${place.step} (${at})`;
  return `at ${at}, in step ${place.step}`;
}

const sameLoad = (a: number, b: number): boolean => Math.abs(Math.abs(a) - Math.abs(b)) <= 1e-9 * Math.abs(b);
const NO_LOAD: JointSaid = { kind: "help", heading: "No load to answer at", lines: ["State the load, or the adhesive's shear strength, in the model tree."] };
const MOST = 1 - 1e-9; // two steps that pass the same load to the last bits pass the most together

/** A question at a place, answered from the engine's answer at that place (`report`, the joint worked with the place asked for): the
 * shear stress there, or each adherend's force when the question asks for the force, under the load stated or at the elastic limit. */
export const jointPlaceAnswer = (report: JointReport, question: string): JointSaid => withPeel(placeAnswer(report, question), report, question);
function placeAnswer(report: JointReport, question: string): JointSaid {
  // an adherend's force is asked for in many words: "the force in", "how much load is the strap carrying", "what has passed into the
  // skin"; a question that names the shear or the stress asks for that (amendment 11)
  const limit = stateAsked(question);
  const forces = /\bforces?\b|\bcarr(?:y|ies|ying|ied)\b|\btension\b|\bloads?\b|\bpass(?:ed|es)?\b|\btransferr?(?:ed|s)?\b|\bpull\b|\b(?:taken|takes|picked|picks)\s+up\b|\b(?:still|left|remain(?:s|ing)?)\s+in\b/i.test(withoutState(question))
    && !/\b(?:shear|stress(?:es|ed)?|tau)\b/i.test(question);
  const one = forces ? namedAdherend(report, question) : null;
  const several = report.adhesives.length > 1;
  const found = report.adhesives.map((_, i) => stateOf(report, i, limit));
  const first = found[0], place: JointPlaceAnswer | undefined = first?.state.places?.[0];
  if (!first || !place) return first ? { kind: "help", heading: "That place was not answered", lines: ["Ask again with the step, or a distance from the joint's start."] } : NO_LOAD;
  const inName = theName(adherendName(report, "load_in")), outName = theName(adherendName(report, "load_out"));
  const forceLine = (p: JointPlaceAnswer) => `${inName} ${shown(p.load_in_force)} ${force(report)}, ${outName} ${shown(p.load_out_force)} ${force(report)}`;
  const places = first.state.places ?? [];
  if (places.length > 1) {
    // several positions asked at once (amendment 12): each on its line, the quantity asked for at each, with every adhesive beside it
    const value = (p: JointPlaceAnswer) => !forces ? `${shown(Math.abs(p.shear))} ${stress(report)}`
      : one ? `${shown(one === "load_in" ? p.load_in_force : p.load_out_force)} ${force(report)}` : forceLine(p);
    const sameState = found.every((f) => f?.at === first.at);
    const lines = places.map((p, k) => `${capital(placeWords(p, report).replace(/^at (the )?/, ""))}: ` + (!several ? value(p)
      : report.adhesives.map((a, i) => `${adhesiveName(a, i)} ${found[i]?.state.places?.[k] ? value(found[i]!.state.places![k]) : "no load to answer at"}`).join(", ")));
    const what = !forces ? "The adhesive's shear stress" : one ? `${capital(one === "load_in" ? inName : outName)}'s force` : "Each adherend's force";
    return { kind: "answer", heading: `${what} at the ${places.length} places asked`, asks: "place",
      lines: [`${forces ? "Per unit width, " : ""}${several && !sameState ? "each adhesive at its own elastic limit" : first.at}, by hand.`, ...lines] };
  }
  const where = placeWords(place, report);
  if (several) {
    const each = report.adhesives.map((a, i) => {
      const p = found[i]?.state.places?.[0];
      return p ? `${adhesiveName(a, i)}: ${forces ? forceLine(p) : `${shown(Math.abs(p.shear))} ${stress(report)}`}, ${found[i]!.at}` : `${adhesiveName(a, i)}: no load to answer at`;
    });
    if (one) { // the one adherend asked of, with each adhesive
      const own = report.adhesives.map((a, i) => {
        const p = found[i]?.state.places?.[0];
        return p ? `${adhesiveName(a, i)}: ${shown(one === "load_in" ? p.load_in_force : p.load_out_force)} ${force(report)}, ${found[i]!.at}` : `${adhesiveName(a, i)}: no load to answer at`;
      });
      return { kind: "answer", heading: `${capital(one === "load_in" ? inName : outName)}'s force`, asks: "place", lines: [`${capital(where)}, per unit width, by hand.`, ...own] };
    }
    return { kind: "answer", heading: `${forces ? "Each adherend's force" : "The shear stress"} ${where}`, asks: "place", lines: each };
  }
  if (forces) {
    // the adherend asked of heads the answer with its force (criterion 1); with neither named, both stand under a plain heading
    // (the place in the first line: a heading stays short, criterion 8)
    const heading = one ? `${shown(one === "load_in" ? place.load_in_force : place.load_out_force)} ${force(report)} in ${one === "load_in" ? inName : outName}` : `Forces ${where}`;
    return { kind: "answer", heading, asks: "place",
      lines: [`${capital(inName)}: ${shown(place.load_in_force)} ${force(report)}`, `${capital(outName)}: ${shown(place.load_out_force)} ${force(report)}`,
        `${one ? `${capital(where)}, per` : "Per"} unit width, ${first.at}, by hand. The shear stress in the adhesive there is ${shown(Math.abs(place.shear))} ${stress(report)}.`] };
  }
  return { kind: "answer", heading: `${shown(Math.abs(place.shear))} ${stress(report)}, ${where}`, asks: "place",
    lines: [`The shear stress in the adhesive there, ${first.at}, by hand.`,
      ...(typeof place.along === "number" ? [`That is both loads together: ${shown(Math.abs(place.along))} ${stress(report)} along the joint and ${shown(Math.abs(place.across!))} ${stress(report)} across it.`] : []),
      `Each adherend's ${report.loading === "shear" ? "in-plane shear load" : "force"} there: ${forceLine(place)}.`] };
}

/** The one adherend a question names, by a word of its own name the other's does not hold ("the strap", "the skin") or as "load-in" /
 * "load-out"; null when it names neither or both. */
export function namedAdherend(report: JointReport, question: string): "load_in" | "load_out" | null {
  const tokens = (name: string) => new Set(name.toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length >= 3 && !/^(?:the|and|load|adherend)$/.test(w)));
  const asked = new Set(question.toLowerCase().split(/[^a-z0-9]+/));
  const names = { load_in: tokens(adherendName(report, "load_in")), load_out: tokens(adherendName(report, "load_out")) };
  const hit = (which: "load_in" | "load_out", other: "load_in" | "load_out") =>
    new RegExp(`\\bload[- ]?${which === "load_in" ? "in" : "out"}\\b`, "i").test(question) || [...names[which]].some((w) => !names[other].has(w) && asked.has(w));
  const a = hit("load_in", "load_out"), b = hit("load_out", "load_in");
  return a === b ? null : a ? "load_in" : "load_out";
}

/** A part's name in a sentence: "the titanium strap", "the load-in adherend". */
const theName = (name: string): string => (/^the\b/i.test(name) ? `the${name.slice(3)}` : `the ${name}`);
const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/** The step the bond's middle falls in and how far along it: half the steps' lengths, each stated in the joint's own unit. */
function middleOf(steps: unknown[]): JointPlace {
  const lengths = steps.map((step) => Number((step as { length?: unknown }).length) || 0);
  let left = lengths.reduce((sum, length) => sum + length, 0) / 2;
  for (const [k, length] of lengths.entries()) {
    if (length > 0 && left <= length) return { step: k + 1, fraction: left / length };
    left -= length;
  }
  return { step: 1, fraction: 0.5 };
}

/** The table to ask the engine with for a question at a place: the joint the page holds with that one place asked for. Null when the
 * question names no place. */
export function withPlaceAsked<T extends { stations?: { divisions?: number; at?: JointPlace[] }; steps: unknown[] }>(joint: T, question: string): T | null {
  const strict = jointPlaces(question, joint.steps.length);
  const places = strict.length ? strict : jointPlaces(question, joint.steps.length, true);
  return places.length ? { ...joint, stations: { ...(joint.stations ?? {}), at: places.map((place) => (place === MIDDLE ? middleOf(joint.steps) : place)) } } : null;
}

/** Whether a question of the largest stress is of an adherend's own, which the shear-lag answer does not give: a stress along it or in
 * its plies, or one "in" an adherend by its name (amendment 18). */
function asksAdherendStress(question: string, report: JointReport): boolean {
  const text = question.toLowerCase();
  if (!/\bstress(?:es)?\b/.test(text) || /\b(?:shear|tau|adhesive|bond\w*|glue)\b/.test(text)) return false;
  const words = [report.adherends.load_in, report.adherends.load_out].flatMap((name) => (name ?? "").toLowerCase().match(/[a-z]{4,}/g) ?? []).filter((w) => !["load", "left", "right", "with", "part"].includes(w));
  const asked = askedStress(text);
  return /\b(?:normal|axial|membrane|direct|tensile|compressive|bending)\s+stress/.test(text) || (!!asked && !!(asked.component || asked.plies || asked.angles))
    || new RegExp(`\\b(?:in|of|on|within|through)\\s+(?:the\\s+|each\\s+|either\\s+|both\\s+)?(?:[\\w-]+\\s+)?(?:${["adherends?", "laminates?", "pl(?:y|ies)", "skins?", "straps?", "doublers?", "titanium", "steel", "alumini?um", "metal", "composite", ...words].join("|")})\\b`).test(text);
}

/** The largest shear stress of one step, from the engine's values along it (amendment 18). */
function stepPeak(state: JointState, step: number): { x: number; shear: number; at?: number } | null {
  const from = state.boundaries[step - 1], to = state.boundaries[step];
  if (!from || !to) return null;
  const inside = state.curve.filter((p) => p.x >= from.x - 1e-9 && p.x <= to.x + 1e-9);
  if (!inside.length) return null;
  const top = inside.reduce((a, b) => (Math.abs(b.shear) > Math.abs(a.shear) ? b : a));
  // its position on the engineer's own axis, between the step's two ends
  return { ...top, ...(from.at !== undefined && to.at !== undefined ? { at: from.at + ((to.at - from.at) * (top.x - from.x)) / (to.x - from.x) } : {}) };
}

/** What an adhesive needs before it is worked past its elastic limit (amendment 21), said where a question asks for it. */
const AVERAGE = /\baverages?\b|\bmean\b|\buniform\b|\bconcentration\b|\bnominal\b/i;
const needsPlastic = (report: JointReport): string => `State ${report.adhesives.length > 1 ? "each adhesive's" : "the adhesive's"} plastic shear strain${report.adhesives.some((a) => a.elastic_limit_load === null) ? " and its shear strength" : ""}, the strain it takes past its elastic limit, and the load it fails at is worked out.`;

/** What the temperature change alone leaves unworked past the elastic limit (amendment 24). */
const PAST_FROM_CHANGE = "The temperature change alone takes the adhesive past its elastic limit, and what it does past that is not worked for the change and a load together.";
const pastFromChange = (report: JointReport): boolean => report.adhesives.every((a) => a.temperature?.past);
/** The report turned to the way a question asks in, where a temperature change gives each way its own limit (amendment 24): "how much
 * compression can it take?" on a joint worked in tension. The load stated acts the other way, so nothing is judged against it. */
function turned(report: JointReport, question: string): JointReport & { asked?: "tension" | "compression" } {
  if (!report.temperature) return report;
  const pushed = report.adhesives.some((a) => (a.at_load?.load ?? 0) < 0);
  const asks = /\bcompress\w*|\bpush(?:ed|es|ing)?\b/i.test(question), pulls = /\btens(?:ion|ile)\b|\bpull(?:ed|s|ing)?\b/i.test(question);
  if (asks === pulls) return report;
  if (asks === pushed) return { ...report, asked: asks ? "compression" : "tension" };
  const way = asks ? "compression" as const : "tension" as const, sign = asks ? -1 : 1;
  return { ...report, total: null, width: null, asked: way, adhesives: report.adhesives.map((a) => {
    const own = a.temperature?.[way];
    return { ...a, at_load: null, at_limit: null, at_failure: undefined, past_failure: null, reserve: null, failure_reserve: null, above_lowest: null, failure_above_lowest: undefined, transverse: undefined,
      ...(report.safety && typeof own?.limit === "number" ? { safety: { limit: { allows: own.limit / report.safety.factor }, ...(typeof own.failure === "number" && a.failure_load !== undefined ? { failure: { allows: own.failure / report.safety.factor } } : {}) } } : { safety: undefined }), // each way's own limit over the factor
      elastic_limit_load: typeof own?.limit === "number" ? sign * own.limit : null, ...(typeof own?.failure === "number" && a.failure_load !== undefined ? { failure_load: own.failure, failure_over_limit: undefined } : {}) };
  }) };
}

/** What a temperature change does to the adhesive (amendment 24): the limits each way where a load is asked, what they are without the
 * change where that is asked, else the stress the change leaves with no load on the joint. */
function temperatureAnswer(report: JointReport, question: string): JointSaid {
  const asks = "temperature" as const, several = report.adhesives.length > 1;
  if (!report.temperature) return { kind: "answer", heading: "No temperature change is stated for this joint", asks,
    lines: ["State the cure and the service temperatures, or the change itself, and both adherends' thermal expansion coefficients. The stress it leaves in the adhesive is then worked with the load's.", `${jointHeadline(report)}.`] };
  const a = report.adhesives[0], t = a.temperature!, unit = force(report), without = /\bwithout\b|\bif\s+(?:there\s+(?:were|was)\s+)?no\s+(?:temperature|cool|heat)/i.test(question);
  const failing = /\bfail|\bstrength\b/i.test(question) && typeof t.without.failure === "number", load = ASKS_LOAD.test(question.replace(/\b(?:no|any|before|without)\s+(?:any\s+|the\s+)?load\b/gi, " "));
  const ways = waysSaid(a, report, failing ? "failure" : "limit"), plain = failing ? t.without.failure! : t.without.limit;
  const heading = several ? "What the temperature change does to each adhesive"
    : without && load && plain !== null ? `${shown(plain)} ${unit} without the temperature change`
    : without && t.without.peak !== null ? `${shown(t.without.peak)} ${stress(report)} without the temperature change`
    : load && ways ? ways : `${shown(Math.abs(t.peak.value))} ${stress(report)} from the temperature change alone`;
  return { kind: "answer", heading, asks, lines: [...report.adhesives.flatMap((each, i) => [...(several ? [`${adhesiveName(each, i)}:`] : []), ...temperatureLines(each, report)]), TEMPERATURE_IS] };
}

/** A load the joint is found to carry, said short and never as a Yes: no answer here checks everything, and what it leaves out is the line under it (amendment 45). */
const carriesSaid = (holds: boolean, at: string): string => (holds ? `What is checked holds at ${at}` : `Nothing that is checked fails at ${at}`);
const CARRIES = /\b(?:hold|carry|carries|take|survive|withstand|stand|bear|safe|enough|ok(?:ay)?|without)\b/i;
const PUSHED = /\bcompress\w*|\bpush(?:ed|es|ing)?\b/i;
/** The load a question judges is past what breaks an adherend first: that leads, whatever word of the bond the question used (amendment 45). */
const breaksSooner = (report: JointReport, question: string): boolean => { const load = loadAsked(question, report).load;
  return YES_NO.test(question.trim()) && load !== undefined && report.adhesives.some((a) => typeof a.breaks?.load === "number" && a.breaks.first !== "adhesive" && over(load, a.breaks.load)); };
/** The load the adhesive fails at (amendment 21): that load first, or Yes or No where the question asks whether it fails at a load, then
 * the load beside the elastic limit and the load stated, and the lengths yielded at it. Where no plastic strain is stated, the elastic
 * limit is answered and what is missing said. */
function failureAnswer(report: JointReport & { asked?: string }, question: string): JointSaid {
  const asks = "failure" as const, unit = force(report);
  if (report.temperature && pastFromChange(report)) return { kind: "answer", heading: "The load it fails at is not worked out", asks, lines: [PAST_FROM_CHANGE, `${jointHeadline(report)}.`] };
  const worked = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => typeof a.failure_load === "number");
  const judged = loadAsked(question, report), load = judged.load;
  const at = load === undefined ? "" : `${loadSaid(report, load)}${judged.words ? `, ${judged.words}` : ""}`;
  const open = notChecked(report, PUSHED.test(question)); // said right under a load the adhesive is found to hold (amendment 45)
  const holds = CARRIES.test(question), yesNo = YES_NO.test(question.trim()) && load !== undefined;
  if (!worked.length) {
    const limit = inner("limit", report, question);
    // below every elastic limit the adhesive has not even yielded: that answers whether it fails there; past one, nothing here does
    const elastic = yesNo && report.adhesives.every((a) => a.elastic_limit_load !== null && !over(load, a.elastic_limit_load));
    // the load it first reaches its strength at is known, and said before what is missing for the one it fails at
    const [only] = report.adhesives, reaches = report.adhesives.length === 1 && only.elastic_limit_load !== null && !report.temperature ? `The adhesive reaches its shear strength at ${limitSaid(only, report)}` : "The load it fails at is not worked out";
    return { ...limit, asks, holds: elastic || undefined, heading: elastic ? carriesSaid(holds, at) : reaches,
      lines: [...(elastic ? [`${report.adhesives.length > 1 ? "Every adhesive" : "The adhesive"} stays elastic there. ${open}`] : []), ...(elastic ? [] : [needsPlastic(report)]), ...limit.lines, ...(elastic ? [needsPlastic(report)] : [])] };
  }
  const said = (a: JointReport["adhesives"][number]) => loadSaid(report, a.failure_load as number);
  const missing = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => typeof a.failure_load !== "number")
    .map(({ a, i }) => `${adhesiveName(a, i)}: no plastic strain stated, so the load it fails at is not worked out.`);
  const fail = load === undefined ? [] : worked.filter(({ a }) => over(load, a.failure_load as number));
  const judges = yesNo && !missing.length;
  const unlike = judged.unlike ? [`Not compared at ${judged.unlike}: give the load in ${unit} to compare it.`] : [];
  if (worked.length === 1 && !missing.length) {
    const a = worked[0].a, yields = load !== undefined && over(load, a.elastic_limit_load!) ? "yields but " : "";
    const ways = waysSaid(a, report, "failure"), eachWay = ways ? [`After the temperature change it fails at ${ways}.`] : [];
    const carries = carriesSaid(holds, at), under = judges && fail.length ? [] : [judges ? `The adhesive ${yields && "yields and "}holds in shear. ${open}` : open];
    if (!a.at_failure) return { kind: "answer", holds: judges && !fail.length || undefined, heading: judges ? (fail.length ? `${holds ? "No" : "Yes"}, the adhesive fails before ${at}` : carries)
      : `${said(a)}${report.asked ? ` in ${report.asked}` : ""}, the load the adhesive fails at`, asks, lines: [...unlike, ...under, ...eachWay, ...(report.bent ? [...failureLines(a, report), ...onWidth(report)] : [`Its elastic limit is ${waysSaid(a, report, "limit")}.`]), notAStrength(report)] }; // the way the load does not act
    const heading = !judges ? ways && !report.asked ? `It fails at ${ways}` : `${said(a)}${ways ? ` in ${report.asked}` : ""}, the load the adhesive fails at`
      : fail.length ? `${holds ? "No" : "Yes"}, the adhesive fails before ${at}` : carries;
    const zones = yieldedSaid(a.at_failure!, report);
    return { kind: "answer", holds: judges && !fail.length || undefined, heading, asks, lines: [...unlike, ...under, ...(judges ? [`It fails at ${said(a)}, by hand.`] : [`Where its shear strain reaches ${strainSaid(a.strains!.failure)}, ${peakPlace(a.at_failure!.peak_strain!, report)}, by hand.`]),
      ...failureLines(a, report), ...eachWay, ...(zones ? [`At that load it has ${zones}.`] : []), ...longBondLines(a, report, "failure"), ...designLines(a, report), ...onWidth(report), notAStrength(report)] };
  }
  const ranked = [...worked].sort((x, y) => (x.a.failure_load as number) - (y.a.failure_load as number));
  const low = ranked[0], high = ranked[ranked.length - 1];
  const which = ranked.length > 1 && WHICH.test(question) ? (HIGHER.test(question) ? high : LOWER.test(question) ? low : null) : null;
  const heading = which ? `${capital(adhesiveName(which.a, which.i))} fails at the ${which === high ? "highest" : "lowest"} load, ${said(which.a)}`
    : judges ? (fail.length ? `${holds ? "No" : "Yes"}, ${fail.map(({ a, i }) => adhesiveName(a, i)).join(" and ")} ${fail.length === 1 ? "fails" : "fail"} before ${at}` : carriesSaid(holds, at))
    : "The load each adhesive fails at";
  const more = ranked.length > 1 ? high.a.failure_above_lowest : undefined;
  return { kind: "answer", holds: judges && !fail.length && !which || undefined, heading, asks, lines: [...unlike, ...(judges && fail.length ? [] : [judges ? `Every adhesive holds in shear. ${open}` : open]),
    ...worked.map(({ a, i }) => `${adhesiveName(a, i)}: ${said(a)}, ${a.failure_over_limit ? `${shown(a.failure_over_limit.factor)} times ` : "beside "}its elastic limit, ${shown(Math.abs(a.elastic_limit_load!))} ${unit}${a.failure_reserve ? `, ${shown(a.failure_reserve.factor)} times the load stated` : ""}.`), ...missing,
    ...(more && more.above > 0 ? [`${adhesiveName(high.a, high.i)}'s is ${shown(more.percent)} % above ${adhesiveName(low.a, low.i)}'s (${shown(more.above)} ${unit} more).`] : []),
    ...onWidth(report), notAStrength(report)] };
}

/** What a lap of one step carries however long its overlap (ADR-0238), at its adhesive's failure or at the strain asked for. */
function longBondLines(a: JointReport["adhesives"][number], report: JointReport, at: "failure" | "design"): string[] {
  const most = a.long_bond?.[at];
  return typeof most === "number" ? [`However long the overlap, ${at === "failure" ? "the bond carries" : "it is brought to that strain by"} ${loadSaid(report, most)}${at === "failure" ? " at most" : " or less"}.`] : [];
}
/** What a strain asked for is, as a share of the plastic one where it is past the elastic. */
const designStrain = (d: NonNullable<JointReport["adhesives"][number]["design"]>): string => (d.share !== null && d.share > 0 && d.share < 1 - 1e-9 ? `its elastic strain, ${strainSaid(d.elastic)}, and ${shown(100 * d.share, 3)} % of its plastic one`
  : d.strain < d.elastic * (1 - 1e-9) ? `below its elastic strain, ${strainSaid(d.elastic)}` : d.share !== null && d.share >= 1 - 1e-9 ? "the strain it fails at" : `past its elastic strain, ${strainSaid(d.elastic)}`);
/** The load at a strain asked for, under the answer to what it fails at. */
const designLines = (a: JointReport["adhesives"][number], report: JointReport): string[] => (typeof a.design?.load === "number" ? [`At ${loadSaid(report, a.design.load)} its shear strain is ${strainSaid(a.design.strain)}, ${designStrain(a.design)}.`] : []);

/** The load that brings the adhesive to a shear strain asked for (ADR-0238), beside its elastic limit, the load stated and the load it fails at. */
function designAnswer(report: JointReport): JointSaid {
  const asks = "design" as const, worked = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => a.design), several = report.adhesives.length > 1;
  if (!worked.length) return { kind: "answer", heading: "No shear strain is stated to find the load at", asks,
    lines: ["State the shear strain, or the share of the plastic strain past its elastic one, and the load that brings the adhesive to it is worked out.", `${jointHeadline(report)}.`] };
  const why = report.loading === "both" ? "Two loads act at once, and past the elastic limit they are not worked together." : "The temperature change is not worked past the elastic limit together with a load.";
  const lines = ({ a }: typeof worked[number]): string[] => {
    const d = a.design!, zones = d.state && yieldedSaid(d.state, report);
    if (typeof d.load !== "number") return [why];
    return [`That strain is ${designStrain(d)}.`, ...(d.over_limit && d.over_limit.factor > 1 ? [`The load is ${shown(d.over_limit.factor)} times its elastic limit, ${limitSaid(a, report)}.`] : []),
      ...(d.reserve ? [`It is ${shown(d.reserve.factor)} times the load stated.`] : []), ...(zones ? [`At that load it has ${zones}.`] : []), ...longBondLines(a, report, "design"),
      ...(typeof a.failure_load === "number" ? [`It fails at ${loadSaid(report, a.failure_load)}, where its shear strain is ${strainSaid(a.strains!.failure)}.`] : [])];
  };
  const said = ({ a }: typeof worked[number]) => (typeof a.design!.load === "number" ? `${loadSaid(report, a.design!.load)}, where its shear strain reaches ${strainSaid(a.design!.strain)}` : "not worked out");
  if (!several) return { kind: "answer", heading: typeof worked[0].a.design!.load === "number" ? said(worked[0]) : "The load at that strain is not worked out", asks, lines: [...lines(worked[0]), ...onWidth(report), notAStrength(report)] };
  return { kind: "answer", heading: "The load at the strain asked for, with each adhesive", asks, lines: [...worked.flatMap((w) => [`${adhesiveName(w.a, w.i)}: ${said(w)}.`, ...lines(w).slice(0, 2)]), ...onWidth(report), notAStrength(report)] };
}

/** The equations the step loads are solved from (ADR-0238), in words beside the matrix the card sets: the loads they give, each step's λ and C. */
function equationsAnswer(report: JointReport): JointSaid {
  const asks = "equations" as const, worked = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => a.equations), several = report.adhesives.length > 1;
  if (!worked.length) return { kind: "answer", heading: "The steps' equations are not worked here", asks,
    lines: [report.loading === "both" ? "Two loads act at once, and each has equations of its own: ask with one of them." : "State the load, or the adhesive's shear strength to work them at its elastic limit.", `${jointHeadline(report)}.`] };
  const out = adherendSaid(report, "load_out"), length = unitText(report.units.length), list = (values: number[]) => { const each = values.map((v) => shown(v)); return each.length > 1 ? `${each.slice(0, -1).join(", ")} and ${each[each.length - 1]}` : each[0]; };
  const lines = ({ a }: typeof worked[number]): string[] => {
    const e = a.equations!, one = e.constants.length === 1, at = a.at_load && sameLoad(a.at_load.load, e.load) ? `at ${loadSaid(report, e.load)}` : `at its elastic limit, ${loadSaid(report, e.load)}`;
    return [`${one ? "" : `Solved ${at}, `}${one ? `Worked ${at}, ` : ""}by hand.`,
      one ? `λ is ${shown(e.constants[0].lambda)} per ${length}, and C, what ${out} would carry far from the ends of a long bond, is ${shown(e.constants[0].long_load)} ${force(report)}.`
        : `λ of steps 1 to ${e.constants.length}: ${list(e.constants.map((c) => c.lambda))} per ${length}. C, what ${out} would carry far from the ends of a long step: ${list(e.constants.map((c) => c.long_load))} ${force(report)}.`,
      ...(one ? ["With one step there is no place where steps meet, so there is nothing to solve: the loads at its two ends are the known ones."] : ["Each equation says that the adhesive's shear stress is the same from both steps where they meet."])];
  };
  const inner = (e: NonNullable<JointReport["adhesives"][number]["equations"]>) => e.loads.slice(1, -1);
  const { a } = worked[0], e = a.equations!, few = inner(e).length <= 4;
  const heading = several ? "The step loads and their equations, with each adhesive" : !inner(e).length ? `λ is ${shown(e.constants[0].lambda)} per ${length}, with one step`
    : `${few ? `${list(inner(e))} ${force(report)}` : `From ${shown(inner(e)[0])} to ${shown(inner(e).at(-1)!)} ${force(report)}`} in ${out}, where the steps meet`;
  return { kind: "answer", heading, asks, lines: worked.flatMap((w) => [...(several ? [`${adhesiveName(w.a, w.i)}${inner(w.a.equations!).length ? `: ${list(inner(w.a.equations!))} ${force(report)} in ${out}, where the steps meet` : ""}.`] : []), ...lines(w)]) };
}

const PART_ASKED = /\b(?:fraction|per\s?cent(?:age)?|proportion|efficiency|share|what part|how much of)\b|%/i;
/** The load the joint is expected to fail at and what breaks first (amendment 28): that first, or Yes or No where the question asks of a load,
 * then each adherend's own load, the adhesive's, and what is not checked. With no adherend's strength stated, the adhesive's failure is
 * answered and what is missing said. */
function breaksAnswer(report: JointReport, question: string): JointSaid {
  const asks = "breaks" as const, several = report.adhesives.length > 1;
  if (!report.adhesives.some((a) => a.breaks)) {
    const bond = inner("failure", report, question);
    return { ...bond, asks, heading: "Not worked out: no adherend's strength is stated",
      lines: ["State each adherend's strength along the joint, in tension or in compression as it is loaded, or a laminate's layup with its ply's moduli and strengths, and the load that breaks it is worked out beside the adhesive's.", ...(report.adhesives.some((a) => typeof a.failure_load === "number") && !several ? [`The adhesive fails at ${loadSaid(report, report.adhesives[0].failure_load!)}.`] : []), ...bond.lines] };
  }
  const judged = loadAsked(question, report), load = judged.load, first = report.adhesives[0];
  const way = first.breaks!.direction, asksPush = /\bcompress\w*|\bpush(?:ed|es|ing)?\b/i.test(question), asksPull = /\btens(?:ion|ile)\b|\bpull(?:ed|s|ing)?\b/i.test(question);
  const other = asksPush !== asksPull && asksPush !== (way === "compression"); // the strengths and a temperature change are not alike both ways
  const lines = [...(judged.unlike ? [`Not compared at ${judged.unlike}: give the load in ${force(report)} to compare it.`] : []),
    ...(other ? [`This is for a load in ${way}. State the load in ${asksPush ? "compression" : "tension"} to work the other way.`] : []),
    ...report.adhesives.flatMap((a, i) => [...(several ? [`${adhesiveName(a, i)}:`] : []), ...breakLines(a, report)]), ...onWidth(report), breaksLeaveOut(report)];
  const found = report.adhesives.every((a) => a.breaks!.first), at = load === undefined ? "" : `${loadSaid(report, load)}${judged.words ? `, ${judged.words}` : ""}`;
  if (found && !other && YES_NO.test(question.trim()) && load !== undefined) {
    const past = report.adhesives.filter((a) => over(load, a.breaks!.load!));
    // what is not checked, peel always among it, may fail sooner: said first, and never "nothing fails" (amendment 45)
    return { kind: "answer", asks, holds: !past.length || undefined, lines: past.length ? lines : [notChecked(report, asksPush), ...lines], heading: past.length ? several ? `With ${past.map((a) => adhesiveName(a, report.adhesives.indexOf(a))).join(" and ")} the joint ${past.every((a) => firstIsPly(a.breaks)) ? "starts to fail" : "fails"} before ${at}` : `The joint ${failSaid(first.breaks) === "fail" ? "fails" : "starts to fail"} before ${at}`
      : `Nothing that is checked fails at ${at}` };
  }
  if (several) return { kind: "answer", heading: "What fails first with each adhesive", asks, lines };
  // "what fraction of the plate's strength does the bond recover?", "the joint's efficiency": that part first
  const part = PART_ASKED.test(question) ? bondHolds(first, report, first.breaks!.adherends?.load_in.checked ? "load_in" : "load_out") : null;
  if (part) return { kind: "answer", heading: part, asks, lines: lines.filter((line) => line !== `${part}.`) };
  return { kind: "answer", heading: found ? `${expectedSaid(first, report)}, where ${whatFirst(first.breaks!, report)}`
    : first.breaks!.missing.includes("plastic_strain") ? `The adhesive reaches its shear strength first, at ${limitSaid(first, report)}` : "The load it is expected to fail at is not worked out", asks, lines };
}

/** What the adhesive does past its elastic limit under two loads at once is not worked (amendment 22): said, with what each alone fails
 * at where that is, and the elastic limit under both. */
function pastBoth(report: JointReport, asks: JointQuestion, question: string): JointSaid {
  const each = report.adhesives.flatMap((a, i) => {
    const alone = a.interaction?.alone, name = report.adhesives.length > 1 ? `${adhesiveName(a, i)}: a` : "A";
    return typeof alone?.load.failure === "number" && typeof alone.shear.failure === "number"
      ? [`${name}lone, the adhesive fails at ${shown(alone.load.failure)} ${force(report)} along the joint, and at ${shown(alone.shear.failure)} ${force(report)} of in-plane shear.`] : [];
  });
  return { kind: "answer", heading: "Past the elastic limit, two loads at once are not worked", asks, lines: [...each, ...inner("limit", report, withoutState(question)).lines] };
}

const MARGIN_OF_SAFETY = /\bmargins?\b/i;
/** "The margin of safety is 0.574 with no factor of safety applied.", the elastic limit over the load less 1, and with the factor stated where there is one
 * (amendment 50); null with no load or no limit. */
const marginSaid = (a: JointReport["adhesives"][number], factor?: number): string | null => (typeof a.reserve?.margin === "number" ? `The margin of safety against the elastic limit is ${factor && a.safety?.limit?.margin !== undefined ? `${shown(a.safety.limit.margin, 3)}${withFactor(factor)}, and ` : ""}${shown(a.reserve.margin, 3)}${NO_FACTOR_SAID}.` : null);
/** The one load whose limit is asked for with none of the other: "the Nx limit with no shear", "in tension alone". */
function aloneAsked(question: string): "load" | "shear" | null {
  const shear = "(?:in-plane\\s+)?(?:shear|nxy)(?:\\s+(?:load|flow))?", load = "(?:tension|compression|axial(?:\\s+load)?|pull|nx)";
  const none = (of: string) => new RegExp(`\\b(?:no|zero|without(?:\\s+(?:any|the))?)\\s+${of}\\b`, "i"), only = (of: string) => new RegExp(`\\b${of}\\s+(?:alone|only|on\\s+its\\s+own|by\\s+itself)\\b`, "i");
  if (/\bheld\b|\bwith\s+(?:the\s+)?\w+\s+at\b/i.test(question)) return null;
  const isLoad = none(shear).test(question) || only(load).test(question), isShear = none(load).test(question) || only(shear).test(question);
  return isLoad === isShear ? null : isLoad ? "load" : "shear";
}

/** How the load along the joint and the shear load in its plane limit each other (amendment 22): the limit asked for heads the answer
 * where one load is held, then every limit, each with the end that yields first. */
function combinedAnswer(report: JointReport, question: string): JointSaid {
  const asks = "combined" as const, unit = force(report);
  const worked = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => a.interaction);
  if (!worked.length) return { kind: "answer", heading: "The two loads are not worked together for this joint", asks,
    lines: ["State both adherends' modulus and in-plane shear modulus, and the adhesive's shear strength: the shear load's elastic limit is then worked beside the load along the joint's.", `${jointHeadline(report)}.`] };
  if (report.adhesives.length > 1) return { kind: "answer", heading: "The elastic limits of each adhesive under the two loads", asks,
    lines: [...worked.flatMap(({ a, i }) => [`${adhesiveName(a, i)}:`, ...combinedLines(a, report)]), COMBINED_IS] };
  const a = worked[0].a, { alone, held } = a.interaction!, rows = held.some((row) => row.from === "held") ? held.filter((row) => row.from === "held") : [];
  const yesNo = YES_NO.test(question.trim()) && report.loading === "both" && a.reserve;
  const one = aloneAsked(question), stressAsked = PEAK.test(question) ? combinedStress(a, report) : null;
  // several loads held: the limit left beside each, in the order asked
  const each = (list: typeof rows) => (list.every((row) => row.held === list[0].held) ? `${list[0].held === "load" ? "In-plane shear left" : "Load along the joint left"}: ${list.map((row) => `${row.limit === null ? "none" : `${shown(row.limit)} ${unit}`} at ${shown(Math.abs(row.value))}`).join(", ")}` : "The elastic limit in each case");
  const margin = MARGIN_OF_SAFETY.test(question) ? marginSaid(a, report.safety?.factor) : null, stressed = combinedStress(a, report);
  const named = loadAsked(question, report), judged = named.load !== undefined && a.elastic_limit_load !== null ? !over(named.load, a.elastic_limit_load) : a.reserve ? a.reserve.factor >= 1 && !report.safety : false;
  const heading = yesNo ? `${judged ? "Yes, it stays elastic under" : "No, it is not elastic under"} both loads${named.words ? `, ${named.words.replace(/^.* with /, "with ")}` : ""}`
    : rows.length === 1 && rows[0].limit !== null ? `${shown(rows[0].limit)} ${unit} ${rows[0].held === "load" ? "of in-plane shear" : "along the joint"}, with ${shown(rows[0].value)} ${unit} held`
    : one ? `${shown(alone[one].limit)} ${unit} ${one === "load" ? "along the joint" : "of in-plane shear"} alone, the elastic limit`
    : rows.length ? each(rows)
    : stressAsked ? stressAsked.lead
    : report.loading === "both" && a.reserve ? `Both loads reach the elastic limit at ${shown(a.reserve.factor)} times the loads stated`
    : `${shown(alone.shear.limit)} ${unit} of in-plane shear alone, the elastic limit`;
  return { kind: "answer", holds: Boolean(yesNo) && judged || undefined, heading, asks, lines: [...(stressed && !stressAsked ? [`${stressed.lead}.`] : []), ...(stressed ? [stressed.parts] : []), ...(margin ? [margin] : []), ...combinedLines(a, report), COMBINED_IS] };
}

const ASKS_LOAD = /\b(?:limits?|loads?|carr(?:y|ies)|fails?|failure|strength|capacity|hold)\b/i, ASKS_RATIO = /\bratio\b|\bcompar\w*|\bversus\b|\bover\s+(?:the\s+)?volkersen\b/i;
/** What the adherends' shear through their thickness changes (amendment 23): the two loads side by side where a load is asked, else how far
 * the largest stress falls, then the answer with it, without it and with the other share in use, and what the two bound. */
function transverseAnswer(report: JointReport, question: string): JointSaid {
  const asks = "transverse" as const, worked = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => a.transverse);
  if (!worked.length) return { kind: "answer", heading: "The adherends do not shear through their thickness here", asks,
    lines: ["State both adherends' transverse shear moduli, and the answer is worked with that shear and beside it without. It lowers the adhesive's largest stress, most for a thin bond.", `${jointHeadline(report)}.`] };
  const several = report.adhesives.length > 1, t = worked[0].a.transverse!, unit = force(report);
  const load = !ASKS_LOAD.test(question) || ASKS_RATIO.test(question) || report.loading === "both" ? null : typeof t.with.failure === "number" && /\bfail|\bstrength\b/i.test(question)
    ? [t.with.failure, t.without.failure!] : t.with.limit === null ? null : [t.with.limit, t.without.limit!];
  const heading = several ? "Each adhesive with the adherends' shear and without it" : load ? `${shown(load[0])} ${unit} with it, ${shown(load[1])} ${unit} without`
    : t.with.ratio === null ? "With the adherends' shear and without it" : `The largest stress falls to ${shown(t.with.ratio)} of what it was${lowerSaid(t)}`;
  return { kind: "answer", heading, asks, lines: [...worked.flatMap(({ a, i }) => [...(several ? [`${adhesiveName(a, i)}:`] : []), ...transverseLines(a, report)]), THROUGH_BOUNDS] };
}

/** The answer against the bondline's thickness (amendment 23), over the range the joint states: what is asked at its two ends, then five of
 * the thicknesses worked. */
function bondlineAnswer(report: JointReport, question: string): JointSaid {
  const asks = "bondline" as const, length = unitText(report.units.length), several = report.adhesives.length > 1;
  if (!report.adhesives.some((a) => a.bondline)) return { kind: "answer", heading: "One bondline thickness is worked for this joint", asks,
    lines: ["State the thinnest and the thickest bondline, such as “work it from 0.05 to 1 mm of bondline”, and each adhesive is worked over that range.", `${jointHeadline(report)}.`] };
  const rows = report.adhesives[0].bondline!, ends = [rows[0], rows[rows.length - 1]];
  const ratio = asksBondlineRatio(report, question);
  const failure = ends.every((r) => typeof r.failure === "number") && /\bfail|\bstrength\b/i.test(question);
  const value = ratio ? (r: typeof rows[number]) => shown(r.ratio!) : failure ? (r: typeof rows[number]) => `${shown(r.failure!)} ${force(report)}`
    : ends.every((r) => r.peak !== null) && (!ASKS_LOAD.test(question) || ends[0].limit === null) ? (r: typeof rows[number]) => `${shown(r.peak!)} ${stress(report)}` : (r: typeof rows[number]) => `${shown(r.limit!)} ${force(report)}`;
  return { kind: "answer", heading: several ? "Each adhesive over the range of bondline thicknesses" : `${value(ends[0])} at ${shown(ends[0].thickness)} ${length}, ${value(ends[1])} at ${shown(ends[1].thickness)} ${length}`, asks,
    lines: [...report.adhesives.flatMap((a, i) => [...(several ? [`${adhesiveName(a, i)}:`] : []), ...thicknessesSaid(a.bondline ?? []).map((row) => `${thicknessLine(row, report)}.`)]),
      ...(rows[0].without ? [THROUGH_BOUNDS] : []), ...(ends[0].limit === null ? [] : [NOT_A_STRENGTH])] };
}

/** How much of the adhesive has yielded and its shear strain (amendment 21), under the load stated, or at the load it fails at when the
 * question asks there or no load is stated. */
function yieldedAnswer(report: JointReport, question: string): JointSaid {
  const asks = "yielded" as const, length = unitText(report.units.length);
  const worked = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => a.strains);
  if (!worked.length) return { kind: "answer", heading: "Yielding is not worked out for this joint", asks, lines: [report.temperature && pastFromChange(report) ? PAST_FROM_CHANGE : needsPlastic(report), `${jointHeadline(report)}.`] };
  const asked = yieldedIn(question, report);
  const strains = /\bstrains?\b/i.test(question) && !/\byield|\bplastic\s+(?:zone|region|length)/i.test(withoutState(question));
  const parts = worked.map(({ a, i }) => {
    const found = stateOf(report, i, asked)!, zones = found.state.yielded ?? [], peak = found.state.peak_strain!;
    const most = `The largest shear strain is ${strainSaid(peak.value)}, ${peakPlace(peak, report)}: it yields at ${strainSaid(a.strains!.elastic)} and fails at ${strainSaid(a.strains!.failure)}.`;
    const equal = zones.length === 2 && shown(zones[0].length) === shown(zones[1].length);
    const heading = !zones.length ? `nothing has yielded ${found.at}` : equal ? `${shown(zones[0].length)} ${length} at each end has yielded`
      : `${shown(yieldedLength(found.state))} of the ${shown(report.length)} ${length} has yielded`;
    const then = !zones.length && a.at_failure && asked === null ? yieldedSaid(a.at_failure, report) : null; // where a plastic zone is, when there is none yet
    const lengths = zones.length ? `${capital(found.at)}${found.at.includes(",") ? "," : ""} it has ${yieldedSaid(found.state, report)}.` : then ? `At the load it fails at, ${shown(a.failure_load as number)} ${force(report)}, it has ${then}.` : null;
    return { i, at: found.at, heading, most, place: peakPlace(peak, report), value: strainSaid(peak.value), lines: strains ? [`${capital(found.at)}, by hand.`, most] : [...(lengths ? [lengths] : []), most] };
  });
  if (parts.length === 1 && report.adhesives.length === 1) {
    return { kind: "answer", heading: strains ? `${parts[0].value}, the largest shear strain` : capital(parts[0].heading), asks, lines: parts[0].lines };
  }
  const rest = report.adhesives.map((a, i) => ({ a, i })).filter(({ a }) => !a.strains).map(({ a, i }) => `${adhesiveName(a, i)}: no plastic strain stated, so its yielding is not worked out.`);
  return { kind: "answer", heading: strains ? "The largest shear strain of each adhesive" : "How much of each adhesive has yielded", asks,
    lines: [...parts.map((p) => {
      const a = report.adhesives[p.i], name = adhesiveName(a, p.i);
      if (!strains) return `${name}: ${p.heading}${p.heading.endsWith(p.at) ? "" : `, ${p.at}`}. ${p.most}`;
      return `${name}: ${p.value} ${p.place}, ${p.at}; it yields at ${strainSaid(a.strains!.elastic)} and fails at ${strainSaid(a.strains!.failure)}.`;
    }), ...rest] };
}

/** What of the largest stress the temperature change gives and what the load, where both act and it is at a step's end (amendment 24). */
function changePart(report: JointReport, state: JointState): string[] {
  const b = loadStated(report) === undefined || state !== report.adhesives[0].at_load ? undefined : report.adhesives[0].temperature?.boundaries.find((each) => Math.abs(each.x - state.peak_shear.x) < 1e-9);
  return b && state.yielded === undefined ? [`${shown(b.temperature)} ${stress(report)} of it is from the temperature change and ${shown(b.load)} ${stress(report)} from the load.`] : [];
}

/** A question of what the bond passes into a doubler, or the doubler takes (amendment 40). */
const PASSED = /\b(?:pass(?:es|ed|ing)?|transfer(?:s|red|ring)?|hand(?:s|ed)?\s+over|shed(?:s|ding)?|go(?:es)?|put)\b|\b(?:into|in|by|through)\s+(?:the\s+|each\s+)?doublers?\b|\bdoublers?\s+(?:\w+\s+)?(?:carr(?:y|ies)|takes?|picks?\s+up)\b/i;
/** What a doubler's bond passes, first where the question asks it and under the answer to any other (amendment 40). */
function withDoubler(said: JointSaid, report: JointReport, question: string): JointSaid {
  if (said.kind !== "answer" || !said.asks || !["peak", "limit", "failure", "breaks", "forces", "steps", "whole"].includes(said.asks)) return said;
  const several = report.adhesives.length > 1, lines = report.adhesives.flatMap((a, i) => [...(several ? [`${adhesiveName(a, i)}:`] : []), ...doublerLines(a, report)]);
  const a = report.adhesives[0], row = a.breaks?.adherends?.load_in, into = doublerSaid(report);
  // what the bond passes stands right under what was asked, but for the line the card's own first words already say
  const under = (first: string[], left: string[]) => [...first, ...left.slice(0, 1), ...lines.filter((line) => said.asks !== "peak" || !line.startsWith("The shear stress is as large")), ...left.slice(1)];
  if (several || !(said.asks === "steps" || PASSED.test(question))) return { ...said, lines: under([], said.lines) };
  const at = stateAsked(question), breaking = said.asks === "breaks" && typeof row?.doubler_load === "number";
  const state = said.asks === "failure" ? a.at_failure : said.asks === "limit" ? a.at_limit : stateOf(report, 0, at)?.state;
  const heading = breaking ? `${shown(row.doubler_load!)} ${force(report)} into ${into}, when ${adherendSaid(report, "load_in")} breaks`
    : !state?.doubler_load ? null : said.asks === "failure" ? `${takenSaid(state, report)}, the most the bond can pass into ${into}`
    : `${takenSaid(state, report)} into ${into}, ${said.asks === "limit" ? "at the elastic limit" : stateOf(report, 0, at)!.at}`;
  const spoken = heading?.split(" ")[0];
  return heading ? { ...said, heading, lines: under(said.asks === "steps" ? [] : [`${capital(said.heading)}.`], said.lines).filter((line) => !lines.includes(line) || !line.includes(` ${spoken} `)) } : { ...said, lines: under([], said.lines) };
}

/** What a stress is, where it is a value of the joint and none the question holds it to: a modulus, a peel, a part's or a ply's strength. */
const A_VALUE = /\b(?:modul\w*|stiffness|[EG]\d{0,2}|peel(?:\s+(?:strength|stress))?|F\d\d?[tc]?|(?:strength|yield(?:\s+stress)?)(?:\s+(?:in|under)\s+(?:tension|compression|shear))?)\s*(?:is|are|was|of|=|:|at)?\s*$/i;
const THEN_A_VALUE = /^\S+\s*[a-z]+(?:\/in2)?\s+(?:(?:shear|tensile|tension|compressive|compression|yield|peel|young['’]?s?|elastic|in)\s+)*(?:modulus|strength)\b/i;
/** Whether it asks when the joint fails, which is answered at the joint's own strengths whatever else it names. */
const ASKS_FAILURE = /\bfail(?:s|ed|ing|ure)?\b|\bbreak(?:s|ing)?\b|\bultimate\b|\bburst\w*/i;
const COUNT = String.raw`(?:\d[\d.,/]*|an?|one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|half)`;
/** The numbers of a question that are read, or that hold no stress to a limit: a multiple of the load, a factor of safety, a place, a size or
 * a count of the joint, a material's own name, and a unit asked for. What is left beside a stress is a limit nobody read. */
const PLACED_NUMBERS = [
  new RegExp(String.raw`\b${COUNT}\s*(?:%|per\s?cent|times|x|×)?\s+(?:(?:more|higher|less|lower|extra|additional|of|the|its|this|that|my|our|stated|given|present|current|applied|same|limit|design|working|as|much)\s+)*(?:loads?|loading|forces?|pull|push|tension|compression)\b`, "gi"),
  /\b(?:the\s+)?(?:loads?|force)\s+(?:is\s+|were\s+|was\s+)?(?:doubled|halved|tripled)\b|\b(?:twice|double|half|triple)\s+(?:(?:the|this|that|its|my|our|stated|present|current|applied|limit|design)\s+)*(?:load|force|pull|push|tension|overlap|length|width|thickness|bond\s?line|adhesive\s+thickness)\b/gi,
  /\b(?:safety\s+factor|factor\s+of\s+safety|f\.?o\.?s\.?|sf)\s*(?:of|is|=|:|at)?\s*\d[\d.]*|\d[\d.]*\s+(?:safety\s+factor|factor\s+of\s+safety)\b/gi,
  /\b(?:steps?|stations?|cases?|joints?|adhesives?|ply|plies|rows?|parts?|options?|numbers?|no\.)\s*\d+\b/gi, new RegExp(String.raw`\b${COUNT}\s+(?:steps?|plies|laps?|bonds?|adhesives|joints|adherends|sides?|ends?|sheets|plates|parts|loads|layers)\b`, "gi"),
  /(?<![\w.])[-−]?\d[\d.,]*(?:e[-+]?\d+)?\s*(?:mm|cm|µm|um|m|in(?:ch(?:es)?)?|mils?|thou|["″]|°\s*[CF]?|deg(?:rees?)?(?:\s+[CF])?|[CFK])(?![\w/])/g,
  /\b[A-Z][\w/]*\d[\w/-]*\b|\b(?!MPa|I)[A-Z]{1,6}[\s-]+\d+\w*(?:-\w+)?\b|\b(?:Hysol|Redux|Araldite|Loctite|Cytec|Hexcel)\s+[\w/-]+|\b\d{3,4}(?:-T\d+)?\b(?!\s*(?:%|per))/g,
  /\bstrains?\s*(?:of|is|=|reaches|:|at)?\s*\d[\d.]*\s*%?|\bPoisson\S*\s+ratios?\s*(?:of|is|=|:)?\s*[\d.]*\d|\bhalf[\s-]inch\b|\d[\d.]*\s*(?:%|per\s?cent)\s+of\s+what\b/gi,
  /\bin\s+(?:[kMG]?Pa|[pk]si|N\/mm(?:2|²|\^2))\b/gi, /\b(?:what|which)\s*(?:%|per\s?cent\w*|fraction|part|share)(?:age)?/gi,
];
/** A number or a share, in digits or in words, and a unit of stress however its number is written. */
const A_NUMBER_LEFT = /(?<![\w])[\d.]*\d|%|\bper\s?cents?\b|\b(?:half|halves|thirds|quarters?|fourths|fifths?|sixths|eighths|tenths?|twice|double)\b|\b(?:an?|one)[\s-]+(?:third|fifth|sixth|eighth|tenth)\b|\b(?:MPa|kPa|[pk]si|(?:mega|kilo)?pascals?)\b|\bN\/mm(?:2|²|\^2)/i;
const OF_A_STRESS = /\bstress\w*|\bstrengths?\b|\ballowables?\b|\butili[sz]\w*|\bused\b|\breserve\b|\bspare\b|\bmargin\b|\b(?:[MG]?Pa|kPa|[pk]si|pascals?|megapascals?)\b|\bN\/mm(?:2|²|\^2)/i;
const HELD_TO = /\b(?:under|below|within|beneath|exceed\w*|over|above|past|beyond|reach\w*|stays?|staying|keep\w*|held|hold\w*|limit(?:ed)?\s+to|at\s+most|(?:less|more|lower|higher)\s+than|up\s+to|gets?\s+to|hits?|sees?|at)\b/i;

/** The sentences that ask, or that set what must hold; one that states the joint ("the film is 0.2 mm thick and yields at 38 MPa") sets no limit. */
const SETS_A_LIMIT = /\?\s*$|^\s*(?:what|which|how|where|when|does|do|is|are|will|would|can|could|find|give|tell|work\s+out|calculate|compute|determine|estimate)\b|\b(?:must|should|shall|may\s+(?:not|only)|cannot|can['’]t|want|need|keep\w*|stays?|never|no\s+more\s+than|not\s+(?:exceed|pass)|at\s+most|limit(?:ed)?\s+to|only)\b/i;
const asking = (question: string): string => { const all = question.split(/(?<=[.?!;])\s+(?=[A-Z("“'])/), kept = all.filter((sentence) => SETS_A_LIMIT.test(sentence)); return kept.length ? kept.join(" ") : question; };

/** The limit a question sets for a stress that is not a strength of the answer: the stress as written ("20 MPa" where the adhesive takes 30),
 * or `true` where a number or a share is left beside the stress that nothing here reads ("2/3 of its strength", "sixty percent", "twenty MPa").
 * Of two loads at once a bare share is one load's ("if Nx sits at 40 %"), so there it needs a stress or a strength beside it. */
function otherStress(message: string, report: JointReport, twoLoads: boolean): string | true | null {
  const question = asking(message);
  const unit = unitOfLoad(report.units.stress), own = report.adhesives.flatMap((a) => [a.at_limit?.peak_shear.value, ...(["load_in", "load_out"] as const).map((side) => a.breaks?.adherends?.[side]?.strength)]).filter((v): v is number => typeof v === "number").map(Math.abs);
  let left = question, chosen: string | null = null;
  for (const q of quantitiesIn(question).reverse()) {
    const pressure = q.dimension === "pressure", value = pressure && (/^(?:GPa|Msi)$/.test(q.unit) || A_VALUE.test(question.slice(0, q.at)) || THEN_A_VALUE.test(question.slice(q.at)) || (!!unit && own.some((v) => Math.abs(q.base / unit[2] / v - 1) < 0.005)));
    if (pressure && !value) chosen = q.words;
    left = left.slice(0, q.at) + " ; " + left.slice(q.at).replace(/^[-−+]?[\d.,\s]+(?:e[-+]?\d+)?\s*[^\s?!;,]+/i, " ");
  }
  for (const words of PLACED_NUMBERS) left = left.replace(words, " ");
  if (A_NUMBER_LEFT.test(left) && (OF_A_STRESS.test(question) || (!twoLoads && OF_THE_BOND.test(question) && HELD_TO.test(left)))) return true;
  return chosen;
}

/** What an answer with no load in it says of the factor of safety: which one is not used, and what of the message is not counted. */
const factorUnused = ({ safety }: JointReport, uncounted: Uncounted): string[] => [...(uncounted ? [`Part of what you wrote is not counted. ${settles(uncounted)}`] : []), safety ? `The factor of safety of ${shown(safety.factor)} is not used in this answer.` : "No factor of safety is applied."];

/** The bending or the peel a question asks to be counted, said as a condition and closed there: "with the bending counted", "including the peel".
 * A bare "with bending" may be a load that bends, "without" and "ignoring" ask for the opposite, and a moment has a size: none is taken here. */
const COUNTED = (() => {
  const noun = String.raw`(?:bending|peel(?:ing)?)(?:\s+effects?)?`, the = String.raw`(?:(?:the|its(?:\s+own)?|both\s+the)\s+)?(?:(?:overlap|joint|lap)(?:'s)?\s+)?`;
  const it = String.raw`${the}${noun}(?:\s+(?:and|or)\s+${the}${noun})?(?:\s+(?:of|in|at)\s+(?:the|its)\s+(?:overlap|joint|lap|plates|adherends|parts|ends?))?`;
  const done = String.raw`(?:counted|included|considered|allowed\s+for|accounted\s+for|taken\s+into\s+(?:account|consideration)|factored\s+in|in\s+it)(?:\s+(?:in|too|as\s+well))?`;
  const closed = String.raw`(?=\s*(?:[?.!,;:)]|$)|\s+(?:does|do|is|will|would|can|could|what|how|when|where|which|at|under|and)\b)`;
  const when = String.raw`(?:(?:when|if|once|after|by)\s+)?(?:(?:you|we|i)\s+)?`;
  return [String.raw`${when}(?:count(?:ing)?(?:\s+in)?|includ(?:e|ing)|consider(?:ing)?|allow(?:ing)?\s+for|account(?:ing)?\s+for|factor(?:ing)?\s+in|tak(?:e|ing)\s+into\s+account)\s+${it}(?:\s+in)?`,
    String.raw`${when}tak(?:e|ing)\s+${it}\s+into\s+(?:account|consideration)`,
    String.raw`(?:with|when|if|once)\s+${it}\s+(?:(?:is|are)\s+)?${done}`,
    String.raw`with\s+the\s+(?:(?:overlap|joint|lap)(?:'s)?\s+)?${noun}(?:\s+of\s+the\s+(?:overlap|joint|lap))?`,
    String.raw`(?:considering|given|knowing)\s+(?:that\s+)?(?:it|the\s+(?:overlap|joint|lap|plates|parts|adherends))\s+(?:bends?|peels?)`,
    String.raw`(?<=(?:^|[,(])\s*)${it}\s+${done}`,
    String.raw`in\s+(?:peel(?:ing)?\s+or\s+(?:in\s+)?shear|shear\s+or\s+(?:in\s+)?peel(?:ing)?)`].map((words) => new RegExp(String.raw`(?:,\s*)?\b(?:even\s+)?${words}${closed}`, "gi"));
})();
const NOT_COUNTED = /\b(?:not|never|no|without|than|ignor\w*|neglect\w*|exclud\w*|omit\w*|instead\s+of|unless|stop|\w+n't)\s+(?:\w+\s+){0,2}$|\bbefore\s+$/i;
/** "Does the load include the bending?" asks whether it is counted: a bare verb is a condition only where it opens its sentence. */
const BARE_VERB = /^(?:count|include|consider|allow|account|factor|take)\b/i, OPENS = /(?:^|[.?!:;]\s*)(?:and\s+|please\s+)?$/i;
/** What the bending changes is a comparison, whose answer is not one load. */
const COMPARES = /\b(?:lower|higher|less|more|smaller|larger|bigger|weaker|stronger|worse|better|chang\w*|differ\w*|drop\w*|reduc\w*|compar\w*|effect|matters?|versus|vs)\b/i;
/** A question of whether the joint holds, whole: nothing else may stand in it but the load, which is held against the joint's own. */
const HOLDS = /^(?:(?:so|and|but|then|now)[\s,]+)?(?:does|do|will|would|can|is|are)\s+(?:it|this|that|(?:the|this|my|our)\s+(?:bonded\s+|lap\s+|single[\s-]lap\s+)?(?:joint|lap|overlap|design))\s+(?:still\s+|really\s+)?(?:hold(?:\s+up)?|survive|safe(?:\s+to\s+use)?|ok|okay|fine|all\s+right|strong\s+enough|good\s+enough|(?:take|carry|hold|bear|stand)\s+(?:the|this|that|its)\s+(?:load|pull|force))(?:\s+(?:(?:at|under|to|with|for)\s+)?(?:(?:the|this|that|its)\s+(?:applied\s+|stated\s+)?(?:load|pull|force)|\d[\d.,]*\s*[a-z]+(?:\/[a-z]+)?))?\s*\?*$/i;
/** How strong it is, asked with no word of failing: the load it fails at. */
const HOW_STRONG = /^(?:(?:so|and|but|then|now)[\s,]+)?(?:how\s+strong\s+is\s+(?:it|this|(?:the|this|my|our)\s+(?:bonded\s+|lap\s+)?(?:joint|lap|overlap))|what(?:'s|\s+is)\s+(?:the|its)\s+(?:maximum|max|largest|greatest|highest)\s+(?:load|pull|force)(?:\s+(?:it|the\s+(?:joint|lap))\s+(?:can\s+)?(?:takes?|holds?|carry|carries))?)\s*\?*$/i;
/** The question without the bending it asks to be counted, where the loads of the result have it in them for every adhesive, and its peel where that
 * is what is named: the loads the page answers with are then the ones asked for. Whether it holds and how strong it is are answered with the load it fails at,
 * which says first what is not checked (ADR-0184 amendment 56). As it was where it asks for anything else. */
function countedIn(asks: JointQuestion | undefined, question: string, report: JointReport | null): { asks: JointQuestion | undefined; question: string } {
  const same = { asks, question };
  if (!report || !OF_BENDING.test(question) || COMPARES.test(question)) return same;
  const text = question.replace(/[’‘]/g, "'"), peels = report.adhesives.every((a) => a.bending?.peel?.checked);
  let plain = text;
  for (const words of COUNTED) plain = plain.replace(words, (said: string, at: number, whole: string) => {
    const before = whole.slice(0, at);
    return NOT_COUNTED.test(before) || (BARE_VERB.test(said) && !OPENS.test(before)) || (/peel/i.test(said) && !peels) ? said : " ";
  });
  if (plain === text) return same;
  // asked for where the result has none, it is what is left out that answers, never the load of a bond held flat
  if (!report.adhesives.every((a) => a.bent)) return { asks: "outside", question };
  if (OF_BENDING.test(plain)) return same;
  plain = plain.replace(/\(\s*\)/g, " ").replace(/^[\s,;:]+/, "").replace(/\s+(?=[?.!,;:]|$)/g, "").replace(/\s{2,}/g, " ");
  const read = asks === undefined || asks === "outside" ? jointQuestion(plain) : asks;
  if ((HOLDS.test(plain) || HOW_STRONG.test(plain)) && (read === undefined || read === "whole" || read === "forces")) return { asks: "failure", question: plain.replace(/^(?:so|and|but|then|now)[\s,]+/i, "") };
  return (read === "limit" || read === "failure" || read === "breaks") && !(read === "limit" && (YIELDS_FIRST.test(plain) || YIELDS_WHERE.test(plain))) ? { asks: read, question: plain } : same;
}

/** How the guard reads a question of what the calculation leaves out: not at all where its answer holds no number of the joint. A pulled single lap's
 * does (amendment 47): "whole" where it is of the bending or the peel, whose values the answer gives; "sizes" of anything else, as the only
 * numbers under it are the lengths the parts have to run on. "named", of an adherend's own stress: a case it names, not a word left unread. */
type BendingRead = "whole" | "sizes" | "named" | undefined;
const bendingRead = (asks: JointQuestion | undefined, question: string, report: JointReport | null | undefined): BendingRead => (asks !== "outside" || !report || !bends(report) ? undefined : OF_BENDING.test(question) ? "whole" : "sizes");
/** A size named, or more or less of one. */
const A_SIZE = /\d|\b(?:twice|half|halved|doubled|tripled|thicker|thinner|longer|shorter|stiffer|softer|wider|narrower)\b/i;

/** What is said of a question that names another case than the joint its answer would be read from (`joint`, amendment 55); null where it names
 * none, or asks what the calculation leaves out and is answered with no number. `sweep`: it asks how the answer goes with a length or a
 * thickness. `bending`: as `bendingRead` says. */
export function jointElsewhere(asks: JointQuestion | undefined, joint: JointTable, question: string, sweep = false, bending?: BendingRead): JointSaid | null {
  if ((asks === "outside" && (!bending || (bending === "sizes" && !A_SIZE.test(question)))) || !question.trim()) return null;
  const other = jointOtherCase(question, joint, { asks, bending: bending === "whole", sweep: sweep || /^\s*(?:so\s+|and\s+|but\s+)?(?:why|how come|explain)\b|\bexplain (?:why|how)\b/i.test(question) });
  return other && !(other.unread && (bending === "sizes" || bending === "named")) ? { kind: "help", ...jointOtherCaseLines(other, joint) } : null;
}

/** The same of a plan that only answers, whose question states a case its steps never made (`plan.ask` and each step's own question). A plan that
 * changes, compares or checks the joint has read the case itself. */
export function plannedElsewhere(steps: readonly { tool: string }[], asks: JointQuestion | undefined, joint: JointTable, question: string, ask: string, report: JointReport | null = null): JointSaid | null {
  if (!steps.every((s) => s.tool === "answer")) return null;
  const held = (reads: JointQuestion | undefined, text: string, several = false) => {
    const plain = countedIn(reads, text, report);
    return jointElsewhere(plain.asks, joint, plain.question, false, several && report && bends(report) ? "whole" : bendingRead(plain.asks, plain.question, report));
  };
  // among several answers the message's own load may belong to another of them, so only this step's words hold a load against it, and the peel may be another's too
  return held(asks, question) ?? (ask === question ? null : steps.length > 1 ? held("limit", ask, true) : held(asks, ask));
}

/** A stress the question chooses is not worked here yet: every load of the answer is the one at the joint's own strengths, and given in its
 * place it reads too high, and a Yes says it of another limit (ADR-0184 amendment 51). When the joint fails is answered as before, with a
 * line of what it is not where the question names a part's stress too. */
export function jointAnswer(asks: JointQuestion | undefined, report: JointReport | null, question = "", uncounted: Uncounted = false, joint?: JointTable): JointSaid {
  return withPeel(resultAnswer(asks, report, question, uncounted, joint), report, question);
}
const UNCOUNTED_FIRST = /^Part of what you wrote is not counted\b/;
/** What a load is given as, and what says already that the peel is not in it. */
const GIVEN_AS = /\bfail|\ballow|\bbreak|\belastic|\byield|\bhold|\bmargin|\breserve/i, BUCKLING_SAID = /\bnot checked\b[^.]*\bbuckling\b|\bbuckles? first is not checked\b|\bnor whether the joint buckles\b/i, PEEL_SAID = /\bpeel\b[^.]*\bnot (?:checked|worked|in (?:it|them))\b|\b(?:not checked|left out)\b[^.]*\bpeel\b/i;
/** An answer that gives a load a pulled lap fails, breaks, holds or yields at, or a Yes or a No of it, says once that its peel is not checked, where it is not
 * (amendment 57): every answer read from the result passes here, so none is left to say it by itself. Right under the load, and first where the heading gives it,
 * but for the line that part of the message is not counted, which stays first (amendment 50). */
export function withPeel(said: JointSaid, report: JointReport | null, question: string): JointSaid {
  if (!report || said.kind !== "answer" || report.loading === "shear" || (peelChecked(report) && !isPushed(report))) return said;
  const all = [said.heading, ...said.lines], load = new RegExp(String.raw`\d\s*${force(report).split("/")[0]}\b`);
  const at = all.findIndex((line, i) => (GIVEN_AS.test(line) && load.test(line)) || (i === 0 && /^(?:yes|no),/i.test(line)));
  const peel = peelChecked(report) || all.some((line) => PEEL_SAID.test(line)), buckles = !isPushed(report) || all.some((line) => BUCKLING_SAID.test(line));
  const under = Math.max(at, UNCOUNTED_FIRST.test(said.lines[0] ?? "") ? 1 : 0);
  return at < 0 || (peel && buckles) ? said : { ...said, lines: [...said.lines.slice(0, under), peel ? BUCKLING_LEFT_OUT : notChecked(bentReport(report), PUSHED.test(question) || isPushed(report)), ...said.lines.slice(under)] };
}
function resultAnswer(asks: JointQuestion | undefined, report: JointReport | null, question: string, uncounted: Uncounted, joint?: JointTable): JointSaid {
  ({ asks, question } = countedIn(asks, question, report)); // "with the bending counted" asks for the loads the page gives already
  // a question of another joint is not answered from this one; one of the adherends' own stress has no number of it, but for what is said beside it where the joint bends or has a doubler
  const ofPart = !!report && asks === "peak" && asksAdherendStress(question, report);
  const elsewhere = report && joint && (!ofPart || bends(report) || report.doubler) ? jointElsewhere(asks, joint, question, false, ofPart ? "named" : bendingRead(asks, question, report)) : null;
  if (elsewhere) return elsewhere;
  const loads = asks === "limit" || asks === "combined" || asks === "design" || ((asks === "failure" || asks === "breaks" || asks === "yielded" || asks === "whole") && /\bloads?\b|\bforce\b|\bcarr(?:y|ies)\b|\btake\b|\bhold\b|\bhow\s+much\b/i.test(question));
  const named = report && loads ? otherStress(question, report, asks === "combined") : null;
  if (!report || !named) return workedAnswer(asks, report, question, uncounted);
  const it = named === true ? "a stress limit of your own" : named;
  if (ASKS_FAILURE.test(question) && !OF_THE_BOND.test(question)) { const said = workedAnswer(asks, report, question, uncounted); return { ...said, lines: [`You named ${it}. It is not used here: this can't be answered for a chosen stress yet.`, ...said.lines] }; }
  const own = report.adhesives.length === 1 ? report.adhesives[0].at_limit?.peak_shear.value : undefined;
  return { kind: "answer", heading: "This can't be answered for a chosen adhesive stress yet", asks,
    lines: [`You named ${it}. The loads worked here are those at the strengths stated for the joint${own === undefined ? "" : `, ${shown(Math.abs(own))} ${stress(report)} for the adhesive`}, so none of them answers it.`, ...factorUnused(report, uncounted),
      "You can ask what load the joint fails at, or what the largest shear stress is at a load you state."] };
}

/** A question of the result answered from the engine's answer (`asks`), or the answer whole. */
function workedAnswer(asks: JointQuestion | undefined, report: JointReport | null, question: string, uncounted: Uncounted): JointSaid {
  return withTypical(withFactorSaid(inner(asks, report, question), report, question, uncounted), report);
}
/** An answer inside another, which says the factor of safety for both. */
const inner = (asks: JointQuestion | undefined, report: JointReport | null, question: string): JointSaid => withPart(answered(asks, report, question), report, question);

/** An answer that gives a limit, a load at failure, a margin or a verdict, whatever was asked. */
const LOADED = /elastic limit|\bfails?\b|\bfailure\b|margin of safety|\bholds?\b|stays? elastic|strength at|expected to|yields at|allows/i;
/** Asked for the load itself by its name, with nothing of what the joint may carry: that load leads, and what the factor allows is under it. */
const LOAD_ITSELF = /\belastic\s+limit\b|\blimit\s+load\b|\byield\w*\b|\bfail\w*\b|\bbreak\w*\b/i, MAY_CARRY = /\ballow\w*|\bsafe\w*|\bfactors?\b|\bcarr(?:y|ies)\b|\btakes?\b|\bholds?\b|\bwithstand|\blargest\b|\bmax\w*|\bmost\b|\bbear\b|\bstand\b/i;
/** A line that says a load is carried, without that part of it; null where nothing else is in it. */
const noVerdict = (line: string): string | null => (/\b[Tt]he adhesive stays elastic at [^:]+: its elastic limit/.test(line) ? line.replace(/([Tt])he adhesive stays elastic at [^:]+: its elastic limit/, "$1he adhesive's elastic limit")
  : /\b[Ee]very adhesive stays elastic at [^:]+: the lowest/.test(line) ? line.replace(/([Ee])very adhesive stays elastic at [^:]+: the lowest/, (_, e: string) => (e === "E" ? "The lowest" : "the lowest"))
  : /\b(?:holds in shear|stays? elastic|is still elastic there|within (?:its|their) elastic limit)\b/i.test(line) ? (/ (Not checked: .+)$/.exec(line)?.[1] ?? null) : line);
/** Every answer that gives a load, a margin or a verdict says the factor of safety it was worked with, or that none was applied, and gives no yes where part of
 * what the engineer wrote is not counted (amendment 50). With a factor, what the joint allows leads where a load it may carry is asked for. */
export function withFactorSaid(given: JointSaid, report: JointReport | null, question: string, uncounted: Uncounted = false): JointSaid {
  const { holds, ...said } = given;
  const loads = ["limit", "failure", "breaks", "design", "combined", "whole", "transverse", "bondline"].includes(said.asks ?? "whole");
  if (!report || said.kind !== "answer" || said.asks === "outside" || !loads && ![said.heading, ...said.lines].some((line) => LOADED.test(line))) return said;
  const turnedTo = said.asks === "limit" || said.asks === "failure" ? turned(bentReport(report), question) : bentReport(report) as ReturnType<typeof turned>, { safety } = turnedTo, each = safetyLines(turnedTo);
  const level = askedLevel(question), ownFactor = level.safety !== null && level.safety !== safety?.factor, open: Uncounted = uncounted || (ownFactor && !YES_NO.test(question.trim()) ? "factor" : false);
  const told = [...each, ...(safety && (each.some((line) => line.includes("allows")) ? ["Every other load and every stress here is given without the factor."] : []) || [])];
  const [a] = turnedTo.adhesives, one = turnedTo.adhesives.length === 1;
  const keys: (keyof JointSafety)[] = said.asks === "breaks" ? ["breaks", "limit"] : said.asks === "failure" ? ["breaks", "failure", "limit"] : ["limit", "breaks"];
  const known = keys.filter((key) => a.safety?.[key]), key = said.asks === "limit" ? [...known].sort((x, y) => Math.abs(a.safety![x]!.allows) - Math.abs(a.safety![y]!.allows))[0] : known[0];
  if (open) {
    const reserve = { limit: a.reserve, failure: a.failure_reserve, breaks: a.breaks?.reserve }, of = (k: keyof typeof reserve) => (safety ? a.safety?.[k]?.margin : reserve[k]?.margin);
    const by = (["breaks", "failure", "limit"] as const).filter((k) => typeof of(k) === "number").sort((x, y) => of(x)! - of(y)!)[0], margin = one && by ? of(by) : undefined, stated = loadStated(turnedTo); // the least of them
    const heading = !holds ? noVerdict(said.heading) ?? "Part of what you wrote is not counted" : margin !== undefined && stated !== undefined ? `At your ${loadSaid(turnedTo, stated)} the margin of safety is ${shown(margin, 3)} against ${heldBy(by, a)}${withFactor(safety?.factor)}${UNCOUNTED}` : "Not judged, as part of what you wrote is not counted";
    return { ...said, heading, lines: [`Part of what you wrote is not counted in these loads. ${settles(open)}`, ...told, ...said.lines.flatMap((line) => noVerdict(line) ?? [])] };
  }
  if (holds) return { ...said, heading: safety || /factor of safety/.test(said.heading) ? said.heading : `${said.heading},${NO_FACTOR_SAID.replace(" applied", "")}`, lines: [...said.lines.slice(0, 1), ...(safety ? told : []), ...said.lines.slice(1)] };
  const isLoad = said.heading.includes(force(report)), verdict = YES_NO.test(question.trim()) && loadAsked(question, turnedTo).load !== undefined;
  const lines = !loads || !safety ? [...said.lines, ...told] : [...told, ...said.lines];
  if (safety && verdict && !level.quantities.length && level.of === null && (level.words === null || level.times === safety.factor && level.safety === safety.factor)) {
    const lead = /^(?:No|Yes|Every(?! adhesive stays elastic at [^:]+: the lowest)|What|Nothing|It does not)\b|\bbefore\b/.test(said.heading) ? null : factorHeadline(turnedTo); // asked yes or no of the load stated, and the answer had none to give
    if (lead) return { ...said, heading: lead, lines: [...told, `${said.heading}.`, ...said.lines] };
  }
  // "stays elastic" of the load stated never leads where that load does not keep the factor, whatever load or word the question names
  const missed = safety && /^(?:Every|The) adhesive stays elastic at [^:]+: /.test(said.heading) ? factorHeadline(turnedTo) : null;
  if (missed) return { ...said, heading: missed, lines: [...told, `${said.heading}.`, ...said.lines] };
  // with no factor the line that says so stands last: right under a load is what that load rests on (amendments 45 and 47)
  if (!safety || verdict || !loads) return { ...said, lines };
  if (said.asks === undefined || said.asks === "whole") { const lead = factorHeadline(report); return lead ? { ...said, heading: lead, lines: [...told, `${said.heading}.`, ...said.lines] } : { ...said, lines }; }
  if (!isLoad || PART_ASKED.test(question)) return { ...said, lines };
  const margin = key && a.safety![key]!.margin, answersLoad = said.asks === "limit" || said.asks === "failure" || said.asks === "breaks";
  if (one && key && answersLoad && MARGIN_OF_SAFETY.test(question) && margin !== undefined) return { ...said, heading: `The margin of safety is ${shown(margin, 3)} against ${heldBy(key, a)}${withFactor(safety.factor)}`, lines: [...told, `${said.heading}.`, ...said.lines] };
  const both = report.temperature && loadStated(turnedTo) === undefined && !turnedTo.asked;
  if (one && key && answersLoad && !both && (MAY_CARRY.test(question) || !LOAD_ITSELF.test(question))) return { ...said, heading: `${allowsSaid(a.safety![key]!, turnedTo)}${turnedTo.asked && loadStated(turnedTo) === undefined ? ` in ${turnedTo.asked}` : ""} allowed${withFactor(safety.factor)}, by ${heldBy(key, a)}`, lines: [...told, `Without the factor: ${said.heading}.`, ...said.lines] };
  const at = said.asks === "design" && one ? report.adhesives[0].safety?.design : undefined, least = at && [at, ...(report.adhesives[0].bent ? Object.values(a.safety ?? {}) : [])].reduce((x, y) => (Math.abs(y.allows) < Math.abs(x.allows) ? y : x));
  return { ...said, heading: `${said.heading}, before the factor of safety`, lines: [...(least ? [`${capital(withFactor(safety.factor).trim())} it allows ${allowsSaid(least, turnedTo)}.`] : []), ...lines] };
}

/** The bond's load as a part of what the adherend holds by itself, under an answer of that load whose question asks the part too ("what load
 * makes it yield, and what percentage of the plate's strength is that?", amendment 44). */
function withPart(said: JointSaid, report: JointReport | null, question: string): JointSaid {
  if (!report || said.kind !== "answer" || !["limit", "failure"].includes(said.asks ?? "") || !PART_ASKED.test(question) || !/\b(?:strength|strong|holds?|carr(?:y|ies)|capacity|by itself|on its own)\b/i.test(question)) return said;
  report = bentReport(report); // its part of a strength is the one of the loads above it
  const several = report.adhesives.length > 1;
  const parts = report.adhesives.flatMap((a, i) => {
    const part = bondHolds(a, report, a.breaks?.adherends?.load_in.checked ? "load_in" : "load_out");
    return part ? [`${several ? `${adhesiveName(a, i)}: ` : ""}${part}.`] : [];
  }).filter((line) => !said.lines.includes(line) && `${said.heading}.` !== line);
  return parts.length ? { ...said, lines: [...parts, ...said.lines] } : said;
}

/** An answer worked with the library's typical values says so, by the names the plan gave them (ADR-0240). */
const TYPICAL = / \(typical values\)$/;
function withTypical(said: JointSaid, report: JointReport | null): JointSaid {
  if (!report || said.kind !== "answer" || said.lines.some((line) => line.startsWith("Worked with typical"))) return said;
  const names = [...report.adhesives.map((a) => a.name), report.adherends.load_in, report.adherends.load_out]
    .filter((name): name is string => !!name && TYPICAL.test(name)).map((name) => name.replace(TYPICAL, ""));
  return names.length ? { ...said, lines: [...said.lines, `Worked with typical published values for ${[...new Set(names)].join(" and ")}, not design values. The plan names their source.`] } : said;
}

/** A question that speaks of the bending or of a model without it. No word of it chooses the bond held flat, as "is it safe to ignore the bending?" and "ignore the
 * bending" cannot be told apart for sure and that load is the higher one: the bent load leads, and the one held flat stands first under it (amendment 47). */
const OF_FLAT = /\bbend(?:s|ing)?\b|\bflat\b|\bshear[\s-]+lag\b|\bvolkersen\b/i;
const OF_BENDING = /\bbend(?:s|ing)?\b|\bmoment\b|\bpeel\w*|\bcleav\w+/i;
/** The peel and the bending of a pulled single lap, where that is what the question asks (amendment 47): under the load stated, then what each limits. */
function bendingAnswer(report: JointReport, question: string): JointSaid {
  const asks = "outside" as const, several = report.adhesives.length > 1, unit = stress(report), [pull, width] = unitText(report.units.force).split("/"), of = `${pull}·${unitText(report.units.length)} per ${width} of width`;
  const moment = /\bmoments?\b/i.test(question), peel = /\bpeel\w*|\bcleav\w+/i.test(question), found = report.adhesives.map((a, i) => ({ a, i, at: a.bending?.at_load })).filter(({ a }) => a.bent);
  const first = found[0].at, bent = bentReport(report);
  const lines = found.flatMap(({ a, i, at }) => [...(several ? [`${adhesiveName(a, i)}:`] : []),
    ...(at ? [`At ${loadSaid(report, at.load)} ${at.peel === null ? `the largest shear stress is ${shown(at.peak_shear)} ${unit}. The peel is not worked: the adhesive is too soft for it by hand.` : `the largest peel, at the overlap's end, is ${shown(at.peel)} ${unit}, beside a shear stress of ${shown(at.peak_shear)} ${unit}.`}`,
      ...(["load_in", "load_out"] as const).map((side) => `${capital(adherendSaid(report, side))} bends most beside the overlap: a moment of ${shown(at[side].moment)} ${of}, which with the pull brings its surface to ${shown(at[side].surface)} ${unit}.`)] : []),
    ...(a.bending!.tensile_modulus!.stated ? [] : [`The adhesive's modulus in tension is not stated: three times its shear modulus is used, ${shown(a.bending!.tensile_modulus!.value)} ${unit}.`])]);
  return { kind: "answer", asks, heading: !first || several ? `The ${peel ? "peel" : "bending"} of the overlap, by hand` : peel ? first.peel === null ? "The peel is not worked for an adhesive this soft" : `${shown(first.peel)} ${unit}, the largest peel` : moment ? `${shown(Math.max(first.load_in.moment, first.load_out.moment))} ${of}, the largest` : `${shown(Math.max(first.load_in.surface, first.load_out.surface))} ${unit} at a part's surface, with bending`,
    lines: [...(first ? [] : ["State the load, and the peel and the moments under it are given."]), ...lines, `${jointHeadline(report)}.`, notChecked(bent), ...(first && first.peel !== null ? [PEEL_IS] : []), runsOnLine(report)].filter((line) => line !== null) };
}
/** The loads of an answer with the bending of the overlap in them wherever the engine works it (amendment 47), with those of the bond held flat under them;
 * what the page gives of the bond held flat, such as its stress along the overlap, says what the bending makes of it. */
function answered(asks: JointQuestion | undefined, report: JointReport | null, question = ""): JointSaid {
  if (!report || report.bent || !bends(report)) return answeredFlat(asks, report, question);
  if (asks === "outside" && OF_BENDING.test(question)) return bendingAnswer(report, question);
  const loads = asks === "limit" || asks === "failure" || asks === "breaks", place = asks === "limit" && (YIELDS_FIRST.test(question) || YIELDS_WHERE.test(question));
  if (asks === "design") return designBent(answeredFlat(asks, report, question), report);
  if (loads && !place) { const said = answeredFlat(asks, bentReport(report), question), least = runsOnLine(report), flat = heldFlatLine(report), first = OF_FLAT.test(question);
    // right under the load, what it rests on: a peel nobody checked, the bond held flat where that is asked about, and how far the parts have to run on
    return said.kind !== "answer" ? said : { ...said, lines: [...(peelSoft(report) ? [peelNotChecked(report)] : []), ...(first ? [flat] : []), ...said.lines.slice(0, 1), ...(least ? [least] : []), ...said.lines.slice(1), ...(first ? [] : [flat])] }; }
  if (asks === undefined || asks === "outside" || asks === "whole" || asks === "equations") { const said = answeredFlat(asks, report, question); return asks === "outside" ? said : { ...said, lines: [...said.lines, bendsLine(report)] }; }
  const said = answeredFlat(asks, report, question);
  if (said.kind !== "answer") return said;
  const load = asks === "yielded" ? loadAsked(question, report, true).load : undefined;
  if (load !== undefined && report.adhesives.every((a) => a.elastic_limit_load !== null && Math.abs(load) <= a.elastic_limit_load) && report.adhesives.some((a) => typeof a.bent?.elastic_limit_load === "number" && load > a.bent.elastic_limit_load)) {
    const answer = !YES_NO.test(question.trim()) ? "It" : /\belastic/i.test(question) ? "No, it" : "Yes, it", limits = report.adhesives.flatMap((a, i) => (typeof a.bent?.elastic_limit_load === "number" ? [`${report.adhesives.length > 1 ? `${adhesiveName(a, i)}: its` : "Its"} elastic limit is ${loadSaid(report, a.bent.elastic_limit_load)} with the bending of the overlap, and ${loadSaid(report, a.elastic_limit_load!)} held flat.`] : []));
    return { ...said, heading: `${answer} yields at ${loadSaid(report, load)}, as the overlap bends`, lines: [...limits, "How far it yields is worked for the bond held flat alone, which is still elastic there."] };
  }
  // the end that yields first is the flat bond's; what it has in reserve is not said there, as the bent lap has less
  if (place) said.lines = said.lines.filter((line) => !/^The elastic limit is |^The margin of safety/.test(line));
  return { ...said, lines: [said.lines[0], bendsLine(report), ...said.lines.slice(1)].filter((line) => line !== undefined) };
}
/** The load at a strain asked for is worked with the bond held flat alone: said so in front, and where the bent lap fails before it that leads (amendment 47). */
function designBent(said: JointSaid, report: JointReport): JointSaid {
  const [first] = report.adhesives, bent = bentReport(report), at = first.design?.load, least = bent.adhesives[0].breaks?.load ?? bent.adhesives[0].failure_load;
  if (said.kind !== "answer" || typeof at !== "number" && report.adhesives.length === 1) return said;
  if (report.adhesives.length > 1) return { ...said, heading: `${said.heading}, held flat`, lines: [bendsLine(report), ...said.lines] };
  return typeof least === "number" && at! > least ? { ...said, heading: `The joint fails before that strain, at ${loadSaid(report, least)}`, lines: [bendsLine(report), `Held flat it would take ${said.heading}.`, ...said.lines] }
    : { ...said, heading: `Held flat, ${said.heading}`, lines: [bendsLine(report), ...said.lines] };
}
function answeredFlat(asks: JointQuestion | undefined, report: JointReport | null, question = ""): JointSaid {
  if (!report?.doubler) return lapAnswer(asks, report, question);
  return withDoubler(asks === "steps" ? { ...lapAnswer("forces", report, question), asks: "steps" } : lapAnswer(asks, report, question), report, question);
}
function lapAnswer(asks: JointQuestion | undefined, report: JointReport | null, question = ""): JointSaid {
  if (asks === "outside") return { kind: "answer", heading: "Not in this calculation", asks, lines: [report ? jointIs(report) : JOINT_IS, "It leaves out:", ...(report ? jointLeavesOut(report) : JOINT_LEAVES_OUT)] };
  if (asks === "yielded" || asks === "failure" || asks === "breaks" || asks === "combined") {
    if (!report) return { kind: "help", heading: "No answer yet", lines: ["The joint is answered once every value it needs is in the model tree."] };
    if (asks === "combined") return combinedAnswer(report, question);
    if (report.loading === "both") return pastBoth(report, asks === "breaks" ? "failure" : asks, question);
    // asked of the joint and not of its bond, the load it fails at is the least of the bond's and the adherends' (amendment 28)
    if (asks === "breaks" || breaksSooner(report, question) || (asks === "failure" && report.adhesives.some((a) => a.breaks) && !OF_THE_BOND.test(question))) return breaksAnswer(report, question);
    return asks === "yielded" ? yieldedAnswer(report, question) : failureAnswer(turned(report, question), question);
  }
  if (!report) return { kind: "help", heading: "No answer yet", lines: ["The joint is answered once every value it needs is in the model tree."] };
  let asked: "tension" | "compression" | undefined;
  if (asks === "transverse") return transverseAnswer(report, question);
  if (asks === "design") return designAnswer(report);
  if (asks === "equations") return equationsAnswer(report);
  if (asks === "bondline") return bondlineAnswer(report, question);
  if (asks === "temperature") return temperatureAnswer(report, question);
  const given = report;
  if (asks === "limit") { const way = turned(report, question); report = way; asked = way.asked; }
  const several = report.adhesives.length > 1;
  if (asks === "peak" && asksAdherendStress(question, report)) {
    return { kind: "answer", heading: "The adherends' own stress is not in this answer", asks,
      lines: ["This calculation gives the adhesive's shear stress and each adherend's load per unit width.", "Ask “what force does each adherend carry?” and divide by its thickness there for its average stress."] };
  }
  const at = stateAsked(question);
  const steps = stateOf(report, 0)?.state.boundaries.length ?? 0;
  const inStep = asks === "peak" && steps > 1 ? askedStep(question, steps - 1) : null;
  if (inStep !== null) {
    if (inStep < 1 || inStep >= steps) return { kind: "answer", heading: `There is no step ${inStep}`, asks, lines: [`The joint has ${steps - 1} step${steps === 2 ? "" : "s"}.`] };
    const each = report.adhesives.map((a, i) => ({ name: adhesiveName(a, i), found: stateOf(report, i, at) }))
      .flatMap(({ name, found }) => { const top = found && stepPeak(found.state, inStep); return top ? [{ name, top, at: found.at }] : []; });
    const said = (e: (typeof each)[number]) => `${shown(Math.abs(e.top.shear))} ${stress(report)}`;
    if (each.length) return { kind: "answer", heading: several ? `The largest shear stress in step ${inStep}` : `${said(each[0])}, in step ${inStep}`, asks,
      lines: several ? each.map((e) => `${e.name}: ${said(e)} at ${positionSaid(e.top, report)}, ${e.at}`)
        : [`The largest shear stress in that step's adhesive, at ${positionSaid(each[0].top, report)}, ${each[0].at}, by hand.`] };
  }
  if (asks === "peak") {
    if (!several) {
      const found = stateOf(report, 0, at);
      if (!found) return { kind: "help", heading: "No load to answer at", lines: ["State the load, or the adhesive's shear strength, in the model tree."] };
      const peak = found.state.peak_shear, t = report.adhesives[0].transverse;
      // at the elastic limit both are raised by one factor, but not after a temperature change, whose part stays as it is
      const through = !t || found.state.yielded !== undefined || t.with.ratio === null ? null : !report.temperature ? Math.abs(peak.value) / t.with.ratio : found.state === report.adhesives[0].at_load ? t.without.peak : null;
      return { kind: "answer", heading: `${shown(Math.abs(peak.value))} ${stress(report)}, ${peakPlace(peak, report)}`, asks,
        lines: [`The largest shear stress in the adhesive, ${found.at}, by hand.`, ...(found.state.average && AVERAGE.test(question) ? [`The average over the bond is ${shown(found.state.average.shear)} ${stress(report)}: the largest is ${shown(found.state.average.times)} times it.`] : []), ...changePart(report, found.state), ...(through !== null
          ? [`Without the adherends' shear through their thickness it is ${shown(through)} ${stress(report)}: at the bond's end the stress lies between the two.`] : [])] };
    }
    const lines = report.adhesives.map((a, i) => {
      const found = stateOf(report, i, at);
      return found ? `${adhesiveName(a, i)}: ${shown(Math.abs(found.state.peak_shear.value))} ${stress(report)} ${peakPlace(found.state.peak_shear, report)}, ${found.at}`
        : `${adhesiveName(a, i)}: no load to answer at`;
    });
    return { kind: "answer", heading: "The largest shear stress of each adhesive", asks, lines };
  }
  // whether it can take a load, asked in no word of its elastic limit, is whether it fails there where that load is worked out (amendment 21)
  if (asks === "limit" && report.loading !== "both" && breaksSooner(given, question)) return breaksAnswer(given, question);
  if (asks === "limit" && report.adhesives.some((a) => a.strains) && YES_NO.test(question.trim()) && !/\belastic|\blimit|\byield|\breserve\b|\bmargin\b|\bwithin\b|\bbelow\b|\bunder\b/i.test(question)
    && loadAsked(question, report).load !== undefined) return lapAnswer("failure", given, question);
  if (asks === "limit") {
    // the heading short (criterion 8); "is it still elastic at this load?" opens with Yes or No (criterion 1), from the engine's answer
    // under the load stated, and the headline follows in full
    const limits = report.adhesives.filter((a) => a.elastic_limit_load !== null);
    // each limit beside the load stated, as a number: the reserve, the margin or the factor asked for (amendment 10)
    const beside = (a: JointReport["adhesives"][number]) => reserveLine(a, report);
    const ways = several ? null : waysSaid(report.adhesives[0], report, "limit"); // each way's own, after a temperature change (amendment 24)
    const each = several ? report.adhesives.map((a, i) => `${adhesiveName(a, i)}: ${a.elastic_limit_load === null ? "no shear strength stated, so no elastic limit"
      : `elastic limit ${limitSaid(a, report)}${beside(a) ? `, ${beside(a)}` : ""}`
        + `${report.adhesives.length > 2 && aboveLowestLine(a, report) ? `; ${aboveLowestLine(a, report)}` : ""}`}`)
      : report.adhesives.flatMap((a) => [...(beside(a) ? [`The elastic limit is ${beside(a)}.`] : []), ...(MARGIN_OF_SAFETY.test(question) && marginSaid(a, report.safety?.factor) ? [marginSaid(a, report.safety?.factor)!] : [])]);
    if (!limits.length && report.temperature && pastFromChange(report)) return { kind: "answer", heading: `${YES_NO.test(question.trim()) ? `${OVER.test(question) && !LIMIT_OVER.test(question) ? "Yes" : "No"}, the` : "The"} temperature change alone takes it past its elastic limit`, asks, lines: report.adhesives.flatMap((a) => temperatureLines(a, report)) };
    if (!limits.length) return { kind: "answer", heading: "No elastic limit: no shear strength is stated", asks, lines: [`${jointHeadline(report)}.`] };
    // the load the question names is the one judged ("at twice the load", "is 400 N/mm more than it can take?", amendment 17); one
    // that cannot be compared gets the limit and neither Yes nor No
    const judged = loadAsked(question, report), load = judged.load;
    const elastic = limits.every((a) => load === undefined || !over(load, a.elastic_limit_load!) || (report.loading !== "both" && levelWith(a, load, report)));
    // under two loads at once the shear load goes with the load along the joint, by the same factor
    const together = report.adhesives[0].at_load, shear = report.loading === "both" && load !== undefined && together ? (together.shear_load! * load) / together.load : null;
    const at = load === undefined ? "" : `${loadSaid(report, load, shear)}${judged.words ? `, ${judged.words}` : ""}`;
    const words = judged.words ? `, ${judged.words}` : "", under = shear === null ? `at ${at}` : `under both loads${words}`; // two loads are said in full under the heading
    const past = OVER.test(question) && !LIMIT_OVER.test(question);
    const isPast = shear === null ? `${at} is` : `both loads${words}${words ? "," : ""} are`;
    // whether the joint carries a load, asked in no word of its elastic limit, is not answered yes by that limit alone (amendment 45)
    const carried = (CARRIES.test(question) || /\bfail|\bbreak/i.test(question)) && !/\belastic|\blimit|\byield/i.test(question), atEnd = !several && shear === null && load !== undefined && levelWith(limits[0], load, report);
    const sooner = several || report.adhesives[0].breaks?.load == null || report.adhesives[0].breaks.first === "adhesive" || report.adhesives[0].breaks.load >= Math.abs(limits[0].elastic_limit_load!) ? [] : [`The joint is expected to fail before its elastic limit: ${breakLines(report.adhesives[0], report)[0].replace(/^E/, "e")}`];
    const heading = YES_NO.test(question.trim()) && load !== undefined && limits.length === report.adhesives.length
      ? carried && (elastic || atEnd) ? atEnd ? `${at} is the adhesive's elastic limit, with nothing to spare` : carriesSaid(CARRIES.test(question), shear === null ? at : `both loads${words}`)
      : !several && shear === null && levelWith(limits[0], load, report) ? `${past ? "No" : "Yes"}, but ${at} is its elastic limit, with nothing to spare` : (past ? (elastic ? `No, ${isPast} within the elastic limit` : `Yes, ${isPast} past the elastic limit`)
        : elastic ? `Yes, ${several ? "every adhesive stays" : "it stays"} elastic ${under}` : `No, ${several ? "not every adhesive is" : "it is not"} elastic ${under}`)
      : several ? "Each adhesive's elastic limit load" : ways && !asked ? ways : `${limitSaid(limits[0], report)}${asked ? ` in ${asked}` : ""}, the elastic limit${report.loading === "both" ? "" : " load"}`;
    // "which gives the higher load?" is answered by naming that adhesive first (criterion 1), and with several the highest is always
    // said beside the lowest, so a comparison in any words finds its answer (ADR-0184 amendment 8)
    const ranked = limits.map((a) => ({ a, i: report.adhesives.indexOf(a), limit: Math.abs(a.elastic_limit_load!) })).sort((x, y) => x.limit - y.limit);
    const low = ranked[0], high = ranked[ranked.length - 1];
    const said = (r: typeof low) => `${shown(r.limit)} ${force(report)}`;
    const compared = several && ranked.length > 1;
    const equal = compared && shown(low.limit) === shown(high.limit);
    // beside the lowest, as a number: "by what percentage does it carry more?" is not left to the engineer to divide (amendment 11)
    const more = compared && !equal ? aboveLowestLine(high.a, report) : null;
    const highest = !compared ? [] : [equal ? `The elastic limits are equal, ${said(high)}.` : `The highest elastic limit is ${adhesiveName(high.a, high.i)}'s, ${said(high)}${more ? `: ${more}` : ""}.`];
    const which = compared && !equal && WHICH.test(question) ? (HIGHER.test(question) ? high : LOWER.test(question) ? low : null) : null;
    const byHowMuch = /\bpercent|%|\bby\s+(?:what|how\s+much)\b|\bhow\s+much\s+(?:more|higher|larger|greater|better|lower|less)\b/i.test(question);
    const named = which ? `${adhesiveName(which.a, which.i)} has the ${which === high ? "highest" : "lowest"} elastic limit load, ${said(which)}`
      + (which === high && more && byHowMuch ? `: ${more}` : "") : null;
    // among several adhesives under a load stated, which stay within their elastic limit there is said by name (amendment 15):
    // "which would you keep for this load?" is answered by that, from the engine's limits, and never as the joint's strength
    const within = load === undefined ? [] : ranked.filter((r) => !over(load, r.limit));
    const names = (list: typeof ranked) => list.map((r) => adhesiveName(r.a, r.i)).sort().join(" and ");
    const kept = !compared || load === undefined || limits.length !== report.adhesives.length ? null
      : within.length === 0 ? `No adhesive is within its elastic limit at ${at}`
      : within.length === ranked.length ? `Every adhesive is within its elastic limit at ${at}`
      : `${names(within)} ${within.length === 1 ? "is" : "are"} within ${within.length === 1 ? "its" : "their"} elastic limit at ${at}; ${names(ranked.filter((r) => !within.includes(r)))} ${ranked.length - within.length === 1 ? "is" : "are"} past ${ranked.length - within.length === 1 ? "its" : "theirs"}`;
    const keptSaid = kept ? kept[0].toUpperCase() + kept.slice(1) : null;
    const chosen = keptSaid && CHOOSE.test(question) && !named ? keptSaid : null;
    // "which end yields first?": the place is the answer, with the load it yields at under it
    const own = asked && !several ? report.adhesives[0].temperature![asked] as JointPlaceFirst : report.adhesives[0].at_limit ? largestAt(report.adhesives[0].at_limit) : null; // the end of the way asked in
    const first = !several && own && YIELDS_FIRST.test(question) && !LIMIT.test(question) ? endsFirst(own) : null;
    return { kind: "answer", holds: !first && !named && (chosen ? within.length > 0 : YES_NO.test(question.trim()) && load !== undefined && limits.length === report.adhesives.length && (elastic || atEnd)) || undefined, heading: first ?? (named ? named[0].toUpperCase() + named.slice(1) : chosen ?? heading), asks,
      lines: [...sooner, ...(carried && YES_NO.test(question.trim()) && load !== undefined && (elastic || atEnd) ? [`${several ? "Every adhesive" : "The adhesive"} ${atEnd ? "is still elastic" : "stays elastic"} there. ${notChecked(report, PUSHED.test(question))}`] : []), ...(judged.unlike ? [report.loading === "both" ? `Not compared at ${judged.unlike}: two loads act, so change them in the model tree to compare them.` : `Not compared at ${judged.unlike}: give the load in ${force(report)} to compare it with the limit.`] : []), ...(ways && loadStated(report) === undefined ? [] : [`${jointHeadline(report)}.`]), ...onWidth(report), ...(several ? [] : temperatureLines(report.adhesives[0], report).filter((line) => /^(?:Its|In) /.test(line))), ...(keptSaid && !chosen ? [`${keptSaid}.`] : []), ...highest, ...each,
        ...(first || YIELDS_WHERE.test(question) ? !several && own ? [`It ${yieldsFirst(own, report)}${asked ? ` in ${asked}` : ""}.`] : report.adhesives.flatMap((a, i) => (a.at_limit ? [`${several ? `${adhesiveName(a, i)} ` : "It "}${yieldsFirst(largestAt(a.at_limit), report)}.`] : [])) : []), notAStrength(report)] };
  }
  if (asks === "place") return placeAnswer(report, question); // the engine's answer with the place asked for (`withPlaceAsked`)
  if (asks === "steps") {
    const found = stateOf(report, 0, stateAsked(question));
    const loads = found?.state.step_loads;
    if (!found) return NO_LOAD;
    if (!loads?.length) return { kind: "help", heading: "Not in this answer", lines: ["Each adherend's force at every step's end is: ask “what force does each adherend carry?”"] };
    const each = loads.map((l) => `Step ${l.step}: ${shown(Math.abs(l.load))} ${force(report)}`);
    // what the load-out adherend carries where the steps meet, and the adhesive's stress at each step's ends, beside what each step passes (ADR-0238)
    const { boundaries, stations } = found.state, inner = boundaries.slice(1, -1), out = adherendSaid(report, "load_out");
    const inTurn = (values: number[]) => { const each = values.map((v) => shown(v)); return each.length > 1 ? `${each.slice(0, -1).join(", ")} and ${each[each.length - 1]}` : each[0]; };
    const shears = boundaries.flatMap((b) => stations.filter((s) => Math.abs(s.x - b.x) <= 1e-9 * report.length).slice(0, 1).map((s) => Math.abs(s.shear)));
    const met = !inner.length || inner.length > 7 ? [] : [`${capital(out)} ${/[^s]s$/.test(out) ? "carry" : "carries"} ${inTurn(inner.map((b) => b.load_out_force))} ${force(report)} where the steps meet.`,
      ...(shears.length === boundaries.length ? [`The adhesive's shear stress at the steps' ends, in order: ${inTurn(shears)} ${unitText(report.units.stress)}.`] : [])];
    const through = `Passed from ${theName(adherendName(report, "load_in"))} to ${theName(adherendName(report, "load_out"))} through each step's adhesive, ${found.at}, by hand.`;
    const named = /\bstep\s+(\d+)\b/i.exec(question);
    const one = named ? loads.find((l) => l.step === Number(named[1])) : undefined;
    if (one) return { kind: "answer", heading: `${shown(Math.abs(one.load))} ${force(report)}, through step ${one.step}`, asks, lines: [through, ...each] };
    if (/\b(?:most|largest|highest|biggest|which)\b/i.test(question)) {
      const top = Math.max(...loads.map((l) => Math.abs(l.load)));
      const most = loads.filter((l) => Math.abs(l.load) >= top * MOST).map((l) => l.step);
      const named = most.length === 1 ? `Step ${most[0]} passes` : `Steps ${most.slice(0, -1).join(", ")} and ${most[most.length - 1]} pass`;
      return { kind: "answer", heading: `${named} the most: ${shown(top)} ${force(report)}${most.length > 1 ? " each" : ""}`, asks, lines: [through, ...each] };
    }
    return { kind: "answer", heading: `The load each step passes, ${found.at}`, asks, lines: [through, ...each, ...met,
      ...(several ? [`For ${adhesiveName(report.adhesives[0], 0)}; ask at a place for the others.`] : [])] };
  }
  if (asks === "stations") {
    const found = stateOf(report, 0, stateAsked(question));
    if (!found) return NO_LOAD;
    const SHOWN = 41;
    // with several adhesives each station's line gives every adhesive's value, each in its own state: "for each adhesive" is answered
    // in the chat, not left to the table (amendment 11)
    const states = report.adhesives.map((_, i) => stateOf(report, i, stateAsked(question)));
    const lines = found.state.stations.slice(0, SHOWN).map((st, k) => `${placeWords(st, report).replace(/^at (the )?/, "")}: ` + (!several
      ? `${shown(Math.abs(st.shear))} ${stress(report)}`
      : report.adhesives.map((a, i) => `${adhesiveName(a, i)} ${states[i]?.state.stations[k] ? `${shown(Math.abs(states[i]!.state.stations[k].shear))} ${stress(report)}` : "no load to answer at"}`).join(", ")));
    const more = found.state.stations.length - SHOWN;
    const sameState = states.every((st) => st?.at === found.at);
    return { kind: "answer", heading: `The shear stress at each station${several && !sameState ? ", each adhesive at its own elastic limit" : `, ${found.at}`}`, asks,
      lines: [...lines, ...(more > 0 ? [`And ${more} more in the stations table under Details.`] : [])] };
  }
  if (asks === "forces") {
    const found = stateOf(report, 0, stateAsked(question));
    if (!found) return { kind: "help", heading: "No load to answer at", lines: ["State the load, or the adhesive's shear strength, in the model tree."] };
    const carries = (along: number, shear?: number) => `${shown(along)} ${force(report)}${shear === undefined ? "" : ` along the joint and ${shown(shear)} ${force(report)} in shear`}`;
    const rows = (state: JointState) => state.boundaries.map((b) => `At ${positionSaid(b, report)}: ${adherendName(report, "load_in")} ${carries(b.load_in_force, b.load_in_shear)}, `
      + `${adherendName(report, "load_out").replace(/^The /, "the ")} ${carries(b.load_out_force, b.load_out_shear)}`);
    if (!several) return { kind: "answer", heading: `Each adherend's force at every step's end, ${found.at}`, asks, lines: rows(found.state) };
    // every adhesive's forces, one after another under its name (amendment 11): the first alone read as the answer for all
    const states = report.adhesives.map((_, i) => stateOf(report, i, stateAsked(question)));
    const sameState = states.every((st) => st?.at === found.at);
    const lines = report.adhesives.flatMap((a, i) => (states[i] ? [`${adhesiveName(a, i)}${sameState ? "" : `, ${states[i]!.at}`}:`, ...rows(states[i]!.state)] : [`${adhesiveName(a, i)}: no load to answer at`]));
    return { kind: "answer", heading: `Each adherend's force at every step's end${sameState ? `, ${found.at}` : ""}`, asks, lines };
  }
  return { kind: "answer", heading: jointHeadline(report), asks: "whole",
    lines: [...report.adhesives.map((a, i) => `${adhesiveName(a, i)}: ${adhesiveLine(a, report)}`), ...onWidth(report)] };
}

/** What the chat says under words that only asked for a bonded joint, carried from the page that opened this one (ADR-0124
 * amendment 1): the page they opened is the answer. */
export const JOINT_OPENED: JointSaid = { kind: "opened", heading: "Bonded joint", lines: ["Say what to change in the joint shown here, or ask about it."] };

/** What the chat says to a message it cannot read here: where a model reads, a sentence is planned; with none, the tree is where the
 * joint changes. `refused`: a model reads here and could not be asked just now, which is no fault of the message (ADR-0238 amendment 4). */
export function jointHelp(refused = false): JointSaid {
  if (refused) return { kind: "help", heading: "Sentences can't be read here right now", lines: ["Nothing was worked. Try again later."] };
  return { kind: "help", heading: "Not a question I can read here",
    lines: ["Change the joint in the model tree at left: it is worked again on every change.",
      "Ask “where is the shear stress highest?”, “what is the shear stress at the middle of step 2?” or “how much load does each step pass?”"] };
}
