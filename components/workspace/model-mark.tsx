"use client";

import { createContext, useCallback, useContext, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";

/** One selection shared by the chat and the 3D model of a wing or a repair (results plan, slice 5; ADR-0159). An answer that points at a
 * part puts its mark here and the model shows it: the part picked, its numbers, the case's shape for a wing; `n` counts the marks, so the
 * same one can be shown again ("Show me on the model"). A part picked on the model and asked about becomes the chat's subject: the chat
 * answers with its numbers and reads the questions after it ("its margin", "the stress here") as about it, until it is cleared.
 *
 * `picked` is the one place the page points at (ADR-0227 amendment 4): the model, the graph, the plies' list, the answer's rows and the
 * chat's marks all write it and all show it. `hover` is the place the pointer is on, kept outside React's state so that a move of the
 * pointer draws again only what shows it. */
export type ModelMarks<M, S, P = unknown> = {
  shown: { mark: M; n: number } | null;
  show(mark: M): void;
  subject: S | null;
  setSubject(subject: S | null): void;
  /** a part asked about from the model: the chat answers it once for each `n` */
  asked: { subject: S; n: number } | null;
  ask(subject: S): void;
  picked: PickedPlace<P> | null;
  pick(place: PickedPlace<P> | null): void;
  hover: HoverStore<P>;
};

/** A part picked and, where it was clicked on the model, the point on it and the pointer in the window. */
export type PickedPlace<P> = { part: P; at?: readonly [number, number, number] | null; pointer?: { x: number; y: number } | null };
/** What the pointer is on; `at` where it is on the model, when that is not the part's own place. */
export type HoverPlace<P> = { part: P; at?: readonly [number, number, number] | null };
export type HoverStore<P> = { get(): HoverPlace<P> | null; set(place: HoverPlace<P> | null): void; subscribe(told: () => void): () => void };

export function hoverStore<P>(): HoverStore<P> {
  let now: HoverPlace<P> | null = null;
  const told = new Set<() => void>();
  return {
    get: () => now,
    set: (place) => { if (place === now) return; now = place; told.forEach((tell) => tell()); },
    subscribe: (tell) => { told.add(tell); return () => { told.delete(tell); }; },
  };
}

/** What the pointer is on, read through `read` so that a component draws again only when its own part of it changes. */
export function useHover<P, T>(store: HoverStore<P>, read: (place: HoverPlace<P> | null) => T): T {
  const get = () => read(store.get());
  return useSyncExternalStore(store.subscribe, get, get);
}

const MarksContext = createContext<ModelMarks<unknown, unknown> | null>(null);

const NONE: ModelMarks<unknown, unknown> = { shown: null, show() {}, subject: null, setSubject() {}, asked: null, ask() {}, picked: null, pick() {}, hover: hoverStore() };

export function ModelMarksProvider({ children }: { children: ReactNode }) {
  const [shown, setShown] = useState<{ mark: unknown; n: number } | null>(null);
  const [subject, setSubject] = useState<unknown>(null);
  const [asked, setAsked] = useState<{ subject: unknown; n: number } | null>(null);
  const [picked, pick] = useState<PickedPlace<unknown> | null>(null);
  const [hover] = useState(() => hoverStore<unknown>());
  const show = useCallback((mark: unknown) => setShown((now) => ({ mark, n: (now?.n ?? 0) + 1 })), []);
  const ask = useCallback((picked: unknown) => {
    setSubject(picked);
    setAsked((now) => ({ subject: picked, n: (now?.n ?? 0) + 1 }));
  }, []);
  const value = useMemo(() => ({ shown, show, subject, setSubject, asked, ask, picked, pick, hover }), [shown, show, subject, asked, ask, picked, hover]);
  return <MarksContext.Provider value={value}>{children}</MarksContext.Provider>;
}

/** The selection the chat and the model share, typed for the wing's or the repair's marks; outside a provider, one that marks nothing. */
export function useModelMarks<M, S, P = unknown>(): ModelMarks<M, S, P> {
  return (useContext(MarksContext) ?? NONE) as unknown as ModelMarks<M, S, P>;
}
