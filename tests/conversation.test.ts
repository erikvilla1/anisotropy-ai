import assert from "node:assert/strict";
import test from "node:test";
import {
  beginWith, bringLegacy, ConversationKeeper, copies, COPIES_KEPT, firstWords, fitted, goOn, handTalk, joined, lastOf, newCopy, NOT_NOW, NOT_YOURS, openConversation, openTalk, readCopy, saidIn, SAVE_MS, sendLeftovers,
  SET_ASIDE, setLast, StoreError, takeTalk, writeCopy, type ConversationCopy, type ConversationRead, type ConversationStore, type KeptEntry, type KeptState, type StorageLike, type StoreFault, type Where,
} from "../lib/conversation";
import { askedBack, closedWhileApproved, flowBack, planWaits, requestWaits } from "../lib/kept-plans";
import type { AgentRequest } from "../lib/agent-requests";
import type { KindFlow } from "../lib/plan-kinds";

/** Conversations as the API keeps them (api/tests/test_conversations.py holds the API to the same): one person's, a save on an older
 * revision refused unless the same page made the last one. */
class Server {
  rows = new Map<string, ConversationRead>();
  fault: StoreFault | null = null;
  puts = 0;
  store: ConversationStore = {
    list: async (kind) => { this.check(); return [...this.rows.values()].filter((r) => !kind || r.kind === kind).sort((a, b) => b.updated_at.localeCompare(a.updated_at)); },
    get: async (id) => { this.check(); const row = this.rows.get(id); if (!row) throw new StoreError("gone"); return structuredClone(row); },
    put: async (copy) => {
      this.puts += 1;
      this.check();
      const row = this.rows.get(copy.id);
      if (row && row.revision !== copy.revision && row.writer !== copy.writer) throw new StoreError("moved");
      const saved = { id: copy.id, kind: copy.kind, name: copy.name, revision: (row?.revision ?? 0) + 1, writer: copy.writer, created_at: "2026-12-23T00:00:00Z",
        updated_at: `2026-12-23T00:00:${String(this.puts).padStart(2, "0")}Z`, content: structuredClone({ entries: copy.entries, values: copy.values }) };
      this.rows.set(copy.id, saved);
      return saved;
    },
    remove: async (id) => { this.check(); if (!this.rows.delete(id)) throw new StoreError("gone"); },
  };
  private check() { if (this.fault) throw new StoreError(this.fault); }
}

class Box implements StorageLike {
  map = new Map<string, string>();
  constructor(private room = Infinity) {}
  get length() { return this.map.size; }
  key(n: number) { return [...this.map.keys()][n] ?? null; }
  getItem(k: string) { return this.map.get(k) ?? null; }
  removeItem(k: string) { this.map.delete(k); }
  setItem(k: string, v: string) {
    const used = [...this.map].reduce((sum, [key, text]) => sum + (key === k ? 0 : text.length), 0);
    if (used + v.length > this.room) throw new Error("QuotaExceededError");
    this.map.set(k, v);
  }
}

let made = 0;
const where = (server: Server, storage: StorageLike | null, writer = "page"): Where => ({ store: server.store, storage, writer, makeId: () => `id-${made += 1}` });
const user = (text: string, id = "e1"): KeptEntry => ({ id, page: "joint", at: "2026-12-23T00:00:00Z", role: "user", said: [{ kind: "text", text }], state: { role: "user", text } });
const last = { asked: null, fresh: false };
const settled = () => new Promise((resolve) => setTimeout(resolve, SAVE_MS + 150));
const keeperOf = (copy: ConversationCopy, at: Where, from: "new" | "account" | "browser" = "new") => {
  const states: KeptState[] = [];
  return { keeper: new ConversationKeeper(copy, at, from, (state) => states.push(state)), states };
};

