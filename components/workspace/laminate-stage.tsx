"use client";

import { useMemo, useState } from "react";
import { LaminateScene } from "@/components/home/scene";
import { useLaminate } from "@/components/studio/laminate-context";
import { CRITERION_WORDS, LaminateResults, shown } from "@/components/studio/laminate-results";
import { laminateVerdict, plyLabel, printedUnit, problemLines, REPORT_SYSTEMS, type ReportUnits } from "@/lib/laminate-chat";
import { formatNumber } from "@/lib/number-format";
import type { LaminateAnswer } from "@/lib/studio-api";
import { angleSlots, printed, settled } from "@/lib/studio-colors";
import { BandBars } from "./band-bars";
import { DetailsToggle, Slot, useCanvasSlots } from "./canvas-slots";
import { StageHint, StageMenu, StageTools, ToolGroup } from "./stage-tools";

const degrees = (angle: number) => `${formatNumber(angle, { zeros: false })}°`;

/** The middle of the laminate's page (ADR-0062, part 5; ADR-0227 amendment 3): the stack drawn ply by ply over the whole of the model's
 * area as soon as the layup is given (angles only, nothing computed, ADR-0001), its plies in words in the key, and under it the problem as
 * stated until it is solved, then the engine's answer and each ply's stress in the units picked over the stack (ADR-0060), with every
 * matrix and table under Details. The drawing is an image with its plies in words, and each ply can be picked by keyboard or touch as well as
 * by pointing (WCAG 1.1.1, 2.1.1). */
