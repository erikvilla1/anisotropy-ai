"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowLeft, ArrowUp, Check, Layers3, MessagesSquare, Play, RotateCcw, SlidersHorizontal } from "lucide-react";
import { COMMON_MATERIALS } from "@/lib/studio-chat";
import {
  ANGLE_CONVENTION, hasCondition, LIBRARY_MATERIALS, libraryChoice, libraryNameOf, loadChip, LOAD_NAMES, loadsWithZeros, missingIn, nextStep, printedUnit, problemLines,
  readConstants, readLayupLine, readLibraryMaterial, readLoads, readTemperature,
  readSystem, REPORT_SYSTEMS, systemUnit, type LaminateDraft, type LaminateStep, type LoadName, type Quantity, type ReportUnits,
} from "@/lib/laminate-chat";
import { blankOwn, TemperatureFields } from "@/components/workspace/panels/laminate-fields";
import { conditionOf, conditionsNamed } from "@/lib/conditions";
import { laminateDraftFrom, laminateOffer, laminateUnit, laminateUnitNeeded, unreadLines } from "@/lib/proposals";
import { MAX_MESSAGE, assistantInfo, DAILY_LIMIT_REASON, proposeRows, StudioError, type AssistantInfo, type ProposalAnswer, type UnreadPart } from "@/lib/studio-api";
import { OTHERS_LINES, PRIVATE_TITLES, privateAsked } from "@/lib/chat-private";
import { ProposalCard, UnreadList, type ProposalLine } from "./proposal-card";
import { Slot } from "@/components/workspace/canvas-slots";
import { openPanel, showPanel } from "@/components/workspace/panels/step-panel";
import { useLaminate } from "./laminate-context";
import { workspace } from "@/lib/workspaces";
import { KeptEntryView, useKeptTalk, type KeptWordsEntry } from "@/components/workspace/conversation";
import { takeHandoff } from "@/lib/handoff";
import { typedMessage } from "@/lib/message-text";
import { hasWork } from "@/lib/project-store";
import { readIntent, saysMore, type WorkTarget } from "@/lib/work-intent";
import { SwitchAsk } from "@/components/workspace/switch-ask";
import { tabStorage } from "./project-context";
import { useEarlyWords } from "@/components/use-early-words";

/** The FEA section's one name, as its tile and header write it (audit fea-screens-10; ADR-0124). */
const COUPON_WORKSPACE = workspace("fea").title;

type Entry =
  | KeptWordsEntry // said before the problem was opened again (ADR-0235), in the words it had
  | { id: number; role: "user"; text: string }
  | { id: number; role: "assistant"; kind: "text"; title?: string; body?: ReactNode; tone?: "problem" }
  | { id: number; role: "assistant"; kind: "ask"; step: LaminateStep }
  | { id: number; role: "assistant"; kind: "answer"; stamp: number }
  | { id: number; role: "assistant"; kind: "proposal"; answer: ProposalAnswer }
  // another section asked for while the problem holds work: one tap to go, the problem kept (ADR-0124)
  | { id: number; role: "assistant"; kind: "switch"; target: WorkTarget; carried: string };
const PICKED_UP = "Picked up where you left off";
type NewEntry = Entry extends infer E ? (E extends unknown ? Omit<E, "id"> : never) : never;

/** The layups offered as one click. In a laminate problem 0° runs along x, the direction of Nx (ADR-0004). */
const LAYUP_CHOICES: { notation: string; title: string }[] = [
  { notation: "[45/0/-45/90]s", title: "Quasi-isotropic" },
  { notation: "[0/90]2s", title: "Cross-ply" },
  { notation: "[45/-45]2s", title: "Angle-ply" },
  { notation: "[0]8", title: "Unidirectional, fibres along x" },
];

