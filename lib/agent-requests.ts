/** A request worked as stages of agents (ADR-0191): the API's answer read and checked, the three calls the page makes, and what the stage
 * card says of it. The API lists the stages and keeps them; the page asks for one step at a time (`advanceRequest`) and carries each
 * working stage's plan through the plan's own routes, as it carries any plan (ADR-0144). Nothing here decides a stage. */
import { apiPath, readPartDrawn, readPlanOutput, StudioError, studioCall, type PartDrawn, type Plan } from "./studio-api";
import { customerText } from "./studio-copy";

export const REQUEST_STATES = ["staged", "working", "waiting", "question", "refused", "unavailable", "capped", "done", "stopped"] as const;
export type RequestState = (typeof REQUEST_STATES)[number];
/** The pages a part's request sent before its part may go to whole, when the sentence is that page's own work (ADR-0191 amendment 21):
 * the server's closed list (`orchestrator.OPENS`). A name not here is read as none. */
export const OPENED_PAGES = ["coupon", "joint"] as const;
export type OpenedPage = (typeof OPENED_PAGES)[number];
export const STAGE_STATES = ["planned", "waiting", "done", "skipped", "failed"] as const;
export type StageState = (typeof STAGE_STATES)[number];

export type Stage = {
  n: number;
  id: string;
  /** the agents' names, and as shown ("Layup", "FEA") */
  agents: string[];
  shown: string[];
  does: string;
  words: string[];
  fromResult: boolean;
  onlyReads: boolean;
  approval: "none" | "engineer";
  state: StageState;
  plan: Plan | null;
  /** the agent each step of the plan is shown under, by the step's number */
  stepAgents: Record<number, string>;
  facts: Record<string, unknown> | null;
  note: string | null;
  /** what the engineer asked to change before approving, in their words and in order (ADR-0191 amendment 7) */
  changes: string[];
  /** a Verification agent's stage (ADR-0221 amendment 1): its pass rule and the rounds worked; null for any other stage */
  verifying: Verification | null;
};

/** One round of a verification, as the server worked it: its number, how it ended and its answer in sentences, the first the verdict. */
export type VerificationRound = { n: number; of: number; state: string; answer: string[];
  /** the one question the round asks, or the one step it offers, in the server's words; null when it ended or offers neither */
  question: string | null; step: string | null };
/** What a Verification agent's stage keeps: the rule's lines for the engineer to confirm (none while it asks a question first), then
 * each round. */
export type Verification = { lines: string[]; question: string | null; rounds: VerificationRound[] };

export type AgentRequest = {
  id: string;
  kind: string;
  /** the kept project it was asked on; null for a repair's, which is no kept project (ADR-0191 amendment 10) */
  project: string | null;
  ask: string;
  state: RequestState;
  stages: Stage[];
  question: string | null;
  reason: string | null;
  calls: number;
  mostCalls: number;
  /** the numbers the sentence writes that no step's quote or value holds, no plan lists as not read and no stage still to be planned
   * carries, as written (ADR-0206 amendment 3); null when the server did not count them */
  notPlaced: string[] | null;
  /** the page the whole sentence goes to, when it is that page's own work and no stage is listed (ADR-0191 amendment 21) */
  opens: OpenedPage | null;
};

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const isText = (v: unknown): v is string => typeof v === "string" && v.length > 0;
const texts = (v: unknown): string[] => (Array.isArray(v) ? v.filter(isText) : []);
const unreadable = () => new StudioError("The answer could not be read. Reload the page and try again.");

function readVerification(raw: unknown): Verification | null {
  if (!isObject(raw)) return null;
  const rule = isObject(raw.rule) ? raw.rule : null;
  const rounds = (Array.isArray(raw.rounds) ? raw.rounds : []).filter(isObject).flatMap((round): VerificationRound[] =>
    (typeof round.n === "number" && isText(round.state) ? [{ n: round.n, of: typeof round.of === "number" ? round.of : round.n, state: round.state, answer: texts(round.answer),
      question: round.state === "ask" && isObject(round.fix) && isText(round.fix.says) ? round.fix.says : null,
      step: round.state === "fix" && isObject(round.fix) && isText(round.fix.says) ? round.fix.says : null }] : []));
  return { lines: rule ? [...texts(rule.lines), ...texts(rule.article_lines)] : [], question: isText(raw.question) ? raw.question : null, rounds };
}

