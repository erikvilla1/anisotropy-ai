"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { useModelGround } from "@/components/studio/use-model-ground";
import type { ModelGround } from "@/lib/model-ground";

/** The tools over the model at its top left (ADR-0227 amendment 2): groups of short buttons, each group one choice, as the mockup the
 * founder chose for the chat-first workspace draws them. */
export function StageTools({ children, testId }: { children: ReactNode; testId?: string }) {
  return <div className="st-tools" data-testid={testId}>{children}</div>;
}

/** One choice of several: the one shown is lit. `title` is what a short label stands for. */
export function ToolGroup<T extends string>({ label, items, value, onPick, testId }: {
  label: string; items: { id: T; label: string; title?: string; disabled?: boolean; testId?: string }[]; value: T | null; onPick: (id: T) => void; testId?: string;
}) {
  return (
    <div className="st-group" role="group" aria-label={label} data-testid={testId}>
      {items.map((item) => (
        <button key={item.id} type="button" aria-pressed={item.id === value} title={item.title} disabled={item.disabled} data-pick={item.id} data-testid={item.testId} onClick={() => onPick(item.id)}>{item.label}</button>
      ))}
    </div>
  );
}

/** Things each shown or not, in one group. */
export function ToolToggles({ label, items }: { label: string; items: { id: string; label: string; on: boolean; onToggle: () => void; title?: string; testId?: string }[] }) {
  return (
    <div className="st-group" role="group" aria-label={label}>
      {items.map((item) => <button key={item.id} type="button" aria-pressed={item.on} title={item.title} data-testid={item.testId} onClick={item.onToggle}>{item.label}</button>)}
    </div>
  );
}

/** One line of a menu over the model. `on` is whether it is the choice made, or the thing shown. */
export type MenuItem = { id: string; label: string; on?: boolean; onPick: () => void; title?: string; disabled?: boolean; testId?: string };
/** Lines that belong together: one choice of several, or, with `many`, things each shown or not. */
export type MenuGroup = { label?: string; many?: boolean; items: MenuItem[] };

/** A button over the model that opens a short list (ADR-0227 amendment 4): at most four of them, and More, hold what a page's rows of
 * buttons held. A choice closes the list; a thing shown or not leaves it open. The arrow keys, Home and End move through the lines, Esc and a
 * press anywhere else close it, and Esc puts the keyboard back on the button. A line that cannot be picked stays in it, with why in
 * `title`, said under it. `children` stand under the lines, for what is not a line: a list of parts, a slider. */
