/**
 * The studio's calls to the API (ADR-0051, ADR-0050 amendment 1). Every answer's shape is checked at runtime before it is shown:
 * the browser draws what the fea package wrote and computes nothing (ADR-0001).
 */
import { StoreError, type ConversationKind, type ConversationListed, type ConversationStore, type KeptEntry, type StoreFault } from "./conversation";
import { readSizeLimits, type SizeLimits } from "./size-limits";
import type { RepairAnswer, RepairBond, RepairDescription, RepairPliesJob, RepairShape, RepairSolve } from "./repair";
import { jointSent, type JointAnswer, type JointCheck, type JointCheckAsk, type JointReport, type JointTable } from "./joint";
import type { BoltedWorkedOut, BoltedReport, BoltedTable } from "./bolted";
import type { ScarfCompared, ScarfReport, ScarfShown, ScarfTable } from "./scarf";
import type { JointCompareAsk, JointCompared, JointComparison } from "./joint-compare";
import { casesKept, type JointCased, type JointCasesAsk, type JointCasesFound } from "./joint-cases";
import type { RepairChange, RepairChangePreview, RepairHeld, RepairSweep, RepairSweepAnswer } from "./repair-chat";
import { safetyAsked, type RepairSafety } from "./repair-factor";
import type { FactorSaid } from "./repair-safety";
import type { WingAnswer, WingDescription, WingFeCheck, WingShape } from "./wing";
import type { PartRepair, PartRepairAsk, PartRepairJob } from "./part-repair";
import { keptRuns, readRuns, type DamageRun } from "./part-changes";
import { readDamagedPart, readKeptDamage, type DamagedStateName, type PartDamageAsk, type PartDamageJob , type KeptDamage } from "./part-damage";
import type { PlyChange, WingChangePreview } from "./wing-chat";
import type { Checklist, StudioValues } from "./studio-form";
import { readRepairConfirmed, readRepairReading, type RepairConfirmed, type RepairReading } from "./repair-reading";
import { readReading, type Reading } from "./reading";
import { readQARecord, type QARecord } from "./qa";
import { readShapeParts, type ModelDownload, type ShapeParts } from "./model-shape";
import { readSuggestion, type Suggestion } from "./result-suggestion";
import { readRepairSuggestion, type RepairSuggestion } from "./repair-suggestion";
import { readWingSuggestion, type WingSuggestion } from "./wing-suggestion";
import { readDesignSearch, type RepairFound, type RepairSearch, type WingFound, type WingSearch } from "./design-search";
import { actorOf } from "./page-actor";
import { ANALYSIS_UNAVAILABLE, ANSWER_UNREADABLE, customerText, DOWNLOAD_LABELS, failedText, FILE_URL_KEY, JOB_GONE, RESULTS_UNREADABLE, sentence } from "./studio-copy";

export const ACTOR = actorOf("studio");
export const POLL_MS = 2000;
/** The most characters of one message to the assistant, as the API takes it (`MAX_MESSAGE` in `api/src/anisotropy_api/schemas.py`, ADR-0144
 * amendment 4): a problem stated whole, with its geometry, materials and load, fits in one message. */
export const MAX_MESSAGE = 6000;
/** `queued` with the hosted tier's job queue (ADR-0056 amendment 3): filed, waiting for a free solver; the message says what for. */
export type JobState = "queued" | "running" | "done" | "stopped" | "refused";
/** Still going: queued for a solver or running; the page keeps polling. */
export const isActive = (state: JobState | undefined | null): boolean => state === "queued" || state === "running";
export type JobStatus = {
  job_id: string; state: JobState; actor: string; started_at: string; finished_at: string | null; coupon: string | null; attempt: string | null;
  message: string | null; stage: string | null; stages_done: string[]; stages: string[]; outputs: Record<string, string>; run_id: string | null;
  log_tail: string[];
  /** The result's one line once the solve and the CalculiX record are done, while the drawings and the package are still made
   * (ADR-0064); `documents` is then "building", and once the job is done "written" or what is missing and why. */
  result?: string | null; documents?: string | null;
  /** When a solver took the queued job up, and the seconds of each of the tool's stages and of the solver's phases around it
   * (restore_s, lock_wait_s, gate_s, upload_s), as far as the job got (ADR-0056 amendment 6). */
  claimed_at?: string | null; timings?: Record<string, number>;
  /** A done run's answer in a few values, for the list of past analyses (ADR-0109); read with `readJobAnswer` before it is shown. */
  answer?: unknown;
  /** The report asked for after the run (ADR-0064 amendment 3): "writing" while its PDF is typeset, "failed" when the last try did not
   * write it; once written it is the output `document`. */
  report?: "writing" | "failed" | null;
};
export type CheckAnswer = { run_id: string | null; state: "ready" | "blocked"; designation: string | null; checklist: Checklist; preview: Preview | null };
export type Preview = {
  units: string; labels: Record<string, string>;
  coupon: { designation: string | null; title: string; kind: string; test: string; card: [string, string][]; layup: string };
  geometry: { length: number; width: number; tab_length: number; hole_diameter: number | null; thickness: number;
    span?: number | null; overhang?: number | null; load_span?: number | null };
  mesh: { nodes: number[][]; quads: number[][]; node_sets: Record<string, number[]>; element_sets: Record<string, number[]>; order: number; mesher: string;
    node_count: number; element_count: number };
  held: { set: string; through: string | null; dofs: number[]; directions: string[]; nodes: number }[];
  /** The first load; null only on a plate's shape that states no load yet (`shape`). */
  loaded: { set: string; through: string | null; control: string; dof: number; direction: string; value: number; unit: string; nodes: number } | null;
  /** On a plate that does not state its supports or its loads yet: the lists still missing. The mesh and regions are shown to be clicked,
   * nothing is drawn for a missing list, and the setup stays blocked (ADR-0101 amendment 1). Absent on a model the setup built. */
  shape?: ("supports" | "loads")[];
  /** `range` on an imported model's pressure stated element by element (ADR-0105): its least and its greatest; `value` is then the largest in magnitude. */
  loads?: { set: string; through: string | null; control: string; dof: number; direction: string; value: number; unit: string; nodes: number; range?: [number, number];
    /** A pressure spread over its area other than uniformly (ADR-0054 amendment 2): "sine", the value at the area's middle. */
    distribution?: string }[];
  regions?: { edges: string[]; areas: string[] } | null;
  plies: { index: number; angle: number; thickness: number; z_bottom: number; z_top: number; material: string }[];
  material: { name: string; source: string; rights: string; E1: number; E2: number; G12: number; nu12: number; G13: number; G23: number;
    strengths: Record<string, number> | null; f12_star: number | null; criteria: string[]; citation_lines: string[]; ply_thickness: number; plies: number };
  probes: { nodes: Record<string, { index: number; xy: number[] }>; elements: Record<string, { index: number; xy: number[] }> };
  quality?: { summary: QualitySummary; per_element: Record<string, number[]> };
};
/** The working behind an answer (ADR-0103), as the package wrote it: for the first ply to fail by each criterion, the steps from the
 * ply's strain to the loading at first-ply failure, each with the values put in and its formulas in LaTeX. Every number is the package's. */
export type WorkingRow = { symbol: string; value: number; unit: string; what: string };
export type WorkingEquation = { formula: string | null; substituted: string; result: { symbol: string; value: number; unit: string } | null };
export type WorkingStep = { id: string; title: string; source: string; text: string; given: WorkingRow[]; equations: WorkingEquation[]; note?: string };
export type WorkingChain = { ply: number; angle: number; element: string; face: string | null; where: string; factor: number; steps: WorkingStep[] };
export type Working = { basis: "gauge" | "whole"; digits: { given: number; result: number }; criteria: Record<string, WorkingChain> };
export type QualitySummary = { elements: number; acceptable: boolean; measures: Record<string, { word: string; worst: number; element: number; threshold: number; warns: string; over: number }> };
/** One value per ply (a membrane solve), or one per face of the ply, bottom then top (a shell solve, ADR-0053); `Fields.mesh.faces` says which. */
export type Faced<T> = T | T[];
/** The ends of a field as the package wrote them: [min, max], or [null, null] where no value was finite. */
export type Span = [number | null, number | null];
export type Extreme = { value: number; element: number; label: string; ply: number; angle: number; xy: number[]; face?: string | null };
export type FirstPlyFailure = { factor: number; index: number; element: number; label: string; ply: number; angle: number; mode: string; place: string;
  touches_grip: boolean; tied_plies: number[]; xy: number[]; face?: string | null;
  /** ADR-0108: inside the stand-off from a tab line without touching a gripped node; absent on a result solved before it. */
  near_tab?: boolean;
  /** ADR-0108 amendment 5: on a plate without grips, whether the element has a node the supports hold, where its stress changes as the mesh is
   * refined; absent on a coupon and on a result solved before it. */
  touches_held?: boolean;
  /** ADR-0108 amendment 6: on a plate without grips, whether the element has a node where a held edge meets a free one, which is marked on a plate
   * loaded in its plane only, where the stress there has no single value; absent where `touches_held` is absent and on a result solved before it. */
  at_held_corner?: boolean;
  /** ADR-0085: whether a ply fails at the applied loading (R at or below 1), and the loading at first-ply failure, R times the applied value and the
   * reaction, as the package wrote them; absent on older jobs. */
  fails?: boolean; at_failure?: AtFailure | null };
export type AtFailure = { applied: number; unit: string; reaction: number; reaction_unit: string; every_load: boolean;
  /** A plate solved with nonlinear geometry (ADR-0142): the share of the applied loading at which the ply reaches its limit, and the two
   * load levels it lies between. Such a result has `at_failure` null for a ply that holds: its answer does not scale with the load. */
  fraction?: number; between?: [number, number] };
/** What only a solve with nonlinear geometry has (ADR-0142): the load levels the plate was read at, as fractions of the applied loading;
 * the displacement of the node that moves most at each level beside the linear answer's straight line; the reaction and each
 * criterion's failure index at each level, read where the answer is read (`verdict.basis`: the gauge section of a plate that has one,
 * the whole model otherwise); and the linear answer's largest displacement with the ratio of the two. */
export type Followed = {
  solver: string; seconds: number; fractions: number[];
  curve: { node: number; label: string; xy: number[]; axis: string; unit: string; values: number[]; linear: number[] };
  reaction: number[]; index: Record<string, number[]>;
  linear: { value: number; largest: number; ratio: number | null; change_percent: number | null; change: "smaller" | "larger" | null }; fit: number; law: string };
/** The answer's basis (ADR-0085): the gauge section when the coupon has one, the whole model otherwise; an earlier failure outside it apart. */
export type Verdict = { basis: "gauge" | "whole"; earliest: string; factor: number; fails: boolean; outside_earlier: OutsideEarlier | null };
export type OutsideEarlier = { criterion: string; factor: number; fails: boolean; element: number; label: string; ply: number; angle: number; face: string | null;
  mode: string; place: string; touches_grip: boolean; near_tab?: boolean; xy: number[] };
/** Where the gauge section is read (ADR-0108): at least `stand_off` (the result's length unit) from each tab line, a `fraction` of the coupon's width
 * or of its gauge length (`of`), with the number of `Gauge` elements read and left out. */
export type GaugeReading = { stand_off: number; fraction: number; of: "width" | "gauge length"; tab_lines: number[]; elements: number; left_out: number };
/** A ply stress at its largest of one sign (or magnitude), with where it is; `ply` and `angle` on the extremes over every ply. Null when never reached. */
export type PlyExtreme = { value: number; element: number; label: string; xy: number[]; face: string | null; ply?: number; angle?: number } | null;
export type ExtremeSet = { S11: { tension: PlyExtreme; compression: PlyExtreme }; S22: { tension: PlyExtreme; compression: PlyExtreme };
  S12: { largest: PlyExtreme }; mises: { largest: PlyExtreme } };
export type PlyExtremes = { basis: "gauge" | "whole"; plies: ({ ply: number; angle: number } & ExtremeSet)[]; overall: ExtremeSet };
/** One mesh of an open-hole coupon's hole study: nodes round the hole, rings, the model's elements and the answer on it (the factor, or
 * the peak stress at the hole where the study settled that, `HoleStudy.on`). */
export type HoleMesh = { nodes: number; rings: number; elements: number };
/** The study of an open-hole coupon's hole rows (ADR-0030 amendment 13), as `fields.hole_summary` writes it: whether the answer settled,
 * the estimated error left (a fraction; null where the series did not move one way with shrinking steps), the rows the answer is on, the
 * rows it began on (the second solver's mesh), how many meshes were solved, whether the last series is the finest the element limit
 * allows, and the series the estimate is made on. The rows the answer is on carry their rings' growth, which the run's files are
 * written with (ADR-0129 amendment 7). */
export type HoleStudy = { settled: boolean; left: number | null; mark: number; rows: HoleMesh & { growth?: number; ring?: number }; first: HoleMesh; meshes: number;
  at_the_limit: boolean; most: number; series: (HoleMesh & { factor: number })[];
  /** What settled (ADR-0030 amendment 14): the answer's factor, or with no criterion the peak stress at the hole, in the result's stress
   * unit; absent on a result written before it, which is the factor. */
  on?: "factor" | "peak";
  /** The refined ring round the hole (ADR-0030 amendment 15), in hole radii: as built and as used, the wider ring of the last check
   * (null where the ring reached the plate's sides or no check was made), how far the answer moved there (a fraction, signed; null
   * where it was not solved), whether that held, and how many checks were made. Absent on a result solved before it. */
  ring?: HoleRing };
export type HoleRing = { built: number; used: number; checked: number | null; moved: number | null; held: boolean | null; checks: number };

/** A mesh of a bending coupon (ADR-0030 amendment 16): its element size, its columns across the width, its rows in each span between the
 * partition lines (the supports' and the nose's), those lines, and its elements; lengths in the result's length unit. */
export type BendMesh = { size: number; nx: number; y_seeds: number[]; partitions: number[]; elements: number };
/** The study of a bending coupon's mesh (ADR-0030 amendment 16), as `fields.bend_summary` writes it: what it settled (`on`: the answer's
 * factor, or with no criterion the largest sigma_1 on the loading nose's line; `bend`: the deflection under the nose, or under a set
 * travel the force the nose carries), whether both settled, the larger estimated error left (a fraction; null where a series did not move
 * one way with shrinking steps), the mesh the answer is on and the one it began on (the second solver's), how many meshes were solved,
 * whether the last series is the finest the element limit allows, and the series the estimates are made on. */
export type BendStudy = { on: "factor" | "peak"; bend: "deflection" | "force"; settled: boolean; left: number | null; mark: number; mesh: BendMesh;
  first: BendMesh; meshes: number; at_the_limit: boolean; most: number; series: { size: number; elements: number; factor: number; bend_value: number }[] };

/** A mesh of a plate (ADR-0030 amendment 17): its element size, its columns across the width and rows along the length, and its elements;
 * the size in the result's length unit. */
export type PlateMesh = { size: number; nx: number; ny: number; elements: number };
/** The study of a plate's mesh (ADR-0030 amendment 17), as `fields.plate_summary` writes it: what it settled (`on`: the answer's factor, or
 * with no criterion the largest sigma_1 over the plate), whether the answer and the largest deflection both settled, whether the answer
 * grows at a corner of the supports (`corner`, where the plate model's stress has no finite value, ADR-0108 amendment 8) and where it was
 * read on the last mesh, the larger estimated error left and each quantity's own (fractions; null where a series did not settle one way),
 * the mesh the answer is on and the one it began on (the second solver's), how many meshes were solved, whether the last series is the
 * finest the element limit allows, and the series the estimates are made on. */
export type PlateStudy = { on: "factor" | "peak"; settled: boolean; corner: boolean; where: number[] | null; left: number | null;
  left_each: { answer: number | null; deflection: number | null }; mark: number; mesh: PlateMesh; first: PlateMesh; meshes: number;
  at_the_limit: boolean; most: number; series: { size: number; elements: number; factor: number; deflection: number }[] };

export type Fields = {
  units: string; labels: Record<string, string>; coupon: Partial<Preview["coupon"]>; kernel?: string;
  mesh: { nodes: number[][]; quads: number[][]; node_labels: string[]; element_labels: string[]; node_sets: Record<string, number[]>;
    element_sets: Record<string, number[]>; node_count: number; element_count: number; plies: number; angles: number[];
    faces?: string[] | null; translations?: number;
    /** Each ply's thickness from the bottom face, in the result's length unit (ADR-0181): where a height through the laminate falls;
     * null for a model of several sections, absent on a result solved before it. */
    ply_thickness?: number[] | null;
    /** The elements the gauge section is read at (ADR-0108), null for a model without one; absent on a result solved before it. */
    gauge_elements?: number[] | null;
    /** The elements clamped inside a grip (ADR-0063 amendment 4): their strain and stress are the clamp's, drawn as the grip, not by value;
     * absent on a result solved before it. */
    held_elements?: number[];
    /** A plate held by its supports, with no grips (ADR-0108 amendment 6): the elements with a node its supports hold, and those beside a
     * point where a held edge meets a free one on a plate loaded in its plane, as the package marked them. Written for such a plate only,
     * so a reader tells it from a coupon by this mark, never by a set's name; absent on a coupon and on a result solved before it. */
    touching_held?: number[]; at_held_corners?: number[] };
  nodal: { displacement: number[][]; magnitude: number[]; reaction: number[][]; rotation?: number[][]; moment_reaction?: number[][];
    averages: { strain: (number | null)[][]; section_force: (number | null)[][]; laminate_stress?: (number | null)[][]; ply_stress_12: Faced<(number | null)[]>[][]; ply_mises: Faced<number | null>[][];
      failure_index: Record<string, (number | null)[]>; curvature?: (number | null)[][]; moment?: (number | null)[][]; shear_force?: (number | null)[][];
      /** Each ply's S13 and S23 on its two faces, a shell's alone (ADR-0053 amendment 2); absent from a job solved before them. */
      ply_transverse_shear_12?: (number | null)[][][][] };
    averages_note: string };
  element: { strain: number[][]; section_force: number[][]; centroids: number[][];
    /** The stress of the whole laminate, the section force over its thickness, in the model's axes x, y and xy (ADR-0111 amendment 7);
     * absent from a job solved before it. */
    laminate_stress?: number[][];
    curvature?: number[][]; moment?: number[][]; shear_force?: number[][]; shear_strain?: number[][];
    ply: {
      stress_12: Faced<number[]>[][]; stress_xy: Faced<number[]>[][]; strain_12: Faced<number[]>[][]; mises: Faced<number>[][];
      /** Tresca, the three principal stresses and the pressure of each ply (ADR-0066 amendment 2); absent from a job solved before them. */
      invariants?: Record<string, Faced<number>[][]>;
      /** A shell's shear stress through the thickness on both faces of every ply (ADR-0053 amendment 2), from the shear forces by the
       * plies' equilibrium: [S13, S23] in the ply's fibre axes, and [τxz, τyz] in the model's axes; absent from a membrane solve and from a
       * job solved before them. */
      transverse_shear_12?: number[][][][]; transverse_shear_xy?: number[][][][];
    };
    failure: Record<string, { ratio: Faced<number | null>[][]; index: Faced<number>[][]; mode: Faced<number>[][]; worst_ply: number[]; worst_face?: string[];
      element_index: number[] }>; modes: string[] };
  /** Per field (ADR-0063): `element` and `nodal` spans; a list per ply, and per ply and face, for the ply fields; per criterion for the failure index. */
  ranges?: Record<string, Record<string, unknown>>; ranges_note?: string;
  summary: { max_displacement: { value: number; node: number; label: string; xy: number[]; components: number[]; axis?: string };
    reaction: { set: string; value: number; sense: string; dof?: number }; applied: { control: string; value: number; unit: string; dof?: number; direction?: string; total_force?: number };
    max_ply: Record<string, Extreme>; fpf: Record<string, FirstPlyFailure>; earliest: string | null; equilibrium_residual: number; free_residual: number;
    /** The same over the gauge section alone, read past the stand-off from each tab line (`gauge_reading`, ADR-0108; before it, the Gauge elements
     * that touch no gripped node): what a test is compared with. Absent on older jobs. */
    isotropic?: boolean; fpf_gauge?: Record<string, FirstPlyFailure>; earliest_gauge?: string | null; gauge_reading?: GaugeReading | null;
    /** The gauge-centre element (ADR-0099 amendment 3): the one the hand check and the Verification table read, which a question that names
     * no place is answered at. Null for a model without a gauge section or with a hole at its centre; absent on a result solved before it. */
    gauge_centre?: { element: number; label: string; xy: number[]; basis: string } | null;
    /** The answer (ADR-0085): its basis, earliest criterion and verdict, and the largest ply stresses on that basis; absent on older jobs. */
    verdict?: Verdict | null; ply_extremes?: PlyExtremes;
    /** An open-hole coupon's laminate peak beside the hole over the far stress (Lekhnitskii's, along the pull), the largest its hole mesh is
     * measured for, and whether it is past that, where the answer is not known from this mesh (ADR-0030 amendment 12); absent otherwise. */
    hole_peak?: { peak: number; measured_to: number; beyond: boolean } | null;
    /** A run's study of an open-hole coupon's hole rows, refined until the answer settled or to the finest the element limit allows
     * (ADR-0030 amendment 13); absent on a quick solve and on a run of before it. */
    hole_study?: HoleStudy | null;
    /** A run's study of a bending coupon's mesh, refined until its answer and its bend settled or to the finest the element limit allows
     * (ADR-0030 amendment 16); absent on a quick solve and on a run of before it. */
    bend_study?: BendStudy | null;
    /** A run's study of a plate's mesh, refined until its answer and its largest deflection settled or to the finest the element limit
     * allows (ADR-0030 amendment 17); absent on a quick solve and on a run of before it. */
    plate_study?: PlateStudy | null;
    /** An open-hole coupon's peak stress at its hole (ADR-0030 amendment 14): the laminate's stress along the hole's edge, its plies'
     * mean through the thickness, read where the strength check reads the edge; null where no point lies on a hole. */
    hole_edge?: { value: number; element: number; label: string; xy: number[] } | null;
    /** present when the plate was solved with nonlinear geometry (ADR-0142) */
    followed?: Followed | null;
    /** A bending coupon read on its centre line at the loading nose, as a flexure test reports it (ADR-0089 amendment 10): where (`place`, in
     * words, at `x`, `y`) and the deflection there, signed (negative is down, against z). Only the keys the page reads; absent otherwise. */
    flexure?: { place: string; x: number; y: number; deflection: number } | null;
    /** A plate's largest displacement out of its plane against its thickness, `ratio` the one over the other, and whether that is past
     * where a linear solve holds (about half the thickness); absent on a model solved in
     * its plane and on a result solved before it (ADR-0142). */
    deflection?: { value: number; thickness: number; ratio: number; past_linear: boolean } | null;
    /** A shell's transverse shear energy over its bending energy, and whether that is above the share past which the laminate is thick for
     *  a shell (ADR-0053 amendment 5); null for a shell that barely bends, absent on a membrane's result and on one solved before it. */
    shell_thickness?: ShellThickness | null;
    /** The working behind the answer (ADR-0103); absent on a result solved before it, and where no criterion is worked. */
    working?: Working | null;
    /** CalculiX's numbers beside ours, from the comparison record and its `.frd` block (ADR-0030 amendment 6); absent on a job solved before it. */
    calculix?: CalculixBeside | null;
    /** Every ply's own peaks at the element centroids, each marked when its element touches a gripped node (ADR-0066); absent on older jobs. */
    ply_peaks?: PlyPeak[];
    /** Classical laminate theory for a gripped coupon: the reaction over the width as N_y, every ply at its middle (ADR-0066); null when it does not apply. */
    clt?: CltCheck | null;
    /** The mesh convergence study (ADR-0068): the kernel on the spec's mesh and its refinements, the validation quantities and the peaks on each; absent on older jobs. */
    convergence?: Convergence | null;
    /** The quantities the coupon's test standard reduces a test to (ADR-0072); absent without a standard or a strain measurement, and on older jobs. */
    test_method?: TestMethod };
  quality?: QualitySummary;
};
/** Each ply's peaks; `touches_held` and `at_held_corner` on a plate without grips (ADR-0108 amendments 5 and 6), as on `FirstPlyFailure`. */
export type PlyPeak = { ply: number; angle: number } & Record<"S11" | "S22" | "S12", { value: number; element: number; label: string; xy: number[]; face: string | null; touches_grip: boolean;
  touches_held?: boolean; at_held_corner?: boolean }>;
/** One mesh of the convergence study: its size, the solve's seconds, and ADR-0066's quantities on it (ADR-0068). An open-hole coupon's
 * mesh (amendment 1) has its label ("own mesh", "mesh coarser by 1.5"), its hole's nodes and rings, and the hole's own values as the answer reads them. */
export type ConvergenceMesh = { factor: number; label?: string; nx: number; ny: number; elements: number; nodes: number; solve_s: number; reaction: number; reaction_set: string;
  gauge_element: number; gauge_probe?: string | null; gauge_xy: number[]; gauge_strain: number[]; plies: { ply: number; angle: number; stress_12: number[] }[];
  peaks: { ply: number; angle: number; s1: number; element: number; touches_grip: boolean }[]; fpf: Record<string, number>; fpf_gauge: Record<string, number>;
  hole_nodes?: number; rings?: number; element_size?: number;
  hole?: { kt: number; edge: { angle: number; value: number }[]; across: { radii: number; value: number }[] } };
/** The study: `studied` false with the reason when it does not cover the coupon; else the meshes, each quantity's change from the previous mesh
 * (null for the first; a fraction of the finer value, of a triple's largest component) and whether each group settled (last change under `settled_below`). */
export type Convergence = { studied: boolean; reason?: string; units: string | null; factors: number[]; cap: number; settled_below: number; meshes: ConvergenceMesh[];
  left_out: { factor: number; label?: string; elements: number; reason: string }[]; kernel?: string; note?: string;
  /** "finer": refinements of the coupon's mesh; "coarser": an open-hole coupon's own mesh and two coarser before it (ADR-0068 amendment 1). */
  steps?: "finer" | "coarser";
  changes?: { reaction: (number | null)[]; gauge_strain: ((number | null)[] | null)[]; plies: { ply: number; stress_12: ((number | null)[] | null)[] }[];
    peaks: { ply: number; s1: (number | null)[] }[]; fpf: Record<string, (number | null)[]>; fpf_gauge: Record<string, (number | null)[]>;
    hole?: { kt: (number | null)[]; edge: ((number | null)[] | null)[]; across?: ((number | null)[] | null)[] } };
  settled?: Record<"reaction" | "gauge_strain" | "plies" | "peaks" | "fpf" | "fpf_gauge", boolean> & Partial<Record<HoleGroup, boolean>> };
/** An open-hole coupon's own groups in the mesh study (ADR-0068 amendment 1). */
export type HoleGroup = "hole_kt" | "hole_edge" | "hole_across";
/** A test standard's quantities from the solved coupon (ADR-0072), every number in the stated units, written by the package. */
export type TestMethod = {
  designation: string | null; width: number; thickness: number; area: number; force: number; stress: number;
  units: { length: string; area: string; force: string; stress: string; modulus: string };
  hole: { diameter: number; net_area: number; net_stress: number; width_to_hole: number; hole_to_thickness: number } | null;
  laminate_theory: { modulus: number; poisson: number; note: string; isotropic?: boolean };
  /** The standard's own words for the shared formulas (D3039's chord over the gross area, D638's modulus of elasticity over the narrow
   * section); absent from a package written before ADR-0075 part 2, which read D3039's. */
  reduction?: { area: string; area_clause: string; stress_clause: string; strain_clause: string; modulus: string; modulus_clause: string; range: string;
    poisson_clause: string };
  strain: { device: string; gauge_length: number; modelled_length: number; nodes: string[]; x: number[]; value: number; microstrain: number; poisson: number | null;
    chord: { from: number; to: number; stress_from: number; stress_to: number; force_from: number; force_to: number; modulus: number } } | null;
  fpf: Record<string, { factor: number; force: number; stress: number; net_stress?: number; strain?: number; microstrain?: number; place: string | null }>;
  fpf_basis: string; earliest: string | null; note_b: boolean;
};
export type CltCheck = { Ny: number; width: number; strain: number[]; plies: { ply: number; angle: number; stress_12: number[] }[]; note: string };
/** One ply's peaks in its own fibre axes read from the `.frd`'s bricks: nodal, extrapolated, as a viewer would show them per ply (ADR-0066).
 *  `s1_max` and `s2_max` are the largest signed values; `s1_max_abs` and `s2_max_abs` the values at the largest magnitude, signed, the
 *  definition of our own per-ply peaks, absent from a record written before they were added. */
