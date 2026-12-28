"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { askedBack, planWaits, requestWaits } from "@/lib/kept-plans";
import { KeptEntryView, useKeptTalk, type KeptWordsEntry } from "./conversation";
import { takeHandoff } from "@/lib/handoff";
import { tabStorage } from "@/components/studio/project-context";
import { ArrowUp, CircleAlert, MessagesSquare } from "lucide-react";
import { MAX_MESSAGE, approvePlan, askPlan, assistantInfo, noPlanner, previewWingChange, putProject, readPlan, StudioError, suggestWingChange, searchWingDesigns, wingReferences, type AssistantInfo,
  type Plan, type ReferenceSection } from "@/lib/studio-api";
import { NO_WING_RESULT, suggestionPreview, wingSuggestionLines, type WingSuggestion } from "@/lib/wing-suggestion";
import { wingFoundPreview, wingSearchLines, type WingFound, type WingSearch } from "@/lib/design-search";
import { beforeTheChange, previewBasis, previewRows, previewWarnings, readWingAsk, routeWingAsk, subjectAnswer, wingAnswer, wingElsewhere, withCheck, withSubject, workingAgain, type WingAsk, type WingChangePreview,
  asksWingPlan, WING_ASKS, WING_BEGIN, type WingMark, type WingSaid, type WingSubject, type WingSuggest } from "@/lib/wing-chat";
import { pointsAtPick } from "@/lib/ask-words";
import { newKindFlow, wingRuns, type KindFlow } from "@/lib/plan-kinds";
import { isUuid, uploadOf } from "@/lib/project-store";
import { wingKey } from "@/lib/wing-versions";
import { bannedIn, sectionProse as prose } from "@/lib/studio-copy";
import type { WingDescription, WingFeCheck } from "@/lib/wing";
import { AnswerSteps, AnswerTaps, ChatSubject, Figured } from "./answer-steps";
import { keepUnits } from "@/lib/number-format";
import { AnswerWorking } from "./answer-working";
import { useModelMarks } from "./model-mark";
import { OPENING, useWing } from "./wing-context";
import { WingPlanCard } from "./wing-plan";
import { StageCard } from "./stage-card";
import { wingProposals, type WingProposal } from "@/lib/wing-proposal";
import { advanceRequest, approvedOnward, askRequest, changeStage, currentStage, movesOn, noStages, readRequest, type AgentRequest } from "@/lib/agent-requests";
import { typedMessage } from "@/lib/message-text";
import { openPanel } from "./panels/step-panel";
import { useEarlyWords } from "@/components/use-early-words";

const PANEL_TITLES: Record<string, string> = {
  "wing-layup": "Layup", "wing-material": "Material", "wing-loads": "Loads", "wing-geometry": "Geometry", "wing-shape": "Shape for CAD",
};

type Entry =
  /** said before the wing was opened again (ADR-0235), in the words it had */
  | KeptWordsEntry
  | { id: number; role: "user"; text: string }
  | {
    id: number; role: "assistant"; message: string; said: WingSaid;
    /** a change: the wing it was previewed on, the preview once the API answers, and what the engineer did with it */
    from?: WingDescription; preview?: WingChangePreview; outcome?: "applied" | "dismissed";
    /** one change to try (ADR-0165): the API's answer; its pick is `preview` */
    suggestion?: WingSuggestion;
    /** a search of many designs (ADR-0209): the API's answer and the rank of the design shown as `preview` */
    search?: WingSearch; picked?: number;
    /** the sections of our pages the question's words find, once the API answers */
    references?: ReferenceSection[];
    problem?: string; waiting?: boolean;
  }
  /** a sentence planned by the API (ADR-0144, step 5), its card and where it stands; `said` is the message as typed */
  | { id: number; role: "plan"; said: string; flow: KindFlow }
  /** a sentence worked as stages of agents (ADR-0191): the request as the API holds it, and each working stage's plan as the page
   * carries it, by the stage's number */
  | { id: number; role: "request"; said: string; request: AgentRequest; flows: Record<number, KindFlow>; problem: string | null; approved: boolean }
  /** a plan that could not be made, in the page's words */
  | { id: number; role: "problem"; title: string; text: string };

/** Whether an entry comes back as it was: a message, or a plan or a request still waiting. */
const goesOn = (e: Entry): boolean => e.role === "user" || (e.role === "plan" && planWaits(e.flow)) || (e.role === "request" && requestWaits(e.request, e.flows));

/** What the engineer said before, oldest first: a factor of safety named there is told from the one the wing was judged at. */
const saidBefore = (entries: readonly Entry[]): string[] => entries.flatMap((e) => (e.role === "user" ? [e.text] : []));

/** The answer to words that only asked for a wing: the page they opened is it. */
const OPENED: WingSaid = { kind: "opened", heading: "Wing analysis", lines: ["Say what to change in the wing shown here, or ask about it."], data: {} };

/** Asks whose answer the reference pages explain, beside the wing's own facts. */
const EXPLAINED = new Set(["reference", "rule-limit", "rules", "strengths"]);

