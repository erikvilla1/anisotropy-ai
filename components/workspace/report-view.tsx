"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import katex from "katex";
// KaTeX's stylesheet loads with the components that typeset, not on every page from the root layout (as math-formula.tsx)
import "katex/dist/katex.min.css";
import { fetchReportPdf, reportEyebrow, reportFileName, rowValue, writtenLine, type Report } from "@/lib/agent-reports";
import { useReports } from "./report-row";

/** One equation of a theory page, typeset. The TeX is the page's own, from the API; a formula KaTeX cannot read shows as its TeX. */
function Equation({ tex }: { tex: string }) {
  const html = useMemo(() => katex.renderToString(tex, { displayMode: true, output: "htmlAndMathml", throwOnError: false, strict: "ignore", trust: false }), [tex]);
  return <div className="agent-report-equation" dangerouslySetInnerHTML={{ __html: html }} />;
}

/** The report on paper: the kind of analysis, the title, who wrote it and when, and the five sections, each its words, in the results
 * the verdict as the analysis gives it, in the limits the limits as code states them, the theory with its equations, and its table.
 * Every number in it is the record's. */
export function ReportPaper({ report }: { report: Report }) {
  return (
    <article className="agent-report" data-testid="agent-report" data-kind={report.kind} data-writer={report.writer}>
      <header className="agent-report-head">
        <p className="agent-report-eyebrow">{reportEyebrow(report.kind)}</p>
        <h1 data-testid="agent-report-title">{report.title}</h1>
        <p className="agent-report-meta">{writtenLine(report)}</p>
      </header>
      {report.sections.map((section, i) => (
        <section key={section.key} data-section={section.key} data-testid={`agent-report-${section.key}`}>
          <h2><span className="agent-report-n">{i + 1}</span>{section.heading}</h2>
          {section.verdict.length ? (
            <div className="agent-report-verdict" data-testid="agent-report-verdict">
              {section.verdict.map((line, j) => <p key={j}>{j === 0 ? <strong>{line}</strong> : line}</p>)}
            </div>
          ) : null}
          {section.stated.length ? (
            <ul className="agent-report-stated" data-testid="agent-report-stated">
              {section.stated.map((line, j) => <li key={j}>{line}</li>)}
            </ul>
          ) : null}
          {section.paragraphs.map((words, j) => <p key={j}>{words}</p>)}
          {section.theory.map((theory) => (
            <figure key={theory.id} className="agent-report-theory">
              <figcaption>{theory.cited}</figcaption>
              {theory.equations.map((tex, k) => <Equation key={k} tex={tex} />)}
            </figure>
          ))}
          {section.rows.length ? (
            <table className="agent-report-table">
              <tbody>
                {section.rows.map((row) => <tr key={row.id} data-row={row.id}><th scope="row">{row.label}</th><td>{rowValue(row)}</td></tr>)}
              </tbody>
            </table>
          ) : null}
        </section>
      ))}
    </article>
  );
}

/** The report's PDF as the API typesets it: its address on this page once it is here, "typesetting" while it is not, "unavailable" when
 * the API cannot typeset it (the page then shows the report as HTML and prints that). */
type Paper = { id: string; url: string } | "typesetting" | "unavailable";

/** The report open in the middle of the page, over the model and its card (the workspace proposal, mockup 3): the report typeset as an
 * engineering report by the API (ADR-0192 amendment 5), "Back to the model" and "Download PDF", which saves that same PDF under the
 * report's title. Until the PDF is here, and where the API cannot typeset it, the report shows as the page sets it and Download PDF
 * prints it through the browser's own print window. Esc goes back to the model. Nothing while no report is open. */
export function ReportView() {
  const reports = useReports();
  const report = reports?.shown ?? null;
  const close = reports?.close;
  const apiBaseUrl = reports?.apiBaseUrl ?? "";
  const back = useRef<HTMLButtonElement>(null);
  const [paper, setPaper] = useState<Paper>("typesetting");

  useEffect(() => {
    if (!report) return;
    setPaper("typesetting");
    const controller = new AbortController();
    let url = "";
    fetchReportPdf(apiBaseUrl, report.project, report.id, controller.signal).then((blob) => {
      url = URL.createObjectURL(blob);
      setPaper({ id: report.id, url });
    }).catch(() => { if (!controller.signal.aborted) setPaper("unavailable"); });
    return () => { controller.abort("closed"); if (url) URL.revokeObjectURL(url); };
  }, [report, apiBaseUrl]);

  useEffect(() => {
    if (!report) return;
    back.current?.focus();
    let before = "";
    const naming = () => { before = document.title; document.title = reportFileName(report.title); };
    const restoring = () => { if (before) document.title = before; before = ""; };
    // first of the page's keys, so Esc goes back to the model before it closes the tree
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault();
      close?.();
    };
    window.addEventListener("beforeprint", naming);
    window.addEventListener("afterprint", restoring);
    window.addEventListener("keydown", onKey, true);
    return () => {
      window.removeEventListener("beforeprint", naming);
      window.removeEventListener("afterprint", restoring);
      window.removeEventListener("keydown", onKey, true);
    };
  }, [report, close]);

  if (!report || !close) return null;
  const typeset = typeof paper === "object" && paper.id === report.id ? paper : null;
  return (
    <section className="cv-report" aria-label="Report" data-testid="report-view" data-paper={typeset ? "pdf" : paper === "unavailable" ? "html" : "typesetting"}>
      <div className="cv-report-bar">
        <h2>Report</h2>
        {!typeset && paper === "typesetting" ? <span className="cv-report-note" data-testid="report-typesetting">Typesetting the PDF…</span> : null}
        <button ref={back} type="button" className="studio-button" onClick={close} data-testid="report-back">Back to the model</button>
        {typeset ? (
          <a className="studio-button studio-button-primary" href={typeset.url} download={`${reportFileName(report.title)}.pdf`} data-testid="report-download">
            Download PDF</a>
        ) : (
          <button type="button" className="studio-button studio-button-primary" onClick={() => window.print()} data-testid="report-print"
            title="Opens the print window: choose Save as PDF as the printer">Download PDF</button>
        )}
      </div>
      {typeset ? (
        <iframe className="cv-report-pdf" src={`${typeset.url}#navpanes=0&view=FitH`} title={`${report.title}: report`} data-testid="report-pdf" />
      ) : (
        <div className="cv-report-scroll"><ReportPaper report={report} /></div>
      )}
    </section>
  );
}
