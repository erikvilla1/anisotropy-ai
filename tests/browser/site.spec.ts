import { test, expect, type Page } from "@playwright/test";
import { contact, hero, industries, problem, repair, sections, services } from "../../lib/site-content";
import { primaryNav } from "../../lib/site-nav";
import { team } from "../../lib/team";
import { pageErrors } from "./page-errors";
import { closedSite, openWhileClosed, seenOpening, type ClosedSite } from "./site";

// The public site (ADR-0228, redrawn in its amendment 1): one page that says who Anisotropy is, what it takes on and for
// whom, with the team's way in to the internal software at its foot and no list to join. Runs against the built site. What
// the pictures show is not read here.

const IDS = sections.map((section) => section.id);
/** Where a section's top is in the window. */
const topOf = (page: Page, id: string) => page.locator(`#${id}`).evaluate((section) => Math.round(section.getBoundingClientRect().top));
/** The page has come to rest with the section's top at the window's top, under the header at the most; the page's last
 * section may be stopped short of it by the page's foot. At rest: the page is where it was at the look before, at least
 * 100 ms earlier. A link's scroll is a smooth one, and a page read as arrived while it was still on its way took the next
 * move of the wheel into that scroll and left the header out of the window (seen once in CI, 2026-12-12). */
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
  for (let guard = 0; guard < 80; guard++) {
    const done = await page.evaluate((by) => {
      window.scrollBy({ top: by, behavior: "instant" });
      return Math.ceil(window.scrollY + window.innerHeight) >= document.documentElement.scrollHeight - 1;
    }, step);
    await page.waitForTimeout(60);
    if (done) return;
  }
  throw new Error("the page's foot was not reached");
}

