import { expect, type Locator, type Page } from "@playwright/test";

type RGB = [number, number, number];

/** The page's own colour at each point, in the window's pixels, or null where the three pixels round it each way are not one colour: on
 * a line, an edge or a letter. */
export async function coloursAt(page: Page, points: readonly { x: number; y: number }[]): Promise<(RGB | null)[]> {
  const picture = (await page.screenshot()).toString("base64");
  return page.evaluate(async ({ picture, points }) => {
    const img = new Image(); img.src = `data:image/png;base64,${picture}`; await img.decode();
    const c = document.createElement("canvas"); c.width = img.width; c.height = img.height;
    const g = c.getContext("2d")!; g.drawImage(img, 0, 0);
    const k = img.width / window.innerWidth;
    return points.map(({ x, y }) => { const d = g.getImageData(Math.round(x * k) - 1, Math.round(y * k) - 1, 3, 3).data; return [...d].every((v, i) => Math.abs(v - d[i % 4]) < 2) ? [d[0], d[1], d[2]] as [number, number, number] : null; });
  }, { picture, points: [...points] });
}

const OVER: RGB[] = [[0xc2, 0x37, 0x0b], [0x0b, 0x72, 0x85], [0x1d, 0x4e, 0xd8], [0xd6, 0x95, 0x79]]; // the load, what holds the part, what is picked: drawn over it
const near = (a: readonly number[], b: readonly number[], by = 2) => a.every((v, i) => Math.abs(v - b[i]) <= by);

/** Every strong colour of a model is one its own legend shows: no light, no tone and no blending came between a value and its colour
 * (ADR-0063 amendment 6). A picture is read on a grid over the model, its mesh lines put
 * away where the elements are small, and at least `least` points must be on a coloured element. */
export async function drawnAsLegend(page: Page, model: Locator, legend: Locator, least: number): Promise<void> {
  const shown = await legend.locator(".part-field-legend-sw i").evaluateAll((all) => all.map((el) => (getComputedStyle(el).backgroundColor.match(/\d+/g) ?? []).slice(0, 3).map(Number)));
  expect(shown.length).toBeGreaterThan(4);
  const canvas = (await model.locator("canvas").first().boundingBox())!, view = page.viewportSize()!;
  await page.mouse.move(2, 2);
  await page.waitForTimeout(400);
  const across = 160, down = 110, points = Array.from({ length: across * down }, (_, i) => ({
    x: Math.round(canvas.x + ((i % across) + 0.5) * (canvas.width / across)), y: Math.round(canvas.y + (Math.floor(i / across) + 0.5) * (canvas.height / down)) }))
    .filter((p) => p.x > 2 && p.x < view.width - 2 && p.y > 2 && p.y < view.height - 2);
  // a point under a menu, a label, the key or the axes is not the model's
  const free = await page.evaluate((points) => {
    const axes = [...document.querySelectorAll(".mc-axes")].map((el) => el.getBoundingClientRect()); // a press goes through them, so they are left out by their place
    return points.map(({ x, y }) => document.elementFromPoint(x, y)?.tagName === "CANVAS" && !axes.some((b) => x > b.left && x < b.right && y > b.top && y < b.bottom));
  }, points);
  const seen = await coloursAt(page, points);
  let read = 0;
  seen.forEach((colour, i) => {
    if (!colour || !free[i] || Math.max(...colour) - Math.min(...colour) < 110 || OVER.some((c) => near(c, colour, 6))) return;
    expect(shown.some((c) => near(c, colour)), `${points[i].x}, ${points[i].y} is drawn ${colour}, a colour the legend does not show`).toBe(true);
    read += 1;
  });
  expect(read, "enough coloured points read").toBeGreaterThanOrEqual(least);
}
