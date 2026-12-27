"use client";

/** A bolted joint's answer in its conversation (ADR-0236): the words, how the joint was read, the load on each bolt or for each way of
 * failing, and the values, every row, the design rules and the assumptions folded under them. Drawn from what was kept with the answer. */

import type { ReactNode } from "react";
import { boltedAnswers, boltedCompareView, boltedDesignView, boltedSizeView, boltedGraph, boltedImproveCheck, boltedMethod, boltedValues, keptStrengths, matrixTables, rowsTable, ruleRows, RULES_HEAD, type BoltedAsks, type BoltedCompared, type BoltedReport, type BoltedWorked, type BoltedWorkedOut, type Uncounted } from "@/lib/bolted";
import { workedOut } from "@/lib/joint-card";
import { boltedSolvedLine } from "@/lib/bolted-other-case";
import { inUnitsAsked } from "@/lib/bolted-units";
import { boltedLoadTaken, variesBy, type ValuesUsed } from "@/lib/load-taken";
import { unitText } from "@/lib/repair";
import { AnswerCard } from "./answer-card";
import { BoltedDrawing } from "./bolted-drawing";
import { BoltLoads, FailureLoads } from "./bolted-figures";
import { CardFigure } from "./card-plot";
import { CompareCard, CompareTable } from "./compare-card";
import { ImproveCard } from "./improve-card";
import { StandingWarning } from "./talk-parts";
import { comparedWarning } from "@/lib/old-values";

/** `open`: the values are listed in the answer's own text, so the fold holds only what was read and the solver's version. */
const valuesFold = ({ table, report, engine_version }: BoltedWorked, read: string[], open: boolean) => ({ title: !open ? "Values" : read.length ? "Read from your message" : "Solver", testId: "bolted-values", body: (
  <>{open ? null : <dl className="ac-values">{boltedValues(table, report).map((r) => <div key={r.is}><dt>{r.is}</dt><dd>{r.value}</dd></div>)}</dl>}
    {read.map((line) => <p key={line} className="ac-rest">Read from your message: {line.replace(/^(?:State|Change) the joint(?: anew)?: /, "")}.</p>)}
    <p className="ac-rest">Worked by our bolted joint solver, version {engine_version}.</p></>
) });

/** How the load was taken, and the values where this card is the only one that lists them. */
const usedOf = ({ table, report }: BoltedWorked, open: boolean, paths: string[] = [], before = paths.length > 0): ValuesUsed => ({ taken: boltedLoadTaken(table, report, variesBy(paths)), values: open ? boltedValues(table, report) : [], before });

const assumedFold = (lines: string[]) => ({ title: "Assumptions", testId: "bolted-assumptions", body: <ul>{lines.map((line) => <li key={line}>{line}</li>)}</ul> });

function Graph({ graph, report }: { graph: "bolts" | "modes"; report: BoltedReport }) {
  if (graph === "modes") return <CardFigure title="Load for each way of failing" note={unitText(report.units.load)}><FailureLoads report={report} /></CardFigure>;
  const loads = report.rows.every((r) => r.bolt_load !== undefined);
  return <CardFigure title="Load on each bolt" note={loads ? `${unitText(report.units.force)}, ${report.at?.what === "failure" ? "at the load it fails at" : "at your load"}` : "% of the load"}><BoltLoads report={report} /></CardFigure>;
}

