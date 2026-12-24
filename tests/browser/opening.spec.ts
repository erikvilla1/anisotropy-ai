import { devices, expect, test, type Page } from "@playwright/test";
import { browserOf, Conversations, LIVE, ready } from "./conversations-api";
import { hydrated } from "./hydrated";
import { openedInChat } from "./views";

// Workspace opens on a conversation (ADR-0124 amendment 4): a question is answered in it, a message that opens some work goes on as the
// same conversation on the work's page, the earlier ones are on the left, and Chat, CAD and FEA are views of the work, shown when asked.

const QUESTION = "What is a mesh convergence study in FEA?", JOINT = "set up a bonded joint";
const box = (page: Page) => page.getByRole("textbox", { name: "What do you want to work on?" });
const say = async (page: Page, text: string) => { await box(page).fill(text); await box(page).press("Enter"); };
const side = (page: Page) => page.getByTestId("workspace-projects").locator("li");

test("a question is answered in the opening chat, the joint asked for next goes on as the same conversation, and both views and a reload keep it", async ({ browser }) => {
  test.skip(LIVE, "the answer is played");
  const server = new Conversations(), me = "opening@example.com";
  const { page, errors } = await browserOf(browser, server, me);
  await page.goto("/workspace");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("What do you want to work on?");
  await expect(side(page)).toHaveCount(0);
  await say(page, QUESTION);
  await expect(page.getByTestId("fea-start-answer")).toContainText("until the answer stops moving");
  await expect(page).toHaveURL(/\/workspace\/?\?c=/); // answered here: no page opened for it
  await expect(side(page)).toHaveText(/What is a mesh convergence study.*Chat/);
  const opening = new URL(page.url()).searchParams.get("c")!;
  await expect.poll(() => server.rows.get(opening)?.kind).toBe("chat");

  await say(page, JOINT);
  await expect(page).toHaveURL(/\/workspace\/joint\/?\?view=chat&c=/);
  const talk = page.getByTestId("joint-assistant");
  await expect(talk.locator(".chat-user")).toHaveText([QUESTION, JOINT]); // the same talk, each message once
  await expect(talk).toContainText("until the answer stops moving");
  await expect(page.getByTestId("ws-stage")).toBeHidden();
  await expect(page.getByTestId("view-cad")).toBeVisible(); // a joint has both views (ADR-0184 amendment 35)
  await expect(side(page)).toHaveCount(1); // one conversation, not the opening one beside the joint's
  await expect(side(page).locator("small")).toHaveText("Joint");
  await expect.poll(() => [...server.rows.values()].map((r) => r.kind)).toEqual(["joint"]);

  await openedInChat(page, "joint"); // FEA, by its button
  await expect(page.getByTestId("ws-stage")).toBeVisible();
  await expect(page.getByTestId("project-name")).toBeVisible();
  await expect(talk.locator(".chat-user")).toHaveText([QUESTION, JOINT]);
  await page.getByTestId("view-chat").click();
  await page.reload();
  await ready(page);
  await expect(page.getByTestId("workspace-shell")).toHaveAttribute("data-view", "chat");
  await expect(talk.locator(".chat-user")).toHaveText([QUESTION, JOINT]);

  // a new conversation, then the earlier one from the list, then deleted from it
  await page.getByTestId("workspace-new").click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("What do you want to work on?");
  await side(page).getByTestId("workspace-open").click();
  await openedInChat(page, "joint");
  await page.getByTestId("view-chat").click();
  await expect(talk.locator(".chat-user")).toHaveText([QUESTION, JOINT]);
  await page.getByTestId("workspace-new").click();
  await side(page).hover();
  await side(page).getByTestId("workspace-delete").click();
  await side(page).getByTestId("workspace-delete-yes").click();
  await expect(side(page)).toHaveCount(0);
  await expect.poll(() => server.rows.size).toBe(0);
  expect(errors).toEqual([]);
});

test("the screen changes only when asked: a button of the chat that opens a part of the model shows the model", async ({ browser }) => {
  test.skip(LIVE, "the joint is played");
  const { page, errors } = await browserOf(browser, new Conversations(), "shown@example.com");
  await page.goto("/workspace/joint?view=chat");
  await ready(page);
  const message = page.getByLabel("Message the joint assistant");
  await message.fill("where is the shear stress highest?");
  await message.press("Enter");
  await expect(page.getByTestId("joint-chat-heading")).toHaveCount(1);
  await page.keyboard.press("Escape");
  await message.blur();
  await page.keyboard.press("t"); // the tree is the model's
  await expect(page.getByTestId("workspace-shell")).toHaveAttribute("data-view", "chat");
  await expect(page.getByTestId("ws-rail")).toBeHidden();
  expect(errors).toEqual([]);
});

test("on a phone the chat fills the screen, the earlier conversations open over it, and the views switch", async ({ browser }) => {
  test.skip(LIVE, "the joint is played");
  const { defaultBrowserType: _, ...phone } = devices["iPhone 13"];
  const { page, errors } = await browserOf(browser, new Conversations(), "phone@example.com", phone);
  await page.goto("/workspace");
  await expect(page.getByTestId("workspace-side")).toBeHidden();
  await say(page, JOINT);
  await expect(page.getByTestId("joint-assistant").locator(".chat-user")).toHaveText([JOINT]);
  await expect(page.getByLabel("Message the joint assistant")).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  await page.getByTestId("workspace-side-toggle").click();
  await expect(side(page).locator("small")).toHaveText("Joint");
  await page.getByTestId("workspace-side-toggle").click();
  await openedInChat(page, "joint");
  await expect(page.getByTestId("ws-stage")).toBeVisible();
  await expect(page.getByTestId("view-chat")).toBeInViewport();
  expect(errors).toEqual([]);
});

// a message box is in the page's prepared HTML, so it takes words before the page's programs have come: they stay (`useEarlyWords`)
for (const path of ["/workspace", "/workspace/wing", "/workspace/part", "/workspace/cad/wing"]) {
  test(`words typed at ${path} before the page's programs have come are still there after, and are the message's`, async ({ page }) => {
    let arrive = () => {};
    const typed = new Promise<void>((resolve) => { arrive = resolve; });
    await page.route((url) => url.pathname.endsWith(".js"), async (route) => { await typed; await route.continue(); });
    await page.route(/\/v1\//, (route) => route.fulfill({ status: 404, contentType: "application/json", body: "{}" }));
    await page.goto(path, { waitUntil: "commit" });
    const box = page.locator("textarea").first();
    await box.click();
    await page.keyboard.type("two straps are bonded");
    await page.keyboard.press("Enter"); // too early: nothing is there to send it yet
    arrive();
    await hydrated(box);
    await expect(box).toHaveValue("two straps are bonded");
    await expect(page.locator("form:has(textarea) button[type=submit]").first()).toBeEnabled();
    await page.waitForTimeout(500); // the renders that emptied it
    await expect(box).toHaveValue("two straps are bonded");
    await page.keyboard.type(" together");
    await expect(box).toHaveValue("two straps are bonded together");
  });
}
