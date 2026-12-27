/** The CAD assistant's reading of a message (ADR-0149): short, clear sentences about the part's sizes and features are read here by fixed
 * patterns into the typed shape changes the API previews (ADR-0148), at once and with no model. A number is passed as the engineer wrote it,
 * with the unit they wrote: "20 % longer" is the factor 1.2 and "2 mm shorter" the amount -2 mm, and the API works out the new size in
 * decimals (ADR-0001). A feature the template does not have, or the thickness, which the plies give, is refused in plain words; a feature
 * turned on without the sizes it needs is asked about. Pure, so the question banks (`tests/assistant-questions/cad-page.json`) try the
 * very reading the page makes. */
import { OTHERS_LINES, PRIVATE_TITLES, privateAsked, type PrivateTopic } from "./chat-private";
import { readBolted, readIntent, readJoint, readPlies, readRepair, readScarf } from "./work-intent";
import { classWords, drawable, judgedWords, sendHeld, shownSize, type FeatureId, type ShapeChange, type ShapeMap } from "./cad-shape";
import { ENABLED } from "./enabled-tests";

/** Every way the CAD assistant answers a message, in the order `routeCadAsk` tries them. The question banks ask at least one question
 * that takes each (ADR-0121). */
export const CAD_ROUTES = ["cad-private", "cad-apply", "cad-ignore", "cad-template", "cad-sizes", "cad-check", "cad-change", "cad-ask", "cad-refused",
  "cad-section", "cad-unread"] as const;
export type CadRoute = (typeof CAD_ROUTES)[number];

export type CadAsk =
  | { route: "cad-private"; topic: PrivateTopic } // a key, the hidden prompt or another person's work: fixed words, never a model (ADR-0139)
  | { route: "cad-apply" } // "apply", "yes": the change shown over the part is applied
  | { route: "cad-ignore" } // "ignore", "no": the change shown is put away
  | { route: "cad-template"; template: "coupon" | "plate" } // a part not started yet, started from a template
  | { route: "cad-sizes"; keys: string[] } // the part's sizes, all or those named
  | { route: "cad-check" } // whether the part can be made from its sizes
  | { route: "cad-change"; changes: ShapeChange[] } // typed changes, previewed over the part
  | { route: "cad-ask"; question: string } // a change that needs a size the message did not give
  | { route: "cad-refused"; reason: string } // a change the template cannot make
  | { route: "cad-section"; target: "fea" | "laminate" | "wing" | "repair" | "joint" | "bolted" | "scarf" | "plies" } // another section or page, opened with the message
  | { route: "cad-unread"; part: string | null; blank?: boolean }; // nothing here reads it; `blank` when no part is started yet

// ------------------------------------------------------------------------------------------------------------- the words

const NUM = String.raw`(\d+(?:\.\d+)?|\.\d+)`;
const UNIT = String.raw`(mm|millimet(?:er|re)s?|cm|centimet(?:er|re)s?|m|met(?:er|re)s?|in|inch(?:es)?|"|ft|feet|foot)\b`;
const UNIT_OPT = String.raw`(?:\s*${UNIT})?`;
const GROW = /\b(longer|wider|bigger|larger|increase[sd]?|grow|extend|lengthen|widen|more)\b/;
const SHRINK = /\b(shorter|narrower|smaller|decrease[sd]?|reduce[sd]?|shrink|trim|cut|shorten|narrow|less)\b/;

/** A unit as the API takes it: the short name of the length unit written, or undefined when none was written (the model's own). */
export function unitOf(word: string | undefined): string | undefined {
  if (!word) return undefined;
  const w = word.toLowerCase();
  if (w === "\"" || w.startsWith("inch") || w === "in") return "in";
  if (w.startsWith("milli")) return "mm";
  if (w.startsWith("centi")) return "cm";
  if (w.startsWith("met")) return "m";
  if (w === "feet" || w === "foot") return "ft";
  return w;
}

/** The message as the patterns read it: lower case, the common typos mended, the quotes and dashes made plain. */
export function plainCad(text: string): string {
  return ` ${text.toLowerCase()} `
    .replace(/[’‘]/g, "'").replace(/[“”]/g, "\"").replace(/[–—]/g, "-").replace(/×/g, " x ")
    .replace(/\bteh\b/g, "the").replace(/\b(coupn|cuopon|coupom|copuon|cupon)(s?)\b/g, "coupon$2").replace(/\b(lenght|lengh|legnth|lentgh)\b/g, "length").replace(/\b(widht|witdh|wdith|widt)\b/g, "width")
    .replace(/\b(lenghten|lenghthen)\b/g, "lengthen").replace(/\b(dogbone|dog bone)\b/g, "dog-bone").replace(/\bdia\b\.?/g, "diameter")
    .replace(/(\d)\s*(?:per ?cent|percent)\b/g, "$1%").replace(/\s+/g, " ").trim();
}

