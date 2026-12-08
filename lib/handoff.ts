/** A message carried from one page to another (ADR-0124): the home page's box, the start screen's box and a section's chat leave it in
 * this tab's session storage, and the assistant of the page opened reads it once. `setUp` is the message that set a blank FEA project
 * up for a kind of work, shown at the head of that kind's chat so the talk reads on; `prompt` is the message the chat then reads. */

import { MAX_MESSAGE } from "./studio-api";

export const HANDOFF_KEY = "composite-scope-handoff";

export type Handoff = { prompt: string; setUp: string };

type SessionLike = { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void };

const LIMIT = MAX_MESSAGE; // characters, as the chat's own box

export function putHandoff(storage: SessionLike | null | undefined, handoff: Partial<Handoff>): boolean {
  const payload = { prompt: (handoff.prompt ?? "").trim().slice(0, LIMIT), setUp: (handoff.setUp ?? "").trim().slice(0, LIMIT) };
  if (!payload.prompt && !payload.setUp) return true;
  try { storage?.setItem(HANDOFF_KEY, JSON.stringify(payload)); return Boolean(storage); } catch { return false; }
}

/** Whether this tab can carry a message to the page it opens: false where its storage is blocked, and the words would be lost on the way
 * (ADR-0124 amendment 1). Writes and removes a probe of its own. */
export function canCarry(storage: SessionLike | null | undefined): boolean {
  if (!storage) return false;
  try { storage.setItem(`${HANDOFF_KEY}-probe`, "1"); storage.removeItem(`${HANDOFF_KEY}-probe`); return true; } catch { return false; }
}

/** The message left for this page, once: read and removed. Empty where nothing was left or storage is blocked. */
export function takeHandoff(storage: SessionLike | null | undefined): Handoff {
  const none = { prompt: "", setUp: "" };
  try {
    const stored = storage?.getItem(HANDOFF_KEY);
    if (!stored) return none;
    storage?.removeItem(HANDOFF_KEY);
    const payload = JSON.parse(stored) as { prompt?: unknown; setUp?: unknown };
    return { prompt: typeof payload.prompt === "string" ? payload.prompt.trim().slice(0, LIMIT) : "",
      setUp: typeof payload.setUp === "string" ? payload.setUp.trim().slice(0, LIMIT) : "" };
  } catch {
    return none;
  }
}
