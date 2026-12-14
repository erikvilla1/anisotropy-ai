import { test, expect, type Page } from "@playwright/test";
import { teamIntro } from "../../lib/site-content";
import { team } from "../../lib/team";
import { seenOpening } from "./site";

// The team section of the home page (ADR-0228 and its amendments 1, 2 and 4, components/site/home.tsx): who the team is,
// the programme it is part of, and the five people as a plain list, a line each: a small portrait, the name, what they do.
// The lead asked for the simple list on 2026-12-14 ("It's doing too much. Keep it simple"), and later that day for it
// closer and in colour ("condense, wasted / blank space here", "no black and white"). Until then the five stood as large
// portrait cards in a row, and before that the team was the About page's last band (components/team-band.tsx, ADR-0077
// amendment 73).

/** Whether the first `count` lines have risen in and stand still (app/site.css, [data-reveal]; components/site/motion.tsx):
 * each has been let in, and its style no longer names a move or a fade. Before it is let in a line stands 26 px low and
 * clear, and all of them equally so, which is why the lines' places alone do not say that the rise is over. */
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
  // The Basement's mark stands beside the cohort, once on the page, with its name for a screen reader, in its own black on
  // the page's light ground (ADR-0228 amendment 1; turned white on the black sheet until then).
  await expect(section.locator(".an-cohort span")).toHaveText("Part of the Fall 2026 Launchpad cohort");
  const mark = section.locator(".an-cohort img");
  await expect(mark).toHaveCount(1);
  await expect(mark).toHaveAttribute("alt", "UC San Diego, The Basement");
  await expect(mark).toHaveAttribute("src", /^\/_next\/static\/media\/uc-san-diego-the-basement\.[\w-]+\.png$/);
  expect(await mark.evaluate((image) => getComputedStyle(image).filter)).toBe("none");
  await mark.scrollIntoViewIfNeeded();
  await expect.poll(() => mark.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBe(684);
  expect(await mark.evaluate((image) => Math.round(image.getBoundingClientRect().height))).toBe(34);
  await expect(page.locator("img[src*='uc-san-diego-the-basement']")).toHaveCount(1);
  for (const part of [".an-head", ".an-cohort"]) await expect(section.locator(part)).not.toContainText(/seats?\b|decides|spending|repository|\bCEO\b/i);
  await expect(section.locator(".an-roster")).not.toContainText(/PhD|\bBS\b/);
  // Nothing of the old band or of the cards of names and seats is on the page.
  await expect(page.locator(".team-band-text, .team-face, .team-card")).toHaveCount(0);
  await expect(page.locator("main")).not.toContainText(/two seats each|From university to industry/i);
});

