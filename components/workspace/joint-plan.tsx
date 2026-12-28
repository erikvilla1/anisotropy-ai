"use client";

/** A bonded joint's plan as the page carries it: approved, each answer given from the engine's answer to the joint it left, its check run,
 * and every step reported. Shown on the plan's card beside the model (ADR-0184 amendment 2), and as the answer itself in the
 * conversation, where asking is the approval (amendment 31). */

import { useEffect, useMemo, useRef, type ReactNode } from "react";
import { analyzeJoint, casesJoint, checkJoint, compareJoint, readJointCheckAsk, reportJointPlanStep, StudioError } from "@/lib/studio-api";
import { planCount, type StepView } from "@/lib/plan-steps";
import { askedOf, jointAnswer, jointHelp, jointPlaceAnswer, middleToo, plannedElsewhere, withFactorSaid, withMiddle, withPlaceAsked, type JointQuestion, type JointSaid } from "@/lib/joint-chat";
import { besideOf, cardMethod, formOf, jointWorked, stillWorked, workedOut, type JointWorked } from "@/lib/joint-card";
import { comparedMethod, jointCompareView, readCompareAsk, type JointCompareAsk, type JointCompared } from "@/lib/joint-compare";
import { jointCasesView, readCasesAsk, sameCases, togetherView, type CasesTable, type JointCased, type JointCasesAsk } from "@/lib/joint-cases";
import { eachCase, eachJointTables, eachOption } from "@/lib/joint-each";
import { isPushed, jointCheckSaid, jointEmpty, type JointTable } from "@/lib/joint";
import { answersGiven, JOINT_PAGE_RUNS, kindReports, kindViews, readyToAnswer, refusalLines, saidOnce, waitingWords, type JointBeside, type KindFlow, type PlanAnswer } from "@/lib/plan-kinds";
import { NOT_IN_THESE, type Uncounted } from "@/lib/safety-factor";
import { keepUnits } from "@/lib/number-format";
import { customerText } from "@/lib/studio-copy";
import { checkYours } from "@/lib/load-stands";
import { cardTellsLoad, EVERY_BOND, jointLoadTaken, tellsLoad, variesBy, type ValuesUsed } from "@/lib/load-taken";
import { withSolved } from "@/lib/joint-other-case";
import { useJointViews } from "./joint-views";
import { PlanAnswerBlock, PlanFrame, PlanWaiting } from "@/components/studio/plan-card";
import { AnswerCard, ValuesShown } from "./answer-card";
import { CardFigure, CardPlot } from "./card-plot";
import { jointUsed, jointValuesFold, JointAnswerCard, type JointCardAnswer } from "./joint-answer-card";
import { CompareCard, CompareTable } from "./compare-card";
import { CasesCard, CasesTableShown } from "./cases-card";
import { JointFormulaCard } from "./joint-formula-card";
import { readFormula } from "@/lib/joint-formula";
import { bondDesignView, bondStepsTable, improvedUnder, pushOf, readBondDesign, readImproved } from "@/lib/joint-design";
import { ImproveCard } from "./improve-card";
import { useJoint } from "./joint-context";
import { Doing, explained, NotAnswered, OldAnswer, StandingWarning } from "./talk-parts";
import { comparedWarning, leftBehind } from "@/lib/old-values";

/** A question at a place the stations do not hold (ADR-0184 amendment 4): the engine is asked for the joint the page holds with that
 * place reported, and the answer is worded from its reply. Nothing the page holds changes. */
export async function askAtPlace(apiBaseUrl: string, joint: JointTable, question: string, uncounted: Uncounted = false): Promise<JointSaid> {
  const asked = withPlaceAsked(joint, question);
  if (!asked) return jointHelp();
  if (!apiBaseUrl) {
    return { kind: "help", heading: "Not reachable from this page", lines: ["A value at a place is worked out by the analysis service, which this page cannot reach."] };
  }
  try {
    const { report } = await analyzeJoint(apiBaseUrl, { joint: asked });
    return withFactorSaid(jointPlaceAnswer(report, question), report, question, uncounted);
  } catch (error) {
    return { kind: "help", heading: "That place can't be answered", lines: [error instanceof StudioError ? error.message : "Try again."] };
  }
}