export type FrdPly = { ply: number; angle: number; fibre: number; nodes: number; s1_max?: number; s1_max_node?: number; s1_max_xyz?: number[]; s2_max?: number; s2_max_node?: number;
  s1_max_abs?: number; s1_max_abs_node?: number; s1_max_abs_xyz?: number[]; s2_max_abs?: number; s2_max_abs_node?: number; s2_max_abs_xyz?: number[];
  t12_max_abs?: number; t12_max_abs_node?: number; gauge_s1_max?: number; gauge_s1_max_node?: number };
export type ShellThickness = { shear_share: number; limit: number; thick: boolean; direction_spread?: number | null };
export type CalculixBeside = {
  record: string; units: string; tolerance: number; agree: string;
  /** The values that differ, in one sentence: each quantity and where, the two solvers' furthest-apart values and that difference against
   *  the largest value compared beside it (`fea` report.differing_words); null when every value agrees, absent on a run written before it. */
  differs?: string | null;
  /** The same values as a customer reads them: each quantity, where, and its share of the largest of its kind compared, with no counts
   *  and no raw values (`fea` report.differing_brief; the founder, 2026-12-02); null when every value agrees, absent before it was added. */
  differs_brief?: string | null;
  reaction: { calculix: number; ours: number; difference: string; agrees: boolean } | null;
  gauge_element: string | null;
  /** Each ply's σ₁ / σ₂ / τ₁₂ at `gauge_element`, ours and the reference solver's; a shell's ply twice, its bottom face then its top (`face`),
   *  absent on a membrane's and on a run written before it. */
  gauge: { ply: number; face?: string | null; ours: (number | null)[]; calculix: (number | null)[]; agrees: (boolean | null)[] }[];
  /** The gauge element's mean strain [eps_x, eps_y, gamma_xy], ours and CalculiX's (ADR-0066); absent on a record without the strain group. */
  gauge_strain?: { ours: (number | null)[]; calculix: (number | null)[]; agrees: (boolean | null)[] };
  /** CalculiX's strain at the strain measurement and its chord modulus, beside ours on the same twin (ADR-0072); absent without one. */
  test_method?: { calculix: { strain: number; modulus: number }; ours: { strain: number; modulus: number }; agrees: boolean; difference: string; nodes: string[] } | null;
  frd: (Record<string, unknown> & { nodes: number; mises_max: number; mises_max_node: number; mises_max_xyz: number[]; syy_max: number; syy_max_node: number;
    sxx_max: number; sxx_min: number; gauge_mises_max?: number; gauge_syy_max?: number; gauge_from?: number; gauge_to?: number; plies?: FrdPly[] }) | null;
};
export type Explanation = { writer: string; facts: Record<string, unknown>; sentences: string[]; setup_sentences: string[] };
export type CouponSummary = { name: string; designation: string | null; kind: string; test: string; title: string; layup: string; status: string | null;
  accepted: string | null; attempts: number; category: string | null; problem?: string | null };

/** A failed call in words the page may show, with the answer's status and, for an API that keeps no records, `RECORDS_OFF`. */
export class StudioError extends Error {
  constructor(message: string, public status?: number, public code?: string) { super(message); }
}
/** The header an API that keeps no records puts on its 503, and the code the page gives that answer (ADR-0091 amendment 2). */
export const RECORDS_HEADER = "X-Anisotropy-Records";
export const RECORDS_OFF = "records_off";
/** The refusals a user can act on: their words are shown when fit to show. Any other status says what failed and what to do
 * (`failedText`, audit fea-run-48), an outage says so, and a job that is gone says so (audit fea-screens-2). */
const ACTIONABLE = new Set([400, 409, 422, 429]);

/** An answer the page cannot read: the reason to the console, the plain words to the screen (audit fea-run-48). */
function unreadable(reason: string, shown = ANSWER_UNREADABLE): StudioError {
  console.warn(`the analysis service's answer could not be read: ${reason}`);
  return new StudioError(shown);
}

function isObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function base(url: string): string { return url.replace(/\/+$/, ""); }
/** A path of the API, for a module beside this one that calls it (`lib/agent-requests.ts`). */
export const apiPath = (apiBase: string, path: string): string => `${base(apiBase)}${path}`;
/** A call to the API as this module makes its own: its headers, its outage and refusal words (`StudioError`). */
export const studioCall = (url: string, init: RequestInit & { signal?: AbortSignal }, what: string): Promise<unknown> => call(url, { ...init, headers }, what);

/** A call to the API: its answer, or a `StudioError` in words the page may show. `what` names the request in the product's words
 * ("starting the analysis"); it heads a refusal that is not a sentence of its own and picks the words of a failure (`failedText`). */
async function call(url: string, init: RequestInit & { signal?: AbortSignal }, what: string, notFound?: string): Promise<unknown> {
  const response = await send(url, init);
  return answered(response, await response.text(), what, notFound);
}

/** The request itself: the API's response, or a `StudioError` for an outage. */
async function send(url: string, init: RequestInit & { signal?: AbortSignal }): Promise<Response> {
  try {
    // Same-origin credentials: hosted, the page and /api share anisotropy.dev, so the browser sends the Access sign-in cookie
    // and Access lets the call through (ADR-0056); locally the API is another origin and gets no cookie, as before.
    return await fetch(url, { ...init, credentials: "same-origin", cache: "no-store" });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new StudioError(ANALYSIS_UNAVAILABLE); // an outage: what happened and what to do, the same words as the calculator's
  }
}

/** A response's JSON answer, or its refusal as a `StudioError` in words the page may show. */
function answered(response: Response, text: string, what: string, notFound?: string): unknown {
  let payload: unknown = null;
  const code = response.headers?.get(RECORDS_HEADER) === "off" ? RECORDS_OFF : undefined;
  try { payload = text ? JSON.parse(text) : null; }
  catch {
    if (response.status >= 500) throw new StudioError(ANALYSIS_UNAVAILABLE, response.status, code);
    throw unreadable(`${what}: not JSON (status ${response.status})`);
  }
  const detail = isObject(payload) ? payload.detail : null;
  const message = typeof detail === "string" ? detail
    : Array.isArray(detail) ? detail.map((d) => (isObject(d) ? `${(d.loc as unknown[] | undefined)?.filter((p) => p !== "body").join(".")}: ${d.msg}` : String(d))).join("; ")
    : `status ${response.status}`;
  if (response.status >= 500) {
    if (!code) console.warn(`${what}: status ${response.status}: ${message}`); // the service's own words stay in the console
    throw new StudioError(ANALYSIS_UNAVAILABLE, response.status, code);
  }
  if (!response.ok) {
    if (response.status === 404 && notFound) throw new StudioError(notFound, 404);
    // the API's own words when the user can act on them and they are fit to show (ADR-0091); otherwise what failed and what to do
    const shown = ACTIONABLE.has(response.status) && !/^status \d+$/.test(message) ? customerText(message) : null;
    if (!shown) console.warn(`${what}: status ${response.status}: ${message}`);
    // a refusal written as a sentence ("Another analysis is running. Wait for it to finish, then run this one.") stands alone
    const said = shown ? (/^[A-Z][\s\S]*[.!?]$/.test(shown) ? shown : `${sentence(what)}: ${shown}`) : failedText(what);
    throw new StudioError(said, response.status);
  }
  return payload;
}

const headers = { "Content-Type": "application/json", "X-Anisotropy-Actor": ACTOR };

export function readChecklist(payload: unknown): Checklist {
  if (!isObject(payload) || !Array.isArray(payload.items) || (payload.state !== "ready" && payload.state !== "blocked")
    || !payload.items.every((item) => isObject(item) && typeof item.id === "string" && typeof item.label === "string" && typeof item.state === "string"
      && typeof item.message === "string" && Array.isArray(item.rows))) {
    throw unreadable("the setup check's checklist");
  }
  return payload as unknown as Checklist;
}

/** The `coupon.kind` of a model brought in as a file (ADR-0105): it is drawn as it stands, with or without a load. */
export const IMPORTED_KIND = "imported";

/** A shape's `shape`: the missing lists by name, at least one. Only a shape may come with no load. */
const isShape = (value: unknown): boolean => Array.isArray(value) && value.length > 0 && value.every((name) => name === "supports" || name === "loads");

export function readPreview(payload: unknown): Preview {
  if (!isObject(payload) || !isObject(payload.mesh) || !Array.isArray(payload.mesh.nodes) || !Array.isArray(payload.mesh.quads)
    || !Array.isArray(payload.held) || !(isObject(payload.loaded) || (payload.loaded === null && (isShape(payload.shape) || (isObject(payload.coupon) && payload.coupon.kind === IMPORTED_KIND)))) || !Array.isArray(payload.plies) || !isObject(payload.geometry) || !isObject(payload.coupon)
    || typeof payload.units !== "string") {
    throw unreadable("the preview");
  }
  return payload as unknown as Preview;
}

export function readFields(payload: unknown): Fields {
  if (!isObject(payload) || !isObject(payload.mesh) || !Array.isArray(payload.mesh.nodes) || !Array.isArray(payload.mesh.quads)
    || !isObject(payload.nodal) || !Array.isArray(payload.nodal.displacement) || !isObject(payload.element) || !isObject(payload.summary)
    || !isObject(payload.summary.max_displacement) || !isObject(payload.summary.fpf) || typeof payload.units !== "string" || !isObject(payload.labels)) {
    throw unreadable("the fields", RESULTS_UNREADABLE);
  }
  const mesh = payload.mesh as Record<string, unknown>;
  if ((payload.nodal as Record<string, unknown[]>).displacement.length !== (mesh.nodes as unknown[]).length) throw unreadable("the fields do not match their mesh", RESULTS_UNREADABLE);
  return payload as unknown as Fields;
}

export function readExplanation(payload: unknown): Explanation {
  if (!isObject(payload) || typeof payload.writer !== "string" || !Array.isArray(payload.sentences) || !payload.sentences.every((s) => typeof s === "string")) {
    throw unreadable("the explanation", RESULTS_UNREADABLE);
  }
  return { writer: payload.writer, facts: isObject(payload.facts) ? payload.facts : {}, sentences: payload.sentences as string[],
    setup_sentences: Array.isArray(payload.setup_sentences) ? (payload.setup_sentences as string[]) : [] };
}

export function readJob(payload: unknown): JobStatus {
  if (!isObject(payload) || typeof payload.job_id !== "string" || typeof payload.state !== "string" || !isObject(payload.outputs)
    || !Array.isArray(payload.stages_done) || !Array.isArray(payload.log_tail)) {
    throw unreadable("the job's status");
  }
  return payload as unknown as JobStatus;
}

export async function checkSetup(apiBase: string, values: StudioValues, signal?: AbortSignal, projectId: string | null = null): Promise<CheckAnswer> {
  const body = { values, ...(projectId ? { project_id: projectId } : {}) }; // the project the derived designation is written back to (ADR-0062 part 6)
  const payload = await call(`${base(apiBase)}/v1/coupon-jobs/check`, { method: "POST", headers, body: JSON.stringify(body), signal }, "the setup check");
  if (!isObject(payload)) throw unreadable("the setup check");
  const checklist = readChecklist(payload.checklist);
  const preview = payload.preview === null || payload.preview === undefined ? null : readPreview(payload.preview);
  return { run_id: typeof payload.run_id === "string" ? payload.run_id : null, state: checklist.state, designation: checklist.designation, checklist, preview };
}

/** The live solve (ADR-0086): the setup check and, when nothing blocks, our kernel's fields and explanation, a preview with no mesh study
 * and no CalculiX; `seconds` at the API, `warm` when a warm worker answered. Every number is the fea package's (ADR-0051). */
export type LiveAnswer = CheckAnswer & { fields: Fields | null; explanation: Explanation | null; seconds: number; warm: boolean;
  timings: Record<string, number> };

export async function liveSolve(apiBase: string, values: StudioValues, signal?: AbortSignal, projectId: string | null = null): Promise<LiveAnswer> {
  const body = { values, ...(projectId ? { project_id: projectId } : {}) };
  const payload = await call(`${base(apiBase)}/v1/coupon-jobs/live`, { method: "POST", headers, body: JSON.stringify(body), signal }, "the preview");
  if (!isObject(payload)) throw unreadable("the live solve");
  const checklist = readChecklist(payload.checklist);
  const preview = payload.preview === null || payload.preview === undefined ? null : readPreview(payload.preview);
  const fields = payload.fields === null || payload.fields === undefined ? null : readFields(payload.fields);
  const explanation = payload.explanation === null || payload.explanation === undefined ? null : readExplanation(payload.explanation);
  const timings = isObject(payload.timings) ? Object.fromEntries(Object.entries(payload.timings).filter(([, v]) => typeof v === "number")) as Record<string, number> : {};
  return { run_id: typeof payload.run_id === "string" ? payload.run_id : null, state: checklist.state, designation: checklist.designation, checklist, preview,
    fields, explanation, seconds: typeof payload.seconds === "number" ? payload.seconds : 0, warm: payload.warm === true, timings };
}

/** The programs the model is written for on request (ADR-0129), and how each file is named on the page: the customer's own program,
 * named as the file that opens in it (`ALLOWED_PHRASE` in `studio-copy.ts` for the first). */
export type ModelProgram = "abaqus" | "ansys";
/** The menu's files and their names on the page: the two above and the model's shape as a STEP file for a CAD program (ADR-0146). */
export const MODEL_FILE_LABELS: Record<ModelDownload, string> = { abaqus: "Abaqus input file (.inp)", ansys: "Ansys input file (.cdb)", step: "CAD (STEP)" };
/** How the engineer's own program opens the file (ADR-0129 amendment 5), said under the file wherever the page offers it and in the
 * assistant's answer: Abaqus/CAE's File > Import > Part reads the mesh alone, and a job made from it has no elements ("THIS MODEL HAS
 * EITHER INCORRECT OR NO ELEMENT DEFINITIONS"). The file says the same in its first lines. The menus are the program's own, so the line
 * names no program (ADR-0091). Nothing is said for a program whose menus were not tried with the file. */
export const MODEL_FILE_OPENING: Partial<Record<ModelProgram, string>> = {
  abaqus: "Open it with File > Import > Model, then create the job from the model that makes. File > Import > Part brings in the mesh only, so a job from it has no elements.",
};
const MODEL_FILE_HEADER = "X-Anisotropy-Model-File";
const MODEL_PARTS_HEADER = "X-Anisotropy-Model-Parts"; // a STEP file's part table (ADR-0146)
const MODEL_FILE_ENDINGS: Record<ModelDownload, string> = { abaqus: "-abaqus.inp", ansys: "-ansys.cdb", step: ".step" };

/** The model the rows build, as a file for the engineer's own program (ADR-0129) or its shape as a STEP file (ADR-0146): the fea
 * package writes it from the rows as they stand, with no solve; the page computes nothing and changes nothing in it. A setup the check
 * stops is refused in the API's words. `parts` is the part table that comes with a STEP file, null for the other files. */
export async function modelFile(apiBase: string, values: StudioValues, program: ModelDownload, signal?: AbortSignal): Promise<{ name: string; text: string; parts: ShapeParts | null }> {
  const response = await send(`${base(apiBase)}/v1/coupon-jobs/model?program=${program}`, { method: "POST", headers, body: JSON.stringify({ values }), signal });
  const text = await response.text();
  if (!response.ok) answered(response, text, "the model file");
  if (!text) throw unreadable("the model file: empty");
  const named = response.headers?.get(MODEL_FILE_HEADER) ?? "";
  const parts = program === "step" ? readShapeParts(response.headers?.get(MODEL_PARTS_HEADER)) : null;
  return { name: /^[A-Za-z0-9._-]+$/.test(named) ? named : `model${MODEL_FILE_ENDINGS[program]}`, text, parts };
}

/** A model brought in as an Abaqus input file (ADR-0105). `reading` is what the reader took from the file and what it skipped, in counts
 * and names; lengths in the units stated. Every value is the fea package's. */
export type ImportReading = {
  heading: string; units: string; unit_labels: Record<string, string>;
  parts: number; instances: number; moved?: { instance: string; by: number[]; turned_deg?: number; about?: number[] }[]; nodes: number; reference_nodes: number; elements: number; element_types: Record<string, number>;
  node_sets: number; element_sets: number; couplings: number;
  sections: { element_set: string; plies: number; symmetric: boolean; thickness: number; materials: string[]; rotation_deg: number }[];
  layup: string;
  /** `softens`: the material states Hashin's damage with the energies its modes soften by (ADR-0105 amendment 2). */
  materials: { name: string; kind: string | null; strengths: boolean; softens?: boolean }[]; step: string | null;
  /** "explicit" for an explicit dynamic step, read as a slow pull; `moves`, each boundary whose move the file states by an amplitude
   * or a velocity, with the whole move it comes to (amendment 9). */
  procedure?: string | null;
  moves?: { set: string; dof: number; move: number; amplitude: string | null; velocity: number | null; over: number | null }[];
  boundaries: number; concentrated_loads: number; pressures: number; edge_loads?: number; skipped: string[]; notes: string[]; warnings: string[];
};
/** One kind of thing a refused file holds that is not read (ADR-0105 amendment 1): in an engineer's words, as the file writes its first,
 * and every line it is on. */
export type UnreadKind = { what: string; keyword: string; lines: number[] };
/** The import's answer: `refused` (the file is outside what is read, or the units; `problem` says why and on which line, and `unread`
 * lists every kind of thing in it that is not read), `read` (taken, but not solved as it stands; `problem` says why) or `solved`, with the
 * fields, the answer and its explanation as a live solve has them. */
export type ImportedModel = {
  run_id: string | null; state: "refused" | "read" | "solved"; name: string; units: string;
  problem: { message: string; line: number | null; unread: UnreadKind[] } | null; reading: ImportReading | null;
  preview: Preview | null; fields: Fields | null; explanation: Explanation | null; seconds: number; warm: boolean;
  /** A model whose plies soften by fracture energies, followed to failure as its boundary moves (amendment 9); null for any other. */
  pull: ImportedPull | null;
};
/** An imported model followed to failure (ADR-0105 amendment 2), as a part's answer holds a pull: its `progressive` and its check of the
 * largest force; each section's plies in the file's order, ply 1 the first it lists; the units to show forces and moves in beside N and
 * mm where the file is written in inches; and what the fields beside it are. The fields are the model's at the whole move the file
 * states with no ply failed. */
export type ImportedPull = {
  analysis: "progressive"; progressive: PartProgressive; checks: PartResultCheck[];
  regions: { id: string; walls: string[]; plies: { angle_degrees: number; material: string }[] }[];
  shown_in: { force: string; length: string } | null; first_solve: string;
};
/** The unit systems a model may be stated in; a file carries none, so the engineer says. */
export const MODEL_UNITS = ["mm-MPa", "m-Pa", "in-psi", "in-ksi"] as const;
export type ModelUnits = (typeof MODEL_UNITS)[number];
/** The largest file sent, the API's own limit: a larger one is refused here, before it is read into memory. */
export const MAX_MODEL_BYTES = 20_000_000;
/** The request header that carries the file's name, percent-encoded. */
export const MODEL_NAME_HEADER = "X-Anisotropy-Model-Name";

const isUnreadKind = (entry: unknown): entry is UnreadKind => isObject(entry) && typeof entry.what === "string" && typeof entry.keyword === "string"
  && Array.isArray(entry.lines) && entry.lines.length > 0 && entry.lines.every((line) => typeof line === "number");

export function readImportedModel(payload: unknown): ImportedModel {
  if (!isObject(payload) || (payload.state !== "refused" && payload.state !== "read" && payload.state !== "solved") || typeof payload.name !== "string"
    || typeof payload.units !== "string") throw unreadable("the import");
  const problem = isObject(payload.problem) && typeof payload.problem.message === "string"
    ? { message: payload.problem.message, line: typeof payload.problem.line === "number" ? payload.problem.line : null,
      unread: Array.isArray(payload.problem.unread) ? payload.problem.unread.filter(isUnreadKind) : [] } : null;
  const reading = isObject(payload.reading) && typeof payload.reading.elements === "number" && Array.isArray(payload.reading.skipped)
    && Array.isArray(payload.reading.warnings) && Array.isArray(payload.reading.notes) && Array.isArray(payload.reading.sections)
    && Array.isArray(payload.reading.materials) && isObject(payload.reading.element_types) ? (payload.reading as unknown as ImportReading) : null;
  if (payload.state === "refused" ? problem === null : reading === null) throw unreadable("the import: no reading");
  const fields = payload.fields === null || payload.fields === undefined ? null : readFields(payload.fields);
  if (payload.state === "solved" && fields === null) throw unreadable("the import: solved with no fields");
  return { run_id: typeof payload.run_id === "string" ? payload.run_id : null, state: payload.state, name: payload.name, units: payload.units, problem, reading,
    preview: payload.preview === null || payload.preview === undefined ? null : readPreview(payload.preview), fields,
    explanation: payload.explanation === null || payload.explanation === undefined ? null : readExplanation(payload.explanation),
    seconds: typeof payload.seconds === "number" ? payload.seconds : 0, warm: payload.warm === true, pull: readImportedPull(payload.pull) };
}

/** The pull of an imported model as the API passes it on; null where the answer holds none or one this page cannot draw. */
export function readImportedPull(value: unknown): ImportedPull | null {
  if (!isObject(value) || !isObject(value.progressive) || typeof value.progressive.says !== "string" || !Array.isArray(value.progressive.events)
    || !Array.isArray(value.checks) || !Array.isArray(value.regions)) return null;
  const regions = value.regions.filter((r): r is ImportedPull["regions"][number] => isObject(r) && typeof r.id === "string" && Array.isArray(r.walls)
    && Array.isArray(r.plies) && r.plies.every((p) => isObject(p) && typeof p.angle_degrees === "number" && typeof p.material === "string"));
  const shown = isObject(value.shown_in) && typeof value.shown_in.force === "string" && typeof value.shown_in.length === "string"
    ? { force: value.shown_in.force, length: value.shown_in.length } : null;
  return { analysis: "progressive", progressive: value.progressive as unknown as PartProgressive,
    checks: value.checks.filter((c): c is PartResultCheck => isObject(c) && typeof c.name === "string" && typeof c.says === "string"),
    regions, shown_in: shown, first_solve: typeof value.first_solve === "string" ? value.first_solve : "" };
}

/** Send a model's file to be read and solved as it stands (ADR-0105): the body is the file, the address carries the units stated and a
 * header the file's name, which stays out of the address. Nothing of the file is kept by the service. */
export async function importModel(apiBase: string, file: Blob, name: string, units: ModelUnits, signal?: AbortSignal): Promise<ImportedModel> {
  if (file.size > MAX_MODEL_BYTES) throw new StudioError(`This file is larger than ${MAX_MODEL_BYTES / 1e6} MB, the largest model read.`);
  const sent = { "Content-Type": "application/octet-stream", "X-Anisotropy-Actor": ACTOR, [MODEL_NAME_HEADER]: encodeURIComponent(name.slice(0, 200) || "model.inp") };
  const payload = await call(`${base(apiBase)}/v1/imported-models?units=${encodeURIComponent(units)}`, { method: "POST", headers: sent, body: file, signal }, "the import");
  return readImportedModel(payload);
}

/** The largest STEP file read into a plate (ADR-0147): the service's own limit (`STEP_LIMIT_BYTES`). */
export const MAX_STEP_BYTES = 5_000_000;
export type StepSizes = { length: string; width: string; thickness: string; hole_diameter: string | null };
export type StepLayup = { thickness: string; plies: number; difference: string; file_is: "the same" | "thicker" | "thinner" };
/** A flat panel read from a STEP file, as the service answered it (ADR-0147): the sizes found in the plate's units, every one the fea
 * package's, the typed changes that would set the size rows with their lines, and the layup's thickness beside the file's. A refusal
 * carries what the file holds and, when the plate's own check refused the sizes, the check's item. Nothing is changed by reading. */
export type StepRead = {
  state: "read" | "refused"; problem: string | null; check: { state: string; message: string; rows: string[] } | null;
  units: string | null; unit: string | null; found: StepSizes | null; file_unit: string | null; length_from: "axes" | "longer" | null;
  layup: StepLayup | null; then: { message: string; rows: string[] } | null; changes: PlanChange[]; done: string[];
};

const stringList = (value: unknown): string[] => (Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : []);

export function readStepRead(payload: unknown): StepRead {
  if (!isObject(payload) || (payload.state !== "read" && payload.state !== "refused")) throw unreadable("the file's answer: no state");
  const text = (value: unknown): string | null => (typeof value === "string" && value.trim() ? value : null);
  const item = (value: unknown) => (isObject(value) && typeof value.message === "string" ? { state: text(value.state) ?? "fail", message: value.message, rows: stringList(value.rows) } : null);
  const refused = payload.state === "refused";
  const found = payload.found;
  if (!refused && (!isObject(found) || !text(found.length) || !text(found.width) || !text(found.thickness))) throw unreadable("the file's answer: no sizes");
  const layup = payload.layup;
  const lies = layup !== null && isObject(layup) && typeof layup.plies === "number" && text(layup.thickness) && text(layup.difference)
    && (layup.file_is === "the same" || layup.file_is === "thicker" || layup.file_is === "thinner");
  const changes = Array.isArray(payload.changes) ? payload.changes.filter((c): c is PlanChange => isObject(c) && c.action === "row" && typeof c.key === "string" && typeof c.value === "string") : [];
  return {
    state: payload.state, problem: text(payload.problem), check: item(payload.check), units: text(payload.units), unit: text(payload.unit),
    found: refused || !isObject(found) ? null : { length: String(found.length), width: String(found.width), thickness: String(found.thickness), hole_diameter: text(found.hole_diameter) },
    file_unit: text(payload.file_unit), length_from: payload.length_from === "axes" || payload.length_from === "longer" ? payload.length_from : null,
    layup: lies ? (layup as StepLayup) : null, then: item(payload.then), changes: refused ? [] : changes, done: refused ? [] : stringList(payload.done),
  };
}

/** A file's bytes as base64, in pieces a browser's `btoa` takes. */
export function base64Of(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binary);
}

/** Send a STEP file to be read into the sizes of the plate as it stands (ADR-0147): the plate's rows and lists, and the file. Its name
 * is not sent. The service does not keep the file (its record of the read holds the file's size and digest, the sizes read and the unit
 * the file states, or a refusal's sentence), and nothing is changed: the answer's changes are applied, or not, by the page. */
export async function readStepFile(apiBase: string, content: { form: Record<string, string>; plate: unknown }, file: Blob, signal?: AbortSignal): Promise<StepRead> {
  if (file.size > MAX_STEP_BYTES) throw new StudioError(`This file is larger than ${MAX_STEP_BYTES / 1e6} MB, the largest CAD file read.`);
  if (!file.size) throw new StudioError("This file is empty.");
  const body = JSON.stringify({ content, file_base64: base64Of(new Uint8Array(await file.arrayBuffer())) });
  return readStepRead(await call(`${base(apiBase)}/v1/imported-shapes`, { method: "POST", headers, body, signal }, "reading the file"));
}

/** One change to try after a result (ADR-0152): the setup as the page holds it is previewed with the changes written rules offer for its
 * lowest margin, and the one that raises R the most comes back, or none with the reason. Nothing is changed: the page applies it, or not.
 * A busy or sleeping solver refuses with words the page shows. */
export async function suggestChange(apiBase: string, content: { form: Record<string, string>; plate: unknown }, signal?: AbortSignal): Promise<Suggestion> {
  return readSuggestion(await call(`${base(apiBase)}/v1/workspace/suggestion`, { method: "POST", headers, body: JSON.stringify({ content }), signal },
    "finding a change to try"));
}

/** A fibre tow record's answer (ADR-0074): the checklist and, when nothing blocks, the result in the standard's report units (N, MPa, GPa, g/m,
 * g/cm³, mm², microstrain). Every number is the engine's; the page shows them as they come. */
export type TowStats = { n: number; mean: number; sd: number; cv: number };
export type TowSpecimenResult = {
  id: string; status: "valid" | "rejected"; note: string; max_force: number | null; force_lower: number | null; force_upper: number | null;
  strength: number | null; modulus: number | null; failure_code: string | null; failure_words: string | null;
};
export type TowResult = {
  test: string; designation: string | null; fibre: string; lot: string | null; units: Record<string, string>;
  fibre_properties: { mul: number; mul_from: string; bundles: number; specimen_mul: number; density: number; density_from: string; area: number;
    resin_content: number | null; resin_content_from: string | null };
  strains: { failure: number; preload: number; chord: [number, number]; chord_table: [number, number]; chord_from: string };
  specimens: TowSpecimenResult[];
  strength: TowStats | null; modulus: TowStats | null;
  counts: { specimens: number; valid: number; strength: number; modulus: number };
  planning: { preload_force: number | null; force_lower: number | null; force_upper: number | null; failure_force: number | null; from: string[] };
  conformance: { designation: string; words: string; deviations: number; advisories: number } | null;
  report: { clause: string; item: string; rows: string[]; shown: boolean }[];
  note: string;
};
export type TowAnswer = { run_id: string | null; state: "ready" | "blocked"; checklist: Checklist; result: TowResult | null };

