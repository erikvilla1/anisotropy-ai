/** Whether a WebGL renderer's name, as the browser gives it (WEBGL_debug_renderer_info), is one that draws in software and
 * not with the graphics hardware. The public page's live object (components/site/hero.tsx, ADR-0228 amendment 1) is kept
 * for hardware: in software it comes at two or three frames a second, and the page scrolls at that rate with it. The names
 * are the software renderers browsers ship or fall back to: Chromium's SwiftShader, Mesa's llvmpipe and softpipe, Windows'
 * Basic Render Driver and Apple's software renderer. An empty or hidden name is not taken for software. */
export function drawsInSoftware(renderer: string): boolean {
  return /swiftshader|llvmpipe|softpipe|software|basic render/i.test(renderer);
}

/** The pointer's lean on the hero's object (ADR-0228 amendment 5): how far the object leans to a pointer at the window's
 * edge, about the screen's upright and about its level (radians), and how far off the eye is taken to be for the lean's
 * perspective, in beam sides. */
export const LEAN = { upright: 0.14, level: 0.08, eye: 9 } as const;
/** The lean for a pointer at (x, y), each from -1 to 1 across the window, as what it does to a point given in the
 * screen's own frame (its level, its upright, toward the eye): nine numbers, row by row, and the two slopes of the
 * picture's size across the screen.
 *
 * The logo's triangle closes only when seen from one direction, so the object is never turned out of it: a real tip of
 * 0.14 radians moves its near corner a whole beam's side off the far one. The lean is a tip with that one part left out.
 * Where a point is drawn does not depend on how near the eye it is (the first two rows have no third number), so the
 * triangle is closed wherever the pointer is. What is kept of the tip: its faces turn to the light as a tipped object's
 * would (the third row, which only the light reads), and the side that would come nearer is drawn a little larger
 * (`widen`, which the camera reads). */
export function leanAt(x: number, y: number): { matrix: number[]; widen: [number, number] } {
  const a = x * LEAN.upright, b = y * LEAN.level;
  return {
    matrix: [Math.cos(a), 0, 0, 0, Math.cos(b), 0, -Math.sin(a), Math.sin(b), 1],
    widen: [-Math.sin(a) / LEAN.eye, Math.sin(b) / LEAN.eye],
  };
}
/** The first stage's beats on a wide window, where the window is held while the stage plays (ADR-0228 amendments 4 and
 * 5): how far through the stage, from 0 to 1, each one begins. Before the first the hero stands; the first brings the
 * problem's statement in its place; each of the rest brings one of the problem's lines, alone, in a third frame. A line
 * stands alone, so each has a good stretch of the scroll to itself (about 42% of the window's height, of a stage 3.4
 * windows tall: app/site.css), or a flick of the wheel would pass it unread. */
export const BEATS = [0.07, 0.27, 0.445, 0.62, 0.795] as const;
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