/** The check a plan started, as the page follows one: the approval's own answer for it, or, when that cannot be read, the job by its id. */
function planCheck(check: WingFeCheck | null, plan: Plan): WingFeCheck | null {
  if (check) return check;
  return plan.job ? { job_id: plan.job, state: "queued", wing: null, started_at: plan.approved_at ?? "", finished_at: null, stage: null, stages_done: [], stages: [],
    message: null, run_id: null, report: null } : null;
}

/** The wing's chat (ADR-0128), under the answer in words: a change of plies is read from the message and previewed by the engine on a copy
 * of the wing, which changes only when the engineer taps Apply (a new version, by the assistant, with the message); a question about the
 * wing is answered from the engine's report the page holds; a question of why, how or which test from our reference pages. Where a model
 * reads and the wing project is kept, a sentence of a change of plies and a run, a check or an answer is planned by the API (ADR-0144,
 * step 5) and shown on the plan's card, approved once; one change alone stays with the patterns and the Apply tap. What the patterns
 * cannot read is said plainly, with examples. */
export function WingChat() {
  const { apiBaseUrl, project, kept, keepProject, wing, answer, answered, stale, problem, replace, versions, adoptPlan, setProposals, feCheck, feCheckStale } = useWing();
  // a result is said of the wing it was worked from: the steps may state another since, refused or still being worked
  const behind = stale && answer !== null && answered !== null && wingKey(answered) !== wingKey(wing), worked = behind ? answered : wing;
  const ofWorked = (said: WingSaid): WingSaid => (behind ? beforeTheChange(said) : said);
  const freshCheck = feCheck?.state === "done" && !feCheckStale && !behind ? feCheck.report : null; // a check of this wing, not of one before it
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const [model, setModel] = useState<AssistantInfo | null>(null);
  const [modelKnown, setModelKnown] = useState(!apiBaseUrl);
  const [planning, setPlanning] = useState(false);
  const next = useRef(1);
  const composer = useRef<HTMLTextAreaElement>(null);
  useEarlyWords(composer, setInput);
  const plannerOff = useRef(false); // no planner here, or the day's plans are used: messages are read as before
  const planAsking = useRef<string | null>(null); // the sentence a plan's question back belongs to
  const stagesOff = useRef(false); // requests are not worked as stages here: a sentence is planned as before
  const driving = useRef(new Set<number>()); // the requests the page is asking the next step of
  // the waiting stage the next message changes (ADR-0191 amendment 7): its request's entry and the stage's number
  const [changing, setChanging] = useState<{ id: number; n: number } | null>(null);
  const live = useRef({ entries, project });
  live.current = { entries, project };
  // one selection with the 3D wing (results plan, slice 5; ADR-0159): an answer that points at a part marks it there, and a part asked
  // about from the model is answered here and becomes the subject of the questions after it
  const marks = useModelMarks<WingMark, WingSubject>();
  const subject = marks.subject;
  // a message just sent is brought to the top of the column, so its answer is read from its first line, as the repair's chat does: again
  // when its answer arrives, since a short column cannot bring the message up until the answer below it has grown it
  const newest = useRef<HTMLDivElement>(null);
  const asked = entries.filter((e) => e.role === "user").length;
  const arrived = entries.filter((e) => e.role !== "user" && !(e.role === "assistant" && e.waiting)).length;
  useEffect(() => { if (asked) newest.current?.scrollIntoView({ block: "start", behavior: "auto" }); }, [asked, arrived]);
  const lastAsked = [...entries].reverse().find((e) => e.role === "user")?.id;
  const update = (id: number, change: Partial<Extract<Entry, { role: "assistant" }>>) =>
    setEntries((list) => list.map((e) => (e.id === id && e.role === "assistant" ? { ...e, ...change } : e)));
  const updatePlanFlow = useCallback((id: number, change: (flow: KindFlow) => KindFlow) =>
    setEntries((list) => list.map((e) => (e.id === id && e.role === "plan" ? { ...e, flow: change(e.flow) } : e))), []);
  const updateStageFlow = useCallback((id: number, n: number, change: (flow: KindFlow) => KindFlow) =>
    setEntries((list) => list.map((e) => (e.id === id && e.role === "request" && e.flows[n] ? { ...e, flows: { ...e.flows, [n]: change(e.flows[n]) } } : e))), []);
  const nextId = () => { next.current += 1; return next.current; };
  const talk = useKeptTalk<Entry>("wing", entries, setEntries, { nextId, restore: (e) => (goesOn(e) ? e : null), words: (e) => !goesOn(e),
    onRestored: (back) => {
      planAsking.current = askedBack(back) ?? planAsking.current;
      for (const e of back) if (e.role === "request" && movesOn(e.request)) void drive(e.id, e.request);
    } });
  // a wing asked about is work to come back to, though none of its values was changed
  const begun = entries.some((e) => e.role === "user");
  useEffect(() => { if (begun && !kept) keepProject(); }, [begun, kept, keepProject]);

  // what a stage's plan proposes and nobody has approved is drawn dashed on the model and the tree (ADR-0191 amendment 3), until the
  // stage is approved, set aside or the chat is left
  useEffect(() => {
    const open: WingProposal[] = [];
    for (const e of entries) {
      if (e.role !== "request") continue;
      for (const stage of e.request.stages) {
        const flow = e.flows[stage.n];
        if (flow && (flow.stage === "proposed" || flow.stage === "approving")) open.push(...wingProposals(flow.plan, stage.stepAgents));
      }
    }
    setProposals(open);
  }, [entries, setProposals]);
  useEffect(() => () => setProposals([]), [setProposals]);

  useEffect(() => {
    if (!apiBaseUrl) return;
    let current = true;
    void assistantInfo(apiBaseUrl).then((info) => { if (current) { setModel(info); setModelKnown(true); } });
    return () => { current = false; };
  }, [apiBaseUrl]);

  // a message carried from another page (a first draft applied on the CAD page, ADR-0163, or "send it to FEA" with more said) is sent
  // once, as typed here, when the page knows whether a model reads here, has opened its wing and has the engine's answer to it (or its
  // refusal): asked earlier, "check its margins" was answered "the wing is being worked" while the first answer was on its way
  const carried = useRef(false);
  useEffect(() => {
    if (carried.current || !modelKnown || project.id === OPENING.id || (stale && !problem)) return;
    carried.current = true;
    const { prompt, setUp } = takeHandoff(tabStorage());
    if (setUp && setUp !== prompt) { // words that only asked for a wing (ADR-0124 amendment 1) head the talk, answered by the page they opened
      const asked = nextId(), answered = nextId();
      setEntries((list) => [...list, { id: asked, role: "user", text: setUp }, { id: answered, role: "assistant", message: setUp, said: OPENED }]);
    }
    if (prompt) send(prompt);
  }, [modelKnown, project.id, stale, problem]); // eslint-disable-line react-hooks/exhaustive-deps

  // a part asked about from the model: its own numbers, as the model gives them, answered here
  useEffect(() => {
    const asked = marks.asked;
    if (!asked) return;
    next.current += 2;
    const id = next.current;
    setEntries((list) => [...list, { id: id - 1, role: "user", text: `Tell me about the ${asked.subject.title.charAt(0).toLowerCase()}${asked.subject.title.slice(1)}` },
      { id, role: "assistant", message: asked.subject.title, said: ofWorked(subjectAnswer(asked.subject, worked, saidBefore(live.current.entries), answer?.report ?? null, freshCheck)) }]);
  }, [marks.asked?.n]); // eslint-disable-line react-hooks/exhaustive-deps -- once for each part asked about

  function send(typed?: string) {
    const message = typedMessage(typed ?? input);
    if (!message) return;
    if (typed === undefined) setInput("");
    if (changing) { void changeFor(message, changing); return; }
    const read = readWingAsk(message);
    const stress = read.route === "wing-result" && read.topic === "stress"; // "the stress here" is its check's ply stress, answered below for the part
    if (subject && !stress && !wingElsewhere({ ...read, text: message }, worked) && (pointsAtPick(message) || read.route === "wing-unread")) { // "its margin", "tell me more": the part picked
      next.current += 2;
      const id = next.current;
      const said = ofWorked(subjectAnswer(subject, worked, saidBefore(live.current.entries), answer?.report ?? null, freshCheck));
      setEntries((list) => [...list, { id: id - 1, role: "user", text: message }, { id, role: "assistant", message, said }]);
      if (said.mark) marks.show(said.mark);
      return;
    }
    const planner = !!apiBaseUrl && !!model?.proposes && kept && isUuid(project.id) && !plannerOff.current;
    const asked = planAsking.current; // a plan's question back is answered by this message
    planAsking.current = null;
    if (planner && asked) { void planFor(message, `${asked.replace(/[.\s]+$/, "")}. ${message}`); return; }
    const ask: WingAsk = withSubject(routeWingAsk(message, planner, model?.stages === true && !stagesOff.current), subject);
    if (ask.route === "wing-plan") { void planFor(message, message); return; }
    answerUsual(message, ask);
  }

  /** A message read by the page's own patterns, as before the planner. */
  function answerUsual(message: string, ask: WingAsk = withSubject(readWingAsk(message), subject)) {
    const ofSteps = ask.route === "wing-search" || ask.route === "wing-suggest"; // these start from the steps as they stand
    const elsewhere = answer?.report ? wingElsewhere(ask, ofSteps ? wing : worked) : null; // asked of another wing than the one worked (ADR-0128 amendment 5)
    if (!elsewhere && ask.route === "wing-search") { searchFor(message, wing); return; } // the best 3 of a bounded search (ADR-0209), nothing applied
    if (!elsewhere && ask.route === "wing-suggest") { suggestFor(message, wing, true); return; } // one change to try (ADR-0165), worked by the engine
    // "show me the working" after an answer that has one is that answer's working (ADR-0160)
    const last = [...live.current.entries].reverse().find((e): e is Extract<Entry, { role: "assistant" }> => e.role === "assistant" && !!e.said.working);
    const said = (ofSteps ? (as: WingSaid) => as : ofWorked)(elsewhere ?? workingAgain(ask, last?.said ?? null, saidBefore(live.current.entries)) ?? withCheck(wingAnswer(ask, answer?.report ?? null, worked, saidBefore(live.current.entries)), ask,
      freshCheck, worked, answer?.report ?? null)); // a check of this wing that finds it short leads
    if (said.mark) marks.show(said.mark); // the part it names, picked on the model with its numbers
    next.current += 2;
    const id = next.current;
    const entry: Entry = { id, role: "assistant", message, said, waiting: said.kind === "preview" || (EXPLAINED.has(said.kind) && !!apiBaseUrl) };
    if (said.kind === "preview") entry.from = wing;
    setEntries((list) => [...list, { id: id - 1, role: "user", text: message }, entry]);
    if (ask.route === "wing-change" && ask.change) {
      if (!apiBaseUrl) { update(id, { waiting: false, problem: "The analysis service is not set up on this page." }); return; }
      previewWingChange(apiBaseUrl, wing, ask.change)
        .then((preview) => update(id, { preview, waiting: false }))
        .catch((error) => update(id, { waiting: false, problem: error instanceof StudioError ? error.message : "The change could not be previewed. Try again." }));
    } else if (EXPLAINED.has(said.kind) && apiBaseUrl) {
      wingReferences(apiBaseUrl, message)
        .then((references) => update(id, { references, waiting: false }))
        .catch(() => update(id, { references: [], waiting: false }));
    }
  }

  /** One change to try (ADR-0165): the engine works the wing by hand, its rules offer plies for the check that governs, each worked on a
   * copy, and the pick comes back as a preview the engineer applies or not. Asked in words, or unasked once a plan's run is shown. */
  function suggestFor(message: string, on: WingDescription, echo: boolean) {
    next.current += 2;
    const id = next.current;
    const worked = !!answer?.report || !echo;
    const said = worked ? { kind: "suggestion", heading: "Finding one change to try…", lines: [], data: {} }
      : { kind: "suggestion", heading: NO_WING_RESULT.heading, lines: [NO_WING_RESULT.line], data: {} };
    const entry: Entry = { id, role: "assistant", message, said, from: on, waiting: worked };
    setEntries((list) => [...list, ...(echo ? [{ id: id - 1, role: "user" as const, text: message }] : []), entry]);
    if (!worked) return;
    if (!apiBaseUrl) { update(id, { waiting: false, problem: "The analysis service is not set up on this page." }); return; }
    suggestWingChange(apiBaseUrl, on)
      .then((suggestion) => update(id, { suggestion, preview: suggestionPreview(suggestion) ?? undefined, waiting: false }))
      .catch((error) => update(id, { waiting: false, problem: error instanceof StudioError ? error.message : "No change could be worked out right now. Try again." }));
  }

  /** A search of many designs (ADR-0209): the engine combines its rules' changes round after round on copies of the wing, and the best 3
   * come back; the first is shown as a preview, the engineer may show another, and Apply applies the one shown. */
  function searchFor(message: string, on: WingDescription) {
    next.current += 2;
    const id = next.current;
    const worked = !!answer?.report;
    const said = worked ? { kind: "search", heading: "Searching for better designs…", lines: [], data: {} }
      : { kind: "search", heading: NO_WING_RESULT.heading, lines: [NO_WING_RESULT.line], data: {} };
    setEntries((list) => [...list, { id: id - 1, role: "user" as const, text: message }, { id, role: "assistant", message, said, from: on, waiting: worked }]);
    if (!worked) return;
    if (!apiBaseUrl) { update(id, { waiting: false, problem: "The analysis service is not set up on this page." }); return; }
    searchWingDesigns(apiBaseUrl, on)
      .then((search) => update(id, { search, picked: search.best[0]?.rank, preview: search.best[0] ? wingFoundPreview(search, search.best[0]) : undefined, waiting: false }))
      .catch((error) => update(id, { waiting: false, problem: error instanceof StudioError ? error.message : "No search could be run right now. Try again." }));
  }

  /** A sentence planned by the API on the wing project as it stands (ADR-0144, step 5): the project goes to the server first, so the plan is
   * worked out on the wing the page shows. With no planner here the sentence is read as before, and the planner is not asked again this
   * session. `said` is the message as typed, null when a plan is asked again from its card; `ask` is the sentence planned. */
  async function planFor(said: string | null, ask: string) {
    const echo = said === null ? null : nextId();
    if (echo !== null) setEntries((list) => [...list, { id: echo, role: "user", text: said! }]);
    const asking = said !== null && said !== ask; // the answer to a question back, planned with the sentence it belongs to
    const usual = (off = true) => {
      if (off) plannerOff.current = true;
      if (echo !== null) setEntries((list) => list.filter((e) => e.id !== echo));
      answerUsual(said ?? ask);
    };
    setPlanning(true);
    const held = live.current.project;
    let plan: Plan;
    try {
      await putProject(apiBaseUrl, held.id, uploadOf(held));
      // where requests are worked as stages (ADR-0191), the sentence is listed as stages of agents first; a sentence that cannot be
      // listed, and an API that lists none, are planned as before
      if (model?.stages === true && !stagesOff.current) {
        let request: AgentRequest | null = null;
        try { request = await askRequest(apiBaseUrl, held.id, ask); }
        catch (error) { if (noStages(error)) stagesOff.current = true; else throw error; }
        if (request && (request.stages.length || request.state === "question")) {
          setPlanning(false);
          if (request.state === "question") planAsking.current = ask;
          const id = nextId();
          setEntries((list) => [...list, { id, role: "request", said: said ?? ask, request, flows: {}, problem: null, approved: false }]);
          void drive(id, request);
          return;
        }
      }
      // a sentence only the stages could carry (a change left to the engine, then a run) is no plan of one planner: read as before
      if (!asksWingPlan(ask) && !asking) { setPlanning(false); usual(false); return; }
      plan = await askPlan(apiBaseUrl, held.id, ask);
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
    setEntries((list) => [...list, { id: nextId(), role: "plan", said: said ?? ask, flow: newKindFlow(plan) }]);
  }

  /** A request's next steps asked one at a time (ADR-0191), until a stage's plan waits for the engineer or the request has ended: a
   * stage that only reads is read at once, any other is planned and shown for approval inside its row. A request that moved on
   * meanwhile (409) is read again. */
  async function drive(id: number, from: AgentRequest) {
    if (driving.current.has(id)) return;
    driving.current.add(id);
    const held = live.current.project;
    let request = from;
    const show = (now: AgentRequest, problem: string | null = null) => setEntries((list) => list.map((e) => {
      if (e.id !== id || e.role !== "request") return e;
      const flows = { ...e.flows };
      for (const stage of now.stages) if (stage.plan && !flows[stage.n] && stage.plan.state === "proposed") flows[stage.n] = newKindFlow(stage.plan);
      return { ...e, request: now, flows, problem };
    }));
    try {
      for (let steps = 0; movesOn(request) && steps < 24; steps += 1) {
        try { request = await advanceRequest(apiBaseUrl, held.id, request.id); }
        catch (error) {
          if (!(error instanceof StudioError && error.status === 409)) throw error;
          request = await readRequest(apiBaseUrl, held.id, request.id);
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

  /** A stage's plan has ended on the page, every step reported: the request is asked to close the stage and go on. The last report may
   * still be on its way, so a stage found open is asked again a few times. */
  async function closeStage(id: number, n: number) {
    const held = live.current.project;
    for (let tries = 0; tries < 6; tries += 1) {
      const entry = live.current.entries.find((e) => e.id === id);
      if (!entry || entry.role !== "request") return;
      const at = currentStage(entry.request);
      if (entry.request.state !== "waiting" || at?.n !== n) return;
      if (driving.current.has(id)) return;
      let request: AgentRequest;
      try { request = await advanceRequest(apiBaseUrl, held.id, entry.request.id); }
      catch { await new Promise((resolve) => window.setTimeout(resolve, 1500)); continue; }
      if (request.state !== "waiting" || currentStage(request)?.n !== n) { void drive(id, request); if (!movesOn(request)) setEntries((list) => list.map((e) => (e.id === id && e.role === "request" ? { ...e, request } : e))); return; }
      await new Promise((resolve) => window.setTimeout(resolve, 1500));
    }
  }

  /** The plan approved (ADR-0144, step 5): the server makes the changes of plies, works the wing by hand and starts the check; the page
   * takes the wing it left as a version by the assistant with the sentence as why, shows the hand calculation and follows the check. A
   * wing changed since the plan (409) changes nothing, and the plan can be made again. A stage's plan (ADR-0191) is approved the same
   * way, once for the stage. */
  async function approve(id: number, stage?: number) {
    const entry = live.current.entries.find((e) => e.id === id);
    const flow = entry?.role === "plan" && stage === undefined ? entry.flow : entry?.role === "request" && stage !== undefined ? entry.flows[stage] : undefined;
    if (!flow || flow.stage !== "proposed") return;
    // one approval a request (ADR-0191 amendment 8): the stages after this one are approved by the page as their plans arrive
    if (stage !== undefined) setEntries((list) => list.map((e) => (e.id === id && e.role === "request" && !e.approved ? { ...e, approved: true } : e)));
    const plan = flow.plan;
    const held = live.current.project;
    const updateFlow = (_: number, change: (flow: KindFlow) => KindFlow) => (stage === undefined ? updatePlanFlow(id, change) : updateStageFlow(id, stage, change));
    updateFlow(id, (f) => ({ ...f, stage: "approving", problem: null, since: Date.now() }));
    try {
      const approval = await approvePlan(apiBaseUrl, held.id, plan.id, plan.base);
      const left = approval.project.content.wing;
      if (!left || typeof left !== "object" || Array.isArray(left)) throw new StudioError("The changed wing could not be read. Reload the page to see it.");
      const runs = wingRuns(approval.runs);
      adoptPlan({ wing: left as WingDescription, why: plan.ask, answer: runs.analyze, check: planCheck(runs.check, approval.plan) });
      updateFlow(id, (f) => ({ ...f, stage: "approved", plan: approval.plan, runs: approval.runs, check: planCheck(runs.check, approval.plan),
        left: wingKey(left as WingDescription) }));
      // the plan's result, then one change to try (ADR-0165); a stage's result is the request's to go on from
      if (runs.analyze && stage === undefined) suggestFor("One change to try", left as WingDescription, false);
    } catch (error) {
      if (error instanceof StudioError && error.status === 409) {
        let now: Plan | null = null;
        try { now = await readPlan(apiBaseUrl, held.id, plan.id); } catch { /* said as a changed wing */ }
        const already = now !== null && (now.approved_at !== null || !["proposed", "question"].includes(now.state));
        updateFlow(id, (f) => ({ ...f, stage: "stale", problem: already ? "This plan was approved already."
          : "The wing changed since this plan was made, so nothing was changed. Plan it again on the wing as it is now." }));
        return;
      }
      updateFlow(id, (f) => ({ ...f, stage: "proposed", problem: error instanceof StudioError ? error.message : "The plan could not be approved. Try again." }));
    }
  }

  /** A waiting stage planned again with what the engineer typed (ADR-0191 amendment 7): the plan that comes back takes the place of
   * the one that waited, inside the stage's row. A change that could not be planned leaves the stage as it was, with the reason. */
  async function changeFor(message: string, at: { id: number; n: number }) {
    setChanging(null);
    const entry = live.current.entries.find((e) => e.id === at.id);
    if (!entry || entry.role !== "request") return;
    setEntries((list) => [...list, { id: nextId(), role: "user", text: message }]);
    setPlanning(true);
    try {
      const request = await changeStage(apiBaseUrl, live.current.project.id, entry.request.id, at.n, message);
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

  /** The sentence planned back in the message box, to change and send again. */
  function edit(id: number, said: string, stage?: number) {
    const put = (f: KindFlow): KindFlow => (f.stage === "proposed" ? { ...f, stage: "edited" } : f);
    if (stage === undefined) updatePlanFlow(id, put); else updateStageFlow(id, stage, put);
    setInput(said);
    window.setTimeout(() => composer.current?.focus(), 0);
  }

  function apply(entry: Extract<Entry, { role: "assistant" }>) {
    if (!entry.preview) return;
    versions.attribute("assistant", entry.message); // the version this makes says who made it and from which message
    replace(entry.preview.wing);
    update(entry.id, { outcome: "applied" });
  }

  return (
    <div className="wing-chat" data-testid="wing-chat" ref={talk}>
      {entries.length || planning ? (
        <div className="wing-chat-scroll" aria-live="polite" aria-relevant="additions">
          {entries.map((e) => e.role === "kept" ? <KeptEntryView key={e.id} kept={e.kept} /> : e.role === "user"
            ? <div className="chat-user" key={e.id} data-entry={e.id} ref={e.id === lastAsked ? newest : undefined}>{e.text}</div>
            : (
              <div className="chat-assistant" key={e.id} data-entry={e.id} data-testid="wing-chat-answer" data-kind={e.role === "assistant" ? e.said.kind : e.role}>
                <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
                <div>
                  {e.role === "plan" ? (
                    <WingPlanCard flow={e.flow} onFlow={(change) => updatePlanFlow(e.id, change)} onApprove={() => void approve(e.id)} onEdit={() => edit(e.id, e.flow.plan.ask)}
                      onPlanAgain={() => void planFor(null, e.flow.plan.ask)} onUsual={() => answerUsual(e.said)} />
                  ) : e.role === "request" ? (
                    <StageCard request={e.request} problem={e.problem} approved={e.approved} changing={changing?.id === e.id ? changing.n : null} onKeep={() => setChanging(null)} planOf={(stage) => (e.flows[stage.n] ? (
                      <WingPlanCard flow={e.flows[stage.n]} onFlow={(change) => updateStageFlow(e.id, stage.n, change)} onApprove={() => void approve(e.id, stage.n)}
                        onEdit={() => beginChange(e.id, stage.n)} onPlanAgain={() => void planFor(null, e.request.ask)} onUsual={() => answerUsual(e.said)}
                        stage={{ agents: stage.stepAgents, onEnded: () => void closeStage(e.id, stage.n) }} />
                    ) : null)} />
                  ) : e.role === "problem" ? (
                    <><h4>{e.title}</h4><p className="chat-problem" role="alert" data-testid="plan-failed">{e.text}</p></>
                  ) : (
                    <Answer entry={e} stale={!!e.from && wingKey(e.from) !== wingKey(wing)} onApply={() => apply(e)} onDismiss={() => update(e.id, { outcome: "dismissed" })}
                      onPick={(row) => e.search && update(e.id, { picked: row.rank, preview: wingFoundPreview(e.search, row) })}
                      onShow={(mark) => marks.show(mark)} onSuggest={(suggest) => (suggest.message ? send(suggest.message) : suggest.panel ? openPanel(suggest.panel) : undefined)} />
                  )}
                  {e.role === "assistant" && e.said.solvedFor && !e.waiting ? <p className="chat-note" data-testid="chat-solved-for">{keepUnits(e.said.solvedFor)}</p> : null}
                </div>
              </div>
            ))}
          {planning ? (
            <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
              <div><p className="chat-typing" data-testid="chat-planning">Planning the steps…</p></div></div>
          ) : null}
        </div>
      ) : (
        <div className="wing-chat-scroll ac-start" data-testid="wing-chat-begin"><h2>Ask, or say what to change</h2><p>{WING_BEGIN}</p>
          <div className="ac-next">{WING_ASKS.map((ask) => <button key={ask} type="button" onClick={() => send(ask)}>{ask}</button>)}</div></div>
      )}
      <div className="chat-foot">
        <ChatSubject subject={subject} whole="the whole wing" onClear={() => marks.setSubject(null)} />
        <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <textarea ref={composer} aria-label="Message the wing assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
            placeholder={changing ? `Say what to change in stage ${changing.n}, e.g. “make it 4 plies”` : "Ask about the wing, or one change, e.g. “add 2 0° plies to the spar caps from the root to 40% span”"}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
          <div className="composer-footer">
            <span className="chat-note">Nothing changes until you tap Apply or Approve</span>
            <button className="send-button" type="submit" disabled={!input.trim()} aria-label="Send message"><ArrowUp size={18} /></button>
          </div>
        </form>
      </div>
    </div>
  );
}

function Answer({ entry, stale, onApply, onDismiss, onPick, onShow, onSuggest }: {
  entry: Extract<Entry, { role: "assistant" }>; stale: boolean; onApply(): void; onDismiss(): void; onPick(row: WingFound): void; onShow(mark: WingMark): void;
  onSuggest(suggest: WingSuggest): void;
}) {
  const { said, preview } = entry;
  if (said.kind === "suggestion") return <Suggested entry={entry} stale={stale} onApply={onApply} onDismiss={onDismiss} />;
  if (said.kind === "search") return <Searched entry={entry} stale={stale} onApply={onApply} onDismiss={onDismiss} onPick={onPick} />;
  if (said.kind === "preview") {
    if (entry.problem) return <><h4>Not previewed</h4><p className="chat-problem" role="alert">{entry.problem}</p></>;
    if (!preview) return <><h4>{said.heading}</h4><p>{keepUnits(said.lines[0])}</p><p className="chat-typing">Working the wing as it is and as changed…</p></>;
    return <Preview preview={preview} outcome={entry.outcome} stale={stale} onApply={onApply} onDismiss={onDismiss} />;
  }
  // a section is shown only in the product's own words (ADR-0091): one that names a tool of ours is left out, and its equations and tables
  const references = (entry.references ?? []).filter((s) => !bannedIn(`${s.title}\n${s.text}`).length && prose(s.text).length);
  const reference = said.kind === "reference";
  const first = references[0];
  const heading = reference ? (first ? first.title : entry.waiting ? "Looking in our reference pages…" : "Our pages do not cover that yet") : said.heading;
  return (
    <>
      <AnswerSteps steps={said.steps} />
      <h4 data-testid="wing-chat-heading"><Figured heading={heading} large={!reference && !!said.mark} /></h4>
      {reference && first ? <p>{prose(first.text)[0]}</p> : null}
      {(said.kind === "working" ? said.lines.filter((line) => line !== said.working?.where && !said.working?.words.includes(line)) : said.lines).map((line) => <p key={line} className={reference ? "chat-note" : undefined}>{keepUnits(line)}</p>)}
      <AnswerWorking working={said.working} open={said.kind === "working"} />
      {reference && !first && !entry.waiting ? <p className="chat-note">Ask about a design rule, a test method or an allowable, for example “what ply drop ratio should I use?”.</p> : null}
      {first ? (
        <details className="chat-details" open={false}>
          <summary>{reference ? `From our pages: ${documentName(first.document)}, ${first.title}` : `Why: ${documentName(first.document)}, ${first.title}`}</summary>
          {prose(first.text).slice(reference ? 1 : 0).map((p) => <p key={p.slice(0, 40)}>{p}</p>)}
          {references.slice(1).map((s) => <p key={s.id} className="chat-note">See also: {documentName(s.document)}, {s.title}</p>)}
        </details>
      ) : null}
      <AnswerTaps marked={!!said.mark} suggest={said.suggest} onShow={() => said.mark && onShow(said.mark)} onSuggest={() => said.suggest && onSuggest(said.suggest)} />
      {said.panel ? <button type="button" className="studio-text-button" onClick={() => openPanel(said.panel!)}>Open {PANEL_TITLES[said.panel] ?? "the step"}</button> : null}
    </>
  );
}

/** One change to try (ADR-0165): the change as the heading, the lowest margin before and after with the mass added in bold, the basis of
 * the pick and why, then the change's preview card with Apply, and what else was tried under Details. */
function Suggested({ entry, stale, onApply, onDismiss }: { entry: Extract<Entry, { role: "assistant" }>; stale: boolean; onApply(): void; onDismiss(): void }) {
  if (entry.problem) return <><h4>No suggestion right now</h4><p className="chat-problem" role="alert">{entry.problem}</p></>;
  if (entry.waiting || !entry.suggestion) return <><h4>{entry.said.heading}</h4>{entry.said.lines.map((l) => <p key={l}>{keepUnits(l)}</p>)}
    {entry.waiting ? <p className="chat-typing">Working each change on a copy of the wing…</p> : null}</>;
  const lines = wingSuggestionLines(entry.suggestion);
  return (
    <div className="chat-suggestion" data-testid="wing-suggestion" data-state={entry.suggestion.state}>
      <h4 data-testid="wing-chat-heading">{keepUnits(lines.heading)}</h4>
      {lines.line ? <p><strong data-testid="wing-suggestion-margins">{keepUnits(lines.line)}</strong></p> : null}
      {lines.basis ? <p className="chat-note" data-testid="wing-suggestion-basis">{keepUnits(lines.basis)}</p> : null}
      {lines.why ? <p>{keepUnits(lines.why)}</p> : null}
      {entry.preview ? <Preview preview={entry.preview} outcome={entry.outcome} stale={stale} onApply={onApply} onDismiss={onDismiss} /> : null}
      {lines.details.length ? (
        <details className="chat-details"><summary>Details</summary>{lines.details.map((d) => <p key={d}>{keepUnits(d)}</p>)}</details>
      ) : null}
    </div>
  );
}

/** A search of many designs (ADR-0209): how many do better, the rule they are ranked by, each design in one line with its changes, the
 * one shown as a preview with Apply, a button to show each other, and that a hand calculation ranked them. */
function Searched({ entry, stale, onApply, onDismiss, onPick }: {
  entry: Extract<Entry, { role: "assistant" }>; stale: boolean; onApply(): void; onDismiss(): void; onPick(row: WingFound): void;
}) {
  if (entry.problem) return <><h4>No search right now</h4><p className="chat-problem" role="alert">{entry.problem}</p></>;
  if (entry.waiting || !entry.search) return <><h4>{entry.said.heading}</h4>{entry.said.lines.map((l) => <p key={l}>{keepUnits(l)}</p>)}
    {entry.waiting ? <p className="chat-typing">Working designs by hand on copies of the wing…</p> : null}</>;
  const lines = wingSearchLines(entry.search);
  const search = entry.search;
  return (
    <div className="chat-suggestion" data-testid="wing-search" data-state={search.state}>
      <h4 data-testid="wing-chat-heading">{keepUnits(lines.heading)}</h4>
      {lines.basis ? <p className="chat-note" data-testid="wing-search-basis">{keepUnits(lines.basis)}</p> : null}
      {lines.rows.length ? (
        <ol className="chat-options" data-testid="wing-search-designs">{lines.rows.map((r) => (
          <li key={r.rank} data-picked={r.rank === entry.picked ? "true" : undefined}>
            <p>{keepUnits(r.title)}</p>
            <p className="chat-note"><strong>{keepUnits(r.line)}</strong></p>
            {r.rank !== entry.picked && !entry.outcome ? (
              <button type="button" className="studio-text-button" data-testid="wing-search-show"
                onClick={() => { const row = search.best.find((b) => b.rank === r.rank); if (row) onPick(row); }}>Preview this one</button>
            ) : null}
          </li>
        ))}</ol>
      ) : null}
      {entry.preview ? <Preview preview={entry.preview} outcome={entry.outcome} stale={stale} onApply={onApply} onDismiss={onDismiss} /> : null}
      <p className="chat-note" data-testid="wing-search-note">{keepUnits(lines.note)}</p>
    </div>
  );
}

function Preview({ preview, outcome, stale, onApply, onDismiss }: { preview: WingChangePreview; outcome?: "applied" | "dismissed"; stale: boolean; onApply(): void; onDismiss(): void }) {
  const rows = previewRows(preview);
  const warnings = previewWarnings(preview);
  return (
    <div data-testid="wing-preview">
      <h4>Preview: {outcome === "applied" ? "applied" : outcome === "dismissed" ? "not applied" : "not applied yet"}</h4>
      <p data-testid="wing-preview-words">{keepUnits(preview.words)}</p>
      <p className="chat-note" data-testid="wing-preview-basis">{previewBasis(preview)}</p>
      <div className="studio-table-scroll">
        <table className="studio-table studio-table-num studio-table-compact" data-testid="wing-preview-table">
          <thead><tr><th scope="col">By the hand calculation</th><th scope="col" className="studio-num-head">As it is</th><th scope="col" className="studio-num-head">Changed</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.label}><th scope="row" className="studio-text-cell">{r.label}</th><td className="studio-num">{r.before}</td>
              <td className="studio-num" data-better={r.better === null ? undefined : String(r.better)}>{r.after}</td></tr>
          ))}</tbody>
        </table>
      </div>
      {warnings.length ? (
        <ul className="chat-issues chat-warnings" data-testid="wing-preview-warnings">{warnings.map((w) => <li key={w}><CircleAlert size={14} /> <span>{keepUnits(w)}</span></li>)}</ul>
      ) : <p className="chat-note">The changed part meets every design rule.</p>}
      {outcome ? null : stale ? <p className="chat-note">The wing changed after this preview: ask again to preview the change on it.</p> : (
        <div className="chat-actions">
          <button type="button" className="studio-button" onClick={onApply} data-testid="wing-apply">Apply</button>
          <button type="button" className="studio-text-button" onClick={onDismiss}>Dismiss</button>
        </div>
      )}
      {outcome === "applied" ? <p className="chat-note">Applied as a new version: History has the one before.</p> : null}
    </div>
  );
}

const DOCUMENTS: Record<string, string> = { "Design rules for laminates": "Design rules", "Test methods behind a strength": "Test methods", "Allowables and design values": "Allowables" };
const documentName = (document: string): string => DOCUMENTS[document] ?? document;
