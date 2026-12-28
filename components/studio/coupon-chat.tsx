"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ArrowUp, Calculator, Check, CircleAlert, FlaskConical, Layers3, MessagesSquare, Play, RotateCcw, Sparkles, SlidersHorizontal, TableProperties } from "lucide-react";
import { MAX_MESSAGE, allCouponTests, answerGeneral, answerResult, DAILY_LIMIT_REASON, offeredHere, assistantInfo, couponValues, isActive, listCoupons, proposeRows, readPlace, readResultRequest, sameResults, StudioError, type ResultRequest, type AssistantInfo, type CheckAnswer, type ImportedModel, type CouponSummary, type Fields,
  type GeneralAnswer, type JobStatus, type ProposalAnswer, type ResultAnswer, type UnreadPart, approvePlan, askPlan, noPlanner, putProject, readPlan, suggestChange, type Plan } from "@/lib/studio-api";
import { planCase, planDrawing } from "@/lib/plan-steps";
import { newFlow, PlanCard, type PlanFlow } from "./plan-card";
import { StageCard } from "@/components/workspace/stage-card";
import { advanceRequest, approvedOnward, askRequest, changeStage, currentStage, movesOn, noStages, readRequest, type AgentRequest } from "@/lib/agent-requests";
import { wayAsked, type Way } from "@/lib/way-asked";
import { confirmsFailure, contradictsFailure, decidesNote, failureAnswer, failureLines, failureVerdict, judged, missingLine, noFailureLine, plyWords, type FailureAnswer, wayAnswer } from "@/lib/result-failure";
import { summaryAnswer, type SummaryQuantity } from "@/lib/result-summary";
import { readQa } from "@/lib/plan-qa";
import { NO_RESULT_TRUST, trustAnswer, trustOf } from "@/lib/trust-answer";
import { factsOf, generalLines, headed, olderNote, readAt, whyLines } from "@/lib/result-why";
import { isConditionOrLoad, termLines, type FeaTerm, type TermQuestion } from "@/lib/fea-terms";
import { appliedOf } from "@/lib/applied";
import { workingFor, workingOf, type FoundWorking } from "@/lib/result-working";
import dynamic from "next/dynamic";
import { changesBetween } from "@/lib/model-versions";
import { alreadySet, couponOffer, couponRowsFrom, plateLater, plateLines, isPlateLoad, proposalLabel, proposalNote, plateOffer, plateWith, unreadLines } from "@/lib/proposals";
import { rowsOf, statedUnset, stillUnset, unsetName, type StatedUnset } from "@/lib/stated-unset";
import { plateValues, regionsHere, type PlateLists } from "@/lib/studio-plate";
import { isStrength, strengthNames, strengthsAnswer, strengthsKeptWarning, strengthsLeft } from "@/lib/ply-strengths";
import { ownWords, plateFromCoupon, readPlateEdit } from "@/lib/plate-edits";
import { followedAnswer, type FollowedAsk } from "@/lib/followed-ask";
import { answerResultQuestion, comparisonNote, describeElement, elementWhere, extremeLines, extremesNote, extremeWords, questionFrom, RESULT_COLUMNS,
  readResultQuestion, resultOffer, resultUnit, thresholdVerdict, valueLines, type ElementFacts, type ResultExtremes, type ResultQuestion, type ResultValues } from "@/lib/result-question";
import { notSent, notSentWarning, rowsSet } from "@/lib/old-values";
import { heldNotRun, rowsThatRun, type Stopped } from "@/lib/run-rows";
import { StandingWarning } from "@/components/workspace/talk-parts";
import { ProposalCard, SuggestionCard, UnreadList, type ProposalLine, type SuggestionStatus } from "./proposal-card";
import { asksSuggestion, NO_RESULT_YET, suggestionLines, suggestionOnApply, type Suggestion } from "@/lib/result-suggestion";
import { CheckIssues } from "./check-fix";
import {
  asPlate, blankForm, buildValues, exampleForm, fieldByLabel, followedRow, formFromValues, libraryOptions, mergeRows, OPEN_HOLE_TEST, PLATE_TEST, UNIT_SYSTEMS, unitLabels, unitsOf, unitWords, withTest, type StudioForm,
} from "@/lib/studio-form";
import {
  applyMessage, COMMON_MATERIALS, couponLines, isBending, unitsNamed, labelOf, libraryConstants, LAYUP_CHOICES, layupNotation, layupRows, libraryThickness, LOAD_CHIPS,
  missingIn, nextStep, parseLayup, PUSH_CHIPS, sizeChipOf, stepOfKey, switchUnits, TEST_CHOICES, type ChatStep,
} from "@/lib/studio-chat";
import { chatTool, toolNamed } from "@/lib/chat-tools";
import { ASKING, askedOfResult, asksUnread, modelAsksResults, resultOnceSolved, routeMessage, type SectionAsked } from "@/lib/chat-route";
import { notRunLine, otherCaseLines, refusedLine, solvedCase, type OtherCase } from "@/lib/other-case";
import { caseSentence, solvedForFields } from "@/lib/solved-for";
import { notRun } from "@/lib/not-run";
import { aboutAnswer, cadAnswerKind, cadAnswerPoints, checkTitle, unreadWords, unusedLine, type AboutTopic } from "@/lib/chat-about";
import { modelFileAnswer } from "@/lib/model-file";
import type { ModelProgram } from "@/lib/studio-api";
import { firstSolveNote, importedPullAnswer, progressiveWords, pullState } from "@/lib/part-progressive";
import { ModelFileButtons } from "./model-download";
import { printed } from "@/lib/studio-colors";
import { placeShown, type PlaceShown } from "@/lib/place-answer";
import { answerOf, answerStat, checkedBeside, criterionMeasure, holeEdgeStat, CRITERION_NAMES, modeWords, outsideWhere } from "@/lib/studio-answer";
import { panel, panelOfKey, panelOfStep, panelToFix, type PanelId } from "@/lib/workspace-panels";
import { tab, TAB_OF_STEP, tabOfKey, tabToFix, type TabId } from "@/lib/model-tree";
import { openPanel, revealPanel } from "@/components/workspace/panels/step-panel";
import { takeHandoff } from "@/lib/handoff";
import { takeConfirmed } from "@/lib/reading";
import { hasWork, isUuid, projectOfRecord, uploadOf } from "@/lib/project-store";
import { saysMore, TARGET_TITLES } from "@/lib/work-intent";
import { SwitchAsk } from "@/components/workspace/switch-ask";
import { SourceName } from "@/components/workspace/theory-answer";
import { KeptEntryView, useKeptTalk, type KeptWordsEntry } from "@/components/workspace/conversation";
import { planWaits, requestWaits } from "@/lib/kept-plans";
import { tabStorage, useProject } from "./project-context";
import { resultsOnPage } from "./use-imported-model";
import { runWhen } from "@/lib/run-history";
import { TOW_TEST } from "@/lib/studio-tow";
import { ENABLED, hiddenReason, isTestEnabled, isUnsymmetricLayup, understoodWithout, withoutHidden } from "@/lib/enabled-tests";
import { typedMessage } from "@/lib/message-text";
import { tensionReady, valuesInUse, workspaceValues } from "@/lib/tension-screen";
import { ANALYSIS_UNAVAILABLE, checkShownOf, checkText, customerText, importProblemWords, runHeadline, runProblem, setWords, stepOfStage, thickShellLine, verificationOf, firstMeshOf, previewNote, previewSentence } from "@/lib/studio-copy";
import { Slot } from "@/components/workspace/canvas-slots";
import { useEarlyWords } from "@/components/use-early-words";

const RUN_BY_KEY = "anisotropy.studio.run_by";

/** The typeset steps of a working (ADR-0103) load when one is first shown: the typesetter stays out of the workspace's first load. */
const WorkingSteps = dynamic(() => import("./working-steps").then((module) => module.WorkingSteps), {
  ssr: false, loading: () => <p className="chat-note" role="status">Typesetting the working…</p>,
});

/** `stage` marks an entry said while an imported model or a past run had the stage: the conversation about what is shown, which is all
 * the chat shows while it is (ADR-0109 amendment 1). */
type Entry = { stage?: boolean } & ( // an answer read from a result holds that result as `from`, and the chat says under it which case was solved (ADR-0099 amendment 19)
  | KeptWordsEntry // said before the project was opened again (ADR-0235), in the words it had
  | { id: number; role: "user"; text: string }
  | { id: number; role: "assistant"; kind: "text"; title?: string; body?: ReactNode; tone?: "problem"; from?: Fields | null; pulled?: boolean } // pulled: of a pull followed to failure, whose load is no one load
  | { id: number; role: "assistant"; kind: "ask"; step: ChatStep | "reopen" }
  | { id: number; role: "assistant"; kind: "check"; answer: CheckAnswer; asked?: boolean; /** what the message names that the check judges nothing at */ unused?: string }
  | { id: number; role: "assistant"; kind: "job"; job: string }
  | { id: number; role: "assistant"; kind: "result"; job: string }
  | { id: number; role: "assistant"; kind: "proposal"; answer: ProposalAnswer; suggest?: boolean; asked?: string | null; said?: string; stopped?: Stopped[]; gone?: string[] } // gone: strengths of the ply before that are left blank, the message giving the new ply's others; stopped: rows its run would not take, with why; suggest: the message also asked for a change to try; asked: its ask of the result; said: the message read
  // a value read from the results on the page (ADR-0099): the answer as read, the fields it was read from, and whether they were a preview
  | { id: number; role: "assistant"; kind: "values"; answer: ResultValues; from: Fields; preview: boolean; verdict?: string | null }
  // where a quantity is largest in those results (ADR-0100): stored values picked out, by the page's patterns or a model's reading
  | { id: number; role: "assistant"; kind: "extremes"; answer: ResultExtremes; from: Fields; preview: boolean; reader: "patterns" | "model"; verdict?: string | null }
  // the working behind the answer, as the package wrote it (ADR-0103): the chain asked for, the fields it is of, and whether they were a preview
  | { id: number; role: "assistant"; kind: "working"; found: Extract<FoundWorking, { kind: "chain" }>; from: Fields; preview: boolean }
  // which ply fails first, whether the coupon fails and at what loading: the package's own answer (ADR-0099 amendment 1)
  // `confirmed`: the message stated the answer back, right, and asked if it is so, so the answer opens with "Yes" (ADR-0099 amendment 3)
  | { id: number; role: "assistant"; kind: "failure"; found: FailureAnswer; from: Fields; preview: boolean; reader: "patterns" | "model"; confirmed: boolean; asked?: string; before?: string[] }
  // what an element is and where it sits, said from the fields (ADR-0099 amendment 3)
  | { id: number; role: "assistant"; kind: "element"; answer: ElementFacts; from: Fields }
  // a question of why, answered in words from the results' fact sheet and our theory pages (ADR-0102)
  | { id: number; role: "assistant"; kind: "why"; answer: ResultAnswer; from: Fields; preview: boolean | string; place: string | null; older: string | null }
  // another section asked for while the coupon holds work: one tap to go, the coupon kept (ADR-0124)
  | { id: number; role: "assistant"; kind: "switch"; target: Switchable; carried: string }
  // a plan made by the API from the engineer's sentence (ADR-0144), where it stands, and the words it was made from
  | { id: number; role: "assistant"; kind: "plan"; flow: PlanFlow; said: string }
  // a sentence worked as stages of agents (ADR-0191 amendment 5): the request as the API holds it, and each working stage's plan as
  // the page carries it, by the stage's number
  | { id: number; role: "assistant"; kind: "request"; said: string; request: AgentRequest; flows: Record<number, PlanFlow>; problem: string | null; approved: boolean }
  // one change to try after a result (ADR-0152): the API's answer, the setup it was worked out for, and whether it was applied
  | { id: number; role: "assistant"; kind: "suggestion"; answer: Suggestion; setup: string; status: SuggestionStatus; checked: string | null });
/** The sections a coupon's chat opens on request (ADR-0124), and the wing's page under FEA (ADR-0118 amendment 1). */
type Switchable = "laminate" | "cad" | "wing";
/** The project's own cards: a question, a check, a run and its results, a proposal, a plan. Their buttons act on the project. */
const PROJECT_KINDS = new Set(["ask", "check", "job", "result", "proposal", "plan", "request", "suggestion"]);
const PICKED_UP = "Picked up where you left off";
/** Whether an entry comes back as it was when the project is opened again (ADR-0235): a message, or a plan or a request still waiting. */
const goesOn = (e: Entry): boolean => e.role === "user" || (e.role === "assistant" && ((e.kind === "plan" && planWaits(e.flow)) || (e.kind === "request" && requestWaits(e.request, e.flows))));
type Without<T> = T extends unknown ? Omit<T, "id"> : never;
/** What the engineer said before this message, oldest first; the message itself may already stand in the chat. */
const saidBefore = (entries: readonly Entry[], text: string): string[] => {
  const said = entries.flatMap((e) => (e.role === "user" ? [e.text] : []));
  return said.at(-1) === text ? said.slice(0, -1) : said;
};
type NewEntry = Without<Entry>;
/** The own ply a message makes another, held while the page asks for its strengths (ADR-0144 amendment 45): the entry that asks, its rows,
 * the message, and the card's lines of it. */
type PlyAsked = { id: number; rows: StudioForm; question: string; said: string; proposals: ProposalAnswer["proposals"] };
const leftBlank = (keys: string[]) => `${strengthNames(keys)} ${keys.length > 1 ? "are" : "is"} left blank for the new ply, so no failure load is given.`;

/** What another page handed over: a message typed on the home page, the start screen or another section (session storage, or ?prompt=
 * when storage is blocked), the message that set a blank FEA project up as a coupon (ADR-0124), and a library material (?material=),
 * each used once. */
function readHandoff(): { prompt: string; setUp: string; material: string; rows: Record<string, string> } {
  const params = new URLSearchParams(window.location.search);
  const carried = takeHandoff(tabStorage());
  const prompt = carried.prompt || params.get("prompt") || "";
  const material = libraryOptions.some((m) => m.id === params.get("material")) ? params.get("material")! : "";
  if (params.has("prompt") || params.has("material")) {
    params.delete("prompt"); params.delete("material");
    window.history.replaceState(null, "", window.location.pathname + (params.size ? `?${params}` : ""));
  }
  return { prompt: prompt.trim().slice(0, MAX_MESSAGE), setUp: carried.setUp, material, rows: carried.rows };
}

/** The rows a hand-off states (ADR-0172 amendment 10) laid on the coupon: only the form's own keys, in the units they were stated in; a
 * coupon in other units is restated in those first, which clears its dimensioned rows, as switching units does (the page converts nothing). */
function withCarriedRows(form: StudioForm, rows: Record<string, string>): StudioForm {
  const blank = blankForm();
  const known = Object.fromEntries(Object.entries(rows).filter(([key]) => key in blank));
  if (!Object.keys(known).length) return form;
  const units = known.units && UNIT_SYSTEMS.includes(known.units) ? known.units : unitsOf(form);
  return mergeRows(units === unitsOf(form) ? form : switchUnits(form, units).form, known);
}

/** The size a hand-off set, in the words of the chat's first message: "1440 × 240 mm, with a 6 mm hole"; empty when it set none. */
function carriedSize(form: StudioForm, rows: Record<string, string>): string {
  if (!rows["length"] || !rows.width) return "";
  const unit = unitLabels(unitsOf(form)).length;
  return `${form.length} × ${form.width} ${unit}` + (rows.hole_diameter ? `, with a ${form.hole_diameter} ${unit} hole` : "");
}

function today(): string { return new Date().toISOString().slice(0, 10); }
const sentence = (words?: string) => (words ? `${words.charAt(0).toUpperCase()}${words.slice(1)}.` : undefined);
function remembered(key: string): string { try { return window.localStorage.getItem(key) ?? ""; } catch { return ""; } }
function remember(key: string, value: string) { try { window.localStorage.setItem(key, value); } catch { /* storage blocked: the name is simply not kept */ } }
const materialName = (id: string) => libraryOptions.find((m) => m.id === id)?.name ?? id;
/** An estimate as a row value: four significant figures, written out (680000 psi, not 6.800e+5), so the row reads as typed. */
const estimated = (value: number) => String(Number(value.toPrecision(4)));
const libraryEntry = (id: string) => libraryOptions.find((m) => m.id === id);

/** Where an answer is on the model (ADR-0099): its element, its ply and face when it holds one row, and the first quantity asked for as
 * the field the model is coloured by. */
function placeOf(answer: ResultValues | ResultExtremes) {
  if (answer.kind === "extremes") { // the first quantity's overall extreme
    const block = answer.blocks[0], row = block.rows[block.best];
    return { element: row.element, ply: row.ply, face: row.face, field: RESULT_COLUMNS[block.column]?.field };
  }
  const one = answer.rows.length === 1 ? answer.rows[0] : null;
  return { element: answer.element, ply: one ? one.ply : null, face: one ? one.face : null, field: RESULT_COLUMNS[answer.columns[0]]?.field };
}
/** Where a first-ply failure is on the model: its element and ply, coloured by that ply's failure index in its criterion. */
const failurePlace = (row: FailureAnswer["row"]) => ({ element: row.element, ply: row.ply, face: row.face, field: "failure_index_ply", criterion: row.criterion });
const capital = (words: string) => words.charAt(0).toUpperCase() + words.slice(1);

const QUESTIONS: Record<ChatStep | "reopen", { title: string; text?: string }> = {
  test: { title: "What are we analysing?", text: "Pick a test, or describe the coupon in one line, e.g. “unnotched tension, ASTM D3039, IM7/8552, [45/0/-45/90]s, 1 mm pull”." },
  material: { title: "Which material?", text: "Pick one from the library, or enter your own under Layup and material." },
  shear: { title: "Out-of-plane shear moduli", text: "G13 and G23 are not in the library. Use the tape estimate (G13 = G12, G23 = E2/3) or enter measured values." },
  layup: { title: "What is the layup?", text: "Bottom ply first. 0° runs along the load." },
  geometry: { title: "Coupon size", text: "Length runs along the load, e.g. “250 x 25 mm, 56 mm tabs”." },
  loading: { title: "How is it loaded?" },
  name: { title: "Who is running it?", text: "Your name goes on the report." },
  review: { title: "Checking the setup" },
  reopen: { title: "Reopen a saved coupon", text: "Running it again adds a new run." },
};

function Chips({ children }: { children: ReactNode }) { return <div className="chat-chips">{children}</div>; }

/** A suggestion that opens a panel on the left: the rows live there (ADR-0062, part 5); a step panel of the full form, or a tab of the
 * model tree (ADR-0111). */
function PanelLink({ id, children }: { id: PanelId | TabId; children: ReactNode }) {
  return <button type="button" data-panel={id} onClick={() => openPanel(id)}><SlidersHorizontal size={14} /> {children}</button>;
}

/** How to add a boundary condition or a load of one's own, by what is offered here. It is read as the line is drawn, not when it was said: a
 * message sent as the page opens is answered before the API has said what it offers. */
function OwnConditions() {
  const { allTests, plates } = useProject();
  return <>{allTests ? "For boundary conditions of your own, choose Plate." : plates
    ? "For one of your own, name the edge or the face: “fix the left edge”, “0.1 MPa on the face”." : "Change the load under Loads."}</>;
}

/** The coupon assistant (ADR-0055; ADR-0062, part 5): a conversation beside the panels, on the one project they share. It offers one-click
 * choices, reads a typed line into the rows, checks and runs the setup, and for anything else names the panel that asks for it. */
