"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { analyzeJoint, StudioError } from "@/lib/studio-api";
import {
  EXAMPLE_JOINT, JOINT_STORAGE_KEY, readKeptJoint, withAdhesiveAdded, withAdhesiveRemoved, withStepAdded, withStepRemoved, withValue,
  type JointAnswer, type JointCheck, type JointTable, type JointValue,
} from "@/lib/joint";
import { exampleJointSaid, unchangedSaid } from "@/lib/worked-with";
import { browserStorage } from "@/components/studio/project-context";

/** How long the page waits after the last change before it asks the engine, as the repair's page does (ADR-0135). */
export const JOINT_SETTLE_MS = 350;

export type JointContextValue = {
  apiBaseUrl: string;
  joint: JointTable;
  title: string;
  setTitle(title: string): void;
  /** Counts the times the table's shape or the whole table changed (a step or an adhesive added or taken out, the example), so the
   * fields show their new values. */
  revision: number;
  setValue(path: string, value: JointValue | undefined): void;
  addStep(): void;
  removeStep(index: number): void;
  addAdhesive(): void;
  removeAdhesive(index: number): void;
  /** The example joint again, in place of this one. */
  restart(): void;
  /** A whole joint in place of this one: the joint a plan's approval leaves (ADR-0184 amendment 2). */
  replace(joint: JointTable): void;
  /** The engine's answer to the table as it stands, or to the last table it could work. */
  answer: JointAnswer | null;
  /** The answer is for an earlier table: the newest one is being worked, or was refused. */
  stale: boolean;
  working: boolean;
  /** The engine's refusal of the newest table, in its words, or empty. */
  problem: string;
  /** The last check of the hand answer by the solid model (ADR-0231 amendment 5) and the joint it was run on, kept on the page only;
   * `current` while the joint is still that one. */
  checked: { check: JointCheck; current: boolean } | null;
  /** A check as it ends, with the joint it was run on. */
  setChecked(check: JointCheck, joint: JointTable): void;
  /** What the answer is worked with where that is not all the engineer's, in words (`AnswerBasis`, ADR-0184 amendment 19): the chat's
   * last request ended with nothing applied and the joint is still the one it was asked on, and what is still the example's. */
  basis: (string | null)[];
  setUnchanged(on: JointTable | null): void;
};

const JointContext = createContext<JointContextValue | null>(null);

/** The joint the page edits and the engine's answer to it (ADR-0184), shared by the model tree, the drawing and the words beside them.
 * The joint is kept in this browser; every change is worked by hand again once the typing settles, and an answer that comes back for an
 * older table than the newest is dropped. */
export function JointProvider({ apiBaseUrl, children }: { apiBaseUrl: string; children: ReactNode }) {
  const [joint, setJointState] = useState<JointTable>(EXAMPLE_JOINT);
  const [title, setTitleState] = useState("");
  const [keep, setKeep] = useState(false); // kept once found in this browser or changed
  const [revision, setRevision] = useState(0);
  const [answer, setAnswer] = useState<JointAnswer | null>(null);
  const [answered, setAnswered] = useState<JointTable | null>(null);
  const [working, setWorking] = useState(false);
  const [problem, setProblem] = useState("");
  const loaded = useRef(false);
  const [checked, setCheckedState] = useState<{ check: JointCheck; on: string } | null>(null);
  const setChecked = useCallback((check: JointCheck, on: JointTable) => setCheckedState({ check, on: JSON.stringify(on) }), []);

  const [unchangedOn, setUnchanged] = useState<JointTable | null>(null);

  useEffect(() => { // after the first paint, so the server's page and the browser's first one agree
    let kept = null;
    try { kept = readKeptJoint(browserStorage()?.getItem(JOINT_STORAGE_KEY) ?? null); } catch { /* storage blocked: nothing kept */ }
    if (kept) { setJointState(kept.joint); setTitleState(kept.title); setKeep(true); }
    setRevision((r) => r + 1);
    loaded.current = true;
  }, []);
  useEffect(() => {
    if (!keep) return;
    try { browserStorage()?.setItem(JOINT_STORAGE_KEY, JSON.stringify({ title, joint })); } catch { /* kept on the page only; a reload forgets it */ }
  }, [joint, title, keep]);

  useEffect(() => {
    if (!loaded.current) return;
    if (!apiBaseUrl) { setProblem("The analysis service is not set up on this page."); return; }
    const controller = new AbortController();
    setWorking(true);
    const timer = window.setTimeout(() => {
      analyzeJoint(apiBaseUrl, { joint }, controller.signal).then((found) => {
        setAnswer(found); setAnswered(joint); setProblem("");
      }).catch((error) => {
        if (controller.signal.aborted) return;
        setProblem(error instanceof StudioError ? error.message : "The joint could not be worked. Try again.");
      }).finally(() => { if (!controller.signal.aborted) setWorking(false); });
    }, JOINT_SETTLE_MS);
    return () => { window.clearTimeout(timer); controller.abort("replaced"); };
  }, [apiBaseUrl, joint, revision]);

  const change = useCallback((next: (j: JointTable) => JointTable, reshaped = false) => {
    setJointState(next);
    setKeep(true);
    if (reshaped) setRevision((r) => r + 1);
  }, []);
  const value: JointContextValue = {
    apiBaseUrl, joint, title, revision, answer, working, problem, setChecked,
    checked: checked ? { check: checked.check, current: checked.on === JSON.stringify(joint) } : null,
    stale: answer !== null && answered !== joint,
    basis: [unchangedOn === joint ? unchangedSaid("joint") : null, exampleJointSaid(joint)], setUnchanged,
    setTitle: (next) => { setTitleState(next); setKeep(true); },
    setValue: (path, v) => change((j) => withValue(j, path, v)),
    addStep: () => change(withStepAdded, true),
    removeStep: (index) => change((j) => withStepRemoved(j, index), true),
    addAdhesive: () => change(withAdhesiveAdded, true),
    removeAdhesive: (index) => change((j) => withAdhesiveRemoved(j, index), true),
    restart: () => { change(() => EXAMPLE_JOINT, true); setTitleState(""); },
    replace: (next) => change(() => next, true),
  };
  return <JointContext.Provider value={value}>{children}</JointContext.Provider>;
}

export function useJoint(): JointContextValue {
  const found = useContext(JointContext);
  if (!found) throw new Error("useJoint outside a JointProvider");
  return found;
}
