"use client";

import { useEffect } from "react";

/** Passes a visitor on from /early-access to the home page (ADR-0228). While the hosted site's old redirect rule is still
 * on, a request for "/" from a visitor who is not signed in is answered with a redirect back here; going there would go
 * round in a circle. So the page asks first, without following redirects. A plain answer from "/" itself moves the browser
 * there, keeping the place on the page the visitor asked for. Any other answer leaves the visitor on this page, which is
 * the same page, and only the address shown is set to the site's own: a reload or a shared link then asks for "/" and
 * is sent back here by the same rule. Renders nothing. */
export function PassToHome() {
  useEffect(() => {
    let gone = false;
    const showHome = () => {
      if (!gone && window.location.pathname !== "/") window.history.replaceState(null, "", `/${window.location.hash}`);
    };
    fetch("/", { method: "HEAD", redirect: "manual", cache: "no-store" })
      .then((answer) => {
        if (gone) return;
        if (answer.ok) window.location.replace(`/${window.location.hash}`);
        else showHome();
      })
      .catch(showHome);
    return () => {
      gone = true;
    };
  }, []);
  return null;
}
