/** A factor of safety as the answers of a joint say it, bolted (ADR-0236 amendment 7) or bonded (ADR-0184 amendment 50): the words that say which one a load or
 * a margin was worked with, and what of a message is not counted. Pure; it words what the engine worked and computes nothing. */
import { shown } from "./repair";

export const NEARLY = 1e-8;
export const NO_FACTOR_SAID = " with no factor of safety applied";
export const withFactor = (factor?: number | null): string => (factor ? ` with the factor of safety of ${shown(factor)}` : NO_FACTOR_SAID);
/** A number of the message, or of one before it, that nothing in this answer uses, or a factor of safety it names and does not give: the answer then says no "it carries". */
export const UNCOUNTED = ", but part of what you wrote is not counted";

/** What of the message an answer does not count: "factor", a number that may be a factor on the load, "value", another one, or "both". */
export type Uncounted = false | "factor" | "value" | "both";
/** What this answer leaves out, or an answer before it did (`before`). A factor stays left out until a later message states one other than the joint already
 * holds (`held`, the lower of two named may be the one it has). Another value stays left out until a new joint, which ends both: a width stated later settles no
 * thickness, and what the value was is not known. Each has its own end, so that a factor stated later never settles the value left beside it. */
export function factorOpen(unread: readonly { reason: string; quote?: string }[], steps: readonly { tool: string; change?: unknown }[], before: Uncounted, held?: number): Uncounted {
  const change = steps.find((s) => s.tool === "describe")?.change as { whole?: unknown; stated?: { path?: unknown; value?: unknown }[] } | undefined;
  const anew = change?.whole === true, settled = anew || change?.stated?.some((e) => e.path === "safety.factor" && e.value !== held) === true;
  const factor = unread.some((p) => p.reason === "no_factor") || (before === "factor" || before === "both") && !settled;
  const value = unread.some((p) => p.reason === "not_used" || p.reason === "held_already" || p.reason !== "no_factor" && /\d/.test(p.quote ?? "")) || (before === "value" || before === "both") && !anew;
  return factor && value ? "both" : factor ? "factor" : value ? "value" : false;
}
/** What the conversation was kept with, read back; a word not known here leaves both open. */
export const keptUncounted = (kept: unknown): Uncounted => (!kept ? false : kept === "value" || kept === "factor" ? kept : "both");
/** What ends what is left out, in words: an answer after it no longer shows the part of the message it was. */
export const SETTLES = { factor: "To settle it, state the factor of safety.", value: "To settle it, state the whole joint again with that part in it.", both: "To settle it, state the whole joint again with its factor of safety and that part in it." };
