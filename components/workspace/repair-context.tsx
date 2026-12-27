"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { analyzeRepair, followRepairBond, getRepairPlies, scaleRepairSolve, solveRepair, startRepairPlies, StudioError } from "@/lib/studio-api";
import { EMPTY_REPAIR, EXAMPLE_REPAIR, EXTERNAL_REPAIR, goesWithLoad, kindOf, pliesProgress, readKeptRepair, repairEmpty, REPAIR_STORAGE_KEY, sameRepair, withKindKept, withRange, withValue, type RepairAnswer, type RepairKind, type RepairBond, type RepairDescription, type RepairPliesJob, type RepairSolve, type RepairValue,
  type SolveNeed } from "@/lib/repair";
import type { RepairHeld } from "@/lib/repair-chat";
import type { FactorSaid } from "@/lib/repair-safety";
import { exampleRepairSaid, unchangedSaid } from "@/lib/worked-with";
import { browserStorage } from "@/components/studio/project-context";
import { useConversation } from "./conversation";

/** How long the page waits after the last change before it asks the engine: long enough not to send every keystroke, short enough to
 * feel immediate (as the wing's page, ADR-0118). */
export const REPAIR_SETTLE_MS = 350;
// where this browser kept its one repair's runs before conversations (ADR-0135, ADR-0140, ADR-0141); read once, by `legacyRepair`
const REPAIR_SOLVE_KEY = "anisotropy.repair-solve.v1";
const REPAIR_BOND_KEY = "anisotropy.repair-bond.v1";
const REPAIR_PLIES_KEY = "anisotropy.repair-plies.v1";
/** How often the page looks at a ply run that is queued or running, and how many looks may fail running before it says so (as the
 * wing's check, ADR-0119). */
export const PLIES_POLL_MS = 2000;
const POLL_TRIES = 3;

export type CutFaces = "open" | "bonded";
export type KeptSolve = { repair: RepairDescription; cutFaces: CutFaces; solve: RepairSolve };
/** The last followed bond with the repair it was followed for (ADR-0140). */
export type KeptBond = { repair: RepairDescription; bond: RepairBond };
/** The repair's last run with its plies damaging (ADR-0141): the repair it was started for, the run, the second run on a finer mesh when
 * one was asked for, and the third that settles the load on three meshes (ADR-0141 amendment 7): `settle` is the run two steps finer that joins the other two as a study; `settleAsked`, that it starts once the finer run is done. */
export type KeptPlies = { repair: RepairDescription; run: RepairPliesJob; finer: RepairPliesJob | null; settle?: RepairPliesJob | null; settleAsked?: boolean };

/** Whether a ply run is still under way: the page looks at it again. */
export const pliesUnderWay = (job: RepairPliesJob | null): boolean => job !== null && (job.state === "queued" || job.state === "running");

/** A repair's values as its conversation keeps them (ADR-0235): the repair file's table, and the last solve, followed bond and ply run,
 * each with the repair it was made of; and whether an example was put in, so that what is still its is said (`exampleRepairSaid`): a value
 * the engineer stated is theirs, also where the example has the same. */
export type RepairValues = { repair: RepairDescription; solve: KeptSolve | null; bond: KeptBond | null; plies: KeptPlies | null; example: boolean;
  /** the factors of safety stated in the conversation (ADR-0136 amendment 14), for the words beside no question: the results and the report */ stated?: FactorSaid };

const isTable = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);
const isPliesJob = (value: unknown): value is RepairPliesJob => isTable(value) && typeof value.job_id === "string" && typeof value.state === "string";

function keptSolve(value: unknown): KeptSolve | null {
  if (!isTable(value) || !isTable(value.repair) || !isTable(value.solve)) return null;
  const kept = value as KeptSolve;
  return typeof kept.solve.headline === "string" && kept.solve.report?.bond && (kept.cutFaces === "open" || kept.cutFaces === "bonded") ? kept : null;
}
function keptBondOf(value: unknown): KeptBond | null {
  if (!isTable(value) || !isTable(value.repair) || !isTable(value.bond)) return null;
  const kept = value as KeptBond;
  return typeof kept.bond.headline === "string" && kept.bond.report?.onset && kept.bond.report?.curve ? kept : null;
}
function keptPliesOf(value: unknown): KeptPlies | null {
  if (!isTable(value) || !isTable(value.repair) || !isPliesJob(value.run)) return null;
  const kept = value as KeptPlies;
  return { repair: kept.repair, run: kept.run, finer: isPliesJob(kept.finer) ? kept.finer : null, settle: isPliesJob(kept.settle) ? kept.settle : null,
    settleAsked: kept.settleAsked === true };
}

