import type { Page, Request } from "@playwright/test";
import { SEEN_KEY } from "../../lib/site-opening";

/** Makes every page this tab opens a page of a tab that has seen the home page's opening, so the page is there at once: for
 * a case that is not about the opening. */
export async function seenOpening(page: Page): Promise<void> {
  await page.addInitScript((key) => {
    try {
      window.sessionStorage.setItem(key, "1");
    } catch {
      // a browser that keeps nothing plays the opening
    }
  }, SEEN_KEY);
}

/** The paths the hosted site's redirect rule leaves alone for a visitor without a session (docs/walkthroughs/early-access.md,
 * step 4): the public page's own, the build's files, the brand's files, the API, Cloudflare's own, the team's sign-in and
 * the tab icon. */
export function openWhileClosed(path: string): boolean {
  return path.startsWith("/early-access") || path.startsWith("/_next/") || path.startsWith("/assets/brand/") || path.startsWith("/api/")
    || path.startsWith("/cdn-cgi/") || path === "/login" || path === "/favicon.ico";
}

/** Puts the hosted site's redirect rule in front of the page, as it stands until the site is opened in Cloudflare
 * (ADR-0145, ADR-0228): every request to the site (`baseURL`) for a path the rule does not leave alone is answered with a
 * 302 to /early-access. Returns the requests it sent back, by method and path. */
export async function closedSite(page: Page, baseURL: string): Promise<string[]> {
  const sentBack: string[] = [];
  const origin = new URL(baseURL).origin;
  await page.route(
    (url) => url.origin === origin && !openWhileClosed(url.pathname),
    async (route) => {
      const request: Request = route.request();
      sentBack.push(`${request.method()} ${new URL(request.url()).pathname}`);
      await route.fulfill({ status: 302, headers: { Location: `${origin}/early-access` } });
    },
  );
  return sentBack;
}
