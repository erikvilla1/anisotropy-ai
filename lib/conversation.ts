/**
 * A workspace conversation (ADR-0235): what was said on a page and, for a joint or a patch, the values it is about. The server keeps it
 * under its owner; this browser keeps a copy, so a change survives a page closed before it was sent, an outage, and a server that keeps
 * no records. Nothing here computes a value or reads a message. Pure but for the storage and the store it is handed, so
 * `tests/conversation.test.ts` holds it.
 */

import { conversationGone, workKept } from "./work-kept";

export type ConversationKind = "chat" | "joint" | "repair" | "bolted" | "scarf" | "fea" | "laminate" | "wing" | "model";

/** What an entry showed, as plain blocks: any page can show any entry's words, whatever drew them. */
export type Block = { kind: "heading" | "text" | "item"; text: string } | { kind: "row"; cells: string[] };

/** One thing said. `state` is the page's own entry where that page can bring the card back; `page` says which page that is. */
export type KeptEntry = { id: string; page: string; at: string; role: string; said: Block[]; state?: unknown };

/** A conversation as this browser holds it. `revision` is the server's last one read or saved, null for one the server never had;
 * `unsent`, that something changed since; `writer`, the open page that changed it last. */
export type ConversationCopy = {
  id: string; kind: ConversationKind; name: string; values: unknown; entries: KeptEntry[];
  revision: number | null; writer: string; unsent: boolean; at: string;
};
export type ConversationListed = { id: string; kind: ConversationKind; name: string; revision: number; created_at: string; updated_at: string };
export type ConversationRead = ConversationListed & { writer: string; content: { entries: KeptEntry[]; values?: unknown } };

/** Why a call to the store came to nothing: `gone`, no such conversation of this person's; `moved`, another open page saved it since;
 * `off`, the server keeps no conversations; `refused`, it will not take this one; `down`, it did not answer. */
export type StoreFault = "gone" | "moved" | "off" | "refused" | "down";
export class StoreError extends Error {
  constructor(public fault: StoreFault) { super(fault); }
}

/** The server's conversations, as `components/workspace/conversation.tsx` calls them. Each call that fails throws a `StoreError`. */
export type ConversationStore = {
  /** The person's own, the last changed first; of every kind when none is named. */
  list(kind?: ConversationKind): Promise<ConversationListed[]>;
  get(id: string): Promise<ConversationRead>;
  put(copy: ConversationCopy, leaving: boolean): Promise<ConversationListed>;
  remove(id: string): Promise<void>;
};

export type StorageLike = Pick<Storage, "getItem" | "setItem" | "removeItem" | "key" | "length">;

const COPY = "anisotropy.conversation.v1.";
const INDEX = "anisotropy.conversations.v1";
/** Copies of sent conversations this browser holds at most; those not sent yet are never let go. */
export const COPIES_KEPT = 12;
/** The bytes a conversation is brought under before it is kept: below the server's 2 MB, and most browsers hold 5 MB in all. */
export const TALK_LIMIT = 1_500_000;
export const ENTRIES_LIMIT = 2_000;
export const NAME_LIMIT = 200;

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);

// ------------------------------------------------------------------------------------------------------ the copies in this browser

export function readCopy(storage: StorageLike | null, id: string): ConversationCopy | null {
  try {
    const value: unknown = JSON.parse(storage?.getItem(COPY + id) ?? "null");
    if (!isObject(value) || value.id !== id || typeof value.kind !== "string" || !Array.isArray(value.entries)) return null;
    return { id, kind: value.kind as ConversationKind, name: typeof value.name === "string" ? value.name : "", values: value.values ?? null,
      entries: readEntries(value.entries), revision: typeof value.revision === "number" ? value.revision : null,
      writer: typeof value.writer === "string" ? value.writer : "", unsent: value.unsent === true, at: typeof value.at === "string" ? value.at : "" };
  } catch { return null; }
}

