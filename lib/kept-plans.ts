/** What a plan's card and a staged request go on with when their conversation is opened again (ADR-0235). Pure, so
 * `tests/conversation.test.ts` holds it. */
import { currentStage, movesOn, type AgentRequest } from "./agent-requests";
import { loadOrEnergy } from "./load-or-energy";
import type { KindFlow } from "./plan-kinds";

/** The words of a plan whose approval the page never heard the end of: it may have gone through on the server. */
export const closedWhileApproved = (what: string): string =>
  `The page was closed while this was being approved. Check the ${what} as it is now, then plan it again if it did not change.`;

/** A plan's flow as it goes on: an answer still being worked is worked again, and an approval on its way is over. */
export function flowBack(flow: KindFlow, what: string): KindFlow {
  const answers = Object.fromEntries(Object.entries(flow.answers).filter(([, a]) => a.state !== "running"));
  return flow.stage === "approving" ? { ...flow, answers, stage: "stale", problem: closedWhileApproved(what) } : { ...flow, answers };
}

export const flowsBack = (flows: Record<number, KindFlow>, what: string): Record<number, KindFlow> =>
  Object.fromEntries(Object.entries(flows).map(([n, flow]) => [n, flowBack(flow, what)]));

type Asked = { role: string; flow?: KindFlow; flows?: Record<number, KindFlow>; request?: AgentRequest };
/** The sentence whose question back is the last thing said, so the next message answers it; null when the talk ended otherwise. */
export function askedBack(entries: readonly Asked[]): string | null {
  const last = entries.at(-1);
  if (last?.role === "plan" && last.flow?.plan.state === "question") return last.flow.plan.ask;
  if (last?.role === "request" && last.request?.state === "question") return last.request.ask;
  return null;
}

/** That sentence with the engineer's answer after it, the figure named where the question was of one: "Is 268 N/mm the load, or a fracture energy?" */
export function answeredBack(asked: string, entries: readonly Asked[], message: string): string {
  const last = entries.findLast((e) => e.role === "plan" || e.role === "request");
  const plan = last?.role === "plan" ? last.flow?.plan : Object.values(last?.flows ?? {}).findLast((flow) => flow.plan.state === "question")?.plan;
  return `${asked.replace(/[.\s]+$/, "")}. ${loadOrEnergy(plan?.state === "question" ? plan.question ?? "" : "", message) ?? message}`;
}

/** Whether a plan's card still waits for the engineer, so that it comes back with its buttons on a project's page. One approved, set
 * aside or refused is shown in the words it had: its run belongs to the project and is followed there. */
export const planWaits = (flow: { stage: string; plan: { state: string } }): boolean =>
  flow.stage === "proposed" && (flow.plan.state === "proposed" || flow.plan.state === "question");

/** The same of a request worked as stages: its next stage is still to be asked for, or waits for the engineer. */
export function requestWaits(request: AgentRequest, flows: Record<number, { stage: string }>): boolean {
  if (request.state === "question" || movesOn(request)) return true;
  const flow = request.state === "waiting" ? flows[currentStage(request)?.n ?? -1] : undefined;
  return request.state === "waiting" && (!flow || flow.stage === "proposed");
}
