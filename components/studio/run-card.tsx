import type { ReactNode } from "react";
import { keepUnits } from "@/lib/number-format";
import type { RunCardShown } from "@/lib/plan-steps";

function Values({ groups, alone = false }: { groups: RunCardShown["groups"]; /** under a line that is their heading */ alone?: boolean }) {
  return groups.map((g) => (
    <div key={g.how} className="run-values" data-how={g.how} data-testid={`run-values-${g.how}`}>
      {alone ? null : <h6>{g.heading}</h6>}
      <dl>{g.rows.map((r, i) => <div key={`${r.what}-${i}`}><dt>{r.what}</dt><dd>{keepUnits(r.value)}</dd></div>)}</dl>
    </div>
  ));
}

/** What the run is made of, before the approval (ADR-0251 amendment 2): the engineer's own message whole, with the words the run took a value
 * from marked and the reasons some were left (`children`), and every value the run is sent, under where it came from. What is the same as on the example, the
 * library's values and the software's settings are folded, each under a line with their count. */
export function RunCard({ said, children }: { said: RunCardShown; children?: ReactNode }) {
  return (
    <>
      <section className="run-message" data-testid="run-message"><h5>Your message</h5>
        <p>{said.pieces.map((p, i) => p.kind === "used" ? <mark key={i}>{p.text}</mark> : p.kind === "noted" ? <u key={i}>{p.text}</u> : <span key={i}>{p.text}</span>)}</p>
        <p className="chat-note" data-testid="run-message-says">{said.says}</p>
        {children}
      </section>
      <section className="run-uses" data-testid="run-uses"><h5>{said.usesHeading}</h5>
        <Values groups={said.groups} />
        {said.folded.map((f) => <details key={f.how} className="chat-details" data-testid={`run-folded-${f.how}`}><summary>{f.summary}</summary><Values groups={f.groups} alone={f.groups.length === 1} /></details>)}
      </section>
    </>
  );
}
