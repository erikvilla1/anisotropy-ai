/** The factor of safety in the answers that set several bonded joints beside each other, at the values of a comparison or as cases (ADR-0184 amendment 50): what each
 * allows, whether the load stated keeps it, and that none is applied where none is stated. Every load and every "kept" is the engine's. */
import { listed } from "./compare-view";
import { heldBy, NO_FACTOR, type JointSafety } from "./joint";
import { shown } from "./repair";
import { NO_FACTOR_SAID, settles, type Uncounted } from "./safety-factor";

/** One joint of the answer: where it stands ("at 20 mm", "in Joint 2"), its own factor, and its loads held against it, those with the bending in them first. */
export type FactorRow = { at: string; factor: number | null; held?: JointSafety };
/** What the joints allow with the factor, a sentence for each load the engine held against it. `who` names the adhesive where there are several. */
export function factorRows(rows: FactorRow[], force: string, who: string | null = null): string[] {
  const own = rows.filter((r) => r.factor !== null), each = new Set(rows.map((r) => r.factor)), same = each.size === 1;
  if (!own.length) return [];
  const known = (key: keyof JointSafety) => own.filter((r) => r.held?.[key]);
  const keys = (["breaks", "failure", "limit"] as const).filter((key) => known(key).length && !(key === "failure" && own.every((r) => r.held?.breaks)));
  const intro = same ? `With the factor of safety of ${shown(own[0].factor!)}` : "With each joint's own factor of safety", name = who ? `, for ${who}` : "";
  if (!keys.length) return [`${intro}${name} no load is given: there is none here to hold against it.`];
  return keys.map((key) => {
    const has = known(key), none = own.filter((r) => !r.held?.[key]), of = (r: FactorRow) => `${shown(Math.abs(r.held![key]!.allows))} ${force} ${r.at}${same ? "" : ` (${shown(r.factor!)})`}`;
    const kept = has.filter((r) => r.held![key]!.kept === true), not = has.filter((r) => r.held![key]!.kept === false), ats = (list: FactorRow[]) => listed(list.map((r) => r.at)), nor = (list: FactorRow[]) => [list.slice(0, -1).map((r) => r.at).join(", "), list[list.length - 1].at].filter(Boolean).join(" or ");
    const verdict = !kept.length && !not.length ? "" : !not.length ? `. The load stated keeps it ${ats(kept)}` : !kept.length ? `. The load stated does not keep it ${nor(not)}` : `. The load stated does not keep it ${nor(not)}, and does ${ats(kept)}`;
    return `${intro}${name}, ${heldBy(key)} allows ${listed(has.map(of))}${none.length ? `; not known ${ats(none)}` : ""}${verdict}.${!same && own.length < rows.length ? ` No factor is stated ${ats(rows.filter((r) => r.factor === null))}.` : ""}`;
  });
}
/** The words of such an answer with the factor of safety said: what it allows stands right under what leads, which is then said to be before the factor; with none
 * stated that is said last; and where part of the message is not counted, that stands first and no load is said to be carried. */
export function withFactorLines<T extends { lead: string; second: string | null; rest: string[] }>(view: T, lines: string[], leadIsLoad: boolean, uncounted: Uncounted = false): T {
  const loads = leadIsLoad || lines.length > 0 || [view.lead, view.second ?? "", ...view.rest].some((line) => /elastic|\bfails?\b|strength|\bcarries\b/i.test(line));
  if (!loads) return view;
  const under = view.second === null ? view.rest : [view.second, ...view.rest];
  const bare = under.flatMap((line) => (!STAYS.test(line) ? [line] : uncounted ? [] : [line.replace(/\.$/, `,${NO_FACTOR_SAID}.`)]));
  const said = [...(uncounted ? [`Part of what you wrote is not counted in these loads. ${settles(uncounted)}`] : []), ...lines, ...bare, ...(lines.length ? [] : [NO_FACTOR])];
  return { ...view, lead: lines.length && leadIsLoad ? `${view.lead}, before the factor of safety` : view.lead, second: said[0] ?? null, rest: said.slice(1) };
}
const STAYS = /\bstays? elastic\b/i;
