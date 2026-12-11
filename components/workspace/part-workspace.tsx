"use client";

import { solveWords } from "@/lib/part-page";
import { designWords } from "@/lib/part-design";
import { repairWords } from "@/lib/part-repair";
import { workspace } from "@/lib/workspaces";
import { CanvasShell, type Stage } from "./canvas-shell";
import { PartChat } from "./part-chat";
import { PartProvider, usePart } from "./part-context";
import { CaseBadge } from "./part-case";
import { PartRail } from "./part-rail";
import { PartStage } from "./part-stage";

/** The part's page (ADR-0172): any part brought in as a STEP file, drawn large in the middle with what each wall is, the chat on the
 * right that plans what the engineer says on it, the setup read-only in the model tree, and the solved answer in the results card under
 * the model. A page of the FEA section, in layout D (ADR-0134); nothing of the part is kept. */
export function PartWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <PartProvider apiBaseUrl={apiBaseUrl}>
      <PartColumns />
    </PartProvider>
  );
}

function PartColumns() {
  const { map, file, setup, solve, design, repair } = usePart();
  const set = setup.regions.length > 0 && setup.supports.length > 0 && setup.loads.length > 0;
  // a layup's design, or a repair on a wall, is the part's run as a solve is (ADR-0172 amendments 2 and 3): solved once it is done, its
  // answer in the results
  const solved = solve?.state === "done" || design?.state === "done" || repair?.state === "done";
  const running = [solve?.state, design?.state, repair?.state].some((s) => s === "queued" || s === "running");
  const stages: Stage[] = map ? [
    { label: "Read", state: "done" },
    { label: "Set up", state: set ? "done" : "now" },
    { label: "Solve", state: solved ? "done" : running ? "now" : "todo" },
    { label: "Results", state: solved ? "done" : "todo" },
  ] : [];
  return (
    <CanvasShell
      results={solved}
      keepTree
      kind={`${workspace("fea").title} · Part analysis`}
      title={<><span className="part-title" data-testid="project-name">{file && map ? file.name : "No part yet"}</span><CaseBadge /></>}
      status={<PartStatus />}
      stages={stages}
      tree={<PartRail />}
      stage={<PartStage />}
      assistant={<PartChat />}
    />
  );
}

/** What the part is at, under its name in the card. */
function PartStatus() {
  const { map, reading, solve, design, applied, kept, repair } = usePart();
  const designed = design?.state === "done" ? design.result : null;
  const [state, words] = reading ? ["working", "Reading the part…"]
    : !map ? ["waiting", "Drop a STEP file of the part on the model's area."]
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
    : solve?.state === "done" ? ["current", "Solved. Tell the assistant what to change, and approve to solve again."]
    : solve ? ["stale", solveWords(solve)]
    : ["waiting", "Tell the assistant what to do with it."];
  return <p className="cv-status" data-testid="project-status" data-state={state} role="status">{words}</p>;
}
