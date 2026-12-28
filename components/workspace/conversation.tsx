"use client";

import { createContext, Fragment, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type Dispatch, type ReactNode, type SetStateAction } from "react";
import { MessagesSquare } from "lucide-react";
import {
  bringLegacy, ConversationKeeper, copies, dropCopy, goOn, handTalk, keepEarly, lastOf, openConversation, openTalk, saidIn, sendLeftovers, setLast, StoreError, takeTalk,
  type Block, type ConversationCopy, type ConversationKind, type ConversationListed, type KeptEntry, type KeptState, type Where,
} from "@/lib/conversation";
import { handoffWaits } from "@/lib/handoff";
import { makeId } from "@/lib/project-store";
import { conversationStore } from "@/lib/studio-api";
import { conversationGone } from "@/lib/work-kept";
import { browserStorage, tabStorage } from "@/components/studio/project-context";

/** The open page, as the server tells it from another window's: one name while the page lives, whichever workspace page it shows. */
export const WRITER = makeId();

export type ConversationValue = {
  /** The conversation the page is on, once it has been looked for: its values, null in a new one. */
  opened: { id: string; values: unknown } | null;
  kept: KeptState;
  /** Something to say of how it was opened or kept, or null. */
  notice: string | null;
  /** The joint or the patch as it now stands; the same one again keeps nothing. */
  keepValues(values: unknown, title: string): void;
  keepTalk(entries: KeptEntry[]): void;
  /** The talk as last kept: what a chat that was folded away opens with again. */
  talk(): KeptEntry[];
  /** Called before the page is left or another conversation opened, for what is kept only after a pause. */
  beforeLeaving(keep: () => void): () => void;
  /** This person's conversations of this kind, the last changed first; null while they are read. */
  list: Pick<ConversationListed, "id" | "name" | "updated_at">[] | null;
  readList(): void;
  /** Another conversation in place of this one, or (null) a new one. */
  open(id: string | null): Promise<void>;
  /** Deletes one for good; false when it could not be. */
  remove(id: string): Promise<boolean>;
  /** The open conversation's id once it holds something. */
  id: string | null;
  /** The address of another page on this same conversation. */
  href(path: string): string;
  /** The opening chat's: a message of it opens some work on the page at `to`, whose conversation goes on with what was said before that
   * message, which that page shows itself, or with all of it. This conversation is then that one. */
  pass(to: string, all?: boolean): void;
};

export const ConversationContext = createContext<ConversationValue | null>(null);
/** What a chat needs to keep its talk, whether of a conversation with its own values or of a project. */
type Talk = Pick<ConversationValue, "keepTalk" | "talk" | "beforeLeaving"> & {
  opened: { id: string } | null;
  /** Takes what is said before the talk has been read, where the page may be used by then. */
  keepEarly?(entries: KeptEntry[]): void;
};
const TalkContext = createContext<Talk | null>(null);

/** What the address says for a conversation that holds nothing yet, so the page does not go back to the last one. */
const A_NEW_ONE = "new";
/** The conversation's id in the address, so a reload, another tab and a link open the same one. */
function nameInAddress(id: string | null): void {
  const url = new URL(window.location.href);
  if (url.searchParams.get("c") === id) return;
  if (id) url.searchParams.set("c", id); else url.searchParams.delete("c");
  window.history.replaceState(window.history.state, "", url);
}

/** Keeps the page's conversation (ADR-0235): what is said on it and, for a joint or a patch, its values, under the signed-in person's
 * account with a copy in this browser. The page inside is given what was kept and starts again when another conversation is opened, so
 * nothing of one ever reaches another. `legacy` reads the one joint or patch this browser held before there were conversations; `begins` says that something else
 * waiting for the page (a first draft) is the start of a new one. */
