"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowUp, Box, Grid3x3, MessagesSquare } from "lucide-react";
import { takeHandoff } from "@/lib/handoff";
import { MAX_MESSAGE, approveJointPlan, askJointPlan, assistantInfo, casesJoint, compareJoint, noPlanner, readJointPlan, StudioError,
  type AssistantInfo, type Plan } from "@/lib/studio-api";
import { approvedOnward, currentStage, jointRequests, movesOn, noStages, type AgentRequest } from "@/lib/agent-requests";
import { lastStopped } from "@/lib/worked-with";
import { StageCard } from "./stage-card";
import { JOINT_OPENED, jointAnswer, jointElsewhere, middleToo, jointHelp, routeJointAsk, type JointQuestion, type JointSaid } from "@/lib/joint-chat";
import { jointNotWorked } from "@/lib/joint-other-case";
import { asksOfNow } from "@/lib/named-case";
import { CHECK_ASK, checkNeeds, formOf, formSaid, JOINT_ASKS, JOINT_BEGIN, jointWorked, NO_JOINT, peaksAtEnd, STATE_IT, stillWorked, type JointForm, type JointWorked } from "@/lib/joint-card";
import { asksFormula } from "@/lib/joint-formula";
import { compareAsked, offersOverlap, OVERLAP_ASK, type JointCompareAsk, type JointCompared } from "@/lib/joint-compare";
import type { JointCased, JointCasesAsk } from "@/lib/joint-cases";
import { HELD_SAID, JOINT_UNIT_LABELS, jointParts, jointSent, type JointTable, type StatedKept } from "@/lib/joint";
import { jointShape, longerAsk, widthOf } from "@/lib/joint-shape";
import { answersGiven, newKindFlow, saidOnce, type KindFlow, type PlanAnswer } from "@/lib/plan-kinds";
import { keptAfter, keptWarning, lastKept } from "@/lib/old-values";
import { showsChat, viewAsked } from "@/lib/work-view";
import { fromMessage, standsAfter } from "@/lib/load-stands";
import { keepUnits } from "@/lib/number-format";
import { tabStorage } from "@/components/studio/project-context";
import { answeredBack, flowBack, flowsBack, askedBack } from "@/lib/kept-plans";
import { KeptEntryView, useKeptTalk, type KeptWordsEntry } from "./conversation";
import { withUsed } from "@/lib/load-taken";
import { JointAnswerCard, type JointCardAnswer } from "./joint-answer-card";
import { factorOpen, type Uncounted } from "@/lib/safety-factor";
import { recordOf, recordOpen, recordSaid, turnsOf, type FactorRecord } from "@/lib/joint-record";
import { FactorRecordShown, flowsWords, flowWords, type Reply } from "./joint-record";
import { cardAnswers } from "@/lib/joint-card";
import { jointCasesView } from "@/lib/joint-cases";
import { jointCompareView } from "@/lib/joint-compare";
import { typedMessage } from "@/lib/message-text";
import { answerWithMiddle, askAtPlace, JointCasesCard, JointCompareCard, JointPlanCard, JointTalkCard } from "./joint-plan";
import { Doing, explained, OldAnswer, StandingWarning } from "./talk-parts";
import { useJoint } from "./joint-context";
import { useJointViews } from "./joint-views";
import { useNewest } from "./use-newest";
import { useTalkView } from "./view-switch";
import { useEarlyWords } from "@/components/use-early-words";

