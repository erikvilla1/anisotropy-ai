"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { ArrowRight, Check, Plus, X } from "lucide-react";
import { markedRows } from "@/lib/cad-shape";
import { lengthText, percentText, sizeOf, summaryRows, typedAt, typedChange, wingApplicable, wingDragChange, wingHandles, wingJudgedWords, wingSendHeld,
  wingSketch, wingWords, type WingRib, type WingShapeChange, type WingShapeMap, type WingSize } from "@/lib/cad-wing";
import { unitsOf } from "@/lib/wing";
import { WING_HREF, workspace } from "@/lib/workspaces";
import { ProjectTalk } from "./conversation";
import { CanvasShell } from "./canvas-shell";
import { Slot, useCanvasSlots } from "./canvas-slots";
import { LookFrom, StageHint, StageTools, type Look } from "./stage-tools";
import { WingCadChat } from "./cad-wing-chat";
import { useWingCad, WingCadProvider } from "./cad-wing-context";
import { ValueBox } from "./cad-value-box";
import { useHandles } from "./use-handles";
import { StepPanel } from "./panels/step-panel";
import { useWing, WingProvider } from "./wing-context";
import { WingHistoryPanel } from "./wing-history";

/** The wing in 3D loads only in the browser, after the page, as the coupon's sketch does (components/studio/sketch.tsx): three.js stays
 * off the path that hydrates the page and shows the check's word on the wing, which on a slow machine it held for seconds. */
const WingCanvas = dynamic(() => import("@/components/studio/wing-canvas").then((module) => module.WingCanvas), {
  ssr: false,
  loading: () => <div className="studio-scene-loading" role="status">Loading the 3D view…</div>,
});

const shortLabel = (size: WingSize) => size.label.replace(/\s*\(.*\)$/, "");
const share = (size: WingSize) => size.unit === "share of the chord";
/** The size as the tree writes it in its box: a share of the chord in % of it, a length as the file holds it, the airfoil by its name. */
function boxText(size: WingSize | null | undefined): string {
  if (!size || size.value === null) return "";
  if (typeof size.value === "string") return size.value.replace(/^naca[-\s]*/i, "");
  return share(size) ? percentText(size.value).replace(" %", "") : String(size.value);
}
const unitWord = (size: WingSize, unit: string) => (share(size) ? "% chord" : size.key === "airfoil" ? "NACA" : unit);

/** The wing on the CAD page (ADR-0156) in layout D (ADR-0134): its tree on the left (template, sizes, ribs, zones FEA fills, history), the
 * wing in 3D across the window with a change shown over it, the change's card with Apply under it, and the CAD assistant on the right. It
 * edits the same wing project FEA's wing page opens (ADR-0122); every change is a typed shape change the API previews (ADR-0150), kept as
 * a version only on Apply. */
export function WingCadWorkspace({ apiBaseUrl }: { apiBaseUrl: string }) {
  return (
    <WingProvider apiBaseUrl={apiBaseUrl}>
      <WingCadProvider>
        <WingCadColumns />
      </WingCadProvider>
    </WingProvider>
  );
}

function WingCadColumns() {
  const { apiBaseUrl, project, kept, wing, setValue } = useWing();
  return (
    <CanvasShell
      foot={unitsOf(wing) === "US" ? "Units in, lb, ksi" : "Units m, N, MPa"}
      note="A change is shown first and made when you apply it."
      views={{ here: "cad", fea: WING_HREF, current: kept ? project.id : null, apiBaseUrl }}
      kind={`${workspace("cad").title} · Wing`}
      title={<input type="text" aria-label="Wing name" value={typeof wing.title === "string" ? wing.title : ""} placeholder="Untitled wing" onChange={(e) => setValue("title", e.target.value)} data-testid="project-name" />}
      status={<WingCadStatus />}
      tree={<WingCadRail />}
      stage={<WingCadStage />}
      assistant={<ProjectTalk apiBaseUrl={apiBaseUrl} kind="wing" id={kept ? project.id : null}><WingCadChat /></ProjectTalk>}
    />
  );
}

/** What the wing is at, under its name: the check's word on it, and Send to FEA, which opens the wing's FEA page on this same wing to give it
 * plies, a material and loads and check it. It waits while a change is shown and not applied, and while the check refuses the wing. */
