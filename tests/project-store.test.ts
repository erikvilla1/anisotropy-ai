import { test } from "node:test";
import assert from "node:assert/strict";
import {
  accountOf, ACCOUNT_KEY, couponProjects, isUuid, noteAccount, projectsKey, KEPT, laminateProjects, mergedNow, mergeProjects, newLaminateProject, newProject, newWingProject, hasWork, opening, projectOfRecord, PROJECTS_KEY,
  projectTitle, readProjects, reduce, reduceLaminate, reduceWing, uploadOf, upsert, wingProjects, writeProjects, type Project, type StorageLike,
} from "../lib/project-store";
import { EXAMPLE_WING, withValue } from "../lib/wing";
import type { ProjectRecord } from "../lib/studio-api";
import { blankDraft } from "../lib/laminate-chat";
import { blankForm, FORM_VERSION } from "../lib/studio-form";
import { followInBrowser } from "../lib/step-apply";

function memory(): StorageLike & { map: Map<string, string> } {
  const map = new Map<string, string>();
  return { map, getItem: (k) => map.get(k) ?? null, setItem: (k, v) => { map.set(k, v); } };
}

test("a new project is a blank coupon with no name, and the reducer stamps every change", () => {
  const project = newProject(blankForm(), "2026-11-06T10:00:00.000Z", "p1");
  assert.equal(project.kind, "fea");
  assert.equal(projectTitle(project), "Untitled coupon");
  assert.deepEqual(project.plate, { supports: [], loads: [], regions: [] });
  const named = reduce(project, { type: "rename", name: "OHT study" }, "2026-11-06T10:01:00.000Z");
  assert.equal(projectTitle(named), "OHT study");
  assert.equal(named.updated, "2026-11-06T10:01:00.000Z");
  const edited = reduce(named, { type: "form", form: { ...named.form, length: "250" } }, "2026-11-06T10:02:00.000Z");
  assert.equal(edited.form.length, "250");
  assert.equal(edited.name, "OHT study"); // a form edit keeps the name
  const plated = reduce(edited, { type: "plate", plate: { supports: [{ region: "Edge-Left", dofs: [1, 2], value: "0" }], loads: [], regions: [] } });
  assert.equal(plated.plate.supports.length, 1);
  assert.equal(reduce(plated, { type: "replace", project }).id, "p1");
});

test("projects are kept newest first under one key, read back whole, and storage trouble is not an error", () => {
  const storage = memory();
  assert.deepEqual(readProjects(storage), []);
  const a = newProject(blankForm(), "2026-11-06T10:00:00.000Z", "a");
  const b = newProject(blankForm(), "2026-11-06T11:00:00.000Z", "b");
  assert.ok(writeProjects(upsert(upsert([], a), b), storage));
  assert.deepEqual(readProjects(storage).map((p) => p.id), ["b", "a"]);
  const again = upsert(readProjects(storage), { ...a, name: "renamed" });
  assert.deepEqual(again.map((p) => p.id), ["a", "b"]); // the touched project moves to the front, once
  const many = Array.from({ length: KEPT + 5 }, (_, i) => newProject(blankForm(), "2026-11-06T10:00:00.000Z", `p${i}`)).reduce(upsert, [] as ReturnType<typeof readProjects>);
  assert.equal(many.length, KEPT);
  storage.map.set(PROJECTS_KEY, "{not json");
  assert.deepEqual(readProjects(storage), []);
  storage.map.set(PROJECTS_KEY, JSON.stringify([{ id: "x" }, b]));
  assert.deepEqual(readProjects(storage).map((p) => p.id), ["b"]); // a row without the shape is dropped, the rest kept
  const blocked: StorageLike = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); } };
  assert.deepEqual(readProjects(blocked), []);
  assert.equal(writeProjects([a], blocked), false);
  assert.deepEqual(readProjects(null), []);
});

