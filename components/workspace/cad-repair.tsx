"use client";

import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { ArrowRight, Check, Minus, Plus, X } from "lucide-react";
import { markedRows } from "@/lib/cad-shape";
import { anglesText, countOf, countValue, featureOf, lengthText, repairApplicable, repairDragChange, repairHandles, repairJudgedWords, repairSendHeld, repairSketch,
  repairWords, shortLabel, sizeOf, stepChange, stepSpan, thicknessScale, typedAngles, typedChange, typedCount, workedRows, type RepairShapeChange, type RepairShapeCount, type RepairShapeMap, type RepairShapeSize } from "@/lib/cad-repair";
import { EXAMPLE_REPAIR, kindOf, REPAIR_KINDS, REPAIR_UNIT_WORDS, repairRows, shown, unitsOf, type RepairKind } from "@/lib/repair";
import { REPAIR_HREF, workspace } from "@/lib/workspaces";
import { CanvasShell } from "./canvas-shell";
import { Slot, useCanvasSlots } from "./canvas-slots";
import { RepairCadChat } from "./cad-repair-chat";
import { RepairCadProvider, useRepairCad } from "./cad-repair-context";
import { ValueBox } from "./cad-value-box";
import { StageHint, StageSlider, StageSliders, StageTools, ViewButton } from "./stage-tools";
import { useHandles } from "./use-handles";
import type { FitView } from "@/components/studio/fit-camera";
import { StepPanel } from "./panels/step-panel";
import { ConversationProvider, useConversation, useKeptWords } from "./conversation";
import { draftWaits } from "@/lib/draft";
import { tabStorage } from "@/components/studio/project-context";
import { legacyRepair, RepairProvider, useRepair } from "./repair-context";

/** The repair in 3D loads only in the browser, after the page, as the coupon's sketch does (components/studio/sketch.tsx): three.js stays
 * off the path that hydrates the page and shows the check's word on the repair, which on a slow machine it held for seconds. */
const RepairCanvas = dynamic(() => import("@/components/studio/repair-canvas").then((module) => module.RepairCanvas), {
  ssr: false,
  loading: () => <div className="studio-scene-loading" role="status">Loading the 3D view…</div>,
});

/** The sizes in the order the tree lists them: the panel, the damage or hole, the steps' length, the overlap, the bondline. */
const SIZE_ORDER = ["panel_length", "panel_width", "damage", "step_length", "cover_overlap", "patch_overlap", "bondline"];
const boxText = (value: number | null | undefined) => (value === null || value === undefined ? "" : String(value));

/** The patch repair on the CAD page (ADR-0157) in layout D (ADR-0134): its tree on the left (template, sizes, steps, plies, what the
 * engine works out, the zones FEA fills), the repair in 3D across the window with a change shown over it, the change's card with Apply
 * under it, and the CAD assistant on the right. It edits its conversation's repair, the one the repair's FEA page holds (ADR-0235);
 * every change is a typed shape change the API previews (ADR-0151), made the repair's only on Apply. */
export function RepairCadWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <ConversationProvider apiBaseUrl={apiBaseUrl} kind="repair" legacy={legacyRepair} begins={() => draftWaits(tabStorage(), "repair")}>
      <RepairProvider apiBaseUrl={apiBaseUrl} first={EXAMPLE_REPAIR}>
        <RepairCadProvider>
          <RepairCadColumns apiBaseUrl={apiBaseUrl} />
        </RepairCadProvider>
      </RepairProvider>
    </ConversationProvider>
  );
}

function RepairCadColumns({ apiBaseUrl }: { apiBaseUrl: string }) {
  const { id, href } = useConversation();
  const { repair, setValue } = useRepair();
  const keptWords = useKeptWords();
  return (
    <CanvasShell
      foot={REPAIR_UNIT_WORDS[unitsOf(repair)]}
      note={`A change is shown first and made when you apply it. ${keptWords}`.trim()}
      views={{ here: "cad", fea: href(REPAIR_HREF), current: id, apiBaseUrl }}
      kind={`${workspace("cad").title} · Patch repair`}
      title={<input type="text" aria-label="Repair name" value={typeof repair.title === "string" ? repair.title : ""} placeholder="Untitled repair" onChange={(e) => setValue("title", e.target.value)} data-testid="project-name" />}
      status={<RepairCadStatus />}
      tree={<RepairCadRail />}
      stage={<RepairCadStage />}
      assistant={<RepairCadChat />}
    />
  );
}

