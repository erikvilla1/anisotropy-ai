"use client";

import { useState } from "react";
import type { Fields, PlyExtremes } from "@/lib/studio-api";
import { answerOf, BASIS_WORDS } from "@/lib/studio-answer";
import { printed } from "@/lib/studio-colors";
import { BandBars } from "./band-bars";
import { ToolGroup } from "./stage-tools";

type Stress = "along" | "across" | "shear";
const STRESSES: { id: Stress; label: string; title: string }[] = [
  { id: "along", label: "σ₁", title: "Along the fibres" }, { id: "across", label: "σ₂", title: "Across the fibres" }, { id: "shear", label: "τ₁₂", title: "Shear in the ply" }];

/** A ply's largest stress each way, as the package wrote it: its largest tension and its largest compression, or its shear of the larger
 * size; a way it has none of is left out. */
export function plyBars(extremes: PlyExtremes, stress: Stress): { ply: number; angle: number; values: number[] }[] {
  return extremes.plies.map((p) => {
    const found = stress === "shear" ? [p.S12.largest] : stress === "along" ? [p.S11.tension, p.S11.compression] : [p.S22.tension, p.S22.compression];
    return { ply: p.ply, angle: p.angle, values: found.flatMap((x) => (x ? [x.value] : [])) };
  });
}

/** The largest stress in each ply, bottom ply first, as bars in the band under the model (ADR-0227 amendment 3): the numbers of the
 * details' table by ply, drawn. The ply that governs the answer is the brighter one. Nothing where a result has none. */
export function PlyPlot({ fields }: { fields: Fields }) {
  const extremes = fields.summary.ply_extremes;
  const [stress, setStress] = useState<Stress>("along");
  if (!extremes?.plies.length) return null;
  const governs = answerOf(fields)?.earliest.ply ?? null;
  const unit = fields.labels.stress ?? "";
  const bars = plyBars(extremes, stress).map((b) => ({ id: String(b.ply), label: `${b.angle}°`, values: b.values, strong: b.ply === governs,
    said: `Ply ${b.ply} (${b.angle}°): ${b.values.length ? b.values.map((v) => printed(v)).join(" and ") : "0"} ${unit}` }));
  return (
    <figure className="band-plot" data-testid="ply-plot" data-stress={stress}>
      <figcaption><span>Largest stress in each ply <small>{STRESSES.find((s) => s.id === stress)!.title.toLowerCase()}, {BASIS_WORDS[extremes.basis]}{unit ? `, ${unit}` : ""}</small></span>
        <ToolGroup label="Which stress" value={stress} onPick={setStress} items={STRESSES} /></figcaption>
      <BandBars bars={bars} under="plies, bottom first" says={`Largest stress in each of the ${bars.length} plies, in ${unit}. The numbers are in the table by ply under Details.`} />
    </figure>
  );
}
