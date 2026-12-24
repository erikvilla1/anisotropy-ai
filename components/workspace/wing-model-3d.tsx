"use client";

import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { Canvas, useThree, type ThreeEvent } from "@react-three/fiber";
import { Grid, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import type { WingReport, WingViews } from "@/lib/wing";
import {
  caseShape, deformed, marginRgb, NO_LOAD_RGB, NOT_WORKED_RGB, stationAt, wingMeshes, type WingMesh, type WingPart,
} from "@/lib/wing-model";
import { FitCamera } from "@/components/studio/fit-camera";
import { WebGLMissing, webglAvailable } from "@/components/studio/webgl-missing";
import { useCanvasSlots } from "./canvas-slots";
import { stationOf, wingHover, wingMarks, wingSpot, type WingPlace } from "@/lib/wing-links";
import { Drawn, niceStep, PinSync } from "./model-3d-parts";
import { ModelLabels, ModelLabelsSync } from "./model-labels";
import { useHover, type HoverStore } from "./model-mark";
import { proposalLabel, proposalOutline, type WingProposal } from "@/lib/wing-proposal";

/** How the wing is looked at: the whole wing from above its trailing edge and root (the home view), or straight from above; `n` counts
 * the presses, so pressing the same view again frames it again. */
export type WingLook = { view: "home" | "top"; n: number };

/** A part's key, the same for the part clicked on the model and the one picked from the list. */
export function partKey(part: WingPlace | null): string {
  if (!part || part.kind === "station") return "";
  return part.kind === "member" ? part.name : part.kind === "rib" ? `rib ${part.index}` : `${part.edge} edge`;
}

const PROPOSED = "#fbbf24"; // a change proposed and not approved: dashed, in the mockup's amber

/** A proposed change's stretch of the wing, outlined dashed just above the upper skin and drawn over everything, so it reads as
 * a proposal on the wing as it is (ADR-0191 amendment 3). Nothing of the wing's own drawing changes. */
function ProposedOutline({ points }: { points: [number, number, number][] }) {
  return <Line points={points} color={PROPOSED} lineWidth={2} dashed dashSize={0.035} gapSize={0.022} depthTest={false} transparent renderOrder={5} raycast={() => null} />;
}

/** The colours of a mesh's corners, from the station each of its triangles carries: a wall's band by its own station's margin, a wall's
 * band nothing loads in the dark of no value, and every part the hand calculation leaves out (the skin ahead of and behind the box, the
 * ribs) in the grey of no result. */
function cornerColours(mesh: WingMesh, views: WingViews): Float32Array {
  const member = mesh.part.kind === "member" ? views.members?.find((m) => m.name === (mesh.part as { name: string }).name) ?? null : null;
  const colours = new Float32Array(mesh.positions.length);
  const c = new THREE.Color();
  for (let t = 0; t < mesh.stations.length; t++) {
    const s = mesh.stations[t];
    const rgb = member ? (s >= 0 ? marginRgb(member.margin[s]) : NO_LOAD_RGB) : NOT_WORKED_RGB;
    c.setRGB(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, THREE.SRGBColorSpace);
    for (let k = 0; k < 3; k++) { const v = mesh.index[3 * t + k]; colours[3 * v] = c.r; colours[3 * v + 1] = c.g; colours[3 * v + 2] = c.b; }
  }
  return colours;
}

function Part({ mesh, views, faded, picked, onClick, onHover }: {
  mesh: WingMesh; views: WingViews; faded: boolean; picked: boolean; onClick: (event: ThreeEvent<MouseEvent>, mesh: WingMesh) => void;
  onHover: (event: ThreeEvent<PointerEvent> | null, mesh: WingMesh) => void;
}) {
  const geometry = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(mesh.positions, 3));
    g.setAttribute("color", new THREE.BufferAttribute(cornerColours(mesh, views), 3));
    g.setIndex(new THREE.BufferAttribute(mesh.index, 1));
    g.computeVertexNormals();
    return g;
  }, [mesh, views]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  return (
    <mesh geometry={geometry} onClick={(e) => onClick(e, mesh)} raycast={faded ? () => null : undefined} renderOrder={faded ? 2 : 0}
      onPointerOver={(e) => { e.stopPropagation(); document.body.style.cursor = "pointer"; }} onPointerOut={() => { document.body.style.cursor = ""; onHover(null, mesh); }}
      onPointerMove={(e) => { e.stopPropagation(); onHover(e, mesh); }}>
      <meshStandardMaterial vertexColors side={THREE.DoubleSide} roughness={0.62} metalness={0} transparent={faded} opacity={faded ? 0.12 : 1}
        depthWrite={!faded} emissive={picked ? "#ffffff" : "#000000"} emissiveIntensity={picked ? 0.14 : 0} />
    </mesh>
  );
}

