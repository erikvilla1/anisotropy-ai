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
 * turns it into the name's screen (ADR-0228 amendments 9 to 11; app/site.css, the held stage). Each pair is the stretch
 * of the stage, from 0 to 1 through it, over which a thing happens: `shut`, the first window's picture draws in to a
 * card; `lift`, the card goes up and out of the window's top; `rise`, the name's words come up from below to stand under
 * the triangle, which has not moved. `gone` is where the picture has left the window. After `rise` the screen stands
 * for the last of the stage, and then the page scrolls on. `follow` is the share of the way to the scroll's place that
 * what is drawn goes in each frame, so a wheel's steps are not seen. */
export const STAGE = { shut: [0.02, 0.42], lift: [0.12, 0.6], rise: [0.34, 0.76], gone: 0.6, follow: 0.16 } as const;
/** Smooth from 0 to 1 over a stretch: 0 before it, 1 after it, and no sudden start or stop. */
const over = ([from, to]: readonly [number, number], at: number) => {
  const t = Math.min(1, Math.max(0, (at - from) / (to - from)));
  return t * t * (3 - 2 * t);
};
/** What the stage shows when the page is that far through it, from 0 to 1: how far the first window's picture has drawn
 * in (`shut`) and gone up (`lift`), and how far the name's words have come up (`rise`), each from 0 to 1; and the frame,
 * 0 while the picture is in the window and 1 once it has gone. */
export function stageAt(progress: number): { shut: number; lift: number; rise: number; frame: 0 | 1 } {
  const at = Math.min(1, Math.max(0, progress));
  return { shut: over(STAGE.shut, at), lift: over(STAGE.lift, at), rise: over(STAGE.rise, at), frame: at >= STAGE.gone ? 1 : 0 };
}
/** Where the picture's lower edge is, down the window from 0 at its top to 1 at its foot, when the picture has drawn in
 * and gone up that far: it draws in to six tenths of its size about its middle, so its foot comes up a fifth of the
 * window, and it goes up by the whole window (app/site.css has the same sum). Over that edge the triangle is the white
 * mark, and under it the carbon one. */
export const pictureFoot = (shut: number, lift: number) => 1 - 0.2 * shut - lift;
/** Where the triangle's own middle is in its render (public/assets/site/tribar-photo.webp), across and down, and how wide
 * the triangle is, each as a share of the render (measured on its outline). On the held stage the render is laid so that
 * its triangle stands on the first window's mark and is the mark's width (app/site.css has the same three numbers). */
export const OBJECT = { across: 0.4997, down: 0.417, wide: 0.8388 } as const;
/** The window in which the stage is held (app/site.css has the same words): wide and tall enough for a frame's words to
 * stand whole beside the object. Elsewhere, and for a visitor who asks for reduced motion, the stage is a plain run of
 * words. */
export const HELD = "(min-width: 900px) and (min-height: 620px)";
