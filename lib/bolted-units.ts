/** The units a message on the bolted page names, and an answer's numbers in the unit it asks for (ADR-0236 amendment 13): the solver answers in the
 * joint's own units, so "in kN" is worked out from the number shown, or the answer says which units it is in. */
import { listed } from "./named-case";
import { shown } from "./repair";

export const LBF = 4.4482216152605, LBF_IN = LBF / 25.4, PSI = 6.894757293168361e-3;
export type Dimension = "length" | "stress" | "running" | "force" | "diameters" | "times" | "percent";
const UNITS: [string, Dimension, number][] = [
  ...(["mm", "millimet(?:er|re)s?"].map((u) => [u, "length", 1]) as [string, Dimension, number][]), ["cm", "length", 10], ["centimet(?:er|re)s?", "length", 10], ["(?:µm|um|microns?)", "length", 1e-3], ["(?:mils?|thou)", "length", 0.0254],
  ["in(?:ch(?:es)?)?", "length", 25.4], ["(?:ft|feet|foot)", "length", 304.8], ["(?:m|met(?:er|re)s?)", "length", 1000],
  ["(?:mpa|megapascals?|n\\/mm(?:2|²|\\^2))", "stress", 1], ["(?:gpa|gigapascals?)", "stress", 1e3], ["kpa", "stress", 1e-3], ["pa", "stress", 1e-6], ["psi", "stress", PSI], ["ksi", "stress", PSI * 1e3], ["msi", "stress", PSI * 1e6],
  ["(?:n|newtons?)\\s*(?:\\/|per\\s+)\\s*(?:mm|millimet(?:er|re))", "running", 1], ["(?:kn|kilonewtons?)\\s*(?:\\/|per\\s+)\\s*(?:mm|millimet(?:er|re))", "running", 1e3], ["(?:n|newtons?)\\s*(?:\\/|per\\s+)\\s*(?:m|met(?:er|re))", "running", 1e-3],
  ["(?:kn|kilonewtons?)\\s*(?:\\/|per\\s+)\\s*(?:m|met(?:er|re))", "running", 1], ["(?:lbs?|lbf|pounds?)\\s*(?:\\/|per\\s+)\\s*in(?:ch)?", "running", LBF_IN], ["(?:pli|ppi)", "running", LBF_IN], ["(?:kips?|klb)\\s*(?:\\/|per\\s+)\\s*in(?:ch)?", "running", LBF_IN * 1e3],
  ["(?:n|newtons?)", "force", 1], ["(?:kn|kilonewtons?)", "force", 1e3], ["mn", "force", 1e6], ["(?:lbs?|lbf|pounds?)", "force", LBF], ["(?:kips?|klb)", "force", LBF * 1e3],
  ["(?:(?:bolt|hole|fastener)\\s+)?(?:diameters?|d)", "diameters", 1], ["(?:times|x|×)", "times", 1], ["(?:%|per\\s?cent)", "percent", 1],
];
// "bolt 2 in shear" is bolt 2; "0.3 in thick" is a length
const NOT_INCHES = String.raw`(?!in\s+(?:the|shear|tension|bearing|each|every|a|an|line|all|total|one|double|single|compression|this|that|place)\b)`;
export const UNIT_SOURCE = `${NOT_INCHES}(?:${UNITS.map(([source]) => source).sort((a, b) => b.length - a.length).join("|")})`;
/** What a unit measures and its size in mm, MPa, N/mm or N. */
export const unitRead = (said: string): [Dimension, number] | null => { const found = UNITS.find(([source]) => new RegExp(`^(?:${source})$`, "i").test(said)); return found ? [found[1], found[2]] : null; };