export async function towTest(apiBase: string, values: Record<string, unknown>, signal?: AbortSignal, projectId: string | null = null): Promise<TowAnswer> {
  const body = { values, ...(projectId ? { project_id: projectId } : {}) };
  const payload = await call(`${base(apiBase)}/v1/tow-tests`, { method: "POST", headers, body: JSON.stringify(body), signal }, "the tow calculation");
  if (!isObject(payload)) throw unreadable("the tow calculation");
  const checklist = readChecklist(payload.checklist);
  const result = isObject(payload.result) && Array.isArray(payload.result.specimens) ? (payload.result as unknown as TowResult) : null;
  return { run_id: typeof payload.run_id === "string" ? payload.run_id : null, state: checklist.state, checklist, result };
}

export async function startSolve(apiBase: string, values: StudioValues, runBy: string, replace: boolean, signal?: AbortSignal, projectId: string | null = null): Promise<JobStatus> {
  // pdf false: the run ends without typesetting its report, which is written when someone asks for it (`askReport`, ADR-0064 amendment 3)
  const body = { values, run_by: runBy, replace, pdf: false, ...(projectId ? { project_id: projectId } : {}) };
  return readJob(await call(`${base(apiBase)}/v1/coupon-jobs`, { method: "POST", headers, body: JSON.stringify(body), signal }, "starting the analysis"));
}

/** Ask for a done run's report (ADR-0064 amendment 3): the job as it then stands, its `report` "writing" until its outputs hold
 * `document`. Poll the job with `getJob`. */
export async function askReport(apiBase: string, jobId: string, signal?: AbortSignal): Promise<JobStatus> {
  return readJob(await call(`${base(apiBase)}/v1/coupon-jobs/${encodeURIComponent(jobId)}/document`, { method: "POST", headers, signal }, "the report", JOB_GONE));
}

/** Say that an analysis may be started soon, so the hosted tier starts a solver before the job is filed (ADR-0056 amendment 11).
 * Nothing depends on the answer: a failure is left alone, and an API that has nothing to wake says so. */
export async function wakeSolver(apiBase: string): Promise<void> {
  try {
    await fetch(`${base(apiBase)}/v1/wake`, { method: "POST", headers, credentials: "same-origin", cache: "no-store" });
  } catch { /* the run itself starts a solver, as before */ }
}

export async function getJob(apiBase: string, jobId: string, signal?: AbortSignal): Promise<JobStatus> {
  return readJob(await call(`${base(apiBase)}/v1/coupon-jobs/${encodeURIComponent(jobId)}`, { method: "GET", signal }, "the analysis's progress", JOB_GONE));
}

/** A run's quality checks and its verdict (ADR-0137), its owner's alone; null when the answer is not a QA record of this run. */
export async function getQARecord(apiBase: string, jobId: string, signal?: AbortSignal): Promise<QARecord | null> {
  const record = readQARecord(await call(`${base(apiBase)}/v1/coupon-jobs/${encodeURIComponent(jobId)}/qa`, { method: "GET", signal }, "the quality checks", JOB_GONE));
  return record && record.job_id === jobId ? record : null;
}

export async function listJobs(apiBase: string, signal?: AbortSignal): Promise<JobStatus[]> {
  const payload = await call(`${base(apiBase)}/v1/coupon-jobs`, { method: "GET", signal }, "the analyses");
  if (!Array.isArray(payload)) throw unreadable("the job list");
  return payload.map(readJob);
}

// ------------------------------------------------------------------------------------------ the projects (ADR-0062 part 6)

export type ProjectJobRecord = { job_id: string; state: JobState; coupon: string | null; attempt: string | null; message: string | null; started_at: string;
  finished_at: string | null; run_id: string | null };
/** A workspace project as the API keeps it: the page's own object under `content`, the designation its last check derived, its jobs when read by id. */
export type ProjectRecord = {
  id: string; kind: "fea" | "laminate" | "wing" | "model"; name: string; content: Record<string, unknown>; form_version: string | null; units: string | null;
  designation: string | null; last_check_run_id: string | null; created_at: string; updated_at: string; jobs: ProjectJobRecord[];
};
export type ProjectUpload = Pick<ProjectRecord, "kind" | "name" | "content" | "form_version" | "units">;

const PROJECTS = "/v1/projects";
const text = (v: unknown): string | null => (typeof v === "string" ? v : null);

export function readProjectRecord(payload: unknown): ProjectRecord {
  if (!isObject(payload) || typeof payload.id !== "string" || (payload.kind !== "fea" && payload.kind !== "laminate" && payload.kind !== "wing" && payload.kind !== "model") || typeof payload.name !== "string"
    || !isObject(payload.content) || typeof payload.created_at !== "string" || typeof payload.updated_at !== "string") {
    throw unreadable("a project");
  }
  const jobs = Array.isArray(payload.jobs) ? payload.jobs.filter(isObject).map((j) => ({
    job_id: String(j.job_id), state: (["queued", "running", "done", "stopped", "refused"].includes(String(j.state)) ? j.state : "stopped") as JobState,
    coupon: text(j.coupon), attempt: text(j.attempt), message: text(j.message), started_at: String(j.started_at), finished_at: text(j.finished_at), run_id: text(j.run_id),
  })) : [];
  return { id: payload.id, kind: payload.kind, name: payload.name, content: payload.content, form_version: text(payload.form_version), units: text(payload.units),
    designation: text(payload.designation), last_check_run_id: text(payload.last_check_run_id), created_at: payload.created_at, updated_at: payload.updated_at, jobs };
}

/** The requester's projects on the server, the last changed first; a 503 that says so means the API keeps no projects (`noProjectStore`). */
export async function listProjects(apiBase: string, signal?: AbortSignal): Promise<ProjectRecord[]> {
  const payload = await call(`${base(apiBase)}${PROJECTS}`, { method: "GET", headers, signal }, "the projects");
  if (!Array.isArray(payload)) throw unreadable("the projects");
  return payload.map(readProjectRecord);
}

/** The project as the page states it, created or replaced by its id. */
export async function putProject(apiBase: string, id: string, upload: ProjectUpload, signal?: AbortSignal): Promise<ProjectRecord> {
  return readProjectRecord(await call(`${base(apiBase)}${PROJECTS}/${encodeURIComponent(id)}`, { method: "PUT", headers, body: JSON.stringify(upload), signal }, "saving the project"));
}

export async function getProject(apiBase: string, id: string, signal?: AbortSignal): Promise<ProjectRecord> {
  return readProjectRecord(await call(`${base(apiBase)}${PROJECTS}/${encodeURIComponent(id)}`, { method: "GET", headers, signal }, "the project"));
}

const CONVERSATIONS = "/v1/conversations";
const CONVERSATION_KINDS: readonly string[] = ["chat", "joint", "repair", "bolted", "scarf", "fea", "laminate", "wing", "model"];

function readListedConversation(payload: unknown): ConversationListed {
  if (!isObject(payload) || typeof payload.id !== "string" || !CONVERSATION_KINDS.includes(String(payload.kind)) || typeof payload.name !== "string"
    || typeof payload.revision !== "number" || typeof payload.created_at !== "string" || typeof payload.updated_at !== "string") throw unreadable("a conversation");
  return { id: payload.id, kind: payload.kind as ConversationKind, name: payload.name, revision: payload.revision, created_at: payload.created_at, updated_at: payload.updated_at };
}

/** The signed-in person's conversations on the server (ADR-0235), as `lib/conversation.ts` asks for them. An API that keeps none, or
 * that has not the route yet, is `off`; one that does not answer is `down`. */
export function conversationStore(apiBase: string): ConversationStore {
  const at = (id: string) => `${base(apiBase)}${CONVERSATIONS}/${encodeURIComponent(id)}`;
  const faults = async <T>(work: () => Promise<T>, none: StoreFault): Promise<T> => {
    if (!apiBase) throw new StoreError("off");
    try { return await work(); } catch (error) {
      const status = error instanceof StudioError ? error.status : undefined;
      if (error instanceof StudioError && error.code === RECORDS_OFF) throw new StoreError("off");
      throw new StoreError(status === 404 ? none : status === 409 ? "moved" : status !== undefined && status >= 400 && status < 500 ? "refused" : "down");
    }
  };
  return {
    list: (kind) => faults(async () => {
      const payload = await call(`${base(apiBase)}${CONVERSATIONS}${kind ? `?kind=${kind}` : "?limit=200"}`, { method: "GET", headers }, "your conversations");
      if (!Array.isArray(payload)) throw unreadable("your conversations");
      return payload.map(readListedConversation);
    }, "off"),
    get: (id) => faults(async () => {
      const payload = await call(at(id), { method: "GET", headers }, "the conversation");
      const content = isObject(payload) && isObject(payload.content) ? payload.content : null;
      if (!content || !Array.isArray(content.entries)) throw unreadable("a conversation");
      return { ...readListedConversation(payload), writer: String((payload as Record<string, unknown>).writer ?? ""),
        content: { entries: content.entries as KeptEntry[], values: content.values } };
    }, "gone"),
    put: (copy, leaving) => faults(async () => {
      const body = JSON.stringify({ kind: copy.kind, name: copy.name, base: copy.revision, writer: copy.writer,
        content: copy.values === null ? { entries: copy.entries } : { entries: copy.entries, values: copy.values } });
      // a request that outlives its page may carry 64 kB; a longer one is sent as usual, and this browser's copy is sent when it next opens
      return readListedConversation(await call(at(copy.id), { method: "PUT", headers, body, keepalive: leaving && body.length < 60_000 }, "saving the conversation"));
    }, "off"),
    remove: (id) => faults(async () => {
      const response = await send(at(id), { method: "DELETE", headers });
      if (!response.ok) throw new StudioError("The conversation could not be deleted. Try again.", response.status);
    }, "gone"),
  };
}

/** A version of a project's model as the server keeps it (ADR-0113, on the server since ADR-0143): checked by `readServerVersions`
 * in `lib/model-versions.ts` before the history shows it. */
export type VersionUpload = { by: "you" | "assistant"; why: string | null; changes: string[]; form: Record<string, string>; plate: Record<string, unknown> };
const versionsOf = (apiBase: string, id: string) => `${base(apiBase)}${PROJECTS}/${encodeURIComponent(id)}/versions`;

/** A project's last versions on the server, the oldest first, as the API wrote them (unchecked). */
export async function listVersions(apiBase: string, id: string, signal?: AbortSignal): Promise<unknown> {
  return call(versionsOf(apiBase, id), { method: "GET", headers, signal }, "the model's versions");
}

/** A version the page settled, kept by the server and numbered after the project's last; the last one when the setup is the same. */
export async function addVersion(apiBase: string, id: string, version: VersionUpload, signal?: AbortSignal): Promise<unknown> {
  return call(versionsOf(apiBase, id), { method: "POST", headers, body: JSON.stringify(version), signal }, "keeping the version");
}

/** The run made from version `n`, and its answer once the page has read it. */
export async function markVersionRun(apiBase: string, id: string, n: number, run: { job: string; result: Record<string, string> | null },
  signal?: AbortSignal): Promise<unknown> {
  return call(`${versionsOf(apiBase, id)}/${n}/run`, { method: "PUT", headers, body: JSON.stringify(run), signal }, "marking the version's run");
}

export async function renameProject(apiBase: string, id: string, name: string, signal?: AbortSignal): Promise<ProjectRecord> {
  return readProjectRecord(await call(`${base(apiBase)}${PROJECTS}/${encodeURIComponent(id)}`, { method: "PATCH", headers, body: JSON.stringify({ name }), signal }, "renaming the project"));
}

/** Typed changes to a kept project's setup, previewed (ADR-0143): whether every one can be made, their lines, and the digest of the
 * setup they were worked out on, which an applied change names. */
export type ChangesPreview = { ok: boolean; done: string[]; digest: string; refused: string[] };
const changesOf = (apiBase: string, id: string) => `${base(apiBase)}${PROJECTS}/${encodeURIComponent(id)}/setup-changes`;

export async function previewProjectChanges(apiBase: string, id: string, changes: PlanChange[], signal?: AbortSignal): Promise<ChangesPreview> {
  const payload = await call(changesOf(apiBase, id), { method: "POST", headers, body: JSON.stringify({ changes }), signal }, "applying the sizes");
  if (!isObject(payload) || typeof payload.ok !== "boolean" || typeof payload.digest !== "string") throw unreadable("the change: no digest");
  const refused = Array.isArray(payload.refused) ? payload.refused.flatMap((r) => (isObject(r) && typeof r.reason === "string" ? [r.reason] : [])) : [];
  return { ok: payload.ok, done: Array.isArray(payload.done) ? payload.done.filter((d): d is string => typeof d === "string") : [], digest: payload.digest, refused };
}

/** The same changes made and kept as a version by the engineer, for `why`, on the setup the preview's digest names: the project as it
 * then stands. A setup changed since is refused with 409, and nothing is applied. */
export async function applyProjectChanges(apiBase: string, id: string, changes: PlanChange[], digest: string, why: string, signal?: AbortSignal): Promise<ProjectRecord> {
  const payload = await call(changesOf(apiBase, id), { method: "POST", headers, body: JSON.stringify({ changes, apply: true, base: digest, by: "you", why }), signal }, "applying the sizes");
  if (!isObject(payload)) throw unreadable("the change: no project");
  return readProjectRecord(payload.project);
}

// ------------------------------------------------------------------------------------------- the part's shape (ADR-0148, ADR-0149)

/** A coupon's or a plate's shape as CAD reads it, unchecked: `readShapeMap` in `lib/cad-shape.ts` reads it. */
export async function readShape(apiBase: string, content: { form: Record<string, string>; plate: unknown }, signal?: AbortSignal): Promise<unknown> {
  return call(`${base(apiBase)}/v1/workspace/shape`, { method: "POST", headers, body: JSON.stringify({ content }), signal }, "reading the shape");
}

/** Typed shape changes previewed on the setup the page holds, nothing kept; unchecked: `readShapePreview` reads it. */
export async function previewShapeChanges(apiBase: string, content: { form: Record<string, string>; plate: unknown }, changes: unknown[],
  signal?: AbortSignal): Promise<unknown> {
  return call(`${base(apiBase)}/v1/workspace/shape-changes`, { method: "POST", headers, body: JSON.stringify({ content, changes }), signal }, "previewing the shape");
}

/** Typed shape changes to a kept project: previewed, or with `apply` (the preview's digest as `base`) made and kept as a version by
 * `by`, for `why`. A setup changed since the preview is refused with 409, and nothing is applied. */
export async function projectShapeChanges(apiBase: string, id: string, changes: unknown[], apply?: { base: string; by: "you" | "assistant"; why: string },
  signal?: AbortSignal): Promise<{ ok: boolean; done: string[]; digest: string; project: ProjectRecord | null }> {
  const body = apply ? { changes, apply: true, base: apply.base, by: apply.by, why: apply.why } : { changes };
  const payload = await call(`${base(apiBase)}${PROJECTS}/${encodeURIComponent(id)}/shape-changes`, { method: "POST", headers, body: JSON.stringify(body), signal },
    apply ? "applying the shape" : "previewing the shape");
  if (!isObject(payload) || typeof payload.ok !== "boolean" || typeof payload.digest !== "string") throw unreadable("the shape change: no digest");
  return { ok: payload.ok, done: Array.isArray(payload.done) ? payload.done.filter((d): d is string => typeof d === "string") : [], digest: payload.digest,
    project: isObject(payload.project) ? readProjectRecord(payload.project) : null };
}

/** True when the API keeps no projects: it said so on its 503 (`RECORDS_HEADER`). An outage, a network error or any other 5xx is not
 * this: the page then says the saved projects could not be loaded (audit fea-screens-3). */
export const noProjectStore = (error: unknown): boolean => error instanceof StudioError && error.code === RECORDS_OFF;

export async function listCoupons(apiBase: string, signal?: AbortSignal): Promise<CouponSummary[]> {
  const payload = await call(`${base(apiBase)}/v1/coupons`, { method: "GET", signal }, "the coupons");
  if (!Array.isArray(payload) || !payload.every((c) => isObject(c) && typeof c.name === "string")) throw unreadable("the coupon list");
  return payload as CouponSummary[];
}

export async function couponValues(apiBase: string, name: string, signal?: AbortSignal): Promise<Record<string, unknown>> {
  const payload = await call(`${base(apiBase)}/v1/coupons/${encodeURIComponent(name)}/values`, { method: "GET", signal }, "the coupon's values");
  if (!isObject(payload) || !isObject(payload.values)) throw unreadable("the coupon's rows");
  return payload.values;
}

/** Where one of a job's files is, by key: a link for the downloads and the address the viewer loads the fields from. A solver file is
 * asked for by its neutral name, so no address names a program (ADR-0091 amendment 2). With `name`, the API hands the file out under
 * that name (ADR-0091). */
export function fileUrl(apiBase: string, jobId: string, key: string, name?: string): string {
  const asked = FILE_URL_KEY[key] ?? key;
  return `${base(apiBase)}/v1/coupon-jobs/${encodeURIComponent(jobId)}/files/${encodeURIComponent(asked)}${name ? `?name=${encodeURIComponent(name)}` : ""}`;
}

export async function fetchFields(apiBase: string, jobId: string, signal?: AbortSignal): Promise<Fields> {
  const fields = readFields(await call(fileUrl(apiBase, jobId, "fields"), { method: "GET", signal }, "the results", JOB_GONE));
  readFrom.set(fields, jobId);
  return fields;
}

/** The job each set of fields was read from. A run's fields are read again as its later parts arrive (the reference solver's numbers,
 * the mesh study, the final state; ADR-0056 amendment 11), and every read of one job is the same model with the same values. */
const readFrom = new WeakMap<Fields, string>();

/** Whether two sets of fields are the same result: the same read, or two reads of one job. An answer given from an earlier read still
 * stands, and the model keeps the field it shows; a live answer (ADR-0086) is the same only as itself. */
export function sameResults(a: Fields | null, b: Fields | null): boolean {
  if (a === b) return true;
  const job = a ? readFrom.get(a) : undefined;
  return job !== undefined && b !== null && job === readFrom.get(b);
}

/** The rows a past run ran on, as the values object the studio edits (ADR-0109): the run's own `values` file, kept beside its result. */
export async function fetchRunValues(apiBase: string, jobId: string, signal?: AbortSignal): Promise<Record<string, unknown>> {
  const payload = await call(fileUrl(apiBase, jobId, "values"), { method: "GET", signal }, "the run's inputs", JOB_GONE);
  if (!isObject(payload)) throw unreadable("the run's inputs");
  return payload;
}

export async function fetchExplanation(apiBase: string, jobId: string, signal?: AbortSignal): Promise<Explanation> {
  return readExplanation(await call(fileUrl(apiBase, jobId, "explanation"), { method: "GET", signal }, "the explanation", JOB_GONE));
}

export type ExplainAnswer = { run_id: string | null; job_id: string; kind: "setup" | "result"; writer: string; model: string | null; prose: string[];
  withheld: boolean; reason: string | null; facts: Record<string, unknown> };

export function readExplainAnswer(payload: unknown): ExplainAnswer {
  if (!isObject(payload) || typeof payload.writer !== "string" || !Array.isArray(payload.prose) || !payload.prose.every((s) => typeof s === "string")
    || typeof payload.withheld !== "boolean") {
    throw unreadable("the explanation", RESULTS_UNREADABLE);
  }
  return payload as unknown as ExplainAnswer;
}

/** The explanation of a job's result or setup through the API (ADR-0052): the template's sentences, or a model's rephrasing kept only
 * when every number in it is a fact; the answer says who wrote it. */
export async function explainJob(apiBase: string, jobId: string, kind: "setup" | "result", signal?: AbortSignal): Promise<ExplainAnswer> {
  const payload = await call(`${base(apiBase)}/v1/coupon-jobs/${encodeURIComponent(jobId)}/explain`,
    { method: "POST", headers, body: JSON.stringify({ kind }), signal }, "the explanation");
  return readExplainAnswer(payload);
}

/** The files of a job the page may offer for download, in the order it lists them, with their plain names (ADR-0091): the report, the
 * package, the solver input and the reference solver's input and results; a customer is offered the report and the solver input
 * (`downloadsFor`, ADR-0091 amendment 2). The other outputs (the fields, the explanation, the record, the summary, the `.vtu`, the setup
 * check, the preview) remain job outputs the viewer and the explanation read; they are not offered as files. */
export const DOWNLOADS: [string, string][] = DOWNLOAD_LABELS;

// ----------------------------------------------------------------------------------------------- laminate problems (ADR-0060)

export type LaminateSummary = {
  ply_count: number; total_thickness_m: number; symmetric: boolean; antisymmetric: boolean; balanced: boolean;
  kind: "unidirectional" | "cross-ply" | "angle-ply" | "quasi-isotropic" | "general";
  coupling: { extension_shear: boolean; extension_bending: boolean; bending_twisting: boolean };
  relative_tolerance: number; areal_mass_kg_per_m2: number | null; areal_mass_missing: string | null;
};
/** The answer to a laminate problem: every result in the units asked for, keyed as the engine's case runner keys them, the stack
 * described, the material cited when it came from the library, and the explanation with who wrote it (ADR-0052). */
export type LaminateAnswer = {
  run_id: string | null; engine_version: string; report_units: string; units: Record<string, string>;
  case: Record<string, unknown>; results: Record<string, unknown>; criteria: string[]; summary: LaminateSummary;
  material: { material_id: string; name: string; dataset_id: string; citation: string; ply_thickness_m: number | null; values: { role: string; value: number; unit: string }[] } | null;
  writer: string; model: string | null; prose: string[]; withheld: boolean; reason: string | null; facts: Record<string, unknown>;
};

const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const vector3 = (v: unknown): v is number[] => Array.isArray(v) && v.length === 3 && v.every(finite);

/** The answer's shape, checked before anything is drawn: the matrices, the strains, every ply's stresses and the words. */
export function readLaminateAnswer(payload: unknown): LaminateAnswer {
  const bad = () => unreadable("the laminate solve");
  if (!isObject(payload) || typeof payload.engine_version !== "string" || typeof payload.report_units !== "string" || !isObject(payload.units)
    || !isObject(payload.results) || !isObject(payload.summary) || !isObject(payload.case) || !Array.isArray(payload.criteria)
    || typeof payload.writer !== "string" || !Array.isArray(payload.prose) || !payload.prose.every((s) => typeof s === "string")
    || typeof payload.withheld !== "boolean" || !isObject(payload.facts)) throw bad();
  const results = payload.results;
  for (const prefix of ["Q", "A", "B", "D"]) for (const i of "126") for (const j of "126") if (!finite(results[`${prefix}${i}${j}`])) throw bad();
  if (!vector3(results.strain_global) || !vector3(results.curvature) || !finite(results.Ex) || !finite(results.Ey) || !finite(results.Gxy) || !finite(results.nu_xy)
    || !finite(results.total_thickness)) throw bad();
  const plies = (payload.case.laminate as { layup?: unknown } | undefined)?.layup;
  if (!Array.isArray(plies) || !plies.every(finite)) throw bad();
  for (const key of ["ply_stress_local", "ply_stress_global", "ply_strain_local"]) {
    const rows = results[key];
    if (!Array.isArray(rows) || rows.length !== plies.length || !rows.every(vector3)) throw bad();
  }
  for (const criterion of payload.criteria) {
    if (typeof criterion !== "string" || !finite(results[`fpf_ply_${criterion}`]) || !vector3(results[`fpf_forces_${criterion}`])
      || !(results[`fpf_ratio_${criterion}`] === null || finite(results[`fpf_ratio_${criterion}`]))) throw bad();
  }
  return payload as unknown as LaminateAnswer;
}

/** One solve of a laminate problem: the values as typed with their units; the API converts and the engine solves. */
export async function solveLaminate(apiBaseUrl: string, problem: unknown, signal?: AbortSignal): Promise<LaminateAnswer> {
  const payload = await call(`${base(apiBaseUrl)}/v1/laminates/solve`, { method: "POST", headers, body: JSON.stringify(problem), signal }, "the laminate solve");
  return readLaminateAnswer(payload);
}

/** The wing workspace's hand calculation (ADR-0118): the description as it stands, or a wing file's text; the engine reads it, works
 * every case its values allow and answers with the report and what the page draws. A refusal names the value that is wrong. */
export async function analyzeWing(apiBaseUrl: string, request: { wing: WingDescription } | { toml: string }, signal?: AbortSignal): Promise<WingAnswer> {
  return readWingAnswer(await call(`${base(apiBaseUrl)}/v1/wings/analyze`, { method: "POST", headers, body: JSON.stringify(request), signal }, "the wing calculation"));
}

/** The wing's hand calculation as `/v1/wings/analyze` answers it, checked; a plan's `analyze` run answers the same (ADR-0144, step 5). */
export function readWingAnswer(payload: unknown): WingAnswer {
  if (!isObject(payload) || !isObject(payload.wing) || !isObject(payload.report) || !isObject(payload.views)
    || !Array.isArray(payload.report.cases) || !Array.isArray(payload.views.cases) || !Array.isArray(payload.views.walls)) {
    throw unreadable("the wing calculation: not a wing answer");
  }
  return payload as unknown as WingAnswer;
}

/** The wing's shape for a CAD program (ADR-0116, ADR-0118): its STEP file's text and the part table, built from the description as it
 * stands. The engine reads the description first, so a wing the calculation refuses is refused here in the same words. */
export async function shapeWing(apiBaseUrl: string, request: { wing: WingDescription } | { toml: string }, signal?: AbortSignal): Promise<WingShape> {
  const payload = await call(`${base(apiBaseUrl)}/v1/wings/shape`, { method: "POST", headers, body: JSON.stringify(request), signal }, "the wing's shape");
  if (!isObject(payload) || typeof payload.step !== "string" || !isObject(payload.parts) || !Array.isArray(payload.parts.parts)) {
    throw unreadable("the wing's shape: not a shape");
  }
  return payload as unknown as WingShape;
}

/** A wing's shape as CAD reads it (ADR-0150, ADR-0156), with what the engine says of it; unchecked: `readWingShapeMap` reads it. */
export async function readWingShape(apiBaseUrl: string, wing: WingDescription, signal?: AbortSignal): Promise<unknown> {
  return call(`${base(apiBaseUrl)}/v1/wings/shape-map`, { method: "POST", headers, body: JSON.stringify({ wing }), signal }, "reading the wing's shape");
}

/** Typed shape changes previewed on a wing, nothing kept; unchecked: `readWingShapePreview` reads it. */
export async function previewWingShapeChanges(apiBaseUrl: string, wing: WingDescription, changes: unknown[], signal?: AbortSignal): Promise<unknown> {
  return call(`${base(apiBaseUrl)}/v1/wings/shape-changes`, { method: "POST", headers, body: JSON.stringify({ wing, changes }), signal }, "previewing the wing's shape");
}

/** A repair's shape as CAD reads it (ADR-0151, ADR-0157), with what the engine says of it; unchecked: `readRepairShapeMap` reads it. */
export async function readRepairShape(apiBaseUrl: string, repair: RepairDescription, signal?: AbortSignal): Promise<unknown> {
  return call(`${base(apiBaseUrl)}/v1/repairs/shape-map`, { method: "POST", headers, body: JSON.stringify({ repair }), signal }, "reading the repair's shape");
}

/** Typed shape changes previewed on a repair, nothing kept; unchecked: `readRepairShapePreview` reads it. */
export async function previewRepairShapeChanges(apiBaseUrl: string, repair: RepairDescription, changes: unknown[], signal?: AbortSignal): Promise<unknown> {
  return call(`${base(apiBaseUrl)}/v1/repairs/shape-changes`, { method: "POST", headers, body: JSON.stringify({ repair, changes }), signal }, "previewing the repair's shape");
}

/** The repair page's hand calculation (ADR-0135): the description as it stands, or a repair file's text; the engine reads it and answers
 * with what it works out to, what the page draws and what a solve of the slice still needs. A refusal names the value that is wrong. */
export async function analyzeRepair(apiBaseUrl: string, request: { repair: RepairDescription } | { toml: string }, signal?: AbortSignal): Promise<RepairAnswer> {
  const payload = await call(`${base(apiBaseUrl)}/v1/repairs/analyze`, { method: "POST", headers, body: JSON.stringify(request), signal }, "the repair calculation");
  if (!isObject(payload) || !isObject(payload.repair) || !isObject(payload.report) || !isObject(payload.views) || !Array.isArray(payload.needs)
    || !Array.isArray(payload.report.regions) || !isObject(payload.report.lap) || !Array.isArray(payload.report.lap.steps) || !Array.isArray(payload.views.boundaries)) {
    throw unreadable("the repair calculation: not a repair's answer");
  }
  return payload as unknown as RepairAnswer;
}

