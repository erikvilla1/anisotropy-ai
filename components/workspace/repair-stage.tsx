"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { X } from "lucide-react";
import { answerWords, bondWords, inSentence, needsWords, NOT_THE_STRENGTH, panelStated, pliesLine, pliesWords, repairVerdict, shown, twoAnswersDiffer, unitText, type RepairAnswer } from "@/lib/repair";
import {
  bondValues, partWords, peakPart, plySpot, regionTitle, repairFrame, type BondValues, type RepairPart,
} from "@/lib/repair-model";
import { byElement, fieldPeak, fieldTicks, fieldWords, ofPlies, plyLineOf, repairField, resultGap, resultUnit, RESULT_WORDS, RESULTS, type Result } from "@/lib/repair-field";
import { hoverWords, linkedRows, nearestPoint, partPlace, pointWords, repairMarks } from "@/lib/repair-links";
import { sliceLines, type SliceLines } from "@/lib/repair-card";
import { factorUnder, withFactorSaid } from "@/lib/repair-safety";
import { cutAt, cutSpan, cutWords, offCutNotes } from "@/lib/repair-view";
import { partSaid, type RepairMark, type RepairSubject } from "@/lib/repair-chat";
import { useHover, useModelMarks } from "./model-mark";
import { CardVerdictLine } from "./card-verdict";
import { DetailsToggle, Slot, useCanvasSlots } from "./canvas-slots";
import { useModelGround } from "@/components/studio/use-model-ground";
import { CATEGORICAL } from "@/lib/studio-colors";
import { CardPlot } from "./card-plot";
import { ModelLegend } from "./model-legend";
import { RepairModel3D, type RepairLook } from "./repair-model-3d";
import { showPanel } from "./panels/step-panel";
import { pliesUnderWay, useRepair } from "./repair-context";
import { AnswerBasis } from "./answer-basis";
import { BondResults, Limits, LapTable, PliesResults, SizesTable, SliceResults } from "./repair-details";
import { RepairBond } from "./repair-answer-card";
import { groundGroup, StageHint, StageMenu, StageSlider, StageSliders, StageToggle, StageTools, ToolGroup } from "./stage-tools";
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

/** The graph of the result shown, on the same place as the model (ADR-0227 amendment 4): along the bond, or along the ply `ply` for a ply's
 * own result. The pointer finds the nearest solved point, which the model marks too, and what the model points at is marked here; a press
 * keeps it. */
function LinkedGraph({ answer, values, slice, shows, model, ply }: { answer: RepairAnswer; values: BondValues | null; slice: SliceLines | null; shows: Result; model: boolean; /** the ply drawn where none is pointed at: the one with the largest value */ ply: number | null }) {
  const { hover, picked, pick } = useModelMarks<RepairMark, RepairSubject, RepairPart>();
  const { report, views } = answer, on = useHover(hover, (h) => h?.part ?? null), part = on && on.point !== null ? on : picked?.part ?? null;
  const plies = ofPlies(shows), region = [picked?.part.region, ply].find((r) => r !== undefined && r !== null && plyLineOf(values, r, shows)) ?? null;
  const said = pointWords(report, values, part, shows), at = part?.point ?? null, length = unitText(report.units.length);
  const move = (r: number | null) => { const near = r === null ? null : nearestPoint(values, r, shows, region), now = hover.get()?.part; if (now?.region !== near?.region || now?.point !== near?.point) hover.set(near ? { part: near } : null); };
  const keep = model ? (r: number) => { const near = nearestPoint(values, r, shows, region); if (near) pick({ part: near }); } : undefined;
  if (plies) {
    const line = region === null ? null : plyLineOf(values, region, shows);
    if (!line || region === null) return null;
    const g = report.regions[region], from = line.r[0], to = Math.min(line.r[line.r.length - 1], 1.2 * Math.max(...report.regions.filter((h) => h.kind !== "parent").map((h) => h.r1)));
    const points = line.r.map((x, i) => ({ x, y: line.v[i] })).filter((p) => p.x <= to * (1 + 1e-9)), unit = resultUnit(report, shows);
    const steps = views.boundaries.map((b) => b.r).filter((r) => r > from && r < to).sort((p, q) => p - q);
    const own = part?.region === region && at !== null && line.r[at] <= to * (1 + 1e-9); // a point of the ply past what is drawn is said, not marked
    return (
      <CardPlot testId="repair-chart" tall={BAND} series={[{ name: regionTitle(g), color: CATEGORICAL[0], points }]} unit={unit} across={`${length} from the middle`}
        bounds={[{ x: g.r0, label: shown(g.r0, 3) }, ...steps.filter((r) => r > g.r0).map((r) => ({ x: r, label: shown(r, 3) })), { x: to, label: shown(to, 3) }]}
        alt={`${RESULT_WORDS[shows]} of ${regionTitle(g)} in ${unit}, from the repair's middle outward`}
        cursor={own && said ? { x: line.r[at], y: line.v[at], said: `${said.from}: ${said.value}` } : null} onCursor={move} onPick={keep} />
    );
  }
  const line = values?.lines.find((l) => l.region === part?.region);
  const y = line && at !== null && line.r.length > 1 ? (shows === "peel" && line.peel ? line.peel : line.shear)[at] : null;
  return (
    <RepairBond worked={{ report, views, repair: answer.repair }} slice={slice} tall={BAND} testId="repair-chart" only={shows === "peel" ? "peel" : "shear"}
      cursor={said && line && at !== null ? { x: line.r[at], y, said: `${said.from}: ${shows} ${said.value}` } : null} onCursor={move} onPick={keep} />
  );
}

