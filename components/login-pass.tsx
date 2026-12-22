"use client";

import { useEffect } from "react";

/** Passes a signed-in browser on from /login to the workspace (ADR-0228: the site is public, so the sign-in is only the
 * team's way to the internal software; under ADR-0145 amendment 13 it passed on to the home page). Renders nothing. */
export function LoginPass() {
  useEffect(() => {
    window.location.replace("/workspace");
  }, []);
  return null;
}
