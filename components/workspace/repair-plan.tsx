"use client";

import { useEffect, useMemo, useRef, type ReactNode } from "react";
import { repairReferences, reportRepairPlanStep } from "@/lib/studio-api";
import { answersGiven, kindReports, kindViews, readyToAnswer, refusalLines, repairPlanAnswer, repairRuns, saidOnce, waitingWords, withSection, type KindFlow,
  type RepairRuns } from "@/lib/plan-kinds";
import { bondWords, CARRIES_IS_NOT_THE_STRENGTH, LET_GO_IS_NOT_THE_STRENGTH, NOT_THE_STRENGTH, pliesNotChecked, pliesProgress, pliesWords, sliceWords, type RepairPliesJob } from "@/lib/repair";
import { PlanAnswerBlock, PlanFrame, PlanWaiting } from "@/components/studio/plan-card";
import { planCount } from "@/lib/plan-steps";
import { statedFactors, type FactorSaid } from "@/lib/repair-safety";
import { beforeSaid, isCard, questionAnswered, repairWorked, type RepairCardAnswer } from "@/lib/repair-card";
import { formOf } from "@/lib/joint-card";
import type { RepairSaid, RepairTopic } from "@/lib/repair-chat";
import { repairEmpty, sameRepair } from "@/lib/repair";
import type { PlanAnswer } from "@/lib/plan-kinds";
import type { StepView } from "@/lib/plan-steps";
import { keepUnits } from "@/lib/number-format";
import { customerText } from "@/lib/studio-copy";
import { showModel } from "@/lib/work-view";
import { AnswerCard } from "./answer-card";
import { heldOf, useRepair } from "./repair-context";
import { RepairAnswerCard, SliceCard } from "./repair-answer-card";
import { RunNote, withFactorWorked } from "./repair-run-factor";
import { Sweep } from "./repair-sweep";
import { Doing, explained, NotAnswered, OldAnswer } from "./talk-parts";

const SERVER_RUNS = new Set(["sweep", "solve", "bond"]);
const RUNS = new Set([...SERVER_RUNS, "plies"]); // what makes the button "Approve and run"

/** The steps that give something of their own: a plan with none of them only states the repair or changes it. */
const ENDS = new Set([...RUNS, "use_pick", "answer"]);
type OnFlow = (update: (flow: KindFlow) => KindFlow) => void;
const answered = (onFlow: OnFlow, n: number, given: PlanAnswer, more: Partial<KindFlow> = {}) => onFlow((f) => ({ ...f, ...more, answers: { ...f.answers, [n]: given } }));
const CHANGED: PlanAnswer = { state: "failed", heading: "The repair changed before this was answered", more: [], note: null };
const asAnswer = (a: RepairCardAnswer): PlanAnswer => ({ state: "done", heading: a.heading, more: a.lines, note: null, question: a.question, asks: a.asks, form: a.form, ...(a.counted ? { counted: true } : {}) });
/** What could not be answered, named: a result the page has not worked says what it needs, and any other question is said not to be worked here. */
const gap = (said: RepairSaid, question = ""): PlanAnswer => ({ state: "failed", ...(said.kind === "ask" && question ? { question } : {}), ...(said.kind === "none" || said.kind === "ask" || said.kind === "other-case" ? { heading: said.heading, more: said.lines } : { heading: "That question is not worked for a repair yet", more: [] }), note: null });

/** Carries an approved plan on the page, and gives its steps as they stand. A plies' run (amendment 8) takes minutes, so the page starts it
 * as its own job once every step before it is done on the repair the plan left, follows it as the page follows its own, and reports it as
 * it starts and ends. Each answer step is answered as the repair's chat would, and reported. In the conversation (`talk`) each answer
 * keeps what it was worked with, and a repair stated or changed with nothing asked is answered for every part of the question before it (`last`), or
 * whole (ADR-0136 amendment 10). `said` is every message the person sent up to the plan: a factor of safety stated in them is counted
 * (amendment 14). */
