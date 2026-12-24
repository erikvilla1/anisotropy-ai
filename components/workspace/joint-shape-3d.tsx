"use client";

import { memo, useEffect, useMemo, useRef, useState, type MutableRefObject } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Edges, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { goneEdges, type JointShape, type ShapeSize } from "@/lib/joint-shape";
import { FitCamera, type FitView } from "@/components/studio/fit-camera";
import { WebGLMissing, webglAvailable } from "@/components/studio/webgl-missing";
import { useCanvasSlots } from "./canvas-slots";
import { Drawn } from "./model-3d-parts";

const PART = { load_in: "#7c8591", load_out: "#b4b9c2", adhesive: "#d9a03f" } as const;
const EDGE = "#101216", GHOST = "#ffffff";
type P = [number, number, number];

/** One block of the joint: a part in one step, or the bond there, with its edges. */
function Block({ part, at, size }: { part: keyof typeof PART; at: P; size: P }) {
  return (
    <mesh position={at} raycast={() => null}>
      <boxGeometry args={size} />
      <meshStandardMaterial color={PART[part]} roughness={0.75} metalness={0.02} polygonOffset polygonOffsetFactor={1} polygonOffsetUnits={1} />
      <Edges color={part === "adhesive" ? PART.adhesive : EDGE} threshold={15} raycast={() => null} />
    </mesh>
  );
}
/** The joint as it is where a change moves it, dashed over the changed one. */
function Ghost({ was, now }: { was: JointShape; now: JointShape }) {
  const lines = useMemo(() => {
    const long = was.max[0] - was.min[0], points = goneEdges(was, now).flat().map((p) => new THREE.Vector3(...p));
    const line = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(points), new THREE.LineDashedMaterial({ color: GHOST, dashSize: long / 70, gapSize: long / 90, depthTest: false }));
    if (points.length) line.computeLineDistances();
    line.renderOrder = 3;
    line.raycast = () => null;
    return line;
  }, [was, now]);
  useEffect(() => () => { lines.geometry.dispose(); lines.material.dispose(); }, [lines]);
  return <primitive object={lines} />;
}

const NS = "http://www.w3.org/2000/svg";
const CARD = 280; // how far down the card of a wide window reaches
const LABEL = 22; // a label's height on the screen
/** After each frame drawn, writes the sizes over the model where the view now puts them: each a line with an arrow at both ends, thin lines
 * from the shape to it, and its words. A size seen end on is not written, and a label that would lie over another moves off it. */