test("the home page is the company's eight sections in order, under one statement, with nothing to sign up for", async ({ page }) => {
  await seenOpening(page);
  const errors = problems(page);
  await page.goto("/");
  await expect(page).toHaveTitle("Anisotropy | Composites engineering");
  // one statement, the page's only first heading
  await expect(page.locator("h1")).toHaveCount(1);
  for (const line of hero.title) await expect(page.locator("#top h1")).toContainText(line);
  await expect(page.locator("#top")).toContainText(hero.lede);
  // the eight sections, in the page's order, each named by its own heading
  expect(await page.locator("main#main section[id]").evaluateAll((all) => all.map((section) => section.id))).toEqual(IDS);
  for (const id of IDS) {
    const section = page.locator(`#${id}`);
    const labelled = await section.getAttribute("aria-labelledby");
    expect(labelled, id).toBeTruthy();
    await expect(page.locator(`#${labelled}`), id).toHaveCount(1);
    expect(((await page.locator(`#${labelled}`).textContent()) ?? "").trim().length, id).toBeGreaterThan(0);
  }
  // what a client reads for: the headaches, the services with what comes back, the repair's steps, the industries, the team
  await expect(page.locator("#problem .an-headache")).toHaveCount(problem.headaches.length);
  await expect(page.locator("#services .an-service h3")).toHaveText(services.map((service) => service.name));
  for (const service of services) await expect(page.locator(`#${service.id} .an-deliverables li`)).toHaveText([...service.deliverables]);
  await expect(page.locator("#repair .an-repair-step")).toHaveCount(repair.steps.length);
  await expect(page.locator("#industries .an-industry h3")).toHaveText(industries.map((industry) => new RegExp(industry.name)));
  await expect(page.locator("#team .an-person")).toHaveCount(team.length);
  await expect(page.locator("#contact form")).toHaveCount(1);
  // The pictures carry the page (the lead's review of 2026-12-13): the hero's object, a photograph for every service with
  // a line under it, one for every step of the repair and a plate for every industry. Each says what it is to a reader who
  // cannot see it. What is in them is the pictures' own business.
  await expect(page.locator(".an-stage .an-object")).toHaveAttribute("role", "img");
  await expect(page.locator(".an-stage .an-object")).toHaveAttribute("aria-label", hero.object);
  const photographs = page.locator("#services figure.an-service-picture");
  await expect(photographs).toHaveCount(services.length);
  for (const [index, service] of services.entries()) {
    await expect(photographs.nth(index).locator("figcaption")).toHaveText(service.caption);
    expect(((await photographs.nth(index).locator("img, video").first().evaluate((picture) => picture.getAttribute("alt") ?? picture.getAttribute("aria-label"))) ?? "").trim().length, service.id).toBeGreaterThan(0);
  }
  await expect(page.locator("#repair figure.an-repair-picture")).toHaveCount(repair.steps.length);
  await expect(page.locator("#repair figure.an-repair-picture").last().locator("figcaption")).toHaveText(repair.analysisNote);
  await expect(page.locator("#industries .an-industry-picture")).toHaveCount(industries.length);
  // nothing of the first drawing of the page: no numbered figures, no rail of plies, no line screens
  await expect(page.locator(".an-plate, .an-rail, .an-kicker, .an-mono")).toHaveCount(0);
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

test("the services and the industries stand on the photographs' own black, with soft-edged pictures, and the page comes back to its light ground after them (ADR-0228 amendment 2)", async ({ page }) => {
  // The lead's second review (2026-12-14): the pictures on black sections read better than black pictures on a light
  // ground, and should look smoother. So from the band to the industries the ground is black, the words are the light
  // ones, and a photograph has no frame: its edges go out into the ground.
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const BLACK = "rgb(0, 0, 0)";
  const SNOW = "rgb(238, 240, 242)";
  for (const id of ["services", "industries"]) {
    const section = page.locator(`#${id}`);
    await expect(section, id).toHaveCSS("background-color", BLACK);
    await expect(section.locator("h2").first(), id).toHaveCSS("color", SNOW);
  }
  await expect(page.locator("#repair")).toHaveCSS("background-color", BLACK);
  // every service's photograph lets the ground through at its four edges, and nothing else is laid over it
  const pictures = page.locator("#services .an-service-picture .an-picture");
  await expect(pictures).toHaveCount(services.length);
  const masks = await pictures.evaluateAll((all) => all.map((picture) => { const style = getComputedStyle(picture); return style.maskImage || style.webkitMaskImage; }));
  for (const mask of masks) expect((mask.match(/linear-gradient/g) ?? []).length).toBe(2);
  // the service's words are read on black: its name in the light ink, what comes back too
  await expect(page.locator("#services .an-service h3").first()).toHaveCSS("color", SNOW);
  await expect(page.locator("#services .an-deliverables li").first()).toHaveCSS("color", SNOW);
  // the industries' plates run to the window's two edges, so no render ends at an edge of its own
  const plates = await page.locator("#industries .an-industry").evaluateAll((all) => all.map((plate) => { const box = plate.getBoundingClientRect(); return [Math.round(box.left), Math.round(box.right)]; }));
  expect(plates[0][0]).toBe(0);
  expect(plates[plates.length - 1][1]).toBe(await page.evaluate(() => document.documentElement.clientWidth));
  // and the first plate's words keep the page's margin: they start where the section's title does
  const [title, words] = await Promise.all(["#industries h2", "#industries .an-industry:first-child h3"].map((part) => page.locator(part).evaluate((element) => Math.round(element.getBoundingClientRect().left))));
  expect(Math.abs(title - words)).toBeLessThanOrEqual(1);
  // after the industries the ground comes back without an edge: a ramp at the section's foot, and the light sections after
  expect(await page.locator("#industries").evaluate((section) => getComputedStyle(section, "::after").backgroundImage)).toMatch(/linear-gradient/);
  await expect(page.locator("#approach")).toHaveCSS("background-color", "rgb(246, 247, 248)");
  await expect(page.locator("#approach h2").first()).toHaveCSS("color", "rgb(15, 17, 21)");
  await expect(page.locator("#team h2").first()).toHaveCSS("color", "rgb(15, 17, 21)");
});

test("the hero's button and the header's links take the page to their sections, and the sign in the corner is only a sign", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  // The hero has one button, to an engineer. What stood beside it is now a sign that the page goes on (the lead's review
  // of 2026-12-14, ADR-0228 amendment 4): in the first window's bottom right corner, not a link, and no press reaches it.
  await expect(page.locator("#top").getByRole("link")).toHaveCount(1);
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
  const talk = page.locator("#top").getByRole("link", { name: hero.primary.label });
  await expect(talk).toHaveAttribute("href", /#contact$/);
  await talk.click();
  await arrivedAt(page, "contact");
  // the header's links and, for the contact section, its button, each from the section before it
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  for (const item of primaryNav) {
    const id = item.href.slice(2);
    // the header leaves on the way down: a small move up brings it back with its links
    await page.mouse.move(720, 500);
    await page.mouse.wheel(0, -60);
    const link = id === "contact" ? page.locator(".an-header > .an-cta") : nav.getByRole("link", { name: item.label, exact: true });
    if (id === "contact") await expect(link).toHaveText(hero.primary.label);
    await link.click();
    await expect(page, item.label).toHaveURL(new RegExp(`/#${id}$`));
    await arrivedAt(page, id);
  }
});

/** The page back at its top by the visitor's own scrolling: the address keeps the place it named. */
async function backUp(page: Page): Promise<void> {
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
  await page.waitForTimeout(300);
}

test("a link in the header or the footer works a second time: a visitor who went to a section and came back up is taken there again", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  // on the page itself each is a plain link to the place, which the browser follows as often as it is pressed
  await expect(nav.getByRole("link", { name: "Approach", exact: true })).toHaveAttribute("href", "#approach");
  await nav.getByRole("link", { name: "Approach", exact: true }).click();
  await arrivedAt(page, "approach");
  await backUp(page);
  await nav.getByRole("link", { name: "Approach", exact: true }).click();
  await arrivedAt(page, "approach");
  // the header's button too
  await backUp(page);
  const talk = page.locator(".an-header > .an-cta");
  await expect(talk).toHaveAttribute("href", "#contact");
  await talk.click();
  await arrivedAt(page, "contact");
  await backUp(page);
  await talk.click();
  await arrivedAt(page, "contact");
  // the footer's, from the page's foot
  const foot = page.locator(".an-footer").getByRole("link", { name: "Team", exact: true });
  await foot.click();
  await arrivedAt(page, "team");
  await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "instant" }));
  await page.waitForTimeout(300);
  await foot.click();
  await arrivedAt(page, "team");
  // on a page kept from before the same links lead to the home page at the place
  await page.goto("/library");
  await expect(page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: "Approach", exact: true })).toHaveAttribute("href", "/#approach");
  await expect(page.locator(".an-header > .an-cta")).toHaveAttribute("href", "/#contact");
});

test("the hero's button works a second time too", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const talk = page.locator("#top").getByRole("link", { name: hero.primary.label });
  await talk.click();
  await arrivedAt(page, "contact");
  await backUp(page);
  await talk.click();
  await arrivedAt(page, "contact");
});

