"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { Edges, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import type { Sketch } from "@/lib/studio-sketch";
import { HELD, LOADED } from "@/lib/studio-colors";
import { useCanvasSlots } from "@/components/workspace/canvas-slots";
import type { Look } from "@/components/workspace/stage-tools";
import { HandleDots, HandleTracker, type HandleProps, type HandleView } from "./drag-handles";
import { FitCamera } from "./fit-camera";
import { PRESENTATION_MATERIAL, PresentationLighting } from "./scene-lighting";
import { WebGLMissing, webglAvailable } from "./webgl-missing";

const EDGE_COLOR = "#909090";
const BOX_COLOR = "#a0a0a0";
const TAB_COLOR = "#b9a77a"; // a glass/epoxy tab's colour; a drawing, not a result
const GAUGE_COLOR = "#dedede"; // the neutral grey of #d9e2d3's lightness (ADR-0078)
const GHOST_COLOR = "#8f949b"; // the part as it is, dashed under a change shown over it (ADR-0149)
const LIFT = 1e-3;

type P = [number, number, number];

function frame(x0: number, y0: number, x1: number, y1: number, z: number): P[] {
  return [[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z], [x0, y0, z]];
}

function circle(cx: number, cy: number, r: number, z: number, n = 48): P[] {
  return Array.from({ length: n + 1 }, (_, i) => [cx + r * Math.cos((2 * Math.PI * i) / n), cy + r * Math.sin((2 * Math.PI * i) / n), z] as P);
}

/** A bonded tab as a prism along the width: its profile in the length-thickness plane is the tab's length at the coupon's face and the
 * length less thickness / tan(bevel) at its outer face, the bevel facing the gauge section (ADR-0072). `y0` is the end of the coupon, `dir`
 * points into the coupon, `z0` is the face it sits on and `up` the side it grows to. */
function TabBlock({ y0, dir, z0, up, length, thickness, bevel, width }: {
  y0: number; dir: 1 | -1; z0: number; up: 1 | -1; length: number; thickness: number; bevel: number; width: number;
}) {
  const run = bevel >= 90 ? 0 : Math.min(length, thickness / Math.tan((bevel * Math.PI) / 180));
  const shape = new THREE.Shape();
  shape.moveTo(y0, z0);
  shape.lineTo(y0 + dir * length, z0);
  shape.lineTo(y0 + dir * (length - run), z0 + up * thickness);
  shape.lineTo(y0, z0 + up * thickness);
  shape.closePath();
  const geometry = new THREE.ExtrudeGeometry(shape, { depth: width, bevelEnabled: false });
  geometry.applyMatrix4(new THREE.Matrix4().set(0, 0, 1, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1)); // the shape's (u, v) to (y, z), its depth to x
  return (
    <mesh geometry={geometry}>
      <meshStandardMaterial color={TAB_COLOR} roughness={0.7} side={THREE.DoubleSide} />
      <Edges color={EDGE_COLOR} />
    </mesh>
  );
}

/** A dog-bone's slab (ADR-0075): its outline, from `outlinePoints`, extruded through the thickness and centred on the mid-plane. */
function DogboneSlab({ outline, thickness }: { outline: [number, number][]; thickness: number }) {
  const geometry = useMemo(() => {
    const shape = new THREE.Shape(outline.map(([x, y]) => new THREE.Vector2(x, y)));
    const extruded = new THREE.ExtrudeGeometry(shape, { depth: thickness, bevelEnabled: false, curveSegments: 1 });
    extruded.translate(0, 0, -thickness / 2);
    return extruded;
  }, [outline, thickness]);
  return (
    <mesh geometry={geometry} name="dogbone">
      <meshPhysicalMaterial {...PRESENTATION_MATERIAL} side={THREE.DoubleSide} />
      <Edges color={EDGE_COLOR} threshold={20} />
    </mesh>
  );
}

/** The part as it is, under a change shown over it (ADR-0149): its outline, its tab lines and its hole, dashed, centred on the part as
 * changed (a coupon grows at both ends, as its centre stays where the grips centre it), so where each edge was is seen beside where it
 * goes. */
