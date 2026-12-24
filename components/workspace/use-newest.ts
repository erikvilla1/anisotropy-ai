"use client";

import { useEffect, useRef } from "react";

/** Brings the engineer's newest message to the top of the talk, and keeps it there while its answer comes, until they scroll away.
 * `asked` counts their messages, `said` changes with every part of an answer. Give the ref to the newest message,
 * or, with `block` "end", to the line the talk is to end at. */
export function useNewest(asked: number, said: string, block: "start" | "end" = "start"): React.RefObject<HTMLDivElement | null> {
  const newest = useRef<HTMLDivElement>(null);
  const moved = useRef({ asked: 0, away: false }); // whether they scrolled since that message
  useEffect(() => {
    const el = newest.current;
    if (!asked || !el) return;
    let talk = el.parentElement;
    while (talk && !/auto|scroll/.test(getComputedStyle(talk).overflowY)) talk = talk.parentElement;
    if (moved.current.asked !== asked) moved.current = { asked, away: false };
    if (!talk || moved.current.away) return;
    const show = () => { if (!moved.current.away) el.scrollIntoView({ block, behavior: "auto" }); };
    show();
    // a talk behind another tab of a phone has no height to scroll in: it is brought there once it is opened
    let hidden = !talk.clientHeight;
    const opens = hidden ? new ResizeObserver(() => { if (hidden && box.clientHeight) { hidden = false; show(); } }) : null;
    opens?.observe(talk);
    const away = () => { moved.current.away = true; }, by = ["wheel", "touchmove", "pointerdown"] as const, box = talk;
    by.forEach((name) => box.addEventListener(name, away, { passive: true }));
    return () => { opens?.disconnect(); by.forEach((name) => box.removeEventListener(name, away)); };
  }, [asked, said, block]);
  return newest;
}
