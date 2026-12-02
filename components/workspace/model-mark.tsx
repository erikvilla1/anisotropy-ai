"use client";

import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

/** One selection shared by the chat and the 3D model of a wing or a repair (results plan, slice 5; ADR-0159). An answer that points at a
 * part puts its mark here and the model shows it: the part picked, its numbers, the case's shape for a wing; `n` counts the marks, so the
 * same one can be shown again ("Show me on the model"). A part picked on the model and asked about becomes the chat's subject: the chat
 * answers with its numbers and reads the questions after it ("its margin", "the stress here") as about it, until it is cleared. */
export type ModelMarks<M, S> = {
  shown: { mark: M; n: number } | null;
  show(mark: M): void;
  subject: S | null;
  setSubject(subject: S | null): void;
  /** a part asked about from the model: the chat answers it once for each `n` */
  asked: { subject: S; n: number } | null;
  ask(subject: S): void;
};

const MarksContext = createContext<ModelMarks<unknown, unknown> | null>(null);

const NONE: ModelMarks<unknown, unknown> = { shown: null, show() {}, subject: null, setSubject() {}, asked: null, ask() {} };

export function ModelMarksProvider({ children }: { children: ReactNode }) {
  const [shown, setShown] = useState<{ mark: unknown; n: number } | null>(null);
  const [subject, setSubject] = useState<unknown>(null);
  const [asked, setAsked] = useState<{ subject: unknown; n: number } | null>(null);
  const show = useCallback((mark: unknown) => setShown((now) => ({ mark, n: (now?.n ?? 0) + 1 })), []);
  const ask = useCallback((picked: unknown) => {
    setSubject(picked);
    setAsked((now) => ({ subject: picked, n: (now?.n ?? 0) + 1 }));
  }, []);
  const value = useMemo(() => ({ shown, show, subject, setSubject, asked, ask }), [shown, show, subject, asked, ask]);
  return <MarksContext.Provider value={value}>{children}</MarksContext.Provider>;
}

/** The selection the chat and the model share, typed for the wing's or the repair's marks; outside a provider, one that marks nothing. */
export function useModelMarks<M, S>(): ModelMarks<M, S> {
  return (useContext(MarksContext) ?? NONE) as ModelMarks<M, S>;
}
