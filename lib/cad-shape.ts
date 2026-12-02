/** The part on the CAD page (ADR-0149): a coupon's or a plate's shape as the API reads it (`/v1/workspace/shape`, ADR-0148), the typed
 * shape changes the page and its assistant make, their preview over the part as it is, and Apply, which keeps them as a version of the one
 * project FEA also opens. Every size here is the project's row as written or the fea package's choice, as the API answered it, and every
 * relative change is worked out by the API in decimals: the page computes no number (ADR-0001). The page draws the part from these sizes
 * (`sketchForm`), which is a drawing, not a result. */
import { isUuid, projectOfRecord, uploadOf, type CouponProject } from "./project-store";
import { noPlanner, previewShapeChanges, projectShapeChanges, putProject, readShape, StudioError } from "./studio-api";
import { sameLines } from "./step-file";
import type { StudioForm } from "./studio-form";
import type { PlateLists } from "./studio-plate";

export const FEATURE_IDS = ["tabs", "hole", "dog_bone"] as const;
export type FeatureId = (typeof FEATURE_IDS)[number];

/** One typed shape change, as the API takes it (`ShapeChange`, ADR-0148). Numbers travel as the engineer wrote them. */
export type ShapeChange =
  | { action: "set"; size: string; value: string; unit?: string }
  | { action: "scale"; size: string; factor: string }
  | { action: "add"; size: string; value: string; unit?: string }
  | { action: "feature"; feature: FeatureId; on: boolean; sizes?: Record<string, string>; unit?: string };

export type ShapeSize = {
  key: string; label: string; names: string[];
  /** the row as written, or null when it is blank */
  value: string | null;
  /** the size the fea package chose for a blank row, and why; null when the row is written or nothing was chosen */
  chosen: { value: number; reason: string | null } | null;
  unit: string; rule: string | null;
  /** the feature the row belongs to, when it does */
  feature: FeatureId | null;
};
export type ShapeFeature = { id: FeatureId; title: string; on: boolean; sizes: string[]; needs: string[]; fixed: string | null };
export type StandardClass = { name: string; clause: string | null; note: string | null; sizes: Record<string, number> };
export type JudgedState = "fail" | "incomplete" | "warn" | "pass" | "unchecked";
export type Judged = {
  state: JudgedState;
  problems: { item: string; state: string; rows: string[]; message: string }[];
  waiting_on: { item: string; message: string }[];
};
export type ShapeMap = {
  template: "coupon" | "plate"; test: string | null; units: { system: string; length: string };
  sizes: ShapeSize[]; features: ShapeFeature[]; zones: string[];
  standard: { standard: string; classes: StandardClass[] } | null;
  notes: string[]; digest: string;
  /** what the setup check says about the shape; a preview's shape carries its own `judged` beside it */
  judged: Judged | null;
};
export type ShapePreview = {
  ok: boolean; done: string[]; refused: { change: number; reason: string }[];
  /** the row changes the shape changes were compiled into: what is set where no project is kept on the service */
  rows: Record<string, string>;
  digest: string; shape: ShapeMap; judged: Judged; content: { form: StudioForm; plate: PlateLists };
};

/** Why the version Apply makes was made, in the history's words (ADR-0113), when the changes came from the page's own controls. */
export const CAD_WHY = "Shape changed in CAD";

const isObject = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === "object" && !Array.isArray(v);
const text = (v: unknown): string | null => (typeof v === "string" ? v : null);
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const STATES: readonly JudgedState[] = ["fail", "incomplete", "warn", "pass", "unchecked"];

class Unreadable extends Error {}
const fail = (what: string): never => { throw new Unreadable(what); };

function readJudged(v: unknown): Judged {
  if (!isObject(v) || !STATES.includes(v.state as JudgedState)) fail("judged");
  const j = v as Record<string, unknown>;
  const problems = Array.isArray(j.problems) ? j.problems.filter(isObject).map((p) => ({
    item: String(p.item ?? ""), state: String(p.state ?? ""), rows: Array.isArray(p.rows) ? p.rows.map(String) : [], message: String(p.message ?? "") })) : [];
  const waiting = Array.isArray(j.waiting_on) ? j.waiting_on.filter(isObject).map((w) => ({ item: String(w.item ?? ""), message: String(w.message ?? "") })) : [];
  return { state: j.state as JudgedState, problems, waiting_on: waiting };
}