test("the logo takes the home page to its top, and the address gives up the place it named", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/#team");
  await arrivedAt(page, "team");
  await page.mouse.move(720, 500);
  await page.mouse.wheel(0, -60);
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

test("the hero's object is the logo's triangle as a studio render: there from the first paint, clear of the header, and held beside the stage's words", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const stage = page.locator(".an-stage");
  const object = stage.locator(".an-object");
  // The render is one of the build's own pictures, in the page as the server sends it (ADR-0228 amendment 6: the lead
  // chose it over the scene drawn live, which is gone). It fills its frame, whose shape is the picture's own.
  const photo = object.locator("img.an-object-photo").first();
  await expect(photo).toHaveAttribute("src", /^\/_next\/static\/media\/tribar-photo\.[\w-]+\.webp$/);
  await expect.poll(() => photo.evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth > 0)).toBe(true);
  await expect(object.locator("canvas, video")).toHaveCount(0);
  expect(await photo.evaluate((image: HTMLImageElement) => image.naturalWidth / image.naturalHeight)).toBeCloseTo(6.1 / 5.7, 2);
  const [around, held0] = [(await object.locator(".an-object-frame").boundingBox())!, (await photo.boundingBox())!];
  expect(Math.abs(held0.width - around.width)).toBeLessThan(1.5);
  expect(Math.abs(held0.height - around.height)).toBeLessThan(1.5);
  // beside the statement, in the window, and large: it is the page's first picture
  const [title, box] = [(await page.locator("#top h1").boundingBox())!, (await object.boundingBox())!];
  expect(box.x).toBeGreaterThanOrEqual(title.x + title.width - 4);
  expect(box.x + box.width).toBeLessThanOrEqual(1440);
  expect(box.width).toBeGreaterThan(1440 * 0.4);
  expect(box.height).toBeGreaterThan(900 * 0.6);
  // The lead, 2026-12-14: "move the triangle down, its too close to top" and "prolly descale it too". Its frame is well
  // under the header's bar, narrower than its column, and wholly in the window.
  const frame = (await object.locator(".an-object-frame").boundingBox())!;
  expect(frame.y).toBeGreaterThan(76 + 100);
  expect(frame.y + frame.height).toBeLessThanOrEqual(900);
  expect(frame.width).toBeLessThanOrEqual(box.width * 0.86 + 1);
  expect(frame.x).toBeGreaterThan(box.x + 20);
  expect(frame.x + frame.width).toBeLessThan(1440 - 20);
  // The stage says how far the page is through it: nothing at the top, all of it at its end.
  const through = () => stage.evaluate((element) => Number((element as HTMLElement).style.getPropertyValue("--stage-p")));
  await expect.poll(through).toBe(0);
  await expect(object).toBeVisible();
  await toStage(page, 0.5);
  await expect.poll(through).toBeGreaterThan(0.49);
  // The triangle is the hero's alone (the lead's choice of 2026-12-14, ADR-0228 amendment 7): once the problem's black
  // has come over the window it is taken away, and back at the hero it is there again.
  await expect(object).toBeHidden();
  await toStage(page, 1);
  await expect.poll(through).toBeGreaterThan(0.99); // the window scrolls by whole pixels, so the stage's end is read to a pixel
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await expect.poll(through).toBe(0);
  await expect(object).toBeVisible();
});