test("a laminate project keeps the draft of a problem beside the coupons, each kind picked out by its own workspace (ADR-0062, part 5)", () => {
  const storage = memory();
  const coupon = newProject(blankForm(), "2026-11-06T10:00:00.000Z", "c");
  const laminate = newLaminateProject(blankDraft(), "2026-11-06T11:00:00.000Z", "l");
  assert.equal(laminate.kind, "laminate");
  assert.equal(projectTitle(laminate), "Untitled laminate");
  const stated = reduceLaminate(laminate, { type: "draft", draft: { ...laminate.draft, system: "SI" } }, "2026-11-06T11:01:00.000Z");
  assert.equal(stated.draft.system, "SI");
  assert.equal(stated.updated, "2026-11-06T11:01:00.000Z");
  assert.equal(reduceLaminate(stated, { type: "rename", name: "ABD check" }).name, "ABD check");
  assert.ok(writeProjects(upsert(upsert([], coupon), stated), storage));
  const kept = readProjects(storage);
  assert.deepEqual(kept.map((p) => `${p.kind}:${p.id}`), ["laminate:l", "fea:c"]);
  assert.deepEqual(couponProjects(kept).map((p) => p.id), ["c"]);
  assert.deepEqual(laminateProjects(kept).map((p) => p.id), ["l"]);
  storage.map.set(PROJECTS_KEY, JSON.stringify([{ ...stated, draft: { system: "US" } }])); // a draft kept by an older page: the missing rows are blank, not absent
  const older = laminateProjects(readProjects(storage))[0];
  assert.deepEqual(older.draft, { ...blankDraft(), system: "US" });
});

test("a project goes to the server as the page states it and comes back whole; the later change wins when both sides hold it (ADR-0062, part 6)", () => {
  const coupon = reduce(newProject(blankForm(), "2026-11-06T10:00:00.000Z", "4f1c2e3d-5a6b-4c7d-8e9f-0a1b2c3d4e5f"), { type: "form", form: { ...blankForm(), length: "250", units: "mm-MPa" } }, "2026-11-06T10:01:00.000Z");
  const up = uploadOf(coupon);
  assert.deepEqual([up.kind, up.form_version, up.units], ["fea", FORM_VERSION, "mm-MPa"]);
  assert.deepEqual(up.content, { form: coupon.form, plate: coupon.plate });
  const laminate = newLaminateProject({ ...blankDraft(), system: "US" }, "2026-11-06T11:00:00.000Z", "5f1c2e3d-5a6b-4c7d-8e9f-0a1b2c3d4e5f");
  assert.deepEqual([uploadOf(laminate).kind, uploadOf(laminate).units, uploadOf(laminate).form_version], ["laminate", "US", null]);
  const record = (project: typeof coupon | typeof laminate, updated: string): ProjectRecord => ({
    id: project.id, ...uploadOf(project), designation: null, last_check_run_id: null, created_at: "2026-11-06T10:00:00+00:00", updated_at: updated, jobs: [],
  });
  const back = projectOfRecord(record(coupon, "2026-11-06T10:05:00+00:00"));
  assert.ok(back && back.kind === "fea");
  assert.deepEqual(back.form, coupon.form);
  assert.deepEqual(back.plate, coupon.plate);
  assert.equal(back.updated, "2026-11-06T10:05:00.000Z"); // the server's stamp, in this page's form
  const lam = projectOfRecord({ ...record(laminate, "2026-11-06T11:00:00+00:00"), content: { draft: { system: "SI" } } });
  assert.ok(lam && lam.kind === "laminate");
  assert.deepEqual(lam.draft, { ...blankDraft(), system: "SI" }); // an older draft is read whole
  assert.equal(projectOfRecord({ ...record(coupon, "x"), content: { rows: 1 } }), null); // not what this page writes
  const merged = mergeProjects([coupon, laminate], [projectOfRecord(record(coupon, "2026-11-06T10:05:00+00:00"))!, { ...laminate, id: "other", updated: "2026-11-06T09:00:00.000Z" }]);
  assert.deepEqual(merged.map((p) => `${p.id.slice(0, 4)}@${p.updated}`), ["5f1c@2026-11-06T11:00:00.000Z", "4f1c@2026-11-06T10:05:00.000Z", "othe@2026-11-06T09:00:00.000Z"]);
  const localNewer = mergeProjects([{ ...coupon, updated: "2026-11-06T12:00:00.000Z", name: "mine" }], [projectOfRecord(record(coupon, "2026-11-06T10:05:00+00:00"))!]);
  assert.equal(localNewer[0].name, "mine"); // the browser's edit after the server's copy stands
  assert.ok(isUuid(coupon.id) && !isUuid("m3kz9-abc"));
});

