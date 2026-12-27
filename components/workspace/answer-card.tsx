"use client";

/** An answer worked by hand, given in the conversation (ADR-0184 amendment 31): the answer first, then a drawing and a graph, then what it
 * was worked with and how, folded. Used by every page that answers so; each hands it the words and the drawings, and it computes nothing. */

import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { keepUnits } from "@/lib/number-format";
import { Figured } from "./answer-steps";

export type CardAnswer = { lead: string; second: string | null; rest: string[] };
export type CardFold = { title: string; body: ReactNode; testId?: string };

export function Folds({ folds }: { folds: CardFold[] }) {
  return folds.map((f) => (
    <details key={f.title} className="ac-fold" data-testid={f.testId}><summary><ChevronRight size={15} aria-hidden="true" /> {f.title}</summary><div>{f.body}</div></details>
  ));
}

export function AnswerCard({ answers, method, figures, folds, old, actions, testId = "answer-card" }: {
  /** one for each thing asked, in the order asked; the first leads */
  answers: CardAnswer[];
  method: string;
  figures: ReactNode;
  folds: CardFold[];
  /** what to say, and what to offer, where the values have changed since */
  old?: ReactNode;
  actions?: ReactNode;
  testId?: string;
}) {
  return (
    <article className="ac" data-testid={testId} data-state={old ? "old" : "current"}>
      {old ? <p className="ac-old" data-testid={`${testId}-old`}>{old}</p> : null}
      {answers.map((a, k) => (
        <div key={k} className={k ? "ac-more" : "ac-first"} data-testid={`${testId}-answer`}>
          <h3 data-testid={`${testId}-lead`}><Figured heading={a.lead} large={!k} /></h3>
          {a.second ? <p className="ac-second">{keepUnits(a.second)}</p> : null}
          {a.rest.length > 4 ? <ul>{a.rest.map((line, n) => <li key={n}>{keepUnits(line)}</li>)}</ul> : a.rest.map((line, n) => <p key={n} className="ac-rest">{keepUnits(line)}</p>)}
        </div>
      ))}
      <p className="ac-method">{method}</p>
      {figures ? <div className="ac-figs">{figures}</div> : null}
      <Folds folds={folds} />
      {actions ? <div className="ac-actions">{actions}</div> : null}
    </article>
  );
}
