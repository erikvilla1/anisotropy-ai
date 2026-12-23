"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowUp, MessagesSquare } from "lucide-react";
import { takeHandoff } from "@/lib/handoff";
import { MAX_MESSAGE, analyzeJoint, approveJointPlan, askJointPlan, assistantInfo, checkJoint, readJointCheckAsk, noPlanner, readJointPlan, reportJointPlanStep, StudioError,
  type AssistantInfo, type Plan } from "@/lib/studio-api";
import { approvedOnward, currentStage, jointRequests, movesOn, noStages, type AgentRequest } from "@/lib/agent-requests";
import { lastStopped } from "@/lib/worked-with";
import { planCount } from "@/lib/plan-steps";
import { StageCard } from "./stage-card";
import { askedOf, JOINT_OPENED, jointAnswer, jointHelp, jointPlaceAnswer, routeJointAsk, withPlaceAsked, type JointSaid } from "@/lib/joint-chat";
import { jointCheckSaid, type JointTable } from "@/lib/joint";
import { JOINT_PAGE_RUNS, kindReports, kindViews, newKindFlow, readyToAnswer, refusalLines, waitingWords, type KindFlow } from "@/lib/plan-kinds";
import { keepUnits } from "@/lib/number-format";
import { PlanAnswerBlock, PlanFrame, PlanWaiting } from "@/components/studio/plan-card";
import { tabStorage } from "@/components/studio/project-context";
import { flowBack, flowsBack, askedBack } from "@/lib/kept-plans";
import { KeptEntryView, useKeptTalk, type KeptWordsEntry } from "./conversation";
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
  /** a sentence worked as stages of agents (ADR-0191 amendment 11): the request as the API holds it, each working stage's plan as the
   * page carries it, by the stage's number, and whether the engineer approved it (one approval a request, amendment 8) */
  | { id: number; role: "request"; said: string; request: AgentRequest; flows: Record<number, KindFlow>; problem: string | null; approved: boolean }
  | { id: number; role: "problem"; title: string; text: string }
  | KeptWordsEntry;

/** An entry said before, as the talk goes on from it (ADR-0234). */
function entryBack(e: Entry): Entry | null {
  if (e.role === "plan") return { ...e, flow: flowBack(e.flow, "joint") };
  if (e.role === "request") return { ...e, flows: flowsBack(e.flows, "joint") };
  return e.role === "user" || e.role === "assistant" || e.role === "problem" ? e : null;
}

/** The joint's chat (ADR-0184 amendment 2), under the answer in words: where a model reads, a sentence that states the joint or changes
 * it is planned by the API with the joint the page holds and shown on the plan's card, approved once; the joint the approval leaves
 * becomes the page's. A question of the result is answered from the engine's answer the page holds. With no model, what cannot be read
 * here is said plainly. Nothing changes until Approve. */