export function WingCadStatus() {
  const router = useRouter();
  const { shape, problem, pending } = useWingCad();
  useEffect(() => { router.prefetch(WING_HREF); }, [router]);
  const held = wingSendHeld(shape, pending.length);
  return (
    <>
      <p className="cv-status" data-testid="cad-status" data-state={shape?.judged?.state ?? "reading"}>{problem ?? wingJudgedWords(shape?.judged ?? null)}</p>
      <div className="cad-send">
        <button type="button" className="studio-button studio-button-primary" data-testid="cad-send-fea" disabled={held !== null || !shape} title={held ?? undefined}
          aria-describedby={held ? "cad-send-held" : undefined} onClick={() => router.push(WING_HREF)}>
          Send to FEA <ArrowRight size={14} aria-hidden="true" />
        </button>
        {held && pending.length ? <span id="cad-send-held" className="studio-hint" data-testid="cad-send-held">Apply or discard the change first.</span>
          : held ? <span id="cad-send-held" className="sr-only">{held}</span> : null}
      </div>
    </>
  );
}

// ------------------------------------------------------------------------------------------------------------------ the tree

/** The wing's tree on the CAD page: the template, the sizes, the ribs one by one, the zones FEA fills and the history. Every edit here
 * is a typed shape change shown over the wing, applied only by Apply. */
export function WingCadRail() {
  const { shape, preview, problem } = useWingCad();
  const after = preview?.shape ?? null;
  const caps = shape?.features.find((f) => f.id === "spar_caps") ?? null;
  return (
    <div className="studio-form ws-rail-panels ws-tree" data-testid="cad-rail">
      <StepPanel id="template" title="Template" step={1} state="pass" word="wing">
        <p className="studio-hint" data-testid="cad-template-now">A straight wing: one chord and one airfoil from the root to the tip, a front and a rear spar, and ribs.</p>
        {shape?.notes.length ? (
          <details className="cad-notes" data-testid="cad-template-notes">
            <summary className="studio-hint">How the sizes move together</summary>
            {shape.notes.map((n) => <p key={n} className="studio-hint">{n}</p>)}
          </details>
        ) : null}
      </StepPanel>
      <StepPanel id="sizes" title="Sizes" step={2} state={!shape ? "none" : shape.judged?.state === "fail" ? "fail" : shape.judged?.state === "warn" ? "warn" : "pass"} word="set"
        note={shape ? `${boxText(sizeOf(shape, "half_span"))} × ${boxText(sizeOf(shape, "chord"))} ${shape.units.length}` : undefined}>
        {problem ? <p className="studio-alert" role="alert">{problem}</p> : null}
        {shape ? <SizeRows shape={shape} after={after} keys={shape.sizes.map((s) => s.key).filter((k) => k !== "rib_spacing")} /> : <p className="studio-hint">Reading the wing…</p>}
        {shape ? <p className="studio-hint" data-testid="cad-caps-note">{caps?.on ? "Spar caps: their widths are sizes here; they are added or taken away on the Layup step in FEA, with their plies."
          : "No spar caps: they are added on the Layup step in FEA, with their plies; their widths are then sizes here."}</p> : null}
      </StepPanel>
      <StepPanel id="ribs" title="Ribs" step={3} note={shape ? (shape.ribs?.ribs.length ? `${shape.ribs.ribs.length} ribs` : "none") : undefined}>
        {shape ? <RibRows shape={shape} after={after} /> : <p className="studio-hint">Reading the wing…</p>}
      </StepPanel>
      <StepPanel id="zones" title="Zones for FEA" step={4}>
        {shape?.zones.length ? (
          <ul className="ws-tree-lines" data-testid="cad-zones">
            {shape.zones.map((z, i) => <li key={`${z.part}-${i}`}>{z.title}: {z.start !== null && z.end !== null ? `${percentText(z.start)} to ${percentText(z.end)} of the half span` : "a stretch of the half span"}</li>)}
          </ul>
        ) : <p className="studio-hint" data-testid="cad-zones">One layup a part, root to tip. Zones of their own plies are added in FEA.</p>}
        <p className="studio-hint">FEA fills the skins, the spar webs and the ribs with plies and a material.</p>
      </StepPanel>
      <WingHistoryPanel step={5} />
    </div>
  );
}

/** Stages changes typed in the tree; the reasons, joined, when the API refuses them. */
function useStageTyped() {
  const { stage } = useWingCad();
  return async (changes: WingShapeChange[]): Promise<string | null> => {
    const out = await stage(changes, "you");
    return out.ok ? null : out.reasons.join(" ");
  };
}

