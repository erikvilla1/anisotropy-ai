"use client";

import type { Uncounted } from "@/lib/safety-factor";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { analyzeJoint, StudioError } from "@/lib/studio-api";
import {
  EMPTY_JOINT, EXAMPLE_JOINT, JOINT_STORAGE_KEY, jointEmpty, keptJoint, readKeptJoint, withAdhesiveAdded, withAdhesiveRemoved, withStepAdded, withStepRemoved, withValue,
  type CheckedWidth, type JointAnswer, type JointCheck, type JointTable, type JointValue, type StatedKept } from "@/lib/joint";
import type { LoadStands } from "@/lib/load-stands";
import { exampleJointSaid, unchangedSaid } from "@/lib/worked-with";
import { browserStorage } from "@/components/studio/project-context";
import { useConversation } from "./conversation";

/** How long the page waits after the last change before it asks the engine, as the repair's page does (ADR-0135). */
export const JOINT_SETTLE_MS = 350;

/** The one joint this browser held before each conversation had its own (ADR-0235), made the first conversation. */
export function legacyJoint(): { values: unknown; name: string } | null {
  try {
    const kept = readKeptJoint(browserStorage()?.getItem(JOINT_STORAGE_KEY) ?? null);
    return kept && { values: kept, name: kept.title };
  } catch { return null; } // storage blocked: nothing was kept
}

/** The last check by the solid model and the joint it was run on, for the life of the page's program: the joint's CAD and FEA pages are two
 * pages, and going from one to the other solves nothing again. */
let lastChecked: { check: JointCheck; on: string } | null = null;

/** Sizes set in CAD, for the conversation to say (amendment 35): its words, and the joint before them. */
export type JointSetInCad = { text: string; before: JointTable };

export type JointContextValue = {
  apiBaseUrl: string;
  /** The view this page draws beside the conversation. */
  here: "cad" | "fea";
  joint: JointTable;
  /** No value of the joint is stated yet: a new conversation starts so (ADR-0184 amendment 31). */
  empty: boolean;
  /** The conversation's joint has been read: before it, the page holds an empty one, not yet the joint to change. */
  opened: boolean;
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
  /** What of the messages so far the joint does not count, as a factor of safety named and not taken (ADR-0184 amendment 50). */
  uncounted: Uncounted;
  setUncounted(left: Uncounted): void;
  /** What the conversation states of a factor of safety and the joint does not count, in words, and whether it is open. */
  stated: StatedKept | null;
  setStated(stated: StatedKept | null): void;
  /** A whole joint in place of this one: the joint a plan's approval leaves (ADR-0184 amendment 2), with what its load was worked out from, left as it is where not given. */
  replace(joint: JointTable, stands?: LoadStands | null): void;
  /** What the joint's load was worked out from in the conversation, kept with it. */
  stands: LoadStands | null;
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
  /** The width the conversation's last check was given, or null: what the joint is drawn with in CAD (amendment 35). */
  checkedWidth: number | null;
  /** A check as it ends, with the joint it was run on. */
  setChecked(check: JointCheck, joint: JointTable): void;
  /** What the answer is worked with where that is not all the engineer's, in words (`AnswerBasis`, ADR-0184 amendment 19): the chat's
   * last request ended with nothing applied and the joint is still the one it was asked on, and what is still the example's. */
  basis: (string | null)[];
  setUnchanged(on: JointTable | null): void;
  /** Sizes set in CAD that the conversation has not said yet, and the way to set them. */
  setInCad: JointSetInCad | null;
  applyFromCad(next: JointTable, text: string): void;
  saidFromCad(): void;
};

export const JointContext = createContext<JointContextValue | null>(null);

/** The joint the page edits and the engine's answer to it (ADR-0184), shared by the model tree, the drawing and the words beside them.
 * The joint is its conversation's (ADR-0235): read from it once it is open and kept with it on every change. Every change is worked by hand again once the typing settles, and an answer that comes back for an
 * older table than the newest is dropped. */
