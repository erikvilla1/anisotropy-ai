"use client";

import { FileBox } from "lucide-react";
import { solveWords } from "@/lib/part-page";
import { designWords } from "@/lib/part-design";
import { repairWords } from "@/lib/part-repair";
import { ASK_DAMAGED, damageStands, damageWords, notSince, WORK_AGAIN } from "@/lib/part-damage";
import { workspace } from "@/lib/workspaces";
import { ProjectTalk } from "./conversation";
import { CanvasShell, type Stage } from "./canvas-shell";
import { PartChat } from "./part-chat";
import { PartProvider, usePart } from "./part-context";
import { CaseBadge } from "./part-case";
import { PartRail } from "./part-rail";
import { PartReportProvider, PartReportView } from "./part-report";
import { PartStage } from "./part-stage";
import { useSizeStudy } from "./part-size-study";

/** The part's page (ADR-0172): any part brought in as a STEP file, drawn large in the middle with what each wall is, the chat on the
 * right that plans what the engineer says on it, the setup read-only in the model tree, and the solved answer in the results under the
 * model. A page of the FEA section, in docked panels as the rib mock draws them (ADR-0227). */
export function PartWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <PartProvider apiBaseUrl={apiBaseUrl}>
      <PartReportProvider><PartColumns /></PartReportProvider>
    </PartProvider>
  );
}

function PartColumns() {
  const { apiBaseUrl, kept_as, map, file, setup, solve, design, repair, damage, damageApart, reading, applied, kept } = usePart();
  const study = useSizeStudy();
  const set = setup.regions.length > 0 && setup.supports.length > 0 && setup.loads.length > 0;
  // a layup's design, or a repair on a wall, is the part's run as a solve is (ADR-0172 amendments 2 and 3): solved once it is done, its
  // answer in the results
  const solved = solve?.state === "done" || design?.state === "done" || repair?.state === "done" || (damage?.job.state === "done" && damageApart?.is !== "changed");
  const running = [solve?.state, design?.state, repair?.state, damage?.job.state].some((s) => s === "queued" || s === "running");
  const stages: Stage[] = map ? [
    { label: "Read", state: "done" },
    { label: "Set up", state: set ? "done" : "now" },
    { label: "Solve", state: solved ? "done" : running ? "now" : "todo" },
    { label: "Results", state: solved ? "done" : "todo" },
  ] : [];
  // what the project is at, in a word or two beside its name: a design or a study waits for the engineer's choice until it is taken
  const badge = reading ? "Reading the part" : !map ? null : running ? "Solving"
    : design?.state === "done" && applied !== design.job_id && kept !== design.job_id ? "Awaiting your choice"
    : study && study.best !== null ? "Awaiting your choice"
    : solved ? "Solved" : set ? "Ready to solve" : "Setting up";
  return (
    <CanvasShell
      views={{ here: "both", current: kept_as, apiBaseUrl }}
      badge={badge}
      files={<PartFiles />}
      foot="Units mm, N, MPa"
      results={solved}
      kind={`${workspace("fea").title} · Part analysis`}
      title={<><span className="part-title" data-testid="project-name">{file && map ? file.name : "No part yet"}</span><CaseBadge /></>}
      status={<PartStatus />}
      stages={stages}
      tree={<PartRail />}
      stage={<PartStage />}
      report={<PartReportView />}
      assistant={<ProjectTalk apiBaseUrl={apiBaseUrl} kind="model" id={kept_as}><PartChat /></ProjectTalk>}
    />
  );
}

/** What the part is at, under its name in the card. */
function PartStatus() {
  const { map, reading, solve, design, applied, kept, repair, damage, damageApart } = usePart();
  const designed = design?.state === "done" ? design.result : null;
  const [state, words] = reading ? ["working", "Reading the part…"]
    : !map ? ["waiting", "Drop a STEP file of the part on the model's area."]
    : damage && (damage.job.state === "queued" || damage.job.state === "running") ? ["working", `${damageWords(damage.job)}…`]
    : damage?.job.state === "done" && damageApart?.is === "changed" ? ["stale", `${notSince(damageApart.what)} ${WORK_AGAIN}`]
    : damage?.job.state === "done" && damage.job.result ? ["current", `Solved undamaged, damaged${damage.job.result.patch ? " and with a step patch. Say what to change of the patch, such as “use 8 steps”." : ". Ask for a step patch, or tell the assistant what to change."}`]
    : damage ? ["stale", `${damageStands(damage.job)}.`]
    : repair && (repair.state === "queued" || repair.state === "running") ? ["working", `${repairWords(repair)}…`]
    : repair?.state === "done" && repair.result ? ["current", "Repair worked by hand. Open it in the repair page to solve its slice, or tell the assistant what to change."]
    : repair ? ["stale", repairWords(repair)]
    : design && (design.state === "queued" || design.state === "running") ? ["working", `${designWords(design)}…`]
    : designed && applied === design?.job_id ? ["current", "Designed layup applied. Tell the assistant what to change, and approve to solve again."]
    : designed && kept === design?.job_id ? ["current", "The current layup is kept. Tell the assistant what to change, and approve to solve again."]
    : designed ? ["current", designed.state === "designed" ? "Designed. Apply its layup or keep the current one, in the chat."
      : "The design fell short of its target. Apply its layup or keep the current one, in the chat."]
    : design ? ["stale", designWords(design)]
    : solve && (solve.state === "queued" || solve.state === "running") ? ["working", `${solveWords(solve)}…`]
    : solve?.state === "done" && damageApart?.is === "left_out" ? ["current", `Solved without the damage. ${ASK_DAMAGED}`]
    : solve?.state === "done" ? ["current", "Solved. Tell the assistant what to change, and approve to solve again."]
    : solve ? ["stale", solveWords(solve)]
    : ["waiting", "Tell the assistant what to do with it."];
  return <p className="cv-status" data-testid="project-status" data-state={state} role="status">{words}</p>;
}

/** The project's files, at the foot of the model tree: the part's own file as it was brought, and whether it is kept with the projects. */
function PartFiles() {
  const { map, file, kept_as } = usePart();
  if (!map || !file) return <p className="cv-files-none studio-muted">None yet. Drop a STEP file on the model&apos;s area.</p>;
  return (
    <>
      <ul className="cv-file-list">
        <li data-testid="part-file-row"><FileBox size={14} aria-hidden="true" /><span>{file.name}</span></li>
      </ul>
      {kept_as ? <p className="cv-files-none studio-muted">Kept with your projects.</p> : null}
    </>
  );
}
