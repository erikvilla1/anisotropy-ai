"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowUp, MessagesSquare } from "lucide-react";
import { MAX_MESSAGE, approvePartPlan, askPartPlan, assistantInfo, noPlanner, partReferences, readPartPlan, reportPartPlanStep, StudioError, type Plan, type ReferenceSection } from "@/lib/studio-api";
import { inchesFirst } from "@/lib/part-inches";
import { damageWorked, EARLIER_RUN, gaveLoads, saidBefore, worksAgain } from "@/lib/damage-again";
import { changedSince, damageSaidIn, readDamageAsk } from "@/lib/part-damage";
import { approvedOnward, currentStage, drawPartStage, modelToName, movesOn, noStages, partRequests, statesShape, unreadWords, type AgentRequest, type OpenedPage } from "@/lib/agent-requests";
import { newKindFlow, type KindFlow } from "@/lib/plan-kinds";
import { couponHandoff, drawnAsSolid, partReferenceAnswer, readPartAsk, SOLID_FIRST } from "@/lib/part-chat";
import { customerText } from "@/lib/studio-copy";
import { checksToWarn, readOwnChecks } from "@/lib/agent-checks";
import { BUCKLING_MODES, EXAMPLE_PART } from "@/lib/part-page";
import { designWords } from "@/lib/one-tree";
import { bytesOf, DRAWN_FILE_NAME, statedDesign, takePartStart } from "@/lib/part-start";
import { applyMessage } from "@/lib/studio-chat";
import { blankForm } from "@/lib/studio-form";
import { canCarry, putHandoff } from "@/lib/handoff";
import { JOINT_HREF } from "@/lib/workspaces";
import { carriedTo, TARGET_TITLES } from "@/lib/work-intent";
import { askedBack, planWaits, requestWaits } from "@/lib/kept-plans";
import { typedMessage } from "@/lib/message-text";
import { inThisView } from "@/lib/work-view";
import { tabStorage } from "@/components/studio/project-context";
import { goTo } from "./go-to";
import { KeptEntryView, useKeptTalk, type KeptWordsEntry } from "./conversation";
import { usePart } from "./part-context";
import { PartPlanCard } from "./part-plan";
import { ClickTags } from "./part-clicked";
import { StageCard } from "./stage-card";
import { answerWith, NO_CLICKS, type AskClicks, type ClickedPlace } from "@/lib/part-clicks";
import { answersLater, ownRequest, type OpenQuestion } from "@/lib/own-request";
import { useEarlyWords } from "@/components/use-early-words";

/** The places clicked for a sentence (ADR-0255): the ones sent with it, and the ones the words before its own had. */
type EntryClicks = { sent: AskClicks; before: AskClicks };
type Entry =
  /** said before the part was opened again (ADR-0235), in the words it had */
  | KeptWordsEntry
  /** a message sent; `pages` when it was answered from our pages rather than planned */
  | { id: number; role: "user"; text: string; pages?: true; clicks?: ClickedPlace[] }
  /** a sentence planned by the API (ADR-0171), its card and where it stands */
  // `aside`: it asked something back, and a request of its own went by (ADR-0237 amendment 6); the question stays open
  | { id: number; role: "plan"; flow: KindFlow; aside?: boolean; clicks?: EntryClicks }
  /** a sentence worked as stages of agents (ADR-0191 amendment 11): the request as the API holds it, each working stage's plan as the
   * page carries it, by the stage's number, and whether the engineer approved it (one approval a request, amendment 8) */
  | { id: number; role: "request"; request: AgentRequest; flows: Record<number, KindFlow>; problem: string | null; approved: boolean; aside?: boolean; clicks?: EntryClicks }
  /** a question of rules or theory, answered from the sections of our pages its words find, once the API answers (ADR-0127 amendment 1) */
  | { id: number; role: "reference"; sections: ReferenceSection[] | null }
  /** a plan that could not be made, in the page's words */
  | { id: number; role: "problem"; title: string; text: string }
  /** the CAD agent's own checks of the part's shape that stand against it, said as a warning when the file is read (ADR-0208 amendment 2) */
  | { id: number; role: "checks"; heading: string; lines: string[]; note: string };

/** The message of a plan refused because the file draws the part as a solid; null for any other answer. */
function solidRefused(entry: Entry): string | null {
  if (entry.role === "plan") return entry.flow.plan.state === "refused" && drawnAsSolid(entry.flow.plan.reason) ? entry.flow.plan.ask : null;
  if (entry.role !== "request") return null;
  return Object.values(entry.flows).some((flow) => flow.plan.state === "refused" && drawnAsSolid(flow.plan.reason)) ? entry.request.ask : null;
}

/** Whether an entry comes back as it was: a message, or a plan or a request still waiting. */
const goesOn = (e: Entry): boolean => e.role === "user" || (e.role === "plan" && planWaits(e.flow)) || (e.role === "request" && requestWaits(e.request, e.flows));

/** Whether an entry gives a damaged part's loads. */
const givesLoads = (e: Entry): boolean => {
  const solved = (flow: KindFlow) => flow.damage?.state === "done" && flow.damage.result !== null;
  return e.role === "kept" ? e.kept.role !== "user" && gaveLoads(e.kept.said) : e.role === "plan" ? solved(e.flow) : e.role === "request" && Object.values(e.flows).some(solved);
};

/** The places clicked for the sentence of a plan or a request: every later step on it is held to them. */
const picksOf = (e: Entry | undefined): ClickedPlace[] => ((e?.role === "plan" || e?.role === "request") && e.clicks ? e.clicks.sent.picks : []);

/** What an entry asks back, with the sentence it was asked of; null for one that asks nothing. */
function questionOf(e: Entry): OpenQuestion | null {
  if (e.role === "plan" && e.flow.plan.state === "question") return { ask: e.flow.plan.ask, question: customerText(e.flow.plan.question) ?? "" };
  if (e.role === "request" && e.request.state === "question") return { ask: e.request.ask, question: customerText(e.request.question) ?? "" };
  return null;
}

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const NO_PLANS = "Plans are not available on this page right now, so nothing was changed.";
const couponReads = (text: string): boolean => applyMessage({ ...blankForm(), date: "" }, text).understood.length > 0;