test("two joints in two conversations keep their own values after a reload and in a second browser", async () => {
  const server = new Server(), here = new Box(), there = new Box();
  const ids: string[] = [];
  for (const overlap of [40, 50]) {
    const at = where(server, here);
    const { copy } = await openConversation("joint", { asked: null, fresh: true }, at);
    const { keeper, states } = keeperOf(copy, at);
    keeper.keepValues({ joint: { overlap } }, `Lap ${overlap}`);
    keeper.keepTalk([user(`make it ${overlap} mm`)]);
    await settled();
    assert.equal(states.at(-1), "account");
    keeper.end();
    ids.push(copy.id);
  }
  const reload = await openConversation("joint", last, where(server, here, "page-2"));
  assert.deepEqual([reload.copy.id, reload.copy.values], [ids[1], { joint: { overlap: 50 } }], "the last one open");
  const first = await openConversation("joint", { asked: ids[0], fresh: false }, where(server, here, "page-2"));
  assert.deepEqual(first.copy.values, { joint: { overlap: 40 } });
  for (const [n, overlap] of [40, 50].entries()) {
    const second = await openConversation("joint", { asked: ids[n], fresh: false }, where(server, there, "other"));
    assert.deepEqual([second.copy.values, second.copy.entries[0].said, second.where], [{ joint: { overlap } }, [{ kind: "text", text: `make it ${overlap} mm` }], "account"]);
  }
  assert.equal((await openConversation("joint", last, where(server, new Box(), "third"))).copy.id, ids[1], "a browser with nothing opens the newest");
});

test("nothing is kept until something is said or changed, and what a page says unasked begins nothing", async () => {
  const server = new Server(), here = new Box(), at = where(server, here);
  const { copy, where: from } = await openConversation("joint", last, at);
  assert.equal(from, "new");
  const { keeper, states } = keeperOf(copy, at);
  keeper.keepTalk([{ ...user("hello"), role: "assistant" }]);
  keeper.flush();
  await settled();
  assert.deepEqual([server.puts, here.length, states.length], [0, 0, 0]);
  keeper.end();
});

test("changes are kept here at once when the page is left, and one whose save was never heard of is sent again, not refused", async () => {
  const server = new Server(), here = new Box(), at = where(server, here);
  const { keeper } = keeperOf(newCopy("joint", "page", at.makeId), at);
  keeper.keepValues({ n: 1 }, "");
  keeper.end(); // left before the pause
  assert.deepEqual(readCopy(here, keeper.copy.id)?.values, { n: 1 });
  // the save reached the server, its answer did not reach the page: the copy here still says it was never sent
  await new Promise((resolve) => setTimeout(resolve, 10));
  writeCopy(here, { ...readCopy(here, keeper.copy.id)!, values: { n: 2 }, revision: null, unsent: true });
  const again = await openConversation("joint", last, where(server, here, "page-2"));
  assert.deepEqual([again.copy.values, again.copy.revision, again.notice], [{ n: 2 }, 1, null]);
  const { keeper: next } = keeperOf(again.copy, where(server, here, "page-2"), "account");
  await new Promise((resolve) => setTimeout(resolve, 50));
  next.end();
  assert.deepEqual(server.rows.get(keeper.copy.id)?.content.values, { n: 2 });
});

test("an open page with an older copy keeps nothing more, and what it had is set aside as a conversation of its own when it opens again", async () => {
  const server = new Server(), here = new Box(), there = new Box();
  const a = where(server, here, "a"), b = where(server, there, "b");
  const one = keeperOf(newCopy("joint", "a", a.makeId), a);
  one.keeper.keepValues({ n: 1 }, "Lap");
  await settled();
  const id = one.keeper.copy.id;
  const two = keeperOf((await openConversation("joint", { asked: id, fresh: false }, b)).copy, b, "account");
  two.keeper.keepValues({ n: 2 }, "Lap");
  await settled();
  one.keeper.keepValues({ n: 3 }, "Lap");
  await settled();
  assert.equal(one.states.at(-1), "elsewhere");
  assert.deepEqual(server.rows.get(id)?.content.values, { n: 2 }, "the newer one stands");
  one.keeper.end();
  const again = await openConversation("joint", { asked: id, fresh: false }, where(server, here, "a2"));
  assert.deepEqual([again.copy.values, again.notice], [{ n: 2 }, SET_ASIDE]);
  const aside = copies(here).find((c) => c.id !== id)!;
  assert.deepEqual([aside.values, aside.name, aside.unsent], [{ n: 3 }, "Lap (this browser's)", true]);
  await sendLeftovers("joint", id, where(server, here, "a2"));
  assert.deepEqual(server.rows.get(aside.id)?.content.values, { n: 3 });
  two.keeper.end();
});

