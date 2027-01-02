"use client";

import { useRef, useState, type ReactNode } from "react";
import { opening, projectOfRecord, readProjects, writeProjects } from "@/lib/project-store";
import { StudioError, approvePlan, askDraft, askPartStart, assistantInfo, chooseInReading, confirmReading, designNamed, drawPart, readStatement, type AssistantInfo, type Offered } from "@/lib/studio-api";
import { browserStorage, tabStorage } from "@/components/studio/project-context";
import { draftOutcome, putDraft, routeWorkspace, withAnswer, withoutDraft, type Draft, type WorkspaceAsk } from "@/lib/draft";
import { namedDesignStarts, putPartStart, startOutcome, startWay, statesSizes, type PartStart } from "@/lib/part-start";
import { canCarry, putHandoff } from "@/lib/handoff";
import { putRepairHandoff, readsAsRepair, wholeStatement, type RepairConfirmed } from "@/lib/repair-reading";
import { putConfirmed, readsAsPlate, showsCard, startsAsPart, type Reading, type ReadingCardData } from "@/lib/reading";
import { customerText } from "@/lib/studio-copy";
import type { PrivateTopic } from "@/lib/chat-private";
import { asChat } from "@/lib/work-view";
import { carriedTo, routeStart, TARGET_TITLES, type WorkTarget } from "@/lib/work-intent";
import { BOLTED_HREF, JOINT_HREF, PART_HREF, REPAIR_CAD_HREF, REPAIR_HREF, SCARF_HREF, WING_CAD_HREF, WORKSPACES, type FeaKindId } from "@/lib/workspaces";
import { hrefOf } from "./earlier";
import { goTo } from "./go-to";
import { ReadingCard } from "./reading-card";
import { RepairReading } from "./repair-reading";
import { couponReads, libraryName, theoryAnswer, type TheorySaid } from "./theory-answer";

/** What the opening chat answers itself, for the chat to show. */
export type StartAnswer = { kind: "private"; topic: PrivateTopic } | { kind: "theory"; asked: string; named: WorkTarget | null; said: TheorySaid };

/** What the workspace's opening message does (ADR-0124), the routing of the start box it was before the chat (amendment 4). A message is
 * answered in the chat, asked back about, or opens some work: `openWork` goes to its page, with the talk so far or (`all`) with this
 * message too. `live` is the card that waits for the engineer now, a reading to confirm or a question, as the chat's last entry. */
