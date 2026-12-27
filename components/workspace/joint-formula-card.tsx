"use client";

/** A bonded joint's formula in letters, in its conversation and on its plan's card (ADR-0184 amendment 38): where the shear stress is largest and
 * why, the formulas, then how they follow, what each letter is and what is left out. Every formula is the engine's, as the plan's step holds it. */

import dynamic from "next/dynamic";
import { FACTOR_NOT_COUNTED } from "@/lib/joint";
import { drawnLetter, IN_LETTERS, lettered, type FormulaPart, type FreeBody, type JointFormula } from "@/lib/joint-formula";
import { CATEGORICAL } from "@/lib/studio-colors";
import { AnswerCard } from "./answer-card";
import { CardFigure } from "./card-plot";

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

const Letter = ({ latex, before = "" }: { latex: string; before?: string }) => { const { base, sub } = drawnLetter(latex); return <>{before}<tspan fontStyle="italic">{base}</tspan>{sub ? <tspan dy={4} fontSize="0.78em">{sub}</tspan> : null}{sub ? <tspan dy={-4}>{"\u200b"}</tspan> : null}</>; };

/** The free-body diagram of a short length of the bond (ADR-0238 amendment 4): each part's load on its two cut faces, and the adhesive's shear
 * stress on the face it is bonded by, equal and opposite on the two. */
function FreeBodyDrawn({ body }: { body: FreeBody }) {
  const W = 420, x0 = 130, x1 = 290, high = 34, rows = [{ side: body.load_out, y: 26, face: 26 + high, way: -1 }, { side: body.load_in, y: 128, face: 128, way: 1 }] as const;
  const arrow = (from: number, to: number, y: number, key: string, color: string) => <g key={key} stroke={color} fill={color}><line x1={from} x2={to} y1={y} y2={y} strokeWidth={1.6} /><path stroke="none" d={`M${to} ${y}l${to > from ? -7 : 7} -3.5v7z`} /></g>;
  return (
    <CardFigure wide title="Free-body diagram" note={`a short length d${drawnLetter(body.along).base} of the bond`}>
      <svg viewBox={`0 0 ${W} 196`} className="ac-freebody" role="img" data-testid="joint-free-body" aria-label={`A short length of the bond cut free. ${rows.map((r) => `${r.side.name}: its load on the left face, its load and what it gains on the right, and the adhesive's shear stress on the face it is bonded by`).join(". ")}.`}>
        {rows.map((r) => (
          <g key={r.side.name}>
            <rect x={x0} y={r.y} width={x1 - x0} height={high} className="ac-freebody-part" />
            <text x={(x0 + x1) / 2} y={r.y + high / 2 + 4} textAnchor="middle">{r.side.name.length > 24 ? `${r.side.name.slice(0, 23)}…` : r.side.name}</text>
            {arrow(x0 - 4, x0 - 44, r.y + high / 2, "left", CATEGORICAL[0])}
            {arrow(x1 + 4, x1 + 44, r.y + high / 2, "right", CATEGORICAL[0])}
            <text x={x0 - 50} y={r.y + high / 2 + 4} textAnchor="end"><Letter latex={r.side.load} /></text>
            <text x={x1 + 50} y={r.y + high / 2 + 4}><Letter latex={r.side.load} /><Letter latex={r.side.load} before=" + d" /></text>
            {[0, 1, 2, 3].map((k) => { const a = x0 + 10 + k * 37, y = r.face + (r.way < 0 ? 9 : -9); return arrow(r.way < 0 ? a + 27 : a, r.way < 0 ? a : a + 27, y, `s${k}`, CATEGORICAL[1]); })}
            <text x={x1 + 8} y={r.face + (r.way < 0 ? 13 : -5)}><Letter latex={body.shear} /></text>
          </g>
        ))}
        <text x={(x0 + x1) / 2} y={186} textAnchor="middle"><Letter latex={body.along} before="d" /></text>
        <line x1={x0} x2={x1} y1={171} y2={171} className="ac-freebody-size" /><line x1={x0} x2={x0} y1={167} y2={175} className="ac-freebody-size" /><line x1={x1} x2={x1} y1={167} y2={175} className="ac-freebody-size" />
      </svg>
    </CardFigure>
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
    <AnswerCard testId="joint-formula-card" answers={[{ lead: formula.lead, second: null, rest: [...(formula.method ? [FACTOR_NOT_COUNTED] : []), formula.why] }]} method={formula.method ?? IN_LETTERS}
      figures={<>{formula.freeBody ? <FreeBodyDrawn body={formula.freeBody} /> : null}<Results formula={formula} /></>}
      folds={[
        { title: "How it follows", testId: "joint-formula-steps", body: <ol className="ac-derivation">{formula.steps.map((step) => <li key={step.title}><strong><Lettered text={step.title} /></strong><p><Lettered text={step.text} /></p><Lines latex={step.latex} /></li>)}</ol> },
        { title: "What each letter is", testId: "joint-formula-given", body: <Letters formula={formula} /> },
        { title: "What it leaves out", body: <p>{formula.assumed}</p> }]} />
  );
}
