"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { X } from "lucide-react";
import { answerWords, bondWords, needsWords, NOT_THE_STRENGTH, panelStated, pliesLine, pliesWords, repairRows, repairVerdict, shown, twoAnswersDiffer, unitText, type RepairAnswer } from "@/lib/repair";
import {
  bondValues, legendWords, partWords, peakPart, peakSpots, PEEL_GRADIENT, plySpot, regionTitle, repairFrame, scaleTops, SHEAR_GRADIENT, type RepairPart,
} from "@/lib/repair-model";
import { sliceLines } from "@/lib/repair-card";
import type { RepairMark, RepairSubject } from "@/lib/repair-chat";
import { useModelMarks } from "./model-mark";
import { CardVerdictLine } from "./card-verdict";
import { DetailsToggle, Slot, useCanvasSlots } from "./canvas-slots";
import { RepairModel3D, type RepairColour, type RepairLook } from "./repair-model-3d";
import { showPanel } from "./panels/step-panel";
import { pliesUnderWay, useRepair } from "./repair-context";
import { AnswerBasis } from "./answer-basis";
import { BondResults, Limits, LapTable, PliesResults, SizesTable, SliceResults } from "./repair-details";
import { RepairBond } from "./repair-answer-card";
import { StageHint, StageTools, ToolGroup, ToolToggles } from "./stage-tools";
import { BondChart, ForceChart, HeldCurve, LetGoChart, LoadCurve, sliceCaption, SliceDrawing, SliceLegend } from "./repair-drawings";

/** How tall the bond's graph in the band under the model is drawn. */
const BAND = 164;
/** Where a part's numbers stand when it is picked from the View menu or by the chat: at the top left of the view the panels leave clear,
 * under the page's name. */
const HOME_PLACE = { left: 12, top: "calc(var(--free-t, 64px) + 4px)" };

/** The centre of the repair's page (ADR-0135): the repair in 3D with its bond's values on the cut along the load (results plan, slice 4;
 * ADR-0158), or, one tap away, the half slice as the engine cut it with the adhesive's stresses along the bond under it on the same
 * scale; the answer in its short form in the card, and the tables under Details. On request the bond is followed until it
 * lets go (ADR-0140): the load at which it does, in this model, joins the card, and the path and the bond's state join Details.
 * The repair carried until its plies and its bond cannot hold the load (ADR-0141) joins them the same way, once its run is done.
 * Every number is the engine's or the solver's; the page picks, draws and words. */
export function RepairStage() {
  const { answer, stale, working, problem, empty, opened, restart } = useRepair();
  if (empty && opened) {
    return (
      <div className="studio-panel wing-stage wing-waiting" data-testid="repair-stage" data-state="empty">
        <h2>No repair yet</h2>
        <p>State it in the chat, fill it in on the model tree, or start from an example and change it.</p>
        <button type="button" className="studio-button" onClick={restart} data-testid="repair-start-example">Start from the example</button>
      </div>
    );
  }
  if (!answer) {
    return (
      <div className="studio-panel wing-stage wing-waiting" data-testid="repair-stage" data-state="waiting">
        <p className={problem ? "studio-alert" : "studio-muted"} role={problem ? "alert" : "status"}>{problem || (working ? "Working the repair…" : "The repair appears here.")}</p>
      </div>
    );
  }
  return <Answer answer={answer} stale={stale} problem={problem} />;
}

