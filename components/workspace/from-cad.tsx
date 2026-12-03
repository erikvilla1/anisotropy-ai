"use client";

import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { fromCadRows } from "@/lib/model-tree";
import type { StudioForm } from "@/lib/studio-form";
import { workspace } from "@/lib/workspaces";

/** The coupon's Geometry tab on FEA's model tree once CAD holds the part's sizes (ADR-0154): the sizes CAD sent, read here, each as written
 * or, in grey, as the standard chose it; Edit in CAD, which opens CAD on this same project; and the one zone FEA fills, the laminate,
 * with the material and the layup below. Nothing here changes a size. While a run is going, CAD waits. */
export function FromCad({ form, inUse, standard, busy }: { form: StudioForm; inUse: Record<string, string>; standard: boolean; busy: boolean }) {
  const rows = fromCadRows(form, inUse);
  // with no standard, a size left blank is one CAD still has to give; under one, the standard's, shown once the setup is checked
  const none = !standard && rows.every((r) => r.text === null);
  const label = <>Edit in CAD <ArrowUpRight size={13} aria-hidden="true" /></>;
  return (
    <div className="ws-from-cad" data-testid="geometry-from-cad">
      <div className="ws-from-cad-head">
        <p className="ws-tree-caption">From CAD</p>
        {busy ? <span aria-disabled="true" title="CAD opens once the run has ended" data-testid="edit-in-cad">{label}</span>
          : <Link href={workspace("cad").href} className="studio-text-button" data-testid="edit-in-cad">{label}</Link>}
      </div>
      {none ? <p className="studio-hint" data-testid="from-cad-none">
        No size yet: give the part its length and width{rows.some((r) => r.key === "hole_diameter") ? " and its hole" : ""} in CAD.</p> : (
        <dl className="ws-tree-values" aria-label="Sizes from CAD">
          {rows.map((r) => (
            <div key={r.key} data-key={r.key} data-chosen={r.chosen}>
              <dt>{r.label}</dt>
              <dd>{r.text ?? (standard ? <span className="ws-tree-est" title="Chosen by the standard when the setup is checked">standard</span> : "–")}
                {r.chosen ? <span className="ws-tree-est" title="Chosen by the standard"> std.</span> : null}</dd>
            </div>
          ))}
        </dl>
      )}
      <p className="studio-hint" data-testid="from-cad-zones">The part is one zone, the laminate: FEA fills it with the material and the layup below.</p>
    </div>
  );
}
