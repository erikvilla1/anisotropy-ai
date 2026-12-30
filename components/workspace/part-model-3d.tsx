"use client";

import type { PlanPlace } from "@/lib/part-clicks";
import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import type { ThreeEvent } from "@react-three/fiber";
import { Line } from "@react-three/drei";
import * as THREE from "three";
import type { PartDrawing, PartResult, PartSetup } from "@/lib/studio-api";
import { partMarks, setupMarks } from "@/lib/part-links";
import { firstDisplay, markWords, nearestCorner, probeLines, scaleOf, showsWords, type Display, type PartField } from "@/lib/part-field";
import { drawnCorners, drawnHoles, isWall, nearestPick, pickKey, type DrawnHole, type PartPick } from "@/lib/part-pick";
import { FitCamera } from "@/components/studio/fit-camera";
import { EdgeLines } from "@/components/studio/edge-lines";
import { ModelCanvas } from "@/components/studio/model-canvas";
import { useModelGround } from "@/components/studio/use-model-ground";
import { OVER_COLORS } from "@/components/studio/part-material";
import { PartShade } from "@/components/studio/part-shade";
import { Slot, useCanvasSlots } from "./canvas-slots";
import { ModelLabels, ModelLabelsSync } from "./model-labels";
import { LookFrom, StageMenu, ViewButton } from "./stage-tools";
import { DamagePlace, placeBox } from "./part-damage-3d";
import type { DamageDrawn } from "@/lib/part-damage";
import { Drawn } from "./model-3d-parts";
import { FieldLegend, FieldMesh, FieldResult, type FieldView, type Probe } from "./part-field-view";

const TOUCHED = "#2f7fe0"; // the edges the plan approved touches, a blue that reads on either ground
const RING_SEGMENTS = 96;
const POINTER_PX = 7; // how near a hole's rim or an edge, in pixels on the screen, a point on a wall picks it; a corner half as far again

type Pointer = { x: number; y: number };
type Pointed = ThreeEvent<PointerEvent> | ThreeEvent<MouseEvent>;

/** The millimetres the pointer's reach covers where it meets the part: `POINTER_PX` pixels, the same near and far in a parallel view, whose
 * zoom is the pixels of a millimetre. */
const reach = (event: Pointed): number => POINTER_PX / (event.camera as THREE.OrthographicCamera).zoom;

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
  const colour = `#${rgb.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("")}`;
  return (
    <mesh geometry={geometry} onClick={(e) => onPick(e, id)}
      onPointerMove={(e) => { e.stopPropagation(); document.body.style.cursor = "pointer"; onPoint(e, id); }}
      onPointerOut={() => { document.body.style.cursor = ""; onPoint(null, id); }}>
      <PartShade color={colour} picked={lit ? 1 : touched ? 0.4 : 0} />
    </mesh>
  );
}

/** The face a hole's rim bounds, drawn clear and lit faintly when the hole is pointed at or picked: a click inside the hole picks it
 * (ADR-0172 amendment 13). Laid in the rim's own plane and cut into triangles there, so a rim of any shape is filled. */
