"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowUp, MessagesSquare } from "lucide-react";
import { takeHandoff } from "@/lib/handoff";
import { MAX_MESSAGE, analyzeJoint, approveJointPlan, askJointPlan, assistantInfo, noPlanner, readJointPlan, reportJointPlanStep, StudioError,
  type AssistantInfo, type Plan } from "@/lib/studio-api";
import { JOINT_OPENED, jointAnswer, jointHelp, jointPlaceAnswer, jointQuestion, routeJointAsk, withPlaceAsked, type JointSaid } from "@/lib/joint-chat";
import type { JointTable } from "@/lib/joint";
import { kindReports, kindViews, newKindFlow, readyToAnswer, refusalLines, waitingWords, type KindFlow } from "@/lib/plan-kinds";
import { keepUnits } from "@/lib/number-format";
import { PlanAnswerBlock, PlanFrame, PlanWaiting } from "@/components/studio/plan-card";
import { tabStorage } from "@/components/studio/project-context";
import { useJoint } from "./joint-context";

/** A question at a place the stations do not hold (ADR-0184 amendment 4): the engine is asked for the joint the page holds with that
 * place reported, and the answer is worded from its reply. Nothing the page holds changes. */
async function askAtPlace(apiBaseUrl: string, joint: JointTable, question: string): Promise<JointSaid> {
  const asked = withPlaceAsked(joint, question);
  if (!asked) return jointHelp();
  if (!apiBaseUrl) {
    return { kind: "help", heading: "Not reachable from this page", lines: ["A value at a place is worked out by the analysis service, which this page cannot reach."] };
  }
  try {
    return jointPlaceAnswer((await analyzeJoint(apiBaseUrl, { joint: asked })).report, question);
  } catch (error) {
    return { kind: "help", heading: "That place can't be answered", lines: [error instanceof StudioError ? error.message : "Try again."] };
  }
}

type Entry =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "assistant"; said: JointSaid }
  /** a sentence planned by the API (ADR-0184 amendment 2), its card and where it stands; `said` is the message as typed */
  | { id: number; role: "plan"; said: string; flow: KindFlow }
  | { id: number; role: "problem"; title: string; text: string };

/** The joint's chat (ADR-0184 amendment 2), under the answer in words: where a model reads, a sentence that states the joint or changes
 * it is planned by the API with the joint the page holds and shown on the plan's card, approved once; the joint the approval leaves
 * becomes the page's. A question of the result is answered from the engine's answer the page holds. With no model, what cannot be read
 * here is said plainly. Nothing changes until Approve. */