/** The values a conversation kept, or null when it holds no repair; one with nothing stated yet, or only a part of it, is its own (ADR-0136
 * amendment 10). A run that cannot be read is left out. */
export function keptRepairValues(value: unknown): RepairValues | null {
  if (!isTable(value) || !isTable(value.repair)) return null;
  const repair = value.repair as RepairDescription; // one kept before a repair could start empty started from the example
  return { repair, solve: keptSolve(value.solve), bond: keptBondOf(value.bond), plies: keptPliesOf(value.plies), ...(isTable(value.stated) && Array.isArray(value.stated.others) ? { stated: value.stated as FactorSaid } : {}), example: typeof value.example === "boolean" ? value.example : !repairEmpty(repair) };
}

/** The one repair this browser held, with its runs, before each conversation had its own (ADR-0235), made the first conversation. */
export function legacyRepair(): { values: unknown; name: string } | null {
  const read = (key: string): unknown => { try { return JSON.parse(browserStorage()?.getItem(key) ?? "null"); } catch { return null; } };
  if (!readKeptRepair(JSON.stringify(read(REPAIR_STORAGE_KEY)))) return null;
  const values = keptRepairValues({ repair: read(REPAIR_STORAGE_KEY), solve: read(REPAIR_SOLVE_KEY), bond: read(REPAIR_BOND_KEY), plies: read(REPAIR_PLIES_KEY) });
  return values && { values, name: titleOf(values.repair) };
}
export const titleOf = (repair: RepairDescription): string => (typeof repair.title === "string" ? repair.title.trim() : "");

