"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { isUuid, projectTitle, uploadOf } from "@/lib/project-store";
import { CouponChat, CouponSpec } from "@/components/studio/coupon-chat";
import { CouponStudio } from "@/components/studio/coupon-studio";
import { ImportedStage } from "@/components/studio/imported-stage";
import { PastStage } from "@/components/studio/past-stage";
import { ProjectProvider, tabStorage, useProject } from "@/components/studio/project-context";
import { putHandoff } from "@/lib/handoff";
import { TowStage } from "@/components/studio/tow-stage";
import { isTow } from "@/lib/studio-tow";
import { feaKind, workspace } from "@/lib/workspaces";
import { ProjectTalk } from "./conversation";
import { FeaRail } from "./fea-rail";
import { FeaStartChat, FeaStartRail, FeaStartStage } from "./fea-start";
import { goTo } from "./go-to";
import { ImportRail } from "./import-rail";
import { PastRail } from "./past-rail";
import { workspaceValues } from "@/lib/tension-screen";
import { TensionScreen } from "./tension-screen";
import { CanvasShell, type Stage } from "./canvas-shell";
import { isActive, putProject } from "@/lib/studio-api";
import { shownResults } from "@/components/studio/use-coupon-run";
import { heldNotRun } from "@/lib/run-rows";
import { stillUnset, unsetName } from "@/lib/stated-unset";
import { labelOf } from "@/lib/studio-chat";
import { unitsOf, unitWords } from "@/lib/studio-form";
import { ReportsProvider } from "./report-row";
import { ReportView } from "./report-view";

/** The FEA section (ADR-0062, ADR-0124) in layout D (ADR-0134): the model tree in a flyout from an icon rail on the left, the sketch, the
 * model and the results across the window with a results card under them, the assistant full height on the right, all on the one project
 * store. A project not set up yet has an empty model tree and the FEA assistant,
 * which answers questions and sets it up for a kind of work, a coupon test today. A model brought in as a file takes the left and the
 * centre while it is open, and the assistant answers from it (ADR-0105); so does a past analysis opened again (ADR-0109). */
export function FeaWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  const router = useRouter();
  return (
    <ProjectProvider apiBaseUrl={apiBaseUrl}>
      <FeaColumns apiBaseUrl={apiBaseUrl} onSwitch={(target, carried) => goTo(target, { prompt: carried }, router.push)} />
    </ProjectProvider>
  );
}

