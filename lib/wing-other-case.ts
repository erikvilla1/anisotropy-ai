/** The case a question of a wing names that is not the wing on the page ("what is the lowest margin if the half span is 3 m?"): the
 * reader every page shares (`lib/named-case.ts`, ADR-0099 amendment 18), given what this wing was worked with (ADR-0128 amendment 5). */
import { changeSupposed } from "./changed-part";
import { parseLayup } from "./studio-chat";
import { solvedForLine } from "./solved-for";
import { levelInFigures, withoutFactors } from "./asked-level";
import { listed, LENGTH_MM, namedCase, type HeldSize, type OtherCase } from "./named-case";
import { UNIT_LABELS, unitsOf, valueAt, WING_CORES, WING_MATERIALS, type WingDescription } from "./wing";

const LBF = 4.4482216152605, G = 9.80665;
const LENGTHS: Record<string, number> = { ...LENGTH_MM, meter: 1000, metre: 1000, meters: 1000, metres: 1000, ft: 304.8, foot: 304.8, feet: 304.8 };
const WEIGHTS: Record<string, number> = { n: 1, newton: 1, newtons: 1, kn: 1000, lb: LBF, lbs: LBF, lbf: LBF, pounds: LBF, pound: LBF, kg: G, kilograms: G, kilogram: G, kilos: G };
const SPEEDS: Record<string, number> = { "m/s": 1, "km/h": 1 / 3.6, kph: 1 / 3.6, kt: 0.514444, kts: 0.514444, knots: 0.514444, knot: 0.514444, mph: 0.44704, "ft/s": 0.3048 };

const print = (value: number): string => String(Number(value.toPrecision(4)));
/** The phrases with a number that name no case of a wing: a place, a case, a rule, a number the answer is compared with. */
const PLAIN = [
  /\b(?:get|got|find|found|come\s+to|came\s+to|arrive\s+at|read|reads|say|says)\s+(?:the\s+|that\s+|a\s+)?[-+−]?\d[\d.]*\s*(?:mm|m\/s|kg|hz|[mk]pa|°)?/gi, // an answer said back: "how did you get +0.061?"
  /\d[\d.]*\s*(?:%|percent|per\s+cent)\s*(?:rule\b|(?:of\s+)?(?:the\s+)?(?:half[\s-]+|semi-?)?(?:span|chord)\b)/gi,
  /\b(?:at|to|from|near|past|beyond|outboard\s+of|inboard\s+of)\s+(?:the\s+)?\d[\d.]*\s*(?:%|percent|per\s+cent)/gi,
  /\d[\d.]*\s*(?:mm|cm|m|met(?:er|re)s?|in|inch(?:es)?|ft|feet|foot)\s+(?:(?:away|out|along|in)\s+)?(?:from|outboard|inboard|along|off)\b/gi,
  /\b(?:in|of|for)\s+(?:the|its|any)\s+[-+−±]?\d+\s*(?:°|deg(?:ree)?s?\b)?\s*-?\s*(?:plies|ply)\b/gi,
  /\b(?:cases?|load\s+cases?|step|astm|d)\s*#?\s*\d+/gi,
  /\b(?:above|over|more\s+than|greater\s+than|higher\s+than|exceed\w*|below|less\s+than|lower\s+than|at\s+least|at\s+most|reach(?:es)?)\s+[-+−]?\d[\d.]*\s*(?:m\/s|km\/h|mph|kts?|knots|mm|cm|m|in|ft|kg|lbs?|[kmg]?pa|[km]si|hz|%)?(?![\w/])/gi,
];
/** A load named as a multiple or in force, which a yes-or-no answer is compared at already (ADR-0128 amendment 2). A factor of
 * safety is one too, and is taken out by its own reader (`withoutFactors`). */
const LEVELS = [
  /\b(?:if\s+)?(?:the\s+)?(?:limit\s+|proof\s+|ultimate\s+)?loads?\s+(?:(?:is|was|were|are)\s+)?(?:doubled|tripled|halved)\b/gi,
  /(?:\b\d[\d.]*\s*(?:times|x|×)|\b(?:one|two|three|four|five)\s+times|\b(?:twice|half|double|triple|one\s+and\s+a\s+half\s+times))\s+(?:the\s+|that\s+|its\s+)?(?:(?:limit|proof|ultimate|design)\s+)?(?:loads?|limit|ultimate)\b/gi,
  /\b(?:at|under|with)\s+\d[\d.]*\s*(?:k?n|lbf?|kips?)(?!\s*(?:[\w/]|gross|weight))/gi,
];
const PARTS: [string, RegExp][] = [["spar_caps", /\b(?:spar[\s-]*)?caps?\b/i], ["spar", /\bwebs?\b|\bspars?\b(?![\s-]*caps?)/i], ["skin", /\bskins?\b/i], ["rib", /\bribs?\b/i]];

