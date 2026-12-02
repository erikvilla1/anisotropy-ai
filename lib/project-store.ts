/** The project: the one thing a workspace edits (ADR-0062). A coupon project holds the rows of the values file (ADR-0046 amendment 3)
 * and a plate's lists (ADR-0054); a laminate project holds the draft of a laminate problem (ADR-0060), each value with its unit; a wing
 * project holds the wing's description as a wing file states it (ADR-0118, ADR-0122); each under a name the engineer gives. The
 * check, the job and its files belong to the run, not to the project, and the coupon's designation stays the fea package's (ADR-0038). Pure: no React, no browser, so `tests/project-store.test.ts` can run it. The browser keeps the
 * projects of every kind under one key for each account (ADR-0159) so a reload picks up where the engineer left off. */

import { blankDraft, type LaminateDraft } from "./laminate-chat";
import type { ProjectRecord, ProjectUpload } from "./studio-api";
import { blankForm, FORM_VERSION, type StudioForm } from "./studio-form";
import { emptyPlate, type PlateLists } from "./studio-plate";
import type { TowSpecimenRow } from "./studio-tow";
import { EXAMPLE_WING, type WingDescription } from "./wing";
import type { FeaAnalysis } from "./workspaces";

export const PROJECTS_KEY = "anisotropy.projects.v1";
export const KEPT = 20; // the projects a browser keeps, newest first
/** The account this browser last signed in as, as the API named it (`GET /v1/me`, ADR-0159): each account's projects are kept in the
 * browser under a key of their own, so a second person signing in on the same browser does not see the first one's list. */
export const ACCOUNT_KEY = "anisotropy.account";

export type CouponProject = {
  id: string;
  kind: "fea";
  name: string;
  form: StudioForm;
  plate: PlateLists;
  /** The specimens of a fibre tow record (ADR-0074), as typed; empty for a coupon. */
  specimens: TowSpecimenRow[];
  /** The kind of work the FEA project is set up for (ADR-0124): "none" until the chat or a pick sets it up; a coupon when kept before. */
  analysis: FeaAnalysis;
  created: string;
  updated: string;
};

export type LaminateProject = {
  id: string;
  kind: "laminate";
  name: string;
  draft: LaminateDraft;
  created: string;
  updated: string;
};

/** A wing (ADR-0122): its description as a wing file states it, the name being the wing's own title. */
export type WingProject = {
  id: string;
  kind: "wing";
  name: string;
  wing: WingDescription;
  created: string;
  updated: string;
};

export type Project = CouponProject | LaminateProject | WingProject;

export type ProjectAction =
  | { type: "form"; form: StudioForm }
  | { type: "plate"; plate: PlateLists }
  | { type: "specimens"; specimens: TowSpecimenRow[] }
  | { type: "analysis"; analysis: FeaAnalysis }
  | { type: "rename"; name: string }
  | { type: "replace"; project: CouponProject };

type LaminateAction =
  | { type: "draft"; draft: LaminateDraft }
  | { type: "rename"; name: string }
  | { type: "replace"; project: LaminateProject };

type WingAction =
  | { type: "wing"; wing: WingDescription }
  | { type: "replace"; project: WingProject };

/** What `localStorage` offers; a test passes a Map-backed stand-in. */
export type StorageLike = { getItem(key: string): string | null; setItem(key: string, value: string): void };