export type RepairContextValue = {
  apiBaseUrl: string;
  repair: RepairDescription;
  /** Nothing of the repair is stated yet (ADR-0136 amendment 10): nothing is worked, and every value one needs is asked for. */
  empty: boolean;
  /** The example's values, asked for by a tap. */
  restart(): void;
  /** Counts the times the whole description was replaced (an opened file, an example, the other kind), so the fields show the new values. */
  revision: number;
  /** The conversation's repair has been read: before it, the page holds none yet to change. */
  opened: boolean;
  setValue(path: string, value: RepairValue | undefined): void;
  /** the low and the high of a value nobody measured (ADR-0141 amendment 14), or null to take them out */
  setRange(path: string, ends: [number, number] | null): void;
  replace(repair: RepairDescription): void;
  /** Makes the repair the other kind, giving back what it had when it was last of that kind in this page (`withKindKept`). */
  changeKind(kind: RepairKind): void;
  /** Reads a repair file through the engine: the description it holds, worked at once; a file the engine refuses changes nothing. */
  openFile(text: string): Promise<string | null>;
  /** The engine's answer to the description as it stands, or to the last description it could work. */
  answer: RepairAnswer | null;
  /** The answer is for an earlier description: the newest one is being worked, or was refused. */
  stale: boolean;
  /** The repair `answer` was worked from, which the steps may no longer state. */
  answered: RepairDescription | null;
  working: boolean;
  /** The engine's refusal of the newest description, in its words, or empty. */
  problem: string;
  /** The last solved slice (ADR-0132), and whether the repair or the cut faces' choice has changed since it was solved. */
  solve: RepairSolve | null;
  solveStale: boolean;
  /** Only the load changed since, and the solved slice is being worked for it (ADR-0132 amendment 5): what is shown is still the load before. */
  solveFollows: boolean;
  solving: boolean;
  /** Why the slice was not solved, in the engine's, the solver's or the page's words, or empty. */
  solveProblem: string;
  cutFaces: CutFaces;
  setCutFaces(choice: CutFaces): void;
  solveSlice(): Promise<void>;
  /** The repair each kept run was worked for: the slice (which follows the load), the followed bond and the run with the plies damaging. */
  solveOf: RepairDescription | null; bondOf: RepairDescription | null; pliesOf: RepairDescription | null;
  /** The last followed bond (ADR-0140), and whether the repair has changed since it was followed. */
  bond: RepairBond | null;
  bondStale: boolean;
  following: boolean;
  /** Why the bond was not followed, in the engine's, the solver's or the page's words, or empty. */
  bondProblem: string;
  /** What following the bond still needs, by the engine's last answer (of an earlier description while `stale`); null before the
   * first answer, or where the analysis service follows no bonds. */
  bondNeeds: readonly SolveNeed[] | null;
  followBond(): Promise<void>;
  /** The last run that carried the repair until its plies and its bond cannot hold the load (ADR-0141): a job, under way or ended,
   * and the same on a mesh one step finer when that was asked for; whether the repair has changed since the run was started. */
  plies: RepairPliesJob | null;
  pliesFiner: RepairPliesJob | null;
  /** The run two steps finer that settles the load on three meshes (ADR-0141 amendment 7), and whether it waits for the finer run. */
  pliesSettle: RepairPliesJob | null;
  pliesSettleAsked: boolean;
  pliesStale: boolean;
  /** A run is being started. */
  carrying: boolean;
  /** Why the run was not started or could not be followed, in the engine's or the page's words, or empty. */
  pliesProblem: string;
  /** What the run still needs, by the engine's last answer; null before the first answer, or where the service makes no such run. */
  pliesNeeds: readonly SolveNeed[] | null;
  /** Start the run for the repair as it stands, or (`finer` 1) the same on a finer mesh beside a run that is done: the job started, the
   * words of why it was not (also set as `pliesProblem`), or null when a finer run has no done run of this repair beside it. A plan's
   * plies step (ADR-0144 amendment 8) starts it here and follows the job it names. */
  carryPlies(finer?: 0 | 1): Promise<{ job: RepairPliesJob } | { problem: string } | null>;
  /** Settle the load on three meshes (ADR-0141 amendment 7): beside a done run of the repair as it stands, the run one step finer when
   * there is none, then once it is done the run two steps finer that joins the two as a study. */
  settlePlies(): Promise<void>;
  /** A plan's approval taken (ADR-0144, step 5): the repair it leaves becomes the page's, and the slice it solved and the bond it followed,
   * each of that repair, are kept as the page keeps its own. */
  adoptPlan(next: { repair: RepairDescription; solve: { cutFaces: CutFaces; solve: RepairSolve } | null; bond: RepairBond | null }): void;
  /** What the answer is worked with where that is not all the engineer's, in words (`AnswerBasis`, ADR-0135 amendment 2): the chat's
   * last request ended with nothing applied and the repair is still the one it was asked on, and what is still the example's. */
  basis: (string | null)[];
  setUnchanged(on: RepairDescription | null): void;
  /** The factors of safety stated in the conversation, which every load beside it is said with (ADR-0136 amendment 14). */
  stated: FactorSaid;
  setStated(factor: FactorSaid): void;
};

const RepairContext = createContext<RepairContextValue | null>(null);

/** The repair the page edits and the engine's answers to it, shared by the steps, the drawings and the words beside them (ADR-0135).
 * The repair is its conversation's (ADR-0235), as its repair file's table, kept with it on every change. Every change is worked by hand again once the typing settles; an
 * answer that comes back for an older description than the newest is dropped. The slice is solved when asked, and its answer is kept
 * with the description it was solved for, so the page says when the two no longer belong together; the bond followed until it lets
 * go (ADR-0140) is kept the same way. The run with the plies damaging (ADR-0141) takes minutes, so it is a job: the page starts it, keeps
 * its id with the repair, and looks at it every two seconds until it has ended, across a reload. */
