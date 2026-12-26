/** The problems a set solved at once is made of (ADR-0241): read and checked before any browser is opened. */
import { readFileSync } from "node:fs";
import { basename, dirname, resolve } from "node:path";
import { MAX_MESSAGE } from "../../lib/studio-api";

/** A value the answer must show: `value` within `within` percent (1 unless said), near the words `near` when the page shows several. */
export type Expected = { near?: string; value: number; unit?: string; within?: number };

export type Problem = {
  /** a short name of its own in the set: what the fault list calls it */
  id: string;
  /** what the customer types in the start box, or in the chat of `open` */
  statement?: string;
  /** a page of the workspace to start on, in place of the start box */
  open?: string;
  /** what the customer says or presses next, in order: words are sent in the chat, `@press:Run analysis` presses what the page calls so,
   * and `@press:#solve-button` the part of the page with that test id */
  replies?: string[];
  /** plate, joint, repair, coupon ...: said in the list, never read by the site */
  kind?: string;
  /** the values a right answer shows; none, and the problem is only said to have been answered */
  expect?: Expected[];
};

/** Problems kept unseen are asked once, for a score, and never in a set: not by a folder's or a file's name, nor by the set's own mark. */
const SEALED = /sealed|held[-_ ]?back|unseen/i;

export const PRESS = "@press:";

/** The problems of a file: a JSON list, or one JSON object a line. Every fault of the file is said at once. */
export function readProblems(path: string): Problem[] {
  const whole = resolve(path);
  if (SEALED.test(basename(whole)) || SEALED.test(basename(dirname(whole)))) throw new Error(`${basename(whole)} is named as a sealed set: those are never solved in a set`);
  return parseProblems(readFileSync(whole, "utf-8"));
}

export function parseProblems(text: string): Problem[] {
  const trimmed = text.trim();
  if (!trimmed) throw new Error("the file holds no problem");
  const rows: unknown = trimmed.startsWith("[") ? JSON.parse(trimmed) : trimmed.split("\n").filter((line) => line.trim()).map((line, i) => {
    try { return JSON.parse(line) as unknown; } catch { throw new Error(`line ${i + 1} is not JSON`); }
  });
  if (!Array.isArray(rows) || rows.length === 0) throw new Error("the file holds no problem");
  const wrong: string[] = [], seen = new Set<string>();
  const problems = rows.map((row, i) => {
    const p = (row ?? {}) as Problem & { sealed?: unknown };
    const at = typeof p.id === "string" && p.id ? p.id : `problem ${i + 1}`;
    const no = (what: string) => wrong.push(`${at}: ${what}`);
    if (typeof p.id !== "string" || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,60}$/.test(p.id)) no("id is a short name of letters, digits, dots and dashes");
    else if (seen.has(p.id)) no("this id is used twice");
    seen.add(p.id);
    if (p.sealed || SEALED.test(String(p.id)) || SEALED.test(String(p.kind ?? ""))) no("a sealed problem is never solved in a set");
    if (p.statement !== undefined && (typeof p.statement !== "string" || !p.statement.trim())) no("statement is words");
    if (p.open !== undefined && (typeof p.open !== "string" || !/^\/workspace(\/|\?|$)/.test(p.open))) no("open is a page of the workspace, such as /workspace/repair");
    if (p.statement === undefined && p.open === undefined) no("it needs a statement, or a page to open");
    if (p.replies !== undefined && (!Array.isArray(p.replies) || !p.replies.every((r) => typeof r === "string" && r.trim()))) no("replies is a list of words");
    for (const said of [p.statement, ...(Array.isArray(p.replies) ? p.replies : [])]) {
      if (typeof said === "string" && [...said].length > MAX_MESSAGE) no(`a message has ${[...said].length} characters and the chat's box takes ${MAX_MESSAGE}`);
    }
    if (p.expect !== undefined && (!Array.isArray(p.expect) || !p.expect.every((e) => e && typeof e.value === "number" && Number.isFinite(e.value)
      && (e.within === undefined || (typeof e.within === "number" && e.within >= 0)) && [e.near, e.unit].every((w) => w === undefined || typeof w === "string")))) {
      no("expect is a list of {value, near, unit, within}, with value a number");
    }
    return { id: p.id, statement: p.statement, open: p.open, replies: p.replies, kind: p.kind, expect: p.expect };
  });
  if (wrong.length) throw new Error(wrong.join("\n"));
  return problems;
}

/** The problems a rerun asks: those the run before did not get right, in the file's order. A problem new to the file is asked too. */
export function missedOf(problems: readonly Problem[], before: readonly { id: string; mark: string }[]): Problem[] {
  const held = new Set(before.filter((b) => b.mark === "right" || b.mark === "answered").map((b) => b.id));
  return problems.filter((p) => !held.has(p.id));
}
