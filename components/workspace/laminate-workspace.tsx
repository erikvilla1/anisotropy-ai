"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { LaminateProvider, useLaminate } from "@/components/studio/laminate-context";
import { LaminateChat } from "@/components/studio/laminate-chat";
import { nextStep, REPORT_SYSTEMS } from "@/lib/laminate-chat";
import { projectTitle } from "@/lib/project-store";
import { workspace } from "@/lib/workspaces";
import { ProjectTalk } from "./conversation";
import { LaminateRail } from "./laminate-rail";
import { LaminateStage } from "./laminate-stage";
import { CanvasShell, type Stage } from "./canvas-shell";
import { goTo } from "./go-to";
import type { WorkTarget } from "@/lib/work-intent";

/** The Laminate section (ADR-0062, part 5; ADR-0124): the problem's rows on the left, the stack in the middle with the answer
 * under it, the laminate assistant of ADR-0060 on the right, all three on one laminate project, in the workspace's one frame (ADR-0227
 * amendment 3). "Back to FEA" opens the newest FEA project; FEA or CAD
 * asked for in the chat opens it with the message, asking first when the problem holds work. */
export function LaminateWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  const router = useRouter();
  // the page is built with no problem in it and this browser may hold one: drawn once it has been read, as the FEA section is
  const [mounted, setMounted] = useState(false);
  useEffect(() => { setMounted(true); }, []);
  if (!mounted) return null;
  return (
    <LaminateProvider apiBaseUrl={apiBaseUrl}>
      <LaminateColumns onBack={() => router.push(workspace("fea").href)}
        onSwitch={(target, carried) => goTo(target, target === "coupon" ? { setUp: carried, prompt: /\d|\[/.test(carried) ? carried : "" } : { prompt: carried }, router.push)} />
    </LaminateProvider>
  );
}

function LaminateColumns({ onBack, onSwitch }: { onBack: () => void; onSwitch: (target: WorkTarget, carried: string) => void }) {
  const { apiBaseUrl, project, rename, draft, answer, solving } = useLaminate();
  const stated = nextStep(draft) === "review";
  const units = REPORT_SYSTEMS.find((s) => s.id === (answer?.report_units ?? draft.system))?.title;
  const stages: Stage[] = [
    { label: "Set up", state: stated || answer ? "done" : "now" },
    { label: "Solve", state: answer ? "done" : solving ? "now" : "todo" },
    { label: "Results", state: answer ? "done" : "todo" },
  ];
  return (
    <CanvasShell
      views={{ here: "laminate", current: project.id, apiBaseUrl }}
      kind={workspace("laminate").title}
      title={<input type="text" aria-label="Project name" value={project.name} placeholder={projectTitle(project)} onChange={(e) => rename(e.target.value)} data-testid="project-name" />}
      badge={answer ? "Worked by hand" : null}
      foot={units ? `Units ${units}` : null}
      results={Boolean(answer)}
      stages={stages}
      status={<p className="cv-status" data-testid="project-status" data-state={answer ? "current" : stated ? "ready" : "setup"}>{answer ? "Change a value and solve again: an answer is of one problem."
        : solving ? "Solving the stack…" : stated ? "Ready to solve: say “solve”, or press Solve in the tree." : "State the units, the material, the layup and the loads, in the chat or in the tree."}</p>}
      tree={<LaminateRail />}
      stage={<LaminateStage />}
      assistant={<ProjectTalk apiBaseUrl={apiBaseUrl} kind="laminate" id={project.id}><LaminateChat onBack={onBack} onSwitch={onSwitch} /></ProjectTalk>}
    />
  );
}
