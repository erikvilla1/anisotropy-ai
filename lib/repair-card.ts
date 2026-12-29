/** What a stepped repair's answer in the conversation shows beside its words (ADR-0136 amendment 10), as a joint's does (ADR-0184
 * amendment 31): what it was worked with, the drawings that lead and the working, step by step. Every number is stated by the engineer or
 * answered by the engine or the solver (ADR-0001); this file words and picks, and computes nothing. Pure, so `tests/repair-card.test.ts`
 * holds it. */
import { elasticLimit, kindOf, LIMITS, peakPlace, shown, unitText, valueAt, type RepairAnswer, type RepairDescription, type RepairReport, type RepairViews, type SliceReport, type SolveNeed } from "./repair";
import { NOT_MADE, readPlannedAsk, readRepairAsk, repairElsewhere, repairAnswer, type RepairAsk, type RepairHeld, type RepairSaid, type RepairTopic } from "./repair-chat";
import { LOAD_CHANGED } from "./factor-words";
import { askedAt, pointsBack, runsAsked } from "./repair-level";
import { askedAgain, NO_FACTOR, recordOf, saysFactor, saysStated, statedFactors, type FactorSaid } from "./repair-safety";
import type { JointForm } from "./joint-card";

/** The solved slice's stresses along the bond, as an answer read from it keeps them. */
export type SliceLines = { load: number; lines: { r: number[]; shear: number[]; peel: number[] }[] };
/** What an answer was worked with, kept with it: the repair, the engine's report and drawings of it, the engine's version, and the solved
 * slice where one was held. */
export type RepairWorked = { repair: RepairDescription; report: RepairReport; views: RepairViews; engine_version: string; slice: SliceLines | null };
export type RepairForm = JointForm;
/** One answer of a card: what was said, what it answers, the form it takes and the question as asked. */
export type RepairCardAnswer = { heading: string; lines: string[]; asks: RepairTopic; form: RepairForm; question: string;
  /** its heading is a load with the factor of safety stated in it (amendment 14) */ counted?: boolean;
  /** it is said at a load asked for, so its own words stand (amendment 15) */ level?: boolean };

const six = (values: readonly number[]): number[] => values.map((v) => Number(v.toPrecision(6)));
/** The answer as it is kept with the conversation: the curves to six figures, which draws the same line in a third of the room. */
export function repairWorked(answer: Pick<RepairAnswer, "repair" | "report" | "views" | "engine_version">, slice: SliceReport | null = null): RepairWorked {
  const { lap } = answer.views;
  return { repair: answer.repair, report: answer.report, engine_version: answer.engine_version,
    views: lap ? { ...answer.views, lap: { r: six(lap.r), shear: six(lap.shear), patch_force: six(lap.patch_force) } } : answer.views, slice: slice && sliceLines(slice) };
}
export const sliceLines = (slice: SliceReport): SliceLines => ({ load: slice.load, lines: slice.bond.lines.map((l) => ({ r: six(l.r), shear: six(l.shear), peel: six(l.peel) })) });

/** A question of the result answered from what the page holds, as a card's answer; or what the page says instead where it has none. */
export function cardAnswer(ask: Extract<RepairAsk, { route: "repair-result" }>, held: RepairHeld, form: RepairForm, question: string): RepairCardAnswer | RepairSaid {
  const said = repairAnswer(ask, held);
  return said.kind === "none" || said.kind === "redirect" || said.kind === "ask" || said.kind === "other-case" ? said : { heading: said.heading, lines: said.lines, asks: ask.topic, form, question, ...(said.data.counted === true ? { counted: true } : {}), ...(said.data.level === true ? { level: true } : {}) };
}
/** The whole answer: what is said of a repair just stated, or changed, where nothing was asked. */
export const wholeAnswer = (held: RepairHeld, safety?: FactorSaid, before: readonly string[] = []): RepairCardAnswer | RepairSaid =>
  cardAnswer({ route: "repair-result", topic: held.report?.lap.answer ? "shear" : "limit", ...(safety !== undefined ? { safety } : {}), level: { question: "", before } }, held, "number", "");