/** What the graph draws: the bond's stress, or the one ply's result, its mean through the ply. */
function GraphTitle({ answer, values, shows, ply }: { answer: RepairAnswer; values: BondValues | null; shows: Result; ply: number | null }) {
  const { picked } = useModelMarks<RepairMark, RepairSubject, RepairPart>(), report = answer.report, unit = resultUnit(report, shows);
  if (!ofPlies(shows)) return <figcaption><span>{shows === "peel" ? "Peel" : "Shear"} in the bond, {unit}</span></figcaption>;
  const region = [picked?.part.region, ply].find((r) => r !== undefined && r !== null && plyLineOf(values, r, shows));
  return <figcaption><span>{RESULT_WORDS[shows]}, {unit}{region === undefined || region === null ? "" : `, ${inSentence(regionTitle(report.regions[region]))}`}</span></figcaption>;
}

function Answer({ answer, stale, problem }: { answer: RepairAnswer; stale: boolean; problem: string }) {
  const { report, views, needs } = answer;
  const { repair, solve, solveStale: solveOld, solveFollows, solving, solveSlice, solveProblem, bond, bondStale, following, followBond, bondProblem, bondNeeds,
    plies, pliesFiner, pliesSettle, pliesStale, carrying, pliesProblem, pliesNeeds, carryPlies, basis, stated } = useRepair();
  const sized = panelStated(answer.repair); // the 3D view draws the whole panel, so it needs its size; the hand calculation does not
  const slots = useCanvasSlots();
  const words = answerWords(report);
  const slice = solve?.report ?? null, solveStale = solveOld && !solveFollows; // a slice that goes with the load is on its way, not out of date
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
  const [inside, setInside] = useState(false); // the patch and its cover left out, to see the bond and the steps
  const [asked, setAsked] = useState<Result | "none" | null>(null); // null until one is picked
  const [mesh, setMesh] = useState(true);
  const [bondOnly, setBondOnly] = useState(false);
  const [thick, setThick] = useState(false); // the thickness at the plan's own scale
  const [ground, setGround] = useModelGround();
  const [look, setLook] = useState<RepairLook>({ view: "home", n: 0 });
  const [labelled, setLabelled] = useState(true);
  const [cut, setCut] = useState(0); // 0, the middle, is where the slice is solved
  const [apart, setApart] = useState(0);
  // the one place the page points at: the model, the graph, the plies' list, the rows of the answer and the chat's marks all pick it
  const marks = useModelMarks<RepairMark, RepairSubject, RepairPart>();
  const { picked, pick, hover } = marks;
  const fresh = solveStale ? null : slice;
  const verdict = repairVerdict(report, { slice: fresh, bond: bondStale ? null : run, plies: pliesStale ? null : carried, repair });
  // what became of a factor of safety stated is said once under the results, or in each line where that one is not shown (ADR-0136 amendment 14)
  const noted = report.lap.answer?.elastic_limit_load !== undefined || verdict.value !== null, beside = (said: string) => (stated === undefined ? said : noted ? factorUnder(said) : withFactorSaid(said, stated));
  const larger = useMemo(() => repairFrame(report, views, answer.repair), [report, views, answer.repair]);
  const frame = useMemo(() => (thick ? { ...larger, k: 1 } : larger), [larger, thick]);
  const values = useMemo(() => bondValues(report, views, fresh), [report, views, fresh]);
  // a point is a place of the values': values at other places clear it, and the same slice at another load does not
  const places = useMemo(() => JSON.stringify([values?.source, frame, report.regions, values?.lines.map((l) => [l.region, l.r]), values?.plies.map((p) => [p.region, p.r])]), [values, frame, report]);
  useEffect(() => { pick(null); hover.set(null); }, [places, pick, hover]);
  useEffect(() => { setCut(0); }, [frame.b]);
  useEffect(() => { if (picked && picked.part.point !== null) setCut(0); }, [picked]); // a solved point is on the cut through the middle
  // the result asked for, else the stress along the load on the whole solved slice; the bond's shear where the repair as it is worked now
  // has none of it; none, the parts in their own colours
  const wants: Result = asked === "none" || asked === null ? "load" : asked, shows: Result = resultGap(wants, values) ? "shear" : wants, plain = asked === "none";
  const field = useMemo(() => (plain || cut !== 0 ? null : repairField(report, values, frame, shows, bondOnly)), [plain, cut, report, values, frame, shows, bondOnly]);
  const model = shown3d && sized && slots !== null;
  const pickedWords = useMemo(() => {
    if (!model || !picked) return null;
    const said = partSaid(partWords(report, values, fresh, picked.part), stated), own = picked.part.cell === undefined || !field ? null : hoverWords(report, values, { ...picked.part, point: null }, shows, field);
    return own?.note && byElement(shows) ? { ...said, lines: [`This element: ${own.head.replace(/^./, (c) => c.toLowerCase())}, ${own.note.split(",")[0]}.`, ...said.lines] } : said;
  }, [model, picked, report, values, fresh, field, shows, stated]);
  const pickedAt = useMemo(() => (!picked ? null : picked.at && picked.at[1] >= cut - 1e-6 * frame.b ? picked.at : partPlace(report, frame, values, picked.part, cut)), [picked, report, frame, values, cut]);
  const peak = useMemo(() => fieldPeak(report, values, fresh, frame, shows, ofPlies(shows) ? null : peakPart(report, values, fresh, shows)), [report, values, fresh, frame, shows]);
  const drawn = useMemo(() => { const all = { ...repairMarks(report, values, fresh, frame, plain ? null : shows, pickedAt, cut), pickedPart: picked?.part.region }; return labelled ? all : { ...all, labels: all.labels.filter((l) => l.id === "peak"), arrows: [], held: [] }; }, [report, values, fresh, frame, plain, shows, pickedAt, picked, cut, labelled]);
  // a ply of the patch picked from the list, the answer or the chat is shown, not left out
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
  // an answer of the chat that points at the bond (results plan, slice 5; ADR-0159): the 3D repair shown, coloured by the result the
  // answer names, and the point of the peak picked where the report puts it, its numbers over the model
  useEffect(() => {
    const mark = marks.shown?.mark;
    if (!mark) return;
    setShown3d(true); setCut(0);
    if ("ply" in mark) {
      // a ply named by the answer (ADR-0136 amendment): picked where the report puts it
      const spot = plySpot(report, frame, mark.ply);
      if (spot) { setAsked("used"); pick({ part: spot.part, at: spot.at }); }
      return;
    }
    setAsked(mark.peak);
    const part = peakPart(report, values, fresh, mark.peak);
    if (part) pick({ part });
  }, [marks.shown?.n]); // eslint-disable-line react-hooks/exhaustive-deps -- a mark is shown once for each time it is asked
  useEffect(() => { marks.setSubject(null); }, [values]); // eslint-disable-line react-hooks/exhaustive-deps -- the chat's subject holds the values' own numbers: new values end it
  const legend = fieldWords(report, values, fresh, field, frame, shows);
  const lookFrom = (view: RepairLook["view"]) => () => { if (view === "peak") setCut(0); setLook((v) => ({ view, n: v.n + 1 })); };
  const show = (result: Result) => { setAsked(result); setCut(0); }; // a result is on the cut through the middle
  const span = cutSpan(frame), pull = () => { setApart((a) => (a > 0 ? 0 : 1)); if (look.view === "peak") lookFrom("home")(); };
  // four buttons at most over the model, each a short list (ADR-0227 amendment 4)
  const stageTools = (
    <StageTools testId="repair-model-controls">
      {model ? (
        <>
          {values ? <StageMenu label={plain ? "No result" : RESULT_WORDS[shows]} name="Result" testId="repair-menu-result" groups={[{ items: RESULTS.map((id) => {
            const why = resultGap(id, values);
            return { id, label: RESULT_WORDS[id], on: !plain && shows === id, onPick: () => show(id), disabled: why !== null, title: why ?? undefined, testId: `repair-colour-${id}` };
          }) }, { items: [{ id: "none", label: "No result", title: "The parts in their own colors", on: plain, onPick: () => setAsked("none"), testId: "repair-colour-none" }] }]} /> : null}
          <StageMenu label="Layers" testId="repair-menu-layers" groups={[{ many: true, items: [
            { id: "inside", label: "Hide the patch", title: "Leave the patch and its cover out, to see the bond and the steps", on: inside, onPick: () => setInside((v) => !v), testId: "repair-inside" },
            { id: "bond", label: "Result on the bond only", on: bondOnly && !ofPlies(shows), onPick: () => setBondOnly((v) => !v), disabled: !values?.elements || ofPlies(shows), title: !values?.elements ? "Solve the slice to see its plies' values" : ofPlies(shows) ? "This result is of the plies" : undefined, testId: "repair-bond-only" },
            { id: "mesh", label: "Mesh lines", on: mesh && !!values?.elements, onPick: () => setMesh((v) => !v), disabled: !values?.elements, title: values?.elements ? "The solved elements" : "The hand calculation has no mesh", testId: "repair-mesh" },
            { id: "labels", label: "Load, support and first ply", on: labelled, onPick: () => setLabelled((v) => !v), testId: "repair-labels" }] }]} />
          <StageToggle on={apart > 0} onToggle={pull} title="Lift each part off the one under it" testId="repair-apart">Pull apart</StageToggle>
          <StageMenu label="View" testId="repair-menu-view" groups={[{ items: [
            { id: "home", label: "Isometric", title: "The repair", onPick: lookFrom("home"), testId: "repair-look-home" },
            { id: "section", label: "Front, on the cut", title: "Square on to the cut along the load", onPick: lookFrom("section"), testId: "repair-look-section" },
            ...(peak && !plain ? [{ id: "peak", label: "Close-up on the peak", title: `Where the ${RESULT_WORDS[shows].toLowerCase()} is largest`, onPick: lookFrom("peak"), testId: "repair-look-peak" }] : []),
            { id: "top", label: "Top", title: "The panel from above, behind the cut", onPick: lookFrom("top"), testId: "repair-look-top" }] }, groundGroup(ground, setGround)]} />
          <StageMenu label="More" testId="repair-menu-more" end groups={[
            larger.k > 1 ? { label: "Thickness", items: [
              { id: "larger", label: `Thickness drawn ${larger.k} times`, on: !thick, onPick: () => setThick(false), testId: "repair-thick-larger" },
              { id: "true", label: "True thickness", on: thick, onPick: () => setThick(true), testId: "repair-thick-true" }] } : null,
            { items: [{ id: "drawings", label: "Drawings", title: "The slice and the bond's graph drawn flat", onPick: () => setShown3d(false), testId: "repair-show-drawings" }] }]}>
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
  const modelKey = cut !== 0 ? <ModelLegend testId="repair-legend" title="No values on this cut" ticks={null} notes={offCutNotes(frame, !!fresh)} />
    : plain && values ? <ModelLegend testId="repair-legend" title="No result shown" ticks={null} notes={[legend.note[legend.note.length - 1]]} />
    : <ModelLegend testId="repair-legend" title={legend.title} from={legend.from} ticks={field ? fieldTicks(field) : null} notes={legend.note} />;
  // the bond's graph in the band under the model: the hand calculation's shear, and the solved slice's shear and peel once it is solved
  const bondLines = fresh ? sliceLines(fresh) : null;
  const differ = fresh ? twoAnswersDiffer(fresh) : null;
  const rows = linkedRows(report, values, fresh, frame);
  return (
    <div className={`wing-stage ${model ? "wing-model-stage" : "wing-canvas"} repair-canvas`} data-testid="repair-stage" data-state={stale ? "stale" : "current"} data-shows={model ? "model" : "drawings"}>
      {model ? (
        <RepairModel3D report={report} frame={frame} values={values} shows={shows} field={field} mesh={mesh} inside={inside} cut={cut} apart={apart} look={look} marks={drawn} hover={hover} peak={peak?.at ?? null}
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
      {model ? (
        <StageSliders>
          {apart > 0 ? <StageSlider label="Apart" min={0.05} max={1} step={0.05} value={apart} said={`${Math.round(100 * apart)} %`} onMove={setApart} testId="repair-apart-slider" /> : null}
          <StageSlider label="Cut" min={span.min} max={span.max} step={span.step} value={Math.max(cut, span.min)} said={cutWords(report, frame, cut, !!fresh)} onMove={(v) => setCut(cutAt(frame, v))} testId="repair-cut" />
        </StageSliders>
      ) : null}
      {model && !(apart > 0) ? <StageHint>Drag to turn, scroll to zoom, click a part for its numbers</StageHint> : null}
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
          <CardVerdictLine stale={stale || solveFollows} verdict={verdict} />
          <dl className="band-rows" data-testid="repair-rows">{rows.map((r) => (
            <div key={r.is}><dt>{r.is}</dt><dd>{r.part && model ? (
              <button type="button" className="band-link" title="Show it on the model" onClick={() => { if (r.shows) setAsked(r.shows); setCut(0); pick({ part: r.part! }); }}>{r.value}</button>
            ) : r.value}</dd></div>
          ))}</dl>
          {slice && solveStale ? <p className="band-note" data-testid="repair-slice-short">The slice was solved for the repair as it was. Solve it again for this one.</p>
            : !slice && needs.length ? <p className="band-note" data-testid="repair-slice-short">{needsWords(needs)}</p> : null}
          {solveProblem ? <p className="studio-alert" role="alert">{solveProblem}</p> : null}
          {runWords ? (
            <p className="band-note" data-testid="repair-bond-short">{bondStale ? "The bond was followed for the repair as it was. Follow it again for this one."
              : `Bond followed: ${beside(runWords.card)}`}</p>
          ) : null}
          {bondProblem ? <p className="studio-alert" role="alert" data-testid="repair-bond-problem-here">{bondProblem}</p> : null}
          {plies && carriedLine ? (
            carriedLine.alert ? <p className="studio-alert" role="alert" data-testid="repair-plies-short">{carriedLine.text}</p>
              : <p className="band-note" data-testid="repair-plies-short">{carried && pliesStale ? "The repair was carried as it was. Carry it again for this one."
                : carried ? `Carried with the plies damaging: ${beside(pliesWords(carried).card)}` : beside(carriedLine.text)}</p>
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
          {noted ? <p className="band-note" data-testid="repair-not-strength">{withFactorSaid(NOT_THE_STRENGTH, stated)}</p> : null}
        </section>
      </Slot>
      <Slot name="chart">
        {views.lap || fresh ? (
          <figure className="band-plot" data-testid="repair-bond-graph">
            <GraphTitle answer={answer} values={values} shows={shows} ply={peak?.part.region ?? null} />
            <LinkedGraph answer={answer} values={values} slice={bondLines} shows={shows} model={model} ply={peak?.part.region ?? null} />
          </figure>
        ) : null}
      </Slot>
      <Slot name="details">
        <section className="studio-panel wing-answer" data-testid="repair-answer-full">
          <p className="cv-eyebrow">Patch repair · the bondline by hand</p>
          <h2 data-testid="repair-headline">{words.headline}</h2>
          <p data-testid="repair-detail">{withFactorSaid(words.detail, stated)}</p>
          <p className="studio-muted">{words.facts.join(" · ")}{stale ? " · updating for your last change" : ""}</p>
        </section>
        {slice ? (
          <section className="studio-panel">
            <h3>The solved slice</h3>
            <SliceResults slice={slice} stale={solveStale} factor={stated} />
          </section>
        ) : null}
        {run ? (
          <section className="studio-panel" data-testid="repair-bond-section">
            <h3>The bond followed until it lets go</h3>
            <BondResults bond={run} stale={bondStale} slice={solveStale ? null : slice} factor={stated} />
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
            <PliesResults plies={carried} finer={carriedFiner} third={carriedSettle} stale={pliesStale} factor={stated} />
            <figure className="wing-figure">
              <h4>{carried.model.gauge ? "The loads held against the strain the gauge reads" : <>The loads held against the movement of the panel&apos;s end</>}{carried.range ? ", with the values as stated" : ""}</h4>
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
