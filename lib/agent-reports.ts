/** A project's report, written by the Report agent from the project's runs (ADR-0192): the API's answer read and checked, the three calls
 * the page makes, and the words the page puts around it. The API writes and keeps every report; the page shows one as it was kept and
 * never works it again. Every number, equation and the verdict in it was placed by the API's code from the project's runs. */
import { ACTOR, apiPath, StudioError, studioCall } from "./studio-api";

export const REPORT_KINDS = ["wing", "coupon", "plate"] as const;
export type ReportKind = (typeof REPORT_KINDS)[number];
export const SECTION_KEYS = ["problem", "method", "results", "checks", "limits"] as const;
export type SectionKey = (typeof SECTION_KEYS)[number];

/** A theory section the report's method rests on: how the report names it and its equations as its page prints them (TeX). */
export type ReportTheory = { id: string; cited: string; equations: string[] };
/** One row of a section's table: a fact of the record, its label, and its value and unit as the record prints them. */
export type ReportRow = { id: string; label: string; value: string; unit: string };
/** A section as the API keeps it: in the results, the verdict as the analysis gives it; in the limits, the record's limits as code states
 * them (`stated`), so no report leaves one out; the writer's words; the theory with its equations; its table. */
export type ReportSection = {
  key: SectionKey; heading: string; verdict: string[]; stated: string[]; paragraphs: string[]; theory: ReportTheory[]; rows: ReportRow[];
};

export type Report = {
  id: string;
  project: string;
  kind: ReportKind;
  title: string;
  writtenAt: string;
  sections: ReportSection[];
  /** `template` when code wrote the words from the record alone */
  writer: string;
  /** a model's words were set aside, and the template's stand */
  withheld: boolean;
};

export type ReportSummary = { id: string; title: string; writtenAt: string; writer: string; withheld: boolean };

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const isText = (v: unknown): v is string => typeof v === "string";
const texts = (v: unknown): string[] | null => (Array.isArray(v) && v.every(isText) ? v : null);
const unreadable = () => new StudioError("The report could not be read. Reload the page and try again.");

function readTheory(raw: unknown): ReportTheory {
  const equations = isObject(raw) ? texts(raw.equations) : null;
  if (!isObject(raw) || !isText(raw.id) || !isText(raw.cited) || !equations) throw unreadable();
  return { id: raw.id, cited: raw.cited, equations };
}

function readRow(raw: unknown): ReportRow {
  if (!isObject(raw) || !isText(raw.id) || !isText(raw.label) || !isText(raw.value) || !isText(raw.unit)) throw unreadable();
  return { id: raw.id, label: raw.label, value: raw.value, unit: raw.unit };
}

function readSection(raw: unknown): ReportSection {
  if (!isObject(raw) || !(SECTION_KEYS as readonly unknown[]).includes(raw.key) || !isText(raw.heading)) throw unreadable();
  const verdict = texts(raw.verdict), paragraphs = texts(raw.paragraphs), stated = raw.stated === undefined ? [] : texts(raw.stated);
  if (!verdict || !stated || !paragraphs || !Array.isArray(raw.theory) || !Array.isArray(raw.rows)) throw unreadable();
  return {
    key: raw.key as SectionKey, heading: raw.heading, verdict, stated, paragraphs, theory: raw.theory.map(readTheory), rows: raw.rows.map(readRow),
  };
}

export function readReport(payload: unknown): Report {
  if (!isObject(payload) || !isText(payload.id) || !isText(payload.project) || !(REPORT_KINDS as readonly unknown[]).includes(payload.kind)
    || !isText(payload.title) || !isText(payload.written_at) || !Array.isArray(payload.sections) || !isText(payload.writer)) throw unreadable();
  return {
    id: payload.id, project: payload.project, kind: payload.kind as ReportKind, title: payload.title, writtenAt: payload.written_at,
    sections: payload.sections.map(readSection), writer: payload.writer, withheld: payload.withheld === true,
  };
}

export function readReportList(payload: unknown): ReportSummary[] {
  if (!Array.isArray(payload)) throw unreadable();
  return payload.map((raw) => {
    if (!isObject(raw) || !isText(raw.id) || !isText(raw.title) || !isText(raw.written_at) || !isText(raw.writer)) throw unreadable();
    return { id: raw.id, title: raw.title, writtenAt: raw.written_at, writer: raw.writer, withheld: raw.withheld === true };
  });
}

