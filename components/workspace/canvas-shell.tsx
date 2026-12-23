"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ComponentType, type ReactNode } from "react";
import Link from "next/link";
import {
  Anchor, ArrowDownToLine, Bandage, Blend, Box, ChartColumn, Check, CircleDashed, CircleQuestionMark, ClipboardCheck, Droplet, FileText, FlaskConical, Footprints, Gauge, Grid3x3,
  History, House, Layers, LayoutGrid, LayoutTemplate, ListTree, MessagesSquare, Puzzle, PanelLeft, PanelRight, PanelRightClose, PanelTop, Plane, Play, Plus, Ruler, Shapes, SlidersHorizontal, SquareDashed, Tag, Wind, X,
} from "lucide-react";
import { WORKSPACE_ROOT } from "@/lib/workspaces";
import { CanvasSlotsProvider, type CanvasSlots, type FreeArea, type SlotName } from "./canvas-slots";
import { PANEL_EVENT } from "./panels/step-panel";
import { Earlier } from "./earlier";
import { ChatTop, TalkView, useChatView, ViewSwitch } from "./view-switch";
import type { WorkViews } from "@/lib/work-view";

/** The icon of each tab of a model tree on the icon rail (ADR-0111 amendment 3), by its id without the wing's `wing-`, the repair's
 * `repair-` or the part's `part-` prefix; a tab not listed takes the plain square. */
const TAB_ICONS: Record<string, ComponentType<{ size?: number; "aria-hidden"?: boolean }>> = {
  test: FlaskConical, project: Tag, geometry: Ruler, material: Shapes, layup: Layers, step: Footprints, conditions: Anchor, loads: ArrowDownToLine,
  mesh: Grid3x3, validate: ClipboardCheck, run: Play, solve: Play, outputs: ChartColumn, results: ChartColumn, history: History, advanced: SlidersHorizontal,
  wing: Plane, aero: Wind, supports: Anchor, fe: Grid3x3, shape: Box,
  repair: Bandage, laminate: Layers, damage: CircleDashed, patch: Blend, cover: PanelTop, adhesive: Droplet, report: FileText,
  template: LayoutTemplate, sizes: Ruler, features: Puzzle, zones: LayoutGrid, // the CAD page's tree (ADR-0149)
  criterion: Gauge, // the part's tree (ADR-0172)
};
const iconOf = (id: string) => TAB_ICONS[id] ?? TAB_ICONS[id.replace(/^(wing|repair|part)-/, "")] ?? SquareDashed;

export type TreeTab = { id: string; title: string; state?: string };
/** One of the project's stages under its name in the card (ADR-0134 amendment 1): Set up, Mesh, Solve, Results, each done, under way or
 * still to do. */
export type Stage = { label: string; state: "done" | "now" | "todo" };

const NARROW = "(max-width: 899px)";
const sameFree = (a: FreeArea | null, b: FreeArea) => !!a && a.left === b.left && a.right === b.right && a.top === b.top && a.bottom === b.bottom;

/** The tabs of the tree as drawn: every step panel at the tree's top level, its title and its checklist state. */
function readTabs(root: HTMLElement): TreeTab[] {
  return [...root.querySelectorAll<HTMLDetailsElement>("details.ws-panel[id^='panel-']")]
    .filter((panel) => !panel.parentElement?.closest("details.ws-panel"))
    .map((panel) => ({
      id: panel.id.slice("panel-".length),
      title: panel.querySelector(":scope > summary .ws-panel-title")?.textContent?.trim() || panel.id.slice("panel-".length),
      state: panel.dataset.state ?? "none",
    }));
}

const typing = (target: EventTarget | null) => {
  const el = target as HTMLElement | null;
  return !!el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));
};