function makeId(): string {
  const c = globalThis.crypto;
  if (c && typeof c.randomUUID === "function") return c.randomUUID();
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

/** A coupon project: an FEA project set up for a coupon test. */
export function newProject(form: StudioForm = blankForm(), now: string = new Date().toISOString(), id: string = makeId()): CouponProject {
  return { id, kind: "fea", name: "", form, plate: emptyPlate(), specimens: [], analysis: "coupon", created: now, updated: now };
}

/** An FEA project set up for nothing yet (ADR-0124): what the FEA tile starts; the chat or a pick sets it up. */
export function newFeaProject(now: string = new Date().toISOString(), id: string = makeId()): CouponProject {
  return { ...newProject(blankForm(), now, id), analysis: "none" };
}

export function newLaminateProject(draft: LaminateDraft = blankDraft(), now: string = new Date().toISOString(), id: string = makeId()): LaminateProject {
  return { id, kind: "laminate", name: "", draft, created: now, updated: now };
}

/** A wing's name is its own title, which the wing file carries (ADR-0122). */
const wingTitle = (wing: WingDescription): string => (typeof wing.title === "string" ? wing.title : "");

export function newWingProject(wing: WingDescription = EXAMPLE_WING, now: string = new Date().toISOString(), id: string = makeId()): WingProject {
  return { id, kind: "wing", name: wingTitle(wing), wing, created: now, updated: now };
}

const UNTITLED: Record<Project["kind"], string> = { fea: "Untitled coupon", laminate: "Untitled laminate", wing: "Untitled wing" };

export function projectTitle(project: Project): string {
  if (project.kind === "fea") return project.name.trim() || (project.analysis === "none" ? "Untitled FEA" : UNTITLED.fea);
  return project.name.trim() || UNTITLED[project.kind];
}

/** Rows a coupon starts with or the chat fills on its own: who runs it, when, and in which units. Anything else is the engineer's work. */
const NOT_WORK = new Set(["filled_by", "date", "units"]);

/** Whether a project holds work of the engineer's (ADR-0124): a row changed from where a blank one starts, a plate's support or load, a
 * tow's specimen, a laminate's material, layup, thickness or loads, or a wing changed from the example it starts as (ADR-0122). A switch
 * to another section asks first only when it does. */
export function hasWork(project: Project): boolean {
  if (project.kind === "wing") return JSON.stringify(project.wing) !== JSON.stringify(EXAMPLE_WING);
  if (project.kind === "laminate") {
    const d = project.draft;
    return Boolean(d.material || d.layup || d.thickness || d.loads);
  }
  if (project.plate.supports.length || project.plate.loads.length || project.specimens.length) return true;
  const blank = blankForm(project.form.units || undefined);
  return Object.entries(project.form).some(([key, value]) => !NOT_WORK.has(key) && (value ?? "").trim() !== (blank[key] ?? "").trim());
}

export function reduce(project: CouponProject, action: ProjectAction, now: string = new Date().toISOString()): CouponProject {
  switch (action.type) {
    case "form": return { ...project, form: action.form, updated: now };
    case "plate": return { ...project, plate: action.plate, updated: now };
    case "specimens": return { ...project, specimens: action.specimens, updated: now };
    case "analysis": return { ...project, analysis: action.analysis, updated: now };
    case "rename": return { ...project, name: action.name, updated: now };
    case "replace": return action.project;
  }
}

export function reduceLaminate(project: LaminateProject, action: LaminateAction, now: string = new Date().toISOString()): LaminateProject {
  switch (action.type) {
    case "draft": return { ...project, draft: action.draft, updated: now };
    case "rename": return { ...project, name: action.name, updated: now };
    case "replace": return action.project;
  }
}

/** A changed wing keeps its name in step with its title, so the list of projects and the wing file say the same. */
export function reduceWing(project: WingProject, action: WingAction, now: string = new Date().toISOString()): WingProject {
  switch (action.type) {
    case "wing": return { ...project, wing: action.wing, name: wingTitle(action.wing), updated: now };
    case "replace": return action.project;
  }
}

function hasShape(value: unknown): value is Record<string, unknown> {
  if (!value || typeof value !== "object") return false;
  const p = value as Record<string, unknown>;
  return typeof p.id === "string" && typeof p.name === "string" && typeof p.created === "string" && typeof p.updated === "string";
}

function isCouponProject(value: unknown): value is CouponProject {
  return hasShape(value) && value.kind === "fea" && typeof value.form === "object" && value.form !== null && typeof value.plate === "object" && value.plate !== null;
}

function isLaminateProject(value: unknown): value is LaminateProject {
  return hasShape(value) && value.kind === "laminate" && typeof value.draft === "object" && value.draft !== null;
}

const isDescription = (value: unknown): value is WingDescription => Boolean(value) && typeof value === "object" && !Array.isArray(value);

function isWingProject(value: unknown): value is WingProject {
  return hasShape(value) && value.kind === "wing" && isDescription(value.wing);
}

/** A tow record's specimens as kept: each an object of text cells; anything else is dropped (a project kept before the tow test has none). */
function specimenRows(value: unknown): TowSpecimenRow[] {
  if (!Array.isArray(value)) return [];
  return value.filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === "object" && !Array.isArray(row))
    .map((row) => Object.fromEntries(Object.entries(row).filter(([, v]) => typeof v === "string")) as TowSpecimenRow);
}

/** The kind of work an FEA project kept or read back is set up for: "none" as written, a coupon otherwise, as every project kept before
 * there were kinds is one (ADR-0124). */
