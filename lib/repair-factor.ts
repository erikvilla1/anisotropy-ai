/** A factor of safety counted in a repair's answers (ADR-0136 amendment 14): the loads the repair reaches, sent to the engine to be held
 * against the factor stated, and the answer worded with what it allows of them. Every allowed load is the engine's (ADR-0001). Pure. */
import { carriedData, elasticLimit, loadWarned, lowerMesh, shown, unitText } from "./repair";
import type { KeptEntry } from "./conversation";
import { answersGiven, type KindFlow } from "./plan-kinds";
import type { RepairAsk, RepairHeld, RepairSaid } from "./repair-chat";
import { LOAD_CHANGED, readable, runsOf, spaced } from "./factor-words";
import { markTaken, numbersLeft } from "./numbers-left";
import { countedLine, factorLine, factorReply, recordOf, saysNotFactor, WHICH_FACTOR, type FactorSaid } from "./repair-safety";

/** A load held against the factor, as `POST /v1/repairs/safety` answers it. */
export type SafetyLoad = { load: number; allows: number; margin: number | null; kept: boolean | null };
export type RepairSafety = { factor: number; stated: number | null; loads: Record<string, SafetyLoad> };
type Reached = { name: string; load: number; at: string; /** the load the page's words give, where a finer mesh holds less and is gone by */ said?: number };

/** An entry of a repair's talk, as far as the factor of safety goes by it. */
type TalkEntry = { id: number; role: string; text?: string; said?: unknown; flow?: unknown; request?: unknown; kept?: unknown;
  outcome?: string; change?: unknown; flows?: unknown; /** the load of the repair was changed behind it, by any hand (`loadKept`) */ loadSet?: boolean; /** the change of the load this card made is known */ loadTaken?: boolean;
  /** the load the repair had when the message was the last one */ loadAt?: { load: string; unit: string } };
/** An entry kept in the words it had (an older form, or another page's): who said it, and what it said. */
function keptWords(entry: TalkEntry | undefined): { role: string; text: string } | null {
  if (entry?.role !== "kept") return null;
  const { role, said } = entry.kept as KeptEntry;
  return { role, text: said.map((b) => (b.kind === "row" ? b.cells.join(" ") : b.text)).join("\n") };
}
/** What an entry asks of the factor: the number it may be, null where it asks which one, undefined where it does not ask for it. */
export function factorAsked(entry: TalkEntry | undefined): number | null | undefined {
  const kept = keptWords(entry);
  if (kept) {
    const is = /^Is (\d+(?:\.\d+)?) the factor of safety\?/m.exec(kept.text);
    return kept.role === "user" ? undefined : is ? Number(is[1]) : kept.text.includes(WHICH_FACTOR) ? null : undefined;
  }
  if (entry?.role === "assistant") {
    const { kind, data } = entry.said as RepairSaid;
    return kind !== "ask" || data.factor === undefined ? undefined : typeof data.factor === "number" ? data.factor : null;
  }
  if (planAsksFactor(entry)) return null;
  return entry?.role === "plan" && answersGiven(entry.flow as KindFlow).some((a) => a.heading === WHICH_FACTOR) ? null : undefined;
}
/** Whether an entry is a plan, or a request's stage, that waits for the factor of safety its sentence names and nothing reads. */
export function planAsksFactor(entry: TalkEntry | undefined): boolean {
  const asking = entry?.role === "plan" ? (entry.flow as KindFlow).plan : entry?.role === "request" ? (entry.request as { state: string; question: string | null }) : undefined;
  return asking?.state === "question" && !!asking.question?.startsWith(WHICH_FACTOR);
}
/** The entry a message replies to: the last one before it that is no warning of the page's own checks. */
export const repliedTo = <E extends TalkEntry>(entries: readonly E[]): E | undefined => entries.findLast((e) => !(e.role === "assistant" && (e.said as RepairSaid).kind === "checks"));
/** The numbers a change or a plan that was carried out took, as the page holds what it did and never from a step's quote: the values, and the
 * counts of steps or plies, which are looked for only beside a word of one. A preview not applied, or undone on its card, took none. */
