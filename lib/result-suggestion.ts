/** One change to try after a result (ADR-0152). The API previews the setup as it stands, reads its lowest margin (the criterion that fails
 * first on the verdict's basis, its R, the ply, the mode and the place), lets written rules offer a few changes for it (plies added at the
 * angle that carries the load, a weak ply turned, a wider part), previews each on a copy and offers the one that raises R the most. This
 * file reads that answer and puts it into the chat's words: the change as the heading, R before and after in one bold line, the lowest
 * margin's labels in one muted line, the rest under Details. Nothing here computes a number (ADR-0001, ADR-0051). */
import { heldSentence, MODE_SHORT, outsideWhere } from "./studio-answer";
import { customerText } from "./studio-copy";
import type { OutsideEarlier } from "./studio-api";

/** The lowest margin of a preview, as `suggestions.lowest_margin` in the API writes it. `measure` is what a change is judged by: R, or
 * with nonlinear geometry the failure index, since R is then no multiple of the load (ADR-0142). */
export type SuggestionMargin = {
  criterion: string; name: string; factor: number; index: number | null; fails: boolean; ply: number; angle: number; face: string | null;
  tied_plies: number[]; mode: string; mode_words: string; driver: string | null; element: number | null; place: string | null;
  basis: "gauge" | "whole"; basis_words: string; touches_held: boolean; at_held_corner: boolean; followed: boolean; measure: "factor" | "index";
  outside: { criterion: string; factor: number; place: string; touches_grip: boolean; near_tab: boolean } | null;
};
/** A row of the setup as the change sets it, the same typed change the planner and the setup's tools take (ADR-0143). */
export type SuggestionRow = { action: "row"; key: string; value: string };
export type Suggested = {
  rule: string; kind: "plies" | "shape"; title: string; why: string; changes: Record<string, unknown>[]; rows: SuggestionRow[]; done: string[];
  layup: { before: string; after: string } | null; after: SuggestionMargin;
  /** sizes the package chose for blank rows that the change moved with it (a coupon's standard sizes follow its layup's class) */
  sizes_moved: { row: string; label: string; before: number; after: number }[];
  digest_after: string;
};
export type SuggestionTried = { rule: string; kind: string; title: string; state: "raises" | "no_rise" | "refused" | "no_answer"; after: SuggestionMargin | null; reason: string | null };
export type Suggestion = {
  state: "suggested" | "none" | "no_answer" | "unsolved"; lowest: SuggestionMargin | null; suggestion: Suggested | null; tried: SuggestionTried[];
  reason: string | null; loading: "force" | "travel" | "pressure" | null; digest: string; previews: number; seconds: number;
};

const STATES = new Set(["suggested", "none", "no_answer", "unsolved"]);
const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);
const isMargin = (value: unknown): value is SuggestionMargin => isObject(value) && typeof value.name === "string" && typeof value.factor === "number"
  && typeof value.ply === "number" && typeof value.angle === "number" && typeof value.basis_words === "string" && Array.isArray(value.tied_plies);

/** The API's answer, checked: a state it knows, a lowest margin where one is given, and a suggestion with its rows and its margin after. */
export function readSuggestion(payload: unknown): Suggestion {
  const unreadable = () => new Error("The suggestion could not be read.");
  if (!isObject(payload) || !STATES.has(String(payload.state)) || !Array.isArray(payload.tried) || typeof payload.previews !== "number") throw unreadable();
  if (payload.lowest !== null && !isMargin(payload.lowest)) throw unreadable();
  const picked = payload.suggestion;
  if (payload.state === "suggested") {
    if (!isObject(picked) || typeof picked.title !== "string" || !Array.isArray(picked.rows) || !isMargin(picked.after) || !payload.lowest) throw unreadable();
    if (!picked.rows.every((r) => isObject(r) && r.action === "row" && typeof r.key === "string" && typeof r.value === "string")) throw unreadable();
  }
  return payload as unknown as Suggestion;
}

/** "ply 4 (90°)", or with the plies tied to it "plies 4 and 5 (90°)", as the suggestion's own reason names them. */
export function pliesWords(m: Pick<SuggestionMargin, "ply" | "angle" | "tied_plies" | "face">, print: (value: number) => string): string {
  const plies = [m.ply, ...m.tied_plies];
  const named = plies.length === 1 ? `ply ${m.ply}` : `plies ${plies.slice(0, -1).join(", ")} and ${plies.at(-1)}`;
  return `${named} (${print(m.angle)}°)${m.face ? `, ${m.face} face` : ""}`;
}

