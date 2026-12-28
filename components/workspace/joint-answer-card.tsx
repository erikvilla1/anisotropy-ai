"use client";

/** A bonded joint's answer in its conversation (ADR-0184 amendment 31): the words, how the joint was read, its shear along the bond, and
 * the values and the working folded under them. Drawn from what was kept with the answer, so it stays as it was given. */

import type { ReactNode } from "react";
import dynamic from "next/dynamic";
import { CATEGORICAL } from "@/lib/studio-colors";
import {
  adherendName, adhesiveName, basisWords, combinedLines, isDouble, wholeSaid, JOINT_IS, JOINT_LEAVES_OUT, jointIs, jointLeavesOut, JOINT_UNIT_LABELS, loadStated, positionOf, stateLoadSaid, stateOf,
  type JointBasis, type JointReport, type JointState, type JointTable,
} from "@/lib/joint";
import { asksBondlineRatio, type JointQuestion, type JointSaid } from "@/lib/joint-chat";
import { cardMethod, cardAnswers, equationsShown, figuresAt, figuresOf, jointWorking, valueRows, type JointDrawn, type JointForm, type JointWorked } from "@/lib/joint-card";
import type { Uncounted } from "@/lib/safety-factor";
import { keepUnits } from "@/lib/number-format";
import { cardTellsLoad, jointLoadTaken, type ValuesUsed } from "@/lib/load-taken";
import { shown, unitText } from "@/lib/repair";
import { AnswerCard } from "./answer-card";
import { CardFigure, CardPlot, useWidth, type PlotSeries } from "./card-plot";
import { EnvelopeChart, ShownTable, StationsTable, ThicknessChart } from "./joint-figures";

const Typeset = dynamic(() => import("./formula-math").then((module) => module.FormulaMath), { ssr: false, loading: () => <span className="chat-note">…</span> });

const LOAD_IN = "#6b7480", LOAD_OUT = "#a7aeb8", GLUE = "#d9a03f";
type Whole = { length: number; load_in_thickness: number; load_out_thickness: number };
const words = (text: string, room: number): string => { const fits = Math.max(4, Math.floor(room / 6.2)); return text.length > fits ? `${text.slice(0, fits - 1).trimEnd()}…` : text; };

/** How the joint was read: its two parts side by side with the bond between them, each step's length to scale and each thickness drawn
 * larger than it is, with the load as it was stated. */
