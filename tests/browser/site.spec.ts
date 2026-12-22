import { test, expect, type Locator, type Page } from "@playwright/test";
import { contact, hero, industries, material, menu, problem, repair, sections, services, servicesIntro } from "../../lib/site-content";
import { OBJECT, pictureFoot, STAGE, stageAt } from "../../lib/site-graphics";
import { primaryNav } from "../../lib/site-nav";
import { team } from "../../lib/team";
import { pageErrors } from "./page-errors";
import { closedSite, openWhileClosed, seenOpening, type ClosedSite } from "./site";
import { wheel } from "./wheel";

// The public site (ADR-0228; laid out as its amendment 9 says): one page that says who Anisotropy is, what it takes on and
// for whom, with the team's way in to the internal software at its foot and no list to join. Runs against the built site.
// What the pictures show is not read here.

const IDS = sections.map((section) => section.id);
const SNOW = "rgb(238, 240, 242)";
const INK = "rgb(15, 17, 21)";
const PAPER = "rgb(246, 247, 248)";
const BLACK = "rgb(0, 0, 0)";
const WHITE = "rgb(255, 255, 255)";
/** A stress plot's blue, far from anything that raises the stress: the ground of the opening and of the name's screen. */
const PLOT = "rgb(20, 24, 240)";
const PLOT_GROUND = /^linear-gradient\(118deg, rgb\(10, 16, 184\) 0%, rgb\(20, 24, 240\) 46%, rgb\(13, 44, 255\) 100%\)$/;
/** The mesh over the stress ground: two sets of faint white hairlines, upright and level, 18 px apart. Browsers write a
 * gradient's direction in more than one way. */
const MESH = /^repeating-linear-gradient\((90deg|to right), rgba\(255, 255, 255, 0\.0\d+\) 0px, .*18px\), repeating-linear-gradient\((180deg, |to bottom, )?rgba\(255, 255, 255, 0\.0\d+\) 0px, .*18px\)$/;
/** Where a section's top is in the window. */
const topOf = (page: Page, id: string) => page.locator(`#${id}`).evaluate((section) => Math.round(section.getBoundingClientRect().top));
/** The page has come to rest with the section's top at the window's top, under the header at the most; the page's last
 * section may be stopped short of it by the page's foot. At rest: the page is where it was at the look before, at least
 * 100 ms earlier. A link's scroll is a smooth one, and a page read as arrived while it was still on its way took the next
 * move of the wheel into that scroll (seen once in CI, 2026-12-12). */
const arrivedAt = (page: Page, id: string) => {
  let before = Number.NaN;
  return expect
    .poll(async () => {
      const top = await topOf(page, id);
      const now = await page.evaluate(() => ({ y: window.scrollY, atFoot: Math.ceil(window.scrollY + window.innerHeight) >= document.documentElement.scrollHeight - 1 }));
      const atRest = now.y === before;
      before = now.y;
      return atRest && ((top >= -2 && top <= 120) || (now.atFoot && top >= 0));
    }, { message: `the page at #${id}` })
    .toBe(true);
};
const main_ = (page: Page) => page.locator("main#main");
/** Everything the page logs as an error, and every error its scripts throw. */
function problems(page: Page): string[] {
  const found: string[] = [];
  page.on("pageerror", pageErrors(found, () => page.url()));
  page.on("console", (message) => {
    if (message.type() === "error") found.push(`console: ${message.text()}`);
  });
  return found;
}
/** The page is gone through from top to foot a window at a time, as a visitor scrolls it, and left at its foot. */
async function scrollThrough(page: Page): Promise<void> {
  const step = Math.round((page.viewportSize()?.height ?? 900) * 0.8);
  for (let guard = 0; guard < 120; guard++) {
    const done = await page.evaluate((by) => {
      window.scrollBy({ top: by, behavior: "instant" });
      return Math.ceil(window.scrollY + window.innerHeight) >= document.documentElement.scrollHeight - 1;
    }, step);
    await page.waitForTimeout(60);
    if (done) return;
  }
  throw new Error("the page's foot was not reached");
}
/** The page is taken to a share of the way through the first stage, in one move. The stage is played by the scroll its
 * pinned window has room for, and that window is taller than the browser's by the run to black under its foot
 * (app/site.css, the held stage). */
const toStage = (page: Page, share: number) =>
  page.locator(".an-stage").evaluate((stage, share) => {
    const span = (stage as HTMLElement).offsetHeight - stage.querySelector<HTMLElement>(".an-stage-pin")!.offsetHeight;
    window.scrollTo({ top: Math.round((stage as HTMLElement).offsetTop + span * share), behavior: "instant" });
  }, share);
/** Whether the first window's picture lies over the whole of the carbon triangle: the picture is drawn, it is the higher
 * of the two in the pinned window, and the triangle's box is inside its own. */
const pictureCovers = (page: Page) =>
  page.evaluate(() => {
    const [card, frame] = [".an-hero-card", ".an-object-frame"].map((part) => document.querySelector<HTMLElement>(`.an-stage ${part}`)!);
    const [over, under] = [card.getBoundingClientRect(), frame.getBoundingClientRect()];
    const [high, low] = [getComputedStyle(card), getComputedStyle(frame)];
    return high.visibility !== "hidden" && Number(high.zIndex) > Number(low.zIndex) && over.left <= under.left && over.right >= under.right && over.top <= under.top && over.bottom >= under.bottom;
  });
/** How far down the window the white mark is drawn: the line its layer is cut off at, which is the window's foot while
 * nothing is cut. */
