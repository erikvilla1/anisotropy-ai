"use client";

import { useEffect, useRef } from "react";
import { hiddenReason } from "@/lib/enabled-tests";
import { plateTreeReady, tensionReady, workspaceValues } from "@/lib/tension-screen";
import { isActive } from "@/lib/studio-api";
import { PLATE_TEST, type StudioForm } from "@/lib/studio-form";
import { LIVE_DEBOUNCE_MS, liveKey, setupComplete, shouldSolveLive } from "@/lib/studio-live";
import type { PlateLists } from "@/lib/studio-plate";
import { isTow } from "@/lib/studio-tow";
import { remembered, RUN_BY_KEY } from "./local";
import type { CouponRun } from "./use-coupon-run";

/** Our kernel's answer kept current (ADR-0086): once the setup has every row it needs, each settled edit, on a panel or in the chat, asks for
 * a live solve after LIVE_DEBOUNCE_MS, the previous one aborted; a setup that loses a row drops the last answer, which no longer stands. Not
 * while a full run is going, and never for the fibre tow, which has no model, nor for a test the studio does not offer (ADR-0089). The page
 * computes nothing: it sends the rows. */
export function useLiveSolve(apiBaseUrl: string, form: StudioForm, plate: PlateLists, run: CouponRun, allTests: boolean, offersAll = allTests): void {
  const { solveLive, dropLive, cancelLive, liveFor, ranFor, living, job } = run;
  const running = isActive(job?.state);
  const asked = useRef<string | null>(null); // the rows last sent, answered or not: never sent twice in a row
  useEffect(() => {
    const tow = isTow(form);
    // the tension screen sends its own rows and the software chooses the rest (ADR-0090); a plate on the model tree sends its rows with
    // its lists, and the software chooses what its engineer is not asked for (ADR-0089 amendment 8)
    const treePlate = !allTests && offersAll && form.test === PLATE_TEST;
    const complete = treePlate ? plateTreeReady(form, plate) : offersAll ? setupComplete(form) : tensionReady(form);
    if (!complete || tow || hiddenReason(form, offersAll)) {
      if (liveFor !== null) dropLive();
      asked.current = null;
      return;
    }
    const rows = { ...form, filled_by: (form.filled_by ?? "").trim() || remembered(RUN_BY_KEY) }; // as the rail names the file when it solves
    const values = workspaceValues(rows, plate, allTests || (offersAll && !treePlate));
    const key = liveKey(values);
    if (living && asked.current !== null && asked.current !== key) { cancelLive(); asked.current = null; } // the answer on its way is for rows that no longer stand
    if (!shouldSolveLive({ api: Boolean(apiBaseUrl), complete, running, tow, key, sent: asked.current === key || (ranFor === key && job?.state === "done") ? key : liveFor })) return;
    const timer = window.setTimeout(() => { asked.current = key; void solveLive(values, key); }, LIVE_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [apiBaseUrl, allTests, offersAll, form, plate, running, job?.state, liveFor, ranFor, living, solveLive, dropLive, cancelLive]);
}
