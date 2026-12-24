"use client";

import { memo, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useThree, type ThreeEvent } from "@react-three/fiber";
import { Grid, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import type { RepairReport } from "@/lib/repair";
import {
  peelRgb, plainRgb, repairMeshes, scaleTops, shearRgb, type BondValues, type RepairFrame, type RepairMesh, type RepairPart,
} from "@/lib/repair-model";
import { FitCamera, type FitView } from "@/components/studio/fit-camera";
import { WebGLMissing, webglAvailable } from "@/components/studio/webgl-missing";
import { useCanvasSlots } from "./canvas-slots";
import type { ModelMarksDrawn, Place } from "@/lib/model-labels";
import { hoverWords, partPlace } from "@/lib/repair-links";
import { Drawn, niceStep, PinSync } from "./model-3d-parts";
import { ModelLabels, ModelLabelsSync } from "./model-labels";
import { useHover, type HoverStore } from "./model-mark";

/** How the repair is looked at: the whole panel (the home view), straight from above, square on to the cut along the load, or close up on
 * the peak of the result shown; `n` counts the presses, so pressing the same view again frames it again. */
export type RepairLook = { view: FitView | "peak"; n: number };
export type RepairColour = "shear" | "peel";

/** The colours of a part's corners: the adhesive's bands on the cut along the load by their own point's value, everything else plain. */
function cornerColours(mesh: RepairMesh, report: RepairReport, values: BondValues | null, colour: RepairColour, tops: { shear: number; peel: number | null }): Float32Array {
  const line = values?.lines.find((l) => l.region === mesh.region) ?? null;
  const plain = plainRgb(report, mesh.region);
  const colours = new Float32Array(mesh.positions.length);
  const c = new THREE.Color();
  for (let t = 0; t < mesh.points.length; t++) {
    const p = mesh.points[t];
    let rgb = plain;
    if (line && p >= 0) {
      if (colour === "peel") rgb = line.peel && tops.peel ? peelRgb(line.peel[p], tops.peel) : plain;
      else rgb = shearRgb(line.shear[p], tops.shear);
    }
    c.setRGB(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, THREE.SRGBColorSpace);
    for (let k = 0; k < 3; k++) { const v = mesh.index[3 * t + k]; colours[3 * v] = c.r; colours[3 * v + 1] = c.g; colours[3 * v + 2] = c.b; }
  }
  return colours;
}

/** The point of its bond line a triangle under the pointer belongs to, or null off the cut. */
const pointOf = (mesh: RepairMesh, face: number | null | undefined): number | null => { const p = face == null ? -1 : mesh.points[face]; return p >= 0 ? p : null; };

function Part({ mesh, colours, faded, picked, onClick, hover }: {
  mesh: RepairMesh; colours: Float32Array; faded: boolean; picked: boolean; onClick: (event: ThreeEvent<MouseEvent>, mesh: RepairMesh) => void; hover: HoverStore<RepairPart>;
}) {
  const over = useHover(hover, (h) => h?.part.region === mesh.region);
  const geometry = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(mesh.positions, 3));
    g.setAttribute("color", new THREE.BufferAttribute(colours, 3));
    g.setIndex(new THREE.BufferAttribute(mesh.index, 1));
    g.computeVertexNormals();
    return g;
  }, [mesh, colours]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  return (
    <mesh geometry={geometry} onClick={(e) => onClick(e, mesh)} raycast={faded ? () => null : undefined} renderOrder={faded ? 2 : 0}
      onPointerOver={(e) => { e.stopPropagation(); document.body.style.cursor = "pointer"; }}
      onPointerMove={(e) => {
        if (e.pointerType === "touch") return; // a finger turns the model; a tap picks
        e.stopPropagation();
        const point = pointOf(mesh, e.faceIndex), now = hover.get();
        if (now?.part.region !== mesh.region || now.part.point !== point) hover.set({ part: { region: mesh.region, point }, at: point === null ? [e.point.x, e.point.y, e.point.z] : null });
      }}
      onPointerOut={() => { document.body.style.cursor = ""; if (hover.get()?.part.region === mesh.region) hover.set(null); }}>
      <meshStandardMaterial vertexColors side={THREE.DoubleSide} roughness={0.62} metalness={0} transparent={faded} opacity={faded ? (over || picked ? 0.5 : 0.12) : 1}
        depthWrite={!faded} emissive={picked || over ? "#ffffff" : "#000000"} emissiveIntensity={picked ? 0.2 : over ? 0.12 : 0} />
    </mesh>
  );
}

