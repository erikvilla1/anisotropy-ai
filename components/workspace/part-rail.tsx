"use client";

import { useMemo } from "react";
import { partTree } from "@/lib/one-tree";
import { damageTree, damageWaiting, notSince } from "@/lib/part-damage";
import { DRAWN_FILE_NAME } from "@/lib/part-start";
import { REBUILT_WITHIN_MM } from "@/lib/rebuilt-part";
import { ModelTree, type TreeNames } from "./one-tree";
import { usePart } from "./part-context";
import { PartFilePicker, PartForget } from "./part-stage";
import { SizeLimitsCard } from "./part-size-limits";

/** The names the part's tests knew the tree's lists and rows by before it was the one tree. */
const NAMES: TreeNames = { geometry: { list: "part-tree-walls", row: "data-wall" }, materials: { list: "part-tree-materials", row: "data-material" },
  layups: { list: "part-tree-regions", row: "data-region" }, connections: { list: "part-tree-connections", row: "data-connection" }, supports: { list: "part-tree-supports", row: "data-support" },
  loads: { list: "part-tree-loads", row: "data-load" }, reads: { list: "part-tree-probes", row: "data-probe" },
  analysis: { list: "part-tree-analysis", row: "data-analysis" }, design: { list: "part-tree-design", row: "data-size" }, damage: { list: "part-tree-damage", row: "data-damage" } };

/** The part's model tree (ADR-0172), read-only, drawn as the one tree (ADR-0206 amendment 4): the part as the file was read, then what
 * the approved plans left, each with where it came from, then what a plan proposes and nobody approved yet. It changes only by a plan
 * approved in the chat. */
export function PartRail() {
  const { map, file, setup, check, sources, proposals, libraryDesign, damage, damageApart, inches, takeDesign, leaveDesign } = usePart();
  // damage whose answer is not the one shown stays listed, and says so; its patch, sized for the part as it was, does not (ADR-0237 amendment 1)
  const damaged = useMemo(() => damageTree(damageApart?.is === "left_out" ? { ...damageApart, result: null, note: "Not in the answer shown" }
    : damage ? { asked: damage.asked, result: damageApart ? null : damage.job.result, inches: damage.said.inches, note: damageApart?.is === "changed" ? notSince(damageApart.what) : null }
      : null, damageWaiting(proposals, inches), map), [damage, damageApart, proposals, map, inches]);
  const tree = useMemo(() => (map ? partTree({ map, setup, check, fileName: file?.name ?? null, drawn: file?.name === DRAWN_FILE_NAME, sources, proposals, design: libraryDesign, damage: damaged, inches }) : null),
    [map, setup, check, file, sources, proposals, libraryDesign, damaged]);
  if (!tree) {
    return (
      <div className="studio-form ws-rail-panels ws-tree" data-testid="part-rail">
        <div className="ws-tree-head"><p className="ws-setup-line" data-state="none">Bring a part as a STEP file: its walls are listed here as they are read.</p></div>
      </div>
    );
  }
  return <ModelTree tree={tree} testId="part-rail" names={NAMES} under={{ geometry: <div className="studio-buttons"><PartFilePicker compact /><PartForget /></div>,
    // a design the library proposes waits for the engineer's word (ADR-0215): taken, the model names it; left, it names none
    design: libraryDesign?.proposed ? (
      <div className="part-design-offer" data-testid="part-design-offer">
        <p className="studio-hint">{libraryDesign.from === "file"
          ? `The CAD agent rebuilt your file as named sizes and drew it again: it is your part to within ${REBUILT_WITHIN_MM} mm.`
          : "The CAD agent matched your file to a design of the library and read these sizes off it."}</p>
        <div className="studio-buttons">
          <button type="button" className="studio-text-button" onClick={takeDesign} data-testid="part-design-take">Use these named sizes</button>
          <button type="button" className="studio-text-button" onClick={leaveDesign} data-testid="part-design-leave">{libraryDesign.from === "file" ? "Not now" : "Not this design"}</button>
        </div>
      </div>
    ) : <SizeLimitsCard /> }} />;
}