const reportsOf = (apiBase: string, project: string) => apiPath(apiBase, `/v1/projects/${encodeURIComponent(project)}/reports`);

/** A new report of the project as it stands, written by the Report agent (one call to the model, one more with the reasons). `ask` is
 * what the engineer asked of it in their words, if anything. A 422 says why none can be written yet ("Run the analysis, then ask for
 * the report"), in words the page shows. A 404 means reports are not written here (`noReports`). */
export async function writeReport(apiBase: string, project: string, ask: string | null = null, signal?: AbortSignal): Promise<Report> {
  return readReport(await studioCall(reportsOf(apiBase, project), { method: "POST", body: JSON.stringify(ask ? { ask } : {}), signal }, "writing the report"));
}

/** The project's reports, the newest first. */
export async function listReports(apiBase: string, project: string, signal?: AbortSignal): Promise<ReportSummary[]> {
  return readReportList(await studioCall(reportsOf(apiBase, project), { method: "GET", signal }, "the reports"));
}

/** One report of the project as it was written. */
export async function fetchReport(apiBase: string, project: string, report: string, signal?: AbortSignal): Promise<Report> {
  return readReport(await studioCall(`${reportsOf(apiBase, project)}/${encodeURIComponent(report)}`, { method: "GET", signal }, "reading the report"));
}

/** The report typeset as an engineering report (ADR-0192 amendment 5): the API lays out the report as it was kept and typesets it on the
 * server, so the paper and the file saved are one. A `StudioError` when it cannot (503: no typesetter there; the page prints instead). */
export async function fetchReportPdf(apiBase: string, project: string, report: string, signal?: AbortSignal): Promise<Blob> {
  const url = `${reportsOf(apiBase, project)}/${encodeURIComponent(report)}/pdf`;
  let response: Response;
  try {
    response = await fetch(url, { headers: { "X-Anisotropy-Actor": ACTOR }, credentials: "same-origin", cache: "no-store", signal });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new StudioError("The report's PDF could not be fetched. Print the report instead.");
  }
  const blob = response.ok ? await response.blob() : null;
  if (!blob || blob.type !== "application/pdf") throw new StudioError("The report's PDF could not be typeset. Print the report instead.", response.status);
  return blob;
}

/** True when an answer means no report is written here: the page shows no Report row. */
export const noReports = (error: unknown): boolean => error instanceof StudioError && (error.status === 404 || error.status === 503);

/** The event a report written or asked for elsewhere on the page sends (the stage card's "Open the report"): its id, and whether to
 * open it. The page's reports listen, read the list again and open it when asked. */
export const REPORT_EVENT = "ws:report";
export type ReportEventDetail = { id: string; open: boolean };
export function announceReport(id: string, open: boolean) {
  window.dispatchEvent(new CustomEvent<ReportEventDetail>(REPORT_EVENT, { detail: { id, open } }));
}

/** The line over the title, by the kind of project. */
export const reportEyebrow = (kind: ReportKind): string => ({ wing: "Wing analysis", coupon: "Coupon test", plate: "Plate analysis" })[kind];

/** The day the report was written, as a person reads it ("8 December 2026"); empty when the API's time cannot be read. */
export function writtenDay(at: string): string {
  const day = new Date(at);
  return Number.isNaN(day.getTime()) ? "" : day.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

/** Who wrote the report's words and from what, under its title. */
export function writtenLine(report: Report): string {
  const day = writtenDay(report.writtenAt);
  const who = report.writer === "template" ? "Written from this project's runs" : "Written by the Report agent from this project's runs";
  return day ? `${who} · ${day}` : who;
}

/** The PDF's file name the browser offers, from the report's title: letters, digits and dashes, then "-report". */
export function reportFileName(title: string): string {
  const stem = title.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
  return `${stem || "project"}-report`;
}

/** The value of a table row as printed: the record's value and its unit, when it has one. */
export const rowValue = (row: ReportRow): string => (row.unit ? `${row.value} ${row.unit}` : row.value);
