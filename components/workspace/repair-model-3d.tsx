"use client";

import { memo, useEffect, useMemo, useRef, type RefObject } from "react";
import { useThree, type ThreeEvent } from "@react-three/fiber";
import * as THREE from "three";
import type { RepairReport } from "@/lib/repair";
import type { BondValues, RepairFrame, RepairPart } from "@/lib/repair-model";
import { capOf, cellAt, edgesOf, solidOf, type Cap } from "@/lib/cut-face";
import type { RepairField } from "@/lib/repair-field";
import { BANDS } from "@/lib/part-field";
import { FitCamera, type FitView } from "@/components/studio/fit-camera";
import { EdgeLines } from "@/components/studio/edge-lines";
import { ModelCanvas } from "@/components/studio/model-canvas";
import { useModelGround } from "@/components/studio/use-model-ground";
import { cutMaterial, outsideMaterial, PART_COLORS, QUIET_COLORS, setBands, setPlain, type PartTone } from "@/components/studio/part-material";
import { useCanvasSlots } from "./canvas-slots";
import type { ModelMarksDrawn, Place } from "@/lib/model-labels";
import { cellPart, hoverWords, partPlace, type Shows } from "@/lib/repair-links";
import { Drawn, PinSync } from "./model-3d-parts";
import { ModelLabels, ModelLabelsSync } from "./model-labels";
import { useHover, type HoverStore } from "./model-mark";

/** How the repair is looked at: from its corner (the home view), straight from above, square on to the cut along the load, or close up on the
 * largest value of the result shown; `n` counts the presses, so pressing the same view again frames it again. */
export type RepairLook = { view: FitView | "peak"; n: number };

const TONES: Record<RepairReport["regions"][number]["kind"], PartTone> = { parent: "body", patch: "bonded", cover: "cover", adhesive: "adhesive", resin: "resin" };

/** One part of the repair: its outside in one plain colour behind the cut, its own face on the cut, with its solved mesh and the result's
 * colours where it has them, and its edges as black lines. */
function Part({ report, region, frame, cut, values, field, mesh, tone, dim, picked, hover, onClick }: {
  report: RepairReport; region: number; frame: RepairFrame; cut: number; values: BondValues | null; field: RepairField | null; mesh: boolean; tone: string; dim: boolean; picked: boolean;
  hover: HoverStore<RepairPart>; onClick: (event: ThreeEvent<MouseEvent>, region: number, cap: Cap | null) => void;
}) {
  const invalidate = useThree((s) => s.invalidate), dpr = useThree((s) => s.viewport.dpr);
  const over = useHover(hover, (h) => h?.part.region === region && h.part.cell === undefined && h.part.point === null);
  const block = field?.blocks.find((b) => b.region === region) ?? null;
  const solid = useMemo(() => {
    const { positions, normals } = solidOf(report, report.regions[region], frame), g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(positions, 3)); g.setAttribute("normal", new THREE.BufferAttribute(normals, 3));
    return g;
  }, [report, region, frame]);
  const cap = useMemo(() => capOf(report, region, frame, cut, block), [report, region, frame, cut, block]);
  const face = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(cap.positions, 3)); g.setAttribute("value", new THREE.BufferAttribute(cap.values, 1)); g.setAttribute("cell", new THREE.BufferAttribute(cap.corners, 2));
    return g;
  }, [cap]);
  const edges = useMemo(() => edgesOf(report, region, frame, cut), [report, region, frame, cut]);
  const outside = useMemo(() => outsideMaterial(), []), onCut = useMemo(() => cutMaterial(), []);
  useEffect(() => () => solid.dispose(), [solid]);
  useEffect(() => () => face.dispose(), [face]);
  useEffect(() => () => { outside.dispose(); onCut.dispose(); }, [outside, onCut]);
  useEffect(() => {
    setPlain(outside, tone, picked || over ? 1 : 0, dim); setPlain(onCut, tone, picked || over ? 1 : 0, dim);
    outside.uniforms.uCut.value = cut - 1e-6 * frame.b; onCut.uniforms.uMesh.value = mesh ? 1 : 0; onCut.uniforms.uPixel.value = dpr;
    setBands(onCut, BANDS, field?.low ?? 0, field?.high ?? 1);
    invalidate();
  }, [outside, onCut, tone, picked, over, dim, cut, frame, mesh, field, dpr, invalidate]);
  // the pointer passes through what is taken away in front of the cut
  const behind = useMemo(() => function (this: THREE.Mesh, ray: THREE.Raycaster, hits: THREE.Intersection[]) {
    const own: THREE.Intersection[] = [];
    THREE.Mesh.prototype.raycast.call(this, ray, own);
    for (const hit of own) if (hit.point.y > cut + 1e-6 * frame.b) hits.push(hit);
  }, [cut, frame]);
  const move = (e: ThreeEvent<PointerEvent>, on: Cap | null) => {
    if (e.pointerType === "touch") return; // a finger turns the model; a tap picks
    e.stopPropagation();
    const cell = on && e.faceIndex != null ? cellAt(on, e.faceIndex) : null, now = hover.get();
    if (cell && field) {
      const part = cellPart(values, field, region, cell.index);
      if (now?.part.region !== region || now.part.cell !== part.cell || now.at?.[0] !== cell.at[0]) hover.set({ part, at: cell.at });
    } else hover.set({ part: { region, point: null }, at: [e.point.x, e.point.y, e.point.z] });
  };
  const events = (on: Cap | null) => ({
    onClick: (e: ThreeEvent<MouseEvent>) => onClick(e, region, on),
    onPointerOver: (e: ThreeEvent<PointerEvent>) => { e.stopPropagation(); document.body.style.cursor = "pointer"; },
    onPointerMove: (e: ThreeEvent<PointerEvent>) => move(e, on),
    onPointerOut: () => { document.body.style.cursor = ""; if (hover.get()?.part.region === region) hover.set(null); },
  });
  return (
    <>
      <mesh geometry={solid} material={outside} raycast={behind} dispose={null} {...events(null)} />
      <mesh geometry={face} material={onCut} dispose={null} {...events(cap)} />
      <EdgeLines points={edges} />
    </>
  );
}

