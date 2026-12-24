"use client";

import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Box, Grid3x3, House, Layers, MessageSquare, PanelLeft } from "lucide-react";
import { SHOW_CHAT, SHOW_MODEL, showsChat, VIEW_PARAM } from "@/lib/work-view";
import { WORKSPACE_ROOT } from "@/lib/workspaces";

/** Whether the page shows its conversation, as its address says (`lib/work-view.ts`), and the way to change it. */
export function useChatView(offered: boolean): [boolean, (chat: boolean) => void] {
  const [chat, setChat] = useState(false);
  useLayoutEffect(() => { setChat(offered && showsChat(window.location.search)); }, [offered]); // the page is built without an address
  const show = useCallback((next: boolean) => {
    const url = new URL(window.location.href);
    if (next) url.searchParams.set(VIEW_PARAM, "chat"); else url.searchParams.delete(VIEW_PARAM);
    window.history.replaceState(window.history.state, "", url);
    setChat(next);
  }, []);
  useEffect(() => { // a button of the chat asked to see something on the model
    const onShow = () => { if (showsChat(window.location.search)) show(false); };
    const onChat = () => show(true);
    window.addEventListener(SHOW_MODEL, onShow);
    window.addEventListener(SHOW_CHAT, onChat);
    return () => { window.removeEventListener(SHOW_MODEL, onShow); window.removeEventListener(SHOW_CHAT, onChat); };
  }, [show]);
  return [chat, show];
}

/** Whether the work is shown as its conversation, said by the page's shell to what it holds. */
export const TalkView = createContext(false);
export const useTalkView = (): boolean => useContext(TalkView);

/** What a view's button does: a place to go, or something done here. */
type Go = string | (() => void);

/** Chat, CAD and FEA at the top of the work (ADR-0124 amendment 4): the same conversation and the same values in each. A button shows only
 * where the work has that view; a part from a file has its shape and its analysis on one page, `both`; a
 * laminate, worked by hand, has neither, and its stack with its answer is the view beside the talk (ADR-0227 amendment 3). */
export function ViewSwitch({ view, chat, cad, fea, both, laminate }: { view: "chat" | "cad" | "fea" | "both" | "laminate"; chat: Go; cad?: Go; fea?: Go; both?: Go; laminate?: Go }) {
  const router = useRouter();
  const button = (of: typeof view, title: string, Icon: typeof Box, go: Go | undefined) => go === undefined ? null : (
    <button type="button" aria-pressed={view === of} data-testid={`view-${of}`} onClick={() => { if (typeof go === "string") router.push(go); else go(); }}>
      <Icon size={15} aria-hidden="true" /> {title}
    </button>
  );
  return (
    <div className="wk-views" role="group" aria-label="View" data-testid="workspace-views">
      {button("chat", "Chat", MessageSquare, chat)}{button("cad", "CAD", Box, cad)}{button("fea", "FEA", Grid3x3, fea)}{button("both", "CAD and FEA", Box, both)}{button("laminate", "Laminate", Layers, laminate)}
    </div>
  );
}

/** The bar across the top of a conversation: the way to the earlier ones on a narrow screen, the logo, what it is about, the views. */
export function ChatTop({ title, views, side, onSide }: { title: ReactNode; views: ReactNode; side: boolean; onSide: (open: boolean) => void }) {
  return (
    <header className="wk-top" data-testid="workspace-top">
      <div className="wk-name">
        <button type="button" className="wk-icon wk-side-toggle" aria-expanded={side} aria-controls="workspace-side" onClick={() => onSide(!side)} data-testid="workspace-side-toggle">
          <PanelLeft size={17} aria-hidden="true" /><span className="sr-only">Earlier conversations</span>
        </button>
        <Link className="wordmark wk-brand" href={WORKSPACE_ROOT} aria-label="New conversation" title="New conversation" data-testid="cv-brand">
          <span className="brand-mark" aria-hidden="true" /><span className="brand-name" aria-hidden="true">Anisotropy</span>
        </Link>
        <span className="wk-sep" aria-hidden="true">/</span><div className="wk-title" data-testid="workspace-title">{title}</div>
      </div>
      {views}
      <div className="wk-top-r">
        <Link className="wk-icon" href="/" title="Back to website" data-testid="cv-home"><House size={16} aria-hidden="true" /><span className="sr-only">Back to website</span></Link>
      </div>
    </header>
  );
}
