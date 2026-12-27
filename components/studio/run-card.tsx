import type { ReactNode } from "react";
import { keepUnits } from "@/lib/number-format";
import { CHECK_THESE, type RunCardShown } from "@/lib/plan-steps";

const Values = ({ rows }: { rows: { what: string; value: string }[] }) => (
  <dl className="run-values">{rows.map((r) => <div key={r.what}><dt>{r.what}</dt><dd>{keepUnits(r.value)}</dd></div>)}</dl>
);

/** What an engineer checks before the approval (ADR-0251 amendment 2): their own message whole, what the plan changes with the value before it,
 * what the plan says it cannot set (`children`), the loads and conditions the run is worked at, and everything else it uses under one closed line. */
export function RunCard({ said, ask, children }: { said: RunCardShown; ask: string; children?: ReactNode }) {
  return (
    <div className="run-card" data-testid="run-card">
      <section><h5>Your message</h5><p className="run-message" data-testid="run-message">{ask}</p></section>
      <section data-testid="run-changes"><h5>{said.changesHeading}</h5>
        {said.none ? <p className="chat-note">{said.none}</p> : null}
        {said.stops ? <p className="chat-problem">{said.stops}</p> : null}
        {said.changes.map((c) => (
          <dl key={`${c.what}-${c.now}`} className="run-change"><dt>{c.what}</dt>
            <dd>{keepUnits(c.now ?? "none")}</dd>{c.was ? <dd className="run-was">was {keepUnits(c.was)}</dd> : null}</dl>
        ))}
      </section>
      {children}
      {said.workedAt.length ? <section data-testid="run-worked-at"><h5>The run is worked at</h5><Values rows={said.workedAt} /></section> : null}
      {said.rest ? <details className="chat-details" data-testid="run-rest"><summary>{said.rest.summary}</summary><Values rows={said.rest.rows} /></details> : null}
      <p className="run-check" data-testid="run-check">{CHECK_THESE}</p>
    </div>
  );
}
