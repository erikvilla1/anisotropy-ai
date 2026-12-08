/** The bonded joint's chat (ADR-0184 amendment 2): where a model reads, a sentence that states the joint, or changes it, is planned by
 * the API with the joint the page holds (`POST /v1/workspace/joint-plans`) and shown on a plan's card; a question of the result the page
 * holds is answered from the engine's answer by the page's own patterns, model or not. With no model, a sentence the patterns do not read
 * is said plainly, with what to do instead. Every number is the engine's (ADR-0001): this file words the report and computes nothing. */
import { shown, unitText } from "./repair";
import { adhesiveLine, adhesiveName, adherendName, CRITERION_WORDS, jointHeadline, JOINT_IS, JOINT_LEAVES_OUT, NOT_A_STRENGTH, peakPlace, PLY_CHECK_IS, plyPlace, type JointPlace,
  type JointPlaceAnswer, type JointReport, type JointState } from "./joint";

/** Who answers (amendment 4 adds `joint-place`: a question at a place the stations do not hold, asked of the engine at that place). */
export const JOINT_ROUTES = ["joint-plan", "joint-answer", "joint-place", "joint-help"] as const;
export type JointRoute = (typeof JOINT_ROUTES)[number];
/** What a question of the result asks: where the shear stress is largest, the elastic limit load, each adherend's force at the steps'
 * ends, the load each step passes, the shear stress at every station, the values at a place named in words, what the calculation
 * leaves out, or the answer whole. */
export type JointQuestion = "peak" | "limit" | "forces" | "steps" | "stations" | "place" | "outside" | "whole" | "ply";
export type JointAsk = { route: JointRoute; text: string; asks?: JointQuestion };
export type JointSaid = { kind: "answer" | "help" | "opened"; heading: string; lines: string[]; asks?: JointQuestion };

/** A question of the adherends' plies (amendment 6): which ply fails first, what fails first, a criterion or its value. */
const PLY = /\b(?:which|whcih|wich|what|first)\s+ply\b|\bply\b[^?]*\b(?:fail|break|crack)|\bplies\b[^?]*\b(?:fail|strength|checked|stress)|\b(?:what|where|which)\b[^?]*\bfails?\s+first\b|\bfirst\s+ply\s+failure\b|\btsai[\s-]*(?:wu|hill)\b|\bcriteri(?:on|a)\b|\bstrength\s+ratio\b/i;
const PEAK = /\b(?:peak|largest|highest|maximum|max|biggest|greatest)\b.*\b(?:shear|stress|tau)\b|\b(?:shear|stress|tau)\b.*\b(?:peak|largest|highest|maximum|max)\b|\bwhere\b.*\b(?:shear|stress|tau)\b/i;
const LIMIT = /\belastic\b|\blimit\s+load\b|\bhow\s+much\s+(?:load|force)\b|\bwhat\s+load\b/i;
/** What the calculation leaves out (ADR-0184): asked of, it is said plainly, never answered from the shear-lag model. */
const OUTSIDE = /\bpeel|\bbending\b|\bplastic|\byield|\bfatigue\b|\bthrough\s+(?:the|its)\s+thickness\b|\bresidual\b|\bcreep\b/i;
const FORCES = /\bforces?\b|\bload\s+(?:in|on)\s+(?:each|both|the)\s+(?:adherend|side|part)s?\b|\bcarr(?:y|ies)\b|\btransfer/i;
/** The load each step's adhesive passes from one adherend to the other (amendment 4): "how much load does each step transfer?", "which
 * step carries the most?", "what does step 2 pass?". */
