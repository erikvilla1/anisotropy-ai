"use client";

import { checkYours } from "@/lib/load-stands";
import { jointLoadTaken } from "@/lib/load-taken";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { CATEGORICAL } from "@/lib/studio-colors";
import {
  adherendName, bentReport, runsOnLine, adhesiveName, breaksLeaveOut, breakLines, adhesiveRows, besideTable, forcesTable, JOINT_IS, JOINT_LEAVES_OUT, jointIs, jointLeavesOut, jointCheckSaid, jointHeadline, jointLead, safetyLines,
  jointTotals, meshesTable, TEMPERATURE_IS, temperatureLines, temperatureTable, COMBINED_IS, THROUGH_BOUNDS, transverseLines,
  thicknessesSaid, thicknessLine, notAStrength, stateLoadSaid, stateOf, stepLoadsTable, strainSaid, yieldedSaid, loadStated, wholeSaid, type JointAnswer,
  type JointBasis, type JointCheck, type JointReport,
} from "@/lib/joint";
import { besideOf, cardMethod } from "@/lib/joint-card";
import { columnWords, nearestColumn, nearestOn, type JointPlace } from "@/lib/joint-links";
import { readSolidView } from "@/lib/joint-solid";
import { keepUnits } from "@/lib/number-format";
import { shown, unitText } from "@/lib/repair";
import { standsOn } from "@/lib/joint-stands";
import { settles, type Uncounted } from "@/lib/safety-factor";
import { AnswerBasis } from "./answer-basis";
import { DetailsToggle, Slot, useCanvasSlots } from "./canvas-slots";
import { CardPlot } from "./card-plot";
import { BondShear, JointSketch } from "./joint-answer-card";
import { useJoint } from "./joint-context";
import { EnvelopeChart, ShownTable, StationsTable, ThicknessChart } from "./joint-figures";
import { JointSolid3D } from "./joint-solid-3d";
import { useHover, useModelMarks } from "./model-mark";
import { StageMenu, StageTools, type MenuGroup } from "./stage-tools";

/** How tall the graph in the band under the model is drawn. */
const BAND = 164;
type Basis = JointBasis;
/** What the answer is and what it leaves out, before any number (ADR-0184). */
export function JointScope({ testId = "joint-scope", report }: { testId?: string; report?: JointReport }) {
  const whole = report ? wholeSaid(report) : null;
  return (
    <div className="joint-scope" data-testid={testId}>
      <p>{report ? jointIs(report) : JOINT_IS}</p>
      {whole ? <p data-testid="joint-whole">{whole}</p> : null}
      <p className="studio-hint">Not in it:</p>
      <ul>{(report ? jointLeavesOut(report) : JOINT_LEAVES_OUT).map((line) => <li key={line}>{line}</li>)}</ul>
    </div>
  );
}

const HAND = "#e8e8e8", SOLID = CATEGORICAL[0];

/** The bond's shear along the joint by hand and by the solid model (ADR-0231 amendment 5): the hand answer's curve where the page
 * holds it for the load the check was run at, and the solid's mean shear brick column by brick column. */
function BesideChart({ check, report, strength }: { check: JointCheck; report: JointReport; strength?: number }) {
  const { hover, picked, pick } = useModelMarks<unknown, unknown, JointPlace>();
  const x = useHover(hover, (h) => h?.part.x ?? null) ?? picked?.part.x ?? null, on = x === null ? null : nearestColumn(check.report, x);
  const beside = besideOf(check, report);
  if (!beside) return null;
  const down = [...beside.hand, ...beside.solid].every((p) => p.y <= 0), up = (y: number) => (down ? -y : y); // one that shears one way is drawn upward
  const hand = beside.hand.map((p) => ({ x: p.x, y: up(p.y) }));
  return (
    <CardPlot testId="joint-beside-chart" tall={BAND} cursor={on ? { x: on.x, y: up(on.shear), said: columnWords(check.report, on).line } : null}
      onCursor={(at) => { const next = at === null ? null : nearestColumn(check.report, at); if (hover.get()?.part.x !== next?.x) hover.set(next ? { part: { x: next.x } } : null); }}
      onPick={(at) => { const next = nearestColumn(check.report, at); if (next) pick({ part: { x: next.x } }); }} unit={beside.unit} across={`${beside.length} along the bond`} bounds={beside.ends.map((x) => ({ x, label: shown(x, 3) }))}
      alt={`The bond's shear stress along the joint, in ${beside.unit}, by hand and as the solid model's mean through the bondline and across the width`}
      limit={typeof strength === "number" ? { value: strength, label: `adhesive yields, ${shown(strength, 6)} ${beside.unit}` } : null}
      series={[{ name: "By hand", color: HAND, dash: "6 5", points: hand }, { name: "3D model", color: SOLID, points: beside.solid.map((p) => ({ x: p.x, y: up(p.y) })) }]} />
  );
}

