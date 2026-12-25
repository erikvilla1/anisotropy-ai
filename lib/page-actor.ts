/** Who the page says asks, in the header every request to the API carries (`X-Anisotropy-Actor`, ADR-0026), and how a tab says that it is
 * our own testing (ADR-0138 amendment 8): opened with `?testing=on`, a tab asks as `test` until it is closed or opened with
 * `?testing=off`. The site then asks the model for it with the testing key, whose monthly limit is its own, and answers exactly as it
 * answers a customer. It shows nothing on the page; `<html data-testing="on">` tells whoever runs an exam that the tab is marked. */

export type TabStore = Pick<Storage, "getItem" | "setItem" | "removeItem">;

const KEY = "anisotropy-testing";

/** Whether this tab is a test's: its address says so, or an earlier address of the tab did. */
export function testingTab(search: string, tab: TabStore | null): boolean {
  const asked = new URLSearchParams(search).get("testing");
  try {
    if (asked === "on") tab?.setItem(KEY, "on");
    else if (asked === "off") tab?.removeItem(KEY);
    return asked === "on" || (asked !== "off" && tab?.getItem(KEY) === "on");
  } catch {
    return asked === "on"; // storage blocked: this address alone
  }
}

function tabStore(): TabStore | null {
  try { return window.sessionStorage; } catch { return null; }
}

/** Read once, as the page loads: a link followed inside the site keeps it, and a reload reads it from the tab. */
const TESTING = typeof window !== "undefined" && typeof document !== "undefined" && testingTab(window.location?.search ?? "", tabStore());
if (TESTING) document.documentElement.dataset.testing = "on";

/** The name a page's requests carry: the page's own, or `test` in a tab of our testing. */
export const actorOf = (page: string, testing: boolean = TESTING): string => (testing ? "test" : page);