/** What a question asks for, with the bond's middle under it where it names that too (ADR-0184 amendment 37). */
export async function answerWithMiddle(apiBaseUrl: string, joint: JointTable, said: JointSaid, asks: JointQuestion | undefined, question: string): Promise<JointSaid> {
  return middleToo(asks, question) ? withMiddle(said, await askAtPlace(apiBaseUrl, joint, question)) : said;
}

type OnFlow = (update: (flow: KindFlow) => KindFlow) => void;
const answered = (onFlow: OnFlow, n: number, given: PlanAnswer, more: Partial<KindFlow> = {}) => onFlow((f) => ({ ...f, ...more, answers: { ...f.answers, [n]: given } }));
const RUNNING: PlanAnswer = { state: "running", heading: null, more: [], note: null };

/** Carries an approved plan on the page, and gives its steps as they stand. In the conversation (`talk`) each answer keeps what it was
 * worked with, and a joint stated or changed with nothing asked is answered for every part of the question before it (`last`), or whole. */
function useJointPlan(flow: KindFlow, onFlow: OnFlow, talk: boolean, onEnded?: () => void, last: JointCardAnswer[] = []): StepView[] {
  const { apiBaseUrl, joint, answer, stale, working, setChecked } = useJoint();
  const { plan, stage } = flow;
  const views = useMemo(() => kindViews(plan, { approved: stage === "approved", check: null, answers: flow.answers }), [plan, stage, flow.answers]);

  // each answer, once the description is made and the page has worked the joint the plan left
  const leftNow = flow.left !== null && JSON.stringify(joint) === flow.left;
  useEffect(() => {
    if (stage !== "approved") return;
    const ready = !!answer && !stale && !working;
    const only = talk && plan.steps.some((s) => s.tool === "describe") && plan.steps.every((s) => s.tool === "describe" || s.tool === "derive") && !flow.answers[0]; // stated or changed, with nothing asked of it in values
    if (only && !leftNow) {
      answered(onFlow, 0, { state: "failed", heading: "The joint changed before this was answered", more: [], note: null });
      return;
    }
    if (only && ready) {
      const before = last.filter((a) => a.said.asks !== "outside" && a.said.asks !== "place");
      const [first, ...also] = saidOnce((before.length ? before : [null]).map((again): PlanAnswer => {
        const asks = again?.said.asks, question = again?.question ?? "", said = jointAnswer(asks, answer.report, question, flow.uncounted);
        const was = again && asks === "peak" && said.heading !== again.said.heading ? [`Before this change: ${again.said.heading.split(", at ")[0]}.`] : [];
        return { state: "done", heading: said.heading, more: [...said.lines, ...was], note: null, question, asks, form: again && again.form !== "explanation" ? again.form : "number" };
      }), (a) => a.heading);
      answered(onFlow, 0, also.length ? { ...first, also } : first, { worked: jointWorked(answer) });
      return;
    }
    for (const step of plan.steps) {
      if (step.tool !== "answer" || flow.answers[step.n] || !readyToAnswer(views, step.n, JOINT_PAGE_RUNS)) continue;
      if (flow.left !== null && !leftNow) {
        answered(onFlow, step.n, { state: "failed", heading: "The joint changed before this was answered", more: [], note: null });
        continue;
      }
      if (!ready) continue;
      const question = step.question ?? plan.ask;
      const asks = askedOf(question, step.change?.asks); // what the plan's reader said it asks, however it is worded (amendment 15)
      const form = formOf(step.change?.form), kept = talk ? { worked: jointWorked(answer) } : {};
      const load = (said: JointSaid) => tellsLoad(said, answer.report); // its load is then said over it, and its values listed under them all
      const ended = (found: JointSaid, prose: PlanAnswer["prose"] = null, said = talk ? found : load(found) ? { ...found, lines: [checkYours(jointLoadTaken(joint, answer.report))!, ...found.lines] } : withSolved(found, joint)) => answered(onFlow, step.n, { state: said.kind === "answer" ? "done" : "failed", heading: said.heading, more: said.lines, note: null,
        ...(talk ? { question, asks, form, prose } : {}) }, kept);
      const elsewhere = plannedElsewhere(plan.steps, asks, joint, question, plan.ask, answer.report); // a case the message names and the plan left out (amendment 55)
      if (elsewhere) { ended(elsewhere); continue; }
      if (asks === "place") { // asked of the engine at that place, on the joint the plan left
        answered(onFlow, step.n, RUNNING);
        void askAtPlace(apiBaseUrl, joint, question, flow.uncounted).then(ended);
        continue;
      }
      const said = jointAnswer(asks, answer.report, question, flow.uncounted);
      if (talk && form === "explanation" && asks !== "outside") {
        answered(onFlow, step.n, RUNNING);
        void explained(apiBaseUrl, question).then((prose) => ended(said, prose));
        continue;
      }
      if (middleToo(asks, question)) {
        answered(onFlow, step.n, RUNNING);
        void answerWithMiddle(apiBaseUrl, joint, said, asks, question).then(ended);
        continue;
      }
      ended(said);
    }
  }, [stage, plan, views, flow.answers, flow.left, leftNow, answer, stale, working, onFlow, apiBaseUrl, joint, talk, last]);

  // the check of the hand answer by the solid model (ADR-0231 amendment 4): the page's own run, started once on the joint the plan
  // left, with the width and the Poisson's ratios the plan's step holds; kept with the answers by its step, and reported as it ends
  const checking = useRef(new Set<number>());
  useEffect(() => {
    if (stage !== "approved" || !apiBaseUrl) return;
    for (const step of plan.steps) {
      if (step.tool !== "check" || flow.answers[step.n] || checking.current.has(step.n) || !readyToAnswer(views, step.n)) continue;
      const failed = (heading: string) => answered(onFlow, step.n, { state: "failed", heading, more: [], note: null });
      if (flow.left !== null && !leftNow) { failed("The joint changed before this was checked"); continue; }
      if (!answer || stale || working) continue;
      const ask = readJointCheckAsk(step.change);
      if (!ask) { failed("This check's values could not be read. Ask for the check again."); continue; }
      checking.current.add(step.n);
      answered(onFlow, step.n, RUNNING);
      void checkJoint(apiBaseUrl, joint, ask).then((check) => {
        const said = jointCheckSaid(check);
        setChecked(check, joint); // the stage draws the solid model and sets the two answers side by side
        answered(onFlow, step.n, { state: check.report.hand_assumptions.agrees ? "done" : "failed", heading: said.heading, more: talk ? said.lines : [NOT_IN_THESE, ...said.lines], note: null, ...(talk ? { beside: besideOf(check, answer.report) } : {}) });
      }).catch((error: unknown) => failed(error instanceof StudioError ? error.message : "The check could not be run. Try again in a minute."));
    }
  }, [stage, plan, views, flow.answers, flow.left, leftNow, answer, stale, working, onFlow, apiBaseUrl, joint, setChecked, talk]);

  // the joint worked at several values of one input (ADR-0184 amendment 32), or several joints side by side (ADR-0238), on the joint the plan left: a
  // moment, started once
  const comparing = useRef(new Set<number>());
  useEffect(() => {
    if (stage !== "approved" || !apiBaseUrl) return;
    for (const step of plan.steps) {
      if (step.tool !== "compare" && step.tool !== "cases" || flow.answers[step.n] || comparing.current.has(step.n) || !readyToAnswer(views, step.n, JOINT_PAGE_RUNS)) continue;
      const failed = (heading: string) => answered(onFlow, step.n, { state: "failed", heading, more: [], note: null });
      if (flow.left !== null && !leftNow) { failed("The joint changed before this was compared"); continue; }
      if (step.tool === "cases") {
        const cases = readCasesAsk(step.change);
        if (!cases) { failed("The joints to set side by side could not be read. Ask for them again."); continue; }
        comparing.current.add(step.n);
        answered(onFlow, step.n, RUNNING);
        void casesJoint(apiBaseUrl, joint, cases).then((cased) => {
          const view = jointCasesView(cased, flow.uncounted);
          answered(onFlow, step.n, { state: "done", heading: view.lead, more: [...(view.second ? [view.second] : []), ...view.rest], note: null, cased });
        }).catch((error: unknown) => failed(error instanceof StudioError ? error.message : "The joints could not be worked side by side. Try again."));
        continue;
      }
      const ask = readCompareAsk(step.change);
      if (!ask) { failed("The values to compare could not be read. Ask for the comparison again."); continue; }
      comparing.current.add(step.n);
      answered(onFlow, step.n, RUNNING);
      void compareJoint(apiBaseUrl, joint, ask).then((compared) => {
        const view = jointCompareView(compared, flow.uncounted);
        answered(onFlow, step.n, { state: "done", heading: view.lead, more: [...(view.second ? [view.second] : []), ...view.rest], note: null, compared });
      }).catch((error: unknown) => failed(error instanceof StudioError ? error.message : "The comparison could not be worked. Try again."));
    }
  }, [stage, plan, views, flow.answers, flow.left, leftNow, onFlow, apiBaseUrl, joint]);

  // each answer is reported to the plan as it ends; a report that does not go through is not tried again
  const sent = useRef(new Set<string>());
  useEffect(() => {
    if (stage !== "approved" || !apiBaseUrl) return;
    const due = kindReports("joint", views, flow.reported).filter((r) => !sent.current.has(`${r.n}:${r.state}`));
    if (!due.length) return;
    for (const r of due) {
      sent.current.add(`${r.n}:${r.state}`);
      void reportJointPlanStep(apiBaseUrl, plan.id, r.n, r.state, r.note).catch(() => undefined);
    }
    onFlow((f) => ({ ...f, reported: { ...f.reported, ...Object.fromEntries(due.map((r) => [r.n, r.state])) } }));
  }, [views, stage, flow.reported, apiBaseUrl, plan.id, onFlow]);

  // a stage's plan, once every step has ended and the page has reported its own: the stage card asks for the request's next step
  const closed = useRef(false);
  useEffect(() => {
    if (!onEnded || closed.current || stage !== "approved" || !planCount(views).ended) return;
    if (kindReports("joint", views, flow.reported).length) return;
    closed.current = true;
    onEnded();
  }, [onEnded, stage, views, flow.reported]);
  return views;
}

