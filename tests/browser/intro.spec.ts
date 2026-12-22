import { test, expect, type Page } from "@playwright/test";
import { closedSite, seenOpening } from "./site";

// The page veil (ADR-0070): a black layer that the pages kept from before (the library, a source's page, the test data
// page, the calculator, the 404 page) come out of when a visitor lands on them, and that a page left by a link fades into
// first. The public page has none on its own load: it has an opening of its own (components/site/opening.tsx, ADR-0228;
// until then it started black and typed its hero's words in, ADR-0070 amendments 1 and 4). The veil is read on every frame
// from the first paint, because it is gone again within a second or two.

type Frame = {
  at: number; // ms since the document started
  path: string;
  title: string; // the text of the page's main heading
  phase: string;
  shown: boolean; // the veil is displayed at all
  opacity: number;
  colour: string;
  ring: boolean; // the keyboard's focus is shown on something other than the skip link
  copies: number; // the copies that played the old home page's load-in moves: none on any page now
  running: number; // elements whose own text is transparent while a copy plays: none either
};

async function record(page: Page) {
  await page.addInitScript(() => {
    const frames: unknown[] = [];
    const store = window as unknown as { __intro: unknown[]; __pressed: number };
    store.__intro = frames;
    // When a press last reached the page, before anything in the page has acted on it.
    document.addEventListener("click", () => (store.__pressed = performance.now()), true);
    const read = () => {
      const veil = document.querySelector(".page-transition");
      if (veil) {
        const style = getComputedStyle(veil);
        const focused = document.activeElement;
        frames.push({
          at: performance.now(),
          path: location.pathname,
          title: document.querySelector("main h1")?.textContent?.trim() ?? "",
          phase: veil.className.replace("page-transition ", ""),
          shown: style.display !== "none",
          opacity: Number(style.opacity),
          colour: style.backgroundColor,
          ring: !!focused && focused !== document.body && focused.matches(":focus-visible") && !focused.classList.contains("skip-link"),
          copies: document.querySelectorAll(".intro-overlay").length,
          running: document.querySelectorAll("[data-intro-run]").length,
        });
      }
    };
    const tick = () => {
      read();
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
    // The page asks for the next one when its fade to black ends (components/page-transition.tsx), and the new page can be on
    // screen before the next frame is drawn: on a busy runner the last frame read of a fade was at 0.965 (2026-12-02, three
    // times). So the veil is also read the moment the fade ends, as the page hears it.
    document.addEventListener("animationend", (event) => event.animationName === "page-veil-in" && read(), true);
  });
}

/** The frames read since the last call, after two more have been read so the latest state is among them. */
const frames = (page: Page) =>
  page.evaluate(async () => {
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const store = window as unknown as { __intro: Frame[] };
    const taken = store.__intro.slice();
    store.__intro.length = 0;
    return taken;
  });

/** When a press last reached the page, in ms since the document started. */
const pressedAt = (page: Page) => page.evaluate(() => (window as unknown as { __pressed: number }).__pressed);

const COVER_MS = 360; // the fade to black (components/page-transition.tsx)
const COVER_GRACE_MS = 200; // how long past it the page waits to hear the fade's end before it asks for the next page anyway

/** What the frames say of a page that a link is leaving (ADR-0070 amendment 13): it stands clear, then fades to black without
 * ever getting lighter, over about 360 ms and many frames, and is black when the next page takes its place, `left` ms after the
 * press at `pressed`. Black, or left no sooner than the page's own wait past the fade's end: on a busy runner the fade can be drawn
 * so late that its end is not heard within that wait, and the page then asks for the next one as it should (left at 0.934 and at
 * 0.987 of black, 2026-12-04); still near black, as a fade made slower than that wait would leave the page far from it. */
function expectFadeToBlack(before: Frame[], left: number, pressed: number) {
  const from = before.findIndex((frame) => frame.phase !== "is-idle");
  expect(from, "a fade to black before the page is left").toBeGreaterThanOrEqual(0);
  expect(before.slice(0, from).every((frame) => frame.opacity === 0)).toBe(true);
  const fade = before.slice(from);
  expect(fade.every((frame) => frame.phase === "is-cover")).toBe(true);
  expect(fade.every((frame, index) => index === 0 || frame.opacity >= fade[index - 1].opacity)).toBe(true);
  const last = fade[fade.length - 1];
  if (last.opacity < 0.99) {
    expect(last.opacity, "near black: a frame or two of the fade short, not a fade too slow for its wait").toBeGreaterThanOrEqual(0.9);
    expect(left - pressed, `left at ${last.opacity} of black, so only after the page's wait past the fade`).toBeGreaterThanOrEqual(COVER_MS + COVER_GRACE_MS);
  }
  expect(last.at - fade[0].at).toBeGreaterThanOrEqual(300);
  expect(fade.length).toBeGreaterThanOrEqual(5); // a fade, not a cut
}

/** What the frames say of a page that came in without a reload. By a link, the page being left fades to black first
 * (expectFadeToBlack); by Back or Forward, which cannot be held, nothing fades while the page being left is still there. The
 * page that comes in has its address, its heading and the black together in its first frame, at most one frame into the
 * lift; the black only ever lifts from there, and the veil is out of the way within about a second (the lift is 850 ms).
 * By a link, `pressed` is when it was pressed. Returns when the page's first frame was read and when the veil was first out of the way. */
function expectLanding(seen: Frame[], path: string, title: string, by: "link" | "traversal", pressed = 0) {
  const first = seen.findIndex((frame) => frame.path === path);
  expect(first, `a frame of ${path}`).toBeGreaterThanOrEqual(0);
  if (by === "link") expectFadeToBlack(seen.slice(0, first), seen[first].at, pressed);
  else expect(seen.slice(0, first).every((frame) => frame.phase === "is-idle" && frame.opacity === 0)).toBe(true);
  expect(seen[first]).toMatchObject({ phase: "is-lift", shown: true, colour: "rgb(1, 1, 1)" });
  expect(seen[first].opacity).toBeGreaterThanOrEqual(0.9);
  expect(seen[first].title).toContain(title);
  const here = seen.slice(first);
  expect(here.every((frame) => frame.path === path)).toBe(true);
  expect(here.every((frame, index) => index === 0 || frame.opacity <= here[index - 1].opacity)).toBe(true);
  const idle = here.find((frame) => frame.phase === "is-idle");
  expect(idle, "the veil out of the way").toBeTruthy();
  expect(idle!.opacity).toBe(0);
  expect(idle!.at - here[0].at).toBeLessThanOrEqual(1300);
  expect(idle!.at - here[0].at).toBeGreaterThanOrEqual(700); // slower than a loaded page's 600 ms
  expect(here[here.length - 1]).toMatchObject({ phase: "is-idle", opacity: 0 });
  return { at: here[0].at, clear: idle!.at };
}

// The pages kept from before, by the words of their main headings, and the public page by its statement's first words.
const LIBRARY = "Material properties";
const SOURCE = "Reference not found"; // /sources without a reference named
const HOME = "Hand us the";
/** The link of a source's page that leads back to the library, and the header's logo, which leads to the public page. */
const toLibrary = (page: Page) => page.locator("main a[href='/library']").first();
const toHome = (page: Page) => page.locator(".an-header .wordmark");

test("a link fades its page to black, then goes, and the page that comes in fades out of black slowly; Back and Forward come out of black too (ADR-0070 amendments 12 and 13)", async ({ page, browserName }) => {
  // WebKit on a CI runner draws too few frames a second for a timing read frame by frame to measure the page and not the runner
  // (ADR-0114). The site-browser job runs it in Chromium.
  test.skip(browserName === "webkit" && Boolean(process.env.CI), "WebKit on a CI runner draws too few frames for this timing");
  await seenOpening(page);
  await record(page);
  await page.goto("/sources");
  const veil = page.locator(".page-transition");
  await expect(veil).toHaveClass(/is-idle/, { timeout: 10_000 });
  // From a source's page to the library by its link, and from the library to the public page by the header's logo.
  const waits: { toPage: number; toClear: number }[] = [];
  for (const [path, title, link] of [
    ["/library", LIBRARY, toLibrary(page)],
    ["/", HOME, toHome(page)],
  ] as const) {
    await frames(page);
    await link.click();
    await expect.poll(() => new URL(page.url()).pathname).toBe(path);
    await expect(veil).toHaveClass(/is-idle/);
    const pressed = await pressedAt(page);
    const landing = expectLanding(await frames(page), path, title, "link", pressed);
    waits.push({ toPage: landing.at - pressed, toClear: landing.clear - pressed });
    // No load-in moves on any page: nothing is tagged for them.
    await expect(page.locator(".intro-overlay, [data-intro-run]")).toHaveCount(0);
  }
  // A link is held for the fade to black and no longer (amendment 13, at the lead's word; amendment 3 had taken every such
  // delay away): the new page is on screen after the fade's 360 ms and within a few frames of it, and clear of the black
  // within the 850 ms lift after that. The faster of the two presses is taken, because one slow answer from the server
  // is not a delay of ours.
  for (const wait of waits) expect(wait.toPage).toBeGreaterThanOrEqual(330);
  expect(Math.min(...waits.map((wait) => wait.toPage))).toBeLessThan(360 + 250);
  expect(Math.min(...waits.map((wait) => wait.toClear))).toBeLessThan(360 + 250 + 1300);
  // Back and Forward bring their pages out of black as well.
  await page.goBack();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/library");
  await expect(veil).toHaveClass(/is-idle/);
  expectLanding(await frames(page), "/library", LIBRARY, "traversal");
  await page.goForward();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/");
  await expect(veil).toHaveClass(/is-idle/);
  expectLanding(await frames(page), "/", HOME, "traversal");
});

test("the public page has no veil on its own load: it opens with its opening, at its own address and at the one the closed site used", async ({ page, baseURL }) => {
  await record(page);
  // The second address is the page for as long as the hosted site's rule holds the first one back (the site with the rule
  // on stands at an address of its own, tests/browser/site.ts); open, it passes on to the first.
  const closed = await closedSite(baseURL!);
  try {
    for (const address of ["/", `${closed.origin}/early-access`]) {
      await page.goto(address);
      // held back, the page stays where it was sent and only the address shown becomes the site's own (ADR-0228)
      await expect.poll(() => new URL(page.url()).pathname, { message: address }).toBe("/");
      await expect(page.locator("#top h1")).toBeVisible();
      await page.waitForTimeout(700);
      const seen = await frames(page);
      expect(seen.length, address).toBeGreaterThan(0);
      expect(seen.every((frame) => frame.phase === "is-idle" && frame.opacity === 0 && frame.copies === 0 && frame.running === 0), address).toBe(true);
    }
  } finally {
    await closed.close();
  }
});

test("a page kept from before, loaded on its own, starts black and is clear of it within about a second; the 404 page too", async ({ page }) => {
  await record(page);
  const veil = page.locator(".page-transition");
  for (const [path, title] of [
    ["/library", LIBRARY],
    ["/sources", SOURCE],
    ["/no-such-page", "Page not found"],
  ]) {
    await page.goto(path);
    await expect(veil).toHaveClass(/is-idle/, { timeout: 10_000 });
    await expect(page.getByRole("heading", { level: 1 })).toContainText(title);
    const seen = await frames(page);
    // The first paint is black, #010101, as the page was served.
    expect(seen[0], path).toMatchObject({ phase: "is-hold", shown: true, opacity: 1, colour: "rgb(1, 1, 1)", copies: 0 });
    // The black holds for the fonts, 600 ms at the most (the stylesheet lifts it by itself then), and lifts in 600 ms: it
    // has begun to lift within 0.8 s of the first frame and the veil is out of the way within 1.5 s, on a busy machine too.
    const lifting = seen.find((frame) => frame.opacity < 1)!;
    const idle = seen.find((frame) => frame.phase === "is-idle")!;
    expect(lifting.at - seen[0].at, path).toBeLessThanOrEqual(800);
    expect(idle.at - seen[0].at, path).toBeLessThanOrEqual(1500);
    expect(seen.every((frame, index) => index === 0 || frame.opacity <= seen[index - 1].opacity)).toBe(true);
    expect(seen[seen.length - 1]).toMatchObject({ phase: "is-idle", opacity: 0, copies: 0, running: 0 });
  }
});

test("the workspace has no veil, and an old address shows none on its way there", async ({ page }) => {
  await seenOpening(page);
  await record(page);
  for (const [path, lands] of [
    ["/workspace", "/workspace"],
    ["/studio", "/workspace/fea"],
    ["/chat/view", "/workspace/fea/view"],
    ["/studio/view", "/workspace/fea/view"],
    ["/login", "/workspace"], // the team's sign-in passes on (ADR-0228)
  ]) {
    await page.goto(path);
    await expect.poll(() => new URL(page.url()).pathname, { timeout: 15_000 }).toBe(lands);
    await page.waitForTimeout(400);
    const seen = await frames(page);
    expect(seen.length, path).toBeGreaterThan(0);
    expect(seen.every((frame) => frame.phase === "is-idle" && frame.opacity === 0), path).toBe(true);
  }
  // From the workspace back to the site by its link: that page comes out of black like any other.
  await page.goto("/workspace");
  await expect(page.locator(".site-header .is-website")).toBeVisible();
  await frames(page);
  await page.locator(".site-header .is-website").click();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/");
  await expect(page.locator(".page-transition")).toHaveClass(/is-idle/);
  const home = await frames(page);
  const first = home.findIndex((frame) => frame.path === "/");
  expect(home[first]).toMatchObject({ phase: "is-lift", shown: true });
  expect(home[first].opacity).toBeGreaterThanOrEqual(0.9);
});

test("the veil hides no focus: the skip link lies over the black, and it takes no press and is hidden from assistive technology", async ({ page }) => {
  // Without the page's scripts the veil is the stylesheet's alone, and the keyboard's focus is live from the first paint. Its
  // lift is held at its start here, so the black stays while the page is read.
  await page.route(/\/_next\/.*\.js(\?.*)?$/, (route) => route.abort());
  await page.goto("/library", { waitUntil: "domcontentloaded" });
  const veil = page.locator(".page-transition");
  await veil.evaluate((layer) => {
    for (const lift of layer.getAnimations()) {
      lift.pause();
      lift.currentTime = 0;
    }
  });
  await expect(veil).toHaveClass("page-transition is-hold");
  await expect(veil).toHaveCSS("opacity", "1");
  await expect(veil).toHaveCSS("pointer-events", "none");
  await expect(veil).toHaveAttribute("aria-hidden", "true");
  // The window's top left corner is as black as its middle: the veil covers the header. From a pixel in: WebKit's screenshot draws
  // the window's very first pixel grey whatever the page (ADR-0114).
  const corner = { x: 1, y: 1, width: 260, height: 70 };
  const black = await page.screenshot({ clip: corner });
  expect(black.equals(await page.screenshot({ clip: { ...corner, x: 600, y: 400 } }))).toBe(true);
  // Tab: the skip link takes the focus and is drawn in that corner, over the black, which has not moved.
  await page.keyboard.press("Tab");
  const skip = page.locator(".skip-link");
  await expect(skip).toBeFocused();
  await expect(skip).toBeInViewport({ ratio: 1 });
  await expect(veil).toHaveCSS("opacity", "1");
  const layers = await page.evaluate(() => ({
    skip: Number(getComputedStyle(document.querySelector(".skip-link")!).zIndex),
    veil: Number(getComputedStyle(document.querySelector(".page-transition")!).zIndex),
    siblings: document.querySelector(".skip-link")!.parentElement === document.querySelector(".page-transition")!.parentElement,
  }));
  expect(layers.skip).toBeGreaterThan(layers.veil);
  expect(layers.siblings).toBe(true);
  const lit = await page.screenshot({ clip: corner });
  expect(lit.equals(black)).toBe(false);
  expect(black.equals(await page.screenshot({ clip: { ...corner, x: 600, y: 400 } }))).toBe(true);
});

test("where the page's scripts never run the stylesheet lifts the black by itself after 600 ms on a page kept from before, and the public page is served without it", async ({ page }) => {
  await record(page);
  await page.route(/\/_next\/.*\.js(\?.*)?$/, (route) => route.abort());
  await page.goto("/library", { waitUntil: "domcontentloaded" });
  await expect(page.locator(".page-transition")).toHaveCSS("opacity", "0", { timeout: 10_000 });
  const seen = await frames(page);
  // No script took the veil over: it keeps the class it was served with, and nobody is left under the black.
  expect(seen.every((frame) => frame.phase === "is-hold")).toBe(true);
  expect(seen[0]).toMatchObject({ shown: true, opacity: 1, colour: "rgb(1, 1, 1)" });
  // The hold is counted from the veil's first style, a little before the first frame read here; then 600 ms out of black.
  const lifting = seen.find((frame) => frame.opacity < 1)!;
  const clear = seen.find((frame) => frame.opacity === 0)!;
  expect(lifting.at - seen[0].at).toBeGreaterThan(600 - 250);
  expect(lifting.at - seen[0].at).toBeLessThanOrEqual(600 + 200);
  expect(clear.at - seen[0].at).toBeLessThanOrEqual(600 + 600 + 300);
  // The public page: no black to lift, only its own opening, which the stylesheet ends alone (tests/browser/site.spec.ts).
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(500);
  const home = await frames(page);
  expect(home.length).toBeGreaterThan(0);
  expect(home.every((frame) => frame.phase === "is-idle" && frame.opacity === 0)).toBe(true);
});

test.describe("in a browser with scripting off", () => {
  test.use({ javaScriptEnabled: false });

  test("the stylesheet lifts the black at once on a page kept from before, and the public page has none", async ({ page }) => {
    await page.goto("/library", { waitUntil: "commit" });
    const veil = page.locator(".page-transition");
    await expect(veil).toHaveCount(1);
    // From the moment the veil is in the page it is clear 600 ms later: nothing holds the black.
    const began = Date.now();
    await expect.poll(() => veil.evaluate((layer) => getComputedStyle(layer).opacity), { intervals: [50], timeout: 5_000 }).toBe("0");
    expect(Date.now() - began).toBeLessThan(1000);
    await expect(veil).toHaveClass("page-transition is-hold");
    await page.goto("/", { waitUntil: "commit" });
    await expect(veil).toHaveCount(1);
    await expect(veil).toHaveClass("page-transition is-idle");
    await expect(veil).toHaveCSS("opacity", "0");
  });
});

test("no focus ring is ever under the black: a link pressed from the keyboard brings its page in without it, and Tab ends it", async ({ page }) => {
  await seenOpening(page);
  await record(page);
  await page.goto("/library");
  const veil = page.locator(".page-transition");
  await expect(veil).toHaveClass(/is-idle/, { timeout: 10_000 });
  // Tab to the header's logo and press Enter: the header stays across the change, so the logo keeps the focus and its
  // ring, and the page comes in unveiled.
  const logo = toHome(page);
  for (let presses = 0; presses < 12 && !(await logo.evaluate((link) => link === document.activeElement)); presses++) await page.keyboard.press("Tab");
  await expect(logo).toBeFocused();
  await frames(page);
  await page.keyboard.press("Enter");
  await expect.poll(() => new URL(page.url()).pathname).toBe("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(HOME);
  await page.waitForTimeout(300);
  const byKeyboard = await frames(page);
  expect(byKeyboard.some((frame) => frame.path === "/" && frame.ring)).toBe(true);
  expect(byKeyboard.every((frame) => frame.phase === "is-idle" && frame.opacity === 0)).toBe(true);
  // A press with the pointer brings the next page out of black; Tab while it lifts moves the focus on, and the black goes
  // in that frame. Whenever the Tab lands, no frame has a ring under a veil that is not out of the way.
  await page.goto("/sources");
  await expect(veil).toHaveClass(/is-idle/, { timeout: 10_000 });
  await frames(page);
  await toLibrary(page).click();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/library");
  await page.keyboard.press("Tab");
  await expect(veil).toHaveClass(/is-idle/);
  await page.waitForTimeout(300);
  const byPointer = await frames(page);
  expect(byPointer.some((frame) => frame.path === "/library" && frame.ring)).toBe(true);
  expect(byPointer.every((frame) => !frame.ring || (frame.phase === "is-idle" && frame.opacity === 0))).toBe(true);
});

test("links pressed one after the other end on the last page, whole, with the veil out of the way", async ({ page }) => {
  await seenOpening(page);
  await record(page);
  await page.goto("/sources");
  const veil = page.locator(".page-transition");
  await expect(veil).toHaveClass(/is-idle/, { timeout: 10_000 });
  await frames(page);
  // To the library, and on to the public page while the library's black is still lifting.
  await toLibrary(page).click();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/library");
  await toHome(page).click();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(HOME);
  await expect(veil).toHaveClass(/is-idle/);
  const seen = await frames(page);
  // The second page starts from black again, wherever the first one's lift had got to, and ends clear.
  const second = seen.findIndex((frame) => frame.path === "/");
  expect(seen[second]).toMatchObject({ phase: "is-lift", shown: true, copies: 0, running: 0 });
  expect(seen[second].opacity).toBeGreaterThanOrEqual(0.9);
  expect(seen[seen.length - 1]).toMatchObject({ path: "/", phase: "is-idle", opacity: 0, copies: 0, running: 0 });
  await expect(veil).toHaveCount(1);
  await expect(veil).toHaveCSS("opacity", "0");
  await expect(page.locator(".intro-overlay, [data-intro-run]")).toHaveCount(0);
  // The page under it is whole: the statement stands, and the header's two controls are there to press.
  await expect(page.locator("#top h1")).toBeVisible();
  await expect(page.locator(".an-header .an-menu-toggle")).toBeVisible();
  await expect(page.locator(".an-header > .an-cta")).toBeVisible();
});

test("a page the browser brings back as it was left is shown at once, never left black", async ({ page }) => {
  await page.goto("/sources");
  await expect(page.locator(".page-transition")).toHaveClass(/is-idle/, { timeout: 10_000 });
  // The test's browser keeps no page whole, so the browser's word that it brought one back is given for it: in the first
  // frame of a page that has just come in by a link, while its black is at its fullest.
  const restored = await page.evaluate(
    () =>
      new Promise<{ before: string; after: string; opacity: string }>((resolve) => {
        document.querySelector<HTMLElement>("main a[href='/library']")!.click();
        const tick = () => {
          if (location.pathname !== "/library") return void requestAnimationFrame(tick);
          const veil = document.querySelector(".page-transition")!;
          const before = veil.className;
          window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
          resolve({ before, after: veil.className, opacity: getComputedStyle(veil).opacity });
        };
        requestAnimationFrame(tick);
      }),
  );
  expect(restored).toEqual({ before: "page-transition is-lift", after: "page-transition is-idle", opacity: "0" });
  await page.waitForTimeout(400);
  await expect(page.locator(".page-transition")).toHaveClass("page-transition is-idle");
  await expect(page.locator(".page-transition")).toHaveCSS("opacity", "0");
});

test.describe("for a visitor who asks for reduced motion", () => {
  test.use({ reducedMotion: "reduce" });

  test("no page is veiled: not on its own load, not after a link, not after Back", async ({ page }) => {
    await record(page);
    await page.goto("/sources");
    const veil = page.locator(".page-transition");
    await expect(veil).toBeHidden();
    await expect(veil).toHaveClass(/is-idle/);
    await page.waitForTimeout(700);
    await toLibrary(page).click();
    await expect.poll(() => new URL(page.url()).pathname).toBe("/library");
    await expect(page.getByRole("heading", { level: 1 })).toContainText(LIBRARY);
    await page.waitForTimeout(700);
    await toHome(page).click();
    await expect.poll(() => new URL(page.url()).pathname).toBe("/");
    await expect(page.locator("#top h1")).toBeVisible();
    await page.goBack();
    await expect.poll(() => new URL(page.url()).pathname).toBe("/library");
    await page.waitForTimeout(700);
    const seen = await frames(page);
    for (const path of ["/sources", "/library", "/"]) expect(seen.some((frame) => frame.path === path), path).toBe(true);
    expect(seen.every((frame) => !frame.shown && frame.copies === 0 && frame.running === 0)).toBe(true);
    // A page that came in by a link or by Back never had the veil's class for black at all.
    expect(seen.filter((frame) => frame.path !== "/sources").every((frame) => frame.phase === "is-idle")).toBe(true);
    await expect(veil).toHaveClass(/is-idle/);
  });
});
