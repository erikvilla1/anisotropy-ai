import { test, type TestContext } from "node:test";
import assert from "node:assert/strict";
import { act, createElement, useState } from "react";
import { blankForm, type StudioForm } from "../lib/studio-form";
import { emptyPlate } from "../lib/studio-plate";
import type { VersionsState } from "../components/studio/use-versions";

// The versions hook itself (components/studio/use-versions.ts), run by React with no browser: who a settled change is put down to
// (ADR-0113 amendment 1). The page here is the hook and the two setters a caller has: a caller says its word and sets the rows in the
// same turn, a timer settles the change, a run settles it at once. The clock and the timers are the test's, so a page slow to draw and
// an engineer who types for fifteen seconds take no time. React draws into a stand-in for a page's element: the hook draws nothing,
// so the stand-in holds only what React asks of an element before it draws; a newer React may ask for more.

const nothing = () => {};
const element = (): Record<string, unknown> => ({ nodeType: 1, nodeName: "DIV", tagName: "DIV", addEventListener: nothing, removeEventListener: nothing, childNodes: [] });
const standIn = { ...element(), ownerDocument: { ...element(), nodeType: 9, activeElement: null, defaultView: { HTMLIFrameElement: class {}, getSelection: () => null } } };
Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true, window: globalThis }); // React reads `window.event` when a row is set

const SETTLE = 1200; // SETTLE_MS, written out: the hook is loaded after the stand-in above is in place
const START: StudioForm = { ...blankForm(), test: "plate", length: "250", width: "150", library: "im7-8552" };
type Page = { versions: VersionsState; setForm(next: StudioForm): void; run(job: string): void; form: StudioForm };

/** The hook on a page of its own, with the test's clock: `at(s)` moves the clock to `s` seconds and then fires the timers due by
 * then, so a timer fired by a long step fires late, as on a page busy drawing. */
async function page(t: TestContext): Promise<{ on: Page; turn(what: (on: Page) => void): Promise<void>; at(seconds: number): Promise<void>; said(): (string | null)[][] }> {
  const { createRoot } = await import("react-dom/client");
  const { SETTLE_MS, useVersions } = await import("../components/studio/use-versions");
  assert.equal(SETTLE_MS, SETTLE);
  let clock = 0;
  t.mock.method(Date, "now", () => 1_800_000_000_000 + clock);
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const on = {} as Page;
  function Hook() {
    const [form, setForm] = useState<StudioForm>(START);
    const [plate, setPlate] = useState(emptyPlate());
    const [job, setJob] = useState<string | null>(null);
    const run = { job: job ? { job_id: job } : null, fields: null, loadedJob: null, clearChecked: nothing, clearResults: nothing };
    Object.assign(on, { versions: useVersions("", "p-1", form, plate, run as never, setForm, setPlate, () => null), setForm, run: setJob, form });
    return null;
  }
  const root = createRoot(standIn as never);
  await act(async () => { root.render(createElement(Hook)); });
  t.after(() => act(async () => { root.unmount(); }));
  return {
    on,
    turn: (what) => act(async () => { what(on); }),
    async at(seconds) {
      const to = Math.round(seconds * 1000);
      assert.ok(to >= clock, "the clock only goes on");
      const by = to - clock;
      clock = to;
      await act(async () => { t.mock.timers.tick(by); });
    },
    said: () => on.versions.list.map((v) => [v.by, v.why, v.changes.join("; ")]),
  };
}

const first = ["you", null, "The setup as it started"];

test("a change made with its word is put down to the word, and typing just before it stays the engineer's (ADR-0113)", async (t) => {
  const { turn, at, said } = await page(t);
  assert.deepEqual(said(), [first]);
  await at(1);
  await turn((on) => on.setForm({ ...on.form, width: "151" })); // typed by hand, still settling
  await at(1.5);
  await turn((on) => { on.versions.attribute("assistant", "make it 300 long"); on.setForm({ ...on.form, length: "300" }); });
  assert.deepEqual(said(), [first, ["you", null, "Width (mm): 150 → 151"]], "the typing is kept as it stood before the assistant's change");
  await at(2.7);
  assert.deepEqual(said(), [first, ["you", null, "Width (mm): 150 → 151"], ["assistant", "make it 300 long", "Length (mm): 250 → 300"]]);
});