test("the triangle leans to the pointer as one picture, the light goes over it with the pointer, and it never turns", async ({ page }) => {
  // The lead, 2026-12-14: "why is it split? its a penrose triangle so its all connected", and of the turn: "get rid of
  // it". On the card where he chose the render he was told the light would glide over the carbon with the cursor.
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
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
  const shown = () => lights.evaluateAll((all) => Object.fromEntries(all.map((light) => [(light as HTMLElement).dataset.light, Number(getComputedStyle(light).opacity)])));
  expect(await lean()).toEqual([0, 0]);
  expect(await tilt.evaluate((element) => getComputedStyle(element).transform)).toMatch(/^(none|matrix3d\(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1,)/);
  // the pointer in the window's bottom right corner: the picture leans that way, whole, and the light is there
  for (let move = 0; move < 14; move++) {
    await page.mouse.move(1380 + (move % 2), 850);
    await page.waitForTimeout(60);
  }
  await expect.poll(async () => (await lean())[0]).toBeGreaterThan(0.3);
  expect((await lean())[1]).toBeGreaterThan(0.2);
  expect(Math.abs(await tilt.evaluate((element) => new DOMMatrix(getComputedStyle(element).transform).m13))).toBeGreaterThan(0.005);
  expect(await flatTurn()).toBeLessThan(0.5);
  await expect.poll(async () => (await shown()).right).toBeGreaterThan(0.25);
  let light = await shown();
  expect(light.down).toBeGreaterThan(0.15);
  // the top left corner: the light has crossed to the other side
  for (let move = 0; move < 30; move++) {
    await page.mouse.move(40 + (move % 2), 60);
    await page.waitForTimeout(60);
  }
  await expect.poll(async () => (await shown()).left).toBeGreaterThan(0.25);
  light = await shown();
  expect(light.up).toBeGreaterThan(0.15);
  expect(light.right).toBe(0);
  expect(light.down).toBe(0);
  // left alone the picture settles back into the logo, and the light only wanders a little
  await expect.poll(lean, { timeout: 8_000 }).toEqual([0, 0]);
  for (const share of Object.values(await shown())) expect(share).toBeLessThanOrEqual(0.4);
  // The light is drawn only while the triangle is seen: under the black of the stage's later frames nothing is asked of
  // it, and back at the hero it goes on again.
  await toStage(page, 0.5);
  await expect(object).toBeHidden();
  expect(await flatTurn()).toBeLessThan(0.5);
  await toStage(page, 0);
  await expect(object).toBeVisible();
  for (let move = 0; move < 14; move++) {
    await page.mouse.move(1380 + (move % 2), 850);
    await page.waitForTimeout(60);
  }
  await expect.poll(async () => (await shown()).right).toBeGreaterThan(0.25);
});

/** The page is taken to a share of the way through the first stage, in one move. */
const toStage = (page: Page, share: number) =>
  page.locator(".an-stage").evaluate((stage, share) => {
    const span = (stage as HTMLElement).offsetHeight - window.innerHeight;
    window.scrollTo({ top: Math.round((stage as HTMLElement).offsetTop + span * share), behavior: "instant" });
  }, share);
/** How much of an element is drawn: its own opacity times every opacity over it. */
const shown = (page: Page, part: string) =>
  page.locator(part).first().evaluate((element) => {
    let seen = 1;
    for (let at: Element | null = element; at; at = at.parentElement) seen *= Number(getComputedStyle(at).opacity);
    return seen;
  });

test("the first stage is held, not scrolled like an article: the hero gives way to the problem's statement and that to its lines, one at a time, in place, each on black with a picture of its own", async ({ page }) => {
  // The lead's review of 2026-12-14 (ADR-0228 amendment 4): a transition between the first two, not one long page. And
  // his choice of the same day for what stands beside the problem, "A picture for each problem": "Each problem brings
  // its own photo or loop on the right. That screen fades to black, because the pictures sit on black, and the triangle
  // stays in the hero only." (amendment 7.)
  await seenOpening(page);
  const errors = problems(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const stage = page.locator(".an-stage");
  await expect(stage).toHaveAttribute("data-frame", "0");
  // The hero stands and the problem's words are not seen, though they are in the window: nothing has scrolled.
  await expect.poll(() => shown(page, "#top h1")).toBe(1);
  await expect.poll(() => shown(page, "#an-problem-title")).toBe(0);
  for (const line of await page.locator("#problem .an-headache-words").all()) await expect(line).toHaveCSS("opacity", "0");
  // the problem lies over the window, clear: the page's grey and the triangle are what is seen, and none of its pictures
  const ground = page.locator("#problem");
  const figures = page.locator("#problem .an-problem-figure");
  await expect(figures).toHaveCount(problem.headaches.length + 1);
  /** Which of the problem's pictures are seen, in the page's order: the statement's, then each line's. */
  const pictured = () => figures.evaluateAll((all) => all.map((figure) => Number(getComputedStyle(figure).opacity) === 1));
  const unpictured = () => figures.evaluateAll((all) => all.map((figure) => Number(getComputedStyle(figure).opacity) === 0));
  await expect(ground).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  await expect(page.locator(".an-stage .an-object")).toBeVisible();
  await expect.poll(unpictured).toEqual([true, true, true, true, true]);
  const tops = () => Promise.all(["#top", "#problem", ".an-stage .an-object"].map((part) => page.locator(part).evaluate((element) => Math.round(element.getBoundingClientRect().top))));
  expect(await tops()).toEqual([0, 0, 0]);
  // the hero's button is the one that takes a press while the hero stands
  expect(await page.locator("#top .an-hero-actions .an-button").evaluate((button) => { const box = button.getBoundingClientRect(); return document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2)?.closest("a") === button; })).toBe(true);

  // A little of the scroll, and the statement stands where the hero stood. The window has not moved off the stage.
  await toStage(page, 0.25);
  await expect(stage).toHaveAttribute("data-frame", "1");
  await expect.poll(() => shown(page, "#top h1")).toBe(0);
  await expect.poll(() => shown(page, "#an-problem-title")).toBe(1);
  await expect.poll(() => shown(page, "#problem .an-problem-say .an-lede")).toBe(1);
  expect(await tops()).toEqual([0, 0, 0]);
  await expect(page.locator(".an-stage .an-scroll")).toHaveCSS("opacity", "0");
  for (const line of await page.locator("#problem .an-headache-words").all()) await expect(line).toHaveCSS("opacity", "0");
  // the screen has gone to black, the words are the light ones, and the triangle has gone with the hero
  await expect(ground).toHaveCSS("background-color", "rgb(0, 0, 0)");
  await expect(page.locator("#an-problem-title")).toHaveCSS("color", "rgb(238, 240, 242)");
  await expect(page.locator(".an-stage .an-object")).toBeHidden();
  // the statement's picture stands at the right, in the window under the header, and the statement is beside it
  await expect.poll(pictured).toEqual([true, false, false, false, false]);
  /** A picture of the problem is one of the build's own, loaded, and stands whole in the window at the right of `words`. */
  const beside = async (index: number, words: string, file: string) => {
    const image = figures.nth(index).locator("img");
    await expect(image).toHaveAttribute("src", new RegExp(`^/_next/static/media/${file}\\.[\\w-]+\\.webp$`));
    await expect.poll(() => image.evaluate((picture: HTMLImageElement) => picture.complete && picture.naturalWidth > 0)).toBe(true);
    const [text, picture] = [(await page.locator(words).boundingBox())!, (await figures.nth(index).locator(".an-picture").boundingBox())!];
    expect(text.x + text.width, `${file}: the words end where the picture's room begins`).toBeLessThanOrEqual(picture.x + 1);
    expect(picture.y).toBeGreaterThanOrEqual(76);
    expect(picture.y + picture.height).toBeLessThanOrEqual(900);
    expect(picture.x + picture.width).toBeLessThanOrEqual(1440);
    expect(picture.width, `${file} is large: it has the window's right half`).toBeGreaterThan(1440 * 0.45);
    expect(picture.height).toBeGreaterThan(900 * 0.5);
  };
  await beside(0, "#problem .an-problem-words", "problem-direction");
  const title = (await page.locator("#an-problem-title").boundingBox())!;
  expect(title.y).toBeGreaterThan(76);
  expect(title.y + title.height).toBeLessThan(900);

  // Further, and the lines take the statement's place, in the page's order, and one stands at a time (the lead,
  // 2026-12-14, of the four together: "theres just too much text here"; ADR-0228 amendment 5).
  const lines = page.locator("#problem .an-headache-words");
  await expect(lines).toHaveCount(problem.headaches.length);
  const files = { damage: "problem-damage", indication: "problem-indication", waiting: "problem-waiting", defend: "micrograph-wide" } as const;
  const risen = () => lines.evaluateAll((all) => all.map((line) => Number(getComputedStyle(line).opacity) === 1));
  const gone = () => lines.evaluateAll((all) => all.map((line) => Number(getComputedStyle(line).opacity) === 0));
  const dots = page.locator("#problem .an-problem-count > span");
  await expect(dots).toHaveCount(problem.headaches.length);
  const places: number[] = [];
  for (const [index, share] of [0.35, 0.53, 0.7, 0.9].entries()) {
    await toStage(page, share);
    await expect(stage).toHaveAttribute("data-frame", "2");
    const standing = problem.headaches.map((_, line) => line === index);
    await expect.poll(risen, { message: `line ${index + 1} stands` }).toEqual(standing);
    await expect.poll(gone, { message: `and the other lines are not seen` }).toEqual(standing.map((stands) => !stands));
    await expect.poll(() => shown(page, "#an-problem-title")).toBe(0);
    expect(await tops()).toEqual([0, 0, 0]);
    // it is in the window, under the header and beside the object, where the line before it stood
    const line = lines.nth(index);
    await expect(line).toContainText(problem.headaches[index].pain);
    await expect(line).toContainText(problem.headaches[index].relief);
    await expect.poll(() => line.evaluate((element) => new DOMMatrix(getComputedStyle(element).transform).m42)).toBe(0);
    const box = (await line.boundingBox())!;
    expect(box.y).toBeGreaterThan(76);
    expect(box.y + box.height).toBeLessThanOrEqual(900);
    places.push(Math.round(box.y));
    // its own picture is the one that is seen, beside it, on the black
    await expect(ground).toHaveCSS("background-color", "rgb(0, 0, 0)");
    await expect.poll(pictured, { message: `picture ${index + 1} stands` }).toEqual([false, ...standing]);
    await expect.poll(unpictured, { message: `and no other picture is seen` }).toEqual([true, ...standing.map((stands) => !stands)]);
    await beside(index + 1, `#problem .an-headache:nth-child(${index + 1}) .an-headache-words`, files[problem.headaches[index].picture]);
    // and the dot for it is the one in ink
    await expect.poll(() => dots.evaluateAll((all) => all.map((dot) => Number(getComputedStyle(dot).opacity) === 1))).toEqual(standing);
  }
  expect(new Set(places).size, "every line stands at the same height").toBe(1);

  // Back up, and the frames come back the way they went.
  await toStage(page, 0.25);
  await expect(stage).toHaveAttribute("data-frame", "1");
  await expect.poll(() => shown(page, "#an-problem-title")).toBe(1);
  await expect.poll(gone).toEqual([true, true, true, true]);
  await toStage(page, 0);
  await expect(stage).toHaveAttribute("data-frame", "0");
  await expect.poll(() => shown(page, "#top h1")).toBe(1);
  await expect.poll(() => shown(page, "#an-problem-title")).toBe(0);
  await expect(ground).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  await expect(page.locator(".an-stage .an-object")).toBeVisible();
  await expect.poll(unpictured).toEqual([true, true, true, true, true]);

  // The keyboard never lands on a button that is not seen: from the lines, the focus on the hero's button brings the hero back.
  await toStage(page, 0.9);
  await expect(stage).toHaveAttribute("data-frame", "2");
  await page.locator("#top .an-hero-actions .an-button").focus();
  await expect(stage).toHaveAttribute("data-frame", "0");
  await expect.poll(() => shown(page, "#top h1")).toBe(1);
  expect(errors).toEqual([]);
});

test("the bar that comes back on the way up is black over the page's black grounds and the logo's grey over the light ones", async ({ page }) => {
  // The lead's review of 2026-12-14 (ADR-0228 amendment 4).
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const header = page.locator(".an-header");
  /** The page is put a little under a section's top and moved up by the wheel, as a visitor does, so the bar comes back over it. */
  const backOver = async (id: string) => {
    await page.locator(`#${id}`).evaluate((section) => window.scrollTo({ top: section.getBoundingClientRect().top + window.scrollY + 600, behavior: "instant" }));
    await page.mouse.move(720, 500);
    await page.mouse.wheel(0, -60);
    await expect(header).toHaveAttribute("data-scroll", "shown");
  };
  // Over the held stage the bar is the logo's grey while the hero stands and black once the problem's black has come
  // (ADR-0228 amendment 7): the stage's frame is read from the scroll, as the stage reads it.
  const backOnStage = async (share: number) => {
    await toStage(page, share);
    await page.mouse.move(720, 500);
    await page.mouse.wheel(0, -40);
    await expect(header).toHaveAttribute("data-scroll", "shown");
  };
  await backOnStage(0.06);
  await expect(page.locator(".an-stage")).toHaveAttribute("data-frame", "0");
  await expect(header).not.toHaveAttribute("data-ground", "dark");
  await backOnStage(0.25);
  await expect(page.locator(".an-stage")).toHaveAttribute("data-frame", "1");
  await expect(header).toHaveAttribute("data-ground", "dark");
  await backOnStage(0.7);
  await expect(header).toHaveAttribute("data-ground", "dark");
  // the band comes out of that black, so the bar is black from the band's top
  await page.locator(".an-band").evaluate((band) => window.scrollTo({ top: band.getBoundingClientRect().top + window.scrollY + 60, behavior: "instant" }));
  await page.mouse.wheel(0, -40);
  await expect(header).toHaveAttribute("data-scroll", "shown");
  await expect(header).toHaveAttribute("data-ground", "dark");
  await backOver("services");
  await expect(header).toHaveAttribute("data-ground", "dark");
  await expect(header).toHaveCSS("background-color", "rgba(0, 0, 0, 0.84)");
  await expect(header.locator(".wordmark")).toHaveCSS("color", "rgb(238, 240, 242)");
  await expect(header.getByRole("link", { name: "Services", exact: true })).toHaveCSS("color", "rgb(238, 240, 242)");
  // the button is turned over: light, with the ink's words
  const button = header.locator("> .an-cta");
  await expect(button).toHaveCSS("background-color", "rgb(238, 240, 242)");
  await expect(button).toHaveCSS("color", "rgb(15, 17, 21)");
  await backOver("industries");
  await expect(header).toHaveAttribute("data-ground", "dark");
  await backOver("approach");
  await expect(header).not.toHaveAttribute("data-ground", "dark");
  await expect(header).toHaveCSS("background-color", "rgba(209, 213, 219, 0.86)");
  await expect(header.locator(".wordmark")).toHaveCSS("color", "rgb(15, 17, 21)");
  await expect(button).toHaveCSS("background-color", "rgb(15, 17, 21)");
  await backOver("team");
  await expect(header).not.toHaveAttribute("data-ground", "dark");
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
  // the hero stands, and the problem's words, which share its place on a wide window, are not drawn over it
  await expect.poll(() => shown(page, "#top h1")).toBe(1);
  expect(await shown(page, "#an-problem-title")).toBe(0);
  for (const line of await page.locator("#problem .an-headache-words").all()) await expect(line).toHaveCSS("opacity", "0");
  // nor its black ground, nor any of its pictures (amendment 7)
  await expect(page.locator("#problem")).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  for (const figure of await page.locator("#problem .an-problem-figure").all()) await expect(figure).toHaveCSS("opacity", "0");
  expect(await page.locator("#an-services-title .an-word > span").first().evaluate((word) => new DOMMatrix(getComputedStyle(word).transform).m42)).toBeGreaterThan(10);
  // If the script never comes, nothing stays hidden: after a wait the page is the plain one, every word in a plain run.
  await expect(root).not.toHaveClass(/an-js/, { timeout: 12_000 });
  await expect.poll(() => shown(page, "#an-problem-title")).toBe(1);
  for (const line of await page.locator("#problem .an-headache-words").all()) await expect(line).toHaveCSS("opacity", "1");
  for (const figure of await page.locator("#problem .an-problem-figure").all()) await expect(figure).toHaveCSS("opacity", "1");
});

test("the page's own script takes the words' entrance over and leaves the mark that hides them in place", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const root = page.locator("html");
  await expect(root).toHaveAttribute("data-an-live", "");
  await expect(root).toHaveClass(/(^| )an-js( |$)/);
  await expect(root).not.toHaveClass(/an-arming/);
  // refreshed in the middle of the stage, the frame that stands there is drawn and the hero's sign is not
  await toStage(page, 0.2);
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
  await expect.poll(() => shown(page, "#an-problem-title")).toBe(1);
  await expect.poll(() => shown(page, "#top .an-hero-inner")).toBe(0);
  await expect(page.locator(".an-stage .an-scroll")).toHaveCSS("opacity", "0");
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

test("the repair plays with the scroll: the section holds the window, the step in play is the open one, and a press on a step goes to it", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const track = page.locator("#repair .an-repair-track");
  await expect(track).toHaveAttribute("data-live", "");
  const steps = page.locator("#repair .an-repair-step");
  const playing = () => steps.evaluateAll((all) => all.map((step, index) => (step.hasAttribute("data-on") ? index : -1)).filter((index) => index >= 0));
  // at the section's top the first step plays, alone, and its picture is the one shown. The track's top falls between two
  // pixels (5362.81 at this width) and WebKit scrolls to the whole pixel below, which is 0.8 px short of the track: the
  // stage is then not yet held and reads 1. So the window is put on the first whole pixel inside the track, in every browser.
  await track.evaluate((element) => window.scrollTo({ top: Math.ceil(element.getBoundingClientRect().top + window.scrollY), behavior: "instant" }));
  await expect.poll(playing).toEqual([0]);
  await expect(page.locator("#repair .an-repair-picture[data-on]")).toHaveCount(1);
  await expect(steps.nth(0).getByRole("button")).toHaveAttribute("aria-current", "step");
  // the stage fills the window and stays in it while the track passes
  const stage = page.locator("#repair .an-repair-stage");
  expect(await stage.evaluate((element) => { const box = element.getBoundingClientRect(); return [Math.round(box.top), Math.round(box.height) >= window.innerHeight - 1]; })).toEqual([0, true]);
  // a press on a later step takes the page to where it plays
  const last = repair.steps.length - 1;
  await steps.nth(last).getByRole("button", { name: repair.steps[last].name }).click();
  await expect.poll(playing).toEqual([last]);
  expect(await stage.evaluate((element) => Math.round(element.getBoundingClientRect().top))).toBe(0);
  await expect(page.locator("#repair .an-repair-picture").nth(last)).toHaveAttribute("data-on", "");
  // and the scroll back up plays it backwards
  await steps.nth(1).getByRole("button", { name: repair.steps[1].name }).click();
  await expect.poll(playing).toEqual([1]);
});

test("an industry's plate opens under the pointer, at a press and at the keyboard's focus, one at a time", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const plates = page.locator("#industries .an-industry");
  await plates.first().scrollIntoViewIfNeeded();
  const open = () => plates.evaluateAll((all) => all.map((plate, index) => (plate.hasAttribute("data-on") ? index : -1)).filter((index) => index >= 0));
  await expect.poll(open).toEqual([0]);
  await expect(plates.nth(0).getByRole("button")).toHaveAttribute("aria-expanded", "true");
  // a press on the second's name
  await plates.nth(1).getByRole("button", { name: industries[1].name }).click();
  await expect.poll(open).toEqual([1]);
  await expect(plates.nth(1).getByRole("button")).toHaveAttribute("aria-expanded", "true");
  await expect(plates.nth(0).getByRole("button")).toHaveAttribute("aria-expanded", "false");
  await expect(plates.nth(1).locator(".an-industry-more")).toContainText(industries[1].text);
  // the open plate is the wide one
  const widths = await plates.evaluateAll((all) => all.map((plate) => plate.getBoundingClientRect().width));
  await expect.poll(async () => { const now = await plates.evaluateAll((all) => all.map((plate) => plate.getBoundingClientRect().width)); return now[1] > now[0] * 1.5 && now[1] > now[2] * 1.5; }).toBe(true);
  expect(widths).toHaveLength(industries.length);
  // the keyboard: the focus on the third's name opens it
  await plates.nth(2).getByRole("button").focus();
  await expect.poll(open).toEqual([2]);
});

