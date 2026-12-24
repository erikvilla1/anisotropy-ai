"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { Edges, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { nacaOutline, surfaceAt, type WingSketch } from "@/lib/cad-wing";
import type { Handle } from "@/lib/cad-drag";
import { HandleDots, HandleTracker, type HandleProps, type HandleView } from "./drag-handles";
import { useCanvasSlots } from "@/components/workspace/canvas-slots";
import type { Look } from "@/components/workspace/stage-tools";
import { FitCamera } from "./fit-camera";
import { PRESENTATION_MATERIAL, PresentationLighting } from "./scene-lighting";
import { WebGLMissing, webglAvailable } from "./webgl-missing";

const EDGE_COLOR = "#b4b4b4";
const SPAR_COLOR = "#c8b37a";
const RIB_COLOR = "#a9c3d6";
const CAP_COLOR = "#d98a4a";
const GHOST_COLOR = "#8f949b"; // the wing as it is, dashed under a change shown over it (ADR-0149, ADR-0156)
const DRAG_COLOR = "#f2f2f2"; // the size a dot is dragged to (ADR-0155 amendment 1)

type P = [number, number, number];

/** The wing's parts in the drawing's frame: x along the chord from the leading edge, y along the half span from the root, z up. Built from
 * the sketch alone, so the wing as it is and the wing as changed are drawn alike. */
function useWingParts(s: WingSketch) {
  return useMemo(() => {
    const { upper, lower } = nacaOutline(s.airfoil);
    const c = s.chord, b = s.halfSpan;
    const outline: [number, number][] = [...upper.map(([x, z]) => [x * c, z * c] as [number, number]), ...lower.slice(1, -1).reverse().map(([x, z]) => [x * c, z * c] as [number, number])];
    const shape = new THREE.Shape(outline.map(([x, z]) => new THREE.Vector2(x, z)));
    // the skin: the airfoil swept along the half span (the shape's plane is x-z, its depth along y)
    const skin = new THREE.ExtrudeGeometry(shape, { depth: b, bevelEnabled: false, curveSegments: 1 });
    skin.applyMatrix4(new THREE.Matrix4().set(1, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 1));
    const rib = new THREE.ShapeGeometry(shape);
    rib.applyMatrix4(new THREE.Matrix4().set(1, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 1));
    const spar = (share: number) => {
      const x = share * c, zu = surfaceAt(upper, share) * c, zl = surfaceAt(lower, share) * c;
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute([x, 0, zl, x, b, zl, x, b, zu, x, 0, zu], 3));
      g.setIndex([0, 1, 2, 0, 2, 3]);
      g.computeVertexNormals();
      return { geometry: g, zu, zl, x };
    };
    return { skin, rib, spars: s.spars.map(spar), outline, upper, lower };
  }, [s]);
}

/** The wing as it is, dashed, under a change shown over it: its root and tip outlines, its spars on the upper skin and its ribs. */
function WingGhost({ ghost }: { ghost: WingSketch }) {
  const { outline, upper } = useWingParts(ghost);
  const c = ghost.chord, b = ghost.halfSpan, size = Math.max(b, c);
  const dash = { dashed: true, dashSize: size / 80, gapSize: size / 120, color: GHOST_COLOR, lineWidth: 1.5 } as const;
  const ring = (y: number): P[] => [...outline, outline[0]].map(([x, z]) => [x, y, z]);
  const lift = size * 2e-3;
  return (
    <group name="wing-ghost">
      <Line points={ring(0)} {...dash} />
      <Line points={ring(b)} {...dash} />
      <Line points={[[0, 0, 0], [0, b, 0]]} {...dash} />
      <Line points={[[c, 0, 0], [c, b, 0]]} {...dash} />
      {ghost.spars.map((share, i) => <Line key={`s${i}`} points={[[share * c, 0, surfaceAt(upper, share) * c + lift], [share * c, b, surfaceAt(upper, share) * c + lift]]} {...dash} />)}
      {ghost.ribs.filter((f) => f > 0 && f < 1).map((f, i) => <Line key={`r${i}`} points={ring(f * b)} {...dash} />)}
    </group>
  );
}

/** Where a dot is dragged to, drawn over the wing as it is: the tip at the half span dragged to, the root and the tip at the chord dragged
 * to, a spar at its place, a rib at its place. Only the size dragged moves: what else it moves is the API's to say on release. */
function WingDragged({ sketch, drag }: { sketch: WingSketch; drag: Handle }) {
  const { outline, upper } = useWingParts(sketch);
  const c = sketch.chord, b = sketch.halfSpan, v = drag.value;
  const line = { color: DRAG_COLOR, lineWidth: 2 } as const;
  const ring = (y: number, k = 1): P[] => [...outline, outline[0]].map(([x, z]) => [x * k, y, z * k]);
  if (drag.key === "half_span") return <group name="wing-dragged"><Line points={ring(v)} {...line} /><Line points={[[0, 0, 0], [0, v, 0]]} {...line} /><Line points={[[c, 0, 0], [c, v, 0]]} {...line} /></group>;
  if (drag.key === "chord") {
    const k = v / c;
    return <group name="wing-dragged"><Line points={ring(0, k)} {...line} /><Line points={ring(b, k)} {...line} /><Line points={[[v, 0, 0], [v, b, 0]]} {...line} /></group>;
  }
  if (drag.key === "front_spar" || drag.key === "rear_spar") {
    const share = v / 100, z = surfaceAt(upper, share) * c + Math.max(b, c) * 2e-3;
    return <Line name="wing-dragged" points={[[share * c, 0, z], [share * c, b, z]]} {...line} />;
  }
  return <Line name="wing-dragged" points={ring(v)} {...line} />;
}

