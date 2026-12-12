"use client";

import { useEffect, useRef, useState } from "react";

/** Whether an element is in the window, for a figure that draws itself in when it is first seen (`once`) or that should only
 * animate while it is seen. */
export function useInView<T extends Element>(options: { once?: boolean; margin?: string } = {}) {
  const ref = useRef<T>(null);
  const [inView, setInView] = useState(false);
  const { once = false, margin = "0px 0px -15% 0px" } = options;
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const watch = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setInView(true);
          if (once) watch.disconnect();
        } else if (!once) setInView(false);
      },
      { rootMargin: margin, threshold: 0.15 },
    );
    watch.observe(element);
    return () => watch.disconnect();
  }, [once, margin]);
  return [ref, inView] as const;
}