type Entry =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "assistant"; said: JointSaid; /** the factor of safety it was worked with, for the record under it (amendment 50) */ counted?: number | null; /** the joint it was worked on */ on?: JointTable }
  /** the engineer's word that what a message states does not count */
  | { id: number; role: "leftout"; text: string }
  /** a sentence planned by the API (ADR-0184 amendment 2), its card and where it stands; `said` is the message as typed; `talk`, asked in
   * the conversation, where it is worked at once and answered as part of the talk (amendment 31) */
  | { id: number; role: "plan"; said: string; flow: KindFlow; talk?: boolean }
  /** answers given in the conversation with what they were worked with (amendment 31), drawn from that whatever the joint is now */
  | { id: number; role: "card"; answers: JointCardAnswer[]; worked: JointWorked; prose?: PlanAnswer["prose"]; /** what of the messages before it is not counted */ uncounted?: Uncounted; /** what the joint's load was worked out from (`fromMessage`), here and on the two below */ from?: string[] }
  /** one value of the joint compared at several, asked with no value in it and worked here (amendment 32) */
  | { id: number; role: "compared"; compared: JointCompared; uncounted?: Uncounted; from?: string[] }
  /** several joints side by side, asked again of the joint as it is (ADR-0238) */
  | { id: number; role: "cased"; cased: JointCased; uncounted?: Uncounted; from?: string[] }
  /** values asked for by the page itself, for the sentence `ask` the next message completes */
  | { id: number; role: "ask"; ask: string; text: string }
  /** a sentence worked as stages of agents (ADR-0191 amendment 11): the request as the API holds it, each working stage's plan as the
   * page carries it, by the stage's number, and whether the engineer approved it (one approval a request, amendment 8) */
  | { id: number; role: "request"; said: string; request: AgentRequest; flows: Record<number, KindFlow>; problem: string | null; approved: boolean }
  | { id: number; role: "problem"; title: string; text: string }
  /** sizes set on the joint's drawing in CAD, with the joint before and after them (amendment 35) */
  | { id: number; role: "set"; text: string; before: JointTable; after: JointTable }
  | KeptWordsEntry;
/** Every plan of the conversation with where it stands, in the order made, a request's stage by stage. */
const flowsOf = (entries: Entry[]): KindFlow[] => entries.flatMap((e) => (e.role === "plan" ? [e.flow] : e.role === "request" ? Object.values(e.flows) : []));

/** An entry said before, as the talk goes on from it (ADR-0235). */
function entryBack(e: Entry): Entry | null {
  if (e.role === "plan") return { ...e, flow: flowBack(e.flow, "joint") };
  if (e.role === "request") return { ...e, flows: flowsBack(e.flows, "joint") };
  return e.role === "user" || e.role === "assistant" || e.role === "problem" || e.role === "card" || e.role === "compared" || e.role === "cased" || e.role === "ask" || e.role === "set" || e.role === "leftout" ? e : null;
}

/** The question answered last before an entry, every part of it, and what was said: a change stated alone is answered for the question it
 * follows, whole (amendment 36). */
function answeredBefore(entries: Entry[], id: number): JointCardAnswer[] {
  for (const e of entries.slice(0, entries.findIndex((x) => x.id === id)).reverse()) {
    if (e.role === "card" && e.answers.length) return e.answers;
    const given = e.role === "plan" ? answersGiven(e.flow).filter((a) => a.state === "done" && a.asks && a.heading) : [];
    if (given.length) return given.map((a) => ({ said: { kind: "answer", heading: a.heading!, lines: a.more, asks: a.asks as JointQuestion }, form: formOf(a.form), question: a.question ?? "" }));
  }
  return [];
}

/** What was stated up to an entry of the talk, that entry's own message too, and is not counted at `counted` (amendment 50). */
const recordAt = (entries: Entry[], counted: number | null, at = entries.length - 1): FactorRecord => recordOf(turnsOf(entries.slice(0, at + 1)), counted);
/** The words of a reply and the factor it was worked with; null for an entry that gives no load and no stress. */
function replyOf(e: Entry, record: (counted: number | null) => Uncounted): Reply | null {
  const view = (v: { lead: string; second: string | null; rest: string[] }) => [v.lead, v.second ?? "", ...v.rest].join(" ");
  if (e.role === "card") { const counted = e.worked.report.safety?.factor ?? null, words = cardAnswers(e.answers.map((a) => a.said), e.worked.report, record(counted)).map(view).join(" "); return { words, counted, on: { joints: [e.worked.joint], together: HELD_SAID.test(words) } }; }
  if (e.role === "compared") { const counted = e.compared.joint.safety?.factor ?? null; return { words: view(jointCompareView(e.compared, record(counted))), counted, on: { joints: [e.compared.joint], varied: [e.compared.comparison] } }; }
  if (e.role === "cased") { const counted = e.cased.joint.safety?.factor ?? null; return { words: view(jointCasesView(e.cased, record(counted))), counted, on: { joints: [e.cased.joint, ...e.cased.found.cases.map((c) => c.joint)], varied: e.cased.found.against ? [e.cased.found.against] : [] } }; }
  if (e.role === "assistant") return e.said.kind === "answer" && e.counted !== undefined ? { words: [e.said.heading, ...e.said.lines].join(" "), counted: e.counted, on: { joints: [e.on], together: HELD_SAID.test(e.said.lines.join(" ")) } } : null;
  if (e.role === "plan") return flowWords(e.flow);
  return e.role === "request" ? flowsWords(Object.values(e.flows)) : null;
}

