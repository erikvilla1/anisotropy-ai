"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Plus, Trash2 } from "lucide-react";
import { makeId, mergedNow, opening, projectOfRecord, projectTitle, readProjects, writeProjects, type Project } from "@/lib/project-store";
import { answerWords, askToOpen, pastRuns, runWhen, type PastRun } from "@/lib/run-history";
import { printed } from "@/lib/studio-colors";
import { conversationStore, listJobs, listProjects, noProjectStore, type ProjectRecord } from "@/lib/studio-api";
import { browserStorage, tabStorage, useOffered } from "@/components/studio/project-context";
import { bringLegacy, copies, dropCopy, lastOf, setLast, StoreError, type ConversationListed } from "@/lib/conversation";
import { isTestEnabled } from "@/lib/enabled-tests";
import { problemLines } from "@/lib/laminate-chat";
import { TEST_CHOICES } from "@/lib/studio-chat";
import { wingAbout, wingMaterial } from "@/lib/wing";
import { letGo, WORK_KEPT } from "@/lib/work-kept";
import { asChat } from "@/lib/work-view";
import { BOLTED_HREF, JOINT_HREF, PART_HREF, PLIES_HREF, REPAIR_HREF, SCARF_HREF, WING_HREF, workspace, WORKSPACE_ROOT } from "@/lib/workspaces";
import { useOwnConversation, WRITER } from "./conversation";
import { legacyJoint } from "./joint-context";
import { legacyRepair } from "./repair-context";

/** How many past analyses the list shows before "Show all". */
const RUNS_SHOWN = 8;

const testTitle = (test: string): string => TEST_CHOICES.find((c) => c.test === test)?.title ?? test;

/** What a project is about, in a few words: a coupon's test, a laminate's layup, a wing's size, each with its material; a coupon of a test
 * the studio does not offer yet (ADR-0089) says so, and stays listed. */
function about(project: Project, allTests: boolean): string {
  if (project.kind === "wing") return [wingAbout(project.wing), wingMaterial(project.wing)].filter(told).join(" · ");
  if (project.kind === "fea") {
    if (project.analysis === "none") return "Not set up yet";
    const test = project.form.test;
    return [test ? isTestEnabled(test, allTests) ? testTitle(test) : `${testTitle(test)}: not offered yet` : "", project.form.library || project.form.own_name || ""].filter(told).join(" · ");
  }
  const lines = problemLines(project.draft);
  return ["Layup", "Material"].map((k) => lines.find(([name]) => name === k)?.[1] ?? "").filter(told).join(" · ");
}
const told = (words: string): boolean => !!words && words !== "–";

/** What a kept model holds so far, counted from its setup (the list gives a model without its part's map). */
function modelAbout(record: ProjectRecord): string {
  const model = record.content.model as { setup?: { regions?: unknown[]; supports?: unknown[]; loads?: unknown[] } } | undefined;
  const count = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;
  const [layups, supports, loads] = [model?.setup?.regions, model?.setup?.supports, model?.setup?.loads].map((l) => (Array.isArray(l) ? l.length : 0));
  return layups + supports + loads === 0 ? "Read from a file; not set up yet" : [count(layups, "layup"), count(supports, "support"), count(loads, "load")].join(", ");
}

/** Where a project opens: its section, or the wing's own page under FEA. */
export const hrefOf = (project: Project): string => (project.kind === "wing" ? WING_HREF : workspace(project.kind === "laminate" ? "laminate" : "fea").href);

/** What each kind of work is called in the list. */
const KIND_WORDS = { chat: "Chat", joint: "Joint", repair: "Patch", bolted: "Bolted", scarf: "Scarf", plies: "Laminate", fea: "Coupon", laminate: "Laminate", wing: "Wing", model: "Part" } as const;
type EarlierKind = keyof typeof KIND_WORDS;
type EarlierItem = { id: string; kind: EarlierKind; word: string; name: string; about: string; updated: string; open: () => string; deletes: boolean };

/** Where the list comes from: loading, the account and this browser, this browser alone (the service keeps no projects), or this browser
 * because the saved work could not be loaded (an outage, audit fea-screens-3). */
