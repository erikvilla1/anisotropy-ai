"use client";

import { useEffect } from "react";

/** Passes a signed-in browser on from /login to the workspace (ADR-0145). Renders nothing. */
export function LoginPass() {
  useEffect(() => {
    window.location.replace("/workspace");
  }, []);
  return null;
}