/** Whether the page shows its conversation now, as its address says. */
const talking = (): boolean => typeof window !== "undefined" && showsChat(window.location.search);

/** The joint's chat (ADR-0184 amendment 2), under the answer in words: where a model reads, a sentence that states the joint or changes
 * it is planned by the API with the joint the page holds and shown on the plan's card, approved once; the joint the approval leaves
 * becomes the page's. A question of the result is answered from the engine's answer the page holds. With no model, what cannot be read
 * here is said plainly. Beside the model nothing changes until Approve; in the conversation asking is the approval, and each answer is given
 * there with its drawing, its graph and its working (amendment 31). */
export function JointChat() {
  const { apiBaseUrl, here, joint, empty, opened, answer, stale, working, checkedWidth, stands: loadStands, replace, restart, uncounted, setUncounted, setStated, setUnchanged, setInCad, saidFromCad } = useJoint();
  const show = useJointViews();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const [model, setModel] = useState<AssistantInfo | null>(null);
  const [modelKnown, setModelKnown] = useState(!apiBaseUrl);
  const [planning, setPlanning] = useState(false);
  const [placing, setPlacing] = useState<string | null>(null); // what is being asked of the engine or of our pages, for a question answered here
  const next = useRef(1);
  const composer = useRef<HTMLTextAreaElement>(null);
  useEarlyWords(composer, setInput);
  const plannerOff = useRef(false); // no planner here, or the day's plans are used: messages are read by the page's patterns
  const planAsking = useRef<string | null>(null); // the sentence a plan's question back belongs to
  const stagesOff = useRef(false); // requests are not worked as stages here: a sentence is planned as before
  const driving = useRef(new Set<number>()); // the requests the page is asking the next step of
  // the waiting stage the next message changes (ADR-0191 amendment 7): its request's entry and the stage's number
  const [changing, setChanging] = useState<{ id: number; n: number } | null>(null);
  const live = useRef({ entries, joint, answer, uncounted, loadStands });
  live.current = { entries, joint, answer, uncounted, loadStands };
  /** What an answer given now does not count: what the plans left, and what the talk states besides, `message` too where the page itself answers it. */
  const openNow = (message?: string, held: JointTable = live.current.joint): Uncounted => { const { entries: now } = live.current;
    const with_ = message === undefined ? now : [...now.filter((e, k) => k < now.length - 1 || e.role !== "user" || e.text !== message), { id: -1, role: "user" as const, text: message }, { id: -2, role: "assistant" as const, said: { kind: "answer" as const, heading: "", lines: [] } }];
    return recordOpen(recordAt(with_, held.safety?.factor ?? null), live.current.uncounted); };
  /** What the load of a joint a card is given for was worked out from, as the conversation holds it now. */
  const stoodOn = (of: JointTable) => fromMessage([], live.current.loadStands, of, jointParts(of));
  const [due, setDue] = useState<{ question: string; asks?: JointQuestion; form: JointForm }[] | null>(null); // answered on the joint as it is, once it is worked
  const stopped = lastStopped(entries);
  useEffect(() => { setUnchanged(stopped === null ? null : live.current.joint); }, [stopped, setUnchanged]);
  const onTalk = useTalkView();
  // the page beside the talk says the same of the factors stated in it: kept with the joint, as it is shown where the talk is not
  const nowRecord = recordAt(entries, joint.safety?.factor ?? null), nowStated = nowRecord.length ? JSON.stringify({ lines: recordSaid(nowRecord), open: nowRecord.some((item) => item.open) }) : "";
  useEffect(() => { if (opened && entries.length) setStated(nowStated ? JSON.parse(nowStated) as StatedKept : null); }, [nowStated, opened, entries.length, setStated]);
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
    const lastSaid = live.current.entries.at(-1);
    planAsking.current = lastSaid?.role === "ask" ? lastSaid.ask : askedBack(live.current.entries);
    for (const e of live.current.entries) if (e.role === "request" && movesOn(e.request)) void drive(e.id, e.request);
  }, [opened]); // eslint-disable-line react-hooks/exhaustive-deps
  /** the joint the page holds now, as it goes with every call of a request */
  const held = () => ({ joint: jointSent(live.current.joint) });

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
      setEntries((list) => [...list, { id: asked, role: "user", text: setUp }, { id: opened, role: "assistant", said: empty ? { ...JOINT_OPENED, lines: STATE_IT } : JOINT_OPENED }]);
    }
    if (prompt) send(prompt);
  }, [modelKnown, opened]); // eslint-disable-line react-hooks/exhaustive-deps

  // a message sent before the page has read its conversation goes as soon as it has
  const [early, setHeld] = useState(false);
  useEffect(() => { if (early && modelKnown && opened) { setHeld(false); send(); } }, [early, modelKnown, opened]); // eslint-disable-line react-hooks/exhaustive-deps

  function send(typed?: string) {
    const message = typedMessage(typed ?? input);
    if (!message) return;
    if (!modelKnown || !opened) { setInput(message); setHeld(true); return; } // stays in the box until the page can take it
    if (typed === undefined) setInput("");
    const view = empty ? null : viewAsked(message);
    if (view) { setEntries((list) => [...list, { id: nextId(), role: "user", text: message }]); show(view); return; }
    if (changing) { void changeFor(message, changing); return; }
    const planner = !!apiBaseUrl && !!model?.proposes && !plannerOff.current;
    const asking = planAsking.current; // a plan's question back is answered by this message
    planAsking.current = null;
    if (planner && asking) { void planFor(message, answeredBack(asking, live.current.entries, message)); return; }
    if (askedToCompare(message)) return;
    const ask = routeJointAsk(message, planner);
    if (ask.route === "joint-plan") { void planFor(message, message); return; }
    answerHere(message);
  }

  /** A question of how long or how thick something should be that names no value: the joint is worked at values about its own, with no
   * plan to make. Nothing the page holds changes. */
  function askedToCompare(message: string): boolean {
    const ask = asksFormula(message) ? null : compareAsked(message, empty ? null : live.current.joint);
    if (!ask) return false;
    setEntries((list) => [...list, { id: nextId(), role: "user", text: message }, ...(empty ? [{ id: nextId(), role: "assistant" as const, said: NO_JOINT }] : [])]);
    const held = live.current.answer, elsewhere = held && !empty ? jointElsewhere(undefined, held.joint, message, true) : null; // compared for another joint than this one (amendment 55)
    if (elsewhere) setEntries((list) => [...list, { id: nextId(), role: "assistant", said: elsewhere }]);
    else if (!empty) compare(ask, message);
    return true;
  }
  function compare(ask: JointCompareAsk | JointCasesAsk, message?: string) {
    const cases = "cases" in ask, on = live.current.joint, from = stoodOn(on); // the joint compared, which may be changed on the page while it is worked
    setPlacing(cases ? "Working each joint" : "Working the joint at each value");
    void (cases ? casesJoint(apiBaseUrl, on, ask).then((cased): Entry => ({ id: nextId(), role: "cased", cased, uncounted: openNow(message, on), from }))
      : compareJoint(apiBaseUrl, on, ask).then((compared): Entry => ({ id: nextId(), role: "compared", compared, uncounted: openNow(message, on), from })))
      .catch((error: unknown): Entry => ({ id: nextId(), role: "problem", title: "Not compared", text: error instanceof StudioError ? error.message : "The comparison could not be worked. Try again." }))
      .then((entry) => { setPlacing(null); setEntries((list) => [...list, entry]); });
  }

  /** A message answered by the page's own patterns; a question at a place, by the engine at that place. */
  function answerHere(message: string) {
    const ask = routeJointAsk(message, false);
    // the joint every answer here is of: the one last worked, never the one on the page, which may hold a change that was not (amendment 61)
    const held = live.current.answer, of = held?.joint ?? live.current.joint, onPage = () => stillWorked({ joint: of }, live.current.joint);
    const solvedFor = (said: JointSaid) => withUsed(said, of, held?.report ?? null, stoodOn(of), onPage()); // with every value it was worked with (amendment 49)
    if ((ask.route === "joint-place" || ask.route === "joint-answer") && held && !empty && !onPage() && asksOfNow(message)) { // "does it hold now?" asks of the change
      setEntries((list) => [...list, { id: nextId(), role: "user", text: message }, { id: nextId(), role: "assistant", said: jointNotWorked(of) }]);
      return;
    }
    const uncounted = openNow(message, of), counted = of.safety?.factor ?? null; // the record is held against the factor of the joint answered of (amendment 50)
    const elsewhere = ask.route === "joint-place" && !empty ? jointElsewhere(ask.asks, of, message) : null; // a place on another joint (amendment 55)
    if (elsewhere) { setEntries((list) => [...list, { id: nextId(), role: "user", text: message }, { id: nextId(), role: "assistant", said: elsewhere }]); return; }
    if (ask.route === "joint-place" && !empty) {
      setEntries((list) => [...list, { id: nextId(), role: "user", text: message }]);
      setPlacing("Working the joint out at that place");
      void askAtPlace(apiBaseUrl, of, message, uncounted).then((said) => {
        setPlacing(null);
        setEntries((list) => [...list, talking() && said.kind === "answer" && held ? { id: nextId(), role: "card", answers: [{ said, form: "number", question: message }], worked: jointWorked(held), uncounted, from: stoodOn(held.joint) } : { id: nextId(), role: "assistant", said: solvedFor(said), counted, on: of }]);
      });
      return;
    }
    const said: JointSaid = ask.route !== "joint-help" && !held && empty ? NO_JOINT
      : ask.route === "joint-answer" ? jointAnswer(ask.asks, held ? held.report : null, message, uncounted, held?.joint) : jointHelp(plannerOff.current && !!apiBaseUrl && !!model?.proposes);
    if (talking() && said.kind === "answer" && held && !stale) {
      const form = formSaid(message), answers = [{ said, form, question: message }], worked = jointWorked(held), from = stoodOn(held.joint);
      setEntries((list) => [...list, { id: nextId(), role: "user", text: message }]);
      const card = (prose: PlanAnswer["prose"]) => setEntries((list) => [...list, { id: nextId(), role: "card", answers, worked, prose, uncounted, from }]);
      if (ask.route === "joint-answer" && middleToo(ask.asks, message)) {
        setPlacing("Working the joint out at its middle");
        void answerWithMiddle(apiBaseUrl, of, said, ask.asks, message).then((both) => {
          setPlacing(null);
          setEntries((list) => [...list, { id: nextId(), role: "card", answers: [{ said: both, form, question: message }], worked, prose: null, uncounted, from }]);
        });
        return;
      }
      if (form !== "explanation") { card(null); return; }
      setPlacing("Finding why");
      void explained(apiBaseUrl, message).then((prose) => { setPlacing(null); card(prose); });
      return;
    }
    setEntries((list) => [...list, { id: nextId(), role: "user", text: message }, { id: nextId(), role: "assistant", said: held ? solvedFor(said) : said, ...(held ? { counted, on: of } : {}) }]);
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
    // orchestrator does not list is planned as before. In the conversation it is planned at once: a joint has one agent, so a list adds a call
    const talk = talking();
    if (!talk && model?.stages === true && !stagesOff.current) {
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
    setEntries((list) => [...list, { id: nextId(), role: "plan", said: said ?? ask, flow: newKindFlow(plan), ...(talk ? { talk } : {}) }]);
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
    const before = live.current.joint, standing = live.current.loadStands;
    try {
      const approval = await approveJointPlan(apiBaseUrl, plan.id, before, plan.base);
      const left = approval.report ? approval.joint : before; // none in values: the plan only wrote a formula, and the page's table stays as empty as it is
      const open = factorOpen(plan.unread, plan.steps, live.current.uncounted, before.safety?.factor); // a factor named and not taken stays open until one is stated (amendment 50)
      const settledFlow = (f: KindFlow): KindFlow => ({ ...f, stage: "approved", before, left: JSON.stringify(left) });
      const after = live.current.entries.map((e): Entry => (e.id !== id ? e : e.role === "plan" ? { ...e, flow: settledFlow(e.flow) } : e.role === "request" && stageN !== undefined ? { ...e, flows: { ...e.flows, [stageN]: settledFlow(e.flows[stageN]) } } : e));
      const told = recordOpen(recordAt(after, left.safety?.factor ?? null, after.findIndex((e) => e.id === id)), open);
      const now = approval.report ? standsAfter(standing, before, plan.steps, left) : standing;
      replace(left, now);
      setUncounted(open);
      updateFlow(id, (f) => ({ ...f, stage: "approved", before, plan: approval.plan, uncounted: told, left: JSON.stringify(left), stoodOn: standing, from: fromMessage(plan.steps.map((s) => s.line), now, left, jointParts(left)), kept: keptAfter(before, left, plan.steps, lastKept(flowsOf(live.current.entries))), own: approval.report && jointWorked({ joint: left, report: approval.report, engine_version: "" }) }));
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

  // asked in the conversation, a plan is worked as it arrives: asking is the approval (amendment 31)
  const begun = useRef(new Set<number>());
  useEffect(() => {
    for (const e of entries) {
      if (e.role !== "plan" || !e.talk || e.flow.stage !== "proposed" || e.flow.plan.state !== "proposed" || e.flow.problem || begun.current.has(e.id)) continue;
      begun.current.add(e.id);
      void approve(e.id);
    }
  }, [entries]); // eslint-disable-line react-hooks/exhaustive-deps -- each plan once, as it arrives

  // questions answered again on the joint as it is now, once the engine has worked it
  useEffect(() => {
    if (!due || !answer || stale || working) return;
    setDue(null);
    const uncounted = openNow();
    void Promise.all(due.map(async (d): Promise<JointCardAnswer> => ({ form: d.form, question: d.question,
      said: d.asks === "place" ? await askAtPlace(apiBaseUrl, answer.joint, d.question, uncounted) : await answerWithMiddle(apiBaseUrl, answer.joint, jointAnswer(d.asks, answer.report, d.question, uncounted), d.asks, d.question) }))).then((answers) =>
      setEntries((list) => [...list, { id: nextId(), role: "card", answers: saidOnce(answers, (a) => a.said.heading), worked: jointWorked(answer), uncounted, from: stoodOn(answer.joint) }]));
  }, [due, answer, stale, working, apiBaseUrl]); // eslint-disable-line react-hooks/exhaustive-deps
  const again = (answers: JointCardAnswer[]) => setDue(answers.map((a) => ({ question: a.question, asks: a.said.asks, form: a.form })));

  // sizes set in CAD are said here, and the question answered last is answered again, every part of it, on the joint they leave (amendments 35 and 36)
  useEffect(() => {
    if (!setInCad || !opened) return;
    const { entries: now, joint: after } = live.current, before = answeredBefore([...now, { id: -1, role: "ask", ask: "", text: "" }], -1);
    setEntries((list) => [...list, { id: nextId(), role: "set", text: setInCad.text, before: setInCad.before, after }]);
    if (before.length) again(before.map((a) => (a.form === "explanation" ? { ...a, form: "number" } : a)));
    else setDue([{ question: "", asks: "whole", form: "number" }]);
    saidFromCad();
  }, [setInCad, opened]); // eslint-disable-line react-hooks/exhaustive-deps

  /** "Leave it out": what a message states does not count, on the engineer's word. The question answered last is answered again without it. */
  function leaveOut(message: string) {
    const now: Entry[] = [...live.current.entries, { id: nextId(), role: "leftout", text: message }], before = answeredBefore([...now, { id: -1, role: "ask", ask: "", text: "" }], -1);
    if (uncounted !== false && uncounted !== "value" && !recordAt(now, live.current.joint.safety?.factor ?? null).some((item) => item.open)) setUncounted(uncounted === "both" ? "value" : false);
    setEntries(now);
    again(before.length ? before.map((a) => (a.form === "explanation" ? { ...a, form: "number" } : a)) : [{ said: { kind: "answer", heading: "", lines: [], asks: "whole" }, form: "number", question: "" }]);
  }

  /** "Start from the example": the example's values, answered whole. */
  function fromExample() {
    restart();
    setDue([{ question: "", asks: "whole", form: "number" }]);
  }

  /** "Check with a 3D model": the values it needs besides are asked for here, and the plan is made with the engineer's answer. */
  function askCheck() {
    planAsking.current = CHECK_ASK;
    setEntries((list) => [...list, { id: nextId(), role: "user", text: "Check with a 3D model" }, { id: nextId(), role: "ask", ask: CHECK_ASK, text: checkNeeds(live.current.joint) }]);
    window.setTimeout(() => composer.current?.focus(), 0);
  }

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

  // beside the drawing in CAD: what it is drawn from, never kept as something said
  const wide = widthOf(joint, checkedWidth);
  const drawn = here === "cad" && !onTalk && jointShape(joint, wide.value) ? `Drawn from the values in this conversation.${wide.given ? "" : ` The width isn't given, so it's drawn ${wide.value} ${JOINT_UNIT_LABELS[joint.units].length} wide.`}` : null;
  // the engineer's newest message at the top of the talk, with its answer under it as it comes
  // a change made in CAD, or the drawing just opened, is brought into view the same way
  const isAsk = (e: Entry) => e.role === "user" || e.role === "set", asked = entries.filter(isAsk).length, shownAt = useRef(-1);
  if (drawn && shownAt.current < 0 && opened) shownAt.current = asked;
  const arrived = !!drawn && shownAt.current === asked;
  const newest = useNewest(asked, `${entries.length} ${planning} ${placing} ${entries.map((e) => (e.role === "plan" ? `${e.flow.stage}${Object.values(e.flow.answers).map((a) => a.state)}` : "")).join()}`, arrived ? "end" : "start");
  const beside = here === "cad" && !onTalk, longer = longerAsk(joint);
  const newestAsk = entries.findLastIndex(isAsk);
  // what can be asked next of the answer that stands: a check by a 3D model, where a model reads the values it needs, and why
  const last = entries.at(-1), lastAnswers = last?.role === "card" ? last.answers.map((a) => a.said.asks) : last?.role === "plan" && last.talk ? answersGiven(last.flow).filter((a) => a.state === "done").map((a) => a.asks) : [];
  const lastWorked = last?.role === "card" ? last.worked : last?.role === "plan" ? last.flow.worked : null;
  const lastCompared = last?.role === "compared" ? last.compared : last?.role === "plan" && last.talk ? Object.values(last.flow.answers).findLast((a) => a.compared)?.compared ?? null : null;
  const alike = !!lastCompared && JSON.stringify(lastCompared.joint) === JSON.stringify(joint);
  const stands = alike || !!lastWorked && lastAnswers.length > 0 && stillWorked(lastWorked, joint), reads = !!model?.proposes && !plannerOff.current;
  const next3d = stands && reads && !joint.doubler && joint.applied?.shear === undefined && !joint.temperature && !Object.values(last?.role === "plan" ? last.flow.answers : {}).some((a) => a.beside);
  const nextLong = stands && !lastCompared?.ask.path.endsWith(".length") && offersOverlap(joint);
  const nextWhy = stands && reads && lastAnswers.some((a) => a === "peak" || a === "whole") && !!lastWorked && peaksAtEnd(lastWorked) && !(last?.role === "card" && last.answers.some((a) => a.form === "explanation")) && !(last?.role === "plan" && Object.values(last.flow.answers).some((a) => a.form === "explanation"));
  return (
    <div className="wing-chat repair-chat" data-testid="joint-chat" ref={talk}>
      {entries.length || planning || placing ? (
        <div className="wing-chat-scroll" aria-live="polite" aria-relevant="additions">
          {entries.map((e, k) => e.role === "user"
            ? <div className="chat-user" key={e.id} ref={k === newestAsk && !arrived ? newest : undefined} data-entry={e.id}>{e.text}</div>
            : e.role === "kept" ? <KeptEntryView key={e.id} kept={e.kept} />
            : (
              <div className="chat-assistant" key={e.id} data-entry={e.id} data-testid="joint-chat-answer" data-kind={e.role === "assistant" ? e.said.kind : e.role}>
                <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
                <div>
                  {e.role === "leftout" ? <div className="chat-act" data-testid="joint-left-out"><span>Left out, as you said: “{e.text}”</span></div>
                  : e.role === "card" ? (
                    <JointAnswerCard from={e.from ?? []} uncounted={e.uncounted} worked={e.worked} answers={e.answers} prose={e.prose} old={stillWorked(e.worked, joint) ? undefined : <OldAnswer what="joint" onAgain={() => again(e.answers)} />} />
                  ) : e.role === "compared" ? (
                    <JointCompareCard from={e.from ?? []} uncounted={e.uncounted} compared={e.compared} onAgain={(ask) => compare(ask)} />
                  ) : e.role === "cased" ? (
                    <JointCasesCard from={e.from ?? []} uncounted={e.uncounted} cased={e.cased} onAgain={(ask) => compare(ask)} />
                  ) : e.role === "set" ? (
                    <div className="chat-act" ref={k === newestAsk && !arrived ? newest : undefined} data-testid="joint-set-in-cad"><Box size={14} aria-hidden="true" /> <span>{keepUnits(e.text)}{JSON.stringify(joint) === JSON.stringify(e.after)
                      ? <> <button type="button" className="ac-link" onClick={() => replace(e.before)} data-testid="joint-set-undo">Undo</button></> : null}</span></div>
                  ) : e.role === "ask" ? (
                    <div className="ac-ask"><p data-testid="plan-question">{keepUnits(e.text)}</p></div>
                  ) : e.role === "plan" && e.talk ? (
                    <JointTalkCard flow={e.flow} last={answeredBefore(entries, e.id)} onFlow={(change) => updateFlow(e.id, change)} onApprove={() => void approve(e.id)} onEdit={() => edit(e.id, e.flow.plan.ask)}
                      onPlanAgain={() => void planFor(null, e.flow.plan.ask)} onUsual={() => answerHere(e.said)} onUndo={() => { if (e.flow.before) replace(e.flow.before, e.flow.stoodOn); }} onAgain={again} onCompare={(ask) => compare(ask)} />
                  ) : e.role === "request" ? (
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
                    <><h4 data-testid="joint-chat-heading">{keepUnits(e.said.heading)}</h4>{e.said.lines.map((line) => <p key={line}>{keepUnits(line)}</p>)}
                      {empty && (e.said.kind === "opened" || e.said.heading === NO_JOINT.heading) ? <p><button type="button" className="ac-link" onClick={fromExample} data-testid="joint-example-chat">Start from an example</button></p> : null}</>
                  )}
                  {(() => { const reply = replyOf(e, (counted) => recordOpen(recordAt(entries, counted, k), "uncounted" in e ? e.uncounted : false));
                    return reply ? <FactorRecordShown record={recordAt(entries, reply.counted, k)} {...reply} onLeaveOut={k === entries.length - 1 ? leaveOut : undefined} /> : null; })()}
                </div>
              </div>
            ))}
          {planning ? (
            <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
              <div>{talking() ? <Doing what="joint" done={[]} now="Reading your message" /> : <p className="chat-typing" data-testid="chat-planning">Planning the steps…</p>}</div></div>
          ) : null}
          {drawn ? <div className="chat-act" ref={arrived ? newest : undefined} data-testid="joint-opened-in-cad"><Box size={14} aria-hidden="true" /> <span>{drawn}</span></div> : null}
          {placing ? (
            <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
              <div><p className="chat-typing" data-testid="joint-chat-placing">{placing}…</p></div></div>
          ) : null}
        </div>
      ) : empty && opened ? (
        <div className="wing-chat-scroll ac-start" data-testid="joint-chat-start"><h2>State a bonded joint</h2>{STATE_IT.map((line) => <p key={line}>{line}</p>)}
          <p><button type="button" className="ac-link" onClick={fromExample} data-testid="joint-example-chat">Start from an example</button></p></div>
      ) : answer && !empty ? (
        <div className="wing-chat-scroll ac-start" data-testid="joint-chat-begin"><h2>Ask, or say what to change</h2><p>{JOINT_BEGIN}</p>
          <div className="ac-next">{[JOINT_ASKS, ...(offersOverlap(joint) ? [OVERLAP_ASK] : [])].map((ask) => <button key={ask} type="button" onClick={() => send(ask)}>{ask}</button>)}</div></div>
      ) : null}
      <div className="chat-foot">
        <StandingWarning lines={keptWarning(lastKept(flowsOf(entries)), joint)} />
        {next3d || nextWhy || nextLong ? (
          <div className="ac-next" data-testid="joint-next">
            {next3d ? <button type="button" className="ac-next-first" onClick={askCheck} data-testid="joint-next-check"><Grid3x3 size={15} aria-hidden="true" /> Check with a 3D model</button> : null}
            {onTalk || here === "fea" ? <button type="button" onClick={() => show("cad")} data-testid="joint-next-cad"><Box size={15} aria-hidden="true" /> Show it in CAD</button> : null}
            {onTalk ? <button type="button" onClick={() => show("fea")} data-testid="joint-next-fea">Show it in FEA</button> : null}
            {beside && longer ? <button type="button" onClick={() => send(longer)} data-testid="joint-next-longer">{longer}</button> : null}
            {nextWhy && !beside ? <button type="button" onClick={() => send("Why is the shear stress highest at the ends of the bond?")} data-testid="joint-next-why">Why is it highest at the ends?</button> : null}
            {nextLong && !beside ? <button type="button" onClick={() => send(OVERLAP_ASK)} data-testid="joint-next-overlap">{OVERLAP_ASK}</button> : null}
          </div>
        ) : null}
        <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <textarea ref={composer} aria-label="Message the joint assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
            placeholder={changing ? `Say what to change in stage ${changing.n}` : empty ? "State the joint, or ask" : "Ask, or say what to change"}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
          <div className="composer-footer">
            <span className="chat-note">{onTalk ? "Every number is worked by our solver" : "Nothing changes until you tap Approve"}</span>
            <button className="send-button" type="submit" disabled={!input.trim()} aria-label="Send message"><ArrowUp size={18} /></button>
          </div>
        </form>
      </div>
    </div>
  );
}
