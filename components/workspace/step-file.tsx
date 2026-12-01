"use client";

import { useEffect, useRef, useState } from "react";
import { Check, FileUp, X } from "lucide-react";
import { setupKey } from "@/lib/model-versions";
import { readStepFile, StudioError, type StepRead } from "@/lib/studio-api";
import { applyStepRead, followInBrowser, rowsAfterApply, shownNow } from "@/lib/step-apply";
import { isStepName, NOT_A_STEP_NAME, STEP_ACCEPT, STEP_CONTROL, STEP_HINT, STEP_MOVED, STEP_MOVED_APPLIED, STEP_STALE, STEP_WHY, stepAnnounced, stepChangedWords, stepHolds, stepKeptWords,
  stepNotes, stepRefusal, stepRows, stepThen, stepThickness } from "@/lib/step-file";
import { browserStorage, useProject } from "@/components/studio/project-context";

/** What the page shows now (`shownNow`), for a request that answers after a later draw: the project and setup as of the last draw, and
 * another project once the control is no longer on a page (the projects page opened, or the page left while Apply ran). */
export function useShownNow(project: string, key: string): (made: { project: string; key: string }) => "same" | "edited" | "other" {
  const page = useRef({ alive: true, project, key });
  page.current.project = project;
  page.current.key = key;
  useEffect(() => {
    const shown = page.current;
    shown.alive = true;
    return () => { shown.alive = false; };
  }, []);
  return (made) => shownNow(page.current, made);
}

/** A flat panel read from a CAD file (STEP) into the plate's size rows (ADR-0147), with the rows it sets in the Geometry step. The file
 * goes to the service, which reads it and does not keep it; what comes back is shown as a preview (each size row, what it holds now
 * and what the file would set, the file's thickness beside the layup's) and the setup changes only on Apply, by the typed changes every
 * other proposed change uses (ADR-0143), kept as a version by the engineer. A file that is not one flat rectangular panel with at most
 * one round hole at its centre is refused with what it holds, and nothing changes. The file's name is shown here while its preview
 * is, and goes nowhere else: no request carries it and no version names it. A preview is of one project's one setup: after an edit,
 * or with another project open, it is put away, and Apply stops between its requests when either happens. */
