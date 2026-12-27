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
 * direction"), the end of the words or what an edge is said with is inches ("2 kN for each in of the edge"), and anything else is not clear */
const EACH_IN_WORD = /^in\s+(?:(?:both|total|positive|negative|plus|minus|pure|direct|axial|uniaxial|uniform|tension|tensile|compression|compressive|shear|bending|plane|place|addition|opposite|turn)\b|[-+−]?\s?[xyz]\b|(?:the|a|an|its|this|that)\s+(?:[a-z+−-]+\s+){0,2}?(?:directions?|sense|axis|plane|way|total)\b)/;
const EACH_INCHES = /^in\b(?=\s*(?:$|[.,;:)\]]|(?:along|of|on|at|over|across|to|from|for|and|in)\b|(?:length|width)\b(?!\s*direction)))/;
/** what the total acts on whole, one share for each: "2 kN per edge", "2 kN on each side" */
const EACH_WHOLE = /^(?:(?:of\s+)?(?:the\s+)?(?:(?:two|three|four|both|straight|opposite|left|right|top|bottom|loaded|free|vertical|horizontal|long|short)\s+)*(?:edges?|sides?|ends?|faces?|tabs?|holes?|ways?|directions?|times?|plates?|panels?|specimens?|coupons?|parts?|(?:load\s+)?cases?|one|of)\b)/;
const DIVIDES = /^\s*(?:\/|(?:per|for|on|in|at|of|over)?\s*\b(?:each|every)\b|\bper\b|\bfor\s+an?\b|\ban?\b(?=\s+(?:single\s+|running\s+|linear\s+)?[a-zµμ]))\s*/;
const QUALIFIES = /^(?:\(\s*|\[\s*)?(?:(?:linear|lineal|running|single|one|1)\s+(?=[a-z]))?/;

const word = (text: string): string | null => /^(?:[a-zµμ]+|°|%|"|#)/.exec(text)?.[0] ?? null;
const named = (table: Named, key: string | null): [number, string] | null => (key && Object.hasOwn(table, key) ? table[key] : null);
/** what a divider ("per", "/", "each") stands before: "one" whole thing that takes a share of its own ("per edge", "each in tension"), a
 * "unit" to read, or words that are "not clear" */
function dividedBy(divider: string, next: string): "one" | "unit" | "not clear" {
  if (EACH_WHOLE.test(next)) return "one";
  if (!/\b(?:each|every)\s*$/.test(divider)) return "unit";
  const by = word(next);
  if (by === "in") return EACH_IN_WORD.test(next) ? "one" : EACH_INCHES.test(next) ? "unit" : "not clear";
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
/** Whether the words around a force give it per length without saying so in its unit: by a name ("a line load"), by a length left in them, or
 * by a "per" that is not of a whole edge ("2 kN, per cm", "for each cm, 2 kN", "2 kN to the cm"). However it is joined, the force is not
 * plainly a total, so it is asked about. `rest` is the clause without its numbers and their units. */
export const perLengthSaid = (rest: string): boolean => PER_LENGTH_SAID.test(rest)
  || /\b(?:mm|cm|m|(?:milli|centi)?met(?:re|er)s?|inch(?:es)?|ft|foot|feet|yards?)\b/.test(rest)
  || [...rest.matchAll(/\bper\b|\//g)].some((m) => !EACH_WHOLE.test(rest.slice(m.index! + m[0].length).trimStart()));

const PART_WORDS = "edge edges side sides end ends tab tabs hole holes face surface plate panel perimeter boundary whole entire full straight".split(" ");
const FORCE_NOUN = /^(?:forces?|loads?|loading|pull|push|thrust|tension|compression|total|sum|resultant|magnitude|value|amount)$/;
/** What names a number before its "of", past the direction or the edge said between: the "force" of "a force in the x direction of 500 N". */
const NAMED_BEFORE = /([a-z]+)\s+(?:(?:in|on|along|at|to|over|across)\s+(?:(?:the|its|this|that|x|y|z|left|right|top|bottom|upper|lower|loaded|free|whole|horizontal|vertical|tension|compression|shear|directions?|axis|sense|edges?|sides?|ends?|tabs?|hole|face)\s+)+)?of\s*(?:about\s+)?$/;
/** The word that leaves a force not plainly the total on its region, or null: what stands right after its unit ("40 N lineic") or names it
 * before ("a force density of 40 N", "a load density of 40"), where it is no word this knows. "Total" anywhere settles it. A word that is not known is asked
 * about, so nothing has to be on a list to be caught. */
export function notPlainlyTotal(before: string, after: string): string | null {
  if (/\b(?:total|altogether|overall|resultant)\b/.test(`${before} ${after}`)) return null;
  const noun = NAMED_BEFORE.exec(before)?.[1];
  if (noun && !FORCE_NOUN.test(noun)) return noun;
  if (DIVIDES.test(after)) return null; // read already: a share on each whole edge
  const next = /^\s*-?\s*([a-z]+)/.exec(after)?.[1];
  return !next || PLAIN_WORD.test(next) || PART_WORDS.includes(next) || /^(?:cf|u)$/.test(next) ? null : next;
}
const NOT_WHOLE = new Set("only off from maximum max minimum min where while if left right top bottom".split(" "));
const LINE_WORDS = new Set([...PLAIN_WORDS.filter((w) => !NOT_WHOLE.has(w)), ...PART_WORDS, ..."left right top bottom apply applied add put set make give change increase reduce act acts carry carries carrying takes take pulled pushed press pressed loaded stretch compress compressed running line linear lineal lineic unit per length width distributed evenly along direction directions sense plane axis way ways opposite same new cf cf1 cf2 cf3 its their them they has have are be been by constant even n nx ny nxy these those equal equally straight plate's edge's s total altogether overall axially longitudinal longitudinally instead now".split(" ")]);
/** The words of a load per length that may mean anything but a load spread evenly over the whole edge ("near the corner", "except at the
 * ends"): every word of the clause this does not know. `rest` is the clause without its numbers and their units. */
export const notWholeEdge = (rest: string): string[] => (rest.match(/[a-z]+[0-9]?/g) ?? []).filter((w) => !LINE_WORDS.has(w));

/** the same words with the units that are two words, and those that lower case would read as another, written as one */
export const wholeUnits = (typed: string): string => typed
  .replace(/(\d\s*-?\s*)mN(?![A-Za-z])/g, "$1millinewton").replace(/(\d\s*-?\s*)MN(?![A-Za-z])/g, "$1meganewton").replace(/(\d\s*-?\s*)mPa(?![A-Za-z])/g, "$1millipascal")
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
    if (joined && other && with_ && !(other === "in" && joined[0].trim() === "" && !/^\s*(?:$|[,;.)])/.test(rest().slice(joined[0].length + 2)))) {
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
  if (/^(?:\s*[/^]|[²³\da-z%])/.test(rest()) || (left && /per|\/|every|each/.test(left[0]) && dividedBy(left[0], rest().slice(left[0].length)) !== "one"
    && word(rest().slice(left[0].length)) !== null && !(read.is !== "force" && /^\s*(?:on|in|at|of|over)\b/.test(left[0])))) return unknown();
  return end(read);
}
