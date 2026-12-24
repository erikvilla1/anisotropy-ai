"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { Edges, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { thicknessScale, type RepairSketch } from "@/lib/cad-repair";
import type { Handle } from "@/lib/cad-drag";
import { HandleDots, HandleTracker, type HandleProps, type HandleView } from "./drag-handles";
import { useCanvasSlots } from "@/components/workspace/canvas-slots";
import { FitCamera, type FitView } from "./fit-camera";
import { PRESENTATION_MATERIAL, PresentationLighting } from "./scene-lighting";
import { WebGLMissing, webglAvailable } from "./webgl-missing";

const EDGE_COLOR = "#b4b4b4";
const PATCH_COLOR = "#c8b37a";
const COVER_COLOR = "#a9c3d6";
const GHOST_COLOR = "#8f949b"; // the repair as it is, dashed under a change shown over it (ADR-0149, ADR-0157)
const DRAG_COLOR = "#f2f2f2"; // the size a dot is dragged to (ADR-0155 amendment 1)

type P = [number, number, number];
/** One ply of the patch or the cover in the drawing: a disc (or, for a strip, a band across the panel) from `z0` to `z1`. */
type Layer = { radius: number; z0: number; z1: number; cover: boolean };
/** A layer drawn as a band across the panel: a strip patch's plies, and every part of a flush strip, cover plies too (ADR-0131
 * amendment 4). */
const isBand = (s: RepairSketch, l: Layer): boolean => s.strip && (!l.cover || s.kind === "flush");

/** The repair's parts in the drawing's frame: x along the load, y across the panel, z up from the laminate's bottom face, the panel's
 * middle at x = y = 0. The heights are the thickness drawn `scale` times over, shared out among the plies: a drawing only. */
function layersOf(s: RepairSketch, scale: number): { top: number; layers: Layer[] } {
  const top = s.thickness * scale;
  const ply = top / s.plies;
  const layers: Layer[] = [];
  if (s.kind === "flush") {
    // each step's patch plies fill the laminate plies that step cuts, at their own height: the widest step at the top
    for (const step of s.steps) {
      if (!step.cuts.length) continue;
      layers.push({ radius: step.radius, z0: (Math.min(...step.cuts) - 1) * ply, z1: Math.max(...step.cuts) * ply, cover: false });
    }
    if (s.cover) layers.push({ radius: s.cover.radius, z0: top, z1: top + s.cover.plies * ply, cover: true });
  } else {
    // a patch bonded on top: the widest step on the laminate, each narrower one over it
    const all = s.steps.reduce((n, step) => n + step.plies, 0);
    const patchPly = ((s.patchThickness ?? s.thickness) * scale) / Math.max(all, 1);
    let z = top;
    for (const step of s.steps) { layers.push({ radius: step.radius, z0: z, z1: z + step.plies * patchPly, cover: false }); z += step.plies * patchPly; }
  }
  return { top, layers };
}

function usePanel(s: RepairSketch, top: number) {
  return useMemo(() => {
    const outline = new THREE.Shape([
      new THREE.Vector2(-s.length / 2, -s.width / 2), new THREE.Vector2(s.length / 2, -s.width / 2),
      new THREE.Vector2(s.length / 2, s.width / 2), new THREE.Vector2(-s.length / 2, s.width / 2),
    ]);
    // a patch bonded on top covers a hole through the laminate; a flush repair's cut is filled, so its panel is drawn whole and seen through
    if (s.kind === "external" && s.hole > 0) outline.holes.push(new THREE.Path().absarc(0, 0, s.hole, 0, Math.PI * 2, true));
    return new THREE.ExtrudeGeometry(outline, { depth: top, bevelEnabled: false, curveSegments: 48 });
  }, [s.length, s.width, s.kind, s.hole, top]);
}

function circle(radius: number, z: number): P[] {
  return Array.from({ length: 73 }, (_, i) => [radius * Math.cos((i / 72) * Math.PI * 2), radius * Math.sin((i / 72) * Math.PI * 2), z] as P);
}