/** What the repair is at, under its name: the check's word on it, and Send to FEA, which opens the repair's FEA page on this same repair to
 * give it its plies, its adhesive and its load and work it. It waits while a change is shown and not applied, and while the check refuses
 * the repair. */
export function RepairCadStatus() {
  const router = useRouter();
  const { shape, problem, pending } = useRepairCad();
  const { href } = useConversation();
  useEffect(() => { router.prefetch(REPAIR_HREF); }, [router]);
  const held = repairSendHeld(shape, pending.length);
  return (
    <>
      <p className="cv-status" data-testid="cad-status" data-state={shape?.judged?.state ?? "reading"}>{problem ?? repairJudgedWords(shape?.judged ?? null)}</p>
      <div className="cad-send">
        <button type="button" className="studio-button studio-button-primary" data-testid="cad-send-fea" disabled={held !== null || !shape} title={held ?? undefined}
          aria-describedby={held ? "cad-send-held" : undefined} onClick={() => router.push(href(REPAIR_HREF))}>
          Send to FEA <ArrowRight size={14} aria-hidden="true" />
        </button>
        {held && pending.length ? <span id="cad-send-held" className="studio-hint" data-testid="cad-send-held">Apply or discard the change first.</span>
          : held ? <span id="cad-send-held" className="sr-only">{held}</span> : null}
      </div>
    </>
  );
}

// ------------------------------------------------------------------------------------------------------------------ the tree

/** Stages changes made in the tree; the reasons, joined, when the API refuses them. */
function useStageTyped() {
  const { stage } = useRepairCad();
  return async (changes: RepairShapeChange[]): Promise<string | null> => {
    const out = await stage(changes, "you");
    return out.ok ? null : out.reasons.join(" ");
  };
}

/** The repair's tree on the CAD page: the template (its kind), the sizes, the steps one by one, the plies FEA sets, what the engine works
 * out and the zones FEA fills. Every edit but the kind is a typed shape change shown over the repair, applied only by Apply. */
export function RepairCadRail() {
  const { shape, preview, problem } = useRepairCad();
  const after = preview?.shape ?? null;
  return (
    <div className="studio-form ws-rail-panels ws-tree" data-testid="cad-rail">
      <TemplatePanel shape={shape} />
      <StepPanel id="sizes" title="Sizes" step={2} state={!shape ? "none" : shape.judged?.state === "fail" ? "fail" : "pass"} word="set"
        note={shape ? `${boxText(sizeOf(shape, "panel_length")?.value)} × ${boxText(sizeOf(shape, "panel_width")?.value)} ${shape.units.length}` : undefined}>
        {problem ? <p className="studio-alert" role="alert">{problem}</p> : null}
        {shape ? <SizeRows shape={shape} after={after} /> : <p className="studio-hint">Reading the repair…</p>}
        {shape ? <FeatureRows shape={shape} /> : null}
      </StepPanel>
      <StepPanel id="steps" title="Steps" step={3} note={shape ? `${countValue(countOf(shape, "steps")) ?? "–"} steps` : undefined}>
        {shape ? <StepRows shape={shape} after={after} /> : <p className="studio-hint">Reading the repair…</p>}
      </StepPanel>
      <StepPanel id="plies" title="Plies" step={4} open={false} note="Set in FEA">
        {shape ? <PlyLines shape={shape} /> : null}
      </StepPanel>
      <StepPanel id="worked" title="What it makes" step={5} open={false}>
        {shape ? (
          <ul className="ws-tree-lines" data-testid="cad-worked">
            {shape.worked.map((w) => <li key={w.key} data-key={w.key}>{shortLabel(w.label)}: {typeof w.value === "boolean" ? (w.value ? "yes" : "no") : w.value === null ? "–" : `${shown(w.value, 4)}${w.unit ? ` ${w.unit}` : ""}`}</li>)}
          </ul>
        ) : null}
        <p className="studio-hint">Worked out from the sizes and the plies.</p>
      </StepPanel>
      <StepPanel id="zones" title="Zones for FEA" step={6} open={false}>
        {shape?.zones.length ? (
          <ul className="ws-tree-lines" data-testid="cad-zones">
            {shape.zones.map((z) => <li key={z.group}>{z.group[0].toUpperCase()}{z.group.slice(1)}: {z.titles.length} {z.group === "adhesive" ? `zone${z.titles.length === 1 ? "" : "s"}` : `pl${z.titles.length === 1 ? "y" : "ies"}`}</li>)}
          </ul>
        ) : null}
        <p className="studio-hint">FEA gives each a material and solves the slice through the repair.</p>
      </StepPanel>
    </div>
  );
}

