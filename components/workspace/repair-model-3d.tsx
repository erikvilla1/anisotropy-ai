"use client";

import { memo, useEffect, useMemo, useRef, type RefObject } from "react";
import { useFrame, useThree, type ThreeEvent } from "@react-three/fiber";
import * as THREE from "three";
import type { RepairReport } from "@/lib/repair";
import type { BondValues, RepairFrame, RepairPart } from "@/lib/repair-model";
import { capOf, cellAt, edgesOf, solidOf, type Cap } from "@/lib/cut-face";
import type { RepairField } from "@/lib/repair-field";
import { BANDS } from "@/lib/part-field";
import { FitCamera, type FitView } from "@/components/studio/fit-camera";
import { EdgeLines } from "@/components/studio/edge-lines";
import { ModelCanvas } from "@/components/studio/model-canvas";
import { Mover, reducedMotion, type Moving } from "@/components/studio/motion";
import { useModelGround } from "@/components/studio/use-model-ground";
import { cutMaterial, outsideMaterial, PART_COLORS, QUIET_COLORS, setBands, setTone, type PartTone } from "@/components/studio/part-material";
import { isWhole, liftsOf } from "@/lib/repair-view";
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
 * colours where it has them, and its edges as black lines. It goes up by `up` as far as the parts are pulled apart, and its colour to its quiet tone as the
 * result's come in, a step for each picture (`now`). */
function Part({ report, region, frame, cut, up, now, values, field, mesh, tone, dim, picked, hover, onClick }: {
  report: RepairReport; region: number; frame: RepairFrame; cut: number; up: number; now: RefObject<Moving>; values: BondValues | null; field: RepairField | null; mesh: boolean; tone: PartTone; dim: boolean; picked: boolean;
  hover: HoverStore<RepairPart>; onClick: (event: ThreeEvent<MouseEvent>, region: number, cap: Cap | null) => void;
}) {
  const invalidate = useThree((s) => s.invalidate), dpr = useThree((s) => s.viewport.dpr), lifted = useRef<THREE.Group>(null);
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
    for (const m of [outside, onCut]) { m.uniforms.uPicked.value = picked || over ? 1 : 0; m.uniforms.uDim.value = dim ? 1 : 0; }
    outside.uniforms.uCut.value = cut - 1e-6 * frame.b; onCut.uniforms.uPixel.value = dpr;
    setBands(onCut, BANDS, field?.low ?? 0, field?.high ?? 1);
    invalidate();
  }, [outside, onCut, picked, over, dim, cut, frame, field, dpr, invalidate]);
  useEffect(() => { invalidate(); }, [tone, mesh, up, invalidate]);
  useFrame(() => {
    const { apart, show } = now.current;
    if (lifted.current) lifted.current.position.z = up * apart;
    for (const m of [outside, onCut]) setTone(m, PART_COLORS[tone], QUIET_COLORS[tone], show);
    onCut.uniforms.uShow.value = show; onCut.uniforms.uMesh.value = mesh ? show : 0;
  });
  // the pointer passes through what is taken away in front of the cut
  const behind = useMemo(() => function (this: THREE.Mesh, ray: THREE.Raycaster, hits: THREE.Intersection[]) {
    const own: THREE.Intersection[] = [];
    THREE.Mesh.prototype.raycast.call(this, ray, own);
    for (const hit of own) if (hit.point.y > cut + 1e-6 * frame.b) hits.push(hit);
  }, [cut, frame]);
  const move = (e: ThreeEvent<PointerEvent>, on: Cap | null) => {
    if (e.pointerType === "touch") return; // a finger turns the model; a tap picks
    e.stopPropagation();
    const cell = on && e.faceIndex != null ? cellAt(on, e.faceIndex) : null, was = hover.get();
    if (cell && field) {
      const part = cellPart(values, field, region, cell.index);
      if (was?.part.region !== region || was.part.cell !== part.cell || was.at?.[0] !== cell.at[0]) hover.set({ part, at: cell.at });
    } else hover.set({ part: { region, point: null }, at: [e.point.x, e.point.y, e.point.z - up * now.current.apart] });
  };
  const events = (on: Cap | null) => ({
    onClick: (e: ThreeEvent<MouseEvent>) => onClick(e, region, on),
    onPointerOver: (e: ThreeEvent<PointerEvent>) => { e.stopPropagation(); document.body.style.cursor = "pointer"; },
    onPointerMove: (e: ThreeEvent<PointerEvent>) => move(e, on),
    onPointerOut: () => { document.body.style.cursor = ""; if (hover.get()?.part.region === region) hover.set(null); },
  });
  return (
    <group ref={lifted}>
      <mesh geometry={solid} material={outside} raycast={behind} dispose={null} {...events(null)} />
      <mesh geometry={face} material={onCut} dispose={null} {...events(cap)} />
      <EdgeLines points={edges} />
    </group>
  );
}

