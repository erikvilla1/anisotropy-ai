"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowUp, FileUp, FolderOpen, History } from "lucide-react";
import { mergedNow, newFeaProject, newLaminateProject, opening, projectOfRecord, projectTitle, readProjects, writeProjects, type Project } from "@/lib/project-store";
import { answerWords, askToOpen, pastRuns, runWhen, type PastRun } from "@/lib/run-history";
import { printed } from "@/lib/studio-colors";
import { MAX_MESSAGE, StudioError, approvePlan, askDraft, askPartStart, assistantInfo, chooseInReading, confirmReading, designNamed, drawPart, listJobs, listProjects, noProjectStore, readStatement, type AssistantInfo, type ProjectRecord } from "@/lib/studio-api";
import { browserStorage, tabStorage, useOffered } from "@/components/studio/project-context";
import { draftOutcome, putDraft, routeWorkspace, withAnswer, type Draft, type WorkspaceAsk } from "@/lib/draft";
import { namedDesignStarts, putPartStart, startOutcome, startWay, statesSizes, type PartStart } from "@/lib/part-start";
import { canCarry } from "@/lib/handoff";
import { putConfirmed, readsAsPlate, showsCard, type Reading, type ReadingCardData } from "@/lib/reading";
import { customerText } from "@/lib/studio-copy";
import { ReadingCard } from "./reading-card";
import { isTestEnabled } from "@/lib/enabled-tests";
import { problemLines } from "@/lib/laminate-chat";
import { TEST_CHOICES } from "@/lib/studio-chat";
import { applyMessage } from "@/lib/studio-chat";
import { blankForm } from "@/lib/studio-form";
import { wingAbout, wingMaterial } from "@/lib/wing";
import { carriedTo, TARGET_TITLES, type WorkTarget } from "@/lib/work-intent";
import { feaKind, PART_ENTRY, PART_HREF, REPAIR_CAD_HREF, WING_CAD_HREF, WING_HREF, workspace, WORKSPACES, type WorkspaceId } from "@/lib/workspaces";
import { goTo } from "./go-to";

function testTitle(test: string): string {
  return TEST_CHOICES.find((c) => c.test === test)?.title ?? test;
}

const when = (stamp: string): string => runWhen(stamp);

/** How many past analyses the list shows before "Show all". */
const RUNS_SHOWN = 8;

/** What a project is about, in a few words: a coupon's test, a laminate's layup, a wing's size; a coupon of a test the studio does not offer
 * yet (ADR-0089) says so, and stays listed. */
function about(project: Project, allTests: boolean): string {
  if (project.kind === "wing") return wingAbout(project.wing);
  if (project.kind === "fea" && project.analysis === "none") return "Not set up yet";
  if (project.kind === "fea") {
    const test = project.form.test;
    if (!test) return "–";
    return isTestEnabled(test, allTests) ? testTitle(test) : `${testTitle(test)}: not offered yet`;
  }
  const layup = problemLines(project.draft).find(([k]) => k === "Layup")?.[1];
  return layup || "–";
}

function materialOf(project: Project): string {
  if (project.kind === "wing") return wingMaterial(project.wing);
  if (project.kind === "fea") return project.form.library || project.form.own_name || "–";
  return problemLines(project.draft).find(([k]) => k === "Material")?.[1] || "–";
}

/** What a kept model holds so far, counted from its setup (the list gives a model without its part's map). */
function modelAbout(record: ProjectRecord): string {
  const model = record.content.model as { setup?: { regions?: unknown[]; supports?: unknown[]; loads?: unknown[] } } | undefined;
  const count = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;
  const [layups, supports, loads] = [model?.setup?.regions, model?.setup?.supports, model?.setup?.loads].map((l) => (Array.isArray(l) ? l.length : 0));
  return layups + supports + loads === 0 ? "Read from a file; not set up yet" : [count(layups, "layup"), count(supports, "support"), count(loads, "load")].join(", ");
}

const ROUTE: Record<Project["kind"], WorkspaceId> = { fea: "fea", laminate: "laminate", wing: "fea" };
/** A project's kind is its section's one name (audit fea-screens-10), and an FEA project's kind of work once it is set up (ADR-0124); a
 * wing is FEA work kept as a project of its own kind (ADR-0118 amendment 1). */