export function JointSketch({ joint, report, tall = 1, testId = "joint-sketch" }: { joint: JointTable; report: JointReport; tall?: number; testId?: string }) {
  const [box, W] = useWidth();
  const steps = joint.steps as Whole[];
  if (!steps.length || steps.some((s) => [s.length, s.load_in_thickness, s.load_out_thickness].some((v) => typeof v !== "number"))) return null;
  const unit = JOINT_UNIT_LABELS[joint.units], one = steps.length === 1, deep = 38 * tall, middle = deep + 36, H = 2 * deep + 108;
  const total = steps.reduce((sum, s) => sum + s.length, 0), thickest = Math.max(...steps.flatMap((s) => [s.load_in_thickness, s.load_out_thickness]));
  const L = W * 0.27, R = W * 0.73, X = (x: number) => L + (x / total) * (R - L), T = (t: number) => Math.max(5, (t / thickest) * deep);
  const starts = steps.map((_, k) => steps.slice(0, k).reduce((sum, s) => sum + s.length, 0));
  const tail = W * 0.13, load = joint.applied?.load, shear = joint.applied?.shear, last = steps[steps.length - 1];
  const inn = (report.adherends.load_in ?? (joint.doubler ? "part under the doubler" : "load in")), out = (report.adherends.load_out ?? (joint.doubler ? "doubler" : "load out"));
  const outline = (side: "in" | "out") => { // one outline for each part, stepping where its thickness does, running on past the bond where the load is
    const y = (s: Whole) => (side === "in" ? middle + 2 + T(s.load_in_thickness) : middle - 2 - T(s.load_out_thickness)), base = side === "in" ? middle + 2 : middle - 2;
    const from = side === "in" ? L - tail : L, to = side === "in" ? (joint.doubler ? R + tail : R) : joint.doubler ? R : R + tail;
    const edge = steps.flatMap((s, k) => [[side === "in" && !k ? from : X(starts[k]), y(s)], [k === steps.length - 1 ? to : X(starts[k] + s.length), y(s)]]);
    return `M${from} ${base}${edge.map(([x, at]) => `L${x.toFixed(1)} ${at.toFixed(1)}`).join("")}L${to} ${base}Z`;
  };
  const arrow = (x: number, y: number, way: 1 | -1) => <path d={`M${x} ${y}h${way * 26}m${way * -7} -4l${way * 7} 4l${way * -7} 4`} className="ac-arrow" />;
  const yIn = middle + 2 + T(steps[0].load_in_thickness) / 2, yOut = joint.doubler ? middle + 2 + T(last.load_in_thickness) / 2 : middle - 2 - T(last.load_out_thickness) / 2, pull = load === undefined || load >= 0;
  const lengths = steps.length <= 6 && steps.every((s) => X(s.length) - X(0) > 34);
  const glue = joint.adhesives.length === 1 && typeof joint.adhesives[0].thickness === "number" ? `adhesive ${shown(joint.adhesives[0].thickness, 6)} ${unit.length}` : `${joint.adhesives.length} adhesives, each on its own`;
  const beside = R + 13 + glue.length * 6.4 <= W; // else under the plate's end, clear of it
  if (isDouble(joint)) return <div className="ac-plot" ref={box}><DoubleSketch {...{ joint, report, steps, W, H, L, R, X, starts, tail, deep, total, glue, testId, lengths }} /></div>;
  return (
    <div className="ac-plot" ref={box}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" data-testid={testId}
        aria-label={`How the joint was read, from its side: ${inn} and ${out} bonded over ${shown(total)} ${unit.length}${one ? "" : ` in ${steps.length} steps`}`}>
        <path d={outline("in")} fill={LOAD_IN} /><path d={outline("out")} fill={LOAD_OUT} />
        <rect x={L} y={middle - 2} width={R - L} height={4} fill={GLUE} />
        {load ? <>{arrow(pull ? L - tail - 6 : L - tail - 32, yIn, pull ? -1 : 1)}{arrow(pull ? R + tail + 6 : R + tail + 32, yOut, pull ? 1 : -1)}
          <text x={R + tail + 19} y={yOut + 20} textAnchor="middle">{shown(Math.abs(load))}</text><text x={L - tail - 19} y={yIn + 20} textAnchor="middle">{shown(Math.abs(load))}</text></> : null}
        <text x={L} y={middle - deep - 12} className="ac-strong">{words(`${out}${one ? `, ${shown(last.load_out_thickness, 6)} ${unit.length}` : ""}`, R - L + tail)}</text>
        <text x={L - tail} y={middle + deep + 20} className="ac-strong">{words(`${inn}${one ? `, ${shown(steps[0].load_in_thickness, 6)} ${unit.length}` : ""}`, R - L + tail)}</text>
        <path d={`M${R - 8} ${middle}L${beside ? `${R + 10} ${middle + 26}` : `${R + 8} ${middle + deep + 9}`}`} stroke={GLUE} />
        {beside ? <text x={R + 13} y={middle + 38}>{glue}</text> : <text x={W} y={middle + deep + 20} textAnchor="end">{glue}</text>}
        {steps.map((s, k) => <path key={k} d={`M${X(starts[k]).toFixed(1)} ${H - 41}v10M${X(starts[k] + s.length).toFixed(1)} ${H - 41}v10M${X(starts[k]).toFixed(1)} ${H - 36}H${X(starts[k] + s.length).toFixed(1)}`} className="ac-size" />)}
        {lengths && !one ? steps.map((s, k) => <text key={k} x={X(starts[k] + s.length / 2)} y={H - 18} textAnchor="middle">{shown(s.length, 6)}</text>) : null}
        <text x={(L + R) / 2} y={H - (lengths && !one ? 3 : 16)} textAnchor="middle" className="ac-strong">{one ? `${joint.doubler ? "doubler" : "overlap"} ${shown(total)} ${unit.length}` : `${steps.length} steps, ${shown(total)} ${unit.length} in all`}</text>
        {shear ? <text x={W - 6} y={14} textAnchor="end">in-plane shear {shown(Math.abs(shear))}</text> : null}
      </svg>
    </div>
  );
}

