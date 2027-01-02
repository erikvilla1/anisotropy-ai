"""A synchronous local API. It adapts HTTP to the engine and to our coupon tool; it contains no laminate math."""

import base64
import dataclasses
import datetime as dt
import hashlib
import json
import math
import re
import subprocess
import tempfile
import time
import tomllib
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any, Literal, NamedTuple, TypeVar
from urllib.parse import unquote

import numpy as np
from anyio.to_thread import current_default_thread_limiter
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from anisotropy_engine.cases import compare, engine_results, first_ply_failures, solve_case, validate_case_inputs
from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_engine.joint_cases import joint_cases
from anisotropy_engine.joint_compare import compare_joint
from anisotropy_engine.laminate import Ply, abd_matrices
from anisotropy_engine.library import library_material, list_datasets
from anisotropy_engine.repair import RepairChange, RepairSweep, bond_needs, from_library, pick_check, ply_needs, preview_change as preview_repair_change, repair_from_dict, repair_report, repair_standing, repair_unstated, repair_views, solve_needs, sweep_repair
from anisotropy_engine.safety_factor import factored, safety_factor
from anisotropy_engine.response import midplane_response, prescribed_curvature_response
from anisotropy_engine.summary import first_ply_failure_summary, laminate_summary
from anisotropy_engine.wing.analysis import analyze_wing
from anisotropy_engine.wing.changes import preview_change
from anisotropy_engine.repair.suggestion import suggest as suggest_repair
from anisotropy_engine.search import BEAM, KEEP, ROUNDS, TRIES
from anisotropy_engine.wing.design_search import search_wing
from anisotropy_engine.wing.suggestion import suggest as suggest_wing
from anisotropy_engine.repair.design_search import search_repair
from anisotropy_engine.shape_standing import drawn_standing, map_standing
from anisotropy_engine.wing.shape_changes import change_wing_shape, wing_digest, wing_shape_map
from anisotropy_engine.wing.wing_file import core_withheld, panels_withheld, wing_from_dict, wing_report, wing_views

from .abaqus_coupon import NotABuildScript, coupon_data
from .access import CONNECTOR_PAIR, CONNECTOR_RUNS, CONNECTOR_UPLOADS, AccessMiddleware, is_batch_person
from .access import verifier as access_verifier
from .assistant import CHECKED_MODELS, PROPOSAL_SCHEMA, Assistant, ClaudeAssistant, LimitedAssistant, TemplateAssistant, assistant_for, model_view_of_facts
from .kept_loads import SAYS as KEPT_LOAD_SAYS
from .kept_loads import unwarned, with_the_warning, with_todays_figure
from .laminate_checks import laminate_checks, layup_checks, rule_situations
from .laminate_problems import case_of, facts_of, sentences_of, unit_labels
from .plate_proposals import PLATE_SYSTEM, KeptPlate, plate_guard, plate_schema, plate_size, plate_view
from .proposals import model_view_of_form, source_guard
from .general_answers import general_guard, general_schema, general_view
from .result_answers import SECTIONS_SHOWN, answer_guard, answer_schema, answer_view
from .result_questions import model_view, question_guard, question_schema
from .meaning import model as meaning_model
from .missed import topic_of
from .theory import find as find_theory, find_for_chat, find_on_shelf, find_worked_repairs, worked_repair_cited, part_sections, repair_sections, scarf_sections, wing_sections
from .live import LiveBusy, LiveRefused, LiveSolver, LiveTimedOut, StepRead
from .model_costs import ModelCall
from .processes import run_tool
from .coupon_jobs import (CHECK_TIMEOUT_S, DESK_WORKERS, EVERY_TEST, FEA, FILE_ALIASES, LOCAL_FEA, NEUTRAL_DECKS, OWNERS_FEA, CheckTimedOut, CouponJobs, Job, JobBusy, JobLimited, JobNotDone, JobRefused, NoDocument, NotOffered, RecordingFailed,
                          SolverBusy, UnknownCoupon, PART_DAMAGE, PART_DESIGN, PART_EARLY_KEY, PART_REPAIR, PART_SOLVE, REPAIR_PLIES, WING, is_part_damage, is_part_design, is_part_job, is_part_repair, is_part_solve, is_repair_plies, is_wing, neutral_deck, part_design_command, part_damage_command, part_job_command, part_repair_command, joint_check_command, slice_scale_command, repair_bond_command, repair_model_command, repair_plies_command, repair_shape_command, runner_command, studio_command, wing_check_command,
                          wing_shape_command)
from .records import (ACTORS, EVERYONE, STATUSES, ConversationMoved, ConversationTaken, SolveHeld, KindChanged, ProjectTaken, QARecordError, add_version, apply_setup, check_ready, list_versions, mark_version_run, claim_pairing_code, connect, count_uploads, delete_upload, fetch_pairing_code,
                      batch_model_spent, checks_model_spent, kept_response, fetch_qa_checks, model_calls_since, qa_counts, qa_rows, qa_verdict, PlanTaken, STALE_JOINT, STALE_PART, STALE_PLAN, STALE_REPAIR, STALE_SCARF, add_plan, approve_bolted_plan, approve_joint_plan, approve_part_plan, approve_plan, approve_repair_plan, approve_scarf_plan, edit_plan, fetch_bolted_plan, fetch_joint_plan, fetch_part_plan, fetch_plan, fetch_repair_plan, fetch_scarf_plan, fetch_version, owns_plan, plans_since, settle_plan_runs, update_plan, add_request, edit_request, fetch_any_plan, fetch_request, trace_calls, add_report, fetch_report, list_reports,
                      fetch_project, fetch_run, fetch_upload, git_commit, insert_pairing_code, insert_upload, insert_upload_token, latest_done_job, list_projects, list_runs, list_upload_tokens, list_uploads,
                      live_upload_tokens, name_pairing_token, owns_project, project_jobs, record_model_calls, record_run, revoke_upload_token, stop_orphans, update_project, update_upload,
                      delete_conversation, fetch_conversation, list_conversations, owns_conversation, save_conversation, upsert_project, use_upload_token)
from .settings import all_tests, allowed_origins, docs_urls, environment, load_settings
from .storage import (UPLOAD_DOCUMENT, FolderStore, R2Store, content_type, download_name, restore, restore_owners, sync, upload_document_key, upload_key,
                      upload_prefix)
from .uploads import (CONNECTOR_NOTE, LOCAL_UPLOADS, MAX_BUNDLE_BYTES, MAX_TOKENS, MAX_UPLOADS, NotCompared, ToolFailed, UploadRefused, Uploads, bearer, connector_release,
                      new_pairing_code, new_token, ours_of,
                      token_digest)
from .uploads import tool_command as upload_command
from .vitals import LoopWatch, vitals
from .schemas import (
    DesignSearch,
    SetupSearchJob,
    SetupSearchReceipt,
    AbaqusExchange, AnalysisRequest, AnalysisResponse, AssistantInfo, CaseRequest, CouponTests, CaseResponse, ComparisonOutput, CouponCheckRequest, CouponCheckResponse, CouponJobOutput,
    CouponModelReceipt, ImportedModelReceipt, ImportedModelResponse, ImportedShapeReceipt, ImportedShapeRequest, ImportedShapeResponse, PartDrawingReceipt, PartDrawingRequest, PartDrawingResponse, PartMapReceipt, PartMapRequest, PartMapResponse, PartMatchRequest, PartRedrawRequest, PartMatchResponse, PartJointResponse, PartPlateResponse, PartReadingRequest, PartReadingResponse, PartSetupReceipt, PartSetupRequest, PartSetupResponse, PartDesignOutput, PartDesignReceipt, PartDesignRequest, PartDamageOutput, PartDamageReceipt, PartDamageRequest, PartRepairOutput, PartRepairReceipt, PartRepairRequest, PartSolveOutput, PartSolveReceipt, PartSolveRequest, PartJobRequest, LiveSolveResponse, ModelProgram, ModelUnits, TowTestRequest, TowTestResponse, WingAnswer, WingChangePreview, WingChangeRequest, WingSuggestion, RepairSuggestion, WingCheckOutput, WingCheckRequest, WingShapeChangesOutput, WingShapeChangesRequest,
    WingRequest, WingShapeAnswer, JointAnswer, JointCasesAnswer, JointCasesRequest, JointCheckAnswer, JointCheckRequest, JointCompareAnswer, JointCompareRequest, JointRequest, RepairAnswer, RepairBondAnswer, RepairChangePreview, RepairChangeRequest, RepairPliesOutput, RepairPliesRequest, RepairRequest, RepairShapeAnswer, RepairSolveAnswer, RepairScaleRequest, RepairSolveRequest,
    RepairSafetyAnswer, RepairSafetyRequest, RepairSweepAnswer, RepairSweepRequest,
    CouponJobRequest, CouponSummary, CouponValuesOutput, ExplainReceipt, ExplainRequest, ExplainResponse, FirstPlyFailureOutput, LaminateAnswer,
    LaminateProblem,
    LaminateSummaryOutput, LibraryMaterialInput, MaterialProvenance, Paired, PairingCode, PairInput, PrescribedCurvatureRequest, PrescribedCurvatureResponse, ProjectInput, ProjectOutput,
    PlaceAnswer, PlaceRequest, PlaceResponse, QACheckOutput, QARecordOutput,
    ConversationInput, ConversationKind, ConversationListed, ConversationOutput,
    GeneralAnswerResponse, GeneralQuestionRequest, LibrarySource, ProjectRename, ProposalRequest, ProposalResponse, ResultAnswerReceipt, ResultAnswerRequest, ResultAnswerResponse, ResultQuestionRequest, ResultQuestionResponse, TheorySection, TheorySectionsRequest, TheorySectionsResponse, TheorySource, RunOutput, RunSummary, UploadDocument, UploadOutput, UploadTokenCreated, UploadTokenInput, UploadTokenOutput,
    VerificationResponse, ModelVersionInput, ModelVersionOutput, ProjectChangesRequest, ProjectShapeChangesRequest, SetupChange, SetupChangesOutput, SetupChangesRequest, SetupReadRequest, ShapeChange,
    ShapeChangesOutput, ShapeChangesRequest, ShapeReceipt, SuggestionOutput, SuggestionReceipt, SuggestionRequest, VersionRun,
    DRAWN_PART_LIMIT_BYTES, PART_SETUP_LIMIT_BYTES, PART_SOLVE_BODY_LIMIT, STEP_BODY_LIMIT, STEP_LIMIT_BYTES,
    ApproveOutput, ApproveRequest, PlanOutput, PlanRequest, PlanRun, RepairApproveOutput, RepairApproveRequest, RepairPlanRequest, StepReport,
    BoltedApproveOutput, BoltedApproveRequest, BoltedPlanRequest, ScarfApproveOutput, ScarfApproveRequest, ScarfPlanRequest, UnreadPart, JointApproveOutput, JointApproveRequest, JointPlanRequest,
    PartApproveOutput, PartApproveReceipt, PartApproveRequest, PartCheckOutput, PartPlanReceipt, PartPlanRequest, PartStepReport, picks_sent,
    AdvanceReceipt, AgentRequestIn, AgentRequestOutput, StageChangeIn, StageOutput,
    MAX_REPORT_ASK, ReportOutput, ReportReceipt, ReportRequest, ReportRow, ReportSection, ReportSummary, ReportTheory,
)
from .records import delete_project, fetch_projectless_request, questions_answered, stage_question
from . import planner, planner_kinds, ply_strengths, run_rows, setup_search, setup_tools, shape_tools, suggestions, wing_shape_tools
from .schemas import LibraryChoice, ModelFileInput, PartRequestIn, ModelFileOutput, JointAdvanceIn, JointStageChangeIn, PartAdvanceIn, PartStageChangeIn, PartStageDrawIn, PartStageRoundIn, RepairAdvanceIn, RepairStageChangeIn
from . import account, bolted_planner, draft, joint_planner, orchestrator, part_clicks, part_damage_plan, part_planner, part_start, part_tools, repair_shape_tools, scarf_confirm, scarf_planner, size_study, specialists, tool_list
from . import reading_core, reading_setup, repair_card, repair_reader, statement_reader
from .records import fetch_reading, fetch_repair_reading
from .schemas import ReadingChoices, ReadingConfirmed, ReadingOutput, ReadingRequest, RepairReadingConfirmed
from . import report as report_agent
from . import verification as verification_agent
from .schemas import PartVerificationOutput, PartVerificationReceipt, PartVerificationRequest, PartVerificationRoundOutput, PartVerificationRoundRequest
from . import report_document
from .schemas import RepairShapeChangesOutput, RepairShapeChangesRequest
from . import airfoil_library, case_records, design_find, design_library, older_runs, past_jobs, rebuilt_part, solver_faults
from .schemas import PastJobFound, PastJobsFindRequest, PastJobsFindResponse
from .records import DesignTaken
from .schemas import CaseOutput, CaseWithdrawal
from .schemas import PART_STUDY_SAMPLES
from .schemas import DesignFindRecorded, DesignFindRequest, DesignFindResponse, LibraryDesign, LibraryDesignListed, LibraryFound

RUN_ID_HEADER = "X-Anisotropy-Run-Id"
# What a request's calls to the model cost, on the answer to a request with no signed-in email only: the site check's service token (ADR-0138)
MODEL_COST_HEADER = "X-Anisotropy-Model-Cost"
# "off" on a request: no model is asked for it, whatever its route, so a check of the site that may spend nothing spends nothing on a route
# made after it too (ADR-0138 amendment 7). Anyone may ask for less; nothing a request says can turn a model on.
MODEL_CALLS_HEADER = "X-Anisotropy-Model-Calls"
# What our own checks may still spend on the model this month, in dollars, on /v1/workspace/assistant to a request with no email
MODEL_LEFT_HEADER = "X-Anisotropy-Model-Left"
# Whose credential a request of our own testing asks the model with, on /v1/workspace/assistant to such a request (ADR-0138 amendment 8):
# "testing", the testing key, with a limit of its own; "site", the one the customers' questions use
MODEL_KEY_HEADER = "X-Anisotropy-Model-Key"
TESTING_ACTOR = "test"  # who asks, on a page opened for an exam (`?testing=on`, lib/studio-api.ts) and in every request of the site check
UNPRICED_CALL_USD = Decimal("0.04")  # a call with no price on record, counted on the high side (as scripts/site-check/budget.ts does)
# "off" on the 503 of an API that keeps no records, so the page tells "this server keeps no projects" from an outage (ADR-0091 amendment 2)
RECORDS_HEADER = "X-Anisotropy-Records"
# With the job queue (ADR-0056 amendment 3), a queued job's answer carries its id here; the Worker sends the id to the queue and
# drops the header, so a browser never sees it.
ENQUEUE_HEADER = "X-Anisotropy-Enqueue"
COUPON_JOBS = "/v1/coupon-jobs"
MODEL_PROGRAM_NAMES = {"abaqus": "Abaqus", "ansys": "Ansys"}  # as a refusal names them (ADR-0129)
MODEL_FILE_HEADER = "X-Anisotropy-Model-File"  # the written file's name, which a page on another origin reads without parsing Content-Disposition
MODEL_PARTS_HEADER = "X-Anisotropy-Model-Parts"  # a STEP file's part table as JSON in ASCII (ADR-0146): the file itself holds no plies
MODEL_PARTS_LIMIT = 4096  # the most bytes of a part table a header carries: an ordinary table is under 1000, and a fetch refuses headers near 16 kB
MODEL_NOT_WRITTEN = "The model file could not be written here"  # a 503 of the model's address, whatever stopped the tool
STEP_MEDIA_TYPE = "model/step"
SHAPE_BUILDER_ABSENT = "The shape builder is not installed here"  # as the wing's and the repair's shape routes say it
WAKE = "/v1/wake"  # the page says an analysis may be started soon (ADR-0056 amendment 11)
WAKE_HEADER = "X-Anisotropy-Wake"  # what the Worker reads on the answer to start a solver (worker/routing.ts)
SOLVER_STATE = "/v1/solver/state"  # whether a solver container runs a job: the wake-up's question (ADR-0056 amendment 11)
SOLVER_JOBS = "/v1/solver/jobs"  # a solver container's own routes, which only its Durable Object reaches (worker/index.ts)
PROJECTS = "/v1/projects"
CONVERSATIONS = "/v1/conversations"
IMPORTED_MODELS = "/v1/imported-models"  # a model brought in as an Abaqus deck, answered and not kept (ADR-0105)
MODEL_NAME_HEADER = "X-Anisotropy-Model-Name"  # the file's name, percent-encoded: a header, so it stays out of the address
MAX_MODEL_BYTES = 20_000_000  # the deck as sent; the fea package's own limit (`imported.MAX_BYTES`)
IMPORTED_SHAPES = "/v1/imported-shapes"  # a flat panel brought in as a STEP file for a plate's sizes, answered and not kept (ADR-0147)
PART_MAPS = "/v1/part-maps"  # any part brought in as a STEP file, read into a part map, answered and not kept (ADR-0167); no chat reaches it yet
PART_SETUPS = "/v1/part-setups"  # a part's setup checked against its part map, answered and not kept (ADR-0168); no chat reaches it yet
DESIGNS = "/v1/designs"  # the design library (ADR-0214): ours to every signed-in person, a customer's to its owner alone
PAST_JOBS = "/v1/past-jobs"  # the requester's own closed jobs, found by likeness (ADR-0222 amendment 3)
PART_DRAWINGS = "/v1/part-drawings"  # a part stated in sizes drawn as a STEP file and read into its part map, answered and not kept (ADR-0206; building moves, ADR-0213)
PART_MATCHES = "/v1/part-matches"  # a read part held against the design library: the design it is and its named sizes, answered and not kept (ADR-0215)
PART_PLATES = "/v1/part-plates"  # a part's model as the plate the plate engine takes, or why it is none, answered and not kept (ADR-0206 amendment 13)
PART_READINGS = "/v1/part-readings"  # a part's whole model read at once, the FEA agent's first look, answered and not kept (ADR-0186)
PART_SOLVES = "/v1/part-solves"  # a part's solve, a job like a wing's check; its file kept only while it runs (ADR-0170)
PART_DESIGNS = "/v1/part-designs"  # a part's layup design, a job like its solve (ADR-0174)
PART_REPAIRS = "/v1/part-repairs"  # a repair on a wall of a part, a job like its solve (ADR-0176)
PART_DAMAGES = "/v1/part-damages"  # a damaged part, the load it still carries and a step patch, a job like its solve (ADR-0237)
PART_TOOLS = "/v1/part-tools"  # the part agent's tools, the one list the MCP server registers (ADR-0177)
TOOLS = "/v1/tools"  # every tool a model may be offered, each defined once, the part agent's among them (ADR-0183)
SETUP_NOT_CHECKED = "The setup could not be checked here"  # a 503 of that address, whatever stopped the tool: the cause is in the log
SETUP_BUSY = "The setup check is busy, or a file or a setup of yours is being read already. Try again in a moment."
STEP_NOT_READ = "The file could not be read here"  # a 503 of that address, whatever stopped the tool: the cause is in the log
PART_NOT_DRAWN = "The part could not be drawn here"  # a 503 of /v1/part-drawings, whatever stopped the tool: the cause is in the log
STEP_WORDS_LIMIT = 600  # the most characters of a refusal passed on: the reader's own are under 300
MOST_REBUILT_REASONS = 8  # the most sentences passed on of why a part was not rebuilt from its file, or of what its rebuild leaves (ADR-0226)
UPLOADS = "/v1/abaqus-uploads"  # the uploads from Abaqus, each its owner's alone (ADR-0094 part 6)
UPLOAD_TOKENS = "/v1/upload-tokens"  # what the connector sends with
PAIRING_CODES = "/v1/pairing-codes"  # a one-time code that a signed-in page hands to the user's machine (ADR-0094 amendment 1)
PAIRING_MINUTES = 10
ABAQUS_EXCHANGE = "/v1/abaqus-exchange"  # what the page's card may offer here (step 6)
ABAQUS_CONNECTOR = "/v1/abaqus-connector"  # the connector's files as one zip
WING_CHECKS = "/v1/wings/checks"  # a wing's finite element check, a job like a coupon run (ADR-0119)
REPAIR_PLIES_RUNS = "/v1/repairs/plies"  # a repair carried until its plies and its bond cannot hold the load, a job too (ADR-0141 amendment 1)


def job_recorder(app: FastAPI):
    """The receipt of an ended coupon job, written as every run is (ADR-0026): solved with the tool's outcome, or rejected with
    its message. A wing's check is recorded at its own address (ADR-0119), its description among the inputs, and so is a repair's ply
    run (ADR-0141 amendment 1). A part's solve is recorded at its own (ADR-0170) with its row's receipt as the inputs and, done, in place
    of the outcome, its state, the counts of walls, regions and elements and the seconds, never the file, its name or what it solved;
    refused or stopped, the sentence that says why, as every rejected run keeps only its error. A part's layup design alike, at its own
    (ADR-0174), done with what it came to (designed or fell short), its solves and whether its layups settled; and a repair on a wall of a
    part (ADR-0176), done with whether the adhesive stays elastic at the wall's load there, never a load. A damaged part alike, at its
    own (ADR-0237), done with whether it was worked with a patch."""
    def record(job: Job, state: str, outcome: dict) -> uuid.UUID | None:
        engine = getattr(app.state, "records", None)
        if engine is None:
            return None
        try:
            if is_part_job(job):
                endpoint, answer, what = (PART_DESIGNS, _part_design_record, "design") if is_part_design(job) else (
                    (PART_REPAIRS, _part_repair_record, "repair") if is_part_repair(job) else (
                        (PART_DAMAGES, _part_damage_record, "damaged part") if is_part_damage(job) else (PART_SOLVES, _part_solve_record, "solve")))
                return record_run(engine, actor=job.actor, endpoint=endpoint, inputs=job.inputs,
                                  engine_version=version("anisotropy-engine"), api_version=version("anisotropy-api"),
                                  git_commit=getattr(app.state, "git_commit", None),
                                  response=answer(job, outcome) if state == "done" else None,
                                  error=None if state == "done" else outcome.get("message") or f"the {what} ended without a reason",
                                  user_email=job.user_email)
            return record_run(engine, actor=job.actor, endpoint=WING_CHECKS if is_wing(job) else REPAIR_PLIES_RUNS if is_repair_plies(job) else COUPON_JOBS, inputs=job.inputs, engine_version=version("anisotropy-engine"),
                              api_version=version("anisotropy-api"), git_commit=getattr(app.state, "git_commit", None),
                              response={**outcome, "job_id": str(job.id)} if state == "done" else None,
                              error=None if state == "done" else outcome["message"], user_email=job.user_email)
        except SQLAlchemyError as exc:
            raise RecordingFailed(str(exc).splitlines()[0]) from exc
    return record


def _part_solve_record(job: Job, outcome: dict) -> dict:
    """What a done part's solve's run record answers (ADR-0170): its state, the counts of walls and regions its setup's check found and of
    the elements its mesh held, and the seconds its tool took, as the tool counted them; and the solver faults the build that solved
    it had fixed (ADR-0222 amendment 4), by which a job closed on it is told from one solved before a later fix."""
    summary = outcome.get("summary") if isinstance(outcome.get("summary"), dict) else {}
    return {"state": "done", "walls": job.inputs.get("walls"), "regions": job.inputs.get("regions"), "elements": summary.get("elements"),
            "seconds": outcome.get("seconds"), "job_id": str(job.id), "faults_fixed": solver_faults.fixed_here()}


def _part_design_record(job: Job, outcome: dict) -> dict:
    """What a done part's layup design's run record answers (ADR-0174): what it came to (`designed` or `fell short`), the counts of walls
    and regions its setup's check found, how many regions its answer lists, how many solves ran and whether the layups settled, the
    elements of its mesh and the seconds; never a layup, a strength ratio or a mass of the customer's part."""
    summary = outcome.get("summary") if isinstance(outcome.get("summary"), dict) else {}
    return {"state": "done", "design": summary.get("state"), "walls": job.inputs.get("walls"), "regions": job.inputs.get("regions"),
            "solves": summary.get("solves"), "settled": summary.get("settled"), "elements": summary.get("elements"),
            "seconds": outcome.get("seconds"), "job_id": str(job.id)}


def _part_repair_record(job: Job, outcome: dict) -> dict:
    """What a done repair on a wall of a part's run record answers (ADR-0176): whether the adhesive stays elastic at the wall's load at the
    repair (the tool's summary), the counts of walls and regions its setup's check found, the elements of its mesh and the seconds; never
    a load, a place or a value of the repair asked for."""
    summary = outcome.get("summary") if isinstance(outcome.get("summary"), dict) else {}
    elastic = summary.get("elastic")
    return {"state": "done", "elastic": elastic if isinstance(elastic, bool) else None, "walls": job.inputs.get("walls"),
            "regions": job.inputs.get("regions"), "elements": summary.get("elements"), "seconds": outcome.get("seconds"), "job_id": str(job.id)}


def _part_damage_record(job: Job, outcome: dict) -> dict:
    """What a done damaged part's run record answers (ADR-0237): whether it was worked with a patch (the tool's summary), the counts of
    walls and regions its setup's check found, the elements of its largest mesh and the seconds; never a load, a place or a size."""
    summary = outcome.get("summary") if isinstance(outcome.get("summary"), dict) else {}
    patched = summary.get("patched")
    return {"state": "done", "patched": patched if isinstance(patched, bool) else None, "walls": job.inputs.get("walls"),
            "regions": job.inputs.get("regions"), "elements": summary.get("elements"), "seconds": outcome.get("seconds"), "job_id": str(job.id)}


# The requests answered at once (ADR-0056 amendment 19). Each holds a thread until it is answered, and one that asks the AI holds it for
# seconds while it waits, using no processor. The framework's own 40 were taken up by about 60 people, and everybody else's short
# requests then waited behind them. The tools that do take a processor are held to `processes.TOOLS_AT_ONCE`.
REQUESTS_AT_ONCE = 200


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Read the configuration once and refuse to serve without the run records database (ADR-0026)."""
    current_default_thread_limiter().total_tokens = REQUESTS_AT_ONCE
    settings = load_settings()
    app.state.settings = settings
    app.state.git_commit = git_commit()
    meaning_model()  # the reference search's model (ADR-0178), read once: said once when it is off, and a stop when it is required
    app.state.records = connect(settings.database_url) if settings.run_records else None
    if app.state.records is not None:
        check_ready(app.state.records)
    # Durable outputs (ADR-0050 amendment 2): with an object store named, the coupons come back from it before any job runs, and
    # every done job's files go to it; with the database, the jobs table keeps each job's status, and the jobs a stopped process
    # never saw end are marked so.
    # With the job queue (ADR-0056 amendment 3) the jobs run in solver containers: the API's container keeps its coupons level
    # with the store (`sync`) and leaves the running rows to their solvers' heartbeats; a solver fetches the coupons per job.
    # Each signed-in person's own coupons (ADR-0106) come back at startup where this container runs the jobs itself; with the queue
    # they are brought level when that person asks (`CouponJobs.refresh`), so a start does not grow with the number of people.
    store = R2Store(settings.storage) if settings.storage.on else None
    role = settings.job_role
    if store is not None and role != "solver":
        files, coupons = (sync if role == "queue" else restore)(store, LOCAL_FEA)
        print(f"restored {files} file(s) of {coupons} coupon(s) from the bucket {settings.storage.bucket}", flush=True)
        if role is None:
            files, people = restore_owners(store, OWNERS_FEA)
            print(f"restored {files} file(s) of the coupons of {people} signed-in owner(s)", flush=True)
    if app.state.records is not None and role != "solver":
        # our designs as the repository's files state them, into the library's tables (ADR-0214): a file that does not read stops here
        try:
            written, removed = design_library.write_ours(app.state.records, dt.datetime.now(dt.timezone.utc))
            print(f"wrote {written} of our designs into the library, removed {removed}", flush=True)
        except IntegrityError as exc:  # another process of the API wrote them at the same moment: the files are the same
            print(f"our designs were being written by another process: {str(exc).splitlines()[0]}", flush=True)
    else:
        design_library.ours()  # read once, so a file that does not read stops the start, not a request
    # the airfoil shelf's files, read and proved once so a file that does not prove stops the start, then the private store beside them
    # (ADR-0218 amendment 1): a store that cannot be read is said in the log, and the shelf answers without it
    airfoil_library.shelf()
    airfoil_library.keep_level(app.state.records)
    orphans = []
    if app.state.records is not None and role is None:
        orphans = stop_orphans(app.state.records, "the API stopped while this job ran, so it did not finish; start it again")
        if orphans:
            print(f"marked {len(orphans)} job(s) of a stopped process as stopped", flush=True)
    # the setup check, the list of coupons and a coupon's rows, by tools kept warm (ADR-0056 amendment 20); a solver answers none of them
    desk = None if role == "solver" or settings.live_workers == 0 else LiveSolver(
        studio_command(), Path(tempfile.gettempdir()) / "anisotropy-desk", DESK_WORKERS if role == "queue" else 1, CHECK_TIMEOUT_S)
    app.state.coupon_jobs = CouponJobs(runner_command(), job_recorder(app), studio=studio_command(), store=store, table=app.state.records,
                                       per_day=settings.jobs_per_user_per_day if role != "solver" else None, role=role, wing=wing_check_command(), plies=repair_plies_command(),
                                       part=part_job_command(), design=part_design_command(), repair=part_repair_command(),
                                       damage=part_damage_command(),
                                       reuse=settings.reuse_solves, solve_fresh=settings.founder_emails | settings.reviewer_emails, desk=desk)
    app.state.coupon_jobs.forget_ended(orphans)  # a part's solve's, design's or repair's file goes with its job, though no run ended it (ADR-0170)
    # a plan's run is settled from its job's own outcome as the job ends, whoever is looking, and at each start (ADR-0144 amendment 2)
    app.state.coupon_jobs.on_end = lambda job_id=None, state=None: settle_runs(app, job_id, state)
    settle_runs(app)
    app.state.assistant = assistant_for(settings.assistant.provider, settings.assistant.model, settings.assistant.fast,
                                        settings.assistant.models)  # the template unless a provider is named (ADR-0052)
    # our own testing asks with a key of its own, whose limit is its own (ADR-0138 amendment 8); none, and it asks with the site's
    key = settings.assistant.testing_key
    app.state.testing_assistant = None if key is None else assistant_for(settings.assistant.provider, settings.assistant.model,
                                                                         settings.assistant.fast, settings.assistant.models, key=key)
    for asked in dict.fromkeys([settings.assistant.model, *settings.assistant.models.values()]):  # said, not refused (ADR-0121 amendment 8)
        if asked is None or asked in CHECKED_MODELS:
            continue
        print(f"the assistant's model {asked} is not one the Assistant check has been run with (CHECKED_MODELS)", flush=True)
    # our kernel's answer to every edit (ADR-0086): warm workers, started on the first live request
    app.state.live = LiveSolver(studio_command(), Path(tempfile.gettempdir()) / "anisotropy-live", settings.live_workers)
    # The uploads from Abaqus (ADR-0094 part 6): in the bucket under their own prefix, or in a folder of the local disk without one.
    app.state.uploads = Uploads(store if store is not None else FolderStore(LOCAL_UPLOADS), upload_command(), founders=settings.founder_emails)
    # Behind Cloudflare Access, every request but /healthz must carry a valid token (ADR-0056); None means no sign-in, the local API.
    # The connector's one route passes on its upload token alone only when the settings say so (ADR-0094 step 5).
    app.state.connector_uploads = settings.connector_uploads
    app.state.access_verifier = access_verifier(settings.access) if settings.access.on else None
    # what the process can tell of itself when it stops answering: a hold of its event loop, with the code that holds it (ADR-0056
    # amendment 13)
    app.state.loop_watch = LoopWatch()
    app.state.loop_watch.start()
    yield
    app.state.loop_watch.stop()
    # A solver's host stops its container with SIGTERM when a release replaces it, and may let the process run for minutes before it
    # ends it: the job it runs is stopped now and its row says so, not left `running` behind a solver that will not finish it
    # (ADR-0056 amendment 16). Nothing anywhere else.
    jobs = getattr(app.state, "coupon_jobs", None)
    stopped = jobs.shut_down() if jobs is not None else 0
    if stopped:
        print(f"this solver is shutting down: stopped {stopped} running job(s)", flush=True)
    app.state.live.close()
    if desk is not None:
        desk.close()
    app.state.access_verifier = None
    app.state.connector_uploads = False
    if app.state.records is not None:
        app.state.records.dispose()
        app.state.records = None


app = FastAPI(
    title="Anisotropy engine API",
    version=version("anisotropy-api"),
    description="Composite laminate and coupon analysis: every number computed by the engine and the fea package.",
    lifespan=lifespan,
    **docs_urls(environment()),  # no /docs, /redoc or OpenAPI schema behind Access, the hosted tier (ADR-0091 amendment 2)
)

# The Access check sits inside the CORS layer (the last middleware added is the outermost), so a preflight is answered without a
# token and a refusal still carries the CORS headers the browser needs to show it (ADR-0056).
# A live solve's fields run to megabytes of JSON (ADR-0086): compressed for the browser that asks, innermost so Access and CORS see it whole.
app.add_middleware(GZipMiddleware, minimum_size=2048)
app.add_middleware(AccessMiddleware)

# Only the website origins named in ANISOTROPY_ALLOWED_ORIGINS, or without it the local development origins, may read API
# responses from a browser. This browser policy is not authentication; sign-in is Cloudflare Access in front of the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(allowed_origins(environment())),
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Anisotropy-Actor", MODEL_NAME_HEADER],
    expose_headers=[RUN_ID_HEADER, RECORDS_HEADER, MODEL_FILE_HEADER, MODEL_PARTS_HEADER, "Location"],
    allow_credentials=False,
)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    """Alive, without touching the database or any tool: what a platform polls to know the container answers (ADR-0056).
    Not a run, so no actor header and no run record."""
    return {"status": "ok"}


@app.get("/version")
async def running_version(request: Request) -> dict[str, Any]:
    """The commit this container runs and its packages' versions: what the check after a deploy reads to know the deployed code
    answers, not a container left from before it (ADR-0114, ADR-0056 amendment 10). Not a run; behind Access like every route but
    /healthz. With them the process's vitals: when it started, its memory and its event loop's longest hold (ADR-0056 amendment 13)."""
    return {"git_commit": getattr(request.app.state, "git_commit", None), "api_version": version("anisotropy-api"),
            "engine_version": version("anisotropy-engine"), "vitals": vitals(getattr(request.app.state, "loop_watch", None))}


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return field locations and reasons without echoing malformed/non-finite input."""
    return JSONResponse(status_code=422, content={
        "detail": [
            {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
            for error in exc.errors()
        ],
    })


def resolve_material(choice) -> tuple[object, MaterialProvenance | None]:
    """Explicit constants are used as given; a library choice is resolved and cited (ADR-0020)."""
    if isinstance(choice, LibraryMaterialInput):
        resolved = choice.resolve()
        return resolved.lamina, MaterialProvenance.of(resolved)
    return choice.to_engine(), None


def _json_value(value):
    """Engine results as JSON: numpy scalars and arrays to numbers and lists, non-finite to null."""
    if isinstance(value, np.ndarray):
        return [_json_value(v) for v in value.tolist()]
    if isinstance(value, (list, tuple)):
        return [_json_value(v) for v in value]
    number = float(value)
    return number if math.isfinite(number) else None


def actor_from_header(x_anisotropy_actor: Annotated[str | None, Header()] = None) -> str:
    """Who sent the request (ADR-0026): a required header naming one of the known clients."""
    if x_anisotropy_actor not in ACTORS:
        raise HTTPException(status_code=422, detail=(
            f"Header X-Anisotropy-Actor is required and must be one of {', '.join(ACTORS)}; got {x_anisotropy_actor!r}"
        ))
    return x_anisotropy_actor


Actor = Annotated[str, Depends(actor_from_header)]


def actor_of_a_link(x_anisotropy_actor: Annotated[str | None, Header()] = None, actor: Annotated[str | None, Query()] = None) -> str:
    """The same for a route a page links to: a link carries no header, so there the actor may be named as `?actor=` instead."""
    return actor_from_header(x_anisotropy_actor if x_anisotropy_actor is not None else actor)


LinkActor = Annotated[str, Depends(actor_of_a_link)]


class Trace(NamedTuple):
    """The request worked as stages a route is answering for (ADR-0191), set on `request.state.trace` by that request's own routes:
    its id, and what in it is at work, a stage's id or the request's. Every run, plan and call to the model the route then records
    names both."""

    trace_id: uuid.UUID
    parent_id: uuid.UUID


def _trace(request: Request) -> Trace | None:
    return getattr(request.state, "trace", None)


def _record(request: Request, actor: str, problem: BaseModel, *, response: dict | None = None,
            error: str | None = None, llm: tuple[str | None, str | None] = (None, None), endpoint: str | None = None) -> uuid.UUID | None:
    """Write the run and return its id; None when recording is switched off.

    `inputs` is the request as received: only the fields the client sent. When the row cannot be
    written the result is withheld (503) rather than returned without a receipt, the same policy
    as refusing to start (ADR-0026). `endpoint` is the route as recorded, the path asked by default;
    a route under a project's plans names its template, which the ids would make too long to keep
    and the weekly views would split by project (ADR-0144).
    """
    engine = getattr(request.app.state, "records", None)
    if engine is None:
        return None
    trace = _trace(request)
    try:
        return record_run(engine, actor=actor, endpoint=endpoint or getattr(request.state, "route_as", None) or request.url.path,
                          inputs=problem.model_dump(mode="json", exclude_unset=True),
                          engine_version=version("anisotropy-engine"), api_version=version("anisotropy-api"),
                          git_commit=getattr(request.app.state, "git_commit", None), response=response, error=error,
                          llm_provider=llm[0], llm_model_version=llm[1], user_email=getattr(request.state, "user_email", None),
                          trace_id=None if trace is None else trace.trace_id, parent_id=None if trace is None else trace.parent_id)
    except SQLAlchemyError as exc:
        print(f"a run of {request.url.path} could not be recorded: {str(exc).splitlines()[0]}", flush=True)  # the cause stays in the log
        raise HTTPException(status_code=503, detail="The result was not returned because it could not be recorded. Try again in a minute.") from exc


def _run_header(run_id: uuid.UUID | None) -> dict[str, str] | None:
    return None if run_id is None else {RUN_ID_HEADER: str(run_id)}


Billed = TypeVar("Billed")


def _billed(calls: list[ModelCall], outcome: Billed) -> Billed:
    """A writer's draft or reading, its call to the model, when it made one, added to the request's calls (ADR-0120)."""
    call = getattr(outcome, "call", None)
    if call is not None:
        calls.append(call)
    return outcome


def _record_calls(request: Request, actor: str, calls: list[ModelCall], run_id: uuid.UUID | None) -> None:
    """Each call to the model the request made, with who asked and the request's run (ADR-0120). A row that cannot be written is
    named in the log and the answer still goes back: the run is the request's receipt, and the provider's usage page holds the call."""
    engine = getattr(request.app.state, "records", None)
    if engine is None or not calls:
        return
    try:
        trace = _trace(request)  # a call's parent is the run of the route that made it, or what the route was at work on
        record_model_calls(engine, calls, actor=actor, user_email=_email(request), run_id=run_id,
                           trace_id=None if trace is None else trace.trace_id,
                           parent_id=None if trace is None else (run_id or trace.parent_id))
    except SQLAlchemyError as exc:
        print(f"{len(calls)} model call(s) of {request.url.path} could not be recorded: {str(exc).splitlines()[0]}", flush=True)


def _cost_header(request: Request, response: Response, calls: list[ModelCall]) -> None:
    """What the request's calls to the model cost at the price list (ADR-0120), as `<dollars>; calls=<n>; unpriced=<n>`, on the answer
    to a request with no signed-in email. On the hosted site only a service token asks without one: the site check's, which stops
    before its cap with it (ADR-0138). A signed-in person's answer never carries it, and nothing else about the calls goes with it."""
    if not calls or _email(request) is not None:
        return
    priced = [call.cost_usd for call in calls if call.cost_usd is not None]
    response.headers[MODEL_COST_HEADER] = f"{sum(priced, Decimal(0)):.6f}; calls={len(calls)}; unpriced={len(calls) - len(priced)}"


Body = TypeVar("Body", bound=BaseModel)


def _deliver(request: Request, response: Response, actor: str, problem: BaseModel, compute: Callable[[], Body],
             llm_of: Callable[[Body], tuple[str | None, str | None]] | None = None, calls: list[ModelCall] | None = None,
             endpoint: str | None = None, recorded: Callable[[Body], dict] | None = None) -> Body:
    """Compute, record the outcome, and attach the run id (ADR-0026).

    A 422 raised while computing is recorded as a rejection and re-raised with the run id in its
    header; a successful body is recorded as returned, without run_id, and returned with it, or as
    `recorded` sums it up (a plan's runs as each run's own route keeps them, never their drawings). `llm_of`
    names the language model whose draft the body holds, for the record (ADR-0052). `calls` is filled by
    `compute` with each call to the model it made; they are written after the run, naming it, however
    the request ends (ADR-0120): a call that was made was billed. `endpoint` is the route as recorded
    (`_record`).
    """
    run_id: uuid.UUID | None = None
    try:
        try:
            body = compute()
        except HTTPException as exc:
            if exc.status_code != 422:
                raise
            run_id = _record(request, actor, problem, error=str(exc.detail), endpoint=endpoint)
            raise HTTPException(status_code=422, detail=exc.detail, headers=_run_header(run_id)) from exc
        run_id = _record(request, actor, problem, response=recorded(body) if recorded is not None else body.model_dump(mode="json", exclude={"run_id"}),
                         llm=llm_of(body) if llm_of is not None else (None, None), endpoint=endpoint)
    finally:
        if calls:
            _record_calls(request, actor, calls, run_id)
    _cost_header(request, response, calls or [])
    if run_id is None:
        return body
    response.headers[RUN_ID_HEADER] = str(run_id)
    return body.model_copy(update={"run_id": str(run_id)})


@app.post("/v1/cases/solve", response_model=CaseResponse)
def solve_case_endpoint(problem: CaseRequest, actor: Actor, request: Request, response: Response) -> CaseResponse:
    """Solve a problem written in the engine's case format and return every result it determines.

    One endpoint for everything the calculator does: stiffness, any of the seven applied forms
    including mixed conditions and a temperature change, library materials, several materials,
    first-ply failure by every criterion the inputs allow, plate buckling, and the answer-key
    comparison when the case carries [expected]. Validation and calculation happen in the engine.
    Every request that reaches the engine is recorded with its actor, solved or rejected, and the
    record's id comes back as run_id and in the X-Anisotropy-Run-Id header (ADR-0026).
    """
    def compute() -> CaseResponse:
        try:
            case = tomllib.loads(problem.toml) if problem.toml is not None else problem.case
            validate_case_inputs(case)
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                solution = solve_case(case)
                results = engine_results(case)
                comparisons, problems = compare(case) if "expected" in case else ([], [])
        except (ValueError, TypeError, KeyError, np.linalg.LinAlgError, FloatingPointError, OverflowError) as exc:
            message = f"toml: {exc}" if isinstance(exc, tomllib.TOMLDecodeError) else (str(exc) or exc.__class__.__name__)
            raise HTTPException(status_code=422, detail=message) from exc
        return CaseResponse(
            run_id=None, engine_version=version("anisotropy-engine"), units=case["units"], title=case.get("title"),
            results={key: _json_value(value) for key, (value, _scale) in results.items()},
            criteria=[key.removeprefix("fpf_ratio_") for key in results if key.startswith("fpf_ratio_")],
            materials={name: MaterialProvenance.of(item) for name, item in solution.library.items()},
            comparison=[ComparisonOutput(key=c.key, expected=float(c.expected), engine=float(c.engine), allowed=float(c.allowed), agrees=c.agrees)
                        for c in comparisons] if "expected" in case else None,
            problems=problems,
        )

    return _deliver(request, response, actor, problem, compute)


def _email(request: Request) -> str | None:
    return getattr(request.state, "user_email", None)


def _checks_left(request: Request) -> Decimal | None:
    """What our own checks, the requests with no signed-in email, may still spend on the model this calendar month (UTC), in US dollars
    (ADR-0138 amendment 7); None when no limit is set or this server keeps no records. A sum that cannot be read leaves nothing: a check
    can wait, and what it would spend could not be written down either. Nothing is left either while the testing key is refused for its
    own spending limit (amendment 8)."""
    if getattr(getattr(request.app.state, "testing_assistant", None), "limit_reached", False):
        return Decimal(0)
    limit = getattr(getattr(request.app.state, "settings", None), "checks_model_usd_per_month", None)
    engine = getattr(request.app.state, "records", None)
    if limit is None or engine is None:
        return None
    first = dt.datetime.now(dt.timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    try:
        return max(Decimal(0), limit - checks_model_spent(engine, first, UNPRICED_CALL_USD))
    except SQLAlchemyError as exc:
        print(f"the month's spend of our own checks could not be read: {str(exc).splitlines()[0]}", flush=True)
        return Decimal(0)


def _is_testing(request: Request, actor: str | None) -> bool:
    """Whether a request is our own testing (ADR-0138 amendment 8): it says so by its actor, or it came through Access with no email, which
    a service token of ours alone does. Any signed-in person may say so of their own requests; all it changes is whose limit they meet."""
    return actor == TESTING_ACTOR or (getattr(request.app.state, "access_verifier", None) is not None and _email(request) is None)


def _asks_with(request: Request, actor: str | None) -> Assistant:
    """The assistant a request asks: our testing's own, where the site has a key for it, else the site's."""
    if _is_testing(request, actor) and (testing := getattr(request.app.state, "testing_assistant", None)) is not None:
        return testing
    return getattr(request.app.state, "assistant", None) or TemplateAssistant()


def _assistant(request: Request, actor: str) -> Assistant:
    """Who writes or reads for this request (ADR-0052): the settings' model, or the template with none; for our own testing, the same
    model asked with the testing key (`_asks_with`). A signed-in person whose
    requests have called the model the day's cap of times since midnight UTC (ADR-0139) gets the template with the reason the page reads,
    until midnight. Behind Access a request with no email is a service token of ours (the deploy check, the site check, ADR-0138): it is
    counted against the month's dollars of our own checks instead (`_checks_left`, ADR-0138 amendment 7) and no person's cap. With no
    cap set, no records or no model, nothing is counted. A request that asks for no model gets the template. A count that cannot be read
    leaves the model on for a person, whose run's own record then fails and withholds the answer (ADR-0026), and off for a check."""
    assistant = _asks_with(request, actor)
    if isinstance(assistant, TemplateAssistant):
        return assistant
    if request.headers.get(MODEL_CALLS_HEADER, "").strip().lower() == "off":
        return TemplateAssistant()
    settings = getattr(request.app.state, "settings", None)
    cap = getattr(settings, "model_calls_per_user_per_day", None)
    engine = getattr(request.app.state, "records", None)
    email = _email(request)
    if email is None:
        left = _checks_left(request)
        if left is None or left > 0:
            return assistant
        print(f"model call capped for the actor {actor}: our own checks have spent the month's dollars", flush=True)
        return TemplateAssistant()
    if is_batch_person(email):
        return _batch_assistant(request, actor)
    if cap is None or engine is None:
        return assistant
    midnight = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        used = model_calls_since(engine, email, midnight)
    except SQLAlchemyError as exc:
        print(f"the day's calls to the model could not be counted: {str(exc).splitlines()[0]}", flush=True)
        return assistant
    if used >= cap:
        print(f"model call capped for the actor {actor}: {used} today, the cap is {cap}", flush=True)
        return LimitedAssistant(cap)
    return assistant


def _batch_assistant(request: Request, actor: str) -> Assistant:
    """Who answers a made-up person of a set of problems solved at once (ADR-0241): the model asked with our testing's own key while the
    day's dollars for such sets last, else the template, as on a site with no model. Never the key the customers' questions use, and
    never a call whose cost could not be counted."""
    testing = getattr(request.app.state, "testing_assistant", None)
    engine = getattr(request.app.state, "records", None)
    limit = getattr(getattr(request.app.state, "settings", None), "batch_model_usd_per_day", Decimal(0))
    if testing is None or getattr(testing, "limit_reached", False) or engine is None or limit <= 0:
        return TemplateAssistant()
    midnight = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        spent = batch_model_spent(engine, midnight, UNPRICED_CALL_USD)
    except SQLAlchemyError as exc:
        print(f"the day's spend of the sets solved at once could not be read: {str(exc).splitlines()[0]}", flush=True)
        return TemplateAssistant()
    if spent < limit:
        return testing
    print(f"model call capped for the actor {actor}: the sets solved at once have spent the day's dollars", flush=True)
    return LimitedAssistant(0)


def _owner(request: Request) -> str | None:
    """Whose runs, jobs, files and coupons a request may see (ADR-0104). Behind Cloudflare Access: the signed-in email, or None for a
    service token, which has no email and sees what was made with none. With no sign-in in front of the API (the local one,
    ADR-0011) there is one user and nothing is narrowed: EVERYONE."""
    if getattr(request.app.state, "access_verifier", None) is None:
        return EVERYONE
    return _email(request)


def _theirs(owner: str | None, user_email: str | None) -> bool:
    """Whether a record made under `user_email` is that owner's to see."""
    return owner == EVERYONE or owner == user_email


def _records_engine(request: Request):
    """The connection pool, or 503 when recording is switched off: there is nothing to read."""
    engine = getattr(request.app.state, "records", None)
    if engine is None:
        raise HTTPException(status_code=503, detail="Records are switched off on this server, so there is nothing to read",
                            headers={RECORDS_HEADER: "off"})
    return engine


def _aware(name: str, moment: dt.datetime | None) -> dt.datetime | None:
    """A time filter must carry its offset; a naive time would be guessed (ADR-0003)."""
    if moment is not None and moment.tzinfo is None:
        raise HTTPException(status_code=422, detail=f"{name} must include a timezone offset, e.g. 2026-10-14T00:00:00Z")
    return moment


@app.get("/v1/runs", response_model=list[RunSummary])
def list_runs_endpoint(
    request: Request,
    actor: str | None = None, endpoint: str | None = None, status: str | None = None,
    since: dt.datetime | None = None, until: dt.datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> list[RunSummary]:
    """The requester's runs, newest first, narrowed by actor, endpoint, status and time (ADR-0026, ADR-0104).

    `since` is inclusive and `until` exclusive, both with a timezone offset. An unknown actor or
    status is refused rather than answered with an empty list.
    """
    engine = _records_engine(request)
    if actor is not None and actor not in ACTORS:
        raise HTTPException(status_code=422, detail=f"actor must be one of {', '.join(ACTORS)}; got {actor!r}")
    if status is not None and status not in STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of {', '.join(STATUSES)}; got {status!r}")
    try:
        runs = list_runs(engine, actor=actor, endpoint=endpoint, status=status,
                         since=_aware("since", since), until=_aware("until", until), limit=limit, user_email=_owner(request))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=f"The run records database did not answer: {str(exc).splitlines()[0]}") from exc
    return [RunSummary.of(run) for run in runs]


@app.get("/v1/runs/{run_id}", response_model=RunOutput)
def run_detail(run_id: uuid.UUID, request: Request) -> RunOutput:
    """One run record as stored (ADR-0026). 404 for a run that is not the requester's, in the same words as for none (ADR-0104)."""
    engine = _records_engine(request)
    try:
        run = fetch_run(engine, run_id)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=f"The run records database did not answer: {str(exc).splitlines()[0]}") from exc
    if run is None or not _theirs(_owner(request), run.user_email):
        raise HTTPException(status_code=404, detail=f"No run {run_id}")
    return RunOutput.of(run)


def _coupon_jobs(request: Request) -> CouponJobs:
    jobs = getattr(request.app.state, "coupon_jobs", None)
    if jobs is None:
        raise HTTPException(status_code=503, detail="Coupon jobs are not set up: the API was started without its startup step")
    return jobs


def _coupons_unread(exc: SQLAlchemyError) -> HTTPException:
    print(f"the jobs table did not answer: {str(exc).splitlines()[0]}", flush=True)  # the cause stays in the log, not in the answer
    return HTTPException(status_code=503, detail="Your coupons could not be read right now. Try again in a minute.")


def _their_coupon(request: Request, jobs: CouponJobs, name: str) -> None:
    """Passes when the coupon of that name is the requester's: in a signed-in person's own folder of coupons (ADR-0106); in the
    shared folder, for a request with no email behind the sign-in (a service token), one that jobs with no email alone have run
    (ADR-0104). 404 otherwise, in the same words as for a name there is no coupon of."""
    owner = _owner(request)
    try:
        if owner == EVERYONE:
            known = True
        elif owner is not None:
            known = jobs.has_coupon(name, owner)
        else:
            known = name in jobs.coupons_of(owner)
    except SQLAlchemyError as exc:
        raise _coupons_unread(exc) from exc
    if not known:
        raise HTTPException(status_code=404, detail=f"no coupon of that name: {name}")


def _known_job(request: Request, jobs: CouponJobs, job_id: uuid.UUID) -> Job:
    """The job by its id when it is the requester's (ADR-0104). 404 otherwise, in the same words as for none, so no job is confirmed
    to a stranger."""
    job = jobs.get(job_id)
    if job is None or not _theirs(_owner(request), job.user_email):
        # not in this process, nor in the jobs table (none without records); a job that ended has its receipt among the runs
        raise HTTPException(status_code=404, detail="These results are no longer available. Run the analysis again from your project.")
    return job


@app.post(COUPON_JOBS, status_code=202, response_model=CouponJobOutput)
def start_coupon_job(job_request: CouponJobRequest, actor: Actor, request: Request, response: Response) -> CouponJobOutput:
    """Start a coupon job (ADR-0050): fea/tools/run_coupon.py takes a filled-in input form, the coupon's values as the studio sends
    them (ADR-0051), or a coupon that has its specs, to the coupon's package, in the background. One job runs at a time; another is
    refused with 409 while it runs. With the hosted tier's per-user limit set, a person's second running job or a job past the day's
    cap is refused with 429 and the reason (ADR-0056). Poll the job at the Location header until its state is neither queued nor
    running: its stage and the files made so far appear as it goes; its receipt is a run record written when it ends (ADR-0026).
    With the job queue (ADR-0056 amendment 3) the job is answered `queued`, many run at once, each in a solver container of its own,
    and the answer's X-Anisotropy-Enqueue header tells the Worker to queue it.
    """
    jobs = _coupon_jobs(request)
    project_id = _own_project_id(request, actor, job_request.project_id)
    if job_request.coupon is not None:
        _their_coupon(request, jobs, job_request.coupon)
    try:
        job = _start_job(request, actor, jobs, job_request, response, project_id)
    except JobBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except JobLimited as exc:  # the hosted tier's per-user limit (ADR-0056): the reason is what the studio shows
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except JobRefused as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    with jobs.lock:
        return CouponJobOutput.of(job)


def _start_job(request: Request, actor: str, jobs: CouponJobs, job_request: CouponJobRequest, response: Response,
               project_id: uuid.UUID | None, job_id: uuid.UUID | None = None) -> Job:
    """A coupon job started as `POST /v1/coupon-jobs` starts it, for that route and for a plan's approval (ADR-0144): the same options,
    the same per-user limits, and the same headers on the answer (where to poll it, and with the queue the id the Worker queues).
    JobBusy, JobLimited and JobRefused are the caller's to answer. `job_id` is the id the job is started as, when the caller has
    written it down already (a plan's approval); a new one otherwise."""
    form = (job_request.form_name, job_request.form_bytes()) if job_request.form_name is not None else None
    values = job_request.values_bytes() if job_request.values is not None else None
    # a founder's job carries the option to its tool, here or through the queue to a solver, which is not told who the founders are
    options = [*job_request.options(), *EVERY_TEST[_every_for(request, values)]]
    job = jobs.start(actor, job_request.recorded_inputs(), options, form=form, coupon=job_request.coupon, values=values,
                     user_email=getattr(request.state, "user_email", None), project_id=project_id, **({} if job_id is None else {"job_id": job_id}))
    response.headers["Location"] = f"{COUPON_JOBS}/{job.id}"
    if job.state == "queued":
        response.headers[ENQUEUE_HEADER] = str(job.id)
    return job


@app.post(WAKE, status_code=202)
def wake_a_solver(request: Request, response: Response, solvers: Annotated[int, Query(ge=1, le=999)] = 1) -> dict[str, bool]:
    """The page says an analysis may be started soon: it opened, or a setup check passed (ADR-0056 amendment 11). With the job queue
    the answer carries a header and the Worker starts the pool's first free solver container, so the job that follows does not wait
    for one to start; the request passed the sign-in like any other, which is why the page asks here and not the Worker alone. Without
    the queue this process runs the jobs itself and there is nothing to wake: `waking` is false. Nothing is computed or recorded.
    A set of problems solved at once says how many `solvers` it needs, and the header carries that number (ADR-0241 amendment 2);
    from anyone else the number is not heard, and one solver is woken as before."""
    waking = _coupon_jobs(request).role == "queue"
    if waking:
        response.headers[WAKE_HEADER] = str(solvers) if is_batch_person(_email(request)) else "1"
    return {"waking": waking}


def _solver_jobs(request: Request) -> CouponJobs:
    """The jobs of a solver container; 404 anywhere else, as if the route did not exist, since only the solver's Durable Object reaches it."""
    jobs = _coupon_jobs(request)
    if jobs.role != "solver":
        raise HTTPException(status_code=404, detail="Not Found")
    return jobs


@app.post(SOLVER_JOBS + "/{job_id}", response_model=CouponJobOutput)
def solve_queued_job(job_id: uuid.UUID, request: Request, response: Response) -> CouponJobOutput:
    """A solver container's start (ADR-0056 amendment 3): the queued job claimed and run here, 202. The job as it stands, 200, when
    this container has it already, running or ended; 409 when its row is not queued (another solver took it, it ended, or there is
    none), so the consumer lets the message go."""
    jobs = _solver_jobs(request)
    with jobs.lock:
        already = jobs.jobs.get(job_id)
        running_here = already is not None and already.state != "queued"
    try:
        job = jobs.take(job_id)
    except SolverBusy as exc:  # 423: the consumer tries the pool's next solver (ADR-0056 amendment 6)
        raise HTTPException(status_code=423, detail=str(exc)) from exc
    except SolveHeld as exc:  # 425: the job stays queued and its message comes back a little later (ADR-0234)
        raise HTTPException(status_code=425, detail=str(exc)) from exc
    except JobRefused as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if job is None:
        raise HTTPException(status_code=409, detail=f"coupon job {job_id} is not queued: another solver took it, it ended, or there is none")
    response.status_code = 200 if running_here else 202
    with jobs.lock:
        return CouponJobOutput.of(job)


@app.get(SOLVER_JOBS + "/{job_id}", response_model=CouponJobOutput)
def solver_job(job_id: uuid.UUID, request: Request) -> CouponJobOutput:
    """The job as this solver container runs it: `running`, an ended state, or `queued` when it went back to the queue (another job
    holds its coupon). 404 when this container does not have it (a new container after the old one stopped)."""
    jobs = _solver_jobs(request)
    with jobs.lock:
        job = jobs.jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"this solver has no coupon job {job_id}")
        return CouponJobOutput.of(job)


@app.get(SOLVER_STATE)
def solver_state(request: Request) -> dict[str, bool]:
    """Whether this solver container runs a job now. The Worker asks the pool's solvers in turn when the page opens, which starts the
    first free one before a job is filed (ADR-0056 amendment 11): the ask itself is what wakes a sleeping container."""
    return {"busy": _solver_jobs(request).busy()}


@app.post(SOLVER_JOBS + "/{job_id}/stop", response_model=CouponJobOutput)
def stop_solver_job(job_id: uuid.UUID, request: Request, reason: Annotated[str, Query(min_length=1, max_length=300)]) -> CouponJobOutput:
    """The per-job timeout: the tool is killed and the job ends `stopped` with the reason the solver's timer gives (ADR-0056 amendment 4)."""
    jobs = _solver_jobs(request)
    job = jobs.stop(job_id, reason)
    if job is None:
        raise HTTPException(status_code=404, detail=f"this solver has no coupon job {job_id}")
    with jobs.lock:
        return CouponJobOutput.of(job)


@app.post(COUPON_JOBS + "/check", response_model=CouponCheckResponse)
def check_coupon_setup(problem: CouponCheckRequest, actor: Actor, request: Request, response: Response) -> CouponCheckResponse:
    """The studio's setup check (ADR-0051): the values judged as fea/tools/run_coupon.py would judge them, item by item, and the
    model to draw when they build one. Nothing is written to the coupons' folders. It reaches the engine, so it is recorded with
    its actor (ADR-0026); the studio tool answers within two minutes or the check is refused with 504.
    """
    jobs = _coupon_jobs(request)
    every = _every_for(request, problem.values_bytes)

    def compute() -> CouponCheckResponse:
        try:
            found = jobs.check(problem.values_bytes(), every=every, user_email=_email(request))
        except CheckTimedOut as exc:
            raise HTTPException(status_code=504, detail=str(exc)) from exc
        except JobRefused as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        checklist = found["checklist"]
        return CouponCheckResponse(run_id=None, state=checklist["state"], designation=checklist.get("designation"), checklist=checklist,
                                   preview=found["preview"])

    body = _deliver(request, response, actor, problem.receipt(), compute)
    if problem.project_id is not None:
        _note_check(request, actor, problem.project_id, body)
    return body


@app.post(COUPON_JOBS + "/live", response_model=None, responses={200: {"model": LiveSolveResponse}})
def live_solve(problem: CouponCheckRequest, actor: Actor, request: Request) -> Response:
    """Our kernel's answer to the rows as they stand (ADR-0086): the setup check and, when nothing blocks, the kernel's fields with
    the answer (ADR-0085) and the explanation, a preview with no mesh study, no CalculiX, no attempt and no document; the full run
    stays `POST /v1/coupon-jobs`. A warm worker answers a strip in under a second. Recorded with its actor (ADR-0026): the record
    keeps the check's state, the summary and the fields' SHA-256, never the arrays. The fields are passed on as the package wrote
    them. 429 when every live solver stays busy, 504 when one does not answer in time, 503 when none can run."""
    live: LiveSolver = request.app.state.live
    try:
        email = _email(request)  # the preview names the coupon among the coupons of whoever asked (ADR-0106)
        found = live.solve(problem.values_bytes(), every=_every_for(request, problem.values_bytes), root=None if email is None else _coupon_jobs(request).root_of(email))
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except LiveTimedOut as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except LiveRefused as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    fields = found.raw.get("fields")
    designation = found.checklist.get("designation")
    run_id = _record(request, actor, problem.receipt(), response={
        "state": found.state, "designation": designation, "solver": "kernel", "warm": found.warm, "seconds": round(found.seconds, 3),
        "timings": found.timings, "summary": found.summary,
        "fields_sha256": hashlib.sha256(fields).hexdigest() if fields is not None else None})
    head = {"run_id": None if run_id is None else str(run_id), "state": found.state, "designation": designation, "solver": "kernel",
            "warm": found.warm, "seconds": round(found.seconds, 3), "timings": found.timings}
    parts = [json.dumps(head)[1:-1].encode("utf-8")]
    for name in ("checklist", "preview", "fields", "explanation"):
        parts.append(f'"{name}":'.encode("utf-8") + (found.raw[name].strip() if name in found.raw else b"null"))
    return Response(content=b"{" + b",".join(parts) + b"}", media_type="application/json", headers=_run_header(run_id))


@app.post(COUPON_JOBS + "/model", response_model=None,
          responses={200: {"content": {"text/plain": {}, STEP_MEDIA_TYPE: {}}, "description": "The model file"}})
def coupon_model(problem: CouponCheckRequest, actor: Actor, request: Request, program: ModelProgram) -> Response:
    """The model the rows build, as a file another program reads (ADR-0129): `program=abaqus` gives the Abaqus input deck a run writes,
    `program=ansys` a Mechanical APDL input file of the same model. The fea package judges the rows as a live solve does and writes the
    file; nothing is solved and nothing is kept. The answer is the file, named in `Content-Disposition`. The Abaqus file is everyone's;
    the Ansys file is too since ADR-0129 amendment 3 (403 if it is closed again, `_ansys_model`). 422 when the setup check stops the model, with its first reason, or the program's writer cannot state it; 429, 504 and
    503 as the live solve. Recorded with its actor (ADR-0026): the values' digest, the program and the file's name, size and SHA-256.

    `program=step` gives the model's shape as a STEP file for a CAD program instead (ADR-0146): each part one solid at its thickness, in
    millimetres, built by the fea package from the same model, under the same rules as the other two files. Its part table (each part's
    layup, ply count, thickness and material, which a STEP file does not hold) comes as JSON in the header `X-Anisotropy-Model-Parts`.
    The header is left out when the table is over `MODEL_PARTS_LIMIT` bytes, so the answer's headers stay small whatever the rows name.
    422 when the shape cannot be drawn from what the model states, with the reason; 503 where Gmsh is not installed. A 503 of this
    address says what happened and never why in the tool's words, which may name a folder of this machine: the cause is in the log."""
    if program == "ansys" and not _ansys_model(request):
        raise HTTPException(status_code=403, detail="The Ansys model is not offered yet.")
    receipt = CouponModelReceipt(**problem.receipt().model_dump(exclude_none=True), program=program)
    live: LiveSolver = request.app.state.live
    try:
        email = _email(request)
        found = live.model_file(problem.values_bytes(), program, every=_every_for(request, problem.values_bytes),
                                root=None if email is None else _coupon_jobs(request).root_of(email))
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except LiveTimedOut as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except LiveRefused as exc:  # the cause may name a folder of this machine: it stays in the log, and the answer names none (ADR-0146)
        print(f"the model file was not written: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=MODEL_NOT_WRITTEN) from exc
    if found.state == "unavailable":  # Gmsh is not installed with the fea package here: the tool's own words stay in the log
        print(f"the model's shape was not built: {found.head.get('problem', 'no reason given')}", flush=True)
        run_id = _record(request, actor, receipt, error="the shape builder is not installed")
        raise HTTPException(status_code=503, detail=SHAPE_BUILDER_ABSENT, headers=_run_header(run_id))
    if found.state != "written" or found.content is None:
        if found.state == "refused" and program == "step":  # closed as a sentence, so the page shows it as it stands (ADR-0091)
            detail = f"This model cannot be drawn as a STEP file yet: {str(found.head.get('problem', 'no reason given')).rstrip('.')}."
        elif found.state == "refused":
            detail = f"This model cannot be written for {MODEL_PROGRAM_NAMES[program]} yet: {found.head.get('problem', 'no reason given')}"
        else:
            reasons = [f"{item.get('label', item.get('id'))}: {item.get('message')}" for item in found.checklist.get("items", [])
                       if item.get("state") in ("fail", "missing") and item.get("message")]
            detail = "The setup is not complete, so there is no model to write yet." + (f" {reasons[0]}" if reasons else "")
        run_id = _record(request, actor, receipt, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id))
    name = Path(str(found.head["name"])).name
    run_id = _record(request, actor, receipt, response={
        "state": found.state, "designation": found.checklist.get("designation"), "program": program, "name": name, "units": found.head.get("units"),
        "bytes": len(found.content), "sha256": hashlib.sha256(found.content).hexdigest(), "nodes": found.head.get("nodes"),
        "elements": found.head.get("elements"), "warm": found.warm, "seconds": round(found.seconds, 3),
        **({"solids": found.head.get("solids")} if program == "step" else {})})
    headers = {"Content-Disposition": f'attachment; filename="{name}"', MODEL_FILE_HEADER: name, **(_run_header(run_id) or {})}
    if program == "step":
        table = json.dumps(found.head["parts"], ensure_ascii=True, separators=(",", ":")) if isinstance(found.head.get("parts"), dict) else ""
        if 0 < len(table) <= MODEL_PARTS_LIMIT:  # a larger table is left out, and the page says where the layup is instead
            headers[MODEL_PARTS_HEADER] = table
        return Response(content=found.content, media_type=STEP_MEDIA_TYPE, headers=headers)
    return Response(content=found.content, media_type="text/plain; charset=utf-8", headers=headers)


async def _read_model(request: Request) -> bytes:
    """The request's body, an Abaqus input deck as it is, refused past the size a model may have before more of it is read."""
    too_large = HTTPException(status_code=413, detail=f"A model is at most {MAX_MODEL_BYTES} bytes as sent")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_MODEL_BYTES:
        raise too_large
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) > MAX_MODEL_BYTES:
            raise too_large
    if not received:
        raise HTTPException(status_code=422, detail="The request has no body: send the Abaqus input deck (.inp) as the body")
    return bytes(received)


def _pull_record(raw: bytes | None) -> dict[str, Any] | None:
    """What the run record keeps of an imported model followed to failure: the largest force, its move and whether it settled."""
    if raw is None:
        return None
    found = json.loads(raw).get("progressive") or {}
    pull = (found.get("moved") or [{}])[0]
    return {"largest_force_n": pull.get("largest_force_n"), "at_move_mm": pull.get("at_move_mm"), "settled": found.get("ultimate_settled"),
            "stopped": found.get("stopped")}


@app.post(IMPORTED_MODELS, response_model=None, responses={200: {"model": ImportedModelResponse}})
def import_model(actor: Actor, request: Request, data: Annotated[bytes, Depends(_read_model)], units: ModelUnits,
                 x_anisotropy_model_name: Annotated[str | None, Header(max_length=800)] = None) -> Response:
    """A model brought in as an Abaqus input deck (ADR-0105): the request's body is the .inp file, `units` the system it is written
    in (a deck carries none, and nothing is inferred from its numbers) and the header `X-Anisotropy-Model-Name` the file's name,
    percent-encoded, which so stays out of the address and its logs. The fea package reads it, or
    refuses it with the line, draws it and solves it with our kernel as it stands: nothing is repaired or filled in. The answer is
    the requester's alone and nothing of the deck is kept: the run record holds its name, size and digest, the state, the counts of
    what was read and the answer's summary. A model whose plies soften by fracture energies is followed to failure as its boundary
    moves, and `pull` holds that answer (amendment 9); the record keeps its largest force, the move it is at and whether it settled. Offered where every test is offered, and to a founder's sign-in (ADR-0089 amendment 6): 403 otherwise. 413 past the size a
    model may have, 429 when every solver stays busy, 422 when one does not answer in time, 503 when none can run."""
    if not _imports(request):
        raise HTTPException(status_code=403, detail="Importing a model is not offered yet.")
    name = unquote(x_anisotropy_model_name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()[:200] or "model.inp"
    live: LiveSolver = request.app.state.live
    try:
        found = live.read_model(data, name, units)
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except LiveTimedOut as exc:
        print(f"an imported model was not answered: {exc}", flush=True)  # the cause stays in the log
        raise HTTPException(status_code=422, detail="This model took too long to solve here. Try a coarser mesh.") from exc  # the engineer's to act on
    except LiveRefused as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    fields = found.raw.get("fields")
    head = found.head
    receipt = ImportedModelReceipt(name=name, units=units, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    refused = found.state == "refused"  # recorded as a rejection, with the reader's reason
    run_id = _record(request, actor, receipt, error=str((head.get("problem") or {}).get("message", "refused")) if refused else None, response=None if refused else {
        "state": found.state, "solver": "kernel", "warm": found.warm, "seconds": round(found.seconds, 3), "timings": found.timings,
        "problem": head.get("problem"), "reading": head.get("reading"), "summary": found.summary, "pull": _pull_record(found.raw.get("pull")),
        "fields_sha256": hashlib.sha256(fields).hexdigest() if fields is not None else None})
    first = {"run_id": None if run_id is None else str(run_id), "state": found.state, "name": name, "units": units, "solver": "kernel",
             "warm": found.warm, "seconds": round(found.seconds, 3), "timings": found.timings, "problem": head.get("problem"),
             "reading": head.get("reading")}
    parts = [json.dumps(first)[1:-1].encode("utf-8")]
    for part in ("preview", "fields", "explanation", "pull"):
        parts.append(f'"{part}":'.encode("utf-8") + (found.raw[part].strip() if part in found.raw else b"null"))
    return Response(content=b"{" + b",".join(parts) + b"}", media_type="application/json", headers=_run_header(run_id))


async def _read_shape(request: Request) -> ImportedShapeRequest:
    """The request of a STEP file read into a plate (ADR-0147), refused past the size it may have before more of it is read, and
    only then parsed: the file's bytes are someone else's, and the limit holds whatever the request declares."""
    return await _step_request(request, ImportedShapeRequest)


async def _read_part(request: Request) -> PartMapRequest:
    """The request of a STEP file read into a part map (ADR-0167), held to the same size, before parsing, as a panel's."""
    return await _step_request(request, PartMapRequest)


async def _step_request(request: Request, model):
    too_large = HTTPException(status_code=413, detail=f"A STEP file read here is at most {STEP_LIMIT_BYTES} bytes")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > STEP_BODY_LIMIT:
        raise too_large
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) > STEP_BODY_LIMIT:
            raise too_large
    try:
        problem = model.model_validate_json(bytes(received))
    except ValidationError as exc:
        if any(error.get("type") == "string_too_long" and error.get("loc") == ("file_base64",) for error in exc.errors()):
            raise too_large from exc
        raise RequestValidationError(exc.errors(include_url=False, include_context=False, include_input=False)) from exc
    if len(problem.file_bytes()) > STEP_LIMIT_BYTES:
        raise too_large
    return problem


def _step_words(found: StepRead, timeout_s: float) -> str:
    """Why a file was refused, as the page shows it: the reader's own sentence, which names what the file holds and never a folder of
    this machine or the kernel's error, or what stopped the read here."""
    if found.head.get("stopped") == "time":
        return f"Reading this file took longer than {timeout_s:g} seconds, so it was stopped and nothing was read from it."
    if found.head.get("stopped") == "ended":
        return "This file could not be read: reading it stopped before it finished, and nothing was read from it."
    words = str(found.head.get("problem") or "The file was not read").strip()[:STEP_WORDS_LIMIT].rstrip(".")
    return words + "."


@app.post(IMPORTED_SHAPES, response_model=ImportedShapeResponse)
def import_shape(actor: Actor, request: Request, response: Response,
                 problem: Annotated[ImportedShapeRequest, Depends(_read_shape)]) -> ImportedShapeResponse:
    """A flat panel brought in as a STEP file, read into the sizes of a plate (ADR-0147). The body is JSON: `content`, the plate's setup
    as the page keeps it (`form` and `plate`), and `file_base64`, the file. The fea package reads the file with its geometry kernel in a
    process of its own and answers the panel's length, width and thickness and the diameter of one round hole at its centre, in the
    plate's units, or refuses with what the file holds: no solid or several, not flat, not a rectangle, several holes, a hole off the
    centre, sizes the plate's own check does not accept. The answer carries the typed changes (ADR-0143) that would set the size rows
    and the setup's digest; nothing is changed here, and the thickness is never a change, because a plate's thickness is its layup's.
    The file is not kept and its name is not asked for. The run record holds the file's size and SHA-256 and the setup's digest; for
    a file that is read, the sizes read from it in millimetres, the unit the file states, which side was taken as the length and how
    many rows would change; for one that is refused, the sentence that says why, which can state the file's sizes. 413 past the size
    a file may have (`STEP_LIMIT_BYTES`), 422 for a setup that is not a plate's, 429 when the readers stay busy or the signed-in
    person has a file being read already (one at a time each, `LiveSolver.one_read_of`), 503 when none can run or Gmsh is not
    installed. A read that outlasts the time allowed is stopped and answered as a refusal."""
    content = problem.content.model_dump()
    try:
        values = setup_tools.plate_values(content)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"A flat panel is read into a plate: {exc}") from exc
    data = problem.file_bytes()
    receipt = ImportedShapeReceipt(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), setup_sha256=setup_tools.content_digest(content))
    live: LiveSolver = request.app.state.live
    try:
        email = _email(request)
        root = None if email is None else _coupon_jobs(request).root_of(email)
        with live.one_read_of(email):
            found = live.read_step(data, json.dumps(values, sort_keys=True, ensure_ascii=False, indent=1).encode("utf-8"), root=root)
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except LiveRefused as exc:  # the cause may name a folder of this machine: it stays in the log, and the answer names none
        print(f"a STEP file was not read: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=STEP_NOT_READ) from exc
    if found.state == "unavailable":  # Gmsh is not installed with the fea package here: the tool's own words stay in the log
        print(f"a STEP file was not read: {found.head.get('problem', 'no reason given')}", flush=True)
        run_id = _record(request, actor, receipt, error="the shape builder is not installed")
        raise HTTPException(status_code=503, detail=SHAPE_BUILDER_ABSENT, headers=_run_header(run_id))
    if found.state == "blocked":
        detail = f"This plate's rows could not be read, so no file was read into it: {str(found.head.get('problem', 'no reason given'))[:STEP_WORDS_LIMIT]}"
        run_id = _record(request, actor, receipt, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id))
    head = found.head
    seconds = round(found.seconds, 3)

    def answered(run_id: uuid.UUID | None, **fields: Any) -> ImportedShapeResponse:
        if run_id is not None:
            response.headers[RUN_ID_HEADER] = str(run_id)
        return ImportedShapeResponse(run_id=None if run_id is None else str(run_id), seconds=seconds, **fields)

    if found.state != "read":
        words = _step_words(found, live.timeout_s)
        check = head.get("check") if isinstance(head.get("check"), dict) else None
        return answered(_record(request, actor, receipt, error=words), state="refused", problem=words, check=check)
    changes = setup_tools.size_changes(content, {key: str(value) for key, value in dict(head.get("rows") or {}).items()})
    out = _changes_output(content, [SetupChange(**change) for change in changes], _every_test(request)) if changes else None
    if out is not None and not out.ok:  # a row of the form that does not take the size: every reason, and nothing to apply
        words = "The file's sizes cannot be set on this plate: " + "; ".join(str(refused["reason"]) for refused in out.refused) + "."
        return answered(_record(request, actor, receipt, error=words), state="refused", problem=words)
    run_id = _record(request, actor, receipt, response={
        "state": "read", "units": head.get("units"), "found_mm": head.get("found_mm"), "file_unit": head.get("file_unit"),
        "length_from": head.get("length_from"), "changes": len(changes), "seconds": seconds})
    return answered(run_id, state="read", units=head.get("units"), unit=head.get("unit"), found=head.get("found"), file_unit=head.get("file_unit"),
                    length_from=head.get("length_from"), layup=head.get("layup"), then=head.get("then"), changes=changes,
                    done=[] if out is None else out.done, digest=setup_tools.content_digest(content), content=content if out is None else out.content)


def _shape_standing(judge: Callable[[dict[str, Any]], dict[str, Any]], part: Any) -> dict[str, Any] | None:
    """A part's shape judged by the CAD agent's rules of thumb (ADR-0208 amendment 1), with its skills for the situations found; None when
    the part cannot be judged (a map or a description this reader does not follow), so a reading is never stopped by its judgement."""
    try:
        standing = judge(part)
    except (KeyError, TypeError, ValueError, IndexError):
        return None
    return {**standing, "skills": specialists.skills_for("cad", standing["situations"])}


@app.post(PART_MAPS, response_model=PartMapResponse)
def read_part_map(actor: Actor, request: Request, response: Response,
                  problem: Annotated[PartMapRequest, Depends(_read_part)]) -> PartMapResponse:
    """Any part brought in as a STEP file, read into a part map (ADR-0167): its bodies, its thin walls with their thickness, shape,
    size, edges and holes, how they join, which bodies touch, and what was not read. The body is JSON: `file_base64`, the file. The fea
    package reads it with its geometry kernel in a process of its own, exactly as a flat panel is read (ADR-0147), and answers the map,
    with the drawing the page draws the part with beside it (amendment 3), or refuses with what the file holds. Nothing is kept or
    changed: the file is gone once answered and its name is not asked for. The run record holds the file's size and SHA-256 and, for a
    file that is read, how many bodies, walls and holes it has, the unit it states and the drawing's counts (walls, triangles, edges,
    whether it is complete), never its points; for one refused, the sentence that says why. 413 past the size a file may have, 429 when
    the readers stay busy or the signed-in person has a file being read already, 503 when none can run or Gmsh is not installed. A read
    that outlasts the time allowed is stopped and answered as a refusal."""
    data = problem.file_bytes()
    receipt = PartMapReceipt(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    live: LiveSolver = request.app.state.live
    try:
        with live.one_read_of(_email(request)):
            found = live.read_part(data)
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except LiveRefused as exc:  # the cause may name a folder of this machine: it stays in the log, and the answer names none
        print(f"a STEP file was not mapped: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=STEP_NOT_READ) from exc
    if found.state == "unavailable":
        print(f"a STEP file was not mapped: {found.head.get('problem', 'no reason given')}", flush=True)
        run_id = _record(request, actor, receipt, error="the shape builder is not installed")
        raise HTTPException(status_code=503, detail=SHAPE_BUILDER_ABSENT, headers=_run_header(run_id))
    seconds = round(found.seconds, 3)
    if found.state != "read" or not isinstance(found.head.get("map"), dict):
        words = _step_words(found, live.timeout_s)
        run_id = _record(request, actor, receipt, error=words)
        if run_id is not None:
            response.headers[RUN_ID_HEADER] = str(run_id)
        return PartMapResponse(run_id=None if run_id is None else str(run_id), state="refused", problem=words, seconds=seconds)
    mapped = found.head["map"]
    walls = mapped.get("walls") or []
    drawing = found.head.get("drawing") if isinstance(found.head.get("drawing"), dict) else None
    drawn = None if drawing is None else {  # the drawing's counts alone: its points are the customer's shape (amendment 3)
        "walls": len(drawing.get("walls") or []), "triangles": drawing.get("triangles"), "edges": len(drawing.get("edges") or []),
        "complete": drawing.get("complete")}
    run_id = _record(request, actor, receipt, response={
        "state": "read", "bodies": len(mapped.get("bodies") or []), "walls": len(walls),
        "holes": sum(len(wall.get("holes") or []) for wall in walls), "file_unit": mapped.get("file_unit"), "drawing": drawn,
        "seconds": seconds})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return PartMapResponse(run_id=None if run_id is None else str(run_id), state="read", map=mapped, drawing=drawing, seconds=seconds,
                           shape=_shape_standing(map_standing, mapped))


async def _read_part_drawing(request: Request) -> PartDrawingRequest:
    """The request of a part to draw (ADR-0206), refused past `DRAWN_PART_LIMIT_BYTES` before more of it is read, whatever it
    declares, and only then parsed."""
    too_large = HTTPException(status_code=413, detail=f"A part stated in sizes is at most {DRAWN_PART_LIMIT_BYTES} bytes")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > DRAWN_PART_LIMIT_BYTES:
        raise too_large
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) > DRAWN_PART_LIMIT_BYTES:
            raise too_large
    try:
        return PartDrawingRequest.model_validate_json(bytes(received))
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_url=False, include_context=False, include_input=False)) from exc


def _drawing_words(found: StepRead, timeout_s: float) -> str:
    """Why a part was not drawn, as the page shows it: the tool's own sentence, or what stopped the drawing here."""
    if found.head.get("stopped") == "time":
        return f"Drawing this part took longer than {timeout_s:g} seconds, so it was stopped and nothing was drawn."
    if found.head.get("stopped") == "ended":
        return "This part could not be drawn: drawing it stopped before it finished."
    return str(found.head.get("problem") or "The part was not drawn").strip()[:STEP_WORDS_LIMIT].rstrip(".") + "."


SAME_PLACE_MM = 0.01  # how far a wall's, an edge's or a hole's centre may lie from the same one's in another reading of the part
SETUP_NOT_CARRIED = ("This part's file is not the drawing its design makes (it lies or is numbered another way), so what is set up on it "
                     "cannot be carried over to the part drawn again yet. Its sizes can be changed before anything is set up.")


def _same_names(held: dict[str, Any], drawn: dict[str, Any]) -> bool:
    """Whether two maps of one part name the same things the same way: every wall, edge and hole of one is in the other under its id,
    its centre within `SAME_PLACE_MM`. A setup names walls, edges and holes by these ids, so only then is a setup stated on one map
    stated on the other."""
    def places(part_map: dict[str, Any]) -> dict[str, list[float]]:
        found: dict[str, list[float]] = {}
        for wall in part_map.get("walls") or []:
            found[f"wall {wall.get('id')}"] = list(wall.get("centre_mm") or [])
            for kind in ("edges", "holes"):
                for item in wall.get(kind) or []:
                    found[f"{kind} {wall.get('id')} {item.get('id')}"] = list(item.get("centre_mm") or [])
        return found
    try:
        a, b = places(held), places(drawn)
        return set(a) == set(b) and all(len(a[key]) == 3 and len(b[key]) == 3 and max(abs(x - y) for x, y in zip(a[key], b[key])) <= SAME_PLACE_MM
                                        for key in a)
    except (AttributeError, TypeError):
        return False


def _nothing_set_up(setup: dict[str, Any]) -> bool:
    return not any(value for value in setup.values() if isinstance(value, (list, dict)))


def _resize_a_part(actor: str, request: Request, response: Response, change: dict[str, Any], setup: dict[str, Any],
                   part_map: dict[str, Any], held: dict[str, Any] | None = None) -> PartDrawingResponse:
    """A part drawn again at other named sizes with its setup carried over (ADR-0215; `studio_tool.py part-resize`, ADR-0213
    amendment 2). `change` is a `change_size` step's: `from`, the description the part was drawn from, `sizes`, the sizes changed, and
    `design`, the design with every size as it becomes. Answered as a drawing is, with the setup carried, everything that could not
    be carried and the design; `refused` in the tool's words. Recorded as a drawing's run. The setup is carried from the drawing the
    description makes: a part whose own file is another reading of it (a customer's file, matched) with something set up on it is
    refused with why, since the ids its setup names are not the drawing's (`_same_names`), unless `held` gives the motion that lays
    that file in the description's axes: the setup is then carried from the file onto the drawing by the proof's own pairing (ADR-0226
    amendment 1), and `change`'s sizes may be none, the part moved onto its own drawing alone."""
    if held is None and not _nothing_set_up(setup):
        before = draw_a_part(actor, request, Response(), PartDrawingRequest(description=change["from"]))
        if before.state != "drawn" or before.map is None or not _same_names(part_map, before.map):
            return PartDrawingResponse(run_id=None, state="refused", problem=SETUP_NOT_CARRIED, seconds=0.0)
    try:
        asked = {"description": change["from"], "sizes": change["sizes"], "setup": setup}
        if held is not None:
            asked["held"] = {"part_map": part_map, "motion": held}
        data = json.dumps(asked, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="The setup holds a number that is not finite") from exc
    if len(data) > PART_SETUP_LIMIT_BYTES:
        raise HTTPException(status_code=413, detail=f"A part's setup sent here is at most {PART_SETUP_LIMIT_BYTES} bytes")
    receipt = PartDrawingReceipt(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    live: LiveSolver = request.app.state.live
    try:
        with live.one_read_of(_email(request)):
            found = live.resize_part(data)
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except LiveRefused as exc:  # the cause may name a folder of this machine: it stays in the log, and the answer names none
        print(f"a part was not drawn again: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=PART_NOT_DRAWN) from exc
    if found.state == "unavailable":
        print(f"a part was not drawn again: {found.head.get('problem', 'no reason given')}", flush=True)
        run_id = _record(request, actor, receipt, error="the shape builder is not installed")
        raise HTTPException(status_code=503, detail=SHAPE_BUILDER_ABSENT, headers=_run_header(run_id))
    seconds = round(found.seconds, 3)
    head = found.head
    file = head.get("file_base64")
    if found.state != "drawn" or not isinstance(head.get("map"), dict) or not isinstance(file, str) or not isinstance(head.get("setup"), dict):
        words = _drawing_words(found, live.timeout_s)
        run_id = _record(request, actor, receipt, error=words)
        if run_id is not None:
            response.headers[RUN_ID_HEADER] = str(run_id)
        return PartDrawingResponse(run_id=None if run_id is None else str(run_id), state="refused", problem=words, seconds=seconds)
    walls = head["map"].get("walls") or []
    not_found = [entry for entry in head.get("not_found") or [] if isinstance(entry, dict)]
    run_id = _record(request, actor, receipt, response={
        "state": "drawn", "file_bytes": head.get("bytes"), "file_sha256": head.get("sha256"), "walls": len(walls),
        "holes": sum(len(wall.get("holes") or []) for wall in walls), "not_found": len(not_found), "seconds": seconds})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return PartDrawingResponse(run_id=None if run_id is None else str(run_id), state="drawn", description=head.get("description") or change["description"],
                               file_base64=file, bytes=head.get("bytes"), sha256=head.get("sha256"), map=head["map"],
                               drawing=head.get("drawing") if isinstance(head.get("drawing"), dict) else None, seconds=seconds,
                               features=head.get("features") if isinstance(head.get("features"), dict) else None,
                               setup=head["setup"], not_found=not_found, design=change.get("design"))


PART_REDRAWINGS = "/v1/part-redrawings"  # a part drawn from a description drawn again at other named sizes, its setup carried (ADR-0206 amendment 26)


async def _read_part_redrawing(request: Request) -> PartRedrawRequest:
    return await _read_with_a_map(request, PartRedrawRequest, "A part to draw again")


@app.post(PART_REDRAWINGS, response_model=PartDrawingResponse)
def draw_a_part_again(actor: Actor, request: Request, response: Response,
                      problem: Annotated[PartRedrawRequest, Depends(_read_part_redrawing)]) -> PartDrawingResponse:
    """A part drawn again at other named sizes on the page's own word (ADR-0206 amendment 26), as a `change_size` step's drawing is
    (ADR-0215, `_resize_a_part`): the description the part was drawn from, the sizes that change, the map and the setup the page
    holds. No model is called and no plan is made: the page asks when a rule in code says the drawing follows the setup (the gap
    between sheets bonded face to face, which is half their layups and the adhesive). Answered as that drawing is, with the setup
    carried over, everything of it that could not be carried, and the design with every size as drawn. A size the description does
    not hold is a 422; the tool's own refusals (a size that draws no part) are answered `refused` in its words."""
    own = problem.description.get("sizes")
    if not isinstance(own, dict) or any(name not in own for name in problem.sizes):
        raise HTTPException(status_code=422, detail="Each size to change is a named size of the description the part was drawn from")
    if any(not math.isfinite(value) for value in problem.sizes.values()):
        raise HTTPException(status_code=422, detail="Each size to change is a finite number")
    sizes = {**own, **problem.sizes}
    change = {"from": problem.description, "sizes": dict(problem.sizes), "design": {"id": problem.design, "sizes": sizes},
              "description": {**problem.description, "sizes": sizes}}
    held = None if problem.motion is None else problem.motion.model_dump()
    return _resize_a_part(actor, request, response, change, problem.setup, problem.part_map, held=held)


@app.post(PART_DRAWINGS, response_model=PartDrawingResponse)
def draw_a_part(actor: Actor, request: Request, response: Response,
                problem: Annotated[PartDrawingRequest, Depends(_read_part_drawing)]) -> PartDrawingResponse:
    """A part stated in sizes drawn as the file the part flow reads (ADR-0206). The body is JSON: `description`, an
    `anisotropy.drawn-part.v1`: a flat panel's length and width and its round holes, each by its diameter and its centre, in
    millimetres; or an `anisotropy.drawn-part.v2`: named sizes and building moves, sheets of any outline with their cutouts
    (ADR-0213), answered with `features` too, what each move became in the map. The fea package reads the description strictly, draws
    the part with its geometry kernel in a process of its own, writes it as a STEP file and reads that file into a part map exactly as
    `/v1/part-maps` reads a file brought in (and a v2 part is checked against that reading before it is answered). The
    answer is the file (base64), its map and the drawing beside it, so a part from sizes is from here on a part from a file; or
    `refused` with what cannot be drawn. No model is called, nothing is defaulted and nothing is kept: the file is gone from this
    machine once answered. The run record holds the description's size and SHA-256 and, for a part drawn, the file's size and SHA-256
    and how many walls and holes were read from it; for one refused, the sentence that says why. 413 past the size a description may
    have, 429 when the readers stay busy or the signed-in person has a file being read already, 503 when none can run or Gmsh is not
    installed. A drawing that outlasts the time allowed is stopped and answered as a refusal."""
    try:
        data = json.dumps(problem.description, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="The description holds a number that is not finite") from exc
    receipt = PartDrawingReceipt(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    live: LiveSolver = request.app.state.live
    try:
        with live.one_read_of(_email(request)):
            found = live.draw_part(data)
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except LiveRefused as exc:  # the cause may name a folder of this machine: it stays in the log, and the answer names none
        print(f"a part was not drawn: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=PART_NOT_DRAWN) from exc
    if found.state == "unavailable":
        print(f"a part was not drawn: {found.head.get('problem', 'no reason given')}", flush=True)
        run_id = _record(request, actor, receipt, error="the shape builder is not installed")
        raise HTTPException(status_code=503, detail=SHAPE_BUILDER_ABSENT, headers=_run_header(run_id))
    seconds = round(found.seconds, 3)
    head = found.head
    file = head.get("file_base64")
    if found.state != "drawn" or not isinstance(head.get("map"), dict) or not isinstance(file, str):
        words = _drawing_words(found, live.timeout_s)
        run_id = _record(request, actor, receipt, error=words)
        if run_id is not None:
            response.headers[RUN_ID_HEADER] = str(run_id)
        return PartDrawingResponse(run_id=None if run_id is None else str(run_id), state="refused", problem=words, seconds=seconds)
    mapped = head["map"]
    walls = mapped.get("walls") or []
    drawing = head.get("drawing") if isinstance(head.get("drawing"), dict) else None
    run_id = _record(request, actor, receipt, response={
        "state": "drawn", "file_bytes": head.get("bytes"), "file_sha256": head.get("sha256"), "walls": len(walls),
        "holes": sum(len(wall.get("holes") or []) for wall in walls), "seconds": seconds})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    described = head.get("description") or problem.description
    features = head.get("features") if isinstance(head.get("features"), dict) else None
    # A v1 panel is judged by its sizes, as before; building moves (ADR-0213) by the map read from their file, as any part brought in.
    shape = _shape_standing(map_standing, mapped) if features is not None else _shape_standing(drawn_standing, described)
    return PartDrawingResponse(run_id=None if run_id is None else str(run_id), state="drawn", description=head.get("description"),
                               file_base64=file, bytes=head.get("bytes"), sha256=head.get("sha256"), map=mapped, drawing=drawing,
                               seconds=seconds, shape=shape, features=features)


async def _read_part_setup(request: Request) -> PartSetupRequest:
    """The request of a part's setup checked against its part map (ADR-0168), refused past `PART_SETUP_LIMIT_BYTES` before more of it
    is read, whatever the request declares, and only then parsed."""
    return await _read_with_a_map(request, PartSetupRequest, "A part's setup with its part map")


async def _read_with_a_map(request: Request, model, what: str):
    """A request that carries a part map (a setup's check, ADR-0168; a part's plan and its approval, ADR-0171), refused past
    `PART_SETUP_LIMIT_BYTES` before more of it is read, whatever it declares, and only then parsed as `model`."""
    too_large = HTTPException(status_code=413, detail=f"{what} is at most {PART_SETUP_LIMIT_BYTES} bytes")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > PART_SETUP_LIMIT_BYTES:
        raise too_large
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) > PART_SETUP_LIMIT_BYTES:
            raise too_large
    try:
        read = model.model_validate_json(bytes(received))
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_url=False, include_context=False, include_input=False)) from exc
    # the part this call is made on, for the account of a request's statement (`_request_output`, ADR-0206 amendment 3)
    request.state.part_map = getattr(read, "part_map", None)
    return read


@app.post(PART_SETUPS, response_model=PartSetupResponse)
def check_part_setup(actor: Actor, request: Request, response: Response,
                     problem: Annotated[PartSetupRequest, Depends(_read_part_setup)]) -> PartSetupResponse:
    """A part's setup checked against its part map (ADR-0168). The body is JSON: `part_map`, the map as `/v1/part-maps` answered it, and
    `setup`, the regions with their layups, the supports, the loads and the criterion stated on it (`anisotropy.part-setup.v1`). The fea
    package checks them in a process of its own, as a part's file is read (`LiveSolver.check_part_setup`), and answers `ready` or
    `incomplete` with the check (every problem with where it is, and the engine's numbers: each region's thickness, in-plane constants
    and mass per area, each wall's mass), or `refused` with the sentence that says why the map or the setup is not one. Nothing is kept
    or changed. The run record holds the request's size and SHA-256 and, for a setup checked, its state and the counts of regions, walls
    and problems; for one refused, the sentence. 413 past the size a request may have, 422 for a body that is not the two objects, 429
    when the checkers stay busy or the signed-in person has a file or a setup being read already, 503 when none can run. A check that
    outlasts the time allowed is stopped and answered as a refusal."""
    try:  # the request as the checker reads it: JSON with no number that is not finite, which the check would refuse in any case
        data = json.dumps({"part_map": problem.part_map, "setup": problem.setup}, ensure_ascii=False, allow_nan=False,
                          separators=(",", ":")).encode("utf-8")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="The part map or the setup holds a number that is not finite") from exc
    receipt = PartSetupReceipt(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    live: LiveSolver = request.app.state.live
    try:
        with live.one_read_of(_email(request)):
            found = live.check_part_setup(data)
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=SETUP_BUSY) from exc
    except LiveRefused as exc:  # the cause may name a folder of this machine: it stays in the log, and the answer names none
        print(f"a part setup was not checked: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=SETUP_NOT_CHECKED) from exc
    seconds = round(found.seconds, 3)
    check = found.head.get("check")
    if found.state not in ("ready", "incomplete") or not isinstance(check, dict):
        if found.head.get("stopped") == "time":
            words = f"Checking this setup took longer than {live.timeout_s:g} seconds, so it was stopped."
        elif found.head.get("stopped") == "ended":
            words = "This setup could not be checked: the check stopped before it finished."
        else:
            words = str(found.head.get("problem") or "The setup was not checked").strip()[:STEP_WORDS_LIMIT].rstrip(".") + "."
        run_id = _record(request, actor, receipt, error=words)
        if run_id is not None:
            response.headers[RUN_ID_HEADER] = str(run_id)
        return PartSetupResponse(run_id=None if run_id is None else str(run_id), state="refused", problem=words, seconds=seconds)
    run_id = _record(request, actor, receipt, response={
        "state": found.state, "regions": len(check.get("regions") or []), "walls": len(check.get("walls") or []),
        "problems": len(check.get("problems") or []), "seconds": seconds})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return PartSetupResponse(run_id=None if run_id is None else str(run_id), state=found.state, check=check, seconds=seconds)


def _part_read_as(word: str, actor: Actor, request: Request, response: Response, problem: PartSetupRequest,
                  without: str | None = None) -> dict[str, Any]:
    """A part's model read as what another engine takes, `plate` or `joint` (ADR-0206 amendments 13 and 18): the setup checked in a
    process of the fea package's own, and what the check answers under that word, as the answer's fields. `without`: the reason said
    when a ready setup's check holds nothing under the word."""
    try:
        data = json.dumps({"part_map": problem.part_map, "setup": problem.setup}, ensure_ascii=False, allow_nan=False,
                          separators=(",", ":")).encode("utf-8")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="The part map or the setup holds a number that is not finite") from exc
    receipt = PartSetupReceipt(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    live: LiveSolver = request.app.state.live
    try:
        with live.one_read_of(_email(request)):
            found = live.check_part_setup(data)
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=SETUP_BUSY) from exc
    except LiveRefused as exc:  # the cause may name a folder of this machine: it stays in the log, and the answer names none
        print(f"a part was not read as a {word}: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=SETUP_NOT_CHECKED) from exc
    seconds = round(found.seconds, 3)
    check, read = found.head.get("check"), found.head.get(word)
    answer: dict[str, Any]
    if found.state == "incomplete" and isinstance(check, dict):
        answer = {"state": "incomplete", "check": check}
    elif found.state == "ready" and isinstance(read, dict) and read.get("is") is True and isinstance(read.get("values"), dict):
        answer = {"state": word, "values": read["values"]}
    elif found.state == "ready" and isinstance(read, dict) and read.get("is") is False:
        answer = {"state": f"no {word}", "reasons": [str(reason) for reason in read.get("reasons") or []]}
    elif found.state == "ready" and read is None and without is not None:
        answer = {"state": f"no {word}", "reasons": [without]}
    else:
        if found.head.get("stopped") == "time":
            words = f"Checking this setup took longer than {live.timeout_s:g} seconds, so it was stopped."
        elif found.head.get("stopped") == "ended" or found.state == "ready":
            words = f"This setup could not be read as a {word}: the check stopped before it finished."
        else:
            words = str(found.head.get("problem") or "The setup was not checked").strip()[:STEP_WORDS_LIMIT].rstrip(".") + "."
        run_id = _record(request, actor, receipt, error=words)
        if run_id is not None:
            response.headers[RUN_ID_HEADER] = str(run_id)
        return {"run_id": None if run_id is None else str(run_id), "state": "refused", "problem": words, "seconds": seconds}
    left_out = [str(words) for words in (read or {}).get("left_out") or []] if isinstance(read, dict) else []
    run_id = _record(request, actor, receipt, response={"state": answer["state"], "reasons": len(answer.get("reasons") or []), "seconds": seconds})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return {"run_id": None if run_id is None else str(run_id), "left_out": left_out, "seconds": seconds, **answer}


@app.post(PART_PLATES, response_model=PartPlateResponse)
def part_as_plate(actor: Actor, request: Request, response: Response,
                  problem: Annotated[PartSetupRequest, Depends(_read_part_setup)]) -> PartPlateResponse:
    """A part's model as the plate the plate engine takes (ADR-0206 amendment 13), from `part_map` and `setup` as `/v1/part-setups`
    takes them. The fea package checks the setup in a process of its own, exactly as that route does (`LiveSolver.check_part_setup`),
    and reads a ready one as a plate (`part_as_plate.plate_of`): one flat rectangular wall along x and y with its layup, supports and
    loads in the plate's own words. Answered `plate` with the values a plate's run takes (`POST /v1/coupon-jobs`), `no plate` with the
    reasons, `incomplete` with the check, or `refused` with the sentence. Nothing is solved, kept or changed; the run record holds the
    request's size and SHA-256 and the state. 413, 422, 429 and 503 as for `/v1/part-setups`."""
    return PartPlateResponse(**_part_read_as("plate", actor, request, response, problem))


PART_JOINTS = "/v1/part-joints"  # a part's model as the joint the hand calculation takes, or why it is none, answered and not kept (ADR-0206 amendment 18)
NO_BOND = "The setup bonds no walls to each other, and a joint worked by hand is two walls bonded through an adhesive."


@app.post(PART_JOINTS, response_model=PartJointResponse)
def part_as_joint(actor: Actor, request: Request, response: Response,
                  problem: Annotated[PartSetupRequest, Depends(_read_part_setup)]) -> PartJointResponse:
    """A part's model as the bonded joint the hand calculation takes (ADR-0206 amendment 18), from `part_map` and `setup` as
    `/v1/part-setups` takes them. The fea package checks the setup in a process of its own, exactly as that route does, and reads a
    ready one that bonds walls as a joint (`part_as_joint.joint_of`): two walls bonded through an adhesive along a lap and pulled
    along it. Answered `joint` with the table `/v1/joints/analyze` takes, `no joint` with the reasons, `incomplete` with the check, or
    `refused` with the sentence. Nothing is solved, kept or changed; the run record holds the request's size and SHA-256 and the
    state. 413, 422, 429 and 503 as for `/v1/part-setups`."""
    bonds = isinstance(problem.setup.get("connections"), list) and bool(problem.setup["connections"])
    # a setup that bonds nothing is told so; one that does and comes back with no joint beside its check was not read to the end
    return PartJointResponse(**_part_read_as("joint", actor, request, response, problem, without=None if bonds else NO_BOND))


async def _read_part_match(request: Request) -> PartMatchRequest:
    """The request of a read part to hold against the library (ADR-0215), held to the size a setup's check is held to."""
    return await _read_with_a_map(request, PartMatchRequest, "A part map")


MOST_MATCHED = 64  # the designs one part is held against: the tool's own limit (`studio_tool.MOST_DESIGNS`)


@app.post(PART_MATCHES, response_model=PartMatchResponse)
def match_a_part(actor: Actor, request: Request, response: Response,
                 problem: Annotated[PartMatchRequest, Depends(_read_part_match)]) -> PartMatchResponse:
    """The library design a read part is (ADR-0215). The body is JSON: `part_map`, the map as `/v1/part-maps` answered it. The part
    is held against the designs the requester may see (ADR-0214), the closest by `find_designs` first: the fea package, in
    a process of its own, fits each design's named sizes to the map (a flat sheet's by algebra, any other design's by drawing it),
    draws the first that fit at those sizes and compares each drawing's map with the part's (`studio_tool.py part-match`). Answered `matched` with the first design whose drawing is this
    part, its named sizes as the part has them and the description that draws it. When none is, the part is rebuilt from its own file
    as named sizes and drawn again (ADR-0226): `matched` with that rebuild (`source` file, its design `rebuilt_part.REBUILT_DESIGN`, every
    size read off the file), or `none` with `why_not`, why it was not. No model is called and nothing is kept:
    the answer is a proposal the page shows for the engineer to accept. The run record holds the request's size and SHA-256, the
    state, the design matched and how many were held. 413 and 422 as for `/v1/part-setups`, 429 when the readers stay busy, 503 when
    none can run or Gmsh is not installed."""
    try:
        found = design_library.designs(engine=_designs_engine(request), actor=actor, user_email=getattr(request.state, "user_email", None))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    try:  # the closest first (ADR-0214: the map's kind and wall count, then its sizes); the rest after, since fitting one is cheap
        closest = [entry["design"] for entry in design_find.find_designs(
            part_map=problem.part_map, engine=_designs_engine(request), actor=actor, user_email=getattr(request.state, "user_email", None),
            limit=design_find.MOST_FOUND)]
    except ValueError:
        closest = []  # a map the finder does not read is still held: the fit says what it cannot read
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    rank = {design_id: n for n, design_id in enumerate(closest)}
    found = sorted(found, key=lambda design: rank.get(design["id"], len(rank)))  # a stable sort: the library's order among the rest
    held = found[:MOST_MATCHED]  # designs of any moves: one of several walls is fitted by drawing it (`part_fit.fit_drawn`)
    try:
        # with no design of the library the part is, it is rebuilt as its own named sizes (ADR-0226): asked always, done only then
        data = json.dumps({"part_map": problem.part_map, "designs": [{"id": design["id"], "description": design["recipe"]} for design in held],
                           "rebuild": True}, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="The part map holds a number that is not finite") from exc
    receipt = PartSetupReceipt(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    live: LiveSolver = request.app.state.live
    try:
        with live.one_read_of(_email(request)):
            answered = live.match_part(data)
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except LiveRefused as exc:  # the cause may name a folder of this machine: it stays in the log, and the answer names none
        print(f"a part was not held against the library: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=PART_NOT_DRAWN) from exc
    if answered.state == "unavailable":
        print(f"a part was not held against the library: {answered.head.get('problem', 'no reason given')}", flush=True)
        run_id = _record(request, actor, receipt, error="the shape builder is not installed")
        raise HTTPException(status_code=503, detail=SHAPE_BUILDER_ABSENT, headers=_run_header(run_id))
    seconds = round(answered.seconds, 3)
    matches = answered.head.get("matches")
    if answered.state != "matched" or not isinstance(matches, list):
        if answered.head.get("stopped") == "time":
            words = f"Holding this part against the library took longer than {live.timeout_s:g} seconds, so it was stopped."
        elif answered.head.get("stopped") == "ended" or answered.state == "matched":
            words = "This part could not be held against the library: it stopped before it finished."
        else:
            words = str(answered.head.get("problem") or "The part was not held against the library").strip()[:STEP_WORDS_LIMIT].rstrip(".") + "."
        run_id = _record(request, actor, receipt, error=words)
        if run_id is not None:
            response.headers[RUN_ID_HEADER] = str(run_id)
        return PartMatchResponse(run_id=None if run_id is None else str(run_id), state="refused", problem=words, held=len(held), seconds=seconds)
    by_id = {design["id"]: design for design in held}
    match = None
    for entry in matches:  # the first design, in the order held, whose drawing at the fitted sizes is this part
        design = by_id.get(entry.get("id")) if isinstance(entry, dict) else None
        sizes, drawn = (entry.get("sizes"), entry.get("description")) if isinstance(entry, dict) else (None, None)
        if design is None or entry.get("changeable") is not True or not isinstance(sizes, dict) or not isinstance(drawn, dict):
            continue
        if any(not isinstance(sizes.get(size["name"]), (int, float)) for size in design["sizes"]):
            continue
        measured = set(entry.get("measured") or [])
        match = {"design": design["id"], "name": design["name"], "kind": design["kind"], "drawn": drawn, "motion": _motion(entry.get("motion")),
                 "sizes": [{"name": size["name"], "role": size["role"], "value": float(sizes[size["name"]]), "unit": size["unit"],
                            "measured": size["name"] in measured} for size in design["sizes"]]}
        break
    why_not: list[str] = []
    if match is None:
        match, why_not = _rebuilt_match(answered.head.get("rebuilt"), problem.part_map)
    state = "none" if match is None else "matched"
    run_id = _record(request, actor, receipt, response={"state": state, "design": None if match is None else match["design"], "held": len(held),
                                                         "seconds": seconds})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return PartMatchResponse(run_id=None if run_id is None else str(run_id), state=state, match=match, held=len(held), seconds=seconds, why_not=why_not)


def _rebuilt_match(rebuilt: Any, part_map: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """A part no library design is, rebuilt from its own file (ADR-0226) as the fea package answered it: a match whose design is the
    part itself (`rebuilt_part.REBUILT_DESIGN`), every size read off the file and said in words from its name; or None, with the
    sentences that say why the part was not rebuilt. A size whose name the grammar does not hold is no match: it could not be said."""
    if not isinstance(rebuilt, dict):
        return None, []
    reasons = [str(r).strip()[:STEP_WORDS_LIMIT] for r in rebuilt.get("why_not") or [] if isinstance(r, str) and r.strip()][:MOST_REBUILT_REASONS]
    sizes, drawn = rebuilt.get("sizes"), rebuilt.get("description")
    if rebuilt.get("rebuilt") is not True or not isinstance(sizes, list) or not isinstance(drawn, dict):
        return None, reasons
    names = [size.get("name") for size in sizes if isinstance(size, dict)]
    values = {size.get("name"): size.get("value") for size in sizes if isinstance(size, dict)}
    design = rebuilt_part.rebuilt_design(names)
    if (design is None or len(names) != len(sizes) or set(names) != set(drawn.get("sizes") or {})
            or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values.values())):
        return None, ["The part's rebuilt sizes could not be read"]
    kind = part_map.get("kind")
    kind = kind.get("is") if isinstance(kind, dict) else kind
    notes = [str(n).strip()[:STEP_WORDS_LIMIT] for n in rebuilt.get("notes") or [] if isinstance(n, str) and n.strip()][:MOST_REBUILT_REASONS]
    shelf = _shelf_words(drawn)
    if shelf and len(notes) < MOST_REBUILT_REASONS:
        notes.append(shelf)
    return {"design": rebuilt_part.REBUILT_DESIGN, "name": rebuilt_part.NAME, "kind": kind if isinstance(kind, str) and kind else "plate",
            "drawn": drawn, "source": "file", "notes": notes, "motion": _motion(rebuilt.get("motion")),
            "sizes": [{"name": size["name"], "role": size["role"], "value": float(values[size["name"]]), "unit": size["unit"], "measured": True}
                      for size in design["sizes"]]}, []


def _shelf_words(drawn: dict[str, Any]) -> str | None:
    """What the airfoil shelf says of a rebuilt part's outline when it is a NACA airfoil the shelf holds (ADR-0218, ADR-0226 amendment
    3): the outline named by its digits is the shelf's entry of that name. The public shelf only: a rebuild asks no database."""
    digits = rebuilt_part.naca_digits(drawn)  # its digits, or the three numbers they stand for (ADR-0226 amendment 14)
    if digits is None:
        return None
    entry = airfoil_library.by_name(f"NACA {digits}")
    return entry["means"] if entry and isinstance(entry.get("means"), str) else None


def _motion(found: Any) -> dict[str, Any] | None:
    """The motion that lays a part's file in its description's axes (ADR-0226 amendment 1) as the fea package answered it, or None
    when it is not a 3 x 3 rotation and a shift of finite numbers: the part then stays its own file when its sizes are taken."""
    if not isinstance(found, dict):
        return None
    rotation, shift = found.get("rotation"), found.get("shift_mm")
    numbers = lambda row: isinstance(row, list) and len(row) == 3 and all(  # noqa: E731
        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in row)
    if not isinstance(rotation, list) or len(rotation) != 3 or not all(numbers(row) for row in rotation) or not numbers(shift):
        return None
    return {"rotation": [[float(v) for v in row] for row in rotation], "shift_mm": [float(v) for v in shift]}


async def _read_part_reading(request: Request) -> PartReadingRequest:
    """The request of a part's whole model to read (ADR-0186), held to the size a setup's check is held to."""
    return await _read_with_a_map(request, PartReadingRequest, "A part's setup with its part map")


@app.post(PART_READINGS, response_model=PartReadingResponse)
def read_part_model(actor: Actor, request: Request, response: Response,
                    problem: Annotated[PartReadingRequest, Depends(_read_part_reading)]) -> PartReadingResponse:
    """A part's whole model read at once (ADR-0186), the FEA agent's first look before it acts: the shape, the layups, the supports and
    loads with their sums and whether the part can still move as a rigid body, the mesh a solve will make and where it is too coarse,
    and what is missing, from `part_map` and `setup` as `/v1/part-setups` takes them and optionally `element_size_mm`. Read by the fea
    package in a process of its own, as a setup is checked (`LiveSolver.read_part_model`), and answered `read` with the reading or
    `refused` with the sentence that says why. Nothing is kept or changed; the run record holds the request's size and SHA-256 and the
    reading's state and counts, or the refusal's sentence. 413, 422, 429 and 503 as for `/v1/part-setups`."""
    body: dict[str, Any] = {"part_map": problem.part_map, "setup": problem.setup}
    if problem.element_size_mm is not None:
        body["element_size_mm"] = problem.element_size_mm
    try:
        data = json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="The part map or the setup holds a number that is not finite") from exc
    receipt = PartSetupReceipt(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    live: LiveSolver = request.app.state.live
    try:
        with live.one_read_of(_email(request)):
            found = live.read_part_model(data)
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=SETUP_BUSY) from exc
    except LiveRefused as exc:  # the cause may name a folder of this machine: it stays in the log, and the answer names none
        print(f"a part's model was not read: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=SETUP_NOT_CHECKED) from exc
    seconds = round(found.seconds, 3)
    reading = found.head.get("reading")
    if found.state != "read" or not isinstance(reading, dict):
        if found.head.get("stopped") == "time":
            words = f"Reading this model took longer than {live.timeout_s:g} seconds, so it was stopped."
        elif found.head.get("stopped") == "ended":
            words = "This model could not be read: the reading stopped before it finished."
        else:
            words = str(found.head.get("problem") or "The model was not read").strip()[:STEP_WORDS_LIMIT].rstrip(".") + "."
        run_id = _record(request, actor, receipt, error=words)
        if run_id is not None:
            response.headers[RUN_ID_HEADER] = str(run_id)
        return PartReadingResponse(run_id=None if run_id is None else str(run_id), state="refused", problem=words, seconds=seconds)
    missing = reading.get("missing") or {}
    # the FEA agent's rules for the part's situations, and the Layup agent's for a layup that is not balanced or not symmetric
    situations = [*(reading.get("situations") or []), *_layup_situations(reading)]
    reading = {**reading, "situations": situations, "skills": _skills_on(situations)}
    run_id = _record(request, actor, receipt, response={
        "state": "read", "setup": reading.get("state"), "walls": len((reading.get("shape") or {}).get("walls") or []),
        "stops": len(missing.get("stops_the_solve") or []), "to_say": len(missing.get("to_say") or []), "seconds": seconds})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return PartReadingResponse(run_id=None if run_id is None else str(run_id), state="read", reading=reading, seconds=seconds)


# ----------------------------------------------------------------------------- a part's solve, as a job (ADR-0170)

PART_SOLVE_STATES = {"queued": "queued", "running": "running", "done": "done", "refused": "failed", "stopped": "stopped"}  # the jobs
# table's states as a part's solve is answered in them: a run its tool refused has `failed`, with the sentence that says why
PART_RESULT = "part_result"  # the key the solve's tool lists its part-result under (anisotropy_fea.part_job.OUTPUT_KEY)
PART_RESULT_EARLY = PART_EARLY_KEY  # the key its progress lists the answer under before its second solver's check ends (EARLY_KEY)
PART_SOLVE_STOPPED = "The solve stopped before it finished. Try again in a minute; if it keeps stopping, contact us."
PART_SOLVE_UNREAD = "The solve's result could not be read right now. Try again in a minute."
PART_SOLVE_NOT_STARTED = "The solve could not be started right now. Try again in a minute."
PART_MODEL_KEYS = {"abaqus": "abaqus_model", "ansys": "ansys_model"}  # the part job's model files among its outputs (ADR-0180)
PART_MODEL_NAMES = {"abaqus": "part-abaqus.inp", "ansys": "part-ansys.cdb"}  # as `anisotropy_fea.part_files` names them
PART_MODEL_GONE = "This solve kept no model file. Solve the part again to get one."
PART_FIELD_KEY = "result_field"  # the part job's result field among its outputs (anisotropy_fea.part_field.OUTPUT_KEY, ADR-0223)
PART_SAMPLE_FIELD_KEY = "result_field_sample_{n}"  # a study's sample's field (anisotropy_fea.part_size_study.FIELD_KEY, ADR-0224)
PART_FIELD_GONE = "This solve kept no values by element. Solve the part again to see them."
PART_SOLVE_TOO_LARGE = (f"A part's solve takes a STEP file of at most {STEP_LIMIT_BYTES} bytes, and its part map with its setup of at most "
                        f"{PART_SETUP_LIMIT_BYTES} bytes")
NO_SUCH_RESULTS = "These results are no longer available. Run the analysis again from your project."  # as for any job not the requester's
# A part's layup design (ADR-0174), in the solve's words where it is answered as the solve is
PART_DESIGN_KEY = "part_design"  # the key the design's tool lists its answer under (anisotropy_fea.part_design.OUTPUT_KEY)
PART_DESIGN_STOPPED = "The design stopped before it finished. Try again in a minute; if it keeps stopping, contact us."
PART_DESIGN_UNREAD = "The design's result could not be read right now. Try again in a minute."
PART_DESIGN_NOT_STARTED = "The design could not be started right now. Try again in a minute."
PART_DESIGN_TOO_LARGE = (f"A part's layup design takes a STEP file of at most {STEP_LIMIT_BYTES} bytes, and its part map with its setup of "
                         f"at most {PART_SETUP_LIMIT_BYTES} bytes")
DESIGN_REFUSED = "design refused"  # a 422's state when the setup is ready and the design is not one the fea package's reader reads
DESIGN_NOT_READ = "The design could not be read here"  # a 503: the setup's check answered with no reading of the design
# A repair on a wall of a part (ADR-0176), in the design's words where it is answered as the design is
PART_REPAIR_KEY = "part_repair"  # the key the repair's tool lists its answer under (anisotropy_fea.part_repair.OUTPUT_KEY)
PART_REPAIR_STOPPED = "The repair stopped before it finished. Try again in a minute; if it keeps stopping, contact us."
PART_REPAIR_UNREAD = "The repair's result could not be read right now. Try again in a minute."
PART_REPAIR_NOT_STARTED = "The repair could not be started right now. Try again in a minute."
PART_REPAIR_TOO_LARGE = (f"A repair on a part takes a STEP file of at most {STEP_LIMIT_BYTES} bytes, and its part map with its setup and "
                         f"the repair of at most {PART_SETUP_LIMIT_BYTES} bytes")
PART_REPAIR_REFUSED = "repair refused"  # (its own name: REPAIR_REFUSED below is a tool's exit code, and once shadowed this state)
# a 422's state when the setup is ready and the repair is not one the fea package's reader reads
REPAIR_NOT_READ = "The repair could not be read here"  # a 503: the setup's check answered with no reading of the repair
# A damaged part and its patch (ADR-0237), in the repair's words where it is answered as the repair is
PART_DAMAGE_KEY = "part_damage"  # the key the damaged part's tool lists its answer under (anisotropy_fea.damaged_part.OUTPUT_KEY)
PART_DAMAGE_FIELD_KEY = "field_{state}"  # and each state's values by element (FIELD_KEY)
PART_DAMAGE_STOPPED = "The run stopped before it finished. Try again in a minute; if it keeps stopping, contact us."
PART_DAMAGE_UNREAD = "The damaged part's result could not be read right now. Try again in a minute."
PART_DAMAGE_NOT_STARTED = "The run could not be started right now. Try again in a minute."
PART_DAMAGE_TOO_LARGE = (f"A damaged part takes a STEP file of at most {STEP_LIMIT_BYTES} bytes, and its part map with its setup and the "
                         f"damage of at most {PART_SETUP_LIMIT_BYTES} bytes")
PART_DAMAGE_REFUSED = "damage refused"  # a 422's state when the setup is ready and the damage or the patch is not one the reader reads
PART_DAMAGE_FIELD_GONE = "This run kept no values by element for that state. Run it again to see them."
PART_DAMAGE_MODEL_GONE = "This run kept no such file. Work the damage again to get one."
DAMAGE_NOT_READ = "The damage could not be read here"  # a 503: the setup's check answered with no reading of the damage


async def _read_part_job(request: Request, model: type[PartJobRequest], too_large_words: str) -> PartJobRequest:
    """The request of a part's solve or layup design (ADR-0170, ADR-0174), refused past `PART_SOLVE_BODY_LIMIT` before more of it is
    read, whatever the request declares, and only then parsed; then held to the STEP file's own limit, as `/v1/part-maps` holds it."""
    too_large = HTTPException(status_code=413, detail=too_large_words)
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > PART_SOLVE_BODY_LIMIT:
        raise too_large
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) > PART_SOLVE_BODY_LIMIT:
            raise too_large
    try:
        problem = model.model_validate_json(bytes(received))
    except ValidationError as exc:
        if any(error.get("type") == "string_too_long" and error.get("loc") == ("file_base64",) for error in exc.errors()):
            raise too_large from exc
        raise RequestValidationError(exc.errors(include_url=False, include_context=False, include_input=False)) from exc
    if len(problem.file_bytes()) > STEP_LIMIT_BYTES:
        raise too_large
    return problem


async def _read_part_solve(request: Request) -> PartSolveRequest:
    return await _read_part_job(request, PartSolveRequest, PART_SOLVE_TOO_LARGE)


async def _read_part_design(request: Request) -> PartDesignRequest:
    return await _read_part_job(request, PartDesignRequest, PART_DESIGN_TOO_LARGE)


async def _read_part_repair(request: Request) -> PartRepairRequest:
    return await _read_part_job(request, PartRepairRequest, PART_REPAIR_TOO_LARGE)


async def _read_part_damage(request: Request) -> PartDamageRequest:
    return await _read_part_job(request, PartDamageRequest, PART_DAMAGE_TOO_LARGE)


def _part_job_of(request: Request, jobs: CouponJobs, job_id: uuid.UUID, kind: Callable[[Job], bool]) -> Job:
    """A part's job of that kind by its id when it is the requester's; 404 in the same words as for none, any other job included
    (ADR-0104)."""
    job = _known_job(request, jobs, job_id)
    if not kind(job):
        raise HTTPException(status_code=404, detail=NO_SUCH_RESULTS)
    return job


def _part_solve_job(request: Request, jobs: CouponJobs, job_id: uuid.UUID) -> Job:
    return _part_job_of(request, jobs, job_id, is_part_solve)


def _part_design_job(request: Request, jobs: CouponJobs, job_id: uuid.UUID) -> Job:
    return _part_job_of(request, jobs, job_id, is_part_design)


def _part_repair_job(request: Request, jobs: CouponJobs, job_id: uuid.UUID) -> Job:
    return _part_job_of(request, jobs, job_id, is_part_repair)


def _part_damage_job(request: Request, jobs: CouponJobs, job_id: uuid.UUID) -> Job:
    return _part_job_of(request, jobs, job_id, is_part_damage)


def _layup_situations(reading: dict[str, Any]) -> list[str]:
    """The Layup agent's situations of a part's reading (ADR-0210 amendment 1): a region's layup not balanced, or not symmetric, as the
    reading's `regions` say it."""
    regions = (reading.get("regions") or {}).get("regions") or []
    found = {name for region in regions if isinstance(region, dict)
             for name, fact in (("unbalanced", "balanced"), ("unsymmetric", "symmetric")) if region.get(fact) is False}
    return [name for name in ("unbalanced", "unsymmetric") if name in found]


SKILLED_ON_A_PART = ("fea", "layup")  # the agents whose skills load on a part's reading or standing, in this order (ADR-0210 amendment 1)


def _skills_on(situations: Any) -> list[dict[str, str]]:
    """The skills that load on the situations a reading or a standing names (ADR-0186 amendment 2): the FEA agent's, then the Layup
    agent's (a wall thick for a shell, ADR-0210 amendment 1), each its name, when it loads and what it says. Situations that are not a
    list of words bring none."""
    if not isinstance(situations, list) or not all(isinstance(s, str) for s in situations):
        return []
    return [skill for agent in SKILLED_ON_A_PART for skill in specialists.skills_for(agent, situations)]


def _part_job_output(jobs: CouponJobs, job: Job, *, key: str, stopped: str, unread: str, output: type[PartSolveOutput]) -> PartSolveOutput:
    """A part's solve or design as it stands, and once done its answer (the part-result, or the design), read here from the job's file
    (the disk or the store)."""
    with jobs.lock:
        state, outcome, progress = job.state, dict(job.outcome or {}), dict(job.progress() or {})
    message, result, problem, early = None, None, None, None
    if state == "queued":
        message = progress.get("message")
    elif state == "running" and PART_RESULT_EARLY in (progress.get("outputs") or {}):  # the answer before its second solver's check
        # ends (ADR-0170 amendment 3); a file not there yet, or not whole, is no early answer, and the next look asks again
        try:
            found = json.loads(jobs.output_file(job, PART_RESULT_EARLY).read_text(encoding="utf-8"))
            early = found if isinstance(found, dict) else None
        except (KeyError, OSError, ValueError, PermissionError):
            early = None
    elif state == "refused":
        message = problem = outcome.get("message")  # the tool's own sentence: what the request, the setup or the part does not allow
    elif state == "stopped":
        print(f"{job.inputs.get('kind')} {job.id} stopped: {outcome.get('message')}", flush=True)
        message = stopped
    elif state == "done":
        message = outcome.get("message")
        try:
            result = json.loads(jobs.output_file(job, key).read_text(encoding="utf-8"))
        except (KeyError, OSError, ValueError, PermissionError) as exc:
            print(f"{job.inputs.get('kind')} {job.id}: its result could not be read: {exc}", flush=True)
            message, result = unread, None
        result = with_todays_figure(result)
        if unwarned(result):  # kept from before its breaking load said that it may read high (ADR-0205 amendment 10)
            result, message = with_the_warning(result), "; ".join(said for said in (message, KEPT_LOAD_SAYS) if said)
        standing = result.get("standing") if isinstance(result, dict) else None
        if isinstance(standing, dict):  # the FEA agent's rules for the situations its own checks found (ADR-0186 amendment 2)
            result = {**result, "standing": {**standing, "skills": _skills_on(standing.get("situations"))}}
    return output(job_id=str(job.id), state=PART_SOLVE_STATES.get(state, "stopped"), started_at=job.started_at.isoformat(),
                  finished_at=None if job.finished_at is None else job.finished_at.isoformat(), stage=progress.get("stage"),
                  stages_done=list(progress.get("done") or []), stages=list(progress.get("stages") or []), message=message,
                  run_id=None if job.run_id is None else str(job.run_id), result=result if isinstance(result, dict) else None, problem=problem,
                  **({} if early is None else {"early": early}))  # `early` is left out of an answer that has none: the routes answer the fields set here


def _part_solve_output(jobs: CouponJobs, job: Job) -> PartSolveOutput:
    return _part_job_output(jobs, job, key=PART_RESULT, stopped=PART_SOLVE_STOPPED, unread=PART_SOLVE_UNREAD, output=PartSolveOutput)


def _part_design_output(jobs: CouponJobs, job: Job) -> PartDesignOutput:
    return _part_job_output(jobs, job, key=PART_DESIGN_KEY, stopped=PART_DESIGN_STOPPED, unread=PART_DESIGN_UNREAD, output=PartDesignOutput)


def _part_repair_output(jobs: CouponJobs, job: Job) -> PartRepairOutput:
    return _part_job_output(jobs, job, key=PART_REPAIR_KEY, stopped=PART_REPAIR_STOPPED, unread=PART_REPAIR_UNREAD, output=PartRepairOutput)


def _part_damage_output(jobs: CouponJobs, job: Job) -> PartDamageOutput:
    return _part_job_output(jobs, job, key=PART_DAMAGE_KEY, stopped=PART_DAMAGE_STOPPED, unread=PART_DAMAGE_UNREAD, output=PartDamageOutput)


def _checked_for_a_part_job(request: Request, actor: str, receipt: BaseModel, data: bytes, *, doing: str, done: str) -> dict[str, Any]:
    """The map and the setup of a part's solve or design checked as `/v1/part-setups` checks them (`LiveSolver.check_part_setup`), with
    the design beside them when `data` holds one: the tool's answer, its check `ready`. A setup that is not `ready` is answered 422 with
    the check's state, a sentence ("not ready to `doing`", "nothing was `done`") and the check, its run recorded as rejected; 429 while
    the checkers stay busy, 503 when none can run."""
    live: LiveSolver = request.app.state.live
    try:
        with live.one_read_of(_email(request)):
            found = live.check_part_setup(data)
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=SETUP_BUSY) from exc
    except LiveRefused as exc:  # the cause may name a folder of this machine: it stays in the log, and the answer names none
        print(f"a part's setup was not checked before it was to {doing}: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=SETUP_NOT_CHECKED) from exc
    check = found.head.get("check")
    if found.state != "ready" or not isinstance(check, dict):
        if found.state == "incomplete" and isinstance(check, dict):
            count = len(check.get("problems") or [])
            words = f"The setup is not ready to {doing}: its check lists {count} problem{'' if count == 1 else 's'}"
        elif found.head.get("stopped") == "time":
            words = f"Checking this setup took longer than {live.timeout_s:g} seconds, so it was stopped and nothing was {done}."
        elif found.head.get("stopped") == "ended":
            words = f"This setup could not be checked: the check stopped before it finished, and nothing was {done}."
        else:
            words = str(found.head.get("problem") or "The setup was not checked").strip()[:STEP_WORDS_LIMIT].rstrip(".") + "."
        run_id = _record(request, actor, receipt, error=words)
        detail = {"state": "incomplete" if found.state == "incomplete" else "refused", "problem": words,
                  "check": check if isinstance(check, dict) else None}
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id))
    return found.head


def _start_part_job(request: Request, response: Response, start: Callable[[CouponJobs], Job], *, address: str, not_started: str,
                    output: Callable[[CouponJobs, Job], PartSolveOutput]) -> PartSolveOutput:
    """A part's solve or design started (`start`): 409 while another runs here, 429 past the hosted tier's per-user limits, 503 when none
    can start; otherwise its `Location`, and the queue's header when it waits for a solver."""
    jobs = _coupon_jobs(request)
    try:
        job = start(jobs)
    except JobBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except JobLimited as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except JobRefused as exc:
        print(f"{address} not started: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=not_started) from exc
    response.headers["Location"] = f"{address}/{job.id}"
    if job.state == "queued":
        response.headers[ENQUEUE_HEADER] = str(job.id)
    return output(jobs, job)


def _part_data(problem: PartJobRequest, too_large: str, beside: dict[str, Any] | None = None) -> tuple[bytes, bytes]:
    """The map and the setup as the checker reads them (JSON with no number that is not finite, which the check would refuse in any
    case), and the same with what is asked beside them when there is one (`{"design": ...}`, `{"repair": ...}` or `{"damaged": ...}`): what is digested,
    and what is checked."""
    try:
        data = json.dumps({"part_map": problem.part_map, "setup": problem.setup}, ensure_ascii=False, allow_nan=False,
                          separators=(",", ":")).encode("utf-8")
        asked = data if beside is None else json.dumps({"part_map": problem.part_map, "setup": problem.setup, **beside},
                                                       ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="The part map or the setup holds a number that is not finite" if beside is None else
                            f"The part map, the setup or the {next(iter(beside)).replace('damaged', 'damage')} holds a number that is not finite") from exc
    if len(asked) > PART_SETUP_LIMIT_BYTES:
        raise HTTPException(status_code=413, detail=too_large)
    return data, asked


@app.post(PART_SOLVES, status_code=202, response_model=PartSolveOutput, response_model_exclude_unset=True)
def start_part_solve(actor: Actor, request: Request, response: Response,
                     problem: Annotated[PartSolveRequest, Depends(_read_part_solve)]) -> PartSolveOutput:
    """A part's solve (ADR-0169) started as a job (ADR-0170). The body is JSON: `file_base64`, the STEP file; `part_map` and `setup`, as
    `/v1/part-setups` takes them; and optionally `element_size_mm`, and `mesh_study`: true for the part solved on three meshes, each
    finer everywhere, the study in its part-result (ADR-0189), or `sweep` for the part solved once for each value it lists of a total
    thickness or a load's size, the cases' numbers in its part-result (ADR-0171 amendment 7; a case the solve refuses fails the job in
    its words). The setup is first checked against the map in a process of its own,
    exactly as `/v1/part-setups` checks it (`LiveSolver.check_part_setup`): one that is not `ready` is answered 422 with the check's
    state, a sentence and the check with every problem, and no job starts. A ready one is solved in the background, through the job
    queue on the hosted tier, the file filed beside the job's row (never in it) and removed from the store and the disk as the run ends.
    Poll the Location until the state is neither queued nor running: `done` holds the part-result, `failed` the sentence the solve
    refused the part with (a part past the elements a hosted job takes among them), `stopped` what to do. The same limits as a wing's
    check: one at a time here, the hosted tier's per-user limits (409, 429), 503 when no solve can be started. 413 past the size a file
    or a map with its setup may have, 429 too while the setup checkers stay busy. Its receipt is a run record at this address, written
    when it ends: the file's size and SHA-256, the map and setup's digest, the element size, the counts of walls, regions and elements,
    the state and the seconds."""
    data, _ = _part_data(problem, PART_SOLVE_TOO_LARGE)
    step = problem.file_bytes()
    receipt = PartSolveReceipt(bytes=len(step), sha256=hashlib.sha256(step).hexdigest(), setup_sha256=hashlib.sha256(data).hexdigest(),
                               element_size_mm=problem.element_size_mm, mesh_study=problem.mesh_study)
    check = _checked_for_a_part_job(request, actor, receipt, data, doing="solve", done="solved")["check"]
    inputs = {"kind": PART_SOLVE, **receipt.model_dump(), "walls": len(check.get("walls") or []), "regions": len(check.get("regions") or [])}
    return _start_part_job(request, response, lambda jobs: jobs.start_part_solve(actor, inputs, step, problem.part_map, problem.setup,
                                                                                 problem.element_size_mm, user_email=_email(request),
                                                                                 mesh_study=problem.mesh_study,
                                                                                 sweep=None if problem.sweep is None else
                                                                                 problem.sweep.model_dump(exclude_none=True)),
                           address=PART_SOLVES, not_started=PART_SOLVE_NOT_STARTED, output=_part_solve_output)


@app.get(PART_SOLVES + "/{job_id}", response_model=PartSolveOutput, response_model_exclude_unset=True)
def part_solve(job_id: uuid.UUID, request: Request) -> PartSolveOutput:
    """A part's solve as it stands: its state and stage, and once done its part-result or once refused why (ADR-0170). Its file was
    removed by the solver that ended its run, or by whoever stopped its row (`CouponJobs.forget_ended`); a stopped solve read back from
    its row is asked once more here, in case a delete failed, and asking again changes nothing."""
    jobs = _coupon_jobs(request)
    job = _part_solve_job(request, jobs, job_id)
    if job.folder is None and job.state == "stopped":
        jobs.forget_inputs(job)
    return _part_solve_output(jobs, job)


@app.get(PART_SOLVES + "/{job_id}/model", response_model=None,
         responses={200: {"content": {"text/plain": {}}, "description": "The model file"}})
def part_solve_model(job_id: uuid.UUID, request: Request, program: ModelProgram) -> Response:
    """A done solve's model as a file another program reads (ADR-0180): `program=abaqus` the Abaqus input file of the mesh, plies,
    supports and loads CalculiX solved, `program=ansys` the Mechanical APDL input file of the same model, as the job wrote them beside its
    part-result (`anisotropy_fea.part_files`). The answer is the file, named in `Content-Disposition`, from the job's folder or the store,
    never as a link to the store. Nothing is solved here. 422 for `step`: a part's shape is the file it came from. 403 for the Ansys file
    where it is not offered (`_ansys_model`, ADR-0129), 409 while the solve has not ended done, 404 when it kept no such file (a solve of
    before ADR-0180, or one whose file could not be written); the cause goes to the log."""
    if program not in PART_MODEL_KEYS:
        raise HTTPException(status_code=422, detail="A part's model is offered as an Abaqus or an Ansys file; its shape is the STEP file it came from.")
    if program == "ansys" and not _ansys_model(request):
        raise HTTPException(status_code=403, detail="The Ansys model is not offered yet.")
    jobs = _coupon_jobs(request)
    job = _part_solve_job(request, jobs, job_id)
    if job.state != "done":
        raise HTTPException(status_code=409, detail="The model file is written once the solve is done.")
    try:
        path = jobs.output_file(job, PART_MODEL_KEYS[program])
        content = path.read_bytes()
    except (KeyError, OSError, PermissionError) as exc:
        print(f"part solve {job_id}: no {program} model file: {exc}", flush=True)
        raise HTTPException(status_code=404, detail=PART_MODEL_GONE) from exc
    return Response(content, media_type="text/plain", headers={"Content-Disposition": f'attachment; filename="{PART_MODEL_NAMES[program]}"'})


@app.get(PART_SOLVES + "/{job_id}/field", response_model=None,
         responses={200: {"content": {"application/json": {}}, "description": "The result field"}})
def part_solve_field(job_id: uuid.UUID, request: Request,
                     sample: Annotated[int | None, Query(ge=1, le=PART_STUDY_SAMPLES)] = None) -> Response:
    """A done solve's result field (ADR-0223): each element's strength used, each node's displacement and mode 1's shape on the mesh
    its answer came from, as the job wrote it beside its part-result (`anisotropy_fea.part_field`, `anisotropy.part-field.v1`), for the
    page to colour the part element by element. `sample`, for a study of a size, is the field of that sample, counted from 1 in the
    study's order (ADR-0224). Read from the job's folder or the store; nothing is solved and no model is asked. 409 while the solve has
    not ended done, 404 when it kept no field (a solve of before ADR-0223, one whose field could not be written, or a sample that was
    not solved); the cause goes to the log."""
    jobs = _coupon_jobs(request)
    job = _part_solve_job(request, jobs, job_id)
    if job.state != "done":
        raise HTTPException(status_code=409, detail="The values by element are written once the solve is done.")
    try:
        content = jobs.output_file(job, PART_FIELD_KEY if sample is None else PART_SAMPLE_FIELD_KEY.format(n=sample)).read_bytes()
    except (KeyError, OSError, PermissionError) as exc:
        print(f"part solve {job_id}: no result field{'' if sample is None else f' of sample {sample}'}: {exc}", flush=True)
        raise HTTPException(status_code=404, detail=PART_FIELD_GONE) from exc
    return Response(content, media_type="application/json", headers={"Cache-Control": "private, max-age=3600"})


# ----------------------------------------------------------------------------- a part's layup design, as a job (ADR-0174)

@app.post(PART_DESIGNS, status_code=202, response_model=PartDesignOutput, response_model_exclude_unset=True)
def start_part_design(actor: Actor, request: Request, response: Response,
                      problem: Annotated[PartDesignRequest, Depends(_read_part_design)]) -> PartDesignOutput:
    """A part's layup design (ADR-0173) started as a job (ADR-0174), as `/v1/part-solves` starts a solve. The body is a solve's and
    `design`: `target_strength_ratio`, `material`, `dataset`, `ply_thickness_mm`, `most_plies`, `angles_degrees`, `regions`, as
    ADR-0173 reads it. The map, the setup and the design are checked first in one process of the fea package's own: a setup that is not
    `ready` is answered 422 as a solve's is, and a design the package's own reader refuses (`part_design.read_design` and its family of
    stacks: a target outside 1 to 100, a material not of the library's plies, a ply thickness outside (0, 2] mm, most plies not a whole
    number from 2 to 64 or too few for any stack of the angles, angles not 0, 45, -45 and 90 with +45 and -45 together, a region the
    setup does not have) 422 with `{state: "design refused", problem: the reader's sentence, check}`; no job starts. A ready one is
    designed in the background with the solve's environment, its file and request beside the job's row and removed as the run ends.
    Poll the Location: `done` holds the design (`anisotropy.part-design.v1`, `designed` or `fell short`), `failed` the design's or the
    solve's own sentence, `stopped` what to do. The ceiling on elements and the 600 s budget are the design's own; the job is the queue's,
    with a solve's limits. Its receipt is a run record at this address: the file's size and SHA-256, the map and setup's digest, the
    design's digest, the element size, the counts of walls and regions, and what the design came to."""
    data, asked = _part_data(problem, PART_DESIGN_TOO_LARGE, {"design": problem.design})
    step = problem.file_bytes()
    design_data = json.dumps(problem.design, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    receipt = PartDesignReceipt(bytes=len(step), sha256=hashlib.sha256(step).hexdigest(), setup_sha256=hashlib.sha256(data).hexdigest(),
                                element_size_mm=problem.element_size_mm, design_sha256=hashlib.sha256(design_data).hexdigest())
    head = _checked_for_a_part_job(request, actor, receipt, asked, doing="design its layup", done="designed")
    check, read = head["check"], head.get("design")
    if not isinstance(read, dict) or read.get("state") not in ("read", "refused"):  # a tool that does not read a design: a deploy's fault
        print(f"a part's design was not read by the setup's check: it answered {str(read)[:200]}", flush=True)
        raise HTTPException(status_code=503, detail=DESIGN_NOT_READ)
    if read["state"] == "refused":
        words = str(read.get("problem") or "The design was not read").strip()[:STEP_WORDS_LIMIT].rstrip(".") + "."
        run_id = _record(request, actor, receipt, error=words)
        raise HTTPException(status_code=422, detail={"state": DESIGN_REFUSED, "problem": words, "check": check}, headers=_run_header(run_id))
    inputs = {"kind": PART_DESIGN, **receipt.model_dump(), "walls": len(check.get("walls") or []), "regions": len(check.get("regions") or [])}
    return _start_part_job(request, response, lambda jobs: jobs.start_part_design(actor, inputs, step, problem.part_map, problem.setup,
                                                                                  problem.design, problem.element_size_mm,
                                                                                  user_email=_email(request)),
                           address=PART_DESIGNS, not_started=PART_DESIGN_NOT_STARTED, output=_part_design_output)


@app.get(PART_DESIGNS + "/{job_id}", response_model=PartDesignOutput, response_model_exclude_unset=True)
def part_design(job_id: uuid.UUID, request: Request) -> PartDesignOutput:
    """A part's layup design as it stands: its state and stage (check, mesh, solve 1, size 1, ... solve 4), and once done the design or
    once refused why (ADR-0174). Its file is removed as a solve's is, and a stopped design read back from its row is asked once more."""
    jobs = _coupon_jobs(request)
    job = _part_design_job(request, jobs, job_id)
    if job.folder is None and job.state == "stopped":
        jobs.forget_inputs(job)
    return _part_design_output(jobs, job)


# ----------------------------------------------------------------------------- a repair on a wall of a part, as a job (ADR-0176)

@app.post(PART_REPAIRS, status_code=202, response_model=PartRepairOutput, response_model_exclude_unset=True)
def start_part_repair(actor: Actor, request: Request, response: Response,
                      problem: Annotated[PartRepairRequest, Depends(_read_part_repair)]) -> PartRepairOutput:
    """A repair on one wall of a part (ADR-0175) started as a job (ADR-0176), as `/v1/part-designs` starts a design. The body is a
    solve's and `repair`: `wall`, `at` (a point in mm, or the wall's lowest strength ratio), `damage_diameter_mm`, `kind`, `cut_from`,
    `steps`, `step_length_mm`, `plies_per_step`, `cover`, `patch` and `adhesive`, as ADR-0175 reads it. The map, the setup and the
    repair are checked first in one process of the fea package's own: a setup that is not `ready` is answered 422 as a solve's is, and a
    repair the package's own reader refuses (`part_repair.read_repair`: a wall the map or the setup does not have, a region of more than
    one ply material or thickness, a value outside what the engine's repair takes) 422 with `{state: "repair refused", problem: the
    reader's sentence, check}`; no job starts. A ready one runs in the background with the solve's environment, its file and request
    beside the job's row and removed as the run ends. Poll the Location: `done` holds the repair (`anisotropy.part-repair.v1`: the
    wall's largest in-plane load at the repair from a static, linear solve of the part as set up, the repair cut from the wall's own
    layup along it, and its hand working, the adhesive's elastic limit load beside that load; never the repair's strength), `failed`
    the repair's or the solve's own sentence (a repair past the wall's edge among them), `stopped` what to do. The ceiling on elements
    and the 600 s budget are the solve's; the job is the queue's, with a solve's limits. Its receipt is a run record at this address:
    the file's size and SHA-256, the map and setup's digest, the repair's digest, the element size, the counts of walls and regions,
    and whether the adhesive stays elastic at the wall's load there."""
    data, asked = _part_data(problem, PART_REPAIR_TOO_LARGE, {"repair": problem.repair})
    step = problem.file_bytes()
    repair_data = json.dumps(problem.repair, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    receipt = PartRepairReceipt(bytes=len(step), sha256=hashlib.sha256(step).hexdigest(), setup_sha256=hashlib.sha256(data).hexdigest(),
                                element_size_mm=problem.element_size_mm, repair_sha256=hashlib.sha256(repair_data).hexdigest())
    head = _checked_for_a_part_job(request, actor, receipt, asked, doing="work the repair", done="repaired")
    check, read = head["check"], head.get("repair")
    if not isinstance(read, dict) or read.get("state") not in ("read", "refused"):  # a tool that does not read a repair: a deploy's fault
        print(f"a part's repair was not read by the setup's check: it answered {str(read)[:200]}", flush=True)
        raise HTTPException(status_code=503, detail=REPAIR_NOT_READ)
    if read["state"] == "refused":
        words = str(read.get("problem") or "The repair was not read").strip()[:STEP_WORDS_LIMIT].rstrip(".") + "."
        run_id = _record(request, actor, receipt, error=words)
        raise HTTPException(status_code=422, detail={"state": PART_REPAIR_REFUSED, "problem": words, "check": check}, headers=_run_header(run_id))
    inputs = {"kind": PART_REPAIR, **receipt.model_dump(), "walls": len(check.get("walls") or []), "regions": len(check.get("regions") or [])}
    return _start_part_job(request, response, lambda jobs: jobs.start_part_repair(actor, inputs, step, problem.part_map, problem.setup,
                                                                                  problem.repair, problem.element_size_mm,
                                                                                  user_email=_email(request)),
                           address=PART_REPAIRS, not_started=PART_REPAIR_NOT_STARTED, output=_part_repair_output)


@app.get(PART_REPAIRS + "/{job_id}", response_model=PartRepairOutput, response_model_exclude_unset=True)
def part_repair(job_id: uuid.UUID, request: Request) -> PartRepairOutput:
    """A repair on a wall of a part as it stands: its state and stage (check, mesh, solve, site, repair), and once done the repair or
    once refused why (ADR-0176). Its file is removed as a solve's is, and a stopped repair read back from its row is asked once more."""
    jobs = _coupon_jobs(request)
    job = _part_repair_job(request, jobs, job_id)
    if job.folder is None and job.state == "stopped":
        jobs.forget_inputs(job)
    return _part_repair_output(jobs, job)


# ----------------------------------------------------------------------------- a damaged part and its patch, as a job (ADR-0237)

@app.post(PART_DAMAGES, status_code=202, response_model=PartDamageOutput, response_model_exclude_unset=True)
def start_part_damage(actor: Actor, request: Request, response: Response,
                      problem: Annotated[PartDamageRequest, Depends(_read_part_damage)]) -> PartDamageOutput:
    """A damaged part (ADR-0237) started as a job, as `/v1/part-repairs` starts a repair: the load the part carries undamaged, with the
    damage and no patch, and with a step patch. The body is a solve's with `damage` (`wall`, a flat wall of one laminate; `at_mm`, the
    damage's middle; `diameter_mm`; `depth`, "through" or {"plies", "from"}), `patch` with whatever the engineer states of it (`cut_from`,
    `steps`, `plies_per_step`, `step_length_mm` or `across_mm`, `adhesive`, `cover`; the rest is suggested by the job and said so), and
    `repaired`, false for the damaged part alone. The map, the setup, the damage and the patch are checked first in one process of the
    fea package's own: a setup that is not `ready` is answered 422 as a solve's is, and a damage or a patch the package's own reader
    refuses (`damaged_part.read_asked`) 422 with `{state: "damage refused", problem: the reader's sentence, check}`; no job starts. A
    ready one runs in the background with the solve's environment, its file and request beside the job's row and removed as the run ends.
    Poll the Location: `done` holds the damaged part (`anisotropy.damaged-part.v1`), `failed` the reader's or the solve's own sentence
    (damage too near an edge among them), `stopped` what to do. Its receipt is a run record at this address: the file's size and
    SHA-256, the map and setup's digest, the damage and patch's digest, the element size, the counts of walls and regions, and whether
    it was worked with a patch."""
    data, asked = _part_data(problem, PART_DAMAGE_TOO_LARGE, {"damaged": problem.asked()})
    step = problem.file_bytes()
    damage_data = json.dumps(problem.asked(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    receipt = PartDamageReceipt(bytes=len(step), sha256=hashlib.sha256(step).hexdigest(), setup_sha256=hashlib.sha256(data).hexdigest(),
                                element_size_mm=problem.element_size_mm, damage_sha256=hashlib.sha256(damage_data).hexdigest())
    head = _checked_for_a_part_job(request, actor, receipt, asked, doing="work the damaged part", done="worked")
    check, read = head["check"], head.get("damaged")
    if not isinstance(read, dict) or read.get("state") not in ("read", "refused"):  # a tool that does not read damage: a deploy's fault
        print(f"a damaged part was not read by the setup's check: it answered {str(read)[:200]}", flush=True)
        raise HTTPException(status_code=503, detail=DAMAGE_NOT_READ)
    if read["state"] == "refused":
        words = str(read.get("problem") or "The damage was not read").strip()[:STEP_WORDS_LIMIT].rstrip(".") + "."
        run_id = _record(request, actor, receipt, error=words)
        raise HTTPException(status_code=422, detail={"state": PART_DAMAGE_REFUSED, "problem": words, "check": check}, headers=_run_header(run_id))
    inputs = {"kind": PART_DAMAGE, **receipt.model_dump(), "walls": len(check.get("walls") or []), "regions": len(check.get("regions") or [])}
    return _start_part_job(request, response, lambda jobs: jobs.start_part_damage(actor, inputs, step, problem.part_map, problem.setup,
                                                                                  problem.asked(), problem.element_size_mm,
                                                                                  user_email=_email(request)),
                           address=PART_DAMAGES, not_started=PART_DAMAGE_NOT_STARTED, output=_part_damage_output)


@app.get(PART_DAMAGES + "/{job_id}", response_model=PartDamageOutput, response_model_exclude_unset=True)
def part_damage(job_id: uuid.UUID, request: Request) -> PartDamageOutput:
    """A damaged part as it stands: its state and stage (check, mesh, undamaged, damaged, patch, repaired), and once done its answer or
    once refused why (ADR-0237). Its file is removed as a solve's is, and a stopped one read back from its row is asked once more."""
    jobs = _coupon_jobs(request)
    job = _part_damage_job(request, jobs, job_id)
    if job.folder is None and job.state == "stopped":
        jobs.forget_inputs(job)
    return _part_damage_output(jobs, job)


@app.get(PART_DAMAGES + "/{job_id}/field", response_model=None,
         responses={200: {"content": {"application/json": {}}, "description": "One state's values by element"}})
def part_damage_field(job_id: uuid.UUID, request: Request, state: Literal["undamaged", "damaged", "repaired"]) -> Response:
    """One state of a done damaged part by element (ADR-0237), as a solve's field is given (ADR-0223, `anisotropy.part-field.v1`): each
    element's strength used and each node's movement on that state's own mesh, and for the repaired part the patch's own elements and
    the share of its shear strength the adhesive uses. Nothing is solved here. 409 while the run has not ended done, 404 when it kept
    no field of that state (a run with no patch has none of the repaired part); the cause goes to the log."""
    jobs = _coupon_jobs(request)
    job = _part_damage_job(request, jobs, job_id)
    if job.state != "done":
        raise HTTPException(status_code=409, detail="The values by element are written once the run is done.")
    try:
        content = jobs.output_file(job, PART_DAMAGE_FIELD_KEY.format(state=state)).read_bytes()
    except (KeyError, OSError, PermissionError) as exc:
        print(f"damaged part {job_id}: no field of the {state} part: {exc}", flush=True)
        raise HTTPException(status_code=404, detail=PART_DAMAGE_FIELD_GONE) from exc
    return Response(content, media_type="application/json", headers={"Cache-Control": "private, max-age=3600"})


@app.get(PART_DAMAGES + "/{job_id}/model", response_model=None,
         responses={200: {"content": {"text/plain": {}}, "description": "The model file, or the patch's STEP file"}})
def part_damage_model(job_id: uuid.UUID, request: Request, program: Literal["abaqus", "ansys", "step"],
                      state: Literal["undamaged", "damaged", "repaired"] | None = None) -> Response:
    """A done damaged part's files for the engineer's own programs (ADR-0237 amendment 5), as its job wrote them beside its answer
    (`anisotropy_fea.damaged_files`): `program=abaqus` or `ansys` with the `state` it is of, that state's mesh, plies, adhesive, supports
    and loads at the load it carries; `program=step` the patch, one solid a ply. Nothing is solved here. 422 for a model file with no
    state, 403 for the Ansys file where it is not offered (`_ansys_model`, ADR-0129), 409 while the run has not ended done, 404 when it
    kept no such file (a run of before this amendment, one with no patch, or a part these files cannot state); the cause goes to the log."""
    if program != "step" and state is None:
        raise HTTPException(status_code=422, detail="Say which state the model file is of: undamaged, damaged or repaired.")
    if program == "ansys" and not _ansys_model(request):
        raise HTTPException(status_code=403, detail="The Ansys model is not offered yet.")
    jobs = _coupon_jobs(request)
    job = _part_damage_job(request, jobs, job_id)
    if job.state != "done":
        raise HTTPException(status_code=409, detail="The files are written once the run is done.")
    key = "patch_step" if program == "step" else f"{program}_{state}"
    try:
        content = jobs.output_file(job, key).read_bytes()
    except (KeyError, OSError, PermissionError) as exc:
        print(f"damaged part {job_id}: no file {key}: {exc}", flush=True)
        raise HTTPException(status_code=404, detail=PART_DAMAGE_MODEL_GONE) from exc
    name = "patch.step" if program == "step" else f"{state}-{program}.{'inp' if program == 'abaqus' else 'cdb'}"
    return Response(content, media_type="text/plain", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get(PART_TOOLS)
def part_tool_list() -> dict[str, Any]:
    """The part agent's tools, each with its words, its input, the route it calls and how that route's body is made from the input
    (ADR-0177): the list the MCP server registers, one MCP tool per entry, from `lib/part-tool-list.json`, which holds the same. The same
    for everyone: it holds no secret and nothing of the requester's, and like every route here it sits behind the sign-in on the hosted
    tier (ADR-0056). Not a run: nothing is computed or recorded."""
    return part_tools.tool_list()


@app.get(TOOLS)
def every_tool() -> dict[str, Any]:
    """Every tool a model may be offered, each defined once (ADR-0183): its words, what it takes, the route it calls, the kinds of project
    it fits and who shows it, as the planners and the MCP server read them; `lib/tool-list.json` holds the same. The same for everyone:
    it holds no secret and nothing of the requester's, and like every route here it sits behind the sign-in on the hosted tier
    (ADR-0056). Not a run: nothing is computed or recorded."""
    return tool_list.tool_list()


@app.post("/v1/tow-tests", response_model=TowTestResponse)
def calculate_tow_test(problem: TowTestRequest, actor: Actor, request: Request, response: Response) -> TowTestResponse:
    """A fibre tow record under ASTM D4018 (ADR-0074): its rows and specimens read and refused by row, judged clause by clause against the
    standard when it names one, and reduced by the engine to each specimen's strength and chord modulus and their statistics, by
    fea/tools/studio_tool.py tow. It is answered at once: a tow has no model and no solver. Recorded with its actor (ADR-0026); the
    record keeps the values' digest. The studio tool answers within two minutes or the request is refused with 504.
    """
    jobs = _coupon_jobs(request)

    every = _every_test(request)

    def compute() -> TowTestResponse:
        try:
            found = jobs.tow(problem.values_bytes(), every=every)
        except CheckTimedOut as exc:
            raise HTTPException(status_code=504, detail=str(exc)) from exc
        except JobRefused as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        checklist = found["checklist"]
        return TowTestResponse(run_id=None, state=checklist["state"], checklist=checklist, result=found.get("result"))

    return _deliver(request, response, actor, problem.receipt(), compute)


# ----------------------------------------------------------------------------------------------- the projects (ADR-0062 part 6)

def _database_error(exc: SQLAlchemyError, what: str = "Saved projects") -> HTTPException:
    print(f"the records did not answer: {str(exc).splitlines()[0]}", flush=True)  # the cause stays in the log, not in the answer
    return HTTPException(status_code=503, detail=f"{what} could not be read right now. Try again in a minute.")


def _own_project_id(request: Request, actor: str, project_id: str | None) -> uuid.UUID | None:
    """The project a check or a job names, when it is the requester's own; None otherwise (unknown, another's, or no records), so a
    project the browser alone knows never blocks a check or a run."""
    engine = getattr(request.app.state, "records", None)
    if engine is None or project_id is None:
        return None
    try:
        row = fetch_project(engine, uuid.UUID(project_id))
    except SQLAlchemyError:
        return None
    return row.id if row is not None and owns_project(row, actor, getattr(request.state, "user_email", None)) else None


def _note_check(request: Request, actor: str, project_id: str, body: CouponCheckResponse) -> None:
    """After a check: the designation the fea package derived and the check's run, written to the project (ADR-0062 part 6). A write
    that fails is printed, not raised: the check's answer is the engine's and stands."""
    found = _own_project_id(request, actor, project_id)
    if found is None:
        return
    try:
        update_project(request.app.state.records, found, designation=body.designation,
                       last_check_run_id=None if body.run_id is None else uuid.UUID(body.run_id), updated_at=dt.datetime.now(dt.timezone.utc))
    except (SQLAlchemyError, LookupError) as exc:
        print(f"the check of project {project_id} was not noted on it: {str(exc).splitlines()[0]}", flush=True)


def _requesters_project(request: Request, actor: str, project_id: uuid.UUID):
    """The project by its id, when it is the requester's; 404 otherwise, so no project is confirmed to a stranger."""
    engine = _records_engine(request)
    try:
        row = fetch_project(engine, project_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if row is None or not owns_project(row, actor, getattr(request.state, "user_email", None)):
        raise HTTPException(status_code=404, detail=f"No project {project_id} of yours")
    return engine, row


@app.get(PROJECTS, response_model=list[ProjectOutput])
def list_projects_endpoint(actor: Actor, request: Request, limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[ProjectOutput]:
    """The requester's workspace projects, the last changed first (ADR-0062 part 6): by signed-in email behind Cloudflare Access, by
    actor locally. 503 when run records are off: there is no table."""
    engine = _records_engine(request)
    try:
        rows = list_projects(engine, actor=actor, user_email=getattr(request.state, "user_email", None), limit=limit)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return [_listed(ProjectOutput.of(row)) for row in rows]


def _listed(project: ProjectOutput) -> ProjectOutput:
    """A project as the list gives it: a model without its part's map (ADR-0206 amendment 6), which can be megabytes and which the
    project read by its id gives whole."""
    if project.kind != "model" or not isinstance(project.content.get("model"), dict):
        return project
    return project.model_copy(update={"content": {**project.content, "model": {**project.content["model"], "part_map": None}}})


@app.put(PROJECTS + "/{project_id}", response_model=ProjectOutput)
def put_project(project_id: uuid.UUID, project: ProjectInput, actor: Actor, request: Request, response: Response) -> ProjectOutput:
    """The project as the page states it now (ADR-0062 part 6): created with 201 when the id is new, replaced with 200 when it is the
    requester's own; 404 when it is someone else's, 409 when its kind would change."""
    engine = _records_engine(request)
    if project.kind == "model":  # the kept file's receipt is the server's to write (ADR-0206 amendment 6): what the page sent there is not taken
        try:
            before = fetch_project(engine, project_id)
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        kept = before.content.get("model", {}).get("file") if before is not None and before.kind == "model" else None
        project.content["model"] = {**project.content["model"], "file": kept}
    try:
        row, created = upsert_project(engine, project_id=project_id, kind=project.kind, name=project.name, actor=actor,
                                      user_email=getattr(request.state, "user_email", None), content=project.content, form_version=project.form_version,
                                      units=project.units, now=dt.datetime.now(dt.timezone.utc))
    except ProjectTaken:
        raise HTTPException(status_code=404, detail=f"No project {project_id} of yours") from None
    except KindChanged as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    response.status_code = 201 if created else 200
    return ProjectOutput.of(row)


# ----------------------------------------------------------------------------- a job closed as verified, and withdrawn (ADR-0222)

PROJECT_CASE = PROJECTS + "/{project_id}/case"
NOT_A_CLOSER = "A job is closed as verified by a reviewing engineer named to do so. Your sign-in is not one of them."
NOT_CLOSED = "This job is not closed, so there is nothing to withdraw."


def _closes_cases(request: Request) -> bool:
    """Whether this request may close a job as verified (ADR-0222): the signed-in email Cloudflare Access verified is one of the
    team's reviewing engineers' (`ANISOTROPY_REVIEWER_EMAILS`) or a founder's. Nothing the request itself says can turn it on, so with
    no sign-in in front of the API (a local run, a service token) nobody closes a job here; and it is no tool, so no agent does."""
    settings = getattr(request.app.state, "settings", None)
    email = getattr(request.state, "user_email", None)
    return settings is not None and email is not None and email.strip().lower() in (settings.reviewer_emails | settings.founder_emails)


def _case_of(request: Request, engine, row) -> CaseOutput:
    try:
        return CaseOutput(**case_records.view(engine, row, may_close=_closes_cases(request)))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc


@app.get(PROJECT_CASE, response_model=CaseOutput)
def project_case(project_id: uuid.UUID, actor: Actor, request: Request) -> CaseOutput:
    """A project's case, to its owner alone (ADR-0222): open, closed as verified or withdrawn; who closed it, when, on which solve and
    by which versions; whether it can be closed as it stands and whether this sign-in may close it. Only a closed job is ever found
    as memory. 404 when the project is not the requester's."""
    engine, row = _requesters_project(request, actor, project_id)
    return _case_of(request, engine, row)


def _solved_answer(request: Request, job_id: uuid.UUID) -> dict | None:
    """The answer of a done part's solve, read from the job's file (the disk or the store) as the solver wrote it; None when it cannot
    be read now. The caller has found the job to be the project owner's (`case_records.solved_job`)."""
    try:
        jobs = _coupon_jobs(request)
        job = jobs.get(job_id)
        answer = None if job is None else json.loads(jobs.output_file(job, PART_RESULT).read_text(encoding="utf-8"))
    except (HTTPException, KeyError, OSError, ValueError, PermissionError) as exc:
        print(f"closing a job on part_solve {job_id}: its answer could not be read: {exc}", flush=True)
        return None
    return answer if isinstance(answer, dict) else None


@app.post(PROJECT_CASE + "/close", response_model=CaseOutput)
def close_project_case(project_id: uuid.UUID, actor: Actor, request: Request) -> CaseOutput:
    """A model's job closed as verified (ADR-0222), by its owner when their sign-in is one of the team's reviewing engineers' or a founder's: from now on
    it may be found as memory, its design on its owner's shelf (ADR-0214 amendment 2). The record keeps who closed it, when, the solve
    it was closed on, the model's digest and the versions of the solver and of the agents that made it, and with them the model as it
    stands and the case record read from it and from that solve's answer (amendment 2). 403 for any other sign-in and for none; 422
    with the reason when the job cannot be closed as it stands: no finished solve, a setup or a part changed since it, a solve that
    is not the owner's or has no receipt, or an answer that cannot be read now. Closing a closed job records it as it stands now.
    Not a tool: no agent closes a job."""
    engine, row = _requesters_project(request, actor, project_id)
    if not _closes_cases(request):
        raise HTTPException(status_code=403, detail=NOT_A_CLOSER)
    try:
        answer = _solved_answer(request, case_records.solved_job(engine, row))
        case_records.close(engine, row, closed_by=request.state.user_email, result=answer, now=dt.datetime.now(dt.timezone.utc))
    except case_records.NotReady as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (DesignTaken, LookupError) as exc:
        raise HTTPException(status_code=409, detail="This job could not be closed: its project changed while it was being closed. Try again.") from exc
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return _case_of(request, engine, row)


@app.post(PROJECT_CASE + "/withdraw", response_model=CaseOutput)
def withdraw_project_case(project_id: uuid.UUID, withdrawal: CaseWithdrawal, actor: Actor, request: Request) -> CaseOutput:
    """A closed job withdrawn from memory by its owner, saying why (ADR-0222): it is no longer found, its design leaves the owner's
    shelf, and its record keeps who withdrew it, when and why. The project itself is untouched. 409 when the job is not closed."""
    engine, row = _requesters_project(request, actor, project_id)
    try:
        found = case_records.withdraw(engine, row, by=getattr(request.state, "user_email", None) or actor, why=withdrawal.why,
                                      now=dt.datetime.now(dt.timezone.utc))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if found is None:
        raise HTTPException(status_code=409, detail=NOT_CLOSED)
    return _case_of(request, engine, row)


@app.get(PROJECTS + "/{project_id}", response_model=ProjectOutput)
def project_detail(project_id: uuid.UUID, actor: Actor, request: Request) -> ProjectOutput:
    """One project with the jobs started for it, newest first (ADR-0062 part 6)."""
    engine, row = _requesters_project(request, actor, project_id)
    try:
        jobs = project_jobs(engine, row.id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return ProjectOutput.of(row, jobs)


@app.patch(PROJECTS + "/{project_id}", response_model=ProjectOutput)
def rename_project(project_id: uuid.UUID, change: ProjectRename, actor: Actor, request: Request) -> ProjectOutput:
    """A project's name (ADR-0062 part 6)."""
    engine, row = _requesters_project(request, actor, project_id)
    try:
        row = update_project(engine, row.id, name=change.name, updated_at=dt.datetime.now(dt.timezone.utc))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return ProjectOutput.of(row)


# ----------------------------------------------------------------------------- a model's kept file, and a model deleted (ADR-0206 amendment 6)

MODEL_FILE = PROJECTS + "/{project_id}/part-file"


def model_file_key(project_id: uuid.UUID) -> str:
    """Where a model's STEP file is kept in the store: under its project's id, which only its owner's requests reach."""
    return f"models/{project_id}/part.step"


def _requesters_model(request: Request, actor: str, project_id: uuid.UUID):
    engine, row = _requesters_project(request, actor, project_id)
    if row.kind != "model":
        raise HTTPException(status_code=422, detail=f"a {row.kind} project keeps no part's file; a model does")
    return engine, row


async def _read_model_file(request: Request) -> ModelFileInput:
    return await _step_request(request, ModelFileInput)


@app.put(MODEL_FILE, response_model=ProjectOutput)
def put_model_file(project_id: uuid.UUID, actor: Actor, request: Request, sent: Annotated[ModelFileInput, Depends(_read_model_file)]) -> ProjectOutput:
    """The STEP file a model's part was read from, kept with the model (ADR-0206 amendment 6), so the model opens again with it: stored
    under the project's id, in place of the one before, and its name, size and SHA-256 written into the model as `file`. The file is
    not read here: the map the model holds was read from it at `/v1/part-maps`. Its owner alone; 413 past the size a STEP file may have."""
    engine, row = _requesters_model(request, actor, project_id)
    data = sent.file_bytes()
    receipt = {"name": sent.name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    store = _uploads(request).store
    try:
        with tempfile.TemporaryDirectory(prefix="anisotropy-model-") as folder:
            held = Path(folder) / "part.step"
            held.write_bytes(data)
            store.put(model_file_key(row.id), held, "application/step")
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"The file could not be kept: {str(exc).splitlines()[0] if str(exc) else type(exc).__name__}") from exc
    content = {**row.content, "model": {**row.content["model"], "file": receipt}}
    try:
        row = update_project(engine, row.id, content=content, updated_at=dt.datetime.now(dt.timezone.utc))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return ProjectOutput.of(row)


@app.get(MODEL_FILE, response_model=ModelFileOutput)
def get_model_file(project_id: uuid.UUID, actor: Actor, request: Request) -> ModelFileOutput:
    """A model's kept file, to its owner alone: the bytes as they were sent, checked against the SHA-256 kept with the model. 404 when
    the model keeps none."""
    _engine, row = _requesters_model(request, actor, project_id)
    receipt = row.content["model"].get("file")
    if not isinstance(receipt, dict):
        raise HTTPException(status_code=404, detail="This model keeps no file")
    try:
        with tempfile.TemporaryDirectory(prefix="anisotropy-model-") as folder:
            held = Path(folder) / "part.step"
            _uploads(request).store.get(model_file_key(row.id), held)
            data = held.read_bytes()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"The file could not be read back: {str(exc).splitlines()[0] if str(exc) else type(exc).__name__}") from exc
    if hashlib.sha256(data).hexdigest() != receipt.get("sha256"):
        raise HTTPException(status_code=503, detail="The file kept is not the one this model was read from, so it is not given back")
    return ModelFileOutput(name=str(receipt.get("name") or "part.step"), bytes=len(data), sha256=receipt["sha256"], file_base64=base64.b64encode(data).decode("ascii"))


@app.delete(PROJECTS + "/{project_id}", status_code=204)
def delete_model(project_id: uuid.UUID, actor: Actor, request: Request) -> Response:
    """A model deleted by its owner (ADR-0206 amendment 6): its kept file from the store first, then its row with its versions; nothing
    of it is kept. Only a model is deleted here: the other kinds' projects have jobs and records that name them."""
    engine, row = _requesters_model(request, actor, project_id)
    try:
        _uploads(request).store.delete(model_file_key(row.id))
    except Exception as exc:  # the row stays while the file may still be there, so the delete can be asked again
        raise HTTPException(status_code=503, detail=f"The file could not be deleted, so the model stands: {str(exc).splitlines()[0] if str(exc) else type(exc).__name__}") from exc
    try:
        delete_project(engine, row.id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return Response(status_code=204)


# ------------------------------------------------------------------------------------------------ the conversations (ADR-0235)

def _requesters_conversation(request: Request, actor: str, conversation_id: uuid.UUID):
    """The conversation by its id, when it is the requester's; 404 otherwise, so none is confirmed to a stranger."""
    engine = _records_engine(request)
    try:
        row = fetch_conversation(engine, conversation_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc, "Saved conversations") from exc
    if row is None or not owns_conversation(row, actor, getattr(request.state, "user_email", None)):
        raise HTTPException(status_code=404, detail=f"No conversation {conversation_id} of yours")
    return engine, row


@app.get(CONVERSATIONS, response_model=list[ConversationListed])
def list_conversations_endpoint(actor: Actor, request: Request, kind: ConversationKind | None = None,
                                limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[ConversationListed]:
    """The requester's conversations, the last changed first, of one kind when it is named, without what was said (ADR-0235). 503 when
    run records are off: there is no table."""
    engine = _records_engine(request)
    try:
        rows = list_conversations(engine, actor=actor, user_email=getattr(request.state, "user_email", None), kind=kind, limit=limit)
    except SQLAlchemyError as exc:
        raise _database_error(exc, "Saved conversations") from exc
    return [ConversationListed.of(row) for row in rows]


@app.get(CONVERSATIONS + "/{conversation_id}", response_model=ConversationOutput)
def read_conversation(conversation_id: uuid.UUID, actor: Actor, request: Request) -> ConversationOutput:
    """One conversation with what was said, to its owner alone; 404 to anyone else."""
    _, row = _requesters_conversation(request, actor, conversation_id)
    return ConversationOutput.of(row)


@app.put(CONVERSATIONS + "/{conversation_id}", response_model=ConversationListed)
def put_conversation(conversation_id: uuid.UUID, said: ConversationInput, actor: Actor, request: Request, response: Response) -> ConversationListed:
    """The conversation as the page states it now (ADR-0235): created with 201, replaced with 200 when it is the requester's own and the
    page holds its last revision; 404 when it, or the project of its id, is someone else's; 409 when another open page saved it since."""
    engine = _records_engine(request)
    try:
        row, created = save_conversation(engine, conversation_id=conversation_id, kind=said.kind, name=said.name, actor=actor,
                                         user_email=getattr(request.state, "user_email", None), content=said.content, base=said.base,
                                         writer=said.writer, now=dt.datetime.now(dt.timezone.utc))
    except ConversationTaken:
        raise HTTPException(status_code=404, detail=f"No conversation {conversation_id} of yours") from None
    except ConversationMoved:
        raise HTTPException(status_code=409, detail="This conversation was changed in another window. Reload the page to see it as it is now.") from None
    except KindChanged as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise _database_error(exc, "Saved conversations") from exc
    response.status_code = 201 if created else 200
    return ConversationListed.of(row)


@app.delete(CONVERSATIONS + "/{conversation_id}", status_code=204)
def delete_conversation_endpoint(conversation_id: uuid.UUID, actor: Actor, request: Request) -> Response:
    """A conversation deleted by its owner, with the joint or the patch it held; a project of its id stays."""
    engine, row = _requesters_conversation(request, actor, conversation_id)
    try:
        delete_conversation(engine, row.id)
    except SQLAlchemyError as exc:
        raise _database_error(exc, "Saved conversations") from exc
    return Response(status_code=204)


# ----------------------------------------------------------------------------- the workspace's tools and a model's versions (ADR-0143)

SETUP = "/v1/workspace/setup"
SETUP_CHANGES = "/v1/workspace/setup-changes"


def _never_as_set(before: dict, after: dict, changes: list[dict], every: bool) -> list[dict[str, Any]]:
    """The changes refused though each row takes its value: a run would not take it (ADR-0144 amendment 43), or it makes an own ply another and
    leaves it the strengths of the one before (amendment 45)."""
    form = setup_tools.form_of(after)
    return run_rows.refusals(form, planner.run_values(after, every), changes) or ply_strengths.refusals(setup_tools.form_of(before), form, changes)


def _changes_output(content: dict, changes: list, every: bool) -> SetupChangesOutput:
    """Typed changes worked out on a setup (`setup_tools.change_setup`): every one or none, and the setup as it then reads. A change that
    a run of that setup would not take is refused with the rest (`run_rows.refusals`, ADR-0144 amendment 43), so no reader is told that a
    value was set and then given an answer for another; `every` says whether every test is offered to this request, so what a run takes."""
    made = [c.as_dict() for c in changes]
    changed = setup_tools.change_setup(content, made)
    if changed.ok and (never := _never_as_set(content, changed.content, made, every)):
        changed = setup_tools.Changed(content=content, refused=never)
    plate = setup_tools.form_of(changed.content).get("test") == setup_tools.plate_test()
    return SetupChangesOutput(ok=changed.ok, done=changed.done, refused=changed.refused, digest=setup_tools.content_digest(content),
                              setup=setup_tools.read_setup(changed.content), content=changed.content,
                              values=setup_tools.plate_values(changed.content) if plate else None)


@app.post(SETUP)
def read_setup_endpoint(problem: SetupReadRequest, actor: Actor) -> dict[str, Any]:
    """A model's setup as a reader with no page sees it (ADR-0143): its test, units and size, a plate's regions with where each lies and
    whether it is an end or a side, and what is held and loaded, one line each. The rows as written; nothing is computed or kept."""
    return setup_tools.read_setup(problem.content.model_dump())


@app.post(SETUP_CHANGES, response_model=SetupChangesOutput)
def preview_setup_changes(problem: SetupChangesRequest, actor: Actor, request: Request) -> SetupChangesOutput:
    """Typed changes to a setup the request carries, previewed (ADR-0143): every change made on a copy, or none with the reason for each
    refused one. Nothing is kept; the MCP server previews here, and a kept project is changed at `/v1/projects/{id}/setup-changes`."""
    return _changes_output(problem.content.model_dump(), problem.changes, _every_test(request))


@app.post(PROJECTS + "/{project_id}/setup-changes", response_model=SetupChangesOutput)
def change_project_setup(project_id: uuid.UUID, problem: ProjectChangesRequest, actor: Actor, request: Request) -> SetupChangesOutput:
    """Typed changes to one of the requester's projects (ADR-0143). Without `apply`, a preview. With `apply` and the `digest` of the
    preview as `base`, the project's content is replaced and the setup kept as a new version, by `by` and for `why`, in one transaction:
    409 when the project changed since the preview, 422 with the reasons when a change is refused. Only a model's setup changes here;
    a run is started as always (`POST /v1/coupon-jobs`)."""
    engine, row = _requesters_project(request, actor, project_id)
    if row.kind != "fea":
        raise HTTPException(status_code=422, detail=f"a {row.kind} project has no setup of supports and loads; these changes are a model's")
    content = dict(row.content)
    out = _changes_output(content, problem.changes, _every_test(request))
    if not problem.apply:
        return out
    if not out.ok:
        raise HTTPException(status_code=422, detail="; ".join(f"change {r['change']}: {r['reason']}" for r in out.refused))
    if problem.base is None:
        raise HTTPException(status_code=422, detail="an applied change names the setup it was worked out on: pass the preview's digest as base")
    try:
        kept = apply_setup(engine, row.id, base=problem.base, digest_of=setup_tools.content_digest, content=out.content, made_by=problem.by,
                           why=problem.why, changes=out.done, version_digest=setup_tools.setup_key(out.content), now=dt.datetime.now(dt.timezone.utc))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if kept is None:
        raise HTTPException(status_code=409, detail="The model changed since this change was worked out. Look at it again and redo the change.")
    project, version = kept
    return out.model_copy(update={"project": ProjectOutput.of(project), "version": ModelVersionOutput.of(version)})


# ----------------------------------------------------------------------------- a model's shape, as CAD makes and changes it (ADR-0148)

SHAPE = "/v1/workspace/shape"
SHAPE_CHANGES = "/v1/workspace/shape-changes"
SHAPE_UNCHECKED = "The shape could not be checked here, so it was not changed. Try again in a minute."


def _shape_checklist(request: Request, content: dict[str, Any], *, needed: bool) -> dict[str, Any] | None:
    """The fea package's setup check of a setup, nothing solved (ADR-0148): what it says of the shape, and the sizes it chose for rows
    left blank. The values are the page's for the setup as it stands (`planner.run_values`). None when the check cannot run and is not
    `needed`: a preview then says the shape is unchecked. 429 and 504 as the live solve; 503 when it cannot run and is needed, for a
    shape is never kept unjudged. The cause stays in the log, for it may name a folder of this machine."""
    try:
        asked = CouponCheckRequest(values=planner.run_values(content, _every_test(request)))
        values = asked.values_bytes()
    except (ValidationError, ValueError) as exc:
        print(f"the shape's values were not checked: {str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__}", flush=True)
        if needed:
            raise HTTPException(status_code=503, detail=SHAPE_UNCHECKED) from exc
        return None
    live: LiveSolver = request.app.state.live
    try:
        email = _email(request)
        found = live.check(values, every=_every_for(request, values), root=None if email is None else _coupon_jobs(request).root_of(email))
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except LiveTimedOut as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except LiveRefused as exc:
        print(f"the shape was not checked: {exc}", flush=True)
        if needed:
            raise HTTPException(status_code=503, detail=SHAPE_UNCHECKED) from exc
        return None
    return found.checklist


def _from_a_chosen_size(content: dict[str, Any], changes: list[ShapeChange]) -> bool:
    """Whether a relative change starts from a row left blank, whose size only the setup check of the setup as given can say, or a hole
    makes a tension coupon the open-hole coupon, which keeps the size the standard chose for it (ADR-0089 amendment 9)."""
    form = setup_tools.form_of(content)
    return any(c.action in ("scale", "add") and c.size and not (form.get(c.size) or "").strip() for c in changes) \
        or any(c.action == "feature" and c.feature == "hole" and c.on for c in changes)


def _shape_output(request: Request, content: dict[str, Any], changes: list[ShapeChange], *, needed: bool) -> ShapeChangesOutput:
    """Shape changes worked out on a setup (`shape_tools.change_shape`) and the shape they leave judged by the setup check: every change
    or none. A relative change of a row left blank starts from the size the package chose, read from a check of the setup as given."""
    every = _every_test(request)
    before = _shape_checklist(request, content, needed=needed) if _from_a_chosen_size(content, changes) else None
    changed = shape_tools.change_shape(content, [c.as_dict() for c in changes], every=every, checklist=before)
    after = _shape_checklist(request, changed.content, needed=needed) if changed.ok else before
    return ShapeChangesOutput(ok=changed.ok, done=changed.done, refused=changed.refused, rows=changed.rows,
                              digest=setup_tools.content_digest(content), shape=shape_tools.shape_map(changed.content, every, after),
                              judged=shape_tools.judged(after, changed.content, every), content=changed.content)


def _shape_record(request: Request, actor: str, content: dict[str, Any], changes: list[ShapeChange] | None, response: Response,
                  answer: dict[str, Any]) -> None:
    """The run record of a shape read or change (ADR-0026): the setup's digest and the typed changes, and what the check said."""
    receipt = ShapeReceipt(setup_sha256=setup_tools.content_digest(content), **({"changes": changes} if changes else {}))
    run_id = _record(request, actor, receipt, response=answer)
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)


@app.post(SHAPE)
def read_shape(problem: SetupReadRequest, actor: Actor, request: Request, response: Response) -> dict[str, Any]:
    """A coupon's or a plate's shape as CAD reads it (ADR-0148), for a reader with no page: each size with its plain names, unit, rule
    and value (as written, or as the fea package chose it), the features it may have, the zones FEA fills with plies, the test
    standard's own sizes, and what the setup check says about the shape (`judged`). Nothing is kept; the read is recorded."""
    content = problem.content.model_dump()
    every = _every_test(request)
    checklist = _shape_checklist(request, content, needed=False)
    answer = {**shape_tools.shape_map(content, every, checklist), "judged": shape_tools.judged(checklist, content, every)}
    _shape_record(request, actor, content, None, response, {"state": answer["judged"]["state"]})
    return answer


@app.post(SHAPE_CHANGES, response_model=ShapeChangesOutput)
def preview_shape_changes(problem: ShapeChangesRequest, actor: Actor, request: Request, response: Response) -> ShapeChangesOutput:
    """Typed shape changes to a setup the request carries, previewed (ADR-0148): set a size, scale it, add to it, turn a feature on or
    off, every one made on a copy or none with the reason, and the shape after judged by the setup check. Nothing is kept; a kept
    project is changed at `/v1/projects/{id}/shape-changes`."""
    content = problem.content.model_dump()
    out = _shape_output(request, content, problem.changes, needed=False)
    _shape_record(request, actor, content, problem.changes, response, {"ok": out.ok, "state": out.judged["state"], "done": out.done})
    return out


@app.post(PROJECTS + "/{project_id}/shape-changes", response_model=ShapeChangesOutput)
def change_project_shape(project_id: uuid.UUID, problem: ProjectShapeChangesRequest, actor: Actor, request: Request,
                         response: Response) -> ShapeChangesOutput:
    """Typed shape changes to one of the requester's projects (ADR-0148), as setup changes are made (ADR-0143). Without `apply`, a
    preview. With `apply` and the preview's `digest` as `base`, the rows they compile into are kept as a new version, by `by` and for
    `why`: 409 when the project changed since the preview, 422 when a change is refused or the setup check says the part cannot be
    drawn (its first reason), 503 when the check cannot run, for a shape is never kept unjudged. A warning does not stop it."""
    engine, row = _requesters_project(request, actor, project_id)
    if row.kind != "fea":
        raise HTTPException(status_code=422, detail=f"a {row.kind} project's shape is not a coupon's or a plate's; these changes are theirs")
    content = dict(row.content)
    out = _shape_output(request, content, problem.changes, needed=problem.apply)
    _shape_record(request, actor, content, problem.changes, response,
                  {"ok": out.ok, "state": out.judged["state"], "done": out.done, "apply": problem.apply})
    if not problem.apply:
        return out
    if not out.ok:
        raise HTTPException(status_code=422, detail="; ".join(f"change {r['change']}: {r['reason']}" for r in out.refused))
    if out.judged["state"] == "fail":
        first = out.judged["problems"][0]
        raise HTTPException(status_code=422, detail=f"the part cannot be drawn as changed: {first['message'] or first['item']}")
    if problem.base is None:
        raise HTTPException(status_code=422, detail="an applied change names the setup it was worked out on: pass the preview's digest as base")
    try:
        kept = apply_setup(engine, row.id, base=problem.base, digest_of=setup_tools.content_digest, content=out.content, made_by=problem.by,
                           why=problem.why or "Shape changed in CAD", changes=out.done, version_digest=setup_tools.setup_key(out.content),
                           now=dt.datetime.now(dt.timezone.utc))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if kept is None:
        raise HTTPException(status_code=409, detail="The model changed since this change was worked out. Look at it again and redo the change.")
    project, version = kept
    return out.model_copy(update={"project": ProjectOutput.of(project), "version": ModelVersionOutput.of(version)})


# ----------------------------------------------------------------------------- one suggestion after a result (ADR-0152)

SUGGESTION = "/v1/workspace/suggestion"


def _previewer(request: Request) -> Callable[[dict[str, Any]], suggestions.Previewed]:
    """A preview solve of a setup as the page would send it (`planner.run_values`), through the live solver's warm workers: the answer a
    suggestion reads its lowest margins from. 429, 504 and 503 as the live solve; a setup the values contract refuses is said by its row."""
    live: LiveSolver = request.app.state.live
    every = _every_test(request)
    email = _email(request)
    root = None if email is None else _coupon_jobs(request).root_of(email)

    def preview(content: dict[str, Any]) -> suggestions.Previewed:
        try:
            values = CouponCheckRequest(values=planner.run_values(content, every)).values_bytes()
        except (ValidationError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"the setup cannot be sent to the solver: {str(exc).splitlines()[0]}") from exc
        try:
            found = live.solve(values, every=_every_for(request, values), root=root)
        except LiveBusy as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc
        except LiveTimedOut as exc:
            raise HTTPException(status_code=504, detail=str(exc)) from exc
        except LiveRefused as exc:
            print(f"a suggestion's preview was not solved: {exc}", flush=True)  # the cause may name a folder of this machine
            raise HTTPException(status_code=503, detail="The preview could not run here, so no change is suggested. Try again in a minute.") from exc
        return suggestions.Previewed(summary=found.summary, checklist=found.checklist)

    return preview


@app.post(SUGGESTION, response_model=SuggestionOutput)
def suggest_change(problem: SuggestionRequest, actor: Actor, request: Request, response: Response) -> SuggestionOutput:
    """The lowest margin of a coupon's or a plate's setup and one change to try next (ADR-0152). The setup is previewed as it stands; the
    written rules of `suggestions` offer a few typed changes for what fails first (plies added or turned, the part made wider); each is
    previewed on a copy, and the one whose preview raises R the most, by more than 1 %, is offered, or none with the reason. No model is
    asked and nothing is kept: the page applies the change on the engineer's tap. Recorded with the setup's digest (ADR-0026)."""
    content = problem.content.model_dump()
    live: LiveSolver = request.app.state.live
    found = suggestions.suggest(content, _previewer(request), every=_every_test(request), parallel=max(1, live.workers))
    picked = found.get("suggestion") or {}
    run_id = _record(request, actor, SuggestionReceipt(setup_sha256=found["digest"]), response={
        "state": found["state"], "rule": picked.get("rule"), "before": (found.get("lowest") or {}).get("factor"),
        "after": (picked.get("after") or {}).get("factor"), "previews": found["previews"], "seconds": found["seconds"]})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return SuggestionOutput(**found)


# ----------------------------------------------------------------------------- a coupon's or a plate's search (ADR-0209 amendment 2)

SETUP_SEARCHES = "/v1/workspace/searches"
BUSY_TRIES = 3  # a preview that finds every worker busy is asked again this many times before the setup is said not worked


def _search_previewer(request: Request) -> Callable[[dict[str, Any]], suggestions.Previewed]:
    """A preview solve for a search, run in its own thread after the request has answered: as `_previewer`, but a setup that cannot be
    previewed is that setup's reason (ValueError), not the request's status; a solver that cannot run here ends the search."""
    live: LiveSolver = request.app.state.live
    every_test, plates = _every_test(request), _plates(request)
    email = _email(request)
    root = None if email is None else _coupon_jobs(request).root_of(email)

    def every_for(values: bytes) -> bool:
        if every_test:
            return True
        try:
            test = json.loads(values).get("test")
        except (ValueError, AttributeError):
            return False
        return plates and isinstance(test, str) and test.strip().lower() == PLATE_WORD

    def preview(content: dict[str, Any]) -> suggestions.Previewed:
        try:
            values = CouponCheckRequest(values=planner.run_values(content, every_test)).values_bytes()
        except (ValidationError, ValueError) as exc:
            raise ValueError(f"the setup cannot be sent to the solver: {str(exc).splitlines()[0]}") from exc
        for attempt in range(BUSY_TRIES):
            try:
                found = live.solve(values, every=every_for(values), root=root)
                return suggestions.Previewed(summary=found.summary, checklist=found.checklist)
            except LiveBusy:
                if attempt == BUSY_TRIES - 1:
                    raise ValueError("the solver stayed busy, so this setup was not previewed") from None
            except LiveTimedOut as exc:
                raise ValueError(f"its preview did not answer in time ({exc})") from exc
            except LiveRefused as exc:
                print(f"a search's preview was not solved: {exc}", flush=True)  # the cause may name a folder of this machine
                raise RuntimeError("the preview could not run here") from exc
        raise ValueError("the solver stayed busy")

    return preview


def _searches(request: Request) -> setup_search.SearchJobs:
    jobs = getattr(request.app.state, "searches", None)
    if jobs is None:
        jobs = request.app.state.searches = setup_search.SearchJobs()
    return jobs


def _search_owner(request: Request, actor: str) -> str:
    return f"{actor}|{_email(request) or ''}"


def _search_job(request: Request, actor: str, job: setup_search.SearchJob, response: Response | None = None) -> SetupSearchJob:
    """A search as it stands; once done, its answer with the Optimization agent's skills, recorded the first time it is read."""
    answer, run_id = None, None
    if job.state == "done" and job.answer is not None:
        if not job.recorded:
            job.recorded = True
            run_id = _record(request, actor, SetupSearchReceipt(search=job.id, setup_sha256=job.answer["digest"]),
                             response={**_search_record(job.answer, "factor"), "stopped": job.answer.get("stopped")})
            if run_id is not None and response is not None:
                response.headers[RUN_ID_HEADER] = str(run_id)
        answer = _searched(job.kind, job.answer, run_id)
    seconds = (job.ended or time.time()) - job.started
    return SetupSearchJob(search=job.id, kind=job.kind, state=job.state, worked=job.worked, rounds=job.rounds,
                          bounds={"tries": TRIES, "rounds": ROUNDS, "beam": BEAM, "keep": KEEP}, seconds=round(seconds, 3), reason=job.reason,
                          answer=answer)


@app.post(SETUP_SEARCHES, response_model=SetupSearchJob, status_code=202)
def start_setup_search(problem: SuggestionRequest, actor: Actor, request: Request, response: Response) -> SetupSearchJob:
    """A bounded search for a better coupon or plate (ADR-0209 amendment 2): the written rules of one suggestion (ADR-0152) applied round
    after round to the best setups found, each judged by a preview solve, at most 40 in 3 rounds, and the 3 best offered (a setup that
    fails at its load: those that hold first, the lightest first; one that holds: the most R per unit of mass added). A try is a preview,
    so a search takes from half a minute to several minutes: it runs as a job, and this answers its id (202); `GET .../{search}` answers
    it as it stands. One search runs per person at a time (429). Nothing is kept or applied. Recorded with its actor as it starts, and
    with its answer the first time it is read done."""
    content = problem.content.model_dump()
    live: LiveSolver = request.app.state.live
    preview, every = _search_previewer(request), _every_test(request)
    template = shape_tools.template_of(content)
    job = _searches(request).start(_search_owner(request, actor), template,
                                   lambda told: setup_search.search_setup(content, preview, every=every, parallel=max(1, live.workers), progress=told))
    if job is None:
        raise HTTPException(status_code=429, detail="Your last search is still running. Ask for it, or wait until it ends to start another.")
    run_id = _record(request, actor, SetupSearchReceipt(search=job.id, setup_sha256=setup_tools.content_digest(content)),
                     response={"state": "started", "kind": template})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return _search_job(request, actor, job)


@app.get(SETUP_SEARCHES + "/{search_id}", response_model=SetupSearchJob)
def read_setup_search(search_id: str, actor: Actor, request: Request, response: Response) -> SetupSearchJob:
    """A coupon's or a plate's search as it stands (ADR-0209 amendment 2): running with the setups worked so far, or its answer. 404 for
    another's, and for one this server no longer holds (an hour after it ended, or since a restart), in the same words."""
    job = _searches(request).get(_search_owner(request, actor), search_id)
    if job is None:
        raise HTTPException(status_code=404, detail="No search of yours by that id is held here any more. Start it again.")
    return _search_job(request, actor, job, response)


@app.get(PROJECTS + "/{project_id}/versions", response_model=list[ModelVersionOutput])
def project_versions(project_id: uuid.UUID, actor: Actor, request: Request,
                     limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[ModelVersionOutput]:
    """A project's last versions, the oldest of them first (ADR-0113, kept by the server since ADR-0143)."""
    engine, row = _requesters_project(request, actor, project_id)
    try:
        return [ModelVersionOutput.of(v) for v in list_versions(engine, row.id, limit)]
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc


@app.post(PROJECTS + "/{project_id}/versions", status_code=201, response_model=ModelVersionOutput)
def add_project_version(project_id: uuid.UUID, version: ModelVersionInput, actor: Actor, request: Request, response: Response) -> ModelVersionOutput:
    """A version the page settled, numbered after the project's last: 201 when it is new, 200 with the last one when the setup is the
    same as the last's."""
    engine, row = _requesters_project(request, actor, project_id)
    content = {"form": version.form, "plate": version.plate}
    try:
        kept, made = add_version(engine, row.id, made_by=version.by, why=version.why, changes=version.changes, content=content,
                                 digest=setup_tools.setup_key(content), now=dt.datetime.now(dt.timezone.utc))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    response.status_code = 201 if made else 200
    return ModelVersionOutput.of(kept)


@app.put(PROJECTS + "/{project_id}/versions/{n}/run", response_model=ModelVersionOutput)
def mark_project_version_run(project_id: uuid.UUID, n: int, run: VersionRun, actor: Actor, request: Request) -> ModelVersionOutput:
    """The run made from a version, and its answer once the page has read it."""
    engine, row = _requesters_project(request, actor, project_id)
    try:
        marked = mark_version_run(engine, row.id, n, job_id=run.job, result=None if run.result is None else run.result.model_dump())
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if marked is None:
        raise HTTPException(status_code=404, detail=f"No version {n} of this project")
    return ModelVersionOutput.of(marked)


# ----------------------------------------------------------------------------- the workspace's planner (ADR-0144)

PLANS = PROJECTS + "/{project_id}/plans"
STALE_WING = "The wing changed since this plan was made. Ask again for a new plan."


def _plans_left(request: Request, engine, email: str | None) -> int | None:
    """How many planned requests the signed-in person has left today (ADR-0144), counted since midnight UTC; None when nothing is
    counted: a request with no email, which behind Access is a service token of ours (as ADR-0139), and locally the one user."""
    if email is None:
        return None
    settings = getattr(request.app.state, "settings", None)
    cap = getattr(settings, "agent_requests_per_user_per_day", planner.AGENT_REQUESTS_DEFAULT)
    midnight = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        return max(cap - plans_since(engine, email, midnight), 0)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc


def _requesters_plan(request: Request, actor: str, project_id: uuid.UUID, plan_id: uuid.UUID):
    """A plan of one of the requester's projects; 404 otherwise, in the same words for another's as for none."""
    engine, row = _requesters_project(request, actor, project_id)
    try:
        plan = fetch_plan(engine, row.id, plan_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if plan is None:
        raise HTTPException(status_code=404, detail=f"No plan {plan_id} of yours")
    return engine, row, plan


def _plan_output(request: Request, engine, plan, version=None) -> PlanOutput:
    try:
        if version is None and plan.version_n is not None:
            version = fetch_version(engine, plan.project_id, plan.version_n)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return PlanOutput.of(plan, version, requests_left=_plans_left(request, engine, _email(request)))


def _run_settled(steps: list[dict[str, Any]], job_state: str | None) -> str | None:
    """A plan's run settled by its job's state once the job has ended (`planner.run_ended`): done, stopped or refused, or None for a
    job whose record is gone. The plan's state after it, or None when nothing changed."""
    return planner.run_ended(steps, job_state == "done", planner.RUN_LOST_NOTE if job_state is None else None)


def settle_runs(app_: FastAPI, job_id: uuid.UUID | None = None, state: str | None = None) -> int:
    """The run of each coupon's and plate's plan whose job has ended, settled from the job's own outcome (ADR-0144 amendment 2): the
    server started the job, so the server says how the run ended, and the plan reaches its end whether or not a page is open. Called
    as a job ends (`CouponJobs.on_end`), after a sweep of the jobs nothing will finish, and at startup; with no job named, the plans
    whose job ended within `planner.RUN_SWEEP_S`, and those whose job has no record once their approval is older than
    `planner.RUN_LOST_AFTER_S`, as a look at the plan reads it (`_run_end`). Housekeeping, so nothing it meets stops a start or a job's end: a plan that cannot
    be settled is said on the console by its id and the others are settled all the same (`settle_plan_runs`), and whatever else goes
    wrong, a database that does not answer included, is said there too; the next look at a plan settles it (`_settle_run`). How many
    were settled."""
    engine = getattr(app_.state, "records", None)
    if engine is None:
        return 0
    now = dt.datetime.now(dt.timezone.utc)
    try:
        return settle_plan_runs(engine, _run_settled, now, kinds=planner.RUN_KINDS, ended=planner.JOB_ENDED, job_id=job_id, state=state,
                                since=now - dt.timedelta(seconds=planner.RUN_SWEEP_S),
                                lost_before=now - dt.timedelta(seconds=planner.RUN_LOST_AFTER_S))
    except Exception as exc:  # noqa: BLE001
        print(f"the plans' runs were not settled: {str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__}", flush=True)
        return 0


class _RunEnd(NamedTuple):
    """How a plan's job stands once it has ended: its state, or None when its record is gone."""

    state: str | None


def _run_end(request: Request, plan) -> _RunEnd | None:
    """How the job of a coupon's or a plate's plan ended, as the job stands now; None while it is under way, when the plan has no run
    under way, and when the job cannot be read right now. A job with no record is lost once the plan's approval is older than
    `planner.RUN_LOST_AFTER_S`: an approval writes the job's id on the plan a moment before it starts the job."""
    if plan.kind not in planner.RUN_KINDS or plan.job_id is None:
        return None
    run = planner.step_of(plan.steps, "run")
    jobs = getattr(request.app.state, "coupon_jobs", None)
    if run is None or run["state"] != "running" or jobs is None:
        return None
    try:
        job = jobs.get(uuid.UUID(plan.job_id))
    except (ValueError, SQLAlchemyError):
        return None
    if job is None:  # no record of it: lost, unless the plan is so new that its approval may be about to start the job it names
        new = plan.approved_at is not None and dt.datetime.now(dt.timezone.utc) - plan.approved_at < dt.timedelta(seconds=planner.RUN_LOST_AFTER_S)
        return None if new else _RunEnd(None)
    return _RunEnd(job.state) if job.state in planner.JOB_ENDED else None


def _settle_run(request: Request, engine, plan):
    """A coupon's or a plate's plan with its run settled from its job as the job stands now, before the plan is read: done when the
    job is done, failed with a plain reason when the job stopped or its record is gone. The plan as it then stands."""
    end = _run_end(request, plan)
    if end is None:
        return plan
    try:
        return edit_plan(engine, plan.id, lambda steps, _job: _run_settled(steps, end.state), dt.datetime.now(dt.timezone.utc)) or plan
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc


def _plan_and_keep(request: Request, actor: str, engine, ask: str, **made: Any) -> PlanOutput:
    """One planned request kept as a row (`_make_and_keep`), as the page reads it."""
    kept, left = _make_and_keep(request, actor, engine, ask, **made)
    return PlanOutput.of(kept, requests_left=left)


def _make_and_keep(request: Request, actor: str, engine, ask: str, *, kind: str, project_id: uuid.UUID | None, base: str,
                   make: Callable[[Any], planner.Planned], calls: list[ModelCall], specialist: specialists.Specialist | statement_reader.ReaderWords,
                   past_jobs: list[dict[str, Any]] | None = None):
    """One planned request of any kind, kept as a row: `capped` with no call past the day's planned requests (every kind counted together),
    else the plan `make` makes with the request's writer. When a model was asked (a call is in `calls`), the row names the planner
    `specialist` whose words it was given, its version and its agents' (ADR-0185 amendment 4), and the asker's closed jobs `make` showed
    it beside the sentence (`past_jobs`, ADR-0222 amendment 7), by project, name and day closed, for the plan's card to name. The answer
    says how many are left today."""
    email = _email(request)
    left = _plans_left(request, engine, email)
    if left is not None and left <= 0:
        print(f"plan capped for the actor {actor}: the day's planned requests are used", flush=True)
        made = planner.Planned("capped", reason=planner.PLAN_LIMIT_REASON)
    else:
        made = make(_assistant(request, actor))
    now = dt.datetime.now(dt.timezone.utc)
    words = specialist.record() if calls else {}  # a model was asked: the words it was given, by planner, agents and versions
    beside = [{"job": job["job"], "name": job.get("name"), "closed": job.get("closed")} for job in past_jobs or []] if calls else []
    trace = _trace(request)
    if trace is not None:  # a stage's plan names the request it is part of and its stage (ADR-0191)
        words = {**words, "trace_id": trace.trace_id, "parent_id": trace.parent_id}
    try:
        kept = add_plan(engine, kind=kind, project_id=project_id, user_email=email, actor=actor, ask=ask, state=made.state, steps=made.steps,
                        base=base, question=made.question, unread=made.unread, reason=made.reason, writer=made.writer, model=made.model,
                        cases=list(made.cases), case_words=made.case, past_jobs=beside, run_card=made.run_card, created_at=now,
                        updated_at=now, **words)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    counted = planner.counted(made.state, made.writer)
    return kept, None if left is None else max(left - counted, 0)


def _plan_llm(body: PlanOutput) -> tuple[str | None, str | None]:
    return (body.writer, body.model) if body.model else (None, None)


def _plan_on_project(request: Request, actor: str, engine, row, content: dict[str, Any], ask: str, calls: list[ModelCall],
                     cases_done: list[str] | None = None) -> PlanOutput:
    """A sentence planned on a kept project by its kind's planner and kept as a plan: a wing's, or a coupon's or a plate's. The plan's
    route and a stage of a request worked as stages (ADR-0191) both plan through here, so a stage's plan is a plan like any other."""
    if row.kind == "wing":
        wing = content.get("wing")
        try:
            wing_from_dict(wing)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise HTTPException(status_code=422, detail=f"The wing cannot be read, so it cannot be planned on: {exc}") from exc
        return _plan_and_keep(request, actor, engine, ask, kind="wing", project_id=row.id, base=setup_tools.content_digest(content),
                              make=lambda assistant: planner_kinds.make_wing_plan(assistant, ask, wing, calls), calls=calls,
                              specialist=planner_kinds.WING)
    if row.kind != "fea":
        raise HTTPException(status_code=422, detail=f"a {row.kind} project has no model to plan on; the planner reads a model's setup")
    try:  # where they cannot be read nothing is taken for an answer, and what is in doubt is asked again
        asked = questions_answered(engine, planner.kind_of(content), _email(request), actor, dt.datetime.now(dt.timezone.utc) - ANSWER_WITHIN, ask)
    except SQLAlchemyError:
        asked = []
    return _plan_and_keep(request, actor, engine, ask, kind=planner.kind_of(content), project_id=row.id,
                          base=setup_tools.content_digest(content),
                          make=lambda assistant: planner.make_plan(assistant, ask, content, calls, cases_done, _every_test(request), asked), calls=calls,
                          specialist=planner.SPECIALIST)


@app.post(PLANS, response_model=PlanOutput)
def plan_a_request(project_id: uuid.UUID, problem: PlanRequest, actor: Actor, request: Request, response: Response) -> PlanOutput:
    """An engineer's sentence read into a plan of typed tool steps (ADR-0144), on a kept `fea` project or, since build step 5, a kept
    `wing` project (its plies changed, its hand calculation and its finite element check, `planner_kinds.py`): one call to the model, one
    more with the reasons when its plan fails the planner's checks, then the plan (`proposed`), the question it asks back (`question`) or
    why there is none (`refused`). With no model, `unavailable`, and the page reads the sentence as before. A signed-in person past the
    day's planned requests is answered `capped` and no model is called. Nothing changes here: the plan waits for its approval. Recorded
    as a run (ADR-0026), and each call to the model as a row of `model_calls` (ADR-0120)."""
    engine, row = _requesters_project(request, actor, project_id)
    content = dict(row.content)
    calls: list[ModelCall] = []

    def compute() -> PlanOutput:
        return _plan_on_project(request, actor, engine, row, content, problem.ask, calls, problem.cases_done)

    return _deliver(request, response, actor, problem, compute, llm_of=_plan_llm, calls=calls, endpoint=PLANS)


@app.get(PLANS + "/{plan_id}", response_model=PlanOutput)
def read_plan(project_id: uuid.UUID, plan_id: uuid.UUID, actor: Actor, request: Request) -> PlanOutput:
    """A plan as it stands (ADR-0144): its steps with their states and notes as they ran and as the page reported them, and the run
    of a coupon's or a plate's plan as its job ended it."""
    engine, _, plan = _requesters_plan(request, actor, project_id, plan_id)
    return _plan_output(request, engine, _settle_run(request, engine, plan))


@app.post(PLANS + "/{plan_id}/approve", response_model=ApproveOutput)
def approve_a_plan(project_id: uuid.UUID, plan_id: uuid.UUID, approval: ApproveRequest, actor: Actor, request: Request,
                   response: Response) -> ApproveOutput:
    """A plan approved, once (ADR-0144). In order: its changes applied and kept as a version by `assistant` with the ask as why, in one
    transaction (409 when it is no plan to approve, or the project changed since `base`); the setup check of the values the page would
    send (a check that does not pass stops the plan at its check step, with its lines as the note, and nothing runs); the run, started as
    `POST /v1/coupon-jobs` starts one, with its limits and headers (a start refused, by a busy solver or the day's cap on analyses, stops
    the plan at its run step with the reason, answered 200). The answer is the plan, the project, the version, the job and the check."""
    engine, row, plan = _requesters_plan(request, actor, project_id, plan_id)
    if plan.state != "proposed":
        raise HTTPException(status_code=409, detail="This plan was approved already, or it is not a plan to approve. Ask again for a new one.")
    _stage_names_plan(engine, row, plan)
    content = dict(row.content)
    if approval.base != plan.base or setup_tools.content_digest(content) != plan.base:
        raise HTTPException(status_code=409, detail=STALE_WING if plan.kind == "wing" else "The model changed since this plan was made. Ask again for a new plan.")
    steps = [dict(step) for step in plan.steps]
    if plan.kind == "wing":
        return _approve_wing_plan(request, actor, response, approval, engine, row, plan, content, steps)
    runs = planner.step_of(steps, "run") is not None
    jobs = _coupon_jobs(request) if runs else None  # 503 before anything is applied when this server runs no analysis

    def compute() -> ApproveOutput:
        now = dt.datetime.now(dt.timezone.utc)
        changes = planner.changes_of(steps)
        changed = setup_tools.change_setup(content, changes) if changes else None
        if changed is not None and not changed.ok:  # the setup is the plan's own, so its preview stands; a refusal here is a changed model
            raise HTTPException(status_code=409, detail="The model changed since this plan was made. Ask again for a new plan.")
        never = [] if changed is None else _never_as_set(content, changed.content, changes, _every_test(request))
        if never:  # a plan kept before plans were held to this (ADR-0144 amendments 43 and 45): nothing of it is applied
            raise HTTPException(status_code=409, detail=f"Nothing was changed: {'; '.join(r['reason'] for r in never)}. Ask again for a new plan.")
        planner.settle(steps, planner.CHANGE_TOOLS, "done")
        try:
            kept, project, version = approve_plan(
                engine, plan.id, row.id, base=plan.base, digest_of=setup_tools.content_digest, content=None if changed is None else changed.content,
                why=plan.ask, changes=[] if changed is None else changed.done, version_digest=None if changed is None else setup_tools.setup_key(changed.content),
                steps=steps, now=now)
        except PlanTaken as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc

        def named(job_id: uuid.UUID) -> None:
            """The plan written with its run under way and the job that run is about to be started as."""
            update_plan(engine, plan.id, steps=steps, state=planner.plan_state(steps), job_id=str(job_id), updated_at=dt.datetime.now(dt.timezone.utc))

        check, job = None, None
        try:
            if jobs is not None:
                check, job = _check_and_run(request, actor, jobs, response, steps, dict(project.content), row.id, named)
            kept = update_plan(engine, plan.id, steps=steps, state=planner.plan_state(steps), job_id=None if job is None else str(job.id),
                               updated_at=dt.datetime.now(dt.timezone.utc))
            if job is not None and version is not None:
                version = mark_version_run(engine, row.id, version.n, job_id=str(job.id), result=None) or version
            if check is not None and check.designation and check.designation != project.designation:
                project = update_project(engine, row.id, designation=check.designation)
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        except LookupError as exc:  # the project and its plans were deleted meanwhile
            raise HTTPException(status_code=404, detail=f"No plan {plan_id} of yours") from exc
        job_output = None
        if job is not None:
            with jobs.lock:
                job_output = CouponJobOutput.of(job)
        return ApproveOutput(plan=_plan_output(request, engine, kept, version), project=ProjectOutput.of(project),
                             version=None if version is None else ModelVersionOutput.of(version), job=job_output, check=check)

    return _deliver(request, response, actor, approval, compute, endpoint=PLANS + "/{plan_id}/approve")


def _check_and_run(request: Request, actor: str, jobs: CouponJobs, response: Response, steps: list[dict[str, Any]], content: dict[str, Any],
                   project_id: uuid.UUID, named: Callable[[uuid.UUID], None]) -> tuple[CouponCheckResponse | None, Job | None]:
    """An approved plan's check and run, with its steps set in place as they end: the setup check of the values the page sends for the
    setup as it now stands (`workspaceValues`); when it passes, the run, as the page starts it (by the form's Filled in by or "studio",
    over the coupon's earlier attempts when it has some, and no PDF). A check that does not pass, or a start refused, stops the plan at
    that step with the reason. The job's id is chosen here and the plan is written with it (`named`) before the job is started, so no
    job runs that its plan does not name; what `named` raises is the caller's, and nothing has been started then. A start that fails
    in any other way and leaves no job stops the plan at its run step too, in plain words, so the plan names no job that does not
    exist; the changes stand as the version they were kept as, and the engineer asks for the run again."""
    check_n = planner.step_of(steps, "check")["n"]
    run_n = planner.step_of(steps, "run")["n"]
    another = None if _every_test(request) or planner.is_plate(content) else planner.not_run_here(content)
    if another:  # a plan kept before plans asked about it: its run would answer for a plain pulled strip (ADR-0144 amendment 45)
        planner.stop_at(steps, check_n, another)
        return None, None
    values = planner.run_values(content, _every_test(request))
    try:
        asked = CouponCheckRequest(values=values, project_id=str(project_id))
        found = jobs.check(asked.values_bytes(), every=_every_for(request, asked.values_bytes), user_email=_email(request))
    except (ValidationError, ValueError, CheckTimedOut, JobRefused) as exc:
        planner.stop_at(steps, check_n, str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__)
        return None, None
    checklist = found["checklist"]
    check = CouponCheckResponse(run_id=None, state=checklist["state"], designation=checklist.get("designation"), checklist=checklist,
                                preview=found["preview"])
    if check.state != "ready":
        planner.stop_at(steps, check_n, planner.check_note(checklist))
        return check, None
    planner.settle(steps, ("check",), "done")
    try:
        job_request = CouponJobRequest(values=values, run_by=planner.run_by(content), replace=bool(checklist.get("coupon_exists")), pdf=False,
                                       project_id=str(project_id))
    except ValidationError as exc:
        planner.stop_at(steps, run_n, str(exc).splitlines()[0])
        return check, None
    job_id = uuid.uuid4()
    planner.settle(steps, ("run",), "running")
    named(job_id)
    try:
        job = _start_job(request, actor, jobs, job_request, response, project_id, job_id=job_id)
    except (JobBusy, JobLimited, JobRefused, ValidationError) as exc:
        planner.stop_at(steps, run_n, str(exc).splitlines()[0])
        return check, None
    except Exception as exc:  # noqa: BLE001  the start itself failed: a disk that is full, no thread to run it on
        try:
            kept = jobs.get(job_id) is not None
        except Exception:  # noqa: BLE001  whether it left a job cannot be read now: the plan goes on naming it, and a sweep settles it
            kept = True
        if kept:  # the start left a job: the plan names it, and that job's own end settles the run
            raise
        print(f"job {job_id} of a plan was not started: {exc.__class__.__name__}: {str(exc).splitlines()[0] if str(exc) else ''}", flush=True)
        planner.stop_at(steps, run_n, planner.RUN_START_FAILED_NOTE)
        return check, None
    return check, job


def _approve_wing_plan(request: Request, actor: str, response: Response, approval: ApproveRequest, engine, row, plan, content: dict[str, Any],
                       steps: list[dict[str, Any]]) -> ApproveOutput:
    """A wing's plan approved, once (ADR-0144, build step 5). In order: its changes of plies made by the engine (`change_wing`) and the
    wing project's content replaced, in one transaction with the stale check (409 when the project changed since `base`); no version is
    kept here, since a wing's versions are the browser's (ADR-0122): the page keeps one by `assistant` with the ask as why; then each run
    in its order, the hand calculation (its report and views among the runs) and the finite element check, started as `POST
    /v1/wings/checks` starts one, for this project, with its limits and headers (a start refused, by a busy solver or the day's cap on
    analyses, stops the plan at its check step with the reason). The page polls the check at `/v1/wings/checks/{job}` and reports it."""
    jobs = _coupon_jobs(request) if planner.step_of(steps, "check") is not None else None  # 503 before anything changes with no solver here

    def compute() -> ApproveOutput:
        try:
            wing = planner_kinds.changed_wing(content["wing"], steps)
        except (ValueError, TypeError, KeyError, ValidationError) as exc:  # the plan's own wing took its changes: a refusal here is a changed one
            raise HTTPException(status_code=409, detail=STALE_WING) from exc
        planner.settle(steps, planner_kinds.WING_CHANGES, "done")
        try:
            kept, project, _ = approve_plan(engine, plan.id, row.id, base=plan.base, digest_of=setup_tools.content_digest,
                                            content=None if wing is None else {**content, "wing": wing}, why=plan.ask, changes=[], version_digest=None,
                                            steps=steps, now=dt.datetime.now(dt.timezone.utc), versioned=False)
        except PlanTaken as exc:
            raise HTTPException(status_code=409, detail=STALE_WING if str(exc) == STALE_PLAN else str(exc)) from exc
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        runs, job = _wing_runs(request, actor, jobs, response, steps, dict(project.content["wing"]), row.id)
        try:
            kept = update_plan(engine, plan.id, steps=steps, state=planner.plan_state(steps), job_id=None if job is None else str(job.id),
                               updated_at=dt.datetime.now(dt.timezone.utc))
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        except LookupError as exc:  # the project and its plans were deleted meanwhile
            raise HTTPException(status_code=404, detail=f"No plan {plan.id} of yours") from exc
        return ApproveOutput(plan=_plan_output(request, engine, kept), project=ProjectOutput.of(project), version=None, job=None, check=None,
                             runs=runs)

    return _deliver(request, response, actor, approval, compute, endpoint=PLANS + "/{plan_id}/approve", recorded=_approval_summary)


def _approval_summary(body: BaseModel) -> dict[str, Any]:
    """An approval's record: the plan as it then stands, the project's or the repair's description, and each run as its own route keeps it."""
    kept = body.model_dump(mode="json", exclude={"run_id", "runs", "project"})
    project = getattr(body, "project", None)
    if project is not None:
        kept["project"] = {"id": project.id, "kind": project.kind, "content": project.content}
    kept["runs"] = [{"n": run.n, "tool": run.tool, "answer": planner_kinds.run_summary(run.tool, run.answer)} for run in body.runs]
    return kept


def _wing_runs(request: Request, actor: str, jobs: CouponJobs | None, response: Response, steps: list[dict[str, Any]], wing: dict[str, Any],
               project_id: uuid.UUID) -> tuple[list[PlanRun], Job | None]:
    """A wing plan's runs in their order, with their steps set in place as they end: the hand calculation worked by the engine at once,
    and the finite element check started as a job for the project, its step `running` until the page reports it. A run that cannot be
    made stops the plan at its step with the reason, and nothing after it runs."""
    runs: list[PlanRun] = []
    job = None
    for step in steps:
        if step["tool"] not in planner_kinds.WING_RUNS or step["state"] != "planned":
            continue
        n = step["n"]
        try:
            stated, envelope = wing_from_dict(wing)
        except (ValueError, TypeError, KeyError) as exc:
            planner.stop_at(steps, n, str(exc) or exc.__class__.__name__)
            break
        if step["tool"] == "analyze":
            try:
                result = analyze_wing(stated, envelope)
                report = wing_report(result, wing["units"], wing["envelope"]["speed_unit"])
                views = wing_views(result, wing["units"])
                if not (_finite(report) and _finite(views)):
                    raise FloatingPointError("Non-finite result")
            except (ValueError, TypeError, KeyError, np.linalg.LinAlgError, FloatingPointError, OverflowError, ZeroDivisionError) as exc:
                planner.stop_at(steps, n, "These values do not give a finite, solvable wing. Check the values and their units."
                                if isinstance(exc, (FloatingPointError, OverflowError, ZeroDivisionError, np.linalg.LinAlgError)) else str(exc))
                break
            runs.append(PlanRun(n=n, tool="analyze", answer=WingAnswer(engine_version=version("anisotropy-engine"), wing=wing, report=report, views=views)
                                .model_dump(mode="json", exclude={"run_id"})))
            planner.settle([step], ("analyze",), "done")
            continue
        try:
            job = jobs.start_wing(actor, {"kind": WING, "wing": stated.name, "description": wing}, user_email=_email(request), project_id=project_id)
        except (JobBusy, JobLimited) as exc:
            planner.stop_at(steps, n, str(exc).splitlines()[0])
            break
        except JobRefused as exc:
            print(f"a plan's wing check not started: {exc}", flush=True)
            planner.stop_at(steps, n, "The check could not be started right now. Try again in a minute.")
            break
        response.headers["Location"] = f"{WING_CHECKS}/{job.id}"
        if job.state == "queued":
            response.headers[ENQUEUE_HEADER] = str(job.id)
        runs.append(PlanRun(n=n, tool="check", answer=_wing_check_output(jobs, job).model_dump(mode="json")))
        planner.settle([step], ("check",), "running")
    return runs, job


def _reported_by(kind: str) -> tuple[str, ...]:
    """The steps the page carries and reports, by what the plan plans on."""
    return planner_kinds.REPORTED.get(kind, planner.REPORTED)


@app.post(PLANS + "/{plan_id}/steps/{n}", response_model=PlanOutput)
def report_plan_step(project_id: uuid.UUID, plan_id: uuid.UUID, n: int, report: StepReport, actor: Actor, request: Request) -> PlanOutput:
    """A step the page carries reported as it goes (ADR-0144): the run as its job ends, the `qa` read from the result's own checks, the
    `answer` through the result answers; on a wing, its finite element check as its job ends and its answers. A failed step stops the
    plan and skips the steps after it; once every step is done or skipped the plan is `done`. 409 for a plan not yet approved, a step of
    the server's (a coupon's `check`, a change, a wing's hand calculation) or a step that ended otherwise."""
    engine, _, plan = _requesters_plan(request, actor, project_id, plan_id)
    if plan.state not in ("approved", "running", "done", "stopped"):
        raise HTTPException(status_code=409, detail="This plan is not approved, so it has no step to report.")
    end = _run_end(request, plan)  # how the plan's job ended, when it has: read before the row is locked

    def edit(steps: list[dict[str, Any]], job_id: str | None) -> str:
        if plan.kind not in planner.RUN_KINDS:
            return planner.report_step(steps, n, report.state, report.note, _reported_by(plan.kind))
        if end is not None and job_id == plan.job_id:
            _run_settled(steps, end.state)  # the run as its job ended it, before the step reported is judged
        return planner.report_run_plan(steps, n, report.state, report.note, job=job_id is not None)

    try:
        edited = edit_plan(engine, plan.id, edit, dt.datetime.now(dt.timezone.utc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except planner.StepRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if edited is None:
        raise HTTPException(status_code=404, detail=f"No plan {plan_id} of yours")
    return _plan_output(request, engine, edited)


# ----------------------------------------------------------------------------- the uploads from Abaqus (ADR-0094 part 6, step 5)

def _uploads(request: Request) -> Uploads:
    uploads = getattr(request.app.state, "uploads", None)
    if uploads is None:
        raise HTTPException(status_code=503, detail="Uploads are not set up: the API was started without its startup step")
    return uploads


@app.get(ABAQUS_EXCHANGE, response_model=AbaqusExchange)
def abaqus_exchange(request: Request) -> AbaqusExchange:
    """What the page's card may offer here (ADR-0094 step 6); the page asks once. `uploads` is false when run records are off, since
    an upload's row is where its owner is kept. `connector_route` says whether a bundle sent with an upload token alone arrives:
    with no sign-in in front of the API it does; behind Cloudflare Access only when ANISOTROPY_CONNECTOR_UPLOADS=on (the Access
    application must let the path through as well, which this API cannot see). Not a run: nothing is computed or recorded."""
    state = request.app.state
    behind_access = getattr(state, "access_verifier", None) is not None
    try:
        release = connector_release()
    except ToolFailed:
        release = {"version": None, "sha256": None}  # the card then shows the download without them
    return AbaqusExchange(uploads=getattr(state, "records", None) is not None and getattr(state, "uploads", None) is not None,
                          connector_route=not behind_access or bool(getattr(state, "connector_uploads", False)),
                          max_bundle_bytes=MAX_BUNDLE_BYTES, max_uploads=MAX_UPLOADS, max_tokens=MAX_TOKENS,
                          connector_version=release["version"], connector_sha256=release["sha256"])


@app.get(ABAQUS_CONNECTOR)
def abaqus_connector(request: Request) -> Response:
    """The connector as one zip (ADR-0094 step 6): the four files a user keeps in one folder and the note of its commands, written
    by `fea/tools/abaqus_upload.py connector`. The same for every requester; nothing of theirs is in it."""
    try:
        path = _uploads(request).connector()
    except ToolFailed as exc:
        raise HTTPException(status_code=503, detail=f"The connector could not be handed out: {exc}") from exc
    return FileResponse(path, media_type="application/zip", filename=path.name)


@app.get(ABAQUS_CONNECTOR + "/security-note")
def abaqus_connector_note() -> Response:
    """What the connector installs, reads and sends, as plain text (ADR-0094 amendment 3): the same words as SECURITY.txt in its zip,
    for whoever decides whether it may be installed, before anything is downloaded. The same for every requester."""
    try:
        text = CONNECTOR_NOTE.read_text(encoding="utf-8")
    except OSError as exc:
        raise HTTPException(status_code=503, detail="The connector's security note could not be read.") from exc
    return Response(text, media_type="text/plain; charset=utf-8", headers={"Content-Disposition": 'inline; filename="anisotropy-connector-SECURITY.txt"'})


@app.post(UPLOAD_TOKENS, status_code=201, response_model=UploadTokenCreated)
def create_upload_token(wanted: UploadTokenInput, actor: Actor, request: Request) -> UploadTokenCreated:
    """A token for the connector (ADR-0094 part 6): what `anisotropy_connector.py --send` sends a bundle with, in the name of who
    created it. The token is in this answer and nowhere else: the API keeps its SHA-256 only. At most a few live tokens per person;
    cancel one to make another."""
    engine = _records_engine(request)
    token, digest, hint = new_token()
    try:
        if live_upload_tokens(engine, actor=actor, user_email=_email(request)) >= MAX_TOKENS:
            raise HTTPException(status_code=429, detail=f"You have {MAX_TOKENS} tokens that are not cancelled; cancel one to create another")
        row = insert_upload_token(engine, token_id=uuid.uuid4(), actor=actor, user_email=_email(request), name=wanted.name, token_sha256=digest,
                                  hint=hint, now=dt.datetime.now(dt.timezone.utc))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return UploadTokenCreated.with_token(row, token)


@app.get(UPLOAD_TOKENS, response_model=list[UploadTokenOutput])
def list_upload_tokens_endpoint(actor: Actor, request: Request) -> list[UploadTokenOutput]:
    """The requester's tokens, newest first, the cancelled ones among them; never a token itself."""
    engine = _records_engine(request)
    try:
        rows = list_upload_tokens(engine, actor=actor, user_email=_email(request))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return [UploadTokenOutput.of(row) for row in rows]


@app.delete(UPLOAD_TOKENS + "/{token_id}", response_model=UploadTokenOutput)
def cancel_upload_token(token_id: uuid.UUID, actor: Actor, request: Request) -> UploadTokenOutput:
    """Cancel a token: from now on a bundle sent with it is refused. Its row stays, so the uploads it sent still name it. 404 for a
    token that is not the requester's."""
    engine = _records_engine(request)
    try:
        row = revoke_upload_token(engine, token_id, actor=actor, user_email=_email(request), now=dt.datetime.now(dt.timezone.utc))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if row is None:
        raise HTTPException(status_code=404, detail=f"No token {token_id} of yours")
    return UploadTokenOutput.of(row)


def _owner_words(actor: str, user_email: str | None) -> str:
    """Whose account a token or a code is for, as a machine shows it to its user before it connects."""
    return user_email if user_email is not None else f"the local user {actor}"


@app.post(PAIRING_CODES, status_code=201, response_model=PairingCode)
def create_pairing_code(actor: Actor, request: Request) -> PairingCode:
    """A one-time code that connects the requester's machine to their account (ADR-0094 amendment 1). The page puts it in a link
    that the machine's helper opens; the helper swaps it at `POST /v1/connector/pair` for an upload token of its own, so no token is
    copied by hand. The code is in this answer and nowhere else, lasts a few minutes and is good for one swap; asking again ends
    the earlier one."""
    engine = _records_engine(request)
    code, digest = new_pairing_code()
    now = dt.datetime.now(dt.timezone.utc)
    try:
        row = insert_pairing_code(engine, code_id=uuid.uuid4(), actor=actor, user_email=_email(request), code_sha256=digest, now=now,
                                  expires_at=now + dt.timedelta(minutes=PAIRING_MINUTES))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return PairingCode(code=code, expires_at=row.expires_at.isoformat(), minutes=PAIRING_MINUTES)


@app.post(CONNECTOR_PAIR, response_model=Paired)
def pair_machine(wanted: PairInput, request: Request) -> Paired:
    """A machine swaps its one-time code for an upload token (ADR-0094 amendment 1). No sign-in and no token: the code is the proof,
    made minutes ago by a signed-in page. With `look` nothing is swapped and the answer only says whose account the code is for, so
    the machine asks its user before it connects. 401 for a code that is unknown, used or ended, in the same words. Behind
    Cloudflare Access this route is reachable only when ANISOTROPY_CONNECTOR_UPLOADS=on and the Access application lets the path
    through."""
    engine = _records_engine(request)
    now = dt.datetime.now(dt.timezone.utc)
    refused = HTTPException(status_code=401, detail=f"This code is not one of ours, was used already, or is older than {PAIRING_MINUTES} minutes. "
                                                    "Click Connect this PC on the site again")
    digest = token_digest(wanted.code)
    try:
        if wanted.look:
            with_code = fetch_pairing_code(engine, digest, now)
            if with_code is None:
                raise refused
            return Paired(owner=_owner_words(with_code.actor, with_code.user_email))
        code = claim_pairing_code(engine, digest, now)
        if code is None:
            raise refused
        if live_upload_tokens(engine, actor=code.actor, user_email=code.user_email) >= MAX_TOKENS:
            raise HTTPException(status_code=429, detail=f"This account has {MAX_TOKENS} upload keys that are not cancelled. Cancel one on the site, then "
                                                        "click Connect this PC again")
        token, token_sha, hint = new_token()
        name = wanted.name.strip() or "a connected PC"
        row = insert_upload_token(engine, token_id=uuid.uuid4(), actor=code.actor, user_email=code.user_email, name=name, token_sha256=token_sha, hint=hint, now=now)
        name_pairing_token(engine, code.id, row.id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return Paired(owner=_owner_words(code.actor, code.user_email), token=token, token_id=str(row.id), name=row.name)


async def _read_bundle(request: Request) -> bytes:
    """The request's body, a bundle's zip as it is, refused past the size a bundle may have before more of it is read."""
    too_large = HTTPException(status_code=413, detail=f"A bundle is at most {MAX_BUNDLE_BYTES} bytes as sent")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_BUNDLE_BYTES:
        raise too_large
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) > MAX_BUNDLE_BYTES:
            raise too_large
    if not received:
        raise HTTPException(status_code=422, detail="The request has no body: send the bundle's zip, <job>-anisotropy.zip, as the body")
    return bytes(received)


def _token_owner(request: Request, authorization: Annotated[str | None, Header()] = None):
    """Who the connector's request speaks for: the owner of the upload token it carries. 401 for no token, an unknown one or a
    cancelled one, in the same words, before any of the body is read."""
    engine = _records_engine(request)
    token = bearer(authorization)
    try:
        row = None if token is None else use_upload_token(engine, token_digest(token), dt.datetime.now(dt.timezone.utc))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if row is None:
        raise HTTPException(status_code=401, headers={"WWW-Authenticate": "Bearer"}, detail=(
            "This route takes a bundle sent with an upload token, and the request carries none that stands: create one on the site and "
            "send it as  Authorization: Bearer <token>  (a cancelled token is refused)"))
    return row


async def _connector_bundle(request: Request, owner=Depends(_token_owner)):
    return owner, await _read_bundle(request)


def _connector_run_script(job_id: uuid.UUID, request: Request, owner) -> tuple[str, str]:
    """(the build script of a finished run of the token's owner, the coupon's name as a plain name). 404 for any other run, in the
    same words as for none, so no run is confirmed to a stranger. Nothing is changed."""
    jobs = _coupon_jobs(request)
    job = jobs.get(job_id)
    mine = job is not None and (job.user_email == owner.user_email if owner.user_email is not None else job.user_email is None and job.actor == owner.actor)
    if not mine:
        raise HTTPException(status_code=404, detail=f"No run {job_id} of yours")
    if job.state != "done":
        raise HTTPException(status_code=409, detail=f"Run {job_id} is {job.state}; its coupon for Abaqus is there once it is done")
    try:
        path = jobs.output_file(job, "abaqus_build")
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Run {job_id} has no build script for Abaqus: only an unnotched tension run has one") from exc
    except (FileNotFoundError, PermissionError) as exc:
        print(f"coupon job {job_id}: no build script: {exc}", flush=True)
        raise HTTPException(status_code=404, detail="This run's files are no longer available. Run the analysis again from your project.") from exc
    coupon = "".join(c for c in str((job.outcome or {}).get("coupon") or "coupon") if c.isalnum() or c in "-_.") or "coupon"
    return path.read_text(encoding="utf-8"), coupon


@app.get(CONNECTOR_RUNS + "/{job_id}/coupon")
def connector_coupon(job_id: uuid.UUID, request: Request, owner=Depends(_token_owner)) -> JSONResponse:
    """A run's coupon as data for the machine of the run's owner (ADR-0094 amendment 4): the numbers and names its build script
    states, read from the script and never run (`abaqus_coupon.coupon_data`), as one JSON object of the format `anisotropy-coupon/1`.
    The connector checks it and builds the model with code of its own, so a click on Send to Abaqus moves no code to the PC. Asked
    with an upload token and answered only for a finished run of the token's owner, as the build script is. Behind Cloudflare Access
    this route is reachable only when ANISOTROPY_CONNECTOR_UPLOADS=on and the Access application lets the path through."""
    script, coupon = _connector_run_script(job_id, request, owner)
    plain = "".join(c for c in coupon if c.isascii())[:80]  # the name of a folder on the PC, which the connector checks again
    try:
        data = coupon_data(script, plain if plain[:1].isalnum() else "coupon")
    except NotABuildScript as exc:
        print(f"coupon job {job_id}: its build script is not read as data: {exc}", flush=True)
        raise HTTPException(status_code=409, detail="This run's files do not state its coupon for Abaqus. Run the analysis again from your project.") from exc
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


@app.get(CONNECTOR_RUNS + "/{job_id}/build-script")
def connector_build_script(job_id: uuid.UUID, request: Request, owner=Depends(_token_owner)) -> Response:
    """The script that builds a run's coupon in Abaqus/CAE, for the machine of the run's owner (ADR-0094 amendment 1): asked with an
    upload token, answered only for a finished run of the token's owner. 404 for any other run, in the same words as for none, so no
    run is confirmed to a stranger. Nothing is changed. Connectors before 0.7.0 ask for it and run it; since amendment 4 the
    connector asks for the coupon as data instead (`connector_coupon`), and this route stays for the PCs that are not yet set up
    again. Behind Cloudflare Access this route is reachable only when ANISOTROPY_CONNECTOR_UPLOADS=on and the Access application
    lets the path through."""
    script, coupon = _connector_run_script(job_id, request, owner)
    return Response(script, media_type="text/x-python; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{coupon}-build.py"', "X-Anisotropy-Coupon": coupon})


def _requesters_upload(request: Request, actor: str, upload_id: uuid.UUID, *, reading: bool):
    """The upload by its id when it is the requester's; when only reading, also when the requester is a founder (ADR-0094 part 6). 404
    otherwise, so no upload is confirmed to a stranger."""
    engine = _records_engine(request)
    try:
        row = fetch_upload(engine, upload_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    mine = row is not None and owns_project(row, actor, _email(request))
    if row is None or not (mine or (reading and _uploads(request).sees_all(_email(request)))):
        raise HTTPException(status_code=404, detail=f"No upload {upload_id} of yours")
    return engine, row


def _our_run(request: Request, row, job_id: uuid.UUID | None) -> Job:
    """The finished run of ours an upload stands beside: the job named, or, with none named, the owner's newest finished job of the
    coupon the bundle names. Raises `NotCompared` with the reason when there is none."""
    jobs = _coupon_jobs(request)
    if job_id is None:
        if not row.coupon:
            raise NotCompared("the bundle names no coupon of ours (the connector's --coupon) and no run was named: name one with job_id")
        found = latest_done_job(request.app.state.records, coupon=row.coupon, actor=row.actor, user_email=row.user_email)
        if found is None:
            raise NotCompared(f"you have no finished run of {row.coupon} here to stand beside it: run the coupon, or name a run with job_id")
        job_id = found.id
    job = jobs.get(job_id)
    # a run named by its id must be the upload's owner's own (ADR-0104); locally, with no sign-in and no email, any run is
    owner = row.user_email if row.user_email is not None or getattr(request.app.state, "access_verifier", None) is not None else EVERYONE
    if job is None or not _theirs(owner, job.user_email):
        raise NotCompared(f"there is no coupon job {job_id}")
    if job.state != "done":
        raise NotCompared(f"coupon job {job_id} is {job.state}; an upload stands beside a run that is done")
    return job


def _compare_upload(request: Request, row, job_id: uuid.UUID | None, *, asked: bool):
    """Put the stored bundle beside a run of ours and write the job, the verdict and the comparison to its row. When no comparison
    can be made: at an upload (`asked` False) the row keeps the reason and the upload stands; when the owner asked for this comparison,
    the reason is the answer, 409 or 503, and the row keeps what it had."""
    uploads, engine = _uploads(request), request.app.state.records
    try:
        if not row.in_scope:
            raise NotCompared("the bundle is out of the comparison's scope; the upload's facts say what our reader did not take")
        job = _our_run(request, row, job_id)
        with uploads.folder() as folder:
            bundle = Path(folder) / "bundle.zip"
            try:
                uploads.store.get(row.object_key, bundle)
                ours, deck = ours_of(_coupon_jobs(request), job, Path(folder) / "ours")
            except NotCompared:
                raise
            except Exception as exc:  # the store's own errors or the disk's
                raise ToolFailed(f"the files could not be fetched: {str(exc).splitlines()[0] if str(exc) else type(exc).__name__}") from exc
            found = uploads.compare(bundle, ours, deck)
        found["compared_by"] = {"api": version("anisotropy-api"), "git_commit": getattr(request.app.state, "git_commit", None)}
        return update_upload(engine, row.id, job_id=job.id, verdict=found["verdict"], comparison=found,
                             compared_at=dt.datetime.now(dt.timezone.utc), not_compared=None)
    except (NotCompared, ToolFailed) as exc:
        failed = isinstance(exc, ToolFailed)
        if asked:
            raise HTTPException(status_code=503 if failed else 409, detail=f"Not compared: {exc}") from exc
        try:
            return update_upload(engine, row.id, not_compared=f"the comparison did not run: {exc}" if failed else str(exc))
        except SQLAlchemyError as inner:
            raise _database_error(inner) from inner
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc


def _receive_upload(request: Request, data: bytes, *, actor: str, user_email: str | None, token_id: uuid.UUID | None, may_train: bool,
                    job_id: uuid.UUID | None) -> UploadOutput:
    """Check the bundle, store it under its own prefix with its owner's row, and put it beside a run of ours when there is one."""
    engine, uploads = _records_engine(request), _uploads(request)
    try:
        if count_uploads(engine, actor=actor, user_email=user_email) >= MAX_UPLOADS:
            raise HTTPException(status_code=429, detail=f"You have {MAX_UPLOADS} uploads stored; delete one to send another")
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    upload_id = uuid.uuid4()
    key = upload_key(str(upload_id))
    with uploads.folder() as folder:
        bundle = Path(folder) / "bundle.zip"
        bundle.write_bytes(data)
        try:
            facts = uploads.check(bundle)
        except UploadRefused as exc:
            raise HTTPException(status_code=422, detail="Not a bundle this version takes, so nothing was stored: " + "; ".join(exc.problems)) from exc
        except ToolFailed as exc:
            raise HTTPException(status_code=503, detail=f"The bundle was not checked, so nothing was stored: {exc}") from exc
        stated = facts["bundle"]
        try:
            uploads.store.put(key, bundle, "application/zip", f'attachment; filename="{upload_id}.zip"')
        except Exception as exc:  # boto3 raises its own families, the disk OSError: either way the bundle is not kept
            raise HTTPException(status_code=503, detail=f"The bundle could not be stored: {str(exc).splitlines()[0] if str(exc) else type(exc).__name__}") from exc
    try:
        row = insert_upload(engine, id=upload_id, actor=actor, user_email=user_email, token_id=token_id, created_at=dt.datetime.now(dt.timezone.utc),
                            bundle_sha256=hashlib.sha256(data).hexdigest(), bundle_bytes=len(data), object_key=key, units=stated["units"],
                            job=stated.get("job"), coupon=stated.get("coupon"), in_scope=bool(facts["in_scope"]), facts=facts, may_train=may_train)
    except SQLAlchemyError as exc:
        try:
            uploads.store.delete(key)  # no row names it, so nobody could ever read or delete it
        except Exception:  # noqa: BLE001
            print(f"the bundle {key} was stored and its row was not written; it could not be removed either", flush=True)
        raise _database_error(exc) from exc
    return UploadOutput.of(_compare_upload(request, row, job_id, asked=False))


OurRun = Annotated[uuid.UUID | None, Query(description="the finished coupon job of ours to compare beside; default the owner's newest of the bundle's coupon")]


@app.post(UPLOADS, status_code=201, response_model=UploadOutput)
def send_upload(actor: Actor, request: Request, data: Annotated[bytes, Depends(_read_bundle)], job_id: OurRun = None, may_train: bool = False) -> UploadOutput:
    """Send a bundle from the signed-in browser (ADR-0094 step 5): the request's body is the zip the connector wrote. It is checked
    by `fea/tools/abaqus_upload.py check`; one that breaks the format is refused with every reason, 422, and nothing is stored. A bundle
    is stored under its own prefix and belongs to the requester: the signed-in email behind Cloudflare Access, the actor locally. It
    is then put beside a finished run of ours, the job `job_id` names or the requester's newest of the coupon the bundle names, and
    the answer carries the verdict and the comparison, or `not_compared` with the reason. `may_train` is the box of part 6, off unless
    sent. 413 past the size a bundle may have, 429 past the number a person may store."""
    return _receive_upload(request, data, actor=actor, user_email=_email(request), token_id=None, may_train=may_train, job_id=job_id)


@app.post(CONNECTOR_UPLOADS, status_code=201, response_model=UploadOutput)
def send_upload_from_connector(request: Request, sent: Annotated[tuple, Depends(_connector_bundle)], job_id: OurRun = None) -> UploadOutput:
    """Send a bundle from the connector (ADR-0094 step 5): `anisotropy_connector.py --send` under the user's own Abaqus, with an upload
    token as `Authorization: Bearer <token>`. The upload belongs to who created the token; everything else is `POST /v1/abaqus-uploads`.
    401 without a token that stands, a cancelled one included. Behind Cloudflare Access this route is reached without Access's token
    only when ANISOTROPY_CONNECTOR_UPLOADS=on and the Access application lets the path through."""
    owner, data = sent
    return _receive_upload(request, data, actor=owner.actor, user_email=owner.user_email, token_id=owner.id, may_train=False, job_id=job_id)


@app.get(UPLOADS, response_model=list[UploadOutput])
def list_uploads_endpoint(actor: Actor, request: Request, limit: Annotated[int, Query(ge=1, le=200)] = 50, job_id: uuid.UUID | None = None,
                         mine: bool = False) -> list[UploadOutput]:
    """The requester's uploads, newest first, without their facts and comparisons; a founder named in the settings sees every
    owner's (ADR-0094 part 6) unless `mine` asks for the requester's own alone, as the page's card does. With `job_id`, only those
    that stand beside that run of ours."""
    engine = _records_engine(request)
    try:
        rows = list_uploads(engine, actor=actor, user_email=_email(request), everyone=not mine and _uploads(request).sees_all(_email(request)),
                            limit=limit, job_id=job_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return [UploadOutput.of(row, full=False) for row in rows]


@app.get(UPLOADS + "/{upload_id}", response_model=UploadOutput)
def upload_detail(upload_id: uuid.UUID, actor: Actor, request: Request) -> UploadOutput:
    """One upload with what the check found and, once compared, the comparison. 404 for anyone but its owner and the founders."""
    _engine, row = _requesters_upload(request, actor, upload_id, reading=True)
    return UploadOutput.of(row)


@app.get(UPLOADS + "/{upload_id}/bundle")
def upload_bundle(upload_id: uuid.UUID, actor: LinkActor, request: Request) -> Response:
    """The bundle as it was sent, the same bytes: a redirect to a short-lived link when a bucket holds it, the file itself otherwise.
    The page offers it as a link, so the actor may be named as `?actor=`; who owns the upload is decided as on every other route."""
    _engine, row = _requesters_upload(request, actor, upload_id, reading=True)
    store = _uploads(request).store
    try:  # the job's name is the user's own text: it names the download only when it is a plain file name
        filename = download_name(f"{row.job}-anisotropy.zip", ".zip") if row.job else f"{row.id}.zip"
    except ValueError:
        filename = f"{row.id}.zip"
    if isinstance(store, FolderStore):
        path = store.path(row.object_key)
        if not path.is_file():
            raise HTTPException(status_code=404, detail=f"The bundle of upload {upload_id} is no longer on this disk")
        return FileResponse(path, media_type="application/zip", filename=filename)
    return RedirectResponse(store.link(row.object_key, filename=filename), status_code=307)


def _document_name(row) -> str:
    """What the document is saved as: the user's job when it is a plain file name, else the upload's id."""
    try:
        return download_name(f"{row.job}-compared-with-anisotropy.pdf", ".pdf") if row.job else f"{row.id}.pdf"
    except ValueError:
        return f"{row.id}.pdf"


def _upload_document(request: Request, row) -> str:
    """The key of the document of the upload's present comparison (ADR-0094 step 7), written first when the store does not hold it:
    by `docs/models/upload.py`, from the comparison the row keeps and nothing else. It is kept beside the bundle, under the upload's
    own prefix, named by the time of its comparison; the documents of earlier comparisons go. 409 when there is no comparison to
    print, 503 when the document could not be written or kept."""
    uploads = _uploads(request)
    if row.comparison is None or row.compared_at is None:
        raise HTTPException(status_code=409, detail="Not compared: " + (row.not_compared or "this upload has not stood beside a run of ours yet"))
    key = upload_document_key(str(row.id), row.compared_at)
    try:
        kept = uploads.store.keys(upload_prefix(str(row.id)))
        if key in kept:
            return key
        with uploads.folder() as folder:
            written = uploads.document(dict(row.comparison), Path(folder), upload=str(row.id), run=f"our run {row.job_id}" if row.job_id else None,
                                       compared=f"{row.compared_at.astimezone(dt.timezone.utc):%Y-%m-%d %H:%M} UTC")
            uploads.store.put(key, written, "application/pdf", f'attachment; filename="{row.id}.pdf"')
    except NotCompared as exc:
        raise HTTPException(status_code=409, detail=f"Not compared: {exc}") from exc
    except ToolFailed as exc:
        raise HTTPException(status_code=503, detail=f"The document could not be written: {exc}") from exc
    except Exception as exc:  # the store's own errors or the disk's
        raise HTTPException(status_code=503, detail=f"The document could not be kept: {str(exc).splitlines()[0] if str(exc) else type(exc).__name__}") from exc
    for old in kept:  # a document of an earlier comparison prints what the row no longer holds
        if old != key and old.rsplit("/", 1)[-1].startswith(UPLOAD_DOCUMENT):
            try:
                uploads.store.delete(old)
            except Exception:  # it is never handed out again, and it goes with the upload
                pass
    return key


@app.post(UPLOADS + "/{upload_id}/document", response_model=UploadDocument)
def write_upload_document(upload_id: uuid.UUID, actor: Actor, request: Request) -> UploadDocument:
    """Write the document of the upload's comparison, "Compared with the uploaded Abaqus model", when it is not kept yet (ADR-0094
    step 7), and say what it is saved as. The page asks this first and then follows `GET` of the same address. 409 for an upload that
    has no comparison, 404 for anyone but its owner and the founders."""
    _engine, row = _requesters_upload(request, actor, upload_id, reading=True)
    _upload_document(request, row)
    return UploadDocument(upload_id=str(row.id), compared_at=row.compared_at.isoformat(), filename=_document_name(row))


@app.get(UPLOADS + "/{upload_id}/document")
def upload_document(upload_id: uuid.UUID, actor: LinkActor, request: Request) -> Response:
    """The comparison as a PDF, the upload's own document and never a part of the run's (ADR-0094 part 6): a redirect to a short-lived
    link when a bucket holds it, the file itself otherwise; written first when it is not kept yet. The page offers it as a link, so
    the actor may be named as `?actor=`."""
    _engine, row = _requesters_upload(request, actor, upload_id, reading=True)
    key = _upload_document(request, row)
    store = _uploads(request).store
    if isinstance(store, FolderStore):
        return FileResponse(store.path(key), media_type="application/pdf", filename=_document_name(row))
    return RedirectResponse(store.link(key, filename=_document_name(row)), status_code=307)


@app.post(UPLOADS + "/{upload_id}/compare", response_model=UploadOutput)
def compare_upload(upload_id: uuid.UUID, actor: Actor, request: Request, job_id: OurRun = None) -> UploadOutput:
    """Put the upload beside a run of ours again, the one `job_id` names or the owner's newest of the bundle's coupon: after a first
    run of the coupon, or beside another run. The row then holds this comparison in place of the last; when none can be made the
    reason is answered, 409, and the row keeps what it had. Its owner alone."""
    _engine, row = _requesters_upload(request, actor, upload_id, reading=False)
    return UploadOutput.of(_compare_upload(request, row, job_id, asked=True))


@app.delete(UPLOADS + "/{upload_id}", status_code=204)
def delete_upload_endpoint(upload_id: uuid.UUID, actor: Actor, request: Request) -> Response:
    """Delete an upload: its documents and its bundle from the store, then its row with the comparison. Its owner alone; nothing of
    it is kept."""
    engine, row = _requesters_upload(request, actor, upload_id, reading=False)
    store = _uploads(request).store
    try:
        for key in store.keys(upload_prefix(str(row.id))):  # what was written from the bundle first, the bundle last
            if key != row.object_key:
                store.delete(key)
        store.delete(row.object_key)
    except Exception as exc:  # the row stays while the bundle may still be there, so the delete can be asked again
        raise HTTPException(status_code=503, detail=f"The bundle could not be deleted, so the upload stands: {str(exc).splitlines()[0] if str(exc) else type(exc).__name__}") from exc
    try:
        delete_upload(engine, row.id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return Response(status_code=204)


@app.get(COUPON_JOBS, response_model=list[CouponJobOutput])
def list_coupon_jobs(request: Request) -> list[CouponJobOutput]:
    """The requester's coupon jobs, newest first (ADR-0051, ADR-0104): this process's and, from the jobs table, those of earlier ones."""
    jobs = _coupon_jobs(request)
    listed = jobs.listed(_owner(request))
    with jobs.lock:
        return [CouponJobOutput.of(job) for job in listed]


@app.get(COUPON_JOBS + "/{job_id}", response_model=CouponJobOutput)
def coupon_job(job_id: uuid.UUID, request: Request) -> CouponJobOutput:
    """A coupon job as it stands: its state, the end of its console, and once it is done the files it made (ADR-0050)."""
    jobs = _coupon_jobs(request)
    job = _known_job(request, jobs, job_id)
    with jobs.lock:
        return CouponJobOutput.of(job)


# What the page shows for a report that cannot be written (ADR-0091 amendment 2): what happened and what to do; the cause goes to the log.
NO_REPORT = "This analysis kept no report to write. Run the analysis again to get one."
REPORT_NOT_NOW = "The report cannot be written right now. Try again in a minute; if it keeps failing, contact us."


@app.post(COUPON_JOBS + "/{job_id}/document", response_model=CouponJobOutput)
def write_coupon_job_document(job_id: uuid.UUID, request: Request, response: Response) -> CouponJobOutput:
    """The report of a done job as a PDF, written when someone asks for it (ADR-0064 amendment 3): a run started with `pdf: false`
    ends without typesetting it and keeps its LaTeX and figures (`document_source`); this typesets them, half a minute on the hosted
    tier, and files the PDF as the job's `document`. 202 with the job as it stands, `report: "writing"`, while it is typeset: poll the
    job until its outputs hold `document`, or `report` says "failed" (ask again to retry). 200 when the job has its report already. 409
    while the job has not ended done, or when it kept no source. Nothing is computed: the report is the run's own, typeset later."""
    jobs = _coupon_jobs(request)
    job = _known_job(request, jobs, job_id)
    try:
        state = jobs.write_document(job)
    except JobNotDone as exc:
        raise HTTPException(status_code=409, detail="The report is written once the analysis has finished.") from exc
    except NoDocument as exc:
        print(str(exc), flush=True)
        raise HTTPException(status_code=409, detail=NO_REPORT) from exc
    except JobRefused as exc:
        print(f"coupon job {job_id}: its report was not started: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=REPORT_NOT_NOW) from exc
    response.status_code = 200 if state == "written" else 202
    with jobs.lock:
        return CouponJobOutput.of(job)


def _download_name(name: str | None, suffix: str) -> str | None:
    """The page's name for a download (ADR-0091), checked; 422 when it is not one."""
    try:
        return download_name(name, suffix)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


DownloadName = Annotated[str | None, Query(max_length=120, description="File name for the download: letters, digits and _ . , ( ) [ ] + -")]


@app.get(COUPON_JOBS + "/{job_id}/package")
def coupon_job_package(job_id: uuid.UUID, request: Request, name: DownloadName = None) -> FileResponse:
    """The package of a job that is done, as a zip: the document, the decks, the material, the results and the audit form."""
    filename = _download_name(name, ".zip")
    jobs = _coupon_jobs(request)
    job = _known_job(request, jobs, job_id)
    with jobs.lock:
        state, outcome = job.state, job.outcome
    if state != "done":
        raise HTTPException(status_code=409, detail=f"coupon job {job_id} is {state}" + ("" if outcome is None else f": {outcome['message']}"))
    link = jobs.output_url(job, "package", filename)
    if link is not None:  # the store has it: the browser fetches it there, not through this container (ADR-0050 amendment 2)
        return RedirectResponse(link, status_code=307)
    try:
        archive = jobs.package_archive(job)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(archive, media_type="application/zip", filename=filename or archive.name)


@app.get(COUPON_JOBS + "/{job_id}/files/{key}")
def coupon_job_file(job_id: uuid.UUID, key: str, request: Request, name: DownloadName = None) -> Response:
    """One file of a job by its key (ADR-0051): `fields`, `explanation`, `checklist` and `preview` as soon as the tool reports them,
    while the job runs; every key the status lists once it is done; `package` is the zip. An unknown key names the keys there are.
    Once a job is done and an object store holds its files, the answer is a redirect to a short-lived link there (ADR-0050 amendment 2).
    With `name`, the file is saved under that name, which must end in the file's own suffix (ADR-0091). The page asks for the files a
    customer downloads by their neutral names (`solver_input`, `reference_input`, `reference_results`); the solver inputs are then served
    from here with a neutral header, never as a link to the team's copy (ADR-0091 amendment 2)."""
    jobs = _coupon_jobs(request)
    job = _known_job(request, jobs, job_id)
    alias, key = key, FILE_ALIASES.get(key, key)
    if alias in NEUTRAL_DECKS:
        try:
            path = jobs.output_file(job, key)
        except (KeyError, FileNotFoundError, PermissionError) as exc:
            # a link the browser opens itself, so the answer is the page's words; the cause goes to the log (ADR-0091 amendment 2)
            print(f"coupon job {job_id}: no file {alias} ({key}): {exc}", flush=True)
            raise HTTPException(status_code=404, detail="This file is no longer available. Run the analysis again from your project.") from exc
        filename = _download_name(name, path.suffix) or f"{alias}{path.suffix}"
        return Response(neutral_deck(path.read_text(encoding="utf-8"), NEUTRAL_DECKS[alias]), media_type=content_type(path),
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    if key == "explanation":  # an older run's is put right as it is read, so it comes from here and not from the store
        explanation = _job_json_or_none(jobs, job, key)
        if explanation is not None and (read := _explanation_as_read(jobs, job, explanation)) is not explanation:
            saved = _download_name(name, ".json")
            return JSONResponse(read, headers={"Content-Disposition": f'attachment; filename="{saved}"'} if saved else None)
    stored = job.stored.get(key)
    if name is not None and stored is not None:
        _download_name(name, Path(stored).suffix or (".zip" if key == "package" else ""))
    link = jobs.output_url(job, key, name)
    if link is not None:
        return RedirectResponse(link, status_code=307)
    try:
        path = jobs.output_file(job, key)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"coupon job {job_id} has no file {key!r}; it has: {exc.args[0]}") from exc
    except JobNotDone as exc:  # the package's zip while the job still writes it (ADR-0064 amendment 2)
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (FileNotFoundError, PermissionError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path, media_type=content_type(path), filename=_download_name(name, path.suffix) or path.name)


@app.get(COUPON_JOBS + "/{job_id}/qa", response_model=QARecordOutput)
def coupon_job_qa(job_id: uuid.UUID, request: Request) -> QARecordOutput:
    """A run's quality checks and its verdict (ADR-0137), to the job's owner only, in the same 404 as for no job (ADR-0104). With the
    jobs table, the checks are the QA record's; without it (the local API with recording off), the QA file the run wrote, under the
    same rules. A job that has none, a running or stopped one among them, answers `unchecked` with no checks."""
    jobs = _coupon_jobs(request)
    job = _known_job(request, jobs, job_id)
    rows: list[dict] = []
    if jobs.table is not None:
        try:
            rows = [{"layer": r.layer, "check_id": r.check_id, "version": r.version, "verdict": r.verdict, "label": r.label, "message": r.message,
                     "evidence": r.evidence, "basis": r.basis} for r in fetch_qa_checks(jobs.table, job.id)]
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail="The quality checks cannot be read right now; try again in a minute.") from exc
    elif job.state == "done" and (qa := jobs.qa_file(job)) is not None:
        try:
            rows = qa_rows(qa)
        except QARecordError as exc:
            print(f"coupon job {job.id}: its QA file is not one the record keeps: {exc}", flush=True)
    checks = [QACheckOutput(layer=r["layer"], check=r["check_id"], version=r["version"], verdict=r["verdict"], label=r["label"], message=r["message"],
                            evidence=r["evidence"], basis=r["basis"]) for r in rows]
    return QARecordOutput(job_id=str(job.id), verdict=qa_verdict(rows), counts=qa_counts(rows), checks=checks)


def _job_json(jobs: CouponJobs, job: Job, key: str, what: str) -> dict:
    """One JSON file of a job by its key, or 409 while the tool has not written it."""
    try:
        path = jobs.output_file(job, key)
    except KeyError as exc:
        raise HTTPException(status_code=409, detail=f"coupon job {job.id} has {what} yet; it has: {exc.args[0]}") from exc
    except (FileNotFoundError, PermissionError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=409, detail=f"the file {key} of coupon job {job.id} is not readable yet: {exc}") from exc


def _job_json_or_none(jobs: CouponJobs, job: Job, key: str) -> dict | None:
    """One JSON file of a job, or None when it cannot be read now: the route that serves the file then says why."""
    try:
        read = _job_json(jobs, job, key, "no file")
    except Exception as exc:
        print(f"coupon job {job.id}: its {key} could not be read: {getattr(exc, 'detail', exc)}", flush=True)
        return None
    return read if isinstance(read, dict) else None


def _explanation_as_read(jobs: CouponJobs, job: Job, explanation: dict) -> dict:
    """A job's explanation as every reader is given it: an older run's place of its largest ply stresses put right (`older_runs`)."""
    def fields() -> dict | None:
        try:
            return json.loads(jobs.output_file(job, "fields").read_text(encoding="utf-8"))
        except Exception as exc:  # whatever the store or the file raises, the explanation still opens, with no place named
            print(f"coupon job {job.id}: its fields could not be read for the place of its largest stresses: {exc}", flush=True)
            return None
    return older_runs.explanation_as_read(explanation, fields)


@app.post(COUPON_JOBS + "/{job_id}/at", response_model=PlaceResponse)
def coupon_job_at(job_id: uuid.UUID, asked: PlaceRequest, request: Request) -> PlaceResponse:
    """A job's result read at a place named in words (ADR-0181): a point, a height through the laminate, points along a line or out
    from a hole, a hole's edge or the concentration factor at a hole, each value with the elements it was read from and how. The fields
    the run wrote are read by the fea package's one rule (`anisotropy_fea.places`); nothing is solved again. A place or quantity the
    result cannot answer is `refused` with the reason, 200 all the same; 409 while the job has written no fields, 404 for a job that is
    not the requester's (ADR-0104) or whose fields are gone."""
    jobs = _coupon_jobs(request)
    job = _known_job(request, jobs, job_id)
    try:
        found = jobs.place(job, asked.place, asked.quantity)
    except KeyError as exc:
        raise HTTPException(status_code=409, detail=f"coupon job {job_id} has no result to read yet; it has: {exc.args[0]}") from exc
    except (FileNotFoundError, PermissionError) as exc:
        print(f"coupon job {job_id}: its fields cannot be read at a place: {exc}", flush=True)
        raise HTTPException(status_code=404, detail="These results are no longer available. Run the analysis again from your project.") from exc
    except CheckTimedOut as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except JobRefused as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return PlaceResponse(job_id=str(job_id), quantity=asked.quantity, refused=found.get("refused"),
                         answers=[PlaceAnswer(**answer) for answer in found.get("answers") or []])


def _kept_explanation(request: Request, assistant: Assistant, receipt: ExplainReceipt, seen: dict[str, Any], template: list[str]) -> ExplainResponse | None:
    """The explanation the model wrote when this job's was asked before with the same words (ADR-0052 amendment 3), or None: none kept, one
    the guards would refuse today, no records, or no model. The route names the job, which the requester was just found to own. A record
    that cannot be read asks the model, as before."""
    engine = getattr(request.app.state, "records", None)
    if engine is None or not isinstance(assistant, ClaudeAssistant):
        return None
    try:
        kept = kept_response(engine, endpoint=request.url.path, inputs=receipt.model_dump(mode="json", exclude_unset=True),
                             llm_model_version=assistant.model_for(f"explain_{receipt.kind}"))
        answer = None if kept is None else ExplainResponse(run_id=None, **{key: value for key, value in kept.items() if key != "run_id"})
    except (SQLAlchemyError, ValidationError) as exc:
        print(f"a kept explanation could not be read: {str(exc).splitlines()[0]}", flush=True)
        return None
    if answer is None or answer.writer == "template" or not assistant.still_stands(receipt.kind, seen, template, answer.prose):
        return None
    return answer


@app.post(COUPON_JOBS + "/{job_id}/explain", response_model=ExplainResponse)
def explain_coupon_job(job_id: uuid.UUID, problem: ExplainRequest, actor: Actor, request: Request, response: Response) -> ExplainResponse:
    """An explanation of a job's result or setup (ADR-0052): the template's sentences the fea package wrote, or, when a provider is
    named in the settings, the model's rephrasing of them from the same fact sheet, kept only when every number in it is a fact.
    Recorded with its actor and, when a model wrote it, the model's name (ADR-0026). A result opened again asks the same question, so it
    is given the explanation the model wrote the first time, and the model is asked again only when anything it would be shown, or the
    model itself, has changed (amendment 3)."""
    jobs = _coupon_jobs(request)
    job = _known_job(request, jobs, job_id)
    explanation = _explanation_as_read(jobs, job, _job_json(jobs, job, "explanation", "no explanation"))
    facts, sentences = explanation.get("facts", {}), list(explanation.get("sentences", []))
    checklist = _job_json(jobs, job, "checklist", "no setup check") if problem.kind == "setup" else None
    template = list(explanation.get("setup_sentences", [])) if problem.kind == "setup" else sentences
    seen = checklist if problem.kind == "setup" else facts
    receipt = ExplainReceipt(job_id=str(job_id), kind=problem.kind,
                             facts_sha256=hashlib.sha256(json.dumps(seen, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest())
    assistant = _assistant(request, actor)
    if isinstance(assistant, ClaudeAssistant):
        receipt = receipt.model_copy(update={"asked_sha256": assistant.asked_sha256(problem.kind, seen, template)})
    calls: list[ModelCall] = []

    def compute() -> ExplainResponse:
        kept = _kept_explanation(request, assistant, receipt, seen, template)
        if kept is not None:
            return kept
        draft = _billed(calls, assistant.explain_setup(checklist, template) if problem.kind == "setup" else assistant.explain_result(facts, template))
        prose = list(draft.prose)
        if problem.kind == "result" and (note := facts.get("ext_note")) and note not in prose:  # an older run's, which a model may leave out
            prose.append(note)
        return ExplainResponse(run_id=None, job_id=str(job_id), kind=problem.kind, writer=draft.writer, model=draft.model, prose=prose,
                               withheld=draft.withheld, reason=draft.reason, facts=facts if problem.kind == "result" else {"checklist": checklist})

    return _deliver(request, response, actor, receipt, compute, llm_of=lambda body: (body.writer, body.model) if body.model else (None, None),
                    calls=calls)


@app.get("/v1/coupons", response_model=list[CouponSummary])
def list_coupons(request: Request) -> list[CouponSummary]:
    """The requester's coupons, from their specs and case pages (ADR-0051): what the studio offers to reopen. A signed-in person's
    are those in their own folder (ADR-0106). With no sign-in in front of the API, every coupon on this machine; for a request with
    no email behind the sign-in (a service token), the shared folder's coupons that jobs with no email alone have run (ADR-0104)."""
    jobs = _coupon_jobs(request)
    owner = _owner(request)
    try:
        if owner != EVERYONE and owner is not None:
            return [CouponSummary(**entry) for entry in jobs.list_coupons(user_email=owner)]
        mine = None if owner == EVERYONE else jobs.coupons_of(owner)
        return [CouponSummary(**entry) for entry in jobs.list_coupons() if mine is None or entry.get("name") in mine]
    except SQLAlchemyError as exc:
        raise _coupons_unread(exc) from exc
    except CheckTimedOut as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except JobRefused as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/v1/coupons/{name}/values", response_model=CouponValuesOutput)
def coupon_values(name: str, request: Request) -> CouponValuesOutput:
    """A coupon's rows as the values object the studio edits (ADR-0051): the inverse of the form's reading. 404 for a coupon that
    is not the requester's (ADR-0104, ADR-0106). A coupon of a test not offered yet is kept, not reopened (422, ADR-0089), but for a
    plate where plates are offered (amendment 8): its rows are read with the option, and anything else that reads so stays kept."""
    jobs = _coupon_jobs(request)
    _their_coupon(request, jobs, name)
    every = _every_test(request)
    try:
        try:
            values = jobs.coupon_values(name, every=every, user_email=_email(request))
        except NotOffered:
            if every or not _plates(request):
                raise
            values = jobs.coupon_values(name, every=True, user_email=_email(request))
            if str(values.get("test", "")).strip().lower() != PLATE_WORD:
                raise
        return CouponValuesOutput(name=name, values=values)
    except UnknownCoupon as exc:
        raise HTTPException(status_code=404, detail=exc.args[0]) from exc
    except NotOffered as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except CheckTimedOut as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except JobRefused as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/v1/materials")
def list_materials() -> list[dict]:
    """Every library dataset, and whether it has the elastic inputs an analysis needs."""
    return list_datasets()


@app.get("/v1/materials/{material_id}", response_model=MaterialProvenance)
def material_detail(material_id: str, dataset: str | None = None) -> MaterialProvenance:
    """The SI values the engine would use for a dataset, each with its page."""
    try:
        return MaterialProvenance.of(library_material(material_id, dataset))
    except ValueError as error:
        message = str(error)
        raise HTTPException(status_code=404 if message.startswith("unknown library material") or "has no dataset" in message else 422,
                            detail=message) from None


@app.post("/v1/laminates/response", response_model=AnalysisResponse)
def analyze_laminate(problem: AnalysisRequest, actor: Actor, request: Request, response: Response) -> AnalysisResponse:
    """Validate a problem, call existing stiffness/response functions, and serialize their output.

    Recorded with its actor like every analysis (ADR-0026); the website calculator sends `calculator`.
    """
    def compute() -> AnalysisResponse:
        material, provenance = resolve_material(problem.material)
        plies = [Ply(material=material, **ply.model_dump()) for ply in problem.plies]
        # The stack's density comes with a library material only; a typed material carries none (ADR-0059).
        densities = [None if provenance is None else provenance.density_kg_per_m3] * len(plies)
        try:
            # Floating-point overflow/invalid operations must become errors, never JSON null/NaN.
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                A, B, D = abd_matrices(plies)
                eps0, kappa = midplane_response(plies, problem.loads.to_engine())
                summary = laminate_summary(plies, densities)
                failure = first_ply_failure_summary(plies, problem.loads.to_engine())
            if not all(np.isfinite(value).all() for value in (A, B, D, eps0, kappa)):
                raise FloatingPointError("Non-finite solver output")
        except (np.linalg.LinAlgError, FloatingPointError, OverflowError, ValueError) as exc:
            raise HTTPException(
                status_code=422,
                detail="These inputs do not produce a finite, solvable laminate response. Check values and units.",
            ) from exc
        return AnalysisResponse(material_provenance=provenance,
            engine_version=version("anisotropy-engine"),
            inputs=problem,
            A_N_per_m=A.tolist(), B_N=B.tolist(), D_N_m=D.tolist(),
            midplane_strain=eps0.tolist(), curvature_per_m=kappa.tolist(),
            summary=LaminateSummaryOutput.of(summary), first_ply_failure=FirstPlyFailureOutput.of(failure),
        )

    return _deliver(request, response, actor, problem, compute)


@app.post("/v1/laminates/solve", response_model=LaminateAnswer)
def solve_laminate_problem(problem: LaminateProblem, actor: Actor, request: Request, response: Response) -> LaminateAnswer:
    """A laminate problem as the chat states it (ADR-0060): every value with its own unit, converted with the engine's unit table into
    the case the engine's runner solves (ADR-0024), every result in the units asked for, the stack described (ADR-0059), and the
    answer worded from the engine's numbers by the template or, behind the setting, by the model with the number guard (ADR-0052).
    Recorded with its actor and, when a model wrote the words, the model's name (ADR-0026)."""
    assistant = _assistant(request, actor)
    calls: list[ModelCall] = []

    def compute() -> LaminateAnswer:
        try:
            case = case_of(problem)
            validate_case_inputs(case)
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                solution = solve_case(case)
                results = engine_results(case)
                failures = first_ply_failures(case, solution)
                cited = solution.library.get("material")
                summary = laminate_summary(solution.plies, [None if cited is None else cited.density_kg_per_m3] * len(solution.plies))
        except (ValueError, TypeError, KeyError, np.linalg.LinAlgError, FloatingPointError, OverflowError) as exc:
            raise HTTPException(status_code=422, detail=str(exc) or exc.__class__.__name__) from exc
        facts = facts_of(case, results, solution, failures, summary)
        template = sentences_of(facts)
        # the Composite agent's self-checks and the skills they load (ADR-0210); the template and the model's words are unchanged
        judged = laminate_checks(facts, solution.plies, solution.materials["material"], typed=not isinstance(problem.material, LibraryChoice))
        stacked = layup_checks(facts, solution.plies, summary)  # and the Layup agent's (ADR-0210 amendment 1)
        draft = _billed(calls, assistant.explain_laminate(facts, template))
        return LaminateAnswer(
            run_id=None, engine_version=version("anisotropy-engine"), report_units=problem.report_units, units=unit_labels(problem.report_units),
            case=case, results={key: _json_value(value) for key, (value, _scale) in results.items()}, criteria=list(failures),
            summary=LaminateSummaryOutput.of(summary), material=None if cited is None else MaterialProvenance.of(cited),
            writer=draft.writer, model=draft.model, prose=list(draft.prose), withheld=draft.withheld, reason=draft.reason, facts=facts,
            checks=[*judged["checks"], *stacked["checks"]], situations=[*judged["situations"], *stacked["situations"]],
            skills=[*specialists.skills_for("composite", judged["situations"]), *specialists.skills_for("layup", stacked["situations"])],
        )

    return _deliver(request, response, actor, problem, compute, llm_of=lambda body: (body.writer, body.model) if body.model else (None, None),
                    calls=calls)


WINGS = "/v1/wings/analyze"
WING_CHANGES = "/v1/wings/changes"
WING_SUGGESTION = "/v1/wings/suggestion"
WING_SHAPE = "/v1/wings/shape"
WING_SHAPE_TIMEOUT_S = 90.0  # Gmsh builds the example in under a second; a cold start of the fea environment takes a few
SHAPE_REFUSED = 2  # anisotropy_fea.wing_shape.REFUSED: the description was refused, the reason on stderr


def _finite(value) -> bool:
    """Whether a JSON-like value holds only finite numbers (None stands for an unloaded check and is fine)."""
    if isinstance(value, dict):
        return all(_finite(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return all(_finite(v) for v in value)
    return not isinstance(value, float) or math.isfinite(value)


@app.post(WINGS, response_model=WingAnswer)
def analyze_wing_endpoint(problem: WingRequest, actor: Actor, request: Request, response: Response) -> WingAnswer:
    """A wing worked by hand (ADR-0115) for the wing workspace (ADR-0118): the description read by the engine's own rules, every
    flight case that its values allow, the results in the file's units and what the page draws. Recorded with its actor (ADR-0026):
    the record keeps the description, the verdict, the governing check and the design summary, not the drawings, which follow from
    them. Answers in well under a second, so the page asks again on every change."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.wing
        wing, envelope = wing_from_dict(data)
        result = analyze_wing(wing, envelope)
        report = wing_report(result, data["units"], data["envelope"]["speed_unit"])
        views = wing_views(result, data["units"])
        if not (_finite(report) and _finite(views)):
            raise FloatingPointError("Non-finite result")
    except (ValueError, TypeError, KeyError, np.linalg.LinAlgError, FloatingPointError, OverflowError, ZeroDivisionError) as exc:
        detail = (str(exc) or exc.__class__.__name__) if not isinstance(exc, (FloatingPointError, OverflowError, ZeroDivisionError, np.linalg.LinAlgError)) \
            else "These values do not give a finite, solvable wing. Check the values and their units."
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    summary = {key: report[key] for key in ("wing", "passes", "seconds", "design", "governing", "aeroelastic")}
    run_id = _record(request, actor, problem, response=summary | {"cases_run": len(report["cases"]), "cases_not_run": len(report["not_run"])})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    # the Layup agent's rules for each design rule the wing's layups do not meet (ADR-0210 amendment 1)
    situations = rule_situations(report.get("rules") or [])
    skills = [{**skill, "on": list(specialists.skill("layup", skill["name"]).on)} for skill in specialists.skills_for("layup", situations)]
    return WingAnswer(run_id=None if run_id is None else str(run_id), engine_version=version("anisotropy-engine"), wing=data,
                      report=report, views=views, situations=situations, skills=skills)


@app.post(WING_CHANGES, response_model=WingChangePreview)
def preview_wing_change(problem: WingChangeRequest, actor: Actor, request: Request, response: Response) -> WingChangePreview:
    """A change of plies previewed on a wing (ADR-0128): the engine makes it on a copy of the wing file (zones split and joined, ADR-0125)
    and works the wing as it is and as changed by hand, in well under a second. Nothing is kept: the engineer applies the change on the
    page, or not, and the chat and the MCP server only preview. A change the wing cannot take (no spar caps, too few plies of the angle)
    is refused in the engine's words. Recorded with its actor (ADR-0026): the change, its sentence and both summaries, not the wing."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.wing
        preview = preview_change(data, problem.change)
        if not _finite(preview):
            raise FloatingPointError("Non-finite result")
    except (ValueError, TypeError, KeyError, np.linalg.LinAlgError, FloatingPointError, OverflowError, ZeroDivisionError) as exc:
        detail = (str(exc) or exc.__class__.__name__) if not isinstance(exc, (FloatingPointError, OverflowError, ZeroDivisionError, np.linalg.LinAlgError)) \
            else "These values do not give a finite, solvable wing. Check the values and their units."
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    run_id = _record(request, actor, problem, response={key: preview[key] for key in ("change", "words", "before", "after")})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return WingChangePreview(run_id=None if run_id is None else str(run_id), engine_version=version("anisotropy-engine"), **preview)


@app.post(WING_SUGGESTION, response_model=WingSuggestion)
def suggest_wing_change(problem: WingRequest, actor: Actor, request: Request, response: Response) -> WingSuggestion:
    """One change to try after a wing's result (ADR-0165): the engine's written rules offer ply changes for the check that governs, each
    is worked on a copy by the hand calculation, and the founder's rule picks one (the lightest that makes a failing wing pass, else
    the most margin per unit of mass added), or none with the reason. A second or two. Nothing is kept: the engineer applies it on the
    page, or not. Recorded with its actor (ADR-0026): the state, the basis, the change's title and the margins and mass, not the wing."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.wing
        answer = suggest_wing(data)
        if not _finite({key: answer.get(key) for key in ("before", "suggestion", "tried")}):
            raise FloatingPointError("Non-finite result")
    except (ValueError, TypeError, KeyError, np.linalg.LinAlgError, FloatingPointError, OverflowError, ZeroDivisionError) as exc:
        detail = (str(exc) or exc.__class__.__name__) if not isinstance(exc, (FloatingPointError, OverflowError, ZeroDivisionError, np.linalg.LinAlgError)) \
            else "These values do not give a finite, solvable wing. Check the values and their units."
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    picked = answer.get("suggestion") or {}
    run_id = _record(request, actor, problem, response={
        "state": answer["state"], "basis": answer.get("basis"), "reason": answer.get("reason"), "title": picked.get("title"),
        "margin_before": (answer.get("before") or {}).get("governing", {}).get("margin_ultimate"),
        "margin_after": (picked.get("after") or {}).get("governing", {}).get("margin_ultimate"), "mass_added": picked.get("mass_added"),
        "tried": len(answer.get("tried", [])), "seconds": answer["seconds"]})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return WingSuggestion(run_id=None if run_id is None else str(run_id), engine_version=version("anisotropy-engine"), **answer)


@app.post(WING_SHAPE, response_model=WingShapeAnswer)
def wing_shape_endpoint(problem: WingRequest, actor: Actor, request: Request, response: Response) -> WingShapeAnswer:
    """A wing's shape for a CAD program (ADR-0116), from the wing workspace's Download STEP (ADR-0118): the engine reads the
    description first, so a wing the page could not work is refused in the same words, then the fea package's `wing_shape` builds
    the parts in Gmsh's OpenCASCADE in a process of its own (the API depends on the engine alone, ADR-0051) and writes the STEP file
    and the part table. Recorded with its actor: the description and a summary, never the file."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.wing
        wing_from_dict(data)
    except (ValueError, TypeError, KeyError) as exc:
        detail = str(exc) or exc.__class__.__name__
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    command = wing_shape_command()
    if command is None:
        raise HTTPException(status_code=503, detail="The shape builder is not installed here")
    with tempfile.TemporaryDirectory(prefix="wing-shape-") as folder:
        wing_json, step_path, parts_path = Path(folder) / "wing.json", Path(folder) / "wing.step", Path(folder) / "parts.json"
        wing_json.write_text(json.dumps(data), encoding="utf-8")
        try:
            done = run_tool([*command, str(wing_json), str(step_path), "--parts", str(parts_path)], cwd=FEA, timeout_s=WING_SHAPE_TIMEOUT_S)
        except subprocess.TimeoutExpired as exc:
            run_id = _record(request, actor, problem, error="the shape took longer than the time allowed")
            raise HTTPException(status_code=504, detail="The shape took too long to build", headers=_run_header(run_id)) from exc
        reason = next((line.strip() for line in reversed(done.stderr.splitlines()) if line.strip()), "")
        if done.returncode == SHAPE_REFUSED and reason:
            run_id = _record(request, actor, problem, error=reason)
            raise HTTPException(status_code=422, detail=reason, headers=_run_header(run_id))
        if done.returncode != 0 or not step_path.exists() or not parts_path.exists():
            print(f"the wing shape stopped with status {done.returncode}: {reason}", flush=True)  # the tool's own words stay in the log
            run_id = _record(request, actor, problem, error=f"the shape builder stopped with status {done.returncode}")
            raise HTTPException(status_code=503, detail="The shape could not be built", headers=_run_header(run_id))
        step = step_path.read_text(encoding="ascii", errors="replace")
        parts = json.loads(parts_path.read_text(encoding="utf-8"))
    run_id = _record(request, actor, problem, response={"wing": parts.get("wing"), "parts": len(parts.get("parts", [])), "mass": parts.get("mass"),
                                                        "step_bytes": len(step)})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return WingShapeAnswer(run_id=None if run_id is None else str(run_id), step=step, parts=parts)


# ----------------------------------------------------------------------------- a wing's shape, as CAD reads and changes it (ADR-0150)

WING_SHAPE_MAP = "/v1/wings/shape-map"
WING_SHAPE_CHANGES = "/v1/wings/shape-changes"


def _wing_of(request: Request, actor: str, problem: WingRequest) -> dict[str, Any]:
    """The wing file a request carries, as a JSON object; 422 for TOML that does not read."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.wing
    except ValueError as exc:
        detail = str(exc) or exc.__class__.__name__
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    if not isinstance(data, dict):
        raise HTTPException(status_code=422, detail="The wing file is a table of tables")
    return data


def _wing_built(request: Request, data: dict[str, Any]) -> dict[str, Any] | None:
    """The fea package's shape of a wing the engine reads (ADR-0150), built by a warm worker with no mesh and no file: None when it
    cannot be asked here (the wing is then judged without it, `incomplete`). 429 and 504 as the live solve. The cause stays in the log."""
    live: LiveSolver = request.app.state.live
    try:
        return live.wing_shape(data)
    except LiveBusy as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except LiveTimedOut as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except LiveRefused as exc:
        print(f"the wing's shape was not built: {exc}", flush=True)
        return None


def _wing_judged(request: Request, data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None, dict[str, float]]:
    """A wing judged as CAD judges its shape (`wing_shape_tools.judged`): the engine's reading and the hand calculation here, and when the
    engine reads it, the shape built by a warm worker. Returns what it says, the parts built, the hand calculation's summary and the
    seconds of each."""
    clock = time.perf_counter()
    summary, refused = wing_shape_tools.worked(data)
    timings = {"hand_calculation": time.perf_counter() - clock}
    built = None
    if refused is None:
        clock = time.perf_counter()
        built = _wing_built(request, data)
        timings["shape"] = time.perf_counter() - clock
    return wing_shape_tools.judged(refused, built, summary), wing_shape_tools.parts_of(built), summary, timings


@app.post(WING_SHAPE_MAP)
def read_wing_shape(problem: WingRequest, actor: Actor, request: Request, response: Response) -> dict[str, Any]:
    """A wing's shape as CAD reads it (ADR-0150), for a reader with no page: each size with its plain names, unit, rule and value (the
    span, a spar's place from the leading edge and a rib's from the root worked out by the engine), the airfoil, the ribs by number from
    the root, the spar caps and the zones FEA fills, the parts the shape is built of, the hand calculation's summary, and what the
    description, the shape and the hand calculation say of it (`judged`). Nothing is kept; the read is recorded."""
    started = time.perf_counter()
    data = _wing_of(request, actor, problem)
    found, parts, summary, timings = _wing_judged(request, data)
    answer = {**wing_shape_map(data), "parts": parts, "summary": summary, "judged": found, "seconds": time.perf_counter() - started,
              "timings": timings}
    run_id = _record(request, actor, problem, response={"state": found["state"], "digest": answer["digest"], "seconds": answer["seconds"]})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return answer


@app.post(WING_SHAPE_CHANGES, response_model=WingShapeChangesOutput)
def preview_wing_shape_changes(problem: WingShapeChangesRequest, actor: Actor, request: Request, response: Response) -> WingShapeChangesOutput:
    """Typed changes to a wing's shape, previewed (ADR-0150): a size set, scaled or added to, a rib added, removed or moved, the ribs on or
    off, every one made by the engine on a copy of the wing file or none, with the reason for each refused one; the wing after judged by
    the engine's reading, the shape built from it and the hand calculation, beside the wing as it was. Nothing is kept: the engineer
    applies a change, or not. Recorded with its actor (ADR-0026): the changes, the lines, the state and both summaries, not the wing."""
    started = time.perf_counter()
    data = _wing_of(request, actor, problem)
    changed = change_wing_shape(data, list(problem.changes))
    clock = time.perf_counter()
    before, _ = wing_shape_tools.worked(data)
    timings = {"before": time.perf_counter() - clock}
    if changed.ok:
        found, parts, after, more = _wing_judged(request, changed.wing)
        timings |= more
    else:
        found, parts, after = wing_shape_tools.judged(None, None, None, worked_out=False), None, None
    out = WingShapeChangesOutput(engine_version=version("anisotropy-engine"), ok=changed.ok, done=changed.done, notes=changed.notes,
                                 refused=changed.refused, wing=changed.wing, shape=wing_shape_map(changed.wing), parts=parts, judged=found,
                                 before=before, after=after, digest=wing_digest(data), seconds=time.perf_counter() - started, timings=timings)
    run_id = _record(request, actor, problem, response={"ok": out.ok, "state": found["state"], "done": out.done, "refused": out.refused,
                                                        "before": before, "after": after, "seconds": out.seconds})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return out.model_copy(update={"run_id": None if run_id is None else str(run_id)})


# What the page shows of a wing's check that did not end done, in its own words (ADR-0091 amendment 2): the cause goes to the log.
CHECK_STOPPED = "The check could not be finished. Start it again; if it keeps failing, contact us."
CHECK_UNREAD = "The check's result could not be read right now. Try again in a minute."
WING_REPORT = "wing_check"  # the key the check's tool lists its report under (anisotropy_fea.wing_check.OUTPUT_KEY)


def _wing_check(request: Request, jobs: CouponJobs, job_id: uuid.UUID) -> Job:
    """A wing's check by its id when it is the requester's; 404 in the same words as for none, a coupon job included."""
    job = _known_job(request, jobs, job_id)
    if not is_wing(job):
        raise HTTPException(status_code=404, detail="These results are no longer available. Run the analysis again from your project.")
    return job


def _wing_check_output(jobs: CouponJobs, job: Job) -> WingCheckOutput:
    """The check as it stands, and once done its report, read here from the job's file (the disk or the store)."""
    with jobs.lock:
        state, outcome, progress = job.state, dict(job.outcome or {}), dict(job.progress() or {})
    message, report = None, None
    if state == "queued":
        message = progress.get("message")
    elif state == "refused":
        message = outcome.get("message")  # the reason the description cannot be checked, in the engine's or the model's words
    elif state == "stopped":
        print(f"wing check {job.id} stopped: {outcome.get('message')}", flush=True)
        message = CHECK_STOPPED
    elif state == "done":
        try:
            described = (job.inputs or {}).get("description")
            report = panels_withheld(core_withheld(json.loads(jobs.output_file(job, WING_REPORT).read_text(encoding="utf-8")), described), described)
        except (AttributeError, KeyError, OSError, TypeError, ValueError, PermissionError) as exc:
            print(f"wing check {job.id}: its report could not be read: {exc}", flush=True)
            message = CHECK_UNREAD
    return WingCheckOutput(job_id=str(job.id), state=state, wing=(job.inputs or {}).get("wing"), started_at=job.started_at.isoformat(),
                           finished_at=None if job.finished_at is None else job.finished_at.isoformat(), stage=progress.get("stage"),
                           stages_done=list(progress.get("done") or []), stages=list(progress.get("stages") or []), message=message,
                           run_id=None if job.run_id is None else str(job.run_id), report=report)


@app.post(WING_CHECKS, status_code=202, response_model=WingCheckOutput)
def start_wing_check(problem: WingCheckRequest, actor: Actor, request: Request, response: Response) -> WingCheckOutput:
    """A wing's finite element check (ADR-0117, ADR-0119), started from the wing workspace like a coupon run: the engine reads the
    description first, so a wing the page could not work is refused in the same words and at once; then the check runs in the
    background, through the job queue on the hosted tier, half a minute for the example. Poll the Location until the state is
    neither queued nor running; once done the answer holds the check's report in the wing file's units. The same limits as a
    coupon run apply: one at a time here, and the hosted tier's per-user limits (409, 429). Its receipt is a run record at this
    address, written when it ends. `project_id` names the wing project it is run for, when it is the requester's (ADR-0122)."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.wing
        wing, _ = wing_from_dict(data)
    except (ValueError, TypeError, KeyError) as exc:
        detail = str(exc) or exc.__class__.__name__
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    jobs = _coupon_jobs(request)
    try:
        job = jobs.start_wing(actor, {"kind": WING, "wing": wing.name, "description": data}, user_email=getattr(request.state, "user_email", None),
                              project_id=_own_project_id(request, actor, problem.project_id))
    except JobBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except JobLimited as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except JobRefused as exc:
        print(f"wing check not started: {exc}", flush=True)
        raise HTTPException(status_code=503, detail="The check could not be started right now. Try again in a minute.") from exc
    response.headers["Location"] = f"{WING_CHECKS}/{job.id}"
    if job.state == "queued":
        response.headers[ENQUEUE_HEADER] = str(job.id)
    return _wing_check_output(jobs, job)


@app.get(WING_CHECKS + "/{job_id}", response_model=WingCheckOutput)
def wing_check(job_id: uuid.UUID, request: Request) -> WingCheckOutput:
    """A wing's check as it stands: its state and stage, and once done its report (ADR-0119)."""
    jobs = _coupon_jobs(request)
    return _wing_check_output(jobs, _wing_check(request, jobs, job_id))


REPAIRS = "/v1/repairs/analyze"
REPAIR_SOLVE = "/v1/repairs/solve"
REPAIR_SCALE = "/v1/repairs/scale"
REPAIR_SHAPE = "/v1/repairs/shape"
REPAIR_SOLVE_TIMEOUT_S = 120.0  # CalculiX solves the example's slice in about 3 s; a cold start of the fea environment takes a few more
REPAIR_REFUSED, REPAIR_STOPPED = 2, 3  # anisotropy_fea.repair_shape.REFUSED and repair_model.STOPPED: the repair was refused; the solver failed
REPAIR_REPORT = "repair-solve.json"  # anisotropy_fea.repair_model.REPORT, in the folder the solve is given
# What the page shows when the solve or the shape fails for a reason that is not the repair's (ADR-0091 amendment 2): the cause goes to the log.
SLICE_NOT_NOW = "The slice could not be solved right now. Try again in a minute; if it keeps failing, contact us."
UNSOLVABLE_REPAIR = "These values do not give a finite, solvable repair. Check the values and their units."


def _repair_read(request: Request, actor: str, problem: RepairRequest):
    """The repair a request states, by the engine's own reading: the table, the repair and its load; 422 in the engine's words."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.repair
        repair, load = repair_from_dict(data)
    except (ValueError, TypeError, KeyError) as exc:
        detail = str(exc) or exc.__class__.__name__
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    return data, repair, load


def _repair_tool(request: Request, actor: str, problem: RepairRequest, command: list[str], folder: Path, what: str, timeout_s: float) -> subprocess.CompletedProcess:
    """One of the fea package's repair tools run to its end in a process of its own (ADR-0051, ADR-0135); 504 when it outlasts its time."""
    try:
        return run_tool(command, cwd=FEA, timeout_s=timeout_s)
    except subprocess.TimeoutExpired as exc:
        run_id = _record(request, actor, problem, error=f"{what} took longer than the time allowed")
        raise HTTPException(status_code=504, detail=f"{what[0].upper()}{what[1:]} took too long", headers=_run_header(run_id)) from exc


@app.post(REPAIRS, response_model=RepairAnswer)
def analyze_repair_endpoint(problem: RepairRequest, actor: Actor, request: Request, response: Response) -> RepairAnswer:
    """A stepped patch repair worked by hand (ADR-0130, ADR-0131) for the repair's page (ADR-0135): the description read by the engine's
    own rules, what it works out to in the file's units (sizes, the slice's rectangles, the lap and, with a load, its answer), the
    hand calculation's curve along the bond for the page to draw, and what a solve of the slice still needs. Recorded with its actor
    (ADR-0026): the description and the answer's headline numbers, not the drawings. Answers in milliseconds, so the page asks again
    on every change."""
    data, repair, load = _repair_read(request, actor, problem)
    try:
        report = repair_report(repair, data["units"], load)
        if published := from_library(data):  # an answer worked with the library's typical values says so (ADR-0240)
            report["from_library"] = published
        views = repair_views(repair, data["units"], load)
        standing = _repair_standing(repair, data["units"], load)
        if not (_finite(report) and _finite(views)):
            raise FloatingPointError("Non-finite result")
    except (ValueError, TypeError, KeyError, np.linalg.LinAlgError, FloatingPointError, OverflowError, ZeroDivisionError) as exc:
        detail = (str(exc) or exc.__class__.__name__) if not isinstance(exc, (FloatingPointError, OverflowError, ZeroDivisionError, np.linalg.LinAlgError)) \
            else UNSOLVABLE_REPAIR
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    needs = solve_needs(repair, load)
    answer = report["lap"].get("answer") or {}
    run_id = _record(request, actor, problem, response={"kind": report["kind"], "units": report["units"], "sizes": report["sizes"], "load": report["lap"].get("load"),
                                                        "peak_shear": answer.get("peak_shear"), "elastic_limit_load": answer.get("elastic_limit_load"),
                                                        "solve_needs": [need["path"] for need in needs]})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return RepairAnswer(run_id=None if run_id is None else str(run_id), engine_version=version("anisotropy-engine"), repair=data, report=report,
                        views=views, needs=needs, bond_needs=bond_needs(repair, load), ply_needs=ply_needs(repair, load), standing=standing)


def _repair_standing(repair, units: str, load: float | None) -> dict[str, Any]:
    """The hand calculation judged by its own checks (ADR-0208), with the Repair agent's skills for the situations they found."""
    standing = repair_standing(repair, units, load)
    return {**standing, "skills": specialists.skills_for("repair", standing["situations"])}


JOINTS = "/v1/joints/analyze"
UNSOLVABLE_JOINT = "These values do not give a finite, solvable joint. Check the values and their units."


def _joint_headline(report: dict[str, Any]) -> list[dict[str, Any]]:
    """Each adhesive's headline numbers, for a record: its elastic limit load, the load it fails at where it is worked to it, what
    fails first where an adherend's strength is stated, and its
    largest shear stress under the load stated, at its failure when that load is past it, or at its elastic limit with no load."""
    return [{"name": a["name"], "elastic_limit_load": a["elastic_limit_load"], **({"elastic_limit_shear": a["elastic_limit_shear"]} if "elastic_limit_shear" in a else {}), **({"failure_load": a["failure_load"]} if "failure_load" in a else {}),
             **({"breaks": {key: a["breaks"][key] for key in ("first", "load", "missing")}} if "breaks" in a else {}),
             **({"bent": {**{key: a["bent"][key] for key in ("elastic_limit_load", "failure_load") if key in a["bent"]},
                          **({"breaks": {key: a["bent"]["breaks"][key] for key in ("first", "load", "missing")}} if "breaks" in a["bent"] else {})}} if "bent" in a else {}),
             "peak_shear": (a["at_load"] or (a["at_failure"] if a.get("past_failure") is not None else a["at_limit"]))["peak_shear"]} for a in report["adhesives"]]


@app.post(JOINTS, response_model=JointAnswer)
def analyze_joint_endpoint(problem: JointRequest, actor: Actor, request: Request, response: Response) -> JointAnswer:
    """A bonded joint worked by hand (ADR-0184): the table read by the engine's own rules, and each adhesive's answer under the load stated
    and at its elastic limit load, from the stepped lap's shear-lag model (ADR-0130). Recorded with its actor (ADR-0026): the table's
    size and each adhesive's headline numbers, not the stations. Answers in milliseconds."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.joint
        report = joint_report(joint_from_dict(data))
        if not _finite(report):
            raise FloatingPointError("Non-finite result")
    except (ValueError, TypeError, KeyError, tomllib.TOMLDecodeError, np.linalg.LinAlgError, FloatingPointError, OverflowError, ZeroDivisionError) as exc:
        detail = (str(exc) or exc.__class__.__name__) if not isinstance(exc, (FloatingPointError, OverflowError, ZeroDivisionError, np.linalg.LinAlgError)) \
            else UNSOLVABLE_JOINT
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    headline = _joint_headline(report)
    run_id = _record(request, actor, problem, response={"units": report["units"], "steps": len(data["steps"]), "adhesives": headline})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return JointAnswer(run_id=None if run_id is None else str(run_id), engine_version=version("anisotropy-engine"), joint=data, report=report)


JOINT_COMPARE = "/v1/joints/compare"


@app.post(JOINT_COMPARE, response_model=JointCompareAnswer)
def compare_joint_endpoint(problem: JointCompareRequest, actor: Actor, request: Request, response: Response) -> JointCompareAnswer:
    """A bonded joint worked by hand at several values of one of its inputs (ADR-0184 amendment 32), each a whole joint of its own, in
    tens of milliseconds. Nothing is kept or changed. Recorded with its actor: the value compared and each row's headline numbers."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.joint
        found = compare_joint(data, problem.path, [value.model_dump() for value in problem.values], problem.between)
        if not _finite(found):
            raise FloatingPointError("Non-finite result")
    except (ValueError, TypeError, KeyError, tomllib.TOMLDecodeError, np.linalg.LinAlgError, FloatingPointError, OverflowError, ZeroDivisionError) as exc:
        detail = (str(exc) or exc.__class__.__name__) if not isinstance(exc, (FloatingPointError, OverflowError, ZeroDivisionError, np.linalg.LinAlgError)) \
            else UNSOLVABLE_JOINT
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    run_id = _record(request, actor, problem, response={key: found[key] for key in ("path", "unit", "rows", "flat")})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return JointCompareAnswer(run_id=None if run_id is None else str(run_id), engine_version=version("anisotropy-engine"), joint=data, comparison=found)


JOINT_CASES = "/v1/joints/cases"


@app.post(JOINT_CASES, response_model=JointCasesAnswer)
def joint_cases_endpoint(problem: JointCasesRequest, actor: Actor, request: Request, response: Response) -> JointCasesAnswer:
    """Several bonded joints worked by hand side by side (ADR-0238), each a whole joint of its own, in tens of milliseconds, over a range of one input too.
    Nothing is kept or changed. Recorded with its actor: each case's name, what differs in it and its headline numbers."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.joint
        found = joint_cases(data, [case.model_dump() for case in problem.cases], None if problem.against is None else problem.against.model_dump(by_alias=True))
        if not _finite(found):
            raise FloatingPointError("Non-finite result")
    except (ValueError, TypeError, KeyError, tomllib.TOMLDecodeError, np.linalg.LinAlgError, FloatingPointError, OverflowError, ZeroDivisionError) as exc:
        detail = (str(exc) or exc.__class__.__name__) if not isinstance(exc, (FloatingPointError, OverflowError, ZeroDivisionError, np.linalg.LinAlgError)) \
            else UNSOLVABLE_JOINT
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    kept = [{key: case[key] for key in ("name", "differs", "refused")} | {"adhesives": [{key: row[key] for key in ("peak_shear", "elastic_limit_load", "failure_load", "expected_load", "first")} for row in case["adhesives"]]}
            for case in found["cases"]]
    run_id = _record(request, actor, problem, response={"cases": kept})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return JointCasesAnswer(run_id=None if run_id is None else str(run_id), engine_version=version("anisotropy-engine"), joint=data, found=found)


# ----------------------------------------------------------------------------- a request worked as stages (ADR-0191)

REQUESTS = PROJECTS + "/{project_id}/requests"
PLAN_REPLACED = "This plan was replaced by a changed one. Approve the stage's plan as it is now."
STAGE_NOT_WAITING = "This stage is not waiting for your approval, so it cannot be changed."
CHANGE_NOT_PLANNED = "That change could not be planned, so the stage is as it was."
REQUEST_MOVED = "This request moved on meanwhile. Read it again."
STAGE_PLAN_GONE = "The plan of this stage is gone, so the request stopped."
STAGE_STOPPED = "This stage's plan stopped before it finished."


def _orchestrator_on(request: Request) -> None:
    """404, as for a route that does not exist, unless the deployment offers requests worked as stages (`ANISOTROPY_ORCHESTRATOR`)."""
    if not getattr(getattr(request.app.state, "settings", None), "orchestrator", False):
        raise HTTPException(status_code=404, detail="Not Found")


def _stage_names_plan(engine, row, plan) -> None:
    """409 for a plan made for a stage of a request that the stage no longer names: the engineer changed the stage, and the plan it
    was replaced by is the one to approve (ADR-0191 amendment 7). A plan of no request passes."""
    trace = getattr(plan, "trace_id", None)
    if trace is None:
        return
    try:
        kept = fetch_projectless_request(engine, trace, plan.kind) if row is None else fetch_request(engine, row.id, trace)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if kept is not None and any(str(plan.id) in stage.get("replaced", []) for stage in kept.stages):
        raise HTTPException(status_code=409, detail=PLAN_REPLACED)


def _request_kind(row, content: dict[str, Any]) -> str:
    if row.kind == "wing":
        return "wing"
    if row.kind == "fea":
        return planner.kind_of(content)
    raise HTTPException(status_code=422, detail=f"a {row.kind} project has no model to work on")


def _requesters_request(request: Request, actor: str, project_id: uuid.UUID, request_id: uuid.UUID):
    """A request of one of the requester's projects; 404 otherwise, in the same words for another's as for none."""
    engine, row = _requesters_project(request, actor, project_id)
    try:
        kept = fetch_request(engine, row.id, request_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if kept is None:
        raise HTTPException(status_code=404, detail=f"No request {request_id} of yours")
    return engine, row, kept


def _step_agents(kind: str, plan) -> dict[str, str]:
    """The agent each step of a stage's plan is shown under, by the step's number: the agent that owns its tool in the planner's file
    (ADR-0185), or the step's own role where no agent owns it yet (the server's check, a coupon's row)."""
    # a stage that states a part's shape is planned by the planner of shapes, whatever the request's kind (ADR-0206 amendment 9)
    spec = specialists.load(orchestrator.SHAPE_PLANNER) if getattr(plan, "kind", None) == "draft" else orchestrator.planner_of(kind)
    owners = spec.owners()
    return {str(step["n"]): (specialists.agent(owners[step["tool"]]).shown_as if owners.get(step["tool"]) else str(step.get("role") or ""))
            for step in plan.steps}


def _not_placed(request: Request, kept, stages: list[StageOutput]) -> list[str] | None:
    """The numbers the request's statement writes that no step's quote holds, no plan lists as not read and no stage still to be
    planned carries (ADR-0206 amendment 3, `account`): found by code from the quotes, said beside the request and changing nothing.
    On a part, a length that is a size of the part as read is the part's own. None when it is not counted: a request with no stages
    (nothing was tried), or a part's request read without its map."""
    if not stages:
        return None
    lengths: list[Decimal] = []
    if kept.kind == "part":
        part_map = getattr(request.state, "part_map", None)
        if not isinstance(part_map, dict):
            return None
        lengths = account.part_lengths(part_map)
    held = [{"words": s.words, "plan": None if s.plan is None or s.verification is not None else {
        "state": s.plan.state, "steps": [{"quote": step.quote, "line": step.line, "question": step.question, "change": step.change} for step in s.plan.steps],
        "unread": [{"quote": u.quote} for u in s.plan.unread]}} for s in stages]
    return account.not_placed(kept.ask, account.request_spans(held), lengths, account.request_values(held))


def _request_output(request: Request, engine, kept) -> AgentRequestOutput:
    stages: list[StageOutput] = []
    try:
        for stage in kept.stages:
            plan = fetch_any_plan(engine, uuid.UUID(stage["plan"])) if stage.get("plan") else None
            shown = {key: value for key, value in stage.items() if key not in ("answered", "agents_before")}  # how a stage was picked up, or given its agents again, is the server's (amendment 17)
            stages.append(StageOutput(**{**shown, "plan": None if plan is None else _plan_output(request, engine, plan),
                                         "step_agents": {} if plan is None else _step_agents(kept.kind, plan)}))
        made, _ = trace_calls(engine, kept.id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return AgentRequestOutput(not_placed=_not_placed(request, kept, stages), id=str(kept.id), kind=kept.kind, project=None if kept.project_id is None else str(kept.project_id), ask=kept.ask, state=kept.state, stages=stages,
                              question=kept.question, reason=kept.reason, writer=kept.writer, model=kept.model, calls=made,
                              most_calls=orchestrator.MAX_CALLS, most_stages=orchestrator.MAX_STAGES,
                              requests_left=_plans_left(request, engine, _email(request)), created_at=kept.created_at.isoformat(),
                              withheld=kept.state == "refused", opens=orchestrator.opens_of(kept.state, kept.reason))


def _request_summary(body: BaseModel) -> dict[str, Any]:
    """A request as its run record keeps it: its state and each stage's agents, state and plan, never a plan's steps or a stage's facts,
    which their own rows keep."""
    return {"id": body.id, "kind": body.kind, "state": body.state, "question": body.question, "reason": body.reason, "opens": body.opens, "calls": body.calls,
            "stages": [{"n": s.n, "id": s.id, "agents": s.agents, "state": s.state, "plan": None if s.plan is None else s.plan.id, "run": s.run}
                       for s in body.stages]}


def _request_llm(body: AgentRequestOutput) -> tuple[str | None, str | None]:
    return (body.writer, body.model) if body.model else (None, None)


@app.post(REQUESTS, response_model=AgentRequestOutput)
def work_a_request(project_id: uuid.UUID, problem: AgentRequestIn, actor: Actor, request: Request, response: Response) -> AgentRequestOutput:
    """An engineer's sentence on a kept project listed as stages (ADR-0191, `orchestrator.py`): one call to the model, one more with
    the reasons when its list fails the orchestrator's checks, then the stages (`staged`), the question it asks back (`question`) or
    why there are none (`refused`). With no model, `unavailable`, and the page asks the open page's planner as before; past the day's
    planned requests, `capped` with no call. Nothing is planned, changed or run here: each stage goes on by `/advance`. Offered only
    where the deployment says so (404 otherwise). Recorded as a run, and each call to the model as a row of `model_calls`; the
    request's id is the trace those rows name."""
    _orchestrator_on(request)
    engine, row = _requesters_project(request, actor, project_id)
    kind = _request_kind(row, dict(row.content))
    calls: list[ModelCall] = []
    request_id = uuid.uuid4()
    request.state.trace = Trace(request_id, request_id)

    def compute() -> AgentRequestOutput:
        left = _plans_left(request, engine, _email(request))
        if left is not None and left <= 0:
            made = orchestrator.Staged("capped", reason=planner.PLAN_LIMIT_REASON)
        else:
            made = _stages_for(request, engine, actor, kind, problem.ask, row.id,
                               lambda answer: orchestrator.make_stages(_assistant(request, actor), problem.ask, kind, calls, answer=answer))
        now = dt.datetime.now(dt.timezone.utc)
        settings = getattr(request.app.state, "settings", None)
        try:
            kept = add_request(engine, id=request_id, project_id=row.id, kind=kind, user_email=_email(request), actor=actor, ask=problem.ask,
                               state=made.state, stages=made.stages, question=made.question, reason=made.reason, writer=made.writer,
                               model=made.model, orchestrator_version=made.version or (specialists.orchestrator().version if calls else None),
                               cost_cap_usd=getattr(settings, "orchestrator_cost_cap_usd", orchestrator.COST_CAP_DEFAULT),
                               created_at=now, updated_at=now)
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        return _request_output(request, engine, kept).model_copy(update={"calls": len(calls)})

    return _deliver(request, response, actor, problem, compute, llm_of=_request_llm, calls=calls, endpoint=REQUESTS, recorded=_request_summary)


@app.get(REQUESTS + "/{request_id}", response_model=AgentRequestOutput)
def read_request(project_id: uuid.UUID, request_id: uuid.UUID, actor: Actor, request: Request) -> AgentRequestOutput:
    """A request as it stands (ADR-0191): its stages, each with its plan as the plan's own route answers it now."""
    _orchestrator_on(request)
    engine, _, kept = _requesters_request(request, actor, project_id, request_id)
    return _request_output(request, engine, kept)


def _wing_suggestion_facts(request: Request, actor: str, content: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """The wing's suggestion read for a stage (the read tool `materials.suggest_wing_change`), as its own route answers it and records
    it: what the stage keeps as its facts, the engine's sentences and numbers and nothing of the wing, and the run that read it."""
    request.state.route_as = WING_SUGGESTION  # the read's run is recorded under its own route, not the request's (`_record`)
    try:
        answer = suggest_wing_change(WingRequest(wing=content.get("wing")), actor, request, Response())
    finally:
        request.state.route_as = None
    picked = answer.suggestion or {}
    before = ((answer.before or {}).get("governing") or {}).get("margin_ultimate")
    after = ((picked.get("after") or {}).get("governing") or {}).get("margin_ultimate")
    return ({"tool": "suggest_wing_change", "state": answer.state, "passes": answer.passes, "basis": answer.basis, "reason": answer.reason,
             "lowest": answer.lowest, "change": picked.get("title"), "why": picked.get("why"), "words": picked.get("words"),
             "lowest_margin_before": before, "lowest_margin_after": after, "mass_added": picked.get("mass_added"),
             "mass_unit": (answer.units or {}).get("mass")}, answer.run_id)


def _report_facts(request: Request, actor: str, kept, content: dict[str, Any], stage: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """The Report agent's stage (the read tool `report.write_report`, ADR-0192): the project's report written as its own route writes
    and records it, with the stage's words as what the engineer asked of it. What the stage keeps as its facts is which report it is,
    who wrote it and the verdict it carries, never its words; the report is its own row's."""
    request.state.route_as = REPORTS  # the report's run is recorded under its own route, not the request's (`_record`)
    try:
        asked = orchestrator.sentence_of(stage["words"])[:MAX_REPORT_ASK] or None
        written = write_a_report(kept.project_id, ReportRequest(ask=asked), actor, request, Response())
    finally:
        request.state.route_as = None
    results = next(s for s in written.sections if s.key == "results")
    return ({"tool": "write_report", "report": written.id, "title": written.title, "writer": written.writer, "withheld": written.withheld,
             "verdict": list(results.verdict)}, written.run_id)


# The read tools a stage runs on the kept project, by id in the one tool list: every id `orchestrator.READS` names, and no other. Each
# is given the request, who asked, the kept request, what the stage is read from and the stage, and gives what the stage keeps as its
# facts and the run that read it.
STAGE_READERS: dict[str, Callable[[Request, str, Any, dict[str, Any], dict[str, Any]], tuple[dict[str, Any], str | None]]] = {
    "materials.suggest_wing_change": lambda request, actor, kept, content, stage: _wing_suggestion_facts(request, actor, content),
    "report.write_report": _report_facts,
    # the Verification agent's stage is worked by its own branch (`_advance_verification`): it waits for the engineer between its steps
    "verification.propose_rule": lambda request, actor, kept, content, stage: _verification_is_not_read_here(),
}


def _verification_is_not_read_here() -> tuple[dict[str, Any], str | None]:
    raise RuntimeError("a verification stage is worked by its own branch, never read at once")


def _fail(stage: dict[str, Any], note: str | None) -> dict[str, Any]:
    stage.update(state="failed", note=note)
    return {"state": "stopped", "reason": note}


def _advance(request: Request, actor: str, engine, kept, stages: list[dict[str, Any]], stage: dict[str, Any], calls: list[ModelCall],
             content: dict[str, Any], plan_stage: Callable[[str], PlanOutput]) -> dict[str, Any]:
    """One step of a request, on a copy of its stages: the fields of the request that change beside them (`_advance_request`).
    `content` is what a stage that only reads is read from, and `plan_stage` plans a working stage's sentence as a plan of its kind."""
    if orchestrator.confirms(stage):  # the Verification agent's: it reads, and waits for the engineer between its steps
        return _advance_verification(request, actor, engine, kept, stages, stage, calls, content)
    if stage["state"] == "waiting":  # its plan is the engineer's to approve and the page's to carry: read how it stands
        plan = fetch_any_plan(engine, uuid.UUID(stage["plan"]))
        if plan is None:
            return _fail(stage, STAGE_PLAN_GONE)
        plan = _settle_run(request, engine, plan)
        if plan.state == "done":
            stage.update(state="done", facts=orchestrator.plan_facts(plan.state, plan.steps))
        elif plan.state == "stopped":
            stage["facts"] = orchestrator.plan_facts(plan.state, plan.steps)
            note = next((s.get("note") for s in plan.steps if s.get("state") == "failed" and s.get("note")), STAGE_STOPPED)
            if orchestrator.answers_alone_failed(plan.steps):  # the run ended: an answer not read is shown, never planned again (am. 18)
                stage["state"] = "done"
            elif not orchestrator.plan_again(stage, plan.steps, note):  # given back to its planner once, with the step and why (am. 16)
                return _fail(stage, note)
        if stage["state"] != "planned":
            return {"state": orchestrator.state_of(stages)}
    if stage["only_reads"]:
        tool_id = orchestrator.READS[kept.kind][stage["agents"][0]]
        if tool_id in orchestrator.CALLS_MODEL:  # a read that asks the model counts in the request's calls and cost, like a plan
            made, cost = trace_calls(engine, kept.id)
            capped = orchestrator.capped_reason(made, cost, kept.cost_cap_usd)
            if capped:
                return {"state": "capped", "reason": capped}
        try:
            stage["facts"], stage["run"] = STAGE_READERS[tool_id](request, actor, kept, content, stage)
        except ValidationError as exc:
            return _fail(stage, f"The project cannot be read for this stage: {_first_line(exc)}")
        except HTTPException as exc:
            if exc.status_code != 422:
                raise
            return _fail(stage, str(exc.detail))
        stage["state"] = "done"
        return {"state": orchestrator.state_of(stages)}
    made, cost = trace_calls(engine, kept.id)
    capped = orchestrator.capped_reason(made, cost, kept.cost_cap_usd)
    if capped:
        stage.pop("given_back", None)
        return {"state": "capped", "reason": capped}
    # a stage planned again carries the words it was planned with, and so does one picked up again with the answer to its question
    if stage["from_result"] and not stage.get("given_back") and not stage.get("answered"):
        chosen, reason = orchestrator.make_next(_assistant(request, actor), kept.ask, stages, stage["n"], calls)
        if chosen is None:
            return {"state": "unavailable", "reason": reason}
        if not chosen.ok:
            return _fail(stage, planner.reason_of(chosen.reasons))
        if chosen.action == "skip":
            stage.update(state="skipped", note=chosen.because)
            return {"state": orchestrator.state_of(stages)}
        if chosen.action == "stop":
            for later in stages[stage["n"] - 1:]:
                later.update(state="skipped", note=chosen.because)
            return {"state": "stopped", "reason": chosen.because}
        stage["words"] = chosen.words
        spent = cost + sum((call.cost_usd for call in calls if call.cost_usd is not None), Decimal(0))
        capped = orchestrator.capped_reason(made + len(calls), spent, kept.cost_cap_usd)
        if capped:
            return {"state": "capped", "reason": capped}
    while True:
        with planner.given_back(stage.pop("given_back", None)):
            plan = plan_stage(orchestrator.sentence_of(stage["words"]))
        stage["plan"] = str(plan.id)
        # a plan refused after its planner's two answers goes back once more, with why, before the request stops (amendment 16)
        if plan.state != "refused" or not orchestrator.plan_again(stage, [], plan.reason):
            break

        def over() -> str | None:
            spent = cost + sum((call.cost_usd for call in calls if call.cost_usd is not None), Decimal(0))
            return orchestrator.capped_reason(made + len(calls), spent, kept.cost_cap_usd)

        capped = over()
        left = orchestrator.left_undone(plan) if not capped and "pick_again" in content else []
        if left:  # its agents have no tool for these words: they are picked again before its last try (ADR-0237 amendment 9)
            plan_stage = content["pick_again"](stage, left, calls) or plan_stage
            capped = over()
        if capped:
            stage.pop("given_back", None)
            return {"state": "capped", "reason": capped}
    if plan.state == "proposed":
        stage["state"] = "waiting"
        return {"state": "waiting"}
    if plan.state == "question":
        stage["note"] = plan.question
        return {"state": "question", "question": plan.question}
    if plan.state == "refused":  # its tries are spent: the engineer is told plainly, the reason kept in the checker's words (am. 30)
        return _fail(stage, orchestrator.refused_words(plan.reason))
    return {"state": plan.state, "reason": plan.reason}  # unavailable or capped: nothing was planned


VERIFICATION_NO_SOLVE = ("There is no solved result of this part to hold against the target: solve the part first, then ask again.")
VERIFICATION_STEP_NOT_RUN = "The step this round offered did not run, so the verification stopped at it"
VERIFICATION_NOT_HERE = "This stage is not a verification that waits for you."


def _verification_solve(request: Request, engine, stages: list[dict[str, Any]], stage: dict[str, Any], content: dict[str, Any]) -> str | None:
    """The solve a verification stage reads when it starts: the one the page names with the step, else the solve of the latest plan an
    earlier stage of this request carried. None when there is neither."""
    if content.get("job_id"):
        return str(content["job_id"])
    jobs = _coupon_jobs(request)
    for earlier in reversed([s for s in stages if s["n"] < stage["n"] and s.get("plan")]):
        plan = fetch_any_plan(engine, uuid.UUID(earlier["plan"]))
        if plan is None or not plan.job_id:
            continue
        try:
            _part_solve_job(request, jobs, uuid.UUID(plan.job_id))
        except (HTTPException, ValueError):  # a design's or a repair's job, or one that is gone: not a solve to read
            continue
        return str(plan.job_id)
    return None


def _verification_read(request: Request, content: dict[str, Any], job_id: str) -> dict[str, Any]:
    """The part-result of the solve a verification stage reads, held to the map and the setup the page sent with the step
    (`_solved_for_verification`: 404, 409 and 422 in its words). 422 when the step came without them."""
    if not isinstance(content.get("part_map"), dict) or not isinstance(content.get("setup"), dict):
        raise HTTPException(status_code=422, detail=PART_NOT_SENT)
    return _solved_for_verification(request, SimpleNamespace(job_id=job_id, part_map=content["part_map"], setup=content["setup"]))[0]


def _verification_capped(engine, kept, calls: list[ModelCall]) -> str | None:
    made, cost = trace_calls(engine, kept.id)
    spent = cost + sum((call.cost_usd for call in calls if call.cost_usd is not None), Decimal(0))
    return orchestrator.capped_reason(made + len(calls), spent, kept.cost_cap_usd)


def _verification_propose(request: Request, actor: str, engine, kept, stages: list[dict[str, Any]], stage: dict[str, Any],
                          calls: list[ModelCall], content: dict[str, Any]) -> dict[str, Any]:
    """A verification stage's pass rule proposed from the words it carries, on the solve it reads: the rule kept in the stage, which
    then waits for the engineer; a question kept there the same way, answered through the stage's change; `unavailable` and a cap as
    a plan's. A reading code refuses twice fails the stage with why."""
    held = dict(stage.get("verification") or {})
    job_id = held.get("job") or _verification_solve(request, engine, stages, stage, content)
    if job_id is None:
        return _fail(stage, VERIFICATION_NO_SOLVE)
    result = _verification_read(request, content, job_id)
    capped = _verification_capped(engine, kept, calls)
    if capped:
        return {"state": "capped", "reason": capped}
    found = verification_agent.propose(_assistant(request, actor), orchestrator.sentence_of(stage["words"])[:verification_agent.MAX_ASK],
                                       result, calls)
    if found.state == "unavailable":
        return {"state": "unavailable", "reason": found.reason}
    if found.state == "refused":
        return _fail(stage, found.reason)
    held.update(job=job_id, rule=found.rule, question=found.question, rounds=[], skills=[], plans=list(held.get("plans") or []))
    stage.update(state="waiting", verification=held, facts=orchestrator.verification_facts(held), note=found.question, plan=None)
    return {"state": "waiting"}


def _verification_round(request: Request, actor: str, engine, kept, stages: list[dict[str, Any]], stage: dict[str, Any],
                        calls: list[ModelCall], content: dict[str, Any], job_id: str) -> dict[str, Any]:
    """One round of a verification stage's confirmed rule, on the solve named: worked by code alone (`verification.work_round`) and
    kept in the stage. A round that ends the verification ends the stage with its answer; a question stays in the stage for the
    engineer to answer by going on; a step is planned by the part's planner as a plan of the stage, which the engineer approves and
    the page carries like any other (422 in the rule's or the solve's words; a step past the request's caps is not planned)."""
    held = dict(stage["verification"])
    result = _verification_read(request, content, job_id)
    try:
        worked = verification_agent.work_round(held["rule"], result, content["setup"], content["part_map"], list(held.get("rounds") or []))
    except verification_agent.RuleRefused as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    held.update(job=job_id, rounds=[*(held.get("rounds") or []), worked],
                skills=specialists.skills_for(verification_agent.AGENT, worked["situations"]))
    stage.update(verification=held, facts=orchestrator.verification_facts(held), plan=None, note=None)
    if worked["state"] in verification_agent.ENDED:
        stage["state"] = "done"
        return {"state": orchestrator.state_of(stages)}
    fix = worked.get("fix") or {}
    if worked["state"] == "fix" and fix.get("words") and callable(content.get("plan_step")):
        if _verification_capped(engine, kept, calls):  # the step is not planned past the caps: the round's finding stands, to go on from
            stage["note"] = orchestrator.CAPPED_COST
            return {"state": "waiting"}
        plan = content["plan_step"](fix["words"], calls)
        if plan.state == "proposed":
            stage["plan"] = str(plan.id)
        else:  # the planner could not state the step: said, and the engineer may go on without it
            stage["note"] = " ".join(part for part in (VERIFICATION_STEP_NOT_RUN + ".", plan.question or plan.reason) if part)
    return {"state": "waiting"}


def _advance_verification(request: Request, actor: str, engine, kept, stages: list[dict[str, Any]], stage: dict[str, Any],
                          calls: list[ModelCall], content: dict[str, Any]) -> dict[str, Any]:
    """One step of a Verification agent's stage (ADR-0221 amendment 1). Not started: its pass rule is proposed and the stage waits. A
    stage that waits on the engineer (the rule to confirm, a question, a step's plan to approve) stays as it is: the engineer's word
    comes by the stage's own routes. A step's plan that the page carried to its end gives the solve the next round reads; one that
    stopped ends the verification there, with why."""
    if stage["state"] == "planned":
        return _verification_propose(request, actor, engine, kept, stages, stage, calls, content)
    if not stage.get("plan"):
        return {"state": "waiting"}
    plan = fetch_any_plan(engine, uuid.UUID(stage["plan"]))
    if plan is None:
        return _fail(stage, STAGE_PLAN_GONE)
    if plan.state == "done" and plan.job_id:
        held = dict(stage["verification"])
        held["plans"] = [*(held.get("plans") or []), str(plan.id)]
        stage["verification"] = held
        return _verification_round(request, actor, engine, kept, stages, stage, calls, content, str(plan.job_id))
    if plan.state in ("done", "stopped", "refused"):
        note = next((s.get("note") for s in plan.steps if s.get("state") == "failed" and s.get("note")), None)
        return _fail(stage, f"{VERIFICATION_STEP_NOT_RUN}: {note}" if note else f"{VERIFICATION_STEP_NOT_RUN}.")
    return {"state": "waiting"}


def _verification_word(request: Request, response: Response, actor: str, engine, kept, n: int, endpoint: str, content: dict[str, Any],
                       change: str | None = None) -> AgentRequestOutput:
    """The engineer's word at a verification stage that waits, kept and recorded as a step of the request. With `change`, the rule is
    proposed again from the stage's words and the engineer's (before any round; 409 after one). Without, the stage goes on
    (`orchestrator.round_asked`): the rule is confirmed and its first round worked, or the next round is worked after a question, or
    after a step the engineer leaves out, whose plan can then no longer be approved. 409 when the stage is not one that waits so."""
    before = [dict(stage) for stage in kept.stages]
    stages = [dict(stage) for stage in kept.stages]
    stage = orchestrator.current(stages)
    if kept.state != "waiting" or stage is None or stage["n"] != n or stage["state"] != "waiting" or not orchestrator.confirms(stage):
        raise HTTPException(status_code=409, detail=VERIFICATION_NOT_HERE)
    held = dict(stage.get("verification") or {})
    try:
        plan = fetch_any_plan(engine, uuid.UUID(stage["plan"])) if stage.get("plan") else None
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    request.state.trace = Trace(kept.id, uuid.UUID(stage["id"]))
    calls: list[ModelCall] = []
    if change is not None:
        if held.get("rounds"):
            raise HTTPException(status_code=409, detail=orchestrator.STAGE_COMPARED)
        if not change.strip():
            raise HTTPException(status_code=422, detail="Say what to change in this stage.")
    else:
        asked, why_not = orchestrator.round_asked(held, None if plan is None else plan.state)
        if asked is None:
            raise HTTPException(status_code=409, detail=why_not)

    def compute() -> AgentRequestOutput:
        if change is not None:
            stage.update(words=[*stage["words"], change.strip()], changes=[*stage.get("changes", []), change.strip()], state="planned")
            fields = _verification_propose(request, actor, engine, kept, stages, stage, calls, content)
            if stage["state"] != "waiting":  # refused, or no model: the stage is as it was, and the engineer is told why
                raise HTTPException(status_code=422, detail=" ".join(part for part in (CHANGE_NOT_PLANNED, stage.get("note") or fields.get("reason")) if part))
        else:
            if asked == "decline":
                stage.update(replaced=[*stage.get("replaced", []), str(plan.id)], plan=None)
            fields = _verification_round(request, actor, engine, kept, stages, stage, calls, content, str(content.get("job_id") or held["job"]))

        def edit(live: list[dict[str, Any]]) -> dict[str, Any]:
            if live != before:
                raise _Moved
            live[:] = stages
            return fields

        try:
            edited = edit_request(engine, kept.id, edit, dt.datetime.now(dt.timezone.utc))
        except _Moved as exc:
            raise HTTPException(status_code=409, detail=REQUEST_MOVED) from exc
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        if edited is None:
            raise HTTPException(status_code=404, detail=f"No request {kept.id} of yours")
        shown = _request_output(request, engine, edited)
        return shown.model_copy(update={"calls": shown.calls + len(calls)})

    return _deliver(request, response, actor, AdvanceReceipt(request=str(kept.id), stage=n), compute, calls=calls, endpoint=endpoint,
                    recorded=_request_summary)


class _Moved(Exception):
    pass


def _first_line(exc: Exception) -> str:
    return str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__


def _advance_request(request: Request, response: Response, actor: str, engine, kept, body: BaseModel | None, endpoint: str,
                     content: dict[str, Any], plan_stage: Callable[[str, list[ModelCall]], PlanOutput]) -> AgentRequestOutput:
    """One step of a request of any kind, kept and recorded (`advance_a_request`, `advance_a_repair_request`)."""
    if kept.state in orchestrator.ENDED:
        return _request_output(request, engine, kept)
    before = [dict(stage) for stage in kept.stages]
    stages = [dict(stage) for stage in kept.stages]
    stage = orchestrator.current(stages)
    request.state.trace = Trace(kept.id, kept.id if stage is None else uuid.UUID(stage["id"]))
    calls: list[ModelCall] = []
    receipt = AdvanceReceipt(request=str(kept.id), stage=None if stage is None else stage["n"])

    def compute() -> AgentRequestOutput:
        fields = {"state": "done"} if stage is None else _advance(request, actor, engine, kept, stages, stage, calls, content,
                                                                  lambda sentence: plan_stage(sentence, calls))

        def edit(live: list[dict[str, Any]]) -> dict[str, Any]:
            if live != before:
                raise _Moved
            live[:] = stages
            return fields

        try:
            edited = edit_request(engine, kept.id, edit, dt.datetime.now(dt.timezone.utc))
        except _Moved as exc:
            raise HTTPException(status_code=409, detail=REQUEST_MOVED) from exc
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        if edited is None:
            raise HTTPException(status_code=404, detail=f"No request {kept.id} of yours")
        made = _request_output(request, engine, edited)
        return made.model_copy(update={"calls": made.calls + len(calls)})

    return _deliver(request, response, actor, receipt, compute, calls=calls, endpoint=endpoint, recorded=_request_summary)


@app.post(REQUESTS + "/{request_id}/advance", response_model=AgentRequestOutput)
def advance_a_request(project_id: uuid.UUID, request_id: uuid.UUID, actor: Actor, request: Request, response: Response) -> AgentRequestOutput:
    """One step of a request worked as stages (ADR-0191), at the stage it stands at. A stage not started: one that only reads runs its
    read tool on the project as it stands, at once, and keeps what it found; any other is planned by the project's planner on the words
    it carries, as a plan like any other, which the engineer approves and the page carries through the plan's own routes (a stage that
    waits on a result first asks the model, once more with the reasons, for quotes of what was found; it may be skipped, or the request
    stopped, with the fact that shows why). A stage whose plan is open: the plan is read, and the stage ends as it ended. A request that
    has ended is answered as it stands. Before a call to the model the request's calls and their cost are counted, and past `MAX_CALLS`
    or the cost cap it is `capped`. 409 when the request moved on meanwhile. Recorded as a run; every plan, run and call it makes names
    the request and the stage."""
    _orchestrator_on(request)
    engine, row, kept = _requesters_request(request, actor, project_id, request_id)
    content = dict(row.content)
    return _advance_request(request, response, actor, engine, kept, None, REQUESTS + "/{request_id}/advance", content,
                            lambda sentence, calls: _plan_on_project(request, actor, engine, row, content, sentence, calls))


def _change_stage(request: Request, response: Response, actor: str, engine, kept, n: int, said: str, endpoint: str,
                  plan_stage: Callable[[str, list[ModelCall]], PlanOutput]) -> AgentRequestOutput:
    """A waiting stage of a request of any kind planned again with the engineer's change (`change_a_stage`, `change_a_repair_stage`)."""
    before = [dict(stage) for stage in kept.stages]
    stages = [dict(stage) for stage in kept.stages]
    stage = orchestrator.current(stages)
    if kept.state != "waiting" or stage is None or stage["n"] != n or stage["state"] != "waiting" or not stage.get("plan"):
        raise HTTPException(status_code=409, detail=STAGE_NOT_WAITING)
    try:
        waiting = fetch_any_plan(engine, uuid.UUID(stage["plan"]))
        made, cost = trace_calls(engine, kept.id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if waiting is None or waiting.state != "proposed":
        raise HTTPException(status_code=409, detail=STAGE_NOT_WAITING)
    capped = orchestrator.capped_reason(made, cost, kept.cost_cap_usd)
    if capped:
        raise HTTPException(status_code=409, detail=capped)
    request.state.trace = Trace(kept.id, uuid.UUID(stage["id"]))
    calls: list[ModelCall] = []
    change = said.strip()
    if not change:
        raise HTTPException(status_code=422, detail="Say what to change in this stage.")

    def compute() -> AgentRequestOutput:
        words = [*stage["words"], change]
        with planner.changed_by(change):  # what it changes may take the place of a word the stage was planned from
            plan = plan_stage(orchestrator.sentence_of(words), calls)
        if plan.state != "proposed":
            told = plan.question if plan.state == "question" else plan.reason
            raise HTTPException(status_code=422, detail=" ".join(part for part in (CHANGE_NOT_PLANNED, told) if part))
        stage.update(words=words, plan=str(plan.id), changes=[*stage.get("changes", []), change],
                     replaced=[*stage.get("replaced", []), str(waiting.id)])

        def edit(live: list[dict[str, Any]]) -> dict[str, Any]:
            if live != before:
                raise _Moved
            live[:] = stages
            return {"state": "waiting"}

        try:
            edited = edit_request(engine, kept.id, edit, dt.datetime.now(dt.timezone.utc))
        except _Moved as exc:
            raise HTTPException(status_code=409, detail=REQUEST_MOVED) from exc
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        if edited is None:
            raise HTTPException(status_code=404, detail=f"No request {kept.id} of yours")
        shown = _request_output(request, engine, edited)
        return shown.model_copy(update={"calls": shown.calls + len(calls)})

    receipt = AdvanceReceipt(request=str(kept.id), stage=n)
    return _deliver(request, response, actor, receipt, compute, calls=calls, endpoint=endpoint, recorded=_request_summary)


@app.post(REQUESTS + "/{request_id}/stages/{n}/change", response_model=AgentRequestOutput)
def change_a_stage(project_id: uuid.UUID, request_id: uuid.UUID, n: int, problem: StageChangeIn, actor: Actor, request: Request,
                   response: Response) -> AgentRequestOutput:
    """A stage that waits for the engineer's approval, planned again with what they want changed (ADR-0191 amendment 7). The change is
    the engineer's own sentence, so the stage carries it after the words it had; the project's planner plans the stage's words again,
    and a plan it proposes takes the place of the one that waited, which can no longer be approved. Anything else (a question back, a
    refusal, no model, the day's planned requests used) leaves the stage as it was, answered 422 with the planner's words. 409 when the
    request moved on, the stage is not the one waiting, or its plan was approved already; `capped` reasons are answered 409 too, with
    nothing planned. Counts in the request's calls and cost and in the day's planned requests. Recorded as a run under the stage."""
    _orchestrator_on(request)
    engine, row, kept = _requesters_request(request, actor, project_id, request_id)
    return _change_stage(request, response, actor, engine, kept, n, problem.change, REQUESTS + "/{request_id}/stages/{n}/change",
                         lambda sentence, calls: _plan_on_project(request, actor, engine, row, dict(row.content), sentence, calls))


# ----------------------------------------------------------------------------- a repair's requests (ADR-0191 amendment 10)

REPAIR_REQUESTS = "/v1/workspace/repair-requests"


def _requesters_repair_request(request: Request, actor: str, request_id: uuid.UUID, kind: str = "repair"):
    """A repair's request, or a part's (`kind`), when it is the requester's (`owns_plan`); 404 otherwise, in the same words for another's
    as for none."""
    engine = _records_engine(request)
    try:
        kept = fetch_projectless_request(engine, request_id, kind)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if kept is None or not owns_plan(kept, actor, _email(request)):
        raise HTTPException(status_code=404, detail=f"No request {request_id} of yours")
    return engine, kept


def _read_repair(repair: dict[str, Any]) -> None:
    """The description read by the engine, which refuses it in its words (422); one that states nothing yet is a repair to describe
    (ADR-0136 amendment 10)."""
    if repair_unstated(repair):
        return
    try:
        repair_from_dict(repair)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc) or exc.__class__.__name__) from exc


def _plan_repair_stage(request: Request, actor: str, engine, repair: dict[str, Any]) -> Callable[[str, list[ModelCall]], PlanOutput]:
    """A stage's sentence planned on the repair the page holds, as the repair's own plan route plans one."""
    return lambda sentence, calls: _plan_and_keep(
        request, actor, engine, sentence, kind="repair", project_id=None, base=planner_kinds.repair_digest(repair),
        make=lambda assistant: planner_kinds.make_repair_plan(assistant, sentence, repair, calls, []), calls=calls,
        specialist=planner_kinds.REPAIR)


ANSWER_WITHIN = dt.timedelta(hours=2)  # how long after a stage's question a sentence that continues its own is read as the answer


def _stage_answer(request: Request, engine, actor: str, kind: str, ask: str, listed: bool = True) -> tuple[str | None, Any]:
    """The part of this sentence that answers a stage's question back (ADR-0191 amendment 14), and the request that asked it: the
    asker's latest request of this kind ended with a stage's plan asking, and this sentence is that one with words after it, as each
    page sends an answer. (None, None) otherwise, and when the earlier requests cannot be read: the stages are then listed as for any
    sentence. With `listed` False, the request asked back before any stage was listed."""
    try:
        earlier = stage_question(engine, kind, _email(request), actor, dt.datetime.now(dt.timezone.utc) - ANSWER_WITHIN, listed)
    except SQLAlchemyError:
        return None, None
    answer = None if earlier is None else orchestrator.answer_of(earlier.ask, ask)
    return (answer, earlier) if answer else (None, None)


def _stages_for(request: Request, engine, actor: str, kind: str, ask: str, project_id: uuid.UUID | None,
                make: Callable[[str | None], orchestrator.Staged]) -> orchestrator.Staged:
    """A sentence's stages: when it answers the question a stage of the asker's latest request asked, on the same project (or none),
    that request's stages picked up again with the answer, with no call to the model (amendment 17); otherwise the stages the model
    lists (`make`, given the answer when there is one, amendment 14)."""
    answer, earlier = _stage_answer(request, engine, actor, kind, ask)
    if earlier is not None and earlier.project_id == project_id:
        stages = orchestrator.resume(earlier.stages, answer)
        if stages is not None:
            return orchestrator.Staged("staged", stages=stages, writer=earlier.writer, model=earlier.model, version=earlier.orchestrator_version)
    return make(answer)


def _list_a_request(request: Request, response: Response, actor: str, kind: str, ask: str, kept_input: BaseModel, read: Callable[[], None],
                    endpoint: str, project_id: uuid.UUID | None = None, part_held: bool = True, sized: bool = False,
                    designs: list[dict[str, Any]] | None = None, known: Callable[[bool], orchestrator.Staged | None] = lambda answered: None,
                    stopped: planner.Planned | None = None, damaged: dict[str, Any] | None = None) -> AgentRequestOutput:
    """A sentence listed as stages on what the page holds, with no kept project (a repair's, a part's): `read` refuses what was sent
    before any call to the model; then as a project's request. `known` gives the stages code knows from what the page holds, told whether
    the sentence carries an answer, and the model is then not asked for them (ADR-0237). `damaged`: the damaged part the page holds, of which
    that model is told only that it is there. `stopped`: what the places clicked leave to ask, with no model asked (ADR-0255). `kept_input` is what the run record keeps of the body. `designs`: the
    library's designs close to a part's sentence with no part yet, shown to the model that lists the stages (ADR-0215 amendment 3)."""
    _orchestrator_on(request)
    engine = _records_engine(request)
    calls: list[ModelCall] = []
    request_id = uuid.uuid4()
    request.state.trace = Trace(request_id, request_id)

    def compute() -> AgentRequestOutput:
        read()
        left = _plans_left(request, engine, _email(request))
        if stopped is not None:
            made = orchestrator.Staged(stopped.state, question=stopped.question, reason=stopped.reason, writer=stopped.writer)
        elif left is not None and left <= 0:
            made = orchestrator.Staged("capped", reason=planner.PLAN_LIMIT_REASON)
        else:
            part_map = getattr(request.state, "part_map", None)  # a length that is a size of the part held is the part's own
            made = _stages_for(request, engine, actor, kind, ask, project_id, lambda answer: known(answer is not None) or orchestrator.make_stages(
                _assistant(request, actor), ask, kind, calls, part_held, answer=answer, sized=sized,
                sizes_mm=account.part_lengths(part_map) if kind == "part" and isinstance(part_map, dict) else None, designs=designs, damaged=damaged))
        now = dt.datetime.now(dt.timezone.utc)
        settings = getattr(request.app.state, "settings", None)
        try:
            kept = add_request(engine, id=request_id, project_id=project_id, kind=kind, user_email=_email(request), actor=actor, ask=ask,
                               state=made.state, stages=made.stages, question=made.question, reason=made.reason, writer=made.writer,
                               model=made.model, orchestrator_version=made.version or (specialists.orchestrator().version if calls else None),
                               cost_cap_usd=getattr(settings, "orchestrator_cost_cap_usd", orchestrator.COST_CAP_DEFAULT),
                               created_at=now, updated_at=now)
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        return _request_output(request, engine, kept).model_copy(update={"calls": len(calls)})

    return _deliver(request, response, actor, kept_input, compute, llm_of=_request_llm, calls=calls, endpoint=endpoint, recorded=_request_summary)


@app.post(REPAIR_REQUESTS, response_model=AgentRequestOutput)
def work_a_repair_request(problem: RepairPlanRequest, actor: Actor, request: Request, response: Response) -> AgentRequestOutput:
    """An engineer's sentence on a repair listed as stages (ADR-0191 amendment 10), as a project's request is: one call to the model,
    one more with the reasons, then `staged`, `question` or `refused`; `unavailable` with no model, `capped` past the day's planned
    requests. A repair is no kept project, so the description comes with the sentence and with every later call; the engine reads it
    first and refuses it in its words (422). The request is the asker's. Nothing is planned, changed or run here."""
    repair = dict(problem.repair)
    return _list_a_request(request, response, actor, "repair", problem.ask, problem, lambda: _read_repair(repair), REPAIR_REQUESTS)


@app.get(REPAIR_REQUESTS + "/{request_id}", response_model=AgentRequestOutput)
def read_repair_request(request_id: uuid.UUID, actor: Actor, request: Request) -> AgentRequestOutput:
    """A repair's request as it stands: its stages, each with its plan as the repair's plan route answers it now."""
    _orchestrator_on(request)
    engine, kept = _requesters_repair_request(request, actor, request_id)
    return _request_output(request, engine, kept)


@app.post(REPAIR_REQUESTS + "/{request_id}/advance", response_model=AgentRequestOutput)
def advance_a_repair_request(request_id: uuid.UUID, problem: RepairAdvanceIn, actor: Actor, request: Request, response: Response) -> AgentRequestOutput:
    """One step of a repair's request, as a project's (`advance_a_request`), on the description the page holds now: a stage not started
    is planned on it by the repair's planner, as a repair's plan, which the engineer approves and the page carries through the repair
    plan's own routes; a stage whose plan is open is read, and ends as its plan ended. No stage of a repair only reads today."""
    _orchestrator_on(request)
    engine, kept = _requesters_repair_request(request, actor, request_id)
    repair = dict(problem.repair)
    _read_repair(repair)
    return _advance_request(request, response, actor, engine, kept, None, REPAIR_REQUESTS + "/{request_id}/advance", {},
                            _plan_repair_stage(request, actor, engine, repair))


@app.post(REPAIR_REQUESTS + "/{request_id}/stages/{n}/change", response_model=AgentRequestOutput)
def change_a_repair_stage(request_id: uuid.UUID, n: int, problem: RepairStageChangeIn, actor: Actor, request: Request,
                          response: Response) -> AgentRequestOutput:
    """A repair's stage that waits for approval planned again with the engineer's change (`change_a_stage`), on the description the
    page holds now."""
    _orchestrator_on(request)
    engine, kept = _requesters_repair_request(request, actor, request_id)
    repair = dict(problem.repair)
    _read_repair(repair)
    return _change_stage(request, response, actor, engine, kept, n, problem.change, REPAIR_REQUESTS + "/{request_id}/stages/{n}/change",
                         _plan_repair_stage(request, actor, engine, repair))


# ----------------------------------------------------------------------------- a report of a project (ADR-0192)

REPORTS = PROJECTS + "/{project_id}/reports"
REPORT_KIND = "A report is written of a wing, a coupon or a plate project today."
# a coupon or a plate with no finished run of the model as it stands: what the page and the stage say (ADR-0192 amendment 2)
REPORT_NOT_RUN = "A report is written from a finished analysis of the model as it stands. Run the analysis, then ask for the report."
UNSOLVABLE_WING = "These values do not give a finite, solvable wing. Check the values and their units."


def _wing_check_of(request: Request, engine, row, wing: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """The project's latest finite element check of this same wing (its description as the check was started with, by digest) that
    ended done: its report as the check's own route answers it, and the run it was read from. (None, None) when there is none or its
    report cannot be read now: the report then rests on the hand calculation alone, and its limits say so. Never run again here."""
    jobs = getattr(request.app.state, "coupon_jobs", None)
    if jobs is None:
        return None, None
    try:
        rows = project_jobs(engine, row.id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    digest = wing_digest(wing)
    for found in rows:
        inputs = found.inputs or {}
        described = inputs.get("description")
        if inputs.get("kind") != WING or found.state != "done" or not isinstance(described, dict) or wing_digest(described) != digest:
            continue
        job = jobs.get(found.id)
        checked = None if job is None else _wing_check_output(jobs, job)
        if checked is not None and checked.report is not None:
            return checked.report, {"job": checked.job_id, "run": checked.run_id, "finished_at": checked.finished_at}
    return None, None


def _coupon_run_of(request: Request, engine, row, content: dict[str, Any]) -> tuple[dict[str, Any], str | None, dict[str, Any]] | None:
    """The project's latest run of its coupon or plate as it now stands (the values the page sends for it, by digest, as the run
    record keeps them) that ended done: the fact sheet the run wrote for its explanation, its result line, and the run it was read from.
    None when there is none, or its fact sheet cannot be read now. Never run again here."""
    jobs = getattr(request.app.state, "coupon_jobs", None)
    if jobs is None:
        return None
    try:
        asked = CouponJobRequest(values=planner.run_values(content, _every_test(request)), run_by="studio")
        digest = asked.recorded_inputs()["values"]["sha256"]
    except (ValidationError, ValueError, KeyError, TypeError):
        return None  # a setup the page could not send: no run can be of it
    try:
        rows = project_jobs(engine, row.id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    for found in rows:
        if found.state != "done" or ((found.inputs or {}).get("values") or {}).get("sha256") != digest:
            continue
        job = jobs.get(found.id)
        if job is None:
            continue
        try:
            sheet = _explanation_as_read(jobs, job, json.loads(jobs.output_file(job, "explanation").read_text(encoding="utf-8"))).get("facts")
        except (KeyError, OSError, ValueError, PermissionError, AttributeError) as exc:
            print(f"coupon job {job.id}: its fact sheet could not be read for a report: {exc}", flush=True)
            continue
        if not isinstance(sheet, dict):
            continue
        with jobs.lock:
            outcome = dict(job.outcome or {})
        run = {"job": str(job.id), "run": None if job.run_id is None else str(job.run_id),
               "finished_at": None if job.finished_at is None else job.finished_at.isoformat()}
        return sheet, outcome.get("result") or outcome.get("message"), run
    return None


def _report_record(request: Request, engine, row) -> report_agent.Record:
    """What a report of the project may say (`report.Record`): for a wing, its description as the project keeps it, the engine's hand
    calculation of it, worked here as `/v1/wings/analyze` works it, and its latest finite element check (`_wing_check_of`); for a
    coupon or a plate, its setup as the project keeps it and the fact sheet of its latest finished run of that setup (`_coupon_run_of`,
    ADR-0192 amendment 2). 422 for a project of another kind, a wing the engine refuses (in the engine's words), or a coupon or plate
    with no finished run of the model as it stands."""
    content = dict(row.content)
    if row.kind == "fea":
        found = _coupon_run_of(request, engine, row, content)
        if found is None:
            raise HTTPException(status_code=422, detail=REPORT_NOT_RUN)
        sheet, result, run = found
        try:
            return report_agent.coupon_record(planner.kind_of(content), setup_tools.read_setup(content), sheet, result=result,
                                              materials=planner.library(), title=row.name, run=run)
        except (KeyError, TypeError, ValueError) as exc:  # a fact sheet of an older run, short of what a report reads
            print(f"project {row.id}: its run's fact sheet does not make a report's record: {exc!r}", flush=True)
            raise HTTPException(status_code=422, detail=REPORT_NOT_RUN) from exc
    wing = content.get("wing")
    if row.kind != "wing" or not isinstance(wing, dict):
        raise HTTPException(status_code=422, detail=REPORT_KIND)
    try:
        stated, envelope = wing_from_dict(wing)
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            hand = wing_report(analyze_wing(stated, envelope), wing["units"], wing["envelope"]["speed_unit"])
        if not _finite(hand):
            raise FloatingPointError("Non-finite result")
    except (np.linalg.LinAlgError, FloatingPointError, OverflowError, ZeroDivisionError) as exc:
        raise HTTPException(status_code=422, detail=UNSOLVABLE_WING) from exc
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc) or exc.__class__.__name__) from exc
    check, check_run = _wing_check_of(request, engine, row, wing)
    return report_agent.wing_record(wing, hand, check, engine_version=version("anisotropy-engine"), check_run=check_run)


def _report_output(kept) -> ReportOutput:
    """A kept report as a page shows it: its sections as they were written (`report.shown`), never filled again."""
    sections = [ReportSection(key=s["key"], heading=s["heading"], verdict=s["verdict"], stated=s.get("stated", []), paragraphs=s["paragraphs"],
                              theory=[ReportTheory(**t) for t in s["theory"]], rows=[ReportRow(**r) for r in s["rows"]])
                for s in kept.sections]
    return ReportOutput(id=str(kept.id), project=str(kept.project_id), kind=kept.kind, title=kept.title, written_at=kept.created_at.isoformat(),
                        sections=sections, writer=kept.writer, model=kept.model, withheld=kept.withheld, reason=kept.reason,
                        agent_version=kept.agent_version, record_sha256=kept.record_sha256, runs=list(kept.record.get("runs") or []),
                        record=dict(kept.record))


def _report_summary(body: ReportOutput) -> dict[str, Any]:
    """A report as its run record keeps it: which report, the digest of its record, who wrote it and whether a model's words were set
    aside; its words and its record are the report's own row's."""
    return {"id": body.id, "kind": body.kind, "record_sha256": body.record_sha256, "writer": body.writer, "model": body.model,
            "withheld": body.withheld, "reason": body.reason, "agent_version": body.agent_version,
            "sections": [{"key": s.key, "theory": [t.id for t in s.theory], "rows": [r.id for r in s.rows], "paragraphs": len(s.paragraphs)}
                         for s in body.sections]}


def _report_llm(body: ReportOutput) -> tuple[str | None, str | None]:
    return (body.writer, body.model) if body.model else (None, None)


def _write_report(request: Request, actor: str, engine, row, calls: list[ModelCall], report_id: uuid.UUID, asked: str | None) -> ReportOutput:
    """A report of the project written and kept (the Report agent, `report.write`): the record from the project's runs, the model's
    words checked, the template's where they fail twice or no model answers. A report whose words show a number the record does not
    hold is never kept, whoever wrote it: the template's stands in its place, set aside with the numbers."""
    record = _report_record(request, engine, row)
    written = report_agent.write(_assistant(request, actor), record, calls, asked)
    stray = report_agent.numbers_shown(record, written.sections)
    if stray:
        written = report_agent.Written(report_agent.template_report(record), "template", None, withheld=True,
                                       reason=f"Its words wrote {', '.join(stray)}, which the record does not hold.")
    trace = _trace(request)
    try:
        kept = add_report(engine, id=report_id, project_id=row.id, kind=record.kind, user_email=_email(request), actor=actor,
                          title=record.title, record=record.listed(), record_sha256=record.digest,
                          sections=report_agent.shown(record, written.sections),
                          writer=written.writer, model=written.model, withheld=written.withheld, reason=written.reason,
                          agent_version=specialists.agent(report_agent.AGENT).version,
                          trace_id=None if trace is None or trace.trace_id == report_id else trace.trace_id,
                          parent_id=None if trace is None or trace.trace_id == report_id else trace.parent_id,
                          created_at=dt.datetime.now(dt.timezone.utc))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return _report_output(kept)


@app.post(REPORTS, response_model=ReportOutput)
def write_a_report(project_id: uuid.UUID, problem: ReportRequest, actor: Actor, request: Request, response: Response) -> ReportOutput:
    """A report of how the project's model was analysed (ADR-0192, `report.py`), written by the Report agent from the project's runs:
    for a wing, the hand calculation of the wing as kept and its latest finite element check. Code makes the record and fills every
    value, equation and the verdict; the model writes the words of the five sections and chooses, by id, the theory and the rows; the
    checks refuse a number the record does not hold, an equation, code, a program's name or a verdict in words of its own. One call to
    the model, one more with the reasons; the template's report, from the record alone, with no model or when both fail. What the
    engineer asks of the report (`ask`: its reader, its length, what it dwells on) is shown to the model as their words. Nothing in
    the project changes. Kept as a new report every time. Offered only where the deployment says so (404 otherwise). Recorded as a
    run, and each call to the model as a row of `model_calls`; a report asked on its own is its calls' trace."""
    _orchestrator_on(request)
    engine, row = _requesters_project(request, actor, project_id)
    calls: list[ModelCall] = []
    report_id = uuid.uuid4()
    if _trace(request) is None:
        request.state.trace = Trace(report_id, report_id)
    return _deliver(request, response, actor, ReportReceipt(project=str(row.id), report=str(report_id), ask=problem.ask),
                    lambda: _write_report(request, actor, engine, row, calls, report_id, problem.ask), llm_of=_report_llm, calls=calls,
                    endpoint=REPORTS, recorded=_report_summary)


@app.get(REPORTS, response_model=list[ReportSummary])
def list_project_reports(project_id: uuid.UUID, actor: Actor, request: Request) -> list[ReportSummary]:
    """A project's reports, the newest first (ADR-0192)."""
    _orchestrator_on(request)
    engine, row = _requesters_project(request, actor, project_id)
    try:
        rows = list_reports(engine, row.id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return [ReportSummary(id=str(r.id), title=r.title, written_at=r.created_at.isoformat(), writer=r.writer, withheld=r.withheld) for r in rows]


@app.get(REPORTS + "/{report_id}", response_model=ReportOutput)
def read_a_report(project_id: uuid.UUID, report_id: uuid.UUID, actor: Actor, request: Request) -> ReportOutput:
    """A report of the project as it was written (ADR-0192): its sections as kept, never worked again."""
    _orchestrator_on(request)
    engine, row = _requesters_project(request, actor, project_id)
    try:
        kept = fetch_report(engine, row.id, report_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if kept is None:
        raise HTTPException(status_code=404, detail=f"No report {report_id} of yours")
    return _report_output(kept)


NO_TYPESETTER = "This server cannot typeset the report's PDF right now. Print the report from its page instead."
NOT_TYPESET = "The report's PDF could not be typeset. Try again, or print the report from its page."


@app.get(REPORTS + "/{report_id}/pdf")
def a_reports_pdf(project_id: uuid.UUID, report_id: uuid.UUID, actor: Actor, request: Request) -> Response:
    """A report of the project typeset as an engineering report (ADR-0192 amendment 5): the report as it was kept, laid out by
    `report_document` and typeset by Tectonic on this machine, once for each report. 503 when this machine has no typesetter."""
    _orchestrator_on(request)
    engine, row = _requesters_project(request, actor, project_id)
    try:
        kept = fetch_report(engine, row.id, report_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if kept is None:
        raise HTTPException(status_code=404, detail=f"No report {report_id} of yours")
    try:
        made = report_document.pdf(_report_output(kept).model_dump())
    except report_document.NotTypeset as exc:
        print(f"report {report_id}: its PDF was not typeset: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=NO_TYPESETTER if "no typesetter" in str(exc) else NOT_TYPESET) from exc
    name = re.sub(r"[^A-Za-z0-9]+", "-", kept.title).strip("-")[:80] or "report"
    return Response(content=made, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}.pdf"', "Cache-Control": "private, max-age=3600"})


# ----------------------------------------------------------------------------- a bonded joint's plans (ADR-0184 amendment 2)

JOINT_PLANS = "/v1/workspace/joint-plans"


def _joint_answers(request: Request, engine, actor: str, ask: str, kind: str = "joint") -> list[tuple[str, str]]:
    """The questions asked back of this sentence, each with what the engineer sent after it (ADR-0184 amendment 48). None where they cannot be read:
    nothing is then taken for an answer, and what is in doubt is asked again."""
    try:
        return questions_answered(engine, kind, _email(request), actor, dt.datetime.now(dt.timezone.utc) - ANSWER_WITHIN, ask)
    except SQLAlchemyError:
        return []


def _requesters_joint_plan(request: Request, actor: str, plan_id: uuid.UUID):
    """A joint's plan when it is the requester's (`owns_plan`); 404 otherwise, in the same words for another's as for none."""
    engine = _records_engine(request)
    try:
        plan = fetch_joint_plan(engine, plan_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if plan is None or not owns_plan(plan, actor, _email(request)):
        raise HTTPException(status_code=404, detail=f"No plan {plan_id} of yours")
    return engine, plan


@app.post(JOINT_PLANS, response_model=PlanOutput)
def plan_a_joint(problem: JointPlanRequest, actor: Actor, request: Request, response: Response) -> PlanOutput:
    """An engineer's sentence on a bonded joint read into a plan of typed tool steps (ADR-0184 amendment 2): the joint described in
    values, then answers (`joint_planner.py`). A joint is not a kept project, so its table comes with the sentence as the page holds it;
    the engine reads it first and refuses it in its words (422). Then as a repair's plan: one call to the model, one more with the
    reasons, then `proposed`, `question` or `refused`; `unavailable` with no model; `capped` past the day's planned requests, every kind
    counted together. The plan's `base` is the table's digest. Nothing changes here. Recorded as a run, and each call to the model as a
    row of `model_calls`."""
    engine = _records_engine(request)
    joint = dict(problem.joint)
    calls: list[ModelCall] = []

    def compute() -> PlanOutput:
        _read_joint(joint)
        return _plan_and_keep(request, actor, engine, problem.ask, kind="joint", project_id=None, base=joint_planner.joint_digest(joint),
                              make=lambda assistant: joint_planner.make_joint_plan(assistant, problem.ask, joint, calls, _joint_answers(request, engine, actor, problem.ask)), calls=calls,
                              specialist=joint_planner.SPECIALIST)

    return _deliver(request, response, actor, problem, compute, llm_of=_plan_llm, calls=calls, endpoint=JOINT_PLANS)


@app.get(JOINT_PLANS + "/{plan_id}", response_model=PlanOutput)
def read_joint_plan(plan_id: uuid.UUID, actor: Actor, request: Request) -> PlanOutput:
    """A joint's plan as it stands: its steps with their states and notes as they ran and as the page reported them."""
    engine, plan = _requesters_joint_plan(request, actor, plan_id)
    return _plan_output(request, engine, plan)


@app.post(JOINT_PLANS + "/{plan_id}/approve", response_model=JointApproveOutput)
def approve_a_joint_plan(plan_id: uuid.UUID, approval: JointApproveRequest, actor: Actor, request: Request, response: Response) -> JointApproveOutput:
    """A joint's plan approved, once, with the table the page holds now: 409 when the plan is not `proposed`, or when that table's digest,
    or the `base` sent, is not the plan's. The server then makes the plan's description with the engine on that table and works the joint
    it leaves by hand; the page takes that joint as its own and answers each answer step from it. A description the engine no longer
    takes stops the plan there with its reason. The answer is the plan, the joint and its answer (`joint_report`)."""
    engine, plan = _requesters_joint_plan(request, actor, plan_id)
    if plan.state != "proposed":
        raise HTTPException(status_code=409, detail="This plan was approved already, or it is not a plan to approve. Ask again for a new one.")
    _stage_names_plan(engine, None, plan)
    if approval.base != plan.base or joint_planner.joint_digest(approval.joint) != plan.base:
        raise HTTPException(status_code=409, detail=STALE_JOINT)
    steps = [dict(step) for step in plan.steps]

    def compute() -> JointApproveOutput:
        try:
            approve_joint_plan(engine, plan.id, base=plan.base, steps=steps, now=dt.datetime.now(dt.timezone.utc))
        except PlanTaken as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        joint = dict(approval.joint)
        described = planner.step_of(steps, "describe")
        try:
            left = joint_planner.described(joint, steps)
            report = joint_report(joint_from_dict(left)) if left or any(step["tool"] != "derive" for step in steps) else None  # formulas alone need no joint in values
            if report is not None and not _finite(report):
                raise FloatingPointError(UNSOLVABLE_JOINT)
            joint = left
            planner.settle(steps, ("describe", "design", "improve", "derive"), "done")  # the last three were worked with the plan
        except (ValueError, TypeError, KeyError, ArithmeticError, np.linalg.LinAlgError) as exc:  # the engine took it when the plan was made
            unsolvable = isinstance(exc, (ArithmeticError, np.linalg.LinAlgError))
            planner.stop_at(steps, described["n"] if described else 1, UNSOLVABLE_JOINT if unsolvable else str(exc) or exc.__class__.__name__)
            report = joint_report(joint_from_dict(joint)) if joint else None
        try:
            kept = update_plan(engine, plan.id, steps=steps, state=planner.plan_state(steps), updated_at=dt.datetime.now(dt.timezone.utc))
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        if report is None and any(step["state"] == "failed" for step in steps):  # none was stated before it, so there is no joint to go back to
            raise HTTPException(status_code=422, detail=next((step["note"] for step in steps if step.get("note")), UNSOLVABLE_JOINT))
        return JointApproveOutput(plan=_plan_output(request, engine, kept), joint=joint, report=report)

    return _deliver(request, response, actor, approval, compute, endpoint=JOINT_PLANS + "/{plan_id}/approve", recorded=_joint_approval_summary)


def _joint_approval_summary(body: BaseModel) -> dict[str, Any]:
    """A joint approval's record: the plan as it then stands, the joint's table, and each adhesive's headline, never its stations."""
    kept = body.model_dump(mode="json", exclude={"run_id", "report"})
    kept["adhesives"] = _joint_headline(body.report) if body.report is not None else []
    return kept


@app.post(JOINT_PLANS + "/{plan_id}/steps/{n}", response_model=PlanOutput)
def report_joint_plan_step(plan_id: uuid.UUID, n: int, report: StepReport, actor: Actor, request: Request) -> PlanOutput:
    """A step the page carries on a joint's plan reported as it goes: its answers. As a repair's plan: a failed step stops the plan, and
    409 for a plan not yet approved, a step of the server's or a step that ended otherwise."""
    engine, plan = _requesters_joint_plan(request, actor, plan_id)
    if plan.state not in ("approved", "running", "done", "stopped"):
        raise HTTPException(status_code=409, detail="This plan is not approved, so it has no step to report.")

    def edit(steps: list[dict[str, Any]], _job: str | None) -> str:
        return planner.report_step(steps, n, report.state, report.note, _reported_by(plan.kind))

    try:
        edited = edit_plan(engine, plan.id, edit, dt.datetime.now(dt.timezone.utc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except planner.StepRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if edited is None:
        raise HTTPException(status_code=404, detail=f"No plan {plan_id} of yours")
    return _plan_output(request, engine, edited)


# ----------------------------------------------------------------------------- a bolted joint's plans (ADR-0236)

BOLTED_PLANS = "/v1/workspace/bolted-plans"
UNREADABLE_BOLTED = "The bolted joint this conversation holds cannot be read. Start a new conversation."


@app.post(BOLTED_PLANS, response_model=PlanOutput)
def plan_a_bolted_joint(problem: BoltedPlanRequest, actor: Actor, request: Request, response: Response) -> PlanOutput:
    """An engineer's sentence on a bolted joint or patch read into a plan of typed tool steps (`bolted_planner.py`), kept and answered as a
    bonded joint's plan is. The table comes with the sentence as the conversation holds it: empty, still lacking values, or whole."""
    engine = _records_engine(request)
    table = dict(problem.bolted)
    calls: list[ModelCall] = []

    def compute() -> PlanOutput:
        try:
            bolted_planner.bolted_view(problem.ask, table)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise HTTPException(status_code=422, detail=UNREADABLE_BOLTED) from exc
        return _plan_and_keep(request, actor, engine, problem.ask, kind="bolted", project_id=None, base=bolted_planner.bolted_digest(table),
                              make=lambda assistant: bolted_planner.make_bolted_plan(assistant, problem.ask, table, calls, _joint_answers(request, engine, actor, problem.ask, "bolted")), calls=calls,
                              specialist=bolted_planner.SPECIALIST)

    return _deliver(request, response, actor, problem, compute, llm_of=_plan_llm, calls=calls, endpoint=BOLTED_PLANS)


@app.post(BOLTED_PLANS + "/{plan_id}/approve", response_model=BoltedApproveOutput)
def approve_a_bolted_plan(plan_id: uuid.UUID, approval: BoltedApproveRequest, actor: Actor, request: Request, response: Response) -> BoltedApproveOutput:
    """A bolted joint's plan approved, once, with the table the page holds now: 409 as a bonded joint's. The server makes the description with
    the engine, works the joint it leaves and every comparison, and answers with them, or with what is still missing and the question for it."""
    engine = _records_engine(request)
    try:
        plan = fetch_bolted_plan(engine, plan_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if plan is None or not owns_plan(plan, actor, _email(request)):
        raise HTTPException(status_code=404, detail=f"No plan {plan_id} of yours")
    if plan.state != "proposed":
        raise HTTPException(status_code=409, detail="This plan was approved already, or it is not a plan to approve. Ask again for a new one.")
    if approval.base != plan.base or bolted_planner.bolted_digest(approval.bolted) != plan.base:
        raise HTTPException(status_code=409, detail=STALE_JOINT)
    steps = [dict(step) for step in plan.steps]

    def compute() -> BoltedApproveOutput:
        try:
            approve_bolted_plan(engine, plan.id, base=plan.base, steps=steps, now=dt.datetime.now(dt.timezone.utc))
        except PlanTaken as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        found, refused = None, None
        try:
            found = bolted_planner.worked(dict(approval.bolted), steps)
            if not _finite(found):
                raise FloatingPointError(UNSOLVABLE_JOINT)
            planner.settle(steps, bolted_planner.BOLTED_TOOLS, "done")
        except (ValueError, TypeError, KeyError, ArithmeticError, np.linalg.LinAlgError) as exc:  # the engine took it when the plan was made
            refused = UNSOLVABLE_JOINT if isinstance(exc, (ArithmeticError, np.linalg.LinAlgError)) else str(exc) or exc.__class__.__name__
            planner.stop_at(steps, 1, refused)
        try:
            kept = update_plan(engine, plan.id, steps=steps, state=planner.plan_state(steps), updated_at=dt.datetime.now(dt.timezone.utc))
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        if refused is not None:
            raise HTTPException(status_code=422, detail=refused)
        return BoltedApproveOutput(plan=_plan_output(request, engine, kept), bolted=found["table"], report=found["report"], missing=found["missing"], question=found["question"],
                                   compared=found["compared"], engine_version=version("anisotropy-engine"))

    return _deliver(request, response, actor, approval, compute, endpoint=BOLTED_PLANS + "/{plan_id}/approve", recorded=_bolted_approval_summary)


def _bolted_approval_summary(body: BaseModel) -> dict[str, Any]:
    """A bolted joint's approval as its record keeps it: the plan, the table, what fails first and at what load, never every row."""
    kept = body.model_dump(mode="json", exclude={"run_id", "report", "compared"})
    kept["failure"] = (body.report or {}).get("failure")
    return kept


# ----------------------------------------------------------------------------- a flush scarf's plans (ADR-0243 amendment 2)

SCARF_PLANS = "/v1/workspace/scarf-plans"
UNREADABLE_SCARF = "The scarf this conversation holds cannot be read. Start a new conversation."
UNSOLVABLE_SCARF = "These values do not give a finite, solvable scarf. Check the values and their units."


@app.post(SCARF_PLANS, response_model=PlanOutput)
def plan_a_scarf(problem: ScarfPlanRequest, actor: Actor, request: Request, response: Response) -> PlanOutput:
    """An engineer's sentence on a flush scarf repair or a scarf joint read into a plan of typed tool steps (`scarf_planner.py`), kept and answered as a
    bolted joint's plan is. The table comes with the sentence as the conversation holds it: empty, still lacking values, or whole."""
    engine = _records_engine(request)
    table = dict(problem.scarf)
    calls: list[ModelCall] = []

    def compute() -> PlanOutput:
        try:
            scarf_planner.scarf_view(problem.ask, table)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise HTTPException(status_code=422, detail=UNREADABLE_SCARF) from exc
        said = _plan_and_keep(request, actor, engine, problem.ask, kind="scarf", project_id=None, base=scarf_planner.scarf_digest(table),
                              make=lambda assistant: scarf_planner.make_scarf_plan(assistant, problem.ask, table, calls), calls=calls,
                              specialist=scarf_planner.SPECIALIST)
        if said.state == "proposed":
            return said
        # not worked, asked back or past the day's limit: a factor of safety it states is on the page's record all the same, as one that is not counted
        return said.model_copy(update={"unread": [*said.unread, *(UnreadPart.model_validate(part) for part in scarf_planner.factors_of(problem.ask))]})

    return _deliver(request, response, actor, problem, compute, llm_of=_plan_llm, calls=calls, endpoint=SCARF_PLANS)


@app.post(SCARF_PLANS + "/{plan_id}/approve", response_model=ScarfApproveOutput)
def approve_a_scarf_plan(plan_id: uuid.UUID, approval: ScarfApproveRequest, actor: Actor, request: Request, response: Response) -> ScarfApproveOutput:
    """A flush scarf's plan approved, once, with the table the page holds now: 409 as a bolted joint's. The server makes the description with
    the engine, works the scarf it leaves and every comparison, and answers with them, or with what is still missing and the question for it.
    A new statement is not approved without the engineer's yes: the answer is then its values to say yes to, and no result (amendment 8)."""
    engine = _records_engine(request)
    try:
        plan = fetch_scarf_plan(engine, plan_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if plan is None or not owns_plan(plan, actor, _email(request)):
        raise HTTPException(status_code=404, detail=f"No plan {plan_id} of yours")
    if plan.state != "proposed":
        raise HTTPException(status_code=409, detail="This plan was approved already, or it is not a plan to approve. Ask again for a new one.")
    if approval.base != plan.base or scarf_planner.scarf_digest(approval.scarf) != plan.base:
        raise HTTPException(status_code=409, detail=STALE_SCARF)
    steps = [dict(step) for step in plan.steps]

    def compute() -> ScarfApproveOutput:
        if not approval.confirmed and (waiting := _scarf_to_confirm(dict(approval.scarf), steps)):
            table, shown = waiting
            return ScarfApproveOutput(plan=_plan_output(request, engine, plan), scarf=table, report=None, missing=[], question=None, compared={}, confirm=shown,
                                      engine_version=version("anisotropy-engine"))
        try:
            approve_scarf_plan(engine, plan.id, base=plan.base, steps=steps, now=dt.datetime.now(dt.timezone.utc))
        except PlanTaken as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        found, refused = None, None
        try:
            found = scarf_planner.worked(dict(approval.scarf), steps)
            if not _finite(found):
                raise FloatingPointError(UNSOLVABLE_SCARF)
            planner.settle(steps, scarf_planner.SCARF_TOOLS, "done")
        except (ValueError, TypeError, KeyError, ArithmeticError, np.linalg.LinAlgError) as exc:  # the engine took it when the plan was made
            refused = UNSOLVABLE_SCARF if isinstance(exc, (ArithmeticError, np.linalg.LinAlgError)) else str(exc) or exc.__class__.__name__
            planner.stop_at(steps, 1, refused)
        try:
            kept = update_plan(engine, plan.id, steps=steps, state=planner.plan_state(steps), updated_at=dt.datetime.now(dt.timezone.utc))
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        if refused is not None:
            raise HTTPException(status_code=422, detail=refused)
        return ScarfApproveOutput(plan=_plan_output(request, engine, kept), scarf=found["table"], report=found["report"], missing=found["missing"], question=found["question"],
                                   compared=found["compared"], engine_version=version("anisotropy-engine"))

    return _deliver(request, response, actor, approval, compute, endpoint=SCARF_PLANS + "/{plan_id}/approve", recorded=_scarf_approval_summary)


def _scarf_to_confirm(held: dict[str, Any], steps: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """What a new statement's plan would work, for the engineer's yes, with the plan left as it is (ADR-0243 amendment 8). None where nothing waits for
    one: a change, a value still missing, or a scarf the engine refuses, which the approval itself says."""
    if not scarf_confirm.to_confirm(held, steps):
        return None
    try:
        found = scarf_planner.worked(held, steps)
        if found["missing"] or not _finite(found):
            return None
    except (ValueError, TypeError, KeyError, ArithmeticError, np.linalg.LinAlgError):
        return None
    return found["table"], scarf_confirm.shown_first(found)


def _scarf_approval_summary(body: BaseModel) -> dict[str, Any]:
    """A flush scarf's approval as its record keeps it: the plan, the table, what fails first and at what load, never every row."""
    kept = body.model_dump(mode="json", exclude={"run_id", "report", "compared"})
    kept["strength"] = (body.report or {}).get("strength")
    return kept


# ----------------------------------------------------------------------------- a joint's requests (ADR-0191 amendment 11)

JOINT_REQUESTS = "/v1/workspace/joint-requests"


def _read_joint(joint: dict[str, Any]) -> None:
    """The table read by the engine, which refuses it in its words (422); an empty one is a joint not stated yet (ADR-0184 amendment 31)."""
    if not joint:
        return
    try:
        joint_from_dict(joint)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc) or exc.__class__.__name__) from exc


def _plan_joint_stage(request: Request, actor: str, engine, joint: dict[str, Any]) -> Callable[[str, list[ModelCall]], PlanOutput]:
    """A stage's sentence planned on the table the page holds, as the joint's own plan route plans one."""
    def plan(sentence: str, calls: list[ModelCall]) -> PlanOutput:
        _read_joint(joint)
        return _plan_and_keep(request, actor, engine, sentence, kind="joint", project_id=None, base=joint_planner.joint_digest(joint),
                              make=lambda assistant: joint_planner.make_joint_plan(assistant, sentence, joint, calls, _joint_answers(request, engine, actor, sentence)), calls=calls,
                              specialist=joint_planner.SPECIALIST)

    return plan


@app.post(JOINT_REQUESTS, response_model=AgentRequestOutput)
def work_a_joint_request(problem: JointPlanRequest, actor: Actor, request: Request, response: Response) -> AgentRequestOutput:
    """An engineer's sentence on a bonded joint listed as stages (ADR-0191 amendment 11), as a repair's request is: a joint is no kept
    project, so its table comes with the sentence and with every later call; the engine reads it first and refuses it in its words
    (422). The request is the asker's. Nothing is planned, changed or run here."""
    joint = dict(problem.joint)
    return _list_a_request(request, response, actor, "joint", problem.ask, problem, lambda: _read_joint(joint), JOINT_REQUESTS)


@app.get(JOINT_REQUESTS + "/{request_id}", response_model=AgentRequestOutput)
def read_joint_request(request_id: uuid.UUID, actor: Actor, request: Request) -> AgentRequestOutput:
    """A joint's request as it stands: its stages, each with its plan as the joint's plan route answers it now."""
    _orchestrator_on(request)
    engine, kept = _requesters_repair_request(request, actor, request_id, "joint")
    return _request_output(request, engine, kept)


@app.post(JOINT_REQUESTS + "/{request_id}/advance", response_model=AgentRequestOutput)
def advance_a_joint_request(request_id: uuid.UUID, problem: JointAdvanceIn, actor: Actor, request: Request, response: Response) -> AgentRequestOutput:
    """One step of a joint's request, as a repair's (`advance_a_repair_request`), on the table the page holds now: a stage not started
    is planned on it by the joint's planner, as a joint's plan, approved and carried through the joint plan's own routes; a stage whose
    plan is open is read, and ends as its plan ended. No stage of a joint only reads today."""
    _orchestrator_on(request)
    engine, kept = _requesters_repair_request(request, actor, request_id, "joint")
    joint = dict(problem.joint)
    _read_joint(joint)
    return _advance_request(request, response, actor, engine, kept, None, JOINT_REQUESTS + "/{request_id}/advance", {},
                            _plan_joint_stage(request, actor, engine, joint))


@app.post(JOINT_REQUESTS + "/{request_id}/stages/{n}/change", response_model=AgentRequestOutput)
def change_a_joint_stage(request_id: uuid.UUID, n: int, problem: JointStageChangeIn, actor: Actor, request: Request,
                         response: Response) -> AgentRequestOutput:
    """A joint's stage that waits for approval planned again with the engineer's change (`change_a_stage`), on the table the page
    holds now."""
    _orchestrator_on(request)
    engine, kept = _requesters_repair_request(request, actor, request_id, "joint")
    joint = dict(problem.joint)
    _read_joint(joint)
    return _change_stage(request, response, actor, engine, kept, n, problem.change, JOINT_REQUESTS + "/{request_id}/stages/{n}/change",
                         _plan_joint_stage(request, actor, engine, joint))



def _repair_tool_report(command: list[str] | None, data: dict, options: list[str], report_name: str, what: str, timeout_s: float) -> tuple[str, Any]:
    """One of the fea package's repair tools run on a repair's table in a process of its own (ADR-0051), and the report it leaves in
    the folder it is given: how it ended and what came of it. `("solved", report)` with the tool's report, its headline in it;
    `("refused", words)` in the tool's words; `("absent", None)` where the tool is not installed; `("slow", None)` when it outlasts
    its time; `("failed", status)`, the cause written to the log and to no reader (ADR-0091 amendment 2)."""
    if command is None:
        return "absent", None
    with tempfile.TemporaryDirectory(prefix="repair-solve-") as folder:
        stated, out = Path(folder) / "repair.json", Path(folder) / "model"
        stated.write_text(json.dumps(data), encoding="utf-8")
        try:
            done = run_tool([*command, str(stated), "--out", str(out), *options], cwd=FEA, timeout_s=timeout_s)
        except subprocess.TimeoutExpired:
            return "slow", None
        refusal = next((line.strip()[len("refused:"):].strip() for line in reversed(done.stdout.splitlines()) if line.strip().startswith("refused:")), "")
        if done.returncode == REPAIR_REFUSED and refusal:
            return "refused", refusal
        try:
            report = json.loads((out / report_name).read_text(encoding="utf-8")) if done.returncode == 0 else None
        except (OSError, ValueError):
            report = None
        if not isinstance(report, dict) or not isinstance(report.get("headline"), str) or not _finite(report):
            cause = next((line.strip() for line in reversed(done.stderr.splitlines()) if line.strip()), "")
            print(f"{what} stopped with status {done.returncode}: {cause}", flush=True)  # the tool's own words stay in the log
            return "failed", done.returncode
    return "solved", report


def _slice_solved(data: dict, cut_faces: str, timeout_s: float) -> tuple[str, Any]:
    """A repair's slice built, solved and read back by the fea package's `repair_model` (ADR-0132), as `_repair_tool_report` ends."""
    return _repair_tool_report(repair_model_command(), data, ["--cut-faces", cut_faces], REPAIR_REPORT, "the repair's solve", timeout_s)


@app.post(REPAIR_SOLVE, response_model=RepairSolveAnswer)
def solve_repair_endpoint(problem: RepairSolveRequest, actor: Actor, request: Request, response: Response) -> RepairSolveAnswer:
    """A repair's slice solved in CalculiX (ADR-0132) from the repair's page (ADR-0135): the engine reads the description first, so a
    repair the page could not work is refused in the same words, and one that lacks what a solve needs is refused with the list; then
    the fea package's `repair_model` builds the slice, solves it and reads it back in a process of its own, with ADR-0132's mesh and
    its checks. A solve the tool refuses (the forces do not add up, the panel is too short for the far field) is refused in its
    words; a solver that fails is said so without them. Recorded with its actor: the description and the solve's headline numbers."""
    data, repair, load = _repair_read(request, actor, problem)
    needs = solve_needs(repair, load)
    if needs:
        detail = "The solve of the slice needs: " + "; ".join(need["words"] for need in needs) + "."
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id))
    ended, report = _slice_solved(data, problem.cut_faces, REPAIR_SOLVE_TIMEOUT_S)
    if ended == "absent":
        raise HTTPException(status_code=503, detail="The solver is not installed here")
    if ended == "slow":
        run_id = _record(request, actor, problem, error="the solve of the slice took longer than the time allowed")
        raise HTTPException(status_code=504, detail="The solve of the slice took too long", headers=_run_header(run_id))
    if ended == "refused":
        run_id = _record(request, actor, problem, error=report)
        raise HTTPException(status_code=422, detail=report, headers=_run_header(run_id))
    if ended == "failed":
        run_id = _record(request, actor, problem, error=f"the solve stopped with status {report}")
        raise HTTPException(status_code=503, detail=SLICE_NOT_NOW, headers=_run_header(run_id))
    headline = report.pop("headline")
    run_id = _record(request, actor, problem, response={"headline": headline, "model": report.get("model"), "checks": report.get("checks"),
                                                        "peak_shear": report.get("bond", {}).get("peak_shear"), "peak_peel": report.get("bond", {}).get("peak_peel"),
                                                        "first": report.get("first")})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return RepairSolveAnswer(run_id=None if run_id is None else str(run_id), headline=headline, report=report)


REPAIR_SCALED = "slice-scaled.json"  # anisotropy_fea.slice_scale.REPORT, in the folder the tool is given
REPAIR_SCALE_TIMEOUT_S = 20.0  # it takes a tenth of a second
REPAIR_CHANGED = "The repair changed in more than its load, so its slice is solved again"


@app.post(REPAIR_SCALE, response_model=RepairSolveAnswer)
def scale_repair_endpoint(problem: RepairScaleRequest, actor: Actor, request: Request, response: Response) -> RepairSolveAnswer:
    """A solved slice's answer at another load (ADR-0132 amendment 5): a slice held flat goes with its load, so the fea package's
    `slice_scale` works every number of the solve's own report at the new load, in place of a solve. The engine reads both repairs; one
    that changed in more than its load, cut faces taken otherwise, a strip gripped at its ends and a pull turned into a push are refused
    in words, and the page then offers to solve again. Recorded with its actor: the repair, the load it was solved at and the headline."""
    data, _, load = _repair_read(request, actor, stated := RepairSolveRequest(repair=problem.repair, toml=problem.toml, cut_faces=problem.cut_faces))
    before, _, solved_at = _repair_read(request, actor, RepairSolveRequest(repair=problem.solved_for, cut_faces=problem.cut_faces))

    def refused(detail: str, status: int = 422) -> HTTPException:
        return HTTPException(status_code=status, detail=detail, headers=_run_header(_record(request, actor, stated, error=detail)))

    but_load = [{key: value for key, value in table.items() if key != "applied"} | {"applied": {k: v for k, v in table.get("applied", {}).items() if k != "load"}}
                for table in (data, before)]
    model = problem.report.get("model")
    if load is None or solved_at is None or but_load[0] != but_load[1] or not isinstance(model, dict) or model.get("cut_faces") != problem.cut_faces:
        raise refused(REPAIR_CHANGED)
    ended, report = _repair_tool_report(slice_scale_command(), {"report": problem.report, "load": data["applied"]["load"]}, [], REPAIR_SCALED,
                                        "the slice's scaling", REPAIR_SCALE_TIMEOUT_S)
    if ended == "refused":
        raise refused(report)
    if ended != "solved":
        raise refused("The slice could not be worked at this load right now. Solve it again.", 503)
    headline = report.pop("headline")
    run_id = _record(request, actor, stated, response={"headline": headline, "scaled_from": report.get("scaled_from")})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return RepairSolveAnswer(run_id=None if run_id is None else str(run_id), headline=headline, report=report)


JOINT_CHECK = "/v1/joints/check"
JOINT_CHECK_REPORT = "joint-check.json"  # anisotropy_fea.joint_check.REPORT, in the folder the check is given
JOINT_CHECK_TIMEOUT_S = 300.0  # a joint of a few steps is checked in under a minute; one of many steps on four meshes takes a few
JOINT_CHECK_NOT_NOW = "The joint could not be checked right now. Try again in a minute; if it keeps failing, contact us."


@app.post(JOINT_CHECK, response_model=JointCheckAnswer)
def check_joint_endpoint(problem: JointCheckRequest, actor: Actor, request: Request, response: Response) -> JointCheckAnswer:
    """A bonded joint's hand-worked answer checked by its solid model in CalculiX (ADR-0231 amendment 3) from the joint's page: the
    engine reads the table first, so a joint the page could not work is refused in the same words; then the fea package's
    `joint_check` solves the solid under the hand calculation's assumptions and holds it to the hand answer, solves it as stated on a
    series of meshes judged by the one settle rule, and sets the two answers side by side, in a process of its own. A joint the tool
    refuses (a shape the solid does not model, too many bricks) is refused in its words; a solver that fails is said so without them.
    Recorded with its actor: the table's size, what was stated for the solid and the check's headline numbers, not the stations."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.joint
        joint = joint_from_dict(data)
        if problem.adhesive > len(joint.adhesives):
            raise ValueError(f"The joint states {len(joint.adhesives)} adhesive(s); adhesive {problem.adhesive} is not one of them")
    except (ValueError, TypeError, KeyError, tomllib.TOMLDecodeError) as exc:
        detail = str(exc) or exc.__class__.__name__
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    options = ["--adhesive", str(problem.adhesive), "--width", repr(problem.width), "--poisson-load-in", repr(problem.poisson_load_in),
               "--poisson-load-out", repr(problem.poisson_load_out), "--poisson-adhesive", repr(problem.poisson_adhesive)]
    ended, report = _repair_tool_report(joint_check_command(), data, options, JOINT_CHECK_REPORT, "the joint's check", JOINT_CHECK_TIMEOUT_S)
    if ended == "absent":
        raise HTTPException(status_code=503, detail="The solver is not installed here")
    if ended == "slow":
        run_id = _record(request, actor, problem, error="the joint's check took longer than the time allowed")
        raise HTTPException(status_code=504, detail="The joint's check took too long", headers=_run_header(run_id))
    if ended == "refused":
        run_id = _record(request, actor, problem, error=report)
        raise HTTPException(status_code=422, detail=report, headers=_run_header(run_id))
    if ended == "failed":
        run_id = _record(request, actor, problem, error=f"the joint's check stopped with status {report}")
        raise HTTPException(status_code=503, detail=JOINT_CHECK_NOT_NOW, headers=_run_header(run_id))
    headline = report.pop("headline")
    held, solid, beside = report.get("hand_assumptions") or {}, report.get("solid") or {}, report.get("beside") or {}
    run_id = _record(request, actor, problem, response={
        "headline": headline, "steps": len(data["steps"]), "adhesive": report.get("adhesive"), "load": report.get("load"), "stated": report.get("stated"),
        "agrees": held.get("agrees"), "largest_shear_difference": held.get("largest_shear_difference"), "settled": solid.get("settled"),
        "meshes": [mesh.get("elements") for mesh in solid.get("meshes", [])], "largest_difference_inside": beside.get("largest_difference_inside")})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return JointCheckAnswer(run_id=None if run_id is None else str(run_id), headline=headline, report=report)


REPAIR_BOND = "/v1/repairs/bond"
REPAIR_BOND_TIMEOUT_S = 120.0  # the example's bond is followed in about 10 s; a cold start of the fea environment takes a few more
# ADR-0140 amendment 4: the run itself is given less than the request, so a bond that takes longer is read as far as it was followed
# (its `ended` says "time") and not lost to the timeout; and a slice of more elements than a solve takes is refused before it is meshed.
REPAIR_BOND_OPTIONS = ["--seconds", "75", "--most", "40000"]
REPAIR_BOND_REPORT = "repair-bond.json"  # anisotropy_fea.repair_bond.REPORT, in the folder the run is given
BOND_NOT_NOW = "The bond could not be followed right now. Try again in a minute; if it keeps failing, contact us."


@app.post(REPAIR_BOND, response_model=RepairBondAnswer)
def follow_repair_bond_endpoint(problem: RepairRequest, actor: Actor, request: Request, response: Response) -> RepairBondAnswer:
    """A repair's bond followed until it lets go (ADR-0140) from the repair's page: the engine reads the description first, so a repair
    the page could not work is refused in the same words, and one that lacks what the run needs (the adhesive's two strengths and two
    fracture energies, and what a solve needs) is refused with the list; then the fea package's `repair_bond` builds the slice with the
    bond as pairs, follows its path and reads it back in a process of its own. It needs no load: the load is what it finds. The run is
    given 75 s: a path not followed to its end by then is answered as far as it went, and a slice past 40,000 elements is refused. A run the
    tool refuses is refused in its words; one that fails is said so without them. Recorded with its actor: the description and the
    run's headline numbers, not its curves."""
    data, repair, load = _repair_read(request, actor, problem)
    needs = bond_needs(repair, load)
    if needs:
        detail = "To follow the bond until it lets go the repair needs: " + "; ".join(need["words"] for need in needs) + "."
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id))
    ended, report = _repair_tool_report(repair_bond_command(), data, REPAIR_BOND_OPTIONS, REPAIR_BOND_REPORT, "the repair's bond run", REPAIR_BOND_TIMEOUT_S)
    if ended == "absent":
        raise HTTPException(status_code=503, detail="The solver is not installed here")
    if ended == "slow":
        run_id = _record(request, actor, problem, error="following the bond took longer than the time allowed")
        raise HTTPException(status_code=504, detail="Following the bond took too long", headers=_run_header(run_id))
    if ended == "refused":
        run_id = _record(request, actor, problem, error=report)
        raise HTTPException(status_code=422, detail=report, headers=_run_header(run_id))
    if ended == "failed":
        run_id = _record(request, actor, problem, error=f"the bond's run stopped with status {report}")
        raise HTTPException(status_code=503, detail=BOND_NOT_NOW, headers=_run_header(run_id))
    headline = report.pop("headline")
    onset, fell = report.get("onset") or {}, report.get("let_go")
    run_id = _record(request, actor, problem, response={
        "headline": headline, "model": report.get("model"), "checks": report.get("checks"), "ended": report.get("ended"),
        "onset": {key: onset.get(key) for key in ("load", "r", "part")},
        "let_go": None if fell is None else {key: fell.get(key) for key in ("load", "softening_length", "parted_length")},
        "largest_load": (report.get("largest") or {}).get("load")})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return RepairBondAnswer(run_id=None if run_id is None else str(run_id), headline=headline, report=report)


# What the page shows of a ply run that did not end done, in its own words (ADR-0091 amendment 2): the cause goes to the log.
PLIES_STOPPED = "The run could not be finished. Start it again; if it keeps failing, contact us."
PLIES_UNREAD = "The run's result could not be read right now. Try again in a minute."
REPAIR_PLIES_REPORT = "repair_plies"  # the key the run's tool lists its report under (anisotropy_fea.repair_plies.OUTPUT_KEY)


def _repair_plies_job(request: Request, jobs: CouponJobs, job_id: uuid.UUID) -> Job:
    """A repair's ply run by its id when it is the requester's; 404 in the same words as for none, any other job included."""
    job = _known_job(request, jobs, job_id)
    if not is_repair_plies(job):
        raise HTTPException(status_code=404, detail="These results are no longer available. Run the analysis again from your project.")
    return job


def _plies_report(jobs: CouponJobs, job: Job) -> dict | None:
    """A done ply run's report as its tool wrote it (the disk or the store); None, logged, when it cannot be read."""
    try:
        return json.loads(jobs.output_file(job, REPAIR_PLIES_REPORT).read_text(encoding="utf-8"))
    except (KeyError, OSError, ValueError, PermissionError, AttributeError) as exc:
        print(f"repair ply run {job.id}: its report could not be read: {exc}", flush=True)
        return None


# Why a run cannot be the last of a study of the runs it names (ADR-0141 amendment 7), in the page's words.
SETTLES_NOT_RUNS = "Settling the load takes the run on this mesh and the run one step finer, both done, of the same repair as it stands."
# A run says `whole_slice` since ADR-0141 amendment 16. One made before that, whose fibres had begun to break, may read high, and no estimate joins it to a corrected one
SETTLES_BEFORE_WHOLE = ("A run on a coarser mesh was made before a break across the fibres was corrected, and its load may be too high, so the load is not settled "
                        "from it. Carry the repair again on its own mesh and one step finer, then settle it.")


def _broke_as_half(report: dict) -> bool:
    """Whether a stored ply run's load may read high: made before the whole slice was carried, with a break across the fibres or a woven ply's weft begun."""
    load, broken = report.get("load") or {}, (report.get("unsettled") or {}).get("break_set")
    rows = (report.get("at_held") or {}).get("plies") or []
    return "whole_slice" not in load and bool(load.get("middle_break") or load.get("patch_break") or broken or load.get("whole") or any(
        str(row.get("crack")).startswith(("fibre_", "weft_")) for row in rows))


def _settles(request: Request, jobs: CouponJobs, problem: RepairPliesRequest, data: dict) -> list[dict] | None:
    """The runs a study's last run joins (ADR-0141 amendment 7): the requester's own done runs of the same repair on its own mesh and
    one step finer, in that order, as their reports give them (units, model, load, ended); None when none are named. 422 otherwise."""
    if problem.settles is None:
        return None
    if problem.finer != 2:
        raise HTTPException(status_code=422, detail=SETTLES_NOT_RUNS)
    earlier = []
    for finer, job_id in enumerate(problem.settles):
        job = _repair_plies_job(request, jobs, uuid.UUID(job_id))
        with jobs.lock:
            state, inputs = job.state, dict(job.inputs or {})
        report = _plies_report(jobs, job) if state == "done" else None
        if report is None or int(inputs.get("finer") or 0) != finer or inputs.get("description") != data:
            raise HTTPException(status_code=422, detail=SETTLES_NOT_RUNS)
        if _broke_as_half(report):
            raise HTTPException(status_code=422, detail=SETTLES_BEFORE_WHOLE)
        earlier.append({key: report.get(key) for key in ("units", "model", "load", "ended")})
    return earlier


def _repair_plies_output(jobs: CouponJobs, job: Job) -> RepairPliesOutput:
    """The run as it stands, and once done its report, read here from the job's file (the disk or the store)."""
    with jobs.lock:
        state, outcome, progress = job.state, dict(job.outcome or {}), dict(job.progress() or {})
    message, report, headline = None, None, None
    if state == "queued":
        message = progress.get("message")
    elif state == "refused":
        message = outcome.get("message")  # the reason the repair cannot be carried, in the engine's or the model's words
    elif state == "stopped":
        print(f"repair ply run {job.id} stopped: {outcome.get('message')}", flush=True)
        message = PLIES_STOPPED
    elif state == "done":
        report = _plies_report(jobs, job)
        if report is None:
            message = PLIES_UNREAD
        else:
            headline = report.pop("headline", None)
    inputs = job.inputs or {}
    return RepairPliesOutput(job_id=str(job.id), state=state, repair=inputs.get("repair"), finer=int(inputs.get("finer") or 0),
                             settles=inputs.get("settles"),
                             started_at=job.started_at.isoformat(), finished_at=None if job.finished_at is None else job.finished_at.isoformat(),
                             stage=progress.get("stage"), stages_done=list(progress.get("done") or []), stages=list(progress.get("stages") or []),
                             message=message, run_id=None if job.run_id is None else str(job.run_id), headline=headline, report=report)


@app.post(REPAIR_PLIES_RUNS, status_code=202, response_model=RepairPliesOutput)
def start_repair_plies(problem: RepairPliesRequest, actor: Actor, request: Request, response: Response) -> RepairPliesOutput:
    """A repair carried until its plies and its bond cannot hold the load (ADR-0141), started from the repair's page as a job
    (amendment 1), since the run takes minutes: the engine reads the description first, so a repair the page could not work is
    refused in the same words and at once, and one that lacks what the run needs (the plies' four fracture energies, and what
    following the bond needs) is refused with the list; then the run goes on in the background, through the job queue on the hosted
    tier. Poll the Location until the state is neither queued nor running; once done the answer holds the run's report in the repair
    file's units. The run is given nine minutes and 40,000 elements: one that needs longer answers with the largest load it held by
    then. The same limits as a coupon run apply: one at a time here, and the hosted tier's per-user limits (409, 429). Its receipt is
    a run record at this address, written when it ends."""
    data, repair, load = _repair_read(request, actor, problem)
    needs = ply_needs(repair, load)
    if needs:
        detail = "To carry the repair until its plies and its bond cannot hold the load it needs: " + "; ".join(need["words"] for need in needs) + "."
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id))
    jobs = _coupon_jobs(request)
    earlier = _settles(request, jobs, problem, data)
    inputs = {"kind": REPAIR_PLIES, "repair": data.get("title"), "description": data, "finer": problem.finer}
    if earlier is not None:
        inputs |= {"settles": [str(uuid.UUID(job_id)) for job_id in problem.settles or []], "earlier": earlier}
    try:
        job = jobs.start_repair_plies(actor, inputs, user_email=getattr(request.state, "user_email", None))
    except JobBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except JobLimited as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except JobRefused as exc:
        print(f"repair ply run not started: {exc}", flush=True)
        raise HTTPException(status_code=503, detail="The run could not be started right now. Try again in a minute.") from exc
    response.headers["Location"] = f"{REPAIR_PLIES_RUNS}/{job.id}"
    if job.state == "queued":
        response.headers[ENQUEUE_HEADER] = str(job.id)
    return _repair_plies_output(jobs, job)


@app.get(REPAIR_PLIES_RUNS + "/{job_id}", response_model=RepairPliesOutput)
def repair_plies_run(job_id: uuid.UUID, request: Request) -> RepairPliesOutput:
    """A repair's ply run as it stands: its state and stage, and once done its report (ADR-0141 amendment 1)."""
    jobs = _coupon_jobs(request)
    return _repair_plies_output(jobs, _repair_plies_job(request, jobs, job_id))


REPAIR_CHANGES = "/v1/repairs/changes"
REPAIR_SUGGESTION = "/v1/repairs/suggestion"
REPAIR_SWEEPS = "/v1/repairs/sweeps"
REPAIR_SAFETY = "/v1/repairs/safety"
PICK_NOT_CHECKED = "The pick's slice could not be solved right now, so the pick is not checked by a solved slice."


def _repair_worked(request: Request, actor: str, problem: RepairRequest, work):
    """What the engine makes of a repair request's table (`work(data)`), every number finite; 422 in the engine's words otherwise."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.repair
        found = work(data)
        if not _finite(found):
            raise FloatingPointError("Non-finite result")
    except (ValueError, TypeError, KeyError, np.linalg.LinAlgError, FloatingPointError, OverflowError, ZeroDivisionError) as exc:
        detail = (str(exc) or exc.__class__.__name__) if not isinstance(exc, (FloatingPointError, OverflowError, ZeroDivisionError, np.linalg.LinAlgError)) \
            else UNSOLVABLE_REPAIR
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    return found


@app.post(REPAIR_CHANGES, response_model=RepairChangePreview)
def preview_repair_change_endpoint(problem: RepairChangeRequest, actor: Actor, request: Request, response: Response) -> RepairChangePreview:
    """A change previewed on a repair (ADR-0136): the engine makes it on a copy of the repair file (a quantity set, in the unit as
    written; steps added, removed or regrouped) and works the repair as it is and as changed by hand, in milliseconds. Nothing is
    kept: the engineer applies the change on the page, or not, and the chat and the MCP server only preview. A change the repair
    cannot take is refused in the engine's words. Recorded with its actor (ADR-0026): the change, its sentence and both summaries."""
    preview = _repair_worked(request, actor, problem, lambda data: preview_repair_change(data, problem.change))
    run_id = _record(request, actor, problem, response={key: preview[key] for key in ("change", "words", "before", "after")})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return RepairChangePreview(run_id=None if run_id is None else str(run_id), engine_version=version("anisotropy-engine"), **preview)


@app.post(REPAIR_SUGGESTION, response_model=RepairSuggestion)
def suggest_repair_change(problem: RepairRequest, actor: Actor, request: Request, response: Response) -> RepairSuggestion:
    """One change to try after a repair's result (ADR-0165 amendment 1): the engine's written rules offer longer steps, one more step,
    a longer overlap and a thicker bondline (never past 0.25 mm), each worked by hand on a copy, and one is picked: past its first limit,
    the change that carries the load with the smallest repair; elastic, the largest rise; or none with the reason. Milliseconds. Nothing
    is kept. Recorded with its actor: the state, the basis, the change's title and the first limit before and after, not the repair."""
    answer = _repair_worked(request, actor, problem, suggest_repair)
    picked = answer.get("suggestion") or {}
    run_id = _record(request, actor, problem, response={
        "state": answer["state"], "basis": answer.get("basis"), "reason": answer.get("reason"), "title": picked.get("title"),
        "limit_before": answer["before"].get("elastic_limit_load"), "limit_after": (picked.get("after") or {}).get("elastic_limit_load"),
        "tried": len(answer.get("tried", [])), "seconds": answer["seconds"]})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return RepairSuggestion(run_id=None if run_id is None else str(run_id), engine_version=version("anisotropy-engine"), **answer)


REPAIR_SEARCH = "/v1/repairs/search"
WING_SEARCH = "/v1/wings/search"


def _searched(kind: str, found: dict[str, Any], run_id: uuid.UUID | None) -> DesignSearch:
    """A search's answer with the Optimization agent's skills for its situations (ADR-0209)."""
    return DesignSearch(run_id=None if run_id is None else str(run_id), engine_version=version("anisotropy-engine"), kind=kind, **found,
                        skills=specialists.skills_for("optimization", found.get("situations") or []))


def _search_record(found: dict[str, Any], measure: str) -> dict[str, Any]:
    """What a search's run keeps: its state, counts and the best designs' titles and judged measure, not the designs."""
    return {"state": found["state"], "reason": found.get("reason"), "worked": found["worked"], "rounds": found["rounds"], "capped": found["capped"],
            "situations": found.get("situations"), "seconds": found.get("seconds"),
            "best": [{"titles": [c["title"] for c in row["changes"]], measure: row["judged"].get(measure)} for row in found["best"]]}


@app.post(REPAIR_SEARCH, response_model=DesignSearch)
def search_repair_endpoint(problem: RepairRequest, actor: Actor, request: Request, response: Response) -> DesignSearch:
    """A bounded search for a better repair (ADR-0209): the written rules of one suggestion applied round after round to the best repairs
    found, at most 40 worked by hand in at most 3 rounds, and the 3 best offered (with a load, those still elastic at it first, the
    smallest across first). Well under a second. Nothing is kept or applied. Recorded with its actor: the state, the counts and the best
    designs' changes and first limits, not the repairs."""
    found = _repair_worked(request, actor, problem, search_repair)
    run_id = _record(request, actor, problem, response=_search_record(found, "elastic_limit_load"))
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return _searched("repair", found, run_id)


@app.post(WING_SEARCH, response_model=DesignSearch)
def search_wing_endpoint(problem: WingRequest, actor: Actor, request: Request, response: Response) -> DesignSearch:
    """A bounded search for a better wing (ADR-0209): the written rules of one suggestion (pairs of plies on the governing part, over a
    stretch from the root) applied round after round to the best wings found, each round reading its own governing check, at most 40
    worked by the hand calculation in at most 3 rounds, and the 3 best offered (a failing wing: those that pass first, the lightest first;
    a passing wing: the most margin per unit of mass). Several seconds. Nothing is kept or applied. Recorded with its actor: the state,
    the counts and the best designs' changes and margins, not the wings."""
    try:
        data = tomllib.loads(problem.toml) if problem.toml is not None else problem.wing
        found = search_wing(data)
        if not _finite({key: found.get(key) for key in ("before", "best", "tried")}):
            raise FloatingPointError("Non-finite result")
    except (ValueError, TypeError, KeyError, np.linalg.LinAlgError, FloatingPointError, OverflowError, ZeroDivisionError) as exc:
        detail = (str(exc) or exc.__class__.__name__) if not isinstance(exc, (FloatingPointError, OverflowError, ZeroDivisionError, np.linalg.LinAlgError)) \
            else "These values do not give a finite, solvable wing. Check the values and their units."
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc
    run_id = _record(request, actor, problem, response=_search_record(found, "mass"))
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return _searched("wing", found, run_id)


@app.post(REPAIR_SAFETY, response_model=RepairSafetyAnswer)
def repair_safety_endpoint(problem: RepairSafetyRequest, actor: Actor, request: Request, response: Response) -> RepairSafetyAnswer:
    """What a factor of safety allows of the loads a repair reaches (ADR-0136 amendment 14): the engine's `safety_factor` divides each by the
    factor and, beside a load stated, says whether the factor is kept there and with what margin. The loads are results the page already
    holds, sent by name and given back by name; nothing is solved. A factor below 1 or above 20 is refused in the engine's words. Recorded
    with its actor, as every answer the page shows is."""
    try:
        factor = safety_factor(problem.factor)
        loads = {name: factored(load, problem.stated, factor) for name, load in problem.loads.items()}
        if not _finite(loads):
            raise ValueError("These loads do not give a finite answer.")
    except ValueError as exc:
        run_id = _record(request, actor, problem, error=str(exc))
        raise HTTPException(status_code=422, detail=str(exc), headers=_run_header(run_id)) from exc
    run_id = _record(request, actor, problem, response={"factor": factor, "stated": problem.stated, "loads": loads})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return RepairSafetyAnswer(run_id=None if run_id is None else str(run_id), engine_version=version("anisotropy-engine"), factor=factor,
                              stated=problem.stated, loads=loads)


@app.post(REPAIR_SWEEPS, response_model=RepairSweepAnswer)
def sweep_repair_endpoint(problem: RepairSweepRequest, actor: Actor, request: Request, response: Response) -> RepairSweepAnswer:
    """One quantity of a repair swept (ADR-0136): the engine works the repair by hand at every value, in milliseconds, and with a load
    named picks the smallest repair whose adhesive is still elastic at it. That pick is then solved as a slice here (ADR-0132, as
    `/v1/repairs/solve` does, a few seconds) unless `confirm` is false, and `check` says what the slice makes of it: the largest
    shear and peel, what reaches its limit first and at what load, and whether that load is at or above the load named. A repair
    that lacks what a solve needs, or a solve that cannot run, leaves the sweep's answer whole and says the pick is not checked.
    Nothing is kept or changed. Recorded with its actor: the sweep, its sentences, the pick's row and the check, not every row."""
    found = _repair_worked(request, actor, problem, lambda data: sweep_repair(data, problem.sweep))
    check = None
    if found["pick"] is not None and problem.confirm:
        repair, load = repair_from_dict(found["picked"])
        needs = solve_needs(repair, load)
        if needs:
            check = {"state": "needs", "holds": None, "needs": needs,
                     "words": ["The pick is not checked by a solved slice, which needs: " + "; ".join(need["words"] for need in needs) + "."]}
        else:
            ended, report = _slice_solved(found["picked"], problem.cut_faces, REPAIR_SOLVE_TIMEOUT_S)
            if ended == "solved":
                try:
                    check = pick_check(found["target"], report, found["sweep"].get("factor")) | {"headline": report["headline"]}
                except (KeyError, TypeError, ValueError):  # a report without what the check reads: the pick stays unchecked
                    check = {"state": "failed", "holds": None, "words": [PICK_NOT_CHECKED]}
            elif ended == "refused":
                check = {"state": "refused", "holds": None, "words": [f"The pick's slice was not solved: {report}", "The pick is not checked by a solved slice."]}
            else:
                check = {"state": "failed", "holds": None, "words": [PICK_NOT_CHECKED]}
    pick = None if found["pick"] is None else found["rows"][found["pick"]]
    run_id = _record(request, actor, problem, response={"sweep": found["sweep"], "words": found["words"], "rows": len(found["rows"]), "pick": pick,
                                                        "target": found["target"], "flat_from": found["flat_from"],
                                                        "check": None if check is None else {key: check.get(key) for key in ("state", "holds", "close", "first", "words")}})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return RepairSweepAnswer(run_id=None if run_id is None else str(run_id), engine_version=version("anisotropy-engine"), check=check, **found)


@app.post(REPAIR_SHAPE, response_model=RepairShapeAnswer)
def repair_shape_endpoint(problem: RepairRequest, actor: Actor, request: Request, response: Response) -> RepairShapeAnswer:
    """A repair's solids for a CAD program (ADR-0131), from the repair page's Download STEP (ADR-0135): the engine reads the description
    first, then the fea package's `repair_shape` builds every ply and the adhesive as a named solid in Gmsh's OpenCASCADE, in a process
    of its own, and writes the STEP file and the table of the solids. Recorded with its actor: the description and a summary, never
    the file."""
    data, _, _ = _repair_read(request, actor, problem)
    command = repair_shape_command()
    if command is None:
        raise HTTPException(status_code=503, detail="The shape builder is not installed here")
    with tempfile.TemporaryDirectory(prefix="repair-shape-") as folder:
        stated, step_path, parts_path = Path(folder) / "repair.json", Path(folder) / "repair.step", Path(folder) / "parts.json"
        stated.write_text(json.dumps(data), encoding="utf-8")
        done = _repair_tool(request, actor, problem, [*command, str(stated), "--step", str(step_path), "--parts", str(parts_path)], Path(folder),
                            "the shape", WING_SHAPE_TIMEOUT_S)
        reason = next((line.strip() for line in reversed(done.stderr.splitlines()) if line.strip()), "")
        if done.returncode == REPAIR_REFUSED and reason:
            run_id = _record(request, actor, problem, error=reason)
            raise HTTPException(status_code=422, detail=reason, headers=_run_header(run_id))
        if done.returncode != 0 or not step_path.exists() or not parts_path.exists():
            print(f"the repair's shape stopped with status {done.returncode}: {reason}", flush=True)  # the tool's own words stay in the log
            run_id = _record(request, actor, problem, error=f"the shape builder stopped with status {done.returncode}")
            raise HTTPException(status_code=503, detail="The shape could not be built", headers=_run_header(run_id))
        step = step_path.read_text(encoding="ascii", errors="replace")
        parts = json.loads(parts_path.read_text(encoding="utf-8"))
    run_id = _record(request, actor, problem, response={"title": parts.get("title"), "parts": len(parts.get("parts", [])), "volumes": parts.get("volumes"),
                                                        "step_bytes": len(step)})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return RepairShapeAnswer(run_id=None if run_id is None else str(run_id), step=step, parts=parts)



# ----------------------------------------------------------------------------- a repair's shape, as CAD reads and changes it (ADR-0151)

REPAIR_SHAPE_MAP = "/v1/repairs/shape-map"
REPAIR_SHAPE_CHANGES = "/v1/repairs/shape-changes"


def _repair_described(request: Request, actor: str, problem: RepairRequest) -> dict[str, Any]:
    """The description a request carries: its JSON object, or its TOML text read; 422 when the text is not TOML. The engine's reading is
    `repair_shape_tools.judged`'s: a repair it refuses is judged, not refused here."""
    try:
        return tomllib.loads(problem.toml) if problem.toml is not None else problem.repair
    except tomllib.TOMLDecodeError as exc:
        detail = f"The repair file is not TOML: {exc}"
        run_id = _record(request, actor, problem, error=detail)
        raise HTTPException(status_code=422, detail=detail, headers=_run_header(run_id)) from exc


@app.post(REPAIR_SHAPE_MAP)
def read_repair_shape(problem: RepairRequest, actor: Actor, request: Request, response: Response) -> dict[str, Any]:
    """A repair's shape as CAD reads it (ADR-0151), for a reader with no page: each size with its label, the words it is asked by, its
    unit and its value as written; the counts and the changes that change them; the features its kind may have; the plies; what the
    engine works the sizes out to; the zones; what the description cannot state; and what the engine says of the shape (`judged`). In
    milliseconds, so the page may ask on every change. Nothing is kept; the read is recorded with its actor (ADR-0026)."""
    data = _repair_described(request, actor, problem)
    answer = repair_shape_tools.repair_shape_map(data)
    run_id = _record(request, actor, problem, response={"kind": answer["kind"], "state": answer["judged"]["state"]})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return answer


@app.post(REPAIR_SHAPE_CHANGES, response_model=RepairShapeChangesOutput)
def preview_repair_shape_changes(problem: RepairShapeChangesRequest, actor: Actor, request: Request, response: Response) -> RepairShapeChangesOutput:
    """Typed shape changes previewed on a repair (ADR-0151): a size set, scaled or added to, steps added, removed or regrouped, a feature
    turned on or off, every one made on a copy or none with the reason, and the shape after judged by the engine's own reading. A change of
    one quantity and its numbers before and after stays `/v1/repairs/changes` (ADR-0136), whose engine changes these wrap. Nothing is kept:
    the engineer applies the description after on the page. Recorded with its actor: the changes, what the engine said and the lines."""
    data = _repair_described(request, actor, problem)
    changed = repair_shape_tools.change_repair_shape(data, [c.as_dict() for c in problem.changes])
    judgement = repair_shape_tools.judged(changed.repair)
    shape = repair_shape_tools.repair_shape_map(changed.repair, judgement)
    run_id = _record(request, actor, problem, response={"ok": changed.ok, "state": judgement.state, "done": changed.done})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return RepairShapeChangesOutput(ok=changed.ok, done=changed.done, refused=changed.refused, digest=planner_kinds.repair_digest(data),
                                    shape=shape, judged=judgement.as_dict(), repair=changed.repair)

# ----------------------------------------------------------------------------- a repair's plans (ADR-0144, build step 5)

REPAIR_PLANS = "/v1/workspace/repair-plans"
SOLVER_ABSENT = "The solver is not installed here"


def _requesters_repair_plan(request: Request, actor: str, plan_id: uuid.UUID):
    """A repair's plan when it is the requester's (`owns_plan`); 404 otherwise, in the same words for another's as for none."""
    engine = _records_engine(request)
    try:
        plan = fetch_repair_plan(engine, plan_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if plan is None or not owns_plan(plan, actor, _email(request)):
        raise HTTPException(status_code=404, detail=f"No plan {plan_id} of yours")
    return engine, plan


@app.post(REPAIR_PLANS, response_model=PlanOutput)
def plan_a_repair(problem: RepairPlanRequest, actor: Actor, request: Request, response: Response) -> PlanOutput:
    """An engineer's sentence on a repair read into a plan of typed tool steps (ADR-0144, build step 5): the repair's changes, a sweep and
    the use of its own pick, the solve of its slice, its bond followed until it lets go, and answers (`planner_kinds.py`). A repair is not
    a kept project, so the description comes with the sentence as the page holds it; the engine reads it first and refuses it in its
    words (422). Then as a project's plan: one call to the model, one more with the reasons, then `proposed`, `question` or `refused`;
    `unavailable` with no model; `capped` past the day's planned requests, every kind counted together. The plan's `base` is the
    description's digest. Nothing changes here. Recorded as a run, and each call to the model as a row of `model_calls`."""
    engine = _records_engine(request)
    repair = dict(problem.repair)
    calls: list[ModelCall] = []

    def compute() -> PlanOutput:
        _read_repair(repair)
        return _plan_and_keep(request, actor, engine, problem.ask, kind="repair", project_id=None, base=planner_kinds.repair_digest(repair),
                              make=lambda assistant: planner_kinds.make_repair_plan(assistant, problem.ask, repair, calls, problem.cases_done),
                              calls=calls, specialist=planner_kinds.REPAIR)

    return _deliver(request, response, actor, problem, compute, llm_of=_plan_llm, calls=calls, endpoint=REPAIR_PLANS)


@app.get(REPAIR_PLANS + "/{plan_id}", response_model=PlanOutput)
def read_repair_plan(plan_id: uuid.UUID, actor: Actor, request: Request) -> PlanOutput:
    """A repair's plan as it stands: its steps with their states and notes as they ran and as the page reported them."""
    engine, plan = _requesters_repair_plan(request, actor, plan_id)
    return _plan_output(request, engine, plan)


@app.post(REPAIR_PLANS + "/{plan_id}/approve", response_model=RepairApproveOutput)
def approve_a_repair_plan(plan_id: uuid.UUID, approval: RepairApproveRequest, actor: Actor, request: Request, response: Response) -> RepairApproveOutput:
    """A repair's plan approved, once, with the description the page holds now: 409 when the plan is not `proposed`, or when that
    description's digest, or the `base` sent, is not the plan's. The server then carries every step but the answers, in order, on the
    description: each change made by the engine, the sweep worked by hand at every value (never solved there), the sweep's own pick
    taken as the repair, the slice solved (after the pick, the pick held to the load the sweep named, as the sweep's own check) and the
    bond followed. A step that cannot be carried (the sweep picks nothing, the solve needs a value, the solver refuses) stops the plan
    there with the reason, and nothing after it runs. The plies' run, a job of minutes, is left planned: the page starts it on the
    repair the plan leaves and reports it as it starts and ends, as a part's solve (ADR-0144 amendment 8). The answer is the plan, the
    description it leaves, which the page takes as its repair, and each run's answer. 503 before anything is approved when a solve or a
    bond is planned and this server has no solver."""
    engine, plan = _requesters_repair_plan(request, actor, plan_id)
    if plan.state != "proposed":
        raise HTTPException(status_code=409, detail="This plan was approved already, or it is not a plan to approve. Ask again for a new one.")
    if approval.base != plan.base or planner_kinds.repair_digest(approval.repair) != plan.base:
        raise HTTPException(status_code=409, detail=STALE_REPAIR)
    _stage_names_plan(engine, None, plan)
    steps = [dict(step) for step in plan.steps]
    for tool, command in (("solve", repair_model_command), ("bond", repair_bond_command)):
        if planner.step_of(steps, tool) is not None and command() is None:
            raise HTTPException(status_code=503, detail=SOLVER_ABSENT)

    def compute() -> RepairApproveOutput:
        try:
            approve_repair_plan(engine, plan.id, base=plan.base, steps=steps, now=dt.datetime.now(dt.timezone.utc))
        except PlanTaken as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        repair, runs = _repair_runs(steps, dict(approval.repair))
        try:
            kept = update_plan(engine, plan.id, steps=steps, state=planner.plan_state(steps), updated_at=dt.datetime.now(dt.timezone.utc))
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        return RepairApproveOutput(plan=_plan_output(request, engine, kept), repair=repair, runs=runs)

    return _deliver(request, response, actor, approval, compute, endpoint=REPAIR_PLANS + "/{plan_id}/approve", recorded=_approval_summary)


# ----------------------------------------------------------------------------- the first draft from one sentence (ADR-0163)

DRAFTS = "/v1/workspace/drafts"


@app.post(DRAFTS, response_model=PlanOutput)
def draft_a_part(problem: PlanRequest, actor: Actor, request: Request, response: Response) -> PlanOutput:
    """A sentence that describes a part read into a first draft (ADR-0163), the planner's first step with CAD's tools: the template the part
    starts from, its typed shape changes, each made on a copy of the template's part by the template's own functions, and the spans of
    the sentence that are FEA's (`draft.py`). Then as a plan: one call to the model, one more with the reasons, then `proposed`, `question`
    or `refused`; `unavailable` with no model; `capped` past the day's planned requests, every kind counted together. A draft names no
    project and its `base` is the digest of the templates it was worked out on. Nothing is made or kept but the draft: the engineer applies
    the shape on the CAD page, and FEA plans the rest. Recorded as a run, and each call to the model as a row of `model_calls`."""
    engine = _records_engine(request)
    every = _every_test(request)
    offered = draft.starts(plates=_plates(request))
    calls: list[ModelCall] = []

    def compute() -> PlanOutput:
        return _plan_and_keep(request, actor, engine, problem.ask, kind="draft", project_id=None, base=draft.starts_digest(offered),
                              make=lambda assistant: draft.make_draft(assistant, problem.ask, offered, every, calls), calls=calls,
                              specialist=draft.SPECIALIST)

    return _deliver(request, response, actor, problem, compute, llm_of=_plan_llm, calls=calls, endpoint=DRAFTS)


# ----------------------------------------------------------------------------- a stated problem read, confirmed and set up (ADR-0233)

READINGS = "/v1/workspace/readings"


def _reading_output(row, requests_left: int | None = None) -> ReadingOutput:
    change = row.steps[0]["change"] if row.steps else None
    return ReadingOutput(id=str(row.id), state=row.state, statement=row.ask, reason=row.reason, writer=row.writer, model=row.model,
                         card=None if change is None else reading_setup.card(change["reading"], change.get("choices")), requests_left=requests_left)


def _own_reading(request: Request, actor: str, reading_id: uuid.UUID):
    engine = _records_engine(request)
    try:
        row = fetch_reading(engine, reading_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if row is None or not owns_plan(row, actor, _email(request)):
        raise HTTPException(status_code=404, detail=f"No reading {reading_id} of yours")
    return engine, row


@app.post(READINGS, response_model=ReadingOutput)
def read_a_statement(problem: ReadingRequest, actor: Actor, request: Request, response: Response) -> ReadingOutput:
    """A stated plate problem read into fields (ADR-0232), each with the words it was read from, for the engineer to confirm before
    anything is set up: one call to the model, one more when code refuses what it gave. `refused` when it is about no plate or laminate;
    `unavailable` with no model; `capped` past the day's planned requests, every kind counted together. Kept as a draft of one step."""
    engine = _records_engine(request)
    calls: list[ModelCall] = []
    words = statement_reader.with_added(problem.statement, problem.added)

    def compute() -> ReadingOutput:
        row, left = _make_and_keep(request, actor, engine, words, kind="draft", project_id=None, base=statement_reader.digest(),
                                   make=lambda assistant: statement_reader.make_reading(assistant, words, calls), calls=calls,
                                   specialist=statement_reader.WORDS)
        return _reading_output(row, left)

    return _deliver(request, response, actor, problem, compute, llm_of=lambda body: (body.writer, body.model) if body.model else (None, None),
                    calls=calls, endpoint=READINGS)


@app.post(READINGS + "/{reading_id}/choices", response_model=ReadingOutput)
def choose_in_a_reading(reading_id: uuid.UUID, picked: ReadingChoices, actor: Actor, request: Request) -> ReadingOutput:
    """The engineer's picks among a reading's own choices, taken by code: no model is asked. 409 once it is confirmed."""
    engine, row = _own_reading(request, actor, reading_id)
    if row.state != "proposed":
        raise HTTPException(status_code=409, detail="This reading was confirmed already.")
    change = dict(row.steps[0]["change"])
    choices = {**change.get("choices", {}), **picked.choices}
    reading, _ = statement_reader.judge(change["raw"], row.ask, choices, last=True)
    try:
        kept = update_plan(engine, row.id, steps=[{**row.steps[0], "change": {**change, "reading": reading, "choices": choices}}],
                           updated_at=dt.datetime.now(dt.timezone.utc))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return _reading_output(kept)


@app.post(READINGS + "/{reading_id}/confirm", response_model=ReadingConfirmed)
def confirm_a_reading(reading_id: uuid.UUID, picked: ReadingChoices, actor: Actor, request: Request, response: Response) -> ReadingConfirmed:
    """A reading the engineer confirms: its setup is made by code, kept as a project of its own, and a plan that checks it, runs it and
    answers is kept on it for the page to approve. 422 with the reasons while something is open or cannot be set up. Confirmed twice, it
    answers with the same project and plan. No model is asked."""
    engine, row = _own_reading(request, actor, reading_id)
    change = row.steps[0]["change"]

    def compute() -> ReadingConfirmed:
        if change.get("confirmed"):
            return ReadingConfirmed(**change["confirmed"])
        made = reading_setup.built(change["reading"], change.get("choices"))
        if made.content is None:
            raise HTTPException(status_code=422, detail=" ".join([need["words"] for need in made.needs] + made.cannot) or "This reading cannot be set up.")
        now = dt.datetime.now(dt.timezone.utc)
        form = setup_tools.form_of(made.content)
        try:
            project, _ = upsert_project(engine, project_id=uuid.uuid4(), kind="fea", name=reading_setup.name_of(made.content), actor=actor,
                                        user_email=_email(request), content=made.content, form_version=setup_tools.form_definition()["form_version"],
                                        units=form["units"], now=now)
            plan = add_plan(engine, kind="plate", project_id=project.id, user_email=_email(request), actor=actor, ask=row.ask, state="proposed",
                            steps=reading_setup.steps_of(made), base=setup_tools.content_digest(made.content), question=None, unread=[], reason=None,
                            writer="template", model=None, created_at=now, updated_at=now)
            confirmed = {"project": str(project.id), "plan": str(plan.id), "base": plan.base}
            update_plan(engine, row.id, state="approved", approved_at=now, updated_at=now,
                        steps=[{**row.steps[0], "state": "done", "change": {**change, "confirmed": confirmed}}])
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        return ReadingConfirmed(**confirmed)

    return _deliver(request, response, actor, picked, compute, endpoint=READINGS + "/{reading_id}/confirm")


REPAIR_READINGS = "/v1/workspace/repair-readings"


def _repair_readings(request: Request) -> bool:
    return bool(getattr(getattr(request.app.state, "settings", None), "repair_readings", False))


def _repair_reading_output(row, requests_left: int | None = None) -> ReadingOutput:
    change = row.steps[0]["change"] if row.steps else None
    return ReadingOutput(id=str(row.id), state=row.state, statement=row.ask, reason=row.reason, writer=row.writer, model=row.model,
                         card=None if change is None else repair_card.card(change["reading"], change.get("choices")), requests_left=requests_left)


def _own_repair_reading(request: Request, actor: str, reading_id: uuid.UUID):
    engine = _records_engine(request)
    try:
        row = fetch_repair_reading(engine, reading_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if row is None or not owns_plan(row, actor, _email(request)):
        raise HTTPException(status_code=404, detail=f"No repair reading {reading_id} of yours")
    return engine, row


@app.post(REPAIR_READINGS, response_model=ReadingOutput)
def read_a_repair(problem: ReadingRequest, actor: Actor, request: Request, response: Response) -> ReadingOutput:
    """A whole repair written in one message read into fields (ADR-0254), each with the words it was read from, for the engineer to confirm
    before anything is worked: one call to the model, one more when code refuses what it gave. `refused` when it is about no bonded repair;
    `unavailable` with no model; `capped` past the day's planned requests. 404 while the deployment's switch is off. Kept as a draft of one step."""
    if not _repair_readings(request):
        raise HTTPException(status_code=404, detail="Repair messages are not read into a card here")
    engine = _records_engine(request)
    calls: list[ModelCall] = []
    words = reading_core.with_added(problem.statement, problem.added)

    def compute() -> ReadingOutput:
        row, left = _make_and_keep(request, actor, engine, words, kind="draft", project_id=None, base=repair_reader.digest(),
                                   make=lambda assistant: repair_reader.make_reading(assistant, words, calls), calls=calls,
                                   specialist=statement_reader.WORDS)
        return _repair_reading_output(row, left)

    return _deliver(request, response, actor, problem, compute, llm_of=lambda body: (body.writer, body.model) if body.model else (None, None),
                    calls=calls, endpoint=REPAIR_READINGS)


@app.post(REPAIR_READINGS + "/{reading_id}/choices", response_model=ReadingOutput)
def choose_in_a_repair_reading(reading_id: uuid.UUID, picked: ReadingChoices, actor: Actor, request: Request) -> ReadingOutput:
    """The engineer's picks among a repair reading's own choices, taken by code: no model is asked. 409 once it is confirmed."""
    engine, row = _own_repair_reading(request, actor, reading_id)
    if row.state != "proposed":
        raise HTTPException(status_code=409, detail="This reading was confirmed already.")
    change = dict(row.steps[0]["change"])
    choices = {**change.get("choices", {}), **picked.choices}
    reading, _ = repair_reader.judge(change["raw"], row.ask, choices, last=True)
    try:
        kept = update_plan(engine, row.id, steps=[{**row.steps[0], "change": {**change, "reading": reading, "choices": choices}}],
                           updated_at=dt.datetime.now(dt.timezone.utc))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return _repair_reading_output(kept)


@app.post(REPAIR_READINGS + "/{reading_id}/confirm", response_model=RepairReadingConfirmed)
def confirm_a_repair_reading(reading_id: uuid.UUID, picked: ReadingChoices, actor: Actor, request: Request, response: Response) -> RepairReadingConfirmed:
    """A repair reading the engineer confirms: worked by code, with the table its page opens on and every question answered in the order asked.
    422 with the reasons while something is open or it cannot be worked. Confirmed twice, it answers the same. No model is asked."""
    engine, row = _own_repair_reading(request, actor, reading_id)
    change = row.steps[0]["change"]

    def compute() -> RepairReadingConfirmed:
        if change.get("confirmed"):
            return RepairReadingConfirmed(**change["confirmed"])
        shown = repair_card.card(change["reading"])
        if not shown["ready"]:
            raise HTTPException(status_code=422, detail=" ".join([need["words"] for need in shown["needs"]] + shown["cannot"]))
        confirmed = repair_card.confirmed(change["reading"])
        now = dt.datetime.now(dt.timezone.utc)
        try:
            update_plan(engine, row.id, state="approved", approved_at=now, updated_at=now,
                        steps=[{**row.steps[0], "state": "done", "change": {**change, "confirmed": confirmed}}])
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        return RepairReadingConfirmed(**confirmed)

    return _deliver(request, response, actor, picked, compute, endpoint=REPAIR_READINGS + "/{reading_id}/confirm")


# ----------------------------------------------------------------------------- a part's result held against a target (ADR-0221)

PART_VERIFICATIONS = "/v1/part-verifications"
VERIFICATION_TOO_LARGE = f"A part's verification with its map and setup is at most {PART_SETUP_LIMIT_BYTES} bytes"
VERIFICATION_NOT_DONE = "That solve has not finished with a result, so nothing can be held against a target yet."
VERIFICATION_OTHER_SETUP = ("The map and the setup sent are not the ones that solve was given: a result is held against a target with the "
                            "model that made it.")


async def _read_part_verification(request: Request) -> PartVerificationRequest:
    return await _read_with_a_map(request, PartVerificationRequest, "A part's verification with its map and setup")


async def _read_part_verification_round(request: Request) -> PartVerificationRoundRequest:
    return await _read_with_a_map(request, PartVerificationRoundRequest, "A part's verification with its map and setup")


def _solved_for_verification(request: Request, problem: PartVerificationRequest | PartVerificationRoundRequest) -> tuple[dict[str, Any], str]:
    """The part-result a verification reads: the requester's own solve, done, and solved from the map and the setup sent (their digest
    is the one the solve kept). 404 for no such solve of theirs, 409 while it has no result, 422 for another map or setup."""
    jobs = _coupon_jobs(request)
    try:
        job_id = uuid.UUID(problem.job_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=NO_SUCH_RESULTS) from exc
    job = _part_solve_job(request, jobs, job_id)
    digest = hashlib.sha256(_part_data(problem, VERIFICATION_TOO_LARGE)[0]).hexdigest()
    result = _part_solve_output(jobs, job).result
    if not isinstance(result, dict):
        raise HTTPException(status_code=409, detail=VERIFICATION_NOT_DONE)
    if job.inputs.get("setup_sha256") != digest:
        raise HTTPException(status_code=422, detail=VERIFICATION_OTHER_SETUP)
    return result, digest


@app.post(PART_VERIFICATIONS, response_model=PartVerificationOutput)
def propose_part_verification(actor: Actor, request: Request, response: Response,
                              problem: Annotated[PartVerificationRequest, Depends(_read_part_verification)]) -> PartVerificationOutput:
    """The pass rule for a target an engineer states for a part's result (the Verification agent, ADR-0221). The body is JSON: `ask`,
    the sentence ("the test gave 13.1 mm at the tip, match it within 5 %"); `job_id`, a done solve of the requester's; `part_map` and
    `setup` as that solve was given them. One call to the model reads the sentence into targets, each a value of the result by name
    and place and quotes of the sentence; code takes every number from the quotes, refuses what it cannot read (one more call with the
    reasons), and writes the rule's lines. A tolerance the sentence does not state is proposed by the kind of source and said to be.
    Answers `proposed` with the rule for the engineer to confirm, `question`, `refused` with why, or `unavailable` with no model.
    Nothing is compared here and nothing is kept: the rule goes back, unchanged, with the request for a round. Recorded as a run (the
    sentence, the solve's id and the digest of the map and setup), and each call to the model as a row of `model_calls`."""
    result, digest = _solved_for_verification(request, problem)
    receipt = PartVerificationReceipt(ask=problem.ask, job_id=problem.job_id, setup_sha256=digest)
    calls: list[ModelCall] = []

    def compute() -> PartVerificationOutput:
        found = verification_agent.propose(_assistant(request, actor), problem.ask, result, calls)
        return PartVerificationOutput(state=found.state, rule=found.rule, question=found.question, problem=found.reason, writer=found.writer,
                                      model=found.model, most_rounds=verification_agent.MAX_ROUNDS)

    return _deliver(request, response, actor, receipt, compute, llm_of=lambda body: (body.writer, body.model) if body.model else (None, None),
                    calls=calls, recorded=lambda body: {"state": body.state, "targets": len((body.rule or {}).get("targets") or []),
                                                        "rule": (body.rule or {}).get("digest"), "problem": body.problem})


@app.post(PART_VERIFICATIONS + "/rounds", response_model=PartVerificationRoundOutput)
def work_part_verification_round(actor: Actor, request: Request, response: Response,
                                 problem: Annotated[PartVerificationRoundRequest, Depends(_read_part_verification_round)],
                                 ) -> PartVerificationRoundOutput:
    """One round of a pass rule the engineer confirmed (ADR-0221). The body is JSON: `rule`, as `/v1/part-verifications` proposed it
    (sending it back is the confirmation; a rule changed since fails its digest); `job_id`, a done solve of the requester's: the first,
    or the one made after the step the round before offered; `part_map` and `setup` as that solve was given them; and `earlier`, the
    rounds before this one, in order. No model is called: code compares each line, runs the checks of a gap in their fixed order
    (units, direction, where the value is read, material, layup, supports, loads, mesh, the kind of model, a second solver) and offers
    one question or one typed step, or answers matched, cannot match or the round limit. 422 with the sentence for a rule that does not
    fit this result, an ended verification or a round past the limit. Recorded as a run: the rule's digest, the round's number and its
    state."""
    result, digest = _solved_for_verification(request, problem)
    receipt = PartVerificationReceipt(job_id=problem.job_id, setup_sha256=digest, rule=str(problem.rule.get("digest"))[:64],
                                      round=len(problem.earlier) + 1)

    def compute() -> PartVerificationRoundOutput:
        try:
            worked = verification_agent.work_round(problem.rule, result, problem.setup, problem.part_map, problem.earlier)
        except verification_agent.RuleRefused as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return PartVerificationRoundOutput(round=worked, skills=specialists.skills_for(verification_agent.AGENT, worked["situations"]))

    return _deliver(request, response, actor, receipt, compute,
                    recorded=lambda body: {"state": body.round["state"], "n": body.round["n"], "fix": (body.round["fix"] or {}).get("key"),
                                           "situations": body.round["situations"]})


PART_STARTS = "/v1/workspace/part-starts"


def _part_drawer(request: Request) -> part_start.Drawer:
    """What draws a description for the start of a part (`LiveSolver.draw_part`, as `/v1/part-drawings` draws one) and answers why it
    cannot be drawn, or None when it can: the fea package's own sentence. 429 when the readers stay busy, 503 when none can run or
    Gmsh is not installed. The drawn file is not kept: the page asks for it once the engineer has seen the plan."""
    live: LiveSolver = request.app.state.live
    email = _email(request)

    def draw(description: dict[str, Any]) -> str | None:
        data = json.dumps(description, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        try:
            with live.one_read_of(email):
                found = live.draw_part(data)
        except LiveBusy as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc
        except LiveRefused as exc:  # the cause may name a folder of this machine: it stays in the log, and the answer names none
            print(f"a part was not drawn: {exc}", flush=True)
            raise HTTPException(status_code=503, detail=PART_NOT_DRAWN) from exc
        if found.state == "unavailable":
            print(f"a part was not drawn: {found.head.get('problem', 'no reason given')}", flush=True)
            raise HTTPException(status_code=503, detail=SHAPE_BUILDER_ABSENT)
        return None if found.state == "drawn" else _drawing_words(found, live.timeout_s)

    return draw


def _part_features(request: Request, description: dict[str, Any]) -> dict[str, Any] | None:
    """What each move of a part's description is in its map, as its drawing answers it (`/v1/part-drawings`): which move drew the hole an
    engineer clicked (ADR-0255). None when it is not drawn now: no size is then taken to draw the hole."""
    live: LiveSolver = request.app.state.live
    try:
        with live.one_read_of(_email(request)):
            found = live.draw_part(json.dumps(description, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8"))
    except (LiveBusy, LiveRefused) as exc:
        print(f"a part's moves were not read: {type(exc).__name__}", flush=True)
        return None
    features = found.head.get("features") if found.state == "drawn" else None
    return features if isinstance(features, dict) else None


def _designs_for(request: Request, actor: str, statement: str) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """The library's designs a statement of a part is shown (ADR-0215): what `find_designs` answers for its words, among the designs
    the requester may see (ADR-0214), and each one's description by its id. None when the words name no design, and none when the
    library cannot be read: the shape is then stated by its own sizes, as before the library."""
    try:
        return part_start.library_for(statement, engine=_designs_engine(request), actor=actor, user_email=getattr(request.state, "user_email", None))
    except (ValueError, SQLAlchemyError) as exc:
        print(f"the design library was not read for a statement: {type(exc).__name__}", flush=True)
        return [], {}


@app.post(PART_STARTS, response_model=PlanOutput)
def start_a_part(problem: PlanRequest, actor: Actor, request: Request, response: Response) -> PlanOutput:
    """A problem stated whole in words, with no file, read for the shape of its part (ADR-0206 amendment 1): one call to the model
    states a flat panel and its round holes as typed steps, each number copied from the statement; code makes the drawn part's
    description from them (a length to millimetres by a fixed table, a hole "at the centre" placed at half the width and length) and
    the fea package draws it once, to hold the plan to a part that can be drawn. Then as a plan: one more call with the reasons, then
    `proposed`, `question` (the model's, or the server's for a hole with no place) or `refused`; `unavailable` with no model; `capped`
    past the day's planned requests, every kind counted together. The first step's change is the description, as `/v1/part-drawings`
    takes it; the last carries the statement whole, for the page to send with the drawn part to `/v1/part-requests`. No template or
    kind of project is picked and nothing is made or kept but the plan, of kind `draft` with no project. Recorded as a run, and each
    call to the model as a row of `model_calls`."""
    engine = _records_engine(request)
    calls: list[ModelCall] = []
    draw = _part_drawer(request)
    found, recipes = _designs_for(request, actor, problem.ask)

    def compute() -> PlanOutput:
        return _plan_and_keep(request, actor, engine, problem.ask, kind="draft", project_id=None, base=part_start.base_digest(),
                              make=lambda assistant: part_start.make_start(assistant, problem.ask, calls, draw, found, recipes), calls=calls,
                              specialist=part_start.SPECIALIST)

    return _deliver(request, response, actor, problem, compute, llm_of=_plan_llm, calls=calls, endpoint=PART_STARTS)


def _tool_ended(ended: str, report: Any, what: str, not_now: str) -> str:
    """Why a repair tool's run did not answer, in the words its own route gives (the cause of a failure stays in the log)."""
    if ended == "refused":
        return str(report)
    if ended == "absent":
        return SOLVER_ABSENT
    if ended == "slow":
        return f"{what} took too long"
    return not_now


def _repair_runs(steps: list[dict[str, Any]], repair: dict[str, Any]) -> tuple[dict[str, Any], list[PlanRun]]:
    """A repair plan's steps carried in order on the description, each set in place as it ends: the description they leave and each
    run's answer. A step that cannot be carried stops the plan at it with the reason in the engine's or the tool's words."""
    runs: list[PlanRun] = []
    found, target, factor = None, None, None
    for step in steps:
        tool, n = step["tool"], step["n"]
        if step["state"] != "planned" or tool not in (*planner_kinds.REPAIR_CHANGES, "sweep", "use_pick", "solve", "bond"):
            continue
        try:
            if tool in planner_kinds.REPAIR_CHANGES:
                repair = preview_repair_change(repair, RepairChange(**step["change"]))["repair"]
            elif tool == "sweep":
                found = sweep_repair(repair, RepairSweep(**step["change"]))
                runs.append(PlanRun(n=n, tool="sweep", answer=RepairSweepAnswer(engine_version=version("anisotropy-engine"), check=None, **found)
                                    .model_dump(mode="json", exclude={"run_id"})))
            elif tool == "use_pick":
                if found is None or found["pick"] is None:
                    planner.stop_at(steps, n, " ".join(found["answer"]) if found else "The plan's sweep did not run, so there is no pick to use.")
                    break
                repair, target, factor = found["picked"], found["target"], found["sweep"].get("factor")
            else:
                missing = planner_kinds.tool_needs(tool, repair)
                if missing:
                    planner.stop_at(steps, n, missing)
                    break
                if tool == "solve":
                    ended, report = _slice_solved(repair, step["change"]["cut_faces"], REPAIR_SOLVE_TIMEOUT_S)
                else:
                    ended, report = _repair_tool_report(repair_bond_command(), repair, REPAIR_BOND_OPTIONS, REPAIR_BOND_REPORT, "the repair's bond run",
                                                        REPAIR_BOND_TIMEOUT_S)
                if ended != "solved":
                    planner.stop_at(steps, n, _tool_ended(ended, report, "The solve of the slice" if tool == "solve" else "Following the bond",
                                                          SLICE_NOT_NOW if tool == "solve" else BOND_NOT_NOW))
                    break
                headline = report.pop("headline")
                answer: dict[str, Any] = {"headline": headline, "report": report}
                if tool == "solve" and target is not None:
                    try:
                        answer["check"] = pick_check(target, report, factor) | {"headline": headline}
                    except (KeyError, TypeError, ValueError):  # a report without what the check reads: the pick stays unchecked
                        answer["check"] = {"state": "failed", "holds": None, "words": [PICK_NOT_CHECKED]}
                runs.append(PlanRun(n=n, tool=tool, answer=answer))
        except (ValueError, TypeError, KeyError, ArithmeticError, ValidationError) as exc:
            planner.stop_at(steps, n, str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__)
            break
        planner.settle([step], (tool,), "done")
    return repair, runs


@app.post(REPAIR_PLANS + "/{plan_id}/steps/{n}", response_model=PlanOutput)
def report_repair_plan_step(plan_id: uuid.UUID, n: int, report: StepReport, actor: Actor, request: Request) -> PlanOutput:
    """A step the page carries on a repair's plan reported as it goes: its plies' run (ADR-0144 amendment 8), as it starts and ends, and
    its answers. As a project's plan: a failed step stops the plan, and 409 for a plan not yet approved, a step of the server's or a step
    that ended otherwise."""
    engine, plan = _requesters_repair_plan(request, actor, plan_id)
    if plan.state not in ("approved", "running", "done", "stopped"):
        raise HTTPException(status_code=409, detail="This plan is not approved, so it has no step to report.")

    def edit(steps: list[dict[str, Any]], _job: str | None) -> str:
        return planner.report_step(steps, n, report.state, report.note, _reported_by(plan.kind))

    try:
        edited = edit_plan(engine, plan.id, edit, dt.datetime.now(dt.timezone.utc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except planner.StepRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if edited is None:
        raise HTTPException(status_code=404, detail=f"No plan {plan_id} of yours")
    return _plan_output(request, engine, edited)


# ----------------------------------------------------------------------------- a part's plans (ADR-0171, slice 4b of the part agent)

PART_PLANS = "/v1/part-plans"


async def _read_part_plan(request: Request) -> PartPlanRequest:
    return await _read_with_a_map(request, PartPlanRequest, "A part's plan with its part map and setup")


async def _read_part_approval(request: Request) -> PartApproveRequest:
    return await _read_with_a_map(request, PartApproveRequest, "A part's approval with its part map and setup")


def _map_and_setup(part_map: dict[str, Any], setup: dict[str, Any], damaged: dict[str, Any] | None = None) -> bytes:
    """A map and a setup as the setup's check reads them, with the damaged part asked for on them when there is one (ADR-0237): JSON with
    no number that is not finite (422 for one)."""
    asked = {} if damaged is None else {"damaged": damaged}
    try:
        return json.dumps({"part_map": part_map, "setup": setup, **asked}, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="The part map or the setup holds a number that is not finite") from exc


def _part_checker(request: Request) -> part_planner.Checker:
    """The setup's check as the part's planner and its approval call it: each map and setup checked by the fea package in a process of
    its own (`LiveSolver.check_part_setup`), one at a time for the signed-in person, as `POST /v1/part-setups` checks one, and the same
    map and setup checked once per request. With `damaged` (ADR-0237), a damaged part asked for on the setup is read too by its job's own
    reader, and the check carries what it read or why it refused it. 429 when the checkers stay busy, 503 when none can run; a check refused or stopped raises
    `part_planner.CheckRefused` with the sentence that says why."""
    live: LiveSolver = request.app.state.live
    email = _email(request)
    checked: dict[str, dict[str, Any] | str] = {}

    def check(part_map: dict[str, Any], setup: dict[str, Any], damaged: dict[str, Any] | None = None) -> dict[str, Any]:
        data = _map_and_setup(part_map, setup, damaged)
        key = hashlib.sha256(data).hexdigest()
        if key not in checked:
            try:
                with live.one_read_of(email):
                    found = live.check_part_setup(data)
            except LiveBusy as exc:
                raise HTTPException(status_code=429, detail=SETUP_BUSY) from exc
            except LiveRefused as exc:  # the cause may name a folder of this machine: it stays in the log, and the answer names none
                print(f"a part setup was not checked: {exc}", flush=True)
                raise HTTPException(status_code=503, detail=SETUP_NOT_CHECKED) from exc
            result = found.head.get("check")
            if found.state in ("ready", "incomplete") and isinstance(result, dict):
                checked[key] = result if damaged is None else {**result, "damaged": found.head.get("damaged")}
            elif found.head.get("stopped") == "time":
                checked[key] = f"Checking this setup took longer than {live.timeout_s:g} seconds, so it was stopped"
            elif found.head.get("stopped") == "ended":
                checked[key] = "This setup could not be checked: the check stopped before it finished"
            else:
                checked[key] = str(found.head.get("problem") or "The setup was not checked").strip()[:STEP_WORDS_LIMIT].rstrip(".")
        if isinstance(checked[key], str):
            raise part_planner.CheckRefused(checked[key])
        return checked[key]

    return check


def _requesters_part_plan(request: Request, actor: str, plan_id: uuid.UUID):
    """A part's plan when it is the requester's (`owns_plan`); 404 otherwise, in the same words for another's as for none."""
    engine = _records_engine(request)
    try:
        plan = fetch_part_plan(engine, plan_id)
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if plan is None or not owns_plan(plan, actor, _email(request)):
        raise HTTPException(status_code=404, detail=f"No plan {plan_id} of yours")
    return engine, plan



def _past_jobs_at_start(request: Request, actor: str, sentence: str, part_map: dict[str, Any]) -> list[dict[str, Any]]:
    """The requester's own closed jobs a part's planner is shown beside a sentence (ADR-0222 amendment 5, `past_jobs.jobs_at_start`):
    none unless the deployment's switch is on, which it can be only once memory was measured to help (`settings.past_jobs_at_start`).
    Memory is a help and never a need: where the rows cannot be read, the sentence is planned with none."""
    if not getattr(getattr(request.app.state, "settings", None), "past_jobs_at_start", False):
        return []
    try:
        return past_jobs.jobs_at_start(sentence, part_map, engine=_designs_engine(request), actor=actor, user_email=_email(request))
    except SQLAlchemyError as exc:
        print(f"past jobs not read for a part's plan: {type(exc).__name__}", flush=True)
        return []


def _click_stops(read: part_clicks.Read) -> planner.Planned | None:
    """The plan of a message whose clicks stop it with no model asked (ADR-0255): the question they leave, or why it is refused."""
    if read.question is not None:
        return planner.Planned("question", question=read.question, writer="template")
    return planner.Planned("refused", reason=read.refused, writer="template") if read.refused is not None else None


@app.post(PART_PLANS, response_model=PlanOutput)
def plan_a_part(actor: Actor, request: Request, response: Response,
                problem: Annotated[PartPlanRequest, Depends(_read_part_plan)]) -> PlanOutput:
    """An engineer's sentence on a part read from a STEP file planned as typed steps that fill its setup and solve it (ADR-0171,
    `part_planner.py`): layups, supports, forces, pressures, the criterion, what is taken off, the solve and answers. A part is not a
    kept project, so the body carries the sentence (`ask`), the part map as `/v1/part-maps` answered it and the setup as the page holds
    it, and is read with a size limit before it is parsed (413 past `PART_SETUP_LIMIT_BYTES`). The setup's check reads the map and the
    setup first, on the map with no name in it, and a map or setup it refuses is refused here (422, in its words), as is a part the
    planner does not take (more than `part_planner.MOST_WALLS` walls). Then as a repair's plan: one call to the model, one more with the
    reasons, then `proposed`, `question` or `refused`; a sentence that says the root or the tip of a wing whose map leaves it open is
    asked back with no call; a service not available yet is `refused` in the server's words with no second call; `unavailable` with no
    model; `capped` past the day's planned requests, every kind counted together. The plan's `base` is the digest of the map and the
    setup. Nothing changes here. Recorded as a run, with the sentence and the size and SHA-256 of the map and setup alone, and each call
    to the model as a row of `model_calls`. 429 when the setup's checkers stay busy, 503 when none can run."""
    engine = _records_engine(request)
    data = _map_and_setup(problem.part_map, problem.setup)
    # the places clicked, written into the sentence before anything reads it (ADR-0255); the plan's `ask` is the sentence so written
    read = part_clicks.read(picks_sent(problem.picks), problem.part_map, problem.ask, problem.since)
    ask = read.sentence
    receipt = PartPlanReceipt(ask=ask, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    calls: list[ModelCall] = []
    shown: list[dict[str, Any]] = []  # the engineer's own closed jobs the planner was shown beside the sentence (ADR-0222 amendment 5)

    def compute() -> PlanOutput:
        checker = _part_checker(request)
        try:
            checker(part_planner.nameless(problem.part_map), problem.setup)
            offer = part_planner.with_clicks(part_planner.read_offer(problem.part_map, problem.setup, problem.damaged), read.clicks)
        except (part_planner.CheckRefused, part_planner.PartPlanRefused) as exc:
            raise HTTPException(status_code=422, detail=f"{str(exc).rstrip('.')}.") from exc
        shown.extend(_past_jobs_at_start(request, actor, ask, problem.part_map))
        return _plan_and_keep(request, actor, engine, ask, kind="part", project_id=None,
                              base=part_planner.part_digest(problem.part_map, problem.setup),
                              make=lambda assistant: _click_stops(read) or part_planner.make_part_plan(assistant, ask, offer, checker, calls, None, shown),
                              calls=calls, specialist=part_planner.SPECIALIST, past_jobs=shown)

    def recorded(body: PlanOutput) -> dict[str, Any]:  # the plan as answered, and which past jobs its planner was shown, by id
        kept = body.model_dump(mode="json", exclude={"run_id"})
        return {**kept, "past_jobs_shown": [job.job for job in body.past_jobs]} if body.past_jobs else kept

    return _deliver(request, response, actor, receipt, compute, llm_of=_plan_llm, calls=calls, endpoint=PART_PLANS, recorded=recorded)


@app.get(PART_PLANS + "/{plan_id}", response_model=PlanOutput)
def read_part_plan(plan_id: uuid.UUID, actor: Actor, request: Request) -> PlanOutput:
    """A part's plan as it stands: its steps with their states and notes as the approval and the page left them, and the part-solve job
    its solve was reported with."""
    engine, plan = _requesters_part_plan(request, actor, plan_id)
    return _plan_output(request, engine, plan)


def _part_approval_summary(body: PartApproveOutput) -> dict[str, Any]:
    """A part's approval as its run record keeps it: the plan as it then stands, the digest of the setup it leaves and its check's state
    and counts; never the setup or the check, which name the customer's regions."""
    check = body.check.check
    return {"plan": body.plan.model_dump(mode="json"), "setup_sha256": planner_kinds.repair_digest(body.setup),
            "check": {"state": body.check.state, "problems": len(check.get("problems") or []), "regions": len(check.get("regions") or []),
                      "walls": len(check.get("walls") or [])}}


@app.post(PART_PLANS + "/{plan_id}/approve", response_model=PartApproveOutput)
def approve_a_part_plan(plan_id: uuid.UUID, actor: Actor, request: Request, response: Response,
                        approval: Annotated[PartApproveRequest, Depends(_read_part_approval)]) -> PartApproveOutput:
    """A part's plan approved, once, with the map and the setup the page holds now: 409 when the plan is not `proposed`, or when their
    digest, or the `base` sent, is not the plan's. The plan's changes are made on a copy of that setup (`change_part_setup`) and the
    setup they leave is checked, on the map with no name in it, before anything is approved (422, and nothing approved, when the check
    refuses it or is stopped); then the plan is approved with its changes done, and its check step done when the setup is `ready`, or the
    plan stopped there with the check's problems as its note. The solve and the answers are the page's to carry: it starts the solve as
    `POST /v1/part-solves` starts one and reports it with its job (`/steps/{n}`). The answer is the plan, the setup, which the page takes as the part's, and its check. Recorded as a run, with the
    plan, the setup's digest and the check's state and counts alone. 429 and 503 as the plan's."""
    engine, plan = _requesters_part_plan(request, actor, plan_id)
    if plan.state != "proposed":
        raise HTTPException(status_code=409, detail="This plan was approved already, or it is not a plan to approve. Ask again for a new one.")
    _stage_names_plan(engine, None, plan)
    if approval.base != plan.base or part_planner.part_digest(approval.part_map, approval.setup) != plan.base:
        raise HTTPException(status_code=409, detail=STALE_PART)
    data = _map_and_setup(approval.part_map, approval.setup)
    receipt = PartApproveReceipt(base=approval.base, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    steps = [dict(step) for step in plan.steps]

    def compute() -> PartApproveOutput:
        try:
            setup, _ = part_planner.change_part_setup(approval.setup, part_planner.changes_of(steps))
        except part_planner.ChangeRefused as exc:  # the plan's own setup took its changes: a refusal here is a changed one
            raise HTTPException(status_code=409, detail=STALE_PART) from exc
        try:
            check = _part_checker(request)(part_planner.nameless(approval.part_map), setup)
        except part_planner.CheckRefused as exc:  # the plan's setup was checked as it was made: nothing is approved on one not checked now
            raise HTTPException(status_code=422, detail=f"The setup this plan makes was not checked, so nothing was approved: "
                                                        f"{str(exc).rstrip('.')}.") from exc
        planner.settle(steps, part_planner.CHANGES, "done")
        check_step = planner.step_of(steps, "check")
        if check_step is not None:
            if check.get("state") == "ready":
                planner.settle(steps, ("check",), "done")
            else:
                planner.stop_at(steps, check_step["n"], part_planner.check_note(check))
        try:
            approve_part_plan(engine, plan.id, base=plan.base, steps=steps, now=dt.datetime.now(dt.timezone.utc))
            kept = update_plan(engine, plan.id, state=planner.plan_state(steps), updated_at=dt.datetime.now(dt.timezone.utc))
        except PlanTaken as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
        return PartApproveOutput(plan=_plan_output(request, engine, kept), setup=setup, check=PartCheckOutput(state=check["state"], check=check))

    return _deliver(request, response, actor, receipt, compute, endpoint=PART_PLANS + "/{plan_id}/approve", recorded=_part_approval_summary)


@app.post(PART_PLANS + "/{plan_id}/steps/{n}", response_model=PlanOutput)
def report_part_plan_step(plan_id: uuid.UUID, n: int, report: PartStepReport, actor: Actor, request: Request) -> PlanOutput:
    """A step the page carries on a part's plan reported as it goes: the solve, with the part-solve job the page started for it and how
    it ended (as a wing's check is reported with its job's end), or in its place the layup design, with its part-design job (ADR-0174),
    or a repair on one wall, with its part-repair job (ADR-0176), or the part damaged, with its part-damage job (ADR-0237), and the
    answers. The first report of the run that names a job writes it
    on the plan. A failed step stops the plan and skips the steps after it; once every step is done or skipped the plan is `done`. 422
    for a report of the run that names no job (unless it is skipped) and for a job named on another step; 404 for a job that is not the
    requester's part solve (or part design, for the design, or part repair, for the repair); 409 for a plan not yet approved, a step of
    the server's, a step that ended otherwise, a job other than the plan's, and a run reported done whose job has not ended done."""
    engine, plan = _requesters_part_plan(request, actor, plan_id)
    if plan.state not in ("approved", "running", "done", "stopped"):
        raise HTTPException(status_code=409, detail="This plan is not approved, so it has no step to report.")
    step = next((s for s in plan.steps if s["n"] == n), None)
    run = step["tool"] if step is not None and step["tool"] in part_planner.RUNS else None
    if report.job is not None and run is None:
        raise HTTPException(status_code=422, detail=f"Only the solve, the design, the repair or the damaged part names its job; step {n} is none of them.")
    if run is not None and report.job is None and report.state != "skipped":
        raise HTTPException(status_code=422, detail=f"A report of the {run} names the part-{run} job it was carried by.")
    if report.job is not None:  # the requester's own part solve, design or repair (404 otherwise, as its own route answers), done only once it is
        carried = {"design": _part_design_job, "repair": _part_repair_job, "damage": _part_damage_job}.get(run, _part_solve_job)(request, _coupon_jobs(request), report.job)
        if report.state == "done" and carried.state != "done":
            raise HTTPException(status_code=409, detail=f"The {run}'s job has not ended done: it is {carried.state}.")
    job = None if report.job is None else str(report.job)

    def edit(steps: list[dict[str, Any]], job_id: str | None) -> str:
        if job is not None and job_id is not None and job_id != job:
            raise planner.StepRefused(f"The plan's {run} is job {job_id}; this report names another.")
        return planner.report_step(steps, n, report.state, report.note, part_planner.REPORTED)

    try:
        edited = edit_plan(engine, plan.id, edit, dt.datetime.now(dt.timezone.utc), job_id=job)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except planner.StepRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if edited is None:
        raise HTTPException(status_code=404, detail=f"No plan {plan_id} of yours")
    return _plan_output(request, engine, edited)


# ----------------------------------------------------------------------------- a part's requests (ADR-0191 amendment 11)

PART_REQUESTS = "/v1/part-requests"


async def _read_part_request(request: Request) -> PartRequestIn:
    return await _read_with_a_map(request, PartRequestIn, "A part's request with its part map and setup")


async def _read_part_advance(request: Request) -> PartAdvanceIn:
    return await _read_with_a_map(request, PartAdvanceIn, "A step of a part's request with its part map and setup")


async def _read_part_stage_round(request: Request) -> PartStageRoundIn:
    return await _read_with_a_map(request, PartStageRoundIn, "A step of a part's request with its part map and setup")


async def _read_part_stage_change(request: Request) -> PartStageChangeIn:
    return await _read_with_a_map(request, PartStageChangeIn, "A change of a part's stage with its part map and setup")


def _read_part(request: Request, part_map: dict[str, Any], setup: dict[str, Any], damaged: dict[str, Any] | None = None):
    """The map and the setup read as the part's plan route reads them: checked on the map with no name in it, and the offer the
    planner is shown; 422 in the check's or the planner's words. The checker, for the planner to use again, and the offer."""
    checker = _part_checker(request)
    try:
        checker(part_planner.nameless(part_map), setup)
        return checker, part_planner.read_offer(part_map, setup, damaged)
    except (part_planner.CheckRefused, part_planner.PartPlanRefused) as exc:
        raise HTTPException(status_code=422, detail=f"{str(exc).rstrip('.')}.") from exc


def _plan_part_stage(request: Request, actor: str, engine, part_map: dict[str, Any], setup: dict[str, Any],
                     agents: list[str] | None = None, damaged: dict[str, Any] | None = None, picks: list[dict[str, Any]] | None = None,
                     whole: str = "") -> Callable[[str, list[ModelCall]], PlanOutput]:
    """A stage's sentence planned on the map and the setup the page holds, as the part's own plan route plans one. With `agents`
    (ADR-0206 amendment 11), by those agents alone: their words and their tools, and the plan's row names them as the ones placed. With
    `picks`, the places clicked for the request's sentence (`whole`), found again on the part as it is now (ADR-0255)."""
    def plan(sentence: str, calls: list[ModelCall]) -> PlanOutput:
        checker, offer = _read_part(request, part_map, setup, damaged)
        read = part_clicks.carried(picks, part_map, sentence, whole)
        sentence, offer = read.sentence, part_planner.with_clicks(offer, read.clicks)
        shown = _past_jobs_at_start(request, actor, sentence, part_map)  # the engineer's own closed jobs (ADR-0222 amendment 5)
        return _plan_and_keep(request, actor, engine, sentence, kind="part", project_id=None, base=part_planner.part_digest(part_map, setup),
                              make=lambda assistant: _click_stops(read) or part_planner.make_part_plan(assistant, sentence, offer, checker, calls, agents,
                                                                                                       shown),
                              calls=calls, specialist=part_planner.stage_specialist(agents), past_jobs=shown)

    return plan


DESIGN_NOT_SENT = "This part names no design of the library, so it has no named sizes to change."


def _sized_part(request: Request, actor: str, held: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """A held part as the library design it is (ADR-0215), or as the part rebuilt from its own file (ADR-0226): what the planner of
    sizes is shown (`part_start.part_shown`) and the description that draws the part. 422 when no design was sent with the part, the
    requester's library holds no such design, or the sizes sent are not that design's, all or some of them for a part made before the
    design named more (a rebuilt part's: not the description's, or not names a rebuilt part's sizes have)."""
    if held is None:
        raise HTTPException(status_code=422, detail=DESIGN_NOT_SENT)
    if held.id == rebuilt_part.REBUILT_DESIGN:  # the part rebuilt from its own file (ADR-0226): its sizes are said from their names
        design = rebuilt_part.rebuilt_design(list(held.description.get("sizes") or {}))
    else:
        try:
            design = design_library.design(held.id, engine=_designs_engine(request), actor=actor, user_email=getattr(request.state, "user_email", None))
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
    names = None if design is None else {size["name"] for size in design["sizes"]}
    kept = set(held.sizes)
    if design is None or not kept or not kept <= names or set(held.description.get("sizes") or {}) != kept:
        raise HTTPException(status_code=422, detail=DESIGN_NOT_SENT)
    if kept != names:
        # a part made from the design before it named more sizes (the rib's airfoil, ADR-0215 amendment 4): its own description draws
        # it, so it is shown with the sizes that description holds, and changed there
        design = {**design, "sizes": [size for size in design["sizes"] if size["name"] in kept]}
    sizes = {name: (int(value) if float(value).is_integer() else float(value)) for name, value in held.sizes.items()}
    return part_start.part_shown(design, sizes), {**held.description, "sizes": sizes}


def _is_sized(request: Request, actor: str, held: Any) -> bool:
    """Whether a part's request is listed with the CAD agent on offer to change its sizes: the design sent is one the requester's
    library holds, with these sizes. A design that does not read is no reason to refuse the request: its sizes are then not changed."""
    try:
        return held is not None and bool(_sized_part(request, actor, held))
    except HTTPException:
        return False


def _plan_stage_of_a_part(request: Request, actor: str, engine, kept, problem: PartAdvanceIn, change: str | None = None
                          ) -> Callable[[str, list[ModelCall]], PlanOutput]:
    """What plans the stage a part's request stands at. The stage that states the shape (ADR-0206 amendment 9) is planned from the
    whole statement, with what the engineer asked changed in it since, by the planner of shapes, with no part; its plan is a `draft`
    like a start's, without the step that carried the statement on, which the later stages hold. Any other stage is planned on the map
    and the setup sent, as ever (422 when they are not sent)."""
    stage = orchestrator.current([dict(s) for s in kept.stages])
    # (a shape stage whose plan is there and is not asked changed is the stage of a part just drawn, sent with its map so the stage
    # can be closed: nothing is planned for it, and the part need name no design)
    if stage is not None and orchestrator.is_shape_stage(stage) and problem.part_map is not None and (change is not None or not stage.get("plan")):
        # a part held that is a library design (ADR-0215): the stage changes named sizes of it, planned on the design as the part has it
        statement = " ".join([kept.ask, *stage.get("changes", []), *([change.strip()] if change and change.strip() else [])])
        part, description = _sized_part(request, actor, problem.design)
        draw = _part_drawer(request)
        limits = problem.design.may_change if problem.design else None
        read = part_clicks.carried(picks_sent(problem.picks), problem.part_map, statement, statement)
        statement = read.sentence

        def sizes(_sentence: str, calls: list[ModelCall]) -> PlanOutput:
            clicked = part_clicks.Sizes(read.clicks, description, _part_features(request, description) if any(c.kind == "hole" for c in read.clicks) else None)
            return _plan_and_keep(request, actor, engine, statement, kind="draft", project_id=None, base=part_start.resize_digest(description),
                                  make=lambda assistant: _click_stops(read) or part_start.make_resize(assistant, statement, calls, part, description,
                                                                                                      draw, limits, clicked),
                                  calls=calls, specialist=part_start.SPECIALIST)

        return sizes
    if stage is not None and orchestrator.is_shape_stage(stage):
        statement = " ".join([kept.ask, *stage.get("changes", []), *([change.strip()] if change and change.strip() else [])])
        draw = _part_drawer(request)
        found, recipes = _designs_for(request, actor, statement)

        def shape(_sentence: str, calls: list[ModelCall]) -> PlanOutput:
            def make(assistant: Any) -> planner.Planned:
                made = part_start.make_start(assistant, statement, calls, draw, found, recipes)
                return dataclasses.replace(made, steps=[s for s in made.steps if s.get("tool") != "carry"])

            return _plan_and_keep(request, actor, engine, statement, kind="draft", project_id=None, base=part_start.base_digest(), make=make,
                                  calls=calls, specialist=part_start.SPECIALIST)

        return shape
    if problem.part_map is None or problem.setup is None:
        raise HTTPException(status_code=422, detail=PART_NOT_SENT)
    if stage is not None and orchestrator.is_study_stage(stage):
        # a study of a named size (ADR-0224 amendment 1): planned in the Optimization agent's own call on the design as the part has it,
        # the setup the page holds and what the engineer lets change; kept as a part's plan whose solve carries the study
        part, description = _sized_part(request, actor, problem.design)
        part_map, setup, limits = problem.part_map, problem.setup, problem.design.may_change if problem.design else None

        def study(sentence: str, calls: list[ModelCall]) -> PlanOutput:
            checker, _ = _read_part(request, part_map, setup)
            try:
                check = checker(part_planner.nameless(part_map), setup)
            except part_planner.CheckRefused as exc:
                raise HTTPException(status_code=422, detail=f"The setup cannot be checked: {exc}") from exc
            return _plan_and_keep(request, actor, engine, sentence, kind="part", project_id=None, base=part_planner.part_digest(part_map, setup),
                                  make=lambda assistant: size_study.make_study(assistant, sentence, calls, part, description, setup, check, limits),
                                  calls=calls, specialist=size_study.WORDS)  # type: ignore[arg-type]

        return study
    alone = stage is not None and bool(getattr(getattr(request.app.state, "settings", None), "agents_plan", False))
    return _plan_part_stage(request, actor, engine, problem.part_map, problem.setup, list(stage["agents"]) if alone else None, problem.damaged,
                            picks_sent(problem.picks), " ".join([kept.ask, *(c for s in kept.stages for c in s.get("changes", [])), *([change] if change else [])]))


@app.post(PART_REQUESTS, response_model=AgentRequestOutput)
def work_a_part_request(actor: Actor, request: Request, response: Response,
                        problem: Annotated[PartRequestIn, Depends(_read_part_request)]) -> AgentRequestOutput:
    """An engineer's sentence on a part read from a STEP file listed as stages (ADR-0191 amendment 11), as a repair's request is: a part
    is no kept project, so its map and setup come with the sentence and with every later call, read with the part plan's size limit
    (413) and checked first as the part's plan route checks them (422). Nothing of the map or the setup is shown to the model that
    lists the stages, only that the part has a damage that was worked, where it has one (ADR-0237 amendment 9), and the run record keeps their size and SHA-256 alone. The request is the asker's. Nothing is planned, changed or
    run here. With `project`, the requester's kept model the part is of (ADR-0206 amendment 7; 404 when it is not theirs, 422 when
    it is no model), the request goes with that model and is deleted with it, its stages' plans too. With `picks`, the places clicked are
    written into the sentence first (ADR-0255), and one that cannot be told is asked back with no model asked."""
    model_id = _requesters_model(request, actor, problem.project)[1].id if problem.project is not None else None
    held = problem.part_map is not None and problem.setup is not None
    # with no part yet (ADR-0206 amendment 9) the CAD agent's stage comes first and states the shape; nothing is there to check
    data = _map_and_setup(problem.part_map, problem.setup) if held else b""
    clicked = part_clicks.read(picks_sent(problem.picks), problem.part_map, problem.ask, problem.since)  # ADR-0255
    ask = clicked.sentence
    receipt = PartPlanReceipt(ask=ask, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())

    offers: list[part_planner.Offer] = []  # the part as read, with the damaged part the page holds

    def read() -> None:
        if held:
            offers.append(_read_part(request, problem.part_map, problem.setup, problem.damaged)[1])

    # before its part, the model that lists the stages is shown the library's designs close to the sentence (ADR-0215 amendment 3)
    designs = None if held else _designs_for(request, actor, ask)[0]
    return _list_a_request(request, response, actor, "part", ask, receipt, read, PART_REQUESTS, project_id=model_id, part_held=held,
                           sized=held and _is_sized(request, actor, problem.design), designs=designs,
                           stopped=_click_stops(clicked), damaged=problem.damaged if held else None,
                           known=lambda answered: None if not offers else part_damage_plan.stages_known(
                               ask, offers[0], answered or _stage_answer(request, _records_engine(request), actor, "part", ask, listed=False)[0] is not None))


@app.get(PART_REQUESTS + "/{request_id}", response_model=AgentRequestOutput)
def read_part_request(request_id: uuid.UUID, actor: Actor, request: Request) -> AgentRequestOutput:
    """A part's request as it stands: its stages, each with its plan as the part's plan route answers it now."""
    _orchestrator_on(request)
    engine, kept = _requesters_repair_request(request, actor, request_id, "part")
    return _request_output(request, engine, kept)


@app.post(PART_REQUESTS + "/{request_id}/advance", response_model=AgentRequestOutput)
def advance_a_part_request(request_id: uuid.UUID, actor: Actor, request: Request, response: Response,
                           problem: Annotated[PartAdvanceIn, Depends(_read_part_advance)]) -> AgentRequestOutput:
    """One step of a part's request, as a repair's (`advance_a_repair_request`), on the map and the setup the page holds now: a stage
    not started is planned on them by the part's planner, as a part's plan, which the engineer approves and the page carries through
    the part plan's own routes (its solve, design and repair are the page's jobs, reported there); a stage whose plan is open is read,
    and ends as its plan ended. No stage of a part only reads today."""
    _orchestrator_on(request)
    engine, kept = _requesters_repair_request(request, actor, request_id, "part")
    if problem.project is not None and kept.project_id != problem.project:
        # a request asked before its part (ADR-0206 amendment 10) is named once on the requester's model its drawn part was kept as,
        # so it is deleted with it; a request that names a model keeps it
        if kept.project_id is not None:
            raise HTTPException(status_code=409, detail="This request goes with another kept model.")
        model_id = _requesters_model(request, actor, problem.project)[1].id
        try:
            kept = edit_request(engine, kept.id, lambda stages: {"project_id": model_id}, dt.datetime.now(dt.timezone.utc)) or kept
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
    return _advance_request(request, response, actor, engine, kept, None, PART_REQUESTS + "/{request_id}/advance",
                            _part_stage_content(request, actor, engine, problem, kept.ask), _plan_stage_of_a_part(request, actor, engine, kept, problem))


def _part_stage_content(request: Request, actor: str, engine, problem: PartAdvanceIn, whole: str = "") -> dict[str, Any]:
    """What a part's stage that only reads is read from (ADR-0221 amendment 1): the map and the setup sent with the step, the solve
    the page names, and what plans a step a verification's round offers: the part's planner on that map and setup, by the FEA agent
    alone where stages are planned by their agents (`agents_plan`). There, `pick_again` gives a stage its agents again when they have no
    tool for words it carries, and answers with what plans it by them (`orchestrator.agents_again`, ADR-0237 amendment 9)."""
    alone = bool(getattr(getattr(request.app.state, "settings", None), "agents_plan", False))

    def plan_step(sentence: str, calls: list[ModelCall]) -> PlanOutput:
        return _plan_part_stage(request, actor, engine, problem.part_map, problem.setup, ["fea"] if alone else None)(sentence, calls)

    def pick_again(stage: dict[str, Any], left: list[str], calls: list[ModelCall]) -> Callable[[str], PlanOutput] | None:
        if not orchestrator.agents_again(_assistant(request, actor), stage, left, "part", calls, _is_sized(request, actor, problem.design), problem.damaged):
            return None
        plan = _plan_part_stage(request, actor, engine, problem.part_map, problem.setup, list(stage["agents"]), problem.damaged, picks_sent(problem.picks), whole)
        return lambda sentence: plan(sentence, calls)

    content = {"part_map": problem.part_map, "setup": problem.setup, "job_id": problem.job_id, "plan_step": plan_step}
    return {**content, "pick_again": pick_again} if alone and problem.part_map is not None and problem.setup is not None else content


@app.post(PART_REQUESTS + "/{request_id}/stages/{n}/round", response_model=AgentRequestOutput)
def go_on_at_a_part_stage(request_id: uuid.UUID, n: int, actor: Actor, request: Request, response: Response,
                          problem: Annotated[PartStageRoundIn, Depends(_read_part_stage_round)]) -> AgentRequestOutput:
    """The engineer's word to go on at a Verification agent's stage that waits (ADR-0221 amendment 1), with the map and the setup the
    solve it reads was given. The first is the yes to the pass rule the stage proposed: the rule is compared with the result and its
    first round worked, by code alone. After a round that asked a question, it is the answer "check further": the next round is
    worked on the same solve (or on `job_id`, a solve made since). After a round that offered a step whose plan is not approved, it
    leaves the step out: that plan can no longer be approved, and the next round is worked without it. A round that ends the
    verification (matched, cannot match, the round limit) ends the stage with its answer. 409 when the stage is not a verification
    that waits, has no rule yet, or its step is approved and running; 422 in the rule's or the solve's words. Recorded as a step of
    the request."""
    _orchestrator_on(request)
    engine, kept = _requesters_repair_request(request, actor, request_id, "part")
    return _verification_word(request, response, actor, engine, kept, n, PART_REQUESTS + "/{request_id}/stages/{n}/round",
                              _part_stage_content(request, actor, engine, problem))


@app.post(PART_REQUESTS + "/{request_id}/stages/{n}/change", response_model=AgentRequestOutput)
def change_a_part_stage(request_id: uuid.UUID, n: int, actor: Actor, request: Request, response: Response,
                        problem: Annotated[PartStageChangeIn, Depends(_read_part_stage_change)]) -> AgentRequestOutput:
    """A part's stage that waits for approval planned again with the engineer's change (`change_a_stage`), on the map and the setup
    the page holds now. On a Verification agent's stage (ADR-0221 amendment 1) the change is the engineer's answer to its question
    or what to change in the pass rule: the rule is proposed again from the stage's words and the change, before any round (409 once
    a round was worked)."""
    _orchestrator_on(request)
    engine, kept = _requesters_repair_request(request, actor, request_id, "part")
    at = orchestrator.current([dict(s) for s in kept.stages])
    if at is not None and at["n"] == n and orchestrator.confirms(at):
        return _verification_word(request, response, actor, engine, kept, n, PART_REQUESTS + "/{request_id}/stages/{n}/change",
                                  _part_stage_content(request, actor, engine, problem), change=problem.change)
    # the change's own words that point at a place clicked, written out as the sentence's were (ADR-0255)
    earlier = " ".join([kept.ask, *(c for s in kept.stages for c in s.get("changes", []))]) + " "
    read = part_clicks.read(picks_sent(problem.picks), problem.part_map, earlier + problem.change, len(earlier))
    if (stop := read.question or read.refused) is not None:
        raise HTTPException(status_code=422, detail=f"{CHANGE_NOT_PLANNED} {stop}")
    change = read.said
    return _change_stage(request, response, actor, engine, kept, n, change, PART_REQUESTS + "/{request_id}/stages/{n}/change",
                         _plan_stage_of_a_part(request, actor, engine, kept, problem, change))


PART_NOT_SENT = "This stage works on the part: send its map and its setup, as the page holds them."
SHAPE_NOT_WAITING = "No shape of this request waits to be drawn."


@app.post(PART_REQUESTS + "/{request_id}/stages/{n}/draw", response_model=PartDrawingResponse)
def draw_a_part_stage(request_id: uuid.UUID, n: int, actor: Actor, request: Request, response: Response,
                      sent: PartStageDrawIn | None = None) -> PartDrawingResponse:
    """The shape a request's first stage states, drawn on the engineer's word (ADR-0206 amendment 9): the stage's plan, proposed, holds
    the drawn part's description; it is drawn as `/v1/part-drawings` draws one and answered with the file and its map, and the plan
    ends done, so the request's next step finds the stage ended and plans the next on the map the page sends. A part that cannot be
    drawn is answered `refused` with why and the plan stays proposed. 409 when the stage is not the shape's, not the one waiting, or
    drawn already."""
    _orchestrator_on(request)
    engine, kept = _requesters_repair_request(request, actor, request_id, "part")
    stage = orchestrator.current([dict(s) for s in kept.stages])
    if kept.state != "waiting" or stage is None or stage["n"] != n or stage["state"] != "waiting" or not orchestrator.is_shape_stage(stage) or not stage.get("plan"):
        raise HTTPException(status_code=409, detail=SHAPE_NOT_WAITING)
    try:
        plan = fetch_any_plan(engine, uuid.UUID(stage["plan"]))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    # the step that holds the drawn part's description: the panel's, or a library design's at the statement's sizes (ADR-0215)
    panel = next((s for s in (plan.steps if plan is not None else []) if s.get("tool") in ("panel", part_start.DESIGN_TOOL, part_start.RESIZE_TOOL)), None)
    if plan is None or plan.kind != "draft" or plan.state != "proposed" or panel is None:
        raise HTTPException(status_code=409, detail=SHAPE_NOT_WAITING)
    request.state.trace = Trace(kept.id, uuid.UUID(stage["id"]))
    if panel["tool"] == part_start.RESIZE_TOOL:
        # named sizes changed (ADR-0215): the part is drawn again from the description it was drawn from, and the setup the page
        # holds is carried over to the new drawing
        if sent is None or sent.setup is None or sent.part_map is None:
            raise HTTPException(status_code=422, detail="Send the part's map and setup: the setup is carried over to the part drawn again.")
        drawn = _resize_a_part(actor, request, response, panel["change"], sent.setup, sent.part_map)
    else:
        drawn = draw_a_part(actor, request, response, PartDrawingRequest(description=panel["change"]["description"]))
    if drawn.state == "drawn":
        try:
            update_plan(engine, plan.id, state="done", steps=[{**s, "state": "done"} for s in plan.steps], updated_at=dt.datetime.now(dt.timezone.utc))
        except SQLAlchemyError as exc:
            raise _database_error(exc) from exc
    return drawn



@app.get("/v1/workspace/assistant", response_model=AssistantInfo)
def workspace_assistant(request: Request, response: Response) -> AssistantInfo:
    """Whether a model reads the chat's messages here (ADR-0088); the page asks once. Not a run: nothing is computed or recorded. With a
    model, whether the Assistant check has been run with it (ADR-0121 amendment 8); the check after a deploy reads it. A check of ours,
    which signs in with no email, is told in a header what it may still spend this month (ADR-0138 amendment 7), and our own testing,
    by service token or by its actor, whose key it asks with (amendment 8). A made-up person of a set of problems solved at once is
    told what its own requests are answered by."""
    actor = request.headers.get("X-Anisotropy-Actor")  # said by a test alone: the page asks this with no actor
    assistant = _asks_with(request, actor)
    if is_batch_person(_email(request)):
        # a set's made-up person is told what will answer it (ADR-0241 amendment 1): with the set's AI off, or its day's dollars spent,
        # that is the template, and the page then works as on a site with no model and sends no sentence to a model that is not asked
        assistant = _assistant(request, actor)
    if _is_testing(request, actor):
        response.headers[MODEL_KEY_HEADER] = "testing" if getattr(request.app.state, "testing_assistant", None) is not None else "site"
    if _email(request) is None and (left := _checks_left(request)) is not None:
        response.headers[MODEL_LEFT_HEADER] = f"{left:.6f}"
    proposes = assistant.name != "template"
    model = getattr(assistant, "model", None) if proposes else None
    settings = getattr(request.app.state, "settings", None)
    stages = proposes and bool(getattr(settings, "orchestrator", False))
    asked = [model, *getattr(assistant, "models", {}).values()]  # with the models some calls ask in its place (ADR-0225 amendment 3)
    return AssistantInfo(proposes=proposes, provider=assistant.name if proposes else None, model=model,
                         checked=None if model is None else all(name in CHECKED_MODELS for name in asked), stages=stages,
                         plates_on_model=stages and bool(getattr(settings, "plates_on_model", False)),
                         start_on_model=stages and bool(getattr(settings, "start_on_model", False)),
                         readings=proposes and getattr(request.app.state, "records", None) is not None,
                         repair_readings=proposes and _repair_readings(request) and getattr(request.app.state, "records", None) is not None)


@app.get("/v1/coupon-tests", response_model=CouponTests)
def coupon_tests(request: Request) -> CouponTests:
    """What is offered to the requester (ADR-0089); the page asks once. `all`: every coupon test, by the machine's switch alone; the
    page offers the unnotched tension coupon only unless this says so. `imports`: bringing a model in as a file (ADR-0105), by the
    switch or a founder's sign-in (amendment 6). `plates`: a plate held and loaded on any edge or face, everyone's (amendment 8). Not a
    run: nothing is computed or recorded."""
    return CouponTests(all=_every_test(request), imports=_imports(request), plates=_plates(request), ansys_model=_ansys_model(request))


def _every_test(request: Request) -> bool:
    """Whether every test is offered to this request (ADR-0089): the machine's switch is on. A founder's sign-in was offered every
    test from amendment 5 to amendment 6, and is no longer. Nothing the request itself says can turn it on. Without the startup's
    settings (a test client), the environment is read."""
    settings = getattr(request.app.state, "settings", None)
    return all_tests(environment()) if settings is None else settings.all_tests


PLATE_WORD = "plate"  # the Test row's word of a plate, held and loaded on regions the engineer names (ADR-0054)


def _plates(request: Request) -> bool:
    """Whether a plate may be set up on the model tree by this request (ADR-0089): everyone's since amendment 8, on the founder's
    word, so anyone can hold and load any edge or face. It was offered where the import is (amendment 7) until then; a False here
    closes it again, and a plate's values are then refused by the package's list, by row."""
    return True


def _every_for(request: Request, values: bytes | Callable[[], bytes] | None) -> bool:
    """Whether every test is offered to this call: the machine's switch is on, or the call sets up a plate (ADR-0089 amendments 7 and 8),
    that is, the values it sends name the plate's test. The package's list holds the tension coupon alone, so the plate needs the
    option; values of any other test are judged by the list, a founder's too."""
    if _every_test(request):
        return True
    if values is None or not _plates(request):
        return False
    try:  # a values object the request's own check refuses is refused there, by row, as before
        test = json.loads(values() if callable(values) else values).get("test")
    except (ValueError, AttributeError):
        return False
    return isinstance(test, str) and test.strip().lower() == PLATE_WORD


def _ansys_model(request: Request) -> bool:
    """Whether the model may be downloaded as an Ansys file by this request (ADR-0129): everyone's since amendment 3, on the founder's
    word. It was offered where the import is until then; a False here closes it again, and the route answers 403."""
    return True


def _imports(request: Request) -> bool:
    """Whether a model may be brought in as a file by this request (ADR-0105; ADR-0089 amendment 6): the machine's switch is on, or the
    signed-in email Cloudflare Access verified is one of the founders'. Nothing the request itself says can turn it on."""
    if _every_test(request):
        return True
    settings = getattr(request.app.state, "settings", None)
    email = getattr(request.state, "user_email", None)
    return settings is not None and email is not None and email.strip().lower() in settings.founder_emails


@app.post("/v1/workspace/proposals", response_model=ProposalResponse)
def propose_rows(proposal: ProposalRequest, actor: Actor, request: Request, response: Response) -> ProposalResponse:
    """The model reads a message into the rows the page offers, and the source guard keeps what the engineer's own words hold (ADR-0088):
    each value as written, in the quote it came from, converted only between the decimal units of the row's own system. The engineer ticks
    what enters the problem; nothing here computes a result. With no model, or one that does not answer, nothing is proposed and the page
    reads the message with its own patterns. Recorded with the model's name when one read it (ADR-0026)."""
    assistant = _assistant(request, actor)
    calls: list[ModelCall] = []

    def compute() -> ProposalResponse:
        rows = [row.model_dump(mode="json", exclude_none=True) for row in proposal.rows]
        conditions = [c.model_dump(mode="json") for c in proposal.conditions]
        view = {"product": proposal.product, "message": proposal.message, "rows": rows, "conditions": conditions,
                "form": model_view_of_form(proposal.form), **({"asked": proposal.asked} if proposal.asked else {})}
        plate = proposal.plate.model_dump(mode="json") if proposal.plate is not None else None
        if plate is None:
            reading = _billed(calls, assistant.propose(view))
        else:  # a plate's regions and the place clicked: the same reading, with supports and loads in its schema (ADR-0101)
            view["plate"] = plate_view(plate)
            reading = _billed(calls, assistant.propose(view, plate_schema(PROPOSAL_SCHEMA, [r["name"] for r in plate["regions"]]), PLATE_SYSTEM))
        if reading.raw is None:
            return ProposalResponse(run_id=None, writer=reading.writer, model=None, proposals=[], conditions=[], question=None, dropped=[],
                                    reason=reading.reason)
        kept = source_guard(reading.raw, proposal.message, rows, conditions, proposal.form, proposal.asked, plate=plate is not None)
        on_plate = (plate_guard(reading.raw, proposal.message, {**plate, "size": plate_size(proposal.form, kept.proposals)})
                    if plate is not None else KeptPlate())
        return ProposalResponse(run_id=None, writer=reading.writer, model=reading.model, proposals=kept.proposals, conditions=kept.conditions,
                                question=kept.question, dropped=[*kept.dropped, *on_plate.dropped], reason=None,
                                unread=on_plate.not_taken(kept.unread), supports=on_plate.supports, loads=on_plate.loads)

    return _deliver(request, response, actor, proposal, compute, llm_of=lambda body: (body.writer, body.model) if body.model else (None, None),
                    calls=calls)


@app.post("/v1/workspace/result-questions", response_model=ResultQuestionResponse)
def read_result_question(asked: ResultQuestionRequest, actor: Actor, request: Request, response: Response) -> ResultQuestionResponse:
    """The model reads a loose question about a result into a fixed request, and the guard keeps it only inside what the page offered
    (ADR-0100): quantities and a region by name, plies the laminate holds, an element the message writes. No result is sent here, shown to
    the model or returned: the page runs the request on the results it shows. With no model, or one that does not answer, nothing is read
    and the page's own patterns stand (ADR-0099). Recorded with the model's name when one read it (ADR-0026)."""
    assistant = _assistant(request, actor)
    calls: list[ModelCall] = []

    def compute() -> ResultQuestionResponse:
        view = model_view(asked.message, list(asked.quantities), [p.model_dump(mode="json") for p in asked.plies], asked.gauge, asked.picked,
                          asked.hole)
        reading = _billed(calls, assistant.read_question(view, question_schema([q["key"] for q in view["quantities"]], [r["key"] for r in view["regions"]],
                                                                               asked.hole)))
        if reading.raw is None:
            return ResultQuestionResponse(run_id=None, writer=reading.writer, model=None, request=None, question=None, dropped=[], reason=reading.reason)
        kept = question_guard(reading.raw, asked.message, view)
        return ResultQuestionResponse(run_id=None, writer=reading.writer, model=reading.model, request=kept.request, question=kept.question,
                                      dropped=kept.dropped, reason=None)

    return _deliver(request, response, actor, asked, compute, llm_of=lambda body: (body.writer, body.model) if body.model else (None, None),
                    calls=calls)


@app.post("/v1/workspace/result-answers", response_model=ResultAnswerResponse)
def answer_result_question(asked: ResultAnswerRequest, actor: Actor, request: Request, response: Response) -> ResultAnswerResponse:
    """A question about a result answered in words (ADR-0102): from the fact sheet of the result the page shows and the sections of our
    theory pages the question's words find. The model's answer is kept only when every number in it is the sheet's or the question's
    (the explanation's guard, ADR-0052), is whole and says where its value stands (ADR-0102 amendment 10), and the sections it rests on
    come back by name. An answer cut short or read at another place is asked for once more; so is one that gives the value asked for
    only after its first sentence, which stands unless the second answer mends it (amendment 11). With no model, or an answer set aside, no
    prose comes back and the sections found do, so the page says where to read. Recorded with the question, the digest of the facts, the
    sections found and the model's name when one wrote (ADR-0026)."""
    assistant = _assistant(request, actor)
    facts = model_view_of_facts(asked.facts)
    found = [section for section, _ in find_theory(asked.question, limit=SECTIONS_SHOWN)]
    receipt = ResultAnswerReceipt(question=asked.question, sections=[s.id for s in found],
                                  facts_sha256=hashlib.sha256(json.dumps(facts, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest())

    calls: list[ModelCall] = []

    def named(sections) -> list[TheorySource]:
        return [TheorySource(id=s.id, document=s.document, title=s.title) for s in sections]

    def compute() -> ResultAnswerResponse:
        view, schema = answer_view(asked.question, facts, found), answer_schema([s.id for s in found])
        reading = _billed(calls, assistant.answer_question(view, schema))
        if reading.raw is None:
            return ResultAnswerResponse(run_id=None, writer=reading.writer, model=None, prose=[], sources=named(found), covered=False, withheld=False,
                                        reason=reading.reason)
        kept = answer_guard(reading.raw, asked.question, facts, found)
        if kept.again:  # a reason the model can mend (ADR-0102 amendment 10): asked once more, with that answer and why
            refused = {"answer": str(reading.raw.get("answer", "")), "reason": kept.reason}
            second = _billed(calls, assistant.answer_question({**view, "refused": refused}, schema))
            if second.raw is not None:
                mended = answer_guard(second.raw, asked.question, facts, found)
                # an answer that stood (its value after the heading, amendment 11) gives way only to one that stands with nothing to mend
                if not kept.prose or (mended.prose and not mended.again):
                    reading, kept = second, mended
        if not kept.prose:  # set aside by the guard: no prose of the model's is shown, and the page says where to read
            return ResultAnswerResponse(run_id=None, writer="template", model=None, prose=[], sources=named(found), covered=False,
                                        withheld=kept.withheld, reason=kept.reason)
        return ResultAnswerResponse(run_id=None, writer=reading.writer, model=reading.model, prose=list(kept.prose), sources=named(kept.sources),
                                    covered=kept.covered, withheld=False, reason=None)

    return _deliver(request, response, actor, receipt, compute, llm_of=lambda body: (body.writer, body.model) if body.model else (None, None),
                    calls=calls)


@app.post("/v1/workspace/questions", response_model=GeneralAnswerResponse)
def answer_general_question(asked: GeneralQuestionRequest, actor: Actor, request: Request, response: Response) -> GeneralAnswerResponse:
    """A question asked in the FEA section before anything is set up, answered in words (ADR-0124): from the sections of our theory pages
    the question's words find (the part's own theory too before a gap is said, amendment 5), and beside them the one shelf's sections that
    match it better, a material in words or a worked example among them, and the published repairs it finds (ADR-0242), with the kind of
    work it asks to set up when it names one of those offered. The model's answer is kept
    only when every number in it is the question's (the why answers' guard, ADR-0102), and the sections it rests on come back by name.
    With no model, or an answer set aside, no prose comes back and the sections found do, so the page says where to read. Recorded with
    the question and the model's name when one wrote (ADR-0026)."""
    assistant = _assistant(request, actor)
    kinds = list(dict.fromkeys(asked.kinds))
    pages = {"repair": repair_sections, "scarf": scarf_sections}.get(asked.about)  # a bolted joint's own theory (ADR-0236), a flush scarf's (ADR-0243)
    of_page = find_theory(asked.question, among=pages(), limit=SECTIONS_SHOWN) if pages else []
    airfoil_library.keep_level(getattr(request.app.state, "records", None))  # the shelf's private airfoils, as they are now (ADR-0218 am. 1)
    found = [section for section, _ in find_for_chat(asked.question, limit=SECTIONS_SHOWN, first=of_page)]  # the shelf beside the pages (ADR-0242)
    calls: list[ModelCall] = []

    def named(sections) -> list[LibrarySource]:
        cited = {s.id: worked_repair_cited(s.id) or (None, None) for s in sections}
        return [LibrarySource(id=s.id, document=s.document, title=s.title, cited=cited[s.id][0], url=cited[s.id][1]) for s in sections]

    def compute() -> GeneralAnswerResponse:
        if past_jobs.asks_about_past_jobs(asked.question):  # no page looks past jobs up yet: said so, and no model is asked (ADR-0222 amendment 8)
            return GeneralAnswerResponse(run_id=None, writer="template", model=None, prose=list(past_jobs.NOT_LOOKED_UP_HERE), sources=[],
                                         covered=False, withheld=False, reason=None, start=None)
        reading = _billed(calls, assistant.answer_general(general_view(asked.question, found, kinds), general_schema([s.id for s in found], kinds)))
        if reading.raw is None:
            return GeneralAnswerResponse(run_id=None, writer=reading.writer, model=None, prose=[], sources=named(found), covered=False, withheld=False,
                                         reason=reading.reason, start=None)
        kept = general_guard(reading.raw, asked.question, found, kinds)
        if not kept.prose:  # set aside by the guard: no prose of the model's is shown, and the page says where to read
            return GeneralAnswerResponse(run_id=None, writer="template", model=None, prose=[], sources=named(found), covered=False,
                                         withheld=kept.withheld, reason=kept.reason, start=kept.start)
        return GeneralAnswerResponse(run_id=None, writer=reading.writer, model=reading.model, prose=list(kept.prose), sources=named(kept.sources),
                                     covered=kept.covered, withheld=False, reason=None, start=kept.start)

    def recorded(body: GeneralAnswerResponse) -> dict:
        """The answer as returned, and where our library had nothing for the question, its topic: what the missed list counts (ADR-0242)."""
        nothing = not found or (body.model is not None and not body.covered)
        return {**body.model_dump(mode="json", exclude={"run_id"}), **({"missed": topic_of(asked.question)} if nothing else {})}

    return _deliver(request, response, actor, asked, compute, llm_of=lambda body: (body.writer, body.model) if body.model else (None, None),
                    calls=calls, recorded=recorded)


@app.post("/v1/workspace/theory-sections", response_model=TheorySectionsResponse)
def find_theory_sections(asked: TheorySectionsRequest, actor: Actor, request: Request, response: Response) -> TheorySectionsResponse:
    """The sections of our theory pages a question's words find, with their text (ADR-0107): what `result-answers` hands the API's own
    model, handed to a reader whose own model writes, such as an MCP client; a wing's question (`about="wing"`) searches the wing's theory
    and the reference pages instead (ADR-0128), a repair's (`about="repair"`) the repair's theory and the page "Bonded repairs"
    (ADR-0136), a part's (`about="part"`) the part's theory, the page "Thin-walled parts" and the reference pages of the wing and the
    repair (ADR-0127 amendment 1), and any question of any project (`about="all"`) the one shelf every agent searches: every page of
    every subject, the library's materials in words only and our own worked examples (ADR-0211), with the worked repair examples it finds
    after them, beyond `limit` (ADR-0242). No result is sent here, no model is
    called and nothing is computed: the sections are the documents' text, cut and ranked (`theory.py`). Recorded with its actor
    (ADR-0026) as the question and the ids of the sections found, never their text, and one that finds nothing with its topic (`missed.py`, ADR-0242)."""
    # a wing's question: its theory and the reference pages (ADR-0127); a repair's: its theory and the page "Bonded repairs" (ADR-0136);
    # a part's: its theory, its page and both (ADR-0127 amendment 1); any project's: the one shelf (ADR-0211)
    if asked.about == "all":  # the private airfoil store, as it is now (ADR-0218 amendment 1)
        airfoil_library.keep_level(getattr(request.app.state, "records", None))
        ranked = find_on_shelf(asked.question, limit=asked.limit)
    else:
        among = {"wing": wing_sections, "repair": repair_sections, "part": part_sections}.get(asked.about, lambda: None)()
        ranked = find_theory(asked.question, among=among, limit=asked.limit)
        if asked.about == "repair":  # and the published repairs, in places of their own (ADR-0242)
            ranked += find_worked_repairs(asked.question)
    found = [section for section, _ in ranked]
    run_id = _record(request, actor, asked, response={"sections": [section.id for section in found], **({} if found else {"missed": topic_of(asked.question)})})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return TheorySectionsResponse(run_id=None if run_id is None else str(run_id),
                                  sections=[TheorySection(id=s.id, document=s.document, title=s.title, text=s.shown) for s in found])


@app.post("/v1/laminates/prescribed-curvature", response_model=PrescribedCurvatureResponse)
def analyze_prescribed_curvature(problem: PrescribedCurvatureRequest, actor: Actor, request: Request,
                                 response: Response) -> PrescribedCurvatureResponse:
    """Find required moments from explicit force resultants and a curvature constraint.

    Set all curvatures to zero for a flat laminate. This is a local constitutive
    calculation, not a displacement boundary-value problem or fixture design.
    Unknown moments must be omitted, not sent as zero or null. All calculation
    and numerical verification happen in the engine. Recorded with its actor (ADR-0026).
    """
    def compute() -> PrescribedCurvatureResponse:
        material = resolve_material(problem.material)[0]
        plies = [Ply(material=material, **ply.model_dump()) for ply in problem.plies]
        try:
            result = prescribed_curvature_response(
                plies, [problem.forces.Nx, problem.forces.Ny, problem.forces.Nxy],
                problem.prescribed_curvature_per_m,
            )
        except (np.linalg.LinAlgError, FloatingPointError, OverflowError, ValueError) as exc:
            raise HTTPException(
                status_code=422,
                detail="These inputs do not produce a finite, numerically verified prescribed-curvature response. Check values, units and conditioning.",
            ) from exc
        check = result.verification
        return PrescribedCurvatureResponse(material_provenance=resolve_material(problem.material)[1],
            analysis_type="prescribed_curvature", engine_version=version("anisotropy-engine"), inputs=problem,
            A_N_per_m=result.A.tolist(), B_N=result.B.tolist(), D_N_m=result.D.tolist(),
            midplane_strain=result.midplane_strain.tolist(), moments_N_m_per_m=result.moments.tolist(),
            verification=VerificationResponse(
                passed=check.passed, recovered_midplane_strain=check.recovered_strain.tolist(),
                recovered_curvature_per_m=check.recovered_curvature.tolist(),
                strain_residual=check.strain_residual.tolist(), curvature_residual_per_m=check.curvature_residual.tolist(),
                strain_allowed_error=check.strain_allowed_error.tolist(),
                curvature_allowed_error_per_m=check.curvature_allowed_error.tolist(),
            ),
        )

    return _deliver(request, response, actor, problem, compute)


# ------------------------------------------------------------------------------------------------------------ the design library


def _designs_engine(request: Request):
    """The run records' database for a customer's own designs, or None where records are off: then ours alone are read."""
    return getattr(request.app.state, "records", None)


@app.get(DESIGNS, response_model=list[LibraryDesignListed])
def list_designs(actor: Actor, request: Request) -> list[LibraryDesignListed]:
    """The design library (ADR-0214): our designs, then the requester's own (by signed-in email behind Access, by actor locally), each
    with its named sizes, without its recipe and usual setup (its own route answers those). Nothing is computed or drawn; no model is
    called. A customer's design is never listed to anyone but its owner."""
    try:
        found = design_library.designs(engine=_designs_engine(request), actor=actor, user_email=getattr(request.state, "user_email", None))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    return [LibraryDesignListed(**{key: design[key] for key in LibraryDesignListed.model_fields}) for design in found]


@app.post(DESIGNS + "/find", response_model=DesignFindResponse)
def find_library_designs(asked: DesignFindRequest, actor: Actor, request: Request, response: Response) -> DesignFindResponse:
    """The designs closest to the engineer's words, a part map our reader made, or both (ADR-0214), best first, each with why and how
    close: ours, and the requester's own. None found is an answer: the part is then built from moves alone. No model is called and
    nothing is drawn or computed (`design_find`). Recorded with its actor (ADR-0026) as the words and the map's kind and wall count, never
    its sizes, and the ids found."""
    if asked.words is None and asked.part_map is None:
        raise HTTPException(status_code=422, detail="Give the engineer's words, a part map our reader made, or both")
    try:
        found = design_find.find_designs(asked.words, asked.part_map, engine=_designs_engine(request), actor=actor,
                                         user_email=getattr(request.state, "user_email", None), limit=asked.limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    kind = asked.part_map.get("kind") if asked.part_map is not None else None
    recorded = DesignFindRecorded(words=asked.words, part_kind=kind.get("is") if isinstance(kind, dict) else None,
                                  part_walls=None if asked.part_map is None else len(asked.part_map["walls"]), limit=asked.limit)
    run_id = _record(request, actor, recorded, response={"designs": [item["design"] for item in found]})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return DesignFindResponse(run_id=None if run_id is None else str(run_id), designs=[LibraryFound(**item) for item in found])


@app.post(PAST_JOBS + "/find", response_model=PastJobsFindResponse)
def find_similar_past_jobs(asked: PastJobsFindRequest, actor: Actor, request: Request, response: Response) -> PastJobsFindResponse:
    """The requester's own closed jobs most like the engineer's words, a part map our reader made, or both (ADR-0222 amendment 3),
    best first, each with why, its setup as a starting point, what governed it in words and where the memory came from. Only a job
    an engineer closed as verified is read, and only its owner's (the signed-in email behind Access, the actor locally). No value of a
    past result is answered. None found is an answer: there is then no memory to start from. No model is called and nothing is
    computed (`past_jobs`). Recorded with its actor (ADR-0026) as the words and the map's kind and wall count, never its sizes, and
    the jobs found."""
    if asked.words is None and asked.part_map is None:
        raise HTTPException(status_code=422, detail="Give the engineer's words, a part map our reader made, or both")
    try:
        found = past_jobs.find_past_jobs(asked.words, asked.part_map, engine=_designs_engine(request), actor=actor,
                                         user_email=getattr(request.state, "user_email", None), limit=asked.limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    kind = asked.part_map.get("kind") if asked.part_map is not None else None
    recorded = DesignFindRecorded(words=asked.words, part_kind=kind.get("is") if isinstance(kind, dict) else None,
                                  part_walls=None if asked.part_map is None else len(asked.part_map["walls"]), limit=asked.limit)
    run_id = _record(request, actor, recorded, response={"jobs": [item["job"] for item in found]})
    if run_id is not None:
        response.headers[RUN_ID_HEADER] = str(run_id)
    return PastJobsFindResponse(run_id=None if run_id is None else str(run_id), jobs=[PastJobFound(**item) for item in found])


@app.get(DESIGNS + "/{design_id}", response_model=LibraryDesign)
def read_library_design(design_id: str, actor: Actor, request: Request) -> LibraryDesign:
    """One design of the library (ADR-0214) with its recipe, its named sizes and its usual setup: ours to everyone, a customer's to its
    owner; 404 for an id unknown or not theirs, alike."""
    try:
        found = design_library.design(design_id, engine=_designs_engine(request), actor=actor,
                                      user_email=getattr(request.state, "user_email", None))
    except SQLAlchemyError as exc:
        raise _database_error(exc) from exc
    if found is None:
        raise HTTPException(status_code=404, detail=f"No design {design_id} in the library")
    return LibraryDesign(**found)