/** The entries of a conversation that have an entry's shape. */
export function readEntries(value: unknown): KeptEntry[] {
  if (!Array.isArray(value)) return [];
  return value.filter((e): e is KeptEntry => isObject(e) && typeof e.id === "string" && typeof e.page === "string" && typeof e.role === "string"
    && Array.isArray(e.said));
}

/** The copies this browser holds, the last changed first. */
export function copies(storage: StorageLike | null, kind?: ConversationKind): ConversationCopy[] {
  const found: ConversationCopy[] = [];
  try {
    for (let n = 0; storage && n < storage.length; n += 1) {
      const key = storage.key(n);
      const copy = key?.startsWith(COPY) ? readCopy(storage, key.slice(COPY.length)) : null;
      if (copy && (!kind || copy.kind === kind)) found.push(copy);
    }
  } catch { /* storage blocked: none */ }
  return found.sort((a, b) => b.at.localeCompare(a.at));
}

export function dropCopy(storage: StorageLike | null, id: string): void {
  try { storage?.removeItem(COPY + id); } catch { /* storage blocked: nothing was kept */ }
}

/** Keeps a copy, letting go of the oldest sent ones past `COPIES_KEPT` or while the browser has no room. False where it could not. */
export function writeCopy(storage: StorageLike | null, copy: ConversationCopy): boolean {
  if (!storage) return false;
  const spare = copies(storage).filter((c) => c.id !== copy.id && !c.unsent && c.revision !== null);
  while (spare.length >= COPIES_KEPT) dropCopy(storage, spare.pop()!.id);
  for (;;) {
    try { storage.setItem(COPY + copy.id, JSON.stringify(copy)); workKept(); return true; }
    catch {
      const oldest = spare.pop();
      if (!oldest) return false;
      dropCopy(storage, oldest.id);
    }
  }
}

/** The conversation of each kind this browser had open last, and the kinds whose one joint or patch, kept here before there were
 * conversations, has been made the first of them. */
type Index = { last: Partial<Record<ConversationKind, string>>; brought: ConversationKind[] };
function readIndex(storage: StorageLike | null): Index {
  try {
    const value: unknown = JSON.parse(storage?.getItem(INDEX) ?? "null");
    if (isObject(value)) return { last: isObject(value.last) ? value.last as Index["last"] : {}, brought: Array.isArray(value.brought) ? value.brought : [] };
  } catch { /* storage blocked or holding something else */ }
  return { last: {}, brought: [] };
}
function writeIndex(storage: StorageLike | null, index: Index): void {
  try { storage?.setItem(INDEX, JSON.stringify(index)); } catch { /* the page then opens on the newest one the server has */ }
}
export function lastOf(storage: StorageLike | null, kind: ConversationKind): string | null {
  const id = readIndex(storage).last[kind];
  return typeof id === "string" ? id : null;
}
export function setLast(storage: StorageLike | null, kind: ConversationKind, id: string | null): void {
  const index = readIndex(storage);
  if (id) index.last[kind] = id; else delete index.last[kind];
  writeIndex(storage, index);
}

/** A new conversation, not kept anywhere until something is said or changed in it. */
export function newCopy(kind: ConversationKind, writer: string, makeId: () => string): ConversationCopy {
  return { id: makeId(), kind, name: "", values: null, entries: [], revision: null, writer, unsent: false, at: "" };
}

/** A conversation begun with its values from another page (a part's repair opened on the repair page): kept in this browser as the last of
 * its kind, so the page that opens next opens on it. Null where the browser keeps nothing. */
export function beginWith(storage: StorageLike | null, kind: ConversationKind, values: unknown, name: string, writer: string, makeId: () => string,
  now: string): string | null {
  const copy = { ...newCopy(kind, writer, makeId), name: name.slice(0, NAME_LIMIT), values, unsent: true, at: now };
  if (!writeCopy(storage, copy)) return null;
  setLast(storage, kind, copy.id);
  return copy.id;
}

