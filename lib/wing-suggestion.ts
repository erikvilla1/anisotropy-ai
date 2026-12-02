/** One change to try after a wing's result (ADR-0165). The API works the wing by hand, lets written rules offer plies for the check that
 * governs (0° for bending, ±45° for shear and buckling, on the skin, the webs or the spar caps, from the root to a share of the half
 * span), works each on a copy and picks one by the founder's rule: a failing wing the lightest change that makes every margin zero or
 * more, a passing wing the most margin per unit of mass added. This file reads that answer and puts it into the chat's words, and shapes
 * the pick as a change preview (ADR-0128), so the chat's own preview card shows it and Apply applies it. Nothing here computes a
 * number (ADR-0001). */
import { asksSuggestion } from "./result-suggestion";
import { marginText, shown, unitText } from "./wing";
import type { PlyChange, WingChangePreview, WingSummary } from "./wing-chat";
import type { WingDescription, WingRule } from "./wing";

/** The check that governs, as `suggestion.lowest_margin` in the engine writes it. */
export type WingLowest = {
  case: number; label: string; altitude: number; check: string; margin_ultimate: number;
  station: number | null; member: string | null; ply_angle: number | null; mode: string | null;
};
export type WingSuggested = {
  rule: string; title: string; why: string; changes: PlyChange[]; words: string; wing: WingDescription; after: WingSummary;
  rise: number; margin_added: number; mass_added: number; per_mass: number | null; rules: WingRule[];
};
export type WingTried = {
  rule: string; title: string; why: string; state: "worked" | "refused"; reason?: string;
  after?: WingSummary; margin_added?: number; mass_added?: number; per_mass?: number | null;
};
export type WingSuggestion = {
  run_id: string | null; state: "found" | "none"; basis: "passes" | "closest" | "per_mass" | null; lowest: WingLowest | null;
  passes: boolean | null; before: WingSummary | null; suggestion: WingSuggested | null; tried: WingTried[]; reason: string | null;
  units: Record<string, string>; seconds: number;
};

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);
const isSummary = (value: unknown): value is WingSummary => isObject(value) && typeof value.mass === "number" && isObject(value.lowest);

/** The API's answer, checked: a state it knows, and for one found, the change, the wing it gives and the summaries either side. */
export function readWingSuggestion(payload: unknown): WingSuggestion {
  const unreadable = () => new Error("The suggestion could not be read.");
  if (!isObject(payload) || !["found", "none"].includes(String(payload.state)) || !isObject(payload.units) || typeof payload.seconds !== "number") throw unreadable();
  const picked = payload.suggestion;
  if (payload.state === "found") {
    if (!isObject(picked) || typeof picked.title !== "string" || typeof picked.words !== "string" || !Array.isArray(picked.changes) || !picked.changes.length
      || !isObject(picked.wing) || !isSummary(picked.after) || !isSummary(payload.before) || !Array.isArray(picked.rules)) throw unreadable();
  } else if (typeof payload.reason !== "string") throw unreadable();
  return { basis: null, lowest: null, passes: null, before: null, suggestion: null, tried: [], reason: null, run_id: null, ...payload } as unknown as WingSuggestion;
}

/** The pick as a change preview, for the chat's preview card: its table, its rules and its Apply. */
export function suggestionPreview(answer: WingSuggestion): WingChangePreview | null {
  const picked = answer.suggestion;
  if (answer.state !== "found" || !picked || !answer.before) return null;
  return { run_id: answer.run_id, engine_version: "", change: picked.changes[0], words: picked.words, wing: picked.wing, before: answer.before,
           after: picked.after, units: answer.units, rules: picked.rules };
}

const BASIS: Record<NonNullable<WingSuggestion["basis"]>, string> = {
  passes: "The lightest change tried that makes every margin zero or more.",
  closest: "None of the changes tried makes the wing pass; this one comes closest.",
  per_mass: "The most margin for the mass it adds, of the changes tried.",
};

