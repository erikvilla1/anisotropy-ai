"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Check, Circle, CircleAlert, LoaderCircle, Minus, X } from "lucide-react";
import { answerResult, readPlace, readResultRequest, reportPlanStep, type Plan, type StepState } from "@/lib/studio-api";
import { asksPlace, placeAsked, placeShown, placeStepAnswer } from "@/lib/place-answer";
import { failureStepAnswer } from "@/lib/result-failure";
import { asksTrust, trustAnswer, trustOf } from "@/lib/trust-answer";
import { resultOffer } from "@/lib/result-question";
import { answersDue, CHECK_YOUR_MESSAGE, planCase, planCount, planDrawing, planPastJobs, runLists, stepsToReport, stepViews, type StepView } from "@/lib/plan-steps";
import { qaNote, qaReady, readQa, type QaReading } from "@/lib/plan-qa";
import { factsOf, olderNote, readAt, whyLines } from "@/lib/result-why";
import { keepUnits } from "@/lib/number-format";
import { plannedAnswer } from "@/lib/studio-answer";
import { printed } from "@/lib/studio-colors";
import { customerText } from "@/lib/studio-copy";
import { leftUnanswered, unreadLines } from "@/lib/proposals";
import { revealPanel } from "@/components/workspace/panels/step-panel";
import { UnreadList } from "./proposal-card";
import { useProject } from "./project-context";

/** Where a plan stands on the page (ADR-0144): shown and waiting for the engineer, being approved, approved and running, changed under
 * it (the server's 409), put back into the chat box to edit, or not approved for another reason (`problem`). The QA and the answers are
 * the page's own steps, kept here with what was reported of each, so the card survives the chat re-rendering it. */
export type PlanFlow = {
  plan: Plan;
  stage: "proposed" | "approving" | "approved" | "stale" | "edited";
  /** the run the approval started, followed as one this page started */
  job: string | null;
  /** the words of an approval that did not go through, or of a stale plan */
  problem: string | null;
  /** the setup check's lines when the server stopped the plan at its check */
  blocked: string[];
  qa: QaReading | null;
  /** each answer step as it was given, by its step's number: a plan may ask more than one */
  answers: Record<number, PlanAnswerShown>;
  reported: Record<number, StepState>;
  /** whether the Results tab was opened for this plan's run */
  opened: boolean;
};
/** An answer step as the card shows it: under way, given (its heading first, the rest under Details) or not given. */
export type PlanAnswerShown = { state: "running" | "done" | "failed"; heading: string | null; more: string[]; note: string | null };

export const newFlow = (plan: Plan): PlanFlow => ({ plan, stage: "proposed", job: null, problem: null, blocked: [], qa: null, answers: {}, reported: {}, opened: false });

const ROLE_CLASS: Record<string, string> = { Geometry: "geometry", Setup: "setup", Solver: "solver", QA: "qa", Report: "report" };
const QA_MARK = { pass: <Check size={13} aria-label="pass" />, warning: <CircleAlert size={13} aria-label="warning" />, stop: <X size={13} aria-label="stop" /> };

function StateMark({ state }: { state: StepState }) {
  if (state === "done") return <Check size={14} aria-label="done" />;
  if (state === "running") return <LoaderCircle size={14} className="plan-spin" aria-label="running" />;
  if (state === "failed") return <X size={14} aria-label="failed" />;
  if (state === "skipped") return <Minus size={14} aria-label="skipped" />;
  return <Circle size={14} aria-label="waiting" />;
}

/** A plan made from the engineer's sentence (ADR-0144): its steps under their roles, one plain line each, the regions it holds and loads
 * drawn dashed on the model, and one approval. Once approved, each step ticks off as the run goes; the page carries the QA (the result's
 * own checks, `lib/plan-qa.ts`) and the answer (the step's question, answered in words from the result's fact sheet), and reports each. */