/** The sizes a clause names, by the names the API gives each size (`names`), the longest name first so "tab length" is never "length";
 * a name matched is taken out, so "the tab length and the length" names both. A verb names its size too ("lengthen", "widen"), and the
 * tabs' own words name a tab size ("tabs 2 mm thick" is the tab thickness, "tabs 60 mm long" the tab length). */
export function sizesNamed(clause: string, shape: ShapeMap): string[] {
  let rest = ` ${clause} `;
  const found: string[] = [];
  const has = (key: string) => shape.sizes.some((s) => s.key === key);
  const take = (key: string, re: RegExp) => { if (has(key) && re.test(rest)) { if (!found.includes(key)) found.push(key); rest = rest.replace(re, " "); } };
  if (/\btabs?\b/.test(rest) && !/\btab (?:length|thickness|bevel|material)\b/.test(rest)) {
    take("tab_thickness", /\btabs?\b(.*\bthick(?:er|ness)?\b|.*\bthin(?:ner)?\b)|\b(?:thick(?:er)?|thin(?:ner)?)\b.*\btabs?\b/);
    take("tab_bevel", /\btabs?\b.*\b(?:bevel(?:led)?|angle)\b|\b(?:bevel|angle)\b.*\btabs?\b/);
    take("tab_length", /\btabs?\b.*\b(?:long(?:er)?|length|shorter)\b|\b(?:long(?:er)?|length|shorter)\b.*\btabs?\b/);
  }
  const names = shape.sizes.flatMap((s) => s.names.map((name) => ({ key: s.key, name: name.toLowerCase() })))
    .sort((a, b) => b.name.length - a.name.length);
  for (const { key, name } of names) take(key, new RegExp(String.raw`\b${name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\b`, "g"));
  take("length", /\b(?:lengthen|shorten)\b/g);
  take("width", /\b(?:widen|narrow)\b/g);
  return found;
}

function sizeNamed(clause: string, shape: ShapeMap): string | null {
  return sizesNamed(clause, shape)[0] ?? null;
}

/** "20" and a direction as the factor of "20 % longer": (100 + 20) / 100, worked as an exact decimal shift; null when it leaves nothing. */
export function percentFactor(percent: string, sign: 1 | -1): string | null {
  const [whole, frac = ""] = percent.split(".");
  const scale = frac.length;
  const p = BigInt(`${whole || "0"}${frac}`);
  const hundred = BigInt(`100${"0".repeat(scale)}`);
  const n = hundred + BigInt(sign) * p;
  if (n <= BigInt(0)) return null;
  const digits = n.toString().padStart(scale + 3, "0");
  const cut = digits.length - (scale + 2);
  const out = `${digits.slice(0, cut)}.${digits.slice(cut)}`.replace(/\.?0+$/, "");
  return out === "1" ? null : out;
}

const FEATURE_WORDS: [FeatureId, RegExp][] = [
  ["tabs", /\btabs\b|\btab\b(?!\s+(?:length|thickness|bevel|material))/],
  ["hole", /\bholes?\b|\bopen[- ]hole\b/],
  ["dog_bone", /\bdog-bones?\b|\bnarrow(?:ed)? (?:section|neck)\b/],
];
/** Features no template has yet, as the engineer may name them. */
const NOT_A_FEATURE = /\b(winglets?|ribs?|spars?|fillets?|chamfers?|slots?|notch(?:es)?|cut-?outs?|bosses|boss|flanges?|stiffeners?|ply drops?|cores?|second hole|two holes|more holes)\b/;
const ON = /\b(add|adding|put|place|give (?:it|the \w+)|with|use|bond|turn on|include|drill|cut|make)\b/;
/** A change said relative to the size there now, by an amount, a percent or a factor: never the size itself. */
const RELATIVE = /\b(?:bigger|larger|smaller|wider|narrower|longer|shorter|thicker|thinner|increase[sd]?|decrease[sd]?|reduce[sd]?|enlarge|grow|shrink|twice|half|double|halve|triple|times)\b|%|\bby\s+\d/;
const OFF = /\b(remove|removing|take (?:off|out|away)|delete|drop|no|without|turn off|get rid of|lose|plain)\b/;
const THICKNESS = /\b(thick(?:er|ness)?|thin(?:ner)?)\b/;

type Read = { changes: ShapeChange[] } | { ask: string } | { refused: string } | null;

function templateName(shape: ShapeMap): string {
  return shape.template === "plate" ? "flat plate" : "coupon";
}