/** The formulas a plan wrote (ADR-0184 amendment 38), each kept whole in its step. */
const formulasOf = (plan: KindFlow["plan"]) => plan.steps.flatMap((s) => { const formula = s.tool === "derive" ? readFormula(s.change) : null; return formula ? [{ n: s.n, formula }] : []; });

/** What the plan's own joint was worked with. A plan kept from before it held that takes the page's answer while the joint on it is still the one the plan left. */
const ownOf = (flow: KindFlow, joint: JointTable, answer: Pick<JointWorked, "joint" | "report"> | null): KindFlow["own"] => flow.own ?? (answer && JSON.stringify(joint) === flow.left ? answer : null);

/** What a plan worked of the joint as it was made and keeps in its step (ADR-0238 amendment 4): a bond designed, or every input tried. */
function MadeWithPlan({ plan, uncounted, only, worked, from, open = false }: { from: string[]; /** what the plan's joint was worked with */ worked?: Pick<JointWorked, "joint" | "report">; /** no other card of the reply lists the values */ open?: boolean; plan: KindFlow["plan"]; uncounted?: Uncounted; only?: "design" | "improve" }) {
  const report = worked?.report, push = pushOf(report);
  const used = (list: boolean, before: boolean): ValuesUsed => (worked ? jointUsed(worked.joint, from, worked.report, list, undefined, before) : { taken: EVERY_BOND, from, values: [] }); // the joint has changed since: no one load is said
  return <>{plan.steps.map((s) => {
    if (only && s.tool !== only) return null;
    const design = s.tool === "design" ? readBondDesign(s.change) : null, improved = s.tool === "improve" ? readImproved(s.change) : null;
    return design ? <CompareCard key={s.n} testId="joint-design" view={{ ...bondDesignView(design, report, uncounted, push), more: eachJointTables(eachOption(s.change)) }} used={used(open && !eachOption(s.change).length, false)} folds={design.steps.length > 1 ? [{ title: "The patch step by step", testId: "joint-design-steps", body: <CompareTable table={bondStepsTable(design)} /> }] : []} />
      : improved ? <ImproveCard key={s.n} found={improved} used={used(open, true)} under={improvedUnder(improved, uncounted)} bonded={push} method={improved.bending === null && report ? cardMethod(report) : comparedMethod(improved.bending, "each input tried by itself")} /> : null;
  })}</>;
}
const madeWithPlan = (plan: KindFlow["plan"]) => plan.steps.some((s) => s.tool === "design" || s.tool === "improve");

