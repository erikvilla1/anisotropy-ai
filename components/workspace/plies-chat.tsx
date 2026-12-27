"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowUp, MessagesSquare } from "lucide-react";
import { answeredAsk } from "@/lib/bolted";
import { takeHandoff } from "@/lib/handoff";
import { keepUnits } from "@/lib/number-format";
import { refusalLines } from "@/lib/plan-kinds";
import { notAnswered, unreadLines, type UnreadLine } from "@/lib/proposals";
import { factorLeft, askedOf, asksWhy, keptPlies, samePlies, pliesEmpty, pliesNext, pliesTitle, PLIES_EXAMPLES, PLIES_START, type PliesAsked, type PliesAsks, type PliesCompared, type PliesTable, type PliesWorked } from "@/lib/plies";
import { approvePliesPlan, askPliesPlan, assistantInfo, MAX_MESSAGE, noPlanner, StudioError, type AssistantInfo } from "@/lib/studio-api";
import { customerText } from "@/lib/studio-copy";
import { tabStorage } from "@/components/studio/project-context";
import { KeptEntryView, useConversation, useKeptTalk, type KeptWordsEntry } from "./conversation";
import { PliesAnswerCard, PliesCompareCard } from "./plies-answer-card";
import { Doing, explained, NotInAnswer } from "./talk-parts";
import { useNewest } from "./use-newest";

type Entry =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "said"; title: string; lines: string[]; unread?: UnreadLine[]; wrong?: boolean }
  /** values or words asked for, with the sentence the next message completes and what it is asked for */
  | { id: number; role: "ask"; ask: string; text: string; read: string[]; missing: string[] }
  /** an answer with what it was worked with; `before` is what the conversation held until then, for Undo */
  | { id: number; role: "answer"; worked: PliesWorked; asked: PliesAsked[]; /** a factor of safety was named and is not counted */ uncounted?: boolean; compared: PliesCompared[]; read: string[]; before: PliesTable | null; left: UnreadLine[] }
  | KeptWordsEntry;
type NewEntry = Entry extends infer E ? E extends { id: number } ? Omit<E, "id"> : never : never;

const NOT_NOW = "Sentences can't be read here right now, so nothing was worked. Try again later.";

/** The conversation of a laminate worked by hand (ADR-0247), on the bolted joint's pattern (ADR-0236): each message is planned by the API with the laminate the
 * conversation holds, and worked at once: asking is the approval. A value that is missing is asked for, and the answer to that goes with the sentence it completes. */
