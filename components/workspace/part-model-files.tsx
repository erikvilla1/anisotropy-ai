"use client";

import { useState } from "react";
import { savedLine } from "@/lib/model-shape";
import { MODEL_FILE_LABELS, MODEL_FILE_OPENING, partModelFile, StudioError, type ModelProgram } from "@/lib/studio-api";
import { usePart } from "./part-context";

const PROGRAMS: ModelProgram[] = ["abaqus", "ansys"];

/** Hands the browser a file to save, made from text. */
export function saveText(text: string, name: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  const link = document.createElement("a");
  link.href = url; link.download = name;
  document.body.appendChild(link); link.click(); link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** The solved part as a file for the engineer's own program (ADR-0180): the mesh, plies, supports and loads the solve took, as its job
 * wrote them beside the part-result. Shown under the solve's details once it is done; the page computes nothing. */
export function PartModelFiles() {
  const { apiBaseUrl, solve, file } = usePart();
  const [busy, setBusy] = useState<ModelProgram | null>(null);
  const [said, setSaid] = useState<{ line: string; opening?: string; problem?: boolean } | null>(null);
  if (!apiBaseUrl || solve?.state !== "done") return null;
  const job = solve.job_id;
  const download = async (program: ModelProgram) => {
    setBusy(program); setSaid(null);
    try {
      const saved = await partModelFile(apiBaseUrl, job, program, file?.name);
      saveText(saved.text, saved.name);
      setSaid({ line: savedLine(program, MODEL_FILE_LABELS[program]), opening: MODEL_FILE_OPENING[program] });
    } catch (error) {
      setSaid({ line: error instanceof StudioError ? error.message : "The model file could not be saved. Try again.", problem: true });
    } finally {
      setBusy(null);
    }
  };
  return (
    <section className="studio-panel" data-testid="part-model-files">
      <h3>The model for your own program</h3>
      <p className="studio-muted">The mesh, plies, supports and loads this solve took, to solve again in Abaqus or Ansys.</p>
      <div className="studio-buttons">
        {PROGRAMS.map((program) => (
          <button key={program} type="button" className="studio-button" onClick={() => void download(program)} disabled={busy !== null}
            data-testid={`part-model-file-${program}`}>{busy === program ? "Writing the file…" : MODEL_FILE_LABELS[program]}</button>
        ))}
      </div>
      {said?.problem ? <p className="studio-problem" role="alert" data-testid="part-model-file-problem">{said.line}</p> : null}
      {said && !said.problem ? (
        <p className="studio-muted" role="status" data-testid="part-model-file-saved">{said.line}{said.opening ? ` ${said.opening}` : ""}</p>
      ) : null}
    </section>
  );
}
