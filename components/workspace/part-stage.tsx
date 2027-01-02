"use client";

import { useEffect, useMemo, useRef, useState, type CSSProperties, type DragEvent } from "react";
import { FileUp, X } from "lucide-react";
import { BACKUP_NOTE } from "@/lib/backup-note";
import { STEP_ACCEPT } from "@/lib/step-file";
import { USED_GRADIENT } from "@/lib/wing-model";
import { pullStacks } from "@/lib/part-progressive";
import { EXAMPLE_PART, SECOND_RUNNING, partPeakSpot, partSpot, partVerdict, resultWords, roleTones, solvedAs, standingWords, usedRgb, wallWords } from "@/lib/part-page";
import { designAnswer, designRows, designVerdict, massWords, roundRows, stoppedWords } from "@/lib/part-design";
import { partRepairAnswer, partRepairVerdict, repairCardRows, repairRows, siteRows, type PartRepair } from "@/lib/part-repair";
import { NOT_THE_STRENGTH } from "@/lib/repair";
import { inchesFirst } from "@/lib/part-inches";
import { apartWords, AT_SUPPORT, topAtSupport, damageSaid, damageStands, damageVerdict, damageWaiting, drawnAsk, drawnResult, loadShown, loadsShown, notSince, said as both, stateOf, STATE_WORDS } from "@/lib/part-damage";
import { changesOf, loadsBefore } from "@/lib/part-changes";
import { PartChanges } from "./part-changes";
import { PartReportButton } from "./part-report";
import { DamageCard, DamageDetails, DamageViews, useDamageField, type DamageView } from "./part-damage";
import { patchDrawn } from "./part-damage-3d";
import { LapTable } from "./repair-details";
import { shown } from "@/lib/wing";
import { partSolveField, StudioError, type PartDesign, type PartMap, type PartResult, type PartSetup } from "@/lib/studio-api";
import { leftOutWords, readField, type PartField } from "@/lib/part-field";
import { DetailsToggle, SceneKey, SceneTools, Slot, useCanvasSlots } from "./canvas-slots";
import { StageHint, StageTools } from "./stage-tools";
import { PullDetails, PullPlot } from "./part-pull";
import { WallPlot } from "./wall-plot";
import { CardVerdictLine } from "./card-verdict";
import { usePart } from "./part-context";
import { PartModel3D } from "./part-model-3d";
import { PickReadout } from "./part-pick-readout";
import { clickedPlace, clicksAfter, pickOf, planPlaces } from "@/lib/part-clicks";
import { isWall, pickKey, type PartPick } from "@/lib/part-pick";
import { PartModelFiles } from "./part-model-files";
import { PlateOffer, PlateResults, usePlateRun } from "./part-plate";
import { JointOffer, JointWorked, useJointWork } from "./part-joint";
import { CaseControl } from "./part-case";
import { SizeStudyCard, SizeStudyDetails, SizeStudyOffer, useSizeRole, useSizeStudy } from "./part-size-study";
import { valueWords } from "@/lib/part-size-study";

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

/** The kept model deleted with its file (ADR-0206 amendment 6): asked once more in place, since nothing of it can be brought back. */
export function PartForget() {
  const { kept_as, forget } = usePart();
  const [state, setState] = useState<"idle" | "asking" | "deleting">("idle");
  const [problem, setProblem] = useState<string | null>(null);
  if (!kept_as) return null;
  const go = async () => { setState("deleting"); setProblem(null); const said = await forget(); if (said) { setProblem(said); setState("idle"); } };
  return (
    <>
      {state === "idle" ? <button type="button" className="studio-text-button" onClick={() => setState("asking")} data-testid="part-forget">Delete this project</button> : (
        <span className="part-forget-ask" data-testid="part-forget-ask">
          The model and its file are deleted for good. {BACKUP_NOTE}{" "}
          <button type="button" className="studio-text-button" disabled={state === "deleting"} onClick={() => void go()} data-testid="part-forget-yes">Delete</button>{" "}
          <button type="button" className="studio-text-button" disabled={state === "deleting"} onClick={() => setState("idle")} data-testid="part-forget-no">Keep</button>
        </span>
      )}
      {problem ? <p className="studio-alert" role="alert" data-testid="part-forget-problem">{problem}</p> : null}
    </>
  );
}

/** The example part brought as a file is: fetched from the site's own files and handed to the same reader (ADR-0172 amendment 4). */
export function PartExampleButton() {
  const { open, reading } = usePart();
  const [failed, setFailed] = useState(false);
  const bring = async () => {
    setFailed(false);
    try {
      const answer = await fetch(EXAMPLE_PART.path);
      if (!answer.ok) throw new Error(String(answer.status));
      await open(new File([await answer.blob()], EXAMPLE_PART.name));
    } catch { setFailed(true); }
  };
  return (
    <>
      <button type="button" className="studio-text-button" disabled={reading} onClick={() => void bring()} data-testid="part-example">
        Or try an example: {EXAMPLE_PART.says}</button>
      {failed ? <p className="studio-alert" role="alert" data-testid="part-example-problem">The example could not be fetched. Try again.</p> : null}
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
          <PartExampleButton />
          <p className="studio-hint">Each wall is read with what it is: a skin, a spar, a rib, a flange. The file is kept with your project, private to you, and deleted with it.</p>
        </>
      )}
      {problem ? <p className="studio-alert" role="alert" data-testid="part-problem">{problem}</p> : null}
    </div>
  );
}

/** A done solve's values by element and node (ADR-0223), read once the solve is the one shown; null before, for a design's or a repair's
 * result, and for a solve that kept none (one of before the field, or one whose field could not be written): the walls then keep one
 * colour each. */
