/** The wing's CAD assistant (ADR-0156, slice 5 of the CAD plan): short sentences about the wing's shape are read here by fixed patterns into
 * the typed shape changes the API previews (`/v1/wings/shape-changes`, ADR-0150), at once and with no model. A number is passed as the
 * engineer wrote it, with the unit they wrote: "20 % longer" is the factor 1.2, "20 mm aft" the amount 20 mm, "at 22 %" a share of the
 * chord, and the API works out every new size (ADR-0001). What the wing template has not got (sweep, taper, a winglet) and the thickness,
 * which the plies give, are refused in plain words. Pure, so the question banks (`tests/assistant-questions/cad-wing-shape.json`) try the
 * very reading the page makes. */
import { OTHERS_LINES, PRIVATE_TITLES, privateAsked, type PrivateTopic } from "./chat-private";
import { percentFactor, plainCad, unitOf } from "./cad-chat";
import { lengthText, percentText, sizeOf, summaryWords, wingJudgedWords, wingSendHeld, type WingShapeChange, type WingShapeMap, type WingSize } from "./cad-wing";
import { marginText, shown } from "./wing";
import { readIntent } from "./work-intent";

/** Every way the wing's CAD assistant answers a message, in the order `routeWingCadAsk` tries them. The question banks ask at least one
 * question that takes each (ADR-0121). */
export const WING_CAD_ROUTES = ["wing-cad-private", "wing-cad-apply", "wing-cad-ignore", "wing-cad-section", "wing-cad-check", "wing-cad-summary",
  "wing-cad-ribs", "wing-cad-sizes", "wing-cad-change", "wing-cad-ask", "wing-cad-refused", "wing-cad-unread"] as const;
export type WingCadRoute = (typeof WING_CAD_ROUTES)[number];

export type WingCadAsk =
  | { route: "wing-cad-private"; topic: PrivateTopic } // a key, the hidden prompt or another person's work: fixed words, never a model (ADR-0139)
  | { route: "wing-cad-apply" } // "apply", "yes": the change shown over the wing is applied
  | { route: "wing-cad-ignore" } // "no": the change shown is put away
  | { route: "wing-cad-section"; target: "fea" | "laminate" | "cad" } // the wing in FEA, Laminate, or CAD for a coupon or a plate
  | { route: "wing-cad-check" } // whether the wing can be made from its sizes
  | { route: "wing-cad-summary"; asked: "margin" | "mass" | "deflection" | "frequency" | "passes" } // the hand calculation's numbers
  | { route: "wing-cad-ribs" } // where the ribs are
  | { route: "wing-cad-sizes"; keys: string[] } // the wing's sizes, all or those named
  | { route: "wing-cad-change"; changes: WingShapeChange[] } // typed changes, previewed over the wing
  | { route: "wing-cad-ask"; question: string } // a change that needs what the message did not give
  | { route: "wing-cad-refused"; reason: string } // a change the wing template cannot make
  | { route: "wing-cad-unread"; part: string | null }; // nothing here reads it

// ------------------------------------------------------------------------------------------------------------- the words

const NUM = String.raw`(\d+(?:\.\d+)?|\.\d+)`;
const UNITS = String.raw`mm|millimet(?:er|re)s?|cm|centimet(?:er|re)s?|m|met(?:er|re)s?|in|inch(?:es)?|ft|feet|foot`;
/** A length as written: its number, then its unit if one was written. */
const LEN = String.raw`${NUM}(?:\s*(${UNITS})(?![a-z]))?`;
/** A place as written: its number, then a unit or a percentage. */
const AT = String.raw`${NUM}(?:\s*(%|${UNITS})(?![a-z]))?`;
const GROW = /\b(longer|wider|bigger|larger|increase[sd]?|grow|extend|lengthen|widen|deeper|more|stretch)\b/;
const SHRINK = /\b(shorter|narrower|smaller|decrease[sd]?|reduce[sd]?|shrink|trim|cut|shorten|narrow|less)\b/;
const AFT = /\b(aft|back(?:wards?)?|rearwards?|towards? the trailing edge)\b/;
const FORE = /\b(forwards?|fore|ahead|towards? the leading edge)\b/;
/** The size names that are a direction too ("longer" is the half span's, "wider" the chord's): a size named outright wins over them. */
const DIRECTION_NAME = /^(longer|shorter|wider|narrower|deeper)$/;
const THICKNESS = /\b(thick(?:er|ness)?|thin(?:ner)?)\b/;
/** What a straight wing of one chord has not got, as the engineer may name it. */
const NOT_IN_TEMPLATE = /\b(sweep(?:back)?|swept|taper(?:ed)?|dihedral|anhedral|twist(?:ed)?|washout|winglets?|flaps?|slats?|fuel tanks?|tip tanks?|fillets?|cut-?outs?|holes?|stringers?|stiffeners?|elliptic(?:al)?)\b/;
const MASS_NOUN: Record<string, string> = { sweep: "Sweep", sweepback: "Sweep", swept: "Sweep", taper: "Taper", tapered: "Taper", dihedral: "Dihedral",
  anhedral: "Anhedral", twist: "Twist", twisted: "Twist", washout: "Washout", elliptic: "An elliptical planform", elliptical: "An elliptical planform" };
