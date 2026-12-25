"use client";

import { useMemo, useRef, type RefObject } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";

/** Pieces the 3D wing (ADR-0162) and the 3D repair (ADR-0158) share. */

/** Keeps a page element beside a point of the model at every frame drawn: the point projected through the camera (its view offset
 * included), hidden when it is behind the camera. drei's `Html` drew an empty element on this React, so the page moves its own. */
export function PinSync({ at, label, up }: { at: readonly [number, number, number] | null; /** how far the part it is on has gone up */ up?: () => number; label: RefObject<HTMLDivElement | null> }) {
  const v = useMemo(() => new THREE.Vector3(), []);
  useFrame(({ camera, size }) => {
    const el = label.current;
    if (!el || !at) return;
    v.set(at[0], at[1], at[2] + (up?.() ?? 0)).project(camera);
    el.style.transform = `translate(${((v.x + 1) / 2) * size.width}px, ${((1 - v.y) / 2) * size.height}px)`;
    el.dataset.side = v.x > 0 ? "left" : "right"; // which side of its mark a label may take and stay in view (the part's spot reads it)
    el.style.visibility = v.z > 1 ? "hidden" : "visible";
  });
  return null;
}

/** Marks the model drawn once its first frame is on the screen (the frame after the first, when the graphics card has built the
 * shaders), so a test can wait for the page to be idle before it types. */
export function Drawn({ frame }: { frame: RefObject<HTMLDivElement | null> }) {
  const done = useRef(false);
  useFrame(() => {
    if (done.current) return;
    done.current = true;
    window.requestAnimationFrame(() => { if (frame.current) frame.current.dataset.drawn = "true"; });
  });
  return null;
}

/** A grid's step: 1, 2 or 5 times a power of ten near the size asked. */
export function niceStep(size: number): number {
  const power = 10 ** Math.floor(Math.log10(size));
  const f = size / power;
  return (f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10) * power;
}