export function PlanCard({ flow, onFlow, onApprove, onEdit, onPlanAgain, onUsual, onRun, stage: inStage }: {
  flow: PlanFlow;
  onFlow: (update: (flow: PlanFlow) => PlanFlow) => void;
  onApprove: () => void;
  /** the sentence back in the message box */
  onEdit: () => void;
  onPlanAgain: () => void;
  /** the message read as before, by the page's own readers and a model's reading of the setup */
  onUsual: () => void;
  /** every step ended with its run solved: a sentence of several cases plans its next case then (ADR-0144 amendment 5) */
  onRun?: () => void;
  /** the plan is a stage's (ADR-0191 amendment 5): its steps under their agents' names, one approval for the stage, and a word to the
   * stage card once every step has ended and been reported, so the request can go on */
  stage?: { agents: Record<number, string>; onEnded: () => void };
}) {
  const { apiBaseUrl, run, project } = useProject();
  const { plan, stage } = flow;
  const ours = stage === "approved" && !!flow.job && run.job?.job_id === flow.job;
  const job = ours ? run.job : null;
  const lastJob = useRef(job);
  if (job) lastJob.current = job;
  const views = useMemo(() => stepViews(plan, { approved: stage === "approved", job: job ?? (stage === "approved" ? lastJob.current : null), qa: flow.qa, answer: null,
    answers: Object.fromEntries(Object.entries(flow.answers).map(([n, a]) => [n, { state: a.state, line: a.heading }])) }), [plan, stage, job, flow.qa, flow.answers]);
  const results = ours && run.loadedJob === flow.job ? run.fields : null;

  // the Results tab opens once the run's results are read
  useEffect(() => {
    if (!results || flow.opened) return;
    window.setTimeout(() => revealPanel("outputs"), 0);
    onFlow((f) => ({ ...f, opened: true }));
  }, [results, flow.opened, onFlow]);

  // the QA: the result's own checks, once the run is done and its fields read with the mesh study it wrote
  useEffect(() => {
    if (flow.qa || !job || !results || !qaReady(job, results)) return;
    onFlow((f) => ({ ...f, qa: readQa(job, results) }));
  }, [flow.qa, job, results, onFlow]);

  // the answers: each answer step's own question, answered in words from the result's fact sheet (the package's own verdict where none
  // is written), all asked at once and each once (ADR-0144 amendment 15): each reads the same result on its own
  const asked = useRef(new Set<number>());
  const due = (stage === "approved" ? answersDue(views) : []).join(","); // a string, so the effect runs when the steps due change
  useEffect(() => {
    if (!results || !due) return;
    // the fact sheet arrives after the fields (ADR-0056 amendment 11): a run that writes one is waited for, so no answer is given up on
    if (!run.explanation && job && "explanation" in job.outputs) return;
    const now = due.split(",").map(Number);
    for (const answerStep of plan.steps) {
      if (answerStep.tool !== "answer" || !now.includes(answerStep.n) || asked.current.has(answerStep.n)) continue;
      const n = answerStep.n;
      asked.current.add(n);
      const given = (answer: PlanAnswerShown) => onFlow((f) => ({ ...f, answers: { ...f.answers, [n]: answer } }));
      given({ state: "running", heading: null, more: [], note: null });
      const facts = factsOf(run.explanation);
      const question = answerStep.question ?? plan.ask;
      // how far the result can be trusted: the chat's own answer from the run's study of its mesh and what the model leaves out, the
      // same words the chat gives, with no model (ADR-0099 amendment 7)
      if (asksTrust(question)) {
        const meshLine = readQa({ result: job?.result ?? null }, results).checks.find((c) => c.id === "mesh") ?? null;
        const said = trustAnswer(trustOf(results, job?.result ?? null, false, meshLine, printed), printed, question);
        given({ state: "done", heading: said.title, more: said.lines, note: null });
        continue;
      }
      // the first ply to fail and nothing more: the package's own first-ply failure as the chat gives it, with no model (amendment 17)
      const first = failureStepAnswer(question, results, printed);
      if (first) { given(first); continue; }
      // no answer in words: the run's own reading of the question where it asks for the reaction, a displacement or the modulus, else
      // the verdict beside its number as before (ADR-0144 amendment 16)
      const fallback = () => plannedAnswer(question, results, printed);
      const inWords = () => (facts && apiBaseUrl ? answerResult(apiBaseUrl, question, facts) : Promise.reject(new Error("no fact sheet")))
        .then((answer) => {
          const lines = whyLines(answer, false, readAt(facts), olderNote(facts));
          given(lines.prose.length ? { state: "done", heading: lines.heading, more: lines.more, note: lines.note } : fallback());
        })
        .catch(() => given(fallback()));
      // a question of a value at a place ("the stress concentration factor at the hole") is read as a place and answered by the API's
      // reader from the run's stored result (ADR-0181 amendment 1); anything else, or a place not read, is answered in words as before
      const runId = flow.job;
      // an answer of a confirmed reading names the place and the quantity it reads, so no model is asked where it is (ADR-0233)
      if (answerStep.read && apiBaseUrl && runId) {
        readPlace(apiBaseUrl, runId, answerStep.read.place, answerStep.read.quantity)
          .then((read) => given(placeStepAnswer(placeShown(read)))).catch(() => inWords());
        continue;
      }
      const atPlace = placeAsked(question, answerStep.quote); // the place's numbers as the engineer wrote them (ADR-0181 amendment 5)
      if (!apiBaseUrl || !runId || !asksPlace(atPlace)) { void inWords(); continue; }
      readResultRequest(apiBaseUrl, resultOffer(results, atPlace, null))
        .then(async (reading) => {
          const r = reading.request;
          if (r?.kind !== "place" || !r.place || !r.quantity) return inWords();
          given(placeStepAnswer(placeShown(await readPlace(apiBaseUrl, runId, r.place, r.quantity))));
        })
        .catch(() => inWords());
    }
  }, [due, plan.steps, results, run.explanation, job, apiBaseUrl, plan.ask, flow.job, onFlow]);

  // a plan of one case of several: once every step has ended with its run solved, the next case is planned, once (ADR-0144 amendment 5)
  const ranAll = stage === "approved" && planCount(views).ended && views.some((v) => v.tool === "run" && v.state === "done");
  const told = useRef(false);
  useEffect(() => {
    if (!ranAll || told.current || !onRun) return;
    told.current = true;
    onRun();
  }, [ranAll, onRun]);

  // each step the page carries is reported to the plan as it starts and ends; a report that does not go through is not tried again
  const sent = useRef(new Set<string>());
  useEffect(() => {
    if (stage !== "approved" || !apiBaseUrl) return;
    const due = stepsToReport(views, flow.reported).filter((r) => !sent.current.has(`${r.n}:${r.state}`));
    if (!due.length) return;
    for (const r of due) {
      sent.current.add(`${r.n}:${r.state}`);
      const note = r.n === plan.steps.find((s) => s.tool === "qa")?.n && flow.qa ? qaNote(flow.qa) : r.note;
      void reportPlanStep(apiBaseUrl, project.id, plan.id, r.n, r.state, note).catch(() => undefined);
    }
    onFlow((f) => ({ ...f, reported: { ...f.reported, ...Object.fromEntries(due.map((r) => [r.n, r.state])) } }));
  }, [views, stage, flow.reported, flow.qa, apiBaseUrl, project.id, plan.id, plan.steps, onFlow]);

  // a stage's plan, once every step has ended and the page has reported its own: the stage card asks for the request's next step
  const closed = useRef(false);
  const onEnded = inStage?.onEnded;
  useEffect(() => {
    if (!onEnded || closed.current || stage !== "approved" || !planCount(views).ended) return;
    if (stepsToReport(views, flow.reported).length) return;
    closed.current = true;
    onEnded();
  }, [onEnded, stage, views, flow.reported]);

  return (
    <PlanFrame plan={plan} stage={stage} views={views} problem={flow.problem} blocked={flow.blocked} drawn={stage === "proposed" && planDrawing(plan) !== null}
      agents={inStage?.agents} inStage={!!inStage} editLabel={inStage ? "Change" : undefined}
      approveLabel={inStage ? "Approve" : plan.steps.some((s) => s.tool === "run") ? "Approve and run" : "Approve"} onApprove={onApprove} onEdit={onEdit} onPlanAgain={onPlanAgain}
      onUsual={() => { onFlow((f) => ({ ...f, stage: "edited" })); onUsual(); }}>
      {flow.qa ? (
        <ul className="plan-qa" data-testid="plan-qa" data-verdict={flow.qa.verdict}>
          {flow.qa.checks.map((c) => <li key={c.id} data-check={c.id} data-verdict={c.verdict} className={`plan-qa-${c.verdict}`}>{QA_MARK[c.verdict]} <span>{c.line}</span></li>)}
        </ul>
      ) : null}
      {plan.steps.filter((s) => s.tool === "answer" && flow.answers[s.n] && flow.answers[s.n].state !== "running")
        .map((s) => <PlanAnswerBlock key={s.n} answer={flow.answers[s.n]} n={s.n} />)}
    </PlanFrame>
  );
}