/** What the pointer is on, on the model, the graph or the list: its value and place beside a dot on the model. */
function HoverPin({ hover, report, frame, values, colour, label }: { hover: HoverStore<RepairPart>; report: RepairReport; frame: RepairFrame; values: BondValues | null; colour: RepairColour; label: React.RefObject<HTMLDivElement | null> }) {
  const on = useHover(hover, (h) => h);
  const words = on && report.regions[on.part.region] ? hoverWords(report, values, on.part, colour) : null;
  return <div ref={label} className="ml-hover" aria-hidden="true" hidden={!words} data-testid="repair-hover" data-side="right">{words ? <div><b>{words.head}</b>{words.note ? <span>{words.note}</span> : null}</div> : null}</div>;
}
function HoverSync({ hover, report, frame, values, label }: { hover: HoverStore<RepairPart>; report: RepairReport; frame: RepairFrame; values: BondValues | null; label: React.RefObject<HTMLDivElement | null> }) {
  const on = useHover(hover, (h) => h), invalidate = useThree((s) => s.invalidate);
  const at = useMemo(() => (on ? on.at ?? partPlace(report, frame, values, on.part) : null), [on, report, frame, values]);
  useEffect(() => { invalidate(); }, [at, invalidate]);
  return <PinSync at={at} label={label} />;
}

/** The patch repair in 3D (results plan, slice 4; ADR-0158): the engine's rectangles of the slice swept into the panel, its laminate,
 * patch, cover and adhesive, a quarter cut away; the bond's values coloured only on the cut along the load, the plane the slice is; the
 * thickness drawn `frame.k` times; the peaks marked; the patch and cover set aside to see inside; a part clicked named with its own
 * values (`partWords`). Drag to turn, scroll to zoom. */
