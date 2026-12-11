"use client";

import { useEffect, type ReactNode } from "react";
import { Check, Circle, LoaderCircle, Minus, X } from "lucide-react";
import { endedWords, factLines, laterWork, notPlacedWords, reportOf, stageHeading, stageMark, stageNote, verificationAsks, verificationRound, type AgentRequest, type Stage } from "@/lib/agent-requests";
import { announceReport } from "@/lib/agent-reports";

function Mark({ state }: { state: ReturnType<typeof stageMark> }) {
  if (state === "done") return <Check size={14} aria-label="done" />;
  if (state === "running") return <LoaderCircle size={14} className="plan-spin" aria-label="working" />;
  if (state === "failed") return <X size={14} aria-label="failed" />;
  if (state === "skipped") return <Minus size={14} aria-label="skipped" />;
  if (state === "waiting") return <Circle size={14} className="stage-dot" aria-label="waiting for you" />;
  return <Circle size={14} aria-label="not started" />;
}

/** A Verification agent's stage (ADR-0221 amendment 1): the pass rule in the server's lines, confirmed before anything is compared; then
 * the last round's answer, its verdict first; and what the engineer may do next. The step a round offers is the plan drawn under it. */
function VerificationRows({ stage, busy, onRound, onChange }: { stage: Stage; busy: boolean; onRound?: () => void; onChange?: () => void }) {
  const held = stage.verifying;
  if (!held) return null;
  const asks = verificationAsks(stage);
  const last = verificationRound(stage);
  return (
    <div className="stage-verification" data-testid="stage-verification" data-asks={asks ?? undefined}>
      {held.lines.length ? (
        <>
          <p className="chat-note" data-testid="verification-rule-heading">{last ? "The pass rule you confirmed" : "The pass rule"}</p>
          <ul className="verification-rule" data-testid="verification-rule">{held.lines.map((line) => <li key={line}>{line}</li>)}</ul>
        </>
      ) : null}
      {asks === "answer" ? (
        <p className="chat-note"><button type="button" className="chat-link" data-testid="verification-answer" onClick={onChange}>Answer in the message box</button></p>
      ) : null}
      {asks === "confirm" ? (
        <div className="chat-actions">
          <button type="button" className="chat-primary" data-testid="verification-confirm" disabled={busy} onClick={onRound}>{busy ? "Comparing…" : "Confirm and compare"}</button>
          <button type="button" className="chat-secondary" data-testid="verification-change" disabled={busy} onClick={onChange}>Change</button>
        </div>
      ) : null}
      {last ? (
        <>
          <p className="chat-note" data-testid="verification-round">{last.round}</p>
          {last.verdict ? <p className="stage-found" data-testid="verification-verdict">{last.verdict}</p> : null}
          {last.compared.map((line) => <p key={line} className="chat-note" data-testid="verification-line">{line}</p>)}
          {last.more.length ? (
            <details className="verification-more" data-testid="verification-more">
              <summary>What was checked</summary>
              {last.more.map((line) => <p key={line} className="chat-note">{line}</p>)}
            </details>
          ) : null}
          {last.question ? <p className="proposal-question" data-testid="verification-question">{last.question}</p> : null}
          {last.step ? <p className="stage-found" data-testid="verification-step">One step, on your approval: {last.step}</p> : null}
        </>
      ) : null}
      {asks === "further" ? (
        <>
          <p className="chat-note">To change the model or the target, say it in a new message. Otherwise the next round checks further.</p>
          <div className="chat-actions">
            <button type="button" className="chat-primary" data-testid="verification-further" disabled={busy} onClick={onRound}>{busy ? "Checking…" : "Check further"}</button>
          </div>
        </>
      ) : null}
      {asks === "step" ? (
        <p className="chat-note">Approve the step below, or{" "}
          <button type="button" className="chat-link" data-testid="verification-without" disabled={busy} onClick={onRound}>go on without it</button>.</p>
      ) : null}
    </div>
  );
}

/** A request worked as stages (ADR-0191), on one card in the assistant's chat: each stage under its agents' names with one line of
 * what it does, ticking off as the request goes. A stage that only reads shows what it found, in the engine's words, and needs no
 * tap. A stage that changes or runs the model shows its plan (`planOf`), approved once for the stage; nothing changes before that. */