test("a wing is a project of its own kind: its name is its title, it is kept beside the others and goes to the server under `wing` (ADR-0122)", () => {
  const wing = newWingProject(EXAMPLE_WING, "2026-11-20T10:00:00.000Z", "w1");
  assert.equal(wing.kind, "wing");
  assert.equal(wing.name, "Example straight wing");
  const untitled = reduceWing(wing, { type: "wing", wing: withValue(wing.wing, "title", "") }, "2026-11-20T10:01:00.000Z");
  assert.equal(projectTitle(untitled), "Untitled wing");
  const renamed = reduceWing(wing, { type: "wing", wing: withValue(wing.wing, "title", "Glider wing") }, "2026-11-20T10:02:00.000Z");
  assert.equal(renamed.name, "Glider wing"); // the title and the name never differ
  assert.equal(renamed.updated, "2026-11-20T10:02:00.000Z");
  assert.equal(renamed.wing.geometry && (renamed.wing.geometry as Record<string, unknown>).chord, 0.45);

  const store = memory();
  const coupon = newProject(blankForm(), "2026-11-20T09:00:00.000Z", "c1");
  assert.ok(writeProjects(upsert(upsert([], coupon), renamed), store));
  const back = readProjects(store);
  assert.deepEqual(back.map((p) => p.kind), ["wing", "fea"]);
  assert.deepEqual(wingProjects(back), [renamed]);
  assert.deepEqual(couponProjects(back).map((p) => p.id), ["c1"]);
  store.setItem(PROJECTS_KEY, JSON.stringify([{ ...renamed, wing: "not a description" }, { ...renamed, id: "w2", wing: [1, 2] }]));
  assert.deepEqual(readProjects(store), []); // a wing that is not a description is dropped

  const upload = uploadOf(renamed);
  assert.deepEqual(upload, { kind: "wing", name: "Glider wing", content: { wing: renamed.wing }, form_version: null, units: "SI" });
  const record: ProjectRecord = { id: "0b8f3c3e-6a2d-4d55-9f43-1c2b3a4d5e6f", kind: "wing", name: "Glider wing", content: upload.content, form_version: null,
    units: "SI", designation: null, last_check_run_id: null, created_at: "2026-11-20T10:00:00+00:00", updated_at: "2026-11-20T10:02:00+00:00", jobs: [] };
  const read = projectOfRecord(record);
  assert.ok(read && read.kind === "wing");
  assert.deepEqual(read.wing, renamed.wing);
  assert.equal(read.updated, "2026-11-20T10:02:00.000Z");
  assert.equal(projectOfRecord({ ...record, content: { wing: "x" } }), null);
  assert.equal(projectOfRecord({ ...record, content: { draft: {} } }), null);
  assert.equal(hasWork(newWingProject()), false); // the example it starts as is no work
  assert.equal(hasWork(renamed), true); // a wing of the engineer's (ADR-0124: a switch away asks first)
});

// ADR-0124: an FEA project starts blank and is set up for a kind of work; a project kept before there were kinds is a coupon

