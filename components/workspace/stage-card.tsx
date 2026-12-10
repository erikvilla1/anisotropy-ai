"use client";

import { useEffect, type ReactNode } from "react";
import { Check, Circle, LoaderCircle, Minus, X } from "lucide-react";
import { awaitsPick, designsOf, endedWords, factLines, laterWork, notPlacedWords, reportOf, stageHeading, stageMark, stageNote, type AgentRequest, type Stage } from "@/lib/agent-requests";
import { announceReport } from "@/lib/agent-reports";

function Mark({ state }: { state: ReturnType<typeof stageMark> }) {
  if (state === "done") return <Check size={14} aria-label="done" />;
  if (state === "running") return <LoaderCircle size={14} className="plan-spin" aria-label="working" />;
  if (state === "failed") return <X size={14} aria-label="failed" />;
  if (state === "skipped") return <Minus size={14} aria-label="skipped" />;
  if (state === "waiting") return <Circle size={14} className="stage-dot" aria-label="waiting for you" />;
  return <Circle size={14} aria-label="not started" />;
}

/** A request worked as stages (ADR-0191), on one card in the assistant's chat: each stage under its agents' names with one line of
 * what it does, ticking off as the request goes. A stage that only reads shows what it found, in the engine's words, and needs no
 * tap. A stage that changes or runs the model shows its plan (`planOf`), approved once for the stage; nothing changes before that. */
export function StageCard({ request, planOf, problem, changing = null, onKeep, approved = false, onPick }: {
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
  /** one of the designs a stage's search found picked by the engineer (ADR-0209 amendment 4), by the stage and the design's rank */
  onPick?: (n: number, rank: number) => void;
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
          const facts = stage.onlyReads ? factLines(stage) : null;
          const plan = stage.onlyReads ? null : planOf(stage);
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
                {designsOf(stage).length ? (
                  <ol className="chat-options" data-testid="stage-designs">
                    {designsOf(stage).map((d) => (
                      <li key={d.rank} data-rank={d.rank}>
                        <p className="stage-found">{d.title}</p>
                        <p className="chat-note">{d.line}</p>
                        {awaitsPick(stage) && onPick ? <button type="button" className="chat-link" data-testid="stage-pick" onClick={() => onPick(stage.n, d.rank)}>Pick this one</button> : null}
                      </li>
                    ))}
                  </ol>
                ) : null}
                {awaitsPick(stage) ? <p className="chat-note" data-testid="stage-pick-note">From the hand calculation. Nothing is applied by a pick: the stages after it work on the design you pick.</p> : null}
                {reportOf(stage) ? <p className="chat-note"><button type="button" className="chat-link" data-testid="stage-open-report"
                  onClick={() => announceReport(reportOf(stage)!, true)}>Open the report</button></p> : null}
                {stage.onlyReads && stage.state === "done" ? <p className="chat-note" data-testid="stage-read-only">Read only: nothing was changed.</p> : null}
                {stageNote(request, stage) ? <p className="chat-note" data-testid="stage-note">{stageNote(request, stage)}</p> : null}
                {stage.changes.map((said, i) => <p key={i} className="chat-note" data-testid="stage-changed">Changed by you: “{said}”</p>)}
                {plan}
                {plan && !approved && stage.state === "waiting" && stage.plan?.state === "proposed" && laterWork(request, stage.n)
                  ? <p className="chat-note" data-testid="stage-once">One approval covers the whole request: the later stages go on without another tap.</p> : null}
                {changing === stage.n && stage.state === "waiting" ? (
                  <p className="chat-note stage-changing" data-testid="stage-changing">Say what to change in the message box. This stage is planned again with it, and nothing changes until you approve.{" "}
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
