"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { isStepName, NOT_A_STEP_NAME } from "@/lib/step-file";
import {
  EMPTY_PART_SETUP, readPartFile, readPartSolveJob, startPartSolve, StudioError,
  type PartCheck, type PartDrawing, type PartMap, type PartSetup, type PartSolve, type Plan,
} from "@/lib/studio-api";
import { planTouches } from "@/lib/part-page";

/** How often a solve under way is read again. */
const POLL_MS = 2000;
const ENDED = new Set(["done", "failed", "stopped"]);

export type PartState = {
  apiBaseUrl: string;
  /** the file as it was dropped, kept in this page's memory only, to be sent again with the solve; its name is shown and sent nowhere */
  file: File | null;
  reading: boolean;
  /** what the file was read into: the part map and the drawing beside it */
  map: PartMap | null;
  drawing: PartDrawing | null;
  /** the file refused, or a read that did not go through, in words the page may show */
  problem: string | null;
  /** the setup as the plans approved left it (ADR-0171), and its check */
  setup: PartSetup;
  check: PartCheck | null;
  /** what the last approved plan touched, lit on the model */
  touched: { walls: Set<string>; edges: Set<string> } | null;
  /** the solve as last read, and the setup it was started on */
  solve: PartSolve | null;
  solvedSetup: string | null;
  open(file: File): Promise<void>;
  /** a plan approved: the setup its changes leave becomes the part's, with its check, and what it touched is lit */
  adopt(plan: Plan, setup: PartSetup, check: PartCheck | null): void;
  /** the solve started on the file, the map and the setup given (the one a plan just left), then read again until it ends; the job
   * as it starts, or the words of a refusal */
  startSolve(setup: PartSetup): Promise<PartSolve>;
};

const PartContext = createContext<PartState | null>(null);

export function usePart(): PartState {
  const found = useContext(PartContext);
  if (!found) throw new Error("usePart outside PartProvider");
  return found;
}

/** The part's page as it holds a part (ADR-0172): nothing of it is kept by the service or in the browser's storage. The file, the map,
 * the setup and the result live in this page's memory, and a reload starts again from the file. */
export function PartProvider({ apiBaseUrl, children }: { apiBaseUrl: string; children: ReactNode }) {
  const [file, setFile] = useState<File | null>(null);
  const [reading, setReading] = useState(false);
  const [read, setRead] = useState<{ map: PartMap; drawing: PartDrawing | null } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [setup, setSetup] = useState<PartSetup>(EMPTY_PART_SETUP);
  const [check, setCheck] = useState<PartCheck | null>(null);
  const [touched, setTouched] = useState<PartState["touched"]>(null);
  const [solve, setSolve] = useState<PartSolve | null>(null);
  const [solvedSetup, setSolvedSetup] = useState<string | null>(null);
  const live = useRef({ file, read });
  live.current = { file, read };
  const polling = useRef<number | null>(null);
  const opened = useRef(0); // the file each answer is for: a file dropped since puts an answer for the one before away
  useEffect(() => () => { if (polling.current !== null) window.clearTimeout(polling.current); }, []);

  const open = useCallback(async (next: File) => {
    const n = ++opened.current;
    setProblem(null);
    if (!isStepName(next.name)) { setProblem(NOT_A_STEP_NAME); return; }
    if (!apiBaseUrl) { setProblem("The analysis service is not set up on this page."); return; }
    if (polling.current !== null) window.clearTimeout(polling.current);
    setFile(next); setRead(null); setSetup(EMPTY_PART_SETUP); setCheck(null); setTouched(null); setSolve(null); setSolvedSetup(null);
    setReading(true);
    try {
      const found = await readPartFile(apiBaseUrl, next);
      if (n !== opened.current) return;
      if (found.state === "refused") { setProblem(found.problem); return; }
      setRead({ map: found.map, drawing: found.drawing });
    } catch (error) {
      if (n === opened.current) setProblem(error instanceof StudioError ? error.message : "The file could not be read. Try again.");
    } finally {
      if (n === opened.current) setReading(false);
    }
  }, [apiBaseUrl]);

  const adopt = useCallback((plan: Plan, next: PartSetup, checked: PartCheck | null) => {
    setSetup(next);
    setCheck(checked);
    setTouched(planTouches(plan));
  }, []);

  const startSolve = useCallback(async (now: PartSetup): Promise<PartSolve> => {
    const { file: held, read: part } = live.current;
    if (!held || !part) throw new StudioError("Bring the part's STEP file first.");
    const n = opened.current;
    const started = await startPartSolve(apiBaseUrl, held, part.map, now);
    if (n !== opened.current) return started;
    setSolve(started);
    setSolvedSetup(JSON.stringify(now));
    const poll = (job: PartSolve) => {
      if (ENDED.has(job.state)) return;
      polling.current = window.setTimeout(() => {
        readPartSolveJob(apiBaseUrl, job.job_id)
          .then((next) => { if (n === opened.current) { setSolve(next); poll(next); } })
          .catch((error) => {
            if (n !== opened.current) return;
            const gone = error instanceof StudioError && error.status === 404;
            if (gone) setSolve({ ...job, state: "stopped", message: error.message });
            else poll(job); // a read that did not go through is tried again
          });
      }, POLL_MS);
    };
    poll(started);
    return started;
  }, [apiBaseUrl]);

  const value = useMemo<PartState>(() => ({
    apiBaseUrl, file, reading, map: read?.map ?? null, drawing: read?.drawing ?? null, problem, setup, check, touched, solve, solvedSetup,
    open, adopt, startSolve,
  }), [apiBaseUrl, file, reading, read, problem, setup, check, touched, solve, solvedSetup, open, adopt, startSolve]);
  return <PartContext.Provider value={value}>{children}</PartContext.Provider>;
}
