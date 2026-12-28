/** A factor of safety as the answers of a joint say it, bolted (ADR-0236 amendment 7) or bonded (ADR-0184 amendment 50): the words that say which one a load or
 * a margin was worked with, and what of a message is not counted. Pure; it words what the engine worked and computes nothing. */
import { shown } from "./repair";

export const NEARLY = 1e-8;
export const NO_FACTOR_SAID = " with no factor of safety applied";
export const withFactor = (factor?: number | null): string => (factor ? ` with the factor of safety of ${shown(factor)}` : NO_FACTOR_SAID);
/** Beside numbers that no factor goes into: the stresses of the solid model under the load as stated, and those of a formula. */
export const NOT_IN_THESE = "No factor of safety is in these numbers.";
/** A number of the message, or of one before it, that nothing in this answer uses, or a factor of safety it names and does not give: the answer then says no "it carries". */
export const UNCOUNTED = ", but part of what you wrote is not counted";

/** What of the message an answer does not count: "factor", a margin with no number, "factor 1.5", a factor of safety its words name or a number that may be one, "value", all else, or "both". */
export type Uncounted = false | "factor" | `factor ${number}` | "value" | "both";
/** What this answer leaves out, or an answer before it did (`before`). A factor of safety that was named, or a number that may be one, stays left out until a later
 * message states that very factor; a margin with no number until one states a factor other than the joint already holds (`held`). All else stays left out until a new joint, which ends everything: a width stated later settles no thickness, and a factor no strength that the message lowered ("reduced by 20 %"). */
export function factorOpen(unread: readonly { reason: string; quote?: string; settled_by?: "factor" | number | null }[], steps: readonly { tool: string; change?: unknown }[], before: Uncounted, held?: number): Uncounted {
  const change = steps.find((s) => s.tool === "describe")?.change as { whole?: unknown; stated?: { path?: unknown; value?: unknown }[] } | undefined;
  const stated = change?.stated?.find((e) => e.path === "safety.factor" && e.value !== held)?.value;
  const ends = (one: Uncounted): boolean => change?.whole === true || stated !== undefined && (one === "factor" || one === `factor ${Number(stated)}`);
  const open = new Set<Uncounted>((before === "both" ? (["factor", "value"] as const) : [before]).filter((one) => one && !ends(one)));
  for (const { reason, quote, settled_by: by } of unread) {
    if (reason === "no_factor") open.add(by === "factor" ? by : typeof by === "number" ? `factor ${by}` : "value");
    else if (reason === "not_used" || reason === "held_already" || /\d/.test(quote ?? "")) open.add("value");
  }
  if (open.size < 2) return [...open][0] ?? false;
  return open.has("factor") ? "both" : "value"; // two that end apart: only the whole joint ends both
}
/** What the conversation was kept with, read back; a word not known here leaves both open. */
export const keptUncounted = (kept: unknown): Uncounted => (!kept ? false : kept === "value" || kept === "factor" || typeof kept === "string" && /^factor \d+(?:\.\d+)?$/.test(kept) ? kept as Uncounted : "both");
/** What ends what is left out, in words: an answer after it no longer shows the part of the message it was. */
export const settles = (left: Exclude<Uncounted, false>): string => left === "factor" ? "To settle it, state the factor of safety."
  : left === "both" ? "To settle it, state the whole joint again with its factor of safety and that part in it."
  : left === "value" ? "To settle it, state the whole joint again with that part in it, or without it if it does not count."
  : `If it is a factor of safety of ${left.slice(7)}, state it as one. If not, state the whole joint again with that part in it.`;
