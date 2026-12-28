/** The patch repair's CAD assistant (ADR-0157, slice 5 of the CAD plan): short sentences about the repair's shape are read here by fixed
 * patterns into the typed shape changes the API previews (`/v1/repairs/shape-changes`, ADR-0151), at once and with no model. A number is
 * passed as the engineer wrote it, with the unit they wrote: "20 % longer" is the factor 1.2, "5 mm bigger" the amount 5 mm, "400 mm" the
 * value, and the engine works out every new size (ADR-0001). What the template cannot hold (a scarf, steps of different lengths, a repair
 * off the panel's middle) and the thickness, which the plies give, are refused in plain words. Pure, so the question banks
 * (`tests/assistant-questions/cad-repair-shape.json`) try the very reading the page makes. */
import { OTHERS_LINES, PRIVATE_TITLES, privateAsked, type PrivateTopic } from "./chat-private";
import { percentFactor, plainCad, unitOf } from "./cad-chat";
import { anglesText, countOf, countValue, featureOf, lengthText, repairJudgedWords, repairSendHeld, shortLabel, sizeOf, workedOf, type RepairKind,
  type RepairShapeChange, type RepairShapeMap } from "./cad-repair";
import { shown } from "./repair";
import { readIntent } from "./work-intent";

/** Every way the repair's CAD assistant answers a message, in the order `routeRepairCadAsk` tries them. The question banks ask at least one
 * question that takes each (ADR-0121). */
export const REPAIR_CAD_ROUTES = ["repair-cad-private", "repair-cad-apply", "repair-cad-ignore", "repair-cad-section", "repair-cad-results", "repair-cad-check",
  "repair-cad-steps", "repair-cad-sizes", "repair-cad-kind", "repair-cad-change", "repair-cad-ask", "repair-cad-refused", "repair-cad-unread"] as const;
export type RepairCadRoute = (typeof REPAIR_CAD_ROUTES)[number];

export type RepairCadAsk =
  | { route: "repair-cad-private"; topic: PrivateTopic } // a key, the hidden prompt or another person's work: fixed words, never a model (ADR-0139)
  | { route: "repair-cad-apply" } // "apply", "yes": the change shown over the repair is applied
  | { route: "repair-cad-ignore" } // "no": the change shown is put away
  | { route: "repair-cad-section"; target: "fea" | "laminate" | "cad" | "wing" } // the repair in FEA, Laminate, CAD for a coupon, or the wing in CAD
  | { route: "repair-cad-results" } // the bondline's stresses, the slice: worked in FEA
  | { route: "repair-cad-check" } // whether the repair can be made from its sizes
  | { route: "repair-cad-steps"; step?: number; cuts?: boolean } // the steps one by one, or the one named (and whether what it cuts is asked)
  | { route: "repair-cad-sizes"; keys: string[] } // the repair's sizes, counts or what the engine works out: all, or those named
  | { route: "repair-cad-kind"; kind: RepairKind } // the other kind of repair: the template changed
  | { route: "repair-cad-change"; changes: RepairShapeChange[] } // typed changes, previewed over the repair
  | { route: "repair-cad-ask"; question: string } // a change that needs what the message did not give
  | { route: "repair-cad-refused"; reason: string } // a change the template cannot make
  | { route: "repair-cad-unread"; part: string | null }; // nothing here reads it

// ------------------------------------------------------------------------------------------------------------- the words