export function LaminateStage() {
  const { draft, answer, solving, solve } = useLaminate();
  const slots = useCanvasSlots();
  const lines = problemLines(draft);
  const angles = draft.layup?.angles ?? [];
  const [hovered, setHovered] = useState<number | null>(null);
  const plies = useMemo(() => {
    const colors = angleSlots(angles);
    return angles.map((angle) => ({ angle_deg: angle, thickness_mm: 1, color: colors.get(angle) ?? "#5d8f52" }));
  }, [angles.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps
  const first = answer ? governing(answer) : null;
  return (
    <>
      {angles.length ? (
        <div className="lam-scene" data-testid="laminate-stack" role="img" aria-label={`${angles.length} plies, bottom to top: ${angles.map(degrees).join(", ")}`}>
          <LaminateScene plies={plies} hovered={hovered} onHover={setHovered} marked={first ? first.ply - 1 : null} reducedMotion={true} decor={false} />
        </div>
      ) : (
        <div className="wing-waiting" data-testid="empty-stack">
          <h2>No stack yet</h2>
          <p>The stack is drawn here once a layup is stated, in the chat or in the tree.</p>
        </div>
      )}
      <Slot name="view">
        <div className="st-view">
          {answer ? (
            <StageTools testId="laminate-tools">
              <StageMenu label={REPORT_SYSTEMS.find((u) => u.id === answer.report_units)?.title ?? "Units"} name="Result units" testId="laminate-units" groups={[{
                items: REPORT_SYSTEMS.map((u) => ({ id: u.id, label: u.title, title: `The results worked again in ${u.detail}`, on: u.id === answer.report_units, disabled: solving, onPick: () => void solve(u.id) })) }]} />
            </StageTools>
          ) : null}
          {angles.length ? (
            <div className="st-key lam-key">
              <div className="cv-legend-title">The stack</div>
              <div className="cv-legend-note" data-testid="laminate-count">{angles.length} plies, bottom ply first</div>
              <div className="lam-ply-chips" role="group" aria-label="Plies, bottom first">
                {angles.map((angle, index) => (
                  <button type="button" key={index} title={plyLabel(index + 1, angle)} aria-label={plyLabel(index + 1, angle)} data-active={hovered === index ? "" : undefined} data-first={first?.ply === index + 1 ? "" : undefined}
                    onFocus={() => setHovered(index)} onBlur={() => setHovered(null)} onMouseEnter={() => setHovered(index)} onMouseLeave={() => setHovered(null)} onClick={() => setHovered(index)}>
                    <i style={{ background: plies[index].color }} aria-hidden="true" />{degrees(angle)}</button>
                ))}
              </div>
              {/* not a live region: a chip says its own ply when it takes focus, and pointing at the drawing is not announced */}
              <div className="cv-legend-note">{hovered !== null && angles[hovered] !== undefined ? plyLabel(hovered + 1, angles[hovered]) : first ? `${plyLabel(first.ply, first.angle)} fails first` : "Point at a ply for its angle"}</div>
            </div>
          ) : null}
        </div>
      </Slot>
      {angles.length ? <StageHint>Drag to turn · the drawn thickness is not to scale</StageHint> : null}
      <Slot name="answer">
        {answer ? <AnswerShort answer={answer} details={slots ? <DetailsToggle open={slots.details} onToggle={slots.setDetails} /> : null} /> : (
          <div className="band-answer" data-testid="laminate-spec">
            <h2>The problem</h2>
            <dl className="band-rows">
              {lines.map(([k, v]) => <div key={k} data-filled={v ? "yes" : "no"}><dt>{k}</dt><dd>{v || "–"}</dd></div>)}
            </dl>
          </div>
        )}
      </Slot>
      {answer ? <Slot name="chart"><LaminatePlot answer={answer} first={first?.ply ?? null} /></Slot> : null}
      {answer ? <Slot name="details"><LaminateResults answer={answer} /></Slot> : null}
    </>
  );
}

/** The ply that fails first and by what, as the engine's lowest factor has it; null where no failure was worked. */
function governing(answer: LaminateAnswer): { ply: number; angle: number; criterion: string } | null {
  const criterion = answer.facts.earliest;
  if (typeof criterion !== "string") return null;
  return { ply: Number(answer.results[`fpf_ply_${criterion}`]), angle: Number(answer.facts[`${criterion}_angle`]), criterion };
}

/** The answer in the band: what the lowest factor says, then the strains and the stiffness the engine worked. */
function AnswerShort({ answer, details }: { answer: LaminateAnswer; details: React.ReactNode }) {
  const f = answer.facts, r = answer.results, u = answer.units, first = governing(answer);
  const said = laminateVerdict(answer);
  const micro = (value: unknown) => (typeof value === "number" ? `${shown(value, false)} microstrain` : "–");
  return (
    <div className="band-answer" data-testid="laminate-short">
      <h2 data-testid="laminate-verdict">{said}</h2>
      <dl className="band-rows">
        {first ? <div><dt>First ply to fail</dt><dd>{plyLabel(first.ply, first.angle)}, {CRITERION_WORDS[first.criterion] ?? first.criterion}</dd></div> : null}
        <div><dt>Strain ε<sub>x</sub></dt><dd>{micro(f.eps_x_microstrain)}</dd></div>
        <div><dt>Strain ε<sub>y</sub></dt><dd>{micro(f.eps_y_microstrain)}</dd></div>
        <div><dt>Strain γ<sub>xy</sub></dt><dd>{micro(f.gamma_xy_microstrain)}</dd></div>
        <div><dt>E<sub>x</sub> and E<sub>y</sub></dt><dd>{shown(r.Ex, false)} and {shown(r.Ey, false)} {printedUnit(u.modulus)}</dd></div>
      </dl>
      {details}
    </div>
  );
}

type Stress = 0 | 1 | 2;
const STRESSES: { id: `${Stress}`; label: string; title: string }[] = [
  { id: "0", label: "σ₁", title: "Along the fibres" }, { id: "1", label: "σ₂", title: "Across the fibres" }, { id: "2", label: "τ₁₂", title: "Shear in the ply" }];

/** Each ply's stress at its mid-thickness, bottom ply first: the numbers of the details' table, drawn. */
function LaminatePlot({ answer, first }: { answer: LaminateAnswer; first: number | null }) {
  const [stress, setStress] = useState<`${Stress}`>("0");
  const rows = answer.results.ply_stress_local as number[][];
  const angles = (answer.case.laminate as { layup: number[] }).layup;
  const unit = printedUnit(answer.units.stress);
  const which = STRESSES.find((s) => s.id === stress)!;
  const values = rows.map((row) => settled(row)[Number(stress)]); // arithmetic noise is shown as zero, as in the table (ADR-0059)
  return (
    <figure className="band-plot" data-testid="laminate-plot" data-stress={stress}>
      <figcaption><span>Stress in each ply <small>{which.title.toLowerCase()}, at mid-thickness, {unit}</small></span>
        <ToolGroup label="Which stress" value={stress} onPick={setStress} items={STRESSES} /></figcaption>
      <BandBars under="plies, bottom first" says={`Stress in each of the ${rows.length} plies, in ${unit}. The numbers are in the table by ply under Details.`}
        bars={values.map((v, i) => ({ id: String(i + 1), label: degrees(angles[i]), values: [v], strong: first === i + 1, said: `${plyLabel(i + 1, angles[i])}: ${printed(v)} ${unit}` }))} />
    </figure>
  );
}