function readStage(raw: unknown): Stage {
  if (!isObject(raw) || typeof raw.n !== "number" || !isText(raw.id) || !(STAGE_STATES as readonly unknown[]).includes(raw.state)) throw unreadable();
  const agents = texts(raw.agents);
  const shown = texts(raw.shown);
  if (!agents.length || shown.length !== agents.length) throw unreadable();
  let plan: Plan | null = null;
  if (isObject(raw.plan)) plan = readPlanOutput(raw.plan);
  const stepAgents: Record<number, string> = {};
  if (isObject(raw.step_agents)) for (const [n, name] of Object.entries(raw.step_agents)) if (isText(name) && Number.isInteger(Number(n))) stepAgents[Number(n)] = name;
  return {
    n: raw.n, id: raw.id, agents, shown, does: isText(raw.does) ? raw.does : "", words: texts(raw.words), fromResult: raw.from_result === true,
    onlyReads: raw.only_reads === true, approval: raw.approval === "none" ? "none" : "engineer", state: raw.state as StageState, plan, stepAgents,
    facts: isObject(raw.facts) ? raw.facts : null, note: isText(raw.note) ? raw.note : null, changes: texts(raw.changes),
    verifying: readVerification(raw.verification),
  };
}

export function readAgentRequest(payload: unknown): AgentRequest {
  if (!isObject(payload) || !isText(payload.id) || !(isText(payload.project) || payload.project === null) || !isText(payload.ask) || !(REQUEST_STATES as readonly unknown[]).includes(payload.state)) throw unreadable();
  const stages = (Array.isArray(payload.stages) ? payload.stages : []).map(readStage).sort((a, b) => a.n - b.n);
  return {
    id: payload.id, kind: isText(payload.kind) ? payload.kind : "", project: payload.project, ask: payload.ask, state: payload.state as RequestState, stages,
    question: isText(payload.question) ? payload.question : null, reason: isText(payload.reason) ? payload.reason : null,
    calls: typeof payload.calls === "number" ? payload.calls : 0, mostCalls: typeof payload.most_calls === "number" ? payload.most_calls : 0,
    notPlaced: Array.isArray(payload.not_placed) ? texts(payload.not_placed) : null,
    opens: (OPENED_PAGES as readonly unknown[]).includes(payload.opens) ? (payload.opens as OpenedPage) : null,
  };
}

const requestsOf = (apiBase: string, project: string) => apiPath(apiBase, `/v1/projects/${encodeURIComponent(project)}/requests`);

/** The engineer's sentence listed as stages on the project as the server holds it. A 404 means requests are not worked as stages
 * here (`noStages`): the page plans the sentence as before. */
export async function askRequest(apiBase: string, project: string, ask: string, signal?: AbortSignal): Promise<AgentRequest> {
  return readAgentRequest(await studioCall(requestsOf(apiBase, project), { method: "POST", body: JSON.stringify({ ask }), signal }, "the stages"));
}

export async function readRequest(apiBase: string, project: string, request: string, signal?: AbortSignal): Promise<AgentRequest> {
  return readAgentRequest(await studioCall(`${requestsOf(apiBase, project)}/${encodeURIComponent(request)}`, { method: "GET", signal }, "reading the stages"));
}

/** One step of the request, at the stage it stands at: a stage that only reads is read, any other is planned for approval, and a stage
 * whose plan ended is closed. A 409 means it moved on meanwhile: read it again. */
export async function advanceRequest(apiBase: string, project: string, request: string, signal?: AbortSignal): Promise<AgentRequest> {
  return readAgentRequest(await studioCall(`${requestsOf(apiBase, project)}/${encodeURIComponent(request)}/advance`, { method: "POST", body: "{}", signal }, "the next stage"));
}

/** The stage that waits for approval planned again with what the engineer wants changed, in their words (ADR-0191 amendment 7): the
 * plan that comes back takes the place of the one that waited. A change that could not be planned (422) and a stage no longer waiting
 * (409) leave the stage as it was, with the reason as the error's words. */
export async function changeStage(apiBase: string, project: string, request: string, n: number, change: string, signal?: AbortSignal): Promise<AgentRequest> {
  return readAgentRequest(await studioCall(`${requestsOf(apiBase, project)}/${encodeURIComponent(request)}/stages/${n}/change`,
    { method: "POST", body: JSON.stringify({ change }), signal }, "the change"));
}

/** The requests of a page that keeps no project (ADR-0191 amendments 10 and 11): what the page holds goes with the sentence and with
 * every later call (`held`: a repair's description; a part's map and setup), as it goes with that page's plans. The answers are a
 * project's request's. */