export function RepairProvider({ apiBaseUrl, first = EMPTY_REPAIR, children }: {
  apiBaseUrl: string;
  /** what a new conversation holds: nothing, or, where a shape is made from a template, the template's sizes (the CAD page) */
  first?: RepairDescription;
  children: ReactNode;
}) {
  const [repair, setRepairState] = useState<RepairDescription>(first);
  const { opened: conversation, keepValues, id: begun } = useConversation();
  const [example, setExample] = useState(!repairEmpty(first)); // an example was put in
  const [keep, setKeep] = useState(false); // the repair is kept: found in the conversation, opened or changed
  const [revision, setRevision] = useState(0);
  const [opened, setOpened] = useState(false);
  const [answer, setAnswer] = useState<RepairAnswer | null>(null);
  const [answered, setAnswered] = useState<RepairDescription | null>(null);
  const [working, setWorking] = useState(false);
  const [problem, setProblem] = useState("");
  const [kept, setKept] = useState<KeptSolve | null>(null);
  const [solvedAs, setSolvedAs] = useState<KeptSolve | null>(null); // the solve itself, which the slice at every other load is worked from
  const [unscaled, setUnscaled] = useState<RepairDescription | null>(null); // the repair the slice could not be worked for
  const [solving, setSolving] = useState(false);
  const [solveProblem, setSolveProblem] = useState("");
  const [cutFaces, setCutFacesState] = useState<CutFaces>("open");
  const [keptBond, setKeptBond] = useState<KeptBond | null>(null);
  const [following, setFollowing] = useState(false);
  const [bondProblem, setBondProblem] = useState("");
  const [keptPlies, setKeptPlies] = useState<KeptPlies | null>(null);
  const [carrying, setCarrying] = useState(false);
  const [pliesProblem, setPliesProblem] = useState("");
  const [unchangedOn, setUnchanged] = useState<RepairDescription | null>(null);
  const [stated, setStatedTo] = useState<FactorSaid>(undefined);
  const setStated = useCallback((next: FactorSaid) => setStatedTo((now) => (JSON.stringify(now) === JSON.stringify(next) ? now : next)), []);
  const loaded = useRef(false);
  const worked = useRef<RepairDescription | null>(null); // the description the shown answer belongs to, so an opened file is not worked twice

  const setRepair = useCallback((next: RepairDescription | ((r: RepairDescription) => RepairDescription)) => {
    setRepairState((r) => (typeof next === "function" ? next(r) : next));
    setKeep(true);
  }, []);

  useEffect(() => { // the conversation's repair with its runs, or nothing in a new one
    if (!conversation) return;
    const found = keptRepairValues(conversation.values);
    if (found) {
      setRepairState(found.repair); setExample(found.example); setKeep(true);
      if (found.solve) { setKept(found.solve); setSolvedAs(found.solve); setCutFacesState(found.solve.cutFaces); }
      setKeptBond(found.bond); setKeptPlies(found.plies); setStatedTo(found.stated);
    }
    setRevision((r) => r + 1);
    setOpened(true);
    loaded.current = true;
  }, [conversation]);
  useEffect(() => { // a talk before any value is stated is one about a repair too: it is kept with the empty one
    if (opened && (keep || begun)) keepValues({ repair, solve: kept, bond: keptBond, plies: keptPlies, example, ...(stated !== undefined ? { stated } : {}) } satisfies RepairValues, titleOf(repair));
  }, [repair, kept, keptBond, keptPlies, example, stated, opened, keep, begun, keepValues]);

  useEffect(() => {
    if (!loaded.current) return;
    if (repairEmpty(repair)) { worked.current = null; setAnswer(null); setAnswered(null); setProblem(""); setWorking(false); return; } // nothing to work
    if (!apiBaseUrl) { setProblem("The analysis service is not set up on this page."); return; }
    if (worked.current === repair) { setWorking(false); return; }
    const controller = new AbortController();
    setWorking(true);
    const timer = window.setTimeout(() => {
      analyzeRepair(apiBaseUrl, { repair }, controller.signal).then((found) => {
        worked.current = repair; setAnswer(found); setAnswered(repair); setProblem("");
      }).catch((error) => {
        if (controller.signal.aborted) return;
        setProblem(error instanceof StudioError ? error.message : "The repair could not be worked. Try again.");
      }).finally(() => { if (!controller.signal.aborted) setWorking(false); });
    }, REPAIR_SETTLE_MS);
    return () => { window.clearTimeout(timer); controller.abort("replaced"); };
  }, [apiBaseUrl, repair, revision]);

  const setValue = useCallback((path: string, value: RepairValue | undefined) => setRepair((r) => withValue(r, path, value)), [setRepair]);
  const setRange = useCallback((path: string, ends: [number, number] | null) => setRepair((r) => withRange(r, path, ends)), [setRepair]);
  const replace = useCallback((next: RepairDescription) => {
    setRepair(next); setRevision((r) => r + 1);
    if (next === EXAMPLE_REPAIR || next === EXTERNAL_REPAIR) setExample(true);
  }, [setRepair]);
  const restart = useCallback(() => replace(EXAMPLE_REPAIR), [replace]);
  const lastOfKind = useRef<Partial<Record<RepairKind, RepairDescription>>>({}); // the repair as it was when last of each kind
  const changeKind = useCallback((kind: RepairKind) => {
    setRepair((now) => {
      if (!("parent" in now)) return { ...now, kind }; // still being stated: the other kind's tables are not filled in from an example
      if (kindOf(now) === kind) return now;
      lastOfKind.current[kindOf(now)] = now;
      return withKindKept(now, kind, lastOfKind.current[kind] ?? null);
    });
    setExample(true); // what the other kind needs and this one has not is the example's
    setRevision((r) => r + 1);
  }, [setRepair]);
  const openFile = useCallback(async (text: string): Promise<string | null> => {
    if (!apiBaseUrl) return "The analysis service is not set up on this page.";
    try {
      const found = await analyzeRepair(apiBaseUrl, { toml: text });
      worked.current = found.repair;
      setRepair(found.repair); setRevision((r) => r + 1); setAnswer(found); setAnswered(found.repair); setProblem("");
      return null;
    } catch (error) {
      return error instanceof StudioError ? error.message : "The file could not be read. Try again.";
    }
  }, [apiBaseUrl, setRepair]);

  const solveSlice = useCallback(async () => {
    if (!apiBaseUrl) { setSolveProblem("The analysis service is not set up on this page."); return; }
    setSolveProblem(""); setSolving(true);
    const started = repair, faces = cutFaces;
    try {
      const solve = await solveRepair(apiBaseUrl, started, faces);
      const next = { repair: started, cutFaces: faces, solve };
      setKept(next); setSolvedAs(next); setKeep(true);
    } catch (error) {
      setSolveProblem(error instanceof StudioError ? error.message : "The slice could not be solved. Try again.");
    } finally {
      setSolving(false);
    }
  }, [apiBaseUrl, repair, cutFaces]);
  const followBond = useCallback(async () => {
    if (!apiBaseUrl) { setBondProblem("The analysis service is not set up on this page."); return; }
    setBondProblem(""); setFollowing(true);
    const started = repair;
    try {
      const bond = await followRepairBond(apiBaseUrl, started);
      const next = { repair: started, bond };
      setKeptBond(next); setKeep(true);
    } catch (error) {
      setBondProblem(error instanceof StudioError ? error.message : "The bond could not be followed. Try again.");
    } finally {
      setFollowing(false);
    }
  }, [apiBaseUrl, repair]);
  // A ply run's jobs are looked at while they are queued or running: every PLIES_POLL_MS, a look that fails tried again up to
  // POLL_TRIES times. A job the service no longer has is forgotten. What the conversation keeps follows every look.
  const underWay = [keptPlies?.run ?? null, keptPlies?.finer ?? null, keptPlies?.settle ?? null].filter(pliesUnderWay).map((job) => (job as RepairPliesJob).job_id).join(" ");
  useEffect(() => {
    if (!apiBaseUrl || !underWay) return;
    const controller = new AbortController();
    const timers: number[] = [];
    for (const jobId of underWay.split(" ")) {
      let failures = 0;
      const look = () => {
        getRepairPlies(apiBaseUrl, jobId, controller.signal).then((job) => {
          failures = 0;
          setPliesProblem("");
          setKeptPlies((kept) => (!kept ? kept : kept.run.job_id === jobId ? { ...kept, run: job } : kept.finer?.job_id === jobId ? { ...kept, finer: job }
            : kept.settle?.job_id === jobId ? { ...kept, settle: job } : kept));
          if (pliesUnderWay(job)) timers.push(window.setTimeout(look, PLIES_POLL_MS));
        }).catch((error) => {
          if (controller.signal.aborted) return;
          if (error instanceof StudioError && error.status === 404) {
            setKeptPlies((kept) => (!kept || kept.run.job_id === jobId ? null : kept.finer?.job_id === jobId ? { ...kept, finer: null, settleAsked: false }
              : kept.settle?.job_id === jobId ? { ...kept, settle: null } : kept));
            return;
          }
          failures += 1;
          if (failures < POLL_TRIES) { timers.push(window.setTimeout(look, PLIES_POLL_MS)); return; }
          setPliesProblem(error instanceof StudioError ? error.message : "The run's progress could not be read. Reload the page to see it.");
        });
      };
      look();
    }
    return () => { timers.forEach((timer) => window.clearTimeout(timer)); controller.abort("replaced"); };
  }, [apiBaseUrl, underWay]);
  // finer 1 is the run one step finer (with `settle`, the study's third run starts once it is done); finer 2 is that third run, which
  // joins the two done runs as the last of a study (ADR-0141 amendment 7)
  const startPlies = useCallback(async (finer: 0 | 1 | 2, settle = false): Promise<{ job: RepairPliesJob } | { problem: string } | null> => {
    if (!apiBaseUrl) {
      const problem = "The analysis service is not set up on this page.";
      setPliesProblem(problem);
      return { problem };
    }
    const started = finer && keptPlies ? keptPlies.repair : repair; // a finer run is of the repair the first run carried
    if (finer && (!keptPlies || keptPlies.run.state !== "done" || !sameRepair(keptPlies.repair, repair))) return null;
    if (finer === 2 && keptPlies?.finer?.state !== "done") return null;
    setPliesProblem(""); setCarrying(true);
    try {
      const settles = finer === 2 && keptPlies?.finer ? [keptPlies.run.job_id, keptPlies.finer.job_id] : undefined;
      const job = await startRepairPlies(apiBaseUrl, started, finer, undefined, settles);
      const next: KeptPlies = !finer || !keptPlies ? { repair: started, run: job, finer: null, settle: null }
        : finer === 1 ? { ...keptPlies, finer: job, settle: null, settleAsked: settle } : { ...keptPlies, settle: job, settleAsked: false };
      setKeptPlies(next); setKeep(true);
      return { job };
    } catch (error) {
      const problem = error instanceof StudioError ? error.message : "The run could not be started. Try again.";
      setPliesProblem(problem);
      return { problem };
    } finally {
      setCarrying(false);
    }
  }, [apiBaseUrl, repair, keptPlies]);
  const carryPlies = useCallback((finer: 0 | 1 = 0) => startPlies(finer), [startPlies]);
  const settlePlies = useCallback(async () => {
    if (!keptPlies || keptPlies.run.state !== "done" || !sameRepair(keptPlies.repair, repair)) return;
    if (keptPlies.finer?.state === "done") { await startPlies(2); return; }
    if (pliesUnderWay(keptPlies.finer)) {
      setKeptPlies({ ...keptPlies, settleAsked: true });
      return;
    }
    await startPlies(1, true);
  }, [keptPlies, repair, startPlies]);
  // the study's third run starts once the finer run it waits for is done; a finer run that ended without an answer ends the wait
  const settleWaits = keptPlies?.settleAsked === true ? keptPlies.finer?.state ?? "gone" : "";
  const settleFor = keptPlies?.finer?.job_id ?? "";
  const settledFor = useRef("");  // the finer run whose third run was started, so a later look does not start it twice
  useEffect(() => {
    if (!settleWaits || settleWaits === "queued" || settleWaits === "running") return;
    if (settleWaits === "done") {
      if (settledFor.current === settleFor) return;
      settledFor.current = settleFor;
      void startPlies(2);
      return;
    }
    setKeptPlies((kept) => kept && { ...kept, settleAsked: false });
  }, [settleWaits, settleFor, startPlies]);
  const pliesStale = useMemo(() => keptPlies !== null && !sameRepair(keptPlies.repair, repair), [keptPlies, repair]);
  const pliesNeeds = answer?.ply_needs ?? null;
  const bondStale = useMemo(() => keptBond !== null && !sameRepair(keptBond.repair, repair), [keptBond, repair]);
  const bondNeeds = answer?.bond_needs ?? null;
  const setCutFaces = useCallback((choice: CutFaces) => setCutFacesState(choice), []);
  const solveStale = useMemo(() => kept !== null && (!sameRepair(kept.repair, repair) || kept.cutFaces !== cutFaces), [kept, repair, cutFaces]);
  // a slice held flat goes with its load, so a load changed alone is worked from the solve by the service, as the hand calculation is
  // worked again; where it cannot be, the slice is stale as after any change
  const solveFrom = solveStale && solvedAs && solvedAs.cutFaces === cutFaces && unscaled !== repair && goesWithLoad(solvedAs.repair, solvedAs.solve.report, repair) ? solvedAs : null;
  useEffect(() => {
    if (!solveFrom || !apiBaseUrl) return;
    if (sameRepair(solveFrom.repair, repair)) { setKept(solveFrom); return; }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      scaleRepairSolve(apiBaseUrl, repair, solveFrom, controller.signal).then((solve) => setKept({ repair, cutFaces: solveFrom.cutFaces, solve }))
        .catch(() => { if (!controller.signal.aborted) setUnscaled(repair); });
    }, REPAIR_SETTLE_MS);
    return () => { window.clearTimeout(timer); controller.abort("replaced"); };
  }, [apiBaseUrl, repair, solveFrom]);
  const adoptPlan = useCallback(({ repair: next, solve, bond }: { repair: RepairDescription; solve: { cutFaces: CutFaces; solve: RepairSolve } | null;
    bond: RepairBond | null }) => {
    replace(next);
    if (solve) {
      const solved: KeptSolve = { repair: next, cutFaces: solve.cutFaces, solve: solve.solve };
      setKept(solved); setSolvedAs(solved); setCutFacesState(solve.cutFaces); setSolveProblem("");
    }
    if (bond) {
      const followed: KeptBond = { repair: next, bond };
      setKeptBond(followed); setBondProblem("");
    }
  }, [replace]);

  const value = useMemo<RepairContextValue>(() => ({
    apiBaseUrl, repair, empty: repairEmpty(repair), restart, revision, opened, setValue, setRange, replace, changeKind, openFile, answer, answered, stale: !repairEmpty(repair) && answered !== repair, working, problem,
    solve: kept?.solve ?? null, solveOf: kept?.repair ?? null, bondOf: keptBond?.repair ?? null, pliesOf: keptPlies?.repair ?? null, solveStale, solveFollows: solveFrom !== null, solving, solveProblem, cutFaces, setCutFaces, solveSlice,
    bond: keptBond?.bond ?? null, bondStale, following, bondProblem, bondNeeds, followBond,
    plies: keptPlies?.run ?? null, pliesFiner: keptPlies?.finer ?? null, pliesSettle: keptPlies?.settle ?? null, pliesSettleAsked: keptPlies?.settleAsked === true,
    pliesStale, carrying, pliesProblem, pliesNeeds, carryPlies, settlePlies, adoptPlan, basis: [unchangedOn === repair ? unchangedSaid("repair") : null, example ? exampleRepairSaid(repair) : null], setUnchanged, stated, setStated,
  }), [apiBaseUrl, repair, restart, revision, opened, setValue, setRange, replace, changeKind, openFile, answer, answered, working, problem, kept, solveStale, solveFrom, solving, solveProblem, cutFaces,
    setCutFaces, solveSlice, keptBond, bondStale, following, bondProblem, bondNeeds, followBond, keptPlies, pliesStale, carrying, pliesProblem, pliesNeeds,
    carryPlies, settlePlies, adoptPlan, unchangedOn, example, stated, setStated]);
  return <RepairContext.Provider value={value}>{children}</RepairContext.Provider>;
}