export function JointChat() {
  const { apiBaseUrl, joint, opened, answer, replace, setUnchanged } = useJoint();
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
  const stagesOff = useRef(false); // requests are not worked as stages here: a sentence is planned as before
  const driving = useRef(new Set<number>()); // the requests the page is asking the next step of
  // the waiting stage the next message changes (ADR-0191 amendment 7): its request's entry and the stage's number
  const [changing, setChanging] = useState<{ id: number; n: number } | null>(null);
  const live = useRef({ entries, joint, answer });
  live.current = { entries, joint, answer };
  const stopped = lastStopped(entries);
  useEffect(() => { setUnchanged(stopped === null ? null : live.current.joint); }, [stopped, setUnchanged]);
  const nextId = () => { next.current += 1; return next.current; };
  /** A plan's flow changed on its entry: the plan's own entry, or (with `stage`) the plan of that stage of a request's entry. */
  const updateFlow = useCallback((id: number, change: (flow: KindFlow) => KindFlow, stage?: number) =>
    setEntries((list) => list.map((e) => {
      if (e.id !== id) return e;
      if (stage === undefined) return e.role === "plan" ? { ...e, flow: change(e.flow) } : e;
      return e.role === "request" && e.flows[stage] ? { ...e, flows: { ...e.flows, [stage]: change(e.flows[stage]) } } : e;
    })), []);
  const updateFlowAt = updateFlow;
  const talk = useKeptTalk<Entry>("joint", entries, setEntries, { nextId, restore: entryBack });
  // a talk opened again goes on from where it stood, on its own joint: a question back waits for its answer, a request for its next step
  useEffect(() => {
    if (!opened) return;
    planAsking.current = askedBack(live.current.entries);
    for (const e of live.current.entries) if (e.role === "request" && movesOn(e.request)) void drive(e.id, e.request);
  }, [opened]); // eslint-disable-line react-hooks/exhaustive-deps
  /** the joint the page holds now, as it goes with every call of a request */
  const held = () => ({ joint: live.current.joint });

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
    if (carried.current || !modelKnown || !opened) return;
    carried.current = true;
    const { prompt, setUp } = takeHandoff(tabStorage());
    if (setUp && setUp !== prompt) {
      const asked = nextId(), opened = nextId();
      setEntries((list) => [...list, { id: asked, role: "user", text: setUp }, { id: opened, role: "assistant", said: JOINT_OPENED }]);
    }
    if (prompt) send(prompt);
  }, [modelKnown, opened]); // eslint-disable-line react-hooks/exhaustive-deps

  function send(typed?: string) {
    const message = (typed ?? input).trim();
    if (!message) return;
    if (typed === undefined) setInput("");
    if (changing) { void changeFor(message, changing); return; }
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
    // where requests are worked as stages (ADR-0191 amendment 11), the sentence is listed as stages of agents first; one the
    // orchestrator does not list is planned as before
    if (model?.stages === true && !stagesOff.current) {
      let request: AgentRequest | null = null;
      try { request = await jointRequests.ask(apiBaseUrl, ask, held()); }
      catch (error) { if (noStages(error)) stagesOff.current = true; }
      if (request && (request.stages.length || request.state === "question")) {
        setPlanning(false);
        if (request.state === "question") planAsking.current = ask;
        const id = nextId(), listed = request;
        setEntries((list) => [...list, { id, role: "request", said: said ?? ask, request: listed, flows: {}, problem: null, approved: false }]);
        void drive(id, listed);
        return;
      }
    }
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
  async function approve(id: number, stageN?: number) {
    const entry = live.current.entries.find((e) => e.id === id);
    const flow = entry?.role === "plan" && stageN === undefined ? entry.flow : entry?.role === "request" && stageN !== undefined ? entry.flows[stageN] : undefined;
    if (!flow || flow.stage !== "proposed") return;
    // one approval a request (ADR-0191 amendment 8): the stages after this one are approved by the page as their plans arrive
    if (stageN !== undefined) setEntries((list) => list.map((e) => (e.id === id && e.role === "request" && !e.approved ? { ...e, approved: true } : e)));
    const updateFlow = (at: number, change: (flow: KindFlow) => KindFlow) => updateFlowAt(at, change, stageN);
    const plan = flow.plan;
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

  /** A request's next steps asked one at a time (ADR-0191), on the joint as the page holds it at each step, until a stage's plan waits
   * for the engineer or the request has ended. A request that moved on meanwhile (409) is read again. */
  async function drive(id: number, from: AgentRequest) {
    if (driving.current.has(id)) return;
    driving.current.add(id);
    let request = from;
    const show = (now: AgentRequest, problem: string | null = null) => setEntries((list) => list.map((e) => {
      if (e.id !== id || e.role !== "request") return e;
      const flows = { ...e.flows };
      for (const stage of now.stages) if (stage.plan && !flows[stage.n] && stage.plan.state === "proposed") flows[stage.n] = newKindFlow(stage.plan);
      return { ...e, request: now, flows, problem };
    }));
    try {
      for (let steps = 0; movesOn(request) && steps < 24; steps += 1) {
        try { request = await jointRequests.advance(apiBaseUrl, request.id, held()); }
        catch (error) {
          if (!(error instanceof StudioError && error.status === 409)) throw error;
          request = await jointRequests.read(apiBaseUrl, request.id);
        }
        show(request);
      }
      if (request.state === "question") planAsking.current = request.ask; // a stage's plan asked back: the answer lists the sentence again
    } catch (error) {
      show(request, error instanceof StudioError ? error.message : "The next stage could not be started. Try again.");
    } finally {
      driving.current.delete(id);
    }
  }

  /** A waiting stage planned again with what the engineer typed (ADR-0191 amendment 7), on the joint the page holds. A change that
   * could not be planned leaves the stage as it was, with the reason. */
  async function changeFor(text: string, at: { id: number; n: number }) {
    setChanging(null);
    const entry = live.current.entries.find((e) => e.id === at.id);
    if (!entry || entry.role !== "request") return;
    setEntries((list) => [...list, { id: nextId(), role: "user", text }]);
    setPlanning(true);
    try {
      const request = await jointRequests.change(apiBaseUrl, entry.request.id, at.n, text, held());
      const plan = request.stages.find((s) => s.n === at.n)?.plan;
      setEntries((list) => list.map((e) => (e.id === at.id && e.role === "request"
        ? { ...e, request, flows: plan ? { ...e.flows, [at.n]: newKindFlow(plan) } : e.flows, problem: null } : e)));
    } catch (error) {
      const problem = error instanceof StudioError ? error.message : "The change could not be planned. Try again.";
      setEntries((list) => list.map((e) => (e.id === at.id && e.role === "request" ? { ...e, problem } : e)));
    } finally {
      setPlanning(false);
    }
  }

  // a request the engineer approved goes on: each later working stage's plan is sent for approval once, as it arrives
  const onward = useRef(new Set<string>());
  useEffect(() => {
    for (const e of entries) {
      if (e.role !== "request") continue;
      for (const n of approvedOnward(e.request, e.approved, e.flows)) {
        if (onward.current.has(`${e.id}:${n}`)) continue;
        onward.current.add(`${e.id}:${n}`);
        void approve(e.id, n);
      }
    }
  }, [entries]); // eslint-disable-line react-hooks/exhaustive-deps -- each stage once, as the entries change

  /** "Change" on a waiting stage: the next message says what to change in it. */
  function beginChange(id: number, n: number) {
    setChanging({ id, n });
    window.setTimeout(() => composer.current?.focus(), 0);
  }

  /** A stage's plan has ended on the page, every step reported: the request is asked to close the stage and go on, with the joint the
   * plan left. The last report may still be on its way, so a stage found open is asked again a few times. */
  async function closeStage(id: number, n: number) {
    for (let tries = 0; tries < 6; tries += 1) {
      const entry = live.current.entries.find((e) => e.id === id);
      if (!entry || entry.role !== "request") return;
      if (entry.request.state !== "waiting" || currentStage(entry.request)?.n !== n) return;
      if (driving.current.has(id)) return;
      let request: AgentRequest;
      try { request = await jointRequests.advance(apiBaseUrl, entry.request.id, held()); }
      catch { await new Promise((resolve) => window.setTimeout(resolve, 1500)); continue; }
      if (request.state !== "waiting" || currentStage(request)?.n !== n) {
        const now = request;
        if (movesOn(now)) void drive(id, now);
        else setEntries((list) => list.map((e) => (e.id === id && e.role === "request" ? { ...e, request: now } : e)));
        return;
      }
      await new Promise((resolve) => window.setTimeout(resolve, 1500));
    }
  }

  function edit(id: number, said: string) {
    updateFlow(id, (f) => (f.stage === "proposed" ? { ...f, stage: "edited" } : f));
    setInput(said);
    window.setTimeout(() => composer.current?.focus(), 0);
  }

  return (
    <div className="wing-chat repair-chat" data-testid="joint-chat" ref={talk}>
      {entries.length || planning || placing ? (
        <div className="wing-chat-scroll" aria-live="polite" aria-relevant="additions">
          {entries.map((e) => e.role === "user"
            ? <div className="chat-user" key={e.id} data-entry={e.id}>{e.text}</div>
            : e.role === "kept" ? <KeptEntryView key={e.id} kept={e.kept} />
            : (
              <div className="chat-assistant" key={e.id} data-entry={e.id} data-testid="joint-chat-answer" data-kind={e.role === "assistant" ? e.said.kind : e.role}>
                <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
                <div>
                  {e.role === "request" ? (
                    <StageCard request={e.request} problem={e.problem} approved={e.approved} changing={changing?.id === e.id ? changing.n : null} onKeep={() => setChanging(null)}
                      planOf={(stage) => (e.flows[stage.n] ? (
                        <JointPlanCard flow={e.flows[stage.n]} onFlow={(change) => updateFlow(e.id, change, stage.n)} onApprove={() => void approve(e.id, stage.n)}
                          onEdit={() => beginChange(e.id, stage.n)} onPlanAgain={() => void planFor(null, e.request.ask)} onUsual={() => answerHere(e.said)}
                          stage={{ agents: stage.stepAgents, onEnded: () => void closeStage(e.id, stage.n) }} />
                      ) : null)} />
                  ) : e.role === "plan" ? (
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
            placeholder={changing ? `Say what to change in stage ${changing.n}` : "State the joint in words, or ask about it, e.g. “where is the shear stress highest?”"}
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
 * to the joint the plan left, as the page answers a question, and reported; and a check step run on that joint by its solid model. */
function JointPlanCard({ flow, onFlow, onApprove, onEdit, onPlanAgain, onUsual, stage: inStage }: {
  flow: KindFlow;
  onFlow: (update: (flow: KindFlow) => KindFlow) => void;
  onApprove: () => void;
  onEdit: () => void;
  onPlanAgain: () => void;
  onUsual: () => void;
  /** the plan is a stage's (ADR-0191 amendment 11): its steps under their agents' names, and a word to the stage card once every
   * step has ended and been reported, so the request can go on */
  stage?: { agents: Record<number, string>; onEnded: () => void };
}) {
  const { apiBaseUrl, joint, answer, stale, working, setChecked } = useJoint();
  const { plan, stage } = flow;
  const views = useMemo(() => kindViews(plan, { approved: stage === "approved", check: null, answers: flow.answers }), [plan, stage, flow.answers]);

  // each answer, once the description is made and the page has worked the joint the plan left
  const leftNow = flow.left !== null && JSON.stringify(joint) === flow.left;
  useEffect(() => {
    if (stage !== "approved") return;
    for (const step of plan.steps) {
      if (step.tool !== "answer" || flow.answers[step.n] || !readyToAnswer(views, step.n, JOINT_PAGE_RUNS)) continue;
      if (flow.left !== null && !leftNow) {
        onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: { state: "failed", heading: "The joint changed before this was answered", more: [], note: null } } }));
        continue;
      }
      if (!answer || stale || working) continue;
      const question = step.question ?? plan.ask;
      const ended = (said: JointSaid) => onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: { state: said.kind === "answer" ? "done" : "failed",
        heading: said.heading, more: said.lines, note: null } } }));
      const asks = askedOf(question, step.change?.asks); // what the plan's reader said it asks, however it is worded (amendment 15)
      if (asks === "place") { // asked of the engine at that place, on the joint the plan left
        onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: { state: "running", heading: null, more: [], note: null } } }));
        void askAtPlace(apiBaseUrl, joint, question).then(ended);
        continue;
      }
      ended(jointAnswer(asks, answer.report, question));
    }
  }, [stage, plan, views, flow.answers, flow.left, leftNow, answer, stale, working, onFlow, apiBaseUrl, joint]);

  // the check of the hand answer by the solid model (ADR-0231 amendment 4): the page's own run, started once on the joint the plan
  // left, with the width and the Poisson's ratios the plan's step holds; kept with the answers by its step, and reported as it ends
  const checking = useRef(new Set<number>());
  useEffect(() => {
    if (stage !== "approved" || !apiBaseUrl) return;
    for (const step of plan.steps) {
      if (step.tool !== "check" || flow.answers[step.n] || checking.current.has(step.n) || !readyToAnswer(views, step.n)) continue;
      const failed = (heading: string) => onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: { state: "failed", heading, more: [], note: null } } }));
      if (flow.left !== null && !leftNow) { failed("The joint changed before this was checked"); continue; }
      if (!answer || stale || working) continue;
      const ask = readJointCheckAsk(step.change);
      if (!ask) { failed("This check's values could not be read. Ask for the check again."); continue; }
      checking.current.add(step.n);
      onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: { state: "running", heading: null, more: [], note: null } } }));
      void checkJoint(apiBaseUrl, joint, ask).then((check) => {
        const said = jointCheckSaid(check);
        setChecked(check, joint); // the stage draws the solid model and sets the two answers side by side
        onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: { state: check.report.hand_assumptions.agrees ? "done" : "failed", heading: said.heading, more: said.lines, note: null } } }));
      }).catch((error: unknown) => failed(error instanceof StudioError ? error.message : "The check could not be run. Try again in a minute."));
    }
  }, [stage, plan, views, flow.answers, flow.left, leftNow, answer, stale, working, onFlow, apiBaseUrl, joint, setChecked]);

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

  // a stage's plan, once every step has ended and the page has reported its own: the stage card asks for the request's next step
  const closed = useRef(false);
  const onEnded = inStage?.onEnded;
  useEffect(() => {
    if (!onEnded || closed.current || stage !== "approved" || !planCount(views).ended) return;
    if (kindReports("joint", views, flow.reported).length) return;
    closed.current = true;
    onEnded();
  }, [onEnded, stage, views, flow.reported]);

  const reasons = refusalLines(plan.reason);
  return (
    <PlanFrame plan={plan} stage={stage} views={views} problem={flow.problem} reasons={reasons.length ? reasons : undefined} approveLabel="Approve"
      agents={inStage?.agents} inStage={!!inStage} editLabel={inStage ? "Change" : undefined}
      waiting={<PlanWaiting words={waitingWords(plan)} since={flow.since} />}
      onApprove={onApprove} onEdit={onEdit} onPlanAgain={onPlanAgain} onUsual={() => { onFlow((f) => ({ ...f, stage: "edited" })); onUsual(); }}>
      {plan.steps.filter((s) => s.tool === "answer" || s.tool === "check").map((s) => {
        const given = flow.answers[s.n];
        return given && given.state !== "running" ? <PlanAnswerBlock key={s.n} n={s.n} answer={{ ...given, heading: given.heading && keepUnits(given.heading) }} /> : null;
      })}
    </PlanFrame>
  );
}
