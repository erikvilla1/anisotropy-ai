import { test, expect, type Page } from "@playwright/test";
import { teamIntro } from "../../lib/site-content";
import { team } from "../../lib/team";
import { seenOpening } from "./site";

// The team section of the home page (ADR-0228, components/site/home.tsx): who the team is, the programme it is part of, and
// the five portraits. Until then the team was the About page's last band (components/team-band.tsx, ADR-0077 amendment 73).

/** Whether the first `count` cards have risen in and stand still (app/site.css, [data-reveal]; components/site/motion.tsx):
 * each has been let in, and its style no longer names a move or a fade. Before it is let in a card stands 22 px low and
 * clear, and all of them equally so, which is why the cards' places alone do not say that the rise is over. */
function risen(page: Page, count: number): Promise<boolean> {
  return page.locator("#team .an-person").evaluateAll((all, count) => all.slice(0, count).every((card) => {
    const style = getComputedStyle(card);
    return card.hasAttribute("data-in") && style.transform === "none" && style.opacity === "1";
  }), count);
}

test("the team section says who the team is as a whole, with the programme's mark once and nothing about how the team is run", async ({ page }) => {
  await seenOpening(page);
  await page.goto("/");
  const section = page.locator("#team");
  await section.scrollIntoViewIfNeeded();
  await expect(section.getByRole("heading", { level: 2 })).toHaveText(teamIntro.title);
  // Said of the team as a whole, as the lead gave it (ADR-0077 amendment 61), and of no one by name.
  await expect(section.locator(".an-lede")).toHaveText(teamIntro.text);
  await expect(section.locator(".an-lede")).toContainText("two are pursuing PhDs in structural engineering, two hold a BS in structural engineering and one a BS in mechanical engineering");
  // The Basement's mark stands beside the cohort, once on the page, with its name for a screen reader, drawn in white on
  // the black sheet (ADR-0081 amendment 3 drew it in black on the grey band).
  await expect(section.locator(".an-cohort span")).toHaveText("Part of the Fall 2026 Launchpad cohort");
  const mark = section.locator(".an-cohort img");
  await expect(mark).toHaveCount(1);
  await expect(mark).toHaveAttribute("alt", "UC San Diego, The Basement");
  await expect(mark).toHaveAttribute("src", /^\/_next\/static\/media\/uc-san-diego-the-basement\.[\w-]+\.png$/);
  expect(await mark.evaluate((image) => getComputedStyle(image).filter)).toContain("invert(1)");
  await mark.scrollIntoViewIfNeeded();
  await expect.poll(() => mark.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBe(684);
  expect(await mark.evaluate((image) => Math.round(image.getBoundingClientRect().height))).toBe(30);
  await expect(page.locator("img[src*='uc-san-diego-the-basement']")).toHaveCount(1);
  for (const part of [".an-head", ".an-cohort"]) await expect(section.locator(part)).not.toContainText(/seats?\b|decides|spending|repository|\bCEO\b/i);
  await expect(section.locator(".an-team-grid")).not.toContainText(/PhD|\bBS\b/);
  // Nothing of the old band or of the cards of names and seats is on the page.
  await expect(page.locator(".team-band-text, .team-face, .team-card")).toHaveCount(0);
  await expect(page.locator("main")).not.toContainText(/two seats each|From university to industry/i);
});

test("the team's cards show the five portraits in the lead's order, each drawn in grey under a ply's line screen until the pointer is on it, with the name a link to the person's profile (ADR-0077 amendments 29 and 35)", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  const cards = page.locator("#team .an-person");
  await cards.first().scrollIntoViewIfNeeded();
  await expect(cards.locator("h3")).toHaveText(["Christopher Valerio", "Erik Villa", "Tabassum Zaman", "Jusung Park", "Kai Saucedo"]);
  // Under each name, one short line (amendment 43).
  await expect(cards.locator("h3 + p")).toHaveText(["Co-Founder, CEO", "Co-Founder, AI Lead", "Fabrication & Test Lead", "Simulation & Validation Lead", "Software & Growth Engineer"]);
  expect(await cards.locator("h3").evaluateAll((names) => names.map((name) => name.textContent?.trim()))).toEqual(team.map((person) => person.name));
  // Five in a row on a wide window, inside the page's margins.
  // The cards rise in one after another as the section comes into view (app/site.css, [data-reveal]), so the row is read
  // once they have all come to rest.
  await expect.poll(() => risen(page, 5)).toBe(true);
  const boxes = () => cards.evaluateAll((all) => all.map((card) => { const box = card.getBoundingClientRect(); return [Math.round(box.top), Math.round(box.left), Math.round(box.right)]; }));
  const row = await boxes();
  expect(new Set(row.map(([top]) => top)).size).toBe(1);
  expect(row[0][1]).toBeGreaterThan(0);
  expect(row[4][2]).toBeLessThan(1440);
  // Every frame holds a portrait that has loaded, from the build's own files (the folder the hosted site's sign-in lets
  // through, lib/site-media.ts), with the person named for a screen reader.
  const portraits = cards.locator(".an-person-frame img");
  await expect(portraits).toHaveCount(5);
  await expect.poll(() => portraits.evaluateAll((images) => images.map((image) => (image as HTMLImageElement).naturalWidth))).toEqual([800, 800, 800, 800, 800]);
  expect(await portraits.evaluateAll((images) => images.every((image) => new URL((image as HTMLImageElement).src).pathname.startsWith("/_next/static/media/")))).toBe(true);
  expect(await portraits.evaluateAll((images) => images.map((image) => image.getAttribute("alt")))).toEqual(team.map((person) => `Portrait of ${person.name}`));
  // Grey with the line screen over it; under the pointer the card's portrait is in colour and the screen is gone.
  // The pointer starts off the cards: a browser run with its window (Firefox, playwright.config.ts) otherwise has its screen's
  // pointer wherever the screen left it, which can be over a card.
  await page.mouse.move(0, 0);
  const tone = (index: number) => portraits.nth(index).evaluate((image) => getComputedStyle(image).filter);
  const screen = (index: number) => cards.nth(index).locator(".an-person-frame").evaluate((frame) => Number(getComputedStyle(frame, "::after").opacity));
  await expect.poll(() => tone(2)).toContain("grayscale(1)");
  expect(await screen(2)).toBe(1);
  // The pointer is put on a card that stands still (`risen` above). On a card still rising, Playwright finds the card not
  // stable and tries again, and from its second try on it scrolls the card with the card's own scrollIntoView, which this
  // site draws as a smooth scroll (app/globals.css, scroll-behavior): the pointer is put where the card was, the page
  // scrolls on by up to 300 px, and the pointer is left off the card. Chromium's run on CI failed this way on 2026-12-12.
  await cards.nth(2).hover();
  await expect.poll(() => tone(2)).toContain("grayscale(0)");
  await expect.poll(() => screen(2)).toBe(0);
  expect(await tone(0)).toContain("grayscale(1)");
  // The name goes to that person's LinkedIn profile, in a new tab, and says so (amendment 35).
  const profiles = ["christopher-valerio-916116225", "erik-villa-4b329b261", "tabassum-zaman-51659a264", "jusung-park-a46b43226", "kaisaucedo"];
  for (let index = 0; index < profiles.length; index++) {
    const link = cards.nth(index).locator("h3 a");
    await expect(link).toHaveAttribute("href", new RegExp(`^https://www\\.linkedin\\.com/in/${profiles[index]}/$`));
    await expect(link).toHaveAttribute("target", "_blank");
    await expect(link).toHaveAttribute("rel", /noopener/);
    await expect(link).toHaveAccessibleName(`${team[index].name} on LinkedIn (opens in a new tab)`);
  }
});

test("on a phone the portraits stand two to a row and none is cut by the screen's edge", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const cards = page.locator("#team .an-person");
  await cards.first().scrollIntoViewIfNeeded();
  // The first row is read once its two cards have come to rest: they rise in one after the other (app/site.css, [data-reveal]).
  await expect.poll(() => risen(page, 2)).toBe(true);
  const boxes = await cards.evaluateAll((all) => all.map((card) => { const box = card.getBoundingClientRect(); return { top: Math.round(box.top), left: box.left, right: box.right }; }));
  expect(boxes.filter((box) => box.top === boxes[0].top)).toHaveLength(2);
  for (const box of boxes) {
    expect(box.left).toBeGreaterThanOrEqual(0);
    expect(box.right).toBeLessThanOrEqual(390);
  }
});
