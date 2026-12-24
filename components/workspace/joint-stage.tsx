"use client";

import { useMemo, useState } from "react";
import {
  adherendName, adhesiveLine, adhesiveName, besideTable, forcesTable, JOINT_IS, JOINT_LEAVES_OUT, jointCheckSaid, jointHeadline, jointTotals, meshesTable, TEMPERATURE_IS, temperatureLines, temperatureTable, COMBINED_IS, THROUGH_BOUNDS, transverseLines, thicknessesSaid, thicknessLine, notAStrength, stateOf, stepLoadsTable, strainSaid, yieldedSaid, loadStated, type JointAnswer, type JointBasis, type JointCheck, type JointReport, BREAKS_LEAVE_OUT, breakLines, basisWords, combinedLines, type JointThickness, stateLoadSaid, type JointAdhesiveAnswer, type JointState, type JointTable, type JointTableShown, ownAxis, positionHead, positionOf,
} from "@/lib/joint";
import { readSolidView } from "@/lib/joint-solid";
import { JointSolid3D } from "./joint-solid-3d";
import { shown, unitText } from "@/lib/repair";
import { axisTicks } from "./repair-drawings";
import { EnvelopeChart, JointDrawing, LEFT, RIGHT, ShearChart, ShownTable, StationsTable, ThicknessChart, WIDTH } from "./joint-figures";
import { DetailsToggle, Slot, useCanvasSlots } from "./canvas-slots";
import { useJoint } from "./joint-context";
import { AnswerBasis } from "./answer-basis";

type Basis = JointBasis;
/** What the answer is and what it leaves out, before any number (ADR-0184). */
export function JointScope({ testId = "joint-scope" }: { testId?: string }) {
  return (
    <div className="joint-scope" data-testid={testId}>
      <p>{JOINT_IS}</p>
      <p className="studio-hint">Not in it:</p>
      <ul>{JOINT_LEAVES_OUT.map((line) => <li key={line}>{line}</li>)}</ul>
    </div>
  );
}

const HAND = "#d7dade", SOLID = "#4f9cff";

/** The bond's shear along the joint by hand and by the solid model (ADR-0231 amendment 5): the hand answer's curve where the page
 * holds it for the load the check was run at, the solid's mean shear brick column by brick column, and both at the places the
 * report sets side by side. */
function BesideChart({ check, report }: { check: JointCheck; report: JointReport }) {
  const { solid, beside } = check.report;
  if (!solid || !beside) return null;
  const stress = unitText(check.report.units.stress), length = unitText(check.report.units.length);
  const height = 230, top = 14, bottom = 30;
  const adhesive = report.adhesives[check.report.adhesive.number - 1] ?? null;
  const state = adhesive ? stateOf(adhesive, check.report.load_is === "the load stated" ? "load" : "limit") : null;
  const sameLoad = state !== null && Math.abs(Math.abs(state.load) - Math.abs(check.report.load)) <= 1e-6 * Math.abs(check.report.load);
  const hand = sameLoad && state ? state.curve.map((c) => ({ x: c.x, shear: c.shear })) : beside.places.map((p) => ({ x: p.x, shear: p.hand }));
  const all = [...hand.map((c) => c.shear), ...solid.along.map((c) => c.shear)];
  const low = Math.min(0, ...all), high = Math.max(0, ...all);
  const pad = (high - low || 1) * 0.06;
  const lowest = low < 0 ? low - pad : 0, highest = high + pad;
  const total = beside.places[beside.places.length - 1].x;
  const X = (x: number) => LEFT + (x / total) * (WIDTH - LEFT - RIGHT);
  const Y = (v: number) => top + (1 - (v - lowest) / (highest - lowest)) * (height - top - bottom);
  const ends = beside.places.filter((p) => p.at !== "inside");
  const line = (points: { x: number; shear: number }[]) => points.map((c) => `${X(c.x).toFixed(1)},${Y(c.shear).toFixed(1)}`).join(" ");
  return (
    <>
      <svg viewBox={`0 0 ${WIDTH} ${height}`} className="wing-svg repair-svg" role="img" data-testid="joint-beside-chart"
        aria-label={`The bond's shear stress along the joint, in ${stress}, by hand and as the solid model's mean through the bondline and across the width`}>
        {axisTicks(lowest, highest).map((t) => (
          <g key={t}>
            <line x1={LEFT} x2={WIDTH - RIGHT} y1={Y(t)} y2={Y(t)} className={t === 0 ? "repair-zero" : "wing-grid"} />
            <text x={LEFT - 6} y={Y(t) + 4} textAnchor="end" className="wing-label wing-label-small">{shown(t, 3)}</text>
          </g>
        ))}
        <text x={12} y={top + (height - top - bottom) / 2} className="wing-label wing-label-small" textAnchor="middle" transform={`rotate(-90 12 ${top + (height - top - bottom) / 2})`}>{stress}</text>
        {[{ x: 0 }, ...ends.filter((p) => p.at === "end")].map((b, k, list) => (
          <g key={k}>
            <line x1={X(b.x)} x2={X(b.x)} y1={top} y2={height - bottom} className="repair-boundary" />
            <text x={X(b.x)} y={height - bottom + 15} textAnchor={k === 0 ? "start" : k === list.length - 1 ? "end" : "middle"} className="wing-label wing-label-small">{shown(b.x, 3)}</text>
          </g>
        ))}
        <text x={WIDTH - RIGHT} y={height - 2} textAnchor="end" className="wing-label wing-label-small">{length} from the joint&apos;s start</text>
        <polyline points={line(hand)} fill="none" stroke={HAND} strokeWidth={1.6} strokeDasharray="5 4" strokeLinejoin="round" data-series="hand" />
        <polyline points={line(solid.along)} fill="none" stroke={SOLID} strokeWidth={2} strokeLinejoin="round" data-series="solid" />
        {beside.places.map((p, k) => (
          <g key={k}>
            <circle cx={X(p.x)} cy={Y(p.hand)} r={3} fill="none" stroke={HAND} strokeWidth={1.4} />
            <circle cx={X(p.x)} cy={Y(p.solid)} r={3} fill={SOLID} />
          </g>
        ))}
      </svg>
      <p className="wing-legend repair-chart-key joint-beside-key" data-testid="joint-beside-key">
        <span><span className="wing-swatch repair-swatch-line" style={{ borderTopColor: HAND, borderTopStyle: "dashed" }} />By hand</span>
        <span><span className="wing-swatch repair-swatch-line" style={{ borderTopColor: SOLID }} />Solid model, mean through the bondline and across the width</span>
        <span>Marked where the two are set side by side.</span>
      </p>
    </>
  );
}

