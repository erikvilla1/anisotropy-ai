"use client";

import { useEffect, useRef } from "react";

/** Brings the engineer's newest message to the top of the talk, and keeps it there while its answer comes, until they scroll away.
 * `asked` counts their messages, `said` changes with every part of an answer. Give the ref to the newest message. */
export function useNewest(asked: number, said: string): React.RefObject<HTMLDivElement | null> {
  const newest = useRef<HTMLDivElement>(null);
  const moved = useRef({ asked: 0, away: false }); // whether they scrolled since that message
  useEffect(() => {
    const el = newest.current;
    if (!asked || !el) return;
    let talk = el.parentElement;
    while (talk && !/auto|scroll/.test(getComputedStyle(talk).overflowY)) talk = talk.parentElement;
    if (moved.current.asked !== asked) moved.current = { asked, away: false };
    if (!talk || moved.current.away) return;
    el.scrollIntoView({ block: "start", behavior: "auto" });
    const away = () => { moved.current.away = true; }, by = ["wheel", "touchmove", "pointerdown"] as const, box = talk;
    by.forEach((name) => box.addEventListener(name, away, { passive: true }));
    return () => by.forEach((name) => box.removeEventListener(name, away));
  }, [asked, said]);
  return newest;
}