const kindWord = (project: Project): string => project.kind === "wing" ? `${workspace("fea").title} · ${feaKind("wing").title}`
  : project.kind === "fea" && project.analysis !== "none" ? `${workspace("fea").title} · ${feaKind(project.analysis).title}` : workspace(ROUTE[project.kind]).title;
/** Where a project opens: its section, or the wing's own page under FEA. */
const hrefOf = (project: Project): string => project.kind === "wing" ? WING_HREF : workspace(ROUTE[project.kind]).href;

/** Suggestions under the start box: one of each kind of request it reads (ADR-0124). */
/** The agents a project's stages are worked by (ADR-0191), by the names and lines their own files give them (api/specialists/<agent>). */
const AGENTS = [
  { name: "CAD", does: "Makes and changes the shape" },
  { name: "Composite", does: "States a ply material and chooses the failure criterion" },
  { name: "Layup", does: "Chooses and changes ply stacks" },
  { name: "FEA", does: "Sets supports and loads, runs the analysis and answers questions about its result" },
  { name: "Optimization", does: "Studies sizes and searches for better parts within set bounds" },
  { name: "Repair", does: "States, sizes and solves a stepped bonded repair" },
  { name: "Verification", does: "Holds a result against a target the engineer states" },
  { name: "Report", does: "Writes the report of how the model was analysed" },
] as const;
const STARTS = ["I want to test some coupons", "ABD matrix of a [0/90]s laminate", "What is a mesh convergence study?"];
/** Whether the coupon chat's own patterns read rows in a message, so it is carried to it. */
const couponReads = (text: string): boolean => applyMessage({ ...blankForm(), date: "" }, text).understood.length > 0;

/** Where the list comes from: loading, the account and this browser, this browser alone (the service keeps no projects), or this browser
 * because the saved projects could not be loaded (an outage, audit fea-screens-3). */
type Source = "checking" | "server" | "browser" | "down";
const SOURCE_WORDS: Record<Source, string> = {
  checking: "Loading your projects…",
  server: "Saved to your account and in this browser.",
  browser: "Projects are saved in this browser only; clearing its site data removes them.",
  down: "Saved projects could not be loaded. Showing the ones in this browser. Reload to try again.",
};

/** `/workspace` (ADR-0062): the projects of both kinds, the last changed first, one tile per kind of work, and under them the person's
 * own finished analyses with each one's answer, opened again as they were solved (ADR-0109). The list is this browser's
 * merged with the server's (part 6): a project kept on another machine appears here, and the later change wins. Opening a project moves
 * it to the front, which is what its workspace picks up; a new project starts blank. */