/** What a plan's card shows while its approval carries runs inside the request (ADR-0144, step 5): what runs, about how long, and the
 * seconds so far, so a solve that takes a minute is plainly under way. */
export function PlanWaiting({ words, since }: { words: string; since: number | null }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const seconds = since === null ? 0 : Math.max(0, Math.floor((now - since) / 1000));
  return (
    <div className="plan-waiting" data-testid="plan-waiting" role="status">
      <LoaderCircle size={14} className="plan-spin" aria-hidden="true" />
      <span>{words}</span>
      <span className="plan-waiting-time" data-testid="plan-waiting-time">{seconds} s</span>
    </div>
  );
}

/** An answer step given in words, as a plan's card shows it: its heading first, the rest under Details. */
export function PlanAnswerBlock({ answer, n, children }: { answer: PlanAnswerShown; n?: number; children?: ReactNode }) {
  return (
    <div className="plan-answer" data-testid="plan-answer" data-state={answer.state} data-step={n}>
      <p className="plan-answer-heading" data-testid="plan-answer-heading"><strong>{answer.heading}</strong></p>
      {answer.more.length || answer.note || children ? (
        <details className="chat-details"><summary>Details</summary>
          {answer.more.map((line, i) => <p key={i}>{line}</p>)}
          {answer.note ? <p className="chat-note">{answer.note}</p> : null}
          {children}
        </details>
      ) : null}
    </div>
  );
}