/** A bonded joint worked by hand (ADR-0184): the engine reads the table by its own rules and answers each adhesive under the load and at
 * its elastic limit load, in milliseconds. A table it refuses is refused in its words. */
export async function analyzeJoint(apiBaseUrl: string, request: { joint: JointTable } | { toml: string }, signal?: AbortSignal): Promise<JointAnswer> {
  const payload = await call(`${base(apiBaseUrl)}/v1/joints/analyze`, { method: "POST", headers, body: JSON.stringify(request), signal }, "the joint calculation");
  if (!isObject(payload) || !isObject(payload.joint) || !isObject(payload.report) || !Array.isArray(payload.report.adhesives) || !isObject(payload.report.units)) {
    throw unreadable("the joint calculation: not a joint's answer");
  }
  return payload as unknown as JointAnswer;
}

/** A bonded joint's hand answer checked by its solid model in CalculiX (ADR-0231 amendment 4): about a minute, waited for. The engine
 * reads the table first, so a joint the calculation refuses is refused here in the same words, and one the solid cannot model in the
 * tool's. */
export async function checkJoint(apiBaseUrl: string, joint: JointTable, ask: JointCheckAsk, signal?: AbortSignal): Promise<JointCheck> {
  const body = JSON.stringify({ joint, adhesive: ask.adhesive, width: ask.width, poisson_load_in: ask.poisson_load_in, poisson_load_out: ask.poisson_load_out,
    poisson_adhesive: ask.poisson_adhesive });
  const payload = await call(`${base(apiBaseUrl)}/v1/joints/check`, { method: "POST", headers, body, signal }, "the joint's check");
  if (!isObject(payload) || typeof payload.headline !== "string" || !isObject(payload.report) || !isObject(payload.report.hand_assumptions)
    || !isObject(payload.report.units) || !isObject(payload.report.stated) || !isObject(payload.report.adhesive)) {
    throw unreadable("the joint's check: not a check's answer");
  }
  return payload as unknown as JointCheck;
}

/** A joint worked by hand at several values of one of its inputs (ADR-0184 amendment 32), kept with the joint and what was asked. */
export async function compareJoint(apiBaseUrl: string, joint: JointTable, ask: JointCompareAsk, signal?: AbortSignal): Promise<JointCompared> {
  const body = JSON.stringify({ joint, path: ask.path, values: ask.values, between: ask.between });
  const payload = await call(`${base(apiBaseUrl)}/v1/joints/compare`, { method: "POST", headers, body, signal }, "the comparison");
  const found = isObject(payload) ? payload.comparison : null;
  if (!isObject(payload) || typeof payload.engine_version !== "string" || !isObject(found) || typeof found.name !== "string" || typeof found.unit !== "string" || !isObject(found.units)
    || ![found.rows, found.line, found.flat, found.adhesives].every(Array.isArray)) {
    throw unreadable("the comparison: not a comparison's answer");
  }
  return { ask, joint, comparison: found as unknown as JointComparison, engine_version: payload.engine_version };
}

/** Several joints worked side by side (ADR-0238), each the joint given with what differs in it, kept with that joint and what was asked. */
export async function casesJoint(apiBaseUrl: string, joint: JointTable, ask: JointCasesAsk, signal?: AbortSignal): Promise<JointCased> {
  const body = JSON.stringify({ joint, cases: ask.cases, against: ask.against });
  const payload = await call(`${base(apiBaseUrl)}/v1/joints/cases`, { method: "POST", headers, body, signal }, "the joints side by side");
  const found = isObject(payload) ? payload.found : null;
  if (!isObject(payload) || typeof payload.engine_version !== "string" || !isObject(found) || !isObject(found.units) || !isObject(found.adherends)
    || ![found.cases, found.beside, found.adhesives].every(Array.isArray) || !(found.cases as unknown[]).every((c) => isObject(c) && Array.isArray(c.adhesives) && Array.isArray(c.differs))) {
    throw unreadable("the joints side by side: not their answer");
  }
  return { ask, joint, found: casesKept(found as unknown as JointCasesFound), engine_version: payload.engine_version };
}

/** A plan's check step's request, read from its change: null when it is not one (every value a number). */
export function readJointCheckAsk(change: unknown): JointCheckAsk | null {
  if (!isObject(change) || change.action !== "check") return null;
  const keys = ["adhesive", "width", "poisson_load_in", "poisson_load_out", "poisson_adhesive"] as const;
  if (!keys.every((key) => typeof change[key] === "number" && Number.isFinite(change[key] as number))) return null;
  return Object.fromEntries(keys.map((key) => [key, change[key]])) as JointCheckAsk;
}

/** A repair's slice solved in CalculiX (ADR-0132, ADR-0135): a few seconds, waited for. The engine reads the description first, so a
 * repair the calculation refuses is refused here in the same words; a solve that lacks a value, or that the solver's checks refuse,
 * says so. */
export async function solveRepair(apiBaseUrl: string, repair: RepairDescription, cutFaces: "open" | "bonded" = "open", signal?: AbortSignal): Promise<RepairSolve> {
  const body = JSON.stringify({ repair, cut_faces: cutFaces });
  return readRepairSolve(await call(`${base(apiBaseUrl)}/v1/repairs/solve`, { method: "POST", headers, body, signal }, "the solve of the slice"));
}

/** The same slice's answer at the repair's load, worked by the service from the solve's own report (ADR-0132 amendment 5): a moment. It
 * refuses, in words, a repair that changed in more than its load and a slice that does not go with it. */
export async function scaleRepairSolve(apiBaseUrl: string, repair: RepairDescription, solved: { repair: RepairDescription; cutFaces: "open" | "bonded"; solve: RepairSolve }, signal?: AbortSignal): Promise<RepairSolve> {
  const body = JSON.stringify({ repair, cut_faces: solved.cutFaces, solved_for: solved.repair, report: solved.solve.report });
  return readRepairSolve(await call(`${base(apiBaseUrl)}/v1/repairs/scale`, { method: "POST", headers, body, signal }, "the slice at another load"));
}

/** A solved slice as `/v1/repairs/solve` answers it, checked; a plan's `solve` run answers the same, with no run id (ADR-0144, step 5). */
export function readRepairSolve(payload: unknown): RepairSolve {
  const report = isObject(payload) ? payload.report : null;
  if (!isObject(payload) || typeof payload.headline !== "string" || !isObject(report) || !isObject(report.bond) || !Array.isArray(report.bond.lines)
    || !isObject(report.model) || !isObject(report.checks) || !isObject(report.forces) || !Array.isArray(report.boundaries) || !Array.isArray(report.plies)) {
    throw unreadable("the solve of the slice: not a solved slice");
  }
  return payload as unknown as RepairSolve;
}

/** A repair's bond followed until it lets go (ADR-0140): about ten seconds, waited for. The engine reads the description first; a
 * repair that lacks the bond's strengths or fracture energies is refused with the list, and a run that fails one of its checks in
 * the solver's words. It needs no load: the load is what the run finds. */
export async function followRepairBond(apiBaseUrl: string, repair: RepairDescription, signal?: AbortSignal): Promise<RepairBond> {
  return readRepairBond(await call(`${base(apiBaseUrl)}/v1/repairs/bond`, { method: "POST", headers, body: JSON.stringify({ repair }), signal }, "the bond's run"));
}

/** A followed bond as `/v1/repairs/bond` answers it, checked; a plan's `bond` run answers the same (ADR-0144, step 5). */
export function readRepairBond(payload: unknown): RepairBond {
  if (!isObject(payload) || typeof payload.headline !== "string" || !isObject(payload.report) || !isObject(payload.report.onset) || !isObject(payload.report.curve)
    || !isObject(payload.report.model) || !isObject(payload.report.largest)) throw unreadable("the bond's run: not a followed bond");
  return payload as unknown as RepairBond;
}

function readRepairPlies(payload: unknown): RepairPliesJob {
  if (!isObject(payload) || typeof payload.job_id !== "string" || typeof payload.state !== "string"
    || !["queued", "running", "done", "stopped", "refused"].includes(payload.state)) throw unreadable("the repair's run: not a run's status");
  const report = payload.report;
  if (payload.state === "done" && report !== null && (!isObject(report) || !isObject(report.load) || !isObject(report.onset) || !isObject(report.model)
    || !isObject(report.at_held) || !Array.isArray(report.levels))) throw unreadable("the repair's run: not a run's report");
  return payload as unknown as RepairPliesJob;
}

/** Start carrying a repair until its plies and its bond cannot hold the load (ADR-0141 amendment 1): a job, since it takes minutes.
 * The engine reads the description first; a repair that lacks the plies' fracture energies is refused with the list. `finer` asks
 * for a mesh that many steps finer than the run's own. `settles` (with `finer` 2) names the same repair's done runs on its own mesh and
 * one step finer: the run joins them as the last of a study and says how far the load may still move (ADR-0141 amendment 7). Poll it
 * with `getRepairPlies` until it is neither queued nor running. */
export async function startRepairPlies(apiBaseUrl: string, repair: RepairDescription, finer = 0, signal?: AbortSignal, settles?: readonly string[]): Promise<RepairPliesJob> {
  const body = JSON.stringify(settles ? { repair, finer, settles } : { repair, finer });
  return readRepairPlies(await call(`${base(apiBaseUrl)}/v1/repairs/plies`, { method: "POST", headers, body, signal }, "starting the repair's run"));
}

export async function getRepairPlies(apiBaseUrl: string, jobId: string, signal?: AbortSignal): Promise<RepairPliesJob> {
  return readRepairPlies(await call(`${base(apiBaseUrl)}/v1/repairs/plies/${encodeURIComponent(jobId)}`, { method: "GET", signal }, "the repair's run", JOB_GONE));
}

/** A repair's solids for a CAD program (ADR-0131, ADR-0135): its STEP file's text and the table of the solids. */
export async function shapeRepair(apiBaseUrl: string, repair: RepairDescription, signal?: AbortSignal): Promise<RepairShape> {
  const payload = await call(`${base(apiBaseUrl)}/v1/repairs/shape`, { method: "POST", headers, body: JSON.stringify({ repair }), signal }, "the repair's shape");
  if (!isObject(payload) || typeof payload.step !== "string" || !isObject(payload.parts) || !Array.isArray(payload.parts.parts)) {
    throw unreadable("the repair's shape: not a shape");
  }
  return payload as unknown as RepairShape;
}

/** A change of plies previewed on the wing as it stands (ADR-0128): the engine makes it on a copy and works both, and nothing is kept.
 * A change the wing cannot take is refused in the engine's words. */
export async function previewWingChange(apiBaseUrl: string, wing: WingDescription, change: PlyChange, signal?: AbortSignal): Promise<WingChangePreview> {
  const payload = await call(`${base(apiBaseUrl)}/v1/wings/changes`, { method: "POST", headers, body: JSON.stringify({ wing, change }), signal }, "the preview of the change");
  if (!isObject(payload) || typeof payload.words !== "string" || !isObject(payload.wing) || !isObject(payload.before) || !isObject(payload.after)
    || !isObject(payload.units) || !Array.isArray(payload.rules)) throw unreadable("the preview of the change: not a preview");
  return payload as unknown as WingChangePreview;
}

/** One change to try after a wing's result (ADR-0165): the engine's rules offer ply changes for the check that governs, each worked by
 * hand on a copy, and one is picked (a failing wing: the lightest that passes; a passing wing: the most margin per unit of mass). Nothing
 * is kept. */
export async function suggestWingChange(apiBaseUrl: string, wing: WingDescription, signal?: AbortSignal): Promise<WingSuggestion> {
  const payload = await call(`${base(apiBaseUrl)}/v1/wings/suggestion`, { method: "POST", headers, body: JSON.stringify({ wing }), signal }, "finding a change to try");
  try { return readWingSuggestion(payload); } catch { throw unreadable("finding a change to try: not a suggestion"); }
}

/** A bounded search for a better wing (ADR-0209): pairs of plies on the governing part combined round after round, at most 40 wings worked
 * by hand, and the 3 best. Several seconds. Nothing is kept or applied. */
export async function searchWingDesigns(apiBaseUrl: string, wing: WingDescription, signal?: AbortSignal): Promise<WingSearch> {
  const payload = await call(`${base(apiBaseUrl)}/v1/wings/search`, { method: "POST", headers, body: JSON.stringify({ wing }), signal }, "searching for better designs");
  try { return readDesignSearch<WingFound>(payload, "wing") as WingSearch; } catch { throw unreadable("searching for better designs: not a search"); }
}

/** A bounded search for a better repair (ADR-0209): longer steps, one more step, a longer overlap and a thicker bondline combined round
 * after round, at most 40 repairs worked by hand, and the 3 best. Well under a second. Nothing is kept or applied. */
export async function searchRepairDesigns(apiBaseUrl: string, repair: RepairDescription, signal?: AbortSignal): Promise<RepairSearch> {
  const payload = await call(`${base(apiBaseUrl)}/v1/repairs/search`, { method: "POST", headers, body: JSON.stringify({ repair }), signal }, "searching for better designs");
  try { return readDesignSearch<RepairFound>(payload, "repair") as RepairSearch; } catch { throw unreadable("searching for better designs: not a search"); }
}

/** One change to try after a repair's result (ADR-0165 amendment 1): longer steps, one more step, a longer overlap or a thicker
 * bondline (never past 0.25 mm), each worked by hand on a copy, and one picked. Nothing is kept. */
export async function suggestRepairChange(apiBaseUrl: string, repair: RepairDescription, signal?: AbortSignal): Promise<RepairSuggestion> {
  const payload = await call(`${base(apiBaseUrl)}/v1/repairs/suggestion`, { method: "POST", headers, body: JSON.stringify({ repair }), signal }, "finding a change to try");
  try { return readRepairSuggestion(payload); } catch { throw unreadable("finding a change to try: not a suggestion"); }
}

/** A change previewed on the repair as it stands (ADR-0136): the engine makes it on a copy and works both by hand, and nothing is kept.
 * A change the repair cannot take is refused in the engine's words. */
export async function previewRepairChange(apiBaseUrl: string, repair: RepairDescription, change: RepairChange, signal?: AbortSignal): Promise<RepairChangePreview> {
  const payload = await call(`${base(apiBaseUrl)}/v1/repairs/changes`, { method: "POST", headers, body: JSON.stringify({ repair, change }), signal }, "the preview of the repair's change");
  if (!isObject(payload) || typeof payload.words !== "string" || !isObject(payload.repair) || !isObject(payload.before) || !isObject(payload.after)
    || !isObject(payload.units)) throw unreadable("the preview of the repair's change: not a preview");
  return payload as unknown as RepairChangePreview;
}

/** One quantity of the repair swept (ADR-0136): the engine works the repair by hand at every value and, with a load named, picks the
 * smallest repair whose adhesive is still elastic at it; the API then solves that pick's slice, a few seconds, waited for. A sweep
 * the repair cannot take is refused in the engine's words; a pick whose slice cannot be solved comes back unchecked, and says so. */
export async function sweepRepair(apiBaseUrl: string, repair: RepairDescription, sweep: RepairSweep, cutFaces: "open" | "bonded" = "open",
  signal?: AbortSignal): Promise<RepairSweepAnswer> {
  const body = JSON.stringify({ repair, sweep, cut_faces: cutFaces });
  return readRepairSweep(await call(`${base(apiBaseUrl)}/v1/repairs/sweeps`, { method: "POST", headers, body, signal }, "the sweep"));
}

/** What the page holds, with what the factor of safety counted allows of its loads as the engine works it (ADR-0136 amendment 14): unchanged
 * where none is counted, and where the engine cannot say, so that the answer says the factor is not counted. */
export async function heldWithSafety(apiBaseUrl: string, held: RepairHeld, factor: FactorSaid, signal?: AbortSignal): Promise<RepairHeld> {
  const asked = safetyAsked(held, factor);
  if (!asked || !apiBaseUrl) return held;
  try {
    const payload = await call(`${base(apiBaseUrl)}/v1/repairs/safety`, { method: "POST", headers, body: JSON.stringify(asked), signal }, "the factor of safety");
    const loads = isObject(payload) && isObject(payload.loads) ? Object.values(payload.loads) : [];
    if (!loads.length || !loads.every((l) => isObject(l) && typeof l.load === "number" && typeof l.allows === "number")) return held;
    return { ...held, safety: payload as unknown as RepairSafety };
  } catch { return held; }
}

/** A sweep as `/v1/repairs/sweeps` answers it, checked; a plan's `sweep` run answers the same, its pick solved by the plan's own solve
 * step (ADR-0144, step 5). */
export function readRepairSweep(payload: unknown): RepairSweepAnswer {
  if (!isObject(payload) || !Array.isArray(payload.rows) || !Array.isArray(payload.words) || !Array.isArray(payload.cautions) || !isObject(payload.quantity)
    || !isObject(payload.units) || (payload.check !== null && !(isObject(payload.check) && Array.isArray(payload.check.words)))) throw unreadable("the sweep: not a sweep's answer");
  return payload as unknown as RepairSweepAnswer;
}

/** A section of our pages as the search hands it: its id, the page, its title and its text. */
export type ReferenceSection = { id: string; document: string; title: string; text: string };

/** The sections of our pages a question's words find among those of one subject, best first: words cut from our own pages and ranked,
 * no model and no number. */
async function references(apiBaseUrl: string, question: string, about: "wing" | "repair" | "part", limit: number, signal?: AbortSignal): Promise<ReferenceSection[]> {
  const body = JSON.stringify({ question: question.slice(0, 2000), about, limit });
  const payload = await call(`${base(apiBaseUrl)}/v1/workspace/theory-sections`, { method: "POST", headers, body, signal }, "the reference pages");
  return readReferences(payload);
}

/** The sections as `/v1/workspace/theory-sections` answers them, each checked. */
export function readReferences(payload: unknown): ReferenceSection[] {
  if (!isObject(payload) || !Array.isArray(payload.sections)) throw unreadable("the reference pages: not a list of sections");
  return payload.sections.filter((s): s is ReferenceSection => isObject(s) && typeof s.id === "string" && typeof s.title === "string" && typeof s.text === "string"
    && typeof s.document === "string");
}

/** The sections of the wing's theory and the reference pages a question's words find, best first (ADR-0127). */
export async function wingReferences(apiBaseUrl: string, question: string, signal?: AbortSignal): Promise<ReferenceSection[]> {
  return references(apiBaseUrl, question, "wing", 2, signal);
}

/** The sections of the repair's theory and the page "Bonded repairs" a question's words find, best first (ADR-0136). */
export async function repairReferences(apiBaseUrl: string, question: string, signal?: AbortSignal): Promise<ReferenceSection[]> {
  return references(apiBaseUrl, question, "repair", 3, signal);
}

/** The sections of a part's theory, the page "Thin-walled parts" and the wing's and the repair's reference pages a question's words
 * find, best first (ADR-0127 amendment 1): three, since a section that names a tool of ours is not shown and the next one is. */
export async function partReferences(apiBaseUrl: string, question: string, signal?: AbortSignal): Promise<ReferenceSection[]> {
  return references(apiBaseUrl, question, "part", 3, signal);
}

/** The check's answer as the page reads it: a state it knows, its stage, and once done a report with its lowest margins and cases. */
export function readWingFeCheck(payload: unknown): WingFeCheck {
  const states = ["queued", "running", "done", "stopped", "refused"];
  if (!isObject(payload) || typeof payload.job_id !== "string" || !states.includes(String(payload.state)) || typeof payload.started_at !== "string"
    || !Array.isArray(payload.stages) || !Array.isArray(payload.stages_done)) throw unreadable("the wing's check");
  const report = payload.report;
  if (report !== null && report !== undefined && (!isObject(report) || !Array.isArray(report.cases) || !isObject(report.lowest)
    || !isObject(report.lowest_hand) || !isObject(report.units))) throw unreadable("the wing's check: not a report");
  return { ...(payload as unknown as WingFeCheck), report: (report ?? null) as WingFeCheck["report"] };
}

/** Start the wing's finite element check (ADR-0119), a job like a coupon run: the description as it stands, read by the engine first, so a
 * wing the calculation refuses is refused here in the same words. Poll it with `getWingFeCheck` until it is neither queued nor running. */
/** A wing's finite element check (ADR-0119), for the wing project it is run for when the page knows one the server keeps (ADR-0122). */
export async function startWingFeCheck(apiBaseUrl: string, wing: WingDescription, projectId?: string | null, signal?: AbortSignal): Promise<WingFeCheck> {
  const body = JSON.stringify(projectId ? { wing, project_id: projectId } : { wing });
  return readWingFeCheck(await call(`${base(apiBaseUrl)}/v1/wings/checks`, { method: "POST", headers, body, signal }, "starting the wing's check"));
}

export async function getWingFeCheck(apiBaseUrl: string, jobId: string, signal?: AbortSignal): Promise<WingFeCheck> {
  return readWingFeCheck(await call(`${base(apiBaseUrl)}/v1/wings/checks/${encodeURIComponent(jobId)}`, { method: "GET", signal }, "the wing's check", JOB_GONE));
}

// ----------------------------------------------------------------------------------------------- the model proposes (ADR-0088)

/** A row a message may fill: a coupon's number names the unit it is stated in, a laminate's the dimension of its units; a pure number neither. */
export type OfferedRow = {
  key: string; label: string; kind: "number" | "numbers" | "choice" | "notation" | "angle";
  unit?: string; dimension?: string; choices?: { value: string; label: string }[];
  /** What the row takes beyond one value of its kind, said to the model; the card shows the label alone (ADR-0088 amendment 4). */
  takes?: string;
  /** An amount whose direction the test sets: a minus sign read from the words is dropped (ADR-0088 amendment 5). */
  positive?: true;
};
/** A plate's own regions offered to a message, and the place clicked (ADR-0101): `here` names the regions the clicked element belongs to. */
export type PlateOffer = {
  regions: { name: string; kind: "edge" | "area" }[]; here: string[]; force_unit: string; stress_unit: string; held: string[]; loaded: string[];
};
export type ProposalRequest = {
  product: "coupon" | "laminate"; message: string; rows: OfferedRow[];
  conditions: { id: string; title: string; detail: string }[]; form: Record<string, string>; plate?: PlateOffer;
  /** the chat's own question this message answers, as the page showed it (ADR-0088 amendment 9): what a bare value is for */
  asked?: string;
};
/** A support and a load the engineer's words or click hold (ADR-0101), as the plate's lists take them. */
export type SupportProposal = { region: string; dofs: number[]; quote: string };
export type LoadProposal = {
  region: string; kind: "force" | "pressure"; dof: number | null; value: string; unit: string; written_value: string; written_unit: string | null;
  sense: "tension" | "compression" | "as_signed" | null; quote: string;
  /** a pressure spread as a double half-sine, the value at the area's middle (ADR-0101 amendment 6); absent for a uniform one */
  distribution?: "sine";
  /** how a load per length became the total over its edge (ADR-0101 amendment 20); absent for a load given as a total */
  working?: string | null;
};
/** A value the engineer wrote, for an offered row: as the row takes it, as written, and the words it came from. */
export type Proposal = { key: string; label: string; value: string; unit: string | null; written_value: string; written_unit: string | null; quote: string;
  /** A force written per unit of width, kept as the total: the width it was multiplied by, with its unit (ADR-0088 amendment 8). */
  across?: string | null;
  /** A laminate's total thickness split over its plies: the count of plies (ADR-0088 amendment 9). */
  over_plies?: number | null;
  /** Ply angles written counted from x, turned into the page's count from y, along the length (ADR-0088 amendment 9). */
  from_axis?: "x" | null };
/** Words of the message the model proposed nothing for, and why, by name (ADR-0088 amendment 1); the page writes the sentence. The
 * last four are the server's own: `not_read` (ADR-0144 amendment 12), a step's value or unit it could not read as written, left out;
 * `past_job` (ADR-0222 amendment 8), words that lean on a past job, of which nothing is copied onto a part;
 * `not_planned` (ADR-0144 amendment 33), a result asked for that no step of the plan answers;
 * `check_values` (ADR-0184 amendment 39), a finite element check asked for without a value the solid needs;
 * `not_used` (ADR-0236 amendment 7), a value the message gives that no step of the plan uses; `held_already`, one the joint holds that no step states anew; `no_factor`, a factor it names that no step states, or a number that may be one;
 * `factor_stated` (ADR-0243 amendment 6), a factor of safety a message about a scarf states, counted or not;
 * `fracture_energy` (ADR-0243 amendment 11), a figure a message about a scarf gives to a fracture energy, which nothing worked there takes. */
export const UNREAD_REASONS = ["not_offered", "no_value", "refers_back", "not_read", "past_job", "not_planned", "check_values", "not_used", "held_already", "no_factor", "factor_stated", "fracture_energy", "no_strengths"] as const;
/** The reason a reader gives when the person's calls to the model today reached the day's cap (ADR-0139), as the API writes it
 * (`DAILY_LIMIT_REASON` in api/src/anisotropy_api/assistant.py): the page then reads with its own patterns until midnight UTC. */
export const DAILY_LIMIT_REASON = "the day's limit of free-text readings for this sign-in is reached";
export type UnreadPart = { quote: string; reason: (typeof UNREAD_REASONS)[number];
  /** what a later message may state that settles a `no_factor`: any factor of safety, or this one alone; absent, only the whole joint stated anew */
  settled_by?: "factor" | number | null;
  /** what a scarf's values have to be, by path and in its own units, for a number left out to be used (ADR-0243 amendment 6); not there where that cannot be told */ needs?: Record<string, number[]>;
  /** with `factor_stated` alone: what it comes to, the scarf's values it is in, by path, and whether it is only compared or the message says it was there already */
  factor?: { value: number | null; at: string[]; compared: boolean;
    /** no factor of its own: its words may ask for the factor listed just before it more than once, "1.5 each for heat and for the fitting"; not there on any other */ repeats?: true } };
export type ProposalAnswer = {
  run_id: string | null; writer: string; model: string | null; proposals: Proposal[];
  conditions: { id: string; title: string; quote: string }[]; question: string | null; dropped: { key: string; reason: string }[]; reason: string | null;
  unread: UnreadPart[]; supports: SupportProposal[]; loads: LoadProposal[];
};
export type AssistantInfo = { proposes: boolean; provider: string | null; model: string | null;
  /** the API works a sentence as stages of agents (ADR-0191); absent or false, a sentence is planned as before */
  stages?: boolean;
  /** a plate stated with its sizes in the start box starts as a part on the one model (ADR-0206 amendment 16); absent or false, it is
   * drafted on the plate's own page as before */
  plates_on_model?: boolean;
  /** a statement that names no section starts on the one model, with no pick of a section (ADR-0206 amendment 33); absent or false,
   * the three sections are offered as before */
  start_on_model?: boolean;
  /** whether a stated plate problem is read into fields the engineer confirms before it is set up (ADR-0233) */
  readings?: boolean;
  /** whether a whole repair written in one message is read into fields the engineer confirms (ADR-0254) */
  repair_readings?: boolean };

const isText = (v: unknown): v is string => typeof v === "string";
const isTextOrNull = (v: unknown): v is string | null => v === null || typeof v === "string";

export function readProposalAnswer(payload: unknown): ProposalAnswer {
  const bad = () => unreadable("the proposals");
  if (!isObject(payload) || !isText(payload.writer) || !isTextOrNull(payload.model) || !isTextOrNull(payload.question) || !isTextOrNull(payload.reason)
    || !Array.isArray(payload.proposals) || !Array.isArray(payload.conditions) || !Array.isArray(payload.dropped)) throw bad();
  for (const p of payload.proposals) {
    if (!isObject(p) || !isText(p.key) || !isText(p.label) || !isText(p.value) || !isTextOrNull(p.unit) || !isText(p.written_value) || !isTextOrNull(p.written_unit)
      || !isText(p.quote) || !(p.across === undefined || isTextOrNull(p.across))
      || !(p.over_plies === undefined || p.over_plies === null || (typeof p.over_plies === "number" && Number.isInteger(p.over_plies) && p.over_plies > 0))
      || !(p.from_axis === undefined || p.from_axis === null || p.from_axis === "x")) throw bad();
  }
  for (const c of payload.conditions) if (!isObject(c) || !isText(c.id) || !isText(c.title) || !isText(c.quote)) throw bad();
  for (const d of payload.dropped) if (!isObject(d) || !isText(d.key) || !isText(d.reason)) throw bad();
  const unread = payload.unread ?? []; // an API from before amendment 1 sends none
  if (!Array.isArray(unread)) throw bad();
  for (const u of unread) if (!isObject(u) || !isText(u.quote) || !(UNREAD_REASONS as readonly unknown[]).includes(u.reason)) throw bad();
  const supports = payload.supports ?? [], loads = payload.loads ?? []; // a plate's lists (ADR-0101); none from an API before it
  if (!Array.isArray(supports) || !Array.isArray(loads)) throw bad();
  const whole = (v: unknown): v is number => typeof v === "number" && Number.isInteger(v);
  for (const s of supports) {
    if (!isObject(s) || !isText(s.region) || !isText(s.quote) || !Array.isArray(s.dofs) || !s.dofs.length || !s.dofs.every((d) => whole(d) && d >= 1 && d <= 6)) throw bad();
  }
  for (const l of loads) {
    if (!isObject(l) || !isText(l.region) || !isText(l.quote) || !isText(l.value) || !isText(l.unit) || !isText(l.written_value) || !isTextOrNull(l.written_unit)
      || !Number.isFinite(Number(l.value)) || l.value.trim() === "") throw bad();
    if (l.kind === "force" ? !(whole(l.dof) && l.dof >= 1 && l.dof <= 3) : l.kind !== "pressure" || l.dof !== null) throw bad();
    if (l.sense !== null && !["tension", "compression", "as_signed"].includes(l.sense as string)) throw bad();
    if (l.distribution != null && !(l.distribution === "sine" && l.kind === "pressure")) throw bad();
    if (l.distribution == null) delete l.distribution; // an API that writes null for a uniform pressure: the page's lists leave it out
  }
  return { ...payload, unread, supports, loads } as unknown as ProposalAnswer;
}

