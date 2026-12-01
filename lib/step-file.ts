/** A flat panel read from a CAD file (STEP) into a plate's size rows (ADR-0147): the words of the control in the Geometry step, the
 * preview of what the file would change, and what a refusal says. Every size here is the fea package's, as the service answered it
 * (`StepRead`), or the plate's own row as typed: nothing is computed on the page. */
import type { PlanChange, StepRead } from "./studio-api";
import { checkText, customerText } from "./studio-copy";
import { fieldByKey, labelFor, PLATE_TEST, unitsOf, type StudioForm } from "./studio-form";

export const STEP_ACCEPT = ".step,.stp";
export const STEP_CONTROL = "Read from a CAD file (STEP)";
export const STEP_HINT = "A flat panel, alone in its file, with no hole or one round hole at its centre. Its length, width and hole are read, "
  + "and nothing changes until you apply them. The file is not stored.";
export const NOT_A_STEP_NAME = "Choose a STEP file: its name ends in .step or .stp.";
export const STEP_STALE = "The model changed since the file was read, so nothing was applied. Read the file again.";
export const STEP_MOVED = "Another project was opened before the sizes were applied, so nothing was changed. Open the plate the file was read for, and read the file again.";
export const STEP_MOVED_APPLIED = "The sizes were applied to the plate the file was read for. Another project is open now, and nothing was changed in it.";
export const STEP_NOT_READ = "This file could not be read into the plate.";
/** Said after Apply when the units or the test changed while it ran (`rowsAfterApply`): the file's sizes are not kept. */
export const stepChangedWords = (changed: "units" | "test"): string =>
  `The ${changed} changed while the file's sizes were being applied, so they are not kept here: read the file again.`;
/** Said after Apply when rows were edited while it ran (`rowsAfterApply`): those rows keep what was typed, laid over the file's sizes. */
export function stepKeptWords(kept: string[], form: StudioForm): string {
  const units = unitsOf(form);
  const names = kept.map((key) => (fieldByKey[key] ? labelFor(fieldByKey[key], units) : key));
  const listed = names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}` : names[0] ?? "";
  return `${listed} ${names.length > 1 ? "were" : "was"} edited while the sizes were applied, and ${names.length > 1 ? "keep" : "keeps"} what you typed.`;
}
/** The rows a file sets, in the order the Geometry step shows them. The thickness is never one: a plate's thickness is its layup's. */
export const STEP_ROWS = ["length", "width", "hole_diameter"] as const;

export const isStepName = (name: string): boolean => /\.(step|stp)$/i.test(name.trim());

/** Why the next version was made (ADR-0113), in the history's words. The words are fixed: the file's name is the engineer's own, is
 * shown on the page while its preview is there, and goes nowhere else: not to the service and not into a version, which is kept in the
 * browser's storage and on the server (ADR-0147). */
export const STEP_WHY = "Read from a CAD file";

/** Whether the control is on the page: in a plate's Geometry step, where the page reaches a service to read the file. The page draws
 * the control by this and the chat points to it by this (`lib/chat-route.ts`), so the chat never names a control that is not there. */
export const stepControlShown = (form: StudioForm, api: boolean): boolean => form.test === PLATE_TEST && api;

export type StepRow = { key: string; label: string; before: string; after: string; changes: boolean };

const shown = (value: string | null | undefined): string => (value ?? "").trim() || "blank";

/** The size rows as the preview shows them: each row's label in the plate's units, what it holds now, what the file would set, and
 * whether that is a change. A panel with no hole leaves the hole's row blank. */
export function stepRows(read: StepRead, form: StudioForm): StepRow[] {
  if (!read.found) return [];
  const units = read.units ?? unitsOf(form);
  const found: Record<string, string | null> = { length: read.found.length, width: read.found.width, hole_diameter: read.found.hole_diameter };
  return STEP_ROWS.map((key) => ({
    key, label: fieldByKey[key] ? labelFor(fieldByKey[key], units) : key, before: shown(form[key]), after: shown(found[key]),
    changes: read.changes.some((change) => change.key === key),
  }));
}

/** What the file holds, in one sentence, in the plate's units. */
export function stepHolds(read: StepRead): string {
  if (!read.found) return "";
  const unit = read.unit ?? "";
  const hole = read.found.hole_diameter ? `with one round hole of ${read.found.hole_diameter} ${unit} at its centre` : "with no hole";
  return `A flat panel ${read.found.length} by ${read.found.width} ${unit}, ${read.found.thickness} ${unit} thick, ${hole}.`;
}

/** The file's thickness beside the layup's, the difference in plain words, and that it is not changed. */
export function stepThickness(read: StepRead): string {
  if (!read.found) return "";
  const unit = read.unit ?? "";
  const not = "The thickness is not changed: a plate's thickness is the sum of its plies, set under Layup.";
  if (!read.layup) return `The file is ${read.found.thickness} ${unit} thick. The plate's thickness comes from its layup, which is not set yet, so the two are not compared. ${not}`;
  const plies = `${read.layup.plies} ${read.layup.plies === 1 ? "ply" : "plies"}`;
  if (read.layup.file_is === "the same") return `The file is ${read.found.thickness} ${unit} thick, the same as the layup (${plies}).`;
  return `The file is ${read.found.thickness} ${unit} thick and the layup is ${read.layup.thickness} ${unit} (${plies}): the file is `
    + `${read.layup.difference} ${unit} ${read.layup.file_is}. ${not}`;
}

/** Which side became the length, and the unit the file states. */
export function stepNotes(read: StepRead): string[] {
  const notes: string[] = [];
  if (read.length_from === "axes") notes.push("The length is the panel's side along y in the file and the width its side along x, as a plate is drawn here, whichever of the two is longer.");
  if (read.length_from === "longer") notes.push("The panel is turned in the file, so its longer side is taken as the length and its shorter side as the width.");
  if (read.file_unit) notes.push(`The file states its sizes in ${read.file_unit}${read.unit ? `; they are shown here in ${read.unit}, the plate's unit` : ""}.`);
  return notes;
}

/** What the plate's own check would then stop at on a row the file does not set, so the engineer knows before applying. */
export function stepThen(read: StepRead): string | null {
  return read.then ? `With these sizes the setup check would stop at: ${checkText({ state: "fail", ...read.then })}` : null;
}

/** A refusal as the page shows it: what the file holds, and the check's own words when the check refused the sizes. Words not fit to
 * show are replaced by the plain thing. */
export function stepRefusal(read: StepRead): { words: string; check: string | null } {
  return { words: customerText(read.problem) ?? STEP_NOT_READ, check: read.check ? checkText(read.check) : null };
}

/** The rows the changes set, by key: what is applied in this browser where no project is kept on the server. */
export function changedRows(changes: PlanChange[]): Record<string, string> {
  return Object.fromEntries(changes.flatMap((change) => (change.action === "row" && typeof change.key === "string" && typeof change.value === "string"
    && (STEP_ROWS as readonly string[]).includes(change.key) ? [[change.key, change.value]] : [])));
}

export const sameLines = (a: string[], b: string[]): boolean => a.length === b.length && a.every((line, i) => line === b[i]);

/** What a screen reader is told when a file's preview appears: the file's name, what it holds, and that nothing has changed yet. */
export function stepAnnounced(name: string, read: StepRead): string {
  if (read.state !== "read") return "";
  return `${name} was read. ${stepHolds(read)} ${read.changes.length ? "Nothing changes until you apply it." : "The plate already has these sizes."}`;
}