function FeaColumns({ apiBaseUrl, onSwitch }: { apiBaseUrl: string; onSwitch: (target: "laminate" | "cad" | "wing", carried: string) => void }) {
  const router = useRouter();
  const { project, form, rename, allTests, imported, past, run } = useProject();
  // CAD asked for from a coupon or a plate opens on this same project, the part CAD holds (ADR-0154), with the message when it says more
  // than "CAD"; another section opens its own project, as before (ADR-0124)
  const switchTo = (target: "laminate" | "cad" | "wing", carried: string) => {
    if (target !== "cad" || isTow(form)) { onSwitch(target, carried); return; }
    putHandoff(tabStorage(), { prompt: carried });
    router.push(workspace("cad").href);
  };
  // The columns are drawn once the page runs in the browser: what they show is this browser's project and the address's `?for=`, which
  // the prerendered page cannot know, and a blank FEA project and a coupon differ in every column (ADR-0124)
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  const blank = project.analysis === "none" && !imported.open && !past.open; // nothing set up yet (ADR-0124)
  if (!mounted) return null;
  // the tension screen (ADR-0090) leaves the test, the size and the pull to the software: the strip shows what it chose once checked;
  // a coupon's or a plate's report (ADR-0192 amendment 2) is written of the model as it stands, so the project goes to the server first
  return (
    <ReportsProvider apiBaseUrl={apiBaseUrl} project={isUuid(project.id) ? project.id : null} offered={!blank && !imported.open && !past.open && allTests && !isTow(form)}
      keep={() => putProject(apiBaseUrl, project.id, uploadOf(project))}>
    <CanvasShell
      badge={imported.open || past.open || !run.fields ? null : "Solved"}
      foot={blank || imported.open || past.open ? null : `Units ${unitWords(unitsOf(form))}`}
      // CAD holds a coupon or a plate, not a tow, a past analysis or a model brought in as a file (ADR-0154)
      views={{ here: "fea", cad: isTow(form) || imported.open || past.open ? undefined : workspace("cad").href, current: project.id, apiBaseUrl }}
      // an imported model and a past run have their own results
      results={Boolean(run.fields) && !imported.open && !past.open}
      blank={blank}
      status={<ProjectStatus blank={blank} />}
      stages={blank || imported.open || past.open ? [] : stagesOf(run)}
      kind={project.analysis === "none" ? workspace("fea").title : `${workspace("fea").title} · ${feaKind(project.analysis).title}`}
      title={<input type="text" aria-label="Project name" value={project.name} placeholder={projectTitle(project)} onChange={(e) => rename(e.target.value)} data-testid="project-name" />}
      // a model brought in as a file has the left and the centre while it is open (ADR-0105); the coupon's rows wait behind it
      // a past analysis opened again has them too, shown as it was solved (ADR-0109); the project's rows wait behind it
      tree={blank ? <FeaStartRail /> : imported.open ? <ImportRail apiBaseUrl={apiBaseUrl} /> : past.open ? <PastRail apiBaseUrl={apiBaseUrl} />
        : allTests ? <FeaRail apiBaseUrl={apiBaseUrl} /> : <TensionScreen apiBaseUrl={apiBaseUrl} />}
      stage={blank ? <FeaStartStage /> : imported.open ? <ImportedStage apiBaseUrl={apiBaseUrl} /> : past.open ? <PastStage apiBaseUrl={apiBaseUrl} />
        // the model tree says the setup tab by tab (ADR-0111), so its view gives the model the room the summary strip took
        : isTow(form) && allTests ? <TowStage /> : allTests ? <><CouponSpec form={form} /><CouponStudio apiBaseUrl={apiBaseUrl} /></>
        : <CouponStudio apiBaseUrl={apiBaseUrl} />}
      assistant={<ProjectTalk apiBaseUrl={apiBaseUrl} kind="fea" id={project.id}>{blank ? <FeaStartChat /> : <CouponChat apiBaseUrl={apiBaseUrl} onSwitch={switchTo} />}</ProjectTalk>}
      report={<ReportView />}
    />
    </ReportsProvider>
  );
}

/** The coupon's four stages under its name in the card (ADR-0134 amendment 1): set up once its check passes, meshed once the package has
 * drawn its mesh, solved once a run's results are in, its results once any are shown (a preview's too). */
function stagesOf(run: ReturnType<typeof useProject>["run"]): Stage[] {
  const shown = shownResults(run).fields !== null;
  return [
    { label: "Set up", state: run.fields || run.checked?.state === "ready" ? "done" : "now" },
    { label: "Mesh", state: run.fields || run.checked?.preview ? "done" : "todo" },
    { label: "Solve", state: run.fields ? "done" : isActive(run.job?.state) ? "now" : "todo" },
    { label: "Results", state: shown ? "done" : "todo" },
  ];
}

/** What the project is at, under its name in the results card (ADR-0134): the next step before a run; the run's own steps take over once
 * it starts. */
function ProjectStatus({ blank }: { blank: boolean }) {
  const { run, imported, past, form, plate } = useProject();
  if (imported.open || past.open || run.job) return null;
  // a value the message stated and its card did not apply: not ready, though every check passes (ADR-0088 amendment 12)
  const unset = run.checked?.state === "ready" ? stillUnset(run.unset, form) : [];
  const names = unset.map((u) => unsetName(u.key, (key) => labelOf(key, unitsOf(form))).toLowerCase()).join(" and ");
  const left = run.checked?.state === "ready" ? heldNotRun(form, workspaceValues(form, plate, false)).map((row) => row.named).join("; ") : "";
  const words = blank ? "Say what you want to analyse, or pick it in the model tree."
    : unset.length ? `Set the ${names} your message states first: a run now uses the setup’s own.`
      : run.checked?.state === "ready" ? `Ready to run: Run analysis, at the top of the model tree, or say “run”.${left ? ` Left out of the run: ${left}.` : ""}`
        : run.checked ? "Fix what the model tree marks, then run again."
          : "Set the model up in the tree or in the chat, then Run analysis.";
  return <p className="cv-status" data-testid="project-status" data-state={blank ? "blank" : unset.length ? "unset" : run.checked?.state ?? "setup"}>{words}</p>;
}
