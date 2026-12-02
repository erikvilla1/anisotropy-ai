"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { applyShapeChanges, CAD_MOVED, cadChangedWords, CAD_MOVED_APPLIED, CAD_STALE, CAD_WHY, previewShape, shapeOf, type ShapeChange, type ShapeMap, type ShapePreview } from "@/lib/cad-shape";
import { setupKey } from "@/lib/model-versions";
import { followInBrowser, rowsAfterApply, shownNow, switchedSince } from "@/lib/step-apply";
import { stepKeptWords } from "@/lib/step-file";
import { StudioError } from "@/lib/studio-api";
import { blankForm, DOGBONE_TEST, PLATE_TEST, UNIT_SYSTEMS, withTest } from "@/lib/studio-form";
import { browserStorage, useProject } from "@/components/studio/project-context";

/** A change waiting to be applied: what it is, who asked for it (the engineer on the page, or the assistant from a sentence) and the sentence. */
export type Pending = { change: ShapeChange; from: "you" | "assistant"; said: string | null };
export type CadNote = { tone: "done" | "problem"; words: string };
/** What staging a change came to: shown over the part, or refused with the reasons (nothing else changes). */
export type Staged = { ok: true; preview: ShapePreview } | { ok: false; reasons: string[] };

export type CadState = {
  /** the part as the API last read it for the project's setup; null before the first answer or on a part not started */
  shape: ShapeMap | null;
  reading: boolean;
  /** why the part could not be read, in words to show */
  problem: string | null;
  /** the changes shown over the part, waiting for Apply, and their preview on the part as it stands */
  pending: Pending[];
  preview: ShapePreview | null;
  busy: boolean;
  note: CadNote | null;
  setNote(note: CadNote | null): void;
  /** Adds changes to those shown and previews them all on the part as it stands; a refused change adds nothing. */
  stage(changes: ShapeChange[], from: Pending["from"], said?: string | null): Promise<Staged>;
  /** Applies the changes shown, as a version of the project; the words said of it. */
  apply(): Promise<CadNote>;
  /** Puts the changes shown away. */
  discard(): void;
  /** Starts a part not started yet from a template, in the form's own unit system or the one a first draft's sizes are written in
   * (ADR-0163 amendment 1: "a 10 in coupon" starts it in inches, its rows blank but the defaults that system states). */
  startTemplate(template: "coupon" | "plate", units?: string): void;
};

const CadContext = createContext<CadState | null>(null);
const READ_MS = 250; // a settled setup is read this long after its last change

/** The CAD page's part (ADR-0149): the shape of the project FEA also opens, read from the API whenever its setup settles; the typed
 * changes the rail and the assistant stage, previewed together over the part; and Apply, which keeps them as one version. Nothing here
 * computes a size: every size is the API's answer. */
