"use client";

/** The answer of a laminate worked by hand, in its conversation (ADR-0247): the words, how the laminate was read, the figure or the table of what was asked, and
 * the plies, the moduli, the values and the assumptions folded under them. Drawn from what was kept with the answer. */

import type { ReactNode } from "react";
import { workedOut } from "@/lib/joint-card";
import { constantsTable, matricesTable, pliesAnswers, pliesBars, pliesCompareView, pliesMethod, pliesValues, strainTable, stressTable, type PliesAsked, type PliesCompared, type PliesReport, type PliesWorked } from "@/lib/plies";
import type { CompareView } from "@/lib/compare-view";
import { unitText } from "@/lib/repair";
import { AnswerCard } from "./answer-card";
import { CardFigure } from "./card-plot";
import { CompareCard, CompareTable } from "./compare-card";
import { PliesDrawing, PliesLoads } from "./plies-drawing";

const valuesFold = ({ table, report, engine_version }: PliesWorked, read: string[]) => ({ title: "Values", testId: "plies-values", body: (
  <><dl className="ac-values">{pliesValues(table, report).map((r) => <div key={r.is}><dt>{r.is}</dt><dd>{r.value}</dd></div>)}</dl>
    {read.map((line) => <p key={line} className="ac-rest">Read from your message: {line.replace(/^(?:State|Change) the laminate(?: anew)?: /, "")}.</p>)}
    <p className="ac-rest">Worked by our laminate solver, version {engine_version}.</p></>
) });

/** `asked` is what each question asks for, in the order asked; `uncounted`: a factor of safety was named and is not counted. */
export function PliesAnswerCard({ worked, report, asked, uncounted = false, read = [], old, actions }: { worked: PliesWorked; report: PliesReport; asked: PliesAsked[]; uncounted?: boolean; read?: string[]; old?: ReactNode; actions?: ReactNode }) {
  const answers = pliesAnswers(asked, report, uncounted).map((a, k) => (k ? a : { ...a, rest: [...a.rest, ...workedOut(read)] })), asks = new Set(asked.map((a) => a.asks)), draws = asked.some((a) => a.asks !== "outside");
  const strong = !!report.strength && (asks.has("strength") || asks.has("whole")), angles = asked.flatMap((a) => a.angles), bars = strong ? pliesBars(report) : null;
  const stress = stressTable(report, angles), strain = strainTable(report), moduli = constantsTable(report), matrices = matricesTable(report), wide = (table: CompareView["table"]) => <div className="ac-table-wide"><CompareTable table={table} /></div>;
  const shows = { stress: !!stress && (asks.has("stress") || asks.has("whole") && !strong), matrices: !!matrices && asks.has("matrices") };
  return (
    <AnswerCard testId="plies-card" answers={answers} method={pliesMethod(report, asked)} old={old} actions={actions}
      figures={draws ? <><CardFigure title="How I read it" note={`${unitText(report.units.length ?? "")}, thickness drawn larger`}><PliesDrawing report={report} first={strong} /></CardFigure>
        {bars ? <CardFigure title="Load the plies of each angle fail at" note={bars.unit}><PliesLoads report={report} /></CardFigure> : null}
        {shows.stress ? wide(stress!) : null}{shows.matrices ? wide(matrices!) : null}</> : null}
      folds={[
        ...(stress && !shows.stress ? [{ title: "Stress in each ply", testId: "plies-stress", body: <CompareTable table={stress} /> }] : []),
        ...(strain ? [{ title: "Strain in each ply", testId: "plies-strain", body: <><CompareTable table={strain} /><p className="ac-rest">In microstrain, along and across the fibres and in shear.</p></> }] : []),
        ...(moduli ? [{ title: "Moduli", testId: "plies-moduli", body: <CompareTable table={moduli} /> }] : []),
        ...(matrices && !shows.matrices ? [{ title: "Stiffness matrices", testId: "plies-matrices", body: <CompareTable table={matrices} /> }] : []),
        valuesFold(worked, read),
        { title: "Assumptions", testId: "plies-assumptions", body: <><ul>{report.assumptions.map((line) => <li key={line}>{line}</li>)}</ul><p className="ac-rest">Not checked:</p><ul>{report.not_checked.map((line) => <li key={line}>{line}</li>)}</ul></> },
      ]} />
  );
}

/** The laminate at several values of one input, beside the answer or as the whole of it. */
export function PliesCompareCard({ compared, worked, old, read = [] }: { compared: PliesCompared; worked: PliesWorked; old?: ReactNode; read?: string[] }) {
  const view = pliesCompareView(compared, worked.report), refused = compared.refused ?? compared.rows?.[0]?.refused;
  if (!view) return <div className="ac-gap" data-testid="plies-gap"><p><strong>These values could not be compared</strong></p>{refused ? <p>{refused}</p> : null}</div>;
  return <CompareCard testId="plies-compare" view={view} old={old} folds={[valuesFold(worked, read)]} />;
}
