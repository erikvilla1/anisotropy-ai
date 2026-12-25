"use client";

import { useEffect, useMemo } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { middleLength } from "@/lib/studio-geometry";

/** From how many pixels an element's side is wide its lines are drawn, and from how many they are drawn in full. */
const FADE = [4, 9] as const;

/** A solved mesh's lines, as pairs of points, over its colours (ADR-0063 amendment 6): see-through, and faded out where the view makes the
 * elements a few pixels wide, so that a fine mesh does not turn its own result black. They come back as the view is brought nearer. */
export function MeshLines({ points, opacity = 0.42 }: { points: Float32Array; opacity?: number }) {
  const invalidate = useThree((s) => s.invalidate);
  const lines = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(points, 3));
    const made = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: "#000000", transparent: true, depthWrite: false, toneMapped: false }));
    made.raycast = () => {};
    return made;
  }, [points]);
  const side = useMemo(() => middleLength(points), [points]);
  useEffect(() => { invalidate(); return () => { lines.geometry.dispose(); lines.material.dispose(); }; }, [lines, invalidate]);
  useFrame(({ camera }) => {
    const seen = THREE.MathUtils.smoothstep(side * (camera as THREE.OrthographicCamera).zoom, FADE[0], FADE[1]);
    lines.visible = seen > 0;
    lines.material.opacity = opacity * seen;
  });
  return <primitive object={lines} dispose={null} />;
}
