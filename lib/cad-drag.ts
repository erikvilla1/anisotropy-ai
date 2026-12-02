/** The coupon's drag handles on the CAD page (ADR-0155): a dot at the end of the coupon for its length, on its side for its width, on a
 * tab line for its tab length and on the hole's edge for the hole. Dragging one redraws the part in the browser from the size dragged to;
 * nothing is sent until the dot is let go, when the size goes to the API as one typed change (`set`), shown over the part as a size typed
 * under Sizes is (ADR-0149). The size dragged to is the engineer's own, as if typed, held to a step of the part's unit; the page works out
 * no size of the part from another (ADR-0001). */
import type { StudioForm } from "./studio-form";
import type { Sketch } from "./studio-sketch";

export const DRAG_KEYS = ["length", "width", "tab_length", "hole_diameter"] as const;
export type DragKey = (typeof DRAG_KEYS)[number];

/** One handle: the size it changes, where it sits on the part's face (x across, y along, in the part's unit, from the corner the part is
 * drawn from) and at what height (`z`, when not the face's), the axis it moves along, how far the size moves for a step of the dot (a
 * diameter moves twice its edge, an outer step's edge a share of the step length; negative when the dot moves out along the axis's minus
 * side), the size now, the sizes it is held between while it is dragged, and the step it snaps to. The coupon's keys are `DragKey`s; the
 * wing's and the repair's are their own (ADR-0155 amendment 1). */
export type Handle<K extends string = string> = {
  key: K; label: string; unit: string;
  at: [number, number]; z?: number; axis: 0 | 1; rate: number;
  value: number; min: number; max: number; step: number;
};

/** The step a dragged size snaps to, by the part's length unit: a whole millimetre (half for a hole), a millimetre in metres, and five
 * hundredths of an inch (one hundredth for a hole). */
const STEPS: Record<string, { size: number; hole: number }> = { mm: { size: 1, hole: 0.5 }, m: { size: 0.001, hole: 0.0005 }, in: { size: 0.05, hole: 0.01 } };
export const stepOf = (key: DragKey, unit: string): number => (STEPS[unit] ?? STEPS.mm)[key === "hole_diameter" ? "hole" : "size"];

const LABELS: Record<DragKey, string> = { length: "Length", width: "Width", tab_length: "Tab length", hole_diameter: "Hole diameter" };
/** How far a dragged size may grow in one drag, as a multiple of the size it started from: the view is held still while a dot moves. */
const GROWTH = 4;

const decimals = (step: number): number => (String(step).split(".")[1] ?? "").length;
const round = (value: number, step: number): number => Number((Math.round(value / step) * step).toFixed(decimals(step)));
const down = (value: number, step: number): number => Number((Math.floor(value / step + 1e-9) * step).toFixed(decimals(step)));

/** A dragged size as it is written in its row: to its step's decimals, with no trailing zeros ("262", "6.5", "0.25"). */
export function sizeText(value: number, step: number): string {
  return value.toFixed(decimals(step)).replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "");
}

/** The handles of a coupon drawn as `sketch`, in its length `unit`: length and width always; tab length when its tab lines are drawn; the
 * hole when it is drawn. A dog-bone has none: its outline is drawn from sizes no dot stands for, so its sizes are typed. `labels` names
 * each size as the shape map does. */
export function handlesOf(sketch: Sketch, unit: string, labels: Partial<Record<DragKey, string>> = {}): Handle<DragKey>[] {
  if (sketch.dogbone !== null) return [];
  const { width: w, length: l, tabs, hole } = sketch;
  const make = (key: DragKey, at: [number, number], axis: 0 | 1, rate: 1 | 2, value: number, min: number, max: number): Handle<DragKey> =>
    handle({ key, label: labels[key] ?? LABELS[key], unit, at, axis, rate, value, step: stepOf(key, unit), min, max });
  const handles = [
    make("length", [w / 2, l], 1, 1, l, (tabs !== null ? 2 * tabs : 0) + stepOf("length", unit), GROWTH * l),
    // beside the hole, the width's dot stands higher up the side, so the two are not on top of each other
    make("width", [w, hole !== null ? 0.625 * l : l / 2], 0, 1, w, (hole ?? 0) + stepOf("width", unit), GROWTH * w),
  ];
  if (tabs !== null) handles.push(make("tab_length", [w / 2, tabs], 1, 1, tabs, stepOf("tab_length", unit), (l - stepOf("tab_length", unit)) / 2));
  if (hole !== null) handles.push(make("hole_diameter", [w / 2 + hole / 2, l / 2], 0, 2, hole, stepOf("hole_diameter", unit), w - stepOf("hole_diameter", unit)));
  return handles;
}

/** A handle with its least and greatest sizes on its step: the least at least one step, the greatest never under the least. */
export function handle<K extends string>(h: Handle<K>): Handle<K> {
  const low = Math.max(h.step, round(h.min, h.step));
  return { ...h, min: low, max: Math.max(low, down(h.max, h.step)) };
}

/** A handle moved to `value`: its dot where the pointer put it, along its axis (the size's move over its rate), and the size it shows. */
export function moved<K extends string>(h: Handle<K>, value: number): Handle<K> {
  const at: [number, number] = [...h.at];
  at[h.axis] += (value - h.value) / h.rate;
  return { ...h, at, value };
}

const held = (handle: Handle, value: number): number => Math.min(handle.max, Math.max(handle.min, value));

/** The size a handle is dragged to when its dot has moved `delta` along its axis (in the part's unit) since it was taken: snapped to its
 * step and held between its least and greatest. A move under half a step leaves the size as it was, so taking a dot and letting it go
 * changes nothing, even a size off the step. */
export function dragged(handle: Handle, delta: number): number {
  const by = handle.rate * delta;
  if (!Number.isFinite(by) || Math.abs(by) < handle.step / 2) return handle.value;
  return held(handle, round(handle.value + by, handle.step));
}

/** The size a key moves a focused handle to: one step up or down (ten with Shift, or Page Up and Page Down), from the size snapped to its
 * step; null for a key that moves nothing. */
export function keyed(handle: Handle, key: string, shift = false): number | null {
  const sign = key === "ArrowUp" || key === "ArrowRight" || key === "PageUp" ? 1 : key === "ArrowDown" || key === "ArrowLeft" || key === "PageDown" ? -1 : 0;
  if (!sign) return null;
  const steps = shift || key.startsWith("Page") ? 10 : 1;
  return held(handle, round(round(handle.value, handle.step) + sign * steps * handle.step, handle.step));
}

/** The rows the part is drawn from while a handle is dragged: the rows shown, with the dragged size in its row. */
export const withDragged = (form: StudioForm, key: DragKey, value: number, unit: string): StudioForm => ({ ...form, [key]: sizeText(value, stepOf(key, unit)) });
