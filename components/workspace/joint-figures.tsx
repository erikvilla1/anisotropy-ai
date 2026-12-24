"use client";

/** The bonded joint drawn and tabled from its engine's answer (ADR-0184): used by the joint's page and by the answer in its conversation
 * (amendment 31). Every number is the engine's; this file draws and words. */

import { useState } from "react";
import { CATEGORICAL } from "@/lib/studio-colors";
import {
  adherendName, adhesiveName, forcesTable, basisWords, combinedLines, stateLoadSaid, stateOf, stepLoadsTable, strainSaid, ownAxis,
  positionHead, positionOf, type JointThickness, type JointAdhesiveAnswer, type JointBasis, type JointReport, type JointState,
  type JointTable, type JointTableShown,
} from "@/lib/joint";
import { shown, unitText } from "@/lib/repair";
import { axisTicks } from "./repair-drawings";

export const WIDTH = 720, LEFT = 64, RIGHT = 18;
type Basis = JointBasis;
/** The parts of the stress drawn beside it: under two loads at once, from the load along the joint and from the shear load; and from a
 * temperature change alone. */
const PART_DASH = { along: "7 4", across: "2 3", temperature: "7 4" } as const;
type Part = { part: keyof typeof PART_DASH; points: { x: number; value: number }[] };

/** The joint seen from its side, to scale along the load and drawn thicker than it is: the load-in adherend under the bondline, the
 * load-out adherend over it, step by step, with the load coming in at one end and leaving at the other. */
export function JointDrawing({ joint, report }: { joint: JointTable; report: JointReport }) {
  type Whole = { length: number; load_in_thickness: number; load_out_thickness: number };
  const steps = joint.steps.filter((s): s is Whole => typeof s.length === "number" && typeof s.load_in_thickness === "number" && typeof s.load_out_thickness === "number");
  if (steps.length !== joint.steps.length || !steps.length) return null;
  const total = steps.reduce((sum, s) => sum + s.length, 0);
  const thickest = Math.max(...steps.map((s) => Math.max(s.load_in_thickness, s.load_out_thickness)));
  const height = 172, middle = 86, depth = 50; // the thickest adherend drawn 50 px thick
  const X = (x: number) => LEFT + (x / total) * (WIDTH - LEFT - RIGHT);
  const T = (t: number) => (t / thickest) * depth;
  const length = unitText(report.units.length);
  let at = 0;
  const parts = steps.map((s, k) => {
    const from = at; at += s.length;
    return { k, from, to: at, inT: T(s.load_in_thickness), outT: T(s.load_out_thickness) };
  });
  return (
    <svg viewBox={`0 0 ${WIDTH} ${height}`} className="wing-svg repair-svg joint-svg" role="img" data-testid="joint-drawing"
      aria-label={`The joint from its side: ${steps.length} steps over ${shown(total)} ${length}, the load-in adherend under the bondline and the load-out adherend over it`}>
      {parts.map((p) => (
        <g key={p.k}>
          <rect x={X(p.from)} y={middle + 1} width={X(p.to) - X(p.from)} height={p.inT} className="joint-load-in" />
          <rect x={X(p.from)} y={middle - 1 - p.outT} width={X(p.to) - X(p.from)} height={p.outT} className="joint-load-out" />
          <text x={(X(p.from) + X(p.to)) / 2} y={height - 4} textAnchor="middle" className="wing-label wing-label-small">{p.k + 1}</text>
        </g>
      ))}
      <line x1={X(0)} x2={X(total)} y1={middle} y2={middle} className="joint-bondline" />
      <text x={WIDTH - RIGHT} y={14} textAnchor="end" className="wing-label wing-label-small">{adherendName(report, "load_out")}: the load leaves through it →</text>
      <text x={LEFT} y={height - 20} className="wing-label wing-label-small">← {adherendName(report, "load_in")}: the load comes in through it</text>
      <text x={LEFT - 8} y={middle + 4} textAnchor="end" className="wing-label wing-label-small">bondline</text>
    </svg>
  );
}

