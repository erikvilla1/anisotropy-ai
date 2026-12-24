"use client";

import { useState } from "react";
import Link from "next/link";
import { Check, Plus, X } from "lucide-react";
import { classChanges, classWords, markedRows, shownSize, type ShapeFeature, type ShapeSize } from "@/lib/cad-shape";
import { JOINT_CAD_HREF, REPAIR_CAD_HREF, WING_CAD_HREF } from "@/lib/workspaces";
import { useProject } from "@/components/studio/project-context";
import { HistoryTab } from "./history-tab";
import { useCad } from "./cad-context";
import { StepPanel } from "./panels/step-panel";

const NUMBER = /^\s*(?:\d+(?:\.\d+)?|\.\d+)\s*$/;
const shortLabel = (size: ShapeSize) => size.label.replace(/\s*\(.*\)$/, "");
const unitWord = (size: ShapeSize) => (size.unit === "deg" ? "°" : size.unit);

/** The templates a part starts from on the CAD page (ADR-0149): a coupon, a flat plate where plates are offered (ADR-0089 amendment 7), and
 * a wing, which is a project of its own (ADR-0122) shaped on its own CAD page (ADR-0156). */
export function TemplatePick({ big = false }: { big?: boolean }) {
  const { plates } = useProject();
  const { startTemplate } = useCad();
  const cards = [
    { id: "coupon" as const, title: "Coupon", detail: "A test coupon for ASTM D3039: length, width and the length each grip holds." },
    ...(plates ? [{ id: "plate" as const, title: "Flat plate", detail: "A flat laminate plate: length, width, and a hole at its centre or tabs at its ends." }] : []),
  ];
  return (
    <div className={big ? "cad-templates cad-templates-big" : "cad-templates"} data-testid={big ? "cad-template-cards" : "cad-template-list"}>
      {cards.map((c) => (
        <button key={c.id} type="button" className="cad-template" data-template={c.id} data-testid={`cad-template-${c.id}`} onClick={() => startTemplate(c.id)}>
          <strong>{c.title}</strong><span>{c.detail}</span>
        </button>
      ))}
      <Link className="cad-template" href={WING_CAD_HREF} data-template="wing" data-testid="cad-template-wing">
        <strong>Wing</strong><span>A straight composite wing: half span, chord, airfoil, two spars and ribs you can place one by one.</span>
      </Link>
      <Link className="cad-template" href={REPAIR_CAD_HREF} data-template="repair" data-testid="cad-template-repair">
        <strong>Patch repair</strong><span>A stepped patch repair in a laminate panel: flush in a stepped cut or bonded on top, its hole, steps, overlap and bondline.</span>
      </Link>
      <Link className="cad-template" href={JOINT_CAD_HREF} data-template="joint" data-testid="cad-template-joint">
        <strong>Bonded joint</strong><span>Two parts bonded along a lap: single, stepped or double, its overlap, the parts&apos; thicknesses and the bondline.</span>
      </Link>
    </div>
  );
}

/** The CAD page's tree (ADR-0149): the template, the part's sizes, its features, the zones FEA fills, and the history of its versions.
 * Every edit here is a typed shape change shown over the part, applied only by Apply. */
