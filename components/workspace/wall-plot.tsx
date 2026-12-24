"use client";

import { shown } from "@/lib/wing";
import { ratioText } from "@/lib/part-page";
import type { PartMap, PartResult } from "@/lib/studio-api";
import type { ComponentProps } from "react";
import { BandBars, type Bar } from "./band-bars";

/** Each wall's strength used, in the order the part has them: 100 over its lowest strength ratio, as the colours on the part read it. A
 * wall whose ratio is not known has no bar, and says so. The one the answer is of is the first of the lowest ratios. */
export function wallBars(result: PartResult, map: PartMap): Bar[] {
  const ratios = result.walls.map((w) => w.lowest_strength_ratio).filter((r): r is number => r !== null && Number.isFinite(r) && r > 0);
  const lowest = ratios.length ? Math.min(...ratios) : null;
  let found = false;
  return result.walls.map((w) => {
    const r = w.lowest_strength_ratio, known = r !== null && Number.isFinite(r) && r > 0;
    const strong = known && r === lowest && !found;
    if (strong) found = true;
    const name = map.walls.find((m) => m.id === w.id)?.name;
    return { id: w.id, label: w.id, values: known ? [100 / r] : [], strong,
      said: `${w.id}${name ? ` (${name})` : ""}: ${known ? `${shown(100 / r, 3)} %, strength ratio ${ratioText(r)}` : "no strength ratio"}` };
  });
}

/** The strength used in each wall as bars in the band under the part (ADR-0227 amendment 3): the numbers of the details' table by wall,
 * drawn. Nothing for a part of one wall or a result with no ratio. */
export function WallPlot({ result, map, link }: { result: PartResult; map: PartMap; link?: ComponentProps<typeof BandBars>["link"] }) {
  const bars = wallBars(result, map);
  if (bars.length < 2 || !bars.some((b) => b.values.length)) return null;
  return (
    <figure className="band-plot" data-testid="wall-plot">
      <figcaption><span>Strength used in each wall <small>its weakest ply, %</small></span></figcaption>
      <BandBars bars={bars} link={link} under="walls" says={`Strength used in each of the ${bars.length} walls, in percent. The strength ratios are in the table by wall under Details.`} />
    </figure>
  );
}
