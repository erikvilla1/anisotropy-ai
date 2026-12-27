/**
 * What an engineer writes right after a number, read whole (ADR-0101 amendment 20): "kN/cm" is a load per length and never the kN it starts
 * with, "kN/m2" is a pressure, and a word that is no unit this reads ("200 kg") is said so and never taken as the page's own unit. The
 * plate page's sentence reader takes every number of a load, a move and a turn through here. Nothing here multiplies by an edge.
 */
const LBF = 4.4482216152605, INCH = 0.0254;

export type UnitRead =
  /** no unit: the number stands in the page's own; `inWord` where an "in" stands after it that reads as the word ("0.05 in tension") */
  | { is: "none"; inWord?: boolean }
  | { is: "force" | "stress" | "length" | "angle" | "moment"; si: number; label: string }
  /** a force over a length: `si` in N/m, and the force's own unit, which the total is said in */
  | { is: "per length"; si: number; label: string; force: { si: number; label: string } }
  /** a unit this does not read, as `said` */
  | { is: "unknown"; said: string };

type Named = Record<string, [number, string]>;
const all = (words: string, si: number, label: string): Named => Object.fromEntries(words.split(" ").map((word) => [word, [si, label]]));
const FORCES: Named = {
  ...all("n newton newtons", 1, "N"), ...all("kn kilonewton kilonewtons", 1e3, "kN"), ...all("meganewton meganewtons", 1e6, "MN"), ...all("millinewton millinewtons", 1e-3, "mN"),
  ...all("dan decanewton decanewtons", 10, "daN"), ...all("kgf kp", 9.80665, "kgf"), ...all("lb lbs lbf pound pounds", LBF, "lbf"), ...all("kip kips klbf", 1e3 * LBF, "kip"),
};
const LENGTHS: Named = {
  ...all("mm millimetre millimetres millimeter millimeters", 1e-3, "mm"), ...all("cm centimetre centimetres centimeter centimeters", 1e-2, "cm"),
  ...all("m metre metres meter meters", 1, "m"), ...all("in inch inches", INCH, "in"), ...all("ft foot feet", 12 * INCH, "ft"),
};
const PSI = LBF / INCH ** 2;
const STRESSES: Named = {
  ...all("pa pascal pascals", 1, "Pa"), ...all("kpa kilopascal kilopascals", 1e3, "kPa"), ...all("mpa megapascal megapascals", 1e6, "MPa"), ...all("gpa", 1e9, "GPa"),
  ...all("psi", PSI, "psi"), ...all("ksi", 1e3 * PSI, "ksi"), ...all("psf", PSI / 144, "psf"), ...all("bar bars", 1e5, "bar"), ...all("mbar mbars millibar millibars", 100, "mbar"),
  ...all("atm atmosphere atmospheres", 101325, "atm"),
};
const PER_LENGTHS: Record<string, [string, string]> = { pli: ["lb", "in"], plf: ["lb", "ft"], klf: ["kip", "ft"] };
const ANGLES: Named = { ...all("deg degs degree degrees °", Math.PI / 180, "deg"), ...all("rad rads radian radians", 1, "rad") };

const RAISED: Record<string, string> = { "²": "2", "³": "3", "¹": "1" };
/** words that follow a number without being its unit; "in" is one before a direction or a sense, and inches elsewhere */
const PLAIN_WORDS = ("a about altogether an acting across against all along and applied around as at axial axially be both but by carried compression compressive compressively distributed distribution "
  + "down downward downwards each edge edges evenly everywhere everything face for force from here horizontal horizontally if in instead into inward inwards is it "
  + "lateral laterally left load loads loading max maximum min minimum normal now of off on only onto or out outward outwards over overall parallel perpendicular please positive "
  + "pressure pull pulling pulls push pushing pushes right shared side sides sideways spread suction tensile tension that the then there this through to together top bottom total toward towards "
  + "transverse uniform uniformly up upon upward upwards vertical vertically where which while with x y z "
  + "again also because constant design factored gently instead just like limit ok okay please quasi service simply slowly so static statically steadily steady thank thanks today tomorrow too ultimate when").split(" ");
const PLAIN_WORD = new RegExp(`^(?:${PLAIN_WORDS.join("|")})$`);
const IN_THE_WAY = /^\s*in\b(?=\s+(?:(?:the|a|an|its|this|that|each|every|both|all|total|positive|negative|plus|minus|pure|direct|axial|uniaxial|uniform|tension|tensile|compression|compressive|shear|bending|plane|place|addition|opposite|turn)\b|[-+−]?\s?[xyz]\b))/;
/** the same after "each" or "every", where "in" may be the length: a direction or a sense is the word ("2 kN each in tension", "each in the y
 * direction", "each in simple tension"); only the edge's own length after it makes it inches ("2 kN for each in of the edge") */