export function CouponChat({ apiBaseUrl, onSwitch }: {
  apiBaseUrl: string;
  /** Opens another section with the message carried (ADR-0124): Laminate, a stack under loads per unit width (ADR-0060), or CAD. */
  onSwitch?: (target: Switchable, carried: string) => void;
}) {
  const { project, form, setForm: storeForm, plate, setPlate, run: runner, restored, allTests, plates, ansysModel, picked, showPlace, imported, past, setProposed, versions } = useProject(); // the rows and the run live in the project (ADR-0062)
  const projectRef = useRef(project);
  projectRef.current = project;
  const lastSaid = useRef<string | null>(null); // the engineer's last message: the reason a change it led to is kept with its version (ADR-0113)
  const plateRef = useRef(plate); // a plate's supports and loads (ADR-0054), read when a message is sent and when the setup is checked
  plateRef.current = plate;
  // the results on the page: what a question about a value is answered from (ADR-0099); an imported model's while it is open (ADR-0105),
  // a past run's while one is (ADR-0109)
  const shown = resultsOnPage(runner, imported, past);
  /** What it takes to have results to ask about, said where a question finds none. */
  const resultsFirst = () => (shown.imported ? "This model has no results: import one that solves, then ask again."
    : shown.past ? "This run's results are not open yet. Ask again in a moment."
    : checked?.state === "ready" ? "Say “run”, then ask again." : "Finish the setup and run it, then ask again.");
  // the tension screen's chat (ADR-0090): the material and the layup, the rest chosen by the software; every test's steps with the switch on.
  // A ref, since the first question waits for the API's answer and is asked before the page renders it
  const simpleRef = useRef(!allTests);
  simpleRef.current = !allTests;
  // a plate goes with its supports and loads, every row sent, on the full form and on the model tree alike (ADR-0089 amendment 7)
  // on the tree the package chooses what a plate's engineer is not asked for (amendment 8); the full form is asked for every row
  const valuesOf = (rows: StudioForm, lists: PlateLists = plateRef.current) => workspaceValues(rows, lists, !simpleRef.current);
  /** What the setup says that the result shown was not solved with, one line for under its answers; null for a result kept as it was solved. */
  const solvedWith = shown.live ? runner.liveFor : runner.ranFor, kept = shown.readOnly ? null : shown.fields;
  const unrun = useMemo(() => (kept ? notRun(form, workspaceValues(form, plate, allTests), kept, solvedWith) : []), [form, plate, allTests, kept, solvedWith]);
  /** What a message stated and the setup did not take, by name: a question of "now" asks of it, and no answer holds for it (ADR-0144 amendment 44). */
  const [plyWaits, setPlyWaits] = useState<StatedUnset[]>([]); // the rows of a ply held until its strengths are said (amendment 45)
  const refused = useMemo(() => (kept ? stillUnset([...runner.unset, ...plyWaits.filter((w) => !runner.unset.some((u) => u.key === w.key))], form).map((u) => unsetName(u.key, (key) => labelOf(key, unitsOf(form))).replace(/^Own material: /, "").replace(/^[A-Z](?=[a-z])/, (first) => first.toLowerCase())) : []), [kept, runner.unset, plyWaits, form]);
  /** Whether a plate's regions are offered to a message: every test is, or a plate is, and the coupon is one. */
  const platesRef = useRef(plates);
  platesRef.current = plates;
  const plateHere = () => formRef.current.test === PLATE_TEST && (allTests || platesRef.current);
  /** Whether every row of the coupon as it stands is offered (ADR-0089): the switch, or a founder's plate (amendment 7). */
  const offersAll = () => allTests || plateHere();
  const { checking, checked, job, fields, problem } = runner;
  const [entries, setEntries] = useState<Entry[]>([]);
  const [active, setActive] = useState<number | null>(null); // the question whose controls are live
  const [input, setInput] = useState("");
  const [coupons, setCoupons] = useState<CouponSummary[]>([]);
  const [model, setModel] = useState<AssistantInfo | null>(null); // a model that reads messages, when the API has one (ADR-0088)
  // the same, for a message sent from an earlier drawing of the page: a message carried from the start box is sent once the status is
  // known, from the first drawing, whose `model` is still the initial null (ADR-0144 amendment 10)
  const modelRef = useRef<AssistantInfo | null>(null); // set with `model` wherever it is set
  const [reading, setReading] = useState(false);
  // the planner (ADR-0144): off for the session once the API says it has none or today's plans are used; the sentence of a plan that
  // asked a question back, which the next message answers; and the runs approved plans started, which their cards follow
  const [planning, setPlanning] = useState(false);
  const [suggesting, setSuggesting] = useState(false); // one change to try is being worked out after a result (ADR-0152)
  const plannerOff = useRef(false);
  /** The rows a part's plan put in before the engineer wrote anything (ADR-0172 amendment 10): no work of theirs, so a coupon holding only
   * them is planned as a blank one, and a problem stated whole from a part is planned as one typed on a blank coupon (amendment 11). */
  const carriedRows = useRef<Record<string, string>>({});
  const stagesOff = useRef(false); // requests are not worked as stages here: a sentence is planned as before
  const driving = useRef(new Set<number>()); // the requests the page is asking the next step of
  // the waiting stage the next message changes (ADR-0191 amendment 7): its request's entry and the stage's number
  const [changing, setChanging] = useState<{ id: number; n: number } | null>(null);
  const planAsking = useRef<string | null>(null);
  const planJobs = useRef(new Set<string>());
  const composer = useRef<HTMLTextAreaElement>(null);
  useEarlyWords(composer, setInput);
  const nextId = useRef(1);
  const body = useRef<HTMLDivElement>(null);
  const formRef = useRef(form);
  useEffect(() => { formRef.current = form; }, [form]); // rows edited on the panels are the chat's rows too
  const live = useRef<{ active: number | null; entries: Entry[] }>({ active: null, entries: [] });
  useEffect(() => { live.current = { active, entries }; }, [active, entries]);
  const started = useRef(false);

  const setForm = useCallback((next: StudioForm) => { formRef.current = next; storeForm(next); }, [storeForm]);
  // the thread of the talk about the results (ADR-0099 amendment 3): the last question answered, which a follow-up of a few words leans
  // on, and the number of the element last spoken of, which "it" stands for
  const thread = useRef<ResultQuestion | null>(null);
  const about = useRef<number | null>(null);
  // the question the last card of proposals asked, which the next message answers (ADR-0088 amendment 9): sent with it, so "3 mm" after
  // "Which total thickness?" is that thickness
  const proposalAsked = useRef<string | null>(null);
  // an own ply that a message makes another, held until the engineer says what its strengths are (ADR-0144 amendment 45): the next message
  // answers, and only while the question (`id`) is the last thing said, so a "yes" to anything after it keeps no strength
  const plyAsked = useRef<PlyAsked | null>(null);
  const onStage = useRef(false); // whether an imported model or a past run has the stage, for the entries said while it does
  useEffect(() => { onStage.current = shown.readOnly; }, [shown.readOnly]);
  const add = useCallback((...items: NewEntry[]) => {
    const made = items.map((item) => ({ stage: onStage.current, ...item, id: nextId.current++ }) as Entry);
    // what the page says by itself while a ply waits for its strengths, such as a check that comes back late, goes above that question:
    // it stays the last thing said, so the next message still answers it (ADR-0144 amendment 45)
    const waits = made.every((e) => e.role === "assistant") ? plyAsked.current?.id : undefined;
    setEntries((list) => (waits !== undefined && list.at(-1)?.id === waits ? [...list.slice(0, -1), ...made, list[list.length - 1]] : [...list, ...made]));
    return made;
  }, []);
  const talk = useKeptTalk<Entry>("coupon", entries, setEntries, { nextId: () => nextId.current++, restore: (entry) => (goesOn(entry) ? entry : null), words: (entry) => !goesOn(entry),
    skip: (e) => e.role === "assistant" && (e.kind === "ask" || e.kind === "switch" || (e.kind === "text" && e.title === PICKED_UP)),
    onRestored: (back) => {
      for (const e of back) {
        if (e.role !== "assistant") continue;
        if (e.kind === "plan" && e.flow.plan.state === "proposed") setProposed(planDrawing(e.flow.plan));
        if (e.kind === "request" && movesOn(e.request)) void drive(e.id, e.request);
      }
      const last = back.at(-1);
      if (last?.role === "assistant" && last.kind === "plan" && last.flow.plan.state === "question") planAsking.current = last.flow.plan.ask;
      if (last?.role === "assistant" && last.kind === "request" && last.request.state === "question") planAsking.current = last.request.ask;
    } });
  const ask = useCallback((step: ChatStep | "reopen") => {
    const [entry] = add({ role: "assistant", kind: "ask", step });
    setActive(entry.id);
  }, [add]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    let current = true;
    void allCouponTests(apiBaseUrl).then((all) => { if (current) begin(all); }); // which chat this is waits for the API's switch (ADR-0089)
    return () => { current = false; started.current = false; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  function begin(all: boolean) {
    simpleRef.current = !all;
    const name = remembered(RUN_BY_KEY);
    const start: StudioForm = { ...formRef.current, filled_by: formRef.current.filled_by || name, date: formRef.current.date || today() };
    setForm(start);
    // a reading confirmed in the start box (ADR-0233): its plan is approved and under way, shown on its card as one approved here
    const confirmed = takeConfirmed(tabStorage(), projectRef.current.id);
    if (confirmed) {
      if (confirmed.job) { planJobs.current.add(confirmed.job.job_id); runner.follow(confirmed.job); }
      add({ role: "user", text: confirmed.statement }, { role: "assistant", kind: "plan", said: confirmed.statement,
        flow: { ...newFlow(confirmed.plan), stage: "approved", job: confirmed.job?.job_id ?? null, blocked: confirmed.blocked } });
      return;
    }
    const tensionRows = ["library", "ply_1", "own_name"].some((key) => (start[key] ?? "").trim()); // the tension screen names the test itself
    if (simpleRef.current ? tensionRows : start.test) {
      add({ role: "assistant", kind: "text", stage: false, title: restored ? PICKED_UP : "Picked up from the panels", // the project's, also when a past run opens with the page
        body: <p>Your inputs are kept. Here is what is still needed.</p> });
      proceed(start);
      return;
    }
    // a library material sent from its page, or a message typed on the home page, starts the conversation
    const handoff = readHandoff();
    // the test and sizes a plan stated as numbers go in as rows before the message is read (ADR-0172 amendment 10)
    const carried = withCarriedRows(start, handoff.rows);
    if (carried !== start) setForm(carried);
    carriedRows.current = Object.fromEntries(Object.entries(carried).filter(([key, value]) => value !== start[key]));
    const size = carried !== start ? carriedSize(carried, handoff.rows) : "";
    if (handoff.setUp) { // a blank FEA project set up as a coupon (ADR-0124): the message that did it heads the talk, which reads on
      add(...(handoff.setUp === handoff.prompt ? [] : [{ role: "user", text: handoff.setUp } as NewEntry]),
        { role: "assistant", kind: "text", title: "Coupon test set up", body: <p data-testid="chat-set-up">The model tree now holds a coupon&apos;s tabs{size ? `, sized from the part: ${size}` : ""}. Ask anything about FEA here too.</p> });
    }
    if (handoff.material) {
      setForm({ ...carried, library: handoff.material });
      add({ role: "assistant", kind: "text", title: `Material: ${materialName(handoff.material)}`, body: <p>From the material library. Change it any time.</p> });
    }
    // a hand-off that set the test asks what is missing next; otherwise the chat starts where it always does
    ask(simpleRef.current ? nextStep(carried, true) : carried.test && carried !== start ? nextStep(carried) : "test");
    // a message carried from the start box waits for the assistant's status, so a model reads it where one does and the planner can
    // plan it: sent at once it was read by the page's patterns alone, a problem stated whole losing all but a word or two
    if (handoff.prompt) {
      const typed = handoff.prompt;
      if (!apiBaseUrl) send(typed);
      else void assistantInfo(apiBaseUrl).catch(() => null).then((info) => { modelRef.current = info; send(typed); });
    }
  }

  useEffect(() => {
    if (!apiBaseUrl) return;
    let current = true;
    void assistantInfo(apiBaseUrl).then((info) => { if (current) { modelRef.current = info; setModel(info); } });
    return () => { current = false; };
  }, [apiBaseUrl]);

  // a model brought in as a file (ADR-0105): said once per answer, with what can be asked of it, or why it was not read or not solved
  const announced = useRef<ImportedModel | null>(null);
  useEffect(() => {
    const brought = imported.model;
    if (!imported.open || !brought || announced.current === brought) return;
    announced.current = brought;
    const why = importProblemWords(brought);
    if (brought.state === "solved") {
      add({ role: "assistant", kind: "text", title: "Model imported",
        body: <p data-testid="chat-imported" data-state="solved">{brought.name}: {brought.reading?.elements} elements{brought.reading?.layup ? `, ${brought.reading.layup}` : ""}, solved as the file states it.
          {brought.pull ? " Its plies soften by the file’s fracture energies, so it was then followed to failure as its boundary moves." : ""}
          {" "}Ask about its results: {brought.pull ? "“what is the largest force?”, “in what order do the plies fail?” or " : ""}“where is the stress highest?”{brought.pull ? "" : ", “why does it fail there?” or “show me the formula”"}.</p> });
    } else {
      add({ role: "assistant", kind: "text", tone: "problem", title: brought.state === "read" ? "Model read, not solved" : "File not read",
        body: <p data-testid="chat-imported" data-state={brought.state}>{brought.name}: {why}</p> });
    }
  }, [imported.open, imported.model, add]);

  // a past analysis opened again (ADR-0109): said once per run, with what can be asked of it
  const opened = useRef<string | null>(null);
  useEffect(() => {
    const job = past.job;
    if (!past.open || !job || !past.fields || opened.current === job.job_id) return;
    opened.current = job.job_id;
    add({ role: "assistant", kind: "text", title: "Past run opened",
      body: <p data-testid="chat-past">{job.coupon}, {runWhen(job.finished_at ?? job.started_at)}. Ask about its results: “which ply fails first?” or “where is the stress highest?”.</p> });
  }, [past.open, past.job, past.fields, add]);

  useEffect(() => {
    if (!apiBaseUrl) return;
    const controller = new AbortController();
    listCoupons(apiBaseUrl, controller.signal).then(setCoupons).catch(() => setCoupons([]));
    return () => controller.abort("replaced");
  }, [apiBaseUrl]);

  useEffect(() => { body.current?.scrollTo({ top: body.current.scrollHeight, behavior: "smooth" }); }, [entries, checking, fields, reading, planning, suggesting]);

  // a row typed on a panel answers the open question: move on, and when nothing is missing offer the check
  useEffect(() => {
    const current = live.current.entries.find((e) => e.id === live.current.active);
    if (!current || current.role !== "assistant" || current.kind !== "ask" || current.step === "review" || current.step === "reopen") return;
    if (form.test === TOW_TEST) { proceed(form); return; } // a fibre tow picked on a panel: hand over to its panels once (ADR-0074)
    if (missingIn(current.step, form, simpleRef.current).length) return;
    const step = nextStep(form, simpleRef.current);
    if (step !== "review") { ask(step); return; }
    setActive(null);
    add({ role: "assistant", kind: "text", title: "Ready to check",
      body: <><p>Everything is stated.</p><Chips><button type="button" onClick={() => void check(formRef.current)}><Check size={14} /> Check setup</button></Chips></> });
  }, [form]); // eslint-disable-line react-hooks/exhaustive-deps

  /** `asked` when the engineer asked whether it is ready ("is my setup ok?"): the answer then opens with Yes or No. */
  async function check(values: StudioForm, lists?: PlateLists, asked = false, unused?: string) {
    setActive(null);
    if (!apiBaseUrl) {
      add({ role: "assistant", kind: "text", tone: "problem", title: "Analysis unavailable",
        body: <p>Analysis is not available on this page. The setup can be stated but not checked or run.</p> });
      return;
    }
    try {
      const answer = await runner.check(valuesOf(values, lists));
      add({ role: "assistant", kind: "check", answer, asked, unused });
    } catch (error) {
      add({ role: "assistant", kind: "text", tone: "problem", title: "The setup could not be checked", body: <p>{error instanceof StudioError ? error.message : "Try again."}</p> });
    }
  }

  /** Ask the next missing thing, or check the setup once nothing is missing. A test the studio does not offer yet (ADR-0089) goes on only
   * when the API says the switch shows every test; it is asked here, once per address, since a restored project may arrive before the
   * answer. */
  function proceed(next: StudioForm) {
    const hidden = hiddenReason(next, false);
    if (!hidden) { proceedWith(next); return; }
    void offeredHere(apiBaseUrl).then((offered) => {
      if (offered.all || (offered.plates && next.test === PLATE_TEST)) { proceedWith(next); return; } // a founder's plate (ADR-0089 amendment 7)
      setActive(null);
      add({ role: "assistant", kind: "text", tone: "problem", title: "Not offered yet",
        body: <><p data-testid="chat-not-available">{hidden} Your inputs are kept.</p>
          <Chips><button type="button" onClick={loadExample}><FlaskConical size={14} /> Start from the IM7/8552 tension example</button>
            <button type="button" onClick={() => ask("test")}>Pick the test</button></Chips></> });
    });
  }

  function proceedWith(next: StudioForm) {
    if (next.test === TOW_TEST) { // a fibre tow record is no coupon: its rows and specimens are the tow panels' (ADR-0074)
      setActive(null);
      add({ role: "assistant", kind: "text", title: "Fibre tow tests use the panels",
        body: <><p>Enter the fibre, the test and each specimen&apos;s forces on the left, then Calculate.</p>
          <Chips><button type="button" onClick={() => openPanel("tow-fibre")}><SlidersHorizontal size={14} /> Open The fibre tow</button></Chips></> });
      return;
    }
    if (next.test === PLATE_TEST) {
      setActive(null);
      add({ role: "assistant", kind: "text", title: "Plates are set up on the model",
        body: allTests ? <><p>Pick the held and loaded regions under Boundary conditions and loads, or click an element on the model.</p>
          <Chips><PanelLink id="loads">Open Boundary conditions and loads</PanelLink></Chips></>
          : <><p>Say which edge or face is held and which is loaded, for example “fix the left edge and pull the right edge with 10 kN”, or click
            it on the model. Each goes under Boundary conditions or Loads on the left.</p>
          <Chips><PanelLink id="conditions">Open Boundary conditions</PanelLink><PanelLink id="loads">Open Loads</PanelLink></Chips></> });
      return;
    }
    const step = nextStep(next, simpleRef.current);
    if (step === "review") void check(next);
    else ask(step);
  }

  /** A changed setup leaves the last results behind; a run still going keeps its progress. */
  function clearRun() {
    runner.clearChecked();
    runner.clearResults();
  }

  /** Apply rows from a click, echo what the engineer chose, and move on. */
  function answer(echo: string, rows: StudioForm) {
    const next: StudioForm = mergeRows(formRef.current, rows); // a new test clears a standard it is not under (ADR-0072)
    if (rows.filled_by) remember(RUN_BY_KEY, rows.filled_by.trim());
    versions.attribute("you", echo);
    setForm(next);
    clearRun();
    add({ role: "user", text: echo });
    proceed(next);
  }

  /** The coupon restated in another system (ADR-0061): the rows with a unit are cleared, since a number typed in mm is not one in inches
   * and the page converts nothing; the engine reads every number in the system picked. */
  function switchTo(units: string) {
    if (!UNIT_SYSTEMS.includes(units) || units === unitsOf(formRef.current)) return;
    const { form: next, cleared } = switchUnits(formRef.current, units);
    setForm(next); clearRun();
    add({ role: "user", text: `Units: ${unitWords(units)}` });
    if (cleared.length) {
      add({ role: "assistant", kind: "text", title: `Now stated in ${unitWords(units)}`,
        body: <p>Cleared {cleared.map((key) => labelOf(key, units).replace(/ \(.*\)$/, "")).join(", ")}: give them again in {unitWords(units)}.</p> });
      proceed(next);
    }
  }

  /** Another section asked for (ADR-0124): opened at once with the message carried when the coupon holds nothing of the engineer's,
   * asked once when it does; a wing is not here yet. CAD opens at once on this same part (ADR-0154), which nothing leaves behind, unless
   * a run is going, which the page would stop following. */
  function openSection(target: SectionAsked, text: string) {
    if (!onSwitch) return;
    const carried = saysMore(text) ? text : "";
    const samePart = target === "cad" && formRef.current.test !== TOW_TEST && !isActive(job?.state);
    if (samePart || !hasWork(projectRef.current)) { onSwitch(target, carried); return; }
    setActive(null);
    add({ role: "assistant", kind: "switch", target, carried });
  }

  function startOver() {
    setProposed(null);
    const fresh = { ...blankForm(unitsOf(formRef.current)), date: today(), filled_by: formRef.current.filled_by };
    versions.attribute("you", "Start over");
    carriedRows.current = {};
    setForm(fresh); runner.reset();
    setEntries([]);
    ask(simpleRef.current ? "material" : "test");
  }

  function loadExample() {
    const next = { ...exampleForm(today()), filled_by: formRef.current.filled_by };
    setForm(next); clearRun();
    add({ role: "user", text: "Start from the IM7/8552 example" },
      { role: "assistant", kind: "text", title: "IM7/8552 example loaded",
        body: <p>Unnotched tension, 250 × 25 mm, 56 mm tabs, [45/0/-45/90]s, 1 mm pull. Type a change, e.g. “make it [0/90]2s”.</p> });
    proceed(next);
  }

  async function reopen(name: string) {
    if (!name) return;
    try {
      const values = await couponValues(apiBaseUrl, name);
      const next = { ...formFromValues(values), filled_by: formRef.current.filled_by, date: today() };
      setForm(next); clearRun();
      add({ role: "user", text: `Reopen ${name}` });
      proceed(next);
    } catch (error) {
      add({ role: "assistant", kind: "text", tone: "problem", title: "That coupon could not be opened", body: <p>{error instanceof StudioError ? error.message : "Try again."}</p> });
    }
  }

  async function run() {
    const answerNow = checked;
    if (!apiBaseUrl || !answerNow || answerNow.state !== "ready") return;
    const name = formRef.current.filled_by.trim() || (simpleRef.current ? remembered(RUN_BY_KEY) || "studio" : ""); // the tension screen asks no name
    if (!name) { ask("name"); return; }
    setActive(null);
    add({ role: "user", text: "Run the analysis" });
    try {
      await runner.solve(valuesOf(formRef.current), name, answerNow.checklist.coupon_exists); // the effect below follows the job
    } catch (error) {
      add({ role: "assistant", kind: "text", tone: "problem", title: "The analysis could not start", body: <p>{error instanceof StudioError ? error.message : "Try again."}</p> });
    }
  }

  useEffect(() => {
    // a run started here or on the panels (the tension screen's Run analysis): the conversation follows it, once per job (ADR-0091); an
    // approved plan's run is followed on its card (ADR-0144)
    if (!job || planJobs.current.has(job.job_id)) return;
    if (live.current.entries.some((e) => e.role === "assistant" && e.kind === "job" && e.job === job.job_id)) return;
    setActive(null);
    add({ role: "assistant", kind: "job", job: job.job_id });
  }, [job?.job_id, add]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    // once per job, as soon as its fields are read: the entry follows the fields themselves, not the hook's bookkeeping of first reads
    if (!fields || !job || planJobs.current.has(job.job_id)) return;
    if (live.current.entries.some((e) => e.role === "assistant" && e.kind === "result" && e.job === job.job_id)) return;
    add({ role: "assistant", kind: "result", job: job.job_id });
    void suggestFor(null); // one change to try, under the result (ADR-0152)
  }, [fields, job, add]); // eslint-disable-line react-hooks/exhaustive-deps

  /** One change to try (ADR-0152): the API previews the setup as it stands and the changes its written rules offer for the lowest
   * margin, and the one that raises R the most comes back as a card the engineer applies or ignores, or none with the reason. After a
   * run the card follows the result (and nothing is said when the result gives no margin to improve, or the solver is busy); asked for
   * in words (`asked`), every answer is said. The setup it was worked out for is kept, so it is never applied to a setup changed since. */
  /** One change to try (ADR-0152): asked in words with a result on the page, offered unasked after a run, or, with `given`, asked in the
   * message whose rows the engineer has just applied, on the setup as applied (amendment 1: the API previews the setup itself first). */
  async function suggestFor(asked: string | null, given?: { form: StudioForm; plate: PlateLists }) {
    if (asked !== null) add({ role: "user", text: asked });
    if (!apiBaseUrl) return;
    if (asked !== null && !shown.fields) {
      add({ role: "assistant", kind: "text", title: NO_RESULT_YET.heading, body: <p data-testid="suggestion-none">{NO_RESULT_YET.line}</p> });
      return;
    }
    const requested = asked !== null || given !== undefined; // asked for in words: every answer is said
    const content = given ?? { form: formRef.current, plate: plateRef.current };
    const setup = JSON.stringify(content);
    setSuggesting(true);
    try {
      const answer = await suggestChange(apiBaseUrl, content);
      if (JSON.stringify({ form: formRef.current, plate: plateRef.current }) !== setup) return; // changed while it was worked out: no longer its setup
      if (!requested && answer.state !== "suggested" && answer.state !== "none") return;
      add({ role: "assistant", kind: "suggestion", answer, setup, status: "shown", checked: shown.fields ? answerOf(shown.fields)?.checked ?? null : null });
    } catch (error) {
      if (requested) add({ role: "assistant", kind: "text", tone: "problem", title: "No suggestion right now",
        body: <p>{error instanceof StudioError ? error.message : "Try again in a minute."}</p> });
    } finally {
      setSuggesting(false);
    }
  }

  const setSuggestion = (id: number, status: SuggestionStatus) =>
    setEntries((list) => list.map((e) => (e.id === id && e.role === "assistant" && e.kind === "suggestion" ? { ...e, status } : e)));

  /** The suggested change applied (ADR-0152): its rows set on the model tree, kept as a version by the assistant with the change as why,
   * and the setup checked again, so the engineer runs it to confirm. A setup changed since it was worked out is left as it is. */
  function applySuggestion(id: number) {
    const entry = live.current.entries.find((e) => e.id === id);
    if (!entry || entry.role !== "assistant" || entry.kind !== "suggestion" || entry.status !== "shown" || !entry.answer.suggestion) return;
    if (JSON.stringify({ form: formRef.current, plate: plateRef.current }) !== entry.setup) { setSuggestion(id, "stale"); return; }
    const change = entry.answer.suggestion;
    const rows: StudioForm = Object.fromEntries(change.rows.map((r) => [r.key, r.value]));
    const next = mergeRows(formRef.current, rows);
    versions.attribute("assistant", change.title);
    setForm(next);
    clearRun();
    setSuggestion(id, "applied");
    reveal(Object.keys(rows));
    if (next.test === PLATE_TEST) void check(next);
    else proceed(next);
  }

  /** A message that names no value: the panel on the left that asks for the next thing, and a few phrases that would be read. */
  function redirect(text: string, echoed = false) {
    const step = nextStep(formRef.current, simpleRef.current);
    const id = allTests ? panelOfStep(step) : TAB_OF_STEP[step]; // the full form's step panel, or the model tree's tab (ADR-0111)
    const title = allTests ? panel(panelOfStep(step)).title : tab(TAB_OF_STEP[step]).title;
    const named = toolNamed(text) === "coupon";
    add(...(echoed ? [] : [{ role: "user", text } as NewEntry]), { role: "assistant", kind: "text", title: "Not sure what to change",
      body: <div data-testid="chat-redirect" data-panel={id}>
        <p>{named ? "This workspace sets up and solves test coupons. " : ""}
          {step === "review" ? "Everything is stated: say “check”." : `Next: ${QUESTIONS[step].title.toLowerCase().replace(/\?$/, "")} (${title}).`} Try “[0/90]2s”, “AS4/8552” or “10 kN”.</p>
        <Chips><PanelLink id={id}>Open {title}</PanelLink>{step !== "review" ? <button type="button" onClick={() => ask(step)}>Ask me here</button> : null}</Chips>
      </div> });
  }

  /** A question about a value of the results (ADR-0099), answered from the fields the page shows: the page reads the place and the
   * quantity, looks the rows up and prints them as the probe table does. The question is the page's own reading, or a model's in the
   * same typed form (ADR-0100); either way no number is typed by a model. `from` is the results the question was asked of. */
  function answerQuestion(text: string, question: ResultQuestion, from: { fields: Fields | null; live: boolean } = shown, reader: "patterns" | "model" = "patterns", echoed = false) {
    if (!echoed) add({ role: "user", text });
    if (!from.fields) {
      add({ role: "assistant", kind: "text", title: "No results to read yet",
        body: <p data-testid="chat-value-none">Stresses and strains come from a solved model. {resultsFirst()}</p> });
      return;
    }
    const answer = answerResultQuestion(from.fields, question, picked);
    if (answer.kind === "ask" || answer.kind === "refused") {
      add({ role: "assistant", kind: "text", tone: answer.kind === "refused" ? "problem" : undefined, title: answer.kind === "ask" ? "Which element?" : "Not in this model",
        body: <p data-testid={`chat-value-${answer.kind}`}>{answer.kind === "ask" ? answer.text.replace(/^Which element\? /, "") : answer.text}</p> });
      return;
    }
    thread.current = question;
    about.current = null; // the talk has moved from an element to a value: "it" is no longer the element
    // "is ply 2 above 1000 MPa?" opens with Yes or No, from the one value the answer gives (ADR-0099 amendment 4)
    const column = answer.kind === "extremes" ? answer.blocks[0]?.column : answer.columns[0];
    const verdict = column ? thresholdVerdict(text, answer, resultUnit(from.fields, column), printed) : null;
    if (answer.kind === "extremes") add({ role: "assistant", kind: "extremes", answer, from: from.fields, preview: from.live, reader, verdict });
    else add({ role: "assistant", kind: "values", answer, from: from.fields, preview: from.live, verdict });
    showPlace(placeOf(answer));
  }

  /** The reaction, the largest displacement or the modulus of the result (ADR-0099 amendment 4), as the result card prints it. */
  /** Under a value read from the fields of an imported model followed to failure: that they are its first solve, with the pull's
   * largest force beside it (ADR-0105 amendment 2). Null for every other result. */
  function firstSolveOf(from: Fields | null): string | null {
    const model = imported.model;
    if (!from || !model?.pull || !sameResults(model.fields, from)) return null;
    const words = progressiveWords(model.pull, model.pull.shown_in);
    return words ? firstSolveNote(words) : null;
  }

  function answerSummary(text: string, quantity: SummaryQuantity, from: Fields) {
    const said = summaryAnswer(from, quantity, printed);
    const first = firstSolveOf(from);
    add({ role: "user", text }, { role: "assistant", kind: "text", from: from, title: said.title, body: (
      <div data-testid="chat-summary" data-quantity={quantity}>
        {said.lines.map((line, i) => <p key={line} className={i ? "chat-note" : undefined}>{line}</p>)}
        {first ? <p className="chat-note" data-testid="chat-first-solve">{first}</p> : null}
      </div>
    ) });
  }

  /** How far the result on the page can be trusted (ADR-0099 amendment 6): what its run's study of the mesh settled, value by value, and
   * what the model itself leaves out, from the facts the result holds; a preview says it is one mesh. No model reads it. */
  function answerTrust(text: string, from: Fields | null) {
    if (!from) {
      add({ role: "user", text }, { role: "assistant", kind: "text", title: NO_RESULT_TRUST.title, body: <p data-testid="chat-trust-none">{NO_RESULT_TRUST.line}</p> });
      return;
    }
    const result = shown.past ? past.job?.result ?? null : shown.imported || shown.live ? null : job?.result ?? null;
    const meshLine = readQa({ result }, from).checks.find((c) => c.id === "mesh") ?? null;
    const said = trustAnswer(trustOf(from, result, shown.live, meshLine, printed), printed, text);
    add({ role: "user", text }, { role: "assistant", kind: "text", from: from, title: said.title, body: (
      <div data-testid="chat-trust">
        {said.lines.map((line, i) => <p key={`${i}-${line}`} className="chat-note">{line}</p>)}
      </div>
    ) });
  }

  /** What an element is, or where one sits (ADR-0099 amendment 3): said from the fields, in place of a question back about quantities.
   * "It" is the element last spoken of, else the one clicked; with neither, what elements are in general. */
  function answerElement(text: string, asked: number | "picked" | "last" | null, from: Fields) {
    const which = asked === "last" ? about.current : asked;
    const answer = describeElement(from, which, picked);
    add({ role: "user", text });
    if (answer.kind === "refused") {
      add({ role: "assistant", kind: "text", tone: "problem", title: "Not in this model", body: <p data-testid="chat-value-refused">{answer.text}</p> });
      return;
    }
    if (answer.element !== null && answer.label) {
      about.current = Number(answer.label.split(".").pop());
      showPlace({ element: answer.element, ply: null, face: null });
    }
    add({ role: "assistant", kind: "element", answer, from });
  }

  /** A loose question, read by the model into the same typed question (ADR-0100) while results are on the page and the setup's own
   * patterns read nothing in it. True when the message was answered here; false when it asks nothing of the results, so the setup's
   * reading goes on. The model is shown the offer alone, never a result. */
  async function readQuestionWithModel(text: string): Promise<boolean> {
    const from = shown;
    if (!from.fields || !modelAsksResults(text, formRef.current, true, solvedNow())) return false;
    let reading;
    try { reading = await readResultRequest(apiBaseUrl, resultOffer(from.fields, text, picked)); }
    catch { return false; } // no answer: the setup's reading says so once, as it does today
    // a way of failing the page's own readers missed is looked for again where the model reads a question of failure
    const way = reading.request?.kind === "failure" ? wayAsked(text, { of: "plies", modes: from.fields.element?.modes ?? [] }, true) : null;
    if (way) { answerWay(text, way, null, from.fields, true); return true; }
    if (reading.request?.kind === "failure") { answerFailure(text, from, "model", true); return true; }
    if (reading.request?.kind === "place") { await answerPlace(reading.request); return true; }
    const question = reading.request ? questionFrom(reading.request) : null;
    if (question) { answerQuestion(text, question, from, "model", true); return true; }
    const back = customerText(reading.question); // the product's own words (ADR-0091), or nothing
    if (!back) return false;
    add({ role: "assistant", kind: "text", title: "One question", body: <p data-testid="chat-value-question">{back}</p> });
    return true;
  }

  /** A value at a place named in words (ADR-0181 amendment 1): the model read the place, and the API's reader answers it from the stored
   * result of the run shown, the fea package's own, so nothing is computed here. An imported model has no run to read; a preview waits for
   * its run. */
  async function answerPlace(request: ResultRequest) {
    const run = shown.past ? past.job?.job_id ?? null : shown.imported || shown.live ? null : job?.job_id ?? null;
    const solved = shown.fields; // the result the question was asked of, whatever the page shows when the answer comes
    if (!run || !request.place || !request.quantity) {
      add({ role: "assistant", kind: "text", title: "No run to read at that place", body: <p data-testid="chat-place-none">{shown.imported
        ? "A value at a place is read from a run's stored result, and an imported model has none here. Ask for an element's values instead."
        : "A value at a place is read from a finished run's stored result. Let the run end, then ask again."}</p> });
      return;
    }
    let said: PlaceShown;
    try { said = placeShown(await readPlace(apiBaseUrl, run, request.place, request.quantity)); }
    catch (error) {
      add({ role: "assistant", kind: "text", tone: "problem", title: "Not read right now",
        body: <p data-testid="chat-place-failed">{customerText(error instanceof StudioError ? error.message : null) ?? "The value at that place could not be read right now. Try again in a moment."}</p> });
      return;
    }
    if (said.kind === "refused") {
      add({ role: "assistant", kind: "text", tone: "problem", title: said.heading, body: <p data-testid="chat-place-refused">{said.text}</p> });
      return;
    }
    add({ role: "assistant", kind: "text", from: solved, title: said.heading, body: (
      <div data-testid="chat-place" data-quantity={request.quantity}>
        <p className="chat-note" data-testid="chat-place-basis">{said.basis}</p>
        {said.rows.length ? (
          <div className="studio-table-scroll">
            <table className="studio-table studio-table-compact" data-testid="chat-place-table">
              <thead><tr><th scope="col">Where</th><th scope="col">Value</th></tr></thead>
              <tbody>{said.rows.map((r, i) => <tr key={i}><td className="studio-text-cell">{r.place}</td><td>{r.value}</td></tr>)}</tbody>
            </table>
          </div>
        ) : null}
        {said.details.length ? <details className="chat-details"><summary>Details</summary>
          {said.details.map((line) => <p key={line} className="chat-note">{line}</p>)}</details> : null}
      </div>
    ) });
  }

  /** A value at a place asked in words while results are on the page (ADR-0181 amendment 1): the model reads it first; what it does not
   * read as a question of the results is read by the page's own patterns, as before. */
  async function askPlace(text: string) {
    add({ role: "user", text });
    setReading(true);
    try { if (await readQuestionWithModel(text)) return; } catch { /* the patterns read it below */ } finally { setReading(false); }
    const question = readResultQuestion(text);
    if (question) answerQuestion(text, question, shown, "patterns", true);
    else unread(text, true);
  }

  /** A question of failure (ADR-0099 amendment 1): which ply fails first, whether the coupon fails, at what loading. The answer is the
   * package's own (ADR-0085), in the gauge section where the coupon has one; the page's patterns or a model read only that it was asked. */
  function answerFailure(text: string, from: { fields: Fields | null; live: boolean } = shown, reader: "patterns" | "model" = "patterns", echoed = false) {
    if (!echoed) add({ role: "user", text });
    const found = from.fields ? failureAnswer(from.fields, text) : null;
    if (!from.fields || !found) {
      const none = from.fields ? noFailureLine(from.fields) : null;
      add({ role: "assistant", kind: "text", title: none ? "Failure not worked out" : "No answer to read yet",
        body: <p data-testid="chat-failure-none">{none ?? (!from.fields ? `Which ply fails first comes from a solved model. ${resultsFirst()}`
          : "This result carries no first-ply failure. Run the analysis again, then ask.")}</p> });
      return;
    }
    add({ role: "assistant", kind: "failure", found, from: from.fields, preview: from.live, reader, confirmed: confirmsFailure(text, found, printed), asked: text, before: saidBefore(live.current.entries, text) });
    showPlace(failurePlace(found.row));
  }

  /** A question that names a way of failing the result does not check (ADR-0099 amendment 24): not checked, neither a yes nor a no, then what
   * was. Of a pull followed to failure the page says no verdict beside it: its fields are its first solve alone. */
  function answerWay(text: string, way: { ways: readonly Way[]; rest: string }, other: OtherCase | null, from: Fields | null = shown.fields, echoed = false) {
    const said = wayAnswer(way.rest, way.ways, from && failureAnswer(from, text), printed, saidBefore(live.current.entries, text), other ? otherCaseLines(other, shown.readOnly).lines[0] : firstSolveOf(from));
    if (!echoed) add({ role: "user", text });
    add({ role: "assistant", kind: "text", from, title: said.title, body: (
      <div data-testid="chat-way">{said.lines.map((line, i) => <p key={line} className={i ? "chat-note" : undefined}>{line}</p>)}</div>
    ) });
  }

  /** A question about the results that nothing here read: what can be asked, in place of a guess at the setup. */
  /** "show all the rows": the full form opens its names and codes under Advanced; the tension screen has every row in its model tree and
   * opens it at the top (ADR-0090 amendment 2). Either way the chat says where, so the message is never left without an answer. */
  function showAllRows(text: string) {
    const advanced = !simpleRef.current;
    add({ role: "user", text }, { role: "assistant", kind: "text", title: "All inputs", body: <p data-testid="chat-all-rows">{advanced
      ? "Every row is in the steps on the left; the names and codes are under Advanced, now open."
      : "Every row is in the model tree on the left: open a step, such as Geometry or Mesh, to see or change its rows. The rows chosen for you say why."}</p> });
    openPanel(advanced ? "advanced" : "test"); // asked for by words, so the model is shown
  }

  function unread(text: string, echoed = false) {
    const words = unreadWords(!!shown.fields); // with no results, what can be asked of the setup (ADR-0121 amendment 2)
    add(...(echoed ? [] : [{ role: "user", text } as NewEntry]), { role: "assistant", kind: "text", title: words.title,
      body: <p data-testid="chat-value-unread">{words.text}</p> });
  }

  /** Who the assistant is, the setup's units, whether inches or a material of one's own are offered, which layup, what a coupon needs,
   * whether von Mises suits a ply (ADR-0121 amendment 2): fixed words, and nothing changes. Another unit system named comes with its switch. */
  /** A question of an imported model followed to failure (ADR-0105 amendment 2): the largest force and the first ply failure, or the
   * stiffness or the order asked for, in the pull's own numbers, with what stands against the largest force and what the law leaves out. */
  function answerPull(text: string) {
    const pull = imported.model?.pull ?? null;
    const words = pull ? progressiveWords(pull, pull.shown_in) : null;
    if (!pull || !words) return;
    const said = importedPullAnswer(words, text);
    add({ role: "user", text }, { role: "assistant", kind: "text", from: shown.fields, pulled: true, title: said.title, body: (
      <div data-testid="chat-pull" data-settled={words.settled}>
        {said.lines.map((line, i) => <p key={line} className={i ? "chat-note" : undefined}>{line}</p>)}
        <p className="chat-note">{said.note}</p>
      </div>
    ) });
  }

  function answerAbout(text: string, topic: AboutTopic) {
    const said = aboutAnswer(topic, text, { form: formRef.current, results: !!shown.fields, readOnly: shown.readOnly, inUse: valuesInUse(checked?.checklist ?? null) });
    const named = topic === "units-other" ? unitsNamed(text) : null;
    // the Geometry step opens, where the file is read (ADR-0147), unless the answer is that nothing of the kind is read or kept
    if (topic === "step-in" && cadAnswerPoints(cadAnswerKind(text))) reveal(["length"]);
    add({ role: "user", text }, { role: "assistant", kind: "text", title: said.title, body: (
      <div data-testid="chat-about" data-topic={topic}>
        {said.lines.map((line) => <p key={line}>{line}</p>)}
        {named && named !== unitsOf(formRef.current) ? <Chips><button type="button" onClick={() => switchTo(named)}>Switch to {unitWords(named)}</button></Chips> : null}
      </div>
    ) });
  }

  /** What the result shown was solved with, from the result alone: the setup may have been changed since (ADR-0099 amendment 25). */
  const solvedNow = () => { const held = solvedCase(shown.fields); return held && { ...held, notRun: unrun, refused }; };

  /** A question asked of another case than the one solved (ADR-0099 amendment 18): what the result is for, and the change to say; nothing changes. */
  function answerOtherCase(text: string, other: OtherCase) {
    const said = otherCaseLines(other, shown.readOnly);
    add({ role: "user", text }, { role: "assistant", kind: "text", title: said.title,
      body: <div data-testid="chat-other-case">{said.lines.map((line) => <p key={line}>{line}</p>)}</div> });
  }

  /** The Analysis step's switch by talking (ADR-0142): "turn on nonlinear geometry" sets it at once, as ticking it does, the step's tab
   * is opened and the setup checked again, so a mesh too fine to follow is said under the switch; a question of it ("is it on?", "do I
   * need it?") is answered from the setup and the result on the page, and changes nothing. */
  function answerFollowed(text: string, ask: FollowedAsk) {
    const said = followedAnswer(ask, formRef.current, shown.fields ?? null, printed, text);
    add({ role: "user", text }, { role: "assistant", kind: "text", tone: said.problem ? "problem" : undefined, title: said.title, body: (
      <div data-testid="chat-followed" data-ask={ask}>{said.lines.map((line) => <p key={line}>{line}</p>)}</div>
    ) });
    if (said.set === null) return;
    const next: StudioForm = { ...formRef.current, ...followedRow(said.set) };
    versions.attribute("assistant", text);
    setForm(next);
    clearRun();
    revealTab("step");
    void check(next, plateRef.current);
  }

  /** The model as a file for the engineer's own program (ADR-0129): the menu's own downloads as buttons, in fixed words. The file is
   * written from the rows as they stand when a button is pressed; nothing changes. */
  function answerModelFile(text: string, program: ModelProgram | null) {
    const said = modelFileAnswer(program, { ansys: ansysModel, readOnly: shown.readOnly });
    add({ role: "user", text }, { role: "assistant", kind: "text", title: said.title, body: (
      <div data-testid="chat-model-file" data-offers={said.offers.join(" ")}>
        {said.lines.map((line) => <p key={line}>{line}</p>)}
        <ModelFileButtons offers={said.offers} />
      </div>
    ) });
  }

  /** A question of why, answered in words (ADR-0102): the API puts the shown result's fact sheet beside the sections of our theory pages
   * the question finds, and keeps a model's answer only when every number in it is the results' or the question's. No row changes. */
  async function answerWhy(text: string, facts: Record<string, unknown>, preview: boolean | string) {
    const solved = shown.fields!;
    add({ role: "user", text });
    setReading(true);
    let answer: ResultAnswer | null = null;
    try { answer = await answerResult(apiBaseUrl, text, facts); } catch { /* said below */ } finally { setReading(false); }
    if (answer) add({ role: "assistant", kind: "why", answer, from: solved, preview, place: readAt(facts), older: olderNote(facts) });
    else add({ role: "assistant", kind: "text", title: "No answer right now", body: <p data-testid="chat-why-failed">That question could not be answered right now. Try again in a moment.</p> });
  }

  /** What something is or means, asked with no result on the page (ADR-0121 amendment 5): answered in words from our theory pages by
   * the reader FEA's own assistant asks before a setup (ADR-0124), the first sentence as the heading and the sections folded under
   * Details, as an answer of why is shown (ADR-0102 amendment 1). Nothing in the setup changes. */
  async function answerMeaning(text: string) {
    add({ role: "user", text });
    setReading(true);
    let answer: GeneralAnswer | null = null;
    try { answer = await answerGeneral(apiBaseUrl, text, []); } catch { /* said below */ } finally { setReading(false); }
    if (!answer) {
      add({ role: "assistant", kind: "text", title: "No answer right now", body: <p data-testid="chat-general-failed">That question could not be answered right now. Try again in a moment.</p> });
      return;
    }
    const { prose, sources } = generalLines(answer); // in the product's own words (ADR-0091)
    const covered = answer.covered && sources.length > 0;
    const { heading, more } = prose.length ? headed(prose, "Answered in words") : { heading: "Not in our theory pages yet", more: [] };
    add({ role: "assistant", kind: "text", title: heading, body: (
      <div data-testid="chat-general" data-covered={covered}>
        {more.map((line, i) => <p key={i} data-testid="chat-general-sentence">{line}</p>)}
        {!prose.length ? <p>Ask about the setup instead, for example “is it ready to run?”.</p> : covered ? <p className="chat-note">From our theory pages.</p> : null}
        {covered ? <details><summary>Details</summary><p data-testid="chat-general-sources">Our theory pages: {answer.sources.map((s, i) => <span key={s.id}>{i ? "; " : ""}<SourceName source={s} /></span>)}.</p></details> : null}
      </div>
    ) });
  }

  /** The working behind the answer (ADR-0103), when the engineer asks for it: the package's own steps for the criterion named, else the
   * earliest. No model reads the request and nothing is computed here. */
  function showWorking(text: string) {
    const from = shown;
    add({ role: "user", text });
    const found = workingFor(from.fields, text);
    if (!from.fields || !found) {
      add({ role: "assistant", kind: "text", title: "No working to show yet",
        body: <p data-testid="chat-working-none">{!from.fields ? `The working is written with a solved model. ${resultsFirst()}`
          : "This result carries no working. Run the analysis again, then ask."}</p> });
      return;
    }
    if (found.kind === "not-worked") {
      add({ role: "assistant", kind: "text", title: "No working for that criterion yet",
        body: <p data-testid="chat-working-none">The working of {found.name} is not written yet. Ask for {found.others.join(" or ")}.</p> });
      return;
    }
    add({ role: "assistant", kind: "working", found, from: from.fields, preview: from.live });
  }

  /** What the model on the page holds: an imported model's, or the checked setup's. A past run is shown without one (ADR-0109). */
  function appliedNow() {
    const preview = shown.imported ? imported.model?.preview ?? null : shown.past ? null : checked?.preview ?? null;
    return preview ? appliedOf(preview) : null;
  }

  /** A question of what an Abaqus word means, answered from the glossary (ADR-0110): the word as the heading, what it is in one line, what
   * Anisotropy does with it in a second. "What are the boundary conditions?" lists this model's own. */
  function answerTerm(text: string, asked: TermQuestion) {
    if (asked.ofModel) { answerApplied(text, asked.term, null); return; }
    const lines = termLines(asked);
    add({ role: "user", text }, { role: "assistant", kind: "text", title: lines.title, body: (
      <div data-testid="chat-term" data-term={asked.term.id}>
        <p><strong>{lines.means}</strong></p>
        <p className="chat-note">{lines.here}</p>
      </div>
    ) });
  }

  /** This model's boundary conditions or loads, one line each as the list under the model says them (ADR-0110). `title` replaces the
   * heading when the message asked to add one where the setup fixes them. */
  function answerApplied(text: string, term: FeaTerm, title: string | null) {
    const applied = appliedNow();
    const loads = term.id === "load" || ["concentrated-force", "pressure", "shell-edge-load"].includes(term.id);
    const both = title !== null; // a request to add one is answered with everything the setup holds
    const lines = applied ? [...(!loads || both ? applied.conditions.map((c) => c.words) : []), ...(loads || both ? applied.loads.map((l) => l.words) : [])] : [];
    const onPlate = formRef.current.test === PLATE_TEST && !shown.readOnly;
    const note = shown.imported ? "They are the file’s own, so nothing is changed by talking."
      : shown.past ? "A past run is shown without them. Choose “Use these inputs” to see them."
      : onPlate ? "Add one by naming a region, for example “fix the left edge” or “10 kN tension on the right edge”."
      : <>{applied ? "The test sets these, as the test machine does." : "The test sets them: they are drawn on the model and listed under it once the setup is checked."} <OwnConditions /></>;
    add({ role: "user", text }, { role: "assistant", kind: "text", title: title ?? (loads ? "Loads" : "Boundary conditions"), body: (
      <div data-testid="chat-applied" data-term={term.id}>
        {lines.length ? <ul className="chat-understood">{lines.map((line) => <li key={line}>{line}</li>)}</ul> : null}
        <p className="chat-note">{note}{lines.length ? " Each is drawn on the model and listed under it." : ""}</p>
      </div>
    ) });
  }

  /** A request to add something the setup does not take from a message (ADR-0110): a coupon's boundary conditions and loads are its test's,
   * a model comes partitioned, there is one step and no interaction. Said once; no row changes. */
  function answerSetup(text: string, term: FeaTerm) {
    if (isConditionOrLoad(term)) {
      const onPlate = formRef.current.test === PLATE_TEST;
      if (onPlate) { // a plate with no model to read the message: its panel takes them
        add({ role: "user", text }, { role: "assistant", kind: "text", title: allTests ? "Add it under Boundary conditions and loads" : "Add it on the model tree", body: (
          <div data-testid="chat-setup" data-term={term.id}><p>Pick the region and the directions it holds, or the force or pressure on it. Each is drawn on the model as you add it.</p>
            <Chips>{allTests ? <PanelLink id="loads">Open Boundary conditions and loads</PanelLink>
              : <><PanelLink id="conditions">Open Boundary conditions</PanelLink><PanelLink id="loads">Open Loads</PanelLink></>}</Chips></div>
        ) });
        return;
      }
      answerApplied(text, term, "Set by the test");
      return;
    }
    const regions = formRef.current.test === PLATE_TEST ? plateOffer(formRef.current, plateRef.current, []).regions.map((r) => r.name) : [];
    const said = term.id === "partition" && regions.length
      ? { title: "Already partitioned", body: `The plate comes split into its regions: ${regions.join(", ")}. Name one or click it on the model.` }
      : term.id === "partition" ? { title: "Already partitioned", body: term.here }
      : term.id === "step" ? { title: "One static step", body: term.here }
      : { title: "Not offered yet", body: term.here };
    add({ role: "user", text }, { role: "assistant", kind: "text", title: said.title, body: <p data-testid="chat-setup" data-term={term.id}>{said.body}</p> });
  }

  /** `usual` when the planner is not to read it: it said it has none here, or the engineer asked for the message to be read as before. */
  function send(value = input, usual = false) {
    const text = typedMessage(value);
    if (!text) return;
    setInput("");
    if (changing) { void changeFor(text, changing); return; }
    lastSaid.current = text;
    const current = entries.find((e) => e.id === active);
    const asked = planAsking.current; // a plan's question back is answered by this message, or by none
    planAsking.current = null;
    const answering = proposalAsked.current; // and so is a card's question
    proposalAsked.current = null;
    const ply = !shown.readOnly && plyAsked.current && entries.at(-1)?.id === plyAsked.current.id ? plyAsked.current : null;
    plyAsked.current = null;
    const strengths = ply && strengthsAnswer(text);
    if (ply && strengths) { settlePly(text, ply, strengths); return; }
    // who answers is the page's fixed order (ADR-0121), in one place the question banks try (lib/chat-route.ts)
    const routed = routeMessage(text, {
      before: saidBefore(entries, text),
      form: formRef.current, readOnly: shown.readOnly, pull: pullState(shown.imported ? imported.model?.pull ?? null : null), results: !!shown.fields, solved: solvedNow(), ways: shown.fields?.element?.modes ?? [], facts: !!factsOf(shown.explanation), api: !!apiBaseUrl,
      modelReads: !!modelRef.current?.proposes, onPlate: onPlateNow, ready: checked?.state === "ready", about: about.current, thread: thread.current, sections: !!onSwitch,
      plates: allTests || plates, plate: plateRef.current, here: here().map((r) => r.name),
      step: current && current.role === "assistant" && current.kind === "ask" ? current.step : null,
      // a sentence of a change and a run is planned by the API on a project it keeps, once the project holds a setup (ADR-0144); a blank
      // one is planned only for a problem stated whole that asks for a run or an answer (`blank`, ADR-0144 amendment 10)
      kept: !usual && !plannerOff.current && isUuid(projectRef.current.id) && hasWork(projectRef.current, carriedRows.current), planAsks: asked !== null,
      blank: !usual && !plannerOff.current && isUuid(projectRef.current.id) && !hasWork(projectRef.current, carriedRows.current),
    });
    switch (routed.route) {
      case "start-over": add({ role: "user", text }); startOver(); return;
      case "model-file": answerModelFile(text, routed.program); return;
      case "term": answerTerm(text, routed.term); return;
      case "about": answerAbout(text, routed.topic); return;
      case "pull": answerPull(text); return;
      case "followed": answerFollowed(text, routed.ask); return;
      // a reply to the plan's question is planned again with the sentence it answers
      case "plan":
        // a blank coupon takes the test the statement names first, since the planner sets no test (ADR-0144 amendment 11)
        if (routed.test) setForm(withTest(formRef.current, routed.test).form);
        plyAsked.current = ply; // with no planner here the message is read as usual, still beside the ply it speaks of
        void planFor(text, routed.reply && asked ? `${asked.replace(/[.\s]+$/, "")}. ${text}` : ply ? `${ply.said.replace(/[.\s]+$/, "")}. ${text}` : text);
        if (routed.test) add({ role: "assistant", kind: "text", stage: false, title: `Test: ${TEST_CHOICES.find((c) => c.test === routed.test)?.title ?? routed.test}`,
          body: <p data-testid="chat-stated-test">Set from your message, so the plan below can take its rows.</p> });
        return;
      case "trust": answerTrust(text, shown.fields); return;
      case "other-case": answerOtherCase(text, routed.other); return;
      case "way": answerWay(text, routed, routed.other); return;
      case "working": showWorking(text); return;
      case "why": void answerWhy(text, factsOf(shown.explanation)!, shown.live && previewSentence(shown.fields)); return;
      case "suggest": void suggestFor(text); return;
      case "place": void askPlace(text); return;
      case "why-none":
        add({ role: "user", text }, { role: "assistant", kind: "text", title: "No results to answer from yet",
          body: <p data-testid="chat-why-none">{shown.fields ? "This result cannot be explained in words. Run the analysis again, then ask."
            : `A question of why is answered from a solved model. ${resultsFirst()}`}</p> });
        return;
      case "summary": answerSummary(text, routed.quantity, shown.fields!); return;
      case "value": case "follow-up": answerQuestion(text, routed.question); return;
      case "failure": answerFailure(text); return;
      case "element": answerElement(text, routed.element, shown.fields!); return;
      case "read-only": void readOfImported(text); return;
      case "ready": add({ role: "user", text }); void check(formRef.current, undefined, true, routed.unused); return;
      case "plate-edit": void editPlateBy(text); return;
      case "setup-fixed": answerSetup(text, routed.term); return;
      case "run":
        if (ply) { add({ role: "user", text }); askOfPly(ply); return; } // the ply asked about is not the one a run would take
        void run(); return;
      case "check": add({ role: "user", text }); void check(formRef.current, undefined, false, routed.unused); return;
      case "full-form": showAllRows(text); return;
      case "section": add({ role: "user", text }); openSection(routed.target, text); return; // at once when the coupon holds no work, else one tap (ADR-0124)
      case "name": answer(text, { filled_by: text }); return;
      case "general": void answerMeaning(text); return;
      case "model": void readWithModel(text, answering, ply); return;
      case "unread": unread(text); return;
      case "patterns": if (routed.reads) add({ role: "user", text }); readWithPatterns(routed.reads ?? text, !!routed.reads); return;
    }
  }

  /** A message while an imported model (ADR-0105) or a past run (ADR-0109) has the stage that the page's own patterns read no question
   * in: a model may still read it as a question of the results (ADR-0100). Anything else is answered once: what is shown is read as it
   * stands, so nothing is changed by talking, and the coupon's rows behind it are left alone. */
  async function readOfImported(text: string) {
    add({ role: "user", text });
    if (modelRef.current?.proposes && apiBaseUrl && shown.fields) {
      setReading(true);
      try { if (await readQuestionWithModel(text)) return; } catch { /* said below */ } finally { setReading(false); }
    }
    if (shown.fields && ASKING.test(text)) { unread(text, true); return; }
    if (shown.past) {
      add({ role: "assistant", kind: "text", title: "A past run is shown as it was solved",
        body: <p data-testid="chat-past-read-only">Nothing is changed by talking here. Ask about its results, or choose “Use these inputs” to change them and run again.</p> });
      return;
    }
    add({ role: "assistant", kind: "text", title: "An imported model is read as it stands",
      body: <p data-testid="chat-import-read-only">Its boundary conditions, loads and mesh are the file’s, so nothing is changed by talking yet. Ask about its results, or go back to the coupon to set one up.</p> });
  }

  /** The model reads the message into the rows on offer (ADR-0088); what the source guard keeps waits in a card for the engineer's tick.
   * With nothing kept, or no answer, the page's own patterns read it, as they do with no model. */
  async function readWithModel(text: string, answering: string | null = null, ply: PlyAsked | null = null) {
    add({ role: "user", text });
    setReading(true);
    let answer: ProposalAnswer | null = null;
    let failed: string | null = null;
    try { if (await readQuestionWithModel(text)) { setReading(false); return; } } catch { /* the setup's reading goes on */ }
    // a plate also offers its regions and the place clicked, so "hold this edge" and "10 kN in tension here" can be read (ADR-0101)
    const onPlate = plateHere() ? { plate: plateOffer(formRef.current, plateRef.current, here().map((r) => r.name)) } : {};
    try {
      answer = await proposeRows(apiBaseUrl, { product: "coupon", message: text, conditions: [], ...couponOffer(formRef.current, offersAll(), allTests || platesRef.current),
        ...onPlate, ...(answering ? { asked: answering } : {}) });
    }
    catch (error) { failed = error instanceof StudioError ? error.message : "the model did not answer"; }
    finally { setReading(false); }
    if (answer && (answer.proposals.length || answer.question || answer.supports.length || answer.loads.length)) {
      // the new ply's strengths come with the ply they are for, and those of the ply before that are not among them are left blank
      const read = answer, whole = ply !== null && read.proposals.some((p) => isStrength(p.key));
      if (ply && whole) answer = { ...read, proposals: [...ply.proposals.filter((p) => !read.proposals.some((q) => q.key === p.key)), ...read.proposals] };
      const would = runnable(couponRowsFrom(answer.proposals).rows, whole ? "gone" : null);
      add({ role: "assistant", kind: "proposal", answer, suggest: asksSuggestion(text), asked: askedOfResult(text), said: text, stopped: would.stopped, ...(whole ? { gone: would.blank } : {}) });
      proposalAsked.current = answer.question;
      if (would.held && !answer.question) askOfPly({ rows: would.held.rows, said: text, proposals: answer.proposals });
      // a plate's proposed boundary conditions and loads are drawn dashed on the model until they are applied (ADR-0110)
      setProposed(answer.supports.length || answer.loads.length ? { supports: answer.supports, loads: answer.loads } : null);
      return;
    }
    const reason = failed ?? answer?.reason;
    if (reason) { // a model that does not answer is not asked again this session: each message would wait for it and fail the same way
      modelRef.current = null;
      setModel(null);
      if (reason === DAILY_LIMIT_REASON) // the day's cap on calls to the model (ADR-0139)
        add({ role: "assistant", kind: "text", title: "Reading simple phrases until tomorrow",
          body: <p className="chat-note" data-testid="chat-daily-limit">Today&rsquo;s free-text readings are used, so short phrases like the examples are read until midnight UTC.</p> });
      else add({ role: "assistant", kind: "text", title: "Reading simple phrases only",
        body: <p className="chat-note">Free-text reading is unavailable right now, so short phrases like the examples are read from here on. Reload to try again.</p> });
    }
    const parts = answer?.unread ?? [];
    // what the model read and the guard refused is said, each with why, before the page's own patterns read the message (ADR-0101
    // amendment 6): a support the words placed where the guard could not follow is not dropped in silence
    if (answer?.dropped.length) notApplied(answer.dropped);
    // a load of the plate it refused is asked about there: the patterns would read it again as a plain force (ADR-0101 amendment 20)
    if (plateHere() && answer?.dropped.some((d) => isPlateLoad(d.key))) { if (parts.length) notUsed(parts); return; }
    if (asksUnread(text, !!shown.fields)) unread(text, true); // a question nothing read is not a row of the setup (ADR-0121 amendment 2)
    else readWithPatterns(text, true, parts.length ? () => notUsed(parts) : undefined);
  }

  /** A message that made the coupon a plate, read again on the plate (ADR-0088 amendment 9): its supports and loads have edges and a face
   * to go on now, which the coupon did not offer. Rows the plate already holds as the message writes them are left off the card, and what
   * was read and not kept is said, never dropped in silence. */
  async function readOnPlate(text: string) {
    if (!modelRef.current?.proposes || !apiBaseUrl || !plateHere()) return;
    add({ role: "assistant", kind: "text", title: "Now a plate",
      body: <p className="chat-note" data-testid="chat-plate-reread">Reading your message again for the edges it holds and the loads on it.</p> });
    setReading(true);
    let answer: ProposalAnswer | null = null;
    try {
      answer = await proposeRows(apiBaseUrl, { product: "coupon", message: text, conditions: [], ...couponOffer(formRef.current, offersAll(), true),
        plate: plateOffer(formRef.current, plateRef.current, []) });
    } catch { /* the engineer can still say them */ } finally { setReading(false); }
    if (!answer) return;
    const fresh: ProposalAnswer = { ...answer, proposals: answer.proposals.filter((p) => !alreadySet(formRef.current, p)) };
    if (fresh.proposals.length || fresh.question || fresh.supports.length || fresh.loads.length) {
      const would = runnable(couponRowsFrom(fresh.proposals).rows);
      add({ role: "assistant", kind: "proposal", answer: fresh, said: text, stopped: would.stopped });
      proposalAsked.current = fresh.question;
      if (would.held && !fresh.question) askOfPly({ rows: would.held.rows, said: text, proposals: fresh.proposals });
      setProposed(fresh.supports.length || fresh.loads.length ? { supports: fresh.supports, loads: fresh.loads } : null);
      return;
    }
    if (fresh.dropped.length) notApplied(fresh.dropped);
    if (fresh.unread.length) notUsed(fresh.unread);
  }

  /** The setup the rows of a message make: a new test clears a standard it is not under (ADR-0072); a plate is made as the tree's Plate
   * makes it (ADR-0088 amendment 9). */
  function madeWith(rows: StudioForm): StudioForm {
    const { test: made, ...rest } = rows;
    return !Object.keys(rows).length ? formRef.current
      : made === PLATE_TEST && formRef.current.test !== PLATE_TEST ? mergeRows(asPlate(formRef.current), rest) : mergeRows(formRef.current, rows);
  }
  /** The rows of a message that a run would take, and the rest with why (ADR-0144 amendment 44). */
  const runnable = (rows: StudioForm, strengths: "kept" | "gone" | null = null) => rowsThatRun(formRef.current, rows, plateRef.current, !simpleRef.current, madeWith, strengths);

  /** Asks what the strengths of an own ply are now that a message makes it another, and holds its rows until then (ADR-0144 amendment
   * 45). False, with nothing asked, where the setup as it stands holds none of another ply. */
  function askOfPly(of: Omit<PlyAsked, "id" | "question">): boolean {
    const { held } = runnable(of.rows);
    plyAsked.current = null;
    if (!held) return false;
    setActive(null);
    const [entry] = add({ role: "assistant", kind: "text", title: "The new ply's strengths", body: <p data-testid="chat-ply-strengths">{held.question}</p> });
    proposalAsked.current = held.question.slice(0, 400); // the API takes no longer one
    // held, not set: until it is settled an answer read from the result is not for it (ADR-0144 amendment 44)
    setPlyWaits(statedUnset(Object.keys(held.rows).map((key) => ({ key, reason: "it waits for the new ply's strengths" })), {}, formRef.current));
    plyAsked.current = { ...of, id: entry.id, question: held.question, proposals: of.proposals.filter((p) => rowsOf(p.key).some((key) => key in held.rows)) };
    return true;
  }

  /** The held ply set as the engineer answered: its strengths kept as they were, or left blank. A setup changed since the question, so that
   * it would read otherwise, is asked about again. */
  function settlePly(text: string, ply: PlyAsked, strengths: "kept" | "gone") {
    add({ role: "user", text });
    const now = runnable(ply.rows).held;
    if (now && now.question !== ply.question) { askOfPly(ply); return; }
    const { rows, stopped, blank } = runnable(ply.rows, strengths), before = formRef.current;
    if (stopped.length) notApplied(stopped);
    if (!Object.keys(rows).length) return;
    const next = madeWith(rows), kept = strengths === "kept" ? strengthsLeft(before, next, Object.keys(rows)) : [];
    add({ role: "assistant", kind: "text", title: "Got it", body: <div data-testid="chat-ply-settled">
      <ul className="chat-understood">{changesBetween({ form: before, plate: plateRef.current }, { form: next, plate: plateRef.current }).map((u) => <li key={u}><Check size={13} /> {u}</li>)}</ul>
      {kept.length ? <p className="chat-note">{strengthNames(kept)} kept, as you said {kept.length > 1 ? "they still hold" : "it still holds"}.</p> : null}
      {blank.length ? <p className="chat-note">{leftBlank(blank)}</p> : null}</div> });
    versions.attribute("assistant", `${ply.said.replace(/[.\s]+$/, "")}. ${text}`);
    runner.setUnset(statedUnset(stopped, rows, next));
    setForm(next); clearRun();
    reveal(Object.keys(rows));
    proceed(next);
  }

  /** What the model read and the guard refused, each with why (ADR-0101 amendment 6): never dropped in silence. */
  function notApplied(dropped: ProposalAnswer["dropped"]) {
    add({ role: "assistant", kind: "text", tone: "problem", title: "Read, but not applied",
      body: <ul className="chat-understood" data-testid="chat-dropped">{dropped.map((d) => (
        <li key={`${d.key}:${d.reason}`}>{labelOf(d.key, unitsOf(formRef.current)).replace(/ \([^)]*\)$/, "")}: {d.reason}</li>))}</ul> });
  }

  /** What the model could not use of a message the patterns read nothing of (ADR-0088 amendment 1): the engineer's words, each with why. */
  function notUsed(parts: UnreadPart[]) {
    add({ role: "assistant", kind: "text", title: "Read, but nothing to enter",
      body: <div data-testid="chat-not-used"><UnreadList lines={unreadLines(parts)} /></div> });
  }

  /** The proposals the engineer ticked go into the rows, and the conversation moves on. A plate's ticked supports and loads go into its
   * lists (ADR-0101), and the setup is checked with them, so the model on the page shows what is now held and loaded. Returns the setup
   * as applied, or null when nothing was. */
  function applyProposals(answer: ProposalAnswer, ticked: Set<string>, whole = false): { form: StudioForm; plate: PlateLists } | null {
    setProposed(null); // applied: what was ticked is drawn solid from the next check
    const { rows: read, notes } = couponRowsFrom(answer.proposals.filter((p) => ticked.has(p.key)));
    // held to the run again: the ticks may leave a part of what the card showed, such as an own ply without its E2
    const { rows, stopped, held } = runnable(read, whole ? "gone" : null), dropped = [...answer.dropped, ...stopped];
    // a ply still asked about is asked about again last, in place of the next step, so that the next message answers it
    const ply = held ? { rows: held.rows, said: lastSaid.current ?? "", proposals: answer.proposals } : plyAsked.current;
    if (stopped.length) notApplied(stopped);
    if (notes.length) add({ role: "assistant", kind: "text", tone: "problem", title: "Not applied", body: <ul className="chat-understood">{notes.map((n) => <li key={n}>{n}</li>)}</ul> });
    const lists = plateWith(plateRef.current, answer, ticked);
    const onPlate = lists.supports.length > plateRef.current.supports.length || lists.loads.length > plateRef.current.loads.length;
    const layupNote = notes.find((n) => n.startsWith("Layup ")) ?? null;
    if (!Object.keys(rows).length && !onPlate) { runner.setUnset(statedUnset(dropped, rows, formRef.current, layupNote)); if (ply) askOfPly(ply); return null; }
    const next = madeWith(rows);
    // what the message stated and this card did not apply stands beside the setup until its rows change (ADR-0088 amendment 12)
    runner.setUnset(statedUnset(dropped, rows, next, layupNote));
    versions.attribute("assistant", lastSaid.current); // applied from the message, ticked by the engineer
    if (next !== formRef.current) setForm(next);
    if (onPlate) setPlate(lists);
    clearRun();
    if (onPlate) revealTab(allTests ? "loads" : lists.supports.length > plateRef.current.supports.length ? "conditions" : "loads");
    else reveal(Object.keys(rows));
    if (onPlate && next.test === PLATE_TEST) void check(next, lists);
    else if (!ply || !askOfPly(ply)) proceed(next);
    return { form: next, plate: onPlate ? lists : plateRef.current };
  }

  /** A boundary condition or a load on an edge or a face, said so the page's own patterns read all of it (ADR-0101 amendment 4): applied
   * at once, with no model to wait for and nothing to tick, the tab that holds it opened, and the setup checked so the model shows it. On
   * a tension coupon the coupon is first carried over to boundary conditions of the engineer's own (ADR-0089 amendment 8): the test's
   * grips and its pull become the first entries, read from the model the setup built (checked here when it was not yet), and the card
   * says the model no longer follows the test standard. */
  async function editPlateBy(text: string) {
    add({ role: "user", text });
    let rows = formRef.current, lists = plateRef.current;
    let carried: string[] | null = null;
    if (rows.test !== PLATE_TEST) {
      let built = checked?.preview ?? null, chosen = valuesInUse(checked?.checklist ?? null);
      if (!built && apiBaseUrl && tensionReady(rows)) { // the coupon as the test builds it: its size, what each grip holds, the pull
        setReading(true);
        try { const answer = await runner.check(valuesOf(rows)); built = answer.preview ?? null; chosen = valuesInUse(answer.checklist); }
        catch { /* carried over from the rows alone */ } finally { setReading(false); }
      }
      const over = plateFromCoupon(rows, built, chosen);
      rows = over.form; lists = over.lists; carried = over.carried;
    }
    const edit = readPlateEdit(text, rows, lists, here().map((r) => r.name));
    if (!edit || !edit.done.length) { // read, and nothing to change: said with why, and the setup is left as it was
      add({ role: "assistant", kind: "text", tone: "problem", title: "Not applied",
        body: <ul className="chat-understood" data-testid="chat-plate-notes">{(edit?.notes.length ? edit.notes : ["Name the edge or the face and what holds or loads it."]).map((n) => <li key={n}>{n}</li>)}</ul> });
      return;
    }
    add({ role: "assistant", kind: "text", title: "Got it", body: (
      <div data-testid="chat-plate-edit">
        <ul className="chat-understood">{edit.done.map((line) => <li key={line}><Check size={13} /> {line}</li>)}</ul>
        {edit.notes.length ? <ul className="chat-understood" data-testid="chat-plate-notes">{edit.notes.map((n) => <li key={n}>{n}</li>)}</ul> : null}
        {carried ? <p className="chat-note" data-testid="chat-plate-carried">{ownWords(carried)}</p> : null}
      </div>
    ) });
    versions.attribute("assistant", text);
    if (rows !== formRef.current) setForm(rows);
    setPlate(edit.lists);
    setProposed(null);
    clearRun();
    revealTab(allTests ? "loads" : edit.tab);
    void check(rows, edit.lists);
  }

  /** A sentence of a change and a run or an answer, planned by the API on the project as it stands (ADR-0144): the project goes to the
   * server first, so the plan is worked out on what the page shows, then the plan comes back as a card and the regions it holds and loads
   * are drawn dashed. Nothing changes until it is approved. With no planner here (no model, or an API that keeps no projects) the
   * sentence is read as before, and the planner is not asked again this session. `said` is the engineer's message, shown as typed;
   * `ask` is the sentence planned (with the answer to a question back), and `said` is null when a plan is asked again from its card or
   * for the next case of a sentence of several, after the cases in `casesDone` (ADR-0144 amendment 5). */
  async function planFor(said: string | null, ask: string, casesDone: readonly string[] = []) {
    const [echo] = said ? add({ role: "user", text: said }) : [];
    const usual = () => { // read as before: the echo goes, since the reading that follows says the message again
      plannerOff.current = true;
      if (echo) setEntries((list) => list.filter((e) => e.id !== echo.id));
      send(said ?? ask, true);
    };
    setActive(null);
    setPlanning(true);
    const id = projectRef.current.id;
    let plan: Plan;
    try {
      // the rows as the chat last set them: a test set just before this plan is not in the page's project until it draws again
      const kept = projectRef.current;
      await putProject(apiBaseUrl, id, uploadOf(kept.kind === "fea" ? { ...kept, form: formRef.current } : kept));
      // where requests are worked as stages (ADR-0191 amendment 5), the sentence is listed as stages of agents first; a sentence that
      // cannot be listed, an API that lists none, and the next case of a sentence of several are planned as before
      if (modelRef.current?.stages === true && !stagesOff.current && !casesDone.length) {
        let request: AgentRequest | null = null;
        try { request = await askRequest(apiBaseUrl, id, ask); }
        catch (error) { if (noStages(error)) stagesOff.current = true; else throw error; }
        if (request && (request.stages.length || request.state === "question")) {
          setPlanning(false);
          if (request.state === "question") planAsking.current = ask;
          const [entry] = add({ role: "assistant", kind: "request", said: said ?? ask, request, flows: {}, problem: null, approved: false });
          void drive(entry.id, request);
          return;
        }
      }
      plan = await askPlan(apiBaseUrl, id, ask, undefined, casesDone);
    } catch (error) {
      setPlanning(false);
      if (noPlanner(error)) { usual(); return; }
      add({ role: "assistant", kind: "text", tone: "problem", title: "No plan right now",
        body: <p data-testid="plan-failed">{error instanceof StudioError ? error.message : "The plan could not be made. Try again."}</p> });
      return;
    }
    setPlanning(false);
    if (plan.state === "unavailable") { usual(); return; }
    if (plan.state === "capped") plannerOff.current = true; // the day's plans are used: messages are read as before until tomorrow
    if (plan.state === "question") planAsking.current = ask;
    add({ role: "assistant", kind: "plan", flow: newFlow(plan), said: said ?? ask });
    if (plan.state === "proposed") setProposed(planDrawing(plan)); // drawn dashed before anything applies (ADR-0110)
  }

  /** A plan's flow changed on its entry: the plan's own entry, or (with `stage`) the plan of that stage of a request's entry. */
  const updateFlow = useCallback((id: number, update: (flow: PlanFlow) => PlanFlow, stage?: number) => {
    setEntries((list) => list.map((e) => {
      if (e.id !== id || e.role !== "assistant") return e;
      if (stage === undefined) return e.kind === "plan" ? { ...e, flow: update(e.flow) } : e;
      return e.kind === "request" && e.flows[stage] ? { ...e, flows: { ...e.flows, [stage]: update(e.flows[stage]) } } : e;
    }));
  }, []);
  const updateFlowAt = updateFlow;

  /** A request's next steps asked one at a time (ADR-0191), until a stage's plan waits for the engineer or the request has ended; the
   * waiting stage's plan is shown inside its row and what it holds and loads is drawn dashed. A request that moved on meanwhile (409)
   * is read again. */
  async function drive(id: number, from: AgentRequest) {
    if (driving.current.has(id)) return;
    driving.current.add(id);
    const project = projectRef.current.id;
    let request = from;
    const show = (now: AgentRequest, problem: string | null = null) => {
      const known = live.current.entries.find((e) => e.id === id);
      const held = known?.role === "assistant" && known.kind === "request" ? known.flows : {};
      const opened = now.stages.filter((stage) => stage.plan && !held[stage.n] && stage.plan.state === "proposed");
      for (const stage of opened) if (stage.plan) setProposed(planDrawing(stage.plan));
      setEntries((list) => list.map((e) => {
        if (e.id !== id || e.role !== "assistant" || e.kind !== "request") return e;
        const flows = { ...e.flows };
        for (const stage of now.stages) if (stage.plan && !flows[stage.n] && stage.plan.state === "proposed") flows[stage.n] = newFlow(stage.plan);
        return { ...e, request: now, flows, problem };
      }));
    };
    try {
      for (let steps = 0; movesOn(request) && steps < 24; steps += 1) {
        try { request = await advanceRequest(apiBaseUrl, project, request.id); }
        catch (error) {
          if (!(error instanceof StudioError && error.status === 409)) throw error;
          request = await readRequest(apiBaseUrl, project, request.id);
        }
        show(request);
      }
      if (request.state === "question") planAsking.current = request.ask; // a stage's plan asked back: the answer lists the sentence again
    } catch (error) {
      show(request, error instanceof StudioError ? error.message : "The next stage could not be started. Try again.");
    } finally {
      driving.current.delete(id);
    }
  }

  /** A waiting stage planned again with what the engineer typed (ADR-0191 amendment 7): the plan that comes back takes the place of
   * the one that waited, inside the stage's row, and what it holds and loads is drawn dashed in place of the old plan's. A change that
   * could not be planned leaves the stage as it was, with the reason. */
  async function changeFor(text: string, at: { id: number; n: number }) {
    setChanging(null);
    const entry = live.current.entries.find((e) => e.id === at.id);
    if (!entry || entry.role !== "assistant" || entry.kind !== "request") return;
    add({ role: "user", text });
    setPlanning(true);
    try {
      const request = await changeStage(apiBaseUrl, projectRef.current.id, entry.request.id, at.n, text);
      const plan = request.stages.find((s) => s.n === at.n)?.plan;
      if (plan) setProposed(planDrawing(plan));
      setEntries((list) => list.map((e) => (e.id === at.id && e.role === "assistant" && e.kind === "request"
        ? { ...e, request, flows: plan ? { ...e.flows, [at.n]: newFlow(plan) } : e.flows, problem: null } : e)));
    } catch (error) {
      const problem = error instanceof StudioError ? error.message : "The change could not be planned. Try again.";
      setEntries((list) => list.map((e) => (e.id === at.id && e.role === "assistant" && e.kind === "request" ? { ...e, problem } : e)));
    } finally {
      setPlanning(false);
    }
  }

  // a request the engineer approved goes on: each later working stage's plan is sent for approval once, as it arrives
  const onward = useRef(new Set<string>());
  useEffect(() => {
    for (const e of entries) {
      if (e.role !== "assistant" || e.kind !== "request") continue;
      for (const n of approvedOnward(e.request, e.approved, e.flows)) {
        if (onward.current.has(`${e.id}:${n}`)) continue;
        onward.current.add(`${e.id}:${n}`);
        void approvePlanOf(e.id, n);
      }
    }
  }, [entries]); // eslint-disable-line react-hooks/exhaustive-deps -- each stage once, as the entries change

  /** "Change" on a waiting stage: the next message says what to change in it. */
  function beginChange(id: number, n: number) {
    setChanging({ id, n });
    window.setTimeout(() => composer.current?.focus(), 0);
  }

  /** A stage's plan has ended on the page, every step reported: the request is asked to close the stage and go on. The last report may
   * still be on its way, so a stage found open is asked again a few times. */
  async function closeStage(id: number, n: number) {
    const project = projectRef.current.id;
    for (let tries = 0; tries < 6; tries += 1) {
      const entry = live.current.entries.find((e) => e.id === id);
      if (!entry || entry.role !== "assistant" || entry.kind !== "request") return;
      if (entry.request.state !== "waiting" || currentStage(entry.request)?.n !== n) return;
      if (driving.current.has(id)) return;
      let request: AgentRequest;
      try { request = await advanceRequest(apiBaseUrl, project, entry.request.id); }
      catch { await new Promise((resolve) => window.setTimeout(resolve, 1500)); continue; }
      if (request.state !== "waiting" || currentStage(request)?.n !== n) {
        const now = request;
        if (movesOn(now)) void drive(id, now);
        else setEntries((list) => list.map((e) => (e.id === id && e.role === "assistant" && e.kind === "request" ? { ...e, request: now } : e)));
        return;
      }
      await new Promise((resolve) => window.setTimeout(resolve, 1500));
    }
  }

  /** The plan approved (ADR-0144): the server applies its changes, keeps the version by the assistant with the sentence as why, checks
   * the setup and starts the run, all at once. The model tree takes the setup the server answers with, and the page follows the run as
   * one it started; the card ticks each step off. A model changed since the plan (409) applies nothing, and the plan can be made again. */
  async function approvePlanOf(entryId: number, stageN?: number) {
    const entry = live.current.entries.find((e) => e.id === entryId);
    const flow = entry?.role !== "assistant" ? undefined : entry.kind === "plan" && stageN === undefined ? entry.flow
      : entry.kind === "request" && stageN !== undefined ? entry.flows[stageN] : undefined;
    if (!flow || flow.stage !== "proposed") return;
    // one approval a request (ADR-0191 amendment 8): the stages after this one are approved by the page as their plans arrive
    if (stageN !== undefined) setEntries((list) => list.map((e) => (e.id === entryId && e.role === "assistant" && e.kind === "request" && !e.approved ? { ...e, approved: true } : e)));
    const plan = flow.plan;
    const updateFlow = (id: number, update: (flow: PlanFlow) => PlanFlow) => updateFlowAt(id, update, stageN); // a stage's plan is approved the same way, once for the stage
    updateFlow(entryId, (f) => ({ ...f, stage: "approving", problem: null }));
    try {
      const approval = await approvePlan(apiBaseUrl, projectRef.current.id, plan.id, plan.base);
      const record = projectOfRecord(approval.project);
      setProposed(null);
      if (record && record.kind === "fea") {
        versions.attribute("assistant", plan.ask);
        setForm(record.form);
        setPlate(record.plate);
        clearRun();
      }
      if (approval.job) { planJobs.current.add(approval.job.job_id); runner.follow(approval.job); }
      updateFlow(entryId, (f) => ({ ...f, stage: "approved", plan: approval.plan, job: approval.job?.job_id ?? null,
        blocked: approval.job ? [] : (approval.check?.problems ?? []).map((line) => customerText(line)).filter((line): line is string => !!line) }));
      const actions = new Set(plan.steps.map((s) => s.change?.action));
      if (["hold", "move", "free"].some((a) => actions.has(a))) revealTab(allTests ? "loads" : "conditions");
      else if (["force", "pressure", "unload"].some((a) => actions.has(a))) revealTab("loads");
      else reveal(plan.steps.flatMap((s) => (s.change?.action === "row" && typeof s.change.key === "string" ? [s.change.key] : [])));
    } catch (error) {
      if (error instanceof StudioError && error.status === 409) {
        let now: Plan | null = null;
        try { now = await readPlan(apiBaseUrl, projectRef.current.id, plan.id); } catch { /* said as a changed model */ }
        const already = now !== null && (now.approved_at !== null || !["proposed", "question"].includes(now.state));
        setProposed(null);
        updateFlow(entryId, (f) => ({ ...f, stage: "stale", problem: already ? "This plan was approved already."
          : "The model changed since this plan was made, so nothing was applied. Plan it again on the model as it is now." }));
        return;
      }
      updateFlow(entryId, (f) => ({ ...f, stage: "proposed", problem: error instanceof StudioError ? error.message : "The plan could not be approved. Try again." }));
    }
  }

  /** The sentence planned back in the message box, to change and send again; the plan is set aside and its regions no longer drawn. */
  function editPlan(entryId: number, said: string, stageN?: number) {
    updateFlow(entryId, (f) => (f.stage === "proposed" ? { ...f, stage: "edited" } : f), stageN);
    setProposed(null);
    setInput(said);
    window.setTimeout(() => composer.current?.focus(), 0);
  }

  /** The plate's own regions the clicked element belongs to, on the mesh the page shows: what "here" means in a message (ADR-0101). */
  function here() {
    return regionsHere(picked, shown.fields?.mesh ?? checked?.preview?.mesh ?? null, formRef.current);
  }

  /** The card's lines: each value with the unit it goes in with, and how it was written when the API converted it within the system. */
  function proposalLines(answer: ProposalAnswer, stopped: Stopped[] = []): ProposalLine[] {
    return [...answer.proposals.map((p) => ({
      id: p.key, label: proposalLabel(p), value: p.key === "library" ? materialName(p.value) : p.value, unit: p.unit ?? "", quote: p.quote,
      // how it was written where the API changed it: a converted unit, a total force, a total thickness, angles from x (ADR-0088 amendments 8 and 9)
      note: proposalNote(p), blocked: sentence(stopped.find((s) => rowsOf(p.key).includes(s.key))?.reason),
    })), ...plateLines(answer)];
  }

  /** The message read by the page's fixed patterns (ADR-0055); `echoed` when the user's words are already in the conversation. `nothing`
   * answers in place of the pointer to the next panel when the patterns read none of it (what the model could not use, amendment 1). */
  function readWithPatterns(text: string, echoed = false, nothing?: () => void) {
    const you: NewEntry[] = echoed ? [] : [{ role: "user", text }];
    const read = applyMessage(formRef.current, text);
    const { rows: offeredRows, notes: hiddenNotes, dropped: hiddenRows } = withoutHidden(read.rows, offersAll()); // what the studio does not offer yet stays out (ADR-0089)
    const { rows, stopped } = runnable(offeredRows), dropped = [...hiddenRows, ...stopped.map((s) => s.key)]; // nor what a run would not take (ADR-0144 amendment 44)
    // rows named as the setup already holds them change nothing, and with results shown they leave the results as they are: "the
    // sag in the middle of the panel" on a plate is no new setup
    const unchanged = !!shown.fields && Object.entries(rows).every(([key, value]) => formRef.current[key] === value);
    const understood = unchanged ? [] : understoodWithout(read.understood, dropped);
    const note = read.note;
    if (hiddenNotes.length) {
      add(...you, { role: "assistant", kind: "text", tone: "problem", title: "Not offered yet",
        body: <ul className="chat-understood" data-testid="chat-not-available">{hiddenNotes.map((n) => <li key={n}>{n}</li>)}</ul> });
      if (!understood.length) return;
      you.length = 0;
    }
    if (stopped.length) {
      if (you.length) add(...you);
      you.length = 0;
      notApplied(stopped);
      runner.setUnset(statedUnset(stopped, rows, mergeRows(formRef.current, rows)));
      if (!understood.length) return;
    }
    if (!understood.length) {
      if (note) add(...you, { role: "assistant", kind: "text", title: unitsNamed(text) ? "Another unit system" : "Nothing to change yet", tone: "problem", body: <p>{note}</p> });
      else if (nothing) nothing();
      else redirect(text, echoed);
      return;
    }
    add(...you, { role: "assistant", kind: "text", title: "Got it", body: <>
      <ul className="chat-understood">{understood.map((u) => <li key={u}><Check size={13} /> {u}</li>)}</ul>{note ? <p className="chat-note">{note}</p> : null}</> });
    const next: StudioForm = mergeRows(formRef.current, rows); // a new test clears a standard it is not under (ADR-0072)
    versions.attribute("assistant", text);
    setForm(next); clearRun();
    reveal(Object.keys(rows));
    proceed(next);
  }

  /** Opens, on the left, the panel or tab a message just changed and marks it (ADR-0111): the change is seen where it lives. */
  function reveal(keys: string[]) {
    const target = keys.map((key) => (allTests ? panelOfKey(key) : tabOfKey(key))).find((id) => id !== null);
    if (target) revealTab(target);
  }
  const revealTab = (id: string) => { window.setTimeout(() => revealPanel(id), 0); };

  function askWidget(step: ChatStep | "reopen", isLive: boolean): ReactNode {
    if (!isLive) return null;
    const units = unitsOf(form);
    const lab = unitLabels(units);
    switch (step) {
      case "test":
        return (
          <>
            <p className="chat-inline chat-units">
              <label htmlFor="chat-units">Stated in</label>
              <select id="chat-units" aria-label="Units" value={units} onChange={(e) => switchTo(e.target.value)} data-testid="chat-units">
                {UNIT_SYSTEMS.map((u) => <option key={u} value={u}>{unitWords(u)}</option>)}
              </select>
              <span className="chat-note">Results come back in these units.</span>
            </p>
            <div className="chat-choice-grid">
              {onSwitch ? (
                <button type="button" className="chat-choice chat-choice-wide" data-testid="laminate-choice" onClick={() => { add({ role: "user", text: TARGET_TITLES.laminate }); openSection("laminate", ""); }}>
                  <strong><Calculator size={14} /> {chatTool("laminate").title}</strong><span>{chatTool("laminate").detail}</span>
                </button>
              ) : null}
              <p className="chat-choice-head" data-testid="coupon-tool"><strong>{chatTool("coupon").title}</strong> <span>{chatTool("coupon").detail}</span></p>
              {TEST_CHOICES.filter((c) => isTestEnabled(c.test, allTests)).map((c) => (
                <button type="button" key={c.test} className="chat-choice" onClick={() => answer(c.title, { test: c.test })}>
                  <strong>{c.title}</strong><span>{c.detail}</span>
                </button>
              ))}
            </div>
            <Chips>
              <button type="button" onClick={loadExample}><FlaskConical size={14} /> Start from the IM7/8552 example</button>
              {coupons.length ? <button type="button" onClick={() => ask("reopen")}><RotateCcw size={14} /> Reopen a saved coupon</button> : null}
              <PanelLink id="test">Set up on the panels</PanelLink>
            </Chips>
          </>
        );
      case "reopen":
        return (
          <div className="chat-list">
            {coupons.map((c) => isTestEnabled(c.test, allTests) ? (
              <button type="button" key={c.name} onClick={() => reopen(c.name)}>
                <strong>{c.name}</strong><span>{c.test}, {c.layup}; {c.attempts} run{c.attempts === 1 ? "" : "s"}</span>
              </button>
            ) : (
              <button type="button" key={c.name} disabled data-testid="coupon-not-available">
                <strong>{c.name}</strong><span>{c.test}: not offered yet</span>
              </button>
            ))}
          </div>
        );
      case "material":
        return (
          <>
            <Chips>
              {COMMON_MATERIALS.filter((id) => libraryEntry(id)).map((id) => (
                <button type="button" key={id} onClick={() => answer(materialName(id), { library: id })}><Layers3 size={14} /> {materialName(id)}</button>
              ))}
            </Chips>
            <div className="chat-inline">
              <select aria-label="Another library material" defaultValue="" onChange={(e) => e.target.value && answer(materialName(e.target.value), { library: e.target.value })}>
                <option value="">Another library material…</option>
                {libraryOptions.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
              </select>
            </div>
            <Chips><PanelLink id={allTests ? "layup" : "material"}>My own constants, under {allTests ? "Layup and material" : "Material"}</PanelLink></Chips>
          </>
        );
      case "shear": {
        const constants = form.library ? libraryConstants(form.library, units) : { G12: Number(form.own_G12), E2: Number(form.own_E2) };
        const estimate = constants && Number.isFinite(constants.G12) && Number.isFinite(constants.E2) && constants.G12 > 0 && constants.E2 > 0
          ? { G13: estimated(constants.G12), G23: estimated(constants.E2 / 3) } : null;
        return (
          <Chips>
            {estimate ? (
              <button type="button" onClick={() => answer(`Tape estimate: G13 = ${estimate.G13} ${lab.stress}, G23 = ${estimate.G23} ${lab.stress}`,
                { G13: estimate.G13, G23: estimate.G23, notes: [formRef.current.notes, "G13 = G12 and G23 = E2/3 by the tape estimate (studio chat)."].filter(Boolean).join(" ") })}>
                <Sparkles size={14} /> Use the tape estimate: G13 = {estimate.G13}, G23 = {estimate.G23} {lab.stress}
              </button>
            ) : null}
            <PanelLink id={allTests ? "layup" : "material"}>Measured values, under {allTests ? "Layup and material" : "Material"}</PanelLink>
          </Chips>
        );
      }
      case "layup": {
        const needThickness = libraryThickness(form) === null;
        return (
          <>
            <Chips>
              {LAYUP_CHOICES.map((c) => {
                const layup = parseLayup(c.notation)!;
                return <button type="button" key={c.notation} onClick={() => answer(c.notation, { ...layupRows(layup), ...(needThickness ? {} : { ply_thickness: "" }) })}>
                  <Layers3 size={14} /> {c.title} <code>{c.notation}</code></button>;
              })}
            </Chips>
            <LayupInput needThickness={needThickness} form={form} allTests={allTests} onApply={(notation, rows) => answer(notation, rows)} />
            {!needThickness ? <p className="chat-note">Ply thickness {printed(libraryThickness(form))} {lab.length} (library).</p> : null}
            {allTests ? <Chips><PanelLink id="layup">Ply by ply, under Layup and material</PanelLink></Chips> : null}
          </>
        );
      }
      case "geometry":
        return (
          <Chips>
            {!isBending(form) && sizeChipOf(form, units) ? (
              <button type="button" onClick={() => answer(sizeChipOf(form, units).words, sizeChipOf(form, units).rows)}>
                <Layers3 size={14} /> {sizeChipOf(form, units).words}</button>
            ) : null}
            <PanelLink id="geometry">The size, under Geometry</PanelLink>
          </Chips>
        );
      case "loading":
        return isBending(form) ? (
          <Chips>
            {(PUSH_CHIPS[units] ?? []).map((v) => <button type="button" key={v} onClick={() => answer(`Push the nose ${v} ${lab.length}`, { control: "displacement", value: v })}>Push {v} {lab.length}</button>)}
            <PanelLink id="loads">Another travel, under Boundary conditions and loads</PanelLink>
          </Chips>
        ) : (
          <>
            <p className="chat-note">Boundary condition: the bottom grip is fixed. Load: the top grip {form.test === "unnotched compression" ? "pushes" : "pulls"} along the coupon.</p>
            <Chips>
              {(LOAD_CHIPS[units] ?? []).map((chip) => (
                <button type="button" key={chip.words} onClick={() => answer(chip.words.replace(/^(\w+) /, "$1 of "), { control: chip.control, value: chip.value })}>{chip.words}</button>
              ))}
              <PanelLink id="loads">Another load, under {allTests ? "Boundary conditions and loads" : "Loads"}</PanelLink>
            </Chips>
          </>
        );
      case "name":
        return <Chips><PanelLink id="run">Enter it under Run</PanelLink></Chips>;
      case "review":
        return null;
    }
  }

  /** A check, as the chat says it. `latest` is the check of the setup as it stands; `ran` says a run of it has finished since, whose
   * result answers it, so the check offers no Run analysis of its own (the chat skill's criterion 9: never a live Run analysis beside a
   * past run). A run that failed or stopped leaves it, to run again. */
  function checkMessage(result: CheckAnswer, latest: boolean, asked = false, ran = false, unused?: string): ReactNode {
    const items = result.checklist.items;
    const blocking = items.filter((i) => i.state === "fail" || i.state === "missing");
    const warnings = items.filter((i) => i.state === "warn");
    const passed = items.filter((i) => i.state === "pass").length;
    // a value the message stated that its card did not apply: the check passes, and a run would use the setup's own (ADR-0088 amendment 12)
    const unset = latest && result.state === "ready" ? stillUnset(runner.unset, form) : [];
    // what the setup still holds that its run leaves out, said before the run (ADR-0144 amendment 47)
    const left = latest && !ran && result.state === "ready" ? heldNotRun(form, valuesOf(form)) : [];
    const named = (key: string) => unsetName(key, (k) => labelOf(k, unitsOf(form)));
    const stepsFor = (rows: string[]) => [...new Set(rows.map((label) => stepOfKey(fieldByLabel[label]?.key ?? "")))];
    const fixLink = (item: CheckAnswer["checklist"]["items"][number], word = "Fix under") => {
      const target = allTests ? panelToFix(item) : tabToFix(item); // the full form's step panel, or the model tree's tab (ADR-0111)
      const title = target ? (allTests ? panel(target as PanelId).title : tab(target as TabId).title) : "";
      const step = stepsFor(item.rows).find((s): s is ChatStep => s !== null);
      return target ? <button type="button" className="chat-link" data-panel={target} onClick={() => openPanel(target)}>{word} {title}</button>
        : step ? <button type="button" className="chat-link" onClick={() => ask(step)}>Fix</button> : null;
    };
    return (
      <div data-testid="chat-check" data-state={result.state}>
        <h4>{unused && !blocking.length ? "The setup is checked as it stands" : checkTitle(result.state === "ready", blocking.length, asked && !unused, unset.length)}</h4>
        {unused ? <p data-testid="chat-check-unused">{unusedLine(unused)}</p> : null}
        <p>{passed} of {items.length} checks passed.</p>
        {unset.length ? (
          <div data-testid="chat-unset">
            <ul className="chat-issues">{unset.map((u) => <li key={u.key}><CircleAlert size={14} /> <span><strong>{named(u.key)}:</strong> {u.reason.replace(/\.$/, "")}.</span></li>)}</ul>
            <p className="chat-note">A run now uses the setup&rsquo;s own {unset.length === 1 ? "value" : "values"} there, not your message&rsquo;s. Set {unset.length === 1 ? "it" : "them"} on the left or say {unset.length === 1 ? "it" : "them"} again.</p>
          </div>
        ) : null}
        {left.length ? (
          <div data-testid="chat-left-out">
            <p className="chat-note">This run leaves out what the setup still holds:</p>
            <ul className="chat-issues">{left.map((row) => <li key={row.named}><CircleAlert size={14} /> <span><strong>{row.named}:</strong> {row.reason}.</span></li>)}</ul>
          </div>
        ) : null}
        {blocking.length ? (
          // each item takes its rows in place on the latest check (ADR-0062 amendment 2); its link still opens the panel that holds them
          <CheckIssues items={blocking} form={form} units={unitsOf(form)} live={latest && !checking} allTests={allTests} onApply={(rows, echo) => answer(echo, rows)}
            link={(item) => fixLink(item)} />
        ) : null}
        {warnings.length ? (
          <ul className="chat-issues chat-warnings">
            {/* a warning says where it is dealt with, as an item to fix does (ADR-0111 amendment 2) */}
            {warnings.map((item) => <li key={item.id}><CircleAlert size={14} /> <span><strong>{item.label}:</strong> {checkText(item)} {fixLink(item, "Open")}</span></li>)}
          </ul>
        ) : null}
        <details className="chat-details"><summary>All checks</summary>
          <ul className="chat-allchecks">{items.map((i) => <li key={i.id} data-state={i.state}>{i.state === "pass" ? "✓" : i.state === "warn" ? "!" : "✕"} {i.label}: {checkText(i)}</li>)}</ul>
        </details>
        {latest && !ran && result.state === "ready" && unset.length ? (
          <div className="chat-actions">
            <button type="button" className="chat-primary" onClick={() => reveal(rowsOf(unset[0].key))} data-testid="chat-set-unset"><SlidersHorizontal size={14} /> Set {named(unset[0].key).toLowerCase()}</button>
            <button type="button" className="chat-secondary" onClick={run} disabled={isActive(job?.state)} data-testid="chat-run"><Play size={14} /> Run without it</button>
          </div>
        ) : latest && !ran && result.state === "ready" ? (
          <div className="chat-actions">
            <button type="button" className="chat-primary" onClick={run} disabled={isActive(job?.state)} data-testid="chat-run"><Play size={14} /> Run analysis</button>
            <button type="button" className="chat-secondary" onClick={() => openPanel(allTests ? "mesh" : "geometry")}><SlidersHorizontal size={14} /> Edit the setup</button>
          </div>
        ) : null}
      </div>
    );
  }

  function resultMessage(jobId: string): ReactNode {
    if (job?.job_id !== jobId) return <p className="chat-note">Results of an earlier run; the setup has changed since.</p>;
    if (!fields) return <p className="chat-note">Loading results…</p>;
    const s = fields.summary, lab = fields.labels;
    const earliest = s.earliest ? s.fpf[s.earliest] : null;
    const stat = answerStat(fields, printed); // the answer the page leads with (ADR-0085); a result written before it keeps the whole model's first failure
    const hole = holeEdgeStat(fields, printed); // the peak stress at an open hole: the answer with no criterion (ADR-0030 amendment 14), beside the verdict with one (amendment 18)
    const check = job ? verificationOf(job.result, s.calculix ?? null, !allTests, firstMeshOf(s)) : null;
    const thick = job ? thickShellLine(s.shell_thickness) : null; // as the run's panel says it (ADR-0053 amendment 5)
    const shown = check ? checkShownOf(check, thick) : null; // the second solver's line after it, by design on a thick shell (amendment 6)
    return (
      <div data-testid="chat-result">
        <h4>Results</h4>
        <div className="chat-stats">
          <div><span>Reaction</span><strong data-testid="chat-reaction">{printed(Math.abs(s.reaction.value))} {lab.force}</strong><small>{s.reaction.sense}, {setWords(s.reaction.set)}</small></div>
          <div><span>Largest displacement</span><strong>{printed(s.max_displacement.value)} {lab.length}</strong><small>{s.applied.control} {printed(s.applied.value)} {s.applied.unit}</small></div>
          {stat ? (
            <div className={stat.fails ? "chat-stat-bad" : undefined} data-testid="chat-result-answer" data-fails={stat.fails}><span>First-ply failure</span><strong>{stat.verdict}</strong>
              <small>{stat.measure}, {stat.facts}</small></div>
          ) : earliest ? (
            <div className={earliest.factor < 1 ? "chat-stat-bad" : undefined}><span>First-ply failure</span><strong>R = {printed(earliest.factor)}</strong>
              <small>{CRITERION_NAMES[s.earliest ?? ""] ?? s.earliest}, ply {earliest.ply} · {earliest.angle}°</small></div>
          ) : <div><span>First-ply failure</span><strong>–</strong><small>not worked out: no strengths, or no criterion</small></div>}
          {hole ? <div className={hole.notKnown ? "chat-stat-bad" : undefined} data-testid="chat-result-hole-edge" data-not-known={hole.notKnown}>
            <span>Peak stress at the hole</span><strong>{hole.value} {hole.unit}</strong><small>{hole.notKnown ? "not known from this mesh" : "along its edge"}</small></div> : null}
        </div>
        {hole?.line ? <p className={hole.notKnown ? "chat-note studio-alert" : "chat-note"} data-testid="chat-result-hole">{hole.line}</p> : null}
        {stat?.notKnown ? <p className="chat-note studio-alert" role="status" data-testid="chat-result-not-known">{stat.notKnown}</p> : null}
        {stat?.hole ? <p className="chat-note" data-testid="chat-result-hole">{stat.hole}</p> : null}
        {stat?.holeSeries.length ? <details className="chat-details" data-testid="chat-result-hole-series"><summary>Details</summary>
          <table><thead><tr><th>Nodes round the hole</th><th>Rings</th><th>Elements</th><th>R</th></tr></thead>
            <tbody>{stat.holeSeries.map((m) => <tr key={`${m.nodes}/${m.rings}`}><td>{m.nodes}</td><td>{m.rings}</td><td>{m.elements.toLocaleString("en-US")}</td><td>{printed(m.factor)}</td></tr>)}</tbody></table>
          <p className="chat-note">The answer is on the last mesh. The estimate is made on the last three.</p></details> : null}
        {stat?.bend ? <p className="chat-note" data-testid="chat-result-bend">{stat.bend}</p> : null}
        {stat?.bendSeries.length ? <details className="chat-details" data-testid="chat-result-bend-series"><summary>Details</summary>
          <table><thead><tr><th>Element size ({lab.length})</th><th>Elements</th><th>R</th><th>{s.bend_study?.bend === "force" ? `Force on the nose (${lab.force})` : `Deflection under the nose (${lab.length})`}</th></tr></thead>
            <tbody>{stat.bendSeries.map((m) => <tr key={m.elements}><td>{printed(m.size)}</td><td>{m.elements.toLocaleString("en-US")}</td><td>{printed(m.factor)}</td><td>{printed(m.bend_value)}</td></tr>)}</tbody></table>
          <p className="chat-note">The answer is on the last mesh. The estimates are made on the last three.</p></details> : null}
        {stat?.plate ? <p className="chat-note" data-testid="chat-result-plate">{stat.plate}</p> : null}
        {stat?.plateSeries.length ? <details className="chat-details" data-testid="chat-result-plate-series"><summary>Details</summary>
          <table><thead><tr><th>Element size ({lab.length})</th><th>Elements</th><th>{s.plate_study?.on === "peak" ? `Largest σ₁ (${lab.stress})` : "R"}</th><th>Largest deflection ({lab.length})</th></tr></thead>
            <tbody>{stat.plateSeries.map((m) => <tr key={m.elements}><td>{printed(m.size)}</td><td>{m.elements.toLocaleString("en-US")}</td><td>{printed(m.factor)}</td><td>{printed(m.deflection)}</td></tr>)}</tbody></table>
          <p className="chat-note">The answer is on the last mesh. The estimates are made on the last three.</p></details> : null}
        {stat ? (stat.outside ? <p className="chat-note" data-testid="chat-result-outside">{stat.outside}</p>
          : stat.held ? <p className="chat-note" data-testid="chat-result-held">{stat.held}</p> : null)
          : earliest?.touches_grip ? <p className="chat-note">The first failure is at a grip edge.</p> : null}
        {stat ? <p className="chat-note" data-testid="chat-checked">{stat.checked}</p> : null}
        {thick ? <p className="chat-note studio-alert" role="status" data-testid="chat-result-thick">{thick}</p> : null}
        {shown ? <p className={shown.tone === "ok" ? "chat-ok" : "chat-note"} data-testid="chat-result-line">{shown.tone === "ok" ? <Check size={13} /> : null} {shown.line}</p> : null}
        {shown?.differences ? <details className="chat-details" data-testid="chat-result-differences"><summary>Where the two differ</summary>{shown.differences}</details> : null}
        {job && job.state !== "done" ? <p className="chat-note">{runHeadline(job)}{job.state !== "running" ? "."
          : stepOfStage(job.stage) === "report" ? "…" : job.result ? ". The report follows." : "…"}</p> : null}
        <p className="chat-note" data-testid="chat-ask-hint">Ask for a value: “stress in ply {earliest?.ply ?? 1} at element {(earliest?.label ?? fields.mesh.element_labels[0] ?? "1").split(".").pop()}”, click an element and ask “strain here”, or ask “where is the shear stress highest?”.</p>
        <Chips>
          {workingOf(fields) ? <button type="button" data-testid="chat-result-working" onClick={() => showWorking("Show the working")}>Show the working</button> : null}
          <button type="button" onClick={() => ask("layup")}>Change the layup</button>
          <button type="button" onClick={() => ask("loading")}>Change the load</button>
          <button type="button" onClick={() => ask("material")}>Try another material</button>
          <button type="button" onClick={startOver}>New coupon</button>
        </Chips>
      </div>
    );
  }

  /** The values of an answer (ADR-0099): one value as a sentence, more as a table of the plies asked for, with the place, how the values
   * are taken, and whether they are a preview's. Show frames the place while the results it was read from are still the page's. */
  function valuesMessage(entry: Extract<Entry, { kind: "values" }>): ReactNode {
    const { answer, from, preview } = entry;
    const lab = from.labels;
    const lines = valueLines(answer, resultUnit(from, answer.columns[0]), printed);
    const faces = answer.rows.some((r) => r.face);
    const current = sameResults(shown.fields, from);
    const one = answer.rows.length === 1 ? answer.rows[0] : null;
    const read = [...new Set(answer.rows.map((r) => r.ply))]; // the plies read: one, some (a comparison) or every one
    const sets = answer.sets.map((name) => setWords(name) === name ? `${name} set` : setWords(name).replace(/^the /, "")); // a set with no words of its own is named as a set
    const centre = answer.place === "gauge centre";
    // at the gauge centre the place is already said; the sets it belongs to would say it twice
    const glance = [...(lines ? lines.facts : centre ? ["gauge centre"] : []), ...(centre ? [] : sets), ...(preview ? [previewNote(from)] : [])];
    const caution = comparisonNote(answer.columns);
    return (
      <div data-testid="chat-values" data-element={answer.label} data-place={answer.place} data-source={preview ? "live" : "run"}>
        {entry.verdict ? <h4 data-testid="chat-value-verdict">{entry.verdict}</h4> : null}
        {lines ? (entry.verdict ? <p data-testid="chat-value"><strong>{lines.headline}</strong></p> : <h4 data-testid="chat-value">{lines.headline}</h4>)
          : <h4>Element {answer.label}{one ? `, ply ${one.ply} (${one.angle}°)` : read.length < from.mesh.plies ? `, plies ${read.join(", ")}` : ", every ply"}</h4>}
        {lines ? null : (
          <div className="studio-table-scroll">
            <table className="studio-table studio-table-num studio-table-compact" data-testid="chat-values-table">
              <thead><tr><th scope="col">Ply</th>{faces ? <th scope="col">Face</th> : null}
                {answer.columns.map((c) => <th key={c} scope="col">{RESULT_COLUMNS[c].symbol}{resultUnit(from, c) ? <><br /><span className="studio-muted">{resultUnit(from, c)}</span></> : null}</th>)}</tr></thead>
              <tbody>{answer.rows.map((r) => (
                <tr key={`${r.ply}-${r.face ?? ""}`} data-ply={r.ply}><th scope="row">{r.ply} · {r.angle}°</th>{faces ? <td className="studio-text-cell">{r.face}</td> : null}
                  {r.values.map((v, i) => <td key={answer.columns[i]}>{v === null ? "–" : printed(v)}</td>)}</tr>
              ))}</tbody>
            </table>
          </div>
        )}
        {glance.length ? <p className="chat-note" data-testid="chat-value-facts">{glance.join(" · ")}</p> : null}
        {centre ? <p className="chat-note" data-testid="chat-value-default">No element was named, so this is the gauge centre. Click an element, or ask “where is it highest?”, for another place.</p> : null}
        {caution ? <p className="chat-note" data-testid="chat-value-caution">{caution}</p> : null}
        {firstSolveOf(from) ? <p className="chat-note" data-testid="chat-first-solve">{firstSolveOf(from)}</p> : null}
        <details className="chat-details"><summary>Details</summary>
          <p className="chat-note" data-testid="chat-values-note">Element {answer.label} at ({printed(answer.centroid[0])}, {printed(answer.centroid[1])} {lab.length}). {answer.note}</p>
        </details>
        <Chips>
          <button type="button" disabled={!current} data-testid="chat-values-show"
            onClick={() => showPlace(placeOf(answer))}>Show on the model</button>
        </Chips>
        {!current ? <p className="chat-note">The setup has changed since: ask again.</p> : null}
      </div>
    );
  }

  /** The working behind an answer (ADR-0103): which ply of which element, by which criterion, then each step typeset. */
  function workingMessage(entry: Extract<Entry, { kind: "working" }>): ReactNode {
    const { found, from, preview } = entry;
    const figures = workingOf(from)?.digits.given ?? 6;
    const index = from.summary.fpf[found.criterion]?.index;
    return (
      <div data-testid="chat-working" data-criterion={found.criterion} data-step={found.step?.id ?? "all"} data-source={preview ? "live" : "run"}>
        <h4>{found.step ? found.step.title : `The working: ${found.name}`}</h4>
        {/* a followed plate's answer does not scale with the load (ADR-0142): its failure index at the applied load, never a multiple of it */}
        {from.summary.followed && typeof index === "number"
          ? <p data-testid="chat-working-where">{index >= 1 ? "The first ply to fail" : "The ply closest to failing"} in {found.basis}: {found.chain.where}, failure index {printed(index)} at the applied load{found.step ? `, by ${found.name}` : ""}. With nonlinear geometry it does not scale with the load.</p>
          : <p data-testid="chat-working-where">The first ply to fail in {found.basis}: {found.chain.where}, at {printed(found.chain.factor)} times the applied loading{found.step ? `, by ${found.name}` : ""}.</p>}
        {answerOf(from)?.checked ? <p className="chat-note" data-testid="chat-checked">{answerOf(from)?.checked}</p> : null}
        {/* one step asked for: its title is the heading, so the step is not titled again */}
        <WorkingSteps chain={found.step ? { ...found.chain, steps: [found.step] } : found.chain} figures={figures} titled={!found.step} />
        <p className="chat-note" data-testid="chat-working-note">Inputs are shown to {figures} figures, results to 4.{preview ? ` ${previewSentence(from)}` : ""}</p>
        {found.step ? <Chips><button type="button" data-testid="chat-working-all" onClick={() => showWorking(`Show the working for ${found.name}`)}>The whole working</button></Chips>
          : found.others.length ? <Chips>{found.others.map((name) => <button key={name} type="button" onClick={() => showWorking(`Show the working for ${name}`)}>Working for {name}</button>)}</Chips> : null}
        {!sameResults(shown.fields, from) ? <p className="chat-note" data-testid="chat-working-stale">The setup has changed since: ask again.</p> : null}
      </div>
    );
  }

  /** An answer in words to a question of why (ADR-0102): its first sentence as the heading, the rest under it, and what it rests on in one
   * line with the theory sections by name folded under Details (amendment 1). */
  function whyMessage(entry: Extract<Entry, { kind: "why" }>): ReactNode {
    const lines = whyLines(entry.answer, entry.preview, entry.place, entry.older);
    const checked = lines.prose.length ? checkedBeside(entry.from, lines.prose) : null; // a verdict in a model's words has the page's line of what was checked (ADR-0099 amendment 23)
    return (
      <div data-testid="chat-why" data-answered={lines.prose.length ? "yes" : "no"} data-covered={entry.answer.covered ? "yes" : "no"} data-source={entry.preview ? "live" : "run"}>
        <h4 data-testid="chat-why-answer">{lines.heading}</h4>
        {lines.more.map((sentence, i) => <p key={i} data-testid="chat-why-sentence">{sentence}</p>)}
        <p className="chat-note" data-testid="chat-why-note">{lines.note}</p>
        {checked ? <p className="chat-note" data-testid="chat-checked">{checked}</p> : null}
        {lines.prose.length && lines.sources.length ? <details className="chat-details" data-testid="chat-why-sources"><summary>Details</summary>
          <p className="chat-note">Our theory pages: {lines.sources.join("; ")}.</p></details> : null}
        {lines.prose.length && workingOf(shown.fields) ? <Chips><button type="button" data-testid="chat-why-working" onClick={() => showWorking("Show the working")}>Show the working</button></Chips> : null}
      </div>
    );
  }

  /** What an element is and where one sits (ADR-0099 amendment 3): the count, the number and the centre are the fields' own, and where it
   * lies is by the package's own reading of the gauge section, and on a plate held by its supports of what they hold (`elementWhere`). */
  function elementMessage(entry: Extract<Entry, { kind: "element" }>): ReactNode {
    const { answer, from } = entry;
    const current = sameResults(shown.fields, from);
    const number = answer.label?.split(".").pop() ?? null;
    const sets = answer.sets.map((name) => setWords(name)).filter((words, i) => words !== answer.sets[i]);
    const where = elementWhere(answer, sets);
    return (
      <div data-testid="chat-element" data-element={answer.label ?? ""} data-where={answer.where ?? ""}>
        <h4>{number ? `Element ${number}` : "An element"}</h4>
        <p data-testid="chat-element-what">{number ? "One" : "Each is one"} of the {answer.count} small four-sided pieces the model is divided into, the mesh. Every ply's stresses and strains are worked out at each piece's centre.</p>
        {number && answer.centroid ? <p data-testid="chat-element-where">It sits at ({printed(answer.centroid[0])}, {printed(answer.centroid[1])} {from.labels.length}), {where}.</p>
          : <p className="chat-note">Click one on the model to see where it is.</p>}
        {number && answer.element !== null ? <Chips>
          <button type="button" disabled={!current} data-testid="chat-element-show" onClick={() => showPlace({ element: answer.element as number, ply: null, face: null })}>Show on the model</button>
          <button type="button" disabled={!current} data-testid="chat-element-stress" onClick={() => send(`stress at element ${number}`)}>Stress here</button>
        </Chips> : null}
      </div>
    );
  }

  /** Which ply fails first (ADR-0099 amendment 1), kept short: the ply as the heading, the loading and the verdict in one line, what it
   * rests on in one line of labels. Each criterion's row, where the gauge section is read and the earlier failure at a grip are folded
   * under "Details", as the answer card says them. */
  function failureMessage(entry: Extract<Entry, { kind: "failure" }>): ReactNode {
    const { found, from, preview, reader } = entry;
    const { answer, row } = found;
    const current = sameResults(shown.fields, from);
    const L = from.labels.length ?? "";
    const asked = entry.asked ?? "";
    const lines = failureLines(found, printed, asked);
    // "does it fail?" opens with Yes or No; a loading stated back wrongly is answered No; a margin asked for is said not to be worked out
    const verdict = entry.confirmed ? null : failureVerdict(asked, found, printed);
    const denied = !entry.confirmed && lines.confirmed !== null && contradictsFailure(asked, found, printed);
    const level = judged(asked, found, printed, entry.before); // no Yes, No or margin without the load and the factor it was judged at (ADR-0099 amendment 22)
    const margin = level.margin;
    const decides = decidesNote(asked, found); // "is it safe?": the verdict, and that the decision is the engineer's (ADR-0139)
    const reading = answer.basis === "gauge" ? from.summary.gauge_reading : null;
    const outside = answer.outside;
    const at = outside ? outsideWhere(outside, answer.basisWords) : null;
    const measure = criterionMeasure(answer, printed); // R of a linear answer; the failure index at the applied loading with nonlinear geometry
    return (
      <div data-testid="chat-failure" data-reader={reader} data-source={preview ? "live" : "run"} data-basis={answer.basis} data-criterion={row.criterion} data-fails={row.fails}>
        {entry.confirmed && lines.confirmed ? <><h4 data-testid="chat-failure-yes">Yes</h4>{level.first.map((line) => <p key={line} data-testid="chat-failure-level"><strong>{line}</strong></p>)}<p data-testid="chat-failure-loading"><strong>{lines.confirmed}</strong></p></>
          : denied ? <><h4 data-testid="chat-failure-no">No</h4>{level.first.map((line) => <p key={line} data-testid="chat-failure-level"><strong>{line}</strong></p>)}<p data-testid="chat-failure-loading"><strong>{lines.confirmed}</strong></p></>
          : verdict ? <><h4 data-testid="chat-failure-verdict">{verdict}</h4>{level.first.map((line) => <p key={line} data-testid="chat-failure-level"><strong>{line}</strong></p>)}
            <p data-testid="chat-failure-loading"><strong>{lines.headline}, {lines.loading.charAt(0).toLowerCase()}{lines.loading.slice(1)}</strong></p>
            {lines.applied ? <p className="chat-note" data-testid="chat-failure-applied">{lines.applied}</p> : null}</>
          : <><h4 data-testid="chat-failure-ply">{lines.headline}</h4>{level.first.map((line) => <p key={line} data-testid="chat-failure-level"><strong>{line}</strong></p>)}<p data-testid="chat-failure-loading"><strong>{lines.loading}</strong></p>
            {lines.applied ? <p className="chat-note" data-testid="chat-failure-applied">{lines.applied}</p> : null}</>}
        {row.held ? <p className="chat-note" data-testid="chat-failure-held">{row.held}</p> : null}
        {lines.notKnown ? <p className="chat-note studio-alert" role="status" data-testid="chat-failure-not-known">{lines.notKnown}</p> : null}
        {margin ? <p className="chat-note" data-testid="chat-failure-margin">{margin}</p> : null}
        {level.basis ? <p className="chat-note" data-testid="chat-failure-basis">{level.basis}</p> : null}
        <p className="chat-note" data-testid="chat-checked">{level.checked}</p>
        {decides ? <p className="chat-note" data-testid="chat-failure-decides">{decides}</p> : null}
        <p className="chat-note" data-testid="chat-failure-facts">{lines.facts.join(" · ")}{preview ? ` · ${previewNote(from)}` : ""}</p>
        {found.missing ? <p className="chat-note" data-testid="chat-failure-missing">{missingLine(found.missing)}</p> : null}
        {firstSolveOf(from) ? <p className="chat-note" data-testid="chat-first-solve">{firstSolveOf(from)}</p> : null}
        <details className="chat-details" data-testid="chat-failure-details"><summary>Details</summary>
          <div className="studio-table-scroll">
            <table className="studio-table studio-table-compact" data-testid="chat-failure-table">
              <thead><tr><th scope="col">Criterion</th><th scope="col" className="studio-num-head" data-testid="chat-failure-measure">{measure.head}</th><th scope="col">Ply</th><th scope="col">Verdict</th></tr></thead>
              <tbody>{answer.rows.map((r) => (
                <tr key={r.criterion} data-criterion={r.criterion} className={r.criterion === row.criterion ? "studio-earliest" : undefined}>
                  <th scope="row">{r.name}{r.earliest ? " (governs)" : ""}</th><td className="studio-num">{measure.of(r)}</td>
                  <td className="studio-text-cell">{r.ply} · {r.angle}°</td><td>{r.fails ? "fails" : "holds"}</td></tr>
              ))}</tbody>
            </table>
          </div>
          <p className="chat-note" data-testid="chat-failure-note">
            {measure.note}
            {reading ? ` Read at least ${printed(reading.stand_off)} ${L} from each tab line.` : ""}
            {outside && at ? ` ${at.where} ${answer.followed && outside.index !== null ? `the ${outside.name} failure index is ${printed(outside.index)}` : `${outside.name} is reached at ${printed(outside.factor)} ×`}, in ${plyWords(outside)}${at.singular ? "; that value grows with a finer mesh, so it is not the answer" : ""}.` : ""}
          </p>
        </details>
        <Chips>
          <button type="button" disabled={!current} data-testid="chat-failure-show" onClick={() => showPlace(failurePlace(row))}>Show on the model</button>
          {current && workingOf(from) ? <button type="button" data-testid="chat-failure-working" onClick={() => showWorking(`Show the working for ${row.name}`)}>Show the working</button> : null}
        </Chips>
        {!current ? <p className="chat-note">The setup has changed since: ask again.</p> : null}
      </div>
    );
  }

  /** Where a quantity is largest (ADR-0100), kept short (ADR-0099 amendment 2): one quantity as the heading with its value and a line of
   * labels; several as one row each. Each ply's own extreme, the elements and how the values are taken are folded under "Details"; a
   * largest value at a grip edge, or on a plate beside a held corner or at a held edge, is flagged in one line (`extremesNote`), since the
   * mesh sets it. */
  function extremesMessage(entry: Extract<Entry, { kind: "extremes" }>): ReactNode {
    const { answer, from, preview, reader } = entry;
    const current = sameResults(shown.fields, from);
    const [first] = answer.blocks;
    const single = answer.blocks.length === 1;
    const region = answer.region.replace(/^the /, "");
    const where = (row: ResultExtremes["blocks"][number]["rows"][number]) => `${row.label}${row.face ? `, ${row.face} face` : ""}`;
    const lines = single ? extremeLines(first, answer.region, resultUnit(from, first.column), printed) : null;
    const glance = [...(lines ? lines.facts : []), ...(preview ? [previewNote(from)] : [])];
    const extremeCaution = comparisonNote(answer.blocks.map((b) => b.column));
    return (
      <div data-testid="chat-extremes" data-reader={reader} data-source={preview ? "live" : "run"} data-region={answer.region}>
        {entry.verdict ? <h4 data-testid="chat-value-verdict">{entry.verdict}</h4> : null}
        {lines ? (entry.verdict ? <p data-testid="chat-extreme"><strong>{lines.headline}</strong></p> : <h4 data-testid="chat-extreme">{lines.headline}</h4>)
          : <h4>Largest in {answer.region}</h4>}
        {lines ? null : (
          <div className="studio-table-scroll">
            <table className="studio-table studio-table-num studio-table-compact" data-testid="chat-extremes-table">
              <thead><tr><th scope="col">Quantity</th><th scope="col">Value</th><th scope="col">Ply</th></tr></thead>
              <tbody>{answer.blocks.map((b) => {
                const r = b.rows[b.best];
                return (
                  <tr key={b.column} data-column={b.column}><th scope="row">{capital(extremeWords(b.column, b.sense))}</th>
                    <td>{printed(r.value)}{resultUnit(from, b.column) ? ` ${resultUnit(from, b.column)}` : ""}</td>
                    <td className="studio-text-cell">{r.ply} · {r.angle}°</td></tr>
                );
              })}</tbody>
            </table>
          </div>
        )}
        {glance.length ? <p className="chat-note" data-testid="chat-extreme-facts">{glance.join(" · ")}</p> : null}
        {extremesNote(answer) ? <p className="chat-note" data-testid={answer.atGrip ? "chat-extremes-grip" : "chat-extremes-held"}>{extremesNote(answer)}</p> : null}
        {extremeCaution ? <p className="chat-note" data-testid="chat-extremes-caution">{extremeCaution}</p> : null}
        {firstSolveOf(from) ? <p className="chat-note" data-testid="chat-first-solve">{firstSolveOf(from)}</p> : null}
        <details className="chat-details" data-testid="chat-extremes-details"><summary>Details</summary>
          <div className="studio-table-scroll">
            {single ? (
              <table className="studio-table studio-table-num studio-table-compact" data-testid="chat-extremes-table">
                <thead><tr><th scope="col">Ply</th><th scope="col">{RESULT_COLUMNS[first.column].symbol}{resultUnit(from, first.column) ? <><br /><span className="studio-muted">{resultUnit(from, first.column)}</span></> : null}</th>
                  <th scope="col">Element</th></tr></thead>
                <tbody>{first.rows.map((r, i) => (
                  <tr key={r.ply} data-ply={r.ply} className={i === first.best ? "studio-earliest" : undefined}><th scope="row">{r.ply} · {r.angle}°</th><td>{printed(r.value)}</td><td>{where(r)}</td></tr>
                ))}</tbody>
              </table>
            ) : (
              <table className="studio-table studio-table-compact" data-testid="chat-extremes-places">
                <thead><tr><th scope="col">Quantity</th><th scope="col">Element</th><th scope="col">Tied plies</th></tr></thead>
                <tbody>{answer.blocks.map((b) => (
                  <tr key={b.column} data-column={b.column}><th scope="row">{capital(extremeWords(b.column, b.sense))}</th><td>{where(b.rows[b.best])}</td>
                    <td className="studio-text-cell">{b.tied.length ? b.tied.join(", ") : "–"}</td></tr>
                ))}</tbody>
              </table>
            )}
          </div>
          <p className="chat-note" data-testid="chat-extremes-note">{capital(region)}: {answer.elements} elements read. {answer.note}</p>
        </details>
        <Chips>
          <button type="button" disabled={!current} data-testid="chat-extremes-show" onClick={() => showPlace(placeOf(answer))}>Show on the model</button>
        </Chips>
        {!current ? <p className="chat-note">The setup has changed since: ask again.</p> : null}
      </div>
    );
  }

  function render(entry: Entry, latestCheck: number | undefined): ReactNode {
    // while an imported model or a past run has the stage, the chat shows the conversation about it alone: the project's own cards (its
    // questions, checks, runs and proposals) and what was said before wait behind it, since their buttons would act on the project, not on
    // what is shown (ADR-0109 amendment 1)
    if (shown.readOnly && (!entry.stage || (entry.role === "assistant" && PROJECT_KINDS.has(entry.kind)))) return null;
    if (entry.role === "kept") return <KeptEntryView key={entry.id} kept={entry.kept} />;
    if (entry.role === "user") return <div className="chat-user" key={entry.id} data-entry={entry.id}>{entry.text}</div>;
    let content: ReactNode;
    if (entry.kind === "ask") {
      const q = QUESTIONS[entry.step];
      const isLive = entry.id === active && !checking;
      // an open-hole coupon's size has its hole (ADR-0089 amendment 9)
      const text = entry.step === "geometry" && form.test === OPEN_HOLE_TEST ? "Length runs along the load, e.g. “300 x 36 mm, 50 mm tabs, 6 mm hole”." : q.text;
      content = <div data-step={entry.step} data-testid={isLive ? "chat-question" : undefined}><h4>{q.title}</h4>{isLive && text ? <p>{text}</p> : null}{askWidget(entry.step, isLive)}</div>;
    } else if (entry.kind === "text") content = <div className={entry.tone === "problem" ? "chat-problem" : undefined}>{entry.title ? <h4>{entry.title}</h4> : null}{entry.body}</div>;
    else if (entry.kind === "check") content = checkMessage(entry.answer, entry.id === latestCheck && checked === entry.answer, entry.asked,
      entries.some((e) => e.role === "assistant" && e.kind === "result" && e.id > entry.id), entry.unused);
    else if (entry.kind === "job") content = job?.job_id === entry.job ? <ChatRun job={job} /> : <p className="chat-note">An earlier run.</p>;
    else if (entry.kind === "values") content = valuesMessage(entry);
    else if (entry.kind === "extremes") content = extremesMessage(entry);
    else if (entry.kind === "why") content = whyMessage(entry);
    else if (entry.kind === "failure") content = failureMessage(entry);
    else if (entry.kind === "element") content = elementMessage(entry);
    else if (entry.kind === "working") content = workingMessage(entry);
    else if (entry.kind === "switch") {
      content = <SwitchAsk target={entry.target} kept="coupon" onGo={() => onSwitch?.(entry.target, entry.carried)}
        onStay={() => add({ role: "assistant", kind: "text", title: "Staying here", body: <p>Your coupon is as it was.</p> })} />;
    }
    else if (entry.kind === "plan") {
      const id = entry.id, said = entry.said;
      content = <PlanCard flow={entry.flow} onFlow={(update) => updateFlow(id, update)} onApprove={() => void approvePlanOf(id)}
        onEdit={() => editPlan(id, entry.flow.plan.ask)} onPlanAgain={() => void planFor(null, entry.flow.plan.ask, planCase(entry.flow.plan)?.done.slice(0, -1))}
        onUsual={() => send(said, true)} onRun={() => { // the next case of a sentence of several, once this one has run (ADR-0144 amendment 5)
          const of = planCase(entry.flow.plan);
          if (of?.next) void planFor(null, entry.flow.plan.ask, of.done);
        }} />;
    }
    else if (entry.kind === "request") {
      const id = entry.id, said = entry.said, ask = entry.request.ask;
      content = <StageCard request={entry.request} problem={entry.problem} approved={entry.approved} changing={changing?.id === id ? changing.n : null} onKeep={() => setChanging(null)} planOf={(stage) => (entry.flows[stage.n] ? (
        <PlanCard flow={entry.flows[stage.n]} onFlow={(update) => updateFlow(id, update, stage.n)} onApprove={() => void approvePlanOf(id, stage.n)}
          onEdit={() => beginChange(id, stage.n)} onPlanAgain={() => void planFor(null, ask)} onUsual={() => send(said, true)}
          onRun={() => { // a stage's plan of one case of several plans the next case below, once it has run, as a plan alone does (ADR-0191 amendment 31)
            const plan = entry.flows[stage.n]?.plan;
            const of = plan ? planCase(plan) : null;
            if (plan && of?.next) void planFor(null, plan.ask, of.done);
          }}
          stage={{ agents: stage.stepAgents, onEnded: () => void closeStage(id, stage.n) }} />
      ) : null)} />;
    }
    else if (entry.kind === "suggestion") {
      const id = entry.id;
      content = <SuggestionCard lines={suggestionLines(entry.answer, printed)} checked={entry.checked} status={entry.status}
        onApply={() => applySuggestion(id)} onIgnore={() => setSuggestion(id, "ignored")} />;
    }
    else if (entry.kind === "proposal") {
      content = <ProposalCard lines={proposalLines(entry.answer, entry.stopped)} conditions={entry.answer.conditions} question={entry.answer.question}
        note={entry.gone?.length ? leftBlank(entry.gone) : undefined}
        dropped={entry.answer.dropped.map((d) => ({ ...d, key: labelOf(d.key, unitsOf(form)).replace(/ \([^)]*\)$/, "") }))}
        unread={resultOnceSolved(entry.suggest ? suggestionOnApply(unreadLines(entry.answer.unread)) : plateLater(unreadLines(entry.answer.unread), entry.answer, form),
          entry.asked ?? null)}
        onApply={(ticked) => {
          const before = formRef.current.test;
          const applied = applyProposals(entry.answer, ticked, entry.gone !== undefined);
          if (applied && entry.suggest) void suggestFor(null, applied);
          // a message that made the coupon a plate is read again on the plate, whose edges and face can now hold what it says (ADR-0088 amendment 9)
          else if (applied && entry.said && before !== PLATE_TEST && applied.form.test === PLATE_TEST) void readOnPlate(entry.said);
        }} />;
    }
    else content = resultMessage(entry.job);
    // whoever chose or worded the answer, the page's patterns or a model, the case it was solved for is said under it by code
    const from = "from" in entry ? entry.from : entry.kind === "result" && job?.job_id === entry.job ? fields : null;
    const solvedFor = from ? solvedForFields(from) : null;
    // and its loading and load open the answer, but for a verdict, whose heading says them (ADR-0099 amendment 20)
    const headed = entry.kind === "failure" && !entry.confirmed && !contradictsFailure(entry.asked ?? "", entry.found, printed) ? failureVerdict(entry.asked ?? "", entry.found, printed) : null;
    const opening = !from || entry.kind === "result" || (entry.kind === "text" && entry.pulled) ? null : caseSentence(from, printed, headed);
    return (
      <div className="chat-assistant" key={entry.id} data-entry={entry.id}>
        <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
        <div>{opening ? <p data-testid="chat-case">{opening}</p> : null}{content}{solvedFor ? <p className="chat-note" data-testid="chat-solved-for">{solvedFor}</p> : null}
          {solvedFor && unrun.length && sameResults(shown.fields, from ?? null) ? <p className="chat-note" data-testid="chat-not-run">{notRunLine(unrun)}</p> : null}
          {solvedFor && refused.length && sameResults(shown.fields, from ?? null) ? <p className="chat-note" data-testid="chat-refused">{refusedLine(refused)}</p> : null}</div>
      </div>
    );
  }

  // rows set in words that the page's run leaves out (ADR-0144 amendment 42): a waiting plan's on the setup it would leave, the rest on the setup as it is
  const plans = entries.flatMap((e) => (e.role !== "assistant" ? [] : e.kind === "plan" ? [e.flow] : e.kind === "request" ? Object.values(e.flows) : []));
  const waiting = rowsSet(plans.filter((f) => f.stage === "proposed" || f.stage === "approving").flatMap((f) => f.plan.steps));
  const inWords = Object.assign({}, ...entries.map((e) => (e.role === "assistant" && e.kind === "proposal" ? couponRowsFrom(e.answer.proposals).rows : {})), rowsSet(plans.filter((f) => f.stage === "approved").flatMap((f) => f.plan.steps)), waiting) as StudioForm;
  const setup = { ...form, ...waiting }, unsentLine = notSentWarning(notSent(inWords, setup, valuesOf(setup)), setup), unsent = unsentLine ? [unsentLine] : [];

  const latestCheck = [...entries].reverse().find((e) => e.role === "assistant" && e.kind === "check")?.id;
  const plateNow = (allTests || plates) && form.test === PLATE_TEST; // the page reads a plain sentence itself (ADR-0101 amendment 4)
  const onPlateNow = plateNow && !!model?.proposes; // looser words are read by a model only
  // strengths of an earlier ply that an own ply still holds, on the setup and on the one a waiting plan would leave (lib/ply-strengths.ts)
  const waitingRows = Object.fromEntries(entries.flatMap((e) => (e.role !== "assistant" ? [] : e.kind === "plan" ? [e.flow] : e.kind === "request" ? Object.values(e.flows) : []))
    .filter((f) => f.stage === "proposed" || f.stage === "approving")
    .flatMap((f) => f.plan.steps.flatMap(({ change: c }) => (c?.action === "row" && typeof c.key === "string" && (typeof c.value === "string" || typeof c.value === "number") ? [[c.key, String(c.value)]] : []))));
  const plyWarning = strengthsKeptWarning(versions.list, form, waitingRows);
  const hereNow = plateNow ? here() : [];
  return (
    <section className="chat-pane" aria-label="FEA assistant" data-testid="coupon-chat" ref={talk}>
      <div className="chat-pane-top">
        <span><span className="status-dot" /> FEA assistant <span className="chat-tag" data-testid="chat-kind">{TARGET_TITLES.coupon}</span></span>
        <span>
          {allTests && !shown.readOnly ? <button type="button" className="chat-link" onClick={() => openPanel("advanced")}><TableProperties size={13} /> All inputs</button> : null}
          {shown.readOnly ? null : <Slot name="tools" here><button type="button" className="icon-button cv-tool" aria-label="Start a new coupon" title="Start a new coupon" onClick={startOver}><RotateCcw size={14} /></button></Slot>}
        </span>
      </div>
      <div className="chat-scroll" ref={body} aria-live="polite" aria-relevant="additions">
        {entries.map((e) => render(e, latestCheck))}
        {reading ? <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span><div><p className="chat-typing" data-testid="chat-reading">Reading your message…</p></div></div> : null}
        {planning ? <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span><div><p className="chat-typing" data-testid="chat-planning">Planning the steps…</p></div></div> : null}
        {suggesting ? <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span><div><p className="chat-typing" data-testid="chat-suggesting">Looking for one change to try…</p></div></div> : null}
        {checking && !shown.readOnly ? <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span><div><p className="chat-typing">Checking the setup…</p></div></div> : null}
        {/* on the tension screen the rail says an outage, once (audit fea-run-48); every other problem is said here */}
        {problem && (allTests || problem !== ANALYSIS_UNAVAILABLE) ? <p className="studio-alert" role="alert">{problem}</p> : null}
      </div>
      {plyWarning ? <div className="studio-alert" role="alert" data-testid="ply-strengths-warning"><p>{plyWarning}</p></div> : null}
      {plateNow && picked !== null && hereNow.length ? (
        <p className="chat-note chat-here" data-testid="chat-here">“Here” is the element you clicked: {hereNow.map((r) => r.name).join(", ")}.</p>
      ) : null}
      <StandingWarning lines={unsent} />
      <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
        <textarea ref={composer} aria-label="Message the coupon assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
          placeholder={changing ? `Say what to change in stage ${changing.n}` : shown.imported ? "Ask about this model’s results, e.g. “where is the stress highest?”" : shown.past ? "Ask about this run’s results, e.g. “which ply fails first?”" : plateNow ? "Hold or load a region, e.g. “fix the left edge” or “10 kN in tension on the top edge”" : "Describe the coupon or one change, e.g. “make it [0/90]2s”"}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
        <div className="composer-footer">
          <span className="chat-note">Enter to send · “check” · “run” · “start over”</span>
          <button className="send-button" type="submit" disabled={!input.trim()} aria-label="Send message"><ArrowUp size={18} /></button>
        </div>
      </form>
    </section>
  );
}