/** The template: the kind of repair, flush in a stepped cut or a patch bonded on top over a hole. Changing it is not a size change: the
 * laminate, the damage, the steps, the adhesive, the panel and the load stay; the other kind's own tables are as they were when the
 * repair was last that kind, or come from its example (`changeKind`), as on the repair's FEA page. */
function TemplatePanel({ shape }: { shape: RepairShapeMap | null }) {
  const { repair, changeKind } = useRepair();
  const { pending } = useRepairCad();
  const kind = kindOf(repair);
  return (
    <StepPanel id="template" title="Template" step={1} state="pass" word={kind === "external" ? "on top" : "flush"}>
      <div className="studio-field wing-field">
        <label htmlFor="cad-repair-kind">Kind of repair</label>
        <select id="cad-repair-kind" value={kind} disabled={pending.length > 0} onChange={(e) => changeKind(e.target.value as RepairKind)} data-testid="cad-repair-kind">
          {REPAIR_KINDS.map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}
        </select>
        <span className="studio-hint" data-testid="cad-template-now">{REPAIR_KINDS.find((k) => k.id === kind)?.detail}</span>
      </div>
      {shape?.notes.length ? (
        <details className="cad-notes" data-testid="cad-template-notes">
          <summary className="studio-hint">How the sizes move together</summary>
          {shape.notes.map((n) => <p key={n} className="studio-hint">{n}</p>)}
        </details>
      ) : null}
      {shape?.cannotState.length ? (
        <details className="cad-notes" data-testid="cad-template-cannot">
          <summary className="studio-hint">What the template can&apos;t hold yet</summary>
          <ul className="ws-tree-lines">{shape.cannotState.map((c) => <li key={c}>{c[0].toUpperCase()}{c.slice(1)}</li>)}</ul>
        </details>
      ) : null}
    </StepPanel>
  );
}

/** The repair's sizes: each as the file holds it; typing one and pressing Enter shows the change over the repair. A size the check marks
 * says so; a size a change shown would move shows where it goes. */
function SizeRows({ shape, after }: { shape: RepairShapeMap; after: RepairShapeMap | null }) {
  const { busy } = useRepairCad();
  const send = useStageTyped();
  const marked = markedRows(shape.judged);
  const sizes = SIZE_ORDER.map((k) => sizeOf(shape, k)).filter((s): s is RepairShapeSize => !!s);
  return (
    <div className="cad-sizes" data-testid="cad-sizes">
      {sizes.map((size) => {
        const now = boxText(size.value);
        const changed = after ? sizeOf(after, size.key) : size;
        const next = boxText(changed?.value);
        const moves = !!after && next !== now;
        const label = shortLabel(size.label);
        return (
          <div className="cad-size" key={size.key} data-key={size.key} data-moves={moves} data-state={marked.has(size.label) ? "fail" : "ok"}>
            <label htmlFor={`cad-size-${size.key}`}>{label}</label>
            <ValueBox id={`cad-size-${size.key}`} label={label} value={now} unit={size.unit} disabled={busy} invalid={marked.has(size.label)}
              onCommit={async (typed) => { const read = typedChange(size, typed); return "reason" in read ? read.reason : send([read.change]); }} />
            {moves ? <span className="cad-size-next" data-testid={`cad-next-${size.key}`}>→ {next ? `${next} ${size.unit}` : "none"}</span> : <span />}
          </div>
        );
      })}
    </div>
  );
}

/** The features the kind may have: a flush repair's cover plies, turned off, or on with their angles and how far they reach past the
 * widest cut (none is chosen for the engineer); a patch on top's outline, round or a strip across the panel. */
