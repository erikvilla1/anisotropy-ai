"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { takeHandoff } from "@/lib/handoff";
import { tabStorage } from "@/components/studio/project-context";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowUp, Grid3x3, MessagesSquare } from "lucide-react";
import { MAX_MESSAGE, approveRepairPlan, askRepairPlan, assistantInfo, noPlanner, previewRepairChange, readRepairPlan, repairReferences, StudioError, suggestRepairChange, searchRepairDesigns,
  sweepRepair, type AssistantInfo, type Plan, type ReferenceSection } from "@/lib/studio-api";
import { advanceRepairRequest, approvedOnward, askRepairRequest, changeRepairStage, currentStage, movesOn, noStages, readRepairRequest, type AgentRequest } from "@/lib/agent-requests";
import { lastStopped } from "@/lib/worked-with";
import { repairSuggestionLines, repairSuggestionPreview, type RepairSuggestion } from "@/lib/repair-suggestion";
import { repairFoundPreview, repairSearchLines, type RepairFound, type RepairSearch } from "@/lib/design-search";
import { checksToWarn, readOwnChecks } from "@/lib/agent-checks";
import {
  previewPlace, previewRows, readRepairAsk, repairAnswer, repairElsewhere, sweepTold, routeRepairAsk, subjectAnswer,
  type RepairAsk, type RepairChange, type RepairChangePreview, type RepairHeld, type RepairMark, type RepairSaid, type RepairSubject, type RepairSuggest, type RepairSweepAnswer, type RepairTopic,
} from "@/lib/repair-chat";
import { askUnsure, factorReply, factorUnsure, recordOf, saidFactor, saysNotFactor, settledAsk, statedFactors, withFactorSaid, type FactorSaid } from "@/lib/repair-safety";
import { readable } from "@/lib/factor-words";
import { factorAsked, loadKept, messagesOf, planAsksFactor, repliedTo } from "@/lib/repair-factor";
import { RunNote, withFactorWorked } from "./repair-run-factor";
import { notAtAsked } from "@/lib/repair-level";
import { beforeSaid, isCard, NO_REPAIR, questionAnswered, REPAIR_ASKS, REPAIR_BEGIN, repairWorked, SLICE_ASK, sliceNeeds, STATE_REPAIR, whyThere, withStated, type RepairCardAnswer, type RepairForm, type RepairWorked } from "@/lib/repair-card";
import { formOf, formSaid } from "@/lib/joint-card";
import { showModel, showsChat } from "@/lib/work-view";
import { pointsAtPick } from "@/lib/ask-words";
import { answersGiven, newKindFlow, repairRuns, saidOnce, type KindFlow, type PlanAnswer } from "@/lib/plan-kinds";
import { goneAfter, goneWarning, keptAfter, keptWarning, lastGone, lastKept } from "@/lib/old-values";
import { planCase } from "@/lib/plan-steps";
import { bondWords, CARRIES_IS_NOT_THE_STRENGTH, inSentence, kindOf, LET_GO_IS_NOT_THE_STRENGTH, NOT_THE_STRENGTH, PLIES_NO_ANSWER, pliesProgress, pliesWords, repairEmpty, sameRepair, sliceWords,
  pliesNotChecked, unitsOf, valueAt, type RepairDescription, type RepairReport } from "@/lib/repair";
import { repairSolvedFor } from "@/lib/repair-other-case";
import { bannedIn, sectionProse as prose } from "@/lib/studio-copy";
import { REPAIR_HREF, SCARF_HREF } from "@/lib/workspaces";
import { CLOSED_BEFORE_YES, putRepairHandoff, readsAsRepair, takeRepairHandoff, wholeStatement, type RepairConfirmed } from "@/lib/repair-reading";
import { AnswerSteps, AnswerTaps, ChatSubject, Figured } from "./answer-steps";
import { keepUnits } from "@/lib/number-format";
import { AnswerWorking } from "./answer-working";
import { flowBack, flowsBack, askedBack } from "@/lib/kept-plans";
import { typedMessage } from "@/lib/message-text";
import { KeptEntryView, useConversation, useKeptTalk, type KeptWordsEntry } from "./conversation";
import { useModelMarks } from "./model-mark";
import { heldOf, pliesUnderWay, useRepair } from "./repair-context";
import { RepairAnswerCard, SliceCard } from "./repair-answer-card";
import { RepairAnswers, RepairReading } from "./repair-reading";
import { Explained, RepairPlanCard, RepairTalkCard } from "./repair-plan";
import { StageCard } from "./stage-card";
import { STEPS_ASK } from "@/lib/repair-compare";
import { Outcome, Sweep, type Worked } from "./repair-sweep";
import { Doing, explained, OldAnswer, StandingWarning } from "./talk-parts";
import { useNewest } from "./use-newest";
import { useTalkView } from "./view-switch";
import { openPanel, showPanel } from "./panels/step-panel";
import { useEarlyWords } from "@/components/use-early-words";

const PANEL_TITLES: Record<string, string> = {
  "repair-laminate": "Laminate", "repair-damage": "the steps", "repair-patch": "Patch", "repair-cover": "Cover plies", "repair-adhesive": "Adhesive", "repair-loads": "Panel and load",
  "repair-solve": "Solve", "repair-report": "Report and shape",
};

type Entry =
  | { id: number; role: "user"; text: string; loadSet?: boolean; loadAt?: { load: string; unit: string } }
  | {
    id: number; role: "assistant"; message: string; said: RepairSaid;
    /** a change or a sweep: the repair it was worked on, the API's answer, and what the engineer did with it */
    from?: RepairDescription; preview?: RepairChangePreview; sweep?: RepairSweepAnswer; outcome?: "applied" | "dismissed" | "undone";
    /** one change to try (ADR-0165 amendment 1): the API's answer; its pick is `preview` */
    suggestion?: RepairSuggestion;
    /** a search of many repairs (ADR-0209): the API's answer and the rank of the repair shown as `preview` */
    search?: RepairSearch; picked?: number;
    /** that a card's numbers are of the load stated, where the question or the talk before it names another (ADR-0136 amendment 15) */
    notAt?: string | null;
    /** the sections of our pages the question's words find, once the API answers */
    references?: ReferenceSection[];
    /** a solve, or a run of the bond, started from the chat has ended */
    solved?: boolean;
    problem?: string; waiting?: boolean;
  }
  /** a sentence planned by the API (ADR-0144, step 5), its card and where it stands; `said` is the message as typed; `talk`, asked in the
   * conversation, where it is worked at once and answered as part of the talk (ADR-0136 amendment 10) */
  | { id: number; role: "plan"; said: string; flow: KindFlow; talk?: boolean }
  /** answers given in the conversation with what they were worked with (amendment 10), drawn from that whatever the repair is now; `read`,
   * the change it follows, `was`, the repair before it, for Undo, and `change`, what the message was read as */
  | { id: number; role: "card"; answers: RepairCardAnswer[]; worked: RepairWorked; prose?: PlanAnswer["prose"]; read?: string[]; was?: RepairDescription; change?: RepairChange }
  /** a question our own pages answer, with no value of this repair in it */
  | { id: number; role: "explained"; question: string; prose: NonNullable<PlanAnswer["prose"]> }
  /** values asked for by the page itself, for the sentence `ask` the next message completes */
  | { id: number; role: "ask"; ask: string; text: string }
  /** a sentence worked as stages of agents (ADR-0191 amendment 10): the request as the API holds it, each working stage's plan as the
   * page carries it, by the stage's number, and whether the engineer approved it (one approval a request, amendment 8) */
  | { id: number; role: "request"; said: string; request: AgentRequest; flows: Record<number, KindFlow>; problem: string | null; approved: boolean;
    /** what the engineer said to change in its stages, sent after the request itself */ changes?: string[] }
  /** a whole repair in one message, on its card until the yes (ADR-0254); then its answers, with the repair they are of */
  | { id: number; role: "reading"; statement: string; user: number }
  | { id: number; role: "confirmed"; done: RepairConfirmed }
  /** a plan that could not be made, in the page's words */
  | { id: number; role: "problem"; title: string; text: string }
  | KeptWordsEntry;
/** Every plan of the conversation with where it stands, in the order made, a request's stage by stage. */
const flowsOf = (entries: Entry[]): KindFlow[] => entries.flatMap((e) => (e.role === "plan" ? [e.flow] : e.role === "request" ? Object.values(e.flows) : []));
type Said = Extract<Entry, { role: "assistant" }>;

const CUT_SHORT = "The page was closed before this was worked. Ask it again.";
/** An entry said before, as the talk goes on from it (ADR-0235): what was still being worked is over, and a run it started is said from
 * the repair as it stands. */
function entryBack(e: Entry): Entry | null {
  if (e.role === "plan") return { ...e, flow: flowBack(e.flow, "repair") };
  if (e.role === "request") return { ...e, flows: flowsBack(e.flows, "repair") };
  if (e.role === "assistant") {
    const ran = e.said.kind === "solve" || e.said.kind === "bond" || e.said.kind === "plies";
    return { ...e, ...(ran ? { solved: true } : {}), ...(e.waiting ? { waiting: false, ...(e.said.kind === "reference" ? {} : { problem: CUT_SHORT }) } : {}) };
  }
  if (e.role === "reading") return { id: e.id, role: "problem", ...CLOSED_BEFORE_YES };
  return e.role === "user" || e.role === "confirmed" || e.role === "problem" || e.role === "card" || e.role === "explained" || e.role === "ask" ? e : null;
}

/** The question answered last before an entry, or last of all, every part of it: a change stated alone is answered for the question it
 * follows, whole (ADR-0184 amendment 36). */
