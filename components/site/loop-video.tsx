"use client";

import { useEffect, useRef, useState } from "react";
import type { Render } from "@/lib/site-media";

/** A render as the page shows it (ADR-0228): its still, and over it the silent loop when there is one. The loop is fetched
 * and played only while it is in the window and `play` holds, and never for a visitor who asks for reduced motion, who
 * keeps the still: the loop's first frame is that still, so starting and stopping it moves nothing. */
export function LoopVideo({ render, play = true }: { render: Render; play?: boolean }) {
  const ref = useRef<HTMLVideoElement>(null);
  const [inView, setInView] = useState(false);

  useEffect(() => {
    const video = ref.current;
    if (!video) return;
    const watch = new IntersectionObserver(([entry]) => setInView(entry.isIntersecting), { rootMargin: "20% 0px" });
    watch.observe(video);
    return () => watch.disconnect();
  }, []);

  useEffect(() => {
    const video = ref.current;
    if (!video) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (play && inView && !still) void video.play().catch(() => {});
    else video.pause();
  }, [play, inView]);

  if (!render.video) return <img src={render.src} width={render.width} height={render.height} alt={render.alt} loading="lazy" decoding="async" />;
  return <video ref={ref} src={render.video} poster={render.src} width={render.width} height={render.height} muted loop playsInline preload="none" aria-label={render.alt} />;
}
