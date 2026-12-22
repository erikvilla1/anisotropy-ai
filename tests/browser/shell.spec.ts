import { test, expect, type Page } from "@playwright/test";
import { wheel } from "./wheel";
import { primaryNav, shownSocialLinks } from "../../lib/site-nav";
import { company, footer as footerWords, hero, menu as menuWords } from "../../lib/site-content";
import { seenOpening } from "./site";

// The site's shell (ADR-0228 and its amendments 1 and 9; the rules it keeps are ADR-0077 amendment 16's and ADR-0058
// amendment 2's): the 404 page, the titles, the menu's keyboard order, the footer, Back to top and the workspace header's
// way back to the projects. Runs against the built site.
//
// And the header on scroll (components/header-scroll.ts, components/site-shell.tsx). `data-scroll` on the header says
// where the page is going: absent at the page's top, "away" or "hidden" on the way down, "shown" on the way up. The
// header is fixed to the window on every page. On a page kept from before it is a bar in the logo's mist grey, the page
// keeps its room, and the bar leaves on the way down and comes back on the way up. On the public page it has no ground
// and stays where it is: only its logo leaves on the way down, and the two controls stay (ADR-0228 amendment 9).

const HEADER_TALL = 76; // app/site.css: --an-header-h, 64 px up to a 700 px window
const HEADER_TALL_PHONE = 64;
const CLEAR = "rgba(0, 0, 0, 0)";
const MIST = "rgb(209, 213, 219)"; // app/site.css: --an-mist, the logo's grey
/** A page kept from before, long enough to scroll: the materials library. */
const KEPT = "/library";

const header = (page: Page) => page.locator(".an-header");
/** Where the header is in the window, how it is drawn and what state it is in. */
const bar = (page: Page) =>
  header(page).evaluate((element) => {
    const box = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    // "+ 0": a top a hair above the window's edge rounds to -0, which is not 0 to a strict comparison (WebKit, 2026-12-12)
    return { top: Math.round(box.top) + 0, bottom: Math.round(box.bottom) + 0, position: style.position, ground: style.backgroundColor, state: (element as HTMLElement).dataset.scroll ?? "top" };
  });
const pageY = (page: Page) => page.evaluate(() => Math.round(window.scrollY));
/** The bar has slid into the window, or out of it. In is read with its state: just after a script has scrolled the page down,
 * a bar that showed is still sliding out from the window's top, and its edge alone reads 0 until it has moved (seen in Firefox,
 * where a wheel's scroll can come most of a second after the event, ADR-0114). */
const barIn = (page: Page) =>
  expect.poll(async () => { const { top, state } = await bar(page); return { top, state }; }).toEqual({ top: 0, state: "shown" });
const barOut = (page: Page) => expect.poll(async () => (await bar(page)).bottom).toBeLessThanOrEqual(0);
/** Across the window's top, at the bar's middle line, what is drawn is the header and not the page under it. */
const barOnTop = (page: Page) => page.evaluate(() => [0.05, 0.5, 0.95].every((share) => Boolean(document.elementFromPoint(window.innerWidth * share, 36)?.closest(".an-header"))));
/** The menu's sheet, and the press that opens it. A press that comes before the page's script has taken the button over
 * opens nothing: press until it has. */
