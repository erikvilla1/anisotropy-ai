"use client";

import { useState } from "react";
import { CATEGORICAL, printed } from "@/lib/studio-colors";
import { useWidth } from "./card-plot";
import { axisTicks } from "./repair-drawings";

/** One place on the axis: its bars (a ply can have a tension and a compression), its short name under the axis and what is said of it when
 * it is pointed at. `strong` is the one the answer is of. */
export type Bar = { id: string; label: string; values: number[]; strong: boolean; said: string };

/** Bars from a line at zero, one place for each part of the model, in the band under it (ADR-0227 amendment 3): numbers the page also gives
 * in a table under Details, drawn. The place the answer is of is the brighter one; pointing at a place says its values. */
export function BandBars({ bars, under, says, link }: { bars: readonly Bar[]; /** the axis in words, at its right end */ under: string; /** the drawing in words, for a screen reader */ says: string;
  /** the place shared with the model (ADR-0227 amendment 4), by its id: the one the pointer is on here or there, and what a press picks */
  link?: { at: string | null; onAt: (id: string | null) => void; onPick: (id: string) => void } }) {
  const [own, setOwn] = useState<number | null>(null);
  const linked = link ? bars.findIndex((b) => b.id === link.at) : -1, at = link ? (linked < 0 ? null : linked) : own;
  const setAt = (i: number | null) => { if (!link) setOwn(i); else if (i !== at) link.onAt(i === null ? null : bars[i].id); };
  const [box, W] = useWidth();
  const H = 184, L = 52, R = 10, T = 12, B = 36;
  const all = bars.flatMap((b) => b.values), high = Math.max(0, ...all), low = Math.min(0, ...all), pad = (high - low || 1) * 0.08;
  const max = high + (high ? pad : 0) || 1, min = low - (low ? pad : 0);
  const Y = (v: number) => T + ((max - v) / (max - min)) * (H - T - B);
  const step = (W - L - R) / bars.length, wide = Math.min(34, Math.max(2, step - Math.min(10, step * 0.3)));
  const every = Math.ceil(34 / step); // the places named, so no name is written over the next
  const shown = at === null ? null : bars[at];
  return (
    <div className="ac-plot" ref={box}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={says}
        onPointerMove={(e) => { const i = Math.floor((e.clientX - e.currentTarget.getBoundingClientRect().left - L) / step); setAt(i >= 0 && i < bars.length ? i : null); }} onPointerLeave={() => setAt(null)} style={link ? { cursor: "pointer" } : undefined}
        onClick={link ? () => { if (at !== null) link.onPick(bars[at].id); } : undefined}>
        {axisTicks(min, max).map((t) => (
          <g key={t}><line x1={L} x2={W - R} y1={Y(t)} y2={Y(t)} className={t === 0 ? "ac-zero" : "ac-grid"} /><text x={L - 7} y={Y(t) + 4} textAnchor="end">{printed(t)}</text></g>
        ))}
        {bars.map((b, i) => (
          <g key={b.id} data-bar={b.id} data-governs={b.strong}>
            {b.values.map((v, k) => <rect key={k} x={L + step * i + (step - wide) / 2} width={wide} y={Math.min(Y(v), Y(0))} height={Math.max(1, Math.abs(Y(v) - Y(0)))} rx={1.5}
              fill={CATEGORICAL[0]} opacity={b.strong || at === i ? 1 : 0.55} />)}
            {i % every === 0 ? <text x={L + step * (i + 0.5)} y={H - B + 16} textAnchor="middle" className={b.strong ? "ac-strong" : undefined}>{b.label}</text> : null}
          </g>
        ))}
        <text x={W - R} y={H - 4} textAnchor="end">{under}</text>
      </svg>
      <p className="ac-key" data-single>{shown ? <span className="ac-readout">{shown.said}</span> : null}</p>
    </div>
  );
}