type Took = { values: number[]; counts: number[]; /** whether the load of the repair is one of them */ load?: boolean; /** the sentence worked, where it joins more than one message */ of?: string };
function tookOf(entry: TalkEntry): Took {
  const took: Took = { values: [], counts: [] }, number = (n: unknown): n is number => typeof n === "number" && Number.isFinite(n);
  const add = (change: unknown) => { // a push is held below zero, and its number is written without the sign
    const { value, count, stated, quantity } = (change ?? {}) as { value?: unknown; count?: unknown; quantity?: unknown; stated?: { path?: string; value?: unknown }[] };
    if (quantity === "load" || stated?.some((s) => s.path === "applied.load")) took.load = true;
    if (number(value)) took.values.push(Math.abs(value));
    if (number(count)) took.counts.push(count);
    for (const s of stated ?? []) if (number(s.value) && !s.path?.endsWith(".layup")) (/^steps\.(?:count|plies)$/.test(s.path ?? "") ? took.counts : took.values).push(Math.abs(s.value));
  };
  const flow = (f: KindFlow) => { if (f.stage === "approved") for (const step of f.plan.steps) if (CHANGES.has(step.tool) && step.state !== "failed" && step.state !== "skipped") add(step.change); };
  if (entry.role === "assistant" && entry.outcome === "applied") add((entry.said as RepairSaid).data.change);
  if (entry.role === "card") add(entry.change);
  if (entry.role === "plan") { flow(entry.flow as KindFlow); took.of = (entry.flow as Partial<KindFlow>).plan?.ask; }
  if (entry.role === "request") { for (const f of Object.values((entry.flows ?? {}) as Record<number, KindFlow>)) flow(f); took.of = (entry.request as { ask?: string }).ask; }
  return took;
}
/** The steps of a plan that change the repair by a number the sentence states. */
const CHANGES: ReadonlySet<string> = new Set(["describe", "set", "add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps"]);
const COUNTED_BY = /\b(?:steps?|pl(?:y|ies)|layers?|stages?|of\s+them)\b/i;
/** The messages with each number a change took marked as taken (`markTaken`). A number the messages hold twice may be meant for two things, so
 * neither is marked, and the page asks. */
function markTook(messages: string[], at: readonly number[], { values, counts }: Took): void {
  if (!values.length && !counts.length) return;
  const held = at.map((n) => { const text = spaced(messages[n]), runs = [...runsOf(text)]; for (const r of numbersLeft(text)) if (!runs.some((o) => o.start < r.end && o.end > r.start)) runs.push(r); return runs; });
  const once = (value: number) => held.flat().filter((run) => run.value === value).length === 1;
  for (const n of at) {
    const text = spaced(messages[n]);
    messages[n] = markTaken(text, (run) => run.value !== null && once(run.value) && (values.includes(run.value)
      || (counts.includes(run.value) && COUNTED_BY.test(`${/(?:[^,.;\n](?!\band\b))*$/i.exec(text.slice(0, run.start))![0]}${/^(?:(?!\band\b)[^,.;\n])*/i.exec(text.slice(run.end))![0]}`))));
  }
}
/** The entries with the load the repair has now, `load` as written with its `unit`, kept on the message sent last (amendment 17). Where that
 * message was kept with another load, the load was changed since by some hand, the form, its slider, a card or an undo, also while the chat was
 * hidden: the load then holds, and nothing said of it before is put on it again. A card that made the change is known by itself, whatever unit
 * its number was typed in: it holds what was said up to the card, and not what was said behind it before it was tapped. Another load offered
 * behind it on a card that was passed over is no longer meant; a talk of an older version, where no message keeps a load, does not tell which came last. The same list where nothing changed. */
export function loadKept<E extends TalkEntry>(entries: E[], load: string, unit: string): E[] {
  const at = entries.findLastIndex((e) => e.role === "user" || keptWords(e)?.role === "user");
  if (at < 0) return entries;
  const was = entries[at].loadAt, same = was?.load === load && was.unit === unit, changed = !!was && was.unit === unit && !same;
  const taken = entries.flatMap((e, i) => (!e.loadTaken && tookOf(e).load ? [i] : []));
  if (same && !taken.length) return entries;
  const over = was && taken.length ? entries.findLastIndex((e, i) => i > taken.at(-1)! && offersLoad(e)) : -1;
  return entries.map((e, i) => {
    const marks = { ...(i === at && !same ? { loadAt: { load, unit } } : {}), ...(taken.includes(i) ? { loadTaken: true } : {}), ...(i === over || (i === at && changed && !taken.length) ? { loadSet: true } : {}) };
    return Object.keys(marks).length ? { ...e, ...marks } : e;
  });
}
/** Whether an entry is a card that offers another load and was not applied. */
function offersLoad(entry: TalkEntry): boolean {
  const change = entry.role === "assistant" && entry.outcome !== "applied" ? ((entry.said as RepairSaid).data.change as { quantity?: unknown } | undefined) : undefined;
  return change?.quantity === "load";
}
/** The messages the person sent in a repair's talk, oldest first: all of them, or those before the entry `id`, which an answer there goes by.
 * A reply to the page's question of the factor is said in full, so that "2" to "Which factor of safety?" states one. A message that got no
 * answer counts too, and so does one kept only in its words. "No" to "Is 3 the factor of safety?" settles that 3, and a change or a plan
 * carried out has read the numbers it took: each is marked as taken, so that no later question asks about it again. The message behind which
 * the load itself was last changed so is marked too (`LOAD_CHANGED`): the load of the repair holds what was said of it up to there. */
