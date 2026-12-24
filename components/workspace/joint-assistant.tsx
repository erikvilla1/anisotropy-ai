"use client";

import { JointChat } from "./joint-chat";
import { useJoint } from "./joint-context";
import { ConversationHead } from "./conversation-menu";

/** The right column of the joint's page (ADR-0184): the conversation, the same in every view (amendment 33). Each answer in it carries its
 * own words and its own values; what the numbers are and leave out is under the answer's Assumptions and under Details beside the model. */
export function JointAssistant() {
  const { problem } = useJoint();
  return (
    <div className="studio-panel wing-assistant" data-talk="true" data-testid="joint-assistant">
      <ConversationHead title="Joint assistant" what="joint" />
      {problem ? <p className="studio-alert" role="alert">{problem}</p> : null}
      <JointChat />
    </div>
  );
}