function useRepairPlan(flow: KindFlow, onFlow: OnFlow, { said, talk = false, last = [], onRun, onEnded }: { said: readonly string[]; talk?: boolean; last?: RepairCardAnswer[]; onRun?: () => void; onEnded?: () => void }): StepView[] {
  const ctx = useRepair();
  const { apiBaseUrl } = ctx;
  const { plan, stage } = flow;
  const messages = useRef(said);
  messages.current = said;
  const hasPlies = plan.steps.some((s) => s.tool === "plies");
  const words = said.join("\n"); // by the messages' words: the list is made anew each time
  const views = useMemo(() => kindViews(plan, { approved: stage === "approved", check: null, answers: flow.answers, factor: statedFactors("", words ? words.split("\n") : []),
    ...(hasPlies ? { plies: flow.plies ?? null, pliesProblem: flow.pliesProblem ?? null } : {}) }),
  [plan, stage, flow.answers, hasPlies, flow.plies, flow.pliesProblem, words]);

  // each answer, once every step before it is done and the page has worked by hand the repair the plan left
  const asking = useRef(new Set<number>());
  const leftNow = flow.left !== null && JSON.stringify(ctx.repair) === flow.left;
  const ready = leftNow && !!ctx.answer && !ctx.stale && !ctx.working;

  // the plies' run, once every step before it is done and the repair the plan left is the page's: started once, then followed as the
  // page follows its own run (the job the page keeps is this plan's while its id is the one started here)
  const pliesStep = plan.steps.find((s) => s.tool === "plies");
  const starting = useRef(false);
  const { carryPlies, plies: pagePlies } = ctx;
  useEffect(() => {
    if (stage !== "approved" || !pliesStep || flow.plies || flow.pliesProblem || starting.current) return;
    if (!readyToAnswer(views, pliesStep.n) || views.find((v) => v.n === pliesStep.n)?.state !== "planned") return;
    if (flow.left !== null && !leftNow) {
      starting.current = true;
      onFlow((f) => ({ ...f, pliesProblem: "The repair changed before the run started, so it was not started" }));
      return;
    }
    if (!ready) return;
    starting.current = true;
    void carryPlies(0).then((got) => onFlow((f) => got && "job" in got ? { ...f, plies: got.job }
      : { ...f, pliesProblem: got?.problem ?? "The run could not be started. Try again." }));
  }, [stage, pliesStep, flow.plies, flow.pliesProblem, flow.left, leftNow, ready, views, carryPlies, onFlow]);
  useEffect(() => {
    if (!flow.plies || !pagePlies || pagePlies.job_id !== flow.plies.job_id || pagePlies === flow.plies) return;
    onFlow((f) => (f.plies && f.plies.job_id === pagePlies.job_id ? { ...f, plies: pagePlies } : f));
  }, [flow.plies, pagePlies, onFlow]);
  useEffect(() => {
    if (stage !== "approved") return;
    // stated or changed in the conversation with nothing asked: answered for the question before it, or whole
    if (talk && plan.steps.every((s) => !ENDS.has(s.tool)) && !flow.answers[0] && !asking.current.has(0)) {
      if (!leftNow) { answered(onFlow, 0, CHANGED); return; }
      if (!ready || views.some((v) => v.state === "failed")) return;
      const held = heldOf(ctx), before = last.filter((a) => !["carries", "bond"].includes(a.asks));
      const asked: (RepairCardAnswer | null)[] = before.length ? before : [null], now = ctx.answer!, messagesNow = messages.current;
      asking.current.add(0);
      withFactorWorked(apiBaseUrl, held, asked.map((again) => again?.question ?? ""), messagesNow, (counted) => {
        const found = asked.map((again, k) => questionAnswered(again?.question ?? "", again && again.form !== "explanation" ? again.form : "number", counted[k], messagesNow, "again").found);
        const lead = found.find(isCard), was = flow.repairBefore && lead ? beforeSaid(flow.repairBefore.report, now.report, lead.asks, lead.counted) : null;
        const [first, ...also] = saidOnce(found.map((f, k) => (isCard(f) ? asAnswer(f === lead && was ? { ...f, lines: [...f.lines, was] } : f) : gap(f, asked[k]?.question))), (a) => a.heading);
        answered(onFlow, 0, also.length ? { ...first, also } : first, { repairWorked: repairWorked(now, held.slice) });
      });
      return;
    }
    for (const step of plan.steps) {
      if (step.tool !== "answer" || flow.answers[step.n] || asking.current.has(step.n) || !readyToAnswer(views, step.n)) continue;
      if (flow.left !== null && !leftNow) {
        asking.current.add(step.n);
        onFlow((f) => ({ ...f, answers: { ...f.answers, [step.n]: { state: "failed", heading: "The repair changed before this was answered", more: [], note: null } } }));
        continue;
      }
      if (!ready) continue;
      asking.current.add(step.n);
      const question = step.question ?? plan.ask, changed = plan.steps.some((s) => s.n < step.n && !RUNS.has(s.tool) && s.tool !== "answer"), now = ctx.answer!, messagesNow = messages.current;
      const held = heldOf(ctx), kept = { repairWorked: repairWorked(now, held.slice) };
      withFactorWorked(apiBaseUrl, held, [question], messagesNow, ([counted]) => {
        if (talk) {
          const { found, explains } = questionAnswered(question, formOf(step.change?.form), counted, messagesNow, changed ? "changed" : true);
          if (isCard(found) && !explains) { answered(onFlow, step.n, asAnswer(found), kept); return; }
          if (!isCard(found) && !explains) { answered(onFlow, step.n, gap(found, question)); return; }
          answered(onFlow, step.n, { state: "running", heading: null, more: [], note: null });
          void explained(apiBaseUrl, question).then((prose) => answered(onFlow, step.n, isCard(found) ? { ...asAnswer(found), prose }
            : prose ? { state: "done", heading: null, more: [], note: null, prose, question } : { state: "failed", heading: "Our pages do not cover that yet", more: [], note: null }, kept));
          return;
        }
        const { kind, ...answer } = repairPlanAnswer(question, counted, messagesNow, changed);
        if (kind !== "reference" || !apiBaseUrl) { answered(onFlow, step.n, kind === "ask" ? { ...answer, question } : answer); return; }
        answered(onFlow, step.n, { state: "running", heading: null, more: [], note: null });
        repairReferences(apiBaseUrl, question).catch(() => []).then((sections) => answered(onFlow, step.n, withSection(answer, kind, sections)));
      });
    }
  }, [stage, plan, views, flow.answers, flow.left, flow.repairBefore, leftNow, ready, ctx, apiBaseUrl, onFlow, talk, last]);

  // each answer is reported to the plan as it starts and ends; a report that does not go through is not tried again
  const sent = useRef(new Set<string>());
  useEffect(() => {
    if (stage !== "approved" || !apiBaseUrl) return;
    const due = kindReports("repair", views, flow.reported).filter((r) => !sent.current.has(`${r.n}:${r.state}`));
    if (!due.length) return;
    for (const r of due) {
      sent.current.add(`${r.n}:${r.state}`);
      void reportRepairPlanStep(apiBaseUrl, plan.id, r.n, r.state, r.note).catch(() => undefined);
    }
    onFlow((f) => ({ ...f, reported: { ...f.reported, ...Object.fromEntries(due.map((r) => [r.n, r.state])) } }));
  }, [views, stage, flow.reported, apiBaseUrl, plan.id, onFlow]);

  // a plan of one case of several: once every step has ended, every change and run done, the next case is planned, once; a case whose
  // change or run failed stops the chain there (ADR-0144 amendment 7, as a coupon's, amendment 5)
  const ranAll = stage === "approved" && planCount(views).ended && views.every((v) => v.tool === "answer" || v.state === "done");
  const told = useRef(ranAll); // one that had run when its conversation was opened again asked for its next case then
  useEffect(() => {
    if (!ranAll || told.current || !onRun) return;
    told.current = true;
    onRun();
  }, [ranAll, onRun]);

  // a stage's plan, once every step has ended and the page has reported its own: the stage card asks for the request's next step
  const closed = useRef(false);
  useEffect(() => {
    if (!onEnded || closed.current || stage !== "approved" || !planCount(views).ended) return;
    if (kindReports("repair", views, flow.reported).length) return;
    closed.current = true;
    onEnded();
  }, [onEnded, stage, views, flow.reported]);

  return views;
}

