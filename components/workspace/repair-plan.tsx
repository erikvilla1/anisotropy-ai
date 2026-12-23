"use client";

import { useEffect, useMemo, useRef } from "react";
import { repairReferences, reportRepairPlanStep } from "@/lib/studio-api";
import { kindReports, kindViews, readyToAnswer, refusalLines, repairPlanAnswer, repairRuns, waitingWords, withSection, type KindFlow,
  type RepairRuns } from "@/lib/plan-kinds";
import { bondWords, CARRIES_IS_NOT_THE_STRENGTH, LET_GO_IS_NOT_THE_STRENGTH, NOT_THE_STRENGTH, pliesWords, sliceWords, type RepairPliesJob } from "@/lib/repair";
import { PlanAnswerBlock, PlanFrame, PlanWaiting } from "@/components/studio/plan-card";
import { planCount } from "@/lib/plan-steps";
import { heldOf, useRepair } from "./repair-context";
import { Sweep } from "./repair-sweep";

const SERVER_RUNS = new Set(["sweep", "solve", "bond"]);
const RUNS = new Set([...SERVER_RUNS, "plies"]); // what makes the button "Approve and run"

/** A repair's plan (ADR-0144, step 5), on the coupon's card: its steps under their roles, Approve and Edit. The approval carries the
 * changes, the sweep, its pick, the solve and the bond inside the request, so the card says what runs and counts the seconds; then the
 * repair it leaves becomes the page's, the sweep is shown with its pick, the solved slice with what it says of the pick, and the bond.
 * A plies' run (amendment 8) takes minutes, so the page starts it as its own job once every step before it is done on the repair the
 * plan left, follows it as the page follows its own, and reports it as it starts and ends. The page answers each answer step as the
 * repair's chat would, and reports it. */