/** What the pointer is on, on the model, the graph or the list: its value and place beside a dot on the model. */
function HoverPin({ hover, report, values, shows, field, label }: { hover: HoverStore<RepairPart>; report: RepairReport; values: BondValues | null; shows: Shows; field: RepairField | null; label: RefObject<HTMLDivElement | null> }) {
  const on = useHover(hover, (h) => h);
  const words = on && report.regions[on.part.region] ? hoverWords(report, values, on.part, shows, field) : null;
  return <div ref={label} className="ml-hover" aria-hidden="true" hidden={!words} data-testid="repair-hover" data-side="right">{words ? <div><b>{words.head}</b>{words.note ? <span>{words.note}</span> : null}</div> : null}</div>;
}
function HoverSync({ hover, report, frame, values, cut, up, label }: { hover: HoverStore<RepairPart>; report: RepairReport; frame: RepairFrame; values: BondValues | null; cut: number; up: (part?: number) => number; label: RefObject<HTMLDivElement | null> }) {
  const on = useHover(hover, (h) => h), invalidate = useThree((s) => s.invalidate);
  const at = useMemo(() => (on ? on.at ?? partPlace(report, frame, values, on.part, cut) : null), [on, report, frame, values, cut]);
  useEffect(() => { invalidate(); }, [at, invalidate]);
  return <PinSync at={at} up={() => (on ? up(on.part.region) : 0)} label={label} />;
}

/** The patch repair in 3D (ADR-0158 amendment 1, ADR-0063 amendment 6): each of the engine's rectangles as a plain solid with its edges, the
 * half in front of the cut along the load taken away, and on the cut the solved mesh with each element's own value of the result shown. The
 * rest of the model has no solved value and stays plain. The cut stands at `cut`, plain anywhere but the middle, and `apart` lifts each part
 * in the order they are stacked (ADR-0158 amendment 2). The thickness is drawn `frame.k` times. Drag to turn, scroll to zoom. */