test("Team login is the one way to the internal software, at the page's foot: it leads to the sign-in's address, which passes on to the workspace", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  // once on the page, in the footer's last row, and not in the header (the lead's review of 2026-12-13)
  await expect(page.locator("a[href='/login']")).toHaveCount(1);
  await expect(page.locator(".an-header")).not.toContainText("Team login");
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
    expect(errors).toEqual([]);
  });
}

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("the menu opens and closes, and the hero's words and buttons are all in the window's width", async ({ page }) => {
    await seenOpening(page);
    await page.goto("/");
    const nav = page.getByRole("navigation", { name: "Main navigation" });
    await expect(nav).toBeHidden();
    await expect(page.locator(".an-header > .an-cta")).toBeHidden();
    await page.getByRole("button", { name: "Open menu" }).click();
    await expect(nav).toBeVisible();
    await expect(nav.getByRole("link")).toHaveText([...primaryNav.filter((item) => item.href !== "/#contact").map((item) => item.label), hero.primary.label]);
    await page.getByRole("button", { name: "Close menu" }).click();
    await expect(nav).toBeHidden();
    await expect(page.getByRole("button", { name: "Open menu" })).toHaveAttribute("aria-expanded", "false");
    for (const part of ["#top h1", "#top .an-hero-lede", "#top .an-hero-actions .an-button"]) {
      const box = (await page.locator(part).boundingBox())!;
      expect(box.x, part).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width, part).toBeLessThanOrEqual(390);
    }
    // the object stands under the statement, as wide as the screen allows and inside it
    const object = (await page.locator(".an-stage .an-object").boundingBox())!;
    const words = (await page.locator("#top .an-hero-actions").boundingBox())!;
    expect(object.y).toBeGreaterThanOrEqual(words.y + words.height);
    expect(object.x).toBeGreaterThanOrEqual(0);
    expect(object.x + object.width).toBeLessThanOrEqual(390);
    expect(object.width).toBeGreaterThan(390 * 0.8);
    // a tap on one of the menu's links folds the menu and takes the page to the section
    await page.getByRole("button", { name: "Open menu" }).click();
    await nav.getByRole("link", { name: "Team", exact: true }).click();
    await expect(nav).toBeHidden();
    await arrivedAt(page, "team");
  });
});

