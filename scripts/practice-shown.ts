/** What the pages decide themselves in a practice problem's attempt (ADR-0212), with the pages' own code and no browser: where the
 * workspace's start box sends a statement (`routeWorkspace`, `namedDesignStarts`, `readsAsPlate`, `plateNeedsAPart`, `startsAPart`, `startWay`, `draftOutcome`, as `components/workspace/use-start.tsx`
 * reads them, the model reading and plates offered as on the site), where a message on the part's page goes (`readPartAsk`, and the
 * composer's `MAX_MESSAGE`), and, once a stage's plan is approved and its solve has ended, each
 * answer the page gives from the result (`partPlanAnswer`, as `components/workspace/part-plan.tsx` gives it) and what it reports to
 * the plan (`kindViews`, `kindReports`); and a confirmed plate's checks and answers, as its card gives them (`plateAnswer`). Reads a JSON list of asks from the file named, prints a JSON list of answers in their order.
 * Run by `scripts/practice-run.py`: `npx tsx scripts/practice-shown.ts asks.json`, from the repository's root. */
import { readFileSync } from "node:fs";
import { draftOutcome, routeWorkspace } from "../lib/draft";
import { readPartAsk } from "../lib/part-chat";
import { partPlanAnswer } from "../lib/part-page";
import { asksPlace, placeAsked, placeShown, placeStepAnswer } from "../lib/place-answer";
import { kindReports, kindViews, type PlanAnswer, readyToAnswer } from "../lib/plan-kinds";
import { namedDesignStarts, plateNeedsAPart, startsAPart, startWay, statesSizes } from "../lib/part-start";
import { readQa } from "../lib/plan-qa";
import { planCount } from "../lib/plan-steps";
import { readsAsPlate } from "../lib/reading";
import { resultOffer } from "../lib/result-question";
import { factsOf, readAt, whyLines } from "../lib/result-why";
import { failureStepAnswer } from "../lib/result-failure";
import { plannedAnswer } from "../lib/studio-answer";
import { type Fields, MAX_MESSAGE, type PartMap, type PartSolve, type PlaceReading, type Plan, type ResultAnswer, type ResultRequest } from "../lib/studio-api";
import { printed } from "../lib/studio-colors";
import { asksTrust, trustAnswer, trustOf } from "../lib/trust-answer";

type Ask =
  | { kind: "start"; message: string; named?: string | null; platesOnModel?: boolean; startOnModel?: boolean }
  | { kind: "draft"; plan: Plan }
  | { kind: "route"; message: string; asking: boolean }
  | { kind: "plan"; plan: Plan; map: PartMap; solve: PartSolve | null; solveProblem: string | null }
  | { kind: "plate"; result: string | null; fields: Fields }
  | { kind: "plate answer"; result: string | null; fields: Fields; explanation: { facts: Record<string, unknown> } | null; question: string; quote: string | null;
      read: { place: Record<string, unknown>; quantity: string } | null; request?: ResultRequest | null; at?: PlaceReading | null; words?: ResultAnswer | null };

/** The start box's first reading of a statement, as `start()` of the opening chat reads it on the site (a model reads, plates are offered):
 * a first draft on a template's CAD page, a section opened, the three offered, and whether it starts a part. `named` is the name the
 * library's find says the words call a design by (`designNamed`); `namedDesign`, whether the statement is that design's part (ADR-0215);
 * `needsAPart`, whether a plate held or loaded at a point or a corner starts as a part on every deployment (ADR-0206 amendment 27);
 * `readsAsPlate`, whether it is read into the plate's card before any way is taken (ADR-0233; ADR-0212 amendment 11);
 * `way`, the way the box takes (`startWay`) where the agents work in stages and the deployment says what `platesOnModel` and
 * `startOnModel` say (ADR-0206 amendments 16 and 33; ADR-0212 amendment 6). */
function start(ask: Extract<Ask, { kind: "start" }>) {
  if (ask.message.length > MAX_MESSAGE) return { route: "too long" };
  const read = routeWorkspace(ask.message, { modelReads: true, plates: true });
  const asBefore = routeWorkspace(ask.message, { modelReads: false, plates: true });
  return { route: read.route, page: read.route === "draft" ? read.page : null, target: read.route === "workspace-open" ? read.target : null,
    startsAPart: startsAPart(ask.message, read), statesSizes: statesSizes(ask.message),
    namedDesign: namedDesignStarts(ask.message, ask.named ?? null, (words) => routeWorkspace(words, { modelReads: true, plates: true })),
    readsAsPlate: readsAsPlate(ask.message, read),
    needsAPart: plateNeedsAPart(ask.message, read, { plates: true }),
    way: startWay(ask.message, read, { modelReads: true, staged: true, platesOnModel: ask.platesOnModel === true,
      startOnModel: ask.startOnModel === true, plates: true }),
    asBefore: asBefore.route === "workspace-open" ? asBefore.target : null };
}

