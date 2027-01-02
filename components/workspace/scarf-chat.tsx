"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowUp, MessagesSquare } from "lucide-react";
import { answeredAsk } from "@/lib/bolted";
import { takeHandoff } from "@/lib/handoff";
import { typedMessage } from "@/lib/message-text";
import { keepUnits } from "@/lib/number-format";
import { refusalLines } from "@/lib/plan-kinds";
import { notAnswered, unreadLines, type UnreadLine } from "@/lib/proposals";
import { picked, asksOf, confirmSaid, CONFIRM_YES, asksWhy, keptScarf, sameScarf, scarfEmpty, scarfNext, scarfTitle, SCARF_EXAMPLES, SCARF_START, type FactorNote, type ScarfAsks, type ScarfCompared, type ScarfShown, type ScarfTable, type ScarfWorked } from "@/lib/scarf";
import { afterAnswer, afterUndo, allCount, answered, EMPTY_RECORD, factorsNamed, keptRecord, later, onlyAnEnergy, onlyAsks, outSaid, settles, takenOff, takenOffSaid, TAKES_OFF, together, unworkedSaid, whichOut, withMessage, without, withUnworked, type FactorSaid, type ScarfRecord } from "@/lib/scarf-factors";
import { approveScarfPlan, askScarfPlan, assistantInfo, MAX_MESSAGE, noPlanner, StudioError, type AssistantInfo, type Plan, type UnreadPart } from "@/lib/studio-api";
import { customerText } from "@/lib/studio-copy";
import { tabStorage } from "@/components/studio/project-context";
import { CLOSED_BEFORE_YES, putRepairHandoff, readsAsRepair, takeRepairHandoff, wholeStatement, type RepairConfirmed } from "@/lib/repair-reading";
import { asChat } from "@/lib/work-view";
import { REPAIR_HREF } from "@/lib/workspaces";
import { KeptEntryView, useConversation, useKeptTalk, type KeptWordsEntry } from "./conversation";
import { RepairAnswers, RepairReading } from "./repair-reading";
import { ScarfAnswerCard, ScarfCompareCard, ScarfConfirm } from "./scarf-answer-card";
import { Doing, explained, NotInAnswer } from "./talk-parts";
import { useNewest } from "./use-newest";

type Entry =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "said"; title: string; lines: string[]; unread?: UnreadLine[]; wrong?: boolean }
  /** values or words asked for, with the sentence the next message completes and what it is asked for; `factors`: those the sentence states, which go on the
   * record if no message completes it; `sent`: the messages it is made of, which stay on the record as not worked until it is answered (ADR-0243 amendment 6) */
  | { id: number; role: "ask"; ask: string; text: string; read: string[]; missing: string[]; factors?: UnreadPart[]; sent?: number[] }
  /** a new statement's values, shown for the engineer's one yes before anything is worked with them (amendment 8): the plan that the yes works, as it was shown, with what its
   * answer needs; the rest as `ask`'s, for words that say what is wrong. `again`: a bare "no" was said to it */
  | { id: number; role: "confirm"; ask: string; plan: Plan; table: ScarfTable; shown: ScarfShown; read: string[]; factors?: UnreadPart[]; sent?: number[]; joined: number | null; takesOff: boolean; again?: boolean }
  /** an answer with what it was worked with; `before` is what the conversation held until then, for Undo, and `was` its record; `note`: the factors of safety,
   * the numbers left out and the messages not worked so far, as they stood (amendment 6); `left`: what else of its message is not in it */
  | { id: number; role: "answer"; worked: ScarfWorked; asked: ScarfAsks[]; compared: ScarfCompared[]; read: string[]; before: ScarfTable | null; was?: ScarfRecord; note?: FactorNote; left: UnreadLine[] }
  /** a whole repair in one message, on its card until the yes (ADR-0254); then its answers, with the scarf they are of */
  | { id: number; role: "reading"; statement: string; user: number }
  | { id: number; role: "confirmed"; done: RepairConfirmed }
  | KeptWordsEntry;
type NewEntry = Entry extends infer E ? E extends { id: number } ? Omit<E, "id"> : never : never;

const NOT_NOW = "Sentences can't be read here right now, so nothing was worked. Try again later.";