function readSize(v: unknown): ShapeSize {
  if (!isObject(v) || typeof v.key !== "string" || typeof v.label !== "string" || typeof v.unit !== "string") return fail("a size");
  const chosen = isObject(v.chosen) && finite(v.chosen.value) ? { value: v.chosen.value, reason: text(v.chosen.reason) } : null;
  const feature = FEATURE_IDS.includes(v.feature as FeatureId) ? (v.feature as FeatureId) : null;
  return { key: v.key, label: v.label, names: Array.isArray(v.names) ? v.names.map(String) : [], value: text(v.value), chosen, unit: v.unit,
    rule: text(v.rule), feature };
}

function readFeature(v: unknown): ShapeFeature {
  if (!isObject(v) || !FEATURE_IDS.includes(v.id as FeatureId) || typeof v.on !== "boolean") return fail("a feature");
  const list = (x: unknown) => (Array.isArray(x) ? x.map(String) : []);
  return { id: v.id as FeatureId, title: String(v.title ?? v.id), on: v.on, sizes: list(v.sizes), needs: list(v.needs), fixed: text(v.fixed) };
}

function readStandard(v: unknown): ShapeMap["standard"] {
  if (!isObject(v) || typeof v.standard !== "string" || !Array.isArray(v.classes)) return null;
  const classes = v.classes.filter(isObject).map((c) => ({ name: String(c.class ?? ""), clause: text(c.clause), note: text(c.note),
    sizes: Object.fromEntries(Object.entries(isObject(c.sizes) ? c.sizes : {}).filter(([, n]) => finite(n))) as Record<string, number> }));
  return { standard: v.standard, classes: classes.filter((c) => Object.keys(c.sizes).length > 0) };
}

/** The shape as the API answered it, checked before the page shows it; a `StudioError` in plain words when it cannot be read. */
export function readShapeMap(payload: unknown, judged?: unknown): ShapeMap {
  try {
    if (!isObject(payload) || (payload.template !== "coupon" && payload.template !== "plate") || !Array.isArray(payload.sizes) || typeof payload.digest !== "string") {
      return fail("the shape");
    }
    const units = isObject(payload.units) ? { system: String(payload.units.system ?? ""), length: String(payload.units.length ?? "") } : fail("the units");
    const given = judged ?? payload.judged;
    return {
      template: payload.template, test: text(payload.test), units, sizes: payload.sizes.map(readSize),
      features: Array.isArray(payload.features) ? payload.features.map(readFeature) : [],
      zones: Array.isArray(payload.zones) ? payload.zones.map(String) : [], standard: readStandard(payload.standard_sizes),
      notes: Array.isArray(payload.notes) ? payload.notes.map(String) : [], digest: payload.digest,
      judged: given === undefined || given === null ? null : readJudged(given),
    };
  } catch (error) {
    if (error instanceof Unreadable) {
      console.warn(`the shape could not be read: ${error.message}`);
      throw new StudioError("The part's shape could not be read. Try again.");
    }
    throw error;
  }
}

/** A preview of shape changes, checked before the page shows it. */
export function readShapePreview(payload: unknown): ShapePreview {
  if (!isObject(payload) || typeof payload.ok !== "boolean" || typeof payload.digest !== "string" || !isObject(payload.content)) {
    console.warn("the shape's preview could not be read");
    throw new StudioError("The preview could not be read. Try again.");
  }
  const judged = (() => { try { return readJudged(payload.judged); } catch { throw new StudioError("The preview could not be read. Try again."); } })();
  const content = payload.content;
  const rows = Array.isArray(payload.rows) ? Object.fromEntries(payload.rows.filter(isObject)
    .flatMap((r) => (r.action === "row" && typeof r.key === "string" && typeof r.value === "string" ? [[r.key, r.value]] : []))) : {};
  return {
    ok: payload.ok, done: Array.isArray(payload.done) ? payload.done.map(String) : [], digest: payload.digest, rows,
    refused: Array.isArray(payload.refused) ? payload.refused.filter(isObject).map((r) => ({ change: Number(r.change ?? 0), reason: String(r.reason ?? "") })) : [],
    shape: readShapeMap(payload.shape, payload.judged), judged,
    content: { form: (isObject(content.form) ? content.form : {}) as StudioForm, plate: (isObject(content.plate) ? content.plate : { supports: [], loads: [], regions: [] }) as PlateLists },
  };
}

// ------------------------------------------------------------------------------------------------ what the page shows of it

