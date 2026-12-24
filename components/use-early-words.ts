"use client";

import { useLayoutEffect, type RefObject } from "react";

/** Keeps what was typed in a message box before the page's programs had arrived: the box is in the page's prepared HTML and takes words at
 * once, and React, taking it over with an empty value of its own, emptied it at its next render. Read once, as the box is taken over and
 * before anything is drawn. A last new line is an Enter pressed too early, which sent nothing: the words wait for the next one. */
export function useEarlyWords(box: RefObject<HTMLTextAreaElement | null>, set: (words: string) => void) {
  useLayoutEffect(() => {
    const words = box.current?.value.replace(/\n+$/, "");
    if (words) set(words);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
}