export function ConversationProvider({ apiBaseUrl, kind, legacy, begins, children }: {
  apiBaseUrl: string; kind: ConversationKind; legacy: () => { values: unknown; name: string } | null; begins?: () => boolean; children: ReactNode;
}) {
  const at = useMemo<Where>(() => ({ store: conversationStore(apiBaseUrl), storage: browserStorage(), writer: WRITER, makeId }), [apiBaseUrl]);
  const keeper = useRef<ConversationKeeper | null>(null);
  const leaving = useRef(new Set<() => void>());
  const [page, setPage] = useState<{ turn: number; opened: ConversationValue["opened"] }>({ turn: 0, opened: null });
  const [kept, setKept] = useState<KeptState>("new");
  const [notice, setNotice] = useState<string | null>(null);
  const [id, setId] = useState<string | null>(null);
  const [list, setList] = useState<ConversationValue["list"]>(null);
  const [waits, setWaits] = useState(kind !== "chat"); // a new chat is written in at once: there is nothing to look for

  const take = useCallback((copy: ConversationCopy, where: "account" | "browser" | "new", said: string | null, asked: string | null, again: boolean) => {
    const next = new ConversationKeeper(copy, at, where, (state, now) => {
      setKept(state);
      if (state !== "new") { setId(now.id); nameInAddress(now.id); }
    });
    keeper.current = next;
    if (where !== "new") setLast(at.storage, copy.kind, copy.id);
    nameInAddress(where !== "new" ? copy.id : asked === A_NEW_ONE ? A_NEW_ONE : null);
    setKept(next.kept);
    setId(where === "new" ? null : copy.id);
    setNotice(said);
    setPage((now) => ({ turn: again ? now.turn + 1 : now.turn, opened: { id: copy.id, values: copy.values } }));
  }, [at]);

  const leave = useCallback(() => {
    for (const keep of leaving.current) keep();
    keeper.current?.end();
    keeper.current = null;
  }, []);

  useEffect(() => { // after the first paint, so the server's page and the browser's first one agree
    let current = true;
    const address = new URL(window.location.href).searchParams.get("c");
    bringLegacy(at.storage, kind, legacy(), WRITER, makeId, new Date().toISOString());
    // a sentence brought from the start begins a conversation; one brought from another page of this joint names it in the address
    const fresh = address === A_NEW_ONE || (address === null && (kind === "chat" || handoffWaits(tabStorage()) || !!begins?.()));
    setWaits(!(kind === "chat" && fresh));
    void openConversation(kind, { asked: fresh ? null : address, fresh }, at).then((opened) => {
      if (!current) return;
      const handed = takeTalk(tabStorage(), window.location.pathname); // said in the opening chat before this page was asked for
      const found = handed && fresh ? goOn(opened, handed, at) : opened;
      take(found.copy, found.where, found.notice, address, false);
      if (found.where !== "browser") void sendLeftovers(kind, found.copy.id, at);
    });
    const flush = () => { for (const keep of leaving.current) keep(); keeper.current?.flush(); };
    const hidden = () => { if (document.visibilityState === "hidden") flush(); };
    window.addEventListener("pagehide", flush);
    document.addEventListener("visibilitychange", hidden);
    return () => {
      current = false;
      window.removeEventListener("pagehide", flush);
      document.removeEventListener("visibilitychange", hidden);
      leave();
    };
  }, [at, kind, take, leave]); // eslint-disable-line react-hooks/exhaustive-deps -- `legacy` and `begins` are asked once

  const readList = useCallback(() => {
    at.store.list(kind).then(setList).catch(() => setList(copies(at.storage, kind).map((c) => ({ id: c.id, name: c.name, updated_at: c.at }))));
  }, [at, kind]);

  const open = useCallback(async (asked: string | null) => {
    leave();
    if (asked === null) setLast(at.storage, kind, null);
    const found = await openConversation(kind, { asked, fresh: asked === null }, at);
    take(found.copy, found.where, found.notice, asked ?? A_NEW_ONE, true);
  }, [at, kind, leave, take]);

  const remove = useCallback(async (gone: string) => {
    try { await at.store.remove(gone); }
    catch (error) { if (!(error instanceof StoreError) || (error.fault !== "gone" && error.fault !== "off")) return false; }
    const here = keeper.current?.copy.id === gone;
    if (here) { keeper.current?.forget(); keeper.current = null; }
    dropCopy(at.storage, gone);
    if (lastOf(at.storage, kind) === gone) setLast(at.storage, kind, null);
    setList((now) => now?.filter((c) => c.id !== gone) ?? null);
    if (here) await open(null);
    return true;
  }, [at, kind, open]);

  const pass = useCallback((to: string, all = false) => {
    for (const keep of leaving.current) keep();
    const now = keeper.current;
    if (!now) return;
    const entries = now.copy.entries, opens = all ? entries.length : entries.map((e) => e.role).lastIndexOf("user");
    const before = entries.slice(0, Math.max(opens, 0));
    const from = now.begun ? now.copy.id : null;
    handTalk(tabStorage(), { from, to, entries: before });
    now.forget();
    keeper.current = null;
    nameInAddress(null); // Back opens a new conversation, not the one that went on there
    if (!from || before.length) return; // the page it goes on in lets this one go once it has it
    dropCopy(at.storage, from);
    conversationGone(from);
    setLast(at.storage, kind, null);
    void at.store.remove(from).catch(() => undefined);
  }, [at, kind]);

  // what the page inside keeps goes to the conversation it was given, never to one opened since
  const given = page.opened?.id;
  const mine = useCallback(() => (keeper.current?.copy.id === given ? keeper.current : null), [given]);
  const keepValues = useCallback((values: unknown, title: string) => mine()?.keepValues(values, title), [mine]);
  const keepTalk = useCallback((entries: KeptEntry[]) => mine()?.keepTalk(entries), [mine]);
  const talk = useCallback(() => mine()?.copy.entries ?? [], [mine]);
  const href = useCallback((path: string) => (page.opened ? `${path}?c=${id ?? A_NEW_ONE}` : path), [page.opened, id]);
  const beforeLeaving = useCallback((keep: () => void) => { leaving.current.add(keep); return () => { leaving.current.delete(keep); }; }, []);
  const value = useMemo<ConversationValue>(() => ({
    opened: page.opened, kept, notice, list, readList, open, remove, id, href, pass, keepValues, keepTalk, talk, beforeLeaving,
  }), [page.opened, kept, notice, list, readList, open, remove, id, href, pass, keepValues, keepTalk, talk, beforeLeaving]);

  return <ConversationContext.Provider value={value}><TalkContext.Provider value={value}><Fragment key={page.turn}>
    {/* nothing is typed into the example while the conversation is looked for: it would be lost to what is found */}
    <div className="conv-page" inert={waits && !page.opened}>{children}</div>
  </Fragment></TalkContext.Provider></ConversationContext.Provider>;
}