/** What the start box does with the draft the API answers (`draftOutcome`): a draft opened on its page, a question, a refusal, or as before. */
function draft(ask: Extract<Ask, { kind: "draft" }>) {
  const outcome = draftOutcome(ask.plan);
  return { show: outcome.show, page: outcome.show === "open" ? outcome.draft.page : null,
    words: outcome.show === "question" || outcome.show === "refused" ? outcome.words : null };
}

function route(ask: Extract<Ask, { kind: "route" }>) {
  if (ask.message.length > MAX_MESSAGE) return { route: "too long" };
  return { route: readPartAsk(ask.message, ask.asking).route };
}

/** A part's plan after its approval, as the plan's card carries it: the solve as the page holds it, each answer step given once every
 * step before it is done, and the reports the card sends; `ended` once every step has ended. */
function carried(ask: Extract<Ask, { kind: "plan" }>) {
  const { plan, map, solve, solveProblem } = ask;
  const answers: Record<number, PlanAnswer> = {};
  const result = solve?.state === "done" ? solve.result : null;
  const views = () => kindViews(plan, { approved: true, check: null, answers, map, solve, solveProblem });
  for (const step of plan.steps) {
    if (step.tool !== "answer" || !result || !readyToAnswer(views(), step.n)) continue;
    answers[step.n] = partPlanAnswer(step.question ?? plan.ask, result, map, plan.steps);
  }
  const shown = views();
  return {
    answers: plan.steps.filter((s) => answers[s.n]).map((s) => ({ n: s.n, question: s.question ?? plan.ask, ...answers[s.n] })),
    reports: kindReports("part", shown, {}).filter((r) => r.state !== "running"),
    ended: planCount(shown).ended,
  };
}

/** A confirmed plate's answer step given as its card gives it (`plan-card.tsx`; ADR-0212 amendment 11): the trust answer, the first ply
 * to fail (ADR-0099 amendment 17), a value at a place, an answer in words from the run's fact sheet, or the verdict beside its number.
 * What the card asks the API for on the way is asked back (`needs`: the reading of a place in words, the value at it, the answer in
 * words) and given here on the next ask, null where the API could not. */
function plateAnswer(ask: Extract<Ask, { kind: "plate answer" }>): { answer: PlanAnswer } | { needs: "request" | "at" | "words"; with: unknown } {
  const { fields, question, result, read } = ask;
  if (asksTrust(question)) {
    const said = trustAnswer(trustOf(fields, result, false, readQa({ result }, fields).checks.find((c) => c.id === "mesh") ?? null, printed), printed, question);
    return { answer: { state: "done", heading: said.title, more: said.lines, note: null } };
  }
  const first = failureStepAnswer(question, fields, printed);
  if (first) return { answer: first };
  const facts = factsOf(ask.explanation);
  const inWords = (): ReturnType<typeof plateAnswer> => {
    if (facts && ask.words === undefined) return { needs: "words", with: facts };
    const lines = facts && ask.words ? whyLines(ask.words, false, readAt(facts)) : null;
    return { answer: lines?.prose.length ? { state: "done", heading: lines.heading, more: lines.more, note: lines.note } : plannedAnswer(question, fields, printed) };
  };
  const atPlace = (place: unknown, quantity: unknown): ReturnType<typeof plateAnswer> =>
    ask.at === undefined ? { needs: "at", with: { place, quantity } } : ask.at === null ? inWords() : { answer: placeStepAnswer(placeShown(ask.at)) };
  if (read) return atPlace(read.place, read.quantity);
  const asked = placeAsked(question, ask.quote);
  if (!asksPlace(asked)) return inWords();
  if (ask.request === undefined) return { needs: "request", with: resultOffer(fields, asked, null) };
  const r = ask.request;
  return r?.kind === "place" && r.place && r.quantity ? atPlace(r.place, r.quantity) : inWords();
}

const asks = JSON.parse(readFileSync(process.argv[2], "utf8")) as Ask[];
const answer = (ask: Ask) => (ask.kind === "start" ? start(ask) : ask.kind === "draft" ? draft(ask) : ask.kind === "route" ? route(ask)
  : ask.kind === "plate" ? readQa({ result: ask.result }, ask.fields) : ask.kind === "plate answer" ? plateAnswer(ask) : carried(ask));
process.stdout.write(JSON.stringify(asks.map(answer)) + "\n");