export function RepairPlanCard({ flow, onFlow, onApprove, onEdit, onPlanAgain, onUsual, onRun, stage: inStage }: {
  flow: KindFlow;
  onFlow: (update: (flow: KindFlow) => KindFlow) => void;
  onApprove: () => void;
  onEdit: () => void;
  onPlanAgain: () => void;
  onUsual: () => void;
  /** every step ended, each change and run done: a sentence of several cases plans its next case then (ADR-0144 amendment 7) */
  onRun?: () => void;
  /** the plan is a stage's (ADR-0191 amendment 10): its steps under their agents' names, one approval for the stage, and a word to the
   * stage card once every step has ended and been reported, so the request can go on */
  stage?: { agents: Record<number, string>; onEnded: () => void };
}) {
  const ctx = useRepair();
  const { apiBaseUrl } = ctx;
  const { plan, stage } = flow;
  const runs = useMemo(() => repairRuns(plan, flow.runs), [plan, flow.runs]);
  const hasPlies = plan.steps.some((s) => s.tool === "plies");
  const views = useMemo(() => kindViews(plan, { approved: stage === "approved", check: null, answers: flow.answers,
    ...(hasPlies ? { plies: flow.plies ?? null, pliesProblem: flow.pliesProblem ?? null } : {}) }),
  [plan, stage, flow.answers, hasPlies, flow.plies, flow.pliesProblem]);

  // each answer, once every step before it is done and the page has worked by hand the repair the plan left
  const asking = useRef(new Set<number>());
  const leftNow = flow.left !== null && JSON.stringify(ctx.repair) === flow.left;
  const ready = leftNow && !!ctx.answer && !ctx.stale && !ctx.working;

  // the plies' run, once every step before it is done and the repair the plan left is the page's: started once, then followed as the
  // page follows its own run (the job the page keeps is this plan's while its id is the one started here)
  const pliesStep = plan.steps.find((s) => s.tool === "plies");
  const starting = useRef(false);
  const { carryPlies, plies: pagePlies } = ctx;
  useEffect(() => {
    if (stage !== "approved" || !pliesStep || flow.plies || flow.pliesProblem || starting.current) return;
    if (!readyToAnswer(views, pliesStep.n) || views.find((v) => v.n === pliesStep.n)?.state !== "planned") return;
    if (flow.left !== null && !leftNow) {
      starting.current = true;
      onFlow((f) => ({ ...f, pliesProblem: "The repair changed before the run started, so it was not started" }));
      return;
    }
    if (!ready) return;
    starting.current = true;
    void carryPlies(0).then((got) => onFlow((f) => got && "job" in got ? { ...f, plies: got.job }
      : { ...f, pliesProblem: got?.problem ?? "The run could not be started. Try again." }));
  }, [stage, pliesStep, flow.plies, flow.pliesProblem, flow.left, leftNow, ready, views, carryPlies, onFlow]);
  useEffect(() => {
    if (!flow.plies || !pagePlies || pagePlies.job_id !== flow.plies.job_id || pagePlies === flow.plies) return;
    onFlow((f) => (f.plies && f.plies.job_id === pagePlies.job_id ? { ...f, plies: pagePlies } : f));
  }, [flow.plies, pagePlies, onFlow]);
  useEffect(() => {
    if (stage !== "approved") return;
    for (const step of plan.steps) {
      if (step.tool !== "answer" || flow.answers[step.n] || asking.current.has(step.n) || !readyToAnswer(views, step.n)) continue;
      if (flow.left !== null && !leftNow) {
        asking.current.add(step.n);
        onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: { state: "failed", heading: "The repair changed before this was answered", more: [], note: null } } }));
        continue;
      }
      if (!ready) continue;
      asking.current.add(step.n);
      const question = step.question ?? plan.ask;
      const found = repairPlanAnswer(question, heldOf(ctx));
      const { kind, ...answer } = found;
      if (kind !== "reference" || !apiBaseUrl) { onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: answer } })); continue; }
      onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: { state: "running", heading: null, more: [], note: null } } }));
      repairReferences(apiBaseUrl, question).catch(() => [])
        .then((sections) => onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: withSection(answer, kind, sections) } })));
    }
  }, [stage, plan, views, flow.answers, flow.left, leftNow, ready, ctx, apiBaseUrl, onFlow]);

  // each answer is reported to the plan as it starts and ends; a report that does not go through is not tried again
  const sent = useRef(new Set<string>());
  useEffect(() => {
    if (stage !== "approved" || !apiBaseUrl) return;
    const due = kindReports("repair", views, flow.reported).filter((r) => !sent.current.has(`${r.n}:${r.state}`));
    if (!due.length) return;
    for (const r of due) {
      sent.current.add(`${r.n}:${r.state}`);
      void reportRepairPlanStep(apiBaseUrl, plan.id, r.n, r.state, r.note).catch(() => undefined);
    }
    onFlow((f) => ({ ...f, reported: { ...f.reported, ...Object.fromEntries(due.map((r) => [r.n, r.state])) } }));
  }, [views, stage, flow.reported, apiBaseUrl, plan.id, onFlow]);

  // a plan of one case of several: once every step has ended, every change and run done, the next case is planned, once; a case whose
  // change or run failed stops the chain there (ADR-0144 amendment 7, as a coupon's, amendment 5)
  const ranAll = stage === "approved" && planCount(views).ended && views.every((v) => v.tool === "answer" || v.state === "done");
  const told = useRef(ranAll); // one that had run when its conversation was opened again asked for its next case then
  useEffect(() => {
    if (!ranAll || told.current || !onRun) return;
    told.current = true;
    onRun();
  }, [ranAll, onRun]);

  // a stage's plan, once every step has ended and the page has reported its own: the stage card asks for the request's next step
  const closed = useRef(false);
  const onEnded = inStage?.onEnded;
  useEffect(() => {
    if (!onEnded || closed.current || stage !== "approved" || !planCount(views).ended) return;
    if (kindReports("repair", views, flow.reported).length) return;
    closed.current = true;
    onEnded();
  }, [onEnded, stage, views, flow.reported]);

  const reasons = refusalLines(plan.reason);
  return (
    <PlanFrame plan={plan} stage={stage} views={views} problem={flow.problem} reasons={reasons.length ? reasons : undefined}
      approveLabel={inStage ? "Approve" : plan.steps.some((s) => RUNS.has(s.tool)) ? "Approve and run" : "Approve"}
      agents={inStage?.agents} inStage={!!inStage} editLabel={inStage ? "Change" : undefined}
      waiting={<PlanWaiting words={waitingWords(plan)} since={flow.since} />}
      onApprove={onApprove} onEdit={onEdit} onPlanAgain={onPlanAgain} onUsual={() => { onFlow((f) => ({ ...f, stage: "edited" })); onUsual(); }}>
      {stage === "approved" ? <RepairPlanRuns runs={runs} plies={flow.plies ?? null} /> : null}
      {plan.steps.filter((s) => s.tool === "answer").map((s) => {
        const answer = flow.answers[s.n];
        return answer && answer.state !== "running" ? <PlanAnswerBlock key={s.n} n={s.n} answer={answer} /> : null;
      })}
    </PlanFrame>
  );
}

