import { test, type TestContext } from "node:test";
import assert from "node:assert/strict";
import { act, createElement, useState } from "react";
import { EXAMPLE_WING, withValue, type WingDescription } from "../lib/wing";
import type { WingVersions } from "../components/workspace/use-wing-versions";

// The wing's versions hook itself (components/workspace/use-wing-versions.ts), run by React with no browser, as `versions-hook.test.ts`
// runs the coupon's: who a settled change is put down to (ADR-0122 amendment 1). The clock and the timers are the test's.

const nothing = () => {};
const element = (): Record<string, unknown> => ({ nodeType: 1, nodeName: "DIV", tagName: "DIV", addEventListener: nothing, removeEventListener: nothing, childNodes: [] });
const standIn = { ...element(), ownerDocument: { ...element(), nodeType: 9, activeElement: null, defaultView: { HTMLIFrameElement: class {}, getSelection: () => null } } };
Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true, window: globalThis }); // React reads `window.event` when a value is set

type Page = { versions: WingVersions; wing: WingDescription; setWing(next: WingDescription): void };

async function page(t: TestContext) {
  const { createRoot } = await import("react-dom/client");
  const { useWingVersions } = await import("../components/workspace/use-wing-versions");
  let clock = 0;
  t.mock.method(Date, "now", () => 1_800_000_000_000 + clock);
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const on = {} as Page;
  function Hook() {
    const [wing, setWing] = useState<WingDescription>(EXAMPLE_WING);
    Object.assign(on, { versions: useWingVersions("w-1", true, wing, setWing), wing, setWing });
    return null;
  }
  const root = createRoot(standIn as never);
  await act(async () => { root.render(createElement(Hook)); });
  t.after(() => act(async () => { root.unmount(); }));
  return {
    on,
    turn: (what: (on: Page) => void) => act(async () => { what(on); }),
    async at(seconds: number) {
      const to = Math.round(seconds * 1000), by = to - clock;
      clock = to;
      await act(async () => { t.mock.timers.tick(by); });
    },
    said: () => on.versions.list.map((v) => [v.by, v.why, v.changes.join("; ")]),
  };
}

const chord = (wing: WingDescription, value: number) => withValue(wing, "geometry.chord", value);
const first = ["you", null, "The wing as it started"];

test("the timer of the page's opening does not take the assistant's word before its change is drawn (ADR-0122 amendment 1)", async (t) => {
  const { turn, at, said, on } = await page(t);
  await at(1); // the opening's timer is due at 1.2 s
  await turn((p) => { p.versions.attribute("assistant", "make the chord 0.5 m"); p.setWing(chord(p.wing, 0.5)); t.mock.timers.tick(200); });
  await turn((p) => p.versions.checked("job-1")); // the plan's check settles it at once and marks it
  assert.deepEqual(said(), [first, ["assistant", "make the chord 0.5 m", "Chord: 0.45 → 0.5"]]);
  assert.equal(on.versions.list[1].check?.job, "job-1");
});

test("a value typed just before the assistant's change stays the engineer's, and a page slow to draw keeps the word", async (t) => {
  const { turn, at, said } = await page(t);
  await at(2);
  await turn((p) => p.setWing(chord(p.wing, 0.46)));
  await at(3);
  await turn((p) => { p.versions.attribute("assistant", "make the chord 0.5 m"); p.setWing(chord(p.wing, 0.5)); t.mock.timers.tick(200); });
  await at(12); // the change's own timer fires nine seconds late
  assert.deepEqual(said(), [first, ["you", null, "Chord: 0.45 → 0.46"], ["assistant", "make the chord 0.5 m", "Chord: 0.46 → 0.5"]]);
});

test("a word whose caller changed nothing is not taken by the engineer's next edit", async (t) => {
  const { turn, at, said } = await page(t);
  await at(2);
  await turn((p) => { p.versions.attribute("assistant", "use the same chord"); p.setWing(chord(p.wing, 0.45)); });
  await at(2.3);
  await turn((p) => p.setWing(chord(p.wing, 0.47)));
  await at(4);
  assert.deepEqual(said(), [first, ["you", null, "Chord: 0.45 → 0.47"]]);
});

test("going back to a version says so", async (t) => {
  const { turn, at, said } = await page(t);
  await at(2);
  await turn((p) => p.setWing(chord(p.wing, 0.5)));
  await at(4);
  await turn((p) => p.versions.restore(1));
  await at(6);
  assert.deepEqual(said()[2], ["you", "Back to version 1", "Chord: 0.5 → 0.45"]);
});
