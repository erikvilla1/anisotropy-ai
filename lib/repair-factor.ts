/** A factor of safety counted in a repair's answers (ADR-0136 amendment 14): the loads the repair reaches, sent to the engine to be held
 * against the factor stated, and the answer worded with what it allows of them. Every allowed load is the engine's (ADR-0001). Pure. */
import { carriedData, elasticLimit, shown, unitText } from "./repair";
import type { KeptEntry } from "./conversation";
import { answersGiven, type KindFlow } from "./plan-kinds";
import type { RepairAsk, RepairHeld, RepairSaid } from "./repair-chat";
import { markTaken } from "./factor-words";
import { countedLine, factorLine, factorReply, recordOf, saysNotFactor, WHICH_FACTOR, type FactorSaid } from "./repair-safety";

/** A load held against the factor, as `POST /v1/repairs/safety` answers it. */
export type SafetyLoad = { load: number; allows: number; margin: number | null; kept: boolean | null };
export type RepairSafety = { factor: number; stated: number | null; loads: Record<string, SafetyLoad> };
type Reached = { name: string; load: number; at: string };

/** An entry of a repair's talk, as far as the factor of safety goes by it. */
type TalkEntry = { id: number; role: string; text?: string; said?: unknown; flow?: unknown; request?: unknown; kept?: unknown };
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
/** The messages the person sent in a repair's talk, oldest first: all of them, or those before the entry `id`, which an answer there goes by.
 * A reply to the page's question of the factor is said in full, so that "2" to "Which factor of safety?" states one. A message that got no
 * answer counts too, and so does one kept only in its words. "No" to "Is 3 the factor of safety?" settles that 3: it is marked as taken, so
 * that no later question asks about it again. */
export function messagesOf(entries: readonly TalkEntry[], id?: number): string[] {
  const at = id === undefined ? -1 : entries.findIndex((e) => e.id === id), upTo = at < 0 ? entries : entries.slice(0, at);
  const messages: string[] = [];
  upTo.forEach((e, i) => {
    const kept = keptWords(e), text = kept ? (kept.role === "user" ? kept.text : "") : e.role === "user" ? e.text : "";
    if (!text) return;
    const asked = factorAsked(repliedTo(upTo.slice(0, i)));
    const said = asked === undefined ? null : factorReply(asked, text), before = messages.length - 1;
    if (typeof asked === "number" && said === null && before >= 0 && saysNotFactor(text)) messages[before] = markTaken(messages[before], (run) => run.value === asked);
    messages.push(said ?? text);
  });
  return messages;
}

/** Every load the page holds that the repair reaches, by name, in the unit of its report. Of a repair with a low and a high stated, the low. */
export function reachedLoads(held: RepairHeld): Reached[] {
  const { report, slice } = held, bond = held.bond ?? null, plies = held.plies && !held.pliesStale ? held.plies : null;
  if (!report) return [];
  const force = report.units.force, run = plies ? carriedData(plies) : null, low = typeof run?.high === "number" ? ", the low one of its range" : "";
  const all: [string, number | null | undefined, string, string | undefined][] = [
    ["hand", elasticLimit(report), "the adhesive's elastic limit by hand", force],
    ["slice", slice?.elastic_limit_load, "the adhesive's elastic limit in the solved slice", slice?.units.force],
    ["peel", slice?.peel_limit_load, "the peel strength in the solved slice", slice?.units.force],
    ["ply", slice?.first_ply?.load, "the first ply's strength in the solved slice", slice?.units.force],
    ["first", slice?.first?.load, "the first limit in the solved slice", slice?.units.force],
    ["soften", bond?.onset.load, "the bond's first softening", bond?.units.force],
    ["let_go", bond?.let_go?.load, "the load the bond lets go at", bond?.units.force],
    ["onset", run?.onset, "the first softening with the plies damaging", plies?.units.force],
    ["held", run?.held, `the largest load held${low}`, plies?.units.force],
  ];
  return all.flatMap(([name, load, at, unit]) => (typeof load === "number" && Number.isFinite(load) && unit === force ? [{ name, load, at }] : []));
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
  if (lead) {
    const kept = lead.kept === null ? "" : ` It is ${lead.kept ? "kept" : "not kept"} ${at}.`;
    return { heading: `${lead.allows} allowed with a factor of safety of ${counts}`, line: countedLine(`${name} is in the ${lead.allows}: ${size(lead.load)}, ${lead.at}, over ${counts}.${kept}${rest}`, ask.safety), reached: `Without the factor: ${answer.heading}.` };
  }
  const text = [answer.heading, ...answer.lines].join(" "), seen = new Set<string>();
  const given = worked.filter((w) => (gives(text, size(w.load)) || (w.name === "hand" && ask.topic === "shear")) && !seen.has(size(w.load)) && !!seen.add(size(w.load)));
  if (!given.length) return null;
  const broken = given.filter((w) => w.kept === false), kept = !at ? "" : broken.length ? ` It is not kept ${at} for ${broken.map((w) => w.at).join(", nor for ")}.` : ` They keep it ${at}.`;
  return { heading: answer.heading, line: countedLine(`${name} is in these loads: ${given.map((w) => `${w.allows} for ${w.at}`).join("; ")}.${kept}${rest}`, ask.safety), reached: null };
}

/** The line under a run's own card, whose heading is the load reached: what the factor allows of the loads it gives, else that it is not counted. */
export function runFactorLine(factor: FactorSaid, held: RepairHeld, heading: string, lines: readonly string[] = []): string {
  return countedAnswer({ route: "repair-reference", topic: null, safety: factor }, { kind: "result", heading, lines: [...lines], data: {} }, held)?.line ?? factorLine(factor);
}
