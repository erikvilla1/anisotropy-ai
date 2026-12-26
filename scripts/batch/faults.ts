/** One list of what went wrong in a set (ADR-0241): the problems that failed the same way stand together, so one fix is made once. */
import type { Judged, Mark } from "./judge";

export type Fault = { mark: Mark; step: string; why: string; problems: string[] };
/** The set's solvers woken before its first problem (ADR-0241 amendment 2): how many it asked for, how many were awake and free when it
 * began, and how long it waited for them. */
export type Woken = { wanted: number; free: number; seconds: number };
export type Summary = { asked: number; marks: Record<Mark, number>; seconds: number; slowest: number; longestWait: number | null; solves: number; finished: number };

/** The cause without what differs from one problem to the next: its numbers, ids and quoted words. */
export function causeOf(j: Judged): string {
  return [j.mark, j.step ?? "", (j.why ?? "").toLowerCase().replace(/[0-9a-f]{8}-[0-9a-f-]{27}/g, "*").replace(/["“'‘][^"”'’]{1,80}["”'’]/g, "*")
    .replace(/[-−]?\d[\d.,]*(e[-+]?\d+)?/g, "#").replace(/\s+/g, " ").trim()].join("|");
}

/** The faults, the one with the most problems first. */
export function faultsOf(results: readonly Judged[]): Fault[] {
  const groups = new Map<string, Fault>();
  for (const j of results) {
    if (j.mark === "right" || j.mark === "answered") continue;
    const cause = causeOf(j), fault = groups.get(cause);
    if (fault) fault.problems.push(j.id);
    else groups.set(cause, { mark: j.mark, step: j.step ?? "", why: j.why ?? "", problems: [j.id] });
  }
  return [...groups.values()].sort((a, b) => b.problems.length - a.problems.length);
}

export function summaryOf(results: readonly Judged[], seconds: number): Summary {
  const marks: Record<Mark, number> = { right: 0, wrong: 0, "asked back": 0, crashed: 0, answered: 0 };
  for (const j of results) marks[j.mark] += 1;
  const waits = results.flatMap((j) => (j.waited === null ? [] : [j.waited]));
  return { asked: results.length, marks, seconds, slowest: Math.max(0, ...results.map((j) => j.seconds)), longestWait: waits.length ? Math.max(...waits) : null,
    solves: results.reduce((n, j) => n + j.solves, 0), finished: results.filter((j) => j.mark !== "crashed").length };
}

const time = (s: number) => (s < 90 ? `${Math.round(s)} s` : `${(s / 60).toFixed(1)} min`);
const cell = (words: string) => words.replace(/\|/g, "\\|").replace(/\s+/g, " ").trim();

/** The list as a person reads it: the count, each fault once with its problems, what is reported whatever the mark, then every problem. */
export function faultList(name: string, results: readonly Judged[], seconds: number, woken: Woken | null = null): string {
  const s = summaryOf(results, seconds), faults = faultsOf(results);
  const counted = (Object.entries(s.marks) as [Mark, number][]).filter(([, n]) => n).map(([mark, n]) => `${n} ${mark}`).join(", ");
  const out = [`# ${name}`, "", `${s.asked} problems: ${counted}. The set took ${time(s.seconds)}, its slowest problem ${time(s.slowest)}.`
    + (s.longestWait === null ? " No problem needed a solver." : ` ${s.solves} solves; the longest wait for a solver was ${time(s.longestWait)}.`)
    + (woken === null ? "" : ` Before the first problem ${woken.free} of ${woken.wanted} solvers were awake and free, after ${time(woken.seconds)} of the set's time.`), "", "## Faults", ""];
  if (!faults.length) out.push("None.", "");
  faults.forEach((f, i) => out.push(`${i + 1}. **${f.mark[0].toUpperCase()}${f.mark.slice(1)}, ${f.step}** (${f.problems.length}: ${f.problems.join(", ")}). ${f.why}`));
  if (faults.length) out.push("");
  const notes = results.flatMap((j) => j.notes.map((n) => `- ${j.id}: ${n}`));
  if (notes.length) out.push("## Also seen", "", ...notes, "");
  out.push("## Every problem", "", "| Problem | Kind | Mark | Stopped at | Time | Wait for a solver |", "|---|---|---|---|---|---|",
    ...results.map((j) => `| ${cell(j.id)} | ${cell(j.kind ?? "")} | ${j.mark} | ${j.step ?? ""} | ${time(j.seconds)} | ${j.waited === null ? "" : time(j.waited)} |`), "");
  return out.join("\n");
}