test("the contact form sends nothing: it writes an email to the company's one address from what was typed", async ({ page }) => {
  await seenOpening(page);
  await page.goto("/#contact");
  const form = page.locator("#contact form");
  await form.scrollIntoViewIfNeeded();
  await expect(page.locator("#contact h2")).toHaveText(contact.title);
  await expect(form.locator(".an-form-note")).toHaveText("Nothing is sent from this page. Your email app opens with the message written, and you send it from there.");
  expect(await form.evaluate((element: HTMLFormElement) => [element.getAttribute("action"), element.method])).toEqual([null, "get"]);
  // one address, the words of its own mailto link, beside the form
  await expect(page.locator("#contact a[href^='mailto:']")).toHaveCount(1);
  await expect(page.locator("#contact").getByRole("link", { name: "chvalerio@ucsd.edu" })).toHaveAttribute("href", "mailto:chvalerio@ucsd.edu");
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

test("the old contact address lands on the home page's contact section", async ({ page }) => {
  await seenOpening(page);
  await page.goto("/contact");
  await expect(page).toHaveURL(/\/#contact$/);
  await arrivedAt(page, "contact");
  await expect(page.locator("#contact form")).toBeVisible();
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
    // the same page as the home page: the sections, the header over the hero, the footer; no form for an email list
    await expect(page).toHaveTitle("Anisotropy | Composites engineering");
    expect(await page.locator("main#main section[id]").evaluateAll((all) => all.map((section) => section.id))).toEqual(IDS);
    await expect(page.locator(".an-header")).toHaveClass("an-header");
    await expect(page.locator(".an-footer")).toHaveCount(1);
    await expect(page.locator(".early-form, .early-backdrop, .site-note")).toHaveCount(0);
    await expect(page.locator("link[rel=canonical]")).toHaveAttribute("href", /anisotropy\.dev\/?$/);
    expect(await page.locator("meta[name=robots]").getAttribute("content")).toContain("noindex");
    // Everything the page draws comes from a path the rule leaves alone: every picture has loaded, and none was sent back.
    await scrollThrough(page);
    const pictures = page.locator("main#main img");
    expect(await pictures.count()).toBeGreaterThanOrEqual(team.length + 1);
    await expect.poll(() => pictures.evaluateAll((all) => all.filter((image) => !((image as HTMLImageElement).complete && (image as HTMLImageElement).naturalWidth > 0)).map((image) => image.getAttribute("src")))).toEqual([]);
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
    // A header link is a place on this page, so the address the rule holds back is not asked for: the page goes to the section.
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: "Services", exact: true }).click();
    await expect.poll(() => new URL(page.url()).hash, { timeout: 15_000 }).toBe("#services");
    expect(new URL(page.url()).pathname).toBe("/");
    await arrivedAt(page, "services");
    await expect(page.locator("#top h1")).toContainText(hero.title[1]);
    // the footer's links and the logo too: none of them needs the address the rule holds back
    await page.locator(".an-footer").getByRole("link", { name: "Team", exact: true }).click();
    await arrivedAt(page, "team");
    await page.mouse.move(640, 400);
    await page.mouse.wheel(0, -60);
    await page.locator(".an-header .wordmark").click();
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
    expect(new URL(page.url()).pathname).toBe("/");
    expect(new URL(page.url()).hash).toBe("");
    // through all of it the page was never loaded again: nothing but its one question was sent back
    expect(sentBack.filter((request) => request !== "HEAD /")).toEqual([]);
    // Team login leads to the sign-in's address, which the rule leaves to the sign-in.
    expect(openWhileClosed("/login")).toBe(true);
    await expect(page.locator(".an-footer .an-team-login")).toHaveAttribute("href", "/login");
    expect(errors).toEqual([]);
  });

  test("behind the rule it fits a phone from top to foot, and the folded menu's links are places on it", async ({ page }) => {
    await seenOpening(page);
    const { sentBack } = closed;
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`${closed.origin}/early-access`);
    await expect(page.locator("#top h1")).toBeVisible();
    await scrollThrough(page);
    const seen = await page.evaluate(() => ({ page: document.documentElement.scrollWidth, window: window.innerWidth }));
    expect(seen.page).toBeLessThanOrEqual(seen.window);
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await page.getByRole("button", { name: "Open menu" }).click();
    await page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: "Team", exact: true }).click();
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

