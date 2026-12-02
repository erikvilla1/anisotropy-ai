"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { readWingShapeMap, readWingShapePreview, WING_CAD_WHY, type WingShapeChange, type WingShapeMap, type WingShapePreview } from "@/lib/cad-wing";
import { previewWingShapeChanges, readWingShape, StudioError } from "@/lib/studio-api";
import { wingKey } from "@/lib/wing-versions";
import { OPENING, useWing } from "./wing-context";

/** A change waiting to be applied: what it is, who asked for it (the engineer on the page, or the assistant from a sentence) and the sentence. */
export type WingPending = { change: WingShapeChange; from: "you" | "assistant"; said: string | null };
export type WingCadNote = { tone: "done" | "problem"; words: string };
/** What staging a change came to: shown over the wing, or refused with the reasons (nothing else changes). */
export type WingStaged = { ok: true; preview: WingShapePreview } | { ok: false; reasons: string[] };

export type WingCadState = {
  /** the wing's shape as the API last read it; null before the first answer */
  shape: WingShapeMap | null;
  reading: boolean;
  /** why the shape could not be read, in words to show */
  problem: string | null;
  /** the changes shown over the wing, waiting for Apply, and their preview on the wing as it stands */
  pending: WingPending[];
  preview: WingShapePreview | null;
  busy: boolean;
  note: WingCadNote | null;
  setNote(note: WingCadNote | null): void;
  /** Adds changes to those shown and previews them all on the wing as it stands; a refused change adds nothing. */
  stage(changes: WingShapeChange[], from: WingPending["from"], said?: string | null): Promise<WingStaged>;
  /** Applies the changes shown, as a version of the wing; the words said of it. */
  apply(): WingCadNote;
  /** Puts the changes shown away. */
  discard(): void;
};

const WingCadContext = createContext<WingCadState | null>(null);
const READ_MS = 250; // a settled wing is read this long after its last change

/** The wing on the CAD page (ADR-0156): the shape of the wing project FEA's wing page also opens, read from the API whenever the wing
 * settles; the typed changes the tree, the handles and the assistant stage, previewed together over the wing; and Apply, which makes the
 * API's wing after the changes the wing, kept as one version that says who made it and why. Nothing here computes a size. */
