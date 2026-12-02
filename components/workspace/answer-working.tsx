"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import { Sigma } from "lucide-react";
import type { ShownWorking } from "@/lib/model-working";

/** The typeset steps (ADR-0103) load when a working is first shown: the typesetter stays out of the workspace's first load. */
const WorkingSteps = dynamic(() => import("../studio/working-steps").then((module) => module.WorkingSteps), {
  ssr: false, loading: () => <p className="chat-note" role="status">Typesetting the working…</p>,
});

/** The working behind a wing's or a repair's answer (results plan, slice 6; ADR-0160): one tap under an answer that has one, or open when
 * the engineer asked for it. Every value and result is the report's, as `lib/model-working.ts` wrote the steps; this only shows them. */
export function AnswerWorking({ working, open }: { working?: ShownWorking; open: boolean }) {
  const [shown, setShown] = useState(open);
  if (!working) return null;
  return (
    <div className="chat-working-block" data-testid="chat-working" data-open={String(open || shown)}>
      {open ? null : (
        <button type="button" className="studio-text-button chat-working-toggle" aria-expanded={shown} onClick={() => setShown(!shown)} data-testid="chat-working-toggle">
          <Sigma size={13} aria-hidden={true} /> {shown ? "Hide the working" : "Show the working"}
        </button>
      )}
      {open || shown ? (
        <>
          <p className="chat-note" data-testid="chat-working-where">{working.where}</p>
          <WorkingSteps chain={working} figures={6} />
          <p className="chat-note" data-testid="chat-working-note">{working.note}</p>
        </>
      ) : null}
    </div>
  );
}
