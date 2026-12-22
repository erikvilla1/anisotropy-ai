"use client";

import { useEffect } from "react";
import { SEEN_KEY } from "@/lib/site-opening";

/** The page's opening (ADR-0228 amendment 9, after the reference the lead gave on 2026-12-22): the window is black, a
 * line grows out from its middle in the colours of an analysis's scale while a count runs to a hundred under the logo's
 * triangle, and then the black parts along that line, up and down, and the first window is there. The stylesheet draws
 * all of it (app/site.css), so it plays the same on a page whose script never comes; this only remembers that it has
 * played. It plays once in a tab: a visitor who comes back to the page, or reloads it, gets the page at once
 * (app/layout.tsx marks such a tab before the page is drawn). A picture only, hidden from assistive technology; a visitor
 * who asks for reduced motion gets none of it. */
export function Loader() {
  useEffect(() => {
    try {
      window.sessionStorage.setItem(SEEN_KEY, "1");
    } catch {
      // a browser that keeps nothing plays the opening each time
    }
  }, []);
  return (
    <div className="an-loader" aria-hidden="true">
      <span className="an-loader-mark" />
      <span className="an-loader-count" />
    </div>
  );
}