/** A size as shown: the row as written, or the package's choice for a blank row (`chosen` true), or null when neither is known. */
export function shownSize(size: ShapeSize): { text: string; chosen: boolean } | null {
  if (size.value !== null && size.value.trim()) return { text: size.value.trim(), chosen: false };
  if (size.chosen) return { text: String(size.chosen.value), chosen: true };
  return null;
}

/** The rows the part is drawn from: the project's, with each blank size row the package chose a size for filled with that size. Only the
 * drawing uses it; nothing is written back, so a blank row stays the software's to choose. */
export function sketchForm(form: StudioForm, shape: ShapeMap | null): StudioForm {
  if (!shape) return form;
  const filled: StudioForm = { ...form };
  for (const size of shape.sizes) {
    if (!(form[size.key] ?? "").trim() && size.chosen) filled[size.key] = String(size.chosen.value);
  }
  return filled;
}

/** Whether the part can be drawn: it has a length and a width, as written or chosen. */
export const drawable = (shape: ShapeMap | null): boolean =>
  !!shape && ["length", "width"].every((key) => { const size = shape.sizes.find((s) => s.key === key); return !!size && shownSize(size) !== null; });

/** What the check is waiting for, in the page's words: the parts of the setup FEA states. */
const WAITING_WORDS: Record<string, string> = {
  Coupon: "who runs it and when", "Units consistent": "its units", "Test standard": "its test standard", "Material defined": "its material",
  "Laminate assigned": "its plies", "Constraints defined": "its supports", "Load applied": "its load", "Loads defined": "its loads",
  "Mesh quality acceptable": "its element size",
};

function listed(items: string[]): string {
  return items.length > 1 ? `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}` : items[0] ?? "";
}

/** One line for what the setup check says about the shape (ADR-0148, `judged`), answer first. */
export function judgedWords(judged: Judged | null): string {
  if (!judged) return "Checking the shape…";
  const first = judged.problems.find((p) => p.state !== "warn") ?? judged.problems[0];
  switch (judged.state) {
    case "pass": return "The part can be made from these sizes.";
    case "warn": return `The part can be made, with a warning: ${first?.message || first?.item || "see the sizes"}.`;
    case "fail": return `The part cannot be made yet: ${first?.message || first?.item || "a size is missing"}.`;
    case "incomplete": {
      const waiting = [...new Set(judged.waiting_on.map((w) => WAITING_WORDS[w.item] ?? w.item.toLowerCase()))];
      return waiting.length ? `The sizes are fine. The whole part is checked once FEA has ${listed(waiting)}.` : "The sizes are fine.";
    }
    default: return "The shape could not be checked just now. Try again in a minute.";
  }
}

/** Why the part is not sent to FEA now (ADR-0154), as the button's reason and the assistant's answer: a change shown and not applied would
 * be left behind, for FEA gets the part as applied; a part the check refuses cannot be analysed. Null when it can go: a part not read yet,
 * or not read at all, goes too, for FEA checks it itself. Its first sentence is the heading the assistant gives. */
export function sendHeld(shape: ShapeMap | null, pending: number): string | null {
  if (pending > 0) return "Apply the change shown first. FEA gets the part as applied: say “apply”, or “no” to put the change away.";
  if (shape?.judged?.state !== "fail") return null;
  const first = shape.judged.problems.find((p) => p.state !== "warn") ?? shape.judged.problems[0];
  const why = (first?.message || first?.item || "a size is missing").replace(/\.$/, "");
  return `The part can't go to FEA yet. ${why[0].toUpperCase()}${why.slice(1)}.`;
}

/** The labels of the size rows the check marks, so the page marks those rows. */
export function markedRows(judged: Judged | null): Set<string> {
  return new Set((judged?.problems ?? []).filter((p) => p.state !== "warn").flatMap((p) => p.rows));
}

/** Whether a preview may be applied: every change made, and the part not refused by the check. */
export const applicable = (preview: ShapePreview | null): boolean => !!preview && preview.ok && preview.judged.state !== "fail" && preview.judged.state !== "unchecked";

/** A standard's size class, as its button says it ("250 × 15 mm, 56 mm tabs"). */
export function classWords(sizes: Record<string, number>, unit: string): string {
  const parts: string[] = [];
  if (sizes.length !== undefined && sizes.width !== undefined) parts.push(`${sizes.length} × ${sizes.width} ${unit}`);
  else for (const key of ["length", "width"]) if (sizes[key] !== undefined) parts.push(`${key} ${sizes[key]} ${unit}`);
  if (sizes.tab_length !== undefined) parts.push(`${sizes.tab_length} ${unit} tabs`);
  return parts.join(", ");
}