/** The repair as it is, dashed, under a change shown over it: the panel's outline and each step's reach, on the laminate's top face. */
function RepairGhost({ ghost, scale }: { ghost: RepairSketch; scale: number }) {
  const { top, layers } = layersOf(ghost, scale);
  const size = Math.max(ghost.length, ghost.width);
  const dash = { dashed: true, dashSize: size / 80, gapSize: size / 120, color: GHOST_COLOR, lineWidth: 1.5 } as const;
  const z = Math.max(top, ...layers.map((l) => l.z1)) + size * 1e-3;
  const L = ghost.length / 2, W = ghost.width / 2;
  return (
    <group name="repair-ghost">
      <Line points={[[-L, -W, top], [L, -W, top], [L, W, top], [-L, W, top], [-L, -W, top]]} {...dash} />
      {layers.map((l, i) => (isBand(ghost, l)
        ? <Line key={i} points={[[-l.radius, -W, z], [-l.radius, W, z], [l.radius, W, z], [l.radius, -W, z], [-l.radius, -W, z]]} {...dash} />
        : <Line key={i} points={circle(l.radius, z)} {...dash} />))}
    </group>
  );
}

/** Where a dot is dragged to, drawn over the repair as it is: the panel's outline at the length or width dragged to, the cut's or the
 * hole's edge at the diameter dragged to, and the widest step's or the overlap's edge where its dot is. Only the size dragged moves: what
 * else it moves is the API's to say on release. */
function RepairDragged({ sketch, drag, z }: { sketch: RepairSketch; drag: Handle; z: number }) {
  const line = { color: DRAG_COLOR, lineWidth: 2 } as const;
  const L = (drag.key === "panel_length" ? drag.value : sketch.length) / 2, W = (drag.key === "panel_width" ? drag.value : sketch.width) / 2;
  if (drag.key === "panel_length" || drag.key === "panel_width") return <Line name="repair-dragged" points={[[-L, -W, z], [L, -W, z], [L, W, z], [-L, W, z], [-L, -W, z]]} {...line} />;
  const radius = drag.key === "damage" ? drag.value / 2 : Math.abs(drag.at[drag.axis]);
  if (sketch.strip && (drag.key !== "damage" || sketch.kind === "flush")) return <Line name="repair-dragged" points={[[-radius, -W, z], [-radius, W, z], [radius, W, z], [radius, -W, z], [-radius, -W, z]]} {...line} />;
  return <Line name="repair-dragged" points={circle(radius, z)} {...line} />;
}

/** The patch repair on the CAD page (ADR-0157): the panel seen through, the patch's plies step by step (filling the cut, or bonded on top
 * over the hole), and the cover plies; with a change shown, the repair as changed over the repair as it is, dashed. The thickness is drawn
 * many times over, and the key says how many. Its sizes have drag handles on the laminate's top face (`handles`, ADR-0155 amendment 1):
 * while one is dragged the view stays where it was and the size dragged to is drawn over the repair. Not meshed: FEA builds and meshes it. */
