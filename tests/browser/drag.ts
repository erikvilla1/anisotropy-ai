import type { Locator, Page } from "@playwright/test";

/** The value a CAD drag handle says, once the page has drawn what the last pointer move did: two frames on, as React draws a move. */
export const valueOf = (dot: Locator) =>
  dot.evaluate((el) => new Promise<number>((done) => requestAnimationFrame(() => requestAnimationFrame(() => done(Number(el.getAttribute("aria-valuenow")))))));

/** Moves the pointer held down on a dot at `at` until the dot says `want`, and gives the value it ends at. `per` is how far the pointer
 * goes on the screen for one unit of the value, measured between two dots; the drawing is in perspective, so that is only near, and the
 * pointer is moved by what is left to go until the value is a step or two off, then to the pixels round where it is, nearest first.
 * The pointer goes to whole pixels only: WebKit puts it on a whole pixel whatever it is asked, so a walk in fractions of a pixel can step
 * over the value (CI, 2026-12-02: 399 for 400, where a pixel is about a millimetre of a panel's length). The value depends only on where
 * the pointer is; the dot's line is slanted on the screen, so the pixels beside it reach the values between those along it. */
export async function dragTo(page: Page, dot: Locator, at: number[], per: number[], want: number, reach = 4): Promise<number> {
  let [x, y] = at.map(Math.round);
  let value = await valueOf(dot);
  for (let tries = 0; tries < 8 && value !== want; tries++) {
    const dx = Math.round((want - value) * per[0]), dy = Math.round((want - value) * per[1]);
    if (!dx && !dy) break;
    x += dx; y += dy;
    await page.mouse.move(x, y);
    value = await valueOf(dot);
  }
  for (let r = 1; r <= reach && value !== want; r++) {
    for (let i = -r; i <= r && value !== want; i++) {
      for (let j = -r; j <= r && value !== want; j++) {
        if (Math.max(Math.abs(i), Math.abs(j)) !== r) continue;
        await page.mouse.move(x + i, y + j);
        value = await valueOf(dot);
      }
    }
  }
  return value;
}