/** The open project's keepers, by id, so that a project deleted takes its talk along. */
const keepers = new Map<string, ConversationKeeper>();
/** The project was deleted, and the server its conversation with it: nothing of the talk is kept here either. */
export function forgetTalk(id: string): void {
  keepers.get(id)?.forget();
  dropCopy(browserStorage(), id);
}

/** Keeps the talk of a project's page with the project (ADR-0235): the conversation has the project's id, so the project opened on any
 * computer opens with what was said, and the project's FEA and CAD pages share it. `id` is null while the page's work is no project yet;
 * what was said before joins the talk once it is one. The project keeps its own values. */
export function ProjectTalk({ apiBaseUrl, kind, id, children }: { apiBaseUrl: string; kind: ConversationKind; id: string | null; children: ReactNode }) {
  const at = useMemo<Where>(() => ({ store: conversationStore(apiBaseUrl), storage: browserStorage(), writer: WRITER, makeId }), [apiBaseUrl]);
  const [open, setOpen] = useState<ConversationKeeper | null>(null);
  const leaving = useRef(new Set<() => void>());

  useEffect(() => {
    if (!id) return;
    let current = true;
    let keeper: ConversationKeeper | null = null;
    void openTalk(id, kind, at).then((opened) => {
      if (!current) return;
      const handed = takeTalk(tabStorage(), window.location.pathname);
      const found = handed ? goOn(opened, handed, at) : opened;
      keeper = new ConversationKeeper(found.copy, at, found.where, () => {});
      keepers.set(id, keeper);
      setOpen(keeper);
      if (found.where !== "browser") void sendLeftovers(kind, id, at);
    });
    const flush = () => { for (const keep of leaving.current) keep(); keeper?.flush(); };
    const hidden = () => { if (document.visibilityState === "hidden") flush(); };
    window.addEventListener("pagehide", flush);
    document.addEventListener("visibilitychange", hidden);
    return () => {
      current = false;
      window.removeEventListener("pagehide", flush);
      document.removeEventListener("visibilitychange", hidden);
      keeper?.end();
      if (keeper && keepers.get(id) === keeper) keepers.delete(id);
    };
  }, [at, kind, id]);

  const mine = open && open.copy.id === id ? open : null; // never the talk of the project before this one
  const beforeLeaving = useCallback((keep: () => void) => { leaving.current.add(keep); return () => { leaving.current.delete(keep); }; }, []);
  const value = useMemo<Talk>(() => ({
    opened: mine ? { id: mine.copy.id } : null, keepTalk: (entries) => mine?.keepTalk(entries), talk: () => mine?.copy.entries ?? [], beforeLeaving,
    keepEarly: (entries) => { if (id) keepEarly(id, kind, entries, at); },
  }), [mine, beforeLeaving, id, kind, at]);
  return <TalkContext.Provider value={value}>{children}</TalkContext.Provider>;
}

