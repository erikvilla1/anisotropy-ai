/** What the part's page decides itself in a practice problem's attempt (ADR-0212), with the page's own code and no browser: where a
 * message goes (`readPartAsk`, and the composer's `MAX_MESSAGE`), and, once a stage's plan is approved and its solve has ended, each
 * answer the page gives from the result (`partPlanAnswer`, as `components/workspace/part-plan.tsx` gives it) and what it reports to
 * the plan (`kindViews`, `kindReports`). Reads a JSON list of asks from the file named, prints a JSON list of answers in their order.
 * Run by `scripts/practice-run.py`: `npx tsx scripts/practice-shown.ts asks.json`, from the repository's root. */
import { readFileSync } from "node:fs";
import { readPartAsk } from "../lib/part-chat";
import { partPlanAnswer } from "../lib/part-page";
import { kindReports, kindViews, type PlanAnswer, readyToAnswer } from "../lib/plan-kinds";
import { planCount } from "../lib/plan-steps";
import { MAX_MESSAGE, type PartMap, type PartSolve, type Plan } from "../lib/studio-api";

type Ask =
  | { kind: "route"; message: string; asking: boolean }
  | { kind: "plan"; plan: Plan; map: PartMap; solve: PartSolve | null; solveProblem: string | null };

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
    answers[step.n] = partPlanAnswer(step.question ?? plan.ask, result, map);
  }
  const shown = views();
  return {
    answers: plan.steps.filter((s) => answers[s.n]).map((s) => ({ n: s.n, question: s.question ?? plan.ask, ...answers[s.n] })),
    reports: kindReports("part", shown, {}).filter((r) => r.state !== "running"),
    ended: planCount(shown).ended,
  };
}

const asks = JSON.parse(readFileSync(process.argv[2], "utf8")) as Ask[];
process.stdout.write(JSON.stringify(asks.map((ask) => (ask.kind === "route" ? route(ask) : carried(ask)))) + "\n");
