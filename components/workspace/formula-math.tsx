"use client";

import { useMemo } from "react";
import katex from "katex";
// KaTeX and its stylesheet load with this component alone, which the chat brings in only when a formula is shown (ADR-0103).
import "katex/dist/katex.min.css";

/** One formula typeset, on a line of its own or in a line of words; one the typesetter cannot read is shown as it was written, never dropped. */
export function FormulaMath({ latex, inline = false }: { latex: string; inline?: boolean }) {
  const html = useMemo(() => katex.renderToString(inline ? latex : latex.replaceAll("\\frac", "\\dfrac"),
    { displayMode: false, output: "htmlAndMathml", throwOnError: false, strict: "ignore", trust: false }), [latex, inline]);
  return inline ? <span dangerouslySetInnerHTML={{ __html: html }} /> : <div className="ac-formula" dangerouslySetInnerHTML={{ __html: html }} />;
}