export function messagesOf(entries: readonly TalkEntry[], id?: number): string[] {
  const at = id === undefined ? -1 : entries.findIndex((e) => e.id === id), upTo = at < 0 ? entries : entries.slice(0, at);
  const messages: string[] = [], own: boolean[] = []; let changed = -1; // whether each is in the person's words, and no reply said in full
  upTo.forEach((e, i) => {
    const kept = keptWords(e), text = kept ? (kept.role === "user" ? kept.text : "") : e.role === "user" ? e.text : "";
    if (!text) {
      const took = tookOf(e), last = messages.length - 1;
      if (took.load || e.loadSet) changed = last;
      const of = took.of === undefined ? "" : spaced(took.of);
      markTook(messages, messages.flatMap((m, n) => (own[n] && (n === last || (of && of.includes(readable(m).trim()))) ? [n] : [])), took);
      return;
    }
    const asked = factorAsked(repliedTo(upTo.slice(0, i)));
    const said = asked === undefined ? null : factorReply(asked, text), before = messages.length - 1;
    if (typeof asked === "number" && said === null && before >= 0 && saysNotFactor(text)) messages[before] = markTaken(messages[before], (run) => run.value === asked);
    messages.push(said ?? text); own.push(said === null);
    if (e.loadSet || (e.kept as { state?: { loadSet?: boolean } } | undefined)?.state?.loadSet) changed = messages.length - 1;
  });
  return messages.map((message, n) => (n === changed ? `${message}\n${LOAD_CHANGED}` : message));
}

/** Every load the page holds that the repair reaches, by name, in the unit of its report. Of a repair with a low and a high stated, the low; of
 * a load carried on more than one mesh, the least held. */
export function reachedLoads(held: RepairHeld): Reached[] {
  const { report, slice } = held, bond = held.bond ?? null, plies = held.plies && !held.pliesStale ? held.plies : null;
  if (!report) return [];
  const force = report.units.force, run = plies ? carriedData(plies) : null, low = typeof run?.high === "number" ? ", the low one of its range" : "";
  const lower = plies ? lowerMesh(plies, held.pliesFiner, held.pliesSettle)?.held ?? null : null, less = lower !== null && lower < run!.held!;
  const all: [string, number | null | undefined, string, string | undefined][] = [
    ["hand", elasticLimit(report), "the adhesive's elastic limit by hand", force],
    ["slice", slice?.elastic_limit_load, "the adhesive's elastic limit in the solved slice", slice?.units.force],
    ["peel", slice?.peel_limit_load, "the peel strength in the solved slice", slice?.units.force],
    ["ply", slice?.first_ply?.load, "the first ply's strength in the solved slice", slice?.units.force],
    ["first", slice?.first?.load, "the first limit in the solved slice", slice?.units.force],
    ["soften", bond?.onset.load, "the bond's first softening", bond?.units.force],
    ["let_go", bond?.let_go?.load, "the load the bond lets go at", bond?.units.force],
    ["onset", run?.onset, "the first softening with the plies damaging", plies?.units.force],
    ["held", less ? lower : run?.held, less ? "the largest load held on a finer mesh" : `the largest load held${low}`, plies?.units.force],
  ];
  return all.flatMap(([name, load, at, unit]) => (typeof load === "number" && Number.isFinite(load) && unit === force ? [{ name, load, at, ...(name === "held" && less ? { said: run!.held! } : {}) }] : []));
}

/** What to ask the engine for an answer that counts a factor: null where none is counted, or the page holds no load. */
export function safetyAsked(held: RepairHeld, factor: FactorSaid): { factor: number; stated: number | null; loads: Record<string, number> } | null {
  const { counts } = recordOf(factor), reached = reachedLoads(held);
  return counts === undefined || !reached.length ? null : { factor: counts, stated: held.report?.lap.load || null, loads: Object.fromEntries(reached.map((r) => [r.name, r.load])) };
}