export function JointProvider({ apiBaseUrl, here = "fea", children }: { apiBaseUrl: string; here?: "cad" | "fea"; children: ReactNode }) {
  const [joint, setJointState] = useState<JointTable>(EMPTY_JOINT);
  const [stands, setStands] = useState<LoadStands | null>(null);
  const [title, setTitleState] = useState("");
  const [example, setExample] = useState(false); // the example was put in
  const [keep, setKeep] = useState(false); // kept once found in the conversation or changed
  const [revision, setRevision] = useState(0);
  const [answer, setAnswer] = useState<JointAnswer | null>(null);
  const [answered, setAnswered] = useState<JointTable | null>(null);
  const [working, setWorking] = useState(false);
  const [problem, setProblem] = useState("");
  const loaded = useRef(false);
  const { opened, keepValues, id: begun } = useConversation();
  const [ready, setReady] = useState(false);
  const [checked, setCheckedState] = useState<{ check: JointCheck; on: string } | null>(null);
  const setChecked = useCallback((check: JointCheck, on: JointTable) => { lastChecked = { check, on: JSON.stringify(on) }; setCheckedState(lastChecked);
    setWidth({ value: check.report.stated.width, units: on.units }); }, []);
  const [width, setWidth] = useState<CheckedWidth | null>(null);
  const [uncounted, setUncounted] = useState<Uncounted>(false);
  const [stated, setStated] = useState<StatedKept | null>(null);
  const [setInCad, setSetInCad] = useState<JointSetInCad | null>(null);
  const saidFromCad = useCallback(() => setSetInCad(null), []);

  const [unchangedOn, setUnchanged] = useState<JointTable | null>(null);

  useEffect(() => { // the conversation's joint, or an empty one in a new one
    if (!opened) return;
    const kept = keptJoint(opened.values);
    if (kept) { if (lastChecked?.on === JSON.stringify(kept.joint)) setCheckedState(lastChecked);
      setJointState(kept.joint); setStands(kept.stands ?? null); setTitleState(kept.title); setKeep(true); setWidth(kept.width ?? null); setUncounted(kept.uncounted ?? false); setStated(kept.stated ?? null);
      setExample(kept.example ?? !jointEmpty(kept.joint)); } // one kept before a joint could start empty started from the example
    setRevision((r) => r + 1);
    setReady(true);
    loaded.current = true;
  }, [opened]);
  // a talk before any value is stated is one about a joint too: it is kept with the empty one
  useEffect(() => { if (ready && (keep || begun)) keepValues({ title, joint, example, ...(width ? { width } : {}), ...(stands ? { stands } : {}), ...(uncounted ? { uncounted } : {}), ...(stated ? { stated } : {}) }, title); }, [joint, title, example, width, stands, uncounted, stated, ready, keep, begun, keepValues]);

  useEffect(() => {
    if (!loaded.current) return;
    if (jointEmpty(joint)) { setAnswer(null); setAnswered(null); setProblem(""); setWorking(false); return; } // nothing to work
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
    apiBaseUrl, here, joint, empty: jointEmpty(joint), opened: ready, title, revision, answer, working, problem, setChecked,
    checked: checked ? { check: checked.check, current: checked.on === JSON.stringify(joint) } : null,
    checkedWidth: width?.units === joint.units ? width.value : null,
    stale: answer !== null && answered !== joint,
    basis: [unchangedOn === joint ? unchangedSaid("joint") : null, example ? exampleJointSaid(joint) : null], setUnchanged,
    setTitle: (next) => { setTitleState(next); setKeep(true); },
    setValue: (path, v) => {
      if (path === "safety.factor" && v !== undefined) setUncounted((left) => (left === "both" ? "value" : left === "factor" ? false : left)); // stated here, it settles the one a message left out
      change((j) => withValue(j, path, v));
    },
    addStep: () => change(withStepAdded, true),
    removeStep: (index) => change((j) => withStepRemoved(j, index), true),
    addAdhesive: () => change(withAdhesiveAdded, true),
    removeAdhesive: (index) => change((j) => withAdhesiveRemoved(j, index), true),
    restart: () => { change(() => EXAMPLE_JOINT, true); setStands(null); setTitleState(""); setExample(true); setWidth(null); setUncounted(false); },
    uncounted, setUncounted, stated, setStated,
    replace: (next, on) => { change(() => next, true); if (on !== undefined) setStands(on); }, stands,
    setInCad, saidFromCad,
    applyFromCad: (next, text) => { change(() => next, true); setSetInCad({ text, before: joint }); },
  };
  return <JointContext.Provider value={value}>{children}</JointContext.Provider>;
}

export function useJoint(): JointContextValue {
  const found = useContext(JointContext);
  if (!found) throw new Error("useJoint outside a JointProvider");
  return found;
}