function heldRequests(path: string) {
  const of = (apiBase: string, request: string) => apiPath(apiBase, `${path}/${encodeURIComponent(request)}`);
  const post = (body: unknown, signal?: AbortSignal) => ({ method: "POST", body: JSON.stringify(body), signal });
  return {
    ask: async (apiBase: string, ask: string, held: object, signal?: AbortSignal): Promise<AgentRequest> =>
      readAgentRequest(await studioCall(apiPath(apiBase, path), post({ ask, ...held }, signal), "the stages")),
    read: async (apiBase: string, request: string, signal?: AbortSignal): Promise<AgentRequest> =>
      readAgentRequest(await studioCall(of(apiBase, request), { method: "GET", signal }, "reading the stages")),
    /** one step, on what the page holds now: the stage the request stands at is planned on it, or closed */
    advance: async (apiBase: string, request: string, held: object, signal?: AbortSignal): Promise<AgentRequest> =>
      readAgentRequest(await studioCall(`${of(apiBase, request)}/advance`, post(held, signal), "the next stage")),
    change: async (apiBase: string, request: string, n: number, change: string, held: object, signal?: AbortSignal): Promise<AgentRequest> =>
      readAgentRequest(await studioCall(`${of(apiBase, request)}/stages/${n}/change`, post({ ...held, change }, signal), "the change")),
    /** the engineer's word to go on at a Verification agent's stage (ADR-0221 amendment 1): the yes to its pass rule, or the next round */
    round: async (apiBase: string, request: string, n: number, held: object, signal?: AbortSignal): Promise<AgentRequest> =>
      readAgentRequest(await studioCall(`${of(apiBase, request)}/stages/${n}/round`, post(held, signal), "the comparison")),
  };
}

const repairRequests = heldRequests("/v1/workspace/repair-requests");
/** A bonded joint's requests (amendment 11): `held` is `{ joint }`. */
export const jointRequests = heldRequests("/v1/workspace/joint-requests");
/** A part's requests (amendment 11): `held` is `{ part_map, setup }`. */
export const partRequests = heldRequests("/v1/part-requests");

/** A stage that states the part's shape (ADR-0206 amendment 9): the CAD agent's alone, the first of a request asked before its part.
 * Its plan is not approved as a setup's is: it is drawn (`drawPartStage`). */
export const statesShape = (stage: Stage | undefined): boolean => !!stage && stage.agents.length === 1 && stage.agents[0] === "cad";

/** The kept model a request asked before its part is named on (ADR-0206 amendment 10): the model the drawn part became, sent with
 * the request's next step once the page holds the part and knows the model, until the request says it goes with one. Null otherwise. */
export const modelToName = (request: AgentRequest, keptAs: string | null, partHeld: boolean): string | null =>
  keptAs && partHeld && request.project === null && statesShape(request.stages[0]) ? keptAs : null;

/** The shape a request's first stage states, drawn on the engineer's word: the STEP file the page then opens as one brought in, or why
 * it cannot be drawn. The stage's plan ends done with it. A 409 means no shape of the request waits to be drawn. */
export async function drawPartStage(apiBase: string, request: string, n: number, held: { part_map?: unknown; setup?: unknown } = {}, signal?: AbortSignal): Promise<PartDrawn> {
  // `held`: the part's map and setup as the page holds them, sent when the stage changes named sizes of a part held (ADR-0215): the
  // setup is carried over to the part drawn again
  return readPartDrawn(await studioCall(apiPath(apiBase, `/v1/part-requests/${encodeURIComponent(request)}/stages/${n}/draw`),
    { method: "POST", body: JSON.stringify({ part_map: held.part_map, setup: held.setup }), signal }, "drawing the part"));
}

export const askRepairRequest = (apiBase: string, ask: string, repair: unknown, signal?: AbortSignal) => repairRequests.ask(apiBase, ask, { repair }, signal);
export const readRepairRequest = (apiBase: string, request: string, signal?: AbortSignal) => repairRequests.read(apiBase, request, signal);
export const advanceRepairRequest = (apiBase: string, request: string, repair: unknown, signal?: AbortSignal) => repairRequests.advance(apiBase, request, { repair }, signal);
export const changeRepairStage = (apiBase: string, request: string, n: number, change: string, repair: unknown, signal?: AbortSignal) =>
  repairRequests.change(apiBase, request, n, change, { repair }, signal);

/** True when an answer means no request is worked as stages here: the page plans the sentence as before. */
export const noStages = (error: unknown): boolean => error instanceof StudioError && (error.status === 404 || error.status === 503);