export function CadRail() {
  const { project } = useProject();
  const { shape, preview, problem } = useCad();
  if (project.analysis === "none") {
    return (
      <div className="studio-form ws-rail-panels ws-tree" data-testid="cad-rail">
        <StepPanel id="template" title="Template" step={1} note="pick one">
          <p className="studio-hint">Start from a part and change its sizes. The plies, supports and loads are set in FEA afterwards.</p>
          <TemplatePick />
        </StepPanel>
      </div>
    );
  }
  const after = preview?.shape ?? null;
  return (
    <div className="studio-form ws-rail-panels ws-tree" data-testid="cad-rail">
      <StepPanel id="template" title="Template" step={1} state="pass" word={shape?.template === "plate" ? "flat plate" : "coupon"}>
        <p className="studio-hint" data-testid="cad-template-now">{shape?.template === "plate" ? "A flat plate" : "A coupon"}{shape?.test ? `, ${shape.test}` : ""}.</p>
        {(shape?.notes ?? []).map((n) => <p key={n} className="studio-hint">{n}</p>)}
        <p className="studio-hint"><Link href={WING_CAD_HREF} data-testid="cad-open-wing">Shape a wing instead</Link> · <Link href={REPAIR_CAD_HREF} data-testid="cad-open-repair">a patch repair</Link> · <Link href={JOINT_CAD_HREF} data-testid="cad-open-joint">a bonded joint</Link></p>
      </StepPanel>
      <StepPanel id="sizes" title="Sizes" step={2} state={!shape ? "none" : shape.judged?.state === "fail" ? "fail" : shape.judged?.state === "warn" ? "warn" : "pass"}
        word="set">
        {problem ? <p className="studio-alert" role="alert">{problem}</p> : null}
        {shape ? <SizeRows sizes={shape.sizes} after={after?.sizes ?? null} marked={markedRows(shape.judged)} features={shape.features} /> : <p className="studio-hint">Reading the part…</p>}
        {shape?.standard ? <StandardSizes /> : null}
      </StepPanel>
      {shape && shape.features.length ? (
        <StepPanel id="features" title="Features" step={3}>
          {shape.features.map((f) => <FeatureRow key={f.id} feature={f} sizes={shape.sizes} after={after?.features.find((a) => a.id === f.id) ?? null} />)}
        </StepPanel>
      ) : null}
      <StepPanel id="zones" title="Zones for FEA" step={shape?.features.length ? 4 : 3}>
        <ul className="ws-tree-lines" data-testid="cad-zones">{(shape?.zones ?? []).map((z) => <li key={z}>{z}</li>)}</ul>
        <p className="studio-hint">FEA fills each zone with plies and a material.</p>
      </StepPanel>
      <StepPanel id="history" title="History" open={false}>
        <HistoryTab />
      </StepPanel>
    </div>
  );
}

/** The part's sizes: each as written, or the size the standard chose (in grey) where it is blank; typing one and pressing Enter shows the
 * change over the part. A size the check marks says so; a size a change shown would move shows where it goes. */
function SizeRows({ sizes, after, marked, features }: { sizes: ShapeSize[]; after: ShapeSize[] | null; marked: Set<string>; features: ShapeFeature[] }) {
  const { stage, busy } = useCad();
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [refused, setRefused] = useState<Record<string, string>>({});
  const shown = sizes.filter((s) => !s.feature || features.find((f) => f.id === s.feature)?.on);
  async function commit(size: ShapeSize) {
    const draft = (drafts[size.key] ?? "").trim();
    const now = shownSize(size);
    if (!draft || draft === now?.text) { setDrafts((d) => { const { [size.key]: _, ...rest } = d; return rest; }); return; }
    if (!NUMBER.test(draft)) { setRefused((r) => ({ ...r, [size.key]: "Type a number." })); return; }
    const out = await stage([{ action: "set", size: size.key, value: draft }], "you");
    setRefused((r) => { const { [size.key]: _, ...rest } = r; return out.ok ? rest : { ...rest, [size.key]: out.reasons.join(" ") }; });
    if (out.ok) setDrafts((d) => { const { [size.key]: _, ...rest } = d; return rest; });
  }
  return (
    <div className="cad-sizes" data-testid="cad-sizes">
      {shown.map((size) => {
        const now = shownSize(size);
        const next = after?.find((a) => a.key === size.key);
        const nextShown = next ? shownSize(next) : null;
        const moves = !!after && (nextShown?.text ?? null) !== (now?.text ?? null);
        const id = `cad-size-${size.key}`;
        const bad = marked.has(size.label);
        return (
          <div className="cad-size" key={size.key} data-key={size.key} data-moves={moves} data-state={bad ? "fail" : "ok"}>
            <label htmlFor={id}>{shortLabel(size)}</label>
            <div className="cad-size-input">
              <input id={id} inputMode="decimal" data-testid={id} aria-invalid={bad || !!refused[size.key]}
                value={drafts[size.key] ?? (now && !now.chosen ? now.text : "")} placeholder={now?.chosen ? now.text : "–"} disabled={busy && drafts[size.key] === undefined}
                onChange={(e) => setDrafts((d) => ({ ...d, [size.key]: e.target.value }))}
                onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void commit(size); } if (e.key === "Escape") setDrafts((d) => { const { [size.key]: _, ...rest } = d; return rest; }); }}
                onBlur={() => void commit(size)} />
              <span className="cad-unit">{unitWord(size)}</span>
            </div>
            {moves ? <span className="cad-size-next" data-testid={`cad-next-${size.key}`}>→ {nextShown?.text ?? "blank"} {nextShown ? unitWord(size) : ""}</span>
              : now?.chosen ? <span className="cad-size-chosen" title={size.chosen?.reason ?? undefined}>chosen</span> : <span />}
            {refused[size.key] ? <span className="studio-field-error" role="alert">{refused[size.key]}</span> : null}
          </div>
        );
      })}
    </div>
  );
}

