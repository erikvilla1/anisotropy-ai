"use client";

import { useState } from "react";
import { ScarfChat } from "./scarf-chat";
import { ConversationProvider, useConversation } from "./conversation";
import { ConversationHead } from "./conversation-menu";
import { Earlier } from "./earlier";
import { ChatTop } from "./view-switch";

/** The flush scarf's page (ADR-0243 amendment 3): one conversation, with its own repair or joint. It has no model to show beside the talk, so it has no
 * views to switch between; each answer carries its own drawing and graph. */
export function ScarfWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <ConversationProvider apiBaseUrl={apiBaseUrl} kind="scarf" legacy={() => null}>
      <Shell apiBaseUrl={apiBaseUrl} />
    </ConversationProvider>
  );
}

function Shell({ apiBaseUrl }: { apiBaseUrl: string }) {
  const { id } = useConversation();
  const [side, setSide] = useState(false);
  const [title, setTitle] = useState("Scarf repair");
  return (
    <div className="cv-shell" data-view="chat" data-page="scarf" data-side={side ? "open" : "closed"}>
      <ChatTop title={title} views={<span />} side={side} onSide={setSide} />
      <Earlier apiBaseUrl={apiBaseUrl} current={id} />
      <section className="cv-chat" aria-label="Conversation">
        <div className="studio-panel wing-assistant" data-talk="true" data-testid="scarf-assistant">
          <ConversationHead title="Scarf repair assistant" what="scarf repair" />
          <ScarfChat apiBaseUrl={apiBaseUrl} onTitle={setTitle} />
        </div>
      </section>
    </div>
  );
}
