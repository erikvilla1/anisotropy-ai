"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { ArrowUp, Check, MessagesSquare, X } from "lucide-react";
import { changeFails, FAILS_NEXT, shownHeading } from "@/lib/cad-change";
import { wingApplicable, wingJudgedWords, type WingShapePreview } from "@/lib/cad-wing";
import { routeWingCadAsk, wingCadAnswer, wingCadExamples, type WingCadSaid } from "@/lib/cad-wing-chat";
import { takeDraft, type Draft } from "@/lib/draft";
import { KeptEntryView, useKeptTalk, type KeptWordsEntry } from "./conversation";
import { putHandoff, takeHandoff } from "@/lib/handoff";
import { typedMessage } from "@/lib/message-text";
import { readWingAsk } from "@/lib/wing-chat";
import { besidesFea, saysMore } from "@/lib/work-intent";
import { WING_HREF } from "@/lib/workspaces";
import { MAX_MESSAGE } from "@/lib/studio-api";
import { tabStorage } from "@/components/studio/project-context";
import { goTo } from "./go-to";
import { useWingCad } from "./cad-wing-context";
import { DraftLines, DraftNext, toFea, useDraft } from "./draft-card";
import { useEarlyWords } from "@/components/use-early-words";

type Entry = { id: number; role: "user"; text: string } | { id: number; role: "assistant"; title?: string; body: ReactNode; testid?: string } | KeptWordsEntry;

/** What the wing's FEA chat reads by its own patterns: a question or a change it answers, so it is worth carrying there. */
const wingReads = (text: string): boolean => readWingAsk(text).route !== "wing-unread";

function firstSentence(words: string): [string, string] {
  const split = /^(.+?)\.\s+(.+)$/.exec(words);
  return split ? [split[1], split[2]] : [words.replace(/\.$/, ""), ""];
}

function Said({ said }: { said: WingCadSaid }) {
  return <>{said.lines.length ? <ul className="chat-lines">{said.lines.map((l) => <li key={l}>{l}</li>)}</ul> : null}</>;
}

/** The wing's CAD assistant (ADR-0156): it reads short sentences about the wing's shape into typed shape changes (`lib/cad-wing-chat.ts`),
 * shows them over the wing, and applies them on "apply" or a tap, as the change's card does. It answers what the sizes are, where the
 * ribs are, what the hand calculation says and whether the wing can be made; it refuses what the template has not got, and opens the
 * wing in FEA when asked. No model reads a message here yet. */
