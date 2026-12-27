/** What makes a joint stronger, in words, bars and a table (ADR-0236 amendment 1, ADR-0238 amendment 4), from the engine's own trials: every
 * input moved by itself, each a whole joint worked anew. This file words and orders what it is given and works out no result (ADR-0001). */
import { cap, listed, withUnit, type CompareView } from "./compare-view";
import { loadIsOf, type LoadsOf } from "./joint";
import { shown, unitText } from "./repair";

export type ImproveOption = { value: number; refused?: string; result?: number; ratio?: number; first?: string; row?: number; rules_missed?: string[]; /** a way of failing that is not checked may come before this load */ at_most?: boolean; /** worked, and its number can't stand beside the joint's: why */ no_load?: string };
export type ImproveRow = { path: string; name: string; unit: string; from: number; options: ImproveOption[]; best: ImproveOption | null; moves: number; gain: number; /** null where no value tried has a number */ matters: "strong" | "some" | "little" | null };
export type Improved = { kind: "improve"; refused?: string; goal: "failure" | "limit" | "bolts" | "peak"; present: number; unit: string; half?: boolean; at?: number | null; /** the factor of safety stated, which is in a stress and in no load */ factor?: number; first?: string | null; at_most?: boolean; /** another bolt size is tried in holes drilled for it */ new_holes?: boolean; rows: ImproveRow[];
  /** ways of failing left out of every load here that may come first, and the values that settle them */ not_checked?: string[]; asks?: string[];
  /** a bonded joint's (ADR-0184 amendment 47): what its numbers are of, null for one this does not concern and none in an answer kept from before; whether steps are left out for it; what its parts are called */
  bending?: LoadsOf | null; steps_not_tried?: boolean; adherends?: { load_in: string; load_out: string }; length_unit?: string };

/** What the numbers are, for each goal: what it is called, and a sentence with one of its values. */
const GOAL: Record<Improved["goal"], { what: string; is: (value: string) => string; column: string }> = {
  failure: { what: "the load it fails at", is: (v) => `it fails at ${v}`, column: "Fails at" },
  limit: { what: "the elastic limit load", is: (v) => `the adhesive yields at ${v}`, column: "Yields at" },
  peak: { what: "the largest shear stress", is: (v) => `the largest shear stress is ${v}`, column: "Largest stress" },
  bolts: { what: "the load on the most loaded bolt", is: (v) => `the most loaded bolt carries ${v}`, column: "Most on a bolt" } };
export const valueOf = (row: ImproveRow, value: number) => (row.unit === "times" ? `${shown(value, 3)} ×` : withUnit(shown(value, 4), unitText(row.unit)));
const COUNT = /^(?:number of|bolts across)/;
/** A change in words: "the thickness of each outer plate at 3.75 mm in place of 2.5 mm", "4 rows in place of 3". */
const changed = (row: ImproveRow, value: number): string => (row.unit === "times" ? `the ${row.name} ${shown(value, 3)} times what it is` : COUNT.test(row.name) ? `${shown(value)} ${row.name.replace(/^number of /, "")} in place of ${shown(row.from)}` : `the ${row.name} at ${valueOf(row, value)} in place of ${valueOf(row, row.from)}`);

export type ImproveBar = { name: string; low: number; high: number; strong: boolean; said: string };
export type ImproveView = { lead: string; second: string | null; rest: string[]; bars: ImproveBar[]; present: number; unit: string; what: string; table: CompareView["table"] };

