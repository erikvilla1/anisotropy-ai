"use client";

import { useEffect, useState } from "react";
import { projectTitle } from "@/lib/project-store";
import { workspace } from "@/lib/workspaces";
import { ProjectProvider, useProject } from "@/components/studio/project-context";
import { unitsOf, unitWords } from "@/lib/studio-form";
import { ProjectTalk } from "./conversation";
import { CanvasShell } from "./canvas-shell";
import { CadChat } from "./cad-chat";
import { CadProvider, useCad } from "./cad-context";
import { CadRail } from "./cad-rail";
import { CadStage, CadStatus } from "./cad-stage";

/** The CAD section (ADR-0124, built by ADR-0149) in layout D (ADR-0134): the part's tree on the left (template, sizes, features, the zones
 * FEA fills, the history), the part in 3D across the window with a change shown over it, the change's card with Apply under it, and the
 * CAD assistant on the right. It edits the same project FEA opens (one project, the plan's default), so a part made here is analysed
 * there; every change is a typed shape change the API previews and judges (ADR-0148), kept as a version only on Apply. */
export function CadWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <ProjectProvider apiBaseUrl={apiBaseUrl} live={false}>
      <CadProvider>
        <CadColumns />
      </CadProvider>
    </ProjectProvider>
  );
}

function CadColumns() {
  const { apiBaseUrl, project, form, rename } = useProject();
  const { shape } = useCad();
  // drawn once the page runs in the browser: what it shows is this browser's project, which the prerendered page cannot know
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  if (!mounted) return null;
  const blank = project.analysis === "none";
  const kind = blank ? workspace("cad").title : `${workspace("cad").title} · ${shape?.template === "plate" ? "Flat plate" : "Coupon"}`;
  return (
    <CanvasShell
      foot={blank ? null : `Units ${unitWords(unitsOf(form))}`}
      note={blank ? null : "A change is shown first and made when you apply it."}
      views={{ here: "cad", fea: workspace("fea").href, current: project.id, apiBaseUrl }}
      kind={kind}
      title={<input type="text" aria-label="Project name" value={project.name} placeholder={projectTitle(project)} onChange={(e) => rename(e.target.value)} data-testid="project-name" />}
      status={<CadStatus />}
      tree={<CadRail />}
      stage={<CadStage />}
      assistant={<ProjectTalk apiBaseUrl={apiBaseUrl} kind="fea" id={project.id}><CadChat /></ProjectTalk>}
    />
  );
}