test("the page opens once in a tab on the mark and the name, then gives way to the hero; a second visit is there at once", async ({ page }) => {
  await page.goto("/", { waitUntil: "commit" });
  const opening = page.locator(".an-opening");
  await expect(opening).toHaveCount(1);
  // a picture only: it takes no press and is hidden from assistive technology
  await expect(opening).toHaveAttribute("aria-hidden", "true");
  await expect(opening).toHaveCSS("pointer-events", "none");
  await expect(opening.locator(".an-opening-name")).toHaveText("Anisotropy");
  // it is out of the way within a few seconds, by the stylesheet alone, and the hero's words are there
  await expect(opening).toBeHidden({ timeout: 8_000 });
  await expect(page.locator("#top h1")).toBeVisible();
  await expect.poll(() => page.locator("#top h1").evaluate((title) => Number(getComputedStyle(title).opacity)), { timeout: 8_000 }).toBe(1);
  // the same tab, again: no opening
  await page.reload({ waitUntil: "commit" });
  await expect(page.locator("html")).toHaveAttribute("data-an-seen", "");
  await expect(page.locator(".an-opening")).toBeHidden({ timeout: 500 });
  await expect(page.locator("#top h1")).toBeVisible();
});

test.describe("for a visitor who asks for reduced motion", () => {
  test.use({ reducedMotion: "reduce" });

  test("the page is there at once and whole: no opening, nothing waiting to rise in, the repair's steps all open", async ({ page }) => {
    const errors = problems(page);
    await page.goto("/");
    await expect(page.locator(".an-opening")).toBeHidden();
    await expect(page.locator("#top h1")).toBeVisible();
    await scrollThrough(page);
    // nothing marked to rise in is left transparent or moved, and no photograph is left covered
    const waiting = await page.locator("main#main [data-reveal]").evaluateAll((all) => all.filter((element) => { const style = getComputedStyle(element); return Number(style.opacity) < 1 || (style.transform !== "none" && style.transform !== "matrix(1, 0, 0, 1, 0, 0)"); }).length);
    expect(waiting).toBe(0);
    expect(await page.locator("main#main [data-reveal='picture'] .an-picture").evaluateAll((all) => all.filter((picture) => getComputedStyle(picture).clipPath !== "none").length)).toBe(0);
    // the triangle is its one picture: the moved lights are not fetched for a visitor who asks for stillness
    await expect(page.locator(".an-stage img.an-object-photo")).toHaveCount(1);
    // no title's word waits under its line, no line of the statement either, and the first stage is not held
    expect(await page.locator("main#main .an-word > span, #top h1 .an-hero-line > span").evaluateAll((all) => all.filter((word) => getComputedStyle(word).transform !== "none").length)).toBe(0);
    expect(await page.locator(".an-stage > .an-problem").evaluate((section) => getComputedStyle(section).position)).not.toBe("sticky");
    await expect(page.locator(".an-stage")).not.toHaveAttribute("data-frame", /./);
    // the repair holds nothing: its steps are a plain list, all open, under the pictures
    await expect(page.locator("#repair .an-repair-track")).not.toHaveAttribute("data-live", "");
    expect(await page.locator("#repair .an-repair-stage").evaluate((stage) => getComputedStyle(stage).position)).not.toBe("sticky");
    await expect(page.locator("#repair .an-repair-step[data-on]")).toHaveCount(repair.steps.length);
    // the object is the still triangle, and the stage's scroll does not play it
    expect(await page.locator(".an-stage").evaluate((stage) => getComputedStyle(stage).getPropertyValue("--stage-p").trim())).toMatch(/^(|0|0\.0+)$/);
    expect(errors).toEqual([]);
  });
});