/** A double lap as it was read: the part in the middle, one of the other on each of its faces with a bond between them, and the load on the
 * one end against its two shares on the other (the engine's `load_each`). */
function DoubleSketch({ joint, report, steps, W, H, L, R, X, starts, tail, deep, total, glue, testId, lengths }: { joint: JointTable; report: JointReport; steps: Whole[]; W: number; H: number; L: number; R: number;
  X: (x: number) => number; starts: number[]; tail: number; deep: number; total: number; glue: string; testId: string; lengths: boolean }) {
  const unit = JOINT_UNIT_LABELS[joint.units], one = steps.length === 1, C = deep + 36, G = 4, inside = joint.middle === "load_in";
  const mid = (s: Whole) => (inside ? s.load_in_thickness : s.load_out_thickness), out = (s: Whole) => (inside ? s.load_out_thickness : s.load_in_thickness);
  const per = deep / Math.max(...steps.map((s) => mid(s) / 2 + out(s))), M = (s: Whole) => Math.max(3, (mid(s) / 2) * per), O = (s: Whole) => Math.max(5, out(s) * per);
  const inner = report.adherends[inside ? "load_in" : "load_out"] ?? "middle part", outer = report.adherends[inside ? "load_out" : "load_in"] ?? (joint.doubler ? "doubler" : "outer part");
  const load = joint.applied?.load, pull = load === undefined || load >= 0, shear = joint.applied?.shear;
  // the load-in part runs on past the bond at its start, the load-out one at its end
  const run = (loadIn: boolean, k: number): [number, number] => [loadIn && !k ? L - tail : X(starts[k]), loadIn === !!joint.doubler && k === steps.length - 1 ? R + tail : X(starts[k] + steps[k].length)];
  const strip = (loadIn: boolean, low: (s: Whole) => number, high: (s: Whole) => number) => { // the way along one face and back along the other
    const go = steps.flatMap((s, k) => run(loadIn, k).map((x): [number, number] => [x, high(s)])), back = steps.flatMap((s, k) => run(loadIn, k).map((x): [number, number] => [x, low(s)])).reverse();
    return `M${[...go, ...back].map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join("L")}Z`;
  };
  const arrow = (x: number, y: number, way: 1 | -1) => <path key={`${x}${y}`} d={`M${x} ${y}h${way * 26}m${way * -7} -4l${way * 7} 4l${way * -7} 4`} className="ac-arrow" />;
  const left = pull ? L - tail - 6 : L - tail - 32, right = pull ? R + tail + 6 : R + tail + 32, atStart = steps[0], atEnd = steps[steps.length - 1];
  const free = inside ? atEnd : atStart, away = C + M(free) + G + O(free) / 2, near = 2 * C - away, outX = inside ? right : left, inX = inside ? left : right, wayIn = (inside === pull ? -1 : 1) as 1 | -1;
  const label = (name: string, t: number) => `${name}${one ? ` ${shown(t, 6)} ${unit.length}` : ""}`, room = R - L + tail - 14;
  const deepest = Math.max(...steps.map((s) => M(s) + G + O(s))), fits = Math.min(...steps.map((s) => Math.min(2 * M(s), O(s)))) >= 15, dark = inside ? "#0d0d0d" : "#fff", light = inside ? "#fff" : "#0d0d0d";
  const outMid = joint.doubler ? (L + R) / 2 : ((inside ? L : L - tail) + (inside ? R + tail : R)) / 2, inMid = ((inside ? L - tail : L) + (inside ? R : R + tail)) / 2;
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" data-testid={testId} data-double="true"
      aria-label={`How the joint was read, from its side: ${joint.doubler ? `${inner} with a doubler on each face` : `a double lap, ${inner} between two of ${outer}`}, bonded over ${shown(total)} ${unit.length} on both faces${one ? "" : ` in ${steps.length} steps`}`}>
      <path d={strip(inside, (s) => C - M(s), (s) => C + M(s))} fill={inside ? LOAD_IN : LOAD_OUT} data-part="middle" />
      {([1, -1] as const).map((up) => <g key={up}>
        <path d={strip(!inside, (s) => C + up * (M(s) + G), (s) => C + up * (M(s) + G + O(s)))} fill={inside ? LOAD_OUT : LOAD_IN} data-part="outer" />
        {steps.map((s, k) => <rect key={k} x={X(starts[k])} width={X(starts[k] + s.length) - X(starts[k])} y={up > 0 ? C + M(s) : C - M(s) - G} height={G} fill={GLUE} />)}
      </g>)}
      {load ? <>{arrow(inX, C, wayIn)}{joint.doubler ? arrow(outX, C, -wayIn as 1 | -1) : <>{arrow(outX, near, -wayIn as 1 | -1)}{arrow(outX, away, -wayIn as 1 | -1)}</>}
        <text x={inside ? L - tail - 19 : R + tail + 19} y={C + 20} textAnchor="middle">{shown(Math.abs(load))}</text>
        {joint.doubler ? <text x={R + tail + 19} y={C + 20} textAnchor="middle">{shown(Math.abs(load))}</text> : typeof report.load_each === "number" ? <text x={inside ? Math.min(R + tail + 19, W - 30) : Math.max(L - tail - 19, 30)} y={C + 4} textAnchor="middle">{shown(Math.abs(report.load_each))} each</text> : null}</> : null}
      {fits ? <><text x={inMid} y={C + 4} textAnchor="middle" style={{ fill: light }}>{words(label(inner, mid(steps[0])), room)}</text>
        {[near, away].map((y) => <text key={y} x={outMid} y={y + 4} textAnchor="middle" style={{ fill: dark }}>{words(label(outer, out(steps[0])), room)}</text>)}</>
        : <><text x={inside ? L : L - tail} y={C - deepest - 12} className="ac-strong">{words(label(`two of ${outer}`, out(steps[0])), R - L + tail)}</text>
          <text x={inside ? L - tail : R + tail} y={C + deepest + 18} textAnchor={inside ? "start" : "end"} className="ac-strong">{words(label(inner, mid(steps[0])), R - L + tail)}</text></>}
      <path d={`M${R - 8} ${C - M(atEnd) - G / 2}L${R + 6} ${C - deepest - 8}`} stroke={GLUE} />
      <text x={Math.min(R + 8, W - glue.length * 6.4)} y={C - deepest - 12}>{glue}</text>
      {steps.map((s, k) => <path key={k} d={`M${X(starts[k]).toFixed(1)} ${H - 41}v10M${X(starts[k] + s.length).toFixed(1)} ${H - 41}v10M${X(starts[k]).toFixed(1)} ${H - 36}H${X(starts[k] + s.length).toFixed(1)}`} className="ac-size" />)}
      {lengths && !one ? steps.map((s, k) => <text key={k} x={X(starts[k] + s.length / 2)} y={H - 18} textAnchor="middle">{shown(s.length, 6)}</text>) : null}
      <text x={(L + R) / 2} y={H - (lengths && !one ? 3 : 16)} textAnchor="middle" className="ac-strong">{one ? `${joint.doubler ? "doubler" : "overlap"} ${shown(total)} ${unit.length}` : `${steps.length} steps, ${shown(total)} ${unit.length} in all`}</text>
      {shear ? <text x={W - 6} y={14} textAnchor="end">in-plane shear {shown(Math.abs(shear))}</text> : null}
    </svg>
  );
}