/** What the page holds when a message is answered (`RepairHeld`): the repair, its hand calculation, and each run of it that belongs to the
 * repair as it stands, with whether an older one is kept. Where the steps state a repair that is not worked, refused or still being worked,
 * the result is said of the repair it was worked from, and no run is read beside it. */
export function heldOf(ctx: RepairContextValue): RepairHeld {
  const { answer, answered, stale, solve, bond, bondNeeds, plies, pliesFiner, pliesSettle, pliesNeeds } = ctx;
  const behind = stale && answer !== null && answered !== null && !sameRepair(answered, ctx.repair), repair = behind ? answered : ctx.repair;
  const solveStale = ctx.solveStale || behind, bondStale = ctx.bondStale || behind, pliesStale = ctx.pliesStale || behind;
  return { repair, ...(behind ? { steps: ctx.repair } : {}), report: answer?.report ?? null, slice: solve && !solveStale ? solve.report : null, sliceStale: !!solve && solveStale, needs: answer?.needs ?? [],
    bond: bond && !bondStale ? bond.report : null, bondStale: !!bond && bondStale, bondNeeds,
    plies: plies?.state === "done" && !pliesStale ? plies.report : null, pliesFiner: pliesFiner?.state === "done" && !pliesStale ? pliesFiner.report : null,
    pliesSettle: pliesSettle?.state === "done" && !pliesStale ? pliesSettle.report : null,
    pliesStale: !!plies && pliesStale, pliesNeeds, pliesRunning: plies && pliesUnderWay(plies) && !pliesStale ? pliesProgress(plies) : null };
}

export function useRepair(): RepairContextValue {
  const value = useContext(RepairContext);
  if (!value) throw new Error("useRepair outside RepairProvider");
  return value;
}
