"use client";

import { useEffect, useRef } from "react";

/** The early-access page's static (ADR-0145 amendments 1 to 3). It plays through the page's opening only, and has two parts.
 *
 * The first is the damage of an old film, after a reference clip the lead recorded: on black, fine specks of dust that are
 * somewhere else in every picture, and now and then a thin broken line of white across the window at some height.
 *
 * The second is the team's banner on X, drawn here by rule: bands of crisp white streaks, as a laminate looks from its edge,
 * a dark band through the middle, and in it a bright line that steps down part of the way along, with fine specks under its
 * lower run. It comes in two bursts, the first before the logo arrives and the second between the logo's going and the
 * page's words. In a burst the banner is not shown whole: strips of it show and go from picture to picture, some pushed
 * sideways, as a bad signal shows a picture; the burst swells quickly and fades away slowly and evenly. Between the bursts
 * the ground is calm, the film's dust alone, and the logo stands on that.
 *
 * After the opening nothing is drawn and the ground is plain black. Everything is drawn from random marks: no photograph,
 * no clip, no measurement, nothing of any coupon. A visitor who asks for reduced motion gets none of it. A picture only,
 * hidden from assistive technology and under everything on the page. */

/** The banner's bursts, in ms from the page's start. The logo and the words are never on the page while a burst is busy
 * (amendment 4; app/early-access/early-access.css): the mark turns in from 1.6 s, as the first burst has all but died away,
 * and stands on the calm ground, dust alone, until 4.2 s; the second burst swells as the logo's fade ends, and the words come
 * in from 6 s, as it dies. The film's damage plays from the start and fades out over CALM_MS after the last burst. */
const BURSTS: readonly (readonly [number, number])[] = [[0, 1800], [4800, 6300]];
const CALM_MS = 500;
/** A new picture every so many ms: a film's 24 pictures a second. */
const PICTURE_MS = 42;

/** The banner's bands, as shares of the window's height: how many of a band's rows carry streaks, and how full a row is. */
const BANDS: readonly { top: number; bottom: number; rows: number; fill: number }[] = [
  { top: 0, bottom: 0.1, rows: 0.75, fill: 0.7 },
  { top: 0.1, bottom: 0.17, rows: 0.12, fill: 0.25 },
  { top: 0.17, bottom: 0.36, rows: 0.9, fill: 0.85 },
  { top: 0.36, bottom: 0.41, rows: 0.3, fill: 0.5 },
  { top: 0.66, bottom: 0.71, rows: 0.25, fill: 0.4 },
  { top: 0.71, bottom: 0.86, rows: 0.9, fill: 0.8 },
  { top: 0.86, bottom: 0.92, rows: 0.15, fill: 0.3 },
  { top: 0.92, bottom: 1, rows: 0.7, fill: 0.7 },
];

/** The banner, drawn once at the window's size: the bands' streaks, then the stepped line and the specks under it. */
function bannerOf(width: number, height: number, unit: number): HTMLCanvasElement {
  const banner = document.createElement("canvas");
  banner.width = width;
  banner.height = height;
  const ink = banner.getContext("2d");
  if (!ink) return banner;
  for (const band of BANDS) {
    for (let y = Math.round(band.top * height); y < band.bottom * height; y += unit) {
      if (Math.random() > band.rows) continue;
      const light = 0.45 + Math.random() * 0.55;
      for (let x = -Math.random() * 80 * unit; x < width;) {
        const long = (Math.random() < 0.2 ? 60 + Math.random() * 240 : 4 + Math.random() * 44) * unit;
        ink.fillStyle = `rgba(255, 255, 255, ${light * (0.6 + Math.random() * 0.4)})`;
        ink.fillRect(x, y, long, unit);
        x += long + ((2 + Math.random() * 46) * unit) / band.fill;
      }
    }
  }
  // The line: level at the left, a ragged step down a little before the middle, level again to the right.
  const [high, low, step] = [0.5 * height, 0.56 * height, 0.43 * width];
  ink.fillStyle = "#ffffff";
  for (let x = 0; x < width; x += unit) {
    const along = (x - step) / (0.035 * width);
    const y = along <= 0 ? high : along >= 1 ? low : high + (low - high) * along;
    ink.fillRect(x, Math.round(y + (along > 0 ? (Math.random() - 0.5) * 3 * unit : 0)), unit, unit * 1.5);
  }
  // Fine specks under the line's lower run, thinning downwards.
  for (let index = 0; index < width * 1.6; index += 1) {
    const x = step + Math.random() * (width - step);
    const down = Math.random() ** 2 * 0.085 * height;
    ink.fillStyle = `rgba(255, 255, 255, ${0.25 + Math.random() * 0.6})`;
    ink.fillRect(x, low + 2 * unit + down, unit, unit);
  }
  return banner;
}