export const RepairModel3D = memo(function RepairModel3D({ report, frame, values, shows, field, mesh, inside, cut, apart, look, marks, hover, peak, picked, onPick }: {
  report: RepairReport; frame: RepairFrame; values: BondValues | null; shows: Shows; /** what the cut shows; null for the parts' own colours */ field: RepairField | null; /** the solved mesh's lines drawn */ mesh: boolean;
  /** the patch and its cover left out, to see the bond and the steps under them */ inside: boolean; /** the plane cut on: 0, the middle, is the solved one */ cut: number; /** how far the parts are pulled apart, 0 to 1 */ apart: number; look: RepairLook;
  /** the labels, the load and what holds it, drawn over the model */
  marks: ModelMarksDrawn; hover: HoverStore<RepairPart>; /** where the result shown is largest, which the close view frames */ peak: Place | null;
  picked: RepairPart | null;
  /** a part clicked, the point on it and where the pointer was in the window; null when the background is clicked */
  onPick: (part: RepairPart | null, at: [number, number, number] | null, pointer: { x: number; y: number } | null) => void;
}) {
  const layer = useRef<HTMLDivElement>(null), hoverLabel = useRef<HTMLDivElement>(null), holder = useRef<HTMLDivElement>(null);
  const [ground] = useModelGround();
  useEffect(() => () => { document.body.style.cursor = ""; hover.set(null); }, [hover]);
  const canvas = useCanvasSlots();
  // what moves: the colours come in as the model is first shown with a result, as from its CAD page, and go with it
  const now = useRef<Moving>({ apart, show: field && reducedMotion() ? 1 : 0 }), busy = useRef({ parts: true, view: false });
  const say = (what: "parts" | "view") => (moving: boolean) => { busy.current[what] = moving; if (holder.current) holder.current.dataset.moving = String(busy.current.parts || busy.current.view); };
  const lifts = useMemo(() => liftsOf(report, frame), [report, frame]), most = Math.max(0, ...lifts), up = (part?: number) => (part === undefined ? most : lifts[part] ?? 0) * now.current.apart;
  const zLow = Math.min(...report.regions.map((g) => g.z0)) * frame.k, zHigh = Math.max(...report.regions.map((g) => g.z1)) * frame.k + (apart > 0 ? most : 0);
  // the box each view frames: the repair and the panel round it (the home view), the whole panel from above, the cut along the load to a
  // quarter past the repair's edge, or the largest value close up: the thickness, and a little more than it either side
  const edge = Math.max(0, ...report.regions.filter((g) => g.kind !== "parent").map((g) => g.r1)) || frame.a;
  const reach = Math.min(frame.a, edge * 1.25), wide = Math.min(frame.a, edge * 3.2), deep = Math.min(frame.b, edge * 2.4), near = 1.1 * (zHigh - zLow), whole = isWhole(frame, cut), front = whole ? -deep : 0;
  const [boxMin, boxMax] = look.view === "peak" && peak ? [[peak[0] - near, 0, zLow] as const, [peak[0] + near, 0, zHigh] as const]
    : look.view === "section" || look.view === "peak" ? [[-reach, 0, zLow] as const, [reach, 0, zHigh] as const]
    : look.view === "top" ? [[-frame.a, whole ? -frame.b : 0, zLow] as const, [frame.a, frame.b, zHigh] as const]
      : [[-wide, front, zLow] as const, [wide, deep, zHigh] as const];
  const click = (event: ThreeEvent<MouseEvent>, region: number, cap: Cap | null) => {
    if (event.delta > 4) return; // a drag that turned the view, not a click
    event.stopPropagation();
    const cell = cap && event.faceIndex != null ? cellAt(cap, event.faceIndex) : null, pointer = { x: event.nativeEvent.clientX, y: event.nativeEvent.clientY };
    if (cell && field) onPick(cellPart(values, field, region, cell.index), cell.at, pointer);
    else onPick({ region, point: null }, [event.point.x, event.point.y, event.point.z - up(region)], pointer);
  };
  const single = picked && picked.point === null ? picked.region : null; // a part picked as a whole stands out; a point of it is marked instead
  const elements = field?.blocks.reduce((n, b) => n + (b.solved && b.values ? b.values.length : 0), 0) ?? 0;
  return (
    <div ref={holder} className="mc studio-canvas repair-model" data-testid="repair-model" data-ground={ground} data-drawn="false" data-inside={inside ? "true" : "false"} data-elements={elements}
      data-colour={field ? shows : "none"} data-source={values?.source ?? "none"} data-cut={whole ? "none" : String(Number(cut.toPrecision(4)))} data-apart={apart} data-moving="true" data-picked={picked ? report.regions[picked.region]?.name ?? "" : ""} data-view={look.view}>
      <ModelCanvas size={Math.max(frame.a, frame.b)} onMissed={() => onPick(null, null, null)}>
        <Mover to={{ apart, show: field ? 1 : 0 }} now={now} onMove={say("parts")} />
        {report.regions.map((g, region) => (inside && (g.kind === "patch" || g.kind === "cover") ? null : (
          <Part key={region} report={report} region={region} frame={frame} cut={cut} up={lifts[region]} now={now} values={values} field={field} mesh={mesh} tone={TONES[g.kind]} dim={single !== null && single !== region} picked={single === region} hover={hover} onClick={click} />
        )))}
        <FitCamera at={`${frame.a}|${frame.b}|${frame.k}|${look.view}|${look.n}|${whole}|${apart > 0}`} look={`${look.view}|${look.n}`} onGlide={say("view")} view={look.view === "peak" ? "section" : look.view} min={boxMin} max={boxMax} free={canvas?.free ?? null} />
        <ModelLabelsSync marks={marks} layer={layer} free={canvas?.free ?? null} up={up} />
        <HoverSync hover={hover} report={report} frame={frame} values={values} cut={cut} up={up} label={hoverLabel} />
        <Drawn frame={holder} />
      </ModelCanvas>
      {/* the words over the model, page elements moved with the view at every frame drawn */}
      <ModelLabels marks={marks} layer={layer} />
      <HoverPin hover={hover} report={report} values={values} shows={shows} field={field} label={hoverLabel} />
    </div>
  );
});