const markCut = (page: Page) =>
  page.locator(".an-stage .an-hero-window").evaluate((layer) => {
    const cut = /^inset\(0px 0px ([\d.]+)px/.exec(getComputedStyle(layer).clipPath)?.[1];
    return layer.getBoundingClientRect().bottom - Number(cut ?? 0);
  });
/** How much of an element is drawn: its own opacity times every opacity over it, and nothing if it or anything over it is
 * hidden. */
const shown = (page: Page, part: string) =>
  page.locator(part).first().evaluate((element) => {
    let seen = 1;
    for (let at: Element | null = element; at; at = at.parentElement) {
      const style = getComputedStyle(at);
      seen *= style.visibility === "hidden" ? 0 : Math.min(1, Math.max(0, Number(style.opacity)));
    }
    return seen;
  });
/** A box's middle in the window. */
const middleOf = async (part: Locator) => { const box = (await part.boundingBox())!; return [box.x + box.width / 2, box.y + box.height / 2]; };
/** Where the middle of the triangle is in the window: a point of its render's frame (`OBJECT`), wherever the frame is and
 * whatever its size. */
const triangleAt = async (page: Page) => { const box = (await page.locator(".an-stage .an-object-frame").boundingBox())!; return [box.x + OBJECT.across * box.width, box.y + OBJECT.down * box.height]; };
/** How far two places in the window are apart, in the direction they differ most. */
const apart = (one: number[], other: number[]) => Math.max(Math.abs(one[0] - other[0]), Math.abs(one[1] - other[1]));
/** One of the stage's own numbers (`--shut`, `--lift`, `--rise`), as its script last wrote it. */
const stageSays = (page: Page, name: string) => page.locator(".an-stage").evaluate((stage, name) => Number((stage as HTMLElement).style.getPropertyValue(name) || 0), name);
/** The menu's button and its sheet. */
const menuButton = (page: Page) => page.locator(".an-header .an-menu-toggle");
const menuSheet = (page: Page) => page.getByRole("navigation", { name: "Main navigation" });
/** Opens the menu. A press that comes before the page's script has taken the button over opens nothing: press until it has. */
async function openMenu(page: Page): Promise<void> {
  const toggle = menuButton(page);
  await expect(async () => {
    if ((await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
    await expect(toggle).toHaveAttribute("aria-expanded", "true", { timeout: 500 });
  }).toPass({ timeout: 10_000 });
  await expect(menuSheet(page)).toBeVisible();
}
/** The form's sheet. */
const workSheet = (page: Page) => page.locator("dialog.an-work");

test("the home page is the company's sections in order, under one statement, with nothing to sign up for", async ({ page }) => {
  await seenOpening(page);
  const errors = problems(page);
  await page.goto("/");
  await expect(page).toHaveTitle("Anisotropy | Composites engineering");
  // one statement, the page's only first heading
  await expect(page.locator("h1")).toHaveCount(1);
  await expect(page.locator("#top h1")).toHaveAccessibleName(hero.title.join(" "));
  for (const line of hero.title) await expect(page.locator("#top h1")).toContainText(line);
  // the statement stands alone: no paragraph under it (the lead, 2026-12-22: "we also dont need this")
  await expect(page.locator("#top p:not([aria-hidden])")).toHaveCount(0);
  // the sections, in the page's order, each named by its own heading; after the first window, the screen it opens into
  expect(await page.locator("main#main section[id]").evaluateAll((all) => all.map((section) => section.id))).toEqual([IDS[0], "name", ...IDS.slice(1)]);
  for (const id of IDS) {
    const section = page.locator(`#${id}`);
    const labelled = await section.getAttribute("aria-labelledby");
    expect(labelled, id).toBeTruthy();
    await expect(page.locator(`#${labelled}`), id).toHaveCount(1);
    expect(((await page.locator(`#${labelled}`).textContent()) ?? "").trim().length, id).toBeGreaterThan(0);
  }
  // the name's screen says the word the company is named for, and what it means
  await expect(page.locator("#name")).toHaveAccessibleName(`${material.word.replaceAll("·", "")}: ${material.meaning}`);
  await expect(page.locator("#name .an-name-word")).toHaveText(material.word);
  await expect(page.locator("#name .an-name-meaning")).toContainText(material.meaning);
  // what a client reads for: the repair's steps, the headaches, the services with what comes back, the industries, the team
  await expect(page.locator("#repair .an-walk-step")).toHaveCount(repair.steps.length);
  await expect(page.locator("#problem .an-card")).toHaveCount(problem.headaches.length);
  for (const [index, item] of problem.headaches.entries()) {
    await expect(page.locator("#problem .an-card").nth(index).locator(".an-pain")).toHaveText(item.pain);
    await expect(page.locator("#problem .an-card").nth(index).locator(".an-relief")).toHaveText(item.relief);
  }
  await expect(page.locator("#services .an-panel h3")).toHaveText(services.map((service) => service.name));
  for (const service of services) await expect(page.locator(`#${service.id} .an-deliverables li`)).toHaveText([...service.deliverables]);
  await expect(page.locator("#industries .an-market h3")).toHaveText(industries.map((industry) => new RegExp(industry.name)));
  await expect(page.locator("#team .an-person")).toHaveCount(team.length);
  // one form, in the sheet the page's one button opens, and not seen until it is
  await expect(page.locator("main#main form")).toHaveCount(1);
  await expect(workSheet(page).locator("form")).toHaveCount(1);
  await expect(workSheet(page)).toBeHidden();
  // The pictures carry the page (the lead's review of 2026-12-13): the first window's, the stage's object, one for every
  // step of the repair, every headache, every service and every industry. Each says what it is to a reader who cannot
  // see it. What is in them is the pictures' own business.
  await expect(page.locator(".an-stage .an-object")).toHaveAttribute("role", "img");
  await expect(page.locator(".an-stage .an-object")).toHaveAttribute("aria-label", hero.object);
  const said = (picture: Element) => picture.getAttribute("alt") ?? picture.getAttribute("aria-label") ?? "";
  expect((await page.locator("#top .an-hero-film").locator("img, video").first().evaluate(said)).trim().length).toBeGreaterThan(0);
  const panels = page.locator("#services figure.an-panel-picture");
  await expect(panels).toHaveCount(services.length);
  for (const [index, service] of services.entries()) {
    await expect(page.locator("#services .an-panel").nth(index).locator(".an-panel-caption")).toHaveText(service.caption);
    expect((await panels.nth(index).locator("img, video").first().evaluate(said)).trim().length, service.id).toBeGreaterThan(0);
  }
  await expect(page.locator("#repair figure.an-walk-picture")).toHaveCount(repair.steps.length);
  await expect(page.locator("#repair figure.an-walk-picture").last().locator("figcaption")).toHaveText(repair.analysisNote);
  await expect(page.locator("#problem figure.an-card-picture")).toHaveCount(problem.headaches.length);
  await expect(page.locator("#industries .an-market-picture")).toHaveCount(industries.length);
  // nothing of the page's earlier drawings: no numbered figures, no rail of plies, no row of links in the header, no
  // button in the first window, no band between the sections
  await expect(page.locator(".an-plate, .an-rail, .an-kicker, .an-mono, .an-band, .an-nav, .an-hero-actions, .an-headache, .an-opening")).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Sections" })).toHaveCount(0);
  await expect(main_(page)).not.toContainText(/\bFig\. \d/);
  // The company sells engineering now: no email list, no early access, no demo of a product, no workspace or resources on offer.
  const main = page.locator("main#main");
  await expect(main).not.toContainText(/early access|join the list|sign up|waitlist|request a demo|free trial/i);
  await expect(main.locator("input[type=email]")).toHaveCount(1); // the contact form's own, which sends nothing
  await expect(page.locator("#demo, .home-hero, .product-demo, .early-form, form[action*='join']")).toHaveCount(0);
  await expect(page.locator("a[href^='/workspace'], a[href^='/library'], a[href^='/sources'], a[href^='/calculator'], a[href^='/data'], a[href^='/services'], a[href^='/about']")).toHaveCount(0);
  await scrollThrough(page);
  expect(errors).toEqual([]);
});

test("from the first window to the industries the page stands on the pictures' black, with large pictures; after them it is the light ground again (ADR-0228 amendments 2 and 9)", async ({ page }) => {
  // The lead's second review (2026-12-14): the pictures on black sections read better than black pictures on a light
  // ground. And the reference he gave on 2026-12-22: large rounded picture panels, a grid of markets on black.
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  for (const id of ["repair", "problem", "services", "industries"]) {
    const section = page.locator(`#${id}`);
    await expect(section, id).toHaveCSS("background-color", BLACK);
    await expect(section.locator("h2").first(), id).toHaveCSS("color", SNOW);
    await expect(section, id).toHaveAttribute("data-an-ground", "dark");
  }
  // A service is a panel nearly as wide as the window, with round corners, and its picture fills it; its name stands at
  // the left and what it is on a pane of glass at the right.
  const panels = page.locator("#services .an-panel");
  await expect(panels).toHaveCount(services.length);
  for (const index of services.keys()) {
    const panel = panels.nth(index);
    await panel.evaluate((element) => element.scrollIntoView({ block: "center", behavior: "instant" }));
    const [around, picture, name, more] = await Promise.all([panel, panel.locator(".an-panel-picture"), panel.locator("h3"), panel.locator(".an-panel-more")].map(async (part) => (await part.boundingBox())!));
    expect(around.width, `panel ${index + 1}`).toBeGreaterThan(1440 * 0.94);
    expect(around.height).toBeGreaterThan(900 * 0.7);
    expect(Math.abs(picture.width - around.width)).toBeLessThanOrEqual(3);
    expect(Math.abs(picture.height - around.height)).toBeLessThanOrEqual(3);
    expect(name.x + name.width).toBeLessThan(more.x);
    expect(more.x + more.width).toBeLessThanOrEqual(around.x + around.width);
    expect(Number.parseFloat(await panel.evaluate((element) => getComputedStyle(element).borderTopLeftRadius))).toBeGreaterThanOrEqual(10);
    expect(await panel.locator(".an-panel-more").evaluate((element) => { const style = getComputedStyle(element); return (style.backdropFilter || (style as unknown as { webkitBackdropFilter?: string }).webkitBackdropFilter || "").includes("blur"); })).toBe(true);
    await expect(panel.locator("h3")).toHaveCSS("color", SNOW);
  }
  // The industries are three plots side by side on the black, parted by hairlines, inside the page's margins.
  const plots = await page.locator("#industries .an-market").evaluateAll((all) => all.map((plot) => { const box = plot.getBoundingClientRect(); return { left: Math.round(box.left), right: Math.round(box.right), top: Math.round(box.top), line: getComputedStyle(plot).borderLeftWidth }; }));
  expect(plots).toHaveLength(industries.length);
  expect(new Set(plots.map((plot) => plot.top)).size).toBe(1);
  expect(plots.map((plot) => plot.line)).toEqual(["0px", "1px", "1px"]);
  const title = await page.locator("#industries h2").evaluate((element) => Math.round(element.getBoundingClientRect().left));
  expect(Math.abs(plots[0].left - title)).toBeLessThanOrEqual(1);
  expect(plots[plots.length - 1].right).toBeLessThanOrEqual(1440 - title + 1);
  // after the industries the ground comes back without an edge: a ramp at the section's foot, and the light sections after
  expect(await page.locator("#industries").evaluate((section) => getComputedStyle(section, "::after").backgroundImage)).toMatch(/linear-gradient/);
  await expect(page.locator("#approach")).toHaveCSS("background-color", PAPER);
  for (const id of ["approach", "team", "contact"]) {
    await expect(page.locator(`#${id} h2`).first(), id).toHaveCSS("color", INK);
    await expect(page.locator(`#${id}`), id).not.toHaveAttribute("data-an-ground", "dark");
  }
});

test("the first window is all picture, with the statement split across it and nothing to press; the sign in its corner is only a sign", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  // The picture fills the window, edge to edge, under the header.
  const card = (await page.locator("#top .an-hero-card").boundingBox())!;
  expect([Math.round(card.x), Math.round(card.y), Math.round(card.width), Math.round(card.height)]).toEqual([0, 0, 1440, 900]);
  const film = page.locator("#top .an-hero-film").locator("img, video").first();
  expect(await film.evaluate((picture) => { const box = picture.getBoundingClientRect(); return [Math.round(box.width) >= window.innerWidth, Math.round(box.height) >= window.innerHeight, getComputedStyle(picture).objectFit]; })).toEqual([true, true, "cover"]);
  // The statement is split across it: its first words high at the left, the logo's mark between, its last low at the right.
  await expect.poll(() => page.locator("#top .an-hero-line > span").evaluateAll((all) => all.every((line) => new DOMMatrix(getComputedStyle(line).transform).m42 === 0))).toBe(true);
  const [first, mark, last] = await Promise.all([".an-hero-a", ".an-hero-mark", ".an-hero-b"].map(async (part) => (await page.locator(`#top ${part}`).boundingBox())!));
  expect(first.y).toBeGreaterThanOrEqual(76);
  expect(first.x).toBeLessThan(1440 * 0.1);
  expect(first.y + first.height).toBeLessThanOrEqual(mark.y + mark.height / 2);
  expect(Math.abs(mark.x + mark.width / 2 - 720)).toBeLessThanOrEqual(2);
  expect(last.y).toBeGreaterThanOrEqual(mark.y + mark.height / 2);
  expect(last.x + last.width).toBeGreaterThan(1440 * 0.9);
  expect(last.x + last.width).toBeLessThanOrEqual(1440);
  expect(last.y + last.height).toBeLessThanOrEqual(900);
  await expect(page.locator("#top h1")).toHaveCSS("color", "rgb(255, 255, 255)");
  // Nothing in it is pressed: the page's one button is the header's (the reference of 2026-12-22).
  await expect(page.locator("#top").locator("a, button")).toHaveCount(0);
  // The sign that the page goes on (the lead's review of 2026-12-14, ADR-0228 amendment 4): in the first window's bottom
  // right corner, not a link, and no press reaches it.
  const sign = page.locator(".an-stage .an-scroll");
  await expect(sign).toHaveText(hero.scroll);
  await expect(sign).toHaveAttribute("aria-hidden", "true");
  expect(await sign.evaluate((element) => [element.tagName, element.closest("a, button") !== null, element.querySelector("a, button") !== null, getComputedStyle(element).pointerEvents])).toEqual(["P", false, false, "none"]);
  await expect(sign).toHaveCSS("opacity", "1");
  const words = (await sign.locator("span").boundingBox())!;
  expect(words.x + words.width).toBeGreaterThan(1440 * 0.9);
  expect(words.x + words.width).toBeLessThanOrEqual(1440);
  expect(words.y).toBeGreaterThan(900 * 0.88);
  expect(words.y + words.height).toBeLessThanOrEqual(900);
});

test("the menu lists the page's sections on a sheet at the right, and each takes the page to its section; the footer's links do too", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const places = primaryNav.filter((item) => item.href !== "/#contact");
  const sheet = menuSheet(page);
  await expect(sheet).toBeHidden();
  await expect(menuButton(page)).toHaveText(menu.open);
  await openMenu(page);
  await expect(menuButton(page)).toHaveText(menu.close);
  await expect(sheet.locator(".an-menu-places a")).toHaveText(places.map((item) => item.label));
  expect(await sheet.locator(".an-menu-places a").evaluateAll((links) => links.map((link) => link.getAttribute("href")))).toEqual(places.map((item) => item.href.slice(1)));
  // the sheet stands at the window's right, from its top to its foot, and the page behind it is dimmed
  await expect.poll(async () => { const box = (await sheet.boundingBox())!; return [Math.round(box.x + box.width), Math.round(box.y), Math.round(box.height)]; }).toEqual([1440, 0, 900]);
  // (to the pixel: a box read through the last of the sheet's slide comes in single precision, 580.00006 for 580)
  expect(Math.round((await sheet.boundingBox())!.width)).toBeLessThanOrEqual(580);
  await expect(page.locator(".an-menu-shade")).toHaveCSS("opacity", "1");
  // while it is open the page behind does not scroll: not under the dimmed page, not under the sheet
  for (const x of [300, 1200]) {
    await page.mouse.move(x, 450);
    await page.mouse.wheel(0, 500);
    await page.waitForTimeout(200);
    expect(await page.evaluate(() => window.scrollY), `the wheel at ${x}`).toBe(0);
  }
  await menuButton(page).click();
  await expect(sheet).toBeHidden();
  for (const item of places) {
    const id = item.href.slice(2);
    await openMenu(page);
    await sheet.getByRole("link", { name: item.label, exact: true }).click();
    await expect(sheet, item.label).toBeHidden();
    await expect(page, item.label).toHaveURL(new RegExp(`/#${id}$`));
    await arrivedAt(page, id);
  }
  // the footer's, the contact section among them
  for (const item of primaryNav) {
    const id = item.href.slice(2);
    await page.locator(".an-footer .an-footer-grid").getByRole("link", { name: item.label, exact: true }).click();
    await expect(page, item.label).toHaveURL(new RegExp(`/#${id}$`));
    await arrivedAt(page, id);
    await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "instant" }));
    await page.waitForTimeout(300);
  }
});

/** The page back at its top by the visitor's own scrolling: the address keeps the place it named. */
async function backUp(page: Page): Promise<void> {
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
  await page.waitForTimeout(300);
}

test("a link in the menu or the footer works a second time: a visitor who went to a section and came back up is taken there again", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const sheet = menuSheet(page);
  // on the page itself each is a plain link to the place, which the browser follows as often as it is pressed
  await openMenu(page);
  await expect(sheet.getByRole("link", { name: "Approach", exact: true })).toHaveAttribute("href", "#approach");
  await sheet.getByRole("link", { name: "Approach", exact: true }).click();
  await arrivedAt(page, "approach");
  await backUp(page);
  await openMenu(page);
  await sheet.getByRole("link", { name: "Approach", exact: true }).click();
  await arrivedAt(page, "approach");
  // the footer's, from the page's foot
  const foot = page.locator(".an-footer").getByRole("link", { name: "Team", exact: true });
  await foot.click();
  await arrivedAt(page, "team");
  await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "instant" }));
  await page.waitForTimeout(300);
  await foot.click();
  await arrivedAt(page, "team");
  // on a page kept from before the same links lead to the home page at the place, and the button to its last section
  await page.goto("/library");
  await openMenu(page);
  await expect(menuSheet(page).getByRole("link", { name: "Approach", exact: true })).toHaveAttribute("href", "/#approach");
  await expect(page.locator(".an-header > .an-cta")).toHaveAttribute("href", "/#contact");
  await page.keyboard.press("Escape");
  await page.locator(".an-header > .an-cta").click();
  await expect(page).toHaveURL(/\/#contact$/);
  await arrivedAt(page, "contact");
});

test("\"Let's work\" opens the form over the page, from the header, the menu and the page's last section; Escape, its own button and a press on the dimmed page close it", async ({ page }) => {
  // The lead, 2026-12-22: "instead of join waitlist, will be Let's Work", of the reference's one button, which opens its
  // form over the page.
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const sheet = workSheet(page);
  const talk = page.locator(".an-header > .an-cta");
  await expect(talk).toHaveText(hero.primary.label);
  // without the page's script it is a link to the page's last section
  await expect(talk).toHaveAttribute("href", "#contact");
  await expect(sheet).toBeHidden();
  // from the keyboard: the sheet opens over the page, which stays where it is and keeps its address
  await expect(async () => {
    await talk.focus();
    await page.keyboard.press("Enter");
    await expect(sheet).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 10_000 });
  expect(await sheet.evaluate((dialog) => (dialog as HTMLDialogElement).open && dialog.matches(":modal"))).toBe(true);
  expect(await page.evaluate(() => [window.scrollY, window.location.hash])).toEqual([0, ""]);
  await expect(sheet).toHaveAccessibleName(hero.primary.label);
  await expect(sheet.getByRole("heading", { name: hero.primary.label })).toBeVisible();
  await expect(sheet.locator("form")).toBeVisible();
  // its picture is the first window's triangle, and it is there with the sheet
  await expect.poll(() => sheet.locator("img.an-work-object").evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth > 0)).toBe(true);
  // two cards side by side, inside the window: a black one with what to tell us, and a white one with the form
  const [lead, form] = await Promise.all([".an-work-lead", ".an-work-sheet"].map(async (part) => (await sheet.locator(part).boundingBox())!));
  expect(lead.x).toBeGreaterThanOrEqual(0);
  expect(lead.x + lead.width).toBeLessThanOrEqual(form.x);
  expect(form.x + form.width).toBeLessThanOrEqual(1440);
  expect(Math.max(lead.y + lead.height, form.y + form.height)).toBeLessThanOrEqual(900);
  await expect(sheet.locator(".an-work-lead")).toHaveCSS("background-color", BLACK);
  await expect(sheet.locator(".an-work-sheet")).toHaveCSS("background-color", "rgb(255, 255, 255)");
  // while it is open the page behind does not scroll: not under the dimmed page, not under the cards
  for (const x of [8, 720]) {
    await page.mouse.move(x, 450);
    await page.mouse.wheel(0, 600);
    await page.waitForTimeout(200);
    expect(await page.evaluate(() => window.scrollY), `the wheel at ${x}`).toBe(0);
  }
  // Escape closes it and the focus goes back to the button that opened it
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  await expect(talk).toBeFocused();
  // a press on the button opens it, and its own button closes it
  await talk.click();
  await expect(sheet).toBeVisible();
  await sheet.getByRole("button", { name: menu.close, exact: true }).click();
  await expect(sheet).toBeHidden();
  // a press on the dimmed page closes it; a press inside the cards does not
  await talk.click();
  await expect(sheet).toBeVisible();
  await sheet.locator(".an-work-lead").click({ position: { x: 30, y: 30 } });
  await expect(sheet).toBeVisible();
  await page.mouse.click(12, 450);
  await expect(sheet).toBeHidden();
  // from the menu: the menu gives way to it
  await openMenu(page);
  const inMenu = menuSheet(page).getByRole("link", { name: hero.primary.label });
  await expect(inMenu).toHaveAttribute("href", "#contact");
  await inMenu.click();
  await expect(sheet).toBeVisible();
  await expect(menuSheet(page)).toBeHidden();
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  // from the page's last section, where the button is the page's last word; there it is a link that writes an email
  // until the script has it
  const call = page.locator("#contact .an-call .an-button");
  await call.evaluate((button) => button.scrollIntoView({ block: "center", behavior: "instant" }));
  const brought = await page.evaluate(() => window.scrollY);
  expect(brought).toBeGreaterThan(900);
  await expect(call).toHaveText(hero.primary.label);
  await expect(call).toHaveAttribute("href", /^mailto:/);
  // The button comes in as it enters the window: it rises 26 px to its place. The page does not move for that. (In the
  // checks' WebKit the page's place after the press was 26 px less than a place read while the button was still on its
  // way, on three commits, 2026-12-22. So the place is read at each step, and each step says which it is.)
  await expect.poll(() => call.evaluate((button) => getComputedStyle(button.parentElement!).transform)).toBe("none");
  expect(await page.evaluate(() => window.scrollY), "the page's place once the button has come in, against its place when the button was brought to the window's middle").toBe(brought);
  // The test's runner brings what it is about to press into the window in its own way: the place is read after it has,
  // so what is measured is the press.
  await call.scrollIntoViewIfNeeded();
  const place = await page.evaluate(() => window.scrollY);
  await call.click();
  await expect(sheet).toBeVisible();
  expect(await page.evaluate(() => window.scrollY), `the page's place after the press, against its place before it (${brought} when the button was brought to the window's middle)`).toBe(place);
  expect(new URL(page.url()).pathname).toBe("/");
});