/** The laminates of a part as an engineer may write one: its half as the wing holds it, and the whole of it. */
function layupsOf(wing: WingDescription, part: string): number[][] {
  const zones = valueAt(wing, `${part}.zones`), halves = [valueAt(wing, `${part}.half_stack`), ...(Array.isArray(zones) ? (zones as unknown as { half_stack?: unknown }[]).map((z) => z?.half_stack) : [])];
  return halves.filter((h): h is number[] => Array.isArray(h) && h.every((a) => typeof a === "number")).flatMap((h) => [h, [...h, ...[...h].reverse()]]);
}

/** The case a question names that is not this wing, or null where it names none. `numbers` false reads the layup, the material and the
 * changes said in words alone: a question of the design rules has numbers of its own ("may I stack 4 plies?"). `compared` leaves a load
 * named to the answer, which is compared at it. */
export function wingOtherCase(text: string, wing: WingDescription, numbers = true, compared = false): OtherCase | null {
  const units = unitsOf(wing), own = UNIT_LABELS[units], at = (path: string): number | null => { const v = valueAt(wing, path); return typeof v === "number" ? v : null; };
  const size = (name: string, noun: string, after: string, value: number | null, unit: string, table: Record<string, number>, more: Partial<HeldSize> = {}): HeldSize => ({
    name, noun, after, units: table, own: unit, now: value === null ? [] : [value * (table[unit.toLowerCase()] ?? 1)], words: value === null ? null : `${name} of ${print(value)}${unit ? ` ${unit}` : ""}`, ...more });
  const length = (name: string, noun: string, after: string, value: number | null, unit = own.length) => size(name, noun, after, value, unit, LENGTHS);
  const half = at("geometry.half_span"), speedUnit = String(valueAt(wing, "envelope.speed_unit") ?? "m/s"), held = valueAt(wing, "envelope.speeds");
  const speeds = held && typeof held === "object" && !Array.isArray(held) ? Object.values(held).filter((v): v is number => typeof v === "number") : [];
  const speed = (key: string, words: string) => size(`a ${words} speed`, String.raw`${words}\s+speed`, String.raw`${words}\s+speed`, at(`envelope.speeds.${key}`), speedUnit, SPEEDS);
  const factors = [at("envelope.positive_load_factor"), at("envelope.negative_load_factor")].filter((v): v is number => v !== null);
  const HALF = String.raw`(?:half|semi)[\s-]*span(?:\s+length)?`;
  const sizes: HeldSize[] = [
    length("a half span", HALF, HALF, half),
    length("a span", String.raw`(?<!half[\s-]*)(?<!semi[\s-]*)(?:wing\s*)?span(?:\s+length)?`, String.raw`(?:wing\s*)?span\b`, half === null ? null : 2 * half),
    length("a chord", String.raw`chord(?:\s+length)?`, "chord", at("geometry.chord")),
    length("a rib spacing", String.raw`rib\s+(?:spacing|pitch)|ribs\s+(?:spaced|placed|set|every)|ribs\s+(?:are|were)(?:\s+spaced)?`, String.raw`(?:rib\s+(?:spacing|pitch)|apart|between\s+(?:the\s+)?ribs)`, at("geometry.rib_spacing")),
    length("a core thickness", String.raw`core\s+thickness|(?:thickness\s+of\s+the\s+)core`, String.raw`(?:thick\s+|deep\s+)?(?:foam\s+|honeycomb\s+|sandwich\s+)?core`, at("skin.core_thickness"), own.thickness),
    size("a gross weight", String.raw`(?:gross\s+|take-?off\s+|all-?up\s+|aircraft\s+|total\s+)*weight|weighs`, String.raw`(?:gross\s+|take-?off\s+|all-?up\s+|total\s+)*(?:weight|aircraft|airplane)`, at("envelope.gross_weight"), own.force, WEIGHTS),
    { name: "a limit load factor", noun: String.raw`(?:limit\s+|positive\s+|negative\s+|maneuver\s+)*load\s+factor|n\s*=`, after: String.raw`(?:limit\s+)?load\s+factor`, units: { g: 1, gs: 1, "g's": 1 }, own: "", now: factors, alone: true,
      words: factors.length ? `a limit load factor of ${print(factors[0])}` : null },
    size("an ultimate factor", String.raw`ultimate\s+factor|safety\s+factor|factor\s+of\s+safety`, String.raw`(?:ultimate|safety)\s+factor|factor\s+of\s+safety`, at("envelope.ultimate_factor"), "", {}),
    size("a proof factor", String.raw`proof\s+factor`, String.raw`proof\s+factor`, at("envelope.proof_factor"), "", {}),
    speed("cruise", "cruise"), speed("dive", "dive"), speed("flutter", "flutter"),
    { name: "a speed", noun: "speed", after: "speed", units: SPEEDS, own: speedUnit, now: speeds.map((v) => v * (SPEEDS[speedUnit] ?? 1)), alone: true, words: null },
  ];
  const part = PARTS.find(([, named]) => named.test(text))?.[0], layups = part ? layupsOf(wing, part) : PARTS.flatMap(([name]) => layupsOf(wing, name));
  const id = valueAt(wing, "material.library"), typed = valueAt(wing, "material.name"), core = valueAt(wing, "skin.core");
  const material = WING_MATERIALS.find((m) => m.id === id)?.name ?? (typeof typed === "string" ? typed : null);
  const glass = /7781|glass/i.test(material ?? ""), angles = [...new Set(PARTS.flatMap(([name]) => layupsOf(wing, name).flat()).map(Math.abs))];
  const found = namedCase(levelInFigures(compared ? withoutFactors(text) : text), {
    sizes: numbers ? sizes : [], layups, layupWords: part && layups.length ? `the layup [${layups[0].join("/")}]s` : null,
    plies: (written) => { const stack = parseLayup(written); return stack && (stack.symmetric ? [...stack.plies, ...[...stack.plies].reverse()] : stack.plies); },
    material: () => null, materialWords: material, loads: null, fails: false,
    strict: { materials: [material ?? "", String(WING_CORES.find((c) => c.id === core)?.name ?? ""), glass ? "glass" : "carbon"],
      plain: [...PLAIN, ...(compared ? LEVELS : []), ...(angles.length ? [new RegExp(String.raw`(?<![\w.])[-+−±]?\s*(?:${angles.join("|")})\s*(?:°|deg(?:ree)?s?\b)?\s*-?\s*(?:plies|ply|layers?)\b`, "gi")] : []),
        ...(numbers ? [] : [/\d[\d.]*/g])] },
  });
  // a change of the wing in words nobody listed: "the smallest margin with cracked caps" (amendment 7)
  const unread = !found && numbers && !compared ? changeSupposed(text, `${material ?? ""} ${WING_CORES.find((c) => c.id === core)?.name ?? ""}`, true) : null;
  return unread ? { named: ["another case"], held: [], ask: null, unread } : found;
}