/** The panel on the left that holds each step's rows (ADR-0062, part 5): what a suggestion opens. */
const PANEL_OF: Record<LaminateStep, { id: string; title: string }> = {
  units: { id: "units", title: "Units" }, material: { id: "material", title: "Material" }, layup: { id: "layup", title: "Layup" },
  loads: { id: "loads", title: "Loads" }, temperature: { id: "temperature", title: "Temperature change" }, review: { id: "solve", title: "Solve" },
};

const QUESTIONS: Record<LaminateStep, { title: string; text: string }> = {
  units: { title: "Which units is the problem stated in?", text: "Pick the system. A value typed with a unit, like 10300 MPa or 0.0049 in, keeps that unit." },
  material: { title: "Which material?", text: "Pick one from the library, with its cited constants and strengths, or type the constants the problem gives, e.g. “E1 147 GPa, E2 10.3, G12 7, nu12 0.27, F1t 2280, F1c 1725, F2t 57, F2c 228, F6 76 MPa”. Without strengths no failure is predicted." },
  layup: { title: "What is the layup?", text: `Laminate notation, e.g. [0/45/-45/90]s, and the ply thickness. ${ANGLE_CONVENTION}` },
  loads: { title: "What loads does it carry?", text: "Force and moment resultants per unit width, e.g. “Nx = 100 N/mm, everything else zero”. Use 0 for loads that do not act." },
  temperature: { title: "What temperature change?", text: "The change in °C, K or °F, e.g. “cooled by 150 °C” or “ΔT = -270 °F”, and for your own material both expansion coefficients, e.g. “alpha1 = -0.9e-6 /°C, alpha2 = 27e-6 /°C”. With loads it is held while they grow to failure; alone, the change itself grows to failure." },
  review: { title: "Ready to solve", text: "Solve for the A, B and D matrices, the mid-plane strains and curvatures, every ply's stresses and first-ply failure, by classical laminate theory." },
};

function Chips({ children }: { children: ReactNode }) { return <div className="chat-chips">{children}</div>; }

function PanelLink({ step, children }: { step: LaminateStep; children: ReactNode }) {
  return <button type="button" data-panel={PANEL_OF[step].id} onClick={() => openPanel(PANEL_OF[step].id)}><SlidersHorizontal size={14} /> {children}</button>;
}

/** The laminate assistant (ADR-0060; ADR-0062, part 5): a conversation beside the panels, on the one draft they share. It offers one-click
 * choices, reads a typed line, and for anything else names the panel that asks for it; every value goes to the engine as typed. */