export function useStart({ apiBaseUrl, offered, openWork, onAnswer }: {
  apiBaseUrl: string; offered: Offered; openWork: (href: string, all?: boolean) => void; onAnswer: (answer: StartAnswer) => void;
}): { start(text: string): Promise<void>; setUp(kind: FeaKindId, text: string, all?: boolean): void; busy: string | null; asksBack: boolean; live: ReactNode } {
  const [thinking, setThinking] = useState(false);
  /** A coupon and a wing go on as the conversation; a section asked for by its name opens as itself. */
  const workOf = (target: WorkTarget) => (href: string) => openWork(target === "coupon" || target === "wing" ? asChat(href) : href);

  // the start box (ADR-0124): a request opens its section with the message; a question about FEA goes to FEA, which answers it; a
  // message that names no section is offered the three. With a model reading, a part a template makes and more than its name is drafted
  // first (ADR-0163): the draft opens on the template's CAD page, a question asked back or why there is none is said under the box, and
  // with no draft to make (no model, the day's planned requests used, the service down) the sentence is opened as before. A whole
  // problem that states the sizes of its part and that no section or template takes is read for the shape of its part (ADR-0206
  // amendment 2): the plan is shown under the box, and on the engineer's word the part is drawn and opened on the part's page, where
  // the statement goes whole to the part's agents. Where that cannot be done, the box answers as it did before.
  const [unplaced, setUnplaced] = useState<string | null>(null);
  const [drafting, setDrafting] = useState<false | "draft" | "start" | "drawing" | "reading">(false);
  const [draftSaid, setDraftSaid] = useState<{ heading: string; words: string; answers: string | null; sentence: string; from: "draft" | "start" } | null>(null);
  const [partStart, setPartStart] = useState<{ start: PartStart; problem: string | null } | null>(null);
  // a stated plate problem as read, shown to confirm before anything is set up (ADR-0233); `added` is what the engineer said after a reading
  const [mended, setMended] = useState<string | null>(null); // a whole repair's message, on its own card (ADR-0254)
  const [reading, setReading] = useState<{ read: Reading & { card: ReadingCardData }; statement: string; added: string[]; busy: false | "words" | "pick" | "confirm"; problem: string | null } | null>(null);
  const staged = useRef(false); // the API works a sentence as stages of agents (ADR-0191), as it said when the box was last sent
  const [uncarried, setUncarried] = useState<{ target: WorkTarget; text: string } | null>(null);
  function carry(target: WorkTarget, text: string) {
    // every word goes with it (ADR-0124 amendment 1); where this tab cannot carry them, it says so here and opens on a tap
    if (text.trim() && !canCarry(tabStorage())) { setUncarried({ target, text }); return; }
    if (target === "fea") { void inFea(text); return; }
    goTo(target, carriedTo(target, text, target === "coupon" ? couponReads : undefined), workOf(target));
  }
  function asBefore(text: string) {
    const ask = routeWorkspace(text, { modelReads: false, plates: offered.plates });
    if (ask.route === "workspace-open") carry(ask.target, text);
    else setUnplaced(text);
  }
  function openDraft(draft: Draft) {
    putDraft(tabStorage(), draft);
    if (draft.page === "wing") goTo("wing", {}, () => openWork(asChat(WING_CAD_HREF))); // the wing project the section opens: the example, or a new one from it
    else if (draft.page === "repair") openWork(asChat(REPAIR_CAD_HREF));
    else goTo("cad", {}, (href) => openWork(asChat(href))); // a blank project, as the CAD tile opens (ADR-0149)
  }
  /** A confirmed repair opens the page that holds it, with its answers (ADR-0254). */
  function openRepair(statement: string, confirmed: RepairConfirmed, added: string[]) {
    if (!putRepairHandoff(tabStorage(), { statement: wholeStatement(statement, added), confirmed })) return;
    openWork(confirmed.page === "scarf" ? SCARF_HREF : asChat(REPAIR_HREF));
  }
  /** A statement read for the shape of its part: the plan shown, its question asked back, or `otherwise` when it is no part to draw. */
  async function startPart(sentence: string, otherwise: () => void) {
    // where a sentence is worked as stages of agents, the statement goes whole to the part's page with no file (ADR-0206 amendment 9):
    // the agents' first stage states the shape there and draws it on the engineer's word
    if (staged.current && putPartStart(tabStorage(), { statement: sentence, file_base64: null })) { openWork(asChat(PART_HREF)); return; }
    setDrafting("start");
    try {
      const outcome = startOutcome(await askPartStart(apiBaseUrl, sentence));
      if (outcome.show === "plan") { setPartStart({ start: outcome.start, problem: null }); return; }
      if (outcome.show === "question") {
        setDraftSaid({ heading: outcome.heading, words: outcome.words, answers: sentence, sentence, from: "start" });
        return;
      }
      otherwise();
    } catch {
      otherwise(); // no start here now: the statement is opened as before
    } finally {
      setDrafting(false);
    }
  }
  /** The plan's part drawn and left, with the whole statement, for the part's page, which opens it. */
  async function drawAndOpen(start: PartStart) {
    setDrafting("drawing");
    try {
      const drawn = await drawPart(apiBaseUrl, start.description);
      if (drawn.state === "refused") { setPartStart({ start, problem: drawn.problem }); return; }
      if (!putPartStart(tabStorage(), { statement: start.statement, file_base64: drawn.file_base64 })) {
        setPartStart({ start, problem: "This browser keeps nothing for this tab, so the part cannot be handed to its page." });
        return;
      }
      openWork(PART_HREF); // "Draw it and open the part": the drawing is what was asked for
    } catch (error) {
      setPartStart({ start, problem: error instanceof StudioError ? error.message : "The part could not be drawn. Try again." });
    } finally {
      setDrafting(false);
    }
  }
  async function draft(sentence: string) {
    setDrafting("draft");
    try {
      const outcome = draftOutcome(await askDraft(apiBaseUrl, sentence));
      if (outcome.show === "open") { openDraft(outcome.draft); return; }
      // no template makes it: a statement of sizes is read for the shape of its part before the box answers as it did, and a repair opens its own page
      const next = withoutDraft(sentence, statesSizes(sentence));
      if (outcome.show === "as-before") { if (next === "part") await startPart(sentence, () => asBefore(sentence)); else asBefore(sentence); return; }
      const say = () => setDraftSaid({ heading: outcome.heading, words: outcome.words, answers: outcome.show === "question" ? sentence : null, sentence, from: "draft" });
      if (outcome.show === "refused" && next === "part") { await startPart(sentence, say); return; }
      if (outcome.show === "refused" && statesSizes(sentence)) { asBefore(sentence); return; } // a repair stated with its sizes: its page reads it
      say();
    } catch {
      asBefore(sentence); // no draft here now: the sentence is opened as before
    } finally {
      setDrafting(false);
    }
  }
  /** A stated plate problem read into fields and shown to confirm, or `otherwise` when it is about no flat plate or nothing reads here. */
  async function readPlate(statement: string, otherwise: () => Promise<void>) {
    setDrafting("reading");
    const read = await readStatement(apiBaseUrl, statement).catch(() => null);
    setDrafting(false);
    if (staged.current && startsAsPart(read)) await startPart(statement, () => void otherwise());
    else if (showsCard(read)) setReading({ read, statement, added: [], busy: false, problem: null });
    else await otherwise();
  }
  /** The card's reading made again, by the server: a pick taken by code, or the statement read with the engineer's words added. */
  async function reread(doing: "words" | "pick", ask: () => Promise<Reading>, added?: string[]) {
    setReading((r) => (r ? { ...r, busy: doing, problem: null } : r));
    try {
      const read = await ask();
      setReading((r) => (r ? { ...r, busy: false, ...(showsCard(read) ? { read, added: added ?? r.added }
        : { problem: read.reason && doing === "words" ? customerText(read.reason) || "That could not be read. Say it another way." : "That could not be read. Say it another way." }) } : r));
    } catch (error) {
      setReading((r) => (r ? { ...r, busy: false, problem: error instanceof StudioError ? error.message : "That did not go through. Try again." } : r));
    }
  }
  /** The reading confirmed: the server keeps its setup as a project with a plan, which is approved here, and the project opens on it. */
  async function confirm() {
    if (!reading) return;
    setReading({ ...reading, busy: "confirm", problem: null });
    try {
      const made = await confirmReading(apiBaseUrl, reading.read.id);
      const approval = await approvePlan(apiBaseUrl, made.project, made.plan, made.base);
      const project = projectOfRecord(approval.project);
      if (!project) throw new StudioError("The plate could not be opened. It is kept under Your projects.");
      putConfirmed(tabStorage(), { project: made.project, statement: reading.read.statement, plan: approval.plan, job: approval.job,
        blocked: approval.job ? [] : (approval.check?.problems ?? []).map((line) => customerText(line)).filter((line): line is string => !!line) });
      const store = browserStorage();
      writeProjects(opening(readProjects(store), project), store); // first in this browser's list, which is what its page opens
      openWork(asChat(hrefOf(project)));
    } catch (error) {
      setReading((r) => (r ? { ...r, busy: false, problem: error instanceof StudioError ? error.message : "The plate could not be set up. Try again." } : r));
    }
  }
  async function start(value: string) {
    const text = value.trim();
    if (!text || drafting) return;
    const answering = draftSaid?.answers ?? null;
    const answersStart = draftSaid?.from === "start";
    setDraftSaid(null);
    setPartStart(null);
    setUnplaced(null);
    setUncarried(null);
    setReading(null);
    setMended(null);
    if (!canCarry(tabStorage())) { asBefore(text); return; } // no draft a page could not be handed: said so where it would open
    if (answering) { // the answer to its question goes with the sentence it answers
      const whole = withAnswer(answering, text);
      if (answersStart) await startPart(whole, () => asBefore(whole)); else await draft(whole);
      return;
    }
    const info = apiBaseUrl ? await assistantInfo(apiBaseUrl) : null;
    const modelReads = info?.proposes ?? false;
    staged.current = info?.stages === true;
    const ask = routeWorkspace(text, { modelReads, plates: offered.plates });
    // a statement that names a design of the library is that part, whatever other flow a word of it would open (ADR-0215)
    const route = (words: string) => routeWorkspace(words, { modelReads, plates: offered.plates });
    if (staged.current && modelReads && namedDesignStarts(text, await designNamed(apiBaseUrl, text), route)) {
      await startPart(text, () => (ask.route === "draft" ? draft(text) : ask.route === "workspace-open" ? carry(ask.target, text) : setUnplaced(text)));
      return;
    }
    // a whole repair in one message is read into fields and shown to confirm, where the deployment's switch is on (ADR-0254)
    if (info?.repair_readings === true && modelReads && readsAsRepair(text)) { setMended(text); return; }
    // a layered plate stated with its sizes is read into fields and shown to confirm before anything is set up (ADR-0233)
    const onward = () => takeWay(text, ask, info);
    if (info?.readings === true && modelReads && readsAsPlate(text, ask)) await readPlate(text, onward);
    else await onward();
  }
  /** What FEA's own assistant does with a message of a blank project (ADR-0124), done here by the same fixed order (`routeStart`): a
   * question is answered in this chat, and a message that sets work up or opens another section opens it. */
  async function inFea(text: string) {
    setThinking(true);
    const named = await libraryName(apiBaseUrl, text).catch(() => null);
    setThinking(false);
    let routed = routeStart(text, named);
    if (routed.route === "library-part") {
      if (putPartStart(tabStorage(), { statement: text, file_base64: null })) { openWork(asChat(PART_HREF)); return; }
      routed = routeStart(text);
    }
    switch (routed.route) {
      case "private": onAnswer({ kind: "private", topic: routed.topic }); return;
      case "set-up": setUp(routed.kind, text); return;
      case "open": goTo(routed.target, carriedTo(routed.target, text), workOf(routed.target)); return;
      case "not-here": goTo("fea", carriedTo("fea", text), openWork); return; // FEA itself was asked for
      case "general": {
        setThinking(true);
        const said = await theoryAnswer(apiBaseUrl, text);
        setThinking(false);
        onAnswer({ kind: "theory", asked: text, named: routed.named, said });
        return;
      }
      case "library-part": return; // opened above
    }
  }
  /** Opens a kind of FEA work with the message that asked for it, or with the whole talk when a button did. */
  function setUp(kind: FeaKindId, text: string, all = false) {
    const go = (href: string) => openWork(asChat(href), all);
    if (kind === "repair" || kind === "joint") { putHandoff(tabStorage(), carriedTo(kind, text)); go(kind === "repair" ? REPAIR_HREF : JOINT_HREF); return; }
    if (kind === "bolted" || kind === "scarf") { putHandoff(tabStorage(), carriedTo(kind, text)); openWork(kind === "bolted" ? BOLTED_HREF : SCARF_HREF, all); return; } // a conversation in every view (ADR-0236, ADR-0243)
    goTo(kind, carriedTo(kind, text, kind === "coupon" ? couponReads : undefined), go);
  }
  /** The way a statement takes that no reading is shown for. */
  async function takeWay(text: string, ask: WorkspaceAsk, info: AssistantInfo | null) {
    const modelReads = info?.proposes ?? false;
    // the way is decided in one place, which the rewording bank holds every phrasing of a test to (`startWay`)
    const way = startWay(text, ask, { modelReads, staged: staged.current, platesOnModel: info?.plates_on_model === true,
      startOnModel: info?.start_on_model === true, plates: offered.plates });
    if (way === "part-or-draft") await startPart(text, () => draft(text));
    else if (way === "draft") await draft(text);
    else if (way === "part") await startPart(text, () => (ask.route === "workspace-open" ? carry(ask.target, text) : setUnplaced(text)));
    else if (way === "open" && ask.route === "workspace-open") carry(ask.target, text);
    else if (way === "model") await startPart(text, () => setUnplaced(text));
    else if (way === "fea") carry("fea", text);
    else setUnplaced(text);
  }

  const live = mended || reading || partStart || draftSaid || uncarried || unplaced ? (
    <>
    {mended ? (
      <RepairReading key={mended} apiBaseUrl={apiBaseUrl} statement={mended} onOpen={(confirmed, added) => openRepair(mended, confirmed, added)}
        onElse={(s) => { setMended(null); void assistantInfo(apiBaseUrl).catch(() => null)
          .then((info) => takeWay(s, routeWorkspace(s, { modelReads: info?.proposes ?? false, plates: offered.plates }), info)); }} />
    ) : null}
    {reading ? (
      <ReadingCard key={reading.read.id} card={reading.read.card} busy={reading.busy} problem={reading.problem}
        onPick={(key, value) => void reread("pick", () => chooseInReading(apiBaseUrl, reading.read.id, { [key]: value }))}
        onSay={(words) => { const added = [...reading.added, words]; void reread("words", () => readStatement(apiBaseUrl, reading.statement, added), added); }}
        onConfirm={() => void confirm()}
        onWithout={() => { const s = reading.statement; setReading(null); void assistantInfo(apiBaseUrl).catch(() => null)
          .then((info) => takeWay(s, routeWorkspace(s, { modelReads: info?.proposes ?? false, plates: offered.plates }), info)); }} />
    ) : null}
    {partStart ? (
      <div className="ws-start-pick" data-testid="workspace-part-start" role="status">
        <p><strong>The part, as read from your words</strong></p>
        <ol>{partStart.start.lines.map((line, i) => <li key={i}>{line}</li>)}</ol>
        <p className="studio-muted">Nothing is drawn yet. On the part’s page the rest is planned for your approval before anything is solved.</p>
        {partStart.problem ? <p className="studio-alert" data-testid="workspace-part-start-problem">{partStart.problem}</p> : null}
        <div className="ws-start-chips">
          <button type="button" data-testid="workspace-part-start-draw" disabled={!!drafting} onClick={() => void drawAndOpen(partStart.start)}>Draw it and open the part</button>
          <button type="button" data-testid="workspace-part-start-as-before" disabled={!!drafting}
            onClick={() => { const s = partStart.start.statement; setPartStart(null); asBefore(s); }}>
            Open it without this
          </button>
        </div>
      </div>
    ) : null}
    {draftSaid ? (
      <div className="ws-start-pick" data-testid="workspace-draft" data-state={draftSaid.answers ? "question" : "refused"} role="status">
        <p><strong>{draftSaid.heading}</strong></p>
        <p>{draftSaid.words}</p>
        <div className="ws-start-chips">
          <button type="button" data-testid="workspace-draft-as-before" onClick={() => { const s = draftSaid.sentence; setDraftSaid(null); asBefore(s); }}>
            Open it without a draft
          </button>
        </div>
      </div>
    ) : null}
    {uncarried ? (
      <div className="ws-start-pick" data-testid="workspace-uncarried" role="status">
        <p>Your words cannot go with it: this browser keeps nothing for this tab. Open {TARGET_TITLES[uncarried.target]} and type them there.</p>
        <div className="ws-start-chips">
          <button type="button" onClick={() => { const { target } = uncarried; setUncarried(null); goTo(target, {}, openWork); }}>Open {TARGET_TITLES[uncarried.target]}</button>
        </div>
      </div>
    ) : null}
    {unplaced ? (
      <div className="ws-start-pick" data-testid="workspace-pick" role="status">
        <p>Which section should take this?</p>
        <div className="ws-start-chips">
          {WORKSPACES.map((w) => <button type="button" key={w.id} data-workspace={w.id} onClick={() => carry(w.id, unplaced)}>{w.title}</button>)}
        </div>
      </div>
    ) : null}
    </>
  ) : null;
  const busy = drafting === "draft" ? "Making a first draft of the part…" : drafting === "start" ? "Reading the part from your words…"
    : drafting === "reading" ? "Reading your problem…" : drafting === "drawing" ? "Drawing the part…" : thinking ? "Reading your question…" : null;
  return { start, setUp, busy, asksBack: !!draftSaid?.answers, live };
}
