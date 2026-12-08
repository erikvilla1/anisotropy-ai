"use client";

import { useEffect, useRef, useState } from "react";
import { Minus, Plus } from "lucide-react";
import {
  CRITERION_WORDS, hasPlies, JOINT_CRITERIA, JOINT_UNIT_LABELS, JOINT_UNIT_WORDS, JOINT_UNITS, layupAt, layupText, MAX_ADHESIVES, MAX_DIVISIONS, MAX_STEPS,
  readLayup, valueAt, type JointCriterion, type JointUnits, type JointValue,
} from "@/lib/joint";
import { libraryOptions } from "@/lib/material-library-options";
import { readNumber } from "@/lib/wing";
import { StepPanel } from "./panels/step-panel";
import { useJoint } from "./joint-context";

type Unit = "length" | "modulus" | "stress" | "load";
type Field = { path: string; label: string; unit?: Unit; optional?: boolean; whole?: boolean; hint?: string };

function idOf(path: string): string { return `joint-${path.replace(/[._]/g, "-")}`; }
const textOf = (value: JointValue | undefined): string => (value === undefined ? "" : String(value));

/** One value of the table: typed as text, written to the table as soon as it reads as a number; emptied, it leaves the table, and the
 * engine says what is missing. The text stays as typed while it does not read, with a note under it. */
function JointNumber({ field }: { field: Field }) {
  const { joint, revision, setValue } = useJoint();
  const [text, setText] = useState(textOf(valueAt(joint, field.path)));
  const [bad, setBad] = useState("");
  const shownRevision = useRef(revision);
  useEffect(() => { // a reshaped or replaced table shows its own values
    if (shownRevision.current === revision) return;
    shownRevision.current = revision;
    setText(textOf(valueAt(joint, field.path))); setBad("");
  }, [revision, joint, field.path]);
  const id = idOf(field.path);
  const unit = field.unit ? JOINT_UNIT_LABELS[joint.units][field.unit] : "";
  function typed(next: string) {
    setText(next);
    if (!next.trim()) {
      setBad(field.optional ? "" : "Needs a value.");
      setValue(field.path, undefined);
      return;
    }
    const read = readNumber(next);
    if (read === null) { setBad("Not a number."); return; }
    if (field.whole && !(Number.isInteger(read) && read >= 1)) { setBad("A whole number, 1 or more."); return; }
    setBad("");
    setValue(field.path, read);
  }
  return (
    <div className="studio-field wing-field">
      <label htmlFor={id}>{field.label}{field.optional ? <small> optional</small> : null}</label>
      <span className="wing-input">
        <input id={id} type="text" inputMode="decimal" autoComplete="off" value={text} onChange={(e) => typed(e.target.value)}
          aria-invalid={bad ? true : undefined} data-testid={id} />
        {unit ? <span className="wing-unit">{unit}</span> : null}
      </span>
      {bad ? <span className="studio-hint wing-bad" role="alert">{bad}</span> : field.hint ? <span className="studio-hint">{field.hint}</span> : null}
    </div>
  );
}

function JointName({ path, label }: { path: string; label: string }) {
  const { joint, setValue } = useJoint();
  const id = idOf(path);
  return (
    <div className="studio-field wing-field">
      <label htmlFor={id}>{label}<small> optional</small></label>
      <input id={id} type="text" autoComplete="off" maxLength={80} value={textOf(valueAt(joint, path))}
        onChange={(e) => setValue(path, e.target.value.trim() ? e.target.value : undefined)} data-testid={id} />
    </div>
  );
}

/** A layup typed as its angles, bottom face first (ADR-0184 amendment 6): written to the table as soon as it reads; emptied, it leaves the
 * table. */
