/** A bounded search for a better wing or repair (ADR-0209): the API applies the written rules of one suggestion round after round to the
 * best designs found, at most 40 worked by hand in at most 3 rounds, and offers the 3 best. This file reads that answer, puts it into the
 * chat's words, and shapes each design found as a change preview (ADR-0128), so the chat's own preview card shows the one picked and
 * Apply applies it. Nothing here computes a number (ADR-0001) and nothing is applied unasked. */
import { marginText, shown, unitText } from "./wing";
import type { PlyChange, WingChangePreview, WingSummary } from "./wing-chat";
import type { WingDescription, WingRule } from "./wing";
import type { RepairChangePreview, RepairSummary } from "./repair-chat";
import type { RepairDescription } from "./repair";
import { factorLine, type SaidFactor } from "./repair-safety";

export type SearchStep = { rule: string; title: string; why: string; change: unknown };
export type WingFound = {
  rank: number; changes: SearchStep[]; words: string[]; design: WingDescription; judged: WingSummary & { units?: Record<string, string> };
  passes: boolean; mass_added: number; margin_added: number; rules: WingRule[];
};
export type DesignSearch<Found> = {
  run_id: string | null; kind: "repair" | "wing"; state: "found" | "none"; before: Record<string, unknown>; best: Found[];
  worked: number; rounds: number; capped: boolean; bounds: { tries: number; rounds: number } | null; reason: string | null;
  ranked_by: string | null; situations: string[];
};
export type WingSearch = DesignSearch<WingFound> & { before: WingSummary & { units?: Record<string, string> }; fails: boolean | null; any_passes: boolean | null };

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);

/** The API's answer, checked: a kind and state it knows, the counts, and each design with its words and judgement. */
export function readDesignSearch<Found>(payload: unknown, kind: "repair" | "wing"): DesignSearch<Found> {
  const unreadable = () => new Error("The search could not be read.");
  if (!isObject(payload) || payload.kind !== kind || !["found", "none"].includes(String(payload.state)) || !Array.isArray(payload.best)
    || typeof payload.worked !== "number" || !isObject(payload.before)) throw unreadable();
  for (const row of payload.best) {
    if (!isObject(row) || typeof row.rank !== "number" || !Array.isArray(row.words) || !isObject(row.design) || !isObject(row.judged)) throw unreadable();
  }
  if (payload.state === "none" && typeof payload.reason !== "string") throw unreadable();
  return { run_id: null, rounds: 0, capped: false, bounds: null, reason: null, ranked_by: null, situations: [], ...payload } as unknown as DesignSearch<Found>;
}

export type RepairFound = { rank: number; changes: SearchStep[]; words: string[]; design: RepairDescription; judged: RepairSummary; carries: boolean };
export type RepairSearch = DesignSearch<RepairFound> & { before: RepairSummary; past: boolean | null; any_carries: boolean | null;
  units: RepairChangePreview["units"] };

/** A repair found as a change preview: its first change, all its changes in words, the repair it makes and its summary against the repair's. */
export function repairFoundPreview(answer: RepairSearch, row: RepairFound): RepairChangePreview {
  return { run_id: answer.run_id, engine_version: "", change: (row.changes[0]?.change ?? {}) as Record<string, unknown>, words: row.words.join(" "),
           repair: row.design, before: answer.before, after: row.judged, units: answer.units };
}

/** How a repair's search is said: how many do better, each repair's changes, its first limit and its width across, the rule they are
 * ranked by and what was worked; none found, with the reason. No load is a strength. */
export function repairSearchLines(answer: RepairSearch, factor?: SaidFactor): SearchLines & { factor: string } {
  const load = unitText(answer.units?.force ?? "N/mm"), length = unitText(answer.units?.length ?? "mm");
  const worked = `${answer.worked} repairs worked by hand in ${answer.rounds} ${answer.rounds === 1 ? "round" : "rounds"}${answer.bounds ? `, at most ${answer.bounds.tries}` : ""}${answer.capped ? "; the bound stopped the search, so there may be better ones" : ""}.`;
  if (answer.state !== "found" || !answer.best.length) return { heading: "No repair does better than yours", factor: factorLine(factor), basis: answer.reason, rows: [], note: worked };
  const count = answer.best.length;
  const heading = answer.past && !answer.any_carries ? `None of the repairs tried stays elastic at the load; the ${count === 1 ? "closest" : `${count} closest`}`
    : `${count} ${count === 1 ? "repair does" : "repairs do"} better than yours`;
  const limit = (s: RepairSummary) => (s.elastic_limit_load !== null ? `${shown(s.elastic_limit_load)} ${load}` : "–");
  const rows = answer.best.map((row) => ({
    rank: row.rank, title: chainTitle(row.changes.map((c) => c.title)),
    line: `First limit by hand ${limit(answer.before)} → ${limit(row.judged)} · ${shown(row.judged.repair_diameter)} ${length} across${answer.before.load !== null && !row.carries ? " (still past the load)" : ""}`,
  }));
  return { heading, factor: factorLine(factor), basis: answer.ranked_by, rows,
           note: `Ranked by the hand calculation: solve the slice or follow the bond once applied to confirm it. ${worked}` };
}