function Ghost({ ghost, z, at }: { ghost: Sketch; z: number; at: [number, number] }) {
  const { width: w, length: l } = ghost;
  const dash = { dashed: true, dashSize: Math.max(w, l) / 80, gapSize: Math.max(w, l) / 120, color: GHOST_COLOR, lineWidth: 1.5 } as const;
  const outline: P[] = ghost.dogbone ? [...ghost.dogbone.outline, ghost.dogbone.outline[0]].map(([x, y]) => [x, y, z] as P) : frame(0, 0, w, l, z);
  return (
    <group name="ghost" position={[at[0], at[1], 0]}>
      <Line points={outline} {...dash} />
      {ghost.tabs !== null ? <><Line points={[[0, ghost.tabs, z], [w, ghost.tabs, z]]} {...dash} /><Line points={[[0, l - ghost.tabs, z], [w, l - ghost.tabs, z]]} {...dash} /></> : null}
      {ghost.hole !== null ? <Line points={circle(w / 2, l / 2, ghost.hole / 2, z)} {...dash} /> : null}
    </group>
  );
}

/** The typed rows as a sketch (ADR-0062): a slab the size of the coupon or its dog-bone outline (ADR-0075), its tab bands, its hole, the
 * support and nose lines of a bending coupon and a plate's drawn boxes. Not meshed: the package's preview replaces it after the check.
 * On the CAD page a change shown over the part draws the part as changed, with the part as it is dashed (`ghost`, ADR-0149), and the
 * coupon's sizes have drag handles (`handles`, ADR-0155): while one is dragged the view stays where it was, so the dot stays under the
 * pointer, and it frames the part again once the drag is over. */
