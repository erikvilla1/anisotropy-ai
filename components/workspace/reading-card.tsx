"use client";

import { useState, type ReactNode } from "react";
import { ArrowUp, Check, CircleAlert, LoaderCircle } from "lucide-react";
import type { ReadingCardData, ReadingField, ReadingFlag } from "@/lib/reading";
import { PlatePicture } from "./plate-picture";

const MARK: Record<ReadingField["state"], string> = { read: "Read", assumed: "Assumed", check: "Check", missing: "Needed" };

/** A stated plate problem as the reader read it (ADR-0233), before anything is set up: one row a field, each line beside the words it was
 * read from, what is unsure marked and never filled in unseen, a pick where one settles it, the plate drawn with its 0° direction, and a
 * line to say what to change. Confirm waits while something needed is open. */
export function ReadingCard({ card, busy, problem, onPick, onSay, onConfirm, onWithout, picture, title = "Your problem as I read it",
  example = "0° is along the short side", confirming = "Setting it up…" }: {
  card: ReadingCardData;
  busy: false | "words" | "pick" | "confirm";
  problem: string | null;
  onPick: (key: string, value: string) => void;
  /** the engineer's own words on what to change; the statement is read again with them */
  onSay: (words: string) => void;
  onConfirm: () => void;
  /** the statement opened as it was before readings */
  onWithout: () => void;
  /** what is drawn over the fields in place of the plate, for a problem that is none (ADR-0254) */
  picture?: ReactNode;
  title?: string;
  /** something an engineer may say to change it, shown in the empty line */
  example?: string;
  confirming?: string;
}) {
  const [words, setWords] = useState("");
  const open = card.needs.length + card.cannot.length;
  const say = () => { if (words.trim() && !busy) onSay(words.trim()); };
  return (
    <section className="rd-card" data-testid="reading-card" data-ready={card.ready} aria-busy={!!busy} aria-label={title}>
      <header className="rd-head">
        <h2>{title}</h2>
        <p>{card.ready ? "Nothing is solved until you confirm." : `${open} ${open === 1 ? "thing is" : "things are"} open before it can be solved.`}</p>
      </header>
      <div className="rd-body" data-over={picture ? true : undefined}>
        {picture}
        {card.picture ? <PlatePicture picture={card.picture} /> : null}
        <dl className="rd-fields">
          {card.fields.map((field) => <FieldRow key={field.name} field={field} busy={!!busy} onPick={onPick} />)}
        </dl>
      </div>
      {card.cannot.length ? <ul className="rd-cannot" data-testid="reading-cannot">{card.cannot.map((line) => <li key={line}><CircleAlert size={14} aria-hidden="true" /> {line}</li>)}</ul> : null}
      {card.left.length ? <p className="rd-left" data-testid="reading-left">Not answered here: {card.left.join(", ")}.</p> : null}
      {problem ? <p className="studio-alert" data-testid="reading-problem">{problem}</p> : null}
      <footer className="rd-foot">
        <form onSubmit={(e) => { e.preventDefault(); say(); }}>
          <input aria-label="Say what to change" placeholder={`Say what to change, e.g. “${example}”`} maxLength={600} value={words} disabled={!!busy}
            onChange={(e) => setWords(e.target.value)} data-testid="reading-words" />
          <button type="submit" aria-label="Read it again with this" disabled={!words.trim() || !!busy}>{busy === "words" ? <LoaderCircle size={15} className="plan-spin" /> : <ArrowUp size={15} />}</button>
        </form>
        <button type="button" className="rd-without" data-testid="reading-without" disabled={!!busy} onClick={onWithout}>Open it without this</button>
        <button type="button" className="rd-confirm" data-testid="reading-confirm" disabled={!card.ready || !!busy || !!words.trim()} onClick={onConfirm}>
          {busy === "confirm" ? <><LoaderCircle size={15} className="plan-spin" /> {confirming}</> : <><Check size={15} /> Confirm and solve</>}
        </button>
      </footer>
    </section>
  );
}

function FieldRow({ field, busy, onPick }: { field: ReadingField; busy: boolean; onPick: (key: string, value: string) => void }) {
  return (
    <div className="rd-field" data-testid={`reading-${field.name}`} data-state={field.state}>
      <dt>{field.shown_as}{field.state === "read" ? null : <span className="rd-mark">{MARK[field.state]}</span>}</dt>
      <dd>
        {field.lines.length ? <ul className="rd-lines" data-inline={INLINE.has(field.name) || undefined}>
          {field.lines.map((line, i) => <li key={i} title={line.quote ? `“${line.quote}”` : undefined}>{line.text}</li>)}
        </ul> : null}
        {quotesOf(field).length ? <p className="rd-quote">{quotesOf(field).map((q) => `“${q}”`).join(" · ")}</p> : null}
        {field.flags.map((flag) => <Flag key={flag.code + flag.words} flag={flag} busy={busy} onPick={onPick} />)}
      </dd>
    </div>
  );
}

/** The fields whose lines are a value each, set side by side; the others read as sentences. */
const INLINE = new Set(["size", "material", "laminate", "damage", "taper", "patch", "glue"]);

/** The words a field was read from, each once. */
const quotesOf = (field: ReadingField): string[] => (field.name === "units" ? [] : [...new Set(field.lines.map((l) => l.quote).filter(Boolean))]);

function Flag({ flag, busy, onPick }: { flag: ReadingFlag; busy: boolean; onPick: (key: string, value: string) => void }) {
  return (
    <div className="rd-flag" data-state={flag.state} data-code={flag.code}>
      <p>{flag.words}</p>
      {flag.choice ? (
        <div className="rd-picks">
          {flag.choice.options.map((o) => <button type="button" key={o.value} disabled={busy} onClick={() => onPick(flag.choice!.key, o.value)}>{o.words}</button>)}
        </div>
      ) : null}
    </div>
  );
}