/** The page's conversation where it has one of its own, null on a project's page. */
export const useOwnConversation = (): ConversationValue | null => useContext(ConversationContext);

export function useConversation(): ConversationValue {
  const found = useContext(ConversationContext);
  if (!found) throw new Error("useConversation outside a ConversationProvider");
  return found;
}

/** Where the page's work is kept, in a few words for its status line; empty while there is nothing to keep. */
export function useKeptWords(): string {
  const { kept } = useConversation();
  return kept === "account" ? "Saved to your account." : kept === "saving" ? "Saving…" : kept === "browser" ? "Kept in this browser." : kept === "new" ? "" : "Not saved.";
}

// ----------------------------------------------------------------------------------------------------------------- a page's talk

/** An entry this page cannot bring back to life, shown in the words it had: another page's, or a card of an older form. */
export type KeptWordsEntry = { id: number; role: "kept"; kept: KeptEntry };
type PageEntry = { id: number; role: string };

/** Keeps a page's chat with its conversation. What was said before is put back first: an entry of this page's through `restore`, which
 * gives the entry to go on with or null, and any other in the words it had. After that every settled change of the entries is kept, each
 * with the words it shows on the page (its element is the one marked `data-entry`) and, unless `words` says it is words alone, its own
 * data. `skip` leaves out what the page says of itself. `onRestored` gets the entries put back. */
