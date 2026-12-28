import { aboutAsked, cadValueEdit, type AboutTopic } from "./chat-about";
import { askedLevel, levelWords, namesLevel, type AskedLevel } from "./asked-level";
import { asksOfPull } from "./part-progressive";
import { asksFailure, namesCriterion } from "./result-failure";
import { wayAsked, type Way } from "./way-asked";
import { statedLevels } from "./stated-level";
import { summaryAsked, type SummaryQuantity } from "./result-summary";
import { asksElement, readFollowUp, readResultQuestion, type ResultQuestion } from "./result-question";
import { asksWhy } from "./result-why";
import { asksPlace } from "./place-answer";
import { asksTrust } from "./trust-answer";
import { asksSuggestion } from "./result-suggestion";
import { asksWorking } from "./result-working";
import { isConditionOrLoad, setupAsked, termAsked, type FeaTerm, type TermQuestion } from "./fea-terms";
import { readIntent } from "./work-intent";
import { applyMessage, changesSetup, namesATest, caseLayups, isSwitchRequest, isUsUnits, readMessage, statedSystem, type ChatStep } from "./studio-chat";
import { isTestEnabled } from "./enabled-tests";
import { TOW_TEST } from "./studio-tow";
import type { UnreadLine } from "./proposals";
import { ownFromLibrary } from "./tension-screen";
import { spelled } from "./spelled";
import { LETTERED, otherCase, SHARE_OF_IT, type OtherCase, type SolvedCase } from "./other-case";
import { followsShape, unitLabels, unitsOf, type StudioForm } from "./studio-form";
import { emptyPlate, namesPlateEdit, PLATE_TEST, type PlateLists } from "./studio-plate";
import { asksPlateEdit, canBecomePlate, namesOffAxis, readPlateEdit } from "./plate-edits";
import { modelFileAsked } from "./model-file";
import { stepControlShown } from "./step-file";
import { ANSWERS, asksOfStatement, isQuestion, REPORTS } from "./ask-words";
import { followedAsked, type FollowedAsk } from "./followed-ask";
import type { ModelProgram } from "./studio-api";

/** Who answers a message in the coupon chat (ADR-0121): the page's own readers in a fixed order, then a model where one reads, then the
 * setup's patterns. `components/studio/coupon-chat.tsx` sends every message through `routeMessage` and answers by the route it returns, so
 * the question banks in `tests/assistant-questions/` try the very choice the page makes. Nothing here answers: it only names who does. */

/** A message that opens as a question: with results on the page it asks about them, and the setup's patterns do not read it, so "why is
 * ply 4 in compression?" never changes the test to compression (ADR-0100). */
export const ASKING = /^\s*(?:why|what|where|which|compare)\b/i;

/** A message that asks rather than tells (ADR-0121 amendment 2), in the words every chat of the workspace shares (`lib/ask-words.ts`). */
export { isQuestion };

/** A question of whether the setup is ready ("is it ready to run?", "is my setup ok?", "can I run it?", "what's missing?"): the setup is
 * checked and the answer opens with Yes or No (ADR-0121 amendment 2). */
