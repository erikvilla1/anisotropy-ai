"use client";

import { useEffect, useMemo, useRef } from "react";
import { reportPartPlanStep } from "@/lib/studio-api";
import { kindReports, kindViews, readyToAnswer, refusalLines, waitingWords, type KindFlow } from "@/lib/plan-kinds";
import { partPlanAnswer, refusedWords } from "@/lib/part-page";
import { PlanAnswerBlock, PlanFrame, PlanWaiting } from "@/components/studio/plan-card";
import { usePart } from "./part-context";

/** A part's plan (ADR-0171, ADR-0172), on the card every page plans on: its steps under their roles, Approve and Edit. The approval makes
 * the changes and checks the setup they leave on the server; the page then starts the solve with the file it holds, follows it stage by
 * stage, reports it with its job as it starts and as it ends, and gives each answer step from the result, as a repair's are given. */
export function PartPlanCard({ flow, onFlow, onApprove, onEdit, onPlanAgain }: {
  flow: KindFlow;
  onFlow: (update: (flow: KindFlow) => KindFlow) => void;
  onApprove: () => void;
  onEdit: () => void;
  onPlanAgain: () => void;
}) {
  const { apiBaseUrl, solve, map, check } = usePart();
  const { plan, stage } = flow;
  const solves = plan.steps.some((s) => s.tool === "solve");

  // the solve this plan started, as the page reads it until it ends
  useEffect(() => {
    if (stage !== "approved" || !flow.solve || !solve || solve.job_id !== flow.solve.job_id || solve === flow.solve) return;
    onFlow((f) => ({ ...f, solve }));
  }, [stage, solve, flow.solve, onFlow]);

  const views = useMemo(() => kindViews(plan, { approved: stage === "approved", check: null, answers: flow.answers,
    solve: solves ? flow.solve ?? null : undefined, solveProblem: flow.solveProblem ?? null }), [plan, stage, flow.answers, flow.solve, flow.solveProblem, solves]);

  // each answer, once every step before it is done: read from the result the solve gave
  const asking = useRef(new Set<number>());
  const result = flow.solve?.state === "done" ? flow.solve.result : null;
  useEffect(() => {
    if (stage !== "approved" || !result || !map) return;
    for (const step of plan.steps) {
      if (step.tool !== "answer" || flow.answers[step.n] || asking.current.has(step.n) || !readyToAnswer(views, step.n)) continue;
      asking.current.add(step.n);
      const given = partPlanAnswer(step.question ?? plan.ask, result, map);
      onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: given } }));
    }
  }, [stage, plan, views, flow.answers, result, map, onFlow]);

  // the solve and each answer reported to the plan as they go; the solve names its job, and a solve never started is reported skipped
  const sent = useRef(new Set<string>());
  useEffect(() => {
    if (stage !== "approved" || !apiBaseUrl) return;
    const due = kindReports("part", views, flow.reported).filter((r) => !sent.current.has(`${r.n}:${r.state}`));
    if (!due.length) return;
    for (const r of due) {
      sent.current.add(`${r.n}:${r.state}`);
      const tool = plan.steps.find((s) => s.n === r.n)?.tool;
      const job = tool === "solve" ? flow.solve?.job_id ?? null : null;
      const state = tool === "solve" && !job ? "skipped" : r.state;
      void reportPartPlanStep(apiBaseUrl, plan.id, r.n, state, r.note, job).catch(() => undefined);
    }
    onFlow((f) => ({ ...f, reported: { ...f.reported, ...Object.fromEntries(due.map((r) => [r.n, r.state])) } }));
  }, [views, stage, flow.reported, flow.solve, apiBaseUrl, plan.id, plan.steps, onFlow]);

  const reasons = refusalLines(plan.reason);
  const blocked = stage === "approved" && plan.state === "stopped" && check ? check.problems.map((p) => p.says) : [];
  const refused = flow.solve?.state === "failed" || flow.solve?.state === "stopped" ? flow.solve : null;
  // a solve that did not end done says why once, as the answer under the steps, not again on its step
  const shown = views.map((v) => (v.tool === "solve" && v.state === "failed" ? { ...v, note: null } : v));
  return (
    <PlanFrame plan={plan} stage={stage} views={shown} problem={flow.problem} blocked={blocked} reasons={reasons.length ? reasons : undefined}
      approveLabel={solves ? "Approve and solve" : "Approve"} waiting={<PlanWaiting words={waitingWords(plan)} since={flow.since} />}
      onApprove={onApprove} onEdit={onEdit} onPlanAgain={onPlanAgain}>
      {/* a part the solve refused, its sentence as the chat's answer (ADR-0170) */}
      {refused || flow.solveProblem ? (
        <div className="plan-answer" data-testid="part-solve-refused" data-state="failed">
          <p className="plan-answer-heading"><strong>{refused ? refusedWords(refused) : flow.solveProblem}</strong></p>
        </div>
      ) : null}
      {flow.solve?.state === "done" ? <p className="chat-note" data-testid="plan-run-solve">The results panel shows the solved part, each wall coloured by its strength used.</p> : null}
      {plan.steps.filter((s) => s.tool === "answer").map((s) => {
        const said = flow.answers[s.n];
        return said && said.state !== "running" ? <PlanAnswerBlock key={s.n} n={s.n} answer={said} /> : null;
      })}
    </PlanFrame>
  );
}