function FeatureRows({ shape }: { shape: RepairShapeMap }) {
  const { busy } = useRepairCad();
  const send = useStageTyped();
  const [angles, setAngles] = useState("");
  const [overlap, setOverlap] = useState("");
  const [said, setSaid] = useState<string | null>(null);
  const cover = featureOf(shape, "cover"), strip = featureOf(shape, "strip");
  const unit = shape.units.length;
  async function coverOn() {
    const read = typedAngles(angles);
    if (!read) { setSaid("Give the cover plies' angles, lowest first, such as 45 or 45, -45."); return; }
    const m = /^\s*((?:\d+(?:\.\d+)?|\.\d+))\s*(mm|in)?\s*$/i.exec(overlap);
    if (!m || !(Number(m[1]) > 0)) { setSaid("Give how far they reach past the widest cut, such as 12.5."); return; }
    const why = await send([{ action: "feature", feature: "cover", on: true, angles: read, sizes: { cover_overlap: Number(m[1]) }, ...(m[2] ? { unit: m[2].toLowerCase() } : {}) }]);
    setSaid(why);
    if (!why) { setAngles(""); setOverlap(""); }
  }
  if (cover) {
    return (
      <div className="cad-features" data-testid="cad-cover" data-on={cover.on}>
        {cover.on ? (
          <>
            <p className="studio-hint">Cover plies {anglesText(shape.plies.cover ?? [])}, over the filled cut. Their angles are set in FEA.</p>
            <button type="button" className="studio-text-button" disabled={busy} data-testid="cad-cover-off"
              onClick={async () => setSaid(await send([{ action: "feature", feature: "cover", on: false }]))}><X size={13} aria-hidden="true" /> Take the cover plies off</button>
          </>
        ) : (
          <>
            <p className="studio-hint">No cover plies: the patch ends level with the laminate at the widest cut. Add them with their angles and their reach.</p>
            <div className="cad-sizes">
              <div className="cad-size">
                <label htmlFor="cad-cover-angles">Angles, lowest first</label>
                <div className="cad-size-input"><input id="cad-cover-angles" data-testid="cad-cover-angles" value={angles} placeholder="45" disabled={busy} onChange={(e) => setAngles(e.target.value)} /><span className="cad-unit">°</span></div>
                <span />
              </div>
              <div className="cad-size">
                <label htmlFor="cad-cover-overlap">Past the widest cut</label>
                <div className="cad-size-input"><input id="cad-cover-overlap" data-testid="cad-cover-overlap" value={overlap} placeholder="12.5" disabled={busy} onChange={(e) => setOverlap(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void coverOn(); } }} /><span className="cad-unit">{unit}</span></div>
                <button type="button" className="studio-text-button" disabled={busy || !angles.trim() || !overlap.trim()} onClick={() => void coverOn()} data-testid="cad-cover-on"><Plus size={13} aria-hidden="true" /> Show</button>
              </div>
            </div>
          </>
        )}
        {said ? <p className="studio-field-error" role="alert">{said}</p> : null}
      </div>
    );
  }
  if (strip) {
    return (
      <div className="cad-features" data-testid="cad-outline" data-strip={strip.on}>
        <p className="studio-hint">{strip.on ? "The patch is a strip across the panel's whole width, stepped along the load only." : "The patch is round."}</p>
        <button type="button" className="studio-text-button" disabled={busy} data-testid="cad-outline-toggle"
          onClick={async () => setSaid(await send([{ action: "feature", feature: "strip", on: !strip.on }]))}>{strip.on ? "Make it round" : "Make it a strip across the panel"}</button>
        {said ? <p className="studio-field-error" role="alert">{said}</p> : null}
      </div>
    );
  }
  return null;
}

/** The steps: how many and how many plies each, typed; one step added or taken away; and each step from the widest, as the engine places
 * it: how far it reaches from the repair's middle, the patch's plies in it, and the laminate's plies it cuts. */
