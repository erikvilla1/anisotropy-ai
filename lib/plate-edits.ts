/**
 * A plate's boundary conditions and loads changed by a sentence, read by the page's own patterns (ADR-0101 amendment 4): "fix the left
 * edge", "XSYMM on the top edge", "pull the right edge with 2 kN", "pressure of 0.1 MPa on the face", "remove the load on the right edge".
 * Nothing waits for a model: a message every clause of which is read here is applied at once, and one with a clause this does not read
 * is left whole to the next reader (a model, where one reads; ADR-0101). The words mean what they mean everywhere on the plate: held or
 * fixed with no direction is x, y and z; clamped, built-in, encastre or a fixed support is all six; pinned is x, y and z; simply supported
 * is z; XSYMM, YSYMM and ZSYMM, and U1 to UR3, are Abaqus's (ADR-0110); tension pulls along an edge's outward normal. Nothing here computes
 * a result, and `intake.check_form` still judges every entry by name.
 *
 * Also here: a tension coupon's own grips and pull written as a plate's lists (`plateFromCoupon`), so an engineer who asks for a boundary
 * condition of their own starts from the test's, not from nothing.
 */
import { eachIn, leavesOut, notPlainlyTotal, notWholeEdge, notWholeRegion, partOfRegion, perLengthSaid, unitAfter, WHAT_IS_ASKED, wholeUnits, type UnitRead } from "./load-units";
import { NUMBER_SOURCE, readNumber } from "./numbers";
import type { Preview } from "./studio-api";
import { heldWords } from "./studio-copy";
import { NO_STANDARD, fieldByKey, formDefinition, isIsotropic, unitLabels, unitsOf, withTest, type StudioForm } from "./studio-form";
import { DOF_WORDS, onWhole, PLATE_TEST, SINE_WORDS, regionOptions, type PlateLists, type PlateLoad, type PlateSupport } from "./studio-plate";
import { tensionReady } from "./tension-screen";

export type PlateEdit = {
  lists: PlateLists;
  /** What was changed, one line each, in the words the model tree lists them. */
  done: string[];
  /** What was read and not done, with the reason: a pressure on an edge, a hole the plate does not have. */
  notes: string[];
  /** The tab the change lives under. */
  tab: "conditions" | "loads";
};

type Option = { name: string; kind: "edge" | "area" };
const SIDES = ["left", "right", "top", "bottom"] as const;
const capital = (word: string) => word.charAt(0).toUpperCase() + word.slice(1);
/** A straight edge's outward normal in the plate's axes: the direction's number and the sign of a pull along it (as the API's guard and
 * the setup tools' `EDGE_NORMAL`); a plan's force by sense is drawn along it (`lib/plan-steps.ts`). */
