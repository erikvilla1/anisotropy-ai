import { test, type TestContext } from "node:test";
import assert from "node:assert/strict";
import { act, createElement } from "react";
import { blankForm } from "../lib/studio-form";
import { switchUnits } from "../lib/studio-chat";
import { setupKey } from "../lib/model-versions";
import { mergedNow, newProject, projectOfRecord, readProjects, reduce, writeProjects, type CouponProject, type OpenNow, type StorageLike } from "../lib/project-store";
import { readStepRead } from "../lib/studio-api";
import { applyStepRead, followInBrowser, shownNow, switchedSince } from "../lib/step-apply";

// Apply for a CAD file (ADR-0147) while the page changes: the projects page is opened, the page that held the control is gone, the
// test or the units are changed, and the answer comes later. The third review: the control kept answering that the project was still
// open, the answer was taken as applied on a page that no longer was, this browser's copy of the project stayed as it stood before
// Apply, and the page sent that copy back over the service's when the project was opened again. The fourth review: the control, drawn
// only on a plate, answered "another project" once the test was changed and it was gone, though the project stayed open, and its answer
// was written over the engineer's newer copy. What the page has open is the project provider's to say (`useOpenNow`). Its hook is run by
// React with no browser, as in versions-hook.test.ts: React draws into a stand-in for a page's element, which holds only what React
// asks of one.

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

/** The project provider's hook on a page of its own: `draw` draws the page with a project open, `leave` takes the page away. */
async function page(t: TestContext) {
  const { createRoot } = await import("react-dom/client");
  const { useOpenNow } = await import("../components/studio/project-context");
  const on: { open?: () => OpenNow | null } = {};
  function Page({ project }: { project: CouponProject }) { on.open = useOpenNow(project); return null; }
  const root = createRoot(standIn as never);
  let gone = false;
  t.after(() => (gone ? undefined : act(async () => { root.unmount(); })));
  return {
    on,
    draw: (project: CouponProject) => act(async () => { root.render(createElement(Page, { project })); }),
    leave: async () => { gone = true; await act(async () => { root.unmount(); }); },
  };
}

/** What Apply records as it starts (`StepFile`): the project, the setup the file was read for, and how often the units and the test had changed. */
const madeOn = (open: OpenNow) => ({ project: open.project.id, key: setupKey(open.project.form, open.project.plate), units: open.units, test: open.test });
const edited = (project: CouponProject, form: Record<string, string>) => reduce(project, { type: "form", form: form as CouponProject["form"] });

/** A browser's storage, in memory. */
const storage = (): StorageLike & { items: Map<string, string> } => {
  const items = new Map<string, string>();
  return { items, getItem: (key) => items.get(key) ?? null, setItem: (key, value) => void items.set(key, value) };
};

test("the open project answers what the page shows, whichever control asked, and another project once the page is gone", async (t) => {
  const { on, draw, leave } = await page(t);
  const plate = newProject(FORM, "2026-12-01T10:00:00.000Z", ID);
  await draw(plate);
  const open = on.open!; // the function Apply was given when it started, asked again after later draws
  let made = madeOn(open()!);
  assert.equal(shownNow(open(), made), "same");
  await draw(edited(plate, { ...FORM, width: "90" }));
  assert.equal(shownNow(open(), made), "edited");
  assert.equal(switchedSince(open(), made), undefined, "a row typed is not a change of units or test");
  await draw(newProject(FORM, "2026-12-01T10:00:00.000Z", "another"));
  assert.equal(shownNow(open(), made), "other");
  await draw(plate);
  assert.equal(shownNow(open(), made), "same");
  await leave();
  assert.equal(open(), null, "the page is gone: it shows no project");
  assert.equal(shownNow(open(), made), "other", "and this one least of all");
});

test("the test changed while Apply runs is the same project, changed, and not another one, though the control drawn on a plate is gone (fourth review, S3)", async (t) => {
  const { on, draw } = await page(t);
  const plate = newProject(FORM, "2026-12-01T10:00:00.000Z", ID);
  await draw(plate);
  const open = on.open!;
  const made = madeOn(open()!);
  await draw(edited(plate, { ...FORM, test: "unnotched tension" })); // the Test panel: the plate's control is no longer drawn
  assert.equal(shownNow(open(), made), "edited", "the project is still open: its answer is not written over the engineer's change as another project's");
  assert.equal(switchedSince(open(), made), "test");
});

