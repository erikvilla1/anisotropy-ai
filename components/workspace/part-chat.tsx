"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowUp, MessagesSquare } from "lucide-react";
import { MAX_MESSAGE, approvePartPlan, askPartPlan, noPlanner, partReferences, readPartPlan, reportPartPlanStep, StudioError, type Plan, type ReferenceSection } from "@/lib/studio-api";
import { newKindFlow, type KindFlow } from "@/lib/plan-kinds";
import { couponHandoff, partReferenceAnswer, readPartAsk } from "@/lib/part-chat";
import { customerText } from "@/lib/studio-copy";
import { EXAMPLE_PART } from "@/lib/part-page";
import { goTo } from "./go-to";
import { usePart } from "./part-context";
import { PartPlanCard } from "./part-plan";

type Entry =
  /** a message sent; `pages` when it was answered from our pages rather than planned */
  | { id: number; role: "user"; text: string; pages?: true }
  /** a sentence planned by the API (ADR-0171), its card and where it stands */
  | { id: number; role: "plan"; flow: KindFlow }
  /** a question of rules or theory, answered from the sections of our pages its words find, once the API answers (ADR-0127 amendment 1) */
  | { id: number; role: "reference"; sections: ReferenceSection[] | null }
  /** a plan that could not be made, in the page's words */
  | { id: number; role: "problem"; title: string; text: string };

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const NO_PLANS = "Plans are not available on this page right now, so nothing was changed.";

/** The part's chat (ADR-0172), on the right of the model: what the file was read as and what it does not say, then each sentence
 * planned by the API with the part's map and the setup the page holds (ADR-0171), shown on the plan's card and approved once. The
 * approval takes the setup the plan leaves, and the page solves it with the file it holds. A question of rules or theory is answered
 * from our reference pages instead, as the wing's chat answers its own (`readPartAsk`, ADR-0127 amendment 1). It computes nothing:
 * every number it shows is the result's. */
