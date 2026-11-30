"use client";

import { useEffect, useRef } from "react";

/** The early-access page's static (ADR-0145 amendments 1 to 5): the quiet damage of an old film, after a reference clip the
 * lead recorded. On black, fine specks of dust that are somewhere else in every picture, and now and then a thin broken line
 * of white across part of the window. It plays quietly, always the same, through the page's opening: under the logo, on
 * through the hand-over to the page's words, and it fades out once they stand. After that nothing is drawn and the ground
 * is plain black. (A television's switch-off, amendments 6 to 8, and a swell of the static, amendment 9, were tried at the
 * hand-over and taken out again: amendment 10.) (The busy bursts of the team's banner, amendments
 * 2 to 4, are gone since amendment 5: "lets cut the busy static parts and leave only the quiet static part.")
 *
 * Everything is drawn from random marks: no photograph, no clip, no measurement. A visitor who asks for reduced motion gets
 * none of it. A picture only, hidden from assistive technology and under everything on the page. */

/** How long the static plays, in ms from the page's start, and over how long it fades out at the end. */
const PLAY_MS = 5200;
const FADE_MS = 900;
/** A new picture every so many ms: a film's 24 pictures a second. */
const PICTURE_MS = 42;

const smooth = (share: number) => { const x = Math.min(1, Math.max(0, share)); return x * x * (3 - 2 * x); };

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
    let frame = 0;
    let width = 0;
    let height = 0;
    let unit = 1;
    let drawnAt = -PICTURE_MS;
    const began = performance.now();

    const build = () => {
      unit = Math.min(2, Math.max(1, Math.round(window.devicePixelRatio || 1)));
      width = Math.max(1, element.clientWidth * unit);
      height = Math.max(1, element.clientHeight * unit);
      element.width = width;
      element.height = height;
    };
    /** One picture of the film's damage, as strong as `light` (1 whole, 0 gone). */
    const draw = (light: number) => {
      ink.globalAlpha = 1;
      ink.fillStyle = "#000000";
      ink.fillRect(0, 0, width, height);
      ink.globalAlpha = light;
      // Dust: specks that are somewhere else in every picture, a few of them larger.
      for (let index = 0; index < 70; index += 1) {
        const size = Math.random() < 0.1 ? 2 * unit : unit;
        ink.fillStyle = `rgba(255, 255, 255, ${0.3 + Math.random() * 0.7})`;
        ink.fillRect(Math.random() * width, Math.random() * height, size, size);
      }
      // Now and then a thin broken line across part of the window.
      if (Math.random() < 0.14) {
        const y = Math.round(Math.random() * height);
        const [from, to] = [Math.random() * 0.3 * width, (0.7 + Math.random() * 0.3) * width];
        ink.fillStyle = "rgba(255, 255, 255, 0.9)";
        for (let x = from; x < to;) {
          const long = (4 + Math.random() * 70) * unit;
          ink.fillRect(x, y, long, unit);
          x += long + (1 + Math.random() * 14) * unit;
        }
      }
    };
    const tick = (now: number) => {
      const at = now - began;
      if (at >= PLAY_MS) {
        // The opening is over: plain black, and the loop ends.
        ink.clearRect(0, 0, width, height);
        element.style.opacity = "0";
        element.dataset.state = "still";
        return;
      }
      if (now - drawnAt >= PICTURE_MS) {
        drawnAt = now;
        draw(smooth((PLAY_MS - at) / FADE_MS));
      }
      element.style.opacity = "1";
      element.dataset.state = "static";
      frame = requestAnimationFrame(tick);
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