/** The model's reading of a message, kept by the source guard; nothing in it has entered the problem until the engineer applies it. */
export async function proposeRows(apiBase: string, request: ProposalRequest, signal?: AbortSignal): Promise<ProposalAnswer> {
  const payload = await call(`${base(apiBase)}/v1/workspace/proposals`, { method: "POST", headers, body: JSON.stringify(request), signal }, "the proposals");
  return readProposalAnswer(payload);
}

/** What a message may name of the results (ADR-0100): the probe table's quantities, the plies with their angles, whether the model has a
 * gauge section, and whether an element is clicked. No value of a result goes with it. */
export type ResultOffer = { message: string; quantities: string[]; plies: { ply: number; angle: number }[]; gauge: boolean; picked: boolean;
  /** The model has one hole, so a value may be asked on its edge, out from it, or its concentration factor (ADR-0181 amendment 1). */
  hole?: boolean };
/** What a message asks of the results, as the API's guard kept it: names from the offer and whole numbers, never a value. */
export type ResultRequest = {
  /** `failure` asks which ply fails first or whether the coupon fails (ADR-0100 amendment 1): it names no quantity and no place. */
  kind: "values" | "extreme" | "failure" | "place"; quantities: string[]; plies: number[]; element: number | null; here: boolean;
  sense: "largest" | "smallest" | "magnitude" | null; region: "default" | "gauge" | "whole";
  /** `place` (ADR-0181 amendment 1): the place and quantity in the fea package's own words, which the API's reader answers
   * (`readPlace`); null for the other kinds. */
  place?: Record<string, unknown> | null; quantity?: string | null;
};
export type ResultReading = { run_id: string | null; writer: string; model: string | null; request: ResultRequest | null; question: string | null; dropped: string[]; reason: string | null };

export function readResultReading(payload: unknown): ResultReading {
  const bad = () => unreadable("the reading of the question");
  if (!isObject(payload) || !isText(payload.writer) || !isTextOrNull(payload.model) || !isTextOrNull(payload.question) || !isTextOrNull(payload.reason)
    || !Array.isArray(payload.dropped) || !payload.dropped.every(isText)) throw bad();
  const r = payload.request;
  if (r !== null) {
    const whole = (v: unknown): v is number => typeof v === "number" && Number.isInteger(v);
    if (!isObject(r) || !["values", "extreme", "failure", "place"].includes(r.kind as string) || !Array.isArray(r.quantities) || !r.quantities.every(isText) || !Array.isArray(r.plies) || !r.plies.every(whole)
      || !(r.element === null || whole(r.element)) || typeof r.here !== "boolean" || !(r.sense === null || ["largest", "smallest", "magnitude"].includes(r.sense as string))
      || !["default", "gauge", "whole"].includes(r.region as string)
      || (r.kind === "place" && (!isObject(r.place) || !isText(r.quantity)))) throw bad();
  }
  return payload as unknown as ResultReading;
}

/** The model's reading of a loose question about a result (ADR-0100), kept by the API's guard: a request the page runs on the results it
 * shows, or none. */
export async function readResultRequest(apiBase: string, offer: ResultOffer, signal?: AbortSignal): Promise<ResultReading> {
  const payload = await call(`${base(apiBase)}/v1/workspace/result-questions`, { method: "POST", headers, body: JSON.stringify(offer), signal }, "the reading of the question");
  return readResultReading(payload);
}

/** One value read at a place of a stored result (ADR-0181): the quantity in words, the value (null at an interface of two plies, whose two
 * faces are `values`), its unit, the place in words, the elements it was read from, how it was read, and the frame x and y are in. */
export type PlaceAnswer = { quantity: string; words: string; value: number | null; unit: string; place: string;
  elements: { element: string; centroid: number[]; centroid_from_point?: number | null }[]; method: string; frame: string;
  off?: number | null; ply?: string | null; axes?: string | null; values?: number[] | null };
/** A run's result read at a place: the answers in the place's order, or why the result cannot answer it. */
export type PlaceReading = { job_id: string; quantity: string; answers: PlaceAnswer[]; refused: string | null };

export function readPlaceReading(payload: unknown): PlaceReading {
  const answer = (a: unknown) => isObject(a) && isText(a.quantity) && isText(a.words) && (a.value === null || finite(a.value)) && isText(a.unit)
    && isText(a.place) && isText(a.method) && isText(a.frame) && Array.isArray(a.elements)
    && a.elements.every((e) => isObject(e) && isText(e.element) && Array.isArray(e.centroid));
  if (!isObject(payload) || !isText(payload.job_id) || !isText(payload.quantity) || !Array.isArray(payload.answers) || !payload.answers.every(answer)
    || !isTextOrNull(payload.refused ?? null)) throw unreadable("the value at the place");
  return { ...(payload as unknown as PlaceReading), refused: (payload.refused as string | null | undefined) ?? null };
}

/** A run's stored result read at a place named in words (ADR-0181): the fea package's reader, asked through the API, so the chat, the
 * planner and the MCP server give the same digits. Nothing is solved again. */
export async function readPlace(apiBase: string, jobId: string, place: Record<string, unknown>, quantity: string, signal?: AbortSignal): Promise<PlaceReading> {
  const payload = await call(`${base(apiBase)}/v1/coupon-jobs/${encodeURIComponent(jobId)}/at`, { method: "POST", headers,
    body: JSON.stringify({ place, quantity }), signal }, "the value at the place", JOB_GONE);
  return readPlaceReading(payload);
}

/** A section of our theory pages, as an answer names it (ADR-0102). A published repair (ADR-0242) also says the report and printed page it
 * is told from, and where to read it. */
export type TheorySource = { id: string; document: string; title: string; cited?: string | null; url?: string | null };
/** An answer in words to a question about a result (ADR-0102): the prose, kept by the API only when every number in it is the results'
 * or the question's, and the theory sections it rests on. With no prose, `sources` are the sections the question found. */
export type ResultAnswer = { run_id: string | null; writer: string; model: string | null; prose: string[]; sources: TheorySource[]; covered: boolean;
  withheld: boolean; reason: string | null };

export function readResultAnswer(payload: unknown): ResultAnswer {
  if (!isObject(payload) || !isText(payload.writer) || !isTextOrNull(payload.model) || !isTextOrNull(payload.reason) || !Array.isArray(payload.prose)
    || !payload.prose.every(isText) || typeof payload.covered !== "boolean" || typeof payload.withheld !== "boolean" || !Array.isArray(payload.sources)
    || !payload.sources.every((s) => isObject(s) && isText(s.id) && isText(s.document) && isText(s.title)
      && isTextOrNull(s.cited ?? null) && isTextOrNull(s.url ?? null))) throw unreadable("the answer");
  return payload as unknown as ResultAnswer;
}

/** A question about a result answered in words (ADR-0102), from the fact sheet of the result the page shows and our theory pages. */
export async function answerResult(apiBase: string, question: string, facts: Record<string, unknown>, signal?: AbortSignal): Promise<ResultAnswer> {
  const payload = await call(`${base(apiBase)}/v1/workspace/result-answers`, { method: "POST", headers, body: JSON.stringify({ question, facts }), signal }, "the answer");
  return readResultAnswer(payload);
}

/** An answer in words to a question asked in FEA before anything is set up (ADR-0124): as a result's answer, from our theory pages
 * alone, and `start`, a kind of work the question asks to set up from those offered, which the page offers as a button. */
export type GeneralAnswer = ResultAnswer & { start: string | null };

export function readGeneralAnswer(payload: unknown): GeneralAnswer {
  const answer = readResultAnswer(payload) as GeneralAnswer;
  if (!isTextOrNull((payload as Record<string, unknown>).start)) throw unreadable("the answer");
  return answer;
}

/** A question asked in FEA before anything is set up, answered from our theory pages (ADR-0124); `kinds` are those the page offers. */
export async function answerGeneral(apiBase: string, question: string, kinds: string[], signal?: AbortSignal, about?: "repair" | "scarf"): Promise<GeneralAnswer> {
  const payload = await call(`${base(apiBase)}/v1/workspace/questions`, { method: "POST", headers, body: JSON.stringify({ question, kinds, ...(about ? { about } : {}) }), signal }, "the answer");
  return readGeneralAnswer(payload);
}

/** What the API offers this visitor (ADR-0089): `all`, every coupon test; `imports`, bringing a model in as a file (ADR-0105), which a
 * founder's sign-in is offered where the tests are not (amendment 6); `plates`, a plate set up on the model tree, held and loaded on any
 * edge or face, offered where the import is (amendment 7). */
export type Offered = { all: boolean; imports: boolean; plates: boolean;
  /** The model downloads as an Ansys file too (ADR-0129): offered where the import is, until the founder opens it to everyone. */
  ansysModel: boolean };
const NOTHING_MORE: Offered = { all: false, imports: false, plates: false, ansysModel: false };
const couponTestAnswers = new Map<string, Promise<Offered>>();
/** What is offered here, asked once per API address. Nothing but the unnotched tension coupon unless the API says more: before it
 * answers, when it does not (an older API) and with no API at all. Where every test is offered, so is the import. */
export function offeredHere(apiBase: string): Promise<Offered> {
  if (!apiBase) return Promise.resolve(NOTHING_MORE);
  const key = base(apiBase);
  if (!couponTestAnswers.has(key)) {
    couponTestAnswers.set(key, call(`${key}/v1/coupon-tests`, { method: "GET", headers }, "the tests offered")
      .then((payload) => {
        const all = isObject(payload) && payload.all === true;
        return { all, imports: all || (isObject(payload) && payload.imports === true), plates: all || (isObject(payload) && payload.plates === true),
          ansysModel: all || (isObject(payload) && payload.ansys_model === true) };
      })
      .catch(() => NOTHING_MORE));
  }
  return couponTestAnswers.get(key)!;
}
/** Whether every coupon test is offered here (ADR-0089); false, the unnotched tension coupon only, unless the API says all. */
export const allCouponTests = (apiBase: string): Promise<boolean> => offeredHere(apiBase).then((offered) => offered.all);

const assistantInfos = new Map<string, Promise<AssistantInfo | null>>();
/** Whether a model reads messages here, asked once per API address; null when the API does not say (an older API, or none). */
export function assistantInfo(apiBase: string): Promise<AssistantInfo | null> {
  const key = base(apiBase);
  if (!assistantInfos.has(key)) {
    assistantInfos.set(key, call(`${key}/v1/workspace/assistant`, { method: "GET", headers }, "the assistant")
      .then((payload) => (isObject(payload) && typeof payload.proposes === "boolean" ? payload as unknown as AssistantInfo : null))
      .catch(() => null));
  }
  return assistantInfos.get(key)!;
}

/** The planner (ADR-0144): an engineer's sentence turned by the API into steps of typed tools, checked by the server, shown as a plan the
 * engineer approves once; the approval applies the changes, keeps a version by the assistant and starts the run. The page carries the last
 * two steps (`qa`, `answer`) and reports each. Keys the API adds are ignored. */
export const PLAN_STATES = ["proposed", "question", "refused", "unavailable", "capped", "approved", "running", "done", "stopped"] as const;
export type PlanState = (typeof PLAN_STATES)[number];
export const STEP_STATES = ["planned", "running", "done", "failed", "skipped"] as const;
export type StepState = (typeof STEP_STATES)[number];
/** The roles a step is listed under, in the order the card shows them. */
export const PLAN_ROLES = ["Geometry", "Setup", "Solver", "QA", "Report"] as const;
export type PlanRole = (typeof PLAN_ROLES)[number];
/** A typed change as the setup tools take it (ADR-0143): `action` names the tool, the rest its arguments. On a wing a change of plies
 * (the engine's `PlyChange`) and on a repair the engine's `RepairChange`; a repair's sweep holds its `RepairSweep` and its solve
 * `{cut_faces}`, which name no action (ADR-0144, step 5). */
export type PlanChange = { action?: string } & Record<string, unknown>;
export type PlanStep = { n: number; role: PlanRole; tool: string; line: string; quote: string | null; regions: string[]; change: PlanChange | null;
  question: string | null; state: StepState; note: string | null;
  /** a part's design step's request (ADR-0173), held as the server wrote it and sent back with the design as it is */
  design?: PartDesignAsk | null;
  /** a part's repair step's request (slice 6, ADR-0172 amendment 3), held as the server wrote it and sent back with the repair as it is */
  repair?: PartRepairAsk | null;
  /** a part's damage step's request (ADR-0237): the damage, the patch's stated values and whether it is repaired, held as the server
   * wrote it and sent back with the run, and with every later sentence, as it is */
  damage?: Record<string, unknown> | null;
  /** a part's solve the page asks on three meshes, each finer by 1.5 (ADR-0189 amendment 2) */
  mesh_study?: boolean;
  /** a part's solve the page asks once for each value listed (ADR-0171 amendment 7), held as the server wrote it */
  sweep?: PartSweep;
  /** a part's solve the page asks as buckling (ADR-0171 amendment 11): the setup sent with its analysis set to buckling; or followed
   * to failure (ADR-0171 amendment 31): the setup sent with what `progressive` holds laid over it */
  analysis?: "buckling" | "progressive";
  /** what a part followed to failure is solved with beside its setup (ADR-0171 amendment 31), as the server wrote it: the analysis, the
   * law and any fracture energies the sentence states, and the units the sentence wrote the pull in where they are not N and mm */
  progressive?: PlanProgressive;
  /** the place and the quantity an answer of a confirmed reading reads (ADR-0233), so it is read with no model */
  read?: { place: Record<string, unknown>; quantity: string } };
/** A progressive step's own setup keys and the units its sentence is in (ADR-0171 amendment 31). */
export type PlanProgressive = { setup: Record<string, unknown>; shown_in: { force: string; length: string } | null };
/** What a plan plans on: a coupon's or a plate's setup, a wing project, the repair the page holds (ADR-0144, step 5), a first draft of a
 * part from one sentence, made on the CAD page only once applied there (ADR-0163), or any part read from a STEP file, with its map and
 * setup as the part's page holds them (ADR-0171, ADR-0172). */
export const PLAN_KINDS = ["coupon", "plate", "wing", "repair", "draft", "part", "joint", "bolted", "scarf"] as const;
export type PlanRunValues = { what: string; values: string[] };
export type PlanRunCard = { changes: { what: string; now: string | null; was: string | null }[]; stops: string | null; worked_at: PlanRunValues[]; rest: PlanRunValues[] };
export type PlanKind = (typeof PLAN_KINDS)[number];
export type Plan = {
  id: string;
  /** null on a plan made before the API named its kind */
  kind: PlanKind | null;
  /** the project it plans on; null for a repair's, which is not a kept project */
  project: string | null;
  ask: string; state: PlanState; steps: PlanStep[];
  /** the preview's lines of the changes, as the History will say them */
  done: string[];
  /** the digest of the setup the plan was worked out on, sent back with the approval */
  base: string | null;
  question: string | null; unread: UnreadPart[]; reason: string | null; writer: string; model: string | null; job: string | null;
  /** the version the approval kept, as the server writes it; read with `readServerVersions` */
  version: unknown; requests_left: number | null; created_at: string; approved_at: string | null;
  /** a sentence of several cases, planned one case at a time (ADR-0144 amendment 5): the words of each, in the sentence's order, and the
   * one this plan sets up; [] and null for a sentence of one case */
  cases: string[]; case: string | null;
  /** the engineer's own closed jobs the planner was shown beside the sentence (ADR-0222 amendment 7), for the card to name; [] for none */
  past_jobs: PlanPastJob[];
  /** what its card says of its run (ADR-0251): what the plan changes with the value before it, the loads and conditions the run is worked at,
   * and every other value it is sent; null where the page's card does not say it */
  run_card: PlanRunCard | null;
};
/** A past job a plan was read beside: its project, its name and the day it was closed (`YYYY-MM-DD`), as the service kept them. */
export type PlanPastJob = { job: string; name: string | null; closed: string | null };
/** A run an approval carried (ADR-0144, step 5): the step's number, its tool, and what that tool's own route answers. On a wing:
 * `analyze` (as `/v1/wings/analyze`) and `check` (as `/v1/wings/checks`, queued). On a repair: `sweep` (as `/v1/repairs/sweeps`),
 * `solve` (`{headline, report}`, and after the sweep's pick its `check`) and `bond` (`{headline, report}`); a repair's `plies` is a job
 * the page starts after the approval, never one of these. Read with the tool's reader. */
export type PlanRun = { n: number; tool: string; answer: unknown };
/** An approval's answer: the plan as it now stands, the project with its new setup, the version kept, the run started and the check; on
 * a wing, the runs it carried. */
export type PlanApproval = { plan: Plan; project: ProjectRecord; version: unknown; job: JobStatus | null; check: Checklist | null; runs: PlanRun[] };

const wholeNumber = (v: unknown): v is number => typeof v === "number" && Number.isInteger(v);
const SOLVER_TOOLS = new Set(["check", "run", "analyze", "compare", "cases", "sweep", "solve", "bond", "plies", "design", "repair", "damage"]);

const readShownIn = (value: unknown): PlanProgressive["shown_in"] =>
  (isObject(value) && isText(value.force) && isText(value.length) ? { force: value.force, length: value.length } : null);

function readPlanStep(value: unknown): PlanStep | null {
  if (!isObject(value) || !wholeNumber(value.n) || !isText(value.tool) || !isText(value.line)) return null;
  const role: PlanRole = (PLAN_ROLES as readonly unknown[]).includes(value.role) ? value.role as PlanRole
    : SOLVER_TOOLS.has(value.tool) ? "Solver" : value.tool === "qa" ? "QA" : value.tool === "answer" ? "Report" : value.tool === "use_pick" ? "Geometry" : "Setup";
  const change = isObject(value.change) ? value.change as PlanChange : null;
  return { n: value.n, role, tool: value.tool, line: value.line, quote: isText(value.quote) ? value.quote : null,
    regions: Array.isArray(value.regions) ? value.regions.filter(isText) : [], change, question: isText(value.question) ? value.question : null,
    state: (STEP_STATES as readonly unknown[]).includes(value.state) ? value.state as StepState : "planned", note: isText(value.note) ? value.note : null,
    ...(isObject(value.design) ? { design: value.design } : {}), ...(value.tool === "repair" && isObject(value.repair) ? { repair: value.repair } : {}),
    ...(value.tool === "damage" && isObject(value.damage) ? { damage: value.damage } : {}),
    ...(value.tool === "solve" && value.mesh_study === true ? { mesh_study: true } : {}),
    ...(value.tool === "solve" && isObject(value.sweep) ? { sweep: value.sweep as PartSweep } : {}),
    ...(value.tool === "solve" && value.analysis === "buckling" ? { analysis: "buckling" as const } : {}),
    ...(value.tool === "solve" && value.analysis === "progressive" && isObject(value.progressive) && isObject(value.progressive.setup)
      ? { analysis: "progressive" as const, progressive: { setup: value.progressive.setup, shown_in: readShownIn(value.progressive.shown_in) } } : {}),
    ...(value.tool === "answer" && isObject(value.read) && isObject(value.read.place) && isText(value.read.quantity)
      ? { read: { place: value.read.place, quantity: value.read.quantity } } : {}) };
}

/** A plan as the API answers it, checked: its id, sentence and state are needed, and its project unless it plans on a repair, a part or
 * a bonded or a bolted joint or a scarf or is a draft; a step the page cannot read is left out. */
export function readPlanOutput(payload: unknown): Plan {
  const kind = isObject(payload) && (PLAN_KINDS as readonly unknown[]).includes(payload.kind) ? payload.kind as PlanKind : null;
  const projectless = kind === "repair" || kind === "draft" || kind === "part" || kind === "joint" || kind === "bolted" || kind === "scarf";
  if (!isObject(payload) || !isText(payload.id) || !(isText(payload.project) || (projectless && payload.project === null)) || !isText(payload.ask)
    || !(PLAN_STATES as readonly unknown[]).includes(payload.state)) throw unreadable("the plan");
  const steps = (Array.isArray(payload.steps) ? payload.steps : []).map(readPlanStep).filter((s): s is PlanStep => s !== null).sort((a, b) => a.n - b.n);
  const unread = (Array.isArray(payload.unread) ? payload.unread : [])
    .filter((u): u is UnreadPart => isObject(u) && isText(u.quote) && (UNREAD_REASONS as readonly unknown[]).includes(u.reason));
  const textOr = (v: unknown) => (isText(v) ? v : null);
  return {
    id: payload.id, kind, project: isText(payload.project) ? payload.project : null, ask: payload.ask, state: payload.state as PlanState, steps,
    done: Array.isArray(payload.done) ? payload.done.filter(isText) : [], base: textOr(payload.base), question: textOr(payload.question), unread,
    reason: textOr(payload.reason), writer: isText(payload.writer) ? payload.writer : "", model: textOr(payload.model), job: textOr(payload.job),
    version: payload.version ?? null, requests_left: wholeNumber(payload.requests_left) ? payload.requests_left : null,
    created_at: isText(payload.created_at) ? payload.created_at : "", approved_at: textOr(payload.approved_at),
    cases: Array.isArray(payload.cases) ? payload.cases.filter(isText) : [], case: textOr(payload.case),
    past_jobs: (Array.isArray(payload.past_jobs) ? payload.past_jobs : []).filter((j): j is Record<string, unknown> => isObject(j) && isText(j.job) && !!j.job)
      .map((j) => ({ job: j.job as string, name: textOr(j.name), closed: textOr(j.closed) })),
    run_card: readRunCard(payload.run_card),
  };
}

/** A plan's run card, checked: none unless every row can be read, since the card says that it leaves nothing of the run out. */
function readRunCard(payload: unknown): PlanRunCard | null {
  if (!isObject(payload) || !Array.isArray(payload.changes)) return null;
  const orNull = (v: unknown) => isText(v) && v ? v : null;
  const rows = (given: unknown): PlanRunValues[] | null => {
    const read = (Array.isArray(given) ? given : [null]).map((r: unknown) => isObject(r) && isText(r.what) && Array.isArray(r.values) && r.values.length && r.values.every(isText) ? { what: r.what, values: r.values as string[] } : null);
    return read.every((r) => r !== null) ? read : null;
  };
  const changes = payload.changes.map((c: unknown) => isObject(c) && isText(c.what) && (isText(c.now) || isText(c.was)) ? { what: c.what, now: orNull(c.now), was: orNull(c.was) } : null);
  const worked_at = rows(payload.worked_at), rest = rows(payload.rest);
  return worked_at && rest && changes.every((c) => c !== null) ? { changes, stops: orNull(payload.stops), worked_at, rest } : null;
}

/** An approval's answer, checked: the plan and the project are needed; the job and the check are read when the server sent them. */
export function readPlanApproval(payload: unknown): PlanApproval {
  if (!isObject(payload)) throw unreadable("the plan's approval");
  const plan = readPlanOutput(payload.plan);
  const project = readProjectRecord(payload.project);
  const job = isObject(payload.job) ? readJob(payload.job) : null;
  let check: Checklist | null = null;
  const said = isObject(payload.check) ? (isObject(payload.check.checklist) ? payload.check.checklist : payload.check) : null;
  if (said) { try { check = readChecklist(said); } catch { check = null; } }
  return { plan, project, version: payload.version ?? null, job, check, runs: readPlanRuns(payload.runs) };
}

/** The runs an approval carried, in order; a run the page cannot read is left out. */
function readPlanRuns(value: unknown): PlanRun[] {
  return (Array.isArray(value) ? value : []).filter((r): r is PlanRun => isObject(r) && wholeNumber(r.n) && isText(r.tool) && "answer" in r)
    .map((r) => ({ n: r.n, tool: r.tool, answer: r.answer }));
}

/** A repair plan's approval: the plan as it stands, the repair it leaves (the page's repair from then on: the sweep's pick, after the
 * changes) and each run's answer. */
export type RepairPlanApproval = { plan: Plan; repair: RepairDescription; runs: PlanRun[] };

export function readRepairPlanApproval(payload: unknown): RepairPlanApproval {
  if (!isObject(payload) || !isObject(payload.repair) || Array.isArray(payload.repair)) throw unreadable("the plan's approval");
  return { plan: readPlanOutput(payload.plan), repair: payload.repair as RepairDescription, runs: readPlanRuns(payload.runs) };
}

const plansOf = (apiBase: string, project: string) => `${base(apiBase)}${PROJECTS}/${encodeURIComponent(project)}/plans`;

/** The engineer's sentence planned on the project's setup as the server holds it; a sentence of several cases, its next case after
 * `casesDone` (the words of each case planned before, ADR-0144 amendment 5). A 404, or a 503 that says the API keeps no projects, means
 * there is no planner here (`noPlanner`): the page reads the sentence as before. */
export async function askPlan(apiBase: string, project: string, ask: string, signal?: AbortSignal, casesDone: readonly string[] = []): Promise<Plan> {
  const body = casesDone.length ? { ask, cases_done: casesDone } : { ask };
  return readPlanOutput(await call(plansOf(apiBase, project), { method: "POST", headers, body: JSON.stringify(body), signal }, "the plan"));
}

/** A plan as it stands, its steps' states with it. */
export async function readPlan(apiBase: string, project: string, plan: string, signal?: AbortSignal): Promise<Plan> {
  return readPlanOutput(await call(`${plansOf(apiBase, project)}/${encodeURIComponent(plan)}`, { method: "GET", headers, signal }, "reading the plan"));
}

/** The plan approved on the setup it was worked out on (`digest`, the plan's `base`): a 409 when the model changed since, or the plan
 * was approved already. */
export async function approvePlan(apiBase: string, project: string, plan: string, digest: string | null, signal?: AbortSignal): Promise<PlanApproval> {
  const payload = await call(`${plansOf(apiBase, project)}/${encodeURIComponent(plan)}/approve`,
    { method: "POST", headers, body: JSON.stringify({ base: digest }), signal }, "approving the plan");
  return readPlanApproval(payload);
}

/** A step the page carries (`qa`, `answer`) reported to the plan, with its line; the plan as it then stands, when the server sends one. */
export async function reportPlanStep(apiBase: string, project: string, plan: string, n: number, state: StepState, note: string | null,
  signal?: AbortSignal): Promise<Plan | null> {
  const payload = await call(`${plansOf(apiBase, project)}/${encodeURIComponent(plan)}/steps/${n}`,
    { method: "POST", headers, body: JSON.stringify({ state, note }), signal }, "reporting the plan's step");
  try { return readPlanOutput(payload); } catch { return null; }
}

/** True when an answer means there is no planner here and the page reads the sentence as before: no such route (404), or an API that
 * keeps no projects (`noProjectStore`). */
export const noPlanner = (error: unknown): boolean => noProjectStore(error) || (error instanceof StudioError && error.status === 404);

/** A stated problem read into fields for the engineer to confirm (ADR-0233), with what they added after a reading of it. */
export async function readStatement(apiBase: string, statement: string, added: readonly string[] = [], signal?: AbortSignal): Promise<Reading> {
  return knownReading(await call(`${base(apiBase)}/v1/workspace/readings`, { method: "POST", headers, body: JSON.stringify({ statement, added }), signal }, "the reading"));
}

/** The engineer's pick among a reading's own choices, taken by the server's code with no model. */
export async function chooseInReading(apiBase: string, id: string, choices: Record<string, string>, signal?: AbortSignal): Promise<Reading> {
  return knownReading(await call(`${base(apiBase)}/v1/workspace/readings/${encodeURIComponent(id)}/choices`, { method: "POST", headers, body: JSON.stringify({ choices }), signal }, "the reading"));
}

/** A reading confirmed: the project its setup was kept as and the plan on it to approve, with the digest it was made on. */
export async function confirmReading(apiBase: string, id: string, signal?: AbortSignal): Promise<{ project: string; plan: string; base: string }> {
  const payload = await call(`${base(apiBase)}/v1/workspace/readings/${encodeURIComponent(id)}/confirm`, { method: "POST", headers, body: "{}", signal }, "confirming the reading");
  if (!isObject(payload) || !isText(payload.project) || !isText(payload.plan) || !isText(payload.base)) throw unreadable("the confirmed reading");
  return { project: payload.project, plan: payload.plan, base: payload.base };
}

