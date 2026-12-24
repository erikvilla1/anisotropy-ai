import assert from "node:assert/strict";
import test from "node:test";
import { asChat, inThisView, SHOW_MODEL, showModel, showsChat } from "../lib/work-view";

test("the conversation is a view named in the page's address, beside what the address holds already", () => {
  assert.equal(asChat("/workspace/joint"), "/workspace/joint?view=chat");
  assert.equal(asChat("/workspace/cad?project=p1"), "/workspace/cad?project=p1&view=chat");
  assert.equal(asChat("/workspace/cad?view=chat&project=p1"), "/workspace/cad?view=chat&project=p1");
  assert.equal(showsChat("?project=p1&view=chat"), true);
  assert.equal(showsChat("?project=p1"), false);
  assert.equal(showsChat("?view=model"), false);
});

test("a page the work itself opens goes on in the view the engineer is in", () => {
  assert.equal(inThisView("/workspace/repair", "?view=chat"), "/workspace/repair?view=chat");
  assert.equal(inThisView("/workspace/repair", ""), "/workspace/repair");
});

test("a button of the chat asks the open page for the model", () => {
  const bus = new EventTarget();
  const before = (globalThis as { window?: unknown }).window;
  (globalThis as { window?: unknown }).window = bus;
  try {
    let asked = 0;
    bus.addEventListener(SHOW_MODEL, () => { asked += 1; });
    showModel();
    assert.equal(asked, 1);
  } finally { (globalThis as { window?: unknown }).window = before; }
});