function answeredBefore(entries: Entry[], id?: number): RepairCardAnswer[] {
  for (const e of (id === undefined ? [...entries] : entries.slice(0, entries.findIndex((x) => x.id === id))).reverse()) {
    if (e.role === "card" && e.answers.length) return e.answers;
    const given = e.role === "plan" ? answersGiven(e.flow).filter((a) => a.state === "done" && a.asks && a.heading) : [];
    if (given.length) return given.map((a) => ({ heading: a.heading!, lines: a.more, asks: a.asks as RepairTopic, form: formOf(a.form), question: a.question ?? "", ...(a.counted ? { counted: true } : {}) }));
  }
  return [];
}

/** The questions a factor of safety stated on its own answers again: those the page asked it for, else those answered last. */
function questionsBefore(entries: Entry[]): string[] {
  for (const e of [...entries].reverse()) {
    if (e.role === "assistant" && Array.isArray(e.said.data.questions)) return e.said.data.questions.map(String);
    if (e.role === "assistant" && (["result", "verdict", "analysis", "sweep"].includes(e.said.kind) || factorAsked(e) !== undefined)) return [e.message];
    const given = e.role === "card" ? e.answers : e.role === "plan" ? answersGiven(e.flow) : [];
    const asked = given.flatMap((a) => (a.question ? [a.question] : []));
    if (asked.length) return [...new Set(asked)];
  }
  return [];
}

/** Whether the page shows its conversation now, as its address says. */
const talking = (): boolean => typeof window !== "undefined" && showsChat(window.location.search);
/** Questions to answer on the repair as it is, once it is worked; after a change, what was changed and the repair before it. */
type Due = { questions: { question: string; form: RepairForm }[]; read?: string[]; was?: { repair: RepairDescription; report: RepairReport | null }; change?: RepairChange };

/** What is under way while the engine works what a factor of safety allows. */
const WITH_FACTOR = "Working the loads with the factor of safety";

/** The answer to words that only asked for a patch repair: the page they opened is it. */
const OPENED: RepairSaid = { kind: "opened", heading: "Patch repair", lines: ["Say what to change in the repair shown here, or ask about it."], data: {} };

/** The repair's chat (ADR-0136), under the answer in words: a change is read from the message and previewed by the engine on a copy of
 * the repair, which changes only when the engineer taps Apply, and an applied change can be undone; a sweep is worked by hand at every
 * value, and its pick, solved as a slice, is applied the same way; a question about the result is answered from the report and the
 * solved slice the page holds, one about the bond letting go from the bond followed (ADR-0140) and one about the load the repair
 * carries from the run with its plies damaging (ADR-0141), both of which the chat can start; a question of why, how or what a thing is from our reference pages.
 * Where a model reads, a sentence of a change or a sweep with a solve, the bond or an answer is planned by the API with the repair the
 * page holds (ADR-0144, step 5) and shown on the plan's card, approved once; a change or a sweep alone stays with the patterns and the
 * Apply tap. What the patterns cannot read is said plainly, with examples. In the conversation asking is the approval: a repair stated or a
 * change is worked at once, with Undo, and each answer carries its drawing, its graph and its working (ADR-0136 amendment 10). */