export function RepairCanvas({ sketch, ghost = null, handles = null, drag = null, look = { view: "home", n: 0 } }: {
  sketch: RepairSketch; ghost?: RepairSketch | null; handles?: HandleProps | null; drag?: Handle | null;
  /** where it is looked at from, `n` counting the times it was asked */
  look?: { view: FitView; n: number };
}) {
  const [webgl, setWebgl] = useState<boolean | null>(null);
  const canvas = useCanvasSlots();
  useEffect(() => { setWebgl(webglAvailable()); }, []);
  const scale = thicknessScale(sketch);
  const { top, layers } = useMemo(() => layersOf(sketch, scale), [sketch, scale]);
  const panel = usePanel(sketch, top);
  const length = Math.max(sketch.length, ghost?.length ?? 0), width = Math.max(sketch.width, ghost?.width ?? 0);
  const size = Math.max(length, width);
  const height = Math.max(top, ...layers.map((l) => l.z1));
  const handleView = useRef<HandleView>(null);
  const handleDots = useRef(new Map<string, HTMLDivElement>());
  const hold = handles?.dragging != null;
  if (webgl === false) return <WebGLMissing />;
  if (webgl === null) return <div className="studio-scene-loading" role="status">Loading the 3D view…</div>;
  return (
    <div className="studio-scene-wrap">
      <div className="studio-canvas" data-testid="repair-scene" data-mode="presentation">
        <Canvas frameloop="demand" dpr={[1, 2]} gl={{ toneMapping: THREE.ACESFilmicToneMapping }}
          camera={{ position: [0.6 * size, -1.0 * size, 0.7 * size], up: [0, 0, 1], fov: 32, near: size / 1000, far: size * 40 }}>
          {canvas ? null : <color attach="background" args={["#0d0d0d"]} />}
          <PresentationLighting size={size} centre={[0, 0]} floor={-size * 0.02} />
          <mesh geometry={panel} name="panel">
            <meshPhysicalMaterial {...PRESENTATION_MATERIAL} color="#c3cad3" transparent opacity={0.25} depthWrite={false} side={THREE.DoubleSide} />
            <Edges color={EDGE_COLOR} threshold={25} />
          </mesh>
          {layers.map((l, i) => (isBand(sketch, l) ? (
            <mesh key={i} position={[0, 0, (l.z0 + l.z1) / 2]} name={l.cover ? "cover" : `patch-step-${i + 1}`}>
              <boxGeometry args={[2 * l.radius, sketch.width, l.z1 - l.z0]} />
              <meshStandardMaterial color={l.cover ? COVER_COLOR : PATCH_COLOR} roughness={0.7} transparent={l.cover} opacity={l.cover ? 0.6 : 1} />
              <Edges color={l.cover ? "#5d7486" : "#6f6345"} threshold={25} />
            </mesh>
          ) : (
            <mesh key={i} position={[0, 0, (l.z0 + l.z1) / 2]} rotation={[Math.PI / 2, 0, 0]} name={l.cover ? "cover" : `patch-step-${i + 1}`}>
              <cylinderGeometry args={[l.radius, l.radius, l.z1 - l.z0, 64]} />
              <meshStandardMaterial color={l.cover ? COVER_COLOR : PATCH_COLOR} roughness={0.7} transparent={l.cover} opacity={l.cover ? 0.6 : 1} />
              <Edges color={l.cover ? "#5d7486" : "#6f6345"} threshold={25} />
            </mesh>
          )))}
          {ghost ? <RepairGhost ghost={ghost} scale={scale} /> : null}
          {drag ? <RepairDragged sketch={sketch} drag={drag} z={height + size * 2e-3} /> : null}
          {handles?.list.length ? <HandleTracker handles={handles.list} z={top} view={handleView} dots={handleDots} /> : null}
          <OrbitControls makeDefault target={[0, 0, 0]} enableDamping={false} enabled={!hold} />
          {canvas ? <FitCamera at={`${length}x${width}|${look.view}|${look.n}`} view={look.view} min={[-length / 2, -width / 2, 0]} max={[length / 2, width / 2, height]} free={canvas.free} /> : null}
        </Canvas>
        {handles?.list.length ? <HandleDots handles={handles} z={top} view={handleView} dots={handleDots} /> : null}
      </div>
      <p className="studio-scene-key" data-testid="repair-scene-key">
        <span><span className="studio-key-swatch" style={{ borderColor: PATCH_COLOR }} aria-hidden="true" /> the patch, step by step</span>
        {sketch.cover ? <span><span className="studio-key-swatch" style={{ borderColor: COVER_COLOR }} aria-hidden="true" /> the cover plies</span> : null}
        {ghost ? <span data-testid="sketch-ghost-key"><span className="studio-key-swatch" style={{ borderColor: GHOST_COLOR, borderStyle: "dashed" }} aria-hidden="true" /> the repair as it is now</span> : null}
        <span data-testid="repair-scene-scale">{scale > 1 ? `Thickness drawn ${scale} times over.` : "Drawn to scale."}</span>
      </p>
    </div>
  );
}
