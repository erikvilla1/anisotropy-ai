"use client";

import type { ReactNode } from "react";
import { answerGeneral, assistantInfo, designNamed, StudioError, type GeneralAnswer, type TheorySource } from "@/lib/studio-api";
import { generalLines, reportLink, sourceName } from "@/lib/result-why";
import { applyMessage } from "@/lib/studio-chat";
import { blankForm } from "@/lib/studio-form";
import { asksToStart, kindOnly, readBolted, readJoint, readRepair, readScarf, saysNoWord, statesValues, type WorkTarget } from "@/lib/work-intent";
import { ASKED_KINDS } from "@/lib/workspaces";

/** Whether the coupon chat's own patterns read rows in a message, so it is worth carrying to it (ADR-0124). */
export const couponReads = (text: string): boolean => applyMessage({ ...blankForm(), date: "" }, text).understood.length > 0;

/** The name the library's find calls a design by in a statement (ADR-0215 amendment 5), where the deployment works a sentence as
 * stages of agents with a model reading, as the start asks it; null otherwise, or for a message that only picks a kind of work. */
export async function libraryName(apiBaseUrl: string, text: string): Promise<string | null> {
  if (!apiBaseUrl || saysNoWord(text) || kindOnly(text) || !(asksToStart(text) || statesValues(text))) return null;
  const info = await assistantInfo(apiBaseUrl);
  return info?.stages === true && info.proposes ? designNamed(apiBaseUrl, text) : null;
}

/** What a question about finite elements is answered with (ADR-0124): the answer from our theory pages, or why there is none. */
export type TheorySaid = { answer: GeneralAnswer } | { failed: string } | "no service";
export async function theoryAnswer(apiBaseUrl: string, text: string): Promise<TheorySaid> {
  if (!apiBaseUrl) return "no service";
  try { return { answer: await answerGeneral(apiBaseUrl, text, [...ASKED_KINDS]) }; }
  catch (error) { return { failed: error instanceof StudioError ? error.message : "Try again." }; }
}

/** What the answer offers to set up next, never done on its own: the kind the question named in fixed words or the one the model read in
 * it, and a page of its own the question named, a patch or a scarf repair, a bonded or a bolted joint. */
export function offersOf(said: TheorySaid, asked: string, named: WorkTarget | null): { target: WorkTarget | null; page: "repair" | "joint" | "bolted" | "scarf" | null } {
  const page = readBolted(asked) === "about" ? "bolted" : readScarf(asked) === "about" ? "scarf" : readRepair(asked) === "about" ? "repair" : readJoint(asked) === "about" ? "joint" : null;
  if (typeof said === "string" || !("answer" in said)) return { target: null, page: null };
  const { start } = said.answer;
  return { target: (named && named !== "fea" ? named : null) ?? (start === "coupon" || start === "wing" ? start : null), page };
}

/** A source as an answer names it; a published repair's report and page open the report at its publisher's (ADR-0242). */
export function SourceName({ source }: { source: TheorySource }) {
  const url = reportLink(source);
  return url ? <span>{source.document}, {source.title} (<a className="source-link" href={url} target="_blank" rel="noopener noreferrer">{source.cited}</a>)</span> : <span>{sourceName(source)}</span>;
}

/** The answer in the product's own words (ADR-0091), with the pages it came from and `chips` under it. */
export function TheoryAnswer({ answer, chips }: { answer: GeneralAnswer; chips: ReactNode }) {
  const { prose, sources } = generalLines(answer);
  return (
    <div data-testid="fea-start-answer-body" data-covered={answer.covered} data-writer={answer.writer}>
      {prose.length ? prose.map((line, i) => <p key={i}>{line}</p>)
        : sources.length ? <p>Our theory pages hold this. Read:</p> : <p>Our theory pages do not cover that yet.</p>}
      {sources.length ? <ul className="chat-understood" data-testid="fea-start-sources">{answer.sources.map((s) => <li key={s.id}><SourceName source={s} /></li>)}</ul> : null}
      {chips}
    </div>
  );
}
