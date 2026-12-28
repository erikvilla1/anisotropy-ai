"use client";

import { bondDesignView, improvedUnder, pushOf, readBondDesign, readImproved } from "@/lib/joint-design";
import { cardAnswers } from "@/lib/joint-card";
import { jointCasesView } from "@/lib/joint-cases";
import { jointCompareView } from "@/lib/joint-compare";
import { keepUnits } from "@/lib/number-format";
import { recordLines, type FactorRecord } from "@/lib/joint-record";
import type { StandsOn } from "@/lib/joint-stands";
import { unitText } from "@/lib/repair";
import { answersGiven, type KindFlow } from "@/lib/plan-kinds";
import type { JointQuestion } from "@/lib/joint-chat";
import { HELD_SAID, type JointReport } from "@/lib/joint";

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
  const joint = flow.own?.joint ?? flow.worked?.joint, lines: string[] = [], varied: NonNullable<StandsOn["varied"]> = [], need: NonNullable<StandsOn["need"]> = [], on: StandsOn = { joints: [joint], varied, need };
  for (const a of given) {
    if (a.compared) varied.push(a.compared.comparison);
    if (a.cased) { on.joints.push(...a.cased.found.cases.map((c) => c.joint)); if (a.cased.found.against) varied.push(a.cased.found.against); }
  }
  for (const s of flow.plan.steps) {
    const design = s.tool === "design" ? readBondDesign(s.change) : null, improved = s.tool === "improve" ? readImproved(s.change) : null;
    if (design) {
      views.push(bondDesignView(design, report, flow.uncounted, pushOf(report)));
      if (design.need && !design.need.stated) need.push({ load: design.need.load, unit: unitText(design.units.force), push: (joint?.applied?.load ?? 0) < 0, shear: (design.need.kind ?? report.loading) === "shear" });
      on.tried ||= design.options.some((o) => o.name); // one material by name has values of its own too
    }
    if (improved) lines.push(...improvedUnder(improved, flow.uncounted));
  }
  if (!given.length && !views.length && !lines.length) return null;
  const words = [...views.flatMap((v) => [v.lead, v.second ?? "", ...v.rest]), ...lines, ...given.flatMap((a) => [a.heading ?? "", ...a.more])].join(" ");
  return { words, counted: report.safety?.factor ?? null, on: { ...on, together: HELD_SAID.test(words) } };
}
/** The reply to a message worked in several plans, one record under all of them: what each says and each joint it was worked on, with the factor of the last. */
export function flowsWords(flows: readonly KindFlow[]): Reply | null {
  const all = flows.map(flowWords).filter((reply) => reply !== null), last = all.at(-1);
  if (!last || all.length === 1) return last ?? null;
  return { words: all.map((r) => r.words).join(" "), counted: last.counted, on: { joints: all.flatMap((r) => r.on.joints), varied: all.flatMap((r) => r.on.varied ?? []), need: all.flatMap((r) => r.on.need ?? []),
    tried: all.some((r) => r.on.tried), together: all.some((r) => r.on.together) } };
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
