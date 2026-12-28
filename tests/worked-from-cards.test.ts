import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { AppRouterContext } from "next/dist/shared/lib/app-router-context.shared-runtime";
import { createElement, type ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { BoltedAnswerCard, BoltedExtraCard } from "../components/workspace/bolted-answer-card";
import { ConversationContext } from "../components/workspace/conversation";
import { JointContext, type JointContextValue } from "../components/workspace/joint-context";
import { JointPlanCard, JointTalkCard } from "../components/workspace/joint-plan";
import type { BoltedReport, BoltedTable, BoltedWorkedOut } from "../lib/bolted";
import { workedOut } from "../lib/joint-card";
import { readCasesAsk } from "../lib/joint-cases";
import { readCompareAsk } from "../lib/joint-compare";
import { newKindFlow, type KindFlow, type PlanAnswer } from "../lib/plan-kinds";

// Every kind of card of the two joint pages says what a load worked out from the message stands on (ADR-0236 amendment 12, ADR-0184 amendment 53). The bolted
// answers are the planner's and the engine's own, written by api/tests/test_load_part.py: "Now each row carries 12 kN, left and right." of 3 rows of 2 bolts.
const read = (name: string) => JSON.parse(readFileSync(name, "utf8"));
const fixture = (name: string) => read(`tests/fixtures/planner/${name}.json`);
const toolsOf = (group: string): string[] => (read("lib/tool-list.json").tools as { name: string; group: string }[]).filter((t) => t.group === group).map((t) => t.name);
/** Only what stands open on the card: the folds and the drawings are left out. */
const open = (card: ReactElement) => renderToStaticMarkup(card).replace(/<details[\s\S]*?<\/details>/g, "").replace(/<svg[\s\S]*?<\/svg>/g, "").replace(/<[^>]+>/g, " ").replace(/\u00a0/g, " ").replace(/\s+/g, " ");
const times = (text: string, words: string) => text.split(words).length - 1;

const ROWS = "From your message: 3 rows, 12 kN on each: 3 × 12 kN = 36 kN.";
type Kept = { lines: string[]; table: BoltedTable; report: BoltedReport; compared: BoltedWorkedOut[] };
const CARDS = fixture("load-part-cards") as Record<"answer" | "width" | "diameter" | "size" | "improve", Kept>;
const from = workedOut(CARDS.answer.lines);
const worked = ({ table, report }: Kept) => ({ table, report, engine_version: "test" });
const extra = (kept: Kept, out = kept.compared[0]) => open(createElement(BoltedExtraCard, { out, worked: worked(kept), from: workedOut(kept.lines), alone: true }));
/** A card for each kind of thing a bolted plan works. A new kind does not compile here until it has one. */
const BOLTED: Record<"answer" | "compare" | NonNullable<BoltedWorkedOut["kind"]>, () => string> = {
  answer: () => open(createElement(BoltedAnswerCard, { worked: worked(CARDS.answer), asked: ["failure"], from })),
  compare: () => extra(CARDS.width),
  size: () => extra(CARDS.size),
  improve: () => extra(CARDS.improve),
  design: () => extra(CARDS.answer, Object.values(fixture("bolted-design").approved.compared)[0] as BoltedWorkedOut),
};

test("an answer says what a load worked out from the message stands on, a question it leaves aside too", () => {
  assert.deepEqual(from, [ROWS]);
  assert.ok(BOLTED.answer().includes(ROWS));
  assert.ok(open(createElement(BoltedAnswerCard, { worked: worked(CARDS.answer), asked: ["outside"], from })).includes(ROWS));
});
test("a comparison of widths says it, which else gives 80 mm as carrying the load", () => {
  const card = BOLTED.compare();
  assert.match(card, /80 mm carries the most: it fails at 36,590 N/);
  assert.match(card, /Check that this load and these strengths are yours: 36,000 N on the whole joint, all its bolts together; the plate the load comes in through \(no material read\) 500 MPa in tension/);
  assert.equal(times(card, "Check that"), 1);
  assert.ok(card.includes(ROWS), card.slice(0, 600));
});
test("a comparison of bolt diameters says it", () => assert.ok(extra(CARDS.diameter).includes(ROWS)));
test("a size to be found says it", () => assert.ok(BOLTED.size().includes(ROWS)));
test("what would make the joint stronger says it", () => assert.ok(BOLTED.improve().includes(ROWS)));
test("a layout designed says it", () => assert.ok(BOLTED.design().includes(ROWS)));

test("every kind of card of the bolted page says it once, in plain sight, and every tool of its planner has a kind", () => {
  for (const [kind, card] of Object.entries(BOLTED)) assert.equal(times(card(), ROWS), 1, kind);
  assert.deepEqual(toolsOf("bolted").filter((tool) => tool !== "describe" && !(tool in BOLTED)), []);
});

// ------------------------------------------------------------------------------------------------------------------- the bonded page
const STRAPS = "From your message: 2 straps, 12 kN on each: 2 × 12 kN = 24 kN.", WORKED = ". Worked out from your message: 2 straps, 12 kN on each: 2 × 12 kN = 24 kN";
const TALK = fixture("joint-talk"), SIDE = fixture("joint-cases"), MADE = fixture("joint-design"), never = () => {};
type Step = { n: number; tool: string; line: string };
/** The page's reply to a plan of a description and what else the message asks, `tools`; `now`: the joint on the page has changed since. */
function bonded(turn: { plan: object & { steps?: Step[] }; approved: { joint: object; report?: object } }, tools: string[], answers: Record<number, Partial<PlanAnswer>>, how: { onStep?: string; changed?: boolean; /** the load was given in an earlier message, and the page kept what it stands on */ earlier?: boolean; /** the plan on the steps' card, as beside the drawing and in a request */ steps?: boolean } = {}): string {
  const { joint, report } = turn.approved, on = how.onStep ?? "describe", kept = (turn.plan.steps ?? []).filter((s) => tools.includes(s.tool));
  const described = { n: 1, tool: "describe", role: "Setup", line: "State the joint: a double lap" };
  const steps = [described, ...(kept.length ? kept : tools.map((tool, k) => ({ n: k + 2, tool, role: "Solver", line: tool })))].map((s) => (s.tool === on ? { ...s, line: how.earlier ? s.line : `${s.line}${WORKED}` } : s));
  const held = how.changed ? { ...joint, units: "changed" } : joint;
  const flow = { ...newKindFlow({ ...turn.plan, steps, state: "proposed", unread: [] } as unknown as Parameters<typeof newKindFlow>[0]), stage: "approved", left: JSON.stringify(joint), ...(how.earlier ? { from: [STRAPS] } : {}),
    worked: tools.includes("answer") ? { joint, report, engine_version: "test" } : undefined,
    answers: Object.fromEntries(Object.entries(answers).map(([n, a]) => [n, { state: "done", heading: "", more: [], note: null, ...a }])) } as unknown as KindFlow;
  const context = { joint: held, answer: report ? { joint, report, engine_version: "test" } : null, stale: false, working: false, problem: "", checked: null } as unknown as JointContextValue;
  const ways = { flow, onFlow: never, onApprove: never, onEdit: never, onPlanAgain: never, onUsual: never };
  const card = how.steps ? createElement(JointPlanCard, ways) : createElement(JointTalkCard, { ...ways, last: [], onUndo: never, onAgain: never, onCompare: never });
  const page = createElement(ConversationContext.Provider, { value: { href: String } as never }, createElement(JointContext.Provider, { value: context }, card));
  return open(createElement(AppRouterContext.Provider, { value: {} as never }, page));
}
const nOf = (turn: { plan: { steps: Step[] } }, tool: string) => turn.plan.steps.find((s) => s.tool === tool)!.n;
const changeOf = (turn: { plan: { steps: (Step & { change?: unknown })[] } }, tool: string) => turn.plan.steps.find((s) => s.tool === tool)!.change;
const compared = { ...TALK.compared.comparison, ask: readCompareAsk(changeOf(TALK.compared, "compare")) }, cased = { ...SIDE.cases.found[0], ask: readCasesAsk(changeOf(SIDE.cases, "cases")) };
const peak = { heading: "The largest shear stress is 20 MPa", asks: "peak" };
/** The message's reply for each kind of card of the bonded page, that card alone in it. */
const BONDED: Record<string, (how?: Parameters<typeof bonded>[3]) => string> = {
  answer: (how) => bonded(TALK.stated, ["answer"], { [nOf(TALK.stated, "answer")]: peak }, how),
  compare: (how) => bonded({ ...TALK.stated, plan: { ...TALK.stated.plan, steps: [] } }, ["compare"], { 2: { compared } }, how),
  cases: (how) => bonded({ ...SIDE.cases, plan: { ...SIDE.cases.plan, steps: [] } }, ["cases"], { 2: { cased } }, how),
  improve: (how) => bonded(MADE.improve, ["improve"], {}, how),
  design: (how) => bonded(MADE.design, ["design"], {}, how),
  check: (how) => bonded({ ...TALK.stated, plan: { ...TALK.stated.plan, steps: [] } }, ["check"], { 2: { heading: "The 3D model gives 21 MPa", more: ["Close to the hand answer."] } }, how),
};

test("a bonded joint's answer says it, over an explanation too", () => {
  assert.ok(BONDED.answer().includes(STRAPS));
  assert.ok(bonded(TALK.stated, ["answer"], { [nOf(TALK.stated, "answer")]: { ...peak, prose: { lines: ["The ends stretch most."], from: null } } }).includes(STRAPS));
});
for (const [kind, words] of [["compare", "a comparison"], ["cases", "several joints side by side"], ["improve", "what would help"], ["design", "a bond designed"], ["check", "a check by the 3D model"]] as const)
  test(`a bonded joint: ${words} says it, once the joint has changed too`, () => {
    assert.ok(BONDED[kind]().includes(STRAPS), BONDED[kind]().slice(0, 900));
    assert.ok(BONDED[kind]({ changed: true }).includes(STRAPS), "changed");
  });

test("every kind of card of the bonded page says it once, in plain sight, and every tool of its planner has a kind", () => {
  for (const [kind, card] of Object.entries(BONDED)) assert.equal(times(card(), STRAPS), 1, kind);
  for (const kind of ["compare", "cases"]) assert.equal(times(BONDED[kind]({ onStep: kind }), STRAPS), 1, `${kind}, its own values worked out`);
  assert.deepEqual(toolsOf("joint").filter((tool) => tool !== "describe" && tool !== "derive" && !(tool in BONDED)), []); // a formula in letters has no number to stand on
});

test("beside an answer the other card does not repeat it", () => {
  const n = nOf(TALK.stated, "answer"), both = { ...TALK.stated, plan: { ...TALK.stated.plan, steps: [...TALK.stated.plan.steps, { n: 9, tool: "compare", role: "Solver", line: "Compare the overlap" }] } };
  const said = bonded(both, ["answer", "compare"], { [n]: peak, 9: { compared } });
  assert.equal(times(said, STRAPS), 1);
});

test("a load given in an earlier message: every kind of card of the bonded page says it once, one that could not be worked and the card of steps too", () => {
  for (const [kind, card] of Object.entries(BONDED)) for (const how of [{ earlier: true }, { earlier: true, changed: true }]) assert.equal(times(card(how), STRAPS), 1, kind);
  const plain = { ...TALK.stated, plan: { ...TALK.stated.plan, steps: [] } }, failed = { state: "failed", heading: "The comparison could not be worked" } as const;
  for (const kind of ["compare", "cases"]) assert.equal(times(bonded(plain, [kind], { 2: failed }, { earlier: true }), STRAPS), 1, kind);
  assert.equal(times(bonded(TALK.stated, ["answer"], { [nOf(TALK.stated, "answer")]: peak }, { earlier: true, steps: true }), STRAPS), 1);
});
