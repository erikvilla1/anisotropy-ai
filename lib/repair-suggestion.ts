/** One change to try after a repair's result (ADR-0165 amendment 1). The API works the repair by hand, lets written rules offer longer
 * steps, one more step, a longer overlap and a thicker bondline (never past 0.25 mm, the founder's limit), works each on a copy and picks
 * one: a repair past its first limit at its load gets the change that carries the load with the smallest repair, an elastic one the
 * largest rise. This file reads that answer and puts it into the chat's words, and shapes the pick as a change preview (ADR-0136), so the
 * chat's own preview card shows it and Apply applies it. Nothing here computes a number (ADR-0001). */
import { shown, unitText } from "./wing";
import type { RepairChangePreview, RepairSummary } from "./repair-chat";
import type { RepairDescription } from "./repair";
import { factorLine, type FactorSaid } from "./repair-safety";

export type RepairSuggested = {
  rule: string; title: string; why: string; change: Record<string, unknown>; words: string; repair: RepairDescription; after: RepairSummary;
  rise: number; limit_added: number; carries: boolean;
};
export type RepairTried = { rule: string; title: string; why: string; state: "worked" | "refused"; reason?: string; after?: RepairSummary; rise?: number };
export type RepairSuggestion = {
  run_id: string | null; state: "found" | "none"; basis: "carries" | "closest" | "largest" | null; past: boolean | null; before: RepairSummary;
  suggestion: RepairSuggested | null; tried: RepairTried[]; reason: string | null; units: RepairChangePreview["units"]; seconds: number;
};

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);
const isSummary = (value: unknown): value is RepairSummary => isObject(value) && typeof value.repair_diameter === "number" && "elastic_limit_load" in value;

/** The API's answer, checked: a state it knows, the repair as it is, and for one found, the change, the repair it gives and its summary. */
export function readRepairSuggestion(payload: unknown): RepairSuggestion {
  const unreadable = () => new Error("The suggestion could not be read.");
  if (!isObject(payload) || !["found", "none"].includes(String(payload.state)) || !isSummary(payload.before) || !isObject(payload.units)
    || typeof payload.seconds !== "number") throw unreadable();
  const picked = payload.suggestion;
  if (payload.state === "found") {
    if (!isObject(picked) || typeof picked.title !== "string" || typeof picked.words !== "string" || !isObject(picked.repair) || !isSummary(picked.after)) throw unreadable();
  } else if (typeof payload.reason !== "string") throw unreadable();
  return { basis: null, past: null, suggestion: null, tried: [], reason: null, run_id: null, ...payload } as unknown as RepairSuggestion;
}

/** The pick as a change preview, for the chat's preview card: its table and its Apply. */
export function repairSuggestionPreview(answer: RepairSuggestion): RepairChangePreview | null {
  const picked = answer.suggestion;
  if (answer.state !== "found" || !picked) return null;
  return { run_id: answer.run_id, engine_version: "", change: picked.change, words: picked.words, repair: picked.repair, before: answer.before,
           after: picked.after, units: answer.units };
}

const BASIS: Record<NonNullable<RepairSuggestion["basis"]>, string> = {
  carries: "Of the changes tried, the one that carries the load with the smallest repair.",
  closest: "None of the changes tried carries the load; this one comes closest.",
  largest: "Of the changes tried, the one that raises the first limit most.",
};

export type RepairSuggestionLines = { heading: string; line: string | null; basis: string | null; why: string | null;
  /** which factor of safety the loads count, or that they count none (ADR-0136 amendment 14); null where no load is given */
  factor: string | null; details: string[] };

/** The answer in the chat's words: the change as the heading, the first limit before and after in one bold line, why this change and the
 * basis of the pick, and under Details the others tried, each with its limit or the reason it was refused. */
export function repairSuggestionLines(answer: RepairSuggestion, factor?: FactorSaid): RepairSuggestionLines {
  const load = unitText(answer.units.force);
  const limit = (s: RepairSummary | undefined) => (s && s.elastic_limit_load !== null ? `${shown(s.elastic_limit_load)} ${load}` : "–");
  const tried = answer.tried.map((t) => (t.state === "refused" ? `${t.title}: not offered. ${t.reason ?? ""}`.trim() : `${t.title}: first limit ${limit(t.after)}.`));
  const timing = "Each change worked by hand on a copy; the adhesive's elastic limit is the measure. Solve the slice or follow the bond once applied to confirm it.";
  if (answer.state !== "found" || !answer.suggestion) {
    return { heading: "No change to suggest", line: null, basis: answer.reason, why: null, factor: factorLine(factor), details: tried.length ? [...tried, timing] : [] };
  }
  const picked = answer.suggestion;
  const stated = answer.before.load !== null ? ` · load ${shown(answer.before.load)} ${load}` : "";
  return { heading: picked.title, line: `First limit by hand ${limit(answer.before)} → ${limit(picked.after)}${stated}`,
           basis: answer.basis ? BASIS[answer.basis] : null, why: picked.why, factor: factorLine(factor), details: [...tried, timing] };
}