test("the logo takes the home page to its top, and the address gives up the place it named", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/#team");
  await arrivedAt(page, "team");
  // the logo leaves on the way down: a small move up brings it back
  await page.mouse.move(720, 500);
  await wheel(page, -60);
  await expect(page.locator(".an-header .wordmark")).toHaveCSS("opacity", "1");
  await page.locator(".an-header .wordmark").click();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
  await expect(page).toHaveURL(/\/$/);
  await expect(page.locator("#top h1")).toBeVisible();
  // the name at the page's foot does the same
  await page.goto("/#team");
  await arrivedAt(page, "team");
  await page.locator(".an-footer .an-footer-name").click();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
  await expect(page).toHaveURL(/\/$/);
  // from a page kept from before it is the way to the home page
  await page.goto("/library");
  await page.locator(".an-header .wordmark").click();
  await expect(page.locator("#top h1")).toBeVisible();
  expect(new URL(page.url()).pathname).toBe("/");
});

test("the stage's object is the logo's triangle as a studio render, on the stress ground: in the page from the first paint, under the first window's picture, and the mark's size where the mark stood", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const stage = page.locator(".an-stage");
  const object = stage.locator(".an-object");
  const frame = object.locator(".an-object-frame");
  // The render is one of the build's own pictures, in the page as the server sends it (ADR-0228 amendment 6: the lead
  // chose it over the scene drawn live, which is gone). It fills its frame, whose shape is the picture's own.
  const photo = object.locator("img.an-object-photo").first();
  await expect(photo).toHaveAttribute("src", /^\/_next\/static\/media\/tribar-photo\.[\w-]+\.webp$/);
  await expect.poll(() => photo.evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth > 0)).toBe(true);
  await expect(object.locator("canvas, video")).toHaveCount(0);
  expect(await photo.evaluate((image: HTMLImageElement) => image.naturalWidth / image.naturalHeight)).toBeCloseTo(6.1 / 5.7, 2);
  // Under the first window it is not seen: it lies under the picture, where the logo's white mark stands on the
  // picture, and the scroll takes the picture off it.
  await expect(stage).toHaveAttribute("data-frame", "0");
  expect(await pictureCovers(page)).toBe(true);
  await toStage(page, 0.8);
  await expect(stage).toHaveAttribute("data-frame", "1");
  await expect.poll(() => pictureCovers(page)).toBe(false);
  expect(await shown(page, ".an-stage .an-object-frame")).toBe(1);
  expect(await frame.evaluate((element) => getComputedStyle(element).scale)).toMatch(/^(1|none)$/);
  const [around, held] = [(await frame.boundingBox())!, (await photo.boundingBox())!];
  expect(Math.abs(held.width - around.width)).toBeLessThan(1.5);
  expect(Math.abs(held.height - around.height)).toBeLessThan(1.5);
  // The triangle's own middle is the window's, at the height the first window's mark stands, and the triangle is the
  // mark's width, 7% of the window's (the lead, 2026-12-22: the logo "doesnt enlarge or change position"). It is clear
  // of the header, and the word stands under it.
  const box = (await object.boundingBox())!;
  expect(Math.abs(OBJECT.wide * box.width - 1440 * 0.07)).toBeLessThan(1);
  const middle = await triangleAt(page);
  expect(apart(middle, [720, 900 * 0.46])).toBeLessThanOrEqual(1);
  expect(box.y).toBeGreaterThanOrEqual(76);
  const word = (await page.locator("#name .an-name-word").boundingBox())!;
  expect(word.y + word.height).toBeLessThanOrEqual(900);
  expect(word.y).toBeGreaterThanOrEqual(box.y + box.height);
  // Round it there is nothing but the screen's ground (the lead, 2026-12-22, of the stress drawn round a hole of the
  // triangle's shape: "why is it like a dog bone shape", and the screen "should be the same type of dynamic stress
  // background from intro loading"): the plot's blue, a faint mesh over it, and two bands of the scale going round.
  await expect(object.locator("img.an-object-field")).toHaveCount(0);
  const ground = page.locator("#name > .an-ground");
  await expect(ground).toHaveCount(1);
  await expect(ground).toHaveAttribute("aria-hidden", "true");
  expect(await ground.evaluate((element) => getComputedStyle(element).backgroundImage)).toMatch(PLOT_GROUND);
  expect(await ground.evaluate((element) => getComputedStyle(element, "::after").backgroundImage)).toMatch(MESH);
  const bands = ground.locator("> i");
  await expect(bands).toHaveCount(2);
  expect(await bands.evaluateAll((all) => all.map((band) => { const style = getComputedStyle(band); return [style.animationName, style.animationDuration, style.animationIterationCount]; }))).toEqual([["an-wave-round", "20s", "infinite"], ["an-wave-round", "20s", "infinite"]]);
  // a band is moved and faded, and never redrawn: what goes on it changes its transform and its opacity alone
  expect(await ground.evaluate((element) => [...new Set(element.getAnimations({ subtree: true }).flatMap((animation) => (animation.effect as KeyframeEffect).getKeyframes().flatMap((frame) => Object.keys(frame))))].filter((key) => !["offset", "computedOffset", "easing", "composite"].includes(key)).sort())).toEqual(["opacity", "transform"]);
  const going = () => bands.evaluateAll((all) => all.map((band) => getComputedStyle(band).animationPlayState));
  expect(await going()).toEqual(["running", "running"]);
  // Back at the first window the picture is over the triangle again, and the bands rest under it.
  await toStage(page, 0);
  await expect(stage).toHaveAttribute("data-frame", "0");
  await expect.poll(() => pictureCovers(page)).toBe(true);
  await expect.poll(going).toEqual(["paused", "paused"]);
});

test("the triangle leans to the pointer as one picture, the light goes over it with the pointer, and it never turns", async ({ page }) => {
  // The lead, 2026-12-14: "why is it split? its a penrose triangle so its all connected", and of the turn: "get rid of
  // it". On the card where he chose the render he was told the light would glide over the carbon with the cursor.
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const stage = page.locator(".an-stage");
  const object = page.locator(".an-stage .an-object");
  const tilt = object.locator(".an-object-tilt");
  const lean = () => object.evaluate((element) => ["--lean-x", "--lean-y"].map((name) => Number((element as HTMLElement).style.getPropertyValue(name) || 0)));
  /** The picture's turn in the screen's own plane, in degrees: nothing but a lean out of that plane is ever asked of it. */
  const flatTurn = () => tilt.evaluate((element) => { const at = new DOMMatrix(getComputedStyle(element).transform); return Math.abs(Math.atan2(at.m12, at.m11) * 180 / Math.PI); });
  // The four pictures of the light moved each way are over the first, inside what leans, each one of the build's own.
  const lights = tilt.locator("img.an-object-light");
  await expect(lights).toHaveCount(4);
  for (const side of ["left", "right", "up", "down"]) {
    const light = tilt.locator(`img.an-object-light[data-light="${side}"]`);
    await expect(light).toHaveAttribute("src", new RegExp(`^/_next/static/media/tribar-photo-${side}\\.[\\w-]+\\.webp$`));
    await expect.poll(() => light.evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth > 0)).toBe(true);
  }
  const lit = () => lights.evaluateAll((all) => Object.fromEntries(all.map((light) => [(light as HTMLElement).dataset.light, Number(getComputedStyle(light).opacity)])));
  // on the name's screen, where the triangle is seen
  await toStage(page, 0.8);
  await expect(stage).toHaveAttribute("data-frame", "1");
  await expect.poll(() => stageSays(page, "--rise")).toBe(1);
  // the pointer in the window's bottom right corner: the picture leans that way, whole, and the light is there
  for (let move = 0; move < 14; move++) {
    await page.mouse.move(1380 + (move % 2), 850);
    await page.waitForTimeout(60);
  }
  await expect.poll(async () => (await lean())[0]).toBeGreaterThan(0.3);
  expect((await lean())[1]).toBeGreaterThan(0.2);
  expect(Math.abs(await tilt.evaluate((element) => new DOMMatrix(getComputedStyle(element).transform).m13))).toBeGreaterThan(0.005);
  expect(await flatTurn()).toBeLessThan(0.5);
  await expect.poll(async () => (await lit()).right).toBeGreaterThan(0.25);
  let light = await lit();
  expect(light.down).toBeGreaterThan(0.15);
  // the top left corner: the light has crossed to the other side
  for (let move = 0; move < 30; move++) {
    await page.mouse.move(40 + (move % 2), 60);
    await page.waitForTimeout(60);
  }
  await expect.poll(async () => (await lit()).left).toBeGreaterThan(0.25);
  light = await lit();
  expect(light.up).toBeGreaterThan(0.15);
  expect(light.right).toBe(0);
  expect(light.down).toBe(0);
  // left alone the picture settles back into the logo, and the light only wanders a little
  await expect.poll(lean, { timeout: 8_000 }).toEqual([0, 0]);
  for (const share of Object.values(await lit())) expect(share).toBeLessThanOrEqual(0.4);
  // The light is drawn only while the triangle is seen: under the first window nothing is asked of it, and back on the
  // name's screen it goes on again.
  await toStage(page, 0);
  await expect(stage).toHaveAttribute("data-frame", "0");
  await expect.poll(() => stageSays(page, "--rise")).toBe(0);
  expect(await flatTurn()).toBeLessThan(0.5);
  await toStage(page, 0.8);
  await expect.poll(() => stageSays(page, "--rise")).toBe(1);
  for (let move = 0; move < 14; move++) {
    await page.mouse.move(1380 + (move % 2), 850);
    await page.waitForTimeout(60);
  }
  await expect.poll(async () => (await lit()).right).toBeGreaterThan(0.25);
});

