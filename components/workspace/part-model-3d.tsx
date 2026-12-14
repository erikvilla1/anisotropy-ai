"use client";

import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { Canvas, useFrame, type ThreeEvent } from "@react-three/fiber";
import { Grid, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import type { PartDrawing } from "@/lib/studio-api";
import { firstDisplay, markWords, nearestCorner, probeLines, scaleOf, showsWords, type Display, type PartField } from "@/lib/part-field";
import { drawnCorners, drawnHoles, isWall, nearestPick, pickKey, type DrawnHole, type PartPick } from "@/lib/part-pick";
import { FitCamera } from "@/components/studio/fit-camera";
import { WebGLMissing, webglAvailable } from "@/components/studio/webgl-missing";
import { useCanvasSlots } from "./canvas-slots";
import { Drawn, niceStep, PinSync } from "./model-3d-parts";
import { FieldControls, FieldLegend, FieldMesh, type FieldView, type Probe } from "./part-field-view";

const EDGE = "#3a3e46"; // every edge, a quiet line round each wall
const TOUCHED = "#93c5fd"; // what the plan approved touches: the wing's picked blue
const POINTED = "#ffffff";
const RING = "#f4f4f5"; // a repair's site (ADR-0172 amendment 3): drawn over the walls, so a site on a hidden side still shows
const RING_SEGMENTS = 96;
const SPOT = "#f5a524"; // where it fails first (ADR-0172 amendment 8): the wing's amber of its lowest margin
const PEAK = "#7cb7ff"; // where the largest fibre stress is (ADR-0172 amendment 9), apart from where it fails first
const MARK = "#ffffff"; // the largest displacement's node, or where mode 1 moves most (ADR-0223)
const LEGEND_ROOM = 200; // the field's legend's width beside the model, kept clear when the model is framed (ADR-0223)
const PICKED = "#ffffff"; // a hole's rim, an edge or a corner pointed at or picked (ADR-0172 amendment 13)
const POINTER_PX = 7; // how near a hole's rim or an edge, in pixels on the screen, a point on a wall picks it; a corner half as far again

type Pointer = { x: number; y: number };
type Pointed = ThreeEvent<PointerEvent> | ThreeEvent<MouseEvent>;

/** The millimetres the pointer's reach covers where it meets the part: `POINTER_PX` pixels at the depth of the point hit. */
function reach(event: Pointed): number {
  const camera = event.camera as THREE.PerspectiveCamera;
  const height = (event.nativeEvent.target as HTMLElement | null)?.clientHeight || window.innerHeight || 600;
  return ((2 * event.distance * Math.tan(((camera.fov ?? 32) * Math.PI) / 360)) / height) * POINTER_PX;
}

function Wall({ id, positions, triangles, rgb, lit, touched, onPoint, onPick }: {
  id: string; positions: number[]; triangles: number[]; rgb: readonly [number, number, number]; lit: boolean; touched: boolean;
  onPoint: (event: Pointed | null, id: string) => void; onPick: (event: ThreeEvent<MouseEvent>, id: string) => void;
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
      onPointerMove={(e) => { e.stopPropagation(); document.body.style.cursor = "pointer"; onPoint(e, id); }}
      onPointerOut={() => { document.body.style.cursor = ""; onPoint(null, id); }}>
      <meshStandardMaterial color={colour} side={THREE.DoubleSide} roughness={0.62} metalness={0} polygonOffset polygonOffsetFactor={1} polygonOffsetUnits={1}
        emissive={lit ? POINTED : touched ? TOUCHED : "#000000"} emissiveIntensity={lit ? 0.16 : touched ? 0.22 : 0} />
    </mesh>
  );
}

/** The face a hole's rim bounds, drawn clear and lit faintly when the hole is pointed at or picked: a click inside the hole picks it
 * (ADR-0172 amendment 13). Laid in the rim's own plane and cut into triangles there, so a rim of any shape is filled. */
function HoleCap({ hole, lit, onPoint, onPick }: {
  hole: DrawnHole; lit: boolean; onPoint: (event: Pointed | null, pick: PartPick) => void; onPick: (event: ThreeEvent<MouseEvent>, pick: PartPick) => void;
}) {
  const geometry = useMemo(() => capOf(hole.points), [hole.points]);
  useEffect(() => () => geometry?.dispose(), [geometry]);
  if (!geometry) return null;
  const pick = { wall: hole.wall, hole: hole.hole };
  return (
    <mesh geometry={geometry} renderOrder={2} onClick={(e) => onPick(e, pick)}
      onPointerMove={(e) => { e.stopPropagation(); document.body.style.cursor = "pointer"; onPoint(e, pick); }}
      onPointerOut={() => { document.body.style.cursor = ""; onPoint(null, pick); }}>
      <meshBasicMaterial color={PICKED} transparent opacity={lit ? 0.16 : 0} depthWrite={false} side={THREE.DoubleSide} />
    </mesh>
  );
}

/** A closed line's face: its points laid in their own plane (its normal by Newell's sum), cut into triangles there; null for a line of
 * fewer than three points or none that spans a plane. */
export function capOf(flat: readonly number[]): THREE.BufferGeometry | null {
  const points: THREE.Vector3[] = [];
  for (let i = 0; i + 2 < flat.length; i += 3) points.push(new THREE.Vector3(flat[i], flat[i + 1], flat[i + 2]));
  if (points.length > 1 && points[0].distanceTo(points[points.length - 1]) < 1e-9) points.pop();
  if (points.length < 3) return null;
  const normal = new THREE.Vector3();
  points.forEach((p, i) => {
    const q = points[(i + 1) % points.length];
    normal.x += (p.y - q.y) * (p.z + q.z); normal.y += (p.z - q.z) * (p.x + q.x); normal.z += (p.x - q.x) * (p.y + q.y);
  });
  if (normal.lengthSq() === 0) return null;
  normal.normalize();
  const u = new THREE.Vector3().crossVectors(normal, Math.abs(normal.z) < 0.9 ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(1, 0, 0)).normalize();
  const v = new THREE.Vector3().crossVectors(normal, u);
  const faces = THREE.ShapeUtils.triangulateShape(points.map((p) => new THREE.Vector2(p.dot(u), p.dot(v))), []);
  if (!faces.length) return null;
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(points.flatMap((p) => [p.x, p.y, p.z])), 3));
  g.setIndex(faces.flat());
  return g;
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
 * scroll to zoom. With a solve's result field (ADR-0223), the solved mesh is drawn in the walls' place, each element coloured in twelve
 * bands by what the Display menu shows, with its legend, its edges and a probe of the element pointed at; clicking it names its wall. */
