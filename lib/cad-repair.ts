/** The patch repair on the CAD page (ADR-0157, slice 5 of the CAD plan): its shape as the API reads it (`/v1/repairs/shape-map`, ADR-0151),
 * the typed shape changes it previews (`/v1/repairs/shape-changes`), and what the page shows of them. Every size, every step's radius and
 * every size the engine works out (the cut's depth, the repair across) is the API's answer; the page only draws the repair from them, and a
 * sized drawing is not a size (ADR-0001). */
import { StudioError } from "./studio-api";
import { shown, type RepairDescription } from "./repair";
import type { Judged, JudgedState } from "./cad-shape";
import { handle, sizeText, type Handle } from "./cad-drag";

/** One typed change to a repair's shape, as the API takes it (`RepairShapeChange`, ADR-0151). The API reads numbers as numbers: a value
 * typed in the tree is read as the number written, and its unit goes with it as written, for the engine to convert. */
export type RepairShapeChange =
  | { action: "set"; size: string; value: number; unit?: string }
  | { action: "scale"; size: string; factor: number }
  | { action: "add"; size: string; value: number; unit?: string }
  | { action: "add_steps" | "remove_steps" | "set_steps"; count: number; angles?: number[] }
  | { action: "regroup" | "regroup_steps"; count: number }
  | { action: "feature"; feature: "cover" | "strip"; on: boolean; angles?: number[]; sizes?: Record<string, number>; unit?: string };

export type RepairKind = "flush" | "external";
/** A size of the repair: its value as the file holds it, the words it goes by, its unit, and the feature it belongs to (the cover's
 * overlap is the cover plies'). */
/** A size of the repair as written; `values` when the steps' lengths are listed, one for each ledge from the widest step inward (ADR-0131
 * amendment 3), with `value` then null. */
export type RepairShapeSize = { key: string; label: string; names: string[]; unit: string; value: number | null; values: number[] | null; feature: string | null };
/** A count of the repair (its steps, the plies in each step): its value, or the value the engine takes when the file says none. */
export type RepairShapeCount = { key: string; label: string; names: string[]; value: number | null; chosen: { value: number; reason: string } | null; changedBy: string[] };
export type RepairShapeFeature = { id: "cover" | "strip"; title: string; on: boolean; needs: string[]; detail: string };
/** One step, from the widest (step 1): how far its cut or its patch reaches from the repair's middle, the patch's plies in it, and the
 * laminate's plies it cuts (none for a patch bonded on top). */
export type RepairShapeStep = { step: number; radius: number; patchPlies: number[]; cuts: number[] };
/** A size the engine works out from the others: the laminate's thickness, the cut's depth, the repair across. */
export type RepairWorked = { key: string; label: string; value: number | boolean | null; unit: string | null };
export type RepairPlies = { laminate: number[]; patch: number[] | null; patchChosen: number[] | null; cover: number[] | null };
export type RepairShapeMap = {
  template: "repair"; kind: RepairKind; kindTitle: string; units: { system: string; length: string };
  sizes: RepairShapeSize[]; counts: RepairShapeCount[]; features: RepairShapeFeature[]; plies: RepairPlies; worked: RepairWorked[];
  steps: RepairShapeStep[]; zones: { group: string; titles: string[] }[]; cannotState: string[]; notes: string[]; digest: string; judged: Judged | null;
};
export type RepairShapePreview = {
  ok: boolean; done: string[]; refused: { change: number; reason: string }[];
  /** the repair's description after the changes, which Apply makes the page's */
  repair: RepairDescription;
  shape: RepairShapeMap; judged: Judged; digest: string;
};

const isObject = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === "object" && !Array.isArray(v);
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const num = (v: unknown): number | null => (finite(v) ? v : null);
const numbers = (v: unknown): number[] | null => (Array.isArray(v) && v.every(finite) ? (v as number[]) : null);
const STATES: readonly JudgedState[] = ["fail", "incomplete", "warn", "pass", "unchecked"];

class Unreadable extends Error {}
const fail = (what: string): never => { throw new Unreadable(what); };

function readJudged(v: unknown): Judged {
  if (!isObject(v) || !STATES.includes(v.state as JudgedState)) return fail("judged");
  const problems = Array.isArray(v.problems) ? v.problems.filter(isObject).map((p) => ({
    item: String(p.item ?? ""), state: String(p.state ?? ""), rows: Array.isArray(p.rows) ? p.rows.map(String) : [], message: String(p.message ?? "") })) : [];
  const waiting = Array.isArray(v.waiting_on) ? v.waiting_on.filter(isObject).map((w) => ({ item: String(w.item ?? ""), message: String(w.message ?? "") })) : [];
  return { state: v.state as JudgedState, problems, waiting_on: waiting };
}