test("the first stage is held, not scrolled like an article: the first window's picture shrinks and leaves through the window's top, the logo's triangle stays as it stood, white over the picture and carbon under it, the name's words come up to it, and then the page scrolls on", async ({ page }) => {
  // The lead's review of 2026-12-14 (ADR-0228 amendment 4): a transition between the first two, not one long page. The
  // reference he gave on 2026-12-22, where the first picture shrinks away and the mark stands where it went (amendment
  // 9). And of the first build of that, the same day (amendment 11): "for any part of the triangle still against the
  // hero background, it should be white outline style, and for any below and against the gradient background, should be
  // the CF style."; "please ensure the logo doesnt enlarge or change position, it should remain in same spot and at same
  // size, and the text should float up towards it underneath. not the other way around."; and, where the blue went to
  // black with the name left standing, "it should be more fluid and transitional".
  await seenOpening(page);
  const errors = problems(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const stage = page.locator(".an-stage");
  const card = page.locator("#top .an-hero-card");
  const mark = page.locator("#top .an-hero-mark");
  const frame = page.locator(".an-stage .an-object-frame");
  const tops = () => Promise.all(["#top", "#name", ".an-stage-pin"].map((part) => page.locator(part).evaluate((element) => Math.round(element.getBoundingClientRect().top))));
  /** How much of the name's words is drawn, and how far down the window they stand. */
  const words = () => page.locator("#name .an-name-words").evaluate((element) => [Number(getComputedStyle(element).opacity), Math.round(element.getBoundingClientRect().top)]);
  /** How far down from its place each of the name's lines is drawn, beyond what the whole of them is. */
  const apartLines = () => page.locator("#name .an-name-words > *").evaluateAll((all) => all.map((line) => Number.parseFloat(getComputedStyle(line).translate.split(" ")[1] ?? "0")));
  /** Whether either triangle is turned, made larger or smaller, moved or faded. */
  const changed = () => page.evaluate(() => [".an-hero-mark", ".an-object-frame"].map((part) => { const style = getComputedStyle(document.querySelector(`.an-stage ${part}`)!); return style.rotate !== "none" || style.scale !== "none" || style.transform !== "none" || style.opacity !== "1"; }));
  const said = async (name: string, value: number) => expect.poll(async () => Math.abs((await stageSays(page, name)) - value)).toBeLessThan(0.02);
  const foot = async () => { const box = (await card.boundingBox())!; return box.y + box.height; };

  // The first window stands: its picture fills the window, the statement is read, and nothing of the name's screen is
  // seen. The pinned window is the window and, under its foot, the run to black.
  await expect(stage).toHaveAttribute("data-frame", "0");
  await expect.poll(() => stageSays(page, "--shut")).toBe(0);
  await expect.poll(() => shown(page, "#top .an-hero-a")).toBe(1);
  expect((await words())[0]).toBe(0);
  expect(await tops()).toEqual([0, 0, 0]);
  expect((await card.boundingBox())!.width).toBe(1440);
  expect(await page.locator(".an-stage-pin").evaluate((pin) => pin.getBoundingClientRect().height)).toBeGreaterThan(900 * 1.4);
  // The white mark is in the window's middle, whole. The carbon triangle is under the picture at the very same place,
  // and it is the mark's width.
  const stood = await middleOf(mark);
  expect(apart(stood, [720, 900 * 0.46])).toBeLessThanOrEqual(1);
  expect(apart(await triangleAt(page), stood)).toBeLessThanOrEqual(1.5);
  const wide = (await frame.boundingBox())!.width;
  const drawn = (await mark.boundingBox())!;
  expect(Math.abs(drawn.width - OBJECT.wide * wide)).toBeLessThan(1.5);
  expect(await pictureCovers(page)).toBe(true);
  expect(await markCut(page)).toBe(900);
  expect(await changed()).toEqual([false, false]);
  // the picture is over the carbon triangle and under the white one
  expect(await page.evaluate(() => [".an-object-frame", ".an-hero-card", ".an-hero-title"].map((part) => getComputedStyle(document.querySelector(`.an-stage ${part}`)!).zIndex))).toEqual(["0", "1", "3"]);

  // A fifth of the way: the window has not moved off the stage. The picture has shrunk toward its middle and its foot
  // has come up, the statement has gone, and the triangle is as it was: the picture still covers the carbon one.
  await toStage(page, 0.2);
  const fifth = stageAt(0.2);
  await said("--shut", fifth.shut);
  await said("--lift", fifth.lift);
  expect(await tops()).toEqual([0, 0, 0]);
  await expect(stage).toHaveAttribute("data-frame", "0");
  await expect.poll(() => shown(page, "#top .an-hero-a")).toBe(0);
  await expect.poll(() => shown(page, ".an-stage .an-scroll")).toBe(0);
  const shrunk = (await card.boundingBox())!;
  expect(Math.abs(shrunk.width - 1440 * (1 - fifth.shut * 0.4))).toBeLessThan(30);
  expect(Math.abs(shrunk.x + shrunk.width / 2 - 720)).toBeLessThanOrEqual(2);
  expect(Math.abs(shrunk.y + shrunk.height - 900 * pictureFoot(fifth.shut, fifth.lift))).toBeLessThan(20);
  expect(Number.parseFloat(await card.evaluate((element) => getComputedStyle(element).borderTopLeftRadius))).toBeGreaterThan(0);
  expect(apart(await middleOf(mark), stood)).toBeLessThanOrEqual(1);
  expect(apart(await triangleAt(page), stood)).toBeLessThanOrEqual(1.5);
  expect(await pictureCovers(page)).toBe(true);
  expect(await changed()).toEqual([false, false]);

  // Where the picture's foot is half way up the triangle: the white mark is drawn down to that edge and no further, and
  // under the edge it is the carbon triangle that is seen, the picture no longer over all of it. Neither has moved,
  // grown or faded.
  let [before, after]: number[] = [STAGE.lift[0], STAGE.lift[1]];
  for (let step = 0; step < 40; step++) {
    const middle = (before + after) / 2;
    const at = stageAt(middle);
    if (pictureFoot(at.shut, at.lift) > 0.46) before = middle; else after = middle;
  }
  await toStage(page, after);
  await said("--lift", stageAt(after).lift);
  await expect.poll(async () => Math.abs((await foot()) - 900 * 0.46)).toBeLessThan(8);
  const edge = await foot();
  expect(Math.abs((await markCut(page)) - edge)).toBeLessThanOrEqual(1.5);
  expect(edge).toBeGreaterThan(drawn.y + drawn.height * 0.2);
  expect(edge).toBeLessThan(drawn.y + drawn.height * 0.8);
  expect(await pictureCovers(page)).toBe(false);
  await expect(card).toBeVisible();
  expect(apart(await middleOf(mark), stood)).toBeLessThanOrEqual(1);
  expect(apart(await triangleAt(page), stood)).toBeLessThanOrEqual(1.5);
  expect(Math.abs((await frame.boundingBox())!.width - wide)).toBeLessThan(0.5);
  expect(await changed()).toEqual([false, false]);
  expect((await words())[0]).toBe(0);
  await expect(stage).toHaveAttribute("data-frame", "0");

  // Where the picture has gone: it is out of the window and not drawn, nothing of the white mark is left, and the carbon
  // triangle stands alone on the ground. The name's words are on their way up from below.
  await toStage(page, STAGE.gone);
  await expect(stage).toHaveAttribute("data-frame", "1");
  await expect.poll(() => stageSays(page, "--lift")).toBe(1);
  await expect(card).toBeHidden();
  expect(await markCut(page)).toBeLessThanOrEqual(0);
  expect(await pictureCovers(page)).toBe(false);
  await said("--rise", stageAt(STAGE.gone).rise);
  const rising = await words();
  expect(rising[0]).toBeGreaterThan(0.5);
  // each line after the first is a little further down still, so they close up as they arrive
  const open = await apartLines();
  expect(open[0]).toBe(0);
  expect(open[1]).toBeGreaterThan(1);
  expect(open[2]).toBeGreaterThan(open[1] + 1);

  // Further: the name's screen. The triangle is where the mark stood and the mark's size, and the word and what it means
  // stand close under it, in white on the ground. Nothing has gone to black: the run to black is under the window's foot.
  await toStage(page, 0.8);
  await expect.poll(() => stageSays(page, "--rise")).toBe(1);
  const risen = await words();
  expect(risen[0]).toBe(1);
  expect(rising[1]).toBeGreaterThan(risen[1] + 40);
  const under = risen[1] - (drawn.y + drawn.height);
  expect(under).toBeGreaterThanOrEqual(8);
  expect(under).toBeLessThan(60);
  expect(await apartLines()).toEqual([0, 0, 0]);
  expect(await tops()).toEqual([0, 0, 0]);
  expect(apart(await triangleAt(page), stood)).toBeLessThanOrEqual(1.5);
  expect(Math.abs((await frame.boundingBox())!.width - wide)).toBeLessThan(0.5);
  expect(await changed()).toEqual([false, false]);
  await expect(page.locator("#name .an-name-word")).toHaveCSS("color", WHITE);
  const run = await page.locator("#name").evaluate((element) => { const style = getComputedStyle(element, "::after"); return { top: Number.parseFloat(style.top), opacity: style.opacity, image: style.backgroundImage }; });
  expect(run.top).toBeGreaterThanOrEqual(900 * 0.88);
  expect(run.opacity).toBe("1");
  expect(run.image).toMatch(/^linear-gradient\(rgba\(0, 0, 0, 0\) 0%, .*rgb\(0, 0, 0\) \d+%\)$/);

  // The stage's end, and on: the stage lets go and the page scrolls on. The triangle and the words go up with the page,
  // the run to black comes into the window under them, and the next section follows it with nothing between.
  await toStage(page, 1);
  await expect.poll(tops).toEqual([0, 0, 0]);
  await page.evaluate(() => window.scrollBy({ top: 450, behavior: "instant" }));
  await expect.poll(tops).toEqual([-450, -450, -450]);
  expect(apart(await triangleAt(page), [stood[0], stood[1] - 450])).toBeLessThanOrEqual(1.5);
  expect((await words())[1]).toBe(risen[1] - 450);
  await expect(stage).toHaveAttribute("data-frame", "1");
  expect(await stageSays(page, "--rise")).toBe(1);
  const [ends, next] = await Promise.all(["#name", "#repair"].map((part) => page.locator(part).evaluate((element) => element.getBoundingClientRect())));
  expect(ends.bottom).toBeGreaterThan(900);
  expect(Math.abs(next.top - ends.bottom)).toBeLessThanOrEqual(1);

  // Back up, and the frames come back the way they went.
  await toStage(page, 0.2);
  await expect(stage).toHaveAttribute("data-frame", "0");
  await expect.poll(async () => (await words())[0]).toBe(0);
  await toStage(page, 0);
  await expect.poll(() => stageSays(page, "--shut")).toBe(0);
  await expect.poll(() => shown(page, "#top .an-hero-a")).toBe(1);
  await expect.poll(async () => (await card.boundingBox())!.width).toBe(1440);
  await expect.poll(() => pictureCovers(page)).toBe(true);
  expect(await markCut(page)).toBe(900);
  expect(errors).toEqual([]);
});

test("the header has no bar on the public page: its logo and controls take the light ink over the dark grounds and the dark ink over the light ones", async ({ page }) => {
  // The lead's review of 2026-12-14 (ADR-0228 amendment 4) asked for a black bar over the black sections; since the
  // reference of 2026-12-22 the header has no bar at all (amendment 9), and it is its ink that follows the ground.
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const header = page.locator(".an-header");
  const logo = header.locator(".wordmark");
  const button = header.locator("> .an-cta");
  await expect(header).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  const light = async (where: string) => {
    await expect(header, where).toHaveAttribute("data-ground", "dark");
    await expect(logo, where).toHaveCSS("color", SNOW);
    await expect(menuButton(page), where).toHaveCSS("color", SNOW);
    // the button is turned over: light, with the ink's words
    await expect(button, where).toHaveCSS("background-color", PAPER);
    await expect(button, where).toHaveCSS("color", INK);
  };
  const dark = async (where: string) => {
    await expect(header, where).not.toHaveAttribute("data-ground", "dark");
    await expect(logo, where).toHaveCSS("color", INK);
    await expect(menuButton(page), where).toHaveCSS("color", INK);
    await expect(button, where).toHaveCSS("background-color", INK);
    await expect(button, where).toHaveCSS("color", PAPER);
  };
  // Over the first window's picture it is the light ink, and it stays the light ink over the plot's blue the picture
  // leaves behind it.
  await light("the first window");
  await toStage(page, 0.3);
  await light("the stage, as the picture leaves");
  await toStage(page, 0.8);
  await light("the name's screen");
  await toStage(page, 0);
  await light("the first window again");
  /** The page is put a little under a section's top. */
  const over = (id: string) => page.locator(`#${id}`).evaluate((section) => window.scrollTo({ top: section.getBoundingClientRect().top + window.scrollY + 300, behavior: "instant" }));
  for (const id of ["repair", "problem", "services", "industries"]) {
    await over(id);
    await light(id);
  }
  for (const id of ["approach", "team", "contact"]) {
    await over(id);
    await dark(id);
  }
  // through all of it the header has stayed where it is, with no ground of its own
  await expect(header).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  expect(await header.evaluate((element) => [getComputedStyle(element).position, Math.round(element.getBoundingClientRect().top)])).toEqual(["fixed", 0]);
});

test("the page's colour is an analysis's scale: a line under a title's last words and along the button's foot, and a stress plot's blue under the triangle", async ({ page }) => {
  // The lead, 2026-12-22: "for our color, instead of blue, lets use the spectrum as seen in stress analysis", and of how
  // loud: "I dont want it to be too strong and bold". Later the same day, of the screen the first window opens into:
  // "and this background can be the stress gradient we been using".
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const title = page.locator("#an-services-title");
  await title.evaluate((element) => element.scrollIntoView({ block: "center", behavior: "instant" }));
  await expect(title).toHaveAttribute("data-in", "");
  const run = title.locator(".an-accent-run");
  await expect(run).toHaveText(servicesIntro.accent);
  // the words themselves are the title's ink, whole; the scale is a thin line under them, drawn in after they are
  const line = () => run.evaluate((element) => { const style = getComputedStyle(element); return { image: style.backgroundImage, size: style.backgroundSize, repeat: style.backgroundRepeat, fill: style.webkitTextFillColor, colour: style.color, tall: element.getBoundingClientRect().height }; });
  await expect.poll(async () => (await line()).size.split(" ")[0]).toBe("100%");
  const drawn = await line();
  expect(drawn.image).toMatch(/^linear-gradient\(90deg, rgb\(142, 77, 242\) 0%.*rgb\(207, 61, 44\) 100%\)$/);
  expect(drawn.repeat).toBe("no-repeat");
  expect(drawn.colour).toBe(SNOW);
  expect(drawn.fill).toBe(SNOW);
  const thick = Number.parseFloat(drawn.size.split(" ")[1]);
  expect(thick).toBeGreaterThanOrEqual(2);
  expect(thick).toBeLessThanOrEqual(4);
  expect(thick).toBeLessThan(drawn.tall * 0.1);
  // the header's button: solid, with the scale along its foot, two pixels of it
  const foot = await page.locator(".an-header > .an-cta").evaluate((button) => { const style = getComputedStyle(button, "::after"); return { image: style.backgroundImage, tall: style.height }; });
  expect(foot.image).toMatch(/linear-gradient\(90deg, rgb\(142, 77, 242\)/);
  expect(foot.tall).toBe("2px");
  // the plot's blue is a ground, the name's screen's (and the opening's): no word, no rule and no control on the page is
  // that blue, as the links and the buttons once were
  expect(await page.locator("#name > .an-ground").evaluate((element) => getComputedStyle(element).backgroundImage)).toMatch(PLOT_GROUND);
  expect(await page.evaluate((plot) => [...document.querySelectorAll("body *")].filter((element) => { const style = getComputedStyle(element); return [style.color, style.backgroundColor, style.borderTopColor].includes(plot); }).length, PLOT)).toBe(0);
});

test("text comes in: the statement line by line when the page opens, a section's title word by word when it enters the window", async ({ page }) => {
  // The lead's review of 2026-12-14 (ADR-0228 amendment 4): "can we also have text animate in upon scroll and refresh?"
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  // the statement: each line behind a mask of its own, brought up by the page's opening, and at rest after it
  const lines = page.locator("#top h1 .an-hero-line");
  await expect(lines).toHaveCount(hero.title.length);
  expect(await lines.evaluateAll((all) => all.map((line) => getComputedStyle(line).clipPath !== "none"))).toEqual(hero.title.map(() => true));
  expect(await lines.locator("> span").evaluateAll((all) => all.map((line) => getComputedStyle(line).animationName))).toEqual(hero.title.map(() => "an-line-rise"));
  await expect.poll(() => lines.locator("> span").evaluateAll((all) => all.every((line) => new DOMMatrix(getComputedStyle(line).transform).m42 === 0))).toBe(true);
  // a section's title: said whole to a reader that speaks it, drawn as its words
  const title = page.locator("#an-services-title");
  const said = (await title.getAttribute("aria-label")) ?? "";
  expect(said.trim().length).toBeGreaterThan(0);
  await expect(title).toHaveText(said);
  await expect(title.locator("> span")).toHaveAttribute("aria-hidden", "true");
  const words = title.locator(".an-word > span");
  await expect(words).toHaveCount(said.split(" ").length);
  // far below the window its words wait under their line
  expect(await words.first().evaluate((word) => new DOMMatrix(getComputedStyle(word).transform).m42)).toBeGreaterThan(10);
  await title.evaluate((element) => element.scrollIntoView({ block: "center", behavior: "instant" }));
  await expect(title).toHaveAttribute("data-in", "");
  await expect.poll(() => words.evaluateAll((all) => all.every((word) => new DOMMatrix(getComputedStyle(word).transform).m42 === 0))).toBe(true);
  await expect(title).toHaveCSS("opacity", "1");
});

test("a refresh draws no word before its turn: the words wait from the first paint, before the page's script has run", async ({ page }) => {
  // The lead's recording of 2026-12-14 (ADR-0228 amendment 5): "the text that animates here on this page glitches". The
  // words were hidden for their entrance by the page's script, after the browser had drawn them over the hero. Here the
  // page's own script is kept from arriving, so the page stands as the browser first draws it.
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.route(/\/_next\/static\/chunks\/.*\.js(\?.*)?$/, (route) => route.abort());
  await page.goto("/", { waitUntil: "domcontentloaded" });
  const root = page.locator("html");
  await expect(root).toHaveClass(/(^| )an-js( |$)/);
  expect(await root.getAttribute("data-an-live")).toBeNull();
  // the first window stands, and the name's screen, which shares its place on a wide window, is not drawn under it
  await expect.poll(() => shown(page, "#top .an-hero-a")).toBe(1);
  const name = () => page.locator("#name .an-name-words").evaluate((words) => Number(getComputedStyle(words).opacity));
  expect(await name()).toBe(0);
  expect(await pictureCovers(page)).toBe(true);
  expect(await page.locator(".an-stage-pin").evaluate((pin) => getComputedStyle(pin).position)).toBe("sticky");
  expect(await page.locator("#an-services-title .an-word > span").first().evaluate((word) => new DOMMatrix(getComputedStyle(word).transform).m42)).toBeGreaterThan(10);
  // If the script never comes, nothing stays hidden: after a wait the page is the plain one, every word in a plain run.
  await expect(root).not.toHaveClass(/an-js/, { timeout: 12_000 });
  expect(await page.locator(".an-stage-pin").evaluate((pin) => getComputedStyle(pin).position)).not.toBe("sticky");
  await expect.poll(name).toBe(1);
  await expect.poll(() => pictureCovers(page)).toBe(false);
  expect(await shown(page, ".an-stage .an-object-frame")).toBe(1);
  expect(await page.locator("#an-services-title .an-word > span").first().evaluate((word) => getComputedStyle(word).transform)).toBe("none");
});

test("the page's own script takes the words' entrance over and leaves the mark that hides them in place", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const root = page.locator("html");
  await expect(root).toHaveAttribute("data-an-live", "");
  await expect(root).toHaveClass(/(^| )an-js( |$)/);
  await expect(root).not.toHaveClass(/an-arming/);
  // refreshed in the middle of the stage, the frame that stands there is drawn and the first window's sign is not
  await toStage(page, 0.8);
  await expect(page.locator(".an-stage")).toHaveAttribute("data-frame", "1");
  const place = await page.evaluate(() => window.scrollY);
  // A browser puts a refreshed page back where it was. WebKit as the checks run it did not (2026-12-14, on ff3fcda and
  // 31cd0b0: five seconds after the reload the page was not within a pixel of its place and the stage showed the hero's
  // frame), so the test does that part itself, the same way in every browser: the browser's own putting back is turned
  // off, and the page is put at its place as soon as its document has been read, which is before the page's script runs
  // or as it does. What the page then draws is what is tested.
  await page.addInitScript((top) => {
    history.scrollRestoration = "manual";
    const seen: string[] = [];
    (window as unknown as { placesSeen: string[] }).placesSeen = seen;
    const note = (what: string) => seen.push(`${what} ${Math.round(window.scrollY)}`);
    document.addEventListener("DOMContentLoaded", () => {
      window.scrollTo({ top, behavior: "instant" });
      note("read");
    }, { once: true });
    window.addEventListener("load", () => note("load"), { once: true });
    window.addEventListener("scroll", () => { if (seen.length < 12) note("scroll"); }, { passive: true });
  }, place);
  await page.evaluate(() => { history.scrollRestoration = "manual"; });
  await page.reload();
  // one sentence, so a run that fails says where the page was, what frame stood and what the page had been through
  const after = () =>
    page.evaluate((was) => {
      const frame = document.querySelector<HTMLElement>(".an-stage")!.dataset.frame;
      if (Math.abs(window.scrollY - was) <= 1 && frame === "1") return "in place, frame 1";
      return `at ${Math.round(window.scrollY)} for ${Math.round(was)}, frame ${frame}; seen: ${(window as unknown as { placesSeen?: string[] }).placesSeen?.join(", ")}`;
    }, place);
  await expect.poll(after).toBe("in place, frame 1");
  await expect.poll(() => shown(page, "#name .an-name-word")).toBe(1);
  await expect.poll(() => shown(page, "#top .an-hero-card")).toBe(0);
  await expect.poll(() => shown(page, ".an-stage .an-scroll")).toBe(0);
});

test("the logo's triangle and its name stand a little apart in the header", async ({ page }) => {
  // The lead, 2026-12-14: "add lil space between triangle and ANISOTROPY, it seems too close".
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const logo = page.locator(".an-header .wordmark");
  const [mark, name] = [(await logo.locator(".brand-mark").boundingBox())!, (await logo.locator(".brand-name").boundingBox())!];
  const gap = name.x - (mark.x + mark.width);
  expect(gap).toBeGreaterThanOrEqual(mark.height * 0.4);
  expect(gap).toBeLessThanOrEqual(mark.height * 0.55);
});

test("the repair plays with the scroll: the section holds the window, its photographs fill it, the step in play is the one set large, and a press on a step goes to it", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const track = page.locator("#repair .an-walk-track");
  await expect(track).toHaveAttribute("data-live", "");
  const steps = page.locator("#repair .an-walk-step");
  const playing = () => steps.evaluateAll((all) => all.map((step, index) => (step.hasAttribute("data-on") ? index : -1)).filter((index) => index >= 0));
  // At the section's top the first step plays, alone, and its picture is the one shown. A track's top can fall between
  // two pixels and WebKit scrolls to the whole pixel below, short of the track: the stage is then not yet held. So the
  // window is put on the first whole pixel inside the track, in every browser.
  await track.evaluate((element) => window.scrollTo({ top: Math.ceil(element.getBoundingClientRect().top + window.scrollY), behavior: "instant" }));
  await expect.poll(playing).toEqual([0]);
  await expect(track).toHaveAttribute("data-step", "0");
  await expect(page.locator("#repair .an-walk-picture[data-on]")).toHaveCount(1);
  await expect(steps.nth(0).getByRole("button")).toHaveAttribute("aria-current", "step");
  // the stage fills the window and stays in it while the track passes, and the photograph fills the stage
  const stage = page.locator("#repair .an-walk-stage");
  expect(await stage.evaluate((element) => { const box = element.getBoundingClientRect(); return [Math.round(box.top), Math.round(box.height) >= window.innerHeight - 1]; })).toEqual([0, true]);
  const picture = (await page.locator("#repair .an-walk-picture[data-on]").boundingBox())!;
  expect([Math.round(picture.x), Math.round(picture.y), Math.round(picture.width), Math.round(picture.height)]).toEqual([0, 0, 1440, 900]);
  // the step in play has its name set large, and what it is stands on a pane of glass at the window's right
  const sizes = () => steps.locator("h3").evaluateAll((all) => all.map((name) => Number.parseFloat(getComputedStyle(name).fontSize)));
  await expect.poll(async () => { const now = await sizes(); return now[0] > 2 * now[1]; }).toBe(true);
  const glass = steps.nth(0).locator("p");
  await expect(glass).toContainText(repair.steps[0].text);
  await expect.poll(() => glass.evaluate((element) => Number(getComputedStyle(element).opacity))).toBe(1);
  const pane = (await glass.boundingBox())!;
  expect(pane.x).toBeGreaterThan(1440 * 0.6);
  expect(pane.x + pane.width).toBeLessThanOrEqual(1440);
  for (const other of [1, 2, 3, 4]) await expect(steps.nth(other).locator("p")).toHaveCSS("opacity", "0");
  // the ring round the step's number fills as the step plays
  const through = () => track.evaluate((element) => Number((element as HTMLElement).style.getPropertyValue("--step-p")));
  const before = await through();
  await wheel(page, 200);
  await expect.poll(through).toBeGreaterThan(before);
  await expect.poll(playing).toEqual([0]);
  // a press on a later step takes the page to where it plays
  const last = repair.steps.length - 1;
  await steps.nth(last).getByRole("button", { name: repair.steps[last].name }).click();
  await expect.poll(playing).toEqual([last]);
  expect(await stage.evaluate((element) => Math.round(element.getBoundingClientRect().top))).toBe(0);
  await expect(page.locator("#repair .an-walk-picture").nth(last)).toHaveAttribute("data-on", "");
  // over the last photograph the analysis is drawn, and the note says it is one
  await expect(page.locator("#repair .an-walk-picture").nth(last).locator("img.an-walk-analysis")).toHaveCount(1);
  await expect(page.locator("#repair .an-walk-picture").nth(last).locator("figcaption")).toBeVisible();
  // and the scroll back up plays it backwards
  await steps.nth(1).getByRole("button", { name: repair.steps[1].name }).click();
  await expect.poll(playing).toEqual([1]);
});

