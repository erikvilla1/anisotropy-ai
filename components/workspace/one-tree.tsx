"use client";

import type { ReactNode } from "react";
import { sourceWords, type OneTree, type TreeGroupId, type TreeRow } from "@/lib/one-tree";
import { StepPanel } from "./panels/step-panel";

/** The names a page's tests already know a group's list and rows by, kept so a page that moves to the one tree keeps them. */
export type TreeNames = Partial<Record<TreeGroupId, { list: string; row: string }>>;

const rowWords = (row: TreeRow): string => (row.numbered ? `${row.id}${row.label ? ` · ${row.label}` : ""}` : row.label);

/** The one model tree (ADR-0206 amendment 4), read-only: each group the model holds something of, each row with where its value came
 * from, a change proposed and not approved drawn dashed, and what a solve still needs. A source all rows of a group share is said once,
 * beside the group's title. The source's words are drawn by the style sheet from `data-words`, so a row's text is the model's alone. */
export function ModelTree({ tree, testId, names = {}, under = {} }: {
  tree: OneTree; testId: string; names?: TreeNames;
  /** what a page puts under a group's rows, e.g. the button that brings another file */
  under?: Partial<Record<TreeGroupId, ReactNode>>;
}) {
  return (
    <div className="studio-form ws-rail-panels ws-tree" data-testid={testId}>
      {tree.groups.map((group) => {
        const shared = group.rows.every((r) => !r.proposed && r.source === group.rows[0].source) ? sourceWords(group.rows[0]) : null;
        const count = group.rows.filter((r) => !r.proposed).length;
        const note = [group.id === "geometry" ? `${count} ${count === 1 ? "wall" : "walls"}` : null, shared].filter(Boolean).join(" · ");
        return (
          <StepPanel key={group.id} id={`tree-${group.id}`} title={group.title} note={note || undefined}>
            {group.caption ? <p className="ws-tree-caption" data-testid={`${testId}-caption`}>{group.caption}</p> : null}
            {group.says ? <p className="studio-hint" data-testid={`${testId}-says`}>{group.says}</p> : null}
            <dl className="ws-tree-values part-tree-rows" aria-label={group.title} data-testid={names[group.id]?.list ?? `tree-${group.id}`}>
              {group.rows.map((row) => (
                <div key={`${row.proposed ? "p" : "m"}-${row.id}`} data-row={row.id} data-source={row.source} data-proposed={row.proposed ? "true" : undefined}
                  title={row.quote ? `You said: “${row.quote}”` : undefined}
                  {...(names[group.id] && (!row.proposed || group.id === "design") ? { [names[group.id]!.row]: row.id } : {})}>
                  <dt>{rowWords(row)}{shared ? null : <span className="ws-tree-source" data-words={sourceWords(row)} />}</dt>
                  <dd>{row.value}{row.detail ? <span className="ws-tree-est"> {row.detail}</span> : null}</dd>
                </div>
              ))}
            </dl>
            {under[group.id] ?? null}
          </StepPanel>
        );
      })}
      {tree.needed.length ? (
        <div className="ws-tree-needed" data-testid="tree-needed">
          <p className="ws-tree-caption">Still needed</p>
          <ul>{tree.needed.map((line) => <li key={line}>{line}</li>)}</ul>
          <p className="studio-hint">Say it to the assistant in your own words.</p>
        </div>
      ) : null}
    </div>
  );
}