export function useKeptTalk<E extends PageEntry>(page: string, entries: E[], setEntries: Dispatch<SetStateAction<E[]>>, how: {
  nextId: () => number;
  restore?: (state: E) => E | null;
  words?: (entry: E) => boolean;
  skip?: (entry: E) => boolean;
  onRestored?: (entries: E[]) => void;
}) {
  const found = useContext(TalkContext);
  if (!found) throw new Error("useKeptTalk outside a ConversationProvider or a ProjectTalk");
  const { opened, keepTalk, keepEarly: early, talk, beforeLeaving } = found;
  const root = useRef<HTMLDivElement>(null);
  const known = useRef(new Map<number, KeptEntry>()); // each entry as last kept, by its number on this page
  const restored = useRef<string | null>(null); // the conversation whose talk was put back
  const latest = useRef({ entries, how });
  latest.current = { entries, how };

  useEffect(() => {
    if (!opened || restored.current === opened.id) return;
    restored.current = opened.id;
    const { nextId, restore, onRestored } = latest.current.how;
    const here = new Set([...known.current.values()].map((e) => e.id)); // said on this page before the talk was read
    const back = talk().filter((kept) => !here.has(kept.id)).map((kept): E => {
      const id = nextId();
      known.current.set(id, kept);
      let entry: E | null = null;
      if (kept.page === page && kept.state && restore) {
        try { entry = restore({ ...(kept.state as E), id }); } catch { entry = null; } // a card of an older form: its words
      }
      return entry ?? ({ id, role: "kept", kept } as unknown as E);
    });
    if (back.length) setEntries((now) => [...back, ...now]);
    onRestored?.(back);
  }, [opened, talk, page, setEntries]);

  const element = useRef<HTMLDivElement | null>(null);
  const keep = useCallback(() => {
    const read = opened !== null && restored.current === opened.id;
    if (!read && !early) return;
    const { entries: now, how: { words, skip } } = latest.current;
    const said = now.filter((e) => !skip?.(e)).map((e) => {
      const before = known.current.get(e.id);
      if (e.role === "kept") return (e as unknown as KeptWordsEntry).kept;
      const shown = (root.current ?? element.current)?.querySelector(`[data-entry="${e.id}"]`);
      const said = shown ? saidIn(shown) : before?.said ?? [];
      const { id: _, ...state } = e;
      const kept: KeptEntry = { id: before?.id ?? makeId(), page, at: before?.at ?? new Date().toISOString(), role: e.role, said,
        ...(words?.(e) ? {} : { state }) };
      known.current.set(e.id, kept);
      return kept;
    });
    if (read) keepTalk(said); else early?.(said);
  }, [opened, keepTalk, early, page]);

  useEffect(() => {
    const timer = window.setTimeout(keep, 300);
    return () => window.clearTimeout(timer);
  }, [entries, keep]);
  useLayoutEffect(() => { // the page goes: its words are read before they do
    element.current = root.current ?? element.current;
  });
  useLayoutEffect(() => {
    const off = beforeLeaving(keep);
    return () => { keep(); off(); };
  }, [beforeLeaving, keep]);

  return root;
}

/** An entry this page shows in the words it had. */
/** `note`: what the page says of it now, over the words it had. */
export function KeptEntryView({ kept, note = null }: { kept: KeptEntry; note?: string | null }) {
  if (kept.role === "user") return <div className="chat-user" data-testid="chat-kept">{kept.said.map((b) => (b.kind === "row" ? b.cells.join(" ") : b.text)).join("\n")}</div>;
  return (
    <div className="chat-assistant" data-testid="chat-kept">
      <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
      <div>
        {note && !kept.said.some((b) => b.kind !== "row" && b.text === note) ? <p className="chat-note" data-testid="chat-kept-note">{note}</p> : null}
        <KeptWords said={kept.said} />
      </div>
    </div>
  );
}

function KeptWords({ said }: { said: Block[] }) {
  const parts: ReactNode[] = [];
  for (let n = 0; n < said.length; n += 1) {
    const block = said[n];
    if (block.kind === "heading") parts.push(<h4 key={n}>{block.text}</h4>);
    else if (block.kind === "text") parts.push(<p key={n}>{block.text}</p>);
    else {
      const run = [block];
      while (n + 1 < said.length && said[n + 1].kind === block.kind) { n += 1; run.push(said[n] as typeof block); }
      if (block.kind === "item") parts.push(<ul className="chat-lines" key={n}>{run.map((b, i) => <li key={i}>{b.kind === "item" ? b.text : null}</li>)}</ul>);
      else parts.push(
        <div className="chat-kept-table" key={n}><table><tbody>{run.map((b, i) => <tr key={i}>{b.kind === "row" ? b.cells.map((c, j) => <td key={j}>{c}</td>) : null}</tr>)}</tbody></table></div>,
      );
    }
  }
  return <>{parts}</>;
}