test("the problem's headaches are cards, one at a time: they turn by themselves, a pointer over them or the focus inside holds the one that stands, and a dot or the button picks one", async ({ page }) => {
  // The lead, 2026-12-14, of the four together: "theres just too much text here" (ADR-0228 amendment 5), and his choice
  // of the same day, "A picture for each problem" (amendment 7).
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const box = page.locator("#problem .an-cards-box");
  await expect(box).toHaveAttribute("data-live", "");
  const cards = box.locator(".an-card");
  const standing = () => cards.evaluateAll((all) => all.map((card, index) => (card.hasAttribute("data-on") ? index : -1)).filter((index) => index >= 0));
  const ring = () => box.evaluate((element) => Number((element as HTMLElement).style.getPropertyValue("--turn-p") || 0));
  await expect.poll(standing).toEqual([0]);
  // out of the window nothing turns
  expect(await ring()).toBe(0);
  await box.evaluate((element) => element.scrollIntoView({ block: "center", behavior: "instant" }));
  // the card that stands is the one that is seen, whole in the window, with its picture behind its words; the others are
  // not seen and are kept from a reader
  const seen = () => cards.evaluateAll((all) => all.map((card) => { const style = getComputedStyle(card); return style.visibility === "visible" && Number(style.opacity) === 1; }));
  await expect.poll(seen).toEqual([true, false, false, false]);
  expect(await cards.evaluateAll((all) => all.map((card) => card.getAttribute("aria-hidden")))).toEqual([null, "true", "true", "true"]);
  const first = (await cards.nth(0).boundingBox())!;
  expect(first.y).toBeGreaterThanOrEqual(0);
  expect(first.y + first.height).toBeLessThanOrEqual(900);
  expect(first.width).toBeGreaterThan(1440 * 0.4);
  const picture = (await cards.nth(0).locator(".an-card-picture").boundingBox())!;
  expect(Math.abs(picture.width - first.width)).toBeLessThanOrEqual(3);
  expect(Math.abs(picture.height - first.height)).toBeLessThanOrEqual(3);
  await expect(cards.nth(0).locator(".an-pain")).toHaveText(problem.headaches[0].pain);
  // the statement stands beside them, at the left
  const title = (await page.locator("#an-problem-title").boundingBox())!;
  expect(title.x + title.width).toBeLessThanOrEqual(first.x);
  // in the window its turn runs: the ring round its dot fills
  const dots = box.locator(".an-cards-turn button:not(.an-cards-next)");
  await expect(dots).toHaveCount(problem.headaches.length);
  await expect(dots.nth(0)).toHaveAttribute("aria-current", "true");
  await expect.poll(ring).toBeGreaterThan(0.02);
  // a press on a dot picks its card, and the pointer over the cards holds it there
  await dots.nth(2).click();
  await expect.poll(standing).toEqual([2]);
  await expect.poll(seen).toEqual([false, false, true, false]);
  await expect(dots.nth(2)).toHaveAttribute("aria-current", "true");
  await expect(dots.nth(0)).not.toHaveAttribute("aria-current", "true");
  expect(await ring()).toBe(0);
  await page.waitForTimeout(400);
  expect(await ring()).toBe(0);
  // the button takes the next, and after the last comes the first
  const next = box.getByRole("button", { name: "Next problem" });
  await next.click();
  await expect.poll(standing).toEqual([3]);
  await next.click();
  await expect.poll(standing).toEqual([0]);
  // left alone, with the pointer away and the focus gone, the cards turn by themselves
  await page.mouse.move(200, 120);
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  await expect.poll(ring).toBeGreaterThan(0.02);
  await expect.poll(standing, { timeout: 12_000 }).toEqual([1]);
  await expect(cards.nth(1).locator(".an-pain")).toHaveText(problem.headaches[1].pain);
});

