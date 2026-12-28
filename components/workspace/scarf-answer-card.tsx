"use client";

/** A flush scarf's answer in its conversation (ADR-0243 amendment 3): the words, what was checked and what was not, how the scarf was read, the loads or the
 * bond's shear, and the lengths, the values and the assumptions folded under them. Drawn from what was kept with the answer. */

import type { ReactNode } from "react";
import { workedOut } from "@/lib/joint-card";
import { CONFIRM, CONFIRM_HOW, CONFIRM_YES, factorLine, lengthsTable, scarfCheck, notChecked, scarfAnswers, scarfCompareView, scarfGraph, scarfMethod, scarfUsed, placeWords, unitsOf, type ScarfAsks, type FactorNote, type ScarfCompared, type ScarfReport, type ScarfShown, type ScarfTable, type ScarfWorked } from "@/lib/scarf";
import { keepUnits } from "@/lib/number-format";
import type { UnreadLine } from "@/lib/proposals";
import { shown } from "@/lib/repair";
import type { PlanStep } from "@/lib/studio-api";
import { CATEGORICAL } from "@/lib/studio-colors";
import { AnswerCard } from "./answer-card";
import { CardFigure, CardPlot } from "./card-plot";
import { CompareCard, CompareTable } from "./compare-card";
import { ScarfDrawing, ScarfLoads } from "./scarf-drawing";
import { UnreadList } from "@/components/studio/proposal-card";

/** What was read and the solver's version: the values themselves stand in the answer's own text (`scarfUsed`). */
const readFold = ({ engine_version }: ScarfWorked, read: string[]) => ({ title: read.length ? "Read from your message" : "Solver", testId: "scarf-values", body: (
  <>{read.map((line) => <p key={line} className="ac-rest">Read from your message: {line.replace(/^(?:State|Change) the scarf(?: anew)?: /, "")}.</p>)}
    <p className="ac-rest">Worked by our scarf solver, version {engine_version}.</p></>
) });

function BondShear({ report, table }: { report: ScarfReport; table: ScarfTable }) {
  const { x, shear_stress, load, peak } = report.along!, unit = unitsOf(table), last = x[x.length - 1];
  const ends = report.shape.full ? [{ x: x[0], label: "0" }, { x: last, label: shown(last, 4) }] : [{ x: x[0], label: "0" }, { x: report.shape.length!, label: `slope ends, ${shown(report.shape.length!, 4)}` }, { x: last, label: shown(last, 4) }];
  return (
    <CardFigure title="Shear stress in the bond" note={`${unit.stress}, at ${shown(load)} ${unit.load}${report.safety ? ", without the factor of safety" : ""}`}>
      <CardPlot testId="scarf-bond" alt={`The shear stress along the bond at ${shown(load)} ${unit.load}. Its peak is ${shown(peak.shear_stress)} ${unit.stress}, ${placeWords(peak.x, report, table)}.`}
        series={[{ name: "Shear stress", color: CATEGORICAL[0], points: x.map((v, k) => ({ x: v, y: shear_stress[k] })) }]} bounds={ends} unit={unit.stress} across={`${unit.length} from the patch's thin edge`}
        marks={[{ x: peak.x, y: shear_stress[x.reduce((b, v, k) => (Math.abs(v - peak.x) < Math.abs(x[b] - peak.x) ? k : b), 0)], text: shown(peak.shear_stress), under: true }]} />
    </CardFigure>
  );
}

