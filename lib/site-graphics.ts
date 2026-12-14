/** Whether a WebGL renderer's name, as the browser gives it (WEBGL_debug_renderer_info), is one that draws in software and
 * not with the graphics hardware. The public page's live object (components/site/hero.tsx, ADR-0228 amendment 1) is kept
 * for hardware: in software it comes at two or three frames a second, and the page scrolls at that rate with it. The names
 * are the software renderers browsers ship or fall back to: Chromium's SwiftShader, Mesa's llvmpipe and softpipe, Windows'
 * Basic Render Driver and Apple's software renderer. An empty or hidden name is not taken for software. */
export function drawsInSoftware(renderer: string): boolean {
  return /swiftshader|llvmpipe|softpipe|software|basic render/i.test(renderer);
}

/** The hero object's own time, in seconds (ADR-0228 amendment 2): how long it rests as the logo, and how long it takes to
 * go once round. */
export const REST = 3.4;
export const ROUND = 8.4;

const clamp = (x: number) => Math.min(1, Math.max(0, x));
/** Slow out of rest and slow into it, with no jolt at either end. */
const glide = (x: number) => {
  const t = clamp(x);
  return t * t * t * (t * (t * 6 - 15) + 10);
};

/** How far round the hero's object is, in turns, at a time of its own and a place on the page (components/site/tribar.tsx):
 * it rests, goes once round, and rests; and the stage's scroll takes it once round as well, so it is the logo again where
 * the stage ends. A whole number of turns is the logo. */
export function turnsAt(seconds: number, progress: number): number {
  const beat = seconds % (REST + ROUND);
  const own = beat < REST ? 0 : glide((beat - REST) / ROUND);
  return own + clamp((progress - 0.05) / 0.9);
}