/** Each adhesive's shear stress along the joint, from its start, with the steps' boundaries as upright lines; the engine's points,
 * joined, and the lengths that have yielded shaded. Under it, the values at the place the pointer is over. With `strain`, the shear
 * strain of each adhesive worked past its yield in place of its stress (amendment 21): where the stress is level the strain is not. */
export function ShearChart({ report, basis, strain = false }: { report: JointReport; basis: Basis; strain?: boolean }) {
  const series = report.adhesives.map((a, i) => ({ a, i, state: stateOf(a, basis) })).filter((s): s is typeof s & { state: JointState } => s.state !== null && (!strain || !!s.state.strain_curve))
    .map((s) => ({ ...s, points: s.state.curve.map((c, k) => ({ x: c.x, value: strain ? s.state.strain_curve![k] : c.shear })),
      // under two loads at once, the stress of each beside that of both (amendment 22)
      parts: strain ? [] : [...(["along", "across"] as const).filter((part) => typeof s.state.curve[0]?.[part] === "number")
        .map((part): Part => ({ part, points: s.state.curve.map((c) => ({ x: c.x, value: c[part]! })) })),
        // after a temperature change, the stress of the change alone beside that with the load (amendment 24)
        ...(s.a.temperature && s.state.load !== 0 ? [{ part: "temperature" as const, points: s.state.curve.map((c, k) => ({ x: c.x, value: s.a.temperature!.curve[k] })) }] : [])] }));
  const [at, setAt] = useState<number | null>(null);
  if (!series.length) return <p className="studio-muted" data-testid="joint-chart-empty">{basis === "load" ? "No load is stated: each adhesive is shown at its elastic limit." : "No adhesive has a shear strength, so none has an elastic limit."}</p>;
  const height = 230, top = 14, bottom = 30;
  const stress = strain ? "" : unitText(report.units.stress), length = unitText(report.units.length);
  const what = strain ? "shear strain" : "shear stress", testId = strain ? "joint-strain-chart" : "joint-chart";
  const all = series.flatMap((s) => [s.points, ...s.parts.map((p) => p.points)].flatMap((points) => points.map((c) => c.value)));
  const low = Math.min(0, ...all), high = Math.max(0, ...all);
  const pad = (high - low || 1) * 0.06;
  const lowest = low < 0 ? low - pad : 0, highest = high + pad;
  const X = (x: number) => LEFT + (x / report.length) * (WIDTH - LEFT - RIGHT);
  const Y = (v: number) => top + (1 - (v - lowest) / (highest - lowest)) * (height - top - bottom);
  const boundaries = series[0].state.boundaries;
  const readout = at === null ? null : series.map((s) => {
    const near = s.points.reduce((best, c) => (Math.abs(c.x - at) < Math.abs(best.x - at) ? c : best));
    return { ...s, near };
  });
  const move = (event: React.MouseEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const x = ((event.clientX - box.left) / box.width) * WIDTH;
    setAt(x < LEFT || x > WIDTH - RIGHT ? null : ((x - LEFT) / (WIDTH - LEFT - RIGHT)) * report.length);
  };
  return (
    <>
      <svg viewBox={`0 0 ${WIDTH} ${height}`} className="wing-svg repair-svg" role="img" data-testid={testId} onMouseMove={move} onMouseLeave={() => setAt(null)}
        aria-label={`Each adhesive's ${what} along the joint${strain ? "" : `, in ${stress}`}, against the distance from its start, ${basisWords(basis, series.length > 1, adhesiveName(series[0].a, series[0].i), report)}`}>
        {series.flatMap((s) => (s.state.yielded ?? []).map((zone, k) => (
          <rect key={`${s.i}-${k}`} x={X(zone.from)} y={top} width={X(zone.to) - X(zone.from)} height={height - top - bottom}
            fill={CATEGORICAL[s.i % CATEGORICAL.length]} opacity={0.12} data-yielded={s.i} />
        )))}
        {axisTicks(lowest, highest).map((t) => (
          <g key={t}>
            <line x1={LEFT} x2={WIDTH - RIGHT} y1={Y(t)} y2={Y(t)} className={t === 0 ? "repair-zero" : "wing-grid"} />
            <text x={LEFT - 6} y={Y(t) + 4} textAnchor="end" className="wing-label wing-label-small">{shown(t, 3)}</text>
          </g>
        ))}
        <text x={12} y={top + (height - top - bottom) / 2} className="wing-label wing-label-small" textAnchor="middle" transform={`rotate(-90 12 ${top + (height - top - bottom) / 2})`}>{strain ? "strain" : stress}</text>
        {boundaries.map((b, k) => (
          <g key={k}>
            <line x1={X(b.x)} x2={X(b.x)} y1={top} y2={height - bottom} className="repair-boundary" />
            <text x={X(b.x)} y={height - bottom + 15} textAnchor={k === 0 ? "start" : k === boundaries.length - 1 ? "end" : "middle"} className="wing-label wing-label-small">{shown(positionOf(b), 3)}</text>
          </g>
        ))}
        <text x={WIDTH - RIGHT} y={height - 2} textAnchor="end" className="wing-label wing-label-small">{length} from the joint&apos;s start</text>
        {series.flatMap((s) => s.parts.map((p) => (
          <polyline key={`${s.i}-${p.part}`} points={p.points.map((c) => `${X(c.x).toFixed(1)},${Y(c.value).toFixed(1)}`).join(" ")} fill="none"
            stroke={CATEGORICAL[s.i % CATEGORICAL.length]} strokeWidth={1.2} strokeDasharray={PART_DASH[p.part]} opacity={0.85} data-part={p.part} />
        )))}
        {series.map((s) => (
          <polyline key={s.i} points={s.points.map((c) => `${X(c.x).toFixed(1)},${Y(c.value).toFixed(1)}`).join(" ")} fill="none"
            stroke={CATEGORICAL[s.i % CATEGORICAL.length]} strokeWidth={2} strokeLinejoin="round" data-series={s.i} />
        ))}
        {at !== null ? <line x1={X(at)} x2={X(at)} y1={top} y2={height - bottom} className="repair-cursor" /> : null}
        {(readout ?? []).map((s) => <circle key={s.i} cx={X(s.near.x)} cy={Y(s.near.value)} r={4} fill={CATEGORICAL[s.i % CATEGORICAL.length]} className="repair-dot" />)}
      </svg>
      <p className="wing-legend repair-chart-key" data-testid={`${testId}-key`}>
        {series.map((s) => (
          <span key={s.i}><span className="wing-swatch repair-swatch-line" style={{ borderTopColor: CATEGORICAL[s.i % CATEGORICAL.length] }} />
            {adhesiveName(s.a, s.i)}{basis !== "load" ? ` at ${stateLoadSaid(s.state, report)}` : ""}</span>
        ))}
        {series.some((s) => s.parts.some((p) => p.part === "temperature")) ? <span>Dashed: from the temperature change alone. Full line: with the load.</span>
          : series.some((s) => s.parts.length) ? <span>Dashed: from the load along the joint. Dotted: from the shear load. Full line: both together.</span> : null}
        {series.some((s) => s.state.yielded?.length) ? <span>Shaded where the adhesive has yielded.</span> : null}
        <span className="repair-readout" aria-live="off">{readout
          ? readout.map((s) => `${adhesiveName(s.a, s.i)} ${strain ? strainSaid(s.near.value) : `${shown(s.near.value)} ${stress}`} at ${shown(s.near.x)} ${length}${ownAxis(report) ? " from the start" : ""}`).join(" · ") : "Point at the chart to read a value."}</span>
      </p>
    </>
  );
}

