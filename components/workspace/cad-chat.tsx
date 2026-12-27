"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { ArrowUp, Check, MessagesSquare, X } from "lucide-react";
import { changeFails, FAILS_NEXT, shownHeading } from "@/lib/cad-change";
import { cadAnswer, cadExamples, routeCadAsk, type CadSaid } from "@/lib/cad-chat";
import { applicable, judgedWords, type ShapePreview } from "@/lib/cad-shape";
import { takeDraft, type Draft } from "@/lib/draft";
import { KeptEntryView, useKeptTalk, type KeptWordsEntry } from "./conversation";
import { putHandoff, takeHandoff } from "@/lib/handoff";
import { applyMessage } from "@/lib/studio-chat";
import { blankForm, PLATE_TEST } from "@/lib/studio-form";
import { carriedTo, besidesFea, saysMore } from "@/lib/work-intent";
import { BOLTED_HREF, JOINT_CAD_HREF, PLIES_HREF, REPAIR_CAD_HREF, SCARF_HREF, WING_CAD_HREF, workspace } from "@/lib/workspaces";
import { MAX_MESSAGE } from "@/lib/studio-api";
import { inThisView } from "@/lib/work-view";
import { tabStorage, useProject } from "@/components/studio/project-context";
import { goTo } from "./go-to";
import { useCad } from "./cad-context";
import { DraftLines, DraftNext, toFea, useDraft } from "./draft-card";
import { useEarlyWords } from "@/components/use-early-words";

/** A message that asks FEA to run or solve: carried there, where its assistant runs a setup that is ready, or checks it. */
const RUN = /\b(run|solve)\b/i;
/** What the coupon's FEA chat reads as rows of its setup (a material, a layup, a load), as the start screen judges it. */
const couponReads = (text: string): boolean => applyMessage({ ...blankForm(), date: "" }, text).understood.length > 0;

type Entry = { id: number; role: "user"; text: string } | { id: number; role: "assistant"; title?: string; body: ReactNode; testid?: string } | KeptWordsEntry;

/** Why the part could not be read, as an answer: its first sentence the heading, the rest under it. */
function firstSentence(words: string): [string, string] {
  const split = /^(.+?)\.\s+(.+)$/.exec(words);
  return split ? [split[1], split[2]] : [words.replace(/\.$/, ""), ""];
}

function Said({ said }: { said: CadSaid }) {
  return <>{said.lines.length ? <ul className="chat-lines">{said.lines.map((l) => <li key={l}>{l}</li>)}</ul> : null}</>;
}

/** The CAD assistant (ADR-0149): it reads short sentences about the part's sizes and features into typed shape changes (`lib/cad-chat.ts`),
 * shows them over the part, and applies them on "apply" or a tap, as the change's card does. It answers what the sizes are and whether
 * the part can be made, refuses what the template has not got, and opens FEA or Laminate when asked. No model reads a message here yet. */
