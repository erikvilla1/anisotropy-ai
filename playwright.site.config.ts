import { defineConfig } from "@playwright/test";
import base from "./playwright.config";
import studio from "./playwright.studio.config";

// Every browser spec the other configurations do not run (ADR-0114): the public pages, the home page's demo, the shell, the
// libraries and the phone check. They need the built site only, so a new spec file is run here by default and CI cannot miss it.
// The calculator needs the real API (playwright.calculator.config.ts), the workspace's scenarios play the API from fixtures
// (playwright.studio.config.ts), and the live run reaches a real API on purpose (playwright.studio-live.config.ts). The workspace's list is
// read from its own configuration, so a spec named there runs there and not here a second time (ADR-0114 amendment 10).
export default defineConfig({
  ...base,
  testIgnore: ["calculator.spec.ts", "studio-live.spec.ts", "strengths-live.spec.ts", ...(studio.testMatch as string[])],
  // Twice Playwright's 30 s: Firefox and WebKit draw the 3D views in software on a CI runner, more slowly than Chromium.
  timeout: 60_000,
  // One browser at a time: the intro, shell and demo specs time the page's fades and slides frame by frame, and a second
  // browser on a CI runner's four cores drops frames (intro.spec.ts saw 4 frames of a fade for its 5 when two ran at once).
  workers: 1,
  webServer: [{ command: "npm run preview", url: "http://localhost:3001/", reuseExistingServer: !process.env.CI }],
});
