"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowUp, MessagesSquare } from "lucide-react";
import { answeredAsk, asksOf, asksWhy, boltedEmpty, boltedNext, boltedParts, boltedTitle, BOLTED_EXAMPLES, BOLTED_START, factorOpen, keptBolted, keptUncounted, sameBolted, type BoltedAsks, type BoltedTable, type BoltedWorked, type BoltedWorkedOut, type Uncounted } from "@/lib/bolted";
import { boltedOtherCase, boltedOtherCaseLines, saidBack, stillOpen } from "@/lib/bolted-other-case";
import { unitsAsked } from "@/lib/bolted-units";
import { takeHandoff } from "@/lib/handoff";
import { workedOut } from "@/lib/joint-card";
import { fromMessage, keptStands, standsAfter, type LoadStands } from "@/lib/load-stands";
import { typedMessage } from "@/lib/message-text";
import { keepUnits } from "@/lib/number-format";
import { keptAfter, keptWarning, type KeptValue } from "@/lib/old-values";
import { refusalLines } from "@/lib/plan-kinds";
import { onlyEnergies } from "@/lib/load-or-energy";
import { notAnswered, unreadLines, type UnreadLine } from "@/lib/proposals";
import { approveBoltedPlan, askBoltedPlan, assistantInfo, MAX_MESSAGE, noPlanner, StudioError, type AssistantInfo } from "@/lib/studio-api";
import { customerText } from "@/lib/studio-copy";
import { tabStorage } from "@/components/studio/project-context";
import { BoltedAnswerCard, BoltedExtraCard } from "./bolted-answer-card";
import { KeptEntryView, useConversation, useKeptTalk, type KeptWordsEntry } from "./conversation";
import { Doing, explained, NotInAnswer, StandingWarning } from "./talk-parts";
import { useNewest } from "./use-newest";

type Entry =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "said"; title: string; lines: string[]; unread?: UnreadLine[]; wrong?: boolean }
  /** values or words asked for, with the sentence the next message completes and what it is asked for */
  | { id: number; role: "ask"; ask: string; text: string; read: string[]; missing: string[] }
  /** an answer with what it was worked with; `before` is what the conversation held until then, for Undo; `uncounted`: what of the message it does not count */
  | { id: number; role: "answer"; worked: BoltedWorked; asked: BoltedAsks[]; questions?: string[]; uncounted?: Uncounted; compared: BoltedWorkedOut[]; read: string[]; /** what its numbers were worked out to, in any step, and what the joint's load stands on from an earlier message */ from?: string[]; before: BoltedTable | null; /** what the load of `before` stood on */ stoodOn?: LoadStands | null; left: UnreadLine[]; /** strengths of an earlier material that the joint still holds */ kept?: KeptValue[]; /** the messages the joint was stated and changed with */ told?: string[]; /** what is not counted since a later message was held back */ since?: Uncounted; /** the units the message asked for */ units?: string[] }
  | KeptWordsEntry;
type NewEntry = Entry extends infer E ? E extends { id: number } ? Omit<E, "id"> : never : never;

/** An answer kept before `from` was has the lines of its message alone. */
const saidFrom = (e: Extract<Entry, { role: "answer" }>) => e.from ?? workedOut(e.read);
const NOT_NOW = "Sentences can't be read here right now, so nothing was worked. Try again later.";

/** The bolted joint's conversation (ADR-0236): each message is planned by the API with the joint the conversation holds, and worked at
 * once: asking is the approval. A value that is missing is asked for, and the answer to that goes with the sentence it completes. */