/** A message that asks for a search, by how it opens. Any other states what it says, though a range of it can also be swept: "the panel sees
 * between 300 and 400 N/mm", "the best patch must hold 350 N/mm", "the sweep showed a load of 350 N/mm". */
const SEARCHES = /^\W*(?:(?:please|and|now|then|so|ok(?:ay)?|can|could|would|will|you|we|i|let|us|want|need|like|to|me|just|also|d|s|ll)\W+)*(?:(?:find|search|sweep|which|what|how|try|compare|vary|scan|optimi[sz]e|minimi[sz]e|look|list|rank|(?:the\s+|a\s+)?(?:smallest|shortest|thinnest|fewest|best|largest|longest)(?!.*\b(?:must|needs?|ha(?:s|ve)\s+to|should|sees?|is|was)\b))\b|(?:run|do|make|start|show|give|get|suggest|pick|choose|design|size)\b.*\b(?:sweep|search|smallest|shortest|thinnest|fewest|best|largest|longest)\b)/i;
/** A sentence that says what the load is stands, whatever else it holds: "the best estimate of the load is 350 N/mm". */
const STATES_LOAD = /\b(?:loads?|loading|pull|push|tension|compression)\b[^?.;]*(?:\b(?:is|are|was|were|will\s+be|equals?|reaches)\b|[=:])\s*[^?;]*\d|\d[^?.;]*\b(?:is|are|was)\s+(?:[\w'’]+\s+){0,4}(?:loads?|pull|push|tension|compression)\b/i;
/** What was said before a question, with the searches left out: the load of "the smallest repair that stays elastic at 60 N/mm" is what other
 * repairs are held to, and says nothing of this one's (amendment 18). Kept where the question points back to a load said before. */
function withoutSearches(before: readonly string[], question: string): string[] {
  let last: RepairAsk | undefined;
  return before.map((message) => {
    if (!/\d/.test(message)) return message;
    const [text] = message.split(LOAD_CHANGED);
    last = readRepairAsk(text.trim(), "flush", last?.route === "repair-sweep" ? last : undefined);
    return (last.route === "repair-sweep" || last.route === "repair-search") && !pointsBack(question) && SEARCHES.test(text) && !STATES_LOAD.test(text) ? (message.includes(LOAD_CHANGED) ? LOAD_CHANGED : "") : message;
  });
}
/** A question read, with the record of the factors of safety the person stated: the question's own, else the last one of `talk`, their messages up
 * to it (amendment 14). One judged at a load is judged at that load times the factor counted; a load that already had it is not guessed at, and
 * the line under the answer says which load the factor multiplies. */
export function withStated(ask: RepairAsk, message: string, talk: readonly string[]): RepairAsk {
  const question = askedAgain(message, talk) ?? askedAt(message, talk) ?? message, all = talk.at(-1) === message ? talk.slice(0, -1) : talk, before = withoutSearches(all, question); // "with a factor of safety of 2?" goes on from the question before it
  if (ask.route === "repair-command") return { ...ask, level: { question, before } };
  if (ask.route !== "repair-result" && ask.route !== "repair-reference") return ask;
  return { ...withFactors(ask, message, talk), level: { question, before, all } };
}
function withFactors(ask: Extract<RepairAsk, { route: "repair-result" | "repair-reference" }>, question: string, talk: readonly string[]): Extract<RepairAsk, { route: "repair-result" | "repair-reference" }> {
  const safety = statedFactors(question, talk), { counts } = recordOf(safety), own = recordOf(ask.safety).counts ?? 1; // `times` holds the factor the question itself states
  const { safety: _, ...rest } = ask, read = safety === undefined ? rest : { ...rest, safety };
  if (read.route !== "repair-result" || !["elastic", "verdict"].includes(read.topic)) return read;
  if (read.unread) return read; // the multiple named is asked for: no load is judged with the factor alone
  const { times: named, ...plain } = read, times = own === (counts ?? 1) ? named ?? own : ((named ?? own) / own) * (counts ?? 1);
  return times === 1 && counts === undefined ? plain : { ...plain, times };
}
/** Where a question comes from: typed (false), a plan's of the repair its steps left (true, or "changed" where a step before it changed the repair), or answered anew after a change ("again"). */
export type Planned = boolean | "changed" | "again";
export function askWithin(question: string, talk: readonly string[], held: RepairHeld, planned: Planned = false): RepairAsk {
  const kind = kindOf(held.repair), said = talk.length ? talk : undefined, read = planned && planned !== "again" ? readPlannedAsk(question, kind, planned === "changed", said) : readRepairAsk(question, kind, undefined, said);
  return withStated(planned === "again" ? { ...read, text: undefined } : read, question, talk);
}
export const isCard = (found: RepairCardAnswer | RepairSaid): found is RepairCardAnswer => "asks" in found;

/** A question as a card answers it: of the result, or why a value of it is so (`explains`, whose words our pages give); with no question, the
 * whole. A question of something else comes back as the page's own words for it. `talk` is the message the question is part of, or all the
 * person's messages up to it: a factor of safety stated in them is the question's too (amendment 14). `planned`: the question is a plan's, of
 * the repair as its steps left it (`readPlannedAsk`); "changed" where a step before it changed the repair; "again" where it was answered
 * before and is answered anew after a change, so a value in it that is no longer the repair's is the one just changed. */
export function questionAnswered(question: string, form: RepairForm, held: RepairHeld, said: string | readonly string[] = "", planned: Planned = false): { found: RepairCardAnswer | RepairSaid; explains: boolean } {
  const talk = typeof said !== "string" ? said : said ? [said] : [];
  if (!question) return { found: wholeAnswer(held, statedFactors("", talk), talk), explains: false };
  const ask = runsAsked(askWithin(question, talk, held, planned), held); // asked yes or no at a load, it is of the runs held (amendment 15)
  if (ask.route === "repair-result") return { found: cardAnswer(ask, held, form, question), explains: form === "explanation" };
  if (ask.route === "repair-reference" && ask.topic && !repairElsewhere(ask, held.repair)) {
    const found = cardAnswer({ route: "repair-result", topic: ask.topic, ...(ask.safety !== undefined ? { safety: ask.safety } : {}), ...(ask.level ? { level: ask.level } : {}), ...(ask.waits ? { waits: ask.waits } : {}) }, held, "explanation", question);
    if (isCard(found)) return { found, explains: true };
  }
  return { found: repairAnswer(ask, held), explains: ask.route === "repair-reference" };
}

/** Whether the adhesive stays elastic at the load stated, with the load at which it no longer does, in one sentence; null where no load or
 * no strength is stated. */
export function elasticSentence(report: RepairReport): string | null {
  const load = report.lap.load, limit = elasticLimit(report);
  if (load === undefined || limit === null) return null;
  const force = unitText(report.units.force), at = shown(Math.abs(limit)) === shown(Math.abs(load)); // a push is held to the limit by its size (ADR-0141 amendment 11)
  return at ? `The adhesive is at its elastic limit at ${shown(load)} ${force}.`
    : Math.abs(load) < Math.abs(limit) ? `The adhesive stays elastic at ${shown(load)} ${force}: it yields at ${shown(limit)} ${force}.` : `The adhesive is past its elastic limit at ${shown(load)} ${force}: it yields at ${shown(limit)} ${force}.`;
}

/** The words of an answer as its card sets them: `lead` first and large, `second` under it, then the rest. */
export function repairCardWords(said: RepairCardAnswer, report: RepairReport, alone: boolean): { lead: string; second: string | null; rest: string[] } {
  const lap = report.lap.answer, stress = unitText(report.units.stress), force = unitText(report.units.force);
  // what the page offers elsewhere is not said again under a card: its own buttons carry it
  const rest = said.lines.filter((line) => !/^The solved slice (?:gives it too|adds)\b/.test(line));
  if (said.asks === "shear" && !said.level && lap && said.heading.includes(" by hand, ")) {
    const own = rest.filter((line) => !/^The largest shear stress in the adhesive under\b/.test(line) && !line.startsWith("Before this change"));
    const was = rest.filter((line) => line.startsWith("Before this change"));
    const yields = alone ? elasticSentence(report) : null; // a load the adhesive reaches, so the factor is said under it (amendment 14)
    return { lead: `The largest shear stress is ${shown(Math.abs(lap.peak_shear.value))} ${stress}, ${peakPlace(report)}`, second: yields, rest: [...own, ...was, ...(yields && !own.some((line) => /factor of safety/i.test(line)) ? [NO_FACTOR] : [])] };
  }
  if (said.asks === "limit" && !said.counted && !said.level && elasticLimit(report) !== null) {
    // the card words the load itself, so the line on a factor the message states goes right under it (amendment 14)
    const stated = rest.find(saysStated), place = lap ? `It reaches its elastic limit in shear ${peakPlace(report)}.` : "The load at which it reaches its elastic limit in shear.";
    return { lead: `The adhesive yields at ${shown(elasticLimit(report))} ${force}`, second: stated ?? place, rest: [...(stated ? [place] : []), ...rest.filter((line) => line !== stated).slice(1)] };
  }
  const [second, ...more] = rest;
  return { lead: said.heading, second: second ?? null, rest: more };
}

/** An answer's words with what our pages say of it in place of its own lines: the line on the factor of safety stays with the load it leads with
 * (ADR-0136 amendment 14). */
export const proseUnder = <W extends { rest: string[] }>(words: W, prose: { lines: string[]; from?: string | null }): W =>
  ({ ...words, rest: [...words.rest.filter((line) => saysFactor(line) || line.startsWith(NOT_MADE)), ...prose.lines, ...(prose.from ? [prose.from] : [])] });

/** What a change did to the value asked for: the answer to the same question before it, or that it is the same. */
export function beforeSaid(was: RepairReport | null, now: RepairReport, asks: RepairTopic, counted = false): string | null {
  const said = (r: RepairReport): string | null => {
    if (asks === "limit") return elasticLimit(r) === null ? null : `${shown(elasticLimit(r))} ${unitText(r.units.force)}`;
    return r.lap.answer ? `${shown(Math.abs(r.lap.answer.peak_shear.value))} ${unitText(r.units.stress)}, ${peakPlace(r)}` : null;
  };
  const before = was && said(was);
  return !before ? null : before === said(now) ? "Before this change it was the same." : `Before this change${counted ? ", without the factor" : ""}: ${before}.`;
}

/** The drawings of an answer, the one that answers the question first. */
export type RepairFigure = "section" | "bond" | "forces";
export function repairFigures(asks: RepairTopic, form: RepairForm, worked: RepairWorked): RepairFigure[] {
  const curve = !!worked.views.lap || !!worked.slice;
  if (["size", "steps", "layup", "stated"].includes(asks) || !curve) return ["section"];
  if (asks === "forces") return worked.views.lap ? ["section", "forces"] : ["section"];
  if (form === "explanation") return worked.views.lap ? ["bond", "forces"] : ["bond"];
  return form === "curve" ? ["bond", "section"] : ["section", "bond"];
}

/** Whether an answer is read from the solved slice, so its curves are drawn with it. */
export const fromSlice = (asks: RepairTopic): boolean => ["peel", "ply", "plystress", "first", "analysis"].includes(asks);

/** What the calculation is, in the small line under the answer. */
export const repairMethod = (asks: RepairTopic, worked: RepairWorked): string => (worked.slice && fromSlice(asks)
  ? "Finite element slice along the load · linear elastic" : "Hand calculation · stepped lap, shear lag · peel not included");

/** The working by hand, a row for each step of the lap from the repair's edge inward: how long it is beside the length the load needs to
 * pass, what the patch carries at its inner end, and the shear at its two ends. The engine's numbers, in the order it works them. */
export type RepairWorkingTable = { lines: string[]; head: string[]; rows: string[][] };
export function repairWorkingTable(report: RepairReport): RepairWorkingTable | null {
  const { lap } = report, answer = lap.answer, length = unitText(report.units.length), force = unitText(report.units.force), stress = unitText(report.units.stress);
  if (!answer || lap.load === undefined) return null;
  return {
    lines: [
      `Under ${shown(lap.load)} ${force}, each ledge hands part of the load from the laminate to the patch through the adhesive.`,
      "In each step λ² = G/η · (1/(E₁t₁) + 1/(E₂t₂)): G and η are the adhesive's shear modulus and thickness, E and t the modulus and thickness of the patch over the step and of the laminate under it.",
      "The larger λL is, the longer the step is beside the length the load needs to pass, and the more the stress crowds to its ends.",
    ],
    head: ["Step, from the edge inward", `Length (${length})`, "λL", `Patch carries at its inner end (${force})`, `Shear, outer end (${stress})`, `Shear, inner end (${stress})`],
    rows: lap.steps.map((s, k) => [s.name, shown(s.length), shown(answer.lambda_length[k], 3), shown(answer.boundary_forces[k + 1]), shown(Math.abs(answer.shear_at_ends[k][0])), shown(Math.abs(answer.shear_at_ends[k][1]))]),
  };
}

/** What the hand answer takes the repair to be, and what of it the engineer left unsaid. */
export function repairAssumptions(worked: RepairWorked): { is: string[]; not: string[] } {
  const { repair, report } = worked, flush = kindOf(repair) === "flush", own = !valueAt(repair, "patch.library") && valueAt(repair, "patch.E1") === undefined;
  return {
    is: [
      "The laminate and the patch are taken as bars joined by the adhesive in shear, along a slice through the middle of the repair, in the direction of the load.",
      ...(own ? [`No other material is stated for the patch, so it is taken as the laminate's own${flush && !valueAt(repair, "patch.layup") ? ", each ply at the angle of the ply it replaces" : ""}.`] : []),
      ...(report.patch_shape === "round" ? ["The repair is round, and the slice does not count the load that goes round it in the panel."] : []),
      LIMITS[2],
    ],
    not: ["Peel stress, bending, and shear through the plies' thickness.", "Damage of the plies, and how the bond parts once the adhesive yields.", "Cure stresses, moisture, temperature, fatigue and the quality of the bond."],
  };
}

/** The sentence the check's button stands for: planned with the values the engineer then gives. */
export const SLICE_ASK = "Solve the slice of the repair with a finite element model";
/** What a finite element model of the slice needs beside the repair, asked for by code when the button is tapped. */
export function sliceNeeds(needs: readonly SolveNeed[]): string {
  const listed = needs.map((n) => n.words);
  if (!listed.length) return "";
  return `The finite element model also needs ${listed.length > 1 ? `${listed.slice(0, -1).join("; ")}; and ${listed[listed.length - 1]}` : listed[0]}. What ${listed.length > 1 ? "are they" : "is it"}?`;
}

/** What a repair still to be stated is asked for: every value one needs, none of them filled in. */
export const STATE_REPAIR = ["State the repair in one message: the laminate's material and layup, the size of the damage, whether the patch is flush in a stepped cut or bonded on top, the number of steps with the plies and the length of each, the adhesive's thickness and shear modulus, and the load.",
  "With the adhesive's shear strength, you also get the load at which it yields. A value you leave out is asked for, never filled in."];
/** What the conversation offers beside a repair that nothing has been said of yet, as one opened from the example. */
export const REPAIR_BEGIN = "Every answer is worked by our solver on this repair, and a change you ask for is made on it.";
export const REPAIR_ASKS = "What is the largest shear stress in the adhesive?";
/** What a question of the result is told while no repair is stated. */
export const NO_REPAIR: RepairSaid = { kind: "help", heading: "No repair is stated yet", lines: STATE_REPAIR, data: {} };

/** The place of the largest shear, for the question of why it is there. */
export const whyThere = (report: RepairReport): string => `Why is the shear stress in the adhesive highest ${peakPlace(report)}?`;