function HoleCap({ hole, lit, color, onPoint, onPick }: {
  hole: DrawnHole; lit: boolean; color: string; onPoint: (event: Pointed | null, pick: PartPick) => void; onPick: (event: ThreeEvent<MouseEvent>, pick: PartPick) => void;
}) {
  const geometry = useMemo(() => capOf(hole.points), [hole.points]);
  useEffect(() => () => geometry?.dispose(), [geometry]);
  if (!geometry) return null;
  const pick = { wall: hole.wall, hole: hole.hole };
  return (
    <mesh geometry={geometry} renderOrder={2} onClick={(e) => onPick(e, pick)}
      onPointerMove={(e) => { e.stopPropagation(); document.body.style.cursor = "pointer"; onPoint(e, pick); }}
      onPointerOut={() => { document.body.style.cursor = ""; onPoint(null, pick); }}>
      <meshBasicMaterial color={color} transparent opacity={lit ? 0.22 : 0} depthWrite={false} side={THREE.DoubleSide} />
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
  const pairs = useMemo(() => { // each stretch of the line as a pair of points
    const out: number[] = [];
    for (let i = 3; i + 2 < points.length; i += 3) out.push(...points.slice(i - 3, i + 3));
    return Float32Array.from(out);
  }, [points]);
  return <EdgeLines points={pairs} />;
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
export function PartModel3D({ drawing, colours, touched, pointed, picked, clicked = [], planned = [], ring = null, place = null, patch = false, at = null, spot = null, peak = null, field = null, result = null, solvedSetup = null, shows, wallName = (id) => id, onPoint, onPick }: {
  drawing: PartDrawing;
  colours: Map<string, readonly [number, number, number]>;
  touched: { walls: Set<string>; edges: Set<string> } | null;
  /** what the pointer is on and what was clicked: a wall, or a hole, an edge or a corner of one (ADR-0172 amendment 13) */
  pointed: PartPick | null; picked: PartPick | null;
  /** the places clicked for the message, and where a plan waiting for approval goes: lit until it is sent, and until it is approved */
  clicked?: readonly PartPick[]; planned?: readonly PlanPlace[];
  ring?: PartRing | null;
  /** damage on a wall (ADR-0237): where a plan says it is, before anything is solved, or as it was solved, with its patch's circles; and
   * whether the patch itself is drawn, lifted off the wall */
  place?: DamageDrawn | null; patch?: boolean;
  /** the size of each load the field of a damaged part is drawn at, by the load's id: its loads and supports are then marked from the setup */ at?: ReadonlyMap<string, string> | null;
  /** where it fails first, once solved: the point in the part's millimetres and its words */
  spot?: { at: [number, number, number]; words: string } | null;
  /** where the largest fibre stress is, once solved with it: its point and words (ADR-0172 amendment 9) */
  peak?: { at: [number, number, number]; words: string } | null;
  /** the solve's values by element and node, once read (ADR-0223) */
  field?: PartField | null;
  /** the answer whose loads and supports are labelled, once solved (ADR-0227 amendment 4) */
  result?: PartResult | null;
  /** the setup that answer was solved with */
  solvedSetup?: PartSetup | null;
  /** what the field shows, in the page's own words, in place of the field's: a study's size picked (ADR-0224) */
  shows?: string;
  /** a wall's name as the page writes it, for the probe */
  wallName?: (id: string) => string;
  onPoint: (pick: PartPick | null, pointer: Pointer | null) => void;
  /** `at` is the point of the part under the pointer, and `add` a click with Shift held (ADR-0253) */
  onPick: (pick: PartPick | null, pointer: Pointer | null, at?: number[], add?: boolean) => void;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const layer = useRef<HTMLDivElement>(null);
  const [setup, setSetup] = useState({ loads: true, supports: true });
  const [shownAs, setShownAs] = useState<{ field: PartField; display: Display } | null>(null);
  const [edges, setEdges] = useState(true);
  const [probe, setProbe] = useState<Probe | null>(null);
  const [picks, setLook] = useState<{ view: FieldView; n: number }>({ view: "home", n: 0 }); // each pick frames the part again
  const look = patch && !picks.n ? { view: "place" as const, n: 0 } : picks; // a patch is first seen close up, until a view is picked
  const display: Display | null = field ? (shownAs?.field === field ? shownAs.display : firstDisplay(field)) : null;
  const scale = useMemo(() => (field && display ? scaleOf(field, display) : null), [field, display]);
  const mark = useMemo(() => {
    const said = field && display ? markWords(field, display) : null;
    if (!field || !said) return null;
    const n = said.node;
    return { at: [field.nodes[3 * n], field.nodes[3 * n + 1], field.nodes[3 * n + 2]] as [number, number, number], words: said.words };
  }, [field, display]);
  const [ground] = useModelGround(), over = OVER_COLORS[ground];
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
  const drawn = useMemo(() => at
    ? setupMarks(solvedSetup, drawing, at, { mark }, setup)
    : partMarks(result, solvedSetup, drawing, { spot: strengthMarks ? spot : null, peak: strengthMarks ? peak : null, mark }, setup), [result, solvedSetup, drawing, strengthMarks, spot, peak, mark, setup, at]);
  const box = useMemo(() => (place ? placeBox(place, patch) : null), [place, patch]);
  // the part with the patch lifted off it, or the damage alone, close up; the part as it was framed where neither is drawn
  const close = look.view === "place" && box !== null;
  const [low, high] = useMemo((): [[number, number, number], [number, number, number]] => (close && box ? box
    : box && patch ? [min.map((v, i) => Math.min(v, box[0][i])) as [number, number, number], max.map((v, i) => Math.max(v, box[1][i])) as [number, number, number]] : [min, max]), [close, box, patch, min, max]);
  const size = Math.max(max[0] - min[0], max[1] - min[1], max[2] - min[2], 1e-3);
  const centre: [number, number, number] = [(min[0] + max[0]) / 2, (min[1] + max[1]) / 2, (min[2] + max[2]) / 2];
  // a point on a wall picks the corner, the hole's rim or the edge within the pointer's reach there, else the wall (ADR-0172 amendment 13)
  const near = (event: Pointed, wall: string): PartPick => nearestPick(drawing, wall, [event.point.x, event.point.y, event.point.z], reach(event));
  const pick = (event: ThreeEvent<MouseEvent>, picked: PartPick) => {
    if (event.delta > 4) return; // a drag that turned the view, not a click
    event.stopPropagation();
    onPick(picked, { x: event.nativeEvent.clientX, y: event.nativeEvent.clientY }, [event.point.x, event.point.y, event.point.z], event.nativeEvent.shiftKey);
  };
  const point = (event: Pointed | null, picked: PartPick) => onPoint(event ? picked : null, event ? { x: event.nativeEvent.clientX, y: event.nativeEvent.clientY } : null);
  // each once: a place pointed at, clicked and in the message is one line on the model
  const lines = [...new Map([pointed, picked, ...clicked].filter((p): p is PartPick => p !== null).map((p) => [pickKey(p), p])).values()];
  const shownPicks = lines.filter((p) => !isWall(p));
  const plannedWalls = new Set(planned.filter((p) => isWall(p.pick) && !p.at).map((p) => p.pick.wall));
  const lit = (wall: string) => lines.some((p) => isWall(p) && p.wall === wall);
  return (
    <div ref={frame} className="mc studio-canvas part-model" data-testid="part-model" data-ground={ground} data-drawn="false" data-walls={drawing.walls.filter((w) => w.triangles.length).length}
      data-picked={pickKey(picked)} data-pointed={pickKey(pointed)} data-clicked={clicked.map(pickKey).join("; ")} data-planned={planned.map((p) => pickKey(p.pick)).join("; ")} data-touched={touched ? [...touched.walls].sort().join(" ") : ""}
      data-holes={drawnHoles(drawing).length} data-corners={drawnCorners(drawing).length}
      data-colours={[...colours].map(([id, rgb]) => `${id} ${rgb.join(",")}`).join("; ")}
      data-ring={ring && circle ? `${ring.wall} ${ring.at.join(",")} ${ring.diameter}` : ""} data-spot={spot && strengthMarks ? spot.at.join(",") : ""}
      data-place={place ? `${place.wall} ${place.at.join(",")} ${place.diameter}` : ""} data-circles={place ? place.circles.length : ""} data-patch={place && patch && place.steps.length ? place.steps.length : ""}
      data-peak={peak && strengthMarks ? peak.at.join(",") : ""} data-field={field && display ? display : ""}
      data-elements={field ? field.elements.length / 4 : ""}>
      <ModelCanvas size={size} target={centre} onMissed={() => onPick(null, null)}>
        {field && display ? (
          <FieldMesh field={field} display={display} scale={scale} edges={edges}
            onProbe={(next) => { setProbe(next); document.body.style.cursor = next ? "crosshair" : ""; }}
            onPick={(wall, event) => (wall ? pick(event, { wall }) : undefined)} />
        ) : drawing.walls.filter((w) => w.triangles.length).map((w) => (
          <Wall key={w.id} id={w.id} positions={w.positions} triangles={w.triangles} rgb={colours.get(w.id) ?? [128, 128, 128]}
            lit={lit(w.id)} touched={!!touched?.walls.has(w.id) || plannedWalls.has(w.id)} onPoint={(event, wall) => point(event, event ? near(event, wall) : { wall })}
            onPick={(event, wall) => pick(event, near(event, wall))} />
        ))}
        {field ? null : drawnHoles(drawing).map((h) => (
          <HoleCap key={`${h.wall}:${h.hole}`} hole={h} color={over.picked} lit={shownPicks.some((p) => p.wall === h.wall && p.hole === h.hole)} onPoint={point} onPick={pick} />
        ))}
        {field ? null : shownPicks.map((p) => <Picked key={pickKey(p)} drawing={drawing} pick={p} size={size} color={over.picked} />)}
        {planned.map((p) => (p.at ? (
          <mesh key={`planned:${p.at.join(",")}`} position={p.at as [number, number, number]} raycast={() => null} renderOrder={11}>
            <sphereGeometry args={[0.008 * size, 16, 12]} /><meshBasicMaterial color={TOUCHED} depthTest={false} transparent />
          </mesh>
        ) : isWall(p.pick) ? null : <Picked key={`planned:${p.does}:${pickKey(p.pick)}`} drawing={drawing} pick={p.pick} size={size} color={TOUCHED} />))}
        {drawing.edges.map((e) => (touched?.edges.has(`${e.wall}:${e.edge}`)
          ? <Line key={`${e.wall}:${e.edge}`} points={pointsOf(e.points)} color={TOUCHED} lineWidth={3} raycast={() => null} />
          : field && lit(e.wall) ? <Line key={`${e.wall}:${e.edge}`} points={pointsOf(e.points)} color={over.picked} lineWidth={2} raycast={() => null} /> : <EdgeLine key={`${e.wall}:${e.edge}`} points={e.points} />))}
        {circle ? <Line points={circle} color={over.ring} lineWidth={2.5} depthTest={false} renderOrder={10} transparent raycast={() => null} /> : null}
        {place ? <DamagePlace place={place} patch={patch} ring={over.ring} fill={!field} /> : null}
        <FitCamera at={`${drawing.walls.length}|${size}|${field && !place ? "field" : ""}|${look.view}|${look.n}|${patch ? "patch" : ""}`} view={close ? "home" : look.view === "place" ? "home" : look.view} min={low} max={high} free={free} />
        <ModelLabelsSync marks={drawn} layer={layer} free={free} />
        <Drawn frame={frame} />
      </ModelCanvas>
      <ModelLabels marks={drawn} layer={layer} />
      <Slot name="show">
        {field && display ? <FieldResult field={field} display={display} onDisplay={(next) => setShownAs({ field, display: next })} /> : null}
        {result || at ? <StageMenu label="Layers" testId="part-menu-layers" groups={[{ many: true, items: [
          ...(field ? [{ id: "edges", label: "Mesh lines", title: "The elements' edges", on: edges, onPick: () => setEdges(!edges), testId: "part-field-edges" }] : []),
          { id: "loads", label: "Loads", on: setup.loads, onPick: () => setSetup((s) => ({ ...s, loads: !s.loads })) },
          { id: "supports", label: "Supports", on: setup.supports, onPick: () => setSetup((s) => ({ ...s, supports: !s.supports })) }] }]} /> : null}
        {place ? <ViewButton views={["home", "top", "place"] as const} onLook={(view) => setLook((l) => ({ view, n: l.n + 1 }))}
          names={{ home: { title: "The whole part" }, top: { title: "Straight from above" }, place: { label: "Close-up on the damage", title: "The damage and its patch, filling the view" } }} />
          : <LookFrom setLook={(next) => setLook((l) => next(l.view === "place" ? { view: "home", n: l.n } : { view: l.view, n: l.n }))} />}
      </Slot>
      {field && display ? (
        <Slot name="key">
          <FieldLegend field={field} display={display} scale={scale} />
          {shows ?? showsWords(field) ? <p className="part-field-shows" data-testid="part-field-shows">{shows ?? showsWords(field)}</p> : null}
        </Slot>
      ) : null}
      {field && display && probe ? <FieldProbe frame={frame} probe={probe} lines={probeLines(field, display, probe.element, nearestCorner(field, probe.element, probe.point), wallName)} /> : null}
    </div>
  );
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

/** What is pointed at or picked, drawn over the part (ADR-0172 amendment 13): a hole's rim or an edge as a blue line, a corner as a
 * blue point. */
function Picked({ drawing, pick, size, color }: { drawing: PartDrawing; pick: PartPick; size: number; color: string }) {
  if (pick.hole) {
    const rim = drawnHoles(drawing).find((h) => h.wall === pick.wall && h.hole === pick.hole);
    return rim ? <Line points={pointsOf(rim.points)} color={color} lineWidth={2.5} depthTest={false} renderOrder={12} transparent raycast={() => null} /> : null;
  }
  if (pick.edge) {
    return <>{drawing.edges.filter((e) => e.wall === pick.wall && e.edge === pick.edge).map((e, i) => (
      <Line key={i} points={pointsOf(e.points)} color={color} lineWidth={3} depthTest={false} renderOrder={12} transparent raycast={() => null} />
    ))}</>;
  }
  const corner = pick.corner ? drawnCorners(drawing).find((c) => c.wall === pick.wall && c.edges[0] === pick.corner![0] && c.edges[1] === pick.corner![1]) : undefined;
  return corner ? (
    <mesh position={corner.at_mm as [number, number, number]} raycast={() => null} renderOrder={12}>
      <sphereGeometry args={[0.008 * size, 16, 12]} /><meshBasicMaterial color={color} depthTest={false} transparent />
    </mesh>
  ) : null;
}
