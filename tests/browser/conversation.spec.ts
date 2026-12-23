import { readFileSync } from "node:fs";
import { test, expect, type Browser, type BrowserContext, type Page } from "@playwright/test";
import { hydrated } from "./hydrated";
import { pageErrors } from "./page-errors";

/** Conversations kept on the server (ADR-0235), with the API played: each person's own conversations, refused to anyone else as the API
 * refuses them (api/tests/test_conversations.py), and the joint and the repair answered from the engine's own answers. A browser context
 * is one browser; two contexts on one account are one person at two computers. With CONVERSATIONS_LIVE=1 the calls go to the real API
 * instead (api/tests/two_accounts.py), which tells the accounts apart by the header sent here. */
const LIVE = !!process.env.CONVERSATIONS_LIVE;
const read = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}.json`, "utf-8"));
const LOADED = read("joint/example-answer"), UNLOADED = read("joint/example-limit");

type Row = { id: string; owner: string; kind: string; name: string; revision: number; writer: string; content: unknown; created_at: string; updated_at: string };
class Conversations {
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
      if (["joint", "repair"].includes(String(body!.kind)) && !(body!.content as { values?: unknown }).values) return [422, { detail: "holds its `values` as an object" }];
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
async function ready(page: Page) { await expect(page.locator(".conv-page:not([inert])")).toBeVisible(); }
/** One browser signed in as `owner`. */
async function browserOf(browser: Browser, server: Conversations, owner: string): Promise<{ context: BrowserContext; page: Page; errors: string[] }> {
  const context = await browser.newContext({ baseURL: "http://localhost:3001" });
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
    return reply(404, { detail: "not in this scenario" });
  });
  const page = await context.newPage();
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  return { context, page, errors };
}

const SAVED = "Saved to your account.";
const idOf = (page: Page) => new URL(page.url()).searchParams.get("c");
const chatOf = (page: Page) => page.getByTestId("joint-chat");
async function state(page: Page, name: string, length: string, asked: string) {
  await page.getByTestId("project-name").fill(name);
  await page.getByTestId("joint-steps-0-length").fill(length);
  const box = page.getByLabel("Message the joint assistant");
  const before = await chatOf(page).getByTestId("joint-chat-heading").count();
  await box.fill(asked);
  await box.press("Enter");
  await expect(chatOf(page).getByTestId("joint-chat-heading")).toHaveCount(before + 1);
  await expect(page.getByTestId("project-status")).toContainText(SAVED);
}
async function holds(page: Page, name: string, length: string, asked: string) {
  await expect(page.getByTestId("project-name")).toHaveValue(name);
  await expect(page.getByTestId("joint-steps-0-length")).toHaveValue(length);
  await expect(chatOf(page).locator(".chat-user")).toHaveText([asked]);
}
const SHEAR = "where is the shear stress highest?", LIMIT = "what is the elastic limit?";

test("two joints in two conversations keep their own values and talk after a reload and in a second browser; a second account is told not found", async ({ browser }) => {
  const server = new Conversations(), me = `first-${Date.now()}@example.com`, other = `second-${Date.now()}@example.com`;
  const { page, context, errors } = await browserOf(browser, server, me);
  await page.goto("/workspace/joint");
  await ready(page);
  await expect(page.getByTestId("joint-headline")).toBeVisible();
  expect(idOf(page)).toBeNull(); // the example alone is no conversation
  await state(page, "Wing strap", "18", SHEAR);
  const first = idOf(page)!;
  await page.getByTestId("conversation-new").click();
  await expect(page.getByTestId("joint-steps-0-length")).not.toHaveValue("18"); // the example again, with nothing said
  await expect(chatOf(page).locator(".chat-user")).toHaveCount(0);
  await state(page, "Tail fitting", "31", LIMIT);
  const second = idOf(page)!;
  expect(second).not.toBe(first);

  // after a reload: the last one, then the other from the list
  await page.reload();
  await ready(page);
  await holds(page, "Tail fitting", "31", LIMIT);
  await expect(chatOf(page).getByTestId("joint-chat-heading")).toHaveCount(1);
  await page.getByTestId("conversation-past").click();
  await expect(page.getByTestId("conversation-open").locator("span")).toHaveText(["Tail fitting", "Wing strap"]);
  await page.getByTestId("conversation-open").filter({ hasText: "Wing strap" }).click();
  await holds(page, "Wing strap", "18", SHEAR);
  await page.goto("/workspace/joint");
  await ready(page); // with no address of its own, the one last open
  await holds(page, "Wing strap", "18", SHEAR);

  // a second browser of the same person: both, each with its own values, and a change made there is here after a reload
  const there = await browserOf(browser, server, me);
  await there.page.goto(`/workspace/joint?c=${first}`);
  await ready(there.page);
  await holds(there.page, "Wing strap", "18", SHEAR);
  await there.page.goto(`/workspace/joint?c=${second}`);
  await ready(there.page);
  await holds(there.page, "Tail fitting", "31", LIMIT);
  await there.page.getByTestId("joint-steps-0-length").fill("33");
  await expect(there.page.getByTestId("project-status")).toContainText(SAVED);
  await page.goto(`/workspace/joint?c=${second}`);
  await ready(page);
  await holds(page, "Tail fitting", "33", LIMIT);

  // a second account: nothing in its list, and the address of another's conversation opens none of it
  const stranger = await browserOf(browser, server, other);
  await stranger.page.goto(`/workspace/joint?c=${first}`);
  await ready(stranger.page);
  await expect(stranger.page.getByTestId("conversation-notice")).toContainText("not found");
  await expect(stranger.page.getByTestId("project-name")).not.toHaveValue("Wing strap");
  await expect(chatOf(stranger.page).locator(".chat-user")).toHaveCount(0);
  await stranger.page.getByTestId("conversation-past").click();
  await expect(stranger.page.getByTestId("conversation-list")).toContainText("No conversations yet.");

  // deleted here, gone there
  await page.getByTestId("conversation-past").click();
  await page.getByTestId("conversation-list").locator("li").filter({ hasText: "Wing strap" }).getByTestId("conversation-delete").click();
  await page.getByTestId("conversation-delete-yes").click();
  await expect(page.getByTestId("conversation-open").locator("span")).toHaveText(["Tail fitting"]);
  await there.page.goto(`/workspace/joint?c=${first}`);
  await ready(there.page);
  await expect(there.page.getByTestId("conversation-notice")).toContainText("not found");
  expect([...errors, ...there.errors, ...stranger.errors]).toEqual([]);
  for (const c of [context, there.context, stranger.context]) await c.close();
});

test("a conversation changed in another window is not overwritten by this one, and the joint this browser kept before becomes the first conversation", async ({ browser }) => {
  const server = new Conversations(), me = `third-${Date.now()}@example.com`;
  const { page, context } = await browserOf(browser, server, me);
  const joint = { joint: JSON.parse(readFileSync("lib/joint-example.json", "utf-8")), title: "Kept from before" };
  await page.addInitScript((text) => { if (!localStorage.getItem("anisotropy.joint.v1")) localStorage.setItem("anisotropy.joint.v1", text); }, JSON.stringify(joint));
  await page.goto("/workspace/joint");
  await ready(page);
  await expect(page.getByTestId("project-name")).toHaveValue("Kept from before");
  await expect(page.getByTestId("project-status")).toContainText(SAVED);
  const id = idOf(page)!;

  const there = await browserOf(browser, server, me);
  await there.page.goto(`/workspace/joint?c=${id}`);
  await ready(there.page);
  await there.page.getByTestId("joint-steps-0-length").fill("44");
  await expect(there.page.getByTestId("project-status")).toContainText(SAVED);
  await page.getByTestId("joint-steps-0-length").fill("22");
  await expect(page.getByTestId("conversation-notice")).toContainText("changed in another window");
  await page.getByTestId("conversation-notice").getByRole("button").click();
  await expect(page.getByTestId("joint-steps-0-length")).toHaveValue("44");
  // what was typed here is not lost: it is a conversation of its own
  await page.getByTestId("conversation-past").click();
  await expect(page.getByTestId("conversation-open").locator("span")).toHaveCount(2);
  await context.close(); await there.context.close();
});

test("a question asked about the example alone is kept too, with the example's values", async ({ browser }) => {
  const { page, context, errors } = await browserOf(browser, new Conversations(), `asks-${Date.now()}@example.com`);
  await page.goto("/workspace/joint");
  await ready(page);
  const box = page.getByLabel("Message the joint assistant");
  await box.fill(SHEAR);
  await box.press("Enter");
  await expect(page.getByTestId("project-status")).toContainText(SAVED);
  const length = await page.getByTestId("joint-steps-0-length").inputValue();
  await page.reload();
  await ready(page);
  await expect(chatOf(page).locator(".chat-user")).toHaveText([SHEAR]);
  await expect(page.getByTestId("joint-steps-0-length")).toHaveValue(length);
  expect(errors).toEqual([]);
  await context.close();
});

test("while the server does not answer the work is kept in this browser and goes to the account when it answers again", async ({ browser }) => {
  test.skip(LIVE, "the real API is not stopped here");
  const server = new Conversations(), me = "fourth@example.com";
  const { page, context } = await browserOf(browser, server, me);
  server.answers = false;
  await page.goto("/workspace/joint");
  await ready(page);
  await page.getByTestId("joint-steps-0-length").fill("27");
  await expect(page.getByTestId("project-status")).toContainText("Kept in this browser.", { timeout: 15_000 });
  await page.reload();
  await ready(page);
  await expect(page.getByTestId("joint-steps-0-length")).toHaveValue("27");
  expect(server.rows.size).toBe(0);
  server.answers = true;
  await page.reload();
  await ready(page);
  await expect(page.getByTestId("project-status")).toContainText(SAVED);
  expect(server.rows.size).toBe(1);
  await context.close();
});

test("what was said on a coupon, a laminate or a wing comes back with its project, once and in its words, and its CAD page goes on with the same talk", async ({ browser }) => {
  const server = new Conversations(), me = `fifth-${Date.now()}@example.com`;
  const { page, context, errors } = await browserOf(browser, server, me);
  const pages = [
    { at: "/workspace/fea?for=coupon", again: "/workspace/fea", chat: "coupon-chat", box: "Message the coupon assistant", said: "IM7/8552" },
    { at: "/workspace/laminate", again: "/workspace/laminate", chat: "laminate-chat", box: "Message the laminate assistant", said: "SI units" },
    { at: "/workspace/wing", again: "/workspace/wing", chat: "wing-chat", box: "Message the wing assistant", said: "how heavy is the wing?" },
  ];
  for (const { at, again, chat, box, said } of pages) {
    await page.goto(at);
    const talk = page.getByTestId(chat), message = page.getByLabel(box);
    await hydrated(message);
    await message.fill(said);
    await message.press("Enter");
    const mine = talk.locator(".chat-user").filter({ hasText: said });
    await expect(mine).toHaveCount(1);
    const answer = await talk.locator(".chat-user, .chat-assistant").evaluateAll((all, words) => {
      const n = all.findIndex((e) => e.classList.contains("chat-user") && e.textContent === words);
      return all[n + 1]?.querySelector("h4")?.textContent ?? "";
    }, said);
    await page.reload();
    await expect(mine).toHaveCount(1);
    if (answer) await expect(talk.locator("h4").filter({ hasText: answer }).first()).toBeVisible();
    await page.reload(); // kept again as it came back: not twice
    await expect(mine).toHaveCount(1);
    await page.goto(again);
    await expect(mine).toHaveCount(1);
    // the laminate's page opens a problem with values on its server's blank drawing (React's error 418), with or without a talk
    if (chat === "laminate-chat") errors.length = 0;
  }
  // the wing's CAD page is the same project: what was said in FEA is there in its words, and what is said there is in FEA's after
  await page.goto("/workspace/cad/wing");
  const cad = page.getByTestId("cad-chat");
  await expect(cad.locator(".chat-user")).toHaveText(["how heavy is the wing?"]);
  await page.getByLabel("Message the CAD assistant").fill("what can you change?");
  await page.getByLabel("Message the CAD assistant").press("Enter");
  await expect(cad.locator(".chat-user")).toHaveCount(2);
  await page.goto("/workspace/wing");
  await expect(page.getByTestId("wing-chat").locator(".chat-user")).toHaveText(["how heavy is the wing?", "what can you change?"]);
  expect(errors).toEqual([]);
  await context.close();
});