type CardActions = { onApprove: () => void; onEdit: () => void; onPlanAgain: () => void; onUsual: () => void };

/** A joint's plan on the coupon's card: its steps, Approve and Edit; once approved, each answer step answered from the engine's answer
 * to the joint the plan left, as the page answers a question, and reported; and a check step run on that joint by its solid model. */
export function JointPlanCard({ flow, onFlow, onApprove, onEdit, onPlanAgain, onUsual, stage: inStage }: CardActions & {
  flow: KindFlow;
  onFlow: OnFlow;
  /** the plan is a stage's (ADR-0191 amendment 11): its steps under their agents' names, and a word to the stage card once every
   * step has ended and been reported, so the request can go on */
  stage?: { agents: Record<number, string>; onEnded: () => void };
}) {
  const views = useJointPlan(flow, onFlow, false, inStage?.onEnded);
  const { joint, answer, stale } = useJoint(), own = ownOf(flow, joint, stale ? null : answer);
  const { plan, stage } = flow, reasons = refusalLines(plan.reason);
  // what tells a load or a stress of the joint: its values stand open under it, once (ADR-0184 amendment 49)
  const told = plan.steps.filter((s) => { const given = flow.answers[s.n]; return !!given && given.state !== "running" && (given.state === "done" || given.more.length > 0)
    && (s.tool === "compare" || s.tool === "check" || s.tool === "answer" && tellsLoad({ heading: given.heading, lines: given.more }, own?.report ?? null)); });
  const cased = plan.steps.flatMap((s) => { const kept = flow.answers[s.n]?.cased; return kept ? [{ n: s.n, each: eachCase(kept.found.cases) }] : []; }); // the same joints asked for more are listed once
  const varied = told.length > 0 && told.every((s) => s.tool === "compare"), used = own && told.length ? jointUsed(own.joint, [], own.report, true, varied ? variesBy(told.map((s) => readCompareAsk(s.change)?.path ?? "")) : undefined, varied) : null;
  return (
    <PlanFrame plan={plan} stage={stage} views={views} problem={flow.problem} reasons={reasons.length ? reasons : undefined} approveLabel="Approve"
      agents={inStage?.agents} inStage={!!inStage} editLabel={inStage ? "Change" : undefined}
      waiting={<PlanWaiting words={waitingWords(plan)} since={flow.since} />}
      onApprove={onApprove} onEdit={onEdit} onPlanAgain={onPlanAgain} onUsual={() => { onFlow((f) => ({ ...f, stage: "edited" })); onUsual(); }}>
      {plan.steps.filter((s) => s.tool === "answer" || s.tool === "compare" || s.tool === "cases" || s.tool === "check").map((s) => {
        const given = flow.answers[s.n];
        return given && given.state !== "running" ? <PlanAnswerBlock key={s.n} n={s.n} answer={{ ...given, heading: given.heading && keepUnits(given.heading) }}>
          <StandingWarning lines={comparedLines(given)} />
          {given.compared || given.cased || s.tool === "check" && own ? <p data-testid="joint-plan-check">{keepUnits(checkYours(given.compared ? comparedUsed(given.compared) : given.cased ? casedUsed(given.cased) : jointLoadTaken(own!.joint, own!.report)) ?? "")}</p> : null}
          {given.compared ? <CompareTable table={jointCompareView(given.compared, flow.uncounted).table} /> : null}
          {given.cased ? <CasesTableShown table={jointCasesView(given.cased, flow.uncounted).tables[0]} /> : null}</PlanAnswerBlock> : null;
      })}
      {cased.filter((c, k) => !cased.slice(0, k).some((b) => JSON.stringify(b.each) === JSON.stringify(c.each))).flatMap((c) => eachJointTables(c.each).map((table) => <CasesTableShown key={`${c.n} ${table.head[0]}`} table={table} />))}
      {used ? <ValuesShown used={used} testId="joint-plan" /> : null}
      {stage === "approved" ? formulasOf(plan).map((f) => <JointFormulaCard key={f.n} formula={f.formula} />) : null}
      {stage === "approved" ? <MadeWithPlan plan={plan} from={[]} uncounted={flow.uncounted} worked={own ?? undefined} open={!told.length} /> : null}
      {stage === "approved" ? (flow.from ?? workedOut(plan.steps.map((s) => s.line))).map((line) => <p key={line} data-testid="joint-plan-from">{keepUnits(line)}</p>) : null /* once, for every answer of the plan */}
    </PlanFrame>
  );
}