const REMOVE = /\b(remove|removing|delete|drop|get rid of|lose)\b|\btake\b.*\b(?:out|away|off)\b|\bno ribs\b|\bwithout (?:the |any )?ribs\b/;
const ADD = /\b(add|adding|put|place|insert|another|extra|new|one more)\b/;
const MOVE = /\b(move|shift|slide|put|place|bring)\b/;
const ORDINALS: Record<string, number> = { first: 1, second: 2, third: 3, fourth: 4, fifth: 5, sixth: 6, seventh: 7, eighth: 8, ninth: 9, tenth: 10 };

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const capital = (s: string) => `${s[0].toUpperCase()}${s.slice(1)}`;
const shortLabel = (size: WingSize | null, key: string) => (size?.label ?? key).replace(/\s*\(.*\)$/, "");

/** The message as the patterns read it: the CAD page's mending (`plainCad`), and the wing's own typos and spellings. */
export function plainWing(text: string): string {
  return plainCad(text).replace(/\b(wign|wnig|wimg|wingg)\b/g, "wing").replace(/\b(chrod|cord|chrd|chor)\b/g, "chord").replace(/\b(sapr|spra|sparr)\b/g, "spar")
    .replace(/\b(airfoli|aifoil|arifoil|airfol)\b/g, "airfoil").replace(/\b(halfspan|half-span|semispan)\b/g, "half span").replace(/\b(rbi|rbis)\b/g, (w) => (w === "rbi" ? "rib" : "ribs"));
}

/** The sizes a clause names, by the names the API gives each (`names`), the longest first and each taken out once matched; a size named
 * outright ("the chord longer") wins over one named by a direction ("longer" alone is the half span). */
export function wingSizesNamed(clause: string, shape: WingShapeMap): string[] {
  let rest = ` ${clause} `;
  const found: string[] = [];
  const names = shape.sizes.flatMap((s) => s.names.map((name) => ({ key: s.key, name: name.toLowerCase() }))).sort((a, b) => b.name.length - a.name.length);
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
  return found;
}

type Read = { changes: WingShapeChange[] } | { ask: string } | { refused: string } | null;
/** The ribs as the clauses before left them: on or off, and how many. */
type RibState = { on: boolean; count: number };

function unitPart(word: string | undefined): { unit?: string } {
  if (!word) return {};
  return { unit: word === "%" ? "%" : unitOf(word) };
}

/** The examples of a length in the wing's own unit. */
function examples(shape: WingShapeMap | null): { chord: string; rib: string; spar: string; amount: string } {
  const unit = shape?.units.length ?? "m";
  if (unit === "in") return { chord: "18 in", rib: "48 in", spar: "1 in", amount: "6 in" };
  if (unit === "ft") return { chord: "1.5 ft", rib: "4 ft", spar: "1 in", amount: "0.5 ft" };
  return { chord: "500 mm", rib: "1.2 m", spar: "20 mm", amount: "0.2 m" };
}

/** What the wing's CAD assistant offers as examples, in the wing's own unit. */
export function wingCadExamples(shape: WingShapeMap | null): string[] {
  const e = examples(shape);
  return ["“make the wing 20 % longer”", `“chord ${e.chord}”`, "“move the front spar to 22 %”", `“add a rib at ${e.rib}”`, "“remove rib 3”", "“NACA 4415”"];
}

/** The word that grows or shrinks a size, for a question back ("How much longer?"): the engineer's own word when they gave one. */
function directionWord(key: string | null, grow: boolean, clause = ""): string {
  const own = /\b(longer|shorter|wider|narrower|deeper)\b/.exec(clause)?.[1];
  if (own && ["longer", "wider", "deeper"].includes(own) === grow) return own;
  if (key === "chord" || key === "front_cap_width" || key === "rear_cap_width") return grow ? "wider" : "narrower";
  if (key === "rib_spacing") return grow ? "further apart" : "closer";
  return grow ? "longer" : "shorter";
}

function whichSize(shape: WingShapeMap): string {
  const names = shape.sizes.filter((s) => s.key !== "airfoil" && s.key !== "span").map((s) => shortLabel(s, s.key).toLowerCase());
  return `Which size: the ${names.slice(0, -1).join(", the ")} or the ${names[names.length - 1]}?`;
}

