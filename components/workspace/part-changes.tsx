"use client";

import { useMemo } from "react";
import { keepUnits } from "@/lib/number-format";
import { changesOf, unsolvedChange, type Change, type ChangeRow } from "@/lib/part-changes";
import { shown } from "@/lib/wing";
import { usePart } from "./part-context";
import { PartReportButton } from "./part-report";

/** The list of changes of a damaged part under Details (ADR-0237 amendment 3): each run with its time, what differs from the run before
 * it and the loads of both, the newest first. Every value is the runs' own answers'. */

/** A value with the one before it struck through; the words say which is which where the line is not seen. */
export function Beside({ was, is }: { was: string | null; is: string }) {
  return was === null ? <>{keepUnits(is)}</> : <><del className="part-was"><span className="sr-only">Before: </span>{keepUnits(was)}</del> <strong><span className="sr-only">Now: </span>{keepUnits(is)}</strong></>;
}

const Rows = ({ rows, kind }: { rows: readonly ChangeRow[]; kind: "sizes" | "loads" }) => (rows.length ? (
  <dl className="part-answer-rows part-change-rows" data-kind={kind}>{rows.map((r) => <div key={r.id} data-row={r.id}><dt>{r.name}</dt><dd><Beside {...r} /></dd></div>)}</dl>
) : null);

const clock = (at: string): string => new Date(at).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

function OneChange({ change: c, first }: { change: Change; first: boolean }) {
  return (
    <li data-testid="part-change" data-n={c.n} data-state={c.state}>
      <p className="part-change-head"><strong>{first ? "First run" : `Run ${c.n}`}</strong>
        <span className="studio-muted">{[c.at ? clock(c.at) : null, c.seconds === null ? null : `solved in ${shown(c.seconds, 2)} s`, c.against === null || c.state !== "solved" ? null : `compared with run ${c.against}`].filter(Boolean).join(" · ")}</span></p>
      {c.ask ? <p className="part-change-ask">“{c.ask}”</p> : null}
      {c.state === "solved" ? <><Rows rows={c.sizes} kind="sizes" /><Rows rows={c.loads} kind="loads" /></>
        : <p data-testid="part-change-says">{c.state === "unsolved" ? `Not solved, so it has no loads. ${c.says}` : `${c.says}.`}</p>}
      {c.high ? <p className="studio-alert" role="status" data-testid="part-change-high">{keepUnits(c.high)}</p> : null}
      {c.notes.map((note) => <p key={note} className="studio-muted" data-testid="part-change-note">{keepUnits(note)}</p>)}
    </li>
  );
}

export function PartChanges() {
  const { runs, setup, modelDesign } = usePart();
  const changes = useMemo(() => changesOf(runs), [runs]);
  const waiting = useMemo(() => unsolvedChange(runs, setup, modelDesign?.sizes ?? null), [runs, setup, modelDesign]);
  if (!changes.length) return null;
  const dropped = changes[0].n - 1;
  return (
    <section className="studio-panel" data-testid="part-changes">
      <div className="part-changes-head"><h3>Changes so far</h3><PartReportButton /></div>
      <p className="studio-muted">Each run of the damage, the newest first. Struck through is the value of the run before.</p>
      {waiting ? <p className="studio-alert" role="status" data-testid="part-changes-waiting">{waiting}</p> : null}
      <ol className="part-changes" reversed>{[...changes].reverse().map((c) => <OneChange key={c.n} change={c} first={c.n === 1} />)}</ol>
      {dropped > 0 ? <p className="studio-muted">{dropped === 1 ? "One earlier run is" : `${dropped} earlier runs are`} no longer listed.</p> : null}
    </section>
  );
}
