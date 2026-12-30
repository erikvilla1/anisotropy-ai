"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type Dispatch, type ReactNode, type SetStateAction } from "react";
import { forgetTalk } from "./conversation";
import { isStepName, NOT_A_STEP_NAME } from "@/lib/step-file";
import {
  drawPart, redrawPart,
  deleteModel, EMPTY_PART_SETUP, getProject, keepModelFile, matchPart, readDesignNames, readKeptModel, readModelFile, readPartDesignState, readPartFile, saveModel, readPartDamageState, readPartRepairState, readPartSolveJob, startPartDamage, startPartDesign, startPartRepair, startPartSolve, StudioError,
  type KeptSolve, type ModelDesign, type PartCheck, type PartDesignAsk, type PartDesignJob, type PartDrawing, type PartDrawnAgain, type PartMap, type PartMatch, type PartResult, type PartSetup, type PartSolve, type PartSweep, type Plan,
} from "@/lib/studio-api";
import { planTouches } from "@/lib/part-page";
import type { ShownIn } from "@/lib/part-progressive";
import { sameHoles, type PartFeatures } from "@/lib/part-pick";
import type { ClickedPlace } from "@/lib/part-clicks";
import { designedCheck } from "@/lib/part-design";
import { sizeSources, sourcesAfter, sourcesDesigned, type Sources, type TreeDesign } from "@/lib/one-tree";
import { bytesOf, DRAWN_FILE_NAME, type StatedDesign } from "@/lib/part-start";
import { gapChange, type GapChange } from "@/lib/part-bond-gap";
import { REBUILT_DESIGN, REBUILT_NAME, sizeRole, sizeUnit } from "@/lib/rebuilt-part";
import type { PartRepairAsk, PartRepairJob } from "@/lib/part-repair";
import { changedSince, notReadAgain, type DamageApart, type DamageSaid, type KeptDamage, type PartDamageAsk, type PartDamageJob } from "@/lib/part-damage";
import { withRun, type DamageRun, type RunRead } from "@/lib/part-changes";
import { DRAWN_FROM, writtenInInches } from "@/lib/part-inches";
import { showModel } from "@/lib/work-view";
import { heldBack, type SizeLimits } from "@/lib/size-limits";

/** How often a solve under way is read again. */
const POLL_MS = 2000;
const ENDED = new Set(["done", "failed", "stopped"]);

