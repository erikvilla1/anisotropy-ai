"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowUpRight, Check } from "lucide-react";
import { reportPartPlanStep, type PartDesignJob } from "@/lib/studio-api";
import { kindReports, kindViews, PART_RUNS, readyToAnswer, refusalLines, waitingWords, type KindFlow } from "@/lib/plan-kinds";
import { partPlanAnswer, refusedWords } from "@/lib/part-page";
import { designAnswer, designPlanAnswer, designRefusedWords } from "@/lib/part-design";
import { partRepairAnswer, repairPlanAnswer, repairRefusedWords, replaceWords, writeRepairFile, type PartRepairJob } from "@/lib/part-repair";
import { sameRepair, type RepairDescription } from "@/lib/repair";
import { keepUnits } from "@/lib/number-format";
import { REPAIR_HREF } from "@/lib/workspaces";
import { browserStorage } from "@/components/studio/project-context";
import { storedRepair } from "./repair-context";
import { PlanAnswerBlock, PlanFrame, PlanWaiting } from "@/components/studio/plan-card";
import { planCount } from "@/lib/plan-steps";
import { usePart } from "./part-context";

/** A part's plan (ADR-0171, ADR-0172), on the card every page plans on: its steps under their roles, Approve and Edit. The approval makes
 * the changes and checks the setup they leave on the server; the page then starts the solve, the layup's design (amendment 2) or the
 * repair on a wall (amendment 3), with the file it holds, follows it stage by stage, reports it with its job as it starts and as it ends,
 * and gives each answer step from the result (a design's from its verifying solve, a repair's from the repair or the part solved for it).
 * A design done is answered here, with Apply and Keep; a repair done, with Open in the repair page. */