test("a message that changes nothing leaves no word behind: after a run, the engineer's long edit is the engineer's (ADR-0113 amendment 1)", async (t) => {
  const { turn, at, said } = await page(t);
  // the assistant sets a row to the value it holds: its word is said, and nothing changes
  await turn((on) => { on.versions.attribute("assistant", "use IM7/8552"); on.setForm({ ...on.form, library: "im7-8552" }); });
  await at(1);
  await turn((on) => on.run("job-1")); // a run starts: the setup settles as it stands
  await at(5.5);
  await turn((on) => on.setForm({ ...on.form, length: "30" })); // the engineer types a length by hand, and goes on typing
  for (let s = 6.5; s <= 20; s += 1) { await at(s); await turn((on) => on.setForm({ ...on.form, length: `30${Math.round(s * 10)}` })); }
  assert.deepEqual(said(), [first], "nothing has settled while the engineer types");
  await at(21.2);
  assert.equal(said().length, 2);
  assert.deepEqual(said()[1].slice(0, 2), ["you", null], "typed by the engineer, whatever the assistant said twenty seconds before");
});

test("a word for no change is not taken by an edit made a moment later, with no run and no settle between", async (t) => {
  const { turn, at, said } = await page(t);
  await turn((on) => on.versions.attribute("assistant", "use IM7/8552")); // nothing set at all
  await at(0.3);
  await turn((on) => on.setForm({ ...on.form, width: "160" }));
  await at(1.5);
  assert.deepEqual(said(), [first, ["you", null, "Width (mm): 150 → 160"]]);
  // and a file's word, when the plate already holds the file's sizes
  await turn((on) => { on.versions.attribute("you", "Read from a CAD file"); on.setForm({ ...on.form }); });
  await at(2);
  await turn((on) => on.setForm({ ...on.form, width: "170" }));
  await at(3.2);
  assert.deepEqual(said()[2], ["you", null, "Width (mm): 160 → 170"]);
});

test("the timer of a value typed just before a word does not take the word, and a page slow to draw the change keeps it", async (t) => {
  const { turn, at, said } = await page(t);
  await at(1);
  await turn((on) => on.setForm({ ...on.form, width: "151" }));
  await at(2); // the width's timer is due at 2.2 s
  // Apply: the word, the rows, and the width's timer firing before the page is drawn again
  await turn((on) => { on.versions.attribute("you", "Read from a CAD file"); on.setForm({ ...on.form, width: "150", length: "300" }); t.mock.timers.tick(200); });
  assert.deepEqual(said(), [first, ["you", null, "Width (mm): 150 → 151"]]);
  // the page takes nine seconds over the changed model: the timer that settles the change fires late, with the clock at 11 s
  await at(11);
  assert.deepEqual(said()[2], ["you", "Read from a CAD file", "Length (mm): 250 → 300; Width (mm): 151 → 150"]);
});

test("going back to a version says so, and a run made at once after a word keeps the word for its change", async (t) => {
  const { on, turn, at, said } = await page(t);
  await turn((p) => { p.versions.attribute("assistant", "make it 300 long"); p.setForm({ ...p.form, length: "300" }); });
  await at(0.4);
  await turn((p) => p.run("job-1")); // run before the change has settled: it settles now, as the assistant's
  assert.deepEqual(said()[1], ["assistant", "make it 300 long", "Length (mm): 250 → 300"]);
  assert.equal(on.versions.list[1].run?.job, "job-1");
  await at(5);
  await turn((p) => p.versions.restore(1));
  await at(6.2);
  assert.deepEqual(said()[2], ["you", "Back to version 1", "Length (mm): 300 → 250"]);
});