const boundsOf = (state: JointState) => state.boundaries.map((b) => ({ x: b.x, label: shown(positionOf(b), 3) }));

/** The adhesive's shear along the bond at the load the answer is given at, held against its strength, with the values at the bond's two
 * ends and the largest marked; under one adhesive alone, the smallest inside too, which is what the middle carries. */
export function BondShear({ worked, basis, strain = false, parts = false, tall, testId = strain ? "joint-card-strain" : "joint-card-shear" }: { worked: Pick<JointWorked, "joint" | "report">; basis: JointBasis; strain?: boolean;
  /** with each load's own part of the stress beside the whole (ADR-0184 amendments 22 and 24) */
  parts?: boolean; tall?: number; testId?: string }) {
  const { report, joint } = worked, stress = unitText(report.units.stress), length = unitText(report.units.length);
  const found = report.adhesives.map((a, i) => ({ a, i, state: stateOf(a, basis) })).filter((s): s is typeof s & { state: JointState } => s.state !== null && (!strain || !!s.state.strain_curve));
  if (!found.length) return null;
  const several = found.length > 1, { state } = found[0], curve = (s: JointState) => s.curve.map((c, k) => ({ x: c.x, y: strain ? s.strain_curve![k] : c.shear }));
  // the way the bond shears is a sign the engineer did not ask for: one adhesive that shears one way is drawn upward
  const down = !strain && !several && state.curve.every((c) => c.shear <= 0), up = (y: number) => (down ? -y : y);
  const own = (s: typeof found[number], name: string, part: string, dash: string, points: { x: number; y: number }[]): PlotSeries => ({ name: several ? `${adhesiveName(s.a, s.i)}, ${name}` : name, part, dash, color: CATEGORICAL[s.i % CATEGORICAL.length], points: points.map((p) => ({ x: p.x, y: up(p.y) })) });
  const series: PlotSeries[] = [...found.map((s) => ({ name: `${adhesiveName(s.a, s.i)}${parts && basis !== "load" ? ` at ${stateLoadSaid(s.state, report)}` : ""}`, color: CATEGORICAL[s.i % CATEGORICAL.length], points: curve(s.state).map((p) => ({ x: p.x, y: up(p.y) })) })),
    ...(!parts || strain ? [] : found.flatMap((s) => [
      ...([["along", "from the load along the joint", "7 4"], ["across", "from the shear load", "2 3"]] as const).filter(([part]) => typeof s.state.curve[0]?.[part] === "number")
        .map(([part, name, dash]) => own(s, name, part, dash, s.state.curve.map((c) => ({ x: c.x, y: c[part]! })))),
      ...(s.a.temperature && s.state.load !== 0 ? [own(s, "from the temperature change alone", "temperature", "7 4", s.state.curve.map((c, k) => ({ x: c.x, y: s.a.temperature!.curve[k] })))] : [])]))];
  const points = series[0].points, ends = [points[0], points[points.length - 1]], most = points.reduce((best, p) => (Math.abs(p.y) > Math.abs(best.y) * (1 + 1e-9) ? p : best));
  const least = points.reduce((best, p) => (Math.abs(p.y) < Math.abs(best.y) ? p : best));
  const strength = joint.adhesives[found[0].i]?.shear_strength, level = (y: number) => !strain && typeof strength === "number" && Math.abs(Math.abs(y) - strength) < 0.02 * strength; // the line it is held against says that one, and would strike its number through
  const at = several ? [] : [...ends.filter((e) => !level(e.y)), ...(ends.includes(most) || level(most.y) ? [] : [most]), ...(!strain && ends.every((e) => Math.abs(least.x - e.x) > 0.2 * report.length) ? [least] : [])];
  return (
    <CardPlot testId={testId} tall={tall} series={series} bounds={boundsOf(state)} unit={strain ? "" : stress} across={`${length} along the bond`} position={(x) => x + positionOf(state.boundaries[0]) - state.boundaries[0].x}
      alt={`The adhesive's shear ${strain ? "strain" : `stress in ${stress}`} along the bond, ${basisWords(basis, several, adhesiveName(found[0].a, found[0].i), report)}`}
      limit={!strain && !several && typeof strength === "number" ? { value: strength, label: `adhesive yields, ${shown(strength, 6)} ${stress}` } : null}
      marks={at.map((p) => ({ x: p.x, y: p.y, text: shown(Math.abs(p.y), p === least ? 3 : undefined) }))} zones={several && !parts ? [] : found.flatMap((s) => (s.state.yielded ?? []).map((z) => ({ from: z.from, to: z.to, color: CATEGORICAL[s.i % CATEGORICAL.length] })))} />
  );
}