const REPAIR_READINGS = "/v1/workspace/repair-readings";

/** A whole repair message read into fields for the engineer to confirm (ADR-0254), with what they added after a reading of it. */
export async function readRepairMessage(apiBase: string, statement: string, added: readonly string[] = [], signal?: AbortSignal): Promise<RepairReading> {
  return knownRepair(await call(`${base(apiBase)}${REPAIR_READINGS}`, { method: "POST", headers, body: JSON.stringify({ statement, added }), signal }, "the reading"));
}

/** The engineer's pick among a repair reading's own choices, taken by the server's code with no model. */
export async function chooseInRepairReading(apiBase: string, id: string, choices: Record<string, string>, signal?: AbortSignal): Promise<RepairReading> {
  return knownRepair(await call(`${base(apiBase)}${REPAIR_READINGS}/${encodeURIComponent(id)}/choices`, { method: "POST", headers, body: JSON.stringify({ choices }), signal }, "the reading"));
}

/** A repair reading confirmed: worked by the server's code, with the table its page opens on and every question answered. */
export async function confirmRepairReading(apiBase: string, id: string, signal?: AbortSignal): Promise<RepairConfirmed> {
  const done = readRepairConfirmed(await call(`${base(apiBase)}${REPAIR_READINGS}/${encodeURIComponent(id)}/confirm`, { method: "POST", headers, body: "{}", signal }, "confirming the repair"));
  if (!done) throw unreadable("the confirmed repair");
  return done;
}

function knownRepair(payload: unknown): RepairReading {
  const reading = readRepairReading(payload);
  if (!reading) throw unreadable("the reading");
  return reading;
}

function knownReading(payload: unknown): Reading {
  const reading = readReading(payload);
  if (!reading) throw unreadable("the reading");
  return reading;
}

/** A first draft of a part from one sentence (ADR-0163): the template it starts from, its typed shape changes and FEA's words, checked by
 * the server and counted with the day's planned requests. It names no project: the CAD page makes the part once the engineer applies it. */
export async function askDraft(apiBase: string, ask: string, signal?: AbortSignal): Promise<Plan> {
  return readPlanOutput(await call(`${base(apiBase)}/v1/workspace/drafts`, { method: "POST", headers, body: JSON.stringify({ ask }), signal }, "the draft"));
}

/** The start of a part from words (ADR-0206 amendment 1): a whole problem with no file read for the shape of its part, checked by the
 * server and counted with the day's planned requests. Its first step's change holds the drawn part's description, its last the statement
 * whole. It names no project and no kind. */
export async function askPartStart(apiBase: string, ask: string, signal?: AbortSignal): Promise<Plan> {
  return readPlanOutput(await call(`${base(apiBase)}/v1/workspace/part-starts`, { method: "POST", headers, body: JSON.stringify({ ask }), signal }, "the part's start"));
}

/** A part drawn from its description (ADR-0206): the STEP file the part's page then opens as one brought in, or the sentence of why
 * it cannot be drawn. */
export type PartDrawn = { state: "drawn"; file_base64: string; again?: PartDrawnAgain;
  /** what each move of a v2 description became in the map (ADR-0213), with the map they name: the page names a picked hole's sizes by
   * them (ADR-0172 amendment 13) */
  features?: { map: PartMap; features: Record<string, { is: string; wall?: string; hole?: string } & Record<string, unknown>> } } | { state: "refused"; problem: string };
/** What a part drawn again at other named sizes comes with (ADR-0215): the description that draws it now, the design with every size
 * as drawn, the setup carried over to the new drawing, and everything of the setup that could not be carried, each with where it
 * was and why. */
export type PartDrawnAgain = { description: Record<string, unknown>; design: ModelDesign; setup: PartSetup; notFound: { id: string; was: string; says: string }[] };

export function readPartDrawn(payload: unknown): PartDrawn {
  if (!isObject(payload)) throw unreadable("the drawn part");
  if (payload.state === "refused") return { state: "refused", problem: isText(payload.problem) ? payload.problem : "This part could not be drawn." };
  if (payload.state !== "drawn" || !isText(payload.file_base64)) throw unreadable("the drawn part");
  const read = (() => { try { return readPartRead({ state: "read", map: payload.map, drawing: null }); } catch { return null; } })();
  const features = isObject(payload.features) && read?.state === "read" && Object.values(payload.features).every((f) => isObject(f) && isText(f.is))
    ? { features: { map: read.map, features: payload.features as NonNullable<Extract<PartDrawn, { state: "drawn" }>["features"]>["features"] } } : {};
  if (!isObject(payload.setup)) return { state: "drawn", file_base64: payload.file_base64, ...features };
  // drawn again: the setup carried is the part's from here on, so an answer that does not read whole is not taken in part
  const design = readModelDesign(payload.design);
  const setup = payload.setup as Partial<PartSetup>;
  if (!design || !isObject(payload.description) || !Array.isArray(setup.regions) || !Array.isArray(setup.supports) || !Array.isArray(setup.loads)) throw unreadable("the part drawn again");
  const notFound = (Array.isArray(payload.not_found) ? payload.not_found : []).filter(isObject)
    .map((entry) => ({ id: isText(entry.id) ? entry.id : "", was: isText(entry.was) ? entry.was : "", says: isText(entry.says) ? entry.says : "It could not be carried over." }));
  return { state: "drawn", file_base64: payload.file_base64, again: { description: payload.description, design, setup: payload.setup as unknown as PartSetup, notFound }, ...features };
}

export async function drawPart(apiBase: string, description: Record<string, unknown>, signal?: AbortSignal): Promise<PartDrawn> {
  return readPartDrawn(await call(`${base(apiBase)}/v1/part-drawings`, { method: "POST", headers, body: JSON.stringify({ description }), signal }, "drawing the part"));
}

/** A part drawn from a description drawn again at other named sizes, its setup carried over (`POST /v1/part-redrawings`, ADR-0206
 * amendment 26): asked by a rule of the page's own, never by a plan. Answered as a `change_size` step's drawing is. */
export async function redrawPart(apiBase: string, ask: { description: Record<string, unknown>; sizes: Record<string, number>; design: string;
  part_map: PartMap; setup: PartSetup; motion?: PartMotion }, signal?: AbortSignal): Promise<PartDrawn> {
  return readPartDrawn(await call(`${base(apiBase)}/v1/part-redrawings`, { method: "POST", headers, body: JSON.stringify(ask), signal }, "drawing the part again"));
}

const REPAIR_PLANS = "/v1/workspace/repair-plans";
const repairPlanOf = (apiBase: string, plan: string) => `${base(apiBase)}${REPAIR_PLANS}/${encodeURIComponent(plan)}`;

/** The engineer's sentence planned on the repair the page holds (ADR-0144, step 5): a repair is not a kept project, so the description
 * goes with the sentence. For the next case of a sentence of several (two adhesives, one at a time), `casesDone` names the words of each
 * case planned before (ADR-0144 amendment 7). A 422 says, in the engine's words, why the repair cannot be read. */
export async function askRepairPlan(apiBase: string, ask: string, repair: RepairDescription, signal?: AbortSignal,
  casesDone: readonly string[] = []): Promise<Plan> {
  const body = casesDone.length ? { ask, repair, cases_done: casesDone } : { ask, repair };
  return readPlanOutput(await call(`${base(apiBase)}${REPAIR_PLANS}`, { method: "POST", headers, body: JSON.stringify(body), signal }, "the plan"));
}

/** A repair's plan as it stands, its steps' states with it. */
export async function readRepairPlan(apiBase: string, plan: string, signal?: AbortSignal): Promise<Plan> {
  return readPlanOutput(await call(repairPlanOf(apiBase, plan), { method: "GET", headers, signal }, "reading the plan"));
}

/** A repair's plan approved with the repair the page holds and the plan's `base`: the server carries every step but the answers inside
 * the request (a solve or a bond takes seconds, up to about two minutes). A 409 when the repair changed since, or the plan was approved
 * already. */
export async function approveRepairPlan(apiBase: string, plan: string, repair: RepairDescription, digest: string | null,
  signal?: AbortSignal): Promise<RepairPlanApproval> {
  const payload = await call(`${repairPlanOf(apiBase, plan)}/approve`, { method: "POST", headers, body: JSON.stringify({ repair, base: digest }), signal },
    "approving the plan");
  return readRepairPlanApproval(payload);
}

/** A repair plan's answer step reported, with its line; the plan as it then stands, when the server sends one. */
export async function reportRepairPlanStep(apiBase: string, plan: string, n: number, state: StepState, note: string | null,
  signal?: AbortSignal): Promise<Plan | null> {
  const payload = await call(`${repairPlanOf(apiBase, plan)}/steps/${n}`, { method: "POST", headers, body: JSON.stringify({ state, note }), signal },
    "reporting the plan's step");
  try { return readPlanOutput(payload); } catch { return null; }
}

/** A bonded joint's plans (ADR-0184 amendment 2): a sentence on the joint's page planned with the table the page holds, approved once with
 * that table, the server making the description with the engine and working the joint it leaves; the page answers each answer step. */
const JOINT_PLANS = "/v1/workspace/joint-plans";
const jointPlanOf = (apiBase: string, plan: string) => `${base(apiBase)}${JOINT_PLANS}/${encodeURIComponent(plan)}`;
export type JointPlanApproval = { plan: Plan; joint: JointTable; report: JointReport | null /* none where the plan only wrote a formula */ };

export function readJointPlanApproval(payload: unknown): JointPlanApproval {
  if (!isObject(payload) || !isObject(payload.joint) || payload.report !== null && (!isObject(payload.report) || !Array.isArray(payload.report.adhesives))) throw unreadable("the plan's approval");
  return { plan: readPlanOutput(payload.plan), joint: payload.joint as JointTable, report: payload.report as unknown as JointReport | null };
}

export async function askJointPlan(apiBase: string, ask: string, joint: JointTable, signal?: AbortSignal): Promise<Plan> {
  return readPlanOutput(await call(`${base(apiBase)}${JOINT_PLANS}`, { method: "POST", headers, body: JSON.stringify({ ask, joint: jointSent(joint) }), signal }, "the plan"));
}

export async function readJointPlan(apiBase: string, plan: string, signal?: AbortSignal): Promise<Plan> {
  return readPlanOutput(await call(jointPlanOf(apiBase, plan), { method: "GET", headers, signal }, "reading the plan"));
}

/** A joint's plan approved with the joint the page holds and the plan's `base`: a 409 when the joint changed since, or the plan was
 * approved already. */
export async function approveJointPlan(apiBase: string, plan: string, joint: JointTable, digest: string | null, signal?: AbortSignal): Promise<JointPlanApproval> {
  const payload = await call(`${jointPlanOf(apiBase, plan)}/approve`, { method: "POST", headers, body: JSON.stringify({ joint: jointSent(joint), base: digest }), signal },
    "approving the plan");
  return readJointPlanApproval(payload);
}

/** A joint plan's answer step reported, with its line; the plan as it then stands, when the server sends one. */
export async function reportJointPlanStep(apiBase: string, plan: string, n: number, state: StepState, note: string | null, signal?: AbortSignal): Promise<Plan | null> {
  const payload = await call(`${jointPlanOf(apiBase, plan)}/steps/${n}`, { method: "POST", headers, body: JSON.stringify({ state, note }), signal },
    "reporting the plan's step");
  try { return readPlanOutput(payload); } catch { return null; }
}

/** A bolted joint's plans (ADR-0236): a sentence planned with the values its conversation holds, approved once with them, the server making
 * the description and working it. A value the joint cannot be worked without comes back in `missing`, with one question for all of them. */
const BOLTED_PLANS = "/v1/workspace/bolted-plans";
export type BoltedApproval = { plan: Plan; bolted: BoltedTable; report: BoltedReport | null; missing: string[]; question: string | null; compared: Record<string, BoltedWorkedOut>; engine_version: string };

export function readBoltedApproval(payload: unknown): BoltedApproval {
  if (!isObject(payload) || !isObject(payload.bolted) || payload.report !== null && (!isObject(payload.report) || !Array.isArray(payload.report.rows) || payload.report.drawing !== null && !isObject(payload.report.drawing))) throw unreadable("the answer");
  return { plan: readPlanOutput(payload.plan), bolted: payload.bolted as BoltedTable, report: payload.report as unknown as BoltedReport | null,
    missing: Array.isArray(payload.missing) ? payload.missing.filter(isText) : [], question: isText(payload.question) ? payload.question : null,
    compared: isObject(payload.compared) ? payload.compared as Record<string, BoltedWorkedOut> : {}, engine_version: isText(payload.engine_version) ? payload.engine_version : "" };
}

export async function askBoltedPlan(apiBase: string, ask: string, bolted: BoltedTable, signal?: AbortSignal): Promise<Plan> {
  return readPlanOutput(await call(`${base(apiBase)}${BOLTED_PLANS}`, { method: "POST", headers, body: JSON.stringify({ ask, bolted }), signal }, "the plan"));
}

export async function approveBoltedPlan(apiBase: string, plan: string, bolted: BoltedTable, digest: string | null, signal?: AbortSignal): Promise<BoltedApproval> {
  return readBoltedApproval(await call(`${base(apiBase)}${BOLTED_PLANS}/${encodeURIComponent(plan)}/approve`, { method: "POST", headers, body: JSON.stringify({ bolted, base: digest }), signal }, "working the joint"));
}

/** A flush scarf's plans (ADR-0243 amendment 2), as a bolted joint's: planned with the values the conversation holds and approved once with them. The
 * report is null where a value is missing, and where a comparison is the whole answer. With `confirm` nothing was worked yet: `scarf` holds the values a new
 * statement would be worked with, for the engineer's yes, which the same plan is then approved with (amendment 8). */
const SCARF_PLANS = "/v1/workspace/scarf-plans";
export type ScarfApproval = { plan: Plan; scarf: ScarfTable; report: ScarfReport | null; missing: string[]; question: string | null; compared: Record<string, ScarfCompared>; confirm: ScarfShown | null; engine_version: string };

export function readScarfApproval(payload: unknown): ScarfApproval {
  if (!isObject(payload) || !isObject(payload.scarf) || payload.report !== null && (!isObject(payload.report) || !isObject(payload.report.shape) || !isObject(payload.report.lengths) || !Array.isArray(payload.report.not_checked))) throw unreadable("the answer");
  return { plan: readPlanOutput(payload.plan), scarf: payload.scarf as ScarfTable, report: payload.report as unknown as ScarfReport | null,
    missing: Array.isArray(payload.missing) ? payload.missing.filter(isText) : [], question: isText(payload.question) ? payload.question : null,
    compared: isObject(payload.compared) ? payload.compared as Record<string, ScarfCompared> : {},
    confirm: isObject(payload.confirm) && isObject(payload.confirm.patch) ? payload.confirm as ScarfShown : null, engine_version: isText(payload.engine_version) ? payload.engine_version : "" };
}

export async function askScarfPlan(apiBase: string, ask: string, scarf: ScarfTable, signal?: AbortSignal): Promise<Plan> {
  return readPlanOutput(await call(`${base(apiBase)}${SCARF_PLANS}`, { method: "POST", headers, body: JSON.stringify({ ask, scarf }), signal }, "the plan"));
}

export async function approveScarfPlan(apiBase: string, plan: string, scarf: ScarfTable, digest: string | null, confirmed = false, signal?: AbortSignal): Promise<ScarfApproval> {
  return readScarfApproval(await call(`${base(apiBase)}${SCARF_PLANS}/${encodeURIComponent(plan)}/approve`, { method: "POST", headers, body: JSON.stringify({ scarf, base: digest, ...(confirmed ? { confirmed } : {}) }), signal }, "working the scarf"));
}

/** Any part brought in as a STEP file (ADR-0167 to ADR-0172): read into its map with a light drawing beside it, planned from a sentence
 * with its map and the setup the page holds, and solved as a job. Nothing of the part is kept by the service: the page holds the file,
 * the map and the setup, and sends them with each request. The map and the result are the fea package's answers, read here as they are;
 * the page words them and computes nothing (ADR-0001). */
export type PartRole = { is: string; why?: string; name_agrees?: boolean | null };
export type PartEdge = { id: string; length_mm: number; centre_mm: number[]; face?: number; facing?: number[]; curves?: number[]; meets?: string[] };
export type PartWall = {
  id: string; body: string; name: string | null; drawn_as: string; thickness_mm: number | null; shape: { is: string };
  area_mm2: number; size_mm: number[]; centre_mm: number[]; role: PartRole; edges: PartEdge[];
} & Record<string, unknown>;
export type PartKindRead = { is: string; says: string; why?: string[]; open?: string[] };
export type PartMap = { schema: string; name: string | null; walls: PartWall[]; kind: PartKindRead } & Record<string, unknown>;
/** The drawing answered beside the map (ADR-0167 amendment 3): each wall's side A as x, y, z after each other in mm and three indices a
 * triangle; each edge as a line of points. `complete` is false when the cap left walls undrawn. */
export type PartDrawing = {
  walls: { id: string; positions: number[]; triangles: number[] }[];
  /** each line one curve of an edge; `is` what the curve is (straight, arc with its radius, or curve), ADR-0167 amendment 18 */
  edges: { wall: string; edge: string; points: number[]; is?: string; radius_mm?: number }[];
  /** each hole's rim as one closed line, and each corner where two of a wall's edges meet with the angle between them (amendment 18);
   * a drawing from before has neither */
  holes?: { wall: string; hole: string; points: number[] }[];
  corners?: { wall: string; edges: [string, string]; at_mm: number[]; angle_degrees: number }[];
  triangles: number; size_mm: number; complete: boolean;
};
/** `shape`: the CAD agent's own checks of the part's shape (ADR-0208 amendment 1), which the part's chat says as warnings (amendment 2);
 * read by `readOwnChecks`, null when the API sent none. */
export type PartRead = { state: "read"; map: PartMap; drawing: PartDrawing | null; shape: unknown } | { state: "refused"; problem: string };
/** A ply; or a sandwich core layer (ADR-0169 amendment 14), `{ core, thickness_mm }` with no material or angle, its axes the region's. */
export type PartPly = { material: string; angle_degrees: number; thickness_mm: number; core?: string };
/** A region; `drawn_at` says where its drawn surface lies in its stack, its middle when left out (ADR-0169 amendment 15). */
export type PartRegion = { id: string; name?: string | null; walls: string[]; plies: PartPly[]; zero_degrees?: number[];
  drawn_at?: "middle" | "side_a" | "side_b" | { from_side_a_mm: number } };
export type PartEdgeRef = { wall: string; edge: string };
/** A support (ADR-0168): clamped, pinned, held in the freedoms it names, or a symmetry plane by its normal (ADR-0193). */
export type PartSupport = { id: string; on: PartEdgeRef[]; holds: string; freedoms?: string[]; normal?: string; moves_mm?: number[] };
/** A load: an edge force or a pressure acts `on` edges or walls, a point force on one `wall` at its point `at_mm` (ADR-0168 amendment 1). */
export type PartLoad = { id: string; is: string; on?: (string | PartEdgeRef)[]; wall?: string; at_mm?: number[]; pressure_kPa?: number; pushes_on?: string; distribution?: "uniform" | "sine";
  force_N?: number[];
  /** A pressure's size along one or two directions, each a line of [s_mm, factor] points, and a direction it acts along per projected
   * area in place of its walls' normal (ADR-0169 amendment 12). */
  varies?: { along: number[]; points: number[][] }[]; acts?: { along: number[]; per: "projected area" } } & Record<string, unknown>;
/** A point of a wall where the solve reads the displacement (ADR-0168 amendment 1). */
export type PartProbe = { id: string; wall: string; at_mm: number[]; name?: string | null };
/** A part's setup (`anisotropy.part-setup.v1`, ADR-0168): its regions with their plies, its supports and loads, the points read when it
 * names some, and the criterion when one is stated. */
/** A ply material the setup states by its constants, in MPa (ADR-0168 amendment 2); a ply names it by its id. */
export type PartMaterial = { id: string; name: string; E1_MPa: number; E2_MPa: number; G12_MPa: number; nu12: number;
  G13_MPa?: number | null; G23_MPa?: number | null; strengths_MPa?: Record<string, number> | null; density_kg_m3?: number | null; source?: string | null };
export type PartSetup = { schema: string; regions: PartRegion[]; supports: PartSupport[]; loads: PartLoad[]; probes?: PartProbe[];
  materials?: PartMaterial[]; criterion?: string } & Record<string, unknown>;
export const EMPTY_PART_SETUP: PartSetup = { schema: "anisotropy.part-setup.v1", regions: [], supports: [], loads: [] };
/** The setup's check (`anisotropy.part-setup-check.v1`): `ready`, or `incomplete` with its problems, each a sentence. */
export type PartCheck = { state: string; problems: { where?: string; says: string }[]; notes: { where?: string; says: string }[]; criterion: string | null;
  criterion_stated: boolean } & Record<string, unknown>;
/** A wall's lowest strength ratio, with `at_hole_edge` naming the hole when it was read at that hole's edge (ADR-0169 amendment 5),
 * `at_held_edge` when it was read at a clamped edge, and `not_known` when it lies beside a point where the model's stress has no
 * single value (ADR-0182 amendment 14). */
export type PartResultWall = { id: string; name: string | null; lowest_strength_ratio: number | null; ply: number | null; angle_degrees: number | null;
  at_mm: number[] | null; criterion: string; mode: string | null; region: string; at_hole_edge?: string | null; at_held_edge?: boolean;
  not_known?: PartNotKnown | null;
  /** With `not_known`, the wall's lowest away from every point where the model's stress has no finite value (ADR-0182 amendment 20). */
  away?: { lowest_strength_ratio: number | null; ply: number | null; angle_degrees: number | null; at_mm: number[] | null; mode: string | null;
    at_held_edge?: boolean; at_free_edge?: boolean; at_hole_edge?: string | null } | null;
  /** The wall's largest ply stresses over every face it reads (ADR-0198 amendment 3): each null where no face has that sign. */
  largest_stress?: Partial<Record<PartStressKey, PartStressAt | null>> | null;
  /** The face at the wall's lowest strength ratio, with its three stresses (ADR-0198 amendment 3). */
  lowest_face?: { ply: number; angle_degrees: number; face: string; height_mm?: number; stress_MPa: number[]; strength_ratio: number; mode: string | null;
    value_known?: boolean; why?: string } | null };
/** The point beside a wall's lowest strength ratio where the model's stress has no single value (`part_shell.SINGULAR`, ADR-0182
 * amendment 14): a point force, where a clamp ends beside a free edge, where other walls (`walls`) meet a clamped edge, or a corner of
 * clamped edges. */
export type PartNotKnown = { is: (typeof SINGULAR_KINDS)[number]; walls: string[] };
/** The kinds of point where the model's stress has no finite value (`part_shell.SINGULAR`). */
export const SINGULAR_KINDS = ["point force", "support end", "held joint", "held corner"] as const;
/** The stresses a wall's `largest_stress` holds (ADR-0198 amendment 3): along the fibres and across them, each sign, and in-plane shear. */
export const PART_STRESS_KEYS = ["sigma1_tension", "sigma1_compression", "sigma2_tension", "sigma2_compression", "tau12"] as const;
export type PartStressKey = (typeof PART_STRESS_KEYS)[number];
/** One of a wall's largest ply stresses: its value, ply, face and place; `value_known` false at a singular place, `why` naming it. */
export type PartStressAt = { MPa: number; ply: number; angle_degrees: number; face: string; at_mm: number[]; at_hole_edge?: string | null;
  value_known: boolean; why?: string };
/** The loads at which the part's first ply fails (ADR-0198 amendment 3): every load and support movement times the lowest ratio, each
 * in its own kind; null without a ratio or for an answer that is not static. */
export type PartFirstPlyFailure = { ratio: number; wall: string; ply: number; angle_degrees: number; mode: string | null;
  loads: { id: string; is: string; force_N?: number[]; pressure_kPa?: number; acceleration_m_s2?: number[]; moment_N_mm?: number[] }[];
  supports_moved: { id: string; moves_mm: number[] }[]; value_known: boolean; why?: string; says: string };
/** One value followed over a mesh study's meshes (ADR-0189 amendment 2), the shape the plate page's study shares: its name, where it is,
 * its unit, its value on each mesh, whether it settled (and the error estimated left in the last), is not settling as at a singular
 * point, or is small beside the others read with it; and its sentence. */
export type PartStudied = { name: string; where: string | null; unit: string; values: number[]; settled: boolean; singular: boolean;
  left: number | null; small?: boolean; says: string };
/** What the model itself leaves out beside the mesh: a theory limit, or what a second solver found. */
export type PartModelLimit = { kind: "theory limit" | "second solver"; says: string; share?: number; difference?: number };
export type PartMeshStudy = { meshes: { element_size_mm: number; elements: number }[]; numbers: PartStudied[]; read?: PartStudied[];
  model?: PartModelLimit[]; settled: boolean; says: string };
/** What a part solved once for each value listed of one quantity asks (ADR-0171 amendment 7), as the plan's solve step carries it: a
 * total thickness in mm on the walls named, or the size of one load by its id (N for a force, kPa for a pressure). Or a study of one
 * of the model's named sizes (ADR-0224): the part drawn again from its description at each value and solved, each held to the rules
 * (`lib/part-size-study.ts`). */
export type PartSweep = { what: "total_thickness" | "load"; walls?: string[]; load?: string; values: number[] }
  | { what: "size"; size: string; description: Record<string, unknown>; values: number[];
    rules?: { least_strength_ratio?: number; least_buckling_factor?: number; least_web_mm?: number } };
/** One case's numbers, to set beside the others: the lowest strength ratio and where, the largest displacement, the values read at
 * points. */
export type PartCaseNumbers = { lowest_strength_ratio: number | null; wall: string | null; ply: number | null; criterion: string | null;
  largest_displacement_mm: number | null; displaced_wall: string | null; points: { name: string; where: string; unit: string; value: number }[] };
export type PartCases = { what: "total_thickness" | "load"; unit: string; walls?: string[]; load?: string; values: number[];
  cases: { value: number; numbers: PartCaseNumbers }[] };
/** The plies' stresses at one height asked through a point read (ADR-0198 amendment 4): the ply that holds it, both on an interface, in
 * the fibre axes and the wall's 0 and 90 degree directions; the transverse shear where the solve gives it. */
export type PartProbeHeight = {
  asked: string; height_mm: number; on_interface: boolean; transverse_shear_MPa?: number[];
  plies: { ply: number; angle_degrees: number; stress_MPa: number[]; stress_wall_MPa: number[] }[];
};
/** A point read in a part solved (ADR-0169 amendment 2): where on its wall's mesh it was read, how far the point stated lies from there,
 * and its displacement. */
export type PartResultProbe = { id: string; name: string | null; wall: string; at_mm: number[]; off_mm: number; displacement_mm: number[];
  at_heights?: PartProbeHeight[] };
/** The EI a beam of a strip's length, supports and loads needs to deflect as the solved strip does (ADR-0198 amendment 6): the
 * deflection it is worked from and where (`probe` null where it is the part's largest), the strip's sizes, its loads summed, and the
 * textbook formula where the strip is one of its cases. */
export type PartImpliedStiffness = { EI_N_mm2: number; EI_N_m2: number; deflection_mm: number; at_mm: number[]; probe: string | null;
  length_mm: number; width_mm: number; force_N: number; moment_N_mm: number; formula: string | null };
/** A part solved (`anisotropy.part-result.v1`, ADR-0169): the mesh, the largest displacement and where, each point read, each wall's lowest
 * strength ratio with its ply, angle and mode, each support's force and moment, each load as applied, and the checks that it balances. */
