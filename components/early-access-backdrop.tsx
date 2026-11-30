"use client";

import { useEffect, useRef } from "react";

/** The early-access page's moving ground (ADR-0145 amendment 1), drawn after the team's banner on X: a laminate seen from
 * its edge as bands of short white streaks on black, with a dark band through the middle and a thin bright line in it that
 * steps down part of the way along. Each band drifts sideways at its own slow pace. It is drawn here, by rule, from random
 * streaks: no photograph, no measurement, nothing of any coupon. A visitor who asks for reduced motion gets one still frame.
 * It is a picture only, hidden from assistive technology and under everything on the page. */

/** The picture is drawn coarse and scaled up, so the streaks keep the banner's grain. */
const SCALE = 2;
type Band = { top: number; height: number; density: number; light: number; speed: number; tile: HTMLCanvasElement | null };

/** The bands, as shares of the window's height: dense plies above and below, a nearly empty band between them. */
const BANDS: readonly Omit<Band, "tile">[] = [
  { top: 0, height: 0.16, density: 0.5, light: 0.55, speed: 5 },
  { top: 0.16, height: 0.2, density: 1, light: 0.95, speed: -9 },
  { top: 0.36, height: 0.07, density: 0.35, light: 0.6, speed: 14 },
  { top: 0.43, height: 0.15, density: 0.03, light: 0.5, speed: -4 },
  { top: 0.58, height: 0.08, density: 0.45, light: 0.7, speed: 11 },
  { top: 0.66, height: 0.2, density: 0.9, light: 0.9, speed: -7 },
  { top: 0.86, height: 0.14, density: 0.4, light: 0.5, speed: 6 },
];

/** One band's streaks on a tile as wide as the picture, which is drawn twice, side by side, as it drifts. */
function tileOf(width: number, height: number, density: number, light: number): HTMLCanvasElement {
  const tile = document.createElement("canvas");
  tile.width = width;
  tile.height = Math.max(1, height);
  const ink = tile.getContext("2d");
  if (!ink) return tile;
  const count = Math.round(width * tile.height * 0.045 * density);
  for (let index = 0; index < count; index += 1) {
    const long = Math.random() < 0.12 ? 30 + Math.random() * 110 : 2 + Math.random() * 22;
    ink.fillStyle = `rgba(255, 255, 255, ${(0.08 + Math.random() * 0.75) * light})`;
    ink.fillRect(Math.random() * width, Math.floor(Math.random() * tile.height), long, 1);
  }
  return tile;
}

export function EarlyAccessBackdrop() {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const element = canvas.current;
    const ink = element?.getContext("2d");
    if (!element || !ink) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let bands: Band[] = [];
    let frame = 0;
    let width = 0;
    let height = 0;

    const build = () => {
      width = Math.max(1, Math.ceil(element.clientWidth / SCALE));
      height = Math.max(1, Math.ceil(element.clientHeight / SCALE));
      element.width = width;
      element.height = height;
      bands = BANDS.map((band) => ({ ...band, tile: tileOf(width, Math.round(band.height * height), band.density, band.light) }));
    };
    const draw = (seconds: number) => {
      ink.fillStyle = "#000000";
      ink.fillRect(0, 0, width, height);
      for (const band of bands) {
        if (!band.tile) continue;
        const shift = (((seconds * band.speed) / SCALE) % width + width) % width;
        const top = Math.round(band.top * height);
        ink.drawImage(band.tile, shift, top);
        ink.drawImage(band.tile, shift - width, top);
      }
      // The line in the dark band: level from the left, a step down, level again to the right. The step drifts slowly.
      const step = ((0.46 + 0.05 * Math.sin(seconds / 7)) * width) | 0;
      const [high, low] = [Math.round(0.475 * height), Math.round(0.525 * height)];
      ink.fillStyle = "rgba(255, 255, 255, 0.85)";
      ink.fillRect(0, high, step, 1);
      ink.fillRect(step, high, 1, low - high);
      ink.fillRect(step, low, width - step, 1);
    };
    const tick = (now: number) => {
      draw(now / 1000);
      frame = requestAnimationFrame(tick);
    };
    const rebuild = () => {
      build();
      if (still) draw(0);
    };
    build();
    if (still) draw(0);
    else frame = requestAnimationFrame(tick);
    window.addEventListener("resize", rebuild);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", rebuild);
    };
  }, []);
  return <canvas ref={canvas} className="early-backdrop" aria-hidden="true" />;
}
