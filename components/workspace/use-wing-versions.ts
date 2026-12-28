"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { afterTurn, saidFor, seenChanged, type SaidChange } from "@/lib/model-versions";
import type { WingDescription } from "@/lib/wing";
import { readWingVersions, wingKey, withWingCheck, withWingCheckResult, withWingVersion, writeWingVersions, type WingVersion } from "@/lib/wing-versions";
import { browserStorage } from "@/components/studio/project-context";

/** A change settles after this long without another: a value typed key by key is one version (as ADR-0113's SETTLE_MS). */
export const WING_SETTLE_VERSION_MS = 1200;

export type WingVersions = {
  list: WingVersion[];
  /** Says who makes the next change and why, before it is made: the assistant and the message it came from. */
  attribute(by: WingVersion["by"], why: string | null): void;
  /** Goes back to a version: its description becomes the wing again, kept as a new version that says so. */
  restore(n: number): void;
  /** A finite element check was started from the wing as it stands, or came back with its headline. */
  checked(job: string, headline?: string | null): void;
};

/** The versions of a wing (ADR-0122), kept in this browser per project: a settled change adds one, a check marks the version it was
 * started from. `active` is false until the page has a wing project to keep (a page opened on nothing keeps nothing until it changes). */
export function useWingVersions(project: string, active: boolean, wing: WingDescription, replace: (wing: WingDescription) => void): WingVersions {
  const [list, setList] = useState<WingVersion[]>([]);
  const loaded = useRef<string | null>(null);
  const next = useRef<SaidChange | null>(null);
  const [turn, setTurn] = useState(0); // one more for every word said, so the page is drawn again with what its caller set in the same turn
  const current = useRef(wing);
  current.current = wing;

  // a wing's versions come back with it; a wing with none starts with the description as it stands
  useEffect(() => {
    if (!active || loaded.current === project) return;
    const kept = readWingVersions(browserStorage(), project);
    loaded.current = project;
    setList(kept.length ? kept : withWingVersion([], current.current, "you", null, new Date().toISOString()));
  }, [project, active]);
  useEffect(() => { if (loaded.current === project && list.length) writeWingVersions(browserStorage(), project, list); }, [list, project]);

  const settle = useCallback(() => {
    // a word on who made the change is for the change made with it: a timer still running from before, the page's opening or a value just
    // typed, can fire before that change is drawn, and leaves the word there (`saidFor`, ADR-0113 amendment 1)
    const now = current.current; // the wing as it stands at this settle, not as it is when React comes to add the version
    const { by, why, keep } = saidFor(next.current, wingKey(now), Date.now(), 5 * WING_SETTLE_VERSION_MS, WING_SETTLE_VERSION_MS);
    if (!keep) next.current = null;
    const at = new Date().toISOString();
    setList((l) => (l.length ? withWingVersion(l, now, by, why, at) : l));
  }, []);
  const key = wingKey(wing);
  useEffect(() => {
    if (loaded.current !== project) return;
    next.current = seenChanged(next.current, key, Date.now()); // the change the word was said for is made now, whenever it settles
    const timer = setTimeout(settle, WING_SETTLE_VERSION_MS);
    return () => clearTimeout(timer);
  }, [key, project, settle]);
  // the page drawn after a word shows its change; with none, the word is dropped, so an edit made afterwards is the engineer's
  useEffect(() => { next.current = afterTurn(next.current, wingKey(current.current), Date.now()); }, [turn]);

  // a change still settling is kept as it stands first, so the engineer's typing is never put down to the assistant's message
  const attribute = useCallback((by: WingVersion["by"], why: string | null) => {
    settle();
    next.current = { by, why, at: Date.now(), key: wingKey(current.current) };
    setTurn((n) => n + 1);
  }, [settle]);
  const restore = useCallback((n: number) => {
    const version = list.find((v) => v.n === n);
    if (!version || wingKey(version.wing) === wingKey(current.current)) return;
    attribute("you", `Back to version ${n}`);
    replace(version.wing);
  }, [list, replace, attribute]);
  const checked = useCallback((job: string, headline?: string | null) => {
    if (headline) { setList((l) => withWingCheckResult(l, job, headline)); return; }
    settle(); // the check is of the wing as it stands
    setList((l) => withWingCheck(l, job));
  }, [settle]);
  return useMemo(() => ({ list, attribute, restore, checked }), [list, attribute, restore, checked]);
}
