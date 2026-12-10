"use client";

import { useCallback, useEffect, useState } from "react";
import { checkSetup, partAsPlate, startSolve, StudioError } from "@/lib/studio-api";
import { JobResults } from "@/components/studio/studio-viewer";
import { CanvasSlotsProvider } from "./canvas-slots";
import { usePart } from "./part-context";

/** A flat panel on the one model solved by the plate engine (ADR-0206 amendment 13): the server states the model as the plate's
 * values, the plate's own check reads them, and its run is started as the plate page starts one. Nothing here states a value. */
export type PlateRun = {
  /** the model may be a plate: one flat wall with a layup, a support and a load; the server decides */ offered: boolean;
  busy: boolean;
  /** the run started, by its id */ job: string | null;
  /** why nothing was started, a sentence each */ said: string[];
  /** what the setup holds that a plate's values do not */ leftOut: string[];
  /** the setup changed since the run was started */ stale: boolean;
  run(): Promise<boolean>;
};

const NOT_NOW = "The plate engine could not be reached. Try again.";

export function usePlateRun(): PlateRun {
  const { apiBaseUrl, map, setup } = usePart();
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState<string | null>(null);
  const [said, setSaid] = useState<string[]>([]);
  const [leftOut, setLeftOut] = useState<string[]>([]);
  const [ranOn, setRanOn] = useState<string | null>(null);
  useEffect(() => { setJob(null); setSaid([]); setLeftOut([]); setRanOn(null); }, [map]); // another part: its own run
  const offered = Boolean(map && map.walls.length === 1 && map.walls[0].shape.is === "flat" && setup.regions.length === 1
    && setup.supports.length > 0 && setup.loads.length > 0);
  const run = useCallback(async (): Promise<boolean> => {
    if (!map || !apiBaseUrl) return false;
    setBusy(true); setSaid([]);
    const stated = JSON.stringify(setup);
    try {
      const plate = await partAsPlate(apiBaseUrl, map, setup);
      setLeftOut(plate.left_out);
      if (plate.state !== "plate" || !plate.values) {
        setSaid(plate.state === "no plate" ? plate.reasons : plate.problems.length ? plate.problems : [NOT_NOW]);
        return false;
      }
      const checked = await checkSetup(apiBaseUrl, plate.values);
      if (checked.state !== "ready") {
        setSaid(checked.checklist.problems.length ? checked.checklist.problems : ["The plate engine does not take this panel as it is set up."]);
        return false;
      }
      const started = await startSolve(apiBaseUrl, plate.values, "studio", checked.checklist.coupon_exists);
      setJob(started.job_id); setRanOn(stated);
      return true;
    } catch (error) {
      setSaid([error instanceof StudioError ? error.message : NOT_NOW]);
      return false;
    } finally {
      setBusy(false);
    }
  }, [apiBaseUrl, map, setup]);
  return { offered, busy, job, said, leftOut, stale: ranOn !== null && ranOn !== JSON.stringify(setup), run };
}

/** The offer under the part's answer: one line and its button, and what stopped it in the server's own sentences. */
export function PlateOffer({ plate, onStarted }: { plate: PlateRun; onStarted: () => void }) {
  if (!plate.offered && !plate.job) return null;
  return (
    <div className="part-plate-offer" data-testid="part-plate-offer">
      <p className="cv-answer-note">
        This part is one flat panel.{" "}
        <button type="button" className="studio-text-button" disabled={plate.busy} data-testid="part-plate-run"
          onClick={() => { void plate.run().then((started) => { if (started) onStarted(); }); }}>
          {plate.busy ? "Starting…" : plate.job ? "Solve it as a plate again" : "Solve it as a plate too"}</button>
      </p>
      {plate.said.map((line) => <p key={line} className="cv-answer-note studio-alert" role="status" data-testid="part-plate-said">{line}</p>)}
    </div>
  );
}

/** The plate engine's own results of the panel, in the details over the model, as the plate page shows a run. */
export function PlateResults({ plate }: { plate: PlateRun }) {
  const { apiBaseUrl } = usePart();
  if (!plate.job) return null;
  return (
    <section className="studio-panel" data-testid="part-plate-results">
      <p className="cv-eyebrow">Plate engine · the same panel, its layup, supports and loads</p>
      {plate.stale ? <p className="studio-alert" role="status">The setup changed since this run: these numbers are for the setup as it was.</p> : null}
      {plate.leftOut.length ? <p className="studio-muted" data-testid="part-plate-left-out">Not carried to the plate: {plate.leftOut.join("; ")}.</p> : null}
      {/* no shell here: the run's own results draw where they stand, and the part's answer card stays the part's */}
      <CanvasSlotsProvider value={null}><JobResults apiBaseUrl={apiBaseUrl} jobId={plate.job} showFiles={false} /></CanvasSlotsProvider>
    </section>
  );
}
