"use client";

import { useLayoutEffect } from "react";

/** The page's one motion rule (ADR-0228): an element marked `data-reveal` rises in once, when it first comes into the window
 * (app/site.css draws the move; `--i` on the element staggers it after its neighbours). `an-js` on the document's root is
 * what arms the rule. A script in the page's head sets it before the page is first drawn (app/layout.tsx), so that nothing
 * is drawn and then taken away to be brought in; this takes the mark over (`data-an-live`), or sets it when the page came
 * in by a link. A page without a script hides nothing, and one whose script never arrives shows everything after a wait.
 * Renders nothing. */
export function SiteMotion() {
  // A layout effect, so the rule is armed before the page is first measured and drawn. Armed after that (a passive effect),
  // every element under the page's root had its style worked out a second time, and whatever next read the page's layout
  // paid for it: about a third of the main thread's time when the page comes in by a link (Chromium's trace, 2026-12-12).
  useLayoutEffect(() => {
    const page = document.querySelector<HTMLElement>(".an-site");
    if (!page) return;
    const root = document.documentElement;
    const marked = Array.from(page.querySelectorAll<HTMLElement>("[data-reveal]"));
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
    // Armed here and not by the head's script, the page may already stand drawn (the script's wait ran out first). What
    // is hidden now goes at once, not by its own slow move out, which would draw it fading over what stands in its place.
    if (!root.classList.contains("an-js")) {
      root.classList.add("an-arming");
      requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove("an-arming")));
    }
    root.classList.add("an-js");
    root.dataset.anLive = "";
    for (const element of marked) watch.observe(element);
    // The mark stays on the root for the life of the document: nothing but this page has anything it hides, and a page
    // that comes back by a link is then armed before it is drawn.
    return () => watch.disconnect();
  }, []);
  return null;
}
