"use client";

// The project's reports on the page (ADR-0192, slice 4d): what the page holds of them and the model tree's Report row. The report itself,
// typeset, is in report-view.tsx, which alone loads KaTeX and its stylesheet.

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Check } from "lucide-react";
import { fetchReport, listReports, REPORT_EVENT, writeReport, writtenDay, type Report, type ReportEventDetail } from "@/lib/agent-reports";
import { assistantInfo, StudioError } from "@/lib/studio-api";
import { StepPanel } from "./panels/step-panel";

/** The page's reports of its project (ADR-0192, slice 4d): whether reports are written here, the newest, the one open in the middle,
 * and the calls that write and open one. */
type Reports = {
  /** the API the reports come from, for the report's PDF */
  apiBaseUrl: string;
  latest: Report | null;
  shown: Report | null;
  working: boolean;
  problem: string;
  write: () => void;
  open: (id?: string) => void;
  close: () => void;
};

const ReportsContext = createContext<Reports | null>(null);

/** The project's reports while reports are written here, or null: the Report row and the report view show nothing then. */
export const useReports = (): Reports | null => useContext(ReportsContext);

const said = (error: unknown, otherwise: string) => (error instanceof StudioError ? error.message : otherwise);

/** Holds the reports of one project. `project` is the project's id when it is one the API can keep, null otherwise; `offered` says the
 * page has a model to report on; `keep` puts the project as it stands on the server, as the chat does before it plans, so the report is
 * written of the model on the page. Reports are written only where the API works requests as stages (the orchestrator's switch);
 * anywhere else this holds nothing and the page is as it was. */
export function ReportsProvider({ apiBaseUrl, project, offered = true, keep, children }: {
  apiBaseUrl: string; project: string | null; offered?: boolean; keep?: () => Promise<unknown>; children: ReactNode;
}) {
  const [on, setOn] = useState(false);
  const [latest, setLatest] = useState<Report | null>(null);
  const [shown, setShown] = useState<Report | null>(null);
  const [working, setWorking] = useState(false);
  const [problem, setProblem] = useState("");
  const current = useRef(project);
  current.current = project;
  const keeping = useRef(keep);
  keeping.current = keep;

  /** The newest report of the project, read again; null when it has none. */
  const reload = useCallback(async (signal?: AbortSignal): Promise<Report | null> => {
    if (!project) return null;
    const list = await listReports(apiBaseUrl, project, signal);
    const newest = list.length ? await fetchReport(apiBaseUrl, project, list[0].id, signal) : null;
    if (current.current === project) setLatest(newest);
    return newest;
  }, [apiBaseUrl, project]);

  useEffect(() => {
    setOn(false); setLatest(null); setShown(null); setProblem(""); setWorking(false);
    if (!apiBaseUrl || !project || !offered) return;
    const controller = new AbortController();
    assistantInfo(apiBaseUrl).then((info) => {
      if (controller.signal.aborted || info?.stages !== true) return;
      setOn(true);
      // a project the server does not hold yet has no reports (404): the row offers to write the first
      reload(controller.signal).catch(() => { /* no report shown until one is written */ });
    });
    return () => controller.abort("left");
  }, [apiBaseUrl, project, offered, reload]);

  const write = useCallback(() => {
    if (!project || working) return;
    setWorking(true);
    setProblem("");
    Promise.resolve(keeping.current?.()).then(() => writeReport(apiBaseUrl, project)).then((report) => {
      if (current.current !== project) return;
      setLatest(report);
      setShown(report);
    }).catch((error) => { if (current.current === project) setProblem(said(error, "The report could not be written. Try again.")); })
      .finally(() => { if (current.current === project) setWorking(false); });
  }, [apiBaseUrl, project, working]);

  const open = useCallback((id?: string) => {
    if (!project) return;
    if (!id || id === latest?.id) { if (latest) setShown(latest); return; }
    setProblem("");
    fetchReport(apiBaseUrl, project, id).then((report) => { if (current.current === project) setShown(report); })
      .catch((error) => { if (current.current === project) setProblem(said(error, "The report could not be read. Try again.")); });
  }, [apiBaseUrl, project, latest]);

  const close = useCallback(() => setShown(null), []);

  // a report written as a stage of a request (the stage card) is the project's newest: the row reads it, and opens it when asked
  useEffect(() => {
    if (!on || !project) return;
    const onReport = (event: Event) => {
      const { id, open: opening } = (event as CustomEvent<ReportEventDetail>).detail;
      reload().then((newest) => {
        if (!opening || current.current !== project) return;
        if (newest?.id === id) setShown(newest);
        else fetchReport(apiBaseUrl, project, id).then(setShown).catch((error) => setProblem(said(error, "The report could not be read. Try again.")));
      }).catch(() => { /* the row keeps the report it had */ });
    };
    window.addEventListener(REPORT_EVENT, onReport);
    return () => window.removeEventListener(REPORT_EVENT, onReport);
  }, [on, project, apiBaseUrl, reload]);

  const value = useMemo<Reports | null>(() => (on ? { apiBaseUrl, latest, shown, working, problem, write, open, close } : null),
    [on, apiBaseUrl, latest, shown, working, problem, write, open, close]);
  return <ReportsContext.Provider value={value}>{children}</ReportsContext.Provider>;
}

/** The Report row, the model tree's last step (the workspace proposal, "Yes, as proposed"): the newest report's sections ticked, that
 * every number is read from the project's runs, and the buttons that open it and write one. Nothing while reports are not written here. */
export function ReportPanel({ id, step }: { id: string; step?: number | null }) {
  const reports = useReports();
  if (!reports) return null;
  const { latest, working, problem, write, open } = reports;
  return (
    <StepPanel id={id} step={step} title="Report" note={working ? "writing…" : latest ? `${latest.sections.length} sections` : "not written"}>
      <div className="ws-report-row" data-testid="report-row" data-state={working ? "working" : latest ? "written" : "none"}>
        {latest ? (
          <>
            <ol className="ws-report-sections" data-testid="report-row-sections">
              {latest.sections.map((s, i) => (
                <li key={s.key}><span>{i + 1} {s.heading}</span><Check size={13} aria-label="written" /></li>
              ))}
            </ol>
            <p className="studio-hint">Every number is read from this project&apos;s runs.{writtenDay(latest.writtenAt) ? ` Written ${writtenDay(latest.writtenAt)}.` : ""}</p>
          </>
        ) : (
          <p className="studio-hint">The Report agent writes the problem, how it was analysed, the results, the checks and the limits. Every number is read from this project&apos;s runs.</p>
        )}
        <div className="studio-buttons">
          {latest ? <button type="button" className="studio-button studio-button-primary" onClick={() => open()} data-testid="report-open">Open the report</button> : null}
          <button type="button" className={latest ? "studio-button" : "studio-button studio-button-primary"} onClick={write} disabled={working} data-testid="report-write">
            {latest ? "Write it again" : "Write the report"}</button>
        </div>
        {working ? <p className="studio-status" role="status" data-testid="report-working">Writing the report from this project&apos;s runs…</p> : null}
        {problem ? <p className="studio-alert" role="alert" data-testid="report-problem">{problem}</p> : null}
      </div>
    </StepPanel>
  );
}