const analysisOf = (value: unknown): FeaAnalysis => (value === "none" ? "none" : "coupon");

/** A kept project with the lists and the draft's rows a newer page expects filled in. */
function whole(project: Project): Project {
  if (project.kind === "fea") {
    return { ...project, plate: { supports: project.plate.supports ?? [], loads: project.plate.loads ?? [], regions: project.plate.regions ?? [] },
      specimens: specimenRows(project.specimens), analysis: analysisOf(project.analysis) };
  }
  if (project.kind === "wing") return project;
  return { ...project, draft: { ...blankDraft(), ...project.draft } };
}

/** An email as an account's name: trimmed and lower-cased, as Access may hand back the case it was typed in. */
const accountName = (email: string | null | undefined): string => (email ?? "").trim().toLowerCase();

/** The account this browser last signed in as; "" for none (no sign-in checked, or never asked). */
export function accountOf(storage: StorageLike | null | undefined): string {
  try { return accountName(storage?.getItem(ACCOUNT_KEY)); } catch { return ""; }
}

/** Where an account's projects are kept in the browser: a key of its own; with no account, the key every project was kept under
 * before accounts (ADR-0159), so a site with no sign-in keeps its one list where it was. */
export const projectsKey = (account: string): string => (account ? `${PROJECTS_KEY}:${account}` : PROJECTS_KEY);

/** Notes the account the API named (`GET /v1/me`); true when it is not the one this browser last signed in as, so a page drawn with the
 * other account's projects is drawn again. A browser that has noted none and is told none has not changed. The list kept with no
 * account is never handed to an account: whose projects they were cannot be told (ADR-0159). */
export function noteAccount(storage: StorageLike | null | undefined, email: string | null | undefined): boolean {
  const now = accountName(email);
  if (now === accountOf(storage)) return false;
  try { storage?.setItem(ACCOUNT_KEY, now); } catch { return false; } // blocked storage: there is no browser list to keep apart
  return true;
}

/** The projects the browser keeps for the account it signed in as, every kind, newest first; nothing when storage is blocked, empty or
 * holds something else. */
export function readProjects(storage: StorageLike | null | undefined): Project[] {
  try {
    const raw = storage?.getItem(projectsKey(accountOf(storage)));
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((p): p is Project => isCouponProject(p) || isLaminateProject(p) || isWingProject(p)).map(whole);
  } catch {
    return [];
  }
}

export const couponProjects = (list: Project[]): CouponProject[] => list.filter((p): p is CouponProject => p.kind === "fea");
export const laminateProjects = (list: Project[]): LaminateProject[] => list.filter((p): p is LaminateProject => p.kind === "laminate");
export const wingProjects = (list: Project[]): WingProject[] => list.filter((p): p is WingProject => p.kind === "wing");

export function writeProjects(list: Project[], storage: StorageLike | null | undefined): boolean {
  try {
    storage?.setItem(projectsKey(accountOf(storage)), JSON.stringify(list.slice(0, KEPT)));
    return true;
  } catch {
    return false; // a private window or blocked storage: the project lives in the page only
  }
}

/** The list with this project first, replacing the one with its id, at most KEPT long. */
export function upsert(list: Project[], project: Project): Project[] {
  return [project, ...list.filter((p) => p.id !== project.id)].slice(0, KEPT);
}

/** The browser's list with `project`, the copy a page drew, opened and put first: the copy the browser holds where it is not the one the
 * page drew, else `project`. The browser's list is the drawn list as the page stored it, so a copy that differs was written since (a CAD
 * file's sizes applied after the engineer left its page for the projects page, ADR-0147 amendment 1), and opening the row never puts the
 * drawn copy back, to be sent over the server's when the project opens. No stamps are compared: this browser stamps its copies by its
 * clock and the server by its own (the fifth review: with this browser 30 s ahead, the drawn copy, stamped here, was taken as the later). */
export function opening(list: Project[], project: Project): Project[] {
  const held = list.find((p) => p.id === project.id);
  return upsert(list, held && (held.updated !== project.updated || !sameCopy(held, project)) ? held : project);
}

/** A value as JSON with each object's keys in one order: the service's database keeps a project's rows in an order of its own. */
const ordered = (value: unknown): string => JSON.stringify(value, (_key, inner: unknown) => (inner && typeof inner === "object" && !Array.isArray(inner)
  ? Object.fromEntries(Object.entries(inner).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))) : inner));

