"use client";

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import dynamic from "next/dynamic";
import { analyzeJoint, StudioError } from "@/lib/studio-api";
import { JOINT_UNIT_LABELS, JOINT_UNIT_WORDS, withValue, type JointAnswer, type JointTable } from "@/lib/joint";
import { changedSizes, changeSaid, jointShape, jointSizes, partName, shapeKind, shapeRows, shapeNotes, sliderOf, typedSize, widthOf } from "@/lib/joint-shape";
import { shown } from "@/lib/repair";
import { JOINT_HREF, workspace } from "@/lib/workspaces";
import type { FitView } from "@/components/studio/fit-camera";
import { CanvasShell } from "./canvas-shell";
import { Slot } from "./canvas-slots";
import { ValueBox } from "./cad-value-box";
import { ConversationProvider, useConversation, useKeptWords } from "./conversation";
import { JointAssistant } from "./joint-assistant";
import { JOINT_SETTLE_MS, JointProvider, legacyJoint, useJoint } from "./joint-context";
import { StepPanel } from "./panels/step-panel";
import { StageHint, StageTools, ViewButton } from "./stage-tools";

/** The 3D view loads only in the browser, after the page, as the repair's does. */
const JointShape3D = dynamic(() => import("./joint-shape-3d").then((module) => module.JointShape3D), {
  ssr: false,
  loading: () => <div className="studio-scene-loading" role="status">Loading the 3D view…</div>,
});


/** Sizes changed and not kept yet: the joint they make, and the engine's answer to it or its refusal. */
type Draft = { joint: JointTable; answer: JointAnswer | null; problem: string };
type Shaping = {
  draft: Draft | null;
  /** Changes one size: shown over the joint first, or set at once where the joint is not whole yet and there is nothing to show it over. */
  change(path: string, value: number): void;
  keep(): void;
  discard(): void;
  /** The size whose row is pointed at: its words on the drawing light up. */
  hot: string | null;
  point(path: string | null): void;
};
const ShapingContext = createContext<Shaping | null>(null);
function useShaping(): Shaping {
  const found = useContext(ShapingContext);
  if (!found) throw new Error("useShaping outside its provider");
  return found;
}

function ShapingProvider({ apiBaseUrl, children }: { apiBaseUrl: string; children: ReactNode }) {
  const { joint, setValue, applyFromCad } = useJoint();
  const [held, setHeld] = useState<{ over: JointTable; draft: Draft } | null>(null);
  const [hot, point] = useState<string | null>(null);
  const draft = held && held.over === joint ? held.draft : null; // a joint changed another way leaves nothing to change it over
  const asked = draft && !draft.answer && !draft.problem ? draft.joint : null;
  useEffect(() => {
    if (!asked) return;
    const controller = new AbortController();
    const settle = (found: Partial<Draft>) => setHeld((h) => (h && h.draft.joint === asked ? { ...h, draft: { ...h.draft, ...found } } : h));
    const timer = window.setTimeout(() => {
      analyzeJoint(apiBaseUrl, { joint: asked }, controller.signal).then((answer) => settle({ answer })).catch((error) => {
        if (!controller.signal.aborted) settle({ problem: error instanceof StudioError ? error.message : "The joint could not be worked. Try again." });
      });
    }, JOINT_SETTLE_MS);
    return () => { window.clearTimeout(timer); controller.abort("replaced"); };
  }, [apiBaseUrl, asked]);
  const discard = () => setHeld(null);
  const value: Shaping = {
    draft, hot, point, discard,
    change: (path, size) => {
      if (!jointShape(joint, 1)) { setValue(path, size); return; }
      const next = withValue(draft?.joint ?? joint, path, size);
      if (changedSizes(joint, next).length) setHeld({ over: joint, draft: { joint: next, answer: null, problem: "" } }); else discard();
    },
    keep: () => {
      if (!draft?.answer) return;
      applyFromCad(draft.joint, changeSaid(changedSizes(joint, draft.joint), joint));
      setHeld(null);
    },
  };
  return <ShapingContext.Provider value={value}>{children}</ShapingContext.Provider>;
}

/** The bonded joint on the CAD page (ADR-0184 amendment 35): its sizes on the left, the joint in 3D with each size written on it, a card to
 * change one with the bond's stress beside it, and the conversation on the right. It holds the joint of its conversation, the one its FEA page
 * holds (ADR-0235). A size changed is shown first and is the joint's only once it is used; the conversation then says it and answers again. */
export function JointCadWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <ConversationProvider apiBaseUrl={apiBaseUrl} kind="joint" legacy={legacyJoint}>
      <JointProvider apiBaseUrl={apiBaseUrl} here="cad">
        <ShapingProvider apiBaseUrl={apiBaseUrl}>
          <JointCadColumns apiBaseUrl={apiBaseUrl} />
        </ShapingProvider>
      </JointProvider>
    </ConversationProvider>
  );
}

