"use client";

import { useLayoutEffect } from "react";

/** The page's one motion rule (ADR-0228): an element marked `data-reveal` rises in once, when it first comes into the window
 * (app/site.css draws the move; `--i` on the element staggers it after its neighbours). Until this runs nothing is hidden, so
 * a page without a script, or one whose script failed, shows everything; `an-js` on the page's root is what arms the rule.
 * Renders nothing. */
export function SiteMotion() {
  // A layout effect, so the rule is armed before the page is first measured and drawn. Armed after that (a passive effect),
  // every element under the page's root had its style worked out a second time, and whatever next read the page's layout
  // paid for it: about a third of the main thread's time when the page comes in by a link (Chromium's trace, 2026-12-12).
  useLayoutEffect(() => {
    const root = document.querySelector<HTMLElement>(".an-site");
    if (!root) return;
    const marked = Array.from(root.querySelectorAll<HTMLElement>("[data-reveal]"));
    // What is already in the window when the page opens is shown without a move later than the hero's own.
    const watch = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          (entry.target as HTMLElement).dataset.in = "";
          watch.unobserve(entry.target);
        }
      },
      { rootMargin: "0px 0px -12% 0px", threshold: 0.08 },
    );
    root.classList.add("an-js");
    for (const element of marked) watch.observe(element);
    return () => {
      watch.disconnect();
      root.classList.remove("an-js");
    };
  }, []);
  return null;
}