export function StageCard({ request, planOf, problem, changing = null, onKeep, approved = false, onRound, onChange, comparing = null }: {
  request: AgentRequest;
  /** the plan of a working stage as the page carries it, drawn inside the stage's row; null while the stage has none */
  planOf: (stage: Stage) => ReactNode;
  /** a step of the request the page could not ask for, in its words */
  problem: string | null;
  /** the number of the waiting stage whose change the engineer is about to type in the message box (ADR-0191 amendment 7) */
  changing?: number | null;
  /** the stage kept as it is: no change is typed after all */
  onKeep?: () => void;
  /** the engineer approved the request (ADR-0191 amendment 8): the working stages after that one go on without a tap */
  approved?: boolean;
  /** the engineer's word to go on at a Verification agent's stage (ADR-0221 amendment 1): its rule confirmed, or its next round */
  onRound?: (n: number) => void;
  /** "Change" or "Answer" at a Verification agent's stage: the next message says it */
  onChange?: (n: number) => void;
  /** the number of the verification stage whose round is being worked */
  comparing?: number | null;
}) {
  const { heading, aside } = stageHeading(request);
  const ended = endedWords(request);
  // a report a stage wrote is the project's newest: the model tree's Report row reads it (ADR-0192, slice 4d)
  const written = request.stages.map(reportOf).filter((id): id is string => id !== null).join(" ");
  useEffect(() => { if (written) announceReport(written.split(" ").at(-1)!, false); }, [written]);
  if (!request.stages.length) {
    return (
      <div className="plan-card stage-card" data-testid="stage-card" data-state={request.state}>
        <h4>{request.state === "question" ? "One question first" : "Not something the agents here can work on"}</h4>
        <p className={request.state === "question" ? "proposal-question" : undefined} data-testid="stage-ended">{ended}</p>
        {request.state === "question" ? <p className="chat-note">Answer here, and the stages are listed again with your answer.</p> : null}
      </div>
    );
  }
  return (
    <div className="plan-card stage-card" data-testid="stage-card" data-state={request.state}>
      <div className="plan-head"><h4 data-testid="stage-heading">{heading}</h4>{aside ? <span className="plan-aside" data-testid="stage-aside">{aside}</span> : null}</div>
      <ol className="stage-list" data-testid="stage-list">
        {request.stages.map((stage) => {
          const mark = stageMark(request, stage);
          const facts = stage.onlyReads && !stage.verifying ? factLines(stage) : null;
          const plan = stage.onlyReads && !stage.verifying ? null : planOf(stage);
          return (
            <li key={stage.id} data-stage={stage.n} data-state={stage.state} data-mark={mark} data-reads={stage.onlyReads || undefined}>
              <span className={`plan-mark plan-mark-${mark === "waiting" ? "running" : mark}`}><Mark state={mark} /></span>
              <div className="stage-body">
                <p className="stage-line">
                  {stage.shown.map((name) => <span key={name} className="plan-role stage-agent" data-agent={name.toLowerCase()} data-testid="stage-agent">{name}</span>)}
                  <span data-testid="stage-does">{stage.does}</span>
                </p>
                {facts?.found ? <p className="stage-found" data-testid="stage-found">{facts.found}</p> : null}
                {facts?.more.map((line) => <p key={line} className="chat-note">{line}</p>)}
                {reportOf(stage) ? <p className="chat-note"><button type="button" className="chat-link" data-testid="stage-open-report"
                  onClick={() => announceReport(reportOf(stage)!, true)}>Open the report</button></p> : null}
                {stage.onlyReads && stage.state === "done" ? <p className="chat-note" data-testid="stage-read-only">Read only: nothing was changed.</p> : null}
                {stageNote(request, stage) ? <p className="chat-note" data-testid="stage-note">{stageNote(request, stage)}</p> : null}
                {stage.changes.map((said, i) => <p key={i} className="chat-note" data-testid="stage-changed">{stage.verifying ? "Said by you" : "Changed by you"}: “{said}”</p>)}
                {stage.verifying ? <VerificationRows stage={stage} busy={comparing === stage.n} onRound={onRound ? () => onRound(stage.n) : undefined}
                  onChange={onChange ? () => onChange(stage.n) : undefined} /> : null}
                {plan}
                {plan && !approved && stage.state === "waiting" && stage.plan?.state === "proposed" && laterWork(request, stage.n)
                  ? <p className="chat-note" data-testid="stage-once">One approval covers the whole request: the later stages go on without another tap.</p> : null}
                {changing === stage.n && stage.state === "waiting" ? (
                  <p className="chat-note stage-changing" data-testid="stage-changing">{stage.verifying
                    ? "Say it in the message box. The pass rule is stated again with it, and nothing is compared until you confirm."
                    : "Say what to change in the message box. This stage is planned again with it, and nothing changes until you approve."}{" "}
                    {onKeep ? <button type="button" className="chat-link" data-testid="stage-keep" onClick={onKeep}>Keep it as it is</button> : null}</p>
                ) : null}
              </div>
            </li>
          );
        })}
      </ol>
      {notPlacedWords(request) ? <p className="chat-note" data-testid="stage-not-placed">{notPlacedWords(request)}</p> : null}
      {ended ? <p className={request.state === "question" ? "proposal-question" : "chat-note"} data-testid="stage-ended">{ended}</p> : null}
      {approved && request.state !== "done" && request.stages.some((s) => !s.onlyReads && s.state === "planned")
        ? <p className="chat-note" data-testid="stage-approved">Approved by you: the stages still to come go on by themselves.</p> : null}
      {problem ? <p className="chat-problem" data-testid="stage-problem">{problem}</p> : null}
    </div>
  );
}
