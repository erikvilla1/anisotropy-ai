import { test, expect } from "@playwright/test";

// The public early-access page (ADR-0145): all a visitor without a sign-in sees of the hosted site. The Worker's path that
// takes the address is answered by the test, since the preview server has no Worker.

test("the early-access page stands alone: the logo, the statement, one email field and the team's way in", async ({ page }) => {
  await page.goto("/early-access");
  await expect(page).toHaveTitle("Early access | Anisotropy");
  await expect(page.locator(".site-header, .site-footer")).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Powering a new era of composite structures development.");
  await expect(page.locator(".early-what")).toHaveText("One engineering platform for composite theory and real test data.");
  // The cohort's line is not on this page (amendment 2).
  await expect(page.locator("main")).not.toContainText(/Basement|Launchpad/i);
  await expect(page.locator(".early-top .brand-name")).toHaveText("Anisotropy");
  // One link, the team's, to the address behind the sign-in; nothing leads into the site, which a visitor cannot open.
  const links = page.locator("main").getByRole("link");
  await expect(links).toHaveCount(1);
  await expect(links).toHaveText("Developer");
  await expect(links).toHaveAttribute("href", "/login");
  await expect(page.getByLabel("Enter your email to get early access when it opens.")).toBeVisible();
  // No line under the field (amendment 14).
  await expect(page.getByText(/We will only email you/)).toHaveCount(0);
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
  // The answer is there at once: it does not wait out the opening again (amendment 14).
  await expect(page.getByRole("status")).toHaveCSS("opacity", "1", { timeout: 1_500 });
  expect(await page.getByRole("status").evaluate((box) => getComputedStyle(box).animationDelay)).toBe("0s");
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

test("the team's address passes on to the home page (ADR-0145 amendment 13)", async ({ page }) => {
  await page.goto("/login");
  await expect(page).toHaveURL(/^https?:\/\/[^/]+\/$/);
  await expect(page.locator("#overview")).toBeVisible();
});

test("the page opens on the mark and the name in the middle, then its words come in, centred, over a quiet static that ends (ADR-0145 amendments 1 and 5)", async ({ page }) => {
  await page.goto("/early-access");
  // The opening is a picture only, and takes no press; while it plays the page's words wait.
  const opening = page.locator(".early-opening");
  await expect(opening).toHaveAttribute("aria-hidden", "true");
  await expect(opening).toHaveCSS("pointer-events", "none");
  await expect(opening.locator(".early-opening-name")).toHaveText("Anisotropy");
  expect(Number(await page.locator("#early-title").evaluate((title) => getComputedStyle(title).opacity))).toBeLessThan(0.5);
  // Then the opening goes and the words stand, in the window's middle.
  await expect(opening).toBeHidden({ timeout: 12_000 });
  await expect(page.locator("#early-title")).toHaveCSS("opacity", "1", { timeout: 12_000 });
  const off = await page.evaluate(() => ["#early-title", ".early-what", ".early-form"].map((selector) => {
    const box = document.querySelector(selector)!.getBoundingClientRect();
    return Math.abs((box.left + box.right) / 2 - window.innerWidth / 2);
  }));
  for (const distance of off) expect(distance).toBeLessThanOrEqual(1);
  // The static is the quiet one alone (amendment 5), and only through the opening: it plays, then the ground is plain
  // black, with nothing shown of the canvas.
  const ground = page.locator("canvas.early-backdrop");
  await expect(ground).toHaveAttribute("data-state", "still", { timeout: 12_000 });
  await expect(ground).toHaveCSS("opacity", "0");
  // No television's switch-off stands between the logo and the words any more (amendment 9).
  await expect(page.locator(".early-off")).toHaveCount(0);
  await expect(page.locator("canvas.early-backdrop")).toHaveAttribute("aria-hidden", "true");
});

test.describe("for a visitor who asks for reduced motion", () => {
  test.use({ reducedMotion: "reduce" });
  test("the early-access page is there at once, without the opening", async ({ page }) => {
    await page.goto("/early-access");
    await expect(page.locator(".early-opening")).toBeHidden();
    await expect(page.locator("#early-title")).toHaveCSS("opacity", "1");
    await expect(page.locator("canvas.early-backdrop")).toHaveCSS("opacity", "0");
  });
});