export type PartState = {
  apiBaseUrl: string;
  /** the file as it was dropped, kept in this page's memory only, to be sent again with the solve; its name is shown and sent nowhere */
  file: File | null;
  reading: boolean;
  /** what the file was read into: the part map and the drawing beside it */
  map: PartMap | null;
  drawing: PartDrawing | null;
  /** the CAD agent's own checks of the shape read (ADR-0208 amendment 1), which the chat says as warnings; null for none */
  shape: unknown;
  /** the file refused, or a read that did not go through, in words the page may show */
  problem: string | null;
  /** the setup as the plans approved left it (ADR-0171), and its check */
  setup: PartSetup;
  check: PartCheck | null;
  /** where each thing of the setup came from, by its id: the engineer's words a plan's step quoted, or the agent (ADR-0206 amendment 4) */
  sources: Sources;
  /** the plans proposed in the chat and not approved yet: the tree lists what they would change, dashed */
  proposals: readonly Plan[];
  /** the library design the part is (ADR-0215), as the tree lists it: proposed once the file is read and a design of the library,
   * drawn at sizes fitted to the part, is this part; the model's own once the engineer takes it. Null for none */
  libraryDesign: TreeDesign | null;
  /** the proposed design taken: the model names it with its sizes and keeps the description that draws the part, and the part moves
   * onto that drawing with what was set up on the file (ADR-0226 amendment 1) */
  takeDesign(): Promise<void>;
  /** what was set up on the file and could not be carried onto the drawing when the design was taken, each with why; empty when all was */
  notCarried: readonly { id: string; says: string }[];
  /** the proposed design not taken: the proposal is put away and the model names none */
  leaveDesign(): void;
  /** told by the chat which plans wait for an approval */
  propose(plans: readonly Plan[]): void;
  /** the model's project on the server (ADR-0206 amendment 6): its id once it is kept with its file, null while it is not (no project
   * store here, or a save that did not go through); the page works the same either way */
  kept_as: string | null;
  /** the kept model and its file deleted, and the page emptied; the words of a delete that did not go through */
  forget(): Promise<string | null>;
  /** the places clicked for the next message, in the order clicked (ADR-0253); a new part has none */
  clicks: readonly ClickedPlace[];
  setClicks: Dispatch<SetStateAction<readonly ClickedPlace[]>>;
  /** what the last approved plan touched, lit on the model */
  touched: { walls: Set<string>; edges: Set<string> } | null;
  /** the solve as last read, and the setup it was started on */
  solve: PartSolve | null;
  solvedSetup: string | null;
  /** the units the solve's sentence wrote a pull in beside N and mm, and the solve they go with (ADR-0171 amendment 31) */
  solvedIn: { job: string; units: ShownIn } | null;
  /** the layup's design as last read, and the setup it was started on (ADR-0172 amendment 2); a solve or a design started replaces the
   * one before, as a solve replaces a solve */
  design: PartDesignJob | null;
  designedOn: string | null;
  /** the design whose layup was applied (its verifying solve colours the walls), or whose layup was not taken, the current one kept */
  applied: string | null;
  kept: string | null;
  /** a repair on one of the part's walls as last read (ADR-0172 amendment 3): the part solved as it is set up, the load found at the
   * repair and the repair worked by hand; a solve, a design or a repair started replaces the one before */
  repair: PartRepairJob | null;
  /** the setup the repair was started on, as `designedOn` is a design's */
  repairedOn: string | null;
  /** a damaged part as last read (ADR-0237): the load it carries undamaged, damaged and with a step patch; a run started replaces the one
   * before, as the others do. `asked` is what it was started with, kept for as long as the part is: a later sentence changes it */
  damage: { job: PartDamageJob; asked: PartDamageAsk; said: DamageSaid; setup: string } | null;
  damaged: PartDamageAsk | null;
  /** every run of the part's damage, in order, each with its job as last read (ADR-0237 amendment 3) */
  runs: readonly RunRead[];
  /** what stands between that damage and what the page shows (ADR-0237 amendment 1); null when the answer shown is the damaged part's as
   * it is set up now, or the part has no damage */
  damageApart: DamageApart | null;
  /** the result the walls are coloured by: the solve's once done, or the verifying solve of a design applied */
  shownResult: PartResult | null;
  /** `stated`: the library design the file was drawn as from the engineer's words (ADR-0215), named on the model as it is read */
  /** `words`: the sentence a drawn part was asked for in, kept as its source (ADR-0237 amendment 8) */
  open(file: File, stated?: StatedDesign | null, words?: string | null): Promise<void>;
  /** whether the part's sizes are said in inches first: as the damage it has was, else as the words it was drawn and set up from */
  inches: boolean;
  /** the library design the model names with its sizes and the description that draws the part, as a request is sent it (ADR-0215),
   * with what the engineer lets change of the sizes once they said (ADR-0224 amendment 1); null when the model names none */
  modelDesign: { id: string; sizes: Record<string, number>; description: Record<string, unknown>; may_change?: SizeLimits } | null;
  /** what the engineer lets change of the model's named sizes (ADR-0224 amendment 1): each size fixed or free within a range; null
   * until they say, when every size may change */
  limits: SizeLimits | null;
  /** what may change, as the engineer marked it: kept with the model and sent with every request from here on */
  setLimits(next: SizeLimits): void;
  /** the part drawn again at other named sizes (ADR-0215): the new file takes the old one's place on the same model, with the setup
   * carried over and the design's sizes as drawn; `said` is where each changed size came from */
  redraw(file: File, again: PartDrawnAgain, said?: Sources): Promise<void>;
  /** the gap between sheets bonded face to face made to follow their layups (ADR-0206 amendment 26): where the check of the setup a
   * plan just left says the sheets are drawn another distance apart than their bond asks, and the model names a design that lays
   * its sheets at one named size the engineer did not state, the part is drawn again at that size with the setup carried over. The
   * setup as carried and what changed, or null when nothing was drawn again (the check's own words then stand). */
  fitBondGap(setup: PartSetup, check: PartCheck | null): Promise<{ setup: PartSetup; change: GapChange; notFound: PartDrawnAgain["notFound"] } | null>;
  /** one named size of the model's design taken at a value the engineer picked, as from a study of it (ADR-0224): the part drawn again at
   * that size, the setup carried over and the size the engineer's own from here on, as a size changed by a sentence is. The words of
   * why it was not drawn, or of what of the setup could not be carried, or null when it was drawn and carried whole */
  takeSize(size: string, value: number): Promise<string | null>;
  /** what each move of the model's description became in the part as the page holds it (ADR-0213), by which a picked hole names the
   * sizes that draw it (ADR-0172 amendment 13): null while not read, or when the part is no drawing of its description (a file of the
   * engineer's own the model has not moved onto) */
  features: PartFeatures | null;
  /** whether the features of the model's description are answered (or could not be): until then a picked hole says they are read */
  featuresRead: boolean;
  /** the model's named sizes with the design's words for each, as the tree lists them; empty when the model names no design */
  designSizes: readonly { name: string; role: string; value: number; unit: string }[];
  /** the features read, by drawing the model's description at its sizes once and keeping what each move became when that drawing holds
   * the part's own holes; nothing when the model names no description, or they are read or being read */
  readFeatures(): void;
  /** a plan approved: the setup its changes leave becomes the part's, with its check, and what it touched is lit */
  adopt(plan: Plan, setup: PartSetup, check: PartCheck | null): void;
  /** the solve started on the file, the map and the setup given (the one a plan just left), then read again until it ends; the job
   * as it starts, or the words of a refusal */
  startSolve(setup: PartSetup, meshStudy?: boolean, sweep?: PartSweep, units?: ShownIn): Promise<PartSolve>;
  /** the layup designed on the file, the map and the setup given, as the plan's design step asks (`design`, sent as the server wrote
   * it), then read again until it ends; the job as it starts, or the words of a refusal */
  startDesign(setup: PartSetup, design: PartDesignAsk): Promise<PartDesignJob>;
  /** the repair worked on the file, the map and the setup given, as the plan's repair step asks (`repair`, sent as the server wrote it),
   * then read again until it ends; the job as it starts, or the words of a refusal */
  startRepair(setup: PartSetup, repair: PartRepairAsk): Promise<PartRepairJob>;
  /** the damaged part worked on the file, the map and the setup given, as the plan's damage step asks (`asked`, sent as the server wrote
   * it), then read again until it ends; `said` is how the engineer wrote the loads, for the answer's units, and `ask` the sentence, for the
   * list of changes */
  startDamage(setup: PartSetup, asked: PartDamageAsk, said: DamageSaid, ask?: string): Promise<PartDamageJob>;
  /** the design's layup made the part's: the setup becomes the designed one, the tree's regions with it, and the walls are coloured by
   * its verifying solve. Nothing else changes */
  applyDesign(job: PartDesignJob): void;
  /** the design's layup not taken: nothing changes but the words of where the page stands */
  keepDesign(job: PartDesignJob): void;
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
/** The kept model the page's address names (`?project=<id>`), or null. */
function projectInAddress(): string | null {
  const id = new URLSearchParams(window.location.search).get("project");
  return id && UUID.test(id) ? id : null;
}
/** The address made to name the kept model, so a reload opens it again; with null, to name none. No navigation: the page stays. */
function showProject(id: string | null) {
  const url = new URL(window.location.href);
  if (id) url.searchParams.set("project", id); else url.searchParams.delete("project");
  window.history.replaceState(window.history.state, "", url);
}

const PartContext = createContext<PartState | null>(null);

export function usePart(): PartState {
  const found = useContext(PartContext);
  if (!found) throw new Error("usePart outside PartProvider");
  return found;
}

/** The part's page as it holds a part (ADR-0172): nothing of it is kept by the service or in the browser's storage. The file, the map,
 * the setup and the result live in this page's memory; what a kept model brings back is `openWith`'s. */
export function PartProvider({ apiBaseUrl, children }: { apiBaseUrl: string; children: ReactNode }) {
  const [file, setFile] = useState<File | null>(null);
  const [reading, setReading] = useState(false);
  const [read, setRead] = useState<{ map: PartMap; drawing: PartDrawing | null; shape?: unknown } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [setup, setSetup] = useState<PartSetup>(EMPTY_PART_SETUP);
  const [check, setCheck] = useState<PartCheck | null>(null);
  const [touched, setTouched] = useState<PartState["touched"]>(null);
  const [sources, setSources] = useState<Sources>({});
  const [clicks, setClicks] = useState<readonly ClickedPlace[]>([]);
  const partMap = read?.map ?? null;
  useEffect(() => setClicks([]), [partMap]); // a place clicked is of the part as it was read then
  const [proposals, setProposals] = useState<readonly Plan[]>([]);
  const [keptAs, setKeptAs] = useState<string | null>(null);
  const [match, setMatch] = useState<PartMatch | null>(null); // the library's proposal, not the model's yet
  const [named, setNamed] = useState<PartMatch | null>(null); // the design the model names
  const [notCarried, setNotCarried] = useState<{ id: string; says: string }[]>([]); // what taking the design could not carry onto its drawing
  const [limits, setLimitsNow] = useState<SizeLimits | null>(null); // what the engineer lets change of its sizes (ADR-0224 amendment 1)
  const [solve, setSolve] = useState<PartSolve | null>(null);
  const [solvedSetup, setSolvedSetup] = useState<string | null>(null);
  const [solvedIn, setSolvedIn] = useState<{ job: string; units: ShownIn } | null>(null);
  const [design, setDesign] = useState<PartDesignJob | null>(null);
  const [designedOn, setDesignedOn] = useState<string | null>(null);
  const [applied, setApplied] = useState<string | null>(null);
  const [kept, setKept] = useState<string | null>(null);
  const [repair, setRepair] = useState<PartRepairJob | null>(null);
  const [damage, setDamage] = useState<PartState["damage"]>(null);
  // the damage the part has, sent with every later sentence, and the one it had before it was drawn again (ADR-0237 amendment 1)
  const [held, setHeld] = useState<{ asked: PartDamageAsk; inches: boolean } | null>(null);
  const [lost, setLost] = useState<{ asked: PartDamageAsk; inches: boolean } | null>(null);
  const damaged = held?.asked ?? null;
  const [listed, setListed] = useState<readonly RunRead[]>([]); // the runs of the damage; the one worked now is read by `damage`
  const runs = useMemo(() => listed.map((r) => (r.job === damage?.job.job_id ? { ...r, now: damage.job } : r)), [listed, damage]);
  const [repairedOn, setRepairedOn] = useState<string | null>(null);
  // what each move of the model's description became (ADR-0213), by the description it was drawn from and the map it names
  const [drawnFeatures, setDrawnFeatures] = useState<{ drawn: string; map: PartMap | null; features: PartFeatures | null } | null>(null);
  const featuresAsked = useRef<string | null>(null);
  const live = useRef({ file, read });
  live.current = { file, read };
  const polling = useRef<number | null>(null);
  const followed = useRef(0); // how many jobs were started or followed: an answer read back never replaces one started since
  const opened = useRef(0); // the file each answer is for: a file dropped since puts an answer for the one before away
  useEffect(() => () => { if (polling.current !== null) window.clearTimeout(polling.current); }, []);

  /** A job of the part's (a solve, a design or a repair) read again every POLL_MS until it ends; one followed at a time, the latest started. */
  const follow = useCallback(<J extends { job_id: string; state: string; message: string | null }>(started: J, n: number,
    readAgain: (job: string) => Promise<J>, set: (job: J) => void) => {
    followed.current += 1;
    if (polling.current !== null) window.clearTimeout(polling.current);
    const poll = (job: J) => {
      if (ENDED.has(job.state)) return;
      polling.current = window.setTimeout(() => {
        readAgain(job.job_id)
          .then((next) => { if (n === opened.current) { set(next); poll(next); } })
          .catch((error) => {
            if (n !== opened.current) return;
            const gone = error instanceof StudioError && error.status === 404;
            if (gone) set({ ...job, state: "stopped", message: error.message });
            else poll(job); // a read that did not go through is tried again
          });
      }, POLL_MS);
    };
    poll(started);
  }, []);

  /** A file read into the page. `kept` is the model it is opened from again: its setup and sources are taken as they were kept, and
   * nothing new is made on the server. A file brought fresh is kept as a new model once it is read, when the API keeps projects. */
  const openWith = useCallback(async (next: File, kept: { id: string; setup: PartSetup; sources: Sources; solve: KeptSolve | null; damage: KeptDamage | null; runs: DamageRun[];
    design: ModelDesign | null; drawn: Record<string, unknown> | null } | null, stated: StatedDesign | null = null, words: string | null = null) => {
    const n = ++opened.current;
    setProblem(null);
    if (!isStepName(next.name)) { setProblem(NOT_A_STEP_NAME); return; }
    if (!apiBaseUrl) { setProblem("The analysis service is not set up on this page."); return; }
    if (polling.current !== null) window.clearTimeout(polling.current);
    setFile(next); setRead(null); setSetup(EMPTY_PART_SETUP); setCheck(null); setTouched(null); setSources({}); setProposals([]); setKeptAs(null); setSolve(null); setSolvedSetup(null);
    setDesign(null); setDesignedOn(null); setApplied(null); setKept(null); setRepair(null); setDamage(null); setHeld(null); setLost(null); setMatch(null); setNamed(null); setNotCarried([]);
    setLimitsNow(null); setListed([]);
    setReading(true);
    try {
      const found = await readPartFile(apiBaseUrl, next);
      if (n !== opened.current) return;
      if (found.state === "refused") { setProblem(found.problem); return; }
      setRead({ map: found.map, drawing: found.drawing, shape: found.shape });
      if (kept) {
        setLimitsNow(kept.design?.may_change ?? null);
        setSetup(kept.setup); setSources(kept.sources); setKeptAs(kept.id);
        // the design the model names, with what each of its sizes is read again from the library; one no longer there is shown by its
        // sizes' own names
        const library = kept.design;
        if (library && kept.drawn) {
          const drawn = kept.drawn;
          const shown = (names: Awaited<ReturnType<typeof readDesignNames>>) => {
            if (n !== opened.current) return;
            const about = new Map((names?.sizes ?? []).map((s) => [s.name, s]));
            setNamed({ design: library.id, name: names?.name ?? library.id, kind: "", drawn, sizes: Object.entries(library.sizes).map(([name, value]) => ({
              name, value, role: about.get(name)?.role ?? name, unit: about.get(name)?.unit ?? sizeUnit(name), measured: false })) });
          };
          if (library.id === REBUILT_DESIGN) {
            // the part rebuilt from its own file (ADR-0226) is no design of the library: its sizes are said from their names
            if (n === opened.current) {
              setNamed({ design: library.id, name: REBUILT_NAME, kind: "", drawn, source: "file", notes: [], sizes: Object.entries(library.sizes).map(([name, value]) => ({
                name, value, role: sizeRole(name, Object.keys(library.sizes)), unit: sizeUnit(name), measured: true })) });
            }
          } else {
            void readDesignNames(apiBaseUrl, library.id).then(shown, () => shown(null));
          }
        }
        // the damage is the part's at once, and its run is read again and followed if it still works (ADR-0237 amendment 2); an answer that
        // cannot be read is said, never passed over
        const hurt = kept.damage, before = followed.current;
        if (hurt) setHeld({ asked: hurt.asked, inches: hurt.inches });
        // a model kept before the list was starts it at the run it has
        setListed((kept.runs.length || !hurt?.run ? kept.runs : withRun<DamageRun>([], { job: hurt.run.job, asked: hurt.asked, inches: hurt.inches, reference: hurt.run.reference,
          setup: hurt.run.setup, sizes: null, at: null, ask: "" })).map((r) => ({ ...r, now: null })));
        if (hurt?.run) {
          const run = hurt.run, about = { asked: hurt.asked, said: { reference: run.reference, inches: hurt.inches }, setup: JSON.stringify(run.setup) };
          void readPartDamageState(apiBaseUrl, run.job).catch(() => notReadAgain(run.job)).then((job) => {
            if (n !== opened.current || before !== followed.current) return;
            setDamage({ job, ...about });
            follow(job, n, (id) => readPartDamageState(apiBaseUrl, id), (next) => setDamage({ job: next, ...about }));
          });
        }
        // the last solve that ended done is read again and shown on the setup it was solved on; one no longer kept is left out
        const last = kept.solve;
        if (last) {
          void readPartSolveJob(apiBaseUrl, last.job).then((job) => {
            if (n === opened.current && job.state === "done") { setSolve(job); setSolvedSetup(JSON.stringify(last.setup)); }
          }).catch(() => undefined);
        }
        return;
      }
      // held against the design library (ADR-0215): a design that is this part is proposed, never taken for the engineer. A part
      // drawn from the engineer's own words is not held: its description is already the model's
      // a part drawn as a design of the library is the design at the sizes drawn: the model names it, with where each size came from
      if (stated) setNamed(stated.design);
      const from: Sources = { ...stated?.sources, ...(words ? { [DRAWN_FROM]: { source: "said" as const, quote: words } } : {}) };
      setSources(from);
      if (words) showModel(); // what was asked for is the drawing: the model shows it, with the chat beside it
      if (next.name !== DRAWN_FILE_NAME) {
        void matchPart(apiBaseUrl, found.map).then((proposal) => { if (n === opened.current && proposal) setMatch(proposal); }).catch(() => undefined);
      }
      // kept as a model of its own, with its file: a save that does not go through leaves the page as it was before models were kept
      const id = crypto.randomUUID();
      const library: ModelDesign | null = stated ? { id: stated.design.design, sizes: Object.fromEntries(stated.design.sizes.map((s) => [s.name, s.value])) } : null;
      void saveModel(apiBaseUrl, id, next.name, { partMap: found.map, setup: EMPTY_PART_SETUP, sources: from, design: library, drawn: stated?.design.drawn ?? null })
        .then(() => keepModelFile(apiBaseUrl, id, next).then(
          () => { if (n === opened.current) { setKeptAs(id); showProject(id); } },
          () => deleteModel(apiBaseUrl, id))) // a model whose file was not kept could not be opened again: it is not left behind
        .catch(() => undefined);
    } catch (error) {
      if (n === opened.current) setProblem(error instanceof StudioError ? error.message : "The file could not be read. Try again.");
    } finally {
      if (n === opened.current) setReading(false);
    }
  }, [apiBaseUrl, follow]);
  const open = useCallback((next: File, stated: StatedDesign | null = null, words: string | null = null) => openWith(next, null, stated, words), [openWith]);

  const keptNow = useRef<string | null>(null);
  keptNow.current = keptAs;
  const heldNow = useRef(held);
  heldNow.current = held;
  const redraw = useCallback(async (next: File, again: PartDrawnAgain, said: Sources = {}) => {
    const n = ++opened.current;
    if (!apiBaseUrl) return;
    if (polling.current !== null) window.clearTimeout(polling.current);
    // the model stays: its id, its sources and the design it names. What was worked out on the old shape is put away
    setProblem(null); setFile(next); setRead(null); setCheck(null); setTouched(null); setProposals([]); setSolve(null); setSolvedSetup(null);
    setDesign(null); setDesignedOn(null); setApplied(null); setKept(null); setRepair(null); setDamage(null); setMatch(null);
    setLost((before) => heldNow.current ?? before); setHeld(null);
    setReading(true);
    try {
      const found = await readPartFile(apiBaseUrl, next);
      if (n !== opened.current) return;
      if (found.state === "refused") { setProblem(found.problem); return; }
      setRead({ map: found.map, drawing: found.drawing, shape: found.shape });
      live.current = { file: next, read: { map: found.map, drawing: found.drawing, shape: found.shape } }; // what a solve started now reads
      setSetup(again.setup);
      setNamed((before) => (before && before.design === again.design.id
        ? { ...before, drawn: again.description, sizes: before.sizes.map((s) => ({ ...s, value: again.design.sizes[s.name] ?? s.value })) } : before));
      setSources((before) => ({ ...before, ...said }));
      const id = keptNow.current;
      if (id) void keepModelFile(apiBaseUrl, id, next).catch(() => undefined); // the kept model's file is the part as drawn now
    } catch (error) {
      if (n === opened.current) setProblem(error instanceof StudioError ? error.message : "The part drawn again could not be read. Try again.");
    } finally {
      if (n === opened.current) setReading(false);
    }
  }, [apiBaseUrl]);
  /** what a drawing's answer says each move became, kept by the description it drew */
  const keepFeatures = useCallback((drawn: Awaited<ReturnType<typeof redrawPart>>) => {
    if (drawn.state === "drawn" && drawn.again && drawn.features) {
      setDrawnFeatures({ drawn: JSON.stringify(drawn.again.description), map: drawn.features.map, features: drawn.features.features });
    }
  }, []);
  const fitting = useRef({ named, sources });
  fitting.current = { named, sources };
  const fitBondGap = useCallback(async (now: PartSetup, checked: PartCheck | null) => {
    const { named: design, sources: from } = fitting.current;
    const part = live.current.read;
    if (!apiBaseUrl || !design || !part || !checked) return null;
    const change = gapChange(design.drawn, checked.connections);
    if (!change || from[change.size]?.source === "said") return null; // a gap the engineer stated is theirs: the check says what does not fit
    try {
      const drawn = await redrawPart(apiBaseUrl, { description: design.drawn, sizes: { [change.size]: change.becomes }, design: design.design, part_map: part.map, setup: now });
      const bytes = drawn.state === "drawn" && drawn.again ? bytesOf(drawn.file_base64) : null;
      if (drawn.state !== "drawn" || !drawn.again || !bytes) return null;
      keepFeatures(drawn);
      await redraw(new File([bytes as BlobPart], live.current.file?.name ?? DRAWN_FILE_NAME, { type: "model/step" }), drawn.again);
      return { setup: drawn.again.setup, change, notFound: drawn.again.notFound };
    } catch {
      return null; // the part stays as drawn, and the check's own words say what does not fit
    }
  }, [apiBaseUrl, redraw, keepFeatures]);
  const setupNow = useRef(setup);
  setupNow.current = setup;
  const limitsNow = useRef(limits);
  limitsNow.current = limits;
  const takeSize = useCallback(async (size: string, value: number): Promise<string | null> => {
    const { named: design } = fitting.current;
    const part = live.current.read;
    if (!apiBaseUrl || !design || !part) return "The model names no design to draw again at another size.";
    const about = design.sizes.find((s) => s.name === size);
    const held = about ? heldBack(limitsNow.current, about, [value]) : null;
    if (held) return held; // what the engineer lets change holds here as in the server's checks (ADR-0224 amendment 1)
    try {
      const drawn = await redrawPart(apiBaseUrl, { description: design.drawn, sizes: { [size]: value }, design: design.design, part_map: part.map, setup: setupNow.current });
      if (drawn.state === "refused") return drawn.problem;
      const bytes = drawn.again ? bytesOf(drawn.file_base64) : null;
      if (!drawn.again || !bytes) return "The part drawn again could not be read. Try again.";
      keepFeatures(drawn);
      await redraw(new File([bytes as BlobPart], live.current.file?.name ?? DRAWN_FILE_NAME, { type: "model/step" }), drawn.again,
        { [size]: { source: "said", quote: null } });
      const lost = drawn.again.notFound;
      return lost.length ? `Drawn again, but ${lost.map((x) => `${x.id} (${x.says})`).join("; ")} could not be carried over.` : null;
    } catch (error) {
      return error instanceof StudioError ? error.message : "The part could not be drawn again. Try again.";
    }
  }, [apiBaseUrl, redraw, keepFeatures]);
  const modelDesign = useMemo(() => (named ? { id: named.design, sizes: Object.fromEntries(named.sizes.map((s) => [s.name, s.value])), description: named.drawn,
    ...(limits ? { may_change: limits } : {}) } : null), [named, limits]);
  const setLimits = useCallback((next: SizeLimits) => setLimitsNow(next), []);

  // a page opened on a kept model (`?project=<id>`): its file is read back and read as a dropped one is, then its setup and sources
  // are taken as kept
  useEffect(() => {
    const id = projectInAddress();
    if (!id || !apiBaseUrl) return;
    let current = true;
    setReading(true);
    void (async () => {
      try {
        const model = readKeptModel(await getProject(apiBaseUrl, id));
        if (!model || !model.file) throw new StudioError("This project keeps no part to open.");
        const file = await readModelFile(apiBaseUrl, id);
        if (current) await openWith(file, { id, setup: model.setup, sources: model.sources, solve: model.solve, damage: model.damage, runs: model.runs, design: model.design, drawn: model.drawn });
      } catch (error) {
        if (!current) return;
        setReading(false);
        setProblem(error instanceof StudioError && error.status !== 404 ? error.message : "This project is not one of yours, or it was deleted.");
        showProject(null);
      }
    })();
    return () => { current = false; };
  }, [apiBaseUrl, openWith]);

  // the model saved again whenever its setup, its sources or its last done solve change (a plan approved, a designed layup taken, a solve ended)
  const savedOnce = useRef<string | null>(null);
  useEffect(() => {
    if (!keptAs || !read || !file) return;
    const solved: KeptSolve | null = solve?.state === "done" && solvedSetup ? { job: solve.job_id, setup: JSON.parse(solvedSetup) as PartSetup } : null;
    const library: ModelDesign | null = named ? { id: named.design, sizes: Object.fromEntries(named.sizes.map((s) => [s.name, s.value])),
      ...(limits ? { may_change: limits } : {}) } : null;
    const hurt: KeptDamage | null = held ? { ...held, run: damage ? { job: damage.job.job_id, setup: JSON.parse(damage.setup) as PartSetup, reference: damage.said.reference } : null } : null;
    const now = JSON.stringify([setup, sources, solved, library, hurt, listed.map((r) => r.job)]);
    if (savedOnce.current === null || savedOnce.current.startsWith(`${keptAs}:`) === false) { savedOnce.current = `${keptAs}:${now}`; return; } // as it was kept or opened
    if (savedOnce.current === `${keptAs}:${now}`) return;
    savedOnce.current = `${keptAs}:${now}`;
    void saveModel(apiBaseUrl, keptAs, file.name, { partMap: read.map, setup, sources, solve: solved, damage: hurt, runs: listed, design: library, drawn: named?.drawn ?? null }).catch(() => undefined);
  }, [apiBaseUrl, keptAs, read, file, setup, sources, solve, solvedSetup, held, damage, listed, named, limits]);

  const takeDesign = useCallback(async () => {
    if (!match) return;
    const taken = match;
    setNamed(taken);
    setLimitsNow(null); // a design just taken: what may change of it is asked next (ADR-0224 amendment 1)
    setSources((before) => ({ ...before, ...sizeSources(taken) })); // where each size came from is kept with the model's other sources
    setMatch(null);
    setNotCarried([]);
    // the part moves onto the drawing that proved it (ADR-0226 amendment 1), what was set up on the file carried with it, so that every
    // later change of size, and a study of one, is a drawing of the description to another. Where the drawing cannot be had, the part
    // stays its own file: its sizes still change, before anything is set up on it. A model not kept yet stays so too: its kept file
    // would be the file, and its kept map the drawing's
    const part = live.current.read;
    if (!apiBaseUrl || !part || !taken.motion || !keptNow.current) return;
    try {
      const drawn = await redrawPart(apiBaseUrl, { description: taken.drawn, sizes: {}, design: taken.design, part_map: part.map, setup: setupNow.current, motion: taken.motion });
      const bytes = drawn.state === "drawn" && drawn.again ? bytesOf(drawn.file_base64) : null;
      if (drawn.state !== "drawn" || !drawn.again || !bytes) return;
      setNotCarried(drawn.again.notFound.map(({ id, says }) => ({ id, says })));
      keepFeatures(drawn);
      await redraw(new File([bytes as BlobPart], live.current.file?.name ?? DRAWN_FILE_NAME, { type: "model/step" }), drawn.again);
    } catch {
      // the part stays as read, its sizes the model's
    }
  }, [match, apiBaseUrl, redraw, keepFeatures]);
  const leaveDesign = useCallback(() => setMatch(null), []);
  const libraryDesign = useMemo<TreeDesign | null>(() => {
    const shown = match ?? named;
    return shown ? { name: shown.name, proposed: match !== null, sizes: shown.sizes, from: shown.source ?? "library", notes: shown.notes ?? [],
      ...(match === null ? { limits } : {}) } : null;
  }, [match, named, limits]);

  const forget = useCallback(async (): Promise<string | null> => {
    if (!keptAs) return null;
    try {
      await deleteModel(apiBaseUrl, keptAs);
    } catch (error) {
      return error instanceof StudioError ? error.message : "The project could not be deleted. Try again.";
    }
    forgetTalk(keptAs);
    opened.current += 1;
    if (polling.current !== null) window.clearTimeout(polling.current);
    setFile(null); setRead(null); setSetup(EMPTY_PART_SETUP); setCheck(null); setTouched(null); setSources({}); setProposals([]); setKeptAs(null);
    setSolve(null); setSolvedSetup(null); setDesign(null); setDesignedOn(null); setApplied(null); setKept(null); setRepair(null); setDamage(null); setHeld(null); setLost(null); setProblem(null);
    setMatch(null); setNamed(null); setNotCarried([]); setLimitsNow(null); setListed([]);
    showProject(null);
    return null;
  }, [apiBaseUrl, keptAs]);

  const adopt = useCallback((plan: Plan, next: PartSetup, checked: PartCheck | null) => {
    setSetup(next);
    setCheck(checked);
    setTouched(planTouches(plan));
    setSources((before) => sourcesAfter(before, plan));
  }, []);
  /** the same plans by their ids and states are the same proposals: the chat tells them on every change of its own */
  const propose = useCallback((plans: readonly Plan[]) => {
    setProposals((before) => (before.length === plans.length && before.every((p, i) => p.id === plans[i].id && p.steps === plans[i].steps) ? before : plans));
  }, []);

  const startSolve = useCallback(async (now: PartSetup, meshStudy = false, sweep?: PartSweep, units: ShownIn = null): Promise<PartSolve> => {
    const { file: held, read: part } = live.current;
    if (!held || !part) throw new StudioError("Bring the part's STEP file first.");
    const n = opened.current;
    const started = await startPartSolve(apiBaseUrl, held, part.map, now, undefined, meshStudy, sweep);
    if (n !== opened.current) return started;
    setSolve(started);
    setSolvedSetup(JSON.stringify(now));
    setSolvedIn({ job: started.job_id, units });
    setDesign(null); setDesignedOn(null); setApplied(null); setKept(null); setRepair(null); setDamage(null);
    follow(started, n, (job) => readPartSolveJob(apiBaseUrl, job), setSolve);
    return started;
  }, [apiBaseUrl, follow]);

  const startDesign = useCallback(async (now: PartSetup, asked: PartDesignAsk): Promise<PartDesignJob> => {
    const { file: held, read: part } = live.current;
    if (!held || !part) throw new StudioError("Bring the part's STEP file first.");
    const n = opened.current;
    const started = await startPartDesign(apiBaseUrl, held, part.map, now, asked);
    if (n !== opened.current) return started;
    setDesign(started);
    setDesignedOn(JSON.stringify(now));
    setApplied(null); setKept(null);
    setSolve(null); setSolvedSetup(null); setRepair(null); setDamage(null);
    follow(started, n, (job) => readPartDesignState(apiBaseUrl, job), setDesign);
    return started;
  }, [apiBaseUrl, follow]);

  const startRepair = useCallback(async (now: PartSetup, asked: PartRepairAsk): Promise<PartRepairJob> => {
    const { file: held, read: part } = live.current;
    if (!held || !part) throw new StudioError("Bring the part's STEP file first.");
    const n = opened.current;
    const started = await startPartRepair(apiBaseUrl, held, part.map, now, asked);
    if (n !== opened.current) return started;
    setRepair(started); setRepairedOn(JSON.stringify(now));
    setSolve(null); setSolvedSetup(null); setDamage(null);
    setDesign(null); setDesignedOn(null); setApplied(null); setKept(null);
    follow(started, n, (job) => readPartRepairState(apiBaseUrl, job), setRepair);
    return started;
  }, [apiBaseUrl, follow]);

  const startDamage = useCallback(async (now: PartSetup, asked: PartDamageAsk, said: DamageSaid, ask = ""): Promise<PartDamageJob> => {
    const { file: held, read: part } = live.current;
    if (!held || !part) throw new StudioError("Bring the part's STEP file first.");
    const n = opened.current;
    const started = await startPartDamage(apiBaseUrl, held, part.map, now, asked);
    if (n !== opened.current) return started;
    const about = { asked, said, setup: JSON.stringify(now) }, drawnAs = fitting.current.named;
    setDamage({ job: started, ...about });
    setListed((before) => withRun<RunRead>(before, { job: started.job_id, asked, inches: said.inches, reference: said.reference, setup: now, at: new Date().toISOString(), ask,
      sizes: drawnAs ? Object.fromEntries(drawnAs.sizes.map((s) => [s.name, s.value])) : null, now: started }));
    setHeld({ asked, inches: said.inches }); setLost(null);
    setSolve(null); setSolvedSetup(null); setRepair(null);
    setDesign(null); setDesignedOn(null); setApplied(null); setKept(null);
    follow(started, n, (job) => readPartDamageState(apiBaseUrl, job), (job) => setDamage({ job, ...about }));
    return started;
  }, [apiBaseUrl, follow]);

  // the runs of the list that are not the one followed: each read until it ends, once as the part is opened again
  const followedNow = damage?.job.job_id ?? null;
  useEffect(() => {
    const open = listed.filter((r) => r.job !== followedNow && (!r.now || !ENDED.has(r.now.state)));
    if (!open.length) return;
    let current = true;
    const timer = window.setTimeout(() => {
      void Promise.all(open.map((r) => readPartDamageState(apiBaseUrl, r.job).catch(() => notReadAgain(r.job)))).then((read) => {
        if (current) setListed((before) => before.map((r) => { const now = read.find((j) => j.job_id === r.job); return now ? { ...r, now } : r; }));
      });
    }, open.some((r) => !r.now) ? 0 : 2 * POLL_MS);
    return () => { current = false; window.clearTimeout(timer); };
  }, [apiBaseUrl, listed, followedNow]);

  const applyDesign = useCallback((job: PartDesignJob) => {
    const designed = job.state === "done" ? job.result : null;
    if (!designed) return;
    setSetup(designed.setup);
    setCheck((before) => designedCheck(designed, before));
    setSources((before) => sourcesDesigned(before, designed.setup));
    setApplied(job.job_id);
  }, []);
  const keepDesign = useCallback((job: PartDesignJob) => setKept(job.job_id), []);

  const inches = useMemo(() => held?.inches ?? writtenInInches(sources), [held, sources]);
  const damagedOn = damage?.setup ?? null;
  const damageApart = useMemo<DamageApart | null>(() => {
    if (damagedOn !== null) { const what = changedSince(JSON.parse(damagedOn) as PartSetup, setup); return what ? { is: "changed", what } : null; }
    return held && (solve || design || repair) ? { is: "left_out", ...held } : lost ? { is: "lost", ...lost } : null;
  }, [damagedOn, setup, held, lost, solve, design, repair]);

  // a solve's answer shows as soon as the solve has it, while its second solver's check still runs (ADR-0170 amendment 3)
  const shownResult = solve?.state === "done" ? solve.result : solve?.state === "running" && solve.early ? solve.early
    : design?.state === "done" && design.result && applied === design.job_id ? design.result.part_result : null;

  // the features are the part's only when the description they were drawn from is the model's now and its drawing holds the part's
  // own holes: a file of the engineer's own, never moved onto the drawing, keeps its own holes and names no size
  const drawnKey = named ? JSON.stringify(named.drawn) : null;
  const features = useMemo(() => (drawnFeatures?.map && read && drawnFeatures.drawn === drawnKey && sameHoles(drawnFeatures.map, read.map)
    ? drawnFeatures.features : null), [drawnFeatures, read, drawnKey]);
  const featuresRead = drawnKey !== null && drawnFeatures?.drawn === drawnKey;
  const readFeatures = useCallback(() => {
    const description = fitting.current.named?.drawn;
    if (!apiBaseUrl || !description) return;
    const key = JSON.stringify(description);
    if (featuresAsked.current === key) return; // read or being read: once a description
    featuresAsked.current = key;
    // a drawing refused or not answered leaves the hole said without its sizes, as for a part no description draws
    const none = { drawn: key, map: null, features: null };
    void drawPart(apiBaseUrl, description).then((drawn) => {
      setDrawnFeatures(drawn.state === "drawn" && drawn.features ? { drawn: key, map: drawn.features.map, features: drawn.features.features } : none);
    }, () => setDrawnFeatures(none));
  }, [apiBaseUrl]);
  const designSizes = useMemo(() => named?.sizes ?? [], [named]);

  const value = useMemo<PartState>(() => ({
    apiBaseUrl, file, reading, map: read?.map ?? null, drawing: read?.drawing ?? null, shape: read?.shape ?? null, problem, setup, check, sources, proposals, propose, clicks, setClicks, libraryDesign, takeDesign, notCarried, leaveDesign, modelDesign, limits, setLimits, redraw, fitBondGap, takeSize, kept_as: keptAs, forget, touched, solve, solvedSetup, solvedIn,
    design, designedOn, applied, kept, repair, repairedOn, damage, damaged, runs, damageApart, inches, shownResult, open, adopt, startSolve, startDesign, startRepair, startDamage, applyDesign, keepDesign,
    features, featuresRead, designSizes, readFeatures,
  }), [features, featuresRead, designSizes, readFeatures, apiBaseUrl, file, reading, read, problem, setup, check, sources, proposals, propose, clicks, libraryDesign, takeDesign, notCarried, leaveDesign, modelDesign, limits, setLimits, redraw, fitBondGap, takeSize, keptAs, forget, touched, solve, solvedSetup, solvedIn, design, designedOn, applied, kept, repair, repairedOn, damage, damaged, runs, damageApart, inches, shownResult, open, adopt,
    startSolve, startDesign, startRepair, startDamage, applyDesign, keepDesign]);
  return <PartContext.Provider value={value}>{children}</PartContext.Provider>;
}