/** The wing's sizes: each as the file holds it, the spars in % of the chord; typing one and pressing Enter shows the change over the wing.
 * A size the check marks says so; a size a change shown would move shows where it goes. */
function SizeRows({ shape, after, keys }: { shape: WingShapeMap; after: WingShapeMap | null; keys: string[] }) {
  const { busy } = useWingCad();
  const send = useStageTyped();
  const marked = markedRows(shape.judged);
  const unit = shape.units.length;
  return (
    <div className="cad-sizes" data-testid="cad-sizes">
      {keys.map((key) => sizeOf(shape, key)).filter((s): s is WingSize => !!s).map((size) => {
        const now = boxText(size);
        const next = after ? boxText(sizeOf(after, size.key)) : now;
        const moves = !!after && next !== now;
        return (
          <div className="cad-size" key={size.key} data-key={size.key} data-moves={moves} data-state={marked.has(size.label) ? "fail" : "ok"}>
            <label htmlFor={`cad-size-${size.key}`} title={size.derived ?? size.rule ?? undefined}>{shortLabel(size)}</label>
            <ValueBox id={`cad-size-${size.key}`} label={shortLabel(size)} value={now} unit={unitWord(size, unit)} disabled={busy} invalid={marked.has(size.label)}
              onCommit={async (typed) => {
                const read = typedChange(size, share(size) && /^\s*(?:\d+(?:\.\d+)?|\.\d+)\s*$/.test(typed) ? `${typed} %` : typed);
                return "reason" in read ? read.reason : send([read.change]);
              }} />
            {moves ? <span className="cad-size-next" data-testid={`cad-next-${size.key}`}>→ {next || "none"} {next ? unitWord(size, unit) : ""}</span>
              : size.derived ? <span className="cad-size-chosen">derived</span> : <span />}
          </div>
        );
      })}
    </div>
  );
}

/** The ribs one by one from the root (ADR-0150: a list of places, so each can be moved): the root's and the tip's stay; an inner rib can be
 * moved by typing its place or taken away; a rib can be added anywhere between; the spacing, while they are placed by one, can be typed. */
function RibRows({ shape, after }: { shape: WingShapeMap; after: WingShapeMap | null }) {
  const { busy } = useWingCad();
  const send = useStageTyped();
  const [adding, setAdding] = useState("");
  const [said, setSaid] = useState<string | null>(null);
  const unit = shape.ribs?.unit || shape.units.length;
  const ribs = shape.ribs?.ribs ?? [];
  const spacing = sizeOf(shape, "rib_spacing");
  const changed = after && JSON.stringify(after.ribs?.ribs.map((r) => r.fraction) ?? []) !== JSON.stringify(ribs.map((r) => r.fraction));
  async function add() {
    const at = typedAt(adding);
    if (!at) { setSaid("Type a place along the half span: a length from the root, or a % of the half span."); return; }
    const why = await send([{ action: "add_rib", ...at }]);
    setSaid(why);
    if (!why) setAdding("");
  }
  if (!ribs.length) {
    return (
      <div data-testid="cad-ribs" data-count={0}>
        <p className="studio-hint">No ribs. Give them a spacing: one at the root, one every spacing outboard, and one at the tip.</p>
        <div className="cad-sizes">
          <div className="cad-size">
            <label htmlFor="cad-rib-spacing-new">Every</label>
            <ValueBox id="cad-rib-spacing-new" label="Rib spacing" value="" unit={unit} disabled={busy} onCommit={async (typed) => {
              const at = typedAt(typed);
              return at ? send([{ action: "feature", feature: "ribs", on: true, sizes: { rib_spacing: at.at }, ...(at.unit ? { unit: at.unit } : {}) }]) : "Type a length.";
            }} />
            <span />
          </div>
        </div>
        {changed ? <p className="studio-hint" data-testid="cad-ribs-changed">The change shown places {after?.ribs?.ribs.length ?? 0} ribs.</p> : null}
      </div>
    );
  }
  return (
    <div data-testid="cad-ribs" data-count={ribs.length}>
      {spacing ? <SizeRows shape={shape} after={after} keys={["rib_spacing"]} /> : (
        <div className="cad-sizes">
          <p className="studio-hint">Placed one by one. A spacing places them evenly again.</p>
          <div className="cad-size">
            <label htmlFor="cad-rib-spacing-new">Space evenly every</label>
            <ValueBox id="cad-rib-spacing-new" label="Rib spacing" value="" unit={unit} disabled={busy} onCommit={async (typed) => {
              const at = typedAt(typed);
              return at ? send([{ action: "set", size: "rib_spacing", value: at.at, ...(at.unit ? { unit: at.unit } : {}) }]) : "Type a length.";
            }} />
            <span />
          </div>
        </div>
      )}
      <div className="cad-sizes">
        {ribs.map((r) => <RibRow key={r.rib} rib={r} unit={unit} disabled={busy} send={send} />)}
      </div>
      {changed ? <p className="studio-hint" data-testid="cad-ribs-changed">The change shown moves the ribs: dashed in the drawing.</p> : null}
      <div className="cad-size">
        <label htmlFor="cad-rib-add">Add a rib at</label>
        <div className="cad-size-input">
          <input id="cad-rib-add" data-testid="cad-rib-add" value={adding} placeholder={unit === "m" ? "1.2 m" : `48 ${unit}`} disabled={busy}
            onChange={(e) => setAdding(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void add(); } }} />
          <span className="cad-unit">{unit}</span>
        </div>
        <button type="button" className="studio-text-button" disabled={busy || !adding.trim()} onClick={() => void add()} data-testid="cad-rib-add-show"><Plus size={13} aria-hidden="true" /> Show</button>
      </div>
      {said ? <p className="studio-field-error" role="alert">{said}</p> : null}
      <button type="button" className="studio-text-button" disabled={busy} data-testid="cad-ribs-off"
        onClick={async () => setSaid(await send([{ action: "feature", feature: "ribs", on: false }]))}><X size={13} aria-hidden="true" /> Take the ribs away</button>
    </div>
  );
}