/** The past jobs a plan was read beside, said on its card (ADR-0222 amendment 7): the engineer sees which of their closed jobs the
 * assistant was shown with the message. Nothing for a plan shown none. */
function PastJobsNote({ plan }: { plan: Plan }) {
  const said = planPastJobs(plan);
  return said ? <p className="chat-note" data-testid="plan-past-jobs">{said}</p> : null;
}

/** What the run really uses, before the approval (ADR-0251): what it takes that the message did not say, and what the message says that it
 * does not take. The library's values and the standard settings stand under one line that opens. */
function RunLists({ plan }: { plan: Plan }) {
  const said = runLists(plan);
  if (!said) return null;
  const folded = said.folded ? (
    <details className="chat-details" data-testid="plan-also-folded"><summary>{said.folded.summary}</summary>
      <ul>{said.folded.lines.map((line) => <li key={line}>{keepUnits(line)}</li>)}</ul>
    </details>
  ) : null;
  const unused = said.unused.length ? (
    <section className="plan-list" data-testid="plan-not-used"><h5>{said.unusedHeading}</h5>
      <ul>{said.unused.map((line, i) => <li key={`${line}-${i}`}>{keepUnits(line)}</li>)}</ul>
    </section>
  ) : null;
  return (
    <>
      {said.unusedFirst ? unused : null}
      {said.uses.length ? (
        <section className="plan-list" data-testid="plan-also-uses"><h5>The run also uses</h5>
          <ul>{said.uses.map((line) => <li key={line}>{keepUnits(line)}</li>)}</ul>
          {folded}
        </section>
      ) : folded}
      {said.unusedFirst ? null : unused}
    </>
  );
}