/** The stage the request stands at: the first neither done nor skipped; null once every stage has ended. */
export const currentStage = (request: AgentRequest): Stage | null => request.stages.find((s) => s.state !== "done" && s.state !== "skipped") ?? null;

/** Whether the page asks for the request's next step by itself: stages are listed or one has just ended, and nothing waits for the engineer. */
export const movesOn = (request: AgentRequest): boolean => request.state === "staged" || request.state === "working";

/** Whether the request has ended: nothing more will happen to it. */
export const requestEnded = (request: AgentRequest): boolean => !["staged", "working", "waiting"].includes(request.state);

/** The working stages the page approves by itself, once the engineer has approved the request (ADR-0191 amendment 8: one approval a
 * request): each whose plan is proposed and not yet sent for approval, by the stage's number. `flows` says where the page's copy of
 * each stage's plan stands. A plan of damage on the part waits all the same (ADR-0237): the damage is drawn on the model, and the
 * engineer says it is the one meant before anything is solved with it. */
export function approvedOnward(request: AgentRequest, approved: boolean, flows: Record<number, { stage: string; problem: string | null }>): number[] {
  if (!approved || request.state !== "waiting") return [];
  return request.stages.filter((s) => !s.onlyReads && s.state === "waiting" && s.plan?.state === "proposed" && flows[s.n]?.stage === "proposed" && !flows[s.n].problem
    && !s.plan.steps.some((step) => step.tool === "damage"))
    .map((s) => s.n);
}

/** Whether a working stage comes after this one: its approval then covers more than itself. */
export const laterWork = (request: AgentRequest, n: number): boolean => request.stages.some((s) => s.n > n && !s.onlyReads);

/** What a Verification agent's stage waits on the engineer for (ADR-0221 amendment 1); null for any other stage, and once it has ended
 * or its step is approved and running. `answer`: it asked a question before it could state a rule. `confirm`: its pass rule, before
 * anything is compared. `step`: a round offered one step, a plan to approve or to go on without. `further`: a round asked a question,
 * and going on checks further. */
export function verificationAsks(stage: Stage | null | undefined): "answer" | "confirm" | "step" | "further" | null {
  const held = stage?.verifying;
  if (!stage || !held || stage.state !== "waiting") return null;
  if (!held.lines.length) return held.question ? "answer" : null;
  if (!held.rounds.length) return "confirm";
  if (stage.plan) return stage.plan.state === "proposed" ? "step" : null;
  return "further";
}

/** A verification's last round as the card says it: which round of how many, its verdict first, then what it found, each sentence the
 * server's own. Null before any round. */
export function verificationRound(stage: Stage): { round: string; verdict: string | null; compared: string[]; question: string | null; step: string | null; more: string[] } | null {
  const last = stage.verifying?.rounds.at(-1);
  if (!last) return null;
  const question = customerText(last.question), step = customerText(last.step);
  // the question or the step is said once, on its own line: the answer's sentence that carries it is left out
  const said = last.answer.map((line) => customerText(line)).filter(isText).filter((line) => !(question && line.endsWith(question)) && !(step && line.endsWith(step)));
  const rest = said.slice(1);
  // the lines compared come first in an answer, each "…: ours …, the target …"
  const compared = rest.filter((line) => /: ours .*, the target /.test(line));
  return { round: `Round ${last.n} of ${last.of}`, verdict: said[0] ?? null, compared, question, step, more: rest.filter((line) => !compared.includes(line)) };
}

/** The card's heading and the words beside it. */
export function stageHeading(request: AgentRequest): { heading: string; aside: string } {
  const of = request.stages.length;
  const at = currentStage(request);
  if (request.state === "done") return { heading: of === 1 ? "Done" : `Done · ${of} stages`, aside: "" };
  if (request.state === "stopped") return { heading: "Stopped", aside: at ? `at stage ${at.n} of ${of}` : "" };
  if (request.state === "capped") return { heading: "Stopped at its limit", aside: "" };
  if (!at) return { heading: `${of} ${of === 1 ? "stage" : "stages"}`, aside: "" };
  const asks = verificationAsks(at);
  const aside = asks === "confirm" ? "Nothing is compared until you confirm" : asks === "step" ? "Nothing changes until you approve"
    : asks ? "Waiting for you" : at.onlyReads ? "Reading only" : at.state === "waiting" && at.plan?.state === "proposed" ? "Nothing changes until you approve" : "";
  return { heading: of === 1 ? "One stage" : `Stage ${at.n} of ${of}`, aside };
}

