"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Check, X } from "lucide-react";
import { applicable, classChanges, classWords, drawable, judgedWords, sendHeld, shownSize, sketchForm, type ShapeMap } from "@/lib/cad-shape";
import { handlesOf, sizeText, stepOf, withDragged, DRAG_KEYS, type DragKey } from "@/lib/cad-drag";
import { sketchOf, type Sketch } from "@/lib/studio-sketch";
import { workspace } from "@/lib/workspaces";
import { useProject } from "@/components/studio/project-context";
import { SketchScene } from "@/components/studio/sketch";
import { Slot, useCanvasSlots } from "./canvas-slots";
import { LookFrom, StageHint, StageTools, type Look } from "./stage-tools";
import { useCad } from "./cad-context";
import { TemplatePick } from "./cad-rail";

/** The part as a sketch for the drawing: its rows with the chosen sizes filled in; null while it has no length and width. */
function partSketch(form: Parameters<typeof sketchForm>[0], plate: Parameters<typeof sketchOf>[1], shape: ShapeMap | null): Sketch | null {
  if (!drawable(shape)) return null;
  return sketchOf(sketchForm(form, shape), shape?.template === "plate" ? plate : null);
}

/** The part in words, under it: its outline and features, and which sizes the standard chose. */
function partWords(shape: ShapeMap): string {
  const size = (key: string) => { const s = shape.sizes.find((x) => x.key === key); return s ? shownSize(s) : null; };
  const length = size("length"), width = size("width"), unit = shape.units.length;
  const parts = [`${width?.text ?? "?"} × ${length?.text ?? "?"} ${unit}`];
  const tab = size("tab_length");
  if (tab && Number(tab.text) > 0) parts.push(`${tab.text} ${unit} ${shape.template === "plate" ? "tabs" : "held by each grip"}`);
  for (const f of shape.features) if (f.on && f.id !== "tabs") parts.push(f.id === "hole" ? `a ${size("hole_diameter")?.text ?? "?"} ${unit} hole` : "a dog-bone outline");
  const bonded = shape.features.find((f) => f.id === "tabs" && f.on && shape.template === "coupon");
  if (bonded) parts.push(`bonded tabs ${size("tab_thickness")?.text ?? "?"} ${unit} thick at ${size("tab_bevel")?.text ?? "?"}°`);
  const chosen = shape.sizes.some((s) => shownSize(s)?.chosen);
  return `${parts.join(", ")}.${chosen ? " Sizes in grey were chosen by the standard." : ""}`;
}

/** The centre of the CAD page (ADR-0149): the templates while no part is started, the part in 3D once it has a length and a width, and a
 * change shown over it with the part as it is dashed; the change's card, with Apply, under it. A coupon has drag handles (ADR-0155): the
 * part dragged is drawn here from the size dragged to, the part as it is dashed, and the size is sent as one typed change on release,
 * shown over the part as any other. */
export function CadStage() {
  const { project, form, plate } = useProject();
  const { shape, preview, problem, reading, stage, busy } = useCad();
  const canvas = useCanvasSlots();
  const [drag, setDrag] = useState<{ key: DragKey; value: number } | null>(null);
  const [dragSaid, setDragSaid] = useState<string | null>(null);
  const [look, setLook] = useState<Look>({ view: "home", n: 0 });
  const releasing = useRef(false);
  if (project.analysis === "none") {
    return (
      <div className="cad-start" data-testid="cad-stage">
        <h2>What part are you making?</h2>
        <p className="studio-muted">Pick a template. You change its sizes here, by hand or by asking, then send it to FEA.</p>
        <TemplatePick big />
      </div>
    );
  }
  const now = partSketch(form, plate, shape);
  const after = preview ? partSketch(preview.content.form, preview.content.plate, preview.shape) : null;
  // the part a handle stands on: the change shown, or the part as it is; while a dot is dragged, that part with the size dragged to
  const base = preview ? { form: preview.content.form, plate: preview.content.plate, shape: preview.shape, sketch: after } : { form, plate, shape, sketch: now };
  const unit = shape?.units.length ?? "mm";
  const dragging = drag && base.sketch ? partSketch(withDragged(base.form, drag.key, drag.value, unit), base.plate, base.shape) : null;
  const shown = dragging ?? after ?? now;
  const labels = Object.fromEntries((base.shape?.sizes ?? []).filter((s) => (DRAG_KEYS as readonly string[]).includes(s.key))
    .map((s) => [s.key, s.label.replace(/\s*\(.*\)$/, "")]));
  const handles = shown && base.shape?.template === "coupon" ? handlesOf(shown, unit, labels) : [];
  const release = async (key: DragKey, value: number) => {
    const from = base.sketch ? handlesOf(base.sketch, unit).find((h) => h.key === key)?.value : undefined;
    if (releasing.current) return;
    if (from === undefined || value === from) { setDrag(null); return; }
    releasing.current = true;
    try {
      const out = await stage([{ action: "set", size: key, value: sizeText(value, stepOf(key, unit)) }], "you");
      setDragSaid(out.ok ? null : out.reasons.join(" "));
    } finally {
      releasing.current = false;
      setDrag(null);
    }
  };
  return (
    <section className="studio-output" data-testid="cad-stage">
      {shown ? (
        <div className="studio-panel" data-testid="cad-part" data-preview={after ? "shown" : "none"} data-dragging={drag?.key ?? "none"}>
          {canvas ? null : <h3>The part</h3>}
          <SketchScene sketch={shown} look={look} ghost={dragging || after ? now : null} handles={handles.length ? {
            list: handles, dragging: drag?.key ?? null, disabled: busy,
            onMove: (key, value) => { setDragSaid(null); setDrag({ key: key as DragKey, value }); },
            onRelease: (key, value) => void release(key as DragKey, value),
            onCancel: () => { if (!releasing.current) setDrag(null); },
          } : null} />
          <Slot name="view"><div className="st-view"><StageTools><LookFrom setLook={setLook} /></StageTools></div></Slot>
          <Slot name="answer">
            <div className="band-answer" data-testid="cad-part-card">
              <h2>{shape?.template === "plate" ? "A flat plate" : "A coupon"}</h2>
              {shape ? <p className="band-note" data-testid="cad-part-words">{partWords(after && preview ? preview.shape : shape)}</p> : null}
              <ChangeCard />
              {dragSaid ? <p className="studio-field-error" role="alert" data-testid="cad-drag-refused">{dragSaid}</p> : null}
            </div>
          </Slot>
          {dragging || after ? <StageHint>Dashed: the part as it is now</StageHint>
            : <StageHint><span data-testid="cad-handles-hint">{handles.length ? "Drag a dot to change a size, drag beside it to turn" : "Drag to turn, scroll to zoom"}</span></StageHint>}
        </div>
      ) : (
        <div className="studio-empty" data-testid="cad-empty">
          <h3>{reading && !shape ? "Reading the part…" : "No length and width yet"}</h3>
          {problem ? <p className="studio-alert" role="alert">{problem}</p> : null}
          {shape && !reading ? <p>Type them under Sizes, or tell the assistant, e.g. “length 250 mm, width 25 mm”.</p> : null}
          {shape?.standard?.classes.length ? (
            <div className="chat-chips" data-testid="cad-empty-classes">
              {shape.standard.classes.map((c) => (
                <button key={c.name} type="button" disabled={busy} onClick={() => void stage(classChanges(c.sizes), "you")}>
                  {c.name}: {classWords(c.sizes, shape.units.length)}
                </button>
              ))}
            </div>
          ) : null}
        </div>
      )}
      {shown ? null : <Slot name="answer"><ChangeCard /></Slot>}
    </section>
  );
}