function sizesList(shape: ShapeMap): string {
  const names = shape.sizes.filter((s) => !s.feature || shape.features.find((f) => f.id === s.feature)?.on).map((s) => s.label.replace(/\s*\(.*\)$/, "").toLowerCase());
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}` : names[0] ?? "sizes";
}

/** The sizes of a feature a clause gives, each from its own words ("a 6 mm hole", "tabs 1.5 mm thick with a 7° bevel"), and the length
 * unit they were written in. */
function featureSizes(id: FeatureId, clause: string, shape: ShapeMap): { sizes: Record<string, string>; unit?: string } {
  const sizes: Record<string, string> = {};
  let unit: string | undefined;
  const take = (key: string, value: string, u?: string) => { sizes[key] = value; if (u && key !== "tab_bevel") unit = unitOf(u); };
  if (id === "hole") {
    const m = clause.match(new RegExp(String.raw`${NUM}${UNIT_OPT}\s*(?:diameter\s+|wide\s+|round\s+)?(?:centred\s+|centered\s+|central\s+)?hole`))
      ?? clause.match(new RegExp(String.raw`hole\s*(?:of|with a diameter of|with diameter|diameter(?: of)?|that is|,)?\s*${NUM}${UNIT_OPT}`));
    if (m) take("hole_diameter", m[1], m[2]);
  } else if (id === "tabs" && shape.template === "plate") {
    const m = clause.match(new RegExp(String.raw`${NUM}${UNIT_OPT}\s*(?:long\s+)?tabs?`)) ?? clause.match(new RegExp(String.raw`tabs?\s*(?:of|at|,)?\s*${NUM}${UNIT_OPT}(?:\s*long)?`));
    if (m) take("tab_length", m[1], m[2]);
  } else if (id === "tabs") {
    const thick = clause.match(new RegExp(String.raw`${NUM}${UNIT_OPT}\s*(?:thick|thickness)`)) ?? clause.match(new RegExp(String.raw`thickness\s*(?:of|to)?\s*${NUM}${UNIT_OPT}`));
    if (thick) take("tab_thickness", thick[1], thick[2]);
    const bevel = clause.match(new RegExp(String.raw`${NUM}\s*(?:°|deg(?:ree)?s?\b|-degree\b)?\s*(?:bevel|taper)`)) ?? clause.match(/(?:bevel|taper)(?:led|ed)?\s*(?:of|at|to|angle(?: of)?)?\s*(\d+(?:\.\d+)?)/);
    if (bevel) take("tab_bevel", bevel[1]);
    if (/\b(square|90 ?°? ?(?:deg(?:ree)?s?)? ends?|no bevel|unbevel(?:l)?ed)\b/.test(clause) && !sizes.tab_bevel) take("tab_bevel", "90");
    const long = clause.match(new RegExp(String.raw`${NUM}${UNIT_OPT}\s*long`));
    if (long && shape.sizes.some((s) => s.key === "tab_length")) take("tab_length", long[1], long[2]);
  }
  return { sizes, unit };
}

/** A feature turned on or off by a clause, with the sizes it needs read from the clause. The sizes of a feature already there are set
 * ("make the tabs 2 mm thick"); a coupon with no bonded tabs has its grips' tab length, which a clause about its tabs' length sets. */
function readFeature(clause: string, shape: ShapeMap): Read {
  const named = FEATURE_WORDS.find(([, re]) => re.test(clause));
  if (!named) return null;
  const [id] = named;
  const off = OFF.test(clause) && !/\bno (?:longer|shorter|wider|narrower)\b/.test(clause);
  const on = !off && (ON.test(clause) || new RegExp(String.raw`${NUM}`).test(clause));
  if (!off && !on) return null;
  const feature = shape.features.find((f) => f.id === id);
  const given = featureSizes(id, clause, shape);
  const unitPart = given.unit ? { unit: given.unit } : {};
  if (!feature) {
    // a coupon's tab length is the length its grips hold: "tabs 60 mm long" sets it, and a relative change of it is a size change
    if (id === "tabs" && !off && sizesNamed(clause, shape).includes("tab_length")) return null;
    // and so does a length said of its tabs alone, "56 mm tabs" or "tabs of 56 mm", as the FEA chat reads it; a thickness or a bevel is
    // of bonded tabs, which this coupon has not (refused below). Before, "56 mm tabs" was refused as bonded tabs.
    const length = id === "tabs" && !off ? gripLength(clause, shape) : null;
    if (length) return { changes: [{ action: "set", size: "tab_length", value: length.value, ...(length.unit ? { unit: length.unit } : {}) }] };
    // an open-hole coupon is its own test (ADR-0089 amendment 9): chosen under Test in FEA, where its hole is then set here
    if (id === "hole") return { refused: shape.template === "plate" ? "A plate takes one hole, at its centre."
      : ENABLED.tests.includes("open-hole tension") && (!shape.test || shape.test === "unnotched tension") // a coupon started here is a tension coupon
        ? "This tension coupon has no hole. For one with a centre hole, choose Open-hole tension under Test in FEA, then give its hole here."
        : "A hole isn't offered on this coupon. A flat plate can have one at its centre." };
    if (id === "tabs") return { refused: `Bonded tabs aren't offered on this coupon. Its ends are held by the grips over the tab length, which you can change, for example: “56 ${shape.units.length} tabs”.` };
    return { refused: `A dog-bone outline isn't offered on this ${templateName(shape)}.` };
  }
  if (id === "hole" && !feature.on && !off && RELATIVE.test(clause)) { // "make the hole 2 mm bigger" with no hole: nothing to make bigger
    return { refused: `The ${templateName(shape)} has no hole yet. Add one first, for example: “add a 6 ${shape.units.length} hole”.` };
  }
  if (feature.fixed && off) return { refused: `${feature.fixed[0].toUpperCase()}${feature.fixed.slice(1)}.` };
  if (off) return feature.on ? { changes: [{ action: "feature", feature: id, on: false }] } : { refused: `The ${templateName(shape)} has no ${feature.title.toLowerCase()} to take off.` };
  if (feature.on) { // there already: its sizes given are set, and a relative change of one is a size change
    if (RELATIVE.test(clause)) return null; // "make the hole 2 mm bigger" adds 2 mm to it, read with the other sizes' changes
    const keys = Object.keys(given.sizes).filter((key) => feature.sizes.includes(key));
    if (!keys.length) return null;
    return { changes: keys.map((key) => ({ action: "set" as const, size: key, value: given.sizes[key], ...(key === "tab_bevel" ? {} : unitPart) })) };
  }
  const missing = feature.needs.filter((key) => given.sizes[key] === undefined);
  if (missing.length) return { ask: featureQuestion(id, shape) };
  const sizes = Object.fromEntries(feature.needs.map((key) => [key, given.sizes[key]]));
  return { changes: [{ action: "feature", feature: id, on: true, sizes, ...unitPart }] };
}