function StepRows({ shape, after }: { shape: RepairShapeMap; after: RepairShapeMap | null }) {
  const { busy } = useRepairCad();
  const send = useStageTyped();
  const [angles, setAngles] = useState("");
  const [said, setSaid] = useState<string | null>(null);
  const unit = shape.units.length;
  const listed = shape.plies.patch !== null; // a patch whose plies are listed: a new step needs its own angles, none is guessed
  const changed = after && JSON.stringify(after.steps.map((s) => s.radius)) !== JSON.stringify(shape.steps.map((s) => s.radius));
  async function add() {
    const read = angles.trim() ? typedAngles(angles) : null;
    if (angles.trim() && !read) { setSaid("Angles from −90 to 90, separated by commas."); return; }
    const why = await send([{ action: "add_steps", count: 1, ...(read ? { angles: read } : {}) }]);
    setSaid(why);
    if (!why) setAngles("");
  }
  return (
    <div data-testid="cad-steps" data-count={shape.steps.length}>
      <div className="cad-sizes">
        {shape.counts.map((count) => <CountRow key={count.key} count={count} after={after ? countOf(after, count.key) : null} disabled={busy} send={send} />)}
      </div>
      <ol className="ws-tree-lines cad-step-list" data-testid="cad-step-list">
        {shape.steps.map((s) => (
          <li key={s.step} data-testid={`cad-step-${s.step}`}>
            Step {s.step}: {lengthText(s.radius, unit)} from the middle, patch {s.patchPlies.length === 1 ? "ply" : "plies"} {anglesText(s.patchPlies)}
            {s.cuts.length ? `; cuts laminate ${s.cuts.length === 1 ? "ply" : "plies"} ${s.cuts.join(", ")}` : ""}
          </li>
        ))}
      </ol>
      {changed ? <p className="studio-hint" data-testid="cad-steps-changed">The change shown places {after?.steps.length ?? 0} steps: the steps as they are are dashed in the drawing.</p> : null}
      {listed ? (
        <div className="cad-size">
          <label htmlFor="cad-step-angles">New step&apos;s plies</label>
          <div className="cad-size-input"><input id="cad-step-angles" data-testid="cad-step-angles" value={angles} placeholder="0, 45" disabled={busy} onChange={(e) => setAngles(e.target.value)} /><span className="cad-unit">°</span></div>
          <span />
        </div>
      ) : null}
      <div className="chat-chips">
        <button type="button" className="studio-text-button" disabled={busy} data-testid="cad-step-add" onClick={() => void add()}><Plus size={13} aria-hidden="true" /> Add a step</button>
        <button type="button" className="studio-text-button" disabled={busy || shape.steps.length <= 1} data-testid="cad-step-remove"
          onClick={async () => setSaid(await send([{ action: "remove_steps", count: 1 }]))}><Minus size={13} aria-hidden="true" /> Take one away</button>
      </div>
      {said ? <p className="studio-field-error" role="alert">{said}</p> : null}
    </div>
  );
}

function CountRow({ count, after, disabled, send }: { count: RepairShapeCount; after: RepairShapeCount | null; disabled: boolean; send(changes: RepairShapeChange[]): Promise<string | null> }) {
  const now = boxText(countValue(count));
  const next = after ? boxText(countValue(after)) : now;
  const label = shortLabel(count.label);
  return (
    <div className="cad-size" data-key={count.key} data-moves={next !== now}>
      <label htmlFor={`cad-count-${count.key}`} title={count.chosen?.reason}>{label}</label>
      <ValueBox id={`cad-count-${count.key}`} label={label} value={now} unit="" disabled={disabled}
        onCommit={async (typed) => { const read = typedCount(count, typed); return "reason" in read ? read.reason : send([read.change]); }} />
      {next !== now ? <span className="cad-size-next" data-testid={`cad-next-${count.key}`}>→ {next}</span> : count.value === null && count.chosen ? <span className="cad-size-chosen">unless said</span> : <span />}
    </div>
  );
}

/** The plies, as FEA sets them: the laminate's from its bottom face, the patch's, and the cover's. */
function PlyLines({ shape }: { shape: RepairShapeMap }) {
  const { laminate, patch, patchChosen, cover } = shape.plies;
  return (
    <>
      <ul className="ws-tree-lines" data-testid="cad-plies">
        <li>Laminate: {anglesText(laminate)}, from the bottom face</li>
        <li>Patch: {patch ? anglesText(patch) : patchChosen ? `${anglesText(patchChosen)}, the plies the steps remove` : "–"}</li>
        {cover ? <li>Cover: {anglesText(cover)}</li> : null}
      </ul>
      <p className="studio-hint">The plies, their material and the adhesive are set in FEA. The thickness comes from them, so it is not a size here.</p>
    </>
  );
}

