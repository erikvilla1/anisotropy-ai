"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { setAgain, readRepairShapeMap, readRepairShapePreview, type RepairShapeChange, type RepairShapeMap, type RepairShapePreview } from "@/lib/cad-repair";
import type { RepairAnswer } from "@/lib/repair";
import { analyzeRepair, previewRepairShapeChanges, readRepairShape, StudioError } from "@/lib/studio-api";
import { useRepair } from "./repair-context";

/** A change waiting to be applied: what it is, who asked for it (the engineer on the page, or the assistant from a sentence) and the sentence. */
export type RepairPending = { change: RepairShapeChange; from: "you" | "assistant"; said: string | null };
export type RepairCadNote = { tone: "done" | "problem"; words: string };
/** What staging a change came to: shown over the repair, or refused with the reasons (nothing else changes). */
export type RepairStaged = { ok: true; preview: RepairShapePreview } | { ok: false; reasons: string[] };

export type RepairCadState = {
  /** the repair's shape as the API last read it; null before the first answer */
  shape: RepairShapeMap | null;
  reading: boolean;
  /** why the shape could not be read, in words to show */
  problem: string | null;
  /** the changes shown over the repair, waiting for Apply, and their preview on the repair as it stands */
  pending: RepairPending[];
  preview: RepairShapePreview | null;
  /** the repair as the changes shown would make it, worked by hand; null until it is */
  worked: RepairAnswer | null;
  busy: boolean;
  note: RepairCadNote | null;
  setNote(note: RepairCadNote | null): void;
  /** Adds changes to those shown and previews them all on the repair as it stands; a refused change adds nothing. `again`: a size set
   * by a slider, in the place of the last value it was set to. */
  stage(changes: RepairShapeChange[], from: RepairPending["from"], said?: string | null, again?: boolean): Promise<RepairStaged>;
  /** Applies the changes shown: the repair after them becomes the page's; the words said of it. */
  apply(): RepairCadNote;
  /** Puts the changes shown away. */
  discard(): void;
};

const RepairCadContext = createContext<RepairCadState | null>(null);
const READ_MS = 250; // a settled repair is read this long after its last change

/** The patch repair on the CAD page (ADR-0157): the shape of its conversation's repair, the one the repair's FEA page holds (ADR-0235),
 * read from the API whenever the repair settles; the typed changes the tree and the assistant stage, previewed together over the repair;
 * and Apply, which makes the API's description after the changes the repair, kept and worked by hand again as any change
 * of it is. Nothing here computes a size. */