function readPlies(v: unknown): RepairPlies {
  const p = isObject(v) ? v : {};
  const laminate = isObject(p.laminate) ? numbers(p.laminate.layup) ?? [] : [];
  const patch = isObject(p.patch) ? p.patch : {};
  const chosen = isObject(patch.chosen) ? numbers(patch.chosen.layup) : null;
  return { laminate, patch: numbers(patch.layup), patchChosen: chosen, cover: isObject(p.cover) ? numbers(p.cover.layup) : null };
}

/** The repair's shape as the API answered it, checked before the page shows it; a `StudioError` in plain words when it cannot be read. */
export function readRepairShapeMap(payload: unknown, judged?: unknown): RepairShapeMap {
  try {
    if (!isObject(payload) || payload.template !== "repair" || !Array.isArray(payload.sizes) || typeof payload.digest !== "string") return fail("the shape");
    if (payload.kind !== "flush" && payload.kind !== "external") return fail("the kind");
    const units = isObject(payload.units) ? { system: String(payload.units.system ?? ""), length: String(payload.units.length ?? "") } : fail("the units");
    const given = judged ?? payload.judged;
    const zones = isObject(payload.zones) ? Object.entries(payload.zones).map(([group, titles]) => ({ group, titles: Array.isArray(titles) ? titles.map(String) : [] })) : [];
    return {
      template: "repair", kind: payload.kind, kindTitle: String(payload.kind_title ?? payload.kind), units,
      sizes: payload.sizes.filter(isObject).map((s) => (typeof s.key === "string" ? {
        key: s.key, label: String(s.label ?? s.key), names: Array.isArray(s.names) ? s.names.map(String) : [], unit: String(s.unit ?? units.length),
        value: num(s.value), values: numbers(s.values), feature: typeof s.feature === "string" ? s.feature : null } : fail("a size"))),
      counts: Array.isArray(payload.counts) ? payload.counts.filter(isObject).map((c) => ({
        key: String(c.key ?? ""), label: String(c.label ?? c.key ?? ""), names: Array.isArray(c.names) ? c.names.map(String) : [], value: num(c.value),
        chosen: isObject(c.chosen) && finite(c.chosen.value) ? { value: c.chosen.value, reason: String(c.chosen.reason ?? "") } : null,
        changedBy: Array.isArray(c.changed_by) ? c.changed_by.map(String) : [] })) : [],
      features: Array.isArray(payload.features) ? payload.features.filter(isObject).flatMap((f) => (f.id === "cover" || f.id === "strip"
        ? [{ id: f.id, title: String(f.title ?? f.id), on: f.on === true, needs: Array.isArray(f.needs) ? f.needs.map(String) : [], detail: String(f.detail ?? "") } as RepairShapeFeature] : [])) : [],
      plies: readPlies(payload.plies),
      worked: Array.isArray(payload.worked_out) ? payload.worked_out.filter(isObject).map((w) => ({
        key: String(w.key ?? ""), label: String(w.label ?? w.key ?? ""), value: finite(w.value) || typeof w.value === "boolean" ? w.value : null,
        unit: typeof w.unit === "string" ? w.unit : null })) : [],
      steps: Array.isArray(payload.steps) ? payload.steps.filter(isObject).flatMap((s) => (finite(s.step) && finite(s.radius)
        ? [{ step: s.step, radius: s.radius, patchPlies: numbers(s.patch_plies) ?? [], cuts: numbers(s.cuts_laminate_plies) ?? [] }] : [])) : [],
      zones, cannotState: Array.isArray(payload.cannot_state) ? payload.cannot_state.map(String) : [], notes: Array.isArray(payload.notes) ? payload.notes.map(String) : [],
      digest: payload.digest, judged: given === undefined || given === null ? null : readJudged(given),
    };
  } catch (error) {
    if (error instanceof Unreadable) {
      console.warn(`the repair's shape could not be read: ${error.message}`);
      throw new StudioError("The repair's shape could not be read. Try again.");
    }
    throw error;
  }
}

