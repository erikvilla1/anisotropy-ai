"use client";

import { setupRows } from "@/lib/part-page";
import { usePart } from "./part-context";
import { PartFilePicker } from "./part-stage";
import { StepPanel } from "./panels/step-panel";

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/** The part's model tree (ADR-0172), read-only: the part as the file was read (each wall with the file's name and its role), then the
 * setup the approved plans left: the regions with their layups, the supports, the loads and the criterion. It changes only by a plan
 * approved in the chat. */
export function PartRail() {
  const { map, file, setup, check } = usePart();
  if (!map) {
    return (
      <div className="studio-form ws-rail-panels ws-tree" data-testid="part-rail">
        <div className="ws-tree-head"><p className="ws-setup-line" data-state="none">Bring a part as a STEP file: its walls are listed here as they are read.</p></div>
      </div>
    );
  }
  const rows = setupRows(setup, check);
  const empty = (words: string) => <p className="studio-hint">{words}</p>;
  return (
    <div className="studio-form ws-rail-panels ws-tree" data-testid="part-rail">
      <StepPanel id="part-shape" title="Part" step={1} note={`${map.walls.length} walls`}>
        <p className="ws-tree-caption" data-testid="part-file-name">{file?.name ?? "The part"}</p>
        <p className="studio-hint" data-testid="part-kind">{capital(map.kind.says)}.</p>
        <dl className="ws-tree-values" aria-label="Walls" data-testid="part-tree-walls">
          {map.walls.map((w) => (
            <div key={w.id} data-wall={w.id}><dt>{w.id}{w.name ? ` · ${w.name}` : ""}</dt><dd>{capital(w.role.is)}</dd></div>
          ))}
        </dl>
        <div className="studio-buttons"><PartFilePicker compact /></div>
      </StepPanel>
      <StepPanel id="part-layup" title="Regions and layups" step={2} state={rows.regions.length ? "pass" : "missing"} word="set">
        {rows.regions.length ? (
          <dl className="ws-tree-values part-tree-rows" data-testid="part-tree-regions">
            {rows.regions.map((r) => <div key={r.id} data-region={r.id}><dt>{r.id} · {r.walls}</dt><dd>{r.layup}<span className="ws-tree-est"> {r.detail}</span></dd></div>)}
          </dl>
        ) : empty("No layup yet: ask the assistant, e.g. “IM7/8552 [45/-45/0/90]s on every wall”.")}
        {rows.materials.length ? (
          <dl className="ws-tree-values part-tree-rows" aria-label="Materials stated" data-testid="part-tree-materials">
            {rows.materials.map((m) => <div key={m.id} data-material={m.id}><dt>{m.id} · {m.name}</dt><dd>{m.constants}</dd></div>)}
          </dl>
        ) : null}
      </StepPanel>
      <StepPanel id="part-supports" title="Supports" step={3} state={rows.supports.length ? "pass" : "missing"} word="set">
        {rows.supports.length ? (
          <dl className="ws-tree-values part-tree-rows" data-testid="part-tree-supports">
            {rows.supports.map((s) => <div key={s.id} data-support={s.id}><dt>{s.id} · {s.holds}</dt><dd>{s.on}</dd></div>)}
          </dl>
        ) : empty("No support yet: ask the assistant, e.g. “clamp the end at y = 0”.")}
      </StepPanel>
      <StepPanel id="part-loads" title="Loads" step={4} state={rows.loads.length ? "pass" : "missing"} word="set">
        {rows.loads.length ? (
          <dl className="ws-tree-values part-tree-rows" data-testid="part-tree-loads">
            {rows.loads.map((l) => <div key={l.id} data-load={l.id}><dt>{l.id} · {l.is}</dt><dd>{l.on}</dd></div>)}
          </dl>
        ) : empty("No load yet: ask the assistant, e.g. “0.5 kPa on the lower skin”.")}
        {rows.probes.length ? (
          <dl className="ws-tree-values part-tree-rows" aria-label="Points read" data-testid="part-tree-probes">
            {rows.probes.map((p) => <div key={p.id} data-probe={p.id}><dt>{p.id} · Point read</dt><dd>{p.on}</dd></div>)}
          </dl>
        ) : null}
      </StepPanel>
      <StepPanel id="part-criterion" title="Criterion" step={5}>
        <p className="studio-hint" data-testid="part-tree-criterion">{rows.criterion}</p>
      </StepPanel>
    </div>
  );
}
