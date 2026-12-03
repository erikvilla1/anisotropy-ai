"use client";

import { useMemo, useRef, useState, type DragEvent } from "react";
import { FileUp, X } from "lucide-react";
import { STEP_ACCEPT } from "@/lib/step-file";
import { USED_GRADIENT } from "@/lib/wing-model";
import { partVerdict, resultWords, roleTones, usedRgb, wallWords } from "@/lib/part-page";
import type { PartMap, PartResult } from "@/lib/studio-api";
import { DetailsToggle, Slot, useCanvasSlots } from "./canvas-slots";
import { CardVerdictLine } from "./card-verdict";
import { usePart } from "./part-context";
import { PartModel3D } from "./part-model-3d";

const css = (rgb: readonly [number, number, number]) => `rgb(${rgb.join(",")})`;
const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/** The file dropped or picked: one STEP file, kept in the page's memory and read by the service, which keeps nothing of it. */
export function PartFilePicker({ compact = false }: { compact?: boolean }) {
  const { open, reading } = usePart();
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <input ref={input} type="file" accept={STEP_ACCEPT} hidden data-testid="part-file-input"
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void open(f); }} />
      <button type="button" className={compact ? "studio-text-button" : "chat-primary part-pick"} disabled={reading} onClick={() => input.current?.click()}
        data-testid="part-pick"><FileUp size={14} aria-hidden="true" /> {compact ? "Another file" : "Choose a STEP file"}</button>
    </>
  );
}

/** The model's area before a part is read: where to drop the file, and what happens to it. */
function DropZone() {
  const { open, reading, problem } = usePart();
  const [over, setOver] = useState(false);
  const dropped = (event: DragEvent) => {
    event.preventDefault();
    setOver(false);
    const file = event.dataTransfer.files?.[0];
    if (file) void open(file);
  };
  return (
    <div className="ws-start-stage part-drop" data-testid="part-drop" data-over={over ? "true" : "false"} data-state={reading ? "reading" : problem ? "problem" : "waiting"}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={dropped}>
      <FileUp size={28} aria-hidden="true" />
      {reading ? <p role="status" data-testid="part-reading">Reading the part…</p> : (
        <>
          <p>Drop a STEP file of the part here.</p>
          <PartFilePicker />
          <p className="studio-hint">Each wall is read with what it is: a skin, a spar, a rib, a flange. The file is not stored.</p>
        </>
      )}
      {problem ? <p className="studio-alert" role="alert" data-testid="part-problem">{problem}</p> : null}
    </div>
  );
}

/** The walls' key: each role in its tone before a solve, or the strength used once solved, the wing's legend. */
function Legend({ map, result }: { map: PartMap; result: PartResult | null }) {
  const tones = roleTones(map);
  if (result) {
    return (
      <div className="studio-legend cv-legend wing-used-legend" data-testid="part-legend" data-shows="used">
        <div className="cv-legend-head"><span className="cv-legend-title">Strength used</span></div>
        <div className="studio-legend-bar" style={{ background: USED_GRADIENT }} aria-hidden="true" />
        <div className="cv-legend-ends" aria-hidden="true"><span>0 %</span><span>50 %</span><span>100 %</span></div>
        <div className="cv-legend-note">One over each wall&apos;s lowest strength ratio, under the loads stated. Red past 100 %: a ply fails.</div>
      </div>
    );
  }
  return (
    <div className="studio-legend cv-legend part-role-legend" data-testid="part-legend" data-shows="roles">
      <div className="cv-legend-head"><span className="cv-legend-title">Walls by role</span></div>
      <ul className="part-roles">
        {[...tones].map(([role, rgb]) => (
          <li key={role}><span className="part-swatch" style={{ background: css(rgb) }} aria-hidden="true" />{capital(role)}
            <span className="part-role-count">{map.walls.filter((w) => w.role.is === role).length}</span></li>
        ))}
      </ul>
    </div>
  );
}

