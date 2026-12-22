import { askedStress, sameAngle } from "./asked-stress";
import { NUMBER_SOURCE, readNumber } from "./numbers";
import type { Fields, ResultOffer, ResultRequest } from "./studio-api";
import { DEFAULT_CHOICE, fieldOptions, hasFaces, LAMINATE_COLUMNS, PROBE_COLUMNS, probeTable, valuesFor } from "./studio-fields";
import { hasHole } from "./place-answer";

/** Which end of a quantity an extreme question asks for (ADR-0100): the largest value with its sign (the most tensile), the smallest (the
 * most compressive), or the largest magnitude. */
export type Sense = "largest" | "smallest" | "magnitude";

/** Where an extreme is looked for (ADR-0100): the gauge section as the package means it (the elements it read, ADR-0108), the whole model, a named element set, or "default": the gauge section where the model has one, else the whole model. */
export type Region = "default" | "gauge" | "whole" | { set: string };

/** A typed question about a result, read by fixed patterns (ADR-0099) or by a model into the same fixed form (ADR-0100): the place it
 * names and the quantities it asks for. It holds no number of a result; `answerResultQuestion` reads those from the fields the page
 * shows, as the probe table does (ADR-0066 amendment 2). */
export type ResultQuestion =
  | {
    kind: "values";
    /** The element's number as the model labels it, "picked" for the element clicked on the model ("here"), null when none is named. */
    element: number | "picked" | null;
    /** The plies, counted from the bottom face, or null for every ply of the element. */
    plies: number[] | null;
    /** The quantities asked for, by the probe table's column names (`RESULT_ORDER`). */
    columns: string[];
    /** The plies by their angle ("the 90 degree plies"), where no ply is named by its number; found in the laminate when it is answered. */
    angles?: number[];
  }
  | {
    /** Where a quantity is largest: one stored value picked out of those of the plies and the region named, never a derived number. */
    kind: "extreme";
    sense: Sense;
    plies: number[] | null;
    region: Region;
    columns: string[];
    angles?: number[];
    /** The sign asked for ("the largest compressive stress"): the end of that sign, said as none where no value has it. */
    sign?: "tension" | "compression";
  };

/** What the page says of each column: the symbol, the quantity in words, whether it carries the stress unit, and the viewer's field of
 * the same quantity (`fieldOptions`), which the model is coloured by when the answer is shown on it. */
export const RESULT_COLUMNS: Record<string, { symbol: string; words: string; stress: boolean; field: string }> = {
  S11: { symbol: "σ₁", words: "stress along the fibres", stress: true, field: "S11" },
  S22: { symbol: "σ₂", words: "stress across the fibres", stress: true, field: "S22" },
  S12: { symbol: "τ₁₂", words: "in-plane shear stress", stress: true, field: "S12" },
  Mises: { symbol: "Mises", words: "Mises stress", stress: true, field: "mises" },
  Tresca: { symbol: "Tresca", words: "Tresca stress", stress: true, field: "tresca" },
  "Max. Principal": { symbol: "max. principal", words: "largest principal stress", stress: true, field: "max_principal" },
  "Mid. Principal": { symbol: "mid. principal", words: "middle principal stress", stress: true, field: "mid_principal" },
  "Min. Principal": { symbol: "min. principal", words: "smallest principal stress", stress: true, field: "min_principal" },
  Pressure: { symbol: "pressure", words: "pressure", stress: true, field: "pressure" },
  E11: { symbol: "ε₁", words: "strain along the fibres", stress: false, field: "E11" },
  E22: { symbol: "ε₂", words: "strain across the fibres", stress: false, field: "E22" },
  E12: { symbol: "γ₁₂", words: "engineering shear strain", stress: false, field: "E12" },
  // a shell's shear stress through the thickness (ADR-0053 amendment 2), on the planes between the plies, in the ply's fibre axes
  S13: { symbol: "τ₁₃", words: "shear stress through the thickness, along the fibres", stress: true, field: "S13" },
  S23: { symbol: "τ₂₃", words: "shear stress through the thickness, across the fibres", stress: true, field: "S23" },
  // the same ply in the laminate axes x and y, which do not turn with it (ADR-0066 amendments 3 and 4): read as a drawing's are
  SX: { symbol: "σx", words: "stress along x, in the laminate axes", stress: true, field: "SX" },
  SY: { symbol: "σy", words: "stress along y, in the laminate axes", stress: true, field: "SY" },
  SXY: { symbol: "τxy", words: "in-plane shear stress, in the laminate axes", stress: true, field: "SXY" },
  SXZ: { symbol: "τxz", words: "shear stress through the thickness on a face normal to x", stress: true, field: "SXZ" },
  SYZ: { symbol: "τyz", words: "shear stress through the thickness on a face normal to y", stress: true, field: "SYZ" },
};
/** Every column a question may name, in the order an answer shows them: the probe table's fibre axes, then the laminate axes. */
export const RESULT_ORDER = [...PROBE_COLUMNS, ...LAMINATE_COLUMNS];
const LAMINATE = new Set(LAMINATE_COLUMNS);

