/** The bonded joint's chat (ADR-0184 amendment 2): where a model reads, a sentence that states the joint, or changes it, is planned by
 * the API with the joint the page holds (`POST /v1/workspace/joint-plans`) and shown on a plan's card; a question of the result the page
 * holds is answered from the engine's answer by the page's own patterns, model or not. With no model, a sentence the patterns do not read
 * is said plainly, with what to do instead. Every number is the engine's (ADR-0001): this file words the report and computes nothing. */
import { shown, unitText } from "./repair";
import { adhesiveLine, adhesiveName, adherendName, jointHeadline, JOINT_IS, JOINT_LEAVES_OUT, NOT_A_STRENGTH, peakPlace, type JointReport,
  type JointState } from "./joint";

export const JOINT_ROUTES = ["joint-plan", "joint-answer", "joint-help"] as const;
export type JointRoute = (typeof JOINT_ROUTES)[number];
/** What a question of the result asks: where the shear stress is largest, the elastic limit load, each adherend's force, or the answer whole. */
export type JointQuestion = "peak" | "limit" | "forces" | "outside" | "whole";
export type JointAsk = { route: JointRoute; text: string; asks?: JointQuestion };
export type JointSaid = { kind: "answer" | "help" | "opened"; heading: string; lines: string[]; asks?: JointQuestion };

const PEAK = /\b(?:peak|largest|highest|maximum|max|biggest|greatest)\b.*\b(?:shear|stress|tau)\b|\b(?:shear|stress|tau)\b.*\b(?:peak|largest|highest|maximum|max)\b|\bwhere\b.*\b(?:shear|stress|tau)\b/i;
const LIMIT = /\belastic\b|\blimit\s+load\b|\bhow\s+much\s+(?:load|force)\b|\bwhat\s+load\b/i;
/** What the calculation leaves out (ADR-0184): asked of, it is said plainly, never answered from the shear-lag model. */
const OUTSIDE = /\bpeel|\bbending\b|\bplastic|\byield|\bfatigue\b|\bthrough\s+(?:the|its)\s+thickness\b|\bresidual\b|\bcreep\b/i;
const FORCES = /\bforces?\b|\bload\s+(?:in|on)\s+(?:each|both|the)\s+(?:adherend|side|part)s?\b|\bcarr(?:y|ies)\b|\btransfer/i;
const YES_NO = /^(?:is|are|does|do|will|would|can|could|has|have)\b/i;
const QUESTION = /\?\s*$|^(?:what|where|which|how|is|does|do|can|tell|show|give)\b/i;
/** A sentence that states a value or asks for a change: a number, or a word that changes the joint. */
const STATES = /\d|\b(?:make|change|set|add|remove|use|thicker|thinner|longer|shorter|stiffer|softer|another|instead|steps?)\b/i;

/** A question of the result in the page's patterns, or none. */
export function jointQuestion(text: string): JointQuestion | undefined {
  if (OUTSIDE.test(text)) return "outside";
  if (PEAK.test(text)) return "peak";
  if (LIMIT.test(text)) return "limit";
  if (FORCES.test(text)) return "forces";
  if (/\b(?:result|answer|summary|summari[sz]e|how\s+does\s+it\s+do)\b/i.test(text)) return "whole";
  return undefined;
}

/** Who answers a message: the API's planner for a sentence that states or changes the joint, or any sentence the patterns do not read,
 * where a model reads (`modelReads`); the page for a question of the result it reads; otherwise what can be asked. */
export function routeJointAsk(text: string, modelReads: boolean): JointAsk {
  const asks = jointQuestion(text);
  if (asks && QUESTION.test(text.trim()) && !/\d/.test(text)) return { route: "joint-answer", text, asks };
  if (modelReads) return { route: "joint-plan", text };
  if (asks && !STATES.test(text)) return { route: "joint-answer", text, asks };
  return { route: "joint-help", text };
}

const force = (report: JointReport) => unitText(report.units.force);
const stress = (report: JointReport) => unitText(report.units.stress);

/** The state an adhesive is answered in: under the load stated, else at its elastic limit load. */
function stateOf(report: JointReport, index: number): { state: JointState; at: string } | null {
  const a = report.adhesives[index];
  if (a.at_load) return { state: a.at_load, at: `at ${shown(Math.abs(a.at_load.load))} ${force(report)}` };
  if (a.at_limit) return { state: a.at_limit, at: `at its elastic limit, ${shown(Math.abs(a.at_limit.load))} ${force(report)}` };
  return null;
}

