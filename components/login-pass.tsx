"use client";

import { useEffect } from "react";

/** Passes a signed-in browser on from /login to the home page (ADR-0145 amendment 13; to the workspace until then). Renders
 * nothing. */
export function LoginPass() {
  useEffect(() => {
    window.location.replace("/");
  }, []);
  return null;
}