/** The place the pointer is on, on the model or on the graph, its margin beside a dot on it. */
const samePlace = (h: { part: WingPlace } | null) => (h && stationOf(h.part) !== null ? `${h.part.kind === "member" ? h.part.name : ""}|${stationOf(h.part)}` : "");
function placeFrom(key: string): WingPlace | null {
  const [name, station] = key.split("|");
  return !key ? null : name ? { kind: "member", name: name as Extract<WingPart, { kind: "member" }>["name"], station: Number(station) } : { kind: "station", station: Number(station) };
}
type Hovered = { hover: HoverStore<WingPlace>; label: RefObject<HTMLDivElement | null> };
function HoverPin({ hover, label, report, views, index }: Hovered & { report: WingReport; views: WingViews; index: number }) {
  const place = placeFrom(useHover(hover, samePlace)), words = place && wingHover(report, views, index, place);
  return <div ref={label} className="ml-hover" aria-hidden="true" hidden={!words} data-testid="wing-hover" data-side="right">{words ? <div><b>{words.head}</b><span>{words.note}</span></div> : null}</div>;
}
function HoverSync({ hover, label, spot }: Hovered & { spot: (place: WingPlace) => readonly [number, number, number] | null }) {
  const key = useHover(hover, samePlace), invalidate = useThree((s) => s.invalidate);
  const at = useMemo(() => { const place = placeFrom(key); return place ? spot(place) : null; }, [key, spot]);
  useEffect(() => { invalidate(); }, [at, invalidate]);
  return <PinSync at={at} label={label} />;
}

/** The wing in 3D (results plan, slice 3; ADR-0162): the engine's wing as skins, spar webs and ribs, the box's walls coloured station by
 * station by the lowest ply margin over every case, the chosen case's deformed shape at true scale when asked, the upper skins set
 * aside to see inside, the verdict's lowest margin marked, and a part clicked named with its own values (`partWords`). Drag to turn,
 * scroll to zoom. */
