"use client";

import { useEffect } from "react";
import { PLAYED_AFTER, SEEN_MARK } from "@/lib/site-opening";

/** The page's opening (ADR-0228 amendment 10, after the reference the lead gave on 2026-12-22, and his recording of its
 * opening the same day: "just make it just like this"): the window is blue, a count runs to a hundred at its foot, two
 * hairlines grow out from beside its middle and the logo's triangle grows in between them, and then the blue opens
 * sideways from the middle onto the first window, whose own triangle is where that one stood. The stylesheet draws all of
 * it (app/site.css), so it plays the same on a page whose script never comes.
 *
 * It plays each time the page is loaded, a refresh included (the lead, 2026-12-22: it did not come back on a refresh, and
 * the reference's does). This only marks the document once the opening and the first window's entrance behind it have
 * played, so a visitor who goes to another of the site's pages and comes back without loading anything again gets the
 * page at once. The mark is not set sooner: under it the first window's words come in without waiting for the opening,
 * and words on their way in would jump to their places. A picture only, hidden from assistive technology; a visitor who
 * asks for reduced motion gets none of it. */
export function Loader() {
  useEffect(() => {
    const played = window.setTimeout(() => document.documentElement.setAttribute(SEEN_MARK, ""), PLAYED_AFTER);
    return () => window.clearTimeout(played);
  }, []);
  return (
    <div className="an-loader" aria-hidden="true">
      <span className="an-loader-mark" />
      <span className="an-loader-count" />
    </div>
  );
}