export function WorkspaceChooser({ apiBaseUrl }: { apiBaseUrl: string }) {
  const router = useRouter();
  const [projects, setProjects] = useState<Project[]>([]);
  const [source, setSource] = useState<Source>(apiBaseUrl ? "checking" : "browser");
  // the models kept on the server (ADR-0206 amendment 6): parts read from a file, each opened again on the part's page by its id
  const [models, setModels] = useState<ProjectRecord[]>([]);
  const offered = useOffered(apiBaseUrl);
  const allTests = offered.all;
  // the person's own finished analyses, newest first (ADR-0109); null while loading, "down" when they could not be read
  const [runs, setRuns] = useState<PastRun[] | "down" | null>(null);
  const [allRuns, setAllRuns] = useState(false);
  useEffect(() => {
    if (!apiBaseUrl) return;
    const controller = new AbortController();
    listJobs(apiBaseUrl, controller.signal).then((jobs) => setRuns(pastRuns(jobs))).catch(() => { if (!controller.signal.aborted) setRuns("down"); });
    return () => controller.abort("replaced");
  }, [apiBaseUrl]);
  useEffect(() => {
    const local = readProjects(browserStorage());
    setProjects(local);
    if (!apiBaseUrl) return;
    const controller = new AbortController();
    listProjects(apiBaseUrl, controller.signal).then((records) => {
      // merged with this browser's list as it is now, never the copy read as the page was drawn, which a CAD file's sizes applied since
      // may have changed (ADR-0147 amendment 1)
      const merged = mergedNow(browserStorage(), records.map(projectOfRecord).filter((p): p is Project => p !== null));
      setProjects(merged);
      setModels(records.filter((r) => r.kind === "model"));
      setSource("server");
    }).catch((error) => {
      if (controller.signal.aborted) return;
      const keepsNone = noProjectStore(error);
      setSource(keepsNone ? "browser" : "down");
      if (!keepsNone) console.warn("the projects on the server could not be read", error);
    });
    return () => controller.abort("replaced");
  }, [apiBaseUrl]);

  function open(project: Project) {
    const store = browserStorage();
    writeProjects(opening(readProjects(store), project), store); // the browser's own copy where it changed since this list was drawn
    router.push(hrefOf(project));
  }
  /** A past analysis in the coupon workspace, as it was solved; where this tab keeps nothing, its results in the viewer's own page. */
  function openRun(run: PastRun) {
    router.push(askToOpen(tabStorage(), run.job_id) ? workspace("fea").href : `/workspace/fea/view?job=${encodeURIComponent(run.job_id)}`);
  }
  function create(id: WorkspaceId) {
    if (id === "fea") open(newFeaProject()); // FEA starts blank; the chat or a pick sets it up (ADR-0124)
    else if (id === "laminate") open(newLaminateProject());
    else goTo("cad", {}, router.push); // a part starts from a template, on a blank project FEA then analyses (ADR-0149)
  }

  // the start box (ADR-0124): a request opens its section with the message; a question about FEA goes to FEA, which answers it; a
  // message that names no section is offered the three. With a model reading, a part a template makes and more than its name is drafted
  // first (ADR-0163): the draft opens on the template's CAD page, a question asked back or why there is none is said under the box, and
  // with no draft to make (no model, the day's planned requests used, the service down) the sentence is opened as before. A whole
  // problem that states the sizes of its part and that no section or template takes is read for the shape of its part (ADR-0206
  // amendment 2): the plan is shown under the box, and on the engineer's word the part is drawn and opened on the part's page, where
  // the statement goes whole to the part's agents. Where that cannot be done, the box answers as it did before.
  const [said, setSaid] = useState("");
  const [unplaced, setUnplaced] = useState<string | null>(null);
  const [drafting, setDrafting] = useState<false | "draft" | "start" | "drawing" | "reading">(false);
  const [draftSaid, setDraftSaid] = useState<{ heading: string; words: string; answers: string | null; sentence: string; from: "draft" | "start" } | null>(null);
  const [partStart, setPartStart] = useState<{ start: PartStart; problem: string | null } | null>(null);
  // a stated plate problem as read, shown to confirm before anything is set up (ADR-0233); `added` is what the engineer said after a reading
  const [reading, setReading] = useState<{ read: Reading & { card: ReadingCardData }; statement: string; added: string[]; busy: false | "words" | "pick" | "confirm"; problem: string | null } | null>(null);
  const staged = useRef(false); // the API works a sentence as stages of agents (ADR-0191), as it said when the box was last sent
  const [uncarried, setUncarried] = useState<{ target: WorkTarget; text: string } | null>(null);
  function carry(target: WorkTarget, text: string) {
    // every word goes with it (ADR-0124 amendment 1); where this tab cannot carry them, it says so here and opens on a tap
    if (text.trim() && !canCarry(tabStorage())) { setUncarried({ target, text }); return; }
    goTo(target, carriedTo(target, text, target === "coupon" ? couponReads : undefined), router.push);
  }
  function asBefore(text: string) {
    const ask = routeWorkspace(text, { modelReads: false, plates: offered.plates });
    if (ask.route === "workspace-open") carry(ask.target, text);
    else setUnplaced(text);
  }
  function openDraft(draft: Draft) {
    putDraft(tabStorage(), draft);
    if (draft.page === "wing") goTo("wing", {}, () => router.push(WING_CAD_HREF)); // the wing project the section opens: the example, or a new one from it
    else if (draft.page === "repair") router.push(REPAIR_CAD_HREF);
    else goTo("cad", {}, router.push); // a blank project, as the CAD tile opens (ADR-0149)
  }
  /** A statement read for the shape of its part: the plan shown, its question asked back, or `otherwise` when it is no part to draw. */
  async function startPart(sentence: string, otherwise: () => void) {
    // where a sentence is worked as stages of agents, the statement goes whole to the part's page with no file (ADR-0206 amendment 9):
    // the agents' first stage states the shape there and draws it on the engineer's word
    if (staged.current && putPartStart(tabStorage(), { statement: sentence, file_base64: null })) { router.push(PART_HREF); return; }
    setDrafting("start");
    try {
      const outcome = startOutcome(await askPartStart(apiBaseUrl, sentence));
      if (outcome.show === "plan") { setPartStart({ start: outcome.start, problem: null }); return; }
      if (outcome.show === "question") {
        setDraftSaid({ heading: outcome.heading, words: outcome.words, answers: sentence, sentence, from: "start" });
        setSaid("");
        return;
      }
      otherwise();
    } catch {
      otherwise(); // no start here now: the statement is opened as before
    } finally {
      setDrafting(false);
    }
  }
  /** The plan's part drawn and left, with the whole statement, for the part's page, which opens it. */
  async function drawAndOpen(start: PartStart) {
    setDrafting("drawing");
    try {
      const drawn = await drawPart(apiBaseUrl, start.description);
      if (drawn.state === "refused") { setPartStart({ start, problem: drawn.problem }); return; }
      if (!putPartStart(tabStorage(), { statement: start.statement, file_base64: drawn.file_base64 })) {
        setPartStart({ start, problem: "This browser keeps nothing for this tab, so the part cannot be handed to its page." });
        return;
      }
      router.push(PART_HREF);
    } catch (error) {
      setPartStart({ start, problem: error instanceof StudioError ? error.message : "The part could not be drawn. Try again." });
    } finally {
      setDrafting(false);
    }
  }
  async function draft(sentence: string) {
    setDrafting("draft");
    try {
      const outcome = draftOutcome(await askDraft(apiBaseUrl, sentence));
      if (outcome.show === "open") { openDraft(outcome.draft); return; }
      // no template makes it: a statement of sizes is read for the shape of its part before the box answers as it did
      if (outcome.show === "as-before") { if (statesSizes(sentence)) await startPart(sentence, () => asBefore(sentence)); else asBefore(sentence); return; }
      const say = () => setDraftSaid({ heading: outcome.heading, words: outcome.words, answers: outcome.show === "question" ? sentence : null, sentence, from: "draft" });
      if (outcome.show === "refused" && statesSizes(sentence)) { await startPart(sentence, say); return; }
      say();
      if (outcome.show === "question") setSaid("");
    } catch {
      asBefore(sentence); // no draft here now: the sentence is opened as before
    } finally {
      setDrafting(false);
    }
  }
  /** A stated plate problem read into fields and shown to confirm, or `otherwise` when it is about no flat plate or nothing reads here. */
  async function readPlate(statement: string, otherwise: () => Promise<void>) {
    setDrafting("reading");
    const read = await readStatement(apiBaseUrl, statement).catch(() => null);
    setDrafting(false);
    if (showsCard(read)) setReading({ read, statement, added: [], busy: false, problem: null });
    else await otherwise();
  }
  /** The card's reading made again, by the server: a pick taken by code, or the statement read with the engineer's words added. */
  async function reread(doing: "words" | "pick", ask: () => Promise<Reading>, added?: string[]) {
    setReading((r) => (r ? { ...r, busy: doing, problem: null } : r));
    try {
      const read = await ask();
      setReading((r) => (r ? { ...r, busy: false, ...(showsCard(read) ? { read, added: added ?? r.added }
        : { problem: read.reason && doing === "words" ? customerText(read.reason) || "That could not be read. Say it another way." : "That could not be read. Say it another way." }) } : r));
    } catch (error) {
      setReading((r) => (r ? { ...r, busy: false, problem: error instanceof StudioError ? error.message : "That did not go through. Try again." } : r));
    }
  }
  /** The reading confirmed: the server keeps its setup as a project with a plan, which is approved here, and the project opens on it. */
  async function confirm() {
    if (!reading) return;
    setReading({ ...reading, busy: "confirm", problem: null });
    try {
      const made = await confirmReading(apiBaseUrl, reading.read.id);
      const approval = await approvePlan(apiBaseUrl, made.project, made.plan, made.base);
      const project = projectOfRecord(approval.project);
      if (!project) throw new StudioError("The plate could not be opened. It is kept under Your projects.");
      putConfirmed(tabStorage(), { project: made.project, statement: reading.read.statement, plan: approval.plan, job: approval.job,
        blocked: approval.job ? [] : (approval.check?.problems ?? []).map((line) => customerText(line)).filter((line): line is string => !!line) });
      open(project);
    } catch (error) {
      setReading((r) => (r ? { ...r, busy: false, problem: error instanceof StudioError ? error.message : "The plate could not be set up. Try again." } : r));
    }
  }
  async function start(value = said) {
    const text = value.trim();
    if (!text || drafting) return;
    const answering = draftSaid?.answers ?? null;
    const answersStart = draftSaid?.from === "start";
    setDraftSaid(null);
    setPartStart(null);
    setUnplaced(null);
    setUncarried(null);
    setReading(null);
    if (!canCarry(tabStorage())) { asBefore(text); return; } // no draft a page could not be handed: said so where it would open
    if (answering) { // the answer to its question goes with the sentence it answers
      const whole = withAnswer(answering, text);
      if (answersStart) await startPart(whole, () => asBefore(whole)); else await draft(whole);
      return;
    }
    const info = apiBaseUrl ? await assistantInfo(apiBaseUrl) : null;
    const modelReads = info?.proposes ?? false;
    staged.current = info?.stages === true;
    const ask = routeWorkspace(text, { modelReads, plates: offered.plates });
    // a statement that names a design of the library is that part, whatever other flow a word of it would open (ADR-0215)
    const route = (words: string) => routeWorkspace(words, { modelReads, plates: offered.plates });
    if (staged.current && modelReads && namedDesignStarts(text, await designNamed(apiBaseUrl, text), route)) {
      await startPart(text, () => (ask.route === "draft" ? draft(text) : ask.route === "workspace-open" ? carry(ask.target, text) : setUnplaced(text)));
      return;
    }
    // a layered plate stated with its sizes is read into fields and shown to confirm before anything is set up (ADR-0233)
    const onward = () => takeWay(text, ask, info);
    if (info?.readings === true && modelReads && readsAsPlate(text, ask)) await readPlate(text, onward);
    else await onward();
  }
  /** The way a statement takes that no reading is shown for. */
  async function takeWay(text: string, ask: WorkspaceAsk, info: AssistantInfo | null) {
    const modelReads = info?.proposes ?? false;
    // the way is decided in one place, which the rewording bank holds every phrasing of a test to (`startWay`)
    const way = startWay(text, ask, { modelReads, staged: staged.current, platesOnModel: info?.plates_on_model === true,
      startOnModel: info?.start_on_model === true, plates: offered.plates });
    if (way === "part-or-draft") await startPart(text, () => draft(text));
    else if (way === "draft") await draft(text);
    else if (way === "part") await startPart(text, () => (ask.route === "workspace-open" ? carry(ask.target, text) : setUnplaced(text)));
    else if (way === "open" && ask.route === "workspace-open") carry(ask.target, text);
    else if (way === "model") await startPart(text, () => setUnplaced(text));
    else if (way === "fea") carry("fea", text);
    else setUnplaced(text);
  }

  return (
    <div className="ws-chooser">
      <div className="studio-heading">
        <span className="eyebrow">WORKSPACE</span>
        <h1>What do you want to work on?</h1>
        <p>Say it in a line, or bring a file. The agents set it up and you approve each stage before anything changes.</p>
      </div>
      <div className="ws-start-box" data-testid="workspace-start">
        <form onSubmit={(e) => { e.preventDefault(); void start(); }}>
          <textarea aria-label="What do you want to work on?" rows={2} maxLength={MAX_MESSAGE} value={said}
            placeholder={draftSaid?.answers ? "Your answer" : "e.g. “a 300 mm coupon of IM7/8552 [0/90]2s, pull it 1 mm”"}
            onChange={(e) => { setSaid(e.target.value); setUnplaced(null); }}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void start(); } }} />
          <button className="send-button" type="submit" disabled={!said.trim() || !!drafting} aria-label="Start"><ArrowUp size={18} /></button>
        </form>
        {/* any part of the engineer's own, as a STEP file: read into its walls and solved on the part's page (ADR-0172); a strip of its
            own under the box, as the approved start screen draws it (ADR-0227) */}
        <div className="ws-start-file" data-testid="workspace-file">
          <FileUp size={18} aria-hidden="true" />
          <span className="ws-start-file-t">Bring a file</span>
          <Link href={PART_HREF} className="ws-chip" data-testid="workspace-part" aria-label={PART_ENTRY}>STEP part</Link>
          <span className="ws-start-file-note">Its walls are read and drawn; a flat part is rebuilt as named sizes you can change.</span>
        </div>
        <div className="ws-start-row">
          <span className="ws-start-k">Or try</span>
          <div className="ws-start-chips">{STARTS.map((s) => <button type="button" key={s} disabled={!!drafting} onClick={() => { setSaid(s); void start(s); }}>{s}</button>)}</div>
          {/* the sections, as small links beside the examples (ADR-0227): FEA, CAD and Laminate, each still a project of its own */}
          <nav className="ws-sections" aria-label="Open a section" data-testid="workspace-tiles">
            <span className="ws-start-k">Open a section</span>
            {WORKSPACES.map((w) => (
              <button type="button" key={w.id} className="ws-section" data-workspace={w.id} data-planned={w.planned ? "true" : undefined} title={w.detail} onClick={() => create(w.id)}>
                {w.title}
              </button>
            ))}
          </nav>
        </div>
        <div className="ws-start-row" data-testid="workspace-agents">
          <span className="ws-start-k">Who works on it</span>
          <ul className="ws-agents">{AGENTS.map((a) => <li key={a.name} title={a.does}>{a.name}</li>)}</ul>
        </div>
        {drafting ? (
          <p className="studio-muted" role="status" data-testid="workspace-drafting" data-doing={drafting}>
            {drafting === "draft" ? "Making a first draft of the part…" : drafting === "start" ? "Reading the part from your words…" : drafting === "reading" ? "Reading your problem…" : "Drawing the part…"}
          </p>
        ) : null}
        {reading ? (
          <ReadingCard key={reading.read.id} card={reading.read.card} busy={reading.busy} problem={reading.problem}
            onPick={(key, value) => void reread("pick", () => chooseInReading(apiBaseUrl, reading.read.id, { [key]: value }))}
            onSay={(words) => { const added = [...reading.added, words]; void reread("words", () => readStatement(apiBaseUrl, reading.statement, added), added); }}
            onConfirm={() => void confirm()}
            onWithout={() => { const s = reading.statement; setReading(null); void assistantInfo(apiBaseUrl).catch(() => null)
              .then((info) => takeWay(s, routeWorkspace(s, { modelReads: info?.proposes ?? false, plates: offered.plates }), info)); }} />
        ) : null}
        {partStart ? (
          <div className="ws-start-pick" data-testid="workspace-part-start" role="status">
            <p><strong>The part, as read from your words</strong></p>
            <ol>{partStart.start.lines.map((line, i) => <li key={i}>{line}</li>)}</ol>
            <p className="studio-muted">Nothing is drawn yet. On the part’s page the rest is planned for your approval before anything is solved.</p>
            {partStart.problem ? <p className="studio-alert" data-testid="workspace-part-start-problem">{partStart.problem}</p> : null}
            <div className="ws-start-chips">
              <button type="button" data-testid="workspace-part-start-draw" disabled={!!drafting} onClick={() => void drawAndOpen(partStart.start)}>Draw it and open the part</button>
              <button type="button" data-testid="workspace-part-start-as-before" disabled={!!drafting}
                onClick={() => { const s = partStart.start.statement; setPartStart(null); asBefore(s); }}>
                Open it without this
              </button>
            </div>
          </div>
        ) : null}
        {draftSaid ? (
          <div className="ws-start-pick" data-testid="workspace-draft" data-state={draftSaid.answers ? "question" : "refused"} role="status">
            <p><strong>{draftSaid.heading}</strong></p>
            <p>{draftSaid.words}</p>
            <div className="ws-start-chips">
              <button type="button" data-testid="workspace-draft-as-before" onClick={() => { const s = draftSaid.sentence; setDraftSaid(null); asBefore(s); }}>
                Open it without a draft
              </button>
            </div>
          </div>
        ) : null}
        {uncarried ? (
          <div className="ws-start-pick" data-testid="workspace-uncarried" role="status">
            <p>Your words cannot go with it: this browser keeps nothing for this tab. Open {TARGET_TITLES[uncarried.target]} and type them there.</p>
            <div className="ws-start-chips">
              <button type="button" onClick={() => { const { target } = uncarried; setUncarried(null); goTo(target, {}, router.push); }}>Open {TARGET_TITLES[uncarried.target]}</button>
            </div>
          </div>
        ) : null}
        {unplaced ? (
          <div className="ws-start-pick" data-testid="workspace-pick" role="status">
            <p>Which section should take this?</p>
            <div className="ws-start-chips">
              {WORKSPACES.map((w) => <button type="button" key={w.id} data-workspace={w.id} onClick={() => carry(w.id, unplaced)}>{w.title}</button>)}
            </div>
          </div>
        ) : null}
      </div>
      <section className="studio-panel ws-projects" data-testid="workspace-projects" data-source={source}>
        <h3><FolderOpen size={15} /> Your projects</h3>
        {source === "down"
          ? <p className="studio-alert" role="status" data-testid="projects-source">{SOURCE_WORDS.down}</p>
          : <p className="studio-muted" data-testid="projects-source">{SOURCE_WORDS[source]}</p>}
        {projects.length || models.length ? (
          <table className="studio-table">
            <thead><tr><th>Project</th><th>Kind</th><th>About</th><th>Material</th><th>Last change</th><th></th></tr></thead>
            <tbody>
              {projects.map((p) => (
                <tr key={p.id} data-project={p.id} data-kind={p.kind}>
                  <td>{projectTitle(p)}</td>
                  <td>{kindWord(p)}</td>
                  <td>{about(p, allTests)}</td>
                  <td>{materialOf(p)}</td>
                  <td>{when(p.updated)}</td>
                  <td><button type="button" className="chat-link" onClick={() => open(p)}>Open</button></td>
                </tr>
              ))}
              {models.map((m) => (
                <tr key={m.id} data-project={m.id} data-kind="model">
                  <td>{m.name}</td>
                  <td>{workspace("fea").title} · Part</td>
                  <td>{modelAbout(m)}</td>
                  <td>–</td>
                  <td>{when(m.updated_at)}</td>
                  <td><button type="button" className="chat-link" onClick={() => router.push(`${PART_HREF}?project=${encodeURIComponent(m.id)}`)}>Open</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <p className="studio-muted">None yet. Say what you want to work on above, bring a file, or open a section.</p>}
      </section>
      {apiBaseUrl ? (
        <section className="studio-panel ws-projects" data-testid="workspace-analyses" data-state={runs === null ? "checking" : runs === "down" ? "down" : "listed"}>
          <h3><History size={15} /> Your analyses</h3>
          {runs === null ? <p className="studio-muted">Loading your analyses…</p>
            : runs === "down" ? <p className="studio-muted" data-testid="analyses-down">Your past analyses could not be loaded. Reload to try again.</p>
            : runs.length ? (
              <>
                <table className="studio-table">
                  <thead><tr><th>Coupon</th><th>Answer</th><th>First to fail</th><th>Finished</th><th></th></tr></thead>
                  <tbody>
                    {(allRuns ? runs : runs.slice(0, RUNS_SHOWN)).map((run) => {
                      const words = answerWords(run.answer, printed);
                      return (
                        <tr key={run.job_id} data-run={run.job_id}>
                          <td>{run.coupon}</td>
                          <td data-testid="analysis-answer">{words ? <><strong>{words.verdict}</strong> at {words.loading}</> : "–"}</td>
                          <td>{words ? words.facts.join(" · ") : "–"}</td>
                          <td>{when(run.finished_at)}</td>
                          <td><button type="button" className="chat-link" onClick={() => openRun(run)}>Open</button></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                {!allRuns && runs.length > RUNS_SHOWN
                  ? <p><button type="button" className="chat-link" onClick={() => setAllRuns(true)} data-testid="analyses-all">Show all {runs.length}</button></p> : null}
              </>
            ) : <p className="studio-muted" data-testid="analyses-none">None yet. A finished analysis appears here.</p>}
        </section>
      ) : null}
    </div>
  );
}
