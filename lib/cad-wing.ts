/** The wing on the CAD page (ADR-0156, slice 5 of the CAD plan): its shape as the API reads it (`/v1/wings/shape-map`, ADR-0150), the
 * typed shape changes it previews (`/v1/wings/shape-changes`), and what the page shows of them. Every size, every rib's place and every
 * margin is the API's answer; the page only draws the wing from the sizes, and a sized drawing is not a size (ADR-0001). */
import { StudioError } from "./studio-api";
import { marginText, shown, type WingDescription } from "./wing";
import type { Judged, JudgedState } from "./cad-shape";
import { handle, sizeText, type Handle } from "./cad-drag";

/** One typed change to a wing's shape, as the API takes it (`WingShapeChange`, ADR-0150). Numbers travel as the engineer wrote them. */
export type WingShapeChange =
  | { action: "set"; size: string; value: string; unit?: string }
  | { action: "scale"; size: string; factor: string }
  | { action: "add"; size: string; value: string; unit?: string }
  | { action: "feature"; feature: "ribs"; on: boolean; sizes?: Record<string, string>; unit?: string }
  | { action: "add_rib"; at: string; unit?: string }
  | { action: "remove_rib"; rib: number }
  | { action: "move_rib"; rib: number; at?: string; by?: string; unit?: string };

/** A size of the wing: its value as the file holds it (a number, or the airfoil's name), the words it goes by, its unit and its rule. A
 * derived size (the span, twice the half span) says so; a spar's place says how far it is from the leading edge. */
export type WingSize = {
  key: string; label: string; names: string[]; unit: string; rule: string | null;
  value: number | string | null; derived: string | null; fromLeadingEdge: number | null;
};
export type WingRib = { rib: number; fraction: number; at: number | null; where: "root" | "tip" | null };
export type WingRibs = { by: "spacing" | "list"; layup: boolean; spacing: number | null; ribs: WingRib[]; unit: string };
export type WingZone = { part: string; title: string; start: number | null; end: number | null; from: number | null; to: number | null };
export type WingFeature = { id: "ribs" | "spar_caps"; title: string; on: boolean; needs: string[]; fixed: string | null };
/** The hand calculation in a few numbers, before or after a change (`summary`, ADR-0150). */
export type WingSummary = {
  passes: boolean;
  governing: { case: number; label: string; altitude: number; check: string; margin: number | null } | null;
  mass: number | null; tipDeflection: number | null; frequency: number | null; units: { mass: string; deflection: string };
};
export type WingShapeMap = {
  template: "wing"; title: string | null; units: { system: string; length: string };
  sizes: WingSize[]; ribs: WingRibs | null; features: WingFeature[]; zones: WingZone[]; notes: string[]; digest: string;
  summary: WingSummary | null; judged: Judged | null;
};
export type WingShapePreview = {
  ok: boolean; done: string[]; notes: string[]; refused: { change: number; reason: string }[];
  /** the wing file after the changes, which Apply keeps */
  wing: WingDescription;
  shape: WingShapeMap; judged: Judged; before: WingSummary | null; after: WingSummary | null; digest: string;
};

/** Why the version Apply makes was made, in the history's words, when the changes came from the page's own controls. */
export const WING_CAD_WHY = "Shape changed in CAD";

const isObject = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === "object" && !Array.isArray(v);
const text = (v: unknown): string | null => (typeof v === "string" ? v : null);
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const num = (v: unknown): number | null => (finite(v) ? v : null);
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

function readSize(v: unknown): WingSize {
  if (!isObject(v) || typeof v.key !== "string" || typeof v.label !== "string") return fail("a size");
  const value = finite(v.value) || typeof v.value === "string" ? v.value : null;
  return { key: v.key, label: v.label, names: Array.isArray(v.names) ? v.names.map(String) : [], unit: String(v.unit ?? ""), rule: text(v.rule),
    value, derived: text(v.derived), fromLeadingEdge: num(v.from_leading_edge) };
}

function readRibs(v: unknown): WingRibs | null {
  if (!isObject(v) || !Array.isArray(v.ribs)) return null;
  const ribs = v.ribs.filter(isObject).flatMap((r) => (finite(r.rib) && finite(r.fraction)
    ? [{ rib: r.rib, fraction: r.fraction, at: num(r.at), where: (r.where === "root" || r.where === "tip" ? r.where : null) as WingRib["where"] }] : []));
  return { by: v.by === "spacing" ? "spacing" : "list", layup: v.layup === true, spacing: num(v.spacing), ribs, unit: String(v.unit ?? "") };
}