export const RepairModel3D = memo(function RepairModel3D({ report, frame, values, colour, inside, look, marks, hover, peak, picked, onPick }: {
  report: RepairReport; frame: RepairFrame; values: BondValues | null; colour: RepairColour; inside: boolean; look: RepairLook;
  /** the labels, the load and what holds it, drawn over the model */
  marks: ModelMarksDrawn; hover: HoverStore<RepairPart>; /** where the result shown is largest, which the close view frames */ peak: Place | null;
  picked: RepairPart | null;
  /** a part clicked, the point on it and where the pointer was in the window; null when the background is clicked */
  onPick: (part: RepairPart | null, at: [number, number, number] | null, pointer: { x: number; y: number } | null) => void;
}) {
  const layer = useRef<HTMLDivElement>(null);
  const hoverLabel = useRef<HTMLDivElement>(null);
  const holder = useRef<HTMLDivElement>(null);
  const [webgl, setWebgl] = useState<boolean | null>(null);
  useEffect(() => { setWebgl(webglAvailable()); }, []);
  useEffect(() => () => { document.body.style.cursor = ""; hover.set(null); }, [hover]);
  const canvas = useCanvasSlots();
  const meshes = useMemo(() => repairMeshes(report, frame, values), [report, frame, values]);
  const tops = useMemo(() => scaleTops(values), [values]);
  const colours = useMemo(() => meshes.map((m) => cornerColours(m, report, values, colour, tops)), [meshes, report, values, colour, tops]);
  if (webgl === false) return <WebGLMissing />;
  if (webgl === null) return <div className="studio-scene-loading" role="status">Loading the 3D view…</div>;
  const zLow = Math.min(...report.regions.map((g) => g.z0)) * frame.k, zHigh = Math.max(...report.regions.map((g) => g.z1)) * frame.k;
  // the box each view frames: the repair and the panel round it (the home view, as the mockup's), the whole panel from above, or the cut
  // along the load from the middle to a quarter past the repair's edge
  const edge = Math.max(0, ...report.regions.filter((g) => g.kind !== "parent").map((g) => g.r1)) || frame.a;
  const reach = Math.min(frame.a, edge * 1.25), wide = Math.min(frame.a, edge * 3.2), deep = Math.min(frame.b, edge * 2.4);
  const near = 1.1 * (zHigh - zLow); // the close view: the thickness, and a little more than it either side of the peak
  const [boxMin, boxMax] = look.view === "peak" && peak ? [[peak[0] - near, 0, zLow] as const, [peak[0] + near, 0, zHigh] as const]
    : look.view === "section" || look.view === "peak" ? [[0, 0, zLow] as const, [reach, 0, zHigh] as const]
    : look.view === "top" ? [[-frame.a, -frame.b, zLow] as const, [frame.a, frame.b, zHigh] as const]
      : [[-wide, -deep, zLow] as const, [wide, deep, zHigh] as const];
  const size = Math.max(frame.a, frame.b);
  const cell = niceStep(size / 10);
  const click = (event: ThreeEvent<MouseEvent>, mesh: RepairMesh) => {
    if (event.delta > 4) return; // a drag that turned the view, not a click
    event.stopPropagation();
    const at: [number, number, number] = [event.point.x, event.point.y, event.point.z];
    onPick({ region: mesh.region, point: pointOf(mesh, event.faceIndex) }, at, { x: event.nativeEvent.clientX, y: event.nativeEvent.clientY });
  };
  return (
    <div ref={holder} className="studio-canvas wing-model repair-model" data-testid="repair-model" data-drawn="false" data-inside={inside ? "true" : "false"}
      data-colour={colour} data-source={values?.source ?? "none"} data-picked={picked ? report.regions[picked.region]?.name ?? "" : ""} data-view={look.view}>
      <Canvas frameloop="demand" dpr={[1, 2]} gl={{ toneMapping: THREE.ACESFilmicToneMapping }}
        camera={{ position: [frame.a * 1.6, -frame.a * 2.4, frame.a * 1.4], up: [0, 0, 1], fov: 32, near: size / 2000, far: size * 40 }}
        onPointerMissed={() => onPick(null, null, null)}>
        <ambientLight intensity={0.75} />
        <hemisphereLight args={["#dfe6f0", "#1a1c20", 0.6]} position={[0, 0, 1]} />
        <directionalLight position={[frame.a, -2 * frame.a, 3 * frame.a]} intensity={1.5} />
        <directionalLight position={[-frame.a, frame.a, frame.a]} intensity={0.35} />
        <Grid position={[0, 0, zLow - 0.06 * size]} rotation={[Math.PI / 2, 0, 0]} args={[1, 1]} infiniteGrid fadeDistance={4 * size} fadeStrength={1.6}
          cellSize={cell} sectionSize={5 * cell} cellThickness={0.6} sectionThickness={1} cellColor="#202226" sectionColor="#30333a" raycast={() => null} />
        {meshes.map((mesh, i) => (
          <Part key={mesh.region} mesh={mesh} colours={colours[i]} faded={inside && mesh.inside} picked={picked?.region === mesh.region} onClick={click} hover={hover} />
        ))}
        <OrbitControls makeDefault target={[0, 0, 0]} enableDamping={false} />
        <FitCamera at={`${frame.a}|${frame.b}|${frame.k}|${look.view}|${look.n}`} view={look.view === "peak" ? "section" : look.view} min={boxMin} max={boxMax} free={canvas?.free ?? null} />
        <ModelLabelsSync marks={marks} layer={layer} free={canvas?.free ?? null} />
        <HoverSync hover={hover} report={report} frame={frame} values={values} label={hoverLabel} />
        <Drawn frame={holder} />
      </Canvas>
      {/* the words over the model, page elements moved with the view at every frame drawn */}
      <ModelLabels marks={marks} layer={layer} />
      <HoverPin hover={hover} report={report} frame={frame} values={values} colour={colour} label={hoverLabel} />
    </div>
  );
});
