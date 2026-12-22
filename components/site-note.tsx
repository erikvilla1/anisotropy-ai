"use client";

import { usePathname } from "next/navigation";
import { isAppPath, isBarePath, isPublicPath } from "@/lib/site-nav";

/** What the work-in-progress site says of itself on every page but the home page, the workspace and the pages that stand
 * alone (ADR-0077 amendment 81): "All content and values displayed to be changed", the home hero's second line
 * (amendment 80), as a small chip at the page's top, in the white space under the header's bar (amendment 82; in the
 * window's bottom left corner under amendment 81). It is out of the flow, so no page's layout changes, and it takes no
 * press. The home page says it under its hero's placeholder line instead (app/page.tsx). */
export function SiteNote() {
  const pathname = usePathname();
  if (isPublicPath(pathname) || pathname.startsWith("/contact") || isAppPath(pathname) || isBarePath(pathname) || pathname.startsWith("/workspace")) return null;
  return <p className="site-note">All content and values displayed to be changed</p>;
}
