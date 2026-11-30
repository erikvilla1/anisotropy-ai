import { test, expect } from "@playwright/test";

// The public early-access page (ADR-0145): all a visitor without a sign-in sees of the hosted site. The Worker's path that
// takes the address is answered by the test, since the preview server has no Worker.

test("the early-access page stands alone: the logo, the statement, one email field and the team's way in", async ({ page }) => {
  await page.goto("/early-access");
  await expect(page).toHaveTitle("Early access | Anisotropy");
  await expect(page.locator(".site-header, .site-footer")).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("One engineering platformfor composite theoryand real test data");
  await expect(page.locator(".early-top .brand-name")).toHaveText("Anisotropy");
  // One link, the team's, to the address behind the sign-in; nothing leads into the site, which a visitor cannot open.
  const links = page.locator("main").getByRole("link");
  await expect(links).toHaveCount(1);
  await expect(links).toHaveText("Team log in");
  await expect(links).toHaveAttribute("href", "/login");
  await expect(page.getByLabel("Enter your email to get early access when it opens.")).toBeVisible();
  await expect(page.getByText("We will only email you about access to Anisotropy.")).toBeVisible();
  // The field no person fills is out of sight and out of the keyboard's order.
  await expect(page.locator("#early-company")).toHaveAttribute("tabindex", "-1");
  await expect(page.locator(".early-trap")).toHaveAttribute("aria-hidden", "true");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("an address is sent to the list's path and the page says what it was told", async ({ page }) => {
  const sent: unknown[] = [];
  let answer = { status: 400, detail: "That does not look like an email address. Check it and try again." };
  await page.route("**/early-access/join", async (route) => {
    sent.push(route.request().postDataJSON());
    await route.fulfill({ status: answer.status, contentType: "application/json", body: JSON.stringify({ detail: answer.detail }) });
  });
  await page.goto("/early-access");
  const field = page.getByLabel("Enter your email to get early access when it opens.");
  await field.fill("ada@");
  await page.getByRole("button", { name: "Request early access" }).click();
  await expect(page.locator("#early-error")).toHaveText(answer.detail);
  await expect(field).toHaveValue("ada@"); // what was typed is kept
  answer = { status: 200, detail: "Thanks. We will email you when early access opens." };
  await field.fill("ada@example.com");
  await field.press("Enter");
  await expect(page.getByRole("status")).toHaveText(answer.detail);
  await expect(page.locator(".early-form")).toHaveCount(0);
  expect(sent).toEqual([{ email: "ada@", company: "" }, { email: "ada@example.com", company: "" }]);
});

test("a path that does not answer is said in words, and the form stays", async ({ page }) => {
  await page.route("**/early-access/join", (route) => route.abort());
  await page.goto("/early-access");
  await page.getByLabel("Enter your email to get early access when it opens.").fill("ada@example.com");
  await page.getByRole("button", { name: "Request early access" }).click();
  await expect(page.locator("#early-error")).toHaveText("We could not take your email just now. Try again in a minute.");
  await expect(page.locator(".early-form")).toHaveCount(1);
});

test("the team's address passes on to the workspace", async ({ page }) => {
  await page.goto("/login");
  await expect(page).toHaveURL(/\/workspace\/?$/);
});