type CardActions = { onApprove: () => void; onEdit: () => void; onPlanAgain: () => void; onUsual: () => void;
  /** every step ended, each change and run done: a sentence of several cases plans its next case then (ADR-0144 amendment 7) */
  onRun?: () => void };

/** A repair's plan (ADR-0144, step 5), on the coupon's card: its steps under their roles, Approve and Edit. The approval carries the
 * changes, the sweep, its pick, the solve and the bond inside the request, so the card says what runs and counts the seconds; then the
 * repair it leaves becomes the page's, the sweep is shown with its pick, the solved slice with what it says of the pick, and the bond. */
export function RepairPlanCard({ flow, said, onFlow, onApprove, onEdit, onPlanAgain, onUsual, onRun, stage: inStage }: CardActions & {
  flow: KindFlow;
  /** every message the person sent up to the plan */
  said: readonly string[];
  onFlow: OnFlow;
  /** the plan is a stage's (ADR-0191 amendment 10): its steps under their agents' names, one approval for the stage, and a word to the
   * stage card once every step has ended and been reported, so the request can go on */
  stage?: { agents: Record<number, string>; onEnded: () => void };
}) {
  const views = useRepairPlan(flow, onFlow, { said, onRun, onEnded: inStage?.onEnded });
  const { plan, stage } = flow;
  const runs = useMemo(() => repairRuns(plan, flow.runs), [plan, flow.runs]);
  const reasons = refusalLines(plan.reason);
  return (
    <PlanFrame plan={plan} stage={stage} views={views} problem={flow.problem} reasons={reasons.length ? reasons : undefined}
      approveLabel={inStage ? "Approve" : plan.steps.some((s) => RUNS.has(s.tool)) ? "Approve and run" : "Approve"}
      agents={inStage?.agents} inStage={!!inStage} editLabel={inStage ? "Change" : undefined}
      waiting={<PlanWaiting words={waitingWords(plan)} since={flow.since} />}
      onApprove={onApprove} onEdit={onEdit} onPlanAgain={onPlanAgain} onUsual={() => { onFlow((f) => ({ ...f, stage: "edited" })); onUsual(); }}>
      {stage === "approved" ? <RepairPlanRuns runs={runs} plies={flow.plies ?? null} factor={statedFactors("", said)} left={flow.left} /> : null}
      {plan.steps.filter((s) => s.tool === "answer").map((s) => {
        const answer = flow.answers[s.n];
        return answer && answer.state !== "running" ? <PlanAnswerBlock key={s.n} n={s.n} answer={answer} /> : null;
      })}
    </PlanFrame>
  );
}

