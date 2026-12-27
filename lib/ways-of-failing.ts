/** What a result checked of the ways a part can fail, in the one line that stands under every answer that says it holds, fails or has a margin
 * (ADR-0099 amendment 23): "Checked: ... Not checked: ...". The first half is read from the result itself: of a ply check the failure modes
 * its criteria are worked in, one fixed list the package writes in every result, and of a wing the margins its report and its finite element
 * check hold. The second half names a few of the ways nothing in the result checks. Pure: every word comes from the stored result. */
import type { Fields } from "./studio-api";
import { hasRibs, type WingDescription, type WingFeReport, type WingReport } from "./wing";

/** "a, b and c". */
const listed = (words: readonly string[], last = "and"): string => (words.length > 1 ? `${words.slice(0, -1).join(", ")} ${last} ${words[words.length - 1]}` : words[0] ?? "");
const line = (checked: string, others: readonly string[], left = "", unshown = ""): string =>
  `Checked: ${checked}.${unshown} Not checked: ${left}any other way of failing, such as ${listed(others, "or")}.`;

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

/** What was worked of a wing: the names of its margins, whether it has spar caps and ribs, what a finite element check adds, and the speeds
 * worked. `ribs` is null where the check worked no rib and "none" where the wing has none to break. */
type WingWorked = { checks: ReadonlySet<string>; caps: boolean; ribs?: "worked" | "none" | null; core?: CoreWorked | null; speeds?: string[] };
/** Of a wing's cores in shear: whose the check worked, whether it leaves out the points where a web crosses a rib, whether it says itself
 * that a finer mesh could take the margin, and whose core nothing checks. */
type CoreWorked = { of: string[]; near: boolean; shown: boolean; left: string[] };

/** The members a sentence of a report's `not_checked` speaks of: "The core of the skins and spar webs is ..." (`_named` in the engine). */
const coresIn = (lines: readonly string[], says: RegExp): string[] =>
  lines.flatMap((said) => { const found = /^The core of the (.+?) is /.exec(said); return found && says.test(said) ? found[1].split(/, | and /) : []; });

/** What is known of the cores in shear, from the check's margins and its own sentences (`core_words` in the check, `not_checked` in the
 * engine), or from the hand calculation's sentences alone, which works no core; null for a wing with no core. */
function coreWorked(report: WingReport, check: WingFeReport | null): CoreWorked | null {
  const said = check?.not_checked ?? report.not_checked ?? [], unstated = coresIn(said, /not checked in shear: its shear strength is not given/);
  const stated = coresIn(said, /not checked in shear by hand|taken as alike in shear/).filter((name, i, all) => !unstated.includes(name) && all.indexOf(name) === i);
  const worked = !!check?.cases.some((c) => c.core !== null);
  if (!worked && !stated.length && !unstated.length && !said.some((text) => /\bcore\b/i.test(text))) return null;
  return { of: worked ? stated : [], near: said.some((text) => /^Within .*crosses a rib/.test(text)), shown: worked && !said.some((text) => text.startsWith("The core's shear margin")),
    left: worked ? unstated : [...stated, ...unstated] };
}

/** "the skins' core", "the core of the skins and spar webs", and "the core" where no sentence says whose it is. */
const coreOf = (names: readonly string[]): string => (names.length ? `the core of the ${listed(names)}` : "the core");

function wingLine({ checks, caps, ribs = null, core = null, speeds = [] }: WingWorked): string {
  // only the box between the spars is worked, by hand and by the finite element check alike (`SKINS = "box"`), for strength and for buckling
  const strong = [...(checks.has("skin plies") ? ["the skins between the spars", ...(caps ? ["the spar caps"] : [])] : []), ...(checks.has("spar plies") ? ["the spar webs"] : [])];
  const buckle = [...(checks.has("skin buckling") ? ["the skins between the spars in compression"] : []), ...(checks.has("web buckling") ? ["the spar webs in shear"] : [])];
  const hand = [...(strong.length ? [`the ply strength of ${listed(strong)}`] : []), ...(buckle.length ? [`the buckling of ${listed(buckle)}`] : [])];
  const coreShown = core !== null && core.shown;
  const model = [...(ribs === "worked" ? ["the ribs' ply strength"] : []), ...(coreShown ? [`the shear strength of ${coreOf(core.of)}${core.near ? ", but not near a point where a spar web crosses a rib" : ""}`] : [])];
  const unshown = core !== null && !core.shown && core.of.length ? ` Not shown to hold: ${coreOf(core.of)} in shear.` : "";
  const others = [...(core?.left.length ? [`${coreOf(core.left)} in shear`] : core && !core.shown && !core.of.length ? ["the core in shear"] : []), ...(ribs === null ? ["a rib breaking"] : []),
    ...["divergence", "flutter"].filter((speed) => !speeds.includes(speed)), "a bond letting go", "plies coming apart (delamination)", "fatigue"];
  const words = line(`${listed(hand)}${model.length ? `; by the finite element check also, away from the clamped root, ${listed(model)}` : ""}`, others, "the skin ahead of and behind the spars, and ", unshown);
  const apart = listed(speeds), first = apart.charAt(0).toUpperCase() + apart.slice(1);
  return speeds.length ? `${words} ${first} ${speeds.length > 1 ? "are speeds, each with its own answer" : "is a speed, with its own answer"}.` : words;
}

/** The line of a wing's hand calculation, with what the finite element check of the same wing adds where the page holds one: `check` is a
 * check of this wing, never of an earlier one. `wing` says whether there is a rib to break. Divergence, aileron reversal and flutter are
 * speeds, in no margin and no verdict of the wing: where they were worked they have their own answer. */
export function wingChecked(report: WingReport, check: WingFeReport | null = null, wing: WingDescription | null = null): string {
  const a = report.aeroelastic;
  const speeds = [...(a && (a.divergence_never || a.divergence_speed !== null) ? ["divergence"] : []), ...(a && (a.reversal_never || a.reversal_speed !== null) ? ["aileron reversal"] : []),
    ...(check?.flutter ? ["flutter"] : [])];
  return wingLine({ checks: new Set(report.cases.flatMap((c) => Object.keys(c.checks))), caps: !!report.design.cap_thickness, speeds,
    ribs: check?.cases.some((c) => c.rib !== null) ? "worked" : wing && !hasRibs(wing) ? "none" : null, core: coreWorked(report, check) });
}

/** The cores a wing's skins and webs hold, whose shear no change worked on a copy checks. */
function coresHeld(wing: WingDescription): WingWorked["core"] {
  const cored = (layup: unknown) => typeof layup === "object" && layup !== null && !Array.isArray(layup) && Number((layup as Record<string, unknown>).core_thickness) > 0;
  const left = [...(cored(wing.skin) ? ["skins"] : []), ...(cored(wing.spar) ? ["spar webs"] : [])];
  return left.length ? { of: [], near: false, shown: false, left } : null;
}

/** The line of a wing's change worked on a copy, whose summary holds each check's lowest margin and no speed. */
export const changeChecked = (lowest: Partial<Record<string, number>>, wing: WingDescription): string =>
  wingLine({ core: coresHeld(wing), checks: new Set(Object.keys(lowest)), caps: typeof wing.spar_caps === "object" && wing.spar_caps !== null && !Array.isArray(wing.spar_caps), ribs: hasRibs(wing) ? null : "none" });