type Source = "checking" | "server" | "browser" | "down";
const SOURCE_WORDS: Record<Source, string> = {
  checking: "Loading your projects…",
  server: "Saved to your account and in this browser.",
  browser: "Projects are saved in this browser only; clearing its site data removes them.",
  down: "Saved projects could not be loaded. Showing the ones in this browser. Reload to try again.",
};

const TALKS: readonly string[] = ["chat", "joint", "repair", "bolted", "scarf", "plies"];

type EarlierTalk = Pick<ConversationListed, "id" | "kind" | "name" | "updated_at">;

/** The person's earlier work, the last changed first (ADR-0062, ADR-0235): the conversations that hold a joint, a patch or no work yet, and
 * the projects, each opened again as its conversation; and their finished analyses (ADR-0109). The projects are this browser's merged with
 * the server's (ADR-0062 part 6): one kept on another machine appears here, and the later change wins. */
function useEarlier(apiBaseUrl: string) {
  const own = useOwnConversation();
  const [projects, setProjects] = useState<Project[]>([]);
  const [models, setModels] = useState<ProjectRecord[]>([]); // the parts read from a file, kept on the server alone (ADR-0206 amendment 6)
  const [talks, setTalks] = useState<EarlierTalk[]>([]);
  const account = useRef<{ listed: EarlierTalk[]; asOf: string }>({ listed: [], asOf: "" }); // the account's conversations, and when they were read
  const [source, setSource] = useState<Source>(apiBaseUrl ? "checking" : "browser");
  const [runs, setRuns] = useState<PastRun[] | "down" | null>(null); // null while loading, "down" when they could not be read
  const allTests = useOffered(apiBaseUrl).all;

  useEffect(() => {
    const store = browserStorage();
    for (const [kind, legacy] of [["joint", legacyJoint], ["repair", legacyRepair]] as const) bringLegacy(store, kind, legacy(), WRITER, makeId, new Date().toISOString());
    const showTalks = () => {
      const { listed, asOf } = account.current;
      const mine = copies(store).filter((c) => TALKS.includes(c.kind)).map((c) => ({ id: c.id, kind: c.kind, name: c.name, updated_at: c.at, sent: c.revision !== null }));
      const newer = new Map(mine.map((c) => [c.id, c]));
      setTalks([...listed.map((c) => { const here = newer.get(c.id); return here && here.updated_at > c.updated_at ? here : c; }),
        ...mine.filter((c) => !listed.some((l) => l.id === c.id) && (!c.sent || c.updated_at > asOf))].filter((c) => !letGo.has(c.id)));
    };
    setProjects(readProjects(store));
    showTalks();
    // what the open page keeps shows here as it is kept
    let soon = 0;
    const onKept = () => {
      window.clearTimeout(soon);
      soon = window.setTimeout(() => {
        const mine = readProjects(store);
        setProjects((before) => [...mine, ...before.filter((p) => !mine.some((m) => m.id === p.id))]);
        showTalks();
      }, 150);
    };
    window.addEventListener(WORK_KEPT, onKept);
    const done = () => { window.clearTimeout(soon); window.removeEventListener(WORK_KEPT, onKept); };
    if (!apiBaseUrl) return done;
    const controller = new AbortController();
    const asked = new Date().toISOString();
    conversationStore(apiBaseUrl).list().then((found) => {
      if (controller.signal.aborted) return;
      account.current = { listed: found.filter((c) => TALKS.includes(c.kind)), asOf: asked };
      showTalks();
    }).catch(() => undefined); // this browser's are shown
    listJobs(apiBaseUrl, controller.signal).then((jobs) => setRuns(pastRuns(jobs))).catch(() => { if (!controller.signal.aborted) setRuns("down"); });
    listProjects(apiBaseUrl, controller.signal).then((records) => {
      // merged with this browser's list as it is now, never the copy read as the page was drawn, which a CAD file's sizes applied since
      // may have changed (ADR-0147 amendment 1)
      setProjects(mergedNow(store, records.map(projectOfRecord).filter((p): p is Project => p !== null)));
      setModels(records.filter((r) => r.kind === "model"));
      setSource("server");
    }).catch((error) => {
      if (controller.signal.aborted) return;
      const keepsNone = noProjectStore(error);
      setSource(keepsNone ? "browser" : "down");
      if (!keepsNone) console.warn("the projects on the server could not be read", error);
    });
    return () => { done(); controller.abort("replaced"); };
  }, [apiBaseUrl]);

  const remove = useCallback(async (id: string): Promise<boolean> => {
    if (own) { if (!await own.remove(id)) return false; }
    else {
      try { await conversationStore(apiBaseUrl).remove(id); }
      catch (error) { if (!(error instanceof StoreError) || (error.fault !== "gone" && error.fault !== "off")) return false; }
      const store = browserStorage();
      dropCopy(store, id);
      for (const kind of ["chat", "joint", "repair", "bolted", "scarf", "plies"] as const) if (lastOf(store, kind) === id) setLast(store, kind, null);
    }
    account.current.listed = account.current.listed.filter((c) => c.id !== id);
    setTalks((now) => now.filter((c) => c.id !== id));
    return true;
  }, [own, apiBaseUrl]);

  const items: EarlierItem[] = [
    ...talks.map((c): EarlierItem => {
      const kind = c.kind as "chat" | "joint" | "repair" | "bolted" | "scarf" | "plies";
      const page = kind === "chat" ? WORKSPACE_ROOT : kind === "bolted" ? BOLTED_HREF : kind === "scarf" ? SCARF_HREF : kind === "plies" ? PLIES_HREF : asChat(kind === "joint" ? JOINT_HREF : REPAIR_HREF);
      return { id: c.id, kind, word: KIND_WORDS[kind], name: c.name || (kind === "chat" ? "New conversation" : kind === "bolted" ? "Untitled bolted joint" : kind === "scarf" ? "Untitled scarf repair" : kind === "plies" ? "Untitled laminate" : `Untitled ${kind}`), about: "", updated: c.updated_at,
        open: () => `${page}${page.includes("?") ? "&" : "?"}c=${encodeURIComponent(c.id)}`, deletes: true };
    }),
    ...projects.map((p): EarlierItem => ({ id: p.id, kind: p.kind, word: p.kind === "fea" && p.analysis === "none" ? "FEA" : KIND_WORDS[p.kind], name: projectTitle(p),
      about: about(p, allTests), updated: p.updated, deletes: false, open: () => {
        const store = browserStorage();
        writeProjects(opening(readProjects(store), p), store); // the browser's own copy where it changed since this list was drawn
        return p.kind === "laminate" ? hrefOf(p) : asChat(hrefOf(p));
      } })),
    ...models.map((m): EarlierItem => ({ id: m.id, kind: "model", word: KIND_WORDS.model, name: m.name, about: modelAbout(m), updated: m.updated_at, deletes: false,
      open: () => `${asChat(PART_HREF)}&project=${encodeURIComponent(m.id)}` })),
  ].sort((a, b) => b.updated.localeCompare(a.updated));
  return { items, source, runs: apiBaseUrl ? runs : [], remove };
}