const smooth = (share: number) => { const x = Math.min(1, Math.max(0, share)); return x * x * (3 - 2 * x); };
/** How strong a burst is at a share of its length: it swells over its first sixth, holds a little, and dies away smoothly
 * over more than half its length. */
const swell = (share: number) => Math.min(smooth(share / 0.16), 1 - smooth((share - 0.36) / 0.64));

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
    let banner: HTMLCanvasElement | null = null;
    let frame = 0;
    let width = 0;
    let height = 0;
    let unit = 1;
    let drawnAt = -PICTURE_MS;
    let played = 0;
    const began = performance.now();
    const end = BURSTS[BURSTS.length - 1][1] + CALM_MS;

    const build = () => {
      unit = Math.min(2, Math.max(1, Math.round(window.devicePixelRatio || 1)));
      width = Math.max(1, element.clientWidth * unit);
      height = Math.max(1, element.clientHeight * unit);
      element.width = width;
      element.height = height;
      banner = bannerOf(width, height, unit);
    };
    /** One picture: the film's damage, and over it as much of the banner as the burst shows. */
    const draw = (strength: number, dust: number) => {
      ink.globalAlpha = 1;
      ink.fillStyle = "#000000";
      ink.fillRect(0, 0, width, height);
      if (banner && strength > 0.004) {
        // Strips of the banner, most of them shown, each a little out of place sideways while the burst is strong. The
        // burst swells and dies by how bright the strips are, not by how many there are, so it fades and does not jump;
        // only a strong burst drops strips and pushes them aside.
        ink.globalAlpha = strength;
        for (let y = 0; y < height;) {
          const tall = Math.round((3 + Math.random() * 46) * unit);
          if (Math.random() < 1 - 0.45 * strength) {
            const push = Math.random() < 0.3 * strength ? Math.round((Math.random() - 0.5) * 90 * unit * strength) : 0;
            const from = ((push % width) + width) % width;
            ink.drawImage(banner, 0, y, width, tall, from, y, width, tall);
            if (from > 0) ink.drawImage(banner, 0, y, width, tall, from - width, y, width, tall);
          }
          y += tall;
        }
      }
      // Dust: specks that are somewhere else in every picture, a few of them larger.
      ink.globalAlpha = dust;
      for (let index = 0; index < 70; index += 1) {
        const size = Math.random() < 0.1 ? 2 * unit : unit;
        ink.fillStyle = `rgba(255, 255, 255, ${0.3 + Math.random() * 0.7})`;
        ink.fillRect(Math.random() * width, Math.random() * height, size, size);
      }
      // Now and then a thin broken line across part of the window, more often in a burst.
      if (Math.random() < 0.1 + strength * 0.5) {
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
      if (at >= end) {
        // The opening is over: plain black, and the loop ends.
        ink.clearRect(0, 0, width, height);
        element.style.opacity = "0";
        element.dataset.state = "still";
        return;
      }
      const burst = BURSTS.findIndex(([from, to]) => at >= from && at < to);
      if (burst >= 0) played = Math.max(played, burst + 1);
      if (now - drawnAt >= PICTURE_MS) {
        drawnAt = now;
        draw(burst >= 0 ? swell((at - BURSTS[burst][0]) / (BURSTS[burst][1] - BURSTS[burst][0])) : 0, smooth((end - at) / CALM_MS));
      }
      element.style.opacity = "1";
      element.dataset.state = "static";
      element.dataset.played = String(played);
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
