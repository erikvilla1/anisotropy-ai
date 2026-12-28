/** A stated plate problem read into fields the engineer confirms before anything is set up (ADR-0233). The start box sends a statement
 * of a layered plate with its sizes to the API (`/v1/workspace/readings`); the card shows each field with the words it was read from,
 * marks what is unsure, and offers a pick where one settles it. On Confirm the server makes the setup by code and keeps it as a
 * project with a plan; the start box approves that plan and leaves it here for the project's page, whose assistant shows it running.
 * Pure but for the tab's storage: `tests/reading.test.ts` runs it in Node. */

import type { WorkspaceAsk } from "./draft";
import { damagedPanel, pulledToFailure, statesSizes } from "./part-start";
import { readBolted, readJoint, readRepair, readScarf, pulledStrip } from "./work-intent";
import type { JobStatus, Plan } from "./studio-api";

export const FIELD_ORDER = ["size", "layup", "zero", "material", "supports", "loads", "units", "places", "asks"] as const;
export type FieldState = "read" | "assumed" | "check" | "missing";
export type ReadingLine = { text: string; quote: string };
export type ReadingFlag = { code: string; words: string; state: FieldState; choice?: { key: string; options: { value: string; words: string }[] } };
export type ReadingField = { name: string; shown_as: string; state: FieldState; lines: ReadingLine[]; flags: ReadingFlag[] };
export type EdgeHold = "open" | "free" | "supported" | "clamped" | "guided";
export type ReadingPicture = {
  x: string; y: string; ratio: number; zero: "x" | "y" | null; clockwise: boolean; hole: boolean; plies: string[];
  edges: Record<"x_low" | "x_high" | "y_low" | "y_high", EdgeHold>;
  loads: { quantity: string; component: string; on: string; sense: string; shape: string }[];
};
export type ReadingCardData = {
  kind: string; fields: ReadingField[]; picture: ReadingPicture | null; ready: boolean;
  needs: { field: string; words: string }[]; cannot: string[]; left: string[]; answers: string[];
  /** A strip whose end is moved and whose failure load is asked: a part is followed there, and the plate's page stops at the first ply. */
  pastFirstPly: boolean;
};
export type Reading = { id: string; state: "proposed" | "refused" | "unavailable" | "capped" | "approved"; statement: string; card: ReadingCardData | null; reason: string | null };

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const text = (v: unknown): string => (typeof v === "string" ? v : "");
const texts = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);
const records = (v: unknown): Record<string, unknown>[] => (Array.isArray(v) ? v.filter(isRecord) : []);
const STATES: readonly unknown[] = ["read", "assumed", "check", "missing"];
const HOLDS: readonly unknown[] = ["open", "free", "supported", "clamped", "guided"];
/** A state the page does not know is shown as one to look at, never as read. */
const stateOf = (v: unknown): FieldState => (STATES.includes(v) ? v as FieldState : "check");

function flagOf(raw: Record<string, unknown>): ReadingFlag {
  const options = isRecord(raw.choice) ? records(raw.choice.options).map((o) => ({ value: text(o.value), words: text(o.words) })).filter((o) => o.value && o.words) : [];
  const key = isRecord(raw.choice) ? text(raw.choice.key) : "";
  return { code: text(raw.code), words: text(raw.words), state: stateOf(raw.state), ...(key && options.length ? { choice: { key, options } } : {}) };
}

function pictureOf(raw: unknown): ReadingPicture | null {
  if (!isRecord(raw) || !isRecord(raw.edges) || typeof raw.ratio !== "number" || !(raw.ratio > 0)) return null;
  const hold = (side: string): EdgeHold => { const v = (raw.edges as Record<string, unknown>)[side]; return HOLDS.includes(v) ? v as EdgeHold : "open"; };
  return { x: text(raw.x), y: text(raw.y), ratio: raw.ratio, zero: raw.zero === "x" || raw.zero === "y" ? raw.zero : null, clockwise: raw.clockwise === true,
    hole: raw.hole === true, plies: texts(raw.plies),
    edges: { x_low: hold("x_low"), x_high: hold("x_high"), y_low: hold("y_low"), y_high: hold("y_high") },
    loads: records(raw.loads).map((l) => ({ quantity: text(l.quantity), component: text(l.component), on: text(l.on), sense: text(l.sense), shape: text(l.shape) })) };
}