/** Each adhesive over the range of bondline thicknesses asked for (amendment 23), the thickness on a ratio scale since a thin bond changes
 * fastest: its elastic limit load, or its largest stress where it states no strength, dashed without the adherends' shear; or, with
 * `ratio`, the largest stress with that shear over the one without. */
export function ThicknessChart({ report, ratio = false }: { report: JointReport; ratio?: boolean }) {
  const limits = report.adhesives.every((a) => a.bondline?.every((r) => r.limit !== null));
  const value = (row: { peak: number | null; limit: number | null }) => (limits ? row.limit : row.peak);
  const series = report.adhesives.flatMap((a, i) => {
    const rows = a.bondline ?? [], points = (of: (r: JointThickness) => number | null | undefined) => rows.map((r) => ({ x: r.thickness, y: of(r) })).filter((p): p is { x: number; y: number } => typeof p.y === "number");
    return ratio ? [{ i, name: adhesiveName(a, i), dashed: false, points: points((r) => r.ratio) }]
      : [{ i, name: adhesiveName(a, i), dashed: false, points: points(value) }, { i, name: `${adhesiveName(a, i)}, without the adherends' shear`, dashed: true, points: points((r) => (r.without ? value(r.without) : null)) }];
  }).filter((s) => s.points.length > 1);
  if (!series.length) return null;
  const width = 420, height = 230, left = 58, bottom = 40, top = 12, right = 14, length = unitText(report.units.length);
  const xs = series[0].points.map((p) => p.x), low = xs[0], high = xs[xs.length - 1], most = ratio ? 1 : 1.06 * Math.max(...series.flatMap((s) => s.points.map((p) => p.y)));
  const X = (x: number) => left + (Math.log(x / low) / Math.log(high / low)) * (width - left - right), Y = (y: number) => height - bottom - (y / most) * (height - top - bottom);
  const powers = Array.from({ length: 14 }, (_, k) => 10 ** (Math.floor(Math.log10(low)) + k)).flatMap((p) => [p, 2 * p, 5 * p]).filter((t) => t >= low * 0.999 && t <= high * 1.001);
  const what = ratio ? "largest stress over that without it" : limits ? `elastic limit load, ${unitText(report.units.force)}` : `largest shear stress, ${unitText(report.units.stress)}`;
  return (
    <>
      <svg viewBox={`0 0 ${width} ${height}`} className="wing-svg repair-svg joint-envelope" role="img" data-testid={ratio ? "joint-bondline-ratio" : "joint-bondline-chart"} aria-label={`The ${what}, against the bondline's thickness in ${length}`}>
        {axisTicks(0, most).map((t) => <g key={`y${t}`}><line x1={left} x2={width - right} y1={Y(t)} y2={Y(t)} className={t === 0 ? "repair-zero" : "wing-grid"} />
          <text x={left - 6} y={Y(t) + 4} textAnchor="end" className="wing-label wing-label-small">{shown(t, 3)}</text></g>)}
        {powers.map((t) => <g key={`x${t}`}><line x1={X(t)} x2={X(t)} y1={top} y2={height - bottom} className="wing-grid" />
          <text x={X(t)} y={height - bottom + 15} textAnchor="middle" className="wing-label wing-label-small">{shown(t, 3)}</text></g>)}
        <text x={width - right} y={height - 6} textAnchor="end" className="wing-label wing-label-small">bondline thickness, {length}</text>
        <text x={13} y={top + (height - top - bottom) / 2} textAnchor="middle" className="wing-label wing-label-small" transform={`rotate(-90 13 ${top + (height - top - bottom) / 2})`}>{what}</text>
        {series.map((s, k) => <polyline key={k} points={s.points.map((p) => `${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`).join(" ")} fill="none" stroke={CATEGORICAL[s.i % CATEGORICAL.length]} strokeWidth={1.8} strokeDasharray={s.dashed ? "6 4" : undefined} />)}
      </svg>
      {series.length > 1 ? (
        <p className="wing-legend repair-chart-key">{series.map((s, k) => <span key={k}><span className="wing-swatch repair-swatch-line" style={{ borderTopColor: CATEGORICAL[s.i % CATEGORICAL.length], borderTopStyle: s.dashed ? "dashed" : "solid" }} />{s.name}</span>)}</p>
      ) : null}
    </>
  );
}

