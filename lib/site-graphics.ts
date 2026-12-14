/** The light over the hero's triangle (ADR-0228 amendment 6). The triangle is a studio render, and with it are four more
 * of the same picture, each with the studio's light moved one way across it: left, right, up and down
 * (scripts/site-tribar-render.py). The page lays them over the first, the left and right ones under the up and down
 * ones, and shows each as far as the light is that way, so the sheen goes over the carbon with the pointer and nothing in
 * the picture moves.
 *
 * `reach` is how far the light goes for a pointer at the window's edge, as a share of a moved picture; `drift` is how far
 * it wanders by itself while the pointer rests, and `slow` how fast (radians a second, across and down). */
export const LIGHT = { reach: 0.85, drift: 0.26, slow: [0.52, 0.37] } as const;
/** How much of each moved picture is shown for a light at (x, y), each from -1 to 1 (right and down are positive).
 *
 * What is seen is then the first picture, plus |x| of what the left or right one changes, plus |y| of what the up or
 * down one changes: the two ways add, as they would for a light moved a little both ways. The up or down picture lies
 * over the other, so the one under it is shown more to come through it as much as asked. */
export function lightAt(x: number, y: number): { left: number; right: number; up: number; down: number } {
  const within = (value: number) => Math.max(-LIGHT.reach, Math.min(LIGHT.reach, value));
  const across = within(x), along = within(y);
  const over = Math.abs(along);
  const under = Math.min(1, Math.abs(across) / (1 - over));
  return { left: across < 0 ? under : 0, right: across > 0 ? under : 0, up: along < 0 ? over : 0, down: along > 0 ? over : 0 };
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
