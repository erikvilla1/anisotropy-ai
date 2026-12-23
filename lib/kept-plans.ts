/** What a plan's card and a staged request go on with when their conversation is opened again (ADR-0234). Pure, so
 * `tests/conversation.test.ts` holds it. */
import type { AgentRequest } from "./agent-requests";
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

type Asked = { role: string; flow?: KindFlow; request?: AgentRequest };
/** The sentence whose question back is the last thing said, so the next message answers it; null when the talk ended otherwise. */
export function askedBack(entries: readonly Asked[]): string | null {
  const last = entries.at(-1);
  if (last?.role === "plan" && last.flow?.plan.state === "question") return last.flow.plan.ask;
  if (last?.role === "request" && last.request?.state === "question") return last.request.ask;
  return null;
}