export function PliesChat({ apiBaseUrl, onTitle }: { apiBaseUrl: string; onTitle: (title: string) => void }) {
  const { opened, notice, keepValues } = useConversation();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [table, setTable] = useState<PliesTable>({});
  const [input, setInput] = useState("");
  const [model, setModel] = useState<AssistantInfo | null>(null);
  const [known, setKnown] = useState(!apiBaseUrl); // whether a model reads here has been asked
  const [doing, setDoing] = useState<{ done: string[]; now: string } | null>(null);
  const next = useRef(1);
  const composer = useRef<HTMLTextAreaElement>(null);
  const nextId = () => { next.current += 1; return next.current; };
  const add = useCallback((...made: NewEntry[]) => setEntries((list) => [...list, ...made.map((e) => ({ ...e, id: nextId() }) as Entry)]), []);
  const talk = useKeptTalk<Entry>("plies", entries, setEntries, { nextId, restore: (e) => (["user", "said", "ask", "answer"].includes(e.role) ? e : null) });

  const read = useRef(false), wasOpen = useRef(false); // whether the conversation read back left a factor of safety out
  useEffect(() => {
    if (!opened || read.current) return;
    read.current = true;
    setTable(keptPlies(opened.values));
    wasOpen.current = (opened.values as { uncounted?: unknown } | null)?.uncounted === true;
  }, [opened]);

  useEffect(() => {
    if (!apiBaseUrl) return;
    let current = true;
    void assistantInfo(apiBaseUrl).then((info) => { if (current) { setModel(info); setKnown(true); } });
    return () => { current = false; };
  }, [apiBaseUrl]);

  const answers = entries.filter((e): e is Extract<Entry, { role: "answer" }> => e.role === "answer");
  const stands = answers.findLast((e) => samePlies(e.worked.table, table)); // the last answer for the laminate as it is
  const open = stands ? stands.uncounted === true : wasOpen.current;
  const title = stands ? pliesTitle(stands.worked.table) : "";
  useEffect(() => { onTitle(title || "Laminate by hand"); }, [title, onTitle]);
  // kept from the first message on, an empty laminate too: until one is worked the conversation is named by its first words
  const begun = entries.some((e) => e.role === "user");
  useEffect(() => { if (opened && read.current && begun) keepValues(open ? { laminate: table, uncounted: true } : { laminate: table }, title); }, [opened, begun, table, open, title, keepValues]);

  // a sentence carried from the start is sent once, as typed here; words that only asked for a laminate head the talk
  const carried = useRef(false);
  useEffect(() => {
    if (carried.current || !known || !opened) return;
    carried.current = true;
    const { prompt, setUp } = takeHandoff(tabStorage());
    if (setUp && setUp !== prompt) add({ role: "user", text: setUp }, { role: "said", title: "State the laminate", lines: PLIES_START });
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
    if (asksWhy(message) && last?.role !== "ask") {
      setDoing({ done: [], now: "Finding why" });
      const prose = await explained(apiBaseUrl, message);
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
      const plan = await askPliesPlan(apiBaseUrl, ask, table);
      const lines = plan.steps.filter((s) => s.tool === "describe").map((s) => s.line);
      if (plan.state === "question") { add({ role: "ask", ask, text: customerText(plan.question) ?? "Which part of the laminate do you mean?", read: lines, missing: [] }); return; }
      if (plan.state !== "proposed") {
        const reasons = refusalLines(plan.reason);
        add(plan.state === "unavailable" ? { role: "said", title: "Not read", lines: [NOT_NOW], wrong: true }
          : { role: "said", title: plan.state === "capped" ? "Today's questions are used" : "Not worked", unread: unreadLines(plan.unread), wrong: true,
            lines: reasons.length ? reasons : [plan.state === "capped" ? "You can ask again after midnight UTC." : "It could not be done with what is worked here."] });
        return;
      }
      setDoing({ done: ["Read the laminate"], now: "Working it by hand" });
      const said = await approvePliesPlan(apiBaseUrl, plan.id, table, plan.base);
      const compared = Object.values(said.compared);
      if (!said.report && !compared.length) { add({ role: "ask", ask, text: said.question ?? "Which values does the laminate have?", read: lines, missing: said.missing }); return; }
      const answer = plan.steps.filter((s) => s.tool === "answer"), asked = answer.map((s) => askedOf(s.change));
      const changed = !samePlies(table, said.laminate);
      const anew = plan.steps.some((s) => s.tool === "describe" && (s.change as { whole?: unknown } | null)?.whole === true), uncounted = factorLeft(plan.unread, said.laminate, anew, open);
      setTable(said.laminate);
      add({ role: "answer", worked: { table: said.laminate, report: said.report, engine_version: said.engine_version }, asked: !said.report ? [] : asked.length ? asked : compared.length ? [] : [{ asks: "whole", angles: [] }], uncounted, compared, read: lines,
        before: changed && !pliesEmpty(table) ? table : null, left: notAnswered(plan.unread) });
    } catch (error) {
      if (noPlanner(error)) add({ role: "said", title: "Not read", lines: [NOT_NOW], wrong: true });
      else failed("Not worked", error, "The answer could not be worked. Try again.");
    } finally { setDoing(null); }
  }

  /** Asked again of the answer that stands: read from it, with nothing planned or worked. */
  const askStanding = (say: string, asks: PliesAsks) => { if (stands && !doing) add({ role: "user", text: say }, { role: "answer", worked: stands.worked, asked: [{ asks, angles: [] }], uncounted: stands.uncounted, compared: [], read: [], before: null, left: [] }); };
  function undo(e: Extract<Entry, { role: "answer" }>) {
    if (!e.before) return;
    setTable(e.before);
    add({ role: "said", title: "", lines: ["Undone. The laminate is as it was before that change."] });
  }
  const fill = (say: string) => { setInput(say); composer.current?.focus(); }; // at once: Enter pressed right after sends what was filled in

  const asked = entries.filter((e) => e.role === "user").length, newestAsk = entries.findLastIndex((e) => e.role === "user");
  const newest = useNewest(asked, `${entries.length} ${doing?.now}`);
  const last = entries.at(-1), chips = last?.role === "answer" && stands === last && last.worked.report && !doing ? pliesNext(last.worked.report, last.asked.map((a) => a.asks)) : [];
  return (
    <div className="wing-chat" data-testid="plies-chat" ref={talk}>
      {entries.length || doing ? (
        <div className="wing-chat-scroll" aria-live="polite" aria-relevant="additions">
          {notice ? <p className="conv-notice" role="status">{notice}</p> : null}
          {entries.map((e, k) => e.role === "user" ? <div className="chat-user" key={e.id} ref={k === newestAsk ? newest : undefined} data-entry={e.id}>{e.text}</div>
            : e.role === "kept" ? <KeptEntryView key={e.id} kept={e.kept} /> : (
              <div className="chat-assistant" key={e.id} data-entry={e.id} data-testid="plies-chat-answer" data-kind={e.role}>
                <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
                <div>
                  {e.role === "ask" ? (
                    <div className="ac-ask" data-testid="plies-asks"><p data-testid="plan-question">{keepUnits(e.text)}</p>{e.read.length ? <ul data-testid="plan-read">{e.read.map((line) => <li key={line}>{keepUnits(line)}</li>)}</ul> : null}</div>
                  ) : e.role === "said" ? (
                    <>{e.title ? <h4>{e.title}</h4> : null}{e.lines.map((line) => <p key={line} className={e.wrong ? "chat-problem" : undefined}>{keepUnits(line)}</p>)}<Unread lines={e.unread ?? []} /></>
                  ) : (
                    <>
                      {e.asked.length && e.worked.report ? <PliesAnswerCard worked={e.worked} report={e.worked.report} asked={e.asked} uncounted={e.uncounted} read={e.read} old={samePlies(e.worked.table, table) ? undefined : "The laminate has changed since, so this answer is for the values it had."}
                        actions={e.before && samePlies(e.worked.table, table) && e === answers.at(-1) ? <button type="button" onClick={() => undo(e)} data-testid="plies-undo">Undo this change</button> : null} /> : null}
                      {e.compared.map((c, n) => <PliesCompareCard key={n} compared={c} worked={e.worked} read={e.asked.length ? [] : e.read} old={samePlies(e.worked.table, table) ? undefined : "The laminate has changed since, so this comparison is for the values it had."} />)}
                      <NotInAnswer lines={e.left} />
                    </>
                  )}
                </div>
              </div>
            ))}
          {doing ? <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span><div><Doing what="laminate" done={doing.done} now={doing.now} /></div></div> : null}
        </div>
      ) : opened ? (
        <div className="wing-chat-scroll ac-start" data-testid="plies-start"><h2>State a laminate</h2>{PLIES_START.map((line) => <p key={line}>{line}</p>)}
          {notice ? <p className="conv-notice" role="status">{notice}</p> : null}
          <div className="bolted-examples" aria-label="Examples to start from">{PLIES_EXAMPLES.map((x) => <button type="button" key={x.title} onClick={() => fill(x.say)} data-testid="plies-example"><strong>{x.title}</strong><span>{x.say}</span></button>)}</div></div>
      ) : null}
      <div className="chat-foot">
        {chips.length ? <div className="ac-next" data-testid="plies-next">{chips.map((c) => <button type="button" key={c.asks} onClick={() => askStanding(c.say, c.asks)}>{c.say}</button>)}</div> : null}
        <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); void send(); }}>
          <textarea ref={composer} aria-label="Message the laminate assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
            placeholder={last?.role === "ask" ? "Your answer" : pliesEmpty(table) ? "State the laminate" : "Ask, or say what to change"}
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