/** The load each part carries along the bond: it leaves one as it enters the other, and where their stretch differs the adhesive works. */
function PartForces({ report, basis }: { report: JointReport; basis: JointBasis }) {
  const state = report.adhesives[0] && stateOf(report.adhesives[0], basis);
  if (!state || state.curve.some((c) => typeof c.load_in_force !== "number" || typeof c.load_out_force !== "number")) return null; // an answer from before it was given
  const force = unitText(report.units.force), series = (["load_in", "load_out"] as const).map((side, k): PlotSeries => ({ name: adherendName(report, side), color: [CATEGORICAL[0], CATEGORICAL[3]][k],
    points: state.curve.map((c) => ({ x: c.x, y: c[`${side}_force`] as number })) }));
  return <CardPlot testId="joint-card-forces" series={series} bounds={boundsOf(state)} unit={force} across={`${unitText(report.units.length)} along the bond`}
    alt={`The load each part carries along the bond, in ${force}`} marks={[]} />;
}

/** The shear stress over the average along the bond, with the adherends' shear through their thickness and without it (ADR-0238), and with the other
 * share of each thickness some texts take. */
function ThroughShear({ report }: { report: JointReport }) {
  const t = report.adhesives[0]?.transverse, rows = t?.profile, state = report.adhesives[0]?.at_load ?? report.adhesives[0]?.at_limit;
  if (!t || !rows?.length || !state) return null;
  const line = (key: "with" | "without" | "other") => rows.map((r) => ({ x: r.x, y: r[key] })), share = (value: number) => `${shown(value, 3)} of each thickness`;
  return <CardPlot testId="joint-card-transverse" unit="times the average" bounds={boundsOf(state)} across={`${unitText(report.units.length)} along the bond`}
    series={[{ name: `With it, ${share(t.share)}`, points: line("with"), color: CATEGORICAL[0] }, { name: "Without it", points: line("without"), color: CATEGORICAL[1] }, { name: `With ${share(t.other.share!)}`, points: line("other"), color: CATEGORICAL[0], dash: "3 4" }]}
    alt="The adhesive's shear stress over its average along the bond, with the adherends' shear through their thickness and without it" />;
}

