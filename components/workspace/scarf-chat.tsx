"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowUp, MessagesSquare } from "lucide-react";
import { answeredAsk, factorOpen } from "@/lib/bolted";
import { takeHandoff } from "@/lib/handoff";
import { keepUnits } from "@/lib/number-format";
import { refusalLines } from "@/lib/plan-kinds";
import { notAnswered, unreadLines, type UnreadLine } from "@/lib/proposals";
import { allFactors, asksOf, asksWhy, factorOver, keptLeft, keptOver, keptScarf, leavesOut, leftOpen, leftOutSaid, sameScarf, scarfEmpty, scarfNext, scarfTitle, SCARF_EXAMPLES, SCARF_START, type FactorNote, type FactorOver, type LeftOut, type ScarfAsks, type ScarfCompared, type ScarfTable, type ScarfWorked } from "@/lib/scarf";
import { approveScarfPlan, askScarfPlan, assistantInfo, MAX_MESSAGE, noPlanner, StudioError, type AssistantInfo } from "@/lib/studio-api";
import { customerText } from "@/lib/studio-copy";
import { tabStorage } from "@/components/studio/project-context";
import { KeptEntryView, useConversation, useKeptTalk, type KeptWordsEntry } from "./conversation";
import { ScarfAnswerCard, ScarfCompareCard } from "./scarf-answer-card";
import { Doing, explained, NotInAnswer } from "./talk-parts";
import { useNewest } from "./use-newest";

type Entry =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "said"; title: string; lines: string[]; unread?: UnreadLine[]; wrong?: boolean }
  /** values or words asked for, with the sentence the next message completes and what it is asked for */
  | { id: number; role: "ask"; ask: string; text: string; read: string[]; missing: string[] }
  /** an answer with what it was worked with; `before` is what the conversation held until then, for Undo; `note`: what of a factor of safety it leaves out, and
   * every number left out so far (ADR-0243 amendment 6); `left`: what else of its message is not in it */
  | { id: number; role: "answer"; worked: ScarfWorked; asked: ScarfAsks[]; compared: ScarfCompared[]; read: string[]; before: ScarfTable | null; note?: FactorNote; left: UnreadLine[] }
  | KeptWordsEntry;
type NewEntry = Entry extends infer E ? E extends { id: number } ? Omit<E, "id"> : never : never;

const NOT_NOW = "Sentences can't be read here right now, so nothing was worked. Try again later.";

/** The two answers to which factor of safety is meant, as they are sent: all of them as one factor, read like any message, or the last alone. */
const bothCount = (over: FactorOver) => `Use a factor of safety of ${allFactors(over)}`, onlyLast = (over: FactorOver) => `Only ${over.said} counts`;

/** The flush scarf's conversation (ADR-0243 amendment 3), on the bolted joint's pattern (ADR-0236): each message is planned by the API with the scarf the
 * conversation holds, and worked at once: asking is the approval. A value that is missing is asked for, and the answer to that goes with the sentence it completes. */
