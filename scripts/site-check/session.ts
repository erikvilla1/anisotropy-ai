import type { BrowserContext } from "@playwright/test";

/** Access's cookie. In front of Access a redirect rule sends every page request that does not carry it to the public early-access page,
 * whatever headers the request has (ADR-0145, docs/walkthroughs/early-access.md step 4), so the service token's two headers alone no
 * longer open a page of the site. */
export const SESSION = "CF_Authorization";

/** A path the redirect rule leaves alone: a request to it reaches Access, which answers a service token with its cookie. */
export const SESSION_PATH = "/api/version";

/** The service token's two headers, or none when the run has no token (a local copy of the site). Their names are in lower case: the
 * redirect rule's exception for the token reads a name as sent, and a request sent over HTTP/1.1 keeps the case it is given
 * (docs/walkthroughs/early-access.md). */
export function tokenHeaders(id: string | undefined, secret: string | undefined): Record<string, string> {
  return id?.trim() && secret?.trim() ? { "cf-access-client-id": id.trim(), "cf-access-client-secret": secret.trim() } : {};
}

/** Signs the context in as a browser is signed in: one request with the token to a path the redirect rule leaves alone, whose answer
 * carries Access's cookie; the context's own requests share its pages' cookies, so every page opened after it carries the cookie
 * (ADR-0138 amendment 5). Answers whether the context holds the cookie. Nothing of a failure is printed: its error names the request. */
export async function accessSession(ctx: BrowserContext, origin: string, token: Record<string, string>): Promise<boolean> {
  if (Object.keys(token).length === 0) return false;
  try {
    await ctx.request.get(origin + SESSION_PATH, { headers: token, maxRedirects: 0, timeout: 30_000 });
  } catch {
    return false;
  }
  return (await ctx.cookies(origin)).some((cookie) => cookie.name === SESSION);
}