test("an FEA project starts set up for nothing, is set up in place, and travels to the server and back with its kind", async () => {
  const { hasWork, newFeaProject } = await import("../lib/project-store");
  const blank = newFeaProject("2026-11-20T10:00:00.000Z", "f1");
  assert.equal(blank.kind, "fea");
  assert.equal(blank.analysis, "none");
  assert.equal(projectTitle(blank), "Untitled FEA");
  assert.equal(newProject().analysis, "coupon");
  const coupon = reduce(blank, { type: "analysis", analysis: "coupon" }, "2026-11-20T10:01:00.000Z");
  assert.equal(coupon.analysis, "coupon");
  assert.equal(coupon.id, "f1");
  assert.equal(coupon.updated, "2026-11-20T10:01:00.000Z");
  assert.equal(projectTitle(coupon), "Untitled coupon");
  assert.equal(uploadOf(blank).content.analysis, "none");
  assert.equal("analysis" in uploadOf(coupon).content, false); // a coupon says nothing, as it did before
  const record = (content: Record<string, unknown>): ProjectRecord => ({ id: "f1", kind: "fea", name: "", content, form_version: FORM_VERSION, units: null,
    created_at: "2026-11-20T10:00:00Z", updated_at: "2026-11-20T10:00:00Z", jobs: [] } as unknown as ProjectRecord);
  assert.equal((projectOfRecord(record({ form: blankForm(), plate: {}, analysis: "none" })) as { analysis: string }).analysis, "none");
  assert.equal((projectOfRecord(record({ form: blankForm(), plate: {} })) as { analysis: string }).analysis, "coupon");
  const store = memory();
  store.setItem(PROJECTS_KEY, JSON.stringify([{ ...newProject(blankForm(), "2026-11-01T00:00:00.000Z", "old"), analysis: undefined }]));
  assert.equal(couponProjects(readProjects(store))[0].analysis, "coupon"); // kept before there were kinds
  assert.equal(hasWork(blank), false);
});

test("a project holds work once a row is the engineer's, a plate holds a support, or a laminate a material or a layup", async () => {
  const { hasWork } = await import("../lib/project-store");
  const fresh = newProject(blankForm(), "2026-11-20T10:00:00.000Z", "c1");
  assert.equal(hasWork(fresh), false);
  assert.equal(hasWork({ ...fresh, form: { ...fresh.form, filled_by: "Erik", date: "2026-11-20" } }), false); // the chat fills these itself
  assert.equal(hasWork({ ...fresh, form: { ...fresh.form, library: "im7-8552" } }), true);
  assert.equal(hasWork({ ...fresh, plate: { ...fresh.plate, supports: [{ region: "left", dofs: [1] }] } as never }), true);
  const laminate = newLaminateProject(blankDraft(), "2026-11-20T10:00:00.000Z", "l1");
  assert.equal(hasWork(laminate), false);
  assert.equal(hasWork({ ...laminate, draft: { ...laminate.draft, system: "SI" } }), false); // the units alone are no work
  assert.equal(hasWork({ ...laminate, draft: { ...laminate.draft, layup: { notation: "[0/90]s" } as never } }), true);
});

test("a project opened from a list drawn before the browser's copy changed opens as the browser holds it, never as the list's older copy (ADR-0147 amendment 1)", () => {
  // the projects page listed the plate at 250 mm; a CAD file's sizes were then applied on the server and put in the browser's copy, after
  // the engineer had left the plate's page. The third review: opening the row put the list's copy back, and the page sent it over the server's
  const listed = reduce(newProject(blankForm(), "2026-12-01T10:00:00.000Z", "4f1c2e3d-5a6b-4c7d-8e9f-0a1b2c3d4e5f"), { type: "form", form: { ...blankForm(), length: "250" } }, "2026-12-01T10:01:00.000Z");
  const other = newLaminateProject(blankDraft(), "2026-12-01T10:02:00.000Z", "5f1c2e3d-5a6b-4c7d-8e9f-0a1b2c3d4e5f");
  const held = { ...listed, form: { ...listed.form, length: "300" }, updated: "2026-12-01T10:05:00.000Z" };
  const opened = opening([other, held], listed);
  assert.deepEqual(opened.map((p) => p.id), [listed.id, other.id], "put first");
  assert.equal(opened[0].kind === "fea" && opened[0].form.length, "300", "the browser's later copy, not the list's");
  // the browser's copy as the list drew it, or a project the browser does not hold, opens as the list has it
  assert.equal(opening([other, listed], listed)[0], listed);
  assert.deepEqual(opening([other], listed).map((p) => p.id), [listed.id, other.id]);
  // a browser's copy that is not the one the list drew was written since, whatever its stamp says (the fifth review: stamps from two
  // clocks): before, a list's copy renamed and stamped as the browser's opened as the list had it
  assert.equal(opening([other, listed], { ...listed, name: "renamed" })[0].name, "");
  assert.equal(opening([other, { ...listed, updated: "2026-12-01T09:00:00.000Z" }], listed)[0].updated, "2026-12-01T09:00:00.000Z");
});

