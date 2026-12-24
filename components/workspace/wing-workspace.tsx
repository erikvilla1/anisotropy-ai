"use client";

import { isUuid, uploadOf } from "@/lib/project-store";
import { putProject } from "@/lib/studio-api";
import { feaKind, WING_CAD_HREF, workspace } from "@/lib/workspaces";
import { unitsOf } from "@/lib/wing";
import { ProjectTalk } from "./conversation";
import { CanvasShell } from "./canvas-shell";
import { ModelMarksProvider } from "./model-mark";
import { ReportsProvider } from "./report-row";
import { ReportView } from "./report-view";
import { WingAssistant } from "./wing-assistant";
import { useWing, WingProvider } from "./wing-context";
import { WingRail } from "./wing-rail";
import { WingStage } from "./wing-stage";

/** The wing workspace (ADR-0118): the description's steps in the model tree, the answer's drawings across the model's area, the answer in
 * the results card and in words on the right, all on one wing project (ADR-0122), kept with the person's other projects, and carried by a
 * wing file. A page of the FEA section, "FEA · Wing analysis" (ADR-0118 amendment 1), in layout D (ADR-0134). */
export function WingWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <WingProvider apiBaseUrl={apiBaseUrl}>
      {/* one selection shared by the chat and the 3D model (results plan, slice 5; ADR-0159) */}
      <ModelMarksProvider>
        <WingColumns />
      </ModelMarksProvider>
    </WingProvider>
  );
}

function WingColumns() {
  const { apiBaseUrl, project, kept, wing, setValue, answer, feCheck, feCheckStale } = useWing();
  return (
    // the wing is worked on every change, so its steps stay open beside the drawings on a wide screen; on a phone its first answer
    // turns the sheet under the drawings to the card, as a coupon's first results do; its report is written of the wing as it stands
    // (ADR-0192), so the wing goes to the server first, as the chat sends it before it plans
    <ReportsProvider apiBaseUrl={apiBaseUrl} project={isUuid(project.id) ? project.id : null} keep={() => putProject(apiBaseUrl, project.id, uploadOf(project))}>
    <CanvasShell
      badge={!answer ? null : feCheck?.report && !feCheckStale ? "Solved" : "Worked by hand"}
      foot={unitsOf(wing) === "US" ? "Units in, lb, ksi" : "Units m, N, MPa"}
      note={answer ? "Worked again on every change, in the model tree or in the chat." : null}
      views={{ here: "fea", cad: WING_CAD_HREF, current: kept ? project.id : null, apiBaseUrl }}
      results={answer !== null}
      kind={`${workspace("fea").title} · ${feaKind("wing").title}`}
      title={<input type="text" aria-label="Wing name" value={typeof wing.title === "string" ? wing.title : ""} placeholder="Untitled wing" onChange={(e) => setValue("title", e.target.value)} data-testid="project-name" />}
      status={<WingStatus />}
      tree={<WingRail />}
      stage={<WingStage />}
      assistant={<ProjectTalk apiBaseUrl={apiBaseUrl} kind="wing" id={kept ? project.id : null}><WingAssistant /></ProjectTalk>}
      report={<ReportView />}
    />
    </ReportsProvider>
  );
}

/** What the wing is at, under its name in the card. */
function WingStatus() {
  const { answer, stale, working } = useWing();
  const [state, words] = working && !answer ? ["working", "Working the wing…"]
    : stale ? ["stale", "Updating for your last change…"]
    : answer ? ["current", "Worked again on every change: change it in the model tree or in the chat."]
    : ["waiting", "Describe the wing in the model tree or in the chat."];
  return <p className="cv-status" data-testid="project-status" data-state={state} role="status">{words}</p>;
}
