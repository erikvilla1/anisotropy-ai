"use client";

import { useEffect, useRef } from "react";
import { SEEN_KEY } from "@/lib/site-opening";

/** The opening's length, in ms: app/site.css fades the mark out from 1.72 s and the black from 2 s over 0.65 s. */
const PLAY_MS = 2650;
/** From here the dust thins away, and by PLAY_MS there is none. */
const THIN_FROM = 1300;
const DUST = 70;
/** A new picture every so many ms: a film's 24 pictures a second. */
const PICTURE_MS = 42;

const smooth = (share: number) => {
  const x = Math.min(1, Math.max(0, share));
  return x * x * (3 - 2 * x);
};

/** The page's opening (ADR-0228), kept from the early-access page the site stood behind (ADR-0145): the mark turns in and
 * the name fades in, large and in the middle of a black window, over the quiet damage of an old film, fine dust that is
 * somewhere else in every picture and now and then a thin broken line. Then it fades and the page is there. It plays once
 * in a tab: a visitor who comes back to the page, or reloads it, gets the page at once. A picture only, hidden from
 * assistive technology; a visitor who asks for reduced motion gets none of it (app/site.css). */
export function Opening() {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const element = canvas.current;
    const ink = element?.getContext("2d");
    try {
      window.sessionStorage.setItem(SEEN_KEY, "1");
    } catch {
      // a browser that keeps nothing plays the opening each time
    }
    if (!element || !ink || document.documentElement.hasAttribute("data-an-seen") || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0, width = 0, height = 0, unit = 1, drawnAt = -PICTURE_MS;
    const began = performance.now();
    const build = () => {
      unit = Math.min(2, Math.max(1, Math.round(window.devicePixelRatio || 1)));
      width = element.width = Math.max(1, element.clientWidth * unit);
      height = element.height = Math.max(1, element.clientHeight * unit);
    };
    const draw = (specks: number, lines: number) => {
      ink.clearRect(0, 0, width, height);
      for (let index = 0; index < specks; index += 1) {
        const size = Math.random() < 0.1 ? 2 * unit : unit;
        ink.fillStyle = `rgba(255, 255, 255, ${0.3 + Math.random() * 0.7})`;
        ink.fillRect(Math.random() * width, Math.random() * height, size, size);
      }
      if (Math.random() < lines) {
        // Never across the logo: the line keeps to the window's upper and lower thirds.
        const y = Math.round((Math.random() < 0.5 ? Math.random() * 0.34 : 0.66 + Math.random() * 0.34) * height);
        const [from, to] = [Math.random() * 0.3 * width, (0.7 + Math.random() * 0.3) * width];
        ink.fillStyle = "rgba(255, 255, 255, 0.9)";
        for (let x = from; x < to; ) {
          const long = (4 + Math.random() * 70) * unit;
          ink.fillRect(x, y, long, unit);
          x += long + (1 + Math.random() * 14) * unit;
        }
      }
    };
    const tick = (now: number) => {
      const at = now - began;
      if (at >= PLAY_MS) {
        ink.clearRect(0, 0, width, height);
        return;
      }
      if (now - drawnAt >= PICTURE_MS) {
        drawnAt = now;
        const left = (1 - smooth((at - THIN_FROM) / (PLAY_MS - THIN_FROM))) ** 2;
        draw(Math.round(DUST * left), 0.14 * left);
      }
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
  return (
    <div className="an-opening" aria-hidden="true">
      <canvas ref={canvas} />
      <span className="an-opening-mark" />
      <span className="an-opening-name">Anisotropy</span>
    </div>
  );
}