export function PartPlanCard({ flow, onFlow, onApprove, onEdit, onPlanAgain, stage: inStage }: {
  flow: KindFlow;
  onFlow: (update: (flow: KindFlow) => KindFlow) => void;
  onApprove: () => void;
  onEdit: () => void;
  onPlanAgain: () => void;
  /** the plan is a stage's (ADR-0191 amendment 11): its steps under their agents' names, one approval for the stage, and a word to the
   * stage card once every step has ended and been reported, so the request can go on */
  stage?: { agents: Record<number, string>; onEnded: () => void };
}) {
  const { apiBaseUrl, solve, design, repair, map, check } = usePart();
  const { plan, stage } = flow;
  const run = plan.steps.find((s) => PART_RUNS.has(s.tool))?.tool ?? null;

  // the solve or the design this plan started, as the page reads it until it ends
  useEffect(() => {
    if (stage !== "approved" || !flow.solve || !solve || solve.job_id !== flow.solve.job_id || solve === flow.solve) return;
    onFlow((f) => ({ ...f, solve }));
  }, [stage, solve, flow.solve, onFlow]);
  useEffect(() => {
    if (stage !== "approved" || !flow.design || !design || design.job_id !== flow.design.job_id || design === flow.design) return;
    onFlow((f) => ({ ...f, design }));
  }, [stage, design, flow.design, onFlow]);
  useEffect(() => {
    if (stage !== "approved" || !flow.repair || !repair || repair.job_id !== flow.repair.job_id || repair === flow.repair) return;
    onFlow((f) => ({ ...f, repair }));
  }, [stage, repair, flow.repair, onFlow]);

  const views = useMemo(() => kindViews(plan, { approved: stage === "approved", check: null, answers: flow.answers, map,
    solve: run === "solve" ? flow.solve ?? null : undefined, solveProblem: flow.solveProblem ?? null,
    design: run === "design" ? flow.design ?? null : undefined, designProblem: flow.designProblem ?? null,
    repair: run === "repair" ? flow.repair ?? null : undefined, repairProblem: flow.repairProblem ?? null }),
  [plan, stage, flow.answers, flow.solve, flow.solveProblem, flow.design, flow.designProblem, flow.repair, flow.repairProblem, run, map]);

  // each answer, once every step before it is done: read from the result the solve gave; after a design, a question of the design from
  // the design, any other from its verifying solve; after a repair,
  // a question of the repair from the repair, any other from the part as it was solved for it
  const asking = useRef(new Set<number>());
  const repaired = flow.repair?.state === "done" ? flow.repair.result : null;
  const newLayup = flow.solve?.state !== "done" && flow.design?.state === "done" ? flow.design.result : null;
  const result = flow.solve?.state === "done" ? flow.solve.result : flow.design?.state === "done" ? newLayup?.part_result ?? null
    : repaired?.part_result ?? null;
  useEffect(() => {
    if (stage !== "approved" || !result || !map) return;
    for (const step of plan.steps) {
      if (step.tool !== "answer" || flow.answers[step.n] || asking.current.has(step.n) || !readyToAnswer(views, step.n)) continue;
      asking.current.add(step.n);
      const question = step.question ?? plan.ask;
      const given = repaired ? repairPlanAnswer(question, repaired, map)
        : newLayup ? designPlanAnswer(question, newLayup, map, plan.steps) : partPlanAnswer(question, result, map, plan.steps);
      onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: given } }));
    }
  }, [stage, plan, views, flow.answers, result, repaired, newLayup, map, onFlow]);

  // the run and each answer reported to the plan as they go; the run names its job, and a run never started is reported skipped
  const sent = useRef(new Set<string>());
  useEffect(() => {
    if (stage !== "approved" || !apiBaseUrl) return;
    const due = kindReports("part", views, flow.reported).filter((r) => !sent.current.has(`${r.n}:${r.state}`));
    if (!due.length) return;
    for (const r of due) {
      sent.current.add(`${r.n}:${r.state}`);
      const tool = plan.steps.find((s) => s.n === r.n)?.tool;
      const job = tool === "solve" ? flow.solve?.job_id ?? null : tool === "design" ? flow.design?.job_id ?? null : tool === "repair" ? flow.repair?.job_id ?? null : null;
      const state = tool && PART_RUNS.has(tool) && !job ? "skipped" : r.state;
      void reportPartPlanStep(apiBaseUrl, plan.id, r.n, state, r.note, job).catch(() => undefined);
    }
    onFlow((f) => ({ ...f, reported: { ...f.reported, ...Object.fromEntries(due.map((r) => [r.n, r.state])) } }));
  }, [views, stage, flow.reported, flow.solve, flow.design, flow.repair, apiBaseUrl, plan.id, plan.steps, onFlow]);

  // a stage's plan, once every step has ended and the page has reported its own: the stage card asks for the request's next step
  const closed = useRef(false);
  const onEnded = inStage?.onEnded;
  useEffect(() => {
    if (!onEnded || closed.current || stage !== "approved" || !planCount(views).ended) return;
    if (kindReports("part", views, flow.reported).length) return;
    closed.current = true;
    onEnded();
  }, [onEnded, stage, views, flow.reported]);

  const reasons = refusalLines(plan.reason);
  const blocked = stage === "approved" && plan.state === "stopped" && check ? check.problems.map((p) => p.says) : [];
  const refused = flow.solve?.state === "failed" || flow.solve?.state === "stopped" ? flow.solve : null;
  const designRefused = flow.design?.state === "failed" || flow.design?.state === "stopped" ? flow.design : null;
  const designed = flow.design?.state === "done" && flow.design.result ? flow.design : null;
  const repairRefused = flow.repair?.state === "failed" || flow.repair?.state === "stopped" ? flow.repair : null;
  const repairDone = flow.repair?.state === "done" && flow.repair.result ? flow.repair : null;
  // a run that did not end done says why once, as the answer under the steps, not again on its step; nor does a design or a repair
  // done, whose answer follows the steps
  const shown = views.map((v) => ((v.tool === "solve" && v.state === "failed") || (v.tool === "design" && (v.state === "failed" || (v.state === "done" && designed)))
    || (v.tool === "repair" && (v.state === "failed" || (v.state === "done" && repairDone))) ? { ...v, note: null } : v));
  return (
    <PlanFrame plan={plan} stage={stage} views={shown} problem={flow.problem} blocked={blocked} reasons={reasons.length ? reasons : undefined}
      agents={inStage?.agents} inStage={!!inStage} editLabel={inStage ? "Change" : undefined}
      approveLabel={inStage ? "Approve" : run === "solve" ? "Approve and solve" : run === "design" ? "Approve and design" : run === "repair" ? "Approve and repair" : "Approve"}
      waiting={<PlanWaiting words={waitingWords(plan)} since={flow.since} />} onApprove={onApprove} onEdit={onEdit} onPlanAgain={onPlanAgain}>
      {/* a part the solve refused, its sentence as the chat's answer (ADR-0170) */}
      {refused || flow.solveProblem ? (
        <div className="plan-answer" data-testid="part-solve-refused" data-state="failed">
          <p className="plan-answer-heading"><strong>{refused ? refusedWords(refused) : flow.solveProblem}</strong></p>
        </div>
      ) : null}
      {/* a design refused at its start (422) or failed or stopped on the way, said as a refused solve is */}
      {designRefused || flow.designProblem ? (
        <div className="plan-answer" data-testid="part-design-refused" data-state="failed">
          <p className="plan-answer-heading"><strong>{designRefused ? designRefusedWords(designRefused) : flow.designProblem}</strong></p>
        </div>
      ) : null}
      {/* a repair refused at its start (422) or failed or stopped on the way, said as a refused solve is (ADR-0172 amendment 3) */}
      {repairRefused || flow.repairProblem ? (
        <div className="plan-answer" data-testid="part-repair-refused" data-state="failed">
          <p className="plan-answer-heading"><strong>{repairRefused ? repairRefusedWords(repairRefused) : flow.repairProblem}</strong></p>
        </div>
      ) : null}
      {repairDone ? <RepairAnswerBlock job={repairDone} /> : null}
      {flow.solve?.state === "done" ? <p className="chat-note" data-testid="plan-run-solve">The results panel shows the solved part, each wall coloured by its strength used.</p> : null}
      {designed ? <DesignAnswerBlock job={designed} choice={flow.choice ?? null} onChoice={(choice) => onFlow((f) => ({ ...f, choice }))} /> : null}
      {plan.steps.filter((s) => s.tool === "answer").map((s) => {
        const said = flow.answers[s.n];
        return said && said.state !== "running" ? <PlanAnswerBlock key={s.n} n={s.n} answer={said} /> : null;
      })}
    </PlanFrame>
  );
}