/** The load a question asks for, where its answer gives one: the first of its heading. */
function askedLoad(ask: Extract<RepairAsk, { route: "repair-result" }>, answer: RepairSaid, held: RepairHeld): string | null {
  if (answer.kind !== "result") return null;
  if (ask.topic === "limit") return "hand";
  if (ask.topic === "carries") return ask.failed ? null : "held";
  if (ask.topic === "bond") return ask.plies ? null : ask.onset ? "soften" : "let_go";
  return ask.topic === "first" ? "first" : ask.topic === "ply" && !(held.plies && !held.pliesStale) ? "ply" : null;
}
const gives = (text: string, load: string): boolean => {
  for (let at = text.indexOf(load); at >= 0; at = text.indexOf(load, at + 1)) if (!/[\d.,\u2212-]/.test(text[at - 1] ?? " ")) return true;
  return false;
};

/** An answer with the factor counted: the load asked for leads as the factor allows it, or the line lists what it allows of each load the answer
 * gives. Null where the engine has not worked them for this factor and these loads, so the answer says that the factor is not counted. */
export function countedAnswer(ask: Extract<RepairAsk, { route: "repair-result" | "repair-reference" }>, answer: RepairSaid, held: RepairHeld): { heading: string; line: string; reached: string | null } | null {
  const { counts } = recordOf(ask.safety), safety = held.safety;
  if (counts === undefined || !held.report || safety?.factor !== counts || safety.stated !== (held.report.lap.load || null)) return null;
  const force = unitText(held.report.units.force), size = (load: number) => `${shown(load)} ${force}`;
  const worked = reachedLoads(held).flatMap((r) => { const s = safety.loads[r.name]; return s && s.load === r.load ? [{ ...r, kept: s.kept, allows: size(r.load < 0 ? -s.allows : s.allows) }] : []; });
  const at = safety.stated === null ? "" : `at the ${size(safety.stated)} stated`, name = `The factor of safety of ${counts}`, rest = " The other loads are given without it.";
  const asked = ask.route === "repair-result" ? askedLoad(ask, answer, held) : null, lead = worked.find((w) => w.name === asked);
  // of a load carried that may be too high, "kept" is not said: "not kept" is, which a lower load leaves as it is
  // nor of a range's low, carried on the first mesh alone, where a finer mesh holds less of the stated values
  const warned = held.plies ? loadWarned(held.plies, held.pliesFiner, held.pliesSettle) : "", lower = held.plies ? lowerMesh(held.plies, held.pliesFiner, held.pliesSettle) : null;
  const least = lower ? carriedData(held.plies!).held! * (lower.held / held.plies!.load.held) : Infinity;
  const unsure = (w: (typeof worked)[number]): boolean => w.name === "held" && w.kept === true && (warned !== "" || Math.abs(safety.stated ?? 0) * counts > least);
  const notShown = (w: (typeof worked)[number]): string => ` Whether ${w.at} keeps it ${at} is not shown: ${warned ? "that load may be too high" : "a finer mesh holds less"}.`;
  if (lead) {
    const kept = lead.kept === null ? "" : unsure(lead) ? notShown(lead) : ` It is ${lead.kept ? "kept" : "not kept"} ${at}.`;
    return { heading: `${lead.allows} allowed with a factor of safety of ${counts}`, line: countedLine(`${name} is in the ${lead.allows}: ${size(lead.load)}, ${lead.at}, over ${counts}.${kept}${rest}`, ask.safety), reached: `Without the factor: ${answer.heading}.` };
  }
  const text = [answer.heading, ...answer.lines].join(" "), seen = new Set<string>();
  const given = worked.filter((w) => (gives(text, size(w.said ?? w.load)) || (w.name === "hand" && ask.topic === "shear")) && !seen.has(size(w.load)) && !!seen.add(size(w.load)));
  if (!given.length) return null;
  const broken = given.filter((w) => w.kept === false), doubt = given.find(unsure);
  const kept = !at ? "" : `${broken.length ? ` It is not kept ${at} for ${broken.map((w) => w.at).join(", nor for ")}.` : doubt ? "" : ` They keep it ${at}.`}${doubt ? notShown(doubt) : ""}`;
  return { heading: answer.heading, line: countedLine(`${name} is in these loads: ${given.map((w) => `${w.allows} for ${w.at}`).join("; ")}.${kept}${rest}`, ask.safety), reached: null };
}

/** The line under a run's own card, whose heading is the load reached: what the factor allows of the loads it gives, else that it is not counted. */
export function runFactorLine(factor: FactorSaid, held: RepairHeld, heading: string, lines: readonly string[] = []): string {
  return countedAnswer({ route: "repair-reference", topic: null, safety: factor }, { kind: "result", heading, lines: [...lines], data: {} }, held)?.line ?? factorLine(factor);
}