function JointCadColumns({ apiBaseUrl }: { apiBaseUrl: string }) {
  const { id, href } = useConversation();
  const { title, setTitle, joint } = useJoint();
  const keptWords = useKeptWords();
  return (
    <CanvasShell
      foot={JOINT_UNIT_WORDS[joint.units]}
      note={`A size is shown first and changed when you use it. ${keptWords}`.trim()}
      views={{ here: "cad", fea: href(JOINT_HREF), current: id, apiBaseUrl }}
      kind={`${workspace("cad").title} · Bonded joint`}
      title={<input type="text" aria-label="Joint name" value={title} placeholder="Untitled joint" onChange={(e) => setTitle(e.target.value)} data-testid="project-name" />}
      status={<p className="cv-status sr-only" data-testid="cad-status" role="status">{keptWords}</p>}
      tree={<JointSizesTree />}
      stage={<JointCadStage />}
      assistant={<JointAssistant />}
    />
  );
}

/** The joint's sizes and what it is made of, each as the conversation holds it. */
function JointSizesTree() {
  const { joint, checkedWidth } = useJoint();
  const { draft, change, point } = useShaping();
  const unit = JOINT_UNIT_LABELS[joint.units], after = new Map(draft ? changedSizes(joint, draft.joint).map((s) => [s.path, s.value]) : []);
  const width = widthOf(joint, checkedWidth), stated = materials(joint);
  return (
    <div className="studio-form ws-rail-panels ws-tree" data-testid="cad-rail">
      <StepPanel id="shape" title="Shape" note={shapeKind(joint)}>
        <div className="cad-sizes" data-testid="cad-sizes">
          {jointSizes(joint).map((size) => {
            const id = `cad-size-${size.path.replaceAll(".", "-")}`, next = after.get(size.path);
            return (
              <div className="cad-size" key={size.path} data-key={size.path} data-moves={next !== undefined} onPointerEnter={() => point(size.path)} onPointerLeave={() => point(null)} onFocus={() => point(size.path)} onBlur={() => point(null)}>
                <label htmlFor={id}>{size.label}</label>
                <ValueBox id={id} label={size.label} value={size.value === null ? "" : shown(size.value, 6)} unit={size.two ? `${unit.length}, two` : unit.length} disabled={false}
                  onCommit={async (typed) => { const read = typedSize(typed, unit.length); if (typeof read === "string") return read; change(size.path, read); return null; }} />
                {typeof next === "number" ? <span className="cad-size-next" data-testid={`cad-next-${size.path.replaceAll(".", "-")}`}>→ {shown(next, 6)} {unit.length}</span> : <span />}
              </div>
            );
          })}
          <div className="cad-size cad-size-read" data-key="width" title={width.given ? "The width the load acts on: change it with the load, in the chat or in FEA." : `Drawn ${width.value} ${unit.length} wide.`}>
            <span className="cad-size-name">Width</span>
            <span className="cad-size-value" data-given={width.given} data-testid="cad-width">{width.given ? `${shown(width.value, 6)} ${unit.length}` : "not given"}</span>
          </div>
        </div>
      </StepPanel>
      <StepPanel id="materials" title="Materials" open={false} note={stated.length || undefined}>
        <ul className="ws-tree-lines" data-testid="cad-materials">{stated.map((m) => <li key={m}>{m}</li>)}</ul>
        <p className="studio-hint">Set in FEA, or in the chat.</p>
      </StepPanel>
    </div>
  );
}

/** What the parts and the bond are made of, in words: two parts of one modulus are one material. */
function materials(joint: JointTable): string[] {
  const unit = JOINT_UNIT_LABELS[joint.units].modulus, { load_in: a, load_out: b } = joint.adherends;
  const of = (name: string, modulus: number | undefined, sign: string) => (modulus === undefined ? [] : [`${name}: ${sign} = ${shown(modulus, 6)} ${unit}`]);
  const parts = a.modulus !== undefined && a.modulus === b.modulus ? of("Both parts", a.modulus, "E") : [...of(partName(joint, "load_in"), a.modulus, "E"), ...of(partName(joint, "load_out"), b.modulus, "E")];
  return [...parts, ...joint.adhesives.flatMap((g, i) => of(g.name?.trim() || (joint.adhesives.length > 1 ? `Adhesive ${i + 1}` : "Adhesive"), g.shear_modulus, "G"))];
}