/** The wing on the CAD page (ADR-0156): the skin seen through, the two spar webs, the ribs and the spar caps' edges, drawn from the sizes
 * the API read; with a change shown, the wing as changed over the wing as it is, dashed. Its sizes, spars and inner ribs have drag handles
 * (`handles`, ADR-0155 amendment 1): while one is dragged the view stays where it was and the size dragged to is drawn over the wing.
 * Not meshed: FEA meshes it. */
export function WingCanvas({ sketch, ghost = null, handles = null, drag = null, look = { view: "home", n: 0 } }: {
  sketch: WingSketch; ghost?: WingSketch | null; handles?: HandleProps | null; drag?: Handle | null; look?: Look;
}) {
  const [webgl, setWebgl] = useState<boolean | null>(null);
  const canvas = useCanvasSlots();
  useEffect(() => { setWebgl(webglAvailable()); }, []);
  const parts = useWingParts(sketch);
  const handleView = useRef<HandleView>(null);
  const handleDots = useRef(new Map<string, HTMLDivElement>());
  const hold = handles?.dragging != null;
  const c = sketch.chord, b = sketch.halfSpan;
  const span = Math.max(b, ghost?.halfSpan ?? 0), chord = Math.max(c, ghost?.chord ?? 0);
  const size = Math.max(span, chord);
  const depth = 0.2 * chord;
  const centre = [chord / 2, span / 2] as const;
  if (webgl === false) return <WebGLMissing />;
  if (webgl === null) return <div className="studio-scene-loading" role="status">Loading the 3D view…</div>;
  const lift = size * 1e-3;
  return (
    <div className="studio-scene-wrap">
      <div className="studio-canvas" data-testid="wing-scene" data-mode="presentation">
        <Canvas frameloop="demand" dpr={[1, 2]} gl={{ toneMapping: THREE.ACESFilmicToneMapping }}
          camera={{ position: [centre[0] + 0.9 * size, centre[1] - 1.1 * size, 0.9 * size], up: [0, 0, 1], fov: 32, near: size / 1000, far: size * 40 }}>
          {canvas ? null : <color attach="background" args={["#0d0d0d"]} />}
          <PresentationLighting size={size} centre={centre} floor={-depth} />
          <mesh geometry={parts.skin} name="skin">
            <meshPhysicalMaterial {...PRESENTATION_MATERIAL} color="#c3cad3" transparent opacity={0.2} depthWrite={false} side={THREE.DoubleSide} />
            <Edges color={EDGE_COLOR} threshold={25} />
          </mesh>
          {parts.spars.map((s, i) => (
            <mesh key={`spar${i}`} geometry={s.geometry} name={i === 0 ? "front-spar" : "rear-spar"}>
              <meshStandardMaterial color={SPAR_COLOR} roughness={0.7} side={THREE.DoubleSide} />
            </mesh>
          ))}
          {sketch.ribs.map((f, i) => (
            <mesh key={`rib${i}`} geometry={parts.rib} position={[0, f * b, 0]} name={`rib-${i + 1}`}>
              <meshStandardMaterial color={RIB_COLOR} roughness={0.7} side={THREE.DoubleSide} />
            </mesh>
          ))}
          {sketch.caps ? parts.spars.map((s, i) => {
            const half = (i === 0 ? sketch.caps!.front : sketch.caps!.rear) / 2;
            return ([s.zu + lift, s.zl - lift] as const).map((z, k) => (
              <group key={`cap${i}-${k}`}>
                <Line points={[[s.x - half, 0, z], [s.x - half, b, z]]} color={CAP_COLOR} lineWidth={2} />
                <Line points={[[s.x + half, 0, z], [s.x + half, b, z]]} color={CAP_COLOR} lineWidth={2} />
              </group>
            ));
          }) : null}
          {ghost ? <WingGhost ghost={ghost} /> : null}
          {drag ? <WingDragged sketch={sketch} drag={drag} /> : null}
          {handles?.list.length ? <HandleTracker handles={handles.list} z={0} view={handleView} dots={handleDots} /> : null}
          <OrbitControls makeDefault target={[centre[0], centre[1], 0]} enableDamping={false} enabled={!hold} />
          {canvas ? <FitCamera at={`${chord}x${span}|${look.view}|${look.n}`} view={look.view} min={[0, 0, -depth]} max={[chord, span, depth]} free={canvas.free} /> : null}
        </Canvas>
        {handles?.list.length ? <HandleDots handles={handles} z={0} view={handleView} dots={handleDots} /> : null}
      </div>
      <p className="studio-scene-key">
        <span><span className="studio-key-swatch" style={{ borderColor: SPAR_COLOR }} aria-hidden="true" /> the spar webs</span>
        {sketch.ribs.length ? <span><span className="studio-key-swatch" style={{ borderColor: RIB_COLOR }} aria-hidden="true" /> the ribs</span> : null}
        {sketch.caps ? <span><span className="studio-key-swatch" style={{ borderColor: CAP_COLOR }} aria-hidden="true" /> the spar caps&apos; edges</span> : null}
        {ghost ? <span data-testid="sketch-ghost-key"><span className="studio-key-swatch" style={{ borderColor: GHOST_COLOR, borderStyle: "dashed" }} aria-hidden="true" /> the wing as it is now</span> : null}
      </p>
    </div>
  );
}