/** The margin as the chat says it: R, or with nonlinear geometry the failure index at the applied loading. */
const measured = (m: SuggestionMargin, print: (value: number) => string) => (m.measure === "index" && m.index !== null ? print(m.index) : print(m.factor));
const measureName = (m: SuggestionMargin) => (m.measure === "index" ? "Failure index" : "R");

/** The labels of a lowest margin, joined by " · ": the ply, the criterion, the stress that drives it and where it is read. */
export function marginLabels(m: SuggestionMargin, print: (value: number) => string): string {
  const mode = MODE_SHORT[m.driver ?? m.mode] ?? m.mode_words;
  return [`Lowest margin: ${pliesWords(m, print)}`, m.name, mode, m.basis_words.replace(/^the /, "")].join(" · ");
}

export type SuggestionLines = {
  heading: string;
  /** the bold line: R before and after, or R as it stands when nothing is offered */
  measure: string | null;
  /** the muted line of the lowest margin's labels */
  labels: string | null;
  /** shown open under the labels: why nothing is offered */
  lines: string[];
  /** folded under Details */
  details: string[];
  /** whether the card offers Apply */
  applies: boolean;
};

const capital = (words: string) => words.charAt(0).toUpperCase() + words.slice(1);
const said = (words: string | null) => { const shown = customerText(words); return shown ? `${capital(shown.replace(/[.\s]+$/, ""))}.` : null; };

/** The card the chat shows for an answer: no number but the API's, each printed as the page prints numbers. */
export function suggestionLines(answer: Suggestion, print: (value: number) => string): SuggestionLines {
  const low = answer.lowest;
  const labels = low ? `${marginLabels(low, print)} · at the applied load, with no factor of safety` : null; // no margin without its load (ADR-0099 amendment 22)
  const basis = `From quick solves of this setup${answer.previews > 1 ? " and of each change" : ""}, at the same mesh, in ${answer.seconds.toFixed(1)} s.`;
  const tried = (skip: string | null) => answer.tried.filter((t) => t.title !== skip).map((t) => {
    if (t.after && low) return `${t.title}: ${measureName(low)} = ${measured(t.after, print)}${t.state === "no_rise" ? ", no real rise" : ""}.`;
    return `${t.title}: not tried, ${customerText(t.reason) ?? "the setup check refuses it"}.`;
  });
  if (answer.state === "suggested" && answer.suggestion && low) {
    const s = answer.suggestion, after = s.after;
    const outside = low.outside ? outsideWhere(low.outside as unknown as OutsideEarlier, low.basis_words) : null;
    const others = tried(s.title);
    return {
      heading: s.title,
      measure: `${measureName(low)} = ${measured(low, print)} → ${measured(after, print)}`,
      labels,
      lines: [],
      details: [
        ...[said(s.why)].filter((l): l is string => !!l),
        ...(s.done.length || s.layup ? [[...s.done, ...(s.layup ? [`Layup: ${s.layup.before} → ${s.layup.after}`] : [])].join(" · ")] : []),
        ...s.sizes_moved.map((m) => `${m.label}, chosen for you, moves with it: ${print(m.before)} → ${print(m.after)}.`),
        `After it: ${pliesWords(after, print)} first, by ${after.name}${after.place ? `, ${after.place}` : ""}.`,
        ...(low.touches_held ? [`${heldSentence(low.at_held_corner)} Both values are read at the same mesh.`] : []),
        ...(outside && low.outside ? [`${outside.where} R = ${print(low.outside.factor)}, reported apart${outside.singular ? ": stress there grows with a finer mesh" : ""}.`] : []),
        ...(others.length ? [`Also tried: ${others.join(" ")}`] : []),
        `${basis} Apply it, then run to confirm.`,
      ],
      applies: s.rows.length > 0,
    };
  }
  if (answer.state === "none") {
    const others = tried(null);
    return { heading: "No change to suggest", measure: low ? `${measureName(low)} = ${measured(low, print)}` : null, labels,
      lines: [said(answer.reason) ?? "None of the changes tried raises R."], details: [...(others.length ? [`Tried: ${others.join(" ")}`] : []), basis], applies: false };
  }
  if (answer.state === "no_answer") {
    return { heading: "No margin to improve yet", measure: null, labels: null, lines: [said(answer.reason) ?? "The result gives no first-ply failure."], details: [], applies: false };
  }
  return { heading: "The setup does not solve as it is", measure: null, labels: null,
    lines: [said(answer.reason) ?? "Fix the setup, run it, then ask again."], details: [], applies: false };
}

