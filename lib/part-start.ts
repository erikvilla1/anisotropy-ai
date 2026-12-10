/** The start of a part from words (ADR-0206 amendment 2). A whole problem typed in the start box with no file, which states the sizes of
 * its part and which no template's first draft takes, is sent to the API's start of a part (`/v1/workspace/part-starts`): a model reads
 * the shape, the server checks every number and makes the drawn part's description. The start box shows the plan's lines; on the
 * engineer's word the description is drawn as a STEP file (`/v1/part-drawings`) and left, with the whole statement, for the part's page,
 * which opens the file as it opens one brought in and gives the statement to the part's agents. No kind of project is picked. With no
 * model, past the day's planned requests, or a statement that is no part that can be drawn, the start box answers as before.
 * Pure: `tests/part-start.test.ts` runs it in Node. */

import type { Plan } from "./studio-api";
import { draftsPlate, type WorkspaceAsk } from "./draft";
import { readJoint, readRepair } from "./work-intent";

const NUMBER = String.raw`\d+(?:[.,]\d+)?`;
const UNIT = String.raw`\s*(?:mm|cm|m|in|inch|inches|millimet(?:er|re)s?|centimet(?:er|re)s?|met(?:er|re)s?)\b(?!\s*\/)`;
/** A length written with its unit: "300 mm", "1.2 m", "4 in", "12 inches", "30cm". */
const LENGTH = new RegExp(String.raw`(?<![\w.])${NUMBER}${UNIT}`, "gi");
/** Sizes written together before one unit: "500 x 350 mm", "18 by 12 in", "300x220mm", "300 × 220 × 3 mm". Each number is a length. */
const SIZES = new RegExp(String.raw`(?<![\w.])${NUMBER}(?:\s*(?:x|×|by)\s*${NUMBER})+${UNIT}`, "gi");

/** How many lengths a statement writes with a unit: each number of sizes written together, and each other length. */
export const lengthsIn = (text: string): number =>
  (text.match(SIZES) ?? []).reduce((n, sizes) => n + (sizes.match(/\d+(?:[.,]\d+)?/g)?.length ?? 0), 0)
  + (text.replace(SIZES, " ").match(LENGTH)?.length ?? 0);

/** Whether a statement says enough of a part to be read for its shape: two lengths written with a unit, the least a flat part has.
 * It is no reading of the part, only whether the model is asked at all. */
export const statesSizes = (text: string): boolean => lengthsIn(text) >= 2;

/** Whether the start of a part is tried in place of what the start box would do with a statement (`ask`, from `routeWorkspace`): it
 * states sizes, and today it would be offered the three sections or opened on the FEA page with no kind of its own. A repair, a
 * bonded joint, a coupon, a wing and a laminate keep the pages that read them. */
export function startsAPart(text: string, ask: WorkspaceAsk): boolean {
  if (!statesSizes(text)) return false;
  if (ask.route === "workspace-pick") return true;
  return ask.route === "workspace-open" && ask.target === "fea" && !readRepair(text) && !readJoint(text);
}

/** Whether a plate stated in the start box starts as a part on the one model, in place of a first draft on the plate's own page
 * (ADR-0206 amendment 16): the deployment says so (`plates_on_model`, which needs stages), the sentence would be drafted as a flat
 * plate, and it states the two sizes a panel is drawn from. A coupon of a test keeps its page. */
export function plateStartsOnModel(text: string, ask: WorkspaceAsk, opts: { platesOnModel: boolean; plates: boolean }): boolean {
  return opts.platesOnModel && ask.route === "draft" && ask.page === "coupon" && statesSizes(text) && draftsPlate(text, opts.plates);
}

/** A part's start as the start box shows it: the plan's lines, the description to draw and the statement that goes on whole. */
export type PartStart = { id: string; lines: string[]; description: Record<string, unknown>; statement: string };

/** What the start box does with the API's answer: show the plan, say the question asked back under the box, or answer as before
 * (refused, no model, the day's planned requests used, or an answer the page cannot read). */
export type StartOutcome =
  | { show: "plan"; start: PartStart }
  | { show: "question"; heading: string; words: string }
  | { show: "as-before" };

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);

export function startOutcome(plan: Plan): StartOutcome {
  if (plan.state === "question" && plan.question) return { show: "question", heading: "One question first", words: plan.question };
  if (plan.state !== "proposed") return { show: "as-before" };
  const description = plan.steps.find((s) => s.tool === "panel")?.change?.description;
  const words = plan.steps.find((s) => s.tool === "carry")?.change?.words;
  if (!isObject(description) || typeof words !== "string" || !words.trim()) return { show: "as-before" };
  return { show: "plan", start: { id: plan.id, lines: plan.steps.map((s) => s.line), description, statement: words } };
}

/** Where a drawn part waits for the part's page: this tab's session storage, read once. */
export const PART_START_KEY = "anisotropy-part-start";
/** One left longer than this is not opened: the engineer has moved on. */
const PART_START_MS = 10 * 60 * 1000;
/** The name the drawn file carries on the page; it is sent nowhere. */
export const DRAWN_FILE_NAME = "part-from-your-words.step";

/** A part's start as it is handed to the part's page: the statement, whole, and the STEP file it was drawn as, in base64. With no
 * file (`null`, ADR-0206 amendment 9) the statement alone goes on: the part's page asks the agents, whose first stage states the shape
 * and draws it on the engineer's word. */
export type DrawnStart = { statement: string; file_base64: string | null };

type SessionLike = { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void };

export function putPartStart(storage: SessionLike | null | undefined, drawn: DrawnStart, now = Date.now()): boolean {
  try { storage?.setItem(PART_START_KEY, JSON.stringify({ at: now, drawn })); return Boolean(storage); } catch { return false; }
}

/** The drawn part left for the part's page, once: read and removed. Null when none was left, it is older than ten minutes, or storage
 * is blocked. */
export function takePartStart(storage: SessionLike | null | undefined, now = Date.now()): DrawnStart | null {
  try {
    const stored = storage?.getItem(PART_START_KEY);
    if (!stored) return null;
    storage?.removeItem(PART_START_KEY);
    const payload = JSON.parse(stored) as { at?: unknown; drawn?: Partial<DrawnStart> };
    const drawn = payload.drawn;
    if (!drawn || typeof payload.at !== "number" || now - payload.at > PART_START_MS) return null;
    if (typeof drawn.statement !== "string" || !drawn.statement.trim()) return null;
    if (drawn.file_base64 === null) return { statement: drawn.statement, file_base64: null };
    if (typeof drawn.file_base64 !== "string" || !drawn.file_base64) return null;
    return { statement: drawn.statement, file_base64: drawn.file_base64 };
  } catch {
    return null;
  }
}

/** A base64 text as its bytes, or null when it is not base64. */
export function bytesOf(base64: string): Uint8Array | null {
  try {
    const text = atob(base64);
    const bytes = new Uint8Array(text.length);
    for (let i = 0; i < text.length; i += 1) bytes[i] = text.charCodeAt(i);
    return bytes;
  } catch {
    return null;
  }
}
