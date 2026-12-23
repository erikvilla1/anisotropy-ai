"use client";

import { adhesiveLine, adhesiveName, jointHeadline, notAStrength } from "@/lib/joint";
import { showPanel } from "./panels/step-panel";
import { JointChat } from "./joint-chat";
import { useJoint } from "./joint-context";
import { AnswerBasis } from "./answer-basis";
import { ConversationHead } from "./conversation-menu";
import { JointScope } from "./joint-stage";

/** The right column of the joint's page (ADR-0184): what the answer is and what it leaves out, said first, then the answer in words
 * for each adhesive, and the joint's chat under them (amendment 2). It words the engine's report and computes nothing. */
export function JointAssistant() {
  const { basis, answer, problem } = useJoint();
  return (
    <div className="studio-panel wing-assistant" data-testid="joint-assistant">
      <ConversationHead title="Joint assistant" what="joint" />
      <div className="wing-explain repair-explain" data-testid="joint-what">
        <h3>What this answer is</h3>
        <JointScope testId="joint-scope-assistant" />
      </div>
      {problem ? <p className="studio-alert" role="alert">{problem}</p> : null}
      {answer ? (
        <>
          <AnswerBasis lines={basis} testId="answer-basis-assistant" />
          <p className="wing-verdict"><strong>{jointHeadline(answer.report)}.</strong></p>
          {answer.report.adhesives.map((a, i) => (
            <p key={i} data-testid="joint-assistant-adhesive"><strong>{adhesiveName(a, i)}</strong>: {adhesiveLine(a, answer.report)}.</p>
          ))}
          {answer.report.adhesives.some((a) => a.elastic_limit_load !== null) ? <p className="studio-hint">{notAStrength(answer.report)}</p> : null}
        </>
      ) : <p className="studio-muted">The joint&apos;s answer appears here once it is worked.</p>}
      <p className="studio-hint">Change the joint in the model tree: it is worked again on every change.</p>
      <button type="button" className="studio-text-button" onClick={() => showPanel("joint-steps")}>Open the steps</button>
      <JointChat />
    </div>
  );
}
