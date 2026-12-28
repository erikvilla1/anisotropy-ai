"use client";

/** What makes a joint stronger (ADR-0236 amendment 1, ADR-0238 amendment 4): the words, a bar for each input from the least to the most its
 * changes bring, with the joint as it is a line through them all, and every trial in a table. The numbers are the engine's. */

import type { Checks } from "@/lib/load-stands";
import { useState, type ReactNode } from "react";
import { improveView, type Improved, type ImproveView } from "@/lib/improve";
import { shown } from "@/lib/repair";
import { CATEGORICAL } from "@/lib/studio-colors";
import type { ValuesUsed } from "@/lib/load-taken";
import { AnswerCard, type CardFold } from "./answer-card";
import { CardFigure, useWidth } from "./card-plot";
import { CompareTable } from "./compare-card";

function ImproveBars({ view }: { view: ImproveView }) {
  const [box, W] = useWidth();
  const [at, setAt] = useState<number | null>(null);
  const each = 38, T = 22, H = T + view.bars.length * each + 4, low = Math.min(...view.bars.map((b) => b.low)), high = Math.max(...view.bars.map((b) => b.high)), long = high - low || 1;
  const L = 34, R = 34, X = (v: number) => L + ((v - low) / long) * (W - L - R), now = X(view.present);
  return (
    <div className="ac-plot" ref={box}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" data-testid="improve-bars" aria-label={`${view.what}, in ${view.unit}, for each input tried. ${view.bars.map((b) => b.said).join(". ")}.`} onPointerLeave={() => setAt(null)}>
        {view.bars.map((b, k) => {
          const y = T + k * each, x = X(b.low), wide = Math.max(2, X(b.high) - x), flat = b.high - b.low < 0.005 * view.present;
          return (
            <g key={b.name} data-strong={b.strong} onPointerEnter={() => setAt(k)}>
              <rect x={0} y={y} width={W} height={each} fill="transparent" />
              <text x={0} y={y + 13} className={b.strong ? "ac-strong" : undefined}>{b.name}</text>
              <rect x={x} y={y + 19} width={wide} height={11} rx={2} fill={CATEGORICAL[0]} opacity={b.strong || at === k ? 1 : 0.55} />
              {!flat && b.low < view.present * 0.995 ? <text x={x - 5} y={y + 29} textAnchor="end">{shown(b.low, 3)}</text> : null}
              {!flat && b.high > view.present * 1.005 ? <text x={x + wide + 5} y={y + 29}>{shown(b.high, 3)}</text> : null}
            </g>
          );
        })}
        <line x1={now} x2={now} y1={16} y2={H} className="ac-limit" /><text x={Math.min(Math.max(now, 50), W - 50)} y={11} textAnchor="middle" className="ac-strong">{`now, ${shown(view.present)}`}</text>
      </svg>
      <p className="ac-key">{at === null ? null : <span className="ac-readout">{view.bars[at].said}</span>}</p>
    </div>
  );
}

export function ImproveCard({ found, under, check, bonded, method, folds = [], old, actions, used }: { found: Improved; under?: string[]; check?: Pick<Checks, "width" | "strengths"> | null; bonded?: { pushed: boolean; single: boolean; sheared?: boolean }; method: string; folds?: CardFold[]; used?: ValuesUsed; old?: ReactNode; actions?: ReactNode }) {
  if (found.refused) return <div className="ac-gap" data-testid="improve-gap"><p><strong>What would help could not be worked</strong></p><p>{found.refused}</p></div>;
  const view = improveView(found, under, bonded);
  return <AnswerCard testId="improve-card" answers={[{ lead: view.lead, second: view.second, rest: view.rest, check }]} method={method} old={old} actions={actions} used={used}
    figures={view.bars.length ? <CardFigure title={`What each input does to ${view.what}`} note={view.unit}><ImproveBars view={view} /></CardFigure> : null}
    folds={[{ title: "Every input tried", testId: "improve-table", body: <CompareTable table={view.table} /> }, ...folds]} />;
}