test("the projects list merges with this browser's copies as they are when the service answers, not as they were when the page was drawn (fourth review, S4)", () => {
  // the projects page was drawn with the plate at 250 mm and asked the service for the list, which read it before a CAD file's sizes were
  // applied there; Apply's answer then put the service's copy, 300 mm, in this browser; the list answered last. The fourth review: the
  // page merged the copy it had read as it was drawn and wrote it over the browser's, and the project opened, and was sent, at 250 mm
  const store = memory();
  const listed = reduce(newProject(blankForm(), "2026-12-01T10:00:00.000Z", "4f1c2e3d-5a6b-4c7d-8e9f-0a1b2c3d4e5f"), { type: "form", form: { ...blankForm(), length: "250" } }, "2026-12-01T10:01:00.000Z");
  writeProjects([listed], store);
  const drawn = readProjects(store); // what the page read as it was drawn
  writeProjects([{ ...listed, form: { ...listed.form, length: "300" }, updated: "2026-12-01T10:05:00.000Z" }], store); // Apply's answer
  const merged = mergedNow(store, [listed]); // the service's list, read before the change
  assert.equal(merged[0].kind === "fea" && merged[0].form.length, "300", "the browser's later copy");
  assert.equal(couponProjects(readProjects(store))[0].form.length, "300", "and stored so");
  assert.equal(couponProjects(mergeProjects(drawn, [listed]))[0].form.length, "250", "what merging the copy read as the page was drawn gave");
});

test("a project that never used a CAD file is listed and opens exactly as on main (fourth review, S3 and S4)", () => {
  // main: the page read this browser's list as it was drawn, merged the service's list into that copy when it answered, and opening a row
  // put the row's copy first (`upsert`). Now the list merges into the browser's list as it is when the service answers (`mergedNow`),
  // and opening keeps the browser's copy where that one is later (`opening`). In one tab, with no CAD file applied, nothing writes the
  // browser's list between the page drawn and the service's answer, nor between the answer and the open: each case lists, stores and
  // opens the same project the same way.
  const id = "4f1c2e3d-5a6b-4c7d-8e9f-0a1b2c3d4e5f";
  const coupon = (length: string, updated: string, name = "Coupon"): Project => ({ ...newProject({ ...blankForm(), length }, "2026-12-01T09:00:00.000Z", id), name, updated });
  const laminate = newLaminateProject(blankDraft(), "2026-12-01T09:30:00.000Z", "5f1c2e3d-5a6b-4c7d-8e9f-0a1b2c3d4e5f");
  const cases: [string, Project[], Project[], string][] = [
    ["in this browser only", [coupon("250", "2026-12-01T10:00:00.000Z"), laminate], [], id],
    ["on the service only", [laminate], [coupon("250", "2026-12-01T10:00:00.000Z")], id],
    ["the browser's later", [coupon("300", "2026-12-01T11:00:00.000Z"), laminate], [coupon("250", "2026-12-01T10:00:00.000Z")], id],
    ["the service's later", [coupon("250", "2026-12-01T10:00:00.000Z"), laminate], [coupon("300", "2026-12-01T11:00:00.000Z")], id],
    ["the same time", [coupon("250", "2026-12-01T10:00:00.000Z", "here")], [coupon("250", "2026-12-01T10:00:00.000Z", "there")], id],
    ["an unreadable time in the browser", [coupon("250", "not a date"), laminate], [coupon("300", "2026-12-01T10:00:00.000Z")], id],
    ["a laminate opened", [coupon("250", "2026-12-01T10:00:00.000Z"), laminate], [coupon("300", "2026-12-01T11:00:00.000Z")], laminate.id],
    ["a new project opened", [laminate], [], "new"],
  ];
  for (const [name, browser, service, opened] of cases) {
    const fresh = newProject(blankForm(), "2026-12-01T12:00:00.000Z", "6f1c2e3d-5a6b-4c7d-8e9f-0a1b2c3d4e5f");
    const pick = (list: Project[]) => (opened === "new" ? fresh : list.find((p) => p.id === opened)!);
    const onMain = memory();
    writeProjects(browser, onMain);
    const drawn = readProjects(onMain);
    const listedOnMain = mergeProjects(drawn, service);
    writeProjects(listedOnMain, onMain);
    writeProjects(upsert(readProjects(onMain), pick(listedOnMain)), onMain);
    const now = memory();
    writeProjects(browser, now);
    readProjects(now);
    const listedNow = mergedNow(now, service);
    writeProjects(opening(readProjects(now), pick(listedNow)), now);
    assert.deepEqual(listedNow, listedOnMain, `${name}: listed`);
    assert.equal(now.map.get(PROJECTS_KEY), onMain.map.get(PROJECTS_KEY), `${name}: stored`);
    assert.deepEqual(couponProjects(readProjects(now))[0], couponProjects(readProjects(onMain))[0], `${name}: the FEA page opens the same project`);
  }
});

