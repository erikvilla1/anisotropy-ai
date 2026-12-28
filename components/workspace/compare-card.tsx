"use client";

/** Several values of one input compared in the conversation (ADR-0184 amendment 32): the answer, the graph over the values and a row for each,
 * the engineer's own marked. The joint's and the repair's answers are both drawn here, from the view each page makes of its engine's. */

import type { ReactNode } from "react";
import type { CompareView } from "@/lib/compare-view";
import type { ValuesUsed } from "@/lib/load-taken";
import { keepUnits } from "@/lib/number-format";
import { AnswerCard, type CardFold } from "./answer-card";
import { CardFigure, CardPlot } from "./card-plot";

export function CompareTable({ table }: { table: CompareView["table"] }) {
  return (
    <div className="ac-compare">
      <table data-testid="compare-table">
        <caption className="sr-only">{table.caption}</caption>
        <thead><tr>{table.head.map((h, k) => <th key={k} scope="col">{h}</th>)}</tr></thead>
        <tbody>{table.rows.map((r, n) => <tr key={n} data-own={r.own || undefined}>{r.cells.map((cell, k) => (k ? <td key={k}>{cell}</td> : <th key={k} scope="row">{keepUnits(cell)}</th>))}</tr>)}</tbody>
      </table>
    </div>
  );
}

export function CompareCard({ view, folds = [], old, actions, used, testId = "compare-card" }: { view: CompareView; folds?: CardFold[]; used?: ValuesUsed; old?: ReactNode; actions?: ReactNode; testId?: string }) {
  const { graph } = view;
  return (
    <AnswerCard testId={testId} answers={[{ lead: view.lead, second: view.second, rest: view.rest, check: view.check }]} method={view.method} old={old} actions={actions} folds={folds} used={used}
      figures={<>{graph ? <CardFigure title={graph.title} note={graph.note}><CardPlot testId="compare-plot" series={graph.series} bounds={graph.bounds} unit={graph.unit} across={graph.across} limit={graph.limit} marks={graph.marks} alt={graph.alt} /></CardFigure> : null}
        {graph ? <CompareTable table={view.table} /> : <div className="ac-table-wide"><CompareTable table={view.table} /></div>}
        {view.more?.map((table) => <div key={table.head[0]} className="ac-table-wide"><CompareTable table={{ ...table, rows: table.rows.map((cells) => ({ cells, own: false })) }} /></div>)}</>} />
  );
}
