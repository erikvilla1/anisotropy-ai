/** The parts of a wing a question asks about (ADR-0128 amendment 6): its skins, its webs, its spars and their caps, one or several, and what is
 * compared where it asks which goes first. Read by fixed words; what the parts' margins are is the page's to say (`lib/wing-chat.ts`). */
import { CHECK_NAMES, CHECK_WORDS, feMargins, type WingCase, type WingCheckName, type WingFeReport, type WingReport } from "./wing";

/** A part of the wing with margins of its own: a spar is its web and, on a wing with caps, its caps. */
export type PartNamed = "skin" | "web" | "spar" | "caps";
/** One way a part gives, where the question names it. */
export type PartWay = "buckling" | "strength" | null;
/** Which of the skins, or of the spars, a question names; empty where it names neither or both. */
export type PartSide = "upper" | "lower" | "front" | "rear";
/** A part and the way it gives, as a question that compares them names it. */
export type PartThing = { parts: PartNamed[]; way: PartWay; sides?: PartSide[] };
/** What a question of order asks: whether the thing goes `first` of all, or before `than` another; null is one the page has no margins of. */
export type PartOrder = { of: PartThing; than: PartThing | "all" | null };

const ADJECTIVES = String.raw`(?:(?:the|its|my|our|a|an|both|all|any|either|each|front|rear|upper|lower|top|bottom|wing(?:['’]?s)?|other)\s+)*`;
const CAPS = new RegExp(String.raw`\bspars?(?:['’]s?)?[\s-]+(?:caps?|flanges?)\b|\b(?:caps?|flanges?)\s+of\s+${ADJECTIVES}spars?\b|(?<=^|\b(?:the|its|both|all|any|and|or|front|rear|upper|lower|do|are|will|can)\s)(?:caps|flanges)\b(?!\s+(?:of|on|at)\b)`, "gi");
const WEBS = /\b(?:(?:spars?(?:['’]s?)?|shear)[\s-]*)?webs?\b/gi, SPARS = /\bspars?\b/gi, SKINS = /\bskins?\b/gi;
/** Where a part stands as a place or a condition, not as what is asked about: "the skin at the spar", "with the caps as given". */
const AS_A_PLACE = new RegExp(String.raw`\b(?:at|near|by|along|over|under|above|below|on|to|onto|from|beside|behind|around|off|against|with|without|given|including|next\s+to|close\s+to|ahead\s+of|meets?|joins?|than|before|after)\s+${ADJECTIVES}$`, "i");
const AS_GIVEN = new RegExp(String.raw`\b(?:with|without|given|including)\s+${ADJECTIVES}$`, "i");
const OF_THE_WING = /\b(?:do|does|did|is|are|will|would|can|could|has|have)\s+(?:the\s+|my\s+|our\s+|this\s+)?(?:whole\s+|entire\s+)?(?:wing|structure|box|design|airframe|it|everything)\b/i;
/** "What are the spar caps for?", "what does the web do?": what a part is, not how it does. */
const WHAT_IT_IS = /\bwhat(?:['’]?s|\s+(?:is|are))\b[^?]*\bfor\b|\bwhat\s+(?:do|does)\b[^?]*\b(?:do|mean)\b/i;
const BETWEEN = new RegExp(String.raw`\bbetween\s+${ADJECTIVES}(?:spars?|webs?|ribs?)\b`, "gi");

type Mention = { part: PartNamed; at: number; end: number; sides: PartSide[] };
const SIDE_WORDS: Record<string, PartSide> = { upper: "upper", top: "upper", lower: "lower", bottom: "lower", front: "front", forward: "front", rear: "rear", aft: "rear" };
/** The sides named right before a part, a pair of them ("the front and rear spars") being no one side. */
function sidesBefore(text: string): PartSide[] {
  const words = /((?:\b(?:upper|lower|top|bottom|front|rear|aft|forward|wing|and|or|the)\s+)+)$/i.exec(text)?.[1].toLowerCase().split(/\s+/).filter((word) => word in SIDE_WORDS).map((word) => SIDE_WORDS[word]) ?? [];
  const named = [...new Set(words)];
  return [named.filter((side) => side === "upper" || side === "lower"), named.filter((side) => side === "front" || side === "rear")].flatMap((pair) => (pair.length === 1 ? pair : []));
}
function mentions(text: string): Mention[] {
  let rest = text.replace(BETWEEN, (said) => " ".repeat(said.length)); // "the skin between the spars" is the skin
  const found: Mention[] = [];
  for (const [part, words] of [["caps", CAPS], ["web", WEBS], ["spar", SPARS], ["skin", SKINS]] as const) {
    rest = rest.replace(words, (said: string, ...more: unknown[]) => { const at = more.find((m) => typeof m === "number") as number; found.push({ part, at, end: at + said.length, sides: sidesBefore(text.slice(0, at)) }); return " ".repeat(said.length); });
  }
  return asOne(text, found.sort((a, b) => a.at - b.at));
}
/** Two things only where a word between them lists or compares them: "the web and the spar", "the web, the spar", "the spar with its caps". */
const TWO_THINGS = new RegExp(String.raw`\b(?:and|or|nor|not|plus|with|without|includ\w+|as\s+well\s+as|than|before|after|but|while|then|until|once|when|if)\b|[&/+]|^\s*,\s*${ADJECTIVES}$`, "i");
/** "The web of the rear spar", "the web part of the spar", "does the spar hold in its web?": one part, the web, on the spar's side. */
function asOne(text: string, found: Mention[]): Mention[] {
  const gone = new Set<Mention>();
  found.forEach((a, i) => {
    const b = found[i + 1], between = b ? text.slice(a.end, b.at) : "";
    if (!b || (a.part === "spar") === (b.part === "spar") || a.part === "skin" || b.part === "skin") return;
    if (TWO_THINGS.test(between)) return;
    const [part, spar] = a.part === "spar" ? [b, a] : [a, b];
    part.sides = [...new Set([...part.sides, ...spar.sides])];
    gone.add(spar);
  });
  return found.filter((m) => !gone.has(m));
}
/** The parts one after the other, a web, a spar and its caps taken as the spar where more than one of them is named. */
function distinct(found: readonly Mention[]): PartNamed[] {
  const named = [...new Set(found.map((m) => m.part))], spar = named.filter((part) => part !== "skin");
  if (spar.length < 2) return named;
  return named.includes("skin") ? (named[0] === "skin" ? ["skin", "spar"] : ["spar", "skin"]) : ["spar"];
}

/** The side all the mentions of `parts` name, or none. */
function sidesOf(found: readonly Mention[], parts: readonly PartNamed[]): PartSide[] {
  const own = found.filter((m) => parts.includes(m.part) || (parts.includes("spar") && m.part !== "skin"));
  return own.length ? own[0].sides.filter((side) => own.every((m) => m.sides.includes(side))) : [];
}
/** The side a question names with one of its parts: "the rear spar". */
export const sidesAsked = (text: string, part: PartNamed): PartSide[] => sidesOf(mentions(text).filter((m) => !AS_A_PLACE.test(text.slice(0, m.at))), [part]);

/** The parts a question asks about, in the order it names them; empty where it asks of the wing, or of none of them. */
export function partsAsked(text: string): PartNamed[] {
  if (WHAT_IT_IS.test(text)) return [];
  const all = mentions(text), asked = all.filter((m) => !AS_A_PLACE.test(text.slice(0, m.at)));
  if (asked.length) return distinct(asked);
  return distinct(OF_THE_WING.test(text) ? all.filter((m) => !AS_GIVEN.test(text.slice(0, m.at))) : all);
}
/** Whether one of the parts named is enough for a yes: "the skin or the web", not "both the skin and the web". */
export const anyOfThem = (text: string): boolean => /\bor\b/i.test(text) && !/\band\b/i.test(text);
/** "Neither the skin nor the web": what a yes would mean is not plain. */
export const neither = (text: string): boolean => /\bneither\b|\bnor\b/i.test(text);

/** "Does the skin buckle or the web break?" names a way for each part, which one reading of the ways does not follow. */
export const twoWays = (text: string): boolean => /\bbuckl/i.test(text) && /\b(?:br(?:ea|o)k|crack|snap|tear|ruptur|strength|pl(?:y|ies))/i.test(text);
export const wayNamed = (text: string): PartWay => (/\bbuckl/i.test(text) ? "buckling" : /\bstrength\b|\bplies\b|\bply\b/i.test(text) && !/\bmargin\b/i.test(text) ? "strength" : null);
/** A question of what goes first. "The lowest margin of the skin" and "the first ply" ask of no order. */
const FIRST = /\bfirst\b(?!\s+(?:pl(?:y|ies)|ribs?|cases?|gusts?|bays?|stations?|times?|half|third|part\s+of|\d))|\bgovern|\bcritical\b|\bweakest\b|\bworst\b(?!\s+(?:cases?|gusts?|loads?|margins?\s+(?:of|in|for|on)))|\b(?:lowest|smallest|least)\s+margins?\b(?!\s+(?:of|in|for|on)\b)|\blowest\s+of\s+all\b/i;
const EARLIER = /\b(?:before|sooner\s+than|earlier\s+than|ahead\s+of|weaker\s+than|(?:a\s+)?(?:lower|smaller|less)\s+(?:margin\s+)?than)\b/i, LATER = /\b(?:after|later\s+than|stronger\s+than|(?:a\s+)?(?:higher|larger|bigger|greater|more)\s+(?:margin\s+)?than)\b/i;
/** What stands behind "before" where a load, a time or a number is meant, not a part. */
const NOT_A_PART = /^\s+(?:(?:the|its|a|an|we|i|you|reaching|it\s+reaches)\s+)*(?:(?:ultimate|limit|proof|design|full|applied|rated)\b|loads?\b|factor|zero\b|\d|flight\b|fly|take|land|years?\b|cycles?\b)/i;

/** "Will the web hold after the skin fails?" asks what is left once a part has gone, which is no case the page has worked, and no question of order. */
const STILL_HOLDS = /\b(?:hold|surviv|carr(?:y|ies)|withst|resist|stand|stay|remain|pass|work|take|bear)\w*|\b(?:ok|okay|fine|safe|safely|good|enough|intact|still)\b/i;

/** "Will the web fail after the skin fails?", "the skin and then the web": the same, and a Yes would be read as the web failing. */
const ONCE_GONE = /\b(?:after|then)\b/i;

/** "Is the skin the only part that fails?", "does the web fail last?", "do both fail at the same load?", "does the skin fail in every case?" ask of the others,
 * of the order or of every case at once, which one lowest margin does not answer. */
const OF_THE_OTHERS = /\b(?:only|just|solely|merely|alone)\b(?!\s+(?:at|by|about|under|over|below|above|to|the\s+(?:limit|ultimate|proof)|twice|half|\d))|\blast\b(?!\s+pl(?:y|ies)\b)|\bsame\s+(?:loads?|time|margins?|point|moment|factor|case)\b|\bsimultaneous/i;
const EVERY_CASE = /\b(?:every|all|each)\s+(?:(?:of\s+)?(?:the|its|these)\s+)?(?:\d+\s+)?(?:(?:load|flight|gust)\s+)?(?:cases?|conditions?)\b/i, FAILING = /\b(?:fail|br(?:ea|o)k|crack|buckl|short|negative|unsafe|give)/i;

/** What a question of the parts `asked` compares, or null where it asks of no order. */
export function orderAsked(text: string, asked: readonly PartNamed[]): PartOrder | null {
  if (!asked.length) return null;
  if (OF_THE_OTHERS.test(text) || (EVERY_CASE.test(text) && FAILING.test(text))) return { of: { parts: [...asked], way: wayNamed(text) }, than: null };
  const earlier = EARLIER.exec(text), later = LATER.exec(text), at = earlier ?? later;
  if (at && !NOT_A_PART.test(text.slice(at.index + at[0].length))) {
    const left = text.slice(0, at.index), right = text.slice(at.index + at[0].length), inLeft = mentions(left), inRight = mentions(right), a = distinct(inLeft), b = distinct(inRight);
    const one: PartThing = { parts: a.length ? a : [...asked], way: wayNamed(left), sides: sidesOf(inLeft, a) };
    // "does the skin buckle before it breaks?" compares two ways of one part
    const way: PartWay = wayNamed(right) ?? (one.way === "buckling" && /\b(?:break|fail|crack|tear|snap)/i.test(right) && !b.length ? "strength" : null);
    const other: PartThing | null = b.length ? { parts: b, way, sides: sidesOf(inRight, b) } : way && /\b(?:it|they|its|their)\b/i.test(right) ? { ...one, way } : null;
    if (!a.length || STILL_HOLDS.test(text) || ONCE_GONE.test(text)) return { of: one, than: null };
    return earlier || !other ? { of: one, than: other } : { of: other, than: one };
  }
  if (asked.length > 1 && ONCE_GONE.test(text)) return { of: { parts: [...asked], way: wayNamed(text) }, than: null };
  return FIRST.test(text) ? { than: STILL_HOLDS.test(text) ? null : "all", of: { parts: [...asked], way: wayNamed(text), sides: asked.length === 1 ? sidesAsked(text, asked[0]) : [] } } : null;
}

const PART = String.raw`(?:(?:shear\s+)?webs?(?:\s+(?:part|panels?|plates?))?\s+(?:of|in)\s+(?:the\s+)?(?:front\s+|rear\s+)?spars?|spars?(?:['’]s?)?[\s-]+(?:caps?|flanges?|webs?)|shear\s+webs?|(?:caps?|flanges?)\s+of\s+the\s+spars?|webs?|(?<=^|\b(?:the|its|both|all|any|and|or|front|rear|upper|lower|do|are|will|can)\s)(?:caps|flanges)(?!\s+(?:of|on|at)\b)|spars?|skins?)`;
/** The question with its parts put as the wing, as the gate reads it: "do the skin and the webs hold?" is "do the wing hold?", and "does the
 * skin fail before the web?" is "does the wing fail first?". A side named with a part ("the lower skin") goes with it: the answer has told the
 * sides apart. Buckling reads as failing: the answer has taken the buckling margins alone. */
export function partsAsWing(text: string): string {
  const word = "(?:upper|lower|front|rear|top|bottom|aft|forward)", side = String.raw`(?:${word}\s+(?:(?:and\s+)?${word}\s+)?)?`, one = String.raw`(?:(?:the|its|all|both|any|either|wing)\s+)*${side}${PART}`;
  return text.replace(new RegExp(String.raw`\b(?:the\s+)?strength\s+of\s+(?=(?:the\s+)?${PART}\b)`, "gi"), "").replace(new RegExp(String.raw`(?<=\b${PART})(?:['’]s?)?\s+(?:strength|buckling|margins?)\b(?=\s+(?:lower|smaller|less|higher|larger|bigger|greater|more|than|the|\?|$))`, "gi"), "")
    .replace(new RegExp(String.raw`\b(?:(?:both|either|whether)\s+)?${one}(?:(?:\s*,\s*|\s+)(?:and\s+|or\s+)?${one})*\b(?:\s+all\b)?`, "gi"), "the wing")
    .replace(/\s+(?:before|after|(?:sooner|earlier|later|weaker|stronger|lower|smaller|higher|larger|bigger|greater)\s+than|ahead\s+of)\s+(?:the\s+wing(?:\s+(?:do|does|fails?|breaks?|buckles?))?|(?:it|they)\s+\w+)\b/gi, " first").replace(/\bfirst\s+(?:do|does|fails?|breaks?|buckles?)\b/gi, "first")
    .replace(/\bbuckl(es?|ed|ing)\b/gi, (_, end: string) => (end === "e" ? "fail" : `fail${end === "es" ? "s" : end}`));
}

// ------------------------------------------------------------------------------------------------ what the page holds of the parts

type Atom = "skin" | "web" | "caps" | "rib" | "other";
/** One margin of the wing at ultimate load, by hand or by the finite element check: the part it is `of`, null where the engine names only two
 * of which one has it; the parts whose own margin is no lower than it (`atLeast`), since of parts checked together only the lower is named. `member` is the wall
 * it is said of, null where the check names none: of two walls of a part, too, only the lower is named. */
export type PartMargin = { what: string; margin: number; way: "buckling" | "strength" | "core"; of: Atom | null; atLeast: Atom[]; member: string | null; hand: { check: WingCheckName; case: WingCase } | null };
/** The question with the spar's caps, where they alone are asked of, put as the wing: the gate judges them as it does the wing. */
export const capsAsWing = (text: string): string => text.replace(CAPS, "wing");
export const isCap = (member: string | null): boolean => /\bcaps?\b/i.test(member ?? "");

/** Every margin the page has of the wing, the lowest of each kind first. */
export function marginsOf(report: WingReport, check: WingFeReport | null, caps: boolean, cored: readonly ("skin" | "web")[]): PartMargin[] {
  const found: PartMargin[] = [];
  for (const c of report.cases) for (const name of CHECK_NAMES) {
    const worked = c.checks[name], margin = worked?.margin_ultimate;
    if (margin === null || margin === undefined || !Number.isFinite(margin)) continue;
    const cap = name === "skin plies" && isCap(worked.member), of: Atom = cap ? "caps" : name.startsWith("skin") ? "skin" : "web";
    found.push({ what: cap ? "spar cap strength" : CHECK_WORDS[name].toLowerCase(), margin, way: name.endsWith("buckling") ? "buckling" : "strength", of, atLeast: name === "skin plies" && caps ? [cap ? "skin" : "caps"] : [], member: worked.member, hand: { check: name, case: c } });
  }
  for (const f of check ? feMargins(check) : []) {
    const two: Atom[] = f.of === "skin" && caps ? ["skin", "caps"] : f.of === "core" && cored.length > 1 ? ["skin", "web"] : [];
    const of: Atom | null = two.length ? null : f.of === "core" ? cored[0] ?? "other" : /\bskin\b/.test(f.of) ? "skin" : /\b(?:web|spar)\b/.test(f.of) ? "web" : /\brib\b/.test(f.of) ? "rib" : "other";
    found.push({ what: f.what, margin: f.margin, way: f.of === "core" ? "core" : f.what.endsWith("buckling") ? "buckling" : "strength", of, atLeast: two, member: f.of.startsWith("buckling of the ") ? f.of.slice(16) : null, hand: null });
  }
  return found.sort((a, b) => a.margin - b.margin);
}

const atomsOf = (parts: readonly PartNamed[]): Atom[] => parts.flatMap((part): Atom[] => (part === "spar" ? ["web", "caps"] : [part]));
/** Whether a wall is the one on the sides asked of; null where the page does not say which wall it is. */
export const onSides = (member: string | null, sides: readonly PartSide[]): boolean | null => (!sides.length ? true : member === null || !/\b(?:upper|lower|front|rear)\b/i.test(member) ? null
  : sides.every((side) => new RegExp(String.raw`\b${side}\b`, "i").test(member)));
type Place = "own" | "no lower" | "one of two" | "none";
function placeOf(m: PartMargin, thing: PartThing): Place {
  const atoms = atomsOf(thing.parts), sides = thing.sides ?? [];
  if (thing.way !== null && thing.way !== m.way) return "none";
  if (m.of === null) return m.atLeast.every((atom) => atoms.includes(atom)) && !sides.length ? "own" : m.atLeast.some((atom) => atoms.includes(atom)) ? "one of two" : "none";
  if (!atoms.includes(m.of)) return m.atLeast.some((atom) => atoms.includes(atom)) ? "no lower" : "none";
  const on = onSides(m.member, sides);
  return on === null ? "one of two" : on ? "own" : "no lower";
}
/** The margins that are of a thing for sure, and those that may be or that it is no lower than; `rest` turns it round, to all that it is not. */
export function marginsFor(all: readonly PartMargin[], thing: PartThing, rest = false): { own: PartMargin[]; maybe: PartMargin[] } {
  const own: PartMargin[] = [], maybe: PartMargin[] = [];
  for (const m of all) {
    const place = placeOf(m, thing);
    if (!rest ? place === "own" : place === "none" || place === "no lower") own.push(m);
    else if (rest ? place === "one of two" || (thing.sides ?? []).length > 0 || m.atLeast.some((atom) => !atomsOf(thing.parts).includes(atom)) : place !== "none") maybe.push(m);
  }
  return { own, maybe };
}
/** The same for several things together: a margin of one of two parts is theirs where both are among them. */
export function marginsForAll(all: readonly PartMargin[], things: readonly PartThing[]): { own: PartMargin[]; maybe: PartMargin[] } {
  const each = things.map((thing) => marginsFor(all, thing)), whole = atomsOf(things.filter((thing) => !(thing.sides ?? []).length).flatMap((thing) => thing.parts)), way = things[0]?.way ?? null;
  const own = all.filter((m) => each.some((one) => one.own.includes(m)) || (m.of === null && (way === null || way === m.way) && m.atLeast.every((atom) => whole.includes(atom))));
  return { own, maybe: all.filter((m) => !own.includes(m) && each.some((one) => one.maybe.includes(m))) };
}

/** Which of two things goes first by their margins: true the first of them, false the other, null where the margins do not tell. */
export function goesFirst(all: readonly PartMargin[], order: PartOrder): boolean | null {
  if (!order.than) return null;
  const a = marginsFor(all, order.of), b = order.than === "all" ? marginsFor(all, order.of, true) : marginsFor(all, order.than);
  const low = (of: PartMargin[]) => (of.length ? of[0].margin : Infinity), ownA = low(a.own), ownB = low(b.own), lowA = Math.min(ownA, low(a.maybe)), lowB = Math.min(ownB, low(b.maybe));
  if (lowA === Infinity || (lowB === Infinity && order.than !== "all")) return null; // the page has no margin of one of them
  if (ownA === Infinity && ownB === Infinity) return null; // the one margin it has is of both
  if (Math.abs(ownA - ownB) < 0.0005) return null; // the two read the same
  return ownA < ownB ? (ownA <= lowB ? true : null) : ownB <= lowA ? false : null;
}