function JointLayup({ path, label, hint, optional = true }: { path: string; label: string; hint?: string; optional?: boolean }) {
  const { joint, revision, setValue } = useJoint();
  const [text, setText] = useState(layupText(layupAt(joint, path)));
  const [bad, setBad] = useState("");
  const shownRevision = useRef(revision);
  useEffect(() => {
    if (shownRevision.current === revision) return;
    shownRevision.current = revision;
    setText(layupText(layupAt(joint, path))); setBad("");
  }, [revision, joint, path]);
  const id = idOf(path);
  function typed(next: string) {
    setText(next);
    if (!next.trim()) { setBad(""); setValue(path, undefined); return; }
    const read = readLayup(next);
    if (!read) { setBad("Angles from −90 to 90, e.g. 0, 45, −45, 90 or [0/±45/90]s."); return; }
    setBad("");
    setValue(path, read);
  }
  return (
    <div className="studio-field wing-field">
      <label htmlFor={id}>{label}{optional ? <small> optional</small> : null}</label>
      <input id={id} type="text" autoComplete="off" value={text} onChange={(e) => typed(e.target.value)} aria-invalid={bad ? true : undefined} data-testid={id} />
      {bad ? <span className="studio-hint wing-bad" role="alert">{bad}</span> : hint ? <span className="studio-hint">{hint}</span> : null}
    </div>
  );
}

/** An adherend's plies (amendment 6): its layup and its ply material from the library, with a ply thickness of its own if wanted. A ply
 * typed in full (from a file) is kept and named so. */