/** The centre of the joint's page (ADR-0184; its look, ADR-0227 amendment 2): the joint over the whole of the model's area, as its solid
 * model was solved or from its side, and what else its answer holds one tap away; under it the short answer and the bond's shear along
 * the joint, under the load or at its own elastic limit; the tables under Details. Every number is the engine's; the page draws and
 * words. */
export function JointStage() {
  const { answer, stale, working, problem, checked, basis, empty, opened, restart, uncounted: left, stated } = useJoint(), uncounted: Uncounted = left || (stated?.open ? "factor" : false);
  if (empty && opened) {
    return (
      <div className="studio-panel wing-stage wing-waiting" data-testid="joint-stage" data-state="empty">
        <h2>No joint yet</h2>
        <p>State it in the chat, fill it in on the model tree, or start from an example and change it.</p>
        <button type="button" className="studio-button" onClick={restart} data-testid="joint-example">Start from the example</button>
      </div>
    );
  }
  if (!answer) {
    return (
      <div className="studio-panel wing-stage wing-waiting" data-testid="joint-stage" data-state="waiting">
        <p className={problem ? "studio-alert" : "studio-muted"} role={problem ? "alert" : "status"}>{problem || (working ? "Working the joint…" : "The joint appears here.")}</p>
      </div>
    );
  }
  return <Answer answer={answer} uncounted={uncounted} stated={stated?.lines ?? []} stale={stale} problem={problem} checked={checked} basis={basis} />;
}

