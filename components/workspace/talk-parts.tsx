"use client";

/** What the answers of a conversation share (ADR-0184 amendment 31, ADR-0136 amendment 10): what is being done, an explanation from our own
 * pages, and what an answer says once the values it was worked with have changed. */

import { Check, LoaderCircle } from "lucide-react";
import { answerGeneral } from "@/lib/studio-api";
import type { PlanAnswer } from "@/lib/plan-kinds";
import { notAnswered, type UnreadLine } from "@/lib/proposals";
import { generalLines } from "@/lib/result-why";
import type { UnreadPart } from "@/lib/studio-api";
import { UnreadList } from "@/components/studio/proposal-card";

export type Work = "joint" | "repair" | "bolted" | "scarf";

/** An explanation asked for, in the words of our own pages, or null where they have none to give: the numbers under it stand without.
 * `about` names the subject whose pages are searched first. */
export async function explained(apiBaseUrl: string, question: string, about?: "repair" | "scarf"): Promise<PlanAnswer["prose"]> {
  try {
    const { prose, sources } = generalLines(await answerGeneral(apiBaseUrl, question, [], undefined, about));
    return prose.length ? { lines: prose, from: sources.length ? `From our pages: ${sources.join("; ")}` : null } : null;
  } catch { return null; }
}

/** What is being done, a line each, the last one still going. */
/** A line that stands over the message box while what it says is true of what the page holds (`lib/old-values.ts`). */
export function StandingWarning({ lines }: { lines: string[] }) {
  return lines.length ? <div className="studio-alert" role="alert" data-testid="old-values-warning">{lines.map((line) => <p key={line}>{line}</p>)}</div> : null;
}

export function Doing({ what, done, now }: { what: Work; done: string[]; now: string | null }) {
  return (
    <ul className="chat-steps ac-doing" data-testid={`${what}-doing`} role="status">
      {done.map((line) => <li key={line}><Check size={13} aria-hidden="true" /> {line}</li>)}
      {now ? <li><LoaderCircle size={13} className="plan-spin" aria-hidden="true" /> {now}</li> : null}
    </ul>
  );
}

/** The words under an answer whose joint or repair has changed since, and the way to the same question on it as it is. */
export function OldAnswer({ what, onAgain }: { what: Work; onAgain: () => void }) {
  return <>The {what} has changed since, so this answer is for the values it had. <button type="button" onClick={onAgain} data-testid={`${what}-again`}>Answer it for the {what} as it is</button></>;
}

/** What was asked or stated and is not in the answer above it, each in the message's own words with why (ADR-0144 amendment 38). */
export function NotAnswered({ parts }: { parts: UnreadPart[] }) {
  return <NotInAnswer lines={notAnswered(parts)} />;
}

/** The same, from the lines kept with an answer. */
export function NotInAnswer({ lines }: { lines: UnreadLine[] }) {
  return lines.length ? <div className="ac-gap" data-testid="not-answered"><p><strong>Not in this answer</strong></p><UnreadList lines={lines} /></div> : null;
}
