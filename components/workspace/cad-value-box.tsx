"use client";

import { useState } from "react";

/** A box for one value: typed and sent with Enter or on leaving it, put back with Escape. */
export function ValueBox({ id, label, value, unit, disabled, invalid, onCommit }: {
  id: string; label: string; value: string; unit: string; disabled: boolean; invalid?: boolean; onCommit(typed: string): Promise<string | null>;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const [refused, setRefused] = useState<string | null>(null);
  async function commit() {
    if (draft === null) return;
    const typed = draft.trim();
    if (!typed || typed === value) { setDraft(null); setRefused(null); return; }
    const why = await onCommit(typed);
    setRefused(why);
    if (!why) setDraft(null);
  }
  return (
    <>
      <div className="cad-size-input">
        <input id={id} data-testid={id} aria-label={label} aria-invalid={invalid || !!refused} value={draft ?? value} placeholder="–" disabled={disabled && draft === null}
          onChange={(e) => setDraft(e.target.value)} onBlur={() => void commit()}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void commit(); } if (e.key === "Escape") { setDraft(null); setRefused(null); } }} />
        <span className="cad-unit">{unit}</span>
      </div>
      {refused ? <span className="studio-field-error" role="alert" style={{ gridColumn: "1 / -1" }}>{refused}</span> : null}
    </>
  );
}
