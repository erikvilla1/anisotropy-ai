"use client";

/** The figures of a laminate worked by hand (ADR-0247): the strip as it was read, its plies from the bottom up with the first to fail marked, and the load the
 * plies of each angle fail at. The strip is a sketch with its sizes written on it; every number is the engineer's or the engine's. */

import { pliesBars, type PliesReport } from "@/lib/plies";
import { shown, unitText } from "@/lib/repair";
import { CATEGORICAL } from "@/lib/studio-colors";
import { useWidth } from "./card-plot";

const LIGHT = "#d3dae2", DARK = "#8c97a5";
const degrees = (angle: number): string => `${shown(angle, 4)}°`.replace(/^-/, "−");
/** Darker the nearer its fibres lie to the load, so a layup is told apart at a glance. */
const shade = (angle: number): string => { const c = Math.cos((angle * Math.PI) / 180) ** 2; return `color-mix(in srgb, ${DARK} ${Math.round(c * 100)}%, ${LIGHT})`; };

export function PliesDrawing({ report, first }: { report: PliesReport; first: boolean }) {
  const [box, W] = useWidth();
  const u = unitText(report.units.length ?? "mm"), n = report.angles.length, fails = first && report.strength ? new Set([report.strength.angle, ...report.strength.also]) : new Set<number>();
  const each = Math.max(5, Math.min(18, 190 / n)), top = 34, H = Math.max(120, n * each), left = 52, wide = Math.max(90, W * 0.3), said = each >= 11;
  const x0 = left + wide + 74, x1 = W - 40, mid = top + H / 2, tall = Math.min(86, H * 0.8), y0 = mid - tall / 2, d = report.hole_size && report.width ? Math.max(6, (report.hole_size / report.width) * tall) : 0;
  const load = report.load, pushed = (load?.[0] ?? 0) < 0 || (report.direction ?? "").startsWith("compression"), pulled = pushed || (load ? (load[0] ?? 0) > 0 : report.way !== null || !!report.strength);
  const arrow = (x: number, way: 1 | -1) => { const from = pushed ? x + way * 26 : x, out = pushed ? -way : way; return <path d={`M${from} ${mid}h${out * 26}m${out * -7} -4.5l${out * 7} 4.5l${out * -7} 4.5`} className="bd-load" />; };
  const says = `${n} plies, bottom first: ${report.angles.map(degrees).join(", ")}${report.width ? `. The strip is ${shown(report.width, 4)} ${u} wide` : ""}${report.hole_size ? ` with a hole ${shown(report.hole_size, 4)} ${u} across` : ""}`;
  return (
    <div className="ac-plot bd" ref={box}>
      <svg width={W} height={top + H + 44} viewBox={`0 0 ${W} ${top + H + 44}`} role="img" aria-label={`How the laminate was read. ${says}.`} data-testid="plies-drawing">
        <text x={left} y={20} className="bd-name">{typeof report.thickness === "number" && !report.unstated.includes("thickness") ? `${n} ${n === 1 ? "ply" : "plies"}, ${shown(report.thickness, 4)} ${u} thick` : `${n} ${n === 1 ? "ply" : "plies"}`}</text>
        {report.angles.map((angle, k) => { const y = top + H - (k + 1) * (H / n); return (
          <g key={k} data-ply={k + 1} data-first={fails.has(angle) || undefined}>
            <rect x={left} y={y} width={wide} height={H / n} fill={shade(angle)} className="pl-ply" />
            {said ? <text x={left - 7} y={y + H / n / 2 + 4} textAnchor="end">{degrees(angle)}</text> : null}
          </g>); })}
        {report.angles.map((angle, k) => (fails.has(angle) ? <rect key={k} x={left} y={top + H - (k + 1) * (H / n) + 1} width={wide} height={Math.max(2, H / n - 2)} fill="none" className="pl-first" /> : null))}
        {said ? null : <text x={left - 7} y={top + H - 4} textAnchor="end">{degrees(report.angles[0])}</text>}
        <text x={left + wide / 2} y={top + H + 18} textAnchor="middle" className="bd-name">{fails.size ? "through the thickness · red fails first" : "through the thickness"}</text>
        <rect x={x0} y={y0} width={Math.max(40, x1 - x0)} height={tall} fill={LIGHT} className="bd-edge" />
        {d ? <circle cx={(x0 + x1) / 2} cy={mid} r={d / 2} fill="#f3f5f8" className="bd-edge" /> : null}
        {pulled ? <>{arrow(x0 - 4, -1)}{arrow(x1 + 4, 1)}</> : null}
        <text x={(x0 + x1) / 2} y={y0 - 8} textAnchor="middle">{report.width ? `${shown(report.width, 4)} ${u} wide` : "seen from above"}</text>
        <text x={(x0 + x1) / 2} y={y0 + tall + 20} textAnchor="middle" className="bd-name">{report.hole_size ? `hole ${shown(report.hole_size, 4)} ${u}` : "0° runs along the load"}</text>
      </svg>
    </div>
  );
}

/** The load the plies of each angle fail at, the lowest first, with the load stated held against them. */
export function PliesLoads({ report }: { report: PliesReport }) {
  const [box, W] = useWidth(), found = pliesBars(report);
  if (!found) return null;
  const { bars, stated, unit } = found, each = 40, T = stated === null ? 4 : 22, H = T + bars.length * each + 4, most = Math.max(...bars.map((r) => r.load), stated ?? 0), X = (v: number) => (v / most) * (W - 74);
  return (
    <div className="ac-plot" ref={box}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" data-testid="plies-loads" aria-label={`The load the plies of each angle fail at, in ${unit}. ${bars.map((r) => `${r.words}: ${shown(r.load)}`).join(". ")}.`}>
        {stated === null ? null : <g><line x1={X(stated)} x2={X(stated)} y1={16} y2={H} className="ac-limit" /><text x={Math.min(Math.max(X(stated), 46), W - 46)} y={11} textAnchor="middle" className="ac-strong">{`your load, ${shown(stated)}`}</text></g>}
        {bars.map((r, k) => {
          const y = T + k * each, long = Math.max(1, X(r.load)), c = Math.min(4, long);
          return <g key={r.words} data-strong={r.strong} className="pl-bar"><text x={0} y={y + 13} className={r.strong ? "ac-strong" : undefined}>{r.words}</text>
            <path d={`M0 ${y + 19}H${long - c}q${c} 0 ${c} ${c}v${12 - 2 * c}q0 ${c} ${-c} ${c}H0Z`} fill={CATEGORICAL[0]} opacity={r.strong ? 1 : 0.55} />
            <text x={long + 7} y={y + 29} className={r.strong ? "ac-strong" : undefined}>{shown(r.load)}</text></g>;
        })}
      </svg>
    </div>
  );
}
