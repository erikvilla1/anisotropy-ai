"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { ArrowUp, Check, MessagesSquare, X } from "lucide-react";
import { changeFails, FAILS_NEXT, shownHeading } from "@/lib/cad-change";
import { repairApplicable, repairJudgedWords, type RepairShapePreview } from "@/lib/cad-repair";
import { repairCadAnswer, repairCadExamples, routeRepairCadAsk, type RepairCadSaid } from "@/lib/cad-repair-chat";
import { takeDraft, type Draft } from "@/lib/draft";
import { putHandoff, takeHandoff } from "@/lib/handoff";
import { EXAMPLE_REPAIR, EXTERNAL_REPAIR, sameRepair } from "@/lib/repair";
import { readRepairAsk } from "@/lib/repair-chat";
import { besidesFea, saysMore } from "@/lib/work-intent";
import { REPAIR_HREF, WING_CAD_HREF } from "@/lib/workspaces";
import { MAX_MESSAGE } from "@/lib/studio-api";
import { tabStorage } from "@/components/studio/project-context";
import { goTo } from "./go-to";
import { useRepairCad } from "./cad-repair-context";
import { useRepair } from "./repair-context";
import { DraftLines, DraftNext, toFea, useDraft } from "./draft-card";

type Entry = { id: number; role: "user"; text: string } | { id: number; role: "assistant"; title?: string; body: ReactNode; testid?: string };

/** What the repair's FEA chat reads by its own patterns: a question or a change it answers, so it is worth carrying there. */
const repairReads = (text: string): boolean => readRepairAsk(text).route !== "repair-unread";

function firstSentence(words: string): [string, string] {
  const split = /^(.+?)\.\s+(.+)$/.exec(words);
  return split ? [split[1], split[2]] : [words.replace(/\.$/, ""), ""];
}

function Said({ said }: { said: RepairCadSaid }) {
  return <>{said.lines.length ? <ul className="chat-lines">{said.lines.map((l) => <li key={l}>{l}</li>)}</ul> : null}</>;
}

/** The repair's CAD assistant (ADR-0157): it reads short sentences about the repair's shape into typed shape changes
 * (`lib/cad-repair-chat.ts`), shows them over the repair, and applies them on "apply" or a tap, as the change's card does. It answers what
 * the sizes are, where the steps are and whether the repair can be made; it changes the kind of repair; it refuses what the template has
 * not got, and opens the repair in FEA when asked. No model reads a message here yet. */