function RibRow({ rib, unit, disabled, send }: { rib: WingRib; unit: string; disabled: boolean; send(changes: WingShapeChange[]): Promise<string | null> }) {
  const fixed = rib.where !== null;
  return (
    <div className="cad-size" data-testid={`cad-rib-${rib.rib}`} data-where={rib.where ?? "inner"}>
      <label htmlFor={`cad-rib-at-${rib.rib}`}>Rib {rib.rib}{rib.where ? `, ${rib.where}` : ""}</label>
      {fixed ? <span className="cad-size-chosen">{rib.at !== null ? lengthText(rib.at, unit) : percentText(rib.fraction)}</span> : (
        <ValueBox id={`cad-rib-at-${rib.rib}`} label={`Rib ${rib.rib} from the root`} value={rib.at !== null ? String(rib.at) : ""} unit={unit} disabled={disabled}
          onCommit={async (typed) => { const at = typedAt(typed); return at ? send([{ action: "move_rib", rib: rib.rib, ...at }]) : "Type a length from the root, or a % of the half span."; }} />
      )}
      {fixed ? <span /> : (
        <button type="button" className="studio-text-button" disabled={disabled} aria-label={`Remove rib ${rib.rib}`} data-testid={`cad-rib-remove-${rib.rib}`}
          onClick={() => void send([{ action: "remove_rib", rib: rib.rib }])}><X size={13} aria-hidden="true" /> Remove</button>
      )}
    </div>
  );
}

// ------------------------------------------------------------------------------------------------------------------ the stage

/** The centre of the wing's CAD page: the wing in 3D (the skin seen through, the spar webs, the ribs), and a change shown over it with the
 * wing as it is dashed; the change's card, with Apply, under it. */
