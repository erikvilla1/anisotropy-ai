"use client";

import { standsOn } from "@/lib/joint-stands";
import { useCallback, useEffect, useState } from "react";
import { analyzeJoint, partAsJoint, StudioError } from "@/lib/studio-api";
import { adhesiveLine, bentReport, adhesiveName, jointLead, jointIs, safetyLines, notAStrength, type JointAnswer } from "@/lib/joint";
import { usePart } from "./part-context";

/** Two walls bonded along a lap, worked by hand as the joint they are (ADR-0206 amendment 21): the server states the model as the
 * joint's table, and the joint's own hand calculation answers it. Nothing here states a value. */
export type JointWork = {
  /** the setup bonds walls and is held and loaded; the server decides whether it is a joint */ offered: boolean;
  busy: boolean;
  answer: JointAnswer | null;
  /** why nothing was worked, a sentence each */ said: string[];
  /** what the setup holds that the joint's table does not */ leftOut: string[];
  /** the setup changed since the joint was worked */ stale: boolean;
  work(): Promise<boolean>;
};

const NOT_NOW = "The joint's hand calculation could not be reached. Try again.";

export function useJointWork(): JointWork {
  const { apiBaseUrl, map, setup } = usePart();
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<JointAnswer | null>(null);
  const [said, setSaid] = useState<string[]>([]);
  const [leftOut, setLeftOut] = useState<string[]>([]);
  const [workedOn, setWorkedOn] = useState<string | null>(null);
  useEffect(() => { setAnswer(null); setSaid([]); setLeftOut([]); setWorkedOn(null); }, [map]); // another part: its own joint
  const bonds = Array.isArray(setup.connections) && setup.connections.length > 0;
  const offered = Boolean(map && bonds && setup.supports.length > 0 && setup.loads.length > 0);
  const work = useCallback(async (): Promise<boolean> => {
    if (!map || !apiBaseUrl) return false;
    setBusy(true); setSaid([]);
    const stated = JSON.stringify(setup);
    try {
      const joint = await partAsJoint(apiBaseUrl, map, setup);
      setLeftOut(joint.left_out);
      if (joint.state !== "joint" || !joint.values) {
        setSaid(joint.state === "no joint" ? joint.reasons : joint.problems.length ? joint.problems : [NOT_NOW]);
        return false;
      }
      setAnswer(await analyzeJoint(apiBaseUrl, { joint: joint.values }));
      setWorkedOn(stated);
      return true;
    } catch (error) {
      setSaid([error instanceof StudioError ? error.message : NOT_NOW]);
      return false;
    } finally {
      setBusy(false);
    }
  }, [apiBaseUrl, map, setup]);
  return { offered, busy, answer, said, leftOut, stale: workedOn !== null && workedOn !== JSON.stringify(setup), work };
}

/** The offer under the part's answer: one line and its button, and what stopped it in the server's own sentences. */
export function JointOffer({ joint, onWorked }: { joint: JointWork; onWorked: () => void }) {
  if (!joint.offered && !joint.answer) return null;
  return (
    <div className="part-plate-offer" data-testid="part-joint-offer">
      <p className="cv-answer-note">
        This part has walls bonded to each other.{" "}
        <button type="button" className="studio-text-button" disabled={joint.busy} data-testid="part-joint-work"
          onClick={() => { void joint.work().then((worked) => { if (worked) onWorked(); }); }}>
          {joint.busy ? "Working…" : joint.answer ? "Work the bond by hand again" : "Work the bond by hand too"}</button>
      </p>
      {joint.said.map((line) => <p key={line} className="cv-answer-note studio-alert" role="status" data-testid="part-joint-said">{line}</p>)}
    </div>
  );
}

/** The joint's hand calculation of the lap, in the details over the model, in the joint page's own sentences. */
export function JointWorked({ joint }: { joint: JointWork }) {
  if (!joint.answer) return null;
  const { report } = joint.answer;
  const limits = report.adhesives.some((a) => a.at_limit !== null);
  return (
    <section className="studio-panel" data-testid="part-joint-worked">
      <p className="cv-eyebrow">Bonded joint · the same lap, its adherends, adhesive and load, by hand</p>
      {joint.stale ? <p className="studio-alert" role="status">The setup changed since this was worked: these numbers are for the setup as it was.</p> : null}
      <h3 data-testid="part-joint-headline">{jointLead(report)}</h3>
      <p className="cv-answer-note" data-testid="part-joint-factor">{[...safetyLines(report), standsOn({ joints: [joint.answer.joint] }, report.safety?.factor ?? null, true)].join(" ")}</p>
      {report.adhesives.map((a, i) => (
        <p key={i} className="cv-answer-note" data-testid="part-joint-line">{report.adhesives.length > 1 ? `${adhesiveName(a, i)}: ` : ""}{adhesiveLine(a, report)}.</p>
      ))}
      {limits ? <p className="cv-answer-note">{notAStrength(bentReport(report))}</p> : null}
      <p className="studio-muted">{jointIs(report)}</p>
      {joint.leftOut.length ? <p className="studio-muted" data-testid="part-joint-left-out">Not carried to the hand calculation: {joint.leftOut.join("; ")}.</p> : null}
    </section>
  );
}