/** The list on the left of a conversation (ADR-0124 amendment 4): a new conversation, the earlier ones and the finished analyses.
 * `current` is the work the page is on. */
export function Earlier({ apiBaseUrl, current }: { apiBaseUrl: string; current: string | null }) {
  const router = useRouter();
  const { items, source, runs, remove } = useEarlier(apiBaseUrl);
  const [allRuns, setAllRuns] = useState(false);
  const [asking, setAsking] = useState<string | null>(null); // the conversation asked about before it is deleted
  const [problem, setProblem] = useState("");
  /** A page reads its work as it opens: the same page with other work is opened afresh. */
  const go = (href: string) => {
    const path = (p: string) => p.replace(/[?#].*$/, "").replace(/\/+$/, "");
    if (path(href) === path(window.location.pathname)) window.location.assign(href); else router.push(href);
  };
  return (
    <aside className="wk-side" id="workspace-side" aria-label="Conversations" data-testid="workspace-side">
      <Link className="wk-new" href={WORKSPACE_ROOT} data-testid="workspace-new"
        onClick={(e) => { if (window.location.pathname.replace(/\/+$/, "") === WORKSPACE_ROOT) { e.preventDefault(); window.location.assign(WORKSPACE_ROOT); } }}>
        <Plus size={16} aria-hidden="true" /> New conversation
      </Link>
      <section data-testid="workspace-projects" data-source={source} aria-label="Earlier">
        <h2>Earlier</h2>
        {source === "down" || source === "browser" ? <p className="wk-side-note" role={source === "down" ? "status" : undefined} data-testid="projects-source">{SOURCE_WORDS[source]}</p> : null}
        {items.length ? (
          <ul>
            {items.map((item) => (
              <li key={item.id} data-project={item.id} data-kind={item.kind} data-current={item.id === current || undefined}>
                {asking === item.id ? (
                  <div className="wk-ask" role="group" aria-label="Delete">
                    <span>Delete “{item.name}”? What was said and its values are gone for good.</span>
                    <button type="button" onClick={() => { setProblem(""); void remove(item.id).then((done) => { setAsking(null); if (!done) setProblem("It could not be deleted. Try again."); }); }}
                      data-testid="workspace-delete-yes">Delete</button>
                    <button type="button" onClick={() => setAsking(null)}>Keep it</button>
                  </div>
                ) : (
                  <>
                    <button type="button" className="wk-item" onClick={() => go(item.open())} aria-current={item.id === current || undefined}
                      title={[item.name, item.about, runWhen(item.updated)].filter(Boolean).join("\n")} data-testid="workspace-open">
                      <span className="wk-item-name">{item.name}</span><small>{item.word}</small>
                      {item.about ? <span className="wk-item-about">{item.about}</span> : null}
                    </button>
                    {item.deletes ? (
                      <button type="button" className="wk-delete" onClick={() => setAsking(item.id)} title="Delete" data-testid="workspace-delete">
                        <Trash2 size={14} aria-hidden="true" /><span className="sr-only">Delete {item.name}</span>
                      </button>
                    ) : null}
                  </>
                )}
              </li>
            ))}
          </ul>
        ) : <p className="wk-side-note">{source === "checking" ? SOURCE_WORDS.checking : "None yet."}</p>}
        {problem ? <p className="wk-side-note" role="alert">{problem}</p> : null}
      </section>
      {apiBaseUrl ? (
        <section data-testid="workspace-analyses" data-state={runs === null ? "checking" : runs === "down" ? "down" : "listed"} aria-label="Finished analyses">
          <h2>Finished analyses</h2>
          {runs === null ? <p className="wk-side-note">Loading your analyses…</p>
            : runs === "down" ? <p className="wk-side-note" data-testid="analyses-down">Your past analyses could not be loaded. Reload to try again.</p>
            : runs.length ? (
              <>
                <ul>
                  {(allRuns ? runs : runs.slice(0, RUNS_SHOWN)).map((run) => {
                    const words = answerWords(run.answer, printed);
                    return (
                      <li key={run.job_id} data-run={run.job_id}>
                        {/* in the coupon workspace, as it was solved; where this tab keeps nothing, its results in the viewer's own page */}
                        <button type="button" className="wk-item" title={[run.coupon, words ? words.facts.join(" · ") : "", runWhen(run.finished_at)].filter(Boolean).join("\n")}
                          onClick={() => go(askToOpen(tabStorage(), run.job_id) ? workspace("fea").href : `/workspace/fea/view?job=${encodeURIComponent(run.job_id)}`)}>
                          <span className="wk-item-name">{run.coupon}</span>
                          {words ? <span className="wk-item-about" ><span data-testid="analysis-answer"><strong>{words.verdict}</strong> at {words.loading}</span>{words.facts.length ? ` · ${words.facts.join(" · ")}` : ""}</span> : null}
                        </button>
                      </li>
                    );
                  })}
                </ul>
                {!allRuns && runs.length > RUNS_SHOWN
                  ? <button type="button" className="wk-more" onClick={() => setAllRuns(true)} data-testid="analyses-all">Show all {runs.length}</button> : null}
              </>
            ) : <p className="wk-side-note" data-testid="analyses-none">None yet.</p>}
        </section>
      ) : null}
    </aside>
  );
}