test("a project whose CAD file's sizes were applied after its list answered opens with the file's sizes, whichever clock is ahead (fifth review)", () => {
  // the third review's order: Apply saves the plate to the service, the engineer goes to the projects page, whose list answers before the
  // change is made; the change's answer then puts the service's copy in this browser, and the engineer opens the row. This browser
  // stamps its copies by its clock, the service by its own. The fifth review: with this browser 30 s or 10 minutes ahead, the row's copy,
  // stamped here, was taken as later than the service's answer, and the project opened, and was sent, at 250 mm
  const id = "7c1a2b3c-4d5e-4f60-8a7b-000000000001";
  const real = Date.parse("2026-12-01T12:00:00.000Z");
  for (const ahead of [0, 30_000, 10 * 60_000, -10 * 60_000]) {
    const said = `this browser ${ahead / 1000} s ahead of the service`;
    const store = memory();
    const plate = { ...newProject({ ...blankForm(), test: "plate", length: "250", width: "150" }, new Date(real - 20_000 + ahead).toISOString(), id), name: "Panel" };
    writeProjects([plate], store);
    const record = (length: string, at: number) => ({ id, ...uploadOf({ ...plate, form: { ...plate.form, length } }), designation: null, last_check_run_id: null,
      created_at: new Date(real - 60_000).toISOString(), updated_at: new Date(at).toISOString(), jobs: [] }) as unknown as ProjectRecord;
    const listed = mergedNow(store, [projectOfRecord(record("250", real + 200))!]);
    const kept = projectOfRecord(record("300", real + 3_000));
    assert.ok(kept && kept.kind === "fea" && followInBrowser(kept, plate, store), `${said}: the answer is put in this browser`);
    writeProjects(opening(readProjects(store), listed.find((p) => p.id === id)!), store);
    assert.equal(couponProjects(readProjects(store))[0].form.length, "300", said);
  }
});

