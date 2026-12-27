"use client";

import { useState } from "react";
import { PliesChat } from "./plies-chat";
import { ConversationProvider, useConversation } from "./conversation";
import { ConversationHead } from "./conversation-menu";
import { Earlier } from "./earlier";
import { ChatTop } from "./view-switch";

/** The page of a laminate worked by hand (ADR-0247): one conversation, with its own laminate. It has no model to show beside the talk, so it has no
 * views to switch between; each answer carries its own drawing and graph. */
export function PliesWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <ConversationProvider apiBaseUrl={apiBaseUrl} kind="plies" legacy={() => null}>
      <Shell apiBaseUrl={apiBaseUrl} />
    </ConversationProvider>
  );
}

function Shell({ apiBaseUrl }: { apiBaseUrl: string }) {
  const { id } = useConversation();
  const [side, setSide] = useState(false);
  const [title, setTitle] = useState("Laminate by hand");
  return (
    <div className="cv-shell" data-view="chat" data-page="plies" data-side={side ? "open" : "closed"}>
      <ChatTop title={title} views={<span />} side={side} onSide={setSide} />
      <Earlier apiBaseUrl={apiBaseUrl} current={id} />
      <section className="cv-chat" aria-label="Conversation">
        <div className="studio-panel wing-assistant" data-talk="true" data-testid="plies-assistant">
          <ConversationHead title="Laminate assistant" what="laminate" />
          <PliesChat apiBaseUrl={apiBaseUrl} onTitle={setTitle} />
        </div>
      </section>
    </div>
  );
}