export function WingModel3D({ views, report, index, shapeCase, inside, look, picked, pickedAt, hover, onPick, proposals = [] }: {
  views: WingViews; report: WingReport; /** the case shown, by its place in the report */ index: number; shapeCase: number | null; inside: boolean; look: WingLook;
  picked: WingPlace | null; pickedAt: readonly [number, number, number] | null;
  /** the place the pointer is on, shared with the graph (ADR-0227 amendment 4) */
  hover: HoverStore<WingPlace>;
  /** a part clicked, the point on it and where the pointer was in the window; null when the background is clicked */
  onPick: (part: WingPart | null, at: [number, number, number] | null, pointer: { x: number; y: number } | null) => void;
  /** changes proposed and not approved, outlined dashed with the agent's name */
  proposals?: WingProposal[];
}) {
  const layer = useRef<HTMLDivElement>(null), hoverLabel = useRef<HTMLDivElement>(null);
  const frame = useRef<HTMLDivElement>(null);
  const [webgl, setWebgl] = useState<boolean | null>(null);
  useEffect(() => { setWebgl(webglAvailable()); }, []);
  useEffect(() => () => { document.body.style.cursor = ""; }, []);
  const canvas = useCanvasSlots();
  const shape = useMemo(() => (shapeCase === null ? null : caseShape(views, report.units, shapeCase)), [views, report.units, shapeCase]);
  const meshes = useMemo(() => wingMeshes(views, shape), [views, shape]);
  const outlines = useMemo(() => proposals.map((p) => proposalOutline(views, p).map(([x, y, z]) => deformed(views, shape, x, y, z))), [proposals, views, shape]);
  // the label sits at the outer end of the first proposal's stretch, on the box's middle line
  const proposedAt = useMemo((): [number, number, number] | null => {
    const first = outlines[0];
    if (!first) return null;
    const outer = first.filter((p) => Math.abs(p[1] - proposals[0].end * views.half_span) < 1e-9);
    const mid = outer[Math.floor(outer.length / 2)] ?? first[0];
    return [mid[0], mid[1], mid[2]];
  }, [outlines, proposals, views.half_span]);
  const drawn = useMemo(() => wingMarks(report, views, shape, index, proposedAt && proposals.length ? { at: proposedAt, words: `${proposalLabel(proposals[0])}${proposals.length > 1 ? ` (+${proposals.length - 1} more)` : ""}` } : null,
    pickedAt ?? (picked ? wingSpot(views, shape, picked) : null)), [report, views, shape, index, proposedAt, proposals, pickedAt, picked]);
  const spotOf = useMemo(() => (place: WingPlace) => wingSpot(views, shape, place), [views, shape]);
  // the box the camera frames: the wing, and room for the largest rise and drop of any case, so the view stays put as the shape changes
  const [drop, rise] = useMemo(() => {
    let low = 0, high = 0;
    for (let i = 0; i < views.cases.length; i++) for (const w of caseShape(views, report.units, i)?.deflection ?? []) { low = Math.min(low, w); high = Math.max(high, w); }
    return [-low, high];
  }, [views, report.units]);
  if (webgl === false) return <WebGLMissing />;
  if (webgl === null) return <div className="studio-scene-loading" role="status">Loading the 3D view…</div>;
  const { airfoil } = views;
  const zLow = Math.min(...airfoil.lower), zHigh = Math.max(...airfoil.upper);
  const boxMin = [0, 0, zLow - drop] as const, boxMax = [views.chord, views.half_span, zHigh + rise] as const;
  const size = Math.max(views.half_span, views.chord);
  const cell = niceStep(size / 20);
  const click = (event: ThreeEvent<MouseEvent>, mesh: WingMesh) => {
    if (event.delta > 4) return; // a drag that turned the view, not a click
    event.stopPropagation();
    const at: [number, number, number] = [event.point.x, event.point.y, event.point.z];
    const part: WingPart = mesh.part.kind === "member" ? { ...mesh.part, station: stationAt(views.stations, event.point.y) } : mesh.part;
    onPick(part, at, { x: event.nativeEvent.clientX, y: event.nativeEvent.clientY });
  };
  const over = (event: ThreeEvent<PointerEvent> | null, mesh: WingMesh) => {
    if (!event || event.pointerType === "touch" || mesh.part.kind !== "member") { if (hover.get()) hover.set(null); return; }
    const part = { ...mesh.part, station: stationAt(views.stations, event.point.y) };
    if (samePlace({ part }) !== samePlace(hover.get())) hover.set({ part });
  };
  return (
    <div ref={frame} className="studio-canvas wing-model" data-testid="wing-model" data-drawn="false" data-inside={inside ? "true" : "false"} data-shape={shapeCase === null ? "none" : String(report.cases[shapeCase]?.number ?? "")}
      data-picked={partKey(picked)} data-view={look.view} data-proposed={proposals.length || undefined}>
      <Canvas frameloop="demand" dpr={[1, 2]} gl={{ toneMapping: THREE.ACESFilmicToneMapping }}
        camera={{ position: [views.chord * 2, -size, size], up: [0, 0, 1], fov: 32, near: size / 1000, far: size * 40 }}
        onPointerMissed={() => onPick(null, null, null)}>
        <ambientLight intensity={0.75} />
        <hemisphereLight args={["#dfe6f0", "#1a1c20", 0.6]} position={[0, 0, 1]} />
        <directionalLight position={[views.chord * 3, -size, 3 * size]} intensity={1.5} />
        <directionalLight position={[-size, size, size]} intensity={0.35} />
        <Grid position={[views.chord / 2, views.half_span / 2, zLow - drop - 0.04 * size]} rotation={[Math.PI / 2, 0, 0]} args={[1, 1]} infiniteGrid
          fadeDistance={3 * size} fadeStrength={1.6} cellSize={cell} sectionSize={5 * cell} cellThickness={0.6} sectionThickness={1} cellColor="#202226"
          sectionColor="#30333a" raycast={() => null} />
        {meshes.map((mesh) => (
          <Part key={`${mesh.key}|${shapeCase ?? ""}`} mesh={mesh} views={views} faded={inside && mesh.top} picked={partKey(picked) === partKey(mesh.part)} onClick={click} onHover={over} />
        ))}
        <OrbitControls makeDefault target={[views.chord / 2, views.half_span / 2, 0]} enableDamping={false} />
        <FitCamera at={`${views.half_span}|${views.chord}|${look.view}|${look.n}`} view={look.view} min={boxMin} max={boxMax} free={canvas?.free ?? null} />
        {outlines.map((points, k) => <ProposedOutline key={k} points={points} />)}
        <ModelLabelsSync marks={drawn} layer={layer} free={canvas?.free ?? null} />
        <HoverSync hover={hover} label={hoverLabel} spot={spotOf} />
        <Drawn frame={frame} />
      </Canvas>
      <ModelLabels marks={drawn} layer={layer} />
      <HoverPin hover={hover} label={hoverLabel} report={report} views={views} index={index} />
    </div>
  );
}
