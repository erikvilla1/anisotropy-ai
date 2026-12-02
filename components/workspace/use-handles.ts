"use client";

import { useRef, useState } from "react";
import { moved, type Handle } from "@/lib/cad-drag";
import type { HandleProps } from "@/components/studio/drag-handles";

/** A part's drag handles on its CAD page (ADR-0155 and its amendment 1): which dot is dragged and to what size, the handles with that dot
 * where it was dragged to, and on release the size sent by `send` as one typed change, which answers what refused it, or null. Nothing is
 * sent while a dot moves; a dot let go where it was taken sends nothing. */
export function useHandles(list: Handle[], busy: boolean, send: (handle: Handle, value: number) => Promise<string | null>):
  { props: HandleProps | null; dragged: Handle | null; said: string | null } {
  const [drag, setDrag] = useState<{ key: string; value: number } | null>(null);
  const [said, setSaid] = useState<string | null>(null);
  const releasing = useRef(false);
  const shown = drag ? list.map((h) => (h.key === drag.key ? moved(h, drag.value) : h)) : list;
  const dragged = drag ? shown.find((h) => h.key === drag.key) ?? null : null;
  const release = async (key: string, value: number) => {
    const from = list.find((h) => h.key === key);
    if (releasing.current) return;
    if (!from || value === from.value) { setDrag(null); return; }
    releasing.current = true;
    try {
      setSaid(await send(from, value));
    } finally {
      releasing.current = false;
      setDrag(null);
    }
  };
  const props: HandleProps | null = list.length ? {
    list: shown, dragging: dragged?.key ?? null, disabled: busy,
    onMove: (key, value) => { setSaid(null); setDrag({ key, value }); },
    onRelease: (key, value) => void release(key, value),
    onCancel: () => { if (!releasing.current) setDrag(null); },
  } : null;
  return { props, dragged, said };
}
