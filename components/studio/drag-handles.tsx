"use client";

import { useEffect, useRef, type KeyboardEvent, type MutableRefObject, type PointerEvent } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { dragged, keyed, sizeText, type Handle } from "@/lib/cad-drag";

/** What the part's handles do (ADR-0155): `onMove` while a dot is dragged or stepped by a key, the part redrawn in the browser; `onRelease`
 * when it is let go (or Enter pressed, or the dot left after a key), the size then sent as one typed change; `onCancel` with Escape or a
 * lost pointer. `dragging` is the handle being moved; `disabled` while a change is worked out or applied. */
export type HandleProps = {
  list: Handle[];
  dragging: string | null;
  disabled: boolean;
  onMove(key: string, value: number): void;
  onRelease(key: string, value: number): void;
  onCancel(): void;
};

/** The view the dots are placed by, as the scene last drew it: its camera and its canvas. */
export type HandleView = { camera: THREE.Camera; canvas: HTMLCanvasElement } | null;

/** Inside the scene: keeps the view the dots read, and after each frame drawn puts each dot over its point of the face at height `z` (or
 * the handle's own), hiding a dot whose point is behind the camera. The dots are page elements beside the canvas (`HandleDots`), so they are placed, not drawn. */
export function HandleTracker({ handles, z, view, dots }: {
  handles: Handle[]; z: number; view: MutableRefObject<HandleView>; dots: MutableRefObject<Map<string, HTMLDivElement>>;
}) {
  const { camera, gl, invalidate } = useThree();
  view.current = { camera, canvas: gl.domElement };
  const at = useRef(new THREE.Vector3());
  useEffect(() => { invalidate(); }, [handles, z, invalidate]);
  useFrame(() => {
    const canvas = gl.domElement.getBoundingClientRect();
    for (const h of handles) {
      const dot = dots.current.get(h.key);
      const layer = dot?.parentElement?.getBoundingClientRect();
      if (!dot || !layer) continue;
      at.current.set(h.at[0], h.at[1], h.z ?? z).project(camera);
      const shown = at.current.z < 1 && Math.abs(at.current.x) <= 1.05 && Math.abs(at.current.y) <= 1.05;
      dot.style.visibility = shown ? "visible" : "hidden";
      const x = canvas.left - layer.left + ((at.current.x + 1) / 2) * canvas.width;
      const y = canvas.top - layer.top + ((1 - at.current.y) / 2) * canvas.height;
      dot.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%)`;
      dot.dataset.side = x > layer.width / 2 ? "left" : "right"; // the size shown beside a dot sits on the side with the room
    }
  });
  return null;
}

type Taken = { key: string; handle: Handle; from: THREE.Vector3; plane: THREE.Plane; value: number; pointer: number };

/** The part's drag handles (ADR-0155): a dot over each point of the face at height `z`, placed by `HandleTracker` as the view turns. A
 * dot is a page element, so it is taken with a mouse, a finger or the keyboard (a slider: the arrow keys step it), and the view does not
 * turn under it. Where the pointer is on the face comes from the camera's ray through it, met with the face's plane as it was when the
 * dot was taken. */
export function HandleDots({ handles, z, view, dots }: {
  handles: HandleProps; z: number; view: MutableRefObject<HandleView>; dots: MutableRefObject<Map<string, HTMLDivElement>>;
}) {
  const taken = useRef<Taken | null>(null);
  const onFace = (x: number, y: number, on: THREE.Plane): THREE.Vector3 | null => {
    const v = view.current;
    if (!v) return null;
    const rect = v.canvas.getBoundingClientRect();
    if (!(rect.width > 0 && rect.height > 0)) return null;
    const ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(((x - rect.left) / rect.width) * 2 - 1, -((y - rect.top) / rect.height) * 2 + 1), v.camera);
    return ray.ray.intersectPlane(on, new THREE.Vector3());
  };
  const { list, dragging, disabled, onMove, onRelease, onCancel } = handles;
  return (
    <div className="cad-handles" data-testid="cad-handles">
      {list.map((h) => {
        const down = (e: PointerEvent<HTMLDivElement>) => {
          if (disabled || e.button !== 0) return;
          e.preventDefault();
          const plane = new THREE.Plane(new THREE.Vector3(0, 0, 1), -(h.z ?? z));
          const from = onFace(e.clientX, e.clientY, plane);
          if (!from) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          e.currentTarget.focus({ preventScroll: true });
          taken.current = { key: h.key, handle: h, from, plane, value: h.value, pointer: e.pointerId };
          onMove(h.key, h.value);
        };
        const move = (e: PointerEvent<HTMLDivElement>) => {
          const t = taken.current;
          if (!t || t.key !== h.key || t.pointer !== e.pointerId) return;
          const p = onFace(e.clientX, e.clientY, t.plane);
          if (!p) return;
          const value = dragged(t.handle, p.getComponent(t.handle.axis) - t.from.getComponent(t.handle.axis));
          if (value !== t.value) { t.value = value; onMove(h.key, value); }
        };
        const up = (e: PointerEvent<HTMLDivElement>) => {
          const t = taken.current;
          if (!t || t.key !== h.key || t.pointer !== e.pointerId) return;
          taken.current = null;
          if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId);
          onRelease(h.key, t.value);
        };
        const lost = () => { if (taken.current?.key === h.key) { taken.current = null; onCancel(); } };
        const key = (e: KeyboardEvent<HTMLDivElement>) => {
          if (disabled) return;
          if (e.key === "Enter") { if (dragging === h.key) { e.preventDefault(); onRelease(h.key, h.value); } return; }
          if (e.key === "Escape") { if (dragging === h.key) { e.preventDefault(); onCancel(); } return; }
          const value = keyed(h, e.key, e.shiftKey);
          if (value === null) return;
          e.preventDefault();
          onMove(h.key, value);
        };
        const text = `${sizeText(h.value, h.step)} ${h.unit}`;
        return (
          <div key={h.key} ref={(node) => { if (node) dots.current.set(h.key, node); else dots.current.delete(h.key); }}
            role="slider" tabIndex={disabled ? -1 : 0} className="cad-handle" data-testid={`cad-handle-${h.key}`} data-axis={h.axis === 0 ? "x" : "y"}
            data-active={dragging === h.key} aria-label={h.label} aria-valuenow={h.value} aria-valuemin={h.min} aria-valuemax={h.max}
            aria-valuetext={text} aria-disabled={disabled} aria-orientation={h.axis === 0 ? "horizontal" : "vertical"}
            title={`Drag to change the ${h.label.toLowerCase()}`}
            onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={lost} onLostPointerCapture={lost} onKeyDown={key}
            onBlur={() => { if (dragging === h.key && !taken.current) onRelease(h.key, h.value); }}>
            {dragging === h.key ? <span className="cad-handle-value" data-testid="cad-handle-value">{h.label} {text}</span> : null}
          </div>
        );
      })}
    </div>
  );
}