test("of the industries' three plots the one under the pointer is the lit one", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const plots = page.locator("#industries .an-market");
  await plots.first().evaluate((element) => element.scrollIntoView({ block: "center", behavior: "instant" }));
  const lit = () => plots.evaluateAll((all) => all.map((plot, index) => (plot.hasAttribute("data-on") ? index : -1)).filter((index) => index >= 0));
  await expect.poll(lit).toEqual([0]);
  for (const index of [1, 2, 0]) {
    await plots.nth(index).hover();
    await expect.poll(lit).toEqual([index]);
    // its picture is at full strength and the others are held back; its parts are in the light ink
    await expect.poll(() => plots.locator(".an-market-picture").evaluateAll((all) => all.map((picture) => Number(getComputedStyle(picture.querySelector("img, video")!).opacity)))).toEqual(industries.map((_, at) => (at === index ? 1 : 0.7)));
    await expect(plots.nth(index).locator(".an-market-parts li").first()).toHaveCSS("color", SNOW);
    await expect(plots.nth(index).locator(".an-market-text")).toHaveText(industries[index].text);
    await expect(plots.nth(index).locator(".an-market-parts li")).toHaveText([...industries[index].parts]);
  }
});

test("the name across the page's foot is lit where the pointer is, and only while the pointer is over the foot", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "instant" }));
  const name = page.locator(".an-footer .an-footer-name");
  await expect(name).not.toHaveAttribute("data-lit", "");
  // The light is the page's script's: a pointer that moves before the script has taken the page over lights nothing, and
  // nothing moves it again (this test failed that way once, 2026-12-22, and did again with the script held back 1.5 s).
  await expect(page.locator("html")).toHaveAttribute("data-an-live", "");
  const box = (await name.boundingBox())!;
  for (let move = 0; move < 4; move++) await page.mouse.move(box.x + box.width * 0.4 + move, box.y + box.height * 0.5);
  await expect(name).toHaveAttribute("data-lit", "");
  // where the light is, measured from the name
  await expect.poll(async () => Math.abs(Number.parseFloat(await name.evaluate((element) => (element as HTMLElement).style.getPropertyValue("--mx"))) - (box.width * 0.4 + 3))).toBeLessThan(2);
  // off the foot it goes out
  const foot = (await page.locator(".an-footer").boundingBox())!;
  await page.mouse.move(720, Math.max(2, foot.y - 40));
  await expect(name).not.toHaveAttribute("data-lit", "");
});

test("Team login is the one way to the internal software, at the page's foot: it leads to the sign-in's address, which passes on to the workspace", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  // once on the page, in the footer's last row, and not in the header or the menu (the lead's review of 2026-12-13)
  await expect(page.locator("a[href='/login']")).toHaveCount(1);
  await expect(page.locator(".an-header")).not.toContainText("Team login");
  await expect(page.locator(".an-menu")).not.toContainText("Team login");
  const login = page.locator(".an-footer .an-footer-row .an-team-login");
  await expect(login).toHaveText("Team login");
  await expect(login).toHaveAttribute("href", "/login");
  // a plain link, so the browser loads the address and the hosted site's sign-in can ask
  expect(await login.evaluate((link) => link.tagName === "A" && !link.hasAttribute("target"))).toBe(true);
  await login.click();
  await expect.poll(() => new URL(page.url()).pathname, { timeout: 15_000 }).toMatch(/^\/workspace\/?$/);
  await expect(page.locator(".chat-site-header")).toBeVisible();
  // and the workspace's way back leads to the public page
  await page.locator(".site-header .is-website").click();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/");
  await expect(page.locator("#top h1")).toBeVisible();
});

test("the team's sign-in page says what it is and stands alone", async ({ page }) => {
  // The page passes on at once; with its script held back it is read as it is served.
  await page.route(/\/_next\/.*\.js(\?.*)?$/, (route) => route.abort());
  await page.goto("/login", { waitUntil: "domcontentloaded" });
  await expect(page).toHaveTitle("Team login | Anisotropy");
  await expect(page.locator("main#main").getByRole("link", { name: "Open the workspace" })).toHaveAttribute("href", "/workspace");
  await expect(page.locator(".an-header, .an-footer, .site-header, .site-note")).toHaveCount(0);
  expect(await page.locator("meta[name=robots]").getAttribute("content")).toContain("noindex");
});

for (const [name, width, height] of [["a phone", 390, 844], ["a desktop window", 1440, 900]] as const) {
  test(`on ${name} nothing on the page is wider than the window, from its top to its foot`, async ({ page }) => {
    await seenOpening(page);
    const errors = problems(page);
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await expect(page.locator("#top h1")).toBeVisible();
    const wide = () => page.evaluate(() => ({ page: document.documentElement.scrollWidth, body: document.body.scrollWidth, window: window.innerWidth }));
    const fits = async (where: string) => {
      const seen = await wide();
      expect(seen.page, `${where}: the page`).toBeLessThanOrEqual(seen.window);
      expect(seen.body, `${where}: the body`).toBeLessThanOrEqual(seen.window);
    };
    await fits("at the top");
    for (const id of IDS.slice(1)) {
      await page.locator(`#${id}`).evaluate((section) => window.scrollTo({ top: section.getBoundingClientRect().top + window.scrollY, behavior: "instant" }));
      await page.waitForTimeout(80);
      await fits(`at #${id}`);
      // the section's words are inside the window: its heading is not cut at either side
      const heading = await page.locator(`#${id} h2`).first().evaluate((title) => { const box = title.getBoundingClientRect(); return [Math.floor(box.left), Math.ceil(box.right)]; });
      expect(heading[0], `#${id}'s heading`).toBeGreaterThanOrEqual(0);
      expect(heading[1], `#${id}'s heading`).toBeLessThanOrEqual(width);
    }
    await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "instant" }));
    await fits("at the foot");
    // and the header's logo and two controls are all in the window, clear of each other
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    const parts = await Promise.all([".wordmark", ".an-menu-toggle", ".an-cta"].map(async (part) => (await page.locator(`.an-header > ${part}`).boundingBox())!));
    expect(parts[0].x).toBeGreaterThanOrEqual(0);
    expect(parts[0].x + parts[0].width).toBeLessThanOrEqual(parts[1].x);
    expect(parts[1].x + parts[1].width).toBeLessThanOrEqual(parts[2].x);
    expect(parts[2].x + parts[2].width).toBeLessThanOrEqual(width);
    expect(errors).toEqual([]);
  });
}

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("the menu opens and closes, the first window's words are all in the window's width, and the name's screen follows it down the page", async ({ page }) => {
    await seenOpening(page);
    await page.goto("/");
    const sheet = menuSheet(page);
    await expect(sheet).toBeHidden();
    // the header's two controls are there: the menu's button, which is its two bars alone here, and the way to an engineer
    await expect(page.locator(".an-header > .an-cta")).toBeVisible();
    await expect(page.locator(".an-header > .an-cta")).toHaveText(hero.primary.label);
    await expect(menuButton(page).locator("> span")).toBeHidden();
    await page.getByRole("button", { name: "Open menu" }).click();
    await expect(sheet).toBeVisible();
    // the sheet covers the phone's window
    await expect.poll(async () => { const box = (await sheet.boundingBox())!; return [Math.round(box.x), Math.round(box.width)]; }).toEqual([0, 390]);
    await expect(sheet.locator(".an-menu-places a")).toHaveText(primaryNav.filter((item) => item.href !== "/#contact").map((item) => item.label));
    await expect(sheet.locator(".an-menu-foot .an-button")).toHaveText(hero.primary.label);
    await page.getByRole("button", { name: "Close menu" }).click();
    await expect(sheet).toBeHidden();
    await expect(page.getByRole("button", { name: "Open menu" })).toHaveAttribute("aria-expanded", "false");
    for (const part of ["#top .an-hero-a", "#top .an-hero-b"]) {
      const box = (await page.locator(part).boundingBox())!;
      expect(box.x, part).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width, part).toBeLessThanOrEqual(390);
    }
    // nothing is held on a phone: the name's screen stands under the first window, on the stress ground with its bands
    // going round, the object seven tenths of the screen's width and inside it, over the word
    await expect(page.locator(".an-stage")).not.toHaveAttribute("data-frame", /./);
    const [first, name] = [(await page.locator("#top").boundingBox())!, (await page.locator("#name").boundingBox())!];
    expect(name.y).toBeGreaterThanOrEqual(first.y + first.height - 1);
    await page.locator("#name").evaluate((section) => section.scrollIntoView({ block: "start", behavior: "instant" }));
    const object = (await page.locator(".an-stage .an-object").boundingBox())!;
    const word = (await page.locator("#name .an-name-word").boundingBox())!;
    expect(object.x).toBeGreaterThanOrEqual(0);
    expect(object.x + object.width).toBeLessThanOrEqual(390);
    expect(Math.round(object.width)).toBe(273);
    expect(await page.locator("#name > .an-ground").evaluate((element) => getComputedStyle(element).backgroundImage)).toMatch(PLOT_GROUND);
    expect(await page.locator("#name > .an-ground > i").evaluateAll((all) => all.map((band) => getComputedStyle(band).animationName))).toEqual(["an-wave-round", "an-wave-round"]);
    await expect(page.locator("#name .an-name-word")).toHaveCSS("color", WHITE);
    expect(word.x).toBeGreaterThanOrEqual(0);
    expect(word.x + word.width).toBeLessThanOrEqual(390);
    expect(word.y).toBeGreaterThan(object.y + object.height * 0.6);
    expect(await shown(page, ".an-stage .an-object")).toBe(1);
    // a tap on one of the menu's links folds the menu and takes the page to the section
    await page.getByRole("button", { name: "Open menu" }).click();
    await sheet.getByRole("link", { name: "Team", exact: true }).click();
    await expect(sheet).toBeHidden();
    await arrivedAt(page, "team");
  });

  test("the form's sheet fits the phone: its two cards one under the other, inside the window's width, with the form in reach", async ({ page }) => {
    await seenOpening(page);
    await page.goto("/");
    const sheet = workSheet(page);
    await expect(async () => {
      await page.locator(".an-header > .an-cta").click();
      await expect(sheet).toBeVisible({ timeout: 500 });
    }).toPass({ timeout: 10_000 });
    const [lead, form] = await Promise.all([".an-work-lead", ".an-work-sheet"].map(async (part) => (await sheet.locator(part).boundingBox())!));
    for (const card of [lead, form]) {
      expect(card.x).toBeGreaterThanOrEqual(0);
      expect(card.x + card.width).toBeLessThanOrEqual(390);
    }
    expect(form.y).toBeGreaterThanOrEqual(lead.y + lead.height);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    // the form's last field and its button can be brought into the window
    const send = sheet.getByRole("button", { name: contact.submit });
    await send.scrollIntoViewIfNeeded();
    await expect(send).toBeInViewport();
    await sheet.getByRole("button", { name: menu.close, exact: true }).click();
    await expect(sheet).toBeHidden();
  });
});

