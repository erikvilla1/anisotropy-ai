"use client";

import { WingChat } from "./wing-chat";
import { useWing } from "./wing-context";

/** The right column of the wing workspace (ADR-0118): the conversation, the same in every view (ADR-0227 amendments 2 and 3). It words the
 * engine's report and computes nothing; the chat changes the wing only when the engineer taps Apply. What governs and why is under the
 * answer's details, and is answered when asked. */
export function WingAssistant() {
  const { problem } = useWing();
  return (
    <div className="studio-panel wing-assistant" data-talk="true" data-testid="wing-assistant">
      <h3>Wing assistant</h3>
      {problem ? <p className="studio-alert" role="alert">{problem}</p> : null}
      <WingChat />
    </div>
  );
}
