import assert from "node:assert/strict";
import test from "node:test";
import { asChat, inThisView, SHOW_MODEL, showModel, showsChat, viewAsked } from "../lib/work-view";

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

test("a message that only asks for another view is read as that, and one that says more is not", () => {
  for (const said of ["show me in CAD", "Show it in CAD", "open the joint in cad.", "Can you open it in CAD?", "switch to CAD", "go to the CAD view please", "now take me to CAD"]) assert.equal(viewAsked(said), "cad", said);
  for (const said of ["Show it in FEA", "open FEA", "show me the 3D model", "take us back to fea"]) assert.equal(viewAsked(said), "fea", said);
  for (const said of ["back to the chat", "go back to the chat", "show the chat"]) assert.equal(viewAsked(said), "chat", said);
  for (const said of ["show it in CAD with a 50 mm overlap", "make the overlap 50 mm and open CAD", "why does CAD show 25 mm?", "check it with FEA", "what is FEA", "cad", ""]) assert.equal(viewAsked(said), null, said);
});
