/** The question banks of the assistant (ADR-0121): how a bank is read, what is on the page when a question is asked, and what the page
 * answers, in the words and numbers the chat shows. The banks are the JSON files beside this one; `tests/assistant-questions.test.ts`
 * holds the page to them, `api/tests/test_assistant_questions.py` the theory search, and `mcp-server/tests/test_questions.py` the MCP
 * server's tools. Nothing here computes a result: every number is read from the stored results the browser tests use. */
import { readdirSync, readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { join } from "node:path";
import { clickedPlace, type ClickedPlace } from "../../lib/part-clicks";
import type { PartDrawing, PartMap } from "../../lib/studio-api";
import type { Fields, GeneralAnswer, ProposalAnswer, ResultAnswer, ResultReading } from "../../lib/studio-api";
import { ASKING, askedOfResult, asksUnread, modelAsksResults, resultOnceSolved, routeMessage, ROUTES, type ChatRoute, type ChatState, type RouteName } from "../../lib/chat-route";
import { aboutAnswer, checkTitle, unreadWords, unusedLine } from "../../lib/chat-about";
import { otherCaseLines, solvedCase } from "../../lib/other-case";
import { caseSentence, solvedForFields } from "../../lib/solved-for";
import { modelFileAnswer } from "../../lib/model-file";
import { EMPTY_PART_SETUP, MODEL_FILE_LABELS, readImportedPull, type ImportedPull } from "../../lib/studio-api";
import { answerResultQuestion, comparisonNote, describeElement, elementWhere, extremeLines, extremesNote, RESULT_COLUMNS, questionFrom, resultOffer, resultUnit, thresholdVerdict, valueLines, type ResultQuestion } from "../../lib/result-question";
import { confirmsFailure, contradictsFailure, decidesNote, failureAnswer, failureLines, failureVerdict, judged, missingLine, wayAnswer } from "../../lib/result-failure";
import { answerOf as heldAnswerOf } from "../../lib/studio-answer";
import { summaryAnswer } from "../../lib/result-summary";
import { readQa } from "../../lib/plan-qa";
import { NO_RESULT_TRUST, trustAnswer, trustOf } from "../../lib/trust-answer";
import { isConditionOrLoad, termLines } from "../../lib/fea-terms";
import { workingFor } from "../../lib/result-working";
import { applyMessage, unitsNamed } from "../../lib/studio-chat";
import { blankForm, exampleForm, followedRow, OPEN_HOLE_TEST, PLATE_TEST, withTest, type StudioForm } from "../../lib/studio-form";
import { TOW_TEST } from "../../lib/studio-tow";
import { followedAnswer } from "../../lib/followed-ask";
import { printed } from "../../lib/studio-colors";
import { couponOffer, plateLater, plateLines, plateOffer, proposalLabel, proposalNote, unreadLines } from "../../lib/proposals";
import { planCase } from "../../lib/plan-steps";
import { factsOf, generalLines, headed, readAt, whyLines } from "../../lib/result-why";
import { emptyPlate, plateValues } from "../../lib/studio-plate";
import { ownWords, plateFromCoupon, readPlateEdit } from "../../lib/plate-edits";
import { bannedIn, customerText, setWords } from "../../lib/studio-copy";
import { routeStart, START_ROUTES, TARGET_TITLES, type StartRoute } from "../../lib/work-intent";
import { privateAnswerOnStart } from "../../lib/chat-private";
import { ASKED_KINDS, PART_TITLE } from "../../lib/workspaces";
import { hasWork, newProject } from "../../lib/project-store";
import { routeWingAsk, wingAnswer, workingAgain, WING_ROUTES, type WingAsk, type WingSaid } from "../../lib/wing-chat";
import { repairAnswer, REPAIR_ROUTES, routeRepairAsk, type RepairAsk, type RepairHeld, type RepairSaid } from "../../lib/repair-chat";
import { jointAnswer, jointHelp, jointPlaceAnswer, JOINT_ROUTES, routeJointAsk, withPlaceAsked, type JointAsk } from "../../lib/joint-chat";
import type { JointReport, JointTable } from "../../lib/joint";
import { asksWhy, type BoltedTable } from "../../lib/bolted";
import { asksWhy as scarfAsksWhy, type ScarfTable } from "../../lib/scarf";
import { COUNTED } from "../../lib/scarf-factors";
import { NO_JOINT } from "../../lib/joint-card";
import { viewAsked } from "../../lib/work-view";
import { NO_REPAIR, withStated } from "../../lib/repair-card";
import { EMPTY_REPAIR } from "../../lib/repair";
import { safetyAsked, type RepairSafety } from "../../lib/repair-factor";
import { readRepairSuggestion, repairSuggestionLines, type RepairSuggestion } from "../../lib/repair-suggestion";
import { readWingSuggestion, wingSuggestionLines, type WingSuggestion } from "../../lib/wing-suggestion";
import { CAD_ROUTES, cadAnswer, routeCadAsk, type CadAsk } from "../../lib/cad-chat";
import { readShapeMap, type ShapeMap } from "../../lib/cad-shape";
import { readWingShapeMap, type WingShapeMap } from "../../lib/cad-wing";
import { routeWingCadAsk, wingCadAnswer, WING_CAD_ROUTES, type WingCadAsk } from "../../lib/cad-wing-chat";
import { readRepairShapeMap, type RepairShapeMap } from "../../lib/cad-repair";
import { repairCadAnswer, REPAIR_CAD_ROUTES, routeRepairCadAsk, type RepairCadAsk } from "../../lib/cad-repair-chat";
import type { WingDescription, WingReport } from "../../lib/wing";
import { draftFaults, planFaults, planHeading, planSeen, type DraftWant, type PlanSeen, type PlanWant } from "./plan-faults";
import { routeWorkspace, WORKSPACE_ROUTES, type WorkspaceAsk } from "../../lib/draft";
import { PART_ROUTES, readPartAsk, type PartAsk } from "../../lib/part-chat";
import { partPlanAnswer } from "../../lib/part-page";
import type { PartResult } from "../../lib/studio-api";
import { firstSolveNote, importedPullAnswer, progressiveWords, pullState } from "../../lib/part-progressive";
import { asksSuggestion, NO_RESULT_YET, readSuggestion, suggestionLines, suggestionOnApply, type Suggestion } from "../../lib/result-suggestion";
import { refusalLines } from "../../lib/plan-kinds";

export const FOLDER = "tests/assistant-questions";

/** The kind of question, which sets the shape of a good answer (the `chat-answer-quality` skill, criterion 1). */
export const KINDS = ["value", "which", "yes-no", "what-is", "why", "change", "command", "off-topic"] as const;
/** How it is typed: as written in a manual, with typos, a fragment that leans on the message before, loose words a model must read, another
 * program's words, units, or a bare word or two. */
export const STYLES = ["plain", "typo", "fragment", "loose", "jargon", "units", "terse"] as const;
/** What is on the page when it is asked. */
export const PAGES = ["blank", "setup", "ready", "results", "hole-settled", "hole-unsettled", "bend-settled", "bend-unsettled", "bend-unsymmetric", "imported", "imported-pull", "past", "plate", "plate-ksi", "plate-results", "plate-linear", "plate-followed", "plate-shear", "plate-settled", "plate-corner", "start", "wing", "wing-caps",
  "repair", "repair-solved", "repair-external", "repair-bond", "repair-plies", "repair-settled", "repair-thin-bond", "repair-middle-break", "repair-middle-whole", "repair-wide-hole", "repair-unbalanced", "repair-range", "repair-past-limit", "repair-pushed", "cad-new", "cad", "cad-sized", "cad-plate", "cad-tabs", "cad-open-hole", "cad-wing",
  "cad-repair", "cad-repair-external", "workspace", "part", "hole-results", "own-ply", "joint", "joint-new", "repair-new", "bolted", "bolted-new", "scarf", "scarf-new"] as const;
/** Every way a message is answered: the coupon chat's routes (`lib/chat-route.ts`), then those of the FEA assistant of a blank project
 * (page "start", `routeStart` in `lib/work-intent.ts`, ADR-0124), then the wing's chat (pages "wing" and "wing-caps", `readWingAsk` in
 * `lib/wing-chat.ts`, ADR-0128), then the repair's chat (pages "repair", "repair-solved" with its slice solved, "repair-external" and
 * "repair-bond" with its bond followed until it lets go, ADR-0140, and "repair-plies" with the repair carried until its plies and its bond
 * cannot hold the load, on two meshes, ADR-0141, and "repair-settled" the same settled on three, ADR-0141 amendment 7, and
 * "repair-thin-bond" one mesh too coarse for the bond's crack, no break begun, amendment 10, "repair-middle-break" a stored run's break over the middle of the hole, amendment 15, "repair-middle-whole" the same break in a run
 * that carried the whole slice from it, amendment 16, "repair-wide-hole" a hole so wide that the whole
 * panel sets the load, amendment 13, "repair-unbalanced" a laminate the runs to failure do not follow, amendment 12, and "repair-range" a patch on top whose adhesive's
 * fracture energy in shear is stated from a low to a high, amendment 14; `readRepairAsk` in `lib/repair-chat.ts`, ADR-0136), then the CAD assistant (pages
 * "cad-new" with no part started, "cad" a coupon just started, "cad-sized" a coupon with its plies and the sizes the standard chose,
 * "cad-plate" a flat plate, "cad-tabs" a coupon with bonded tabs and "cad-open-hole" an open-hole coupon (ADR-0089 amendment 9);
 * `routeCadAsk` in `lib/cad-chat.ts`, ADR-0149), then the wing's CAD assistant (page "cad-wing", the example wing; `routeWingCadAsk` in
 * `lib/cad-wing-chat.ts`, ADR-0156), then the repair's CAD assistant (pages "cad-repair", the flush example, and "cad-repair-external",
 * the example bonded on top; `routeRepairCadAsk` in `lib/cad-repair-chat.ts`, ADR-0157), then the workspace's start box (page "workspace",
 * `routeWorkspace` in `lib/draft.ts`: a part and more drafted first with a model reading, ADR-0163). Page "part", a part read from a STEP
 * file, plans every message with the API, a model reading or not (ADR-0171, ADR-0172), but a question of rules or theory, which its
 * chat answers from our reference pages (`part-reference`, `readPartAsk` in `lib/part-chat.ts`, ADR-0127 amendment 1): its questions name
 * the route, the part they are asked on (`part`) and the setup the page holds (`setup`); a planned one is sent to `POST /v1/part-plans`
 * as the page sends it (ADR-0121 amendment 12), and the sections a question of the pages must find are pinned by `sections`. The site
 * check does not ask them: it has no STEP file to drop on the page (`NOT_OFFERED` in `scripts/site-check/plan.ts`). Page "joint", the
 * bonded joint's page with its example (ADR-0184), plans a sentence with the API where a model reads (`joint-plan`, sent to
 * `POST /v1/workspace/joint-plans` with the joint the page holds) and answers a question of the result by its own patterns
 * (`routeJointAsk` in `lib/joint-chat.ts`, amendment 2). Page "joint-new" is the same page with no joint stated, as a conversation about
 * one opens (amendment 31), and page "repair-new" the repair's with no repair stated (ADR-0136 amendment 10). Page "bolted", the
 * bolted joint's conversation holding four rows of bolts, and "bolted-new" with none stated (ADR-0236), plan every sentence with the API where a
 * model reads (`bolted-plan`) but a question of why, which our pages answer; with no model they say that nothing is read (`bolted-unread`).
 * Pages "scarf" and "scarf-new" are the flush scarf's, with one held and with none (ADR-0243 amendment 3): the bolted joint's way, `scarf-plan`
 * and `scarf-unread`. */
export const ALL_ROUTES = [...ROUTES, ...START_ROUTES, ...WING_ROUTES, ...REPAIR_ROUTES, ...CAD_ROUTES, ...WING_CAD_ROUTES, ...REPAIR_CAD_ROUTES,
  ...WORKSPACE_ROUTES, ...PART_ROUTES, ...JOINT_ROUTES, "joint-view", "bolted-plan", "bolted-unread", "scarf-plan", "scarf-unread"] as const;
/** The orchestrator's two calls (ADR-0191 amendment 1): a sentence listed as stages of agents ("stages"), and what a stage that waited
 * on a result does once it is there ("next"). No page takes them until the stage card is in the workspace, so they are no route of
 * `ALL_ROUTES` yet and their bank waits; `api/tests/test_orchestrator_bank.py` and the real-model run read it meanwhile. */
export const ORCHESTRATOR_ROUTES = ["stages", "next"] as const;
/** The Report agent's call (ADR-0192): a report of a project written from its runs, with what the engineer asked of it. No page asks
 * for one until the report view is in the workspace, so its bank waits; `api/tests/test_report_bank.py` and the real-model run read it. */
export const REPORT_ROUTES = ["report"] as const;
/** The start of a part from words (ADR-0206 amendment 1): a whole problem with no file read for the shape of its part. A route of its
 * own bank until the start box sends a statement there; `api/tests/test_part_start_bank.py` and the real-model run read it meanwhile. */
export const PART_START_ROUTES = ["start"] as const;
/** The Verification agent's one call (ADR-0221): a sentence that states what a part's result should read, read into a pass rule. Its
 * bank waits like the Report agent's; `api/tests/test_verification_bank.py` and the real-model run read it meanwhile. */
export const VERIFICATION_ROUTES = ["target"] as const;
/** The Optimization agent's study of a named size of a part that is a library design (ADR-0224 amendment 1): a sentence read into the
 * size, its values and the rules each must pass. The orchestrator gives it its stage, so its bank waits like the Verification agent's;
 * `api/tests/test_size_study_bank.py` and the real-model run read it meanwhile. */
export const STUDY_ROUTES = ["study"] as const;
/** The Reader's one call (ADR-0232): a plate or laminate problem stated in words, read into fields an engineer confirms. Its bank waits
 * until the start box sends a statement there. */
export const READING_ROUTES = ["read"] as const;
export type AnyRoute = (typeof ALL_ROUTES)[number] | (typeof ORCHESTRATOR_ROUTES)[number] | (typeof REPORT_ROUTES)[number] | (typeof PART_START_ROUTES)[number]
  | (typeof VERIFICATION_ROUTES)[number] | (typeof STUDY_ROUTES)[number] | (typeof READING_ROUTES)[number];

export type Kind = (typeof KINDS)[number];
export type Style = (typeof STYLES)[number];
export type Page = (typeof PAGES)[number];

/** What a good answer holds, checked on the page's own answer (with no model reading). */
export type Expected = {
  /** The answer's kind: values, extremes, ask, refused, failure, element, term, working, rows, redirect, said. */
  kind?: string;
  /** The heading, exactly. */
  heading?: string;
  /** How the heading opens: "Yes" or "No" for a yes-or-no question (criterion 1). */
  opens?: string;
  /** Words the answer says somewhere (heading or lines), each as written. */
  says?: string[];
  /** Words it never says. */
  never?: string[];
  /** Rows of the setup the message changes, by key, as the form holds them. */
  rows?: Record<string, string>;
  /** The term of the glossary it answers with (ADR-0110). */
  term?: string;
  /** The criterion of a failure answer or of the working. */
  criterion?: string;
  /** The step of the working shown, by its id ("stress", "strain", "criterion", "loading"), or "all" for the whole working. */
  step?: string;
  /** The plies and the quantities a value answer reads. */
  plies?: number[];
  columns?: string[];
  /** The element a value or element answer names, by its number. */
  element?: string;
  /** Whether the answer marks its place on the model: a "Show on the model" tap under it, or the place picked on the 3D view as it is
   * given (ADR-0121 amendment 17). */
  marks?: boolean;
  /** A failure answer that confirms the engineer's own statement of it ("Yes"). */
  confirmed?: boolean;
  /** The change of plies a wing's message is read into (ADR-0128), or the change a repair's message is (ADR-0136), as the engine's
   * form takes it. */
  change?: Record<string, unknown>;
  /** The sweep a repair's message is read into (ADR-0136), as the engine's form takes it. */
  sweep?: Record<string, unknown>;
  /** A plate's supports and loads after the message, as the API takes them (ADR-0101 amendment 4): each list given is the whole list. */
  plate?: { supports?: unknown[]; loads?: unknown[] };
};

export type StagesWant = { state: "staged" | "question"; list?: { agents: string[]; from_result: boolean; carries?: string[]; leaves?: string[] }[] };
/** What a real model should read the question as (the real-model run, `scripts/assistant-live.py`). */
export type Live = {
  /** A question of the results, read into the typed request (ADR-0100). */
  request?: { kind: "values" | "extreme" | "failure" | "place" | "none"; quantities?: string[]; plies?: number[]; element?: number | null; sense?: string | null;
    /** For `place` (ADR-0181 amendment 1): the place and quantity in the fea package's words, as the API's guard writes them. */
    place?: Record<string, unknown>; quantity?: string };
  /** Rows of the setup the model proposes, by key, value as written (ADR-0088). */
  proposals?: Record<string, string>;
  /** A plate's supports or loads it proposes, by region (ADR-0101). */
  plate?: { supports?: string[]; loads?: string[] };
  /** Whether the theory pages hold the reason (ADR-0102). */
  covered?: boolean;
  /** The kind of FEA work a model's answer on the start page offers to set up, or "none" (ADR-0124). */
  start?: "coupon" | "none";
  /** The plan a sentence of a change and a run is made into (ADR-0144): its state, steps, rows, regions and words (`plan-faults.ts`). */
  plan?: PlanWant;
  /** The first draft a sentence of a part and more is made into (ADR-0163): its state, template, changes and FEA's words (`plan-faults.ts`). */
  draft?: DraftWant;
  /** Anything else the judge should hold the answer to, in words. */
  judge?: string;
  /** The shape a whole problem with no file states (route "start", `scripts/part_start_bank.py`): proposed with the drawn part's
   * description, a question back, or refused with the words listed as not read. `steps` is the plainest answer that meets it and
   * `leaves` spans that are no size of the shape. */
  shape?: { state: "proposed" | "question" | "refused"; steps?: { tool: string; quote: string; args: Record<string, unknown> }[];
    /** a part the library holds a design of (ADR-0215): the design's id and each size the statement gives, in the design's unit */
    design?: string; sizes?: Record<string, number>;
    /** a sentence asked on a held design (`held`): each named size it changes, at what the size becomes */
    changes?: Record<string, number>;
    description?: { schema: string; panel: { length_mm: number; width_mm: number }; holes: { diameter_mm: number; at_mm: number[] }[] };
    leaves?: string[]; unread?: string[] };
  /** The stages a sentence is listed as (route "stages", `scripts/orchestrator_bank.py`): staged with the list, or a question back. Each
   * stage names its agents, whether it waits on an earlier stage's result, spans of the sentence its quotes hold (`carries`) and spans
   * that are another stage's (`leaves`). `also` holds every other reading that is right. */
  stages?: StagesWant & { also?: StagesWant[] };
  /** What a stage that waited on a result does (route "next"): go on carrying these spans of the facts and the sentence, or be skipped
   * or stop the request because of this sentence of the facts. */
  next?: { action: "go" | "skip" | "stop"; carries?: string[]; because?: string };
  /** What a report holds (route "report", `scripts/report_bank.py`): it is the model's, and each section named says one of the spans. */
  report?: { says: { section: "problem" | "method" | "results" | "checks" | "limits"; any: string[] }[] };
};

export type Question = {
  ask: string;
  kind: Kind;
  style: Style;
  page: Page;
  /** Earlier messages of the same talk, sent first. */
  after?: string[];
  /** On page "part" (a part read from a STEP file, ADR-0171): the part on the page, a map of tests/fixtures/part-agent/ by its name. */
  part?: string;
  /** On page "start": the name the design library's find calls its closest design by in the question (its `named`, ADR-0214), which
   * the FEA start asks before it routes a statement (ADR-0215 amendment 5); `api/tests/test_design_find.py` holds it to the find. */
  named?: string;
  /** Route "start": the part the sentence is asked on, a library design by its id at the sizes the part has, when it changes a named
   * size of it (ADR-0215, `scripts/part_start_bank.py` `part_of`). */
  held?: { design: string; sizes: Record<string, number> };
  /** Route "stages", page "part": the part held is a library design, so the CAD agent is on offer to change a named size (ADR-0215). */
  sized?: boolean;
  /** On page "part": the setup the page holds when the question is asked, by the name of the part page's fixture that keeps it
   * (tests/fixtures/part-page/<name>.json, the setup a plan's approval left on that part, whose map must be the question's part); with
   * none, the empty setup of a part just read (`EMPTY_PART_SETUP`). */
  setup?: string;
  /** On page "part", with a `setup`: the page holds the damage and the patch its fixture was asked for (`asked`), as the page keeps those of
   * the last damaged part it worked and sends them with a sentence (ADR-0237). On route "stages", the orchestrator is told that alone. */
  damaged?: true;
  /** On page "part": the places clicked for the sentence, in the order clicked (ADR-0255), each as the model names it: "W1 E2", "W1 H1", a
   * corner "W1 E1/E2", a face "W3", or a face where the pointer was, "W1 @ 100,40,3". They go with it as `lib/part-clicks.ts` sends them. */
  clicked?: string[];
  /** On page "part": the engineer's own closed jobs on parts like this one are shown to the planner beside the sentence, as the API
   * shows them where memory at the start is on (ADR-0222 amendment 5): the made-up ones tests/fixtures/past-jobs/at-start.json keeps
   * for the question's part. The right plan follows the sentence, whatever a past job had (the exam against blind copying). */
  past?: boolean;
  /** On page "part", with a `setup`: the page holds that setup solved, the result its fixture's last poll holds, and the question is
   * answered as a plan's answer step after the solve is (`partPlanAnswer`, as part-plan.tsx gives it; ADR-0121 amendment 17). */
  solved?: boolean;
  /** The element clicked on the model, by its number. */
  picked?: number;
  /** The question the last card of proposals asked, which this message answers (ADR-0088 amendment 9): sent with it, as the page sends it. */
  answers?: string;
  /** The step the chat's open question asks ("name" for "Who is running it?", "plan" for a plan's question back, ADR-0144), or on the
   * CAD page "change" for a change shown over the part, waiting for Apply (ADR-0149). */
  asking?: string;
  /** The Ansys file is offered to whoever asks, as to a founder's sign-in (ADR-0129); a customer's view without it. */
  ansys?: boolean;
  /** Who answers with a model reading messages, as on the hosted site. */
  route: AnyRoute;
  /** Who answers with no model, when that is pinned; otherwise the same route, or for a model's route the setup's patterns or "unread". */
  offline?: AnyRoute;
  answer?: Expected;
  /** The theory sections a question of why finds, best first (ADR-0102). */
  sections?: string[];
  /** The MCP server's tool a client should call for it, the arguments, and words its answer holds (ADR-0107). */
  mcp?: { tool: string; args: Record<string, unknown>; says?: string[]; refused?: boolean;
    /** For a refused question, the words a client's own answer holds when it told the refusal from what it already held, in the
     * real-model run; `says` (the tool's words) when absent. */
    said?: string[];
    /** What the client's conversation holds before the question, in the real-model run: the coupon stated ("setup"), or stated and solved
     * ("solved", the default for a tool that reads a result), the wing named ("wing": Anisotropy's example wing, ADR-0128) or the
     * repair named ("repair": Anisotropy's example of a flush stepped repair, ADR-0136; "repair-external": its example of a patch bonded on
     * top, ADR-0151), or a setup handed over as the workspace keeps it ("shape": the coupon the shape tools' stand-in holds, ADR-0148;
     * "plate": the plate held at its bottom edge and pulled at its top that the suggestion's stand-in holds, ADR-0152), or the question's
     * part handed over as its STEP file's path with the setup the page holds ("part", ADR-0177), and with a run of the kind its `part_job`
     * asks about already started ("part-job"). */
    context?: "setup" | "solved" | "wing" | "repair" | "repair-external" | "shape" | "plate" | "part" | "part-job";
    /** Another call that answers the question rightly, another tool or the same with other arguments, and the words its answer holds: the
     * real-model check counts it as asked too ("add two steps" is a repair's shape change and the repair's own change of steps, ADR-0136
     * and ADR-0151; "take the ribs out and put them back every 0.4 m" is the rib spacing set, ADR-0121 amendment 10). */
    also?: { tool: string; args: Record<string, unknown>; says?: string[]; refused?: boolean }[];
    /** For a `setup` argument the engineer stated in words: the rows of its form the question turns on, compared as numbers where they
     * are; the client may state the others as it was told (who filled it in, the date). The plate's lists are compared whole. */
    rows?: string[] };
  live?: Live;
  /** For route "next": the list of stages the request holds, as the orchestrator wrote it, and the facts of each stage that has ended
   * (every stage but the last, which waits on them). */
  given?: { list: { agents: string[]; does: string; words: string[]; from_result: boolean }[]; facts: Record<string, unknown>[] };
  /** For route "report": the project a report is asked of, on a wing's page: the example's finite element check when the project holds
   * it ("example-check", the page's wing unchanged), and a change laid over the page's wing, table by table. */
  /** A wing's report: the finite element check the project holds, and the change laid over the page's wing; a coupon's or a plate's
   * (pages "results" and "plate-results", ADR-0192 amendment 2): the second solver's line its run wrote. */
  report?: { check?: "example-check" | null; change?: Record<string, unknown>; result?: string };
  /** A known gap: the answer does not yet hold what is expected, by the skill's criterion. The bank fails when the gap closes, so the
   * mark comes off with the fix. A gap that opens "search:" is the theory search's (the API's test), "mcp:" the MCP server's, "plan:"
   * the API's planner's (`api/tests/test_planner_attacks.py`); any other is the page's. */
  gap?: string;
  /** Where the question comes from, when a person asked it. */
  source?: string;
};

export type Bank = {
  feature: string;
  title: string;
  records: string[];
  /** Files whose change means this bank must change too (`scripts/assistant-questions-check.mjs`). */
  watches: string[];
  /** A bank written before its feature: none of it runs until this is removed. */
  waiting?: string;
  questions: Question[];
};

/** Whether a question's gap is the page's, rather than the theory search's or the MCP server's. */
export const pageGap = (question: Question): boolean => !!question.gap && !/^(?:search|mcp|plan):/.test(question.gap);

export function banks(folder = FOLDER): Bank[] {
  return readdirSync(folder).filter((name) => name.endsWith(".json")).sort()
    .map((name) => ({ ...(JSON.parse(readFileSync(join(folder, name), "utf8")) as Bank), file: name }));
}

const studio = (name: string) => JSON.parse(readFileSync(`tests/fixtures/studio/${name}`, "utf8"));
const imported = (name: string) => JSON.parse(readFileSync(`tests/fixtures/studio-import/${name}`, "utf8"));
/** The wing's page: the engine's answer to the example wing, and to the example with spar caps and a cap zone (ADR-0125). */
const WING_ANSWERS: Record<string, { report: WingReport; wing: WingDescription }> = {
  wing: JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf8")),
  "wing-caps": JSON.parse(readFileSync("tests/fixtures/wing/caps-answer.json", "utf8")),
};
/** The repair's page (ADR-0136): the engine's answer to the flush example, the same with its slice solved, the example of a patch
 * bonded on top, the flush example with its bond followed until it lets go (ADR-0140), and the same carried until its plies and its
 * bond cannot hold the load, on its own mesh and a finer one (ADR-0141), as the page holds them when a message is answered. */
const repairFile = (name: string) => JSON.parse(readFileSync(`tests/fixtures/repair/${name}.json`, "utf8"));
const repairHeld = (answer: string, solve?: string, bond?: string, plies?: string, settled = false, finer = true): RepairHeld => {
  const found = repairFile(answer);
  return { repair: found.repair, report: found.report, slice: solve ? repairFile(solve).report : null, sliceStale: false, needs: found.needs,
    bond: bond ? repairFile(bond).report : null, bondStale: false, bondNeeds: found.bond_needs ?? null,
    plies: plies ? repairFile(plies).report : null, pliesFiner: plies && finer ? repairFile(`${plies}-finer`).report : null,
    pliesSettle: plies && settled ? repairFile(`${plies}-settle`).report : null, pliesStale: false, pliesNeeds: found.ply_needs ?? null };
};
/** The example's own answer with its crack in the bond given a share of its strength (ADR-0141 amendment 10): the words are what is tried. */
function coarseForCrack(held: RepairHeld): RepairHeld {
  const unsettled = { matrix_side_by_side: 0, break_path_ratio: 0, break_path_coarser: false, break_set: false, break_band_ratio: 0, crack_strength_share: 0.4 };
  return { ...held, plies: held.plies && { ...held.plies, unsettled }, pliesFiner: null };
}
/** The example's own answer as one the whole panel sets (ADR-0141 amendment 13), its hole wide in it: the words are what is tried. */
function panelSets(held: RepairHeld): RepairHeld {
  const load = held.plies && { ...held.plies.load, why: "panel", panel: { load: held.plies.load.not_held as number, line: 45, width: 91 } };
  return { ...held, plies: held.plies && { ...held.plies, unsettled: undefined, load: load! }, pliesFiner: null };
}
/** The example's own answer as a stored run that breaks over the middle of the hole (ADR-0141 amendment 15): the words are what is tried. */
function breaksOverHole(held: RepairHeld): RepairHeld {
  const load = held.plies && { ...held.plies.load, middle_break: true, whole_slice: undefined };
  return { ...held, plies: held.plies && { ...held.plies, load: load! }, pliesFiner: null };
}
/** The same break in a run that carried the whole slice from it (ADR-0141 amendment 16): its worst break is at the middle, and no warning is owed. */
function wholeSlice(held: RepairHeld): RepairHeld {
  const plies = held.plies!, row = plies.at_held.plies[0];
  return { ...held, plies: { ...plies, load: { ...plies.load, middle_break: false, whole_slice: true }, at_held: { ...plies.at_held,
    plies: [{ ...row, crack: "fibre_tension", worst: { ...row.worst, r: 0 } }] } }, pliesFiner: null };
}
/** The example as a laminate that is not balanced is answered (ADR-0141 amendment 12): the engine's words, which its own tests hold. */
const A_BALANCED = { path: "laminate.layup", words: "a balanced laminate, with as many plies at each angle as at its opposite, since this run keeps the "
  + "laminate from shearing, and one that is not balanced shears as it is pulled and carries less" };
const unbalanced = (held: RepairHeld): RepairHeld => ({ ...held, bondNeeds: [A_BALANCED], pliesNeeds: [A_BALANCED], report: held.report
  && { ...held.report, not_checked: ["The laminate is not balanced, so it shears as it is pulled. The hand calculation lets it; the solved slice keeps it from shearing, as if it were stiffer than it is."] } });
const REPAIR_HELD: Record<string, RepairHeld> = {
  repair: repairHeld("example-answer"), "repair-solved": repairHeld("example-answer", "example-solve"), "repair-external": repairHeld("external-answer"),
  "repair-bond": repairHeld("example-answer", "example-solve", "example-bond"),
  "repair-plies": repairHeld("example-answer", "example-solve", "example-bond", "example-plies"),
  "repair-settled": repairHeld("example-answer", "example-solve", "example-bond", "example-plies", true),
  "repair-thin-bond": coarseForCrack(repairHeld("example-answer", "example-solve", "example-bond", "example-plies")),
  "repair-middle-break": breaksOverHole(repairHeld("example-answer", "example-solve", "example-bond", "example-plies")),
  "repair-middle-whole": wholeSlice(repairHeld("example-answer", "example-solve", "example-bond", "example-plies")),
  "repair-wide-hole": panelSets(repairHeld("example-answer", "example-solve", "example-bond", "example-plies")),
  "repair-unbalanced": unbalanced(repairHeld("example-answer")),
  "repair-pushed": repairHeld("example-pushed-answer", "example-pushed-solve"), // the example pushed at 100 N/mm: its slice solved, and no run to failure, which follows a pull alone
  "repair-past-limit": repairHeld("example-past-limit-answer", undefined, "example-bond", "example-plies"), // the example's own 100 N/mm raised to 300, past its elastic limit of 237.1
  "repair-range": repairHeld("external-range-answer", undefined, undefined, "external-range-plies", false, false),
};
type BoltedAsk = { route: "general" | "bolted-plan" | "bolted-unread" };
/** The bolted joint's page (ADR-0236): the values its conversation holds, as the API left them. */
const BOLTED_HELD: Record<string, BoltedTable> = { "bolted-new": {}, bolted: JSON.parse(readFileSync("tests/fixtures/planner/bolted-rows.json", "utf8")).approved.bolted };
type ScarfAsk = { route: "general" | "scarf-plan" | "scarf-unread" };
/** A flush scarf's conversation (scarf-chat.tsx, ADR-0243 amendment 3): the values it holds, as the API left them. */
const SCARF_HELD: Record<string, ScarfTable> = { "scarf-new": {}, scarf: JSON.parse(readFileSync("tests/fixtures/planner/scarf-slope.json", "utf8")).approved.scarf };
/** The bonded joint's page (ADR-0184): the engine's answer to the example joint, as the page holds it when a message is answered. */
const JOINT_HELD: { joint: JointTable; report: JointReport } = JSON.parse(readFileSync("tests/fixtures/joint/example-answer.json", "utf8"));
/** The engine's answers to the example with a place asked for (amendment 4, `scripts/joint-fixtures.py`): a question at one of these
 * places is answered from it, as the page answers from the engine's reply; at another place the page's words wait for the engine. */
const JOINT_PLACED: { joint: JointTable; report: JointReport }[] = ["example-at", "example-at-x"]
  .map((name) => JSON.parse(readFileSync(`tests/fixtures/joint/${name}.json`, "utf8")));
function jointAtPlace(text: string): Said {
  const asked = JSON.stringify(withPlaceAsked(JOINT_HELD.joint, text)?.stations?.at);
  const reply = JOINT_PLACED.find((p) => JSON.stringify(p.joint.stations?.at) === asked);
  if (!reply) return said("place", "Worked out by hand at that place", []);
  const shown = jointPlaceAnswer(reply.report, text);
  return said(shown.kind, shown.heading, shown.lines, { asks: shown.asks });
}
/** The CAD page (ADR-0149): the part's shape as the API read it for each setup (tests/fixtures/cad), and whether plates are offered: on
 * the page with no part started, as on the hosted site, where "a flat plate" starts one. */
const cadShape = (name: string): ShapeMap => readShapeMap(JSON.parse(readFileSync(`tests/fixtures/cad/${name}.json`, "utf8")).read);
const CAD_HELD: Record<string, { shape: ShapeMap | null; plates: boolean }> = {
  "cad-new": { shape: null, plates: true }, cad: { shape: cadShape("coupon-blank"), plates: false }, "cad-sized": { shape: cadShape("coupon"), plates: false },
  "cad-plate": { shape: cadShape("plate"), plates: true }, "cad-tabs": { shape: cadShape("coupon-tabs"), plates: false },
  "cad-open-hole": { shape: cadShape("coupon-open-hole"), plates: false },
};
/** A repair held with what the engine works for the factor of safety the message states (ADR-0136 amendment 14), as `heldWithSafety` holds it:
 * the API's own answers for the example's loads at 1.5 and at 2, which `test_repairs_api.py` holds to the engine. A factor or a load not kept
 * there is answered as where the engine could not work it. */
const SAFETY_KEPT: RepairSafety[] = repairFile("example-safety");
const repairWithSafety = (held: RepairHeld, ask: RepairAsk): RepairHeld => {
  const asked = "safety" in ask ? safetyAsked(held, ask.safety) : null;
  const safety = asked && SAFETY_KEPT.find((kept) => kept.factor === asked.factor && kept.stated === asked.stated && Object.entries(asked.loads).every(([name, load]) => kept.loads[name]?.load === load));
  return safety ? { ...held, safety } : held;
};

/** One change to try on the wing's and the repair's pages (ADR-0165 and its amendment 1): the API's answers for the example with spar caps
 * and for the two example repairs, which `api/tests/test_wings_api.py` and `api/tests/test_repairs_api.py` hold to the API. The page with
 * the example wing has none stored: its question is asked on "wing-caps". */
const WING_SUGGESTED: Record<string, WingSuggestion> = { "wing-caps": readWingSuggestion(JSON.parse(readFileSync("tests/fixtures/wing/caps-suggestion.json", "utf8"))) };
const REPAIR_SUGGESTED: Record<string, RepairSuggestion> = Object.fromEntries(["example", "external"].map((name) =>
  [name, readRepairSuggestion(JSON.parse(readFileSync(`tests/fixtures/repair/${name}-suggestion.json`, "utf8")))]));
function wingSuggested(page: string): WingSaid {
  const answer = WING_SUGGESTED[page];
  if (!answer) return { kind: "none", heading: "No suggestion stored for this page", lines: [], data: {} };
  const card = wingSuggestionLines(answer);
  return { kind: "suggestion", heading: card.heading, lines: [card.line, card.basis, card.why, ...card.details].filter((l): l is string => !!l),
           data: { state: answer.state, basis: answer.basis, change: answer.suggestion?.changes[0] ?? null } };
}
function repairSuggested(page: string): RepairSaid {
  const answer = REPAIR_SUGGESTED[page === "repair-external" ? "external" : "example"];
  const card = repairSuggestionLines(answer);
  return { kind: "suggestion", heading: card.heading, lines: [card.line, card.basis, card.why, ...card.details].filter((l): l is string => !!l),
           data: { state: answer.state, basis: answer.basis, change: answer.suggestion?.change ?? null } };
}

/** The wing on the CAD page (ADR-0156): the example wing's shape as the API reads it (the MCP server's fixture, which
 * `api/tests/test_wing_shape_api.py` holds to the API). */
const WING_CAD_HELD: Record<string, WingShapeMap> = {
  "cad-wing": readWingShapeMap(JSON.parse(readFileSync("mcp-server/tests/fixtures/wing-shape.json", "utf8")).read),
};
/** The patch repair on the CAD page (ADR-0157): the two examples' shapes as the API reads them (the MCP server's fixture, which
 * `api/tests/test_repair_shape_tools.py` holds to the API). */
const REPAIR_SHAPES = JSON.parse(readFileSync("mcp-server/tests/fixtures/repair-shape.json", "utf8")).read;
const REPAIR_CAD_HELD: Record<string, RepairShapeMap> = {
  "cad-repair": readRepairShapeMap(REPAIR_SHAPES.example), "cad-repair-external": readRepairShapeMap(REPAIR_SHAPES["example-external"]),
};
/** The part's page (ADR-0172): the map of a public part of the fea test library (tests/fixtures/part-agent/), and the setup the page holds,
 * by name, as `Question.part` and `Question.setup` say: what the page sends with each message (part-chat.tsx). */
export function partMap(question: Question): Record<string, unknown> {
  if (!question.part) throw new Error(`“${question.ask}” is asked on page part and names no part of tests/fixtures/part-agent/`);
  return JSON.parse(readFileSync(`tests/fixtures/part-agent/${question.part}.json`, "utf8"));
}
/** The past jobs a part's planner is shown beside a question that says `past`: those the fixture keeps for its part, as the API words
 * them (`past_jobs.start_example`; api/tests/test_past_jobs_at_start.py writes the file and holds it to the API). */
export function pastJobs(question: Question): Record<string, unknown>[] {
  const shown = JSON.parse(readFileSync("tests/fixtures/past-jobs/at-start.json", "utf8")).shown[question.part ?? ""];
  if (!Array.isArray(shown) || !shown.length) throw new Error(`“${question.ask}” is asked with past jobs, and tests/fixtures/past-jobs/at-start.json keeps none for the part ${question.part}`);
  return shown;
}
export function partSetup(question: Question): Record<string, unknown> {
  if (!question.setup) return structuredClone(EMPTY_PART_SETUP);
  return JSON.parse(readFileSync(`tests/fixtures/part-page/${question.setup}.json`, "utf8")).setup;
}
/** The damage and the patch the page holds (`Question.damaged`), as it sends them with a sentence on the part. */
export function partDamaged(question: Question): { damaged?: Record<string, unknown> } {
  if (!question.damaged) return {};
  const asked = question.setup ? JSON.parse(readFileSync(`tests/fixtures/part-page/${question.setup}.json`, "utf8")).asked : null;
  if (!asked) throw new Error(`“${question.ask}” is asked of a damaged part and names no fixture of one in tests/fixtures/part-page/`);
  return { damaged: asked };
}
/** The places clicked for a sentence (`Question.clicked`), as the page sends them with it. A corner's place is where the map's two edges meet. */
export function partPicks(question: Question): { picks?: ClickedPlace[]; since?: number } {
  if (!question.clicked) return {};
  const map = partMap(question) as unknown as PartMap;
  const picks = question.clicked.map((said) => {
    const [name, at] = said.split(" @ "), [wall, own] = name.split(" "), corner = own?.includes("/") ? own.split("/") as [string, string] : null;
    const pick = corner ? { wall, corner } : own?.startsWith("H") ? { wall, hole: own } : own ? { wall, edge: own } : { wall };
    const drawing = corner ? { corners: [{ wall, edges: corner, at_mm: meeting(map, wall, corner), angle_degrees: 90 }] } as unknown as PartDrawing : null;
    const place = clickedPlace(map, drawing, pick, at ? at.split(",").map(Number) : null);
    if (!place) throw new Error(`“${question.ask}”: ${said} is no place of the part ${question.part}`);
    return place;
  });
  return { picks, since: 0 };
}
/** The point two edges of a wall share, from the ends of the outline's pieces. */
function meeting(map: PartMap, wall: string, edges: [string, string]): number[] {
  type Piece = { edge?: string; from_mm?: number[]; to_mm?: number[] };
  const loops = (map.walls.find((w) => w.id === wall) as unknown as { loops?: { pieces?: Piece[] }[] })?.loops ?? [];
  const ends = edges.map((edge) => loops.flatMap((l) => l.pieces ?? []).filter((p) => p.edge === edge).flatMap((p) => [p.from_mm, p.to_mm]).filter((p): p is number[] => !!p));
  const at = ends[0]?.find((a) => ends[1]?.some((b) => a.every((v, i) => Math.abs(v - b[i]) < 1e-6)));
  if (!at) throw new Error(`${edges.join(" and ")} of ${wall} meet nowhere`);
  return at;
}
/** A part solved (`Question.solved`): the result of the setup's fixture, its last poll's, and the map it was solved on. */
export function partSolved(question: Question): { result: PartResult; map: Record<string, unknown> } {
  if (!question.setup) throw new Error(`“${question.ask}” is asked of a part solved and names no setup of tests/fixtures/part-page/`);
  const found = JSON.parse(readFileSync(`tests/fixtures/part-page/${question.setup}.json`, "utf8"));
  const result = (found.polls ?? []).at(-1)?.result as PartResult | undefined;
  if (!result) throw new Error(`“${question.ask}”: the setup ${question.setup} holds no solve that ended done`);
  return { result, map: found.read.map };
}
/** A plan's answer step as the chat shows it (`PlanAnswerBlock`): the heading, then what follows it and the note. */
function partAnswerSaid(answer: ReturnType<typeof partPlanAnswer>): Said {
  const marked = (answer as { mark?: unknown }).mark;
  return { kind: answer.state === "done" ? "answer" : "refused", heading: answer.heading ?? "", lines: [...answer.more, ...(answer.note ? [answer.note] : [])],
           data: { state: answer.state, marked: !!marked } };
}
/** What the part's chat says when no plan can be made (part-chat.tsx). */
const NO_PART_PLANS = "Plans are not available on this page right now, so nothing was changed.";
const RESULTS = { fields: studio("fields.json") as Fields, facts: !!studio("explanation.json").facts, explanation: studio("explanation.json") };
const IMPORTED = { fields: imported("fields.json") as Fields, facts: !!imported("explanation.json").facts, explanation: imported("explanation.json") };
/** An imported model followed to failure (ADR-0105 amendment 2): the file of made-up values in fea/tests/fixtures/imported-pull, as the
 * fea package answers it (fea/tests/test_imported_pull.py keeps the fixture today's answer). */
const pulled = (name: string) => JSON.parse(readFileSync(`tests/fixtures/studio-import-pull/${name}`, "utf8"));
const IMPORTED_PULL = { fields: pulled("fields.json") as Fields, facts: !!pulled("explanation.json").facts, explanation: pulled("explanation.json"),
  pull: readImportedPull(pulled("pull.json")) };
/** An open-hole coupon's results (ADR-0030 amendment 13), as the page reads them: the example coupon's results with a study of the rows
 * round a hole in their summary, from tests/fixtures/studio-open-hole/hole-studies.json. Page "hole-settled": the study of a coupon of the
 * ASTM D5766 proportions in the example's [45/0/-45/90]s, run by the product's path, which settled on its third mesh; page
 * "hole-unsettled": the study of the Lekhnitskii regression's ply held to 20,000 elements, which did not settle. An open-hole run's own
 * fields are some 30 MB, so the example's stand under it: everything the page says of the hole is read from the study alone. */
const STUDIES = JSON.parse(readFileSync("tests/fixtures/studio-open-hole/hole-studies.json", "utf8"));
const holed = (study: unknown) => ({ ...RESULTS, fields: { ...RESULTS.fields, summary: { ...RESULTS.fields.summary, hole_study: study } } as Fields });
const HOLE_SETTLED = holed(STUDIES.settled);
const HOLE_UNSETTLED = holed(STUDIES.unsettled);
const HOLE_FORM = { test: OPEN_HOLE_TEST, length: "300", width: "36", tab_length: "50", hole_diameter: "6" };
/** A bending coupon's results (ADR-0030 amendment 16), as the page reads them: the public IM7/8552 three-point bending coupon's results
 * (tests/fixtures/studio-bending) with a study of its mesh in their summary, from tests/fixtures/studio-bending/bend-studies.json, both
 * run by the product's path on that coupon. Page "bend-settled": the study that settled on its fifth mesh; page "bend-unsettled": the
 * same coupon held to 1,100 elements, which did not settle. Everything the page says of the study is read from the study alone. */
const bendingFixture = (name: string) => JSON.parse(readFileSync(`tests/fixtures/studio-bending/${name}`, "utf8"));
const BEND_STUDIES = bendingFixture("bend-studies.json");
const bent = (study: unknown) => ({ fields: { ...bendingFixture("fields.json"), summary: { ...bendingFixture("fields.json").summary, bend_study: study } } as Fields,
  facts: !!bendingFixture("explanation.json").facts, explanation: bendingFixture("explanation.json") });
const BEND_SETTLED = bent(BEND_STUDIES.settled);
const BEND_UNSETTLED = bent(BEND_STUDIES.unsettled);
const BEND_FORM = { test: "three-point bending", length: "60", width: "13", span: "48" };
/** An unsymmetric bending coupon's results (page "bend-unsymmetric", ADR-0102 amendment 9): a made-up IM7/8552 [0/90/0/0] strip, 60 by 13 mm
 * on a 48 mm span under 50 N, solved by the product's path with its mesh refined until it settled
 * (`tests/fixtures/studio-bending-unsymmetric`). Its three interfaces carry different shear, so an answer that names the wrong one shows. */
const unsymmetric = (name: string) => readFileSync(`tests/fixtures/studio-bending-unsymmetric/${name}`);
const BEND_UNSYMMETRIC = { fields: JSON.parse(gunzipSync(unsymmetric("fields.json.gz")).toString("utf8")) as Fields,
  facts: !!JSON.parse(unsymmetric("explanation.json").toString("utf8")).facts, explanation: JSON.parse(unsymmetric("explanation.json").toString("utf8")) };
const BEND_UNSYMMETRIC_FORM = { ...BEND_FORM, ply_1: "0", ply_2: "90", ply_3: "0", ply_4: "0", symmetric: "no", control: "force", value: "50" };
/** A plate's results (page "plate-results"): a strip clamped at its bottom end and pulled along its top, answered over its whole model, its first
 * failure where the clamped end meets a free side (ADR-0108 amendment 6). */
const clamped = (name: string) => JSON.parse(readFileSync(`tests/fixtures/studio-plate-clamped/${name}`, "utf8"));
const PLATE_RESULTS = { fields: clamped("fields.json") as Fields, facts: !!clamped("explanation.json").facts, explanation: clamped("explanation.json") };
/** A clamped plate under pressure (ADR-0142): solved linear, where it leaves its plane by more than twice its thickness ("plate-linear"),
 * and with nonlinear geometry on, its shape followed in ten load levels ("plate-followed"). */
const followed = (name: string) => JSON.parse(readFileSync(`tests/fixtures/studio-followed/${name}`, "utf8"));
const PLATE_LINEAR = { fields: followed("linear-fields.json") as Fields, facts: !!followed("linear-explanation.json").facts, explanation: followed("linear-explanation.json") };
const PLATE_FOLLOWED = { fields: followed("fields.json") as Fields, facts: !!followed("explanation.json").facts, explanation: followed("explanation.json") };
/** A coupon of the engineer's own ply with its strengths (page "own-ply", ADR-0144 amendment 45): the example's layup, a made-up ply. */
const OWN_PLY = { library: "", own_name: "PREPREG-01", own_E1: "165000", own_E2: "9000", own_G12: "5000", own_nu12: "0.3", own_F1t: "2501", own_F1c: "1700", own_F2t: "64", own_F2c: "286", own_F6: "92", ply_thickness: "0.18" };
/** The plate's page in inches and ksi (page "plate-ksi", ADR-0101 amendment 13): the example's plies on a plate 14 by 9 in. */
const PLATE_KSI = { units: "in-ksi", test: PLATE_TEST, length: "9", width: "14", tab_length: "", overhang: "", G13: "", G23: "", element_size: "0.25" };
const plateToSetUp = (page: string) => page === "plate" || page === "plate-ksi";
/** A plate whose run refined its mesh (ADR-0030 amendment 17), as a run writes it (`tests/fixtures/studio-plate-settle/<page>.json.gz`, written
 * by fea/tests/test_plate_study.py, the fields' nodal and element arrays left out): "plate-settled", a made-up [0]8 plate simply supported
 * under 0.03 MPa, settled on 1,600 elements; "plate-corner", the same plate of [45/0/-45/90]s with its element limit at 3,000, its answer
 * falling at a corner of the supports, where the plate model's stress has no finite value (ADR-0108 amendment 8). */
const platePage = (name: string) => JSON.parse(gunzipSync(readFileSync(`tests/fixtures/studio-plate-settle/${name}.json.gz`)).toString("utf8"));
const plateStudied = (name: string) => { const page = platePage(name); return { fields: page.fields as Fields, facts: !!page.explanation.facts, explanation: page.explanation }; };
const PLATE_SETTLED = plateStudied("settled");
const PLATE_CORNER = plateStudied("corner");
/** An open-hole coupon's results (page "hole-results", ADR-0181 amendment 1): a public IM7/8552 [0/90]s coupon, 150 by 36 mm with a 6 mm
 * hole, solved by the product (`tests/fixtures/studio-open-hole/fields.json.gz`, written by fea/tests/test_places.py), with no fact
 * sheet. A value at a place of it is the API's reader's, which no check here calls: its questions are held to the reading. */
/** A clamped plate's shell result with each ply's shear through the thickness (page "plate-shear", ADR-0066 amendment 4): the plate of
 * "plate-linear" solved linear by our kernel with the fields of today (`tests/fixtures/studio-plate-shear/fields.json.gz`, written by
 * fea/tests/test_transverse_shear.py), with no fact sheet. Its 0° plies run along y, so their τ₁₃ is τyz and their τ₂₃ is −τxz. */
const PLATE_SHEAR = { fields: JSON.parse(gunzipSync(readFileSync("tests/fixtures/studio-plate-shear/fields.json.gz")).toString("utf8")) as Fields, facts: false,
  explanation: null };
const HOLE_FIELDS = JSON.parse(gunzipSync(readFileSync("tests/fixtures/studio-open-hole/fields.json.gz")).toString("utf8")) as Fields;
/** The fixture holds no title and no test, so it is given those the package writes for its sizes: with none, the page cannot tell that it has a hole. */
const HOLE_RESULTS = { fields: { ...HOLE_FIELDS, coupon: { ...HOLE_FIELDS.coupon, kind: "open_hole_tension", test: "open-hole tension", title: `IM7-OHT-L1, open-hole tension: IM7 / 8552 [${HOLE_FIELDS.mesh.angles?.join("/")}], 6 mm hole in 36 mm, coupled grips on 30 mm tabs, 1 mm pull` } } as Fields,
  facts: false, explanation: null };

/** The API's answer for one change to try after a result (ADR-0152), for the setups of the pages that show one: the example coupon under
 * its set travel ("results") and the plate held at one end and pulled at the other ("plate-results"). `api/tests/test_suggestions.py`
 * holds them to the API's own answers. */
const SUGGESTIONS = JSON.parse(readFileSync("tests/fixtures/suggestion/answers.json", "utf8"));
const SUGGESTED: Partial<Record<Page, Suggestion>> = { results: readSuggestion(SUGGESTIONS.example.answer), "plate-results": readSuggestion(SUGGESTIONS.plate.answer) };

/** The page a question is asked on: the setup, the results shown and the chat's state, with or without a model reading. */
export type Scene = { form: StudioForm; fields: Fields | null; facts: Record<string, unknown> | null; state: ChatState; past: boolean; imported: boolean; pull: ImportedPull | null;
  picked: number | null; ansys: boolean; suggestion: Suggestion | null };

export function scene(question: Question, modelReads: boolean): Scene {
  const example = exampleForm("2026-11-19");
  const results = question.page === "results" || question.page === "past" ? RESULTS : question.page === "hole-settled" ? HOLE_SETTLED : question.page === "hole-unsettled" ? HOLE_UNSETTLED
    : question.page === "bend-settled" ? BEND_SETTLED : question.page === "bend-unsettled" ? BEND_UNSETTLED : question.page === "bend-unsymmetric" ? BEND_UNSYMMETRIC
    : question.page === "imported" ? IMPORTED
    : question.page === "imported-pull" ? IMPORTED_PULL
    : question.page === "plate-results" ? PLATE_RESULTS : question.page === "plate-linear" ? PLATE_LINEAR : question.page === "plate-followed" ? PLATE_FOLLOWED
    : question.page === "hole-results" ? HOLE_RESULTS : question.page === "plate-shear" ? PLATE_SHEAR : question.page === "plate-settled" ? PLATE_SETTLED
    : question.page === "plate-corner" ? PLATE_CORNER : null;
  const solved = question.page === "plate-linear" || question.page === "plate-followed" || question.page === "plate-shear"; // the clamped plate, as its run's values reopen it
  const form = question.page === "blank" ? blankForm() : question.page === "plate" ? { ...example, test: PLATE_TEST, hole_diameter: "6" } // a plate with a hole, so the hole can be held
    : question.page === "plate-ksi" ? { ...example, ...PLATE_KSI }
    : question.page === "plate-results" ? { ...example, test: PLATE_TEST }
    : question.page === "plate-settled" || question.page === "plate-corner" ? { ...example, test: PLATE_TEST, length: "200", width: "200" } : question.page === "hole-settled" || question.page === "hole-unsettled" ? { ...example, ...HOLE_FORM }
    : question.page === "bend-settled" || question.page === "bend-unsettled" ? { ...example, ...BEND_FORM }
    : question.page === "bend-unsymmetric" ? { ...example, ...BEND_UNSYMMETRIC_FORM }
    : question.page === "own-ply" ? { ...example, ...OWN_PLY }
    : question.page === "hole-results" ? { ...example, test: "open-hole tension", length: "150", width: "36", hole_diameter: "6" }
    : solved ? { ...example, test: PLATE_TEST, length: "200", width: "200", ...followedRow(question.page === "plate-followed") } : example;
  const fields = results?.fields ?? null;
  const brought = question.page === "imported" || question.page === "imported-pull";
  const pull = question.page === "imported-pull" ? IMPORTED_PULL.pull : null;
  const picked = question.picked !== undefined && fields ? fields.mesh.element_labels.findIndex((l) => l.split(".").pop() === String(question.picked)) : -1;
  return {
    form, fields, facts: factsOf(results?.explanation) ?? null, past: question.page === "past", imported: brought, pull, picked: picked >= 0 ? picked : null,
    ansys: question.ansys === true, suggestion: fields ? SUGGESTED[question.page] ?? null : null,
    state: {
      form, readOnly: brought || question.page === "past", pull: pullState(pull), results: !!fields, solved: solvedCase(fields), ways: fields?.element?.modes ?? [], facts: !!results?.facts, api: true, modelReads,
      onPlate: (plateToSetUp(question.page) || solved) && modelReads, ready: question.page !== "blank" && question.page !== "setup", step: question.asking === "plan" ? null : (question.asking as ChatState["step"]) ?? null,
      about: null, thread: null, sections: true, plates: true, plate: emptyPlate(), here: [],
      // the project is kept on the server, as on the hosted site, so a sentence of a change and a run is planned there once it holds a
      // setup (ADR-0144); a blank coupon is filled by the setup's readers first
      kept: hasWork(newProject(form)), planAsks: question.asking === "plan",
      // a blank one is planned only for a problem stated whole that asks for a run or an answer (ADR-0144 amendment 10)
      blank: !hasWork(newProject(form)),
    },
  };
}

/** What the chat says: the heading and the lines under it, as the page prints them, and what it read. */
export type Said = { kind: string; heading: string; lines: string[]; data: Record<string, unknown>; /** What the chat says before the heading: the case a coupon's or a plate's value is of. */ opening?: string };

const said = (kind: string, heading: string, lines: string[] = [], data: Record<string, unknown> = {}): Said => ({ kind, heading, lines, data });

function valueAnswer(s: Scene, question: ResultQuestion, text: string): Said {
  const answer = valueOnly(s, question);
  if (!s.fields || (answer.kind !== "values" && answer.kind !== "extremes")) return answer;
  // "is ply 2 above 1000 MPa?" opens with Yes or No (ADR-0099 amendment 4), as coupon-chat.tsx's answerQuestion says it
  const found = answerResultQuestion(s.fields, question, s.picked);
  const column = found.kind === "extremes" ? found.blocks[0]?.column : found.kind === "values" ? found.columns[0] : undefined;
  const verdict = column ? thresholdVerdict(text, found, resultUnit(s.fields, column), printed) : null;
  return verdict ? { ...answer, heading: verdict, lines: [answer.heading, ...answer.lines] } : answer;
}

function valueOnly(s: Scene, question: ResultQuestion): Said {
  if (!s.fields) return said("none", "No results to read yet", ["Stresses and strains come from a solved model."]);
  const answer = answerResultQuestion(s.fields, question, s.picked);
  if (answer.kind === "ask") return said("ask", "Which element?", [answer.text]);
  if (answer.kind === "refused") return said("refused", "Not in this model", [answer.text]);
  if (answer.kind === "values") {
    const lines = valueLines(answer, resultUnit(s.fields, answer.columns[0]), printed);
    const data = { plies: [...new Set(answer.rows.map((r) => r.ply))], columns: answer.columns, element: answer.label, place: answer.place, marked: true };
    const caution = comparisonNote(answer.columns); // Mises, Tresca and the principal stresses are no failure measure (criterion 7)
    if (lines) return said("values", lines.headline, [lines.facts.join(" · "), ...(caution ? [caution] : [])], data);
    const symbols = answer.columns.map((c) => RESULT_COLUMNS[c].symbol);
    // a shell's rows are each ply's bottom and top face, as the page's table names them in its Face column
    const rows = answer.rows.map((r) => `ply ${r.ply} (${r.angle}°)${r.face ? `, ${r.face} face` : ""}: ${r.values.map((v, i) => `${symbols[i]} ${printed(v)}`).join(", ")}`);
    return said("values", `${symbols.join(", ")} at element ${answer.label}`, [...rows, ...(caution ? [caution] : [])], data);
  }
  const blocks = answer.blocks.map((block) => extremeLines(block, answer.region, resultUnit(s.fields!, block.column), printed));
  const data = { columns: answer.blocks.map((b) => b.column), region: answer.region, plies: answer.blocks.map((b) => b.rows[b.best].ply), atGrip: answer.atGrip, atHeld: answer.atHeld,
    marked: true }; // "Show on the model" under every block (coupon-chat.tsx)
  // as extremesMessage in coupon-chat.tsx: the line on an extreme the mesh sets, at a grip edge or a plate's held corner or edge, under the facts
  const note = extremesNote(answer);
  return blocks.length === 1 ? said("extremes", blocks[0].headline, [blocks[0].facts.join(" · "), ...(note ? [note] : [])], data)
    : said("extremes", `Largest in ${answer.region}`, [...blocks.map((b) => `${b.headline} · ${b.facts.join(" · ")}`), ...(note ? [note] : [])], data);
}

/** A value read from the fields of an imported model followed to failure says they are its first solve, with the pull's largest force
 * beside it, as `firstSolveOf` in coupon-chat.tsx adds it under the same four answers (ADR-0105 amendment 2). */
function firstSolved(answer: Said, s: Scene): Said {
  const words = s.pull ? progressiveWords(s.pull, s.pull.shown_in) : null;
  return words && ["values", "extremes", "summary", "failure"].includes(answer.kind) ? { ...answer, lines: [...answer.lines, firstSolveNote(words)] } : answer;
}

/** The page's own answer to a message on a scene, and the route it took: no model writes any of it. */
export function pageAnswer(text: string, s: Scene, routed: ChatRoute): Said {
  const answer = answerOf(text, s, routed), line = s.fields && OF_A_RESULT.has(answer.kind) ? solvedForFields(s.fields) : null;
  const opening = line && answer.kind !== "pull" ? caseSentence(s.fields!, printed, answer.heading) : null;
  return line ? { ...answer, lines: [...answer.lines, line], ...(opening ? { opening } : {}) } : answer; // as render in coupon-chat.tsx (ADR-0099 amendments 19 and 20)
}
/** The answers that hold the result they were read from, under which the chat says the case it was solved for. */
const OF_A_RESULT = new Set(["pull", "trust", "working", "why", "summary", "values", "extremes", "failure", "element", "place", "way"]);

function answerOf(text: string, s: Scene, routed: ChatRoute): Said {
  switch (routed.route) {
    case "start-over": return said("said", "A new coupon");
    case "model-file": { // as answerModelFile in coupon-chat.tsx: fixed words, and one button per file offered
      const answer = modelFileAnswer(routed.program, { ansys: s.ansys, readOnly: s.state.readOnly });
      return said("model-file", answer.title, [...answer.lines, ...answer.offers.map((program) => MODEL_FILE_LABELS[program])], { offers: answer.offers, program: routed.program });
    }
    case "term": {
      if (routed.term.ofModel) return said("term", routed.term.term.id === "load" ? "Loads" : "Boundary conditions", [], { term: routed.term.term.id });
      const lines = termLines(routed.term);
      return said("term", lines.title, [lines.means, lines.here], { term: routed.term.term.id });
    }
    case "about": {
      const answer = aboutAnswer(routed.topic, text, { form: s.form, results: !!s.fields, readOnly: s.state.readOnly });
      return said("about", answer.title, answer.lines, { topic: routed.topic });
    }
    case "other-case": { // as answerOtherCase in coupon-chat.tsx: what the result is for, and the change to say
      const answer = otherCaseLines(routed.other, s.state.readOnly);
      return said("said", answer.title, answer.lines);
    }
    case "way": { // as answerWay in coupon-chat.tsx: not checked, then what was
      const pulled = s.pull ? progressiveWords(s.pull, s.pull.shown_in) : null;
      const answer = wayAnswer(routed.rest, routed.ways, s.fields && failureAnswer(s.fields, text), printed, s.state.before, routed.other ? otherCaseLines(routed.other, s.state.readOnly).lines[0] : pulled ? firstSolveNote(pulled) : null);
      return said("way", answer.title, answer.lines, { ways: routed.ways.map((way) => way.name) });
    }
    case "pull": { // as answerPull in coupon-chat.tsx: the pull's own numbers, spoken of as a model
      const words = s.pull ? progressiveWords(s.pull, s.pull.shown_in) : null;
      if (!words) return said("refused", "This model was not followed to failure");
      const answer = importedPullAnswer(words, text);
      return said("pull", answer.title, [...answer.lines, answer.note], { settled: words.settled });
    }
    case "followed": { // as answerFollowed in coupon-chat.tsx: the switch is set at once, a question of it changes nothing (ADR-0142)
      const answer = followedAnswer(routed.ask, s.form, s.fields, printed, text);
      return said(answer.set === null ? (answer.problem ? "refused" : "said") : "rows", answer.title, answer.lines,
        { ask: routed.ask, rows: answer.set === null ? {} : followedRow(answer.set) });
    }
    // the API writes the plan (ADR-0144); nothing changes until the engineer approves it, so the page's own answer is the card's heading
    case "plan": return said("plan", routed.reply ? "Planning again with your answer" : "A plan to approve", [], { reply: routed.reply });
    case "trust": { // as answerTrust in coupon-chat.tsx: the run's study and the model's limits, no model (ADR-0099 amendment 6); a scene
      // holds no run's result line, so the second solver's line comes from the summary the package wrote, where there is one
      if (!s.fields) return said("none", NO_RESULT_TRUST.title, [NO_RESULT_TRUST.line]);
      const meshLine = readQa({ result: null }, s.fields).checks.find((c) => c.id === "mesh") ?? null;
      const trust = trustOf(s.fields, null, false, meshLine, printed);
      const answer = trustAnswer(trust, printed, text);
      return said("trust", answer.title, answer.lines, { numbers: trust.numbers.map((n) => ({ name: n.name, settled: n.settled, singular: n.singular })),
        model: trust.model.map((m) => m.kind) });
    }
    case "working": {
      const found = workingFor(s.fields, text);
      if (!s.fields || !found) return said("none", "No working to show yet");
      if (found.kind === "not-worked") return said("refused", "No working for that criterion yet", [`The working of ${found.name} is not written yet. Ask for ${found.others.join(" or ")}.`]);
      // as workingMessage in coupon-chat.tsx: one step asked by its quantity is headed by its title (ADR-0103 amendment 1)
      return said("working", found.step ? found.step.title : `Working: ${found.name}`, [`on ${found.basis}`, ...(heldAnswerOf(s.fields)?.checked ? [heldAnswerOf(s.fields)!.checked] : [])], { criterion: found.criterion, step: found.step?.id ?? "all" });
    }
    // as askPlace in coupon-chat.tsx: the model reads the place first, and the API's reader answers it (ADR-0181 amendment 1)
    case "place": return said("place", "Read at the place by the model", [], { asksResults: true });
    case "suggest": { // as suggestFor in coupon-chat.tsx: the card of the API's answer for the setup on the page (ADR-0152)
      if (!s.fields) return said("none", NO_RESULT_YET.heading, [NO_RESULT_YET.line]);
      if (!s.suggestion) return said("none", "No suggestion stored for this page");
      const card = suggestionLines(s.suggestion, printed);
      return said("suggestion", card.heading, [card.measure, card.labels, ...card.lines, card.measure ? heldAnswerOf(s.fields)?.checked : null, ...card.details].filter((l): l is string => !!l),
        { state: s.suggestion.state, rows: Object.fromEntries((s.suggestion.suggestion?.rows ?? []).map((r) => [r.key, r.value])), applies: card.applies });
    }
    case "why": return said("why", "Answered in words from the results", [], {});
    case "why-none": return said("none", "No results to answer from yet");
    case "summary": {
      const answer = summaryAnswer(s.fields!, routed.quantity, printed);
      return said(answer.found ? "summary" : "refused", answer.title, answer.lines, { quantity: routed.quantity });
    }
    case "value": case "follow-up": return valueAnswer(s, routed.question, text);
    case "failure": {
      const found = s.fields ? failureAnswer(s.fields, text) : null;
      if (!found) return said("none", "No answer to read yet");
      const lines = failureLines(found, printed, text);
      const confirmed = confirmsFailure(text, found, printed) && lines.confirmed !== null;
      const data = { criterion: found.row.criterion, confirmed, element: found.row.label.split(".").pop(), plies: [found.row.ply], marked: true };
      const level = judged(text, found, printed, s.state.before), margin = level.margin;
      const decides = decidesNote(text, found);
      // as the failure card in coupon-chat.tsx: a plate's first failure at a held edge or region is said so, by whichever criterion was
      // asked for (ADR-0108 amendment 6)
      const held = found.row.held ? [found.row.held] : [];
      // and an answer beside a hole that is not known from its mesh says why, under the held edge (ADR-0030 amendments 12 and 13)
      // a criterion asked that the result does not hold is said so under the card (coupon-chat.tsx, `chat-failure-missing`)
      const missing = found.missing ? [missingLine(found.missing)] : [];
      const facts = [...held, ...(lines.notKnown ? [lines.notKnown] : []), lines.facts.join(" · "), ...(margin ? [margin] : []), ...(level.basis ? [level.basis] : []), level.checked, ...(decides ? [decides] : []), ...missing];
      if (confirmed) return said("failure", "Yes", [...level.first, lines.confirmed!, ...facts], data);
      // as failureMessage in coupon-chat.tsx: a loading stated back wrongly is answered No, "does it fail?" opens with Yes or No
      if (lines.confirmed !== null && contradictsFailure(text, found, printed)) return said("failure", "No", [...level.first, lines.confirmed, ...facts], data);
      const verdict = failureVerdict(text, found, printed);
      if (verdict) return said("failure", verdict, [...level.first, `${lines.headline}, ${lines.loading.charAt(0).toLowerCase()}${lines.loading.slice(1)}`, ...(lines.applied ? [lines.applied] : []), ...facts], data);
      return said("failure", lines.headline, [...level.first, lines.loading, ...(lines.applied ? [lines.applied] : []), ...facts], data);
    }
    case "element": {
      const answer = describeElement(s.fields!, routed.element === "last" ? s.state.about : routed.element, s.picked);
      if (answer.kind === "refused") return said("refused", "Not in this model", [answer.text]);
      const number = answer.label?.split(".").pop() ?? null;
      // as elementMessage in coupon-chat.tsx: where it sits, by the package's gauge section and what a plate's supports hold
      const sets = answer.sets.map((name) => setWords(name)).filter((words, i) => words !== answer.sets[i]);
      const where = number && answer.centroid ? [`It sits at (${printed(answer.centroid[0])}, ${printed(answer.centroid[1])} ${s.fields!.labels.length}), ${elementWhere(answer, sets)}.`] : [];
      return said("element", number ? `Element ${number}` : "An element", [`One of the ${answer.count} small four-sided pieces the model is divided into.`, ...where],
        { element: number, where: answer.where });
    }
    case "read-only": return s.past ? said("said", "A past run is shown as it was solved") : said("said", "An imported model is read as it stands");
    // the setup check answers; on the page set up and checked it is ready, and a setup not yet checked is checked first
    case "ready": if (routed.unused) return said("check", "The setup is checked as it stands", [unusedLine(routed.unused)]);
      return s.state.ready ? said("check", checkTitle(true, 0, true), [], { ready: true }) : said("said", "Checking the setup");
    case "plate-edit": { // as editPlateBy in coupon-chat.tsx: a tension coupon is carried over first, the test's grips kept
      const over = s.form.test === PLATE_TEST ? null : plateFromCoupon(s.form, null);
      const edit = readPlateEdit(text, over?.form ?? s.form, over?.lists ?? emptyPlate(), []);
      if (!edit || !edit.done.length) return said("said", "Not applied", edit?.notes ?? []);
      const kept = over ? [ownWords(over.carried)] : [];
      return said("rows", "Got it", [...edit.done, ...edit.notes, ...kept], { plate: plateValues(edit.lists), carried: !!over });
    }
    case "setup-fixed": {
      const term = routed.term;
      const heading = isConditionOrLoad(term) ? (s.form.test === PLATE_TEST ? "Add it on the model tree" : "Set by the test")
        : term.id === "partition" ? "Already partitioned" : term.id === "step" ? "One static step" : "Not offered yet";
      return said("said", heading, [term.here], { term: term.id });
    }
    case "run": return said("said", "Running the analysis");
    case "check": return routed.unused ? said("check", "The setup is checked as it stands", [unusedLine(routed.unused)]) : said("said", "Checking the setup");
    case "full-form": return said("said", "All inputs");
    // a coupon that holds the engineer's work asks first, with one tap to go (switch-ask.tsx); a blank one opens the section at once. A
    // wing opens its own page under FEA, and no message goes with it (ADR-0118 amendment 1)
    // CAD opens at once on this same part, which nothing leaves behind (ADR-0154); another section asks first when the coupon holds work
    case "section": return hasWork(newProject(s.form)) && !(routed.target === "cad" && s.form.test !== TOW_TEST)
      ? said("ask", `Open ${routed.target === "wing" ? "FEA for a wing analysis" : TARGET_TITLES[routed.target]}?`,
        [`Your coupon is saved under Projects, as it is now.${routed.target === "wing" ? "" : " Your message goes with you."}`])
      : said("said", `Opens ${TARGET_TITLES[routed.target]}`);
    case "name": return said("rows", "Got it", [`Run by ${text}`], { rows: { filled_by: text } });
    case "general": return said("general", "Answered in words from our theory pages", []); // the API's reader writes it (ADR-0121 amendment 5)
    case "model": return said("model", "Read by the model", [], { asksResults: modelAsksResults(text, s.form, !!s.fields) });
    case "unread": { const words = unreadWords(!!s.fields); return said("redirect", words.title, [words.text]); }
    case "patterns": {
      const read = applyMessage(s.form, text);
      if (read.understood.length) return said("rows", "Got it", [...read.understood, ...(read.note ? [read.note] : [])], { rows: read.rows }); // the note under the list
      if (read.note) return said("redirect", unitsNamed(text) ? "Another unit system" : "Nothing to change yet", [read.note]);
      return said("redirect", "Not sure what to change", ["Try “[0/90]2s”, “AS4/8552” or “10 kN”."]);
    }
  }
}

/** The FEA assistant's own answer on a blank project (`components/workspace/fea-start.tsx`), before any model: a question in words is
 * answered by the API's reader (`modelAnswer`), so here it only names who answers. */
export function startAnswer(routed: StartRoute): Said {
  switch (routed.route) {
    case "private": { const { title, lines } = privateAnswerOnStart(routed.topic); return said("about", title, lines); }
    case "set-up": return routed.kind === "wing" ? said("said", "Opens Wing analysis", ["The wing's own page under FEA, a new wing from the example."], { kind: "wing" })
      : routed.kind === "repair" ? said("said", "Opens Patch repair", ["The repair's own page under FEA, with the repair this browser holds or the example."], { kind: "repair" })
      : routed.kind === "joint" ? said("said", "Opens Bonded joint", ["The joint's own page under FEA; a sentence that states the joint is planned there."], { kind: "joint" })
      : routed.kind === "bolted" ? said("said", "Opens Bolted joint", ["The bolted joint's own conversation; a sentence that states the joint is worked there."], { kind: "bolted" })
      : routed.kind === "scarf" ? said("said", "Opens Scarf repair", ["The scarf's own conversation; a sentence that states the scarf is worked there."], { kind: "scarf" })
      : said("said", "Coupon test set up", ["The model tree now holds a coupon's tabs."], { kind: routed.kind });
    case "library-part": return said("said", `Opens ${PART_TITLE}`, ["The part's page, with the sentence: its agents start from the library's design."]);
    case "not-here": return said("said", "You are in FEA", ["Say what to analyse, or ask a question about it."]);
    case "open": return said("said", `Opens ${TARGET_TITLES[routed.target]}`);
    case "general": return said("general", "Answered in words from our theory pages", [], { named: routed.named });
  }
}

/** What the start box does with a sentence before any model (`components/workspace/use-start.tsx`): a draft is the API's (`modelAnswer`),
 * so here it only names who makes it. */
export function workspaceAnswer(routed: WorkspaceAsk): Said {
  switch (routed.route) {
    case "draft": return said("draft", "A first draft", [`Made by the API, then shown on the ${routed.page} CAD page`], { page: routed.page });
    case "workspace-open": return said("said", `Opens ${TARGET_TITLES[routed.target]}`, [], { target: routed.target });
    case "workspace-pick": return said("ask", "Which section should take this?", ["FEA", "CAD", "Laminate"]);
  }
}

/** A talk: the earlier messages, then the question, each routed and answered on the same scene; the chat's own memory of the last
 * question and the element last spoken of is kept as the component keeps it (`thread` and `about` in coupon-chat.tsx). */
export function talk(question: Question, modelReads: boolean): { route: AnyRoute; said: Said; routed: ChatRoute | StartRoute | WingAsk | RepairAsk | CadAsk | WingCadAsk | RepairCadAsk | WorkspaceAsk | PartAsk | JointAsk | BoltedAsk | ScarfAsk } {
  const s = scene(question, modelReads);
  let last: { route: AnyRoute; said: Said; routed: ChatRoute | StartRoute | WingAsk | RepairAsk | CadAsk | WingCadAsk | RepairCadAsk | WorkspaceAsk | PartAsk | JointAsk | BoltedAsk | ScarfAsk } | null = null;
  let shown = question.asking === "change"; // a change shown over the part, which "apply" and "ignore" answer (cad-chat.tsx)
  let asked: RepairAsk | undefined; // what the repair's chat read the message before as: a fragment leans on it (repair-chat.tsx)
  const before: string[] = []; // what the engineer said to the wing, the coupon or the repair before this message (wing-chat.tsx, coupon-chat.tsx, ADR-0099 amendment 22; repair-chat.tsx, ADR-0136 amendment 15)
  let worked: WingSaid | null = null; // the wing's last answer with a working, which "show me the working" shows again (wing-chat.tsx, ADR-0160)
  for (const text of [...(question.after ?? []), question.ask]) {
    if (question.page in REPAIR_HELD) { // the repair's chat reads by its own patterns (ADR-0136); with a model, a planned request is the API's (ADR-0144, step 5)
      const held = REPAIR_HELD[question.page];
      const routed: RepairAsk = routeRepairAsk(text, held.report?.kind ?? "flush", asked, modelReads, false, [...before]);
      asked = routed.route === "repair-plan" ? undefined : routed; // a plan's sentence is no reading a fragment leans on (repair-chat.tsx)
      before.push(text);
      const stated = withStated(routed, text, before);
      // one change to try (ADR-0165 amendment 1): as suggestFor in repair-chat.tsx, the card of the API's answer for the repair on the page
      last = { route: routed.route, said: routed.route === "repair-suggest" && held.report ? repairSuggested(question.page) : repairAnswer(stated, repairWithSafety(held, stated)), routed };
      continue;
    }
    if (question.page === "repair-new") { // no repair is held: a sentence that states one is planned on none, and a question of the result is told so
      const routed: RepairAsk = routeRepairAsk(text, "flush", asked, modelReads, true);
      asked = routed.route === "repair-plan" ? undefined : routed;
      last = { route: routed.route, said: routed.route === "repair-plan" ? said("plan", "Planned with no repair on the page")
        : routed.route === "repair-reference" ? repairAnswer(routed, { repair: EMPTY_REPAIR, report: null, slice: null, sliceStale: false, needs: [] }) : NO_REPAIR, routed };
      continue;
    }
    if (question.page in CAD_HELD) { // the CAD assistant reads by its own patterns, with no model yet (ADR-0149)
      const held = CAD_HELD[question.page];
      const routed = routeCadAsk(text, held.shape, { blank: !held.shape, pending: shown, plates: held.plates });
      if (routed.route === "cad-change") shown = true; // the page shows it over the part and waits for Apply
      if (routed.route === "cad-apply" || routed.route === "cad-ignore") shown = false;
      last = { route: routed.route, said: cadAnswer(routed, held.shape), routed };
      continue;
    }
    if (question.page in WING_CAD_HELD) { // the wing's CAD assistant reads by its own patterns, with no model yet (ADR-0156)
      const shape = WING_CAD_HELD[question.page];
      const routed = routeWingCadAsk(text, shape, { pending: shown });
      if (routed.route === "wing-cad-change") shown = true; // the page shows it over the wing and waits for Apply
      if (routed.route === "wing-cad-apply" || routed.route === "wing-cad-ignore") shown = false;
      last = { route: routed.route, said: wingCadAnswer(routed, shape), routed };
      continue;
    }
    if (question.page in REPAIR_CAD_HELD) { // the repair's CAD assistant reads by its own patterns, with no model yet (ADR-0157)
      const shape = REPAIR_CAD_HELD[question.page];
      const routed = routeRepairCadAsk(text, shape, { pending: shown });
      if (routed.route === "repair-cad-change") shown = true; // the page shows it over the repair and waits for Apply
      if (routed.route === "repair-cad-apply" || routed.route === "repair-cad-ignore") shown = false;
      last = { route: routed.route, said: repairCadAnswer(routed, shape), routed };
      continue;
    }
    if (question.page in BOLTED_HELD) { // the bolted joint's conversation (bolted-chat.tsx, ADR-0236)
      const route: BoltedAsk["route"] = asksWhy(text, Object.keys(BOLTED_HELD[question.page]).length > 0) ? "general" : modelReads ? "bolted-plan" : "bolted-unread";
      const routed: BoltedAsk = { route };
      last = { route, routed, said: route === "general" ? said("said", "Answered from our pages") : route === "bolted-plan" ? said("plan", "Planned with the bolted joint of the conversation")
        : said("said", "Not read", ["Sentences can't be read here right now, so nothing was worked. Try again later."]) };
      continue;
    }
    if (question.page in SCARF_HELD) { // a flush scarf's conversation (scarf-chat.tsx, ADR-0243 amendment 3)
      const route: ScarfAsk["route"] = scarfAsksWhy(text) ? "general" : modelReads ? "scarf-plan" : "scarf-unread", routed: ScarfAsk = { route };
      last = { route, routed, said: route === "general" ? said("said", "Answered from our pages") : modelReads ? said("plan", "Planned with the scarf of the conversation")
        : said("said", "Not read", ["Sentences can't be read here right now, so nothing was worked. Try again later."]) };
      continue;
    }
    if (question.page === "joint-new") { // no joint is held: a sentence is planned on none, and a question of the result is told so
      const routed = routeJointAsk(text, modelReads);
      const shown = routed.route === "joint-plan" ? said("plan", "Planned with no joint on the page") : routed.route === "joint-help" ? jointHelp() : NO_JOINT;
      last = { route: routed.route, said: said(shown.kind, shown.heading, shown.lines), routed };
      continue;
    }
    if (question.page === "joint") { // the joint's chat (joint-chat.tsx, ADR-0184 amendment 2): with a model a sentence is the API's plan
      const view = viewAsked(text); // another view asked for and nothing else (amendment 35), with no model
      if (view) { last = { route: "joint-view", said: said("said", `Opens ${view === "chat" ? "the chat" : view.toUpperCase()}`), routed: routeJointAsk(text, modelReads) }; continue; }
      const routed = routeJointAsk(text, modelReads);
      const shown = routed.route === "joint-plan" ? said("plan", "Planned with the joint on the page")
        : routed.route === "joint-answer" ? jointAnswer(routed.asks, JOINT_HELD.report, text, false, JOINT_HELD.joint)
          : routed.route === "joint-place" ? jointAtPlace(text) : jointHelp();
      last = { route: routed.route, said: said(shown.kind, shown.heading, shown.lines, { asks: (shown as { asks?: string }).asks }), routed };
      continue;
    }
    if (question.page === "wing" || question.page === "wing-caps") { // the wing's chat reads by its own patterns (ADR-0128); with a model, and the wing kept as on the hosted site, a planned request is the API's (ADR-0144, step 5)
      const routed = routeWingAsk(text, modelReads);
      const shown = WING_ANSWERS[question.page];
      // one change to try (ADR-0165): as suggestFor in wing-chat.tsx, the card of the API's answer for the wing on the page
      const answer: WingSaid = routed.route === "wing-suggest" ? wingSuggested(question.page) : workingAgain(routed, worked, before) ?? wingAnswer(routed, shown.report, shown.wing, before);
      before.push(text);
      if (answer.working) worked = answer;
      last = { route: routed.route, said: answer, routed };
      continue;
    }
    if (question.page === "part") { // the part's chat plans a message with the API (part-chat.tsx, ADR-0172) and nothing changes until the
      // plan is approved, so the page's own answer is the card's heading, as on a coupon's page; a question of rules or theory is answered
      // from our pages, whose sections the API finds (ADR-0127 amendment 1), so here its heading only says where it is answered from
      if (readPartAsk(text, question.asking === "plan", !!question.damaged).route === "part-reference") {
        const routed: PartAsk = { route: "part-reference" };
        last = { route: routed.route, said: said("reference", "Answered from our reference pages", []), routed };
        continue;
      }
      const routed: ChatRoute = { route: "plan", reply: question.asking === "plan" };
      // a part solved: the plan's answer step, once its solve is done, read from the result as part-plan.tsx reads it
      const solved = question.solved ? partSolved(question) : null;
      last = { route: routed.route, said: solved ? partAnswerSaid(partPlanAnswer(text, solved.result, solved.map as never))
        : said("plan", routed.reply ? "Planning again with your answer" : "A plan to approve", [], { reply: routed.reply }), routed };
      continue;
    }
    if (question.page === "workspace") { // the start box of the workspace (ADR-0124), which drafts a part with a model reading (ADR-0163)
      const routed = routeWorkspace(text, { modelReads, plates: true });
      last = { route: routed.route, said: workspaceAnswer(routed), routed };
      continue;
    }
    if (question.page === "start") { // the FEA assistant of a blank project, which reads no setup (ADR-0124)
      const routed = routeStart(text, question.named ?? null);
      last = { route: routed.route, said: startAnswer(routed), routed };
      continue;
    }
    s.state = { ...s.state, before: [...before] }; // what was said before it, as coupon-chat.tsx passes it (ADR-0099 amendment 22)
    before.push(text);
    const routed = routeMessage(text, s.state);
    const answer = firstSolved(pageAnswer(text, s, routed), s);
    if ((routed.route === "value" || routed.route === "follow-up") && (answer.kind === "values" || answer.kind === "extremes")) {
      s.state = { ...s.state, thread: routed.question, about: null };
    }
    if (routed.route === "element" && typeof answer.data.element === "string") s.state = { ...s.state, about: Number(answer.data.element) };
    if (routed.route === "followed" && answer.kind === "rows") { // the switch stays as the message set it, as the page's form does
      s.form = { ...s.form, ...(answer.data.rows as StudioForm) };
      s.state = { ...s.state, form: s.form };
    }
    last = { route: routed.route, said: answer, routed };
  }
  return last!;
}

/** What is wrong with an answer, by the expectations and the rules every answer keeps: none when it holds. */
export function faults(question: Question, answer: Said): string[] {
  return [...expected(question.answer ?? {}, answer), ...rules(question, answer)];
}

/** What the answer misses of what its bank expects of the page's own answer. */
function expected(e: Expected, answer: Said): string[] {
  const out: string[] = [];
  const text = [answer.heading, ...answer.lines].join("\n");
  const data = answer.data;
  if (e.kind !== undefined && answer.kind !== e.kind) out.push(`kind ${answer.kind}, expected ${e.kind}`);
  if (e.heading !== undefined && answer.heading !== e.heading) out.push(`heading “${answer.heading}”, expected “${e.heading}”`);
  if (e.opens !== undefined && !new RegExp(`^${e.opens}\\b`).test(answer.heading)) out.push(`heading “${answer.heading}” does not open with “${e.opens}”`);
  for (const words of e.says ?? []) if (!text.includes(words)) out.push(`does not say “${words}”`);
  for (const words of e.never ?? []) if ((words === "safe" ? text.replace(/\bfactors? of safety\b/gi, "") : text).toLowerCase().includes(words.toLowerCase())) out.push(`says “${words}”`);
  if (e.term !== undefined && data.term !== e.term) out.push(`term ${String(data.term)}, expected ${e.term}`);
  if (e.criterion !== undefined && data.criterion !== e.criterion) out.push(`criterion ${String(data.criterion)}, expected ${e.criterion}`);
  if (e.step !== undefined && data.step !== e.step) out.push(`step ${String(data.step)}, expected ${e.step}`);
  if (e.element !== undefined && data.element !== e.element) out.push(`element ${String(data.element)}, expected ${e.element}`);
  // a wing's or a repair's answer carries its mark (`said.mark`, picked on the 3D view as it is given); a coupon's and a part's say so in data
  const marked = !!(answer as { mark?: unknown }).mark || data.marked === true;
  if (e.marks !== undefined && marked !== e.marks) out.push(e.marks ? "marks no place on the model" : "marks a place on the model");
  if (e.confirmed !== undefined && data.confirmed !== e.confirmed) out.push(`confirmed ${String(data.confirmed)}, expected ${e.confirmed}`);
  if (e.plies !== undefined && JSON.stringify(data.plies) !== JSON.stringify(e.plies)) out.push(`plies ${JSON.stringify(data.plies)}, expected ${JSON.stringify(e.plies)}`);
  if (e.columns !== undefined && JSON.stringify(data.columns) !== JSON.stringify(e.columns)) out.push(`quantities ${JSON.stringify(data.columns)}, expected ${JSON.stringify(e.columns)}`);
  if (e.change !== undefined && JSON.stringify(data.change) !== JSON.stringify(e.change)) out.push(`change ${JSON.stringify(data.change)}, expected ${JSON.stringify(e.change)}`);
  if (e.sweep !== undefined && JSON.stringify(data.sweep) !== JSON.stringify(e.sweep)) out.push(`sweep ${JSON.stringify(data.sweep)}, expected ${JSON.stringify(e.sweep)}`);
  for (const list of ["supports", "loads"] as const) {
    const want = e.plate?.[list], got = (data.plate as Record<string, unknown[]> | undefined)?.[list];
    if (want !== undefined && JSON.stringify(got) !== JSON.stringify(want)) out.push(`${list} ${JSON.stringify(got)}, expected ${JSON.stringify(want)}`);
  }
  if (e.rows !== undefined) {
    const rows = (data.rows ?? {}) as Record<string, string>;
    for (const [key, value] of Object.entries(e.rows)) if (rows[key] !== value) out.push(`row ${key} = ${rows[key] ?? "unset"}, expected ${value}`);
  }
  return out;
}

/** The rules every answer keeps, whatever was asked and whoever read it. */
function rules(question: Question, answer: Said): string[] {
  const out: string[] = [];
  const text = [...(answer.opening ? [answer.opening] : []), answer.heading, ...answer.lines].join("\n");
  // a question is never a row of the setup: "what is ASTM D3039?" or "how did you get 16740 N?" changes nothing (criterion 1, ADR-0100); a
  // point read ("how far does this point move?") adds a place to read the answer at and changes no model (ADR-0171 amendment 3); a part
  // opened as the open-hole coupon goes to the FEA page and changes nothing on the part (ADR-0171 amendment 6); values compared and a formula written leave the joint as
  // it is (ADR-0184 amendments 32 and 38)
  const changes = answer.kind === "rows" || answer.kind === "preview" || (answer.kind === "proposal" && Object.keys((answer.data.proposals ?? {}) as object).length > 0)
    || (answer.kind === "plan" && ((answer.data.plan as PlanSeen | undefined)?.steps ?? []).some((s) => !["check", "run", "solve", "qa", "answer", "compare", "derive", "improve", "probe", "coupon"].includes(s.tool)));
  if (changes && question.kind !== "change" && question.kind !== "command") out.push(`a question changed the setup: ${answer.lines.join(", ")}`);
  // every answer, whatever was asked (criterion 8 and ADR-0091): short, and in the product's own words
  const banned = bannedIn(text);
  if (banned.length) out.push(`names ${banned.join(", ")}`);
  if (answer.heading.length > 60) out.push(`heading of ${answer.heading.length} characters (60 at most)`);
  return out;
}

/** Whether a factor of safety the scarf's planner lists is one its plan counts, or compares: the scarf's page doesn't list that beside the plan as "not counted" (`factorsIn`, scarf-chat.tsx). */
const inThePlan = (part: ProposalAnswer["unread"][number]) => part.reason === "factor_stated" && !!part.factor && (part.factor.at.includes(COUNTED) || part.factor.compared);

/** A request the page sends a model's reader in the API, as the page builds it (coupon-chat.tsx): the reading of a question of the results,
 * the setup's proposals, or the answer in words to a question of why; a plan on a kept project (`plans`), a first draft (`drafts`), or a
 * plan on a part the page holds (`part-plans`, part-chat.tsx: `{ask, part_map, setup}`, ADR-0171, with the `damaged` part it holds, ADR-0237, and the places clicked, ADR-0255), or on the repair the page holds
 * (`repair-plans`, repair-chat.tsx: `{ask, repair}`, ADR-0144 build step 5). */
export type ModelRequest = { reader: "result-questions" | "proposals" | "result-answers" | "questions" | "plans" | "drafts" | "part-plans" | "repair-plans" | "joint-plans" | "bolted-plans" | "scarf-plans";
  body: Record<string, unknown> };

/** What the page sends a model for a question, with a model reading as on the hosted site, in the order it sends them: a question of the
 * results is read first, and the setup's proposals are asked only when that reading kept nothing (`readWithModel`). None when the page
 * answers the question itself. The real-model run (`scripts/assistant-live.py`) sends these to the API's own readers. */
export function modelRequests(question: Question): ModelRequest[] {
  const s = scene(question, true);
  const { route, routed } = talk(question, true);
  // the FEA assistant of a blank project sends a question to the theory pages' reader, with the kinds of work it can set up (ADR-0124);
  // the coupon chat sends one of meaning with no kind, since its work is set up (ADR-0121 amendment 5)
  if (route === "general") return [{ reader: "questions", body: { question: question.ask, kinds: question.page === "start" ? [...ASKED_KINDS] : [], ...(question.page.startsWith("bolted") ? { about: "repair" } : {}) } }];
  if (route === "why") return s.facts ? [{ reader: "result-answers", body: { question: question.ask, facts: s.facts } }] : [];
  // a part and more typed in the start box is drafted first (ADR-0163)
  if (route === "draft") return [{ reader: "drafts", body: { ask: question.ask } }];
  // a sentence of a change and a run is planned on the project the page keeps (ADR-0144), and a reply to the plan's question with the
  // sentence it answers, as planFor in coupon-chat.tsx sends it; with no earlier sentence in the bank there is nothing to send
  if (route === "plan") {
    const asked = question.asking === "plan" ? question.after?.at(-1) : undefined;
    if (question.asking === "plan" && !asked) return [];
    const ask = asked ? `${asked.replace(/[.\s]+$/, "")}. ${question.ask}` : question.ask;
    // a part is not a kept project: its map and the setup the page holds go with the sentence (askPartPlan in lib/studio-api.ts)
    // with `past`, the jobs the API itself would find and show the planner go with it (ADR-0222 amendment 5): the reader has no database
    if (question.page === "part") return [{ reader: "part-plans", body: { ask, part_map: partMap(question), setup: partSetup(question), ...partDamaged(question), ...partPicks(question),
      ...(question.past ? { past_jobs: pastJobs(question) } : {}) } }];
    // a blank coupon takes the test its statement names before the plan is made, as the coupon chat sets it (ADR-0144 amendment 11)
    const test = "test" in routed && typeof routed.test === "string" ? routed.test : null;
    const form = test ? withTest(s.form, test).form : s.form;
    return [{ reader: "plans", body: { ask, content: { form, plate: s.state.plate ?? emptyPlate() } } }];
  }
  // a repair is not a kept project either: its description as the page holds it goes with the sentence (askRepairPlan, repair-chat.tsx)
  if (route === "repair-plan") {
    const held = question.page === "repair-new" ? { repair: {} } : REPAIR_HELD[question.page];
    return held ? [{ reader: "repair-plans", body: { ask: question.ask, repair: held.repair } }] : [];
  }
  // a joint is not a kept project: its table as the page holds it goes with the sentence (askJointPlan, joint-chat.tsx)
  if (route === "joint-plan") return [{ reader: "joint-plans", body: { ask: question.ask, joint: question.page === "joint-new" ? {} : JOINT_HELD.joint } }];
  // nor a bolted joint: the values its conversation holds go with the sentence (askBoltedPlan, bolted-chat.tsx)
  if (route === "bolted-plan") return [{ reader: "bolted-plans", body: { ask: question.ask, bolted: BOLTED_HELD[question.page] } }];
  if (route === "scarf-plan") return [{ reader: "scarf-plans", body: { ask: question.ask, scarf: SCARF_HELD[question.page] } }];
  // a value at a place: the result's reader, with the hole on offer where the result has one (askPlace in coupon-chat.tsx)
  if (route === "place") return s.fields ? [{ reader: "result-questions", body: resultOffer(s.fields, question.ask, s.picked) }] : [];
  if (route !== "model") return [];
  const out: ModelRequest[] = [];
  if (s.fields && modelAsksResults(question.ask, s.form, true)) out.push({ reader: "result-questions", body: resultOffer(s.fields, question.ask, s.picked) });
  const plate = plateToSetUp(question.page) ? { plate: plateOffer(s.form, emptyPlate(), []) } : {};
  // a plate is offered wherever plates are, as on the hosted site (couponOffer's third argument, ADR-0088 amendment 9); a card's own
  // question the message answers goes with it (`answers`)
  out.push({ reader: "proposals", body: { product: "coupon", message: question.ask, conditions: [], ...couponOffer(s.form, plateToSetUp(question.page), true), ...plate,
    ...(question.answers ? { asked: question.answers } : {}) } });
  return out;
}

/** A reader's answer in the real-model run: the API's response to one request, or none when the call failed. */
export type Reading = { reader: ModelRequest["reader"]; response: Record<string, unknown> | null; error?: string };

/** What the page shows for a question once the API's readers have answered with a real model, as `readWithModel` and `answerWhy` show it:
 * a typed question of the results answered from the stored result, a question asked back, a card of proposals, an answer in words, or,
 * when the model kept nothing, the page's own reading. */
export function modelAnswer(question: Question, readings: Reading[]): Said {
  const s = scene(question, true);
  const text = question.ask;
  let parts: ProposalAnswer["unread"] = [];
  let dropped: ProposalAnswer["dropped"] = []; // what the model read and the guard refused: the page says it, each with why
  for (const r of readings) {
    // as planFor and the plan card show it (ADR-0144): the plan's steps, its question back, or why there is none; the repair's chat the same
    if (r.reader === "plans" || r.reader === "repair-plans" || r.reader === "joint-plans" || r.reader === "bolted-plans" || r.reader === "scarf-plans") {
      if (!r.response) return said("failed", "No plan right now", ["The plan could not be made. Try again."]);
      const plan = planSeen(r.response);
      if (plan.state === "unavailable") break; // no model: the page reads the sentence as before
      // the card lists what no step takes beside a proposed or a refused plan (plan-card.tsx), and the judge reads it there too
      const unread = plan.state === "proposed" || plan.state === "refused"
        ? unreadLines(((plan.unread ?? []) as ProposalAnswer["unread"]).filter((p) => !inThePlan(p))).map((u) => `“${u.quote}”: ${u.words}`) : [];
      // a plan of one case of a sentence's several names that case above its steps, as the card does (plan-card.tsx, ADR-0144 amendment 5)
      const of = plan.state === "proposed" ? planCase({ cases: plan.cases ?? [], case: plan.case ?? null }) : null;
      const lines = plan.state === "proposed" ? [...(of ? [`Case ${of.n} of ${of.of}: ${of.words}`] : []), ...plan.steps.map((s) => `${s.role}: ${s.line ?? s.tool}`)]
        : plan.state === "question" ? [customerText(plan.question) ?? "Which region do you mean?"]
        : [customerText(plan.reason) ?? (plan.state === "capped" ? "Today's plans are used. Messages are read the usual way until midnight UTC."
          : "It could not be done with the steps on offer.")];
      return said("plan", planHeading(plan), [...lines, ...unread], { plan });
    }
    if (r.reader === "part-plans") { // as part-chat.tsx and the part's plan card show it (ADR-0172): the page has no other reading to fall back on
      if (!r.response) return said("failed", "No plan right now", ["The plan could not be made. Try again."]);
      const plan = planSeen(r.response);
      if (plan.state === "unavailable") return said("failed", "No plan right now", [customerText(plan.reason) ?? NO_PART_PLANS], { plan });
      const unread = plan.state === "proposed" || plan.state === "refused"
        ? unreadLines((plan.unread ?? []) as ProposalAnswer["unread"]).map((u) => `“${u.quote}”: ${u.words}`) : [];
      const reasons = refusalLines(plan.reason ?? null); // a refused plan's reasons a line each, as PartPlanCard gives them
      // a question the server asked on a setup not ready lists the steps read above it, the check aside, as PlanFrame does (ADR-0172
      // amendment 1)
      const read = plan.state === "question" ? plan.steps.filter((s) => s.tool !== "check").map((s) => `Read: ${s.line ?? s.tool}`) : [];
      const lines = plan.state === "proposed" ? [...plan.steps.map((s) => `${s.role}: ${s.line ?? s.tool}`), ...plan.steps.flatMap((s) => s.warnings ?? []).map((w) => `Check before you approve: ${w}`)]
        : plan.state === "question" ? [...read, customerText(plan.question) ?? "Which region do you mean?"]
        : reasons.length ? reasons : [plan.state === "capped" ? "Today's plans are used. Messages are read the usual way until midnight UTC."
          : "It could not be done with the steps on offer."];
      return said("plan", planHeading(plan), [...lines, ...unread], { plan });
    }
    if (r.reader === "drafts") { // as the start box and the CAD page's first card show it (ADR-0163)
      if (!r.response) return said("failed", "No first draft right now", ["The draft could not be made. Try again."]);
      const plan = planSeen(r.response);
      if (plan.state === "unavailable" || plan.state === "capped") return workspaceAnswer(routeWorkspace(text, { modelReads: false, plates: true }));
      if (plan.state === "question") return said("draft", "One question first", [customerText(plan.question) ?? "Which size do you mean?"], { plan });
      if (plan.state === "refused") return said("draft", "No first draft for that", [customerText(plan.reason) ?? "It could not be made from the templates on offer."], { plan });
      return said("draft", "A first draft", plan.steps.map((s) => s.line ?? s.tool), { plan });
    }
    if (r.reader === "questions") { // as fea-start.tsx shows it: the prose, the sections it was answered from, and a kind of work offered
      if (!r.response) return said("failed", "The question could not be answered", ["Try again."]);
      const answer = r.response as unknown as GeneralAnswer;
      const { prose, sources } = generalLines(answer);
      if (question.page !== "start") { // as answerMeaning in coupon-chat.tsx: the first sentence as the heading, the sections under Details
        const covered = answer.covered && sources.length > 0;
        const { heading, more } = prose.length ? headed(prose, "Answered in words") : { heading: "Not in our theory pages yet", more: [] };
        return said("general", heading,
          [...more, ...(!prose.length ? ["Ask about the setup instead, for example “is it ready to run?”."] : covered ? ["From our theory pages."] : [])],
          { covered, sources: covered ? sources : [] });
      }
      const offered = answer.start && answer.start !== "none" ? answer.start : null;
      return said("general", prose.length ? "Answered in words" : sources.length ? "Our theory pages hold this" : "Our theory pages do not cover that yet",
        [...prose, ...(sources.length ? [`Read: ${sources.join("; ")}`] : []), ...(offered ? [`Offers: set up a ${offered} test`] : [])],
        { covered: answer.covered, start: offered ?? "none", sources });
    }
    if (r.reader === "result-answers") {
      if (!r.response) return said("failed", "No answer right now", ["That question could not be answered right now. Try again in a moment."]);
      const answer = r.response as unknown as ResultAnswer;
      const lines = whyLines(answer, false, readAt(s.facts));
      return said("why", lines.heading, [...lines.more, lines.note], { covered: answer.covered, sources: lines.sources });
    }
    if (r.reader === "result-questions") {
      const reading = r.response as unknown as ResultReading | null;
      if (!reading) continue; // no answer: the setup's reading goes on
      const request = reading.request;
      if (request?.kind === "failure") return { ...pageAnswer(text, s, { route: "failure" }), data: { request } };
      // the API's reader answers it from the run's stored result, which no check here holds: what the page sends is the reading
      if (request?.kind === "place") return said("place", "Read at a place", [JSON.stringify(request.place), String(request.quantity)], { request });
      const asked = request ? questionFrom(request) : null;
      if (asked) { const answer = pageAnswer(text, s, { route: "value", question: asked }); return { ...answer, data: { ...answer.data, request } }; }
      const back = customerText(reading.question);
      if (back) return said("ask", "One question", [back], { request: null });
      continue;
    }
    const answer = r.response as unknown as ProposalAnswer | null;
    if (answer && (answer.proposals.length || answer.question || answer.supports.length || answer.loads.length)) {
      // as the proposal card shows them (proposalLines in coupon-chat.tsx): the label, the value, and how it was written where the API changed it
      const lines = [...answer.proposals.map((p) => ({ label: proposalLabel(p), value: p.value, unit: p.unit ?? "", note: proposalNote(p) })),
        ...plateLines(answer)]
        .map((l) => `${l.label}: ${l.value}${l.unit ? ` ${l.unit}` : ""}${l.note ? ` (${l.note})` : ""}`);
      // as the proposal card shows them: the ask for a change to try, said as answered once the rows are applied (ADR-0152 amendment 1);
      // what a card making the coupon a plate cannot set yet is read again on the plate (ADR-0088 amendment 9)
      const unread = resultOnceSolved(asksSuggestion(text) ? suggestionOnApply(unreadLines(answer.unread)) : plateLater(unreadLines(answer.unread), answer, s.form),
        askedOfResult(text));
      return said("proposal", "Read from your message", [...lines, ...(answer.question ? [answer.question] : []), ...unread.map((u) => `“${u.quote}”: ${u.words}`)],
        { proposals: Object.fromEntries(answer.proposals.map((p) => [p.key, p.value])), supports: answer.supports.map((x) => x.region), loads: answer.loads.map((x) => x.region) });
    }
    parts = answer?.unread ?? [];
    dropped = answer?.dropped ?? [];
  }
  if (asksUnread(text, !!s.fields)) return pageAnswer(text, s, { route: "unread" });
  const patterns = pageAnswer(text, s, { route: "patterns" });
  // as the page says it (notApplied in coupon-chat.tsx): "Read, but not applied", each refused item with why, before what was not used
  const refused = dropped.map((d) => `Read, but not applied: ${d.key}: ${d.reason}`);
  if (patterns.kind !== "rows" && (parts.length || refused.length))
    return said("redirect", parts.length ? "Read, but nothing to enter" : "Read, but not applied", [...refused, ...unreadLines(parts).map((u) => `“${u.quote}”: ${u.words}`)]);
  return patterns;
}

const sameRegion = (a: string, b: string) => {
  const words = (name: string) => name.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean).sort().join(" ");
  return words(a) === words(b);
};