/** The hand calculation's summary as the API gives it, or null. */
export function readSummary(v: unknown): WingSummary | null {
  if (!isObject(v)) return null;
  const g = isObject(v.governing) ? v.governing : null;
  const units = isObject(v.units) ? v.units : {};
  return {
    passes: v.passes === true,
    governing: g && finite(g.case) ? { case: g.case, label: String(g.label ?? ""), altitude: num(g.altitude) ?? 0, check: String(g.check ?? ""), margin: num(g.margin_ultimate) } : null,
    mass: num(v.mass), tipDeflection: num(v.tip_deflection), frequency: num(v.first_bending_frequency),
    units: { mass: String(units.mass ?? "kg"), deflection: String(units.deflection ?? "mm") },
  };
}

/** The wing's shape as the API answered it, checked before the page shows it; a `StudioError` in plain words when it cannot be read. */
export function readWingShapeMap(payload: unknown, judged?: unknown): WingShapeMap {
  try {
    if (!isObject(payload) || payload.template !== "wing" || !Array.isArray(payload.sizes) || typeof payload.digest !== "string") return fail("the shape");
    const units = isObject(payload.units) ? { system: String(payload.units.system ?? ""), length: String(payload.units.length ?? "") } : fail("the units");
    const given = judged ?? payload.judged;
    return {
      template: "wing", title: text(payload.title), units, sizes: payload.sizes.map(readSize), ribs: readRibs(payload.ribs),
      features: Array.isArray(payload.features) ? payload.features.filter(isObject).flatMap((f) => (f.id === "ribs" || f.id === "spar_caps"
        ? [{ id: f.id, title: String(f.title ?? f.id), on: f.on === true, needs: Array.isArray(f.needs) ? f.needs.map(String) : [], fixed: text(f.fixed) } as WingFeature] : [])) : [],
      zones: Array.isArray(payload.zones) ? payload.zones.filter(isObject).map((z) => ({ part: String(z.part ?? ""), title: String(z.title ?? z.part ?? ""),
        start: num(z.start), end: num(z.end), from: num(z.from), to: num(z.to) })) : [],
      notes: Array.isArray(payload.notes) ? payload.notes.map(String) : [], digest: payload.digest,
      summary: readSummary(payload.summary), judged: given === undefined || given === null ? null : readJudged(given),
    };
  } catch (error) {
    if (error instanceof Unreadable) {
      console.warn(`the wing's shape could not be read: ${error.message}`);
      throw new StudioError("The wing's shape could not be read. Try again.");
    }
    throw error;
  }
}

/** A preview of shape changes on the wing, checked before the page shows it. */
export function readWingShapePreview(payload: unknown): WingShapePreview {
  try {
    if (!isObject(payload) || typeof payload.ok !== "boolean" || typeof payload.digest !== "string" || !isObject(payload.wing)) return fail("the preview");
    const judged = readJudged(payload.judged);
    return {
      ok: payload.ok, done: Array.isArray(payload.done) ? payload.done.map(String) : [], notes: Array.isArray(payload.notes) ? payload.notes.map(String) : [],
      refused: Array.isArray(payload.refused) ? payload.refused.filter(isObject).map((r) => ({ change: Number(r.change ?? 0), reason: String(r.reason ?? "") })) : [],
      wing: payload.wing as WingDescription, shape: readWingShapeMap(payload.shape, payload.judged), judged,
      before: readSummary(payload.before), after: readSummary(payload.after), digest: payload.digest,
    };
  } catch (error) {
    if (error instanceof Unreadable) {
      console.warn(`the wing's preview could not be read: ${error.message}`);
      throw new StudioError("The preview could not be read. Try again.");
    }
    throw error;
  }
}

// ------------------------------------------------------------------------------------------------ what the page shows of it

export const sizeOf = (shape: WingShapeMap | null, key: string): WingSize | null => shape?.sizes.find((s) => s.key === key) ?? null;
const numberOf = (shape: WingShapeMap | null, key: string): number | null => { const v = sizeOf(shape, key)?.value; return finite(v) ? v : null; };

/** A length as the page prints it: to four significant figures, with no trailing zeros. */
export const lengthText = (value: number, unit: string): string => `${shown(value, 4)} ${unit}`;
/** A share of the chord or of the half span as a percentage ("25 %"). */
export const percentText = (share: number): string => `${shown(share * 100, 4)} %`;