export function BoltedChat({ apiBaseUrl, onTitle }: { apiBaseUrl: string; onTitle: (title: string) => void }) {
  const { opened, notice, keepValues } = useConversation();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [table, setTable] = useState<BoltedTable>({});
  const [loadStands, setLoadStands] = useState<LoadStands | null>(null); // what the joint's load was worked out from, for every later card
  const [input, setInput] = useState("");
  const [model, setModel] = useState<AssistantInfo | null>(null);
  const [known, setKnown] = useState(!apiBaseUrl); // whether a model reads here has been asked
  const [doing, setDoing] = useState<{ done: string[]; now: string } | null>(null);
  const next = useRef(1);
  const composer = useRef<HTMLTextAreaElement>(null);
  const nextId = () => { next.current += 1; return next.current; };
  const add = useCallback((...made: NewEntry[]) => setEntries((list) => [...list, ...made.map((e) => ({ ...e, id: nextId() }) as Entry)]), []);
  const talk = useKeptTalk<Entry>("bolted", entries, setEntries, { nextId, restore: (e) => (["user", "said", "ask", "answer"].includes(e.role) ? e : null) });

  const read = useRef(false), wasOpen = useRef<Uncounted>(false); // what the conversation read back left out
  useEffect(() => {
    if (!opened || read.current) return;
    read.current = true;
    setTable(keptBolted(opened.values));
    setLoadStands(keptStands(opened.values));
    const left = (opened.values as { uncounted?: unknown } | null)?.uncounted;
    wasOpen.current = keptUncounted(left);
  }, [opened]);

  useEffect(() => {
    if (!apiBaseUrl) return;
    let current = true;
    void assistantInfo(apiBaseUrl).then((info) => { if (current) { setModel(info); setKnown(true); } });
    return () => { current = false; };
  }, [apiBaseUrl]);

  const answers = entries.filter((e): e is Extract<Entry, { role: "answer" }> => e.role === "answer");
  const stands = answers.findLast((e) => sameBolted(e.worked.table, table)); // the last answer for the joint as it is
  const open = stands ? stands.since ?? stands.uncounted ?? false : wasOpen.current;
  const title = stands ? boltedTitle(stands.worked.report) : "";
  useEffect(() => { onTitle(title || "Bolted joint"); }, [title, onTitle]);
  // kept from the first message on, an empty joint too: until one is worked the conversation is named by its first words
  const begun = entries.some((e) => e.role === "user");
  useEffect(() => { if (opened && read.current && begun) keepValues({ bolted: table, ...(open ? { uncounted: open } : {}), ...(loadStands ? { stands: loadStands } : {}) }, title); }, [opened, begun, table, loadStands, open, title, keepValues]);

  // a sentence carried from the start is sent once, as typed here; words that only asked for a bolted joint head the talk
  const carried = useRef(false);
  useEffect(() => {
    if (carried.current || !known || !opened) return;
    carried.current = true;
    const { prompt, setUp } = takeHandoff(tabStorage());
    if (setUp && setUp !== prompt) add({ role: "user", text: setUp }, { role: "said", title: "State the joint or the patch", lines: BOLTED_START });
    if (prompt) void send(prompt);
  }, [known, opened]); // eslint-disable-line react-hooks/exhaustive-deps
  const [early, setEarly] = useState(false); // sent before the page had read its conversation: it goes as soon as it has
  useEffect(() => { if (early && known && opened) { setEarly(false); void send(); } }, [early, known, opened]); // eslint-disable-line react-hooks/exhaustive-deps

  async function send(typed?: string) {
    const message = typedMessage(typed ?? input);
    if (!message || doing) return;
    if (!known || !opened) { setInput(message); setEarly(true); return; }
    if (typed === undefined || typed === input) setInput("");
    add({ role: "user", text: message });
    const last = entries.at(-1);
    if (asksWhy(message, stands !== undefined) && last?.role !== "ask") {
      setDoing({ done: [], now: "Finding why" });
      const prose = await explained(apiBaseUrl, message, "repair");
      setDoing(null);
      if (prose) { add({ role: "said", title: "", lines: [...prose.lines, ...(prose.from ? [prose.from] : [])] }); return; }
    }
    if (!apiBaseUrl || !model?.proposes) { add({ role: "said", title: "Not read", lines: [NOT_NOW], wrong: true }); return; }
    const whole = last?.role === "ask" ? answeredAsk(last.ask, last.missing, message, last.text) : message;
    await work(whole.length > MAX_MESSAGE ? message : whole);
  }

  async function work(ask: string) {
    setDoing({ done: [], now: "Reading your message" });
    const failed = (title: string, error: unknown, otherwise: string) => add({ role: "said", title, lines: [error instanceof StudioError ? error.message : otherwise], wrong: true });
    try {
      const plan = await askBoltedPlan(apiBaseUrl, ask, table);
      const lines = plan.steps.filter((s) => s.tool === "describe").map((s) => s.line);
      if (plan.state === "question") { add({ role: "ask", ask, text: customerText(plan.question) ?? "Which part of the joint do you mean?", read: lines, missing: [] }); return; }
      if (plan.state !== "proposed") {
        const reasons = refusalLines(plan.reason), energy = onlyEnergies(plan);
        add(plan.state === "unavailable" ? { role: "said", title: "Not read", lines: [NOT_NOW], wrong: true }
          : { role: "said", title: plan.state === "capped" ? "Today's questions are used" : energy ? "Nothing changed" : "Not worked", unread: energy ? [] : unreadLines(plan.unread), wrong: !energy,
            lines: reasons.length ? reasons : [plan.state === "capped" ? "You can ask again after midnight UTC." : "It could not be done with what is worked here."] });
        return;
      }
      const answer = plan.steps.filter((s) => s.tool === "answer"), asked = answer.map((s) => asksOf((s.change as { asks?: unknown } | null)?.asks));
      const told = stands?.told ?? [], isWhole = plan.steps.some((s) => s.tool === "describe" && (s.change as { whole?: unknown } | null)?.whole === true);
      // a question that changes nothing is answered only where it names this joint (ADR-0236 amendment 13)
      const asksOnly = !boltedEmpty(table) && !isWhole && answer.length > 0 && plan.steps.every((s) => s.tool === "answer" || s.tool === "describe") && asked.some((a) => a !== "outside");
      const another = (): boolean => {
        const other = boltedOtherCase(ask, table, { report: stands?.worked.report, asks: asked, told });
        if (!other) return false;
        const { heading, lines: why } = boltedOtherCaseLines(other, table, stands?.worked.report);
        const since = factorOpen(plan.unread.filter(stillOpen), [], open);
        if (since !== open) { if (stands) setEntries((list) => list.map((e) => (e.id === stands.id && e.role === "answer" ? { ...e, since } : e))); else wasOpen.current = since; }
        add({ role: "said", title: heading, lines: why });
        return true;
      };
      const before = asksOnly && answer.length === plan.steps.length; // nothing but answers: read before anything is worked
      if (before && another()) return;
      setDoing({ done: ["Read the joint"], now: "Working it by hand" });
      const said = await approveBoltedPlan(apiBaseUrl, plan.id, table, plan.base);
      if (!said.report) { add({ role: "ask", ask, text: said.question ?? "Which values does the joint have?", read: lines, missing: said.missing }); return; }
      const questions = answer.map((s) => String((s.change as { question?: unknown } | null)?.question ?? s.quote ?? ""));
      const compared = Object.values(said.compared), changed = !sameBolted(table, said.bolted);
      const asks: BoltedAsks[] = asked.length ? asked : compared.some((c) => c.kind === "design") ? ["failure"] : compared.length ? [] : ["whole"];
      const same = asksOnly && !changed;
      if (same && !before && another()) return;
      const unread = same ? plan.unread.filter((part) => !saidBack(part)) : plan.unread;
      const used = unread.reduce((text, part) => text.replace(part.quote, " "), ask); // what was not used says nothing of the joint
      const uncounted = factorOpen(unread, plan.steps, open, (table.safety as { factor?: number } | undefined)?.factor);
      const standing = standsAfter(loadStands, table, plan.steps, said.bolted);
      setTable(said.bolted);
      setLoadStands(standing);
      add({ role: "answer", worked: { table: said.bolted, report: said.report, engine_version: said.engine_version }, questions, uncounted, asked: asks, units: unitsAsked(ask), compared, read: lines, from: fromMessage(plan.steps.map((s) => s.line), standing, said.bolted, boltedParts(said.report)),
        before: changed && !boltedEmpty(table) ? table : null, stoodOn: loadStands, left: notAnswered(unread), kept: keptAfter(table, said.bolted, plan.steps, answers.at(-1)?.kept),
        told: isWhole ? [used] : changed ? [...told, used] : stands?.told });
    } catch (error) {
      if (noPlanner(error)) add({ role: "said", title: "Not read", lines: [NOT_NOW], wrong: true });
      else failed("Not worked", error, "The answer could not be worked. Try again.");
    } finally { setDoing(null); }
  }

  /** Asked again of the answer that stands: read from it, with nothing planned or worked. */
  const askStanding = (say: string, asks: BoltedAsks) => { if (stands && !doing) add({ role: "user", text: say }, { role: "answer", worked: stands.worked, asked: [asks], uncounted: open, compared: [], read: [], from: loadStands ? fromMessage([], loadStands, table, boltedParts(stands.worked.report)) : saidFrom(stands), before: null, left: [], kept: answers.at(-1)?.kept, told: stands.told }); };
  function undo(e: Extract<Entry, { role: "answer" }>) {
    if (!e.before) return;
    setTable(e.before);
    setLoadStands(e.stoodOn ?? null);
    add({ role: "said", title: "", lines: ["Undone. The joint is as it was before that change."] });
  }
  const fill = (say: string) => { setInput(say); composer.current?.focus(); }; // at once: Enter pressed right after sends what was filled in

  const asked = entries.filter((e) => e.role === "user").length, newestAsk = entries.findLastIndex((e) => e.role === "user");
  const newest = useNewest(asked, `${entries.length} ${doing?.now}`);
  const last = entries.at(-1), chips = last?.role === "answer" && stands === last && !doing ? boltedNext(last.worked.report, last.asked) : [];
  return (
    <div className="wing-chat" data-testid="bolted-chat" ref={talk}>
      {entries.length || doing ? (
        <div className="wing-chat-scroll" aria-live="polite" aria-relevant="additions">
          {notice ? <p className="conv-notice" role="status">{notice}</p> : null}
          {entries.map((e, k) => e.role === "user" ? <div className="chat-user" key={e.id} ref={k === newestAsk ? newest : undefined} data-entry={e.id}>{e.text}</div>
            : e.role === "kept" ? <KeptEntryView key={e.id} kept={e.kept} /> : (
              <div className="chat-assistant" key={e.id} data-entry={e.id} data-testid="bolted-chat-answer" data-kind={e.role}>
                <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
                <div>
                  {e.role === "ask" ? (
                    <div className="ac-ask" data-testid="bolted-asks"><p data-testid="plan-question">{keepUnits(e.text)}</p>{e.read.length ? <ul data-testid="plan-read">{e.read.map((line) => <li key={line}>{keepUnits(line)}</li>)}</ul> : null}</div>
                  ) : e.role === "said" ? (
                    <>{e.title ? <h4>{e.title}</h4> : null}{e.lines.map((line) => <p key={line} className={e.wrong ? "chat-problem" : undefined}>{keepUnits(line)}</p>)}<Unread lines={e.unread ?? []} /></>
                  ) : (
                    <>
                      {e.compared.map((c, n) => c.kind === "design" ? <BoltedExtraCard key={n} out={c} worked={e.worked} alone={!e.asked.length && n === 0} uncounted={e.uncounted} from={e.asked.length ? [] : saidFrom(e)} old={sameBolted(e.worked.table, table) ? undefined : "The joint has changed since, so this is the design as it was."} /> : null)}
                      {e.asked.length ? <BoltedAnswerCard worked={e.worked} asked={e.asked} units={e.units} questions={e.questions} uncounted={e.uncounted} read={e.read} from={saidFrom(e)} old={sameBolted(e.worked.table, table) ? undefined : "The joint has changed since, so this answer is for the values it had."}
                        actions={e.before && sameBolted(e.worked.table, table) && e === answers.at(-1) ? <button type="button" onClick={() => undo(e)} data-testid="bolted-undo">Undo this change</button> : null} /> : null}
                      {e.compared.map((c, n) => c.kind === "design" ? null : <BoltedExtraCard key={n} out={c} worked={e.worked} alone={!e.asked.length && n === 0} uncounted={e.uncounted} from={e.asked.length ? [] : saidFrom(e)} old={sameBolted(e.worked.table, table) ? undefined : "The joint has changed since, so this comparison is for the values it had."} />)}
                      <NotInAnswer lines={e.left} />
                    </>
                  )}
                </div>
              </div>
            ))}
          {doing ? <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span><div><Doing what="bolted" done={doing.done} now={doing.now} /></div></div> : null}
        </div>
      ) : opened ? (
        <div className="wing-chat-scroll ac-start" data-testid="bolted-start"><h2>State a bolted joint or patch</h2>{BOLTED_START.map((line) => <p key={line}>{line}</p>)}
          {notice ? <p className="conv-notice" role="status">{notice}</p> : null}
          <div className="bolted-examples" aria-label="Examples to start from">{BOLTED_EXAMPLES.map((x) => <button type="button" key={x.title} onClick={() => fill(x.say)} data-testid="bolted-example"><strong>{x.title}</strong><span>{x.say}</span></button>)}</div></div>
      ) : null}
      <div className="chat-foot">
        <StandingWarning lines={keptWarning(answers.at(-1)?.kept ?? [], table)} />
        {chips.length ? <div className="ac-next" data-testid="bolted-next">{chips.map((c) => <button type="button" key={c.asks} onClick={() => askStanding(c.say, c.asks)}>{c.say}</button>)}</div> : null}
        <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); void send(); }}>
          <textarea ref={composer} aria-label="Message the bolted joint assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
            placeholder={last?.role === "ask" ? "Your answer" : boltedEmpty(table) ? "State the joint or the patch" : "Ask, or say what to change"}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send(); } }} />
          <div className="composer-footer">
            <span className="chat-note">Every number is worked by our solver</span>
            <button className="send-button" type="submit" disabled={!input.trim() || !!doing} aria-label="Send message"><ArrowUp size={18} /></button>
          </div>
        </form>
      </div>
    </div>
  );
}

/** Words of the message that were not used, each with why. */
function Unread({ lines }: { lines: UnreadLine[] }) {
  return lines.length ? <ul className="chat-understood" data-testid="plan-unread">{lines.map((l) => <li key={l.quote}>“{l.quote}”: {l.words}</li>)}</ul> : null;
}