export function JointChat() {
  const { apiBaseUrl, joint, answer, replace } = useJoint();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const [model, setModel] = useState<AssistantInfo | null>(null);
  const [modelKnown, setModelKnown] = useState(!apiBaseUrl);
  const [planning, setPlanning] = useState(false);
  const [placing, setPlacing] = useState(false); // a question at a place, asked of the engine
  const next = useRef(1);
  const composer = useRef<HTMLTextAreaElement>(null);
  const plannerOff = useRef(false); // no planner here, or the day's plans are used: messages are read by the page's patterns
  const planAsking = useRef<string | null>(null); // the sentence a plan's question back belongs to
  const live = useRef({ entries, joint, answer });
  live.current = { entries, joint, answer };
  const nextId = () => { next.current += 1; return next.current; };
  const updateFlow = useCallback((id: number, change: (flow: KindFlow) => KindFlow) =>
    setEntries((list) => list.map((e) => (e.id === id && e.role === "plan" ? { ...e, flow: change(e.flow) } : e))), []);

  useEffect(() => {
    if (!apiBaseUrl) return;
    let current = true;
    void assistantInfo(apiBaseUrl).then((info) => { if (current) { setModel(info); setModelKnown(true); } });
    return () => { current = false; };
  }, [apiBaseUrl]);

  // a sentence carried from the start (ADR-0184 amendment 3) is sent once, as typed here, when the page knows whether a model reads here;
  // words that only asked for a bonded joint head the talk, answered by the page they opened (ADR-0124 amendment 1)
  const carried = useRef(false);
  useEffect(() => {
    if (carried.current || !modelKnown) return;
    carried.current = true;
    const { prompt, setUp } = takeHandoff(tabStorage());
    if (setUp && setUp !== prompt) {
      const asked = nextId(), opened = nextId();
      setEntries((list) => [...list, { id: asked, role: "user", text: setUp }, { id: opened, role: "assistant", said: JOINT_OPENED }]);
    }
    if (prompt) send(prompt);
  }, [modelKnown]); // eslint-disable-line react-hooks/exhaustive-deps

  function send(typed?: string) {
    const message = (typed ?? input).trim();
    if (!message) return;
    if (typed === undefined) setInput("");
    const planner = !!apiBaseUrl && !!model?.proposes && !plannerOff.current;
    const asking = planAsking.current; // a plan's question back is answered by this message
    planAsking.current = null;
    if (planner && asking) { void planFor(message, `${asking.replace(/[.\s]+$/, "")}. ${message}`); return; }
    const ask = routeJointAsk(message, planner);
    if (ask.route === "joint-plan") { void planFor(message, message); return; }
    answerHere(message);
  }

  /** A message answered by the page's own patterns; a question at a place, by the engine at that place. */
  function answerHere(message: string) {
    const ask = routeJointAsk(message, false);
    if (ask.route === "joint-place") {
      setEntries((list) => [...list, { id: nextId(), role: "user", text: message }]);
      setPlacing(true);
      void askAtPlace(apiBaseUrl, live.current.joint, message).then((said) => {
        setPlacing(false);
        setEntries((list) => [...list, { id: nextId(), role: "assistant", said }]);
      });
      return;
    }
    const held = live.current.answer;
    const said = ask.route === "joint-answer" ? jointAnswer(ask.asks, held ? held.report : null, message) : jointHelp();
    setEntries((list) => [...list, { id: nextId(), role: "user", text: message }, { id: nextId(), role: "assistant", said }]);
  }

  /** A sentence planned by the API on the joint the page holds. With no planner here the sentence is read by the page's patterns, and the
   * planner is not asked again this session. `said` is the message as typed, null when a plan is asked again from its card. */
  async function planFor(said: string | null, ask: string) {
    const echo = said === null ? null : nextId();
    if (echo !== null) setEntries((list) => [...list, { id: echo, role: "user", text: said! }]);
    const usual = () => {
      plannerOff.current = true;
      if (echo !== null) setEntries((list) => list.filter((e) => e.id !== echo));
      answerHere(said ?? ask);
    };
    setPlanning(true);
    let plan: Plan;
    try {
      plan = await askJointPlan(apiBaseUrl, ask, live.current.joint);
    } catch (error) {
      setPlanning(false);
      if (noPlanner(error)) { usual(); return; }
      setEntries((list) => [...list, { id: nextId(), role: "problem", title: "No plan right now",
        text: error instanceof StudioError ? error.message : "The plan could not be made. Try again." }]);
      return;
    }
    setPlanning(false);
    if (plan.state === "unavailable") { usual(); return; }
    if (plan.state === "capped") plannerOff.current = true;
    if (plan.state === "question") planAsking.current = ask;
    setEntries((list) => [...list, { id: nextId(), role: "plan", said: said ?? ask, flow: newKindFlow(plan) }]);
  }

  /** The plan approved with the joint the page holds: the server makes its description with the engine and works the joint it leaves,
   * which becomes the page's. A joint changed since the plan (409) changes nothing. */
  async function approve(id: number) {
    const entry = live.current.entries.find((e) => e.id === id);
    if (!entry || entry.role !== "plan" || entry.flow.stage !== "proposed") return;
    const plan = entry.flow.plan;
    updateFlow(id, (f) => ({ ...f, stage: "approving", problem: null, since: Date.now() }));
    try {
      const approval = await approveJointPlan(apiBaseUrl, plan.id, live.current.joint, plan.base);
      replace(approval.joint);
      updateFlow(id, (f) => ({ ...f, stage: "approved", plan: approval.plan, left: JSON.stringify(approval.joint) }));
    } catch (error) {
      if (error instanceof StudioError && error.status === 409) {
        let now: Plan | null = null;
        try { now = await readJointPlan(apiBaseUrl, plan.id); } catch { /* said as a changed joint */ }
        const already = now !== null && (now.approved_at !== null || !["proposed", "question"].includes(now.state));
        updateFlow(id, (f) => ({ ...f, stage: "stale", problem: already ? "This plan was approved already."
          : "The joint changed since this plan was made, so nothing was changed. Plan it again on the joint as it is now." }));
        return;
      }
      updateFlow(id, (f) => ({ ...f, stage: "proposed", problem: error instanceof StudioError ? error.message : "The plan could not be approved. Try again." }));
    }
  }

  function edit(id: number, said: string) {
    updateFlow(id, (f) => (f.stage === "proposed" ? { ...f, stage: "edited" } : f));
    setInput(said);
    window.setTimeout(() => composer.current?.focus(), 0);
  }

  return (
    <div className="wing-chat repair-chat" data-testid="joint-chat">
      {entries.length || planning || placing ? (
        <div className="wing-chat-scroll" aria-live="polite" aria-relevant="additions">
          {entries.map((e) => e.role === "user"
            ? <div className="chat-user" key={e.id}>{e.text}</div>
            : (
              <div className="chat-assistant" key={e.id} data-testid="joint-chat-answer" data-kind={e.role === "assistant" ? e.said.kind : e.role}>
                <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
                <div>
                  {e.role === "plan" ? (
                    <JointPlanCard flow={e.flow} onFlow={(change) => updateFlow(e.id, change)} onApprove={() => void approve(e.id)}
                      onEdit={() => edit(e.id, e.flow.plan.ask)} onPlanAgain={() => void planFor(null, e.flow.plan.ask)} onUsual={() => answerHere(e.said)} />
                  ) : e.role === "problem" ? (
                    <><h4>{e.title}</h4><p className="chat-problem" role="alert" data-testid="plan-failed">{e.text}</p></>
                  ) : (
                    <><h4 data-testid="joint-chat-heading">{keepUnits(e.said.heading)}</h4>{e.said.lines.map((line) => <p key={line}>{keepUnits(line)}</p>)}</>
                  )}
                </div>
              </div>
            ))}
          {planning ? (
            <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
              <div><p className="chat-typing" data-testid="chat-planning">Planning the steps…</p></div></div>
          ) : null}
          {placing ? (
            <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
              <div><p className="chat-typing" data-testid="joint-chat-placing">Working the joint out at that place…</p></div></div>
          ) : null}
        </div>
      ) : null}
      <div className="chat-foot">
        <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <textarea ref={composer} aria-label="Message the joint assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
            placeholder="State the joint in words, or ask about it, e.g. “where is the shear stress highest?”"
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
          <div className="composer-footer">
            <span className="chat-note">Nothing changes until you tap Approve</span>
            <button className="send-button" type="submit" disabled={!input.trim()} aria-label="Send message"><ArrowUp size={18} /></button>
          </div>
        </form>
      </div>
    </div>
  );
}