/** What the pointer is on, on the model, the graph or the list: its value and place beside a dot on the model. */
function HoverPin({ hover, report, values, shows, field, label }: { hover: HoverStore<RepairPart>; report: RepairReport; values: BondValues | null; shows: Shows; field: RepairField | null; label: RefObject<HTMLDivElement | null> }) {
  const on = useHover(hover, (h) => h);
  const words = on && report.regions[on.part.region] ? hoverWords(report, values, on.part, shows, field) : null;
  return <div ref={label} className="ml-hover" aria-hidden="true" hidden={!words} data-testid="repair-hover" data-side="right">{words ? <div><b>{words.head}</b>{words.note ? <span>{words.note}</span> : null}</div> : null}</div>;
}
function HoverSync({ hover, report, frame, values, label }: { hover: HoverStore<RepairPart>; report: RepairReport; frame: RepairFrame; values: BondValues | null; label: RefObject<HTMLDivElement | null> }) {
  const on = useHover(hover, (h) => h), invalidate = useThree((s) => s.invalidate);
  const at = useMemo(() => (on ? on.at ?? partPlace(report, frame, values, on.part) : null), [on, report, frame, values]);
  useEffect(() => { invalidate(); }, [at, invalidate]);
  return <PinSync at={at} label={label} />;
}

/** The patch repair in 3D (ADR-0158 amendment 1, ADR-0063 amendment 6): each of the engine's rectangles as a plain solid with its edges, the
 * half in front of the cut along the load taken away, and on the cut the solved mesh with each element's own value of the result shown. The
 * rest of the model has no solved value and stays plain. The thickness is drawn `frame.k` times. Drag to turn, scroll to zoom. */
