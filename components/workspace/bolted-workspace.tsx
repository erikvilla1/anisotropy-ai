"use client";

import { useState } from "react";
import { BoltedChat } from "./bolted-chat";
import { ConversationProvider, useConversation } from "./conversation";
import { ConversationHead } from "./conversation-menu";
import { Earlier } from "./earlier";
import { ChatTop } from "./view-switch";

/** The bolted joint's page (ADR-0236): one conversation, with its own joint or patch. It has no model to show beside the talk, so it has no
 * views to switch between; each answer carries its own drawing and graph. */
export function BoltedWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <ConversationProvider apiBaseUrl={apiBaseUrl} kind="bolted" legacy={() => null}>
      <Shell apiBaseUrl={apiBaseUrl} />
    </ConversationProvider>
  );
}

function Shell({ apiBaseUrl }: { apiBaseUrl: string }) {
  const { id } = useConversation();
  const [side, setSide] = useState(false);
  const [title, setTitle] = useState("Bolted joint");
  return (
    <div className="cv-shell" data-view="chat" data-page="bolted" data-side={side ? "open" : "closed"}>
      <ChatTop title={title} views={<span />} side={side} onSide={setSide} />
      <Earlier apiBaseUrl={apiBaseUrl} current={id} />
      <section className="cv-chat" aria-label="Conversation">
        <div className="studio-panel wing-assistant" data-talk="true" data-testid="bolted-assistant">
          <ConversationHead title="Bolted joint assistant" what="bolted joint" />
          <BoltedChat apiBaseUrl={apiBaseUrl} onTitle={setTitle} />
        </div>
      </section>
    </div>
  );
}