/** The changes a standard's size class makes: each of its sizes set as the standard gives it. */
export const classChanges = (sizes: Record<string, number>): ShapeChange[] =>
  Object.entries(sizes).map(([size, value]) => ({ action: "set", size, value: String(value) }));

// ---------------------------------------------------------------------------------------------------------------- Apply

/** What became of Apply, as for a CAD file's sizes (`lib/step-apply.ts`, ADR-0147): `applied` on the kept project, where `project` is it
 * as the service now holds it; `local` where the service keeps no project, `rows` set in this browser; `stale` when the setup is no
 * longer the one previewed, or the service's preview no longer says what was shown; `moved` when another project was opened meanwhile
 * (`kept` is this one as the service holds it, when the change was made before); `problem` with the words to show. */
export type ShapeApplied =
  | { state: "applied"; project: CouponProject }
  | { state: "local"; rows: Record<string, string> }
  | { state: "stale" }
  | { state: "moved"; kept: CouponProject | null }
  | { state: "problem"; words: string };

/** Apply, for the project the changes were previewed on. Where the service keeps the project: it is saved, the changes previewed there
 * once more, and applied on that preview's digest, by `by` and for `why`; the service judges the part again and refuses one that cannot
 * be made. Elsewhere the preview's rows are set in this browser. `open()` says what the page shows now, asked before every request and
 * once more when the last has answered (`shownNow` in `lib/step-apply.ts`). */
export async function applyShapeChanges(apiBaseUrl: string, project: CouponProject, changes: ShapeChange[], preview: ShapePreview,
  by: "you" | "assistant", why: string, open: () => "same" | "edited" | "other"): Promise<ShapeApplied> {
  const stopped = (): ShapeApplied | null => {
    const now = open();
    return now === "same" ? null : now === "edited" ? { state: "stale" } : { state: "moved", kept: null };
  };
  let halt = stopped();
  if (halt) return halt;
  if (isUuid(project.id)) {
    try {
      await putProject(apiBaseUrl, project.id, uploadOf(project));
      if ((halt = stopped())) return halt;
      const again = await projectShapeChanges(apiBaseUrl, project.id, changes);
      if (!again.ok || !sameLines(again.done, preview.done)) return { state: "stale" };
      if ((halt = stopped())) return halt;
      const kept = await projectShapeChanges(apiBaseUrl, project.id, changes, { base: again.digest, by, why });
      const record = kept.project ? projectOfRecord(kept.project) : null;
      if (record && record.kind === "fea") return open() === "other" ? { state: "moved", kept: record } : { state: "applied", project: record };
      return { state: "problem", words: "The change was made, but the project could not be read back. Reload the page." };
    } catch (error) {
      if (error instanceof StudioError && error.status === 409) return { state: "stale" };
      if (!noPlanner(error)) return { state: "problem", words: error instanceof StudioError ? error.message : "The change could not be applied. Try again." };
      // no project is kept on the service here: the rows are set in this browser, below
    }
    if ((halt = stopped())) return halt;
  }
  return { state: "local", rows: preview.rows };
}

export const CAD_STALE = "The part changed since this preview was made, so nothing was applied. Make the change again.";
/** Said after Apply when the units or the test changed while it ran (`rowsAfterApply`): the change is not kept on the page. */
export const cadChangedWords = (changed: "units" | "test"): string =>
  `The ${changed} changed while the change was being applied, so it is not kept here: make it again.`;
export const CAD_MOVED = "Another project was opened before the change was applied, so nothing was changed.";
export const CAD_MOVED_APPLIED = "The change was applied to the part it was made for. Another project is open now, and nothing was changed in it.";

/** The part's shape as the API reads it for the setup the page holds, with what the setup check says about it. */
export async function shapeOf(apiBaseUrl: string, form: StudioForm, plate: PlateLists, signal?: AbortSignal): Promise<ShapeMap> {
  return readShapeMap(await readShape(apiBaseUrl, { form, plate }, signal));
}

/** The preview of shape changes on the part as it stands, asked of the API (`previewShapeChanges`), read and checked. */
export async function previewShape(apiBaseUrl: string, form: StudioForm, plate: PlateLists, changes: ShapeChange[], signal?: AbortSignal): Promise<ShapePreview> {
  return readShapePreview(await previewShapeChanges(apiBaseUrl, { form, plate }, changes, signal));
}