export function StageMenu({ label, name, groups, children, testId, end = false }: {
  /** what the button says: what the menu is of, or the choice made in it */
  label: ReactNode; /** what the menu is of, where the button says the choice */ name?: string; groups: (MenuGroup | null)[]; children?: ReactNode; testId?: string;
  /** opens towards the left, for the last button of a row */ end?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null), list = useRef<HTMLDivElement>(null), button = useRef<HTMLButtonElement>(null);
  const id = useId();
  useEffect(() => {
    if (!open) return;
    const away = (event: PointerEvent) => { if (!box.current?.contains(event.target as Node)) setOpen(false); };
    const key = (event: globalThis.KeyboardEvent) => { if (event.key === "Escape") { event.preventDefault(); setOpen(false); button.current?.focus(); } }; // before the page's own Esc
    document.addEventListener("pointerdown", away); document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", away); document.removeEventListener("keydown", key); };
  }, [open]);
  const lines = () => [...(list.current?.querySelectorAll<HTMLButtonElement>("[role^=menuitem]") ?? [])];
  const opened = () => { setOpen(true); window.requestAnimationFrame(() => { const all = lines(); (all.find((el) => el.getAttribute("aria-checked") === "true") ?? all[0])?.focus(); }); };
  const move = (event: KeyboardEvent) => {
    const all = lines(), at = all.indexOf(document.activeElement as HTMLButtonElement);
    const to = event.key === "ArrowDown" ? (at + 1) % all.length : event.key === "ArrowUp" ? (at - 1 + all.length) % all.length : event.key === "Home" ? 0 : event.key === "End" ? all.length - 1 : -1;
    if (to < 0 || at < 0) return;
    event.preventDefault(); all[to].focus();
  };
  return (
    <div className="st-menu" ref={box} data-end={end || undefined} onBlur={(e) => { if (open && e.relatedTarget && !e.currentTarget.contains(e.relatedTarget as Node)) setOpen(false); }}>
      <button ref={button} type="button" className="st-menu-button" aria-haspopup="menu" aria-expanded={open} aria-controls={open ? id : undefined} aria-label={name && typeof label === "string" ? `${name}: ${label}` : undefined}
        data-testid={testId} onClick={() => setOpen((o) => !o)} onKeyDown={(e) => { if (!open && (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ")) { e.preventDefault(); opened(); } else if (open && e.key === "ArrowDown") { e.preventDefault(); opened(); } }}>
        {label}<span aria-hidden="true" /></button>
      {open ? (
        <div className="st-menu-list" id={id} ref={list}>
          <div role="menu" aria-label={name ?? (typeof label === "string" ? label : undefined)} onKeyDown={move}>
            {groups.filter((g): g is MenuGroup => !!g && g.items.length > 0).map((g, k) => (
              <div key={k} role="group" aria-label={g.label} className="st-menu-group">
                {g.items.map((item) => (
                  <button key={item.id} type="button" tabIndex={-1} role={g.many ? "menuitemcheckbox" : item.on === undefined ? "menuitem" : "menuitemradio"} aria-checked={item.on} aria-disabled={item.disabled || undefined}
                    title={item.title} data-pick={item.id} data-testid={item.testId}
                    onClick={() => { if (item.disabled) return; item.onPick(); if (!g.many) { setOpen(false); button.current?.focus(); } }}>
                    <span>{item.label}</span>{item.disabled && item.title ? <small>{item.title}</small> : null}</button>
                ))}
              </div>
            ))}
          </div>
          {children ? <div className="st-menu-more">{children}</div> : null}
        </div>
      ) : null}
    </div>
  );
}

/** A button over the model that turns one thing on or off by itself, as Pull apart does. */
export function StageToggle({ on, onToggle, children, title, testId }: { on: boolean; onToggle: () => void; children: ReactNode; title?: string; testId?: string }) {
  return <button type="button" className="st-menu-button st-toggle" aria-pressed={on} onClick={onToggle} title={title} data-testid={testId}>{children}</button>;
}

/** The ground the models stand on, light or dark, as the lines of a menu: the same choice over every model (ADR-0063 amendment 6). */
export const groundGroup = (ground: ModelGround, onPick: (ground: ModelGround) => void): MenuGroup => ({ label: "Background", items: (["light", "dark"] as const).map((id) => ({
  id: `ground-${id}`, label: id === "light" ? "Light background" : "Dark background", on: ground === id, onPick: () => onPick(id), testId: `model-ground-${id}` })) });

/** Where a model is looked at from, `n` counting the times it was asked, so the same choice frames the model again. */
export type Look<View extends string = "home" | "top"> = { view: View; n: number };

/** The names of the views, the same over every model. */
export const VIEW_WORDS = { home: "Isometric", section: "Front", top: "Top", peak: "Close-up on the peak" } as const;

/** The View button: where the model is looked at from, and the ground it stands on. */
export function ViewButton<View extends string>({ views, onLook, testId = "menu-view", names }: { views: readonly View[]; onLook: (view: View) => void; testId?: string; /** the views named otherwise here, and their marks for a test */ names?: Partial<Record<View, { label?: string; title?: string; testId?: string }>> }) {
  const [ground, setGround] = useModelGround();
  return <StageMenu label="View" testId={testId} groups={[{ items: views.map((id) => ({ id, label: names?.[id]?.label ?? VIEW_WORDS[id as keyof typeof VIEW_WORDS] ?? id, title: names?.[id]?.title, testId: names?.[id]?.testId, onPick: () => onLook(id) })) }, groundGroup(ground, setGround)]} />;
}

/** The View button of a drawing that is only looked at: from its corner, or straight from above. */
export function LookFrom({ setLook }: { setLook: (next: (look: Look) => Look) => void }) {
  return <ViewButton views={["home", "top"] as const} onLook={(view) => setLook((l) => ({ view, n: l.n + 1 }))} names={{ home: { title: "The whole part" }, top: { title: "Straight from above" } }} />;
}

/** The sliders at the foot of the model's area: where it is cut, how far its parts are pulled apart, a size of it. */
export const StageSliders = ({ children }: { children: ReactNode }) => <div className="st-sliders">{children}</div>;
/** One slider over the model: what it moves, and where it stands in words. */
export function StageSlider({ label, value, min, max, step, said, onMove, testId }: { label: string; value: number; min: number; max: number; step: number; said: string; onMove: (value: number) => void; testId?: string }) {
  return (
    <label><span>{label}</span>
      <input className="st-range" type="range" min={min} max={max} step={step} value={value} aria-valuetext={said} onChange={(e) => onMove(Number(e.target.value))} data-testid={testId} />
      <output data-testid={testId ? `${testId}-said` : undefined}>{said}</output></label>
  );
}

/** How the model is moved, at the foot of its area. */
export const StageHint = ({ children = "Drag to turn, scroll to zoom" }: { children?: ReactNode }) => <p className="st-hint">{children}</p>;
