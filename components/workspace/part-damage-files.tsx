"use client";

import { useState } from "react";
import { STATE_WORDS, type DamagedPart } from "@/lib/part-damage";
import { MODEL_FILE_OPENING, partDamageFile, StudioError, type ModelProgram } from "@/lib/studio-api";
import { usePart } from "./part-context";
import { saveText } from "./part-model-files";

type Asked = Parameters<typeof partDamageFile>[2];
const PROGRAMS: { id: ModelProgram; label: string }[] = [{ id: "abaqus", label: "Abaqus (.inp)" }, { id: "ansys", label: "Ansys (.cdb)" }];

/** A damaged part's files for the engineer's own programs (ADR-0237 amendment 5): the patch as a STEP file, one solid a ply, and each
 * state's model as it was solved. The run wrote them beside its answer; the page computes nothing. */
export function DamageFiles({ result }: { result: DamagedPart }) {
  const { apiBaseUrl, damage, file } = usePart();
  const [busy, setBusy] = useState<string | null>(null);
  const [said, setSaid] = useState<{ line: string; problem?: boolean } | null>(null);
  const job = damage?.job?.job_id;
  if (!apiBaseUrl || !job) return null;
  const download = async (key: string, asked: Asked) => {
    setBusy(key); setSaid(null);
    try {
      const saved = await partDamageFile(apiBaseUrl, job, asked, file?.name);
      saveText(saved.text, saved.name);
      const opening = asked.program === "step" ? null : MODEL_FILE_OPENING[asked.program];
      setSaid({ line: `Saved ${saved.name}.${opening ? ` ${opening}` : ""}` });
    } catch (error) {
      setSaid({ line: error instanceof StudioError ? error.message : "The file could not be saved. Try again.", problem: true });
    } finally {
      setBusy(null);
    }
  };
  const button = (key: string, label: string, name: string, asked: Asked) => (
    <button key={key} type="button" className="studio-button" onClick={() => void download(key, asked)} disabled={busy !== null} aria-label={name}
      data-testid={`part-damage-file-${key}`}>{busy === key ? "Saving…" : label}</button>
  );
  return (
    <section className="studio-panel" data-testid="part-damage-files">
      <h3>Files for your own programs</h3>
      <div className="studio-table-scroll">
        <table className="studio-table studio-table-compact part-damage-files">
          <tbody>
            {result.patch ? <tr><th scope="row" className="studio-text-cell">Patch</th><td><div className="studio-buttons">{button("patch", "CAD (STEP)", "Patch, CAD (STEP)", { program: "step" })}</div></td></tr> : null}
            {result.noFiles ? null : result.states.map((s) => (
              <tr key={s.is}><th scope="row" className="studio-text-cell">{STATE_WORDS[s.is]}</th>
                <td><div className="studio-buttons">{PROGRAMS.map((p) => button(`${p.id}-${s.is}`, p.label, `${STATE_WORDS[s.is]}, ${p.label}`, { program: p.id, state: s.is }))}</div></td></tr>
            ))}
          </tbody>
        </table>
      </div>
      {said ? <p className={said.problem ? "studio-problem" : "studio-muted"} role={said.problem ? "alert" : "status"} data-testid={said.problem ? "part-damage-file-problem" : "part-damage-file-saved"}>{said.line}</p> : null}
      {result.patch ? <p className="studio-muted">The patch is one solid for each ply, named by its number, angle and material, where it sits on the part.
        Each ply lies {result.patch.adhesive.thickness === null ? "the adhesive's thickness" : `${result.patch.adhesive.thickness} mm`} off its step, the room its adhesive takes.</p> : null}
      {result.noFiles ? <p className="studio-muted" data-testid="part-damage-no-files">No Abaqus or Ansys file: {result.noFiles.charAt(0).toLowerCase()}{result.noFiles.slice(1)}.</p> : <p className="studio-muted">Each model holds the mesh, plies{result.patch ? ", adhesive" : ""}, supports and loads that state was solved with, at the load it carries.
        {result.patch ? " At the ends of the patch's steps it can draw the thinnest rows of elements wider. Stresses right there can differ for it: the file says how much the adhesive's do." : ""}{" "}
        Your program works large movements in its own way, so its answer will not be the same number.</p>}
    </section>
  );
}
