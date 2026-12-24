import { defineConfig } from "@playwright/test";

// The engine the browser tests run in (ADR-0114): Chromium unless BROWSER names another. Chromium runs as an installed Edge locally,
// or as BROWSER_CHANNEL names it (CI's bundled `chromium`); BROWSER=firefox runs Firefox, BROWSER=webkit runs WebKit, Safari's engine
// and the one every browser on an iPhone or iPad uses.
const ENGINES = ["chromium", "firefox", "webkit"] as const;
type Engine = (typeof ENGINES)[number];
const engine = (process.env.BROWSER || "chromium") as Engine;
if (!ENGINES.includes(engine)) throw new Error(`BROWSER=${engine}: one of ${ENGINES.join(", ")}`);

export default defineConfig({
  testDir: "./tests/browser",
  fullyParallel: false,
  // On CI, a spec that fails in Firefox or WebKit runs once more, and the report names it flaky (ADR-0114): a runner draws their
  // pages in software at a few frames a second, and a click or a fade now and then lands between frames. Chromium never retries.
  retries: process.env.CI && engine !== "chromium" ? 1 : 0,
  use: {
    baseURL: process.env.PREVIEW_URL || "http://localhost:3001",
    browserName: engine,
    channel: engine === "chromium" ? process.env.BROWSER_CHANNEL || "msedge" : undefined,
    // Firefox gives no WebGL at all without a window (Mozilla bug 1375585), and the 3D views then say so instead of drawing, so it
    // runs with its window; on Linux that needs a display, which CI gives it with `xvfb-run`. Chromium and WebKit draw without one.
    headless: engine !== "firefox",
    viewport: { width: 1440, height: 1000 },
    // Models jump to their next state instead of gliding to it, as on a device that asks for reduced motion, so a test reads the state and
    // not a picture on the way to it; a test of the motion itself asks for it (`page.emulateMedia`).
    contextOptions: { reducedMotion: "reduce" },
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  reporter: "list",
});