test("the contact form sends nothing: it writes an email to the company's one address from what was typed", async ({ page }) => {
  await seenOpening(page);
  await page.goto("/#contact");
  await arrivedAt(page, "contact");
  await expect(page.locator("#contact h2").first()).toHaveText(contact.title);
  // one address on the page's last section, the words of its own mailto link, for a visitor who would sooner write
  await expect(page.locator("#contact .an-call-mail")).toContainText(contact.direct);
  await expect(page.locator("#contact .an-call-mail").getByRole("link", { name: "chvalerio@ucsd.edu" })).toHaveAttribute("href", "mailto:chvalerio@ucsd.edu");
  expect(await page.locator("#contact a[href^='mailto:']").evaluateAll((links) => [...new Set(links.map((link) => link.getAttribute("href")))])).toEqual(["mailto:chvalerio@ucsd.edu"]);
  // the form is in the sheet the section's button opens
  const sheet = workSheet(page);
  await expect(async () => {
    await page.locator("#contact .an-call .an-button").click();
    await expect(sheet).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 10_000 });
  const form = sheet.locator("form");
  await expect(form.locator(".an-form-note")).toHaveText("Nothing is sent from this page. Your email app opens with the message written, and you send it from there.");
  expect(await form.evaluate((element: HTMLFormElement) => [element.getAttribute("action"), element.method])).toEqual([null, "get"]);
  await expect(sheet.locator(".an-work-mail").getByRole("link", { name: "chvalerio@ucsd.edu" })).toHaveAttribute("href", "mailto:chvalerio@ucsd.edu");
  // it will not write an email with a field missing
  await form.getByRole("button", { name: contact.submit }).click();
  await expect(form.getByRole("link", { name: "open the email here" })).toHaveCount(0);
  expect(await form.getByLabel("Full name").evaluate((field: HTMLInputElement) => field.validity.valueMissing)).toBe(true);
  // Filled in, a press writes the email from what was typed, and gives it as a link as well. Nothing leaves the page.
  const posted: string[] = [];
  page.on("request", (request) => { if (request.method() !== "GET") posted.push(`${request.method()} ${request.url()}`); });
  await form.getByLabel("Full name").fill("Ada Example");
  await form.getByLabel("Company").fill("Example Works");
  await form.getByLabel("Email address").fill("ada@example.com");
  await form.getByLabel("Message", { exact: true }).fill("A wing skin with an indication between two plies.\nWhat do you need from me?");
  await form.getByRole("button", { name: contact.submit }).click();
  const written = form.getByRole("link", { name: "open the email here" });
  await expect(written).toHaveAttribute("href", /^mailto:chvalerio@ucsd\.edu\?subject=Inquiry%20from%20Ada%20Example%2C%20Example%20Works&body=/);
  const body = decodeURIComponent((await written.getAttribute("href"))!.split("&body=")[1]);
  expect(body).toBe("A wing skin with an indication between two plies.\r\nWhat do you need from me?\r\n\r\nAda Example\r\nExample Works\r\nada@example.com");
  expect(new URL(page.url()).pathname).toBe("/");
  expect(posted).toEqual([]);
});

test("the old contact address lands on the home page's last section, where the button to the form is", async ({ page }) => {
  await seenOpening(page);
  await page.goto("/contact");
  await expect(page).toHaveURL(/\/#contact$/);
  await arrivedAt(page, "contact");
  await expect(page.locator("#contact .an-call .an-button")).toBeVisible();
  await expect(page.locator("#contact .an-call .an-button")).toBeInViewport();
});

test.describe("the address the closed site sent visitors to", () => {
  // The hosted site with its redirect rule still on, at an address of its own (tests/browser/site.ts).
  let closed: ClosedSite;
  test.beforeEach(async ({ baseURL }) => {
    closed = await closedSite(baseURL!);
  });
  test.afterEach(() => closed.close());

  test("while the hosted site's redirect rule is still on, /early-access is the whole site: the same page, every picture loaded, and its links work", async ({ page }) => {
    await seenOpening(page);
    const errors = problems(page);
    const { sentBack } = closed;
    const failed: string[] = [];
    page.on("requestfailed", (request) => failed.push(`${request.method()} ${new URL(request.url()).pathname}`));
    await page.goto(`${closed.origin}/early-access`);
    await expect(page.locator("#top h1")).toContainText(hero.title[1]);
    // The page asked whether the home page's own address is open, was sent back, and stayed: it never asked for the home
    // page itself. Only the address shown became the site's own, so a visitor reads anisotropy.dev and not /early-access.
    await expect.poll(() => sentBack).toContain("HEAD /");
    await expect.poll(() => new URL(page.url()).pathname).toBe("/");
    await page.waitForTimeout(300);
    expect(sentBack.filter((request) => request !== "HEAD /")).toEqual([]);
    // the same page as the home page: the sections, the header over the first window, the footer; no form for an email list
    await expect(page).toHaveTitle("Anisotropy | Composites engineering");
    expect(await page.locator("main#main section[id]").evaluateAll((all) => all.map((section) => section.id))).toEqual([IDS[0], "name", ...IDS.slice(1)]);
    await expect(page.locator(".an-header")).toHaveClass("an-header");
    await expect(page.locator(".an-footer")).toHaveCount(1);
    await expect(page.locator(".early-form, .early-backdrop, .site-note")).toHaveCount(0);
    await expect(page.locator("link[rel=canonical]")).toHaveAttribute("href", /anisotropy\.dev\/?$/);
    expect(await page.locator("meta[name=robots]").getAttribute("content")).toContain("noindex");
    // Everything the page draws comes from a path the rule leaves alone: every picture has loaded, and none was sent back.
    await scrollThrough(page);
    const pictures = page.locator("main#main img");
    expect(await pictures.count()).toBeGreaterThanOrEqual(team.length + 1);
    await expect.poll(() => pictures.evaluateAll((all) => all.filter((image) => !((image as HTMLImageElement).complete && (image as HTMLImageElement).naturalWidth > 0)).map((image) => `${image.className} ${image.getAttribute("src")}`))).toEqual([]);
    expect(await pictures.evaluateAll((all) => all.map((image) => new URL((image as HTMLImageElement).src).pathname).filter((path) => !path.startsWith("/_next/static/media/")))).toEqual([]);
    const drawn = await page.evaluate(() => performance.getEntriesByType("resource").map((entry) => new URL(entry.name).pathname));
    expect(drawn.filter((path) => /\.(png|jpe?g|webp|avif|svg|woff2?|css|js|mp4|webm)$/.test(path) && !["/_next/", "/assets/brand/", "/favicon.ico"].some((open) => path.startsWith(open)))).toEqual([]);
    // The one request that came to nothing is the page's own question, answered by a redirect it does not follow. A browser
    // names it by the address asked or by the address the redirect names (Playwright's Chromium in CI, 2026-12-12); either
    // way nothing was fetched from it, and the rule's own count above holds that "/" was asked for and nothing else.
    // A loop's file is not counted here: the browser itself calls its fetch off when the loop leaves the window while it is
    // still coming (net::ERR_ABORTED, 3 of 48 loads on a busy machine, 2026-12-12). The loops are asked for by themselves below.
    const question = ["HEAD /", "HEAD /early-access"];
    expect(failed.filter((request) => !question.includes(request) && !/^GET \/_next\/static\/media\/[^/]+\.mp4$/.test(request))).toEqual([]);
    // every loop is one of the build's own files, and the closed site hands each one over
    const loops = await page.locator("main#main video").evaluateAll((all) => all.map((video) => new URL((video as HTMLVideoElement).src).pathname));
    expect(loops.length).toBeGreaterThanOrEqual(industries.length + 1);
    expect(loops.filter((path) => !/^\/_next\/static\/media\/[^/]+\.mp4$/.test(path))).toEqual([]);
    expect(await page.evaluate((paths) => Promise.all(paths.map((path) => fetch(path, { method: "HEAD" }).then((answer) => answer.status))), loops)).toEqual(loops.map(() => 200));
    // A link of the menu is a place on this page, so the address the rule holds back is not asked for: the page goes to the section.
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await openMenu(page);
    await menuSheet(page).getByRole("link", { name: "Services", exact: true }).click();
    await expect.poll(() => new URL(page.url()).hash, { timeout: 15_000 }).toBe("#services");
    expect(new URL(page.url()).pathname).toBe("/");
    await arrivedAt(page, "services");
    await expect(page.locator("#top h1")).toContainText(hero.title[1]);
    // the footer's links and the logo too: none of them needs the address the rule holds back
    await page.locator(".an-footer").getByRole("link", { name: "Team", exact: true }).click();
    await arrivedAt(page, "team");
    await page.mouse.move(640, 400);
    await wheel(page, -60);
    await expect(page.locator(".an-header .wordmark")).toHaveCSS("opacity", "1");
    await page.locator(".an-header .wordmark").click();
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
    expect(new URL(page.url()).pathname).toBe("/");
    expect(new URL(page.url()).hash).toBe("");
    // and the page's one button opens the form over it, asking for no address at all
    await page.locator(".an-header > .an-cta").click();
    await expect(workSheet(page)).toBeVisible();
    await page.keyboard.press("Escape");
    // through all of it the page was never loaded again: nothing but its one question was sent back
    expect(sentBack.filter((request) => request !== "HEAD /")).toEqual([]);
    // Team login leads to the sign-in's address, which the rule leaves to the sign-in.
    expect(openWhileClosed("/login")).toBe(true);
    await expect(page.locator(".an-footer .an-team-login")).toHaveAttribute("href", "/login");
    expect(errors).toEqual([]);
  });

  test("behind the rule it fits a phone from top to foot, and the menu's links are places on it", async ({ page }) => {
    await seenOpening(page);
    const { sentBack } = closed;
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`${closed.origin}/early-access`);
    await expect(page.locator("#top h1")).toBeVisible();
    await scrollThrough(page);
    const seen = await page.evaluate(() => ({ page: document.documentElement.scrollWidth, window: window.innerWidth }));
    expect(seen.page).toBeLessThanOrEqual(seen.window);
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await openMenu(page);
    await menuSheet(page).getByRole("link", { name: "Team", exact: true }).click();
    await arrivedAt(page, "team");
    expect(new URL(page.url()).pathname).toBe("/");
    expect(sentBack.filter((request) => request !== "HEAD /")).toEqual([]);
  });

  test("once the home page's own address is open, /early-access passes on to it and keeps the place asked for", async ({ page }) => {
    await seenOpening(page);
    await page.goto("/early-access#team");
    await expect.poll(() => new URL(page.url()).pathname, { timeout: 15_000 }).toBe("/");
    expect(new URL(page.url()).hash).toBe("#team");
    await arrivedAt(page, "team");
  });
});