/** The one joint or patch this browser held before there were conversations, made a conversation of its own, once. */
export function bringLegacy(storage: StorageLike | null, kind: ConversationKind, legacy: { values: unknown; name: string } | null, writer: string,
  makeId: () => string, now: string): void {
  const index = readIndex(storage);
  if (!storage || index.brought.includes(kind)) return;
  if (legacy) {
    const copy = { ...newCopy(kind, writer, makeId), name: legacy.name.slice(0, NAME_LIMIT), values: legacy.values, unsent: true, at: now };
    if (!writeCopy(storage, copy)) return; // no room: tried again when the page next opens
    index.last[kind] ??= copy.id;
  }
  index.brought.push(kind);
  writeIndex(storage, index);
}

// --------------------------------------------------------------------------------------------------------- which one a page opens on

export type Opened = {
  copy: ConversationCopy;
  /** where it is kept: `account` on the server, `browser` here alone, `new` nowhere yet */
  where: "account" | "browser" | "new";
  /** something to say of how it was opened, or null */
  notice: string | null;
};
export const NOT_YOURS = "That conversation was not found: it was deleted, or it is not one of yours. This is a new one.";
export const NOT_NOW = "That conversation could not be opened right now. Reload the page to try again. This is a new one.";
export const SET_ASIDE = "This conversation was changed in another window. What this browser had and the server did not is kept as a conversation of its own.";

const fromServer = (read: ConversationRead): ConversationCopy => ({ id: read.id, kind: read.kind, name: read.name, values: read.content.values ?? null,
  entries: readEntries(read.content.entries), revision: read.revision, writer: read.writer, unsent: false, at: read.updated_at });

/** A project keeps its own values, so its conversation is the talk alone. */
const talkAlone = (kind: ConversationKind): boolean => kind !== "joint" && kind !== "repair" && kind !== "bolted" && kind !== "scarf";
/** Two copies of a talk as one: what the first has, then what only the second has, each entry as the second last kept it. */
export function joined(theirs: readonly KeptEntry[], mine: readonly KeptEntry[]): KeptEntry[] {
  const held = new Map(mine.map((e) => [e.id, e]));
  const first = theirs.map((e) => held.get(e.id) ?? e), known = new Set(theirs.map((e) => e.id));
  return [...first, ...mine.filter((e) => !known.has(e.id))];
}

/** The conversation of an id: the server's, unless this browser holds changes made on it that were never sent. `gone` when there is none of
 * this person's, `down` when nobody could say; a copy the server no longer gives is never shown, since another person may be signed in here now. */
async function load(id: string, kind: ConversationKind, at: Where): Promise<Opened | "gone" | "down"> {
  const local = readCopy(at.storage, id);
  const held = local && local.kind === kind ? local : null;
  let read: ConversationRead;
  try {
    read = await at.store.get(id);
  } catch (error) {
    const fault = error instanceof StoreError ? error.fault : "down";
    if (fault === "gone" && held && held.revision !== null) { if (!held.unsent) dropCopy(at.storage, id); return "gone"; }
    return held ? { copy: held, where: "browser", notice: null } : fault === "gone" ? "gone" : "down";
  }
  if (read.kind !== kind) return "gone";
  if (held?.unsent && (held.revision === read.revision || held.writer === read.writer)) {
    return { copy: { ...held, revision: read.revision }, where: "account", notice: null };
  }
  if (held?.unsent && talkAlone(kind)) { // no values to stand against each other: what was said in both is kept
    return { copy: { ...fromServer(read), entries: joined(readEntries(read.content.entries), held.entries), unsent: true }, where: "account", notice: null };
  }
  let notice: string | null = null;
  if (held?.unsent) { // changed here and elsewhere: neither is lost, and which stands is the engineer's to say
    writeCopy(at.storage, { ...held, id: at.makeId(), revision: null, name: `${held.name || "Untitled"} (this browser's)`.slice(0, NAME_LIMIT) });
    notice = SET_ASIDE;
  }
  const copy = fromServer(read);
  writeCopy(at.storage, copy);
  return { copy, where: "account", notice };
}

export type Where = { store: ConversationStore; storage: StorageLike | null; writer: string; makeId: () => string };

