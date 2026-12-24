"use client";

import { JOINT_UNIT_WORDS } from "@/lib/joint";
import { feaKind, JOINT_CAD_HREF, workspace } from "@/lib/workspaces";
import { CanvasShell } from "./canvas-shell";
import { ConversationProvider, useConversation, useKeptWords } from "./conversation";
import { JointAssistant } from "./joint-assistant";
import { JointProvider, legacyJoint, useJoint } from "./joint-context";
import { JointRail } from "./joint-rail";
import { JointStage } from "./joint-stage";
import { ModelMarksProvider } from "./model-mark";

/** The bonded joint's page (ADR-0184): the joint's table as steps in the model tree, the joint drawn from its side and each adhesive's
 * shear stress along it, the answer in the card and in words on the right. Each conversation has its own joint (ADR-0235). A page of the
 * FEA section, "FEA · Bonded joint", in the one frame of the workspace (ADR-0227 amendment 2). */
export function JointWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <ConversationProvider apiBaseUrl={apiBaseUrl} kind="joint" legacy={legacyJoint}>
      <JointProvider apiBaseUrl={apiBaseUrl}>
        <ModelMarksProvider><JointColumns apiBaseUrl={apiBaseUrl} /></ModelMarksProvider>
      </JointProvider>
    </ConversationProvider>
  );
}

function JointColumns({ apiBaseUrl }: { apiBaseUrl: string }) {
  const { id, href } = useConversation();
  const { title, setTitle, answer, checked, stale, joint } = useJoint();
  const keptWords = useKeptWords();
  return (
    <CanvasShell
      badge={!answer ? null : checked?.current && !stale ? "Solved" : "Worked by hand"}
      foot={JOINT_UNIT_WORDS[joint.units]}
      note={answer ? `Worked by hand on every change. ${keptWords}`.trim() : null}
      views={{ here: "fea", cad: href(JOINT_CAD_HREF), current: id, apiBaseUrl }}
      results={answer !== null}
      kind={`${workspace("fea").title} · ${feaKind("joint").title}`}
      title={<input type="text" aria-label="Joint name" value={title} placeholder="Untitled joint" onChange={(e) => setTitle(e.target.value)} data-testid="project-name" />}
      status={<JointStatus />}
      tree={<JointRail />}
      stage={<JointStage />}
      assistant={<JointAssistant />}
    />
  );
}

/** What the joint is at, under its name in the card. */
function JointStatus() {
  const { answer, stale, working, empty } = useJoint();
  const keptWords = useKeptWords();
  const [state, words] = working && !answer ? ["working", "Working the joint…"]
    : stale ? ["stale", "Updating for your last change…"]
    : answer ? ["current", `Worked by hand on every change. ${keptWords}`.trim()]
    : ["waiting", empty ? "No joint stated yet." : "Fill in what is missing on the model tree."];
  return <p className="cv-status" data-testid="project-status" data-state={state} role="status">{words}</p>;
}