test("the team is a plain list in the lead's order, a line each: a small portrait, the name as a link to the person's profile, and what they do; the portraits are one set, with nothing laid over them (ADR-0077 amendments 29 and 35, ADR-0228 amendments 1 and 2)", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  const cards = page.locator("#team .an-person");
  await cards.first().scrollIntoViewIfNeeded();
  await expect(cards.locator("h3")).toHaveText(["Christopher Valerio", "Erik Villa", "Tabassum Zaman", "Jusung Park", "Kai Saucedo"]);
  // Under each name, one short line (amendment 43).
  await expect(cards.locator("h3 + p")).toHaveText(["Co-Founder, CEO", "Co-Founder, AI Lead", "Fabrication & Test Lead", "Simulation & Validation Lead", "Software & Growth Engineer"]);
  expect(await cards.locator("h3").evaluateAll((names) => names.map((name) => name.textContent?.trim()))).toEqual(team.map((person) => person.name));
  // One under the other on a wide window, each line the list's whole width, inside the page's margins.
  // The lines rise in one after another as each comes into view (app/site.css, [data-reveal]), and a line is let in once
  // it is clear of the window's last eighth (components/site/motion.tsx). So the list is brought to the window's middle
  // and read once the lines have all come to rest.
  await page.locator("#team .an-roster").evaluate((list) => list.scrollIntoView({ block: "center", behavior: "instant" }));
  await expect.poll(() => risen(page, 5)).toBe(true);
  const lines = await cards.evaluateAll((all) => all.map((card) => { const box = card.getBoundingClientRect(); return { top: box.top, bottom: box.bottom, left: Math.round(box.left), right: Math.round(box.right) }; }));
  for (let index = 1; index < lines.length; index++) expect(lines[index].top).toBeGreaterThanOrEqual(lines[index - 1].bottom - 0.5);
  expect(new Set(lines.map((line) => `${line.left}-${line.right}`)).size).toBe(1);
  expect(lines[0].left).toBeGreaterThan(0);
  expect(lines[0].right).toBeLessThan(1440);
  // On each line the name stands to the right of the portrait and what the person does to the right of the name, all
  // three level with one another.
  const across = await cards.evaluateAll((all) => all.map((card) => {
    const [frame, name, role] = [".an-person-frame", "h3", "h3 + p"].map((part) => card.querySelector(part)!.getBoundingClientRect());
    const middle = (box: DOMRect) => (box.top + box.bottom) / 2;
    return { order: frame.right <= name.left && name.right <= role.left, level: Math.abs(middle(frame) - middle(name)) < 2 && Math.abs(middle(name) - middle(role)) < 2 };
  }));
  expect(across).toEqual(Array(5).fill({ order: true, level: true }));
  // Close (amendment 4): what a person does starts in one column right after the longest name, not far across the page;
  // no rule is drawn between the lines; and the section's two sides end level, the programme's line with the last person.
  const roles = await cards.locator("h3 + p").evaluateAll((all) => all.map((role) => Math.round(role.getBoundingClientRect().left)));
  expect(new Set(roles).size).toBe(1);
  const widest = Math.max(...(await cards.locator("h3").evaluateAll((all) => all.map((name) => { const range = document.createRange(); range.selectNodeContents(name); return range.getBoundingClientRect().right; }))));
  expect(roles[0] - widest).toBeGreaterThan(8);
  expect(roles[0] - widest).toBeLessThan(48);
  expect(await cards.evaluateAll((all) => all.map((card) => { const style = getComputedStyle(card); return [style.borderTopWidth, style.borderBottomWidth]; }))).toEqual(Array(5).fill(["0px", "0px"]));
  await expect(page.locator("#team .an-roster")).toHaveCSS("border-top-width", "0px");
  const [cohort, last] = await Promise.all([page.locator("#team .an-cohort"), cards.last()].map((part) => part.evaluate((element) => element.getBoundingClientRect().bottom)));
  expect(Math.abs(cohort - last)).toBeLessThan(2);
  // Every frame holds a portrait that has loaded, from the build's own files (the folder the hosted site's sign-in lets
  // through, lib/site-media.ts), with the person named for a screen reader.
  const portraits = cards.locator(".an-person-frame img");
  await expect(portraits).toHaveCount(5);
  await expect.poll(() => portraits.evaluateAll((images) => images.map((image) => (image as HTMLImageElement).naturalWidth))).toEqual([800, 800, 800, 800, 800]);
  expect(await portraits.evaluateAll((images) => images.every((image) => new URL((image as HTMLImageElement).src).pathname.startsWith("/_next/static/media/")))).toBe(true);
  expect(await portraits.evaluateAll((images) => images.map((image) => image.getAttribute("alt")))).toEqual(team.map((person) => `Portrait of ${person.name}`));
  // One set (the lead's review of 2026-12-13): every portrait is the same size of file, cut the same way by
  // scripts/team-photos.py, and stands in the same frame, four wide to five tall, filled edge to edge. The frame is a
  // small one beside the name (amendment 2), not a card. They are in colour (amendment 4: "no black and white"), and
  // the colour is the files' own: the page lays no filter and no screen over them.
  expect(await portraits.evaluateAll((images) => images.map((image) => (image as HTMLImageElement).naturalHeight))).toEqual([1000, 1000, 1000, 1000, 1000]);
  const frames = await cards.locator(".an-person-frame").evaluateAll((all) => all.map((frame) => { const box = frame.getBoundingClientRect(); return [Math.round(box.width), Math.round(box.height)]; }));
  expect(new Set(frames.map((frame) => frame.join("x"))).size).toBe(1);
  expect(Math.abs(frames[0][1] / frames[0][0] - 1.25)).toBeLessThan(0.01);
  expect(frames[0][0]).toBeGreaterThanOrEqual(48);
  expect(frames[0][0]).toBeLessThanOrEqual(96);
  // In colour: over each portrait's middle, where the person is, red and blue are not the same light.
  const colour = await portraits.evaluateAll((images) => images.map((image) => {
    const canvas = document.createElement("canvas");
    [canvas.width, canvas.height] = [80, 100];
    const pen = canvas.getContext("2d")!;
    pen.drawImage(image as HTMLImageElement, 0, 0, 80, 100);
    const { data } = pen.getImageData(20, 20, 40, 60);
    let apart = 0;
    for (let at = 0; at < data.length; at += 4) apart += Math.abs(data[at] - data[at + 2]);
    return apart / (data.length / 4);
  }));
  for (const [index, apart] of colour.entries()) expect(apart, team[index].name).toBeGreaterThan(6);
  expect(await portraits.evaluateAll((images) => images.map((image) => { const [box, frame] = [image.getBoundingClientRect(), image.parentElement!.getBoundingClientRect()]; return Math.abs(box.width - frame.width) < 1 && Math.abs(box.height - frame.height) < 1; }))).toEqual([true, true, true, true, true]);
  expect(await portraits.evaluateAll((images) => images.map((image) => getComputedStyle(image).filter))).toEqual(["none", "none", "none", "none", "none"]);
  expect(await cards.locator(".an-person-frame").evaluateAll((all) => all.map((frame) => getComputedStyle(frame, "::after").content))).toEqual(["none", "none", "none", "none", "none"]);
  // The name goes to that person's LinkedIn profile, in a new tab, and says so (amendment 35).
  const profiles = ["christopher-valerio-916116225", "erik-villa-4b329b261", "tabassum-zaman-51659a264", "jusung-park-a46b43226", "kaisaucedo"];
  for (let index = 0; index < profiles.length; index++) {
    const link = cards.nth(index).locator("h3 a");
    await expect(link).toHaveAttribute("href", new RegExp(`^https://www\\.linkedin\\.com/in/${profiles[index]}/$`));
    await expect(link).toHaveAttribute("target", "_blank");
    await expect(link).toHaveAttribute("rel", /noopener/);
    await expect(link).toHaveAccessibleName(`${team[index].name} on LinkedIn (opens in a new tab)`);
    // The name alone is the link: no arrow or other mark beside it (amendment 2).
    await expect(link.locator("svg, img")).toHaveCount(0);
    await expect(link).toHaveText(team[index].name);
  }
});