/** What a comparison's rows keep of the material the joint already had (ADR-0144 amendment 42). */
const comparedLines = ({ compared, cased }: { compared?: JointCompared | null; cased?: JointCased | null }): string[] => [
  ...(compared ? comparedWarning(compared.joint, [[compared.ask.path]]) : []),
  ...(cased ? comparedWarning(cased.joint, cased.ask.cases.map((c, k) => [...c.stated.map((v) => v.path),
    ...leftBehind(cased.joint, cased.found.cases[k + cased.found.cases.length - cased.ask.cases.length]?.joint)]), true) : [])]; // one case alone is worked after the joint itself

const comparedUsed = (compared: JointCompared) => jointLoadTaken(compared.joint, null, variesBy([compared.ask.path]));
const casedUsed = (cased: JointCased) => jointLoadTaken(cased.joint, null, variesBy([...cased.ask.cases.flatMap((c) => c.stated.map((v) => v.path)), ...(cased.ask.against ? [cased.ask.against.path] : [])]));

/** A joint worked at several values of one of its inputs, drawn from what was kept with the answer: old once the joint has changed. */
export function JointCompareCard({ compared, uncounted, from, onAgain, open = true }: { from: string[]; /** no other card of the reply lists the values */ open?: boolean; compared: JointCompared; uncounted?: Uncounted; onAgain: (ask: JointCompareAsk) => void }) {
  const { joint } = useJoint();
  return <><StandingWarning lines={comparedLines({ compared })} /><CompareCard testId="joint-compare" view={jointCompareView(compared, uncounted)} used={{ ...jointUsed(compared.joint, from, null, open, undefined, true), taken: comparedUsed(compared) }} folds={[jointValuesFold(compared.joint, compared.engine_version, [], open)]}
    old={JSON.stringify(compared.joint) === JSON.stringify(joint) ? undefined : <OldAnswer what="joint" onAgain={() => onAgain(compared.ask)} />} /></>;
}

