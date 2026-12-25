"use client";

import { useEffect, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import type { FreeArea } from "@/components/workspace/canvas-slots";
import { eased, MOVE_MS, reducedMotion } from "./motion";

/** How much of the part of the window left clear the model fills, across its tighter side: the mockup's (ADR-0134 amendment 1). */
const FILL = 0.92;
/** The home view's direction from the model: the mockup's, a little above the plate and along its length (ADR-0134 amendment 1). */
export const HOME = new THREE.Vector3(0.44, -0.77, 0.47).normalize();
const TOP = new THREE.Vector3(0, -1e-3, 1).normalize(); // a hair off the vertical, so "up" (z) still turns the view
/** Square on to the plane y = 0 from the side y < 0, a little above and a little along x: a cut along the load, as the repair's (ADR-0158). */
const SECTION = new THREE.Vector3(0.12, -1, 0.2).normalize();
/** A view a model frames. */
export type FitView = "home" | "top" | "section";

/** Where the camera stands to see a box from `dir` (z up) so that the box's picture fills `fx` of the view's half width or `fy` of its half
 * height, whichever is tighter, with the picture's middle at the view's middle: the target moved across the view and the distance scaled
 * until both hold (a few rounds settle it, as the mockup's fit does). */
export function fitView(dir: THREE.Vector3, centre: THREE.Vector3, corners: THREE.Vector3[], fovDeg: number, aspect: number, fx: number, fy: number):
  { target: THREE.Vector3; distance: number } {
  const z = dir.clone().normalize();
  const x = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 0, 1), z);
  if (x.lengthSq() < 1e-12) x.set(1, 0, 0);
  x.normalize();
  const y = new THREE.Vector3().crossVectors(z, x);
  const t = Math.tan(THREE.MathUtils.degToRad(fovDeg / 2));
  const target = centre.clone();
  let distance = 1;
  for (const c of corners) distance = Math.max(distance, 4 * c.distanceTo(centre));
  for (let round = 0; round < 8; round++) {
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const corner of corners) {
      const d = corner.clone().sub(target);
      const depth = Math.max(distance - d.dot(z), 1e-6);
      const px = d.dot(x) / (depth * t * aspect), py = d.dot(y) / (depth * t);
      x0 = Math.min(x0, px); x1 = Math.max(x1, px); y0 = Math.min(y0, py); y1 = Math.max(y1, py);
    }
    target.addScaledVector(x, ((x0 + x1) / 2) * distance * t * aspect).addScaledVector(y, ((y0 + y1) / 2) * distance * t);
    distance *= Math.max((x1 - x0) / 2 / fx, (y1 - y0) / 2 / fy);
  }
  return { target, distance };
}

/** Square on to the plane y = 0 in a parallel view, where nothing recedes: the cut as it is solved, its edges level. */
const FRONT = new THREE.Vector3(0, -1, 0);

/** The same for a parallel view: the target that puts the middle of the box's picture at the view's middle, and the zoom, in pixels for a
 * unit of the model, at which the picture fills `wide` or `high` pixels, whichever is tighter. No rounds: nothing is nearer than anything
 * else. */
export function fitParallel(dir: THREE.Vector3, corners: THREE.Vector3[], wide: number, high: number): { target: THREE.Vector3; zoom: number; radius: number } {
  const z = dir.clone().normalize(), x = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 0, 1), z);
  if (x.lengthSq() < 1e-12) x.set(1, 0, 0);
  x.normalize();
  const y = new THREE.Vector3().crossVectors(z, x), span = (axis: THREE.Vector3) => { const at = corners.map((c) => c.dot(axis)); return [Math.min(...at), Math.max(...at)]; };
  const [x0, x1] = span(x), [y0, y1] = span(y), [z0, z1] = span(z);
  const target = new THREE.Vector3().addScaledVector(x, (x0 + x1) / 2).addScaledVector(y, (y0 + y1) / 2).addScaledVector(z, (z0 + z1) / 2);
  return { target, zoom: Math.min(wide / Math.max(x1 - x0, 1e-9), high / Math.max(y1 - y0, 1e-9)), radius: Math.max(...corners.map((c) => c.distanceTo(target))) };
}

/** Frames the model in the part of the window the floating panels leave clear (ADR-0134 amendment 1): the projection's middle moved to
 * that part's middle (a view offset, so a turn or a zoom still turns about the model), and the camera put at the distance that fits the
 * model's box in it. It frames again each time `at` changes (the view buttons, a model of another size), and when the clear part changes
 * size while the engineer has not turned or zoomed the view themselves. Without a shell it frames in the whole canvas. With `onGlide` the
 * view glides to a new framing, unless the device asks for reduced motion or the engineer takes hold of it; it says when it starts and ends. */