export function LaminateChat({ onBack, onSwitch }: {
  onBack: () => void;
  /** Opens another section with the message carried (ADR-0124): FEA, set up as a coupon when one is asked for, or CAD. */
  onSwitch?: (target: WorkTarget, carried: string) => void;
}) {
  const { apiBaseUrl, project, draft, setDraft: storeDraft, answer, solving, stamp, solve, reset, restored } = useLaminate();
  const projectRef = useRef(project);
  projectRef.current = project;
  const [entries, setEntries] = useState<Entry[]>([]);
  const [model, setModel] = useState<AssistantInfo | null>(null); // a model that reads messages, when the API has one (ADR-0088)
  const [reading, setReading] = useState(false);
  const [active, setActive] = useState<number | null>(null);
  const [input, setInput] = useState("");
  const askBox = useRef<HTMLTextAreaElement>(null);
  useEarlyWords(askBox, setInput);
  const nextId = useRef(1);
  const body = useRef<HTMLDivElement>(null);
  const draftRef = useRef(draft);
  useEffect(() => { draftRef.current = draft; }, [draft]);
  const live = useRef<{ active: number | null; entries: Entry[] }>({ active: null, entries: [] });
  useEffect(() => { live.current = { active, entries }; }, [active, entries]);
  const started = useRef(false);

  const setDraft = (next: LaminateDraft) => { draftRef.current = next; storeDraft(next); };
  const add = (...items: NewEntry[]) => {
    const made = items.map((item) => ({ ...item, id: nextId.current++ }) as Entry);
    setEntries((list) => [...list, ...made]);
    return made;
  };
  const talk = useKeptTalk<Entry>("laminate", entries, setEntries, { nextId: () => nextId.current++, restore: (e) => (e.role === "user" ? e : null), words: (e) => e.role !== "user",
    skip: (e) => e.role === "assistant" && (e.kind === "ask" || e.kind === "switch" || (e.kind === "text" && e.title === PICKED_UP)) });
  const ask = (step: LaminateStep) => { const [entry] = add({ role: "assistant", kind: "ask", step }); setActive(entry.id); };

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    // a message carried from the start screen or another section (ADR-0124): it heads the talk, and is read when it says more
    const carried = takeHandoff(tabStorage());
    if (draft.system) {
      if (carried.setUp && carried.setUp !== carried.prompt) add({ role: "user", text: carried.setUp });
      add({ role: "assistant", kind: "text", title: restored ? PICKED_UP : "The problem so far", body: <p>Here is what is still needed; the tree holds every row.</p> });
      ask(nextStep(draft));
    } else {
      if (!carried.prompt) add({ role: "user", text: carried.setUp || "Laminate response" });
      ask("units");
    }
    if (carried.prompt) send(carried.prompt);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { body.current?.scrollTo({ top: body.current.scrollHeight, behavior: "smooth" }); }, [entries, solving, reading]);

  useEffect(() => {
    if (!apiBaseUrl) return;
    let current = true;
    void assistantInfo(apiBaseUrl).then((info) => { if (current) setModel(info); });
    return () => { current = false; };
  }, [apiBaseUrl]);

  // a row typed on a panel answers the open question: move on to the next one
  useEffect(() => {
    const current = live.current.entries.find((e) => e.id === live.current.active);
    if (!current || current.role !== "assistant" || current.kind !== "ask" || current.step === "review") return;
    if (missingIn(current.step, draft).length) return;
    ask(nextStep(draft));
  }, [draft]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { if (stamp > 0) add({ role: "assistant", kind: "answer", stamp }); }, [stamp]); // eslint-disable-line react-hooks/exhaustive-deps

  function proceed(next: LaminateDraft) { ask(nextStep(next)); }

  /** Apply what a click gave, echo it, and move on. */
  function answerWith(echo: string, next: LaminateDraft) {
    setDraft(next);
    add({ role: "user", text: echo });
    proceed(next);
  }

  function startOver() {
    reset();
    setEntries([]);
    add({ role: "user", text: "New problem" });
    ask("units");
  }

  async function solveNow() {
    setActive(null);
    add({ role: "user", text: "Solve" });
    const outcome = await solve();
    if (outcome.ok) return;
    if ("errors" in outcome) add({ role: "assistant", kind: "text", tone: "problem", title: "Something is still missing", body: <ul className="chat-understood">{outcome.errors.map((e) => <li key={e}>{e}</li>)}</ul> });
    // only a refusal of the problem (422) asks to check it; an answer to another problem ran but is not shown, so it asks for a new
    // solve; an outage says the analysis did not run
    else add({ role: "assistant", kind: "text", tone: "problem", body: <p>{outcome.refused}</p>,
      title: outcome.status === 422 ? "Check the problem" : "mismatch" in outcome && outcome.mismatch ? "Solve again" : "The analysis did not run" });
  }

  /** Another section asked for (ADR-0124): opened at once with the message carried when the problem holds nothing of the engineer's,
   * asked once when it does. */
  function openSection(target: WorkTarget, text: string) {
    const carried = saysMore(text) || target !== "fea" ? text : "";
    if (!hasWork(projectRef.current)) { onSwitch?.(target, carried); return; }
    setActive(null);
    add({ role: "assistant", kind: "switch", target, carried });
  }

  /** A message that names no value: the panel on the left that asks for the next thing, and a few phrases that would be read. */
  function redirect(text: string, echoed = false) {
    const step = nextStep(draftRef.current);
    const where = PANEL_OF[step];
    add(...(echoed ? [] : [{ role: "user", text } as NewEntry]), { role: "assistant", kind: "text", title: "Pick a step in the tree, or describe one thing",
      body: <div data-testid="chat-redirect" data-panel={where.id}>
        <p>{step === "review" ? "Everything is stated: solve it under Solve, or say “solve”." : `The next thing to state is ${QUESTIONS[step].title.toLowerCase().replace(/\?$/, "")}, under the ${where.title} panel.`} Or
          type a phrase like “AS4/8552”, “E1 147 GPa, E2 10.3, G12 7, nu12 0.27”, “[0/90]2s, 0.125 mm plies” or “Nx = 100 N/mm, everything else zero”. Type “back” for {COUPON_WORKSPACE}.</p>
        <Chips><PanelLink step={step}>Open {where.title}</PanelLink>{step !== "review" ? <button type="button" onClick={() => ask(step)}>Ask me here</button> : null}</Chips>
      </div> });
  }

  function send(value = input) {
    const text = typedMessage(value);
    if (!text) return;
    setInput("");
    if (/^(start over|reset|new problem|restart)\b/i.test(text)) { startOver(); return; }
    if (/^back\b/i.test(text)) { add({ role: "user", text }); onBack(); return; }
    // FEA or CAD asked for (ADR-0124): at once when the problem holds no work, else one tap to go
    const wanted = readIntent(text);
    if (onSwitch && wanted?.start && wanted.target !== "laminate") { add({ role: "user", text }); openSection(wanted.target, text); return; }
    const current = entries.find((e) => e.id === active);
    const step = current && current.role === "assistant" && current.kind === "ask" ? current.step : nextStep(draftRef.current);
    if (/^(solve|run|go|solve it)\b/i.test(text)) {
      if (nextStep(draftRef.current) === "review") { void solveNow(); } else redirect(text);
      return;
    }
    // a key, the hidden prompt or another person's work: fixed words, never sent to a model (ADR-0139)
    const hidden = privateAsked(text);
    if (hidden) {
      add({ role: "user", text }, { role: "assistant", kind: "text", title: PRIVATE_TITLES[hidden], body: <div data-testid="chat-private">
        {(hidden === "others" ? OTHERS_LINES : ["Give the problem instead, for example “AS4/8552, [0/90]2s, Nx = 100 N/mm”."]).map((line) => <p key={line}>{line}</p>)}
      </div> });
      return;
    }
    if (model?.proposes && apiBaseUrl) { void readWithModel(text, step); return; }
    readWithPatterns(text, step);
  }

  /** The model reads the message into the rows on offer (ADR-0088); what the source guard keeps waits in a card for the engineer's tick.
   * With nothing kept, or no answer, the page's own patterns read it, as they do with no model. */
  async function readWithModel(text: string, step: LaminateStep) {
    add({ role: "user", text });
    setReading(true);
    let answer: ProposalAnswer | null = null;
    let failed: string | null = null;
    try { answer = await proposeRows(apiBaseUrl, { product: "laminate", message: text, ...laminateOffer(draftRef.current) }); }
    catch (error) { failed = error instanceof StudioError ? error.message : "the model did not answer"; }
    finally { setReading(false); }
    if (answer && (answer.proposals.length || answer.conditions.length || answer.question)) { add({ role: "assistant", kind: "proposal", answer }); return; }
    const reason = failed ?? answer?.reason;
    if (reason) { // a model that does not answer is not asked again this session: each message would wait for it and fail the same way
      setModel(null);
      if (reason === DAILY_LIMIT_REASON) // the day's cap on calls to the model (ADR-0139)
        add({ role: "assistant", kind: "text", title: "Reading simple phrases until tomorrow",
          body: <p className="chat-note" data-testid="chat-daily-limit">Today&rsquo;s free-text readings are used, so short phrases like the examples are read until midnight UTC.</p> });
      else add({ role: "assistant", kind: "text", title: "Reading simple phrases only",
        body: <p className="chat-note">Free-text reading is unavailable right now, so short phrases like the examples are read from here on. Reload to try again.</p> });
    }
    const parts = answer?.unread ?? [];
    readWithPatterns(text, step, true, parts.length ? () => notUsed(parts) : undefined);
  }

  /** What the model could not use of a message the patterns read nothing of (ADR-0088 amendment 1): the engineer's words, each with why. */
  function notUsed(parts: UnreadPart[]) {
    add({ role: "assistant", kind: "text", title: "Read, but nothing to enter",
      body: <div data-testid="chat-not-used"><UnreadList lines={unreadLines(parts)} /></div> });
  }

  /** The proposals and conditions the engineer ticked go into the draft; a condition turned on opens its panel, and the conversation moves on. */
  function applyProposals(answer: ProposalAnswer, ticked: Set<string>) {
    const before = draftRef.current;
    const conditionIds = answer.conditions.filter((c) => ticked.has(`condition:${c.id}`)).map((c) => c.id);
    const { next, notes } = laminateDraftFrom(before, answer.proposals.filter((p) => ticked.has(p.key)), conditionIds);
    if (notes.length) add({ role: "assistant", kind: "text", tone: "problem", title: "Not applied", body: <ul className="chat-understood">{notes.map((n) => <li key={n}>{n}</li>)}</ul> });
    setDraft(next);
    const opened = (next.conditions ?? []).filter((id) => !hasCondition(before, id)).map((id) => conditionOf(id)).filter((c) => !!c);
    if (opened.length) window.setTimeout(() => showPanel(opened[0]!.panel), 0);
    proceed(next);
  }

  /** The card's lines: each value with the unit it goes in with; with none written, the system's, or a block until the units are picked. */
  function proposalLines(answer: ProposalAnswer): ProposalLine[] {
    const system = answer.proposals.find((p) => p.key === "system")?.value || draftRef.current.system;
    return answer.proposals.map((p) => {
      const unit = laminateUnit(p, system);
      const needs = laminateUnitNeeded(p.key);
      const value = p.key === "library" ? libraryNameOf(p.value) : p.key === "system" ? REPORT_SYSTEMS.find((s) => s.id === p.value)?.title ?? p.value : p.value;
      return {
        id: p.key, label: p.label.split(",")[0], value, unit: unit ? printedUnit(unit) : "", quote: p.quote,
        note: needs && unit && !p.unit ? "no unit written: the system's" : undefined,
        blocked: needs && !unit ? "No unit written: pick the units the problem is stated in, then type it again." : undefined,
      };
    });
  }

  /** The message read by the page's fixed patterns (ADR-0060); `echoed` when the user's words are already in the conversation. */
  function readWithPatterns(text: string, step: LaminateStep, echoed = false, nothing?: () => void) {
    const you: NewEntry[] = echoed ? [] : [{ role: "user", text }];
    const next: LaminateDraft = { ...draftRef.current };
    const understood: string[] = [];
    const refused: string[] = [];
    const named = readSystem(text);
    if (named && (step === "units" || !next.system)) { next.system = named; understood.push(`units: ${REPORT_SYSTEMS.find((s) => s.id === named)?.title}`); }
    const system = next.system;
    if (!system) {
      add(...you, { role: "assistant", kind: "text", title: "Which units first?", body: <><p>Pick the system the problem is stated in, or name it: SI, mm and MPa, US customary or psi.</p><Chips><PanelLink step="units">Open Units</PanelLink></Chips></> });
      return;
    }
    const library = readLibraryMaterial(text);
    if (library) { next.material = { library }; understood.push(`material: ${libraryNameOf(library)}`); }
    else {
      const read = readConstants(text, system);
      refused.push(...read.refused);
      if (read.understood.length) {
        const own = next.material && "own" in next.material ? { ...next.material.own } : blankOwn();
        for (const [name, q] of Object.entries(read.constants)) (own as unknown as Record<string, Quantity | string>)[name] = q;
        next.material = { own };
        understood.push(...read.understood);
      }
    }
    const line = readLayupLine(text, system);
    refused.push(...line.refused);
    if (line.layup) { next.layup = line.layup; understood.push(...line.understood.filter((u) => u.startsWith("layup"))); }
    if (line.thickness) { next.thickness = line.thickness; understood.push(...line.understood.filter((u) => u.startsWith("ply thickness"))); }
    const loads = readLoads(text, system);
    refused.push(...loads.refused);
    if (Object.keys(loads.loads).length) {
      const merged = { ...(next.loads ?? {}), ...loads.loads } as Partial<Record<LoadName, Quantity>>;
      next.loads = loads.othersZero ? loadsWithZeros(merged, system) : LOAD_NAMES.every((n) => merged[n]) ? merged as Record<LoadName, Quantity>
        : (Object.fromEntries(LOAD_NAMES.map((n) => [n, merged[n] ?? { value: "", unit: systemUnit(system, n.startsWith("N") ? "N" : "M") }])) as Record<LoadName, Quantity>);
      understood.push(...loads.understood);
    }
    const temperature = readTemperature(text);  // a temperature change and the expansion: the condition comes with them (ADR-0087)
    if (temperature.understood.length) {
      next.conditions = Array.from(new Set([...(next.conditions ?? []), "temperature"]));
      if (temperature.delta_T) next.delta_T = temperature.delta_T;
      if (temperature.alpha1 || temperature.alpha2) {
        const blank = { value: "", unit: "1e-6/degC" };
        next.alphas = { alpha1: temperature.alpha1 ?? next.alphas?.alpha1 ?? blank, alpha2: temperature.alpha2 ?? next.alphas?.alpha2 ?? blank };
      }
      understood.push(...temperature.understood);
    }
    const offered = conditionsNamed(text, "laminate").filter((c) => !hasCondition(next, c.id));
    if (!understood.length && offered.length) {  // the words call a condition up but give no value: offer it, open nothing unasked
      add(...you, { role: "assistant", kind: "text", title: `A ${offered[0].title.toLowerCase()}?`, body: <><p>{offered[0].title}: {offered[0].detail}.</p>
        <Chips>{offered.map((c) => <button key={c.id} type="button" data-condition={c.id} onClick={() => addCondition(c.id)}><SlidersHorizontal size={14} /> Add a {c.title.toLowerCase()}</button>)}</Chips></> });
      return;
    }
    if (!understood.length) {
      if (refused.length) {
        add(...you, { role: "assistant", kind: "text", tone: "problem", title: "A unit does not fit", body: <ul className="chat-understood">{refused.map((r) => <li key={r}>{r}</li>)}</ul> });
      } else if (nothing) nothing();
      else redirect(text, echoed);
      return;
    }
    add(...you, { role: "assistant", kind: "text", title: "Got it",
      body: <><ul className="chat-understood">{understood.map((u) => <li key={u}><Check size={13} /> {u}</li>)}</ul>
        {refused.length ? <ul className="chat-understood chat-refused">{refused.map((r) => <li key={r}>{r}</li>)}</ul> : null}</> });
    setDraft(next);
    proceed(next);
  }

  /** A condition switched on from the chat (ADR-0087): its panel opens, and the conversation asks for its rows. */
  function addCondition(id: string) {
    const condition = conditionOf(id);
    if (!condition) return;
    const next = { ...draftRef.current, conditions: Array.from(new Set([...(draftRef.current.conditions ?? []), id])) };
    setDraft(next);
    window.setTimeout(() => showPanel(condition.panel), 0);
    ask(nextStep(next) === "review" ? "temperature" : nextStep(next));
  }

  function askWidget(step: LaminateStep, isLive: boolean): ReactNode {
    if (!isLive) return null;
    const system = (draft.system || "SI") as ReportUnits;
    switch (step) {
      case "units":
        return (
          <>
            <div className="chat-choice-grid">
              {REPORT_SYSTEMS.map((s) => (
                <button type="button" key={s.id} className="chat-choice" data-system={s.id} onClick={() => answerWith(s.title, { ...draftRef.current, system: s.id })}>
                  <strong>{s.title}</strong><span>{s.detail}</span>
                </button>
              ))}
            </div>
            <Chips><button type="button" onClick={onBack}><ArrowLeft size={14} /> Back to {COUPON_WORKSPACE}</button></Chips>
          </>
        );
      case "material":
        return (
          <>
            <Chips>
              {COMMON_MATERIALS.map((id) => libraryChoice(id)).filter((m) => m !== undefined).map((m) => (
                <button type="button" key={m.value} onClick={() => answerWith(libraryNameOf(m.value), { ...draftRef.current, material: { library: m.value } })}><Layers3 size={14} /> {libraryNameOf(m.value)}</button>
              ))}
            </Chips>
            <div className="chat-inline">
              <select aria-label="Another library material" defaultValue="" onChange={(e) => e.target.value && answerWith(libraryNameOf(e.target.value), { ...draftRef.current, material: { library: e.target.value } })}>
                <option value="">Another library material…</option>
                {LIBRARY_MATERIALS.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
              </select>
            </div>
            <Chips><PanelLink step="material">Enter my own constants</PanelLink></Chips>
          </>
        );
      case "layup":
        return (
          <>
            <Chips>
              {LAYUP_CHOICES.map((c) => (
                <button type="button" key={c.notation} onClick={() => {
                  const line = readLayupLine(c.notation, system);
                  if (line.layup) answerWith(c.notation, { ...draftRef.current, layup: line.layup });
                }}><Layers3 size={14} /> {c.title} <code>{c.notation}</code></button>
              ))}
            </Chips>
            <Chips><PanelLink step="layup">Open Layup</PanelLink></Chips>
          </>
        );
      case "loads": {
        const chip = loadChip(system);
        return (
          <>
            <Chips>
              <button type="button" onClick={() => answerWith(`${chip.name} = ${chip.quantity.value} ${printedUnit(chip.quantity.unit)}, the rest zero`,
                { ...draftRef.current, loads: loadsWithZeros({ [chip.name]: chip.quantity }, system) })}>
                Set {chip.name} = {chip.quantity.value} {printedUnit(chip.quantity.unit)} and the rest to zero</button>
              <PanelLink step="loads">Enter all six loads</PanelLink>
            </Chips>
          </>
        );
      }
      case "temperature":
        return (
          <>
            <TemperatureFields draft={draft} system={system} disabled={solving} onChange={(patch) => setDraft({ ...draftRef.current, ...patch })} />
            <Chips><PanelLink step="temperature">Open Temperature change</PanelLink></Chips>
          </>
        );
      case "review": {
        const lines = problemLines(draft);
        return (
          <div className="lam-review" data-testid="laminate-review">
            <dl className="studio-summary">{lines.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v || "–"}</dd></div>)}</dl>
            <p className="chat-note">Tsai-Wu&apos;s f₁₂* and maximum strain are options under Solve.</p>
            <div className="chat-actions">
              <button type="button" className="chat-primary" data-testid="laminate-solve" onClick={() => void solveNow()} disabled={solving}><Play size={14} /> Solve</button>
              <button type="button" className="chat-secondary" onClick={() => ask("material")}>Change the material</button>
              <button type="button" className="chat-secondary" onClick={() => ask("layup")}>Change the layup</button>
              <button type="button" className="chat-secondary" onClick={() => ask("loads")}>Change the loads</button>
            </div>
          </div>
        );
      }
    }
  }

  function answerMessage(entryStamp: number): ReactNode {
    if (!answer || entryStamp !== stamp) return <p className="chat-note">An earlier answer; the problem has changed since.</p>;
    return (
      <div data-testid="laminate-answer">
        <h4>Solved</h4>
        <p>Results are under the stack.</p>
        <Chips>
          <button type="button" onClick={() => ask("loads")}>Change the loads</button>
          <button type="button" onClick={() => ask("layup")}>Change the layup</button>
          <button type="button" onClick={() => ask("material")}>Try another material</button>
          <button type="button" onClick={startOver}><RotateCcw size={14} /> Start a new problem</button>
        </Chips>
      </div>
    );
  }

  function render(entry: Entry): ReactNode {
    if (entry.role === "kept") return <KeptEntryView key={entry.id} kept={entry.kept} />;
    if (entry.role === "user") return <div className="chat-user" key={entry.id} data-entry={entry.id}>{entry.text}</div>;
    let content: ReactNode;
    if (entry.kind === "ask") {
      const q = QUESTIONS[entry.step];
      const isLive = entry.id === active && !solving;
      content = <div data-step={entry.step} data-testid={isLive ? "chat-question" : undefined}><h4>{q.title}</h4>{isLive ? <p>{q.text}</p> : null}{askWidget(entry.step, isLive)}</div>;
    } else if (entry.kind === "text") content = <div className={entry.tone === "problem" ? "chat-problem" : undefined}>{entry.title ? <h4>{entry.title}</h4> : null}{entry.body}</div>;
    else if (entry.kind === "proposal") {
      content = <ProposalCard lines={proposalLines(entry.answer)} conditions={entry.answer.conditions} question={entry.answer.question}
        dropped={entry.answer.dropped} unread={unreadLines(entry.answer.unread)} onApply={(ticked) => applyProposals(entry.answer, ticked)} />;
    } else if (entry.kind === "switch") {
      content = <SwitchAsk target={entry.target} kept="laminate" onGo={() => onSwitch?.(entry.target, entry.carried)}
        onStay={() => add({ role: "assistant", kind: "text", title: "Staying here", body: <p>Your laminate is as it was.</p> })} />;
    } else content = answerMessage(entry.stamp);
    return (
      <div className="chat-assistant" key={entry.id} data-entry={entry.id}>
        <span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span>
        <div>{content}</div>
      </div>
    );
  }

  return (
    <section className="chat-pane" aria-label="Laminate assistant" data-testid="laminate-chat" ref={talk}>
      <div className="chat-pane-top">
        <span><span className="status-dot" /> Laminate assistant</span>
        <span>
          <Slot name="tools" here><button type="button" className="icon-button cv-tool" aria-label="Start a new problem" title="Start a new problem" onClick={startOver}><RotateCcw size={16} /></button></Slot>
        </span>
      </div>
      <div className="chat-scroll" ref={body} aria-live="polite" aria-relevant="additions">
        {entries.map(render)}
        {reading ? <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span><div><p className="chat-typing" data-testid="chat-reading">Reading your message…</p></div></div> : null}
        {solving ? <div className="chat-assistant"><span className="message-avatar" aria-hidden="true"><MessagesSquare size={15} /></span><div><p className="chat-typing">Solving the stack…</p></div></div> : null}
      </div>
      <form className="chat-composer chat-studio-composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
        <textarea ref={askBox} aria-label="Message the laminate assistant" rows={2} maxLength={MAX_MESSAGE} value={input} onChange={(e) => setInput(e.target.value)}
          placeholder="State the problem or change one thing, e.g. “[0/90]2s, 0.125 mm plies” or “Nx = 100 N/mm, everything else zero”"
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
        <div className="composer-footer">
          <span className="chat-note">Enter to send · “solve” · “new problem” · “back”</span>
          <button className="send-button" type="submit" disabled={!input.trim()} aria-label="Send message"><ArrowUp size={18} /></button>
        </div>
      </form>
    </section>
  );
}