/** The answer on several joints with every value each of them was worked with, beside its own tables and never folded (ADR-0184 amendment 49). */
const withEach = <T extends { tables: CasesTable[] }>(view: T, { found }: JointCased): T => ({ ...view, tables: [...view.tables, ...eachJointTables(eachCase(found.cases))] });

/** Several joints side by side, drawn from what was kept with the answer: old once the joint they are cases of has changed. */
export function JointCasesCard({ cased, uncounted, from, also = [], onAgain, open = true }: { from: string[]; open?: boolean; cased: JointCased; uncounted?: Uncounted; /** the same joints, asked for more */ also?: JointCased[]; onAgain: (ask: JointCasesAsk) => void }) {
  const { joint } = useJoint();
  return <><StandingWarning lines={[...new Set([cased, ...also].flatMap((each) => comparedLines({ cased: each })))]} /><CasesCard view={withEach(togetherView([cased, ...also].map((each) => jointCasesView(each, uncounted))), cased)} used={{ ...jointUsed(cased.joint, from, null, false), taken: casedUsed(cased) }}
    folds={[jointValuesFold(cased.joint, cased.engine_version, [], true)]}
    old={JSON.stringify(cased.joint) === JSON.stringify(joint) ? undefined : <OldAnswer what="joint" onAgain={() => onAgain(cased.ask)} />} /></>;
}