const sheet = (page: Page) => page.getByRole("navigation", { name: "Main navigation" });
async function openMenu(page: Page): Promise<void> {
  const toggle = page.locator(".an-header .an-menu-toggle");
  await expect(async () => {
    if ((await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
    await expect(toggle).toHaveAttribute("aria-expanded", "true", { timeout: 500 });
  }).toPass({ timeout: 10_000 });
  await expect(sheet(page)).toBeVisible();
}
/** How much of the header's logo is drawn. */
const logoShown = (page: Page) => page.locator(".an-header .wordmark").evaluate((logo) => Number(getComputedStyle(logo).opacity));
/** Where the page's content and its foot start, and how tall the page is: none of it may change as the header comes and goes. */
const places = (page: Page) =>
  page.evaluate(() => [
    Math.round(document.querySelector("main")!.getBoundingClientRect().top + window.scrollY),
    Math.round(document.querySelector(".an-footer")!.getBoundingClientRect().top + window.scrollY),
    document.documentElement.scrollHeight,
  ]);
/** The page has stopped scrolling. */
const atRest = (page: Page) =>
  expect.poll(async () => {
    const before = await pageY(page);
    await page.waitForTimeout(150);
    return (await pageY(page)) === before;
  }).toBe(true);
const dropFocus = (page: Page) => page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
/** The page is taken to `top` in one move, as the scroll bar makes, whatever the page's own scroll behaviour. */
const jumpTo = (page: Page, top: number) => page.evaluate((y) => window.scrollTo({ top: y, behavior: "instant" }), top);

test("an unknown address gets the site's own 404 page, with one title and the skip link's target", async ({ page }) => {
  const answer = await page.goto("/this-page-does-not-exist");
  expect(answer?.status()).toBe(404);
  await expect(page).toHaveTitle("Page not found | Anisotropy");
  expect(await page.locator("title").count()).toBe(1);
  await expect(page.locator("main#main h1")).toHaveText("Page not found");
  await expect(page.locator("main#main").getByRole("link", { name: "Home", exact: true })).toHaveAttribute("href", "/");
  await expect(page.locator("main#main").getByRole("link", { name: "Workspace", exact: true })).toHaveAttribute("href", "/workspace");
  // the site's dark ground, not the framework's white page
  expect(await page.evaluate(() => getComputedStyle(document.body).backgroundColor)).not.toBe("rgb(255, 255, 255)");
});

test("an unknown address under an old one or under the workspace keeps the 404 page's own header and footer", async ({ page }) => {
  const hydration: string[] = [];
  page.on("console", (m) => { if (m.type() === "error" && /hydrat/i.test(m.text())) hydration.push(m.text()); });
  // /workspace/cad is a section again (ADR-0124); an address under it is not
  for (const path of ["/studio/x", "/workspace/cad/x"]) {
    await page.goto(path);
    await expect(page.locator("main#main h1"), path).toHaveText("Page not found");
    await expect(page.locator(".an-header.is-plain"), path).toBeVisible();
    await expect(page.locator(".chat-site-header"), path).toHaveCount(0);
    await expect(page.locator(".an-footer"), path).toBeVisible();
  }
  expect(hydration).toEqual([]);
});

test("every page's title is its name and the site's, and the home's says what the company is", async ({ page }) => {
  await seenOpening(page);
  for (const [path, title] of [
    ["/", "Anisotropy | Composites engineering"],
    ["/library", "Materials library | Anisotropy"],
    ["/workspace", "Workspace | Anisotropy"],
    ["/workspace/fea/view", "Viewer | Anisotropy"],
  ]) {
    await page.goto(path);
    await expect(page, path).toHaveTitle(title);
    expect(await page.locator("meta[name=description]").getAttribute("content"), path).toBeTruthy();
  }
});

test("the header is the logo and two controls, the menu's button and the way to an engineer; the menu lists the page's sections; the footer has the name, the same sections and the team's way in (ADR-0228 amendments 1 and 9)", async ({ page }) => {
  await seenOpening(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const places = primaryNav.filter((item) => item.href !== "/#contact");
  // the header's own parts: the logo at the left, the two controls together at the right
  expect(await header(page).evaluate((element) => [...element.children].map((child) => child.className))).toEqual(["wordmark", "an-menu-toggle", "an-cta"]);
  const [logo, button, talkBox] = await Promise.all([".wordmark", ".an-menu-toggle", ".an-cta"].map(async (part) => (await header(page).locator(`:scope > ${part}`).boundingBox())!));
  expect(logo.x + logo.width).toBeLessThan(1440 * 0.3);
  expect(button.x).toBeGreaterThan(1440 * 0.75);
  expect(talkBox.x - (button.x + button.width)).toBeLessThanOrEqual(16);
  expect(talkBox.x + talkBox.width).toBeLessThanOrEqual(1440);
  // The header's one solid button is the page's one ask: the way to an engineer. A press opens the form over the page
  // (tests/browser/site.spec.ts); without the page's script it is a link to the page's last section.
  const talk = header(page).locator(":scope > .an-cta");
  await expect(talk).toBeVisible();
  await expect(talk).toHaveText(hero.primary.label);
  await expect(talk).toHaveAttribute("href", "#contact");
  // the menu's button says what it does, and what it opens is not seen until it is pressed
  const toggle = page.getByRole("button", { name: "Open menu" });
  await expect(toggle).toHaveText(menuWords.open);
  await expect(toggle).toHaveAttribute("aria-controls", "site-menu");
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  const nav = sheet(page);
  await expect(nav).toBeHidden();
  await openMenu(page);
  await expect(page.getByRole("button", { name: "Close menu" })).toHaveText(menuWords.close);
  // the page's sections, in the page's order, set large; on the page itself each is a plain link to its place, which
  // the browser follows without asking the server for anything
  const row = await nav.locator(".an-menu-places a").evaluateAll((links) => ({ names: links.map((a) => a.textContent?.trim()), hrefs: links.map((a) => a.getAttribute("href")), sizes: links.map((a) => Number.parseFloat(getComputedStyle(a).fontSize)) }));
  expect(row.names).toEqual(places.map((item) => item.label));
  expect(row.names).toEqual(["Services", "Industries", "Approach", "Team"]);
  expect(row.hrefs).toEqual(["#services", "#industries", "#approach", "#team"]);
  expect(places.map((item) => item.href)).toEqual(row.hrefs.map((href) => `/${href}`));
  for (const size of row.sizes) expect(size).toBeGreaterThanOrEqual(38);
  // at the sheet's foot: the way to an engineer again, and the company's pages elsewhere, each in a new tab
  await expect(nav.locator(".an-menu-foot .an-button")).toHaveText(hero.primary.label);
  await expect(nav.locator(".an-menu-foot .an-button")).toHaveAttribute("href", "#contact");
  const outside = nav.locator(".an-menu-foot a[target='_blank']");
  await expect(outside).toHaveCount(shownSocialLinks().length);
  for (const [index, link] of shownSocialLinks().entries()) {
    await expect(outside.nth(index)).toHaveAttribute("href", link.href);
    await expect(outside.nth(index)).toHaveAttribute("rel", "noopener noreferrer");
    await expect(outside.nth(index)).toHaveAccessibleName(`Anisotropy on ${link.label} (opens in a new tab)`);
  }
  // The team's way in is not in the header or the menu (the lead's review of 2026-12-13), and nothing of the header the
  // site had before is: no row of links, no Workspace button, no Resources, no About, no panel of service pages.
  await expect(header(page).locator("a[href='/login']")).toHaveCount(0);
  await expect(nav.locator("a[href='/login']")).toHaveCount(0);
  for (const name of ["Team login", "Workspace", "Resources", "About", "Contact us", "Early access"]) await expect(header(page).getByRole("link", { name, exact: true })).toHaveCount(0);
  await expect(page.locator(".site-header, .services-menu, .services-panel, .header-cta, .an-nav")).toHaveCount(0);
  // the focus went to the first place when the sheet opened; Escape closes it and gives the focus back to its button
  await expect(nav.getByRole("link", { name: "Services", exact: true })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(nav).toBeHidden();
  await expect(page.getByRole("button", { name: "Open menu" })).toBeFocused();
  // a press on the dimmed page beside the sheet closes it too
  await openMenu(page);
  await page.mouse.click(200, 500);
  await expect(nav).toBeHidden();
  await expect(page.getByRole("button", { name: "Open menu" })).toHaveAttribute("aria-expanded", "false");

  // The footer: the name across the page, what the company is and where, the page's sections, the company's pages
  // elsewhere, each in a new tab (ADR-0077 amendment 60), the address to write to, and one quiet row with the year, the
  // note on the pictures, the team's way in and the way back to the top.
  const foot = page.locator(".an-footer");
  await foot.scrollIntoViewIfNeeded();
  const name = foot.locator(".an-footer-name");
  await expect(name).toHaveAttribute("href", "/");
  await expect(name).toHaveAccessibleName("Anisotropy home");
  await expect(name).toHaveText("Anisotropy");
  // the name is the footer's picture: it runs most of the page's width, inside the window
  const wide = await name.evaluate((element) => { const box = element.getBoundingClientRect(); return { left: box.left, right: box.right, share: box.width / window.innerWidth }; });
  expect(wide.left).toBeGreaterThanOrEqual(0);
  expect(wide.right).toBeLessThanOrEqual(1440);
  expect(wide.share).toBeGreaterThan(0.75);
  // what the company does, and nothing under it (the lead, 2026-12-14, of the place's line under it: "get rid of")
  await expect(foot.locator(".an-footer-brand p")).toHaveText(company.descriptor);
  await expect(foot).not.toContainText("San Diego");
  expect(await foot.locator(".an-footer-grid a[href^='#']").evaluateAll((links) => links.map((a) => [a.textContent?.trim(), a.getAttribute("href")]))).toEqual(
    primaryNav.map((item) => [item.label, item.href.slice(1)]),
  );
  const elsewhere = foot.getByRole("list", { name: "Anisotropy elsewhere" }).getByRole("link");
  await expect(elsewhere).toHaveCount(shownSocialLinks().length);
  for (const [index, link] of shownSocialLinks().entries()) {
    await expect(elsewhere.nth(index)).toHaveAttribute("href", link.href);
    await expect(elsewhere.nth(index)).toHaveAttribute("target", "_blank");
    await expect(elsewhere.nth(index)).toHaveAttribute("rel", "noopener noreferrer");
    await expect(elsewhere.nth(index)).toHaveAccessibleName(`Anisotropy on ${link.label} (opens in a new tab)`);
  }
  await expect(foot.locator(".an-footer-grid a[href^='mailto:']")).toHaveCount(1);
  const last = foot.locator(".an-footer-row");
  await expect(last).toContainText(`© ${new Date().getFullYear()} Anisotropy`);
  // the team's way in: here, once on the page, a plain link in the row's own small type and not a button
  const login = last.getByRole("link", { name: footerWords.teamLogin.label });
  await expect(login).toHaveAttribute("href", "/login");
  await expect(page.locator("a[href='/login']")).toHaveCount(1);
  expect(await login.evaluate((link) => { const style = getComputedStyle(link); return [style.backgroundColor, style.borderTopWidth, parseFloat(style.fontSize) <= 14]; })).toEqual(["rgba(0, 0, 0, 0)", "0px", true]);
  await expect(last.getByRole("link", { name: "Back to top" })).toBeVisible();
  await expect(foot.locator(".an-footer-note")).toHaveText(footerWords.note);
  // no tagline of the product the site sold, no release stage, no list to join
  await expect(foot).not.toContainText(/Composites\. Calculated\.|Closed beta|early access|Workspace|Resources/i);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  // on a page kept from before, the same items lead to the home page at their places
  await page.goto(KEPT);
  expect(await page.locator(".an-menu .an-menu-places a").evaluateAll((links) => links.map((a) => a.getAttribute("href")))).toEqual(places.map((item) => item.href));
  await expect(header(page).locator(":scope > .an-cta")).toHaveAttribute("href", "/#contact");
  await expect(header(page).locator(":scope > .an-cta")).toHaveText(hero.primary.label);
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("the menu's sheet covers the phone's window and takes the focus to its links, and Escape or Tab past its end closes it", async ({ page }) => {
    await seenOpening(page);
    await page.goto("/");
    const toggle = page.getByRole("button", { name: "Open menu" });
    await expect(toggle).toHaveAttribute("aria-controls", "site-menu");
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    const nav = sheet(page);
    await expect(nav).toBeHidden();
    await openMenu(page);
    await expect(page.getByRole("button", { name: "Close menu" })).toHaveAttribute("aria-expanded", "true");
    await expect(nav.getByRole("link", { name: "Services", exact: true })).toBeFocused();
    // the sections and, after them, the way to an engineer, each tall enough for a finger; the team's way in is not among them
    await expect(nav.locator(".an-menu-places a, .an-menu-foot .an-button")).toHaveText([...primaryNav.filter((item) => item.href !== "/#contact").map((item) => item.label), hero.primary.label]);
    for (const link of await nav.locator(".an-menu-places a, .an-menu-foot .an-button").all()) expect((await link.boundingBox())!.height).toBeGreaterThanOrEqual(44);
    await expect(nav.locator(".an-menu-foot .an-button")).toHaveAttribute("href", "#contact");
    await expect(nav.locator("a[href='/login']")).toHaveCount(0);
    // The sheet covers the window from its top to its foot, under the header's logo and two controls, with nothing wider
    // than the screen. It slides in from the right (app/site.css, .an-menu-sheet: 0.6 s), so where it stands is read
    // until it has come to rest.
    await expect.poll(async () => { const box = (await nav.boundingBox())!; return [Math.round(box.x), Math.round(box.y), Math.round(box.width), Math.round(box.height)]; }).toEqual([0, 0, 390, 844]);
    expect(await bar(page)).toMatchObject({ top: 0, bottom: HEADER_TALL_PHONE, position: "fixed" });
    for (const part of [".wordmark", ".an-menu-toggle", ".an-cta"]) {
      expect(await header(page).locator(`:scope > ${part}`).evaluate((element) => { const box = element.getBoundingClientRect(); return document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2)?.closest(".an-header") !== null; }), part).toBe(true);
    }
    const first = (await nav.locator(".an-menu-places a").first().boundingBox())!;
    expect(first.y).toBeGreaterThanOrEqual(HEADER_TALL_PHONE);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.keyboard.press("Escape");
    await expect(nav).toBeHidden();
    await expect(page.getByRole("button", { name: "Open menu" })).toBeFocused();
    // Tab past the sheet's last link, into the page, closes it too
    await openMenu(page);
    await nav.getByRole("link").last().focus();
    const inMenu = () => page.evaluate(() => Boolean(document.activeElement?.closest(".an-header, .an-menu")));
    for (let presses = 0; presses < 3 && (await inMenu()); presses++) await page.keyboard.press("Tab");
    expect(await inMenu()).toBe(false);
    await expect(nav).toBeHidden();
  });

  test("a link of the menu closes it and takes the page to its section", async ({ page }) => {
    await seenOpening(page);
    await page.goto("/");
    await openMenu(page);
    const nav = sheet(page);
    await nav.getByRole("link", { name: "Industries", exact: true }).click();
    await expect(nav).toBeHidden();
    await expect(page).toHaveURL(/\/#industries$/);
    await expect.poll(() => page.locator("#industries").evaluate((section) => Math.round(section.getBoundingClientRect().top))).toBeLessThanOrEqual(HEADER_TALL_PHONE + 80);
    await expect(page.getByRole("button", { name: "Open menu" })).toHaveAttribute("aria-expanded", "false");
  });

  test("the viewer's header links back to the projects", async ({ page }) => {
    await page.goto("/workspace/fea/view"); // the sections' pages carry "All projects" in their own toolbar
    await expect(page.locator(".site-header").getByRole("link", { name: "All projects" })).toHaveAttribute("href", "/workspace");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  });

  test("on a page kept from before the bar stays while its menu is open, and the page does not scroll under the sheet; closed, the bar goes on the way down", async ({ page, browserName }) => {
    await page.goto(KEPT);
    await page.mouse.move(195, 700);
    await wheel(page, 1500);
    await expect(header(page)).toHaveAttribute("data-scroll", "away");
    await wheel(page, -150);
    await barIn(page);
    await openMenu(page);
    const nav = sheet(page);
    // A wheel with the menu open moves neither the page nor the bar.
    await page.mouse.wheel(0, 400);
    await page.waitForTimeout(400);
    expect(await pageY(page)).toBe(1350);
    expect(await bar(page)).toMatchObject({ top: 0, position: "fixed", state: "shown" });
    await expect(nav).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    // Closed by Escape, the keyboard's focus is on the menu's button: the bar stays for it. Firefox keeps to the letter of
    // :focus-visible's rule, where focus a script moves on from an element without the ring has none either: the menu was opened
    // by a click, so its first link had none, and nor has the button after Escape. There nothing shows the focus, and the bar goes
    // (ADR-0114).
    await page.keyboard.press("Escape");
    await expect(nav).toBeHidden();
    await wheel(page, 200);
    await expect.poll(() => pageY(page)).toBe(1550);
    await page.waitForTimeout(400);
    expect((await bar(page)).state).toBe(browserName === "firefox" ? "hidden" : "shown");
    // The focus gone, the next scroll down sends it away.
    await dropFocus(page);
    await wheel(page, 200);
    await barOut(page);
    await expect(header(page)).toHaveAttribute("data-scroll", "hidden");
  });

  test("a menu opened at the page's top stays with its bar, and the page stays where it is under it", async ({ page }) => {
    await page.goto(KEPT);
    await openMenu(page);
    const nav = sheet(page);
    await page.mouse.move(195, 700);
    await page.mouse.wheel(0, 500);
    await page.waitForTimeout(400);
    expect(await pageY(page)).toBe(0);
    // The header is fixed to the window (ADR-0228).
    expect(await bar(page)).toMatchObject({ top: 0, bottom: HEADER_TALL_PHONE, position: "fixed", state: "top" });
    await expect(nav).toBeVisible();
  });
});

test("Back to top takes the focus to the top with the page", async ({ page }) => {
  await seenOpening(page);
  for (const path of ["/", KEPT]) {
    await page.goto(path);
    await page.getByRole("link", { name: "Back to top" }).click();
    await expect(page.locator(".an-header .wordmark"), path).toBeFocused();
    await expect.poll(() => page.evaluate(() => window.scrollY), path).toBe(0);
    expect(new URL(page.url()).hash, path).toBe("");
    // The logo that took the focus is the header's at the page's top, not the bar that comes back on the way up.
    await expect(header(page), path).not.toHaveAttribute("data-scroll", /.+/);
    // The press brings the bar in with the focus, and it slides for half a second: about 340 ms to its last half pixel.
    // A browser whose scroll to the top is shorter than that has the page at the top while the bar is still a pixel
    // short (WebKit read -1 on both tries, 2026-12-13; the "-0" above was the same slide a moment later). So it is read
    // once it has come to rest, and must rest at the window's edge.
    await expect.poll(async () => { const { top, position, state } = await bar(page); return { top, position, state }; }, path).toEqual({ top: 0, position: "fixed", state: "top" });
  }
});

test("on a page kept from before the header leaves as the page scrolls down and comes back as a bar on the way up, wherever the page is", async ({ page }) => {
  await page.goto(KEPT);
  // At the page's top it is a bar in the logo's grey over the white page, fixed to the window, and the page starts
  // under it.
  const atTop = await bar(page);
  expect(atTop).toEqual({ top: 0, bottom: HEADER_TALL, position: "fixed", ground: MIST, state: "top" });
  const before = await places(page);
  expect(before[0]).toBeGreaterThanOrEqual(HEADER_TALL);
  await page.mouse.move(720, 500);
  // Down: once the page has gone its height, it is put above the window.
  await wheel(page, 1200);
  await expect.poll(() => pageY(page)).toBe(1200);
  await expect(header(page)).toHaveAttribute("data-scroll", "away");
  expect((await bar(page)).bottom).toBeLessThanOrEqual(0);
  // A few pixels back up are not a scroll up.
  await wheel(page, -3);
  await expect.poll(() => pageY(page)).toBe(1197);
  await expect(header(page)).toHaveAttribute("data-scroll", "away");
  // Up: the bar slides in at the window's top, over the page, with the page nowhere near its top.
  await wheel(page, -100);
  await expect(header(page)).toHaveAttribute("data-scroll", "shown");
  expect(await header(page).evaluate((element) => getComputedStyle(element).transitionProperty)).toContain("transform");
  await barIn(page);
  expect(await bar(page)).toEqual({ top: 0, bottom: HEADER_TALL, position: "fixed", ground: MIST, state: "shown" });
  expect(await pageY(page)).toBe(1097);
  expect(await barOnTop(page)).toBe(true);
  // Nothing in the page has moved for it.
  expect(await places(page)).toEqual(before);
  // A few pixels down do not send it away; a scroll down does, and it slides out.
  await wheel(page, 3);
  await expect.poll(() => pageY(page)).toBe(1100);
  await expect(header(page)).toHaveAttribute("data-scroll", "shown");
  await wheel(page, 100);
  await expect(header(page)).toHaveAttribute("data-scroll", "hidden");
  await barOut(page);
  expect(await places(page)).toEqual(before);
  // Back at the page's top it is the header the page opened with, where and as it was.
  await wheel(page, -5000);
  await expect.poll(() => pageY(page)).toBe(0);
  await expect(header(page)).not.toHaveAttribute("data-scroll", /.+/);
  await expect.poll(() => bar(page)).toEqual(atTop);
  expect(await places(page)).toEqual(before);
});

test("the focus brings the bar in without moving the page and keeps it there, and what takes the focus further up the page is not left under it", async ({ page }) => {
  await page.goto(KEPT);
  await page.mouse.move(720, 500);
  await wheel(page, 2400);
  await expect.poll(() => pageY(page)).toBe(2400);
  await expect(header(page)).toHaveAttribute("data-scroll", "away");
  // Tab from the page's start: the skip link, then the logo. The bar comes for it, and the page stays where it is.
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(page.locator(".an-header .wordmark")).toBeFocused();
  await barIn(page);
  expect(await bar(page)).toMatchObject({ position: "fixed", state: "shown" });
  expect(await pageY(page)).toBe(2400);
  // With the keyboard's focus in it the bar stays on the way down as well.
  await wheel(page, 400);
  await expect.poll(() => pageY(page)).toBe(2800);
  await page.waitForTimeout(400);
  expect(await bar(page)).toMatchObject({ top: 0, state: "shown" });
  // Once the focus has left, a scroll down sends it away.
  await dropFocus(page);
  await wheel(page, 100);
  await barOut(page);
});

test("fixed to the window the header keeps its room in a page kept from before, at each of its heights, so nothing moves", async ({ page }) => {
  for (const [width, height, tall] of [[1440, 1000, HEADER_TALL], [1100, 800, HEADER_TALL], [800, 900, HEADER_TALL], [390, 844, HEADER_TALL_PHONE]]) {
    await page.setViewportSize({ width, height });
    await page.goto(KEPT);
    expect((await bar(page)).bottom, `${width} px`).toBe(tall);
    const before = await places(page);
    // the page's content starts under the bar, never behind it
    expect(before[0], `${width} px`).toBeGreaterThanOrEqual(tall);
    await page.mouse.move(width / 2, height / 2);
    await wheel(page, 900);
    await expect(header(page), `${width} px`).toHaveAttribute("data-scroll", "away");
    expect(await places(page), `${width} px`).toEqual(before);
    await wheel(page, -100);
    await barIn(page);
    expect(await bar(page), `${width} px`).toMatchObject({ top: 0, bottom: tall, position: "fixed", state: "shown" });
    expect(await places(page), `${width} px`).toEqual(before);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `${width} px`).toBe(true);
  }
});

test("what stays in view under the window's top keeps clear of the bar: the library's two lists", async ({ page }) => {
  await page.goto("/library");
  await page.mouse.move(720, 500);
  for (const [tab, name] of [["Materials", ".material-list"], ["Physics & references", ".topic-list"]]) {
    await page.getByRole("tab", { name: tab }).click();
    const list = page.locator(name).first();
    await expect(list).toBeVisible();
    // Far enough down for the list to be held under the window's top, then up a little for the bar.
    const start = await list.evaluate((element) => Math.round(element.getBoundingClientRect().top + window.scrollY));
    await jumpTo(page, start + 400);
    await wheel(page, -100);
    await barIn(page);
    await atRest(page);
    const top = await list.evaluate((element) => Math.round(element.getBoundingClientRect().top));
    expect(top, name).toBeGreaterThanOrEqual((await bar(page)).bottom);
    expect(top, name).toBeLessThan(200);
  }
});

test("every page kept from before says its content is to be changed; the public page, the workspace and the team's sign-in do not (ADR-0077 amendments 81 and 82)", async ({ page }) => {
  await seenOpening(page);
  const WORDS = "All content and values displayed to be changed";
  /** The chip is under the header's bar and over the page's first line, touching neither, inside the window. */
  const placed = (page: Page) =>
    page.locator(".site-note").evaluate((chip) => {
      const [box, style] = [chip.getBoundingClientRect(), getComputedStyle(chip)];
      const head = document.querySelector(".an-header")!.getBoundingClientRect();
      let first = Infinity;
      for (const element of document.querySelectorAll("main *")) {
        if (element.childElementCount || !element.textContent?.trim()) continue;
        const at = element.getBoundingClientRect();
        if (at.width > 0 && at.height > 0 && at.top >= head.bottom - 1) first = Math.min(first, at.top);
      }
      return { where: style.position, press: style.pointerEvents, underHeader: box.top >= head.bottom, overWords: box.bottom <= first, inWindow: box.left >= 0 && box.right <= window.innerWidth };
    });
  for (const path of ["/library", "/data", "/calculator", "/no-such-page"]) {
    await page.goto(path);
    const note = page.locator(".site-note");
    await expect(note, path).toHaveText(WORDS);
    await expect(note, path).toBeVisible();
    expect(await placed(page), path).toEqual({ where: "absolute", press: "none", underHeader: true, overWords: true, inWindow: true });
  }
  // On a phone too, where the space is least.
  await page.setViewportSize({ width: 390, height: 800 });
  for (const path of ["/library", "/no-such-page"]) {
    await page.goto(path);
    expect(await placed(page), path).toMatchObject({ underHeader: true, overWords: true, inWindow: true });
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  // The public site is the company's own words (ADR-0228); the workspace is an app.
  for (const path of ["/", "/workspace"]) {
    await page.goto(path);
    await expect(page.locator("main").first(), path).toBeVisible();
    await expect(page.locator(".site-note"), path).toHaveCount(0);
  }
});

test.describe("for a visitor who asks for reduced motion", () => {
  test.use({ reducedMotion: "reduce" });

  test("the bar comes and goes on scroll as for anyone, without a slide", async ({ page }) => {
    await page.goto(KEPT);
    await page.mouse.move(720, 500);
    await wheel(page, 1200);
    await expect(header(page)).toHaveAttribute("data-scroll", "away");
    await wheel(page, -100);
    await expect(header(page)).toHaveAttribute("data-scroll", "shown");
    await expect(header(page)).toHaveCSS("transition-property", "none");
    expect(await bar(page)).toMatchObject({ top: 0, bottom: HEADER_TALL, position: "fixed", ground: MIST });
    await wheel(page, 100);
    await expect(header(page)).toHaveAttribute("data-scroll", "hidden");
    expect((await bar(page)).bottom).toBeLessThanOrEqual(0);
  });
});

test.describe("on the public page", () => {
  /** Keeps, in the page, every state the header takes from now on. */
  const watch = (page: Page) =>
    page.evaluate(() => {
      const seen: string[] = [];
      (window as unknown as { headerStates: string[] }).headerStates = seen;
      const element = document.querySelector<HTMLElement>(".an-header")!;
      new MutationObserver(() => seen.push(element.dataset.scroll ?? "top")).observe(element, { attributes: true, attributeFilter: ["data-scroll"] });
    });
  /** The states the header has taken since the last look. */
  const seen = (page: Page) => page.evaluate(() => (window as unknown as { headerStates: string[] }).headerStates.splice(0));

  test("the header lies over the first window with no ground of its own and stays where it is; its logo leaves on the way down, and a scroll up or the keyboard's focus brings the logo back", async ({ page }) => {
    await seenOpening(page);
    await page.goto("/");
    await expect(page.locator("#top h1")).toBeVisible();
    await expect(header(page)).toHaveClass("an-header");
    const atTop = await bar(page);
    expect(atTop).toEqual({ top: 0, bottom: HEADER_TALL, position: "fixed", ground: CLEAR, state: "top" });
    // The page starts under it: the statement's first line is clear of the header's foot.
    expect(await page.evaluate(() => document.querySelector("main")!.getBoundingClientRect().top)).toBe(0);
    expect(await page.locator("#top .an-hero-a").evaluate((line) => Math.round(line.getBoundingClientRect().top))).toBeGreaterThanOrEqual(HEADER_TALL);
    /** The two controls are in the window, drawn, and take a press. */
    const controls = () =>
      header(page).evaluate((element) =>
        [".an-menu-toggle", ".an-cta"].map((part) => {
          const control = element.querySelector<HTMLElement>(`:scope > ${part}`)!;
          const box = control.getBoundingClientRect();
          return box.top >= 0 && box.bottom <= 76 && Number(getComputedStyle(control).opacity) === 1 && document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2)?.closest(part) === control;
        }),
      );
    expect(await controls()).toEqual([true, true]);
    await watch(page);
    await page.mouse.move(720, 500);
    // A little way down: the logo has left, so that no title passes under it. The header itself has not moved and has
    // still no ground, and its two controls are where they were.
    await wheel(page, 150);
    await expect.poll(() => pageY(page)).toBe(150);
    await expect(header(page)).toHaveAttribute("data-scroll", "away");
    await expect.poll(() => logoShown(page)).toBe(0);
    expect(await bar(page)).toEqual({ top: 0, bottom: HEADER_TALL, position: "fixed", ground: CLEAR, state: "away" });
    expect(await controls()).toEqual([true, true]);
    // Up a little: the logo is back, with the page still off its top.
    await wheel(page, -50);
    await expect(header(page)).toHaveAttribute("data-scroll", "shown");
    await expect.poll(() => logoShown(page)).toBe(1);
    expect(await bar(page)).toEqual({ top: 0, bottom: HEADER_TALL, position: "fixed", ground: CLEAR, state: "shown" });
    expect(await pageY(page)).toBe(100);
    expect(await seen(page)).toEqual(["away", "shown"]);
    // Down: gone again.
    await wheel(page, 200);
    await expect(header(page)).toHaveAttribute("data-scroll", "hidden");
    await expect.poll(() => logoShown(page)).toBe(0);
    expect(await seen(page)).toEqual(["hidden"]);
    expect(await controls()).toEqual([true, true]);
    // The keyboard: Tab to the logo brings it back, and the page stays where it is.
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
    await expect(page.locator(".an-header .wordmark")).toBeFocused();
    await expect(header(page)).toHaveAttribute("data-scroll", "shown");
    await expect.poll(() => logoShown(page)).toBe(1);
    expect(await pageY(page)).toBe(300);
    await dropFocus(page);
    // Back at the page's top it is the header over the first window, as it was when the page opened.
    await wheel(page, -1000);
    await expect.poll(() => pageY(page)).toBe(0);
    await expect(header(page)).not.toHaveAttribute("data-scroll", /.+/);
    await expect.poll(() => bar(page)).toEqual(atTop);
    await expect.poll(() => logoShown(page)).toBe(1);
  });

  // The whole page below the first window, at two sizes: a desktop window, and a narrower one.
  for (const [name, width, height, tall] of [["a desktop window", 1440, 1000, HEADER_TALL], ["a narrower window", 800, 800, HEADER_TALL]] as const) {
    test(`far down the page, on ${name}, the header is where it was with no ground; a scroll up brings its logo back and a scroll down sends it away`, async ({ page }) => {
      await seenOpening(page);
      await page.setViewportSize({ width, height });
      await page.goto("/");
      await expect(page.locator("#top h1")).toBeVisible();
      const atTop = await bar(page);
      expect(atTop).toEqual({ top: 0, bottom: tall, position: "fixed", ground: CLEAR, state: "top" });
      await page.mouse.move(width / 2, height / 2);
      // To the page's foot in one move, as the scroll bar makes.
      await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "instant" }));
      await atRest(page);
      const foot = await pageY(page);
      expect(foot).toBeGreaterThan(3 * height);
      await expect(header(page)).toHaveAttribute("data-scroll", "away");
      await expect.poll(() => logoShown(page)).toBe(0);
      expect(await bar(page)).toEqual({ top: 0, bottom: tall, position: "fixed", ground: CLEAR, state: "away" });
      // the two controls are still there, inside the window
      for (const part of [".an-menu-toggle", ".an-cta"]) {
        const box = (await header(page).locator(`:scope > ${part}`).boundingBox())!;
        expect(box.y, part).toBeGreaterThanOrEqual(0);
        expect(box.x + box.width, part).toBeLessThanOrEqual(width);
      }
      // Up a little: the logo.
      await wheel(page, -100);
      await expect.poll(() => pageY(page)).toBe(foot - 100);
      await expect(header(page)).toHaveAttribute("data-scroll", "shown");
      await expect.poll(() => logoShown(page)).toBe(1);
      expect(await bar(page)).toEqual({ top: 0, bottom: tall, position: "fixed", ground: CLEAR, state: "shown" });
      // Down: gone.
      await wheel(page, 100);
      await expect(header(page)).toHaveAttribute("data-scroll", "hidden");
      await expect.poll(() => logoShown(page)).toBe(0);
      // Half way up the page in one move: that is a scroll up too.
      await jumpTo(page, Math.round(foot / 2));
      await expect(header(page)).toHaveAttribute("data-scroll", "shown");
      await expect.poll(() => logoShown(page)).toBe(1);
      await wheel(page, 100);
      await expect(header(page)).toHaveAttribute("data-scroll", "hidden");
      // At the page's top it is the header over the first window again.
      await jumpTo(page, 0);
      await expect.poll(() => pageY(page)).toBe(0);
      await expect(header(page)).not.toHaveAttribute("data-scroll", /.+/);
      await expect.poll(() => bar(page)).toEqual(atTop);
    });
  }
});