/** A preview of shape changes on the repair, checked before the page shows it. */
export function readRepairShapePreview(payload: unknown): RepairShapePreview {
  try {
    if (!isObject(payload) || typeof payload.ok !== "boolean" || typeof payload.digest !== "string" || !isObject(payload.repair)) return fail("the preview");
    const judged = readJudged(payload.judged);
    return {
      ok: payload.ok, done: Array.isArray(payload.done) ? payload.done.map(String) : [],
      refused: Array.isArray(payload.refused) ? payload.refused.filter(isObject).map((r) => ({ change: Number(r.change ?? 0), reason: String(r.reason ?? "") })) : [],
      repair: payload.repair as RepairDescription, shape: readRepairShapeMap(payload.shape, payload.judged), judged, digest: payload.digest,
    };
  } catch (error) {
    if (error instanceof Unreadable) {
      console.warn(`the repair's preview could not be read: ${error.message}`);
      throw new StudioError("The preview could not be read. Try again.");
    }
    throw error;
  }
}

// ------------------------------------------------------------------------------------------------ what the page shows of it

export const sizeOf = (shape: RepairShapeMap | null, key: string): RepairShapeSize | null => shape?.sizes.find((s) => s.key === key) ?? null;
export const countOf = (shape: RepairShapeMap | null, key: string): RepairShapeCount | null => shape?.counts.find((c) => c.key === key) ?? null;
export const workedOf = (shape: RepairShapeMap | null, key: string): RepairWorked | null => shape?.worked.find((w) => w.key === key) ?? null;
export const featureOf = (shape: RepairShapeMap | null, id: RepairShapeFeature["id"]): RepairShapeFeature | null => shape?.features.find((f) => f.id === id) ?? null;
/** A count's value: as the file states it, or as the engine takes it when the file says none ("1 unless said"). */
export const countValue = (count: RepairShapeCount | null): number | null => count?.value ?? count?.chosen?.value ?? null;
const sizeValue = (shape: RepairShapeMap | null, key: string): number | null => sizeOf(shape, key)?.value ?? null;

/** A length as the page prints it: to four significant figures, with no trailing zeros. */
export const lengthText = (value: number, unit: string): string => `${shown(value, 4)} ${unit}`;
/** A size's label without the unit the API puts in brackets. */
export const shortLabel = (label: string): string => label.replace(/\s*\(.*\)$/, "");
/** A ply angle as the page writes it ("−45°"). */
const angleText = (angle: number) => `${String(angle).replace("-", "−")}°`;
export const anglesText = (angles: readonly number[]): string => angles.map(angleText).join(", ");

/** The repair in a line: its kind, its steps round the cut or over the hole, how far across it reaches, and the panel it is in. */
export function repairWords(shape: RepairShapeMap): string {
  const unit = shape.units.length;
  const steps = countValue(countOf(shape, "steps")), length = sizeValue(shape, "step_length"), damage = sizeValue(shape, "damage");
  const panel = [sizeValue(shape, "panel_length"), sizeValue(shape, "panel_width")];
  const ledges = sizeOf(shape, "step_length")?.values ?? null;
  const stepped = steps !== null && length !== null ? `${steps} step${steps === 1 ? "" : "s"} of ${lengthText(length, unit)}`
    : steps !== null && ledges ? `${steps} steps of their own lengths (${ledges.map((v) => shown(v, 4)).join(", ")} ${unit}, widest first)` : "steps not set";
  const parts: string[] = [];
  if (shape.kind === "flush") {
    const cut = workedOf(shape, "plies_removed")?.value;
    // a flush strip's cut runs straight across the panel, its steps each side of it along the load (ADR-0131 amendment 4)
    const strip = featureOf(shape, "strip")?.on === true;
    const damageText = damage !== null ? lengthText(damage, unit) : "–";
    parts.push(`Flush: ${stepped} ${strip ? `each side of a ${damageText} cut straight across the panel` : `round a ${damageText} cut`}`
      + `${typeof cut === "number" ? `, ${cut} pl${cut === 1 ? "y" : "ies"} deep` : ""}`);
    const across = workedOf(shape, "repair_diameter")?.value;
    if (typeof across === "number") parts.push(`${lengthText(across, unit)} ${strip ? "along the load" : "across"}${featureOf(shape, "cover")?.on ? " with the cover plies" : ""}`);
  } else {
    parts.push(`On top: ${stepped} over a ${damage !== null ? lengthText(damage, unit) : "–"} hole`);
    const across = workedOf(shape, "patch_diameter")?.value;
    if (typeof across === "number") parts.push(featureOf(shape, "strip")?.on ? `a strip ${lengthText(across, unit)} along the load, across the panel` : `the patch ${lengthText(across, unit)} across`);
  }
  if (panel[0] !== null && panel[1] !== null) parts.push(`in a ${shown(panel[0], 4)} × ${lengthText(panel[1], unit)} panel`);
  return `${parts.join("; ")}.`;
}

