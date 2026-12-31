"use client";

import { useEffect, useRef, useState } from "react";
import { History, Plus, Trash2 } from "lucide-react";
import { BACKUP_NOTE } from "@/lib/backup-note";
import { Slot } from "./canvas-slots";
import { useConversation } from "./conversation";

/** When a conversation last changed, as short as a list needs it: the time today, else the day. */
function when(at: string): string {
  const then = new Date(at);
  if (Number.isNaN(then.getTime())) return "";
  const today = new Date();
  if (then.toDateString() === today.toDateString()) return then.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
  return then.toLocaleDateString("en-US", { month: "short", day: "numeric", ...(then.getFullYear() === today.getFullYear() ? {} : { year: "numeric" }) });
}

/** The head of a chat that has conversations (ADR-0235): its title, a new conversation, and the ones before, each opened or deleted.
 * `what` names what each one holds, a joint or a repair. */
export function ConversationHead({ title, what }: { title: string; what: string }) {
  const { opened, id, kept, notice, list, readList, open, remove } = useConversation();
  const [shown, setShown] = useState(false);
  const [asking, setAsking] = useState<string | null>(null); // the conversation asked about before it is deleted
  const [problem, setProblem] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!shown) return;
    setAsking(null); setProblem("");
    readList();
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setShown(false); };
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape") { e.stopPropagation(); setShown(false); toggle.current?.focus(); } };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", escape, true);
    return () => { document.removeEventListener("pointerdown", away); document.removeEventListener("keydown", escape, true); };
  }, [shown, readList]);

  const go = (to: string | null) => { setShown(false); if (to === null ? id !== null : to !== id) void open(to); };
  const others = list?.length ?? 0;
  return (
    <div className="conv-head">
      <h3>{title}</h3>
      {/* the frame's top bar holds the buttons where it has room for them (ADR-0227 amendment 2), else the chat's own head does */}
      <Slot name="tools" here>
      <div className="conv-tools-box" ref={box}>
      <div className="conv-tools">
        <button type="button" className="icon-button" onClick={() => go(null)} disabled={!opened || id === null} title={`New conversation, with a ${what} of its own`} data-testid="conversation-new">
          <Plus size={16} aria-hidden="true" /><span className="sr-only">New conversation</span>
        </button>
        <button ref={toggle} type="button" className="icon-button" aria-expanded={shown} aria-controls="conversation-list" onClick={() => setShown((s) => !s)} disabled={!opened}
          title="Past conversations" data-testid="conversation-past">
          <History size={16} aria-hidden="true" /><span className="sr-only">Past conversations</span>
        </button>
      </div>
      {shown ? (
        <div className="conv-list" id="conversation-list" data-testid="conversation-list">
          {list === null ? <p className="chat-note">Reading your conversations…</p> : !others ? <p className="chat-note">No conversations yet. Each one keeps its own {what}.</p> : (
            <ul>
              {list.map((c) => (
                <li key={c.id} data-current={c.id === id}>
                  {asking === c.id ? (
                    <div className="conv-ask" role="alertdialog" aria-label="Delete this conversation?">
                      <span>Delete it and its {what} for good? {BACKUP_NOTE}</span>
                      <button type="button" className="studio-text-button" data-testid="conversation-delete-yes"
                        onClick={() => { void remove(c.id).then((done) => { setAsking(null); setProblem(done ? "" : "It could not be deleted right now. Try again."); }); }}>Delete</button>
                      <button type="button" className="studio-text-button" onClick={() => setAsking(null)}>Keep</button>
                    </div>
                  ) : (
                    <>
                      <button type="button" className="conv-open" aria-current={c.id === id} onClick={() => go(c.id)} data-testid="conversation-open">
                        <span>{c.name || `Untitled ${what}`}</span><time dateTime={c.updated_at}>{when(c.updated_at)}</time>
                      </button>
                      <button type="button" className="icon-button" onClick={() => setAsking(c.id)} data-testid="conversation-delete">
                        <Trash2 size={14} aria-hidden="true" /><span className="sr-only">Delete {c.name || `Untitled ${what}`}</span>
                      </button>
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
          {problem ? <p className="chat-problem" role="alert">{problem}</p> : null}
        </div>
      ) : null}
      </div>
      </Slot>
      {kept === "elsewhere" ? (
        <p className="conv-notice" role="alert" data-testid="conversation-notice">This conversation was changed in another window, so nothing more is saved from this one.{" "}
          <button type="button" className="studio-text-button" onClick={() => window.location.reload()}>Reload to see it as it is now</button></p>
      ) : kept === "nowhere" ? (
        <p className="conv-notice" role="alert" data-testid="conversation-notice">This conversation could not be saved, and this browser has no room for it. Keep this page open; it is tried again.</p>
      ) : notice ? <p className="conv-notice" role="status" data-testid="conversation-notice">{notice}</p> : null}
    </div>
  );
}
