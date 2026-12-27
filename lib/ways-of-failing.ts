/** What a result checked of the ways a part can fail, in the one line that stands under every answer that says it holds, fails or has a margin
 * (ADR-0099 amendment 23): "Checked: ... Not checked: ...". The first half is read from the result itself, the failure modes its criteria
 * were worked by and the margins it holds, so a run that checks one more way says so with no word changed here. The second half names a few
 * of the ways nothing in the result checks. Pure: every word comes from the stored result. */
import type { Fields } from "./studio-api";
import type { WingFeReport, WingReport } from "./wing";

/** "a, b and c". */
const listed = (words: readonly string[], last = "and"): string => (words.length > 1 ? `${words.slice(0, -1).join(", ")} ${last} ${words[words.length - 1]}` : words[0] ?? "");
const line = (checked: string, others: readonly string[]): string => `Checked: ${checked}. Not checked: any other way of failing, such as ${listed(others, "or")}.`;

/** The package's failure modes of a ply, by the direction each is in. A mode of none of them is said by its own name. */
const DIRECTIONS: [RegExp, string][] = [[/^longitudinal /, "along its fibres"], [/^transverse /, "across them"], [/^in-plane shear$/, "in in-plane shear"]];
const NO_MODE = new Set(["interactive", "none"]); // the stresses together, and no stress: neither is a way of its own

/** The line of a coupon's, a plate's or an imported model's result: its criteria judge each ply's strength, where the answer is read. */
export function pliesChecked(modes: readonly string[], where: string): string {
  const own = modes.filter((mode) => !NO_MODE.has(mode)), ways = DIRECTIONS.filter(([is]) => own.some((mode) => is.test(mode))).map(([, words]) => words);
  const more = [...new Set(own.filter((mode) => !DIRECTIONS.some(([is]) => is.test(mode))))];
  const others = ["plies coming apart (delamination)", "peel", "buckling", "fatigue"].filter((way) => !more.some((mode) => way.includes(mode) || mode.includes(way)));
  return line([`each ply's strength in ${where}${ways.length ? `, ${listed(ways)}` : ""}`, ...more].join("; and "), others);
}
export const fieldsChecked = (fields: Fields, where: string): string => pliesChecked(fields.element?.modes ?? [], where);

/** What was worked of a wing: the names of its margins, whether it has spar caps, what a finite element check adds, and the speeds worked. */
type WingWorked = { checks: ReadonlySet<string>; caps: boolean; ribs?: boolean; core?: boolean; speeds?: string[] };
function wingLine({ checks, caps, ribs = false, core = false, speeds = [] }: WingWorked): string {
  const strong = [...(checks.has("skin plies") ? ["skins", ...(caps ? ["spar caps"] : [])] : []), ...(checks.has("spar plies") ? ["spar webs"] : [])];
  const buckle = [...(checks.has("skin buckling") ? ["the skins in compression"] : []), ...(checks.has("web buckling") ? ["the spar webs in shear"] : [])];
  const hand = [...(strong.length ? [`the ply strength of the ${listed(strong)}`] : []), ...(buckle.length ? [`the buckling of ${listed(buckle)}`] : [])];
  const model = [...(ribs ? ["the ribs' ply strength"] : []), ...(core ? ["the core's strength in shear"] : [])];
  const others = [...(ribs ? [] : ["a rib breaking"]), ...["divergence", "flutter"].filter((speed) => !speeds.includes(speed)), "a bond letting go", "plies coming apart (delamination)", "fatigue"];
  const words = line(`${listed(hand)}${model.length ? `; by the finite element check also ${listed(model)}` : ""}`, others);
  const apart = listed(speeds), first = apart.charAt(0).toUpperCase() + apart.slice(1);
  return speeds.length ? `${words} ${first} ${speeds.length > 1 ? "are speeds, each with its own answer" : "is a speed, with its own answer"}.` : words;
}

/** The line of a wing's hand calculation, with what the finite element check of the same wing adds where the page holds one. Divergence,
 * aileron reversal and flutter are speeds, in no margin and no verdict of the wing: where they were worked they have their own answer. */
export function wingChecked(report: WingReport, check: WingFeReport | null = null): string {
  const a = report.aeroelastic;
  const speeds = [...(a && (a.divergence_never || a.divergence_speed !== null) ? ["divergence"] : []), ...(a && (a.reversal_never || a.reversal_speed !== null) ? ["aileron reversal"] : []),
    ...(check?.flutter ? ["flutter"] : [])];
  return wingLine({ checks: new Set(report.cases.flatMap((c) => Object.keys(c.checks))), caps: !!report.design.cap_thickness, speeds,
    ribs: !!check?.cases.some((c) => c.rib !== null), core: !!check?.cases.some((c) => c.core !== null) });
}

/** The line of a wing's change worked on a copy, whose summary holds each check's lowest margin and no speed. */
export const changeChecked = (lowest: Partial<Record<string, number>>, caps: boolean): string => wingLine({ checks: new Set(Object.keys(lowest)), caps });
