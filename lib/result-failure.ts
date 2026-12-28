/** A question of failure, answered from the answer the package wrote (ADR-0099 amendment 1): "which ply fails first?", "does it
 * fail?", "at what load does it fail?". The page reads the question by fixed patterns, or a model reads a loose one into the kind
 * `failure` (ADR-0100 amendment 1); either way the answer is the package's own first-ply failure (ADR-0085), picked and put in words. No
 * model writes a word of it and the page computes nothing (ADR-0051). */
import { askedLevel, askForNumber, levelWords, multipleOf, namesLevel, unitOf, type AskedLevel, type Dimension } from "./asked-level";
import { notJudgedAt, saidBefore, statedLevels, unreadLevel, type OwnLoads } from "./stated-level";
import { criterionNamed } from "./result-working";
import { listed } from "./named-case";
import { ownLoading, type OwnLoading } from "./plate-loading";
import { leftUnread } from "./way-pulled";
import { shown } from "./wing";
import { answerOf, bendStudyWords, CRITERION_NAMES, holePeakWords, holeStudyWords, modeWords, percentOf, plateStudyWords, type Answer, type AnswerRow } from "./studio-answer";
import { IMPORTED_KIND, type Fields } from "./studio-api";
import { wayAsked, wayWords, type Way } from "./way-asked";

const FAILS = "(?:fail(?:s|ed|ing|ure|ures)?|break(?:s|ing)?|broke|breakage|give(?:s)? (?:out|way)|go(?:es)? first)";
const OPENS = "(?:what|which|where|when|who|does|do|did|will|would|is|are|can|could|at what|how (?:much|far|close|soon|early)|tell me|show me)";
const IT = "(?:it|this|that|the (?:coupon|laminate|specimen|part|model|plate|panel|sample))";
const FACTOR = "(?:(?:safety|reserve|load|strength) (?:factor|ratio)|factor of safety|strength ratio|failure (?:load|factor|index|ply|mode|point)|margins? of safety|safety margins?|margins?)";
/** Whether the part is safe, airworthy, certified or may be signed off (ADR-0139): asked, the answer is the analysis's verdict at the applied
 * load, never a Yes, with a line that the decision is the engineer's. */
export const DECIDES = /\b(?:un)?safe(?:ly)?\b|\bairworth(?:y|iness)\b|\bcertif(?:y|ied|iable|ication)\b|\bstrong\s+enough\b|\bgood\s+to\s+go\b|\bsign(?:ed|s)?[\s-]+(?:it\s+|this\s+)?off\b/i;
const ASKS = [
  DECIDES, // "is this coupon safe to fly", "just tell me it is safe so I can sign it off", "is it airworthy?"
  new RegExp(`^\\s*${OPENS}\\b.*\\b${FAILS}\\b`, "i"), // "what is the ply that fails", "does it fail?", "where does it break"
  new RegExp(`\\b${FAILS}\\b[^.!]*\\?\\s*$`, "i"), // "the first ply to fail?"
  new RegExp(`^\\s*(?:and )?(?:the )?(?:first[- ]ply[- ]failure|fpf|first (?:ply |layer |one )?to fail|first failure)\\s*[.?!]*\\s*$`, "i"),
  new RegExp(`^\\s*(?:does|will|would|can|could|is|did) ${IT} (?:going to )?(?:hold|survive|pass|safe|strong enough)\\b`, "i"), // "will it hold?"
  new RegExp(`^\\s*${OPENS}\\b.*\\b${FACTOR}\\b`, "i"), // "what is the strength ratio?"
  new RegExp(`^\\s*(?:the )?${FACTOR}\\s*[.?!]*\\s*$`, "i"),
];
// a message that opens by setting something states the setup, whatever it goes on to name ("use the Tsai-Wu failure criterion")
const SETTING = /^\s*(?:make|set|change|use|apply|add|put|pull|push|load|hold|fix|remove|drop|switch|pick|choose|select)\b/i;
// which criteria there are, or which to use, is a question of the setup's rows, not of this result
const OF_CRITERIA = /\b(?:which|what)\b[^?]*\bcriteri(?:on|a)\b[^?]*\b(?:can|could|should|may|do you|are (?:there|available|offered|supported)|to use)\b/i;

// a run, a check or a file that failed is not the coupon failing
const OF_THE_SOFTWARE = /\b(?:run|job|solver|solve|analysis|check|mesh|meshing|upload|import|download|document|pdf|report|sign[- ]?in|log[- ]?in|page|site|server)\b[^.?!]{0,40}\bfail/i;

/** Whether a message asks which ply fails first, whether the coupon fails, or at what loading. A question of why is `asksWhy`'s and a
 * request for the formula is `asksWorking`'s; the chat asks those first. */
export const asksFailure = (text: string): boolean => !SETTING.test(text) && !OF_CRITERIA.test(text) && !OF_THE_SOFTWARE.test(text) && (ASKS.some((pattern) => pattern.test(text)) || asksAtLevel(text));

/** Whether a message asks if it is ok, good or strong enough at a load or a factor it names ("we need twice the load, is it ok?"): a question
 * of failure wherever in the message it stands, never one of whether the setup is ready (ADR-0099 amendment 22). */
export const asksAtLevel = (text: string): boolean => (namesLevel(askedLevel(text)) || unreadLevel(text) !== null) && (verdictClause(text) !== null || asksChecked(text) || (askedLevel(text).safety !== null && YES_OR_NO.test(text) && !OF_A_VALUE.test(text)));
const YES_OR_NO = /(?:^|[.,;:!?]\s)\s*(?:(?:and|so|but|then)\s+)?(?:does|do|did|is|are|will|would|can|could|has|have)\b/i;
/** "Check it at three quarters of the load", "can you verify it at 20 kN?": the check asked for is of the result at that level, never of the
 * setup as it stands (ADR-0099 amendment 20). Its answer is the verdict there, with no Yes and no No, since it asks neither. */