export function RepairChat() {
  const repairContext = useRepair();
  const router = useRouter();
  const { apiBaseUrl, repair, empty, opened, answer, stale, working, problem, replace, restart, cutFaces, adoptPlan } = repairContext;
  const { solveSlice, followBond, carryPlies, setUnchanged, setStated } = repairContext;
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const [model, setModel] = useState<AssistantInfo | null>(null);
  const [modelKnown, setModelKnown] = useState(!apiBaseUrl);
  const [planning, setPlanning] = useState(false);
  const [finding, setFinding] = useState<string | null>(null); // what is being worked for a message answered here
  const [due, setDue] = useState<Due | null>(null);
  const onTalk = useTalkView();
  const next = useRef(1);
  const composer = useRef<HTMLTextAreaElement>(null);
  useEarlyWords(composer, setInput);
  const last = useRef<RepairAsk | undefined>(undefined); // what the message before was read as
  const plannerOff = useRef(false); // no planner here, or the day's plans are used: messages are read as before
  const planAsking = useRef<string | null>(null); // the sentence a plan's question back belongs to
  const stagesOff = useRef(false); // requests are not worked as stages here: a sentence is planned as before
  const driving = useRef(new Set<number>()); // the requests the page is asking the next step of
  // the waiting stage the next message changes (ADR-0191 amendment 7): its request's entry and the stage's number
  const [changing, setChanging] = useState<{ id: number; n: number } | null>(null);
  const live = useRef({ entries, repair, held: heldOf(repairContext), answer });
  live.current = { entries, repair, held: heldOf(repairContext), answer };
  // the load the repair has is kept with the message sent last, so that one changed by any hand, also with the chat hidden, is known (ADR-0136 amendment 17)
  const loadNow = JSON.stringify(valueAt(repair, "applied.load") ?? null), unitNow = unitsOf(repair);
  useEffect(() => { if (opened) setEntries((list) => loadKept(list, loadNow, unitNow)); }, [entries, loadNow, unitNow, opened]);
  const stopped = lastStopped(entries);
  useEffect(() => { setUnchanged(stopped === null ? null : live.current.repair); }, [stopped, setUnchanged]);
  useEffect(() => { if (opened) setStated(statedFactors("", messagesOf(entries))); }, [entries, opened, setStated]); // the results beside the talk say it too (amendment 14)
  // one selection with the 3D repair (results plan, slice 5; ADR-0159): an answer that points at the bond marks it there, and a part
  // asked about from the model is answered here and becomes the subject of the questions after it
  const marks = useModelMarks<RepairMark, RepairSubject>();
  const subject = marks.subject;
  useEffect(() => {
    const asked = marks.asked;
    if (!asked) return;
    next.current += 2;
    const id = next.current;
    setEntries((list) => [...list, { id: id - 1, role: "user", text: `Tell me about ${inSentence(asked.subject.title)}` },
      { id, role: "assistant", message: asked.subject.title, said: subjectAnswer(asked.subject, statedFactors("", messagesOf(list)), live.current.held, { question: "", before: messagesOf(list) }) }]);
  }, [marks.asked?.n]); // eslint-disable-line react-hooks/exhaustive-deps -- once for each part asked about
  // the engineer's newest message at the top of the talk, with its answer under it as it comes
  const newest = useNewest(entries.filter((e) => e.role === "user").length, `${entries.length} ${planning} ${finding} ${entries.map((e) => (e.role === "plan" ? `${e.flow.stage}${Object.values(e.flow.answers).map((a) => a.state)}`
    : e.role === "assistant" ? `${e.waiting}${e.solved}` : "")).join()}`);
  const lastAsked = [...entries].reverse().find((e) => e.role === "user")?.id;
  const update = (id: number, change: Partial<Said>) => setEntries((list) => list.map((e) => (e.id === id && e.role === "assistant" ? { ...e, ...change } : e)));
  /** A plan's flow changed on its entry: the plan's own entry, or (with `stage`) the plan of that stage of a request's entry. */
  const updateFlow = useCallback((id: number, change: (flow: KindFlow) => KindFlow, stage?: number) =>
    setEntries((list) => list.map((e) => {
      if (e.id !== id) return e;
      if (stage === undefined) return e.role === "plan" ? { ...e, flow: change(e.flow) } : e;
      return e.role === "request" && e.flows[stage] ? { ...e, flows: { ...e.flows, [stage]: change(e.flows[stage]) } } : e;
    })), []);
  const updateFlowAt = updateFlow;
  const nextId = () => { next.current += 1; return next.current; };
  const warned = useRef<Set<string>>(new Set());
  const talk = useKeptTalk<Entry>("repair", entries, setEntries, { nextId, restore: entryBack,
    onRestored: (back) => { // the checks said last are not said again while they still stand
      const checks = back.findLast((e): e is Said => e.role === "assistant" && e.said.kind === "checks");
      if (Array.isArray(checks?.said.data.names)) warned.current = new Set(checks.said.data.names.map(String));
    } });
  // a talk opened again goes on from where it stood, on its own repair: a question back waits for its answer, a request for its next step
  useEffect(() => {
    if (!opened) return;
    const lastSaid = live.current.entries.at(-1);
    planAsking.current = lastSaid?.role === "ask" ? lastSaid.ask : askedBack(live.current.entries);
    for (const e of live.current.entries) if (e.role === "request" && movesOn(e.request)) void drive(e.id, e.request);
  }, [opened]); // eslint-disable-line react-hooks/exhaustive-deps
  const offline = "The analysis service is not set up on this page.";

  useEffect(() => {
    if (!apiBaseUrl) return;
    let current = true;
    void assistantInfo(apiBaseUrl).then((info) => { if (current) { setModel(info); setModelKnown(true); } });
    return () => { current = false; };
  }, [apiBaseUrl]);

  function startSolve(id?: number) {
    showPanel("repair-solve");
    void solveSlice().then(() => { if (id !== undefined) update(id, { solved: true }); });
  }

  function startBond(id?: number) {
    showPanel("repair-solve");
    void followBond().then(() => { if (id !== undefined) update(id, { solved: true }); });
  }

  function startPlies(id?: number) {
    showPanel("repair-solve");
    void carryPlies().then(() => { if (id !== undefined) update(id, { solved: true }); }); // started: the run itself goes on as a job
  }

  function undo(): Said | null {
    const last = [...entries].reverse().find((e): e is Said => e.role === "assistant" && e.outcome === "applied" && !!e.from);
    if (!last?.from) return null;
    replace(last.from);
    update(last.id, { outcome: "undone" });
    return last;
  }

  // the Repair agent's own checks of the repair as worked (ADR-0208 amendment 2): each that stands against it is said once, as a warning,
  // when the answer first carries it; one that clears and comes back is said again
  useEffect(() => {
    if (!answer) return;
    const { warning, warned: now } = checksToWarn(readOwnChecks(answer.standing), warned.current, "repair");
    warned.current = now;
    if (!warning) return;
    const id = nextId();
    setEntries((list) => [...list, { id, role: "assistant", message: warning.heading,
      said: { kind: "checks", heading: warning.heading, lines: warning.lines, data: { note: warning.note, names: warning.names } } }]);
  }, [answer]); // eslint-disable-line react-hooks/exhaustive-deps

  // a message carried from another page (a first draft applied on the CAD page, ADR-0163, "send it to FEA" with more said, or the start
  // box's words, ADR-0124 amendment 1) is sent once, as typed here, when the page knows whether a model reads here; words that only
  // asked for a repair head the talk, answered by the page they opened
  const carried = useRef(false);
  useEffect(() => {
    if (carried.current || !modelKnown || !opened) return;
    carried.current = true;
    const read = takeRepairHandoff(tabStorage(), "repair"); // confirmed in the main chat: the page opens on it, with its answers
    if (read) { say({ id: nextId(), role: "user", text: read.statement }, { id: nextId(), role: "confirmed", done: read.confirmed }); hold(read.confirmed); }
    const { prompt, setUp } = takeHandoff(tabStorage());
    if (setUp && setUp !== prompt) {
      next.current += 2;
      const id = next.current;
      setEntries((list) => [...list, { id: id - 1, role: "user", text: setUp }, { id, role: "assistant", message: setUp, said: empty ? { ...OPENED, lines: STATE_REPAIR } : OPENED }]);
    }
    if (prompt) send(prompt);
  }, [modelKnown, opened]); // eslint-disable-line react-hooks/exhaustive-deps

  // a message sent before the page has read its conversation goes as soon as it has
  const [early, setEarly] = useState(false);
  useEffect(() => { if (early && modelKnown && opened) { setEarly(false); send(); } }, [early, modelKnown, opened]); // eslint-disable-line react-hooks/exhaustive-deps

  // a whole repair is read on its card where the deployment's switch is on, as the first repair of the page alone (ADR-0254)
  const [usual, setUsual] = useState<string | null>(null); // a message the reader has no card for: it goes on as every message did before
  useEffect(() => { if (usual !== null) { setUsual(null); send(usual, true); } }, [usual]); // eslint-disable-line react-hooks/exhaustive-deps
  const [toCard, setToCard] = useState<{ n: number; words: string } | null>(null); // typed here while the card is open
  const cardOpen = entries.findLast((e) => e.role === "reading");
  const hold = (done: RepairConfirmed) => { if (done.table) replace(done.table as RepairDescription); };
  function readDone(e: Extract<Entry, { role: "reading" }>, done: RepairConfirmed, added: string[]) {
    const statement = wholeStatement(e.statement, added);
    if (done.page === "scarf") { if (putRepairHandoff(tabStorage(), { statement, confirmed: done })) router.push(SCARF_HREF); return; }
    setEntries((list) => list.map((x) => (x.id === e.id ? { id: e.id, role: "confirmed", done } : x.id === e.user && x.role === "user" ? { ...x, text: statement } : x)));
    hold(done);
  }

  function send(typed?: string, asBefore = false) {
    const message = typedMessage(typed ?? input);
    if (!message) return;
    if (!modelKnown || !opened) { setInput(message); setEarly(true); return; } // stays in the box until the page can take it
    if (typed === undefined) setInput("");
    if (cardOpen && !asBefore) { setToCard((was) => ({ n: (was?.n ?? 0) + 1, words: message })); return; }
    if (changing) { void changeFor(message, changing); return; }
    const planner = !!apiBaseUrl && !!model?.proposes && !plannerOff.current;
    if (!asBefore && planner && model?.repair_readings === true && empty && planAsking.current === null && readsAsRepair(message)) {
      const user = nextId();
      say({ id: user, role: "user", text: message }, { id: nextId(), role: "reading", statement: message, user });
      return;
    }
    if (planAsking.current === null && sayFactor(message)) return;
    if (subject && (pointsAtPick(message) || !(planner && talking()) && readRepairAsk(message, kindOf(repair), last.current, messagesOf(live.current.entries)).route === "repair-unread")) { // "the shear here": the part picked
      next.current += 2;
      const id = next.current;
      setEntries((list) => [...list, { id: id - 1, role: "user", text: message }, { id, role: "assistant", message, said: subjectAnswer(subject, statedFactors(message, messagesOf([...list, { id: id - 1, role: "user", text: message }])), live.current.held, { question: message, before: messagesOf(list) }) }]);
      return;
    }
    // a plan's question back is answered by this message; another question instead of the values a check needs is answered as itself
    // a plan that asked for the factor of safety goes on with the one the reply states, in a sentence the planner reads as the last word on it
    const factorDue = planAsking.current !== null && planAsksFactor(repliedTo(live.current.entries)), settled = factorDue ? settledAsk(planAsking.current!, message) : null;
    const instead = (planAsking.current === SLICE_ASK || (factorDue && settled === null)) && ["repair-result", "repair-reference", "repair-sweep", "repair-suggest", "repair-search"].includes(readRepairAsk(message, kindOf(repair), undefined, messagesOf(live.current.entries)).route);
    const asking = instead ? null : planAsking.current;
    planAsking.current = null;
    if (planner && asking) { last.current = undefined; void planFor(message, settled ?? `${asking.replace(/[.\s]+$/, "")}. ${message}`); return; }
    const ask: RepairAsk = routeRepairAsk(message, kindOf(repair), last.current, planner, empty, messagesOf(live.current.entries)); // a fragment leans on the message before it
    // in the conversation, words the page cannot read are planned too
    if (ask.route === "repair-plan" || (planner && talking() && ask.route === "repair-unread")) { last.current = undefined; void planFor(message, message); return; }
    answerUsual(message, ask);
  }

  /** A message on the factor of safety alone (ADR-0136 amendment 14): the reply to the page's question of it, which answers the question before
   * again, or a bare number after a factor, "make it 3", which is asked about and changes nothing. False for any other message. */
  function sayFactor(message: string): boolean {
    const { entries } = live.current, to = repliedTo(entries), asked = factorAsked(to), questions = questionsBefore(entries), user: Entry = { id: nextId(), role: "user", text: message };
    const answer = (heading: string, line: string) => say(user, { id: nextId(), role: "assistant", message, said: { kind: "help", heading, lines: [line], data: {} } });
    if (asked !== undefined && factorReply(asked, message) !== null) {
      const factor = recordOf(statedFactors("", messagesOf([...entries, user]))).counts;
      if (questions.length === 1) {
        const read = readRepairAsk(questions[0], kindOf(repair)), swept = read.route === "repair-sweep" && !read.sweep && factor !== undefined ? sweepTold(questions[0], kindOf(repair), factor) : null;
        answerUsual(questions[0], swept ?? read, message);
      } else if (questions.length) { say(user); setDue({ questions: questions.map((question) => ({ question, form: "number" })) }); }
      else answer(factor === undefined ? "No factor of safety counts from here" : `A factor of safety of ${factor} counts from here`, "Ask for a load, and its answer says what is counted.");
      return true;
    }
    if (typeof asked === "number" && saysNotFactor(message)) {
      const { counts } = recordOf(statedFactors("", messagesOf([...entries, user])));
      answer(counts === undefined ? `${asked} is not a factor of safety` : `The factor of safety stays ${counts}`, "Write a load or a size with its unit, “100 N/mm” or “15 mm”.");
      return true;
    }
    // a value the page asked for, or one that follows a change of a size with no factor in it, is that value
    const messages = messagesOf(entries), prior = readable(messages.at(-1) ?? ""), values = (to?.role === "ask" || to?.role === "assistant" && to.said.kind === "ask") && asked === undefined
      || saidFactor(prior) === undefined && readRepairAsk(prior, kindOf(repair)).route === "repair-change";
    const unsure = values ? null : factorUnsure(message, messages);
    if (!unsure) return false;
    say(user, { id: nextId(), role: "assistant", message, said: { kind: "ask", ...askUnsure(unsure), data: { factor: unsure.value, questions } } });
    return true;
  }

  const say = (...said: Entry[]) => setEntries((list) => [...list, ...said]);
  /** A message answered as part of the talk (ADR-0136 amendment 10), where it is: a question of the result or of why, a change, or an undo.
   * False leaves it to the page's other answers. */
  function answerInTalk(message: string, ask: RepairAsk, typed = message): boolean {
    if (ask.route === "repair-command" && ask.command === "undo") {
      const was = live.current.entries.findLast((e) => (e.role === "card" && !!e.was) || (e.role === "plan" && !!e.flow.repairBefore));
      const before = was?.role === "card" ? was.was : was?.role === "plan" ? was.flow.repairBefore?.repair : undefined;
      if (!before || sameRepair(before, live.current.repair)) return false;
      say({ id: nextId(), role: "user", text: message });
      replace(before);
      if (!repairEmpty(before)) dueAgain({ read: ["The last change is undone."] });
      return true;
    }
    if (ask.route === "repair-change" && ask.change && apiBaseUrl) {
      const was = { repair: live.current.repair, report: live.current.held.report }, { change } = ask;
      say({ id: nextId(), role: "user", text: message });
      setFinding("Working the repair as changed");
      previewRepairChange(apiBaseUrl, was.repair, change).then((preview) => { replace(preview.repair); dueAgain({ read: [preview.words], was, change }); })
        .catch((error) => say({ id: nextId(), role: "problem", title: "Not changed", text: error instanceof StudioError ? error.message : "The change could not be worked. Try again." }))
        .finally(() => setFinding(null));
      return true;
    }
    if (ask.route !== "repair-result" && ask.route !== "repair-reference") return false;
    const { held, answer } = live.current, form = formSaid(message);
    const said = messagesOf([...live.current.entries, { id: -1, role: "user", text: typed }]), { found, explains } = questionAnswered(message, form, held, said);
    const works = isCard(found) && !!answer && !stale;
    if (!works && (ask.route === "repair-result" || !explains)) return false;
    const mark = repairAnswer(ask, held).mark;
    if (mark) marks.show(mark);
    say({ id: nextId(), role: "user", text: typed });
    const waits = works && withFactorWorked(apiBaseUrl, held, [message], said, ([counted]) => {
      const { found } = questionAnswered(message, form, counted, said);
      const card = { answers: isCard(found) ? [found] : [], worked: repairWorked(answer, held.slice) };
      if (!explains) { setFinding(null); say({ id: nextId(), role: "card", ...card }); return; }
      setFinding("Finding why");
      void explained(apiBaseUrl, message).then((prose) => { setFinding(null); say({ id: nextId(), role: "card", ...card, prose }); });
    });
    if (waits) setFinding(WITH_FACTOR);
    if (works) return true;
    setFinding("Finding why");
    void explained(apiBaseUrl, message).then((prose) => {
      setFinding(null);
      say(prose ? { id: nextId(), role: "explained", question: message, prose }
        : { id: nextId(), role: "problem", title: "Our pages do not cover that yet", text: "Ask why the shear stress is highest where it is, what peel stress is, or what a sweep's pick means." });
    });
    return true;
  }
  /** Every part of the question before answered again for the repair as it now is, or the whole answer where none was asked. */
  function dueAgain(more: Omit<Due, "questions">) {
    const before = answeredBefore(live.current.entries).filter((a) => !["carries", "bond"].includes(a.asks));
    setDue({ questions: before.length ? before.map((a) => ({ question: a.question, form: a.form !== "explanation" ? a.form : "number" })) : [{ question: "", form: "number" }], ...more });
  }

  /** A message read by the page's own patterns, as before the planner. `typed` is what the person wrote where that answers `message`, a
   * question before, again: the factor of safety it waited for. */
  function answerUsual(message: string, ask: RepairAsk = readRepairAsk(message, kindOf(repair), last.current, messagesOf(live.current.entries)), typed = message) {
    last.current = ask;
    if (empty && ask.route !== "repair-reference") { say({ id: nextId(), role: "user", text: typed }, { id: nextId(), role: "assistant", message, said: NO_REPAIR }); return; }
    if (talking() && answerInTalk(message, ask, typed)) return;
    const elsewhere = answer ? repairElsewhere(ask, ask.route === "repair-result" || ask.route === "repair-reference" ? heldOf(repairContext).repair : repair) : null; // asked of another repair than the one worked (ADR-0136 amendment 13)
    if (!elsewhere && ask.route === "repair-search") { searchFor(message, repair, notAtOf(message, typed)); return; } // the best 3 of a bounded search (ADR-0209), nothing applied
    if (!elsewhere && ask.route === "repair-suggest") { suggestFor(message, repair, true, notAtOf(message, typed)); return; } // one change to try (ADR-0165 amendment 1), worked by the engine
    const held = heldOf(repairContext), messages = messagesOf([...live.current.entries, { id: -1, role: "user", text: typed }]), stated = withStated(ask, message, messages);
    let said = repairAnswer(stated, held);
    if (said.kind === "result") { // answered from what the page holds, once the engine has worked the factor of safety where one counts
      if (said.mark) marks.show(said.mark);
      say({ id: nextId(), role: "user", text: typed });
      if (withFactorWorked(apiBaseUrl, held, [message], messages, ([counted]) => { setFinding(null); say({ id: nextId(), role: "assistant", message, said: repairAnswer(stated, counted) }); })) setFinding(WITH_FACTOR);
      return;
    }
    if (said.mark) marks.show(said.mark); // the peak it names, picked on the model with its numbers
    next.current += 2;
    const id = next.current;
    if (said.kind === "undo") {
      const undone = undo();
      said = { ...said, heading: undone ? "Undone" : "Nothing to undo", lines: [undone ? `The repair is as it was before “${undone.message}”.` : "No change from this chat is applied."] };
    }
    const works = said.kind === "preview" || said.kind === "sweep";
    const entry: Said = { id, role: "assistant", message, said, waiting: works || (said.kind === "reference" && !!apiBaseUrl) };
    if (works) entry.from = repair;
    if (said.kind === "solve" || (ask.route === "repair-sweep" && !ask.sweep?.load)) entry.notAt = notAtOf(message, typed);
    setEntries((list) => [...list, { id: id - 1, role: "user", text: typed }, entry]);
    const failed = (fallback: string) => (error: unknown) => update(id, { waiting: false, problem: error instanceof StudioError ? error.message : fallback });
    if (ask.route === "repair-change" && ask.change) {
      if (!apiBaseUrl) { update(id, { waiting: false, problem: offline }); return; }
      previewRepairChange(apiBaseUrl, repair, ask.change).then((preview) => update(id, { preview, waiting: false })).catch(failed("The change could not be previewed. Try again."));
    } else if (!elsewhere && ask.route === "repair-sweep" && ask.sweep) {
      if (!apiBaseUrl) { update(id, { waiting: false, problem: offline }); return; }
      sweepRepair(apiBaseUrl, repair, ask.sweep, cutFaces).then((sweep) => update(id, { sweep, waiting: false })).catch(failed("The sweep could not be run. Try again."));
    } else if (said.kind === "reference" && apiBaseUrl) {
      withFactorWorked(apiBaseUrl, held, [message], messages, ([counted]) => { if (counted.safety) update(id, { said: repairAnswer(stated, counted) }); });
      repairReferences(apiBaseUrl, message).then((references) => update(id, { references, waiting: false })).catch(() => update(id, { references: [], waiting: false }));
    } else if (said.kind === "solve") {
      startSolve(id);
    } else if (said.kind === "bond") {
      startBond(id);
    } else if (said.kind === "plies") {
      startPlies(id);
    }
  }

  /** What a card worked at the load stated says where the message, or the talk before it, names another load. */
  const notAtOf = (message: string, typed: string): string | null => notAtAsked(message, messagesOf([...live.current.entries, { id: -1, role: "user", text: typed }]).slice(0, -1), heldOf(repairContext));

  /** One change to try (ADR-0165 amendment 1): the engine works the repair by hand, its rules offer longer steps, one more step, a longer
   * overlap and a thicker bondline (never past 0.25 mm), each on a copy, and the pick comes back as a preview the engineer applies or not.
   * Asked in words, or unasked once a plan's run is shown. */
  function suggestFor(message: string, on: RepairDescription, echo: boolean, notAt: string | null = null) {
    next.current += 2;
    const id = next.current;
    const worked = !!answer || !echo;
    const said: RepairSaid = worked ? { kind: "suggestion", heading: "Finding one change to try…", lines: [], data: {} }
      : { kind: "suggestion", heading: "No result to suggest from yet", lines: ["A change is suggested from the repair's result: fill in the steps until the repair is worked, then ask again."], data: {} };
    const entry: Said = { id, role: "assistant", message, said, from: on, waiting: worked, notAt };
    setEntries((list) => [...list, ...(echo ? [{ id: id - 1, role: "user" as const, text: message }] : []), entry]);
    if (!worked) return;
    if (!apiBaseUrl) { update(id, { waiting: false, problem: offline }); return; }
    suggestRepairChange(apiBaseUrl, on)
      .then((suggestion) => update(id, { suggestion, preview: repairSuggestionPreview(suggestion) ?? undefined, waiting: false }))
      .catch((error) => update(id, { waiting: false, problem: error instanceof StudioError ? error.message : "No change could be worked out right now. Try again." }));
  }

  /** A search of many repairs (ADR-0209): the engine combines its rules' changes round after round on copies of the repair, and the best 3
   * come back; the first is shown as a preview, the engineer may show another, and Apply applies the one shown. */
  function searchFor(message: string, on: RepairDescription, notAt: string | null = null) {
    next.current += 2;
    const id = next.current;
    const worked = !!answer;
    const said: RepairSaid = worked ? { kind: "search", heading: "Searching for better repairs…", lines: [], data: {} }
      : { kind: "search", heading: "No result to search from yet", lines: ["A search starts from the repair's result: fill in the steps until the repair is worked, then ask again."], data: {} };
    setEntries((list) => [...list, { id: id - 1, role: "user" as const, text: message }, { id, role: "assistant", message, said, from: on, waiting: worked, notAt }]);
    if (!worked) return;
    if (!apiBaseUrl) { update(id, { waiting: false, problem: offline }); return; }
    searchRepairDesigns(apiBaseUrl, on)
      .then((search) => update(id, { search, picked: search.best[0]?.rank, preview: search.best[0] ? repairFoundPreview(search, search.best[0]) : undefined, waiting: false }))
      .catch((error) => update(id, { waiting: false, problem: error instanceof StudioError ? error.message : "No search could be run right now. Try again." }));
  }

  /** A sentence planned by the API on the repair the page holds (ADR-0144, step 5): a repair is not a kept project, so the description
   * goes with it. With no planner here the sentence is read as before, and the planner is not asked again this session. `said` is the
   * message as typed, null when a plan is asked again from its card; `ask` is the sentence planned; `casesDone`, for the next case of a
   * sentence of several, the words of each case planned before (ADR-0144 amendment 7). */
  async function planFor(said: string | null, ask: string, casesDone: readonly string[] = []) {
    const echo = said === null ? null : nextId();
    if (echo !== null) setEntries((list) => [...list, { id: echo, role: "user", text: said! }]);
    const usual = () => {
      plannerOff.current = true;
      if (echo !== null) setEntries((list) => list.filter((e) => e.id !== echo));
      answerUsual(said ?? ask);
    };
    setPlanning(true);
    // where requests are worked as stages (ADR-0191 amendment 10), the sentence is listed as stages of agents first; one the
    // orchestrator does not list is planned as before. In the conversation, and for a repair not stated yet, it is planned at once
    const talk = talking();
    if (!talk && !repairEmpty(live.current.repair) && model?.stages === true && !stagesOff.current && !casesDone.length) {
      let request: AgentRequest | null = null;
      try { request = await askRepairRequest(apiBaseUrl, ask, live.current.repair); }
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
      plan = await askRepairPlan(apiBaseUrl, ask, live.current.repair, undefined, casesDone);
    } catch (error) {
      setPlanning(false);
      if (noPlanner(error)) { usual(); return; }
      setEntries((list) => [...list, { id: nextId(), role: "problem", title: "No plan right now",
        text: error instanceof StudioError ? error.message : "The plan could not be made. Try again." }]);
      return;
    }
    setPlanning(false);
    if (plan.state === "unavailable") { usual(); return; }
    if (plan.state === "capped") plannerOff.current = true; // the day's plans are used: messages are read as before until tomorrow
    if (plan.state === "question") planAsking.current = ask;
    setEntries((list) => [...list, { id: nextId(), role: "plan", said: said ?? ask, flow: newKindFlow(plan), ...(talk ? { talk } : {}) }]);
  }

  /** The plan approved (ADR-0144, step 5) with the repair the page holds: the server makes the changes, works the sweep, takes its pick,
   * solves the slice and follows the bond inside the request, seconds up to about two minutes; the repair it leaves becomes the page's,
   * with the solve and the bond kept as the page keeps its own. A repair changed since the plan (409) changes nothing. */
  async function approve(id: number, stageN?: number) {
    const entry = live.current.entries.find((e) => e.id === id);
    const flow = entry?.role === "plan" && stageN === undefined ? entry.flow : entry?.role === "request" && stageN !== undefined ? entry.flows[stageN] : undefined;
    if (!flow || flow.stage !== "proposed") return;
    // one approval a request (ADR-0191 amendment 8): the stages after this one are approved by the page as their plans arrive
    if (stageN !== undefined) setEntries((list) => list.map((e) => (e.id === id && e.role === "request" && !e.approved ? { ...e, approved: true } : e)));
    const plan = flow.plan;
    const updateFlow = (at: number, change: (flow: KindFlow) => KindFlow) => updateFlowAt(at, change, stageN);
    updateFlow(id, (f) => ({ ...f, stage: "approving", problem: null, since: Date.now() }));
    const before = { repair: live.current.repair, report: live.current.held.report };
    try {
      const approval = await approveRepairPlan(apiBaseUrl, plan.id, before.repair, plan.base);
      const runs = repairRuns(approval.plan, approval.runs);
      adoptPlan({ repair: approval.repair, solve: runs.solve ? { cutFaces: runs.cutFaces, solve: runs.solve } : null, bond: runs.bond });
      updateFlow(id, (f) => ({ ...f, stage: "approved", plan: approval.plan, runs: approval.runs, repairBefore: before, left: JSON.stringify(approval.repair), kept: keptAfter(before.repair, approval.repair, plan.steps, lastKept(flowsOf(live.current.entries))), gone: goneAfter(before.repair, approval.repair, lastGone(flowsOf(live.current.entries))) }));
      if (stageN === undefined && !(entry?.role === "plan" && entry.talk)) suggestFor("One change to try", approval.repair, false); // the plan's result, then one change to try (ADR-0165 amendment 1)
    } catch (error) {
      if (error instanceof StudioError && error.status === 409) {
        let now: Plan | null = null;
        try { now = await readRepairPlan(apiBaseUrl, plan.id); } catch { /* said as a changed repair */ }
        const already = now !== null && (now.approved_at !== null || !["proposed", "question"].includes(now.state));
        updateFlow(id, (f) => ({ ...f, stage: "stale", problem: already ? "This plan was approved already."
          : "The repair changed since this plan was made, so nothing was changed. Plan it again on the repair as it is now." }));
        return;
      }
      updateFlow(id, (f) => ({ ...f, stage: "proposed", problem: error instanceof StudioError ? error.message : "The plan could not be approved. Try again." }));
    }
  }

  /** A request's next steps asked one at a time (ADR-0191), on the repair as the page holds it at each step, until a stage's plan waits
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
        try { request = await advanceRepairRequest(apiBaseUrl, request.id, live.current.repair); }
        catch (error) {
          if (!(error instanceof StudioError && error.status === 409)) throw error;
          request = await readRepairRequest(apiBaseUrl, request.id);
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

  /** A waiting stage planned again with what the engineer typed (ADR-0191 amendment 7), on the repair the page holds: the plan that comes
   * back takes the place of the one that waited. A change that could not be planned leaves the stage as it was, with the reason. */
  async function changeFor(text: string, at: { id: number; n: number }) {
    setChanging(null);
    const entry = live.current.entries.find((e) => e.id === at.id);
    if (!entry || entry.role !== "request") return;
    setEntries((list) => [...list, { id: nextId(), role: "user", text }]);
    setPlanning(true);
    try {
      const request = await changeRepairStage(apiBaseUrl, entry.request.id, at.n, text, live.current.repair);
      const plan = request.stages.find((s) => s.n === at.n)?.plan;
      setEntries((list) => list.map((e) => (e.id === at.id && e.role === "request"
        ? { ...e, request, changes: [...(e.changes ?? []), text], flows: plan ? { ...e.flows, [at.n]: newKindFlow(plan) } : e.flows, problem: null } : e)));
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

  // asked in the conversation, a plan is worked as it arrives: asking is the approval (ADR-0136 amendment 10)
  const begun = useRef(new Set<number>());
  useEffect(() => {
    for (const e of entries) {
      if (e.role !== "plan" || !e.talk || e.flow.stage !== "proposed" || e.flow.plan.state !== "proposed" || e.flow.problem || begun.current.has(e.id)) continue;
      begun.current.add(e.id);
      void approve(e.id);
    }
  }, [entries]); // eslint-disable-line react-hooks/exhaustive-deps -- each plan once, as it arrives

  // questions answered on the repair as it is now, once the engine has worked it
  useEffect(() => {
    if (!due || working) return;
    if (problem) { setDue(null); say({ id: nextId(), role: "problem", title: "The repair is not worked", text: problem }); return; }
    if (!answer || stale) return;
    setDue(null);
    const { held, entries } = live.current, messages = messagesOf(entries);
    const waits = withFactorWorked(apiBaseUrl, held, due.questions.map((d) => d.question), messages, (counted) => {
      const found = due.questions.map((d, k) => questionAnswered(d.question, d.form, counted[k], messages, "again")), answers = saidOnce(found.flatMap((f) => (isCard(f.found) ? [f.found] : [])), (a) => a.heading);
      const said = found.map((f) => f.found).find((f) => !isCard(f)), was = due.was && answers.length ? beforeSaid(due.was.report, answer.report, answers[0].asks, answers[0].counted) : null;
      if (was) answers[0] = { ...answers[0], lines: [...answers[0].lines, was] };
      const card = (prose?: PlanAnswer["prose"]) => { setFinding(null); say(answers.length ? { id: nextId(), role: "card", answers, worked: repairWorked(answer, held.slice), prose, read: due.read, was: due.was?.repair, change: due.change }
        : { id: nextId(), role: "assistant", message: due.questions[0]?.question ?? "", said: said as RepairSaid }); };
      const why = due.questions.find((_, k) => found[k].explains);
      if (!why) { card(); return; }
      setFinding("Finding why");
      void explained(apiBaseUrl, why.question).then(card);
    });
    if (waits) setFinding(WITH_FACTOR);
  }, [due, answer, stale, working, problem, apiBaseUrl]); // eslint-disable-line react-hooks/exhaustive-deps
  const again = (answers: RepairCardAnswer[]) => setDue({ questions: answers.map((a) => ({ question: a.question, form: a.form })) });

  /** "Start from an example": the example's values, answered whole. */
  function fromExample() {
    restart();
    setDue({ questions: [{ question: "", form: "number" }] });
  }

  /** "Check with a finite element model": solved at once where it needs nothing more; else what it needs is asked for here, and the plan
   * is made with the engineer's answer. */
  function askCheck() {
    const asked = "Check with a finite element model", needs = answer?.needs ?? [];
    if (!needs.length) { answerUsual(asked, { route: "repair-command", command: "solve" }); return; }
    planAsking.current = SLICE_ASK;
    say({ id: nextId(), role: "user", text: asked }, { id: nextId(), role: "ask", ask: SLICE_ASK, text: sliceNeeds(needs) });
    window.setTimeout(() => composer.current?.focus(), 0);
  }

  /** "Change" on a waiting stage: the next message says what to change in it. */
  function beginChange(id: number, n: number) {
    setChanging({ id, n });
    window.setTimeout(() => composer.current?.focus(), 0);
  }

  /** A stage's plan has ended on the page, every step reported: the request is asked to close the stage and go on, with the repair the
   * plan left. The last report may still be on its way, so a stage found open is asked again a few times. */
  async function closeStage(id: number, n: number) {
    for (let tries = 0; tries < 6; tries += 1) {
      const entry = live.current.entries.find((e) => e.id === id);
      if (!entry || entry.role !== "request") return;
      if (entry.request.state !== "waiting" || currentStage(entry.request)?.n !== n) return;
      if (driving.current.has(id)) return;
      let request: AgentRequest;
      try { request = await advanceRepairRequest(apiBaseUrl, entry.request.id, live.current.repair); }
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

  /** The sentence planned back in the message box, to change and send again. */
  function edit(id: number, said: string) {
    updateFlow(id, (f) => (f.stage === "proposed" ? { ...f, stage: "edited" } : f));
    setInput(said);
    window.setTimeout(() => composer.current?.focus(), 0);
  }

  /** The next case of a sentence of several, once this one has run (ADR-0144 amendment 7). */
  function nextCase(flow: KindFlow) {
    const of = planCase(flow.plan);
    if (of?.next) void planFor(null, flow.plan.ask, of.done);
  }

  function apply(entry: Said, next: RepairDescription | null | undefined) {
    if (!next) return;
    replace(next);
    update(entry.id, { outcome: "applied", from: repair }); // the repair it replaces, so Undo puts it back
  }

  // what can be asked next of the answer that stands: a check by a finite element model, and why the stress is highest where it is
  const latest = entries.findLast((e) => !(e.role === "assistant" && e.said.kind === "checks"));
  const lastGiven = latest?.role === "card" ? latest.answers : latest?.role === "plan" && latest.talk ? answersGiven(latest.flow).filter((a) => a.state === "done" && a.asks) : [];
  const lastWorked = latest?.role === "card" ? latest.worked : latest?.role === "plan" ? latest.flow.repairWorked : null;
  // a comparison stands on the repair it was worked on, or on its pick once that is taken; not while a pick waits for an answer
  const sweptOn = latest?.role === "assistant" && latest.sweep && (latest.sweep.pick === null || latest.outcome) ? (latest.outcome === "applied" ? latest.sweep.picked : latest.from) : null;
  const swept = !!sweptOn && sameRepair(sweptOn, repair);
  const reads = !!model?.proposes && !plannerOff.current, stands = onTalk && !!answer && !stale && (swept || latest?.role === "confirmed" && !!latest.done.table && sameRepair(latest.done.table as RepairDescription, repair) || !!lastWorked && lastGiven.length > 0 && sameRepair(lastWorked.repair, repair)) && !planning && !finding && !due;
  const nextCheck = stands && live.current.held.slice === null && (reads || !answer.needs.length);
  const nextWhy = stands && !!answer.report.lap.answer && lastGiven.some((a) => a.asks === "shear") && !lastGiven.some((a) => a.form === "explanation");
  const nextLong = stands && !!apiBaseUrl && !!answer.report.lap.answer && !entries.some((e) => e.role === "assistant" && !!e.sweep && e.sweep.quantity.name === "step_length" && !!e.from && sameRepair(e.from, repair));
  return (
    <div className="wing-chat repair-chat" data-testid="repair-chat" ref={talk}>
      {entries.length || planning || finding || due ? (
        <div className="wing-chat-scroll" aria-live="polite" aria-relevant="additions">
          {entries.map((e) => e.role === "user"
            ? <div className="chat-user" key={e.id} data-entry={e.id} ref={e.id === lastAsked ? newest : undefined}>{e.text}</div>
            : e.role === "kept" ? <KeptEntryView key={e.id} kept={e.kept} />
            : (
              <div className="chat-assistant" key={e.id} data-entry={e.id} data-testid="repair-chat-answer" data-kind={e.role === "assistant" ? e.said.kind : e.role}>
                <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
                <div>
                  {e.role === "request" ? (
                    <StageCard request={e.request} problem={e.problem} approved={e.approved} changing={changing?.id === e.id ? changing.n : null} onKeep={() => setChanging(null)}
                      planOf={(stage) => (e.flows[stage.n] ? (
                        <RepairPlanCard flow={e.flows[stage.n]} said={[...messagesOf(entries, e.id), ...(e.changes ?? [])]} onFlow={(change) => updateFlow(e.id, change, stage.n)} onApprove={() => void approve(e.id, stage.n)}
                          onEdit={() => beginChange(e.id, stage.n)} onPlanAgain={() => void planFor(null, e.request.ask)} onUsual={() => answerUsual(e.said)}
                          stage={{ agents: stage.stepAgents, onEnded: () => void closeStage(e.id, stage.n) }} />
                      ) : null)} />
                  ) : e.role === "card" ? (
                    <RepairAnswerCard worked={e.worked} answers={e.answers} prose={e.prose} read={e.read} old={sameRepair(e.worked.repair, repair) ? undefined : <OldAnswer what="repair" onAgain={() => again(e.answers)} />}
                      actions={e.was && !repairEmpty(e.was) && sameRepair(e.worked.repair, repair) ? <button type="button" onClick={() => replace(e.was!)} data-testid="repair-undo-change">Undo this change</button> : null} />
                  ) : e.role === "reading" ? (
                    <RepairReading apiBaseUrl={apiBaseUrl} statement={e.statement} page="repair" said={toCard} onOpen={(done, added) => readDone(e, done, added)}
                      onElse={(statement) => { setEntries((list) => list.filter((x) => x.id !== e.id && x.id !== e.user)); setUsual(statement); }} />
                  ) : e.role === "confirmed" ? (
                    <RepairAnswers done={e.done} />
                  ) : e.role === "explained" ? (
                    <Explained prose={e.prose} question={e.question} />
                  ) : e.role === "ask" ? (
                    <div className="ac-ask"><p data-testid="plan-question">{keepUnits(e.text)}</p></div>
                  ) : e.role === "plan" && e.talk ? (
                    <RepairTalkCard flow={e.flow} said={messagesOf(entries, e.id)} last={answeredBefore(entries, e.id)} onFlow={(change) => updateFlow(e.id, change)} onApprove={() => void approve(e.id)} onEdit={() => edit(e.id, e.flow.plan.ask)}
                      onPlanAgain={() => void planFor(null, e.flow.plan.ask, planCase(e.flow.plan)?.done.slice(0, -1))} onUsual={() => answerUsual(e.said)}
                      onUndo={() => { if (e.flow.repairBefore) replace(e.flow.repairBefore.repair); }} onAgain={again} onRun={() => nextCase(e.flow)} />
                  ) : e.role === "plan" ? (
                    <RepairPlanCard flow={e.flow} said={messagesOf(entries, e.id)} onFlow={(change) => updateFlow(e.id, change)} onApprove={() => void approve(e.id)}
                      onEdit={() => edit(e.id, e.flow.plan.ask)} onPlanAgain={() => void planFor(null, e.flow.plan.ask, planCase(e.flow.plan)?.done.slice(0, -1))}
                      onUsual={() => answerUsual(e.said)} onRun={() => nextCase(e.flow)} />
                  ) : e.role === "problem" ? (
                    <><h4>{e.title}</h4><p className="chat-problem" role="alert" data-testid="plan-failed">{e.text}</p></>
                  ) : (
                    <Answer entry={e} factor={statedFactors("", messagesOf(entries, e.id))} talk={onTalk} onExample={empty && (e.said.kind === "opened" || e.said.heading === NO_REPAIR.heading) ? fromExample : undefined} stale={!!e.from && !e.outcome && !sameRepair(e.from, repair)} current={sameRepair(repair, e.preview?.repair ?? e.sweep?.picked ?? repair)}
                      onApply={(next) => apply(e, next)} onDismiss={() => update(e.id, { outcome: "dismissed" })}
                      onPick={(row) => e.search && update(e.id, { picked: row.rank, preview: repairFoundPreview(e.search, row) })}
                      onAgain={() => send(e.message)} onUndo={() => { if (e.from) { replace(e.from); update(e.id, { outcome: "undone" }); } }} onSolve={() => startSolve()} onFollow={() => startBond()} onCarry={() => startPlies()}
                      onShow={(mark) => marks.show(mark)} onSuggest={(suggest) => send(suggest.message)} />
                  )}
                  {e.role === "assistant" && e.said.solvedFor && !e.waiting && !e.problem ? <p className="chat-note" data-testid="chat-solved-for">{keepUnits(e.said.solvedFor)}</p> : null}
                </div>
              </div>
            ))}
          {planning ? (
            <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
              <div>{talking() ? <Doing what="repair" done={[]} now="Reading your message" /> : <p className="chat-typing" data-testid="chat-planning">Planning the steps…</p>}</div></div>
          ) : null}
          {finding || due ? (
            <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
              <div><Doing what="repair" done={[]} now={finding ?? "Working it by hand"} /></div></div>
          ) : null}
        </div>
      ) : empty && opened ? (
        <div className="wing-chat-scroll ac-start" data-testid="repair-chat-start"><h2>State a patch repair</h2>{STATE_REPAIR.map((line) => <p key={line}>{line}</p>)}
          <p><button type="button" className="ac-link" onClick={fromExample} data-testid="repair-example-chat">Start from an example</button></p></div>
      ) : answer && !empty ? (
        <div className="wing-chat-scroll ac-start" data-testid="repair-chat-begin"><h2>Ask, or say what to change</h2><p>{REPAIR_BEGIN}</p>
          <div className="ac-next">{[REPAIR_ASKS, ...([STEPS_ASK])].map((ask) => <button key={ask} type="button" onClick={() => send(ask)}>{ask}</button>)}</div></div>
      ) : null}
      <div className="chat-foot">
        <StandingWarning lines={[...goneWarning(lastGone(flowsOf(entries)), repair), ...keptWarning(lastKept(flowsOf(entries)), repair)]} />
        {stands ? (
          <div className="ac-next" data-testid="repair-next">
            {nextCheck ? <button type="button" className="ac-next-first" onClick={askCheck} data-testid="repair-next-check"><Grid3x3 size={15} aria-hidden="true" /> Check with a finite element model</button> : null}
            {onTalk ? <button type="button" onClick={showModel} data-testid="repair-next-fea">Show it in FEA</button> : null}
            {nextWhy ? <button type="button" onClick={() => send(whyThere(answer.report))} data-testid="repair-next-why">Why is it highest there?</button> : null}
            {nextLong ? <button type="button" onClick={() => send(STEPS_ASK)} data-testid="repair-next-steps">{STEPS_ASK}</button> : null}
          </div>
        ) : null}
        <ChatSubject subject={subject} whole="the whole repair" onClear={() => marks.setSubject(null)} />
        <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <textarea ref={composer} aria-label="Message the repair assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
            placeholder={cardOpen ? "Say yes, or what to change" : changing ? `Say what to change in stage ${changing.n}` : empty ? "State the repair, or ask" : "Ask, or say what to change"}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
          <div className="composer-footer">
            <span className="chat-note">{onTalk ? "Every number is worked by our solver" : "Nothing changes until you tap Apply or Approve"}</span>
            <button className="send-button" type="submit" disabled={!input.trim()} aria-label="Send message"><ArrowUp size={18} /></button>
          </div>
        </form>
      </div>
    </div>
  );
}

type Handlers = { onAgain(): void; onApply(next: RepairDescription | null | undefined): void; onDismiss(): void; onUndo(): void; onPick(row: RepairFound): void; onSolve(): void; onFollow(): void; onCarry(): void;
  onShow(mark: RepairMark): void; onSuggest(suggest: RepairSuggest): void };

/** A repair a public report worked or tested (ADR-0242): told whole under the answer, with its report and page. */
const published = (section: ReferenceSection) => section.id.startsWith("worked-repairs:");

/** An answer, and under a card's numbers that they are not at the load asked for, where they are not. */
function Answer(props: Parameters<typeof AnswerSaid>[0]) {
  const { entry } = props, worked = !entry.problem && !!(entry.suggestion || entry.search || entry.sweep || entry.solved);
  return <><AnswerSaid {...props} />{entry.notAt && worked ? <p className="chat-note" data-testid="repair-chat-not-at">{keepUnits(entry.notAt)}</p> : null}</>;
}

function AnswerSaid({ entry, factor, talk, stale, current, onAgain, onApply, onDismiss, onUndo, onPick, onSolve, onFollow, onCarry, onShow, onSuggest, onExample }: { entry: Said; /** the factor of safety the person stated up to it */ factor: FactorSaid; talk: boolean; stale: boolean; current: boolean; onExample?(): void } & Handlers) {
  const { said } = entry;
  const { href } = useConversation();
  if (said.kind === "suggestion") return <Suggested entry={entry} factor={factor} stale={stale} current={current} onApply={() => onApply(entry.preview?.repair)} onDismiss={onDismiss} onUndo={onUndo} />;
  if (said.kind === "search") return <Searched entry={entry} factor={factor} stale={stale} current={current} onApply={() => onApply(entry.preview?.repair)} onDismiss={onDismiss} onUndo={onUndo} onPick={onPick} />;
  if (said.kind === "preview" || said.kind === "sweep") {
    if (talk && said.kind === "sweep" && !entry.sweep) return entry.problem ? <div className="ac-gap" role="alert" data-testid="repair-gap"><p><strong>{keepUnits(entry.problem)}</strong></p></div>
      : <Doing what="repair" done={[]} now="Working it by hand at each value" />;
    if (entry.problem) return <><h4>{said.kind === "sweep" ? "Not swept" : "Not previewed"}</h4><p className="chat-problem" role="alert" data-testid="repair-chat-problem">{entry.problem}</p></>;
    if (entry.preview) return <Preview preview={entry.preview} factor={factor} outcome={entry.outcome} stale={stale} current={current} onApply={() => onApply(entry.preview?.repair)} onDismiss={onDismiss} onUndo={onUndo} />;
    if (entry.sweep) {
      return <Sweep sweep={entry.sweep} factor={factor} assumed={said.data.assumed === true} worked={{ onAgain, outcome: entry.outcome, stale, current, onApply: () => onApply(entry.sweep?.picked), onDismiss, onUndo }} />;
    }
    const loaded = said.kind === "sweep" && !!(said.data.sweep as { load?: number } | undefined)?.load;
    return (
      <><h4>{said.heading}</h4><p>{keepUnits(said.lines[0])}</p>
        <p className="chat-typing">{said.kind === "preview" ? "Working the repair as it is and as changed…" : loaded ? "Working the repair at every value, then solving the pick as a slice: a few seconds…" : "Working the repair at every value…"}</p></>
    );
  }
  if (said.kind === "checks") {
    return (
      <div className="chat-checks" role="status" data-testid="repair-chat-checks">
        <h4>{said.heading}</h4>
        {said.lines.map((line) => <p key={line}>{keepUnits(line)}</p>)}
        <p className="chat-note">{String(said.data.note ?? "")}</p>
      </div>
    );
  }
  if (said.kind === "solve") return <Solved entry={entry} factor={factor} talk={talk} />;
  if (said.kind === "bond") return <Followed entry={entry} factor={factor} />;
  if (said.kind === "plies") return <Carried entry={entry} factor={factor} />;
  // a section is shown only in the product's own words (ADR-0091): one that names a tool of ours is left out, and its equations and tables
  const references = (entry.references ?? []).filter((s) => !bannedIn(`${s.title}\n${s.text}`).length && prose(s.text).length);
  const reference = said.kind === "reference";
  const first = references[0];
  const heading = reference ? (first ? first.title : entry.waiting ? "Looking in our reference pages…" : "Our pages do not cover that yet") : said.heading;
  return (
    <>
      <AnswerSteps steps={said.steps} />
      <h4 data-testid="repair-chat-heading"><Figured heading={heading} large={!reference && !!said.mark} /></h4>
      {reference && first ? <p>{prose(first.text)[0]}</p> : null}
      {said.kind === "working" ? null : said.lines.map((line) => <p key={line} className={reference ? "chat-note" : undefined}>{keepUnits(line)}</p>)}
      {onExample ? <p><button type="button" className="ac-link" onClick={onExample} data-testid="repair-example-chat">Start from an example</button></p> : null}
      <AnswerWorking working={said.working} open={said.kind === "working"} />
      {reference && !first && !entry.waiting ? <p className="chat-note">Ask why the shear stress peaks where it does, what peel stress is, or what a sweep&apos;s pick means.</p> : null}
      {first ? (
        <details className="chat-details" open={false}>
          <summary>From our pages: {first.document}, {first.title}</summary>
          {prose(first.text).slice(1).map((p) => <p key={p.slice(0, 40)}>{p}</p>)}
          {references.slice(1).filter((s) => !published(s)).map((s) => <p key={s.id} className="chat-note">See also: {s.document}, {s.title}</p>)}
        </details>
      ) : null}
      {references.slice(1).filter(published).map((s) => (
        <details key={s.id} className="chat-details" data-testid="published-repair">
          <summary>A published repair: {s.title}</summary>
          {prose(s.text).map((p) => <p key={p.slice(0, 40)}>{p}</p>)}
        </details>
      ))}
      <AnswerTaps marked={!!said.mark} suggest={said.suggest} onShow={() => said.mark && onShow(said.mark)} onSuggest={() => said.suggest && onSuggest(said.suggest)} />
      <div className="chat-actions">
        {said.offer === "solve" ? <button type="button" className="studio-button" onClick={onSolve} data-testid="repair-chat-solve">Solve the slice</button> : null}
        {said.offer === "bond" ? <button type="button" className="studio-button" onClick={onFollow} data-testid="repair-chat-bond">Follow the bond</button> : null}
        {said.offer === "plies" ? <button type="button" className="studio-button" onClick={onCarry} data-testid="repair-chat-plies">Carry the repair</button> : null}
        {said.offer === "report" ? <Link className="studio-button" href={href(`${REPAIR_HREF}/report`)} target="_blank" rel="noopener">Open the report</Link> : null}
        {said.panel ? <button type="button" className="studio-text-button" onClick={() => openPanel(said.panel!)}>Open {PANEL_TITLES[said.panel] ?? "the step"}</button> : null}
      </div>
    </>
  );
}

/** What the page holds, where it is worked for the repair as it stands; null while it is not. */
const heldNow = (ctx: ReturnType<typeof useRepair>): RepairHeld | null => (ctx.answer && !ctx.stale && !ctx.working ? heldOf(ctx) : null);

/** What a run is of, from the repair kept with it, so that the line goes with the numbers above it when the run is worked again. */
function RunOf({ repair }: { repair: RepairDescription | null }) {
  const line = repair ? repairSolvedFor(repair) : null;
  return line ? <p className="chat-note" data-testid="chat-solved-for">{keepUnits(line)}</p> : null;
}

/** A solve started from the chat: said while it runs, then worded from the solved slice the page holds, or the reason it has none. */
function Solved({ entry, factor, talk }: { entry: Said; factor: FactorSaid; talk: boolean }) {
  const ctx = useRepair(), { solve, solveOf, solveStale, solving, solveProblem, answer, stale } = ctx;
  if (talk && (!entry.solved || solving)) return <Doing what="repair" done={[]} now="Solving the slice with finite elements, a few seconds" />;
  if (!entry.solved || solving) return <><h4>{entry.said.heading}</h4><p className="chat-typing">{entry.said.lines[0]}</p></>;
  if (solveProblem) return <><h4>Not solved</h4><p className="chat-problem" role="alert" data-testid="repair-chat-problem">{solveProblem}</p></>;
  if (!solve || solveStale) return <><h4>The repair changed since</h4><p>Solve the slice again for the repair as it stands.</p></>;
  if (talk) return <SliceCard solve={solve} of={solveOf} factor={factor} held={heldNow(ctx)} worked={answer && !stale ? repairWorked(answer) : null} actions={<button type="button" onClick={showModel} data-testid="repair-slice-show">Show it in FEA</button>} />;
  const words = sliceWords(solve.report);
  return (
    <div data-testid="repair-chat-solved">
      <h4>{words.first ? keepUnits(words.first.replace(/\.$/, "")) : "The slice is solved"}</h4>
      {pliesNotChecked(solve.report) ? <p data-testid="repair-chat-not-checked">{pliesNotChecked(solve.report)}</p> : null}
      <p>{keepUnits(words.shear)}</p>
      <p>{keepUnits(words.peel)}</p>
      <RunNote limit={NOT_THE_STRENGTH} factor={factor} held={heldNow(ctx)} heading={words.first} lines={[words.shear, words.peel]} />
      <RunOf repair={solveOf} />
    </div>
  );
}

/** A run of the bond started from the chat: said while it runs, then worded from the followed bond the page holds, or the reason it
 * has none. */
function Followed({ entry, factor }: { entry: Said; factor: FactorSaid }) {
  const ctx = useRepair(), { bond, bondOf, bondStale, following, bondProblem } = ctx;
  if (!entry.solved || following) return <><h4>{entry.said.heading}</h4><p className="chat-typing">{entry.said.lines[0]}</p></>;
  if (bondProblem) return <><h4>Not followed</h4><p className="chat-problem" role="alert" data-testid="repair-chat-problem">{bondProblem}</p></>;
  if (!bond || bondStale) return <><h4>The repair changed since</h4><p>Follow the bond again for the repair as it stands.</p></>;
  const words = bondWords(bond.report);
  return (
    <div data-testid="repair-chat-followed">
      <h4>{keepUnits(words.headline)}</h4>
      <p>{keepUnits(words.softens)}</p>
      {words.extent ? <p>{keepUnits(words.extent)}</p> : null}
      <RunNote limit={bond.report.let_go ? LET_GO_IS_NOT_THE_STRENGTH : words.short} factor={factor} held={heldNow(ctx)} heading={words.headline} lines={[words.softens]} />
      <RunOf repair={bondOf} />
    </div>
  );
}

/** A run with the plies damaging started from the chat: a job, so the answer follows it as the page does, says what it is doing while
 * it is under way, and is then worded from the run the page holds, or gives the reason it has none. */
function Carried({ entry, factor }: { entry: Said; factor: FactorSaid }) {
  const ctx = useRepair(), { plies, pliesOf, pliesStale, carrying, pliesProblem } = ctx;
  if (pliesProblem) return <><h4>Not carried</h4><p className="chat-problem" role="alert" data-testid="repair-chat-problem">{pliesProblem}</p></>;
  if (!entry.solved || carrying || !plies) return <><h4>{entry.said.heading}</h4><p className="chat-typing">{entry.said.lines[0]}</p></>;
  if (pliesStale) return <><h4>The repair changed since</h4><p>Carry it again for the repair as it stands.</p></>;
  if (pliesUnderWay(plies)) return <><h4>{entry.said.heading}</h4><p className="chat-typing" data-testid="repair-chat-carrying">{pliesProgress(plies)}</p><p className="chat-note">{entry.said.lines[0]}</p></>;
  if (plies.state !== "done" || !plies.report) return <><h4>Not carried</h4><p className="chat-problem" role="alert" data-testid="repair-chat-problem">{plies.message ?? PLIES_NO_ANSWER}</p></>;
  const words = pliesWords(plies.report);
  return (
    <div data-testid="repair-chat-carried">
      <h4>{keepUnits(words.headline)}</h4>
      {words.range ? <p data-testid="repair-chat-range">{keepUnits(words.range)}</p> : null}
      <p>{keepUnits(words.bracket)}</p>
      <p>{keepUnits(words.softens)}</p>
      {words.gives ? <p>{keepUnits(words.gives)}</p> : null}
      {words.unsettled ? <p data-testid="repair-chat-unsettled">{keepUnits(words.unsettled)}</p> : null}
      <RunNote limit={CARRIES_IS_NOT_THE_STRENGTH} factor={factor} held={heldNow(ctx)} heading={words.headline} lines={[words.range, words.bracket, words.softens]} />
      <RunOf repair={pliesOf} />
    </div>
  );
}

/** One change to try (ADR-0165 amendment 1): the change as the heading, the first limit before and after in bold, the basis of the pick
 * and why, then the change's preview card with Apply, and what else was tried under Details. */
function Suggested({ entry, factor, stale, current, onApply, onDismiss, onUndo }: { entry: Said; factor: FactorSaid; stale: boolean; current: boolean; onApply(): void; onDismiss(): void; onUndo(): void }) {
  if (entry.problem) return <><h4>No suggestion right now</h4><p className="chat-problem" role="alert" data-testid="repair-chat-problem">{entry.problem}</p></>;
  if (entry.waiting || !entry.suggestion) return <><h4>{entry.said.heading}</h4>{entry.said.lines.map((l) => <p key={l}>{keepUnits(l)}</p>)}
    {entry.waiting ? <p className="chat-typing">Working each change on a copy of the repair…</p> : null}</>;
  const lines = repairSuggestionLines(entry.suggestion, factor);
  return (
    <div className="chat-suggestion" data-testid="repair-suggestion" data-state={entry.suggestion.state}>
      <h4 data-testid="repair-chat-heading">{keepUnits(lines.heading)}</h4>
      {lines.line ? <p><strong data-testid="repair-suggestion-limits">{keepUnits(lines.line)}</strong></p> : null}
      {lines.basis ? <p className="chat-note" data-testid="repair-suggestion-basis">{keepUnits(lines.basis)}</p> : null}
      {lines.why ? <p>{keepUnits(lines.why)}</p> : null}
      {lines.factor ? <p className="chat-note" data-testid="repair-suggestion-factor">{keepUnits(lines.factor)}</p> : null}
      {entry.preview ? <Preview preview={entry.preview} factor={factor} outcome={entry.outcome} stale={stale} current={current} onApply={onApply} onDismiss={onDismiss} onUndo={onUndo} /> : null}
      {lines.details.length ? (
        <details className="chat-details"><summary>Details</summary>{lines.details.map((d) => <p key={d}>{keepUnits(d)}</p>)}</details>
      ) : null}
    </div>
  );
}

/** A search of many repairs (ADR-0209): how many do better, the rule they are ranked by, each repair in one line with its changes, the one
 * shown as a preview with Apply, a button to show each other, and that a hand calculation ranked them. */
function Searched({ entry, factor, stale, current, onApply, onDismiss, onUndo, onPick }: {
  entry: Said; factor: FactorSaid; stale: boolean; current: boolean; onApply(): void; onDismiss(): void; onUndo(): void; onPick(row: RepairFound): void;
}) {
  if (entry.problem) return <><h4>No search right now</h4><p className="chat-problem" role="alert" data-testid="repair-chat-problem">{entry.problem}</p></>;
  if (entry.waiting || !entry.search) return <><h4>{entry.said.heading}</h4>{entry.said.lines.map((l) => <p key={l}>{keepUnits(l)}</p>)}
    {entry.waiting ? <p className="chat-typing">Working repairs by hand on copies of the repair…</p> : null}</>;
  const search = entry.search;
  const lines = repairSearchLines(search, factor);
  return (
    <div className="chat-suggestion" data-testid="repair-search" data-state={search.state}>
      <h4 data-testid="repair-chat-heading">{keepUnits(lines.heading)}</h4>
      {lines.basis ? <p className="chat-note" data-testid="repair-search-basis">{keepUnits(lines.basis)}</p> : null}
      <p className="chat-note" data-testid="repair-search-factor">{keepUnits(lines.factor)}</p>
      {lines.rows.length ? (
        <ol className="chat-options" data-testid="repair-search-designs">{lines.rows.map((r) => (
          <li key={r.rank} data-picked={r.rank === entry.picked ? "true" : undefined}>
            <p>{keepUnits(r.title)}</p>
            <p className="chat-note"><strong>{keepUnits(r.line)}</strong></p>
            {r.rank !== entry.picked && !entry.outcome ? (
              <button type="button" className="studio-text-button" data-testid="repair-search-show"
                onClick={() => { const row = search.best.find((b) => b.rank === r.rank); if (row) onPick(row); }}>Preview this one</button>
            ) : null}
          </li>
        ))}</ol>
      ) : null}
      {entry.preview ? <Preview preview={entry.preview} factor={factor} outcome={entry.outcome} stale={stale} current={current} onApply={onApply} onDismiss={onDismiss} onUndo={onUndo} /> : null}
      <p className="chat-note" data-testid="repair-search-note">{keepUnits(lines.note)}</p>
    </div>
  );
}

function Preview({ preview, factor, outcome, stale, current, onApply, onDismiss, onUndo }: { preview: RepairChangePreview; factor?: FactorSaid } & Worked) {
  const rows = previewRows(preview);
  return (
    <div data-testid="repair-preview">
      <h4>Preview: {outcome === "applied" ? "applied" : outcome === "undone" ? "undone" : outcome === "dismissed" ? "not applied" : "not applied yet"}</h4>
      <p data-testid="repair-preview-words">{keepUnits(preview.words)}</p>
      <div className="studio-table-scroll">
        <table className="studio-table studio-table-num studio-table-compact" data-testid="repair-preview-table">
          <thead><tr><th scope="col">By the hand calculation</th><th scope="col" className="studio-num-head">As it is</th><th scope="col" className="studio-num-head">Changed</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.label}><th scope="row" className="studio-text-cell">{r.label}</th><td className="studio-num">{r.before}</td>
              <td className="studio-num" data-better={r.better === null ? undefined : String(r.better)}>{r.after}</td></tr>
          ))}</tbody>
        </table>
      </div>
      {previewPlace(preview) ? <p data-testid="repair-preview-place">{previewPlace(preview)}</p> : null}
      {preview.after.elastic_limit_load !== null ? <p className="chat-note">{keepUnits(withFactorSaid(NOT_THE_STRENGTH, factor))}</p> : null}
      <Outcome outcome={outcome} stale={stale} current={current} onApply={onApply} onDismiss={onDismiss} onUndo={onUndo} />
    </div>
  );
}

