/** Whether a WebGL renderer's name, as the browser gives it (WEBGL_debug_renderer_info), is one that draws in software and
 * not with the graphics hardware. The public page's live object (components/site/hero.tsx, ADR-0228 amendment 1) is kept
 * for hardware: in software it comes at two or three frames a second, and the page scrolls at that rate with it. The names
 * are the software renderers browsers ship or fall back to: Chromium's SwiftShader, Mesa's llvmpipe and softpipe, Windows'
 * Basic Render Driver and Apple's software renderer. An empty or hidden name is not taken for software. */
export function drawsInSoftware(renderer: string): boolean {
  return /swiftshader|llvmpipe|softpipe|software|basic render/i.test(renderer);
}

/** The hero object's own time, in seconds (ADR-0228 amendments 2 and 4): how long one turn takes, and how long it rests
 * as the logo before the next. */
export const ROUND = 6;
export const REST = 3;
/** One turn of the hero's object, as an angle: a third of the way round. The object turns flat to the screen, about the
 * line it is seen along, and the logo's triangle is the same picture every third of the way: each beam lies where the
 * next one was. */
export const TURN = (2 * Math.PI) / 3;
/** The first stage's beats on a wide window, where the window is held while the stage plays (ADR-0228 amendment 4): how
 * far through the stage, from 0 to 1, each one begins. Before the first the hero stands; the first brings the problem's
 * statement in its place, and the object begins to turn; each of the rest brings one of the problem's lines, in a third
 * frame. */
export const BEATS = [0.1, 0.42, 0.52, 0.62, 0.72] as const;
/** Which beat the stage is at when the page is that far through it: 0 at the hero, up to the number of beats. */
export function beatAt(progress: number): number {
  let beat = 0;
  for (const at of BEATS) if (progress >= at) beat += 1;
  return beat;
}
/** The stage's frame at a beat: 0 the hero, 1 the problem's statement, 2 its lines. */
export const frameAt = (beat: number) => Math.min(beat, 2);
/** The window in which the stage is held (app/site.css has the same words): wide and tall enough for a frame's words to
 * stand whole beside the object. Elsewhere, and for a visitor who asks for reduced motion, the stage is a plain run of
 * words. */
export const HELD = "(min-width: 900px) and (min-height: 620px)";

const clamp = (x: number) => Math.min(1, Math.max(0, x));
/** Slow out of rest and slow into it, with no jolt at either end. */
const glide = (x: number) => {
  const t = clamp(x);
  return t * t * t * (t * (t * 6 - 15) + 10);
};

const BEAT = ROUND + REST;
/** How far into its beat a time is: a beat is one turn and then a rest. */
const into = (seconds: number) => seconds - Math.floor(seconds / BEAT) * BEAT;

/** How far round the hero's object is, in turns, at a time of its own (components/site/tribar.tsx): it makes one turn,
 * rests, and makes the next, never back. A whole number of turns is the logo. */
export function turnsAt(seconds: number): number {
  return Math.floor(seconds / BEAT) + glide(into(seconds) / ROUND);
}

/** The object's own time one frame on. Its clock runs only while the page is past the hero (`engaged`). When the page
 * comes back to the hero it runs on to the end of a turn already begun and stops there, so the object is never left part
 * of the way round. When the page goes past the hero again a turn begins at once, not after what was left of a rest. */
export function clockAfter(seconds: number, delta: number, engaged: boolean, wasEngaged: boolean): number {
  const at = into(seconds);
  const turning = at > 0 && at < ROUND;
  if (!engaged) return turning ? Math.min(seconds + delta, seconds - at + ROUND) : seconds;
  const from = wasEngaged || turning || at === 0 ? seconds : seconds - at + BEAT;
  return from + delta;
}