export type PartResult = {
  schema: string; state: string;
  /** `digest` names the mesh the answer came from (ADR-0169 amendment 6): a repeat on another mesh can read a part in 100,000 apart.
   * `rows_across`, on our shell, each narrow wall laid in rows across its narrowest span and its rows (ADR-0182 amendment 9). */
  mesh: { elements: number; nodes: number; element_size_mm: number; element: string; element_size_from: string; digest?: string;
    rows_across?: Record<string, number> };
  displacement: { largest_mm: number; at_mm: number[]; wall: string; vector_mm: number[] };
  walls: PartResultWall[];
  /** The loads at which the first ply fails (ADR-0198 amendment 3); absent in a result made before it. */
  first_ply_failure?: PartFirstPlyFailure | null;
  /** Each cored wall's largest transverse shear in its core, sqrt(τxz² + τyz²), with its ratio to the core's shear strength where stated
   * (ADR-0169 amendment 14). */
  core_shear?: { wall: string; region: string; ply: number; core: string; largest_shear_MPa: number; at_mm: number[];
    shear_strength_MPa: number | null; strength_ratio: number | null; why?: string;
    /** The same read on elements that touch no held node, so a held edge's boundary layer is told apart. */
    largest_away?: { largest_shear_MPa: number; ply: number; at_mm: number[]; strength_ratio: number | null } | null }[] | null;
  /** Why some plies have no strength ratio: their material states no strengths (ADR-0169 amendment 4); null when every ply has one. */
  strength_ratios_missing?: string | null;
  /** The walls of a part solved as shells beside whose holes and free edges each ply's stress can differ from laminate theory: those
   * with a ply at other than 0 and 90 degrees (ADR-0169 amendment 7). Null when no wall is one, or the part was solved as one layer. */
  edge_plies?: { walls: string[]; holes: string[]; free_edges: string[]; says: string } | null;
  supports: { id: string; holds: string; force_N: number[]; moment_N_mm: number[]; about_mm: number[]; freedoms?: string[]; moves_mm?: number[] }[];
  loads: { id: string; force_N: number[]; at_mm?: number[]; off_mm?: number }[];
  probes?: PartResultProbe[];
  /** The bending stiffness EI a strip's own deflection implies (ADR-0198 amendment 6); absent where no one EI describes the part. */
  implied_stiffness?: PartImpliedStiffness;
  /** the mesh study, where the solve was asked on three meshes (ADR-0189 amendment 2): every value followed in one shape */
  mesh_study?: PartMeshStudy;
  /** every case's numbers, where the part was solved once for each value listed (ADR-0171 amendment 7); the rest is the first case's */
  cases?: PartCases;
  /** a study of one of the model's named sizes (ADR-0224): every sample's numbers, the rules and the pick; the rest is the answer of the
   * sample it names as shown, whole. Read through `readSizeStudy` (`lib/part-size-study.ts`) */
  size_study?: unknown;
  /** what the solve found (ADR-0202): absent or "static" for the answer to the loads alone */
  analysis?: string;
  /** a buckling solve's factors on the loads (ADR-0202 amendment 1), the lowest first; the rest of the result is its static answer */
  buckling?: PartBuckling;
  /** a part followed to failure (ADR-0205): what was raised, each ply failure, and under a moved support its force against its move
   * (amendment 3); the rest of the result is the static answer at the loads and moves stated */
  progressive?: PartProgressive;
  checks: PartResultCheck[];
  /** The answer's own checks read into one standing (`anisotropy.part-standing.v1`, ADR-0186 amendment 1): absent in a result made
   * before it. Read through `standingOf`, which leaves out one it cannot read. */
  standing?: PartStanding;
};
/** A point of a pull's curve: the moved support's move along its direction and its force on the part along it. */
export type PartPullPoint = { move_mm: number; force_n: number };
/** A moved support's record in a part followed to failure (ADR-0205 amendment 3): its force against its move, the stiffness the part
 * starts at, the first ply failure and the largest force. */
export type PartPulled = { support: string; along: number[]; stated_move_mm: number; start_stiffness_n_per_mm: number | null;
  first_failure: PartPullPoint | null; largest_force_n: number; at_move_mm: number; curve: PartPullPoint[] };
/** A ply's failure in a part followed to failure: its walls, ply, angle and mode, the elements it began in, and under a moved
 * support the move and force it began at, `when` before, at or after the largest force. */
export type PartPlyEvent = { factor: number; walls: string[]; ply: number; angle_degrees: number; mode: string; elements?: number;
  move_mm?: number; force_n?: number; when?: string };
/** One mesh of a pull solved on three (ADR-0205 amendment 4). */
export type PartPullMesh = { size_mm: number; rows?: number; elements: number; seconds?: number; largest_force_n: number; at_move_mm: number;
  first_fibre_force_n?: number | null };
/** A part followed to failure (`part_damage.solve_progressive`, ADR-0205): `raised` is "loads" or "moves"; under moves `moved` holds
 * each moved support's curve, `stages` the curve's named points in the order they are reached, and `meshes` the three meshes the
 * largest force was read on. `says` is the answer's own account. */
export type PartProgressive = { law: string; raised?: string; first_failure_factor: number | null; ultimate_factor: number | null;
  ultimate_settled?: boolean; meshes_settled?: boolean; break_starts_at_one_place?: boolean; may_read_high_measured_percent?: number | null; elements_along_fibres?: boolean; not_along_fibres_because?: string | null; stopped?: string; events: PartPlyEvent[]; events_not_listed?: number;
  moved?: PartPulled[]; stages?: { what: string; move_mm: number; force_n: number; when?: string }[];
  first_fibre_failure?: (PartPullPoint & { ply: number; angle_degrees: number; mode: string; when?: string }) | null;
  force_fell?: boolean; followed_down_to?: number | null; meshes?: PartPullMesh[]; elements_too_long?: number; element_needed_mm?: number | null;
  fracture_energies?: ({ material: string; from?: string } & Record<string, unknown>)[]; says: string };
/** A buckling solve's answer (ADR-0202 amendment 1): the lowest factor on the loads stated that buckles the part (null when the loads
 * press nothing: they pull more than they press), each mode's factor and the point its shape moves most at, and the lowest factor with
 * every load reversed where the solve found one. `searched_to_factor`, with no lowest factor: up to which there is none (amendment 6). */
export type PartBuckling = { lowest_factor: number | null; modes: { mode: number; factor: number; moves_most: { wall: string; at_mm: number[]; how?: string } | null }[];
  reversed_lowest_factor?: number | null; searched_to_factor?: number };
/** One check of a part's standing: its name, its verdict, what it says and the walls it touches (ADR-0186 amendment 1). */
export type PartStandingCheck = { name: string; verdict: "pass" | "warn" | "fail" | "not run"; says: string; walls: string[] };
/** A part's answer judged by its own checks: whether it is to be trusted, and each check (ADR-0186 amendment 1). */
export type PartStanding = { schema: string; trusted: boolean; checks: PartStandingCheck[]; opening: string; situations?: string[] };
/** A check on a part's answer: its name, whether it passed and what it says. The mesh check (`mesh at small features`, ADR-0169
 * amendment 3) also lists each small feature the mesh is too coarse beside and the walls whose strength ratio that leaves untrusted,
 * and the check of the stress at the holes its series (below). The second solver's (`twin`, ADR-0182 amendment 4) says where the two are not compared and why (`not_compared`), or, when it could not
 * run (`run` false), why not (`why`). */
export type PartResultCheck = { name: string; passed: boolean; says: string; walls?: string[];
  /** The part's buckling found beside its answer (`buckling` with `run` true, ADR-0202 amendment 7): the lowest factor on the loads that
   * buckles it, null where there is none up to `searched_to`; the factor its plies carry; whether it buckles first; and of which load case.
   * `settled` false: finer meshes can bring the factor lower, which is then the most it can be; `left`, the error left in it as a share;
   * `strength_case`, the load case whose plies fail first; `case_first`, whether the case buckles the part before its own plies fail. */
  factor?: number | null; searched_to?: number | null; strength?: number | null; first?: boolean; case?: string | null;
  strength_case?: string | null; case_first?: boolean;
  features?: { wall: string; feature: string; elements: number; needed: number; beside_lowest: boolean | null }[];
  /** The stress at the part's holes (`stress at holes`, ADR-0169 amendment 6): on one mesh, each holed wall's laminate peak against
   * the sharpest its elements round a hole are measured for; after the study that refines a flat sheet's rings, the series it solved
   * (each count round a hole, the elements, the lowest ratio of the walls with a hole), the estimate of the error left in the last and
   * whether it settled, or stopped where the answer swung up and down (`swung`) or at the most meshes it solves (`capped`). Either way `fails_all_the_same` says a ply fails however the stress at the holes is read. */
  peaks?: { wall: string; peak: number; along_degrees: number }[]; measured_to?: number | null;
  series?: { round: number; elements_round: number; elements: number; ratio: number; wall: string; seconds: number }[];
  estimate?: { ratio: number | null; order: number | null; left: number | null; monotone: boolean } | null;
  settled?: boolean; at_the_limit?: boolean; swung?: boolean; capped?: boolean; fails_all_the_same?: boolean; mark?: number;
  /** The displacement (`displacement`, ADR-0182 amendment 10): the meshes the study of a part our shell answers judged, its whole mesh
   * refined (each element size, rows across a narrow wall, elements, the largest displacement read away from point forces and each
   * probe's), the error it estimates is left in the last as a share of that largest (null when it cannot estimate one), the order the
   * series showed, whether that estimate is rough (an order below 1), and how far from a point force the largest is read. */
  meshes?: { size_mm: number; rows: number; elements: number; seconds: number; largest_mm: number; probes_mm: Record<string, number> }[];
  left?: number | null; order?: number | null; rough?: boolean; clear_mm?: number | null; largest_away_mm?: number | null;
  /** The corners' check of that study: the finest mesh solved again with each joint between walls held as firmly as on the first,
   * the share its largest displacement moved; where past the mark, the study's estimate (`left`, kept here) measures no mesh error and
   * the displacement is not known to better than how the part's corners are modelled (ADR-0182 amendment 10). */
  corners?: { passed: boolean; moved: number; tighter: number; largest_mm: number; held_mm: number; mark: number; seconds: number; says: string;
    left?: number | null; rough?: boolean };
  /** The curved walls' check (`curved walls`, ADR-0182 amendment 12): how much larger the displacement may read from how our shell joins
   * rotations inside walls that curve or twist, estimated from their curvature, as a share. */
  rise?: number;
  run?: boolean; why?: string; not_compared?: string };
export const PART_SOLVE_STATES = ["queued", "running", "done", "failed", "stopped"] as const;
/** A part's solve as it stands (ADR-0170): its stage while it runs (check, mesh, solve, read, then settle, the study of a part's holes, refine, the study of its displacement, or twin, the second solver's check), its result once done, why it was
 * refused once failed (`problem`, one sentence), or what to do after a stop (`message`). `early` is its answer while its second solver's
 * check still runs (ADR-0170 amendment 3): the numbers its result will hold, with no second solver's check and no standing yet. */
export type PartSolve = { job_id: string; state: (typeof PART_SOLVE_STATES)[number]; stage: string | null; stages_done: string[]; stages: string[];
  message: string | null; result: PartResult | null; problem: string | null; early?: PartResult | null };
/** What a part's design step asks for (ADR-0173's request `design`: the target, the material, the ply, the most plies, the angles and the
 * regions), as the server wrote it. The page reads none of it: it sends it back with the design as it is. */
export type PartDesignAsk = Record<string, unknown>;
/** A region as the design answers it (`anisotropy.part-design.v1`, ADR-0173): its walls; the layup it started with, its plies from side A,
 * their count and the walls' mass; the one chosen, its angles from side A and the stack in the design's words (null when the region was
 * not designed); and, from the verifying solve, its lowest strength ratio with the wall, ply, angle and mode, and whether it meets the
 * target. */
export type PartDesignRegion = {
  id: string; walls: string[]; designed: boolean;
  start: { plies: PartPly[]; count: number; thickness_mm: number | null; mass_g: number | null };
  chosen: { angles_degrees: number[]; stack: string | null; count: number; thickness_mm: number | null; mass_g: number | null };
  lowest_strength_ratio: number | null; wall: string | null; ply: number | null; angle_degrees: number | null; mode: string | null;
  meets_target: boolean | null;
  /** The verifying solve's lowest lies beside a point where the model's stress has no finite value (ADR-0173 amendment 1). */
  not_known?: PartNotKnown | null;
};
/** One region of one round of the design: the plies solved, the solve's lowest strength ratio and laminate theory's on that solve's
 * resultants, the stack the sizing chose, whether it meets the target there, and whether it changed. */
export type PartDesignRoundRegion = { id: string; solved_plies: number; lowest_strength_ratio: number | null; on_resultants: number | null;
  chosen_stack: string | null; chosen_plies: number; chosen_meets_target: boolean | null; changed: boolean };
/** A part's layup designed (`anisotropy.part-design.v1`, ADR-0173): `designed` when every designed region reaches the target in the
 * verifying solve, `fell short` otherwise; the target and the most plies it was designed to; each region; the regions that fall short;
 * the rounds; whether the layups settled and why the loop stopped; the walls' mass before and after; the designed setup; and the
 * the designed setup's check's state and the verifying solve's part-result. Only these fields are read. */
export type PartDesign = {
  state: "designed" | "fell short"; target_strength_ratio: number; most_plies: number; criterion: string | null;
  regions: PartDesignRegion[]; short: { where: string; says: string }[]; rounds: { round: number; regions: PartDesignRoundRegion[] }[];
  settled: boolean; stopped: string | null; mass_g: { before: number | null; after: number | null; missing: unknown };
  setup: PartSetup; setup_check: string | null; part_result: PartResult;
};
/** A part's design as it stands (`/v1/part-designs`, ADR-0173): a job as a part's solve is, its stages the design's (check, mesh, solve 1,
 * size 1, ... solve 4), its result the design once done. */
export type PartDesignJob = Omit<PartSolve, "result"> & { result: PartDesign | null };
/** A part's plan approved: the plan as it then stands, the setup its changes leave (the page's from then on) and that setup's check. */
export type PartPlanApproval = { plan: Plan; setup: PartSetup; check: PartCheck | null };

const numbers = (v: unknown): v is number[] => Array.isArray(v) && v.every((x) => typeof x === "number");

/** A part map and its drawing as `/v1/part-maps` answers them, checked for what the page reads: the walls with their ids and roles, the
 * part's kind, and each drawn wall's numbers. A drawing the page cannot read is left out, and the part is listed without it. */
export function readPartRead(payload: unknown): PartRead {
  if (!isObject(payload)) throw unreadable("the part's map");
  if (payload.state === "refused") return { state: "refused", problem: isText(payload.problem) ? payload.problem : "This file could not be read." };
  const map = payload.map;
  if (payload.state !== "read" || !isObject(map) || !Array.isArray(map.walls) || !isObject(map.kind) || !isText(map.kind.says)
    || !map.walls.every((w) => isObject(w) && isText(w.id) && isObject(w.role) && isText(w.role.is) && Array.isArray(w.edges))) throw unreadable("the part's map");
  const d = payload.drawing;
  const drawing = isObject(d) && Array.isArray(d.walls) && Array.isArray(d.edges)
    && d.walls.every((w) => isObject(w) && isText(w.id) && numbers(w.positions) && numbers(w.triangles))
    && d.edges.every((e) => isObject(e) && isText(e.wall) && isText(e.edge) && numbers(e.points)) ? d as unknown as PartDrawing : null;
  // the holes' rims and the corners (ADR-0167 amendment 18): each kept as it reads, so one the page cannot read is not picked
  if (drawing && isObject(d)) {
    drawing.holes = (Array.isArray(d.holes) ? d.holes as unknown[] : []).filter((h): h is NonNullable<PartDrawing["holes"]>[number] =>
      isObject(h) && isText(h.wall) && isText(h.hole) && numbers(h.points) && h.points.length >= 9);
    drawing.corners = (Array.isArray(d.corners) ? d.corners as unknown[] : []).filter((c): c is NonNullable<PartDrawing["corners"]>[number] =>
      isObject(c) && isText(c.wall) && Array.isArray(c.edges) && c.edges.length === 2 && c.edges.every(isText) && numbers(c.at_mm)
      && c.at_mm.length === 3 && typeof c.angle_degrees === "number" && Number.isFinite(c.angle_degrees));
  }
  return { state: "read", map: map as unknown as PartMap, drawing, shape: payload.shape ?? null };
}

const partResult = (r: unknown): PartResult | null =>
  isObject(r) && isObject(r.displacement) && Array.isArray(r.walls) && Array.isArray(r.supports) && Array.isArray(r.checks) ? r as unknown as PartResult : null;

/** A part's job as its route answers it, a solve's or a design's alike: its id and state are needed; its result is read when it is done. */
function readPartJob<T>(payload: unknown, what: string, result: (r: unknown) => T | null): Omit<PartSolve, "result"> & { result: T | null } {
  if (!isObject(payload) || !isText(payload.job_id) || !(PART_SOLVE_STATES as readonly unknown[]).includes(payload.state)) throw unreadable(what);
  const texts = (v: unknown) => (Array.isArray(v) ? v.filter(isText) : []);
  return { job_id: payload.job_id, state: payload.state as PartSolve["state"], stage: isText(payload.stage) ? payload.stage : null,
    stages_done: texts(payload.stages_done), stages: texts(payload.stages), message: isText(payload.message) ? payload.message : null,
    result: payload.state === "done" ? result(payload.result) : null, problem: isText(payload.problem) ? payload.problem : null };
}

/** A part's solve as `/v1/part-solves` answers it, checked: its id and state are needed; a result is read when the solve is done. */
export function readPartSolve(payload: unknown): PartSolve {
  const job = readPartJob(payload, "the part's solve", partResult);
  return job.state === "running" && isObject(payload) ? { ...job, early: partResult(payload.early) } : job;
}

const numberOrNull = (v: unknown): number | null => (finite(v) ? v : null);

/** A part's design (`anisotropy.part-design.v1`) checked for the fields the page reads, or null when it cannot be read: its state, target
 * and most plies; each region with its walls, start and choice; the rounds; the masses; the designed setup and the verifying solve. */
export function readPartDesign(d: unknown): PartDesign | null {
  if (!isObject(d) || (d.state !== "designed" && d.state !== "fell short") || !finite(d.target_strength_ratio) || !Array.isArray(d.regions)
    || !Array.isArray(d.rounds) || !isObject(d.mass_g) || !isObject(d.setup) || !Array.isArray(d.setup.regions)) return null;
  const part = partResult(d.part_result);
  if (!part) return null;
  const regions: PartDesignRegion[] = [];
  for (const r of d.regions) {
    if (!isObject(r) || !isText(r.id) || !Array.isArray(r.walls) || !isObject(r.start) || !isObject(r.chosen) || !Array.isArray(r.start.plies)
      || !numbers(r.chosen.angles_degrees)) return null;
    regions.push({
      id: r.id, walls: r.walls.filter(isText), designed: r.designed === true,
      start: { plies: r.start.plies as PartPly[], count: wholeNumber(r.start.count) ? r.start.count : r.start.plies.length,
        thickness_mm: numberOrNull(r.start.thickness_mm), mass_g: numberOrNull(r.start.mass_g) },
      chosen: { angles_degrees: r.chosen.angles_degrees, stack: isText(r.chosen.stack) ? r.chosen.stack : null,
        count: wholeNumber(r.chosen.count) ? r.chosen.count : r.chosen.angles_degrees.length, thickness_mm: numberOrNull(r.chosen.thickness_mm),
        mass_g: numberOrNull(r.chosen.mass_g) },
      lowest_strength_ratio: numberOrNull(r.lowest_strength_ratio), wall: isText(r.wall) ? r.wall : null, ply: wholeNumber(r.ply) ? r.ply : null,
      angle_degrees: numberOrNull(r.angle_degrees), mode: isText(r.mode) ? r.mode : null,
      meets_target: typeof r.meets_target === "boolean" ? r.meets_target : null,
      not_known: isObject(r.not_known) && (SINGULAR_KINDS as readonly unknown[]).includes(r.not_known.is)
        ? { is: r.not_known.is as PartNotKnown["is"], walls: Array.isArray(r.not_known.walls) ? r.not_known.walls.filter(isText) : [] } : null,
    });
  }
  const rounds = d.rounds.filter(isObject).map((round) => ({
    round: wholeNumber(round.round) ? round.round : 0,
    regions: (Array.isArray(round.regions) ? round.regions : []).filter((e): e is Record<string, unknown> => isObject(e) && isText(e.id)).map((e) => ({
      id: e.id as string, solved_plies: wholeNumber(e.solved_plies) ? e.solved_plies : 0, lowest_strength_ratio: numberOrNull(e.lowest_strength_ratio),
      on_resultants: numberOrNull(e.on_resultants), chosen_stack: isText(e.chosen_stack) ? e.chosen_stack : null,
      chosen_plies: wholeNumber(e.chosen_plies) ? e.chosen_plies : 0, chosen_meets_target: typeof e.chosen_meets_target === "boolean" ? e.chosen_meets_target : null,
      changed: e.changed === true,
    })),
  }));
  const short = (Array.isArray(d.short) ? d.short : []).filter((s): s is { where: string; says: string } => isObject(s) && isText(s.where) && isText(s.says));
  return {
    state: d.state, target_strength_ratio: d.target_strength_ratio, most_plies: wholeNumber(d.most_plies) ? d.most_plies : 0,
    criterion: isText(d.criterion) ? d.criterion : null, regions, short, rounds, settled: d.settled === true, stopped: isText(d.stopped) ? d.stopped : null,
    mass_g: { before: numberOrNull(d.mass_g.before), after: numberOrNull(d.mass_g.after), missing: d.mass_g.missing ?? null },
    setup: d.setup as unknown as PartSetup, setup_check: isText(d.setup_check) ? d.setup_check : null, part_result: part,
  };
}

/** A part's design as `/v1/part-designs` answers it, checked as a solve's job is; the design is read when it is done. */
export function readPartDesignJob(payload: unknown): PartDesignJob {
  return readPartJob(payload, "the part's design", readPartDesign);
}

const texts = (v: unknown): string[] => (Array.isArray(v) ? v.filter(isText) : []);
const numbersOr = (v: unknown): number[] | null => (numbers(v) ? v : null);

/** A repair cut from a pushed wall states a push, below zero. A repair cut before that was kept (ADR-0175 amendment 1) stated its size
 * alone, which the repair page would read as a pull. */
function keptPush(file: RepairDescription, pushed: boolean): RepairDescription {
  const applied: unknown = file.applied;
  return pushed && isObject(applied) && finite(applied.load) && applied.load > 0 ? { ...file, applied: { ...applied, load: -applied.load } } as RepairDescription : file;
}

/** A part's repair (`anisotropy.part-repair.v1`, slice 6) checked for the fields the page reads, or null when it cannot be read: whether
 * the adhesive stays elastic; the wall; the site found on it; the load at the repair with its sense and direction; the repair as cut; its
 * repair file (the engine's table, with its parent); the hand calculation with the engine's report; and the part solved as it is set up. */
export function readPartRepair(d: unknown): PartRepair | null {
  if (!isObject(d) || !isText(d.state) || !(typeof d.elastic === "boolean" || d.elastic === null) || !isObject(d.wall) || !isText(d.wall.id)
    || !isObject(d.site) || !vector3(d.site.at_mm) || !isObject(d.load) || !finite(d.load.running_N_per_mm) || !finite(d.load.direction_degrees)
    || !isObject(d.repair) || (d.repair.kind !== "flush" && d.repair.kind !== "external") || !finite(d.repair.width_mm) || !wholeNumber(d.repair.steps)
    || !finite(d.repair.step_length_mm) || !finite(d.repair.damage_diameter_mm) || !isObject(d.repair_file) || !isObject(d.repair_file.parent)
    || !isObject(d.hand) || !finite(d.hand.largest_shear_MPa) || !isObject(d.hand.report) || !isObject(d.hand.report.lap)) return null;
  const part = partResult(d.part_result);
  if (!part) return null;
  type Read = Record<string, unknown>;
  const site = d.site as Read & { at_mm: number[] }, load = d.load as Read & { running_N_per_mm: number; direction_degrees: number };
  const repair = d.repair as Read & { kind: "flush" | "external"; width_mm: number; steps: number; step_length_mm: number; damage_diameter_mm: number };
  const hand = d.hand as Read & { largest_shear_MPa: number };
  const line = isObject(site.edge) ? site.edge : null;
  const edge = line && (line.is === "edge" || line.is === "hole" || line.is === "joint")
    ? { is: line.is as "edge" | "hole" | "joint", edge: isText(line.edge) ? line.edge : null, meets: texts(line.meets), names: texts(line.names), at_mm: vector3(line.at_mm) ? line.at_mm : null }
    : null;
  return {
    state: d.state, says: isText(d.says) ? d.says : null, elastic: d.elastic,
    wall: { id: d.wall.id, name: isText(d.wall.name) ? d.wall.name : null, region: isText(d.wall.region) ? d.wall.region : null },
    site: { asked_mm: vector3(site.asked_mm) ? site.asked_mm : null, lowest_strength_ratio: site.lowest_strength_ratio === true,
      strength_ratio: numberOrNull(site.strength_ratio), at_mm: site.at_mm, off_by_mm: numberOrNull(site.off_by_mm), within_mm: numberOrNull(site.within_mm),
      edge_mm: numberOrNull(site.edge_mm), edge },
    load: { running_N_per_mm: load.running_N_per_mm, sense: load.sense === "compression" || (load.sense !== "tension" && load.running_N_per_mm < 0) ? "compression" : "tension",
      direction_degrees: load.direction_degrees, at_mm: vector3(load.at_mm) ? load.at_mm : null, across_N_per_mm: numberOrNull(load.across_N_per_mm),
      N_N_per_mm: vector3(load.N_N_per_mm) ? load.N_N_per_mm : null, M_N: vector3(load.M_N) ? load.M_N : null,
      points: wholeNumber(load.points) ? load.points : null, reach_mm: numberOrNull(load.reach_mm) },
    repair: { kind: repair.kind, cut_from: repair.cut_from === "side_b" ? "side_b" : "side_a", damage_diameter_mm: repair.damage_diameter_mm, steps: repair.steps,
      step_length_mm: repair.step_length_mm, plies_per_step: wholeNumber(repair.plies_per_step) ? repair.plies_per_step : 1, width_mm: repair.width_mm,
      wall_stack_degrees: numbersOr(repair.wall_stack_degrees) ?? [], stack_in_load_axes_degrees: numbersOr(repair.stack_in_load_axes_degrees) ?? [],
      patch_in_load_axes_degrees: numbersOr(repair.patch_in_load_axes_degrees) ?? [], cover_in_load_axes_degrees: numbersOr(repair.cover_in_load_axes_degrees) ?? [] },
    repair_file: keptPush(d.repair_file as RepairDescription, load.sense === "compression" || load.running_N_per_mm < 0),
    hand: { largest_shear_MPa: hand.largest_shear_MPa, at: isText(hand.at) ? hand.at : null, elastic_limit_load_N_per_mm: numberOrNull(hand.elastic_limit_load_N_per_mm),
      report: hand.report as unknown as PartRepair["hand"]["report"] },
    basis: isText(d.basis) ? d.basis : null, not_the_strength: isText(d.not_the_strength) ? d.not_the_strength : null,
    setup: isObject(d.setup) && Array.isArray(d.setup.regions) ? d.setup as unknown as PartSetup : null, setup_check: isText(d.setup_check) ? d.setup_check : null,
    part_result: part, seconds: numberOrNull(d.seconds),
  };
}

/** A part's repair as `/v1/part-repairs` answers it, checked as a solve's job is; the repair is read when it is done. */
export function readPartRepairJob(payload: unknown): PartRepairJob {
  return readPartJob(payload, "the part's repair", readPartRepair);
}

/** A damaged part as `/v1/part-damages` answers it (ADR-0237), checked as a solve's job is; its answer is read when it is done. */
export function readPartDamageJob(payload: unknown): PartDamageJob {
  return readPartJob(payload, "the damaged part", readDamagedPart);
}

/** A part read from its STEP file (ADR-0167): the map and its drawing, or the refusal's sentence. The file's name is not sent. */
export async function readPartFile(apiBase: string, file: Blob, signal?: AbortSignal): Promise<PartRead> {
  if (file.size > MAX_STEP_BYTES) throw new StudioError(`This file is larger than ${MAX_STEP_BYTES / 1e6} MB, the largest CAD file read.`);
  if (!file.size) throw new StudioError("This file is empty.");
  const body = JSON.stringify({ file_base64: base64Of(new Uint8Array(await file.arrayBuffer())) });
  return readPartRead(await call(`${base(apiBase)}/v1/part-maps`, { method: "POST", headers, body, signal }, "reading the file"));
}

// ------------------------------------------------------------------------------------------ a model kept as a project (ADR-0206 amendment 6)

export const MODEL_SCHEMA = "anisotropy.model.v1";
/** Where a thing of a model's setup came from, by its id, as the one tree shows it (`lib/one-tree.ts`). */
export type ModelSources = Record<string, { source: "said" | "file" | "agent" | "rule"; quote: string | null }>;
/** The one general model as the server keeps it: a part's map, the setup on it, where each thing of the setup came from, and the
 * receipt of the file the part was read from, which the server writes. */
export type KeptModel = { id: string; name: string; partMap: PartMap; setup: PartSetup; sources: ModelSources; file: { name: string; bytes: number } | null;
  /** the last solve that ended done, and the setup it was solved on: read again when the model is opened */
  solve: KeptSolve | null;
  /** the damage the part has, with the run that works it, followed again when the model is opened (ADR-0237 amendment 2), or null */
  damage: KeptDamage | null;
  /** every run that worked the damage, in order, for the list of changes (ADR-0237 amendment 3): which run, never its loads */
  runs: DamageRun[];
  /** the description the part is drawn from (`anisotropy.drawn-part.v1` or `.v2`), or null for a part known by its file alone */
  drawn: Record<string, unknown> | null;
  /** the library design the part is, with its named sizes as this part has them (ADR-0215), or null */
  design: ModelDesign | null };