// ------------------------------------------------------------------------------------------------------------------ the stage

const SLIDE_MS = 220; // a slider that has stood still this long is taken

/** The steps' length on a slider under the model: each place it stands is shown over the repair as a change, in the place of the last, and
 * worked by hand; nothing changes until it is applied. What the shape's check or the template refuses is said, and the slider goes back. */
function StepLength({ onSaid }: { onSaid: (words: string | null) => void }) {
  const { shape, preview, pending, stage, discard, busy } = useRepairCad();
  const held = stepSpan(shape, repairSketch(shape)), now = stepSpan(preview?.shape ?? shape, repairSketch(preview?.shape ?? shape))?.value ?? held?.value ?? null;
  const [at, setAt] = useState<number | null>(null), say = useRef(onSaid);
  say.current = onSaid;
  useEffect(() => { setAt(null); }, [now]);
  const step = held?.step ?? 1, was = held?.value ?? null;
  useEffect(() => {
    if (at === null || busy) return; // the change before it is still on its way
    const timer = window.setTimeout(() => {
      const only = pending.length === 1 ? pending[0].change : null;
      if (at === was && only?.action === "set" && only.size === "step_length") { say.current(null); discard(); return; } // back where it was: no change is left
      void stage([stepChange(at, step)], "you", null, true).then((out) => { say.current(out.ok ? null : out.reasons.join(" ")); if (!out.ok) setAt(null); });
    }, SLIDE_MS);
    return () => window.clearTimeout(timer);
  }, [at, busy, step, was, pending, stage, discard]);
  if (!held || now === null) return null;
  const value = at ?? now;
  return <StageSlider label="Step length" min={held.min} max={Math.max(held.max, now)} step={held.step} value={value} said={lengthText(value, held.unit)} onMove={(v) => setAt(v === now ? null : v)} testId="cad-step-slider" />;
}

/** The centre of the repair's CAD page: the repair in 3D (the panel seen through, the patch step by step, the cover plies), and a change
 * shown over it with the repair as it is dashed; the change's card, with Apply, under it. */