function Answer({ answer, uncounted, stated, stale, problem, checked, basis: workedWith }: { answer: JointAnswer; stated: string[]; uncounted: Uncounted; stale: boolean; problem: string;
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
  const solid = useMemo(() => (check ? readSolidView(check.report.view) : null), [check]);
  const names = useMemo(() => ({ load_in: adherendName(report, "load_in"), load_out: adherendName(report, "load_out") }), [report]);
  // what the model's area can show of this answer; the solid model leads once it is solved
  const shows = [
    ...(solid ? [{ id: "solid" as const, label: "3D model" }] : []), { id: "joint" as const, label: "Joint" },
    ...(yielding.length ? [{ id: "strain" as const, label: "Strain" }] : []),
    ...(report.adhesives.some((a) => a.breaks) ? [{ id: "breaks" as const, label: "What fails first" }] : []),
    ...(report.temperature ? [{ id: "temperature" as const, label: "Temperature" }] : []),
    ...(report.adhesives.some((a) => a.interaction) ? [{ id: "both" as const, label: "Two loads" }] : []),
    ...(report.adhesives.some((a) => a.transverse) ? [{ id: "transverse" as const, label: "Parts' shear" }] : []),
    ...(report.adhesives.some((a) => a.bondline) ? [{ id: "bondline" as const, label: "Bond thickness" }] : []),
  ];
  const [wanted, setShow] = useState<typeof shows[number]["id"] | null>(null);
  useEffect(() => { setShow(null); }, [solid]); // a model just solved, or no longer this joint's
  const show = shows.some((s) => s.id === wanted) ? wanted! : shows[0].id;
  // under More beside the solid model's own buttons; alone, a button that says what is shown
  const others: MenuGroup | null = shows.length > 1 ? { label: "What the model area shows", items: shows.map((s) => ({ ...s, on: s.id === show, onPick: () => setShow(s.id), testId: `joint-show-${s.id}` })) } : null;
  const { pick } = useModelMarks<unknown, unknown, JointPlace>();
  useEffect(() => { pick(null); }, [answer, check, pick]); // a place is of the values it was picked in
  const beside = check?.report.beside ? "beside" as const : null;
  const [compared, setCompared] = useState(true);
  const together = beside !== null && compared;
  // what one curve alone does not say of itself: the load it stands at where that is not the one stated, and what is shaded on it
  const states = report.adhesives.flatMap((a) => stateOf(a, basis) ?? []);
  const drawnAt = [...(basis !== "load" && states.length === 1 ? [`at ${stateLoadSaid(states[0], report)}`] : []), ...(yielding.length ? ["shaded where the adhesive has yielded"] : [])];
  const each = (line: (a: typeof report.adhesives[number], i: number) => ReactNode) => report.adhesives.map((a, i) => (
    <div key={i}>{report.adhesives.length > 1 ? <p className="studio-hint">{adhesiveName(a, i)}</p> : null}{line(a, i)}</div>));
  const list = (lines: string[]) => <ul className="joint-check-words">{lines.map((line) => <li key={line}>{line}</li>)}</ul>;
  return (
    <div className="wing-stage joint-canvas" data-testid="joint-stage" data-state={stale ? "stale" : "current"} data-shows={show}>
      {show === "solid" && solid && check ? <JointSolid3D view={solid} report={check.report} names={names} more={others} /> : (
        <>
          {others ? <div className="st-over"><StageTools><StageMenu label={shows.find((s) => s.id === show)!.label} name="Shown" testId="joint-menu-more" groups={[others]} /></StageTools></div> : null}
          <div className="joint-show" data-fills={show === "joint"}>
            {show === "joint" ? <JointSketch joint={joint} report={report} tall={1.7} testId="joint-drawing" /> : null}
            {show === "strain" ? (
              <figure className="ac-fig">
                <figcaption>The adhesive&apos;s shear strain along the bond</figcaption>
                <BondShear worked={{ joint, report }} basis={basis} strain testId="joint-strain-chart" />
                {yielding.map(({ a, i, state }) => (
                  <p key={i} className="studio-hint" data-testid="joint-yielded">{report.adhesives.length > 1 ? `${adhesiveName(a, i)}: ` : ""}It has {yieldedSaid(state!, report)}.
                    {" "}The largest shear strain is {strainSaid(state!.peak_strain!.value)}; the adhesive yields at {strainSaid(a.strains!.elastic)} and fails at {strainSaid(a.strains!.failure)}.</p>
                ))}
              </figure>
            ) : null}
            {show === "breaks" ? (
              <figure className="ac-fig" data-testid="joint-breaks">
                <figcaption>What fails first</figcaption>
                {each((a) => list(breakLines(bentReport(report).adhesives[report.adhesives.indexOf(a)], bentReport(report))))}
                <p className="studio-hint">{breaksLeaveOut(bentReport(report))}</p>
              </figure>
            ) : null}
            {show === "temperature" ? (
              <figure className="ac-fig" data-testid="joint-temperature">
                <figcaption>The temperature change{loadStated(report) === undefined ? "" : " and the load"}</figcaption>
                {each((a) => list(temperatureLines(a, report)))}
                <p className="studio-hint">{TEMPERATURE_IS}</p>
              </figure>
            ) : null}
            {show === "both" ? (
              <figure className="ac-fig" data-testid="joint-two-loads">
                <figcaption>The load along the joint and the shear load together</figcaption>
                {report.adhesives.map((a, i) => <EnvelopeChart key={i} answer={a} index={i} report={report} />)}
                <p className="studio-hint">{COMBINED_IS}</p>
              </figure>
            ) : null}
            {show === "transverse" ? (
              <figure className="ac-fig" data-testid="joint-transverse">
                <figcaption>The parts&apos; shear through their thickness</figcaption>
                {each((a) => list(transverseLines(a, report)))}
                <p className="studio-hint">{THROUGH_BOUNDS}</p>
              </figure>
            ) : null}
            {show === "bondline" ? (
              <figure className="ac-fig" data-testid="joint-bondline">
                <figcaption>Against the bondline&apos;s thickness</figcaption>
                <ThicknessChart report={report} />
                {report.adhesives.some((a) => typeof a.bondline?.[0]?.ratio === "number") ? <ThicknessChart report={report} ratio /> : null}
                {each((a) => list(thicknessesSaid(a.bondline ?? []).map((row) => `${thicknessLine(row, report)}.`)))}
              </figure>
            ) : null}
          </div>
        </>
      )}
      <Slot name="answer">
        <section className="band-answer" data-testid="joint-answer">
          {problem ? <p className="studio-alert" role="alert">{problem} The results shown are for the last joint that could be worked.</p> : null}
          <AnswerBasis lines={workedWith} />
          <h2 data-testid="joint-headline">{uncounted ? "Not judged, as part of what you wrote is not counted" : jointLead(report)}{stale ? " (updating for your last change)" : ""}</h2>
          <p className="band-note" data-testid="joint-headline-check">{keepUnits(checkYours(jointLoadTaken(joint, report)) ?? "")}</p>
          <p className="band-note" data-testid="joint-factor">{[...(uncounted ? [settles(uncounted)] : jointLead(report) === jointHeadline(report) ? [] : [`${jointHeadline(report)}.`]), ...safetyLines(report), ...stated, standsOn({ joints: [joint], together: true }, report.safety?.factor ?? null, true)].join(" ")}</p>
          {report.adhesives.map((a, i) => (
            <dl key={i} className="band-rows" data-testid="joint-rows">
              {report.adhesives.length > 1 ? <div className="band-rows-of"><dt>{adhesiveName(a, i)}</dt></div> : null}
              {adhesiveRows(a, report, check && check.report.adhesive.number === i + 1 ? check : null).map((r) => <div key={r.is}><dt>{r.is}</dt><dd>{r.value}</dd></div>)}
            </dl>
          ))}
          {said ? <p className="band-note" data-testid="joint-check-line">{said.heading}.</p>
            : checked && !(checked.current && !stale) ? <p className="band-note" data-testid="joint-check-stale">The joint has changed since its 3D model was solved. Ask for the check again to see it for this joint.</p> : null}
          {jointTotals(report) ? <p className="band-note" data-testid="joint-totals">{jointTotals(report)}.</p> : null}
          {limits ? <p className="band-note" data-testid="joint-not-strength">{notAStrength(bentReport(report))}{runsOnLine(report) ? ` ${runsOnLine(report)}` : ""}</p> : null}
          {slots ? <DetailsToggle open={slots.details} onToggle={slots.setDetails} /> : null}
        </section>
      </Slot>
      <Slot name="chart">
        <figure className="band-plot" data-testid="joint-bond">
          <figcaption><span>Shear in the bond, {unitText(report.units.stress)}{together || !drawnAt.length ? null : <small data-testid="joint-chart-at"> {drawnAt.join("; ")}</small>}</span>
            {bases.length > 1 || beside ? (
              <span className="st-group" role="group" aria-label="Which load the stresses are shown at">
                {beside ? <button type="button" aria-pressed={together} onClick={() => setCompared(true)} data-testid="joint-basis-beside">By hand and 3D</button> : null}
                {bases.map((b) => <button key={b.key} type="button" aria-pressed={!together && basis === b.key} onClick={() => { setCompared(false); setBasis(b.key); }} data-testid={`joint-basis-${b.key}`}>{b.label}</button>)}
              </span>
            ) : null}
          </figcaption>
          {together && check ? <BesideChart check={check} report={report} strength={joint.adhesives[check.report.adhesive.number - 1]?.shear_strength} />
            : <BondShear worked={{ joint, report }} basis={basis} parts tall={BAND} testId="joint-chart" />}
        </figure>
      </Slot>
      <Slot name="details">
        <section className="studio-panel wing-answer" data-testid="joint-answer-full">
          <h3>What this answer is</h3>
          <p data-testid="joint-method">{cardMethod(report)}.</p>
          <JointScope testId="joint-scope-details" report={report} />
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