function SizeTracker({ sizes, hot, layer, card }: { sizes: ShapeSize[]; hot: string | null; layer: MutableRefObject<SVGSVGElement | null>; /** the width at the top right the card lies over */ card: number }) {
  const { camera, size, invalidate } = useThree();
  useEffect(() => { invalidate(); }, [sizes, hot, card, invalidate]);
  useFrame(() => {
    const svg = layer.current;
    if (!svg) return;
    const v = new THREE.Vector3(), W = size.width, H = size.height;
    const at = (p: P): [number, number] => { v.set(...p).project(camera); return [((v.x + 1) / 2) * W, ((1 - v.y) / 2) * H]; };
    const taken: { x: number; y: number; w: number }[] = [], made: Element[] = [];
    const add = (name: string, attributes: Record<string, string | number>, text?: string) => { const el = document.createElementNS(NS, name); for (const [k, a] of Object.entries(attributes)) el.setAttribute(k, String(a)); if (text) el.textContent = text; made.push(el); return el; };
    const line = (a: [number, number], b: [number, number], cls: string) => add("path", { d: `M${a[0].toFixed(1)} ${a[1].toFixed(1)}L${b[0].toFixed(1)} ${b[1].toFixed(1)}`, class: cls });
    const head = (tip: [number, number], from: [number, number], cls: string) => {
      const t = Math.atan2(tip[1] - from[1], tip[0] - from[0]), wing = (d: number) => `${(tip[0] - 7 * Math.cos(t + d)).toFixed(1)} ${(tip[1] - 7 * Math.sin(t + d)).toFixed(1)}`;
      add("path", { d: `M${tip[0].toFixed(1)} ${tip[1].toFixed(1)}L${wing(0.42)}L${wing(-0.42)}Z`, class: cls });
    };
    for (const s of sizes) {
      const on = s.path === hot;
      if (!s.always && !on) continue;
      const a = at(s.from), b = at(s.to), long = Math.hypot(b[0] - a[0], b[1] - a[1]), cls = on ? "size-line size-hot" : "size-line";
      const w = s.text.length * 6.9 + 16;
      if (!s.leader && long < (s.side === "below" && !on && sizes.filter((o) => o.side === "below").length > 1 ? 0.8 * w : 3)) continue; // steps too short here for their words
      for (const [p, q] of s.ties) line(at(p), at(q), "size-tie");
      line(a, b, cls);
      if (!s.leader) { // the arrows point out from between the lines, or in at them where there is no room between
        const room = long > 18, u: [number, number] = [(b[0] - a[0]) / long, (b[1] - a[1]) / long], out = (p: [number, number], d: number): [number, number] => [p[0] + d * 14 * u[0], p[1] + d * 14 * u[1]];
        if (room) { head(a, b, "size-head"); head(b, a, "size-head"); }
        else { line(out(a, -1), a, cls); line(out(b, 1), b, cls); head(a, out(a, -1), "size-head"); head(b, out(b, 1), "size-head"); }
      }
      const mid: [number, number] = s.leader ? b : [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      let x = s.side === "left" ? mid[0] - w / 2 - 10 : s.side === "right" ? mid[0] + w / 2 + 10 : s.side === "above" ? mid[0] + (b[0] >= a[0] ? 0.2 : -0.2) * w : mid[0], y = s.side === "above" ? mid[1] - 10 : mid[1];
      x = Math.min(Math.max(x, 4 + w / 2), W - 4 - w / 2);
      if (y < CARD && x + w / 2 > W - card) x = Math.max(4 + w / 2, W - card - w / 2);
      y = Math.min(Math.max(y, LABEL / 2 + 4), H - LABEL / 2 - 4);
      for (let tries = 0; tries < 8 && taken.some((t) => Math.abs(t.x - x) < (t.w + w) / 2 + 4 && Math.abs(t.y - y) < LABEL + 2); tries += 1) y += s.side === "above" ? -(LABEL + 4) : LABEL + 4;
      taken.push({ x, y, w });
      add("rect", { x: x - w / 2, y: y - LABEL / 2, width: w, height: LABEL, rx: 6, class: on ? "size-box size-hot" : "size-box", "data-size": s.path });
      add("text", { x, y: y + 4.5, "text-anchor": "middle", class: "size-text", "data-size": s.path }, s.text);
    }
    svg.replaceChildren(...made);
  });
  return null;
}

/** The joint's shape in 3D with its sizes written on it (ADR-0184 amendment 35): each part a block with its edges, the bond between them in
 * its own colour, and under a change the joint as it is, dashed. Drag to turn, scroll to zoom. */
export const JointShape3D = memo(function JointShape3D({ shape, ghost, hot, look, settled }: {
  shape: JointShape; ghost: JointShape | null; hot: string | null; look: { view: FitView; n: number };
  /** what the camera frames: another one frames it again, from the side the engineer turned it to */
  settled: string;
}) {
  const holder = useRef<HTMLDivElement>(null), layer = useRef<SVGSVGElement>(null);
  const [webgl, setWebgl] = useState<boolean | null>(null);
  useEffect(() => { setWebgl(webglAvailable()); }, []);
  const free = useCanvasSlots()?.free ?? null;
  const box = useMemo(() => { // the shape with its sizes, so that none is written outside the view
    const min: P = [...shape.min], max: P = [...shape.max];
    for (const s of shape.sizes) if (s.always) for (const p of [s.from, s.to]) for (const k of [0, 1, 2]) { min[k] = Math.min(min[k], p[k]); max[k] = Math.max(max[k], p[k]); }
    return { min, max };
  }, [shape]);
  if (webgl === false) return <WebGLMissing />;
  if (webgl === null) return <div className="studio-scene-loading" role="status">Loading the 3D view…</div>;
  const long = shape.max[0] - shape.min[0];
  // room at the sides for the words of the sizes, which are as large however small the model is drawn
  // the card at the top right of a wide window leaves the model all the width under it
  const under = !!free && free.right > 200;
  const words = free ? { left: free.left + (under ? 70 : 44), right: under ? 90 : free.right + 44, top: under ? Math.max(free.top, 170) : free.top + 12, bottom: free.bottom + 16 } : null;
  return (
    <div ref={holder} className="studio-canvas joint-shape" data-testid="joint-shape" data-drawn="false" data-blocks={shape.boxes.length} data-look={look.view} data-ghost={ghost ? "true" : "false"}
      data-long={Number((shape.max[0] + shape.min[0]).toPrecision(9))} role="img" aria-label={`The joint in 3D with its sizes: ${shape.sizes.filter((s) => s.always).map((s) => s.text).join("; ")}`}>
      <Canvas frameloop="demand" dpr={[1, 2]} gl={{ toneMapping: THREE.NoToneMapping, preserveDrawingBuffer: true }}
        camera={{ position: [long, -2 * long, long], up: [0, 0, 1], fov: 24, near: long / 100, far: long * 40 }}>
        <ambientLight intensity={1.1} />
        <hemisphereLight args={["#ffffff", "#4a4f58", 0.9]} position={[0, 0, 1]} />
        <directionalLight position={[-2 * long, -4 * long, 6 * long]} intensity={1.35} />
        <directionalLight position={[4 * long, 3 * long, 2 * long]} intensity={0.4} />
        {shape.boxes.map((b, i) => (
          <Block key={`${i}-${b.x.join()}-${b.z.join()}`} part={b.part} at={[(b.x[0] + b.x[1]) / 2, shape.width / 2, (b.z[0] + b.z[1]) / 2]} size={[b.x[1] - b.x[0], shape.width, b.z[1] - b.z[0]]} />
        ))}
        {ghost ? <Ghost was={ghost} now={shape} /> : null}
        <SizeTracker sizes={shape.sizes} hot={hot} layer={layer} card={under ? free.right : 0} />
        <OrbitControls makeDefault enableDamping={false} />
        <FitCamera at={`${settled}|${look.view}|${look.n}`} look={`${look.view}|${look.n}`} view={look.view} min={box.min} max={box.max} free={words} />
        <Drawn frame={holder} />
      </Canvas>
      <svg ref={layer} className="joint-sizes" aria-hidden="true" data-testid="joint-sizes" />
    </div>
  );
});