const EACH_IN_WORD = /^in\s+(?:(?:both|total|positive|negative|plus|minus|pure|direct|axial|uniaxial|uniform|shear|bending|plane|place|addition|opposite|turn|equal\s+and\s+opposite)\b|[-+−]?\s?[xyz]\b|(?:(?!(?:of|in|and|on|over|along|at|to|from|for|with|then)\b)[a-z+−-]+\s+){0,3}?(?:tension|tensile|compression|compressive|shear|directions?|sense|axis|plane|way|total)\b)/;
const EACH_INCHES = /^in\s+of\s+(?:(?:the|its|their|this|that|each|both|an?)\s+)?(?:(?:left|right|top|bottom|loaded|free|straight|whole|full|own|edge|edge's)\s+){0,3}(?:edges?|sides?|ends?|width|length|height|perimeter|boundary)\b/;
/** an "in" after "each" that may be either: the edge's length follows it with no "of", or a second "in" does ("each in in tension") */
const EACH_IN_EITHER = /^in\s+(?:in\b|of\b|(?:length|width|height|run)\b(?!\s*direction)|(?:along|over|down)\s+(?:(?:the|its|their|each|this|that)\s+)?(?:\w+\s+){0,2}(?:edges?|sides?|length|width|height|perimeter)\b)/;
/** what the total acts on whole, one share for each: "2 kN per edge", "2 kN on each side" */
const WHOLE = /^(?:(?:of\s+)?(?:the\s+)?(?:(?:two|three|four|both|straight|opposite|left|right|top|bottom|loaded|free|vertical|horizontal|long|short)\s+)*(?:edges?|sides?|ends?|faces?|tabs?|holes?|ways?|directions?|times?|plates?|panels?|specimens?|coupons?|parts?|(?:load\s+)?cases?|one|of)\b(?!\s+(?:length|width|unit|mm|cm|inch(?:es)?|(?:milli|centi)?met(?:re|er)s?)\b))/;
/** a paper or a rule the number is taken from: "2 kN per the drawing", "per ASTM D3039" */
const PAPER = /^(?:(?:(?:the|our|my|your|this|that|their)\s+)?(?:(?!(?:unit|mm|cm|m|in|inch|ft|foot|met(?:re|er)|(?:milli|centi)met(?:re|er))\b)[a-z]+\s+)?(?:drawings?|spec(?:ification)?s?|plan|standard|report|sheet|table|figure|fig|notes?|instructions?|request|procedure|client|customer|email|test|method)\b(?!\s+(?:unit|mm|cm|m|in|inch|length|width)\b)|(?:astm|iso|en|din|sacma|mil)\b|usual\b|se\b)/;
const EACH_WHOLE = { test: (next: string) => WHOLE.test(next) || PAPER.test(next) };
const DIVIDES = /^\s*(?:\/|(?:per|for|on|in|at|of|over)?\s*\b(?:each|every)\b|\bper\b|\bfor\s+an?\b|\ban?\b(?=\s+(?:single\s+|running\s+|linear\s+)?[a-zµμ]))\s*/;
const QUALIFIES = /^(?:\(\s*|\[\s*)?(?:(?:linear|lineal|running|single|one|1)\s+(?=[a-z]))?/;

/** "each" by itself, not "for each" or "every": its "in" is the way the load acts ("push the left and right edges with 2 kN each in") */
const BARE_EACH = /^\s*each\s*$/;
/** an "in" that goes on into the plate is the way the load acts after any of them ("2 kN on each in to the plate") */
const INTO = /^in\s+(?:to|towards?)\s+(?:the|its|this)\s+(?:plate|panel|laminate|coupon|specimen|part|hole|middle|cent(?:re|er)|inside)\b/;
/** Whether the words after a load are an "each in" read as the way it acts, with no direction or sense named after it: the page says so in its
 * line, and asks where the rest of the sentence does not go with it. */
export const eachIn = (after: string): boolean => {
  const next = /^\s*(?:(?:for|on|at|per)\s+)?(?:each|every)\s+(in\b.*)/.exec(after)?.[1];
  return next !== undefined && !EACH_IN_WORD.test(next);
};

const word = (text: string): string | null => /^(?:[a-zµμ]+|°|%|"|#)/.exec(text)?.[0] ?? null;
const named = (table: Named, key: string | null): [number, string] | null => (key && Object.hasOwn(table, key) ? table[key] : null);
/** what a divider ("per", "/", "each") stands before: "one" whole thing that takes a share of its own ("per edge", "each in tension"), a
 * "unit" to read, or words that are "not clear" */
function dividedBy(divider: string, next: string): "one" | "unit" | "not clear" {
  if (EACH_WHOLE.test(next)) return "one";
  if (!/\b(?:each|every)\s*$/.test(divider)) return "unit";
  const by = word(next);
  if (by === "in") return EACH_IN_WORD.test(next) ? "one" : EACH_INCHES.test(next) ? "unit" : INTO.test(next) || (BARE_EACH.test(divider) && !EACH_IN_EITHER.test(next)) ? "one" : "not clear";
  return by === null || PLAIN_WORD.test(by) ? "one" : "unit";
}
/** a power written on a unit: "2", "^2", "²", "**2", " squared"; its length in the text, and its figure */
function powerOf(text: string): { power: number; length: number } {
  const m = /^(?:\s*(?:\^|\*\*)\s*\(?\s*([-−]?\s?\d+)\s*\)?|([²³¹⁻]+)|([-−]?\d+)(?![\d.])|\s*(squared|cubed)\b)/.exec(text);
  if (!m) return { power: 1, length: 0 };
  const raised = m[2] ? [...m[2]].map((c) => (c === "⁻" ? "-" : RAISED[c])).join("") : m[4] ? (m[4] === "squared" ? "2" : "3") : (m[1] ?? m[3]).replace("−", "-").replace(/\s/g, "");
  return { power: Number(raised), length: m[0].length };
}
/** The words of a load given per length, whatever its unit says: "a line load of 40 N" is not a total of 40 N. */
const PER_LENGTH_SAID = /\b(?:line|running)[- ]?(?:loads?|loading|forces?)\b|\bline(?:ar|al|i)[a-z]*\b|\b(?:force|load)s?[- ]per[- ](?:unit[- ](?:of[- ])?)?(?:length|width)\b|\bper[- ](?:unit[- ](?:of[- ])?)?(?:length|width)\b|\bn_?(?:x|y|xy)\b/;
/** "linear" and "line" where they are of the analysis or of the way a load acts, not of its length */
const NO_LINE = /\blinear(?:ly)?[- ](?:elastic\w*|static\w*|analys[a-z]+|material|solve[a-z]*|solution|run|step|problem|model|buckling|perturbation)\b|\bin[- ]line\b|\blines?\s+of\s+(?:action|force)\b|\bcent(?:re|er)[- ]?line\b|\bin\s+(?:a\s+)?(?:straight\s+)?line\s+with\b/g;
/** Whether the words around a force give it per length without saying so in its unit: by a name ("a line load"), by a length left in them, or
 * by a "per" that is not of a whole edge ("2 kN, per cm", "for each cm, 2 kN", "2 kN to the cm"). However it is joined, the force is not
 * plainly a total, so it is asked about. `rest` is the clause without its numbers and their units. */
export const perLengthSaid = (rest: string): boolean => PER_LENGTH_SAID.test(rest.replace(NO_LINE, " "))
  || /\b(?:mm|cm|m|(?:milli|centi)?met(?:re|er)s?|inch(?:es)?|ft|foot|feet|yards?)\b/.test(rest)
  || [...rest.matchAll(/\bper\b|\//g)].some((m) => !EACH_WHOLE.test(rest.slice(m.index! + m[0].length).trimStart()));

const PART_WORDS = "edge edges side sides end ends tab tabs hole holes face surface plate panel perimeter boundary whole entire full straight".split(" ");
/** What names a number before its "of", past the direction or the edge said between: the "force" of "a force in the x direction of 500 N". */
const NAMED_BEFORE = /([a-z]+)\s+(?:(?:in|on|along|at|to|over|across)\s+(?:(?:the|its|this|that|x|y|z|left|right|top|bottom|upper|lower|loaded|free|whole|horizontal|vertical|tension|compression|shear|directions?|axis|sense|edges?|sides?|ends?|tabs?|hole|face)\s+)+)?of\s*(?:about\s+)?$/;
const LOAD = "(?:loads?|loading|forces?|tension|compression|pull|push|shear|thrust)", EACH_OF = "(?:nodes?|elements?|ply|plies|layers?|lamina[e]?|fib(?:re|er)s?|tows?|bolts?|fasteners?|rivets?)";
/** The words that hint a number is given for each part of a length or for each of many things, not once for the whole region. "Total" settles
 * the first kind ("a total running load of 2 kN"), and not the second ("2 kN in total at every node"). */
const BY_LENGTH = new RegExp(String.raw`\blines?\b|\b(?:running|unit|specific)\s+${LOAD}\b|\brunning\s*$|\bsmeared\b|\bintensit(?:y|ies)\b|(?<!\b(?:mesh|material|element|grid)\s)\bdensit(?:y|ies)\b|\bflux(?:es)?\b`
  + String.raw`|\b${LOAD}\s+flow\b|\bflow\s+of\b|(?<!\bin\s)\btractions?\b|\b(?:stress|force|load|membrane)\s+resultants?\b|\blength-?wise[- ]distributed\b|\bp\.?\s?u\.?\s?l\b`);
const TIMES_LENGTH = /(?:\b(?:times|multiplied\s+by|for|by|x)|×|\*)\s*(?:(?:the|its)\s+(?:(?:own|edge|edge's|whole|full|total)\s+)*)?(?:length|width|height)\b(?!\s+of\s+(?:the\s+)?(?:test|run|step|analysis))/;
const FOR_EACH = new RegExp(String.raw`\b(?:each|every|per|all|any)\s+(?:of\s+)?(?:(?!and\b|on\b|with\b)[a-z]+\s+){0,2}?${EACH_OF}\b|\b${EACH_OF}\s+by\s+${EACH_OF}\b|\bnodal\b`);
/** The words beside a force that leave it not plainly the total on its region, or null: a hint of a length or of a share of many. `rest` is the
 * clause without its numbers and their units, `before` and `after` what stands on each side of the number. A word with no such hint is read:
 * "net", "until failure", "a load P of 2 kN" (solver review of 354ba99: what reads right as a plain total stays that). */
export function notPlainlyTotal(rest: string, before: string, after: string): string | null {
  const plainly = rest.replace(NO_LINE, " ");
  const many = FOR_EACH.exec(plainly) ?? TIMES_LENGTH.exec(plainly);
  if (many) return many[0].trim();
  if (/\b(?:total|altogether|overall)\b/.test(rest)) return null;
  const noun = NAMED_BEFORE.exec(before)?.[1];
  if (noun && /^(?:distributions?|gradient|rate|profile|unit)$/.test(noun)) return noun;
  if (/^\s*-?\s*(?:running|specific)\b(?!\s+(?:the|a|this|test|tests)\b)/.test(after)) return /[a-z]+/.exec(after)![0];
  return BY_LENGTH.exec(plainly)?.[0].trim() ?? null;
}
/** What says a part of a region, or a change along it, whatever the unit (VR-499): the same words as the API's `_PLACE` (`plate_words.py`). A
 * total leaves out those that say its size, its time or its line as well: first, last, maximum, peak, between, centrally, "near failure". */
const PART = new RegExp(String.raw`\b(?:half|halves|halfway|thirds?|quarters?|partly|partial|partially|partway|portions?|segments?|strips?|stretch\s+of|bits?\s+of|patch|corners?|except|excluding|locally|localised|localized`
  + String.raw`|(?:near|close\s+to|next\s+to|adjacent|beside)\b(?!\s+(?:to\s+)?(?:the\s+|its\s+)?(?:failure|failing|limit|ultimate|yield|breaking|buckling|zero|maximum|max|end\s+of\s+(?:the\s+)?(?:test|step|analysis|run)))`
  + String.raw`|mid(?!-?plane\b)-?\w*|varying|varies|vary|taper\w*|triangular\w*|trapezoid\w*|linearly(?!\s+elastic)|parabolic\w*|sin(?:e|usoid\w*)|rising|rises|falling|falls|decreas\w+|drop(?:s|ping)|fad(?:es|ing)|grow(?:s|ing)|dying|dies|increasing|increases|peaking|peaks|alternate|intervals?|widest|narrowest`
  + String.raw`|(?:below|above|beyond)\s+(?:the|its)\s+(?!(?:failure|limit|ultimate|yield|buckling|design|allowable|load)\b)|up\s+to\s+the\s+(?!(?:failure|limit|ultimate|yield|buckling|design|allowable|load|end|point|moment)\b))`
  + String.raw`|\b(?:the|a|its|one|this)\s+(?:(?:upper|lower|top|bottom|left|right|middle|first|last|small|short|centre|center)\s+)+(?:part|region|zone|area|section|length|inch|mm|cm|corner)\b|\bparts?\s+of\s+(?:it|its|the\s+(?:\w+\s+)?(?:edge|side|end|hole|tab|face))\b`
  + String.raw`|\b(?:middle|cent(?:re|er))\b(?!\s+(?:plane|line|hole|tab))|\bat\s+(?:one|its|the|either|an?)\s+(?:(?:upper|lower|top|bottom|far|near)\s+)?end\b(?!\s+of\s+(?:the\s+)?(?:test|step|analysis|run))`);
const NAMES_A_PLACE = /\b(?:middle|cent(?:re|er|ral)|first|last|near|upper|lower)\s+(?:(?:round|circular|open|small|large)\s+)*(?:holes?|tabs?)\b|\bholes?\s+(?:is\s+)?(?:at|in|through)\s+(?:its|the)\s+(?:exact\s+)?(?:cent(?:re|er)|middle)\b(?:\s+of\s+(?:it|(?:the\s+)?\w+))?|\b(?:away\s+)?from\s+the\s+(?:middle|cent(?:re|er))\b/g;
/** The words that put a total on part of its region or make it change along it, or null. */
export const partOfRegion = (rest: string): string | null => PART.exec(rest.replace(NAMES_A_PLACE, " ").replace(NO_LINE, " ").replace(A_WHOLE_END, " "))?.[0].trim() ?? null;
/** "at the top end" is the plate's top edge, whole; "at its upper end" is a part of the edge named beside it */
const A_WHOLE_END = /\b(?:at|on|from)\s+(?:the|its)\s+(?:left|right|top|bottom)\s+end\b/g;
/** A sine's words, which say how a pressure is spread and not where: "half-sine", "its peak at the middle" */
const SINE_SHAPE = /\b(?:double\s+)?(?:half[- ])?sin(?:e|es|usoid|usoidal|usoidally)\b|\b(?:at|in)\s+(?:the|its)\s+(?:very\s+)?(?:middle|cent(?:re|er))\b|\bpeak(?:s|ing)?\b/g;
/** An amount in words is no part of a region: "half a turn" */
const HALF_A_UNIT = /\b(?:half|quarter)\s+(?:an?|of\s+an?)\s+(?:mm|millimet(?:re|er)|cm|centimet(?:re|er)|inch|degree|turn)\b/g;
/** The same for a pressure, a move, a turn or a hold, which the page also puts on the whole of a region (VR-558). `sine` where the clause
 * says the pressure is spread as one. */
export const partHeldOrPressed = (clause: string, sine = false): string | null => {
  const own = sine ? clause.replace(SINE_FALLS, " ").replace(SINE_SHAPE, " ") : clause;
  // what is asked of the result says no place of the load: "..., and find the deflection at the centre"
  const said = own.replace(HALF_A_UNIT, " ").replace(A_RESULT, " ").replace(A_CUTOUT, " ").split(WHAT_IS_ASKED)[0].replace(/\bin\s+place\s+of\b/g, " ");
  return partOfRegion(said.replace(/\b(?:strips?|patch)\b/g, " ")) ?? [OF_REGION, SOME_OF_REGION, A_PLACE].map((words) => words.exec(said)?.[0].trim()).find(Boolean) ?? null;
};
const A_RESULT = new RegExp("\\b(?:cent(?:re|er)|central|middle|mid-?span|mid-?point|corner|local)\\s+(?:of\\s+\\w+\\s+)?(?:deflections?|displacements?|stress(?:es)?|strains?|moves?|movement|bends?|margins?|fail(?:s|ure)?|sag(?:s|ging)?|factors?)\\b|\\b(?:deflections?|displacements?|stress(?:es)?|strains?|moves?|movement|bends?|margins?|fail(?:s|ure)?|sag(?:s|ging)?|factors?)\\s+(?:(?:at|in|of|near|beside|next\\s+to)\\s+)+(?:(?:the|its|a)\\s+)?(?:(?!and\\b|with\\b)[\\w'-]+\\s+){0,2}?(?:cent(?:re|er)|middle|corners?|mid-?\\w+)\\b", "g");
const A_CUTOUT = new RegExp("\\b(?:cent(?:re|er)|central|middle)\\s+(?:cut-?outs?|openings?|notch(?:es)?)\\b|\\b(?:cut-?outs?|openings?)\\s+(?:is\\s+)?(?:at|in)\\s+(?:its|the)\\s+(?:cent(?:re|er)|middle)\\b", "g");
export const WHAT_IS_ASKED = new RegExp("(?::\\s|\\?|\\b(?:find|finds|how|what|which|where\\s+(?:is|are|do|does|will)|report|tell|tells|plot|calculate|compute|show|give\\s+me|check)\\b)");
const SINE_FALLS = new RegExp("\\b(?:falling|varying|varies|falls|dying(?:\\s+away)?|dies|drops?|dropping|vanish(?:es|ing))\\b|\\bto\\s+(?:zero|nothing)\\b", "g");
/** Any word that stands before "of the left edge" and is not the whole, the edge's length or the load itself: "a sliver of the left edge". The
 * API's `_PART_OF`, `_SOME_OF` and `_A_PLACE` (`plate_words.py`) are the same. */
const OF_REGION = new RegExp("(?<![\\w-])(?!(?:whole|entire|all|full|both|each|every|any|one|length|width|height|extent|surface|area|perimeter|boundary|edges?|sides?|faces?|tabs?|pressure|suction|load|loads|force|value|move|movement|displacement|travel|rotation|turn|angle|hold|support|clamp|clamping|fixing|restraint|condition|conditions|instead|because|out|top|normal|direction|inside|outside)\\s+of\\b)[\\w%-]+\\s+of\\s+(?:(?:the|its|this|that|each|both)\\s+)?(?:(?:left|right|top|bottom|upper|lower|loaded|same|plate's|whole)(?:[- ]hand)?\\s+)*(?:edges?|sides?|faces?|surface|tabs?)\\b");
const SOME_OF_REGION = new RegExp("\\b(?:\\d[\\d.,]*\\s*(?:%|percent|mm|cm|m|in|inch(?:es)?)|(?:one|either|a|an|central|centre|center|outer|inner|small|short|upper|lower|top|bottom))\\s+(?:(?:small|short|long|central|inner|outer|round|square)\\s+)*(?:length|width|height|area|surface|end|side|extent|top|normal|inside|outside)?\\s*of\\s+(?:(?:the|its|this|that)\\s+)?(?:(?:left|right|top|bottom|upper|lower)(?:[- ]hand)?\\s+)*(?:edges?|sides?|faces?|surface|tabs?|holes?)\\b");
const A_PLACE = new RegExp("\\b(?:at|on|onto|over|in|to|along|across|within|of|through)\\s+(?:an?|one|two|three|some|several|few|the|its|only)\\s+(?:(?!whole\\b|entire\\b|full\\b|edges?\\b|sides?\\b|face\\b|plate\\b|and\\b|with\\b)[\\w-]+\\s+){0,2}?(?:points?|spots?|places?|dots?|islands?|blobs?|footprints?|circles?|discs?|disks?|rings?|squares?|rectangles?|bands?|stripes?|strips?|patch(?:es)?|zones?|regions?|areas?)\\b(?!\\s+of\\s+(?:its|the)\\s+(?:move|force|load|pressure|hold)\\b)|\\b(?:locally|localised|localized|central(?:ly)?(?!\\s+(?:hole|cut|opening|deflection))|hydrostatic\\w*|non-?uniform\\w*|uneven\\w*|gradient|graded|wedge\\w*|bilinear\\w*)\\b|\\b(?:around|round)\\s+(?:the|its)\\s+(?:rim|holes?|corners?)\\b|\\b(?:at|in|by|on)\\s+(?:one|two|three|its\\s+two|both\\s+its|some|several|a\\s+few)\\s+(?:(?:upper|lower|top|bottom|far|near)\\s+)?(?:ends?|sides?)\\b(?!\\s+of\\s+the\\s+(?:plate|panel|laminate|coupon|specimen))|\\b(?:to|at|is|and)\\s+(?:zero|nothing|nil|none|0)\\s+(?:at|on|near|by|along)\\b|\\b(?:zero|nothing|nil)\\s+(?:at|on|near|along)\\s+(?:the|its|one)\\b|\\bto\\s+(?:zero|nothing|nil)\\b");
/** What an engineer says of a hold, a move, a turn or a pressure that leaves it on the whole of its region. A word that is not here is asked about.
 * The API's `_HELD_WORDS` (`plate_words.py`) is the same list; `tests/fixtures/plate-held-words.json` holds the two together. */
export const HELD_WORDS = new Set(("a about access according across act acting action acts actuator add added adding adn after again against air all allowable along already also altogether aluminium aluminum amount an analysis and another anti-clockwise "
  + "anticlockwise apiece applied applies apply applying approx approximately aramid are around as at away axes axial axially axis bay bc bcs be bear bearing bears because been before being bending biaxial biaxially both boundary built "
  + "built-in but by c cad calculated can can't cannot cantilever cantilevered carbon carried carries carry carrying case cases caused cf cf1 cf2 cf3 change check cheers clamp clamped clamping clamps cload clockwise coming completely "
  + "composite compress compressed compresses compression compressive condition conditions constant constantly constrain constrained constrains constraint constraints counter-clockwise counterclockwise coupon cover current cyclic dead "
  + "deck deep default degree degrees design diameter direct direction directional directions displace displaced displacement displacements displaces displacing distributed distribution do does dof dofs door double down downward "
  + "downwards drawing drawn due during each edge edges edgewise eg elastic else encastre encastred end ends entire epoxy equal equalling equally equals equivalently estimated even evenly every everywhere exact exactly example exert "
  + "exerted experience experiences external externally f fabric face factored fail fails failure far-field farfield fatigue feel feels fiber fibers fibre fibres field file final finally find firmly first fix fixed fixes fixing fixity "
  + "flat floor following for force forces four frame frames free freedom freely from full fully fuselage fx fy fz gently geometry get gets give given gives glass glass-epoxy go goes going gotten gradual gradually graphite gross had "
  + "half-sine hand has hatch have height held here high hinge hinged hold holding holds hole holes homework horizontal horizontally hte i ie if impose imposed in increase increased initially inplane inside instead into introduce "
  + "introduced inward inwards is ish it its itself just k keep keeping keeps kept kevlar knife known laid laminate last later lateral laterally lay layer layers lays leave leaves leftward leftwards length lengthwise let let's lets lid "
  + "lift lifting lifts like limit linear live load loaded loading loads lock locked locks long longitudinal longitudinally loose lower machine made magnitude make makes may measured measures measuring mechanical membrane metal minus "
  + "model moment monotonic monotonically move moved movement moves moving must my nad need needs negative net new next no nominal nominally normal normally not nothing now of off ok okay on once one onto opposite or other others our "
  + "out outside outward outwards over overall own panel parallel part perimeter permanent permanently perpendicular pin pinned pinning pins place placed plain plane plate please plies plus ply positive precisely preload press pressed "
  + "presses pressing pressure pressures pressurise pressurised pressurize pressurized prevent prevented prevents proof pull pulled pulling pulls pure push pushed pushes pushing put puts quasi quasi-isotropic quasi-static "
  + "quasi-statically quick quickly r1 r2 r3 radius ramped rate rated rather reaction receive receives rectangular reduce reduced remote remotely replace report required resist resists respectively rest restrain restrained restrains "
  + "restraint restraints rests resultant rib rightward rightwards rigid rigidly roller rollers room rotate rotated rotates rotating rotation rotations roughly round run running runs rx ry rz s said same say see sees sense senses "
  + "service set sets shall shared shear shell shift shifted shifts short should shown side sides simple simple-support simple-supports simply simply-supported since sine sinusoidal sinusoidally sit sits size sized sketch skin slid "
  + "slide slides sliding slip slipping slips slow slowly smoothly snow so solve spar spec specification specified specimen speed spread square squeeze squeezed stacked standard stated static statically steadily steady step steps stiff "
  + "stiffener still stop stopped stops straight strain strength stretch stretched subject subjected subjecting submit suction sudden suddenly sum support supported supporting supports surface symmetric tab tabs tail take taken takes "
  + "taking tape teh temperature temporarily tensile tension tensioned tensioning test tested than thank thanks that the their them themselves then there these they thick thickness thin this those three through thrust till tilt tilted "
  + "tilts time to today together tomorrow total totalling totals toward towards transfer transferred translate translated translates translation transmit transmitted transverse transversely travel travels try turn turned turning turns "
  + "twice twist twisted twists two u u1 u2 u3 ultimate under undergo undergoes underside unfactored uniaxial uniaxially unidirectional uniform uniformly unload until up upper upward upwards ur ur1 ur2 ur3 use used uses using usual ux "
  + "uy uz v vacuum value vertical vertically via w wall want was water way ways we web weigh weighs weight when where which while whole whose wide width widthwise will wind window wing with without withstand withstands work working "
  + "works worth would x y you your z ").trim().split(" "));
const HELD_VERBS = {
  hold: /\b(?:clamp\w*|fix(?:e[ds]|ing)?|pin(?:s|ned|ning)?|hing\w+|roller\w*|encastre\w*|built[- ]in|cantilever\w*|restrain\w*|hold\w*|held|lock\w*|support\w*|simply|kept|rests?|sits?)\b/,
  stress: /\b(?:press\w*|suction|vacuum|load(?:ed|s)?|push\w*)\b/, length: /\b(?:mov\w+|displac\w+|shift\w*|slid\w*|translat\w+|push\w*|pull\w*|stretch\w*|impos\w+|travel\w*)\b/, angle: /\b(?:rotat\w+|turn\w*|twist\w*|tilt\w*)\b/,
};
export type HeldKind = keyof typeof HELD_VERBS;
const REGION_WORD = /\b(?:(?:left|right|top|bottom)\s+)?(?:edges?|sides?|face|surface|tabs?|holes?)\b/;
const A_BODY = "(?:plate|laminate|panel|coupon|specimen)";
/** the phrases of a clause that say no place of the hold or the load: a middle asked of or drilled, whole edges, a whole side, the plate by a name of its own */
const NO_PLACE = [
  new RegExp(String.raw`\b(?:at|in|on|near|around|by|next\s+to|along)\s+(?:(?:its|the|each|every)\s+)?(?:(?:cent(?:re|er)|middle|mid-?span)(?:\s*-?line)?|holes?(?:'s)?(?:\s+edge)?|edge\s+of\s+the\s+hole|fib(?:re|er)s?|ply|plies|layers?|[xyz])\b(?:\s+of\s+the\s+${A_BODY}\b)?`, "g"),
  /\b(?:the\s+)?(?:left|right|top|bottom)(?:\s+(?:and|or)\s+(?:left|right|top|bottom))*(?:[-\s]*hand)?\s+(?:edges?|sides?|ends?)\b|\bedge-(?:left|right|top|bottom)\b|\b(?:along|on|at)\s+(?:all|both)\s+(?:the\s+)?(?:two\s+|four\s+)?(?:edges|sides|ends)\b|\b(?:at|on)\s+(?:the\s+)?(?:left|right|top|bottom)\b(?=\W*$|\s+(?:and|or)\b)|\b(?:left|right|top|bottom)(?:\s+(?:and|or)\s+(?:left|right|top|bottom))?\s+(?:ones?\s+)?(?=(?:is\s+|are\s+)?(?:held|clamped|fixed|pinned|free|supported)\b)/g,
  new RegExp(String.raw`\b(?:on|from|at|to)\s+(?:its|the)\s+(?:outer|inner|upper|lower|top|bottom|front|back)\s+(?:side|face|surface|skin)\b|\bof\s+(?:the|a|an|my|our)\s+(?:[\w-]+\s+){1,2}${A_BODY}\b|\bstraight\s+line\b|\bonly\s+(?:in|along)\s+[xyz]\b|\b(?:in|along)\s+[xyz](?:\s*(?:,|and)\s*[xyz])*\s+only\b|\b[xyz]\s+only\b|\bout[- ]of[- ]plane\s+only\b|\b(?:left|right|top|bottom)\s+grips?\b|\bfrom\s+the\s+(?:middle|cent(?:re|er))\b|\b(?:edge|tab)-(?:left|right|top|bottom)\b|\bover\s+(?:the|its)\s+(?:whole|entire|full)\s+area\b`, "g"),
];
const AT_A_SIDE = /\b(?:at|near|towards?)\s+(?:the|its)\s+(?:left|right|top|bottom)\b(?!\s+(?:edge|side|tab|hand|end))/;
const ALONG_FROM = /\b(?:up\s+to|at\s+most|at\s+least|no\s+more\s+than)\s*(?:$|\d)|\b(?:ring|circle|disc|disk|square|stripe|band)s?\s+of\s+(?:pressure|load|suction)\b|\bhere\s+and\s+there\b|\bin\s+(?:places|spots|patches)\b|\bwhere\s+(?:the|its)\s+\w+\s+(?:is|are)\b|\b(?:one|two|three|four|five|six|a\s+few|several)\s+(?:pins|rollers|supports|clamps|hinges)\b|\bnot\s+(?:all|the\s+whole)\b|\b(?:to|on|at)\s+(?:the\s+)?(?:left|right|top|bottom)\s+of\s+the\s+hole\b|\b(?:from|to|as\s+far\s+as|until|till|past|by|at|where)\s+(?:the|its|it)\s+(?:hole|clamp\w*|support|meets?)\b|\bit\s+(?:meets|joins|touches|ends|starts|stops)\b|\bother\s+than\b|\bside\s+(?:nearest|next|near|of|by)\b(?!\s+the\s+(?:plate|panel))/;
/** The first words of a clause that this does not know to leave a hold, a move, a turn or a pressure on the whole of its region, or null. `rest` is
 * the clause without its numbers and their units, `side` says whether a word is a side with one slip ("rigth"). */
export function notWholeRegion(rest: string, kind: HeldKind, side: (word: string) => boolean): string | null {
  const from = ALONG_FROM.exec(rest) ?? (kind === "hold" ? null : AT_A_SIDE.exec(rest));
  if (from) return from[0].trim();
  const at = [HELD_VERBS[kind].exec(rest)?.index, REGION_WORD.exec(rest)?.index].filter((i) => i !== undefined);
  const words = [NO_PLACE[2], NO_PLACE[0], NO_PLACE[1]].reduce((text, known) => text.replace(known, " "), at.length ? rest.slice(Math.min(...at)) : rest);
  const known = (word: string) => HELD_WORDS.has(word) || word.split(/[-']/).every((part) => HELD_WORDS.has(part)) || ["left", "right", "top", "bottom"].includes(word) || side(word);
  return (words.match(/[a-z]+(?:[-_'][a-z]+)*\d?/g) ?? []).find((word) => !known(word)) ?? null;
}
const NOT_WHOLE = new Set("only off from maximum max minimum min where while if left right top bottom".split(" "));
const LINE_WORDS = new Set([...PLAIN_WORDS.filter((w) => !NOT_WHOLE.has(w)), ...PART_WORDS, ..."left right top bottom apply applied add put set make give change increase reduce act acts carry carries carrying takes take pulled pushed press pressed loaded stretch compress compressed running line linear lineal lineic unit per length width distributed evenly along direction directions sense plane axis way ways opposite same new cf cf1 cf2 cf3 its their them they has have are be been by constant even n nx ny nxy these those equal equally straight plate's edge's s total altogether overall axially longitudinal longitudinally instead now".split(" ")]);
/** The words of a load per length that may mean anything but a load spread evenly over the whole edge ("near the corner", "except at the
 * ends"): every word of the clause this does not know. `rest` is the clause without its numbers and their units. */
export const notWholeEdge = (rest: string): string[] => (rest.match(/[a-z]+[0-9]?/g) ?? []).filter((w) => !LINE_WORDS.has(w));

/** the same words with the units that are two words, and those that lower case would read as another, written as one */
export const wholeUnits = (typed: string): string => typed
  .replace(/(\d\s*-?\s*)mN(?![A-Za-z])/g, "$1millinewton").replace(/(\d\s*-?\s*)MN(?![A-Za-z])/g, "$1meganewton").replace(/(\d\s*-?\s*)mPa(?![A-Za-z])/g, "$1millipascal")
  .replace(/(\d)_+(?=[A-Za-z])/g, "$1 ").replace(/_+(?=(?:per|each|every)(?:_|\b))/gi, " ").replace(/(?<![A-Za-z])(per|each|every)_+/gi, "$1 ")
  .replace(/\b(?:pounds?|lbs?)[- ]force\b/gi, "lbf").replace(/\b(?:kilograms?|kilogrammes?|kg)[- ]force\b/gi, "kgf").replace(/\bkilo[- ]newtons?\b/gi, "kilonewtons");

/** What stands after a number, `after` being the words from right behind it, in lower case; and how many letters of them were its unit. */
export function unitAfter(after: string): { read: UnitRead; length: number } {
  const lead = /^\s*(?:-(?=[a-z]))?\s*(?:[([]\s*(?=[a-zµμ°"%]))?/.exec(after)![0].length;
  const bracketed = /[([]/.test(after.slice(0, lead));
  let at = lead;
  const rest = () => after.slice(at);
  const end = (read: UnitRead) => { if (bracketed) at += /^\s*[)\]]?/.exec(rest())![0].length; return { read, length: at }; };
  const none = { read: { is: "none" } as UnitRead, length: 0 };
  /** the words from the number to the next clear end, as a unit this does not read */
  const unknown = (): { read: UnitRead; length: number } => {
    const more = /^(?:\s*(?:\/|\^|\*|·|\bper\b|\ba\b|\ban\b|\b(?:for|on)\s+(?:each|every)\b|\beach\b|\bevery\b)\s*(?:unit\s+|linear\s+|square\s+|sq\.?\s*)?[\d.]*\s*[a-zµμ°%²³]*\d*|[²³%\d]+)+/.exec(rest());
    at += more?.[0].length ?? 0;
    return { read: { is: "unknown", said: after.slice(0, at).trim().replace(/^-/, "").replace(/^[([]\s*/, "") }, length: at };
  };
  const first = word(rest());
  if (first === null) {
    return /^\s*(?:\/|\^)/.test(after) ? unknown() : none;
  }
  if (IN_THE_WAY.test(after)) return { read: { is: "none", inWord: true }, length: 0 };
  // "40 per mm", "40 a metre", "40 for each cm": a bare number over something. "500 per edge" and "500 each" are one share on each whole
  const over = DIVIDES.exec(after);
  if (over) return dividedBy(over[0], after.slice(over[0].length)) === "one" ? none
    : /^\s*(?:an?|on|in|at|of|over)\b/.test(over[0]) && !named(LENGTHS, word(after.slice(over[0].length))) ? none : unknown();
  at += first.length;

  const force = named(FORCES, first), stress = named(STRESSES, first), length = named(LENGTHS, first), angle = named(ANGLES, first);
  let read: UnitRead | null = null;
  if (Object.hasOwn(PER_LENGTHS, first)) {
    const [f, l] = PER_LENGTHS[first];
    read = { is: "per length", si: FORCES[f][0] / LENGTHS[l][0], label: `${FORCES[f][1]}/${LENGTHS[l][1]}`, force: { si: FORCES[f][0], label: FORCES[f][1] } };
  } else if (first === "nm" || first === "knm" || first === "nmm") {
    read = { is: "moment", si: first === "nm" ? 1 : first === "knm" ? 1e3 : 1e-3, label: first === "knm" ? "kN·m" : first === "nm" ? "N·m" : "N·mm" };
  } else if (force || length) {
    // joined to another unit: a force times a length is a moment, and times one over a length a load per length ("kN·cm^-1")
    const joined = /^(\s*[·.*×-]\s*|\s+)(?=[a-z])/.exec(rest());
    const other = joined && !(joined[0].trim() === "" && IN_THE_WAY.test(rest())) ? word(rest().slice(joined[0].length)) : null;
    const with_ = other ? named(force ? LENGTHS : FORCES, other) : null;
    if (joined && other && with_ && !(other === "in" && joined[0].trim() === "" && (!["lbf", "kip"].includes(force?.[1] ?? "") || !/^\s*(?:$|[,;.)])/.test(rest().slice(joined[0].length + 2))))) {
      const { power, length: used } = powerOf(rest().slice(joined[0].length + other.length));
      at += joined[0].length + other.length + used;
      if (power === 1) read = { is: "moment", si: (force ?? length)![0] * with_[0], label: `${(force ?? length)![1]}·${with_[1]}` };
      else if (force && power === -1) read = { is: "per length", si: force[0] / with_[0], label: `${force[1]}/${with_[1]}`, force: { si: force[0], label: force[1] } };
      else if (force && power === -2) read = { is: "stress", si: force[0] / with_[0] ** 2, label: `${force[1]}/${with_[1]}²` };
      else return unknown();
    } else if (force) read = { is: "force", si: force[0], label: force[1] };
    else read = { is: "length", si: length![0], label: length![1] };
  } else if (stress) read = { is: "stress", si: stress[0], label: stress[1] };
  else if (angle) read = { is: "angle", si: angle[0], label: angle[1] };
  else if (first === '"') read = { is: "length", si: INCH, label: "in" };
  if (!read) return PLAIN_WORD.test(first) ? none : unknown();

  // what divides it: over a length, over an area, or over something no load is given by
  if (read.is === "force") {
    const divided = DIVIDES.exec(rest());
    if (divided) {
      const base = at;
      at += divided[0].length;
      const by_ = dividedBy(divided[0], rest());
      if (by_ !== "unit") { at = base; return by_ === "one" ? end(read) : unknown(); }
      at += QUALIFIES.exec(rest())![0].length;
      const square = /^(?:square|sq\.?)\s*/.exec(rest());
      if (square) at += square[0].length;
      const by = word(rest()), over_ = named(LENGTHS, by);
      if (!over_) {
        if (/^\s*(?:an?|at|of|in|over)\b/.test(divided[0])) { at = base; return end(read); } // "2 kN at an angle", "2 kN a little"
        at = base;
        return unknown();
      }
      at += by!.length;
      const { power, length: used } = powerOf(rest());
      at += used;
      const over2 = square ? 2 * power : power;
      if (over2 === 1) read = { is: "per length", si: read.si / over_[0], label: `${read.label}/${over_[1]}`, force: { si: read.si, label: read.label } };
      else if (over2 === 2) read = { is: "stress", si: read.si / over_[0] ** 2, label: `${read.label}/${over_[1]}²` };
      else { at = base; return unknown(); }
      at += /^\s*\)/.exec(rest())?.[0].length ?? 0;
    }
  }
  // nothing may be left on it: "mm/m", "mm²", "MPa per mm", "N2" are other quantities
  const left = DIVIDES.exec(rest());
  if (/^(?:\s*[/^]|[²³\da-z%_])/.test(rest()) || (left && /per|\/|every|each/.test(left[0]) && dividedBy(left[0], rest().slice(left[0].length)) !== "one"
    && word(rest().slice(left[0].length)) !== null && !(read.is !== "force" && /^\s*(?:on|in|at|of|over)\b/.test(left[0])))) return unknown();
  return end(read);
}