/** What the engine works out of the repair before and after a change, a row each, only the rows that move: the cut's depth, the plies cut,
 * the widest cut and the repair across, in the engine's numbers. */
export function workedRows(before: RepairShapeMap | null, after: RepairShapeMap | null): { key: string; label: string; before: string; after: string }[] {
  const keys = [...new Set([...(before?.worked ?? []), ...(after?.worked ?? [])].map((w) => w.key))].filter((k) => k !== "thickness");
  const text = (w: RepairWorked | null) => (w === null || w.value === null ? "–" : typeof w.value === "boolean" ? (w.value ? "yes" : "no") : shown(w.value, 4));
  return keys.map((key) => {
    const b = workedOf(before, key), a = workedOf(after, key);
    const unit = (a ?? b)?.unit;
    return { key, label: `${shortLabel((a ?? b)?.label ?? key)}${unit ? ` (${unit})` : ""}`, before: text(b), after: text(a) };
  }).filter((r) => r.before !== r.after);
}

/** One line for what the engine says about the shape, answer first. */
export function repairJudgedWords(judged: Judged | null): string {
  if (!judged) return "Checking the repair…";
  const first = judged.problems[0];
  switch (judged.state) {
    case "pass": return "The repair can be made from these sizes.";
    case "fail": return `The repair cannot be made yet: ${(first?.message || first?.item || "a size is missing").replace(/\.$/, "")}.`;
    case "incomplete": {
      const waiting = judged.waiting_on.map((w) => w.message.replace(/\.$/, ""));
      return waiting.length ? `The shape is fine. FEA still needs this before its check: ${waiting.join("; ")}.` : "The shape is fine.";
    }
    default: return "The repair could not be checked just now. Try again in a minute.";
  }
}

/** Why the repair is not sent to FEA now: a change shown and not applied would be left behind; a repair the engine refuses cannot be
 * worked. Null when it can go. Its first sentence is the heading the assistant gives. */
export function repairSendHeld(shape: RepairShapeMap | null, pending: number): string | null {
  if (pending > 0) return "Apply the change shown first. FEA gets the repair as applied: say “apply”, or “no” to put the change away.";
  if (shape?.judged?.state !== "fail") return null;
  const first = shape.judged.problems[0];
  const why = (first?.message || first?.item || "a size is missing").replace(/\.$/, "");
  return `The repair can't go to FEA yet. ${why[0].toUpperCase()}${why.slice(1)}.`;
}

/** Whether a preview may be applied: every change made, and the repair not refused. */
export const repairApplicable = (preview: RepairShapePreview | null): boolean =>
  !!preview && preview.ok && preview.judged.state !== "fail" && preview.judged.state !== "unchecked";

const LENGTH_UNITS: Record<string, string> = { mm: "mm", cm: "cm", m: "m", in: "in", ft: "ft", '"': "in" };

/** A size typed in the tree as one typed change: the number as written and its unit if one was ("400", "400 mm", "2 in"); the reason
 * for text that is not. The engine converts the unit and works out what follows (ADR-0001). */