export function RepairCadProvider({ children }: { children: ReactNode }) {
  const { apiBaseUrl, repair, empty, opened, replace } = useRepair();
  const [shape, setShape] = useState<RepairShapeMap | null>(null);
  const [reading, setReading] = useState(!!apiBaseUrl);
  const [problem, setProblem] = useState<string | null>(apiBaseUrl ? null : "The analysis service is not set up on this page.");
  const [pending, setPending] = useState<RepairPending[]>([]);
  const [preview, setPreview] = useState<RepairShapePreview | null>(null);
  const [previewKey, setPreviewKey] = useState<string | null>(null);
  const [worked, setWorked] = useState<{ of: RepairShapePreview; answer: RepairAnswer } | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<RepairCadNote | null>(null);
  const key = JSON.stringify(repair);
  const now = useRef({ repair, key, pending });
  now.current = { repair, key, pending };

  // the shape, read again whenever the repair settles (a change applied here or on its FEA page); a reading of an older repair is dropped
  useEffect(() => {
    if (!apiBaseUrl || !opened) return;
    if (empty) { setShape(null); setReading(false); setProblem(null); return; } // nothing is stated yet: nothing to draw
    const controller = new AbortController();
    setReading(true);
    const timer = window.setTimeout(() => {
      readRepairShape(apiBaseUrl, repair, controller.signal)
        .then((payload) => { setShape(readRepairShapeMap(payload)); setProblem(null); })
        .catch((error) => { if (!controller.signal.aborted) setProblem(error instanceof StudioError ? error.message : "The repair's shape could not be read. Try again."); })
        .finally(() => { if (!controller.signal.aborted) setReading(false); });
    }, READ_MS);
    return () => { window.clearTimeout(timer); controller.abort("replaced"); };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the repair's key stands for the repair
  }, [apiBaseUrl, key, empty, opened]);

  // a preview is of one repair: when the repair changes under it (its kind changed, another opened), the changes shown are previewed
  // again on the repair as it now stands, or put away, with a word, when they no longer can be made
  useEffect(() => {
    if (!previewKey || previewKey === key || !pending.length || !apiBaseUrl) return;
    const controller = new AbortController();
    previewRepairShapeChanges(apiBaseUrl, repair, pending.map((p) => p.change), controller.signal)
      .then((payload) => {
        const again = readRepairShapePreview(payload);
        if (again.ok) { setPreview(again); setPreviewKey(key); return; }
        setPending([]); setPreview(null); setPreviewKey(null);
        setNote({ tone: "problem", words: "The repair changed, so the change shown no longer fits it and was put away." });
      })
      .catch(() => { if (!controller.signal.aborted) { setPending([]); setPreview(null); setPreviewKey(null); } });
    return () => controller.abort("replaced");
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when the repair moves under a preview
  }, [key, previewKey]);

  const stage = useCallback(async (changes: RepairShapeChange[], from: RepairPending["from"], said: string | null = null, again = false): Promise<RepairStaged> => {
    if (!apiBaseUrl) return { ok: false, reasons: ["The repair can be changed once the analysis service responds."] };
    const { repair: r, key: k, pending: before } = now.current;
    const kept = again && changes.length === 1 && setAgain(before.map((p) => p.change), changes[0]).length === before.length ? before.slice(0, -1) : before;
    const next = [...kept, ...changes.map((change) => ({ change, from, said }))];
    setBusy(true);
    try {
      const shown = readRepairShapePreview(await previewRepairShapeChanges(apiBaseUrl, r, next.map((n) => n.change)));
      if (now.current.key !== k) return { ok: false, reasons: ["The repair changed while the change was being worked out. Make it again."] };
      if (!shown.ok) {
        const own = shown.refused.filter((x) => x.change > kept.length);
        return { ok: false, reasons: (own.length ? own : shown.refused).map((x) => `${x.reason[0].toUpperCase()}${x.reason.slice(1)}${/[.!?]$/.test(x.reason) ? "" : "."}`) };
      }
      setPending(next); setPreview(shown); setPreviewKey(k); setNote(null);
      return { ok: true, preview: shown };
    } catch (error) {
      return { ok: false, reasons: [error instanceof StudioError ? error.message : "The change could not be worked out. Try again."] };
    } finally {
      setBusy(false);
    }
  }, [apiBaseUrl]);

  // a change shown is worked by hand as the repair itself is, so its stresses are read before it is applied
  useEffect(() => {
    if (!preview?.ok || !apiBaseUrl) return;
    const controller = new AbortController();
    analyzeRepair(apiBaseUrl, { repair: preview.repair }, controller.signal).then((answer) => setWorked({ of: preview, answer })).catch(() => { /* the change's own check says what is wrong with it */ });
    return () => controller.abort("replaced");
  }, [apiBaseUrl, preview]);

  const discard = useCallback(() => { setPending([]); setPreview(null); setPreviewKey(null); }, []);

  // the repair the changes were previewed on is the repair now: its description after the changes becomes the page's, kept in this
  // browser and worked by hand again, as any change of it is (ADR-0135)
  const apply = useCallback((): RepairCadNote => {
    const finish = (words: RepairCadNote): RepairCadNote => { setNote(words); return words; };
    if (!preview || !pending.length) return finish({ tone: "problem", words: "There is no change to apply." });
    if (previewKey !== key) return finish({ tone: "problem", words: "The repair changed since the change was shown. Make it again." });
    replace(preview.repair);
    discard();
    return finish({ tone: "done", words: `Applied: ${preview.done.join("; ")}.` });
  }, [preview, pending, previewKey, key, replace, discard]);

  const value = useMemo<RepairCadState>(() => ({ shape, reading: reading || (!opened && !!apiBaseUrl), problem, pending, preview, worked: worked && worked.of === preview ? worked.answer : null, busy, note, setNote, stage, apply, discard }),
    [shape, reading, opened, apiBaseUrl, problem, pending, preview, worked, busy, note, stage, apply, discard]);
  return <RepairCadContext.Provider value={value}>{children}</RepairCadContext.Provider>;
}

export function useRepairCad(): RepairCadState {
  const value = useContext(RepairCadContext);
  if (!value) throw new Error("useRepairCad needs a RepairCadProvider above it");
  return value;
}