/** The conversation a page opens on: the one its address names; a new one for a sentence brought from the start; else the last one open
 * in this browser, else the newest this person has, else a new one. */
export async function openConversation(kind: ConversationKind, how: { asked: string | null; fresh: boolean }, at: Where): Promise<Opened> {
  const fresh = (notice: string | null = null): Opened => ({ copy: newCopy(kind, at.writer, at.makeId), where: "new", notice });
  if (how.asked) {
    const found = await load(how.asked, kind, at);
    return found === "gone" ? fresh(NOT_YOURS) : found === "down" ? fresh(NOT_NOW) : found;
  }
  if (how.fresh) return fresh();
  const last = lastOf(at.storage, kind);
  const found = last ? await load(last, kind, at) : "gone";
  if (typeof found !== "string") return found;
  try {
    const newest = (await at.store.list(kind))[0];
    const read = newest ? await load(newest.id, kind, at) : "gone";
    return typeof read === "string" ? fresh() : read;
  } catch { // no server to ask: the newest this browser has
    const local = copies(at.storage, kind)[0];
    return local ? { copy: local, where: "browser", notice: null } : fresh();
  }
}

/** The conversation about a project, which has the project's id: what is kept of it, or an empty one. */
export async function openTalk(id: string, kind: ConversationKind, at: Where): Promise<Opened> {
  const found = await load(id, kind, at);
  return typeof found === "string" ? { copy: newCopy(kind, at.writer, () => id), where: "new", notice: null } : found;
}

/** What is said of a project before its conversation has been read, kept in this browser so that a page left meanwhile loses nothing. */
export function keepEarly(id: string, kind: ConversationKind, entries: KeptEntry[], at: Where): void {
  if (!entries.some((e) => e.role === "user")) return;
  const held = readCopy(at.storage, id) ?? newCopy(kind, at.writer, () => id);
  writeCopy(at.storage, { ...held, entries: joined(held.entries, entries), name: held.name || firstWords(entries), writer: at.writer, unsent: true, at: new Date().toISOString() });
}

// ------------------------------------------------------------------------------------------- a talk that goes on on another page

/** What was said in the opening chat before a message of it opened some work: left in this tab for the work's page, which goes on with it.
 * `from` is the opening conversation it was kept as, `to` the address of the page it is for. */
export type Handed = { from: string | null; to: string; entries: KeptEntry[] };
const HANDED = "anisotropy-talk-handed";
type TabLike = Pick<Storage, "getItem" | "setItem" | "removeItem">;

export function handTalk(tab: TabLike | null, handed: Handed): void {
  try { if (handed.entries.length) tab?.setItem(HANDED, JSON.stringify(handed)); else tab?.removeItem(HANDED); }
  catch { /* the talk stays the opening conversation it was */ }
}