export function WingCadChat() {
  const router = useRouter();
  const cad = useWingCad();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const askBox = useRef<HTMLTextAreaElement>(null);
  useEarlyWords(askBox, setInput);
  const nextId = useRef(1);
  const latest = useRef(cad);
  latest.current = cad;
  const add = (entry: Omit<Extract<Entry, { role: "assistant" }>, "id"> | Omit<Extract<Entry, { role: "user" }>, "id">) =>
    setEntries((list) => [...list, { ...entry, id: nextId.current++ } as Entry]);
  const talk = useKeptTalk<Entry>("cad-wing", entries, setEntries, { nextId: () => nextId.current++, restore: (e) => (e.role === "user" ? e : null), words: (e) => e.role !== "user",
    skip: (e) => e.role === "assistant" && e.testid === "cad-hello" });
  const reply = (title: string, body: ReactNode = null, testid = "cad-reply") => add({ role: "assistant", title, body, testid });

  function applyNow() {
    const done = latest.current.apply();
    reply(done.tone === "done" ? "Applied" : "Not applied", <p>{done.words}</p>);
  }

  // a first draft from the start box (ADR-0163), on the wing project the section opened, the example: its changes shown over the wing
  // once it is read; applied, the wing goes on to FEA with the draft's words
  const fea = (draft: Draft) => toFea(draft, WING_HREF, router.push);
  const beginDraft = useDraft(cad, true, {
    shown: (preview) => reply(shownHeading("wing", changeFails(preview.judged)), changeBody(preview), "cad-reply-change"),
    refused: (reasons) => reply("The draft can't be made on this wing", <ul className="chat-lines">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>, "cad-reply-refused"),
    problem: (words) => { const [heading, rest] = firstSentence(words); reply(heading, rest ? <p>{rest}</p> : null, "cad-reply-problem"); },
    asIs: (draft) => reply("The template as it is", <DraftNext draft={draft} onGo={() => fea(draft)} />, "cad-draft-next"),
    applied: fea,
  });

  function changeBody(preview: WingShapePreview): ReactNode {
    return (
      <>
        <ul className="chat-lines" data-testid="cad-reply-lines">{preview.done.map((l) => <li key={l}>{l}</li>)}</ul>
        <p>{wingJudgedWords(preview.judged)}</p>
        {changeFails(preview.judged) ? <p>{FAILS_NEXT}</p> : null}
        {wingApplicable(preview) ? <ChangeChips preview={preview} onApply={applyNow} />
          : changeFails(preview.judged) ? <ChangeChips preview={preview} onApply={applyNow} apply={false} /> : null}
      </>
    );
  }

  // a message that needs the wing, sent while it is being read, is answered once the reading ends: a message is never left unanswered
  const waiting = useRef<string | null>(null);
  useEffect(() => {
    if (cad.reading || waiting.current === null) return;
    const text = waiting.current;
    waiting.current = null;
    void answer(text);
  }, [cad.reading, cad.shape, cad.problem]); // eslint-disable-line react-hooks/exhaustive-deps

  async function send(value = input) {
    const text = typedMessage(value);
    if (!text) return;
    setInput("");
    add({ role: "user", text });
    await answer(text);
  }

  async function answer(text: string) {
    const { shape, pending } = latest.current;
    const ask = routeWingCadAsk(text, shape, { pending: pending.length > 0 });
    if (ask.route === "wing-cad-unread" && !shape) {
      const { reading, problem } = latest.current;
      if (reading) { waiting.current = text; return; }
      if (problem !== null) { const [heading, rest] = firstSentence(problem); reply(heading, rest ? <p>{rest}</p> : null, "cad-reply-problem"); return; }
    }
    switch (ask.route) {
      case "wing-cad-apply": applyNow(); return;
      case "wing-cad-ignore": { latest.current.discard(); const said = wingCadAnswer(ask, shape); reply(said.heading, <p>{said.lines.join(" ")}</p>, "cad-reply-action"); return; }
      case "wing-cad-section":
        if (ask.target === "fea") { // the same wing, given its plies and loads there; what a message asks besides is carried to its assistant
          const rest = besidesFea(text); // "send it to FEA and check its margins" carries "check its margins", which has no number to tell it by
          if (saysMore(rest, wingReads)) putHandoff(tabStorage(), { prompt: rest });
          router.push(WING_HREF);
          return;
        }
        goTo(ask.target === "cad" ? "cad" : "laminate", { prompt: text }, router.push);
        return;
      case "wing-cad-change": {
        const out = await latest.current.stage(ask.changes, "assistant", text);
        if (out.ok) reply(shownHeading("wing", changeFails(out.preview.judged)), changeBody(out.preview), "cad-reply-change");
        else reply("That change can't be made", <ul className="chat-lines">{out.reasons.map((r) => <li key={r}>{r}</li>)}</ul>, "cad-reply-refused");
        return;
      }
      default: {
        const said = wingCadAnswer(ask, shape);
        reply(said.heading, <Said said={said} />, `cad-reply-${said.kind}`);
      }
    }
  }

  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const draft = takeDraft(tabStorage(), "wing");
    if (draft) {
      add({ role: "user", text: draft.ask });
      reply("A first draft", <DraftLines draft={draft} />, "cad-draft");
      beginDraft(draft);
      return;
    }
    reply("Change the wing by asking", <ul className="chat-lines">{wingCadExamples(null).map((l) => <li key={l}>{l}</li>)}</ul>, "cad-hello");
    const carried = takeHandoff(tabStorage());
    if (carried.prompt) void send(carried.prompt);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <section className="chat-pane" aria-label="CAD assistant" data-testid="cad-chat" ref={talk}>
      <div className="chat-pane-top"><span><span className="status-dot" /> CAD assistant</span></div>
      <div className="chat-scroll" aria-live="polite" aria-relevant="additions">
        {entries.map((e) => e.role === "kept" ? <KeptEntryView key={e.id} kept={e.kept} /> : e.role === "user" ? <div className="chat-user" key={e.id} data-entry={e.id}>{e.text}</div> : (
          <div className="chat-assistant" key={e.id} data-entry={e.id} data-testid={e.testid}>
            <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
            <div>{e.title ? <h4>{e.title}</h4> : null}{e.body}</div>
          </div>
        ))}
      </div>
      <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); void send(); }}>
        <textarea ref={askBox} aria-label="Message the CAD assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
          placeholder="Change the wing, e.g. “move the front spar to 22 %”"
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send(); } }} />
        <div className="composer-footer">
          <span className="chat-note">Enter to send</span>
          <button className="send-button" type="submit" disabled={!input.trim() || cad.busy} aria-label="Send message"><ArrowUp size={18} /></button>
        </div>
      </form>
    </section>
  );
}

/** Apply and Ignore under a change the assistant showed, while that change is still the one shown. */
function ChangeChips({ preview, onApply, apply = true }: { preview: WingShapePreview; onApply(): void; apply?: boolean }) {
  const { preview: shown, discard, busy } = useWingCad();
  if (shown !== preview) return null;
  return (
    <div className="chat-chips">
      {apply ? <button type="button" data-testid="cad-chat-apply" disabled={busy} onClick={onApply}><Check size={14} aria-hidden="true" /> Apply</button> : null}
      <button type="button" data-testid="cad-chat-ignore" disabled={busy} onClick={discard}><X size={14} aria-hidden="true" /> Ignore</button>
    </div>
  );
}