export const RepairModel3D = memo(function RepairModel3D({ report, frame, values, shows, field, mesh, inside, look, marks, hover, peak, picked, onPick }: {
  report: RepairReport; frame: RepairFrame; values: BondValues | null; shows: Shows; /** what the cut shows; null for the parts' own colours */ field: RepairField | null; /** the solved mesh's lines drawn */ mesh: boolean;
  /** the patch and its cover left out, to see the bond and the steps under them */ inside: boolean; look: RepairLook;
  /** the labels, the load and what holds it, drawn over the model */
  marks: ModelMarksDrawn; hover: HoverStore<RepairPart>; /** where the result shown is largest, which the close view frames */ peak: Place | null;
  picked: RepairPart | null;
  /** a part clicked, the point on it and where the pointer was in the window; null when the background is clicked */
  onPick: (part: RepairPart | null, at: [number, number, number] | null, pointer: { x: number; y: number } | null) => void;
}) {
  const layer = useRef<HTMLDivElement>(null), hoverLabel = useRef<HTMLDivElement>(null), holder = useRef<HTMLDivElement>(null);
  const [ground] = useModelGround();
  useEffect(() => () => { document.body.style.cursor = ""; hover.set(null); }, [hover]);
  const canvas = useCanvasSlots(), cut = 0; // the plane the slice is solved on
  const zLow = Math.min(...report.regions.map((g) => g.z0)) * frame.k, zHigh = Math.max(...report.regions.map((g) => g.z1)) * frame.k;
  // the box each view frames: the repair and the panel round it (the home view), the whole panel from above, the cut along the load to a
  // quarter past the repair's edge, or the largest value close up: the thickness, and a little more than it either side
  const edge = Math.max(0, ...report.regions.filter((g) => g.kind !== "parent").map((g) => g.r1)) || frame.a;
  const reach = Math.min(frame.a, edge * 1.25), wide = Math.min(frame.a, edge * 3.2), deep = Math.min(frame.b, edge * 2.4), near = 1.1 * (zHigh - zLow);
  const [boxMin, boxMax] = look.view === "peak" && peak ? [[peak[0] - near, cut, zLow] as const, [peak[0] + near, cut, zHigh] as const]
    : look.view === "section" || look.view === "peak" ? [[-reach, cut, zLow] as const, [reach, cut, zHigh] as const]
    : look.view === "top" ? [[-frame.a, cut, zLow] as const, [frame.a, frame.b, zHigh] as const]
      : [[-wide, cut, zLow] as const, [wide, deep, zHigh] as const];
  const click = (event: ThreeEvent<MouseEvent>, region: number, cap: Cap | null) => {
    if (event.delta > 4) return; // a drag that turned the view, not a click
    event.stopPropagation();
    const cell = cap && event.faceIndex != null ? cellAt(cap, event.faceIndex) : null, pointer = { x: event.nativeEvent.clientX, y: event.nativeEvent.clientY };
    if (cell && field) onPick(cellPart(values, field, region, cell.index), cell.at, pointer);
    else onPick({ region, point: null }, [event.point.x, event.point.y, event.point.z], pointer);
  };
  const whole = picked && picked.point === null ? picked.region : null; // a part picked as a whole stands out; a point of it is marked instead
  const colours = field ? QUIET_COLORS : PART_COLORS;
  const elements = field?.blocks.reduce((n, b) => n + (b.solved && b.values ? b.values.length : 0), 0) ?? 0;
  return (
    <div ref={holder} className="mc studio-canvas repair-model" data-testid="repair-model" data-ground={ground} data-drawn="false" data-inside={inside ? "true" : "false"} data-elements={elements}
      data-colour={field ? shows : "none"} data-source={values?.source ?? "none"} data-picked={picked ? report.regions[picked.region]?.name ?? "" : ""} data-view={look.view}>
      <ModelCanvas size={Math.max(frame.a, frame.b)} onMissed={() => onPick(null, null, null)}>
        {report.regions.map((g, region) => (inside && (g.kind === "patch" || g.kind === "cover") ? null : (
          <Part key={region} report={report} region={region} frame={frame} cut={cut} values={values} field={field} mesh={mesh} tone={colours[TONES[g.kind]]} dim={whole !== null && whole !== region} picked={whole === region} hover={hover} onClick={click} />
        )))}
        <FitCamera at={`${frame.a}|${frame.b}|${frame.k}|${look.view}|${look.n}`} view={look.view === "peak" ? "section" : look.view} min={boxMin} max={boxMax} free={canvas?.free ?? null} />
        <ModelLabelsSync marks={marks} layer={layer} free={canvas?.free ?? null} />
        <HoverSync hover={hover} report={report} frame={frame} values={values} label={hoverLabel} />
        <Drawn frame={holder} />
      </ModelCanvas>
      {/* the words over the model, page elements moved with the view at every frame drawn */}
      <ModelLabels marks={marks} layer={layer} />
      <HoverPin hover={hover} report={report} values={values} shows={shows} field={field} label={hoverLabel} />
    </div>
  );
});