test("a conversation the server does not give is never shown from this browser's copy, and an outage or a server that keeps none falls back to it", async () => {
  const server = new Server(), here = new Box(), at = where(server, here);
  const { keeper } = keeperOf(newCopy("joint", "page", at.makeId), at);
  keeper.keepValues({ secret: 1 }, "Mine");
  await settled();
  keeper.end();
  const id = keeper.copy.id;
  for (const fault of ["down", "off"] as const) {
    server.fault = fault;
    const found = await openConversation("joint", last, where(server, here, "p2"));
    assert.deepEqual([found.copy.values, found.where], [{ secret: 1 }, "browser"]);
  }
  assert.equal((await openConversation("joint", { asked: "unknown", fresh: false }, at)).notice, NOT_NOW);
  server.fault = null;
  server.rows.clear(); // another person signed in here: none of it is theirs
  const theirs = await openConversation("joint", last, where(server, here, "p3"));
  assert.deepEqual([theirs.where, theirs.copy.values], ["new", null]);
  assert.equal((await openConversation("joint", { asked: id, fresh: false }, at)).notice, NOT_YOURS);
  assert.equal(readCopy(here, id), null);
});

test("a project's talk has the project's id, and what two windows say in it is kept as one", async () => {
  const server = new Server(), here = new Box(), there = new Box();
  const a = where(server, here, "a"), b = where(server, there, "b");
  const one = keeperOf((await openTalk("p1", "wing", a)).copy, a), two = keeperOf((await openTalk("p1", "wing", b)).copy, b);
  assert.equal(one.keeper.copy.id, "p1");
  one.keeper.keepTalk([user("from a", "e1")]);
  await settled();
  two.keeper.keepTalk([user("from b", "e2")]); // on a copy older than a's
  await settled(); await settled();
  const words = () => (server.rows.get("p1")!.content.entries as KeptEntry[]).map((e) => e.id);
  assert.deepEqual([words(), two.states.at(-1)], [["e1", "e2"], "account"]);
  two.keeper.keepTalk([user("from b", "e2"), user("more", "e3")]); // the page shows its own; the other's stays
  await settled();
  assert.deepEqual(words(), ["e1", "e2", "e3"]);
  one.keeper.end(); two.keeper.end();
  assert.deepEqual((await openTalk("p1", "wing", where(server, here, "c"))).copy.entries.map((e) => e.id), ["e1", "e2", "e3"]);
  assert.deepEqual(joined([user("old", "e1")], [user("new", "e1"), user("x", "e4")]).map((e) => e.said[0]), [{ kind: "text", text: "new" }, { kind: "text", text: "x" }]);
});

test("while the server keeps no records the conversation is kept in the browser, and one with no room says so", async () => {
  const server = new Server();
  server.fault = "off";
  const roomy = keeperOf(newCopy("joint", "page", () => "a"), where(server, new Box()));
  roomy.keeper.keepValues({ n: 1 }, "");
  await settled();
  assert.equal(roomy.states.at(-1), "browser");
  roomy.keeper.end();
  const full = keeperOf(newCopy("joint", "page", () => "b"), where(server, new Box(10)));
  full.keeper.keepValues({ n: 1 }, "");
  await settled();
  assert.equal(full.states.at(-1), "nowhere");
  full.keeper.end();
});

test("the one joint this browser held becomes the first conversation, once, and is sent to the account", async () => {
  const server = new Server(), here = new Box(), at = where(server, here);
  bringLegacy(here, "joint", { values: { joint: { old: 1 } }, name: "Old lap" }, "page", at.makeId, "2026-12-23T00:00:00Z");
  const found = await openConversation("joint", last, at);
  assert.deepEqual([found.copy.name, found.copy.values, found.where], ["Old lap", { joint: { old: 1 } }, "browser"]);
  const { keeper } = keeperOf(found.copy, at, "browser");
  await new Promise((resolve) => setTimeout(resolve, 50));
  assert.deepEqual(server.rows.get(found.copy.id)?.content.values, { joint: { old: 1 } });
  keeper.end();
  bringLegacy(here, "joint", { values: { joint: { old: 1 } }, name: "Old lap" }, "page", at.makeId, "2026-12-24T00:00:00Z");
  assert.equal(copies(here).length, 1, "not brought twice");
});

test("a repair begun on another page is the one its page opens on", async () => {
  const server = new Server(), here = new Box();
  const id = beginWith(here, "repair", { repair: { title: "Skin" } }, "Skin", "part", () => "r1", "2026-12-23T00:00:00Z");
  assert.equal(id, "r1");
  assert.deepEqual((await openConversation("repair", { asked: id, fresh: false }, where(server, here))).copy.values, { repair: { title: "Skin" } });
  assert.equal(lastOf(here, "repair"), "r1");
  assert.equal(beginWith(null, "repair", {}, "", "part", () => "r2", ""), null, "storage blocked");
});