/** The talk left for the page at `here`, once. One left for another page is let go: it is still the conversation it was. */
export function takeTalk(tab: TabLike | null, here: string): Handed | null {
  try {
    const value: unknown = JSON.parse(tab?.getItem(HANDED) ?? "null");
    tab?.removeItem(HANDED);
    const path = (p: string) => p.replace(/[?#].*$/, "").replace(/\/+$/, "");
    if (!isObject(value) || typeof value.to !== "string" || path(value.to) !== path(here)) return null;
    const entries = readEntries(value.entries);
    return entries.length ? { from: typeof value.from === "string" ? value.from : null, to: value.to, entries } : null;
  } catch { return null; }
}

/** The conversation of the work, with what was said in the opening chat before it. The opening conversation is then this one and is no
 * longer kept as its own; where this browser has no room for the longer talk, both stay as they were. */
export function goOn(found: Opened, handed: Handed, at: Where): Opened {
  const entries = [...joined(found.copy.entries, handed.entries)].sort((a, b) => (a.at ?? "").localeCompare(b.at ?? ""));
  const copy: ConversationCopy = { ...found.copy, entries, name: found.copy.name || firstWords(entries), writer: at.writer, unsent: true, at: new Date().toISOString() };
  if (!writeCopy(at.storage, copy)) return found;
  if (handed.from) {
    dropCopy(at.storage, handed.from);
    conversationGone(handed.from);
    if (lastOf(at.storage, "chat") === handed.from) setLast(at.storage, "chat", null);
    void at.store.remove(handed.from).catch(() => undefined); // still listed then, and deleted there by hand
  }
  return { ...found, copy, where: found.where === "new" ? "browser" : found.where };
}

// ---------------------------------------------------------------------------------------------------------------- keeping it

const bytes = (value: unknown): number => new TextEncoder().encode(JSON.stringify(value)).length;

/** The conversation within what is kept: past the limit the oldest cards leave their data and keep their words, and only then does the
 * oldest of the talk go. */
export function fitted(copy: ConversationCopy, limit = TALK_LIMIT): ConversationCopy {
  const entries = copy.entries.slice(-ENTRIES_LIMIT);
  let over = bytes({ entries, values: copy.values }) - limit;
  for (let n = 0; over > 0 && n < entries.length; n += 1) {
    if (entries[n].state === undefined) continue;
    const { state, ...words } = entries[n];
    entries[n] = words;
    over -= bytes(state);
  }
  while (over > 0 && entries.length) over -= bytes(entries.shift());
  return { ...copy, entries };
}

/** A conversation's name where the joint or the patch has none: the first thing the engineer said, in short. */
export function firstWords(entries: readonly KeptEntry[]): string {
  const first = entries.find((e) => e.role === "user")?.said[0];
  const words = first && first.kind !== "row" ? first.text.replace(/\s+/g, " ").trim() : "";
  return words.length <= 60 ? words : `${words.slice(0, 60).replace(/\s+\S*$/, "")}…`;
}

/** Where the conversation stands: `new`, nothing to keep yet; `saving`; `account`, the server has it as it is; `browser`, this browser
 * alone has it; `elsewhere`, another open page changed it and this one keeps nothing more; `nowhere`, neither would take it. */
export type KeptState = "new" | "saving" | "account" | "browser" | "elsewhere" | "nowhere";

export const SAVE_MS = 1_500;
const COPY_MS = 250;
const RETRY_MS = [5_000, 15_000, 60_000];

/** Keeps one open conversation: a copy in this browser a moment after each change, and the server's after a pause in the changes, one
 * save at a time. */
export class ConversationKeeper {
  private state: KeptState;
  private changes = 0; // counts them, so a save knows whether it sent the last one
  private title = "";
  private copyTimer: ReturnType<typeof setTimeout> | null = null;
  private sendTimer: ReturnType<typeof setTimeout> | null = null;
  private sending = false;
  private failures = 0;
  private ended = false;
  private others: KeptEntry[] = []; // said in another window since this page opened, which this page does not show

  constructor(public copy: ConversationCopy, private at: Where, where: Opened["where"], private onState: (state: KeptState, copy: ConversationCopy) => void) {
    this.state = where;
    if (copy.unsent) this.sendSoon(0);
  }

  get kept(): KeptState { return this.state; }
  /** Something was said or changed in it, here or before. */
  get begun(): boolean { return this.copy.unsent || this.copy.revision !== null; }

  /** The joint or the patch as it now stands, under its own name. */
  keepValues(values: unknown, title: string): void {
    this.title = title.trim();
    if (JSON.stringify(values) === JSON.stringify(this.copy.values)) return;
    this.change({ values });
  }

  /** The talk as it now stands. What a page says unasked begins no conversation. */
  keepTalk(shown: KeptEntry[]): void {
    const entries = this.others.length ? joined(this.others, shown) : shown;
    if (!this.begun && !entries.some((e) => e.role === "user" || e.role === "plan" || e.role === "request")) return;
    if (JSON.stringify(entries) === JSON.stringify(this.copy.entries)) return;
    this.change({ entries });
  }

  private change(part: Partial<Pick<ConversationCopy, "values" | "entries">>): void {
    if (this.ended || this.state === "elsewhere") return;
    const next = { ...this.copy, ...part };
    this.copy = { ...next, name: (this.title || firstWords(next.entries) || next.name).slice(0, NAME_LIMIT), writer: this.at.writer, unsent: true,
      at: new Date().toISOString() };
    this.changes += 1;
    this.failures = 0;
    this.say("saving");
    this.copyTimer ??= setTimeout(() => this.writeLocal(), COPY_MS);
    this.sendSoon(SAVE_MS);
  }

  private say(state: KeptState): void {
    this.state = state;
    if (!this.ended) this.onState(state, this.copy);
  }

  private writeLocal(): boolean {
    if (this.copyTimer) { clearTimeout(this.copyTimer); this.copyTimer = null; }
    if (this.ended && readCopy(this.at.storage, this.copy.id)?.at !== this.copy.at) return true; // another page has it open and has gone on
    const written = writeCopy(this.at.storage, fitted(this.copy));
    if (written) setLast(this.at.storage, this.copy.kind, this.copy.id);
    return written;
  }

  private sendSoon(ms: number): void {
    if (this.sendTimer) clearTimeout(this.sendTimer);
    this.sendTimer = setTimeout(() => { this.sendTimer = null; void this.send(); }, ms);
  }

  /** What is kept so far, written now: the page is being left, or another conversation opened. */
  flush(): void {
    if (this.sendTimer) { clearTimeout(this.sendTimer); this.sendTimer = null; }
    if (!this.copy.unsent || this.state === "elsewhere") return;
    this.writeLocal();
    void this.send(true);
  }

  /** Nothing more is kept from this page. */
  end(): void {
    this.flush();
    this.ended = true;
    if (this.copyTimer) clearTimeout(this.copyTimer);
  }

  /** The conversation was deleted: what waits to be kept is dropped. */
  forget(): void {
    this.copy = { ...this.copy, unsent: false };
    this.ended = true;
    if (this.sendTimer) clearTimeout(this.sendTimer);
    if (this.copyTimer) clearTimeout(this.copyTimer);
  }

  private async send(leaving = false): Promise<void> {
    if (!this.copy.unsent || this.state === "elsewhere") return;
    if (this.sending) { if (!leaving) this.sendSoon(SAVE_MS); return; }
    this.sending = true;
    const sent = this.changes;
    try {
      const saved = await this.at.store.put(fitted(this.copy), leaving);
      this.failures = 0;
      this.copy = { ...this.copy, revision: saved.revision, unsent: this.changes !== sent };
      this.writeLocal();
      if (this.copy.unsent) { if (!this.sendTimer) this.sendSoon(SAVE_MS); } else this.say("account");
    } catch (error) {
      const fault = error instanceof StoreError ? error.fault : "down";
      const here = this.writeLocal();
      if (fault === "moved" && talkAlone(this.copy.kind)) { await this.join(); return; }
      if (fault === "moved") { this.say("elsewhere"); return; }
      this.say(here ? "browser" : "nowhere");
      if (fault === "down" && !this.ended) { this.sendSoon(RETRY_MS[Math.min(this.failures, RETRY_MS.length - 1)]); this.failures += 1; }
    } finally {
      this.sending = false;
    }
  }

  /** Another window said something in this project's talk since: both are kept, and saved again as one. */
  private async join(): Promise<void> {
    try {
      const read = await this.at.store.get(this.copy.id);
      const mine = new Set(this.copy.entries.map((e) => e.id));
      const theirs = readEntries(read.content.entries);
      this.others = theirs.filter((e) => !mine.has(e.id));
      this.copy = { ...this.copy, entries: joined(theirs, this.copy.entries), revision: read.revision };
      if (!this.ended) this.sendSoon(SAVE_MS);
    } catch { /* it is joined when the project is next opened */ }
    this.say(this.writeLocal() ? "browser" : "nowhere");
  }
}

/** The other conversations of a kind this browser changed and never sent, sent now: the first joint kept here, an outage's leftovers. */
export async function sendLeftovers(kind: ConversationKind, open: string, at: Where): Promise<void> {
  for (const copy of copies(at.storage, kind).filter((c) => c.unsent && c.id !== open)) {
    try {
      const saved = await at.store.put(copy, false);
      const now = readCopy(at.storage, copy.id);
      if (now && now.at === copy.at) writeCopy(at.storage, { ...now, revision: saved.revision, unsent: false });
    } catch (error) {
      if (error instanceof StoreError && (error.fault === "off" || error.fault === "down")) return;
    }
  }
}

// ----------------------------------------------------------------------------------------------------------- an entry's words

/** The part of an element this reads, so a test can hand it one of its own. */
const INLINE = new Set(["A", "ABBR", "B", "CODE", "EM", "I", "KBD", "MARK", "SMALL", "STRONG", "SUB", "SUP"]);
const HEADINGS = new Set(["H1", "H2", "H3", "H4", "H5", "H6"]);
const LINES = new Set(["P", "DT", "DD", "FIGCAPTION", "SUMMARY", "PRE", "BLOCKQUOTE", "CAPTION"]);
const SILENT = new Set(["BUTTON", "INPUT", "SELECT", "TEXTAREA", "SVG", "CANVAS", "SCRIPT", "STYLE", "TEMPLATE", "VIDEO", "AUDIO", "IMG"]);

const silent = (el: Element): boolean => SILENT.has(el.tagName.toUpperCase()) || el.getAttribute("aria-hidden") === "true" || el.classList.contains("sr-only")
  || el.classList.contains("studio-button");
const tidy = (words: string): string => words.replace(/[ \t\r\n]+/g, " ").replace(/ ([.,;:!?)])/g, "$1").trim();

function textOf(node: Node): string {
  if (node.nodeType === 3) return node.textContent ?? "";
  if (node.nodeType !== 1) return "";
  const el = node as Element;
  if (el.classList.contains("katex")) return el.querySelector("annotation")?.textContent ?? "";
  if (silent(el)) return "";
  const words = [...el.childNodes].map(textOf).join("");
  // the agents named on a stage's line: "Layup, Repair: Work the part as asked"
  if (el.classList.contains("stage-agent")) return ` ${words}${el.nextElementSibling?.classList.contains("stage-agent") ? "," : ":"} `;
  return INLINE.has(el.tagName.toUpperCase()) ? words : ` ${words} `;
}

/** What an entry shows, read off the page as plain blocks: headings, lines, list items and table rows, with what is folded shut, and
 * without its buttons, boxes and drawings. */
export function saidIn(root: Element): Block[] {
  const blocks: Block[] = [];
  const say = (kind: "heading" | "text" | "item", words: string) => { const text = tidy(words); if (text) blocks.push({ kind, text }); };
  const walk = (el: Element) => {
    if (silent(el)) return;
    const tag = el.tagName.toUpperCase();
    if (HEADINGS.has(tag)) { say("heading", textOf(el)); return; }
    if (LINES.has(tag)) { say("text", textOf(el)); return; }
    if (tag === "TR") {
      const cells = [...el.children].filter((c) => !silent(c)).map((c) => tidy(textOf(c)));
      if (cells.some(Boolean)) blocks.push({ kind: "row", cells });
      return;
    }
    const item = tag === "LI" ? blocks.length : -1;
    let loose = "";
    const flush = () => { say("text", loose); loose = ""; };
    for (const child of el.childNodes) {
      if (child.nodeType === 1 && !INLINE.has((child as Element).tagName.toUpperCase()) && (child as Element).tagName.toUpperCase() !== "SPAN") { flush(); walk(child as Element); }
      else loose += textOf(child);
    }
    flush();
    // a list's item is its first line; what it holds under it (a plan, its answer) stays lines of their own
    const first = item >= 0 ? blocks[item] : undefined;
    if (first?.kind === "text") blocks[item] = { kind: "item", text: first.text };
  };
  walk(root);
  return blocks;
}