/** A repair's plan in its conversation (ADR-0136 amendment 10): what is being done, then the answer itself. A question back is only asked,
 * and what was read of the message is under it. What could not be planned is shown on the plan's card, with its ways on. */
export function RepairTalkCard({ flow, said, last, onFlow, onUndo, onAgain, onRun, ...card }: CardActions & { flow: KindFlow; /** every message the person sent up to the plan */ said: readonly string[]; last: RepairCardAnswer[]; onFlow: OnFlow; onUndo: () => void; onAgain: (answers: RepairCardAnswer[]) => void }) {
  const views = useRepairPlan(flow, onFlow, { said, talk: true, last, onRun });
  const ctx = useRepair(), { repair, working, stale, answer, problem } = ctx, factor = statedFactors("", said);
  const { plan, stage } = flow, reasons = refusalLines(plan.reason);
  const runs = useMemo(() => repairRuns(plan, flow.runs), [plan, flow.runs]);
  if (plan.state === "question") {
    const read = plan.steps.filter((s) => s.tool !== "solve").map((s) => s.line);
    return (
      <div className="ac-ask" data-testid="repair-asks">
        <p data-testid="plan-question">{customerText(plan.question) ?? "Which part of the repair do you mean?"}</p>
        {read.length ? <ul data-testid="plan-read">{read.map((line) => <li key={line}>{line}</li>)}</ul> : null}
      </div>
    );
  }
  if (plan.state !== "proposed" && stage !== "approved" || stage === "stale" || stage === "edited" || flow.problem) {
    return <PlanFrame plan={plan} stage={stage} views={views} problem={flow.problem} reasons={reasons.length ? reasons : undefined} approveLabel="Work it" onApprove={card.onApprove} onEdit={card.onEdit} onPlanAgain={card.onPlanAgain}
      onUsual={() => { onFlow((f) => ({ ...f, stage: "edited" })); card.onUsual(); }} />;
  }
  const tools = new Set(plan.steps.map((s) => s.tool)), described = plan.steps.some((s) => !ENDS.has(s.tool));
  const read = [described ? "Read the repair" : "Read the question"];
  const running = tools.has("solve") ? "Solving the slice with finite elements, a few seconds" : tools.has("bond") ? "Following the bond until it lets go, about ten seconds" : tools.has("sweep") ? "Working the repair at every value" : "Working it by hand";
  if (stage !== "approved") return <Doing what="repair" done={read} now={running} />;
  const steps = plan.steps.filter((s) => s.tool === "answer"), given = [...(flow.answers[0] ? answersGiven({ answers: { 0: flow.answers[0] } }) : []), ...steps.flatMap((s) => (flow.answers[s.n] ? [flow.answers[s.n]] : []))];
  const failed = views.filter((v) => v.state === "failed" && v.tool !== "answer"), stopped = views.filter((v) => v.state === "skipped" && v.tool === "answer").length;
  const waits = given.some((a) => a.state === "running") || given.length < Math.max(steps.length - stopped, plan.steps.every((s) => !ENDS.has(s.tool)) && !failed.length ? 1 : 0);
  const right = given.filter((a) => a.state === "done"), wrong = given.filter((a) => a.state === "failed");
  const answers = right.filter((a) => a.asks).map((a): RepairCardAnswer => ({ heading: a.heading ?? "", lines: a.more, asks: a.asks as RepairTopic, form: formOf(a.form), question: a.question ?? plan.ask, ...(a.counted ? { counted: true } : {}) }));
  const worked = flow.repairWorked ?? null, old = !!worked && !sameRepair(worked.repair, repair), before = flow.repairBefore?.repair ?? null;
  const undo = described && !old && before && !repairEmpty(before) && JSON.stringify(before) !== flow.left;
  const lines = plan.steps.filter((s) => !ENDS.has(s.tool)).map((s) => s.line), plies = flow.plies ?? null;
  const gaps: { heading: string; more: string[] }[] = [...wrong.map((a) => ({ heading: a.heading ?? "", more: a.more })), ...failed.map((v) => ({ heading: v.line, more: v.note ? [v.note] : [] }))];
  return (
    <>
      {runs.sweep ? <div className="plan-run" data-testid="plan-run-sweep"><Sweep sweep={runs.sweep} factor={factor} /></div> : null}
      {waits && problem && !working && (stale || !answer) ? <p className="chat-problem" role="alert" data-testid="repair-not-worked">{problem}</p>
        : waits ? <Doing what="repair" done={read} now={given.some((a) => a.state === "running") && !working ? "Finding why" : "Working it by hand"} /> : (
        <>
          {answers.length && worked ? <RepairAnswerCard worked={worked} answers={answers} prose={right.find((a) => a.prose && a.asks)?.prose} old={old ? <OldAnswer what="repair" onAgain={() => onAgain(answers)} /> : undefined}
            read={lines} actions={undo ? <button type="button" onClick={onUndo} data-testid="repair-undo-change">Undo this change</button> : null} /> : null}
          {right.filter((a) => !a.asks && a.prose).map((a, k) => <Explained key={k} prose={a.prose!} question={a.question ?? plan.ask} />)}
          {gaps.map((g, k): ReactNode => <div key={k} className="ac-gap" data-testid="repair-gap"><p><strong>{keepUnits(g.heading)}</strong></p>{g.more.map((line) => <p key={line}>{keepUnits(line)}</p>)}</div>)}
        </>
      )}
      {runs.solve ? <SliceCard solve={runs.solve} factor={factor} held={stillLeft(ctx, flow.left) ? { ...heldOf(ctx), slice: runs.solve.report } : null} check={runs.check} worked={worked ?? (answer && !stale ? repairWorked(answer) : null)} actions={<button type="button" onClick={showModel} data-testid="repair-slice-show">Show it in FEA</button>} /> : null}
      {runs.bond || plies?.state === "done" ? <RepairPlanRuns runs={{ ...runs, sweep: null, solve: null }} plies={plies} factor={factor} left={flow.left} /> : null}
      {tools.has("plies") && plies && plies.state !== "done" && plies.state !== "stopped" && plies.state !== "refused" ? <Doing what="repair" done={[]} now={pliesProgress(plies)} /> : null}
      {waits ? null : <NotAnswered parts={plan.unread} />}
    </>
  );
}

