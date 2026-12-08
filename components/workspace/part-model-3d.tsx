"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, type ThreeEvent } from "@react-three/fiber";
import { Grid, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import type { PartDrawing } from "@/lib/studio-api";
import { FitCamera } from "@/components/studio/fit-camera";
import { WebGLMissing, webglAvailable } from "@/components/studio/webgl-missing";
import { useCanvasSlots } from "./canvas-slots";
import { Drawn, niceStep, PinSync } from "./model-3d-parts";

const EDGE = "#3a3e46"; // every edge, a quiet line round each wall
const TOUCHED = "#93c5fd"; // what the plan approved touches: the wing's picked blue
const POINTED = "#ffffff";
const RING = "#f4f4f5"; // a repair's site (ADR-0172 amendment 3): drawn over the walls, so a site on a hidden side still shows
const RING_SEGMENTS = 96;
const SPOT = "#f5a524"; // where it fails first (ADR-0172 amendment 7): the wing's amber of its lowest margin
const PEAK = "#7cb7ff"; // where the largest fibre stress is (ADR-0172 amendment 8), apart from where it fails first

type Pointer = { x: number; y: number };

function Wall({ id, positions, triangles, rgb, lit, touched, onPoint, onPick }: {
  id: string; positions: number[]; triangles: number[]; rgb: readonly [number, number, number]; lit: boolean; touched: boolean;
  onPoint: (id: string | null, pointer: Pointer | null) => void; onPick: (event: ThreeEvent<MouseEvent>, id: string) => void;
}) {
  const geometry = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(positions), 3));
    g.setIndex(new THREE.BufferAttribute(new Uint32Array(triangles), 1));
    g.computeVertexNormals();
    return g;
  }, [positions, triangles]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  const colour = useMemo(() => new THREE.Color().setRGB(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, THREE.SRGBColorSpace), [rgb]);
  return (
    <mesh geometry={geometry} onClick={(e) => onPick(e, id)}
      onPointerMove={(e) => { e.stopPropagation(); document.body.style.cursor = "pointer"; onPoint(id, { x: e.nativeEvent.clientX, y: e.nativeEvent.clientY }); }}
      onPointerOut={() => { document.body.style.cursor = ""; onPoint(null, null); }}>
      <meshStandardMaterial color={colour} side={THREE.DoubleSide} roughness={0.62} metalness={0} polygonOffset polygonOffsetFactor={1} polygonOffsetUnits={1}
        emissive={lit ? POINTED : touched ? TOUCHED : "#000000"} emissiveIntensity={lit ? 0.16 : touched ? 0.22 : 0} />
    </mesh>
  );
}

function EdgeLine({ points }: { points: number[] }) {
  const line = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(points), 3));
    const drawn = new THREE.Line(g, new THREE.LineBasicMaterial({ color: EDGE }));
    drawn.raycast = () => null;
    return drawn;
  }, [points]);
  useEffect(() => () => { line.geometry.dispose(); (line.material as THREE.Material).dispose(); }, [line]);
  return <primitive object={line} />;
}

/** A repair's site on the part: where it is on a wall and how wide the repair is, in the part's millimetres. */
export type PartRing = { wall: string; at: number[]; diameter: number };

/** The circle a repair takes on its wall (ADR-0172 amendment 3): centred on the site, as wide as the repair, in the plane of the wall's
 * drawn triangle nearest the site. Only drawn: the site and the width are the repair's own; the plane is the drawing's. */
