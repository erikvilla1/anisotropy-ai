/** The light over the stage's triangle (ADR-0228 amendment 6). The triangle is a studio render, and with it are four more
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
/** The page's stage on a wide window, where the first window is held while the stage is scrolled through and the scroll
 * turns it into the name's screen (ADR-0228 amendment 9; app/site.css, the held stage). Each pair is the stretch of the
 * stage, from 0 to 1 through it, over which a thing happens: `shut`, the first window's picture draws in to a small card
 * where the triangle is; `turn`, the triangle comes in where the card went. `words` is where the name's words are due,
 * and `light` how far the picture has drawn in when the header over it stops standing on the dark picture. `follow` is
 * the share of the way to the scroll's place that what is drawn goes in each frame, so a wheel's steps are not seen. */
export const STAGE = { shut: [0.03, 0.5], turn: [0.3, 0.6], words: 0.56, light: 0.1, follow: 0.16 } as const;
/** Smooth from 0 to 1 over a stretch: 0 before it, 1 after it, and no sudden start or stop. */
const over = ([from, to]: readonly [number, number], at: number) => {
  const t = Math.min(1, Math.max(0, (at - from) / (to - from)));
  return t * t * (3 - 2 * t);
};
/** What the stage shows when the page is that far through it, from 0 to 1: how far the first window's picture has drawn
 * in (`shut`) and the triangle has come (`turn`), each from 0 to 1; how far the lines behind it have spread (`drift`);
 * the frame, 0 the first window and 1 the name's screen with its words; and whether the header still stands on the dark
 * picture. */
export function stageAt(progress: number): { shut: number; turn: number; drift: number; frame: 0 | 1; dark: boolean } {
  const at = Math.min(1, Math.max(0, progress));
  const shut = over(STAGE.shut, at);
  return { shut, turn: over(STAGE.turn, at), drift: at, frame: at >= STAGE.words ? 1 : 0, dark: shut < STAGE.light };
}
/** The window in which the stage is held (app/site.css has the same words): wide and tall enough for a frame's words to
 * stand whole beside the object. Elsewhere, and for a visitor who asks for reduced motion, the stage is a plain run of
 * words. */
export const HELD = "(min-width: 900px) and (min-height: 620px)";
