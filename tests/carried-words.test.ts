import { test } from "node:test";
import assert from "node:assert/strict";
import { routeWorkspace } from "../lib/draft";
import { canCarry, HANDOFF_KEY, putHandoff, takeHandoff } from "../lib/handoff";
import { applyMessage } from "../lib/studio-chat";
import { blankForm } from "../lib/studio-form";
import { carriedTo, kindOnly, routeStart, type CarryTarget } from "../lib/work-intent";
import { WORKSPACES } from "../lib/workspaces";

// ADR-0124 amendment 1: any words typed in the start box reach the page they open, or the start box says they could not be carried.
// Every route out of the start box is followed here as the pages follow it: the start box (`components/workspace/use-start.tsx`, its
// `carry`), then, where it opens FEA, the FEA start's assistant (`components/workspace/fea-start.tsx`), which reads the words again and
// opens a coupon, a wing, a patch repair or another section with them. The page at the end must hold every word: read by its assistant,
// or at the head of its talk when they only asked for the kind of work.

const couponReads = (text: string): boolean => applyMessage({ ...blankForm(), date: "" }, text).understood.length > 0;

type Landed = { page: CarryTarget | "fea-start"; setUp: string; prompt: string };

/** Where a sentence typed in the start box ends, with no model reading (a draft refused, or "Open it without a draft"). A sentence that
 * names no section is offered the three, and each pick is followed. */
function landings(text: string): Landed[] {
  const ask = routeWorkspace(text, { modelReads: false, plates: true });
  const targets = ask.route === "workspace-open" ? [ask.target] : WORKSPACES.map((w) => w.id);
  return targets.map((target) => {
    const left = carriedTo(target, text, target === "coupon" ? couponReads : undefined);
    if (target !== "fea") return { page: target, ...left };
    // FEA opens blank: its assistant sends the words it was left, and answers them by `routeStart`
    const routed = routeStart(left.prompt);
    if (routed.route === "set-up") return { page: routed.kind, ...carriedTo(routed.kind, left.prompt, routed.kind === "coupon" ? couponReads : undefined) };
    if (routed.route === "open") return { page: routed.target, ...carriedTo(routed.target, left.prompt) };
    return { page: "fea-start", setUp: "", prompt: left.prompt }; // answered where it was typed: a question, or "you are in FEA"
  });
}

const SENTENCES: { text: string; read: boolean }[] = [
  { text: "test an IM7/8552 [0/90]2s coupon in tension", read: true },
  { text: "I want to test some coupons", read: false },
  { text: "a wing with a 500 mm chord, check it at 4 g", read: true },
  { text: "a wing with a carbon skin and a glass spar", read: true },
  { text: "I want to analyse a wing", read: false },
  { text: "a bonded patch repair of a carbon skin, 4 steps of 12 mm, pulled at 300 N/mm", read: true },
  { text: "a scarf repair of a cracked carbon skin with a glass patch, find the bond shear", read: true },
  { text: "set up a patch repair", read: false },
  { text: "two carbon adherends bonded in a stepped lap joint, 3 steps, pulled at 180 N/mm", read: true },
  { text: "set up a bonded joint", read: false },
  { text: "Set up a step patch repair", read: false },
  { text: "ABD matrix of [0/45/-45/90]s", read: true },
  { text: "draw a part in CAD", read: true },
  { text: "why do failure criteria differ in FEA?", read: true },
  { text: "what is a mesh convergence study?", read: true },
];

test("every route out of the start box leaves every word for the page it opens (ADR-0124 amendment 1)", () => {
  for (const { text, read } of SENTENCES) {
    const landed = landings(text);
    assert.ok(landed.length > 0, text);
    for (const at of landed) {
      assert.ok(at.prompt === text || at.setUp === text, `${text} -> ${at.page}: ${JSON.stringify(at)}`);
      // the laminate's chat reads numbers and layups (`saysMore`); other words head its talk, as before
      if (read && at.page !== "laminate") assert.equal(at.prompt, text, `${text} -> ${at.page}: says more than the kind, so its assistant reads it`);
    }
  }
});

test("a sentence of a patch repair opened from the start box reaches the repair's chat whole, through the FEA start", () => {
  const text = "a bonded patch repair of a carbon skin, 4 steps of 12 mm, pulled at 300 N/mm";
  assert.deepEqual(landings(text), [{ page: "repair", setUp: text, prompt: text }]);
  assert.deepEqual(landings("set up a patch repair"), [{ page: "repair", setUp: "set up a patch repair", prompt: "" }]); // heads the talk
});

test("a bonded joint opened from the start box takes its words to the joint's chat, through the FEA start (ADR-0184)", () => {
  const text = "two carbon adherends bonded in a stepped lap joint, 3 steps, pulled at 180 N/mm";
  assert.deepEqual(landings(text), [{ page: "joint", setUp: text, prompt: text }]);
  assert.deepEqual(landings("set up a bonded joint"), [{ page: "joint", setUp: "set up a bonded joint", prompt: "" }]); // heads the talk
});

test("a wing opened from the start box takes its words to the wing's chat", () => {
  assert.deepEqual(landings("a wing with a 500 mm chord, check it at 4 g"),
    [{ page: "wing", setUp: "a wing with a 500 mm chord, check it at 4 g", prompt: "a wing with a 500 mm chord, check it at 4 g" }]);
});

test("words that only ask for a kind of work are told from words that say more", () => {
  for (const only of ["I want to design a patch repair", "Set up a wing analysis", "Patch repair", "Wing analysis", "let's do a stepped repair", "open the wing please"]) {
    assert.equal(kindOnly(only), true, only);
  }
  for (const more of ["a titanium patch over a carbon skin", "repair the delaminated skin", "a wing for a glider", "check the bondline"]) {
    assert.equal(kindOnly(more), false, more);
  }
});

test("FEA's own assistant and CAD's read the words whole; a kind's chat also shows them at the head of its talk", () => {
  assert.deepEqual(carriedTo("fea", " what is a ply? "), { setUp: "", prompt: "what is a ply?" });
  assert.deepEqual(carriedTo("cad", "make a coupon"), { setUp: "", prompt: "make a coupon" });
  assert.deepEqual(carriedTo("laminate", "Laminate"), { setUp: "Laminate", prompt: "" });
  assert.deepEqual(carriedTo("repair", "repair a dent in the skin"), { setUp: "repair a dent in the skin", prompt: "repair a dent in the skin" });
});

/** A tab's storage as a browser gives it, or one that refuses every write. */
function storage(blocked = false) {
  const kept = new Map<string, string>();
  return {
    kept,
    getItem: (key: string) => kept.get(key) ?? null,
    setItem: (key: string, value: string) => { if (blocked) throw new Error("blocked"); kept.set(key, value); },
    removeItem: (key: string) => { kept.delete(key); },
  };
}

test("a tab that keeps nothing cannot carry words, and says so before it opens anything; a probe leaves nothing behind", () => {
  const open = storage();
  assert.equal(canCarry(open), true);
  assert.equal(open.kept.size, 0);
  assert.equal(canCarry(storage(true)), false);
  assert.equal(canCarry(null), false);
  // what is carried is what is read, once
  assert.equal(putHandoff(open, carriedTo("repair", "a patch repair of a carbon skin, 3 steps")), true);
  assert.ok(open.kept.has(HANDOFF_KEY));
  assert.deepEqual(takeHandoff(open), { setUp: "a patch repair of a carbon skin, 3 steps", prompt: "a patch repair of a carbon skin, 3 steps", rows: {} });
  assert.deepEqual(takeHandoff(open), { setUp: "", prompt: "", rows: {} });
});