/** The check of the hand answer by the solid model, in the page's column (ADR-0231 amendment 5): the model as it was solved, then
 * the two answers side by side. Shown for the joint it was run on; once the joint changes, only that it no longer applies. */
function CheckedViews({ check, current, report }: { check: JointCheck; current: boolean; report: JointReport }) {
  const view = useMemo(() => readSolidView(check.report.view), [check]);
  const names = useMemo(() => ({ load_in: adherendName(report, "load_in"), load_out: adherendName(report, "load_out") }), [report]);
  if (!current) return <p className="studio-muted" data-testid="joint-check-stale">The joint has changed since its hand answer was checked by the solid model. Ask for the check again to see it for this joint.</p>;
  if (!check.report.solid || !check.report.beside) return null;
  return (
    <>
      {view ? (
        <figure className="wing-figure">
          <h3>The solid model as it was solved{check.report.adhesive.name ? `, with ${check.report.adhesive.name}` : ""}</h3>
          <JointSolid3D view={view} report={check.report} names={names} />
        </figure>
      ) : null}
      <figure className="wing-figure" data-testid="joint-beside">
        <h3>The bond&apos;s shear stress: by hand and by the solid model</h3>
        <BesideChart check={check} report={report} />
      </figure>
    </>
  );
}

/** The centre of the joint's page (ADR-0184): what the answer is and leaves out, the joint drawn from its side, and each adhesive's
 * shear stress along it, under the load or at its own elastic limit; the short answer in the card and the tables under Details.
 * Every number is the engine's; the page draws and words. */
export function JointStage() {
  const { answer, stale, working, problem, checked, basis, empty, opened, restart } = useJoint();
  if (empty && opened) {
    return (
      <div className="studio-panel wing-stage wing-waiting" data-testid="joint-stage" data-state="empty">
        <h2>No joint yet</h2>
        <p>State it in the chat, fill it in on the model tree, or start from an example and change it.</p>
        <button type="button" className="studio-button" onClick={restart} data-testid="joint-example">Start from the example</button>
        <JointScope />
      </div>
    );
  }
  if (!answer) {
    return (
      <div className="studio-panel wing-stage wing-waiting" data-testid="joint-stage" data-state="waiting">
        <JointScope />
        <p className={problem ? "studio-alert" : "studio-muted"} role={problem ? "alert" : "status"}>{problem || (working ? "Working the joint…" : "The joint appears here.")}</p>
      </div>
    );
  }
  return <Answer answer={answer} stale={stale} problem={problem} checked={checked} basis={basis} />;
}

