"use client";

import { useEffect, useRef, type RefObject } from "react";
import { useFrame, useThree } from "@react-three/fiber";

/** How a model moves from one state to the next (ADR-0063 amendment 7): quickly, slowing to its end, and not at all where the device asks
 * for reduced motion. A canvas is drawn only while something moves. */
export const MOVE_MS = 520;
export const reducedMotion = (): boolean => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
/** How far along a move is, 0 to 1, `t` of its time gone: exactly 1 at its end. */
export const eased = (t: number): number => (t >= 1 ? 1 : 1 - (1 - Math.max(0, t)) ** 3);

/** What of a model moves: how far its parts are pulled apart, and how much of its result's colours is in, each 0 to 1. */
export type Moving = { apart: number; show: number };

/** Moves `now` to `to`, a step for each picture, before the parts read it. `onMove` says when it starts and when it has settled. A small step,
 * as a slider's, is taken at once. */
export function Mover({ to, now, onMove }: { to: Moving; now: RefObject<Moving>; onMove: (moving: boolean) => void }) {
  const invalidate = useThree((s) => s.invalidate), run = useRef<{ from: Moving; to: Moving; since: number | null } | null>(null);
  const { apart, show } = to, say = useRef(onMove);
  say.current = onMove;
  useEffect(() => {
    const from = { ...now.current }, far = Math.max(Math.abs(apart - from.apart), Math.abs(show - from.show));
    if (reducedMotion() || far < 0.2) { now.current = { apart, show }; run.current = null; say.current(false); }
    else { run.current = { from, to: { apart, show }, since: null }; say.current(true); }
    invalidate();
  }, [apart, show, now, invalidate]);
  useFrame(() => {
    const r = run.current;
    if (!r) return;
    const at = performance.now(), e = eased((at - (r.since ??= at)) / MOVE_MS), part = (k: keyof Moving) => (e === 1 ? r.to[k] : r.from[k] + (r.to[k] - r.from[k]) * e);
    now.current = { apart: part("apart"), show: part("show") };
    if (e === 1) { run.current = null; say.current(false); }
    invalidate();
  }, -1);
  return null;
}