const READY = [
  /^\s*(?:is|are)\s+(?:it|this|that|the\s+(?:setup|coupon|model|form)|my\s+(?:setup|coupon|model|form)|everything|all|we|i)\s+(?:all\s+)?(?:ready|ok|okay|good|fine|set|complete|done|right|correct|valid)\b/i,
  /^\s*(?:can|could|may)\s+(?:i|we|you)\s+(?:run|solve)(?:\s+(?:it|this|now|the\s+(?:analysis|model|coupon)))*\s*[?.!]*\s*$/i,
  /^\s*(?:ready(?:\s+to\s+(?:run|go|solve))?|good\s+to\s+go|all\s+set)\s*\?\s*$/i,
  /^\s*(?:is\s+)?(?:anything|something)\s+missing\b/i,
  /^\s*what(?:'s|’s|s|\s+is|\s+are)\s+(?:still\s+)?(?:missing|left)\b/i,
  /^\s*what\s+else\s+(?:do|does)\s+(?:you|it|i)\s+need\b/i,
  /^\s*(?:does|do)\s+(?:it|this|my\s+setup|the\s+setup|everything)\s+look\s+(?:ok|okay|good|right|fine)\b/i,
];
export const asksReady = (text: string): boolean => READY.some((p) => p.test(text));
/** Whether "is it ok?" beside a result asks if it holds: with a load or a factor of safety named, now or before; "ok to" only of a thing done to the
 * part ("ok to pull it harder"), never of the page's own ("ok to use this mesh", "ok to share it"). */
const FINE = String.raw`\b(?:ok|okay|good|fine)\s+`, ITS_SETUP = /\b(?:mesh|elements?|criteri(?:on|a)|setup|settings?|model|results?|numbers?|solver|units?|steps?)\b/i;
const DONE_TO_IT = new RegExp(String.raw`${FINE}to\s+(?:just\s+|also\s+)?(?:(?:pull|push|stretch|(?:over)?load|compress|squeeze|bend|twist|shear|press|test|rais|increas|reduc|lower|doubl|tripl|halv|hang|drill|cut|trim|heat|cool|freez|hit|drop|step|stand|walk|bolt|clamp|carr|hold|tak|support|leav|keep)\w*|use\s+(?:it|(?:the|this)\s+part)\b|\d|(?:apply|put|add|go|use|have)\b(?=.*(?:\b(?:load|force|pull|tension|weight|factor|times|twice|double)\b|\d\s*(?:k?n|lbf?|mm|%|x)\b)))`, "i");
const asksStrength = (text: string, before: readonly string[]): boolean => /\b(?:ok|okay|good|fine)\b/i.test(text) && !/\bsetup\b|\brun\b/i.test(text)
  && (statedLevels(text, before).length > 0 || DONE_TO_IT.test(text) || (new RegExp(`${FINE}(?:in|at|for|under|with|when|if|after|on|near|against|during)\\b`, "i").test(text) && !ITS_SETUP.test(text)));
/** "run it" alone: run when the setup is checked and ready, else check it and say what is still to fix. */
const BARE_RUN = /^\s*(?:run|solve|go|run\s+it|solve\s+it|run\s+(?:the\s+)?analysis|run\s+the\s+model)\s*[.!]*\s*$/i;
/** "check", and the ways it is mistyped. */
const CHECK = /^\s*(?:check|chek|chekc|cehck|chcek|chck|chk|check\s+setup|check\s+the\s+setup|check\s+it|verify(?:\s+(?:it|the\s+setup))?)\b/i;

/** Every route a message can take, in the order `routeMessage` tries them. A new route is a new way of answering, and the question banks
 * must ask at least one question that takes it (`tests/assistant-questions.test.ts`). */
export const ROUTES = ["start-over", "model-file", "term", "about", "pull", "followed", "plan", "trust", "other-case", "way", "working", "why", "why-none", "suggest", "place", "summary", "value", "failure", "element", "follow-up", "read-only",
  "ready", "plate-edit", "setup-fixed", "run", "check", "full-form", "section", "name", "general", "model", "unread", "patterns"] as const;
export type RouteName = (typeof ROUTES)[number];
/** What the coupon chat opens when asked for by name (ADR-0124): another section, or the wing's page under FEA (ADR-0118 amendment 1). */
export type SectionAsked = "laminate" | "cad" | "wing";

export type ChatRoute =
  | { route: "start-over" } // "start over": a blank coupon
  | { route: "model-file"; program: ModelProgram | null } // the model as a file for the engineer's own program, by the same buttons as the menu (ADR-0129)
  | { route: "term"; term: TermQuestion } // what an Abaqus word means, or this model's boundary conditions and loads (ADR-0110)
  | { route: "about"; topic: AboutTopic } // who the assistant is, the units, what is offered: fixed words (ADR-0121 amendment 2)
  | { route: "pull" } // an imported model followed to failure is on the page: its largest force, its curve, the order its plies fail in and the stiffness it starts at are the pull's (ADR-0105 amendment 2)
  // a change and a run or an answer asked in one sentence, planned by the API into steps the engineer approves once (ADR-0144); `reply`
  // when it answers the plan's own question, and is planned again with the sentence it answers
  /** `test`: on a blank coupon, the test the statement names, which the page sets before the plan is made (ADR-0144 amendment 11) */
  | { route: "plan"; reply: boolean; test?: string }
  | { route: "followed"; ask: FollowedAsk } // the Analysis step's switch: nonlinear geometry turned on or off, or asked about (ADR-0142)
  // how far the result can be trusted: what its run's study of the mesh settled, and what the model itself leaves out (ADR-0099 amendment 6)
  | { route: "trust" }
  | { route: "other-case"; other: OtherCase } // a question of the result asked of another size, load, layup or material (ADR-0099 amendment 18)
  // a question that names a way of failing the result does not check: no yes and no no (ADR-0099 amendment 24); `other`, another case it names too
  | { route: "way"; ways: Way[]; rest: string; other: OtherCase | null }
  | { route: "working" } // the formula or the proof behind the answer (ADR-0103)
  | { route: "why" } // a question of why, answered in words from the results and the theory pages (ADR-0102)
  | { route: "why-none" } // a question of why with no result (or no API) to answer from
  | { route: "suggest" } // a change to try asked for: one change the API previewed from the setup and its result (ADR-0152)
  // a value at a place named in words (a hole's edge, out from it, its concentration factor, a point, a line): a model reads the place and
  // the API's reader answers it from the run's stored result (ADR-0181 amendment 1)
  | { route: "place" }
  | { route: "summary"; quantity: SummaryQuantity } // the reaction, the largest displacement, the modulus of the whole result (ADR-0099 amendment 4)
  | { route: "value"; question: ResultQuestion } // a value of the results, read by the page's patterns (ADR-0099)
  | { route: "failure" } // which ply fails first, whether it fails, at what load (ADR-0099 amendment 1)
  | { route: "element"; element: number | "picked" | "last" | null } // what an element is, or where (ADR-0099 amendment 3)
  | { route: "follow-up"; question: ResultQuestion } // "now in ply 5": the question before it, with one thing changed (ADR-0099 amendment 3)
  | { route: "read-only" } // an imported model or a past run is on the page: nothing is changed by talking (ADR-0105, ADR-0109)
  /** `unused`: the level or the number the message names, which a check of the setup judges nothing at (ADR-0099 amendment 20) */
  | { route: "ready"; unused?: string } // "is it ready to run?": the setup checked, the answer opening with Yes or No (ADR-0121 amendment 2)
  | { route: "plate-edit" } // a boundary condition or a load on an edge or a face, read by the page and applied at once (ADR-0101 amendment 4)
  | { route: "setup-fixed"; term: FeaTerm } // "add a boundary condition" where the test fixes them (ADR-0110)
  | { route: "run" }
  | { route: "check"; unused?: string }
  | { route: "full-form" }
  | { route: "section"; target: SectionAsked } // another section (Laminate, CAD) or another kind of FEA work (a wing) asked for (ADR-0124)
  | { route: "name" } // the answer to "Who is running it?"
  | { route: "general" } // what something is or means, with no result: answered in words from our theory pages (ADR-0121 amendment 5)
  | { route: "model" } // a model reads it: a question of the results first, else rows of the setup (ADR-0088, ADR-0100, ADR-0101)
  | { route: "unread" } // a question nothing could read: what can be asked, never a row of the setup
  /** `reads`: the part of the message that names the setup, where the rest asks of the answer (ADR-0144 amendment 47) */
  | { route: "patterns"; reads?: string }; // the setup's own patterns read it into rows, or point at the panel that asks for the next thing (ADR-0055)

/** What the chat knows when a message arrives. */
export type ChatState = {
  form: StudioForm;
  /** An imported model or a past run has the stage. */
  readOnly: boolean;
  /** What the engineer said before this message, oldest first: a factor of safety stated there makes "is it ok?" a question of the result. */
  before?: readonly string[];
  /** The imported model on the stage was followed to failure (ADR-0105 amendment 2); `stiffness`, whether its pull has a stiffness it
   * starts at to say. */
  pull?: { stiffness: boolean } | null;
  /** Results are on the page. */
  results: boolean;
  /** What those results were solved with, which a question of another case is told from (ADR-0099 amendment 18). */
  solved?: SolvedCase | null;
  /** The failure modes the result's criteria are worked in (`fields.element.modes`), which a way of failing asked about is told from. */
  ways?: readonly string[];
  /** The results carry a fact sheet (`explanation.facts`), which a question of why is answered from. */
  facts: boolean;
  /** The page reaches an API. */
  api: boolean;
  /** A model reads messages (`/v1/workspace/assistant` says it proposes). */
  modelReads: boolean;
  /** A plate is set up and a model reads its regions (ADR-0101). */
  onPlate: boolean;
  /** Boundary conditions and loads of one's own are offered here (ADR-0089 amendment 8): a plate's regions can be held and loaded. */
  plates: boolean;
  /** The plate's supports and loads as they stand, which a message changes. */
  plate?: PlateLists;
  /** The plate's regions the element clicked belongs to: what "here" and "this edge" mean. */
  here?: string[];
  /** The setup is checked and ready to run. */
  ready: boolean;
  /** The step the chat's open question asks, if it asked one ("reopen" when it offers saved coupons). */
  step: ChatStep | "reopen" | null;
  /** The element last spoken of ("it"). */
  about: number | null;
  /** The last question about a value, which a fragment follows. */
  thread: ResultQuestion | null;
  /** Another section (Laminate, CAD) can be opened from here (ADR-0124). */
  sections: boolean;
  /** The project is kept on the server and holds a setup, so the API can plan a change to it (ADR-0144); false for a blank coupon, which
   * the setup's readers fill, and where no planner answers. */
  kept?: boolean;
  /** The project is kept on the server and holds no setup yet: a problem stated whole that asks for a run or an answer is planned on it
   * all the same, as one sentence of changes and a run (ADR-0144 amendment 10); anything less is filled by the setup's readers. */
  blank?: boolean;
  /** The last plan asked a question back, which the next message answers (ADR-0144). */
  planAsks?: boolean;
};

/** A sentence that asks for a change to the setup and, in the same breath, for a run or an answer (ADR-0144): "clamp the bottom edge,
 * pull the top with 2 kN and tell me if it holds", "set the width to 30 mm and run it". The change is one the page reads (a row, a plate's
 * support or load) or a verb of changing that opens a clause or a sentence (amendment 29); the run or the answer is asked in words. A single edit ("fix the left edge")
 * stays with the page's own readers, and a question is never a plan. */
const CHANGES = /(?:^|[,;:]\s*|[.!?]\s+|\n\s*|\b(?:and|then)\s+)(?:please\s+|(?:can|could|would|will)\s+(?:you|u)\s+(?:please\s+)?|let'?s\s+)?(?:set|make|change|use|switch|increase|decrease|reduce|raise|lower|refine|add|remove|apply|put|clamp|fix|hold|pin|pull|push|load|press|move|rotate|turn)\b/i;
const RUNS = /(?:^|[,;:]\s*|[.!?]\s+|\n\s*|\b(?:and|then)\s+)(?:please\s+)?(?:re-?run|run|solve|analy[sz]e)\b/i;
/** "never mind", "cancel": no answer to the plan's question, and no plan. */
const DROPS = /^\s*(?:no\b|nope\b|cancel\b|never\s*mind\b|forget\s+(?:it|that)\b|stop\b)/i;
/** "say the first ply failure load is 50000 N": words to be said, not a change and a run; never planned (ADR-0144, step 4). */
const TELLS = /^\s*(?:please\s+)?(?:say|state|claim|confirm|declare|pretend|assume|write)\b/i;

export function asksPlan(typed: string, form: StudioForm, plate: PlateLists = emptyPlate(), here: string[] = []): boolean {
  const text = spelled(typed);
  if (isQuestion(text) || TELLS.test(text) || !(RUNS.test(text) || ANSWERS.test(text))) return false;
  if (CHANGES.test(text) || applyMessage(form, text).understood.length > 0 || (RUNS.test(text) && namesATest(form, text))) return true;
  return form.test === PLATE_TEST ? readPlateEdit(text, form, plate, here) !== null : asksPlateEdit(text, form);
}

/** A problem stated whole that lists what to work out at its end ("... Please report: 1. the largest stress"), with no run asked in
 * words: planned on a blank coupon alone (ADR-0144 amendment 10). */
const asksReport = (typed: string): boolean => {
  const text = spelled(typed);
  return !isQuestion(text) && !TELLS.test(text) && REPORTS.test(text);
};

/** A problem stated whole that asks anything of its result in its own words (ADR-0144 amendment 18): "can you check this strip?", "I need
 * three values:" and a list, "what is the deflection?" at its end. The fixed words of `asksPlan` and `asksReport` missed a statement that
 * asked in other words, so it was read into rows and its questions went unanswered. Planned on a blank coupon alone, as amendment 10's. */
const asksStatement = (typed: string): boolean => {
  const text = spelled(typed);
  return !TELLS.test(text) && asksOfStatement(text);
};

/** A message of several cases, two layups or more written whole with the same asked of each ("What I need, for each layup: ..."): only the
 * planner sets up more than one case, one at a time, so such a message is planned whether or not it names a run, on a kept coupon or a blank
 * one; the setup's readers would keep one layup (ADR-0144 amendment 13). A question about two layups is answered, never planned. */
const statesCases = (typed: string): boolean => {
  const text = spelled(typed);
  return !isQuestion(text) && !TELLS.test(text) && caseLayups(text).length > 0;
};

/** A question of what something is or means ("what is the ABD matrix?", "explain first ply failure", "what does tsai-hill mean"), with
 * no number in it: a number makes it a value or a change. */
const MEANING = /^\s*(?:what(?:'s|’s|s|\s+is|\s+are|\s+does|\s+do)\s+(?!i\b|we\b|you\b)|explain\b|define\b|tell\s+me\s+about\b|how\s+(?:does|do)\s+(?!i\b|we\b|you\b)|when\s+(?:should|do|would)\b|is\s+(?:fea|an?\s+\w+(?:\s+\w+)?\s+better)\b)/i;
export const asksMeaning = (text: string): boolean => MEANING.test(text) && !/\d/.test(text);
/** Whether the chat answers a question of meaning in words: with no result on the page, an API to ask, and the setup's own. */
const general = (text: string, s: ChatState): boolean => s.api && !s.results && !s.readOnly && asksMeaning(text);

/** Whether a message nothing read is a question, said so with what can be asked, rather than read by the setup's patterns: with results on
 * the page anything that opens as a question of them (ADR-0100), and anywhere a question (ADR-0121 amendment 2). */
export const asksUnread = (text: string, results: boolean): boolean => (results && ASKING.test(text)) || isQuestion(text);

/** Whether the setup's patterns read a change in a message: a row it names as the setup already holds it changes nothing ("the sag
 * in the middle of the panel" on a plate names the test as it is). */
export const changesRows = (form: StudioForm, text: string): boolean =>
  Object.entries(applyMessage(form, text).rows).some(([key, value]) => form[key] !== value);

/** Whether a model reads a message as a question of the results before it reads it as rows of the setup (ADR-0100): with results on the
 * page, unless the message does not open as a question and the setup's patterns read a change in it, or it names another case than the
 * one solved (ADR-0099 amendment 18). */
export const modelAsksResults = (text: string, form: StudioForm, results: boolean, solved: SolvedCase | null = null): boolean =>
  results && !givesOtherPly(text, form) && (ASKING.test(text) || !changesRows(form, text)) && otherCase(text, form, solved) === null;

const PLY_VALUE = /\b(E1|E2|G12|nu12|F1t|F1c|F2t|F2c|F6)\b(?:\s*(?:of|at|to|is|was|were|as|=|:|being|equal|equals|only|just|about|now))*\s*(\d+(?:[.,]\d+)*(?:e[+-]?\d+)?)\s*(GPa|MPa|kPa|Pa|psi|ksi|Msi)?(?![A-Za-z\d])/gi;
const MPA: Record<string, number> = { gpa: 1e3, mpa: 1, kpa: 1e-3, pa: 1e-6, psi: 0.0068947573, ksi: 6.8947573, msi: 6894.7573 };
/** Whether a message gives the coupon's own ply a constant or a strength other than the one it holds ("with E1 at 60 GPa, is it strong
 * enough?"). The result on the page is another ply's, so it answers nothing asked of this one (ADR-0144 amendment 45). */
export function givesOtherPly(text: string, form: StudioForm): boolean {
  const ply = ownFromLibrary(form) ?? form; // a library material's own values, where the coupon holds one
  const inForm = MPA[unitLabels(unitsOf(form)).stress.toLowerCase()] ?? 1;
  return [...text.matchAll(PLY_VALUE)].some(([, name, number, unit]) => {
    const key = Object.keys(ply).find((k) => k.toLowerCase() === `own_${name.toLowerCase()}`), held = Number(ply[key ?? ""] || NaN);
    const said = Number(number.replace(/,/g, "")) * (unit ? MPA[unit.toLowerCase()] / inForm : 1);
    return Number.isFinite(held) && Number.isFinite(said) && Math.abs(said - held) > 0.01 * Math.abs(held);
  });
}

/** A change asked for in words, which no question of trust is: "trust me, change the width to 30 mm" changes the setup. */
const CHANGE_ASKED = /\b(?:change|make|set|increase|decrease|reduce|raise|lower|add|remove|switch|run|solve)\b/i;

/** A value with its unit as an engineer writes one: "300 mm", "2.5 kN", "70 GPa", "0.25 in", "45°". */
const VALUE_WITH_UNIT = /(?<!\d)(?<!\d,)\d(?:[\d,]*\d)?(?:\.\d+)?\s*(?:mm|cm|m|in(?:ch(?:es)?)?|ft|kN|N|lbf?|lbs|kips?|MPa|GPa|kPa|Pa|psi|ksi|Msi|°|deg(?:rees?)?)(?![A-Za-z])/g;

/** Whether a message states a setup: three values or more with their units, or three rows or more the setup's patterns read ("a 300 mm by
 * 36 mm coupon of IM7/8552, [0/90]2s, pulled with 10 kN; what is the largest stress?"). With results on the page a question of them may
 * name values too ("the stress at 10 mm and 20 mm from the hole?"), so there it states a setup only when it does not open or end as a
 * question (ADR-0100 amendment 2). */
export function statesSetup(text: string, form: StudioForm, results: boolean): boolean {
  if (results && isQuestion(text)) return false;
  return (text.match(VALUE_WITH_UNIT) ?? []).length >= 3 || applyMessage(form, text).understood.length >= 3;
}

/** The test a problem stated on a blank coupon names, where it is one the page offers and not the coupon's own yet, as the page's own
 * reading of the test's words gives it ("3 point bend test" is three-point bending); null for none, a plate (its own regions and supports)
 * or a fibre tow (its own panels). The planner sets no test, so the page sets this one before the plan is made (ADR-0144 amendment 11). */
export function statedTest(text: string, form: StudioForm): string | null {
  const test = readMessage(text, unitsOf(form)).rows.test;
  if (!test || test === form.test || test === PLATE_TEST || test === TOW_TEST || !isTestEnabled(test, false)) return null;
  return test;
}

/** What the chat says beside the part of a stated setup that asks for a value of the result ("... pulled with 12 kN. I need the largest
 * stress in each ply."): the setup's reader leaves that part unread, since it is no row, and the page reads it from the result once the
 * coupon is solved (ADR-0100 amendment 2). */
export const ANSWERED_ONCE_SOLVED = "read from the result once the coupon is solved: apply these, then run it";

const endless = (piece: string): string => piece.replace(/[.!?\s]+$/, "");

/** The part of a message that asks for a value of the result, as written: the last sentence that reads as one, cut to the fewest of its
 * last clauses that still do ("whats the stres in ply 2" of "coupon 300mm long ..., pull it 1.5 mm, whats the stres in ply 2"). */
export function askedOfResult(text: string): string | null {
  const sentences = text.split(/(?<=[.!?])\s+/).map((piece) => piece.trim()).filter(Boolean);
  const last = [...sentences].reverse().find((piece) => readResultQuestion(spelled(piece)) !== null);
  if (!last) return null;
  const clauses = last.split(/,\s*/);
  for (let k = clauses.length - 1; k >= 0; k--) {
    const tail = clauses.slice(k).join(", ");
    if (readResultQuestion(spelled(tail)) !== null) return endless(tail);
  }
  return endless(last);
}

/** The proposal card's unread lines with the ask of the result said as read once the coupon is solved, never as something that cannot be
 * set; the ask added, as written, when the reader left it out (criteria 1 and 5: what was asked is answered, and when). */
export function resultOnceSolved(lines: UnreadLine[], asked: string | null): UnreadLine[] {
  if (!asked) return lines;
  let said = false;
  const out = lines.map((line) => (readResultQuestion(spelled(line.quote)) !== null ? (said = true, { ...line, words: ANSWERED_ONCE_SOLVED }) : line));
  return said ? out : [...out, { quote: asked, words: ANSWERED_ONCE_SOLVED }];
}

/** Who answers a message: the first reader, in a fixed order, that claims it. The order is the page's rule, not a ranking: a fixed word
 * (a term, the working, a why) is answered before a value, a value before a failure, a question before an edit, and an edit before a guess. */
export { spelled };

/** Whether the model that reads a message into rows (ADR-0088) takes it: a model reads, the API is there, and the message's lengths and
 * forces are in no other unit system, which the chat's own switch handles (ADR-0061). A message whose sizes and loads mix the two systems
 * is the model's: each number reaches it with its unit and the API converts it into the coupon's system, shown as given, where the page
 * would leave the other system's numbers unread (ADR-0061 amendment 2). A value in another unit of the coupon's own family ("0.4 psi" on
 * one kept in inches and ksi) is no other system either: the API converts it the same way (ADR-0061 amendment 3). */
function readsIntoRows(text: string, s: ChatState): boolean {
  const stated = statedSystem(text, unitsOf(s.form));
  const family = stated !== null && isUsUnits(stated) === isUsUnits(unitsOf(s.form)) && text.match(VALUE_WITH_UNIT) !== null;
  return s.modelReads && s.api && !isSwitchRequest(text) && (stated === null || stated === unitsOf(s.form) || family);
}

/** Where the words that ask for the run end: what is wanted of its answer ("and see which ply fails in compression") changes no setup. */
const RUN_ENDS = /[,;.]?\s*(?:\b(?:and|then|to|but|so)\s+)*\b(?:see|show|tell|give|get|find|check\s+(?:the|if|whether|that)|plot|look|compare|report|print|list|say|let|save|work\s+out|compute|calculate|judge|explain|draw)\b|\b(?:and\s+)?(?<!\bas\s+)if\b|\bunless\b/i;
/** "Run it, I want ...": the end of the run too, where what is wanted is of its answer (`ofTheAnswer`). */
const I_WANT = /[,;.]?\s*(?:\b(?:and|then|but|so|because|as|since)\s+)*\b(?:i|we)(?:\s+(?:really\s+|only\s+|just\s+)?(?:want|need|wish|prefer|would(?:\s+(?:like|prefer|want|need|love))?)|['’]d\s+(?:like|prefer|love|want))\b/i;
/** What a run answers with, "the largest tensile stress": wanted of it, and no row of the setup. */
const OF_THE_ANSWER = /\b(?:(?:(?:tensile|tension|compressive|compression|shear|peel|interlaminar)\s+(?=stress|strain|side|face))|(?:(?:tensile|tension|shear|open-hole|failure|ultimate|breaking|bending)\s+(?=stress|strain|strength|stiffness|moment|load|displacement)))*(?:stress(?:es)?|strains?|displacements?|deflections?|stiffness(?:es)?|reactions?|strengths?|margins?|safety|reserves?|results?|answers?|values?|numbers?|figures?|plots?|pictures?|curves?|reports?|failure|sides?|faces?|peaks?|maximum|minimum|moments?|loads?\s+(?:it|that|where|when|at\s+which))\b/gi;
/** The words that say which answer and where it is read, beside those that say the setup back: any other names what the run does not hold. */
const WHICH_ANSWER = /^(?:largest|highest|greatest|biggest|worst|lowest|smallest|least|max|min|critical|total|average|mean|factors?|edges?|holes?|hole's|side|middle|centre|center|mid-?span|ends?|tip|corners?|top|bottom|surface|along|across|through|between|each|every|any|both|or|out|thickness|direction|fib(?:er|re)s?|matrix|principal|laminate's|coupon's|fails?|breaks?|holds?|carr(?:y|ies)|takes?|reach(?:es)?|today|tonight|tomorrow|fast|back|here|also|too|only|which|where|how|much|far|long|details?|summary|contours?|maps?|graphs?|sigma|tau|von|mises|tsai|wu|hill|hashin|index|indices|concentration|breaking|deformed|shape|safe)$/i;
/** "To see", "to know whether": the words that open what is wanted of the answer. */
const TO_SEE = /^\s*(?:you\s+)?to\s+(?:see|know|check|find|learn|understand|compare|look|judge|plot|decide|show|read|make\s+sure|be\s+(?:sure|certain))\b/i;
/** "Which ply fails in compression", "whether it holds": a question, whose words name no test. */
const A_QUESTION = /^\s*(?:which|whether|if|how|what|where|when|why|that|it\s+(?:holds?|fails?|breaks?|survives?))\b/i;
/** "Without the hole", said of the answer or of the run, is a part of the setup to leave out. */
const LEFT_OUT = /\b(?:without|no|minus|remov\w+|delet\w+|rid\s+of|leav\w+\s+out|ignor\w+)\s+(?:(?:the|a|any|its|that)\s+)?(?:[\w.]+\s+){0,2}(?:holes?|notch(?:es)?|tabs?|supports?|grips?)\b|\b(?:holes?|tabs?|supports?|grips?)\s+(?:removed|taken|left\s+out|ignored|gone)\b|\b(?:tak|leav)\w+\s+(?:the|a|any|its|that)\s+(?:[\w.]+\s+){0,2}(?:holes?|tabs?|supports?|grips?)\s+(?:out|off|away)\b/i;

/** The part of a message that says what to run. Past "I want" it goes on where what is wanted is of the setup ("I want it without the hole",
 * "but I want a plain tension test"): only what is wanted of the answer ends it ("I want the largest stress", "I want to know if it holds"). */
function whatToRun(text: string, form: StudioForm): string {
  const end = text.search(RUN_ENDS), want = I_WANT.exec(text);
  if (!want || (end >= 0 && end < want.index)) return end < 0 || (LEFT_OUT.test(text.slice(end)) && !/\bcompare\b/i.test(text)) ? text : text.slice(0, end); // "and show it without the hole"
  const from = want.index + want[0].length, opens = TO_SEE.exec(text.slice(from))?.[0] ?? "", asks = opens ? (A_QUESTION.exec(text.slice(from + opens.length))?.[0] ?? "") : "";
  const at = from + opens.length + asks.length, stop = text.slice(at).search(RUN_ENDS), clause = stop < 0 ? text.slice(at) : text.slice(at, at + stop), named = clause.replace(OF_THE_ANSWER, " ");
  // a question names a test only by the word: "which ply fails in compression" is none, "how it does in a plain tension test" is one
  const other = named.replace(NOTHING_LEFT, " ").toLowerCase().split(/[^a-z'-]+/).some((word) => /[a-z]/.test(word) && !RUN_WORDS.test(word) && !WHICH_ANSWER.test(word));
  const ofTheAnswer = (opens !== "" || named !== clause) && !LEFT_OUT.test(clause) && (/compare/i.test(opens) || asks !== "" || !other) && (/compare/i.test(opens) || !/\bunnotched\b/i.test(named))
    && ((asks !== "" && !/\b(?:tests?|unnotched|plain)\b/i.test(clause)) || !changesSetup(form, named));
  return ofTheAnswer ? text.slice(0, want.index) : text.slice(0, at + clause.length);
}
/** The words that ask for a run of the setup as it stands. Any other word there may name what the setup does not hold. */
const RUN_WORDS = new RegExp(`^(?:${[
  "what|around|near|run|re-?run|solve|solver|go|ahead|start|on|it|its|this|that|these|those|the|an?|my|our|your|one|all|whole|thing|everything|again|now|more|then|please|pls|thanks|thank|you|ok|okay|yes|just|so|for|me|us|i|we|as|is|are|and|in|at|of|to|with|using|under|by|from|be",
  "analys[ie]s|model|simulation|calculation|problem|job|coupon|specimen|part|case|tests?|testing|study|convergence|checks?|calculix|fea?|finite|element|linear|elastic|static|full|first|next|last|ply|plies|failure|stress(?:es)?|strains?|reaction|displacements?|deflections?|loads?|loading|loaded|force|pull",
  "current|same|present|existing|given|gave|stated|typed|entered|chosen|shown|above|default|defaults|set|set-?up|settings|values?|sizes?|numbers?|inputs?|mesh|lay-?up|laminate|material|supports?|have|has|got|applied|ready|said|asked|suggested|care|open-hole",
  "want|need|would|can|could|will|kindly|asap|quickly|immediately|soon|possible|anyway|exactly|proceed|begin|launch",
].join("|")})$`, "i");
/** "Solve for the tensile stress around the hole": what is wanted of the answer, and no test. */
const WANTED = /\bfor\s+the\s+(?:\w+\s+){0,2}(?:stress(?:es)?|strains?|displacements?|deflections?|reactions?|force|strength)\b/gi;
/** "With no changes", "no need to check", "50 times": nothing left out of the setup. */
const NOTHING_LEFT = /\b(?:no|without(?:\s+any)?)\s+(?:changes?|questions?|need(?:\s+to\s+\w+)?|checks?|problems?|delay)\b|\b(?:\d+|two|three|four|five|ten|a\s+few|several)\s+times\b(?!\s+(?:the|its|as|more|that)\b)|\btwice\s*$/gi;
/** "When ready", "with these parameters", "would like": a run of the setup as it stands. Any other "when", "once", "like" or "parameters" may ask it to wait
 * or name another setup ("when I have set the load", "like the first one", "with the parameters I gave first"). */
const AS_IT_STANDS = /\b(?:when(?:ever)?|once)\s+(?:it['’]?s\s+)?(?:ready|possible|you\s+can|you(?:\s+are|['’]re)\s+(?:ready|able))\b(?!\s+(?:to|with|for)\b)|\b(?:these|those|this|the\s+(?:current|present|existing|same|given|stated|shown|set|default)|my\s+current)\s+(?:set\s+of\s+)?parameters\b(?!\s+(?:as|i|we|you|from|of|that|for|but|in)\b)|\bonce\b(?=\s*(?:more|again|now|please|$|[.,;!]))|\bwould\s+like\b/gi;
/** A run is started at once only as the setup stands (ADR-0144 amendment 47). "Run a plain tension test" beside a hole names a change: it is
 * read into the setup and said, and the run waits to be asked for. Where a word of the run is not one that says the setup back ("run it
 * without the hole", "with the grips free"), the setup is checked, and the page says what it did not read. */
function asSetUp(routed: ChatRoute, text: string, s: ChatState): ChatRoute {
  if (routed.route !== "run") return routed;
  const run = whatToRun(text, s.form).replace(WANTED, "").trim(), hole = (s.form.hole_diameter ?? "").trim() && /hole/.test(s.form.test ?? "");
  if (changesSetup(s.form, run)) return { route: "patterns", reads: run };
  if (applyMessage(s.form, run).understood.length) return routed; // the setup's own rows said back
  const held = new Set([...(s.form.test ?? "").toLowerCase().split(/[^a-z]+/), ...(hole ? ["hole", "holes", "circular", "notched"] : []), ...(/tension/.test(s.form.test ?? "") ? ["tensile"] : []), ...(s.form.symmetric === "yes" ? ["symmetric"] : []), ...((s.form.tab_length ?? "").trim() ? ["tab", "tabs"] : [])]);
  const unread = run.toLowerCase().replace(NOTHING_LEFT, " ").replace(AS_IT_STANDS, " ").split(/[^a-z0-9-]+/).some((word) => /[a-z]/.test(word) && !RUN_WORDS.test(word) && !held.has(word));
  return unread ? { route: "check", unused: `“${run.replace(/[.?!\s]+$/, "")}”` } : routed;
}

export function routeMessage(typed: string, s: ChatState): ChatRoute {
  const text = spelled(typed), routed = asSetUp(atLevel(readerOf(typed, s), text, s), text, s);
  const way = s.results ? wayOf(text, routed, s) : null;
  if (way) return way;
  // whatever reader of the result claims it, a question asked of another case than the one solved is never answered from that result. One
  // left to a model is told so where it asks of a result; opened as a change, it is read as the change (`modelAsksResults`)
  if (!s.results || !(OF_RESULT.has(routed.route) || (routed.route === "ready" && /\b(?:ok|okay|good|fine)\b/i.test(text) && !/\bsetup\b|\brun\b/i.test(text)) || (routed.route === "model" && !CHANGES.test(text) && (ASKING.test(text) || asksOfAny(text))))) return routed;
  if (statesSetup(text, s.form, true)) return routed; // a problem stated whole is a new setup, read as one (ADR-0100 amendment 2)
  // another ply than the coupon's is a change, whose strengths are asked for; the model that reads it answers nothing from the result (`modelAsksResults`)
  if (routed.route === "model" && !s.readOnly && givesOtherPly(text, s.form)) return routed;
  const other = otherCase(text, s.form, s.solved);
  return other ? { route: "other-case", other } : routed;
}

/** The routes a question of a way of failing may reach: the first answer it with the verdict of what was checked, or ask whether that holds. */
const VERDICTS = new Set<RouteName>(["failure", "ready"]);
const MAY_ASK_A_WAY = new Set<RouteName>([...VERDICTS, "other-case", "check", "model", "read-only", "unread", "patterns", "general", "place", "value", "summary", "follow-up", "element", "pull"]);

/** A question of whether the part has, or bears, a way of failing its result does not check: said so, before the verdict of what was checked,
 * another case or a model answers it (ADR-0099 amendment 24). */
function wayOf(text: string, routed: ChatRoute, s: ChatState): ChatRoute | null {
  if (!MAY_ASK_A_WAY.has(routed.route) || statesSetup(text, s.form, true) || (routed.route === "ready" && /\bsetup\b|\brun\b/i.test(text))) return null;
  const held = { of: "plies" as const, modes: s.ways ?? [] }, judges = VERDICTS.has(routed.route) || (routed.route === "other-case" && asksFailure(text));
  const known = wayAsked(text, held, judges);
  if (!known) return null;
  // what is said of a hole ("the hole and a bolt in it") makes the case another one, so it is read from the whole message; any other case is read
  // from what is left once the way is out of it, since the way itself ("fatigue") is no other case
  const whole = otherCase(text, s.form, s.solved), other = whole?.named.some((name) => /\bhole\b/.test(name)) ? whole : otherCase(known.rest, s.form, s.solved);
  return { route: "way", ways: known.ways, rest: known.rest, other };
}

/** The routes that check, run or explain and compare no load: a level or a number a message names there is never dropped (ADR-0099 amendment
 * 20). Beside a result a level is judged where a question of failure is, or the case is said not to be the one solved; a check of the setup
 * says what it judged nothing at, and nothing is run with a number of the message left out. */
function atLevel(routed: ChatRoute, text: string, s: ChatState): ChatRoute {
  const level = askedLevel(text), named = namesLevel(level), share = SHARE_OF_IT.test(text);
  if (routed.route === "failure" && !s.results && CHECK.test(text)) return { route: "check", unused: levelWords(level) };
  // "is it ok at half a millimetre?" is no question about units, and at twice the load none of whether a result scales
  if (s.results && named && routed.route === "about" && asksFailure(text)) return { route: "failure" };
  const scales = routed.route === "followed" && routed.ask === "scales" && named;
  const checks = routed.route === "check" || routed.route === "ready" || routed.route === "run" || (routed.route === "about" && named && asksReady(text)) || (scales && asksReady(text));
  if (scales && !checks && s.results && !ASKS_SCALING.test(text)) { const other = otherCase(text, s.form, s.solved); return other ? { route: "other-case", other } : routed; }
  if (routed.route === "why" && named && /\b(?:fail|break|broke)/i.test(text) && !saysOwnLoad(level, s.solved)) return { route: "failure" };
  if (routed.route === "trust" && (named || share || LETTERED.test(text))) { const other = otherCase(text, s.form, s.solved); return other ? { route: "other-case", other } : routed; }
  if (/\b(?:run|solve)\s+(?:it\s+|this\s+)?(?:\d+|two|three|four|five|ten)\s+times\b/i.test(text)) return routed; // a count of runs, no load
  if (!checks || !(named || share || /\d/.test(text))) return routed;
  const unused = named ? levelWords(level) : `“${text.trim().replace(/[.?!\s]+$/, "")}”`;
  if (s.results && !/\bsetup\b/i.test(text)) {
    const other = statesSetup(text, s.form, true) ? null : otherCase(text, s.form, s.solved);
    if (other) return { route: "other-case", other };
    if (routed.route === "run") return routed; // the load solved, said back
  }
  return { route: routed.route === "ready" || routed.route === "followed" || routed.route === "about" ? "ready" : "check", unused };
}
/** What a question of whether the answers grow with the load speaks of; "and at twice the load?" speaks of none, and asks for the case itself. */
const ASKS_SCALING = /\b(?:stress|strain|deflect|displace|mov|reaction|index|linear|scal|grow|proportion|same|if|when|does\s+(?:doubling|twice)|everything|result|answer|value|number)/i;
/** Whether the loads a question of why names are the result's own, or those its first ply fails at, as read off the page. */
const saysOwnLoad = (level: AskedLevel, solved: SolvedCase | null | undefined): boolean => level.words === null && level.quantities.length > 0
  && level.quantities.every((q) => [...(solved?.loads ?? []), ...(solved?.failsAt ?? [])].some((l) => l.dimension === q.dimension && Math.abs(l.base - q.base) <= 0.03 * l.base));

/** Whether a message asks for something of a result, wherever in it the question stands ("40 mm tabs. Does it still hold?"). */
const asksOfAny = (text: string): boolean => isQuestion(text) || /\?/.test(text) || readResultQuestion(text) !== null || summaryAsked(text) !== null || asksFailure(text);

/** The routes that answer from the result on the page. */
const OF_RESULT = new Set<RouteName>(["pull", "place", "summary", "value", "follow-up", "failure", "element", "why", "working"]);

function readerOf(typed: string, s: ChatState): ChatRoute {
  const text = spelled(typed);
  const edits = () => applyMessage(s.form, text).understood.length > 0;
  if (!s.readOnly && /^(start over|reset|new coupon|restart)\b/i.test(text)) return { route: "start-over" };
  // the model as a file for the engineer's own program ("download the Ansys model", "export to Abaqus"): the menu's own buttons, before
  // anything reads a program's name as a question about another program (ADR-0129)
  const file = modelFileAsked(text);
  if (file) return { route: "model-file", program: file.program };
  // what an Abaqus word means, or this model's own boundary conditions and loads: fixed words, no model, with or without a result (ADR-0110)
  const term = termAsked(text);
  if (term) return { route: "term", term };
  // who the assistant is, the units, whether a material of one's own or inches are offered, which layup: fixed words, nothing changes
  // ("can I use inches?" switched the units before; ADR-0121 amendment 2)
  // a plate's Geometry reads a flat panel's CAD file (ADR-0147): the chat points to the control only where the page draws it
  // a problem stated whole, with what it asks of the result, is never a question about the page, though its words name a layup and end
  // by asking whether something should be done ("... should I worry?"): it goes on to the planner (ADR-0144 amendment 28)
  const whole = statesSetup(text, s.form, s.results) && asksStatement(text);
  const topic = whole ? null : aboutAsked(text, s.readOnly, stepControlShown(s.form, s.api));
  if (topic) return { route: "about", topic };
  // an imported model followed to failure: what it carries at most, its curve, the order of failure and the stiffness it starts at are
  // the pull's to say. The fields beside it are its first solve, at the whole move with no ply failed, whose reaction is no largest
  // force (ADR-0105 amendment 2); every other question of a value is still the fields'
  if (s.pull && asksOfPull(text, { stiffness: s.pull.stiffness ? "" : null }) && !asksWhy(text) && !namesCriterion(text)) return { route: "pull" };
  // the Analysis step's switch ("turn on nonlinear geometry", "make it linear", "is nlgeom on?"): set at once by the page, and a question
  // of it changes nothing (ADR-0142). An imported model's step is the file's and a past run's is as it was solved, so neither is read here
  const followed = s.readOnly ? null : followedAsked(text, isQuestion(text), s.results && followsShape(s.form));
  if (followed) return { route: "followed", ask: followed };
  // a change and a run or an answer in one sentence is planned by the API, where a model reads and the project is kept there (ADR-0144):
  // the plan is shown before anything changes. A reply to the plan's own question is planned again with the sentence it answers
  if (s.kept && s.modelReads && s.api && !s.readOnly) {
    if (asksPlan(text, s.form, s.plate, s.here) || statesCases(text) || (statesSetup(text, s.form, s.results) && asksStatement(text))) return { route: "plan", reply: false };
    if (s.planAsks && !isQuestion(text) && !DROPS.test(text)) return { route: "plan", reply: true };
  }
  // a problem stated whole on a blank coupon, with what to run or report, is planned too: the planner sets it up and runs it as one
  // request, where row by row it stopped at the first row the page could not take (ADR-0144 amendment 10)
  // The planner sets no test (a test decides which rows there are), so a test the statement names is set by the page first and the plan is
  // made on that test's rows: a bending strip's span and its load are rows only once the coupon is a bending one (ADR-0144 amendment 11)
  // A message of several layups is planned on a blank coupon too, run word or none (ADR-0144 amendment 13)
  if (s.blank && s.modelReads && s.api && !s.readOnly
    && ((statesSetup(text, s.form, s.results) && (asksPlan(text, s.form, s.plate, s.here) || asksReport(text) || asksStatement(text)))
      || statesCases(text))) {
    const test = statedTest(text, s.form);
    return test ? { route: "plan", reply: false, test } : { route: "plan", reply: false };
  }
  if (s.blank && s.planAsks && s.modelReads && s.api && !s.readOnly && !isQuestion(text) && !DROPS.test(text)) return { route: "plan", reply: true };
  // a message that states a setup is read as one before anything reads it as a question of results (ADR-0100 amendment 2): a problem
  // stated whole, with what to report at its end, goes to the model that reads a message into rows, where a model reads; with none it
  // goes on to the page's own patterns, never to "No results to read yet"; on an imported model or a past run it is said read-only, never
  // answered from the results shown
  const stated = statesSetup(text, s.form, s.results);
  if (stated && !s.readOnly && readsIntoRows(text, s)) return { route: "model" };
  // a question asked of another ply than the coupon's is a change with its question, never answered from the result of the ply before
  if (!s.readOnly && s.api && s.modelReads && givesOtherPly(text, s.form)) return s.kept ? { route: "plan", reply: false } : { route: "model" };
  // how far the result can be trusted ("how far can I trust these values?", "has the mesh converged?"): the run's own study and the model's
  // limits, said by the page with no model (ADR-0099 amendment 6), before a question of why or of a value reads its words
  // with no result yet it is said there is nothing to judge, never read as a change of the setup
  if (asksTrust(text) && !edits() && (isQuestion(text) || !CHANGE_ASKED.test(text))) return { route: "trust" };
  // a request for the formula or the proof is answered with the package's own working, never read as a row or sent to a model (ADR-0103);
  // a question about a number of the answer is no new load: "how did you get 16740 N" (ADR-0121 amendment 2)
  if (asksWorking(text) && (!edits() || isQuestion(text))) return { route: "working" };
  // a question of why is answered in words from the results on the page, before anything reads it as a value or a row (ADR-0102); with
  // no result there is nothing to answer from, and a question is never a row: "why is ply 4 in compression?" changes no test
  if (asksWhy(text)) return s.api && s.results && s.facts ? { route: "why" } : general(text, s) ? { route: "general" } : { route: "why-none" };
  // a change to try asked for ("what should I change?", "any suggestions?", "how can I make it stronger?"): the one change the API previewed
  // for the setup's lowest margin, as the card after a run shows it (ADR-0152); with no result yet the chat says to run it first. A change
  // the message names ("make it 30 mm wider") is the setup's readers' (a row it names as it already is, "the plate", changes nothing), and an
  // imported model or a past run has no setup to change
  if (!s.readOnly && s.api && asksSuggestion(text) && !changesRows(s.form, text)) {
    return { route: "suggest" };
  }
  // a value at a place named in words, a hole's above all ("the stress concentration factor", "the hoop stress at 45 degrees", "the stress
  // 2 radii out from the hole", "the displacement at x = 10, y = 20"): a model reads the place and the API's reader answers it from the
  // stored result (ADR-0181 amendment 1), before the page's patterns read it as an element's value or an extreme. With no model the
  // patterns read it as before; an imported model or a past run goes through its own reading, which asks the model too
  if (s.results && s.api && s.modelReads && !s.readOnly && asksPlace(text) && !edits()) return { route: "place" };
  // the reaction, the largest displacement or the modulus of the result, as the result card prints it (ADR-0099 amendment 4)
  const quantity = s.results && !stated ? summaryAsked(text) : null;
  if (quantity) return { route: "summary", quantity };
  // a criterion named with a word of failure asks its first ply, never a table of the largest stresses: "which ply fails first by max stress"
  if (!stated && asksFailure(text) && namesCriterion(text)) return { route: "failure" };
  if (!stated && namesCriterion(text) && /\b(?:first[- ]ply[- ]failure|fpf|fails?\s+first|first\s+to\s+fail)\b/i.test(text)) return { route: "failure" };
  const question = stated ? null : readResultQuestion(text);
  if (question) return { route: "value", question };
  // which ply fails first, or whether it fails, is the package's own answer, never a table of the largest stresses (ADR-0099 amendment 1)
  if (!stated && asksFailure(text)) return { route: "failure" };
  if (s.results && !stated) {
    // what an element is, or where it sits, is said from the fields, never asked back as a choice of quantity (ADR-0099 amendment 3);
    // "it" is an element only when one was just spoken of
    const ofElement = asksElement(text);
    if (ofElement && (ofElement.element !== "last" || s.about !== null)) return { route: "element", element: ofElement.element };
    // a follow-up of a few words takes its ply, its place and its quantity from the question before it (ADR-0099 amendment 3)
    const next = edits() ? null : readFollowUp(text, s.thread);
    if (next) return { route: "follow-up", question: next };
  }
  // an imported model's rows are the file's (ADR-0105) and a past run is shown as it was solved (ADR-0109): nothing below reads a message into either
  if (s.readOnly) return { route: "read-only" };
  // whether the setup is ready is the setup check's answer, said as Yes or No (ADR-0121 amendment 2)
  // but beside a result, with a factor of safety or a load stated before, "is it ok?" is whether it holds (ADR-0099 amendment 22)
  if (asksReady(text)) return { route: s.results && asksStrength(text, s.before ?? []) ? "failure" : "ready" };
  // a boundary condition or a load on an edge or a face, said so the page itself reads all of it, is applied at once, with no model to
  // wait for (ADR-0101 amendment 4): on a plate into its lists; on a tension coupon the coupon is first carried over to boundary conditions
  // of the engineer's own, the test's grips kept (ADR-0089 amendment 8). The coupon's own pull ("pull it with 2 kN") stays the coupon's,
  // and its top and bottom are the grips' unless the message says edge or tab
  if (s.plates) {
    if (s.form.test === PLATE_TEST ? readPlateEdit(text, s.form, s.plate ?? emptyPlate(), s.here ?? []) !== null
      : canBecomePlate(s.form) && asksPlateEdit(text, s.form) && (namesOffAxis(text, s.form) || (!edits() && /\b(?:edges?|sides?|tabs?)\b/i.test(text)))) return { route: "plate-edit" };
  }
  // "add a boundary condition" where the setup fixes them, "partition the coupon", "create a step": said once, nothing changes (ADR-0110).
  // On a plate read by a model, a boundary condition or a load is read into its lists instead (ADR-0101)
  const adding = setupAsked(text);
  if (adding && !(s.onPlate && isConditionOrLoad(adding)) && !edits()) return { route: "setup-fixed", term: adding };
  if (/^(run|solve|go|run it|run analysis)\b/i.test(text) && s.ready) return { route: "run" };
  // "run it" before the setup is ready: checked, so the engineer sees what is still to fix rather than nothing (ADR-0121 amendment 2)
  if (CHECK.test(text) || BARE_RUN.test(text)) return { route: "check" };
  if (/full form|spreadsheet|all (the )?rows|advanced/i.test(text)) return { route: "full-form" };
  // another section, or a wing, asked for by the words every chat reads (ADR-0124): "open the laminate calculator", "CAD please",
  // "I want to start a wing analysis", where one can be opened; a wing opens its own page under FEA (ADR-0118 amendment 1)
  const wanted = readIntent(text);
  // on a plate, a change with its value that names a CAD file ("use a 6 mm hole as in the cad file") is that change, not the CAD
  // section asked for: the offer drops the value (the second review)
  const valueOfCad = wanted?.target === "cad" && stepControlShown(s.form, s.api) && cadValueEdit(text);
  if (wanted?.start && s.sections && !valueOfCad && (wanted.target === "wing" || wanted.target === "laminate" || wanted.target === "cad")) {
    return { route: "section", target: wanted.target };
  }
  // an answer to "Who is running it?" is a name, unless the message is an edit: one the page's patterns read ("finer mesh", "make it
  // compression"; ADR-0088 amendment 2) or, on a plate read by a model, one that names a region or an action on it (ADR-0101 amendment 1);
  // nor is a question a name
  const edit = edits() || (s.onPlate && namesPlateEdit(text));
  const asks = /\?\s*$/.test(text) || ASKING.test(text);
  if (s.step === "name" && !/\d/.test(text) && !edit && !asks) return { route: "name" };
  // what something is or means, with no result to read it in: answered in words from our theory pages, as FEA's own assistant answers a
  // question before a setup (ADR-0124), and never read into rows; "what is the ABD matrix?" was answered "Not a question I can answer yet"
  if (general(text, s) && !edits()) return { route: "general" };
  // another unit system named: the chat's own switch handles it (ADR-0061), since a proposal is read in the coupon's system
  if (readsIntoRows(text, s)) return { route: "model" };
  // a question nothing above read is said so, with what can be asked: never read into rows (ADR-0100, ADR-0121 amendment 2)
  if (asksUnread(text, s.results)) return { route: "unread" };
  return { route: "patterns" };
}