/** The wing in a line ("2 m half span, 0.45 m chord, NACA 2412, spars at 25 % and 65 % of the chord, 5 ribs"). */
export function wingWords(shape: WingShapeMap): string {
  const unit = shape.units.length;
  const parts: string[] = [];
  const half = numberOf(shape, "half_span"), chord = numberOf(shape, "chord");
  if (half !== null) parts.push(`${lengthText(half, unit)} half span`);
  if (chord !== null) parts.push(`${lengthText(chord, unit)} chord`);
  const airfoil = sizeOf(shape, "airfoil")?.value;
  if (typeof airfoil === "string") parts.push(airfoil.toUpperCase().replace("-", " "));
  const front = numberOf(shape, "front_spar"), rear = numberOf(shape, "rear_spar");
  if (front !== null && rear !== null) parts.push(`spars at ${percentText(front)} and ${percentText(rear)} of the chord`);
  const ribs = shape.ribs?.ribs.length ?? 0;
  parts.push(ribs ? `${ribs} rib${ribs === 1 ? "" : "s"}` : "no ribs");
  return `${parts.join(", ")}.`;
}

/** The hand calculation in a line: its lowest margin and where, then the mass and the tip's deflection. */
export function summaryWords(summary: WingSummary | null): string | null {
  if (!summary) return null;
  const parts: string[] = [];
  const g = summary.governing;
  if (g && g.margin !== null) parts.push(`Lowest margin ${marginText(g.margin)}: ${g.check}, case ${g.case} (${g.label})`);
  if (summary.mass !== null) parts.push(`mass ${shown(summary.mass, 3)} ${summary.units.mass}`);
  if (summary.tipDeflection !== null) parts.push(`tip deflection ${shown(summary.tipDeflection, 4)} ${summary.units.deflection}`);
  return parts.length ? `${parts.join("; ")}.` : null;
}

/** The hand calculation before and after a change, a row each: what moved and by how much, in the engine's numbers. */
export function summaryRows(before: WingSummary | null, after: WingSummary | null): { label: string; before: string; after: string }[] {
  if (!before && !after) return [];
  const rows = [
    { label: "Lowest margin", before: marginText(before?.governing?.margin), after: marginText(after?.governing?.margin) },
    { label: `Mass (${(after ?? before)?.units.mass ?? "kg"})`, before: shown(before?.mass, 4), after: shown(after?.mass, 4) },
    { label: `Tip deflection (${(after ?? before)?.units.deflection ?? "mm"})`, before: shown(before?.tipDeflection, 4), after: shown(after?.tipDeflection, 4) },
    { label: "First bending frequency (Hz)", before: shown(before?.frequency, 4), after: shown(after?.frequency, 4) },
  ];
  return rows.filter((r) => r.before !== "–" || r.after !== "–");
}

/** One line for what the engine says about the shape, answer first. */
export function wingJudgedWords(judged: Judged | null): string {
  if (!judged) return "Checking the wing…";
  const first = judged.problems.find((p) => p.state !== "warn") ?? judged.problems[0];
  switch (judged.state) {
    case "pass": return "The wing can be made from these sizes, and the hand calculation passes.";
    case "warn": return `The wing can be made, with a warning: ${(first?.message || first?.item || "see the sizes").replace(/\.$/, "")}.`;
    case "fail": return `The wing cannot be made yet: ${(first?.message || first?.item || "a size is missing").replace(/\.$/, "")}.`;
    case "incomplete": {
      const waiting = judged.waiting_on.map((w) => w.message.replace(/\.$/, ""));
      return waiting.length ? `The shape is fine. FEA still needs this before its check: ${waiting.join("; ")}.` : "The shape is fine.";
    }
    default: return "The wing could not be checked just now. Try again in a minute.";
  }
}

/** Why the wing is not sent to FEA now: a change shown and not applied would be left behind; a wing the engine refuses cannot be worked.
 * Null when it can go. Its first sentence is the heading the assistant gives. */
export function wingSendHeld(shape: WingShapeMap | null, pending: number): string | null {
  if (pending > 0) return "Apply the change shown first. FEA gets the wing as applied: say “apply”, or “no” to put the change away.";
  if (shape?.judged?.state !== "fail") return null;
  const first = shape.judged.problems.find((p) => p.state !== "warn") ?? shape.judged.problems[0];
  const why = (first?.message || first?.item || "a size is missing").replace(/\.$/, "");
  return `The wing can't go to FEA yet. ${why[0].toUpperCase()}${why.slice(1)}.`;
}

