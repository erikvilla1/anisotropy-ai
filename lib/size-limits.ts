/**
 * What the engineer lets change of a library design's named sizes (ADR-0224 amendment 1): each size fixed, or free within a range the
 * engineer states; a size left unmarked may take any value. Kept with the model (`design.may_change`), sent with every request on the
 * part, and held by the server's checks: a study or a change in words that goes outside it is asked back, never acted on. The page holds
 * the same rule for what it starts itself: the study form and Take. Pure, so `tests/size-limits.test.ts` holds it.
 */

/** false: fixed; a range: free from `from` to `to`, in the size's own unit. */
export type SizeLimit = false | { from: number; to: number };
export type SizeLimits = Record<string, SizeLimit>;
type Size = { name: string; role: string; value: number; unit: string };

const UNITS: Record<string, string> = { mm: " mm", degrees: "°", count: "", percent: " %" };
const said = (value: number): string => `${Number(value.toFixed(4))}`;
const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);

/** What may change as kept or sent, or null when it does not read whole: only sizes the design names, each false or a range whose
 * `from` is below its `to`. As the API's `size_limits_problem`. */
export function readSizeLimits(value: unknown, sizes: Record<string, number>): SizeLimits | null {
  if (!isObject(value)) return null;
  const found: SizeLimits = {};
  for (const [name, limit] of Object.entries(value)) {
    if (!(name in sizes)) return null;
    if (limit === false) { found[name] = false; continue; }
    if (!isObject(limit) || Object.keys(limit).sort().join() !== "from,to") return null;
    const { from, to } = limit;
    if (typeof from !== "number" || typeof to !== "number" || !Number.isFinite(from) || !Number.isFinite(to) || !(from < to)) return null;
    found[name] = { from, to };
  }
  return found;
}

/** A size's mark in words, as the tree says it beside the size: null when it is not marked. */
export function limitWords(limit: SizeLimit | undefined, unit: string): string | null {
  if (limit === undefined) return null;
  if (limit === false) return "Fixed";
  return `May change, ${said(limit.from)} to ${said(limit.to)}${UNITS[unit] ?? ` ${unit}`}`;
}

/** Why a value of a size is not one the engineer lets it take, in words, or null when it is (or the size is not marked). */
export function heldBack(limits: SizeLimits | null, size: Size, values: readonly number[]): string | null {
  const limit = limits?.[size.name];
  if (limit === undefined) return null;
  const role = size.role.charAt(0).toUpperCase() + size.role.slice(1);
  if (limit === false) return `${role} is fixed on this part. Mark it as one that may change first.`;
  const outside = values.filter((v) => v < limit.from || v > limit.to);
  if (!outside.length) return null;
  const unit = UNITS[size.unit] ?? ` ${size.unit}`;
  return `${role} may change from ${said(limit.from)} to ${said(limit.to)}${unit} on this part, and ${outside.map(said).join(", ")}${unit} ${outside.length === 1 ? "is" : "are"} outside that.`;
}

/** The sizes a study may take: lengths and angles, not marked fixed. */
export function studiable<S extends Size>(sizes: readonly S[], limits: SizeLimits | null): S[] {
  return sizes.filter((s) => s.unit !== "count" && limits?.[s.name] !== false);
}

/** The range proposed for a size marked free with no range typed yet: 30 % either side of its value, as the study form proposes, a
 * count from one less to one more. Shown in the card's boxes for the engineer to change: never kept until they keep it. */
export function proposedRange(size: Size): { from: number; to: number } {
  if (size.unit === "count") return { from: Math.max(1, size.value - 1), to: size.value + 1 };
  const round = (v: number) => Number(v.toPrecision(3));
  return { from: round(size.value * 0.7), to: round(size.value * 1.3) };
}

/** A line of what the marks come to: how many sizes may change and how many are fixed. */
export function limitsSummary(sizes: readonly Size[], limits: SizeLimits | null): string {
  if (!limits) return "Not asked yet: every size may change.";
  const free = sizes.filter((s) => limits[s.name] !== false).length, fixed = sizes.length - free;
  const word = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
  return fixed === 0 ? "Every size may change." : free === 0 ? "Every size is fixed." : `${word(free, "size may", "sizes may")} change; ${word(fixed, "is", "are")} fixed.`;
}