export function WingCadStage() {
  const { shape, preview, problem, reading, stage, busy } = useWingCad();
  const canvas = useCanvasSlots();
  const [look, setLook] = useState<Look>({ view: "home", n: 0 });
  const now = wingSketch(shape);
  const after = preview ? wingSketch(preview.shape) : null;
  const shown = after ?? now;
  const worked = shape?.summary ? summaryRows(shape.summary, shape.summary) : []; // the hand calculation of the wing as it is, a row a value
  // the handles stand on the wing drawn: the change shown, or the wing as it is (ADR-0155 amendment 1)
  const base = preview ? preview.shape : shape;
  const { props: handles, dragged, said } = useHandles(base && shown ? wingHandles(base, shown) : [], busy, async (handle, value) => {
    const out = await stage([wingDragChange(handle, value)], "you");
    return out.ok ? null : out.reasons.join(" ");
  });
  return (
    <section className="studio-output" data-testid="cad-stage">
      {shown && shape ? (
        <div className="studio-panel" data-testid="cad-part" data-preview={after ? "shown" : "none"} data-dragging={dragged?.key ?? "none"}>
          {canvas ? null : <h3>The wing</h3>}
          <WingCanvas sketch={shown} look={look} ghost={after ? now : null} handles={handles} drag={dragged} />
          <Slot name="view"><div className="st-view"><StageTools><LookFrom setLook={setLook} /></StageTools></div></Slot>
          <Slot name="answer">
            <div className="band-answer" data-testid="cad-part-card">
              <h2>A straight wing</h2>
              <p className="band-note" data-testid="cad-part-words">{wingWords(preview?.shape ?? shape)}</p>
              {!after && worked.length ? <dl className="band-rows" data-testid="cad-part-summary">{worked.map((r) => <div key={r.label}><dt>{r.label}</dt><dd>{r.before}</dd></div>)}</dl> : null}
              <WingChangeCard />
              {said ? <p className="studio-field-error" role="alert" data-testid="cad-drag-refused">{said}</p> : null}
            </div>
          </Slot>
          {after ? <StageHint>Dashed: the wing as it is now</StageHint>
            : <StageHint><span data-testid="cad-handles-hint">{handles ? "Drag a dot to change a size, a spar or a rib" : "Drag to turn, scroll to zoom"}</span></StageHint>}
        </div>
      ) : (
        <div className="studio-empty" data-testid="cad-empty">
          <h3>{reading ? "Reading the wing…" : "The wing can't be drawn yet"}</h3>
          {problem ? <p className="studio-alert" role="alert">{problem}</p> : null}
          {shape && !reading ? <p>Give it a half span, a chord and its spars under Sizes, or tell the assistant.</p> : null}
        </div>
      )}
      {shown && shape ? null : <Slot name="answer"><WingChangeCard /></Slot>}
    </section>
  );
}

/** The change shown over the wing: one line a change as the API made it, what the API notes it leaves alone, the hand calculation before
 * and after, what the check says of the wing as changed, and Apply, which keeps it as a version; or what the last Apply did. */
export function WingChangeCard() {
  const { preview, pending, apply, discard, busy, note, setNote } = useWingCad();
  if (!preview || !pending.length) {
    return note ? <p className={note.tone === "problem" ? "studio-alert" : "ws-step-done"} role={note.tone === "problem" ? "alert" : "status"}
      data-testid={note.tone === "problem" ? "cad-problem" : "cad-done"}>{note.words}</p> : null;
  }
  const ok = wingApplicable(preview);
  const rows = summaryRows(preview.before, preview.after);
  return (
    <div className="ws-step-card cad-change" data-state={ok ? "read" : "refused"} data-testid="cad-change">
      <p className="ws-step-name"><strong>{pending.length === 1 ? "A change" : `${pending.length} changes`}, shown over the wing</strong></p>
      <ul className="ws-tree-lines" data-testid="cad-change-lines">{preview.done.map((line) => <li key={line}>{line}</li>)}</ul>
      {preview.notes.length ? <ul className="ws-tree-lines studio-hint" data-testid="cad-change-notes">{preview.notes.map((n) => <li key={n}>{n}</li>)}</ul> : null}
      {rows.length ? (
        <table className="studio-table cad-change-table" data-testid="cad-change-summary">
          <thead><tr><th scope="col">Hand calculation</th><th scope="col">Now</th><th scope="col">Changed</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.label} data-moves={r.before !== r.after}><th scope="row">{r.label}</th><td>{r.before}</td><td>{r.after}</td></tr>)}</tbody>
        </table>
      ) : null}
      <p data-testid="cad-change-judged" data-state={preview.judged.state}>{wingJudgedWords(preview.judged)}</p>
      {ok ? <p className="chat-note">Nothing changes until you apply it.</p> : null}
      <div className="chat-chips">
        <button type="button" data-testid="cad-apply" disabled={!ok || busy} onClick={() => { setNote(null); apply(); }}><Check size={14} aria-hidden="true" /> Apply</button>
        <button type="button" data-testid="cad-discard" disabled={busy} onClick={() => { discard(); setNote({ tone: "done", words: "Put away; nothing changed." }); }}><X size={14} aria-hidden="true" /> Discard</button>
      </div>
    </div>
  );
}
