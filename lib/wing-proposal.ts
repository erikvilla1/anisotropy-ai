/** A change of plies a stage's plan proposes and the engineer has not approved (ADR-0191 amendment 3), as the wing's page draws it
 * before anything changes: dashed on the model over the stretch of span it reaches, and on the model tree's row of the part, each with
 * the name of the agent whose step it is. Nothing here changes the wing or computes a result: the words are read from the plan's own
 * typed step. */
import type { Plan } from "./studio-api";
import type { WingViews } from "./wing";

export type WingProposal = {
  /** the agent the step is shown under ("Layup") */
  agent: string;
  /** the part of the wing the engine's form names: skin, spar or spar_caps */
  part: string;
  /** the stretch of the half span, each from 0 at the root to 1 at the tip */
  start: number;
  end: number;
  /** the change in a few words: "+2 × 0° plies" */
  change: string;
  /** where, in words: "the spar caps, root to 25 % span" */
  where: string;
};

const PARTS: Record<string, string> = { skin: "the skins", spar: "the spar webs", spar_caps: "the spar caps" };
const number = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const percent = (v: number): string => `${Math.round(v * 1000) / 10} %`;

/** The stretch in words, as the tree's zones name it. */
export function stretchWords(start: number, end: number): string {
  if (start <= 0 && end >= 1) return "the whole span";
  return `${start <= 0 ? "root" : percent(start)} to ${end >= 1 ? "tip" : `${percent(end)} span`}`;
}

/** The changes of plies a plan proposes, each under its step's agent (`agents`, by the step's number; "Layup" when none is named). */
export function wingProposals(plan: Plan, agents: Record<number, string> = {}): WingProposal[] {
  const out: WingProposal[] = [];
  for (const step of plan.steps) {
    const change = step.change as Record<string, unknown> | null | undefined;
    if (!change || (change.action !== "add_plies" && change.action !== "remove_plies")) continue;
    const part = typeof change.part === "string" ? change.part : null;
    const count = number(change.count), angle = number(change.angle);
    if (!part || !PARTS[part] || count === null || angle === null) continue;
    const start = Math.max(0, Math.min(1, number(change.start) ?? 0)), end = Math.max(0, Math.min(1, number(change.end) ?? 1));
    if (end <= start) continue;
    const sign = change.action === "add_plies" ? "+" : "−";
    out.push({ agent: agents[step.n] ?? "Layup", part, start, end, change: `${sign}${count} × ${angle}° ${count === 1 ? "ply" : "plies"}`,
      where: `${PARTS[part]}, ${stretchWords(start, end)}` });
  }
  return out;
}

/** The label beside the model: who proposes what, where. */
export const proposalLabel = (p: WingProposal): string => `${p.agent} · proposed: ${p.change} in ${p.where}`;

function heightAt(xs: number[], zs: number[], x: number): number {
  if (x <= xs[0]) return zs[0];
  for (let i = 1; i < xs.length; i++) if (x <= xs[i]) { const t = (x - xs[i - 1]) / (xs[i] - xs[i - 1] || 1); return zs[i - 1] + t * (zs[i] - zs[i - 1]); }
  return zs[zs.length - 1];
}

/** The outline drawn dashed on the upper skin: the box between the spars over the proposal's stretch of span, a closed line just above
 * the surface, x along the chord, y along the span, z up, in the views' own lengths. */
export function proposalOutline(views: WingViews, proposal: WingProposal): [number, number, number][] {
  const [front, rear] = views.spars;
  const { airfoil } = views;
  const lift = 0.004 * Math.max(views.chord, 1e-9);
  const y0 = proposal.start * views.half_span, y1 = proposal.end * views.half_span;
  const xs = [front, ...airfoil.x.filter((x) => x > front + 1e-12 && x < rear - 1e-12), rear];
  const edge = (y: number, list: number[]) => list.map((x): [number, number, number] => [x, y, heightAt(airfoil.x, airfoil.upper, x) + lift]);
  return [...edge(y0, xs), ...edge(y1, [...xs].reverse()), edge(y0, xs)[0]];
}