export function RepairCadStage() {
  const { shape, preview, worked, problem, reading, stage, busy } = useRepairCad();
  const { answer, stale, empty, restart, solve, solveStale } = useRepair();
  const [slid, setSlid] = useState<string | null>(null);
  const canvas = useCanvasSlots();
  const now = repairSketch(shape);
  const after = preview ? repairSketch(preview.shape) : null;
  const drawn = after ?? now;
  const hand = after ? worked : answer && !stale ? answer : null, rows = hand ? repairRows(hand.report) : [];
  // the handles stand on the repair drawn, on the laminate's top face as drawn: the change shown, or the repair as it is (ADR-0155 amendment 1)
  const base = preview ? preview.shape : shape;
  const list = base && drawn ? repairHandles(base, drawn, drawn.thickness * thicknessScale(drawn)) : [];
  const { props: handles, dragged, said } = useHandles(list, busy, async (handle, value) => {
    const out = await stage([repairDragChange(handle, value)], "you");
    return out.ok ? null : out.reasons.join(" ");
  });
  const [look, setLook] = useState<{ view: FitView; n: number }>({ view: "home", n: 0 });
  return (
    <section className="studio-output" data-testid="cad-stage">
      {drawn && shape ? (
        <div className="studio-panel" data-testid="cad-part" data-preview={after ? "shown" : "none"} data-dragging={dragged?.key ?? "none"}>
          {canvas ? null : <h3>The repair</h3>}
          <RepairCanvas sketch={drawn} ghost={after ? now : null} handles={handles} drag={dragged} look={look} />
          <Slot name="view">
            <div className="st-view"><StageTools><ViewButton views={["home", "section", "top"] as const} onLook={(view) => setLook((v) => ({ view, n: v.n + 1 }))} /></StageTools></div>
          </Slot>
          <Slot name="answer">
            <div className="band-answer" data-testid="cad-part-card">
              <h2>{(preview?.shape ?? shape).kind === "external" ? "A patch on top" : "A flush patch"}</h2>
              <p className="band-note" data-testid="cad-part-words">{repairWords(preview?.shape ?? shape)}</p>
              {rows.length ? <dl className="band-rows" data-testid="cad-part-summary">{rows.map((r) => <div key={r.is}><dt>{r.is}</dt><dd>{r.value}</dd></div>)}</dl> : null}
              {solve && (solveStale || after) ? <p className="band-note" data-testid="cad-slice-old">The slice was solved for the repair as it was. Solve it again in FEA{after ? " once the change is made" : ""}.</p> : null}
              <RepairChangeCard />
              {slid ? <p className="studio-field-error" role="alert" data-testid="cad-slide-refused">{slid}</p> : null}
              {said ? <p className="studio-field-error" role="alert" data-testid="cad-drag-refused">{said}</p> : null}
            </div>
          </Slot>
          <StageSliders><StepLength onSaid={setSlid} /></StageSliders>
          {after ? <StageHint>Dashed: the repair as it is now</StageHint> : <StageHint><span data-testid="cad-handles-hint">{handles ? "Drag a dot to change a size, drag beside it to turn" : "Drag to turn, scroll to zoom"}</span></StageHint>}
        </div>
      ) : (
        <div className="studio-empty" data-testid="cad-empty">
          <h3>{reading ? "Reading the repair…" : empty ? "No repair yet" : "The repair can't be drawn yet"}</h3>
          {empty && !reading ? <><p>State it in the chat, or start from an example and change its sizes.</p>
            <button type="button" className="studio-button" onClick={restart} data-testid="cad-repair-example">Start from the example</button></> : null}
          {problem ? <p className="studio-alert" role="alert">{problem}</p> : null}
          {shape && !reading ? <p>Give it a panel, a damage diameter and its steps under Sizes, or tell the assistant.</p> : null}
        </div>
      )}
    </section>
  );
}

/** The change shown over the repair: one line a change as the API made it, what the engine works out before and after, what the check says
 * of the repair as changed, and Apply, which makes it the repair; or what the last Apply did. */
export function RepairChangeCard() {
  const { shape, preview, pending, apply, discard, busy, note, setNote } = useRepairCad();
  if (!preview || !pending.length) {
    return note ? <p className={note.tone === "problem" ? "studio-alert" : "ws-step-done"} role={note.tone === "problem" ? "alert" : "status"}
      data-testid={note.tone === "problem" ? "cad-problem" : "cad-done"}>{note.words}</p> : null;
  }
  const ok = repairApplicable(preview);
  const rows = workedRows(shape, preview.shape);
  return (
    <div className="ws-step-card cad-change" data-state={ok ? "read" : "refused"} data-testid="cad-change">
      <p className="ws-step-name"><strong>{pending.length === 1 ? "A change" : `${pending.length} changes`}, shown over the repair</strong></p>
      <ul className="ws-tree-lines" data-testid="cad-change-lines">{preview.done.map((line) => <li key={line}>{line}</li>)}</ul>
      {rows.length ? (
        <table className="studio-table cad-change-table" data-testid="cad-change-worked">
          <thead><tr><th scope="col">Worked out</th><th scope="col">Now</th><th scope="col">Changed</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.key}><th scope="row">{r.label}</th><td>{r.before}</td><td>{r.after}</td></tr>)}</tbody>
        </table>
      ) : null}
      <p data-testid="cad-change-judged" data-state={preview.judged.state}>{repairJudgedWords(preview.judged)}</p>
      {ok ? <p className="chat-note">Nothing changes until you apply it.</p> : null}
      <div className="chat-chips">
        <button type="button" data-testid="cad-apply" disabled={!ok || busy} onClick={() => { setNote(null); apply(); }}><Check size={14} aria-hidden="true" /> Apply</button>
        <button type="button" data-testid="cad-discard" disabled={busy} onClick={() => { discard(); setNote({ tone: "done", words: "Put away; nothing changed." }); }}><X size={14} aria-hidden="true" /> Discard</button>
      </div>
    </div>
  );
}
