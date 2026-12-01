/** Apply for a flat panel read from a CAD file (ADR-0147): the requests that make the file's changes on the kept project, in order, and
 * what stops them. It is apart from the page so that it can be played without one: what is sent, and what a project opened or a row
 * edited between two requests comes to. */
import { setupKey } from "./model-versions";
import { isUuid, projectOfRecord, readProjects, sameCopy, uploadOf, writeProjects, type CouponProject, type OpenNow, type StorageLike } from "./project-store";
import { applyProjectChanges, noPlanner, previewProjectChanges, putProject, StudioError, type StepRead } from "./studio-api";
import { changedRows, sameLines, STEP_WHY } from "./step-file";

/** What became of Apply. `applied`: the service made the changes on the kept project and kept the version; `project` is the project as
 * it now stands there. `local`: the service keeps no project, so `rows` are set in this browser. `stale`: the setup is no longer the
 * one the file was read for, or the service's preview no longer says what was shown; nothing was applied. `moved`: another project
 * was opened while Apply was under way, and nothing of this one is written into it; `kept` is this project as the service holds it
 * when the changes were made there before the other was opened, else null and nothing was applied. `problem`: the words to show. */
export type StepApplied =
  | { state: "applied"; project: CouponProject }
  | { state: "local"; rows: Record<string, string> }
  | { state: "stale" }
  | { state: "moved"; kept: CouponProject | null }
  | { state: "problem"; words: string };

/** What Apply was made on: the project, the setup the file was read for, and how many times the page's units and test had changed as
 * it started (`OpenNow`). */
export type ApplyMade = { project: string; key: string; units: number; test: number };

/** What the page shows now, for Apply's `open()`: "same", "edited" or "other" for the project and setup Apply was `made` on. `now` is the
 * project the page has open (`useOpenNow`, the project provider's, whatever control asked), or null once the page is gone: the page
 * then shows no project of its own, and the answer is "other". The setup changed, or the units or the test changed even there and
 * back, is "edited". The third review: the control kept answering "same" after it was gone. The fourth review: the control, drawn only
 * on a plate, answered "other" once the test was changed and it was gone, though the project stayed open; a units switch there and back
 * was no change. */
export function shownNow(now: OpenNow | null, made: ApplyMade): "same" | "edited" | "other" {
  if (!now || now.project.id !== made.project) return "other";
  return now.units !== made.units || now.test !== made.test || setupKey(now.project.form, now.project.plate) !== made.key ? "edited" : "same";
}

/** Which of the units and the test changed since Apply started, even there and back; the test first, since a page of another test does
 * not hold the plate's rows at all. */
export const switchedSince = (now: OpenNow | null, made: ApplyMade): "units" | "test" | undefined =>
  !now ? undefined : now.test !== made.test ? "test" : now.units !== made.units ? "units" : undefined;

/** This browser's copy of a project the service changed while another project, or no page, was open (`moved` with `kept`): put in its
 * place, so that the copy the page sends to the service when the project is opened again (`useProjectSync`) is the service's own and
 * never one from before the change. Only over `from`, the copy Apply started from: a copy changed since (an edit made before the
 * page was left, or in another tab) is newer than the service's answer and stays (the fourth review: the answer was written over the
 * engineer's newer change). A project this browser does not hold is not added; false when nothing was written. */
export function followInBrowser(kept: CouponProject, from: CouponProject, store: StorageLike | null | undefined): boolean {
  const list = readProjects(store);
  const held = list.find((p) => p.id === kept.id);
  if (!held || !sameCopy(held, from)) return false;
  return writeProjects(list.map((p) => (p.id === kept.id ? kept : p)), store);
}

/** Apply, for the project the file was read for. Where the service keeps the project: it is saved, the changes previewed there, and
 * applied on that preview's digest by the engineer with `STEP_WHY`; the file's name is no part of any request. `open()` says what the
 * page shows now, asked before every request and once more when the last has answered: "same" (this project, this setup), "edited"
 * (this project, another setup) or "other" (another project). An edit or another project before the changes are made applies
 * nothing; another project after they were made leaves that project alone. */
export async function applyStepRead(apiBaseUrl: string, project: CouponProject, read: StepRead, open: () => "same" | "edited" | "other"): Promise<StepApplied> {
  const stopped = (): StepApplied | null => {
    const now = open();
    return now === "same" ? null : now === "edited" ? { state: "stale" } : { state: "moved", kept: null };
  };
  let halt = stopped();
  if (halt) return halt;
  if (isUuid(project.id)) {
    try {
      await putProject(apiBaseUrl, project.id, uploadOf(project));
      if ((halt = stopped())) return halt;
      const preview = await previewProjectChanges(apiBaseUrl, project.id, read.changes);
      if (!preview.ok || !sameLines(preview.done, read.done)) return { state: "stale" };
      if ((halt = stopped())) return halt;
      const record = projectOfRecord(await applyProjectChanges(apiBaseUrl, project.id, read.changes, preview.digest, STEP_WHY));
      if (record && record.kind === "fea") return open() === "other" ? { state: "moved", kept: record } : { state: "applied", project: record };
    } catch (error) {
      if (error instanceof StudioError && error.status === 409) return { state: "stale" };
      if (!noPlanner(error)) return { state: "problem", words: error instanceof StudioError ? error.message : "The sizes could not be applied. Try again." };
      // no project is kept on the service here: the rows are set in this browser, below
    }
    if ((halt = stopped())) return halt;
  }
  return { state: "local", rows: changedRows(read.changes) };
}

/** The rows the page shows once the change is made on the service (`applied`): the project's as the service holds it, with each row the
 * engineer edited while the change was being made laid over it as typed. Before the second review the service's rows were put in whole,
 * and a value typed while Apply ran vanished without a word. `before` is the rows Apply started from, `now` the rows on the page when
 * the answer came; `kept` names the rows edited meanwhile, so the page can say they keep what was typed. When the units or the test
 * changed meanwhile, `switched` (`switchedSince`, which sees a change there and back) or between `before` and `now`, the file's sizes
 * are in the units, and for the test, it was read for, and nothing is converted (`switchUnits`): nothing of the service's answer is
 * laid over the rows, which stay as they are on the page (`stale` says which changed), and the file is read again. The third review:
 * the units switched while the last request ran gave a plate of the file's millimetres in inches; the fourth, switched there and back,
 * laid the rows the switch blanked over the file's sizes as typed. */
export function rowsAfterApply<T extends Record<string, string>>(served: T, before: T, now: T, switched?: "units" | "test"): { rows: T; kept: string[]; stale?: "units" | "test" } {
  const changed = switched ?? (["units", "test"] as const).find((key) => (now[key] ?? "") !== (before[key] ?? ""));
  if (changed) return { rows: now, kept: [], stale: changed };
  const kept = Object.keys(now).filter((key) => now[key] !== before[key]);
  return { rows: { ...served, ...Object.fromEntries(kept.map((key) => [key, now[key]])) }, kept };
}
