"use client";

import { useEffect, useMemo } from "react";
import { Line } from "@react-three/drei";
import * as THREE from "three";
import { circlePoints, type DamageDrawn } from "@/lib/part-damage";
import { EdgeLines } from "@/components/studio/edge-lines";
import { HOME } from "@/components/studio/fit-camera";
import { PART_COLORS } from "@/components/studio/part-material";
import { PartShade } from "@/components/studio/part-shade";

/** The damage and the patch on a part in 3D (ADR-0237). Only drawn: the place, the sizes and the depths are the plan's or the answer's
 * own. The patch is lifted off the wall on the side it is cut from, a quarter of it left out so its steps are seen, and its thickness is
 * drawn larger than it is, as an exploded view of a CAD program does; `patchDrawn` says by how much, for the words beside it. */

const DAMAGE = "#c2370b";
const LIFT = 0.2, TALL = 0.26; // of the patch's width: how far off the wall it floats, and how tall its whole depth is drawn
const OPEN = Math.PI / 2; // the quarter of the patch left out, towards the viewer, so its steps are seen

/** How many times thicker than it is a patch is drawn, a round number, and how far off the wall. */
export function patchDrawn(place: DamageDrawn): { times: number; lift: number; depth: number } {
  const across = place.circles[0] ?? place.diameter;
  const depth = Math.max(...place.steps.map((s) => s.to_mm), 1e-6);
  return { times: Math.max(1, Math.round((TALL * across) / depth)), lift: LIFT * across, depth };
}

/** The box round what is drawn of a place, its patch lifted with it where it is shown, for the camera. */
export function placeBox(place: DamageDrawn, patch: boolean): [[number, number, number], [number, number, number]] {
  const r = (place.circles[0] ?? 2 * place.diameter) / 2 * 1.15;
  const up = patch && place.steps.length ? (({ times, lift, depth }) => lift + times * depth)(patchDrawn(place)) : 0;
  const lo = [0, 1, 2].map((i) => place.at[i] - r * Math.sqrt(Math.max(0, 1 - place.normal[i] ** 2)) + Math.min(0, up * place.normal[i]));
  const hi = [0, 1, 2].map((i) => place.at[i] + r * Math.sqrt(Math.max(0, 1 - place.normal[i] ** 2)) + Math.max(0, up * place.normal[i]));
  return [lo as [number, number, number], hi as [number, number, number]];
}

function Disc({ place, color, opacity }: { place: DamageDrawn; color: string; opacity: number }) {
  const turn = useMemo(() => new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, 1), new THREE.Vector3(...place.normal)), [place]);
  return (
    <mesh position={place.at} quaternion={turn} renderOrder={8} raycast={() => null}>
      <circleGeometry args={[place.diameter / 2, 96]} />
      <meshBasicMaterial color={color} transparent opacity={opacity} depthTest={false} depthWrite={false} side={THREE.DoubleSide} />
    </mesh>
  );
}

/** The patch lifted off its wall as a solid of its steps, each as wide as its cut, with a quarter left out towards the page's own view.
 * The faces the cut leaves show each step's depth, and the line down them and along the ledges is the bond. */
function PatchSolid({ place, times, lift, depth }: { place: DamageDrawn; times: number; lift: number; depth: number }) {
  const turn = useMemo(() => new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...place.normal)), [place]);
  const drawn = useMemo(() => {
    const seen = HOME.clone().applyQuaternion(turn.clone().invert());
    const start = Math.atan2(seen.x, seen.z) + OPEN / 2, length = 2 * Math.PI - OPEN;
    const at = (r: number, h: number, a: number): [number, number, number] => [r * Math.sin(a), h, r * Math.cos(a)];
    const edges: number[] = [], bond: number[] = [];
    const line = (into: number[], from: number[], to: number[]) => into.push(...from, ...to);
    const solids = place.steps.map((s, k) => {
      const r = s.outer_radius_mm, inner = place.steps[k + 1]?.outer_radius_mm ?? 0;
      const low = lift + times * (depth - s.to_mm), high = lift + times * (depth - s.from_mm); // the deepest step nearest the wall
      const round = new THREE.CylinderGeometry(r, r, high - low, 96, 1, false, start, length).translate(0, (low + high) / 2, 0);
      const faces = new THREE.BufferGeometry();
      const corners: number[] = [];
      for (const a of [start, start + length]) {
        const [p, q, u, v] = [at(0, low, a), at(r, low, a), at(r, high, a), at(0, high, a)];
        corners.push(...p, ...q, ...u, ...p, ...u, ...v);
        line(edges, q, u); if (k === 0) line(edges, v, u);
        line(bond, u, q); line(bond, at(inner, low, a), q);
      }
      faces.setAttribute("position", new THREE.Float32BufferAttribute(corners, 3));
      faces.computeVertexNormals();
      for (const h of k === 0 ? [low, high] : [low]) for (let i = 0; i < 72; i++) line(edges, at(r, h, start + (length * i) / 72), at(r, h, start + (length * (i + 1)) / 72));
      return { step: s.step, round, faces, shade: k % 2 ? PART_COLORS.cover : PART_COLORS.bonded };
    });
    return { solids, edges: Float32Array.from(edges), bond: Float32Array.from(bond) };
  }, [place, turn, times, lift, depth]);
  useEffect(() => () => drawn.solids.forEach((s) => { s.round.dispose(); s.faces.dispose(); }), [drawn]);
  return (
    <group position={place.at} quaternion={turn}>
      {drawn.solids.map((s) => [s.round, s.faces].map((g, k) => <mesh key={`${s.step} ${k}`} geometry={g} raycast={() => null}><PartShade color={s.shade} /></mesh>))}
      <EdgeLines points={drawn.edges} />
      <EdgeLines points={drawn.bond} color={PART_COLORS.adhesive} width={2.6} />
    </group>
  );
}

/** The damage as a filled circle on its wall with the patch's circles round it, and, with `patch`, the patch itself lifted off the wall. */
export function DamagePlace({ place, patch, ring, fill }: { place: DamageDrawn; patch: boolean; ring: string; /** the damage filled in, where the mesh does not show it */ fill: boolean }) {
  const shown = patch && place.steps.length ? patchDrawn(place) : null;
  const guides = useMemo(() => {
    if (!shown || !place.circles.length) return null;
    const round = circlePoints(place.at, place.normal, place.circles[0], 4).slice(0, 4), top = shown.lift + shown.times * shown.depth;
    return round.map((p) => [p, p.map((v, i) => v + top * place.normal[i]) as [number, number, number]] as const);
  }, [place, shown]);
  return (
    <>
      {fill ? <Disc place={place} color={place.through && shown ? "#1b1e23" : DAMAGE} opacity={shown ? 0.85 : 0.38} /> : null}
      <Line points={circlePoints(place.at, place.normal, place.diameter)} color={DAMAGE} lineWidth={2.5} depthTest={!!shown} renderOrder={10} transparent raycast={() => null} />
      {place.circles.map((d, k) => (
        <Line key={k} points={circlePoints(place.at, place.normal, d)} color={ring} lineWidth={k === 0 ? 2 : 0.8} depthTest={!!shown} renderOrder={9} transparent opacity={k === 0 ? 1 : 0.7} raycast={() => null} />
      ))}
      {guides?.map((line, k) => <Line key={k} points={[...line]} color={ring} lineWidth={1} dashed dashSize={0.03 * place.circles[0]} gapSize={0.02 * place.circles[0]} raycast={() => null} />)}
      {shown ? <PatchSolid place={place} times={shown.times} lift={shown.lift} depth={shown.depth} /> : null}
    </>
  );
}