export type WingSuggestionLines = {
  heading: string;
  /** the lowest margin before and after, and the mass added, in one bold line */
  line: string | null;
  /** the lowest margin's labels and the basis of the pick, muted */
  basis: string | null;
  why: string | null;
  /** under Details: what else was tried, and how long it took */
  details: string[];
};

/** The answer in the chat's words: the change as the heading, the margin before and after with the mass added, the lowest margin's place
 * and why this change, and under Details the others tried, each with its margin and mass or the reason it was refused. */
export function wingSuggestionLines(answer: WingSuggestion): WingSuggestionLines {
  const mass = unitText(answer.units.mass ?? "kg");
  const timing = `Each change worked by hand on a copy, ${shown(answer.seconds, 2)} s in all. The finite element check confirms a change once applied.`;
  if (answer.state !== "found" || !answer.suggestion || !answer.before) {
    const tried = answer.tried.map(triedLine(mass));
    return { heading: "No change to suggest", line: null, basis: answer.reason, why: null, details: answer.tried.length ? [...tried, timing] : [] };
  }
  const picked = answer.suggestion;
  const before = answer.before.governing?.margin_ultimate ?? null, after = picked.after.governing?.margin_ultimate ?? null;
  const moved = picked.after.governing && answer.before.governing && picked.after.governing.check !== answer.before.governing.check
    ? ` (now ${picked.after.governing.check})` : "";
  const line = `Lowest margin ${marginText(before)} → ${marginText(after)}${moved} · ${shown(picked.mass_added, 3)} ${mass} added, one side`;
  return { heading: picked.title, line, basis: answer.basis ? BASIS[answer.basis] : null, why: picked.why,
           details: [...answer.tried.map(triedLine(mass)), timing] };
}

const triedLine = (mass: string) => (t: WingTried): string => t.state === "refused"
  ? `${t.title}: not offered. ${t.reason ?? ""}`.trim()
  : `${t.title}: lowest margin ${marginText(t.after?.governing?.margin_ultimate ?? null)}, ${shown(t.mass_added ?? null, 3)} ${mass} added.`;

/** What a wing's or a repair's engineer says besides the coupon's words: where to add plies, the best change, the first limit or the
 * lowest margin raised, more margin, and loose typing. */
const CHANGE_TO_TRY = [
  /\bwhere\s+(?:should|would|could|do|can)\s+(?:i|we|you)\s+(?:add|put)\s+(?:the\s+|more\s+|some\s+|extra\s+)?(?:plies|ply|material|reinforcement)\b/i,
  /^\s*(?:what(?:'s|’s|s|\s+is)\s+)?(?:the\s+)?best\s+(?:single\s+|one\s+)?(?:design\s+)?change\b/i,
  /\bhow\s+(?:can|could|do|should|would|might)\s+(?:i|we|you)\s+(?:raise|increase|improve|boost|lift)\s+(?:the\s+|its\s+|my\s+)?(?:first\s+limit|elastic\s+limit|limit\s+load|lowest\s+margin|mos\b|m\.s\.)/i,
  /\bhow\s+(?:to|(?:can|could|do|should)\s+(?:i|we|you))\s+(?:get|gain|find)\s+more\s+(?:margin|strength)\b/i,
  /^\s*(?:any|got\s+any)\s+(?:sugg?estions?|recc?omm?endations?|ideas?)\b/i,
  /^\s*sugg?est\s+(?:something|anything)\b/i,
];

/** Whether a message asks for a change to try: the coupon's words (ADR-0152), with the wing, the repair or the patch for "it" ("how do I
 * make the wing pass", "suggest a change to the repair"), and the wing's and the repair's own ("where should I add plies?"). */
export function asksChangeToTry(text: string): boolean {
  return asksSuggestion(text) || asksSuggestion(text.replace(/\b(?:the\s+|my\s+|this\s+)?(?:wing|repair|patch)(?:'s)?\b/gi, "it"))
    || CHANGE_TO_TRY.some((pattern) => pattern.test(text));
}

/** "No result to suggest from yet": a wing the engine cannot work has no margin to raise. */
export const NO_WING_RESULT = { heading: "No result to suggest from yet", line: "A change is suggested from the wing's result: fill in the steps until the wing is worked, then ask again." };