export function StepFile({ apiBaseUrl, disabled, onApplied }: { apiBaseUrl: string; disabled: boolean; onApplied(): void }) {
  const { project, form, plate, setForm, setPlate, versions } = useProject();
  const input = useRef<HTMLInputElement>(null);
  const [reading, setReading] = useState(false);
  const [applying, setApplying] = useState(false);
  const [shown, setShown] = useState<{ name: string; read: StepRead; key: string; project: string } | null>(null);
  const [note, setNote] = useState<{ tone: "problem" | "done"; words: string } | null>(null);
  const key = setupKey(form, plate);
  const shownAt = useShownNow(project.id, key); // what the page shows now, for a request that answers later
  const latest = useRef({ form, plate }); // the rows and lists as of the last draw: an edit made while Apply runs is kept over its answer
  latest.current = { form, plate };
  const underWay = useRef(false); // Apply is one at a time, whatever the button's state says between two draws
  // a preview is of the plate the file was read for: after any other change to the setup, or with another project open, it is put
  // away, never applied
  const stale = shown !== null && shown.read.state === "read" && (shown.key !== key || shown.project !== project.id);

  async function picked(file: File | undefined) {
    if (input.current) input.current.value = ""; // the same file can be chosen again
    if (!file || !apiBaseUrl) return;
    setShown(null); setNote(null);
    if (!isStepName(file.name)) { setNote({ tone: "problem", words: NOT_A_STEP_NAME }); return; }
    setReading(true);
    try {
      const read = await readStepFile(apiBaseUrl, { form, plate }, file);
      setShown({ name: file.name, read, key, project: project.id });
    } catch (error) {
      setNote({ tone: "problem", words: error instanceof StudioError ? error.message : "The file could not be read. Try again." });
    } finally {
      setReading(false);
    }
  }

  /** The file's sizes applied (`applyStepRead`): on the server where the project is kept there, as a version by the engineer on the
   * setup the changes were worked out on (a setup changed since applies nothing); in this browser where no project is kept, as any
   * edit of the rows. Another project opened meanwhile is left as it is. */
  async function apply() {
    if (underWay.current || !shown || shown.read.state !== "read" || stale || !shown.read.changes.length) return;
    const { name, read } = shown;
    const made = { project: project.id, key: shown.key };
    const before = { form, plate }; // the setup Apply starts from, and sends
    const now = () => shownAt(made);
    const done = (kept: string) => {
      setShown(null); setNote({ tone: "done", words: `Applied from ${name}: ${read.done.join("; ")}.${kept ? ` ${kept}` : ""}` }); onApplied();
    };
    underWay.current = true;
    setApplying(true);
    try {
      const out = await applyStepRead(apiBaseUrl, project, read, now);
      if (out.state === "applied") {
        // the service's rows, with any row edited while the change was being made kept as typed, and said so: never put back silently
        const { kept, stale: changed } = rowsAfterApply(out.project.form, before.form, latest.current.form);
        if (changed) { // the units or the test changed meanwhile: the file's sizes are not the page's to keep, and the page's rows stand
          setShown(null); setNote({ tone: "problem", words: stepChangedWords(changed) });
          return;
        }
        versions.attribute("you", STEP_WHY);
        setForm((rows) => rowsAfterApply(out.project.form, before.form, rows).rows);
        if (latest.current.plate === before.plate) setPlate(out.project.plate); // lists changed meanwhile stay as they are: the file sets rows only
        done(kept.length ? stepKeptWords(kept, latest.current.form) : "");
      } else if (out.state === "local") {
        versions.attribute("you", STEP_WHY);
        setForm((rows) => ({ ...rows, ...out.rows }));
        done("");
      } else if (out.state === "stale") {
        setShown(null); setNote({ tone: "problem", words: STEP_STALE });
      } else if (out.state === "moved") {
        // made on the server for the project the file was read for: this browser's copy of that project follows, in its place, whether
        // another project is open here or none (the page was left while Apply ran)
        if (out.kept) followInBrowser(out.kept, browserStorage());
        setShown(null); setNote({ tone: "problem", words: out.kept ? STEP_MOVED_APPLIED : STEP_MOVED });
      } else {
        setNote({ tone: "problem", words: out.words });
      }
    } finally {
      underWay.current = false;
      setApplying(false);
    }
  }

  const read = shown && !stale ? shown.read : null;
  const refusal = read?.state === "refused" ? stepRefusal(read) : null;
  const rows = read?.state === "read" ? stepRows(read, form) : [];
  const then = read?.state === "read" ? stepThen(read) : null;
  return (
    <div className="ws-step-file" data-testid="step-file">
      <input ref={input} type="file" accept={STEP_ACCEPT} hidden aria-label="A CAD file (STEP)" data-testid="step-file-input"
        onChange={(e) => void picked(e.target.files?.[0])} />
      <button type="button" className="studio-text-button" data-testid="step-file-open" disabled={disabled || reading || applying || !apiBaseUrl}
        onClick={() => input.current?.click()}>
        <FileUp size={14} aria-hidden="true" /> {reading ? "Reading the file…" : STEP_CONTROL}
      </button>
      <p className="studio-hint">{STEP_HINT}</p>
      {/* always on the page, so that a screen reader is told when a preview appears in it; the card below is what is seen */}
      <p className="sr-only" role="status" aria-live="polite" data-testid="step-announced">{shown && read?.state === "read" ? stepAnnounced(shown.name, read) : ""}</p>
      {stale ? <p className="studio-hint" data-testid="step-stale">The model changed since {shown?.name} was read, so its preview was put away. Read the file again.</p> : null}
      {note ? <p className={note.tone === "problem" ? "studio-alert" : "ws-step-done"} role={note.tone === "problem" ? "alert" : "status"}
        data-testid={note.tone === "problem" ? "step-problem" : "step-done"}>{note.words}</p> : null}
      {shown && refusal ? (
        <div className="ws-step-card" data-state="refused" data-testid="step-refused" role="alert">
          <p className="ws-step-name"><strong>{shown.name}</strong> was not read, and nothing changed.</p>
          <p>{refusal.words}</p>
          {refusal.check ? <p data-testid="step-refused-check">{refusal.check}</p> : null}
          <div className="chat-chips"><button type="button" data-testid="step-close" onClick={() => setShown(null)}><X size={14} /> Close</button></div>
        </div>
      ) : null}
      {shown && read?.state === "read" ? (
        <div className="ws-step-card" data-state="read" data-testid="step-preview">
          <p className="ws-step-name"><strong>{shown.name}</strong></p>
          <p data-testid="step-holds">{stepHolds(read)}</p>
          <table className="ws-step-rows" data-testid="step-rows">
            <thead><tr><th scope="col">Row</th><th scope="col">Now</th><th scope="col">From the file</th></tr></thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.key} data-key={row.key} data-changes={row.changes}>
                  <th scope="row">{row.label}</th><td>{row.before}</td><td>{row.changes ? <strong>{row.after}</strong> : "the same"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p data-testid="step-thickness">{stepThickness(read)}</p>
          {stepNotes(read).map((line) => <p key={line} className="studio-hint">{line}</p>)}
          {then ? <p className="studio-hint" data-testid="step-then">{then}</p> : null}
          {read.changes.length ? (
            <>
              <p className="chat-note">Nothing changes until you apply it.</p>
              <div className="chat-chips">
                <button type="button" data-testid="step-apply" disabled={applying || disabled} onClick={() => void apply()}><Check size={14} /> {applying ? "Applying…" : "Apply"}</button>
                <button type="button" data-testid="step-ignore" disabled={applying}
                  onClick={() => { setShown(null); setNote({ tone: "done", words: "Ignored; nothing changed." }); }}><X size={14} /> Ignore</button>
              </div>
            </>
          ) : (
            <>
              <p className="chat-note" data-testid="step-nothing">The plate already has these sizes, so there is nothing to apply.</p>
              <div className="chat-chips"><button type="button" data-testid="step-close" onClick={() => setShown(null)}><X size={14} /> Close</button></div>
            </>
          )}
        </div>
      ) : null}
    </div>
  );
}