/** `bonded`: the joint is a bonded lap, whose loads say what they do not check; `under`: what is said of the trials of this kind of joint, such as what they do not check, under the change that helps most. */
export function improveView(found: Improved, under: string[] = [], bonded: { pushed: boolean; single: boolean; sheared?: boolean } | null = null): ImproveView {
  const goal = GOAL[found.goal], lowers = found.goal === "bolts" || found.goal === "peak", unit = unitText(found.unit), half = found.half ? " on half of the joint" : "", num = (v: number) => withUnit(shown(v), unit);
  const most = (o: { at_most?: boolean }) => (o.at_most ? "no more than " : "");
  const helps = found.rows.filter((r) => r.best), top = helps[0], strong = found.rows.filter((r) => r.matters === "strong"), little = found.rows.filter((r) => r.matters === "little" && !r.options.some((o) => o.no_load));
  const flat = found.bending?.loads === "flat" ? ", with the bond held flat" : "", open = found.rows.some((r) => r.options.some((o) => o.no_load)), noNumber = (o: ImproveOption) => Boolean(o.refused || o.no_load);
  const missed = found.rows.flatMap((r) => r.options.filter((o) => o.rules_missed?.length).map((o) => ({ r, o })));
  const at = lowers && typeof found.at === "number" ? ` at the same load` : "";
  return {
    lead: top ? `${cap(changed(top, top.best!.value))} helps most: ${goal.is(`${most(top.best!)}${num(top.best!.result!)}`)}${half}, not ${num(found.present)}${bonded && !lowers && !bonded.sheared ? loadIsOf(found.bending, bonded) : flat}` : `No one change ${open ? "that could be worked " : ""}${lowers ? "lowers" : "raises"} ${goal.what} by itself${flat}`,
    second: helps.length > 1 ? `Next: ${helps.slice(1, 3).map((r) => `${changed(r, r.best!.value)}, ${most(r.best!)}${num(r.best!.result!)}`).join("; ")}.` : null,
    rest: [
      ...(found.not_checked?.length ? [`Not checked, and may come first: ${listed(found.not_checked)}.${found.asks?.length ? ` State ${listed(found.asks)} to count it.` : ""}`] : []),
      ...(strong.length && strong.length <= 5 ? [`What makes a strong difference: ${listed(strong.map((r) => `the ${r.name}`))}.`] : []),
      ...(little.length ? [`What makes next to none: ${listed(little.map((r) => `the ${r.name}`))}.`] : []),
      ...(found.first && !lowers ? [`It fails first by ${found.first} now, so what is weaker there is what counts.`] : []),
      ...(found.new_holes ? ["Another bolt size is tried in new holes with the same clearance."] : []),
      ...(missed.length ? [`Past a design rule: ${listed(missed.map(({ r, o }) => `${r.name} ${valueOf(r, o.value)}`))}.`] : []),
      `Each input is tried by itself, about half as much again and a third less, with everything else as it is${at}.`, ...under],
    bars: found.rows.filter((r) => r.matters !== null).map((r) => {
      const results = r.options.flatMap((o) => (typeof o.result === "number" ? [o.result] : []));
      return { name: cap(r.name), low: Math.min(found.present, ...results), high: Math.max(found.present, ...results), strong: r.matters === "strong", said: `${cap(r.name)}: ${r.options.map((o) => `${valueOf(r, o.value)} gives ${o.refused ? "no joint that can be worked" : o.no_load ? "no number" : num(o.result!)}`).join(", ")}` };
    }),
    present: found.present, unit, what: goal.what,
    table: { caption: `Each input tried by itself, and ${goal.what}`, head: ["Input", "Now", "Tried", `${goal.column} (${unit})`, "Change", ""],
      rows: found.rows.flatMap((r) => r.options.map((o, k) => ({ own: r === top && o.value === r.best?.value, cells: [k ? "" : cap(r.name), k ? "" : valueOf(r, r.from), valueOf(r, o.value), noNumber(o) ? "–" : `${o.at_most ? "≤ " : ""}${shown(o.result!)}`,
        noNumber(o) ? "" : `${o.ratio! < 1 ? "−" : "+"}${shown(Math.abs(o.ratio! - 1) * 100, 2)} %`, o.refused ? "Can't be worked" : o.no_load ? "Not given" : o.rules_missed?.length ? "Misses a design rule" : o.first ? cap(o.first) : o.row ? `Row ${o.row}` : ""] }))) },
  };
}