/** A question our own pages answer, with no value of this repair in it. */
export function Explained({ prose, question }: { prose: NonNullable<PlanAnswer["prose"]>; question: string }) {
  const [first, ...rest] = prose.lines;
  return <AnswerCard testId="repair-explained" answers={[{ lead: question.replace(/^./, (c) => c.toUpperCase()), second: null, rest: [first, ...rest] }]} method={prose.from ?? "From our pages"} figures={null} folds={[]} />;
}

/** Whether the page still holds the repair a plan left, worked, so that what it holds beside the plan's runs is of the same repair. */
const stillLeft = (ctx: ReturnType<typeof useRepair>, left: string | null): boolean => left !== null && JSON.stringify(ctx.repair) === left && !!ctx.answer && !ctx.stale && !ctx.working;

/** What a repair plan's runs gave, each as the page shows its own: the sweep with its pick, the solved slice (after the pick, what it
 * says of the pick at the load the sweep named, which may be no), the bond followed until it lets go, and the repair carried until it
 * cannot hold the load once that run is done. */
function RepairPlanRuns({ runs, plies, factor, left }: { runs: RepairRuns; plies: RepairPliesJob | null; factor?: FactorSaid; left: string | null }) {
  const ctx = useRepair(), page = stillLeft(ctx, left) ? heldOf(ctx) : null;
  const { sweep, solve, check, bond } = runs;
  const slice = solve ? sliceWords(solve.report) : null;
  const followed = bond ? bondWords(bond.report) : null;
  const carried = plies?.state === "done" && plies.report ? pliesWords(plies.report) : null;
  return (
    <>
      {sweep ? <div className="plan-run" data-testid="plan-run-sweep"><Sweep sweep={sweep} factor={factor} /></div> : null}
      {solve && slice ? (
        <div className="plan-run" data-testid="plan-run-solve">
          <h4>{slice.first ? slice.first.replace(/\.$/, "") : "The slice is solved"}</h4>
          {check ? (
            <p className={check.holds === false ? "plan-run-check plan-run-check-no" : "plan-run-check"} data-testid="plan-run-check"
              data-holds={check.close ? "close" : check.holds === null ? "unchecked" : String(check.holds)}>{check.words.join(" ")}</p>
          ) : <p data-testid="plan-run-solve-headline">{solve.headline}.</p>}
          {pliesNotChecked(solve.report) ? <p data-testid="plan-run-not-checked">{pliesNotChecked(solve.report)}</p> : null}
          <details className="chat-details"><summary>Details</summary>
            {check ? <p data-testid="plan-run-solve-headline">{solve.headline}.</p> : null}
            <p>{slice.shear}</p>
            <p>{slice.peel}</p>
            <p>{slice.ply}</p>
          </details>
          <RunNote limit={NOT_THE_STRENGTH} factor={factor} held={page && { ...page, slice: solve.report }} heading={slice.first} lines={[solve.headline, ...(check?.words ?? []), slice.shear, slice.peel, slice.ply]} />
        </div>
      ) : null}
      {bond && followed ? (
        <div className="plan-run" data-testid="plan-run-bond">
          <h4>{followed.headline}</h4>
          <p>{followed.softens}</p>
          {followed.extent ? <p>{followed.extent}</p> : null}
          <RunNote limit={bond.report.let_go ? LET_GO_IS_NOT_THE_STRENGTH : followed.short} factor={factor} held={page && { ...page, bond: bond.report }} heading={followed.headline} lines={[followed.softens]} />
        </div>
      ) : null}
      {carried ? (
        <div className="plan-run" data-testid="plan-run-plies">
          <h4>{carried.headline}</h4>
          {carried.range ? <p>{carried.range}</p> : null}
          <p>{carried.bracket}</p>
          <p>{carried.softens}</p>
          <details className="chat-details"><summary>Details</summary>
            {carried.failed.map((line) => <p key={line}>{line}</p>)}
            {carried.gives ? <p>{carried.gives}</p> : null}
            <p>{carried.mesh}</p>
          </details>
          <RunNote limit={CARRIES_IS_NOT_THE_STRENGTH} factor={factor} held={page && { ...page, plies: plies!.report }} heading={carried.headline} lines={[carried.range, carried.bracket, carried.softens]} />
        </div>
      ) : null}
    </>
  );
}
