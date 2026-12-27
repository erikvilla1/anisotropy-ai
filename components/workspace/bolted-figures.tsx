"use client";

/** The graphs of a bolted joint's answer (ADR-0236): the load on each bolt, a bar a row, and the load for each way of failing. Every number is
 * the engine's; the bars start at zero and the one the answer is of is the brighter. */

import { useState } from "react";
import { boltBars, modeBars, type BoltedReport } from "@/lib/bolted";
import { shown, unitText } from "@/lib/repair";
import { CATEGORICAL } from "@/lib/studio-colors";
import { useWidth } from "./card-plot";
import { axisTicks } from "./repair-drawings";

const bar = (x: number, y: number, w: number, h: number): string => { const r = Math.min(4, w / 2, h); return `M${x} ${y + h}V${y + r}q0 ${-r} ${r} ${-r}H${x + w - r}q${r} 0 ${r} ${r}V${y + h}Z`; };

/** The load on each bolt by row: the half-joint method's value is a line across each bar where the engine gives one. */
export function BoltLoads({ report }: { report: BoltedReport }) {
  const [at, setAt] = useState<number | null>(null);
  const [box, W] = useWidth();
  const { bars, unit, other } = boltBars(report), under = other !== null, H = under ? 226 : 208, L = 46, R = 10, T = 22, B = under ? 54 : 36; // beside the other method's line a value stands under its row, where it can be read as nothing but the bar's
  const max = Math.max(...bars.flatMap((b) => [b.value, b.other ?? 0])) * 1.06, Y = (v: number) => T + (1 - v / max) * (H - T - B);
  const step = (W - L - R) / bars.length, wide = Math.min(24, step * 0.6), every = Math.ceil(26 / step), named = step > 46;
  const pointed = at === null ? null : bars[at];
  return (
    <div className="ac-plot" ref={box}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" data-testid="bolt-loads" aria-label={`The load on each bolt, in ${unit}. ${bars.map((b) => b.said).join(". ")}.`}
        onPointerMove={(e) => { const i = Math.floor((e.clientX - e.currentTarget.getBoundingClientRect().left - L) / step); setAt(i >= 0 && i < bars.length ? i : null); }} onPointerLeave={() => setAt(null)}>
        {axisTicks(0, max).map((t) => <g key={t}><line x1={L} x2={W - R} y1={Y(t)} y2={Y(t)} className={t === 0 ? "ac-zero" : "ac-grid"} /><text x={L - 7} y={Y(t) + 4} textAnchor="end">{shown(t, 3)}</text></g>)}
        {bars.map((b, i) => {
          const mid = L + step * (i + 0.5);
          return (
            <g key={b.row} data-row={b.row} data-strong={b.strong}>
              <path d={bar(mid - wide / 2, Y(b.value), wide, Math.max(1, Y(0) - Y(b.value)))} fill={CATEGORICAL[0]} opacity={b.strong || at === i ? 1 : 0.55} />
              {b.other === null ? null : <line x1={mid - wide / 2 - 5} x2={mid + wide / 2 + 5} y1={Y(b.other)} y2={Y(b.other)} className="bd-other" />}
              {named || b.strong ? <text x={mid} y={under ? H - B + 33 : Y(b.value) - 6} textAnchor="middle" className={b.strong ? "ac-strong" : undefined}>{shown(b.value)}</text> : null}
              {i % every === 0 ? <text x={mid} y={H - B + 16} textAnchor="middle" className={b.strong ? "ac-strong" : undefined}>{b.row}</text> : null}
            </g>
          );
        })}
        <text x={W - R} y={H - 4} textAnchor="end">{report.kind === "patch" ? "row, from the patch's edge" : "row, from the end the load comes in at"}</text>
      </svg>
      <p className="ac-key" data-testid="bolt-loads-key">
        {other ? <><span><i className="bd-swatch" />{report.stiffness?.method === "half_joint" ? "The half-joint method" : "Each bolt a spring in the whole joint"}</span><span><i className="bd-other-key" />{other}</span></> : null}
        {pointed ? <span className="ac-readout">{pointed.said}</span> : null}
      </p>
    </div>
  );
}

/** Words on as many lines as they need at this width: the figure's own text does not wrap, and "Shear-out behind the holes in the plate the load comes in through, row 1" is wider than a phone. */
const onLines = (words: string, W: number): string[] => words.split(" ").reduce<string[]>((lines, word) => { const last = lines.at(-1); return last !== undefined && `${last} ${word}`.length * 6.2 <= W ? [...lines.slice(0, -1), `${last} ${word}`] : [...lines, word]; }, []);

/** The load each way of failing needs, the lowest first, with the load stated held against them. */
export function FailureLoads({ report }: { report: BoltedReport }) {
  const [box, W] = useWidth();
  const rows = modeBars(report), unit = unitText(report.units.load), stated = report.at?.what === "applied" ? report.at.load : null;
  const each = 40, T = stated === null ? 4 : 22, line = 15, named = rows.map((r) => onLines(`${r.words}${r.left && `, ${r.left}`}`, W)), more = (upTo: number) => line * named.slice(0, upTo).reduce((n, lines) => n + lines.length - 1, 0), H = T + rows.length * each + more(rows.length) + 4, most = Math.max(...rows.map((r) => r.load), stated ?? 0), X = (v: number) => (v / most) * (W - 74);
  return (
    <div className="ac-plot" ref={box}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" data-testid="failure-loads" aria-label={`The load for each way of failing, in ${unit}. ${rows.map((r) => `${r.words}${r.left ? `, ${r.left}: at most ` : ": "}${shown(r.load)}`).join(". ")}.`}>
        {rows.map((r, k) => {
          const top = T + k * each + more(k), y = T + k * each + more(k + 1), long = Math.max(1, X(r.load)), c = Math.min(4, long);
          return <g key={r.words} data-strong={r.strong}>{named[k].map((words, n) => <text key={n} x={0} y={top + 13 + n * line} className={r.strong ? "ac-strong" : undefined}>{words}</text>)}
            <path d={`M0 ${y + 19}H${long - c}q${c} 0 ${c} ${c}v${12 - 2 * c}q0 ${c} ${-c} ${c}H0Z`} fill={CATEGORICAL[0]} opacity={r.strong ? 1 : 0.55} />
            <text x={long + 7} y={y + 29} className={r.strong ? "ac-strong" : undefined}>{`${r.left ? "≤ " : ""}${shown(r.load)}`}</text></g>;
        })}
        {stated === null ? null : <g><line x1={X(stated)} x2={X(stated)} y1={16} y2={H} className="ac-limit" /><text x={Math.min(Math.max(X(stated), 46), W - 46)} y={11} textAnchor="middle" className="ac-strong">{`your load, ${shown(stated)}`}</text></g>}
      </svg>
    </div>
  );
}