export function RepairCadChat() {
  const router = useRouter();
  const cad = useRepairCad();
  const { repair, changeKind, opened, replace } = useRepair();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const nextId = useRef(1);
  const latest = useRef({ cad, repair });
  latest.current = { cad, repair };
  const add = (entry: Omit<Extract<Entry, { role: "assistant" }>, "id"> | Omit<Extract<Entry, { role: "user" }>, "id">) =>
    setEntries((list) => [...list, { ...entry, id: nextId.current++ } as Entry]);
  const reply = (title: string, body: ReactNode = null, testid = "cad-reply") => add({ role: "assistant", title, body, testid });

  function applyNow() {
    const done = latest.current.cad.apply();
    reply(done.tone === "done" ? "Applied" : "Not applied", <p>{done.words}</p>);
  }

  // a first draft from the start box (ADR-0163): made on the example of its kind, as the API made it. Where the page holds another repair,
  // the engineer says whether to start from the example in its place or to make the changes on the repair held; applied, the repair goes
  // on to FEA with the draft's words
  const fea = (draft: Draft) => toFea(draft, REPAIR_HREF, router.push);
  const beginDraft = useDraft(cad, true, {
    shown: (preview) => reply(shownHeading("repair", changeFails(preview.judged)), changeBody(preview), "cad-reply-change"),
    refused: (reasons) => reply("The draft can't be made on this repair", <ul className="chat-lines">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>, "cad-reply-refused"),
    problem: (words) => { const [heading, rest] = firstSentence(words); reply(heading, rest ? <p>{rest}</p> : null, "cad-reply-problem"); },
    asIs: (draft) => reply("The template as it is", <DraftNext draft={draft} onGo={() => fea(draft)} />, "cad-draft-next"),
    applied: fea,
  });
  const awaiting = useRef<Draft | null>(null);
  useEffect(() => {
    const draft = awaiting.current;
    if (!draft || !opened) return;
    awaiting.current = null;
    placeDraft(draft);
  }, [opened]); // eslint-disable-line react-hooks/exhaustive-deps
  function placeDraft(draft: Draft) {
    const base = draft.template === "repair_on_top" ? EXTERNAL_REPAIR : EXAMPLE_REPAIR;
    if (sameRepair(repair, base)) { beginDraft(draft); return; }
    const example = draft.template === "repair_on_top" ? "the example bonded on top" : "the flush example";
    reply("Start from the example?", (
      <>
        <p>The draft is made on {example}. This page holds another repair.</p>
        <div className="chat-chips">
          <button type="button" data-testid="cad-draft-example" onClick={() => { replace(base); beginDraft(draft); }}>Start from the example</button>
          <button type="button" data-testid="cad-draft-held" onClick={() => beginDraft(draft)}>Change the repair here</button>
        </div>
      </>
    ), "cad-draft-base");
  }

  function changeBody(preview: RepairShapePreview): ReactNode {
    return (
      <>
        <ul className="chat-lines" data-testid="cad-reply-lines">{preview.done.map((l) => <li key={l}>{l}</li>)}</ul>
        <p>{repairJudgedWords(preview.judged)}</p>
        {changeFails(preview.judged) ? <p>{FAILS_NEXT}</p> : null}
        {repairApplicable(preview) ? <ChangeChips preview={preview} onApply={applyNow} />
          : changeFails(preview.judged) ? <ChangeChips preview={preview} onApply={applyNow} apply={false} /> : null}
      </>
    );
  }

  // a message that needs the repair, sent while it is being read, is answered once the reading ends: a message is never left unanswered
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
    const { shape, pending } = latest.current.cad;
    const ask = routeRepairCadAsk(text, shape, { pending: pending.length > 0 });
    if (ask.route === "repair-cad-unread" && !shape) {
      const { reading, problem } = latest.current.cad;
      if (reading) { waiting.current = text; return; }
      if (problem !== null) { const [heading, rest] = firstSentence(problem); reply(heading, rest ? <p>{rest}</p> : null, "cad-reply-problem"); return; }
    }
    switch (ask.route) {
      case "repair-cad-apply": applyNow(); return;
      case "repair-cad-ignore": { latest.current.cad.discard(); const words = repairCadAnswer(ask, shape); reply(words.heading, <p>{words.lines.join(" ")}</p>, "cad-reply-action"); return; }
      case "repair-cad-section":
        if (ask.target === "fea") { // the same repair, given its plies, adhesive and load there; what a message asks besides is carried to its assistant
          const rest = besidesFea(text); // "send it to FEA and what is the strength" carries "what is the strength"
          if (saysMore(rest, repairReads)) putHandoff(tabStorage(), { prompt: rest });
          router.push(REPAIR_HREF);
          return;
        }
        if (ask.target === "wing") { router.push(WING_CAD_HREF); return; }
        goTo(ask.target === "cad" ? "cad" : "laminate", { prompt: text }, router.push);
        return;
      case "repair-cad-kind": {
        if (latest.current.cad.pending.length) { reply("Apply or discard the change shown first", <p>The kind of repair changes the repair as it is, so the change shown would no longer fit it.</p>, "cad-reply-ask"); return; }
        changeKind(ask.kind);
        const words = repairCadAnswer(ask, shape);
        reply(words.heading, <Said said={words} />, "cad-reply-action");
        return;
      }
      case "repair-cad-change": {
        const out = await latest.current.cad.stage(ask.changes, "assistant", text);
        if (out.ok) reply(shownHeading("repair", changeFails(out.preview.judged)), changeBody(out.preview), "cad-reply-change");
        else reply("That change can't be made", <ul className="chat-lines">{out.reasons.map((r) => <li key={r}>{r}</li>)}</ul>, "cad-reply-refused");
        return;
      }
      default: {
        const words = repairCadAnswer(ask, shape);
        reply(words.heading, <Said said={words} />, `cad-reply-${words.kind}`);
      }
    }
  }

  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const draft = takeDraft(tabStorage(), "repair");
    if (draft) {
      add({ role: "user", text: draft.ask });
      reply("A first draft", <DraftLines draft={draft} />, "cad-draft");
      if (opened) placeDraft(draft);
      else awaiting.current = draft; // the repair this browser kept is looked for first
      return;
    }
    reply("Change the repair by asking", <ul className="chat-lines">{repairCadExamples(null).slice(0, 5).map((l) => <li key={l}>{l}</li>)}</ul>, "cad-hello");
    const carried = takeHandoff(tabStorage());
    if (carried.prompt) void send(carried.prompt);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <section className="chat-pane" aria-label="CAD assistant" data-testid="cad-chat">
      <div className="chat-pane-top"><span><span className="status-dot" /> CAD assistant</span></div>
      <div className="chat-scroll" aria-live="polite" aria-relevant="additions">
        {entries.map((e) => e.role === "user" ? <div className="chat-user" key={e.id}>{e.text}</div> : (
          <div className="chat-assistant" key={e.id} data-testid={e.testid}>
            <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
            <div>{e.title ? <h4>{e.title}</h4> : null}{e.body}</div>
          </div>
        ))}
      </div>
      <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); void send(); }}>
        <textarea aria-label="Message the CAD assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
          placeholder="Change the repair, e.g. “add two steps”"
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
function ChangeChips({ preview, onApply, apply = true }: { preview: RepairShapePreview; onApply(): void; apply?: boolean }) {
  const { preview: shown, discard, busy } = useRepairCad();
  if (shown !== preview) return null;
  return (
    <div className="chat-chips">
      {apply ? <button type="button" data-testid="cad-chat-apply" disabled={busy} onClick={onApply}><Check size={14} aria-hidden="true" /> Apply</button> : null}
      <button type="button" data-testid="cad-chat-ignore" disabled={busy} onClick={discard}><X size={14} aria-hidden="true" /> Ignore</button>
    </div>
  );
}
