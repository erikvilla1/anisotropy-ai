"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { X } from "lucide-react";
import { answerWords, bondWords, needsWords, NOT_THE_STRENGTH, panelStated, pliesLine, pliesWords, repairVerdict, shown, twoAnswersDiffer, unitText, type RepairAnswer } from "@/lib/repair";
import {
  bondValues, legendWords, partWords, peakPart, peakSpots, PEEL_GRADIENT, plySpot, regionTitle, repairFrame, scaleTops, SHEAR_GRADIENT, type BondValues, type RepairPart,
} from "@/lib/repair-model";
import { linkedRows, nearestPoint, partPlace, pointWords, repairMarks } from "@/lib/repair-links";
import { sliceLines, type SliceLines } from "@/lib/repair-card";
import type { RepairMark, RepairSubject } from "@/lib/repair-chat";
import { useHover, useModelMarks } from "./model-mark";
import { CardVerdictLine } from "./card-verdict";
import { DetailsToggle, Slot, useCanvasSlots } from "./canvas-slots";
import { RepairModel3D, type RepairColour, type RepairLook } from "./repair-model-3d";
import { showPanel } from "./panels/step-panel";
import { pliesUnderWay, useRepair } from "./repair-context";
import { AnswerBasis } from "./answer-basis";
import { BondResults, Limits, LapTable, PliesResults, SizesTable, SliceResults } from "./repair-details";
import { RepairBond } from "./repair-answer-card";
import { StageHint, StageMenu, StageTools, ToolGroup } from "./stage-tools";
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

/** The bond's graph, on the same place as the model (ADR-0227 amendment 4): the pointer finds the nearest solved point, which the model marks
 * too, and what the model points at is marked here; a press keeps it. */