export function CadProvider({ children }: { children: ReactNode }) {
  const { apiBaseUrl, project, form, plate, setForm, setPlate, setAnalysis, versions, openNow } = useProject();
  const [shape, setShape] = useState<ShapeMap | null>(null);
  const [reading, setReading] = useState(project.analysis !== "none" && !!apiBaseUrl); // a started part is being read from the first render, so a message carried in waits for it
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, setPending] = useState<Pending[]>([]);
  const [preview, setPreview] = useState<ShapePreview | null>(null);
  const [previewKey, setPreviewKey] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<CadNote | null>(null);
  const key = setupKey(form, plate);
  const blank = project.analysis === "none";
  const now = useRef({ form, plate, key, pending });
  now.current = { form, plate, key, pending };

  // the part, read again whenever the setup settles (another version gone back to, a change applied); a reading of an older setup is dropped
  useEffect(() => {
    if (blank || !apiBaseUrl) { setShape(null); setReading(false); return; }
    const controller = new AbortController();
    setReading(true);
    const timer = window.setTimeout(() => {
      shapeOf(apiBaseUrl, form, plate, controller.signal)
        .then((read) => { setShape(read); setProblem(null); })
        .catch((error) => { if (!controller.signal.aborted) setProblem(error instanceof StudioError ? error.message : "The part could not be read. Try again."); })
        .finally(() => { if (!controller.signal.aborted) setReading(false); });
    }, READ_MS);
    return () => { window.clearTimeout(timer); controller.abort("replaced"); };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the setup's key stands for the form and the lists
  }, [apiBaseUrl, key, blank, project.id]);

  // a preview is of one setup: when the setup changes under it (a version gone back to), the changes shown are previewed again on the
  // part as it now stands, or put away, with a word, when they no longer can be made
  useEffect(() => {
    if (!previewKey || previewKey === key || !pending.length || !apiBaseUrl) return;
    const controller = new AbortController();
    previewShape(apiBaseUrl, form, plate, pending.map((p) => p.change), controller.signal)
      .then((again) => {
        if (again.ok) { setPreview(again); setPreviewKey(key); return; }
        setPending([]); setPreview(null); setPreviewKey(null);
        setNote({ tone: "problem", words: "The part changed, so the change shown no longer fits it and was put away." });
      })
      .catch(() => { if (!controller.signal.aborted) { setPending([]); setPreview(null); setPreviewKey(null); } });
    return () => controller.abort("replaced");
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when the setup moves under a preview
  }, [key, previewKey]);

  // another project opened: nothing shown belongs to it
  useEffect(() => { setPending([]); setPreview(null); setPreviewKey(null); setNote(null); }, [project.id]);

  const stage = useCallback(async (changes: ShapeChange[], from: Pending["from"], said: string | null = null): Promise<Staged> => {
    if (!apiBaseUrl) return { ok: false, reasons: ["The part can be changed once the analysis service responds."] };
    const { form: f, plate: p, key: k, pending: before } = now.current;
    const next = [...before, ...changes.map((change) => ({ change, from, said }))];
    setBusy(true);
    try {
      const shown = await previewShape(apiBaseUrl, f, p, next.map((n) => n.change));
      if (now.current.key !== k) return { ok: false, reasons: ["The part changed while the change was being worked out. Make it again."] };
      if (!shown.ok) {
        const own = shown.refused.filter((r) => r.change > before.length);
        return { ok: false, reasons: (own.length ? own : shown.refused).map((r) => r.reason) };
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

  const underWay = useRef(false);
  const apply = useCallback(async (): Promise<CadNote> => {
    const start = openNow();
    const shown = preview;
    if (underWay.current || !start || !shown || !pending.length) return { tone: "problem", words: "There is no change to apply." };
    const made = { project: project.id, key: previewKey ?? key, units: start.units, test: start.test };
    const before = { form, plate };
    const from = project;
    const changes = pending.map((p) => p.change);
    const said = [...new Set(pending.filter((p) => p.from === "assistant" && p.said).map((p) => p.said as string))];
    const by: "you" | "assistant" = said.length ? "assistant" : "you";
    const why = said.length ? said.join("; ").slice(0, 400) : CAD_WHY;
    const finish = (words: CadNote): CadNote => { setNote(words); return words; };
    underWay.current = true;
    setBusy(true);
    try {
      const out = await applyShapeChanges(apiBaseUrl, project, changes, shown, by, why, () => shownNow(openNow(), made));
      if (out.state === "applied") {
        const open = openNow() ?? start;
        const { kept, stale: changed } = rowsAfterApply(out.project.form, before.form, open.project.form, switchedSince(open, made));
        discard();
        if (changed) return finish({ tone: "problem", words: cadChangedWords(changed) });
        versions.attribute(by, why);
        setForm((rows) => rowsAfterApply(out.project.form, before.form, rows).rows);
        if (open.project.plate === before.plate) setPlate(out.project.plate);
        return finish({ tone: "done", words: `Applied: ${shown.done.join("; ")}.${kept.length ? ` ${stepKeptWords(kept, open.project.form)}` : ""}` });
      }
      if (out.state === "local") {
        versions.attribute(by, why);
        setForm((rows) => ({ ...rows, ...out.rows }));
        discard();
        return finish({ tone: "done", words: `Applied: ${shown.done.join("; ")}.` });
      }
      if (out.state === "stale") { discard(); return finish({ tone: "problem", words: CAD_STALE }); }
      if (out.state === "moved") {
        if (out.kept) followInBrowser(out.kept, from, browserStorage());
        discard();
        return finish({ tone: "problem", words: out.kept ? CAD_MOVED_APPLIED : CAD_MOVED });
      }
      return finish({ tone: "problem", words: out.words });
    } finally {
      underWay.current = false;
      setBusy(false);
    }
  }, [apiBaseUrl, project, form, plate, key, previewKey, preview, pending, openNow, versions, setForm, setPlate, discard]);

  const startTemplate = useCallback((template: "coupon" | "plate", units?: string) => {
    if (project.analysis !== "none") return;
    versions.attribute("you", template === "plate" ? "Started a flat plate in CAD" : "Started a coupon in CAD");
    setAnalysis("coupon");
    // the coupon is the D3039 tension coupon the template names, on a page that offers every test as on one that offers it alone
    setForm((was) => {
      const f = units && UNIT_SYSTEMS.includes(units) && units !== was.units ? blankForm(units) : was;
      return template === "plate" ? withTest(f, PLATE_TEST).form : f.test.trim() ? f : withTest(f, DOGBONE_TEST).form;
    });
  }, [project.analysis, versions, setAnalysis, setForm]);

  const value = useMemo<CadState>(() => ({ shape, reading, problem, pending, preview, busy, note, setNote, stage, apply, discard, startTemplate }),
    [shape, reading, problem, pending, preview, busy, note, stage, apply, discard, startTemplate]);
  return <CadContext.Provider value={value}>{children}</CadContext.Provider>;
}

export function useCad(): CadState {
  const value = useContext(CadContext);
  if (!value) throw new Error("useCad needs a CadProvider above it");
  return value;
}