export function PartModel3D({ drawing, colours, touched, pointed, picked, ring = null, spot = null, peak = null, field = null, shows, wallName = (id) => id, onPoint, onPick }: {
  drawing: PartDrawing;
  colours: Map<string, readonly [number, number, number]>;
  touched: { walls: Set<string>; edges: Set<string> } | null;
  /** what the pointer is on and what was clicked: a wall, or a hole, an edge or a corner of one (ADR-0172 amendment 13) */
  pointed: PartPick | null; picked: PartPick | null;
  ring?: PartRing | null;
  /** where it fails first, once solved: the point in the part's millimetres and its words */
  spot?: { at: [number, number, number]; words: string } | null;
  /** where the largest fibre stress is, once solved with it: its point and words (ADR-0172 amendment 9) */
  peak?: { at: [number, number, number]; words: string } | null;
  /** the solve's values by element and node, once read (ADR-0223) */
  field?: PartField | null;
  /** what the field shows, in the page's own words, in place of the field's: a study's size picked (ADR-0224) */
  shows?: string;
  /** a wall's name as the page writes it, for the probe */
  wallName?: (id: string) => string;
  onPoint: (pick: PartPick | null, pointer: Pointer | null) => void;
  onPick: (pick: PartPick | null, pointer: Pointer | null) => void;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const spotLabel = useRef<HTMLDivElement>(null);
  const peakLabel = useRef<HTMLDivElement>(null);
  const markLabel = useRef<HTMLDivElement>(null);
  const [shownAs, setShownAs] = useState<{ field: PartField; display: Display } | null>(null);
  const [edges, setEdges] = useState(true);
  const [probe, setProbe] = useState<Probe | null>(null);
  const [look, setLook] = useState<{ view: FieldView; n: number }>({ view: "home", n: 0 }); // each pick frames the part again
  const display: Display | null = field ? (shownAs?.field === field ? shownAs.display : firstDisplay(field)) : null;
  const scale = useMemo(() => (field && display ? scaleOf(field, display) : null), [field, display]);
  const mark = useMemo(() => {
    const said = field && display ? markWords(field, display) : null;
    if (!field || !said) return null;
    const n = said.node;
    return { at: [field.nodes[3 * n], field.nodes[3 * n + 1], field.nodes[3 * n + 2]] as [number, number, number], words: said.words };
  }, [field, display]);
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
  const strengthMarks = !field || display === "used" || display === "plain"; // where it fails first, beside the strength it is read from
  const free = canvas?.free ?? null;
  const framedIn = field && free ? { ...free, left: free.left + LEGEND_ROOM } : free;
  if (webgl === false) return <WebGLMissing />;
  if (webgl === null) return <div className="studio-scene-loading" role="status">Loading the 3D view…</div>;
  const size = Math.max(max[0] - min[0], max[1] - min[1], max[2] - min[2], 1e-3);
  const centre: [number, number, number] = [(min[0] + max[0]) / 2, (min[1] + max[1]) / 2, (min[2] + max[2]) / 2];
  const cell = niceStep(size / 20);
  // a point on a wall picks the corner, the hole's rim or the edge within the pointer's reach there, else the wall (ADR-0172 amendment 13)
  const near = (event: Pointed, wall: string): PartPick => nearestPick(drawing, wall, [event.point.x, event.point.y, event.point.z], reach(event));
  const pick = (event: ThreeEvent<MouseEvent>, picked: PartPick) => {
    if (event.delta > 4) return; // a drag that turned the view, not a click
    event.stopPropagation();
    onPick(picked, { x: event.nativeEvent.clientX, y: event.nativeEvent.clientY });
  };
  const point = (event: Pointed | null, picked: PartPick) => onPoint(event ? picked : null, event ? { x: event.nativeEvent.clientX, y: event.nativeEvent.clientY } : null);
  const shownPicks = [pointed, picked].filter((p): p is PartPick => p !== null && !isWall(p));
  const lit = (wall: string) => [pointed, picked].some((p) => p !== null && isWall(p) && p.wall === wall);
  return (
    <div ref={frame} className="studio-canvas part-model" data-testid="part-model" data-drawn="false" data-walls={drawing.walls.filter((w) => w.triangles.length).length}
      data-picked={pickKey(picked)} data-pointed={pickKey(pointed)} data-touched={touched ? [...touched.walls].sort().join(" ") : ""}
      data-holes={drawnHoles(drawing).length} data-corners={drawnCorners(drawing).length}
      data-colours={[...colours].map(([id, rgb]) => `${id} ${rgb.join(",")}`).join("; ")}
      data-ring={ring && circle ? `${ring.wall} ${ring.at.join(",")} ${ring.diameter}` : ""} data-spot={spot && strengthMarks ? spot.at.join(",") : ""}
      data-peak={peak && strengthMarks ? peak.at.join(",") : ""} data-field={field && display ? display : ""}
      data-elements={field ? field.elements.length / 4 : ""}>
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
        {field && display ? (
          <FieldMesh field={field} display={display} scale={scale} edges={edges}
            onProbe={(next) => { setProbe(next); document.body.style.cursor = next ? "crosshair" : ""; }}
            onPick={(wall, event) => (wall ? pick(event, { wall }) : undefined)} />
        ) : drawing.walls.filter((w) => w.triangles.length).map((w) => (
          <Wall key={w.id} id={w.id} positions={w.positions} triangles={w.triangles} rgb={colours.get(w.id) ?? [128, 128, 128]}
            lit={lit(w.id)} touched={!!touched?.walls.has(w.id)} onPoint={(event, wall) => point(event, event ? near(event, wall) : { wall })}
            onPick={(event, wall) => pick(event, near(event, wall))} />
        ))}
        {field ? null : drawnHoles(drawing).map((h) => (
          <HoleCap key={`${h.wall}:${h.hole}`} hole={h} lit={shownPicks.some((p) => p.wall === h.wall && p.hole === h.hole)} onPoint={point} onPick={pick} />
        ))}
        {field ? null : shownPicks.map((p) => <Picked key={pickKey(p)} drawing={drawing} pick={p} size={size} />)}
        {drawing.edges.map((e) => (touched?.edges.has(`${e.wall}:${e.edge}`)
          ? <Line key={`${e.wall}:${e.edge}`} points={pointsOf(e.points)} color={TOUCHED} lineWidth={3} raycast={() => null} />
          : field ? null : <EdgeLine key={`${e.wall}:${e.edge}`} points={e.points} />))}
        {circle ? <Line points={circle} color={RING} lineWidth={2.5} depthTest={false} renderOrder={10} transparent raycast={() => null} /> : null}
        {spot && strengthMarks ? (
          <mesh position={spot.at} raycast={() => null} renderOrder={11}>
            <sphereGeometry args={[0.012 * size, 16, 12]} /><meshBasicMaterial color={SPOT} depthTest={false} transparent />
          </mesh>
        ) : null}
        <PinSync at={strengthMarks ? spot?.at ?? null : null} label={spotLabel} />
        {peak && strengthMarks ? (
          <mesh position={peak.at} raycast={() => null} renderOrder={11}>
            <sphereGeometry args={[0.01 * size, 16, 12]} /><meshBasicMaterial color={PEAK} depthTest={false} transparent />
          </mesh>
        ) : null}
        <PinSync at={strengthMarks ? peak?.at ?? null : null} label={peakLabel} />
        {field && strengthMarks && spot && peak ? <Apart first={spot.at} second={peak.at} labels={[spotLabel, peakLabel]} /> : null}
        {mark ? (
          <mesh position={mark.at} raycast={() => null} renderOrder={11}>
            <sphereGeometry args={[0.01 * size, 16, 12]} /><meshBasicMaterial color={MARK} depthTest={false} transparent />
          </mesh>
        ) : null}
        <PinSync at={mark?.at ?? null} label={markLabel} />
        <OrbitControls makeDefault target={centre} enableDamping={false} />
        <FitCamera at={`${drawing.walls.length}|${size}|${field ? "field" : ""}|${look.view}|${look.n}`} view={look.view} min={min} max={max} free={framedIn} />
        <Drawn frame={frame} />
      </Canvas>
      {/* where it fails first, in words beside its mark: a page element moved with the view at every frame drawn */}
      {spot && strengthMarks ? <div ref={spotLabel} className="wing-spot part-spot" aria-hidden="true"><span data-testid="part-spot">{spot.words}</span></div> : null}
      {peak && strengthMarks ? <div ref={peakLabel} className="wing-spot part-spot part-peak" aria-hidden="true"><span data-testid="part-peak">{peak.words}</span></div> : null}
      {mark ? <div ref={markLabel} className="wing-spot part-spot part-field-mark" aria-hidden="true"><span data-testid="part-field-mark">{mark.words}</span></div> : null}
      {field && display ? (
        <div className="part-field-over" style={{ left: (free?.left ?? 0) + 12, top: (free?.top ?? 0) + 12 }}>
          <FieldControls field={field} display={display} onDisplay={(next) => setShownAs({ field, display: next })} view={look.view}
            onView={(view) => setLook((v) => ({ view, n: v.n + 1 }))} edges={edges} onEdges={setEdges} />
          <FieldLegend field={field} display={display} scale={scale} />
          {shows ?? showsWords(field) ? <p className="part-field-shows" data-testid="part-field-shows">{shows ?? showsWords(field)}</p> : null}
        </div>
      ) : null}
      {field && display && probe ? <FieldProbe frame={frame} probe={probe} lines={probeLines(field, display, probe.element, nearestCorner(field, probe.element, probe.point), wallName)} /> : null}
    </div>
  );
}

/** Two marks' words kept apart over the values by element (ADR-0223): the higher mark's above it, the lower's below, at every frame
 * drawn, so neither lies on the other nor on the colours between them. */
function Apart({ first, second, labels }: { first: readonly [number, number, number]; second: readonly [number, number, number];
  labels: [RefObject<HTMLDivElement | null>, RefObject<HTMLDivElement | null>] }) {
  const v = useMemo(() => [new THREE.Vector3(), new THREE.Vector3()], []);
  useFrame(({ camera }) => {
    const [a, b] = [labels[0].current, labels[1].current];
    if (!a || !b) return;
    const higher = v[0].set(first[0], first[1], first[2]).project(camera).y >= v[1].set(second[0], second[1], second[2]).project(camera).y;
    a.dataset.place = higher ? "above" : "below";
    b.dataset.place = higher ? "below" : "above";
  });
  return null;
}

/** The values of the element pointed at, beside the pointer and kept within the view. */
function FieldProbe({ frame, probe, lines }: { frame: RefObject<HTMLDivElement | null>; probe: Probe; lines: string[] }) {
  const box = frame.current?.getBoundingClientRect();
  if (!box) return null;
  const x = probe.x - box.left, y = probe.y - box.top;
  return (
    <div className="part-field-probe" data-testid="part-field-probe" role="status"
      style={{ left: Math.max(8, Math.min(x + 14, box.width - 240)), top: Math.max(8, Math.min(y + 14, box.height - 24 - 18 * lines.length)) }}>
      {lines.map((line, i) => <div key={i} className={i ? "" : "part-field-probe-head"}>{line}</div>)}
    </div>
  );
}

const pointsOf = (flat: number[]): [number, number, number][] => {
  const out: [number, number, number][] = [];
  for (let i = 0; i + 2 < flat.length; i += 3) out.push([flat[i], flat[i + 1], flat[i + 2]]);
  return out;
};

/** What is pointed at or picked, drawn over the part (ADR-0172 amendment 13): a hole's rim or an edge as a white line, a corner as a
 * white point. */
function Picked({ drawing, pick, size }: { drawing: PartDrawing; pick: PartPick; size: number }) {
  if (pick.hole) {
    const rim = drawnHoles(drawing).find((h) => h.wall === pick.wall && h.hole === pick.hole);
    return rim ? <Line points={pointsOf(rim.points)} color={PICKED} lineWidth={2.5} depthTest={false} renderOrder={12} transparent raycast={() => null} /> : null;
  }
  if (pick.edge) {
    return <>{drawing.edges.filter((e) => e.wall === pick.wall && e.edge === pick.edge).map((e, i) => (
      <Line key={i} points={pointsOf(e.points)} color={PICKED} lineWidth={3} depthTest={false} renderOrder={12} transparent raycast={() => null} />
    ))}</>;
  }
  const corner = pick.corner ? drawnCorners(drawing).find((c) => c.wall === pick.wall && c.edges[0] === pick.corner![0] && c.edges[1] === pick.corner![1]) : undefined;
  return corner ? (
    <mesh position={corner.at_mm as [number, number, number]} raycast={() => null} renderOrder={12}>
      <sphereGeometry args={[0.008 * size, 16, 12]} /><meshBasicMaterial color={PICKED} depthTest={false} transparent />
    </mesh>
  ) : null;
}