/** `asked` is what each question asks for, in the order asked. */
export function ScarfAnswerCard({ worked, report, asked, read = [], old, actions, note }: { worked: ScarfWorked; report: ScarfReport; asked: ScarfAsks[]; note?: FactorNote; read?: string[]; old?: ReactNode; actions?: ReactNode }) {
  const { table } = worked, answers = scarfAnswers(asked, report, table, note).map((a, k) => (k ? a : { ...a, rest: [...a.rest, ...workedOut(read)] }));
  const graphs = [...new Set(asked.map((a) => scarfGraph(a, report)))].filter((g) => g !== null), draws = asked.some((a) => a !== "outside"), lengths = lengthsTable(report, table);
  return (
    <AnswerCard testId="scarf-card" answers={answers} method={scarfMethod(report)} old={old} actions={actions} used={scarfUsed(table, report)}
      figures={draws ? <>{report.shape.length ? <CardFigure title="How I read it" note={`${unitsOf(table).length}, thickness drawn larger`}><ScarfDrawing report={report} table={table} /></CardFigure> : null}
        {graphs.map((graph) => graph === "bond" ? <BondShear key={graph} report={report} table={table} /> : <CardFigure key={graph} title="Load each gives out at" note={`${unitsOf(table).load}${report.safety ? ", without the factor of safety" : ""}`}><ScarfLoads report={report} table={table} /></CardFigure>)}</> : null}
      folds={[
        ...(lengths ? [{ title: "Lengths", testId: "scarf-lengths", body: <CompareTable table={lengths} /> }] : []),
        readFold(worked, read),
        { title: "Assumptions", testId: "scarf-assumptions", body: <><ul>{report.assumptions.map((line) => <li key={line}>{line}</li>)}</ul><p className="ac-rest">Not checked:</p><ul>{notChecked(report).map((line) => <li key={line}>{line}</li>)}</ul></> },
      ]} />
  );
}

/** The scarf at several values of one input. `beside` is whether the answer stands with it: only then is what that answer said not said again. */
export function ScarfCompareCard({ compared, worked, old, read = [], beside = false, note }: { compared: ScarfCompared; worked: ScarfWorked; beside?: boolean; note?: FactorNote; old?: ReactNode; read?: string[] }) {
  const view = scarfCompareView(compared, worked.table, beside ? worked.report : null, note);
  if (!view) return <div className="ac-gap" data-testid="scarf-gap"><p><strong>These values could not be compared</strong></p>{compared.refused || compared.rows?.[0]?.refused ? <p>{compared.refused ?? compared.rows![0].refused}</p> : null}{beside ? null : <p data-testid="scarf-gap-factors">{factorLine(note ?? {}, worked.table, undefined, false, "No load is worked here, so no factor of safety is counted.")}</p>}</div>;
  return <CompareCard testId="scarf-compare" view={view} old={old} used={scarfUsed(worked.table, worked.report, compared.path, !beside)} folds={[readFold(worked, read)]} />;
}

/** A new statement's values before anything is worked with them, the laminate's beside the patch's, with the one yes that works them (ADR-0243 amendment 8). No load, length or
 * comparison is here: the server gives none before the yes. `onYes` is left out once something was said after it. */
export function ScarfConfirm({ table, seen, steps, left, again, onYes }: { table: ScarfTable; seen: ScarfShown; steps: PlanStep[]; left: UnreadLine[]; again?: boolean; onYes?: () => void }) {
  const compared = steps.filter((s) => s.tool === "compare").map((s) => s.change as { path: string; values: { value: unknown; unit?: string | null }[] }), check = scarfCheck(table, seen, compared, steps.flatMap((s) => (s.tool === "describe" ? (s.change as { stated?: { path?: string; worked?: string }[] }).stated ?? [] : [])));
  return (
    <div className="ac-ask" data-testid="scarf-confirm">
      <p>{again ? CONFIRM_HOW : CONFIRM}</p>
      <div className="ac-check"><CompareTable table={check.table} />{check.follows ? <p>{check.follows}</p> : null}{check.called ? <p data-testid="scarf-confirm-called"><strong>{check.called}</strong></p> : null}</div>
            <dl className="ac-values" data-testid="scarf-confirm-rest">{check.rest.map((r) => <div key={r.is}><dt>{r.is}</dt><dd>{keepUnits(r.value)}</dd></div>)}</dl>
      {left.length ? <div className="ac-gap" data-testid="scarf-confirm-left"><p><strong>Not used from your message</strong></p><UnreadList lines={left} /></div> : null}
      {again ? null : <div className="ac-check"><p>{CONFIRM_HOW}</p></div>}
      {onYes ? <div className="ac-next"><button type="button" className="ac-next-first" onClick={onYes} data-testid="scarf-yes">{CONFIRM_YES}</button></div> : null}
    </div>
  );
}
