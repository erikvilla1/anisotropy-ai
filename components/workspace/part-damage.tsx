"use client";

import { useEffect, useMemo, useState } from "react";
import { CATEGORICAL } from "@/lib/studio-colors";
import { keepUnits } from "@/lib/number-format";
import {
  capital, damageAnswer, damageRows, ESTIMATE, lengthShown, limitWords, loadName, loadShown, patchLine, readsHigh, runningShown, said, stateOf, STATE_WORDS, suggestedRows, upTo,
  type DamagedPart, type DamagedStateName, type DamagePatch, type DamageSaid,
} from "@/lib/part-damage";
import { readField, type PartField } from "@/lib/part-field";
import { partDamageField, StudioError, type PartMap } from "@/lib/studio-api";
import { shown } from "@/lib/wing";
import { DetailsToggle, useCanvasSlots } from "./canvas-slots";
import { ToolGroup } from "./stage-tools";

/** A damaged part over the model and on the results card (ADR-0237): which of its states is drawn, the three side by side, and under
 * Details the patch cut through its middle, each step and what the answer rests on. Every number is the answer's own. */

/** What the model shows of a damaged part: the patch as it is made, or one of the states as it was solved. */
export type DamageView = "patch" | DamagedStateName;

/** The views over the model: the patch in CAD, then each state in FEA. */
export function DamageViews({ result, view, onView }: { result: DamagedPart; view: DamageView; onView: (view: DamageView) => void }) {
  return <ToolGroup label="What the model shows" testId="part-damage-views" value={view} onPick={onView} items={[
    ...(result.patch ? [{ id: "patch" as const, label: "Patch (CAD)", title: "The patch as it is cut and laid" }] : []),
    ...result.states.map((s) => ({ id: s.is, label: STATE_WORDS[s.is], title: `Solved: ${STATE_WORDS[s.is].toLowerCase()}` }))]} />;
}

/** One state's values by element, read once it is the one shown; null before, for the patch's own view, and for a run that kept none. */
export function useDamageField(apiBaseUrl: string, job: string | null, state: DamagedStateName | null): PartField | null {
  const [read, setRead] = useState<Record<string, PartField>>({});
  const key = job && state ? `${job} ${state}` : null;
  const held = key ? read[key] ?? null : null;
  useEffect(() => {
    if (!job || !state || !key || held) return;
    const abort = new AbortController();
    partDamageField(apiBaseUrl, job, state, abort.signal)
      .then((payload) => { const field = readField(payload); setRead((before) => ({ ...Object.fromEntries(Object.entries(before).filter(([k]) => k.startsWith(`${job} `))), [key]: field })); })
      .catch((error: unknown) => {
        if (!abort.signal.aborted && !(error instanceof StudioError && error.status === 404)) console.warn("the state's values by element were not drawn:", error);
      });
    return () => abort.abort();
  }, [apiBaseUrl, job, state, key, held]);
  return held;
}