/** The test standard's own sizes, class by class: one press shows them over the part. */
function StandardSizes() {
  const { shape, stage, busy } = useCad();
  const [said, setSaid] = useState<string | null>(null);
  if (!shape?.standard) return null;
  const { standard, classes } = shape.standard;
  return (
    <div className="cad-standard" data-testid="cad-standard">
      <p className="ws-tree-caption">{standard}</p>
      <div className="chat-chips">
        {classes.map((c) => (
          <button key={c.name} type="button" disabled={busy} data-testid="cad-class" title={c.note ?? undefined}
            onClick={async () => { const out = await stage(classChanges(c.sizes), "you"); setSaid(out.ok ? null : out.reasons.join(" ")); }}>
            {c.name}: {classWords(c.sizes, shape.units.length)}
          </button>
        ))}
      </div>
      {said ? <p className="studio-field-error" role="alert">{said}</p> : null}
    </div>
  );
}

/** A feature the template may have: on or off, and to add it, the sizes it needs. */
function FeatureRow({ feature, sizes, after }: { feature: ShapeFeature; sizes: ShapeSize[]; after: ShapeFeature | null }) {
  const { stage, busy } = useCad();
  const [adding, setAdding] = useState(false);
  const [values, setValues] = useState<Record<string, string>>({});
  const [refused, setRefused] = useState<string | null>(null);
  const turns = after && after.on !== feature.on ? (after.on ? "added" : "taken off") : null;
  const needs = feature.needs.map((k) => sizes.find((s) => s.key === k)).filter((s): s is ShapeSize => !!s);
  async function add() {
    const missing = needs.filter((s) => !NUMBER.test(values[s.key] ?? ""));
    if (missing.length) { setRefused(`Give the ${missing.map((s) => shortLabel(s).toLowerCase()).join(" and the ")}.`); return; }
    const out = await stage([{ action: "feature", feature: feature.id, on: true, sizes: Object.fromEntries(needs.map((s) => [s.key, values[s.key].trim()])) }], "you");
    setRefused(out.ok ? null : out.reasons.join(" "));
    if (out.ok) { setAdding(false); setValues({}); }
  }
  async function remove() {
    const out = await stage([{ action: "feature", feature: feature.id, on: false }], "you");
    setRefused(out.ok ? null : out.reasons.join(" "));
  }
  return (
    <div className="cad-feature" data-feature={feature.id} data-on={feature.on} data-testid={`cad-feature-${feature.id}`}>
      <div className="cad-feature-head">
        <strong>{feature.title}</strong>
        <span className="studio-hint">{turns ? `${turns} in the change shown` : feature.on ? "on" : "off"}</span>
        {feature.fixed ? null : feature.on ? (
          <button type="button" className="studio-text-button" disabled={busy} onClick={() => void remove()} data-testid={`cad-remove-${feature.id}`}><X size={13} aria-hidden="true" /> Remove</button>
        ) : !adding ? (
          <button type="button" className="studio-text-button" disabled={busy} onClick={() => setAdding(true)} data-testid={`cad-add-${feature.id}`}><Plus size={13} aria-hidden="true" /> Add</button>
        ) : null}
      </div>
      {feature.fixed ? <p className="studio-hint">{feature.fixed[0].toUpperCase()}{feature.fixed.slice(1)}.</p> : null}
      {adding ? (
        <div className="cad-sizes">
          {needs.map((s) => (
            <div className="cad-size" key={s.key}>
              <label htmlFor={`cad-new-${s.key}`}>{shortLabel(s)}</label>
              <div className="cad-size-input">
                <input id={`cad-new-${s.key}`} inputMode="decimal" data-testid={`cad-new-${s.key}`} value={values[s.key] ?? ""}
                  onChange={(e) => setValues((v) => ({ ...v, [s.key]: e.target.value }))} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void add(); } }} />
                <span className="cad-unit">{unitWord(s)}</span>
              </div>
              <span />
            </div>
          ))}
          <div className="chat-chips">
            <button type="button" disabled={busy} onClick={() => void add()} data-testid={`cad-add-${feature.id}-show`}><Check size={14} aria-hidden="true" /> Show it</button>
            <button type="button" onClick={() => { setAdding(false); setRefused(null); }}><X size={14} aria-hidden="true" /> Cancel</button>
          </div>
        </div>
      ) : null}
      {refused ? <p className="studio-field-error" role="alert">{refused}</p> : null}
    </div>
  );
}