/** The change shown over the part (ADR-0149): one line per size it moves, as the API worked it out, what the check says of the part as
 * changed, and Apply, which keeps it as a version; or what the last Apply did. */
export function ChangeCard() {
  const { preview, pending, apply, discard, busy, note, setNote } = useCad();
  if (!preview || !pending.length) {
    return note ? <p className={note.tone === "problem" ? "studio-alert" : "ws-step-done"} role={note.tone === "problem" ? "alert" : "status"}
      data-testid={note.tone === "problem" ? "cad-problem" : "cad-done"}>{note.words}</p> : null;
  }
  const ok = applicable(preview);
  return (
    <div className="ws-step-card cad-change" data-state={ok ? "read" : "refused"} data-testid="cad-change">
      <p className="ws-step-name"><strong>{pending.length === 1 ? "A change" : `${pending.length} changes`}, shown over the part</strong></p>
      <ul className="ws-tree-lines" data-testid="cad-change-lines">{preview.done.map((line) => <li key={line}>{line}</li>)}</ul>
      <p data-testid="cad-change-judged" data-state={preview.judged.state}>{judgedWords(preview.judged)}</p>
      {ok ? <p className="chat-note">Nothing changes until you apply it.</p> : null}
      <div className="chat-chips">
        <button type="button" data-testid="cad-apply" disabled={!ok || busy} onClick={() => { setNote(null); void apply(); }}><Check size={14} aria-hidden="true" /> {busy ? "Applying…" : "Apply"}</button>
        <button type="button" data-testid="cad-discard" disabled={busy} onClick={() => { discard(); setNote({ tone: "done", words: "Put away; nothing changed." }); }}><X size={14} aria-hidden="true" /> Discard</button>
      </div>
    </div>
  );
}

/** What the part is at, under its name in the card: the check's word on it, and Send to FEA (ADR-0154), which opens FEA on this same
 * project to fill the part with plies and a material, hold it, load it and run it. It waits while a change is shown and not applied, for
 * FEA gets the part as applied, and while the check refuses the part; the reason is on the button and in the line above it. */
export function CadStatus() {
  const router = useRouter();
  const { project } = useProject();
  const { shape, problem, pending } = useCad();
  // FEA's page is fetched ahead, so Send to FEA opens it at once (a first visit fetched on the press took over 5 s on a test runner)
  useEffect(() => { if (project.analysis !== "none") router.prefetch(workspace("fea").href); }, [router, project.analysis]);
  if (project.analysis === "none") return <p className="cv-status" data-testid="cad-status" data-state="blank">Pick a template to start a part.</p>;
  const held = sendHeld(shape, pending.length);
  return (
    <>
      <p className="cv-status" data-testid="cad-status" data-state={shape?.judged?.state ?? "reading"}>{problem ?? judgedWords(shape?.judged ?? null)}</p>
      <div className="cad-send">
        <button type="button" className="studio-button studio-button-primary" data-testid="cad-send-fea" disabled={held !== null} title={held ?? undefined}
          aria-describedby={held ? "cad-send-held" : undefined} onClick={() => router.push(workspace("fea").href)}>
          Send to FEA <ArrowRight size={14} aria-hidden="true" />
        </button>
        {held && pending.length ? <span id="cad-send-held" className="studio-hint" data-testid="cad-send-held">Apply or discard the change first.</span>
          : held ? <span id="cad-send-held" className="sr-only">{held}</span> : null}
      </div>
    </>
  );
}
