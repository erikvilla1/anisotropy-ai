"use client";

import type { ReactNode } from "react";

/** The tools over the model at its top left (ADR-0227 amendment 2): groups of short buttons, each group one choice, as the mockup the
 * founder chose for the chat-first workspace draws them. */
export function StageTools({ children, testId }: { children: ReactNode; testId?: string }) {
  return <div className="st-tools" data-testid={testId}>{children}</div>;
}

/** One choice of several: the one shown is lit. `title` is what a short label stands for. */
export function ToolGroup<T extends string>({ label, items, value, onPick, testId }: {
  label: string; items: { id: T; label: string; title?: string; disabled?: boolean; testId?: string }[]; value: T | null; onPick: (id: T) => void; testId?: string;
}) {
  return (
    <div className="st-group" role="group" aria-label={label} data-testid={testId}>
      {items.map((item) => (
        <button key={item.id} type="button" aria-pressed={item.id === value} title={item.title} disabled={item.disabled} data-pick={item.id} data-testid={item.testId} onClick={() => onPick(item.id)}>{item.label}</button>
      ))}
    </div>
  );
}

/** Things each shown or not, in one group. */
export function ToolToggles({ label, items }: { label: string; items: { id: string; label: string; on: boolean; onToggle: () => void; title?: string; testId?: string }[] }) {
  return (
    <div className="st-group" role="group" aria-label={label}>
      {items.map((item) => <button key={item.id} type="button" aria-pressed={item.on} title={item.title} data-testid={item.testId} onClick={item.onToggle}>{item.label}</button>)}
    </div>
  );
}

/** Where a model is looked at from, `n` counting the times it was asked, so the same choice frames the model again. */
export type Look<View extends string = "home" | "top"> = { view: View; n: number };

/** The camera's buttons of a drawing that is only looked at: from its corner, or straight from above. */
export function LookFrom({ setLook }: { setLook: (next: (look: Look) => Look) => void }) {
  return <ToolGroup label="Look from" value={null} onPick={(view: Look["view"]) => setLook((l) => ({ view, n: l.n + 1 }))} items={[{ id: "home", label: "Iso", title: "The whole part" }, { id: "top", label: "Top", title: "Straight from above" }]} />;
}

/** How the model is moved, at the foot of its area. */
export const StageHint = ({ children = "Drag to turn, scroll to zoom" }: { children?: ReactNode }) => <p className="st-hint">{children}</p>;
