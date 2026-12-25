"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { Check, CircleQuestionMark, House, PanelLeft, PanelRight, Plus, X } from "lucide-react";
import { WORKSPACE_ROOT } from "@/lib/workspaces";
import { CanvasSlotsProvider, type CanvasSlots, type FreeArea, type SlotName } from "./canvas-slots";
import { PANEL_EVENT } from "./panels/step-panel";
import { Earlier } from "./earlier";
import { ChatTop, TalkView, useChatView, ViewSwitch } from "./view-switch";
import type { WorkViews } from "@/lib/work-view";

/** One of the project's stages under its name in the card (ADR-0134 amendment 1): Set up, Mesh, Solve, Results, each done, under way or
 * still to do. */
export type Stage = { label: string; state: "done" | "now" | "todo" };

const NARROW = "(max-width: 899px)";
const sameFree = (a: FreeArea | null, b: FreeArea) => !!a && a.left === b.left && a.right === b.right && a.top === b.top && a.bottom === b.bottom;

/** The height the axes take in the corner of the stage, in pixels. */
const AXES_ROOM = 96;

const typing = (target: EventTarget | null) => {
  const el = target as HTMLElement | null;
  return !!el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));
};

/** The one frame of every workspace page (ADR-0227 amendments 2 and 3), as the mockup the founder chose for the chat-first workspace draws
 * it: a bar across the top with the work's name and its views, the model tree on the left as rows, the model with its key and its tools
 * over it, the answer and its graph in a band under it (on a CAD page in a card over it), the conversation on the right, the units at the
 * foot. A stage puts its parts into these places through slots (`canvas-slots.tsx`), and the model is framed in the part of its area they
 * leave clear. T opens and closes the tree, / puts the cursor in the chat, Esc closes the details. Below 900 px the model is on top and one
 * of the chat, the results and the tree is under it, picked by three tabs.
 * As its conversation (ADR-0124 amendment 4) the same chat fills the page, with the earlier ones on its left and the views over it; the
 * model, its tree and its answer stay as they are behind it. */