/** The states side by side, one column each, as the chat and the results panel show them. */
export function DamageTable({ result, said: words }: { result: DamagedPart; said: DamageSaid }) {
  return (
    <div className="studio-table-scroll">
      <table className="studio-table studio-table-compact part-damage-table" data-testid="part-damage-table">
        <thead><tr><th scope="col">{loadName(result, words)}</th>{result.states.map((s) => <th key={s.is} scope="col">{STATE_WORDS[s.is]}</th>)}</tr></thead>
        <tbody>{damageRows(result, words).map((row) => (
          <tr key={row.id} data-row={row.id}>
            <th scope="row" className="studio-text-cell">{row.name}</th>
            {row.cells.map((c) => <td key={c.state} data-state={c.state}>{keepUnits(c.shown.value)}{c.shown.beside ? <small>{keepUnits(c.shown.beside)}</small> : null}</td>)}
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

/** The results card: the load each state carries, and the patch; `before` is what each load was before the last change, struck through. */
export function DamageCard({ result, said: words, before }: { result: DamagedPart; said: DamageSaid; before?: ReadonlyMap<string, string> }) {
  const slots = useCanvasSlots();
  const repaired = stateOf(result, "repaired");
  return (
    <section className="cv-answer-short part-answer" data-testid="part-card-answer" data-shows="damage">
      <dl className="part-answer-rows part-repair-rows">
        {result.states.map((s) => (
          <div key={s.is} data-testid="part-damage-card-row" data-row={s.is}><dt>{STATE_WORDS[s.is]}</dt>
            <dd><Was of={before?.get(s.is)} />{keepUnits(capital(said(upTo(s, loadShown(s.carries, words)))))}{s.ofUndamaged === null || s.is === "undamaged" ? "" : `, ${shown(100 * s.ofUndamaged, 3)} %`}</dd></div>
        ))}
        {repaired?.adhesive ? <div data-testid="part-damage-card-row" data-row="adhesive"><dt>Adhesive yields at</dt><dd><Was of={before?.get("adhesive")} />{keepUnits(said(loadShown(repaired.adhesive, words)))}</dd></div> : null}
        {result.patch ? <div data-testid="part-damage-card-row" data-row="patch"><dt>Patch</dt><dd>{keepUnits(patchLine(result.patch, words.inches))}</dd></div> : null}
      </dl>
      {readsHigh(result) ? <p className="studio-alert" role="status" data-testid="part-damage-card-high">{keepUnits(readsHigh(result)!)}</p> : null}
      <p className="cv-answer-note" data-testid="part-damage-card-note">{result.patch ? ESTIMATE : result.noPatch ?? "The loads the part carries, solved with the damage in it."}</p>
      <div className="cv-answer-actions">{slots ? <DetailsToggle open={slots.details} onToggle={slots.setDetails} /> : null}</div>
    </section>
  );
}

/** What a load was before the last change, struck through before what it is now. */
const Was = ({ of }: { of: string | undefined }) => (of ? <><del className="part-was" data-testid="part-damage-was"><span className="sr-only">Before the last change: </span>{keepUnits(of.split(" (")[0])}</del> </> : null);

const angleText = (angle: number) => `${String(angle).replace("-", "−")}°`;
const WIDTH = 720, SIDE = 58, TOP = 30, TALL = 128, FOOT = 46;

/** The patch cut through its middle: each ply of it as wide as its step, in the colour of its angle, the wall's own plies it was cut from
 * paler beside it, and the adhesive between them. The thickness is drawn larger than the width, and the words under it say by how much. */
function PatchSection({ result, patch, inches }: { result: DamagedPart; patch: DamagePatch; inches: boolean }) {
  const total = result.damage.thickness, half = (Math.max(patch.withCover, patch.across) / 2) * 1.12;
  const cover = patch.cover ? patch.cover.angles.length : 0;
  const perCover = patch.plies ? patch.depth / patch.plies : 0; // a cover ply is drawn as thick as the patch's own, on the mean
  const tall = total + cover * perCover;
  const X = (x: number) => WIDTH / 2 + (x / half) * (WIDTH / 2 - SIDE), Y = (depth: number) => TOP + ((depth + cover * perCover) / tall) * TALL;
  const times = Math.max(1, Math.round((TALL / tall) / ((WIDTH / 2 - SIDE) / half)));
  const colours = useMemo(() => {
    const out = new Map<number, string>();
    for (const step of patch.eachStep) for (const ply of step.plies) if (!out.has(ply.angle)) out.set(ply.angle, CATEGORICAL[out.size % CATEGORICAL.length]);
    for (const a of patch.cover?.angles ?? []) if (!out.has(a)) out.set(a, CATEGORICAL[out.size % CATEGORICAL.length]);
    return out;
  }, [patch]);
  const plies = patch.eachStep.flatMap((s) => {
    let depth = s.from_mm;
    return s.plies.map((p) => { const from = depth; depth += p.thickness_mm; return { ...p, from, to: depth, r: s.outer_radius_mm, step: s.step }; });
  });
  // the bond: down each riser and along each ledge, the widest step first, on both sides
  const bond = patch.eachStep.flatMap((s, k) => { const inner = patch.eachStep[k + 1]?.outer_radius_mm ?? 0; return [[s.outer_radius_mm, s.from_mm], [s.outer_radius_mm, s.to_mm], [inner, s.to_mm]]; });
  const open = result.damage.through ? result.damage.diameter / 2 : null;
  const path = (sign: 1 | -1) => bond.filter(([x]) => open === null || x >= open * 0.999).map(([x, d], i) => `${i ? "L" : "M"}${X(sign * x).toFixed(2)},${Y(d).toFixed(2)}`).join("");
  return (
    <figure className="part-damage-section">
      <svg viewBox={`0 0 ${WIDTH} ${TOP + TALL + FOOT}`} className="wing-svg repair-svg" role="img" data-testid="part-damage-section"
        aria-label={`The patch cut through its middle: ${patchLine(patch, inches)} The thickness is drawn about ${times} times larger than the width.`}>
        {/* the wall under the patch, and beside it each ply it was cut from */}
        {patch.depth < total * 0.999 ? <rect x={X(-half)} width={X(half) - X(-half)} y={Y(patch.depth)} height={Y(total) - Y(patch.depth)} fill="#8a9099" opacity={0.35} /> : null}
        {plies.map((p, i) => (
          <g key={i} data-ply={p.ply} data-step={p.step}>
            {[-1, 1].map((s) => <rect key={s} x={s < 0 ? X(-half) : X(p.r)} width={X(half) - X(p.r)} y={Y(p.from)} height={Math.max(Y(p.to) - Y(p.from), 0.6)} fill={colours.get(p.angle)} opacity={0.32} />)}
            <rect x={X(-p.r)} width={X(p.r) - X(-p.r)} y={Y(p.from)} height={Math.max(Y(p.to) - Y(p.from), 0.6)} fill={colours.get(p.angle)} stroke="#0d0d0d" strokeWidth={0.5}>
              <title>{`Step ${p.step}, ply ${p.ply} at ${angleText(p.angle)}: ${said(lengthShown(2 * p.r, inches))} across, ${shown(p.thickness_mm, 3)} mm thick`}</title>
            </rect>
          </g>
        ))}
        {patch.cover?.angles.map((a, k) => (
          <rect key={k} x={X(-patch.withCover / 2)} width={X(patch.withCover / 2) - X(-patch.withCover / 2)} y={Y(-(k + 1) * perCover)} height={Y(0) - Y(-perCover)} fill={colours.get(a)} stroke="#0d0d0d" strokeWidth={0.5} />
        ))}
        {([1, -1] as const).map((s) => <path key={s} d={path(s)} fill="none" stroke="#e2a83b" strokeWidth={2} />)}
        <g className="part-damage-dims">
          <line x1={X(-patch.across / 2)} x2={X(patch.across / 2)} y1={TOP - 12} y2={TOP - 12} />
          <text x={WIDTH / 2} y={TOP - 17} textAnchor="middle">{said(lengthShown(patch.across, inches))} across</text>
          <line x1={X(-result.damage.diameter / 2)} x2={X(result.damage.diameter / 2)} y1={TOP + TALL + 12} y2={TOP + TALL + 12} />
          <text x={WIDTH / 2} y={TOP + TALL + 27} textAnchor="middle">damage, {said(lengthShown(result.damage.diameter, inches))}</text>
          <text x={6} y={TOP + TALL / 2 + 4}>{said(lengthShown(total, inches, 3)).split(" (")[0]}</text>
        </g>
      </svg>
      <figcaption className="wing-legend">
        {[...colours].map(([angle, colour]) => <span key={angle}><span className="wing-swatch" style={{ background: colour }} />{angleText(angle)}</span>)}
        <span><span className="wing-swatch" style={{ background: "#e2a83b" }} />adhesive</span>
        <span>The wall&apos;s own plies are paler. The thickness is drawn about {times} times larger than the width.</span>
      </figcaption>
    </figure>
  );
}

/** Everything the answer holds, under Details: the states side by side, what gives in each, the patch cut through its middle with its
 * steps, the check by hand, and what the numbers rest on and leave out. */
export function DamageDetails({ result, map, said: words }: { result: DamagedPart; map: PartMap; said: DamageSaid }) {
  const answer = damageAnswer(result, map, words), patch = result.patch, repaired = stateOf(result, "repaired");
  const running = (perMm: number | null) => (perMm === null ? "–" : said(runningShown(perMm, result.there.bending, words.inches)));
  return (
    <div className="part-design-details part-damage-details">
      <section className="studio-panel" data-testid="part-damage-details">
        <p className="cv-eyebrow">Damaged part · solved three ways</p>
        <h2>{keepUnits(answer.heading)}.</h2>
        {readsHigh(result) ? <p className="studio-alert" role="status" data-testid="part-damage-details-high">{keepUnits(readsHigh(result)!)}</p> : null}
        {answer.patch ? <p className="studio-muted">{keepUnits(answer.patch)}</p> : null}
        {answer.crack ? <p className="studio-muted">{keepUnits(answer.crack)}</p> : null}
        {answer.caution ? <p className="studio-muted">{answer.caution}</p> : null}
        <DamageTable result={result} said={words} />
        {result.states.some((s) => s.near) ? <p className="studio-muted" data-testid="part-damage-near">Read away from the supports and the loaded edges. {result.states.flatMap((s) => (s.near
          ? [`${STATE_WORDS[s.is]}: ${limitWords(s.near).charAt(0).toLowerCase()}${limitWords(s.near).slice(1)} near one at ${said(loadShown(s.near, words))}`] : [])).join(". ")}. There the stress belongs to how the edge is held in the model, not to the part.</p> : null}
      </section>
      {patch ? (
        <section className="studio-panel">
          <h3>The patch, cut through its middle</h3>
          <p className="studio-muted">{keepUnits(patchLine(patch, words.inches))}</p>
          <PatchSection result={result} patch={patch} inches={words.inches} />
          <div className="studio-table-scroll part-damage-steps">
            <table className="studio-table studio-table-compact" data-testid="part-damage-steps">
              <thead><tr><th scope="col">Step</th><th scope="col" className="studio-num-head">Across</th><th scope="col">Plies, from {patch.cutFrom === "side_a" ? "side A" : "side B"}</th></tr></thead>
              <tbody>{patch.eachStep.map((s) => (
                <tr key={s.step}><td>{s.step}</td><td className="studio-num">{said(lengthShown(2 * s.outer_radius_mm, words.inches))}</td>
                  <td>{s.plies.map((p) => `${p.ply} (${angleText(p.angle)})`).join(", ")}</td></tr>
              ))}</tbody>
            </table>
          </div>
          <ul className="plan-reasons" data-testid="part-damage-why-details">{suggestedRows(patch).map((r) => <li key={r.id}><strong>{r.name}:</strong> {keepUnits(r.why)}.</li>)}</ul>
          {patch.hand !== null && repaired?.adhesive ? <p className="studio-muted" data-testid="part-damage-hand">A slice through the middle worked by hand reaches the adhesive&apos;s elastic limit at {running(patch.hand)}; the
            round patch solved in the part reaches it at {running(repaired.adhesive.running)}.</p> : null}
        </section>
      ) : null}
      <section className="studio-panel">
        <h3>What this rests on</h3>
        <ul className="plan-reasons" data-testid="part-damage-rests">{[answer.material, ...result.basis].map((line) => <li key={line}>{line}</li>)}</ul>
        <h3>Not worked here</h3>
        <ul className="plan-reasons">{result.notWorked.map((line) => <li key={line}>{line}</li>)}</ul>
      </section>
    </div>
  );
}