/** The API's answer, checked; null when it does not read as a reading. */
export function readReading(payload: unknown): Reading | null {
  if (!isRecord(payload) || !text(payload.id) || !["proposed", "refused", "unavailable", "capped", "approved"].includes(text(payload.state))) return null;
  const raw = isRecord(payload.card) && isRecord(payload.card.fields) ? payload.card : null;
  const fields = raw ? raw.fields as Record<string, unknown> : {};
  const names = [...FIELD_ORDER.filter((n) => n in fields), ...Object.keys(fields).filter((n) => !(FIELD_ORDER as readonly string[]).includes(n))];
  const card = raw === null ? null : {
    kind: text(raw.kind), picture: pictureOf(raw.picture), ready: raw.ready === true, cannot: texts(raw.cannot), left: texts(raw.left), answers: texts(raw.answers), pastFirstPly: raw.past_first_ply === true,
    needs: records(raw.needs).map((n) => ({ field: text(n.field), words: text(n.words) })),
    fields: names.flatMap((name) => {
      const f = fields[name];
      return isRecord(f) ? [{ name, shown_as: text(f.shown_as) || name, state: stateOf(f.state),
        lines: records(f.lines).map((l) => ({ text: text(l.text), quote: text(l.quote) })).filter((l) => l.text), flags: records(f.flags).map(flagOf).filter((g) => g.words) }] : [];
    }) };
  return { id: text(payload.id), state: payload.state as Reading["state"], statement: text(payload.statement), card, reason: text(payload.reason) || null };
}



const PLIES = /\[[^\]\d]{0,6}[+\-−±]?\d[^\]]*\]|\b(ply|plies|lamina(e|te[sd]?|ted)?|lay-?ups?|stacking|cross-?ply|angle-?ply|composites?|graphite|orthotropic|prepreg)\b/i;

/** Whether a statement goes to the reader before anything else opens: it states sizes and speaks of plies, and it is no repair, joint,
 * wing or coupon of a test, which their own pages read. Which kind of problem it is, the reader itself says: one that is about no flat
 * plate goes on as before. */
export function readsAsPlate(statement: string, ask: WorkspaceAsk): boolean {
  if (!statesSizes(statement) || !PLIES.test(statement) || readRepair(statement) || readJoint(statement) || readBolted(statement) || readScarf(statement)) return false;
  if (pulledToFailure(statement)) return false; // followed to its largest load, which a part is and the reader's plate is not
  if (damagedPanel(statement)) return false; // solved with its damage, which a part is and the reader's plate is not (ADR-0237 amendment 6)
  if (ask.route === "draft") return ask.page === "coupon" && !couponOfATest(statement);
  if (ask.route === "workspace-open") return !(["wing", "repair", "joint", "coupon", "cad"] as string[]).includes(ask.target);
  return true;
}

/** A coupon of a test, by its own word or as a strip told by its layup and its pull (ADR-0124 amendment 6): its page reads it. */
const couponOfATest = (statement: string): boolean => /\bcoupons?\b|\bASTM\b/i.test(statement) || pulledStrip(statement);

/** What the start box does with a reading: show the card, or go on as before (no model, the day's requests used, or no plate). */
export const showsCard = (reading: Reading | null): reading is Reading & { card: ReadingCardData } =>
  reading !== null && reading.state === "proposed" && reading.card !== null && reading.card.kind === "plate";

/** Whether what was read is a part's work and not the plate's: it starts as a part, with no card, whatever words the statement used
 * (ADR-0206 amendment 40). */
export const startsAsPart = (reading: Reading | null): boolean => showsCard(reading) && reading.card.pastFirstPly;

/** A confirmed reading's plan, approved in the start box, on its way to its project's page. */
export type Confirmed = { project: string; statement: string; plan: Plan; job: JobStatus | null; blocked: string[] };
type SessionLike = { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void };
export const CONFIRMED_KEY = "anisotropy-confirmed-reading";

export function putConfirmed(storage: SessionLike | null | undefined, confirmed: Confirmed): boolean {
  try { storage?.setItem(CONFIRMED_KEY, JSON.stringify(confirmed)); return Boolean(storage); } catch { return false; }
}

/** The plan left for this project's page, once; null when there is none or it is another project's. */
export function takeConfirmed(storage: SessionLike | null | undefined, project: string): Confirmed | null {
  try {
    const stored = storage?.getItem(CONFIRMED_KEY);
    if (!stored) return null;
    storage?.removeItem(CONFIRMED_KEY);
    const got = JSON.parse(stored) as Partial<Confirmed> | null;
    return got && got.project === project && isRecord(got.plan) ? { project, statement: text(got.statement), plan: got.plan, job: got.job ?? null, blocked: texts(got.blocked) } : null;
  } catch {
    return null;
  }
}
