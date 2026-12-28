/**
 * A damaged part worked again after its layup or material changed (ADR-0237 amendment 8): the same damage and patch, on the new setup,
 * with the approval that made the change. The plan says so before it is approved. Pure, so `tests/damage-again.test.ts` holds it.
 */
import type { Stage } from "./agent-requests";
import { changedSince, type DamageApart, type DamageSaid } from "./part-damage";
import type { RunRead } from "./part-changes";
import type { PartSetup, Plan } from "./studio-api";

/** The steps that only change the plies, and the check of the setup they leave. A plan with any other step is left as it is. */
const PLIES: ReadonlySet<string> = new Set(["layup", "material", "add_plies", "change_material"]);
const PLIES_AGENTS: ReadonlySet<string> = new Set(["layup", "composite"]);

/** Whether the part's damage has loads that a change of the plies would leave behind: its last run was solved, and no later run left the
 * damage out. */
export function damageWorked(runs: readonly RunRead[], apart: DamageApart | null): boolean {
  const last = runs.at(-1)?.now;
  return last?.state === "done" && last.result !== null && (apart === null || apart.is === "changed");
}

/** Whether approving this plan also works the damaged part again. "last": as soon as the plan is approved; "later": after the last stage
 * of the request it belongs to; null: no. `stages` and `n` are the request's, null for a plan of its own. */
export function worksAgain(plan: Plan, stages: readonly Stage[] | null, n: number | null, worked: boolean): "last" | "later" | null {
  if (!worked || !plan.steps.some((s) => PLIES.has(s.tool)) || !plan.steps.every((s) => PLIES.has(s.tool) || s.tool === "check")) return null;
  if (stages === null) return "last";
  if (!stages.every((s) => s.agents.length > 0 && s.agents.every((a) => PLIES_AGENTS.has(a)))) return null;
  // a later stage already planned with a step of another kind holds what is run after it
  if (stages.some((s) => s.plan && s.plan.steps.some((step) => !PLIES.has(step.tool) && step.tool !== "check"))) return null;
  return stages.at(-1)!.n === n ? "last" : "later";
}

/** Said over the answer of a run that another has followed. */
export const EARLIER_RUN = "An earlier run. The loads of the last one are further down.";
/** Whether what was said before the part was opened again gives a damaged part's loads: its answer's first line, in the words of `damageAnswer`. */
export const gaveLoads = (said: readonly { kind: string; text?: string }[]): boolean =>
  said.some((b) => b.kind !== "row" && /^(?:With the damage the part carries |The damage takes no load from the part: |These loads break no fibres of the damaged part)/.test(b.text ?? ""));

/** How the loads of a new run are said where no sentence of this conversation gives a unit or a load, as after a reload: as the last run's
 * were, its reference load only while the part is still loaded as that run was; the unit of the part's own words where nothing ran. */
export function saidBefore(runs: readonly Pick<RunRead, "inches" | "reference" | "setup">[], setup: PartSetup, inches: boolean): DamageSaid {
  const last = runs.at(-1);
  if (!last) return { reference: null, inches };
  return { reference: (changedSince(last.setup, setup) ?? "").includes("loads") ? null : last.reference, inches: last.inches };
}