export function typedChange(size: RepairShapeSize, typed: string): { change: RepairShapeChange } | { reason: string } {
  const t = typed.trim();
  if (!t) return { reason: "Type a value." };
  const m = /^((?:\d+(?:\.\d+)?|\.\d+))\s*(mm|cm|m|in|ft|")?$/i.exec(t);
  if (!m) return { reason: "Type a number, with its unit if it is not the repair's." };
  const value = Number(m[1]);
  if (!(value > 0)) return { reason: "Type a value above 0." };
  return { change: m[2] ? { action: "set", size: size.key, value, unit: LENGTH_UNITS[m[2].toLowerCase()] } : { action: "set", size: size.key, value } };
}

/** A count typed in the tree: the steps set to a number (`set_steps`), or the plies in each step regrouped (`regroup`). */
export function typedCount(count: RepairShapeCount, typed: string): { change: RepairShapeChange } | { reason: string } {
  const t = typed.trim();
  if (!/^\d+$/.test(t) || Number(t) < 1) return { reason: "A whole number, 1 or more." };
  const n = Number(t);
  return { change: count.key === "plies_per_step" ? { action: "regroup", count: n } : { action: "set_steps", count: n } };
}

/** Ply angles typed as a list ("45", "45, -45"): numbers from −90 to 90, lowest first; null when they do not read. */
export function typedAngles(typed: string): number[] | null {
  const parts = typed.split(/[,\s/]+/).map((p) => p.replace(/°$/, "").replace("−", "-")).filter(Boolean);
  if (!parts.length || parts.some((p) => !/^[+-]?\d+(?:\.\d+)?$/.test(p))) return null;
  const angles = parts.map(Number);
  return angles.every((a) => a >= -90 && a <= 90) ? angles : null;
}

// ------------------------------------------------------------------------------------------------------- the drawing

/** What the repair is drawn from: its kind, its panel, its laminate's thickness and plies, each step's radius and the plies it holds, the
 * hole, the cover plies' reach, and whether the patch is a strip. Read from the shape the API gave; the heights of the plies in the
 * drawing are the thickness shared out among them, a drawing only (ADR-0001). */
export type RepairSketch = {
  kind: RepairKind; length: number; width: number; thickness: number; plies: number; unit: string;
  /** from the widest step (step 1) inward; for a flush repair, the laminate's plies each cuts (counted from the bottom face, from 1) */
  steps: { radius: number; plies: number; cuts: number[] }[];
  hole: number; patchThickness: number | null; cover: { radius: number; plies: number } | null; strip: boolean;
};

export function repairSketch(shape: RepairShapeMap | null): RepairSketch | null {
  if (!shape) return null;
  const length = sizeValue(shape, "panel_length"), width = sizeValue(shape, "panel_width"), damage = sizeValue(shape, "damage");
  const thickness = workedOf(shape, "thickness")?.value;
  if (length === null || width === null || damage === null || typeof thickness !== "number" || !shape.plies.laminate.length || !shape.steps.length) return null;
  const across = workedOf(shape, "repair_diameter")?.value;
  const cover = featureOf(shape, "cover")?.on && typeof across === "number" ? { radius: across / 2, plies: shape.plies.cover?.length ?? 1 } : null;
  const patchThickness = workedOf(shape, "patch_thickness")?.value;
  return {
    kind: shape.kind, length, width, thickness, plies: shape.plies.laminate.length, unit: shape.units.length,
    steps: shape.steps.map((s) => ({ radius: s.radius, plies: Math.max(1, s.patchPlies.length), cuts: s.cuts })),
    hole: damage / 2, patchThickness: typeof patchThickness === "number" ? patchThickness : null, cover, strip: featureOf(shape, "strip")?.on === true,
  };
}

/** How many times over the thickness is drawn, so a laminate a millimetre or two thick shows beside a panel hundreds long: a round factor
 * that makes it about a twentieth of the panel's width. Said in the drawing's key. */
export function thicknessScale(sketch: RepairSketch): number {
  const wanted = (0.05 * Math.min(sketch.length, sketch.width)) / Math.max(sketch.thickness, 1e-9);
  const steps = [1, 2, 5, 10, 20, 50, 100, 200];
  return steps.filter((s) => s <= Math.max(1, wanted)).pop() ?? 1;
}

// ------------------------------------------------------------------------------------------------------- the drag handles

/** The steps a dragged size of the repair snaps to, by its length unit: the panel's sizes to a millimetre, the rest to half of one (a
 * hundredth of an inch, five hundredths for the panel). */
const REPAIR_STEPS: Record<string, { panel: number; fine: number }> = {
  mm: { panel: 1, fine: 0.5 }, cm: { panel: 0.1, fine: 0.05 }, m: { panel: 0.001, fine: 0.0005 }, in: { panel: 0.05, fine: 0.01 }, ft: { panel: 0.005, fine: 0.001 },
};
const REPAIR_GROWTH = 4;

/** The repair's drag handles (ADR-0155 amendment 1), on the repair as drawn (x along the load, y across, the panel's middle at 0, on the
 * laminate's top face at height `z`): the panel's length at its end and its width at its side, each moving twice its edge; the damage at
 * the edge of the cut or the hole, a diameter; the step length at the widest step's edge, which moves the steps between it and the
 * innermost one, so a share of it; and the overlap at the cover plies' edge (flush) or the innermost step's (on top). The panel is held
 * wider than the repair; a strip's width is the panel's. */
export function repairHandles(shape: RepairShapeMap, sketch: RepairSketch, z: number): Handle[] {
  const unit = sketch.unit, { panel, fine } = REPAIR_STEPS[unit] ?? REPAIR_STEPS.mm;
  const L = sketch.length, W = sketch.width, n = sketch.steps.length;
  const outer = sketch.steps[0]?.radius ?? sketch.hole, inner = sketch.steps[n - 1]?.radius ?? sketch.hole;
  const reach = Math.max(outer, sketch.cover?.radius ?? 0);
  const name = (key: string, fallback: string) => { const s = sizeOf(shape, key); return s ? shortLabel(s.label) : fallback; };
  const list: Handle[] = [
    handle({ key: "panel_length", label: name("panel_length", "Panel length"), unit, at: [L / 2, 0], z, axis: 0, rate: 2, value: L, step: panel, min: 2 * reach + panel, max: REPAIR_GROWTH * L }),
    handle({ key: "panel_width", label: name("panel_width", "Panel width"), unit, at: [0, W / 2], z, axis: 1, rate: 2, value: W, step: panel,
      min: sketch.strip ? panel : 2 * reach + panel, max: REPAIR_GROWTH * W }),
    handle({ key: "damage", label: name("damage", "Damage"), unit, at: [sketch.hole, 0], z, axis: 0, rate: 2, value: 2 * sketch.hole, step: fine, min: fine, max: Math.min(L, W) - fine }),
  ];
  const length = sizeValue(shape, "step_length");
  if (n >= 2 && length !== null && length > 0) {
    list.push(handle({ key: "step_length", label: name("step_length", "Step length"), unit, at: [-outer, 0], z, axis: 0, rate: -1 / (n - 1), value: length, step: fine, min: fine, max: REPAIR_GROWTH * length }));
  }
  const overlap = sketch.kind === "flush" ? (sketch.cover ? "cover_overlap" : null) : "patch_overlap";
  const by = overlap ? sizeValue(shape, overlap) : null;
  if (overlap && by !== null && by > 0) {
    const edge = sketch.kind === "flush" ? sketch.cover!.radius : inner;
    // on top, the innermost step's edge is a dot of its own away from the hole's: across the panel, or along a strip's band
    const at: [number, number] = sketch.kind === "flush" ? [edge, 0] : sketch.strip ? [edge, -W / 4] : [0, -edge];
    const axis = sketch.kind === "external" && !sketch.strip ? 1 : 0;
    list.push(handle({ key: overlap, label: name(overlap, "Overlap"), unit, at, z, axis, rate: axis === 1 ? -1 : 1, value: by, step: fine, min: fine, max: REPAIR_GROWTH * by }));
  }
  return list;
}

/** The typed change a handle let go at `value` stands for: the size set, in the repair's own unit, as if typed. */
/** The step length's slider: from one fine step up to where the repair, its steps this long, still stands on the panel, and no more than three
 * times the length it has. Null where the repair has one step or states none. The engine's check says which of them may be built. */
export function stepSpan(shape: RepairShapeMap | null, sketch: RepairSketch | null): { value: number; min: number; max: number; step: number; unit: string } | null {
  const value = shape ? sizeValue(shape, "step_length") : null, n = sketch?.steps.length ?? 0;
  if (!sketch || value === null || !(value > 0) || n < 2) return null;
  const { fine } = REPAIR_STEPS[sketch.unit] ?? REPAIR_STEPS.mm, reach = Math.max(sketch.steps[0].radius, sketch.cover?.radius ?? 0);
  const room = value + (Math.min(sketch.length, sketch.width) / 2 - reach) / (n - 1), max = Math.floor(Math.min(room, 3 * value) / fine + 1e-9) * fine;
  return { value, min: fine, max: Math.max(max, value), step: fine, unit: sketch.unit };
}
export const stepChange = (value: number, step: number): RepairShapeChange => ({ action: "set", size: "step_length", value: Number(sizeText(value, step)) });
/** Changes shown with a size set once more: where the last of them set the same size, the new one is in its place. */
export const setAgain = (before: RepairShapeChange[], next: RepairShapeChange): RepairShapeChange[] => {
  const last = before[before.length - 1];
  return [...(last?.action === "set" && next.action === "set" && last.size === next.size ? before.slice(0, -1) : before), next];
};

export const repairDragChange = (h: Handle, value: number): RepairShapeChange => ({ action: "set", size: h.key, value: Number(sizeText(value, h.step)) });
