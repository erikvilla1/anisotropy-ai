"use client";

import { useState, type ReactNode } from "react";
import { Check, Quote, X } from "lucide-react";
import { isPlateLoad, type UnreadLine } from "@/lib/proposals";
import type { SuggestionLines } from "@/lib/result-suggestion";

/** One value the model read, as the card shows it: the row, the value with the unit it goes in with, a note (how it was written when the
 * API converted it), and the words it came from. `blocked` says why it cannot go in as it stands, and leaves it unticked. */
export type ProposalLine = { id: string; label: string; value: string; unit: string; note?: string; quote: string; blocked?: string };

/** The model's reading of a message, for the engineer to confirm (ADR-0088): every value ticked by default except one that cannot go in,
 * the conditions it would turn on, a question when it asks one, what the source guard did not take, with why, and the words nothing
 * was proposed for (amendment 1). Nothing enters the problem until Apply; the card then keeps what was applied. */
export function ProposalCard({ lines, conditions, question, note, dropped, unread = [], onApply }: {
  lines: ProposalLine[];
  conditions: { id: string; title: string; quote: string }[];
  question: string | null;
  note?: string; // what applying it does besides its lines
  dropped: { key: string; reason: string }[];
  unread?: UnreadLine[];
  onApply: (ids: Set<string>) => void;
}) {
  const ids = [...lines.filter((l) => !l.blocked).map((l) => l.id), ...conditions.map((c) => `condition:${c.id}`)];
  const [ticked, setTicked] = useState<Set<string>>(() => new Set(ids));
  const [done, setDone] = useState<"applied" | "ignored" | null>(null);
  const toggle = (id: string) => setTicked((set) => { const next = new Set(set); if (next.has(id)) next.delete(id); else next.add(id); return next; });
  const row = (id: string, label: string, body: ReactNode, quote: string, blocked?: string) => (
    <li key={id} data-key={id} className={blocked ? "proposal-blocked" : undefined}>
      <label>
        <input type="checkbox" checked={ticked.has(id)} disabled={done !== null || !!blocked} onChange={() => toggle(id)} aria-label={`Take ${label}`} />
        <span className="proposal-what"><strong>{label}</strong> {body}</span>
      </label>
      <span className="proposal-quote"><Quote size={11} /> {quote}</span>
      {blocked ? <span className="chat-note">{blocked}</span> : null}
    </li>
  );
  return (
    <div className="proposal-card" data-testid="proposal-card" data-state={done ?? "open"}>
      <p className="chat-note">Read from your message. Nothing changes until you apply it; untick anything misread.</p>
      {lines.length || conditions.length ? (
        <ul className="proposal-lines">
          {lines.map((l) => row(l.id, l.label, <>
            <code>{l.value}{l.unit ? ` ${l.unit}` : ""}</code>{l.note ? <span className="proposal-written"> ({l.note})</span> : null}</>, l.quote, l.blocked))}
          {conditions.map((c) => row(`condition:${c.id}`, `Add a ${c.title.toLowerCase()}`, null, c.quote))}
        </ul>
      ) : null}
      {note ? <p className="chat-note" data-testid="proposal-note">{note}</p> : null}
      {question ? <p className="proposal-question" data-testid="proposal-question">{question}</p> : null}
      <UnreadList lines={unread} />
      {dropped.length ? (
        <details className="proposal-dropped" data-testid="proposal-dropped" open={dropped.some((d) => isPlateLoad(d.key))}>
          <summary>Not applied ({dropped.length})</summary>
          <ul>{dropped.map((d, i) => <li key={`${d.key}-${i}`}><strong>{d.key}</strong>: {d.reason}</li>)}</ul>
        </details>
      ) : null}
      {done ? (
        <p className="chat-note" data-testid="proposal-done">{done === "applied" ? `Applied ${ticked.size} of ${ids.length}.` : "Ignored; nothing changed."}</p>
      ) : lines.length || conditions.length ? (
        <div className="chat-chips">
          <button type="button" data-testid="proposal-apply" disabled={!ticked.size} onClick={() => { setDone("applied"); onApply(new Set(ticked)); }}>
            <Check size={14} /> Apply {ticked.size === ids.length ? "all" : `${ticked.size} of ${ids.length}`}
          </button>
          <button type="button" data-testid="proposal-ignore" onClick={() => setDone("ignored")}><X size={14} /> Ignore</button>
        </div>
      ) : null}
    </div>
  );
}

