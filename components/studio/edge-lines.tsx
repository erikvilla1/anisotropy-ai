"use client";

import { useEffect, useMemo } from "react";
import { useThree } from "@react-three/fiber";
import { LineSegments2 } from "three/examples/jsm/lines/LineSegments2.js";
import { LineMaterial } from "three/examples/jsm/lines/LineMaterial.js";
import { LineSegmentsGeometry } from "three/examples/jsm/lines/LineSegmentsGeometry.js";
import { EDGE_COLOR } from "./part-material";

/** A model's real edges as thin black lines of one width on the screen (ADR-0063 amendment 6): pairs of points, hidden behind what is in
 * front of them. The pointer passes through them. */
export function EdgeLines({ points, width = 1.1, color = EDGE_COLOR }: { points: Float32Array; width?: number; color?: string }) {
  const invalidate = useThree((s) => s.invalidate);
  const lines = useMemo(() => {
    const made = new LineSegments2(new LineSegmentsGeometry().setPositions(points), new LineMaterial({ color, linewidth: width, toneMapped: false }));
    made.raycast = () => {};
    return made;
  }, [points, width, color]);
  useEffect(() => { invalidate(); return () => { lines.geometry.dispose(); lines.material.dispose(); }; }, [lines, invalidate]);
  return points.length ? <primitive object={lines} dispose={null} /> : null;
}