/** The equations the step loads are solved from, typeset with their numbers, and what each letter is (ADR-0238). */
function StepEquations({ report, index }: { report: JointReport; index: number }) {
  const shows = equationsShown(report, index);
  return shows ? (
    <div className="ac-equations" data-testid="joint-card-equations">
      <ShownTable testId="joint-card-constants" table={{ caption: "Each step's constants.", ...shows.constants }} />
      {shows.latex.map((line) => <Typeset key={line} latex={line} />)}
      {shows.notes.map((note) => <p key={note} className="ac-rest">{keepUnits(note)}</p>)}
    </div>
  ) : null;
}

function Values({ joint, engine, read, open }: { joint: JointTable; engine: string; read: string[]; open: boolean }) {
  return <>{open ? null : <dl className="ac-values" data-testid="joint-card-values">{valueRows(joint).map((r) => <div key={r.is}><dt>{r.is}</dt><dd>{r.value}</dd></div>)}</dl>}
    {read.map((line) => <p key={line} className="ac-rest" data-testid="joint-card-read">Read from your message: {line.replace(/^State the joint(?: anew)?: /, "")}.</p>)}
    <p className="ac-rest">Worked by our joint solver, version {engine}.</p></>;
}

/** The values a joint's answer was worked with, folded under it; `open`: they are listed in the answer's own text, and the fold holds what was read and
 * the solver's version. */
export const jointValuesFold = (joint: JointTable, engine: string, read: string[] = [], open = false) => ({ title: !open ? "Values" : read.length ? "Read from your message" : "Solver", testId: "joint-card-fold-values", body: <Values joint={joint} engine={engine} read={read} open={open} /> });
/** How the joint's load was taken, what the message's numbers were worked out to (`from`, empty only where another card of the reply says it) and, unless another card of the reply lists them, its values. */
export const jointUsed = (joint: JointTable, from: string[], report?: JointReport | null, open = true, varies?: Parameters<typeof jointLoadTaken>[2], before = false): ValuesUsed => ({ taken: jointLoadTaken(joint, report, varies), from, values: open ? valueRows(joint) : [], before });

function Working({ report, basis }: { report: JointReport; basis: JointBasis }) {
  return <>{report.adhesives.map((a, i) => {
    const work = jointWorking(report, basis, i);
    return work ? (
      <div key={i} className="ac-working">{work.lines.slice(0, i ? 1 : undefined).map((line) => <p key={line}>{line}</p>)}
        <ShownTable testId="joint-card-working" table={{ caption: "Each step as the solver works it.", head: work.head, rows: work.rows }} /></div>
    ) : null;
  })}</>;
}

export type JointCardAnswer = { said: JointSaid; form: JointForm; question: string };