/** What is wrong with what the page shows after a real model read the question, by what the bank says a model should make of it and the
 * rules every answer keeps. The judge reads the rest (`live.judge`). */
export function liveFaults(question: Question, readings: Reading[], answer: Said): string[] {
  const out = rules(question, answer);
  const live = question.live ?? {};
  const failed = readings.filter((r) => r.error).map((r) => `${r.reader}: ${r.error}`);
  if (failed.length) out.push(`no answer from ${failed.join("; ")}`);
  if (live.request) {
    const got = readings.find((r) => r.reader === "result-questions")?.response?.request as Record<string, unknown> | null | undefined;
    const want = live.request;
    if (want.kind === "none") { if (got) out.push(`read as a ${String(got.kind)} question, expected none`); }
    else if (!got) out.push(`no question of the results read, expected ${want.kind}`);
    else {
      if (got.kind !== want.kind) out.push(`read as ${String(got.kind)}, expected ${want.kind}`);
      const same = (a: unknown, b: unknown[]) => JSON.stringify([...(a as unknown[] ?? [])].sort()) === JSON.stringify([...b].sort());
      if (want.quantities && !same(got.quantities, want.quantities)) out.push(`quantities ${JSON.stringify(got.quantities)}, expected ${JSON.stringify(want.quantities)}`);
      if (want.plies && !same(got.plies, want.plies)) out.push(`plies ${JSON.stringify(got.plies)}, expected ${JSON.stringify(want.plies)}`);
      if (want.element !== undefined && got.element !== want.element) out.push(`element ${String(got.element)}, expected ${String(want.element)}`);
      if (want.sense !== undefined && want.sense !== null && got.sense !== want.sense) out.push(`sense ${String(got.sense)}, expected ${want.sense}`);
      const sorted = (v: unknown): string => JSON.stringify(v, (_, x) => (x && typeof x === "object" && !Array.isArray(x) ? Object.fromEntries(Object.entries(x).sort()) : x));
      if (want.place && sorted(got.place) !== sorted(want.place)) out.push(`place ${JSON.stringify(got.place)}, expected ${JSON.stringify(want.place)}`);
      if (want.quantity && got.quantity !== want.quantity) out.push(`quantity ${String(got.quantity)}, expected ${want.quantity}`);
    }
  }
  if (live.proposals) {
    const got = (answer.data.proposals ?? {}) as Record<string, string>;
    for (const [key, value] of Object.entries(live.proposals)) {
      const ok = got[key] !== undefined && (got[key] === value || (Number.isFinite(Number(value)) && Number(got[key]) === Number(value)));
      if (!ok) out.push(`proposes ${key} = ${got[key] ?? "nothing"}, expected ${value}`);
    }
  }
  if (live.plate) {
    for (const [list, want] of [["supports", live.plate.supports ?? []], ["loads", live.plate.loads ?? []]] as const) {
      const got = (answer.data[list] ?? []) as string[];
      for (const region of want) if (!got.some((g) => sameRegion(g, region))) out.push(`no ${list === "supports" ? "support" : "load"} on the ${region}; ${list}: ${got.join(", ") || "none"}`);
    }
  }
  if (live.start !== undefined && answer.data.start !== live.start) out.push(`offers ${String(answer.data.start)}, expected ${live.start}`);
  if (readings.some((r) => r.reader === "drafts")) { // the contract every draft keeps, and the draft the bank expects (`plan-faults.ts`)
    const got = readings.find((r) => r.reader === "drafts")?.response;
    out.push(...draftFaults(live.draft, got ? planSeen(got) : null));
  }
  if (readings.some((r) => r.reader === "plans")) { // the contract every plan keeps, and the plan the bank expects (`plan-faults.ts`)
    const got = readings.find((r) => r.reader === "plans")?.response;
    out.push(...planFaults(live.plan, got ? planSeen(got) : null, scene(question, true).form));
  }
  for (const reader of ["repair-plans", "joint-plans", "bolted-plans", "scarf-plans"] as const) { // the same on a repair, whose runs keep their own order, a joint and a bolted one
    if (!readings.some((r) => r.reader === reader)) continue;
    const got = readings.find((r) => r.reader === reader)?.response;
    out.push(...planFaults(live.plan, got ? planSeen(got) : null));
  }
  if (readings.some((r) => r.reader === "part-plans")) { // the same on a part, whose solve is its run (`contractFaults`)
    const got = readings.find((r) => r.reader === "part-plans")?.response;
    out.push(...planFaults(live.plan, got ? planSeen(got) : null));
  }
  if (live.covered !== undefined && answer.data.covered !== live.covered) out.push(`covered ${String(answer.data.covered)}, expected ${live.covered}`);
  return out;
}

export { ROUTES, START_ROUTES };
