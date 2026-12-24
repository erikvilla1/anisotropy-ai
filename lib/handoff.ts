/** A message carried from one page to another (ADR-0124): the home page's box, the start screen's box and a section's chat leave it in
 * this tab's session storage, and the assistant of the page opened reads it once. `setUp` is the message that set a blank FEA project
 * up for a kind of work, shown at the head of that kind's chat so the talk reads on; `prompt` is the message the chat then reads.
 * `rows` are setup rows a plan already stated as numbers, by the form's keys, which the page opened takes as they are before it reads the
 * message: the open-hole coupon's test and sizes a part's plan read from the part (ADR-0172 amendment 10), so they do not depend on how
 * the coupon's chat reads the words. */

import { MAX_MESSAGE } from "./studio-api";

export const HANDOFF_KEY = "composite-scope-handoff";

export type Handoff = { prompt: string; setUp: string; rows: Record<string, string> };

type SessionLike = { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void };

const LIMIT = MAX_MESSAGE; // characters, as the chat's own box
const ROW_KEY = /^[a-z][a-z0-9_]{0,39}$/;
const ROW_LIMIT = 200; // characters of one row's value

/** The rows of a hand-off that look like a form's rows: a key of lower-case letters, digits and _, a string value of one row's length. */
function rowsOf(raw: unknown): Record<string, string> {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
  const rows: Record<string, string> = {};
  for (const [key, value] of Object.entries(raw as Record<string, unknown>)) {
    if (ROW_KEY.test(key) && typeof value === "string" && value.trim() && value.length <= ROW_LIMIT) rows[key] = value.trim();
  }
  return rows;
}

export function putHandoff(storage: SessionLike | null | undefined, handoff: Partial<Handoff>): boolean {
  const rows = rowsOf(handoff.rows);
  const payload = { prompt: (handoff.prompt ?? "").trim().slice(0, LIMIT), setUp: (handoff.setUp ?? "").trim().slice(0, LIMIT),
    ...(Object.keys(rows).length ? { rows } : {}) };
  if (!payload.prompt && !payload.setUp && !payload.rows) return true;
  try { storage?.setItem(HANDOFF_KEY, JSON.stringify(payload)); return Boolean(storage); } catch { return false; }
}

/** Whether this tab can carry a message to the page it opens: false where its storage is blocked, and the words would be lost on the way
 * (ADR-0124 amendment 1). Writes and removes a probe of its own. */
export function canCarry(storage: SessionLike | null | undefined): boolean {
  if (!storage) return false;
  try { storage.setItem(`${HANDOFF_KEY}-probe`, "1"); storage.removeItem(`${HANDOFF_KEY}-probe`); return true; } catch { return false; }
}

/** Whether a message waits for the page being opened; it is left where it is, for the page's chat to take. */
export function handoffWaits(storage: SessionLike | null | undefined): boolean {
  try { return !!storage?.getItem(HANDOFF_KEY); } catch { return false; }
}

/** The message left for this page, once: read and removed. Empty where nothing was left or storage is blocked. */
export function takeHandoff(storage: SessionLike | null | undefined): Handoff {
  const none = { prompt: "", setUp: "", rows: {} };
  try {
    const stored = storage?.getItem(HANDOFF_KEY);
    if (!stored) return none;
    storage?.removeItem(HANDOFF_KEY);
    const payload = JSON.parse(stored) as { prompt?: unknown; setUp?: unknown; rows?: unknown };
    return { prompt: typeof payload.prompt === "string" ? payload.prompt.trim().slice(0, LIMIT) : "",
      setUp: typeof payload.setUp === "string" ? payload.setUp.trim().slice(0, LIMIT) : "", rows: rowsOf(payload.rows) };
  } catch {
    return none;
  }
}
