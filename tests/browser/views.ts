import { expect, type Page } from "@playwright/test";

/** The work a message or the list on the left opened: its page, by its path under the workspace, as the conversation about it
 * (ADR-0124 amendment 4), then its model by the button an engineer presses. */
export async function openedInChat(page: Page, path: string) {
  await expect(page).toHaveURL(new RegExp(`/workspace/${path}/?\\?view=chat(&[^&]*)*$`), { timeout: 15_000 });
  await expect(page.getByTestId("workspace-shell")).toHaveAttribute("data-view", "chat");
  await page.getByTestId(path === "part" ? "view-both" : path.startsWith("cad") ? "view-cad" : "view-fea").click();
  await expect(page.getByTestId("workspace-shell")).toHaveAttribute("data-view", "model");
}
