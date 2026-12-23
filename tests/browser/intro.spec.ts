import { test, expect, type Page } from "@playwright/test";

// The load-in (ADR-0070 amendments 1 and 4): the page starts under a black veil, the veil lifts once the hero's text is ready,
// and the statement and the small lines are typed in by a copy laid over the page's own text, a text cursor riding the
// statement's last line. The veil and the copies are read on every frame from the first paint, because they are gone again
// within a few seconds.
//
// Every page of the site comes out of black when a visitor lands on it, by a load or by a link, and no link waits for it:
// the cases from "a link goes to its page at once" on read the same frames for the address, the page's heading and the veil.

type Frame = {
  at: number; // ms since the document started
  path: string;
  title: string; // the text of the page's main heading
  phase: string;
  shown: boolean; // the veil is displayed at all
  opacity: number;
  colour: string;
  ring: boolean; // the keyboard's focus is shown on something other than the skip link
  copies: number; // the copies that play the moves
  riders: number; // the copies' own text cursors
  hiddenCopies: number; // of those, the ones hidden from assistive technology
  running: number; // elements whose own text is transparent while a copy plays
  ownHeadline: string; // the headline's own text nodes, without any copy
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
        const headline = document.querySelector("#overview h1");
        const copies = Array.from(document.querySelectorAll(".intro-overlay"));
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
          copies: copies.length,
          riders: document.querySelectorAll(".intro-overlay .intro-caret").length,
          hiddenCopies: copies.filter((copy) => copy.getAttribute("aria-hidden") === "true" && copy.hasAttribute("inert")).length,
          running: document.querySelectorAll("[data-intro-run]").length,
          ownHeadline: headline
            ? Array.from(headline.childNodes)
                .filter((node) => node.nodeType === Node.TEXT_NODE)
                .map((node) => node.nodeValue)
                .join(" ")
            : "",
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

const STATEMENT = "One engineering platform for composite theory and real test data";

async function expectHeroWhole(page: Page, blink = "type-caret-blink") {
  const hero = page.locator("#overview");
  await expect(hero.locator(".intro-overlay")).toHaveCount(0);
  await expect(hero.locator("[data-intro-run]")).toHaveCount(0);
  await expect(hero.locator("h1")).toHaveText("One engineering platformfor composite theoryand real test data");
  await expect(hero.locator("h1")).toHaveCSS("color", "rgb(255, 255, 255)");
  // No line stands over the statement (ADR-0077 amendment 74).
  await expect(hero.locator(".home-hero-row, .home-hero-tagline, .home-hero-note, .home-hero-mark, .home-hero-rule")).toHaveCount(0);
  // The text cursor: on the statement's last line, at its end, taking no room, and blinking unless the visitor asked for
  // reduced motion.
  const caret = await hero.locator("h1 > .type-caret").evaluate((own) => {
    const last = Array.from(own.parentElement!.childNodes)
      .filter((node) => node.nodeType === Node.TEXT_NODE)
      .pop()!;
    const range = document.createRange();
    range.selectNodeContents(last);
    const text = range.getBoundingClientRect();
    const box = own.getBoundingClientRect();
    const line = getComputedStyle(own, "::after");
    return {
      gap: Math.abs(box.left - text.right),
      onLine: box.top > text.top && box.top <= text.bottom,
      width: box.width,
      blink: line.animationName,
      colour: line.backgroundColor,
    };
  });
  expect(caret).toMatchObject({ onLine: true, width: 0, blink, colour: "rgb(255, 255, 255)" });
  expect(caret.gap).toBeLessThanOrEqual(1);
}

test("the home page loads out of black and the hero's words are typed in (ADR-0070 amendment 1)", async ({ page }) => {
  await record(page);
  await page.goto("/");
  const veil = page.locator(".page-transition");
  await expect(veil).toHaveClass(/is-idle/, { timeout: 10_000 });
  await expectHeroWhole(page);
  await expect(veil).toHaveCSS("opacity", "0");
  const seen = await frames(page);
  // The first paint is black, #010101.
  expect(seen[0]).toMatchObject({ phase: "is-enter", shown: true, opacity: 1, colour: "rgb(1, 1, 1)", copies: 0 });
  // The statement is made ready while the black still covers the page, so the finished text is never seen before its
  // move: a copy, hidden from assistive technology, over the page's own text, which stays in place.
  const ready = seen.findIndex((frame) => frame.copies > 0);
  expect(ready).toBeGreaterThan(0);
  // The corner's words wait with it to fade in, and the statement's copy carries a text cursor on each of its three lines,
  // of which the one on the line being typed shows (ADR-0070 amendment 14). Two elements take part since ADR-0077
  // amendment 74: the statement is typed, and the corner's words fade in.
  expect(seen[ready]).toMatchObject({ opacity: 1, copies: 1, hiddenCopies: 1, riders: 3, running: 2, ownHeadline: STATEMENT });
  expect(seen.slice(0, ready).every((frame) => frame.opacity === 1)).toBe(true);
  // The copies go once the moves have played: the headline's 1.6 s, with room for a busy machine.
  const lifting = seen.findIndex((frame) => frame.phase === "is-lift");
  const gone = seen.findIndex((frame, index) => index > ready && frame.copies === 0);
  expect(lifting).toBeGreaterThanOrEqual(ready);
  expect(gone).toBeGreaterThan(lifting);
  expect(seen.slice(ready, gone).every((frame) => frame.ownHeadline === STATEMENT)).toBe(true);
  expect(seen[seen.length - 1]).toMatchObject({ phase: "is-idle", opacity: 0, copies: 0, running: 0 });
});

test("three seconds after the load-in the hero's words are taken away and the clip plays alone (ADR-0077 amendments 20 and 26)", async ({ page }) => {
  // The page itself notes when the load-in is over and when the exit's copies appear, so the hold is read without the test's pace.
  await page.addInitScript(() => {
    const marks = { settled: 0, leaving: 0 };
    (window as unknown as { __hold: typeof marks }).__hold = marks;
    const tick = () => {
      const hero = document.getElementById("overview");
      const veil = document.querySelector(".page-transition");
      if (hero && veil) {
        const copies = hero.querySelectorAll(".intro-overlay").length;
        if (!marks.settled && veil.classList.contains("is-idle") && copies === 0) marks.settled = performance.now();
        else if (marks.settled && !marks.leaving && copies > 0) marks.leaving = performance.now();
      }
      if (!marks.leaving) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
  await page.goto("/");
  const hero = page.locator("#overview");
  await expect(page.locator(".page-transition")).toHaveClass(/is-idle/, { timeout: 10_000 });
  await expectHeroWhole(page);
  await expect(hero.locator("h1")).toHaveCSS("opacity", "1");
  await expect(hero.locator(".home-hero-backed")).toHaveCSS("opacity", "1");
  // "Scroll to explore" is not there while the words stand.
  const explore = hero.locator(".home-hero-explore");
  await expect(explore).toBeHidden();
  // They stand for three seconds, then are untyped in about a second (ADR-0070 amendments 4 to 9). No mark turns first
  // since ADR-0077 amendment 74, so the statement begins to go at once.
  const turn = await page.waitForFunction(
    () => {
      // The windows of the typed lines: when the first begins to go and when the last has gone.
      const lines = Array.from(document.querySelectorAll("#overview .intro-overlay .intro-win"))
        .flatMap((box) => box.getAnimations())
        .map((line) => line.effect!.getComputedTiming())
        .filter((timing) => Number.isFinite(Number(timing.endTime)));
      if (!lines.length) return null;
      // Each typed line's window that shows its text: how far it is drawn back while the line still waits its turn. A copy
      // of the window's own animation, held at its first moment, says so whenever this is read.
      const shown = Array.from(document.querySelectorAll<HTMLElement>("#overview .intro-overlay .intro-line > .intro-win:not(.is-front)"));
      const waiting = shown.map((box) => {
        const live = box.getAnimations()[0];
        const probe = box.animate((live.effect as KeyframeEffect).getKeyframes(), live.effect!.getTiming());
        probe.pause();
        probe.currentTime = 0;
        const drawnBack = new DOMMatrixReadOnly(getComputedStyle(box).transform).m41;
        probe.cancel();
        return drawnBack;
      });
      return {
        // Each line's own turn, from the top line down, and the random letters of the move this one replaced.
        order: shown.map((box) => { const timing = box.getAnimations()[0].effect!.getComputedTiming(); return { delay: Number(timing.delay), end: Number(timing.endTime) }; }),
        letters: document.querySelectorAll("#overview .intro-overlay :is(.intro-roll, .intro-cell, .is-front)").length,
        waiting,
        whole: shown.map(() => 0),
        linesStart: Math.min(...lines.map((timing) => Number(timing.delay))),
        linesEnd: Math.max(...lines.map((timing) => Number(timing.endTime))),
      };
    },
    null,
    { timeout: 12_000 },
  );
  const exit = (await turn.jsonValue())!;
  // The hold: three seconds, counted by a check every 0.2 s from the first one after the load-in is over.
  const hold = await page.evaluate(() => (window as unknown as { __hold: { settled: number; leaving: number } }).__hold);
  expect(hold.leaving - hold.settled).toBeGreaterThanOrEqual(2900);
  expect(hold.leaving - hold.settled).toBeLessThan(4200);
  // The statement's first line begins to go at once, nothing waits for a mark, and the lines take about a second.
  expect(exit.linesStart).toBe(0);
  expect(exit.linesEnd).toBeGreaterThan(500);
  expect(exit.linesEnd).toBeLessThan(2500);
  // Before its turn every line is whole: no character goes early (ADR-0070 amendment 10).
  expect(exit.waiting).toEqual(exit.whole);
  // The statement is deleted from its end, one line after the other (ADR-0070 amendment 14): the last line goes first, each
  // line above starts as the one under it is gone, and no random letters stand in for a character on the way.
  expect(exit.order.length).toBe(3);
  expect(exit.order[2].delay).toBe(0);
  for (const index of [1, 0]) expect(Math.abs(exit.order[index].delay - exit.order[index + 1].end), `line ${index + 1}`).toBeLessThanOrEqual(1);
  expect(exit.letters).toBe(0);
  await expect(hero).toHaveAttribute("data-words", "gone", { timeout: 12_000 });
  for (const selector of ["h1", ".home-hero-backed"])
    await expect(hero.locator(selector), selector).toHaveCSS("opacity", "0");
  await expect(hero.locator(".intro-overlay")).toHaveCount(0);
  // The statement and the words in the corner are still in the page for a screen reader.
  await expect(hero.locator("h1")).toHaveText(/One engineering platform/);
  await expect(hero.locator(".home-hero-backed")).toHaveText("The Basement, UC San Diego Fall 2026 Launchpad cohort");
  // With the words gone, "Scroll to explore" comes up in the middle of the clip's foot (ADR-0077 amendment 70; in the
  // bottom right corner until then), as far up as the cohort's words are: the words, then an arrow in a square outline
  // (amendments 22 and 24) ...
  await expect(explore).toBeVisible();
  await expect(explore).toHaveText("Scroll to explore");
  await expect(explore).toHaveAttribute("href", "#demo");
  await expect(explore).toHaveCSS("opacity", "1");
  const placed = await page.evaluate(() => {
    const box = (selector: string) => document.querySelector(selector)!.getBoundingClientRect();
    const button = box("#overview .home-hero-explore");
    const square = box("#overview .home-hero-explore-box");
    const clip = box("#overview .home-hero-media");
    const mark = box("#overview .home-hero-backed");
    const outline = getComputedStyle(document.querySelector("#overview .home-hero-explore-box")!);
    return {
      offMiddle: Math.abs((button.left + button.right) / 2 - (clip.left + clip.right) / 2),
      clearOfMark: button.left - mark.right,
      fromFoot: clip.bottom - button.bottom,
      markFromFoot: clip.bottom - mark.bottom,
      square: [square.width, square.height],
      squareLast: Math.abs(square.right - button.right),
      border: outline.borderTopWidth,
      radius: outline.borderTopLeftRadius,
    };
  });
  expect(placed.offMiddle).toBeLessThanOrEqual(0.5);
  expect(placed.clearOfMark).toBeGreaterThanOrEqual(24);
  expect(placed.fromFoot).toBeCloseTo(placed.markFromFoot, 2); // Firefox lays out in 1/60 px and can be 0.00002 px off
  expect(placed.square).toEqual([34, 34]);
  expect(placed.squareLast).toBeLessThanOrEqual(0.5);
  expect([placed.border, placed.radius]).toEqual(["1px", "5px"]);
  // ... and a press scrolls the page to the section that follows the hero, the product demo: to the window's top, or its
  // middle if it is shorter; the focus moves to the demo's heading, so a keyboard or a screen reader carries on from there.
  await explore.click();
  const off = () =>
    page.evaluate(() => {
      const box = document.getElementById("overview")!.nextElementSibling!.getBoundingClientRect();
      return Math.round(Math.abs(box.top - Math.max(0, (window.innerHeight - box.height) / 2)));
    });
  await expect.poll(off, { timeout: 10_000 }).toBeLessThanOrEqual(1);
  await expect(page.locator("#demo-title")).toBeFocused();
});

test("each time the clip starts again the hero's words are typed in again, stand three seconds and leave again (ADR-0077 amendment 40)", async ({ page }) => {
  await page.goto("/");
  const hero = page.locator("#overview");
  test.skip(!(await hero.locator(".home-hero-video").count()), "no clip in this build"); // as home.spec.ts does (ADR-0069 amendment 2)
  await expect(hero).toHaveAttribute("data-words", "gone", { timeout: 20_000 });
  await expect(hero.locator("h1")).toHaveCSS("opacity", "0");
  await expect(hero).not.toHaveAttribute("data-words-round", /.+/);
  // The clip reports a time earlier than its last, as it does when it loops: the test's browser may not play the clip at
  // all, so the two reports are made for it.
  const startsAgain = () =>
    page.evaluate(() => {
      const video = document.querySelector<HTMLVideoElement>("#overview .home-hero-video video")!;
      const report = (seconds: number) => {
        Object.defineProperty(video, "currentTime", { configurable: true, get: () => seconds });
        video.dispatchEvent(new Event("timeupdate"));
      };
      report(21);
      report(0.1);
      delete (video as unknown as { currentTime?: number }).currentTime; // the clip's own time again
    });
  // Away from the page's top nothing comes back: the round is left out.
  await page.evaluate(() => window.scrollTo({ top: 60, behavior: "instant" }));
  await startsAgain();
  await page.waitForTimeout(300);
  await expect(hero).not.toHaveAttribute("data-words-round", /.+/);
  await expect(hero.locator(".intro-overlay")).toHaveCount(0);
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  // At the top the words are typed in again by the load-in's copy.
  await startsAgain();
  await expect(hero).toHaveAttribute("data-words-round", "2");
  expect(await hero.locator(".intro-overlay").count()).toBeGreaterThanOrEqual(1);
  const began = Date.now();
  await expect(hero.locator(".intro-overlay")).toHaveCount(0, { timeout: 6_000 });
  for (const selector of ["h1", ".home-hero-backed"])
    await expect(hero.locator(selector), selector).toHaveCSS("opacity", "1");
  await expect(hero.locator("h1")).toHaveText(/One engineering platform/);
  // "Scroll to explore" stays up through the round.
  await expect(hero.locator(".home-hero-explore")).toBeVisible();
  // A second report while the words stand changes nothing.
  await startsAgain();
  await expect(hero).toHaveAttribute("data-words-round", "2");
  // They stand about three seconds and are taken away again.
  await expect(hero.locator("h1")).toHaveCSS("opacity", "0", { timeout: 9_000 });
  expect(Date.now() - began).toBeGreaterThan(2_900);
  await expect(hero.locator(".intro-overlay")).toHaveCount(0);
  await expect(hero).toHaveAttribute("data-words", "gone");
  // And the next time round they come again. The page takes a report only once the leaving has ended, a moment after the last
  // character is gone, and nothing on the page says when: the report is made again until it is taken. One made while the words
  // stand changes nothing, as shown above, so the round is counted once.
  await expect(async () => {
    await startsAgain();
    await expect(hero).toHaveAttribute("data-words-round", "3", { timeout: 500 });
  }).toPass({ timeout: 10_000 });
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

const ARRIVE_MS = 850; // the lift of a page that comes in by a link, Back or Forward (components/page-transition.tsx)

/** How long the lift had run, in ms, when the black was read at `opacity`: its ease in and out (app/globals.css) follows half a
 * cosine. On a busy runner the first frame read comes as late as 0.9 of black, 174 ms into the lift, and a length counted from
 * that frame alone came out at 699.9 ms (2026-12-23). */
const intoLift = (opacity: number) => (Math.acos(2 * opacity - 1) / Math.PI) * ARRIVE_MS;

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
  expect(idle!.at - here[0].at + intoLift(here[0].opacity), "the lift from its start").toBeGreaterThanOrEqual(700); // slower than a loaded page's 600 ms
  expect(here[here.length - 1]).toMatchObject({ phase: "is-idle", opacity: 0 });
  return { at: here[0].at, clear: idle!.at };
}

const ABOUT = "Engineering built";
const SERVICES = "From an engineering question";

test("a link fades its page to black, then goes, and the page that comes in fades out of black slowly; Back and Forward come out of black too (ADR-0070 amendments 12 and 13)", async ({ page, browserName }) => {
  // WebKit on a CI runner draws the home page's WebGL in software, at about 4 frames a second on two cores in Playwright's image, so
  // a timing read frame by frame measures the runner, not the page (ADR-0114). The site-browser job runs it in Chromium.
  test.skip(browserName === "webkit" && Boolean(process.env.CI), "WebKit on a CI runner draws too few frames for this timing");
  await record(page);
  await page.goto("/");
  const veil = page.locator(".page-transition");
  await expect(veil).toHaveClass(/is-idle/, { timeout: 10_000 });
  // From the home page to About, then to Services (Industries, in the lead's recording, until it left the navigation), and round once more.
  const waits: { toPage: number; toClear: number }[] = [];
  for (const [path, title] of [
    ["/about", ABOUT],
    ["/services", SERVICES],
    ["/about", ABOUT],
    ["/services", SERVICES],
  ]) {
    await frames(page);
    await page.locator(`.site-header a[href='${path}']`).first().click();
    await expect(page).toHaveURL(new RegExp(`${path}/?$`));
    await expect(veil).toHaveClass(/is-idle/);
    const pressed = await pressedAt(page);
    const landing = expectLanding(await frames(page), path, title, "link", pressed);
    waits.push({ toPage: landing.at - pressed, toClear: landing.clear - pressed });
    // No load-in moves on these pages: nothing of theirs is tagged for them.
    await expect(page.locator(".intro-overlay, [data-intro-run]")).toHaveCount(0);
  }
  // A link is held for the fade to black and no longer (amendment 13, at the lead's word; amendment 3 had taken every such
  // delay away): the new page is on screen after the fade's 360 ms and within a few frames of it, and clear of the black
  // within the 850 ms lift after that. The fastest of the four presses is taken, because one slow answer from the server
  // is not a delay of ours.
  for (const wait of waits) expect(wait.toPage).toBeGreaterThanOrEqual(330);
  expect(Math.min(...waits.map((wait) => wait.toPage))).toBeLessThan(360 + 250);
  expect(Math.min(...waits.map((wait) => wait.toClear))).toBeLessThan(360 + 250 + 1300);
  // Back and Forward bring their pages out of black as well.
  await page.goBack();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/about");
  await expect(veil).toHaveClass(/is-idle/);
  expectLanding(await frames(page), "/about", ABOUT, "traversal");
  await page.goForward();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/services");
  await expect(veil).toHaveClass(/is-idle/);
  expectLanding(await frames(page), "/services", SERVICES, "traversal");
});

test("the home page reached by a link comes out of black with its words typed in; brought back by Back, with its words whole", async ({ page }) => {
  await record(page);
  await page.goto("/about");
  const veil = page.locator(".page-transition");
  await expect(veil).toHaveClass(/is-idle/, { timeout: 10_000 });
  await frames(page);
  await page.locator(".site-header .wordmark").click();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/");
  await expect(veil).toHaveClass(/is-idle/);
  await expectHeroWhole(page);
  const seen = await frames(page);
  // As on its first load: the copies are ready in the page's first frame, under the black, and play as it lifts.
  const first = seen.findIndex((frame) => frame.path === "/");
  expectFadeToBlack(seen.slice(0, first), seen[first].at, await pressedAt(page)); // About fades to black before the home page takes its place (amendment 13)
  expect(seen[first]).toMatchObject({ phase: "is-lift", shown: true, copies: 1, hiddenCopies: 1, riders: 3, running: 2, ownHeadline: STATEMENT });
  expect(seen[first].opacity).toBeGreaterThanOrEqual(0.9);
  const gone = seen.findIndex((frame, index) => index > first && frame.copies === 0);
  expect(gone).toBeGreaterThan(first);
  expect(seen.slice(first, gone).every((frame) => frame.ownHeadline === STATEMENT)).toBe(true);
  expect(seen[seen.length - 1]).toMatchObject({ phase: "is-idle", opacity: 0, copies: 0, running: 0 });
  // On to About and back with the browser's button: out of black again, and the words are there whole, not typed.
  await page.locator(".site-header a[href='/about']").first().click();
  await expect(page).toHaveURL(/\/about\/?$/);
  await expect(veil).toHaveClass(/is-idle/);
  await frames(page);
  await page.goBack();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/");
  await expect(page.locator("#overview h1")).toBeVisible();
  await expect(veil).toHaveClass(/is-idle/);
  const back = await frames(page);
  expectLanding(back, "/", "One engineering platform", "traversal");
  expect(back.every((frame) => frame.copies === 0 && frame.running === 0)).toBe(true);
  await expectHeroWhole(page);
});

test("a page loaded on its own starts black and is clear of it within about a second; the 404 page too", async ({ page }) => {
  await record(page);
  const veil = page.locator(".page-transition");
  for (const [path, title] of [
    ["/about", ABOUT],
    ["/services", SERVICES],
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
  await record(page);
  for (const [path, lands] of [
    ["/workspace", "/workspace"],
    ["/studio", "/workspace/fea"],
    ["/chat/view", "/workspace/fea/view"],
    ["/studio/view", "/workspace/fea/view"],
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
  await page.goto("/about", { waitUntil: "domcontentloaded" });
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

test("where the page's scripts never run the stylesheet lifts the black by itself: after 600 ms on a page of the site, after 2 s on the home page", async ({ page }) => {
  await record(page);
  await page.route(/\/_next\/.*\.js(\?.*)?$/, (route) => route.abort());
  for (const [path, phase, holds] of [
    ["/about", "is-hold", 600],
    ["/", "is-enter", 2000],
  ] as const) {
    await page.goto(path, { waitUntil: "domcontentloaded" });
    await expect(page.locator(".page-transition")).toHaveCSS("opacity", "0", { timeout: 10_000 });
    const seen = await frames(page);
    // No script took the veil over: it keeps the class it was served with, and nobody is left under the black.
    expect(seen.every((frame) => frame.phase === phase), path).toBe(true);
    expect(seen[0], path).toMatchObject({ shown: true, opacity: 1, colour: "rgb(1, 1, 1)" });
    // The hold is counted from the veil's first style, a little before the first frame read here; then 600 ms out of black.
    const lifting = seen.find((frame) => frame.opacity < 1)!;
    const clear = seen.find((frame) => frame.opacity === 0)!;
    expect(lifting.at - seen[0].at, path).toBeGreaterThan(holds - 250);
    expect(lifting.at - seen[0].at, path).toBeLessThanOrEqual(holds + 200);
    expect(clear.at - seen[0].at, path).toBeLessThanOrEqual(holds + 600 + 300);
  }
});

test.describe("in a browser with scripting off", () => {
  test.use({ javaScriptEnabled: false });

  test("the stylesheet lifts the black at once, on the home page and on any other", async ({ page }) => {
    for (const [path, phase] of [
      ["/about", "is-hold"],
      ["/", "is-enter"],
    ]) {
      await page.goto(path, { waitUntil: "commit" });
      const veil = page.locator(".page-transition");
      await expect(veil).toHaveCount(1);
      // From the moment the veil is in the page it is clear 600 ms later: nothing holds the black.
      const began = Date.now();
      await expect.poll(() => veil.evaluate((layer) => getComputedStyle(layer).opacity), { intervals: [50], timeout: 5_000 }).toBe("0");
      expect(Date.now() - began, path).toBeLessThan(1000);
      await expect(veil).toHaveClass(`page-transition ${phase}`);
    }
  });
});

test("no focus ring is ever under the black: a link pressed from the keyboard brings its page in without it, and Tab ends it", async ({ page }) => {
  await record(page);
  await page.goto("/services");
  const veil = page.locator(".page-transition");
  await expect(veil).toHaveClass(/is-idle/, { timeout: 10_000 });
  // Tab to the header's About link and press Enter: the link keeps the focus and its ring, so the page comes in unveiled.
  const about = page.locator(".site-header a[href='/about']").first();
  for (let presses = 0; presses < 12 && !(await about.evaluate((link) => link === document.activeElement)); presses++) await page.keyboard.press("Tab");
  await expect(about).toBeFocused();
  await frames(page);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/about\/?$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText(ABOUT);
  await page.waitForTimeout(300);
  const byKeyboard = await frames(page);
  expect(byKeyboard.some((frame) => frame.path === "/about" && frame.ring)).toBe(true);
  expect(byKeyboard.every((frame) => frame.phase === "is-idle" && frame.opacity === 0)).toBe(true);
  // A press with the pointer brings the next page out of black; Tab while it lifts moves the focus on, and the black goes
  // in that frame. Whenever the Tab lands, no frame has a ring under a veil that is not out of the way.
  await page.locator(".site-header a[href='/services']").first().click();
  await expect(page).toHaveURL(/\/services\/?$/);
  await page.keyboard.press("Tab");
  await expect(veil).toHaveClass(/is-idle/);
  await page.waitForTimeout(300);
  const byPointer = await frames(page);
  expect(byPointer.some((frame) => frame.path === "/services" && frame.ring)).toBe(true);
  expect(byPointer.every((frame) => !frame.ring || (frame.phase === "is-idle" && frame.opacity === 0))).toBe(true);
});

test("links pressed one after the other end on the last page, whole, with the veil out of the way and nothing left of the moves", async ({ page }) => {
  await record(page);
  await page.goto("/about");
  const veil = page.locator(".page-transition");
  await expect(veil).toHaveClass(/is-idle/, { timeout: 10_000 });
  await frames(page);
  // To the home page, whose words begin to be typed in, and on to Services while its black is still lifting.
  await page.locator(".site-header .wordmark").click();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/");
  await page.locator(".site-header a[href='/services']").first().click();
  await expect(page).toHaveURL(/\/services\/?$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText(SERVICES);
  await expect(veil).toHaveClass(/is-idle/);
  const seen = await frames(page);
  // The second page starts from black again, wherever the first one's lift had got to, and ends clear.
  const second = seen.findIndex((frame) => frame.path === "/services");
  expect(seen[second]).toMatchObject({ phase: "is-lift", shown: true, copies: 0, running: 0 });
  expect(seen[second].opacity).toBeGreaterThanOrEqual(0.9);
  expect(seen[seen.length - 1]).toMatchObject({ path: "/services", phase: "is-idle", opacity: 0, copies: 0, running: 0 });
  await expect(veil).toHaveCount(1);
  await expect(page.locator(".intro-overlay, [data-intro-run]")).toHaveCount(0);
  // Three in a row, ending on the home page: its words are typed in and stand whole, and the veil is out of the way.
  await page.locator(".site-header a[href='/about']").first().click();
  await expect(page).toHaveURL(/\/about\/?$/);
  await page.locator(".site-header .wordmark").click();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/");
  await page.locator(".site-header a[href='/services']").first().click();
  await expect(page).toHaveURL(/\/services\/?$/);
  await page.locator(".site-header .wordmark").click();
  await expect.poll(() => new URL(page.url()).pathname).toBe("/");
  await expect(veil).toHaveClass(/is-idle/);
  await expectHeroWhole(page);
  await expect(veil).toHaveCSS("opacity", "0");
  await expect(veil).toHaveCount(1);
  await expect(page.locator(".intro-overlay, [data-intro-run]")).toHaveCount(0);
});

test("a page the browser brings back as it was left is shown at once, never left black", async ({ page }) => {
  await page.goto("/about");
  await expect(page.locator(".page-transition")).toHaveClass(/is-idle/, { timeout: 10_000 });
  // The test's browser keeps no page whole, so the browser's word that it brought one back is given for it: in the first
  // frame of a page that has just come in by a link, while its black is at its fullest.
  const restored = await page.evaluate(
    () =>
      new Promise<{ before: string; after: string; opacity: string }>((resolve) => {
        document.querySelector<HTMLElement>(".site-header a[href='/services']")!.click();
        const tick = () => {
          if (location.pathname !== "/services") return void requestAnimationFrame(tick);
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

  test("there is no veil and no typing: everything is there at once (ADR-0070 amendment 1)", async ({ page }) => {
    await record(page);
    await page.goto("/");
    await expectHeroWhole(page, "none");
    await expect(page.locator(".page-transition")).toBeHidden();
    // The words stay, so "Scroll to explore" is there from the start.
    await expect(page.locator("#overview .home-hero-explore")).toBeVisible();
    await page.waitForTimeout(1500);
    const seen = await frames(page);
    expect(seen.length).toBeGreaterThan(0);
    expect(seen.every((frame) => !frame.shown && frame.copies === 0 && frame.running === 0)).toBe(true);
    await expectHeroWhole(page, "none");
  });

  test("no page is veiled: not on its own load, not after a link, not after Back", async ({ page }) => {
    await record(page);
    await page.goto("/about");
    const veil = page.locator(".page-transition");
    await expect(veil).toBeHidden();
    await expect(veil).toHaveClass(/is-idle/);
    await page.waitForTimeout(700);
    await page.locator(".site-header a[href='/services']").first().click();
    await expect(page).toHaveURL(/\/services\/?$/);
    await expect(page.getByRole("heading", { level: 1 })).toContainText(SERVICES);
    await page.waitForTimeout(700);
    await page.locator(".site-header .wordmark").click();
    await expect.poll(() => new URL(page.url()).pathname).toBe("/");
    await expectHeroWhole(page, "none");
    await page.goBack();
    await expect.poll(() => new URL(page.url()).pathname).toBe("/services");
    await page.waitForTimeout(700);
    const seen = await frames(page);
    for (const path of ["/about", "/services", "/"]) expect(seen.some((frame) => frame.path === path), path).toBe(true);
    expect(seen.every((frame) => !frame.shown && frame.copies === 0 && frame.running === 0)).toBe(true);
    // A page that came in by a link or by Back never had the veil's class for black at all.
    expect(seen.filter((frame) => frame.path !== "/about").every((frame) => frame.phase === "is-idle")).toBe(true);
    await expect(veil).toHaveClass(/is-idle/);
  });
});