/** The card a plan is shown on (ADR-0144), the same on every page that plans: a question back, under the steps read when the server asked
 * it on what they leave (ADR-0172 amendment 1); a refused or capped plan with its reason
 * and the ways on; or the steps under their roles, one plain line each, ticking off as they run, with Approve and Edit before the
 * approval and Plan again once the setup changed under it. Each page passes the steps as they stand (`views`) and, under them, what its
 * runs show (`children`); `waiting` is shown while the approval runs. */
export function PlanFrame({ plan, stage, views, problem, blocked = [], reasons, drawn = false, approveLabel, waiting, children, onApprove, onEdit, onPlanAgain,
  onUsual, agents, inStage = false, editLabel = "Edit" }: {
  plan: Plan;
  stage: PlanFlow["stage"];
  views: StepView[];
  problem: string | null;
  /** the setup check's lines when the server stopped the plan at its check */
  blocked?: string[];
  /** a refused or capped plan's reason, a line each; by default the plan's own reason as it is written, when fit to show */
  reasons?: string[];
  /** the regions it holds and loads are drawn dashed on the model */
  drawn?: boolean;
  approveLabel: string;
  waiting?: ReactNode;
  children?: ReactNode;
  onApprove: () => void;
  /** the sentence back in the message box */
  onEdit: () => void;
  onPlanAgain: () => void;
  /** the message read as before; the card is set aside. A page with no other reading (a part's, ADR-0172) gives none */
  onUsual?: () => void;
  /** the agent each step is shown under, by the step's number, in place of its role (a stage's plan, ADR-0191) */
  agents?: Record<number, string>;
  /** the plan of a stage, shown inside the stage card: the stage's row is its heading, and the card draws no frame of its own */
  inStage?: boolean;
  /** what the button beside Approve says: a stage's plan is changed in the engineer's words, not put back in the message box */
  editLabel?: string;
}) {
  if (plan.state === "question") {
    // the steps read, when the server asked back on the setup they leave (a part's, ADR-0172 amendment 1): what was understood stays in
    // view above the question, the server's own check aside; nothing here is approved, and the answer plans the whole sentence again
    const read = plan.steps.filter((s) => s.tool !== "check").map((s) => s.line);
    return (
      <div className="plan-card" data-testid="plan-card" data-state="question">
        <h4>One question first</h4>
        {read.length ? (
          <>
            <p className="chat-note">Read from your message:</p>
            <ul className="plan-reasons" data-testid="plan-read">{read.map((line, i) => <li key={i}>{line}</li>)}</ul>
          </>
        ) : null}
        <p className="proposal-question" data-testid="plan-question">{customerText(plan.question) ?? "Which region do you mean?"}</p>
        <p className="chat-note">Answer here, and the plan is made again with your answer.</p>
        <PastJobsNote plan={plan} />
      </div>
    );
  }
  if (plan.state === "refused" || plan.state === "capped") {
    const said = reasons ?? [customerText(plan.reason)].filter((line): line is string => !!line);
    const fallback = plan.state === "capped" ? "Today's plans are used. Messages are read the usual way until midnight UTC." : "It could not be done with the steps on offer.";
    return (
      <div className="plan-card" data-testid="plan-card" data-state={plan.state}>
        <h4>{plan.state === "capped" ? "No more plans today" : "No plan for that"}</h4>
        {said.length > 1
          ? <ul className="plan-reasons" data-testid="plan-reason">{said.map((line) => <li key={line}>{line}</li>)}</ul>
          : <p data-testid="plan-reason">{said[0] ?? fallback}</p>}
        <UnreadList lines={unreadLines(plan.unread)} />
        <PastJobsNote plan={plan} />
        {stage === "edited" ? null : (
          <div className="chat-chips">
            {onUsual ? <button type="button" data-testid="plan-usual" onClick={onUsual}>Read it the usual way</button> : null}
            <button type="button" data-testid="plan-edit" onClick={onEdit}>Edit the message</button>
          </div>
        )}
      </div>
    );
  }

  const count = planCount(views);
  const heading = stage === "approved" ? (count.ended ? `Plan done · ${count.done} of ${count.of} steps` : `Plan running · ${count.done} of ${count.of} done`)
    : `Plan · ${plan.steps.length} ${plan.steps.length === 1 ? "step" : "steps"}`;
  const aside = stage === "proposed" ? "Nothing changes until you approve" : stage === "approving" ? "Approving…" : stage === "approved" ? "Approved by you"
    : stage === "stale" ? "Not applied" : "Put back in the message box";
  const of = planCase(plan);
  return (
    <div className="plan-card" data-testid="plan-card" data-state={stage} data-plan-state={plan.state} data-in-stage={inStage || undefined}>
      {inStage ? null : <div className="plan-head"><h4 data-testid="plan-heading">{heading}</h4><span className="plan-aside">{aside}</span></div>}
      {/* a sentence of several cases is planned one case at a time: which one this is, in the engineer's own words (ADR-0144 amendment 5) */}
      {of ? <p className="chat-note" data-testid="plan-case">Case {of.n} of {of.of}: {of.words}</p> : null}
      <ol className="plan-steps" data-testid="plan-steps">
        {views.map((v: StepView) => (
          <li key={v.n} data-step={v.n} data-tool={v.tool} data-role={v.role} data-state={v.state}>
            <span className={`plan-mark plan-mark-${v.state}`}><StateMark state={v.state} /></span>
            <span className={`plan-role plan-role-${ROLE_CLASS[v.role] ?? "setup"}`} data-testid="plan-step-under">{agents?.[v.n] ?? v.role}</span>
            <span className="plan-line">{v.line}{v.note && v.tool !== "answer" ? <span className="plan-note" data-testid="plan-step-note">{v.note}</span> : null}</span>
          </li>
        ))}
      </ol>
      {drawn ? <p className="chat-note" data-testid="plan-drawn">The regions it holds and loads are drawn dashed on the model.</p> : null}
      <PastJobsNote plan={plan} />
      {/* what the sentence asked that no step does, shown before the approval as a refused plan shows it (ADR-0144, step 4) */}
      <UnreadList lines={unreadLines(stage === "proposed" || stage === "approving" ? plan.unread : stage === "approved" ? leftUnanswered(plan.unread) : [])} />
      {stage === "proposed" || stage === "approving" ? <RunLists plan={plan} /> : null}
      {stage === "proposed" || stage === "approving" ? <p className="chat-note" data-testid="plan-check-message">{CHECK_YOUR_MESSAGE}</p> : null}
      {blocked.length ? <ul className="chat-understood" data-testid="plan-blocked">{blocked.map((line) => <li key={line}>{line}</li>)}</ul> : null}
      {problem ? <p className="chat-problem" data-testid="plan-problem">{problem}</p> : null}
      {stage === "approving" ? waiting : null}
      {children}
      {of?.next && stage === "approved" && count.ended ? <p className="chat-note" data-testid="plan-next-case">Case {of.n + 1} of {of.of} is planned next, below.</p> : null}
      {stage === "proposed" || stage === "approving" ? (
        <div className="chat-actions">
          <button type="button" className="chat-primary" data-testid="plan-approve" disabled={stage === "approving"} onClick={onApprove}>
            <Check size={14} /> {approveLabel}</button>
          <button type="button" className="chat-secondary" data-testid="plan-edit" disabled={stage === "approving"} onClick={onEdit}>{editLabel}</button>
        </div>
      ) : stage === "stale" ? (
        <div className="chat-actions"><button type="button" className="chat-primary" data-testid="plan-again" onClick={onPlanAgain}>Plan again</button></div>
      ) : null}
    </div>
  );
}