/** A design's answer in the chat (ADR-0172 amendment 2): the verdict first, why a region falls short, the walls' mass before and after,
 * one line per designed region and the basis, then the choice, Apply this layup or Keep the current layup. Apply makes the designed setup
 * the part's and colours the walls by its verifying solve; Keep changes nothing. Neither is offered once the part's setup is not the one
 * the design started on, or once a later run took the design's place on the page. */
function DesignAnswerBlock({ job, choice, onChoice }: { job: PartDesignJob; choice: "applied" | "kept" | null; onChoice: (choice: "applied" | "kept") => void }) {
  const { map, setup, design, designedOn, applyDesign, keepDesign } = usePart();
  const result = job.result!;
  const said = designAnswer(result, map);
  const current = design?.job_id === job.job_id && designedOn === JSON.stringify(setup);
  return (
    <div className="plan-answer part-design-answer" data-testid="part-design-answer" data-state={result.state}>
      <p className="plan-answer-heading" data-testid="part-design-heading"><strong>{said.heading}</strong></p>
      {said.why.map((line) => <p key={line} data-testid="part-design-why">{line}</p>)}
      {said.mass ? <p data-testid="part-design-mass">{said.mass}</p> : null}
      <ul className="plan-reasons part-design-regions" data-testid="part-design-regions">
        {said.regions.map((r) => <li key={r.id} data-region={r.id}>{r.line}</li>)}
      </ul>
      <p className="chat-note" data-testid="part-design-basis">{said.basis}</p>
      {choice === "applied" ? (
        <p className="chat-note part-design-choice" data-testid="part-design-choice" data-choice="applied"><Check size={13} aria-hidden="true" /> Applied: the model
          tree holds this layup, and the walls show the strength it uses.</p>
      ) : choice === "kept" ? (
        <p className="chat-note part-design-choice" data-testid="part-design-choice" data-choice="kept">The current layup is kept: nothing was changed.</p>
      ) : current ? (
        <>
          {said.applyNote ? <p className="chat-note" data-testid="part-design-apply-note">{said.applyNote}</p> : null}
          <div className="chat-actions">
            <button type="button" className="chat-primary" data-testid="part-design-apply" onClick={() => { applyDesign(job); onChoice("applied"); }}>
              <Check size={14} /> Apply this layup</button>
            <button type="button" className="chat-secondary" data-testid="part-design-keep" onClick={() => { keepDesign(job); onChoice("kept"); }}>
              Keep the current layup</button>
          </div>
        </>
      ) : <p className="chat-note" data-testid="part-design-choice" data-choice="gone">The part changed since this design, so its layup is no longer offered.</p>}
      <p className="chat-note" data-testid="plan-run-design">The results panel lists each region&apos;s layup and every round.</p>
    </div>
  );
}