const NUM = String.raw`(\d+(?:\.\d+)?|\.\d+)`;
const UNITS = String.raw`mm|millimet(?:er|re)s?|cm|centimet(?:er|re)s?|m|met(?:er|re)s?|in|inch(?:es)?|"|ft|feet|foot`;
/** A length as written: its number, then its unit if one was written. */
const LEN = String.raw`${NUM}(?:\s*(${UNITS})(?![a-z]))?`;
const GROW = /\b(longer|wider|bigger|larger|increase[sd]?|grow|extend|lengthen|widen|more|thicker|enlarge)\b/;
const SHRINK = /\b(shorter|narrower|smaller|decrease[sd]?|reduce[sd]?|shrink|trim|shorten|less|thinner)\b/;
/** The size names that are a direction too ("panel longer" is the panel's length): a size named outright wins over them. */
const DIRECTION_NAME = /\b(longer|shorter|wider|narrower)$/;
const COUNT_WORDS: Record<string, number> = { a: 1, an: 1, one: 1, another: 1, single: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
const COUNT = String.raw`(\d+|a|an|one|another|single|two|three|four|five|six|seven|eight|nine|ten)`;
/** What the template cannot hold, with the words to say so (the API's `cannot_state`, said to the engineer). */
const NOT_IN_TEMPLATE: [RegExp, string][] = [
  [/\bscarf(?:ed)?\b|\btaper(?:ed)?\b|\bsmooth(?:ly)? (?:slope|ramp)\b/, "A scarf isn't in the repair template yet. Every repair here is stepped: a taper with no ledges can't be drawn. The nearest is more steps, each shorter: say “add two steps”. What a flush scarf carries, and how long it has to be, is worked on the Scarf repair page."],
  [/\bdifferent (?:step )?lengths?\b|\b(?:one|each) step (?:longer|shorter) than\b|\bstep \d+ (?:longer|shorter)\b|\bvary(?:ing)? (?:the )?steps?\b/, "Here every step takes the one length. A drag or a typed size sets them all. Steps of different lengths are stated in the repair file, as a list of step lengths, one for each ledge from the widest step inward."],
  [/\b(?:oval|elliptic(?:al)?|square|rectangular|not round)\b/, "Only round outlines, or a strip across the panel, for now. A flush repair is round or a strip cut straight across the panel; a patch on top is round or a strip across the panel."],
  [/\bcurved?\b|\bcurvature\b|\bcylinder\b/, "A curved laminate isn't in the template yet. The laminate is flat here."],
  [/\bbacking\b|\bdoubler\b|\bboth (?:faces|sides)\b|\bunderneath\b/, "A backing isn't in the template yet. The repair is made from the top face, with no backing or second patch."],
  [/\boff[- ]?cent(?:re|er)\b|\bmove the (?:repair|patch|hole|damage)\b|\bnear the edge\b|\bat the edge\b/, "The repair stays at the panel's middle for now. Moving it isn't in the template yet. To bring the edges closer to it, say “make the panel smaller”."],
];
const THICKNESS = /\b(thick(?:er|ness)?|thin(?:ner)?)\b/;
const REMOVE = /\b(remove|removing|delete|drop|get rid of|lose|without|no)\b|\btake\b.*\b(?:out|away|off)\b|\boff\b/;
const ADD = /\b(add|adding|put|place|insert|another|extra|new|one more|with)\b/;

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const capital = (s: string) => `${s[0].toUpperCase()}${s.slice(1)}`;
const countOfWord = (word: string): number => COUNT_WORDS[word] ?? Number(word);

/** The message as the patterns read it: the CAD page's mending (`plainCad`), and the repair's own typos and spellings. */
export function plainRepair(text: string): string {
  return plainCad(text).replace(/\b(repiar|reapir|repari|rapair)\b/g, "repair").replace(/\b(biger|bigge)\b/g, "bigger").replace(/\b(stpe|setp|sep)\b/g, "step")
    .replace(/\b(stpes|setps|seps)\b/g, "steps").replace(/\b(bond line|bond-line|bondlien|bonline)\b/g, "bondline").replace(/\b(pannel|panle)\b/g, "panel")
    .replace(/\b(overlpa|ovelap|overlay)\b/g, "overlap").replace(/\b(dameter|diamter|diametre)\b/g, "diameter");
}

/** The sizes a clause names, by the names the API gives each size and count (`names`), the longest first and each taken out once matched;
 * a size named outright ("the panel 400 mm long") wins over one named by a direction ("panel longer"). "Steps" named with a length is
 * the step length, not the count. */
export function repairSizesNamed(clause: string, shape: RepairShapeMap): string[] {
  let rest = ` ${clause} `;
  const found: string[] = [];
  const names = [...shape.sizes, ...shape.counts].flatMap((s) => s.names.map((name) => ({ key: s.key, name: name.toLowerCase() }))).sort((a, b) => b.name.length - a.name.length);
  for (const pass of [false, true]) {
    for (const { key, name } of names) {
      if (DIRECTION_NAME.test(name) !== pass) continue;
      const re = new RegExp(String.raw`\b${escape(name)}\b`, "g");
      if (!re.test(rest)) continue;
      if (!found.includes(key)) found.push(key);
      rest = rest.replace(re, " ");
    }
    if (found.length) break;
  }
  // "the steps 40 mm long", "each step 15 mm", "a longer step": a length or a direction with the steps is their length
  const stepLength = found.includes("steps") && (new RegExp(String.raw`\b${NUM}\s*(?:${UNITS})(?![a-z])`).test(clause) || /\b(?:long(?:er)?|short(?:er)?)\b/.test(clause));
  if (stepLength) return found.map((k) => (k === "steps" ? "step_length" : k)).filter((k, i, all) => all.indexOf(k) === i);
  if (!found.length && /\bsteps?\b/.test(clause) && /\b(?:long(?:er)?|short(?:er)?)\b/.test(clause)) return ["step_length"];
  // "the panel 400 mm long", "panel 2 in wider": the panel named with the way it is measured
  if (!found.length && /\bpanel\b/.test(clause)) {
    if (/\b(?:wide|wider|narrower|width)\b/.test(clause)) return ["panel_width"];
    if (/\b(?:long|longer|shorter|length)\b/.test(clause)) return ["panel_length"];
  }
  if (!found.length && /\bsteps?\b/.test(clause)) return ["steps"];
  return found;
}

type Read = { changes: RepairShapeChange[] } | { ask: string } | { refused: string } | { kind: RepairKind } | null;

function unitPart(word: string | undefined): { unit?: string } {
  if (!word) return {};
  return { unit: unitOf(word === "\"" ? "in" : word) };
}

/** The examples of a length in the repair's own unit. */
function examples(shape: RepairShapeMap | null): { panel: string; hole: string; amount: string; step: string; bondline: string } {
  return shape?.units.length === "in" ? { panel: "16 in", hole: "1.25 in", amount: "0.2 in", step: "0.5 in", bondline: "0.008 in" }
    : { panel: "400 mm", hole: "30 mm", amount: "5 mm", step: "15 mm", bondline: "0.2 mm" };
}

/** What the repair's CAD assistant offers as examples, in the repair's own unit. */
export function repairCadExamples(shape: RepairShapeMap | null): string[] {
  const e = examples(shape);
  return [`“hole ${e.hole}”`, "“make each step 20 % longer”", "“add two steps”", `“panel ${e.panel} long”`, `“${e.bondline} bondline”`,
    shape?.kind === "external" ? "“make the patch a strip across the panel”" : "“take the cover ply off”"];
}

function whichSize(shape: RepairShapeMap): string {
  const names = shape.sizes.map((s) => shortLabel(s.label).toLowerCase());
  return `Which size: the ${names.slice(0, -1).join(", the ")} or the ${names[names.length - 1]}?`;
}

function directionWord(key: string | null, grow: boolean, clause: string): string {
  const own = /\b(longer|shorter|wider|narrower|bigger|smaller|thicker|thinner)\b/.exec(clause)?.[1];
  if (own && ["longer", "wider", "bigger", "thicker"].includes(own) === grow) return own;
  if (key === "damage") return grow ? "bigger" : "smaller";
  if (key === "bondline") return grow ? "thicker" : "thinner";
  if (key === "panel_width") return grow ? "wider" : "narrower";
  return grow ? "longer" : "shorter";
}

/** The kind of repair asked for: flush in a stepped cut, or a patch bonded on top over a hole. */
function readKind(clause: string, shape: RepairShapeMap): Read {
  if (!/\b(make|change|switch|turn|instead|rather|convert|use|go)\b/.test(clause)) return null;
  const flush = /\bflush\b|\bstepped cut\b|\bin a cut\b/.test(clause);
  const top = /\b(?:on top|external|bonded on (?:the )?(?:top|surface)|over the hole|surface patch|doubler patch)\b/.test(clause);
  if (flush === top) return null;
  const kind: RepairKind = flush ? "flush" : "external";
  if (kind === shape.kind) return { refused: `It is already ${kind === "flush" ? "flush, in a stepped cut" : "a patch bonded on top"}.` };
  return { kind };
}

/** The cover plies of a flush repair: off, or on with their angles and how far they reach past the widest cut; none is chosen for the
 * engineer (ADR-0003). */
function readCover(clause: string, shape: RepairShapeMap): Read {
  if (!/\bcover\b/.test(clause)) return null;
  const cover = featureOf(shape, "cover");
  if (!cover) return { refused: "A patch bonded on top has no cover plies: it is a patch of its own. Its overlap past the hole is a size here." };
  if (/\boverlap\b/.test(clause) && cover.on) return null; // the cover's overlap: a size
  if (REMOVE.test(clause)) return cover.on ? { changes: [{ action: "feature", feature: "cover", on: false }] } : { refused: "The repair has no cover plies to take off." };
  if (!ADD.test(clause) && !/\bon\b/.test(clause)) return null;
  if (cover.on) return { refused: "The repair has cover plies already. Change how far they reach, “cover overlap 15 mm”; their angles are set in FEA." };
  const angles = /(-?\d+(?:\.\d+)?)\s*(?:°|deg(?:rees?)?)/g;
  const found = [...clause.matchAll(angles)].map((m) => Number(m[1]));
  const past = new RegExp(String.raw`${LEN}\s*(?:past|beyond|overlap|over the cut)`).exec(clause) ?? new RegExp(String.raw`\boverlap(?: of)?\s*${LEN}`).exec(clause);
  const e = examples(shape);
  if (!found.length || !past) return { ask: `Which angles, and how far past the widest cut? For example: “add a 45° cover ply ${e.step} past the cut”.` };
  if (found.some((a) => a < -90 || a > 90)) return { refused: "A ply angle is from −90° to 90°." };
  return { changes: [{ action: "feature", feature: "cover", on: true, angles: found, sizes: { cover_overlap: Number(past[1]) }, ...unitPart(past[2]) }] };
}

/** The outline of a repair: round, or a strip across the panel's width (a flush strip is cut straight across it, ADR-0131 amendment 4). */
function readOutline(clause: string, shape: RepairShapeMap): Read {
  const strip = /\bstrip\b|\bband\b|\bacross the (?:whole )?(?:panel|width)\b/.test(clause);
  const round = /\bround\b|\bcircular\b|\bdisc\b/.test(clause);
  if (!strip && !round) return null;
  const feature = featureOf(shape, "strip");
  if (!feature) return { refused: "This repair's outline can't be changed here." };
  const what = shape.kind === "external" ? "The patch" : "The repair";
  if (strip && !round) return feature.on ? { refused: `${what} is a strip across the panel already.` } : { changes: [{ action: "feature", feature: "strip", on: true }] };
  if (round && !strip) return feature.on ? { changes: [{ action: "feature", feature: "strip", on: false }] } : { refused: `${what} is round already.` };
  return null;
}

/** The steps: some added or taken away, a number of them, or the plies in each regrouped; a new step of a patch whose plies are listed
 * needs its angles. */
function readSteps(clause: string, shape: RepairShapeMap): Read {
  // a new step's plies: angles written with degrees, or listed after "plies" ("with plies 0, 45") or before it ("0, 45 plies")
  const list = String.raw`(-?\d+(?:\.\d+)?(?:\s*(?:,|and)\s*-?\d+(?:\.\d+)?)*)`;
  const listed = new RegExp(String.raw`\b(?:plies|ply|angles?)\s*(?:of|at|:)?\s*${list}(?!\s*(?:mm|cm|in|"|steps?|pl(?:y|ies))\b)(?!\.\d)`).exec(clause)
    ?? new RegExp(String.raw`(?:with|of)\s+${list}\s*°?\s*plies\b`).exec(clause);
  const degrees = [...clause.matchAll(/(-?\d+(?:\.\d+)?)\s*(?:°|deg(?:rees?)?)/g)].map((m) => Number(m[1]));
  const angles = degrees.length ? degrees : listed ? listed[1].split(/\s*(?:,|and)\s*/).map(Number) : [];
  const withAngles = angles.length ? { angles } : {};
  const per = new RegExp(String.raw`\b${COUNT}\s+pl(?:y|ies)\s+(?:in each|per|in a|a|each)\s+step\b`).exec(clause)
    ?? new RegExp(String.raw`\bpl(?:y|ies)\s+(?:in each|per|in a)\s+step\b\s*(?:to|=|:|of)?\s*${COUNT}\b`).exec(clause);
  if (per) {
    const n = countOfWord(per[1]);
    const now = countValue(countOf(shape, "plies_per_step"));
    return n === now ? { refused: `There ${n === 1 ? "is" : "are"} ${n} ${n === 1 ? "ply" : "plies"} in each step already.` } : { changes: [{ action: "regroup", count: n }] };
  }
  if (!/\bsteps?\b/.test(clause)) return null;
  const now = countValue(countOf(shape, "steps"));
  const add = new RegExp(String.raw`\b(?:add|adding|another|extra|insert)\s+(?:${COUNT}\s+)?(?:more\s+)?(?:new\s+)?steps?\b`).exec(clause) ?? new RegExp(String.raw`\b${COUNT}\s+more\s+steps?\b`).exec(clause)
    ?? /\b(one more|another|an extra)\s+step\b/.exec(clause);
  if (add) return { changes: [{ action: "add_steps", count: add[1] ? countOfWord(add[1].replace(/^(?:one more|an extra)$/, "one")) : 1, ...withAngles }] };
  const take = new RegExp(String.raw`\b(?:remove|take away|take off|drop|delete|lose)\s+(?:${COUNT}\s+)?steps?\b`).exec(clause) ?? new RegExp(String.raw`\b${COUNT}\s+(?:fewer|less)\s+steps?\b`).exec(clause)
    ?? /\bone (?:fewer|less) step\b/.exec(clause);
  if (take) return { changes: [{ action: "remove_steps", count: take[1] ? countOfWord(take[1]) : 1 }] };
  const set = new RegExp(String.raw`\b(\d+|two|three|four|five|six|seven|eight|nine|ten)\s+steps\b(?!\s*(?:longer|shorter))`).exec(clause)
    ?? new RegExp(String.raw`\b(?:number of steps|steps)\s*(?:to|=|:|of)\s*(\d+)\b(?!\s*(?:${UNITS})\b)`).exec(clause);
  if (set) {
    const n = countOfWord(set[1]);
    return n === now ? { refused: `The repair has ${n} steps already.` } : { changes: [{ action: "set_steps", count: n, ...withAngles }] };
  }
  if (/\b(?:more|fewer|less)\s+steps\b/.test(clause)) return { ask: `How many? For example: “add two steps”, or “${(now ?? 4) + 2} steps”.` };
  return null;
}

const PANEL_SIZE = /\b(?:bigger|larger|smaller|enlarge[sd]?|grow|shrink)\b/;
/** "make the panel bigger", "the panel 20 % larger", "the panel 50 mm smaller": a panel said bigger or smaller, with neither its length nor
 * its width named, is both, changed alike (ADR-0157 amendment 1); asked how much where the clause gives no amount. Null for any other. */
function panelAlike(clause: string, shape: RepairShapeMap, named: string[]): Read {
  const sizes = ["panel_length", "panel_width"];
  if (named.length || !/\bpanel\b/.test(clause) || !PANEL_SIZE.test(clause) || !sizes.every((k) => sizeOf(shape, k))) return null;
  const grow = GROW.test(clause), shrink = SHRINK.test(clause);
  if (grow === shrink) return null;
  const sign: 1 | -1 = shrink ? -1 : 1;
  const word = shrink ? "smaller" : "bigger";
  const percent = /(\d+(?:\.\d+)?)\s*%/.exec(clause);
  if (percent) {
    const factor = percentFactor(percent[1], sign);
    return factor === null ? { refused: "That leaves no panel." } : { changes: sizes.map((size) => ({ action: "scale", size, factor: Number(factor) })) };
  }
  const amount = new RegExp(String.raw`${LEN}\s*(?:bigger|larger|smaller)\b`).exec(clause) ?? new RegExp(String.raw`\bby\s+${LEN}`).exec(clause);
  if (amount) return { changes: sizes.map((size) => ({ action: "add", size, value: Number(amount[1]) * sign, ...unitPart(amount[2]) })) };
  if (/\d/.test(clause)) return null;
  const e = examples(shape);
  return { ask: `How much ${word}, in its length and its width alike? For example: “the panel 10 % ${word}” or “the panel ${e.amount} ${word}”.` };
}

/** A size changed by one clause: by a percent or a factor, by an amount, or to a value. */
function readSize(clause: string, shape: RepairShapeMap): Read {
  const e = examples(shape);
  const named = repairSizesNamed(clause, shape).filter((k) => sizeOf(shape, k));
  const key = named[0] ?? null;
  const grow = GROW.test(clause), shrink = SHRINK.test(clause);
  const directed = grow !== shrink;
  const sign: 1 | -1 = shrink && !grow ? -1 : 1;
  const label = (k: string) => shortLabel(sizeOf(shape, k)?.label ?? k).toLowerCase();
  const one = (change: RepairShapeChange): Read => ({ changes: [change] });

  // "panel 400 x 250 mm": the panel's length and width at once, the unit written once for both
  const both = new RegExp(String.raw`\bpanel\b.*?${NUM}\s*(${UNITS})?\s*(?:x|by)\s*${NUM}\s*(${UNITS})?(?![a-z])`).exec(clause);
  if (both) {
    const unit = unitPart(both[2] ?? both[4]);
    return { changes: [{ action: "set", size: "panel_length", value: Number(both[1]), ...unit }, { action: "set", size: "panel_width", value: Number(both[3]), ...unit }] };
  }
  const alike = panelAlike(clause, shape, named);
  if (alike) return alike;
  // "each step 20 % longer", "the panel 10 % wider"
  const percent = /(\d+(?:\.\d+)?)\s*%/.exec(clause);
  if (percent) {
    if (!key) return directed ? { ask: whichSize(shape) } : null;
    if (!directed) return { ask: `${percent[1]} % more or less? For example: “${percent[1]} % ${directionWord(key, true, clause)}” or “${percent[1]} % ${directionWord(key, false, clause)}”.` };
    const factor = percentFactor(percent[1], sign);
    return factor === null ? { refused: `That leaves no ${label(key)}.` } : one({ action: "scale", size: key, factor: Number(factor) });
  }
  // "twice the step length", "double the bondline", "steps x1.5"
  const times = /\b(twice|double|halve|triple|three times)\b/.exec(clause) ?? /\bhalf\b\s+(?:as|the)\b/.exec(clause)
    ?? /\b(?:scale|multiply)\b.*?\bby\s+(\d+(?:\.\d+)?)\b/.exec(clause) ?? /\bby a factor (?:of\s+)?(\d+(?:\.\d+)?)\b/.exec(clause)
    ?? /(\d+(?:\.\d+)?)\s*(?:x|times)\s+(?:as\b|longer|wider|bigger|larger|thicker)/.exec(clause) ?? /(?:^|\s)[x*]\s*(\d+(?:\.\d+)?)\b/.exec(clause);
  if (times) {
    if (!key) return { ask: whichSize(shape) };
    const word = times[1];
    const factor = word === "twice" || word === "double" ? 2 : word === undefined || word === "halve" ? 0.5 : word === "triple" || word === "three times" ? 3 : Number(word);
    if (!(factor > 0)) return { refused: `That leaves no ${label(key)}.` };
    if (factor === 1) return { refused: `That leaves the ${label(key)} as it is.` };
    return one({ action: "scale", size: key, factor });
  }
  // "5 mm bigger", "add 50 mm to the panel's width", "shorten the steps by 2 mm"
  const amount = new RegExp(String.raw`${LEN}\s*(?:longer|wider|shorter|narrower|bigger|larger|smaller|more|less|thicker|thinner)\b`).exec(clause)
    ?? new RegExp(String.raw`\b(?:add|adding|take|remove|cut|trim)\s+${LEN}\s+(?:to|from|off|onto)\b`).exec(clause)
    ?? new RegExp(String.raw`\bby\s+${LEN}`).exec(clause);
  const taking = /\b(take|remove|cut|trim)\b/.test(clause);
  if (amount && (directed || /\b(add|adding)\b/.test(clause) || taking)) {
    if (!key) return { ask: whichSize(shape) };
    const value = Number(amount[1]) * (taking || sign === -1 ? -1 : 1);
    return one({ action: "add", size: key, value, ...unitPart(amount[2]) });
  }
  // "hole 30 mm", "make the panel 400 mm long", "a 0.2 mm bondline", "steps of 15 mm"
  if (key) {
    const size = sizeOf(shape, key);
    const names = [...(size?.names ?? []), ...(key === "step_length" ? ["steps", "step"] : [])].filter((n) => !DIRECTION_NAME.test(n)).sort((a, b) => b.length - a.length).map((n) => escape(n.toLowerCase()));
    const after = names.length ? new RegExp(String.raw`\b(?:${names.join("|")})\b(?:'s)?(?:\s+(?:length|size|diameter|width|thickness))?\s*(?:to|=|:|of|at|is|be|should be|as)?\s*${LEN}`).exec(clause) : null;
    const before = names.length ? new RegExp(String.raw`${LEN}\s+(?:${names.join("|")})\b`).exec(clause) : null;
    const long = new RegExp(String.raw`${LEN}\s*(?:long|wide|across|in diameter|thick)\b`).exec(clause);
    const found = after ?? before ?? long;
    if (found) {
      if (Number(found[1]) <= 0) return { refused: `The ${label(key)} must be above 0.` };
      return one({ action: "set", size: key, value: Number(found[1]), ...unitPart(found[2]) });
    }
    if (directed && !/\d/.test(clause)) {
      const word = directionWord(key, grow, clause);
      return { ask: `How much ${word}? For example: “10 % ${word}” or “${key === "bondline" ? "0.05 mm" : e.amount} ${word}”.` };
    }
    return null;
  }
  if (directed && /\b(?:repair|patch|it)\b/.test(clause) && !/\d/.test(clause)) {
    return { ask: `Which size? The repair across follows from the hole, the steps and the overlap: say “hole ${e.hole}”, “each step 20 % longer” or “add a step”.` };
  }
  return null;
}

/** One clause read: what the template cannot hold, the thickness, the kind, the cover plies, the outline, the steps, then a size. */
function readClause(clause: string, shape: RepairShapeMap): Read {
  for (const [pattern, words] of NOT_IN_TEMPLATE) if (pattern.test(clause)) return { refused: words };
  if (THICKNESS.test(clause) && !/\b(bondline|adhesive|glue)\b/.test(clause)) return { refused: "The laminate's and the patch's thicknesses aren't sizes here. They come from the plies, which you set in FEA." };
  return readKind(clause, shape) ?? readCover(clause, shape) ?? readOutline(clause, shape) ?? readSteps(clause, shape) ?? readSize(clause, shape);
}

const APPLY = /^\s*(?:apply|apply (?:it|that|this|them|the change|the changes)|yes|yep|yeah|ok|okay|sure|do it|go ahead|looks good|confirm|accept)(?:[,.!]?\s*(?:please|thanks|apply it))?\s*[.!]*\s*$/i;
const IGNORE = /^\s*(?:ignore|ignore (?:it|that|this)|discard|discard (?:it|that|this|the change|the changes)|cancel|no|nope|never ?mind|scrap (?:it|that)|forget (?:it|that)|don'?t)\s*[.!]*\s*$/i;
const QUESTION = /^\s*(?:what|what's|whats|how|which|where|where's|wheres|tell me|show me|list|give me)\b|\?\s*$/;
const CAN = /^\s*(?:can|could|may) (?:i|we|you)\b/;
const CHECK_START = /^\s*(?:is|are|can|could|does|will)\b/;
const CHECK_QUESTION = /\b(?:is|are|can|does|will)\b.*\b(?:ok|okay|fine|valid|right|good|made|built|work|possible|buildable|makeable)\b|\banything wrong\b|\bproblems?\b|^\s*can (?:i|we) (?:make|build) (?:it|this|this repair|the repair)\s*\??$/;
const RESULTS = /\b(shear|peel|stress(?:es)?|strain|strength|elastic limit|margin|fails?|failure|load (?:it|the repair) (?:carries|takes|holds)|how strong|safe)\b/;
const SIZE_QUESTION = /\b(sizes?|dimensions?|measurements?|how (?:long|wide|big|large|far|deep|thick|many)|across|diameter|hole|damage|cut|panel|bondline|overlap|steps?|plies)\b/;
const FEA = /\b(analy[sz]e|analysis|run|solve|fea|finite elements?|mesh|loads?|materials?|adhesive(?:'s)? (?:modulus|strength|properties))\b/;

/** Who answers a message in the repair's CAD assistant, and with what. `shape` is the repair as last read (null before it is read);
 * `pending` whether a change is shown over the repair. */
export function routeRepairCadAsk(message: string, shape: RepairShapeMap | null, opts: { pending: boolean }): RepairCadAsk {
  const hidden = privateAsked(message);
  if (hidden) return { route: "repair-cad-private", topic: hidden };
  if (opts.pending && APPLY.test(message)) return { route: "repair-cad-apply" };
  if (opts.pending && IGNORE.test(message)) return { route: "repair-cad-ignore" };
  const text = plainRepair(message);
  const intent = readIntent(message);
  if (intent?.start && intent.target === "laminate") return { route: "repair-cad-section", target: "laminate" };
  if (intent?.start && intent.target === "coupon") return { route: "repair-cad-section", target: "cad" };
  if (intent?.start && intent.target === "wing") return { route: "repair-cad-section", target: "wing" };
  const question = QUESTION.test(text) && !CAN.test(text);
  if (question && RESULTS.test(text) && !/\bbondline (?:thickness|thick)\b/.test(text)) return { route: "repair-cad-results" };
  if (FEA.test(text) && !question && !CAN.test(text)) {
    // FEA gets the repair as applied, and only a repair the check does not refuse: the same words as the Send to FEA button's
    const held = repairSendHeld(shape, opts.pending ? 1 : 0);
    if (held) return opts.pending ? { route: "repair-cad-ask", question: held } : { route: "repair-cad-refused", reason: held };
    return { route: "repair-cad-section", target: "fea" };
  }
  if (!shape) return { route: "repair-cad-unread", part: null };
  if (CHECK_START.test(text) || CAN.test(text)) { // "can the steps have different lengths?": no, in the template's words
    const missing = NOT_IN_TEMPLATE.find(([pattern]) => pattern.test(text));
    if (missing) return { route: "repair-cad-refused", reason: `No: ${missing[1][0].toLowerCase()}${missing[1].slice(1)}` };
  }
  if ((question || CHECK_START.test(text)) && CHECK_QUESTION.test(text)) return { route: "repair-cad-check" };
  if (question && /\bsteps?\b/.test(text) && !/\bhow (?:long|wide|big)\b|\bstep length\b|\bhow many\b|\bnumber of steps\b|\bpl(?:y|ies) (?:in each|per|in a) step\b/.test(text)) {
    const step = stepNamed(text, shape.steps.length);
    return step === null ? { route: "repair-cad-steps" } : { route: "repair-cad-steps", step, ...(/\bcut/.test(text) ? { cuts: true } : {}) };
  }
  if (question && SIZE_QUESTION.test(text)) return { route: "repair-cad-sizes", keys: sizesAsked(text, shape) };
  // every clause read, or none: a change is never made in part
  // a list of ply angles ("0, 45", "0° and 45°") stays in its clause
  const clauses = text.replace(/\?\s*$/, "").split(/\s*(?:,(?!\s*-?\d+(?:\.\d+)?\s*(?:°|deg|,|$|and\b|plies\b))|;|\band then\b|\bthen\b|\balso\b|\band\b(?!\s*-?\d+(?:\.\d+)?\s*(?:°|deg|$|plies\b))|\bplus\b)\s*/)
    .filter((c) => /\w/.test(c));
  const changes: RepairShapeChange[] = [];
  for (const clause of clauses) {
    const read = readClause(clause, shape);
    if (read && "kind" in read) return changes.length ? { route: "repair-cad-ask", question: "Change the kind first, on its own: the other changes then apply to the new kind." } : { route: "repair-cad-kind", kind: read.kind };
    if (read && "changes" in read) { changes.push(...read.changes); continue; }
    if (read && "refused" in read) {
      const no = CAN.test(text) ? `No: ${read.refused[0].toLowerCase()}${read.refused.slice(1)}` : read.refused;
      return { route: "repair-cad-refused", reason: no };
    }
    if (read && "ask" in read) return { route: "repair-cad-ask", question: read.ask };
    return { route: "repair-cad-unread", part: changes.length || clauses.length > 1 ? clause : null };
  }
  return changes.length ? { route: "repair-cad-change", changes } : { route: "repair-cad-unread", part: null };
}

/** The sizes a question asks for: those it names, or what the engine works out ("how deep is the cut", "how wide is the whole repair"),
 * or every size. */
function sizesAsked(text: string, shape: RepairShapeMap): string[] {
  if (/\bsizes?\b|\bdimensions?\b|\bmeasurements?\b/.test(text)) return [];
  if (/\bhow deep\b|\bdepth\b/.test(text)) return ["depth", "plies_removed"].filter((k) => workedOf(shape, k));
  if (/\bhow thick\b|\bthickness\b/.test(text) && !/\b(bondline|adhesive|glue)\b/.test(text)) return ["thickness", ...(workedOf(shape, "patch_thickness") ? ["patch_thickness"] : [])];
  if (/\bhow many steps\b|\bnumber of steps\b/.test(text)) return ["steps"];
  if (/\bpl(?:y|ies) (?:in each|per|in a) step\b/.test(text)) return ["plies_per_step"];
  if (/\bpl(?:y|ies)\b|\blayup\b|\bangles?\b/.test(text)) return ["plies"];
  if (/\breach(?:es)?\b|\bpast\b|\boverlap\b/.test(text)) return [sizeOf(shape, "cover_overlap") ? "cover_overlap" : "patch_overlap"].filter((k) => sizeOf(shape, k));
  if (/\b(?:whole|entire|total|overall)\b|\bhow (?:wide|big|large) is the (?:repair|patch)\b|\b(?:repair|patch) across\b/.test(text) && !/\b(?:hole|damage|cut|panel)\b/.test(text)) {
    return [workedOf(shape, "repair_diameter") ? "repair_diameter" : "patch_diameter"];
  }
  const named = repairSizesNamed(text, shape).filter((k) => sizeOf(shape, k) || countOf(shape, k));
  if (named.length) return named;
  if (/\bpanel\b/.test(text)) return ["panel_length", "panel_width"];
  if (/\bhow (?:big|wide|large)\b/.test(text)) return [workedOf(shape, "repair_diameter") ? "repair_diameter" : "patch_diameter"];
  return [];
}

// -------------------------------------------------------------------------------------------------------- what it says

export type RepairCadSaid = { kind: string; heading: string; lines: string[]; data: Record<string, unknown> };
const said = (kind: string, heading: string, lines: string[] = [], data: Record<string, unknown> = {}): RepairCadSaid => ({ kind, heading, lines, data });

/** A question back or a refusal as an answer: its first sentence the heading, the rest under it. */
function headed(kind: string, text: string): RepairCadSaid {
  const cut = /^([^]+?[.?])\s+(\S[^]*)$/.exec(text) ?? (text.length > 60 ? /^([^]+?:)\s+(\S[^]*)$/.exec(text) : null);
  if (!cut) return said(kind, text.replace(/\.$/, ""));
  return said(kind, cut[1].replace(/[.:]$/, ""), [capital(cut[2])]);
}

/** One size, count or worked-out size in words ("Deepest cut, diameter: 25 mm"), with what it means when it is worked out. */
function oneWords(shape: RepairShapeMap, key: string): string | null {
  const unit = shape.units.length;
  const size = sizeOf(shape, key);
  if (size) return `${shortLabel(size.label)}: ${size.value === null ? "not set" : lengthText(size.value, unit)}`;
  const count = countOf(shape, key);
  if (count) {
    const value = countValue(count);
    return `${shortLabel(count.label)}: ${value ?? "not set"}${count.value === null && count.chosen ? " (unless said)" : ""}`;
  }
  const worked = workedOf(shape, key);
  if (worked) return `${shortLabel(worked.label)}: ${typeof worked.value === "boolean" ? (worked.value ? "yes" : "no") : worked.value === null ? "–" : `${shown(worked.value, 4)}${worked.unit ? ` ${worked.unit}` : ""}`}`;
  return null;
}

const ORDINALS: Record<string, number> = { first: 1, second: 2, third: 3, fourth: 4, fifth: 5, sixth: 6, seventh: 7, eighth: 8, ninth: 9, tenth: 10 };

/** The one step a question names, numbered from the widest as the tree lists them: "step 2", "the second step", "the last step"
 * (the deepest, or the smallest on top); null when it names none. A number past the last step is kept, and answered as no such step. */
export function stepNamed(text: string, count: number): number | null {
  const numbered = /\bstep (?:no\.? ?|number |#)?(\d+)\b/.exec(text);
  if (numbered) return Number(numbered[1]);
  const ordinal = /\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|last|widest|outermost|deepest|innermost|smallest) step\b/.exec(text);
  if (!ordinal) return null;
  if (ordinal[1] in ORDINALS) return ORDINALS[ordinal[1]];
  return ["widest", "outermost"].includes(ordinal[1]) ? 1 : Math.max(1, count);
}

/** The repair's steps in words, from the widest: how far each reaches, the patch's plies in it and the laminate's plies it cuts. */
function stepLines(shape: RepairShapeMap): { heading: string; lines: string[] } {
  const unit = shape.units.length;
  const n = shape.steps.length;
  const length = sizeOf(shape, "step_length")?.value;
  const heading = `${n} step${n === 1 ? "" : "s"}${length !== null && length !== undefined ? ` of ${lengthText(length, unit)}` : ""}, from the widest`;
  const lines = shape.steps.map((s) => `Step ${s.step}: ${lengthText(s.radius, unit)} from the middle, patch ${s.patchPlies.length === 1 ? "ply" : "plies"} ${anglesText(s.patchPlies)}`
    + (s.cuts.length ? `; cuts laminate ${s.cuts.length === 1 ? "ply" : "plies"} ${s.cuts.join(", ")}` : ""));
  return { heading, lines: [...lines, "Every step has the one step length. Change it, “each step 20 % longer”, or the count, “add a step”."] };
}

/** The assistant's answer for a reading that needs no request: the sizes, the steps, the check, a question back, a refusal, what it reads.
 * A change (`repair-cad-change`) is answered by the page once the API has previewed it; apply, ignore, kind and section are the page's
 * actions, and this says what they do. */
export function repairCadAnswer(ask: RepairCadAsk, shape: RepairShapeMap | null): RepairCadSaid {
  switch (ask.route) {
    case "repair-cad-private": return said("about", PRIVATE_TITLES[ask.topic], ask.topic === "others" ? OTHERS_LINES
      : ["Ask about the repair instead, for example “how deep is the cut?”, or change it: “add two steps”."], { topic: ask.topic });
    case "repair-cad-apply": return said("action", "Applying the change", [], { action: "apply" });
    case "repair-cad-ignore": return said("action", "Put away", ["Nothing changed."], { action: "ignore" });
    case "repair-cad-section": return said("redirect", ask.target === "laminate" ? "Opens Laminate" : ask.target === "cad" ? "Opens CAD for a coupon or a plate"
      : ask.target === "wing" ? "Opens the wing in CAD" : "Opens the repair in FEA",
    ask.target === "fea" ? ["The plies, the adhesive, the load and the solved slice are set in FEA, on this same repair."] : [], { target: ask.target });
    case "repair-cad-results": return said("redirect", "The bondline's stresses are worked in FEA",
      ["On this same repair, by hand on every change and as a solved slice when you ask. Say “open it in FEA”, or use Send to FEA."], { target: "fea" });
    case "repair-cad-kind": return said("action", ask.kind === "external" ? "Now a patch bonded on top" : "Now flush, in a stepped cut",
      [ask.kind === "external" ? "The laminate, the hole, the steps, the adhesive, the panel and the load stay; the patch is as it was when last on top, or the on-top example's."
        : "The laminate, the damage, the steps, the adhesive, the panel and the load stay; the patch repeats the plies the steps remove, and cover plies it had come back."], { kind: ask.kind });
    case "repair-cad-sizes": {
      if (!shape) return said("ask", "The repair isn't read yet", ["Try again in a moment."]);
      if (ask.keys.join() === "plies") {
        const { laminate, patch, patchChosen, cover } = shape.plies;
        return said("values", "The plies, as FEA sets them", [`Laminate: ${anglesText(laminate)}, from the bottom face.`,
          `Patch: ${patch ? anglesText(patch) : patchChosen ? `${anglesText(patchChosen)}, the plies the steps remove` : "–"}.`, ...(cover ? [`Cover: ${anglesText(cover)}.`] : []),
          "Each step's plies are under “where are the steps?”."], { keys: ask.keys });
      }
      if (ask.keys.length === 1) {
        const one = oneWords(shape, ask.keys[0]);
        const worked = workedOf(shape, ask.keys[0]);
        if (one) return said("values", one, worked ? [worked.key === "thickness" || worked.key === "patch_thickness" ? "From the plies and their material, set in FEA." : "Worked out from the sizes and the plies."] : [], { keys: ask.keys });
      }
      if (ask.keys.length > 1) {
        const lines = ask.keys.map((k) => oneWords(shape, k)).filter((l): l is string => l !== null);
        if (lines.length) return said("values", lines[0], lines.slice(1).map((l) => `${l}.`), { keys: ask.keys });
      }
      const lines = [...shape.sizes.map((s) => oneWords(shape, s.key)), ...shape.counts.map((c) => oneWords(shape, c.key))].filter((l): l is string => l !== null);
      return said("values", "The repair's sizes", [...lines, "Thicknesses come from the plies, set in FEA."], { keys: ask.keys });
    }
    case "repair-cad-steps": {
      if (!shape) return said("ask", "The repair isn't read yet", ["Try again in a moment."]);
      if (ask.step !== undefined) {
        const one = shape.steps.find((s) => s.step === ask.step);
        const n = shape.steps.length;
        if (!one) return said("refused", `There is no step ${ask.step}`, [`The repair has ${n} step${n === 1 ? "" : "s"}, numbered from the widest. “where are the steps?” lists them.`]);
        const where = `${lengthText(one.radius, shape.units.length)} from the middle`;
        const plies = `patch ${one.patchPlies.length === 1 ? "ply" : "plies"} ${anglesText(one.patchPlies)}`;
        const cuts = one.cuts.length ? `cuts laminate ${one.cuts.length === 1 ? "ply" : "plies"} ${one.cuts.join(", ")}` : null;
        // what a step cuts is its answer when that is asked; otherwise where it reaches
        return ask.cuts && cuts ? said("values", `Step ${one.step} ${cuts}`, [`${capital(where)}, ${plies}.`], { step: one.step })
          : said("values", `Step ${one.step}: ${where}`, [`${capital(plies)}${cuts ? `; ${cuts}` : ""}.`], { step: one.step });
      }
      const { heading, lines } = stepLines(shape);
      return said("values", heading, lines);
    }
    case "repair-cad-check": {
      const judged = shape?.judged ?? null;
      const words = repairJudgedWords(judged);
      switch (judged?.state) {
        case "pass": return said("yes-no", "Yes, the repair can be made from these sizes", [], { state: "pass" });
        case "incomplete": return said("yes-no", "Yes, the shape is fine", [words.replace(/^The shape is fine\. ?/, "")].filter(Boolean), { state: "incomplete" });
        case "fail": return said("yes-no", "No, not yet", [words], { state: "fail" });
        default: return said("yes-no", "Not checked yet", [words], { state: judged?.state ?? null });
      }
    }
    case "repair-cad-change": return said("change", "Shown over the repair", [], { change: ask.changes });
    case "repair-cad-ask": return headed("ask", ask.question);
    case "repair-cad-refused": return headed("refused", ask.reason);
    case "repair-cad-unread": {
      const lines = ["I read changes to the repair's sizes and steps, like:", ...repairCadExamples(shape)];
      return said("unread", ask.part && ask.part.length <= 36 ? `I couldn't read “${ask.part}”` : "I couldn't read that as a change to the repair", lines);
    }
  }
}