export function ScarfChat({ apiBaseUrl, onTitle }: { apiBaseUrl: string; onTitle: (title: string) => void }) {
  const { opened, notice, keepValues } = useConversation();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [table, setTable] = useState<ScarfTable>({});
  const [input, setInput] = useState("");
  const [model, setModel] = useState<AssistantInfo | null>(null);
  const [known, setKnown] = useState(!apiBaseUrl); // whether a model reads here has been asked
  const [doing, setDoing] = useState<{ done: string[]; now: string } | null>(null);
  const next = useRef(1);
  const composer = useRef<HTMLTextAreaElement>(null);
  const nextId = () => { next.current += 1; return next.current; };
  const add = useCallback((...made: NewEntry[]) => setEntries((list) => [...list, ...made.map((e) => ({ ...e, id: nextId() }) as Entry)]), []);
  const talk = useKeptTalk<Entry>("scarf", entries, setEntries, { nextId, restore: (e) => (["user", "said", "ask", "answer"].includes(e.role) ? e : null) });

  const read = useRef(false), wasOpen = useRef(false), wasLeft = useRef<LeftOut[]>([]), wasOver = useRef<FactorOver | undefined>(undefined); // whether the conversation read back left out what may be a factor of safety, and the numbers it left out
  useEffect(() => {
    if (!opened || read.current) return;
    read.current = true;
    setTable(keptScarf(opened.values));
    wasOpen.current = (opened.values as { uncounted?: unknown } | null)?.uncounted === true;
    wasLeft.current = keptLeft(opened.values);
    wasOver.current = keptOver(opened.values);
  }, [opened]);

  useEffect(() => {
    if (!apiBaseUrl) return;
    let current = true;
    void assistantInfo(apiBaseUrl).then((info) => { if (current) { setModel(info); setKnown(true); } });
    return () => { current = false; };
  }, [apiBaseUrl]);

  const answers = entries.filter((e): e is Extract<Entry, { role: "answer" }> => e.role === "answer");
  const stands = answers.findLast((e) => sameScarf(e.worked.table, table)); // the last answer for the joint as it is
  const open = stands ? !!stands.note?.uncounted : wasOpen.current, left = stands ? stands.note?.left ?? [] : wasLeft.current, leftKept = JSON.stringify(left);
  const over = stands ? stands.note?.over : wasOver.current, openOver = over && !over.both ? over : undefined, overKept = openOver ? JSON.stringify(openOver) : "";
  const title = stands ? scarfTitle(stands.worked.table, stands.worked.report) : "";
  useEffect(() => { onTitle(title || "Scarf repair"); }, [title, onTitle]);
  // kept from the first message on, an empty scarf too: until one is worked the conversation is named by its first words
  const begun = entries.some((e) => e.role === "user");
  useEffect(() => { if (opened && read.current && begun) keepValues({ scarf: table, ...(open ? { uncounted: true } : {}), ...(leftKept === "[]" ? {} : { left: JSON.parse(leftKept) as LeftOut[] }), ...(overKept ? { over: JSON.parse(overKept) as FactorOver } : {}) }, title); }, [opened, begun, table, open, leftKept, overKept, title, keepValues]);

  // a sentence carried from the start is sent once, as typed here; words that only asked for a scarf head the talk
  const carried = useRef(false);
  useEffect(() => {
    if (carried.current || !known || !opened) return;
    carried.current = true;
    const { prompt, setUp } = takeHandoff(tabStorage());
    if (setUp && setUp !== prompt) add({ role: "user", text: setUp }, { role: "said", title: "State the scarf", lines: SCARF_START });
    if (prompt) void send(prompt);
  }, [known, opened]); // eslint-disable-line react-hooks/exhaustive-deps
  const [early, setEarly] = useState(false); // sent before the page had read its conversation: it goes as soon as it has
  useEffect(() => { if (early && known && opened) { setEarly(false); void send(); } }, [early, known, opened]); // eslint-disable-line react-hooks/exhaustive-deps

  async function send(typed?: string) {
    const message = (typed ?? input).trim();
    if (!message || doing) return;
    if (!known || !opened) { setInput(message); setEarly(true); return; }
    if (typed === undefined || typed === input) setInput("");
    add({ role: "user", text: message });
    const last = entries.at(-1);
    const ends = last?.role === "ask" ? null : leavesOut(message, left);
    if (ends) { leaveOut(ends); return; }
    if (openOver && message === onlyLast(openOver)) { keepLast(openOver); return; }
    if (asksWhy(message) && last?.role !== "ask") {
      setDoing({ done: [], now: "Finding why" });
      const prose = await explained(apiBaseUrl, message, "scarf");
      setDoing(null);
      if (prose) { add({ role: "said", title: "", lines: [...prose.lines, ...(prose.from ? [prose.from] : [])] }); return; }
    }
    if (!apiBaseUrl || !model?.proposes) { add({ role: "said", title: "Not read", lines: [NOT_NOW], wrong: true }); return; }
    const whole = last?.role === "ask" ? answeredAsk(last.ask, last.missing, message) : message;
    await work(whole.length > MAX_MESSAGE ? message : whole);
  }

  async function work(ask: string) {
    setDoing({ done: [], now: "Reading your message" });
    const failed = (title: string, error: unknown, otherwise: string) => add({ role: "said", title, lines: [error instanceof StudioError ? error.message : otherwise], wrong: true });
    try {
      const plan = await askScarfPlan(apiBaseUrl, ask, table);
      const lines = plan.steps.filter((s) => s.tool === "describe").map((s) => s.line);
      if (plan.state === "question") { add({ role: "ask", ask, text: customerText(plan.question) ?? "Which part of the scarf do you mean?", read: lines, missing: [] }); return; }
      if (plan.state !== "proposed") {
        const reasons = refusalLines(plan.reason);
        add(plan.state === "unavailable" ? { role: "said", title: "Not read", lines: [NOT_NOW], wrong: true }
          : { role: "said", title: plan.state === "capped" ? "Today's questions are used" : "Not worked", unread: unreadLines(plan.unread), wrong: true,
            lines: reasons.length ? reasons : [plan.state === "capped" ? "You can ask again after midnight UTC." : "It could not be done with what is worked here."] });
        return;
      }
      setDoing({ done: ["Read the scarf"], now: "Working it by hand" });
      const said = await approveScarfPlan(apiBaseUrl, plan.id, table, plan.base);
      const compared = Object.values(said.compared);
      if (!said.report && !compared.length) { add({ role: "ask", ask, text: said.question ?? "Which values does the scarf have?", read: lines, missing: said.missing }); return; }
      const answer = plan.steps.filter((s) => s.tool === "answer"), asked = answer.map((s) => asksOf((s.change as { asks?: unknown } | null)?.asks));
      const changed = !sameScarf(table, said.scarf);
      const factor = (of: ScarfTable) => (of.safety as { factor?: number } | undefined)?.factor, held = factor(table), whole = plan.steps.some((s) => s.tool === "describe" && (s.change as { whole?: unknown } | null)?.whole === true);
      const unread = plan.unread.filter((p) => p.reason !== "factor_again"); // said in the answer's own words
      const out = factorOpen(unread, plan.steps, open ? "factor" : false, held), note: FactorNote = { ...(out === "factor" || out === "both" ? { uncounted: true } : {}), ...(whole && held && !factor(said.scarf) ? { went: held } : {}) };
      const stay = leftOpen(unread, plan.steps, left, said.scarf), given = factorOver(plan.unread, plan.steps, openOver);
      if (given) note.over = given;
      if (stay.length) note.left = stay;
      setTable(said.scarf);
      add({ role: "answer", worked: { table: said.scarf, report: said.report, engine_version: said.engine_version }, asked: !said.report ? [] : asked.length ? asked : compared.length ? [] : ["whole"], compared, read: lines,
        before: changed && !scarfEmpty(table) ? table : null, note, left: notAnswered(unread.filter((p) => !stay.some((l) => l.quote === p.quote))) }); // what the answer's first line names is not said twice
    } catch (error) {
      if (noPlanner(error)) add({ role: "said", title: "Not read", lines: [NOT_NOW], wrong: true });
      else failed("Not worked", error, "The answer could not be worked. Try again.");
    } finally { setDoing(null); }
  }

  /** Asked again of the answer that stands: read from it, with nothing planned or worked. */
  const askStanding = (say: string, asks: ScarfAsks) => { if (stands && !doing) add({ role: "user", text: say }, { role: "answer", worked: stands.worked, asked: [asks], compared: [], read: [], before: null, note: stands.note, left: [] }); };
  /** The engineer's word that a number is not to be in the values: it is said, and the answer that stands is given again without it. */
  function leaveOut(these: LeftOut[]) {
    const line: NewEntry = { role: "said", title: "", lines: [leftOutSaid(these)] }, stay = left.filter((p) => !these.includes(p));
    if (!stands) { wasLeft.current = stay; add(line); return; }
    const { left: _, ...note } = stands.note ?? {};
    add(line, { role: "answer", worked: stands.worked, asked: stands.asked, compared: stands.compared, read: [], before: null, note: stay.length ? { ...note, left: stay } : note, left: [] });
  }
  /** The engineer's word that the last factor of safety alone is meant: nothing is worked anew, and the answer is given again without the question. */
  function keepLast(of: FactorOver) {
    const line: NewEntry = { role: "said", title: "", lines: [`Only the factor of safety of ${of.said} counts, as you said.`] };
    if (!stands) { wasOver.current = undefined; add(line); return; }
    const { over: _, ...note } = stands.note ?? {};
    add(line, { role: "answer", worked: stands.worked, asked: stands.asked, compared: stands.compared, read: [], before: null, note, left: [] });
  }
  function undo(e: Extract<Entry, { role: "answer" }>) {
    if (!e.before) return;
    setTable(e.before);
    add({ role: "said", title: "", lines: ["Undone. The scarf is as it was before that change."] });
  }
  const fill = (say: string) => { setInput(say); composer.current?.focus(); }; // at once: Enter pressed right after sends what was filled in

  const asked = entries.filter((e) => e.role === "user").length, newestAsk = entries.findLastIndex((e) => e.role === "user");
  const newest = useNewest(asked, `${entries.length} ${doing?.now}`);
  const last = entries.at(-1), chips = last?.role === "answer" && stands === last && last.worked.report && !doing ? scarfNext(last.worked.report, last.asked) : [];
  const leaves = left.length > 0 && last?.role !== "ask" && !doing, asksOver = openOver && last?.role !== "ask" && !doing ? [bothCount(openOver), onlyLast(openOver)] : [];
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
                  ) : e.role === "said" ? (
                    <>{e.title ? <h4>{e.title}</h4> : null}{e.lines.map((line) => <p key={line} className={e.wrong ? "chat-problem" : undefined}>{keepUnits(line)}</p>)}<Unread lines={e.unread ?? []} /></>
                  ) : (
                    <>
                      {e.asked.length && e.worked.report ? <ScarfAnswerCard worked={e.worked} report={e.worked.report} asked={e.asked} note={e.note} read={e.read} old={sameScarf(e.worked.table, table) ? undefined : "The scarf has changed since, so this answer is for the values it had."}
                        actions={e.before && sameScarf(e.worked.table, table) && e === answers.at(-1) ? <button type="button" onClick={() => undo(e)} data-testid="scarf-undo">Undo this change</button> : null} /> : null}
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
        {chips.length || leaves || asksOver.length ? <div className="ac-next" data-testid="scarf-next">{asksOver.map((words) => <button type="button" key={words} onClick={() => void send(words)} data-testid="scarf-over">{words}</button>)}{chips.map((c) => <button type="button" key={c.asks} onClick={() => askStanding(c.say, c.asks)}>{c.say}</button>)}
          {leaves ? <button type="button" onClick={() => void send("Leave it out")} data-testid="scarf-leave-out">Leave it out</button> : null}</div> : null}
        <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); void send(); }}>
          <textarea ref={composer} aria-label="Message the scarf repair assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
            placeholder={last?.role === "ask" ? "Your answer" : scarfEmpty(table) ? "State the scarf" : "Ask, or say what to change"}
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