test("the units switched there and back while Apply runs are a change of units, though the rows end as they began (fourth review, m1)", async (t) => {
  const { on, draw } = await page(t);
  const plate = newProject(FORM, "2026-12-01T10:00:00.000Z", ID);
  await draw(plate);
  const open = on.open!;
  const made = madeOn(open()!);
  const inches = edited(plate, switchUnits(FORM as never, "in-psi").form as never);
  await draw(inches);
  const back = edited(inches, FORM); // switched back, and the rows the switch blanked typed again as they were
  await draw(back);
  assert.equal(setupKey(back.form, back.plate), made.key, "the rows as they began");
  assert.equal(shownNow(open(), made), "edited");
  assert.equal(switchedSince(open(), made), "units");
});

test("an Apply whose last answer comes after the page was left keeps this browser's copy as the service holds it, never the copy from before", async (t) => {
  const { on, draw, leave } = await page(t);
  const project = { ...newProject(FORM, "2026-12-01T10:00:00.000Z", ID), name: "Panel" };
  await draw(project);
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
  const open = on.open!;
  const made = madeOn(open()!);
  let out;
  try { out = await applyStepRead("http://api.test", project, read, () => shownNow(open(), made)); } finally { globalThis.fetch = original; }
  assert.equal(asked, 3, "the change was made on the service");
  assert.equal(out.state, "moved", "not taken as applied on a page that is gone");
  assert.ok(out.state === "moved" && out.kept);
  assert.equal(followInBrowser(out.kept, project, store), true);
  const copy = readProjects(store).find((p) => p.id === ID);
  assert.deepEqual(copy && copy.kind === "fea" && [copy.form.length, copy.form.hole_diameter], ["300", "6.35"],
    "the copy the page sends when the project is opened again is the service's, with the file's sizes");
  // a browser that does not hold the project gets nothing added
  const other = storage();
  assert.equal(followInBrowser(out.kept, project, other), false);
  assert.deepEqual(readProjects(other), []);
});

test("the service's copy is put in this browser only over the copy Apply started from, never over one changed since (fourth review, S3)", () => {
  const project = { ...newProject(FORM, "2026-12-01T10:00:00.000Z", ID), name: "Panel" };
  const kept = { ...project, form: AFTER as CouponProject["form"], updated: "2026-12-01T10:00:05.000Z" };
  // the engineer changed the test while the last request ran, and then left the page: the browser holds that change
  const changed = reduce(project, { type: "form", form: { ...project.form, test: "unnotched tension" } }, "2026-12-01T10:00:03.000Z");
  const store = storage();
  writeProjects([changed], store);
  const before = store.items.get("anisotropy.projects.v1");
  assert.equal(followInBrowser(kept, project, store), false);
  assert.equal(store.items.get("anisotropy.projects.v1"), before, "nothing written");
  // as the page stored it, read back and written again, the copy Apply started from is the same copy
  const same = storage();
  writeProjects(readProjects((() => { const s = storage(); writeProjects([project], s); return s; })()), same);
  assert.equal(followInBrowser(kept, project, same), true);
});

test("the service's own copy of the project, put in this browser by the projects list while Apply ran, is still the copy Apply started from", () => {
  // the third review's scenario, run again after the fourth review's change: Apply saved the project to the service as it started, the
  // engineer went to the projects page, and its list put the service's copy, stamped later and its rows in the database's order, in
  // place of this browser's; the answer then came, and this browser's copy stayed as it was before Apply, to be sent back over the
  // service's when the project was opened again
  const project = { ...newProject(FORM, "2026-12-01T10:00:00.000Z", ID), name: "Panel" };
  const kept = { ...project, form: AFTER as CouponProject["form"], updated: "2026-12-01T10:00:05.000Z" };
  const reordered = Object.fromEntries(Object.entries(FORM).sort(([a], [b]) => a.length - b.length || (a < b ? -1 : 1)));
  const listed = projectOfRecord({ ...recordOf(reordered), updated_at: "2026-12-01T10:00:02+00:00" } as Parameters<typeof projectOfRecord>[0])!;
  const store = storage();
  writeProjects([project], store);
  mergedNow(store, [listed]);
  assert.equal(readProjects(store).find((p) => p.id === ID)?.updated, "2026-12-01T10:00:02.000Z", "the list's copy, the later, is the one this browser holds");
  assert.equal(followInBrowser(kept, project, store), true);
  const copy = readProjects(store).find((p) => p.id === ID);
  assert.equal(copy && copy.kind === "fea" && copy.form.length, "300");
  // a copy renamed, or any row changed, since Apply started is newer than the answer, however it was stamped
  for (const since of [{ ...project, name: "Panel, renamed" }, { ...project, form: { ...project.form, width: "140" } }]) {
    const held = storage();
    writeProjects([since], held);
    assert.equal(followInBrowser(kept, project, held), false);
  }
});
