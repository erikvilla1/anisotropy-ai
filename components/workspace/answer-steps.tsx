"use client";

import { Check, Crosshair, X } from "lucide-react";
import { keepUnits } from "@/lib/number-format";
import { showModel } from "@/lib/work-view";

/** What the page did to find an answer about the model, one ticked line a step, as the approved mockup shows it (results plan, slice 5;
 * ADR-0159). The steps are the page's own: what it read, what it found, and that it marked it. */
export function AnswerSteps({ steps }: { steps?: string[] }) {
  return steps?.length ? (
    <ul className="chat-steps" data-testid="chat-steps">{steps.map((step) => <li key={step}><Check size={13} aria-hidden={true} /> {step}</li>)}</ul>
  ) : null;
}

/** An answer's heading, its leading value set large as the approved mockup shows "41.8 MPa" (ADR-0159), for an answer that marks the
 * model; the words are the heading's own, unchanged. */
export function Figured({ heading, large }: { heading: string; large: boolean }) {
  const found = large ? /^(\d[\d,.]*\s(?:MPa|GPa|kPa|psi|ksi|mm|in|N\/mm|lbf\/in|kg|lb|°))(,?)\s(.+)$/.exec(heading) : null;
  return found ? <><span className="chat-figure">{found[1]}</span>{found[2]} {keepUnits(found[3])}</> : <>{keepUnits(heading)}</>;
}

/** An answer's two taps (ADR-0159): the part it names shown on the model again, and its one next step. */
export function AnswerTaps({ marked, suggest, onShow, onSuggest }: { marked: boolean; suggest?: { label: string }; onShow(): void; onSuggest(): void }) {
  if (!marked && !suggest) return null;
  return (
    <div className="chat-actions chat-answer-actions">
      {marked ? <button type="button" className="studio-text-button" onClick={() => { showModel(); onShow(); }} data-testid="chat-show-mark"><Crosshair size={13} aria-hidden={true} /> Show me on the model</button> : null}
      {suggest ? <button type="button" className="chat-suggest" onClick={onSuggest} data-testid="chat-suggest">{suggest.label}</button> : null}
    </div>
  );
}

/** The part picked on the model that the chat is about, over the message box, and the tap that clears it (ADR-0159). */
export function ChatSubject({ subject, whole, onClear }: { subject: { key: string; title: string } | null; whole: string; onClear(): void }) {
  if (!subject) return null;
  return (
    <p className="chat-subject" data-testid="chat-subject" data-part={subject.key}>
      <Crosshair size={13} aria-hidden={true} /> <span>About: {subject.title}</span>
      <button type="button" className="icon-button" onClick={onClear} title={`Ask about ${whole} again`} data-testid="chat-subject-clear">
        <X size={13} aria-hidden={true} /><span className="sr-only">Stop asking about {subject.title}</span></button>
    </p>
  );
}