/** Whether two copies of a project are one copy: the same project, as the service would be sent it (`uploadOf`: its name and its
 * setup), whenever each was stamped. The service's own copy of it, put in this browser by the projects list, is the same copy as the one
 * sent; a copy renamed or with any row changed is another (ADR-0147 amendment 1, `followInBrowser`). */
export const sameCopy = (a: Project, b: Project): boolean => a.id === b.id && a.kind === b.kind && ordered(uploadOf(a)) === ordered(uploadOf(b));

/** The project a page has open now (`useOpenNow`), for a request that answers after later draws (a CAD file's sizes applied, ADR-0147
 * amendment 1): the project as it stands, and how many times its units and its test have changed while the page was open, so that a
 * change there and back is still a change. */
export type OpenNow = { project: CouponProject; units: number; test: number };

// ------------------------------------------------------------------------------------- the server's copy (ADR-0062, part 6)

export const isUuid = (id: string): boolean => /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id);

/** The project as the API keeps it: the page's own object under `content`, with the form version and the unit system it was stated in. */
export function uploadOf(project: Project): ProjectUpload {
  if (project.kind === "fea") {
    const content = { form: project.form, plate: project.plate, ...(project.specimens.length ? { specimens: project.specimens } : {}), // a tow's specimens (ADR-0074)
      ...(project.analysis === "none" ? { analysis: "none" } : {}) }; // not set up yet (ADR-0124); a coupon says nothing, as before
    return { kind: "fea", name: project.name, content, form_version: FORM_VERSION, units: project.form.units?.trim() || null };
  }
  if (project.kind === "wing") {
    const units = typeof project.wing.units === "string" ? project.wing.units : null;
    return { kind: "wing", name: project.name, content: { wing: project.wing }, form_version: null, units };
  }
  return { kind: "laminate", name: project.name, content: { draft: project.draft }, form_version: null, units: project.draft.system || null };
}

const stamp = (iso: string): string => { const t = Date.parse(iso); return Number.isNaN(t) ? iso : new Date(t).toISOString(); };

/** A project read back from the API, or null when its content is not what this page writes. */
export function projectOfRecord(record: ProjectRecord): Project | null {
  const content = record.content;
  const base = { id: record.id, name: record.name, created: stamp(record.created_at), updated: stamp(record.updated_at) };
  if (record.kind === "fea") {
    const form = content.form, plate = content.plate as Partial<PlateLists> | undefined;
    if (!form || typeof form !== "object" || Array.isArray(form)) return null;
    const rows = Object.fromEntries(Object.entries(form as Record<string, unknown>).filter(([, v]) => typeof v === "string")) as StudioForm;
    return { ...base, kind: "fea", form: rows, plate: { supports: plate?.supports ?? [], loads: plate?.loads ?? [], regions: plate?.regions ?? [] },
      specimens: specimenRows(content.specimens), analysis: analysisOf(content.analysis) };
  }
  if (record.kind === "wing") return isDescription(content.wing) ? { ...base, kind: "wing", wing: content.wing } : null;
  const draft = content.draft;
  if (!draft || typeof draft !== "object" || Array.isArray(draft)) return null;
  return { ...base, kind: "laminate", draft: { ...blankDraft(), ...(draft as Partial<LaminateDraft>) } };
}

/** This browser's projects and the server's as one list: by id, the later change wins; the last changed first; at most KEPT. */
export function mergeProjects(local: Project[], remote: Project[]): Project[] {
  const byId = new Map<string, Project>();
  for (const project of [...local, ...remote]) {
    const kept = byId.get(project.id);
    if (!kept || Date.parse(project.updated) > Date.parse(kept.updated)) byId.set(project.id, project);
  }
  return [...byId.values()].sort((a, b) => Date.parse(b.updated) - Date.parse(a.updated)).slice(0, KEPT);
}

/** The server's list (`remote`) merged into this browser's as storage holds it when the server answers, and stored (the projects page).
 * Merging the copy read as the page was drawn wrote it back over any copy changed since: the fourth review's CAD file's sizes, applied
 * after the page was drawn and before the list answered, were put back to the copy from before and sent over the server's. */
export function mergedNow(store: StorageLike | null | undefined, remote: Project[]): Project[] {
  const merged = mergeProjects(readProjects(store), remote);
  writeProjects(merged, store);
  return merged;
}
