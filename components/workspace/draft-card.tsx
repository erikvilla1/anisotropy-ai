"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowRight } from "lucide-react";
import type { Draft } from "@/lib/draft";
import { putHandoff } from "@/lib/handoff";
import { inThisView } from "@/lib/work-view";
import { tabStorage } from "@/components/studio/project-context";
import { RunLists } from "@/components/studio/run-lists";
import { CHECK_YOUR_MESSAGE } from "@/lib/plan-steps";

/** A first draft's plan as the CAD assistant shows it (ADR-0163): the template, each size the sentence gave as the change it makes, and
 * the words FEA is given once the part is applied; then what the part holds that the sentence did not say and what the draft leaves out (ADR-0251). */
export function DraftLines({ draft }: { draft: Draft }) {
  return (
    <>
      <ul className="chat-lines" data-testid="cad-draft-lines">{draft.lines.map((line) => <li key={line}>{line}</li>)}</ul>
      {draft.lists ? <div className="draft-lists"><RunLists said={draft.lists} /></div> : null}
      <p className="chat-note" data-testid="plan-check-message">{CHECK_YOUR_MESSAGE}</p>
      <p>{draft.changes.length ? "The changes are shown over the part. Apply them, and FEA gets the part next." : "The template's sizes stand as they are."}</p>
    </>
  );
}

/** The part goes to FEA with the draft's words, in the view the engineer is in, where its assistant plans the plies, supports, loads and the run for a second approval. */
export function toFea(draft: Draft, href: string, push: (href: string) => void): void {
  if (draft.words) putHandoff(tabStorage(), { prompt: draft.words });
  push(inThisView(href, window.location.search));
}

/** The words of the next step once the shape is applied, and its button. */
export function DraftNext({ draft, onGo }: { draft: Draft; onGo(): void }) {
  return (
    <>
      <p>{draft.words ? <>Next, in FEA: “{draft.words}”.</> : "Next, FEA gives the part its plies, supports and loads."}</p>
      <div className="chat-chips">
        <button type="button" data-testid="cad-draft-fea" onClick={onGo}><ArrowRight size={14} aria-hidden="true" /> Continue in FEA</button>
      </div>
    </>
  );
}

/** What a CAD page's part holds that a draft needs: the part as read, the changes shown and who asked for them, the last word on an apply,
 * and staging. Each CAD page's context has these. */
type DraftCad<P> = {
  shape: unknown; reading: boolean; problem: string | null; busy: boolean;
  pending: { from: "you" | "assistant"; said: string | null }[];
  note: { tone: "done" | "problem" } | null;
  stage(changes: never[], from: "assistant", said: string): Promise<{ ok: true; preview: P } | { ok: false; reasons: string[] }>;
};

/** A first draft on a CAD page (ADR-0163): `begin` takes the draft; once the part is read (and `ready`, a template started) its changes
 * are staged over the part as the assistant's, said with `on.shown`, or refused with `on.refused`; a draft with no change says the
 * template stands (`on.asIs`). Its changes applied, by the chat or the part's card, are the first approval: `on.applied` sends the part on
 * to FEA. Put away, the draft is done with. */
export function useDraft<P>(cad: DraftCad<P>, ready: boolean, on: { shown(preview: P): void; refused(reasons: string[]): void; problem(words: string): void;
  asIs(draft: Draft): void; applied(draft: Draft): void }) {
  const drafted = useRef<Draft | null>(null);
  const toStage = useRef<Draft | null>(null);
  const staging = useRef(false);
  const [begun, setBegun] = useState(0);
  const latest = useRef({ cad, on });
  latest.current = { cad, on };

  useEffect(() => {
    const draft = toStage.current;
    if (!draft || !ready || cad.reading || (!cad.shape && cad.problem === null)) return;
    toStage.current = null;
    const { on: said } = latest.current;
    if (!cad.shape) { drafted.current = null; said.problem(cad.problem ?? ""); return; }
    if (!draft.changes.length) { said.asIs(draft); return; }
    staging.current = true;
    void latest.current.cad.stage(draft.changes as never[], "assistant", draft.ask).then((out) => {
      staging.current = false;
      if (out.ok) latest.current.on.shown(out.preview);
      else { drafted.current = null; latest.current.on.refused(out.reasons); }
    });
  }, [begun, ready, cad.reading, cad.shape, cad.problem]);

  useEffect(() => {
    const draft = drafted.current;
    if (!draft || toStage.current || staging.current || cad.busy || !draft.changes.length) return;
    if (cad.pending.some((p) => p.from === "assistant" && p.said === draft.ask)) return;
    drafted.current = null;
    if (cad.note?.tone === "done") latest.current.on.applied(draft);
  }, [cad.pending, cad.note, cad.busy]);

  return useCallback((draft: Draft) => { drafted.current = draft; toStage.current = draft; setBegun((n) => n + 1); }, []);
}
