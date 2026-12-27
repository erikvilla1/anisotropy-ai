import { readFileSync } from "node:fs";
import { expect, type Browser, type BrowserContext, type BrowserContextOptions, type Page } from "@playwright/test";
import { pageErrors } from "./page-errors";

/** Conversations kept on the server (ADR-0235), with the API played: each person's own conversations, refused to anyone else as the API
 * refuses them (api/tests/test_conversations.py), and the joint and the repair answered from the engine's own answers. A browser context
 * is one browser; two contexts on one account are one person at two computers. With CONVERSATIONS_LIVE=1 the calls go to the real API
 * instead (api/tests/two_accounts.py), which tells the accounts apart by the header sent here. */
export const LIVE = !!process.env.CONVERSATIONS_LIVE;
const read = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}.json`, "utf-8"));
const LOADED = read("joint/example-answer"), UNLOADED = read("joint/example-limit");

type Row = { id: string; owner: string; kind: string; name: string; revision: number; writer: string; content: unknown; created_at: string; updated_at: string };
export class Conversations {
  rows = new Map<string, Row>();
  answers = true;
  private clock = Date.parse("2026-12-23T18:00:00Z");
  call(owner: string, method: string, path: string, body: Record<string, unknown> | null): [number, unknown] {
    if (!this.answers) return [503, { detail: "The run records database did not answer" }];
    const id = path.split("/")[3];
    const listed = ({ content: _, writer: __, owner: ___, ...row }: Row) => row;
    if (!id) return [200, [...this.rows.values()].filter((r) => r.owner === owner).sort((a, b) => b.updated_at.localeCompare(a.updated_at)).map(listed)];
    const row = this.rows.get(id);
    if (row && row.owner !== owner) return [404, { detail: "No conversation of yours" }];
    if (method === "PUT") {
      if (["joint", "repair", "bolted", "scarf", "plies"].includes(String(body!.kind)) && !(body!.content as { values?: unknown }).values) return [422, { detail: "holds its `values` as an object" }];
      if (row && row.revision !== body!.base && row.writer !== body!.writer) return [409, { detail: "This conversation was changed since" }];
      const at = new Date(this.clock += 1000).toISOString();
      const next = { id, owner, kind: String(body!.kind), name: String(body!.name), revision: (row?.revision ?? 0) + 1, writer: String(body!.writer), content: body!.content, created_at: row?.created_at ?? at, updated_at: at };
      this.rows.set(id, next);
      return [200, listed(next)];
    }
    if (!row) return [404, { detail: "No conversation of yours" }];
    if (method === "DELETE") { this.rows.delete(id); return [204, null]; }
    return [200, row];
  }
}

const cors = { "access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "*" };
/** The page once it has looked for its conversation: before that nothing on it takes a word or a click. */
export async function ready(page: Page) { await expect(page.locator(".conv-page:not([inert])")).toBeVisible(); }
/** One browser signed in as `owner`. */
export async function browserOf(browser: Browser, server: Conversations, owner: string, more: BrowserContextOptions = {}): Promise<{ context: BrowserContext; page: Page; errors: string[] }> {
  const context = await browser.newContext({ baseURL: "http://localhost:3001", ...more });
  await context.route(/\/v1\/.*/, async (route) => {
    const request = route.request(), path = new URL(request.url()).pathname, method = request.method();
    if (method === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    if (LIVE) return route.fulfill({ response: await route.fetch({ headers: { ...request.headers(), "x-test-account": owner } }) });
    const reply = (status: number, body: unknown) => route.fulfill({ status, headers: cors, contentType: "application/json", body: body === null ? "" : JSON.stringify(body) });
    if (path.startsWith("/v1/conversations")) return reply(...server.call(owner, method, path, method === "PUT" ? request.postDataJSON() : null));
    if (path === "/v1/joints/analyze") {
      const { joint } = request.postDataJSON() as { joint: { applied?: unknown } };
      return reply(200, { ...(joint.applied ? LOADED : UNLOADED), joint });
    }
    if (path === "/v1/workspace/assistant") return reply(200, { proposes: false, provider: null, model: null });
    if (path === "/v1/workspace/questions") return reply(200, { run_id: null, writer: "anthropic", model: "claude-stub", prose: ["A convergence study refines the mesh until the answer stops moving."],
      sources: [], covered: true, withheld: false, reason: null, start: null });
    if (path === "/v1/coupon-jobs" || (path === "/v1/projects" && method === "GET")) return reply(200, []);
    return reply(404, { detail: "not in this scenario" });
  });
  const page = await context.newPage();
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  return { context, page, errors };
}