/** A 3D check's answer: how near the hand answer it came, the two drawn together, and the way to the model itself. */
function CheckedCard({ given, held, used }: { given: PlanAnswer; held: boolean; used: ValuesUsed }) {
  const { beside } = given, [first, ...rest] = given.more, show = useJointViews();
  return (
    <AnswerCard testId="joint-check-card" answers={[{ lead: given.heading ?? "", second: null, rest: [NOT_IN_THESE, ...(first ? [first] : [])] }]} method="3D solid model · linear elastic · checked against the hand calculation" used={used}
      figures={beside ? <CardFigure title="Shear in the bond" note={beside.unit} wide><Beside beside={beside} /></CardFigure> : null}
      folds={rest.length ? [{ title: "What the check found", body: <ul>{rest.map((line) => <li key={line}>{keepUnits(line)}</li>)}</ul> }] : []}
      actions={held ? <button type="button" onClick={() => show("fea")} data-testid="joint-check-show">Show the 3D model in FEA</button> : null} />
  );
}
function Beside({ beside }: { beside: JointBeside }) {
  return <CardPlot testId="joint-check-plot" series={[{ name: "By hand", points: beside.hand, color: "#e6e6e6", dash: "5 4" }, { name: "3D model, mean through the bond", points: beside.solid, color: "#3987e5" }]}
    bounds={beside.ends.map((x) => ({ x, label: String(Number(x.toPrecision(3))) }))} unit={beside.unit} across={`${beside.length} along the bond`} alt={`The bond's shear stress along the joint in ${beside.unit}, by hand and by the 3D model`} />;
}

/** A joint's plan in its conversation (amendment 31): what is being done, then the answer itself. A question back is only asked, and what
 * was read of the message is under it. What could not be planned is shown on the plan's card, with its ways on. */
