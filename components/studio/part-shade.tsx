"use client";

import { useEffect, useMemo } from "react";
import { useThree } from "@react-three/fiber";
import { outsideMaterial, setPlain } from "./part-material";

/** The plain material of an engineering model as a mesh's child (ADR-0063 amendment 6): one colour under an even light, or, with `painted`, the
 * colours of the mesh's own corners, and with `even` those with no light at all, as a result's colours are drawn. `opacity` below one lets
 * what is inside be seen. */
export function PartShade({ color = "#b8bec7", painted = false, even = false, picked = 0, dim = false, opacity = 1 }: { color?: string; painted?: boolean; even?: boolean; /** how much of the picked colour it takes, 0 to 1 */ picked?: number; dim?: boolean; opacity?: number }) {
  const invalidate = useThree((s) => s.invalidate), material = useMemo(() => outsideMaterial(painted), [painted]);
  useEffect(() => () => material.dispose(), [material]);
  useEffect(() => {
    setPlain(material, color, picked, dim);
    material.uniforms.uEven.value = even ? 1 : 0; material.uniforms.uOpacity.value = opacity;
    if (material.transparent !== opacity < 1) { material.transparent = opacity < 1; material.depthWrite = opacity >= 1; material.needsUpdate = true; }
    invalidate();
  }, [material, color, picked, dim, even, opacity, invalidate]);
  return <primitive object={material} attach="material" />;
}
