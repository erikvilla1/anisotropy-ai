"use client";

import { bondDesignView, improvedUnder, readBondDesign, readImproved } from "@/lib/joint-design";
import { cardAnswers } from "@/lib/joint-card";
import { jointCasesView } from "@/lib/joint-cases";
import { jointCompareView } from "@/lib/joint-compare";
import { keepUnits } from "@/lib/number-format";
import { recordLines, type FactorRecord } from "@/lib/joint-record";
import type { StandsOn } from "@/lib/joint-stands";
import { unitText } from "@/lib/repair";
import { answersGiven, type KindFlow } from "@/lib/plan-kinds";
import type { JointQuestion } from "@/lib/joint-chat";
import type { JointReport } from "@/lib/joint";

/** What a reply says, the factor it counts and the joints its numbers stand on. */
export type Reply = { words: string; counted: number | null; on: StandsOn };
/** All that a plan's answers say, so that its record names the factor of safety only where they do not. Null while there is nothing to stand under. */
export function flowWords(flow: KindFlow): Reply | null {
  const report: JointReport | null = flow.worked?.report ?? flow.own?.report ?? null;
  if (flow.stage !== "approved" || !report) return null;
  const given = answersGiven(flow).filter((a) => a.state !== "running"), views: { lead: string; second: string | null; rest: string[] }[] = [];
  const own = given.filter((a) => a.state === "done" && a.heading && !a.compared && !a.cased && !a.beside);
  views.push(...cardAnswers(own.map((a) => ({ kind: "answer", heading: a.heading!, lines: a.more, asks: a.asks as JointQuestion | undefined })), report, flow.uncounted));
  for (const a of given) { if (a.compared) views.push(jointCompareView(a.compared, flow.uncounted)); if (a.cased) views.push(jointCasesView(a.cased, flow.uncounted)); }
  const lines: string[] = [], on: StandsOn = { joints: [flow.own?.joint ?? flow.worked?.joint] };
  for (const a of given) {
    if (a.compared) on.varied = { name: a.compared.comparison.name, path: a.compared.comparison.path };
    if (a.cased) on.joints.push(...a.cased.found.cases.map((c) => c.joint));
  }
  for (const s of flow.plan.steps) {
    const design = s.tool === "design" ? readBondDesign(s.change) : null, improved = s.tool === "improve" ? readImproved(s.change) : null;
    if (design) {
      views.push(bondDesignView(design, report, flow.uncounted));
      if (design.need && !design.need.stated) on.need = { load: design.need.load, unit: unitText(design.units.force) };
      on.tried ||= new Set(design.options.map((o) => o.name).filter(Boolean)).size > 1;
    }
    if (improved) lines.push(...improvedUnder(improved, flow.uncounted));
  }
  if (!given.length && !views.length && !lines.length) return null;
  return { words: [...views.flatMap((v) => [v.lead, v.second ?? "", ...v.rest]), ...lines, ...given.flatMap((a) => [a.heading ?? "", ...a.more])].join(" "), counted: report.safety?.factor ?? null, on };
}

/** The record under a reply: which factor of safety it counts and what was stated and is not in it, each with the way to leave it out. */
export function FactorRecordShown({ record, counted, words, on, onLeaveOut }: Reply & { record: FactorRecord; /** none on a reply that is not the newest */ onLeaveOut?: (message: string) => void }) {
  const lines = recordLines(record, counted, words, on);
  return lines.length ? (
    <div className="ac-record" data-testid="joint-factor-record">
      {lines.map((line) => <p key={line.text}>{keepUnits(line.text)}{line.message !== null && onLeaveOut ? <> <button type="button" className="ac-link" onClick={() => onLeaveOut(line.message!)} data-testid="joint-leave-out">Leave it out</button></> : null}</p>)}
    </div>
  ) : null;
}