/** `asked` is what each question asks for, in the order asked, `questions` its own words where they are kept; `uncounted`: what of the message it does not count. */
export function BoltedAnswerCard({ worked, asked, units = [], questions, uncounted = false, read = [], old, actions }: { worked: BoltedWorked; asked: BoltedAsks[]; /** the units the message asked for */ units?: string[]; questions?: string[]; uncounted?: Uncounted; read?: string[]; old?: ReactNode; actions?: ReactNode }) {
  const { table, report } = worked, answers = boltedAnswers(asked, report, table, questions, uncounted).map((a) => ({ ...a, rest: [...inUnitsAsked(a, units), ...a.rest] })).map((a, k) => (k ? a : { ...a, rest: [...a.rest, ...workedOut(read)] }));
  const graphs = [...new Set(asked.map((a) => boltedGraph(a, report)))].filter((g): g is "bolts" | "modes" => g !== null), draws = asked.some((a) => a !== "outside"), matrix = asked.includes("movement") ? matrixTables(report) : null;
  return (
    <AnswerCard testId="bolted-card" answers={answers} method={boltedMethod(report)} old={old} actions={actions} used={draws ? { ...usedOf(worked, true), solved: boltedSolvedLine(table, report) } : undefined}
      figures={draws ? <>{report.drawing ? <CardFigure title="How I read it" note={`${unitText(report.units.length)}, thickness drawn larger`}><BoltedDrawing report={report} drawing={report.drawing} /></CardFigure> : null}
        {graphs.map((graph) => <Graph key={graph} graph={graph} report={report} />)}
        {matrix ? <><CardFigure wide title="Stiffness matrix" note={matrix.note}><CompareTable table={matrix.matrix} /></CardFigure>
          {matrix.moves ? <CardFigure title="Movement of each point" note={matrix.movesNote}><CompareTable table={matrix.moves} /></CardFigure> : null}</> : null}</> : null}
      folds={[
        valuesFold(worked, read, draws),
        { title: report.rows.length > 1 ? "Every row" : "Loads and stresses", testId: "bolted-rows", body: <CompareTable table={rowsTable(report)} /> },
        ...(report.rules.length ? [{ title: "Design rules", testId: "bolted-rules", body: <><CompareTable table={{ caption: "The layout beside the design rules", head: RULES_HEAD, rows: ruleRows(report).map((cells, k) => ({ cells, own: report.rules[k].meets === false })) }} />
          <p className="ac-rest">D is the bolt&apos;s diameter. From {[...new Set(report.rules.map((r) => r.source))].join("; ")}.</p></> }] : []),
        assumedFold(report.assumptions),
      ]} />
  );
}

/** What a plan's step worked beside the answer: what would help, a layout chosen, or several values of one input. */
export function BoltedExtraCard({ out, worked, old, uncounted = false, read = [], alone = false }: { /** no other card of this reply lists the values */ alone?: boolean; out: BoltedWorkedOut; worked: BoltedWorked; old?: ReactNode; uncounted?: Uncounted; read?: string[] }) {
  if (out.kind === "improve") return <ImproveCard found={out} check={boltedImproveCheck(out, worked.report, worked.table)} method={boltedMethod(worked.report)} old={old} used={usedOf(worked, alone, ["rows"])} folds={[valuesFold(worked, [], alone)]} />;
  if (out.kind === "size") {
    const view = boltedSizeView(out, keptStrengths(worked), uncounted);
    return view ? <CompareCard testId="bolted-size" view={{ ...view, rest: [...view.rest, ...workedOut(read)] }} old={old}
      used={usedOf(worked, alone, [out.path])} folds={[valuesFold(worked, [], alone), ...(out.assumptions?.length ? [assumedFold(out.assumptions)] : [])]} />
      : <div className="ac-gap" data-testid="bolted-gap"><p><strong>That size could not be worked out</strong></p>{out.refused ? <p>{out.refused}</p> : null}</div>;
  }
  if (out.kind === "design") return <CompareCard testId="bolted-design" view={boltedDesignView(out, keptStrengths(worked), uncounted)} old={old} used={usedOf(worked, alone, ["rows"], false)} />;
  return <BoltedCompareCard compared={out} worked={worked} old={old} alone={alone} />;
}

export function BoltedCompareCard({ compared, worked, old, alone = false }: { alone?: boolean; compared: BoltedCompared; worked: BoltedWorked; old?: ReactNode }) {
  const view = boltedCompareView(compared, keptStrengths(worked));
  if (!view) return <div className="ac-gap" data-testid="bolted-gap"><p><strong>These values could not be compared</strong></p>{compared.refused || compared.rows?.[0]?.refused ? <p>{compared.refused ?? compared.rows![0].refused}</p> : null}</div>;
  return <><StandingWarning lines={comparedWarning(worked.table, [[compared.path]])} /><CompareCard testId="bolted-compare" view={view} old={old} used={usedOf(worked, alone, [compared.path])} folds={[valuesFold(worked, [], alone)]} /></>;
}
