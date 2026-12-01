"use client";

import { useEffect, useRef } from "react";

/** The early-access page's static (ADR-0145 amendments 1 to 5): the quiet damage of an old film, after a reference clip the
 * lead recorded. On black, fine specks of dust that are somewhere else in every picture, and now and then a thin broken line
 * of white across part of the window. It plays quietly, always the same, through the page's opening: under the logo, on
 * through the hand-over to the page's words, and then it thins away (below). After that nothing is drawn and the ground
 * is plain black. (A television's switch-off, amendments 6 to 8, and a swell of the static, amendment 9, were tried at the
 * hand-over and taken out again: amendment 10.) (The busy bursts of the team's banner, amendments
 * 2 to 4, are gone since amendment 5: "lets cut the busy static parts and leave only the quiet static part.")
 *
 * Everything is drawn from random marks: no photograph, no clip, no measurement. A visitor who asks for reduced motion gets
 * none of it. A picture only, hidden from assistive technology and under everything on the page. */

/** How the static ends (amendment 11): it is not dimmed and not cut, it thins. From THIN_FROM, while the logo still stands, the broken lines stop coming (none after LINES_END) and each picture has fewer specks than the last, at
 * full brightness, until at PLAY_MS there are none: dust settling. It is gone as the logo starts to fade (3.1 s), well
 * before the words come in (3.7 s). All in ms from the page's start. */
const THIN_FROM = 1500;
const LINES_END = 2100;
const PLAY_MS = 3200;
const DUST = 70;
/** How far above and below the logo a broken line keeps away, in CSS px: no line is drawn across the mark or the name. */
const LOGO_CLEAR = 16;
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
    let logo: [number, number] | null = null; // the rows the logo stands on, with its clearance, in the canvas's pixels
    const began = performance.now();

    const build = () => {
      unit = Math.min(2, Math.max(1, Math.round(window.devicePixelRatio || 1)));
      width = Math.max(1, element.clientWidth * unit);
      height = Math.max(1, element.clientHeight * unit);
      element.width = width;
      element.height = height;
      // Where the logo stands (app/early-access/page.tsx): its mark and its name, at their full size whatever their move.
      const parts = Array.from(document.querySelectorAll<HTMLElement>(".early-opening-mark, .early-opening-name"));
      logo = parts.length
        ? [
            (Math.min(...parts.map((part) => part.offsetTop)) - LOGO_CLEAR) * unit,
            (Math.max(...parts.map((part) => part.offsetTop + part.offsetHeight)) + LOGO_CLEAR) * unit,
          ]
        : null;
    };
    /** One picture of the film's damage with `specks` specks, and a broken line as often as `lines` (a share of pictures). */
    const draw = (specks: number, lines: number) => {
      ink.fillStyle = "#000000";
      ink.fillRect(0, 0, width, height);
      // Dust: specks that are somewhere else in every picture, a few of them larger.
      for (let index = 0; index < specks; index += 1) {
        const size = Math.random() < 0.1 ? 2 * unit : unit;
        ink.fillStyle = `rgba(255, 255, 255, ${0.3 + Math.random() * 0.7})`;
        ink.fillRect(Math.random() * width, Math.random() * height, size, size);
      }
      // Now and then a thin broken line across part of the window.
      if (Math.random() < lines) {
        // Never across the logo: a line that would fall on its rows is put above or below them.
        let y = Math.round(Math.random() * height);
        if (logo && y >= logo[0] && y <= logo[1]) y = Math.round(Math.random() < 0.5 ? Math.random() * Math.max(0, logo[0]) : logo[1] + Math.random() * Math.max(0, height - logo[1]));
        if (logo && y >= logo[0] && y <= logo[1]) return;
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
        // Whole until THIN_FROM; then fewer and fewer specks, quickly at first and the last few slowly.
        const left = (1 - smooth((at - THIN_FROM) / (PLAY_MS - THIN_FROM))) ** 2;
        draw(Math.round(DUST * left), 0.14 * (1 - smooth((at - THIN_FROM) / (LINES_END - THIN_FROM))));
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