/** Whether a preview may be applied: every change made, and the wing not refused. A hand calculation below zero is a warning: the change
 * is the engineer's to make. */
export const wingApplicable = (preview: WingShapePreview | null): boolean =>
  !!preview && preview.ok && preview.judged.state !== "fail" && preview.judged.state !== "unchecked";

/** A size typed in the tree as one typed change: the number and the unit as written ("22 %", "500 mm", "0.25"), or an airfoil's NACA
 * name; null with the reason for text that is neither. The value is sent as typed: the API works out the size (ADR-0001). */
export function typedChange(size: WingSize, typed: string): { change: WingShapeChange } | { reason: string } {
  const t = typed.trim();
  if (!t) return { reason: "Type a value." };
  if (size.key === "airfoil") {
    const digits = /^(?:naca)?[\s-]*(\d{4})$/i.exec(t);
    return digits ? { change: { action: "set", size: "airfoil", value: `naca-${digits[1]}` } } : { reason: "Give a NACA four-digit airfoil, such as 2412." };
  }
  const m = /^([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(%|mm|cm|m|in|ft)?$/i.exec(t.replace(/\s*percent$/i, "%"));
  if (!m) return { reason: "Type a number." };
  return { change: m[2] ? { action: "set", size: size.key, value: m[1], unit: m[2].toLowerCase() } : { action: "set", size: size.key, value: m[1] } };
}

/** A rib's place typed in the tree ("1.2", "1200 mm", "60 %") as `at` and its unit, or null. */
export function typedAt(typed: string): { at: string; unit?: string } | null {
  const m = /^\s*((?:\d+(?:\.\d+)?|\.\d+))\s*(%|mm|cm|m|in|ft)?\s*$/i.exec(typed);
  if (!m) return null;
  return m[2] ? { at: m[1], unit: m[2].toLowerCase() } : { at: m[1] };
}

// ------------------------------------------------------------------------------------------------------- the drawing

/** What the wing is drawn from: its half span and chord in the file's length unit, its airfoil, its spars as shares of the chord, its ribs
 * as shares of the half span and its spar caps' widths. Read from the shape the API gave; nothing here is worked out from another size. */
export type WingSketch = {
  halfSpan: number; chord: number; airfoil: string; spars: [number, number]; ribs: number[]; caps: { front: number; rear: number } | null; unit: string;
};

export function wingSketch(shape: WingShapeMap | null): WingSketch | null {
  if (!shape) return null;
  const half = numberOf(shape, "half_span"), chord = numberOf(shape, "chord"), front = numberOf(shape, "front_spar"), rear = numberOf(shape, "rear_spar");
  const airfoil = sizeOf(shape, "airfoil")?.value;
  if (half === null || chord === null || front === null || rear === null || half <= 0 || chord <= 0) return null;
  const fc = numberOf(shape, "front_cap_width"), rc = numberOf(shape, "rear_cap_width");
  return {
    halfSpan: half, chord, airfoil: typeof airfoil === "string" ? airfoil : "naca-0012", spars: [front, rear],
    ribs: (shape.ribs?.ribs ?? []).map((r) => r.fraction), caps: fc !== null && rc !== null ? { front: fc, rear: rc } : null, unit: shape.units.length,
  };
}

/** A NACA four-digit airfoil's outline for drawing, on a unit chord: its upper and lower surfaces from the leading edge to the trailing
 * edge, by the series' published formula (closed trailing edge). A drawing only: every number of the wing's calculation is the engine's. */
export function nacaOutline(name: string, n = 40): { upper: [number, number][]; lower: [number, number][] } {
  const digits = /(\d)(\d)(\d\d)\s*$/.exec(name) ?? ["", "0", "0", "12"];
  const m = Number(digits[1]) / 100, p = Number(digits[2]) / 10, t = Number(digits[3]) / 100;
  const upper: [number, number][] = [], lower: [number, number][] = [];
  for (let i = 0; i <= n; i++) {
    const x = (1 - Math.cos((Math.PI * i) / n)) / 2;
    const yt = 5 * t * (0.2969 * Math.sqrt(x) - 0.126 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1036 * x ** 4);
    let yc = 0, slope = 0;
    if (m > 0 && p > 0) {
      if (x < p) { yc = (m / p ** 2) * (2 * p * x - x ** 2); slope = ((2 * m) / p ** 2) * (p - x); }
      else { yc = (m / (1 - p) ** 2) * (1 - 2 * p + 2 * p * x - x ** 2); slope = ((2 * m) / (1 - p) ** 2) * (p - x); }
    }
    const th = Math.atan(slope);
    upper.push([x - yt * Math.sin(th), yc + yt * Math.cos(th)]);
    lower.push([x + yt * Math.sin(th), yc - yt * Math.cos(th)]);
  }
  return { upper, lower };
}

/** The height of a surface of the outline at a share of the chord, read off the drawn points. */
export function surfaceAt(surface: [number, number][], x: number): number {
  for (let i = 1; i < surface.length; i++) {
    const [x0, z0] = surface[i - 1], [x1, z1] = surface[i];
    if ((x >= x0 && x <= x1) || (x <= x0 && x >= x1)) return x1 === x0 ? z0 : z0 + ((x - x0) / (x1 - x0)) * (z1 - z0);
  }
  return 0;
}

// ------------------------------------------------------------------------------------------------------- the drag handles

/** The step a dragged length of the wing snaps to, by its length unit: a centimetre (ten millimetres, half an inch, five hundredths of a
 * foot). A spar snaps to a whole % of the chord. */
const WING_STEPS: Record<string, number> = { m: 0.01, cm: 1, mm: 10, in: 0.5, ft: 0.05 };
export const wingStep = (unit: string): number => WING_STEPS[unit] ?? 0.01;
/** How far a dragged size may grow in one drag, as a multiple of the size it started from: the view is held still while a dot moves. */
const WING_GROWTH = 4;
const even = (value: number): number => Number(value.toFixed(9)); // 0.65 × 100 is 65.00000000000001
const label = (shape: WingShapeMap, key: string, fallback: string): string => sizeOf(shape, key)?.label.replace(/\s*\(.*\)$/, "") ?? fallback;

/** The wing's drag handles (ADR-0155 amendment 1), on the wing as drawn (x along the chord from the leading edge, y along the half span
 * from the root, on the chord's plane): the half span at the middle of the tip, the chord at the root's trailing edge, each spar where it
 * meets the root, in % of the chord, and each inner rib at the middle of its chord. A spar is held between the leading edge and the other
 * spar, a rib between its neighbours: a dot never passes another. The root's and the tip's ribs have none; the half span moves the tip. */
export function wingHandles(shape: WingShapeMap, sketch: WingSketch): Handle[] {
  const unit = sketch.unit, step = wingStep(unit), c = sketch.chord, b = sketch.halfSpan;
  const [front, rear] = sketch.spars.map((share) => even(share * 100));
  const list: Handle[] = [
    handle({ key: "half_span", label: label(shape, "half_span", "Half span"), unit, at: [c / 2, b], axis: 1, rate: 1, value: b, step, min: step, max: WING_GROWTH * b }),
    handle({ key: "chord", label: label(shape, "chord", "Chord"), unit, at: [c, 0], axis: 0, rate: 1, value: c, step, min: step, max: WING_GROWTH * c }),
    handle({ key: "front_spar", label: label(shape, "front_spar", "Front spar"), unit: "%", at: [(front / 100) * c, 0], axis: 0, rate: 100 / c, value: front, step: 1, min: 1, max: rear - 1 }),
    handle({ key: "rear_spar", label: label(shape, "rear_spar", "Rear spar"), unit: "%", at: [(rear / 100) * c, 0], axis: 0, rate: 100 / c, value: rear, step: 1, min: front + 1, max: 99 }),
  ];
  const ribs = shape.ribs?.ribs ?? [];
  ribs.forEach((r, i) => {
    if (r.where !== null || r.fraction <= 0 || r.fraction >= 1) return;
    const at = even(r.fraction * b);
    const before = (ribs[i - 1]?.fraction ?? 0) * b, after = (ribs[i + 1]?.fraction ?? 1) * b;
    list.push(handle({ key: `rib-${r.rib}`, label: `Rib ${r.rib}`, unit, at: [c / 2, at], axis: 1, rate: 1, value: at, step, min: before + step, max: after - step }));
  });
  return list;
}

/** The typed change a handle let go at `value` stands for: a size set in the wing's unit, a spar set in % of the chord, a rib moved to a
 * place from the root. As if typed: the API converts and checks it. */
export function wingDragChange(h: Handle, value: number): WingShapeChange {
  const text = sizeText(value, h.step);
  const rib = /^rib-(\d+)$/.exec(h.key);
  if (rib) return { action: "move_rib", rib: Number(rib[1]), at: text, unit: h.unit };
  return { action: "set", size: h.key, value: text, unit: h.unit };
}
