"use client";

import { ConversationHead } from "./conversation-menu";
import { RepairChat } from "./repair-chat";
import { useRepair } from "./repair-context";

/** The right column of the repair's page (ADR-0135): the conversation, the same in every view (ADR-0227 amendment 2). Each answer in it
 * carries its own words and its own values (ADR-0136 amendment 10); how the two answers of one repair differ is in the band under the model. */
export function RepairAssistant() {
  const { problem } = useRepair();
  return (
    <div className="studio-panel wing-assistant" data-talk="true" data-testid="repair-assistant">
      <ConversationHead title="Repair assistant" what="repair" />
      {problem ? <p className="studio-alert" role="alert">{problem}</p> : null}
      <RepairChat />
    </div>
  );
}
