"use client";

import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { reportFileName } from "@/lib/agent-reports";
import { keepUnits } from "@/lib/number-format";
import { partReport, runsWords, tablesOf, type PartReport, type SaidByRuns } from "@/lib/part-report";
import { shown } from "@/lib/wing";
import { DamageTable, PatchSection } from "./part-damage";
import { usePart } from "./part-context";

/** The report of a damaged part (ADR-0237 amendment 4), open in the middle of the page as a project's report is (ADR-0192): the last solved
 * run and every run before it, each number with the run it is read from. The browser's own print saves it as a PDF. */

type Opened = { report: PartReport | null; open: boolean; setOpen: (open: boolean) => void };
const Context = createContext<Opened | null>(null);

export function PartReportProvider({ children }: { children: ReactNode }) {
  const { runs, setup, modelDesign, sources, map, file } = usePart();
  const [open, setOpen] = useState(false);
  const report = useMemo(() => partReport({ runs, setup, sizes: modelDesign?.sizes ?? null, sources, map, file: file?.name ?? null }), [runs, setup, modelDesign, sources, map, file]);
  const value = useMemo(() => ({ report, open: open && report !== null, setOpen }), [report, open]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

/** The button that opens the report; nothing while no run of the damage is solved. */
export function PartReportButton() {
  const opened = useContext(Context);
  return opened?.report ? <button type="button" className="studio-button" onClick={() => opened.setOpen(true)} data-testid="part-report-open">Report</button> : null;
}

const day = (at: string | Date, time = false): string => new Date(at).toLocaleString("en-US", { year: "numeric", month: "short", day: "numeric", ...(time ? { hour: "numeric", minute: "2-digit" } : {}) });

const Lines = ({ lines, every }: { lines: readonly SaidByRuns[]; every: number }) => (
  <ul>{lines.map((l) => <li key={l.text} data-runs={l.runs.join(" ")}>{keepUnits(l.text)}{every > 1 ? <span className="part-report-runs"> ({l.runs.length === every ? "every solved run" : runsWords(l.runs)})</span> : null}</li>)}</ul>
);

/** The report on paper. */
export function PartReportPaper({ report: r, printed }: { report: PartReport; printed: string }) {
  const { result, said: words, answer } = r, solved = r.columns.filter((c) => c.values).length;
  return (
    <article className="agent-report part-report" data-testid="part-report" data-run={r.run}>
      <header>
        <p className="agent-report-eyebrow">Damaged part, solved undamaged, damaged{result.patch ? " and with a step patch" : ""}</p>
        <h1>{r.title}</h1>
        <p className="agent-report-meta">{printed}. The results are of run {r.run}{r.runs.length > 1 ? `, the last one solved of ${r.runs.length} listed` : ""}.</p>
      </header>
      {r.stands.length ? <div className="studio-alert" role="status" data-testid="part-report-stands">{r.stands.map((line) => <p key={line}>{line}</p>)}</div> : null}
      {r.high ? <p className="studio-alert" role="status" data-testid="part-report-high">{keepUnits(r.high)}</p> : null}
      <section data-section="results">
        <h2><span className="agent-report-n">1</span>Results of run {r.run}</h2>
        <div className="agent-report-verdict">
          <p><strong>{keepUnits(answer.heading)}.</strong></p>
          {answer.patch ? <p>{keepUnits(answer.patch)}</p> : null}
          {answer.crack ? <p data-testid="part-report-crack">{keepUnits(answer.crack)}</p> : null}
          {answer.caution ? <p>{answer.caution}</p> : null}
          {r.estimate ? <p>{r.estimate}</p> : null}
        </div>
        <DamageTable result={result} said={words} />
        <p>The running load and the strain at the damage are those of the undamaged part at that place, taken to each load. They are not the peak beside the damage.</p>
        {r.near ? <p data-testid="part-report-near"><strong>Beside the supports.</strong> {r.near}</p> : null}
        <ul>{answer.first.map((f) => <li key={f.state}><strong>{f.state === "repaired" ? "With the patch" : f.state === "damaged" ? "Damaged" : "Undamaged"}:</strong> {keepUnits(f.line)}</li>)}</ul>
        {answer.notTheStrength ? <p>{answer.notTheStrength}</p> : null}
        {result.patch ? <PatchSection result={result} patch={result.patch} inches={words.inches} /> : null}
        {answer.sizes ? <p>{keepUnits(answer.sizes)}</p> : null}
        {r.hand ? <p>{r.hand}</p> : null}
      </section>
      <section data-section="setup">
        <h2><span className="agent-report-n">2</span>The part as run {r.run} solved it</h2>
        <table className="agent-report-table part-report-setup">
          <thead><tr><th scope="col">Of the setup</th><th scope="col">As solved</th><th scope="col">Set by</th></tr></thead>
          <tbody>{r.setup.map((row) => <tr key={row.id} data-row={row.id}><th scope="row">{row.name}</th><td>{keepUnits(row.is)}</td><td>{row.from ?? "Not recorded"}</td></tr>)}</tbody>
        </table>
      </section>
      <section data-section="runs">
        <h2><span className="agent-report-n">3</span>{r.runs.length > 1 ? "The runs side by side" : "The run"}</h2>
        {tablesOf(r.columns).map((columns) => (
          <table key={columns[0].n} className="agent-report-table part-report-columns" data-testid="part-report-columns">
            <thead><tr><th scope="col">Read from</th>{columns.map((c) => <th key={c.n} scope="col">Run {c.n}</th>)}</tr></thead>
            <tbody>{r.rows.map((row) => (
              <tr key={row.id} data-row={row.id}><th scope="row">{row.name}</th>{columns.map((c) => <td key={c.n} data-run={c.n}>{c.values ? keepUnits(c.values[row.id] ?? "–") : row.id === r.rows[0].id ? "Not solved" : "–"}</td>)}</tr>
            ))}</tbody>
          </table>
        ))}
        {r.dropped ? <p>{r.dropped === 1 ? "One earlier run is" : `${r.dropped} earlier runs are`} no longer kept with the part.</p> : null}
        <ol className="part-report-asked">{r.runs.map((run) => (
          <li key={run.n} data-run={run.n}><strong>Run {run.n}.</strong> {run.ask ? `Asked: “${run.ask}”` : "What was asked is not kept."}
            {run.says ? ` Not solved: ${run.says}` : ""}{run.high ? ` ${keepUnits(run.high)}` : ""}{run.notes.map((note) => ` ${keepUnits(note)}`)}</li>
        ))}</ol>
      </section>
      <section data-section="assumed">
        <h2><span className="agent-report-n">4</span>What was assumed</h2>
        {r.assumed.map((g) => <div key={g.id} data-group={g.id}><h3>{g.heading}</h3><Lines lines={g.lines} every={solved} /></div>)}
      </section>
      <section data-section="not-worked">
        <h2><span className="agent-report-n">5</span>Not worked here</h2>
        <Lines lines={r.notWorked} every={solved} />
      </section>
      <section data-section="record">
        <h2><span className="agent-report-n">6</span>Where the numbers come from</h2>
        <p>Every load, size and count is read from the solved answer of the run named with it. Nothing was worked out again for this report.</p>
        <table className="agent-report-table part-report-record">
          <thead><tr><th scope="col">Run</th><th scope="col">Asked for</th><th scope="col">Solved in</th><th scope="col">Mesh</th><th scope="col">Job id</th></tr></thead>
          <tbody>{r.runs.map((run) => (
            <tr key={run.n} data-run={run.n}><th scope="row">{run.n}</th><td>{run.at ? day(run.at, true) : "Not recorded"}</td><td>{run.seconds === null ? run.says ? "Not solved" : "Not recorded" : `${shown(run.seconds, 3)} s`}</td>
              <td>{run.elements ?? "–"}</td><td>{run.job}</td></tr>
          ))}</tbody>
        </table>
      </section>
    </article>
  );
}

/** The report open over the model and its card. Esc and "Back to the model" close it. */
export function PartReportView() {
  const opened = useContext(Context);
  const back = useRef<HTMLButtonElement>(null);
  const [printed, setPrinted] = useState("");
  const open = opened?.open === true, title = opened?.report?.title ?? "", setOpen = opened?.setOpen;
  useEffect(() => {
    if (!open || !setOpen) return;
    setPrinted(day(new Date()));
    back.current?.focus();
    let before = "";
    const naming = () => { before = document.title; document.title = reportFileName(title); };
    const restoring = () => { if (before) document.title = before; before = ""; };
    const onKey = (event: KeyboardEvent) => { // first of the page's keys, as the project's report takes it
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault();
      setOpen(false);
    };
    window.addEventListener("beforeprint", naming);
    window.addEventListener("afterprint", restoring);
    window.addEventListener("keydown", onKey, true);
    return () => {
      window.removeEventListener("beforeprint", naming);
      window.removeEventListener("afterprint", restoring);
      window.removeEventListener("keydown", onKey, true);
    };
  }, [open, title, setOpen]);
  if (!open || !opened?.report) return null;
  return (
    <section className="cv-report" aria-label="Report" data-testid="part-report-view">
      <div className="cv-report-bar">
        <h2>Report</h2>
        <button ref={back} type="button" className="studio-button" onClick={() => opened.setOpen(false)} data-testid="part-report-back">Back to the model</button>
        <button type="button" className="studio-button studio-button-primary" onClick={() => window.print()} data-testid="part-report-print" title="Opens the print window: choose Save as PDF as the printer">Download PDF</button>
      </div>
      <div className="cv-report-scroll"><PartReportPaper report={opened.report} printed={printed} /></div>
    </section>
  );
}