const factorsIn = (unread: readonly UnreadPart[]): UnreadPart[] => unread.filter((p) => p.reason === "factor_stated" || p.reason === "no_factor");
const noteOf = ({ factors, left, unworked }: ScarfRecord, ended: FactorSaid[] = []): FactorNote => ({ factors, left, ...(unworked.length ? { unworked } : {}), ...(ended.length ? { ended } : {}) });

/** The flush scarf's conversation (ADR-0243 amendment 3), on the bolted joint's pattern (ADR-0236): each message is planned by the API with the scarf the
 * conversation holds, and worked at once: asking is the approval. A value that is missing is asked for, and the answer to that goes with the sentence it completes. */
export function ScarfChat({ apiBaseUrl, onTitle }: { apiBaseUrl: string; onTitle: (title: string) => void }) {
  const { opened, notice, keepValues } = useConversation();
  const router = useRouter();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [table, setTable] = useState<ScarfTable>({});
  const [record, setRecord] = useState<ScarfRecord>(EMPTY_RECORD); // the factors of safety read, the numbers left out and the messages that gave no answer, over the whole conversation
  const [input, setInput] = useState("");
  const [model, setModel] = useState<AssistantInfo | null>(null);
  const [known, setKnown] = useState(!apiBaseUrl); // whether a model reads here has been asked
  const [doing, setDoing] = useState<{ done: string[]; now: string } | null>(null);
  const next = useRef(1);
  const composer = useRef<HTMLTextAreaElement>(null);
  const nextId = () => { next.current += 1; return next.current; };
  const add = useCallback((...made: NewEntry[]) => setEntries((list) => [...list, ...made.map((e) => ({ ...e, id: nextId() }) as Entry)]), []);
  const talk = useKeptTalk<Entry>("scarf", entries, setEntries, { nextId, restore: (e) => (e.role === "reading" ? { id: e.id, role: "said", title: CLOSED_BEFORE_YES.title, lines: [CLOSED_BEFORE_YES.text], wrong: true } : ["user", "said", "ask", "confirm", "answer", "confirmed"].includes(e.role) ? e : null) });

  const read = useRef(false);
  useEffect(() => {
    if (!opened || read.current) return;
    read.current = true;
    const held = keptScarf(opened.values);
    setTable(held);
    setRecord(keptRecord(opened.values, held));
  }, [opened]);

  useEffect(() => {
    if (!apiBaseUrl) return;
    let current = true;
    void assistantInfo(apiBaseUrl).then((info) => { if (current) { setModel(info); setKnown(true); } });
    return () => { current = false; };
  }, [apiBaseUrl]);

  const answers = entries.filter((e): e is Extract<Entry, { role: "answer" }> => e.role === "answer");
  const stands = answers.findLast((e) => sameScarf(e.worked.table, table)); // the last answer for the joint as it is
  const title = stands ? scarfTitle(stands.worked.table, stands.worked.report) : "";
  useEffect(() => { onTitle(title || "Scarf repair"); }, [title, onTitle]);
  // kept from the first message on, an empty scarf too: until one is worked the conversation is named by its first words
  const begun = entries.some((e) => e.role === "user");
  useEffect(() => { if (opened && read.current && begun) keepValues({ scarf: table, ...(record.next > 1 ? { factors: record.factors, next: record.next } : {}), ...(record.left.length ? { left: record.left } : {}), ...(record.unworked.length ? { unworked: record.unworked } : {}) }, title); }, [opened, begun, table, record, title, keepValues]);

  // a sentence carried from the start is sent once, as typed here; words that only asked for a scarf head the talk
  const carried = useRef(false);
  useEffect(() => {
    if (carried.current || !known || !opened) return;
    carried.current = true;
    const read = takeRepairHandoff(tabStorage(), "scarf"); // confirmed in the main chat: the page opens on it, with its answers
    if (read) { add({ role: "user", text: read.statement }, { role: "confirmed", done: read.confirmed }); if (read.confirmed.table) setTable(read.confirmed.table as ScarfTable); }
    const { prompt, setUp } = takeHandoff(tabStorage());
    if (setUp && setUp !== prompt) add({ role: "user", text: setUp }, { role: "said", title: "State the scarf", lines: SCARF_START });
    if (prompt) void send(prompt);
  }, [known, opened]); // eslint-disable-line react-hooks/exhaustive-deps
  const [early, setEarly] = useState(false); // sent before the page had read its conversation: it goes as soon as it has
  useEffect(() => { if (early && known && opened) { setEarly(false); void send(); } }, [early, known, opened]); // eslint-disable-line react-hooks/exhaustive-deps

  // a whole repair is read on its card where the deployment's switch is on, as the first scarf of the page alone (ADR-0254)
  const [usual, setUsual] = useState<string | null>(null); // a message the reader has no card for: it goes on as every message did before
  useEffect(() => { if (usual !== null) { setUsual(null); void send(usual, true); } }, [usual]); // eslint-disable-line react-hooks/exhaustive-deps
  const [toCard, setToCard] = useState<{ n: number; words: string } | null>(null); // typed here while the card is open
  const cardOpen = entries.findLast((e) => e.role === "reading");
  function readDone(e: Extract<Entry, { role: "reading" }>, done: RepairConfirmed, added: string[]) {
    const statement = wholeStatement(e.statement, added);
    if (done.page === "repair") { if (putRepairHandoff(tabStorage(), { statement, confirmed: done })) router.push(asChat(REPAIR_HREF)); return; }
    setEntries((list) => list.map((x) => (x.id === e.id ? { id: e.id, role: "confirmed", done } : x.id === e.user && x.role === "user" ? { ...x, text: statement } : x)));
    if (done.table) setTable(done.table as ScarfTable);
  }

  async function send(typed?: string, asBefore = false) {
    const message = typedMessage(typed ?? input);
    if (!message || doing) return;
    if (!known || !opened) { setInput(message); setEarly(true); return; }
    if (typed === undefined || typed === input) setInput("");
    if (cardOpen && !asBefore) { setToCard((was) => ({ n: (was?.n ?? 0) + 1, words: message })); return; }
    if (!asBefore && apiBaseUrl && model?.proposes && model.repair_readings === true && scarfEmpty(table) && !["ask", "confirm"].includes(entries.at(-1)?.role ?? "") && readsAsRepair(message)) {
      const user = nextId(), id = nextId();
      setEntries((list) => [...list, { id: user, role: "user", text: message }, { id, role: "reading", statement: message, user }]);
      return;
    }
    add({ role: "user", text: message });
    const last = entries.at(-1), waits = last?.role === "ask" || last?.role === "confirm" ? last : null;
    if (last?.role === "confirm" && confirmSaid(message) !== "words") { if (confirmSaid(message) === "yes") await confirm(last); else add({ ...last, again: true }); return; }
    const ends = waits ? null : takenOff(message, record);
    if (ends === "which") { add({ role: "said", title: "", lines: whichOut(record) }); return; }
    if (ends) { settle(without(record, ends), takenOffSaid(ends)); return; }
    const sent = withMessage(record, message), these = [...(waits?.sent ?? []), record.next]; // not worked until an answer takes it off, whatever becomes of it
    setRecord(sent);
    if (asksWhy(message) && !waits) {
      setDoing({ done: [], now: "Finding why" });
      const prose = await explained(apiBaseUrl, message, "scarf");
      setDoing(null);
      if (prose) { if (onlyAsks(message)) setRecord(answered(sent, [record.next])); add({ role: "said", title: "", lines: [...prose.lines, ...(prose.from ? [prose.from] : [])] }); return; }
    }
    if (!apiBaseUrl || !model?.proposes) { if (waits) setRecord(withUnworked(sent, waits.factors ?? [])); add({ role: "said", title: "Not read", lines: [NOT_NOW], wrong: true }); return; }
    const whole = last?.role === "ask" ? answeredAsk(last.ask, last.missing, picked(last.text, message)) : last?.role === "confirm" ? answeredAsk(last.ask, [], message) : message, fits = whole.length <= MAX_MESSAGE;
    await work(sent, fits ? whole : message, fits ? these : [record.next], waits?.factors ?? [], fits, !waits && message === allCount(record) ? together(record) : null, !waits && TAKES_OFF.test(message));
  }

  /** `held`: the record with the message on it as not worked, and `sent` the messages an answer takes off it. `asked`: the factors of a question before this message. Where the message completes that question (`completes`) the whole sentence is read again with them
   * in it, so they go on the record only if nothing comes back. `joined`: the one factor the offered words ask for; `takesOff`: they only take the factor off. */
  async function work(held: ScarfRecord, ask: string, sent: number[], asked: UnreadPart[], completes: boolean, joined: number | null, takesOff: boolean) {
    const start = completes ? held : withUnworked(held, asked);
    let came: UnreadPart[] | null = null;
    setDoing({ done: [], now: "Reading your message" });
    const failed = (title: string, error: unknown, otherwise: string) => add({ role: "said", title, lines: [error instanceof StudioError ? error.message : otherwise], wrong: true });
    try {
      const plan = await askScarfPlan(apiBaseUrl, ask, table);
      came = plan.unread;
      const lines = plan.steps.filter((s) => s.tool === "describe").map((s) => s.line);
      if (plan.state === "question") { add({ role: "ask", ask, text: customerText(plan.question) ?? "Which part of the scarf do you mean?", read: lines, missing: [], factors: factorsIn(came), sent }); setRecord(start); return; }
      if (plan.state !== "proposed") {
        const energy = plan.state === "refused" ? onlyAnEnergy(start, ask, came, sent) : null; // read whole, and nothing it says is a scarf's value
        setRecord(energy ?? withUnworked(start, came));
        const reasons = refusalLines(plan.reason);
        add(plan.state === "unavailable" ? { role: "said", title: "Not read", lines: [NOT_NOW], wrong: true }
          : { role: "said", title: plan.state === "capped" ? "Today's questions are used" : energy ? "Nothing changed" : "Not worked", unread: unreadLines(plan.unread.filter((p) => p.reason !== "fracture_energy")), wrong: !energy,
            lines: reasons.length ? reasons : [plan.state === "capped" ? "You can ask again after midnight UTC." : "It could not be done with what is worked here."] });
        return;
      }
      setDoing({ done: ["Read the scarf"], now: "Working it by hand" });
      await approve(start, ask, plan, sent, joined, takesOff, false);
    } catch (error) {
      setRecord(withUnworked(start, came ? came : completes ? asked : []));
      if (noPlanner(error)) add({ role: "said", title: "Not read", lines: [NOT_NOW], wrong: true });
      else failed("Not worked", error, "The answer could not be worked. Try again.");
    } finally { setDoing(null); }
  }

  /** A plan approved and answered. A new statement's comes back with its values to say yes to first, and is approved again, the same plan, with the yes (`confirmed`). */
  async function approve(start: ScarfRecord, ask: string, plan: Plan, sent: number[], joined: number | null, takesOff: boolean, confirmed: boolean) {
    const came = plan.unread, lines = plan.steps.filter((s) => s.tool === "describe").map((s) => s.line);
    const said = await approveScarfPlan(apiBaseUrl, plan.id, table, plan.base, confirmed);
    if (said.confirm) { add({ role: "confirm", ask, plan, table: said.scarf, shown: said.confirm, read: lines, factors: factorsIn(came), sent, joined, takesOff }); setRecord(start); return; }
    const compared = Object.values(said.compared);
    if (!said.report && !compared.length) { add({ role: "ask", ask, text: said.question ?? "Which values does the scarf have?", read: lines, missing: said.missing, factors: factorsIn(came), sent }); setRecord(start); return; }
    const answer = plan.steps.filter((s) => s.tool === "answer"), asks = answer.map((s) => asksOf((s.change as { asks?: unknown } | null)?.asks));
    const changed = !sameScarf(table, said.scarf);
    const was = answered(start, sent), now = afterAnswer(was, came, plan.steps, said.scarf, table, joined, takesOff), others = came.filter((p) => !factorsIn([p]).length && !now.record.left.some((l) => l.quote === p.quote)); // what the answer's first lines name is not said twice
    setRecord(now.record);
    setTable(said.scarf);
    add({ role: "answer", worked: { table: said.scarf, report: said.report, engine_version: said.engine_version }, asked: !said.report ? [] : asks.length ? asks : compared.length ? [] : ["whole"], compared, read: lines,
      before: changed && !scarfEmpty(table) ? table : null, was, note: noteOf(now.record, now.ended), left: notAnswered(others) });
  }
  /** The engineer's yes to the values shown: the plan they were shown from is worked, with nothing read again. */
  async function confirm(e: Extract<Entry, { role: "confirm" }>) {
    setDoing({ done: ["Read the scarf"], now: "Working it by hand" });
    try { await approve(record, e.ask, e.plan, e.sent ?? [], e.joined, e.takesOff, true); }
    catch (error) {
      add({ role: "said", title: "Not worked", lines: [error instanceof StudioError ? error.message : "The answer could not be worked. Try again."], wrong: true });
      if (!(error instanceof StudioError) || !error.status || error.status >= 500) { const { id: _, ...again } = e; add(again); } // nothing was approved, so the same yes can be said again
      else setRecord(withUnworked(record, e.factors ?? []));
    } finally { setDoing(null); }
  }

  /** Asked again of the answer that stands: read from it, with nothing planned or worked. */
  function askStanding(say: string, asks: ScarfAsks) {
    if (!stands || doing) return;
    const now = later(record);
    setRecord(now);
    add({ role: "user", text: say }, { role: "answer", worked: stands.worked, asked: [asks], compared: [], read: [], before: null, note: noteOf(now), left: [] });
  }
  /** The engineer's word on one thing: it is said, and the answer that stands is given again with it. */
  function settle(now: ScarfRecord, says: string) {
    setRecord(now);
    add({ role: "said", title: "", lines: [says] }, ...(stands ? [{ role: "answer", worked: stands.worked, asked: stands.asked, compared: stands.compared, read: [], before: null, note: noteOf(now), left: [] } satisfies NewEntry] : []));
  }
  function undo(e: Extract<Entry, { role: "answer" }>) {
    if (!e.before || doing) return;
    const last = entries.at(-1), now = last?.role === "ask" || last?.role === "confirm" ? withUnworked(record, last.factors ?? []) : record, back = e.was ? afterUndo(now, e.was, e.before) : { record: now, gone: [] };
    setTable(e.before);
    setRecord(back.record);
    add({ role: "said", title: "", lines: ["Undone. The scarf is as it was before that change.", ...(back.gone.length ? [`Undone with it, and not counted: ${factorsNamed(back.gone)}.`] : []), ...outSaid(back.record.factors), ...unworkedSaid(back.record.unworked, back.record.factors)] });
  }
  const fill = (say: string) => { setInput(say); composer.current?.focus(); }; // at once: Enter pressed right after sends what was filled in

  const asked = entries.filter((e) => e.role === "user").length, newestAsk = entries.findLastIndex((e) => e.role === "user");
  const newest = useNewest(asked, `${entries.length} ${doing?.now}`);
  const last = entries.at(-1), chips = last?.role === "answer" && stands === last && last.worked.report && !doing ? scarfNext(last.worked.report, last.asked) : [];
  const free = last?.role !== "ask" && last?.role !== "confirm" && !doing, all = free ? allCount(record) : null, open = free ? settles(record, table) : [];
  return (
    <div className="wing-chat" data-testid="scarf-chat" ref={talk}>
      {entries.length || doing ? (
        <div className="wing-chat-scroll" aria-live="polite" aria-relevant="additions">
          {notice ? <p className="conv-notice" role="status">{notice}</p> : null}
          {entries.map((e, k) => e.role === "user" ? <div className="chat-user" key={e.id} ref={k === newestAsk ? newest : undefined} data-entry={e.id}>{e.text}</div>
            : e.role === "kept" ? <KeptEntryView key={e.id} kept={e.kept} /> : (
              <div className="chat-assistant" key={e.id} data-entry={e.id} data-testid="scarf-chat-answer" data-kind={e.role}>
                <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
                <div>
                  {e.role === "ask" ? (
                    <div className="ac-ask" data-testid="scarf-asks"><p data-testid="plan-question">{keepUnits(e.text)}</p>{e.read.length ? <ul data-testid="plan-read">{e.read.map((line) => <li key={line}>{keepUnits(line)}</li>)}</ul> : null}</div>
                  ) : e.role === "confirm" ? (
                    <ScarfConfirm table={e.table} seen={e.shown} steps={e.plan.steps} left={notAnswered(e.plan.unread.filter((p) => !factorsIn([p]).length))} again={e.again} onYes={e === last && !doing ? () => { add({ role: "user", text: CONFIRM_YES }); void confirm(e); } : undefined} />
                  ) : e.role === "reading" ? (
                    <RepairReading apiBaseUrl={apiBaseUrl} statement={e.statement} page="scarf" said={toCard} onOpen={(done, added) => readDone(e, done, added)}
                      onElse={(statement) => { setEntries((list) => list.filter((x) => x.id !== e.id && x.id !== e.user)); setUsual(statement); }} />
                  ) : e.role === "confirmed" ? (
                    <RepairAnswers done={e.done} />
                  ) : e.role === "said" ? (
                    <>{e.title ? <h4>{e.title}</h4> : null}{e.lines.map((line) => <p key={line} className={e.wrong ? "chat-problem" : undefined}>{keepUnits(line)}</p>)}<Unread lines={e.unread ?? []} /></>
                  ) : (
                    <>
                      {e.asked.length && e.worked.report ? <ScarfAnswerCard worked={e.worked} report={e.worked.report} asked={e.asked} note={e.note} read={e.read} old={sameScarf(e.worked.table, table) ? undefined : "The scarf has changed since, so this answer is for the values it had."}
                        actions={e.before && sameScarf(e.worked.table, table) && e === answers.at(-1) ? <button type="button" onClick={() => undo(e)} disabled={!!doing} data-testid="scarf-undo">Undo this change</button> : null} /> : null}
                      {e.compared.map((c, n) => <ScarfCompareCard key={n} compared={c} worked={e.worked} beside={e.asked.length > 0} note={e.note} read={e.asked.length ? [] : e.read} old={sameScarf(e.worked.table, table) ? undefined : "The scarf has changed since, so this comparison is for the values it had."} />)}
                      <NotInAnswer lines={e.left} />
                    </>
                  )}
                </div>
              </div>
            ))}
          {doing ? <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span><div><Doing what="scarf" done={doing.done} now={doing.now} /></div></div> : null}
        </div>
      ) : opened ? (
        <div className="wing-chat-scroll ac-start" data-testid="scarf-start"><h2>State a scarf repair or joint</h2>{SCARF_START.map((line) => <p key={line}>{line}</p>)}
          {notice ? <p className="conv-notice" role="status">{notice}</p> : null}
          <div className="bolted-examples" aria-label="Examples to start from">{SCARF_EXAMPLES.map((x) => <button type="button" key={x.title} onClick={() => fill(x.say)} data-testid="scarf-example"><strong>{x.title}</strong><span>{x.say}</span></button>)}</div></div>
      ) : null}
      <div className="chat-foot">
        {open.length ? <ul className="ac-settle" aria-label="What to settle" data-testid="scarf-settle">{open.map((one) => <li key={one.key}><span>{keepUnits(one.words)}</span><div className="ac-next">
          {one.presses.map((press) => <button type="button" key={press.label} aria-label={`${press.label}: ${one.words}`} onClick={() => { add({ role: "user", text: `${press.label}: ${one.words}` }); settle(press.record, press.says); }}>{press.label}</button>)}</div></li>)}</ul> : null}
        {chips.length || all ? <div className="ac-next" data-testid="scarf-next">{all ? <button type="button" onClick={() => void send(all)} data-testid="scarf-over">{all}</button> : null}{chips.map((c) => <button type="button" key={c.asks} onClick={() => askStanding(c.say, c.asks)}>{c.say}</button>)}</div> : null}
        <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); void send(); }}>
          <textarea ref={composer} aria-label="Message the scarf repair assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
            placeholder={cardOpen ? "Say yes, or what to change" : last?.role === "ask" ? "Your answer" : last?.role === "confirm" ? "Say yes, or what is wrong" : scarfEmpty(table) ? "State the scarf" : "Ask, or say what to change"}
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
