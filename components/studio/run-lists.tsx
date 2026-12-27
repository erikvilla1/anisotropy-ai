import { keepUnits } from "@/lib/number-format";
import type { RunListsShown } from "@/lib/plan-steps";

/** What the run really uses, before the approval (ADR-0251): what it takes that the message did not say, and what the message says that it
 * does not take. The library's values and the standard settings stand under one line that opens. */
export function RunLists({ said }: { said: RunListsShown | null }) {
  if (!said) return null;
  const folded = said.folded ? (
    <details className="chat-details" data-testid="plan-also-folded"><summary>{said.folded.summary}</summary>
      <ul>{said.folded.lines.map((line) => <li key={line}>{keepUnits(line)}</li>)}</ul>
    </details>
  ) : null;
  const unused = said.unused.length ? (
    <section className="plan-list" data-testid="plan-not-used"><h5>{said.unusedHeading}</h5>
      <ul>{said.unused.map((line, i) => <li key={`${line}-${i}`}>{keepUnits(line)}</li>)}</ul>
    </section>
  ) : null;
  return (
    <>
      {said.unusedFirst ? unused : null}
      {said.uses.length ? (
        <section className="plan-list" data-testid="plan-also-uses"><h5>{said.usesHeading}</h5>
          <ul>{said.uses.map((line) => <li key={line}>{keepUnits(line)}</li>)}</ul>
          {folded}
        </section>
      ) : folded}
      {said.unusedFirst ? null : unused}
    </>
  );
}
