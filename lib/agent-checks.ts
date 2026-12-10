/** The agents' own checks, shown to the engineer as warnings in the chat (ADR-0208 amendment 2; the founder's card "Show the agents' own
 * checks to engineers on the repair and part pages?": "Yes, as warnings in the chat", 2026-12-09).
 *
 * The Repair agent judges a repair's hand calculation by its own checks (`standing`, ADR-0208), and the CAD agent a part's shape (`shape`,
 * ADR-0208 amendment 1). Each check is a rule of good practice with a verdict (pass, warn, fail or not run) and a sentence, worked by the
 * engine. The chat says the ones that stand against the design, each in the engine's own sentence, once: a check already said is not said
 * again while it still stands, and one that clears and comes back is said again. Nothing here judges anything. */

export type OwnCheck = { name: string; verdict: string; says: string; where?: string[] };
export type OwnChecks = { checks: OwnCheck[] };
/** What a warning says in the chat: its heading, a line for each check, and the note under them. */
export type ChecksWarning = { heading: string; lines: string[]; note: string; names: string[] };

const AGAINST = ["warn", "fail"];

const isCheck = (c: unknown): c is OwnCheck => {
  if (typeof c !== "object" || c === null) return false;
  const v = c as Record<string, unknown>;
  return typeof v.name === "string" && typeof v.verdict === "string" && typeof v.says === "string";
};

/** A repair's `standing` or a part's `shape` as the API answers it, or null when there is none the page can read. */
export function readOwnChecks(value: unknown): OwnChecks | null {
  if (typeof value !== "object" || value === null) return null;
  const checks = (value as { checks?: unknown }).checks;
  return Array.isArray(checks) && checks.every(isCheck) ? { checks } : null;
}

/** The checks that stand against the design: those that warn or fail, in the engine's order. */
export function against(found: OwnChecks | null): OwnCheck[] {
  return found ? found.checks.filter((c) => AGAINST.includes(c.verdict)) : [];
}

/** A sentence of the engine's, as a line: its first letter a capital and a full stop at its end. */
export function asLine(says: string): string {
  const text = says.trim();
  const capital = text.charAt(0).toUpperCase() + text.slice(1);
  return /[.!?]$/.test(capital) ? capital : `${capital}.`;
}

const WHAT = {
  repair: { whose: "The repair's own checks", note: "Rules of good practice the repair is checked against on every change. They do not change its numbers." },
  part: { whose: "The part's shape", note: "Rules of thumb for holes and sizes, read from the file. They do not change any result." },
} as const;

/** The warning to say for the checks that stand against the design and were not said yet (`warned`, by name), or null when there is
 * none; and the names said from now on, those that still stand. */
export function checksToWarn(found: OwnChecks | null, warned: ReadonlySet<string>, of: keyof typeof WHAT): { warning: ChecksWarning | null; warned: Set<string> } {
  const standing = against(found);
  const now = new Set(standing.map((c) => c.name));
  const fresh = standing.filter((c) => !warned.has(c.name));
  if (!fresh.length) return { warning: null, warned: now };
  const n = fresh.length;
  const heading = `${WHAT[of].whose}: ${n === 1 ? "one thing" : `${n} things`} to look at`;
  return { warning: { heading, lines: fresh.map((c) => asLine(c.says)), note: WHAT[of].note, names: fresh.map((c) => c.name) }, warned: now };
}