test.describe("in a browser with scripting off", () => {
  test.use({ javaScriptEnabled: false });

  test("the page still says everything: the opening gives way by the stylesheet alone and no word waits for a script", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator(".an-opening")).toBeHidden({ timeout: 8_000 });
    await expect(page.locator("#top h1")).toBeVisible();
    for (const id of IDS.slice(1)) {
      const title = page.locator(`#${id} h2`).first();
      await title.scrollIntoViewIfNeeded();
      await expect(title, id).toBeVisible();
      expect(await title.evaluate((element) => Number(getComputedStyle(element).opacity)), id).toBe(1);
    }
    await expect(page.locator("#contact a[href^='mailto:']")).toBeVisible();
    await expect(page.locator(".an-footer .an-team-login")).toHaveAttribute("href", "/login");
    // the object is its picture, alone; the problem's lines are all there in a plain list, and so are the repair's steps
    await expect(page.locator(".an-stage img.an-object-photo")).toHaveCount(1);
    await expect(page.locator(".an-stage img.an-object-photo")).toBeVisible();
    for (const line of await page.locator("#problem .an-headache").all()) await expect(line).toBeVisible();
    await expect(page.locator("#problem .an-problem-count")).toBeHidden();
    await expect(page.locator("#repair .an-repair-step")).toHaveCount(repair.steps.length);
    for (const step of await page.locator("#repair .an-repair-step p").all()) await expect(step).toBeVisible();
  });
});