const STEPS = /\b(?:each|every|per|which)\s+step\b.*\b(?:transfer|pass|share|takes?|carr)|\bsteps?\s+\d+\b.*\b(?:transfer|pass|share|takes?)\b|\b(?:transfer|pass(?:es)?|share)\b.*\b(?:each|every|per)\s+step\b|\bload\s+per\s+step\b/i;
/** The shear stress at every station: along the bondline, its distribution or profile, at each point. */
const STATIONS = /\b(?:every|each|all(?:\s+the)?)\s+(?:stations?|points?|places?)\b|\balong\s+the\s+(?:joint|bond(?:line)?|lap|overlap|adhesive)\b|\bdistribution\b|\b(?:profile|curve)\b/i;
/** A change asked for, which a place question never is. */
const CHANGES = /\b(?:make|change|set|add|remove|use|instead|increase|decrease|double|halve)\b/i;
/** A quantity of the result: what a place question without a question's form still asks for. */
const QUANTITY = /\b(?:shear|stress|tau|forces?|loads?|tension|carr(?:y|ies))\b/i;
/** The answer at the elastic limit, not under the load stated. */
const AT_LIMIT = /\b(?:at|on\s+reaching)\s+(?:its|the)\s+(?:elastic\s+)?limit\b|\bat\s+(?:the\s+)?elastic\s+limit\b/i;
/** A step's named place: "the middle of step 2", "step 3's end", "halfway along step 1". */
const STEP_PLACE = /\b(start|beginning|end|midd?le|centre|center|mid-?point|half-?way)\s+(?:of|along|through)\s+step\s+(\d+)\b|\bstep\s+(\d+)(?:'s)?\s+(start|beginning|end|midd?le|centre|center|mid-?point)\b/i;
const FRACTIONS: Record<string, number> = { start: 0, beginning: 0, end: 1, middle: 0.5, midle: 0.5, centre: 0.5, center: 0.5, midpoint: 0.5, "mid-point": 0.5,
  halfway: 0.5, "half-way": 0.5 }; // "midle" too (criterion 10)
/** The joint's own ends: its start, where the load-out adherend's tip is, and its far end. */
const JOINT_END = /\b(?:the\s+)?joint'?s\s+(start|far\s+end|end)\b|\b(?:the\s+)?(start|far\s+end|end)\s+of\s+the\s+(?:joint|lap|bond(?:line)?|overlap)\b|\b(tip)\b/i;
/** A distance from the joint's start: "x = 12", "at 12 mm", "0.3 in from the start". A number with no length unit is a place only after
 * "x =", so "at 250 N/mm" is a load and never a place. */
const LENGTHS = "(mm|cm|in|inch(?:es)?|m)";
const X_IS = new RegExp(`\\bx\\s*=\\s*(\\d+(?:\\.\\d+)?|\\.\\d+)\\s*(?:${LENGTHS}\\b)?`, "i");
const AT_LENGTH = new RegExp(`\\b(?:at|from)\\s+(\\d+(?:\\.\\d+)?|\\.\\d+)\\s*${LENGTHS}\\b(?!\\s*\\/)(?!\\s+(?:steps?|the|each|every|of|this|that|thick|long|wide)\\b)`, "i");
const LENGTH_FROM = new RegExp(`(\\d+(?:\\.\\d+)?|\\.\\d+)\\s*${LENGTHS}\\s+(?:from|along)\\s+(?:the\\s+)?(?:joint'?s\\s+)?(?:start|tip|beginning)\\b`, "i");

const unitOf = (written: string | undefined): string | undefined => written === undefined ? undefined : /^inch/i.test(written) ? "in" : written.toLowerCase();

/** A place along the joint named in words (amendment 4), as the engine takes it: a step and how far along it, or a distance from the
 * joint's start with the unit written beside it (none: the table's own). `steps` is the joint's number of steps, for its far end. */
export function jointPlace(text: string, steps: number): JointPlace | undefined {
  const named = STEP_PLACE.exec(text);
  if (named) return { step: Number(named[2] ?? named[3]), fraction: FRACTIONS[(named[1] ?? named[4]).toLowerCase()] };
  const end = JOINT_END.exec(text);
  if (end) return /end/i.test(end[1] ?? end[2] ?? "") ? { step: Math.max(1, steps), fraction: 1 } : { step: 1, fraction: 0 };
  const distance = X_IS.exec(text) ?? AT_LENGTH.exec(text) ?? LENGTH_FROM.exec(text);
  if (!distance) return undefined;
  const unit = unitOf(distance[2]);
  return unit ? { x: Number(distance[1]), unit } : { x: Number(distance[1]) };
}

const words = (text: string): number => text.trim().split(/\s+/).filter(Boolean).length;
/** A question at a place: short, no change asked for, a question's form or a quantity named, and no more numbers than a place takes; a
 * sentence that states a joint and asks at a place in its last words is the planner's. */
function asksAtPlace(text: string): boolean {
  const numbers = (text.match(/\d+(?:\.\d+)?/g) ?? []).length;
  return jointPlace(text, 1) !== undefined && numbers <= 2 && words(text) <= 20 && !CHANGES.test(text) && (QUESTION.test(text.trim()) || QUANTITY.test(text));
}

const YES_NO = /^(?:is|are|does|do|will|would|can|could|has|have)\b/i;
const QUESTION = /\?\s*$|^(?:what|where|which|whcih|wich|how|is|does|do|can|tell|show|give)\b/i;
/** A sentence that states a value or asks for a change: a number, or a word that changes the joint. */
const STATES = /\d|\b(?:make|change|set|add|remove|use|thicker|thinner|longer|shorter|stiffer|softer|another|instead|steps?)\b/i;

/** A question of the result in the page's patterns, or none. */
export function jointQuestion(text: string): JointQuestion | undefined {
  if (OUTSIDE.test(text)) return "outside";
  if (asksAtPlace(text)) return "place";
  if (PLY.test(text)) return "ply";
  if (STEPS.test(text)) return "steps"; // before the limit's "how much load"
  if (PEAK.test(text)) return "peak";
  if (LIMIT.test(text)) return "limit";
  if (STATIONS.test(text) && /\b(?:shear|stress|tau)\b/i.test(text)) return "stations";
  if (FORCES.test(text)) return "forces";
  if (/\b(?:result|answer|summary|summari[sz]e|how\s+does\s+it\s+do)\b/i.test(text)) return "whole";
  return undefined;
}

/** Who answers a message: the API's planner for a sentence that states or changes the joint, or any sentence the patterns do not read,
 * where a model reads (`modelReads`); the page for a question of the result it reads; otherwise what can be asked. */
export function routeJointAsk(text: string, modelReads: boolean): JointAsk {
  const asks = jointQuestion(text);
  if (asks === "place") return { route: "joint-place", text, asks }; // asked of the engine at that place, model or not
  const bare = text.replace(/\bsteps?\s+\d+\b/gi, "step"); // "step 2" names a step, not a value
  if (asks && QUESTION.test(text.trim()) && !/\d/.test(bare)) return { route: "joint-answer", text, asks };
  if (modelReads) return { route: "joint-plan", text };
  if (asks && !STATES.test(bare)) return { route: "joint-answer", text, asks };
  return { route: "joint-help", text };
}

const force = (report: JointReport) => unitText(report.units.force);
const stress = (report: JointReport) => unitText(report.units.stress);

/** The state an adhesive is answered in: under the load stated, else at its elastic limit load; at its elastic limit first when the
 * question asks there (`limit`). */
function stateOf(report: JointReport, index: number, limit = false): { state: JointState; at: string } | null {
  const a = report.adhesives[index];
  const atLimit = a.at_limit ? { state: a.at_limit, at: `at its elastic limit, ${shown(Math.abs(a.at_limit.load))} ${force(report)}` } : null;
  if (limit && atLimit) return atLimit;
  if (a.at_load) return { state: a.at_load, at: `at ${shown(Math.abs(a.at_load.load))} ${force(report)}` };
  return atLimit;
}

/** Where a place is, in words: "at the middle of step 2 (12 mm)", "at 12.7 mm, in step 2". */
export function placeWords(place: { x: number; step: number; fraction: number }, report: JointReport): string {
  const at = `${shown(place.x)} ${unitText(report.units.length)}`;
  if (place.fraction === 0) return `at the start of step ${place.step} (${at})`;
  if (place.fraction === 1) return `at the end of step ${place.step} (${at})`;
  if (Math.abs(place.fraction - 0.5) < 1e-9) return `at the middle of step ${place.step} (${at})`;
  return `at ${at}, in step ${place.step}`;
}

const NO_LOAD: JointSaid = { kind: "help", heading: "No load to answer at", lines: ["State the load, or the adhesive's shear strength, in the model tree."] };
const MOST = 1 - 1e-9; // two steps that pass the same load to the last bits pass the most together

/** A question at a place, answered from the engine's answer at that place (`report`, the joint worked with the place asked for): the
 * shear stress there, or each adherend's force when the question asks for the force, under the load stated or at the elastic limit. */
export function jointPlaceAnswer(report: JointReport, question: string): JointSaid {
  const limit = AT_LIMIT.test(question), forces = /\bforces?\b|\bcarr(?:y|ies)\b|\btension\b/i.test(question);
  const several = report.adhesives.length > 1;
  const found = report.adhesives.map((_, i) => stateOf(report, i, limit));
  const first = found[0], place: JointPlaceAnswer | undefined = first?.state.places?.[0];
  if (!first || !place) return first ? { kind: "help", heading: "That place was not answered", lines: ["Ask again with the step, or a distance from the joint's start."] } : NO_LOAD;
  const where = placeWords(place, report);
  const inName = theName(adherendName(report, "load_in")), outName = theName(adherendName(report, "load_out"));
  const forceLine = (p: JointPlaceAnswer) => `${inName} ${shown(p.load_in_force)} ${force(report)}, ${outName} ${shown(p.load_out_force)} ${force(report)}`;
  if (several) {
    const each = report.adhesives.map((a, i) => {
      const p = found[i]?.state.places?.[0];
      return p ? `${adhesiveName(a, i)}: ${forces ? forceLine(p) : `${shown(Math.abs(p.shear))} ${stress(report)}`}, ${found[i]!.at}` : `${adhesiveName(a, i)}: no load to answer at`;
    });
    return { kind: "answer", heading: `${forces ? "Each adherend's force" : "The shear stress"} ${where}`, asks: "place", lines: each };
  }
  if (forces) {
    return { kind: "answer", heading: `Forces ${where}`, asks: "place",
      lines: [`${capital(inName)}: ${shown(place.load_in_force)} ${force(report)}`, `${capital(outName)}: ${shown(place.load_out_force)} ${force(report)}`,
        `Per unit width, ${first.at}, by hand. The shear stress in the adhesive there is ${shown(Math.abs(place.shear))} ${stress(report)}.`] };
  }
  return { kind: "answer", heading: `${shown(Math.abs(place.shear))} ${stress(report)}, ${where}`, asks: "place",
    lines: [`The shear stress in the adhesive there, ${first.at}, by hand.`, `Each adherend's force there: ${forceLine(place)}.`] };
}

/** A part's name in a sentence: "the titanium strap", "the load-in adherend". */
const theName = (name: string): string => (/^the\b/i.test(name) ? `the${name.slice(3)}` : `the ${name}`);
const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/** The table to ask the engine with for a question at a place: the joint the page holds with that one place asked for. Null when the
 * question names no place. */
export function withPlaceAsked<T extends { stations?: { divisions?: number; at?: JointPlace[] }; steps: unknown[] }>(joint: T, question: string): T | null {
  const place = jointPlace(question, joint.steps.length);
  return place ? { ...joint, stations: { ...(joint.stations ?? {}), at: [place] } } : null;
}



/** "Which ply fails first?" (amendment 6): the engine's first ply of the adherends, where, by which criterion, its strength ratio and the
 * load it reaches its strength at, a ply tied with it, and the adhesive's elastic limit beside it. Every number is the engine's. */
export function jointPlyAnswer(report: JointReport, question = ""): JointSaid {
  const a = report.adhesives[0];
  const check = a.plies ?? null;
  if (!check) {
    return { kind: "help", heading: "No ply is checked: the adherends are stated by their modulus", asks: "ply",
      lines: ["State an adherend's layup and its ply material under Adherends: each step's plies are then checked at both its ends."] };
  }
  const first = check.first;
  if (!first) return { kind: "answer", heading: "No ply is loaded", asks: "ply", lines: ["Neither adherend carries a force at a step's end."] };
  const F = force(report), S = stress(report), L = unitText(report.units.length);
  const criterion = CRITERION_WORDS[check.criterion] ?? check.criterion;
  const full = `${capital(plyPlace(first, report))} fails first, at ${shown(first.load)} ${F}`;
  // a criterion named that is not the check's is said so first, with where it is chosen (criterion 1)
  const named = /\btsai[\s-]*wu\b/i.test(question) ? "tsai_wu" : /\btsai[\s-]*hill\b/i.test(question) ? "tsai_hill" : /\bmax(?:imum)?\s+strain\b/i.test(question) ? "max_strain" : null;
  const other = named && named !== check.criterion ? named : null;
  const heading = other ? `Not by ${CRITERION_WORDS[other]}: the plies are checked by ${criterion}`
    : full.length <= 64 ? full : `${capital(plyPlace(first, report))}, at ${shown(first.load)} ${F}`;
  const scale = Math.max(...first.stress.map(Math.abs));
  const clean = (v: number) => (Math.abs(v) < 1e-9 * scale ? 0 : v);
  const under = check.under === "load" ? `strength ratio ${shown(first.strength_ratio)} on the ${shown(Math.abs(a.at_load?.load ?? 0))} ${F} stated`
    : "the load it reaches its strength at, worked on one unit of load as no load is stated";
  const tied = check.steps.filter((r) => r !== first && !(r.step === first.step && r.adherend === first.adherend)
    && Math.abs(r.strength_ratio - first.strength_ratio) <= 1e-9 * first.strength_ratio);
  const limit = a.elastic_limit_load;
  const lines = [
    ...(other ? [`${full}. Choose ${CRITERION_WORDS[other]} under Check in the model tree to check them by it${other === "tsai_wu" ? ", with its interaction term f12*" : ""}.`] : []),
    `In step ${first.step}, at its ${first.end} (${shown(first.x)} ${L}), where it carries ${shown(Math.abs(first.force))} ${F}: ${first.mode ?? "its strength"} by ${criterion}; ${under}.`,
    `Its three stresses there: ${shown(clean(first.stress[0]))} along the fibres, ${shown(clean(first.stress[1]))} across them and ${shown(clean(first.stress[2]))} in-plane shear, in ${S}; ply ${first.ply} of the step's ${first.plies}, bottom face first.`,
    ...(tied.length ? [`Tied with ${tied.map((r) => `${plyPlace(r, report)} in step ${r.step}`).join(" and ")}.`] : []),
    ...(limit !== null ? [Math.abs(limit) < first.load ? `Before it, the adhesive reaches its elastic limit, at ${shown(Math.abs(limit))} ${F}.`
      : `The adhesive reaches its elastic limit after it, at ${shown(Math.abs(limit))} ${F}.`] : []),
    ...(report.adhesives.length > 1 ? [`For ${adhesiveName(a, 0)}; each adhesive passes the load differently, so its first ply is its own.`] : []),
    PLY_CHECK_IS,
  ];
  return { kind: "answer", heading, asks: "ply", lines };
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
  if (asks === "ply") return jointPlyAnswer(report, question);
  if (asks === "place") return jointPlaceAnswer(report, question); // the engine's answer with the place asked for (`withPlaceAsked`)
  if (asks === "steps") {
    const found = stateOf(report, 0, AT_LIMIT.test(question));
    const loads = found?.state.step_loads;
    if (!found) return NO_LOAD;
    if (!loads?.length) return { kind: "help", heading: "Not in this answer", lines: ["Each adherend's force at every step's end is: ask “what force does each adherend carry?”"] };
    const each = loads.map((l) => `Step ${l.step}: ${shown(Math.abs(l.load))} ${force(report)}`);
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
    return { kind: "answer", heading: `The load each step passes, ${found.at}`, asks, lines: [through, ...each,
      ...(several ? [`For ${adhesiveName(report.adhesives[0], 0)}; ask at a place for the others.`] : [])] };
  }
  if (asks === "stations") {
    const found = stateOf(report, 0, AT_LIMIT.test(question));
    if (!found) return NO_LOAD;
    const SHOWN = 41;
    const lines = found.state.stations.slice(0, SHOWN).map((st) => `${placeWords(st, report).replace(/^at (the )?/, "")}: ${shown(Math.abs(st.shear))} ${stress(report)}`);
    const more = found.state.stations.length - SHOWN;
    return { kind: "answer", heading: `The shear stress at each station, ${found.at}`, asks,
      lines: [...lines, ...(more > 0 ? [`And ${more} more in the stations table under Details.`] : []),
        ...(several ? [`For ${adhesiveName(report.adhesives[0], 0)}; the others are in the stations table.`] : [])] };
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
      "Ask “where is the shear stress highest?”, “what is the shear stress at the middle of step 2?” or “how much load does each step pass?”"] };
}