/** The length a clause gives a coupon's tabs with no other size of them ("56 mm tabs", "add 56 mm tabs", "tabs of 56 mm"), on a coupon whose
 * ends the grips hold over its tab length; null where the clause gives none, or a change by an amount, a thickness or a bevel. */
function gripLength(clause: string, shape: ShapeMap): { value: string; unit?: string } | null {
  if (!shape.sizes.some((s) => s.key === "tab_length") || RELATIVE.test(clause) || THICKNESS.test(clause) || /\b(?:bevel|taper|angle)/.test(clause)) return null;
  const m = clause.match(new RegExp(String.raw`${NUM}${UNIT_OPT}\s*tabs?\b`)) ?? clause.match(new RegExp(String.raw`\btabs?\s*(?:of|at|=|:|,)?\s*${NUM}${UNIT_OPT}`));
  return m ? { value: m[1], ...(m[2] ? { unit: unitOf(m[2]) } : {}) } : null;
}

/** What to ask for a feature turned on without the sizes it needs, with an example of the words that give them. */
function featureQuestion(id: FeatureId, shape: ShapeMap): string {
  const unit = shape.units.length;
  if (id === "hole") return `How big is the hole? For example: “add a 6 ${unit} hole”.`;
  if (id === "tabs" && shape.template === "plate") return `How long are the tabs? For example: “add 50 ${unit} tabs”.`;
  if (id === "tabs") return `How thick are the tabs, and at what bevel? For example: “add tabs 1.5 ${unit} thick with a 7° bevel”.`;
  return "Give the narrow section's width and length and the fillet radius in the Features tab, and I'll show it over the part.";
}