/** A question of the result answered from the engine's answer (`asks`), or the answer whole. */
export function jointAnswer(asks: JointQuestion | undefined, report: JointReport | null, question = ""): JointSaid {
  if (asks === "outside") return { kind: "answer", heading: "Not in this calculation", asks, lines: [JOINT_IS, "It leaves out:", ...JOINT_LEAVES_OUT] };
  if (!report) return { kind: "help", heading: "No answer yet", lines: ["The joint is answered once every value it needs is in the model tree."] };
  const several = report.adhesives.length > 1;
  if (asks === "peak") {
    if (!several) {
      const found = stateOf(report, 0);
      if (!found) return { kind: "help", heading: "No load to answer at", lines: ["State the load, or the adhesive's shear strength, in the model tree."] };
      const peak = found.state.peak_shear;
      return { kind: "answer", heading: `${shown(Math.abs(peak.value))} ${stress(report)}, ${peakPlace(peak, report)}`, asks,
        lines: [`The largest shear stress in the adhesive, ${found.at}, by hand.`] };
    }
    const lines = report.adhesives.map((a, i) => {
      const found = stateOf(report, i);
      return found ? `${adhesiveName(a, i)}: ${shown(Math.abs(found.state.peak_shear.value))} ${stress(report)} ${peakPlace(found.state.peak_shear, report)}, ${found.at}`
        : `${adhesiveName(a, i)}: no load to answer at`;
    });
    return { kind: "answer", heading: "The largest shear stress of each adhesive", asks, lines };
  }
  if (asks === "limit") {
    // the heading short (criterion 8); "is it still elastic at this load?" opens with Yes or No (criterion 1), from the engine's answer
    // under the load stated, and the headline follows in full
    const limits = report.adhesives.filter((a) => a.elastic_limit_load !== null);
    const each = several ? report.adhesives.map((a, i) => `${adhesiveName(a, i)}: ${a.elastic_limit_load === null ? "no shear strength stated, so no elastic limit"
      : `elastic limit ${shown(Math.abs(a.elastic_limit_load))} ${force(report)}`}`) : [];
    if (!limits.length) return { kind: "answer", heading: "No elastic limit: no shear strength is stated", asks, lines: [`${jointHeadline(report)}.`] };
    const load = report.adhesives[0].at_load?.load;
    const elastic = limits.every((a) => load === undefined || Math.abs(load) <= Math.abs(a.elastic_limit_load!));
    const at = load === undefined ? "" : `${shown(Math.abs(load))} ${force(report)}`;
    const heading = YES_NO.test(question.trim()) && load !== undefined && limits.length === report.adhesives.length
      ? (elastic ? `Yes, ${several ? "every adhesive stays" : "it stays"} elastic at ${at}` : `No, ${several ? "not every adhesive is" : "it is not"} elastic at ${at}`)
      : several ? "Each adhesive's elastic limit load" : `${shown(Math.abs(limits[0].elastic_limit_load!))} ${force(report)}, the elastic limit load`;
    return { kind: "answer", heading, asks, lines: [`${jointHeadline(report)}.`, ...each, NOT_A_STRENGTH] };
  }
  if (asks === "forces") {
    const found = stateOf(report, 0);
    if (!found) return { kind: "help", heading: "No load to answer at", lines: ["State the load, or the adhesive's shear strength, in the model tree."] };
    const length = unitText(report.units.length);
    const lines = found.state.boundaries.map((b) => `At ${shown(b.x)} ${length}: ${adherendName(report, "load_in")} ${shown(b.load_in_force)} ${force(report)}, `
      + `${adherendName(report, "load_out").replace(/^The /, "the ")} ${shown(b.load_out_force)} ${force(report)}`);
    return { kind: "answer", heading: `Each adherend's force at every step's end, ${found.at}`, asks,
      lines: [...lines, ...(several ? [`For ${adhesiveName(report.adhesives[0], 0)}; the others are in the forces table.`] : [])] };
  }
  return { kind: "answer", heading: jointHeadline(report), asks: "whole",
    lines: report.adhesives.map((a, i) => `${adhesiveName(a, i)}: ${adhesiveLine(a, report)}`) };
}

/** What the chat says under words that only asked for a bonded joint, carried from the page that opened this one (ADR-0124
 * amendment 1): the page they opened is the answer. */
export const JOINT_OPENED: JointSaid = { kind: "opened", heading: "Bonded joint",
  lines: ["Say what to change in the joint shown here, or ask about it."] };

/** What the chat says to a message it cannot read here: where a model reads, a sentence is planned; with none, the tree is where the
 * joint changes. */
export function jointHelp(): JointSaid {
  return { kind: "help", heading: "Not a question I can read here",
    lines: ["Change the joint in the model tree at left: it is worked again on every change.",
      "Ask “where is the shear stress highest?”, “what is the elastic limit load?” or “what force does each adherend carry?”"] };
}