/** The FEA workspace in layout D (ADR-0134 and its amendment 1): the model across the whole window, with the logo, an icon rail that opens
 * the model tree as a flyout (ADR-0111 amendment 3), the assistant full height on the right and a results card under the model floating over
 * it. The card holds the project with its stages, the legend with the View menu, and the short answer; a stage puts its parts into it
 * through slots (`canvas-slots.tsx`), and the model is framed in the part of the window the floating panels leave clear. The tree is open
 * while a project is set up and closes once when `results` first turns true; the engineer's own opening or closing stands after that. T
 * opens and closes the tree, / puts the cursor in the chat, Esc closes the details and then the tree. Below 900 px the card and the chat are
 * one sheet under the model, switched between by two buttons; the tree opens over the page.
 * As its conversation (ADR-0124 amendment 4) the same chat fills the page, with the earlier ones on its left and Chat, CAD and FEA over it;
 * the model, its tree and its card stay as they are behind it. */
export function CanvasShell({ title, kind, tree, stage, assistant, status, stages = [], results = false, keepTree = false, blankTabs = [], report = null,
  layout = "float", badge = null, files = null, foot = null, note = null, views }: {
  title: ReactNode; kind: string; tree: ReactNode; stage: ReactNode; assistant: ReactNode;
  /** floating panels over the whole window (layout D, ADR-0134), or the docked frame of the chat-first workspace (ADR-0227 amendment 2) */
  layout?: "float" | "docked";
  /** the work's views: Chat, CAD and FEA at the top of the page */
  views: WorkViews;
  /** docked only: what the project is at, as a short badge beside its name in the top bar */
  badge?: ReactNode;
  /** docked only: the project's files, at the foot of the model tree */
  files?: ReactNode;
  /** docked only: the right of the status line at the window's foot, such as the units */
  foot?: ReactNode;
  /** docked only: the left of that line, in a sentence: how the page works its answer and whether it is kept */
  note?: ReactNode;
  /** the project's report open in the middle, over the model and its card, between the tree and the chat (ADR-0192, slice 4d); it draws
   * nothing while none is open */
  report?: ReactNode;
  /** the project's stages, ticked as they are done (ADR-0134 amendment 1) */
  stages?: readonly Stage[];
  /** under the project's name in the card: what the project is at, before the stage's own stages */
  status?: ReactNode;
  /** whether a run's results are shown: their first showing closes the tree once */
  results?: boolean;
  /** a project worked again on every change (the wing): on a wide screen its first results leave the tree open */
  keepTree?: boolean;
  /** the tabs the rail shows while the tree draws none (a project not set up yet) */
  blankTabs?: readonly TreeTab[];
}) {
  // open as the page is built, so the browser's first drawing matches it; a narrow screen closes it before the first paint, except on a
  // project not set up yet, whose first question (what is analysed) is in the tree
  const [treeOpen, setTreeOpen] = useState(true);
  const blank = blankTabs.length > 0;
  const docked = layout === "docked";
  const [chatView, showChat] = useChatView(true);
  const { here } = views;
  const [side, setSide] = useState(false); // on a narrow screen the earlier conversations open over the chat
  const [unfolded, setAssistantOpen] = useState(true);
  const assistantOpen = unfolded || chatView;
  // on a narrow screen the card and the chat are one sheet at the model's foot: the chat while a project is set up, the card from the
  // first results (ADR-0134); on a wide one both show and this changes nothing
  const [sheet, setSheet] = useState<"card" | "chat">("chat");
  const [details, setDetails] = useState(false);
  const [help, setHelp] = useState(false); // docked: the long words about the tree's values, folded away until asked for
  const [tabs, setTabs] = useState<TreeTab[]>([]);
  const [active, setActive] = useState<string | null>(null);
  const touched = useRef(false); // the engineer opened or closed the tree: no longer closed for them
  const treeRoot = useRef<HTMLElement>(null);
  const [places, setPlaces] = useState<Partial<Record<SlotName, HTMLElement | null>>>({});
  const refs = useMemo(() => {
    // one ref callback per place, kept for the page's life: a new one at every drawing would empty and fill the place each time
    const made: Partial<Record<SlotName, (el: HTMLElement | null) => void>> = {};
    const at = (name: SlotName) => (made[name] ??= (el: HTMLElement | null) => setPlaces((p) => (p[name] === el ? p : { ...p, [name]: el })));
    return { at, project: at("project"), view: at("view"), answer: at("answer"), details: at("details"), over: at("over"), chart: at("chart"), tools: at("tools") };
  }, []);
  const shell = useRef<HTMLDivElement>(null);
  const rail = useRef<HTMLElement>(null);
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

  // the tree's first results close it once, unless the engineer has opened or closed it themselves; on a narrow screen, where the tree
  // covers the page, they close it whoever opened it, so the results are seen
  const hadResults = useRef(results);
  useEffect(() => {
    const narrow = window.matchMedia("(max-width: 899px)").matches;
    if (results && !hadResults.current && ((!touched.current && !keepTree) || narrow)) setTreeOpen(false);
    if (results && !hadResults.current) setSheet("card");
    if (!results) setDetails(false);
    hadResults.current = results;
  }, [results, keepTree]);

  // the part of the window the model is framed in, clear of the panels floating over it (ADR-0134 amendment 1): measured as the window,
  // the card or the tree change size, and given to the scene (its camera) and to the page (its CSS) alike
  useLayoutEffect(() => {
    const root = shell.current;
    if (!root || chatView) return; // the model is behind the conversation: framed again when it shows
    const measure = () => {
      const stageBox = root.querySelector<HTMLElement>(".cv-stage")?.getBoundingClientRect();
      if (!stageBox) return;
      let next: FreeArea;
      // narrow: under layout D's floating logo, or under the docked bar, which takes no room from the model
      const tools = root.querySelector<HTMLElement>(".cv-view .st-tools")?.getBoundingClientRect(), below = tools?.height ? Math.round(tools.bottom - stageBox.top + 8) : 8;
      if (window.matchMedia(NARROW).matches) next = { left: 8, right: 8, top: docked ? below : 52, bottom: 8 };
      else if (docked) { // the panels are beside the model: only its tools and its key are over it, at its top left, and on a CAD page its card, at its top right
        const key = root.querySelector<HTMLElement>(".cv-view .st-key")?.getBoundingClientRect();
        const over = here === "cad" ? card.current?.getBoundingClientRect() : undefined, wide = stageBox.width >= 640;
        next = { left: key?.width && wide ? Math.round(key.right - stageBox.left + 16) : 16, right: over?.width && wide ? Math.round(stageBox.right - over.left + 16) : 16,
          top: Math.max(24, below), bottom: 28 };
      }
      else {
        const side = (treeOpen ? treeRoot.current : rail.current)?.getBoundingClientRect();
        const chat = root.querySelector<HTMLElement>(".cv-chat, .cv-chat-show")?.getBoundingClientRect();
        const under = card.current?.getBoundingClientRect();
        next = {
          left: Math.round(side ? side.right - stageBox.left + 24 : 24),
          right: Math.round(chat ? stageBox.right - chat.left + 24 : 24),
          top: 64,
          bottom: Math.round(under ? stageBox.bottom - under.top + 16 : 24),
        };
      }
      (["left", "right", "top", "bottom"] as const).forEach((edge) => root.style.setProperty(`--free-${edge[0]}`, `${next[edge]}px`));
      setFree((before) => (sameFree(before, next) ? before : next));
    };
    measure();
    const watch = new ResizeObserver(measure);
    [root, card.current, treeRoot.current, docked ? root.querySelector(".cv-stage > .cv-view") : null].forEach((el) => { if (el) watch.observe(el); });
    return () => watch.disconnect();
  }, [treeOpen, assistantOpen, docked, chatView, here]);

  // the rail's buttons follow the tree as drawn: its panels, their titles and their states
  useEffect(() => {
    const root = treeRoot.current;
    if (!root) return;
    const read = () => setTabs((before) => {
      const now = readTabs(root);
      return JSON.stringify(now) === JSON.stringify(before) ? before : now;
    });
    read();
    const watch = new MutationObserver(read);
    watch.observe(root, { subtree: true, childList: true, attributes: true, attributeFilter: ["data-state", "id"] });
    return () => watch.disconnect();
  }, []);

  const toggleTree = useCallback((open?: boolean) => {
    touched.current = true;
    setTreeOpen((o) => (open === undefined ? !o : open));
  }, []);

  /** A tab's button: opens the tree on that tab, or closes the tree when that tab is the one open. */
  const openTab = (id: string) => {
    touched.current = true;
    if (treeOpen && active === id) { setTreeOpen(false); return; }
    setActive(id);
    setTreeOpen(true);
    window.requestAnimationFrame(() => {
      const panel = document.getElementById(`panel-${id}`) as HTMLDetailsElement | null;
      if (!panel) return;
      panel.open = true;
      panel.scrollIntoView({ block: "start" });
    });
  };

  // a panel the assistant or a link opens (step-panel.tsx) opens the tree first, so the engineer sees which tab changed
  useEffect(() => {
    const onPanel = (event: Event) => {
      const id = (event as CustomEvent<string>).detail;
      setActive(id);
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
        // a docked tree is a panel of the page, not one over it: Esc leaves it, except on a narrow screen where it covers the page
        if (treeOpen && !typing(event.target) && (!docked || window.matchMedia(NARROW).matches)) { toggleTree(false); event.preventDefault(); }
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
  }, [details, treeOpen, toggleTree, docked, chatView]);

  const slots = useMemo<CanvasSlots>(() => ({ places, register: refs.at, details, setDetails, free }), [places, refs, details, free]);
  const shown = tabs.length ? tabs : blankTabs;
  const toModel = () => showChat(false);
  const other = (view: "cad" | "fea") => (here === view ? toModel : here === "both" ? undefined : views[view]);
  const viewSwitch = <ViewSwitch view={chatView ? "chat" : here} chat={() => showChat(true)} cad={other("cad")} fea={other("fea")} both={here === "both" ? toModel : undefined} />;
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
  const chat = assistantOpen ? (
    <aside className="cv-chat ws-assistant" id="ws-assistant" aria-label="Assistant" data-testid="ws-assistant">
      <button type="button" className="icon-button cv-chat-fold" aria-expanded={true} aria-controls="ws-assistant" onClick={() => setAssistantOpen(false)}
        data-testid="assistant-toggle" title="Hide the assistant">
        <PanelRightClose size={15} aria-hidden={true} /><span className="sr-only">Hide assistant</span>
      </button>
      {assistant}
    </aside>
  ) : (
    <button type="button" className="cv-chat-show" aria-expanded={false} onClick={() => setAssistantOpen(true)} data-testid="assistant-toggle">
      <MessagesSquare size={15} aria-hidden={true} /> <span>Show assistant</span>
    </button>
  );
  const sheetTabs = (
    <div className="cv-sheet-tabs" role="group" aria-label="Under the model">
      <button type="button" aria-pressed={sheet === "card"} onClick={() => setSheet("card")} data-testid="sheet-card">{results ? "Results" : "Project"}</button>
      <button type="button" aria-pressed={sheet === "chat"} onClick={() => { setAssistantOpen(true); setSheet("chat"); }} data-testid="sheet-chat">Assistant</button>
    </div>
  );

  if (docked) {
    // one frame for every page (ADR-0227 amendment 2), as the mockup the founder chose for the chat-first workspace draws it: a bar across
    // the top with the work's name and its views, the model tree on the left as rows, the model with its key and its tools over it, the
    // answer and its graph in a band under it (on a CAD page in a card over it), the conversation on the right, the units at the foot.
    // Below 900 px the model is on top and one of the chat, the results and the tree is under it, picked by three tabs.
    const under = treeOpen ? "tree" : sheet;
    const pick = (next: "card" | "chat" | "tree") => {
      if (next === "tree") { toggleTree(true); return; }
      if (window.matchMedia(NARROW).matches) setTreeOpen(false);
      if (next === "chat") setAssistantOpen(true);
      setSheet(next);
    };
    return (
      <TalkView.Provider value={chatView}><CanvasSlotsProvider value={slots}>
        <div ref={shell} className={`ws-shell cv-shell${chatView ? "" : " cv-work"}`} data-layout="docked" data-page={here} data-view={chatView ? "chat" : "model"} data-side={side ? "open" : "closed"} data-tree={treeOpen ? "open" : "closed"}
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

  return (
    <TalkView.Provider value={chatView}><CanvasSlotsProvider value={slots}>
      <div ref={shell} className="ws-shell cv-shell" data-layout="canvas" data-view={chatView ? "chat" : "model"} data-side={side ? "open" : "closed"} data-tree={treeOpen ? "open" : "closed"} data-assistant={assistantOpen ? "open" : "closed"}
        data-details={details ? "open" : "closed"} data-results={results} data-testid="workspace-shell">
        {chatTop}{earlier}
        {chatView ? null : <>
        {/* the logo, floating over the model's top left corner: the way back to the conversations (ADR-0134 amendment 1) */}
        <Link className="wordmark cv-brand" href={WORKSPACE_ROOT} aria-label="All projects" title="All projects" data-testid="cv-brand">
          <span className="brand-mark" aria-hidden="true" /><span className="brand-name" aria-hidden="true">Anisotropy</span>
        </Link>
        {viewSwitch}
        <nav ref={rail} className="cv-icons" aria-label="Model tree tabs" data-testid="tree-icons">
          <button type="button" className="cv-icon cv-icon-tree" aria-expanded={treeOpen} aria-controls="ws-rail" onClick={() => toggleTree()} data-testid="tree-toggle"
            title={treeOpen ? "Close the model tree (T)" : "Open the model tree (T)"}>
            <ListTree size={18} aria-hidden={true} /><span className="sr-only">{treeOpen ? "Close the model tree" : "Open the model tree"}</span>
          </button>
          <span className="cv-icons-sep" aria-hidden="true" />
          {shown.map((tab) => {
            const Icon = iconOf(tab.id);
            return (
              <button key={tab.id} type="button" className="cv-icon" title={tab.title} data-state={tab.state ?? "none"} data-testid={`tree-tab-${tab.id}`}
                aria-pressed={treeOpen && active === tab.id} onClick={() => openTab(tab.id)}>
                <Icon size={17} aria-hidden={true} /><span className="sr-only">{tab.title} tab</span>
              </button>
            );
          })}
        </nav>
        <Link className="cv-home" href="/" title="Back to website" data-testid="cv-home"><House size={17} aria-hidden={true} /><span className="sr-only">Back to website</span></Link>
        </>}

        <aside ref={treeRoot} className="cv-tree ws-rail" id="ws-rail" aria-label="Model tree" data-testid="ws-rail" hidden={!treeOpen}>
          <div className="cv-tree-top">
            <span>Model</span>
            <button type="button" className="icon-button" onClick={() => toggleTree(false)} title="Close the model tree (Esc)" data-testid="tree-close">
              <X size={15} aria-hidden={true} /><span className="sr-only">Close the model tree</span>
            </button>
          </div>
          {tree}
        </aside>

        <section className="cv-stage ws-stage" aria-label="Model" data-testid="ws-stage">
          {stage}
          <div className="cv-over" ref={refs.over} />
          {detailsBox}
        </section>

        {report}

        <div className="cv-sheet" data-sheet={sheet} data-testid="ws-sheet">
        {sheetTabs}
        <section ref={card} className="cv-card" aria-label="Project and results" data-testid="ws-card">
          <div className="cv-card-grid">
            <div className="cv-col cv-project">
              <div className="cv-project-head">
                <p className="cv-eyebrow-plain">Project</p>
                <div className="ws-title cv-title">{chatView ? null : title}</div>
                <p className="cv-kind" data-testid="cv-kind"><span>{kind}</span></p>
              </div>
              {stageList}
              {status}
              <div className="cv-slot" ref={refs.project} />
            </div>
            <div className="cv-col cv-view cv-slot" ref={refs.view} />
            <div className="cv-col cv-answer cv-slot" ref={refs.answer} />
          </div>
        </section>

        {chat}
        </div>
      </div>
    </CanvasSlotsProvider></TalkView.Provider>
  );
}