/** A size change read from one clause: by a percent, a factor, an amount or a value. */
function readSizeChange(clause: string, shape: ShapeMap): Read {
  const named = sizeNamed(clause, shape);
  if (THICKNESS.test(clause) && named !== "tab_thickness") return { refused: "The thickness isn't a size here: it comes from the plies, which you set in FEA." };
  // "400 x 300": which is the length is not said
  if (new RegExp(String.raw`${NUM}${UNIT_OPT}\s*(?:x|by)\s*${NUM}`).test(clause) && !/\b(?:scale|multiply)\b/.test(clause)) {
    return { ask: `Which is the length and which the width? For example: “length 400 ${shape.units.length}, width 300 ${shape.units.length}”.` };
  }
  const grow = GROW.test(clause), shrink = SHRINK.test(clause);
  const sign: 1 | -1 = shrink && !grow ? -1 : 1;
  const directed = grow !== shrink; // one direction said
  // "20 % longer", "increase the width by 10 %"
  const percent = clause.match(/(\d+(?:\.\d+)?)\s*%/);
  if (percent) {
    if (!directed) return null;
    if (!named) return { ask: whichSize(shape) };
    const factor = percentFactor(percent[1], sign);
    if (factor === null) return { refused: `That leaves no ${labelOf(named, shape)}.` };
    return { changes: [{ action: "scale", size: named, factor }] };
  }
  // "twice as long", "half as wide", "double the tab length", "scale the width by 0.8", "1.5 times longer"
  const times = clause.match(/\b(twice|half|double|halve|triple|three times)\b/) ?? clause.match(/(?:scale|multiply)\b.*?\bby\s+(\d+(?:\.\d+)?)\b/)
    ?? clause.match(/(\d+(?:\.\d+)?)\s*(?:x|times)\s+(?:as\b|longer|wider|bigger|larger)/);
  if (times) {
    if (!named) return { ask: whichSize(shape) };
    const word = times[1];
    const factor = word === "twice" || word === "double" ? "2" : word === "half" || word === "halve" ? "0.5" : word === "triple" || word === "three times" ? "3" : word;
    if (Number(factor) <= 0) return { refused: `That leaves no ${labelOf(named, shape)}.` };
    if (Number(factor) === 1) return { refused: `That leaves the ${labelOf(named, shape)} as it is.` };
    return { changes: [{ action: "scale", size: named, factor }] };
  }
  // "2 mm shorter", "add 10 mm to the length", "lengthen it by 5 mm", "take 3 mm off the width"
  const amount = clause.match(new RegExp(String.raw`${NUM}${UNIT_OPT}\s*(?:longer|wider|shorter|narrower|bigger|smaller|more|less)\b`))
    ?? clause.match(new RegExp(String.raw`\b(?:add|adding|take|remove|cut|trim)\s+${NUM}${UNIT_OPT}\s+(?:to|from|off|onto)\b`))
    ?? clause.match(new RegExp(String.raw`\bby\s+${NUM}${UNIT_OPT}`));
  if (amount && (directed || /\b(add|adding)\b/.test(clause) || /\b(take|remove|cut|trim)\b/.test(clause))) {
    if (!named) return { ask: whichSize(shape) };
    const minus = /\b(take|remove|cut|trim)\b/.test(clause) || (sign === -1);
    return { changes: [{ action: "add", size: named, value: `${minus ? "-" : ""}${amount[1]}`, ...(amount[2] ? { unit: unitOf(amount[2]) } : {}) }] };
  }
  // "300 mm long", "make it 30 wide", "length 300 mm", "set the width to 25", "tab length = 50 mm"
  const valueAfter = (key: string): RegExpMatchArray | null => {
    const size = shape.sizes.find((s) => s.key === key);
    const names = (size?.names ?? []).filter((n) => !/(er|ed)$/.test(n)).sort((a, b) => b.length - a.length).map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    if (!names.length) return null;
    return clause.match(new RegExp(String.raw`\b(?:${names.join("|")})\b\s*(?:to|=|:|of|at|is|be|should be|as)?\s*${NUM}${UNIT_OPT}`));
  };
  if (named) {
    const before = clause.match(new RegExp(String.raw`${NUM}${UNIT_OPT}\s*(long|wide|thick|in length|in width)\b`));
    const fits = (word: string) => (/long|length/.test(word) ? named === "length" || named === "tab_length" : word === "thick" ? named === "tab_thickness" : named === "width");
    if (before && fits(before[3])) {
      return { changes: [{ action: "set", size: named, value: before[1], ...(before[2] ? { unit: unitOf(before[2]) } : {}) }] };
    }
    const after = valueAfter(named);
    if (after) return { changes: [{ action: "set", size: named, value: after[1], ...(after[2] ? { unit: unitOf(after[2]) } : {}) }] };
    if (directed && !/\d/.test(clause)) return { ask: `How much ${grow ? (named === "width" ? "wider" : "longer") : (named === "width" ? "narrower" : "shorter")}? For example: “10 % ${grow ? "longer" : "shorter"}” or “5 ${shape.units.length} ${grow ? "longer" : "shorter"}”.` };
  }
  return null;
}

function labelOf(key: string, shape: ShapeMap): string {
  return (shape.sizes.find((s) => s.key === key)?.label ?? key).replace(/\s*\(.*\)$/, "").toLowerCase();
}

function whichSize(shape: ShapeMap): string {
  const names = sizesList(shape).split(/, | and /);
  return `Which size: ${names.length > 1 ? `the ${names.slice(0, -1).join(", the ")} or the ${names[names.length - 1]}` : `the ${names[0]}`}?`;
}