export function CadChat() {
  const router = useRouter();
  const { project, plates } = useProject();
  const cad = useCad();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const askBox = useRef<HTMLTextAreaElement>(null);
  useEarlyWords(askBox, setInput);
  const nextId = useRef(1);
  const latest = useRef(cad);
  latest.current = cad;
  const add = (entry: Omit<Extract<Entry, { role: "assistant" }>, "id"> | Omit<Extract<Entry, { role: "user" }>, "id">) =>
    setEntries((list) => [...list, { ...entry, id: nextId.current++ } as Entry]);
  const talk = useKeptTalk<Entry>("cad", entries, setEntries, { nextId: () => nextId.current++, restore: (e) => (e.role === "user" ? e : null), words: (e) => e.role !== "user",
    skip: (e) => e.role === "assistant" && e.testid === "cad-hello" });
  const reply = (title: string, body: ReactNode = null, testid = "cad-reply") => add({ role: "assistant", title, body, testid });
  const blank = project.analysis === "none";

  async function applyNow() {
    const done = await latest.current.apply();
    reply(done.tone === "done" ? "Applied" : "Not applied", <p>{done.words}</p>);
  }

  // a first draft from the start box (ADR-0163): the template started, then its changes shown over the part once it is read; applied,
  // the part goes on to FEA with the draft's words
  const fea = (draft: Draft) => toFea(draft, workspace("fea").href, router.push);
  const beginDraft = useDraft(cad, !blank, {
    shown: (preview) => reply(shownHeading("part", changeFails(preview.judged)), changeBody(preview), "cad-reply-change"),
    refused: (reasons) => reply("The draft can't be made on this part", <ul className="chat-lines">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>, "cad-reply-refused"),
    problem: (words) => { const [heading, rest] = firstSentence(words); reply(heading, rest ? <p>{rest}</p> : null, "cad-reply-problem"); },
    asIs: (draft) => reply("The template as it is", <DraftNext draft={draft} onGo={() => fea(draft)} />, "cad-draft-next"),
    applied: fea,
  });
  function startDraft(draft: Draft) {
    add({ role: "user", text: draft.ask });
    reply("A first draft", <DraftLines draft={draft} />, "cad-draft");
    if (blank) { toldTemplate.current = true; latest.current.startTemplate(draft.template === "plate" ? "plate" : "coupon", draft.units || undefined); }
    beginDraft(draft);
  }

  function changeBody(preview: ShapePreview): ReactNode {
    return (
      <>
        <ul className="chat-lines" data-testid="cad-reply-lines">{preview.done.map((l) => <li key={l}>{l}</li>)}</ul>
        <p>{judgedWords(preview.judged)}</p>
        {changeFails(preview.judged) ? <p>{FAILS_NEXT}</p> : null}
        {applicable(preview) ? <ChangeChips preview={preview} onApply={() => void applyNow()} />
          : changeFails(preview.judged) ? <ChangeChips preview={preview} onApply={() => void applyNow()} apply={false} /> : null}
      </>
    );
  }

  // a message that needs the part, sent while it is being read, is answered once the reading ends, with the part or with why it could not
  // be read: a message is never left unanswered
  const waiting = useRef<string | null>(null);
  useEffect(() => {
    if (cad.reading || waiting.current === null) return;
    const text = waiting.current;
    waiting.current = null;
    void answer(text);
  }, [cad.reading, cad.shape, cad.problem]); // eslint-disable-line react-hooks/exhaustive-deps

  async function send(value = input) {
    const text = value.trim();
    if (!text) return;
    setInput("");
    add({ role: "user", text });
    await answer(text);
  }

  async function answer(text: string) {
    const { shape, pending } = latest.current;
    const ask = routeCadAsk(text, shape, { blank, pending: pending.length > 0, plates });
    if (ask.route === "cad-unread" && !shape && !blank) {
      const { reading, problem } = latest.current;
      if (reading) { waiting.current = text; return; }
      if (problem !== null) { const [heading, rest] = firstSentence(problem); reply(heading, rest ? <p>{rest}</p> : null, "cad-reply-problem"); return; }
    }
    switch (ask.route) {
      case "cad-apply": void applyNow(); return;
      case "cad-ignore": { latest.current.discard(); const said = cadAnswer(ask, shape); reply(said.heading, <p>{said.lines.join(" ")}</p>, "cad-reply-action"); return; }
      case "cad-template": {
        toldTemplate.current = true;
        latest.current.startTemplate(ask.template);
        const said = cadAnswer(ask, shape);
        reply(said.heading, <p>{said.lines.join(" ")}</p>, "cad-reply-action");
        return;
      }
      case "cad-section":
        if (ask.target === "fea") { // the same part, analysed there (ADR-0154); a message that only asks for FEA is not asked again there
          const rest = besidesFea(text); // what it asks besides going there, without the words that asked to go
          if (saysMore(rest, couponReads)) putHandoff(tabStorage(), { prompt: rest });
          else if (RUN.test(text)) putHandoff(tabStorage(), { prompt: text }); // "run it in fea": the chat there runs it
          router.push(workspace("fea").href);
          return;
        }
        // a wing is shaped on its own CAD page (ADR-0156), on the wing project the section opens for it
        if (ask.target === "wing") { goTo("wing", {}, () => router.push(WING_CAD_HREF)); return; }
        // a patch repair too (ADR-0157): the repair this browser keeps, the one the repair's FEA page holds
        if (ask.target === "repair") { router.push(REPAIR_CAD_HREF); return; }
        // a bonded joint too (ADR-0184 amendment 35), with the sentence when it says more than the kind (amendment 3)
        if (ask.target === "bolted") { putHandoff(tabStorage(), carriedTo("bolted", text)); router.push(BOLTED_HREF); return; }
        if (ask.target === "scarf") { putHandoff(tabStorage(), carriedTo("scarf", text)); router.push(SCARF_HREF); return; }
        if (ask.target === "plies") { putHandoff(tabStorage(), carriedTo("plies", text)); router.push(PLIES_HREF); return; }
        if (ask.target === "joint") { putHandoff(tabStorage(), { prompt: saysMore(text) ? text : "" }); router.push(inThisView(JOINT_CAD_HREF, window.location.search)); return; }
        goTo(ask.target, { prompt: text }, router.push);
        return;
      case "cad-change": {
        const out = await latest.current.stage(ask.changes, "assistant", text);
        if (out.ok) reply(shownHeading("part", changeFails(out.preview.judged)), changeBody(out.preview), "cad-reply-change");
        else reply("That change can't be made", <ul className="chat-lines">{out.reasons.map((r) => <li key={r}>{r}</li>)}</ul>, "cad-reply-refused");
        return;
      }
      default: {
        const said = cadAnswer(ask, shape);
        reply(said.heading, <Said said={said} />, `cad-reply-${said.kind}`);
      }
    }
  }

  // a template picked on the page, not in the chat, is said here too, so the greeting's question is answered
  const wasBlank = useRef(blank);
  const toldTemplate = useRef(false);
  useEffect(() => {
    if (wasBlank.current && !blank && !toldTemplate.current) {
      const said = cadAnswer({ route: "cad-template", template: project.form.test === PLATE_TEST ? "plate" : "coupon" }, null);
      reply(said.heading, <p>{said.lines.join(" ")}</p>, "cad-reply-action");
    }
    wasBlank.current = blank;
  }, [blank]); // eslint-disable-line react-hooks/exhaustive-deps

  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const draft = takeDraft(tabStorage(), "coupon");
    if (draft) { startDraft(draft); return; }
    if (blank) reply("What part are you making?", <p>Pick a template, or say “a coupon”{plates ? " or “a flat plate”" : ""}.</p>, "cad-hello");
    else reply("Change the part by asking", <ul className="chat-lines">{cadExamples(null).map((l) => <li key={l}>{l}</li>)}</ul>, "cad-hello");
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
          placeholder={blank ? "Say what part to start, e.g. “a coupon”" : "Change the part, e.g. “make it 20 % longer”"}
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
function ChangeChips({ preview, onApply, apply = true }: { preview: ShapePreview; onApply(): void; apply?: boolean }) {
  const { preview: shown, discard, busy } = useCad();
  if (shown !== preview) return null;
  return (
    <div className="chat-chips">
      {apply ? <button type="button" data-testid="cad-chat-apply" disabled={busy} onClick={onApply}><Check size={14} aria-hidden="true" /> Apply</button> : null}
      <button type="button" data-testid="cad-chat-ignore" disabled={busy} onClick={discard}><X size={14} aria-hidden="true" /> Ignore</button>
    </div>
  );
}
