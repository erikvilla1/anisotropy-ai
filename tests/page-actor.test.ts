import assert from "node:assert/strict";
import test from "node:test";
import { actorOf, testingTab, type TabStore } from "../lib/page-actor";
import { ACTOR } from "../lib/studio-api";

function tab(): TabStore {
  const kept = new Map<string, string>();
  return { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => void kept.set(k, v), removeItem: (k) => void kept.delete(k) };
}

test("a tab opened as our testing stays so as its pages change, until it is told otherwise, and no other tab is one", () => {
  const mine = tab();
  assert.equal(testingTab("", mine), false);
  assert.equal(testingTab("?testing=on", mine), true);
  assert.equal(testingTab("?view=chat", mine), true, "a link inside the site drops the word and the tab keeps it");
  assert.equal(testingTab("", tab()), false, "another tab");
  assert.equal(testingTab("?testing=off&view=chat", mine), false);
  assert.equal(testingTab("", mine), false);
  assert.equal(testingTab("?testing=yes", mine), false, "one word turns it on");
});

test("with the tab's storage blocked, the address alone says so", () => {
  const blocked: TabStore = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); }, removeItem: () => { throw new Error("blocked"); } };
  assert.equal(testingTab("?testing=on", blocked), true);
  assert.equal(testingTab("", blocked), false);
  assert.equal(testingTab("?testing=on", null), true);
});

test("a page's requests carry its own name, or a test's in a tab of our testing", () => {
  assert.equal(actorOf("studio", false), "studio");
  assert.equal(actorOf("calculator", true), "test");
  assert.equal(ACTOR, "studio");
});