test("the page opens each time it is loaded: the stress ground with a band of the scale going from its top left corner to its bottom right, a count at its foot, two lines growing out from the middle, the mark between them spinning flat on the window and slowing to a stop, and then the ground opens sideways onto the first window; a refresh plays it again", async ({ page }) => {
  // The lead, 2026-12-22, of the opening as first built: it "doesnt appear for localhost:3000 upon CMD+R - refresh", and
  // "shouldnt be black background there, but the stress gradient blue colored". Then, with a recording of the reference's
  // opening: "just make it just like this. the load in animation." And of that build, the same day (ADR-0228 amendment
  // 11): "can we have the anisotropy logo start by decelerating from a spin", and "theres no gradient showing stress on
  // the background loader. can we have animated stress cureves with some of the super faint grid style like shown in the
  // old pic. if it can be dynamic thatd be great. maybe moving from top left corner down towards bottom right."
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/", { waitUntil: "commit" });
  const opening = page.locator(".an-loader");
  await expect(opening).toHaveCount(1);
  // a picture only: it takes no press and is hidden from assistive technology
  await expect(opening).toHaveAttribute("aria-hidden", "true");
  await expect(opening).toHaveCSS("pointer-events", "none");
  // Two halves, the window's left and its right, cover it between them. Each is laid with the stress ground, the whole
  // window's, from its own outer side, so the two are one sheet: the plot's blue, the faint mesh, and two bands.
  const halves = opening.locator("> .an-loader-half");
  await expect(halves).toHaveCount(2);
  const laid = await halves.evaluateAll((all) =>
    all.map((half) => {
      const ground = half.querySelector(":scope > .an-ground")!;
      const [around, sheet] = [getComputedStyle(half), getComputedStyle(ground)];
      return {
        wide: Number.parseFloat(around.width) / window.innerWidth,
        tall: Number.parseFloat(around.height) / window.innerHeight,
        side: [around.left, around.right],
        ground: { image: sheet.backgroundImage, wide: Number.parseFloat(sheet.width) / window.innerWidth, side: [sheet.left, sheet.right], mesh: getComputedStyle(ground, "::after").backgroundImage },
        bands: [...ground.querySelectorAll(":scope > i")].map((band) => getComputedStyle(band).animationName),
        line: getComputedStyle(half, "::after").backgroundColor,
      };
    }),
  );
  for (const half of laid) {
    expect(half.wide).toBeGreaterThanOrEqual(0.5);
    expect(half.wide).toBeLessThan(0.51);
    expect(half.tall).toBe(1);
    expect(half.ground.image).toMatch(PLOT_GROUND);
    expect(Math.abs(half.ground.wide - 1)).toBeLessThan(0.001);
    expect(half.ground.mesh).toMatch(MESH);
    expect(half.bands).toEqual(["an-wave-cross", "an-wave-leave"]);
    expect(half.line).toBe("rgba(255, 255, 255, 0.74)");
  }
  expect(laid[0].side[0]).toBe("0px");
  expect(laid[0].ground.side[0]).toBe("0px");
  expect(laid[1].side[1]).toBe("0px");
  expect(laid[1].ground.side[1]).toBe("0px");
  await expect(opening.locator(".an-loader-mark")).toHaveCount(1);
  await expect(opening.locator(".an-loader-count")).toHaveCount(1);
  // it is out of the way within a few seconds, by the stylesheet alone, and the first window's words are there
  await expect(opening).toBeHidden({ timeout: 8_000 });
  await expect(page.locator("#top h1")).toBeVisible();
  await expect.poll(() => page.locator("#top .an-hero-line > span").evaluateAll((all) => all.every((line) => new DOMMatrix(getComputedStyle(line).transform).m42 === 0)), { timeout: 8_000 }).toBe(true);

  // A refresh plays it again.
  await page.reload({ waitUntil: "commit" });
  await expect(opening).toHaveCSS("pointer-events", "none");
  expect(await page.locator("html").getAttribute("data-an-seen")).toBeNull();
  await expect(opening).toBeVisible();
  await expect(page.locator("#top .an-hero-mark i")).toHaveCount(1);

  // From here the opening's clock is stepped by hand, and each moment of it read, in one go: the page marks its opening
  // as played a few seconds after it loads, by the real clock, and that must not arrive between two readings.
  const times = [0, 800, 850, 1175, 1250, 1950, 2400, 2800, 3300, 3350, 3600] as const;
  const read = await page.evaluate((times) => {
    const marks = [".an-loader-mark", "#top .an-hero-mark i"].map((part) => document.querySelector(part)!);
    const opening = document.querySelector(".an-loader")!;
    const [left, right] = [".is-left", ".is-right"].map((side) => opening.querySelector(`.an-loader-half${side}`)!);
    const along = (element: Element) => Math.round(new DOMMatrix(getComputedStyle(element).transform).m41);
    return times.map((ms) => {
      for (const animation of document.getAnimations()) { animation.pause(); animation.currentTime = ms; }
      return {
        seen: document.documentElement.hasAttribute("data-an-seen"),
        shown: getComputedStyle(opening).visibility !== "hidden",
        count: Number(getComputedStyle(opening.querySelector(".an-loader-count")!).getPropertyValue("--an-count")),
        lines: [left, right].map((half) => Number.parseFloat(getComputedStyle(half, "::after").width)),
        gap: [Number.parseFloat(getComputedStyle(left, "::after").right), Number.parseFloat(getComputedStyle(right, "::after").left)],
        gone: [left, right].map(along),
        bands: [...left.querySelectorAll(".an-ground > i")].map(along),
        slope: Number.parseFloat(getComputedStyle(left.querySelector(".an-ground > i")!).rotate),
        // a mark's box, how far round it stands, in degrees, whether its turn is flat on the window (no depth in it),
        // and the middle it turns about, as shares of its own width and height
        marks: marks.map((mark) => { const box = mark.getBoundingClientRect(); return [box.x, box.y, box.width, box.height]; }),
        turned: marks.map((mark) => { const matrix = new DOMMatrix(getComputedStyle(mark).transform); return (Math.atan2(matrix.m12, matrix.m11) * 180) / Math.PI; }),
        flat: marks.map((mark) => new DOMMatrix(getComputedStyle(mark).transform).is2D),
        about: marks.map((mark) => { const [x, y] = getComputedStyle(mark).transformOrigin.split(" ").map(Number.parseFloat); return [x! / (mark as HTMLElement).offsetWidth, y! / (mark as HTMLElement).offsetHeight]; }),
      };
    });
  }, times);
  const at = (ms: (typeof times)[number]) => read[times.indexOf(ms)]!;
  expect(read.map((moment) => moment.seen)).toEqual(times.map(() => false));
  /** The lesser angle from one to the other, in degrees. */
  const turn = (from: number, to: number) => ((((to - from) % 360) + 540) % 360) - 180;
  const same = (one: number[], other: number[]) => Math.max(...one.map((side, index) => Math.abs(side - other[index]!)));

  // At its start the window is the ground as the old picture had it, a band on each of the two corners that the
  // diagonal joins: no line yet, the count at nothing, and the bands lie across the window's diagonal.
  expect(at(0)).toMatchObject({ shown: true, count: 0, lines: [0, 0], gone: [0, 0] });
  expect(at(0).bands[0]).toBeLessThan(-400);
  expect(Math.abs(at(0).bands[0]! + at(0).bands[1]!)).toBeLessThanOrEqual(2);
  expect(Math.abs(at(0).slope - (Math.atan2(900, 1440) * 180) / Math.PI)).toBeLessThan(0.5);
  // The first band goes down the diagonal, from the top left corner to the bottom right, at one speed: it is over the
  // window's middle half way through, and on the far corner when the ground has opened. The other leaves ahead of it.
  expect(Math.abs(at(1250).bands[0]!)).toBeLessThanOrEqual(2);
  expect(Math.abs(at(2400).bands[0]! + at(0).bands[0]!)).toBeLessThanOrEqual(2);
  expect(at(1250).bands[1]).toBeGreaterThan(at(0).bands[1]! * 1.9);
  // The count runs to a hundred, fast and then slower: half its time has taken it most of the way.
  expect(at(1175).count).toBeGreaterThan(70);
  expect(at(1175).count).toBeLessThan(100);
  // The mark comes in spinning, fast, and the first window's own mark under the ground spins with it. It is an actual
  // spin (the lead, 2026-12-22, of a first build that turned the mark about its upright: "not a rotate like ironsite but
  // an actual spin"): flat on the window, the way a clock's hand goes, about the triangle's own middle, which is lower
  // than its box's.
  const early = turn(at(800).turned[0]!, at(850).turned[0]!);
  expect(early).toBeGreaterThan(40);
  expect(Math.abs(turn(at(800).turned[0]!, at(800).turned[1]!))).toBeLessThan(0.1);
  expect(read.flatMap((moment) => moment.flat)).toEqual(times.flatMap(() => [true, true]));
  for (const [across, down] of at(800).about) {
    expect(across).toBeCloseTo(0.5, 2);
    expect(down).toBeCloseTo(0.608, 2);
  }
  // Then the count is done and each line has grown out to about a fifth of the window, from clear of the mark. The mark
  // between them is the first window's own mark, in size, in place and in its turn, still spinning.
  const full = at(1950);
  expect(full.count).toBe(100);
  for (const line of full.lines) expect(Math.abs(line - 1440 * 0.215)).toBeLessThan(1);
  expect(Math.abs(full.gap[0]! - full.gap[1]!)).toBeLessThan(0.1);
  // (as it spins the mark's corners reach 0.54 of its width from its middle)
  expect(full.gap[0]).toBeGreaterThan(1440 * 0.07 * 0.54);
  expect(full.gone).toEqual([0, 0]);
  expect(same(full.marks[0]!, full.marks[1]!)).toBeLessThan(0.75);
  expect(Math.abs(turn(full.turned[0]!, full.turned[1]!))).toBeLessThan(0.1);
  expect(Math.abs(turn(0, full.turned[0]!))).toBeGreaterThan(5);
  // The ground opens from the middle: its left half goes left and its right half right, by the same amount, and the
  // two marks are still one.
  const open = at(2400);
  expect(open.gone[0]).toBeLessThan(-100);
  expect(open.gone[1]).toBeGreaterThan(100);
  expect(Math.abs(open.gone[0]! + open.gone[1]!)).toBeLessThanOrEqual(2);
  expect(same(open.marks[0]!, open.marks[1]!)).toBeLessThan(0.75);
  // And it is gone. The first window's mark is still slowing: it turns the same way as it began, by a small part of what
  // it turned at first, and comes to rest facing the window, in the window's middle, at its own width.
  expect(at(2800).shown).toBe(false);
  const late = turn(at(3300).turned[1]!, at(3350).turned[1]!);
  expect(Math.abs(late)).toBeLessThan(5);
  expect(Math.abs(late)).toBeGreaterThan(0);
  expect(Math.sign(late)).toBe(Math.sign(early));
  const rest = at(3600);
  expect(Math.abs(rest.turned[1]!)).toBeLessThan(0.01);
  expect(Math.abs(rest.marks[1]![0]! + rest.marks[1]![2]! / 2 - 720)).toBeLessThanOrEqual(1);
  expect(Math.abs(rest.marks[1]![2]! - 1440 * 0.07)).toBeLessThan(0.5);
  await expect(opening).toBeHidden();
  await expect(page.locator("#top h1")).toBeVisible();
});

test.describe("for a visitor who asks for reduced motion", () => {
  test.use({ reducedMotion: "reduce" });

  test("the page is there at once and whole: no opening, nothing waiting to rise in, nothing held or turning", async ({ page }) => {
    const errors = problems(page);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(page.locator(".an-loader")).toBeHidden();
    await expect(page.locator("#top h1")).toBeVisible();
    await scrollThrough(page);
    // nothing marked to rise in is left transparent or moved, and nothing is left under a cover
    const waiting = await page.locator("main#main [data-reveal]").evaluateAll((all) => all.filter((element) => { const style = getComputedStyle(element); return Number(style.opacity) < 1 || (style.transform !== "none" && style.transform !== "matrix(1, 0, 0, 1, 0, 0)"); }).length);
    expect(waiting).toBe(0);
    expect(await page.locator("main#main [data-reveal='cover']").evaluateAll((all) => all.filter((element) => getComputedStyle(element, "::after").content !== "none").length)).toBe(0);
    // the triangle is its one picture: the moved lights are not fetched for a visitor who asks for stillness
    await expect(page.locator(".an-stage img.an-object-photo")).toHaveCount(1);
    // no title's word waits under its line, no line of the statement either, and the line under a title's last words is drawn
    expect(await page.locator("main#main .an-word > span, #top h1 .an-hero-line > span").evaluateAll((all) => all.filter((word) => getComputedStyle(word).transform !== "none").length)).toBe(0);
    expect(await page.locator("#an-services-title .an-accent-run").evaluate((run) => getComputedStyle(run).backgroundSize.split(" ")[0])).toBe("100%");
    // the first stage is not held: the name's screen follows the first window down the page, with its triangle and its words
    expect(await page.locator(".an-stage-pin").evaluate((pin) => getComputedStyle(pin).position)).not.toBe("sticky");
    await expect(page.locator(".an-stage")).not.toHaveAttribute("data-frame", /./);
    expect(await page.locator(".an-stage").evaluate((stage) => (stage as HTMLElement).style.getPropertyValue("--shut"))).toBe("");
    const [first, name] = [(await page.locator("#top").boundingBox())!, (await page.locator("#name").boundingBox())!];
    expect(name.y).toBeGreaterThanOrEqual(first.y + first.height - 1);
    expect(await shown(page, ".an-stage .an-object")).toBe(1);
    expect(await shown(page, "#name .an-name-word")).toBe(1);
    // the ground's two bands stand on their corners and go nowhere
    expect(await page.locator("#name > .an-ground > i").evaluateAll((all) => all.map((band) => getComputedStyle(band).animationName))).toEqual(["none", "none"]);
    // the repair holds nothing: its steps are a plain list, all open, under the first photograph
    await expect(page.locator("#repair .an-walk-track")).not.toHaveAttribute("data-live", "");
    expect(await page.locator("#repair .an-walk-stage").evaluate((stage) => getComputedStyle(stage).position)).not.toBe("sticky");
    await expect(page.locator("#repair .an-walk-step[data-on]")).toHaveCount(repair.steps.length);
    for (const step of await page.locator("#repair .an-walk-step p").all()) await expect(step).toBeVisible();
    // the problem's cards do not turn: the four stand one under another, with nothing to turn them by
    await expect(page.locator("#problem .an-cards-box")).not.toHaveAttribute("data-live", "");
    await expect(page.locator("#problem .an-card[data-on]")).toHaveCount(problem.headaches.length);
    const cards = await page.locator("#problem .an-card").evaluateAll((all) => all.map((card) => { const box = card.getBoundingClientRect(); return [Math.round(box.top), Math.round(box.bottom)]; }));
    for (let index = 1; index < cards.length; index++) expect(cards[index][0]).toBeGreaterThanOrEqual(cards[index - 1][1]);
    await expect(page.locator("#problem .an-cards-turn")).toBeHidden();
    expect(errors).toEqual([]);
  });
});

test.describe("in a browser with scripting off", () => {
  test.use({ javaScriptEnabled: false });

  test("the page still says everything: the opening gives way by the stylesheet alone and no word waits for a script", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(page.locator(".an-loader")).toBeHidden({ timeout: 8_000 });
    await expect(page.locator("#top h1")).toBeVisible();
    // the header is sent with the light ink, so the logo is read over the first window's dark picture with no script to
    // read the ground under it
    await expect(page.locator(".an-header")).toHaveAttribute("data-ground", "dark");
    await expect(page.locator(".an-header .wordmark")).toHaveCSS("color", SNOW);
    for (const id of IDS.slice(1)) {
      const title = page.locator(`#${id} h2`).first();
      await title.scrollIntoViewIfNeeded();
      await expect(title, id).toBeVisible();
      expect(await title.evaluate((element) => Number(getComputedStyle(element).opacity)), id).toBe(1);
    }
    // the page's one button is a link that writes an email, and the menu's and the header's lead to the last section
    await expect(page.locator("#contact .an-call .an-button")).toBeVisible();
    await expect(page.locator("#contact .an-call .an-button")).toHaveAttribute("href", "mailto:chvalerio@ucsd.edu");
    await expect(page.locator(".an-header > .an-cta")).toHaveAttribute("href", "#contact");
    await expect(page.locator(".an-footer .an-team-login")).toHaveAttribute("href", "/login");
    // the footer lists the sections, so the page is got about without the menu
    await expect(page.locator(".an-footer .an-footer-grid a[href^='#']")).toHaveCount(primaryNav.length);
    // the object is its picture, alone, on the name's screen under the first window; the repair's steps are a plain list,
    // and the problem's cards stand one under another
    await expect(page.locator(".an-stage img.an-object-photo")).toHaveCount(1);
    await page.locator(".an-stage img.an-object-photo").scrollIntoViewIfNeeded();
    await expect(page.locator(".an-stage img.an-object-photo")).toBeVisible();
    await expect(page.locator("#name .an-name-word")).toBeVisible();
    await expect(page.locator("#repair .an-walk-step")).toHaveCount(repair.steps.length);
    for (const step of await page.locator("#repair .an-walk-step p").all()) await expect(step).toBeVisible();
    for (const card of await page.locator("#problem .an-card").all()) await expect(card).toBeVisible();
    await expect(page.locator("#problem .an-cards-turn")).toBeHidden();
    for (const service of services) await expect(page.locator(`#${service.id} h3`)).toBeVisible();
  });
});