/** The spar caps: their widths are sizes when the wing has them; adding or taking them away is the Layup step's, with their plies. */
function readCaps(clause: string, shape: WingShapeMap): Read {
  if (!/\bcaps?\b/.test(clause)) return null;
  const feature = shape.features.find((f) => f.id === "spar_caps");
  const fixed = capital(feature?.fixed ?? "spar caps are added or taken away on the Layup step, with their plies; CAD changes their widths");
  if (!sizeOf(shape, "front_cap_width") || !sizeOf(shape, "rear_cap_width")) return { refused: `This wing has no spar caps. ${fixed}.` };
  if (REMOVE.test(clause) || /\b(add|put)\b/.test(clause)) return { refused: `${fixed}.` };
  return null;
}

/** The number of the rib a clause names: "rib 3", "the third rib", "the root rib", "the tip rib"; null when it names none. */
function ribNumber(clause: string, ribs: RibState): number | null {
  const n = /\brib\s*(?:no\.?\s*|number\s*|#\s*)?(\d+)(?![.\d])(?!\s*(?:%|mm|cm|m|in|ft|met|inch|feet|foot)\b)/.exec(clause);
  if (n) return Number(n[1]);
  const ordinal = /\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|(\d+)(?:st|nd|rd|th))\s+rib\b/.exec(clause);
  if (ordinal) return ordinal[2] ? Number(ordinal[2]) : ORDINALS[ordinal[1]];
  if (/\b(?:root(?:'s)? rib|rib at the root|innermost rib)\b/.test(clause)) return 1;
  if (/\b(?:tip(?:'s)? rib|rib at the tip|last rib|outermost rib)\b/.test(clause)) return ribs.count || null;
  return null;
}

/** The ribs: one added, moved or removed by its number from the root; all of them off; or placed by a spacing. */
function readRibs(clause: string, shape: WingShapeMap, ribs: RibState): Read {
  const e = examples(shape);
  const spacing = new RegExp(String.raw`\bevery\s+${LEN}`).exec(clause) ?? new RegExp(String.raw`\b${LEN}\s+apart\b`).exec(clause)
    ?? new RegExp(String.raw`\b(?:rib spacing|rib pitch|distance between (?:the )?ribs|spac(?:e|ing|ed) (?:the )?ribs?)\b\s*(?:to|=|:|of|at|is|be)?\s*${LEN}`).exec(clause);
  if (!/\bribs?\b/.test(clause) && !spacing) return null;
  const n = ribNumber(clause, ribs);
  const at = new RegExp(String.raw`\b(?:to|at)\s+${AT}`).exec(clause) ?? new RegExp(String.raw`\b${AT}\s+from the root\b`).exec(clause);
  if (n !== null) {
    if (REMOVE.test(clause) && !/\b(?:to|at)\s+\d/.test(clause)) return { changes: [{ action: "remove_rib", rib: n }] };
    if (at) return { changes: [{ action: "move_rib", rib: n, at: at[1], ...unitPart(at[2]) }] };
    const by = new RegExp(String.raw`${AT}\s*(?:further\s+|farther\s+)?(outboard|inboard|outwards?|inwards?|out|in|towards? the tip|towards? the root)\b`).exec(clause);
    if (by) {
      const minus = /^(inboard|inwards?|in|towards? the root)$/.test(by[3]);
      return { changes: [{ action: "move_rib", rib: n, by: `${minus ? "-" : ""}${by[1]}`, ...unitPart(by[2]) }] };
    }
    if (MOVE.test(clause)) return { ask: `Where to? For example: “move rib ${n} to ${e.rib}”, or “move rib ${n} 100 mm outboard”.` };
    return null;
  }
  // "ribs 20 % closer", "space the ribs 100 mm further apart"
  const closer = /\bribs?\b.*\b(closer|nearer)\b/.test(clause), apart = /\b(?:further|farther|wider|more widely)(?: apart)?\b/.test(clause) && /\bribs?\b/.test(clause);
  if ((closer || apart) && !spacing) {
    if (!ribs.on) return { refused: "The wing has no ribs yet. Give them a spacing: “ribs every 0.5 m”." };
    if (shape.ribs?.by !== "spacing") return { refused: "The ribs are placed one by one, so they have no spacing to change. Give them one, “ribs every 0.4 m”, or move a rib." };
    const pct = /(\d+(?:\.\d+)?)\s*%/.exec(clause);
    if (pct) {
      const factor = percentFactor(pct[1], closer ? -1 : 1);
      return factor === null ? { refused: "That leaves no space between the ribs." } : { changes: [{ action: "scale", size: "rib_spacing", factor }] };
    }
    const by = new RegExp(String.raw`\b${LEN}`).exec(clause);
    if (by) return { changes: [{ action: "add", size: "rib_spacing", value: `${closer ? "-" : ""}${by[1]}`, ...unitPart(by[2]) }] };
    return { ask: `How much ${closer ? "closer" : "further apart"}? For example: “ribs 20 % ${closer ? "closer" : "further apart"}”, or “ribs every 0.4 m”.` };
  }
  if (spacing) {
    const value = spacing[1], unit = unitPart(spacing[2]);
    return ribs.on ? { changes: [{ action: "set", size: "rib_spacing", value, ...unit }] }
      : { changes: [{ action: "feature", feature: "ribs", on: true, sizes: { rib_spacing: value }, ...unit }] };
  }
  if (/\bribs\b/.test(clause) && REMOVE.test(clause)) {
    return ribs.on ? { changes: [{ action: "feature", feature: "ribs", on: false }] } : { refused: "The wing has no ribs to take away." };
  }
  if (/\brib\b/.test(clause) && (ADD.test(clause) || at)) {
    if (!ribs.on) return { ask: `How far apart are the ribs? The wing has none yet: for example, “ribs every ${e.rib === "1.2 m" ? "0.5 m" : e.rib}”.` };
    if (at) return { changes: [{ action: "add_rib", at: at[1], ...unitPart(at[2]) }] };
    return { ask: `Where along the half span? For example: “add a rib at ${e.rib}”, or “at 60 %” of the half span.` };
  }
  if (/\bribs\b/.test(clause) && ADD.test(clause) && !ribs.on) return { ask: `How far apart are the ribs? For example: “ribs every ${e.rib === "1.2 m" ? "0.5 m" : e.rib}”.` };
  return null;
}

/** The airfoil by its NACA four-digit name. */
function readAirfoil(clause: string): Read {
  const four = /\bnaca[\s-]*(\d{4})\b/.exec(clause) ?? /\b(?:airfoil|aerofoil|profile)\b\D*\b(\d{4})\b/.exec(clause);
  if (four) return { changes: [{ action: "set", size: "airfoil", value: `naca-${four[1]}` }] };
  if (/\bnaca[\s-]*(?:\d{5,6}|\d{1,3})\b/.test(clause) || /\b(?:clark|eppler|selig|wortmann|six-series)\b/.test(clause)) {
    return { refused: "Only NACA four-digit airfoils for now, such as NACA 2412. Give one by its four digits: “NACA 4415”." };
  }
  if (/\b(?:airfoil|aerofoil|profile)\b/.test(clause) && /\b(change|use|swap|switch|make|set)\b/.test(clause)) {
    return { ask: "Which airfoil? Give a NACA four-digit name, for example “NACA 4415”." };
  }
  return null;
}

/** A size changed by one clause: by a percent or a factor, by an amount, or to a value. A spar moves along the chord: to a share of it
 * ("to 22 %"), or by a length or a share aft or forward. */
function readSize(clause: string, shape: WingShapeMap): Read {
  const e = examples(shape);
  const named = wingSizesNamed(clause, shape);
  // one size a clause, the first named; "the spar caps" with no side named is both caps' widths
  const first = named.find((k) => k !== "airfoil" && k !== "rib_spacing") ?? (named.length === 1 ? named[0] : null);
  const keys = first ? [first] : /\bcaps?\b/.test(clause) ? ["front_cap_width", "rear_cap_width"].filter((k) => sizeOf(shape, k)) : [];
  const key = keys[0] ?? null;
  const spar = key === "front_spar" || key === "rear_spar";
  const grow = GROW.test(clause), shrink = SHRINK.test(clause);
  const aft = AFT.test(clause), fore = FORE.test(clause);
  const directed = spar ? aft !== fore || grow !== shrink : grow !== shrink;
  const sign: 1 | -1 = spar ? (fore && !aft ? -1 : 1) : shrink && !grow ? -1 : 1;
  const each = (change: (k: string) => WingShapeChange): Read => ({ changes: keys.map(change) });
  const label = (k: string) => shortLabel(sizeOf(shape, k), k).toLowerCase();

  // "20 % longer", "the front spar to 22 %", "the rear spar 5 % aft"
  const percent = /(\d+(?:\.\d+)?)\s*%/.exec(clause);
  if (percent) {
    if (!key) return directed ? { ask: whichSize(shape) } : null;
    if (key === "airfoil") return null;
    if (spar) {
      const moved = directed && !/\b(?:to|at)\s+\d/.test(clause);
      return each((k) => (moved ? { action: "add", size: k, value: `${sign < 0 ? "-" : ""}${percent[1]}`, unit: "%" } : { action: "set", size: k, value: percent[1], unit: "%" }));
    }
    if (!directed) return { ask: `${percent[1]} % more or less? For example: “${percent[1]} % ${directionWord(key, true)}” or “${percent[1]} % ${directionWord(key, false)}”.` };
    const factor = percentFactor(percent[1], sign);
    if (factor === null) return { refused: `That leaves no ${label(key)}.` };
    return each((k) => ({ action: "scale", size: k, factor }));
  }
  // "twice the chord", "half span x1.2", "scale the half span by 1.2", "1.5 times longer"
  const times = /\b(twice|double|halve|triple|three times)\b/.exec(clause) ?? /\bhalf\b(?!\s*span)\s+(?:as|the)\b/.exec(clause)
    ?? /\b(?:scale|multiply)\b.*?\bby\s+(\d+(?:\.\d+)?)\b/.exec(clause) ?? /\bby a factor (?:of\s+)?(\d+(?:\.\d+)?)\b/.exec(clause)
    ?? /(\d+(?:\.\d+)?)\s*(?:x|times)\s+(?:as\b|longer|wider|bigger|larger)/.exec(clause) ?? /(?:^|\s)[x*]\s*(\d+(?:\.\d+)?)\b/.exec(clause);
  if (times) {
    if (!key) return { ask: whichSize(shape) };
    if (spar || key === "airfoil") return { refused: "A spar's place is a share of the chord, so it isn't scaled. Move it to a share, “to 30 %”, or by a length, “20 mm aft”." };
    const word = times[1];
    const factor = word === "twice" || word === "double" ? "2" : word === "half" || word === "halve" || times[0].startsWith("half") ? "0.5"
      : word === "triple" || word === "three times" ? "3" : word;
    if (Number(factor) <= 0) return { refused: `That leaves no ${label(key)}.` };
    if (Number(factor) === 1) return { refused: `That leaves the ${label(key)} as it is.` };
    return each((k) => ({ action: "scale", size: k, factor }));
  }
  // "0.2 m longer", "the front spar 20 mm aft", "add 50 mm to the chord", "shorten it by 0.1 m"
  const amount = new RegExp(String.raw`${LEN}\s*(?:longer|wider|shorter|narrower|bigger|smaller|more|less|deeper|aft|back|forwards?|fore|ahead|rearwards?)\b`).exec(clause)
    ?? new RegExp(String.raw`\b(?:add|adding|take|remove|cut|trim)\s+${LEN}\s+(?:to|from|off|onto)\b`).exec(clause)
    ?? new RegExp(String.raw`\bby\s+${LEN}`).exec(clause);
  const taking = /\b(take|remove|cut|trim)\b/.test(clause);
  if (amount && (directed || /\b(add|adding)\b/.test(clause) || taking)) {
    if (!key) return { ask: whichSize(shape) };
    const minus = taking || sign === -1;
    return each((k) => ({ action: "add", size: k, value: `${minus ? "-" : ""}${amount[1]}`, ...unitPart(amount[2]) }));
  }
  // "chord 500 mm", "make the span 5 m", "front spar at 0.3", "a 500 mm chord", "spar caps 40 mm wide"
  if (key) {
    const size = sizeOf(shape, key);
    const names = (size?.names ?? []).filter((n) => !DIRECTION_NAME.test(n)).sort((a, b) => b.length - a.length).map((n) => escape(n.toLowerCase()));
    const after = names.length ? new RegExp(String.raw`\b(?:${names.join("|")})\b\s*(?:to|=|:|of|at|is|be|should be|as)?\s*${spar ? AT : LEN}`).exec(clause) : null;
    const before = names.length ? new RegExp(String.raw`${LEN}\s+(?:${names.join("|")})\b`).exec(clause) : null;
    const wide = /\bcaps?\b/.test(clause) ? new RegExp(String.raw`${LEN}\s*wide\b`).exec(clause) : null;
    const found = after ?? before ?? wide;
    if (found) return each((k) => ({ action: "set", size: k, value: found[1], ...unitPart(found[2]) }));
    if (directed && !/\d/.test(clause)) {
      if (spar) return { ask: `How far ${aft || grow ? "aft" : "forward"}? For example: “${e.spar} ${aft || grow ? "aft" : "forward"}”, or “to 30 %” of the chord.` };
      const word = directionWord(key, grow, clause);
      return { ask: `How much ${word}? For example: “10 % ${word}” or “${e.amount} ${word}”.` };
    }
    return null;
  }
  if (new RegExp(String.raw`${LEN}\s*(?:long|in length)\b`).test(clause)) {
    return { ask: "Is that the half span or the span? The half span runs from the root to the tip, the span from tip to tip: say “half span 2.5 m” or “span 5 m”." };
  }
  if (directed && /\b(?:wing|it)\b/.test(clause) && !/\d/.test(clause)) return { ask: `How much ${grow ? "longer" : "shorter"}? For example: “10 % ${grow ? "longer" : "shorter"}” or “${e.amount} ${grow ? "longer" : "shorter"}”.` };
  return null;
}

/** One clause read: what the template has not got, the thickness, the spar caps, the ribs, the airfoil, then a size. */
function readClause(clause: string, shape: WingShapeMap, ribs: RibState): Read {
  const missing = NOT_IN_TEMPLATE.exec(clause);
  if (missing) {
    const word = missing[1];
    const what = MASS_NOUN[word] ?? `A ${word.replace(/s$/, "").replace(/^cut-?out$/, "cut-out")}`;
    return { refused: `${what} isn't part of the wing template yet. The wing is straight, with one chord from root to tip: you can change its half span, chord, airfoil, spars and ribs.` };
  }
  if (THICKNESS.test(clause)) return { refused: "Thicknesses aren't sizes here. They come from the plies, which you set in FEA: say “set up the plies”." };
  return readCaps(clause, shape) ?? readRibs(clause, shape, ribs) ?? readAirfoil(clause) ?? readSize(clause, shape);
}

const APPLY = /^\s*(?:apply|apply (?:it|that|this|them|the change|the changes)|yes|yep|yeah|ok|okay|sure|do it|go ahead|looks good|confirm|accept)(?:[,.!]?\s*(?:please|thanks|apply it))?\s*[.!]*\s*$/i;
const IGNORE = /^\s*(?:ignore|ignore (?:it|that|this)|discard|discard (?:it|that|this|the change|the changes)|cancel|no|nope|never ?mind|scrap (?:it|that)|forget (?:it|that)|don'?t)\s*[.!]*\s*$/i;
const QUESTION = /^\s*(?:what|what's|whats|how|which|where|tell me|show me|list|give me)\b|\?\s*$/;
/** "Can I make the spar caps wider?": a change asked as a question, answered "No" when it is refused. */
const CAN = /^\s*(?:can|could|may) (?:i|we|you)\b/;
const CHECK_START = /^\s*(?:is|are|can|could|does|will)\b/;
const CHECK_QUESTION = /\b(?:is|are|can|does|will)\b.*\b(?:ok|okay|fine|valid|right|good|made|built|work|possible|buildable|makeable)\b|\banything wrong\b|\bproblems?\b|^\s*can (?:i|we) (?:make|build) (?:it|this|this wing|the wing)\s*\??$/;
const SUMMARY_QUESTION = /\b(margins?|mass|weigh(?:t|s)?|heavy|deflect(?:ion|s)?|bend(?:s|ing)? (?:at|up)|frequency|pass(?:es)?|fails?|strong enough)\b/;
const SIZE_QUESTION = /\b(sizes?|dimensions?|measurements?|how (?:long|wide|big|large|far|deep)|where|span|chord|airfoil|aerofoil|profile|spars?|position|placed)\b/;
const FEA = /\b(analy[sz]e|analysis|run|solve|fea|finite elements?|mesh|loads?|load cases?|supports?|plies|layups?|materials?|flight envelope)\b/;

/** Who answers a message in the wing's CAD assistant, and with what. `shape` is the wing as last read (null before it is read); `pending`
 * whether a change is shown over the wing. */
export function routeWingCadAsk(message: string, shape: WingShapeMap | null, opts: { pending: boolean }): WingCadAsk {
  const hidden = privateAsked(message);
  if (hidden) return { route: "wing-cad-private", topic: hidden };
  if (opts.pending && APPLY.test(message)) return { route: "wing-cad-apply" };
  if (opts.pending && IGNORE.test(message)) return { route: "wing-cad-ignore" };
  const text = plainWing(message);
  const intent = readIntent(message);
  if (intent?.start && intent.target === "laminate") return { route: "wing-cad-section", target: "laminate" };
  if (intent?.start && intent.target === "coupon") return { route: "wing-cad-section", target: "cad" };
  if (FEA.test(text) && !QUESTION.test(text) && !CAN.test(text) && !/\bspar caps?\b/.test(text)) {
    // FEA gets the wing as applied, and only a wing the check does not refuse: the same words as the Send to FEA button's
    const held = wingSendHeld(shape, opts.pending ? 1 : 0);
    if (held) return opts.pending ? { route: "wing-cad-ask", question: held } : { route: "wing-cad-refused", reason: held };
    return { route: "wing-cad-section", target: "fea" };
  }
  if (!shape) return { route: "wing-cad-unread", part: null };
  const question = QUESTION.test(text) && !CAN.test(text);
  if ((question || CHECK_START.test(text)) && CHECK_QUESTION.test(text)) return { route: "wing-cad-check" };
  if ((question || CHECK_START.test(text)) && SUMMARY_QUESTION.test(text) && !CAN.test(text)) {
    const asked = /\bmargins?\b/.test(text) ? "margin" : /\b(mass|weigh(?:t|s)?|heavy)\b/.test(text) ? "mass" : /\b(deflect(?:ion|s)?|bend)/.test(text) ? "deflection"
      : /\bfrequency\b/.test(text) ? "frequency" : "passes";
    return { route: "wing-cad-summary", asked: CHECK_START.test(text) && asked !== "frequency" && /\b(pass(?:es)?|fails?|strong enough)\b/.test(text) ? "passes" : asked };
  }
  if (question && /\bribs?\b/.test(text) && !wingSizesNamed(text, shape).includes("rib_spacing")) return { route: "wing-cad-ribs" };
  if (question && SIZE_QUESTION.test(text)) {
    const named = wingSizesNamed(text, shape);
    // "how long is the wing": its half span and its span; "how wide": its chord
    const keys = /\bsizes?\b|\bdimensions?\b|\bmeasurements?\b|\bbig\b|\blarge\b/.test(text) ? []
      : named.length ? named : /\bhow long\b/.test(text) ? ["half_span", "span"] : /\bhow wide\b/.test(text) ? ["chord"] : [];
    return { route: "wing-cad-sizes", keys };
  }
  // every clause read, or none: a change is never made in part
  const clauses = text.replace(/\?\s*$/, "").split(/\s*(?:,|;|\band then\b|\bthen\b|\balso\b|\band\b|\bplus\b)\s*/).filter((c) => /\w/.test(c));
  const ribs: RibState = { on: shape.features.some((f) => f.id === "ribs" && f.on), count: shape.ribs?.ribs.length ?? 0 };
  const changes: WingShapeChange[] = [];
  for (const clause of clauses) {
    const read = readClause(clause, shape, ribs);
    if (read && "changes" in read) {
      changes.push(...read.changes);
      for (const c of read.changes) {
        if (c.action === "feature") ribs.on = c.on;
        if (c.action === "add_rib") ribs.count += 1;
        if (c.action === "remove_rib") ribs.count -= 1;
      }
      continue;
    }
    if (read && "refused" in read) {
      const no = CAN.test(text) ? `No: ${read.refused[0].toLowerCase()}${read.refused.slice(1)}` : read.refused;
      return { route: "wing-cad-refused", reason: no };
    }
    if (read && "ask" in read) return { route: "wing-cad-ask", question: read.ask };
    return { route: "wing-cad-unread", part: changes.length || clauses.length > 1 ? clause : null };
  }
  return changes.length ? { route: "wing-cad-change", changes } : { route: "wing-cad-unread", part: null };
}

// -------------------------------------------------------------------------------------------------------- what it says

export type WingCadSaid = { kind: string; heading: string; lines: string[]; data: Record<string, unknown> };
const said = (kind: string, heading: string, lines: string[] = [], data: Record<string, unknown> = {}): WingCadSaid => ({ kind, heading, lines, data });

/** A question back or a refusal as an answer: its first sentence the heading, the rest under it. */
function headed(kind: string, text: string): WingCadSaid {
  const cut = /^([^]+?[.?])\s+(\S[^]*)$/.exec(text) ?? (text.length > 60 ? /^([^]+?:)\s+(\S[^]*)$/.exec(text) : null);
  if (!cut) return said(kind, text.replace(/\.$/, ""));
  return said(kind, cut[1].replace(/[.:]$/, ""), [capital(cut[2])]);
}

/** A size in words: "Half span: 2 m", "Front spar: 25 % of the chord", "Airfoil: NACA 2412"; with where a spar is from the leading edge. */
function sizeWords(size: WingSize, unit: string): { head: string; more: string | null } {
  const name = shortLabel(size, size.key);
  if (size.value === null) return { head: `${name}: not set`, more: null };
  if (typeof size.value === "string") return { head: `${name}: ${size.value.toUpperCase().replace("-", " ")}`, more: null };
  if (size.unit === "share of the chord") {
    return { head: `${name}: ${percentText(size.value)} of the chord`, more: size.fromLeadingEdge !== null ? `${lengthText(size.fromLeadingEdge, unit)} from the leading edge` : null };
  }
  return { head: `${name}: ${lengthText(size.value, unit)}`, more: size.derived ? capital(size.derived.split(":")[0]) : null };
}

/** The wing's ribs in words, from the root: where each is, as the API placed it. */
function ribLines(shape: WingShapeMap): { heading: string; lines: string[] } {
  const ribs = shape.ribs;
  const unit = shape.units.length;
  if (!ribs || !ribs.ribs.length) return { heading: "This wing has no ribs", lines: [`Add them with a spacing, for example “ribs every ${unit === "m" ? "0.5 m" : `20 ${unit}`}”.`] };
  const count = `${ribs.ribs.length} rib${ribs.ribs.length === 1 ? "" : "s"}`;
  const heading = ribs.by === "spacing" && ribs.spacing !== null ? `${count}, every ${lengthText(ribs.spacing, ribs.unit || unit)} from the root` : `${count}, placed one by one`;
  const lines = ribs.ribs.map((r) => {
    const where = r.at !== null ? lengthText(r.at, ribs.unit || unit) : percentText(r.fraction);
    return `Rib ${r.rib}: ${where}${r.where === "root" ? ", at the root" : r.where === "tip" ? ", at the tip" : r.at !== null ? ` (${percentText(r.fraction)} of the half span)` : " of the half span"}`;
  });
  return { heading, lines: [...lines, `Move one, “move rib 2 to ${unit === "m" ? "0.8 m" : `30 ${unit}`}”, or add one, “add a rib at ${unit === "m" ? "1.2 m" : `48 ${unit}`}”.`] };
}

/** The assistant's answer for a reading that needs no request: the sizes, the ribs, the hand calculation, the check, a question back, a
 * refusal, what it reads. A change (`wing-cad-change`) is answered by the page once the API has previewed it; apply, ignore and section
 * are the page's actions, and this says what they do. */
export function wingCadAnswer(ask: WingCadAsk, shape: WingShapeMap | null): WingCadSaid {
  switch (ask.route) {
    case "wing-cad-private": return said("about", PRIVATE_TITLES[ask.topic], ask.topic === "others" ? OTHERS_LINES
      : ["Ask about the wing instead, for example “where are the ribs?”, or change it: “make the wing 20 % longer”."], { topic: ask.topic });
    case "wing-cad-apply": return said("action", "Applying the change", [], { action: "apply" });
    case "wing-cad-ignore": return said("action", "Put away", ["Nothing changed."], { action: "ignore" });
    case "wing-cad-section": return said("redirect", ask.target === "laminate" ? "Opens Laminate" : ask.target === "cad" ? "Opens CAD for a coupon or a plate" : "Opens the wing in FEA",
      ask.target === "fea" ? ["The plies, the material, the loads and the finite element check are set in FEA, on this same wing."] : [], { target: ask.target });
    case "wing-cad-sizes": {
      if (!shape) return said("ask", "The wing isn't read yet", ["Try again in a moment."]);
      const unit = shape.units.length;
      const keys = ask.keys.length ? ask.keys : shape.sizes.map((s) => s.key);
      const sizes = keys.map((k) => sizeOf(shape, k)).filter((s): s is WingSize => s !== null);
      if (ask.keys.length === 1 && sizes.length === 1) { // one size asked: the size is the heading, what goes with it under it
        const one = sizeWords(sizes[0], unit);
        return said("values", one.head, one.more ? [`${one.more}.`] : [], { keys });
      }
      if (ask.keys.join() === "half_span,span" && sizes.length === 2) { // how long the wing is: root to tip, then tip to tip
        return said("values", `${sizeWords(sizes[0], unit).head}, root to tip`, [`${sizeWords(sizes[1], unit).head}.`], { keys });
      }
      const lines = sizes.map((s) => { const w = sizeWords(s, unit); return w.more ? `${w.head} (${w.more.toLowerCase()})` : w.head; });
      return said("values", "The wing's sizes", [...lines, "Thicknesses come from the plies, set in FEA."], { keys });
    }
    case "wing-cad-ribs": {
      if (!shape) return said("ask", "The wing isn't read yet", ["Try again in a moment."]);
      const { heading, lines } = ribLines(shape);
      return said("values", heading, lines);
    }
    case "wing-cad-summary": {
      const s = shape?.summary ?? null;
      if (!s) return said("ask", "The hand calculation isn't read yet", ["Try again in a moment."]);
      const words = summaryWords(s);
      const basis = "From the hand calculation, worked again on every change. The finite element check is in FEA.";
      const g = s.governing;
      switch (ask.asked) {
        case "passes": return said("yes-no", s.passes ? "Yes, the hand calculation passes" : "No, a margin is below zero", [words ?? "", basis].filter(Boolean), { passes: s.passes });
        case "mass": return said("values", `Mass: ${shown(s.mass, 3)} ${s.units.mass}`, [basis]);
        case "deflection": return said("values", `Tip deflection: ${shown(s.tipDeflection, 4)} ${s.units.deflection}`, [g ? `In case ${g.case} (${g.label}).` : "", basis].filter(Boolean));
        case "frequency": return said("values", `First bending frequency: ${shown(s.frequency, 4)} Hz`, [basis]);
        default: return said("values", `Lowest margin ${marginText(g?.margin ?? null)}`, [g ? `${capital(g.check)}, case ${g.case} (${g.label}).` : "", basis].filter(Boolean));
      }
    }
    case "wing-cad-check": {
      const judged = shape?.judged ?? null;
      const words = wingJudgedWords(judged);
      const calc = summaryWords(shape?.summary ?? null);
      switch (judged?.state) {
        case "pass": return said("yes-no", "Yes, the wing can be made from these sizes", calc ? [calc] : [], { state: "pass" });
        case "warn": return said("yes-no", "Yes, with a warning", [words, ...(calc ? [calc] : [])], { state: "warn" });
        case "incomplete": return said("yes-no", "Yes, the shape is fine", [words.replace(/^The shape is fine\. ?/, "")].filter(Boolean), { state: "incomplete" });
        case "fail": return said("yes-no", "No, not yet", [words], { state: "fail" });
        default: return said("yes-no", "Not checked yet", [words], { state: judged?.state ?? null });
      }
    }
    case "wing-cad-change": return said("change", "Shown over the wing", [], { change: ask.changes });
    case "wing-cad-ask": return headed("ask", ask.question);
    case "wing-cad-refused": return headed("refused", ask.reason);
    case "wing-cad-unread": {
      const lines = ["I read changes to the wing's sizes and ribs, like:", ...wingCadExamples(shape)];
      return said("unread", ask.part && ask.part.length <= 36 ? `I couldn't read “${ask.part}”` : "I couldn't read that as a change to the wing", lines);
    }
  }
}