/** How a stage's row is marked: as its own state, with the stage the request stands at shown as under way. */
export function stageMark(request: AgentRequest, stage: Stage): "done" | "running" | "failed" | "skipped" | "planned" | "waiting" {
  if (stage.state !== "planned") return stage.state;
  return movesOn(request) && currentStage(request)?.n === stage.n ? "running" : "planned";
}

const number = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const signed = (v: number): string => `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(3)}`;

/** What a stage that only read found, in the engine's own words and numbers: the change it suggests, then why, the lowest margin before
 * and after and the mass it adds; for the Report agent's stage (ADR-0192), that the report is written and the verdict it carries, as the
 * analysis gives it. Empty when it found nothing to show. */
export function factLines(stage: Stage): { found: string | null; more: string[] } {
  const facts = stage.facts;
  if (!facts) return { found: null, more: [] };
  if (facts.tool === "write_report") {
    const verdict = Array.isArray(facts.verdict) ? facts.verdict.filter(isText).map((line) => customerText(line)).filter(isText) : [];
    return { found: "The report is written.", more: verdict.slice(0, 1) };
  }
  const found = customerText(isText(facts.change) ? facts.change : isText(facts.reason) ? facts.reason : null);
  const more: string[] = [];
  const why = customerText(isText(facts.why) ? facts.why : null);
  if (why && isText(facts.change)) more.push(why);
  const before = number(facts.lowest_margin_before), after = number(facts.lowest_margin_after), mass = number(facts.mass_added);
  const parts: string[] = [];
  if (before !== null && after !== null) parts.push(`Lowest margin ${signed(before)} to ${signed(after)}`);
  if (mass !== null) parts.push(`${signed(mass)} ${isText(facts.mass_unit) ? facts.mass_unit : "kg"}`);
  if (parts.length) more.push(`${parts.join(", for ")}.`);
  return { found, more };
}

/** The report a Report agent's stage wrote (ADR-0192), by its id, once the stage is done; null for any other stage. */
export function reportOf(stage: Stage): string | null {
  const facts = stage.facts;
  return stage.state === "done" && facts?.tool === "write_report" && isText(facts.report) ? facts.report : null;
}

/** Why a request ended with nothing more to do, in words the page may show; null when it simply finished. */
/** A stage's note as its row says it: none once the stage is done, and none where the card's last line says the same words (a
 * question back, why the request stopped), which are said once, there. */
export function stageNote(request: AgentRequest, stage: Stage): string | null {
  if (!stage.note || stage.state === "done" || stage.note === endedWords(request)) return null;
  return `${stage.state === "skipped" ? "Skipped: " : ""}${stage.note}`;
}

/** What the request's sentence writes and no step uses (ADR-0206 amendment 3), said under the stages so no number is dropped without
 * a word; null when every number is placed, listed or waiting, or the server did not count them. */
export function notPlacedWords(request: AgentRequest): string | null {
  const left = request.notPlaced ?? [];
  if (!left.length) return null;
  return `Written in your message and used by no step: ${left.join(", ")}. Say what ${left.length === 1 ? "it is" : "they are"} for, and ${left.length === 1 ? "it is" : "they are"} planned.`;
}

/** What the page says of a sentence that was never read, where there is no part yet to plan it on: the assistant could not be reached or
 * the day's limit is reached. Null when the request was answered, so the page says what the part itself lacks. */
export function unreadWords(request: Pick<AgentRequest, "state" | "reason"> | null): { title: string; text: string } | null {
  if (request && request.state !== "unavailable" && request.state !== "capped") return null;
  if (request?.state === "capped") {
    const said = customerText(request.reason);
    return { title: "Today's requests are used", text: `${said ? `${said[0].toUpperCase()}${said.slice(1)}. ` : ""}You can ask again after midnight UTC.` };
  }
  return { title: "Your message was not read", text: "The assistant that reads messages can't be reached right now, so nothing was worked. Nothing is wrong with your message: send it again later." };
}

export function endedWords(request: AgentRequest): string | null {
  if (request.state === "done" || !requestEnded(request)) return null;
  if (request.state === "question") return customerText(request.question) ?? "Which part do you mean?";
  const said = customerText(request.reason);
  if (request.state === "capped") return said ? `${said[0].toUpperCase()}${said.slice(1)}. Ask for what is left in a new message.` : "This request reached its limit. Ask for what is left in a new message.";
  if (request.state === "refused") return said ?? "It could not be listed as work for the agents here.";
  return said ?? "It stopped before the end.";
}
