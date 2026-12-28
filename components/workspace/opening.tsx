"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowUp, Grid3x3, Layers, MessageSquare, Paperclip, Plus } from "lucide-react";
import { newFeaProject, newLaminateProject, opening, readProjects, writeProjects } from "@/lib/project-store";
import { MAX_MESSAGE } from "@/lib/studio-api";
import { privateAnswerOnStart } from "@/lib/chat-private";
import { saidIn } from "@/lib/conversation";
import { typedMessage } from "@/lib/message-text";
import { offerCarries, TARGET_TITLES } from "@/lib/work-intent";
import { feaKind, PART_ENTRY, PART_HREF, workspace, WORKSPACES, type FeaKindId, type WorkspaceId } from "@/lib/workspaces";
import { browserStorage, useOffered } from "@/components/studio/project-context";
import { makeId } from "@/lib/project-store";
import { ConversationProvider, KeptEntryView, useConversation, useKeptTalk, type KeptWordsEntry } from "./conversation";
import { Earlier } from "./earlier";
import { goTo } from "./go-to";
import { offersOf, TheoryAnswer } from "./theory-answer";
import { useStart, type StartAnswer } from "./use-start";
import { ChatTop, ViewSwitch } from "./view-switch";
import { useEarlyWords } from "@/components/use-early-words";

/** `/workspace` (ADR-0124 amendment 4): a new conversation, with the earlier ones on the left and Chat, CAD and FEA at the top. A message
 * is answered here, asked back about, or opens its work, which goes on as the same conversation on the work's own page. */
export function WorkspaceOpening({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <ConversationProvider apiBaseUrl={apiBaseUrl} kind="chat" legacy={() => null}>
      <OpeningChat apiBaseUrl={apiBaseUrl} />
    </ConversationProvider>
  );
}

type Entry =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "assistant"; title?: string; body: ReactNode; testId?: string }
  | { id: number; role: "live" } // the card that waits for the engineer, drawn from the start's own state
  | KeptWordsEntry;
type NewEntry = Entry extends infer E ? E extends { id: number } ? Omit<E, "id"> : never : never;

/** One of each kind of request the chat reads (ADR-0124), with where it is answered. */
const TRIES = [
  { say: "What is a mesh convergence study?", where: "Answered in the chat", icon: MessageSquare },
  { say: "I want to test some coupons", where: "Set up for FEA", icon: Grid3x3 },
  { say: "ABD matrix of a [0/90]s laminate", where: "Opens in Laminate", icon: Layers },
] as const;

