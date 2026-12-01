import { test, type TestContext } from "node:test";
import assert from "node:assert/strict";
import { act, createElement } from "react";
import { blankForm } from "../lib/studio-form";
import { newProject, readProjects, writeProjects, type StorageLike } from "../lib/project-store";
import { readStepRead } from "../lib/studio-api";
import { applyStepRead, followInBrowser, shownNow } from "../lib/step-apply";

// Apply for a CAD file (ADR-0147) when the engineer leaves the page while it runs: the projects page is opened, the page that held the
// control is gone, and the answer comes later. The third review: the control kept answering that the project was still open, the
// answer was taken as applied on a page that no longer was, this browser's copy of the project stayed as it stood before Apply, and the
// page sent that copy back over the service's when the project was opened again. The control's hook is run by React with no browser,
// as in versions-hook.test.ts: React draws into a stand-in for a page's element, which holds only what React asks of one.

const nothing = () => {};
const element = (): Record<string, unknown> => ({ nodeType: 1, nodeName: "DIV", tagName: "DIV", addEventListener: nothing, removeEventListener: nothing, childNodes: [] });
const standIn = { ...element(), ownerDocument: { ...element(), nodeType: 9, activeElement: null, defaultView: { HTMLIFrameElement: class {}, getSelection: () => null } } };
Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true, window: globalThis });

const ID = "0f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00";
const FORM = { ...blankForm(), test: "plate", units: "mm-MPa", length: "250", width: "150" };
const AFTER = { ...FORM, length: "300", hole_diameter: "6.35" };
const recordOf = (form: Record<string, string>) => ({ id: ID, kind: "fea", name: "Panel", content: { form, plate: { supports: [], loads: [], regions: [] } }, form_version: "0.9",
  units: "mm-MPa", designation: null, last_check_run_id: null, created_at: "2026-12-01T10:00:00+00:00", updated_at: "2026-12-01T10:00:01+00:00", jobs: [] });
const done = ["Length (mm): 250 → 300", "Hole diameter (mm): blank → 6.35"];
const previewed = { ok: true, done, refused: [], digest: "b".repeat(64), setup: {}, content: {} };
const read = readStepRead({ run_id: null, state: "read", problem: null, check: null, units: "mm-MPa", unit: "mm",
  found: { length: "300", width: "150", thickness: "2.5", hole_diameter: "6.35" }, file_unit: "millimetres", length_from: "longer",
  layup: { thickness: "1.46304", plies: 8, difference: "1.03696", file_is: "thicker" }, then: null,
  changes: [{ action: "row", key: "length", value: "300" }, { action: "row", key: "hole_diameter", value: "6.35" }], done, digest: "a".repeat(64),
  content: { form: { test: "plate", length: "300", width: "150", hole_diameter: "6.35" }, plate: { supports: [], loads: [], regions: [] } }, seconds: 0.8 });

/** The control's hook on a page of its own: `draw` draws it for a project and setup, `leave` takes the page away. */
async function page(t: TestContext) {
  const { createRoot } = await import("react-dom/client");
  const { useShownNow } = await import("../components/workspace/step-file");
  const on: { now?: ReturnType<typeof useShownNow> } = {};
  function Control({ project, setup }: { project: string; setup: string }) { on.now = useShownNow(project, setup); return null; }
  const root = createRoot(standIn as never);
  let gone = false;
  t.after(() => (gone ? undefined : act(async () => { root.unmount(); })));
  return {
    on,
    draw: (project: string, setup: string) => act(async () => { root.render(createElement(Control, { project, setup })); }),
    leave: async () => { gone = true; await act(async () => { root.unmount(); }); },
  };
}

/** A browser's storage, in memory. */
const storage = (): StorageLike & { items: Map<string, string> } => {
  const items = new Map<string, string>();
  return { items, getItem: (key) => items.get(key) ?? null, setItem: (key, value) => void items.set(key, value) };
};

test("the page answers what it shows while it is drawn, and another project once it is gone", async (t) => {
  const { on, draw, leave } = await page(t);
  await draw(ID, "setup-1");
  const made = { project: ID, key: "setup-1" };
  const now = on.now!; // the function Apply was given when it started, asked again after later draws
  assert.equal(now(made), "same");
  await draw(ID, "setup-2");
  assert.equal(now(made), "edited");
  await draw("another", "setup-1");
  assert.equal(now(made), "other");
  await draw(ID, "setup-1");
  assert.equal(now(made), "same");
  await leave();
  assert.equal(now(made), "other", "the page is gone: it shows no project, and this one least of all");
  assert.equal(shownNow({ alive: false, project: ID, key: "setup-1" }, made), "other");
});

test("an Apply whose last answer comes after the page was left keeps this browser's copy as the service holds it, never the copy from before", async (t) => {
  const { on, draw, leave } = await page(t);
  await draw(ID, "setup-1");
  const project = { ...newProject(FORM, "2026-12-01T10:00:00.000Z", ID), name: "Panel" };
  const store = storage();
  writeProjects([project], store); // the copy the page kept as Apply started: as it stood before
  const answers = [{ body: recordOf(FORM) }, { body: previewed }, { body: { ...previewed, project: recordOf(AFTER), version: {} } }];
  const original = globalThis.fetch;
  let asked = 0;
  globalThis.fetch = (async () => {
    const answer = answers[asked++];
    if (asked === 3) await leave(); // the projects page is opened while the change is being made on the service
    return new Response(JSON.stringify(answer.body), { status: 200, headers: { "Content-Type": "application/json" } });
  }) as typeof fetch;
  const now = on.now!;
  let out;
  try { out = await applyStepRead("http://api.test", project, read, () => now({ project: ID, key: "setup-1" })); } finally { globalThis.fetch = original; }
  assert.equal(asked, 3, "the change was made on the service");
  assert.equal(out.state, "moved", "not taken as applied on a page that is gone");
  assert.ok(out.state === "moved" && out.kept);
  assert.equal(followInBrowser(out.kept, store), true);
  const copy = readProjects(store).find((p) => p.id === ID);
  assert.deepEqual(copy && copy.kind === "fea" && [copy.form.length, copy.form.hole_diameter], ["300", "6.35"],
    "the copy the page sends when the project is opened again is the service's, with the file's sizes");
  // a browser that does not hold the project gets nothing added
  const other = storage();
  assert.equal(followInBrowser(out.kept, other), false);
  assert.deepEqual(readProjects(other), []);
});