/** The loads an adhesive stays elastic under (amendment 22): the load along the joint against the shear load in its plane, one quarter of
 * an ellipse for each step boundary, and the region inside all of them shaded; the loads stated and the cases asked marked on it. The two
 * half axes of each are the engine's, and the curve between them is their ellipse. */
export function EnvelopeChart({ answer, index, report }: { answer: JointAdhesiveAnswer; index: number; report: JointReport }) {
  const both = answer.interaction;
  if (!both) return null;
  const width = 420, height = 280, left = 58, bottom = 40, top = 12, right = 14, colour = CATEGORICAL[index % CATEGORICAL.length];
  const force = unitText(report.units.force);
  // the ends that yield first for some mix of the loads, and no others: the rest lie outside the envelope, or touch it under one load alone
  const inside = (shear: number) => Math.min(...both.ends.map((e) => (shear >= e.shear ? 0 : e.load * Math.sqrt(1 - (shear / e.shear) ** 2))));
  const PARTS = 60, most = both.alone.shear.limit;
  const edge = Array.from({ length: PARTS + 1 }, (_, k) => most * Math.sin((k / PARTS) * (Math.PI / 2))).map((shear) => ({ shear, load: inside(shear) }));
  const govern = both.ends.filter((e) => edge.some((p) => p.shear < e.shear && Math.abs(e.load * Math.sqrt(1 - (p.shear / e.shear) ** 2) - p.load) <= 1e-6 * both.alone.load.limit && p.shear > 0));
  const applied = report.loading === "both" && answer.at_load ? { shear: Math.abs(answer.at_load.shear_load!), load: Math.abs(answer.at_load.load) }
    : answer.at_load ? (report.loading === "shear" ? { shear: Math.abs(answer.at_load.load), load: 0 } : { shear: 0, load: Math.abs(answer.at_load.load) }) : null;
  const cases = both.held.filter((row) => row.limit !== null && row.from === "held").map((row) => (row.held === "load" ? { shear: row.limit!, load: row.value } : { shear: row.value, load: row.limit! }));
  const wide = 1.08 * Math.max(...govern.map((e) => e.shear), applied?.shear ?? 0), tall = 1.08 * Math.max(...govern.map((e) => e.load), applied?.load ?? 0);
  const X = (shear: number) => left + (shear / wide) * (width - left - right), Y = (load: number) => height - bottom - (load / tall) * (height - top - bottom);
  const at = (p: { shear: number; load: number }) => `${X(p.shear).toFixed(1)},${Y(p.load).toFixed(1)}`;
  const quarter = (e: { shear: number; load: number }) => Array.from({ length: 41 }, (_, k) => (k / 40) * (Math.PI / 2)).map((t) => at({ shear: e.shear * Math.sin(t), load: e.load * Math.cos(t) })).join(" ");
  const name = report.adhesives.length > 1 ? `${adhesiveName(answer, index)}: ` : "";
  return (
    <>
      <svg viewBox={`0 0 ${width} ${height}`} className="wing-svg repair-svg joint-envelope" role="img" data-testid="joint-envelope"
        aria-label={`${name}the load along the joint and the in-plane shear load, in ${force}, inside which the adhesive stays elastic`}>
        {axisTicks(0, tall).map((t) => <g key={`y${t}`}><line x1={left} x2={width - right} y1={Y(t)} y2={Y(t)} className={t === 0 ? "repair-zero" : "wing-grid"} />
          <text x={left - 6} y={Y(t) + 4} textAnchor="end" className="wing-label wing-label-small">{shown(t, 3)}</text></g>)}
        {axisTicks(0, wide).map((t) => <g key={`x${t}`}><line x1={X(t)} x2={X(t)} y1={top} y2={height - bottom} className={t === 0 ? "repair-zero" : "wing-grid"} />
          <text x={X(t)} y={height - bottom + 15} textAnchor="middle" className="wing-label wing-label-small">{shown(t, 3)}</text></g>)}
        <text x={width - right} y={height - 6} textAnchor="end" className="wing-label wing-label-small">in-plane shear load, {force}</text>
        <text x={13} y={top + (height - top - bottom) / 2} textAnchor="middle" className="wing-label wing-label-small" transform={`rotate(-90 13 ${top + (height - top - bottom) / 2})`}>load along the joint, {force}</text>
        <polygon points={[at({ shear: 0, load: 0 }), ...edge.map(at)].join(" ")} fill={colour} opacity={0.14} />
        {govern.map((e, k) => <polyline key={k} points={quarter(e)} fill="none" stroke={colour} strokeWidth={1.8} strokeDasharray={k ? "6 4" : undefined} data-end={`${e.step}-${e.end}`} />)}
        {cases.map((p, k) => <circle key={k} cx={X(p.shear)} cy={Y(p.load)} r={4} fill="none" stroke="currentColor" strokeWidth={1.6} data-case={k} />)}
        {applied ? <circle cx={X(applied.shear)} cy={Y(applied.load)} r={4.5} className="repair-dot" fill={colour} data-testid="joint-envelope-load" /> : null}
      </svg>
      <p className="wing-legend repair-chart-key">
        {govern.map((e, k) => <span key={k}><span className="wing-swatch repair-swatch-line" style={{ borderTopColor: colour, borderTopStyle: k ? "dashed" : "solid" }} />{name}yields first at the {e.end} of step {e.step}</span>)}
        <span>Shaded: elastic.</span>
        {applied ? <span>Dot: the load{report.loading === "both" ? "s" : ""} stated.</span> : null}
        {cases.length ? <span>Rings: the cases asked.</span> : null}
      </p>
      <ul className="joint-check-words" data-testid="joint-combined">{combinedLines(answer, report).map((line) => <li key={line}>{line}</li>)}</ul>
    </>
  );
}

