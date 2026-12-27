"use client";

/** A joint's question answered directly (ADR-0248), the same card in both joint conversations: each thing asked with its results, every
 * result as large as the next, since one may read too strong without the other; what was not checked and what was not used in sight; the
 * working and the assumptions one tap deeper, the assumptions counted in their title. Its words are the server's. */

import { directBlocks, directWorking, type DirectAnswer } from "@/lib/direct-answer";
import { keepUnits } from "@/lib/number-format";
import { Folds, type CardFold } from "./answer-card";

const lines = (all: string[]) => <ul>{all.map((line, n) => <li key={n}>{keepUnits(line)}</li>)}</ul>;

export function DirectCard({ answer }: { answer: DirectAnswer }) {
  const { working, assumptions, asks } = answer, goesOn = answer.joint !== null || answer.bolted !== null;
  const folds: CardFold[] = [
    ...(working.length ? [{ title: "How it was worked", testId: "direct-working", body: lines(directWorking(working)) }] : []),
    ...(assumptions.length ? [{ title: `${assumptions.length} ${assumptions.length === 1 ? "assumption" : "assumptions"} behind it`, testId: "direct-assumptions", body: lines(assumptions) }] : []),
  ];
  return (
    <article className="ac ac-direct" data-testid="direct-card">
      {directBlocks(answer.text).map((block, k) => block.asked === null ? block.lines.map((l) => <p key={k} className="ac-rest">{keepUnits(l.name)}</p>) : (
        <section key={k} data-testid={block.used ? "direct-values" : "direct-part"} className={block.used ? "ac-direct-used" : undefined}>
          <h3>{keepUnits(block.asked)}</h3>
          {block.lines.map((l, n) => l.value === null ? <p key={n}>{keepUnits(l.name)}</p>
            : <p key={n} className="ac-direct-row"><span>{keepUnits(l.name)}: </span><strong>{keepUnits(l.value)}</strong></p>)}
        </section>
      ))}
      {working.length ? <p className="ac-method">Every number is worked by our solver from the values in your message.</p> : null}
      <Folds folds={folds} />
      {asks.length || goesOn ? null : <p className="ac-method" data-testid="direct-again">To ask more, write the whole problem again.</p>}
    </article>
  );
}
