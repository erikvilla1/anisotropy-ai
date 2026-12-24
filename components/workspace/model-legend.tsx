"use client";

import type { ReactNode } from "react";
import { BANDS } from "@/lib/part-field";

/** The bands' own colours, highest first, and the number at each band's edge: the twelve every model shares, or a coupon's own. */
export function BandScale({ ticks, colors = BANDS, topTestId }: { ticks: readonly string[]; /** lowest first */ colors?: readonly string[]; topTestId?: string }) {
  return (
    <div className="part-field-legend-b">
      <div className="part-field-legend-sw" aria-hidden="true">{[...colors].reverse().map((c, i) => <i key={i} style={{ background: c }} />)}</div>
      <div className="part-field-legend-v">{ticks.map((t, i) => <span key={i} style={{ top: i * 12 - 6 }} data-testid={i === 0 ? topTestId : undefined}>{t}</span>)}</div>
    </div>
  );
}

/** The scale beside a model (ADR-0063 amendment 6): twelve even bands from the lowest value drawn to the highest, a number at every band's
 * edge, highest first, in the colours the model draws. `from` is the load and what worked the values; `notes` what the colours are of. */
export function ModelLegend({ title, from, ticks, notes, testId, children }: { title: string; from?: string; ticks: readonly string[] | null; notes: readonly string[]; testId?: string; children?: ReactNode }) {
  return (
    <div className="st-key" data-testid={testId}>
      <div className="part-field-legend-t">{title}</div>
      {from ? <div className="part-field-legend-from">{from}</div> : null}
      {ticks ? <BandScale ticks={ticks} /> : null}
      {notes.length ? <div className="part-field-legend-n"><span>{notes.join(" ")}</span></div> : null}
      {children}
    </div>
  );
}