test("in one tab, generated lists of projects are listed, stored and opened exactly as on main (fifth review)", () => {
  // main: the projects page merged the service's list into the browser's as it was drawn and stored it, and opening a row put that row's
  // copy first (`upsert`). Now the list merges into the browser's as it is when the service answers (`mergedNow`), and opening takes the
  // browser's copy where it is not the row's (`opening`). In one tab nothing writes the browser's list between the two unless a CAD
  // file's sizes are applied: every case lists, stores and opens as main does. Seeded, so each run tries the same cases.
  let seed = 3;
  const random = () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const pick = <T,>(of: T[]): T => of[Math.floor(random() * of.length)];
  const start = Date.parse("2026-12-01T10:00:00.000Z");
  const stamps = Array.from({ length: 12 }, (_, k) => new Date(start + k * 60_000).toISOString()); // few, so that copies tie
  const stamp = () => (random() < 0.03 ? "not a date" : pick(stamps));
  const uuid = (k: number) => `4f1c2e3d-5a6b-4c7d-8e9f-${String(k).padStart(12, "0")}`;
  for (let n = 0; n < 20_000; n++) {
    const ids = Array.from({ length: 1 + Math.floor(random() * 12) }, (_, k) => uuid(k));
    const local: Project[] = ids.filter(() => random() < 0.7).map((id) => random() < 0.8
      ? { ...newProject({ ...blankForm(), length: pick(["", "250", "300"]) }, stamps[0], id), name: pick(["", "Panel", "Coupon"]), updated: stamp() }
      : { ...newLaminateProject(blankDraft(), stamps[0], id), name: pick(["", "Laminate"]), updated: stamp() });
    const remote = ids.filter(() => random() < 0.6).map((id) => projectOfRecord({ id, kind: "fea", name: pick(["", "Panel", "From the server"]),
      content: { form: { ...blankForm(), length: pick(["250", "300"]) }, plate: {} }, form_version: FORM_VERSION, units: null, designation: null,
      last_check_run_id: null, created_at: stamps[0], updated_at: pick(stamps), jobs: [] } as unknown as ProjectRecord)!);
    const raw = JSON.stringify(local);
    const onMain = memory(), now = memory();
    onMain.setItem(PROJECTS_KEY, raw);
    now.setItem(PROJECTS_KEY, raw);
    const listedOnMain = mergeProjects(readProjects(onMain), remote);
    writeProjects(listedOnMain, onMain);
    const listedNow = mergedNow(now, remote);
    assert.deepEqual(listedNow, listedOnMain, `case ${n}: listed`);
    const opened = random() < 0.1 || !listedNow.length ? newProject(blankForm(), stamps[11], uuid(99)) : pick(listedNow);
    writeProjects(upsert(readProjects(onMain), opened), onMain);
    writeProjects(opening(readProjects(now), opened), now);
    assert.equal(now.map.get(PROJECTS_KEY), onMain.map.get(PROJECTS_KEY), `case ${n}: stored and opened`);
  }
});

test("each account's projects are kept apart in one browser, and a site with no sign-in keeps its one list where it was (ADR-0159)", () => {
  const store = memory();
  const shared = newProject(blankForm(), "2026-12-01T10:00:00.000Z", "shared");
  writeProjects([shared], store); // before accounts, or with no sign-in checked: the old key
  assert.equal(accountOf(store), "");
  assert.ok(store.map.has(PROJECTS_KEY));
  assert.equal(noteAccount(store, null), false); // told none, having noted none: nothing changed

  assert.equal(noteAccount(store, " Kai@Example.com "), true); // the first sign-in noted: the page is drawn again
  assert.equal(store.map.get(ACCOUNT_KEY), "kai@example.com");
  assert.deepEqual(readProjects(store), []); // the list kept with no account is not handed to an account
  const kais = newProject(blankForm(), "2026-12-01T11:00:00.000Z", "kais");
  writeProjects([kais], store);
  assert.ok(store.map.has(projectsKey("kai@example.com")));
  assert.equal(noteAccount(store, "kai@example.com"), false); // the same account, whatever its case: nothing to draw again

  assert.equal(noteAccount(store, "partner@example.com"), true); // someone else signs in on this browser
  assert.deepEqual(readProjects(store), []); // and sees none of Kai's
  writeProjects([newProject(blankForm(), "2026-12-01T12:00:00.000Z", "theirs")], store);
  assert.equal(noteAccount(store, "kai@example.com"), true);
  assert.deepEqual(readProjects(store).map((p) => p.id), ["kais"]); // Kai's list is where Kai left it

  assert.equal(noteAccount(store, null), true); // the sign-in check turned off: back to the one shared list
  assert.deepEqual(readProjects(store).map((p) => p.id), ["shared"]);
  const blocked: StorageLike = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); } };
  assert.equal(accountOf(blocked), "");
  assert.equal(noteAccount(blocked, "kai@example.com"), false); // nothing kept in the browser, so nothing to draw again
});
