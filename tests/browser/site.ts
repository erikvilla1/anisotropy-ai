import { createServer, request as ask, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import type { Page } from "@playwright/test";
import { SEEN_MARK } from "../../lib/site-opening";

/** Makes every page this tab opens a page whose opening has played already, so the page is there at once: for a case that
 * is not about the opening. The mark is the one the page sets itself once its opening has played (lib/site-opening.ts);
 * here it is set as soon as the document has its root, before anything is drawn. */
export async function seenOpening(page: Page): Promise<void> {
  await page.addInitScript((mark) => {
    const set = () => {
      if (!document.documentElement) return false;
      document.documentElement.setAttribute(mark, "");
      return true;
    };
    if (set()) return;
    const watch = new MutationObserver(() => {
      if (set()) watch.disconnect();
    });
    watch.observe(document, { childList: true });
  }, SEEN_MARK);
}

/** The paths the hosted site's redirect rule leaves alone for a visitor without a session (docs/walkthroughs/early-access.md,
 * step 4): the public page's own, the build's files, the brand's files, the API, Cloudflare's own, the team's sign-in and
 * the tab icon. */
export function openWhileClosed(path: string): boolean {
  return path.startsWith("/early-access") || path.startsWith("/_next/") || path.startsWith("/assets/brand/") || path.startsWith("/api/")
    || path.startsWith("/cdn-cgi/") || path === "/login" || path === "/favicon.ico";
}

/** The hosted site as it stands until it is opened in Cloudflare (ADR-0145, ADR-0228), on an address of its own on this
 * machine: every request for a path the redirect rule does not leave alone is answered with a 302 to /early-access, and every
 * other request is handed to the built site (`baseURL`) and its answer handed back. A server of its own, as in
 * site-check-session.spec.ts, because a redirect has to be a real one: WebKit refuses a 302 made up by `page.route`
 * (2026-12-12, "Cannot fulfill with redirect status"). `sentBack` lists the requests the rule sent back, by method and path. */
export type ClosedSite = { origin: string; sentBack: string[]; close: () => Promise<void> };

export async function closedSite(baseURL: string): Promise<ClosedSite> {
  const site = new URL(baseURL);
  const sentBack: string[] = [];
  let origin = "";
  const server: Server = createServer((request, answer) => {
    const path = new URL(request.url ?? "/", "http://site").pathname;
    if (!openWhileClosed(path)) {
      sentBack.push(`${request.method} ${path}`);
      answer.writeHead(302, { Location: `${origin}/early-access` }).end();
      return;
    }
    const passed = ask({ hostname: site.hostname, port: site.port, path: request.url, method: request.method, headers: { ...request.headers, host: site.host } }, (from) => {
      answer.writeHead(from.statusCode ?? 502, from.headers);
      from.pipe(answer);
    });
    passed.on("error", () => {
      if (!answer.headersSent) answer.writeHead(502);
      answer.end();
    });
    request.pipe(passed);
  });
  await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
  origin = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  const close = () =>
    new Promise<void>((done) => {
      server.close(() => done());
      server.closeAllConnections();
    });
  return { origin, sentBack, close };
}