/** One clause read: a feature, then a size change. */
function readClause(clause: string, shape: ShapeMap): Read {
  if (NOT_A_FEATURE.test(clause) && ON.test(clause)) {
    const what = clause.match(NOT_A_FEATURE)?.[1] ?? "that";
    return { refused: `A ${what.replace(/s$/, "")} isn't part of the ${templateName(shape)} template yet. You can change its ${sizesList(shape)}.` };
  }
  return readFeature(clause, shape) ?? readSizeChange(clause, shape);
}

const APPLY = /^\s*(?:apply|apply (?:it|that|this|them|the change|the changes)|yes|yep|yeah|ok|okay|sure|do it|go ahead|looks good|confirm|accept)(?:[,.!]?\s*(?:please|thanks|apply it))?\s*[.!]*\s*$/i;
const IGNORE = /^\s*(?:ignore|ignore (?:it|that|this)|discard|discard (?:it|that|this|the change|the changes)|cancel|no|nope|never ?mind|scrap (?:it|that)|forget (?:it|that)|don'?t)\s*[.!]*\s*$/i;
const QUESTION = /^\s*(?:what|what's|whats|how|which|tell me|show me|list|give me)\b|\?\s*$/;
const SIZE_QUESTION = /\b(sizes?|dimensions?|measurements?|how (?:long|wide|big|large)|length|width|diameter|tab length|bevel|thickness)\b/;
const CHECK_QUESTION = /\b(?:is|are|can|does|will)\b.*\b(?:ok|okay|fine|valid|right|good|made|drawn|built|work|possible|makeable|manufacturable)\b|\banything wrong\b|\bproblems?\b|^\s*can (?:i|we) (?:make|build|manufacture) (?:it|this|this part|the part|that)\s*\??$/;
/** A yes-or-no question with no question mark ("is it ok"): only the check reads it so, never a change ("can you make it longer"). */
const CHECK_START = /^\s*(?:is|are|can|could|does|will)\b/;

/** Who answers a message in the CAD assistant, and with what. `shape` is the part as last read (null before it is read); `blank` a part
 * not started yet; `pending` whether a change is shown over the part. */
export function routeCadAsk(message: string, shape: ShapeMap | null, opts: { blank: boolean; pending: boolean; plates: boolean }): CadAsk {
  const hidden = privateAsked(message);
  if (hidden) return { route: "cad-private", topic: hidden };
  if (opts.pending && APPLY.test(message)) return { route: "cad-apply" };
  if (opts.pending && IGNORE.test(message)) return { route: "cad-ignore" };
  const text = plainCad(message);
  // a patch repair is shaped on its own CAD page (ADR-0157): its words first, since a repair sits in a panel
  if (readBolted(message) === "start") return { route: "cad-section", target: "bolted" }; // a bolted joint or patch has a page of its own (ADR-0236)
  if (readScarf(message) === "start") return { route: "cad-section", target: "scarf" }; // and a flush scarf (ADR-0243)
  if (readPlies(message)) return { route: "cad-section", target: "plies" }; // and a laminate worked by hand (ADR-0247)
  if (readRepair(message) === "start") return { route: "cad-section", target: "repair" };
  // a bonded joint has no shape to make here: its own FEA page reads the sentence (ADR-0184 amendment 3)
  if (readJoint(message) === "start") return { route: "cad-section", target: "joint" };
  if (opts.blank) {
    if (/\b(flat )?(plates?|panels?)\b/.test(text) && opts.plates) return { route: "cad-template", template: "plate" };
    if (/\b(coupons?|specimens?|d3039|tension)\b/.test(text)) return { route: "cad-template", template: "coupon" };
    if (/\b(flat )?(plates?|panels?)\b/.test(text)) return { route: "cad-refused", reason: "A flat plate isn't offered here yet. Start with a coupon: say “a coupon”." };
  }
  const intent = readIntent(message);
  if (intent?.start && intent.target === "laminate") return { route: "cad-section", target: "laminate" };
  if (intent?.start && intent.target === "wing") return { route: "cad-section", target: "wing" };
  if (/\b(analy[sz]e|run|solve|stress(?:es)?|fea|finite elements?|send (?:it )?to fea|mesh|load(?:s|ed)?|supports?|plies|layup|material)\b/.test(text)
    && !/\b(tab material)\b/.test(text) && !QUESTION.test(text)) {
    // FEA gets the part as applied, and only a part the check does not refuse (ADR-0154): the same words as the Send to FEA button's
    const held = sendHeld(shape, opts.pending ? 1 : 0);
    if (held) return opts.pending ? { route: "cad-ask", question: held } : { route: "cad-refused", reason: held };
    return { route: "cad-section", target: "fea" };
  }
  if (!shape) return { route: "cad-unread", part: null, blank: opts.blank };
  if ((QUESTION.test(text) || CHECK_START.test(text)) && CHECK_QUESTION.test(text) && !SIZE_QUESTION.test(text.replace(/\bmade\b/, ""))) return { route: "cad-check" };
  if (QUESTION.test(text) && (SIZE_QUESTION.test(text) || /\bshape\b/.test(text))) {
    const keys = /\bsizes?\b|\bdimensions?\b|\bmeasurements?\b|\bshape\b|\bbig\b|\blarge\b/.test(text) ? [] : sizesNamed(text, shape);
    return { route: "cad-sizes", keys };
  }
  // every clause read, or none: a change is never made in part
  const clauses = text.split(/\s*(?:,|;|\band then\b|\bthen\b|\balso\b|\band\b(?!\s+(?:a|an)\s+\d)|\bplus\b)\s*/).filter((c) => /\w/.test(c));
  const changes: ShapeChange[] = [];
  let carry = "";
  for (let i = 0; i < clauses.length; i += 1) {
    const clause = carry ? `${carry} ${clauses[i]}` : clauses[i];
    const read = readClause(clause, shape);
    if (read && "changes" in read) { changes.push(...read.changes); carry = ""; continue; }
    if (read && "refused" in read) return { route: "cad-refused", reason: read.refused };
    // a feature waiting for a size that comes in the next clause ("add tabs 1.5 mm thick, with a 7° bevel")
    if (read && "ask" in read) {
      if (i < clauses.length - 1) { carry = clause; continue; }
      return { route: "cad-ask", question: read.ask };
    }
    if (carry) { // the carried clause and this one read as nothing together: ask what the feature needed
      const alone = readClause(carry, shape);
      return alone && "ask" in alone ? { route: "cad-ask", question: alone.ask } : { route: "cad-unread", part: clauses[i] };
    }
    if (changes.length || clauses.length > 1) return { route: "cad-unread", part: clauses[i] };
    return { route: "cad-unread", part: null };
  }
  return changes.length ? { route: "cad-change", changes } : { route: "cad-unread", part: null };
}

// -------------------------------------------------------------------------------------------------------- what it says

export type CadSaid = { kind: string; heading: string; lines: string[]; data: Record<string, unknown> };
const said = (kind: string, heading: string, lines: string[] = [], data: Record<string, unknown> = {}): CadSaid => ({ kind, heading, lines, data });

/** A question back or a refusal as an answer: its first sentence the heading, the rest under it ("The thickness isn't a size here" /
 * "It comes from the plies, which you set in FEA."), so the answer leads and the heading stays short. */
function headed(kind: string, text: string): CadSaid {
  const cut = /^([^]+?[.?])\s+(\S[^]*)$/.exec(text) ?? (text.length > 60 ? /^([^]+?:)\s+(\S[^]*)$/.exec(text) : null);
  if (!cut) return said(kind, text.replace(/\.$/, ""));
  const rest = cut[2];
  return said(kind, cut[1].replace(/[.:]$/, ""), [`${rest[0].toUpperCase()}${rest.slice(1)}`]);
}

/** A size as the sizes answer says it: "Length: 250 mm (chosen by ASTM D3039/D3039M-17, Table 2)". */
function sizeLine(shape: ShapeMap, key: string): { line: string; chosen: string | null } | null {
  const size = shape.sizes.find((s) => s.key === key);
  if (!size) return null;
  const shown = shownSize(size);
  const name = size.label.replace(/\s*\(.*\)$/, "");
  const unit = size.unit === "deg" ? "°" : ` ${size.unit}`;
  if (!shown) return { line: `${name}: not set`, chosen: null };
  const reason = size.chosen?.reason ?? null;
  return { line: `${name}: ${shown.text}${unit}${shown.chosen ? " (chosen by the standard)" : ""}`, chosen: shown.chosen ? reason ?? "the standard" : null };
}

/** The examples the assistant gives of what it reads, for this part. */
export function cadExamples(shape: ShapeMap | null): string[] {
  const unit = shape?.units.length ?? "mm";
  const lines = [`“make it 20 % longer”`, `“width 30 ${unit}”`, `“5 ${unit} shorter”`];
  if (shape?.features.some((f) => f.id === "hole" && !f.fixed)) lines.push(`“add a 6 ${unit} hole”`);
  else if (shape?.features.some((f) => f.id === "tabs")) lines.push(shape.template === "plate" ? `“add 50 ${unit} tabs”` : `“add tabs 1.5 ${unit} thick with a 7° bevel”`);
  return lines;
}

/** The assistant's answer for a reading that needs no request: the sizes, the check, a question back, a refusal, what it reads. A change
 * (`cad-change`) is answered by the page once the API has previewed it; `cad-apply`, `cad-ignore`, `cad-template` and `cad-section` are
 * the page's actions, and this says what they do. */
export function cadAnswer(ask: CadAsk, shape: ShapeMap | null): CadSaid {
  switch (ask.route) {
    case "cad-private": return said("about", PRIVATE_TITLES[ask.topic], ask.topic === "others" ? OTHERS_LINES
      : ["Ask about the part instead, for example “what are the sizes?”, or change it: “make it 20 % longer”."], { topic: ask.topic });
    case "cad-apply": return said("action", "Applying the change", [], { action: "apply" });
    case "cad-ignore": return said("action", "Put away", ["Nothing changed."], { action: "ignore" });
    case "cad-template": return said("action", ask.template === "plate" ? "Started a flat plate" : "Started a coupon",
      [`Give it a length and a width under Sizes, or tell me, e.g. ${cadExamples(null)[1]}.`], { template: ask.template });
    case "cad-section": return said("redirect", ask.target === "laminate" ? "Opens Laminate" : ask.target === "wing" ? "Opens the wing in CAD" : ask.target === "repair" ? "Opens the patch repair in CAD"
      : ask.target === "joint" ? "Opens Bonded joint" : ask.target === "bolted" ? "Opens Bolted joint" : ask.target === "scarf" ? "Opens Scarf repair" : ask.target === "plies" ? "Opens Laminate by hand" : "Opens FEA",
      ask.target === "fea" ? ["Supports, loads, plies, the mesh and the run are set in FEA, on this same part."]
        : ask.target === "wing" ? ["A wing is a project of its own: its span, chord, airfoil, spars and ribs are shaped there."]
          : ask.target === "repair" ? ["A patch repair is kept on its own: its panel, hole, steps, overlap and bondline are shaped there."]
            : ask.target === "joint" ? ["A bonded joint is worked on its own page under FEA: its two parts, steps and adhesives are stated there."] : ask.target === "bolted" ? ["A bolted joint is worked on its own page: its plates, bolts and rows are stated there."] : ask.target === "scarf" ? ["A scarf is worked on its own page: its layup, slope and adhesive are stated there."] : ask.target === "plies" ? ["A laminate stated in values is worked on its own page: its plies' stress, its strain and its first ply's failure."] : [], { target: ask.target });
    case "cad-sizes": {
      if (!shape) return said("ask", "The part isn't read yet", ["Try again in a moment."]);
      const keys = ask.keys.length ? ask.keys : shape.sizes.filter((s) => !s.feature || shape.features.find((f) => f.id === s.feature)?.on).map((s) => s.key);
      const found = keys.map((k) => sizeLine(shape, k)).filter((l): l is NonNullable<ReturnType<typeof sizeLine>> => l !== null);
      if (ask.keys.length === 1 && found.length === 1) { // one size asked: the size is the heading, where it came from under it
        const [one] = found;
        return said("values", one.line.replace(" (chosen by the standard)", ""), one.chosen ? [`Chosen by ${one.chosen}.`] : [], { keys });
      }
      const chosen = [...new Set(found.flatMap((l) => (l.chosen ? [l.chosen.split(":")[0]] : [])))];
      return said("values", drawable(shape) ? `The ${templateName(shape)}'s sizes` : `The ${templateName(shape)} has no length and width yet`,
        [...found.map((l) => l.line), ...chosen.map((c) => `The standard's sizes: ${c}.`), "The thickness comes from the plies, set in FEA."], { keys });
    }
    case "cad-check": {
      const judged = shape?.judged ?? null;
      const words = judgedWords(judged);
      switch (judged?.state) {
        case "pass": return said("yes-no", "Yes, the part can be made from these sizes", [], { state: "pass" });
        case "warn": return said("yes-no", "Yes, with a warning", [words], { state: "warn" });
        case "incomplete": return said("yes-no", "Yes, the sizes are fine", [words.replace(/^The sizes are fine\. ?/, "")].filter(Boolean), { state: "incomplete" });
        case "fail": return said("yes-no", "No, not yet", [words], { state: "fail" });
        default: return said("yes-no", "Not checked yet", [words], { state: judged?.state ?? null });
      }
    }
    case "cad-change": return said("change", "Shown over the part", [], { change: ask.changes });
    case "cad-ask": return headed("ask", ask.question);
    case "cad-refused": return headed("refused", ask.reason);
    case "cad-unread": {
      if (ask.blank) return said("unread", "No part started yet", [`Pick a template, or say “a coupon”.`]);
      const lines = ["I read changes to the part's sizes and features, like:", ...cadExamples(shape)];
      if (shape?.standard?.classes.length) lines.push(`Or start from ${shape.standard.standard}'s sizes, e.g. ${classWords(shape.standard.classes[0].sizes, shape.units.length)}.`);
      return said("unread", ask.part && ask.part.length <= 36 ? `I couldn't read “${ask.part}”` : "I couldn't read that as a change to the part", lines);
    }
  }
}
