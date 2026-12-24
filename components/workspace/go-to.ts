"use client";

import { putHandoff, type Handoff } from "@/lib/handoff";
import { couponProjects, hasWork, laminateProjects, newFeaProject, newLaminateProject, newProject, newWingProject, readProjects, upsert, wingProjects,
  writeProjects, type Project } from "@/lib/project-store";
import { inThisView } from "@/lib/work-view";
import { sectionOf, type WorkTarget } from "@/lib/work-intent";
import { WING_HREF, workspace } from "@/lib/workspaces";
import { browserStorage, tabStorage } from "@/components/studio/project-context";

/** The project a section opens with for a target (ADR-0124): its newest project when that holds no work, set up for the target, else a
 * new one, so a message carried over never lands in someone's work. The project left behind stays in the list. CAD edits FEA's projects,
 * so it opens on a blank one as FEA does (ADR-0149); a wing is a project of its own kind (ADR-0122), new from the example unless the newest
 * is still the example (ADR-0118 amendment 1). */
export function projectFor(target: WorkTarget, list: Project[]): Project {
  if (target === "laminate") {
    const newest = laminateProjects(list)[0];
    return newest && !hasWork(newest) ? newest : newLaminateProject();
  }
  if (target === "wing") {
    const newest = wingProjects(list)[0];
    return newest && !hasWork(newest) ? newest : newWingProject();
  }
  const newest = couponProjects(list)[0];
  if (target === "coupon") return newest && !hasWork(newest) ? { ...newest, analysis: "coupon" } : newProject();
  return newest && newest.analysis === "none" ? newest : newFeaProject(); // FEA itself, and CAD
}

/** Opens the section a target is worked in (a wing on its own page under FEA), with its project first in this browser's list and the
 * message carried to its assistant. */
export function goTo(target: WorkTarget, carried: Partial<Handoff>, push: (href: string) => void): void {
  const store = browserStorage();
  const list = readProjects(store);
  const project = projectFor(target, list);
  writeProjects(upsert(list, project), store);
  putHandoff(tabStorage(), carried); // the wing's page reads it too, in its chat (ADR-0124 amendment 1)
  // the work goes on in the view the engineer is in, and CAD by its name is a wish to see it (ADR-0124 amendment 4); a laminate has no views
  const href = target === "wing" ? WING_HREF : workspace(sectionOf(target)).href;
  push(target === "cad" || target === "laminate" ? href : inThisView(href, window.location.search));
}