function Answer({ answer, stale, problem, checked, basis: workedWith }: { answer: JointAnswer; stale: boolean; problem: string;
  checked: { check: JointCheck; current: boolean } | null; basis: (string | null)[] }) {
  const { report, joint } = answer;
  const slots = useCanvasSlots();
  const hasLoad = report.adhesives.some((a) => a.at_load !== null);
  const [asked, setBasis] = useState<Basis>("load");
  const limits = report.adhesives.some((a) => a.at_limit !== null);
  const failures = report.adhesives.some((a) => a.at_failure);
  // a load past the one every adhesive fails at has no state: the joint is shown where it fails
  const past = report.adhesives.some((a) => typeof a.past_failure === "number");
  const bases: { key: Basis; label: string }[] = [...(hasLoad ? [{ key: "load" as const, label: !report.temperature ? "Under the load" : loadStated(report) === undefined ? "After the temperature change" : "Under the load and the change" }] : []), ...(limits ? [{ key: "limit" as const, label: "At each elastic limit" }] : []),
    ...(failures ? [{ key: "failure" as const, label: "At failure" }] : [])];
  const basis: Basis = bases.some((b) => b.key === asked) ? asked : past ? "failure" : "limit";
  const yielding = report.adhesives.map((a, i) => ({ a, i, state: stateOf(a, basis) })).filter((s) => s.state?.yielded?.length);
  const check = checked?.current && !stale ? checked.check : null;
  const said = check ? jointCheckSaid(check) : null;
  return (
    <div className="wing-stage wing-canvas repair-canvas joint-canvas" data-testid="joint-stage" data-state={stale ? "stale" : "current"}>
      <div className="repair-views">
        <JointScope />
        {checked ? <CheckedViews check={checked.check} current={checked.current && !stale} report={report} /> : null}
        <figure className="wing-figure">
          <h3>The joint from its side</h3>
          <JointDrawing joint={joint} report={report} />
        </figure>
        <figure className="wing-figure">
          <h3>The adhesive&apos;s shear stress along the joint</h3>
          {bases.length > 1 ? (
            <div className="cv-seg wing-stage-switch" role="group" aria-label="Which load the stresses are shown at">
              {bases.map((b) => <button key={b.key} type="button" aria-pressed={basis === b.key} onClick={() => setBasis(b.key)} data-testid={`joint-basis-${b.key}`}>{b.label}</button>)}
            </div>
          ) : null}
          <ShearChart report={report} basis={basis} />
        </figure>
        {report.adhesives.some((a) => a.breaks) ? (
          <figure className="wing-figure" data-testid="joint-breaks">
            <h3>What fails first</h3>
            {report.adhesives.map((a, i) => (
              <div key={i}>{report.adhesives.length > 1 ? <p className="studio-hint">{adhesiveName(a, i)}</p> : null}
                <ul className="joint-check-words">{breakLines(a, report).map((line) => <li key={line}>{line}</li>)}</ul></div>
            ))}
            <p className="studio-hint">{BREAKS_LEAVE_OUT}</p>
          </figure>
        ) : null}
        {report.temperature ? (
          <figure className="wing-figure" data-testid="joint-temperature">
            <h3>The temperature change{loadStated(report) === undefined ? "" : " and the load"}</h3>
            {report.adhesives.map((a, i) => (
              <div key={i}>{report.adhesives.length > 1 ? <p className="studio-hint">{adhesiveName(a, i)}</p> : null}
                <ul className="joint-check-words">{temperatureLines(a, report).map((line) => <li key={line}>{line}</li>)}</ul></div>
            ))}
            <p className="studio-hint">{TEMPERATURE_IS}</p>
          </figure>
        ) : null}
        {report.adhesives.some((a) => a.interaction) ? (
          <figure className="wing-figure" data-testid="joint-two-loads">
            <h3>The load along the joint and the shear load together</h3>
            {report.adhesives.map((a, i) => <EnvelopeChart key={i} answer={a} index={i} report={report} />)}
            <p className="studio-hint">{COMBINED_IS}</p>
          </figure>
        ) : null}
        {report.adhesives.some((a) => a.transverse) ? (
          <figure className="wing-figure" data-testid="joint-transverse">
            <h3>The adherends&apos; shear through their thickness</h3>
            {report.adhesives.map((a, i) => (
              <div key={i}>{report.adhesives.length > 1 ? <p className="studio-hint">{adhesiveName(a, i)}</p> : null}
                <ul className="joint-check-words">{transverseLines(a, report).map((line) => <li key={line}>{line}</li>)}</ul></div>
            ))}
            <p className="studio-hint">{THROUGH_BOUNDS}</p>
          </figure>
        ) : null}
        {report.adhesives.some((a) => a.bondline) ? (
          <figure className="wing-figure" data-testid="joint-bondline">
            <h3>Against the bondline&apos;s thickness</h3>
            <ThicknessChart report={report} />
            {report.adhesives.some((a) => typeof a.bondline?.[0]?.ratio === "number") ? <ThicknessChart report={report} ratio /> : null}
            {report.adhesives.map((a, i) => (
              <ul key={i} className="joint-check-words">{thicknessesSaid(a.bondline ?? []).map((row) => <li key={row.thickness}>{report.adhesives.length > 1 ? `${adhesiveName(a, i)}: ` : ""}{thicknessLine(row, report)}.</li>)}</ul>
            ))}
          </figure>
        ) : null}
        {yielding.length ? (
          <figure className="wing-figure">
            <h3>The adhesive&apos;s shear strain along the joint</h3>
            <ShearChart report={report} basis={basis} strain />
            {yielding.map(({ a, i, state }) => (
              <p key={i} className="studio-hint" data-testid="joint-yielded">{report.adhesives.length > 1 ? `${adhesiveName(a, i)}: ` : ""}It has {yieldedSaid(state!, report)}.
                {" "}The largest shear strain is {strainSaid(state!.peak_strain!.value)}; the adhesive yields at {strainSaid(a.strains!.elastic)} and fails at {strainSaid(a.strains!.failure)}.</p>
            ))}
          </figure>
        ) : null}
      </div>
      <Slot name="answer">
        <section className="wing-answer cv-answer-short" data-testid="joint-answer">
          {problem ? <p className="studio-alert" role="alert">{problem} The results shown are for the last joint that could be worked.</p> : null}
          <AnswerBasis lines={workedWith} />
          <p className="cv-verdict" data-testid="joint-headline">{jointHeadline(report)}{stale ? " (updating for your last change)" : ""}</p>
          {report.adhesives.map((a, i) => (
            <p key={i} className="cv-answer-note" data-testid="joint-adhesive-line">{report.adhesives.length > 1 ? `${adhesiveName(a, i)}: ` : ""}{adhesiveLine(a, report)}.</p>
          ))}
          {jointTotals(report) ? <p className="cv-answer-note" data-testid="joint-totals">{jointTotals(report)}.</p> : null}
          {limits ? <p className="cv-answer-note" data-testid="joint-not-strength">{notAStrength(report)}</p> : null}
          {said ? <p className="cv-answer-note" data-testid="joint-check-line">{said.heading}.</p> : null}
          <div className="cv-answer-actions">
            {slots ? <DetailsToggle open={slots.details} onToggle={slots.setDetails} /> : null}
          </div>
        </section>
      </Slot>
      <Slot name="details">
        <section className="studio-panel wing-answer" data-testid="joint-answer-full">
          <p className="cv-eyebrow">Bonded joint · the bondline by hand</p>
          <h2>{jointHeadline(report)}</h2>
          <JointScope testId="joint-scope-details" />
        </section>
        <section className="studio-panel">
          <h3>Shear stress at the places reported</h3>
          <StationsTable report={report} basis={basis} />
        </section>
        <section className="studio-panel">
          <h3>Forces at the steps&apos; boundaries</h3>
          <ShownTable table={forcesTable(report, basis)} testId="joint-forces" />
          <ShownTable table={forcesTable(report, basis, "shear")} testId="joint-shear-forces" />
        </section>
        {report.temperature ? (
          <section className="studio-panel">
            <h3>The temperature change&apos;s part of the stress</h3>
            {report.adhesives.map((a, i) => <ShownTable key={i} table={temperatureTable(a, i, report)} testId="joint-temperature-table" />)}
          </section>
        ) : null}
        {check && said ? (
          <section className="studio-panel" data-testid="joint-check-details">
            <h3>The hand answer checked by the solid model</h3>
            <ul className="joint-check-words">{said.lines.map((line, k) => <li key={k}>{line}</li>)}</ul>
            <ShownTable table={besideTable(check.report)} testId="joint-beside-table" />
            <ShownTable table={meshesTable(check.report)} testId="joint-meshes-table" />
          </section>
        ) : null}
        {stepLoadsTable(report, basis) ? (
          <section className="studio-panel">
            <h3>The load each step passes</h3>
            <ShownTable table={stepLoadsTable(report, basis)} testId="joint-step-loads" />
          </section>
        ) : null}
      </Slot>
    </div>
  );
}