test("on a phone the list is the same list: a line each, the portrait beside the name with what the person does under it, and nothing cut by the screen's edge", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const cards = page.locator("#team .an-person");
  await cards.first().scrollIntoViewIfNeeded();
  // The first lines are read once they have come to rest: they rise in one after the other (app/site.css, [data-reveal]).
  await expect.poll(() => risen(page, 2)).toBe(true);
  const lines = await cards.evaluateAll((all) => all.map((card) => {
    const [line, frame, name, role] = [card, ...[".an-person-frame", "h3", "h3 + p"].map((part) => card.querySelector(part)!)].map((part) => part.getBoundingClientRect());
    return { top: line.top, bottom: line.bottom, left: line.left, right: line.right, beside: frame.right <= name.left && frame.right <= role.left, under: role.top >= name.bottom - 1, within: name.right <= 390 && role.right <= 390 };
  }));
  expect(lines).toHaveLength(5);
  for (let index = 0; index < lines.length; index++) {
    if (index) expect(lines[index].top).toBeGreaterThanOrEqual(lines[index - 1].bottom - 0.5);
    expect(lines[index].left).toBeGreaterThanOrEqual(0);
    expect(lines[index].right).toBeLessThanOrEqual(390);
    expect(lines[index]).toMatchObject({ beside: true, under: true, within: true });
  }
});