/** What a repair plan's runs gave, each as the page shows its own: the sweep with its pick, the solved slice (after the pick, what it
 * says of the pick at the load the sweep named, which may be no), the bond followed until it lets go, and the repair carried until it
 * cannot hold the load once that run is done. */
function RepairPlanRuns({ runs, plies }: { runs: RepairRuns; plies: RepairPliesJob | null }) {
  const { sweep, solve, check, bond } = runs;
  const slice = solve ? sliceWords(solve.report) : null;
  const followed = bond ? bondWords(bond.report) : null;
  const carried = plies?.state === "done" && plies.report ? pliesWords(plies.report) : null;
  return (
    <>
      {sweep ? <div className="plan-run" data-testid="plan-run-sweep"><Sweep sweep={sweep} /></div> : null}
      {solve && slice ? (
        <div className="plan-run" data-testid="plan-run-solve">
          <h4>{slice.first ? slice.first.replace(/\.$/, "") : "The slice is solved"}</h4>
          {check ? (
            <p className={check.holds === false ? "plan-run-check plan-run-check-no" : "plan-run-check"} data-testid="plan-run-check"
              data-holds={check.close ? "close" : check.holds === null ? "unchecked" : String(check.holds)}>{check.words.join(" ")}</p>
          ) : <p data-testid="plan-run-solve-headline">{solve.headline}.</p>}
          <details className="chat-details"><summary>Details</summary>
            {check ? <p data-testid="plan-run-solve-headline">{solve.headline}.</p> : null}
            <p>{slice.shear}</p>
            <p>{slice.peel}</p>
            <p>{slice.ply}</p>
          </details>
          <p className="chat-note">{NOT_THE_STRENGTH}</p>
        </div>
      ) : null}
      {bond && followed ? (
        <div className="plan-run" data-testid="plan-run-bond">
          <h4>{followed.headline}</h4>
          <p>{followed.softens}</p>
          {followed.extent ? <p>{followed.extent}</p> : <p>{followed.short}</p>}
          {bond.report.let_go ? <p className="chat-note">{LET_GO_IS_NOT_THE_STRENGTH}</p> : null}
        </div>
      ) : null}
      {carried ? (
        <div className="plan-run" data-testid="plan-run-plies">
          <h4>{carried.headline}</h4>
          <p>{carried.bracket}</p>
          <p>{carried.softens}</p>
          <details className="chat-details"><summary>Details</summary>
            {carried.failed.map((line) => <p key={line}>{line}</p>)}
            {carried.gives ? <p>{carried.gives}</p> : null}
            <p>{carried.mesh}</p>
          </details>
          <p className="chat-note">{CARRIES_IS_NOT_THE_STRENGTH}</p>
        </div>
      ) : null}
    </>
  );
}