export function ringPoints(drawing: PartDrawing, ring: PartRing): [number, number, number][] | null {
  const wall = drawing.walls.find((w) => w.id === ring.wall);
  if (!wall || wall.triangles.length < 3 || ring.at.length !== 3 || !(ring.diameter > 0)) return null;
  const p = wall.positions, t = wall.triangles, at = new THREE.Vector3(ring.at[0], ring.at[1], ring.at[2]);
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), mid = new THREE.Vector3();
  let best = Infinity, normal: THREE.Vector3 | null = null;
  for (let i = 0; i + 2 < t.length; i += 3) {
    a.fromArray(p, 3 * t[i]); b.fromArray(p, 3 * t[i + 1]); c.fromArray(p, 3 * t[i + 2]);
    const d = mid.copy(a).add(b).add(c).divideScalar(3).distanceToSquared(at);
    if (d >= best) continue;
    const n = new THREE.Vector3().subVectors(b, a).cross(new THREE.Vector3().subVectors(c, a));
    if (n.lengthSq() === 0) continue;
    best = d; normal = n.normalize();
  }
  if (!normal) return null;
  const u = new THREE.Vector3().crossVectors(normal, Math.abs(normal.z) < 0.9 ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(1, 0, 0)).normalize();
  const v = new THREE.Vector3().crossVectors(normal, u);
  const r = ring.diameter / 2;
  return Array.from({ length: RING_SEGMENTS + 1 }, (_, k) => {
    const angle = (2 * Math.PI * k) / RING_SEGMENTS;
    const q = at.clone().addScaledVector(u, r * Math.cos(angle)).addScaledVector(v, r * Math.sin(angle));
    return [q.x, q.y, q.z] as [number, number, number];
  });
}

/** Any part in 3D (ADR-0172): the walls' side A as the reader drew them beside the map (ADR-0167 amendment 3), each in the colour the
 * page gives it (its role's quiet tone, or once solved its strength used), its edges as quiet lines, and what an approved plan touched
 * lit: its walls tinted and its edges drawn wide. A repair's site is ringed, as wide as the repair (amendment 3). Once solved, where it
 * fails first is marked, its words beside the mark (amendment 7). Point at a wall to name it; click it to keep it named. Drag to turn,
 * scroll to zoom. */