/** The model's area and the card (ADR-0172): the part in 3D, each wall in its role's tone or, once solved, its strength used; the wall
 * pointed at or picked named over the model; the part's kind under its name, or the verdict once solved; the walls' key; and the
 * answer in short with the full tables under Details. Every number is the result's as the fea package answered it. */
export function PartStage() {
  const { map, drawing, solve, setup, solvedSetup, touched } = usePart();
  const slots = useCanvasSlots();
  const [pointed, setPointed] = useState<{ id: string; at: { x: number; y: number } } | null>(null);
  const [picked, setPicked] = useState<{ id: string; at: { x: number; y: number } } | null>(null);
  const result = solve?.state === "done" ? solve.result : null;
  const stale = result !== null && solvedSetup !== JSON.stringify(setup);
  const colours = useMemo(() => {
    const out = new Map<string, readonly [number, number, number]>();
    if (!map) return out;
    const tones = roleTones(map);
    for (const wall of map.walls) out.set(wall.id, result ? usedRgb(result.walls.find((w) => w.id === wall.id)) : tones.get(wall.role.is) ?? [128, 128, 128]);
    return out;
  }, [map, result]);
  if (!map) return <DropZone />;
  const words = result ? resultWords(result, map) : null;
  const shownWall = picked ?? pointed;
  const wall = shownWall ? map.walls.find((w) => w.id === shownWall.id) : undefined;
  const said = wall ? wallWords(wall) : null;
  const solved = wall && result ? result.walls.find((w) => w.id === wall.id) : undefined;
  const box = slots?.places.over?.getBoundingClientRect();
  const place = shownWall && box ? (() => {
    const x = shownWall.at.x - box.left, y = shownWall.at.y - box.top;
    const top = Math.max(8, Math.min(y - 40, box.height - 180));
    return x > box.width * 0.55 ? { right: Math.max(8, box.width - x + 16), top } : { left: Math.min(x + 16, Math.max(8, box.width - 330)), top };
  })() : { left: 12, top: 72 };
  const roles = [...roleTones(map).keys()].map((role) => {
    const n = map.walls.filter((w) => w.role.is === role).length;
    return `${n} ${role}${n === 1 ? "" : role.endsWith("s") ? "" : "s"}`;
  });
  return (
    <div className="part-stage" data-testid="part-stage" data-shows={result ? "result" : "roles"}>
      {drawing ? (
        <PartModel3D drawing={drawing} colours={colours} touched={touched} pointed={pointed?.id ?? null} picked={picked?.id ?? null}
          onPoint={(id, at) => setPointed(id && at ? { id, at } : null)} onPick={(id, at) => setPicked(id && at ? { id, at } : null)} />
      ) : <p className="studio-muted wing-canvas-empty" data-testid="part-undrawn">The part was read, but not drawn: its walls are listed in the model tree.</p>}
      <Slot name="project">
        {result ? <CardVerdictLine verdict={partVerdict(result, map)} stale={stale} />
          : <p className="cv-card-verdict part-says" data-testid="part-says" data-tone="none"><span className="cv-card-verdict-dot" aria-hidden="true" />
            <span>{capital(map.kind.says)}.</span></p>}
      </Slot>
      <Slot name="view">
        <div className="cv-model-words part-card-views" data-testid="part-card-views">
          <Legend map={map} result={result} />
          <p className="cv-legend-note wing-model-hint">Drag to turn the part, scroll to zoom. Point at a wall for what it is.</p>
        </div>
      </Slot>
      <Slot name="answer">
        {words ? (
          <section className="cv-answer-short part-answer" data-testid="part-card-answer">
            <dl className="part-answer-rows">
              <div data-testid="part-answer-displacement"><dt>Largest displacement</dt><dd>{words.displacement}</dd></div>
              {words.lowest ? (
                <div data-testid="part-answer-lowest"><dt>Lowest strength ratio</dt>
                  <dd>{words.walls[0].ratio} on {words.walls[0].name ? `${words.walls[0].id} (${words.walls[0].name})` : words.walls[0].id}: {words.walls[0].ply.toLowerCase()}, {words.walls[0].mode}</dd></div>
              ) : null}
              {words.supports.map((s) => (
                <div key={s.id} data-testid="part-answer-support"><dt>{s.id}, {s.holds.toLowerCase()}</dt><dd>Force {s.force} · moment {s.moment}</dd></div>
              ))}
            </dl>
            <p className="cv-answer-note" data-testid="part-balance" data-passed={words.balance.passed ? "true" : "false"}>{words.balance.line}</p>
            <div className="cv-answer-actions">{slots ? <DetailsToggle open={slots.details} onToggle={slots.setDetails} /> : null}</div>
          </section>
        ) : (
          <section className="cv-answer-short part-answer" data-testid="part-card-answer" data-state="waiting">
            <p className="cv-answer-note" data-testid="part-walls">{map.walls.length} walls: {roles.join(", ")}.</p>
            <p className="cv-answer-note">Tell the assistant what to do with it: the layup, the supports, the loads, then solve.</p>
          </section>
        )}
      </Slot>
      {words && result ? (
        <Slot name="details">
          <section className="studio-panel" data-testid="part-details">
            <p className="cv-eyebrow">Part · static, linear</p>
            <h2>Largest displacement {words.displacement}</h2>
            <p className="studio-muted" data-testid="part-basis">{words.basis}</p>
            {stale ? <p className="studio-alert" role="status">The setup changed since this solve: these numbers are for the setup as it was.</p> : null}
          </section>
          <section className="studio-panel">
            <h3>Each wall&apos;s lowest strength ratio</h3>
            <div className="studio-table-scroll">
              <table className="studio-table studio-table-compact" data-testid="part-walls-table">
                <thead><tr><th scope="col">Wall</th><th scope="col" className="studio-num-head">Strength ratio</th><th scope="col">Ply</th><th scope="col">Mode</th></tr></thead>
                <tbody>{words.walls.map((w) => (
                  <tr key={w.id} data-wall={w.id} data-lowest={w.lowest ? "true" : undefined}>
                    <th scope="row" className="studio-text-cell">{w.id}{w.name ? ` · ${w.name}` : ""}</th>
                    <td className="studio-num">{w.ratio}</td><td>{w.ply}</td><td>{w.mode}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          </section>
          <section className="studio-panel">
            <h3>The supports&apos; reactions</h3>
            <div className="studio-table-scroll">
              <table className="studio-table studio-table-compact" data-testid="part-supports-table">
                <thead><tr><th scope="col">Support</th><th scope="col">Force</th><th scope="col">Moment</th></tr></thead>
                <tbody>{words.supports.map((s) => (
                  <tr key={s.id}><th scope="row" className="studio-text-cell">{s.id}, {s.holds.toLowerCase()}</th><td>{s.force}</td><td>{s.moment}</td></tr>
                ))}</tbody>
              </table>
            </div>
            <p className="studio-muted">{words.balance.line}</p>
          </section>
        </Slot>
      ) : null}
      {wall && said ? (
        <Slot name="over">
          <div className="studio-panel studio-readout cv-readout part-wall-readout" data-testid="part-wall" data-wall={wall.id} style={place}>
            <h3><span data-testid="part-wall-title">{said.title}</span>
              {picked ? (
                <button type="button" className="icon-button cv-readout-close" onClick={() => setPicked(null)} title="Close" data-testid="part-wall-close">
                  <X size={14} aria-hidden={true} /><span className="sr-only">Close the wall&apos;s readout</span></button>
              ) : null}</h3>
            {said.lines.map((line) => <p key={line}>{line}</p>)}
            {solved && solved.lowest_strength_ratio !== null ? (
              <p data-testid="part-wall-ratio">Lowest strength ratio {words?.walls.find((w) => w.id === wall.id)?.ratio}: ply {solved.ply}, {solved.mode}</p>
            ) : null}
          </div>
        </Slot>
      ) : null}
    </div>
  );
}
