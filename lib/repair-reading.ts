/** A whole repair written in one message, read into fields the engineer confirms before anything is worked (ADR-0254 amendment 1): the card's data as
 * the API gives it (`/v1/workspace/repair-readings`), its repair drawn by the page's own drawings, and what one yes comes to: the table its page opens
 * on and an answer to every question. Which kind of repair a message is, and whether it is one at all, the reader says and not this file. Pure but
 * for the tab's storage: `tests/repair-reading.test.ts` runs it in Node. */

import { readReading, type Reading, type ReadingCardData } from "./reading";
import type { RepairDescription, RepairReport, RepairViews } from "./repair";
import type { ScarfReport, ScarfTable } from "./scarf";
import { readBolted } from "./work-intent";

export const REPAIR_FIELDS = ["kind", "laminate", "damage", "taper", "patch", "cover", "glue", "loads", "asks", "units"] as const;
export type RepairDrawing = { repair: { report: RepairReport; views: RepairViews } } | { scarf: { report: ScarfReport; table: ScarfTable } };
export type RepairReadingCardData = ReadingCardData & { drawing: RepairDrawing | null };
export type RepairReading = Omit<Reading, "card"> & { card: RepairReadingCardData | null };
export type RepairAnswered = { n: number; quote: string; words: string };
export type RepairConfirmed = { page: "repair" | "scarf"; kind: string; table: RepairDescription | ScarfTable | null; answers: RepairAnswered[]; limits: string[]; /** what to weigh before the numbers are used, shown under them */ caution: string; /** the message's own words with a number no value took: the card is gone after the yes, so the answers say it */ notUsed: string[] };

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const text = (v: unknown): string => (typeof v === "string" ? v : "");

/** What the page can draw, or null: a drawing that is not whole is left out, and the card stands without it. */
function drawingOf(raw: unknown): RepairDrawing | null {
  if (!isRecord(raw)) return null;
  const { repair, scarf } = raw;
  if (isRecord(repair) && isRecord(repair.report) && Array.isArray(repair.report.regions) && repair.report.regions.length > 0 && isRecord(repair.report.units)
    && isRecord(repair.views) && Array.isArray(repair.views.boundaries) && typeof repair.views.outer === "number") return { repair: repair as { report: RepairReport; views: RepairViews } };
  if (isRecord(scarf) && isRecord(scarf.report) && isRecord(scarf.report.shape) && typeof scarf.report.shape.length === "number" && isRecord(scarf.table))
    return { scarf: scarf as { report: ScarfReport; table: ScarfTable } };
  return null;
}

/** The API's answer, checked; null when it does not read as a repair's reading. The fields stand in the card's order, whatever order they came in. */
export function readRepairReading(payload: unknown): RepairReading | null {
  const read = readReading(payload);
  if (!read) return null;
  if (!read.card) return { ...read, card: null };
  if (read.card.kind !== "repair") return null;
  const place = (name: string) => { const at = (REPAIR_FIELDS as readonly string[]).indexOf(name); return at < 0 ? REPAIR_FIELDS.length : at; };
  // a field nothing was said of and nothing is asked of has no row
  const fields = read.card.fields.filter((f) => f.lines.length || f.flags.length).sort((a, b) => place(a.name) - place(b.name));
  const raw = (payload as { card: Record<string, unknown> }).card;
  return { ...read, card: { ...read.card, fields, drawing: drawingOf(raw.drawing) } };
}

/** What confirming came to, checked; null when it does not read as one. */
export function readRepairConfirmed(payload: unknown): RepairConfirmed | null {
  if (!isRecord(payload) || (payload.page !== "repair" && payload.page !== "scarf") || !Array.isArray(payload.answers)) return null;
  const answers = payload.answers.filter(isRecord).map((a) => ({ n: typeof a.n === "number" ? a.n : 0, quote: text(a.quote), words: text(a.words) }));
  if (answers.some((a) => !a.words)) return null;
  return { page: payload.page, kind: text(payload.kind), table: isRecord(payload.table) ? payload.table as RepairDescription : null, answers,
    limits: Array.isArray(payload.limits) ? payload.limits.filter((l): l is string => typeof l === "string") : [], caution: text(payload.caution),
    notUsed: Array.isArray(payload.not_used) ? payload.not_used.filter((l): l is string => typeof l === "string") : [] };
}

const MENDED = /\b(?:repair(?:s|ed|ing)?|patch(?:es|ed|ing)?|scarf(?:s|ed|ing)?|mend(?:s|ed|ing)?|doublers?|inlays?|inlaid)\b/i;
/** A part glued over or into an opening is a patch, whatever the message calls it. */
const GLUED = /\b(?:bonded|glued?|adhesives?|co-?cured)\b/i, OPENING = /\b(?:holes?|damaged?|crack(?:s|ed)?|cut-?outs?)\b/i;

const NUMBERS = /\d+(?:[.,]\d+)*/g;

/** Whether a message goes to the reader: it gives at least three numbers and speaks of something mended. No more is judged here: the reader takes the whole message,
 * and one that is of no bonded repair goes on as before. */
export const readsAsRepair = (message: string): boolean => (message.match(NUMBERS) ?? []).length >= 3 && (MENDED.test(message) || (GLUED.test(message) && OPENING.test(message))) && !readBolted(message);

/** Whether a reading is shown as a card, or the message goes on as before (no model, the day's requests used, or no repair). */
export const showsRepair = (reading: RepairReading | null): reading is RepairReading & { card: RepairReadingCardData } =>
  reading !== null && reading.state === "proposed" && reading.card !== null;

/** A confirmed repair on its way to its page: the message, the table the page opens on, and the answers for its chat. */
export type RepairHandoff = { statement: string; confirmed: RepairConfirmed };
/** The message with the words added on its card, as the conversation keeps it: a factor of safety said there counts from then on, as one said at first. */
export const wholeStatement = (statement: string, added: readonly string[]): string => [statement, ...added].join("\n");
/** What a page says of a card that was open when the page was closed: its reading is not asked for again unasked. */
export const CLOSED_BEFORE_YES = { title: "Not set up", text: "The page was closed before this repair was confirmed. Send the message again to read it." };
type SessionLike = { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void };
export const REPAIR_HANDOFF_KEY = "anisotropy-confirmed-repair";

export function putRepairHandoff(storage: SessionLike | null | undefined, handoff: RepairHandoff): boolean {
  try { storage?.setItem(REPAIR_HANDOFF_KEY, JSON.stringify(handoff)); return Boolean(storage); } catch { return false; }
}

/** The repair left for this page, once; null when there is none or it is the other page's, which it stays for. */
export function takeRepairHandoff(storage: SessionLike | null | undefined, page: RepairConfirmed["page"]): RepairHandoff | null {
  try {
    const got = JSON.parse(storage?.getItem(REPAIR_HANDOFF_KEY) ?? "null") as Partial<RepairHandoff> | null;
    const confirmed = readRepairConfirmed(got?.confirmed);
    if (!confirmed || confirmed.page !== page) return null;
    storage?.removeItem(REPAIR_HANDOFF_KEY);
    return { statement: text(got?.statement), confirmed };
  } catch {
    return null;
  }
}
