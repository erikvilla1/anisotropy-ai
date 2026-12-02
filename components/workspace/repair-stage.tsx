"use client";

import { answerWords, bondWords, needsWords, pliesLine, pliesWords, repairVerdict, sentence, type RepairAnswer } from "@/lib/repair";
import { CardVerdictLine } from "./card-verdict";
import { DetailsToggle, Slot, useCanvasSlots } from "./canvas-slots";
import { showPanel } from "./panels/step-panel";
import { pliesUnderWay, useRepair } from "./repair-context";
import { BondResults, Limits, LapTable, PliesResults, SizesTable, SliceResults } from "./repair-details";
import { BondChart, ForceChart, HeldCurve, LetGoChart, LoadCurve, sliceCaption, SliceDrawing, SliceLegend } from "./repair-drawings";

/** The centre of the repair's page (ADR-0135): the half slice as the engine cut it, the adhesive's stresses along the bond under it on
 * the same scale, the answer in its short form in the card, and the tables under Details. On request the bond is followed until it
 * lets go (ADR-0140): the load at which it does, in this model, joins the card, and the path and the bond's state join Details.
 * The repair carried until its plies and its bond cannot hold the load (ADR-0141) joins them the same way, once its run is done.
 * Every number is the engine's or the solver's; the page picks, draws and words. */
export function RepairStage() {
  const { answer, stale, working, problem } = useRepair();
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
    plies, pliesFiner, pliesStale, carrying, pliesProblem, pliesNeeds, carryPlies } = useRepair();
  const slots = useCanvasSlots();
  const words = answerWords(report);
  const slice = solve?.report ?? null;
  const can = needs.length === 0 && !stale && !problem;
  const run = bond?.report ?? null;
  const canFollow = bondNeeds !== null && bondNeeds.length === 0 && !stale && !problem;
  const runWords = run ? bondWords(run) : null;
  const carried = plies?.state === "done" ? plies.report : null;
  const carriedFiner = pliesFiner?.state === "done" ? pliesFiner.report : null;
  const carriedLine = plies ? pliesLine(plies, pliesStale) : null;
  const canCarry = pliesNeeds !== null && pliesNeeds.length === 0 && !stale && !problem;
  const carryingNow = carrying || pliesUnderWay(plies);
  return (
    <div className="wing-stage wing-canvas repair-canvas" data-testid="repair-stage" data-state={stale ? "stale" : "current"}>
      <div className="repair-views">
        <figure className="wing-figure">
          <h3>The slice through the repair</h3>
          <SliceDrawing report={report} views={views} />
        </figure>
        <figure className="wing-figure">
          <h3>The adhesive&apos;s stresses along the bond</h3>
          <BondChart report={report} views={views} slice={slice} stale={solveStale} />
        </figure>
      </div>
      <Slot name="view">
        <div className="cv-model-words wing-card-views" data-testid="repair-card-views">
          <SliceLegend report={report} />
          <p data-testid="repair-slice-caption">{sliceCaption(report, views)} The chart stands under it on the same scale.</p>
        </div>
      </Slot>
      {/* the verdict under the project's stages (results plan, slice 2), from the most complete run made for the repair as it is; the
          hand calculation's answer in full opens the details */}
      <Slot name="project">
        <CardVerdictLine stale={stale} verdict={repairVerdict(report, { slice: solveStale ? null : slice, bond: bondStale ? null : run, plies: pliesStale ? null : carried })} />
      </Slot>
      <Slot name="answer">
        <section className="wing-answer cv-answer-short" data-testid="repair-answer">
          {problem ? <p className="studio-alert" role="alert">{problem} The results shown are for the last repair that could be worked.</p> : null}
          {slice ? (
            <p className="cv-answer-note" data-testid="repair-slice-short">{solveStale ? "The slice was solved for the repair as it was. Solve it again for this one."
              : `Solved slice: ${sentence(solve?.headline ?? "")}`}</p>
          ) : (
            <p className="cv-answer-note" data-testid="repair-slice-short">{needs.length ? needsWords(needs) : "The slice is not solved yet: it adds the peel stress and each ply's stresses."}</p>
          )}
          {solveProblem ? <p className="studio-alert" role="alert">{solveProblem}</p> : null}
          {runWords ? (
            <p className="cv-answer-note" data-testid="repair-bond-short">{bondStale ? "The bond was followed for the repair as it was. Follow it again for this one."
              : `Bond followed: ${runWords.card}`}</p>
          ) : null}
          {bondProblem ? <p className="studio-alert" role="alert" data-testid="repair-bond-problem-here">{bondProblem}</p> : null}
          {plies && carriedLine ? (
            carriedLine.alert ? <p className="studio-alert" role="alert" data-testid="repair-plies-short">{carriedLine.text}</p>
              : <p className="cv-answer-note" data-testid="repair-plies-short">{carried && pliesStale ? "The repair was carried as it was. Carry it again for this one."
                : carried ? `Carried with the plies damaging: ${pliesWords(carried).card}` : carriedLine.text}</p>
          ) : null}
          {pliesProblem ? <p className="studio-alert" role="alert" data-testid="repair-plies-problem-here">{pliesProblem}</p> : null}
          <div className="cv-answer-actions">
            {!slice || solveStale ? (
              can ? <button type="button" className="studio-text-button" onClick={() => void solveSlice()} disabled={solving} data-testid="repair-solve-here">{solving ? "Solving the slice…" : slice ? "Solve the slice again" : "Solve the slice"}</button>
                : needs.length ? <button type="button" className="studio-text-button" onClick={() => showPanel("repair-solve")}>What it needs</button> : null
            ) : null}
            {canFollow && (!run || bondStale) ? (
              <button type="button" className="studio-text-button" onClick={() => void followBond()} disabled={following} data-testid="repair-bond-here">
                {following ? "Following the bond…" : run ? "Follow the bond again" : "Follow the bond until it lets go"}</button>
            ) : null}
            {canCarry && (!carried || pliesStale) ? (
              <button type="button" className="studio-text-button" onClick={() => void carryPlies()} disabled={carryingNow} data-testid="repair-plies-here">
                {carryingNow ? "Carrying the repair…" : plies ? "Carry the repair again" : "Carry it until it cannot hold the load"}</button>
            ) : null}
            {slots ? <DetailsToggle open={slots.details} onToggle={slots.setDetails} /> : null}
          </div>
        </section>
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
            <PliesResults plies={carried} finer={carriedFiner} stale={pliesStale} />
            <figure className="wing-figure">
              <h4>The loads held against the movement of the panel&apos;s end</h4>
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
          <Limits />
        </section>
      </Slot>
    </div>
  );
}
