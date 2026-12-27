"use client";

import { useEffect, useState } from "react";
import type { RepairHeld } from "@/lib/repair-chat";
import { runFactorLine, safetyAsked } from "@/lib/repair-factor";
import { factorLine, NO_FACTOR, statedFactors, type FactorSaid } from "@/lib/repair-safety";
import { heldWithSafety } from "@/lib/studio-api";
import { keepUnits } from "@/lib/number-format";
import { useRepair } from "./repair-context";

/** The line on the factor of safety under a run's own card (ADR-0136 amendment 14): what the factor stated allows of the loads the card gives,
 * once the engine has worked it, and that it is not counted until then or where it cannot. `held` is what the page holds with this run in it,
 * null where the page holds none or its repair has changed since: a line worked before the change stays, for it is of this run. */
export function useRunFactor(factor: FactorSaid, held: RepairHeld | null, heading: string, lines: readonly string[]): string {
  const { apiBaseUrl } = useRepair();
  const run = JSON.stringify([factor ?? null, heading, lines]);
  const asked = held ? safetyAsked(held, factor) : null, ask = asked ? JSON.stringify(asked) : null;
  const [worked, setWorked] = useState<{ run: string; line: string } | null>(null);
  useEffect(() => {
    if (!held || !ask) return;
    let current = true;
    void heldWithSafety(apiBaseUrl, held, factor).then((counted) => { if (current) setWorked({ run, line: runFactorLine(factor, counted, heading, lines) }); });
    return () => { current = false; };
  }, [apiBaseUrl, ask, run]); // eslint-disable-line react-hooks/exhaustive-deps -- once for a run's loads and the factor, both in the keys
  return worked?.run === run ? worked.line : factorLine(factor);
}

/** The words under a run, "Not the repair's strength", with what the factor of safety allows of the loads the run gives. */
export function RunNote({ limit, factor, held, heading, lines }: { limit: string; factor: FactorSaid; held: RepairHeld | null; heading: string; lines: readonly string[] }) {
  const line = useRunFactor(factor, held, heading, lines);
  return <p className="chat-note">{keepUnits(limit.split(NO_FACTOR).join(line))}</p>;
}

/** What the page holds, for each question to be answered from it: at once where no factor of safety is counted, and with what the engine works
 * for the factor where one is, `then` called when it has. `said` is every message the person sent up to the answer. True while it waits. */
export function withFactorWorked(apiBaseUrl: string, held: RepairHeld, questions: readonly string[], said: readonly string[], then: (held: RepairHeld[]) => void): boolean {
  const factors = questions.map((question) => statedFactors(question, said));
  if (!apiBaseUrl || !factors.some((factor) => safetyAsked(held, factor))) { then(questions.map(() => held)); return false; }
  void Promise.all(factors.map((factor) => heldWithSafety(apiBaseUrl, held, factor))).then(then);
  return true;
}