/** The shear stress at the places reported, a column for each adhesive. */
export function StationsTable({ report, basis }: { report: JointReport; basis: Basis }) {
  const shownAdhesives = report.adhesives.map((a, i) => ({ a, i, state: stateOf(a, basis) })).filter((s): s is typeof s & { state: JointState } => s.state !== null);
  if (!shownAdhesives.length) return null;
  const stress = unitText(report.units.stress), length = unitText(report.units.length);
  const rows = shownAdhesives[0].state.stations;
  return (
    <div className="repair-scroll">
      <table className="studio-table" data-testid="joint-stations">
        <caption>The adhesive&apos;s shear stress at {report.divisions === 1 ? "both ends of every step" : `both ends of every step and where its ${report.divisions} equal parts meet`}, {basis === "load" ? basisWords(basis, false, "", report) : basis === "limit" ? "each at its own elastic limit load" : "each at the load it fails at"}.</caption>
        <thead><tr><th scope="col">{positionHead(report)}</th><th scope="col">Step</th>{shownAdhesives.map((s) => <th key={s.i} scope="col">{adhesiveName(s.a, s.i)} ({stress})</th>)}</tr></thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r}>
              <td>{shown(positionOf(row))}</td>
              <td>{row.fraction === 0 ? `${row.step}, start` : row.fraction === 1 ? `${row.step}, end` : `${row.step}, ${shown(row.fraction, 3)} along`}</td>
              {shownAdhesives.map((s) => <td key={s.i}>{shown(s.state.stations[r]?.shear)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Two rows of heads: the leading columns' heads over both rows, then each group's head over its columns, and their own heads under it. */
function GroupedHead({ table }: { table: JointTableShown }) {
  const groups = table.groups ?? [];
  const lead = table.head.length - groups.reduce((sum, g) => sum + g.span, 0);
  return (
    <>
      <tr>
        {table.head.slice(0, lead).map((h, k) => <th key={k} scope="col" rowSpan={2}>{h}</th>)}
        {groups.map((g, k) => <th key={`g${k}`} scope="colgroup" colSpan={g.span}>{g.label}</th>)}
      </tr>
      <tr>{table.head.slice(lead).map((h, k) => <th key={k} scope="col">{h}</th>)}</tr>
    </>
  );
}

/** A table of the answer under Details, as `forcesTable` and `stepLoadsTable` word it (ADR-0184 amendment 5). */
export function ShownTable({ table, testId }: { table: JointTableShown | null; testId: string }) {
  if (!table) return null;
  return (
    <div className="repair-scroll">
      <table className={table.groups ? "studio-table joint-fit" : "studio-table"} data-testid={testId}>
        <caption>{table.caption}</caption>
        <thead>{table.groups ? <GroupedHead table={table} /> : <tr>{table.head.map((h, k) => <th key={k} scope="col">{h}</th>)}</tr>}</thead>
        <tbody>{table.rows.map((row, r) => <tr key={r}>{row.map((cell, k) => <td key={k}>{cell}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}