const SUBSCRIPTS: Record<string, string> = { "₁": "1", "₂": "2", "₃": "3" };
const ELEMENT = /\b(?:element|elem|el)\b\.?\s*(?:#|no\.?|number)?\s*(\d{1,9})\b/;
const PICKED = /\b(?:here|this (?:element|spot|place|point|one)|that element|(?:the )?(?:picked|selected|clicked|highlighted) (?:element|one))\b/;
const PLY = /\b(?:ply|layer|lamina)\b\.?\s*(?:#|no\.?|number)?\s*(\d{1,4})\b/;
// "strss in ply 3" is read as "stress in ply 3": the ways it is mistyped (ADR-0099 amendment 4)
const STRESS_WORD = /\b(?:stress(?:es)?|stresss|strss|stres|stess|strees|sress|stresess)\b/;
// "strain gauge", "strain device" and "strain length" are rows of the setup, not questions about a result
const STRAIN_WORD = /\bstrains?\b(?!\s+(?:gau?ge|device|length))/;
/** A component named by its code or symbol: it stands for itself, whatever else the message says. */
const CODES: [string, RegExp][] = [
  ["S11", /\bs11\b|\bsigma[\s_-]?11?(?!\s?2)\b|σ\s?11?(?!\s?2)/],
  ["S22", /\bs22\b|\bsigma[\s_-]?22?\b|σ\s?22?/],
  // tau or τ alone is the in-plane shear in the fibre axes; with 13 or 23 it is the shear through the thickness, with xy, xz or yz the
  // laminate axes' (ADR-0066 amendment 4)
  ["S12", /\bs12\b|\bsigma[\s_-]?12\b|σ\s?12|\btau(?:[\s_-]?12)?\b(?![\s_-]?(?:13|23|xy|xz|yz)\b)|τ(?![\s_]?(?:13|23|xy|xz|yz)\b)/],
  ["S13", /\bs13\b|\bsigma[\s_-]?13\b|σ\s?13|\btau[\s_-]?13\b|τ[\s_]?13\b|\btshr[\s_-]?13\b/],
  ["S23", /\bs23\b|\bsigma[\s_-]?23\b|σ\s?23|\btau[\s_-]?23\b|τ[\s_]?23\b|\btshr[\s_-]?23\b/],
  // the laminate axes, by their symbols and by the names Ansys gives them (SX, SXZ): "σx" and "sigma x", never "σxy" or "sigma xz"
  ["SX", /\bsx\b|\bsigma[\s_-]?x\b|σ[\s_]?x(?![a-z])/],
  ["SY", /\bsy\b|\bsigma[\s_-]?y\b|σ[\s_]?y(?![a-z])/],
  ["SXY", /\bsxy\b|\b(?:tau|sigma)[\s_-]?xy\b|[τσ][\s_]?xy(?![a-z])/],
  ["SXZ", /\bsxz\b|\b(?:tau|sigma)[\s_-]?xz\b|[τσ][\s_]?xz(?![a-z])|\btxz\b/],
  ["SYZ", /\bsyz\b|\b(?:tau|sigma)[\s_-]?yz\b|[τσ][\s_]?yz(?![a-z])|\btyz\b/],
  ["Mises", /\b(?:von\s+)?mis+es\b/], // "von misses" is typed often
  ["Tresca", /\btresca\b/],
  ["E11", /\be11\b|\bepsilon[\s_-]?11?(?!\s?2)\b|ε\s?11?(?!\s?2)/],
  ["E22", /\be22\b|\bepsilon[\s_-]?22?\b|ε\s?22?/],
  ["E12", /\be12\b|\bepsilon[\s_-]?12\b|ε\s?12|\bgamma(?:[\s_-]?12)?\b|γ/],
];
/** A direction in words, which belongs to the quantity named beside it: "transverse strain", "shear stress". */
const ALONG = /\balong the fib(?:re|er)s?\b|\bin the fib(?:re|er)s?\b|\bfib(?:re|er)[\s-]?(?:direction|stress|strain)\b|\blongitudinal\b/;
const ACROSS = /\bacross the fib(?:re|er)s?\b|\bperpendicular to the fib(?:re|er)s?\b|\btransverse\b/;
const SHEAR = /\bshear\b/;
/** The shear stress through the thickness in words ("interlaminar shear", "transverse shear stress"): S13 and S23, not the ply's
 * in-plane shear, and "transverse" here is not "across the fibres". τxz and τyz are the laminate axes' own columns (`CODES`), never the
 * ply's: on a 0° ply, whose fibres run along y, τ₁₃ is τyz and τ₂₃ is −τxz (ADR-0066 amendment 4). */
const THROUGH = /\b(?:(?:transverse|interlaminar|inter-laminar|out[- ]of[- ]plane)\s+shear|shear\s+through\s+(?:the\s+)?thickness)(?:\s+stress(?:es)?)?\b/g;
/** A shear named by its plane in the laminate axes ("shear stress xz", "the yz shear"): τxz, τyz or τxy, never the ply's τ₁₂. */
const PLANE_SHEAR = /\b(?:shear(?:\s+stress(?:es)?)?[\s_-]+(xy|xz|yz)|(xy|xz|yz)[\s_-]+shear(?:\s+stress(?:es)?)?)\b/g;
const PLANE_COLUMN: Record<string, string> = { xy: "SXY", xz: "SXZ", yz: "SYZ" };
const EXTREME_WORDS: [Sense, RegExp][] = [
  ["smallest", /\b(?:min(?:imum)?|lowest|smallest|least|most compressive|most negative)\b/],
  ["largest", /\b(?:max(?:imum)?|highest|most tensile|most positive)\b/],
  ["magnitude", /\b(?:largest|biggest|greatest|peak|worst|most)\b/],
];
// "maximum stress" and "maximum strain" also name failure criteria, which are rows of the setup
const CRITERION = /\b(?:max(?:imum)?[\s-]+(?:stress|strain))\s+(?:criterion|criteria|theory|failure)\b|\bcriteri(?:on|a)\b/;
const GAUGE = /\bgau?ge\b/;
const WHOLE = /\b(?:whole|entire|anywhere|everywhere|overall|including the (?:grips?|tabs?)|at the (?:grips?|tabs?))\b/;
/** A quantity with no sign to speak of: its extreme is its largest magnitude, whatever word asks for it. */
const UNSIGNED = new Set(["S12", "E12", "Mises", "Tresca", "S13", "S23", "SXY", "SXZ", "SYZ"]);
// a message that opens by setting something ("make ply 5 ...", "apply a stress of ...") states the setup, whatever it goes on to name
const SETTING = /^\s*(?:make|set|change|use|apply|add|put|pull|push|load|hold|fix)\b/;

const lowered = (message: string) => message.toLowerCase().replace(/[₁₂₃]/g, (c) => SUBSCRIPTS[c]);

/** The quantities a message names, in the probe table's order: a component by its code or symbol, a direction beside "stress" or
 * "strain", or the plain word, which is the ply's own three components. Empty when it names none. */
function columnsOf(message: string): string[] {
  const through = message.match(THROUGH) !== null;
  const planes = [...message.matchAll(PLANE_SHEAR)].map((m) => PLANE_COLUMN[m[1] ?? m[2]]);
  const text = message.replace(THROUGH, " ").replace(PLANE_SHEAR, " ");
  const columns = new Set(CODES.filter(([, pattern]) => pattern.test(text)).map(([name]) => name));
  if (through) { columns.add("S13"); columns.add("S23"); }
  planes.forEach((column) => columns.add(column));
  if (/\bprincipal\b/.test(text)) for (const name of ["Max. Principal", "Mid. Principal", "Min. Principal"]) columns.add(name);
  const directions = [ALONG.test(text), ACROSS.test(text), SHEAR.test(text)];
  const inWords = (codes: [string, string, string]) => {
    if (directions.some(Boolean)) codes.forEach((code, i) => { if (directions[i]) columns.add(code); });
    else if (!codes.some((code) => columns.has(code))) codes.forEach((code) => columns.add(code)); // "the stress": the three in the fibre axes
  };
  // "Mises stress" names Mises alone; a plain "stress" is the ply's own three components
  if (STRESS_WORD.test(text.replace(/\b(?:mis+es|tresca|principal)\s+stress(?:es)?\b/g, " "))) inWords(["S11", "S22", "S12"]);
  if (STRAIN_WORD.test(text)) inWords(["E11", "E22", "E12"]);
  // "the max shear", with no stress or strain named, is the in-plane shear stress (ADR-0099 amendment 4)
  if (!columns.size && SHEAR.test(text)) columns.add("S12");
  return RESULT_ORDER.filter((c) => columns.has(c));
}

/** The message as a question about a result, or null when it is not one. It must name a quantity (a stress or a strain) and either a
 * place (an element, a ply, or "here") or an extreme ("highest", "largest", "minimum"). Anything else is the setup's to read. */
export function readResultQuestion(message: string): ResultQuestion | null {
  const text = lowered(message);
  if (SETTING.test(text) || CRITERION.test(text)) return null;
  const named = ELEMENT.exec(text);
  const element = named ? Number(named[1]) : PICKED.test(text) ? "picked" : null;
  const asked = askedStress(text);
  const plies = asked?.plies ?? null, angles = !plies && asked?.angles ? { angles: asked.angles } : {};
  const end = EXTREME_WORDS.find(([, pattern]) => pattern.test(text))?.[0] ?? null;
  const sign = end && asked?.sense ? { sign: asked.sense } : {};
  // "the largest compressive stress" is the most negative value, not the largest of either sign (ADR-0099 amendment 14)
  const sense: Sense | null = end && asked?.sense ? (asked.sense === "compression" ? "smallest" : "largest") : end;
  if (element === null && plies === null && sense === null) return null;

  const named3 = columnsOf(text);
  // a sign asked of "the stress" is of the two that have one: a shear's sign is its direction
  const ordered = sense && asked?.sense && !SHEAR.test(text) && named3.length > 1 ? named3.filter((c) => !UNSIGNED.has(c)) : named3;
  if (!ordered.length) return null;
  // an element named, or "here", is a place to read every value at; with none, an extreme word asks where the quantity is largest
  if (element !== null || sense === null) return { kind: "values", element, plies, columns: ordered, ...angles };
  const region: Region = GAUGE.test(text.replace(/\bstrain\s+gau?ge\b/g, " ")) ? "gauge" : WHOLE.test(text) ? "whole" : "default";
  return { kind: "extreme", sense, plies, region, columns: ordered, ...angles, ...sign };
}

// the small words of a follow-up: with the place and the quantity taken out, nothing else may be left of one
const FILLER = /\b(?:now|and|then|also|ok|okay|so|what|whats|how|about|show|give|tell|me|us|the|a|an|same|for|in|at|on|of|is|are|it|its|there|too|again|instead|please|value|values|one|to|with|but|that)\b/g;
const CHANGING = /^\s*(?:remove|drop|delete|rotate|swap|replace|flip|turn|move|insert|double|halve|increase|decrease|reduce|raise|lower|run|check|solve)\b/;
const DEFAULT_COLUMNS = ["S11", "S22", "S12"];

/** A follow-up (ADR-0099 amendment 3): a few words that name a ply, an element or a quantity and nothing else ("now in ply 5", "sigma 1",
 * "and at element 400"). What it leaves unsaid is the question's before it, `last`; with none before it, the place is the page's own
 * default and the quantity the ply's three stresses. Null for anything else: a whole question is `readResultQuestion`'s, and a message
 * with any other word or number in it is not a follow-up, so a row of the setup is never read as one. */
export function readFollowUp(message: string, last: ResultQuestion | null): ResultQuestion | null {
  const text = lowered(message);
  if (SETTING.test(text) || CHANGING.test(text) || CRITERION.test(text)) return null;
  const named = ELEMENT.exec(text);
  const element = named ? Number(named[1]) : PICKED.test(text) ? "picked" : null;
  const plyNamed = PLY.exec(text);
  const plies = plyNamed ? [Number(plyNamed[1])] : null;
  const columns = columnsOf(text);
  if (element === null && plies === null && !columns.length) return null;
  const said = [PLANE_SHEAR, ELEMENT, PICKED, PLY, ...CODES.map(([, pattern]) => pattern), ALONG, ACROSS, SHEAR, STRESS_WORD, STRAIN_WORD, /\bprincipal\b/, FILLER]
    .reduce((rest, pattern) => rest.replace(new RegExp(pattern.source, "g"), " "), text);
  if (/[a-z0-9]/.test(said)) return null;
  const asked = columns.length ? columns : last?.columns ?? DEFAULT_COLUMNS;
  const angles = !plies && last?.angles ? { angles: last.angles } : {};
  if (last?.kind === "extreme" && element === null) return { kind: "extreme", sense: last.sense, plies: plies ?? last.plies, region: last.region, columns: asked, ...angles, ...(last.sign ? { sign: last.sign } : {}) };
  return { kind: "values", element: element ?? (last?.kind === "values" ? last.element : null), plies: plies ?? last?.plies ?? null, columns: asked, ...angles };
}

const WHAT_IS = /^\s*(?:(?:no|but|ok|okay|so|and)[,.!]?\s+)*(?:what|where|which|whats|wheres)\b/;
const OF_IT = /\b(?:does|do|did) (?:it|that|this) (?:represent|mean|stand for|refer to|show)\b|\bwhat is (?:it|that)\b/;
const AN_ELEMENT = /\b(?:an?|the|each|every) (?:element|elem)\b|\b(?:elements|elems)\b/;
const THIS_ELEMENT = /\b(?:this|that|the (?:picked|selected|clicked|highlighted)) (?:element|elem)\b/;
// the words a question of what an element is may be made of; any other word and it asks something else ("which is worse here, tension
// or compression?")
const ELEMENT_WORDS = /\b(?:no|but|ok|okay|so|and|what|where|which|whats|wheres|is|are|was|does|do|did|it|that|this|the|an?|each|every|one|elements?|elems?|el|number|no|picked|selected|clicked|highlighted|represent(?:s|ing)?|mean(?:s|ing)?|stands?|for|refers?|to|show(?:s|ing)?|located|sits?|lies?|exactly|on|in|of|model|mesh|i|me|tell|about|please|here)\b/g;

/** A question of what an element is, or where it sits ("what does element 376 represent", "where is this element"): the element by its
 * number, "picked" for the one clicked, "last" for "it" (the element spoken of before), null for elements in general. Null when the
 * message is not such a question: one that names a quantity or a ply asks for a value, and one with any word beyond those of such a
 * question asks something else. */
export function asksElement(message: string): { element: number | "picked" | "last" | null } | null {
  const text = lowered(message);
  if (!WHAT_IS.test(text) || columnsOf(text).length || PLY.test(text)) return null;
  if (/[a-z0-9]/.test(text.replace(new RegExp(ELEMENT.source, "g"), " ").replace(ELEMENT_WORDS, " "))) return null;
  const named = ELEMENT.exec(text);
  if (named) return { element: Number(named[1]) };
  if (THIS_ELEMENT.test(text)) return { element: "picked" };
  if (AN_ELEMENT.test(text)) return { element: null };
  return OF_IT.test(text) ? { element: "last" } : null;
}

/** What the fields say of one element, or of elements in general (`element` null): how many the model has, the element's number and
 * centre, and where it lies: in the gauge section as the package reads it, at a grip's clamped edge, on a plate held by its supports
 * beside a point where a held edge meets a free one or at a held edge (`heldAt`), or none of these. `plate` is such a plate, which has
 * no gauge section. Nothing is computed. */
export type ElementFacts = { kind: "element"; count: number; element: number | null; label: string | null; centroid: [number, number] | null;
  where: "gauge" | "grip" | "held corner" | "held edge" | null; sets: string[]; plate: boolean };

export function describeElement(fields: Fields, asked: number | "picked" | null, picked: number | null): ElementFacts | { kind: "refused"; text: string } {
  const count = fields.mesh.element_labels.length;
  const plate = heldPlate(fields);
  const general: ElementFacts = { kind: "element", count, element: null, label: null, centroid: null, where: null, sets: [], plate };
  if (asked === null) return general;
  let element: number;
  if (asked === "picked") {
    if (picked === null || picked < 0 || picked >= count) return general;
    element = picked;
  } else {
    const found = elementNumbered(fields, asked);
    if (typeof found !== "number") return found;
    element = found;
  }
  const table = probeTable(fields, element);
  const held = heldAt(fields, element);
  const where = gaugeSection(fields)?.includes(element) ? "gauge" : atGrips(fields).has(element) ? "grip" : held ? (`held ${held}` as const) : null;
  return { kind: "element", count, element, label: table.label, centroid: table.centroid, where, sets: setsOf(fields, element), plate };
}

/** Where an element sits, in the words of the element card: after its centre, "It sits at (x, y mm), <these words>." `sets` are the words
 * of the sets it belongs to that have words of their own. */
export function elementWhere(answer: Pick<ElementFacts, "where" | "plate">, sets: string[]): string {
  switch (answer.where) {
    case "gauge": return "in the gauge section, where the answer is read";
    case "grip": return "at a grip's clamped edge, where values grow with a finer mesh and are not relied on";
    case "held corner": return "beside a point where a held edge meets a free one, where the stress has no single value and keeps changing with the mesh";
    case "held edge": return "at a held edge, where the stress changes as the mesh is refined";
  }
  return sets.length ? `in ${sets[0]}` : answer.plate ? "away from what the supports hold" : "outside the gauge section";
}

/** What a message may name of these results, for a model to read a loose question against (ADR-0100): the quantities, the plies and
 * their angles, whether there is a gauge section, whether an element is clicked. No value of the results is in it. */
export function resultOffer(fields: Fields, message: string, picked: number | null): ResultOffer {
  // S13 and S23 are a shell's alone, and only results solved since they were written hold them (ADR-0053 amendment 2); τxz and τyz too
  const quantities = RESULT_ORDER.filter((c) => !THROUGH_COLUMNS.has(c)
    || !!(c === "SXZ" || c === "SYZ" ? fields.element.ply.transverse_shear_xy : fields.element.ply.transverse_shear_12));
  return { message, quantities, plies: fields.mesh.angles.map((angle, i) => ({ ply: i + 1, angle })), gauge: gaugeSection(fields) !== null,
    picked: picked !== null && picked >= 0 && picked < fields.mesh.element_labels.length, hole: hasHole(fields) };
}

/** A model's reading, as the API's guard kept it, as the typed question the page runs; null when it names nothing the probe table holds.
 * The page judges the place again when it answers: an element or a ply the model does not hold is refused there. */
export function questionFrom(request: ResultRequest): ResultQuestion | null {
  if (request.kind === "failure" || request.kind === "place") return null; // the package's own answer, not a value of the probe table (lib/result-failure.ts)
  const columns = RESULT_ORDER.filter((c) => request.quantities.includes(c));
  if (!columns.length) return null;
  const plies = request.plies.length ? request.plies : null;
  if (request.kind === "extreme") return request.sense ? { kind: "extreme", sense: request.sense, plies, region: request.region, columns } : null;
  return { kind: "values", element: request.element ?? (request.here ? "picked" : null), plies, columns };
}

export type ResultRow = { ply: number; angle: number; face: string | null; values: (number | null)[] };
/** The answer read from the fields: the element by its number and its place, the rows asked for, and how the values are taken. */
export type ResultValues = {
  kind: "values";
  /** The element's index in the mesh the page shows, for the viewer; `label` is its number as the model writes it. */
  element: number;
  label: string;
  instance: string;
  centroid: [number, number];
  /** The named element sets it belongs to, as the model writes them. */
  sets: string[];
  columns: string[];
  rows: ResultRow[];
  /** How the values are taken (the probe table's own note): the centroid, no averaging, the fibre axes or the laminate axes. */
  note: string;
  /** How the place was chosen: named in the question, the element clicked on the model, or, with neither, the gauge centre the package
   * names (`summary.gauge_centre`, ADR-0099 amendment 3). */
  place: "named" | "picked" | "gauge centre";
};
/** One ply's extreme of a quantity: a stored value, the element it is at, and the plies it is tied with at that very value. */
export type ExtremeRow = { ply: number; angle: number; face: string | null; value: number; element: number; label: string; sets: string[] };
/** Where a quantity is largest (ADR-0100): per quantity asked for, each ply's extreme over the region, and which ply holds the overall. */
export type ResultExtremes = {
  kind: "extremes";
  /** The end asked for, per column: an unsigned quantity is always read by magnitude. */
  blocks: { column: string; sense: Sense; sign?: "tension" | "compression"; rows: ExtremeRow[]; best: number; tied: number[] }[];
  /** The region read, in words ("the gauge section"), and how many elements it holds. */
  region: string;
  elements: number;
  /** Whether the overall extreme of some quantity sits at a grip's clamped edge, where stress grows as the mesh is refined (ADR-0066). */
  atGrip: boolean;
  /** On a plate held by its supports (ADR-0108 amendment 6), whether the overall extreme of some quantity sits beside a point where a held
   * edge meets a free one ("corner", which wins), or at another held node ("edge"); null otherwise and on any other model. */
  atHeld: "corner" | "edge" | null;
  note: string;
};

/** The one line an extremes card adds when an overall extreme sits where the mesh sets its value: at a grip's clamped edge, or on a plate
 * beside a point where a held edge meets a free one or at a held edge. Null otherwise. */
export function extremesNote(answer: Pick<ResultExtremes, "atGrip" | "atHeld">): string | null {
  if (answer.atGrip) return "At a grip edge, so it grows with a finer mesh. Ask for the gauge section.";
  if (answer.atHeld === "corner") return "Beside a point where a held edge meets a free one, so it has no single value and keeps changing with the mesh.";
  if (answer.atHeld === "edge") return "At a held edge, so it changes as the mesh is refined: solve again with a smaller element size before relying on it.";
  return null;
}
export type ResultAnswer = ResultValues | ResultExtremes | { kind: "ask"; text: string } | { kind: "refused"; text: string };

const numberOf = (label: string) => label.slice(label.lastIndexOf(".") + 1);

/** The values a question asks for, read from the fields as the package wrote them: nothing is computed, converted or rounded here. A
 * place that is not in the model is refused with what the model holds; a question that names no element asks for one. */
export function answerResultQuestion(fields: Fields, question: ResultQuestion, picked: number | null): ResultAnswer {
  const labels = fields.mesh.element_labels;
  const count = fields.mesh.plies;
  const unknown = (question.plies ?? []).find((ply) => !Number.isInteger(ply) || ply < 1 || ply > count);
  if (unknown !== undefined) {
    return { kind: "refused", text: `This laminate has ${count} ${count === 1 ? "ply" : "plies"}, counted from the bottom face; there is no ply ${unknown}.` };
  }
  const atAngles = question.angles?.length && !question.plies ? fields.mesh.angles.flatMap((angle, i) => (question.angles!.some((a) => sameAngle(a, angle)) ? [i + 1] : [])) : null;
  if (atAngles && !atAngles.length) {
    return { kind: "refused", text: `This laminate has no ply at ${question.angles!.map((a) => `${a}°`).join(" or ")}: its plies are at ${[...new Set(fields.mesh.angles)].map((a) => `${a}°`).join(", ")}.` };
  }
  const asked = atAngles ?? (question.plies ? [...new Set(question.plies)].sort((a, b) => a - b) : null);
  // a question of the shear through the thickness alone, of results that hold none, says why rather than show a column of blanks
  const missing = throughMissing(fields, question.columns);
  if (missing && question.columns.length && question.columns.every((c) => THROUGH_COLUMNS.has(c))) return { kind: "refused", text: missing };
  if (question.kind === "extreme") return extremesOf(fields, question, asked);
  let element: number;
  let place: ResultValues["place"] = "named";
  const centre = fields.summary.gauge_centre;
  if (typeof question.element === "number") {
    const found = elementNumbered(fields, question.element);
    if (typeof found !== "number") return found;
    element = found;
  } else if (picked !== null && picked >= 0 && picked < labels.length) [element, place] = [picked, "picked"];
  // no element named and none clicked: the gauge centre, which the page already shows, never a question back (ADR-0099 amendment 3);
  // "here" with nothing clicked still asks, and so does a model without a gauge section
  else if (question.element === null && centre && centre.element >= 0 && centre.element < labels.length) [element, place] = [centre.element, "gauge centre"];
  else return { kind: "ask", text: "Which element? Click one on the model, or name its number, e.g. “element 120”." };

  const table = probeTable(fields, element);
  const at = question.columns.map((c) => RESULT_ORDER.indexOf(c));
  const rows = table.rows.filter((r) => asked === null || asked.includes(r.ply))
    .map((r) => { const all = [...r.values, ...r.laminate]; return { ply: r.ply, angle: r.angle, face: r.face, values: at.map((i) => all[i] ?? null) }; });
  return { kind: "values", element, label: table.label, instance: table.instance, centroid: table.centroid, sets: setsOf(fields, element), columns: question.columns, rows,
    note: axesNote(question.columns, table.note, table.laminateNote), place };
}

/** The probe table's note for the axes the columns are in: the fibre axes', the laminate axes', or the first with a word on the second. */
function axesNote(columns: string[], fibre: string, laminate: string): string {
  if (!columns.some((c) => LAMINATE.has(c))) return fibre;
  return columns.every((c) => LAMINATE.has(c)) ? laminate : `${fibre} σx, σy, τxy, τxz and τyz are in the laminate axes x and y.`;
}

const THROUGH_COLUMNS = new Set(["S13", "S23", "SXZ", "SYZ"]);
/** Why these results hold no shear stress through the thickness (ADR-0053 amendment 2), or null when they hold it: a membrane's plies carry
 * in-plane stress alone, and a shell solved before the stress was written does not have it. */
export function throughMissing(fields: Fields, columns: string[] = ["S13", "S23"]): string | null {
  const ply = fields.element.ply;
  // one of the columns asked for held is enough: the rest are blanks beside it, as any column the results lack
  if (columns.some((c) => (c === "SXZ" || c === "SYZ" ? ply.transverse_shear_xy : c === "S13" || c === "S23" ? ply.transverse_shear_12 : true))) return null;
  return hasFaces(fields)
    ? "These results were solved before the shear stress through the thickness was written. Run the analysis again to read τ₁₃, τ₂₃, τxz and τyz."
    : "This is a membrane result: its plies carry in-plane stress only, so the shear stress through the thickness (τ₁₃, τ₂₃, τxz, τyz) is not modelled.";
}

/** The mesh index of the element with this number, as the model labels it; a number the model does not hold, or holds in two parts, is
 * refused with what it does hold. */
function elementNumbered(fields: Fields, number: number): number | { kind: "refused"; text: string } {
  const labels = fields.mesh.element_labels;
  const found = labels.flatMap((label, i) => (numberOf(label) === String(number) ? [i] : []));
  if (!found.length) {
    const numbers = labels.map((l) => Number(numberOf(l))).filter(Number.isFinite);
    const range = numbers.length ? ` Its elements are numbered ${Math.min(...numbers)} to ${Math.max(...numbers)}.` : "";
    return { kind: "refused", text: `This model has no element ${number}.${range}` };
  }
  if (found.length > 1) return { kind: "refused", text: `More than one part has an element ${number}: ${found.map((i) => labels[i]).join(", ")}. Click the one you mean on the model and ask again.` };
  return found[0];
}

/** The columns that are no failure measure of a composite ply, and the page's one sentence on them (the probe table's own words). */
const COMPARISON_ONLY = new Set(["Mises", "Tresca", "Max. Principal", "Mid. Principal", "Min. Principal"]);
export const comparisonNote = (columns: string[]): string | null => columns.some((c) => COMPARISON_ONLY.has(c))
  ? "Mises, Tresca and the principal stresses are for comparison, not composite failure criteria. Ask “which ply fails first?” for that." : null;

const setsOf = (fields: Fields, element: number) => Object.entries(fields.mesh.element_sets).filter(([, members]) => members.includes(element)).map(([name]) => name);

/** Whether the package marked these results as a plate held by its supports, with no grips (`mesh.touching_held`, the rule of
 * `report.plate_without_grips`, ADR-0108 amendment 6): such a plate's Grip- node sets name no grips. */
export const heldPlate = (fields: Fields): boolean => fields.mesh.touching_held !== undefined;

/** Where an element of a plate held by its supports sits against what they hold, as the package marked it: "corner" beside a point where a
 * held edge meets a free one on a plate loaded in its plane, "edge" at any other held node, null elsewhere and on any other model. */
export function heldAt(fields: Fields, element: number): "corner" | "edge" | null {
  if (fields.mesh.at_held_corners?.includes(element)) return "corner";
  return fields.mesh.touching_held?.includes(element) ? "edge" : null;
}

/** The elements with a gripped node: the row along each tab line, the clamped edge (ADR-0066), by the grips' node sets as the fields
 * name them. Empty for a model without grips, a plate the package marked as held by its supports (`heldPlate`) among them, whatever
 * its node sets are named. */
function atGrips(fields: Fields): Set<number> {
  if (heldPlate(fields)) return new Set();
  const gripped = new Set(Object.entries(fields.mesh.node_sets).filter(([name]) => /^Grip-/.test(name)).flatMap(([, nodes]) => nodes));
  const out = new Set<number>();
  if (gripped.size) fields.mesh.quads.forEach((quad, e) => { if (quad.slice(0, 4).some((n) => gripped.has(n))) out.add(e); });
  return out;
}

/** The gauge section as the package reads it: the elements it wrote with the fields (`mesh.gauge_elements`, ADR-0108: the `Gauge` set at
 * least the stand-off from each tab line), so the page derives none. A result solved before that record holds no list and is read by its
 * own rule (ADR-0085): the `Gauge` set less the elements at a gripped node. Null for a model without a gauge section. A test holds the
 * page's reading to the package's own extremes. */
export function gaugeSection(fields: Fields): number[] | null {
  const read = fields.mesh.gauge_elements;
  if (read !== undefined) return read?.length ? read : null;
  const gauge = fields.mesh.element_sets.Gauge;
  const grips = atGrips(fields);
  return gauge?.length && grips.size ? gauge.filter((e) => !grips.has(e)) : null;
}

/** The refusal of a question about the gauge section on a model without one: a plate held by its supports (`heldPlate`) is told so, as
 * it has neither grips nor a gauge section; any other model, a coupon among them, has no gauge section between grips. */
const noGauge = (fields: Fields): string =>
  `${heldPlate(fields) ? "A plate held by its supports" : "This model"} has no gauge section${heldPlate(fields) ? "" : " between grips"}. Ask for the whole model, or name an element.`;

/** Each ply's extreme of each quantity over a region (ADR-0100): the values are the fields' own, per element and ply (and face), and one of
 * them is picked; nothing is summed, averaged or derived. The first element in the mesh's order holds a tie between elements. */
function extremesOf(fields: Fields, question: Extract<ResultQuestion, { kind: "extreme" }>, asked: number[] | null): ResultAnswer {
  const sets = fields.mesh.element_sets;
  const gauge = gaugeSection(fields);
  let members: number[], region: string;
  if (typeof question.region === "object") {
    const name = question.region.set;
    if (!sets[name]) return { kind: "refused", text: `This model has no region “${name}”.${Object.keys(sets).length ? ` Its regions are ${Object.keys(sets).join(", ")}.` : ""}` };
    [members, region] = [sets[name], `the region ${name}`];
  } else if (question.region === "gauge" && !gauge) return { kind: "refused", text: noGauge(fields) };
  else if (question.region !== "whole" && gauge) [members, region] = [gauge, "the gauge section"];
  else [members, region] = [fields.mesh.element_labels.map((_, i) => i), "the whole model"];
  const faces = fields.mesh.faces?.length ? fields.mesh.faces : [null];
  const plies = asked ?? fields.mesh.angles.map((_, i) => i + 1);
  const holds = new Set(fieldOptions(fields).map((o) => o.id)); // a column these results do not hold has no extreme, not the first field's
  const blocks = question.columns.filter((column) => holds.has(RESULT_COLUMNS[column].field)).map((column) => {
    const sense: Sense = UNSIGNED.has(column) ? "magnitude" : question.sense;
    const score = (v: number) => (sense === "largest" ? v : sense === "smallest" ? -v : Math.abs(v));
    const rows: ExtremeRow[] = [];
    for (const ply of plies) {
      let found: { value: number; element: number; face: string | null } | null = null;
      faces.forEach((face, f) => {
        const values = valuesFor(fields, { ...DEFAULT_CHOICE(fields), id: RESULT_COLUMNS[column].field, ply, face: f, averaged: false }).values;
        for (const e of members) {
          const v = values[e];
          if (typeof v === "number" && Number.isFinite(v) && (found === null || score(v) > score(found.value))) found = { value: v, element: e, face };
        }
      });
      const hit = found as { value: number; element: number; face: string | null } | null;
      if (hit) rows.push({ ply, angle: fields.mesh.angles[ply - 1], face: hit.face, value: hit.value, element: hit.element, label: numberOf(fields.mesh.element_labels[hit.element]), sets: setsOf(fields, hit.element) });
    }
    let best = 0;
    rows.forEach((row, i) => { if (score(row.value) > score(rows[best].value)) best = i; });
    const tied = rows.filter((row, i) => i !== best && score(row.value) === score(rows[best].value)).map((row) => row.ply);
    return { column, sense, rows, best, tied, ...(question.sign && !UNSIGNED.has(column) ? { sign: question.sign } : {}) };
  }).filter((block) => block.rows.length);
  if (!blocks.length) return { kind: "refused", text: "These results hold no value of that quantity." };
  const grips = atGrips(fields);
  const held = blocks.map((b) => heldAt(fields, b.rows[b.best].element));
  return { kind: "extremes", blocks, region, elements: members.length, atGrip: blocks.some((b) => grips.has(b.rows[b.best].element)),
    atHeld: held.includes("corner") ? "corner" : held.includes("edge") ? "edge" : null,
    note: axesNote(blocks.map((b) => b.column), "Element centroids, no averaging, fibre axes.", "Element centroids, no averaging, laminate axes x and y.") };
}

/** The unit a column is printed with: the fields' stress label, and none for a strain. */
export function resultUnit(fields: Fields, column: string): string {
  return RESULT_COLUMNS[column]?.stress ? fields.labels.stress ?? "" : "";
}

/** One value as a sentence, when the question asked for one: "σ₁ in ply 5 (-45°) at element 1212 is 123.4 MPa." Null when the answer
 * holds more than one value, which the page shows as a table. */
/** An extreme's end in words, before the symbol: "largest σ₁" (with its sign, the most tensile), "smallest σ₁", "largest |τ₁₂|". */
export function extremeWords(column: string, sense: Sense): string {
  const symbol = RESULT_COLUMNS[column].symbol;
  return sense === "magnitude" ? `largest |${symbol}|` : `${sense} ${symbol}`;
}

/** A chat answer as the page says it (ADR-0099 amendment 2): the answer itself as the heading, and short labels for what it is of. */
export type AnswerLines = { headline: string; facts: string[] };

const plyLabel = (row: { ply: number; angle: number; face: string | null }) => `ply ${row.ply} (${row.angle}°)${row.face ? `, ${row.face} face` : ""}`;

/** An extreme in short: "Largest |τ₁₂|: −45.86 MPa", then "ply 1 (45°)", "element 73", "gauge section", "tied with plies 3, 6, 8". */
export function extremeLines(block: ResultExtremes["blocks"][number], region: string, unit: string, print: (value: number | null) => string): AnswerLines {
  const row = block.rows[block.best];
  const words = extremeWords(block.column, block.sense);
  const tied = block.tied.length ? [`tied with ${block.tied.length > 1 ? "plies" : "ply"} ${block.tied.join(", ")}`] : [];
  // "the most tension" read as the largest σ₁ of a ply in compression everywhere: the largest is the least compression, and is said so
  const signed = !UNSIGNED.has(block.column) && RESULT_COLUMNS[block.column]?.stress && !COMPARISON_ONLY.has(block.column);
  const all = signed && block.sense === "largest" && row.value < 0 ? ", all in compression" : signed && block.sense === "smallest" && row.value > 0 ? ", all in tension" : "";
  // a sign asked for that no value has is said to be none, never answered with the other sign (ADR-0099 amendment 14)
  if (block.sign && (block.sign === "compression" ? row.value >= 0 : row.value <= 0)) {
    return { headline: `No ${block.sign} in ${RESULT_COLUMNS[block.column].symbol}: the ${block.sense} is ${print(row.value)}${unit ? ` ${unit}` : ""}`,
      facts: [plyLabel(row), `element ${row.label}`, region.replace(/^the /, ""), ...tied] };
  }
  return { headline: `${words.charAt(0).toUpperCase()}${words.slice(1)}: ${print(row.value)}${unit ? ` ${unit}` : ""}${all}`,
    facts: [plyLabel(row), `element ${row.label}`, region.replace(/^the /, ""), ...tied] };
}

/** One value in short: "σ₁ = 1182 MPa", then "ply 2 (0°)", "element 125". Null when the answer holds more than one value, which is a table's. */
export function valueLines(answer: ResultValues, unit: string, print: (value: number | null) => string): AnswerLines | null {
  if (answer.rows.length !== 1 || answer.columns.length !== 1) return null;
  const row = answer.rows[0];
  const symbol = RESULT_COLUMNS[answer.columns[0]].symbol;
  const value = row.values[0];
  return { headline: value === null ? `No ${symbol} written here` : `${symbol} = ${print(value)}${unit ? ` ${unit}` : ""}`,
    facts: [plyLabel(row), `element ${answer.label}`, ...(answer.place === "gauge centre" ? ["gauge centre"] : [])] };
}

const THRESHOLD = new RegExp(String.raw`\b(above|over|more than|greater than|higher than|bigger than|larger than|exceed(?:s|ing)?|beyond|below|under|less than|lower than|smaller than)\s+([-−]?)(${NUMBER_SOURCE})\s*(n\/mm(?:²|\^?2)|%|percent\b|[a-zµμ]+)?`, "i");
/** What a strain is written in, as a share of 1: a stress is never one of these. */
const OF_ONE: Record<string, number> = { "%": 1e-2, percent: 1e-2, microstrain: 1e-6, "µε": 1e-6, "με": 1e-6, millistrain: 1e-3 };
const STRESS_IN_MPA: Record<string, number> = { mpa: 1, gpa: 1e3, kpa: 1e-3, pa: 1e-6, psi: 6.894757293168361e-3, ksi: 6.894757293168361, msi: 6894.757293168361 };
const YES_NO = /^\s*(?:is|are|does|do|did|will|would|was|were|has|have)\b/i;

/** A yes-or-no question of a value against a number ("is ply 2 above 1000 MPa?"), answered from the one value the answer gives:
 * "Yes, 1203 MPa is above 1000 MPa" (ADR-0099 amendment 4). Null when the message asks no such thing, the answer gives more than one
 * value, or the number is in a unit of another quantity. The number is read whole ("2,000 MPa") and taken in the value's own unit: a stress in
 * another unit of stress, a strain in percent or microstrain (ADR-0099 amendment 13). A largest magnitude, and a shear, is compared
 * by its size; any other value with its sign, so −364.8 MPa is below 100 MPa. */
export function thresholdVerdict(text: string, answer: ResultAnswer, unit: string, print: (value: number | null) => string): string | null {
  const asked = THRESHOLD.exec(text);
  if (!asked || !YES_NO.test(text)) return null;
  if (/^(?:of|times|x)$/i.test(asked[4] ?? "") || /^\s*of\b/i.test(text.slice(asked.index + asked[0].length))) return null; // "half of the strength" is a share of another value
  const typed = (asked[4] ?? "").toLowerCase().replace(/^n\/mm.*$/, "mpa"), own = unit.toLowerCase();
  let scale = 1;
  if (typed in OF_ONE) {
    if (own) return null;
    scale = OF_ONE[typed];
  } else if (typed in STRESS_IN_MPA && typed !== own) {
    if (!(own in STRESS_IN_MPA)) return null;
    scale = STRESS_IN_MPA[typed] / STRESS_IN_MPA[own];
  } else if (/^(?:n|kn|lbf|mm|in|m)$/.test(typed) && typed !== own) return null;
  let value: number | null = null;
  if (answer.kind === "values" && answer.rows.length === 1 && answer.columns.length === 1) {
    value = answer.rows[0].values[0];
    if (value !== null && UNSIGNED.has(answer.columns[0])) value = Math.abs(value); // a shear's sign is its direction, not its size
  } else if (answer.kind === "extremes" && answer.blocks.length === 1) {
    const block = answer.blocks[0];
    value = block.sense === "magnitude" || UNSIGNED.has(block.column) ? Math.abs(block.rows[block.best].value) : block.rows[block.best].value;
  }
  if (value === null) return null;
  const limit = (asked[2] ? -1 : 1) * readNumber(asked[3]) * scale;
  const above = !/^(?:below|under|less|lower|smaller)/i.test(asked[1]);
  const holds = above ? value > limit : value < limit;
  const u = unit ? ` ${unit}` : "";
  return `${holds ? "Yes" : "No"}, ${print(value)}${u} is ${holds ? "" : "not "}${above ? "above" : "below"} ${asked[2] ? "−" : ""}${asked[3].trim()}${asked[4] && scale !== 1 ? (typed === "%" ? " %" : ` ${asked[4]}`) : u}`;
}