export function CanvasShell({ title, kind, tree, stage, assistant, status, stages = [], results = false, blank = false, report = null,
  badge = null, files = null, foot = null, note = null, views }: {
  title: ReactNode; kind: string; tree: ReactNode; stage: ReactNode; assistant: ReactNode;
  /** the work's views: Chat, CAD and FEA at the top of the page */
  views: WorkViews;
  /** what the project is at, as a short badge beside its name in the top bar */
  badge?: ReactNode;
  /** the project's files, at the foot of the model tree */
  files?: ReactNode;
  /** the right of the status line at the window's foot, such as the units */
  foot?: ReactNode;
  /** the left of that line, in a sentence: how the page works its answer and whether it is kept */
  note?: ReactNode;
  /** the project's report open in the middle, over the model and its card, between the tree and the chat (ADR-0192, slice 4d); it draws
   * nothing while none is open */
  report?: ReactNode;
  /** the project's stages, ticked as they are done (ADR-0134 amendment 1) */
  stages?: readonly Stage[];
  /** under the project's name in the card: what the project is at, before the stage's own stages */
  status?: ReactNode;
  /** whether a run's results are shown: on a narrow screen their first showing brings them up */
  results?: boolean;
  /** a project not set up yet: its tree asks the first question, so a narrow screen opens on it */
  blank?: boolean;
}) {
  // open as the page is built, so the browser's first drawing matches it; a narrow screen closes it before the first paint, except on a
  // project not set up yet, whose first question (what is analysed) is in the tree
  const [treeOpen, setTreeOpen] = useState(true);
  const [chatView, showChat] = useChatView(true);
  const { here } = views;
  const [side, setSide] = useState(false); // on a narrow screen the earlier conversations open over the chat
  const [unfolded, setAssistantOpen] = useState(true);
  const assistantOpen = unfolded || chatView;
  // on a narrow screen the card and the chat are one sheet at the model's foot: the chat while a project is set up, the card from the
  // first results (ADR-0134); on a wide one both show and this changes nothing
  const [sheet, setSheet] = useState<"card" | "chat">("chat");
  const [details, setDetails] = useState(false);
  const [help, setHelp] = useState(false); // the long words about the tree's values, folded away until asked for
  const treeRoot = useRef<HTMLElement>(null);
  const [places, setPlaces] = useState<Partial<Record<SlotName, HTMLElement | null>>>({});
  const refs = useMemo(() => {
    // one ref callback per place, kept for the page's life: a new one at every drawing would empty and fill the place each time
    const made: Partial<Record<SlotName, (el: HTMLElement | null) => void>> = {};
    const at = (name: SlotName) => (made[name] ??= (el: HTMLElement | null) => setPlaces((p) => (p[name] === el ? p : { ...p, [name]: el })));
    return { at, project: at("project"), view: at("view"), answer: at("answer"), details: at("details"), over: at("over"), chart: at("chart"), tools: at("tools") };
  }, []);
  const shell = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLElement>(null);
  const [free, setFree] = useState<FreeArea | null>(null);

  // on a narrow screen the tree covers the page: closed from the start unless the project is blank, and closed once the project is set up
  const wasBlank = useRef(blank);
  useLayoutEffect(() => {
    if (window.matchMedia("(max-width: 899px)").matches && !blank) setTreeOpen(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, as the page first shows
  }, []);
  useEffect(() => {
    if (wasBlank.current && !blank && window.matchMedia("(max-width: 899px)").matches) setTreeOpen(false);
    wasBlank.current = blank;
  }, [blank]);

  // the first results are brought up on a narrow screen, where the tree or the chat is in their place; beside the model they show anyway
  const hadResults = useRef(results);
  useEffect(() => {
    if (results && !hadResults.current) {
      setSheet("card");
      if (window.matchMedia(NARROW).matches) setTreeOpen(false);
    }
    if (!results) setDetails(false);
    hadResults.current = results;
  }, [results]);

  // the part of its area the model is framed in, clear of what is over it (ADR-0134 amendment 1): measured as the window, the band or the
  // tree change size, and given to the scene (its camera) and to the page (its CSS) alike
  useLayoutEffect(() => {
    const root = shell.current;
    if (!root || chatView) return; // the model is behind the conversation: framed again when it shows
    const measure = () => {
      const stageBox = root.querySelector<HTMLElement>(".cv-stage")?.getBoundingClientRect();
      if (!stageBox) return;
      const tools = root.querySelector<HTMLElement>(".cv-view .st-tools")?.getBoundingClientRect(), below = tools?.height ? Math.round(tools.bottom - stageBox.top + 8) : 8;
      // the panels are beside the model: only its tools and its key are over it, at its top left, and at its top right a CAD page's card or
      // a study's parameters; a narrow screen has room beside a narrow key only
      const key = [...root.querySelectorAll<HTMLElement>(".cv-view .st-key, .cv-stage .st-key")].map((e) => e.getBoundingClientRect()).find((b) => b.width > 0);
      const over = here === "cad" ? card.current?.getBoundingClientRect() : root.querySelector<HTMLElement>(".cv-over .part-params")?.getBoundingClientRect();
      const wide = stageBox.width >= 640, narrow = window.matchMedia(NARROW).matches, foot = root.querySelector<HTMLElement>(".cv-stage .st-sliders")?.getBoundingClientRect();
      // at its foot, the sliders, and on a narrow screen what the colours are of over them
      const words = foot?.height && narrow ? root.querySelector<HTMLElement>(".cv-stage .studio-scene-key")?.getBoundingClientRect() : undefined;
      const feet = foot?.height ? Math.round(stageBox.bottom - Math.min(foot.top, words?.height ? words.top : foot.top)) : 0;
      const next: FreeArea = narrow ? { left: key?.width && key.width < 0.3 * stageBox.width ? Math.round(key.right - stageBox.left + 6) : 8, right: 8, top: below, bottom: feet + 8 }
        : { left: key?.width && key.width < 0.4 * stageBox.width ? Math.round(key.right - stageBox.left + 16) : 16, right: over?.width && wide ? Math.round(stageBox.right - over.left + 16) : 16,
          top: Math.max(24, below), bottom: Math.max(28, feet + 10) };
      (["left", "right", "top", "bottom"] as const).forEach((edge) => root.style.setProperty(`--free-${edge[0]}`, `${next[edge]}px`));
      // the axes stand in the corner of the stage under the key, or beside a key that reaches down to them
      const under = !key?.width || key.bottom + AXES_ROOM < stageBox.bottom - next.bottom;
      root.style.setProperty("--axes-l", `${under ? 16 : narrow ? -200 : next.left}px`); // on a narrow screen there is no room beside it
      root.style.setProperty("--feet-l", `${foot && key?.width && !narrow && key.bottom + 6 > foot.top ? next.left - 6 : 14}px`); // the sliders, the same
      setFree((before) => (sameFree(before, next) ? before : next));
    };
    measure();
    const watch = new ResizeObserver(measure);
    [root, card.current, treeRoot.current].forEach((el) => { if (el) watch.observe(el); });
    // a key comes with a result and goes with it: it is followed from when it is drawn
    const stage = root.querySelector(".cv-stage"), followed = new Set<Element>();
    const follow = () => {
      const now = stage ? [...stage.querySelectorAll(".cv-view, .st-tools, .st-key, .st-sliders, .studio-scene-key")] : [];
      followed.forEach((el) => { if (!now.includes(el)) { watch.unobserve(el); followed.delete(el); measure(); } });
      now.forEach((el) => { if (!followed.has(el)) { followed.add(el); watch.observe(el); } });
    };
    follow();
    const drawn = new MutationObserver(follow);
    if (stage) drawn.observe(stage, { childList: true, subtree: true });
    return () => { watch.disconnect(); drawn.disconnect(); };
  }, [treeOpen, assistantOpen, chatView, here]);

  const toggleTree = useCallback((open?: boolean) => {
    setTreeOpen((o) => (open === undefined ? !o : open));
  }, []);

  // a panel the assistant or a link opens (step-panel.tsx) opens the tree first, so the engineer sees which tab changed
  useEffect(() => {
    const onPanel = (event: Event) => {
      const id = (event as CustomEvent<string>).detail;
      setTreeOpen(true);
      window.requestAnimationFrame(() => document.getElementById(`panel-${id}`)?.scrollIntoView({ block: "nearest" }));
    };
    window.addEventListener(PANEL_EVENT, onPanel);
    return () => window.removeEventListener(PANEL_EVENT, onPanel);
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
      if (chatView && event.key !== "/") return; // the tree and the details are the model's
      if (event.key === "Escape") {
        if (details) { setDetails(false); event.preventDefault(); return; }
        // the tree is a panel of the page, not one over it: Esc leaves it, except on a narrow screen, where it is in the model's answer's place
        if (treeOpen && !typing(event.target) && window.matchMedia(NARROW).matches) { toggleTree(false); event.preventDefault(); }
        return;
      }
      if (typing(event.target)) return;
      if (event.key === "t" || event.key === "T") { event.preventDefault(); toggleTree(); }
      else if (event.key === "/") {
        event.preventDefault();
        setAssistantOpen(true);
        setSheet("chat");
        window.requestAnimationFrame(() => document.querySelector<HTMLTextAreaElement>("#ws-assistant textarea")?.focus());
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [details, treeOpen, toggleTree, chatView]);

  const slots = useMemo<CanvasSlots>(() => ({ places, register: refs.at, details, setDetails, free }), [places, refs, details, free]);
  const toModel = () => showChat(false);
  const other = (view: "cad" | "fea") => (here === view ? toModel : here === "both" || here === "laminate" ? undefined : views[view]);
  const viewSwitch = <ViewSwitch view={chatView ? "chat" : here} chat={() => showChat(true)} cad={other("cad")} fea={other("fea")} both={here === "both" ? toModel : undefined} laminate={here === "laminate" ? toModel : undefined} />;
  const chatTop = chatView ? <ChatTop title={title} views={viewSwitch} side={side} onSide={setSide} /> : null;
  const earlier = chatView ? <Earlier apiBaseUrl={views.apiBaseUrl} current={views.current} /> : null;
  const stageList = stages.length ? (
    <ol className="cv-stages" aria-label="Stages" data-testid="cv-stages">
      {stages.map((st) => (
        <li key={st.label} data-state={st.state}>
          <span className="cv-stage-mark" aria-hidden="true">{st.state === "done" ? <Check size={10} strokeWidth={3} /> : null}</span>
          {st.label}<span className="sr-only">{st.state === "done" ? ", done" : st.state === "now" ? ", under way" : ", to do"}</span>
        </li>
      ))}
    </ol>
  ) : null;
  const detailsBox = (
    <div className="cv-details" id="ws-details" hidden={!details} data-testid="ws-details" role="region" aria-label="Details">
      <div className="cv-details-top">
        <span>Details</span>
        <button type="button" className="icon-button" onClick={() => setDetails(false)} title="Close the details (Esc)" data-testid="details-close">
          <X size={15} aria-hidden={true} /><span className="sr-only">Close the details</span>
        </button>
      </div>
      <div className="cv-details-body" ref={refs.details} />
    </div>
  );
  const under = treeOpen ? "tree" : sheet;
  const pick = (next: "card" | "chat" | "tree") => {
    if (next === "tree") { toggleTree(true); return; }
    if (window.matchMedia(NARROW).matches) setTreeOpen(false);
    if (next === "chat") setAssistantOpen(true);
    setSheet(next);
  };
  return (
    <TalkView.Provider value={chatView}><CanvasSlotsProvider value={slots}>
      <div ref={shell} className={`ws-shell cv-shell${chatView ? "" : " cv-work"}`} data-page={here} data-view={chatView ? "chat" : "model"} data-side={side ? "open" : "closed"} data-tree={treeOpen ? "open" : "closed"}
        data-assistant={assistantOpen ? "open" : "closed"} data-under={under} data-details={details ? "open" : "closed"} data-results={results} data-testid="workspace-shell">
        {chatTop}{earlier}
        {chatView ? null : <header className="cv-top" data-testid="cv-top">
          <div className="cv-top-l">
            <button type="button" className="cv-top-icon cv-top-tree" aria-expanded={treeOpen} aria-controls="ws-rail" onClick={() => toggleTree()} data-testid="tree-toggle"
              title={treeOpen ? "Close the model tree (T)" : "Open the model tree (T)"}>
              <PanelLeft size={17} aria-hidden={true} /><span className="sr-only">{treeOpen ? "Close the model tree" : "Open the model tree"}</span>
            </button>
            <Link className="wordmark cv-brand" href={WORKSPACE_ROOT} aria-label="All projects" title="All projects" data-testid="cv-brand">
              <span className="brand-mark" aria-hidden="true" /><span className="brand-name" aria-hidden="true">Anisotropy</span>
            </Link>
            <span className="cv-crumb-sep" aria-hidden="true">/</span>
            <div className="ws-title cv-title">{title}</div>
            {badge ? <span className="cv-badge" data-testid="cv-badge">{badge}</span> : null}
          </div>
          {viewSwitch}
          <div className="cv-top-r">
            <div className="cv-tools cv-slot" ref={refs.tools} />
            <Link className="cv-top-icon cv-new" href={WORKSPACE_ROOT} title="New conversation"><Plus size={17} aria-hidden={true} /><span className="sr-only">New conversation</span></Link>
            <button type="button" className="cv-top-icon cv-top-chat" aria-expanded={assistantOpen} aria-controls="ws-assistant" onClick={() => setAssistantOpen((o) => !o)}
              data-testid="assistant-toggle" title={assistantOpen ? "Hide the chat" : "Show the chat"}>
              <PanelRight size={17} aria-hidden={true} /><span className="sr-only">{assistantOpen ? "Hide the chat" : "Show the chat"}</span>
            </button>
            <Link className="cv-top-icon cv-home" href="/" title="Back to website" data-testid="cv-home"><House size={16} aria-hidden={true} /><span className="sr-only">Back to website</span></Link>
          </div>
        </header>}

        <aside ref={treeRoot} className="cv-tree ws-rail" id="ws-rail" aria-label="Model tree" data-testid="ws-rail" data-help={help} hidden={!treeOpen}>
          <div className="cv-tree-top"><span>Model</span><p className="cv-kind" data-testid="cv-kind"><span>{kind}</span></p>
            <button type="button" className="cv-top-icon cv-tree-help" aria-pressed={help} onClick={() => setHelp((h) => !h)} title={help ? "Hide what the values are" : "Say what the values are"} data-testid="tree-help">
              <CircleQuestionMark size={15} aria-hidden={true} /><span className="sr-only">Say what the values are</span>
            </button>
          </div>
          <div className="cv-tree-body">{tree}<p className="cv-tree-foot">Change a value here, or say it in the chat.</p></div>
          {files ? <section className="cv-files" aria-label="Files" data-testid="cv-files"><p className="cv-files-head">Files</p>{files}</section> : null}
        </aside>

        <section className="cv-stage ws-stage" aria-label="Model" data-testid="ws-stage">
          {stage}
          <div className="cv-over" ref={refs.over} />
          <div className="cv-view cv-slot" ref={refs.view} />
        </section>

        {report}

        <div className="cv-sheet" data-sheet={sheet} data-testid="ws-sheet">
          <div className="cv-sheet-tabs" role="group" aria-label="Under the model">
            <button type="button" aria-pressed={under === "chat"} onClick={() => pick("chat")} data-testid="sheet-chat">Chat</button>
            <button type="button" aria-pressed={under === "card"} onClick={() => pick("card")} data-testid="sheet-card">{here === "cad" ? "Shape" : results ? "Results" : "Project"}</button>
            <button type="button" aria-pressed={under === "tree"} onClick={() => pick("tree")} data-testid="sheet-tree">Model</button>
          </div>
          <section ref={card} className="cv-card" aria-label="Project and results" data-testid="ws-card">
            <div className="cv-card-grid">
              <div className="cv-col cv-said">
                <div className="cv-answer cv-slot" ref={refs.answer} />
                <div className="cv-project">
                  <div className="cv-slot" ref={refs.project} />
                  {stageList}
                  <div className="cv-status-row" data-foot={note ? "true" : "false"}>{status}</div>
                </div>
              </div>
              <div className="cv-col cv-chart cv-slot" ref={refs.chart} />
            </div>
            {detailsBox}
          </section>
          {assistantOpen ? <aside className="cv-chat ws-assistant" id="ws-assistant" aria-label="Assistant" data-testid="ws-assistant">{assistant}</aside> : null}
        </div>

        <footer className="cv-foot" data-testid="cv-foot">
          <span className="cv-foot-hint">{note ? <span className="cv-foot-note" aria-hidden="true" data-testid="cv-foot-note">{note}</span> : "T opens and closes the model tree · / writes in the chat"}</span>
          {foot ? <span className="cv-foot-r">{foot}</span> : null}
        </footer>
      </div>
    </CanvasSlotsProvider></TalkView.Provider>
  );
}