function Answer({ answer, stale, problem }: { answer: RepairAnswer; stale: boolean; problem: string }) {
  const { report, views, needs } = answer;
  const { solve, solveStale, solving, solveSlice, solveProblem, bond, bondStale, following, followBond, bondProblem, bondNeeds,
    plies, pliesFiner, pliesSettle, pliesStale, carrying, pliesProblem, pliesNeeds, carryPlies, basis } = useRepair();
  const sized = panelStated(answer.repair); // the 3D view draws the whole panel, so it needs its size; the hand calculation does not
  const slots = useCanvasSlots();
  const words = answerWords(report);
  const slice = solve?.report ?? null;
  const can = needs.length === 0 && !stale && !problem;
  const run = bond?.report ?? null;
  const canFollow = bondNeeds !== null && bondNeeds.length === 0 && !stale && !problem;
  const runWords = run ? bondWords(run) : null;
  const carried = plies?.state === "done" ? plies.report : null;
  const carriedFiner = pliesFiner?.state === "done" ? pliesFiner.report : null;
  const carriedSettle = pliesSettle?.state === "done" ? pliesSettle.report : null;
  const carriedLine = plies ? pliesLine(plies, pliesStale) : null;
  const canCarry = pliesNeeds !== null && pliesNeeds.length === 0 && !stale && !problem;
  const carryingNow = carrying || pliesUnderWay(plies);
  // the repair in 3D is the stage, the drawings one tap away (results plan, slice 4; ADR-0158); its bond's values are the solved
  // slice's when it is of the repair as it is, else the hand calculation's
  const [shown3d, setShown3d] = useState(true);
  const [inside, setInside] = useState(true); // the patch and cover set aside, as the approved mockup opens, so the bond shows
  const [colourAsked, setColour] = useState<RepairColour>("shear");
  const [look, setLook] = useState<RepairLook>({ view: "home", n: 0 });
  const [picked, setPicked] = useState<{ part: RepairPart; at: [number, number, number] | null; place: { left?: number; right?: number; top: number | string } } | null>(null);
  const fresh = solveStale ? null : slice;
  const frame = useMemo(() => repairFrame(report, views, answer.repair), [report, views, answer.repair]);
  const values = useMemo(() => bondValues(report, views, fresh), [report, views, fresh]);
  useEffect(() => { setPicked(null); }, [values]); // a point is the values' own: new values clear it
  const spots = useMemo(() => peakSpots(report, values, fresh, frame), [report, values, fresh, frame]);
  const tops = scaleTops(values);
  const colour: RepairColour = colourAsked === "peel" && tops.peel !== null ? "peel" : "shear";
  const model = shown3d && sized && slots !== null;
  const pickedWords = model && picked ? partWords(report, values, fresh, picked.part) : null;
  // the part's numbers beside the point clicked, on the side with room, as the wing's; from the list, top left. The same function on
  // every render, so typing elsewhere on the page does not draw the 3D repair again
  const over = useRef<HTMLElement | null>(null);
  over.current = slots?.places.over ?? null;
  const pick = useCallback((part: RepairPart | null, at: [number, number, number] | null = null, pointer: { x: number; y: number } | null = null) => {
    if (!part) { setPicked(null); return; }
    const box = over.current?.getBoundingClientRect();
    let place: { left?: number; right?: number; top: number | string } = HOME_PLACE;
    if (box && pointer) {
      const x = pointer.x - box.left, y = pointer.y - box.top;
      const top = Math.max(8, Math.min(y - 40, box.height - 220));
      place = x > box.width * 0.55 ? { right: Math.max(8, box.width - x + 16), top } : { left: Math.min(x + 16, Math.max(8, box.width - 330)), top };
    }
    setPicked({ part, at, place });
  }, []);
  // an answer of the chat that points at the bond (results plan, slice 5; ADR-0159): the 3D repair shown, coloured by the stress the
  // answer names, and the point of the peak picked where the report puts it, its numbers over the model
  const marks = useModelMarks<RepairMark, RepairSubject>();
  useEffect(() => {
    const mark = marks.shown?.mark;
    if (!mark) return;
    setShown3d(true);
    if ("ply" in mark) {
      // a ply named by the answer (ADR-0136 amendment): picked where the report puts it, the patch shown when the ply is the patch's
      const spot = plySpot(report, frame, mark.ply);
      if (mark.ply.kind !== "parent") setInside(false);
      if (spot) setPicked({ part: spot.part, at: spot.at, place: HOME_PLACE });
      return;
    }
    setColour(mark.peak);
    const part = peakPart(report, values, fresh, mark.peak);
    const at = spots.find((s) => s.key === mark.peak)?.at ?? null;
    if (part) setPicked({ part, at, place: HOME_PLACE });
  }, [marks.shown?.n]); // eslint-disable-line react-hooks/exhaustive-deps -- a mark is shown once for each time it is asked
  useEffect(() => { marks.setSubject(null); }, [values]); // eslint-disable-line react-hooks/exhaustive-deps -- the chat's subject holds the values' own numbers: new values end it
  const legend = legendWords(report, values, frame, colour);
  const top = colour === "peel" ? tops.peel ?? 1 : tops.shear;
  const stress = report.units.stress;
  const stageTools = (
    <StageTools testId="repair-model-controls">
      <ToolGroup label="What the model area shows" value={model ? "model" : "drawings"} onPick={(id) => setShown3d(id === "model")} items={[
        { id: "model", label: "3D repair", disabled: !sized, title: sized ? undefined : "State the panel's length and width to see it in 3D", testId: "repair-show-model" },
        { id: "drawings", label: "Drawings", testId: "repair-show-drawings" }]} />
      {model ? (
        <>
          {values ? <ToolGroup label="What colours the bond" value={colour} onPick={setColour} items={[
            { id: "shear", label: "Shear", testId: "repair-colour-shear" },
            { id: "peel", label: "Peel", disabled: tops.peel === null, title: tops.peel === null ? "The hand calculation has no peel: solve the slice for it" : "The bond's peel stress", testId: "repair-colour-peel" }]} /> : null}
          <ToolToggles label="How it is drawn" items={[{ id: "inside", label: "See through the patch", title: "Set the patch and cover aside to see the adhesive and the steps", on: inside, onToggle: () => setInside((v) => !v), testId: "repair-inside" }]} />
          <ToolGroup label="Look from" value={null} onPick={(view) => setLook((v) => ({ view, n: v.n + 1 }))} items={[
            { id: "home", label: "Iso", title: "The repair", testId: "repair-look-home" }, { id: "section", label: "Side", title: "Square on to the cut along the load, where the bond is coloured", testId: "repair-look-section" },
            { id: "top", label: "Top", title: "The whole panel from above", testId: "repair-look-top" }]} />
          <label className="st-pick"><span className="sr-only">Part</span>
            <select value={picked ? String(picked.part.region) : ""} data-testid="repair-part-pick" onChange={(e) => (e.target.value === "" ? setPicked(null) : pick({ region: Number(e.target.value), point: null }))}>
              <option value="">Pick a part</option>
              {report.regions.map((g, i) => <option key={i} value={i}>{regionTitle(g)}</option>)}
            </select></label>
        </>
      ) : null}
    </StageTools>
  );
  const modelKey = (
    <div className="st-key" data-testid="repair-legend">
      <div className="part-field-legend-t">{legend.title}</div>
      {values ? (
        <>
          <div className="studio-legend-bar" style={{ background: colour === "peel" ? PEEL_GRADIENT : SHEAR_GRADIENT }} aria-hidden="true" />
          <div className="cv-legend-ends" aria-hidden="true">
            {colour === "peel" ? <><span>−{shown(top)}</span><span>0</span><span>{shown(top)} {stress}</span></>
              : <><span>0</span><span>{shown(top / 2)}</span><span>{shown(top)} {stress}</span></>}
          </div>
        </>
      ) : null}
      <div className="part-field-legend-n">{legend.note}</div>
    </div>
  );
  // the bond's graph in the band under the model: the hand calculation's shear, and the solved slice's shear and peel once it is solved
  const bondLines = fresh ? sliceLines(fresh) : null;
  const differ = fresh ? twoAnswersDiffer(fresh) : null;
  return (
    <div className={`wing-stage ${model ? "wing-model-stage" : "wing-canvas"} repair-canvas`} data-testid="repair-stage" data-state={stale ? "stale" : "current"} data-shows={model ? "model" : "drawings"}>
      {model ? (
        <RepairModel3D report={report} frame={frame} values={values} colour={colour} inside={inside} look={look} spots={spots}
          picked={picked?.part ?? null} pickedAt={picked?.at ?? null} onPick={pick} />
      ) : (
        <div className="repair-views">
          <figure className="wing-figure">
            <h3>The slice through the repair</h3>
            <SliceDrawing report={report} views={views} />
            <SliceLegend report={report} />
          </figure>
          <figure className="wing-figure">
            <h3>The adhesive&apos;s stresses along the bond</h3>
            <BondChart report={report} views={views} slice={slice} stale={solveStale} />
          </figure>
          {sized ? null : <p className="band-note" data-testid="repair-panel-needed">The 3D view needs the panel&apos;s length and width: say them in the chat. The hand calculation does not use them.</p>}
          <p className="band-note" data-testid="repair-slice-caption">{sliceCaption(report, views)} The chart stands under it on the same scale.</p>
        </div>
      )}
      <Slot name="view">
        <div className="st-view" data-testid="repair-card-views">
          {stageTools}
          {model ? modelKey : null}
        </div>
      </Slot>
      {model ? <StageHint>Drag to turn, scroll to zoom, click a part for its numbers</StageHint> : null}
      {pickedWords && picked ? (
        <Slot name="over">
          <div className="studio-panel studio-readout cv-readout wing-part-readout" data-testid="repair-part" data-part={report.regions[picked.part.region]?.name ?? ""}
            data-point={picked.part.point === null ? "" : String(picked.part.point)} style={picked.place}>
            <h3><span data-testid="repair-part-title">{pickedWords.title}</span>
              <button type="button" className="icon-button cv-readout-close" onClick={() => setPicked(null)} title="Close" data-testid="repair-part-close">
                <X size={14} aria-hidden={true} /><span className="sr-only">Close the part&apos;s numbers</span></button></h3>
            {pickedWords.lines.map((line) => <p key={line}>{line}</p>)}
            {/* the part becomes the chat's subject: its numbers answered there, and the questions after it read as about it (ADR-0159) */}
            <button type="button" className="studio-text-button cv-readout-ask" data-testid="repair-part-ask"
              onClick={() => marks.ask({ key: `${picked.part.region}|${picked.part.point ?? ""}`, title: pickedWords.title, lines: pickedWords.lines, part: picked.part })}>Ask about this part</button>
          </div>
        </Slot>
      ) : null}
      {/* the verdict (results plan, slice 2), from the most complete run made for the repair as it is, its values and what can be run next */}
      <Slot name="answer">
        <section className="band-answer" data-testid="repair-answer">
          {problem ? <p className="studio-alert" role="alert">{problem} The results shown are for the last repair that could be worked.</p> : null}
          <AnswerBasis lines={basis} />
          <CardVerdictLine stale={stale} verdict={repairVerdict(report, { slice: fresh, bond: bondStale ? null : run, plies: pliesStale ? null : carried })} />
          <dl className="band-rows" data-testid="repair-rows">{repairRows(report, fresh, false).map((r) => <div key={r.is}><dt>{r.is}</dt><dd>{r.value}</dd></div>)}</dl>
          {slice && solveStale ? <p className="band-note" data-testid="repair-slice-short">The slice was solved for the repair as it was. Solve it again for this one.</p>
            : !slice && needs.length ? <p className="band-note" data-testid="repair-slice-short">{needsWords(needs)}</p> : null}
          {solveProblem ? <p className="studio-alert" role="alert">{solveProblem}</p> : null}
          {runWords ? (
            <p className="band-note" data-testid="repair-bond-short">{bondStale ? "The bond was followed for the repair as it was. Follow it again for this one."
              : `Bond followed: ${runWords.card}`}</p>
          ) : null}
          {bondProblem ? <p className="studio-alert" role="alert" data-testid="repair-bond-problem-here">{bondProblem}</p> : null}
          {plies && carriedLine ? (
            carriedLine.alert ? <p className="studio-alert" role="alert" data-testid="repair-plies-short">{carriedLine.text}</p>
              : <p className="band-note" data-testid="repair-plies-short">{carried && pliesStale ? "The repair was carried as it was. Carry it again for this one."
                : carried ? `Carried with the plies damaging: ${pliesWords(carried).card}` : carriedLine.text}</p>
          ) : null}
          {pliesProblem ? <p className="studio-alert" role="alert" data-testid="repair-plies-problem-here">{pliesProblem}</p> : null}
          <div className="band-actions">
            {!slice || solveStale ? (
              can ? <button type="button" className="studio-text-button" onClick={() => void solveSlice()} disabled={solving} data-testid="repair-solve-here">{solving ? "Solving the slice…" : slice ? "Solve the slice again" : "Solve the slice"}</button>
                : needs.length ? <button type="button" className="studio-text-button" onClick={() => showPanel("repair-solve")}>What it needs</button> : null
            ) : null}
            {canFollow && (!run || bondStale) ? (
              <button type="button" className="studio-text-button" onClick={() => void followBond()} disabled={following} title="Follow the bond until it lets go" data-testid="repair-bond-here">
                {following ? "Following the bond…" : run ? "Follow the bond again" : "Follow the bond"}</button>
            ) : null}
            {canCarry && (!carried || pliesStale) ? (
              <button type="button" className="studio-text-button" onClick={() => void carryPlies()} disabled={carryingNow} title="Carry the repair, its plies damaging, until it cannot hold the load" data-testid="repair-plies-here">
                {carryingNow ? "Carrying the repair…" : plies ? "Carry the repair again" : "Carry the repair"}</button>
            ) : null}
            {slots ? <DetailsToggle open={slots.details} onToggle={slots.setDetails} /> : null}
          </div>
          {report.lap.answer?.elastic_limit_load !== undefined ? <p className="band-note" data-testid="repair-not-strength">{NOT_THE_STRENGTH}</p> : null}
        </section>
      </Slot>
      <Slot name="chart">
        {views.lap || fresh ? (
          <figure className="band-plot" data-testid="repair-bond-graph">
            <figcaption><span>{fresh ? "Shear and peel in the bond" : "Shear in the bond"}, {unitText(stress)}</span></figcaption>
            <RepairBond worked={{ report, views, repair: answer.repair }} slice={bondLines} tall={BAND} testId="repair-chart" />
          </figure>
        ) : null}
      </Slot>
      <Slot name="details">
        <section className="studio-panel wing-answer" data-testid="repair-answer-full">
          <p className="cv-eyebrow">Patch repair · the bondline by hand</p>
          <h2 data-testid="repair-headline">{words.headline}</h2>
          <p data-testid="repair-detail">{words.detail}</p>
          <p className="studio-muted">{words.facts.join(" · ")}{stale ? " · updating for your last change" : ""}</p>
        </section>
        {slice ? (
          <section className="studio-panel">
            <h3>The solved slice</h3>
            <SliceResults slice={slice} stale={solveStale} />
          </section>
        ) : null}
        {run ? (
          <section className="studio-panel" data-testid="repair-bond-section">
            <h3>The bond followed until it lets go</h3>
            <BondResults bond={run} stale={bondStale} slice={solveStale ? null : slice} />
            <figure className="wing-figure">
              <h4>The load against the length of bond past its strength</h4>
              <LoadCurve bond={run} />
            </figure>
            {!bondStale && run.let_go ? (
              <figure className="wing-figure">
                <h4>The adhesive&apos;s shear stress along the bond</h4>
                <LetGoChart report={report} views={views} bond={run} />
              </figure>
            ) : null}
          </section>
        ) : null}
        {carried ? (
          <section className="studio-panel" data-testid="repair-plies-section">
            <h3>The repair carried until it cannot hold the load</h3>
            <PliesResults plies={carried} finer={carriedFiner} third={carriedSettle} stale={pliesStale} />
            <figure className="wing-figure">
              <h4>{carried.model.gauge ? "The loads held against the strain the gauge reads" : <>The loads held against the movement of the panel&apos;s end</>}</h4>
              <HeldCurve plies={carried} />
            </figure>
          </section>
        ) : null}
        {views.lap || slice ? (
          <section className="studio-panel">
            <h3>Force along the slice</h3>
            <ForceChart report={report} views={views} slice={solveStale ? null : slice} />
          </section>
        ) : null}
        <section className="studio-panel">
          <h3>The lap, by hand</h3>
          <LapTable report={report} />
        </section>
        <section className="studio-panel">
          <h3>The repair as measured</h3>
          <SizesTable report={report} />
        </section>
        <section className="studio-panel">
          <h3>What these numbers are not</h3>
          {differ ? <p data-testid="repair-two-differ">{differ}</p> : null}
          <Limits />
        </section>
      </Slot>
    </div>
  );
}