export function PartChat() {
  const { apiBaseUrl, map, file, setup, adopt, startSolve, startDesign, startRepair } = usePart();
  const router = useRouter();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const [planning, setPlanning] = useState(false);
  const next = useRef(1);
  const composer = useRef<HTMLTextAreaElement>(null);
  const planAsking = useRef<string | null>(null); // the sentence a plan's question back belongs to
  const live = useRef({ entries, map, setup });
  live.current = { entries, map, setup };
  const nextId = () => { next.current += 1; return next.current; };
  const updateFlow = useCallback((id: number, change: (flow: KindFlow) => KindFlow) =>
    setEntries((list) => list.map((e) => (e.id === id && e.role === "plan" ? { ...e, flow: change(e.flow) } : e))), []);
  // a new part starts a new conversation: the plans before were of another part
  useEffect(() => { setEntries([]); planAsking.current = null; }, [map]);
  // a message just sent is brought to the top of the column, so its answer is read from its first line as it arrives
  const newest = useRef<HTMLDivElement>(null);
  const asked = entries.filter((e) => e.role === "user").length;
  useEffect(() => { if (asked) newest.current?.scrollIntoView({ block: "start", behavior: "auto" }); }, [asked]);
  const lastAsked = [...entries].reverse().find((e) => e.role === "user")?.id;

  function send() {
    const message = input.trim();
    if (!message) return;
    setInput("");
    const asking = planAsking.current; // a plan's question back is answered by this message
    planAsking.current = null;
    if (readPartAsk(message, !!asking).route === "part-reference") { answerFromPages(message); return; }
    void planFor(message, asking ? `${asking.replace(/[.\s]+$/, "")}. ${message}` : message);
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

  /** A sentence planned by the API on the part the page holds (ADR-0171): a part is not a kept project, so its map and setup go with it. */
  async function planFor(said: string | null, ask: string) {
    if (said !== null) setEntries((list) => [...list, { id: nextId(), role: "user", text: said }]);
    const part = live.current.map;
    if (!part || !apiBaseUrl) {
      setEntries((list) => [...list, { id: nextId(), role: "problem", title: "No part yet", text: apiBaseUrl ? "Bring the part's STEP file first: drop it on the model's area." : "The analysis service is not set up on this page." }]);
      return;
    }
    setPlanning(true);
    let plan: Plan;
    try {
      plan = await askPartPlan(apiBaseUrl, ask, part, live.current.setup);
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
    if (plan.state === "question") planAsking.current = ask;
    setEntries((list) => [...list, { id: nextId(), role: "plan", flow: newKindFlow(plan) }]);
  }

  /** The plan approved with the map and the setup the page holds: the server makes the changes and checks the setup they leave; the
   * page takes that setup and, when the plan solves, designs the layup or repairs a wall and its check passed, starts the solve, the
   * design or the repair with the file it holds (ADR-0172 amendments 2 and 3). A part or a setup changed since the plan (409) changes nothing. */
  async function approve(id: number) {
    const entry = live.current.entries.find((e) => e.id === id);
    const part = live.current.map;
    if (!entry || entry.role !== "plan" || entry.flow.stage !== "proposed" || !part) return;
    const plan = entry.flow.plan;
    updateFlow(id, (f) => ({ ...f, stage: "approving", problem: null, since: Date.now() }));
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
    updateFlow(id, (f) => ({ ...f, stage: "approved", plan: approved.plan, left: JSON.stringify(approved.setup) }));
    if (approved.plan.state === "stopped") return;
    // the part opened as the open-hole coupon (ADR-0171 amendment 4, ADR-0172 amendment 6): the coupon's chat on the FEA page takes it,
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
        const job = await startDesign(approved.setup, designStep.design);
        updateFlow(id, (f) => ({ ...f, design: job }));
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
        const job = await startRepair(approved.setup, repairStep.repair);
        updateFlow(id, (f) => ({ ...f, repair: job }));
      } catch (error) {
        updateFlow(id, (f) => ({ ...f, repairProblem: error instanceof StudioError ? error.message : "The repair could not be started. Try again." }));
      }
      return;
    }
    const solveStep = approved.plan.steps.find((s) => s.tool === "solve");
    if (!solveStep || solveStep.state !== "planned") return;
    try {
      const job = await startSolve(approved.setup);
      updateFlow(id, (f) => ({ ...f, solve: job }));
    } catch (error) {
      updateFlow(id, (f) => ({ ...f, solveProblem: error instanceof StudioError ? error.message : "The solve could not be started. Try again." }));
    }
  }

  /** The sentence planned back in the message box, to change and send again. */
  function edit(id: number, said: string) {
    updateFlow(id, (f) => (f.stage === "proposed" ? { ...f, stage: "edited" } : f));
    setInput(said);
    window.setTimeout(() => composer.current?.focus(), 0);
  }

  const open = map?.kind.open ?? [];
  return (
    <div className="studio-panel wing-assistant part-assistant" data-testid="part-assistant">
      <h3>Part assistant</h3>
      <div className="wing-chat part-chat" data-testid="part-chat">
        <div className="wing-chat-scroll" aria-live="polite" aria-relevant="additions">
          {map ? (
            <div className="chat-assistant" data-testid="part-read">
              <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
              <div>
                <h4>{capital(map.kind.is)}, {map.walls.length} walls</h4>
                <p>{capital(map.kind.says)}.</p>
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
          ) : <p className="studio-muted" data-testid="part-chat-empty">Bring a part as a STEP file, then tell me what to do with it.</p>}
          {entries.map((e) => e.role === "user"
            ? <div className="chat-user" key={e.id} ref={e.id === lastAsked ? newest : undefined}>{e.text}</div>
            : (
              <div className="chat-assistant" key={e.id} data-testid="part-chat-answer" data-kind={e.role}>
                <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
                <div>
                  {e.role === "plan" ? (
                    <PartPlanCard flow={e.flow} onFlow={(change) => updateFlow(e.id, change)} onApprove={() => void approve(e.id)}
                      onEdit={() => edit(e.id, e.flow.plan.ask)} onPlanAgain={() => void planFor(null, e.flow.plan.ask)} />
                  ) : e.role === "reference" ? <FromPages sections={e.sections} />
                    : <><h4>{e.title}</h4><p className="chat-problem" role="alert" data-testid="plan-failed">{e.text}</p></>}
                </div>
              </div>
            ))}
          {planning ? (
            <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
              <div><p className="chat-typing" data-testid="chat-planning">Planning the steps…</p></div></div>
          ) : null}
        </div>
        <div className="chat-foot">
          <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <textarea ref={composer} aria-label="Message the part assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
              placeholder={map ? "e.g. “IM7/8552 [45/-45/0/90]s on every wall, clamp one end, 2 kN on the other, solve”" : "Bring a part first"}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
            <div className="composer-footer">
              <span className="chat-note">Nothing changes until you approve</span>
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

