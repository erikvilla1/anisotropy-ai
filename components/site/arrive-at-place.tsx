"use client";

import { useEffect } from "react";

/** Brings the page to the place its address names (`/#team`) when it is loaded, and holds it there while the page settles
 * (ADR-0228). A browser goes to the place once, as the page arrives; what is above it can still change height after that
 * (the fonts coming in, a picture's size), and a browser without scroll anchoring is then left somewhere else. WebKit's run
 * of tests/browser/site.spec.ts on 2026-12-12 ended short of the section this way. So the place is set again when the fonts
 * are in, when everything has loaded, and twice shortly after. The moment the visitor moves the page themselves it is
 * theirs, and nothing is set again. Renders nothing. */
export function ArriveAtPlace() {
  useEffect(() => {
    let id = "";
    try {
      id = decodeURIComponent(window.location.hash.slice(1));
    } catch {
      // an address this browser cannot read names no place
    }
    const place = id ? document.getElementById(id) : null;
    if (!place) return;
    let theirs = false;
    const taken = () => {
      theirs = true;
    };
    const moves = ["wheel", "touchstart", "pointerdown", "keydown"] as const;
    for (const move of moves) window.addEventListener(move, taken, { passive: true });
    const arrive = () => {
      if (theirs) return;
      // under the header, by the same margin the stylesheet gives a link to a place (scroll-padding-top)
      const margin = Number.parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0;
      const off = place.getBoundingClientRect().top - margin;
      if (Math.abs(off) > 1) window.scrollTo({ top: window.scrollY + off, behavior: "instant" });
    };
    arrive();
    void document.fonts?.ready.then(arrive);
    window.addEventListener("load", arrive);
    const timers = [250, 1000].map((wait) => window.setTimeout(arrive, wait));
    return () => {
      for (const move of moves) window.removeEventListener(move, taken);
      window.removeEventListener("load", arrive);
      for (const timer of timers) window.clearTimeout(timer);
      theirs = true;
    };
  }, []);
  return null;
}
