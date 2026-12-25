"use client";

import { useMemo } from "react";
import katex from "katex";
// KaTeX and its stylesheet load with this component alone, which the chat brings in only when a formula is shown (ADR-0103).
import "katex/dist/katex.min.css";

const typeset = (latex: string) => katex.renderToString(latex, { displayMode: false, output: "htmlAndMathml", throwOnError: false, strict: "ignore", trust: false });

/** One formula typeset, on a line of its own or in a line of words; one the typesetter cannot read is shown as it was written, never dropped.
 * Several equations on one line are set one by one, so a narrow page breaks between two of them and not inside one. */
export function FormulaMath({ latex, inline = false }: { latex: string; inline?: boolean }) {
  const html = useMemo(() => (inline ? [typeset(latex)] : latex.replaceAll("\\frac", "\\dfrac").split(/(?<=,) \\qquad /).map(typeset)), [latex, inline]);
  return inline ? <span dangerouslySetInnerHTML={{ __html: html[0] }} /> : <div className="ac-formula">{html.map((one, k) => <span key={k} dangerouslySetInnerHTML={{ __html: one }} />)}</div>;
}
