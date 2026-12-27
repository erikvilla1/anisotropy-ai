"use client";

/** Several joints worked side by side in the conversation (ADR-0238): the answer, every joint's curve on one graph, and the table of them. Drawn from
 * the view `lib/joint-cases.ts` makes of the engine's answer; nothing here computes. */

import type { ReactNode } from "react";
import type { CasesTable, JointCasesView } from "@/lib/joint-cases";
import type { ValuesUsed } from "@/lib/load-taken";
import { AnswerCard, type CardFold } from "./answer-card";
import { CardFigure, CardPlot } from "./card-plot";
import { CompareTable } from "./compare-card";

export const CasesTableShown = ({ table }: { table: CasesTable }) => <CompareTable table={{ ...table, rows: table.rows.map((cells) => ({ cells, own: false })) }} />;

export function CasesCard({ view, folds = [], old, actions, used, testId = "joint-cases" }: { view: JointCasesView & { also?: { lead: string; second: string | null; rest: string[] }[] }; folds?: CardFold[]; used?: ValuesUsed; old?: ReactNode; actions?: ReactNode; testId?: string }) {
  return (
    <AnswerCard testId={testId} answers={[{ lead: view.lead, second: view.second, rest: view.rest }, ...(view.also ?? [])]} method={view.method} old={old} actions={actions} used={used}
      figures={<>{view.figures.map((f) => <CardFigure key={f.title} title={f.title} note={f.note || undefined} wide={f.wide}>
        <CardPlot testId={`cases-${f.key}`} series={f.series} bounds={f.bounds} unit={f.unit} across={f.across} limit={f.limit} alt={f.alt} log={f.log} /></CardFigure>)}
        {view.tables.map((table) => <div key={table.caption} className="ac-table-wide"><CasesTableShown table={table} /></div>)}</>}
      folds={[...view.folds.map((f) => ({ title: f.title, body: <CasesTableShown table={f.table} /> })), ...folds]} />
  );
}