/** What the chat says when a change is asked for and there is no result to suggest from. */
export const NO_RESULT_YET = { heading: "No result to suggest from yet", line: "A change is suggested after a result: run the analysis, then ask again." };

/** A message that asks for a change to try ("what should I change?", "any suggestions?", "how can I make it stronger?", "how do I raise
 * the margin?", "what's the next step?"): the chat answers with the suggestion card, from the result on the page. A change named in the
 * message ("make it 30 mm wider") is not this: the setup's readers take it. */
const SUGGEST = [
  /^\s*(?:any|got\s+any|do\s+you\s+have\s+(?:any|a)|i\s+(?:want|need|would\s+like)\s+(?:a|an|some))\s+(?:suggestions?|sugg?estions?|ideas?|recommendations?|improvements?)\b/i,
  /^\s*(?:suggestions?|sugg?estions?|recommendations?|ideas?)\s*[?.!]*\s*$/i,
  /\b(?:sugg?est|recommend|propose)\s+(?:me\s+)?(?:a|an|one|some|any|the\s+(?:best|next))?\s*(?:change|improvement|fix|tweak|modification|design\s+change|next\s+step)s?\b/i,
  /^\s*(?:so\s+)?(?:what|which)\s+(?:one\s+)?(?:design\s+)?(?:change\s+)?(?:should|would|could|do|can)\s+(?:i|we|you)\s+(?:change|try|suggest|recommend|improve|modify|tweak)\b/i,
  /^\s*(?:so\s+)?(?:what|which)\s+(?:one\s+)?(?:design\s+)?change\s+(?:should|would|could|do|can|might)\b/i,
  /\bhow\s+(?:can|could|do|should|would|might)\s+(?:i|we|you)\s+(?:make\s+it|get\s+it\s+to)\s+(?:stronger|safer|better|hold|pass|last)\b/i,
  /\bhow\s+(?:can|could|do|should|would|might)\s+(?:i|we|you)\s+(?:raise|increase|improve|boost|lift)\s+(?:the\s+|its\s+|my\s+)?(?:margins?|r|reserve(?:\s+factor)?|safety\s+(?:factor|margin)|factor\s+of\s+safety|strength(?:\s+ratio)?|failure\s+load|design|laminate|layup|coupon|plate|it)\b/i,
  /^\s*(?:please\s+)?(?:make|get)\s+it\s+(?:stronger|safer|hold|pass)\s*[.!?]*\s*$/i,
  /^\s*(?:what(?:'s|’s|s|\s+is)?\s+)?(?:the\s+)?next\s+(?:step|change|thing\s+to\s+try)\b(?!.*\b(?:in|of)\s+the\s+(?:setup|form)\b)/i,
  /^\s*what\s+(?:(?:should|do)\s+(?:i|we)\s+)?try\s+next\b|^\s*what\s+next\s*[?.!]*\s*$/i,
];
export const asksSuggestion = (text: string): boolean => SUGGEST.some((pattern) => pattern.test(text));

/** What the chat says beside the part of a message that asks for a change to try, when the same message sets the coupon up ("suggest one
 * change for my [45/0/-45/90]s IM7/8552 coupon pulled with 20 kN"): the setup's reader leaves that part unread, since it is no row, and
 * the chat asks for the change itself once the engineer applies the rows it proposes (ADR-0152 amendment 1). */
export const SUGGESTED_ONCE_APPLIED = "one change to try follows once you apply these";

/** The proposal card's unread lines with the ask for a change to try said as answered after Apply, not as something that cannot be set. */
export function suggestionOnApply<T extends { quote: string; words: string }>(lines: T[]): T[] {
  return lines.map((line) => (asksSuggestion(line.quote) ? { ...line, words: SUGGESTED_ONCE_APPLIED } : line));
}
