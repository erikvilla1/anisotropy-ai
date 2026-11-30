"use client";

import { useEffect, useRef } from "react";

/** The early-access page's static (ADR-0145 amendments 1 and 2), drawn after the team's banner on X: bands of short white
 * streaks on black, with a dark band through the middle and a thin bright line in it that steps down part of the way along.
 * It is there only briefly, as a screen's static is: a burst as the page opens under the logo, and a second as the logo
 * hands over to the page's words. In a burst every band jumps sideways from frame to frame and the picture flickers; between
 * and after the bursts the ground is plain black and nothing is drawn. (Under amendment 1 the streaks drifted the whole
 * time; the lead: "like a static glitch animation type. like only briefly not permanent".) It is drawn here, by rule, from
 * random streaks: no photograph, no measurement, nothing of any coupon. A visitor who asks for reduced motion gets none.
 * It is a picture only, hidden from assistive technology and under everything on the page. */

/** The bursts, in ms from the page's start: one under the arriving logo, one across the hand-over to the words
 * (app/early-access/early-access.css: the opening fades from 1.9 s, the words come in from 2.7 s). */
const BURSTS: readonly (readonly [number, number])[] = [[0, 420], [1850, 2800]];
/** How often the static changes: a new picture every so many ms, as a screen's does, not every frame. */
const STATIC_MS = 45;

/** The picture is drawn coarse and scaled up, so the streaks keep the banner's grain. */
const SCALE = 2;
type Band = { top: number; height: number; density: number; light: number; tile: HTMLCanvasElement | null };

/** The bands, as shares of the window's height: dense plies above and below, a nearly empty band between them. */
const BANDS: readonly Omit<Band, "tile">[] = [
  { top: 0, height: 0.16, density: 0.5, light: 0.55 },
  { top: 0.16, height: 0.2, density: 1, light: 0.95 },
  { top: 0.36, height: 0.07, density: 0.35, light: 0.6 },
  { top: 0.43, height: 0.15, density: 0.03, light: 0.5 },
  { top: 0.58, height: 0.08, density: 0.45, light: 0.7 },
  { top: 0.66, height: 0.2, density: 0.9, light: 0.9 },
  { top: 0.86, height: 0.14, density: 0.4, light: 0.5 },
];

/** One band's streaks on a tile as wide as the picture, which is drawn twice, side by side, wherever a picture of static puts it. */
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
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      element.dataset.state = "still";
      return;
    }
    let bands: Band[] = [];
    let frame = 0;
    let width = 0;
    let height = 0;
    let drawnAt = -STATIC_MS;
    let played = 0;
    const began = performance.now();

    const build = () => {
      width = Math.max(1, Math.ceil(element.clientWidth / SCALE));
      height = Math.max(1, Math.ceil(element.clientHeight / SCALE));
      element.width = width;
      element.height = height;
      bands = BANDS.map((band) => ({ ...band, tile: tileOf(width, Math.round(band.height * height), band.density, band.light) }));
    };
    /** One picture of static: every band somewhere else sideways, the line's step somewhere else, and a few slices of the
     * picture pushed aside. */
    const draw = () => {
      ink.fillStyle = "#000000";
      ink.fillRect(0, 0, width, height);
      for (const band of bands) {
        if (!band.tile) continue;
        const shift = Math.floor(Math.random() * width);
        const top = Math.round(band.top * height);
        ink.drawImage(band.tile, shift, top);
        ink.drawImage(band.tile, shift - width, top);
      }
      const step = Math.floor((0.3 + Math.random() * 0.4) * width);
      const [high, low] = [Math.round(0.475 * height), Math.round(0.525 * height)];
      ink.fillStyle = "rgba(255, 255, 255, 0.85)";
      ink.fillRect(0, high, step, 1);
      ink.fillRect(step, high, 1, low - high);
      ink.fillRect(step, low, width - step, 1);
      for (let slice = 0; slice < 3; slice += 1) {
        const [top, tall, push] = [Math.floor(Math.random() * height), 2 + Math.floor(Math.random() * 14), Math.round((Math.random() - 0.5) * 60)];
        ink.drawImage(element, 0, top, width, tall, push, top, width, tall);
      }
    };
    const tick = (now: number) => {
      const at = now - began;
      const burst = BURSTS.findIndex(([from, to]) => at >= from && at < to);
      if (burst >= 0) {
        played = Math.max(played, burst + 1);
        if (now - drawnAt >= STATIC_MS) {
          drawnAt = now;
          draw();
          element.style.opacity = String(0.35 + Math.random() * 0.5);
        }
        element.dataset.state = "static";
      } else {
        element.style.opacity = "0";
        element.dataset.state = "still";
      }
      element.dataset.played = String(played);
      // After the last burst nothing more is drawn and the loop ends.
      if (at < BURSTS[BURSTS.length - 1][1]) frame = requestAnimationFrame(tick);
      else ink.clearRect(0, 0, width, height);
    };
    build();
    frame = requestAnimationFrame(tick);
    window.addEventListener("resize", build);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", build);
    };
  }, []);
  return <canvas ref={canvas} className="early-backdrop" aria-hidden="true" />;
}