export function PartModel3D({ drawing, colours, touched, pointed, picked, ring = null, spot = null, peak = null, onPoint, onPick }: {
  drawing: PartDrawing;
  colours: Map<string, readonly [number, number, number]>;
  touched: { walls: Set<string>; edges: Set<string> } | null;
  pointed: string | null; picked: string | null;
  ring?: PartRing | null;
  /** where it fails first, once solved: the point in the part's millimetres and its words */
  spot?: { at: [number, number, number]; words: string } | null;
  /** where the largest fibre stress is, once solved with it: its point and words (ADR-0172 amendment 8) */
  peak?: { at: [number, number, number]; words: string } | null;
  onPoint: (id: string | null, pointer: Pointer | null) => void;
  onPick: (id: string | null, pointer: Pointer | null) => void;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const spotLabel = useRef<HTMLDivElement>(null);
  const peakLabel = useRef<HTMLDivElement>(null);
  const [webgl, setWebgl] = useState<boolean | null>(null);
  useEffect(() => { setWebgl(webglAvailable()); }, []);
  useEffect(() => () => { document.body.style.cursor = ""; }, []);
  const canvas = useCanvasSlots();
  const circle = useMemo(() => (ring ? ringPoints(drawing, ring) : null), [drawing, ring]);
  const [min, max] = useMemo(() => {
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    for (const wall of drawing.walls) {
      for (let i = 0; i < wall.positions.length; i += 3) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], wall.positions[i + k]); hi[k] = Math.max(hi[k], wall.positions[i + k]); }
    }
    return lo[0] <= hi[0] ? [lo as [number, number, number], hi as [number, number, number]] : [[0, 0, 0] as [number, number, number], [1, 1, 1] as [number, number, number]];
  }, [drawing]);
  if (webgl === false) return <WebGLMissing />;
  if (webgl === null) return <div className="studio-scene-loading" role="status">Loading the 3D view…</div>;
  const size = Math.max(max[0] - min[0], max[1] - min[1], max[2] - min[2], 1e-3);
  const centre: [number, number, number] = [(min[0] + max[0]) / 2, (min[1] + max[1]) / 2, (min[2] + max[2]) / 2];
  const cell = niceStep(size / 20);
  const pick = (event: ThreeEvent<MouseEvent>, id: string) => {
    if (event.delta > 4) return; // a drag that turned the view, not a click
    event.stopPropagation();
    onPick(id, { x: event.nativeEvent.clientX, y: event.nativeEvent.clientY });
  };
  return (
    <div ref={frame} className="studio-canvas part-model" data-testid="part-model" data-drawn="false" data-walls={drawing.walls.filter((w) => w.triangles.length).length}
      data-picked={picked ?? ""} data-pointed={pointed ?? ""} data-touched={touched ? [...touched.walls].sort().join(" ") : ""}
      data-colours={[...colours].map(([id, rgb]) => `${id} ${rgb.join(",")}`).join("; ")}
      data-ring={ring && circle ? `${ring.wall} ${ring.at.join(",")} ${ring.diameter}` : ""} data-spot={spot ? spot.at.join(",") : ""} data-peak={peak ? peak.at.join(",") : ""}>
      <Canvas frameloop="demand" dpr={[1, 2]} gl={{ toneMapping: THREE.ACESFilmicToneMapping }}
        camera={{ position: [centre[0] + size, centre[1] - size, centre[2] + size], up: [0, 0, 1], fov: 32, near: size / 1000, far: size * 40 }}
        onPointerMissed={() => onPick(null, null)}>
        <ambientLight intensity={0.75} />
        <hemisphereLight args={["#dfe6f0", "#1a1c20", 0.6]} position={[0, 0, 1]} />
        <directionalLight position={[centre[0] + 2 * size, centre[1] - size, centre[2] + 3 * size]} intensity={1.5} />
        <directionalLight position={[centre[0] - size, centre[1] + size, centre[2] + size]} intensity={0.35} />
        <Grid position={[centre[0], centre[1], min[2] - 0.04 * size]} rotation={[Math.PI / 2, 0, 0]} args={[1, 1]} infiniteGrid fadeDistance={3 * size}
          fadeStrength={1.6} cellSize={cell} sectionSize={5 * cell} cellThickness={0.6} sectionThickness={1} cellColor="#202226" sectionColor="#30333a"
          raycast={() => null} />
        {drawing.walls.filter((w) => w.triangles.length).map((w) => (
          <Wall key={w.id} id={w.id} positions={w.positions} triangles={w.triangles} rgb={colours.get(w.id) ?? [128, 128, 128]}
            lit={pointed === w.id || picked === w.id} touched={!!touched?.walls.has(w.id)} onPoint={onPoint} onPick={pick} />
        ))}
        {drawing.edges.map((e) => (touched?.edges.has(`${e.wall}:${e.edge}`)
          ? <Line key={`${e.wall}:${e.edge}`} points={pointsOf(e.points)} color={TOUCHED} lineWidth={3} raycast={() => null} />
          : <EdgeLine key={`${e.wall}:${e.edge}`} points={e.points} />))}
        {circle ? <Line points={circle} color={RING} lineWidth={2.5} depthTest={false} renderOrder={10} transparent raycast={() => null} /> : null}
        {spot ? (
          <mesh position={spot.at} raycast={() => null} renderOrder={11}>
            <sphereGeometry args={[0.012 * size, 16, 12]} /><meshBasicMaterial color={SPOT} depthTest={false} transparent />
          </mesh>
        ) : null}
        <PinSync at={spot?.at ?? null} label={spotLabel} />
        {peak ? (
          <mesh position={peak.at} raycast={() => null} renderOrder={11}>
            <sphereGeometry args={[0.01 * size, 16, 12]} /><meshBasicMaterial color={PEAK} depthTest={false} transparent />
          </mesh>
        ) : null}
        <PinSync at={peak?.at ?? null} label={peakLabel} />
        <OrbitControls makeDefault target={centre} enableDamping={false} />
        <FitCamera at={`${drawing.walls.length}|${size}`} view="home" min={min} max={max} free={canvas?.free ?? null} />
        <Drawn frame={frame} />
      </Canvas>
      {/* where it fails first, in words beside its mark: a page element moved with the view at every frame drawn */}
      {spot ? <div ref={spotLabel} className="wing-spot part-spot" aria-hidden="true"><span data-testid="part-spot">{spot.words}</span></div> : null}
      {peak ? <div ref={peakLabel} className="wing-spot part-spot part-peak" aria-hidden="true"><span data-testid="part-peak">{peak.words}</span></div> : null}
    </div>
  );
}

const pointsOf = (flat: number[]): [number, number, number][] => {
  const out: [number, number, number][] = [];
  for (let i = 0; i + 2 < flat.length; i += 3) out.push([flat[i], flat[i + 1], flat[i + 2]]);
  return out;
};