function OpeningChat({ apiBaseUrl }: { apiBaseUrl: string }) {
  const router = useRouter();
  const offered = useOffered(apiBaseUrl);
  const { id, pass, notice } = useConversation();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [said, setSaid] = useState("");
  const askBox = useRef<HTMLTextAreaElement>(null);
  useEarlyWords(askBox, setSaid);
  const [side, setSide] = useState(false); // on a narrow screen the list opens over the chat
  const nextId = useRef(1);
  const thread = useRef<HTMLDivElement>(null);
  const add = useCallback((entry: NewEntry) => setEntries((list) => [...list, { ...entry, id: nextId.current++ } as Entry]), []);
  const talk = useKeptTalk<Entry>("chat", entries, setEntries, { nextId: () => nextId.current++, restore: (e) => (e.role === "user" ? e : null), words: (e) => e.role !== "user" });

  const openWork = useCallback((href: string, all = false) => { pass(href, all); router.push(href); }, [pass, router]);
  const { start, setUp, busy, asksBack, live } = useStart({ apiBaseUrl, offered, openWork, onAnswer: (answer) => add(entryOf(answer)) });

  /** An answer of the chat's own, with what it offers to set up next as buttons: the whole talk goes there. */
  function entryOf(answer: StartAnswer): NewEntry {
    if (answer.kind === "private") {
      const { title, lines } = privateAnswerOnStart(answer.topic);
      return { role: "assistant", title, testId: "fea-start-private", body: <>{lines.map((line) => <p key={line}>{line}</p>)}</> };
    }
    const offer = (kind: FeaKindId, text: string, label = `Set up a ${feaKind(kind).title.toLowerCase()}`) => (
      <button type="button" key={kind} data-testid="fea-start-offer" data-target={kind} onClick={() => setUp(kind, text, true)}><Plus size={14} aria-hidden="true" /> {label}</button>
    );
    const { said } = answer;
    if (said === "no service") {
      return { role: "assistant", title: "Answers are not available on this page", testId: "fea-start-answer",
        body: <><p>Questions are answered by the analysis service, which this page cannot reach. You can still set up a model.</p><div className="chat-chips">{offer("coupon", feaKind("coupon").title)}</div></> };
    }
    if ("failed" in said) return { role: "assistant", title: "The question could not be answered", testId: "fea-start-answer", body: <p className="chat-problem">{said.failed}</p> };
    const { target, page } = offersOf(said, answer.asked, answer.named);
    return { role: "assistant", testId: "fea-start-answer", body: <TheoryAnswer answer={said.answer} chips={target || page ? (
      <div className="chat-chips">
        {target === "coupon" || target === "wing" ? offer(target, TARGET_TITLES[target]) : target === "laminate" || target === "cad"
          ? <button type="button" data-testid="fea-start-offer" data-target={target} onClick={() => goTo(target, {}, (href) => openWork(href, true))}>Open {TARGET_TITLES[target]}</button> : null}
        {page ? offer(page, offerCarries(feaKind(page).title, answer.asked), `Open ${feaKind(page).title}`) : null}
      </div>
    ) : null} /> };
  }

  // the card that waits is the talk's last entry while it waits
  const waits = live !== null;
  useEffect(() => {
    setEntries((list) => {
      const shown = list.some((e) => e.role === "live");
      return waits === shown ? list : waits ? [...list, { id: nextId.current++, role: "live" }] : list.filter((e) => e.role !== "live");
    });
  }, [waits]);

  function send(value = said) {
    const text = typedMessage(value);
    if (!text || busy) return;
    setSaid("");
    // the card that waited has been answered: it stays in the talk in the words it had
    setEntries((list) => [...list.flatMap((e): Entry[] => {
      if (e.role !== "live") return [e];
      const shown = thread.current?.querySelector(`[data-entry="${e.id}"]`);
      return shown ? [{ id: nextId.current++, role: "kept", kept: { id: makeId(), page: "chat", at: new Date().toISOString(), role: "assistant", said: saidIn(shown) } }] : [];
    }), { id: nextId.current++, role: "user", text }]);
    void start(text);
  }

  /** A section opened as itself, from its button: a project of its own, as the chat stays where it is. */
  function openSection(section: WorkspaceId) {
    if (section === "cad") { goTo("cad", {}, router.push); return; } // a part starts from a template, on a blank project FEA then analyses (ADR-0149)
    const project = section === "fea" ? newFeaProject() : newLaminateProject(), store = browserStorage();
    writeProjects(opening(readProjects(store), project), store);
    router.push(workspace(section).href);
  }

  const begun = entries.length > 0;
  useEffect(() => { thread.current?.scrollTo({ top: thread.current.scrollHeight, behavior: "smooth" }); }, [entries, busy]);
  const name = entries.find((e) => e.role === "user" || (e.role === "kept" && e.kept.role === "user"));
  const title = !name ? "New conversation" : name.role === "user" ? name.text : name.role === "kept" ? name.kept.said.map((b) => ("text" in b ? b.text : "")).join(" ") : "";

  return (
    <div className="cv-shell" data-view="chat" data-begun={begun} data-side={side ? "open" : "closed"}>
      <ChatTop title={title} side={side} onSide={setSide}
        views={<ViewSwitch view="chat" chat={() => undefined} cad={() => openSection("cad")} fea={() => openSection("fea")} />} />
      <Earlier apiBaseUrl={apiBaseUrl} current={id} />
      <section className="wk-chat cv-chat" aria-label="Conversation" data-testid="workspace-start">
        <div className="wk-thread" ref={(el) => { thread.current = el; }} aria-live="polite" aria-relevant="additions">
          <div className="wk-col" ref={talk} data-testid="workspace-talk">
            {begun ? null : (
              <div className="wk-hello">
                <h1>What do you want to work on?</h1>
                <p>Ask a question, state a problem, or attach a part.</p>
                {notice ? <p className="conv-notice" role="status" data-testid="conversation-notice">{notice}</p> : null}
              </div>
            )}
            {entries.map((e) => e.role === "kept" ? <KeptEntryView key={e.id} kept={e.kept} /> : e.role === "user" ? <div className="chat-user" key={e.id} data-entry={e.id}>{e.text}</div> : (
              <div className="chat-assistant" key={e.id} data-entry={e.id} data-testid={e.role === "assistant" ? e.testId : undefined}>
                {e.role === "live" ? <div className="wk-live">{live}</div> : <div>{e.title ? <h4>{e.title}</h4> : null}{e.body}</div>}
              </div>
            ))}
            {busy ? <p className="chat-typing" role="status" data-testid="workspace-drafting">{busy}</p> : null}
          </div>
        </div>
        <form className="wk-ask-box" onSubmit={(e) => { e.preventDefault(); send(); }}>
          {/* any part of the engineer's own, as a STEP file: read into its walls and solved on the part's page (ADR-0172) */}
          <Link href={PART_HREF} className="wk-icon" data-testid="workspace-part" title={PART_ENTRY}><Paperclip size={17} aria-hidden="true" /><span className="sr-only">{PART_ENTRY}</span></Link>
          <textarea ref={askBox} aria-label="What do you want to work on?" rows={1} maxLength={MAX_MESSAGE} value={said} placeholder={asksBack ? "Your answer" : begun ? "Ask, or state a problem" : "e.g. “a 300 mm coupon of IM7/8552 [0/90]2s, pull it 1 mm”"}
            onChange={(e) => setSaid(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
          <button className="send-button" type="submit" disabled={!said.trim() || !!busy} aria-label="Start"><ArrowUp size={18} /></button>
        </form>
        {begun ? null : (
          <div className="wk-tries" data-testid="workspace-tries">
            {TRIES.map(({ say, where, icon: Icon }) => (
              <button type="button" key={say} disabled={!!busy} onClick={() => send(say)}><span>{say}</span><small><Icon size={15} aria-hidden="true" /> {where}</small></button>
            ))}
            {/* the sections, each a project of its own (ADR-0227) */}
            <nav className="wk-sections" aria-label="Open a section" data-testid="workspace-tiles">
              <span>Or open a section</span>
              {WORKSPACES.map((w) => (
                <button type="button" key={w.id} data-workspace={w.id} data-planned={w.planned ? "true" : undefined} title={w.detail} onClick={() => openSection(w.id)}>{w.title}</button>
              ))}
            </nav>
          </div>
        )}
      </section>
    </div>
  );
}