/** A wing found as a change preview: its first ply change, all its changes in words, the wing it makes, and its summary against the wing's. */
export function wingFoundPreview(answer: WingSearch, row: WingFound): WingChangePreview {
  const first = (row.changes[0]?.change as PlyChange[] | undefined)?.[0] as PlyChange;
  return { run_id: answer.run_id, engine_version: "", change: first, words: row.words.join(" "), wing: row.design, before: answer.before,
           after: row.judged, units: answer.before.units ?? row.judged.units ?? {}, rules: row.rules ?? [] };
}

export type SearchLines = {
  heading: string;
  /** the basis of the order, muted */
  basis: string | null;
  /** one line per design found: its rank, its changes by their titles, what it gains and what it costs; the full words are the preview's */
  rows: { rank: number; title: string; line: string }[];
  /** that a hand calculation ranked them, and what was worked */
  note: string;
};

/** How a search is said: "3 designs do better than yours", each design's changes, its lowest margin and the mass it adds, the rule they
 * are ranked by, and what was worked; none found, with the reason. */
export function wingSearchLines(answer: WingSearch): SearchLines {
  const mass = unitText(answer.before.units?.mass ?? "kg");
  const worked = `${answer.worked} designs worked by hand in ${answer.rounds} ${answer.rounds === 1 ? "round" : "rounds"}${answer.bounds ? `, at most ${answer.bounds.tries}` : ""}${answer.capped ? "; the bound stopped the search, so there may be better ones" : ""}.`;
  if (answer.state !== "found" || !answer.best.length) {
    return { heading: "No design does better than yours", basis: answer.reason, rows: [], note: worked };
  }
  const count = answer.best.length;
  const heading = answer.fails && !answer.any_passes ? `None of the designs tried passes; the ${count === 1 ? "closest" : `${count} closest`}`
    : `${count} ${count === 1 ? "design does" : "designs do"} better than yours`;
  const before = answer.before.governing?.margin_ultimate ?? null;
  const rows = answer.best.map((row) => ({
    rank: row.rank, title: chainTitle(row.changes.map((c) => c.title)),
    line: `Lowest margin ${marginText(before)} → ${marginText(row.judged.governing?.margin_ultimate ?? null)}${row.passes ? "" : " (still fails)"} · ${shown(row.mass_added, 3)} ${mass} added, one side`,
  }));
  return { heading, basis: answer.ranked_by, rows,
           note: `Ranked by the hand calculation: the finite element check confirms a design once applied. ${worked}` };
}

/** A design's changes by their titles, in order, a title that repeats the one before but for where it ends said as "then the same to …":
 * "Add 2 0° plies to the skin from the root to 25 % span, then the same to 50 % span". */
export function chainTitle(titles: string[]): string {
  let said = "", before: string | null = null;
  for (const title of titles) {
    const at = title.lastIndexOf(" to ");
    const head = at > 0 ? title.slice(0, at) : null;
    said += !said ? title : head !== null && head === before ? `, then the same to ${title.slice(at + 4)}` : `; then ${title.charAt(0).toLowerCase()}${title.slice(1)}`;
    before = head;
  }
  return said;
}

/** Whether a message asks for a search of many designs rather than one change: find a better design, search for or compare designs,
 * optimise, a trade study, the best options. */
const SEARCH = [
  /\b(?:find|s(?:ea|e|a)rch(?:\s+for)?|look\s+for|show)\s+(?:me\s+)?(?:a\s+|some\s+|the\s+)?(?:bett?er|lighter|best|other)\s+(?:designs?|options?|wings?|repairs?|ways?|alternatives?)\b/i,
  /\bs(?:ea|e|a)rch\s+(?:for\s+)?(?:bett?er\s+)?(?:designs?|options?)\b/i,
  /\boptimi[sz](?:e|ation)\b/i,
  /\btrade\s+stud(?:y|ies)\b/i,
  /\b(?:best|top)\s+(?:3|three)\b/i,
  /\b(?:what\s+are\s+)?(?:my|the)\s+options\b/i,
];

export function asksSearch(text: string): boolean {
  return SEARCH.some((pattern) => pattern.test(text));
}
