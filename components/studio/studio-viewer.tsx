"use client";

import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { fetchExplanation, fetchFields, getJob, isActive, POLL_MS, StudioError, type Explanation, type Fields, type JobStatus } from "@/lib/studio-api";
import { firstMeshOf } from "@/lib/studio-copy";
import { JobProgress } from "./job-progress";
import { ResultsView } from "./results-view";
import { useOffered } from "./project-context";

/** The viewer window: one job by its id in the address. */
export function StudioViewer({ apiBaseUrl }: { apiBaseUrl: string }) {
  const params = useSearchParams();
  const jobId = params.get("job") ?? "";
  if (!jobId) return <p className="studio-alert">No results to show. Open this page from a run&apos;s &ldquo;Open results in a new window&rdquo; link.</p>;
  return <JobResults apiBaseUrl={apiBaseUrl} jobId={jobId} />;
}

/** One run's results by its id, polled until it ends; the fields as soon as our engine has run. The viewer window shows it, and the
 * part's page for a panel solved by the plate engine (ADR-0206 amendment 13), there without the run's files. */
export function JobResults({ apiBaseUrl, jobId, showFiles = true }: { apiBaseUrl: string; jobId: string; showFiles?: boolean }) {
  const offered = useOffered(apiBaseUrl); // the product's view says the second solver's check without its counts
  const [job, setJob] = useState<JobStatus | null>(null);
  const [fields, setFields] = useState<Fields | null>(null);
  const [explanation, setExplanation] = useState<Explanation | null>(null);
  const [message, setMessage] = useState("");
  const loaded = useRef<string | null>(null);
  useEffect(() => {
    if (!apiBaseUrl || !jobId) return;
    let cancelled = false;
    let timer = 0;
    const poll = async () => {
      try {
        const status = await getJob(apiBaseUrl, jobId);
        if (cancelled) return;
        setJob(status);
        if (isActive(status.state)) timer = window.setTimeout(poll, POLL_MS);
      } catch (error) {
        if (!cancelled) setMessage(error instanceof StudioError ? error.message : "The results could not be loaded. Try again.");
      }
    };
    poll();
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [apiBaseUrl, jobId]);
  useEffect(() => {
    if (!job || !apiBaseUrl || !("fields" in job.outputs)) return;
    const stamp = `${job.job_id}:${job.state}`;
    if (loaded.current === stamp) return;
    loaded.current = stamp;
    (async () => {
      try {
        setFields(await fetchFields(apiBaseUrl, job.job_id));
        setExplanation("explanation" in job.outputs ? await fetchExplanation(apiBaseUrl, job.job_id) : null);
      } catch (error) {
        setMessage(error instanceof StudioError ? error.message : "The results could not be loaded. Try again.");
      }
    })();
  }, [job, apiBaseUrl]);
  return (
    <div className="studio-viewer" data-testid="job-results" data-job={jobId}>
      {message ? <p className="studio-alert" role="alert">{message}</p> : null}
      {job ? <JobProgress job={job} brief={!offered.all} beside={fields?.summary.calculix ?? null} thickness={fields?.summary.shell_thickness ?? null}
        firstMesh={firstMeshOf(fields?.summary)} /> : null}
      {/* a problem replaces the loading line, so a gone job does not say it is still loading (audit fea-screens-2) */}
      {fields ? <ResultsView fields={fields} explanation={explanation} job={job} apiBase={apiBaseUrl} preview={null} showFiles={showFiles} />
        : message ? null : <p className="studio-status" role="status">Loading results…</p>}
    </div>
  );
}
