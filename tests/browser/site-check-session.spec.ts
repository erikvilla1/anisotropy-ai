import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { test, expect } from "@playwright/test";
import { accessSession, SESSION, tokenHeaders } from "../../scripts/site-check/session";

// How the site-check robot gets past the early-access redirect (ADR-0145, ADR-0138 amendment 5), against a stand-in for the hosted
// site on this machine: a redirect rule that reads Access's cookie only, in front of an Access that answers the service token with
// that cookie. The preview server plays no part, and no request leaves the machine.

const TOKEN = tokenHeaders("id", "secret");
let server: Server;
let origin: string;
let givesCookie: boolean;
let asked: string[];

test.beforeAll(async () => {
  server = createServer((request, answer) => {
    const path = new URL(request.url ?? "/", "http://site").pathname;
    const session = (request.headers.cookie ?? "").includes(SESSION);
    const token = request.headers["cf-access-client-id"] === "id" && request.headers["cf-access-client-secret"] === "secret";
    asked.push(`${path}${session ? " +cookie" : ""}`);
    const page = (title: string) => answer.writeHead(200, { "Content-Type": "text/html" }).end(`<!DOCTYPE html><title>${title}</title><h1>${title}</h1>`);
    if (path === "/early-access") return page("Early access");
    // The redirect rule: before Access, on every path but the public page's and the API's, for a request without the cookie.
    if (!session && !path.startsWith("/api/")) return answer.writeHead(302, { Location: `${origin}/early-access` }).end();
    // Access: its sign-in for a request with neither the cookie nor the token.
    if (!session && !token) return answer.writeHead(403, { "Content-Type": "text/plain" }).end("Access's sign-in");
    if (path === "/api/version") {
      const cookie = givesCookie && token ? { "Set-Cookie": `${SESSION}=a.b.c; Path=/; HttpOnly` } : {};
      return answer.writeHead(200, { "Content-Type": "application/json", ...cookie }).end(JSON.stringify({ git_commit: "abc" }));
    }
    return page("Workspace");
  });
  await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
  origin = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
});

test.afterAll(async () => {
  await new Promise((done) => server.close(done));
});

test.beforeEach(() => {
  givesCookie = true;
  asked = [];
});

test("with the token's headers alone, a page of the site is answered with the early-access page", async ({ context }) => {
  await context.setExtraHTTPHeaders(TOKEN);
  const page = await context.newPage();
  await page.goto(`${origin}/workspace/fea`);
  await expect(page).toHaveURL(`${origin}/early-access`);
  await expect(page.getByRole("heading")).toHaveText("Early access");
});

test("signed in with the token first, the context keeps Access's cookie and its pages open", async ({ context }) => {
  expect(await accessSession(context, origin, TOKEN)).toBe(true);
  expect(asked).toEqual(["/api/version"]);
  const page = await context.newPage();
  await page.goto(`${origin}/workspace/fea`);
  await expect(page).toHaveURL(`${origin}/workspace/fea`);
  await expect(page.getByRole("heading")).toHaveText("Workspace");
  expect(asked).toContain("/workspace/fea +cookie");
});

test("a page asked for through the robot's own handlers carries the cookie: the token added to a request sent on, and to one fetched", async ({ context }) => {
  // `context()` in run.ts adds the token to every request of the site and sends it on, and fetches a job's file itself.
  await context.route((url) => url.origin === origin && url.pathname !== "/fetched", (route) => route.continue({ headers: { ...route.request().headers(), ...TOKEN } }));
  await context.route((url) => url.origin === origin && url.pathname === "/fetched", async (route) =>
    route.fulfill({ response: await route.fetch({ headers: { ...route.request().headers(), ...TOKEN }, maxRedirects: 0 }) }));
  expect(await accessSession(context, origin, TOKEN)).toBe(true);
  const page = await context.newPage();
  for (const path of ["/workspace/wing", "/fetched"]) {
    await page.goto(origin + path);
    await expect(page).toHaveURL(origin + path);
    await expect(page.getByRole("heading")).toHaveText("Workspace");
    expect(asked).toContain(`${path} +cookie`);
  }
});

test("no token asks nothing, and an Access that gives no cookie is said so", async ({ context }) => {
  expect(await accessSession(context, origin, tokenHeaders(undefined, " "))).toBe(false);
  expect(asked).toEqual([]);
  givesCookie = false;
  expect(await accessSession(context, origin, TOKEN)).toBe(false);
  expect(await accessSession(context, "http://127.0.0.1:9", TOKEN)).toBe(false); // nothing listens there
});
