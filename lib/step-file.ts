/** A flat panel read from a CAD file (STEP) into a plate's size rows (ADR-0147): the words of the control in the Geometry step, the
 * preview of what the file would change, and what a refusal says. Every size here is the fea package's, as the service answered it
 * (`StepRead`), or the plate's own row as typed: nothing is computed on the page. */
import type { PlanChange, StepRead } from "./studio-api";
import { checkText, customerText } from "./studio-copy";
import { fieldByKey, labelFor, unitsOf, type StudioForm } from "./studio-form";

export const STEP_ACCEPT = ".step,.stp";
export const STEP_CONTROL = "Read from a CAD file (STEP)";
export const STEP_HINT = "A flat panel, alone in its file, with no hole or one round hole at its centre. Its length, width and hole are read, "
  + "and nothing changes until you apply them. The file is not stored.";
export const NOT_A_STEP_NAME = "Choose a STEP file: its name ends in .step or .stp.";
export const STEP_STALE = "The model changed since the file was read, so nothing was applied. Read the file again.";
export const STEP_NOT_READ = "This file could not be read into the plate.";
/** The rows a file sets, in the order the Geometry step shows them. The thickness is never one: a plate's thickness is its layup's. */
export const STEP_ROWS = ["length", "width", "hole_diameter"] as const;

export const isStepName = (name: string): boolean => /\.(step|stp)$/i.test(name.trim());

/** Why the next version was made (ADR-0113), in the history's words; the file's name is the engineer's own and stays with their project. */
export const stepWhy = (name: string): string => `Read from ${name.trim().slice(0, 200) || "a CAD file"}`;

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
  if (read.length_from === "axes") notes.push("The panel lies in the file as a plate is drawn here, so its side along y is the length and its side along x the width.");
  if (read.length_from === "longer") notes.push("The panel is turned in the file, so its longer side is read as the length.");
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
