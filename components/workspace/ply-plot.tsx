"use client";

import { useState } from "react";
import type { Fields, PlyExtreme, PlyExtremes } from "@/lib/studio-api";
import { answerOf, BASIS_WORDS } from "@/lib/studio-answer";
import { printed } from "@/lib/studio-colors";
import { BandBars } from "./band-bars";
import { ToolGroup } from "./stage-tools";

type Stress = "along" | "across" | "shear";
const STRESSES: { id: Stress; label: string; title: string }[] = [
  { id: "along", label: "σ₁", title: "Along the fibres" }, { id: "across", label: "σ₂", title: "Across the fibres" }, { id: "shear", label: "τ₁₂", title: "Shear in the ply" }];

/** A ply's largest stress each way, as the package wrote it: its largest tension and its largest compression, or its shear of the larger
 * size; a way it has none of is left out. */
export function plyBars(extremes: PlyExtremes, stress: Stress): { ply: number; angle: number; values: number[]; /** the element of the largest of them, where it is on the model */ element: number | null }[] {
  return extremes.plies.map((p) => {
    const found = stress === "shear" ? [p.S12.largest] : stress === "along" ? [p.S11.tension, p.S11.compression] : [p.S22.tension, p.S22.compression];
    return { ply: p.ply, angle: p.angle, values: found.flatMap((x) => (x ? [x.value] : [])),
      element: found.reduce<PlyExtreme>((most, x) => (x && (!most || Math.abs(x.value) > Math.abs(most.value)) ? x : most), null)?.element ?? null };
  });
}

/** The largest stress in each ply, bottom ply first, as bars in the band under the model (ADR-0227 amendment 3): the numbers of the
 * details' table by ply, drawn. The ply that governs the answer is the brighter one. Nothing where a result has none. */
export function PlyPlot({ fields, ply = null, onPoint, onPick }: { fields: Fields;
  /** the ply the model shows; the element of the bar the pointer is on, marked on the model; and a bar pressed, its ply shown and its element read (ADR-0227 amendment 4) */
  ply?: number | null; onPoint?: (element: number | null) => void; onPick?: (element: number, ply: number) => void }) {
  const extremes = fields.summary.ply_extremes;
  const [stress, setStress] = useState<Stress>("along");
  const [over, setOver] = useState<string | null>(null);
  if (!extremes?.plies.length) return null;
  const governs = answerOf(fields)?.earliest.ply ?? null;
  const unit = fields.labels.stress ?? "";
  const read = plyBars(extremes, stress), elementOf = (id: string | null) => read.find((b) => String(b.ply) === id)?.element ?? null;
  const bars = read.map((b) => ({ id: String(b.ply), label: `${b.angle}°`, values: b.values, strong: b.ply === governs,
    said: `Ply ${b.ply} (${b.angle}°): ${b.values.length ? b.values.map((v) => printed(v)).join(" and ") : "0"} ${unit}` }));
  return (
    <figure className="band-plot" data-testid="ply-plot" data-stress={stress}>
      <figcaption><span>Largest stress in each ply <small>{STRESSES.find((s) => s.id === stress)!.title.toLowerCase()}, {BASIS_WORDS[extremes.basis]}{unit ? `, ${unit}` : ""}</small></span>
        <ToolGroup label="Which stress" value={stress} onPick={setStress} items={STRESSES} /></figcaption>
      <BandBars bars={bars} link={onPoint && onPick ? { at: over ?? (ply === null ? null : String(ply)), onAt: (id) => { setOver(id); onPoint(elementOf(id)); },
        onPick: (id) => { const element = elementOf(id); if (element !== null) onPick(element, Number(id)); } } : undefined} under="plies, bottom first" says={`Largest stress in each of the ${bars.length} plies, in ${unit}. The numbers are in the table by ply under Details.`} />
    </figure>
  );
}