/** The words of a message nothing was proposed for, each with why (ADR-0088 amendment 1): the engineer's own words, the page's reason. */
export function UnreadList({ lines }: { lines: UnreadLine[] }) {
  if (!lines.length) return null;
  const row = (u: UnreadLine, i: number) => <li key={`${u.quote}-${i}`}><span className="proposal-quote"><Quote size={11} /> {u.quote}</span><span className="chat-note">{u.words}</span></li>;
  // a long problem may leave many: the first few stand open and the rest fold, counted, so none is lost (ADR-0144 amendment 33)
  const open = lines.length > UNREAD_OPEN + 1 ? UNREAD_OPEN : lines.length;
  return (
    <>
      <ul className="proposal-unread" data-testid="proposal-unread">{lines.slice(0, open).map(row)}</ul>
      {lines.length > open ? (
        <details className="chat-details" data-testid="proposal-unread-more"><summary>{lines.length - open} more not taken from your message</summary>
          <ul className="proposal-unread">{lines.slice(open).map(row)}</ul>
        </details>
      ) : null}
    </>
  );
}
const UNREAD_OPEN = 5;

/** Where a suggestion's card stands: offered, applied, ignored, or left because the setup changed since it was worked out. */
export type SuggestionStatus = "shown" | "applied" | "ignored" | "stale";

/** One change to try after a result (ADR-0152), as the chat's answers are shaped: the change as the heading, R before and after in one
 * bold line, the lowest margin's labels in one muted line, the rest under Details. Apply sets its rows on the model tree; Ignore leaves the
 * setup as it is. Nothing changes until Apply, and every number on it is the preview solves'. */
export function SuggestionCard({ lines, checked, status, onApply, onIgnore }: {
  /** what the result beside it checked, said under its margins (ADR-0099 amendment 23) */
  lines: SuggestionLines; checked: string | null; status: SuggestionStatus; onApply: () => void; onIgnore: () => void;
}) {
  return (
    <div className="proposal-card" data-testid="suggestion-card" data-state={status} data-applies={lines.applies}>
      <h4 data-testid="suggestion-title">{lines.heading}</h4>
      {lines.measure ? <p data-testid="suggestion-measure"><strong>{lines.measure}</strong></p> : null}
      {lines.labels ? <p className="chat-note" data-testid="suggestion-labels">{lines.labels}</p> : null}
      {lines.lines.map((line) => <p key={line} data-testid="suggestion-reason">{line}</p>)}
      {lines.measure && checked ? <p className="chat-note" data-testid="chat-checked">{checked}</p> : null}
      {lines.details.length ? (
        <details className="chat-details" data-testid="suggestion-details"><summary>Details</summary>
          <ul className="suggestion-details">{lines.details.map((line) => <li key={line}>{line}</li>)}</ul>
        </details>
      ) : null}
      {!lines.applies ? null : status === "shown" ? (
        <div className="chat-chips">
          <button type="button" data-testid="suggestion-apply" onClick={onApply}><Check size={14} /> Apply</button>
          <button type="button" data-testid="suggestion-ignore" onClick={onIgnore}><X size={14} /> Ignore</button>
        </div>
      ) : (
        <p className="chat-note" data-testid="suggestion-done">
          {status === "applied" ? "Applied. Run the analysis to confirm the new result."
            : status === "ignored" ? "Ignored; nothing changed."
            : "The setup changed since this was worked out, so nothing was applied. Ask “what should I change?” for the setup as it is now."}
        </p>
      )}
    </div>
  );
}
