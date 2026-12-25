"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  checkSetup, fetchExplanation, fetchFields, getJob, isActive, liveSolve, POLL_MS, startSolve, StudioError, wakeSolver,
  type CheckAnswer, type Explanation, type Fields, type JobStatus, type LiveAnswer,
} from "@/lib/studio-api";
import type { StudioValues } from "@/lib/studio-form";
import { liveKey } from "@/lib/studio-live";
import type { StatedUnset } from "@/lib/stated-unset";

/** A coupon's run: the setup check, the job, its polling and its files, in one place for the chat and the form (ADR-0062). Every number
 * shown comes from the fea package through the API (ADR-0051); this hook only asks and keeps the answers. `check` and `solve` throw a
 * `StudioError` for the caller to word; a polling or reading failure lands in `problem` and is tried again a moment later, up to RETRIES
 * times per job, since the hosted API answers through a Worker and a container that can miss one request (seen live on 2026-11-07). */
export const RETRIES = 10;
/** How long a wake-up is taken to last (ADR-0056 amendment 11): a solver that was woken stays up for fifteen minutes, so one is not
 * asked for again within ten. */
export const WAKE_EVERY_MS = 10 * 60_000;
export type CouponRun = {
  checking: boolean;
  checked: CheckAnswer | null;
  job: JobStatus | null;
  fields: Fields | null;
  explanation: Explanation | null;
  /** The job whose fields were read first; changes once per job, so a message can follow it. */
  loadedJob: string | null;
  problem: string;
  /** The live solve (ADR-0086): our kernel's last answer to the rows as they stood, the rows it answered, and whether one is on its way. */
  live: LiveAnswer | null;
  liveFor: string | null;
  living: boolean;
  /** The rows the last full run was started with, while no live answer has come since: once it is done they need no preview. */
  ranFor: string | null;
  /** When the live answer and the full run's fields arrived: the page shows the newer. */
  liveAt: number;
  fieldsAt: number;
  /** Ask our kernel for these rows; `key` names them (`liveKey`). A newer call aborts an older one. */
  solveLive(values: StudioValues, key: string): Promise<void>;
  /** The rows changed into a setup the kernel cannot answer yet: the last live answer no longer stands. */
  dropLive(): void;
  /** The rows moved on: the live answer on its way is not wanted; the last one shown stays until a newer comes. */
  cancelLive(): void;
  check(values: StudioValues): Promise<CheckAnswer>;
  solve(values: StudioValues, runBy: string, replace: boolean): Promise<JobStatus>;
  /** A run the server started (an approved plan, ADR-0144): followed and read as one this page started. */
  follow(job: JobStatus): void;
  /** A changed setup: the check no longer stands. */
  clearChecked(): void;
  /** The results of the last run are left behind; a run still going keeps its progress. */
  clearResults(): void;
  /** Everything gone: a new coupon. */
  reset(): void;
  setProblem(text: string): void;
  /** What a message stated that its card did not apply (ADR-0088 amendment 12): while a row of it is unchanged the page does not say the
   * setup is ready to run. */
  unset: StatedUnset[];
  setUnset(next: StatedUnset[]): void;
};

/** What the stage shows, and the assistant answers from (ADR-0099): the newer of our live answer and the full run's fields (ADR-0086),
 * an edit after a run being answered live and a run after it replacing that. */
export function shownResults(run: Pick<CouponRun, "fields" | "live" | "liveAt" | "fieldsAt">): { fields: Fields | null; live: boolean } {
  const live = Boolean(run.live?.fields) && (!run.fields || run.liveAt > run.fieldsAt);
  return { fields: live ? run.live?.fields ?? null : run.fields, live };
}

