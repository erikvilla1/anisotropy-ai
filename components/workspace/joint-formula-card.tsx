"use client";

/** A bonded joint's formula in letters, in its conversation and on its plan's card (ADR-0184 amendment 38): where the shear stress is largest and
 * why, the formulas, then how they follow, what each letter is and what is left out. Every formula is the engine's, as the plan's step holds it. */

import dynamic from "next/dynamic";
import { IN_LETTERS, lettered, type FormulaPart, type JointFormula } from "@/lib/joint-formula";
import { AnswerCard } from "./answer-card";

const Typeset = dynamic(() => import("./formula-math").then((module) => module.FormulaMath), { ssr: false, loading: () => <span className="chat-note">…</span> });

const Lettered = ({ text }: { text: string }) => <>{lettered(text).map((part, k) => (part.math ? <Typeset key={k} latex={part.text} inline /> : part.text))}</>;
const Lines = ({ latex }: { latex: string[] }) => <>{latex.map((line) => <Typeset key={line} latex={line} />)}</>;

function Results({ formula }: { formula: JointFormula }) {
  return (
    <div className="ac-fig" data-wide data-testid="joint-formulas">
      {formula.results.map((part: FormulaPart) => <section key={part.label} className="ac-formula-part"><h4><Lettered text={part.label} /></h4>{part.text ? <p><Lettered text={part.text} /></p> : null}<Lines latex={part.latex} /></section>)}
      <p><Lettered text={formula.peak} /></p>
    </div>
  );
}

function Letters({ formula }: { formula: JointFormula }) {
  const ours = formula.given.some((row) => row.ours);
  return (
    <>
      <dl className="ac-values ac-letters" data-testid="joint-formula-letters">{formula.given.map((row) => <div key={row.latex}><dt><Typeset latex={row.latex} inline /></dt><dd>{row.what}{row.ours ? " (our letter)" : ""}</dd></div>)}</dl>
      {ours ? <p>A letter marked as ours is one the message gives none for.</p> : null}
      {formula.notes.map((note) => <p key={note}><Lettered text={note} /></p>)}
    </>
  );
}

export function JointFormulaCard({ formula }: { formula: JointFormula }) {
  return (
    <AnswerCard testId="joint-formula-card" answers={[{ lead: formula.lead, second: null, rest: [formula.why] }]} method={formula.method ?? IN_LETTERS}
      figures={<Results formula={formula} />}
      folds={[
        { title: "How it follows", testId: "joint-formula-steps", body: <ol className="ac-derivation">{formula.steps.map((step) => <li key={step.title}><strong><Lettered text={step.title} /></strong><p><Lettered text={step.text} /></p><Lines latex={step.latex} /></li>)}</ol> },
        { title: "What each letter is", testId: "joint-formula-given", body: <Letters formula={formula} /> },
        { title: "What it leaves out", body: <p>{formula.assumed}</p> }]} />
  );
}