function JointCadStage() {
  const { joint, opened, empty, restart, checkedWidth } = useJoint();
  const { draft, hot } = useShaping();
  const width = widthOf(joint, checkedWidth).value;
  const now = useMemo(() => jointShape(joint, width), [joint, width]);
  const changed = draft?.joint ?? null, after = useMemo(() => (changed ? jointShape(changed, width, now) : null), [changed, width, now]);
  const [look, setLook] = useState<{ view: FitView; n: number }>({ view: "home", n: 0 });
  // the drawing is framed again once a change has settled, never under the hand that moves the slider
  const drawn = after ?? now, still = !draft || draft.answer !== null || draft.problem !== "", extent = drawn ? [...drawn.min, ...drawn.max].join() : "";
  const [settled, setSettled] = useState(extent);
  useEffect(() => { if (still) setSettled(extent); }, [still, extent]);
  if (!drawn) {
    return (
      <section className="studio-output" data-testid="cad-stage">
        <div className="studio-empty" data-testid="cad-empty">
          <h3>{!opened ? "Reading the joint…" : empty ? "No joint yet" : "The joint can't be drawn yet"}</h3>
          {opened && empty ? <><p>State it in the chat, or start from an example and change its sizes.</p>
            <button type="button" className="studio-button" onClick={restart} data-testid="cad-joint-example">Start from the example</button></> : null}
          {opened && !empty ? <p>Give the sizes still empty under Shape, or say them in the chat.</p> : null}
        </div>
      </section>
    );
  }
  return (
    <section className="studio-output" data-testid="cad-stage">
      <div className="studio-panel" data-testid="cad-part" data-preview={after ? "shown" : "none"}>
        <JointShape3D shape={drawn} ghost={after && now && now.scale === after.scale ? now : null} hot={hot} look={look} settled={settled || extent} />
        <Slot name="view">
          <div className="st-view">
            <StageTools><ViewButton views={["home", "section", "top"] as const} onLook={(view) => setLook((v) => ({ view, n: v.n + 1 }))} /></StageTools>
            {drawn.scale > 1 ? <p className="cad-scale" data-testid="cad-scale">Thickness drawn {drawn.scale} times over</p> : null}
          </div>
        </Slot>
        <Slot name="answer"><SizeCard /></Slot>
        <StageHint>{after ? "Dashed: the joint as it is now" : "Drag to turn, scroll to zoom"}</StageHint>
      </div>
    </section>
  );
}

/** The card a size is changed in: which size, its value and a slider, what the bond then carries, and the change used or put away. */
function SizeCard() {
  const { joint, answer, stale, problem } = useJoint();
  const { draft, change, keep, discard } = useShaping();
  const [picked, setPicked] = useState("steps.0.length");
  const unit = JOINT_UNIT_LABELS[joint.units].length, sizes = jointSizes(joint), size = sizes.find((s) => s.path === picked) ?? sizes[0];
  const changes = draft ? changedSizes(joint, draft.joint) : [], value = changes.find((c) => c.path === size.path)?.value ?? size.value;
  const slider = size.value === null ? null : sliderOf(size.value), report = draft ? draft.answer?.report : stale ? null : answer?.report, one = changes.length === 1 ? changes[0] : null;
  // while the next answer is worked, the last one's rows stay, dimmed, so the card does not jump under the slider
  const [last, setLast] = useState(report ?? null);
  if (report && report !== last) setLast(report);
  const rows = report ?? last, said = draft ? draft.problem : problem;
  return (
    <div className="band-answer size-card" data-testid="cad-size-card" data-draft={draft ? "true" : "false"}>
      <h2>Change a size</h2>
      <div className="size-pick">
        <select aria-label="Size to change" value={size.path} onChange={(e) => setPicked(e.target.value)} data-testid="cad-size-pick">
          {sizes.map((s) => <option key={s.path} value={s.path}>{s.label}</option>)}
        </select>
        <output data-testid="cad-size-now">{value === null ? "not given" : `${shown(value, 6)} ${unit}`}</output>
      </div>
      {slider && value !== null ? (
        <input type="range" className="size-slider" aria-label={size.label} aria-valuetext={`${shown(value, 6)} ${unit}`} min={Math.min(slider.min, value)} max={Math.max(slider.max, value)} step={slider.step} value={value}
          onChange={(e) => change(size.path, Number(Number(e.target.value).toPrecision(12)))} data-testid="cad-size-slider" />
      ) : null}
      {said ? <p className="studio-alert" role="alert" data-testid="cad-size-refused">{said}</p>
        : rows ? <dl className="band-rows" data-testid="cad-size-rows" data-working={report ? "false" : "true"}>{shapeRows(rows).map((r) => <div key={r.is}><dt>{r.is}</dt><dd>{r.value}</dd></div>)}</dl> : null}
      {!said && rows ? shapeNotes(rows).map((line) => <p key={line} className="studio-hint" data-testid="cad-size-note">{line}</p>) : null}
      {draft ? (
        <div className="size-use">
          <button type="button" className="size-use-first" disabled={!draft.answer} onClick={keep} data-testid="cad-size-use">{one ? `Use ${shown(one.value, 6)} ${unit}` : `Use these ${changes.length} sizes`}</button>
          <button type="button" onClick={discard} data-testid="cad-size-keep">{one ? `Keep ${shown(one.was, 6)} ${unit}` : "Keep the joint as it is"}</button>
        </div>
      ) : null}
    </div>
  );
}
