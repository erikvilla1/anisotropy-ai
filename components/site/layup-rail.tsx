"use client";

import { useEffect, useState } from "react";
import { sections } from "@/lib/site-content";

const plyLabel = (angle: number) => `${angle === 45 ? "+" : angle < 0 ? "−" : ""}${Math.abs(angle)}°`;

/** The layup rail (ADR-0228): the page's eight sections drawn as the eight plies of a laminate, at the window's left edge on
 * a wide screen. Each ply is a short stroke at its angle, and together they read [0/+45/90/−45]s, balanced and symmetric,
 * as a composite engineer would lay a panel up. The ply of the section in the window is lit; a press on a ply goes to its
 * section. It comes in once the hero has been left, so the hero stands alone. */
export function LayupRail() {
  const [current, setCurrent] = useState<string>(sections[0].id);
  const [on, setOn] = useState(false);
  useEffect(() => {
    const found = sections.map((section) => document.getElementById(section.id)).filter((element): element is HTMLElement => element !== null);
    // The section that crosses a line a little above the window's middle is the current one.
    const watch = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) if (entry.isIntersecting) setCurrent(entry.target.id);
      },
      { rootMargin: "-42% 0px -57% 0px" },
    );
    for (const element of found) watch.observe(element);
    const onScroll = () => setOn(window.scrollY > window.innerHeight * 0.55);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      watch.disconnect();
      window.removeEventListener("scroll", onScroll);
    };
  }, []);
  return (
    <nav className="an-rail" aria-label="Sections" data-on={on ? "" : undefined}>
      <span className="an-mono an-rail-code" aria-hidden="true">
        [0/+45/90/−45]s
      </span>
      <ol>
        {sections.map((section) => (
          <li key={section.id}>
            <a href={`#${section.id}`} aria-current={current === section.id ? "true" : undefined} style={{ ["--angle" as string]: section.angle }}>
              <i aria-hidden="true" />
              <span className="an-mono">
                {section.label} · {plyLabel(section.angle)}
              </span>
            </a>
          </li>
        ))}
      </ol>
    </nav>
  );
}