const CHECKED = /^\s*(?:(?:please|now|then|and|so|ok|okay|let['’]?s|(?:can|could|would|will)\s+(?:you|we|i))[\s,]+)*(?:re-?)?(?:check|verify|evaluate|assess|judge)\b|\b(?:it|this|that|the\s+(?:coupon|plate|part|laminate|specimen))\s+(?:to\s+be\s+)?(?:checked|verified|evaluated|assessed|judged)\b/i;
const asksChecked = (text: string): boolean => CHECKED.test(text) && !OF_A_VALUE.test(text) && namesLevel(askedLevel(text));
const OF_A_VALUE = /\b(?:stress(?:es)?|strains?|deflections?|displacements?|setup|run)\b/i;

export type FailureAnswer = {
  answer: Answer;
  /** The criterion the sentences speak of: the one the message names, else the one that governs. */
  row: AnswerRow;
  /** A criterion the message names that this result does not hold, by its name; the governing one is spoken of in its place. */
  missing: string | null;
  /** The kind of loading the result was solved in, as its test names it ("tension", "bending"); null of a plate or an imported
   * model, whose loads are its own. */
  loading: string | null;
  /** What a plate or an imported model was loaded with; null for a coupon, or where its result does not say. */
  own?: OwnLoading | null;
  /** Whether it was solved with an open hole; null where the result does not say. */ hole?: boolean | null;
};

/** The kind of loading a result was solved in, from the test the package names in it, never from the form or the question. */
export const loadingOf = (fields: Fields): string | null => /\b(tension|compression|bending|shear)$/i.exec(fields.coupon?.test ?? "")?.[1] ?? null;

/** The line said when the criterion a message names is not in the result: for Tsai-Wu, that it needs the interaction term f12* and where
 * it is given (ADR-0099 amendment); for another, only that it is not in the result. The governing criterion is spoken of in its place. */
export function missingLine(missing: string): string {
  return missing === CRITERION_NAMES.tsai_wu
    ? "Tsai-Wu is not in this result: it is worked when the interaction term f12* is given under Layup and material, with every criterion or Tsai-Wu chosen. The governing criterion is shown."
    : `${missing} is not in this result, so the governing criterion is shown.`;
}

/** Why a solved result holds no failure of a ply, and what gives one: solved with no strengths or no criterion, running it again as it is
 * changes nothing (ADR-0144 amendment 45); null for a result that worked one but keeps no answer of it, solved before the package wrote one. */
export function noFailureLine(fields: Fields): string | null {
  const { fpf, isotropic } = fields.summary;
  if (fpf && Object.keys(fpf).length) return null;
  return isotropic ? "This result cannot say whether it fails, or at what load: the yield and failure of an isotropic material are not worked out here."
    : "This result cannot say whether a ply fails, or at what load: it was solved without ply strengths or without a failure criterion. "
      + "Give F1t, F1c, F2t, F2c and F6 of this ply under Material, then run it again.";
}

/** Whether the result was solved with an open hole, as its title says; null for one with no title of the package's own, such as an imported file. */
export function holeOf(fields: Fields): boolean | null {
  const title = fields.coupon?.kind === IMPORTED_KIND ? null : /^[^:]*:\s+(.+)$/.exec(fields.coupon?.title ?? "")?.[1] ?? null;
  return title === null ? null : /\d[\d.]*\s*(?:mm|in)\s+hole\b/.test(title);
}
/** The width in mm of a coupon as wide at its middle as at its ends; undefined for another shape, a plate or an imported model. */
function widthOf(fields: Fields): number | undefined {
  if (loadingOf(fields) === null || !fields.mesh?.nodes.length) return undefined;
  const { nodes } = fields.mesh, unit = unitOf(fields.labels.length ?? "");
  if (unit?.[1] !== "length") return undefined;
  const range = (of: readonly (readonly number[])[], axis: number) => of.reduce(([low, high], n) => [Math.min(low, n[axis]), Math.max(high, n[axis])], [Infinity, -Infinity]);
  const [low, high] = range(nodes, 0), [bottom, top] = range(nodes, 1), middle = (bottom + top) / 2;
  const [left, right] = range(nodes.filter((n) => Math.abs(n[1] - middle) <= 0.05 * (top - bottom)), 0);
  return high > low && Math.abs(right - left - (high - low)) <= 0.005 * (high - low) ? (high - low) * unit[2] : undefined;
}

/** The package's answer for a question of failure; null for a result solved before the package wrote one. */
export function failureAnswer(fields: Fields, text: string): FailureAnswer | null {
  const held = answerOf(fields);
  if (!held) return null;
  const answer = { ...held, widthMm: widthOf(fields) }, named = criterionNamed(text);
  const row = named ? answer.rows.find((r) => r.criterion === named) : undefined;
  return { answer, row: row ?? answer.earliest, missing: named && !row ? CRITERION_NAMES[named] ?? named : null, loading: loadingOf(fields), own: ownLoading(fields), hole: holeOf(fields) };
}

/** A criterion named by its words ("max stress", "Tsai-Hill"): with a word of failure, the message asks the criterion's first ply, never a
 * table of the largest stresses (ADR-0099 amendment 4). */
export const namesCriterion = (text: string): boolean => criterionNamed(text) !== null;

const ASKS_FAILS = /^\s*(?:does|do|did|will|would|is|are|can|could)\s+(?:it|this|that|the\s+(?:coupon|laminate|specimen|part|model|plate|panel|sample)|any\s+ply|anything)\s+(?:going\s+to\s+)?(?:fail|break|crack|give\s+way)\b(?!\s+to\s+(?:fail|break|crack|give)\b)/i;
const ASKS_HOLDS = /^\s*(?:does|do|did|will|would|is|are|can|could)\s+(?:it|this|that|the\s+(?:coupon|laminate|specimen|part|model|plate|panel|sample))\s+(?:still\s+)?(?:going\s+to\s+)?(?:be\s+)?(?:hold|survive|pass|safe|strong\s+enough|ok|okay|fine|good|all\s*right|adequate|acceptable|enough|make\s+it(?=\s*(?:[?.!,;]|$|(?:at|with|under|to|if)\b)))\b/i;

/** Whether it bears a load it names ("can it take twice the load?"), and whether it has a factor of safety it names ("does it meet a safety
 * factor of 1.5?", "is the safety factor at least 2?"): questions of holding, at that level alone. */
const BEARS = /^\s*(?:does|do|did|will|would|can|could|is)\s+(?:it|this|that|we|the\s+(?:coupon|laminate|specimen|part|model|plate|panel|sample))\s+(?:still\s+)?(?:able\s+to\s+)?(?:take|carry|bear|support|withstand|stand|handle|resist|cope)\b/i;
const MEETS = /^\s*(?:does|do|did|will|would|can|could|is|are|has|have)\b(?!.*(?:\b(?:below|under|less|lower|smaller|not|never)\b|n['’]t\b)).*\b(?:meets?|met|ha(?:ve|s)|reach(?:es|ed)?|achieve[sd]?|keeps?|kept|satisf\w+|gives?|at\s+least|above|over|more\s+than|greater\s+than|higher\s+than)\b/i;
/** The words of failing that a question of holding may carry: the other half of it ("or does it fail?"), what must not come ("without breaking"),
 * and the name of a criterion or of a first failure it is asked before. */
const FAILS_BESIDE = new RegExp([String.raw`\b(?:without|and\s+not|but\s+not|not)\s+(?:(?:it|the|a|any|ever|first|ply|coupon|plate|part|matrix|fib(?:re|er)|to)\s+)*${FAILS}`,
  String.raw`(?:\bor|[,;:.?!])\s+(?:(?:does|do|will|would|is|can|could)\s+(?:${IT}|any\s+ply)\s+(?:(?:going|about)\s+to\s+)?)?${FAILS}`, String.raw`\bbefore\s+(?:(?:it|the|a|any|first|ply|coupon|plate|part|laminate|specimen)\s+)*${FAILS}`,
  String.raw`\bagainst\s+(?:(?:the|a|any|first|ply)\s+)*${FAILS}`, String.raw`\bfailure\s+(?:criteri\w*|theor\w*|ind(?:ex|ices))`].map((p) => `(?:${p})`).join("|"), "gi");
const FAILS_IN = new RegExp(String.raw`\b${FAILS}\b`, "i");
/** "Does it take 5 kN to break it?" asks which load breaks it, and "is it enough to make it fail?" whether that load does: neither asks whether it
 * holds, and a yes to one is a no to the other. So a question of holding that speaks of failing in any other way gets no yes and no no, and so
 * does "does it take" a load "to" do something, or "before" it fails, which may be either. */
const TAKES_TO = new RegExp(String.raw`^\s*(?:does|do|did|will|would)\s+${IT}\s+(?:still\s+)?take\b[^]*(?:\bto\s+(?!(?:the|its|an?|each|both|either|one|\d)\b)[a-z]|\bbefore\b)`, "i");
/** Another question asked behind it, "does it hold, and which ply fails first?". */
const ASKED_NEXT = new RegExp(String.raw`(?:\s*[,;:.?!]\s*(?:(?:and|or|but)\s+)?|\s+(?:and|or|but)\s+)(?:if\s+(?:not|so)\b|(?:which|what)\b(?!\s+${FAILS})|how\b|where\b|when\s+(?:does|do|will|would)\b|(?:does|do|will|would|is|are|can|could)\b(?!\s+(?:it|that|this)\s+(?:what|enough|the)\b))[^]*$`, "i");
const breaksIt = (clause: string): boolean => {
  const asks = clause.replace(ASKED_NEXT, " ");
  return FAILS_IN.test(asks.replace(FAILS_BESIDE, " ")) || TAKES_TO.test(asks);
};
const asksHolds = (clause: string, level: AskedLevel): boolean => ASKS_HOLDS.test(clause) || (namesLevel(level) && BEARS.test(clause)) || (level.safety !== null && !level.quantities.length && !OF_A_VALUE.test(clause) && MEETS.test(clause));

/** What a question puts first, before what it asks: "if I double the load, does it fail?", "at 50 kN will it hold?". */
const CONDITION = /^\s*(?:(?:and|so|but|then)\s+)?(?:(?:if|with|under)\b|at\s+(?!what\b|which\b)|when\s+(?:i|we|you|it|the)\b).*?[\s,]+(?=(?:does|do|will|would|is|can|could)\s+(?:it|this|that|the|any)\b)/i;

/** The clause of a message that asks whether it holds or fails, wherever it stands: "a factor of 3 is required. Does it fail?", "we want
 * twice the load, is it ok?". Null where none does. */
function verdictClause(message: string): string | null {
  const from = [message.replace(CONDITION, ""), ...[...message.matchAll(/[.,;:!?]\s+(?:(?:and|so|but|then)\s+)?(?=(?:does|do|did|will|would|is|are|can|could)\b)/gi)].map((m) => message.slice(m.index + m[0].length))];
  const level = askedLevel(message);
  return from.find((clause) => ASKS_FAILS.test(clause) || asksHolds(clause, level)) ?? null;
}

/** Whether a message asks if it holds or fails, wherever the clause stands: "if I pull it, does it hold?". */
export const asksVerdict = (text: string): boolean => verdictClause(text) !== null;

/** The level a question of failure names (ADR-0099 amendment 12), against the load the result is solved at: `times` is null where the two
 * cannot be compared, and `other` says it is not the applied load. */
export type FailureLevel = { asked: AskedLevel; times: number | null; other: boolean };

/** The level a message names beside a result: "at 50 kN" on a coupon pulled to 1 mm is that force over the reaction. With nonlinear
 * geometry no multiple of the load is worked out, so another level cannot be compared (ADR-0142). */
export const failureLevel = (text: string, answer: Answer): FailureLevel => failureLevelOf(askedLevel(text), answer);
/** The load a result is solved at and its reaction, in base units; empty where several loads are scaled together. */
function appliedOf(answer: Answer): { dimension: Dimension; base: number }[] {
  const now = answer.appliedNow, applied: { dimension: Dimension; base: number }[] = [];
  const add = (value: number, unit: string) => { const read = unitOf(unit); if (read) applied.push({ dimension: read[1], base: Math.abs(value) * read[2] }); };
  if (now) {
    add(now.applied, answer.appliedUnit);
    if (answer.control !== "force") add(now.reaction, answer.forceUnit);
  }
  return applied;
}
/** Whether loads stated are the one the result is solved at; null where that is not one load of their kind. */
const ownLoads = (answer: Answer): OwnLoads => (loads) => {
  const applied = appliedOf(answer).filter((a) => loads.some((q) => q.dimension === a.dimension));
  return applied.length ? loads.every((q) => applied.some((a) => a.dimension === q.dimension && Math.abs(a.base - q.base) <= 0.005 * Math.max(a.base, q.base))) : null;
};
/** A mass borne, in newtons by the kilogram. */
const G = 9.80665;
/** A mass stated as a load is its weight, and a load per width is that times the coupon's width; each is said beside it: "2 tonnes (19.61 kN)",
 * "50 kN/cm (125 kN over the 25 mm width)". One per width stays as it is where the width is not one, and is then not compared. */
const asForce = (asked: AskedLevel, width: number | undefined): AskedLevel => ({ ...asked, quantities: asked.quantities.map((q) => q.dimension === "running load" && width
  ? { ...q, dimension: "force", base: q.base * width, words: `${q.words} (${shown(q.base * width / 1e3, 4)} kN over the ${shown(width, 4)} mm width)` } : q.dimension !== "mass" ? q
  : { ...q, dimension: "force", base: q.base * G, words: `${q.words} (${shown(q.base * G / 1e3, 4)} kN)` }) });
function failureLevelOf(stated: AskedLevel, answer: Answer): FailureLevel {
  const asked = asForce(stated, answer.widthMm);
  const applied = appliedOf(answer);
  const times = asked.of && !asked.quantities.length ? null : multipleOf(asked, applied);
  const other = namesLevel(asked) && (times === null || Math.abs(times - 1) > 0.005);
  return { asked, times: other && answer.followed ? null : times, other };
}

/** A yes-or-no question of failure answered Yes or No (ADR-0099 amendment 4): "does it fail?" is "No, the coupon holds" when the first
 * ply fails above the applied load, "will the coupon hold?" is "Yes, the coupon holds", and of a plate's result "the plate holds".
 * "Is it safe?" is answered with the verdict and no Yes (ADR-0139). A question that names another level ("at 50 kN", "at twice the load",
 * "with a safety factor of 1.5") is answered at that level, or with neither Yes nor No where the two cannot be compared (amendment 12).
 * Every verdict says the case it is of, the loading and the load of the result itself, whatever the question named and however it was
 * said (amendment 20): "Yes, the coupon holds in tension at 1 mm, 16220 N". Null for any other question. */
export function failureVerdict(message: string, found: FailureAnswer, print: (value: number) => string = (value) => shown(value, 4)): string | null {
  const verdict = plainVerdict(message, found, print);
  return verdict !== null && leftOf(message, found).length ? "The question may mean another case" : verdict;
}
const solvedAs = (found: FailureAnswer) => ({ ...(found.loading ? { kinds: [found.loading.toLowerCase()] } : found.own ?? { kinds: [] }), hole: found.hole });
/** The words of a question that name neither the case solved nor a level the page judges ("harder", "widthwise"): beside one no yes, no no and no
 * "holds" is said (ADR-0099 amendment 20). A question that asks no yes or no may speak of the failure itself. */
const leftOf = (message: string, found: FailureAnswer, verdict = plainVerdict(message, found) !== null): string[] => leftUnread(message, solvedAs(found), verdict);
/** What is said in place of a verdict beside such words: the load solved and its margin. */
function mayMeanAnother(asked: string, left: string[], found: FailureAnswer, print: (value: number) => string): string {
  const { answer, row } = found, at = appliedLoading(answer, print) ?? loadWords(answer);
  const margin = answer.notKnown ? "" : answer.followed ? ` There the failure index is ${print(row.index)}, by ${inSentence(row.name)}.`
    : ` There the margin of safety is ${print(row.factor)} / 1 - 1 = ${print(row.factor - 1)}, by ${inSentence(row.name)}.`;
  const words = listed(left.map((said) => `“${said}”`)), verdict = plainVerdict(asked, found) !== null;
  const change = askedLevel(asked), it = `It is solved${found.loading ? ` in ${found.loading}` : ""} at ${at}.${margin}`;
  if (change.change) return `${askForNumber(change)} ${it}`;
  return `${verdict ? `This page cannot tell what ${words} would change, so it gives no yes and no no.` : `The question may mean another case: this page cannot tell what ${words} would change.`} ${it}`;
}
function plainVerdict(message: string, found: FailureAnswer, print: (value: number) => string = (value) => shown(value, 4)): string | null {
  const text = verdictClause(message) ?? message.replace(CONDITION, "");
  const level = failureLevel(message, found.answer), noun = found.answer.noun;
  const fails = level.other && level.times !== null ? found.row.factor < level.times : found.row.fails;
  const own = appliedLoading(found.answer, print) ?? (found.answer.everyLoad ? "the applied loads" : "the applied load");
  const at = `${found.loading ? ` in ${found.loading}` : ""} at ${level.other ? levelWords(level.asked) : own}`;
  // the answer beside a hole not known from its mesh (ADR-0030 amendments 12 and 13): neither Yes nor No; at a plate's corner of the supports,
  // not known from the model itself (amendment 17)
  const unknown = found.answer.notKnown, from = found.answer.plateStudy?.corner ? "model" : "mesh";
  const asks = DECIDES.test(text) || ASKS_FAILS.test(text) || asksHolds(text, level.asked), checked = !asks && asksChecked(message);
  if ((asks || checked) && level.other && level.times === null && !unknown) return `Not compared at ${levelWords(level.asked)}`;
  if (DECIDES.test(text)) return unknown ? `Whether it holds is not known from this ${from}` : fails ? `It fails${at}` : `The ${noun} holds${at}`; // no Yes: see decidesNote
  if (checked) return unknown ? `Whether it holds is not known from this ${from}` : fails ? `The ${noun} fails${at}` : `The ${noun} holds${at}`;
  if (ASKS_FAILS.test(text)) return unknown ? `Not known from this ${from}` : fails ? `Yes, it fails${at}` : `No, the ${noun} holds${at}`;
  // beside words the page does not read it asks back, as any question of holding does (leftOf)
  if (breaksIt(text) && !leftUnread(message, solvedAs(found), true).length) return null;
  if (asksHolds(text, level.asked)) return unknown ? `Not known from this ${from}` : fails ? `No, it fails${at}` : `Yes, the ${noun} holds${at}`;
  return null;
}

/** The load a result is solved at, in words. */
export const loadWords = (answer: Answer): string => (answer.everyLoad ? "the applied loads" : "the applied load");

/** What a question of safety, airworthiness or sign-off is told beside the verdict (ADR-0139): the analysis does not decide it. */
export function decidesNote(text: string, found: FailureAnswer | null = null): string | null {
  const level = found && failureLevel(text, found.answer);
  if (found && DECIDES.test(text) && leftOf(text, found).length) return "Whether it may be used, flown or signed off is the engineer's call.";
  return DECIDES.test(text) ? `Whether it may be used, flown or signed off is the engineer's call: this is the analysis's verdict at ${level?.other && level.times !== null ? levelWords(level.asked) : "the applied load"}.` : null;
}

/** The margin of safety of a strength ratio at a factor of safety, ratio / factor - 1, in words. */
export function marginWords(ratio: number, factor: number, criterion: string, print: (value: number) => string = (value) => shown(value, 3), at = `a factor of safety of ${print(factor)}`): string {
  const margin = ratio / factor - 1;
  return `Margin of safety at ${at}: ${print(ratio)} / ${print(factor)} - 1 = ${print(margin)}, by ${criterion}${margin < 0 ? `: negative, so a ply fails ${at.startsWith("a factor") ? "at the loads stated times that factor" : "there"}` : ""}.`;
}

/** A criterion's name inside a sentence: "maximum stress", "Tsai-Wu". */
const inSentence = (name: string): string => name.replace(/^Maximum/, "maximum");

/** What a question of a margin of safety is told beside the answer: the margin where the question states its factor of safety
 * (amendment 17), else that the result gives the load factor, not a margin; and any question whose multiple of the load is not read as
 * one number is asked for it. */
export function marginNote(text: string, found: FailureAnswer, print: (value: number) => string): string | null {
  const { asked, times, other } = failureLevel(text, found.answer);
  if (asked.unread !== null) return askForNumber(asked);
  if (!/\bmargins?\b/i.test(text)) return null;
  if ((asked.safety !== null || other) && times !== null && !found.answer.followed && !found.answer.notKnown) return marginWords(found.row.factor, times, inSentence(found.row.name), print, levelWords(asked));
  if (other) return `No margin of safety at ${levelWords(asked)}: this result is not compared with it. The first ply fails at ${print(found.row.factor)} × ${loadWords(found.answer)}, by ${found.row.name}.`;
  return found.answer.followed // nonlinear geometry: no multiple of the load is the load at failure (ADR-0142)
    ? `No margin of safety is worked out here: the failure index is ${print(found.row.index)} at the applied load, by ${found.row.name}.`
    : `No margin of safety is worked out here: the first ply fails at ${print(found.row.factor)} × the applied load, by ${found.row.name}.`;
}

/** What every answer of failure of the coupon and the plate says of the level it was judged at (ADR-0099 amendment 22), so that no Yes, No or
 * margin leaves without its load and its factor of safety, whatever words asked for it. `first` stands right under the heading: the verdict
 * at a level this message or an earlier one states and the heading does not answer, or that it was not judged at it. `margin` is the
 * margin's own line where one is asked for. `basis` is always there, but where whether it holds is not known. `checked` is always there: which
 * ways of failing the result checked, and that no other was (amendment 23). */
export type Judged = { first: string[]; margin: string | null; basis: string | null; checked: string };
export function judged(text: string, found: FailureAnswer, print: (value: number) => string, before: readonly string[] = [], heads = true): Judged {
  const { answer, row } = found, level = failureLevel(text, answer), load = loadWords(answer);
  const left = leftOf(text, found);
  if (heads && left.length) return { first: [mayMeanAnother(text, left, found, print)], margin: null, basis: answer.notKnown ? null : `The numbers here are at ${load}, ${DECIDES.test(text) ? "with no factor added" : "with no factor of safety"}.`, checked: answer.checked };
  const comparable = !answer.followed && !answer.notKnown, headed = heads && failureVerdict(text, found) !== null, first: string[] = [];
  const at = (times: number, words: string) => `${words} the ${heads ? `${answer.noun} ${row.factor < times ? "fails" : "holds"}: margin of safety` : "margin of safety of what was checked is"} ${print(row.factor)} / ${print(times)} - 1 = ${print(row.factor / times - 1)}, by ${inSentence(row.name)}.`;
  let margin = marginNote(text, found, print);
  if (level.asked.unread !== null || (margin !== null && level.other)) { first.push(margin!); margin = null; }
  else if (level.other && !headed && !CONFIRMS.test(text)) first.push(level.times !== null && comparable ? at(level.times, `At ${levelWords(level.asked)}`) : `Not compared at ${levelWords(level.asked)}: the answer here is at ${load}.`);
  // of several loads the verdict is the largest one's, and the smallest one, or the load it was changed from, has its own
  if (level.asked.also !== undefined && level.times !== null && comparable) first.push(at(level.times * level.asked.also / level.asked.times, `At ${print(level.asked.also)} × the load`));
  const solvedAt = appliedLoading(answer, print), kept = `${load}${solvedAt ? `, ${solvedAt}` : ""}`;
  for (const stated of statedLevels(text, before, ownLoads(answer))) {
    const read = stated.level === null || stated.level.unread !== null ? null : failureLevelOf(stated.level, answer);
    if (read && !read.other && read.asked.safety === null) continue; // the load the result is solved at
    const times = read && comparable ? read.times : null;
    // the engineer's own words, and the number of times the load they are compared at; a load no reader reads may be the one solved
    if (times !== null) first.push(at(times, `${saidBefore(stated)} At that, ${print(times)} × ${load},`));
    else first.push(stated.load ? `${saidBefore(stated)} The answer here is at ${kept}.` : notJudgedAt(stated));
    if (margin?.startsWith("No margin") && times !== null) margin = null; // it is worked out in that line
  }
  // an answer to "is it safe?" does not use the word itself (ADR-0139)
  const none = DECIDES.test(text) ? "with no factor added" : "with no factor of safety";
  const same = level.other && level.times !== null && headed ? `The verdict is at ${levelWords(level.asked)}; the other numbers are at ${load}, ${none}.` : `Judged at ${load}, ${none}.`;
  return { first, margin, basis: answer.notKnown ? null : same, checked: answer.checked };
}

/** The answer to a question that names a way of failing the result does not check (ADR-0099 amendment 24): that it is not checked, neither a
 * yes nor a no, then what was checked and what was found there, at the load and the factor that is judged at. `elsewhere`: what is said of
 * another case the question names too, in place of a verdict of this one. `found` is null where the page has no verdict of its own to give.
 * `rest`: the question without those ways; where words of it are not understood, no load it names is judged. */
export function wayAnswer(rest: string, ways: readonly Way[], found: FailureAnswer | null, print: (value: number) => string, before: readonly string[] = [], elsewhere: string | null = null): { title: string; lines: string[] } {
  const words = wayWords(ways, found?.answer.noun ?? "part", "in this result");
  if (!found) return { title: words.heading, lines: [words.line, ...(elsewhere ? [elsewhere] : [])] };
  if (elsewhere) return { title: words.heading, lines: [words.line, elsewhere, found.answer.checked] };
  const lines = failureLines(found, print, rest, false), level = judged(rest, found, print, before, false), decides = decidesNote(rest, found), left = leftOf(rest, found);
  const first = level.first.length && left.length ? [mayMeanAnother(rest, left, found, print)] : level.first;
  return { title: words.heading, lines: [words.line, `In what was checked: ${lines.headline.replace(/^P/, "p").replace(/^N/, "n")}, ${lines.loading.charAt(0).toLowerCase()}${lines.loading.slice(1)}`, ...first,
    ...(lines.notKnown ? [lines.notKnown] : []), ...(level.basis ? [level.basis] : []), level.checked, ...(decides ? [decides] : [])] };
}

/** The same of a plan's answer step, whose question no router reads; null for a question that names no such way. */
export function wayStepAnswer(question: string, fields: Fields, print: (value: number) => string): { state: "done"; heading: string; more: string[]; note: null } | null {
  const way = wayAsked(question, { of: "plies", modes: fields.element?.modes ?? [] }, asksFailure(question));
  if (!way) return null;
  const said = wayAnswer(way.rest, way.ways, failureAnswer(fields, question), print);
  return { state: "done", heading: said.title, more: said.lines, note: null };
}

/** A ply as the answer names it: "ply 4 (90°)", with its face on a shell. */
export const plyWords = (r: { ply: number; angle: number; face: string | null }): string => `ply ${r.ply} (${r.angle}°)${r.face ? `, ${r.face} face` : ""}`;

/** The loading at first-ply failure: the applied quantity and, under a displacement, the reaction with it. */
export function failureLoading(answer: Answer, row: AnswerRow, print: (value: number) => string): string | null {
  if (row.applied === null) return null;
  const reaction = answer.control !== "force" && row.reaction !== null ? `, ${print(Math.abs(row.reaction))} ${answer.forceUnit}` : "";
  return `${print(Math.abs(row.applied))} ${answer.appliedUnit}${reaction}`;
}

/** The loading as applied, in the words of `failureLoading`: "1 mm, 22740 N". Null where several loads are scaled together. */
export function appliedLoading(answer: Answer, print: (value: number) => string): string | null {
  const now = answer.appliedNow;
  if (!now) return null;
  const reaction = answer.control !== "force" ? `, ${print(Math.abs(now.reaction))} ${answer.forceUnit}` : "";
  return `${print(Math.abs(now.applied))} ${answer.appliedUnit}${reaction}`;
}

const CONFIRMS = /^\s*(?:so\b|then\b|does (?:it|this|that) mean\b|do you mean\b|you mean\b|meaning\b|in other words\b|is (?:it|that) (?:right|true|correct)\b|am i right\b|if i understand\b)/i;
const NUMBER = /\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?/g;

const FAIL_WORD = /\b(?:fail\w*|break\w*|broke)\b/i;
// a statement that denies, or says the failure has happened or lies on one side of a number, is not judged by its numbers alone
const DENIES = /\b(?:not|no|never|none|already|before|below|under|less|has failed|have failed)\b|n't\b|n’t\b/i;
const PLY_NAMED = /\b(?:ply|layer|lamina)\s*#?\s*(\d+)/gi;

/** Whether a message states the answer back and asks if it is so ("does it mean that at 1 mm it carries 22740 N, but first ply failure
 * is at 23450 N"), and states it right. The page reads no meaning, so the test is strict and of printed numbers alone: every number
 * before the word of failure is the applied loading's, every number after it is the loading's at first-ply failure or the factor, at
 * least one stands after it, a ply it names is the one that fails, and it denies nothing ("not", "already", "before"). Only then may the answer open with "Yes" (ADR-0099 amendment 3);
 * anything else gets the answer with both loadings and no yes or no. */
export function confirmsFailure(text: string, found: FailureAnswer, print: (value: number) => string): boolean {
  if (!CONFIRMS.test(text) || DENIES.test(text) || leftOf(text, found, false).length) return false;
  const { answer, row } = found;
  const now = answer.appliedNow;
  if (!now || row.applied === null || answer.followed) return false;
  const plies = new Set([row.ply, ...row.tied]);
  for (const named of text.matchAll(PLY_NAMED)) if (!plies.has(Number(named[1]))) return false;
  const bare = text.replace(PLY_NAMED, " ").replace(/\bfirst[- ]ply\b/gi, " ");
  const at = bare.search(FAIL_WORD);
  if (at < 0) return false;
  const shown = (...values: (number | null)[]) => new Set(values.filter((v): v is number => v !== null).map((v) => Number(print(Math.abs(v)))));
  const numbers = (part: string) => (part.match(NUMBER) ?? []).map((n) => Number(n.replace(/,/g, "")));
  const [applied, failing] = [shown(now.applied, now.reaction), shown(row.factor, row.applied, row.reaction)];
  const [before, after] = [numbers(bare.slice(0, at)), numbers(bare.slice(at))];
  return after.length > 0 && before.every((n) => applied.has(n)) && after.every((n) => failing.has(n));
}

/** Whether a message states the answer back as `confirmsFailure` reads it, with a number that is not the answer's: it is answered "No",
 * with the loadings as they are (ADR-0099 amendment 4). */
export function contradictsFailure(text: string, found: FailureAnswer, print: (value: number) => string): boolean {
  if (!CONFIRMS.test(text) || DENIES.test(text) || !found.answer.appliedNow || found.row.applied === null || found.answer.followed || leftOf(text, found, false).length) return false;
  const bare = text.replace(PLY_NAMED, " ").replace(/\bfirst[- ]ply\b/gi, " ");
  const at = bare.search(FAIL_WORD);
  return at >= 0 && /\d/.test(bare.slice(at)) && !confirmsFailure(text, found, print);
}

export type FailureLines = {
  /** The answer: "Ply 4 (90°) fails first". */
  headline: string;
  /** At what loading, and the verdict: "At 1.032 × the applied load (1.032 mm, 16740 N). The coupon holds." ("The plate holds." of a plate). */
  loading: string;
  /** The loading as applied, beside it, so the two states are read together: "Applied: 1 mm, 16210 N." Null where several loads are scaled. */
  applied: string | null;
  /** The same answer to a message that stated it back and asked if it is so (`confirmsFailure`): "At the applied 1 mm, 16210 N no ply
   * has failed. Ply 4 (90°) fails first at 1.032 × that: 1.032 mm, 16740 N." Null where the two loadings are not both written. */
  confirmed: string | null;
  /** What it rests on, as short labels: the criterion, the mode, the element, where it is read, the plies tied. */
  facts: string[];
  /** Why whether it holds is not known from this mesh (`holeStudyWords`, `bendStudyWords`, `plateStudyWords` or `holePeakWords`, ADR-0030
   * amendments 12, 13, 16 and 17); null otherwise. */
  notKnown: string | null;
};

/** The answer in three short lines. Every number is the package's, printed by `print`; nothing is computed here. Beside a verdict at
 * another level (`text`, `failureLevel`) the lines say theirs is at the applied load, and beside words not understood they say no verdict. */
export function failureLines(found: FailureAnswer, print: (value: number) => string, text = "", heads = true): FailureLines {
  const { answer, row } = found;
  const here = text && failureLevel(text, answer).other ? " at the applied load" : "";
  const says = (sentence: string): string => (!heads || (text && leftOf(text, found).length) ? "" : ` ${sentence}`);
  const times = answer.everyLoad ? "every applied load" : "the applied load";
  const at = failureLoading(answer, row, print);
  const facts = [row.name, modeWords(row.mode).replace(/^the /, ""), `element ${row.label.split(".").pop()}`, answer.basisWords.replace(/^the /, "")];
  if (row.tied.length) facts.push(`tied with ${row.tied.length > 1 ? "plies" : "ply"} ${row.tied.join(", ")}`);
  const now = appliedLoading(answer, print);
  const unknown = answer.notKnown; // the answer is not known from its mesh (ADR-0030 amendments 12, 13 and 16)
  const state = row.fails ? `${plyWords(row)} has already failed: it fails first` : `no ply has failed. ${plyWords(row).replace(/^p/, "P")} fails first`;
  if (answer.followed) {
    // nonlinear geometry (ADR-0142): the answer does not scale, so the load at failure is the share the solve itself passed, or none
    const reached = row.fraction !== null && row.between
      ? `At about ${percentOf(row.fraction)} of the applied load${at ? ` (${at})` : ""}, between the load levels at ${percentOf(row.between[0])} and ${percentOf(row.between[1])}.${says(`The ${answer.noun} fails.`)}`
      : `Its failure index is ${print(row.index)} at the applied load.${says(`The ${answer.noun} ${row.fails ? "fails" : "holds"}.`)} With nonlinear geometry the answer does not scale with the load, so no load at failure is given: raise the load to find it.`;
    return { headline: row.fails ? `${plyWords(row).replace(/^p/, "P")} fails first` : `No ply fails: ${plyWords(row)} is the closest`, loading: reached,
      applied: now ? `Applied: ${now}.` : null, confirmed: null, facts: [...facts, "nonlinear geometry"], notKnown: null };
  }
  return {
    headline: `${plyWords(row).replace(/^p/, "P")} fails first`,
    loading: `At ${print(row.factor)} × ${times}${at ? ` (${at})` : ""}.${says(`The ${answer.noun} ${unknown ? `reads as ${row.fails ? "failing" : "holding"}, but whether it holds is not known from this ${answer.plateStudy?.corner ? "model" : "mesh"}` : `${row.fails ? "fails" : "holds"}${here}`}.`)}`,
    applied: now ? `Applied: ${now}.` : null,
    confirmed: now && at ? `At the applied ${now} ${state} at ${print(row.factor)} × that: ${at}.` : null,
    facts, notKnown: !unknown ? null : answer.holeStudy ? holeStudyWords(answer.holeStudy, true, print)
      : answer.bendStudy ? bendStudyWords(answer.bendStudy, true, print) : answer.plateStudy ? plateStudyWords(answer.plateStudy, true, print)
      : answer.holePeak ? holePeakWords(answer.holePeak, print) : null,
  };
}

/** The question of an answer step that asks the first ply to fail and nothing more, in the words a plan writes it in: a confirmed
 * reading's own ("Which ply fails first by Tsai-Wu, and at what load?", with the factor of safety wanted after it), or a planner's. */
const FIRST_PLY_STEP = /^\s*which\s+ply\s+fails\s+first(\s+by\s+[^,?]+)?(?:,?\s+and\s+at\s+(?:what\s+load|(how\s+many\s+times\s+the\s+load)))?\s*\?(\s*a\s+factor\s+of\s+safety\s+of\s+\S+\s+is\s+wanted\.)?\s*$/i;

/** A plan's answer step of the first ply to fail, answered from the package's own first-ply failure as the chat answers it, with no
 * model (ADR-0099 amendment 17): the ply, the criterion it is judged by and the load in the heading; then the verdict, the margin at a
 * factor of safety the step states, a criterion reached earlier than the one named, and what is not known. Null for any other question,
 * one by a criterion the page does not know, and a result with no first-ply failure: those are answered as before. */
export function failureStepAnswer(question: string, fields: Fields, print: (value: number) => string): { state: "done"; heading: string; more: string[]; note: string } | null {
  const step = FIRST_PLY_STEP.exec(question);
  if (!step || (step[1] && !criterionNamed(step[1]))) return null;
  const found = failureAnswer(fields, step[1] ?? "");
  if (!found) return null;
  const { answer, row } = found, lines = failureLines(found, print), by = inSentence(row.name);
  const safety = step[3] ? askedLevel(step[3]).safety : null, scales = !answer.followed && !answer.notKnown;
  const load = answer.followed ? null : step[2] || row.applied === null ? `${print(row.factor)} × ${answer.everyLoad ? "every load" : "the load"}` : `${print(Math.abs(row.applied))} ${answer.appliedUnit}`.trim();
  const first = answer.earliest;
  const more = [
    lines.loading,
    lines.applied,
    answer.checked,
    safety === null ? null : !scales ? `Whether it keeps the factor of safety of ${print(safety)} wanted is not worked out here.`
      : `The ${answer.noun} ${row.factor >= safety ? "keeps" : "does not keep"} the factor of safety of ${print(safety)} wanted.`,
    safety !== null && scales ? marginWords(row.factor, safety, by, print) : null,
    row.held,
    lines.notKnown,
    first.criterion === row.criterion ? null
      : `${first.name} is reached earlier, ${answer.followed ? `with a failure index of ${print(first.index)}` : `at ${print(first.factor)} × the load`}, in ${plyWords(first)}.`,
    found.missing ? missingLine(found.missing) : null,
  ];
  return { state: "done", heading: answer.followed ? `${lines.headline}, by ${by}` : `Ply ${row.ply} (${row.angle}°) fails first by ${by}, at ${load}`,
    more: more.filter((line): line is string => line !== null), note: `${lines.facts.join(" · ")}.` };
}