export function SketchCanvas({ sketch, ghost = null, handles = null, look = { view: "home", n: 0 } }: { sketch: Sketch; ghost?: Sketch | null; handles?: HandleProps | null; look?: Look }) {
  const [webgl, setWebgl] = useState<boolean | null>(null);
  const canvas = useCanvasSlots(); // in the canvas shell the sketch is framed in the part of the window left clear, as the model is (ADR-0134 amendment 1)
  useEffect(() => { setWebgl(webglAvailable()); }, []);
  const { width: w, length: l, thickness: t } = sketch;
  const size = Math.max(w, l, ghost?.width ?? 0, ghost?.length ?? 0, 1);
  // the part as it is, centred on the part as changed; the camera frames both
  const ghostAt: [number, number] = ghost ? [(w - ghost.width) / 2, (l - ghost.length) / 2] : [0, 0];
  const x0 = Math.min(0, ghostAt[0]), y0 = Math.min(0, ghostAt[1]);
  const x1 = Math.max(w, ghostAt[0] + (ghost?.width ?? 0)), y1 = Math.max(l, ghostAt[1] + (ghost?.length ?? 0));
  const top = t / 2 + LIFT * size;
  const centre = [w / 2, l / 2] as const;
  const across = sketch.dogbone?.narrowWidth ?? w; // the knife edges sit within the narrow section of a dog-bone
  const below = t / 2 + (sketch.tabThickness ?? 0) + LIFT * size, above = below + (sketch.noses.length ? 0.18 * size : 0);
  // the view as framed before a drag, kept while a dot is dragged (ADR-0155)
  const framing = { at: `${x0}:${x1}x${y0}:${y1}x${t}`, min: [x0, y0, -below] as const, max: [x1, y1, above] as const, centre, top };
  const kept = useRef(framing);
  const hold = handles?.dragging != null;
  if (!hold) kept.current = framing;
  const view = kept.current;
  const handleView = useRef<HandleView>(null);
  const handleDots = useRef(new Map<string, HTMLDivElement>());
  if (webgl === false) return <WebGLMissing />;
  if (webgl === null) return <div className="studio-scene-loading" role="status">Loading the 3D view…</div>;
  return (
    <div className="studio-scene-wrap">
    <div className="studio-canvas" data-testid="sketch-scene" data-mode="presentation">
      <Canvas frameloop="demand" dpr={[1, 2]} gl={{ toneMapping: THREE.ACESFilmicToneMapping }} camera={{ position: [centre[0] + 0.9 * size, centre[1] - 1.1 * size, 0.9 * size], up: [0, 0, 1], fov: 32, near: size / 1000, far: size * 40 }}>
        {canvas ? null : <color attach="background" args={["#0d0d0d"]} />}
        <PresentationLighting size={size} centre={centre} floor={-t / 2 - 0.004 * size} />
        {sketch.dogbone !== null ? <DogboneSlab outline={sketch.dogbone.outline} thickness={t} /> : (
          <mesh position={[centre[0], centre[1], 0]}>
            <boxGeometry args={[w, l, t]} />
            <meshPhysicalMaterial {...PRESENTATION_MATERIAL} side={THREE.DoubleSide} />
            <Edges color={EDGE_COLOR} />
          </mesh>
        )}
        {sketch.tabs !== null ? (
          <>
            <Line points={frame(0, 0, w, sketch.tabs, top)} color={HELD} lineWidth={2} />
            <Line points={frame(0, l - sketch.tabs, w, l, top)} color={HELD} lineWidth={2} />
          </>
        ) : null}
        {sketch.tabs !== null && sketch.tabThickness !== null && sketch.tabBevel !== null ? (
          <group name="tab-blocks">
            {([[0, 1], [l, -1]] as const).flatMap(([y0, dir]) => ([[t / 2, 1], [-t / 2, -1]] as const).map(([z0, up]) => (
              <TabBlock key={`${y0}-${z0}`} y0={y0} dir={dir} z0={z0} up={up} length={sketch.tabs as number} thickness={sketch.tabThickness as number}
                bevel={sketch.tabBevel as number} width={w} />
            )))}
          </group>
        ) : null}
        {sketch.hole !== null ? <Line points={circle(centre[0], centre[1], sketch.hole / 2, top)} color={EDGE_COLOR} lineWidth={2} /> : null}
        {sketch.strain !== null ? ([-1, 1] as const).map((side) => (
          <Line key={`k${side}`} points={[[centre[0] - 0.2 * across, centre[1] + side * (sketch.strain as { length: number }).length / 2, top],
            [centre[0] + 0.2 * across, centre[1] + side * (sketch.strain as { length: number }).length / 2, top]]} color={GAUGE_COLOR} lineWidth={3} />
        )) : null}
        {sketch.supports.map((y, i) => <Line key={`s${i}`} points={[[0, y, -top], [w, y, -top]]} color={HELD} lineWidth={3} />)}
        {sketch.noses.map((y, i) => (
          <group key={`n${i}`}>
            <Line points={[[0, y, top], [w, y, top]]} color={LOADED} lineWidth={3} />
            <arrowHelper args={[new THREE.Vector3(0, 0, -1), new THREE.Vector3(centre[0], y, top + 0.18 * size), 0.18 * size, LOADED, 0.054 * size, 0.027 * size]} />
          </group>
        ))}
        {sketch.boxes.map((box, i) => <Line key={`b${i}`} points={frame(box.x0, box.y0, box.x1, box.y1, top)} color={BOX_COLOR} lineWidth={2} />)}
        {ghost ? <Ghost ghost={ghost} z={top + LIFT * size} at={ghostAt} /> : null}
        {handles?.list.length ? <HandleTracker handles={handles.list} z={view.top} view={handleView} dots={handleDots} /> : null}
        <OrbitControls makeDefault target={[view.centre[0], view.centre[1], 0]} enableDamping={false} enabled={!hold} />
        {canvas ? <FitCamera at={`${view.at}|${look.view}|${look.n}`} view={look.view} min={view.min} max={view.max} free={canvas.free} /> : null}
      </Canvas>
      {handles?.list.length ? <HandleDots handles={handles} z={view.top} view={handleView} dots={handleDots} /> : null}
    </div>
      <p className="studio-scene-key">
        {sketch.tabs !== null ? <span><span className="studio-key-swatch" style={{ borderColor: HELD }} aria-hidden="true" /> the tabs</span> : null}
        {sketch.supports.length ? <span><span className="studio-key-swatch" style={{ borderColor: HELD }} aria-hidden="true" /> the supports</span> : null}
        {sketch.noses.length ? <span><span className="studio-key-swatch" style={{ borderColor: LOADED }} aria-hidden="true" /> the loading nose{sketch.noses.length > 1 ? "s" : ""}</span> : null}
        {sketch.boxes.length ? <span><span className="studio-key-swatch" style={{ borderColor: BOX_COLOR }} aria-hidden="true" /> the drawn boxes</span> : null}
        {sketch.tabThickness !== null ? <span><span className="studio-key-swatch" style={{ borderColor: TAB_COLOR }} aria-hidden="true" /> the bonded tabs</span> : null}
        {sketch.strain !== null ? <span><span className="studio-key-swatch" style={{ borderColor: GAUGE_COLOR }} aria-hidden="true" /> the {sketch.strain.device}&apos;s knife edges</span> : null}
        {ghost ? <span data-testid="sketch-ghost-key"><span className="studio-key-swatch" style={{ borderColor: GHOST_COLOR, borderStyle: "dashed" }} aria-hidden="true" /> the part as it is now</span> : null}
      </p>
    </div>
  );
}
