"use client";

/** The figures of a flush scarf's answer (ADR-0243 amendment 3): the repair as it was read, from its side, with the place that gives out first marked, and
 * the load each thing checked gives out at. Lengths along the scarf are to one scale and thicknesses to a larger one of their own; every number is the engine's. */

import { loadBars, sideName, unitsOf, type ScarfReport, type ScarfTable } from "@/lib/scarf";
import { shown } from "@/lib/repair";
import { CATEGORICAL } from "@/lib/studio-colors";
import { useWidth } from "./card-plot";

const LAMINATE = "#8c97a5", PATCH = "#c5ccd5";

export function ScarfDrawing({ report, table }: { report: ScarfReport; table: ScarfTable }) {
  const [box, W] = useWidth();
  const { shape, strength } = report, unit = unitsOf(table).length, L = shape.length ?? 0, floor = shape.floor ?? 0, half = floor / 2;
  const whole = L + half, x0 = 34 + Math.min(110, W * 0.2), end = W - 34, tail = shape.full ? Math.min(110, W * 0.2) : 0, s = (end - tail - x0) / whole, X = (x: number) => x0 + x * s;
  const top = 44, t = 76 / Math.max(shape.thickness, shape.patch_thickness), bottom = top + shape.thickness * t, cut = top + shape.depth * t;
  const over = (shape.patch_thickness - shape.depth) * t, flush = Math.abs(over) < 0.01 * shape.depth * t, face = flush ? top : top - over; // the patch's top face, over or under the laminate's
  const start = face > top ? X(((face - top) / (cut - top)) * L) : X(0), pts = (list: [number, number][]) => list.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const laminate: [number, number][] = [[34, top], [X(0), top], [X(L), cut], ...(shape.full ? [] : [[end, cut], [end, bottom]] as [number, number][]), [shape.full ? X(L) : 34, bottom], [34, bottom]];
  const patch: [number, number][] = [...(face < top ? [[X(0), top]] as [number, number][] : []), [start, face], [end, face], [end, cut], [X(L), cut]];
  const arrow = (x: number, way: 1 | -1) => { const out = report.direction === "tension" ? way : -way, from = report.direction === "tension" ? x : x + way * 24, y = (top + bottom) / 2; return <path d={`M${from} ${y}h${out * 24}m${out * -7} -4.5l${out * 7} 4.5l${out * -7} 4.5`} className="bd-load" />; };
  const at = strength ? Math.min(strength.x, whole) : null, atY = at === null ? 0 : top + Math.min(1, at / L) * (cut - top);
  const names = { laminate: sideName(table, "laminate").replace(/^the /, ""), patch: sideName(table, "patch").replace(/^the /, "") };
  const long = names.laminate.length + names.patch.length > 34; // the two names stand on one line over the drawing, and the answer above gives them in full
  const says = `${names.patch} in ${names.laminate} on a slope of ${shown(shape.slope ?? 0, 3)} to 1, ${shown(L, 4)} ${unit} long and ${shown(shape.depth, 4)} ${unit} deep${shape.full ? ", through the whole thickness" : ""}`;
  return (
    <div className="ac-plot bd" ref={box}>
      <svg width={W} height={bottom + 62} viewBox={`0 0 ${W} ${bottom + 62}`} role="img" aria-label={`How the scarf was read, from its side: ${says}`} data-testid="scarf-drawing">
        <polygon points={pts(laminate)} fill={LAMINATE} className="bd-edge" data-part="laminate" />
        <polygon points={pts(patch)} fill={PATCH} className="bd-edge" data-part="patch" />
        <polyline points={pts([[X(0), top], [X(L), cut], ...(shape.full ? [] : [[end, cut]] as [number, number][])])} className="sf-bond" />
        {arrow(30, -1)}{arrow(W - 30, 1)}
        <text x={34} y={Math.min(top, face) - 12} className="bd-name">{`${long ? "laminate" : names.laminate}, ${shown(shape.thickness, 4)} ${unit}`}</text>
        <text x={end} y={Math.min(top, face) - 12} textAnchor="end" className="bd-name">{`${long ? "patch" : names.patch}, ${shown(shape.patch_thickness, 4)} ${unit}`}</text>
        {at === null ? null : <circle cx={X(at)} cy={atY} r={5} className="sf-at" data-testid="scarf-first" />}
        <path d={`M${X(0)} ${bottom + 10}v8M${X(L)} ${bottom + 10}v8M${X(0)} ${bottom + 14}H${X(L)}`} className="bd-size" />
        <text x={(X(0) + X(L)) / 2} y={bottom + 31} textAnchor="middle">{`${shown(L, 4)} ${unit}, ${shown(shape.slope ?? 0, 3)} to 1`}</text>
        <text x={W / 2} y={bottom + 53} textAnchor="middle" className="bd-name">{at === null ? "orange is the bond" : "orange is the bond · red gives out first"}</text>
      </svg>
    </div>
  );
}

/** The load each thing checked gives out at, the lowest first, with the load stated held against them, times the factor of safety where one is: the bars are without it. */
export function ScarfLoads({ report, table }: { report: ScarfReport; table: ScarfTable }) {
  const [box, W] = useWidth();
  const rows = loadBars(report, table), unit = unitsOf(table).load, needs = report.safety?.needs, stated = needs ?? report.load;
  const each = 40, T = stated === null ? 4 : 22, H = T + rows.length * each + 4, most = Math.max(...rows.map((r) => r.load), stated ?? 0), X = (v: number) => (v / most) * (W - 74);
  return (
    <div className="ac-plot" ref={box}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" data-testid="scarf-loads" aria-label={`The load each gives out at, in ${unit}. ${rows.map((r) => `${r.words}: ${shown(r.load)}`).join(". ")}.`}>
        {stated === null ? null : <g><line x1={X(stated)} x2={X(stated)} y1={16} y2={H} className="ac-limit" /><text x={Math.min(Math.max(X(stated), 46), W - 46)} y={11} textAnchor="middle" className="ac-strong">{needs === undefined ? `your load, ${shown(stated)}` : `your load × ${shown(report.safety!.factor)}, ${shown(stated)}`}</text></g>}
        {rows.map((r, k) => {
          const y = T + k * each, long = Math.max(1, X(r.load)), c = Math.min(4, long);
          return <g key={r.words} data-strong={r.strong} className="sf-bar"><text x={0} y={y + 13} className={r.strong ? "ac-strong" : undefined}>{r.words}</text>
            <path d={`M0 ${y + 19}H${long - c}q${c} 0 ${c} ${c}v${12 - 2 * c}q0 ${c} ${-c} ${c}H0Z`} fill={CATEGORICAL[0]} opacity={r.strong ? 1 : 0.55} />
            <text x={long + 7} y={y + 29} className={r.strong ? "ac-strong" : undefined}>{shown(r.load)}</text></g>;
        })}
      </svg>
    </div>
  );
}