/** A library design named on a model: its id and its named sizes. The sizes can be changed only while the model holds the
 * description that draws the part (`drawn`); a part matched by its file alone shows them as read. `may_change`: what the engineer
 * lets change of the sizes (ADR-0224 amendment 1), absent until they say. */
export type ModelDesign = { id: string; sizes: Record<string, number>; may_change?: SizeLimits };
export type KeptSolve = { job: string; setup: PartSetup };

const SOURCES = ["said", "file", "agent", "rule"];
/** A project read as a model, or null when it is another kind or its record does not read: the page then opens nothing. */
export function readKeptModel(record: ProjectRecord): KeptModel | null {
  const model = record.kind === "model" && isObject(record.content.model) ? record.content.model : null;
  if (!model || model.schema !== MODEL_SCHEMA || !isObject(model.part_map) || !Array.isArray(model.part_map.walls) || !isObject(model.setup)) return null;
  const setup = model.setup as Partial<PartSetup>;
  if (!Array.isArray(setup.regions) || !Array.isArray(setup.supports) || !Array.isArray(setup.loads)) return null;
  const sources: ModelSources = {};
  for (const [id, entry] of Object.entries(isObject(model.sources) ? model.sources : {})) {
    if (isObject(entry) && SOURCES.includes(String(entry.source))) sources[id] = { source: entry.source as ModelSources[string]["source"], quote: typeof entry.quote === "string" ? entry.quote : null };
  }
  const file = isObject(model.file) && typeof model.file.name === "string" && typeof model.file.bytes === "number"
    ? { name: model.file.name, bytes: model.file.bytes } : null; // the file's digest stays the server's
  const solved = isObject(model.solve) && typeof model.solve.job === "string" && isObject(model.solve.setup) ? { job: model.solve.job, setup: model.solve.setup as unknown as PartSetup } : null;
  return { id: record.id, name: record.name, partMap: model.part_map as unknown as PartMap, setup: model.setup as unknown as PartSetup, sources, file, solve: solved, damage: readKeptDamage(model.damage), runs: readRuns(model.damage_runs),
    drawn: isObject(model.drawn) ? model.drawn : null, design: readModelDesign(model.design) };
}

const SIZE_ENDINGS = ["_mm", "_count", "_degrees", "_percent"]; // _percent: a share of the chord (ADR-0215 amendment 4)
/** A model's design as kept, or null when there is none or it does not read: an id and sizes that are numbers under size names. */
export function readModelDesign(value: unknown): ModelDesign | null {
  if (!isObject(value) || typeof value.id !== "string" || !value.id || !isObject(value.sizes)) return null;
  const sizes: Record<string, number> = {};
  for (const [name, size] of Object.entries(value.sizes)) {
    if (typeof size !== "number" || !Number.isFinite(size) || !SIZE_ENDINGS.some((ending) => name.endsWith(ending))) return null;
    sizes[name] = size;
  }
  const limits = value.may_change === undefined ? null : readSizeLimits(value.may_change, sizes); // marks that do not read are not taken in part
  return limits ? { id: value.id, sizes, may_change: limits } : { id: value.id, sizes };
}

/** The model as the page holds it, kept under its id: created the first time, replaced after. The file's receipt stays the server's. */
export async function saveModel(apiBase: string, id: string, name: string, model: { partMap: PartMap; setup: PartSetup; sources: ModelSources; solve?: KeptSolve | null; damage?: KeptDamage | null; runs?: readonly DamageRun[]; drawn?: Record<string, unknown> | null; design?: ModelDesign | null }, signal?: AbortSignal): Promise<KeptModel | null> {
  const content = { model: { schema: MODEL_SCHEMA, part_map: model.partMap, setup: model.setup, sources: model.sources, drawn: model.drawn ?? null, design: model.design ?? null, solve: model.solve ?? null, damage: model.damage ?? null, damage_runs: keptRuns(model.runs ?? []) } };
  return readKeptModel(await putProject(apiBase, id, { kind: "model", name, content, form_version: null, units: null }, signal));
}

/** The STEP file the model's part was read from, kept with it; its owner alone reads it back. */
export async function keepModelFile(apiBase: string, id: string, file: File, signal?: AbortSignal): Promise<void> {
  const body = JSON.stringify({ file_base64: base64Of(new Uint8Array(await file.arrayBuffer())), name: file.name.slice(0, 200) || "part.step" });
  await call(`${base(apiBase)}${PROJECTS}/${encodeURIComponent(id)}/part-file`, { method: "PUT", headers, body, signal }, "keeping the file");
}

/** The kept file as the file it was: its bytes under the name it was kept by. */
export async function readModelFile(apiBase: string, id: string, signal?: AbortSignal): Promise<File> {
  const payload = await call(`${base(apiBase)}${PROJECTS}/${encodeURIComponent(id)}/part-file`, { method: "GET", headers, signal }, "the kept file");
  if (!isObject(payload) || typeof payload.file_base64 !== "string" || typeof payload.name !== "string") throw unreadable("the kept file");
  const bytes = Uint8Array.from(atob(payload.file_base64), (c) => c.charCodeAt(0));
  return new File([bytes], payload.name, { type: "application/step" });
}

/** The model and its kept file deleted; nothing of them is kept. */
export async function deleteModel(apiBase: string, id: string, signal?: AbortSignal): Promise<void> {
  const response = await send(`${base(apiBase)}${PROJECTS}/${encodeURIComponent(id)}`, { method: "DELETE", headers, signal });
  if (!response.ok) throw new StudioError("The project could not be deleted. Try again.", response.status);
}

// ------------------------------------------------------------------------------------------ a job closed as verified (ADR-0222)

/** A model project's case as its owner reads it: open until an engineer named to do so closes the job as verified, then closed, or
 * withdrawn once it is taken back. Only a closed job is remembered as a past job. `may_close` says whether this sign-in may close
 * it; `changed_since` whether the model has changed since it was closed. */
export type CaseRecord = { status: "open" | "closed" | "withdrawn"; may_close: boolean; ready: boolean; not_ready: string | null;
  closed_by: string | null; closed_at: string | null; withdrawn_by: string | null; withdrawn_at: string | null; withdrawn_why: string | null;
  changed_since: boolean | null; remembered: boolean;
  /** The solver faults fixed since the job's solve that pull it back out of memory (ADR-0222 amendment 4): each one's id and what was wrong. */
  pulled_back: { fault: string; what: string }[] };

export function readCase(payload: unknown): CaseRecord {
  if (!isObject(payload) || (payload.status !== "open" && payload.status !== "closed" && payload.status !== "withdrawn") || typeof payload.may_close !== "boolean") {
    throw unreadable("a job's sign-off");
  }
  return { status: payload.status, may_close: payload.may_close, ready: payload.ready === true, not_ready: text(payload.not_ready),
    closed_by: text(payload.closed_by), closed_at: text(payload.closed_at), withdrawn_by: text(payload.withdrawn_by), withdrawn_at: text(payload.withdrawn_at),
    withdrawn_why: text(payload.withdrawn_why), changed_since: typeof payload.changed_since === "boolean" ? payload.changed_since : null, remembered: payload.remembered === true,
    pulled_back: (Array.isArray(payload.pulled_back) ? payload.pulled_back : []).flatMap((f) => (isObject(f) && typeof f.fault === "string" && typeof f.what === "string" ? [{ fault: f.fault, what: f.what }] : [])) };
}

const caseOf = (apiBase: string, id: string) => `${base(apiBase)}${PROJECTS}/${encodeURIComponent(id)}/case`;

export async function getCase(apiBase: string, id: string, signal?: AbortSignal): Promise<CaseRecord> {
  return readCase(await call(caseOf(apiBase, id), { method: "GET", headers, signal }, "the job's sign-off"));
}

/** The job closed as verified on its last solve; a job that cannot be closed as it stands is refused with the reason in a sentence. */
export async function closeCase(apiBase: string, id: string, signal?: AbortSignal): Promise<CaseRecord> {
  return readCase(await call(`${caseOf(apiBase, id)}/close`, { method: "POST", headers, signal }, "closing the job"));
}

/** A closed job taken back, for the reason given: it is no longer remembered, and the reason stays on its record. */
export async function withdrawCase(apiBase: string, id: string, why: string, signal?: AbortSignal): Promise<CaseRecord> {
  return readCase(await call(`${caseOf(apiBase, id)}/withdraw`, { method: "POST", headers, body: JSON.stringify({ why }), signal }, "withdrawing the job"));
}

const PART_PLANS = "/v1/part-plans";
const partPlanOf = (apiBase: string, plan: string) => `${base(apiBase)}${PART_PLANS}/${encodeURIComponent(plan)}`;

/** The engineer's sentence planned on the part the page holds (ADR-0171): a part is not a kept project, so its map and setup go with it, and the
 * places clicked for it (ADR-0255). */
export async function askPartPlan(apiBase: string, ask: string, partMap: PartMap, setup: PartSetup, damaged: PartDamageAsk | null = null, signal?: AbortSignal,
  clicks: { picks: readonly unknown[]; since: number } | null = null): Promise<Plan> {
  return readPlanOutput(await call(`${base(apiBase)}${PART_PLANS}`, { method: "POST", headers, body: JSON.stringify({ ask, part_map: partMap, setup, ...(damaged ? { damaged } : {}), ...(clicks ?? {}) }), signal },
    "the plan"));
}

/** A part's plan as it stands, its steps' states with it. */
export async function readPartPlan(apiBase: string, plan: string, signal?: AbortSignal): Promise<Plan> {
  return readPlanOutput(await call(partPlanOf(apiBase, plan), { method: "GET", headers, signal }, "reading the plan"));
}

/** A part's plan approved with the map and the setup the page holds and the plan's `base`: the server makes the changes and checks the
 * setup they leave; the solve and the answers are the page's to carry. A 409 when the part or its setup changed since, or the plan was
 * approved already. */
export async function approvePartPlan(apiBase: string, plan: string, partMap: PartMap, setup: PartSetup, digest: string | null,
  signal?: AbortSignal): Promise<PartPlanApproval> {
  const payload = await call(`${partPlanOf(apiBase, plan)}/approve`, { method: "POST", headers, body: JSON.stringify({ part_map: partMap, setup, base: digest }), signal },
    "approving the plan");
  if (!isObject(payload) || !isObject(payload.setup) || !Array.isArray(payload.setup.regions)) throw unreadable("the plan's approval");
  const checked = isObject(payload.check) && isObject(payload.check.check) ? payload.check.check as PartCheck : null;
  return { plan: readPlanOutput(payload.plan), setup: payload.setup as unknown as PartSetup, check: checked };
}

/** A step the page carries on a part's plan reported: the solve with the part-solve job it was carried by, or an answer with its line. */
export async function reportPartPlanStep(apiBase: string, plan: string, n: number, state: StepState, note: string | null, job: string | null = null,
  signal?: AbortSignal): Promise<Plan | null> {
  const payload = await call(`${partPlanOf(apiBase, plan)}/steps/${n}`, { method: "POST", headers, body: JSON.stringify({ state, note, ...(job ? { job } : {}) }), signal },
    "reporting the plan's step");
  try { return readPlanOutput(payload); } catch { return null; }
}

/** A part's solve started (ADR-0170) with the file, its map and the setup the page holds; the job as it then stands. A setup that is not
 * ready is refused (422) with the check's sentence. */
export async function startPartSolve(apiBase: string, file: Blob, partMap: PartMap, setup: PartSetup, signal?: AbortSignal,
  meshStudy = false, sweep?: PartSweep): Promise<PartSolve> {
  const body = JSON.stringify({ file_base64: base64Of(new Uint8Array(await file.arrayBuffer())), part_map: partMap, setup,
    ...(meshStudy ? { mesh_study: true } : {}), ...(sweep ? { sweep } : {}) });
  const response = await send(`${base(apiBase)}/v1/part-solves`, { method: "POST", headers, body, signal });
  const text = await response.text();
  if (response.status === 422) {
    let detail: unknown = null;
    try { detail = (JSON.parse(text) as { detail?: unknown }).detail; } catch { /* read below as any refusal */ }
    if (isObject(detail) && isText(detail.problem)) throw new StudioError(customerText(detail.problem) ?? "The setup is not ready to solve.", 422);
  }
  return readPartSolve(answered(response, text, "starting the solve"));
}

/** A part's layup designed (ADR-0173) on the file, its map and the setup the approval left, as the plan's design step asks (`design`,
 * sent as the server wrote it); the job as it then stands. A design that cannot start is refused (422) with the check's or the design's
 * sentence. */
export async function startPartDesign(apiBase: string, file: Blob, partMap: PartMap, setup: PartSetup, design: PartDesignAsk,
  signal?: AbortSignal): Promise<PartDesignJob> {
  const body = JSON.stringify({ file_base64: base64Of(new Uint8Array(await file.arrayBuffer())), part_map: partMap, setup, design });
  const response = await send(`${base(apiBase)}/v1/part-designs`, { method: "POST", headers, body, signal });
  const text = await response.text();
  if (response.status === 422) {
    let detail: unknown = null;
    try { detail = (JSON.parse(text) as { detail?: unknown }).detail; } catch { /* read below as any refusal */ }
    const said = isObject(detail) ? [detail.problem, detail.reason].find(isText) : undefined;
    if (said !== undefined) throw new StudioError(customerText(said) ?? "The layup cannot be designed on this setup.", 422);
  }
  return readPartDesignJob(answered(response, text, "starting the design"));
}

/** A part's design as it stands now. */
export async function readPartDesignState(apiBase: string, job: string, signal?: AbortSignal): Promise<PartDesignJob> {
  return readPartDesignJob(await call(`${base(apiBase)}/v1/part-designs/${encodeURIComponent(job)}`, { method: "GET", headers, signal }, "reading the design",
    "This design is no longer kept. Start it again."));
}

/** A part's repair (slice 6, ADR-0172 amendment 3) on the file, its map and the setup the approval left, as the plan's repair step asks
 * (`repair`, sent as the server wrote it): the part solved, the load found at the repair, the repair worked by hand; the job as it then
 * stands. A setup not ready, or a repair the fea package's reader refuses, is refused (422) with its sentence. */
export async function startPartRepair(apiBase: string, file: Blob, partMap: PartMap, setup: PartSetup, repair: PartRepairAsk,
  signal?: AbortSignal): Promise<PartRepairJob> {
  const body = JSON.stringify({ file_base64: base64Of(new Uint8Array(await file.arrayBuffer())), part_map: partMap, setup, repair });
  const response = await send(`${base(apiBase)}/v1/part-repairs`, { method: "POST", headers, body, signal });
  const text = await response.text();
  if (response.status === 422) {
    let detail: unknown = null;
    try { detail = (JSON.parse(text) as { detail?: unknown }).detail; } catch { /* read below as any refusal */ }
    const said = isObject(detail) ? [detail.problem, detail.reason].find(isText) : isText(detail) ? detail : undefined;
    if (said !== undefined) throw new StudioError(customerText(said) ?? "The repair cannot be worked on this setup.", 422);
  }
  return readPartRepairJob(answered(response, text, "starting the repair"));
}

/** A part's repair as it stands now. */
export async function readPartRepairState(apiBase: string, job: string, signal?: AbortSignal): Promise<PartRepairJob> {
  return readPartRepairJob(await call(`${base(apiBase)}/v1/part-repairs/${encodeURIComponent(job)}`, { method: "GET", headers, signal }, "reading the repair",
    "This repair is no longer kept. Start it again."));
}

/** A damaged part started (ADR-0237) on the file, its map and the setup the approval left, as the plan's damage step asks (sent as the
 * server wrote it): the part solved as it was, with the damage and, where it is asked for, with a step patch; the job as it then
 * stands. A setup not ready, or a damage or a patch the fea package's reader refuses, is refused (422) with its sentence. */
export async function startPartDamage(apiBase: string, file: Blob, partMap: PartMap, setup: PartSetup, asked: PartDamageAsk, signal?: AbortSignal): Promise<PartDamageJob> {
  const body = JSON.stringify({ file_base64: base64Of(new Uint8Array(await file.arrayBuffer())), part_map: partMap, setup, ...asked });
  const response = await send(`${base(apiBase)}/v1/part-damages`, { method: "POST", headers, body, signal });
  const text = await response.text();
  if (response.status === 422) {
    let detail: unknown = null;
    try { detail = (JSON.parse(text) as { detail?: unknown }).detail; } catch { /* read below as any refusal */ }
    const said = isObject(detail) ? [detail.problem, detail.reason].find(isText) : isText(detail) ? detail : undefined;
    if (said !== undefined) throw new StudioError(customerText(said) ?? "The damage cannot be worked on this setup.", 422);
  }
  return readPartDamageJob(answered(response, text, "starting the damaged part"));
}

/** A damaged part as it stands now. */
export async function readPartDamageState(apiBase: string, job: string, signal?: AbortSignal): Promise<PartDamageJob> {
  return readPartDamageJob(await call(`${base(apiBase)}/v1/part-damages/${encodeURIComponent(job)}`, { method: "GET", headers, signal }, "reading the damaged part",
    "This run is no longer kept. Start it again."));
}

/** One state of a done damaged part by element and node, at the load the damaged part carries, as a solve's own field is. */
export async function partDamageField(apiBase: string, job: string, state: DamagedStateName, signal?: AbortSignal): Promise<unknown> {
  return call(`${base(apiBase)}/v1/part-damages/${encodeURIComponent(job)}/field?state=${state}`, { method: "GET", headers, signal }, "the values by element",
    "This run kept no values by element. Solve it again to see them.");
}

/** A done damaged part's file for the engineer's own program (ADR-0237 amendment 5): the patch as a STEP file, one solid a ply, or a
 * state's mesh, plies, adhesive, supports and loads as an Abaqus or an Ansys input file. Saved under the part's own name when the page
 * has it. */
export async function partDamageFile(apiBase: string, job: string, file: { program: "step" } | { program: ModelProgram; state: DamagedStateName }, partName?: string | null, signal?: AbortSignal): Promise<{ name: string; text: string }> {
  const state = "state" in file ? file.state : null;
  const response = await send(`${base(apiBase)}/v1/part-damages/${encodeURIComponent(job)}/model?program=${file.program}${state ? `&state=${state}` : ""}`, { method: "GET", headers, signal });
  const text = await response.text();
  if (!response.ok) answered(response, text, "the file", "This run kept no such file. Work the damage again to get one.");
  if (!text) throw unreadable("the file: empty");
  return { name: `${fileStem(partName)}-${state ?? "patch"}${file.program === "step" ? ".step" : MODEL_FILE_ENDINGS[file.program]}`, text };
}

/** A part file's own name without its ending, plain enough to begin another file's name. */
function fileStem(partName?: string | null): string {
  return (partName ?? "").replace(/\.(step|stp)$/i, "").replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^[-.]+|[-.]+$/g, "") || "part";
}

/** A done part solve's model as a file for the engineer's own program (ADR-0180): the Abaqus or the Ansys input file of the mesh, plies,
 * supports and loads the solve took, as its job wrote them beside the part-result. Saved under the part's own name when the page has it. */
export async function partModelFile(apiBase: string, job: string, program: ModelProgram, partName?: string | null, signal?: AbortSignal): Promise<{ name: string; text: string }> {
  const response = await send(`${base(apiBase)}/v1/part-solves/${encodeURIComponent(job)}/model?program=${program}`, { method: "GET", headers, signal });
  const text = await response.text();
  if (!response.ok) answered(response, text, "the model file", "This solve kept no model file. Solve the part again to get one.");
  if (!text) throw unreadable("the model file: empty");
  return { name: `${fileStem(partName)}${MODEL_FILE_ENDINGS[program]}`, text };
}

/** A done part solve's result field (ADR-0223): each element's strength used, each node's displacement and mode 1's shape on the mesh the
 * answer came from, as its job wrote them beside the part-result; `readField` (`lib/part-field.ts`) reads it for the 3D view. `sample`,
 * for a study of a size, is that sample's field, counted from 1 in the study's order (ADR-0224). */
export async function partSolveField(apiBase: string, job: string, signal?: AbortSignal, sample?: number): Promise<unknown> {
  const which = sample === undefined ? "" : `?sample=${encodeURIComponent(String(sample))}`;
  return call(`${base(apiBase)}/v1/part-solves/${encodeURIComponent(job)}/field${which}`, { method: "GET", headers, signal }, "the values by element",
    "This solve kept no values by element. Solve the part again to see them.");
}

/** A part's model as the plate the plate engine takes (`POST /v1/part-plates`, ADR-0206 amendment 13): the plate's values for the same
 * problem, or the reasons it is no plate, the setup's problems when it is not ready, or why it could not be read. */
export type PartPlate = { state: "plate" | "no plate" | "incomplete" | "refused"; values: StudioValues | null; reasons: string[]; left_out: string[]; problems: string[] };

export function readPartPlate(payload: unknown): PartPlate {
  const what = "reading the part as a plate";
  if (!isObject(payload) || !isText(payload.state) || !["plate", "no plate", "incomplete", "refused"].includes(payload.state)) throw unreadable(what);
  const texts = (value: unknown): string[] => (Array.isArray(value) ? value.filter(isText) : []);
  const state = payload.state as PartPlate["state"];
  if (state === "plate" && !isObject(payload.values)) throw unreadable(what);
  const check = isObject(payload.check) && Array.isArray(payload.check.problems) ? payload.check.problems : [];
  const problems = state === "refused" ? texts([payload.problem]) : check.map((p) => (isObject(p) ? p.says : null)).filter(isText);
  return { state, values: state === "plate" ? (payload.values as StudioValues) : null, reasons: texts(payload.reasons), left_out: texts(payload.left_out), problems };
}

export async function partAsPlate(apiBase: string, partMap: PartMap, setup: PartSetup, signal?: AbortSignal): Promise<PartPlate> {
  const body = JSON.stringify({ part_map: partMap, setup });
  return readPartPlate(await call(`${base(apiBase)}/v1/part-plates`, { method: "POST", headers, body, signal }, "reading the part as a plate"));
}

/** A part's model as the bonded joint the hand calculation takes (`POST /v1/part-joints`, ADR-0206 amendment 18): the joint's table for
 * the same problem, the reasons the model is no joint worked by hand, or the setup's problems. `left_out` names what the table does not hold. */
export type PartJoint = { state: "joint" | "no joint" | "incomplete" | "refused"; values: JointTable | null; reasons: string[]; left_out: string[]; problems: string[] };

export function readPartJoint(payload: unknown): PartJoint {
  const what = "reading the part as a joint";
  if (!isObject(payload) || !isText(payload.state) || !["joint", "no joint", "incomplete", "refused"].includes(payload.state)) throw unreadable(what);
  const texts = (value: unknown): string[] => (Array.isArray(value) ? value.filter(isText) : []);
  const state = payload.state as PartJoint["state"];
  if (state === "joint" && !isObject(payload.values)) throw unreadable(what);
  const check = isObject(payload.check) && Array.isArray(payload.check.problems) ? payload.check.problems : [];
  const problems = state === "refused" ? texts([payload.problem]) : check.map((p) => (isObject(p) ? p.says : null)).filter(isText);
  return { state, values: state === "joint" ? (payload.values as JointTable) : null, reasons: texts(payload.reasons), left_out: texts(payload.left_out), problems };
}

export async function partAsJoint(apiBase: string, partMap: PartMap, setup: PartSetup, signal?: AbortSignal): Promise<PartJoint> {
  const body = JSON.stringify({ part_map: partMap, setup });
  return readPartJoint(await call(`${base(apiBase)}/v1/part-joints`, { method: "POST", headers, body, signal }, "reading the part as a joint"));
}

// ------------------------------------------------------------------------------------------ a part held against the design library (ADR-0215)

/** One named size of a matched design as the part has it; `measured` says the file's shape gave the value. */
export type PartMatchSize = { name: string; role: string; value: number; unit: string; measured: boolean };
/** The library design a read part is: its id, name and kind, its named sizes as the part has them, and the description that draws it.
 * `source` is `file` for a part no design is, rebuilt from its own file as named sizes (ADR-0226), with `notes` (what the rebuild
 * leaves to the setup: a solid file's thickness). */
/** How a part's own file lies in its description's axes (ADR-0226 amendment 1): a place there is `rotation` times the file's plus `shift_mm`. */
export type PartMotion = { rotation: number[][]; shift_mm: number[] };

export type PartMatch = {
  design: string; name: string; kind: string; sizes: PartMatchSize[]; drawn: Record<string, unknown>; source?: "library" | "file"; notes?: string[];
  motion?: PartMotion | null;
};

const three = (row: unknown): row is number[] => Array.isArray(row) && row.length === 3 && row.every((v) => typeof v === "number" && Number.isFinite(v));

/** A motion as the API answers it, or null when it is not a 3 x 3 rotation and a shift. */
export function readPartMotion(found: unknown): PartMotion | null {
  if (!isObject(found) || !Array.isArray(found.rotation) || found.rotation.length !== 3 || !found.rotation.every(three) || !three(found.shift_mm)) return null;
  return { rotation: found.rotation.map((row) => [...row]), shift_mm: [...found.shift_mm] };
}

/** `/v1/part-matches` read: the match (a design of the library, or the part rebuilt from its own file), or null when the part is
 * neither or the answer does not read. */
export function readPartMatch(payload: unknown): PartMatch | null {
  if (!isObject(payload) || payload.state !== "matched" || !isObject(payload.match)) return null;
  const m = payload.match;
  if (typeof m.design !== "string" || typeof m.name !== "string" || typeof m.kind !== "string" || !Array.isArray(m.sizes) || !isObject(m.drawn)) return null;
  const sizes: PartMatchSize[] = [];
  for (const size of m.sizes) {
    if (!isObject(size) || typeof size.name !== "string" || typeof size.role !== "string" || typeof size.value !== "number" || !Number.isFinite(size.value)
      || typeof size.unit !== "string" || typeof size.measured !== "boolean") return null;
    sizes.push({ name: size.name, role: size.role, value: size.value, unit: size.unit, measured: size.measured });
  }
  const notes = Array.isArray(m.notes) ? m.notes.filter((n): n is string => typeof n === "string") : [];
  return { design: m.design, name: m.name, kind: m.kind, sizes, drawn: m.drawn, source: m.source === "file" ? "file" : "library", notes,
    motion: readPartMotion(m.motion) };
}

/** The library design a read part is, with its named sizes, or null: no model is asked, the part's map is held against the library. */
export async function matchPart(apiBase: string, partMap: PartMap, signal?: AbortSignal): Promise<PartMatch | null> {
  const body = JSON.stringify({ part_map: partMap });
  return readPartMatch(await call(`${base(apiBase)}/v1/part-matches`, { method: "POST", headers, body, signal }, "holding the part against the library"));
}

/** The name the engineer's words call a design of the library by ("wing rib"), as the library's find answers it for its closest
 * design; null when the words name none, or the find cannot be asked. No model is asked. */
export async function designNamed(apiBase: string, words: string, signal?: AbortSignal): Promise<string | null> {
  try {
    const payload = await call(`${base(apiBase)}/v1/designs/find`, { method: "POST", headers, body: JSON.stringify({ words: words.slice(0, 4000), limit: 1 }), signal }, "reading the library design");
    const first = isObject(payload) && Array.isArray(payload.designs) ? payload.designs[0] : null;
    return isObject(first) && typeof first.named === "string" && first.named.trim() ? first.named : null;
  } catch {
    return null;
  }
}

/** A library design's name and what each of its named sizes is, for a kept model that names it; null when it is no longer there. */
export async function readDesignNames(apiBase: string, id: string, signal?: AbortSignal): Promise<{ name: string; sizes: { name: string; role: string; unit: string }[] } | null> {
  const payload = await call(`${base(apiBase)}/v1/designs/${encodeURIComponent(id)}`, { method: "GET", headers, signal }, "reading the library design");
  if (!isObject(payload) || typeof payload.name !== "string" || !Array.isArray(payload.sizes)) return null;
  const sizes = payload.sizes.filter((s): s is { name: string; role: string; unit: string } => isObject(s) && typeof s.name === "string" && typeof s.role === "string" && typeof s.unit === "string")
    .map((s) => ({ name: s.name, role: s.role, unit: s.unit }));
  return { name: payload.name, sizes };
}

/** A part's solve as it stands now. */
export async function readPartSolveJob(apiBase: string, job: string, signal?: AbortSignal): Promise<PartSolve> {
  return readPartSolve(await call(`${base(apiBase)}/v1/part-solves/${encodeURIComponent(job)}`, { method: "GET", headers, signal }, "reading the solve",
    "This solve is no longer kept. Start it again."));
}
