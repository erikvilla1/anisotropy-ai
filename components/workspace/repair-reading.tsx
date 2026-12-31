"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import { customerText } from "@/lib/studio-copy";
import { showsRepair, type RepairConfirmed, type RepairDrawing, type RepairReading as Read, type RepairReadingCardData } from "@/lib/repair-reading";
import { StudioError, chooseInRepairReading, confirmRepairReading, readRepairMessage } from "@/lib/studio-api";
import { ReadingCard } from "./reading-card";
import { SliceDrawing, SliceLegend, sliceCaption } from "./repair-drawings";
import { ScarfDrawing } from "./scarf-drawing";

type Shown = { read: Read & { card: RepairReadingCardData }; added: string[] };

/** A whole repair message on one card (ADR-0254 amendment 1): it says it is reading, then shows what it understood with the repair drawn, asks for all that
 * is missing at once, and after one yes answers every question of the message in the order asked. `onElse` takes a message the reader has no card for, and
 * one the engineer opens without it; `onOpen` opens the repair's own page on what was confirmed. */
export function RepairReading({ apiBaseUrl, statement, onOpen, onElse }: {
  apiBaseUrl: string; statement: string; onOpen: (confirmed: RepairConfirmed) => void; onElse: (statement: string) => void;
}) {
  const [shown, setShown] = useState<Shown | null>(null);
  const [busy, setBusy] = useState<false | "words" | "pick" | "confirm">(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<RepairConfirmed | null>(null);
  const otherwise = useRef(onElse);
  useEffect(() => { otherwise.current = onElse; }, [onElse]);

  useEffect(() => {
    const stop = new AbortController();
    readRepairMessage(apiBaseUrl, statement, [], stop.signal).catch(() => null).then((read) => {
      if (stop.signal.aborted) return;
      if (showsRepair(read)) setShown({ read, added: [] }); else otherwise.current(statement);
    });
    return () => stop.abort();
  }, [apiBaseUrl, statement]);

  const again = useCallback(async (doing: "words" | "pick", ask: () => Promise<Read>, added?: string[]) => {
    setBusy(doing);
    setProblem(null);
    try {
      const read = await ask();
      if (showsRepair(read)) setShown((was) => ({ read, added: added ?? was?.added ?? [] }));
      else setProblem((read.reason && customerText(read.reason)) || "That could not be read. Say it another way.");
    } catch (error) {
      setProblem(error instanceof StudioError ? error.message : "That did not go through. Try again.");
    } finally {
      setBusy(false);
    }
  }, []);

  if (!shown) return <Waiting />;
  const { read, added } = shown;
  const confirm = async () => {
    setBusy("confirm");
    setProblem(null);
    try { setDone(await confirmRepairReading(apiBaseUrl, read.id)); }
    catch (error) { setProblem(error instanceof StudioError ? error.message : "The repair could not be worked. Try again."); }
    finally { setBusy(false); }
  };
  if (done) return <RepairAnswers done={done} onOpen={() => onOpen(done)} />;
  return <ReadingCard card={read.card} busy={busy} problem={problem} title="Your repair as I read it" example="the patch is 6 plies" confirming="Working it…"
    picture={read.card.drawing ? <RepairPicture drawing={read.card.drawing} /> : null}
    onPick={(key, value) => void again("pick", () => chooseInRepairReading(apiBaseUrl, read.id, { [key]: value }))}
    onSay={(words) => { const all = [...added, words]; void again("words", () => readRepairMessage(apiBaseUrl, statement, all), all); }}
    onConfirm={() => void confirm()} onWithout={() => onElse(statement)} />;
}

/** The reading under way, with the seconds it has taken: a long message can take a while, and a still page reads as one that stopped. */
function Waiting() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => { const each = setInterval(() => setSeconds((s) => s + 1), 1000); return () => clearInterval(each); }, []);
  return <p className="rd-waiting" data-testid="repair-reading-waiting"><LoaderCircle size={15} className="plan-spin" aria-hidden="true" /> <span role="status">Reading your repair…</span>{seconds >= 5 ? <span className="studio-muted">{seconds} s</span> : null}</p>;
}

/** The repair as it was read, by the drawings its own page draws it with; what gives out first is an answer, so it is not marked before the yes. */
export function RepairPicture({ drawing }: { drawing: RepairDrawing }) {
  if ("scarf" in drawing) return <figure className="rd-picture" data-testid="reading-picture"><ScarfDrawing report={{ ...drawing.scarf.report, strength: null }} table={drawing.scarf.table} /></figure>;
  const { report, views } = drawing.repair;
  return (
    <figure className="rd-picture" data-testid="reading-picture">
      <SliceDrawing report={report} views={views} />
      <SliceLegend report={report} />
      <p className="rd-picture-note">{sliceCaption(report, views)}</p>
    </figure>
  );
}

/** Every question of the message with its answer, in the order asked, and what was not checked. */
export function RepairAnswers({ done, onOpen }: { done: RepairConfirmed; onOpen: () => void }) {
  return (
    <section className="rd-card" data-testid="repair-answers" aria-label="Your answers">
      <header className="rd-head"><h2>Your answers</h2><p>Worked by hand calculation, from the values you confirmed.</p></header>
      <ol className="rd-answers">
        {done.answers.map((a, i) => <li key={i}>{a.quote ? <p className="rd-quote">“{a.quote}”</p> : null}<p>{a.words}</p></li>)}
      </ol>
      {done.limits.length ? <details className="rd-limits"><summary>What this leaves out</summary><ul>{done.limits.map((line) => <li key={line}>{line}</li>)}</ul></details> : null}
      {done.table ? <footer className="rd-foot rd-foot-end"><button type="button" className="rd-confirm" data-testid="repair-answers-open" onClick={onOpen}>Open the repair</button></footer> : null}
    </section>
  );
}