export function JointTalkCard({ flow, last, onFlow, onUndo, onAgain, onCompare, ...card }: CardActions & { flow: KindFlow; last: JointCardAnswer[]; onFlow: OnFlow; onUndo: () => void; onAgain: (answers: JointCardAnswer[]) => void; onCompare: (ask: JointCompareAsk | JointCasesAsk) => void }) {
  const views = useJointPlan(flow, onFlow, true, undefined, last);
  const { joint, checked, working, stale, answer, problem } = useJoint();
  const { plan, stage } = flow, reasons = refusalLines(plan.reason);
  if (plan.state === "question") {
    const read = plan.steps.filter((s) => s.tool !== "check").map((s) => s.line);
    return (
      <div className="ac-ask" data-testid="joint-asks">
        <p data-testid="plan-question">{customerText(plan.question) ?? "Which part of the joint do you mean?"}</p>
        {read.length ? <ul data-testid="plan-read">{read.map((line) => <li key={line}>{line}</li>)}</ul> : null}
      </div>
    );
  }
  if (plan.state !== "proposed" && stage !== "approved" || stage === "stale" || stage === "edited" || flow.problem) {
    return <PlanFrame plan={plan} stage={stage} views={views} problem={flow.problem} reasons={reasons.length ? reasons : undefined} approveLabel="Work it" onApprove={card.onApprove} onEdit={card.onEdit} onPlanAgain={card.onPlanAgain}
      onUsual={() => { onFlow((f) => ({ ...f, stage: "edited" })); card.onUsual(); }} />;
  }
  const described = plan.steps.some((s) => s.tool === "describe"), read = described ? ["Read the joint"] : ["Read the question"];
  if (stage !== "approved") return <Doing what="joint" done={read} now="Working it by hand" />;
  const steps = plan.steps.filter((s) => s.tool === "answer"), given = [...(flow.answers[0] ? answersGiven({ answers: { 0: flow.answers[0] } }) : []), ...steps.flatMap((s) => (flow.answers[s.n] ? [flow.answers[s.n]] : []))];
  const checks = plan.steps.filter((s) => s.tool === "check").map((s) => ({ n: s.n, given: flow.answers[s.n] }));
  const compares = plan.steps.filter((s) => s.tool === "compare" || s.tool === "cases").map((s) => ({ n: s.n, given: flow.answers[s.n] }));
  const formulas = formulasOf(plan);
  const waits = given.some((a) => a.state === "running") || given.length < (steps.length || checks.length || compares.length || (formulas.length || madeWithPlan(plan)) && (!described || madeWithPlan(plan)) ? steps.length : 1);
  const right = given.filter((a) => a.state === "done"), wrong = given.filter((a) => a.state === "failed");
  const answers = right.map((a): JointCardAnswer => ({ said: { kind: "answer", heading: a.heading ?? "", lines: a.more, asks: a.asks as JointQuestion | undefined }, form: formOf(a.form), question: a.question ?? plan.ask }));
  const prose = right.find((a) => a.prose)?.prose, old = flow.worked && !stillWorked(flow.worked, joint);
  const undo = described && !old && flow.before && !jointEmpty(flow.before) && JSON.stringify(flow.before) !== flow.left;
  const lines = plan.steps.filter((s) => s.tool === "describe").map((s) => s.line), all = flow.from ?? workedOut(plan.steps.map((s) => s.line)), from = !waits && answers.length && flow.worked ? [] : all; // the answer card says it where there is one
  const open = !(flow.worked && cardTellsLoad(answers, flow.worked.report)); // the answer card lists the values where it tells a load or a stress
  const worked = flow.worked ?? ownOf(flow, joint, stale ? null : answer) ?? undefined; // the plan's own joint: never the values of one changed since
  const notes: ReactNode = wrong.map((a, k) => <div key={k} className="ac-gap" data-testid="joint-gap"><p><strong>{keepUnits(a.heading ?? "")}</strong></p>{[...a.more, ...from].map((line) => <p key={line}>{keepUnits(line)}</p>)}</div>);
  return (
    <>
      {waits && problem && !working && (stale || !answer) ? <p className="chat-problem" role="alert" data-testid="joint-not-worked">{problem}</p> : waits ? <Doing what="joint" done={read} now={given.some((a) => a.state === "running") && !working ? "Finding why" : "Working it by hand"} /> : (
        <>
          <MadeWithPlan plan={plan} uncounted={flow.uncounted} only="design" from={from} worked={worked} open={open} />
          {answers.length && flow.worked ? <JointAnswerCard uncounted={flow.uncounted} worked={flow.worked} answers={answers} prose={prose} old={old ? <OldAnswer what="joint" onAgain={() => onAgain(answers)} /> : undefined}
            read={lines} from={all}
            actions={undo ? <button type="button" onClick={onUndo} data-testid="joint-undo">Undo this change</button> : null} /> : null}
          {notes}
        </>
      )}
      {formulas.map((f) => <JointFormulaCard key={f.n} formula={f.formula} />)}
      {waits ? null : <MadeWithPlan plan={plan} uncounted={flow.uncounted} only="improve" from={from} worked={worked} open={open} />}
      {compares.filter((c, k) => !c.given?.cased || !compares.slice(0, k).some((b) => b.given?.cased && sameCases(b.given.cased, c.given!.cased!))).map((c) => (c.given?.compared ? <JointCompareCard key={c.n} from={from} open={open} uncounted={flow.uncounted} compared={c.given.compared} onAgain={onCompare} />
        : c.given?.cased ? <JointCasesCard key={c.n} from={from} open={open} uncounted={flow.uncounted} cased={c.given.cased} also={compares.flatMap((b) => (b.n > c.n && b.given?.cased && sameCases(b.given.cased, c.given!.cased!) ? [b.given.cased] : []))} onAgain={onCompare} />
        : c.given?.state === "failed" ? <div key={c.n} className="ac-gap" data-testid="joint-gap"><p><strong>{keepUnits(c.given.heading ?? "")}</strong></p>{from.map((line) => <p key={line} data-testid="joint-gap-from">{keepUnits(line)}</p>)}</div>
        : waits ? null : <Doing key={c.n} what="joint" done={answers.length ? [] : read} now={plan.steps.some((s) => s.n === c.n && s.tool === "cases") ? "Working each joint by hand" : "Working it by hand at each value"} />))}
      {checks.map((c) => (c.given && c.given.state !== "running" ? <CheckedCard key={c.n} given={c.given} held={!!checked?.current} used={worked ? jointUsed(worked.joint, from, worked.report, open) : { taken: EVERY_BOND, from, values: [] }} /> : waits ? null
        : <Doing key={c.n} what="joint" done={[]} now="Solving the 3D model on several meshes, about a minute" />))}
      {waits ? null : <NotAnswered parts={plan.unread} />}
    </>
  );
}