/** What the wing was worked with, in its own values. */
function workedWith(wing: WingDescription): string[] {
  const own = UNIT_LABELS[unitsOf(wing)], now = (path: string, words: string, unit = "") => { const v = valueAt(wing, path); return typeof v === "number" ? [`${words} ${print(v)}${unit ? ` ${unit}` : ""}`] : []; };
  const material = WING_MATERIALS.find((m) => m.id === valueAt(wing, "material.library"))?.name ?? valueAt(wing, "material.name");
  const skin = valueAt(wing, "skin.half_stack");
  return [...now("geometry.half_span", "half span", own.length), ...now("geometry.chord", "chord", own.length), ...(Array.isArray(skin) ? [`skin [${skin.join("/")}]s`.replace(/-/g, "−")] : []), ...now("skin.core_thickness", "core", own.thickness),
    ...now("envelope.gross_weight", "gross weight", own.force), ...now("envelope.positive_load_factor", "limit load factor"), ...(typeof material === "string" && material ? [material] : [])];
}
/** The wing an answer was read from, said under it by code (ADR-0099 amendment 19). */
export const wingSolvedFor = (wing: WingDescription): string | null => solvedForLine(workedWith(wing));

/** What the wing's chat says of a question of another case: which wing the result is for, and where to change it. */
export function wingOtherCaseLines(other: OtherCase, wing: WingDescription): { heading: string; lines: string[] } {
  const shown = workedWith(wing);
  if (other.unread) return { heading: "Is this about the wing as it was worked?",
    lines: [`${listed(other.unread.slice(0, 3).map((words) => `“${words}”`))} could not be read as part of a question about the wing worked, so no number is given: it may describe another one.`, ...(shown.length ? [`The wing worked: ${shown.join(", ")}.`] : []),
      "If you mean this wing, ask again without those words. For another one, change it on the wing's steps, work the wing again, then ask again."] };
  const named = other.named.filter((name) => name !== "another case"), heading = other.held.length === 1 ? `This result is for ${other.held[0]}` : "";
  return { heading: heading && heading.length <= 60 ? heading : "This result is for the wing as it was worked",
    lines: [named.length ? `Nothing here is worked for ${listed(named)}, so no number on the page answers that.` : "The question names another case, and no number on the page answers that.",
      ...(shown.length ? [`The wing worked: ${shown.join(", ")}.`] : []), "To find out, change it on the wing's steps, work the wing again, then ask again."] };
}
