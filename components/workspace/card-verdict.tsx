import type { CardVerdict } from "@/lib/wing";

/** The verdict on the project card (results plan, slice 2): one sentence under the project's stages with a dot for its tone and its
 * one number set apart, as `wingVerdict` or `repairVerdict` words it from the engine's report. While a change is being worked, it
 * says the verdict is for the last one; on a page that works nothing until it is asked (`asks`), it says so instead. */
export function CardVerdictLine({ verdict, stale, asks = false }: { verdict: CardVerdict; stale: boolean; asks?: boolean }) {
  return (
    <p className="cv-card-verdict" data-testid="card-verdict" data-tone={verdict.tone} data-stale={stale ? "true" : "false"}>
      <span className="cv-card-verdict-dot" aria-hidden="true" />
      <span><span className="cv-card-verdict-lead">{verdict.lead}</span> {verdict.text}{verdict.value ? <span className="cv-card-verdict-value">{verdict.value}</span> : null}{verdict.after}
        {stale ? <span className="cv-card-verdict-note">{asks ? " From before your last change: ask to work it again." : " Updating for your last change."}</span> : null}</span>
    </p>
  );
}
