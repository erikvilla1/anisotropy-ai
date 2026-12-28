/** The case a question of a bonded joint names that is not the joint on the page ("what is the peak shear stress if the overlap is
 * doubled?"): the reader every page shares (`lib/named-case.ts`, ADR-0099 amendment 18), given what this joint was worked with.
 * ADR-0184 amendment 55. Pure: it reads words and computes no result. */
import { parseLayup } from "./studio-chat";
import { IS, LENGTH_MM, listed, namedCase, NUMBER_UNIT, same, type HeldSize, type OtherCase } from "./named-case";
import { JOINT_UNIT_LABELS, type JointTable } from "./joint";
import type { JointQuestion, JointSaid } from "./joint-chat";
import { unreadWords } from "./joint-words";
import { MIXED_WORDS_SOURCE, readNumber } from "./numbers";
import { shown } from "./repair";

const LBF = 4.4482216152605, LBF_IN = LBF / 25.4, PSI = 6.894757293168361e-3;
const LENGTHS: Record<string, number> = { ...LENGTH_MM, millimeter: 1, millimetre: 1, centimeters: 10, centimetres: 10, mil: 0.0254, mils: 0.0254, thou: 0.0254, "µm": 1e-3, um: 1e-3, micron: 1e-3, microns: 1e-3 };
const LOADS: Record<string, number> = { "n/mm": 1, "n/m": 1e-3, "kn/m": 1, "kn/mm": 1e3, "n/in": 1 / 25.4, "lb/in": LBF_IN, "lbf/in": LBF_IN, "lbs/in": LBF_IN, "lb/inch": LBF_IN, "lbf/inch": LBF_IN, ppi: LBF_IN, pli: LBF_IN, "kip/in": LBF_IN * 1e3, "kips/in": LBF_IN * 1e3 };
const TOTALS: Record<string, number> = { n: 1, kn: 1e3, lb: LBF, lbs: LBF, lbf: LBF, kip: LBF * 1e3, kips: LBF * 1e3 };
const STRESSES: Record<string, number> = { mpa: 1, "n/mm2": 1, "n/mm²": 1, gpa: 1e3, kpa: 1e-3, psi: PSI, ksi: PSI * 1e3, msi: PSI * 1e6 };
const PER_LENGTH = String.raw`(?:k?n\/m{1,2}|n\/in|lbf?s?\/in(?:ch)?|kips?\/in|pli|ppi)`;

/** The phrases with a number, or a word of change, that name no case of a joint: a place along the bond, a number the answer is compared with or
 * said back, a step by its number, the answer's own verdict. */