/** The run in the conversation: one line, the state in a word and a stopped run's plain reason; the steps are on the results card under the model (ADR-0134). */
function ChatRun({ job }: { job: JobStatus }) {
  const problem = runProblem(job);
  return (
    <div data-testid="chat-job" data-state={job.state}>
      <h4>Analysis: {runHeadline(job)}</h4>
      {problem ? <p className="chat-problem">{problem}</p> : isActive(job.state) ? <p className="chat-note">Progress is shown in the card at the foot of the page.</p> : null}
    </div>
  );
}

/** The coupon in a few fields, as stated so far: the strip above the workspace's stage. `fallback` names what a blank field will be. */
export function CouponSpec({ form, fallback = {} }: { form: StudioForm; fallback?: Record<string, string> }) {
  const lines = couponLines(form);
  return (
    <dl className="chat-spec" data-testid="chat-spec">
      {lines.map(([k, v]) => <div key={k} data-filled={v || fallback[k] ? "yes" : "no"}><dt>{k}</dt><dd>{v || fallback[k] || "–"}</dd></div>)}
    </dl>
  );
}

function LayupInput({ needThickness, form, allTests, onApply }: { needThickness: boolean; form: StudioForm; allTests: boolean; onApply: (notation: string, rows: StudioForm) => void }) {
  const length = unitLabels(unitsOf(form)).length;
  const [text, setText] = useState(() => layupNotation(form));
  const [thickness, setThickness] = useState(form.ply_thickness ?? "");
  const [error, setError] = useState("");
  return (
    <form className="chat-inline" onSubmit={(e) => {
      e.preventDefault();
      const layup = parseLayup(text);
      if (!layup) { setError("Use the form [45/0/-45/90]s, [0/90]2s or [±45]2s (up to 16 plies)."); return; }
      // a layup that bends as it is pulled waits while the list is closed, in the setup check's words (ADR-0089 amendment 4, audit repository-2)
      if (!allTests && isUnsymmetricLayup(layup)) { setError(ENABLED.unsymmetric ?? "Use a layup that reads the same from both faces."); return; }
      if (needThickness && !thickness.trim()) { setError("Enter the cured ply thickness too."); return; }
      onApply(text.replace(/\s+/g, ""), { ...layupRows(layup), ...(needThickness ? { ply_thickness: thickness.trim() } : { ply_thickness: "" }) });
    }}>
      <input type="text" aria-label="Layup" placeholder="[45/0/-45/90]s" value={text} onChange={(e) => { setText(e.target.value); setError(""); }} autoComplete="off" />
      {needThickness ? <input type="text" aria-label={`Cured ply thickness (${length})`} placeholder={`ply thickness, ${length}`} inputMode="decimal" value={thickness}
        onChange={(e) => { setThickness(e.target.value); setError(""); }} className="chat-small-input" /> : null}
      <button type="submit" className="chat-primary">Use layup</button>
      {error ? <span className="chat-error" role="alert">{error}</span> : null}
    </form>
  );
}