export function FitCamera({ at, look, view, min, max, free, onGlide }: {
  at: string; /** the view asked for, where a new `at` of the same one keeps the side the engineer turned the model to and only frames it again */ look?: string; view: FitView; min: readonly [number, number, number]; max: readonly [number, number, number]; free: FreeArea | null; onGlide?: (moving: boolean) => void;
}) {
  const { camera, controls, size, invalidate } = useThree();
  const moved = useRef(false);
  const glide = useRef<{ from: Stand; to: Stand; since: number | null } | null>(null), say = useRef(onGlide);
  say.current = onGlide;
  const framed = useRef(""), looked = useRef<string | undefined>(undefined);
  useEffect(() => {
    const orbit = controls as unknown as THREE.EventDispatcher<{ start: object }> | null;
    if (!orbit?.addEventListener) return;
    const onStart = () => { moved.current = true; if (glide.current) { glide.current = null; say.current?.(false); } };
    orbit.addEventListener("start", onStart);
    return () => orbit.removeEventListener("start", onStart);
  }, [controls]);
  const freeKey = free ? `${free.left},${free.right},${free.top},${free.bottom}` : "";
  useEffect(() => {
    const cam = camera as THREE.PerspectiveCamera, flat = (camera as THREE.Camera) as THREE.OrthographicCamera;
    const W = size.width, H = size.height;
    if (!(W > 0 && H > 0) || !(cam.isPerspectiveCamera || flat.isOrthographicCamera)) return;
    const room = free && W - free.left - free.right > 80 && H - free.top - free.bottom > 80 ? free : null;
    if (room) {
      const cx = (room.left + W - room.right) / 2, cy = (room.top + H - room.bottom) / 2;
      cam.setViewOffset(W, H, W / 2 - cx, H / 2 - cy, W, H);
    } else cam.clearViewOffset();
    if (cam.isPerspectiveCamera) cam.aspect = W / H;
    cam.updateProjectionMatrix();
    const again = framed.current !== at, aimed = (controls as unknown as { target?: THREE.Vector3 } | null)?.target;
    const before: Stand | null = framed.current && aimed ? { dir: cam.position.clone().sub(aimed).normalize(), target: aimed.clone(), distance: cam.position.distanceTo(aimed), zoom: cam.zoom } : null;
    if (again || !moved.current) {
      const centre = new THREE.Vector3((min[0] + max[0]) / 2, (min[1] + max[1]) / 2, (min[2] + max[2]) / 2);
      const corners: THREE.Vector3[] = [];
      for (const cx of [min[0], max[0]]) for (const cy of [min[1], max[1]]) for (const cz of [min[2], max[2]]) corners.push(new THREE.Vector3(cx, cy, cz));
      const fx = FILL * (room ? (W - room.left - room.right) / W : 1);
      const fy = FILL * (room ? (H - room.top - room.bottom) / H : 1);
      const turned = look !== undefined && look === looked.current && moved.current, about = (controls as unknown as { target?: THREE.Vector3 } | null)?.target;
      const dir = turned && about ? cam.position.clone().sub(about).normalize() : view === "top" ? TOP : view === "section" ? (flat.isOrthographicCamera ? FRONT : SECTION) : HOME;
      let target: THREE.Vector3, distance: number;
      if (flat.isOrthographicCamera) { // the zoom sets how large the model is; the camera stands well clear, so that nothing turned towards it is cut off
        const fit = fitParallel(dir, corners, fx * W, fy * H);
        target = fit.target; distance = 8 * fit.radius; flat.zoom = fit.zoom; flat.near = 0;
      } else ({ target, distance } = fitView(dir, centre, corners, cam.fov, cam.aspect, fx, fy));
      cam.far = Math.max(cam.far, distance * 4);
      const to: Stand = { dir: dir.clone(), target, distance, zoom: cam.zoom };
      if (before && say.current && again && !reducedMotion()) { glide.current = { from: before, to, since: null }; stand(cam, controls, before); say.current(true); }
      else { stand(cam, controls, to); if (glide.current) { glide.current = null; say.current?.(false); } }
      framed.current = at;
      looked.current = look;
      if (again && !turned) moved.current = false;
    }
    invalidate();
  }, [at, freeKey, size.width, size.height, controls]); // eslint-disable-line react-hooks/exhaustive-deps
  useFrame(() => {
    const g = glide.current;
    if (!g) return;
    const now = performance.now(), e = eased((now - (g.since ??= now)) / MOVE_MS), over = (a: number, b: number) => a * (b / a) ** e;
    stand(camera as THREE.PerspectiveCamera, controls, e === 1 ? g.to : { dir: g.from.dir.clone().lerp(g.to.dir, e).normalize(), target: g.from.target.clone().lerp(g.to.target, e),
      distance: over(g.from.distance, g.to.distance), zoom: over(g.from.zoom, g.to.zoom) });
    if (e === 1) { glide.current = null; say.current?.(false); }
    invalidate();
  }, -1);
  return null;
}

/** Where a view stands: the way from what it looks at to the camera, what it looks at, how far away, and a parallel view's zoom. */
type Stand = { dir: THREE.Vector3; target: THREE.Vector3; distance: number; zoom: number };
function stand(cam: THREE.PerspectiveCamera | THREE.OrthographicCamera, controls: unknown, { dir, target, distance, zoom }: Stand): void {
  cam.position.copy(target).addScaledVector(dir, distance);
  cam.zoom = zoom;
  cam.up.set(0, 0, 1);
  cam.lookAt(target);
  cam.updateProjectionMatrix();
  const orbit = controls as { target: THREE.Vector3; update(): void } | null;
  if (orbit?.target) { orbit.target.copy(target); orbit.update(); }
}