/** `old` is said over an answer whose joint has changed since; `prose`, the explanation asked for, from our own pages. */
export function JointAnswerCard({ worked, answers, uncounted, prose, read = [], from, old, actions }: { /** what the message's numbers were worked out to, `workedOut` */ from: string[]; worked: JointWorked; answers: JointCardAnswer[]; /** what of the message it does not count */ uncounted?: Uncounted; prose?: { lines: string[]; from: string | null } | null;
  /** what was read of the message, a line each, with every value as it was written */
  read?: string[]; old?: ReactNode; actions?: ReactNode }) {
  const { report, joint } = worked, first = answers[0], basis = figuresAt(report, first?.question ?? "", first?.said.asks);
  const figures = figuresOf(report, answers.map((a) => ({ asks: a.said.asks as JointQuestion | undefined, form: a.form, question: a.question })));
  const stress = unitText(report.units.stress), force = unitText(report.units.force);
  const under = (at: JointBasis, unit: string) => { const state = report.adhesives[0] && stateOf(report.adhesives[0], at), said = state ? `at ${stateLoadSaid(state, report)}` : ""; return [unit, said].filter(Boolean).join(", "); };
  const draw = ({ figure, basis: at }: JointDrawn): ReactNode => {
    const key = `${figure} ${at}`;
    switch (figure) {
      case "sketch": return <CardFigure key={key} title="How I read it" note={`not to scale${loadStated(report) === undefined ? "" : `, load in ${force}`}`}><JointSketch joint={joint} report={report} /></CardFigure>;
      case "shear": return <CardFigure key={key} title="Shear in the bond" note={under(at, stress)}><BondShear worked={worked} basis={at} /></CardFigure>;
      case "strain": return <CardFigure key={key} title="Shear strain in the bond" note={under(at, "")}><BondShear worked={worked} basis={at} strain /></CardFigure>;
      case "forces": return <CardFigure key={key} title="Load each part carries" note={under(at, force)}><PartForces report={report} basis={at} /></CardFigure>;
      case "thickness": return <CardFigure key={key} title="Against the bondline's thickness"><ThicknessChart report={report} ratio={answers.some((a) => a.said.asks === "bondline" && asksBondlineRatio(report, a.question))} /></CardFigure>;
      case "transverse": return <CardFigure key={key} title="Shear in the bond over its average" note="the adherends shearing through their thickness, and not"><ThroughShear report={report} /></CardFigure>;
      case "equations": return report.adhesives.map((_, i) => (equationsShown(report, i) ? <CardFigure key={`${key} ${i}`} title={`The equations${report.adhesives.length > 1 ? `, ${adhesiveName(report.adhesives[i], i)}` : ""}`} wide><StepEquations report={report} index={i} /></CardFigure> : null));
      case "envelope": return <CardFigure key={key} title="The two loads together" note={force} wide>{report.adhesives.map((a, i) => (combinedLines(a, report).length ? <EnvelopeChart key={i} answer={a} index={i} report={report} /> : null))}</CardFigure>;
    }
  };
  const lists = cardTellsLoad(answers, report);
  const said = cardAnswers(answers.map((a) => a.said), report, uncounted);
  if (prose?.lines.length && said[0]) said[0] = { ...said[0], rest: [...prose.lines, ...(prose.from ? [prose.from] : []), ...said[0].rest.filter((line) => /factor of safety|not counted/.test(line))] };
  return (
    <AnswerCard testId="joint-card" answers={said} used={lists ? jointUsed(joint, from, report) : { taken: null, from, values: [] }} method={cardMethod(report)} figures={figures.length ? figures.map(draw) : null} old={old} actions={actions} folds={[
      jointValuesFold(joint, worked.engine_version, read, lists),
      ...(report.adhesives.some((_, i) => jointWorking(report, basis, i)) ? [{ title: "Steps", testId: "joint-card-fold-steps", body: <Working report={report} basis={basis} /> }] : []),
      ...(answers.some((a) => a.said.asks === "stations" || a.form === "curve") ? [{ title: "Every value along the bond", testId: "joint-card-fold-stations", body: <StationsTable report={report} basis={basis} /> }] : []),
      { title: "Assumptions", testId: "joint-card-fold-assumptions", body: <><p>{report ? jointIs(report) : JOINT_IS}</p>{wholeSaid(report) ? <p>{wholeSaid(report)}</p> : null}<p>Not in it:</p><ul>{(report ? jointLeavesOut(report) : JOINT_LEAVES_OUT).map((line) => <li key={line}>{line}</li>)}</ul></> }]} />
  );
}