function AdherendPlies({ side }: { side: "load_in" | "load_out" }) {
  const { joint, setValue } = useJoint();
  const held = joint.adherends[side] ?? {};
  const id = idOf(`adherends.${side}.library`);
  const chosen = held.library ? `${held.library}::${held.dataset ?? libraryOptions.find((o) => o.materialId === held.library)?.datasetId ?? ""}` : "";
  const typed = held.E1 !== undefined && !held.library;
  function pick(value: string) {
    const option = libraryOptions.find((o) => o.value === value);
    setValue(`adherends.${side}.library`, option?.materialId);
    setValue(`adherends.${side}.dataset`, option?.datasetId);
  }
  return (
    <details className="joint-own-moduli" open={hasPlies(joint, side) || undefined} data-testid={`joint-${side}-plies`}>
      <summary>Plies, to check each ply</summary>
      <JointLayup path={`adherends.${side}.layup`} label="Layup, the whole adherend" hint="Degrees from the load, bottom face first. A step that holds fewer plies says which under Steps." />
      {typed ? <p className="studio-hint">Ply material typed in the joint&apos;s file.</p> : (
        <div className="studio-field wing-field">
          <label htmlFor={id}>Ply material</label>
          <select id={id} value={chosen} onChange={(e) => pick(e.target.value)} data-testid={id}>
            <option value="">Choose one</option>
            {libraryOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </div>
      )}
      <Grid fields={[{ path: `adherends.${side}.ply_thickness`, label: "Ply thickness", unit: "length", optional: true, hint: "Left empty: the material's own." }]} />
    </details>
  );
}

/** How the plies are checked (amendment 6): the criterion, and f12* for Tsai-Wu. */
function Check() {
  const { joint, setValue } = useJoint();
  const criterion = (joint.check?.criterion ?? "max_stress") as JointCriterion;
  return (
    <>
      <div className="studio-field wing-field">
        <label htmlFor="joint-check-criterion">Failure criterion</label>
        <select id="joint-check-criterion" value={criterion} data-testid="joint-check-criterion"
          onChange={(e) => setValue("check.criterion", e.target.value === "max_stress" ? undefined : e.target.value)}>
          {JOINT_CRITERIA.map((c) => <option key={c} value={c}>{CRITERION_WORDS[c].charAt(0).toUpperCase() + CRITERION_WORDS[c].slice(1)}</option>)}
        </select>
      </div>
      {criterion === "tsai_wu" ? <Grid fields={[{ path: "check.f12_star", label: "Interaction term f12*", hint: "Tsai-Wu needs it, measured or assumed." }]} /> : null}
    </>
  );
}

const Grid = ({ fields }: { fields: readonly Field[] }) => <div className="wing-grid">{fields.map((f) => <JointNumber key={f.path} field={f} />)}</div>;

function Steps() {
  const { joint, addStep, removeStep } = useJoint();
  return (
    <>
      <p className="studio-hint">Listed from the joint&apos;s start, where the load-out adherend&apos;s tip is. A step&apos;s own modulus replaces its adherend&apos;s there.</p>
      {joint.steps.map((_, k) => (
        <fieldset key={k} className="ws-question joint-step" data-testid="joint-step">
          <legend>Step {k + 1}</legend>
          <Grid fields={[
            { path: `steps.${k}.length`, label: "Length", unit: "length" },
            { path: `steps.${k}.load_in_thickness`, label: "Load-in adherend's thickness", unit: "length" },
            { path: `steps.${k}.load_out_thickness`, label: "Load-out adherend's thickness", unit: "length" },
          ]} />
          {hasPlies(joint, "load_in") || hasPlies(joint, "load_out") ? (
            <details className="joint-own-moduli" open={joint.steps[k].load_in_layup || joint.steps[k].load_out_layup ? true : undefined}>
              <summary>Plies it holds</summary>
              {hasPlies(joint, "load_in") ? <JointLayup path={`steps.${k}.load_in_layup`} label="Load-in adherend's plies here" hint="Left empty: the whole layup." /> : null}
              {hasPlies(joint, "load_out") ? <JointLayup path={`steps.${k}.load_out_layup`} label="Load-out adherend's plies here" hint="Left empty: the whole layup." /> : null}
            </details>
          ) : null}
          <details className="joint-own-moduli">
            <summary>Moduli of its own</summary>
            <Grid fields={[
              { path: `steps.${k}.load_in_modulus`, label: "Load-in adherend's modulus", unit: "modulus", optional: true },
              { path: `steps.${k}.load_out_modulus`, label: "Load-out adherend's modulus", unit: "modulus", optional: true },
            ]} />
          </details>
          {joint.steps.length > 1 ? (
            <button type="button" className="studio-text-button" onClick={() => removeStep(k)} data-testid="joint-step-remove"><Minus size={14} aria-hidden="true" /> Remove step {k + 1}</button>
          ) : null}
        </fieldset>
      ))}
      {joint.steps.length < MAX_STEPS ? (
        <button type="button" className="studio-text-button" onClick={addStep} data-testid="joint-step-add"><Plus size={14} aria-hidden="true" /> Add a step</button>
      ) : null}
    </>
  );
}

function Adhesives() {
  const { joint, addAdhesive, removeAdhesive } = useJoint();
  return (
    <>
      <p className="studio-hint">Each adhesive is worked on its own, on the same joint. With its shear strength, its elastic limit load is worked out.</p>
      {joint.adhesives.map((_, k) => (
        <fieldset key={k} className="ws-question joint-adhesive" data-testid="joint-adhesive">
          <legend>Adhesive {k + 1}</legend>
          <JointName path={`adhesives.${k}.name`} label="Name" />
          <Grid fields={[
            { path: `adhesives.${k}.shear_modulus`, label: "Shear modulus", unit: "stress" },
            { path: `adhesives.${k}.thickness`, label: "Bondline thickness", unit: "length" },
            { path: `adhesives.${k}.shear_strength`, label: "Shear strength", unit: "stress", optional: true },
          ]} />
          {joint.adhesives.length > 1 ? (
            <button type="button" className="studio-text-button" onClick={() => removeAdhesive(k)} data-testid="joint-adhesive-remove"><Minus size={14} aria-hidden="true" /> Remove adhesive {k + 1}</button>
          ) : null}
        </fieldset>
      ))}
      {joint.adhesives.length < MAX_ADHESIVES ? (
        <button type="button" className="studio-text-button" onClick={addAdhesive} data-testid="joint-adhesive-add"><Plus size={14} aria-hidden="true" /> Add an adhesive</button>
      ) : null}
    </>
  );
}

/** The joint's model tree (ADR-0184): its units, its two adherends, its steps, its adhesives, the load and the places reported, each a
 * panel of the tree. Every change is worked by hand at once. */
export function JointRail() {
  const { joint, setValue, restart } = useJoint();
  const units = JOINT_UNIT_LABELS[joint.units];
  const load = valueAt(joint, "applied.load");
  const divisions = valueAt(joint, "stations.divisions");
  return (
    <div className="studio-form ws-rail-panels" data-testid="joint-rail">
      <StepPanel id="joint-units" step={1} title="Units" note={JOINT_UNIT_WORDS[joint.units]}>
        <div className="studio-field wing-field">
          <label htmlFor="joint-units-select">Units of every value</label>
          <select id="joint-units-select" value={joint.units} onChange={(e) => setValue("units", e.target.value as JointUnits)} data-testid="joint-units">
            {JOINT_UNITS.map((u) => <option key={u} value={u}>{JOINT_UNIT_WORDS[u]}</option>)}
          </select>
        </div>
        <p className="studio-hint">The values stay as typed: changing the units reads them in the new ones.</p>
        <button type="button" className="studio-text-button" onClick={restart} data-testid="joint-restart">Start again from the example</button>
      </StepPanel>
      <StepPanel id="joint-adherends" step={2} title="Adherends" note={(["load_in", "load_out"] as const).map((side) => (hasPlies(joint, side) ? `${layupAt(joint, `adherends.${side}.layup`)?.length} plies`
          : `${textOf(valueAt(joint, `adherends.${side}.modulus`))} ${units.modulus}`)).join(" · ")}>
        <p className="studio-hint">The load comes in through one adherend and leaves through the other. A modulus is along the load: a metal&apos;s Young&apos;s modulus, or a laminate&apos;s in-plane modulus as a whole.</p>
        <fieldset className="ws-question">
          <legend>Load in</legend>
          <JointName path="adherends.load_in.name" label="Name" />
          <Grid fields={[{ path: "adherends.load_in.modulus", label: "Modulus", unit: "modulus", optional: hasPlies(joint, "load_in"),
            hint: hasPlies(joint, "load_in") ? "Left empty: each step's from its plies." : undefined }]} />
          <AdherendPlies side="load_in" />
        </fieldset>
        <fieldset className="ws-question">
          <legend>Load out</legend>
          <JointName path="adherends.load_out.name" label="Name" />
          <Grid fields={[{ path: "adherends.load_out.modulus", label: "Modulus", unit: "modulus", optional: hasPlies(joint, "load_out"),
            hint: hasPlies(joint, "load_out") ? "Left empty: each step's from its plies." : undefined }]} />
          <AdherendPlies side="load_out" />
        </fieldset>
      </StepPanel>
      <StepPanel id="joint-steps" step={3} title="Steps" note={`${joint.steps.length} step${joint.steps.length === 1 ? "" : "s"}`}>
        <Steps />
      </StepPanel>
      <StepPanel id="joint-adhesives" step={4} title="Adhesives" note={`${joint.adhesives.length}`}>
        <Adhesives />
      </StepPanel>
      <StepPanel id="joint-load" step={5} title="Load" note={load !== undefined ? `${textOf(load)} ${units.load}` : "Each adhesive's limit"}>
        <Grid fields={[{ path: "applied.load", label: "Load per unit width", unit: "load", optional: true,
          hint: "Tension positive. Left empty, each adhesive is answered at its own elastic limit load." }]} />
      </StepPanel>
      {hasPlies(joint, "load_in") || hasPlies(joint, "load_out") ? (
        <StepPanel id="joint-check" step={6} title="Check" note={CRITERION_WORDS[(joint.check?.criterion ?? "max_stress") as JointCriterion]}>
          <p className="studio-hint">Each step&apos;s plies are checked at both its ends under the adherend&apos;s force there, held flat.</p>
          <Check />
        </StepPanel>
      ) : null}
      <StepPanel id="joint-stations" step={hasPlies(joint, "load_in") || hasPlies(joint, "load_out") ? 7 : 6} title="Places reported" open={false} note={divisions !== undefined ? `${textOf(divisions)} a step` : "Steps' ends"}>
        <Grid fields={[{ path: "stations.divisions", label: "Equal parts of each step", whole: true, optional: true,
          hint: `The shear stress is reported at both ends of every step and where these parts meet, up to ${MAX_DIVISIONS}. Left empty: the steps' ends.` }]} />
      </StepPanel>
    </div>
  );
}