test("a browser with little room lets go of the oldest sent copies and never of one not sent", () => {
  const box = new Box();
  const copy = (id: string, unsent: boolean, at: string): ConversationCopy => ({ id, kind: "joint", name: id, values: null, entries: [], revision: unsent ? null : 1, writer: "", unsent, at });
  writeCopy(box, copy("mine", true, "2026-01-01"));
  for (let n = 0; n < COPIES_KEPT + 4; n += 1) writeCopy(box, copy(`sent-${n}`, false, `2026-02-${String(n + 1).padStart(2, "0")}`));
  const held = copies(box).map((c) => c.id);
  assert.ok(held.includes("mine") && !held.includes("sent-0") && held.includes(`sent-${COPIES_KEPT + 3}`));
  assert.equal(held.length, COPIES_KEPT + 1);
  setLast(box, "joint", "mine");
  setLast(box, "joint", null);
  assert.equal(lastOf(box, "joint"), null);
});

test("past the limit the oldest cards leave their data and keep their words, and the talk goes only after that", () => {
  const entries = Array.from({ length: 6 }, (_, n): KeptEntry => ({ ...user(`message ${n}`, `e${n}`), state: "x".repeat(1000) }));
  const copy = { ...newCopy("joint", "p", () => "a"), entries };
  const some = fitted(copy, 4000);
  assert.equal(some.entries.length, 6);
  assert.equal(some.entries[0].state, undefined);
  assert.ok(some.entries[5].state);
  assert.ok(JSON.stringify(some.entries).length <= 4000);
  const few = fitted(copy, 300);
  assert.ok(few.entries.length < 6 && few.entries.every((e) => e.state === undefined) && few.entries.at(-1)?.id === "e5");
});

test("a conversation with no name takes the first thing said, in short", () => {
  assert.equal(firstWords([{ ...user("hi"), role: "assistant" }, user("A double lap of 3/6/3 mm aluminium, 40 mm overlap, pulled at 600 N/mm to its limit")]),
    "A double lap of 3/6/3 mm aluminium, 40 mm overlap, pulled…");
  assert.equal(firstWords([]), "");
});

test("a plan goes on as it stood: an answer being worked is worked again, and an approval on its way is over", () => {
  const flow = { stage: "approving", problem: null, answers: { 1: { state: "done" }, 2: { state: "running" } }, plan: { state: "question", ask: "Make it 40" } } as unknown as KindFlow;
  const back = flowBack(flow, "joint");
  assert.deepEqual([back.stage, Object.keys(back.answers), back.problem], ["stale", ["1"], closedWhileApproved("joint")]);
  assert.equal(flowBack({ ...flow, stage: "approved" }, "joint").stage, "approved");
  assert.equal(askedBack([{ role: "user" }, { role: "plan", flow }]), "Make it 40");
  assert.equal(askedBack([{ role: "plan", flow }, { role: "assistant" }]), null);
});

test("on a project's page a plan or a request comes back with its buttons only while it waits for the engineer", () => {
  assert.ok(planWaits({ stage: "proposed", plan: { state: "proposed" } }) && planWaits({ stage: "proposed", plan: { state: "question" } }));
  assert.ok(!planWaits({ stage: "approved", plan: { state: "approved" } }) && !planWaits({ stage: "proposed", plan: { state: "refused" } }));
  const waiting = { state: "waiting", stages: [{ n: 1, state: "waiting", onlyReads: false }] } as unknown as AgentRequest;
  assert.ok(requestWaits(waiting, { 1: { stage: "proposed" } }));
  assert.ok(!requestWaits(waiting, { 1: { stage: "approved" } }), "its run is the project's to follow");
  assert.ok(!requestWaits({ ...waiting, state: "done" } as unknown as AgentRequest, {}));
});