/** The part's chat (ADR-0172), on the right of the model: what the file was read as and what it does not say, then each sentence
 * planned by the API with the part's map and the setup the page holds (ADR-0171), shown on the plan's card and approved once. The
 * approval takes the setup the plan leaves, and the page solves it with the file it holds. A question of rules or theory is answered
 * from our reference pages instead, as the wing's chat answers its own (`readPartAsk`, ADR-0127 amendment 1). It computes nothing:
 * every number it shows is the result's. */
export function PartChat() {
  const { apiBaseUrl, map, shape, file, setup, kept_as, adopt, propose, startSolve, startDesign, startRepair, startDamage, damaged, runs, damageApart, inches, open: openFile, modelDesign, redraw, fitBondGap, libraryDesign, takeDesign, notCarried, leaveDesign, clicks, setClicks } = usePart();
  const router = useRouter();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const [planning, setPlanning] = useState(false);
  const next = useRef(1);
  // the plans waiting for an approval are told to the page, whose tree lists what they would change (ADR-0206 amendment 4)
  useEffect(() => {
    const flows = entries.flatMap((e) => (e.role === "plan" ? [e.flow] : e.role === "request" ? Object.values(e.flows) : []));
    propose(flows.filter((f) => f.stage === "proposed" || f.stage === "approving").map((f) => f.plan));
  }, [entries, propose]);
  const composer = useRef<HTMLTextAreaElement>(null);
  useEarlyWords(composer, setInput);
  const planAsking = useRef<string | null>(null); // the sentence a plan's question back belongs to
  const [stages, setStages] = useState(false); // the API works a sentence as stages of agents (ADR-0191)
  const stagesOff = useRef(false); // requests are not worked as stages here after all: a sentence is planned as before
  const driving = useRef(new Set<number>()); // the requests the page is asking the next step of
  // the waiting stage the next message changes (ADR-0191 amendment 7): its request's entry and the stage's number
  const [changing, setChanging] = useState<{ id: number; n: number } | null>(null);
  // the verification stage whose round is being worked (ADR-0221 amendment 1)
  const [comparing, setComparing] = useState<{ id: number; n: number } | null>(null);
  const [infoRead, setInfoRead] = useState(!apiBaseUrl); // whether the API said how it works a sentence, so a carried statement goes that way
  useEffect(() => {
    if (!apiBaseUrl) return;
    let current = true;
    void assistantInfo(apiBaseUrl).then((info) => { if (current) { setStages(info?.stages === true); setInfoRead(true); } });
    return () => { current = false; };
  }, [apiBaseUrl]);
  // a part drawn from a statement in the start box (ADR-0206 amendment 2), taken once: its file is opened as one brought in, and the
  // statement waits for the map
  const carried = useRef<string | null>(null);
  // a statement that came with no file (ADR-0206 amendment 9): it is asked of the agents before any part, and their first stage draws it
  const [bare, setBare] = useState<string | null>(null);
  useEffect(() => {
    const drawn = takePartStart(tabStorage());
    if (!drawn) return;
    if (drawn.file_base64 === null) { setBare(drawn.statement); return; }
    const bytes = bytesOf(drawn.file_base64);
    if (!bytes) return;
    carried.current = drawn.statement;
    void openFile(new File([bytes as BlobPart], DRAWN_FILE_NAME, { type: "model/step" }));
  }, [openFile]);
  // the request whose shape stage was just drawn: its conversation is kept as the drawn part's map arrives, and it goes on from there
  const drawnFor = useRef<{ id: number; request: AgentRequest } | null>(null);
  const live = useRef({ entries, map, setup, kept_as, modelDesign, file, damaged, worked: false, runs, inches });
  const worked = damageWorked(runs, damageApart);
  live.current = { entries, map, setup, kept_as, modelDesign, file, damaged, worked, runs, inches };
  const nextId = () => { next.current += 1; return next.current; };
  /** A plan's flow changed on its entry: the plan's own entry, or (with `stage`) the plan of that stage of a request's entry. */
  const updateFlow = useCallback((id: number, change: (flow: KindFlow) => KindFlow, stage?: number) =>
    setEntries((list) => list.map((e) => {
      if (e.id !== id) return e;
      if (stage === undefined) return e.role === "plan" ? { ...e, flow: change(e.flow) } : e;
      return e.role === "request" && e.flows[stage] ? { ...e, flows: { ...e.flows, [stage]: change(e.flows[stage]) } } : e;
    })), []);
  const updateFlowAt = updateFlow;
  /** what the page holds of the part now, as it goes with every call of a request */
  // (with the library design the model names, when it names one: its sizes can then be changed by a sentence, ADR-0215; and with the
  // damage it was last worked with, which a sentence such as "use 8 steps" then changes, ADR-0237)
  const held = () => (live.current.map ? { part_map: live.current.map, setup: live.current.setup, ...(live.current.modelDesign ? { design: live.current.modelDesign } : {}),
    ...(live.current.damaged ? { damaged: live.current.damaged } : {}) } : {});
  /** what goes with a step of that request: what the page holds, and once, the kept model a part drawn for it became */
  const heldFor = (request: AgentRequest) => {
    const model = modelToName(request, live.current.kept_as, !!live.current.map);
    const picks = clicksOf.current.get(request.id) ?? [];
    return { ...held(), ...(model ? { project: model } : {}), ...(picks.length ? picksWith(picks) : {}) };
  };
  /** the places clicked, as they go with a call that carries the part (ADR-0255) */
  const picksWith = (picks: readonly ClickedPlace[]) => (live.current.map ? { picks } : {});
  const clicksOf = useRef(new Map<string, ClickedPlace[]>()); // the places clicked for each request's sentence, by the request's id
  const talk = useKeptTalk<Entry>("part", entries, setEntries, { nextId, restore: (e) => (goesOn(e) ? e : null), words: (e) => !goesOn(e),
    onRestored: (back) => {
      planAsking.current = askedBack(back) ?? planAsking.current;
      for (const e of back) if (e.role === "request") clicksOf.current.set(e.request.id, picksOf(e));
      for (const e of back) if (e.role === "request" && movesOn(e.request)) void drive(e.id, e.request);
    } });
  // a new part starts a new conversation: the plans before were of another part. The part a request's own first stage drew is that
  // request's part: its conversation stays, and its later stages are asked for on the map just read
  useEffect(() => {
    // the shape's own checks that stand against it, said once as the part's file is read (ADR-0208 amendment 2)
    const { warning } = checksToWarn(map ? readOwnChecks(shape) : null, new Set(), "part");
    const warned: Entry[] = warning ? [{ id: nextId(), role: "checks", heading: warning.heading, lines: warning.lines, note: warning.note }] : [];
    const drawn = drawnFor.current;
    if (drawn) {
      if (!map) return;
      drawnFor.current = null;
      setEntries((list) => [...list, ...warned]);
      void drive(drawn.id, drawn.request, true);
      return;
    }
    setEntries(warned); planAsking.current = null; setChanging(null);
  }, [map]); // eslint-disable-line react-hooks/exhaustive-deps -- when the part changes
  useEffect(() => {
    if (!bare || !infoRead) return;
    setBare(null);
    void planFor(bare, bare);
  }, [bare, infoRead]); // eslint-disable-line react-hooks/exhaustive-deps -- once, when the API has said how it works a sentence
  // the statement the part was drawn from goes whole to the part's agents once the file is read, as if typed here
  useEffect(() => {
    const statement = carried.current;
    if (!statement || !map || !infoRead) return;
    carried.current = null;
    void planFor(statement, statement);
  }, [map, infoRead]); // eslint-disable-line react-hooks/exhaustive-deps -- once, when the drawn part's map arrives
  // a message just sent is brought to the top of the column, so its answer is read from its first line as it arrives: again when its first
  // plan or answer is there, since a short column cannot bring the message up until what is under it has grown it. A later stage's plan
  // and a result move nothing (ADR-0237 amendment 8)
  const newest = useRef<HTMLDivElement>(null);
  const asked = entries.filter((e) => e.role === "user").length;
  const latest = entries.at(-1);
  const answered = latest !== undefined && latest.role !== "user" && (latest.role !== "request" || latest.problem !== null || latest.request.stages.some((s) => s.plan));
  useEffect(() => { if (asked) newest.current?.scrollIntoView({ block: "start", behavior: "auto" }); }, [asked, answered]);
  // the loads of a run that another has followed say so: every answer with loads but the last (ADR-0237 amendment 8)
  const withLoads = entries.filter(givesLoads).map((e) => e.id);
  const earlier = (id: number) => withLoads.includes(id) && id !== withLoads.at(-1);
  const lastAsked = [...entries].reverse().find((e) => e.role === "user")?.id;

  const setAside = (id: number, aside: boolean) =>
    setEntries((list) => list.map((e) => (e.id === id && (e.role === "plan" || e.role === "request") ? { ...e, aside } : e)));
  // the newest question a request went by, said above the message box until it is answered or left; not while a newer one waits
  const wentBy = askedBack(entries) === null ? [...entries].reverse().find((e) => (e.role === "plan" || e.role === "request") && e.aside && questionOf(e)) : undefined;
  const stillOpen = wentBy ? { id: wentBy.id, ...questionOf(wentBy)! } : null;

  function send() {
    const message = typedMessage(input);
    if (!message) return;
    setInput("");
    if (changing) { void changeFor(message, changing); return; }
    let asking = planAsking.current; // a plan's question back is answered by this message
    planAsking.current = null;
    const asked = asking === null ? null : [...entries].reverse().find((e) => questionOf(e)?.ask === asking);
    const question = asked ? questionOf(asked) : null;
    if (asked && question && map && ownRequest(message, question)) {
      setAside(asked.id, true); // a request of its own: it goes alone, and the question stays open (ADR-0237 amendment 6)
      asking = null;
    } else if (asking === null && stillOpen && answersLater(message, stillOpen)) {
      setAside(stillOpen.id, false);
      asking = stillOpen.ask;
    }
    if (readPartAsk(message, !!asking, !!damaged).route === "part-reference") { answerFromPages(message); return; }
    const mine = map ? [...clicks] : [];
    setClicks([]); // the tags go with the message
    const back = asking === null ? undefined : [...entries].reverse().find((e) => questionOf(e)?.ask === asking);
    if (asking === null) { void planFor(message, message, { sent: { picks: mine, since: 0 }, before: NO_CLICKS }, mine); return; }
    // the clicks of the sentence it answers go on with it, or give way to these where the question was which place was meant (ADR-0255)
    const had = (back?.role === "plan" || back?.role === "request") && back.clicks ? back.clicks : { sent: NO_CLICKS, before: NO_CLICKS };
    const { ask, picks, since } = answerWith({ ask: asking, question: back ? questionOf(back)!.question : "", ...had }, message, mine);
    const before = since < asking.replace(/[.\s]+$/, "").length ? had.before : { picks: had.sent.picks, since };
    void planFor(message, ask, { sent: { picks, since }, before }, mine);
  }

  /** A question of rules or theory: the sections of our pages its words find (ADR-0127 amendment 1), no model and no number. */
  function answerFromPages(message: string) {
    const id = nextId() + 1;
    next.current = id;
    const found = (sections: ReferenceSection[]) =>
      setEntries((list) => list.map((e) => (e.id === id && e.role === "reference" ? { ...e, sections } : e)));
    setEntries((list) => [...list, { id: id - 1, role: "user", text: message, pages: true }, { id, role: "reference", sections: apiBaseUrl ? null : [] }]);
    if (apiBaseUrl) partReferences(apiBaseUrl, message).then(found).catch(() => found([]));
  }

  /** A sentence that is a page's own work, as the stages' lister read it before any part (ADR-0191 amendment 21): carried whole to that
   * page, as the start box carries one (ADR-0124 amendment 1). Where this tab keeps nothing to carry, it says where to say it. */
  function openPage(page: OpenedPage, ask: string) {
    const title = page === "joint" ? "Bonded joint" : TARGET_TITLES[page];
    if (!canCarry(tabStorage())) {
      setEntries((list) => [...list, { id: nextId(), role: "problem", title,
        text: `This is set up on the ${title} page, and this tab keeps nothing to take it there. Open ${title} and say it there.` }]);
      return;
    }
    // a bonded joint goes as the start box and the FEA start send one (ADR-0184 amendment 3): its words left for the joint's assistant
    if (page === "joint") { putHandoff(tabStorage(), carriedTo("joint", ask)); router.push(inThisView(JOINT_HREF, window.location.search)); return; }
    goTo(page, carriedTo(page, ask, couponReads), router.push);
  }

  /** A sentence planned by the API on the part the page holds (ADR-0171): a part is not a kept project, so its map and setup go with it. */
  async function planFor(said: string | null, ask: string, clicks: EntryClicks = { sent: NO_CLICKS, before: NO_CLICKS }, tags: ClickedPlace[] = []) {
    if (said !== null) setEntries((list) => [...list, { id: nextId(), role: "user", text: said, ...(tags.length ? { clicks: tags } : {}) }]);
    const part = live.current.map;
    const noPart = () => setEntries((list) => [...list, { id: nextId(), role: "problem", title: "No part yet",
      text: apiBaseUrl ? "Bring the part's STEP file first: drop it on the model's area." : "The analysis service is not set up on this page." }]);
    // with no part, the sentence is still asked where it is worked as stages (ADR-0206 amendment 9): the first stage states its shape
    if (!apiBaseUrl || (!part && !(stages && !stagesOff.current))) { noPart(); return; }
    setPlanning(true);
    let unread: ReturnType<typeof unreadWords> = null;
    // where requests are worked as stages (ADR-0191 amendment 11), the sentence is listed as stages of agents first; one the
    // orchestrator does not list is planned as before
    if (stages && !stagesOff.current) {
      let request: AgentRequest | null = null;
      try { request = await partRequests.ask(apiBaseUrl, ask, { ...held(), ...(live.current.kept_as ? { project: live.current.kept_as } : {}), ...(part ? clicks.sent : {}) }); } // with the kept model, the request is deleted with it
      catch (error) {
        if (noStages(error)) stagesOff.current = true;
        else unread = { ...unreadWords(null)!, ...(error instanceof StudioError ? { text: error.message } : {}) };
      }
      if (request) unread = unreadWords(request);
      if (request?.opens && !part) { setPlanning(false); openPage(request.opens, ask); return; }
      if (request && (request.stages.length || request.state === "question")) {
        setPlanning(false);
        if (request.state === "question") planAsking.current = request.ask;
        clicksOf.current.set(request.id, clicks.sent.picks);
        const id = nextId(), listed = request;
        setEntries((list) => [...list, { id, role: "request", request: listed, flows: {}, problem: null, approved: false, clicks }]);
        void drive(id, listed);
        return;
      }
    }
    if (!part) {
      setPlanning(false);
      const words = unread;
      if (words) setEntries((list) => [...list, { id: nextId(), role: "problem", ...words }]);
      else noPart();
      return;
    }
    let plan: Plan;
    try {
      plan = await askPartPlan(apiBaseUrl, ask, part, live.current.setup, live.current.damaged, undefined, clicks.sent);
    } catch (error) {
      setPlanning(false);
      setEntries((list) => [...list, { id: nextId(), role: "problem", title: "No plan right now",
        text: noPlanner(error) ? NO_PLANS : error instanceof StudioError ? error.message : "The plan could not be made. Try again." }]);
      return;
    }
    setPlanning(false);
    if (plan.state === "unavailable") {
      setEntries((list) => [...list, { id: nextId(), role: "problem", title: "No plan right now", text: customerText(plan.reason) ?? NO_PLANS }]);
      return;
    }
    if (plan.state === "question") planAsking.current = plan.ask;
    setEntries((list) => [...list, { id: nextId(), role: "plan", flow: newKindFlow(plan), clicks }]);
  }

  /** The plan approved with the map and the setup the page holds: the server makes the changes and checks the setup they leave; the
   * page takes that setup and, when the plan solves, designs the layup, repairs a wall or works damage and its check passed, starts the
   * solve, the design, the repair or the damaged part with the file it holds (ADR-0172 amendments 2 and 3, ADR-0237). A part or a setup changed since the plan (409) changes nothing. */
  async function approve(id: number, stageN?: number) {
    const entry = live.current.entries.find((e) => e.id === id);
    const part = live.current.map;
    const flow = entry?.role === "plan" && stageN === undefined ? entry.flow : entry?.role === "request" && stageN !== undefined ? entry.flows[stageN] : undefined;
    if (entry?.role === "request" && stageN !== undefined && flow?.stage === "proposed" && statesShape(entry.request.stages.find((s) => s.n === stageN))) {
      await drawStage(id, stageN, entry.request);
      return;
    }
    if (!flow || flow.stage !== "proposed" || !part) return;
    // one approval a request (ADR-0191 amendment 8): the stages after this one are approved by the page as their plans arrive
    if (stageN !== undefined) setEntries((list) => list.map((e) => (e.id === id && e.role === "request" && !e.approved ? { ...e, approved: true } : e)));
    const updateFlow = (at: number, change: (flow: KindFlow) => KindFlow) => updateFlowAt(at, change, stageN);
    const plan = flow.plan;
    updateFlow(id, (f) => ({ ...f, stage: "approving", problem: null, since: Date.now() }));
    const again = worksAgain(plan, entry?.role === "request" ? entry.request.stages : null, stageN ?? null, live.current.worked), stood = live.current.setup;
    let approved: Awaited<ReturnType<typeof approvePartPlan>>;
    try {
      approved = await approvePartPlan(apiBaseUrl, plan.id, part, live.current.setup, plan.base);
    } catch (error) {
      if (error instanceof StudioError && error.status === 409) {
        let now: Plan | null = null;
        try { now = await readPartPlan(apiBaseUrl, plan.id); } catch { /* said as a changed part */ }
        const already = now !== null && (now.approved_at !== null || !["proposed", "question"].includes(now.state));
        updateFlow(id, (f) => ({ ...f, stage: "stale", problem: already ? "This plan was approved already."
          : "The part's setup changed since this plan was made, so nothing was changed. Plan it again on the setup as it is now." }));
        return;
      }
      updateFlow(id, (f) => ({ ...f, stage: "proposed", problem: error instanceof StudioError ? error.message : "The plan could not be approved. Try again." }));
      return;
    }
    adopt(approved.plan, approved.setup, approved.check);
    // sheets bonded face to face are drawn again half their layups and the adhesive apart (ADR-0206 amendment 26), before anything
    // is solved on them: the setup carried to the new drawing is the one the plan's later steps work on
    const fitted = approved.plan.state === "stopped" ? null : await fitBondGap(approved.setup, approved.check);
    if (fitted) {
      approved = { ...approved, setup: fitted.setup };
      const mm = (value: number) => `${Number(value.toFixed(4))} mm`;
      setEntries((list) => [...list, { id: nextId(), role: "checks", heading: "Drawn again to fit the bond",
        lines: [`The sheets' middles now lie ${mm(fitted.change.becomes)} apart (${mm(fitted.change.was)} before): half of each layup's thickness and the adhesive's.`,
          ...fitted.notFound.map((f) => (f.was ? `${f.was}: ${f.says}` : f.says))],
        note: fitted.notFound.length ? "Everything else of the setup was carried over. State these again on the new part." : "The setup was carried over to the part as drawn now." }]);
    }
    updateFlow(id, (f) => ({ ...f, stage: "approved", plan: approved.plan, left: JSON.stringify(approved.setup) }));
    if (approved.plan.state === "stopped") return;
    // the part opened as the open-hole coupon (ADR-0171 amendment 6, ADR-0172 amendment 7): the coupon's chat on the FEA page takes it,
    // with every message planned here, in its order; the part's setup is left as it was
    const couponStep = approved.plan.steps.find((s) => s.tool === "coupon");
    if (couponStep) {
      const said = live.current.entries.flatMap((e) => (e.role === "user" && !e.pages ? [e.text] : []));
      const carried = couponHandoff(couponStep, said);
      if (!carried) {
        updateFlow(id, (f) => ({ ...f, problem: "The plan does not say which coupon to open. Plan it again." }));
        return;
      }
      try { await reportPartPlanStep(apiBaseUrl, plan.id, couponStep.n, "done", "Opened on the FEA page"); } catch { /* the coupon opens all the same */ }
      goTo("coupon", carried, router.push);
      return;
    }
    // a layup to design, in place of a solve: the design step's request goes as the server wrote it
    const designStep = approved.plan.steps.find((s) => s.tool === "design");
    if (designStep) {
      if (designStep.state !== "planned") return;
      try {
        if (!designStep.design) throw new StudioError("The plan does not say what to design. Plan it again.");
        const withoutDamage = !!live.current.damaged;
        const job = await startDesign(approved.setup, designStep.design);
        updateFlow(id, (f) => ({ ...f, design: job, withoutDamage }));
      } catch (error) {
        updateFlow(id, (f) => ({ ...f, designProblem: error instanceof StudioError ? error.message : "The design could not be started. Try again." }));
      }
      return;
    }
    // a repair on one of the part's walls, in place of a solve (ADR-0172 amendment 3): the repair step's request goes as the server wrote it
    const repairStep = approved.plan.steps.find((s) => s.tool === "repair");
    if (repairStep) {
      if (repairStep.state !== "planned") return;
      try {
        if (!repairStep.repair) throw new StudioError("The plan does not say what to repair. Plan it again.");
        const withoutDamage = !!live.current.damaged;
        const job = await startRepair(approved.setup, repairStep.repair);
        updateFlow(id, (f) => ({ ...f, repair: job, withoutDamage }));
      } catch (error) {
        updateFlow(id, (f) => ({ ...f, repairProblem: error instanceof StudioError ? error.message : "The repair could not be started. Try again." }));
      }
      return;
    }
    // damage on the part, in place of a solve (ADR-0237): the damage as drawn and approved, sent as the server wrote it
    const damageStep = approved.plan.steps.find((s) => s.tool === "damage");
    // or the one it has, worked again on the plies this plan changed, as the plan said before it was approved (amendment 8)
    const same = again === "last" && live.current.damaged && changedSince(stood, approved.setup) !== null ? live.current.damaged : null;
    if (damageStep || same) {
      if (damageStep && damageStep.state !== "planned") return;
      try {
        const asked = damageStep ? readDamageAsk(damageStep.damage) : same;
        if (!asked) throw new StudioError("The plan does not say where the damage is. Plan it again.");
        const before = live.current.entries.flatMap((e) => (e.id === id && stageN === undefined ? []
          : (e.role === "plan" ? [e.flow] : e.role === "request" ? Object.entries(e.flows).filter(([n]) => e.id !== id || Number(n) !== stageN).map(([, f]) => f) : []))
          .filter((f) => f.stage === "approved").map((f) => f.plan));
        const job = await startDamage(approved.setup, asked, damageSaidIn([...before, { ...approved.plan, ask: `${entry?.role === "request" ? entry.request.ask : ""} ${plan.ask}` }], saidBefore(live.current.runs, approved.setup, live.current.inches)), entry?.role === "request" ? entry.request.ask : plan.ask);
        updateFlow(id, (f) => ({ ...f, damage: job }));
      } catch (error) {
        updateFlow(id, (f) => ({ ...f, damageProblem: error instanceof StudioError ? error.message : "The damaged part could not be started. Try again." }));
      }
      return;
    }
    const solveStep = approved.plan.steps.find((s) => s.tool === "solve");
    if (!solveStep || solveStep.state !== "planned") return;
    try {
      // a buckling step solves the setup with its analysis set to buckling; the page's own setup stays static (ADR-0171 amendment 11)
      // a progressive step solves it with the analysis, the law and the fracture energies the server wrote (ADR-0171 amendment 31)
      const solved = solveStep.analysis === "buckling" ? { ...approved.setup, analysis: "buckling", modes: BUCKLING_MODES }
        : solveStep.analysis === "progressive" && solveStep.progressive ? { ...approved.setup, ...solveStep.progressive.setup } : approved.setup;
      const withoutDamage = !!live.current.damaged;
      const job = await startSolve(solved, solveStep.mesh_study === true, solveStep.sweep, solveStep.progressive?.shown_in ?? null);
      updateFlow(id, (f) => ({ ...f, solve: job, withoutDamage }));
    } catch (error) {
      updateFlow(id, (f) => ({ ...f, solveProblem: error instanceof StudioError ? error.message : "The solve could not be started. Try again." }));
    }
  }

  /** A request's shape stage approved (ADR-0206 amendment 9): the server draws the part its plan states and ends the plan; the page
   * opens the drawn file as one brought in, and once its map is read the request's later stages are asked for on it. A part that
   * cannot be drawn leaves the stage waiting, with why. The approval is the request's one approval (ADR-0191 amendment 8). */
  async function drawStage(id: number, n: number, request: AgentRequest) {
    setEntries((list) => list.map((e) => (e.id === id && e.role === "request" ? { ...e, approved: true } : e)));
    updateFlowAt(id, (f) => ({ ...f, stage: "approving", problem: null, since: Date.now() }), n);
    const failed = (problem: string, stage: KindFlow["stage"] = "proposed") => updateFlowAt(id, (f) => ({ ...f, stage, problem }), n);
    try {
      const before = live.current;
      const drawn = await drawPartStage(apiBaseUrl, request.id, n, before.map ? { part_map: before.map, setup: before.setup } : {});
      if (drawn.state === "refused") { failed(drawn.problem); return; }
      const bytes = bytesOf(drawn.file_base64);
      if (!bytes) { failed("The drawn part could not be read. Try again."); return; }
      const now = await partRequests.read(apiBaseUrl, request.id);
      const plan = now.stages.find((s) => s.n === n)?.plan;
      setEntries((list) => list.map((e) => (e.id === id && e.role === "request"
        ? { ...e, request: { ...now, notPlaced: e.request.notPlaced }, flows: { ...e.flows, [n]: { ...e.flows[n], stage: "approved", plan: plan ?? e.flows[n].plan } } } : e)));
      drawnFor.current = { id, request: now };
      if (drawn.again) {
        // named sizes changed (ADR-0215): the part drawn again takes the old one's place on the same model, its setup carried over;
        // what could not be carried is said, never dropped in silence
        const again = drawn.again;
        const said = Object.fromEntries((plan ?? request.stages.find((s) => s.n === n)?.plan)?.steps.flatMap((s) =>
          (s.tool === "change_size" && typeof s.change?.size === "string" ? [[s.change.size, { source: "said" as const, quote: s.quote }]] : [])) ?? []);
        if (again.notFound.length) {
          setEntries((list) => [...list, { id: nextId(), role: "checks", heading: "Not carried over to the part drawn again",
            lines: again.notFound.map((f) => (f.was ? `${f.was}: ${f.says}` : f.says)), note: "Everything else of the setup was carried over. State these again on the new part." }]);
        }
        await redraw(new File([bytes as BlobPart], before.file?.name ?? DRAWN_FILE_NAME, { type: "model/step" }), again, said);
        window.setTimeout(() => { if (drawnFor.current?.id === id && !live.current.map) drawnFor.current = null; }, 3000);
        return;
      }
      // a shape stated as a design of the library is named on the model with its sizes (ADR-0215)
      await openFile(new File([bytes as BlobPart], DRAWN_FILE_NAME, { type: "model/step" }), statedDesign(plan ?? request.stages.find((s) => s.n === n)?.plan), request.ask);
      // a drawn file the page could not read leaves no map: the request stays where it is, and the next part starts a new conversation
      window.setTimeout(() => { if (drawnFor.current?.id === id && !live.current.map) drawnFor.current = null; }, 3000);
    } catch (error) {
      if (error instanceof StudioError && error.status === 409) { failed("This shape was drawn already, or the request has moved on.", "stale"); return; }
      failed(error instanceof StudioError ? error.message : "The part could not be drawn. Try again.");
    }
  }

  /** A request's next steps asked one at a time (ADR-0191), on the part's map and the setup the page holds at each step, until a stage's
   * plan waits for the engineer or the request has ended. A request that moved on meanwhile (409) is read again. */
  async function drive(id: number, from: AgentRequest, first = false) {
    if (driving.current.has(id)) return;
    driving.current.add(id);
    let request = from;
    const show = (now: AgentRequest, problem: string | null = null) => setEntries((list) => list.map((e) => {
      if (e.id !== id || e.role !== "request") return e;
      const flows = { ...e.flows };
      for (const stage of now.stages) if (stage.plan && stage.plan.state === "proposed" && (!flows[stage.n] || (stage.verifying && flows[stage.n].plan.id !== stage.plan.id))) flows[stage.n] = newKindFlow(stage.plan);
      // a request read again without the part (after a 409) comes back with its numbers not counted: the count before stands
      return { ...e, request: now.notPlaced === null ? { ...now, notPlaced: e.request.notPlaced } : now, flows, problem };
    }));
    try {
      // `first`: one step is asked for whatever the request says, as after a shape was drawn, whose stage waits to be closed
      for (let steps = 0; ((first && steps === 0) || movesOn(request)) && steps < 24; steps += 1) {
        try { request = await partRequests.advance(apiBaseUrl, request.id, heldFor(request)); }
        catch (error) {
          if (!(error instanceof StudioError && error.status === 409)) throw error;
          request = await partRequests.read(apiBaseUrl, request.id);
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

  /** A waiting stage planned again with what the engineer typed (ADR-0191 amendment 7), on what the page holds: the plan that comes
   * back takes the place of the one that waited. A change that could not be planned leaves the stage as it was, with the reason. */
  async function changeFor(text: string, at: { id: number; n: number }) {
    setChanging(null);
    const entry = live.current.entries.find((e) => e.id === at.id);
    if (!entry || entry.role !== "request") return;
    const mine = live.current.map ? [...clicks] : [], picks = [...(clicksOf.current.get(entry.request.id) ?? []), ...mine];
    setClicks([]);
    setEntries((list) => [...list, { id: nextId(), role: "user", text, ...(mine.length ? { clicks: mine } : {}) }]);
    setPlanning(true);
    try {
      const request = await partRequests.change(apiBaseUrl, entry.request.id, at.n, text, { ...held(), ...picksWith(picks) });
      clicksOf.current.set(request.id, picks);
      const plan = request.stages.find((s) => s.n === at.n)?.plan;
      setEntries((list) => list.map((e) => (e.id === at.id && e.role === "request"
        ? { ...e, request, flows: plan ? { ...e.flows, [at.n]: newKindFlow(plan) } : e.flows, problem: null, clicks: { sent: { picks, since: 0 }, before: NO_CLICKS } } : e)));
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

  /** A stage's plan has ended on the page, every step reported: the request is asked to close the stage and go on, with the setup the
   * plan left. The last report may still be on its way, so a stage found open is asked again a few times. */
  async function closeStage(id: number, n: number) {
    for (let tries = 0; tries < 6; tries += 1) {
      const entry = live.current.entries.find((e) => e.id === id);
      if (!entry || entry.role !== "request") return;
      if (entry.request.state !== "waiting" || currentStage(entry.request)?.n !== n) return;
      if (statesShape(currentStage(entry.request) ?? undefined)) return; // a shape's stage goes on once its drawn part is read (`drawStage`)
      if (driving.current.has(id)) return;
      let request: AgentRequest;
      try { request = await partRequests.advance(apiBaseUrl, entry.request.id, heldFor(entry.request)); }
      catch { await new Promise((resolve) => window.setTimeout(resolve, 1500)); continue; }
      // a verification's step ended (ADR-0221 amendment 1): its next round is worked, and the stage may wait for the engineer again
      const worked = request.stages.find((s) => s.n === n);
      if (request.state !== "waiting" || currentStage(request)?.n !== n || (worked?.verifying && !worked.plan)) {
        const now = request;
        if (movesOn(now)) void drive(id, now);
        else setEntries((list) => list.map((e) => (e.id === id && e.role === "request" ? { ...e, request: now } : e)));
        return;
      }
      await new Promise((resolve) => window.setTimeout(resolve, 1500));
    }
  }

  /** The engineer's word to go on at a Verification agent's stage (ADR-0221 amendment 1), on the map and the setup the page holds: its
   * pass rule confirmed and compared, the next round after a question, or the next round without the step it offered, whose plan is
   * then put away. A step the round offers arrives as the stage's plan, approved like any other. */
  async function roundFor(id: number, n: number) {
    const entry = live.current.entries.find((e) => e.id === id);
    if (!entry || entry.role !== "request" || comparing) return;
    setComparing({ id, n });
    try {
      const request = await partRequests.round(apiBaseUrl, entry.request.id, n, heldFor(entry.request));
      const plan = request.stages.find((s) => s.n === n)?.plan ?? null;
      setEntries((list) => list.map((e) => {
        if (e.id !== id || e.role !== "request") return e;
        const flows = { ...e.flows };
        if (plan?.state === "proposed") flows[n] = newKindFlow(plan);
        else if (flows[n]?.stage === "proposed") delete flows[n]; // the step left out: its plan can no longer be approved
        return { ...e, request: request.notPlaced === null ? { ...request, notPlaced: e.request.notPlaced } : request, flows, problem: null };
      }));
      if (movesOn(request)) void drive(id, request);
    } catch (error) {
      const problem = error instanceof StudioError ? error.message : "The comparison could not be made. Try again.";
      setEntries((list) => list.map((e) => (e.id === id && e.role === "request" ? { ...e, problem } : e)));
    } finally {
      setComparing(null);
    }
  }

  /** the clicks a sentence planned again goes with: its own, already written into its words */
  const again = (ask: string, e: Entry): EntryClicks => ({ sent: { picks: picksOf(e), since: ask.length }, before: { picks: picksOf(e), since: ask.length } });

  /** The sentence planned back in the message box, to change and send again. */
  function edit(id: number, said: string) {
    setClicks(picksOf(live.current.entries.find((e) => e.id === id))); // with the places clicked for it, which its words now name
    updateFlow(id, (f) => (f.stage === "proposed" ? { ...f, stage: "edited" } : f));
    setInput(said);
    window.setTimeout(() => composer.current?.focus(), 0);
  }

  const open = map?.kind.open ?? [];
  return (
    <div className="studio-panel wing-assistant part-assistant" data-testid="part-assistant">
      <h3>Part assistant</h3>
      <div className="wing-chat part-chat" data-testid="part-chat" ref={talk}>
        <div className="wing-chat-scroll" aria-live="polite" aria-relevant="additions">
          {map ? (
            <div className="chat-assistant" data-testid="part-read">
              <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
              <div>
                <h4>{capital(map.kind.is)}, {map.walls.length} {map.walls.length === 1 ? "wall" : "walls"}</h4>
                <p>{inchesFirst(capital(map.kind.says), inches)}.</p>
                {libraryDesign ? (
                  // the library design the file was matched to (ADR-0215), said where the engineer talks as the tree shows it: a
                  // proposal until taken, then the part's own named sizes, which a sentence can change
                  <div data-testid="part-read-design" data-proposed={libraryDesign.proposed ? "true" : undefined}>
                    <p>{designWords(libraryDesign)}</p>
                    {!libraryDesign.proposed && notCarried.length ? (
                      // what was set up on the file and could not go onto its drawing when the sizes were taken (ADR-0226 amendment 1)
                      <div data-testid="part-design-not-carried">
                        <p className="chat-note">Not carried over to the drawing. State these again on it:</p>
                        <ul>{notCarried.map((f) => <li key={`${f.id}:${f.says}`}>{f.id ? `${f.id}: ${f.says}` : f.says}</li>)}</ul>
                      </div>
                    ) : null}
                    {libraryDesign.proposed ? (
                      <div className="studio-buttons">
                        <button type="button" className="studio-text-button" onClick={takeDesign} data-testid="part-read-design-take">Use these named sizes</button>
                        <button type="button" className="studio-text-button" onClick={leaveDesign} data-testid="part-read-design-leave">{libraryDesign.from === "file" ? "Not now" : "Not this design"}</button>
                      </div>
                    ) : null}
                  </div>
                ) : null}
                {open.length ? (
                  <>
                    <p className="chat-note">Not in the file yet:</p>
                    <ul className="chat-understood" data-testid="part-open">{open.map((q) => <li key={q}>{capital(q)}</li>)}</ul>
                  </>
                ) : null}
                <p className="chat-note">Say what to do in one message: the layup, the supports, the loads, then solve.</p>
                {file?.name === EXAMPLE_PART.name && !asked ? (
                  <button type="button" className="studio-text-button" data-testid="part-example-request"
                    onClick={() => { setInput(EXAMPLE_PART.request); composer.current?.focus(); }}>Write an example request for me</button>
                ) : null}
              </div>
            </div>
          ) : <p className="studio-muted" data-testid="part-chat-empty">{stages
            ? "Bring a part as a STEP file, or describe it with its sizes, then tell me what to do with it."
            : "Bring a part as a STEP file, then tell me what to do with it."}</p>}
          {entries.map((e) => e.role === "kept" ? <KeptEntryView key={e.id} kept={e.kept} note={earlier(e.id) ? EARLIER_RUN : null} /> : e.role === "user"
            ? <div className="chat-user" key={e.id} data-entry={e.id} ref={e.id === lastAsked ? newest : undefined}>{e.clicks ? <ClickTags clicks={e.clicks} /> : null}{e.text}</div>
            : (
              <div className="chat-assistant" key={e.id} data-entry={e.id} data-testid="part-chat-answer" data-kind={e.role}>
                <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
                <div>
                  {e.role === "request" ? (
                    <StageCard request={e.request} problem={e.problem} approved={e.approved} changing={changing?.id === e.id ? changing.n : null} onKeep={() => setChanging(null)}
                      onRound={(n) => void roundFor(e.id, n)} onChange={(n) => beginChange(e.id, n)} comparing={comparing?.id === e.id ? comparing.n : null}
                      planOf={(stage) => (e.flows[stage.n] ? (
                        <PartPlanCard flow={e.flows[stage.n]} clicks={e.request.stages.length === 1 ? picksOf(e) : []} earlier={earlier(e.id)} again={worksAgain(e.flows[stage.n].plan, e.request.stages, stage.n, worked)} onFlow={(change) => updateFlow(e.id, change, stage.n)} onApprove={() => void approve(e.id, stage.n)}
                          onEdit={() => beginChange(e.id, stage.n)} onPlanAgain={() => void planFor(null, e.request.ask, again(e.request.ask, e))}
                          stage={{ agents: stage.stepAgents, onEnded: () => void closeStage(e.id, stage.n) }} />
                      ) : null)} />
                  ) : e.role === "plan" ? (
                    <PartPlanCard flow={e.flow} clicks={picksOf(e)} earlier={earlier(e.id)} again={worksAgain(e.flow.plan, null, null, worked)} onFlow={(change) => updateFlow(e.id, change)} onApprove={() => void approve(e.id)}
                      onEdit={() => edit(e.id, e.flow.plan.ask)} onPlanAgain={() => void planFor(null, e.flow.plan.ask, again(e.flow.plan.ask, e))} />
                  ) : e.role === "reference" ? <FromPages sections={e.sections} />
                  : e.role === "checks" ? (
                    <div className="chat-checks" role="status" data-testid="part-chat-checks">
                      <h4>{e.heading}</h4>
                      {e.lines.map((line) => <p key={line}>{line}</p>)}
                      <p className="chat-note">{e.note}</p>
                    </div>
                  )
                    : <><h4>{e.title}</h4><p className="chat-problem" role="alert" data-testid="plan-failed">{e.text}</p></>}
                  {/* a solid file refused by the solve: the sizes rebuilt from it draw it as surfaces, which it takes (ADR-0226, ADR-0237) */}
                  {libraryDesign?.proposed && solidRefused(e) !== null ? (
                    <div data-testid="part-solid-first">
                      <p>{SOLID_FIRST}</p>
                      <div className="studio-buttons">
                        <button type="button" className="studio-text-button" data-testid="part-solid-take"
                          onClick={() => { const ask = solidRefused(e); void takeDesign(); setInput(ask ?? ""); composer.current?.focus(); }}>Use these named sizes and write my message again</button>
                      </div>
                    </div>
                  ) : null}
                </div>
              </div>
            ))}
          {planning ? (
            <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
              <div><p className="chat-typing" data-testid="chat-planning">Planning the steps…</p></div></div>
          ) : null}
        </div>
        <div className="chat-foot">
          {stillOpen ? (
            <div className="part-still-open" role="status" data-testid="part-still-open">
              <p><strong>Still open:</strong> {stillOpen.question}</p>
              <button type="button" className="studio-text-button" data-testid="part-still-open-leave" onClick={() => setAside(stillOpen.id, false)}>Leave it</button>
            </div>
          ) : null}
          <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <ClickTags clicks={clicks} onRemove={(place) => setClicks((before) => before.filter((c) => c !== place))} />
            <textarea ref={composer} aria-label="Message the part assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
              placeholder={changing ? `Say what to change in stage ${changing.n}` : map ? "e.g. “IM7/8552 [45/-45/0/90]s on every wall, clamp one end, 2 kN on the other, solve”" : stages ? "Bring a part, or describe it with its sizes" : "Bring a part first"}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
            <div className="composer-footer">
              <span className="chat-note">{clicks.length ? "Shift and click adds another place" : "Nothing changes until you approve"}</span>
              <button className="send-button" type="submit" disabled={!input.trim()} aria-label="Send message"><ArrowUp size={18} /></button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}

/** A question answered from our pages, as the wing's chat shows one: the section's title as the heading and its first paragraph, then
 * the rest of it, where it is from and the others found under Details; what can be asked when the pages do not cover it. */
function FromPages({ sections }: { sections: ReferenceSection[] | null }) {
  const answer = partReferenceAnswer(sections);
  return (
    <div data-testid="part-reference">
      <h4 data-testid="part-chat-heading">{answer.heading}</h4>
      {answer.lead ? <p>{answer.lead}</p> : null}
      {answer.hint ? <p className="chat-note">{answer.hint}</p> : null}
      {answer.from ? (
        <details className="chat-details">
          <summary>{answer.from}</summary>
          {answer.details.map((p) => <p key={p.slice(0, 40)}>{p}</p>)}
          {answer.also.map((line) => <p key={line} className="chat-note">{line}</p>)}
        </details>
      ) : null}
    </div>
  );
}