export function useCouponRun(apiBaseUrl: string, projectId: string | null = null): CouponRun {
  const [checking, setChecking] = useState(false);
  const [checked, setChecked] = useState<CheckAnswer | null>(null);
  const [unset, setUnset] = useState<StatedUnset[]>([]);
  const [job, setJob] = useState<JobStatus | null>(null);
  const [fields, setFields] = useState<Fields | null>(null);
  const [explanation, setExplanation] = useState<Explanation | null>(null);
  const [loadedJob, setLoadedJob] = useState<string | null>(null);
  const [problem, setProblem] = useState("");
  const [live, setLive] = useState<LiveAnswer | null>(null);
  const [liveFor, setLiveFor] = useState<string | null>(null);
  const [living, setLiving] = useState(false);
  const [ranFor, setRanFor] = useState<string | null>(null);
  const [liveAt, setLiveAt] = useState(0);
  const [fieldsAt, setFieldsAt] = useState(0);
  // The rows the shown check answered, and a count of explicit checks: a live answer for rows already checked, or one sent before the latest
  // check, leaves that check in place, so what was offered on it (the chat's Run) stays offered (ADR-0086).
  const checkedKey = useRef<string | null>(null);
  const checks = useRef(0);
  const liveAbort = useRef<AbortController | null>(null);
  const fieldsLoaded = useRef<string | null>(null);
  const readFor = useRef<string | null>(null); // the job whose fields have been read once, whatever the reads in between
  const aborts = useRef<AbortController[]>([]);
  const [tick, setTick] = useState(0); // a failed poll or read schedules another try
  const retries = useRef(0);
  const retry = useCallback(() => {
    if (retries.current >= RETRIES) return;
    retries.current += 1;
    window.setTimeout(() => setTick((t) => t + 1), POLL_MS);
  }, []);
  useEffect(() => () => aborts.current.forEach((c) => c.abort("unmount")), []);
  // A solver is asked for when the page opens and again when a setup passes its check, at most every WAKE_EVERY_MS, so the run that
  // follows finds one awake instead of waiting for a container to start (ADR-0056 amendment 11). Nothing waits for the answer.
  const wokenAt = useRef(0);
  const wake = useCallback(() => {
    if (!apiBaseUrl || Date.now() - wokenAt.current < WAKE_EVERY_MS) return;
    wokenAt.current = Date.now();
    void wakeSolver(apiBaseUrl);
  }, [apiBaseUrl]);
  useEffect(() => { wake(); }, [wake]);

  const check = useCallback(async (values: StudioValues) => {
    if (!apiBaseUrl) throw new StudioError("The page was built without the API's address (NEXT_PUBLIC_ANISOTROPY_API_URL), so nothing can be checked or solved.");
    setChecking(true); setProblem("");
    const controller = new AbortController();
    aborts.current.push(controller);
    try {
      const answer = await checkSetup(apiBaseUrl, values, controller.signal, projectId);
      setChecked(answer);
      checkedKey.current = liveKey(values);
      checks.current += 1;
      if (answer.state === "ready") wake(); // a run is likely next
      return answer;
    } finally {
      setChecking(false);
    }
  }, [apiBaseUrl, projectId, wake]);

  const solve = useCallback(async (values: StudioValues, runBy: string, replace: boolean) => {
    if (!apiBaseUrl) throw new StudioError("The page was built without the API's address (NEXT_PUBLIC_ANISOTROPY_API_URL), so nothing can be checked or solved.");
    setProblem(""); setFields(null); setExplanation(null); fieldsLoaded.current = null; readFor.current = null;
    liveAbort.current?.abort("superseded"); liveAbort.current = null; setLiving(false); // the full run supersedes a live answer still on its way
    const started = await startSolve(apiBaseUrl, values, runBy, replace, undefined, projectId);
    retries.current = 0;
    setJob(started); setRanFor(liveKey(values));
    return started;
  }, [apiBaseUrl, projectId]);

  const follow = useCallback((started: JobStatus) => {
    setProblem(""); setFields(null); setExplanation(null); setLoadedJob(null); fieldsLoaded.current = null; readFor.current = null;
    liveAbort.current?.abort("superseded"); liveAbort.current = null; setLiving(false); // as `solve`: the run supersedes a live answer on its way
    retries.current = 0;
    setJob(started); setRanFor(null);
  }, []);

  const solveLive = useCallback(async (values: StudioValues, key: string) => {
    if (!apiBaseUrl) return;
    liveAbort.current?.abort("superseded");  // the rows moved on: the older answer is not wanted
    const controller = new AbortController();
    liveAbort.current = controller;
    setLiving(true);
    const checksBefore = checks.current;
    try {
      const answer = await liveSolve(apiBaseUrl, values, controller.signal, projectId);
      if (controller.signal.aborted) return;
      setLive(answer); setLiveFor(key); setRanFor(null); setLiveAt(Date.now()); setProblem("");
      if (checkedKey.current !== key && checks.current === checksBefore) { setChecked(answer); checkedKey.current = key; }
    } catch (error) {
      if (controller.signal.aborted) return;
      // the message says what happened and what to do already; no prefix doubles it (audit fea-run-48)
      setProblem(error instanceof StudioError ? error.message : "The live preview is not available right now. Your inputs are kept; try again.");
    } finally {
      if (liveAbort.current === controller) { liveAbort.current = null; setLiving(false); }
    }
  }, [apiBaseUrl, projectId]);
  const dropLive = useCallback(() => {
    liveAbort.current?.abort("superseded"); liveAbort.current = null;
    setLive(null); setLiveFor(null); setLiving(false);
  }, []);
  const cancelLive = useCallback(() => {
    liveAbort.current?.abort("superseded"); liveAbort.current = null; setLiving(false);
  }, []);
  useEffect(() => () => liveAbort.current?.abort("unmount"), []);

  const clearChecked = useCallback(() => { setChecked(null); checkedKey.current = null; }, []);
  const clearResults = useCallback(() => {
    setJob((current) => {
      if (isActive(current?.state)) return current;
      setFields(null); setExplanation(null); setLoadedJob(null); fieldsLoaded.current = null; readFor.current = null;
      return null;
    });
  }, []);
  const reset = useCallback(() => {
    setChecked(null); setJob(null); setFields(null); setExplanation(null); setLoadedJob(null); setProblem(""); fieldsLoaded.current = null; readFor.current = null;
    setUnset([]);
    checkedKey.current = null;
    liveAbort.current?.abort("reset"); liveAbort.current = null; setLive(null); setLiveFor(null); setLiving(false); setRanFor(null);
  }, []);

  useEffect(() => {
    if (!job || !apiBaseUrl || !isActive(job.state)) return;
    const timer = window.setTimeout(async () => {
      try { setJob(await getJob(apiBaseUrl, job.job_id)); setProblem(""); }
      catch (error) { setProblem(error instanceof StudioError ? error.message : "The analysis's progress could not be read. Reload the page to try again."); retry(); }
    }, POLL_MS);
    return () => window.clearTimeout(timer);
  }, [job, apiBaseUrl, tick, retry]);

  useEffect(() => {
    if (!job || !apiBaseUrl || !("fields" in job.outputs)) return;
    // the explanation, the result's line (the reference solver's numbers are then beside ours), the mesh study and the final state arrive
    // after the fields, and the fields are read again at each (ADR-0056 amendment 11)
    const stamp = `${job.job_id}:${"explanation" in job.outputs}:${Boolean(job.result)}:${"convergence" in job.outputs}:${job.state}`;
    if (fieldsLoaded.current === stamp) return;
    fieldsLoaded.current = stamp;
    const controller = new AbortController();
    aborts.current.push(controller);
    (async () => {
      try {
        setFields(await fetchFields(apiBaseUrl, job.job_id, controller.signal));
        setFieldsAt(Date.now());
        setExplanation("explanation" in job.outputs ? await fetchExplanation(apiBaseUrl, job.job_id, controller.signal) : null);
        setProblem("");
        if (readFor.current !== job.job_id) { readFor.current = job.job_id; setLoadedJob(job.job_id); } // once per job, after a read that succeeded
      } catch (error) {
        if (controller.signal.aborted) return;
        setProblem(error instanceof StudioError ? error.message : "The results could not be read. Reload the page; if it happens again, contact us.");
        fieldsLoaded.current = null; // not read: the next tick tries again
        retry();
      }
    })();
  }, [job, apiBaseUrl, tick]);

  return { checking, checked, job, fields, explanation, loadedJob, problem, live, liveFor, ranFor, living, liveAt, fieldsAt, solveLive, dropLive, cancelLive, check, solve,
    follow, clearChecked, clearResults, reset, setProblem, unset, setUnset };
}