const PLAIN = [
  /\bdouble[\s-]*check\w*|\bwithout\s+(?:any\s+)?(?:permanent|lasting|plastic)\s+(?:deformation|set|strain|damage)\b/gi,
  /\b(?:get|got|find|found|come\s+to|came\s+to|arrive\s+at|read|reads|say|says|behind|derive|show)\s+(?:the\s+|that\s+|a\s+)?[-+−]?\d[\d.,]*\s*(?:n\/mm|lbf?\/in|mpa|[km]?si|mm)?(?![\w/])(?!\s*(?:%|overlap|lap|bond|steps?|thick|wide|long|adh|glue|plies|ply))/gi,
  /\d[\d.]*\s*(?:mm|cm|m|in|inch(?:es)?)\s+(?:(?:away|out|along|in)\s+)?(?:from|off|past|along|into)\b/gi,
  /\b[a-z]\s*=\s*[-−]?[\d.]+\s*(?:mm|cm|m|in|inch(?:es)?)?(?![\w/])(?:\s*(?:,\s*and|,|and|&)\s*[-−]?[\d.]+\s*(?:mm|cm|m|in|inch(?:es)?)?(?![\w/]))*(?!\s*(?:[kmg]?pa|[km]?si|psi|thick|wide|long|overlap)\b)/gi,
  /\b(?:step|ply|astm|d|mode)\s*(?:no\.?\s*|number\s+|#\s*)?\d+\b(?!\s*(?:mm|cm|in\b|%|°))/gi,
  /\b(?:above|over|more\s+than|greater\s+than|higher\s+than|exceed\w*|below|under|less\s+than|lower\s+than|at\s+least|at\s+most|reach(?:es)?)\s+[-+−]?\d[\d.,]*\s*(?:[kmg]?pa|[km]?si|psi|%)(?![\w/])/gi,
  // how far the answer goes, in the answer's own words: "without exceeding its limit", "if the adhesive yields, where?"
  /\bwithout\s+(?:it\s+|(?:the|any|either|its|an?)\s+(?:adhesives?|bond(?:line)?|glue|film|paste|joint|skin|adherends?|plates?|plies|ply|laminate|part)\s+)?(?:yield|fail|break|crack|exceed|go|pass|reach|leav|overload|overstress|damag|tear|peel)\w*/gi,
  /\b(?:if|when|once|after|before|as)\s+(?:it|this|that|(?:the|each|either|an?)\s+(?:adhesive|bond(?:line)?|glue|film|paste|joint|skin|adherend|plate|laminate|part|ply|load))\s+(?:does\s+|has\s+|is\s+|starts?\s+(?:to\s+)?)?(?:yield|fail|broken|break|crack|goes\s+(?:plastic|past)|exceed|pass|past|let)\w*/gi,
  /(?<!\b(?:at|under|with|for)\s+)(?:\bthe\s+(?:higher|lower|greater|larger|smaller|bigger)|\b(?:carr(?:y|ies)|takes?|transfers?|pass(?:es)?|holds?|bears?|stands?|gives?|has|see|sees)\s+(?:the\s+)?(?:any\s+)?(?:more|less|extra|higher|lower|greater|larger))\s+loads?\b(?!\s+(?:of|is|was|were)\b)/gi,
];
/** A load named, or a multiple of one, where the answer is a load itself or compares the one named; and a stress there, which the joint's own
 * reader of stresses has (`otherStress`, amendment 47). */
const LEVELS = [
  /\b(?:if\s+)?(?:the\s+)?(?:applied\s+|stated\s+)?loads?\s+(?:(?:is|was|were|are)\s+)?(?:doubled|tripled|halved)\b/gi,
  /(?:\b\d[\d.]*\s*(?:times|x|×)|\b(?:one|two|three|four|five)\s+times|\b(?:twice|half|double|triple|one\s+and\s+a\s+half\s+times))\s+(?:(?:the|that|its|my|this|our)\s+)?(?:(?:applied|stated|limit|proof|ultimate|design|present|current)\s+)?loads?\b/gi,
  /\b(?:with\s+)?(?:an?\s+)?(?:safety\s+factor|factor\s+of\s+safety|f\.?o\.?s\.?)\s*(?:of|=|is)?\s*\d[\d.]*|\b\d[\d.]*\s+(?:safety\s+factor|factor\s+of\s+safety)\b/gi,
  // the same with a half said in words, which the reader of levels reads whole (ADR-0099 amendment 21)
  new RegExp(String.raw`(?:${MIXED_WORDS_SOURCE}\s+times|\bhalf\s+again(?:\s+as\s+much)?)\s+(?:(?:the|that|its|my|this|our)\s+)?(?:(?:applied|stated|limit|proof|ultimate|design|present|current)\s+)?loads?\b`, "gi"),
  new RegExp(String.raw`\b(?:with\s+)?(?:an?\s+)?(?:safety\s+factor|factor\s+of\s+safety|f\.?o\.?s\.?)\s*(?:of|=|is)?\s*${MIXED_WORDS_SOURCE}|${MIXED_WORDS_SOURCE}\s+(?:safety\s+factor|factor\s+of\s+safety)\b`, "gi"),
  new RegExp(String.raw`(?<![\w.])[-+−]?\d[\d.,]*\s*(?:${PER_LENGTH}|k?n|lbf?s?|kips?)(?![\w/])`, "gi"),
  /\b(?:at|carry|take|hold|under|for)\s+\d[\d.,]*(?=\s*[?.!]*\s*$)/gi,
  /(?<!\b(?:modulus|strength|stiffness|[EG]\d{0,2})\b[^.?;,]{0,24})(?<![\w.])\d[\d.,]*\s*(?:[kmg]?pa|[km]si|psi|n\/mm(?:2|²|\^2))(?![\w/])(?!\s+(?:\w+\s+)?(?:modulus|strength|stiffness|adhesive|glue|paste|film))/gi,
];
/** The questions whose answer is a load, or is compared at the load named: a load in them names no other case. */
const AT_ANY_LOAD = new Set<JointQuestion>(["limit", "failure", "breaks", "design", "combined"]);
/** Of these the report gives each way its own load, or the same one both ways: a push is no other case. */
const EITHER_WAY = new Set<JointQuestion>(["limit", "failure", "breaks"]);
/** More or less of a length or a thickness, spoken of in a question of how the answer goes with it. */
const COMPARATIVES = /\b(?:with\s+(?:an?\s+)?)?(?:thicker|thinner|longer|shorter|stiffer|softer|increasing|reducing|raising|lowering|(?:bigger|larger|smaller|more|less|greater)\s+(?:overlap|adhesive|bond\s*-?\s*line))\b/gi;
/** "How does the peak change with ...": the answer over a range, not at another value. */
const GOES = /\b(?:how|does|do|will|would|which|as)\b[^?]*\b(?:chang|var|affect|effect|influenc|depend|matter|help|against|versus|go(?:es)?)\w*/i;
const AIR = /\b(?:hot|cold|wet|humid(?:ity)?|moist(?:ure)?|soaked|cryogenic|frozen|freezing|aged)\b(?!\s*(?:spot|zone))|\b(?:elevated|service|sub-?zero|different)\s+temperatures?\b/i;
const PUSH = new RegExp(String.raw`\b(?:in|under|with)\s+(?:a\s+)?(?:pure\s+)?compression\b|\bcompress(?:ed|ing|es)?\b|\bcompressive\s+load|\bpush\w*\b|(?<![\w\d.])[-−]\s*\d[\d.,]*\s*(?:${PER_LENGTH}|k?n)(?![\w/])`, "i");

/** A load that bends the joint by itself, where the bending the page works is the one its own pull makes. */
const BENT_BY = /\b(?:under|in|with|by)\s+(?:an?\s+)?(?:(?:pure|\w+-point|applied|added|external|extra)\s+)*(?:bending|peel(?:ing)?|cleavage)\s*(?:loads?|loading|forces?|tests?)?\s*(?=[?.!,;]|$)|\b(?:bending|peel(?:ing)?|cleavage)\s+(?:loads?|loading|forces?|tests?)\b|\b(?:applied|added|external|extra|additional)\s+(?:bending\s+)?moments?\b|\bmoments?\s+(?:is|was|were|are)\s+(?:also\s+)?(?:applied|added)\b|\bpeeled\b/i;
/** The words a question of the bending or the peel of this joint is made of. */
const OF_THE_BENDING = "peel peels peeling bending bend bends moment moments cleavage surface surfaces counted include includes included considered account taken upper lower";
const some = (values: (number | undefined)[]): number[] => [...new Set(values.filter((v): v is number => typeof v === "number"))];
const isDoubleLap = (joint: JointTable): boolean => joint.middle !== undefined && !joint.doubler;
const laid = (written: string): number[] | null => { const stack = parseLayup(written); return stack && (stack.symmetric ? [...stack.plies, ...[...stack.plies].reverse()] : stack.plies); };

/** The text with every size said back as the joint has it taken out, each with the "with a" or the "and" before it: what is left names no more than
 * the joint does not have. A value beside another size's name stays (amendment 56). */
function withoutRestated(text: string, sizes: HeldSize[]): string {
  let rest = text;
  for (const size of sizes) {
    const value = NUMBER_UNIT(size.units), lead = String.raw`(?:\b(?:with|and|of|for|at|over)\s+)?(?:\b(?:an?|the|its|each|both)\s+)?`;
    const own = (said: string, number: string, unit: string | undefined) =>
      ((unit || !size.own) && size.now.some((now) => same(now, readNumber(number) * (size.units[(unit ?? size.own).toLowerCase()] ?? 1))) ? " ".repeat(said.length) : said);
    rest = rest.replace(new RegExp(String.raw`${lead}\b(?:${size.noun})${IS}${value}`, "gi"), own).replace(new RegExp(String.raw`${lead}(?<![\w.])${value}[\s-]*(?:${size.after})`, "gi"), own);
  }
  return rest;
}

/** `sweep`: the question is how the answer goes with a length or a thickness, or why, so it may speak of more or less of one. */
export type JointReading = { asks?: JointQuestion; sweep?: boolean; /** the answer gives the peel, the moments and the parts' surface */ bending?: boolean };

/** `unread`: the words no question of this joint is made of, where the question names no case the reader can place (amendment 56). */
export type JointOtherCase = OtherCase & { unread?: string[] };
/** The case a question names that is not this joint, or null where it names none and every word of it was read. */
export function jointOtherCase(text: string, joint: JointTable, { asks, sweep = false, bending = false }: JointReading = {}): JointOtherCase | null {
  const labels = JOINT_UNIT_LABELS[joint.units], { adherends, steps, adhesives, applied = {}, temperature } = joint, sides = [adherends.load_in, adherends.load_out];
  const compared = asks !== undefined && AT_ANY_LOAD.has(asks), across = sweep || (asks === "bondline" && GOES.test(text));
  /** A size in one unit, or in each of its own (`[value, unit]`), its bare number read in `unit`. */
  const size = (name: string, noun: string, after: string, held: (number | [number, string])[], unit: string, table: Record<string, number>, more: Partial<HeldSize> = {}): HeldSize => {
    const now = held.map((v): [number, string] => (typeof v === "number" ? [v, unit] : v));
    return { name, noun, after, units: table, own: unit, now: now.map(([v, u]) => Math.abs(v) * (table[u.toLowerCase()] ?? 1)), ...(unit ? { bare: /^\D/ } : {}),
      words: now.length === 1 ? `${name} of ${shown(Math.abs(now[0][0]))}${now[0][1] ? ` ${now[0][1]}` : ""}` : null, ...more };
  };
  const length = (name: string, noun: string, after: string, held: number[], more?: Partial<HeldSize>) => size(name, noun, after, held, labels.length, LENGTHS, more);
  const lengths = some(steps.map((s) => s.length)), total = steps.reduce((sum, s) => sum + (s.length ?? NaN), 0), whole = Number.isNaN(total) ? [] : [total];
  const thicknesses = some(steps.flatMap((s) => [s.load_in_thickness, s.load_out_thickness])), glue = some([...adhesives.map((a) => a.thickness), joint.bondline?.from, joint.bondline?.to]);
  const stiff = [...some(adhesives.map((a) => a.shear_modulus)).map((v): [number, string] => [v, labels.stress]),
    ...some([...sides.flatMap((s) => [s.modulus, s.shear_modulus, s.transverse_shear_modulus, s.E1, s.E2, s.G12]),
      ...steps.flatMap((s) => [s.load_in_modulus, s.load_out_modulus, s.load_in_shear_modulus, s.load_out_shear_modulus, s.load_in_transverse_shear_modulus, s.load_out_transverse_shear_modulus])]).map((v): [number, string] => [v, labels.modulus])];
  const strong = some([...adhesives.map((a) => a.shear_strength), ...sides.flatMap((s) => [s.tension_strength, s.compression_strength, s.F1t, s.F1c, s.F2t, s.F2c, s.F6])]);
  const strains = some(adhesives.flatMap((a) => [a.plastic_strain, a.design_strain])), pulls = some([applied.load, applied.shear]);
  const degrees = temperature ? some([temperature.change, temperature.cure, temperature.service, temperature.cure !== undefined && temperature.service !== undefined ? temperature.service - temperature.cure : undefined]) : [];
  const BOND = String.raw`(?:bond|glue)\s*-?\s*(?:lines?|layer)`, ADHESIVE = String.raw`(?:${BOND}|adhesive(?:\s+(?:layer|film|paste))?|film|paste|glue)`, LAP = String.raw`(?:overlap|lap(?!\s+joint)|bond(?:ed)?\s+(?:length|area)|doubler)`;
  const PLATE = String.raw`(?:adherends?|plates?|sheets?|skins?|straps?|doublers?|laminates?|parts?|panels?)`;
  const F = labels.length === "in";
  const held: HeldSize[] = [
    length("a step length", String.raw`step(?:'s)?\s+(?:lengths?|size)|length\s+of\s+(?:each\s+|the\s+|a\s+|every\s+)?steps?|(?:each|every)\s+step|all\s+(?:the\s+)?steps|steps(?=\s+(?:of|are|is|were)\s+\d[\d.]*\s*(?:mm|cm|in))`,
      String.raw`(?:long\s+)?(?:steps?|(?:a|per|each|every)\s+step)\b`, lengths),
    length("an overlap", String.raw`${LAP}(?:'s)?(?:\s+length)?|length\s+of\s+the\s+(?:over)?(?:lap|bond)|(?:over)?lap(?:ped|ping)?\s+(?:by|over)`, String.raw`(?:long\s+|of\s+)?(?:${LAP}|long\b)`, steps.length === 1 ? lengths : [...whole, ...lengths],
      { words: whole.length ? `an overlap of ${shown(total)} ${labels.length}` : null }),
    size("a step count", String.raw`number\s+of\s+steps|step\s+count`, String.raw`(?:equal\s+)?steps?\b`, [steps.length], "", {}, { words: steps.length === 1 ? "one step" : `${steps.length} steps` }),
    length("a bondline thickness", String.raw`${ADHESIVE}(?:'s)?(?:\s+thickness)?|thickness\s+of\s+the\s+(?:adhesive|bond\w*|glue|film|paste)`, String.raw`(?:thick(?:ness)?\s+)?(?:of\s+)?(?:the\s+)?(?:${BOND}|adhesive(?!'s|\s+(?:shear|peel|modulus|strength))|film|paste|glue)`, glue,
      { words: adhesives.length === 1 && adhesives[0].thickness !== undefined ? `a bondline of ${shown(adhesives[0].thickness)} ${labels.length}` : null }),
    length("a thickness", String.raw`${PLATE}(?:'s)?\s+thickness(?:es)?|thickness(?:es)?(?:\s+of\s+(?:the|each|both)\s+${PLATE})?|${PLATE}(?=\s+(?:of|are|is|were)\s+\d[\d.]*\s*(?:mm|cm|in)\b)`, String.raw`(?:thick(?:ness)?|gauge)\b|${PLATE}\b`, [...thicknesses, ...glue], { words: null }),
    length("a width", "width", String.raw`wide\b|width\b`, some([applied.width])),
    length("a ply thickness", String.raw`ply\s+thickness`, String.raw`(?:thick\s+)?pl(?:y|ies)`, some(sides.map((s) => s.ply_thickness))),
    size("a modulus", String.raw`(?:(?:shear|young's|elastic|tensile)\s+)?modulus|stiffness|\b[EG]\b(?!\w)`, String.raw`(?:(?:adhesive|shear|young's|elastic|tensile)\s+)*(?:modulus|stiffness)`, stiff, labels.stress, STRESSES, { words: null }),
    size("a strength", String.raw`strength(?:\s+in\s+\w+)?|allowable(?:\s+stress)?|yield(?:\s+stress)?`, String.raw`(?:(?:adhesive|shear|tensile|tension|compressive|compression|yield)\s+)*(?:strength|allowable)`, strong, labels.stress, STRESSES, { words: null }),
    size("a shear strain", String.raw`(?:plastic|shear|design|allowable|failure)?\s*strain`, String.raw`(?:(?:plastic|shear|design|allowable)\s+)*strain`, strains, "", { "%": 0.01, percent: 0.01 }, { words: null, bare: /^/ }),
    ...(degrees.length ? [size("a temperature", String.raw`temperature(?:\s+change)?|cure[sd]?|service|cool\w*|heat\w*`, String.raw`(?:temperature|change|cure|service|cool\w*|drop)`, degrees, F ? "°F" : "°C",
      F ? { "°f": 1, "degrees f": 1, "deg f": 1, f: 1 } : { "°c": 1, "degrees c": 1, "deg c": 1, c: 1 }, { alone: true, words: null })] : []),
    ...(compared ? [] : [size("a load", String.raw`(?:applied\s+|stated\s+)?(?:load(?:ing)?|pull|tension|force)`, String.raw`(?:load|pull|tension|force)`, pulls, labels.load, LOADS, { alone: true }),
      size("a load", String.raw`(?:applied\s+|stated\s+|total\s+)?(?:load(?:ing)?|pull|tension|force)`, String.raw`(?:load|pull|tension|force)`,
        applied.width === undefined ? [] : pulls.map((v): [number, string] => [Math.abs(v) * (LOADS[labels.load.toLowerCase()] ?? 1) * applied.width! * LENGTHS[labels.length], "N"]), "N", TOTALS, { alone: true, words: null })]),
  ];
  const layup = (side: "load_in" | "load_out"): number[][] => [adherends[side].layup, ...steps.map((s) => s[`${side}_layup`])].flatMap((l) => { const plies = typeof l === "string" ? laid(l) : l ?? null; return plies ? [plies] : []; });
  const layups = [...layup("load_in"), ...layup("load_out")], angles = [...new Set(layups.flat().map(Math.abs))], counts = [...new Set(layups.map((l) => l.length))];
  const names = [...sides.map((s) => s.name), ...sides.map((s) => s.library), ...adhesives.map((a) => a.name)].filter((n): n is string => !!n?.trim());
  // "with a film adhesive", of a joint that has one, is the joint's own
  const own = names.flatMap((n) => [n, n.replace(/\s*\(typical values\)$/, "")]).map((n) => new RegExp(String.raw`\bwith\s+an?\s+${n.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+")}(?!\w)`, "gi"));
  const shares = some(adhesives.map((a) => a.design_share));
  const load = applied.load, pulled = load !== undefined && load > 0, pushed = load !== undefined && load < 0;
  const parts = names.join(" ");
  const lap: HeldSize[] = [length("an overlap", "stepped by", String.raw`(?:(?:stepped|single|double)\s+)*lap(?:\s+joint)?\b`, whole),
    size("a modulus", PLATE, String.raw`${PLATE}\b`, stiff, labels.stress, STRESSES, { words: null })]; // "two plates of 60 GPa"
  const count = lengths.length === 1 ? text.replace(new RegExp(String.raw`(?<![\w.])${steps.length}\s+(?:equal\s+)?(?=steps\s+(?:of|are|each)\b)`, "gi"), "") : text; // "4 steps of 8 mm": the two are one size
  const said = withoutRestated(own.reduce((t, name) => t.replace(name, (words) => words.replace(/\ban?\b/i, "the")), count), [...held, ...lap]);
  let left = ""; // the question with every value and phrase the reader placed taken out
  const other = namedCase(across ? said.replace(COMPARATIVES, (word) => `·${" ".repeat(word.length - 1)}`) : said, {
    sizes: held, layups, layupWords: null, plies: laid, material: () => null, materialWords: null, loads: null, fails: false,
    also: (rest, put) => {
      left = rest;
      const air = AIR.exec(rest);
      if (air && !(temperature && asks === "temperature")) put(/temperature/i.test(air[0]) ? "another temperature" : "hot, cold or wet air", null, null);
      if (!(asks !== undefined && EITHER_WAY.has(asks))) {
        if (!pushed && pulled && PUSH.test(rest)) put("a push", "a pull", null);
        if (pushed && /\bin\s+tension\b|\bpull(?:ed|ing)?\b/i.test(rest)) put("a pull", "a push", null);
      }
      const now = joint.doubler ? "a doubler" : isDoubleLap(joint) ? "a double lap" : "a single lap", kind = (name: string) => put(name, now, null);
      if (!joint.middle && /\bdouble[\s-]+(?:lap|strap|shear|sided)\b|\b(?:two|2)\s+(?:straps|doublers)\b|\b(?:on|bonded\s+(?:on\s+|to\s+)?)\s*both\s+(?:sides|faces)\b/i.test(rest)) kind("a double lap");
      if (joint.middle && /\bsingle[\s-]+(?:lap|strap|shear|sided)\b|\b(?:on\s+)?(?:only\s+)?one\s+(?:side|face)\s+only\b/i.test(rest)) kind("a single lap");
      if (steps.length > 1 && /\bsingle\s+step\b|\bone\s+(?:long|step)\b/i.test(rest)) put("a single step", `${steps.length} steps`, null);
      if (steps.length === 1 && /\bstepped\b/i.test(rest)) kind("a stepped lap");
      if (/\b(?:scarf(?:ed)?|butt\s+joint|tapered?|chamfer\w*)\b/i.test(rest) && !/scarf|taper/i.test(parts)) kind("another shape of joint");
      if (/\b(?:bolts?|bolted|rivets?|riveted|fasteners?|screws?|weld(?:ed|s)?)\b/i.test(rest) && !/bolt|rivet/i.test(parts)) kind("a fastened joint");
      if (bending && BENT_BY.test(rest)) put("a load that bends it", "a pull along it", null);
    },
    strict: { materials: [...names, ...(/alumini?um|\b[27]\d{3}\b/i.test(parts) ? ["aluminium", "aluminum"] : []), ...(/carbon|graphite|\b(?:as4|im7|t300|t700|t800)\b/i.test(parts) ? ["carbon"] : [])],
      plain: [...PLAIN, ...own, ...(compared ? LEVELS : []),
        // the length after "at" is a place of the bond, unless it names a size there
        ...(asks === "place" ? [/\b(?:at|and|,)\s+[\d.]+\s*(?:mm|cm|m|in|inch(?:es)?)\b(?!\s*\/)(?!\s+(?:of\s+)?(?:thick|long|wide|overlap|lap|bond|steps?|adhesive|glue|film))/gi] : []),
        ...(asks === "transverse" ? [/\bwith(?:out)?\s+(?:the\s+)?(?:(?:adherends?'?s?|plates?'?|their|own)\s+)*(?:transverse\s+)?shear\w*/gi] : []),
        ...(temperature ? [/\bwithout\s+(?:the\s+|any\s+)?(?:temperature|thermal|cool|heat|cur)\w*(?:\s+(?:change|stress(?:es)?|load))?/gi] : []),
        ...(asks === "temperature" ? [/\bwithout\s+(?:the\s+|any\s+|an?\s+)?(?:applied\s+)?load\b/gi, /\bwith\s+no\s+load\b/gi] : []),
        ...(shares.length === 1 && same(shares[0], 0.5) ? [/\bhalf\s+(?:of\s+)?(?:the|its|that)\s+(?:plastic|failure|most|largest|full)\b/gi] : []),
        ...shares.map((s) => new RegExp(String.raw`(?<![\w.])${String(Number((100 * s).toPrecision(6))).replace(".", "\\.")}\s*(?:%|per\s?cent)`, "gi")),
        ...(angles.length ? [new RegExp(String.raw`(?<![\w.])[-+−±]?\s*(?:${angles.join("|")})\s*(?:°|deg(?:ree)?s?\b)?\s*-?\s*(?:plies|ply|layers?|direction|s\b)`, "gi")] : []),
        ...(counts.length ? [new RegExp(String.raw`(?<![\w.])(?:${counts.join("|")})[\s-]*(?:plies|ply|layers?)\b`, "gi")] : [])] },
  });
  if (other) return other;
  const kinds = [joint.middle ? "double" : "single", ...(steps.length > 1 ? ["stepped"] : []), ...(joint.doubler ? ["doubler doublers strap straps strip patch repair panel"] : joint.middle ? ["strap straps"] : [])];
  const kindOf = /\b(?:film|paste)\b/i.test(adhesives.map((a) => a.name ?? "").join(" ")) ? [] : ["film", "paste"]; // "the film", of an adhesive whose name says neither
  const unread = unreadWords(left, [...names, ...kinds, ...kindOf, ...(bending ? [OF_THE_BENDING] : []), ...(temperature || asks === "temperature" ? ["temperature temperatures thermal heat heating cool cooling cooled cure cured curing service"] : [])]);
  return unread.length ? { named: ["another case"], held: [], ask: null, unread } : null;
}

/** The joint a result was worked with, in a few words of its own values: its kind, overlap, bondline and load. */
export function jointWorkedWords(joint: JointTable): string {
  const { length, load: per } = JOINT_UNIT_LABELS[joint.units], count = joint.steps.length, total = joint.steps.reduce((sum, s) => sum + (s.length ?? NaN), 0), { load, shear } = joint.applied ?? {};
  const kind = joint.doubler ? (joint.middle ? "a doubler on each face" : "a doubler") : joint.middle ? "a double lap" : "a single lap", glue = some(joint.adhesives.map((a) => a.thickness));
  return [`${kind}${count > 1 ? ` of ${count} steps` : ""}`, Number.isNaN(total) ? null : `overlap ${shown(total)} ${length}`, glue.length ? `bondline ${glue.map((g) => shown(g)).join(", ")} ${length}` : null,
    load !== undefined ? `load ${shown(load)} ${per}` : null, shear !== undefined ? `shear load ${shown(shear)} ${per}` : null].filter(Boolean).join(", ");
}

/** The one line under an answer read from a result that says which joint was solved: made by code from the joint worked, whoever chose or worded the
 * answer, so a case the reader above misses is still told from the one the numbers are for (amendment 55). */
export const jointSolvedLine = (joint: JointTable): string => `Solved for: ${jointWorkedWords(joint)}.`;
/** An answer with that line under it; what is no answer of the result, and what the calculation leaves out, stays as it is. */
export const withSolved = (said: JointSaid, joint: JointTable | undefined, onPage = true): JointSaid =>
  (said.kind === "answer" && said.asks !== "outside" && joint ? { ...said, lines: [...said.lines, jointSolvedLine(joint), ...(onPage ? [] : [JOINT_CHANGED])] } : said);
/** Under an answer of a joint that is no longer the one on the page (amendment 61): the newest change was not worked, or came while the answer was. */
export const JOINT_CHANGED = "The joint on the page has been changed since, and this is not an answer for it.";
/** What is said of a question of the joint "now", while its newest change is not worked. */
export const jointNotWorked = (worked: JointTable): JointSaid => ({ kind: "help", heading: "The change has not been worked",
  lines: [`The numbers on the page are for the joint before it: ${jointWorkedWords(worked)}.`, "Ask again once the page has worked the joint as it is now."] });

/** A change as it can be typed, at a value the joint does not have. */
function exampleChange(joint: JointTable): string {
  const { length } = JOINT_UNIT_LABELS[joint.units], [step] = joint.steps, glue = joint.adhesives[0]?.thickness;
  if (step?.length && joint.steps.length === 1) return `make the overlap ${shown(2 * step.length)} ${length}`;
  return glue ? `make the bondline ${shown(2 * glue)} ${length} thick` : "make the overlap longer, with its length";
}

/** What the joint's chat says of a question of another case: which joint the result is for, and how to have the other one worked. */
export function jointOtherCaseLines(other: JointOtherCase, joint: JointTable): { heading: string; lines: string[] } {
  if (other.unread?.length) {
    const said = listed(other.unread.slice(0, 3).map((word) => `“${word}”`));
    return { heading: "Is this about the joint as it was worked?",
      lines: [`${said} could not be read as part of a question about the joint worked, so no number is given: it may describe another joint.`, `The joint worked: ${jointWorkedWords(joint)}.`,
        `If you mean this joint, ask again without ${other.unread.length === 1 && !/\s/.test(other.unread[0]) ? "that word" : "those words"}. For another one, ask for the change with its value (“${exampleChange(joint)}”), then ask again.`] };
  }
  const named = [...new Set(other.named.filter((name) => name !== "another case"))], heading = other.held.length === 1 ? `This result is for ${other.held[0]}` : "";
  return { heading: heading && heading.length <= 60 ? heading : "This result is for the joint as it was worked",
    lines: [named.length ? `Nothing here is worked for ${listed(named)}, so no number on the page answers that.` : "The question names another case, and no number on the page answers that.",
      `The joint worked: ${jointWorkedWords(joint)}.`, `To find out, ask for that change with its value (“${exampleChange(joint)}”), then ask again.`] };
}
