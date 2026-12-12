"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

/** Passes the browser on to a place on the home page, for an address that used to be a page of its own. Renders nothing. */
export function PassToSection({ href }: { href: string }) {
  const router = useRouter();
  useEffect(() => {
    router.replace(href);
  }, [router, href]);
  return null;
}
