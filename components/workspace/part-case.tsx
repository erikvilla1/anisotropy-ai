"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { closeCase, getCase, StudioError, withdrawCase, type CaseRecord } from "@/lib/studio-api";
import { caseBadge, caseLine, casePulledBack, WHY_MOST } from "@/lib/part-case";
import { usePart } from "./part-context";

/** A kept model's sign-off as the server last said it (ADR-0222), by project, shared by the tree's badge and the control under the
 * answer: one read when a project opens, again after the model changes once it is closed or may be closed here. */
const read = new Map<string, CaseRecord>();
const watchers = new Set<() => void>();
const put = (id: string, record: CaseRecord) => { read.set(id, record); watchers.forEach((w) => w()); };
const watch = (w: () => void) => { watchers.add(w); return () => { watchers.delete(w); }; };

const NOT_NOW = "The job's sign-off could not be reached. Try again.";
/** how long after a change the sign-off is read again: the model is saved first */
const AFTER_SAVE_MS = 1500;

export type CaseWork = {
  record: CaseRecord | null;
  /** the answer on the page is a finished solve of the setup as it stands */ solved: boolean;
  busy: boolean;
  problem: string | null;
  close(): Promise<void>;
  withdraw(why: string): Promise<boolean>;
};

const useRecord = (id: string | null): CaseRecord | null => useSyncExternalStore(watch, () => (id ? read.get(id) ?? null : null), () => null);

/** The sign-off read from the server, by the one place that is always on the page (the badge): once when a project opens, and again
 * after the model changes when the job is closed or may be closed here. A read that fails shows nothing: the page works without it. */
function useCaseRead(): CaseRecord | null {
  const { apiBaseUrl, kept_as: id, solve, setup } = usePart();
  const record = useRecord(id);
  const stated = JSON.stringify(setup);
  const follows = record !== null && (record.may_close || record.status !== "open");
  useEffect(() => {
    if (!id || !apiBaseUrl || read.has(id)) return;
    const stop = new AbortController();
    getCase(apiBaseUrl, id, stop.signal).then((found) => put(id, found)).catch(() => undefined);
    return () => stop.abort();
  }, [apiBaseUrl, id]);
  const first = useRef(true);
  useEffect(() => { // whether the model still is the job that was closed, and whether it can be closed now, is the server's to say
    if (!id || !apiBaseUrl || !follows) return;
    if (first.current) { first.current = false; return; } // as it was just read
    const stop = new AbortController();
    const timer = setTimeout(() => { getCase(apiBaseUrl, id, stop.signal).then((found) => put(id, found)).catch(() => undefined); }, AFTER_SAVE_MS);
    return () => { clearTimeout(timer); stop.abort(); };
  }, [apiBaseUrl, id, follows, stated, solve?.state, solve?.job_id]);
  useEffect(() => { first.current = true; }, [id]);
  return record;
}

/** The sign-off's actions, for the control under the answer. */
export function useCase(): CaseWork {
  const { apiBaseUrl, kept_as: id, solve, setup, solvedSetup } = usePart();
  const record = useRecord(id);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const solved = solve?.state === "done" && solvedSetup === JSON.stringify(setup);
  useEffect(() => { setProblem(null); }, [id]);
  const act = useCallback(async (does: () => Promise<CaseRecord>): Promise<boolean> => {
    if (!id) return false;
    setBusy(true); setProblem(null);
    try { put(id, await does()); return true; }
    catch (error) { setProblem(error instanceof StudioError ? error.message : NOT_NOW); return false; }
    finally { setBusy(false); }
  }, [id]);
  const close = useCallback(async () => { if (id) await act(() => closeCase(apiBaseUrl, id)); }, [act, apiBaseUrl, id]);
  const withdraw = useCallback((why: string) => (id ? act(() => withdrawCase(apiBaseUrl, id, why)) : Promise.resolve(false)), [act, apiBaseUrl, id]);
  return { record, solved, busy, problem, close, withdraw };
}

/** The job's state beside the model, in a word or two: nothing while it is open. */
export function CaseBadge() {
  const record = useCaseRead();
  const badge = record ? caseBadge(record) : null;
  if (!badge) return null;
  return <p className="part-case-badge" data-testid="part-case-badge" data-state={badge.state} title={badge.title}><span className="part-case-dot" aria-hidden="true" />{badge.words}</p>;
}

/** The sign-off under the answer, for a sign-in that may close jobs and nobody else: close the solved job as verified, or take a closed
 * one back for a stated reason. What stops a closing is the server's sentence. */
export function CaseControl() {
  const work = useCase();
  const { record } = work;
  const [asking, setAsking] = useState(false);
  const [why, setWhy] = useState("");
  useEffect(() => { setAsking(false); setWhy(""); }, [record?.status]);
  if (!record || !record.may_close) return null;
  const line = caseLine(record);
  const pulled = casePulledBack(record);
  const closes = work.solved && (record.status !== "closed" || record.changed_since === true);
  if (!line && !closes) return null;
  const reason = why.trim();
  return (
    <div className="part-plate-offer part-case" data-testid="part-case" data-status={record.status}>
      {line ? <p className="cv-answer-note" data-testid="part-case-line">{line}</p> : null}
      {pulled ? <p className="cv-answer-note studio-alert" role="status" data-testid="part-case-pulled">{pulled}</p> : null}
      {record.status === "closed" && record.changed_since ? (
        <p className="cv-answer-note studio-alert" role="status" data-testid="part-case-changed">The model has changed since. The job remembered is the one that was closed{work.solved ? "." : ": solve again to close this one."}</p>
      ) : null}
      {closes || (record.status === "closed" && !asking) ? <p className="cv-answer-note">
        {closes ? (
          <>
            {record.status === "open" ? "Checked this answer? Closed as verified, the job is remembered as a past job. " : null}
            <button type="button" className="studio-text-button" disabled={work.busy} onClick={() => void work.close()} data-testid="part-case-close">
              {work.busy && !asking ? "Closing…" : record.status === "open" ? "Close as verified" : "Close as verified again"}</button>{" "}
          </>
        ) : null}
        {record.status === "closed" && !asking ? (
          <button type="button" className="studio-text-button" disabled={work.busy} onClick={() => setAsking(true)} data-testid="part-case-withdraw">Withdraw</button>
        ) : null}
      </p> : null}
      {record.status === "closed" && asking ? (
        <form className="part-case-ask" data-testid="part-case-ask" onSubmit={(e) => { e.preventDefault(); if (reason) void work.withdraw(reason); }}>
          <label className="cv-answer-note" htmlFor="part-case-why">Why is it withdrawn? The reason stays on the job's record, and the job is no longer remembered.</label>
          <input id="part-case-why" className="part-case-why" value={why} maxLength={WHY_MOST} onChange={(e) => setWhy(e.target.value)} data-testid="part-case-why" />
          <span className="studio-buttons">
            <button type="submit" className="studio-text-button" disabled={work.busy || !reason} data-testid="part-case-withdraw-yes">{work.busy ? "Withdrawing…" : "Withdraw the job"}</button>
            <button type="button" className="studio-text-button" disabled={work.busy} onClick={() => setAsking(false)} data-testid="part-case-withdraw-no">Keep it closed</button>
          </span>
        </form>
      ) : null}
      {work.problem ? <p className="cv-answer-note studio-alert" role="alert" data-testid="part-case-problem">{work.problem}</p> : null}
    </div>
  );
}
