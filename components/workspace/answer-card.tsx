"use client";

/** An answer worked by hand, given in the conversation (ADR-0184 amendment 31): the answer first, then a drawing and a graph, then what it
 * was worked with and how, folded. Used by every page that answers so; each hands it the words and the drawings, and it computes nothing. */

import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { checkYours, type Checks } from "@/lib/load-stands";
import { usedTitle, type ValuesUsed } from "@/lib/load-taken";
import { keepUnits } from "@/lib/number-format";
import { Figured } from "./answer-steps";

export type CardAnswer = { lead: string; second: string | null; rest: string[]; /** what else of it the reader is asked to check, beside the load */ check?: Pick<Checks, "width" | "strengths"> | null };
export type CardFold = { title: string; body: ReactNode; testId?: string };

/** The values an answer was worked with, by name and never folded; nothing where another card of the reply lists them. */
export const ValuesShown = ({ used, testId }: { used: ValuesUsed; testId: string }) => (used.values.length
  ? <section className="ac-used" aria-label={usedTitle(used)}><p>{usedTitle(used)}</p><dl className="ac-values" data-testid={`${testId}-values`}>{used.values.map((r, n) => <div key={n}><dt>{r.is}</dt><dd>{keepUnits(r.value)}</dd></div>)}</dl></section> : null);

export function AnswerCard({ answers, method, solvedFor, figures, folds, old, actions, used, testId = "answer-card" }: {
  /** one for each thing asked, in the order asked; the first leads */
  answers: CardAnswer[];
  method: string; /** the case the answers were read from, said by code (ADR-0099 amendment 19) */ solvedFor?: string | null;
  figures: ReactNode;
  folds: CardFold[];
  /** how the load was taken, right under the lead; what the message's numbers were worked out to, and every value used, by name: in the answer's own text, never folded */
  used?: ValuesUsed;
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
          {k || !(used?.taken || a.check) ? null : <p className="ac-rest" data-testid={`${testId}-check`}>{keepUnits(checkYours({ ...used?.taken, ...a.check }) ?? "")}</p>}
          {a.second ? <p className="ac-second">{keepUnits(a.second)}</p> : null}
          {k ? null : used?.from.map((line) => <p key={line} className="ac-rest" data-testid={`${testId}-from`}>{keepUnits(line)}</p>)}
          {!k && used?.solved ? <p className="ac-rest" data-testid={`${testId}-solved`}>{keepUnits(used.solved)}</p> : null}
          {a.rest.length > 4 ? <ul>{a.rest.map((line, n) => <li key={n}>{keepUnits(line)}</li>)}</ul> : a.rest.map((line, n) => <p key={n} className="ac-rest">{keepUnits(line)}</p>)}
        </div>
      ))}
      {used ? <ValuesShown used={used} testId={testId} /> : null}
      <p className="ac-method">{method}</p>
      {solvedFor ? <p className="ac-method" data-testid="card-solved-for">{keepUnits(solvedFor)}</p> : null}
      {figures ? <div className="ac-figs">{figures}</div> : null}
      {folds.map((f) => (
        <details key={f.title} className="ac-fold" data-testid={f.testId}><summary><ChevronRight size={15} aria-hidden="true" /> {f.title}</summary><div>{f.body}</div></details>
      ))}
      {actions ? <div className="ac-actions">{actions}</div> : null}
    </article>
  );
}
