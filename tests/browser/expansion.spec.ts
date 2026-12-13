import { test, expect } from "@playwright/test";
import { hydrated } from "./hydrated";
import { pageErrors } from "./page-errors";

test("a negative load stays negative so the setup check can refuse it (ADR-0003)", async ({ page }) => {
  await page.goto("/workspace/fea?for=coupon");
  await hydrated(page.getByRole("textbox", { name: "Message the coupon assistant" }));
  await page.getByRole("textbox", { name: "Message the coupon assistant" }).fill("Unnotched tension, apply -20 kN");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.locator(".chat-understood").last()).toContainText("-20000 N force");
  await expect(page.locator("#studio-control")).toHaveValue("force"); // on the tree's Loads tab (ADR-0111), where the strip above the model said it
  await expect(page.locator("#studio-value")).toHaveValue("-20000");
});

test("material filters, empty state, references and scope handoff", async ({
  page,
}) => {
  await page.goto("/library");
  await page
    .getByRole("textbox", { name: "Search materials" })
    .fill("unobtainium");
  await expect(
    page.getByRole("heading", { name: "No material records match." }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Reset filters" }).click();
  await page
    .getByLabel("Filter material family")
    .selectOption("Sandwich cores");
  await expect(
    page.getByRole("heading", { name: "Nomex · HRH10-1/8-1.8", exact: true }),
  ).toBeVisible();
  await page.getByLabel("Filter material family").selectOption("All families");
  await page.getByRole("tab", { name: "Physics & references" }).click();
  await expect(
    page.getByRole("heading", {
      name: "Classical Laminate Theory",
      exact: true,
    }),
  ).toBeVisible();
  await page.getByRole("tab", { name: "Materials", exact: true }).click();
  await page
    .getByRole("button", { name: "7781 / E-765", exact: false })
    .click();
  await expect(page).toHaveURL(/[?&]material=7781-e765/); // the address names the selected material
  // Not a material the coupon workspace can analyse, so the library offers no link that would drop it.
  await expect(page.getByRole("link", { name: /Analyse in Workspace/ })).toHaveCount(0);
  await page.goto("/library?material=im7-8552");
  await expect(page.getByRole("heading", { name: "IM7 / 8552", exact: true })).toBeVisible();
  await page.getByRole("link", { name: /Analyse in Workspace/ }).click();
  await expect(page).toHaveURL(/\/workspace\/fea\/?$/);
  // the assistant names the material it was handed; the strip above the model that said it is gone (ADR-0111), as workspace.spec.ts reads it
  await expect(page.getByTestId("ws-assistant")).toContainText("IM7 / 8552");
});

test("the pages the site had before are gone: their addresses get the 404 page, and no link on the site leads to one (ADR-0228)", async ({ page }) => {
  for (const address of ["/about", "/industries", "/services", "/services/finite-element-modeling"]) {
    const answer = await page.goto(address);
    expect(answer?.status(), address).toBe(404);
    await expect(page.locator("main#main h1"), address).toHaveText("Page not found");
  }
  for (const address of ["/", "/library", "/no-such-page"]) {
    await page.goto(address);
    await expect(page.locator("a[href^='/about'], a[href^='/industries'], a[href^='/services'], a[href='/contact']"), address).toHaveCount(0);
  }
});

test("a page kept from before is white under the header's bar, which is the logo's grey, and its footer is the logo's ink (ADR-0077 amendment 69, ADR-0228 amendment 1)", async ({ page }) => {
  for (const address of ["/library", "/data", "/no-such-page"]) {
    await page.goto(address);
    await expect(page.locator(".an-header.is-plain"), address).toHaveCSS("background-color", "rgb(209, 213, 219)");
    await expect(page.locator(".an-footer"), address).toHaveCSS("background-color", "rgb(15, 17, 21)");
    await expect(page.locator("main"), address).toHaveCSS("background-color", "rgb(255, 255, 255)");
    await expect(page.locator("main h1").first(), address).toHaveCSS("color", "rgb(17, 17, 17)");
    // The bar keeps its room: the page's first line starts under it, not behind it.
    const clear = await page.evaluate(() => document.querySelector("main")!.getBoundingClientRect().top >= document.querySelector(".an-header")!.getBoundingClientRect().bottom - 1);
    expect(clear, address).toBe(true);
  }
});

test("expanded pages fit phones and tablets with local-only visual assets", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  for (const width of [390, 768]) {
    await page.setViewportSize({ width, height: 844 });
    for (const path of [
      "/",
      "/library",
      "/workspace",
      "/workspace/fea",
      "/data",
    ]) {
      await page.goto(path);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBeTruthy();
      // No empty picture slot reaches a visitor (components/media-slot.tsx draws nothing without a file).
      await expect(page.locator(".media-slot-placeholder")).toHaveCount(0);
      await expect(page.locator("main")).not.toContainText(/IMAGE SLOT|CLIP SLOT/);
      await page.screenshot({
        path: `.preview/${path.slice(1)}-${width}.png`,
        fullPage: true,
      });
    }
  }
  expect(errors).toEqual([]);
});
