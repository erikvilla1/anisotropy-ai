"use client";

import { Check, X } from "lucide-react";
import { type CalculixBeside, type JobStatus, type ShellThickness } from "@/lib/studio-api";
import { checkShownOf, runDetail, runHeadline, runProblem, runSteps, runTook, secondsText, stepSeconds, thickShellLine, verificationOf } from "@/lib/studio-copy";
import { QALine } from "./qa-line";

/** The run in five steps (ADR-0091): Queued, Meshing, Solving, Post-processing, Report ready, mapped from the pipeline's stages in
 * `lib/studio-copy.ts`; under each finished step the seconds it took, and once the run is done how long it took in all (ADR-0064
 * amendment 1); one line on what is happening, the verification line once the reference solver has run, and a stopped run in plain
 * words. The pipeline's stage names and console stay in the job's record. */
export function JobProgress({ job, brief = false, apiBase, beside = null, thickness = null, firstMesh = null }: {
  job: JobStatus;
  /** the done run's shell thickness (`fields.summary.shell_thickness`): a thick laminate is said so first, and the second solver's
   *  differences after it as expected, by design, not as a warning (ADR-0053 amendments 5 and 6) */
  thickness?: ShellThickness | null;
  /** the done run's second-solver summary (`fields.summary.calculix`), once its fields are read: the product's line then names the values
   *  that differ (ADR-0137 amendment 1); the development view keeps the job's own line */
  beside?: CalculixBeside | null;
  /** the product's view: the second solver's check without its counts */ brief?: boolean;
  /** the study's first mesh, the second solver's, where the run refined the hole's rows past it (`firstMeshOf`, ADR-0030 amendment 13) */
  firstMesh?: number | null;
  /** the API to read a done run's quality checks from (ADR-0137); without it, no quality line */ apiBase?: string;
}) {
  const steps = runSteps(job);
  const seconds = stepSeconds(job);
  const problem = runProblem(job);
  const detail = runDetail(job);
  const took = runTook(job);
  const check = job.state === "running" || job.state === "done" ? verificationOf(job.result ?? (job.state === "done" ? job.message : null), brief && job.state === "done" ? beside : null, brief, firstMesh) : null;
  // once the result is in (its fields read, so while the report is still being written too)
  const thick = job.state === "running" || job.state === "done" ? thickShellLine(thickness) : null;
  const shown = check ? checkShownOf(check, thick) : null; // on a thick shell, the second solver's differences as expected (ADR-0053 amendment 6)
  return (
    <div className="studio-panel studio-run" data-testid="job-progress" data-state={job.state}>
      <h3>Analysis <span className={`studio-badge studio-badge-${job.state}`} data-testid="job-state">{runHeadline(job)}</span></h3>
      <ol className="studio-stepper" aria-label="Progress">
        {steps.map((s) => (
          <li key={s.id} data-step={s.id} data-state={s.state} aria-current={s.state === "current" ? "step" : undefined}>
            <span className="studio-step-mark" aria-hidden="true">{s.state === "done" ? <Check size={11} /> : s.state === "stopped" ? <X size={11} /> : null}</span>
            <span className="studio-step-label">{s.label}</span>
            {s.state === "done" && seconds[s.id] !== undefined ? (
              <span className="studio-step-time" data-testid={`step-time-${s.id}`}>{secondsText(seconds[s.id]!)}</span>
            ) : null}
          </li>
        ))}
      </ol>
      {detail ? <p className="studio-muted">{detail}</p> : null}
      {took ? <p className="studio-muted" data-testid="job-took">{took}</p> : null}
      {thick ? <p className="studio-warn" data-testid="job-thick">{thick}</p> : null}
      {shown ? <p className={shown.tone === "ok" ? "studio-ok" : shown.tone === "note" ? "studio-muted" : "studio-warn"} data-testid="job-message">{shown.line}</p> : null}
      {shown?.differences ? <details className="studio-muted" data-testid="job-differences"><summary>Where the two differ</summary>{shown.differences}</details> : null}
      {apiBase && job.state === "done" ? <QALine apiBase={apiBase} jobId={job.job_id} brief={brief} expected={Boolean(job.outputs?.qa)} /> : null}
      {problem ? <p className="studio-problem" role="alert" data-testid="job-problem">{problem}</p> : null}
    </div>
  );
}
