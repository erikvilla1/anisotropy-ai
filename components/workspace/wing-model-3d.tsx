"use client";

import { useEffect, useMemo, useRef, type RefObject } from "react";
import { useThree, type ThreeEvent } from "@react-three/fiber";
import { Line } from "@react-three/drei";
import * as THREE from "three";
import type { WingReport, WingViews } from "@/lib/wing";
import {
  caseShape, deformed, marginRgb, NO_LOAD_RGB, stationAt, wingMeshes, type WingMesh, type WingPart,
} from "@/lib/wing-model";
import { FitCamera } from "@/components/studio/fit-camera";
import { EdgeLines } from "@/components/studio/edge-lines";
import { ModelCanvas } from "@/components/studio/model-canvas";
import { useModelGround } from "@/components/studio/use-model-ground";
import { QUIET_COLORS } from "@/components/studio/part-material";
import { PartShade } from "@/components/studio/part-shade";
import { useCanvasSlots } from "./canvas-slots";
import { stationOf, wingHover, wingMarks, wingSpot, type WingPlace } from "@/lib/wing-links";
import { Drawn, PinSync } from "./model-3d-parts";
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

const PROPOSED = "#c2700a"; // a change proposed and not approved: dashed, in an amber that reads on either ground

/** A proposed change's stretch of the wing, outlined dashed just above the upper skin and drawn over everything, so it reads as
 * a proposal on the wing as it is (ADR-0191 amendment 3). Nothing of the wing's own drawing changes. */
function ProposedOutline({ points }: { points: [number, number, number][] }) {
  return <Line points={points} color={PROPOSED} lineWidth={2} dashed dashSize={0.035} gapSize={0.022} depthTest={false} transparent renderOrder={5} raycast={() => null} />;
}

/** The colours of a wall's corners, from the station each of its triangles carries: a band by its own station's margin, and a band nothing
 * loads in the dark of no value. */
function cornerColours(mesh: WingMesh, views: WingViews): Uint8Array {
  const member = mesh.part.kind === "member" ? views.members?.find((m) => m.name === (mesh.part as { name: string }).name) ?? null : null;
  const colours = new Uint8Array(mesh.positions.length);
  for (let t = 0; t < mesh.stations.length; t++) {
    const s = mesh.stations[t];
    const rgb = member && s >= 0 ? marginRgb(member.margin[s]) : NO_LOAD_RGB;
    for (let k = 0; k < 3; k++) colours.set(rgb.map(Math.round), 3 * mesh.index[3 * t + k]);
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
    g.setAttribute("color", new THREE.BufferAttribute(cornerColours(mesh, views), 3, true));
    g.setIndex(new THREE.BufferAttribute(mesh.index, 1));
    g.computeVertexNormals();
    return g;
  }, [mesh, views]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  // the part's own outline: a line between two bands of one wall is no edge, so its corners are taken together where they meet
  const outline = useMemo(() => { const g = new THREE.EdgesGeometry(geometry, 30), points = g.getAttribute("position").array as Float32Array; g.dispose(); return points; }, [geometry]);
  const worked = mesh.part.kind === "member"; // the hand calculation leaves out the skin ahead of and behind the box, and the ribs
  return (
    <>
    <mesh geometry={geometry} onClick={(e) => onClick(e, mesh)} raycast={faded ? () => null : undefined} renderOrder={faded ? 2 : 0}
      onPointerOver={(e) => { e.stopPropagation(); document.body.style.cursor = "pointer"; }} onPointerOut={() => { document.body.style.cursor = ""; onHover(null, mesh); }}
      onPointerMove={(e) => { e.stopPropagation(); onHover(e, mesh); }}>
      <PartShade color={QUIET_COLORS.body} painted={worked} even={worked} picked={picked ? 1 : 0} opacity={faded ? 0.12 : 1} />
    </mesh>
    <EdgeLines points={outline} width={faded ? 0.6 : 1.1} />
    </>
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
  const [ground] = useModelGround();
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
  const { airfoil } = views;
  const zLow = Math.min(...airfoil.lower), zHigh = Math.max(...airfoil.upper);
  const boxMin = [0, 0, zLow - drop] as const, boxMax = [views.chord, views.half_span, zHigh + rise] as const;
  const size = Math.max(views.half_span, views.chord);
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
    <div ref={frame} className="mc studio-canvas wing-model" data-testid="wing-model" data-ground={ground} data-drawn="false" data-inside={inside ? "true" : "false"} data-shape={shapeCase === null ? "none" : String(report.cases[shapeCase]?.number ?? "")}
      data-picked={partKey(picked)} data-view={look.view} data-proposed={proposals.length || undefined}>
      <ModelCanvas size={size} target={[views.chord / 2, views.half_span / 2, 0]} onMissed={() => onPick(null, null, null)}>
        {meshes.map((mesh) => (
          <Part key={`${mesh.key}|${shapeCase ?? ""}`} mesh={mesh} views={views} faded={inside && mesh.top} picked={partKey(picked) === partKey(mesh.part)} onClick={click} onHover={over} />
        ))}
        <FitCamera at={`${views.half_span}|${views.chord}|${look.view}|${look.n}`} view={look.view} min={boxMin} max={boxMax} free={canvas?.free ?? null} />
        {outlines.map((points, k) => <ProposedOutline key={k} points={points} />)}
        <ModelLabelsSync marks={drawn} layer={layer} free={canvas?.free ?? null} />
        <HoverSync hover={hover} label={hoverLabel} spot={spotOf} />
        <Drawn frame={frame} />
      </ModelCanvas>
      <ModelLabels marks={drawn} layer={layer} />
      <HoverPin hover={hover} label={hoverLabel} report={report} views={views} index={index} />
    </div>
  );
}
