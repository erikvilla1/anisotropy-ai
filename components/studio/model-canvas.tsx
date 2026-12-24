"use client";

import { useEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode, type RefObject } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { modelGround, onModelGround, setModelGround, type ModelGround } from "@/lib/model-ground";
import { drawnInSoftware, rendererName } from "@/lib/software-gl";
import { WebGLMissing } from "./webgl-missing";

/** The view every model of the workspace is drawn in (ADR-0063 amendment 6): parallel, as CAD and finite element programs draw, so two lines
 * parallel on the part are parallel on the screen and a size reads the same near and far; a light ground, or a dark one where the engineer
 * picks it; the axes in the corner; and a picture made again only when something moves. */

/** The ground the models stand on, and what changes it. */
export function useModelGround(): [ModelGround, (ground: ModelGround) => void] {
  return [useSyncExternalStore(onModelGround, modelGround, () => "light" as const), setModelGround];
}

type Drawing = { software: boolean } | null;
let drawing: Drawing | undefined;
/** How this browser draws: with a graphics chip or without one, or not at all. Asked once: a context is a thing a browser has few of. */
function howDrawn(): Drawing {
  if (drawing !== undefined) return drawing;
  try {
    const canvas = document.createElement("canvas"), gl = canvas.getContext("webgl2") ?? null;
    drawing = gl ? { software: drawnInSoftware(rendererName(gl)) } : null;
    gl?.getExtension("WEBGL_lose_context")?.loseContext();
  } catch { drawing = null; }
  return drawing;
}

const AXES = [{ way: [1, 0, 0], tone: "x" }, { way: [0, 1, 0], tone: "y" }, { way: [0, 0, 1], tone: "z" }] as const;
const LONG = 26;

/** Turns the corner's axes with the view: each as long as it is across it, and left out where it points at the viewer. */
function AxesSync({ svg }: { svg: RefObject<SVGSVGElement | null> }) {
  const turn = useMemo(() => new THREE.Quaternion(), []), v = useMemo(() => new THREE.Vector3(), []);
  useFrame(({ camera }) => {
    const el = svg.current;
    if (!el) return;
    turn.copy(camera.quaternion).invert();
    AXES.forEach((axis, k) => {
      const g = el.children[k] as SVGGElement; if (!g) return;
      v.set(axis.way[0], axis.way[1], axis.way[2]).applyQuaternion(turn);
      const x = v.x, y = -v.y, across = Math.hypot(x, y), [line, head, word] = [...g.children] as SVGElement[];
      g.style.visibility = across > 0.12 ? "visible" : "hidden";
      if (!(across > 0.12)) return;
      const ux = x / across, uy = y / across, tx = x * LONG, ty = y * LONG;
      line.setAttribute("d", `M0 0L${tx.toFixed(1)} ${ty.toFixed(1)}`);
      head.setAttribute("d", `M${(tx + ux * 5).toFixed(1)} ${(ty + uy * 5).toFixed(1)}l${(-ux * 9 - uy * 3.6).toFixed(1)} ${(-uy * 9 + ux * 3.6).toFixed(1)}l${(uy * 7.2).toFixed(1)} ${(-ux * 7.2).toFixed(1)}Z`);
      word.setAttribute("x", (tx + ux * 13).toFixed(1)); word.setAttribute("y", (ty + uy * 13 + 4).toFixed(1));
    });
  });
  return null;
}

/** On a device that needs more than two frames of the screen for one picture while the view turns, fewer pixels are drawn until it stands
 * still again. */
const SLOW_MS = 34;
function KeepUp() {
  const { controls, setDpr, invalidate, viewport } = useThree(), full = useRef(viewport.initialDpr), moving = useRef(false), times = useRef<number[]>([]), last = useRef(0);
  useEffect(() => {
    const orbit = controls as unknown as THREE.EventDispatcher<{ start: object; end: object }> | null;
    if (!orbit?.addEventListener) return;
    const start = () => { moving.current = true; times.current = []; last.current = 0; };
    const end = () => { moving.current = false; setDpr(full.current); invalidate(); };
    orbit.addEventListener("start", start); orbit.addEventListener("end", end);
    return () => { orbit.removeEventListener("start", start); orbit.removeEventListener("end", end); };
  }, [controls, setDpr, invalidate]);
  useFrame(() => {
    if (!moving.current) return;
    const now = performance.now(), took = now - last.current;
    if (last.current && took < 250) times.current.push(took); // longer is a hand that stopped, not a slow picture
    last.current = now;
    if (times.current.length === 8) { if (times.current.sort((a, b) => a - b)[4] > SLOW_MS) setDpr(Math.max(0.75, full.current / 2)); times.current = []; }
  });
  return null;
}

export function ModelCanvas({ size, onMissed, axes = ["X", "Y", "Z"], children }: {
  /** about how far the model reaches from its middle, in its own length */ size: number;
  onMissed?: () => void; /** what the corner's three axes are called; null leaves them out */ axes?: readonly [string, string, string] | null; children: ReactNode;
}) {
  const svg = useRef<SVGSVGElement>(null);
  const [how, setHow] = useState<Drawing | undefined>(undefined);
  useEffect(() => { setHow(howDrawn()); }, []);
  if (how === null) return <WebGLMissing />;
  if (how === undefined) return <div className="studio-scene-loading" role="status">Loading the 3D view…</div>;
  return (
    <>
      <Canvas orthographic frameloop="demand" dpr={[1, 2]} gl={{ antialias: !how.software, alpha: true, toneMapping: THREE.NoToneMapping }}
        camera={{ position: [size * 2.6, -size * 4.6, size * 2.8], up: [0, 0, 1], near: 0, far: size * 24, zoom: 1 }} onPointerMissed={onMissed}>
        {children}
        <OrbitControls makeDefault target={[0, 0, 0]} enableDamping={false} />
        <KeepUp />
        {axes ? <AxesSync svg={svg} /> : null}
      </Canvas>
      {axes ? (
        <svg ref={svg} className="studio-triad mc-axes" viewBox="-40 -40 80 80" aria-hidden="true" data-testid="view-triad">
          {AXES.map((axis, k) => <g key={axis.tone} data-axis={axis.tone}><path fill="none" /><path /><text textAnchor="middle">{axes[k]}</text></g>)}
        </svg>
      ) : null}
    </>
  );
}
