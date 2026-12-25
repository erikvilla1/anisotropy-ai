"use client";

/** A graph in an answer of the conversation (ADR-0184 amendment 31): drawn at the size it is shown, so its words stay the size of the
 * page's. It joins the points it is given and computes no value of its own. */

import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { shown } from "@/lib/repair";
import { axisTicks } from "./repair-drawings";

/** The width a drawing has to be drawn in, followed as it changes. */
export function useWidth(first = 420): [React.RefObject<HTMLDivElement | null>, number] {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(first);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const read = () => { if (el.clientWidth) setWidth(el.clientWidth); };
    read();
    const watch = new ResizeObserver(read);
    watch.observe(el);
    return () => watch.disconnect();
  }, []);
  return [box, Math.max(240, width)];
}

export type PlotSeries = { name: string; points: { x: number; y: number }[]; color: string; dash?: string;
  /** what part of another line it is, drawn thinner beside it */
  part?: string };
export type PlotMark = { x: number; y: number; text: string; color?: string;
  /** its words under the point, clear of a line that runs flat through it */
  under?: boolean };

/** `bounds` are the places along the length marked under it, each with what to call it; `limit` a value the curve is held against. */
export function CardPlot({ series, bounds, unit, across, limit, marks = [], zones = [], alt, testId, position = (x) => x, tall = 184, log = false, cursor, onCursor, onPick }: {
  series: PlotSeries[]; bounds: { x: number; label: string }[]; unit: string; across: string; limit?: { value: number; label: string } | null;
  marks?: PlotMark[]; zones?: { from: number; to: number; color: string }[]; alt: string; testId: string; position?: (x: number) => number;
  /** how tall it is drawn, where not as in an answer of the talk */
  tall?: number;
  /** the length across is drawn by its ratios, for a range of many times its smallest value */
  log?: boolean;
  /** the point the page points at, on this graph or elsewhere, and what is said of it; the page then follows the pointer itself, through
   * `onCursor`, and keeps the point a press picks */
  cursor?: { x: number; y: number | null; said: string } | null; onCursor?: (x: number | null) => void; onPick?: (x: number) => void;
}) {
  const [box, W] = useWidth();
  const [own, setOwn] = useState<number | null>(null);
  const at = onCursor ? cursor?.x ?? null : own;
  const H = tall, L = 44, R = 14, T = 12, B = 38;
  const first = bounds[0].x, last = bounds[bounds.length - 1].x, along = (x: number) => (log ? Math.log(x / first) : x - first), long = along(last) || 1;
  const all = series.flatMap((s) => s.points.map((p) => p.y));
  const top = Math.max(0, ...all), low = Math.min(0, ...all);
  const held = limit && limit.value <= 4 * Math.max(top, -low) ? limit : null; // one far above the curve would flatten it: the words say it
  const high = Math.max(top, held?.value ?? 0), pad = (high - low || 1) * 0.08, max = high + pad, min = low < 0 ? low - pad : 0;
  const X = (x: number) => L + (along(x) / long) * (W - L - R), Y = (y: number) => T + (1 - (y - min) / (max - min)) * (H - T - B);
  const near = (s: PlotSeries, x: number) => s.points.reduce((best, p) => (Math.abs(along(p.x) - along(x)) < Math.abs(along(best.x) - along(x)) ? p : best));
  const under = (e: { clientX: number; currentTarget: SVGSVGElement }): number | null => { const by = ((e.clientX - e.currentTarget.getBoundingClientRect().left - L) / (W - L - R)) * long, x = log ? first * Math.exp(by) : first + by; return x < first || x > last ? null : x; };
  // the places' names that fit, from both ends in, so none is written over another
  const room = 7;
  let reach = -Infinity;
  const end = X(last) - bounds[bounds.length - 1].label.length * room;
  const named = bounds.map((b, k) => {
    const half = (b.label.length * room) / 2, x = X(b.x), ends = k === 0 || k === bounds.length - 1;
    const fits = ends || (x - half > reach + 6 && x + half < end - 6);
    if (fits) reach = k === 0 ? x + 2 * half : x + half;
    return { ...b, fits };
  });
  return (
    <div className="ac-plot" ref={box}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={alt} data-testid={testId}
        onPointerMove={(e) => { const x = under(e); if (onCursor) onCursor(x); else setOwn(x); }} style={onPick ? { cursor: "pointer" } : undefined}
        onPointerLeave={() => { if (onCursor) onCursor(null); else setOwn(null); }} onClick={onPick ? (e) => { const x = under(e); if (x !== null) onPick(x); } : undefined}>
        {zones.map((z, k) => <rect key={k} x={X(z.from)} y={T} width={X(z.to) - X(z.from)} height={H - T - B} fill={z.color} opacity={0.14} data-zone={k} />)}
        {axisTicks(min, max).map((t) => (
          <g key={t}><line x1={L} x2={W - R} y1={Y(t)} y2={Y(t)} className={t === 0 ? "ac-zero" : "ac-grid"} />
            <text x={L - 7} y={Y(t) + 4} textAnchor="end">{shown(t, 3)}</text></g>
        ))}
        {named.map((b, k) => (
          <g key={k}>{k && k < named.length - 1 ? <line x1={X(b.x)} x2={X(b.x)} y1={T} y2={H - B} className="ac-bound" /> : null}
            {b.fits ? <text x={X(b.x)} y={H - B + 16} textAnchor={k === 0 ? "start" : k === named.length - 1 ? "end" : "middle"}>{b.label}</text> : null}</g>
        ))}
        <text x={W - R} y={H - 5} textAnchor="end">{across}</text>
        {held ? <g data-testid={`${testId}-limit`}><line x1={L} x2={W - R} y1={Y(held.value)} y2={Y(held.value)} className="ac-limit" />
          <text x={(L + W - R) / 2} y={Y(held.value) - 5} textAnchor="middle" className="ac-strong">{held.label}</text></g> : null}
        {series.map((s, k) => <polyline key={k} points={s.points.map((p) => `${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`).join(" ")} fill="none" stroke={s.color} strokeWidth={s.part ? 1.2 : 2} strokeDasharray={s.dash} strokeLinejoin="round" data-series={s.part ? undefined : k} data-part={s.part} />)}
        {at !== null ? <line x1={X(at)} x2={X(at)} y1={T} y2={H - B} className="ac-cursor" /> : null}
        {cursor && cursor.y !== null ? <circle cx={X(cursor.x)} cy={Y(cursor.y)} r={4.5} className="ac-dot ac-at" fill={series[series.length - 1].color} /> : null}
        {marks.map((m, k) => {
          const right = X(m.x) > W - R - 60, left = X(m.x) < L + 60;
          return <g key={k}><circle cx={X(m.x)} cy={Y(m.y)} r={4} fill={m.color ?? series[0].color} className="ac-dot" />
            <text x={X(m.x) + (m.under ? (right ? 4 : left ? -4 : 0) : right ? -9 : left ? 9 : 0)} y={Y(m.y) + (m.under ? 18 : left || right ? 4 : -9)} textAnchor={right ? "end" : left ? "start" : "middle"} className="ac-strong">{m.text}</text></g>;
        })}
      </svg>
      <p className="ac-key" data-single={series.length === 1 || undefined} data-testid={`${testId}-key`}>
        {series.length > 1 ? series.map((s, k) => <span key={k}><i style={{ borderTopColor: s.color, borderTopStyle: s.dash ? "dashed" : "solid" }} />{s.name}</span>) : null}
        {cursor ? <span className="ac-readout" data-testid={`${testId}-readout`}>{cursor.said}</span> : at === null ? null : <span className="ac-readout">{shown(position(near(series[0], at).x))} {across.split(" ")[0]}: {series.map((s) => `${series.length > 1 ? `${s.name} ` : ""}${shown(near(s, at).y)} ${unit}`).join(", ")}</span>}
      </p>
    </div>
  );
}

/** One drawing of an answer, in its frame. */
export function CardFigure({ title, note, children, wide = false }: { title: string; note?: string; children: ReactNode; wide?: boolean }) {
  return <figure className="ac-fig" data-wide={wide || undefined}><figcaption>{title}{note ? <small>{note}</small> : null}</figcaption>{children}</figure>;
}