/** A repair's answer in the chat (ADR-0172 amendment 3), short and plain first: whether the adhesive stays elastic at the wall's load at
 * the repair, the two loads, the repair in one line, the load's sense and direction, then the basis and what the elastic limit load is
 * not. Open in the repair page hands the repair file, with the wall's load as its stated load, to the repair page (ADR-0135), which keeps
 * one repair in this browser: when it keeps another, it first says this one will replace it there, with a way to keep that one. */
function RepairAnswerBlock({ job }: { job: PartRepairJob }) {
  const { map } = usePart();
  const router = useRouter();
  const result = job.result!;
  const said = partRepairAnswer(result, map);
  const [other, setOther] = useState<RepairDescription | null>(null); // the repair the repair page keeps, while asked whether to replace it
  const [keptThere, setKeptThere] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => { router.prefetch(REPAIR_HREF); }, [router]);
  const go = () => {
    if (!writeRepairFile(browserStorage(), result.repair_file)) { setProblem("This browser keeps no repair for the repair page, so it cannot be opened there."); return; }
    router.push(REPAIR_HREF);
  };
  const open = () => {
    setKeptThere(false); setProblem(null);
    const there = storedRepair();
    if (there && !sameRepair(there, result.repair_file)) { setOther(there); return; }
    go();
  };
  return (
    <div className="plan-answer part-repair-answer" data-testid="part-repair-answer" data-elastic={said.elastic === null ? "none" : String(said.elastic)}>
      <p className="plan-answer-heading" data-testid="part-repair-heading"><strong>{keepUnits(said.heading)}</strong></p>
      <p data-testid="part-repair-loads">{keepUnits(said.loads)}</p>
      <p data-testid="part-repair-line">{keepUnits(said.repair)}</p>
      <p data-testid="part-repair-direction">{keepUnits(said.direction)}</p>
      <p className="chat-note" data-testid="part-repair-basis">{said.basis} {said.notTheStrength}</p>
      {other ? (
        <div className="part-repair-replace" data-testid="part-repair-replace" role="alert">
          <p>{replaceWords(other)}</p>
          <div className="chat-actions">
            <button type="button" className="chat-primary" data-testid="part-repair-replace-open" onClick={go}>Replace it and open</button>
            <button type="button" className="chat-secondary" data-testid="part-repair-replace-keep" onClick={() => { setOther(null); setKeptThere(true); }}>
              Keep that repair</button>
          </div>
        </div>
      ) : (
        <div className="chat-actions">
          <button type="button" className="chat-primary" data-testid="part-repair-open" onClick={open}><ArrowUpRight size={14} aria-hidden="true" /> Open in the repair page</button>
        </div>
      )}
      {keptThere ? <p className="chat-note" data-testid="part-repair-kept">The repair page keeps its own repair: nothing was changed there.</p> : null}
      {problem ? <p className="chat-problem" role="alert" data-testid="part-repair-problem">{problem}</p> : null}
      <p className="chat-note" data-testid="plan-run-repair">The results panel lists the site, its load and the lap by hand; the ring on the part marks the repair.</p>
    </div>
  );
}