export const EDGE_NORMAL: Record<string, [number, number]> = { "Edge-Left": [1, -1], "Edge-Right": [1, 1], "Edge-Bottom": [2, -1], "Edge-Top": [2, 1] };
const AXIS: Record<string, number> = { x: 1, y: 2, z: 3 };
const NAMED: [RegExp, number[]][] = [
  [/\bxsymm\b/, [1, 5, 6]], [/\bysymm\b/, [2, 4, 6]], [/\bzsymm\b/, [3, 4, 5]],
  [/\b(?:encastre|clamp(?:ed|s)?|built[- ]in|fully[- ]fixed|fixed supports?|cantilever(?:ed)?)\b/, [1, 2, 3, 4, 5, 6]],
  [/\b(?:pin|pins|pinned|hinged?)\b/, [1, 2, 3]],
  [/\bsimpl[ey][- ]support(?:ed|s)?\b|\bsimple supports?\b/, [3]],
];
const CODES: [RegExp, number][] = [[/\bu1\b/, 1], [/\bu2\b/, 2], [/\bu3\b/, 3], [/\bur1\b/, 4], [/\bur2\b/, 5], [/\bur3\b/, 6]];
const HOLDS = /\b(?:fix(?:ed|es)?|hold(?:s)?|held|support(?:ed|s)?|restrain(?:ed|s)?|constrain(?:ed|s)?|lock(?:ed|s)?|ground(?:ed)?|anchor(?:ed)?|symmetr(?:y|ic)|mirror|frictionless|roller|sliding)\b/;
const REMOVES = /\b(?:remove|delete|free|release|unfix|unpin|unclamp|clear|drop|take (?:off|away)|get rid of|unsupported|unconstrained)\b/;
const NOT_AN_EDIT = /\?\s*$|^\s*(?:what|which|where|why|how|is|are|does|do|did|can|could|should|would|will|show|list|tell)\b|\b(?:don'?t|do not|never|without|instead of)\b/;
const NUMBER = String.raw`[-+−]?\s?${NUMBER_SOURCE}`; // read whole, as every page reads it (ADR-0139 amendment 9)
const A_NUMBER = new RegExp(String.raw`(?<![a-z0-9.])${NUMBER}`, "g");
/** What one of a row's units is in SI, by its label. */
const IN_SI: Record<string, number> = { N: 1, lbf: 4.4482216152605, MPa: 1e6, Pa: 1, psi: 6894.757293168361, ksi: 6894757.293168361, mm: 1e-3, m: 1, in: 0.0254 };
/** A moment on a region is not read into a load yet: the package's own check of one against a hand calculation is still to be made. */
const NO_MOMENT = "A moment is not offered yet: say the force and where it acts, or turn the edge by an angle.";

const numberOf = (text: string) => (/^\s*[-−]/.test(text) ? -1 : 1) * readNumber(text.replace(/^\s*[-+−]\s?/, ""));
const written = (value: number) => String(Number(value.toPrecision(12)));
const plain = (text: string) => text.toLowerCase().replace(/[“”"’']/g, "'").replace(/\s+/g, " ").trim();

/** Whether a typed word is a side's name with one slip of the keys ("lefft", "rigt", "botom"), as the API's guard reads it (ADR-0101
 * amendment 3); a slip of a word of three letters is a swap alone ("tpo", not "tip"). */
function oneSlip(word: string, side: string): boolean {
  if (word === side || Math.abs(word.length - side.length) > 1) return word === side;
  if (word.length === side.length) {
    const diff = [...word].map((letter, i) => (letter === side[i] ? -1 : i)).filter((i) => i >= 0);
    const swapped = diff.length === 2 && diff[1] === diff[0] + 1 && word[diff[0]] === side[diff[1]] && word[diff[1]] === side[diff[0]];
    return swapped || (diff.length === 1 && side.length > 3);
  }
  if (side.length <= 3) return false;
  const [short, long] = word.length < side.length ? [word, side] : [side, word];
  return [...long].some((_, i) => long.slice(0, i) + long.slice(i + 1) === short);
}

const OWN_REGION = /^(?:Edge-(?:Left|Right|Top|Bottom)|Tab-(?:Top|Bottom)|Hole|Face)$/;
const boxName = (name: string): RegExp => new RegExp(String.raw`(?<![a-z0-9_-])${name.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+")}(?![a-z0-9_]|-[a-z0-9]|\s+(?:edges?|sides?|tabs?|ends?)\b)`);
/** A name of ordinary speech, which a clause writes without meaning the box: "a", "Load", "Panel". Such a box is loaded from its row. */
const ORDINARY = new Set("a an the it all load loads force pressure suction plate panel laminate coupon specimen top bottom left right up down uniform total".split(" "));
const OPENS_A_PLACE = /(?:^|\b(?:on|onto|upon|to|over|across|in|into|at|within|of|and|from|press|push|pull|load|hold|clamp|fix|pin|support|restrain|free|release|unload|move|turn|rotate|tilt|displace|squeeze|cover)|[,:])\s*(?:(?:the|my|our|this|that|whole|entire|just|only|box|region|area|called|named|drawn)\s+)*["'“”]?$/;
const LEAVES_OUT = /\b(?:not|except(?:ing)?|excluding|outside|around|round|but|near|beside|besides|by|next\s+to|away\s+from|without|off|avoiding|beyond)\s+(?:(?:for|on|over|in|at|to|of|from|the|my|our|this|that|box)\s+)*["'“”]?$/;
/** The boxes drawn on the plate that a clause puts something on, the longest name first; `beside` where it names one and puts the load, or some of
 * it, elsewhere ("not on the patch", "outside the patch", "the patch and the plate"). What is asked of the result names no place of a load. */
function boxesIn(clause: string, options: Option[]): { taken: string[]; beside: string | null } {
  const taken: string[] = [];
  let words = clause.split(WHAT_IS_ASKED)[0], beside: string | null = null;
  const boxes = options.map((o) => o.name).filter((name) => name && !OWN_REGION.test(name) && !ORDINARY.has(name.toLowerCase())).sort((a, b) => b.length - a.length);
  for (const name of boxes) {
    const at = boxName(name).exec(words);
    if (!at) continue;
    const before = words.slice(0, at.index), after = words.slice(at.index + at[0].length);
    if (LEAVES_OUT.test(before) || /^\s+(?:stays?|remains?|is|are|left)\s+(?:bare|free|clear|unloaded|empty|out)\b|^\s+(?:sees|carries|takes|gets|has)\s+(?:no|nothing|none)\b|^['’]s\b/.test(after)) beside = name;
    else if (OPENS_A_PLACE.test(before)) {
      taken.push(name);
      if (/\b(?:on|to|over|press|load|push|and)\s+(?:the\s+)?(?:whole\s+)?(?:plate|panel|laminate|face|rest)\b/.test(before + " " + after.replace(/^\s*(?:on|of|in)\s+the\s+(?:plate|panel|laminate|face)\b/, " "))) beside = name;
    }
    words = `${before} ${after}`;
  }
  return { taken, beside };
}
const withoutBoxes = (words: string, options: Option[]): string => boxesIn(words, options).taken.reduce((text, name) => text.replace(boxName(name), " "), words);

/** The regions a clause names, among those the plate has; `missing` names what it asks for and the plate has not (a hole, a tab). None
 * named: an empty list. "here" and "this edge" mean the regions of the element clicked, when exactly one of them fits the words. */
function regionsIn(clause: string, options: Option[], here: string[]): { regions: string[]; missing: string | null } {
  const has = (name: string) => options.some((o) => o.name === name);
  const found: string[] = [];
  let missing: string | null = null;
  // a box the engineer drew is named by its own name, and the words of that name name nothing else ("the middle strip")
  for (const box of boxesIn(clause, options).taken) { found.push(box); clause = clause.replace(boxName(box), " "); }
  const take = (name: string, what: string) => { if (has(name)) found.push(name); else missing = missing ?? what; };
  const tabs = /\btabs?\b/.test(clause);
  // a side is named by its word, or by its word with one slip when "edge", "side" or "tab" follows it
  const sides = SIDES.filter((side) => new RegExp(String.raw`\b${side}\b(?!\s+(?:now|away|here|there|face|surface|ply|plies|layer))`).test(clause)
    || [...clause.matchAll(/\b([a-z]+)\s+(?:edges?|sides?|tabs?)\b/g)].some((m) => m[1] !== side && oneSlip(m[1], side)));
  if (tabs) for (const side of sides.length ? sides : (["bottom", "top"] as const)) take(`Tab-${capital(side)}`, "tabs: give it a tab length first");
  else if (/\b(?:all|every|each|four|4)\s+(?:the\s+|four\s+|4\s+|of the\s+)?(?:edges?|sides?)\b|\bperimeter\b|\ball around\b/.test(clause)) found.push(...Object.keys(EDGE_NORMAL));
  else for (const side of sides) take(`Edge-${capital(side)}`, `${side} edge`);
  if (/\bholes?\b/.test(clause)) take("Hole", "hole");
  if (/\b(?:face|surface|whole plate|entire plate)\b/.test(clause)) take("Face", "face");
  if (!found.length && /\b(?:here|this (?:edge|side|face|surface|one|region)|that (?:edge|side|face|surface)|the (?:selected|clicked|picked) (?:edge|side|face|one|region|element))\b/.test(clause)) {
    const kind = /\b(?:edge|side)\b/.test(clause) ? "edge" : /\b(?:face|surface)\b/.test(clause) ? "area" : null;
    const fits = here.filter((name) => options.some((o) => o.name === name && (kind === null || o.kind === kind)));
    if (fits.length === 1) found.push(fits[0]);
  }
  return { regions: [...new Set(found)], missing };
}

type Known = Exclude<UnitRead, { is: "none" } | { is: "unknown" }>;
/** a number with its unit: its value in SI (N/m for a load per length), the number as written, what its unit is, and the words around it */
type Quantity = { value: number; number: number; unit: Known; before: string; after: string };
/** a number with no unit; `inWord` where an "in" after it was read as the word */
type Bare = { number: number; inWord: boolean; before: string; after: string };
/** The numbers a clause writes with a unit, those it writes bare, and those before a word that is no unit this reads ("200 kg"), each unit
 * read whole by what follows the number (`lib/load-units.ts`, ADR-0101 amendment 20). */
function quantitiesIn(clause: string): { withUnit: Quantity[]; bare: Bare[]; unread: { number: number; said: string }[]; rest: string } {
  const withUnit: Quantity[] = [], bare: Bare[] = [], unread: { number: number; said: string }[] = [];
  // a code's digit (U1, CF2) and a count of edges are no values
  const text = clause.replace(/(?<!(?:\/|·|\*|\bper)\s*)\b(?:u|ur|cf|cm)[1-6]\b|\b(?:four|4)\s+(?:edges|sides)\b|\ball (?:six|6)\b/g, (code) => " ".repeat(code.length));
  const numbers = new RegExp(A_NUMBER.source, "g");
  let rest = "", from = 0; // the clause without its numbers and their units
  for (let match = numbers.exec(text); match; match = numbers.exec(text)) {
    const at = match.index + match[0].length, after = text.slice(at);
    if (/^(?:st|nd|rd|th)\b/.test(after)) continue; // "the 2nd edge"
    const { read, length } = unitAfter(after), number = numberOf(match[0]), before = text.slice(0, match.index);
    if (read.is === "none") bare.push({ number, inWord: read.inWord ?? false, before, after: after.slice(length) });
    else if (read.is === "unknown") unread.push({ number, said: read.said });
    else withUnit.push({ value: number * read.si, number, unit: read, before, after: after.slice(length) });
    rest += `${text.slice(from, match.index)} `;
    numbers.lastIndex = from = at + length;
  }
  return { withUnit, bare, unread, rest: rest + text.slice(from) };
}

// ---- a load per length and a unit this page does not read (ADR-0101 amendment 20)
/** The words of a load on part of an edge, or one that changes along it, which this page does not make. */
const NOT_ALL_ALONG = /\b(?:half|thirds?|quarters?|part(?:ly|ial|ially)?|portion|segment|stretch of|middle|cent(?:re|er|ral)|first|last|between|varying|varies|tapered|tapering|triangular|linearly|parabolic|sin(?:e|usoidal|usoidally)|peak|maximum at)\b|\bover\s+(?=\d)|\bfrom\s+(?=[-+−]?\d)/;
const LOADS_OR_MOVES = /\b(?:pull|push|press|load|force|pressure|suction|tension|tensile|compress|stretch|mov(?:e|ing)|displac|rotat|turn|apply|applied|put|cf[1-3]\b)/;
/** A mass in kg, by its unit: said back as the force it weighs, never taken as one. */
const MASS: Record<string, number> = { kg: 1, kgs: 1, kilo: 1, kilos: 1, kilogram: 1, kilograms: 1, kilogramme: 1, kilogrammes: 1, tonne: 1000, tonnes: 1000, t: 1000 };
const GRAVITY = 9.80665;
/** Whether the words after a number look like a unit, not a word of the sentence ("2 kg", "3 kn/s", "5 tons", against "300 long"). */
const looksAUnit = (said: string): boolean => /[^a-z\s]|\bper\b|\b(?:a|for each|on each|every|each)\b/.test(said) || said.length <= 3
  || Object.hasOwn(MASS, said) || /^(?:tons?|tonnes?|stones?|ounces?|dynes?|mils?|thous?|microns?|feet|yards?|turns?|mrad|grads?|milli[a-z]+|micro[a-z]+|kips?|pounds?|grams?|slugs?)$/.test(said);
const AS_TYPED: [RegExp, string][] = [[/millipascal/g, "mPa"], [/millinewton/g, "mN"], [/meganewton/g, "MN"], [/\bkn\b/g, "kN"], [/\bn\b/g, "N"], [/\bmpa\b/g, "MPa"], [/\bkpa\b/g, "kPa"], [/\bpa\b/g, "Pa"]];
const asTyped = (said: string) => AS_TYPED.reduce((text, [from, to]) => text.replace(from, to), said);

/** What a number with no unit is, by the words of its clause; "asked" when it can be a distance as well as a force. A clause that says to move
 * or stretch by an amount is no force, and a number before "in tension" is one only right after the word force or load. */
function bareKind(clause: string, { inWord, before }: Bare): "stress" | "moment" | "force" | "length" | "angle" | "asked" | null {
  const says = (pattern: RegExp) => pattern.test(clause);
  if (says(/\bpressure\b/)) return "stress";
  if (says(/\b(?:moment|torque)\b/)) return "moment";
  const named = /(?<!\bdisplacement )\b(?:force|loads?)(?: (?:of|to|is|at|equal to)| ?[=:])?\s*$/.test(before);
  const force = says(/(?<!\bdisplacement )\b(?:force|loads?)\b/), sense = says(/\b(?:tension|compression)\b/);
  if (named) return "force";
  if (says(/\b(?:displace(?:ment|d|s)?|mov(?:e|es|ed|ing))\b/)) return force ? "asked" : "length";
  if (says(/\bstretch(?:es|ed|ing)?\b/)) return force || (sense && !inWord) ? "asked" : inWord ? "length" : null;
  if (force || sense) return inWord ? "asked" : "force";
  if (says(/\b(?:rotat(?:e|ed|ion))\b/)) return "angle";
  return inWord && LOADS_OR_MOVES.test(clause) && !says(/\bturn/) ? "asked" : null;
}

/** The direction a clause gives a force or a move, and its sign: an axis written ("in x", "along -y", "CF2", "U1"), down or up (z), or
 * tension and compression, pull and push, which take the edge's outward normal. Null when none is written. */
function directionIn(clause: string, region: string, rotation: boolean): { dof: number; sign: number; sense?: "tension" | "compression" } | { problem: string } | null {
  const code = rotation ? /\b(?:ur|cm)([123])\b/.exec(clause) : /\b(?:cf|u)([123])\b/.exec(clause);
  if (code) return { dof: Number(code[1]) + (rotation ? 3 : 0), sign: 1 };
  const axis = rotation ? /\babout\s+(?:the\s+)?([-+−]?)\s?([xyz])\b/.exec(clause)
    : /\b(?:in|along|toward|towards|against)\s+(?:the\s+)?(?:(negative|minus|positive|plus)\s+)?([-+−]?)\s?([xyz])\b|(?:^|\s)([-+−]?)([xyz])[- ]?(?:direction|axis)\b|(?:^|\s)([-+−])([xyz])\b/.exec(clause);
  if (axis) {
    const parts = axis.slice(1).filter((part) => part !== undefined);
    const letter = parts.find((part) => /^[xyz]$/.test(part))!;
    const minus = parts.some((part) => /^(?:-|−|negative|minus)$/.test(part)) || (!rotation && /\bagainst\b/.test(axis[0]));
    return { dof: AXIS[letter] + (rotation ? 3 : 0), sign: minus ? -1 : 1 };
  }
  if (rotation) return null;
  if (/\bdown(?:ward|wards)?\b/.test(clause)) return { dof: 3, sign: -1 };
  if (/\bup(?:ward|wards)?\b|\bout[- ]of[- ]plane\b/.test(clause)) return { dof: 3, sign: 1 };
  const sense = /\b(?:tension|tensile|pull(?:s|ed|ing)?|stretch(?:ed|es)?)\b/.test(clause) ? "tension" : /\b(?:compression|compressive|push(?:es|ed|ing)?|compress(?:ed|es)?)\b/.test(clause) ? "compression" : null;
  if (!sense) return null;
  const normal = EDGE_NORMAL[region];
  if (!normal) return { problem: `${capital(sense)} has no one direction on ${region}: name the direction, x, y or z.` };
  return { dof: normal[0], sign: sense === "tension" ? normal[1] : -normal[1], sense };
}

/** The directions a clause holds, by a name, by codes, by axes written, or x, y and z for a hold with none; null when it holds nothing. */
function heldIn(clause: string, region: string, kind: "edge" | "area"): number[] | { problem: string } | null {
  const named = NAMED.filter(([pattern]) => pattern.test(clause)).flatMap(([, dofs]) => dofs);
  const coded = CODES.filter(([pattern]) => pattern.test(clause)).map(([, dof]) => dof);
  if (named.length || coded.length) return [...new Set([...named, ...coded])].sort((a, b) => a - b);
  if (!HOLDS.test(clause)) return null;
  const normal = EDGE_NORMAL[region]?.[0] ?? (kind === "area" ? 3 : null);
  if (/\b(?:symmetr(?:y|ic)|mirror)\b/.test(clause)) {
    const about = /\b([xyz])[- ]?symmetr|\bsymmetr(?:y|ic)\s+(?:in|about|across)\s+(?:the\s+)?([xyz])\b/.exec(clause);
    const across = about ? AXIS[about[1] ?? about[2]] : normal;
    if (!across) return { problem: `Symmetry on ${region} needs its axis: say XSYMM, YSYMM or ZSYMM.` };
    return across === 1 ? [1, 5, 6] : across === 2 ? [2, 4, 6] : [3, 4, 5];
  }
  // the axes written: "in x and y", "x, y and z", "z only"; and the turns: "tilt about x", "rotation about z", "all rotations"
  const turns = [...clause.matchAll(/\b(?:tilt|turn|rotation|rotations|rotate)s?\s+about\s+(?:the\s+)?([xyz])\b/g)].map((m) => AXIS[m[1]] + 3);
  const all = /\b(?:all|every)\s+rotations?\b|\brotations\b(?!\s+about)/.test(clause) ? [4, 5, 6] : [];
  const moves = [...clause.replace(/\b(?:tilt|turn|rotation|rotations|rotate)s?\s+about\s+(?:the\s+)?[xyz]\b/g, " ")
    .matchAll(/(?:^|[\s,(/])([xyz])(?=$|[\s,.)/])/g)].map((m) => AXIS[m[1]]);
  const stated = [...new Set([...moves, ...turns, ...all])].sort((a, b) => a - b);
  if (stated.length) return stated;
  if (/\b(?:frictionless|sliding)\b/.test(clause)) return normal ? [normal] : { problem: `A frictionless support on ${region} needs its direction: x, y or z.` };
  if (/\broller\b/.test(clause)) return { problem: "A roller holds one direction: say which, x, y or z." };
  return [1, 2, 3];
}

type Labels = ReturnType<typeof unitLabels>;
/** The length of a straight edge in the plate's own unit; null for a region that has no one length, or a plate with no size yet. The left and
 * right edges run along the plate's length (y), the top and bottom ones along its width (x). */
function edgeLength(region: string, form: StudioForm): number | null {
  const normal = EDGE_NORMAL[region];
  const size = normal ? Number((normal[0] === 1 ? form.length : form.width) || NaN) : NaN;
  return Number.isFinite(size) && size > 0 ? size : null;
}
/** How a load per length became the total, for the line that says the load: "2 kN/cm on 250 mm = 50 kN in total". The total is said in the
 * unit written when it is of the plate's own system, else in the plate's. It is the total the plate keeps, so the line says that too (the
 * API's `line_working` says the same words). */
function lineWorking(line: Quantity, length: number, total: number, labels: Labels): string {
  const said = line.unit.is === "per length" ? line.unit.force : { si: 1, label: labels.force };
  const own = (labels.force === "lbf") === ["lbf", "kip"].includes(said.label);
  const shown = own ? `${written(Math.abs(total) * IN_SI[labels.force] / said.si)} ${said.label}` : `${written(Math.abs(total))} ${labels.force}`;
  return `${written(Math.abs(line.number))} ${line.unit.label} on ${written(length)} ${labels.length} = ${shown} in total, kept as it is if the plate's size changes later`;
}
const perLengthAsked = (value: string, labels: Labels) => `${value} is written as a load per length without both its units: write it in ${labels.force === "lbf" ? "lbf/in" : "N/mm or kN/m"}, or give the total force.`;

const holdLine = (region: string, dofs: number[]) => heldWords(region, dofs, dofs.map((d) => DOF_WORDS[d] ?? `direction ${d}`));
const CLAUSES = new RegExp(String.raw`\s*(?:;|\.(?=\s|$)|,?\s+then\s+|,?\s+and\s+(?=(?:also\s+|then\s+)?(?:fix|clamp|pin|hold|apply|add|put|remove|delete|free|release|clear|load|pull|push|press|move|set|make|simply|[-+−]?\d))`
  + String.raw`|,\s*(?=(?:fix|clamp|pin|hold|apply|add|put|remove|delete|free|release|clear|load|pull|push|press|move|set|make|(?<!\d,)[-+−]?\d)))\s*`, "i"); // never inside "1,200"

const JOINED = new RegExp(String.raw`\b(?:all|every|each|both|four|4)\b|\bperimeter\b|\btabs\b|\b(?:${SIDES.join("|")})(?:\s*(?:,|and|&|\+)\s*(?:the\s+)?(?:${SIDES.join("|")}))+\s+(?:edges|sides)\b`);
const ACTS = (part: string): boolean => REMOVES.test(part) || HOLDS.test(part) || NAMED.some(([pattern]) => pattern.test(part))
  || CODES.some(([pattern]) => pattern.test(part)) || /\bcf[1-3]\b/.test(part) || quantitiesIn(part).withUnit.length + quantitiesIn(part).unread.length > 0;
/** A clause that joins two changes, each on a region of its own, by "and" or a comma ("encastre the left edge and CF2 = 500 N on the right
 * edge"), as its parts; "fix the left and right edges" is one change on two regions and stays whole. */
function parts(clause: string, options: Option[], here: string[]): string[] {
  for (const join of clause.matchAll(/\s*(?:,(?!(?<=\d,)\d)|\band\b)\s*/g)) {
    const a = clause.slice(0, join.index).trim(), b = clause.slice(join.index! + join[0].length).trim();
    const names = (part: string) => regionsIn(part, options, here).regions.length > 0 || /\b(?:face|surface|holes?|tabs?)\b/.test(part);
    if (a && b && names(a) && names(b) && ACTS(a) && ACTS(b)) return [...parts(a, options, here), ...parts(b, options, here)];
  }
  return [clause];
}

/**
 * The plate's lists after a message, or null when the message is not, clause for clause, a change this reads. A new hold on a region takes
 * the place of the one it had, and a new force along a direction, or a new pressure, of the one that was there: the engineer is changing
 * a boundary condition, and two that disagree on one region are never what was meant. So a force along a direction takes the place of a
 * set move along it, and a set move of a force, since the move would carry the force (ADR-0143 amendment 1); a force along a direction the
 * region is held in is noted, not made.
 */
export function readPlateEdit(text: string, form: StudioForm, current: PlateLists, here: string[] = []): PlateEdit | null {
  const message = plain(wholeUnits(text));
  if (!message || NOT_AN_EDIT.test(message)) return null;
  const options = regionOptions(form, current);
  const kindOf = (name: string) => options.find((o) => o.name === name)?.kind ?? "edge";
  const labels = unitLabels(unitsOf(form));
  const inRow = (value: number, label: string) => written(value / (IN_SI[label] ?? 1));
  let lists = current;
  const done: string[] = [], notes: string[] = [];
  let tab: PlateEdit["tab"] | null = null;
  const dofWord = (dof: number) => DOF_WORDS[dof] ?? `direction ${dof}`;

  const clauses = message.split(CLAUSES).map((part) => part.trim().replace(/^(?:please|also|and)\s+/, "")).filter(Boolean).flatMap((clause) => parts(clause, options, here));
  // "clamp the left edge, leaving 80 mm free at the top", "bolt it down every 50 mm": a part is held, and which is not this reader's to say (VR-558)
  if (clauses.some((clause) => /^leaving\b.*\d/.test(clause) || /\bevery\s+\d/.test(clause))) return null;
  // "clamp the left edge. Its top end is free": an end of the edge is left out in a clause of its own
  const named = [...new Set(clauses.flatMap((clause) => regionsIn(clause, options, here).regions))];
  if (!/\bsin(?:e|usoidal|usoidally)?\b/.test(message) && clauses.flatMap((clause) => clause.split(/,\s+/)).some((clause) => named.some((region) => clause.length < 80 && !(regionsIn(clause, options, here).regions.includes(region) && /\bedge\b/.test(clause)) && leavesOut(clause, region)))) return null;
  for (const clause of clauses) {
    const { regions, missing } = regionsIn(clause, options, here);
    if (missing && !regions.length) { notes.push(`This plate has no ${missing}.`); continue; }
    // two regions in one clause are one change on both only when they are plainly joined ("the left and right edges", "all four edges",
    // "the tabs"); "the bottom edge is bolted down and the top edge carries 10 kN" is two statements, and which is which is not guessed
    if (regions.length > 1 && !JOINED.test(clause)) return null;

    // ---- taking a hold or a load away
    if (REMOVES.test(clause)) {
      const wide = /\b(?:all|every|everything)\b/.test(clause);
      const ofLoads = /\b(?:loads?|forces?|pressures?|moments?)\b/.test(clause);
      const ofHolds = /\b(?:bcs?|boundary conditions?|supports?|constraints?|restraints?|holds?|symmetry)\b|\b(?:free|release|unfix|unpin|unclamp|unsupported|unconstrained)\b/.test(clause);
      const both = !ofLoads && !ofHolds;
      if (!regions.length && !wide) return null;
      const on = (region: string) => !regions.length || regions.includes(region);
      const supports = ofHolds || both ? lists.supports.filter((s) => !on(s.region)) : lists.supports;
      const loads = ofLoads || both ? lists.loads.filter((l) => !on(l.region)) : lists.loads;
      const freed = [...new Set(lists.supports.filter((s) => !supports.includes(s)).map((s) => s.region))];
      const unloaded = [...new Set(lists.loads.filter((l) => !loads.includes(l)).map((l) => l.region))];
      for (const region of freed) done.push(`${region}: no longer held`);
      for (const region of unloaded) done.push(`${region}: load removed`);
      if (!freed.length && !unloaded.length) notes.push(`Nothing to remove${regions.length ? ` on ${regions.join(", ")}` : ""}: ${ofLoads && !ofHolds ? "no load is there" : ofHolds && !ofLoads ? "nothing is held there" : "nothing is held or loaded there"}.`);
      lists = { ...lists, supports, loads };
      tab = tab ?? (unloaded.length && !freed.length ? "loads" : "conditions");
      continue;
    }

    const { withUnit, bare, unread, rest } = quantitiesIn(clause);
    const says = (pattern: RegExp) => pattern.test(clause);
    const line = withUnit.find((q) => q.unit.is === "per length");
    // a load per length on part of an edge, or one that changes along it, is asked about: the page spreads a force over the whole edge
    if (line && regions.length && says(NOT_ALL_ALONG)) {
      notes.push(`${written(line.number)} ${line.unit.label} on part of an edge, or changing along it, is not a load this page takes: a force is spread evenly over the whole edge. Give the load for the whole edge.`);
      continue;
    }
    // and so is one said with any word this page does not know: "near the corner", "except at the ends"
    const strange = line && regions.length ? notWholeEdge(rest).filter((w) => !SIDES.some((side) => oneSlip(w, side))) : [];
    if (line && strange.length && withUnit.length + bare.length + unread.length === 1) {
      notes.push(`${written(line.number)} ${line.unit.label} would be spread evenly over the whole edge, and ${strange.map((w) => `"${w}"`).join(", ")} may mean another load: say it again for the whole edge, or give the total force.`);
      continue;
    }
    if (withUnit.length + bare.length + unread.length > 1) return null; // two values in one clause: which is which is not this reader's to guess
    if (unread.length) { // a unit this page does not read is asked about, never taken in the page's own
      const { number, said } = unread[0];
      if (!looksAUnit(said) || !says(LOADS_OR_MOVES) || (!regions.length && !says(/\bpressure\b/))) return null;
      const value = `${written(number)} ${asTyped(said)}`;
      notes.push(Object.hasOwn(MASS, said)
        ? `${value} is a mass, not a force. It weighs ${written(Number((Math.abs(number) * MASS[said] * GRAVITY / IN_SI[labels.force]).toPrecision(6)))} ${labels.force}: say that force if it is the one you mean.`
        : perLengthSaid(rest) || /\b(?:length|width)\b/.test(said) ? perLengthAsked(value, labels)
        : says(/\b(?:rotat|turn)/) ? `${value} is not a turn this page reads: give the angle in degrees or radians.`
        : says(/\b(?:mov(?:e|ing)|displac)/) ? `${value} is not a distance this page reads: give the move in mm, cm, m or in.`
        : says(/\bpressure\b/) || (regions.length > 0 && regions.every((region) => kindOf(region) === "area")) ? `${value} is not a pressure this page reads: give it in ${labels.stress === "psi" ? "psi or ksi" : `${labels.stress} or kPa`}, or as a force over an area such as kN/m².`
        : `${value} is not a load this page reads: give a total force, such as ${labels.force === "lbf" ? "500 lbf" : "2 kN"}, or a load per length, such as ${labels.force === "lbf" ? "20 lbf/in" : "2 kN/cm"}.`);
      continue;
    }
    const quantity = withUnit[0] ?? null;
    const alone = bare[0] ?? null;
    const kind = quantity ? (quantity.unit.is === "per length" ? "force" : quantity.unit.is === "force" && /\b(?:moment|torque)\s*(?:of|is|=|:|to)?\s*$/.test(quantity.before) ? "moment" : quantity.unit.is) : alone ? bareKind(clause, alone) : null;
    if (alone && regions.length && (kind === "asked" || (kind === "length" && alone.inWord && labels.length !== "in"))) {
      const n = written(alone.number);
      notes.push(kind === "asked" ? `Is ${n} a distance or a force? Write it with its unit, such as "${n} ${labels.length === "in" ? "inches" : `${labels.length}", "${n} inches`}" or "a force of ${n} ${labels.force}".`
        : `Is that ${n} inches, or ${n} ${labels.length}? Write "${n} inches" or "${n} ${labels.length}".`);
      continue;
    }
    if (kind === "asked") return null;
    // on a region it names, the words and the unit must be of one quantity: "a line load of 40 N" is no total, "a pressure of 40 N" no pressure
    if (regions.length && kind === "force" && !line && perLengthSaid(rest)) {
      notes.push(perLengthAsked(`${written(quantity?.number ?? alone!.number)}${quantity ? ` ${quantity.unit.label}` : ""}`, labels));
      continue;
    }
    if (regions.length && kind === "force" && quantity && says(/\bpressure\b/) && (/\bpressure(?: loads?)?(?: (?:of|to|is|at))?\s*$/.test(quantity.before) || !says(/\b(?:forces?|loads?|resultant|total)\b/))) {
      notes.push(`${written(quantity.number)} ${quantity.unit.label} is ${line ? "a load per length" : "a force"}, not a pressure: give a force over an area, such as ${labels.stress} or kN/m², or say it is a ${line ? "load per length" : "total force"}.`);
      continue;
    }
    if (regions.length && kind === "length" && quantity && (!["mm", "cm", "m", "in"].includes(quantity.unit.label) || (says(/\b(?:force|load) of\b/) && !says(/\b(?:mov(?:e|ed|es|ing)|displac)/)))) {
      notes.push(["mm", "cm", "m", "in"].includes(quantity.unit.label) ? `${written(quantity.number)} ${quantity.unit.label} is a distance, not a force: say which you mean.`
        : `${written(quantity.number)} ${quantity.unit.label} is not a distance this page reads: give the move in mm, cm, m or in.`);
      continue;
    }
    if (bare.length && !kind) return null;

    // a pressure, a move, a turn or a hold said of a part of a region, or changing along it, is asked about: each acts on the whole (VR-558)
    const beside = boxesIn(clause, options).beside;
    if (beside && kind === "stress") {
      notes.push(`Is the pressure on ${beside}, on the rest of the plate, or on both? Say "on ${beside}" or "on the face", or draw a box for each part that is pressed.`);
      continue;
    }
    const partial = kind === "force" || kind === "moment" ? null
      : (regions.length ? regions : ["Face"]).map((region) => notWholeRegion(withoutBoxes(clause, options), region, kind ?? "hold")).find(Boolean) ?? null;
    if (partial && (regions.length ? kind ? (quantity?.number ?? alone?.number) && (kind === "stress" || regions.every((region) => directionIn(clause, region, kind === "angle") !== null)) : regions.every((region) => heldIn(clause, region, kindOf(region)) !== null) : kind === "stress")) {
      const region = regions[0] ?? "Face", whole = kindOf(region) === "edge" ? "edge" : "area";
      const does = kind === "stress" ? "a pressure here acts on" : kind === "angle" ? "a turn here is given to" : kind ? "a move here is given to" : "a hold here is on";
      notes.push(`Is that on the whole of ${regions.join(" and ") || region}? "${partial}" may mean a part of it, or a value that changes along it, and ${does} the whole ${whole}. If it is, say it again without "${partial}". For a part, draw a box on the plate and name it.`);
      continue;
    }

    if (kind) {
      const amount = quantity ? quantity.value : null; // SI; a bare number is in the row's own unit
      // ---- a pressure on an area
      if (kind === "stress") {
        const targets = regions.length ? regions : ["Face"];
        const edge = targets.find((region) => kindOf(region) !== "area");
        if (edge) { notes.push(`A pressure acts on an area, and ${edge} is an edge.`); continue; }
        const sign = says(/\b(?:suction|vacuum|from below|from underneath|upward|upwards)\b/) ? -1 : 1;
        // a sine over the area, its value at the middle (ADR-0054 amendment 2), only when the clause says so; otherwise uniform
        const sine = says(/\bsin(?:e|es|usoid|usoidal|usoidally)?\b/);
        const value = amount !== null ? Number(inRow(amount, labels.stress)) : alone!.number;
        if (!value) return null;
        const pressure = written(sign * value);
        for (const region of targets) {
          const load: PlateLoad = { region, kind: "pressure", pressure, ...(sine ? { distribution: "sine" as const } : {}) };
          lists = { ...lists, loads: [...lists.loads.filter((l) => !(l.region === region && l.kind === "pressure")), load] };
          done.push(`${region}: pressure of ${pressure} ${labels.stress}${sine ? SINE_WORDS : ""}${sign < 0 ? ", lifting the plate" : ", pressing down on the plate"}${onWhole(region, form)}`);
        }
        tab = tab ?? "loads";
        continue;
      }
      if (kind === "moment") { if (!notes.includes(NO_MOMENT)) notes.push(NO_MOMENT); continue; }
      if (!regions.length) return null;
      // ---- a force, the total over its region
      if (kind === "force") {
        if (!line && !(amount !== null ? amount : alone!.number)) return null;
        for (const region of regions) {
          // a load per length is made the total here, by the length of its own edge, and the line says so; with no length to use it is asked
          const along_ = line ? edgeLength(region, form) : null;
          if (line && along_ === null) {
            notes.push(EDGE_NORMAL[region] ? `${written(line.number)} ${line.unit.label} is a load per length, and the plate has no ${EDGE_NORMAL[region][0] === 1 ? "length" : "width"} yet: set it first, or give the total force.`
              : `${written(line.number)} ${line.unit.label} is a load per length, and ${region} has no one length to multiply it by: give the total force on it.`);
            continue;
          }
          const value = amount !== null ? Number(inRow(line ? amount * along_! * IN_SI[labels.length] : amount, labels.force)) : alone!.number;
          if (!value) return null;
          const direction = directionIn(clause, region, false);
          if (direction === null) return null;
          if ("problem" in direction) { notes.push(direction.problem); continue; }
          const given = quantity ?? alone!, said = `${written(given.number)}${quantity ? ` ${quantity.unit.label}` : ""}`;
          // "2 kN each in" is a push inward on each of two edges; with one edge, or a pull, the "in" may be inches
          const inward = eachIn(given.after);
          if (inward && (regions.length < 2 || direction.sense === "tension")) {
            notes.push(`Is ${said} each in the total on each edge, or a load for each inch? Say "${said} on each edge" or "${said} per inch".`);
            break;
          }
          const part = line ? null : partOfRegion(withoutBoxes(rest, options));
          if (part) {
            notes.push(`Is ${said} the total on the whole of ${region}? "${part}" may mean a part of it, or a load that changes along it, and a force here is spread evenly over the whole ${kindOf(region) === "edge" ? "edge" : "area"}. If it is, say "a total force of ${said}${quantity ? "" : ` ${labels.force}`} on the whole ${kindOf(region) === "edge" ? "edge" : "area"}".`);
            continue;
          }
          const unclear = line ? null : notPlainlyTotal(rest, given.before, given.after);
          if (unclear) {
            notes.push(`Is ${said} the total force on ${region}? "${unclear}" is not clear here. Say "a total force of ${said}${quantity ? "" : ` ${labels.force}`}", or give a load per length with both its units, such as ${labels.force === "lbf" ? "20 lbf/in" : "2 kN/cm"}.`);
            continue;
          }
          const total = written(direction.sense ? Math.abs(value) * direction.sign : value * direction.sign);
          const along = dofWord(direction.dof);
          if (lists.supports.some((s) => s.region === region && !s.value.trim() && s.dofs.includes(direction.dof))) {
            notes.push(`${region} is held along ${along}, so a force along ${along} there would go into the support: free ${region} or hold it along other directions first`);
            continue;
          }
          // one way of driving a direction of a region: the force takes the place of a set move along it, which would otherwise carry it
          const moves = lists.supports.filter((s) => s.region === region && s.value.trim() && s.dofs[0] === direction.dof);
          const load: PlateLoad = { region, kind: "force", dof: direction.dof, total };
          lists = { ...lists, supports: lists.supports.filter((s) => !moves.includes(s)),
            loads: [...lists.loads.filter((l) => !(l.region === region && l.kind === "force" && l.dof === direction.dof)), load] };
          done.push(`${region}: force of ${total} ${labels.force} along ${along}${direction.sense ? ` (${direction.sense})` : ""}`
            + (line ? `, ${lineWorking(line, along_!, value, labels)}` : "")
            + (inward ? `, "each in" read as ${direction.sense ? "inward" : "a direction"} on each edge and not per inch` : "")
            + (moves.length ? `, in place of its move of ${moves[moves.length - 1].value.trim()} ${labels.length} along ${along}` : "") + onWhole(region, form));
        }
        tab = tab ?? "loads";
        continue;
      }
      // ---- an edge or a face moved or turned by a set amount: a boundary condition with a value
      const value = amount !== null ? (kind === "angle" ? amount : Number(inRow(amount, labels.length))) : alone!.number;
      if (!value) return null;
      for (const region of regions) {
        const direction = directionIn(clause, region, kind === "angle");
        if (direction === null) return null;
        if ("problem" in direction) { notes.push(direction.problem); continue; }
        const moved = written(direction.sense ? Math.abs(value) * direction.sign : value * direction.sign);
        const kept = lists.supports.filter((s) => s.region !== region || !s.dofs.includes(direction.dof))
          .concat(lists.supports.filter((s) => s.region === region && s.dofs.includes(direction.dof) && !s.value.trim() && s.dofs.length > 1)
            .map((s) => ({ ...s, dofs: s.dofs.filter((d) => d !== direction.dof) })));
        // and a set move takes the place of a force of the region along its direction, which the move would carry
        const forces = lists.loads.filter((l): l is Extract<PlateLoad, { kind: "force" }> => l.region === region && l.kind === "force" && l.dof === direction.dof);
        lists = { ...lists, supports: [...kept, { region, dofs: [direction.dof], value: moved }], loads: lists.loads.filter((l) => !(forces as PlateLoad[]).includes(l)) };
        const replaced = forces.length ? `, in place of its force of ${forces[forces.length - 1].total.trim()} ${labels.force} along ${dofWord(direction.dof)}` : "";
        done.push(`${region}: ${kind === "angle" ? "turned" : "moved"} ${moved} ${kind === "angle" ? "rad" : labels.length} ${kind === "angle" ? "about" : "along"} ${kind === "angle" ? "xyz"[direction.dof - 4] : dofWord(direction.dof)}${replaced}${onWhole(region, form)}`);
      }
      tab = tab ?? "conditions";
      continue;
    }

    // ---- a hold
    if (!regions.length) return null;
    let read = false;
    for (const region of regions) {
      const dofs = heldIn(clause, region, kindOf(region));
      if (dofs === null) return null;
      read = true;
      if ("problem" in dofs) { if (!notes.includes(dofs.problem)) notes.push(dofs.problem); continue; }
      const moving = lists.supports.filter((s) => s.region === region && s.value.trim() && !dofs.includes(s.dofs[0]));
      const support: PlateSupport = { region, dofs, value: "" };
      lists = { ...lists, supports: [...lists.supports.filter((s) => s.region !== region), ...moving, support] };
      done.push(holdLine(region, dofs) + onWhole(region, form));
    }
    if (!read) return null;
    tab = tab ?? "conditions";
  }
  if (!done.length && !notes.length) return null;
  return { lists, done, notes, tab: tab ?? "conditions" };
}

/** Whether a message, on a tension coupon, asks for a boundary condition or a load on a region only a plate has: it names an edge, the
 * face, the hole or a tab, and reads as a change. A coupon's own pull ("pull it with 2 kN") names no region and stays the coupon's. */
export function asksPlateEdit(text: string, form: StudioForm): boolean {
  const asPlate = asPlateOf(form);
  return regionsNamed(text, form).length > 0 && readPlateEdit(text, asPlate, EMPTY) !== null;
}
const EMPTY: PlateLists = { supports: [], loads: [], regions: [] };
/** The coupon as the plate it would be: every region a plate of its shape has can be named, its tabs too (a coupon under a standard states
 * no tab length of its own, and the test gives it one). */
const asPlateOf = (form: StudioForm): StudioForm => ({ ...form, test: PLATE_TEST, tab_length: Number(form.tab_length) > 0 ? form.tab_length : "1" });
/** The plate regions a message names, on the coupon taken as a plate. */
export const regionsNamed = (text: string, form: StudioForm): string[] => regionsIn(plain(text), regionOptions(asPlateOf(form), EMPTY), []).regions;
/** Whether a message names a region a tension test does not act on, a side edge, the face or a hole: then it is no word about the coupon's
 * own pull, whatever else the coupon's patterns read in it ("pull the right edge with 2 kN"). */
export const namesOffAxis = (text: string, form: StudioForm): boolean => regionsNamed(text, form).some((name) => !/^(?:Edge|Tab)-(?:Top|Bottom)$/.test(name));

// ----------------------------------------------------------------------------------------------- from a tension coupon

type Built = Pick<Preview, "units" | "geometry" | "held" | "loaded">;

/** The tests held by two grips, which a plate's regions can hold the same way: a straight strip pulled or pushed, with or without a hole. */
const GRIPPED_TESTS = ["", "unnotched tension", "unnotched compression", "open-hole tension"];
/** Whether a coupon can be carried over to boundary conditions of the engineer's own: a strip of plies held by its grips. A dog-bone's
 * outline and one isotropic material are not a plate's to take (ADR-0054). */
export const canBecomePlate = (form: StudioForm): boolean =>
  GRIPPED_TESTS.includes((form.test ?? "").trim()) && !isIsotropic(form) && !(form.narrow_width ?? "").trim();

/**
 * A tension coupon as a plate held and loaded the same way (ADR-0089 amendment 8): the test's rows with the test "plate" and no standard,
 * and the coupon's own grips and pull as the plate's first boundary conditions and load. From the model the setup built (`built`, the
 * preview) where there is one: its size, what each grip holds and how far or how hard the top one is pulled. Without one, from the rows:
 * the bottom end fixed, the top end free to move along the coupon, and the pull the rows state. `carried` says each in a line. A form
 * that is no coupon yet (no material or no layup, and no model built) carries nothing: it is a plate to hold and load from nothing.
 */
function usual_pull(form: StudioForm, chosen: Record<string, string>): { control: string; value: number; dof: number; set: string } | null {
  const usual = formDefinition.tension && formDefinition.tension.units === unitsOf(form) ? formDefinition.tension : null;
  const control = (form.control ?? "").trim() || usual?.control || "displacement";
  const value = Number(chosen.value ?? (usual && control === usual.control ? usual.value : NaN));
  return Number.isFinite(value) && value !== 0 ? { control, value, dof: 2, set: "Grip-Top" } : null;
}

export function plateFromCoupon(form: StudioForm, built: Built | null, chosen: Record<string, string> = {}): { form: StudioForm; lists: PlateLists; carried: string[] } {
  const next: StudioForm = { ...withTest(form, PLATE_TEST).form, standard: NO_STANDARD, specimen: "" };
  const same = built && built.units === unitsOf(form) ? built : null;
  if (same) for (const key of ["length", "width", "tab_length"] as const) {
    const value = same.geometry[key];
    if (!(next[key] ?? "").trim() && typeof value === "number") next[key] = written(value);
  }
  // the element size the test chose stays, so the model is the test's until something is changed; with no check yet the package chooses
  const usual = String(fieldByKey.element_size?.defaults?.[unitsOf(form)] ?? fieldByKey.element_size?.default ?? "");
  if (!(next.element_size ?? "").trim() || next.element_size === usual) next.element_size = chosen.element_size ?? "";
  const tabs = Number(next.tab_length) > 0;
  const region = (set: string) => (/bottom/i.test(set) ? (tabs ? "Tab-Bottom" : "Edge-Bottom") : tabs ? "Tab-Top" : "Edge-Top");
  const supports: PlateSupport[] = [];
  const loads: PlateLoad[] = [];
  const grips = same ? same.held.filter((h) => /^Grip-(?:Bottom|Top)$/.test(h.set)) : [];
  if (!same && !tensionReady(form)) return { form: next, lists: { supports: [], loads: [], regions: [] }, carried: [] };
  if (grips.length) {
    for (const set of [...new Set(grips.map((h) => h.set))]) {
      const dofs = [...new Set(grips.filter((h) => h.set === set).flatMap((h) => h.dofs))].sort((a, b) => a - b);
      supports.push({ region: region(set), dofs, value: "" });
    }
  } else {
    supports.push({ region: region("Grip-Bottom"), dofs: [1, 2, 3, 4, 5, 6], value: "" }, { region: region("Grip-Top"), dofs: [1, 3, 4, 5, 6], value: "" });
  }
  const pull = same?.loaded && /^Grip-/.test(same.loaded.set) ? { control: same.loaded.control, value: same.loaded.value, dof: same.loaded.dof, set: same.loaded.set }
    : (form.value ?? "").trim() && Number.isFinite(Number(form.value)) ? { control: (form.control ?? "").trim() || "displacement", value: Number(form.value), dof: 2, set: "Grip-Top" }
    // no pull written and no model built (a row of the coupon still missing, or no answer): the pull the test is given when none is
    // written, which the Loads step already shows ("1 mm pull"), so what the engineer saw is what comes across
    : usual_pull(form, chosen);
  if (pull && pull.value) {
    const on = region(pull.set);
    if (pull.control === "force") loads.push({ region: on, kind: "force", dof: pull.dof, total: written(pull.value) });
    else {
      // the moved direction is its own entry with its value; the grip's hold keeps the others
      for (const s of supports) if (s.region === on) s.dofs = s.dofs.filter((d) => d !== pull.dof);
      supports.push({ region: on, dofs: [pull.dof], value: written(pull.value) });
    }
  }
  const labels = unitLabels(unitsOf(next));
  const carried = [
    ...supports.filter((s) => !s.value && s.dofs.length).map((s) => holdLine(s.region, s.dofs)),
    ...supports.filter((s) => s.value).map((s) => `${s.region}: moved ${s.value} ${labels.length} along ${DOF_WORDS[s.dofs[0]] ?? "y"}`),
    ...loads.map((l) => (l.kind === "force" ? `${l.region}: force of ${l.total} ${labels.force} along ${DOF_WORDS[l.dof] ?? "y"}` : "")),
  ].filter(Boolean);
  return { form: next, lists: { supports: supports.filter((s) => s.dofs.length), loads, regions: [] }, carried };
}

/** What the chat says once a tension coupon is carried over, under what was changed: whose the boundary conditions now are, and what
 * was kept of the test's. */
export const ownWords = (carried: string[]): string => "These are now your own boundary conditions, so the model no longer follows the tension test standard."
  + (carried.length ? ` Kept from the test: ${carried.join("; ")}.` : "")
  + (carried.some((line) => /^Edge-/.test(line)) ? " No tab length is set, so the ends are held along their edges." : "");