export function WingCadProvider({ children }: { children: ReactNode }) {
  const { apiBaseUrl, project, wing, replace, versions } = useWing();
  const opening = project === OPENING || project.id === OPENING.id; // before the page has read this browser's wing
  const [shape, setShape] = useState<WingShapeMap | null>(null);
  const [reading, setReading] = useState(!!apiBaseUrl);
  const [problem, setProblem] = useState<string | null>(apiBaseUrl ? null : "The analysis service is not set up on this page.");
  const [pending, setPending] = useState<WingPending[]>([]);
  const [preview, setPreview] = useState<WingShapePreview | null>(null);
  const [previewKey, setPreviewKey] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<WingCadNote | null>(null);
  const key = wingKey(wing);
  const now = useRef({ wing, key, pending });
  now.current = { wing, key, pending };

  // the shape, read again whenever the wing settles (a change applied, a version gone back to); a reading of an older wing is dropped
  useEffect(() => {
    if (!apiBaseUrl || opening) return;
    const controller = new AbortController();
    setReading(true);
    const timer = window.setTimeout(() => {
      readWingShape(apiBaseUrl, wing, controller.signal)
        .then((payload) => { setShape(readWingShapeMap(payload)); setProblem(null); })
        .catch((error) => { if (!controller.signal.aborted) setProblem(error instanceof StudioError ? error.message : "The wing's shape could not be read. Try again."); })
        .finally(() => { if (!controller.signal.aborted) setReading(false); });
    }, READ_MS);
    return () => { window.clearTimeout(timer); controller.abort("replaced"); };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the wing's key stands for the wing
  }, [apiBaseUrl, key, opening]);

  // a preview is of one wing: when the wing changes under it (a version gone back to), the changes shown are previewed again on the wing as
  // it now stands, or put away, with a word, when they no longer can be made
  useEffect(() => {
    if (!previewKey || previewKey === key || !pending.length || !apiBaseUrl) return;
    const controller = new AbortController();
    previewWingShapeChanges(apiBaseUrl, wing, pending.map((p) => p.change), controller.signal)
      .then((payload) => {
        const again = readWingShapePreview(payload);
        if (again.ok) { setPreview(again); setPreviewKey(key); return; }
        setPending([]); setPreview(null); setPreviewKey(null);
        setNote({ tone: "problem", words: "The wing changed, so the change shown no longer fits it and was put away." });
      })
      .catch(() => { if (!controller.signal.aborted) { setPending([]); setPreview(null); setPreviewKey(null); } });
    return () => controller.abort("replaced");
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when the wing moves under a preview
  }, [key, previewKey]);

  // another wing opened: nothing shown belongs to it
  useEffect(() => { setPending([]); setPreview(null); setPreviewKey(null); setNote(null); }, [project.id]);

  const stage = useCallback(async (changes: WingShapeChange[], from: WingPending["from"], said: string | null = null): Promise<WingStaged> => {
    if (!apiBaseUrl) return { ok: false, reasons: ["The wing can be changed once the analysis service responds."] };
    const { wing: w, key: k, pending: before } = now.current;
    const next = [...before, ...changes.map((change) => ({ change, from, said }))];
    setBusy(true);
    try {
      const shown = readWingShapePreview(await previewWingShapeChanges(apiBaseUrl, w, next.map((n) => n.change)));
      if (now.current.key !== k) return { ok: false, reasons: ["The wing changed while the change was being worked out. Make it again."] };
      if (!shown.ok) {
        const own = shown.refused.filter((r) => r.change > before.length);
        return { ok: false, reasons: (own.length ? own : shown.refused).map((r) => `${r.reason[0].toUpperCase()}${r.reason.slice(1)}${/[.!?]$/.test(r.reason) ? "" : "."}`) };
      }
      setPending(next); setPreview(shown); setPreviewKey(k); setNote(null);
      return { ok: true, preview: shown };
    } catch (error) {
      return { ok: false, reasons: [error instanceof StudioError ? error.message : "The change could not be worked out. Try again."] };
    } finally {
      setBusy(false);
    }
  }, [apiBaseUrl]);

  const discard = useCallback(() => { setPending([]); setPreview(null); setPreviewKey(null); }, []);

  // the wing the changes were previewed on is the wing now: its file after the changes becomes the wing, worked again by the hand
  // calculation and kept as a version, in this browser and on the server, as any other change of the wing is (ADR-0122)
  const apply = useCallback((): WingCadNote => {
    const finish = (words: WingCadNote): WingCadNote => { setNote(words); return words; };
    if (!preview || !pending.length) return finish({ tone: "problem", words: "There is no change to apply." });
    if (previewKey !== key) return finish({ tone: "problem", words: "The wing changed since the change was shown. Make it again." });
    const said = [...new Set(pending.filter((p) => p.from === "assistant" && p.said).map((p) => p.said as string))];
    const by: "you" | "assistant" = said.length ? "assistant" : "you";
    versions.attribute(by, said.length ? said.join("; ").slice(0, 400) : WING_CAD_WHY);
    replace(preview.wing);
    discard();
    return finish({ tone: "done", words: `Applied: ${preview.done.join("; ")}.` });
  }, [preview, pending, previewKey, key, versions, replace, discard]);

  const value = useMemo<WingCadState>(() => ({ shape, reading: reading || (opening && !!apiBaseUrl), problem, pending, preview, busy, note, setNote, stage, apply, discard }),
    [shape, reading, opening, apiBaseUrl, problem, pending, preview, busy, note, stage, apply, discard]);
  return <WingCadContext.Provider value={value}>{children}</WingCadContext.Provider>;
}

export function useWingCad(): WingCadState {
  const value = useContext(WingCadContext);
  if (!value) throw new Error("useWingCad needs a WingCadProvider above it");
  return value;
}
