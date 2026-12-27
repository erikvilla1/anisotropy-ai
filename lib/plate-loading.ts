/** The loading a plate or a flat imported model was solved with, read from the result itself, so that a question of another loading is not
 * answered from it (ADR-0099 amendment 20). A coupon says its loading by its test; these hold loads of their own, on any region. Pure: it
 * reads what the package wrote and works out no result, only which way the mean forces of the solve point. */
import type { Fields } from "./studio-api";

export type OwnLoading = {
  /** The kinds of loading the result holds, in the names of `otherLoading`. */
  kinds: string[];
  /** The axis of its one load, or of its one moved edge, as drawn; null where it has several. */
  axis: "x" | "y" | "z" | null;
  /** Which way along it the load points; 0 where there is no one axis. */
  sign: 1 | -1 | 0;
  /** As the page says it: "tension along y", "a pressure on its face". */
  words: string;
};

/** A part this much smaller than the largest is what a held edge or a turned ply gives beside the load, not a loading. */
const SMALL = 0.2;

/** Null for a coupon, and where the result does not hold its forces. */
export function ownLoading(fields: Fields): OwnLoading | null {
  const kind = fields.coupon?.kind, { applied, max_displacement } = fields.summary;
  if (kind !== "plate" && kind !== "imported") return null;
  const axis = applied.dof ? (["x", "y", "z"] as const)[applied.dof - 1] ?? null : null;
  // a plate's title counts its loads; an imported model's result does not, so one that leaves its plane under a load in it is read as several
  const one = axis !== null && (kind === "plate" ? (applied.control === "displacement" ? /, 0 loads$/ : /, 1 load$/).test(fields.coupon?.title ?? "") : (axis === "z") === (max_displacement?.axis === "z"));
  if (one && axis !== "z" && applied.value === 0) return null; // a moment on an edge: no load along the axis it is written with
  const kinds: string[] = [];
  // a load out of the plane bends the plate; which of several loads is a pressure the result does not say, so each may be
  const across = axis === "z" || (!one && max_displacement?.axis === "z");
  if (across) kinds.push("bending", ...(applied.control === "pressure" || !one ? ["a pressure"] : []), "a load across it");
  if (axis !== "z" || !one) {
    const forces = fields.element?.section_force;
    if (!forces?.length) return null;
    const mean = (of: (row: readonly number[]) => number) => forces.reduce((sum, row) => sum + of(row), 0) / forces.length;
    const shear = Math.abs(mean((row) => row[2] ?? 0));
    let pulled = 0, pushed = 0;
    for (const i of one ? [axis === "x" ? 0 : 1] : [0, 1]) {
      // beside a loaded hole a part is always pressed and at a swayed edge one side is, so the mean says which way the plate is loaded. Both
      // are its own only where the mean is nought beside them with no shear above them: a load between two held ends pulls one half and pushes the other
      const net = mean((row) => row[i] ?? 0), up = mean((row) => Math.max(row[i] ?? 0, 0)), down = up - net, both = Math.abs(net) <= SMALL * Math.max(up, down) && shear < Math.max(up, down);
      pulled = Math.max(pulled, both ? up : net); pushed = Math.max(pushed, both ? down : -net);
    }
    const most = Math.max(shear, pulled, pushed);
    if (most > 1e-6) {
      if (pulled > SMALL * most) kinds.push("tension");
      if (pushed > SMALL * most) kinds.push("compression");
      if (shear > SMALL * most) kinds.push("shear");
    }
  }
  if (!kinds.length) return null;
  const words = !one ? "the loads it was solved with" : axis === "z" ? (applied.control === "pressure" ? "a pressure on its face" : "a load across it") : `${kinds.join(" and ")} along ${axis}`;
  return { kinds, axis: one ? axis : null, sign: !one ? 0 : applied.value < 0 ? -1 : 1, words };
}