function LinkedBond({ answer, values, slice, shows, model }: { answer: RepairAnswer; values: BondValues | null; slice: SliceLines | null; shows: "shear" | "peel"; model: boolean }) {
  const { hover, picked, pick } = useModelMarks<RepairMark, RepairSubject, RepairPart>();
  const on = useHover(hover, (h) => h?.part ?? null), part = on && on.point !== null ? on : picked?.part ?? null;
  const said = pointWords(answer.report, values, part, shows), line = values?.lines.find((l) => l.region === part?.region), at = part?.point ?? null;
  const y = line && at !== null && line.r.length > 1 ? (shows === "peel" && line.peel ? line.peel : line.shear)[at] : null;
  return (
    <RepairBond worked={{ report: answer.report, views: answer.views, repair: answer.repair }} slice={slice} tall={BAND} testId="repair-chart" only={shows}
      cursor={said && line && at !== null ? { x: line.r[at], y, said: `${said.from}: ${shows} ${said.value}` } : null}
      onCursor={(r) => { const near = r === null ? null : nearestPoint(values, r, shows); const now = hover.get()?.part; if (now?.region !== near?.region || now?.point !== near?.point) hover.set(near ? { part: near } : null); }}
      onPick={model ? (r) => { const near = nearestPoint(values, r, shows); if (near) pick({ part: near }); } : undefined} />
  );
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
  const [labelled, setLabelled] = useState(true);
  // the one place the page points at: the model, the graph, the plies' list, the rows of the answer and the chat's marks all pick it
  const marks = useModelMarks<RepairMark, RepairSubject, RepairPart>();
  const { picked, pick, hover } = marks;
  const fresh = solveStale ? null : slice;
  const frame = useMemo(() => repairFrame(report, views, answer.repair), [report, views, answer.repair]);
  const values = useMemo(() => bondValues(report, views, fresh), [report, views, fresh]);
  useEffect(() => { pick(null); hover.set(null); }, [values, pick, hover]); // a point is the values' own: new values clear it
  const tops = scaleTops(values);
  const colour: RepairColour = colourAsked === "peel" && tops.peel !== null ? "peel" : "shear";
  const model = shown3d && sized && slots !== null;
  const pickedWords = model && picked ? partWords(report, values, fresh, picked.part) : null;
  const pickedAt = useMemo(() => (picked ? picked.at ?? partPlace(report, frame, values, picked.part) : null), [picked, report, frame, values]);
  const peakAt = useMemo(() => peakSpots(report, values, fresh, frame).find((s) => s.key === colour)?.at ?? null, [report, values, fresh, frame, colour]);
  const drawn = useMemo(() => { const all = repairMarks(report, values, fresh, frame, colour, pickedAt); return labelled ? all : { ...all, labels: all.labels.filter((l) => l.id === "peak"), arrows: [], held: [] }; }, [report, values, fresh, frame, colour, pickedAt, labelled]);
  // a ply of the patch picked from the list, the answer or the chat is shown, not left set aside
  const pickedKind = picked ? report.regions[picked.part.region]?.kind : null;
  useEffect(() => { if (pickedKind === "patch" || pickedKind === "cover") setInside(false); }, [pickedKind]);
  // the part's numbers beside the point clicked, on the side with room, as the wing's; picked anywhere else, top left
  const over = slots?.places.over ?? null, pointer = picked?.pointer ?? null;
  const pickedPlace = useMemo((): { left?: number; right?: number; top: number | string } => {
    const box = over?.getBoundingClientRect();
    if (!box || !pointer) return HOME_PLACE;
    const x = pointer.x - box.left, y = pointer.y - box.top, top = Math.max(8, Math.min(y - 40, box.height - 220));
    return x > box.width * 0.55 ? { right: Math.max(8, box.width - x + 16), top } : { left: Math.min(x + 16, Math.max(8, box.width - 330)), top };
  }, [over, pointer]);
  const clicked = useCallback((part: RepairPart | null, at: [number, number, number] | null = null, where: { x: number; y: number } | null = null) => pick(part ? { part, at, pointer: where } : null), [pick]);
  // an answer of the chat that points at the bond (results plan, slice 5; ADR-0159): the 3D repair shown, coloured by the stress the
  // answer names, and the point of the peak picked where the report puts it, its numbers over the model
  useEffect(() => {
    const mark = marks.shown?.mark;
    if (!mark) return;
    setShown3d(true);
    if ("ply" in mark) {
      // a ply named by the answer (ADR-0136 amendment): picked where the report puts it
      const spot = plySpot(report, frame, mark.ply);
      if (spot) pick({ part: spot.part, at: spot.at });
      return;
    }
    setColour(mark.peak);
    const part = peakPart(report, values, fresh, mark.peak);
    if (part) pick({ part });
  }, [marks.shown?.n]); // eslint-disable-line react-hooks/exhaustive-deps -- a mark is shown once for each time it is asked
  useEffect(() => { marks.setSubject(null); }, [values]); // eslint-disable-line react-hooks/exhaustive-deps -- the chat's subject holds the values' own numbers: new values end it
  const legend = legendWords(report, values, frame, colour);
  const top = colour === "peel" ? tops.peel ?? 1 : tops.shear;
  const stress = report.units.stress;
  const lookFrom = (view: RepairLook["view"]) => () => setLook((v) => ({ view, n: v.n + 1 }));
  // four buttons at most over the model, each a short list (ADR-0227 amendment 4)
  const stageTools = (
    <StageTools testId="repair-model-controls">
      {model ? (
        <>
          {values ? <StageMenu label={colour === "peel" ? "Peel stress" : "Shear stress"} name="Result" testId="repair-menu-result" groups={[{ items: [
            { id: "shear", label: "Shear stress", on: colour === "shear", onPick: () => setColour("shear"), testId: "repair-colour-shear" },
            { id: "peel", label: "Peel stress", on: colour === "peel", onPick: () => setColour("peel"), disabled: tops.peel === null, title: tops.peel === null ? "The hand calculation has no peel: solve the slice for it" : "What pulls the patch off", testId: "repair-colour-peel" }] }]} /> : null}
          <StageMenu label="Layers" testId="repair-menu-layers" groups={[{ many: true, items: [
            { id: "inside", label: "See through the patch", title: "Set the patch and cover aside to see the adhesive and the steps", on: inside, onPick: () => setInside((v) => !v), testId: "repair-inside" },
            { id: "labels", label: "Load, support and first ply", on: labelled, onPick: () => setLabelled((v) => !v), testId: "repair-labels" }] }]} />
          <StageMenu label="View" testId="repair-menu-view" groups={[{ items: [
            { id: "home", label: "Isometric", title: "The repair", onPick: lookFrom("home"), testId: "repair-look-home" },
            { id: "section", label: "Front, on the cut", title: "Square on to the cut along the load, where the bond is coloured", onPick: lookFrom("section"), testId: "repair-look-section" },
            ...(peakAt ? [{ id: "peak", label: "Close-up on the peak", title: `Where the ${colour} is largest`, onPick: lookFrom("peak"), testId: "repair-look-peak" }] : []),
            { id: "top", label: "Top", title: "The whole panel from above", onPick: lookFrom("top"), testId: "repair-look-top" }] }]} />
          <StageMenu label="More" testId="repair-menu-more" end groups={[{ items: [{ id: "drawings", label: "Drawings", title: "The slice and the bond's graph drawn flat", onPick: () => setShown3d(false), testId: "repair-show-drawings" }] }]}>
            <label>Pick a part
              <select value={picked ? String(picked.part.region) : ""} data-testid="repair-part-pick" onChange={(e) => pick(e.target.value === "" ? null : { part: { region: Number(e.target.value), point: null } })}>
                <option value="">None</option>
                {report.regions.map((g, i) => <option key={i} value={i}>{regionTitle(g)}</option>)}
              </select></label>
          </StageMenu>
        </>
      ) : (
        <ToolGroup label="What the model area shows" value="drawings" onPick={() => setShown3d(true)} items={[
          { id: "model", label: "Back to the model", disabled: !sized, title: sized ? undefined : "State the panel's length and width to see it in 3D", testId: "repair-show-model" }]} />
      )}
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
  const rows = linkedRows(report, values, fresh, frame);
  return (
    <div className={`wing-stage ${model ? "wing-model-stage" : "wing-canvas"} repair-canvas`} data-testid="repair-stage" data-state={stale ? "stale" : "current"} data-shows={model ? "model" : "drawings"}>
      {model ? (
        <RepairModel3D report={report} frame={frame} values={values} colour={colour} inside={inside} look={look} marks={drawn} hover={hover} peak={peakAt}
          picked={picked?.part ?? null} onPick={clicked} />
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
            data-point={picked.part.point === null ? "" : String(picked.part.point)} style={pickedPlace}>
            <h3><span data-testid="repair-part-title">{pickedWords.title}</span>
              <button type="button" className="icon-button cv-readout-close" onClick={() => pick(null)} title="Close" data-testid="repair-part-close">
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
          <dl className="band-rows" data-testid="repair-rows">{rows.map((r) => (
            <div key={r.is}><dt>{r.is}</dt><dd>{r.part && model ? (
              <button type="button" className="band-link" title="Show it on the model" onClick={() => { if (r.shows) setColour(r.shows); pick({ part: r.part! }); }}>{r.value}</button>
            ) : r.value}</dd></div>
          ))}</dl>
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
            <figcaption><span>{colour === "peel" ? "Peel" : "Shear"} in the bond, {unitText(stress)}</span></figcaption>
            <LinkedBond answer={answer} values={values} slice={bondLines} shows={colour} model={model} />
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