test("an entry's words are read as headings, lines, items and rows, without its buttons and drawings", () => {
  type Made = { nodeType: number; textContent: string; tagName?: string; childNodes: Made[]; children?: Made[]; classList: { contains(c: string): boolean };
    getAttribute(name: string): string | null; querySelector(q: string): Made | null };
  const el = (tag: string, kids: (Made | string)[], cls = "", attrs: Record<string, string> = {}): Made => {
    const nodes = kids.map((k): Made => (typeof k === "string" ? { nodeType: 3, textContent: k, childNodes: [], classList: { contains: () => false }, getAttribute: () => null, querySelector: () => null } : k));
    return { nodeType: 1, tagName: tag, childNodes: nodes, children: nodes.filter((n) => n.nodeType === 1), textContent: nodes.map((n) => n.textContent).join(""),
      classList: { contains: (c) => cls.split(" ").includes(c) }, getAttribute: (n) => attrs[n] ?? null,
      querySelector: (q) => nodes.find((n) => n.tagName === q) ?? null };
  };
  const card = el("DIV", [
    el("SPAN", [el("svg", [])], "message-avatar", { "aria-hidden": "true" }),
    el("DIV", [el("H4", ["Largest shear ", el("STRONG", ["29.3 MPa"])]), el("P", ["At both ends, ", el("SPAN", ["12", el("SUB", ["3"])]), "."]),
      el("UL", [el("LI", [el("SPAN", ["FEA"]), el("SPAN", ["Solve the joint"])])]),
      el("DETAILS", [el("SUMMARY", ["Details"]), el("TABLE", [el("TR", [el("TD", ["Step 1"]), el("TD", ["22.66 MPa"])])])]),
      el("SPAN", [el("annotation", ["\\tau = G\\gamma"]), "τ=Gγ"], "katex"),
      el("BUTTON", ["Approve"])]),
  ]);
  assert.deepEqual(saidIn(card as unknown as Element), [
    { kind: "heading", text: "Largest shear 29.3 MPa" }, { kind: "text", text: "At both ends, 123." }, { kind: "item", text: "FEA Solve the joint" },
    { kind: "text", text: "Details" }, { kind: "row", cells: ["Step 1", "22.66 MPa"] }, { kind: "text", text: "\\tau = G\\gamma" },
  ]);
  // a stage of a request's card holds its plan and its answer: each stays a line of its own, under the agents who worked it
  const agent = (name: string, next?: string) => ({ ...el("SPAN", [name], "stage-agent"), nextElementSibling: next ? el("SPAN", [next], "stage-agent") : el("SPAN", []) });
  const stage = el("LI", [el("DIV", [el("P", []), el("P", ["It carries 11 kN."])])]);
  (stage.childNodes[0].childNodes[0].childNodes as Made[]).push(agent("Layup", "Repair") as Made, agent("Repair") as Made, el("SPAN", ["Work the part"]));
  assert.deepEqual(saidIn(stage as unknown as Element), [{ kind: "item", text: "Layup, Repair: Work the part" }, { kind: "text", text: "It carries 11 kN." }]);
});

test("what was said in the opening chat goes on in the work it opened, once and on that page alone", async () => {
  const server = new Server(), storage = new Box(), tab = new Box(), at = where(server, storage);
  const opening: ConversationCopy = { ...newCopy("chat", at.writer, () => "opening"), entries: [user("why do laps peel?")], name: "why do laps peel?" };
  writeCopy(storage, opening); setLast(storage, "chat", "opening");
  await server.store.put(opening, false);

  handTalk(tab, { from: "opening", to: "/workspace/joint/?view=chat", entries: opening.entries });
  const handed = takeTalk(tab, "/workspace/joint");
  assert.ok(handed);
  assert.equal(takeTalk(tab, "/workspace/joint"), null, "it is taken once");

  const joint: ConversationCopy = { ...newCopy("joint", at.writer, () => "joint-1"), entries: [{ ...user("set up a joint", "e2"), at: "2026-12-23T00:01:00Z" }] };
  const on = goOn({ copy: joint, where: "new", notice: null }, handed, at);
  assert.deepEqual(on.copy.entries.map((e) => e.id), ["e1", "e2"], "in the order it was said");
  assert.equal(on.copy.name, "why do laps peel?");
  assert.equal(on.copy.unsent, true);
  assert.equal(readCopy(storage, "opening"), null, "the opening conversation is this one now");
  assert.equal(lastOf(storage, "chat"), null);
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(server.rows.has("opening"), false);
});

test("a talk left for another page is let go, and one with nothing said is not left at all", () => {
  const tab = new Box();
  handTalk(tab, { from: "opening", to: "/workspace/repair", entries: [user("a patch")] });
  assert.equal(takeTalk(tab, "/workspace/joint"), null);
  assert.equal(takeTalk(tab, "/workspace/repair"), null);
  handTalk(tab, { from: null, to: "/workspace/repair", entries: [] });
  assert.equal(tab.length, 0);
  tab.setItem("anisotropy-talk-handed", "{not json");
  assert.equal(takeTalk(tab, "/workspace/repair"), null);
});

test("where this browser has no room for the longer talk, both conversations stay as they were", () => {
  const server = new Server(), full = new Box(1), at = where(server, full);
  const found = { copy: newCopy("joint", at.writer, () => "joint-1"), where: "new" as const, notice: null };
  assert.equal(goOn(found, { from: "opening", to: "/workspace/joint", entries: [user("a joint")] }, at), found);
});