/** A joint's plan on the coupon's card: its steps, Approve and Edit; once approved, each answer step answered from the engine's answer
 * to the joint the plan left, as the page answers a question, and reported. */
function JointPlanCard({ flow, onFlow, onApprove, onEdit, onPlanAgain, onUsual }: {
  flow: KindFlow;
  onFlow: (update: (flow: KindFlow) => KindFlow) => void;
  onApprove: () => void;
  onEdit: () => void;
  onPlanAgain: () => void;
  onUsual: () => void;
}) {
  const { apiBaseUrl, joint, answer, stale, working } = useJoint();
  const { plan, stage } = flow;
  const views = useMemo(() => kindViews(plan, { approved: stage === "approved", check: null, answers: flow.answers }), [plan, stage, flow.answers]);

  // each answer, once the description is made and the page has worked the joint the plan left
  const leftNow = flow.left !== null && JSON.stringify(joint) === flow.left;
  useEffect(() => {
    if (stage !== "approved") return;
    for (const step of plan.steps) {
      if (step.tool !== "answer" || flow.answers[step.n] || !readyToAnswer(views, step.n)) continue;
      if (flow.left !== null && !leftNow) {
        onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: { state: "failed", heading: "The joint changed before this was answered", more: [], note: null } } }));
        continue;
      }
      if (!answer || stale || working) continue;
      const question = step.question ?? plan.ask;
      const ended = (said: JointSaid) => onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: { state: said.kind === "answer" ? "done" : "failed",
        heading: said.heading, more: said.lines, note: null } } }));
      if (jointQuestion(question) === "place") { // asked of the engine at that place, on the joint the plan left
        onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: { state: "running", heading: null, more: [], note: null } } }));
        void askAtPlace(apiBaseUrl, joint, question).then(ended);
        continue;
      }
      ended(jointAnswer(jointQuestion(question), answer.report, question));
    }
  }, [stage, plan, views, flow.answers, flow.left, leftNow, answer, stale, working, onFlow, apiBaseUrl, joint]);

  // each answer is reported to the plan as it ends; a report that does not go through is not tried again
  const sent = useRef(new Set<string>());
  useEffect(() => {
    if (stage !== "approved" || !apiBaseUrl) return;
    const due = kindReports("joint", views, flow.reported).filter((r) => !sent.current.has(`${r.n}:${r.state}`));
    if (!due.length) return;
    for (const r of due) {
      sent.current.add(`${r.n}:${r.state}`);
      void reportJointPlanStep(apiBaseUrl, plan.id, r.n, r.state, r.note).catch(() => undefined);
    }
    onFlow((f) => ({ ...f, reported: { ...f.reported, ...Object.fromEntries(due.map((r) => [r.n, r.state])) } }));
  }, [views, stage, flow.reported, apiBaseUrl, plan.id, onFlow]);

  const reasons = refusalLines(plan.reason);
  return (
    <PlanFrame plan={plan} stage={stage} views={views} problem={flow.problem} reasons={reasons.length ? reasons : undefined} approveLabel="Approve"
      waiting={<PlanWaiting words={waitingWords(plan)} since={flow.since} />}
      onApprove={onApprove} onEdit={onEdit} onPlanAgain={onPlanAgain} onUsual={() => { onFlow((f) => ({ ...f, stage: "edited" })); onUsual(); }}>
      {plan.steps.filter((s) => s.tool === "answer").map((s) => {
        const given = flow.answers[s.n];
        return given && given.state !== "running" ? <PlanAnswerBlock key={s.n} n={s.n} answer={{ ...given, heading: given.heading && keepUnits(given.heading) }} /> : null;
      })}
    </PlanFrame>
  );
}