const LOADS: readonly Dimension[] = ["length", "stress", "running", "force"];
/** Units the page has no number in: a mass is no force, and a ton is one of several. */
const NO_NUMBER = String.raw`(?:metric\s+)?(?:kgf?|kilograms?(?:[\s-]*force)?|kilos?|tons?|tonnes?|bars?|atm)`;
const SYSTEM = String.raw`(?:metric|si|imperial|us(?:\s+customary)?|american|english|british)(?:\s+units?)?`;
/** "in kN", "converted to pounds", "how many kips", "in imperial units"; never the unit a number stands before. */
const ASKED = new RegExp(String.raw`(?:\b(?:convert(?:ed|ing)?|expressed|express|quoted?|changed?|switch(?:ed)?)\s+(?:(?!\d)[\w'¤-]+\s+){0,4}?)?(?<!\d\s*)\b(?:in(?:to)?|to|as|using)\s+(?:units\s+of\s+|terms\s+of\s+)?(${NO_NUMBER}|${SYSTEM}|${UNIT_SOURCE})(?![\w/²])(?:\s+(?:instead|please|units?))?|\bhow\s+many\s+(${NO_NUMBER}|${UNIT_SOURCE})(?![\w/²])`, "gi");
/** The units a message asks its answer in, as it writes them. */
export function unitsAsked(text: string): string[] {
  const asked = [...text.replace(/[’‘]/g, "'").matchAll(ASKED)].map((m) => (m[1] ?? m[2]).trim().replace(/\s+/g, " ")).filter((unit) => { const is = unitRead(unit); return !is || LOADS.includes(is[0]); });
  return [...new Set(asked)];
}
/** A message without the unit it asks for, which says nothing of the joint. */
export const withoutUnitsAsked = (text: string): string => text.replace(ASKED, (said, unit?: string, many?: string) => { const is = unitRead((unit ?? many ?? "").trim()); return is && !LOADS.includes(is[0]) ? said : many ? " how much " : " "; });

const label = (unit: string): string => {
  const [dimension, scale] = unitRead(unit)!, plain = unit.toLowerCase();
  if (dimension === "running") return /^k(?:n|ilon).*m(?:et(?:er|re))?s?$/.test(plain) && scale === 1 ? "kN/m" : scale === 1 ? "N/mm" : scale === 1e3 ? "kN/mm" : scale === 1e-3 ? "N/m" : /k/.test(plain) ? "kips/in" : "lb/in";
  if (dimension === "force") return scale === 1 ? "N" : scale === 1e3 ? "kN" : scale === 1e6 ? "MN" : /k/.test(plain) ? "kips" : "lb";
  if (dimension === "stress") return ({ 1: "MPa", 1000: "GPa", 0.001: "kPa", 0.000001: "Pa" } as Record<number, string>)[scale] ?? (plain === "psi" ? "psi" : plain === "ksi" ? "ksi" : "Msi");
  return ({ 1: "mm", 10: "cm", 1000: "m", 25.4: "in", 304.8: "ft", 0.0254: "mil", 0.001: "µm" } as Record<number, string>)[scale] ?? unit;
};
const OF_SYSTEM: Record<"metric" | "us", Partial<Record<Dimension, string>>> = { metric: { length: "mm", stress: "MPa", running: "N/mm", force: "N" }, us: { length: "in", stress: "ksi", running: "lb/in", force: "lb" } };
const MEASURED = new RegExp(String.raw`(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s(${UNIT_SOURCE})(?![\w/²])`, "gi");
/** What an answer says of the units asked for: each of its first numbers in them, or which units it is in where it has none that converts. */
export function inUnitsAsked({ lead, second }: { lead: string; second: string | null }, asked: readonly string[]): string[] {
  const numbers = [...`${lead}. ${second ?? ""}`.matchAll(MEASURED)].flatMap(([, value, unit]) => { const is = unitRead(unit); return is && LOADS.includes(is[0]) ? [{ value: Number(value.replace(/,/g, "")), said: `${value} ${unit}`, unit, dimension: is[0], scale: is[1] }] : []; });
  if (!numbers.length) return [];
  const own = listed([...new Set(numbers.map((n) => n.unit))]), lines: string[] = [];
  for (const unit of asked) {
    const system = new RegExp(`^${SYSTEM}$`, "i").test(unit) ? (/metric|si/i.test(unit) ? "metric" : "us") as "metric" | "us" : null, is = system ? null : unitRead(unit);
    const to = (dimension: Dimension) => (system ? OF_SYSTEM[system][dimension] : is && is[0] === dimension ? label(unit) : undefined);
    const turned = numbers.flatMap((n) => { const into = to(n.dimension); return into ? [{ n, into }] : []; }), other = turned.filter(({ n, into }) => label(n.unit) !== into);
    if (other.length) lines.push(`${[...new Set(other.map(({ n, into }) => `${n.said} is ${shown((n.value * n.scale) / unitRead(into)![1], 4)} ${into}`))].join("; ")}.`);
    else if (!turned.length) lines.push(`This answer is in ${own}, not in ${unit}${is?.[0] === "force" && numbers.some((n) => n.dimension === "running") ? ": a total load needs the joint's width" : ""}.`);
  }
  return [...new Set(lines)];
}
