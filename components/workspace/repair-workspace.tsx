"use client";

import { REPAIR_UNIT_WORDS, unitsOf } from "@/lib/repair";
import { feaKind, REPAIR_CAD_HREF, workspace } from "@/lib/workspaces";
import { CanvasShell } from "./canvas-shell";
import { ConversationProvider, useConversation, useKeptWords } from "./conversation";
import { ModelMarksProvider } from "./model-mark";
import { RepairAssistant } from "./repair-assistant";
import { legacyRepair, RepairProvider, useRepair } from "./repair-context";
import { RepairRail } from "./repair-rail";
import { RepairStage } from "./repair-stage";

/** The repair's page (ADR-0135): the repair file's tables as steps in the model tree, the slice and the bondline's stresses across the
 * model's area, the answer in the results card and in words on the right. Each conversation has its own repair (ADR-0235), which a
 * repair file carries. A page of the FEA section, "FEA · Patch repair", in the one frame of the workspace (ADR-0227 amendment 2). */
export function RepairWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <ConversationProvider apiBaseUrl={apiBaseUrl} kind="repair" legacy={legacyRepair}>
      <RepairProvider apiBaseUrl={apiBaseUrl}>
        {/* one selection shared by the chat and the 3D model (results plan, slice 5; ADR-0159) */}
        <ModelMarksProvider>
          <RepairColumns apiBaseUrl={apiBaseUrl} />
        </ModelMarksProvider>
      </RepairProvider>
    </ConversationProvider>
  );
}

function RepairColumns({ apiBaseUrl }: { apiBaseUrl: string }) {
  const { id, href } = useConversation();
  const { repair, setValue, answer, solve, solveStale, empty } = useRepair();
  const keptWords = useKeptWords(), solved = !!solve && !solveStale;
  return (
    // worked on every change, as the wing is: its steps stay open beside the drawings on a wide screen
    <CanvasShell
      layout="docked"
      badge={!answer ? null : solved ? "Solved" : "Worked by hand"}
      foot={empty ? null : REPAIR_UNIT_WORDS[unitsOf(repair)]}
      note={answer ? `${solved ? "Worked by hand and as a solved slice." : "Worked by hand on every change."} ${keptWords}`.trim() : null}
      views={{ here: "fea", cad: href(REPAIR_CAD_HREF), current: id, apiBaseUrl }}
      results={answer !== null}
      keepTree
      kind={`${workspace("fea").title} · ${feaKind("repair").title}`}
      title={<input type="text" aria-label="Repair name" value={typeof repair.title === "string" ? repair.title : ""} placeholder="Untitled repair" onChange={(e) => setValue("title", e.target.value)} data-testid="project-name" />}
      status={<RepairStatus />}
      tree={<RepairRail />}
      stage={<RepairStage />}
      assistant={<RepairAssistant />}
    />
  );
}

/** What the repair is at, under its name in the card. */
function RepairStatus() {
  const { answer, stale, working, empty, solve, solveStale } = useRepair();
  const keptWords = useKeptWords();
  const [state, words] = working && !answer ? ["working", "Working the repair…"]
    : stale ? ["stale", "Updating for your last change…"]
    : answer ? ["current", `${solve && !solveStale ? "Worked by hand and as a solved slice." : "Worked by hand on every change."} ${keptWords}`.trim()]
    : ["waiting", empty ? "No repair stated yet." : "State what is missing in the chat or the model tree."];
  return <p className="cv-status" data-testid="project-status" data-state={state} role="status">{words}</p>;
}