function useResultField(apiBaseUrl: string, job: string | null, sample: number | null = null): PartField | null {
  const [read, setRead] = useState<{ job: string; sample: number | null; field: PartField } | null>(null);
  useEffect(() => {
    if (!job) return;
    const abort = new AbortController();
    partSolveField(apiBaseUrl, job, abort.signal, sample ?? undefined)
      .then((payload) => setRead({ job, sample, field: readField(payload) }))
      .catch((error: unknown) => { // a solve that kept none (404) is drawn as before; any other miss is said on the console only
        if (!abort.signal.aborted && !(error instanceof StudioError && error.status === 404)) console.warn("the solve's values by element were not drawn:", error);
      });
    return () => abort.abort();
  }, [apiBaseUrl, job, sample]);
  return read && read.job === job && read.sample === sample ? read.field : null;
}

/** The walls' key: each role in its tone before a solve, or the strength used once solved, the wing's legend; with the solve's values by
 * element drawn, their bands and what was left out of them. */
function Legend({ map, result, field, atSupport = false }: { map: PartMap; result: PartResult | null; field: PartField | null; atSupport?: boolean }) {
  const tones = roleTones(map);
  if (field) {
    return (
      <div className="studio-legend cv-legend part-field-key" data-testid="part-legend" data-shows="field">
        <SceneKey />
        {atSupport ? <div className="cv-legend-note" data-testid="part-field-at-support">{AT_SUPPORT}</div> : null}
        <div className="cv-legend-note">{(field.elements.length / 4).toLocaleString("en-US")} elements</div>
        {leftOutWords(field).map((line) => <div key={line} className="cv-legend-note" data-testid="part-field-left-out">{line}</div>)}
      </div>
    );
  }
  if (result) {
    return (
      <div className="studio-legend cv-legend wing-used-legend" data-testid="part-legend" data-shows="used">
        <div className="cv-legend-head"><span className="cv-legend-title">Strength used</span></div>
        <div className="studio-legend-bar" style={{ background: USED_GRADIENT }} aria-hidden="true" />
        <div className="cv-legend-ends" aria-hidden="true"><span>0 %</span><span>50 %</span><span>100 %</span></div>
        {/* a pull has no loads: its first solve is at the whole move stated with no ply failed (ADR-0172 amendment 22) */}
        <div className="cv-legend-note" data-testid="part-legend-note">{result.analysis === "progressive" && result.progressive?.raised === "moves"
          ? "One over each wall's lowest strength ratio, at the whole move stated with no ply failed. Red past 100 %: a ply fails before that move."
          : "One over each wall's lowest strength ratio, under the loads stated. Red past 100 %: a ply fails."}</div>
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
  const { apiBaseUrl, map, drawing, solve, setup, solvedSetup, solvedIn, touched, design, applied, kept, repair, repairedOn, designedOn, damage, runs, damageApart, inches, proposals, shownResult, clicks, setClicks } = usePart();
  const slots = useCanvasSlots();
  const joint = useJointWork(); // walls bonded along a lap worked by hand beside the part's own solve (ADR-0206 amendment 21)
  const plate = usePlateRun(); // the panel solved by the plate engine beside the part's own solve (ADR-0206 amendment 13)
  // a wall, or a hole, an edge or a corner of one (ADR-0172 amendment 13), and where on the screen it was pointed at or clicked
  const [pointed, setPointed] = useState<{ pick: PartPick; at: { x: number; y: number } | null } | null>(null);
  const [picked, setPicked] = useState<{ pick: PartPick; at: { x: number; y: number } | null } | null>(null);
  // the places clicked for the next message, tagged in the message box, and where a plan waiting for approval goes (ADR-0255)
  const clicked = useMemo(() => clicks.map(pickOf), [clicks]);
  const tagged = clicks.length > 0;
  useEffect(() => { if (!tagged) setPicked(null); }, [tagged]); // sent or taken off, a place is lit no more: only the plan's is
  const planned = useMemo(() => (map ? proposals.flatMap((plan) => planPlaces(plan, map)) : []), [proposals, map]);
  // the result the walls are coloured by: the solve's, or the verifying solve of a design applied (ADR-0172 amendment 2)
  const result = shownResult;
  const designed = design?.state === "done" ? design.result : null;
  // a repair worked on a wall (ADR-0172 amendment 3): its site ringed on the part, its answer in the card, its tables in the details
  const repaired = repair?.state === "done" ? repair.result : null;
  const ring = useMemo(() => (repaired ? { wall: repaired.wall.id, at: repaired.site.at_mm, diameter: repaired.repair.width_mm } : null), [repaired]);
  // damage on the part (ADR-0237): as a waiting plan says it, drawn before anything is solved; as the run has it; and once solved, the
  // patch or one of the three states, the one picked
  const waiting = useMemo(() => damageWaiting(proposals, inches), [proposals, inches]);
  // an answer worked before the setup changed is no longer the part's: the damage is drawn as one not solved (amendment 1)
  const changed = damageApart?.is === "changed" ? damageApart.what : null;
  const worked = damage?.job.state === "done" && !changed ? damage.job.result : null;
  // a plan on other damage takes the model from the answer before it: what is approved is what is drawn
  const answered = worked && (!waiting || JSON.stringify(waiting.asked.damage) === JSON.stringify(damage!.asked.damage)) ? worked : null;
  const [damageView, setDamageView] = useState<{ job: string; view: DamageView } | null>(null);
  const damageShown: DamageView = damage && damageView?.job === damage.job.job_id ? damageView.view : answered?.patch ? "patch" : "damaged";
  const damageAt = useMemo(() => (answered ? drawnResult(answered, map) : waiting ? drawnAsk(waiting.asked, map) : damage && !worked ? drawnAsk(damage.asked, map) : null),
    [answered, waiting, damage, worked, map]);
  const placeDrawn = useMemo(() => (damageAt && answered && (damageShown === "undamaged" || damageShown === "damaged") ? { ...damageAt, circles: [] } : damageAt), [damageAt, answered, damageShown]);
  const placeSaid = answered ? null : waiting ? { words: damageSaid(waiting.asked.damage, map, waiting.inches), state: "proposed" as const }
    : damage && !worked ? { words: damageSaid(damage.asked.damage, map, damage.said.inches), state: "asked" as const } : null;
  const damageField = useDamageField(apiBaseUrl, answered && damage ? damage.job.job_id : null, answered && damageShown !== "patch" ? damageShown : null);
  // the loads the three states are drawn at, by the load, for their labels on the model
  const damageLoads = useMemo(() => (answered && damage && damageShown !== "patch" ? loadsShown(stateOf(answered, "damaged")!.carries, damage.said) : null), [answered, damage, damageShown]);
  const damageSetup = useMemo(() => (damage ? JSON.parse(damage.setup) as PartSetup : null), [damage]);
  // where it fails first, marked once solved (ADR-0172 amendment 8); a repair's site takes its place while a repair is shown
  const spot = useMemo(() => (result && !repaired ? partSpot(result) : null), [result, repaired]);
  const peak = useMemo(() => (result && !repaired ? partPeakSpot(result) : null), [result, repaired]);
  // a study of a size (ADR-0224): the size picked, at first the one the answer is of; its values by element are drawn in place of the answer's
  const study = useSizeStudy();
  const role = useSizeRole(study);
  const [pick, setPick] = useState<{ job: string; n: number } | null>(null);
  const sampled = study && solve ? (pick?.job === solve.job_id ? pick.n : study.shown + 1) : null;
  const pickedSample = study && sampled !== null ? study.samples[sampled - 1] : null;
  const onPick = (n: number) => { if (solve) setPick({ job: solve.job_id, n }); };
  // a study's overview, its table and its chart, opens under the model as the study's answer first shows (ADR-0227), as the rib mock has
  // it; once per solve, so the engineer's own closing stands. A narrow screen keeps the model in sight: there the details cover it
  const wide = useWide();
  const overviewed = useRef<string | null>(null);
  const setDetails = slots?.setDetails;
  useEffect(() => {
    if (!study || !solve || !setDetails || overviewed.current === solve.job_id) return;
    overviewed.current = solve.job_id;
    if (window.matchMedia("(min-width: 900px)").matches) setDetails(true);
  }, [study, solve, setDetails]);
  // each element's values, from the solve's own field, while the solve's result is the one shown (ADR-0223); a study's picked size's own
  const field = useResultField(apiBaseUrl, solve?.state === "done" && result !== null && result === solve.result && !repaired && !designed
    && (!pickedSample || pickedSample.field !== null) ? solve.job_id : null, study ? sampled : null);
  const drawnField = answered ? (damageShown === "patch" ? null : damageField) : placeSaid?.state === "proposed" ? null : field;
  const stale = solve?.state === "done" ? result !== null && solvedSetup !== null && solvedAs(JSON.parse(solvedSetup) as PartSetup) !== solvedAs(setup)
    : designed && applied === design?.job_id ? JSON.stringify(designed.setup) !== JSON.stringify(setup) : false;
  const solvedAt = useMemo(() => (solve?.state === "done" && solvedSetup !== null ? JSON.parse(solvedSetup) as PartSetup : designed ? designed.setup : null), [solve?.state, solvedSetup, designed]);
  const colours = useMemo(() => {
    const out = new Map<string, readonly [number, number, number]>();
    if (!map) return out;
    const tones = roleTones(map);
    for (const wall of map.walls) out.set(wall.id, result ? usedRgb(result.walls.find((w) => w.id === wall.id)) : tones.get(wall.role.is) ?? [128, 128, 128]);
    return out;
  }, [map, result]);
  if (!map) return <DropZone />;
  // a study's picked size and its numbers: on a wide screen the parameters panel over the model's top right corner, as the rib mock has
  // it (ADR-0227), beside the overview under the model; on a narrow one the answer in the results sheet
  const studyCard = study && sampled !== null
    ? <SizeStudyCard study={study} picked={sampled} onPick={onPick} details={slots ? <DetailsToggle open={slots.details} onToggle={slots.setDetails} /> : null} /> : null;
  // a pull's forces and moves are also said in the units its sentence wrote them in (ADR-0171 amendment 31)
  const units = solve && solvedIn?.job === solve.job_id ? solvedIn.units : null;
  const words = result ? resultWords(result, map, units) : null;
  const standing = result ? standingWords(result) : null;
  const shownWall = picked ?? pointed;
  const wall = shownWall && isWall(shownWall.pick) ? map.walls.find((w) => w.id === shownWall.pick.wall) : undefined;
  const feature = shownWall && !isWall(shownWall.pick) ? shownWall.pick : null;
  const said = wall ? wallWords(wall) : null;
  const apart = damageApart ? apartWords(damageApart, map) : null;
  const solved = wall && result ? result.walls.find((w) => w.id === wall.id) : undefined;
  const box = slots?.places.over?.getBoundingClientRect();
  // what is pointed at is named beside the pointer; what is clicked, in the corner, so the next place can be clicked beside it (ADR-0255)
  // a readout beside the pointer takes no click: the part under it does
  const place: CSSProperties = picked ? { right: 12, top: 12 } : { pointerEvents: "none", ...(shownWall?.at && box ? (() => {
    const at = shownWall.at!, x = at.x - box.left, y = at.y - box.top;
    const top = Math.max(8, Math.min(y - 40, box.height - 180));
    return x > box.width * 0.55 ? { right: Math.max(8, box.width - x + 16), top } : { left: Math.min(x + 16, Math.max(8, box.width - 330)), top };
  })() : { left: 12, top: 72 }) };
  const roles = [...roleTones(map).keys()].map((role) => {
    const n = map.walls.filter((w) => w.role.is === role).length;
    return `${n} ${role}${n === 1 ? "" : role.endsWith("s") ? "" : "s"}`;
  });
  return (
    <div className="part-stage" data-testid="part-stage" data-shows={result ? "result" : "roles"}>
      {drawing ? (
        <PartModel3D drawing={drawing} colours={colours} touched={touched} pointed={pointed?.pick ?? null} picked={picked?.pick ?? null} clicked={clicked} planned={planned} ring={ring} place={placeDrawn} patch={!!answered && damageShown === "patch"}
          spot={placeSaid && damageAt ? { at: damageAt.at, words: placeSaid.words } : spot} peak={placeSaid ? null : peak} result={repaired || placeSaid || answered ? null : result} solvedSetup={damageLoads ? damageSetup : solvedAt} at={damageLoads}
          field={drawnField} shows={answered && damage && damageShown !== "patch" ? `${STATE_WORDS[damageShown]}, at ${both(loadShown(stateOf(answered, "damaged")!.carries, damage.said))}: what the damaged part carries` : study && pickedSample ? `Shown: ${role ?? study.size} at ${valueWords(pickedSample.value, study.unit)}` : undefined} wallName={(id) => { const w = map.walls.find((x) => x.id === id); return w?.name ? `${id} (${w.name})` : id; }}
          onPoint={(pick, at) => setPointed(pick && at ? { pick, at } : null)} onPick={(pick, at, spot, add) => {
            setPicked(pick && at ? { pick, at } : null);
            const place = pick ? clickedPlace(map, drawing, pick, spot ?? null) : null;
            if (place) setClicks((before) => clicksAfter(before, place, !!add));
          }} />
      ) : <p className="studio-muted wing-canvas-empty" data-testid="part-undrawn">The part was read, but not drawn: its walls are listed in the model tree.</p>}
      <Slot name="view">
        <div className="st-view" data-testid="part-card-views">
          <StageTools testId="part-tools">{answered && damage ? <DamageViews result={answered} view={damageShown} onView={(view) => setDamageView({ job: damage.job.job_id, view })} /> : null}<SceneTools /></StageTools>
          <div className="st-key">
            <Legend map={map} result={placeSaid || answered ? null : result} field={drawnField} atSupport={!!answered && damageShown !== "patch" && topAtSupport(answered, damageShown, damageField?.used?.lowestRatio ?? null)} />
            {placeSaid ? (
              <p className="cv-legend-note part-ring-note" data-testid="part-damage-note" data-state={placeSaid.state}><span className="part-ring-swatch part-damage-swatch" aria-hidden="true" />
                {placeSaid.words}{placeSaid.state === "proposed" ? ". Not solved yet: approve the plan if this is the damage." : damage ? `. ${changed && damage.job.state === "done" ? notSince(changed) : damageStands(damage.job)}` : ""}</p>
            ) : null}
            {answered && damageAt && damageShown === "patch" ? (
              <p className="cv-legend-note part-ring-note" data-testid="part-patch-note"><span className="part-ring-swatch" aria-hidden="true" />
                The patch lifted off the wall and cut open, its thickness drawn {patchDrawn(damageAt).times} times larger. The circles on the wall are its steps; the bond is in amber.</p>
            ) : null}
            {repaired ? (
              <p className="cv-legend-note part-ring-note" data-testid="part-ring-note"><span className="part-ring-swatch" aria-hidden="true" />
                The repair, {shown(repaired.repair.width_mm)} mm across, on {repaired.wall.id}{repaired.wall.name ? ` (${repaired.wall.name})` : ""}</p>
            ) : null}
          </div>
        </div>
      </Slot>
      <StageHint>{field ? "Drag to turn, scroll to zoom, point at an element for its values" : clicks.length ? "Shift and click adds another place to the message" : "Drag to turn, scroll to zoom, click a hole to change its size"}</StageHint>
      <Slot name="answer">
        {apart ? <p className="cv-answer-note studio-alert" role="status" data-testid="part-damage-stands" data-is={damageApart!.is}>{apart}</p> : null}
        {answered && damage ? <CardVerdictLine verdict={damageVerdict(answered, damage.said)} stale={false} />
          : repaired ? <CardVerdictLine verdict={partRepairVerdict(repaired)} asks stale={repairedOn !== null && repairedOn !== JSON.stringify(setup)} />
          : designed ? <CardVerdictLine verdict={designVerdict(designed, map)} asks stale={applied === design?.job_id ? stale : designedOn !== null && designedOn !== JSON.stringify(setup)} />
          : result ? <CardVerdictLine verdict={partVerdict(result, map, units)} asks stale={stale} />
          : <p className="cv-card-verdict part-says" data-testid="part-says" data-tone="none"><span className="cv-card-verdict-dot" aria-hidden="true" />
            <span>{inchesFirst(capital(map.kind.says), inches)}.</span></p>}
        {answered && damage ? <DamageCard result={answered} said={damage.said} before={loadsBefore(changesOf(runs), damage.job.job_id)} />
          : repaired ? <RepairCard repair={repaired} map={map} />
          : designed ? <DesignCard design={designed} map={map} choice={design && applied === design.job_id ? "applied" : design && kept === design.job_id ? "kept" : null} />
          : study && sampled !== null ? (wide ? null : studyCard) : words ? (
          <section className="cv-answer-short part-answer" data-testid="part-card-answer">
            <dl className="part-answer-rows">
              {words.buckling ? (
                <div data-testid="part-answer-buckling"><dt>Lowest buckling factor</dt><dd>{words.buckling.lowest}</dd></div>
              ) : null}
              {words.progressive ? (
                <>
                  <div data-testid="part-answer-largest"><dt>{words.progressive.pulled ? `Largest force on ${words.progressive.support}` : "Carries at most"}</dt><dd>{words.progressive.largest}</dd></div>
                  <div data-testid="part-answer-first"><dt>First ply failure</dt><dd>{words.progressive.first ?? "None within what was stated"}</dd></div>
                  {words.progressive.stiffness ? <div data-testid="part-answer-stiffness"><dt>Stiffness at the start</dt><dd>{words.progressive.stiffness}</dd></div> : null}
                  {words.progressive.order ? <div data-testid="part-answer-order"><dt>Order of failure</dt><dd>{capital(words.progressive.order)}</dd></div> : null}
                </>
              ) : null}
              <div data-testid="part-answer-displacement"><dt>Largest displacement</dt><dd>{words.displacement}</dd></div>
              {words.probes.map((p) => (
                <div key={p.id} data-testid="part-answer-probe" data-probe={p.id}><dt>{p.id} moves</dt><dd>{p.moved}, {p.where}</dd></div>
              ))}
              {words.lowest ? (
                <div data-testid="part-answer-lowest"><dt>Lowest strength ratio</dt>
                  <dd>{words.walls[0].ratio} on {words.walls[0].name ? `${words.walls[0].id} (${words.walls[0].name})` : words.walls[0].id}: {words.walls[0].ply.toLowerCase()}, {words.walls[0].mode}{words.walls[0].where ? `, ${words.walls[0].where}` : ""}</dd></div>
              ) : null}
              {/* a pull's first solve is at the whole move stated with no ply failed: its reactions are in the details, said as that */}
              {(words.progressive?.pulled ? [] : words.supports).map((s) => (
                <div key={s.id} data-testid="part-answer-support"><dt>{s.id}, {s.holds.toLowerCase()}</dt><dd>Force {s.force} · moment {s.moment}</dd></div>
              ))}
            </dl>
            {words.cases ? (
              <div className="part-answer-cases" data-testid="part-answer-cases">
                <p className="cv-answer-note">{words.cases.heading}</p>
                <table className="studio-table">
                  <thead><tr><th scope="col">Case</th><th scope="col">Lowest strength ratio</th><th scope="col">Largest displacement</th></tr></thead>
                  <tbody>{words.cases.rows.map((row) => (
                    <tr key={row.value} data-testid="part-answer-case"><td>{row.value}</td><td>{row.ratio}</td><td>{row.displacement}</td></tr>
                  ))}</tbody>
                </table>
                {words.cases.rows.some((row) => row.points.length) ? words.cases.rows.map((row) => (row.points.length ? (
                  <p key={row.value} className="studio-muted" data-testid="part-answer-case-points">{row.value}: {row.points.join("; ")}</p>
                ) : null)) : null}
              </div>
            ) : null}
            {words.buckling ? <p className="cv-answer-note" data-testid="part-buckling-note">{words.buckling.note}</p> : null}
            {words.progressive?.unsettled ? <p className="cv-answer-note studio-alert" role="status" data-testid="part-progressive-unsettled">{words.progressive.unsettled}</p> : null}
            {words.progressive ? <p className="cv-answer-note" data-testid="part-progressive-note">{words.progressive.note}</p> : null}
            <p className="cv-answer-note" data-testid="part-balance" data-passed={words.balance.passed ? "true" : "false"}>{words.balance.line}</p>
            {words.mesh ? <p className="cv-answer-note studio-alert" role="status" data-testid="part-mesh" data-walls={words.mesh.walls.join(" ")}>{words.mesh.line}</p> : null}
            {words.holes && !words.holes.known ? (
              <p className="cv-answer-note studio-alert" role="status" data-testid="part-holes" data-walls={words.holes.walls.join(" ")}>{words.holes.line}</p>
            ) : null}
            {words.settle?.note ? <p className="cv-answer-note studio-alert" role="status" data-testid="part-settle">{words.settle.note}</p> : null}
            {words.curved ? <p className="cv-answer-note studio-alert" role="status" data-testid="part-curved" data-walls={words.curved.walls.join(" ")}>{words.curved.note}</p> : null}
            {words.singular ? <p className="cv-answer-note studio-alert" role="status" data-testid="part-not-known" data-walls={words.singular.walls.join(" ")}>{words.singular.line}</p> : null}
            {words.clamped ? <p className="cv-answer-note studio-alert" role="status" data-testid="part-at-clamp" data-walls={words.clamped.walls.join(" ")}>{words.clamped.line}</p> : null}
            {words.edges ? <p className="cv-answer-note studio-alert" role="status" data-testid="part-edge-plies" data-walls={words.edges.walls.join(" ")}>{words.edges.line}</p> : null}
            {words.second ? <p className="cv-answer-note" data-testid="part-second" data-verified={words.second.verified ? "true" : "false"}>{words.second.line}</p> : null}
            {solve?.state === "running" && result === solve.early ? <p className="cv-answer-note" role="status" data-testid="part-second-running">{SECOND_RUNNING}</p> : null}
            {standing?.alerts.map((line) => <p key={line} className="cv-answer-note studio-alert" role="status" data-testid="part-standing">{line}</p>)}
            <div className="cv-answer-actions">{slots ? <DetailsToggle open={slots.details} onToggle={slots.setDetails} /> : null}</div>
          </section>
        ) : (
          <section className="cv-answer-short part-answer" data-testid="part-card-answer" data-state="waiting">
            <p className="cv-answer-note" data-testid="part-walls">{map.walls.length} {map.walls.length === 1 ? "wall" : "walls"}: {roles.join(", ")}.</p>
            {changed ? null : placeSaid?.state === "proposed" && runs.length ? <p className="cv-answer-note" data-testid="part-damage-waits">The changed damage is not solved yet: approve the plan to work it.</p>
              : <p className="cv-answer-note">Tell the assistant what to do with it: the layup, the supports, the loads, then solve.</p>}
            {/* after a change not solved, or a run that failed, the runs before it stay in reach: their list says what they do not hold */}
            {runs.length ? <div className="cv-answer-actions">{slots ? <DetailsToggle open={slots.details} onToggle={slots.setDetails} /> : null}<PartReportButton /></div> : null}
          </section>
        )}
        <PlateOffer plate={plate} onStarted={() => slots?.setDetails(true)} />
        <JointOffer joint={joint} onWorked={() => slots?.setDetails(true)} />
        {repaired || designed || answered ? null : <SizeStudyOffer />}
        {/* the engineer's sign-off (ADR-0222): shown to a sign-in that may close jobs, and to nobody else */}
        {/* a study's answer is of a size the model is not drawn at: the size is taken, and solved, before the job is signed off */}
        {repaired || designed || study || answered ? null : <CaseControl />}
      </Slot>
      {/* a pull's curve takes the band (ADR-0172 amendment 22): the answer is its largest force, and each wall's strength used is of the first solve */}
      {words?.progressive?.pulled && !repaired && !designed && !study ? <Slot name="chart"><PullPlot words={words.progressive} units={units} /></Slot>
        : result && !repaired && !designed && !study ? <Slot name="chart"><WallPlot result={result} map={map} link={{
        at: (pointed ?? picked)?.pick.wall ?? null, onAt: (wall) => setPointed(wall ? { pick: { wall }, at: null } : null), onPick: (wall) => setPicked({ pick: { wall }, at: null }) }} /></Slot> : null}
      {plate.job ? <Slot name="details"><PlateResults plate={plate} /></Slot> : null}
      {joint.answer ? <Slot name="details"><JointWorked joint={joint} /></Slot> : null}
      {runs.length || answered ? <Slot name="details">
        {runs.length > 1 ? <PartChanges /> : null}
        {answered && damage ? <DamageDetails result={answered} map={map} said={damage.said} /> : null}
        {runs.length === 1 ? <PartChanges /> : null}
      </Slot> : null}
      {repaired ? <Slot name="details"><RepairDetails repair={repaired} map={map} /></Slot> : null}
      {designed ? <Slot name="details"><DesignDetails design={designed} map={map} /></Slot> : null}
      {study && sampled !== null && !designed && !repaired ? <Slot name="details"><SizeStudyDetails study={study} picked={sampled} onPick={onPick} /></Slot> : null}
      {words && result && !designed && !repaired ? (
        <Slot name="details">
          <section className="studio-panel" data-testid="part-details">
            <p className="cv-eyebrow">Part · static, linear{words.buckling ? ", then linear buckling" : ""}{words.progressive ? ", then followed to failure" : ""}{study ? ` · at ${valueWords(study.samples[study.shown].value, study.unit)}, ${study.best === study.shown ? "the lightest size that passes" : "the first size solved"}` : ""}</p>
            <h2 data-testid="part-details-heading">{words.progressive ? `${words.progressive.pulled ? `Largest force on ${words.progressive.support}` : "Carries at most"} ${words.progressive.largest}` : `Largest displacement ${words.displacement}`}</h2>
            {apart ? <p className="studio-alert" role="status" data-testid="part-damage-left-out">{apart}</p> : null}
            <p className="studio-muted" data-testid="part-basis">{words.basis}</p>
            {stale ? <p className="studio-alert" role="status">The setup changed since this solve: these numbers are for the setup as it was.</p> : null}
            {words.buckling && words.buckling.modes.length ? (
              <table className="studio-table" data-testid="part-buckling-modes">
                <thead><tr><th scope="col">Buckling mode</th><th scope="col">Factor on the loads</th><th scope="col">Moves most</th></tr></thead>
                <tbody>{words.buckling.modes.map((m) => <tr key={m.mode}><td>{m.mode}</td><td>{m.factor}</td><td>{m.where}</td></tr>)}</tbody>
              </table>
            ) : null}
          </section>
          {words.progressive ? <PullDetails words={words.progressive} stacks={pullStacks(result, solvedAt, units)} /> : null}
          <section className="studio-panel">
            <h3>Each wall&apos;s lowest strength ratio{words.progressive ? ", before any ply fails" : ""}</h3>
            <div className="studio-table-scroll">
              <table className="studio-table studio-table-compact" data-testid="part-walls-table">
                <thead><tr><th scope="col">Wall</th><th scope="col" className="studio-num-head">Strength ratio</th><th scope="col">Ply</th><th scope="col">Mode</th></tr></thead>
                <tbody>{words.walls.map((w) => (
                  <tr key={w.id} data-wall={w.id} data-lowest={w.lowest ? "true" : undefined}>
                    <th scope="row" className="studio-text-cell">{w.id}{w.name ? ` · ${w.name}` : ""}</th>
                    <td className="studio-num" data-coarse={w.coarse ? "true" : undefined} data-unknown={w.unknown ? "true" : undefined} data-not-known={w.notKnown ? "true" : undefined}>
                      {w.ratio}{w.unknown ? " (not known yet)" : w.coarse ? " (can read high)" : w.notKnown ? " (not known from this model)" : w.clamped ? " (less certain, at a clamp)" : ""}</td><td>{w.ply}</td><td>{w.mode}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
            {words.walls.filter((w) => w.where).map((w) => (
              <p key={w.id} className="studio-muted" data-testid="part-hole-edge" data-wall={w.id}>
                {w.id}&apos;s strength ratio is read {w.where}: the stress there is taken out to the edge from the points inside its elements.
              </p>
            ))}
            {words.mesh ? <p className="studio-muted" data-testid="part-mesh-details">{words.mesh.line}</p> : null}
            {words.edges ? <p className="studio-muted" data-testid="part-edge-plies-details">{words.edges.line}</p> : null}
          </section>
          {words.holes ? (
            <section className="studio-panel" data-testid="part-holes-details">
              <h3>The stress at the holes</h3>
              {words.holes.series.length ? (
                <div className="studio-table-scroll">
                  <table className="studio-table studio-table-compact" data-testid="part-holes-series">
                    <thead><tr><th scope="col" className="studio-num-head">Elements round each hole</th><th scope="col" className="studio-num-head">Elements</th>
                      <th scope="col" className="studio-num-head">Lowest strength ratio</th></tr></thead>
                    <tbody>{words.holes.series.map((e) => (
                      <tr key={e.round}><td className="studio-num">{e.round}</td><td className="studio-num">{e.elements}</td><td className="studio-num">{e.ratio}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              ) : null}
              {words.holes.estimate ? <p className="studio-muted" data-testid="part-holes-estimate">Error left in the last, estimated: {words.holes.estimate}.</p> : null}
              <p className="studio-muted">{words.holes.line}</p>
            </section>
          ) : null}
          {words.settle ? (
            <section className="studio-panel" data-testid="part-settle-details">
              <h3>The displacement as the mesh is refined</h3>
              {words.settle.meshes.length ? (
                <div className="studio-table-scroll">
                  <table className="studio-table studio-table-compact" data-testid="part-settle-series">
                    <thead><tr><th scope="col" className="studio-num-head">Element size</th><th scope="col" className="studio-num-head">Rows across a narrow wall</th>
                      <th scope="col" className="studio-num-head">Elements</th><th scope="col" className="studio-num-head">Largest displacement</th></tr></thead>
                    <tbody>{words.settle.meshes.map((m) => (
                      <tr key={m.size}><td className="studio-num">{m.size}</td><td className="studio-num">{m.rows}</td><td className="studio-num">{m.elements}</td><td className="studio-num">{m.largest}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              ) : null}
              <p className="studio-muted">{words.settle.line}</p>
            </section>
          ) : null}
          <section className="studio-panel">
            <h3>The supports&apos; reactions{words.progressive?.pulled ? " at the whole move stated, with no ply failed" : ""}</h3>
            <div className="studio-table-scroll">
              <table className="studio-table studio-table-compact" data-testid="part-supports-table">
                <thead><tr><th scope="col">Support</th><th scope="col">Force</th><th scope="col">Moment</th></tr></thead>
                <tbody>{words.supports.map((s) => (
                  <tr key={s.id}><th scope="row" className="studio-text-cell">{s.id}, {s.holds.toLowerCase()}</th><td>{s.force}</td><td>{s.moment}</td></tr>
                ))}</tbody>
              </table>
            </div>
            <p className="studio-muted">{words.balance.line}</p>
            {words.second ? <p className="studio-muted" data-testid="part-second-details">{words.second.line}{words.second.apart ? ` ${words.second.apart}` : ""}</p> : null}
          </section>
          {solve?.state === "done" && result === solve.result ? <PartModelFiles /> : null}
        </Slot>
      ) : null}
      {studyCard && wide && !designed && !repaired ? (
        <Slot name="over">
          <aside className="part-params" aria-label="Parameters" data-testid="part-params"><p className="part-params-head">Parameters</p>{studyCard}</aside>
        </Slot>
      ) : null}
      {feature && shownWall ? (
        <Slot name="over">
          <PickReadout key={pickKey(feature)} pick={feature} clicked={picked !== null} style={place} onClose={() => setPicked(null)} />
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

/** Whether the window is wide enough for the docked panels (ADR-0227): 900 px and more, as the shell's own rules have it. */
function useWide(): boolean {
  const [wide, setWide] = useState(false);
  useEffect(() => {
    const query = window.matchMedia("(min-width: 900px)");
    const read = () => setWide(query.matches);
    read();
    query.addEventListener("change", read);
    return () => query.removeEventListener("change", read);
  }, []);
  return wide;
}

/** A design done, in the results card's answer column (ADR-0172 amendment 2): the walls' mass before and after, and each designed
 * region's chosen layup with its lowest strength ratio in the verifying solve; the full tables under Details. */
function DesignCard({ design, map, choice }: { design: PartDesign; map: PartMap; choice: "applied" | "kept" | null }) {
  const slots = useCanvasSlots();
  const rows = designRows(design, map).filter((_, i) => design.regions[i].designed);
  const mass = massWords(design);
  return (
    <section className="cv-answer-short part-answer" data-testid="part-card-answer" data-shows="design">
      <dl className="part-answer-rows part-design-rows">
        {mass ? <div data-testid="part-design-card-mass"><dt>Walls&apos; mass</dt><dd>{mass}</dd></div> : null}
        {rows.map((r) => (
          <div key={r.id} data-testid="part-design-card-region" data-region={r.id}><dt>{r.id} · {r.walls}</dt><dd>{r.plies}, ratio {r.ratio}</dd></div>
        ))}
      </dl>
      <p className="cv-answer-note" data-testid="part-design-card-choice">{choice === "applied" ? "Applied: the model tree holds this layup."
        : choice === "kept" ? "Not applied: the current layup is kept." : "Not applied yet: apply it, or keep the current layup, in the chat."}</p>
      <div className="cv-answer-actions">{slots ? <DetailsToggle open={slots.details} onToggle={slots.setDetails} /> : null}</div>
    </section>
  );
}

/** A design's tables in the details over the model (ADR-0172 amendment 2), as a solve's sit there: each region's start, choice, mass,
 * lowest strength ratio in the verifying solve and where; then each round, its plies solved, the solve's lowest strength ratio and
 * laminate theory's on the loads its walls carried, the stack chosen and whether it changed. */
function DesignDetails({ design, map }: { design: PartDesign; map: PartMap }) {
  const said = designAnswer(design, map);
  const rounds = roundRows(design);
  const stopped = stoppedWords(design);
  return (
    <div className="part-design-details">
      <section className="studio-panel" data-testid="part-design-details">
        <p className="cv-eyebrow">Layup design · static, linear</p>
        <h2>{said.heading}</h2>
        {said.mass ? <p className="studio-muted">{said.mass}</p> : null}
        <p className="studio-muted" data-testid="part-design-panel-basis">{said.basis}</p>
      </section>
      <section className="studio-panel">
        <h3>Each region&apos;s layup</h3>
        <div className="studio-table-scroll">
          <table className="studio-table studio-table-compact" data-testid="part-design-table">
            <thead><tr><th scope="col">Region</th><th scope="col">Start → chosen</th><th scope="col">Mass</th><th scope="col">Lowest strength ratio, where</th></tr></thead>
            <tbody>{designRows(design, map).map((r) => (
              <tr key={r.id} data-region={r.id} data-meets={r.meets === null ? undefined : String(r.meets)}>
                <th scope="row" className="studio-text-cell">{r.id} · {r.walls}</th>
                <td><span className="part-design-start" data-testid="part-design-start">{r.start}</span><span data-testid="part-design-chosen">→ {r.chosen}</span></td>
                <td className="part-design-mass">{r.mass}</td>
                <td><strong className="part-design-ratio" data-testid="part-design-ratio">{r.ratio}</strong> <span data-testid="part-design-where">on {r.where}</span></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <p className="studio-muted">The strength ratio is the verifying solve&apos;s, of the layup chosen; the target is {shown(design.target_strength_ratio, 4)}.</p>
      </section>
      <section className="studio-panel">
        <h3>The rounds</h3>
        <div className="studio-table-scroll">
          <table className="studio-table studio-table-compact" data-testid="part-rounds-table">
            <thead><tr><th scope="col">Round</th><th scope="col">Region</th><th scope="col" className="studio-num-head">Plies</th>
              <th scope="col" className="studio-num-head">Solve</th><th scope="col" className="studio-num-head">On its loads</th><th scope="col">Chosen</th>
              <th scope="col">Changed</th></tr></thead>
            <tbody>{rounds.map((r) => (
              <tr key={`${r.round}-${r.id}`} data-round={r.round} data-region={r.id} data-changed={r.changed ? "true" : "false"}>
                <td className="studio-num">{r.round}</td><th scope="row" className="studio-text-cell">{r.id}</th><td className="studio-num">{r.solved}</td>
                <td className="studio-num">{r.solve}</td><td className="studio-num">{r.resultants}</td><td>{r.chosen}</td><td>{r.changed ? "Yes" : "No"}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <p className="studio-muted">Each round solves the part with the plies shown and reads each region&apos;s lowest strength ratio, from the solve and by
          laminate theory on the loads its walls carried, then chooses the lightest stack that reaches the target on those loads.{stopped ? ` ${stopped}` : ""}</p>
      </section>
    </div>
  );
}

/** A repair worked on a wall, in the results card's answer column (ADR-0172 amendment 3): the load at the repair with its sense and
 * direction, the adhesive's elastic limit load by hand, the repair and the site; the tables under Details. */
function RepairCard({ repair, map }: { repair: PartRepair; map: PartMap }) {
  const slots = useCanvasSlots();
  return (
    <section className="cv-answer-short part-answer" data-testid="part-card-answer" data-shows="repair">
      <dl className="part-answer-rows part-repair-rows">
        {repairCardRows(repair, map).map((r) => (
          <div key={r.id} data-testid="part-repair-card-row" data-row={r.id}><dt>{r.name}</dt><dd>{r.value}</dd></div>
        ))}
      </dl>
      <p className="cv-answer-note" data-testid="part-repair-card-note">{NOT_THE_STRENGTH}</p>
      <div className="cv-answer-actions">{slots ? <DetailsToggle open={slots.details} onToggle={slots.setDetails} /> : null}</div>
    </section>
  );
}

/** A repair's tables in the details over the model (ADR-0172 amendment 3), as a solve's sit there: the site and its load; the repair as
 * cut and worked; and the lap by hand, the repair page's own table of it. */
function RepairDetails({ repair, map }: { repair: PartRepair; map: PartMap }) {
  const said = partRepairAnswer(repair, map);
  const table = (rows: { id: string; name: string; value: string }[], id: string) => (
    <div className="studio-table-scroll">
      <table className="studio-table studio-table-compact part-repair-table" data-testid={id}>
        <tbody>{rows.map((r) => <tr key={r.id} data-row={r.id}><th scope="row" className="studio-text-cell">{r.name}</th><td>{r.value}</td></tr>)}</tbody>
      </table>
    </div>
  );
  return (
    <div className="part-design-details part-repair-details">
      <section className="studio-panel" data-testid="part-repair-details">
        <p className="cv-eyebrow">Repair · by hand, elastic</p>
        <h2>{said.heading}</h2>
        <p className="studio-muted">{said.loads}</p>
        <p className="studio-muted" data-testid="part-repair-panel-basis">{said.basis} {said.notTheStrength}</p>
      </section>
      <section className="studio-panel">
        <h3>The site and its load</h3>
        {table(siteRows(repair, map), "part-repair-site-table")}
        <p className="studio-muted">The running loads and moments are in the wall&apos;s element axes there: x along its 0° direction. The part was solved as it is set up.</p>
      </section>
      <section className="studio-panel">
        <h3>The repair, turned to the load</h3>
        {table(repairRows(repair, map), "part-repair-table")}
      </section>
      <section className="studio-panel">
        <h3>The lap, by hand</h3>
        <LapTable report={repair.hand.report} />
      </section>
    </div>
  );
}
