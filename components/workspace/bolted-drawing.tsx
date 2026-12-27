"use client";

/** The bolted joint or patch as it was read, drawn as an engineer draws one (ADR-0236): from its side, and from above with its holes, its rows
 * numbered and its sizes. Lengths along and across are to one scale; the plates' thicknesses to a larger one of their own. */

import { shown, unitText } from "@/lib/repair";
import { mostLoaded, type BoltedDrawing as Drawn, type BoltedReport } from "@/lib/bolted";
import { useWidth } from "./card-plot";

const INNER = "#8c97a5", OUTER = "#c5ccd5", EDGE = "#46505c", BOLT = "#3b434d", STRONG = "#2a6fc9";

export function BoltedDrawing({ report, drawing: d }: { report: BoltedReport; drawing: Drawn }) {
  const [box, W] = useWidth();
  const { kind, shear, names } = report, patch = kind === "patch", unit = unitText(report.units.length), double = shear === "double";
  const stated = d.end ?? d.outer_end ?? null, inner = d.end ?? stated ?? 1.5 * d.bolt, end = d.outer_end ?? stated ?? 1.5 * d.bolt, along = d.rows[d.rows.length - 1];
  // the rows' places: on a joint from the end the middle plate is pulled at; on a patch in from its edge, then the same again past the hole
  // the outer plate ends `end` before the first row, the inner one `inner` past the last
  const overlap = along + end + inner, half = overlap + (d.covers ?? 2 * inner) / 2, long = patch ? 2 * half : overlap;
  const places = d.rows.map((x) => x + end), all = patch ? [...places, ...places.map((x) => long - x)] : places;
  const counted = Math.max(...d.across) > 1 || report.strip.whole, gap = d.pitch ?? d.strip / Math.max(...d.across);
  const wide = counted ? d.strip : Math.max(2 * gap, patch && d.covers ? Math.ceil(d.covers / gap + 1) * gap : 0);
  const tail = Math.min(88, W * 0.16), room = W - 2 * tail - 20, s = Math.min(room / long, 150 / wide), span = long * s, L = (W - span) / 2, X = (x: number) => L + x * s;
  const whole = d.inner_thickness + (double ? 2 : 1) * d.outer_thickness, t = 40 / whole, ti = Math.max(5, d.inner_thickness * t), to = Math.max(5, d.outer_thickness * t);
  const top = 34, yi = top + to, side = yi + ti + (double ? to : 0), plan = side + 52, high = wide * s, H = plan + high + 62;
  const strong = report.rows.length > 1 ? mostLoaded(report) : [], isStrong = (k: number) => strong.includes((k % d.rows.length) + 1);
  const r = Math.max(2.5, (d.bolt / 2) * s), shank = Math.max(3, d.bolt * s);
  const holes = (row: number): number[] => { // across the strip drawn, a hole's place from its edge
    const n = d.across[row % d.rows.length];
    return counted ? Array.from({ length: n }, (_, k) => (wide * (k + 0.5)) / n) : Array.from({ length: Math.round(wide / gap) }, (_, k) => (k + 0.5) * gap);
  };
  const arrow = (x: number, y: number, way: 1 | -1) => <path d={`M${x} ${y}h${way * 24}m${way * -7} -4.5l${way * 7} 4.5l${way * -7} 4.5`} className="bd-load" />;
  const size = (x1: number, x2: number, y: number, text: string, key: string) => (x2 - x1 < 5 ? null : <g key={key}><path d={`M${x1} ${y - 4}v8M${x2} ${y - 4}v8M${x1} ${y}H${x2}`} className="bd-size" />
    <text x={(x1 + x2) / 2} y={y + 15} textAnchor="middle">{text}</text></g>);
  const bare = (name: string) => name.replace(/^the /, ""), innerEnd = patch ? W - 34 : X(long), outerEnd = patch ? X(long) : W - 34, from = X(0);
  const sizes = [ // the sizes along the load, each once, where its words fit
    ...((d.outer_end === undefined ? d.end : d.outer_end) === null ? [] : [{ from: 0, to: end, value: end }]),
    ...d.rows.slice(1).map((x, k) => ({ from: d.rows[k] + end, to: x + end, value: x - d.rows[k] })),
    ...(d.outer_end === undefined || d.end === null ? [] : [{ from: along + end, to: overlap, value: inner }]),
    ...(patch && d.covers ? [{ from: half - d.covers / 2, to: half + d.covers / 2, value: d.covers }] : []),
  ].filter((z, k, list) => list.findIndex((o) => Math.abs(o.value - z.value) < 1e-9 * long && (o.from === 0) === (z.from === 0)) === k);
  let reach = -Infinity;
  const fitted = sizes.map((z) => { const text = shown(z.value, 4), mid = (X(z.from) + X(z.to)) / 2, w = text.length * 7, fits = mid - w / 2 > reach + 6; if (fits) reach = mid + w / 2; return { ...z, text: fits ? text : "" }; });
  const says = `${patch ? `${bare(names.outer)} bolted over a ${d.covers === null ? "" : `${shown(d.covers, 4)} ${unit} `}hole in ${names.inner}` : `${names.inner} bolted to ${names.outer}`}, in ${shear} shear, ${report.rows.length} ${report.rows.length === 1 ? "row" : "rows"} of bolts${patch ? " on each side" : ""}`;
  return (
    <div className="ac-plot bd" ref={box}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`How the joint was read, from its side and from above: ${says}`} data-testid="bolted-drawing">
        {/* from its side */}
        {patch && d.covers !== null ? <><rect x={34} y={yi} width={X(half - d.covers / 2) - 34} height={ti} fill={INNER} className="bd-edge" /><rect x={X(half + d.covers / 2)} y={yi} width={innerEnd - X(half + d.covers / 2)} height={ti} fill={INNER} className="bd-edge" /></>
          : <rect x={34} y={yi} width={innerEnd - 34} height={ti} fill={INNER} className="bd-edge" />}
        <rect x={from} y={top} width={outerEnd - from} height={to} fill={OUTER} className="bd-edge" data-part="outer" />
        {double ? <rect x={from} y={yi + ti} width={outerEnd - from} height={to} fill={OUTER} className="bd-edge" data-part="outer" /> : null}
        {all.map((x, k) => { const b = Math.min(shank, 14), fill = isStrong(k) ? STRONG : BOLT; return <g key={k} fill={fill}><rect x={X(x) - b / 2} y={top - 5} width={b} height={side - top + 10} /><rect x={X(x) - b * 0.9} y={top - 7} width={b * 1.8} height={6} rx={1} /><rect x={X(x) - b * 0.9} y={side + 1} width={b * 1.8} height={6} rx={1} /></g>; })}
        {arrow(30, yi + ti / 2, -1)}
        {patch ? arrow(W - 30, yi + ti / 2, 1) : <>{arrow(W - 30, top + to / 2, 1)}{double ? arrow(W - 30, yi + ti + to / 2, 1) : null}</>}
        <text x={34} y={side + 21} className="bd-name">{`${bare(names.inner)}, ${shown(d.inner_thickness, 4)} ${unit}`}</text>
        <text x={patch ? (from + outerEnd) / 2 : W - 34} y={top - 14} textAnchor={patch ? "middle" : "end"} className="bd-name">{`${bare(names.outer)}, ${shown(d.outer_thickness, 4)} ${unit}${double ? " each" : ""}`}</text>
        {/* from above */}
        <rect x={34} y={plan} width={innerEnd - 34} height={high} fill={INNER} className="bd-edge" />
        <rect x={from} y={plan} width={outerEnd - from} height={high} fill={OUTER} className="bd-edge" />
        {patch ? null : <path d={`M${X(long)} ${plan}V${plan + high}`} className="bd-hidden" />}
        {patch && d.covers !== null ? <circle cx={X(half)} cy={plan + high / 2} r={(d.covers / 2) * s} className="bd-hidden" /> : null}
        {all.map((x, k) => holes(k).map((y, n) => <circle key={`${k} ${n}`} cx={X(x)} cy={plan + y * s} r={r} fill={isStrong(k) ? STRONG : BOLT} />))}
        {report.rows.length > 1 ? all.map((x, k) => <text key={k} x={X(x)} y={plan - 7} textAnchor="middle" className="bd-name" data-row={(k % d.rows.length) + 1}>{(k % d.rows.length) + 1}</text>) : null}
        {fitted.map((z, k) => size(X(z.from), X(z.to), plan + high + 12, z.text, String(k)))}
        {counted ? <text x={W - 34} y={plan + high + 27} textAnchor="end">{`${shown(d.strip, 4)} ${unit} wide`}</text>
          : high > 26 ? <g><path d={`M${from - 7} ${plan + 0.5 * gap * s}h-8M${from - 7} ${plan + 1.5 * gap * s}h-8M${from - 11} ${plan + 0.5 * gap * s}v${gap * s}`} className="bd-size" />
            <text transform={`translate(${from - 17} ${plan + gap * s}) rotate(-90)`} textAnchor="middle" className="bd-on">{shown(gap, 4)}</text></g> : null}
        <text x={W / 2} y={H - 10} textAnchor="middle">{`Bolts ${shown(d.bolt, 4)} ${unit}${Math.abs(d.hole - d.bolt) > 1e-9 * d.bolt ? `, holes ${shown(d.hole, 4)} ${unit}` : ""}${strong.length && strong.length < report.rows.length ? ` · blue carries the most` : ""}`}</text>
      </svg>
    </div>
  );
}
