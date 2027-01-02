"""Explicit JSON contracts for forward and prescribed-curvature laminate analysis, and for coupon jobs."""

import base64
import binascii
import hashlib
import json
import math
import uuid
from typing import Annotated, Any, Literal, Self

from pydantic import (AfterValidator, BaseModel, ConfigDict, Discriminator, Field, FiniteFloat, PositiveFloat, PrivateAttr, SerializerFunctionWrapHandler, Tag,
                      field_validator, model_serializer, model_validator)

from anisotropy_engine.lamina import Lamina
from anisotropy_engine.library import LibraryMaterial, library_material
from anisotropy_engine.response import Loads
from anisotropy_engine.summary import FailureSummary, LaminateSummary
from anisotropy_engine.units import UNIT_SYSTEMS
from anisotropy_engine.repair import RepairChange, RepairSweep
from anisotropy_engine.wing.changes import PlyChange
from anisotropy_engine.wing.shape_changes import MAX_SHAPE_CHANGES as MAX_WING_SHAPE_CHANGES, WingShapeChange

from .message_text import gaps_shortened


# The most characters of what an engineer types to the model in one message: a sentence for the planner (ADR-0144 amendment 4), a message
# read into rows, a question of a result or of the FEA section. A problem stated whole, with its geometry, materials and load, runs to a few
# thousand; the model's answer is capped by each call's own output limit and the calls by the day's caps per person (ADR-0139).
MAX_MESSAGE = 6000
# Such a message as it is read: its length is counted as it was sent, then its long runs of spaces are shortened (ADR-0144 amendment 48).
Message = Annotated[str, Field(min_length=1, max_length=MAX_MESSAGE), AfterValidator(gaps_shortened)]


class Contract(BaseModel):
    """Reject unknown fields, non-finite numbers, and string/bool-to-number coercion."""

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class MaterialInput(Contract):
    """Explicit elastic constants and a caller-supplied citation, not a verified dataset."""

    E1_pa: PositiveFloat
    E2_pa: PositiveFloat
    G12_pa: PositiveFloat
    nu12: float
    source_reference: Annotated[str, Field(min_length=1, pattern=r"\S")]

    def to_engine(self) -> Lamina:
        """Map API field names to the engine's existing validated material model."""
        return Lamina(E1=self.E1_pa, E2=self.E2_pa, G12=self.G12_pa, nu12=self.nu12)

    @model_validator(mode="after")
    def validate_compliance(self) -> Self:
        """Reuse the engine's physical input check instead of copying its equation."""
        try:
            self.to_engine()
        except (OverflowError, ZeroDivisionError) as exc:
            raise ValueError("Elastic constants exceed the supported numerical range") from exc
        return self


class LibraryMaterialInput(Contract):
    """A dataset of the cited material library (ADR-0020); the engine resolves and cites it."""

    library_id: Annotated[str, Field(min_length=1, pattern=r"\S")]
    dataset_id: Annotated[str, Field(min_length=1, pattern=r"\S")] | None = None

    def resolve(self) -> LibraryMaterial:
        return library_material(self.library_id, self.dataset_id)

    def to_engine(self) -> Lamina:
        return self.resolve().lamina

    @model_validator(mode="after")
    def validate_dataset(self) -> Self:
        """Unknown ids and datasets without an elastic input set are request errors, not 500s."""
        self.resolve()  # raises ValueError with the library's own message
        return self


def _material_kind(value) -> str:
    """Route a request to one material form so validation errors name only that form's fields."""
    if isinstance(value, (MaterialInput, LibraryMaterialInput)):
        return "library" if isinstance(value, LibraryMaterialInput) else "explicit"
    return "library" if isinstance(value, dict) and "library_id" in value else "explicit"


MaterialChoice = Annotated[
    Annotated[MaterialInput, Tag("explicit")] | Annotated[LibraryMaterialInput, Tag("library")],
    Discriminator(_material_kind),
]


class CitedValueOutput(Contract):
    role: str
    key: str
    value: float
    unit: str
    source_value: float
    source_unit: str
    basis: str
    page: int
    printed_page: int | None
    reference_url: str


class MaterialProvenance(Contract):
    """Which library dataset the engine used and the citation of every value it took from it."""

    material_id: str
    name: str
    dataset_id: str
    dataset: str
    record_revision: str | None
    rights: str
    citation: str
    E1_pa: float
    E2_pa: float
    G12_pa: float
    nu12: float
    ply_thickness_m: float | None
    not_provided: list[str]
    values: list[CitedValueOutput]  # what the analysis used, then the density and fiber volume fraction the record states (ADR-0059)
    density_kg_per_m3: float | None = Field(default=None, description="The composite density the record states; null when it states none")
    fiber_volume_fraction: float | None = Field(default=None, description="A fraction; null when the record states none")

    @classmethod
    def of(cls, material: LibraryMaterial) -> "MaterialProvenance":
        return cls(material_id=material.material_id, name=material.name, dataset_id=material.dataset_id,
                   dataset=material.dataset, record_revision=material.record_revision, rights=material.rights,
                   citation=material.citation, E1_pa=material.lamina.E1, E2_pa=material.lamina.E2,
                   G12_pa=material.lamina.G12, nu12=material.lamina.nu12, ply_thickness_m=material.ply_thickness_m,
                   not_provided=list(material.not_provided),
                   values=[CitedValueOutput(**vars(v)) for v in material.values + material.extra_values],
                   density_kg_per_m3=material.density_kg_per_m3, fiber_volume_fraction=material.fiber_volume_fraction)


class CaseRequest(Contract):
    """A whole problem in the engine's case format, as a JSON object or as TOML text (ADR-0024).

    The format is the one the calculator and the validation cases use (engine/validation/README.md):
    units, one material or several, the laminate, exactly one applied form, and optional
    f12_star, [failure], [plate] with [buckling], and [expected]. The engine validates every
    field and rejects anything unknown or half filled, with the same messages as the calculator.
    """

    case: dict[str, Any] | None = None
    toml: Annotated[str, Field(min_length=1)] | None = None

    @model_validator(mode="after")
    def exactly_one_form(self) -> Self:
        if (self.case is None) == (self.toml is None):
            raise ValueError("Give exactly one of case (a JSON object) or toml (the case file text)")
        return self


class ComparisonOutput(Contract):
    """One expected value of the case next to the engine's, in the case's units."""

    key: str
    expected: float
    engine: float
    allowed: float
    agrees: bool


class CaseResponse(Contract):
    """Every result the case determines, in the case's units, keyed as engine/validation/README.md lists them.

    Values are numbers or nested lists. A ratio that is unbounded (an unstressed ply) is null,
    since JSON has no infinity. materials holds the library provenance of each material that
    came from the library, by the case's material name; typed materials are absent. run_id is
    the record of this run (ADR-0026); it is null only when recording is switched off.
    """

    run_id: str | None
    engine_version: str
    units: str
    title: str | None
    results: dict[str, Any]
    criteria: list[str]
    materials: dict[str, MaterialProvenance]
    comparison: list[ComparisonOutput] | None
    problems: list[str]


class RunSummary(Contract):
    """One line of a run listing (ADR-0026): enough to pick a run; GET /v1/runs/{run_id} has the rest."""

    run_id: str
    created_at: str
    actor: str
    endpoint: str
    status: str
    engine_version: str
    api_version: str
    git_commit: str | None
    inputs_sha256: str
    error: str | None
    user_email: str | None  # the signed-in email Cloudflare Access verified (ADR-0056); null with Access off

    @classmethod
    def of(cls, run) -> "RunSummary":
        return cls(run_id=str(run.id), created_at=run.created_at.isoformat(), actor=run.actor, endpoint=run.endpoint,
                   status=run.status, engine_version=run.engine_version, api_version=run.api_version,
                   git_commit=run.git_commit, inputs_sha256=run.inputs_sha256, error=run.error, user_email=run.user_email)


class RunOutput(Contract):
    """One run record as stored (ADR-0026).

    inputs is the request as received. response is the CaseResponse body as returned, without
    run_id, and is null for a rejected run; error is the rejection message and null otherwise.
    """

    run_id: str
    created_at: str
    actor: str
    endpoint: str
    status: str
    inputs: dict[str, Any]
    inputs_sha256: str
    engine_version: str
    api_version: str
    git_commit: str | None
    response: dict[str, Any] | None
    error: str | None
    supersedes_run_id: str | None
    llm_provider: str | None
    llm_model_version: str | None
    user_email: str | None

    @classmethod
    def of(cls, run) -> "RunOutput":
        return cls(run_id=str(run.id), created_at=run.created_at.isoformat(), actor=run.actor, endpoint=run.endpoint, status=run.status,
                   inputs=run.inputs, inputs_sha256=run.inputs_sha256, engine_version=run.engine_version,
                   api_version=run.api_version, git_commit=run.git_commit, response=run.response, error=run.error,
                   supersedes_run_id=None if run.supersedes_run_id is None else str(run.supersedes_run_id),
                   llm_provider=run.llm_provider, llm_model_version=run.llm_model_version, user_email=run.user_email)


class PlyInput(Contract):
    """Plies arrive bottom face first; angles are counterclockwise from x to fibers."""

    angle_deg: float
    thickness_m: PositiveFloat


class LoadInput(Contract):
    """Every component is required, including explicit zeros. All loads are per width."""

    Nx: float = Field(description="Axial force resultant, N/m")
    Ny: float = Field(description="Transverse force resultant, N/m")
    Nxy: float = Field(description="Shear force resultant, N/m")
    Mx: float = Field(description="Bending moment resultant, N*m/m")
    My: float = Field(description="Bending moment resultant, N*m/m")
    Mxy: float = Field(description="Twisting moment resultant, N*m/m")

    def to_engine(self) -> Loads:
        """Pass all six supplied components to the engine without adding defaults."""
        return Loads(**self.model_dump())


class AnalysisRequest(Contract):
    """SI_BASE means Pa, m, N/m and N*m/m; it is not the calculator's SI display scale."""

    unit_system: Literal["SI_BASE"]
    material: MaterialChoice
    plies: Annotated[list[PlyInput], Field(min_length=1)]
    loads: LoadInput


Vector3 = Annotated[list[FiniteFloat], Field(min_length=3, max_length=3)]
Matrix3 = Annotated[list[Vector3], Field(min_length=3, max_length=3)]


class CouplingOutput(Contract):
    """Which couplings the stack shows, each judged to the summary's relative tolerance."""

    extension_shear: bool = Field(description="A16 or A26 nonzero: an axial load shears the laminate")
    extension_bending: bool = Field(description="any B nonzero: an in-plane load bends it")
    bending_twisting: bool = Field(description="D16 or D26 nonzero: a bending moment twists it")


class LaminateSummaryOutput(Contract):
    """The stack described before any load (ADR-0059): counts, symmetry, kind, coupling and mass per area, in SI."""

    ply_count: int
    total_thickness_m: float
    symmetric: bool
    antisymmetric: bool
    balanced: bool
    kind: Literal["unidirectional", "cross-ply", "angle-ply", "quasi-isotropic", "general"]
    coupling: CouplingOutput
    relative_tolerance: float = Field(description="An entry counts as zero within this fraction of its matrix's largest entry")
    areal_mass_kg_per_m2: float | None = Field(description="Sum of density times thickness; null when a ply's material records no density")
    areal_mass_missing: str | None = Field(description="Why the areal mass is null, naming the plies without a density")

    @classmethod
    def of(cls, summary: LaminateSummary) -> "LaminateSummaryOutput":
        coupling = summary.coupling
        return cls(ply_count=int(summary.ply_count), total_thickness_m=float(summary.total_thickness_m),
                   symmetric=bool(summary.symmetric), antisymmetric=bool(summary.antisymmetric), balanced=bool(summary.balanced),
                   kind=summary.kind,
                   coupling=CouplingOutput(extension_shear=bool(coupling.extension_shear), extension_bending=bool(coupling.extension_bending),
                                           bending_twisting=bool(coupling.bending_twisting)),
                   relative_tolerance=float(summary.tolerance),
                   areal_mass_kg_per_m2=None if summary.areal_mass_kg_per_m2 is None else float(summary.areal_mass_kg_per_m2),
                   areal_mass_missing=summary.areal_mass_missing)


class CriterionOutput(Contract):
    """First-ply failure by one criterion under the request's loads, every load scaling together."""

    criterion: Literal["max_stress", "max_strain", "tsai_hill", "tsai_wu"]
    strength_ratio: float | None = Field(description="R, the factor on every load at which the first ply fails; null when no face reaches the criterion")
    ply: int = Field(description="The failing ply, 1 at the bottom face")
    angle_deg: float
    face: Literal["bottom", "top"]
    z_m: float = Field(description="z of the failing face, positive upward from the mid-plane")
    mode: str = Field(description="The governing maximum-stress or maximum-strain mode, or 'interactive' for Tsai-Hill and Tsai-Wu")
    failure_loads: LoadInput = Field(description="R times the request's loads, N/m and N*m/m")


class NotComputedOutput(Contract):
    criterion: Literal["max_stress", "max_strain", "tsai_hill", "tsai_wu"]
    reason: str


class FirstPlyFailureOutput(Contract):
    """First-ply failure under the request's loads by every criterion the inputs support (ADR-0059, ADR-0021).

    evaluated is false, with the reason, when every load is zero or a ply's material has no strengths. A criterion
    the inputs cannot support (maximum strain without strain limits, Tsai-Wu without f12_star) is listed under
    not_computed with the engine's message; nothing is assumed.
    """

    evaluated: bool
    reason: str | None
    criteria: list[CriterionOutput]
    not_computed: list[NotComputedOutput]

    @classmethod
    def of(cls, summary: FailureSummary) -> "FirstPlyFailureOutput":
        return cls(evaluated=bool(summary.evaluated), reason=summary.reason,
                   criteria=[CriterionOutput(criterion=r.criterion, strength_ratio=None if r.strength_ratio is None else float(r.strength_ratio),
                                             ply=int(r.ply_number), angle_deg=float(r.angle_deg), face=r.face, z_m=float(r.z_m), mode=r.mode,
                                             failure_loads=LoadInput(**{k: float(v) for k, v in r.failure_loads.model_dump().items()}))
                             for r in summary.results],
                   not_computed=[NotComputedOutput(criterion=n.criterion, reason=n.reason) for n in summary.not_computed])


class AnalysisResponse(Contract):
    """Engine results in base units, with the accepted inputs echoed for inspection.

    run_id is the record of this run (ADR-0026); it is null only when recording is switched off.
    """

    run_id: str | None = None
    engine_version: str
    inputs: AnalysisRequest
    A_N_per_m: Matrix3
    B_N: Matrix3
    D_N_m: Matrix3
    midplane_strain: Vector3 = Field(description="[epsilon_x, epsilon_y, gamma_xy]; engineering shear")
    curvature_per_m: Vector3 = Field(description="[kappa_x, kappa_y, kappa_xy], 1/m")
    material_provenance: MaterialProvenance | None = Field(default=None, description="Set when the material came from the library")
    summary: LaminateSummaryOutput | None = Field(default=None, description="The stack described before any load (ADR-0059)")
    first_ply_failure: FirstPlyFailureOutput | None = Field(default=None, description="First-ply failure under the request's loads (ADR-0059)")


class ForceInput(Contract):
    """Only known force resultants are accepted; moments are outputs of this operation."""

    Nx: float = Field(description="Axial force resultant, N/m")
    Ny: float = Field(description="Transverse force resultant, N/m")
    Nxy: float = Field(description="Shear force resultant, N/m")


class PrescribedCurvatureRequest(Contract):
    """Known forces and prescribed curvature; solve for all three moments and strains.

    Explicitly declaring bottom_to_top makes the caller responsible for resolving
    the stacking convention. Reversing the stack reverses flattening moment signs.
    """

    unit_system: Literal["SI_BASE"]
    stacking_order: Literal["bottom_to_top"]
    material: MaterialChoice
    plies: Annotated[list[PlyInput], Field(min_length=1)]
    forces: ForceInput
    prescribed_curvature_per_m: Vector3 = Field(
        description="[kappa_x, kappa_y, kappa_xy], 1/m, with engineering twist convention. Enter [0,0,0] to enforce flatness.",
    )


class VerificationResponse(Contract):
    """Forward-solve residuals and componentwise numerical tolerances, not validation against experiments."""

    passed: Literal[True]
    recovered_midplane_strain: Vector3
    recovered_curvature_per_m: Vector3
    strain_residual: Vector3
    curvature_residual_per_m: Vector3
    strain_allowed_error: Vector3
    curvature_allowed_error_per_m: Vector3


class PrescribedCurvatureResponse(Contract):
    """Required applied moment resultants, not the opposite reactions on a fixture.

    Axes x/y, engineering shear/twist, CCW angles from x to fibers, and bottom-first
    plies follow ADR-0004. No thermal/moisture effects or support/fixture design.
    """

    run_id: str | None = Field(default=None, description="The record of this run (ADR-0026); null only when recording is switched off")
    analysis_type: Literal["prescribed_curvature"]
    engine_version: str
    inputs: PrescribedCurvatureRequest
    material_provenance: MaterialProvenance | None = Field(default=None, description="Set when the material came from the library")
    A_N_per_m: Matrix3
    B_N: Matrix3
    D_N_m: Matrix3
    midplane_strain: Vector3
    moments_N_m_per_m: Vector3 = Field(description="Required [Mx, My, Mxy] applied to the laminate, N*m/m")
    verification: VerificationResponse


FORM_LIMIT_BYTES = 5_000_000  # a filled-in form is tens of kilobytes
UUID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"


VALUES_LIMIT_BYTES = 200_000  # a values object is a few kilobytes
SLICE_REPORT_LIMIT_BYTES = FORM_LIMIT_BYTES  # a solved slice with its elements is some hundreds of kilobytes


class CouponJobRequest(Contract):
    """Start a coupon job (ADR-0050): a filled-in input form, the coupon's values as the studio sends them (ADR-0051), or the name of
    a coupon that has its specs, and who runs it.

    The form travels as base64 with its file name; the values travel as one JSON object of the form's rows by field key. The run
    record keeps the input's name and SHA-256; the tool files the input itself in the coupon's team/<date>/ folder. The options are
    those of fea/tools/run_coupon.py.
    """

    form_name: Annotated[str, Field(pattern=r"^[^/\\:*?\"<>|\s-][^/\\:*?\"<>|]*\.xlsx$", max_length=120)] | None = None
    form_base64: str | None = None
    values: dict[str, Any] | None = None
    coupon: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$", max_length=80)] | None = None
    run_by: Annotated[str, Field(pattern=r"^[^\s-][^\r\n]*$", max_length=120)]
    replace: bool = False
    pdf: bool = True
    theory: bool = True
    # The workspace project the job is run for (ADR-0062 part 6): its row lists the job; unknown or not the requester's, it is ignored.
    project_id: Annotated[str, Field(pattern=UUID_PATTERN)] | None = None

    @model_validator(mode="after")
    def one_source(self) -> Self:
        given = self.form_name is not None or self.form_base64 is not None
        sources = sum((given, self.values is not None, self.coupon is not None))
        if sources != 1:
            raise ValueError("give a form (form_name and form_base64), the values, or a coupon: one of the three, not none and not several")
        if given and (self.form_name is None or self.form_base64 is None):
            raise ValueError("a form needs both form_name and form_base64")
        if self.coupon is not None and self.replace:
            raise ValueError("replace rewrites a coupon's specs from its input, so it needs a form or the values")
        if given:
            self.form_bytes()
        if self.values is not None:
            self.values_bytes()
        return self

    def values_bytes(self) -> bytes:
        """The values object as the file the tool reads: JSON with sorted keys, so the digest does not depend on the order sent."""
        if not self.values:
            raise ValueError("values must hold the form's rows by field key; the object is empty")
        content = json.dumps(self.values, sort_keys=True, ensure_ascii=False, indent=1).encode("utf-8")
        if len(content) > VALUES_LIMIT_BYTES:
            raise ValueError(f"the values are {len(content)} bytes; the form's rows are far below {VALUES_LIMIT_BYTES}")
        return content

    def form_bytes(self) -> bytes:
        try:
            content = base64.b64decode(self.form_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"form_base64 is not base64: {exc}") from None
        if len(content) > FORM_LIMIT_BYTES:
            raise ValueError(f"the form is {len(content)} bytes; a filled-in form is far below {FORM_LIMIT_BYTES}")
        if not content.startswith(b"PK"):
            raise ValueError("form_base64 is not an .xlsx file (an .xlsx file starts with PK)")
        return content

    def recorded_inputs(self) -> dict[str, Any]:
        """What the run record keeps of the request: the input's digest, never the team's constants."""
        if self.coupon is not None:
            source: dict[str, Any] = {"coupon": self.coupon}
        elif self.values is not None:
            source = {"values": {"sha256": hashlib.sha256(self.values_bytes()).hexdigest(), "form_version": str(self.values.get("form_version", ""))}}
        else:
            source = {"form": {"name": self.form_name, "sha256": hashlib.sha256(self.form_bytes()).hexdigest()}}
        return {**source, "run_by": self.run_by, "replace": self.replace, "pdf": self.pdf, "theory": self.theory,
                **({"project_id": self.project_id} if self.project_id is not None else {})}

    def options(self) -> list[str]:
        """The tool's options for this request."""
        return ["--run-by", self.run_by, *(["--replace"] if self.replace else []), *([] if self.pdf else ["--no-pdf"]),
                *([] if self.theory else ["--no-theory"])]


class JobAnswer(Contract):
    """A done run's answer in a few values (ADR-0109), as the fea package wrote it: on the gauge section or the whole model, by the
    criterion that governs, whether a ply fails at the applied loading, the factor on that loading at first-ply failure, and the ply.
    `followed` marks a plate solved with nonlinear geometry (ADR-0142): its factor is one over the failure index at the applied loading
    and no multiple of it. `not_known` marks an open-hole coupon whose answer is not known from its mesh (ADR-0030 amendments 12 and 13):
    its hole's rows did not settle the answer within the element limit, or its laminate peaks past what its rows are measured for."""

    basis: Literal["gauge", "whole"]
    criterion: str
    fails: bool
    factor: float
    ply: int
    angle: float
    face: str | None = None
    followed: bool = False
    not_known: bool = False


class QACheckOutput(Contract):
    """One quality check of a run (ADR-0137): its layer, id and rule version, its verdict, its label and message as a customer reads
    them, what it measured, and the decision record or clause behind it."""

    layer: Literal["data", "physics", "fea", "output", "software"]
    check: str
    version: int
    verdict: Literal["pass", "warn", "block"]
    label: str
    message: str
    evidence: dict[str, Any]
    basis: str


class QARecordOutput(Contract):
    """A run's QA record (ADR-0137): its checks in the run's order, their counts by verdict and the run's verdict, which follows from
    them alone: `blocked` when one blocks, `needs engineer` when one warns, `ready` when all pass, `unchecked` when there are none."""

    job_id: str
    verdict: Literal["blocked", "needs engineer", "ready", "unchecked"]
    counts: dict[str, int]
    checks: list[QACheckOutput]


class CouponJobOutput(Contract):
    """A coupon job as it stands (ADR-0050). `outputs` are paths from the repository root, by key: the files made so far while it
    runs (ADR-0051), every file once it is done; `stage` is the step the tool is at and `stages_done` the steps behind it;
    `run_id` names the job's receipt once it has ended (null while it runs, or when recording is switched off). With the job queue
    (ADR-0056 amendment 3) a job is `queued` until a solver takes it up, its message saying what it waits for. `result` is the
    result's one line as soon as the solve and the CalculiX record are done, while the job still draws and builds the package
    (ADR-0064); `documents` is then "building", and once the job is done "written" or what is missing and why."""

    job_id: str
    state: Literal["queued", "running", "done", "stopped", "refused"]
    actor: str
    started_at: str
    finished_at: str | None
    coupon: str | None
    attempt: str | None
    message: str | None
    stage: str | None
    stages_done: list[str]
    stages: list[str]
    outputs: dict[str, str]
    run_id: str | None
    log_tail: list[str]
    user_email: str | None = None  # the signed-in email of the request that started it (ADR-0056); null with Access off
    project_id: str | None = None  # the workspace project it was started for (ADR-0062 part 6)
    result: str | None = None
    documents: str | None = None
    claimed_at: str | None = None  # when a solver took the queued job up (ADR-0056 amendment 6)
    timings: dict[str, float] = {}  # the seconds of each stage of the tool and of the solver's phases around it, as far as the job got
    answer: JobAnswer | None = None  # a done run's answer in a few values, for the list of past analyses (ADR-0109); null when it kept none
    # the report asked for after the run (ADR-0064 amendment 3): "writing" while its PDF is typeset, "failed" when the last try did not
    # write it, null otherwise; once written it is the output `document`
    report: Literal["writing", "failed"] | None = None

    @classmethod
    def of(cls, job) -> "CouponJobOutput":
        outcome = job.outcome or {}
        progress = job.progress() or {}
        outputs = outcome.get("outputs") if outcome else progress.get("outputs", {})
        if outcome:
            result = (outcome.get("result") or outcome.get("message")) if outcome.get("status") == "done" else None
            documents = outcome.get("documents")
        else:
            result = progress.get("result")
            documents = None if result is None else "building"
        return cls(job_id=str(job.id), state=job.state, actor=job.actor, started_at=job.started_at.isoformat(), user_email=job.user_email,
                   finished_at=None if job.finished_at is None else job.finished_at.isoformat(), coupon=outcome.get("coupon") or progress.get("coupon"),
                   attempt=outcome.get("attempt") or progress.get("attempt"), message=outcome.get("message") if outcome else (result or progress.get("message")),
                   result=result, documents=documents,
                   stage=progress.get("stage"),
                   stages_done=list(progress.get("done", [])), stages=list(progress.get("stages", [])), outputs=outputs or {},
                   run_id=None if job.run_id is None else str(job.run_id), log_tail=job.log_tail(),
                   project_id=None if getattr(job, "project_id", None) is None else str(job.project_id),
                   claimed_at=None if getattr(job, "claimed_at", None) is None else job.claimed_at.isoformat(),
                   timings=job.all_timings() if hasattr(job, "all_timings") else {},
                   answer=job.answer() if hasattr(job, "answer") else None, report=getattr(job, "report", None))


class CouponCheckReceipt(Contract):
    """What the run record keeps of a check: the values' digest and version, never the rows (the team's own constants stay with the coupon)."""

    values: dict[str, str | int]
    project_id: str | None = None


class CouponCheckRequest(Contract):
    """The studio's setup check (ADR-0051): the form's rows as one JSON object, judged without a run; `project_id` names the workspace
    project to write the derived designation back to (ADR-0062 part 6)."""

    values: dict[str, Any]
    project_id: Annotated[str, Field(pattern=UUID_PATTERN)] | None = None

    @model_validator(mode="after")
    def not_empty(self) -> Self:
        if not self.values:
            raise ValueError("values must hold the form's rows by field key; the object is empty")
        return self

    def values_bytes(self) -> bytes:
        content = json.dumps(self.values, sort_keys=True, ensure_ascii=False, indent=1).encode("utf-8")
        if len(content) > VALUES_LIMIT_BYTES:
            raise ValueError(f"the values are {len(content)} bytes; the form's rows are far below {VALUES_LIMIT_BYTES}")
        return content

    def receipt(self) -> CouponCheckReceipt:
        return CouponCheckReceipt(values={"sha256": hashlib.sha256(self.values_bytes()).hexdigest(),
                                          "form_version": str(self.values.get("form_version", "")), "rows": len(self.values)},
                                  **({"project_id": self.project_id} if self.project_id is not None else {}))


# What a model is written as on request: a file for the engineer's own solver (ADR-0129), or `step`, its shape as a STEP file for a CAD
# program (ADR-0146).
ModelProgram = Literal["abaqus", "ansys", "step"]


class CouponModelReceipt(Contract):
    """What the run record keeps of a model written as a file (ADR-0129): the values' digest and version, and the program asked for."""

    values: dict[str, str | int]
    program: str
    project_id: str | None = None


class CouponCheckResponse(Contract):
    """What the check found: the checklist as fea/src/anisotropy_fea/checks.py writes it, and the model to draw when the inputs build
    one. Recorded as a run, since it reaches the engine (ADR-0026)."""

    run_id: str | None
    state: Literal["ready", "blocked"]
    designation: str | None
    checklist: dict[str, Any]
    preview: dict[str, Any] | None


class LiveSolveResponse(Contract):
    """The live solve (ADR-0086): the setup check and, when nothing blocks, our kernel's fields with the answer (ADR-0085) and their
    explanation, as the fea package wrote them; a preview, with no mesh study and no CalculiX. `fields`, `explanation` and `preview` are
    null when nothing was solved or drawn. `seconds` is the API's, from the request to the files read; `timings` the tool's stages."""

    run_id: str | None
    state: str
    designation: str | None
    solver: str
    warm: bool
    seconds: float
    timings: dict[str, float]
    checklist: dict[str, Any]
    preview: dict[str, Any] | None
    fields: dict[str, Any] | None
    explanation: dict[str, Any] | None


ModelUnits = Literal["mm-MPa", "m-Pa", "in-psi", "in-ksi"]  # the systems a model may be stated in (fea/src/anisotropy_fea/units.py)


class ImportedModelReceipt(Contract):
    """What the run record keeps of a model brought in as a deck (ADR-0105): its name, its size and digest and the units stated,
    never the deck."""

    name: str
    units: ModelUnits
    bytes: int
    sha256: str


class ImportedModelResponse(Contract):
    """A model brought in as an Abaqus deck (ADR-0105), as the fea package answered it. `state` is `refused` (outside what the reader
    takes, or the units; `problem` says why and on which line), `read` (taken, but our kernel could not solve it as it stands;
    `problem` says why) or `solved`. `reading` is what the reader took and skipped; `preview` the model to draw; `fields` and
    `explanation` the kernel's answer (ADR-0085), a preview with no mesh study and no CalculiX. `pull`, where the model's plies
    soften by fracture energies and a boundary moves it: the model followed to failure, as a part's answer holds a pull (its
    `progressive`, its check of the largest force, each section's plies and the units to show it in), and the fields are then the
    model's at the whole move with no ply failed (amendment 9). Nothing of the deck is kept."""

    run_id: str | None
    state: Literal["refused", "read", "solved"]
    name: str
    units: str
    solver: str
    warm: bool
    seconds: float
    timings: dict[str, float]
    problem: dict[str, Any] | None
    reading: dict[str, Any] | None
    preview: dict[str, Any] | None
    fields: dict[str, Any] | None
    explanation: dict[str, Any] | None
    pull: dict[str, Any] | None = None


class TowTestRequest(CouponCheckRequest):
    """A fibre tow record under ASTM D4018 (ADR-0074): the tow test's rows and its specimens as one JSON object, the way the studio states
    them; `test` is "fibre tow tension". The record keeps the values' digest, as a check does, never the rows."""


class TowTestResponse(Contract):
    """What the tow record gives: its checklist as fea/src/anisotropy_fea/tow_test.py writes it and, when nothing blocks, the result: the
    fibre's area, each specimen's strength and chord modulus, their statistics, the planning loads and, under the standard, each clause
    judged. Every number is the engine's (anisotropy_engine.tow). Recorded as a run (ADR-0026)."""

    run_id: str | None
    state: Literal["ready", "blocked"]
    checklist: dict[str, Any]
    result: dict[str, Any] | None


class ExplainRequest(Contract):
    """What to explain of a job (ADR-0052): the setup, from the attempt's checklist, or the result, from the solve's fact sheet."""

    kind: Literal["setup", "result"]


class ExplainReceipt(Contract):
    """What the run record keeps of an explanation: the job, the kind and the digest of the facts the writer saw; when a model may write
    it, the digest of all it is asked, by which the same question asked again finds the answer kept (ADR-0052 amendment 3)."""

    job_id: str
    kind: str
    facts_sha256: str
    asked_sha256: str | None = None


class ExplainResponse(Contract):
    """An explanation (ADR-0052): the prose, who wrote it (`template`, or the provider's name with its model), and when the model's draft
    was withheld by the number guard or the model did not answer, why; the template's prose stands in both cases."""

    run_id: str | None
    job_id: str
    kind: str
    writer: str
    model: str | None
    prose: list[str]
    withheld: bool
    reason: str | None
    facts: dict[str, Any]


# The kinds of place a stored result is read at (ADR-0181), as `anisotropy_fea.places.value_at` takes them, and the keys beside them.
PLACE_KINDS = ("point", "line", "from_hole", "hole_edge", "concentration")
PLACE_KEYS = frozenset({*PLACE_KINDS, "through", "at", "radii", "angles_deg", "unit"})
MAX_PLACE_CHARACTERS = 4000  # a place written out as JSON: a few points, a list of distances or angles
MAX_PLACE_POINTS = 64  # distances along a line, radii out from a hole or angles on its edge, in one request


class PlaceRequest(Contract):
    """A place on a coupon job's result and the quantity to read there (ADR-0181), as `anisotropy_fea.places.value_at` takes them. The
    place is one of a point (`point`: [x, y], "centre", {"node": label}, {"element": label} or {"middle_of": set}), points along a line
    (`line` with `at`), points out from a hole (`from_hole` with `radii`), its edge (`hole_edge` with `angles_deg`) or the concentration
    factor at it (`concentration`), with a height through the laminate (`through`) where the quantity is a ply's. The fea package reads
    the rest and refuses, in words, what the result cannot answer."""

    place: dict[str, Any]
    quantity: Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_]+$")]

    @field_validator("place")
    @classmethod
    def _one_kind(cls, place: dict[str, Any]) -> dict[str, Any]:
        kinds = [key for key in PLACE_KINDS if key in place]
        if len(kinds) != 1:
            raise ValueError(f"a place is one of {', '.join(PLACE_KINDS)}; this one names {', '.join(kinds) or 'none'}")
        if unknown := sorted(set(place) - PLACE_KEYS):
            raise ValueError(f"a place has no key {', '.join(map(repr, unknown))}; its keys are {', '.join(sorted(PLACE_KEYS))}")
        if len(json.dumps(place)) > MAX_PLACE_CHARACTERS:
            raise ValueError(f"a place is at most {MAX_PLACE_CHARACTERS} characters written out")
        for key in ("at", "radii", "angles_deg"):
            if key in place and (not isinstance(place[key], list) or len(place[key]) > MAX_PLACE_POINTS):
                raise ValueError(f"{key} is a list of at most {MAX_PLACE_POINTS} numbers")
        return place


class PlaceElement(Contract):
    """An element a value was read from: its label, its centroid, and how far that lies from the point asked for."""

    element: str
    centroid: list[float]
    centroid_from_point: float | None = None


class PlaceAnswer(Contract):
    """One value read at a place (ADR-0181): the quantity and its words, the value (None at an interface of two plies, whose two faces
    are `values`), its unit, the place in words, the elements it was read from, how far off the model a point lies (`off`), the ply
    and face, the axes, the method in words, the elements' or faces' own values when the value is their mean, and the frame x and y
    are in."""

    quantity: str
    words: str
    value: float | None
    unit: str
    place: str
    elements: list[PlaceElement]
    method: str
    frame: str
    off: float | None = None
    ply: str | None = None
    axes: str | None = None
    values: list[float] | None = None


class PlaceResponse(Contract):
    """A coupon job's result read at a place (ADR-0181): the answers in the order the place lists its points, or the reason the result
    cannot answer (`refused`) with no answers. Nothing is solved again."""

    job_id: str
    quantity: str
    answers: list[PlaceAnswer]
    refused: str | None = None


class Quantity(Contract):
    """A value with the unit it was typed in (ADR-0060). The engine converts it with its unit table; the browser never does."""

    value: FiniteFloat
    unit: Annotated[str, Field(min_length=1, pattern=r"\S")]


class OwnMaterial(Contract):
    """Elastic constants typed by the engineer, each with its unit, and the five strengths together or none (ADR-0003)."""

    name: Annotated[str, Field(min_length=1, pattern=r"\S")]
    E1: Quantity
    E2: Quantity
    G12: Quantity
    nu12: FiniteFloat
    F1t: Quantity | None = None
    F1c: Quantity | None = None
    F2t: Quantity | None = None
    F2c: Quantity | None = None
    F6: Quantity | None = None
    source: Annotated[str, Field(min_length=1, pattern=r"\S")] | None = Field(default=None, description="Where the numbers come from, when stated")
    strain_limits: Literal["from-strengths"] | None = Field(
        default=None, description="Ask for maximum strain with limits derived from the strengths (strength divided by modulus, linear to failure, ADR-0021)")
    alpha1: Quantity | None = Field(default=None, description="Thermal expansion along the fibres, with its unit (1/degC, 1/K, 1/degF or their 1e-6 forms)")
    alpha2: Quantity | None = Field(default=None, description="Thermal expansion across the fibres; alpha1 and alpha2 come together or not at all")

    @model_validator(mode="after")
    def _alphas_together(self) -> Self:
        if (self.alpha1 is None) != (self.alpha2 is None):
            raise ValueError("give alpha1 and alpha2 together, or neither")
        return self

    @model_validator(mode="after")
    def all_five_strengths_or_none(self) -> Self:
        given = [name for name in ("F1t", "F1c", "F2t", "F2c", "F6") if getattr(self, name) is not None]
        if given and len(given) != 5:
            raise ValueError(f"give all five strengths (F1t, F1c, F2t, F2c, F6) or none; got {', '.join(given)}")
        if self.strain_limits is not None and not given:
            raise ValueError('strain_limits = "from-strengths" needs all five strengths (F1t, F1c, F2t, F2c, F6)')
        return self


class LibraryChoice(Contract):
    """A material of the cited library by its id, and a dataset when not the primary one (ADR-0020)."""

    library: Annotated[str, Field(min_length=1, pattern=r"\S")]
    dataset: Annotated[str, Field(min_length=1, pattern=r"\S")] | None = None
    strain_limits: Literal["from-strengths"] | None = Field(
        default=None, description="Ask for maximum strain with limits derived from the dataset's strengths (ADR-0021)")


def _problem_material_kind(value) -> str:
    if isinstance(value, (OwnMaterial, LibraryChoice)):
        return "library" if isinstance(value, LibraryChoice) else "own"
    return "library" if isinstance(value, dict) and "library" in value else "own"


ProblemMaterial = Annotated[
    Annotated[OwnMaterial, Tag("own")] | Annotated[LibraryChoice, Tag("library")],
    Discriminator(_problem_material_kind),
]


class ProblemLoads(Contract):
    """The six resultants per unit width, each with its unit; every one is required, zeros stated (ADR-0003)."""

    Nx: Quantity
    Ny: Quantity
    Nxy: Quantity
    Mx: Quantity
    My: Quantity
    Mxy: Quantity


ReportUnits = Literal["SI", "mm-MPa", "US", "psi"]
assert set(ReportUnits.__args__) == set(UNIT_SYSTEMS), "the reporting systems are the engine's"  # noqa: S101


class LaminateProblem(Contract):
    """A laminate problem as the chat states it (ADR-0060): the material, the stack as angles from the bottom face up (ADR-0004),
    one ply thickness unless the library dataset records it, the six loads, Tsai-Wu's f12* when wanted, and the units to report in.
    Every value carries its own unit; the API converts it with the engine's table and solves the case the engine's runner solves."""

    title: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    material: ProblemMaterial
    layup: Annotated[list[FiniteFloat], Field(min_length=1, max_length=64)] = Field(description="Ply angles in degrees, bottom face first")
    layup_notation: Annotated[str, Field(min_length=1, max_length=120)] | None = Field(default=None, description="The notation typed, for the record")
    ply_thickness: Quantity | None = None
    loads: ProblemLoads
    f12_star: FiniteFloat | None = None
    delta_T: Quantity | None = Field(default=None, description="A uniform temperature change, with its unit (degC, K or degF); the material "
                                     "needs alpha1 and alpha2. With loads, it is held and the loads scale to failure; alone, it scales itself")
    report_units: ReportUnits


class LaminateAnswer(Contract):
    """Everything the case determines, in the reporting system's units, with the stack described, the material cited when it came
    from the library, and the explanation (ADR-0052: the template's sentences, or a model's rewording with every number checked).

    `case` is the case the engine solved, every input in the reporting units, for inspection. `results` is keyed as
    engine/validation/README.md lists the case runner's results. run_id is the record of this run (ADR-0026); null only when
    recording is switched off."""

    run_id: str | None
    engine_version: str
    report_units: ReportUnits
    units: dict[str, str] = Field(description="The unit of each reported kind: modulus, stress, length, N, M, kappa, A, B, D, areal_mass")
    case: dict[str, Any]
    results: dict[str, Any]
    criteria: list[str]
    summary: LaminateSummaryOutput
    material: MaterialProvenance | None
    writer: str
    model: str | None
    prose: list[str]
    withheld: bool
    reason: str | None
    facts: dict[str, Any]
    checks: list[dict[str, str]] = Field(default_factory=list, description=(
        "The answer's own checks (ADR-0210), each {name, verdict: pass|warn|fail|not run, says}: the values' span, the fibre axes, the "
        "strengths, the first ply, the failure mode, whether the criteria agree, and whether the load runs along any fibre"))
    situations: list[str] = Field(default_factory=list, description="The situations the checks find, which the agents' skills load on")
    skills: list[dict[str, str]] = Field(default_factory=list, description=(
        "The agents' skills that load on those situations, each {name, when, says}: the rule to read the answer by and what to say"))


Key = Annotated[str, Field(min_length=1, max_length=48, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")]
ShortText = Annotated[str, Field(min_length=1, max_length=200)]
Dimension = Literal["pressure", "length", "force_per_length", "moment_per_length", "temperature_change", "expansion"]
CouponUnit = Literal["m", "cm", "mm", "in", "N", "kN", "lbf", "kip", "Pa", "kPa", "MPa", "GPa", "psi", "ksi", "Msi"]


class OfferedChoice(Contract):
    value: ShortText
    label: ShortText


class OfferedRow(Contract):
    """A row the page offers a message to fill (ADR-0088): a number, a list of numbers, a choice, a notation or a ply's angle. A coupon's
    number names the unit it is stated in, and a value written in another unit of the same system is converted to it; a laminate's number
    names the dimension of its units, and the value keeps the unit written (the engine converts, ADR-0060). A pure number names neither. A
    list of numbers (`numbers`, a ply thickness per ply row) is a coupon's number item by item (amendment 4). An angle is in degrees, from
    -90 to 90 (ADR-0121 amendment 5). `takes` says to the model what the row takes beyond one value of its kind; the card shows the label
    alone (amendment 4). A `positive` row takes an amount whose direction the test sets, a coupon's force or travel (amendment 5)."""

    key: Key
    label: ShortText
    kind: Literal["number", "numbers", "choice", "notation", "angle"]
    unit: CouponUnit | None = None
    dimension: Dimension | None = None
    choices: Annotated[list[OfferedChoice], Field(min_length=1, max_length=120)] | None = None
    takes: ShortText | None = None
    positive: Literal[True] | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.positive and self.kind not in ("number", "numbers"):
            raise ValueError(f"{self.key}: only a number or a list of numbers takes a positive amount")
        if self.kind == "choice" and not self.choices:
            raise ValueError(f"{self.key}: a choice row lists its choices")
        if self.kind != "choice" and self.choices is not None:
            raise ValueError(f"{self.key}: only a choice row lists choices")
        if self.kind not in ("number", "numbers") and (self.unit or self.dimension):
            raise ValueError(f"{self.key}: only a number or a list of numbers carries a unit")
        if self.kind == "numbers" and self.dimension:
            raise ValueError(f"{self.key}: a list of numbers is a coupon's, stated in its row's unit")
        if self.unit and self.dimension:
            raise ValueError(f"{self.key}: a row names its unit (a coupon) or its dimension (a laminate), not both")
        return self


class OfferedCondition(Contract):
    id: Key
    title: ShortText
    detail: Annotated[str, Field(max_length=400)] = ""


PlateRegion = Literal["Edge-Bottom", "Edge-Top", "Edge-Left", "Edge-Right", "Hole", "Face", "Tab-Bottom", "Tab-Top"]
PLATE_REGION_KINDS: dict[str, str] = {"Edge-Bottom": "edge", "Edge-Top": "edge", "Edge-Left": "edge", "Edge-Right": "edge", "Hole": "edge",
                                      "Face": "area", "Tab-Bottom": "area", "Tab-Top": "area"}


class OfferedRegion(Contract):
    name: PlateRegion
    kind: Literal["edge", "area"]


class PlateOffer(Contract):
    """A plate's regions offered to a message (ADR-0101): the plate's own named regions (never a box the engineer drew and named), those
    the clicked element belongs to, the units a force and a pressure are stated in, and which regions are already held and loaded."""

    regions: Annotated[list[OfferedRegion], Field(min_length=1, max_length=8)]
    here: Annotated[list[PlateRegion], Field(max_length=8)] = []
    force_unit: Literal["N", "lbf"]
    stress_unit: Literal["MPa", "Pa", "psi", "ksi"]  # each model system's own (fea units: mm-MPa, m-Pa, in-psi, in-ksi; ADR-0101 am. 13)
    held: Annotated[list[PlateRegion], Field(max_length=8)] = []
    loaded: Annotated[list[PlateRegion], Field(max_length=8)] = []

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        names = [region.name for region in self.regions]
        if len(set(names)) != len(names):
            raise ValueError("each region is offered once")
        for region in self.regions:
            if PLATE_REGION_KINDS[region.name] != region.kind:
                raise ValueError(f"{region.name} is an {PLATE_REGION_KINDS[region.name]}, not an {region.kind}")
        for name in self.here:
            if name not in names:
                raise ValueError(f"{name} is clicked and not offered: a clicked region is one of those on offer")
        if (self.force_unit == "N") != (self.stress_unit in ("MPa", "Pa")):
            raise ValueError("a plate's force and pressure are stated in one system: N with MPa or Pa, or lbf with psi or ksi")
        return self


class ProposalRequest(Contract):
    """A message to read into rows (ADR-0088): the product, the message, the rows and conditions on offer, and the rows already filled.
    The model sees these, with every name, note and source taken out (R-11); never a file, a deck or a result. A plate adds its regions
    and the place clicked (ADR-0101)."""

    product: Literal["coupon", "laminate"]
    message: Message
    rows: Annotated[list[OfferedRow], Field(min_length=1, max_length=200)]
    conditions: Annotated[list[OfferedCondition], Field(max_length=20)] = []
    form: Annotated[dict[str, Annotated[str, Field(max_length=400)]], Field(max_length=400)] = {}
    plate: PlateOffer | None = None
    # the chat's own question this message answers, as the page showed it (ADR-0088 amendment 9): what a bare value is for
    asked: Annotated[str, Field(min_length=1, max_length=400)] | None = None

    @model_validator(mode="after")
    def _distinct(self) -> Self:
        keys = [row.key for row in self.rows]
        if self.plate is not None and self.product != "coupon":
            raise ValueError("only a coupon's message offers a plate's regions")
        if len(set(keys)) != len(keys):
            raise ValueError("each row is offered once")
        return self


class Proposal(Contract):
    """A value the engineer wrote, for a row the page offered: as the row takes it (`value`, `unit`), as written, and the words it came from;
    `across` is the width a load written per unit of width was multiplied by (amendment 8); `over_plies` the plies a total thickness was
    split over and `from_axis` the axis angles written from another axis than the page's were counted from (amendment 9)."""

    key: str
    label: str
    value: str
    unit: str | None
    written_value: str
    written_unit: str | None
    quote: str
    # a force written per unit of width, kept as the total: the width it was multiplied by, with its unit (ADR-0088 amendment 8)
    across: str | None = None
    # a laminate's total thickness split over its plies: the count of plies (ADR-0088 amendment 9)
    over_plies: int | None = None
    # ply angles written counted from x, turned into the page's count from y (ADR-0088 amendment 9)
    from_axis: Literal["x"] | None = None


class ConditionProposal(Contract):
    id: str
    title: str
    quote: str


class DroppedProposal(Contract):
    key: str
    reason: str


class SupportProposal(Contract):
    """A support the engineer's words or click hold (ADR-0101): the region and the plate's directions it holds, 1 to 6."""

    region: PlateRegion
    dofs: list[int]
    quote: str


class LoadProposal(Contract):
    """A load the engineer's words or click hold (ADR-0101): a force along a direction (1 to 3), the total over the region, or a pressure
    on an area; the value as the plate takes it, signed, and as written. `sense` says a force was stated as tension or compression, so
    its direction and sign came from the edge. `distribution` is "sine" for a pressure spread as a double half-sine, the value the one
    at the area's middle (ADR-0101 amendment 5); a uniform pressure leaves it out. `working` says how a load per length became the total over its edge
    (amendment 20); a load given as a total leaves it out."""

    region: PlateRegion
    kind: Literal["force", "pressure"]
    dof: int | None
    value: str
    unit: str
    written_value: str
    written_unit: str | None
    sense: Literal["tension", "compression", "as_signed"] | None
    quote: str
    distribution: Literal["sine"] | None = None
    working: str | None = None


class FactorStated(Contract):
    """A factor of safety a message about a scarf states, for the page's record of all of them (ADR-0243 amendment 6)."""

    value: float | None  # none where the words give no number, or leave open what it comes to
    at: list[str]  # the values of the scarf it is in, by path; none where it is not counted
    compared: bool  # in a comparison alone, in its own row
    repeats: bool = False  # no factor of its own: words that may ask for the one listed before it more than once, "1.5 each for heat and for the fitting"

    @model_serializer(mode="wrap")
    def _only_a_repeat_says_so(self, handler: Any) -> dict[str, Any]:
        return {key: value for key, value in handler(self).items() if value or key != "repeats"}


class UnreadPart(Contract):
    """Words of the message the model proposed nothing for, and why, by name (ADR-0088 amendment 1). The words are the engineer's own."""

    quote: str
    reason: Literal["not_offered", "no_value", "refers_back", "not_read", "past_job", "not_planned", "check_values", "not_used", "held_already", "no_factor", "factor_stated", "fracture_energy", "no_strengths"]
    settled_by: Literal["factor"] | float | None = None  # for no_factor: this very factor of safety stated later, or any one; None, only the whole joint stated anew
    needs: dict[str, list[float]] | None = None  # what the scarf's values have to be for the number to be used (ADR-0243 amendment 6)
    factor: FactorStated | None = None  # with `factor_stated` alone: what it comes to and where it is counted

    @model_serializer(mode="wrap")
    def _only_what_is_told(self, handler: Any) -> dict[str, Any]:
        """No `needs`, no `factor` and no `settled_by` where none is told, so every other plan's words stay as they were."""
        return {key: value for key, value in handler(self).items() if value is not None or key not in ("needs", "factor", "settled_by")}


class ProposalResponse(Contract):
    """What the model read and the source guard kept (ADR-0088), for the engineer to tick; nothing here has entered the problem. `writer` is
    `template` when no model read the message, with the reason when one was asked; the page then reads it with its own patterns."""

    run_id: str | None
    writer: str
    model: str | None
    proposals: list[Proposal]
    conditions: list[ConditionProposal]
    question: str | None
    dropped: list[DroppedProposal]
    reason: str | None
    unread: list[UnreadPart] = []
    supports: list[SupportProposal] = []
    loads: list[LoadProposal] = []


ResultQuantity = Literal["S11", "S22", "S12", "Mises", "Tresca", "Max. Principal", "Mid. Principal", "Min. Principal", "Pressure", "E11", "E22", "E12",
                         "S13", "S23", "SX", "SY", "SXY", "SXZ", "SYZ"]


class OfferedPly(Contract):
    ply: Annotated[int, Field(ge=1, le=200)]
    angle: Annotated[float, Field(ge=-360, le=360)]


class ResultQuestionRequest(Contract):
    """A message to read as a question about a result (ADR-0100): the message and what it may name, the quantities of the page's probe
    table, the plies from the bottom face with their angles, whether the model has a gauge section, and whether an element is clicked.
    The model sees these and never a result, a file, a name or a note (R-11)."""

    message: Message
    quantities: Annotated[list[ResultQuantity], Field(min_length=1, max_length=19)]
    plies: Annotated[list[OfferedPly], Field(min_length=1, max_length=200)]
    gauge: bool
    picked: bool
    hole: bool = False  # the model has one hole, so a value may be asked on its edge, out from it, or its concentration (ADR-0181 amendment 1)

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if len(set(self.quantities)) != len(self.quantities):
            raise ValueError("each quantity is offered once")
        if [p.ply for p in self.plies] != list(range(1, len(self.plies) + 1)):
            raise ValueError("the plies are numbered from 1, bottom face first")
        return self


class ResultRequest(Contract):
    """What a message asks of the results, as the guard kept it: names from the offer and whole numbers, no value of a result. `values`
    reads the quantities at an element (its number, or the clicked one when `here`); `extreme` finds where they are largest, smallest or
    largest in magnitude over a region. Empty `plies` is every ply. `failure` (ADR-0100 amendment 1) asks which ply fails first or whether
    the coupon fails: it names nothing, and the page answers with the first-ply failure the package wrote. `place` (ADR-0181 amendment 1)
    asks for a value at a place named in words: `place` and `quantity` are the fea package's own (`anisotropy_fea.places`), which the page
    sends to `POST /v1/coupon-jobs/{job_id}/at`."""

    kind: Literal["values", "extreme", "failure", "place"]
    quantities: list[ResultQuantity]
    plies: list[int]
    element: int | None
    here: bool
    sense: Literal["largest", "smallest", "magnitude"] | None
    region: Literal["default", "gauge", "whole"]
    place: dict[str, Any] | None = None
    quantity: str | None = None


class ResultQuestionResponse(Contract):
    """The model's reading of a question about a result, as the guard kept it (ADR-0100); the page looks the values up. `request` is null
    when the message asks nothing of the results or the reading did not stand (`dropped` says why); `writer` is `template` when no model
    read the message, with the reason when one was asked."""

    run_id: str | None
    writer: str
    model: str | None
    request: ResultRequest | None
    question: str | None
    dropped: list[str]
    reason: str | None


FactValue = bool | int | float | str | None | list[bool | int | float | str | None]
MAX_FACTS_CHARS = 40_000


class ResultAnswerRequest(Contract):
    """A question to answer in words about a result (ADR-0102): the question, and the fact sheet of the result the page shows, the
    numbers our engine computed for it (a job's `explanation.json`, or a live solve's). The model sees the sheet without a name, a note,
    a date or a record name (R-11), beside the theory sections the question finds."""

    question: Message
    facts: Annotated[dict[str, FactValue], Field(min_length=1, max_length=400)]

    @model_validator(mode="after")
    def _a_sheet_not_a_file(self) -> Self:
        if len(json.dumps(self.facts, ensure_ascii=False)) > MAX_FACTS_CHARS:
            raise ValueError(f"the fact sheet is longer than {MAX_FACTS_CHARS} characters")
        return self


class ResultAnswerReceipt(Contract):
    """What the run record keeps of an answer: the question, the digest of the facts the writer saw, and the sections found."""

    question: str
    facts_sha256: str
    sections: list[str]


class TheorySource(Contract):
    """A section of our theory pages, as an answer names it."""

    id: str
    document: str
    title: str


class LibrarySource(TheorySource):
    """A section of the one shelf, as a chat's answer names it (ADR-0242). A published repair also says the report and printed page it is
    told from (`cited`) and where to read it (`url`)."""

    cited: str | None = None
    url: str | None = None


class GeneralQuestionRequest(Contract):
    """A question asked in the FEA section before anything is set up (ADR-0124): the question, and the kinds of work the page offers to
    set up, which the model may name. `about` is the subject of the page that asks, whose own theory is searched first: "repair" for a
    bolted joint's (ADR-0236), "scarf" for a flush scarf's (ADR-0243). No result, no rows and no name go with it."""

    question: Message
    kinds: Annotated[list[Literal["coupon", "wing"]], Field(max_length=4)] = []
    about: Literal["repair", "scarf"] | None = None


class GeneralAnswerResponse(Contract):
    """An answer in words to a question asked before a setup (ADR-0124). `prose` is the model's, kept only when every number in it is the
    question's; `sources` are the theory sections it rests on, or with no prose the sections found. `start` is a kind of work the
    question asks to set up, from those offered, which the page offers as a button; null when it names none."""

    run_id: str | None
    writer: str
    model: str | None
    prose: list[str]
    sources: list[LibrarySource]
    covered: bool
    withheld: bool
    reason: str | None
    start: str | None


class ResultAnswerResponse(Contract):
    """An answer in words to a question about a result (ADR-0102). `prose` is the model's, kept only when every number in it is the fact
    sheet's or the question's; `sources` are the theory sections it rests on. With no model, or an answer the guard set aside
    (`withheld`), `prose` is empty and `sources` are the sections the question found, so the page can say where to read. `covered` is
    false when the sections do not hold the reason asked for."""

    run_id: str | None
    writer: str
    model: str | None
    prose: list[str]
    sources: list[TheorySource]
    covered: bool
    withheld: bool
    reason: str | None


class TheorySectionsRequest(Contract):
    """A question whose words find sections of our theory pages (ADR-0107): the question alone, no result with it."""

    question: Annotated[str, Field(min_length=1, max_length=2000), AfterValidator(gaps_shortened)]
    limit: Annotated[int, Field(ge=1, le=5)] = 3
    # what the question is about: a coupon's result searches the theory pages as before; a wing searches the wing's theory and the three
    # reference pages of design rules, test methods and allowables (ADR-0127, ADR-0128); a repair searches the repair's theory and the page
    # "Bonded repairs" (ADR-0136); a part read from a STEP file its own theory, the page "Thin-walled parts" and the reference pages of the
    # wing and the repair (ADR-0127 amendment 1); "all" the one shelf every agent searches: every page of every subject, the material
    # library's materials in words and our own worked examples (ADR-0211)
    about: Literal["coupon", "wing", "repair", "part", "all"] = "coupon"


class TheorySection(Contract):
    """A section of our theory pages with its own text, as a reader is handed it: without the lines that pair equations with functions."""

    id: str
    document: str
    title: str
    text: str


class TheorySectionsResponse(Contract):
    """The sections a question's words find, best first (ADR-0107); none when no word of the question is in any section."""

    run_id: str | None
    sections: list[TheorySection]


class CouponTests(Contract):
    """Whether every coupon test is offered here (ADR-0089): the page asks once, and with no answer offers the unnotched tension
    coupon only, the list its form definition carries. `imports`: whether a model may be brought in as a file (ADR-0105), which a
    founder's sign-in is offered where the tests are not (ADR-0089 amendment 6). `plates`: whether a plate may be set up on the model tree,
    held and loaded on any edge or face (ADR-0089 amendment 7), offered where the import is."""

    all: bool
    imports: bool = False
    plates: bool = False
    ansys_model: bool = False  # whether the model may be downloaded as an Ansys file (ADR-0129): everyone's since amendment 3


class AssistantInfo(Contract):
    """Whether a model reads messages here (ADR-0088): the page asks once, and with none it reads with its own patterns. `checked`: whether
    the model is one the real-model Assistant check has been run with (ADR-0121 amendment 8); null with no model. `stages`: whether a
    sentence is worked as stages of agents here (ADR-0191 amendment 2): a model reads and the orchestrator's switch is on.
    `plates_on_model`: whether a plate stated with its sizes in the start box starts as a part on the one model (ADR-0206 amendment 16):
    stages are worked and the deployment's switch is on. `start_on_model`: whether a statement that names no section starts on the one
    model with no pick of a section (ADR-0206 amendment 33), on the same two conditions. `readings`: whether a stated plate problem is
    read into fields the engineer confirms before it is set up (ADR-0233): a model reads and readings are kept. `repair_readings`: the
    same of a whole repair written in one message (ADR-0254), where the deployment's switch is on too."""

    proposes: bool
    provider: str | None
    model: str | None
    checked: bool | None = None
    stages: bool = False
    plates_on_model: bool = False
    start_on_model: bool = False
    readings: bool = False
    repair_readings: bool = False


class CouponSummary(Contract):
    """One coupon on this machine, from its spec and its case page (ADR-0051)."""

    name: str
    designation: str | None
    kind: str
    test: str
    title: str
    layup: str
    status: str | None
    accepted: str | None
    attempts: int
    category: str | None
    problem: str | None = None


PROJECT_KINDS = ("fea", "laminate")
MODEL_SCHEMA = "anisotropy.model.v1"
MODEL_KEYS = ("schema", "part_map", "setup", "sources", "drawn", "design", "file", "solve", "damage", "damage_runs")
MODEL_DAMAGE_RUNS = 20
MODEL_LIMIT_BYTES = 2_000_000  # a part map lists every wall and edge: a nine-wall wing's is 15 kB, a part of hundreds of walls far more
MODEL_SOURCES = ("said", "file", "agent", "rule")
MODEL_SIZE_ENDINGS = ("_mm", "_count", "_degrees", "_percent")  # how a named size of a drawn part is named (anisotropy.drawn-part.v2; _percent ADR-0215 am. 4)


def size_limits_problem(may_change: Any, sizes: Any) -> str | None:
    """Why what an engineer lets change of a design's named sizes (ADR-0224 amendment 1) is not one, or None: an object of the
    design's own size names, each false (fixed) or the range it may take, `from` below `to`, each a finite number. A size left out is
    not marked: it may take any value."""
    if not isinstance(may_change, dict):
        return "`may_change` is an object of named sizes"
    for name, limit in may_change.items():
        if not isinstance(sizes, dict) or name not in sizes:
            return f"`may_change` names {str(name)[:64]!r}, which is no named size of the design"
        if limit is False:
            continue
        if not (isinstance(limit, dict) and set(limit) == {"from", "to"} and all(
                isinstance(limit[k], (int, float)) and not isinstance(limit[k], bool) and math.isfinite(limit[k]) for k in ("from", "to"))
                and limit["from"] < limit["to"]):
            return f"`may_change` gives {name} false (fixed) or the range it may take, `from` below `to`"
    return None


def model_problem(content: dict[str, Any]) -> None:
    """A model project's content (ADR-0206 amendment 6): under `model`, the one general model as the page holds it, a part map
    (ADR-0167), the setup on it (ADR-0168) and where each thing of the setup came from, by its id. The map and the setup are checked
    by the fea package where they are used (`/v1/part-setups`, a plan, a solve), never here; here only the shape of the record. `drawn`
    holds the description a part stated in words was drawn from (`anisotropy.drawn-part.v1`), or null; `file` is the kept file's
    receipt, written by the server alone. `design` names the library design the part was drawn from or is proposed to be (ADR-0215),
    its `id` and its named `sizes` as this part has them, or null; the sizes can be changed only while `drawn` holds the description
    that draws this part."""
    model = content.get("model")
    if not isinstance(model, dict) or set(content) != {"model"}:
        raise ValueError("a model project's content holds the model as an object under `model`, and nothing beside it (ADR-0206)")
    if model.get("schema") != MODEL_SCHEMA:
        raise ValueError(f"a model's `schema` is {MODEL_SCHEMA}")
    unknown = sorted(set(model) - set(MODEL_KEYS))
    if unknown:
        raise ValueError(f"a model holds {', '.join(MODEL_KEYS)}; not {', '.join(unknown)}")
    if not isinstance(model.get("part_map"), dict) or not isinstance(model.get("setup"), dict):
        raise ValueError("a model holds its `part_map` and its `setup`, each an object")
    sources = model.get("sources", {})
    if not isinstance(sources, dict) or any(
            not isinstance(entry, dict) or entry.get("source") not in MODEL_SOURCES or not isinstance(entry.get("quote"), (str, type(None)))
            for entry in sources.values()):
        raise ValueError(f"a model's `sources` name, by a setup id, a `source` ({', '.join(MODEL_SOURCES)}) and the `quote` it was read from or null")
    if model.get("drawn") is not None and not isinstance(model["drawn"], dict):
        raise ValueError("a model's `drawn` is the description its part was drawn from, or null")
    design = model.get("design")
    if design is not None and not (
            isinstance(design, dict) and set(design) - {"may_change"} == {"id", "sizes"} and isinstance(design["id"], str) and 0 < len(design["id"]) <= 200
            and isinstance(design["sizes"], dict) and all(
                isinstance(name, str) and name.endswith(MODEL_SIZE_ENDINGS) and isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(value) for name, value in design["sizes"].items())):
        raise ValueError("a model's `design` is the library design its part is, its `id` and its named `sizes` (each a number, named "
                         f"with an ending of {', '.join(MODEL_SIZE_ENDINGS)}), or null (ADR-0215)")
    if design is not None and "may_change" in design:
        limits = size_limits_problem(design["may_change"], design["sizes"])
        if limits:
            raise ValueError(f"a model's design: {limits} (ADR-0224 amendment 1)")
    solve = model.get("solve")
    if solve is not None and not (isinstance(solve, dict) and set(solve) == {"job", "setup"} and isinstance(solve["job"], str) and isinstance(solve["setup"], dict)):
        raise ValueError("a model's `solve` is its last done solve, the `job` and the `setup` it was solved on, or null (ADR-0206 amendment 8)")
    damage = model.get("damage")
    if damage is not None:
        run = damage.get("run") if isinstance(damage, dict) else None
        if not (isinstance(damage, dict) and set(damage) == {"asked", "inches", "run"} and isinstance(damage["asked"], dict)
                and isinstance(damage["inches"], bool) and (run is None or (
                    isinstance(run, dict) and set(run) == {"job", "setup", "reference"} and isinstance(run["job"], str)
                    and isinstance(run["setup"], dict) and isinstance(run["reference"], (dict, type(None)))))):
            raise ValueError("a model's `damage` is the damage its part has: `asked` as the run takes it, whether its sentence was in `inches`, and the "
                             "`run` that works it (its `job`, the `setup` it was started on and the `reference` load it was asked for, or null), or null (ADR-0237 amendment 2)")
    runs = model.get("damage_runs")
    if runs is not None and not (isinstance(runs, list) and len(runs) <= MODEL_DAMAGE_RUNS and all(
            isinstance(r, dict) and set(r) == {"n", "job", "asked", "inches", "reference", "setup", "sizes", "at", "ask"} and type(r["n"]) is int
            and isinstance(r["job"], str) and isinstance(r["asked"], dict) and isinstance(r["inches"], bool) and isinstance(r["reference"], (dict, type(None)))
            and isinstance(r["setup"], dict) and isinstance(r["sizes"], (dict, type(None))) and isinstance(r["at"], (str, type(None))) and isinstance(r["ask"], str)
            for r in runs)):
        raise ValueError(f"a model's `damage_runs` are the last runs that worked its damage, at most {MODEL_DAMAGE_RUNS}: each its number `n`, its `job`, what was "
                         "`asked` in `inches` or not, the `reference` load or null, the `setup`, the drawn `sizes` or null, when (`at`, or null) and the sentence `ask` "
                         "(ADR-0237 amendment 3)")


class ModelFileInput(Contract):
    """The STEP file a model's part was read from, kept with its project (ADR-0206 amendment 6): the file as base64 and the name it is
    shown under. Its owner alone reads it back; it is deleted with the project."""

    file_base64: Annotated[str, Field(min_length=1, max_length=4 * ((FORM_LIMIT_BYTES + 2) // 3))]
    name: Annotated[str, Field(min_length=1, max_length=200)] = "part.step"
    _file: bytes = PrivateAttr(default=b"")

    @model_validator(mode="after")
    def a_file(self) -> Self:
        try:
            self._file = base64.b64decode(self.file_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"file_base64 is not base64: {exc}") from None
        return self

    def file_bytes(self) -> bytes:
        return self._file


class ModelFileOutput(Contract):
    """A model's kept file, read back by its owner: the bytes as base64, the name it was kept under, its size and SHA-256."""

    name: str
    bytes: int
    sha256: str
    file_base64: str


class ProjectInput(Contract):
    """A workspace project as the page states it (ADR-0062 part 6): its kind, its name, its content as one JSON object (a coupon's rows
    and a plate's lists, a laminate problem's draft, or a wing's description under `wing`, ADR-0122), and the form version and unit
    system the content was stated in. The API keeps it; the fea package judges a coupon's rows at check time (ADR-0051). PUT
    /v1/projects/{id} creates or replaces it."""

    kind: Literal["fea", "laminate", "wing", "model"]
    name: Annotated[str, Field(max_length=200)] = ""
    content: dict[str, Any]
    form_version: Annotated[str, Field(max_length=20)] | None = None
    units: Annotated[str, Field(max_length=20)] | None = None

    @model_validator(mode="after")
    def not_empty(self) -> Self:
        if not self.content:
            raise ValueError("content must hold the project as the page states it; the object is empty")
        if self.kind == "wing" and not isinstance(self.content.get("wing"), dict):
            raise ValueError("a wing project's content holds the wing's description as an object under `wing` (ADR-0122)")
        if self.kind == "model":
            model_problem(self.content)
        size = len(json.dumps(self.content, ensure_ascii=False).encode("utf-8"))
        limit = MODEL_LIMIT_BYTES if self.kind == "model" else VALUES_LIMIT_BYTES
        if size > limit:
            raise ValueError(f"the content is {size} bytes; a project's rows are far below {limit}")
        return self


class ProjectRename(Contract):
    name: Annotated[str, Field(max_length=200)]


class ProjectJobOutput(Contract):
    """A job of a project, as its row stands: enough to list it and open it by its id. `queued` until a solver takes it, on the hosted
    tier (ADR-0056 amendment 3); a project read while one of its jobs waited failed before ADR-0122 found it."""

    job_id: str
    state: Literal["queued", "running", "done", "stopped", "refused"]
    coupon: str | None
    attempt: str | None
    message: str | None
    started_at: str
    finished_at: str | None
    run_id: str | None

    @classmethod
    def of(cls, row) -> "ProjectJobOutput":
        return cls(job_id=str(row.id), state=row.state, coupon=row.coupon, attempt=row.attempt, message=row.message, started_at=row.started_at.isoformat(),
                   finished_at=None if row.finished_at is None else row.finished_at.isoformat(), run_id=None if row.run_id is None else str(row.run_id))


class ProjectOutput(Contract):
    """A project as the API keeps it (ADR-0062 part 6), with its jobs when read by its id."""

    id: str
    kind: Literal["fea", "laminate", "wing", "model"]
    name: str
    actor: str
    user_email: str | None
    content: dict[str, Any]
    form_version: str | None
    units: str | None
    designation: str | None
    last_check_run_id: str | None
    created_at: str
    updated_at: str
    jobs: list[ProjectJobOutput] = []

    @classmethod
    def of(cls, row, jobs=()) -> "ProjectOutput":
        return cls(id=str(row.id), kind=row.kind, name=row.name, actor=row.actor, user_email=row.user_email, content=dict(row.content),
                   form_version=row.form_version, units=row.units, designation=row.designation,
                   last_check_run_id=None if row.last_check_run_id is None else str(row.last_check_run_id),
                   created_at=row.created_at.isoformat(), updated_at=row.updated_at.isoformat(), jobs=[ProjectJobOutput.of(job) for job in jobs])


CONVERSATION_LIMIT_BYTES = 2_000_000  # a long talk with its plans and cards is some hundreds of kilobytes; the page drops the oldest cards first
CONVERSATION_ENTRIES = 2_000
ConversationKind = Literal["chat", "joint", "repair", "bolted", "scarf", "fea", "laminate", "wing", "model"]


class ConversationInput(Contract):
    """A conversation as the page states it (ADR-0235): what it is about (`kind`), its name, and its content: the `entries` said, oldest
    first, and for a joint or a patch its `values`. A conversation about a project has the project's id and leaves its values to it.
    `base` is the revision the page last read or saved, null for a new conversation; `writer` names the open page. PUT
    /v1/conversations/{id} creates or replaces it; nothing in it is computed here."""

    kind: ConversationKind
    name: Annotated[str, Field(max_length=200)] = ""
    content: dict[str, Any]
    base: Annotated[int, Field(ge=1)] | None = None
    writer: Annotated[str, Field(min_length=1, max_length=64)]

    @model_validator(mode="after")
    def a_talk(self) -> Self:
        if set(self.content) - {"entries", "values"}:
            raise ValueError("a conversation's content holds its `entries` and its `values`, and nothing beside them (ADR-0235)")
        entries = self.content.get("entries")
        if not isinstance(entries, list) or len(entries) > CONVERSATION_ENTRIES or any(
                not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not isinstance(entry.get("said"), list) for entry in entries):
            raise ValueError(f"a conversation's `entries` are a list of at most {CONVERSATION_ENTRIES}, each an object with its `id` and what it `said` as a list")
        values = self.content.get("values")
        if self.kind in ("joint", "repair", "bolted", "scarf"):
            if not isinstance(values, dict):
                raise ValueError("a conversation about a joint or a patch holds its `values` as an object")
        elif values is not None:
            raise ValueError("only a conversation about a joint or a patch holds `values`; one about a project leaves them to the project")
        size = len(json.dumps(self.content, ensure_ascii=False).encode("utf-8"))
        if size > CONVERSATION_LIMIT_BYTES:
            raise ValueError(f"the conversation is {size} bytes; at most {CONVERSATION_LIMIT_BYTES} are kept")
        return self


class ConversationListed(Contract):
    """A conversation as the list gives it, without what was said."""

    id: str
    kind: ConversationKind
    name: str
    revision: int
    created_at: str
    updated_at: str

    @classmethod
    def of(cls, row) -> "ConversationListed":
        return cls(id=str(row.id), kind=row.kind, name=row.name, revision=row.revision, created_at=row.created_at.isoformat(),
                   updated_at=row.updated_at.isoformat())


class ConversationOutput(ConversationListed):
    """A conversation read by its id, with what was said and, for a joint or a patch, its values; `writer` is the open page that saved it
    last, by the name it gave itself."""

    writer: str
    content: dict[str, Any]

    @classmethod
    def of(cls, row) -> "ConversationOutput":
        return cls(**ConversationListed.of(row).model_dump(), writer=row.writer, content=dict(row.content))


class CaseOutput(Contract):
    """A model project's case (ADR-0222), to its owner alone: `open` until an engineer named to do so closes the job as verified, then
    `closed`, or `withdrawn` once it is taken back out of memory. Only a closed job is found as memory. Who closed it and when, the
    solve it was closed on and the versions that made it; whether the model has changed since it was closed; whether it is remembered
    (`remembered`: closed, with its case record, and not pulled back) and whether its design is on the owner's shelf now
    (`design_kept`); the solver faults fixed since its solve that pull it back out of memory until it is solved and closed again or
    withdrawn (`pulled_back`, ADR-0222 amendment 4: each fault's id, the day it was found and what was wrong); the case record
    while it is closed (`record`, `anisotropy.case-record.v1`: what was asked, the part, the layups, supports and loads, what governed
    and the checks, as the model and the closed solve's answer state them); whether it can be closed as it stands (`ready`, else
    `not_ready` says why in a sentence) and whether this sign-in may close it (`may_close`)."""

    status: Literal["open", "closed", "withdrawn"]
    may_close: bool
    ready: bool
    not_ready: str | None
    closed_by: str | None
    closed_at: str | None
    withdrawn_by: str | None
    withdrawn_at: str | None
    withdrawn_why: str | None
    job: str | None
    solver: dict[str, Any] | None
    agents: dict[str, Any] | None
    changed_since: bool | None
    remembered: bool
    design_kept: bool = False
    record: dict[str, Any] | None = None
    pulled_back: list[dict[str, Any]] = Field(default_factory=list)


class CaseWithdrawal(Contract):
    """Why a closed job is withdrawn from memory, in its owner's words."""

    why: Annotated[str, Field(min_length=1, max_length=400)]

    @field_validator("why")
    @classmethod
    def says_something(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a withdrawal says why")
        return value.strip()


class SetupChange(Contract):
    """One typed change to a model's setup (ADR-0143), as `setup_tools.change_setup` takes it: `action` and the fields it uses. A value
    is a number or its text, in the model's own units unless `unit` names another unit of the same system."""

    action: Literal["hold", "move", "force", "pressure", "free", "unload", "row"]
    region: Annotated[str, Field(max_length=80)] | None = None
    dofs: Annotated[list[int], Field(max_length=6)] | None = None
    dof: int | None = None
    sense: Literal["tension", "compression"] | None = None
    value: int | float | Annotated[str, Field(max_length=40)] | None = None
    unit: Annotated[str, Field(max_length=20)] | None = None
    distribution: Literal["uniform", "sine"] | None = None
    key: Annotated[str, Field(max_length=40)] | None = None

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


class SetupContent(Contract):
    """A model's setup as the page keeps it in a project's content: the form's rows as text and a plate's lists."""

    form: dict[str, str]
    plate: dict[str, Any] = {}

    @model_validator(mode="after")
    def small(self) -> Self:
        size = len(json.dumps(self.model_dump(), ensure_ascii=False).encode("utf-8"))
        if size > VALUES_LIMIT_BYTES:
            raise ValueError(f"the setup is {size} bytes; a model's rows and lists are far below {VALUES_LIMIT_BYTES}")
        return self


class SetupReadRequest(Contract):
    content: SetupContent


class SetupChangesRequest(Contract):
    """Changes previewed on a setup the request carries (ADR-0143): nothing is kept."""

    content: SetupContent
    changes: Annotated[list[SetupChange], Field(min_length=1, max_length=24)]


class ProjectChangesRequest(Contract):
    """Changes to a kept project's setup (ADR-0143): previewed, or with `apply` made and kept as a new version. `base` is the `digest`
    the preview gave: the change is applied only to the setup it was worked out on."""

    changes: Annotated[list[SetupChange], Field(min_length=1, max_length=24)]
    apply: bool = False
    base: Annotated[str, Field(min_length=64, max_length=64)] | None = None
    by: Literal["you", "assistant"] = "assistant"
    why: Annotated[str, Field(max_length=400)] | None = None


class SetupChangesOutput(Contract):
    """What the changes make of the setup: `ok` when every one can be made (none is made otherwise), the lines of what changed, the
    changes refused by their place in the list (from 1) with the reason, the setup after (or as it was) read as `read_setup` reads it,
    and its content. `digest` is the setup's before the changes. `values` are a plate's values as the fea package takes them (the page's
    `plateTreeValues`), to check or solve the setup as it now stands. With `apply`, the project and the version made."""

    ok: bool
    done: list[str]
    refused: list[dict[str, Any]]
    digest: str
    setup: dict[str, Any]
    content: dict[str, Any]
    values: dict[str, Any] | None = None
    project: "ProjectOutput | None" = None
    version: "ModelVersionOutput | None" = None


ShapeNumber = int | float | Annotated[str, Field(max_length=40)]


class ShapeChange(Contract):
    """One typed change to a model's shape (ADR-0148), as `shape_tools.change_shape` takes it: set a size, scale it, add to it, or turn a
    feature on or off. A value is in the model's own units unless `unit` names another unit of the same system."""

    action: Literal["set", "scale", "add", "feature"]
    size: Annotated[str, Field(max_length=40)] | None = None
    value: ShapeNumber | None = None
    unit: Annotated[str, Field(max_length=20)] | None = None
    factor: ShapeNumber | None = None
    feature: Annotated[str, Field(max_length=40)] | None = None
    on: bool | None = None
    sizes: Annotated[dict[Annotated[str, Field(max_length=40)], ShapeNumber], Field(max_length=8)] | None = None

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


class ShapeChangesRequest(Contract):
    """Shape changes previewed on a setup the request carries (ADR-0148): nothing is kept."""

    content: SetupContent
    changes: Annotated[list[ShapeChange], Field(min_length=1, max_length=24)]


class ProjectShapeChangesRequest(Contract):
    """Shape changes to a kept project (ADR-0148): previewed, or with `apply` made and kept as a new version, as setup changes are
    (ADR-0143). `base` is the `digest` the preview gave."""

    changes: Annotated[list[ShapeChange], Field(min_length=1, max_length=24)]
    apply: bool = False
    base: Annotated[str, Field(min_length=64, max_length=64)] | None = None
    by: Literal["you", "assistant"] = "assistant"
    why: Annotated[str, Field(max_length=400)] | None = None


class ShapeReceipt(Contract):
    """What the run record keeps of a shape read or a shape change (ADR-0148): the digest of the setup, and the typed changes, which hold
    sizes and no name. Its answer holds what the setup check said about the shape."""

    setup_sha256: str
    changes: list[ShapeChange] | None = None


class ShapeChangesOutput(Contract):
    """What shape changes make of a setup (ADR-0148): `ok` when every one can be made (none is made otherwise), one line per row changed,
    the refused changes by their place in the list (from 1) with the reason, the row changes they were compiled into, the setup's digest
    before them, the shape after (or as it was) as `shape_tools.shape_map` reads it, what the setup check says about it (`judged`), and
    the content. With `apply`, the project and the version made."""

    ok: bool
    done: list[str]
    refused: list[dict[str, Any]]
    rows: list[dict[str, Any]]
    digest: str
    shape: dict[str, Any]
    judged: dict[str, Any]
    content: dict[str, Any]
    project: "ProjectOutput | None" = None
    version: "ModelVersionOutput | None" = None


class SuggestionRequest(Contract):
    """One suggestion after a result (ADR-0152): the setup as it stands, whose result the page shows."""

    content: SetupContent


class SuggestionReceipt(Contract):
    """What the run record keeps of a suggestion (ADR-0152): the setup's digest; its answer holds the state, the rule offered and both R."""

    setup_sha256: str


class SuggestionOutput(Contract):
    """The lowest margin of a setup and one change to try (ADR-0152), every number from a preview solve (`suggestions.suggest`): `state`
    (suggested, none, no_answer or unsolved), the lowest margin (`lowest`), the change offered with its typed changes, the row changes they
    compile into, the lines of what changes and its own lowest margin (`suggestion`), every candidate tried (`tried`), why there is none
    (`reason`), how the part is loaded, the setup's digest, the previews it took and the seconds at the API."""

    state: Literal["suggested", "none", "no_answer", "unsolved"]
    lowest: dict[str, Any] | None
    suggestion: dict[str, Any] | None
    tried: list[dict[str, Any]]
    reason: str | None
    loading: str | None
    digest: str
    previews: int
    seconds: float


STEP_LIMIT_BYTES = FORM_LIMIT_BYTES  # a STEP file read into a plate (ADR-0147): the limit of the other file that travels as base64 in JSON
STEP_BASE64_LIMIT = 4 * ((STEP_LIMIT_BYTES + 2) // 3)  # those bytes as base64
STEP_BODY_LIMIT = STEP_BASE64_LIMIT + 2 * VALUES_LIMIT_BYTES  # the request as sent: the file, the plate's setup, and the JSON around them


class ImportedShapeRequest(Contract):
    """A flat panel as a STEP file, read into the sizes of the plate the request carries (ADR-0147): the plate's setup as the page
    keeps it, and the file as base64. The file's name is not sent: nothing here uses it."""

    content: SetupContent
    file_base64: Annotated[str, Field(min_length=1, max_length=STEP_BASE64_LIMIT)]
    _file: bytes = PrivateAttr(default=b"")

    @model_validator(mode="after")
    def a_file(self) -> Self:
        try:
            self._file = base64.b64decode(self.file_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"file_base64 is not base64: {exc}") from None
        return self

    def file_bytes(self) -> bytes:
        """The file as sent, decoded once. Its size is the route's to refuse (413), not a field's (422)."""
        return self._file


class ImportedShapeReceipt(Contract):
    """What the run record keeps of the request for a STEP file read into a plate (ADR-0147): the file's size and digest and the digest
    of the setup it was read for, never the file, its name or the setup. The record's answer holds what was read (`import_shape`): the
    sizes in millimetres and the unit the file states, or the sentence a refusal gave."""

    bytes: int
    sha256: str
    setup_sha256: str


class PartMapRequest(Contract):
    """Any part as a STEP file, read into a part map (ADR-0167): the file as base64, and nothing else. Its name is not sent."""

    file_base64: Annotated[str, Field(min_length=1, max_length=STEP_BASE64_LIMIT)]
    _file: bytes = PrivateAttr(default=b"")

    @model_validator(mode="after")
    def a_file(self) -> Self:
        try:
            self._file = base64.b64decode(self.file_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"file_base64 is not base64: {exc}") from None
        return self

    def file_bytes(self) -> bytes:
        """The file as sent, decoded once. Its size is the route's to refuse (413), not a field's (422)."""
        return self._file


class PartMapReceipt(Contract):
    """What the run record keeps of a STEP file read into a part map (ADR-0167): its size and digest, never the file or its name. The
    record's answer holds the counts of what was read, or the sentence a refusal gave."""

    bytes: int
    sha256: str


class PartMapResponse(Contract):
    """A part read from a STEP file (ADR-0167). `state` is `read`, with `map` the part map (`anisotropy.part-map.v1`: bodies, walls
    with their thickness, shape, size, edges and holes, joins between walls, bodies that touch, what was not read) and beside it
    `drawing`, what the page draws the part with (amendment 3: each wall's side A as `positions` in mm and `triangles`, each edge as a
    line of `points`; never sent back with the map), or `refused`, with `problem` saying what the file holds. Nothing is kept or
    changed."""

    run_id: str | None
    state: Literal["read", "refused"]
    problem: str | None = None
    map: dict[str, Any] | None = None
    drawing: dict[str, Any] | None = None
    seconds: float
    shape: dict[str, Any] | None = None  # the shape judged by the CAD agent's rules of thumb, with its skills (ADR-0208 amendment 1)


DRAWN_PART_LIMIT_BYTES = 65_536  # a part stated in sizes, as sent (ADR-0206): a panel and at most 64 holes are a few kilobytes; a v2
# description of 64 moves with polygons of 200 corners (ADR-0213) is well under it


class PartDrawingRequest(Contract):
    """A part stated in sizes, to be drawn as the file the part flow reads (ADR-0206): `description`, an `anisotropy.drawn-part.v1`
    (a flat panel's length and width and its round holes, in millimetres) or an `anisotropy.drawn-part.v2` (named sizes and building
    moves: sheets and their cutouts, ADR-0213), read and judged by the fea package and by nothing here."""

    description: dict[str, Any]


class PartDrawingReceipt(Contract):
    """What the run record keeps of a part drawn from its sizes (ADR-0206): the description's size and digest. The record's answer holds
    the drawn file's size and digest and the counts of what was read from it, or the sentence a refusal gave."""

    bytes: int
    sha256: str


class PartDrawingResponse(Contract):
    """A part drawn from its sizes (ADR-0206). `state` is `drawn`, with `description` as it was read, `file_base64` the STEP file it
    was drawn as (with `bytes` and `sha256`), and `map` and `drawing` exactly as `/v1/part-maps` answers them for that file: the page
    holds the file, the map and the drawing as it holds a part brought in; for a v2 description `features` too, what each move became
    in the map (a wall, a hole, a notch's edges, ADR-0213). Or `refused`, with `problem` saying what cannot be drawn. Nothing is kept or
    changed."""

    run_id: str | None
    state: Literal["drawn", "refused"]
    problem: str | None = None
    description: dict[str, Any] | None = None
    file_base64: str | None = None
    bytes: int | None = None
    sha256: str | None = None
    map: dict[str, Any] | None = None
    drawing: dict[str, Any] | None = None
    seconds: float
    shape: dict[str, Any] | None = None  # the shape judged by the CAD agent's rules of thumb, with its skills (ADR-0208 amendment 1)
    features: dict[str, Any] | None = None  # a v2 description's moves, each as what it became in the map (ADR-0213)
    # a part drawn again at other named sizes (ADR-0215): the setup carried over to the new drawing, everything of it that could not be
    # carried (each with where it was and why), and the design the part is with its sizes as drawn
    setup: dict[str, Any] | None = None
    not_found: list[dict[str, Any]] | None = None
    design: dict[str, Any] | None = None


PART_SETUP_LIMIT_BYTES = FORM_LIMIT_BYTES  # a part's setup with its part map, as sent (ADR-0168): a map of 4000 walls is a few megabytes


class PartSetupRequest(Contract):
    """A part's setup checked against its part map (ADR-0168): `part_map`, the map as `/v1/part-maps` answered it
    (`anisotropy.part-map.v1`), and `setup`, what is stated on it (`anisotropy.part-setup.v1`: regions with their layups, supports,
    loads, the criterion). The fea package reads both, and refuses either when it is not one; here each is an object."""

    part_map: dict[str, Any]
    setup: dict[str, Any]


class PartSetupReceipt(Contract):
    """What the run record keeps of a part's setup checked (ADR-0168): the size and SHA-256 of the request as the checker read it, never
    the map or the setup. The record's answer holds the state and the counts of regions, walls and problems, or a refusal's sentence."""

    bytes: int
    sha256: str


class PartSetupResponse(Contract):
    """A part's setup checked against its part map (ADR-0168). `state` is `ready` (nothing stops the solve) or `incomplete`, with
    `check` the fea package's answer (`anisotropy.part-setup-check.v1`: the problems, each with where it is and what it says, what the
    solve leaves out, the criterion, each region's thickness, in-plane engineering constants and mass per area from the engine, each
    wall's mass and the walls' together), or `refused`, with `problem` saying why the map or the setup is not one. Nothing is kept."""

    run_id: str | None
    state: Literal["ready", "incomplete", "refused"]
    problem: str | None = None
    check: dict[str, Any] | None = None
    seconds: float


class PartMotion(Contract):
    """How a part's own file lies in its description's axes (ADR-0226 amendment 1): a place in the description is `rotation` times
    the place in the file plus `shift_mm`."""

    rotation: Matrix3
    shift_mm: Vector3


class PartRedrawRequest(Contract):
    """A part drawn from a description, to be drawn again at other named sizes with its setup carried over (ADR-0206 amendment 26):
    `description`, the `anisotropy.drawn-part.v2` it was drawn from; `sizes`, the named sizes that change, each of the description's
    own; `design`, the id of the library design the model names; `part_map` and `setup`, the part and its setup as the page holds
    them. With `motion` the part the page holds is its own file, which the description draws laid by that motion (a file matched to
    a design, or rebuilt from itself: ADR-0226 amendment 1): its setup is carried onto the drawing, and `sizes` may be empty, the
    part moved onto its own drawing alone."""

    description: dict[str, Any]
    sizes: dict[str, float] = Field(max_length=8)
    design: str = Field(min_length=1, max_length=120)
    part_map: dict[str, Any]
    setup: dict[str, Any]
    motion: PartMotion | None = None

    @model_validator(mode="after")
    def _sizes_or_a_motion(self) -> Self:
        if not self.sizes and self.motion is None:
            raise ValueError("A part drawn again changes one named size or more, or is moved onto its own drawing with the motion that lays its file there")
        return self


class PartMatchRequest(Contract):
    """A read part to hold against the design library (ADR-0215): `part_map`, the map as `/v1/part-maps` answered it."""

    part_map: dict[str, Any]


class PartMatchSize(Contract):
    """One named size of a matched design as the part has it: `measured` says the file's shape gave the value, false that it is the
    design's own value, which the file does not show."""

    name: str
    role: str
    value: float
    unit: str
    measured: bool


class PartMatch(Contract):
    """The library design a read part is (ADR-0215): the design's `design` id, `name` and `kind`, its named `sizes` as this part has
    them, and `drawn`, the design's description at those sizes, which draws this part: its sizes can be changed. `source` is `library`;
    `file` when no design of the library is the part and it was rebuilt from its own file as named sizes (ADR-0226), its `design` then
    `rebuilt_part.REBUILT_DESIGN` and `notes` what the rebuild leaves to the setup (a solid file's thickness). `motion` lays the file
    in the description's axes, where taking the sizes moves the part (ADR-0226 amendment 1)."""

    design: str
    name: str
    kind: str
    sizes: list[PartMatchSize]
    drawn: dict[str, Any]
    source: Literal["library", "file"] = "library"
    notes: list[str] = []
    motion: PartMotion | None = None


class PartMatchResponse(Contract):
    """A read part held against the design library (ADR-0215). `state` is `matched`, with `match`: the part is that design at the
    sizes given, shown as a proposal for the engineer to accept (the part rebuilt from its own file when no design is it, ADR-0226);
    `none`: no design of the library, drawn at sizes fitted to the part, is this part, and it could not be rebuilt (`why_not`, a
    sentence each); or `refused`, with `problem`. `held` counts the designs it was held against. Nothing is kept."""

    run_id: str | None
    state: Literal["matched", "none", "refused"]
    match: PartMatch | None = None
    held: int = 0
    problem: str | None = None
    seconds: float
    why_not: list[str] = []


class PartPlateResponse(Contract):
    """A part's model as the plate the plate engine takes (ADR-0206 amendment 13). `state` is `plate`, with `values` the plate's
    values for the same problem, as a plate set up on the model tree sends them; `no plate`, with `reasons`, a sentence each, why this
    model is none; `incomplete`, with the setup's `check` (its problems), since only a ready setup is read as a plate; or `refused`,
    with `problem` saying why the map or the setup is not one. `left_out` names what the setup holds that a plate's values do not.
    Nothing is kept."""

    run_id: str | None
    state: Literal["plate", "no plate", "incomplete", "refused"]
    values: dict[str, Any] | None = None
    reasons: list[str] = []
    left_out: list[str] = []
    problem: str | None = None
    check: dict[str, Any] | None = None
    seconds: float


class PartJointResponse(Contract):
    """A part's model as the joint the hand calculation takes (ADR-0206 amendment 18). `state` is `joint`, with `values` the
    joint's table for the same problem, as `/v1/joints/analyze` takes it; `no joint`, with `reasons`, a sentence each, why this model
    is none; `incomplete`, with the setup's `check` (its problems), since only a ready setup is read as a joint; or `refused`, with
    `problem` saying why the map or the setup is not one. `left_out` names what the setup holds that the table does not. Nothing is
    kept."""

    run_id: str | None
    state: Literal["joint", "no joint", "incomplete", "refused"]
    values: dict[str, Any] | None = None
    reasons: list[str] = []
    left_out: list[str] = []
    problem: str | None = None
    check: dict[str, Any] | None = None
    seconds: float


class PartReadingRequest(Contract):
    """A part's whole model to read at once (ADR-0186): `part_map` and `setup` as `/v1/part-setups` takes them, and optionally the
    element size in millimetres a solve will be asked for (without it, the solve's own)."""

    part_map: dict[str, Any]
    setup: dict[str, Any]
    element_size_mm: Annotated[float, Field(gt=0)] | None = None


class PartReadingResponse(Contract):
    """A part's whole model read at once (ADR-0186): `read`, with `reading` the fea package's answer (`anisotropy.part-reading.v1`: the
    shape, the layups, the supports and loads with their sums and whether the part can still move as a rigid body, the mesh the solve
    will make and the features it is too coarse beside, what is missing, and a few plain sentences), or `refused`, with `problem` saying
    why the map or the setup is not one. Nothing is kept."""

    run_id: str | None
    state: Literal["read", "refused"]
    problem: str | None = None
    reading: dict[str, Any] | None = None
    seconds: float


PART_SOLVE_BODY_LIMIT = STEP_BASE64_LIMIT + PART_SETUP_LIMIT_BYTES + VALUES_LIMIT_BYTES  # a part's solve as sent (ADR-0170): the file as
# base64, the map with its setup, and the JSON around them


class PartJobRequest(Contract):
    """What every job on a part is sent (ADR-0170): the STEP file as base64, its part map as `/v1/part-maps` answered it and the setup
    (`anisotropy.part-setup.v1`), as `/v1/part-setups` takes them, and optionally the element size in millimetres (without it, the solve's
    own: about 2000 elements over the part). The file's name is not sent: nothing here uses it."""

    file_base64: Annotated[str, Field(min_length=1, max_length=STEP_BASE64_LIMIT)]
    part_map: dict[str, Any]
    setup: dict[str, Any]
    element_size_mm: Annotated[float, Field(gt=0)] | None = None
    _file: bytes = PrivateAttr(default=b"")

    @model_validator(mode="after")
    def a_file(self) -> Self:
        try:
            self._file = base64.b64decode(self.file_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"file_base64 is not base64: {exc}") from None
        return self

    def file_bytes(self) -> bytes:
        """The file as sent, decoded once. Its size is the route's to refuse (413), not a field's (422)."""
        return self._file


class PartStudyRules(Contract):
    """What a study of a size holds each sample to (ADR-0224), as `anisotropy_fea.part_size_study.judge` reads it: the lowest strength
    ratio, the lowest buckling factor and the narrowest web round its holes in mm a sample must reach to pass; each above 0, any left
    out not judged."""

    least_strength_ratio: Annotated[FiniteFloat, Field(gt=0)] | None = None
    least_buckling_factor: Annotated[FiniteFloat, Field(gt=0)] | None = None
    least_web_mm: Annotated[FiniteFloat, Field(gt=0)] | None = None


PART_SWEEP_CASES = 8  # the cases one sweep of a thickness or a load solves (anisotropy_fea.part_cases.MOST_CASES)
PART_STUDY_SAMPLES = 10  # the samples one study of a size draws and solves (anisotropy_fea.part_size_study.MOST_SAMPLES)


class PartSweep(Contract):
    """A part solved once for each of listed values of one quantity. As cases (ADR-0171 amendment 7), as
    `anisotropy_fea.part_cases.read_sweep` reads it: a total thickness in mm on the walls named, or a load's size (N for a force, kPa
    for a pressure) by the load's id; two to eight values, each above 0, none twice. Or as a study of a size (ADR-0224), as
    `anisotropy_fea.part_size_study.read_study` reads it: `size`, a named size of `description`, the `anisotropy.drawn-part.v2` the part
    was drawn from, the part drawn again and solved at each of two to ten values, none twice, and held to `rules`."""

    what: Literal["total_thickness", "load", "size"]
    walls: list[Annotated[str, Field(min_length=1, max_length=64)]] | None = Field(default=None, max_length=200)
    load: Annotated[str, Field(min_length=1, max_length=64)] | None = None
    size: Annotated[str, Field(min_length=1, max_length=64)] | None = None
    description: dict[str, Any] | None = None
    rules: PartStudyRules | None = None
    values: list[FiniteFloat] = Field(min_length=2, max_length=PART_STUDY_SAMPLES)

    @model_validator(mode="after")
    def names_what_it_changes(self) -> Self:
        if self.what == "total_thickness" and not self.walls:
            raise ValueError("a sweep of a total thickness names its walls")
        if self.what == "load" and not self.load:
            raise ValueError("a sweep of a load names the load, by its id")
        if self.what == "size" and (not self.size or self.description is None):
            raise ValueError("a study of a size names the size and carries the description the part was drawn from")
        if self.what == "size" and (self.walls is not None or self.load is not None):
            raise ValueError("a study of a size changes the size alone: it names no walls and no load")
        if self.what != "size" and (self.size is not None or self.description is not None or self.rules is not None):
            raise ValueError("only a study of a size names a size, a description and rules")
        if self.what != "size" and (len(self.values) > PART_SWEEP_CASES or any(v <= 0 for v in self.values)):
            raise ValueError(f"a sweep of a thickness or a load lists up to {PART_SWEEP_CASES} values, each above 0")
        if len(set(self.values)) != len(self.values):
            raise ValueError("a sweep lists each value once")
        return self


class PartSolveRequest(PartJobRequest):
    """A part's solve started as a job (ADR-0170): what every job on a part is sent, and `mesh_study`: true solves the part on three
    meshes, each finer everywhere by 1.5, and answers with the study (ADR-0189), or `sweep`: the part solved once for each value listed,
    the cases' numbers in its answer (ADR-0171 amendment 7), or drawn again at each value of a size and solved, the study beside its
    answer (ADR-0224); not both. A design or a repair is not sent either."""

    mesh_study: bool = False
    sweep: PartSweep | None = None

    @model_validator(mode="after")
    def a_study_or_cases(self) -> Self:
        if self.mesh_study and self.sweep is not None:
            raise ValueError("a solve asks for a mesh study or a sweep of cases, not both: run the study on one case")
        return self


class PartJobReceipt(Contract):
    """What every job on a part keeps of its request (ADR-0170), in its job's row and its run record: the STEP file's size and SHA-256,
    the SHA-256 of its map and setup as the setup's check read them (the `/v1/part-setups` record's own digest), and the element size
    asked for, never the file, its name, the map or the setup. The record of a solve that ran adds the counts of walls and regions."""

    bytes: int
    sha256: str
    setup_sha256: str
    element_size_mm: float | None


class PartSolveReceipt(PartJobReceipt):
    """What a part's solve keeps of its request (ADR-0170): what every job on a part keeps, and whether a mesh study was asked for
    (ADR-0189)."""

    mesh_study: bool = False


class PartSolveOutput(Contract):
    """A part's solve as it stands (ADR-0170): `queued` until a solver takes it, `running` with its stage (check, mesh, solve, read),
    then `done` with `result`, the part-result (`anisotropy.part-result.v1`: the mesh, the largest displacement, each wall's lowest
    strength ratio, each support's reaction, each load as applied, the checks that it balances), `failed` with `problem`, the sentence
    that says why the solve refused the part, or `stopped` when it did not finish, with what to do. `message` is shown as it is: the
    queue's words, the result in one line, the refusal, or what to do after a stop; the causes of a stop stay in the log. `early`
    (ADR-0170 amendment 3) is the part-result as the solve left it, given while the job still runs its second solver's check: the
    same numbers `result` will hold, with no second solver's check and no standing yet; left out before the solve has answered and
    once the job has ended, when `result` is the answer."""

    job_id: str
    state: Literal["queued", "running", "done", "failed", "stopped"]
    started_at: str
    finished_at: str | None = None
    stage: str | None = None
    stages_done: list[str] = []
    stages: list[str] = []
    message: str | None = None
    run_id: str | None = None
    result: dict[str, Any] | None = None
    problem: str | None = None
    early: dict[str, Any] | None = None


class PartDesignRequest(PartJobRequest):
    """A part's layup design started as a job (ADR-0174): a part's solve's request and `design`, the design ADR-0173 reads
    (`target_strength_ratio`, `material`, `dataset`, `ply_thickness_mm`, `most_plies`, `angles_degrees`, `regions`), judged by the fea
    package's own reader before any job starts, never here."""

    design: dict[str, Any]


class PartDesignReceipt(PartJobReceipt):
    """What a part's layup design keeps of its request (ADR-0174), as a part's solve keeps its own, and the SHA-256 of the design as
    sent: never the file, the map, the setup or the design."""

    design_sha256: str


class PartDesignOutput(PartSolveOutput):
    """A part's layup design as it stands (ADR-0174), in a part's solve's fields: `queued`, `running` with its stage (check, mesh,
    solve 1, size 1, ... solve 4: `stages` lists the most a design runs), `done` with `result`, the design (`anisotropy.part-design.v1`,
    ADR-0173: `designed`, or `fell short` with why, each region's layup chosen and the verifying solve's part-result), `failed` with
    `problem`, the design's or the solve's own sentence, or `stopped` with what to do."""


class PartRepairRequest(PartJobRequest):
    """A repair on a wall of a part started as a job (ADR-0176): a part's solve's request and `repair`, the repair ADR-0175 reads (`wall`,
    `at`, `damage_diameter_mm`, `kind`, `cut_from`, `steps`, `step_length_mm`, `plies_per_step`, `cover`, `patch`, `adhesive`), judged by
    the fea package's own reader (`part_repair.read_repair`) before any job starts, never here."""

    repair: dict[str, Any]


class PartRepairReceipt(PartJobReceipt):
    """What a repair on a wall of a part keeps of its request (ADR-0176), as a part's solve keeps its own, and the SHA-256 of the repair
    as sent: never the file, the map, the setup or the repair."""

    repair_sha256: str


class PartRepairOutput(PartSolveOutput):
    """A repair on a wall of a part as it stands (ADR-0176), in a part's solve's fields: `queued`, `running` with its stage (check, mesh,
    solve, site, repair), `done` with `result`, the repair (`anisotropy.part-repair.v1`, ADR-0175: the wall's load at the repair, the
    repair cut from the wall's own layup along it, and its hand working: the adhesive's elastic limit load beside that load, never the
    repair's strength), `failed` with `problem`, the repair's or the solve's own sentence, or `stopped` with what to do."""


class PartDamageRequest(PartJobRequest):
    """A damaged part started as a job (ADR-0237): a part's solve's request, `damage` (`wall`, `at_mm`, `diameter_mm` and `depth`), what
    the engineer states of the patch (`patch`; each value left out is suggested by the job) and `repaired`, false for the damaged part
    alone. Judged by the fea package's own reader (`damaged_part.read_asked`) before any job starts, never here."""

    damage: dict[str, Any]
    patch: dict[str, Any] | None = None
    repaired: bool = True

    def asked(self) -> dict[str, Any]:
        """What is asked of the part, as the fea package's reader takes it."""
        return {"damage": self.damage, **({} if self.patch is None else {"patch": self.patch}), "repaired": self.repaired}


class PartDamageReceipt(PartJobReceipt):
    """What a damaged part keeps of its request (ADR-0237), as a part's solve keeps its own, and the SHA-256 of the damage and the patch
    as sent: never the file, the map, the setup, the damage or the patch."""

    damage_sha256: str


class PartDamageOutput(PartSolveOutput):
    """A damaged part as it stands (ADR-0237), in a part's solve's fields: `queued`, `running` with its stage (check, mesh, undamaged,
    damaged, patch, repaired), `done` with `result`, the damaged part (`anisotropy.damaged-part.v1`: the load each state starts to fail
    at and carries, the patch with why each suggested value was chosen, what the numbers rest on and what is not in them), `failed`
    with `problem`, the reader's or the solve's own sentence, or `stopped` with what to do."""


class ImportedShapeResponse(Contract):
    """A flat panel read from a STEP file, as the fea package answered it, and what it would change (ADR-0147). `state` is `read` or
    `refused`; a refusal's `problem` says what the file holds, and `check` carries the plate's own check's words when it is the sizes
    that are refused. Read: `found` are the sizes in the plate's units (`units`, with the length's label `unit`), the hole's null for
    a panel with none; `file_unit` the unit the file states, in words; `length_from` how the length was told from the width (`axes`:
    the panel lies as the workspace draws a plate; `longer`: the longer side); `layup` the layup's thickness beside the file's, null
    while the material or the layup is not set; `then` what the plate's check would stop at with these sizes on a row that is not a
    size's. `changes` are the typed changes (ADR-0143) that set the size rows, a row that already holds the size left out, and `done`
    their lines; `digest` is the setup's they were worked out on and `content` the setup as it would then read. Nothing is changed
    here: the page applies the changes, or does not."""

    run_id: str | None
    state: Literal["read", "refused"]
    problem: str | None = None
    check: dict[str, Any] | None = None
    units: str | None = None
    unit: str | None = None
    found: dict[str, str | None] | None = None
    file_unit: str | None = None
    length_from: Literal["axes", "longer"] | None = None
    layup: dict[str, Any] | None = None
    then: dict[str, Any] | None = None
    changes: list[dict[str, Any]] = []
    done: list[str] = []
    digest: str | None = None
    content: dict[str, Any] | None = None
    seconds: float


class VersionResult(Contract):
    """A run's answer as a version keeps it: the package's reaction, largest displacement and first-ply failure, as the page printed them."""

    reaction: Annotated[str, Field(max_length=120)]
    displacement: Annotated[str, Field(max_length=120)]
    failure: Annotated[str, Field(max_length=120)]


class VersionRun(Contract):
    job: Annotated[str, Field(min_length=1, max_length=64)]
    result: VersionResult | None = None


class ModelVersionInput(Contract):
    """A version of a project's model as the page settled it (ADR-0113, kept by the server since ADR-0143)."""

    by: Literal["you", "assistant"] = "you"
    why: Annotated[str, Field(max_length=400)] | None = None
    changes: Annotated[list[Annotated[str, Field(max_length=400)]], Field(max_length=80)]
    form: dict[str, str]
    plate: dict[str, Any]

    @model_validator(mode="after")
    def small(self) -> Self:
        size = len(json.dumps({"form": self.form, "plate": self.plate}, ensure_ascii=False).encode("utf-8"))
        if size > VALUES_LIMIT_BYTES:
            raise ValueError(f"the setup is {size} bytes; a model's rows and lists are far below {VALUES_LIMIT_BYTES}")
        return self


class ModelVersionOutput(Contract):
    """A version as the page's history lists it (`ModelVersion` in `lib/model-versions.ts`)."""

    n: int
    at: str
    by: Literal["you", "assistant"]
    why: str | None
    changes: list[str]
    form: dict[str, Any]
    plate: dict[str, Any]
    run: VersionRun | None = None

    @classmethod
    def of(cls, row) -> "ModelVersionOutput":
        content = dict(row.content)
        run = None if row.job_id is None else VersionRun(job=row.job_id, result=None if row.result is None else VersionResult(**row.result))
        return cls(n=row.n, at=row.created_at.isoformat(), by=row.made_by, why=row.why, changes=list(row.changes),
                   form=dict(content.get("form") or {}), plate=dict(content.get("plate") or {}), run=run)


SetupChangesOutput.model_rebuild()
ShapeChangesOutput.model_rebuild()


# ----------------------------------------------------------------------------- the workspace's planner (ADR-0144)

class PlanRequest(Contract):
    """An engineer's sentence for the planner (ADR-0144): one call to the model reads it into a plan of typed tool steps."""

    ask: Message
    # a sentence of several cases is planned one case at a time: the words of each case planned before, as their plans gave them
    # (ADR-0144 amendment 5); empty for the first
    cases_done: Annotated[list[Annotated[str, Field(min_length=1, max_length=400)]], Field(max_length=8)] = []

    @model_validator(mode="after")
    def words(self) -> Self:
        if not self.ask.strip():
            raise ValueError("ask holds no words")
        return self


class PlanStep(Contract):
    """One step of a plan (`tests/fixtures/planner/`): its number from 1, the role it is shown under, the tool, the one line it shows (a
    change's line is the preview's), the engineer's words that ask for it (none for the server's `check` and `qa`), the regions it draws
    (a wing's: the part it changes), the typed change it makes (ADR-0143; a wing's `PlyChange`, a repair's `RepairChange`, ADR-0128 and
    ADR-0136) or a run's own request (a repair's `sweep` its `RepairSweep`, a `solve` its cut faces), the question an `answer` answers, and
    its state with a note once it has one. A coupon's `check` is the server's setup check; a wing's is its finite element check. A first
    draft's steps (ADR-0163) are its `template`, its typed shape changes (`set`, `scale`, `add`, `feature`, the rib and step actions) and
    the words it carries to FEA (`fea`). A part's steps (ADR-0171) are its setup's changes (`layup`, `hold`, `force`, `pressure`,
    `criterion`, `free`, `unload`), each with the change `part_planner.change_part_setup` makes and the walls it draws, the server's
    `check` of the setup, the `solve` and the answers; or, in place of the solve, the `design` of the layup (ADR-0174), whose step alone
    carries `design`, the design ADR-0173 reads, as the page sends it to `POST /v1/part-designs`, or a `repair` on one wall (ADR-0176),
    whose step alone carries `repair`, the repair ADR-0175 reads, as the page sends it to `POST /v1/part-repairs`. No other step has either
    key. A part that is one flat panel with one round hole may be opened as the open-hole coupon instead (`coupon`, ADR-0171 amendment 6):
    the plan's only step, carried by the page to the FEA page with the engineer's words."""

    n: int
    role: Literal["Geometry", "Setup", "Solver", "QA", "Report"]
    tool: Literal["hold", "move", "force", "pressure", "free", "unload", "row", "material", "size", "stack", "setting", "check", "run", "qa", "answer",
                  "add_plies", "remove_plies", "analyze", "layup", "criterion",
                  "describe", "set", "add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps", "sweep", "use_pick", "solve", "bond", "plies",
                  "template", "scale", "add", "feature", "add_rib", "remove_rib", "move_rib", "fea", "design", "repair", "coupon", "panel", "hole", "use_design", "change_size", "carry",
                  # every other step a planner may keep (`tests/test_tool_list.py` holds the list to the planners' tools): a part's
                  # stated material, point force, moment, acceleration, point read and bond of two walls, and its runs; a repair's gauge and weave; a bonded joint's `cases`, several of them side by side (ADR-0238)
                  "material", "point_force", "moment", "acceleration", "probe", "bond_walls", "change_material", "study", "cases", "buckling", "progressive", "gauge", "weave",
                  "damage",  # a damaged part worked undamaged, damaged and with a step patch (ADR-0237)
                  "compare",  # a bonded joint worked at several values of one input (ADR-0184 amendment 32)
                  "derive",  # a bonded joint's formula in letters (ADR-0184 amendment 38)
                  "improve",  # every input of a joint tried, and ranked by what it helps (ADR-0236 amendment 1)
                  "read_statement",  # a stated problem as read, which the engineer confirms (ADR-0233)
                  "read_repair"]  # a whole repair message as read, which the engineer confirms (ADR-0254)
    line: str
    quote: str | None
    regions: list[str]
    change: dict[str, Any] | None
    question: str | None
    state: Literal["planned", "running", "done", "failed", "skipped"]
    note: str | None
    design: dict[str, Any] | None = None
    repair: dict[str, Any] | None = None
    damage: dict[str, Any] | None = None  # a part's damage, its patch and whether it is repaired, as the page sends them (ADR-0237): on that step alone
    mesh_study: bool | None = None  # a part's solve the page asks on three meshes (ADR-0189 amendment 2): true on that step alone
    sweep: dict[str, Any] | None = None  # a part's solve the page asks once per value listed (ADR-0171 amendment 7): on that step alone
    # a part's solve the page asks as buckling (ADR-0171 amendment 11) or with its plies followed to failure (amendment 31): on that step alone
    analysis: Literal["buckling", "progressive"] | None = None
    # what following the plies to failure adds to the setup the page sends (its `setup`: the analysis, the law, the fracture energies
    # the sentence wrote) and the units the answer is also shown in (`shown_in`), ADR-0171 amendment 31: on that step alone
    progressive: dict[str, Any] | None = None
    # a coupon's or a plate's change whose value the server worked out from values the sentence writes (ADR-0207 amendment 2): the
    # working, also said in the step's line; on that step alone
    derived: str | None = None
    # the place and the quantity an answer of a confirmed reading reads, so the page reads it with no model (ADR-0233): on that step alone
    read: dict[str, Any] | None = None

    @model_serializer(mode="wrap")
    def _design_only_where_it_is(self, handler: SerializerFunctionWrapHandler):
        """Every step but a part's design or repair, or its solve as a mesh study, is written as before, with no `design`, `repair` or
        `mesh_study` key (or `sweep`, ADR-0171 amendment 7, a worked-out value's `derived`, ADR-0207 amendment 2, or `read`, ADR-0233), so no other kind's
        contract changes."""
        out = handler(self)
        for key in ("design", "repair", "damage", "mesh_study", "sweep", "analysis", "progressive", "derived", "read"):
            if out.get(key) is None:
                out.pop(key, None)
        return out


PlanState = Literal["proposed", "question", "refused", "unavailable", "capped", "approved", "running", "done", "stopped"]
# The tools whose steps change the model, the wing or the repair: their lines are a plan's `done`. A run's `change` is its own request.
CHANGING_TOOLS = frozenset({"hold", "move", "force", "pressure", "free", "unload", "row", "material", "size", "stack", "setting", "add_plies", "remove_plies", "change_material", "describe", "set", "add_steps",
                            "remove_steps", "set_steps", "regroup", "regroup_steps", "use_pick", "scale", "add", "feature", "add_rib",
                            "remove_rib", "move_rib", "layup", "criterion"})


class PlanRunChange(Contract):
    """A value of the run that a plan changes, as the wing it leaves has it (`now`) and as it was; none where one side has no such value."""

    what: str
    now: str | None
    was: str | None


class PlanRunValues(Contract):
    """Values a plan's run is sent, under what they are."""

    what: str
    values: list[str]


class PlanRunCard(Contract):
    """What a plan's card says of its run before the approval (ADR-0251), read from what the run is sent: each value the plan changes,
    why no run takes what it leaves (`stops`), the loads and conditions the run is worked at, and every other value."""

    changes: list[PlanRunChange]
    stops: str | None = None
    worked_at: list[PlanRunValues]
    rest: list[PlanRunValues]


class PlanPastJob(Contract):
    """A past job a plan's planner was shown beside the sentence (ADR-0222 amendment 7): the asker's own job closed as verified, by its
    project, its name and the day it was closed. The plan's card names it; nothing of its setup or its result is here."""

    job: str
    name: str | None
    closed: str | None

    @classmethod
    def read(cls, kept: Any) -> "list[PlanPastJob]":
        """The rows a plan's row keeps, read leniently: an entry that is not a past job's is left out, never an error on a plan's read."""
        text = lambda value: value if isinstance(value, str) and value.strip() else None  # noqa: E731
        return [cls(job=entry["job"], name=text(entry.get("name")), closed=text(entry.get("closed")))
                for entry in kept or [] if isinstance(entry, dict) and text(entry.get("job"))]


class ReadingRequest(Contract):
    """A stated problem to read into fields before anything is set up (ADR-0233), with the words the engineer added after seeing a
    reading of it, oldest first."""

    statement: Message
    added: Annotated[list[Annotated[str, Field(min_length=1, max_length=600)]], Field(max_length=8)] = []

    @model_validator(mode="after")
    def words(self) -> Self:
        if not self.statement.strip():
            raise ValueError("statement holds no words")
        return self


class ReadingChoices(Contract):
    """What the engineer picked among a reading's own choices, by the choice's key: "zero": "x"."""

    choices: Annotated[dict[Annotated[str, Field(max_length=40)], Annotated[str, Field(max_length=120)]], Field(max_length=20)] = {}


class ReadingOutput(Contract):
    """A stated problem as read (ADR-0233). `proposed` holds the `card`: each field's lines, state and flags, and whether it can be
    confirmed (`ready`), what must be answered first (`needs`), what the page cannot take (`cannot`), what is asked and not answered
    there (`left`) and the questions it answers. `refused`, `unavailable` and `capped` hold none, and the statement goes on as before."""

    id: str
    state: Literal["proposed", "refused", "unavailable", "capped", "approved"]
    statement: str
    card: dict[str, Any] | None
    reason: str | None
    writer: str
    model: str | None
    requests_left: int | None = None
    run_id: str | None = None


class ReadingConfirmed(Contract):
    """A confirmed reading: the project its setup was kept as, and the plan on it that checks, runs and answers, with the digest of the
    setup it was made on (`base`), which its approval names."""

    project: str
    plan: str
    base: str
    run_id: str | None = None


class RepairReadingConfirmed(Contract):
    """A confirmed repair (ADR-0254): the `page` that holds it, its `kind`, its `table` as that page keeps it (null where only its size could be
    worked), an answer to every question of the message in the order asked, each a value or the sentence that says why there is none, and the
    `limits` of what was worked."""

    page: Literal["repair", "scarf"]
    kind: Literal["external", "flush", "scarf"]
    table: dict[str, Any] | None
    answers: list[dict[str, Any]]
    limits: list[str]
    run_id: str | None = None


class PlanOutput(Contract):
    """A plan as the page reads it (`plan-proposed.json`, `plan-question.json`, `wing-plan-proposed.json`, `repair-plan-proposed.json`):
    what it plans on (`kind`: a coupon, a plate, a wing, a repair, a first `draft` of a part from one sentence, ADR-0163, or a `part`
    read from a STEP file, ADR-0171) and its project (null for a repair and a part, which the page holds, and for a draft, made on the
    CAD page only once applied), its steps and the preview's lines (`done`), the digest of the setup, the repair's description or the
    part's map and setup it was worked out on (`base`), the question asked back or why there is no plan (`reason`), the words not read,
    who wrote it, the job and version its approval made (a wing's check is its job, a part's solve its part-solve job; a wing's versions
    are the browser's), and how many planned requests the person has left today, every kind together (null when none are counted: a
    service token, or a server that keeps no count). `withheld` is true when the model's plans failed the
    checks (`refused`), as the guards' weekly view reads it (ADR-0139); `run_id` names the run record of the request that answered with it."""

    id: str
    kind: Literal["coupon", "plate", "wing", "repair", "draft", "part", "joint", "bolted", "scarf"]
    project: str | None
    ask: str
    state: PlanState
    steps: list[PlanStep]
    done: list[str]
    base: str
    question: str | None
    unread: list[UnreadPart]
    reason: str | None
    writer: str
    model: str | None
    job: str | None
    version: ModelVersionOutput | None
    requests_left: int | None
    created_at: str
    approved_at: str | None
    withheld: bool = False
    run_id: str | None = None
    # a sentence of several cases (ADR-0144 amendment 5): the words of each, in order, and the one this plan sets up; [] and null for one
    cases: list[str] = []
    case: str | None = None
    # the asker's own closed jobs the planner was shown beside the sentence (ADR-0222 amendment 7), for the card to name. A plan shown
    # none is answered without the key, so every plan made while memory at the start is off is answered as it always was.
    past_jobs: list[PlanPastJob] = []
    run_card: PlanRunCard | None = None  # what its card says of its run (ADR-0251); left out where the page's card does not say it

    @model_serializer(mode="wrap")
    def _says_only_what_there_is(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        answered = handler(self)
        for key in ("past_jobs", "run_card"):
            if not answered.get(key):
                answered.pop(key, None)
        return answered

    @classmethod
    def of(cls, row, version=None, requests_left: int | None = None) -> "PlanOutput":
        steps = [PlanStep(**step) for step in row.steps]
        return cls(id=str(row.id), kind=row.kind, project=None if row.project_id is None else str(row.project_id), ask=row.ask, state=row.state,
                   steps=steps, done=[step.line for step in steps if step.change is not None and step.tool in CHANGING_TOOLS], base=row.base,
                   question=row.question,
                   unread=[UnreadPart(**part) for part in row.unread], reason=row.reason, writer=row.writer, model=row.model, job=row.job_id,
                   version=None if version is None else ModelVersionOutput.of(version), requests_left=requests_left,
                   created_at=row.created_at.isoformat(), approved_at=None if row.approved_at is None else row.approved_at.isoformat(),
                   withheld=row.state == "refused", cases=list(getattr(row, "cases", None) or []), case=getattr(row, "case_words", None),
                   past_jobs=PlanPastJob.read(getattr(row, "past_jobs", None)), run_card=getattr(row, "run_card", None))


class ApproveRequest(Contract):
    """A plan approved (ADR-0144): `base` is the plan's own, so the changes apply only to the setup they were worked out on."""

    base: Annotated[str, Field(min_length=64, max_length=64)]


class PlanRun(Contract):
    """A run an approval carried, by its step: a wing's hand calculation (`analyze`, as `/v1/wings/analyze` answers it) or its finite
    element check as started (`check`: the job as `/v1/wings/checks` answers it, polled there by its id), a repair's sweep (as
    `/v1/repairs/sweeps` answers it, never solved there: a solve is a step of its own), its solve (`headline` and `report`, as
    `/v1/repairs/solve`, and after the sweep's pick `check`, what the slice makes of the pick, as the sweep's own check) or its bond
    (`headline` and `report`, as `/v1/repairs/bond`). Every number is the engine's or the solver's."""

    n: int
    tool: Literal["analyze", "check", "sweep", "solve", "bond"]
    answer: dict[str, Any]


class ApproveOutput(Contract):
    """What an approval did (`approve-running.json`, `wing-approve.json`): the plan as it then stands, the project with its new setup, the
    version kept (null for a wing, whose versions are the browser's, ADR-0122), the coupon job started (null when the plan stopped before
    its run, or has none), the setup check (null when none ran) and the runs the server carried (a wing's hand calculation and check)."""

    plan: PlanOutput
    project: ProjectOutput
    version: ModelVersionOutput | None
    job: CouponJobOutput | None
    check: CouponCheckResponse | None
    runs: list[PlanRun] = []
    run_id: str | None = None


class RepairPlanRequest(PlanRequest):
    """An engineer's sentence on a repair (ADR-0144, build step 5) with the repair's description as the page holds it (the JSON object of a
    repair file, ADR-0135): a repair is not a kept project, so the description comes with the sentence. An empty one is a conversation where
    no repair is stated yet (ADR-0136 amendment 10): the sentence then states one, and what it leaves out is asked for."""

    repair: dict[str, Any]

    @model_validator(mode="after")
    def stated(self) -> Self:
        repair_stated(self.repair)
        return self


def repair_stated(repair: dict[str, Any]) -> None:
    """A repair's description as a request carries it: no bigger than a repair's description can be; empty where none is stated yet."""
    size = len(json.dumps(repair, ensure_ascii=False).encode("utf-8"))
    if size > VALUES_LIMIT_BYTES:
        raise ValueError(f"the repair is {size} bytes; a repair's description is far below {VALUES_LIMIT_BYTES}")


class JointPlanRequest(PlanRequest):
    """An engineer's sentence on a bonded joint (ADR-0184 amendment 2) with the joint's table as the page holds it: a joint is not a kept
    project, so the table comes with the sentence. An empty table is a conversation where no joint is stated yet (amendment 31): the
    sentence then states one, and what it leaves out is asked for."""

    joint: dict[str, Any]

    @model_validator(mode="after")
    def stated(self) -> Self:
        _joint_held(self.joint)
        return self


def _joint_held(joint: dict[str, Any]) -> None:
    """A joint's table as the page sends it, refused by its size before it is digested or read; empty where none is stated yet."""
    size = len(json.dumps(joint, ensure_ascii=False).encode("utf-8"))
    if size > VALUES_LIMIT_BYTES:
        raise ValueError(f"the joint is {size} bytes; a joint's table is far below {VALUES_LIMIT_BYTES}")


class JointAdvanceIn(Contract):
    """One step of a joint's request (ADR-0191 amendment 11): the table as the page holds it now."""

    joint: dict[str, Any]

    @model_validator(mode="after")
    def stated(self) -> Self:
        _joint_held(self.joint)
        return self


class JointStageChangeIn(JointAdvanceIn):
    """What the engineer wants changed in a joint's stage that waits for approval, with the table as the page holds it now."""

    change: Message


class JointApproveRequest(Contract):
    """A joint's plan approved: the table as the page holds it now, whose digest must be the plan's `base`, and that `base`."""

    joint: dict[str, Any]
    base: Annotated[str, Field(min_length=64, max_length=64)]

    @model_validator(mode="after")
    def stated(self) -> Self:
        _joint_held(self.joint)
        return self


class JointApproveOutput(Contract):
    """What a joint's approval did (`joint-approve.json`): the plan as it then stands, the joint's table its description leaves, which the
    page takes as the joint it holds, and that joint worked by hand (`joint_report`, as `/v1/joints/analyze` answers it)."""

    plan: PlanOutput
    joint: dict[str, Any]
    report: dict[str, Any] | None  # none where the plan only wrote a formula and no joint is stated in values (ADR-0184 amendment 38)
    run_id: str | None = None


class BoltedPlanRequest(PlanRequest):
    """An engineer's sentence on a bolted joint or patch (ADR-0236) with the joint's table as the conversation holds it, as a bonded joint's
    comes. The table may be empty, or lack values still to be stated."""

    bolted: dict[str, Any]

    @model_validator(mode="after")
    def stated(self) -> Self:
        _joint_held(self.bolted)
        return self


class BoltedApproveRequest(Contract):
    """A bolted joint's plan approved: the table as the page holds it now, whose digest must be the plan's `base`, and that `base`."""

    bolted: dict[str, Any]
    base: Annotated[str, Field(min_length=64, max_length=64)]

    @model_validator(mode="after")
    def stated(self) -> Self:
        _joint_held(self.bolted)
        return self


class BoltedApproveOutput(Contract):
    """What the approval did: the plan as it then stands; the table its description leaves, which the page takes as the joint it holds;
    the joint worked by hand (`bolted_report`), or null with what is still `missing` and the one `question` that asks for it; and each
    comparison by its step's number (`compare_bolted`, or why it was refused)."""

    plan: PlanOutput
    bolted: dict[str, Any]
    report: dict[str, Any] | None
    missing: list[str]
    question: str | None
    compared: dict[int, dict[str, Any]]
    engine_version: str
    run_id: str | None = None


class ScarfPlanRequest(PlanRequest):
    """An engineer's sentence on a flush scarf repair or a scarf joint (ADR-0243 amendment 2) with the scarf's table as the conversation holds it, as a
    bolted joint's comes. The table may be empty, or lack values still to be stated."""

    scarf: dict[str, Any]

    @model_validator(mode="after")
    def stated(self) -> Self:
        _joint_held(self.scarf)
        return self


class ScarfApproveRequest(Contract):
    """A flush scarf's plan approved: the table as the page holds it now, whose digest must be the plan's `base`, and that `base`. `confirmed` is
    the engineer's yes to the values the plan would work, which a new statement waits for (ADR-0243 amendment 8)."""

    scarf: dict[str, Any]
    base: Annotated[str, Field(min_length=64, max_length=64)]
    confirmed: bool = False

    @model_validator(mode="after")
    def stated(self) -> Self:
        _joint_held(self.scarf)
        return self


class ScarfApproveOutput(Contract):
    """What the approval did: the plan as it then stands; the table its description leaves, which the page takes as the scarf it holds; the
    scarf worked by hand (`scarf_report`), or null with what is still `missing` and the one `question` that asks for it, or null with nothing
    missing where the one input left open is the one compared; and each comparison by its step's number (`compare_scarf`, or why it was refused).
    With `confirm` nothing was approved and no result is given: it is what the page shows of the plan's values (`scarf_confirm.shown_first`), with
    `scarf` the table they make, for the engineer's yes (ADR-0243 amendment 8)."""

    plan: PlanOutput
    scarf: dict[str, Any]
    report: dict[str, Any] | None
    missing: list[str]
    question: str | None
    compared: dict[int, dict[str, Any]]
    confirm: dict[str, Any] | None = None
    engine_version: str
    run_id: str | None = None


class RepairApproveRequest(Contract):
    """A repair's plan approved: the description as the page holds it now, whose digest must be the plan's `base`, and that `base`.
    The description is held to the plan request's rule (no bigger than a repair's description), checked before the
    digest is worked out."""

    repair: dict[str, Any]
    base: Annotated[str, Field(min_length=64, max_length=64)]

    @model_validator(mode="after")
    def stated(self) -> Self:
        repair_stated(self.repair)
        return self


class RepairApproveOutput(Contract):
    """What a repair's approval did (`repair-approve.json`): the plan as it then stands, the repair's description after its changes and
    the sweep's pick, which the page takes as the repair it holds, and the answer of each run the server carried (`runs`)."""

    plan: PlanOutput
    repair: dict[str, Any]
    runs: list[PlanRun]
    run_id: str | None = None


STEP_NOTE_LIMIT = 400  # the characters a reported step's note keeps


def note_within(note: str) -> str:
    """A step's note kept to `STEP_NOTE_LIMIT` characters: a longer one is cut after the last whole word that fits and ends with an
    ellipsis, so a long line (a second solver's list of values) is kept, shortened, and never refuses the report (ADR-0144 amendment 22)."""
    if len(note) <= STEP_NOTE_LIMIT:
        return note
    cut = note[:STEP_NOTE_LIMIT - 1]
    space = cut.rfind(" ")
    if space > STEP_NOTE_LIMIT // 2:
        cut = cut[:space]
    return cut.rstrip(" ,;:.") + "\u2026"


class StepReport(Contract):
    """A step the page carries (`run`, `qa`, `answer`) reported as it goes: its state and a note, a longer one kept to its first
    `STEP_NOTE_LIMIT` characters (ADR-0144 amendment 22): a report refused for its note's length left its step planned and the plan
    waiting on it for good."""

    state: Literal["running", "done", "failed", "skipped"]
    note: Annotated[str, Field(max_length=STEP_NOTE_LIMIT)] | None = None

    @field_validator("note", mode="before")
    @classmethod
    def _note_kept_short(cls, note: Any) -> Any:
        return note_within(note) if isinstance(note, str) else note


class PartPick(Contract):
    """One place clicked on the model of a part (ADR-0255): a wall, or an edge, a hole or a corner of one, with its `id` in the part map
    (a corner's is its two edges, `E1/E2`), its size as the map writes it (an edge's length, a round hole's diameter or a cutout's larger
    size, a wall's area in mm2, a corner's angle in degrees), its position (`centre_mm`), and where the pointer was (`at_mm`). A number
    alone is never taken: the place is matched by its size and position too (`part_clicks.found`)."""

    is_: Annotated[Literal["wall", "edge", "hole", "corner"], Field(alias="is")]
    wall: Annotated[str, Field(pattern=r"^W\d{1,4}$")]
    id: Annotated[str | None, Field(pattern=r"^(?:E\d{1,5}(?:/E\d{1,5})?|H\d{1,5})$")] = None
    size: float
    centre_mm: Annotated[list[float], Field(min_length=3, max_length=3)]
    at_mm: Annotated[list[float], Field(min_length=3, max_length=3)] | None = None

    @model_validator(mode="after")
    def named(self) -> Self:
        shape = {"wall": self.id is None, "edge": bool(self.id) and self.id[0] == "E" and "/" not in self.id,
                 "hole": bool(self.id) and self.id[0] == "H", "corner": bool(self.id) and "/" in self.id}
        if not shape[self.is_]:
            raise ValueError(f"a clicked {self.is_} has {'no id of its own' if self.is_ == 'wall' else 'an id of its kind'}")
        return self


# the places clicked for a message, in the order clicked (ADR-0255); null from a page that sends none
PartPicks = Annotated[list[PartPick], Field(max_length=60)] | None  # a message's 12 at most, with those of the messages it answers


def picks_sent(picks: list[PartPick] | None) -> list[dict[str, Any]] | None:
    """The clicks as `part_clicks` reads them."""
    return None if picks is None else [pick.model_dump(by_alias=True) for pick in picks]


class PartPlanRequest(PlanRequest):
    """An engineer's sentence on a part read from a STEP file (ADR-0171), with its part map as `/v1/part-maps` answered it and its setup
    as the page holds it (`anisotropy.part-setup.v1`, ADR-0168): a part is not a kept project, so both come with the sentence, and the
    request is read with `PART_SETUP_LIMIT_BYTES` before it is parsed."""

    part_map: dict[str, Any]
    setup: dict[str, Any]
    # the damage and the patch of the damaged part the page last ran (ADR-0237): a sentence that changes one value keeps the others
    damaged: dict[str, Any] | None = None
    picks: PartPicks = None
    # where this message's words begin after an earlier one's it answers, whose clicked places are written out already
    since: Annotated[int, Field(ge=0, le=100_000)] = 0


def _map_with_setup(part_map: Any, setup: Any) -> None:
    if (part_map is None) != (setup is None):
        raise ValueError("a part's map and its setup come together, or neither when no part is held yet")


class PartDesignHeld(Contract):
    """The library design a held part is, as the page's model names it (ADR-0215): the design's `id`, its named `sizes` as the part
    has them, and `description`, the `anisotropy.drawn-part.v2` that draws the part at those sizes. With it the part's sizes can be
    changed by a sentence."""

    id: Annotated[str, Field(min_length=1, max_length=200)]
    sizes: dict[str, float]
    description: dict[str, Any]
    # what the engineer lets change of the sizes (ADR-0224 amendment 1): each size false (fixed) or the range it may take; a size left
    # out may take any value
    may_change: dict[str, Any] | None = None

    @model_validator(mode="after")
    def limits(self) -> Self:
        if self.may_change is not None:
            problem = size_limits_problem(self.may_change, self.sizes)
            if problem:
                raise ValueError(problem)
        return self


class PartRequestIn(PlanRequest):
    """A part's sentence to be worked as stages (ADR-0191 amendment 11): with the part's map and setup as the page holds them, or
    with neither when the part is still to be drawn from the sentence (ADR-0206 amendment 9: a statement in words, no file). `project`
    is the kept model it is asked on when the page keeps one (amendment 7): the request then goes with that model and is deleted with
    it. A kept model always has its part."""

    part_map: dict[str, Any] | None = None
    setup: dict[str, Any] | None = None
    project: uuid.UUID | None = None
    design: PartDesignHeld | None = None
    damaged: dict[str, Any] | None = None  # the damaged part the page last ran, as a part's plan takes it (ADR-0237)
    picks: PartPicks = None
    # where this message's words begin after an earlier one's it answers, whose clicked places are written out already
    since: Annotated[int, Field(ge=0, le=100_000)] = 0

    @model_validator(mode="after")
    def held(self) -> Self:
        _map_with_setup(self.part_map, self.setup)
        if self.part_map is None and self.project is not None:
            raise ValueError("a kept model has its part: send its map and setup with it")
        if self.part_map is None and self.design is not None:
            raise ValueError("a design is of a part held: send its map and setup with it")
        return self


class PartAdvanceIn(Contract):
    """One step of a part's request (ADR-0191 amendment 11): the map and the setup as the page holds them now; neither while the
    request's part is still to be drawn (ADR-0206 amendment 9)."""

    part_map: dict[str, Any] | None = None
    setup: dict[str, Any] | None = None
    # the kept model the drawn part became (ADR-0206 amendment 10): a request asked before its part is named on it once, from here on
    project: uuid.UUID | None = None
    design: PartDesignHeld | None = None
    damaged: dict[str, Any] | None = None  # the damaged part the page last ran, as a part's plan takes it (ADR-0237)
    # the part's latest done solve, as the page holds it (ADR-0221 amendment 1): what a Verification stage reads when no earlier
    # stage of the request solved the part
    job_id: Annotated[str | None, Field(pattern=r"^[0-9a-fA-F-]{32,36}$")] = None
    picks: PartPicks = None  # the places clicked for the request's sentence, and for a change of its stage, as clicked

    @model_validator(mode="after")
    def held(self) -> Self:
        _map_with_setup(self.part_map, self.setup)
        if self.project is not None and self.part_map is None:
            raise ValueError("a kept model has its part: send its map and its setup with it")
        if self.part_map is None and self.design is not None:
            raise ValueError("a design is of a part held: send its map and its setup with it")
        return self


class PartStageDrawIn(Contract):
    """What a shape stage's drawing is sent (ADR-0215): nothing for a part stated in words; for named sizes changed on a part held,
    `setup`, the part's setup as the page holds it, carried over to the part drawn again, and `part_map`, the map it is stated on."""

    setup: dict[str, Any] | None = None
    part_map: dict[str, Any] | None = None


class PartStageRoundIn(PartAdvanceIn):
    """The engineer's word to go on at a Verification stage that waits (ADR-0221 amendment 1): the yes to the pass rule it proposed,
    which works the first round; after a round's question, to check further; after a step a round offered and the engineer does not
    want, to go on without it. With the map and the setup the solve read was given."""


class PartStageChangeIn(PartAdvanceIn):
    """A part's waiting stage planned again: what the engineer wants changed, in their words, with the map and the setup."""

    change: Message


class PartPlanReceipt(Contract):
    """What the run record keeps of a part's plan asked for (ADR-0171): the sentence, and the size and SHA-256 of the map and the setup
    as the checker reads them; never the map or the setup, whose names are the customer's."""

    ask: str
    bytes: int
    sha256: str


class PartApproveRequest(Contract):
    """A part's plan approved: the map and the setup as the page holds them now, whose digest must be the plan's `base`, and that
    `base`."""

    part_map: dict[str, Any]
    setup: dict[str, Any]
    base: Annotated[str, Field(min_length=64, max_length=64)]


class PartApproveReceipt(Contract):
    """What the run record keeps of a part's approval asked for: the `base` sent, and the size and SHA-256 of the map and the setup."""

    base: str
    bytes: int
    sha256: str


class PartCheckOutput(Contract):
    """The setup's check of a part's setup as an approval leaves it (`anisotropy.part-setup-check.v1`, ADR-0168): `ready`, or
    `incomplete` with its problems. It is worked on the map with no name in it (R-11), so a wall's or a body's name is null in it."""

    state: Literal["ready", "incomplete"]
    check: dict[str, Any]


class PartApproveOutput(Contract):
    """What a part's approval did (`part-approve.json`): the plan as it then stands (its changes done; its check done, or the plan
    stopped there with the check's problems; its solve and answers the page's to carry), the setup its changes leave, which the page
    takes as the part's setup, and that setup's check."""

    plan: PlanOutput
    setup: dict[str, Any]
    check: PartCheckOutput
    run_id: str | None = None


class PartStepReport(StepReport):
    """A step of a part's plan reported as the page carries it (ADR-0171): the solve, with the part-solve job the page started for it
    (`POST /v1/part-solves`) and how it ended, or in its place the design or the repair with its own job (ADR-0174, ADR-0176), and the
    answers. Only the run names a job, by its id: a UUID as JSON writes one, a string (`strict=False` for this field alone, as the route's
    body is read as Python, where a strict UUID is no string)."""

    job: Annotated[uuid.UUID, Field(strict=False)] | None = None


class CouponValuesOutput(Contract):
    """A coupon's rows as the values object the studio edits (ADR-0051): the inverse of the form's reading."""

    name: str
    values: dict[str, Any]


class UploadTokenInput(Contract):
    """A token for the connector (ADR-0094 part 6): the name its owner tells it from the others by, such as the machine it is for."""

    name: Annotated[str, Field(max_length=100)] = ""


class UploadTokenOutput(Contract):
    """A token as the API keeps it: never the token itself, only its last characters."""

    id: str
    name: str
    hint: str
    created_at: str
    last_used_at: str | None
    revoked_at: str | None

    @classmethod
    def of(cls, row) -> "UploadTokenOutput":
        return cls(id=str(row.id), name=row.name, hint=row.hint, created_at=row.created_at.isoformat(),
                   last_used_at=None if row.last_used_at is None else row.last_used_at.isoformat(),
                   revoked_at=None if row.revoked_at is None else row.revoked_at.isoformat())


class UploadTokenCreated(UploadTokenOutput):
    """A token just created, with the token itself: shown this once and never again, because only its SHA-256 is kept."""

    token: str

    @classmethod
    def with_token(cls, row, token: str) -> "UploadTokenCreated":
        return cls(**UploadTokenOutput.of(row).model_dump(), token=token)


class PairingCode(Contract):
    """A one-time code that connects a machine to the requester's account (ADR-0094 amendment 1): in this answer and nowhere else,
    good for `minutes` and for one swap."""

    code: str
    expires_at: str
    minutes: int


class PairInput(Contract):
    """What a machine sends to be connected: the code its user's page handed it, and the name the token will carry. With `look`,
    nothing is swapped: the answer says whose account the code is for, so the machine can ask its user first."""

    code: Annotated[str, Field(min_length=20, max_length=200)]
    name: Annotated[str, Field(max_length=100)] = ""
    look: bool = False


class Paired(Contract):
    """The answer to a machine: whose account it is (`owner`: the signed-in email, or the local actor) and, once swapped, the upload
    token, shown this once."""

    owner: str
    token: str | None = None
    token_id: str | None = None
    name: str | None = None


class AbaqusExchange(Contract):
    """What the page's card needs to know before it offers anything (ADR-0094 step 6): whether this API keeps uploads at all, whether
    the connector's own route can be reached with an upload token (always without a sign-in in front; behind Cloudflare Access only
    when the setting opens it), and the limits a person meets."""

    uploads: bool
    connector_route: bool
    max_bundle_bytes: int
    max_uploads: int
    max_tokens: int
    connector_version: str | None = None  # the connector this API hands out, and the SHA-256 recorded for that version's zip (amendment 3)
    connector_sha256: str | None = None


class UploadDocument(Contract):
    """The document of an upload's comparison, written and kept (ADR-0094 step 7). The page asks for this first, so that it can say
    that the document is being written, and then follows the link to the file under `filename`."""

    upload_id: str
    compared_at: str
    filename: str


class UploadOutput(Contract):
    """An upload from Abaqus as the API keeps it (ADR-0094 part 6): whose it is, the bundle's identity, what the check found in it, and,
    once it stood beside a run of ours, that job with the verdict and the comparison as `fea/tools/abaqus_upload.py compare` wrote it.
    `not_compared` says why no comparison was made. A list leaves `facts` and `comparison` out; read the upload by its id for them."""

    id: str
    actor: str
    user_email: str | None
    token_id: str | None
    created_at: str
    bundle_sha256: str
    bundle_bytes: int
    units: str
    job: str | None
    coupon: str | None
    in_scope: bool
    may_train: bool
    job_id: str | None
    verdict: Literal["agrees", "differs", "incomplete", "refused"] | None
    compared_at: str | None
    not_compared: str | None
    facts: dict[str, Any] | None = None
    comparison: dict[str, Any] | None = None

    @classmethod
    def of(cls, row, full: bool = True) -> "UploadOutput":
        return cls(id=str(row.id), actor=row.actor, user_email=row.user_email, token_id=None if row.token_id is None else str(row.token_id),
                   created_at=row.created_at.isoformat(), bundle_sha256=row.bundle_sha256, bundle_bytes=row.bundle_bytes, units=row.units, job=row.job,
                   coupon=row.coupon, in_scope=row.in_scope, may_train=row.may_train, job_id=None if row.job_id is None else str(row.job_id),
                   verdict=row.verdict, compared_at=None if row.compared_at is None else row.compared_at.isoformat(), not_compared=row.not_compared,
                   facts=dict(row.facts) if full else None, comparison=dict(row.comparison) if full and row.comparison is not None else None)


class WingRequest(Contract):
    """A wing to work by hand (ADR-0115, ADR-0118): its description as the JSON object of a wing file, or the file's TOML text, in
    the file's own units. The engine reads it with the same rules as a file on disk and refuses anything unknown or missing."""

    wing: dict[str, Any] | None = None
    toml: Annotated[str, Field(min_length=1, max_length=200_000)] | None = None

    @model_validator(mode="after")
    def exactly_one_form(self) -> Self:
        if (self.wing is None) == (self.toml is None):
            raise ValueError("Give exactly one of wing (a JSON object) or toml (the wing file's text)")
        return self


class WingCheckRequest(WingRequest):
    """A wing's finite element check (ADR-0119): the wing as for its hand calculation, and the wing project it is run for (ADR-0122),
    whose row then lists the check; a project unknown or not the requester's is ignored, so a wing the browser alone knows still runs."""

    project_id: Annotated[str, Field(pattern=UUID_PATTERN)] | None = None


class WingChangeRequest(WingRequest):
    """A change of plies to preview on a wing (ADR-0128): the wing as for its hand calculation, and the change, plies of one angle added to
    or taken from one part over a stretch of the half span. The wing sent is never kept or changed."""

    change: PlyChange


class WingChangePreview(Contract):
    """A change worked before it is applied (ADR-0128): the change in one sentence, the wing file it gives, the summary of the wing as it is
    and as changed (the passes, the lowest margin and where, each check's lowest margin, mass, tip deflection and first bending frequency,
    in the file's units), and the design rules of the part changed. Applying it is the engineer's tap on the page."""

    run_id: str | None = None
    engine_version: str
    change: dict[str, Any]
    words: str
    wing: dict[str, Any]
    before: dict[str, Any]
    after: dict[str, Any]
    units: dict[str, Any]
    rules: list[dict[str, Any]]


class WingSuggestion(Contract):
    """One change to try after a wing's result (ADR-0165): `found` with the change, `none` with the reason. The lowest margin it answers
    (the check, case, member, station, ply and mode), whether the wing passes, the basis of the pick (`passes`: the lightest change
    that makes every margin zero or more; `closest`: none tried does, the one that raises the lowest margin most; `per_mass`: the most
    margin for each unit of mass added), the suggestion as a change preview gives it (the changes, their sentences, the wing file they
    give, the summary after, the margin and mass added, the part's design rules), what else was tried and why it was not picked, and
    how long the hand calculations took. Every number is the engine's, in the file's units. Applying it is the engineer's tap."""

    run_id: str | None = None
    engine_version: str
    state: Literal["found", "none"]
    lowest: dict[str, Any] | None = None
    passes: bool | None = None
    units: dict[str, Any]
    seconds: float
    basis: Literal["passes", "closest", "per_mass"] | None = None
    before: dict[str, Any] | None = None
    suggestion: dict[str, Any] | None = None
    tried: list[dict[str, Any]] = []
    reason: str | None = None


class WingAnswer(Contract):
    """The hand calculation of a wing (ADR-0118): the description as the engine read it, the results in the file's units as
    `wing_report` gives them, and what a page draws (`wing_views`)."""

    run_id: str | None = None
    engine_version: str
    wing: dict[str, Any]
    report: dict[str, Any]
    views: dict[str, Any]
    situations: list[str] = Field(default_factory=list, description=(
        "The Layup agent's situations of the design rules the wing's layups do not meet (ADR-0210 amendment 1)"))
    skills: list[dict[str, Any]] = Field(default_factory=list, description=(
        "The Layup agent's skills that load on them, each {name, when, says, on: the situations it loads on}"))


class WingCheckOutput(Contract):
    """A wing's finite element check as it stands (ADR-0119): `queued` until a solver takes it, `running` with its stage (build, solve,
    modes), then `done` with the check's report in the wing file's units, `refused` with the reason the description cannot be checked,
    or `stopped` with what to do. `message` is shown as it is; the causes of a stop stay in the log."""

    job_id: str
    state: Literal["queued", "running", "done", "stopped", "refused"]
    wing: str | None = None
    started_at: str
    finished_at: str | None = None
    stage: str | None = None
    stages_done: list[str] = []
    stages: list[str] = []
    message: str | None = None
    run_id: str | None = None
    report: dict[str, Any] | None = None


class WingShapeAnswer(Contract):
    """A wing's shape for a CAD program (ADR-0116, ADR-0118): its STEP file's text, in millimetres with every part named, and the
    part table in the wing file's units: each part's layup, the thickness to thicken it to, its area and mass."""

    run_id: str | None = None
    step: str
    parts: dict[str, Any]


class WingShapeChangesRequest(WingRequest):
    """Typed changes to a wing's shape to preview (ADR-0150): the wing as for its hand calculation, and the changes, made in order on a
    copy, every one or none. The wing sent is never kept or changed."""

    changes: Annotated[list[WingShapeChange], Field(min_length=1, max_length=MAX_WING_SHAPE_CHANGES)]


class WingShapeChangesOutput(Contract):
    """Shape changes worked out on a wing before they are applied (ADR-0150): `ok` (every change made) or each refusal with the change it
    came from; one line per change, with its arithmetic; notes on what the changes leave as it was; the wing file after; its shape as CAD
    reads it; the parts its shape was built of; what the description, the shape and the hand calculation say of it (`judged`); the hand
    calculation's summary before and after; the digest of the wing as sent; and how long it took, in all and by part."""

    run_id: str | None = None
    engine_version: str
    ok: bool
    done: list[str]
    notes: list[str]
    refused: list[dict[str, Any]]
    wing: dict[str, Any]
    shape: dict[str, Any]
    parts: dict[str, Any] | None
    judged: dict[str, Any]
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    digest: str
    seconds: float
    timings: dict[str, float]



class RepairRequest(Contract):
    """A stepped patch repair to work (ADR-0131, ADR-0135): its description as the JSON object of a repair file, or the file's TOML
    text, in the file's own units. The engine reads it with the same rules as a file on disk and refuses anything unknown or missing."""

    repair: dict[str, Any] | None = None
    toml: Annotated[str, Field(min_length=1, max_length=200_000)] | None = None

    @model_validator(mode="after")
    def exactly_one_form(self) -> Self:
        if (self.repair is None) == (self.toml is None):
            raise ValueError("Give exactly one of repair (a JSON object) or toml (the repair file's text)")
        return self


class RepairSolveRequest(RepairRequest):
    """A repair whose slice is to be solved (ADR-0132, ADR-0135): the repair as for its hand calculation, and whether the adhesive on the
    cut faces of a flush repair carries load (`bonded`) or nothing (`open`, ADR-0132's choice unless said)."""

    cut_faces: Literal["open", "bonded"] = "open"


class RepairScaleRequest(RepairRequest):
    """A solved slice's answer asked for at another load (ADR-0132 amendment 5): the repair at its new load, the repair the slice was
    solved for (`solved_for`, the same but for its load), and the slice's own report as the solve answered it (`report`)."""

    cut_faces: Literal["open", "bonded"] = "open"
    solved_for: dict[str, Any]
    report: dict[str, Any]

    @field_validator("report")
    @classmethod
    def report_size(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(value)) > SLICE_REPORT_LIMIT_BYTES:
            raise ValueError(f"The report is over {SLICE_REPORT_LIMIT_BYTES} bytes; a solved slice's is far below")
        return value


class RepairAnswer(Contract):
    """The hand calculation of a repair (ADR-0135): the description as the engine read it, what it works out to in the file's units as
    `repair_report` gives it (sizes, the slice's rectangles, areas, volumes, the lap and its answer), what a page draws beside the
    rectangles (`repair_views`), what a solve of the slice still needs (`solve_needs`, empty when it can be solved), what following
    the bond until it lets go still needs (`bond_needs`, ADR-0140) and what carrying the repair until its plies and its bond cannot
    hold the load still needs (`ply_needs`, ADR-0141 amendment 1). `standing` is the hand calculation judged by its own checks (ADR-0208):
    each check, the situations they found, whether the hand calculation's answer stands, and the Repair agent's skills for those
    situations."""

    run_id: str | None = None
    engine_version: str
    repair: dict[str, Any]
    report: dict[str, Any]
    views: dict[str, Any]
    needs: list[dict[str, str]]
    bond_needs: list[dict[str, str]] = []
    ply_needs: list[dict[str, str]] = []
    standing: dict[str, Any] | None = None


class JointRequest(Contract):
    """A bonded joint to work by hand (ADR-0184): its table as a JSON object, or its TOML text, in its own units. The engine reads it with
    its own rules (`anisotropy_engine.joint`) and refuses anything unknown or missing."""

    joint: dict[str, Any] | None = None
    toml: Annotated[str, Field(min_length=1, max_length=200_000)] | None = None

    @model_validator(mode="after")
    def exactly_one_form(self) -> Self:
        if (self.joint is None) == (self.toml is None):
            raise ValueError("Give exactly one of joint (a JSON object) or toml (the joint's table as text)")
        return self


class JointAnswer(Contract):
    """A bonded joint worked by hand (ADR-0184): the table as the engine read it and `joint_report` in its units: for each adhesive, the
    joint under the load stated and at the adhesive's elastic limit load, with the shear stress at the stations and each adherend's
    force at every step boundary; an adhesive with its plastic strain stated also at the load it fails at, with its strain and the lengths
    that have yielded (amendment 21); and, where an adherend's strength along the load is stated, what fails first, at what load and where, with
    what was not checked (`breaks`, amendment 28), or, where it is stated by its plies, the first ply to fail and how (amendment 29)."""

    run_id: str | None = None
    engine_version: str
    joint: dict[str, Any]
    report: dict[str, Any]


class JointCheckRequest(JointRequest):
    """A bonded joint whose hand-worked answer is to be checked by its solid model (ADR-0231 amendment 3): the joint as for the hand
    calculation, which of its adhesives (counted from 1), and what a solid needs that the table does not state: the width modelled, in
    the table's length unit, and the three Poisson's ratios. None of these is guessed (ADR-0003)."""

    adhesive: Annotated[int, Field(ge=1, le=8)] = 1
    width: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    poisson_load_in: Annotated[float, Field(ge=0, lt=0.5)]
    poisson_load_out: Annotated[float, Field(ge=0, lt=0.5)]
    poisson_adhesive: Annotated[float, Field(ge=0, lt=0.5)]


class JointCheckAnswer(Contract):
    """A bonded joint's hand-worked answer checked by its solid model (ADR-0231 amendment 3): the check in one line, and the report in
    the table's units: the solid under the hand calculation's assumptions held to the hand answer (`hand_assumptions`), the solid as
    stated on its series of meshes with what settled (`solid`), and the two answers side by side (`beside`)."""

    run_id: str | None = None
    headline: str
    report: dict[str, Any]


class JointComparedValue(Contract):
    """One value a joint is compared at, in the unit it was written in; no unit is the joint's own."""

    value: Annotated[float, Field(allow_inf_nan=False)]
    unit: Annotated[str, Field(min_length=1, max_length=40)] | None = None


class JointCompareRequest(JointRequest):
    """A bonded joint to work at several values of one of its inputs (ADR-0184 amendment 32): the joint as for the hand calculation, the
    value's path (`steps.all.length`), and the values; `between` says that two of them are the ends of a range. With none, the engine
    takes round ones about the value the joint has."""

    path: Annotated[str, Field(min_length=1, max_length=80)]
    values: Annotated[list[JointComparedValue], Field(max_length=12)] = []
    between: bool = False


class JointCompareAnswer(Contract):
    """A bonded joint compared at several values of one input (ADR-0184 amendment 32), as `compare_joint` gives it in the joint's units:
    each value a row worked by hand, with points between them for a graph and where a larger value stops mattering."""

    run_id: str | None = None
    engine_version: str
    joint: dict[str, Any]
    comparison: dict[str, Any]


class JointStated(Contract):
    """One value stated for a joint under its path, as `describe_joint` takes it: a number in its unit, or a word."""

    path: Annotated[str, Field(min_length=1, max_length=80)]
    value: Annotated[float, Field(allow_inf_nan=False)] | Annotated[str, Field(min_length=1, max_length=200)]
    unit: Annotated[str, Field(min_length=1, max_length=40)] | None = None


class JointCase(Contract):
    """One of several joints worked side by side (ADR-0238): its name, and what differs in it from the joint given; nothing is that joint itself."""

    name: Annotated[str, Field(min_length=1, max_length=120)] | None = None
    stated: Annotated[list[JointStated], Field(max_length=200)] = []


class JointCasesRange(Contract):
    """One more input every one of the joints is worked over, between its two ends."""

    path: Annotated[str, Field(min_length=1, max_length=80)]
    from_: Annotated[JointComparedValue, Field(alias="from")]
    to: JointComparedValue


class JointCasesRequest(JointRequest):
    """Several bonded joints to work side by side (ADR-0238): the joint as for the hand calculation, the cases that differ from it, and, where they are
    asked over a range of one more input, that range."""

    cases: Annotated[list[JointCase], Field(min_length=1, max_length=8)]
    against: JointCasesRange | None = None


class JointCasesAnswer(Contract):
    """Several bonded joints worked side by side (ADR-0238), as `joint_cases` gives them in the joint's units: each case's loads, stresses and curve, each
    over the least of theirs, and the curves over the range."""

    run_id: str | None = None
    engine_version: str
    joint: dict[str, Any]
    found: dict[str, Any]


class RepairSolveAnswer(Contract):
    """A repair's slice solved (ADR-0132, ADR-0135): `slice_report` in the file's units (the model and its checks, the bondline's
    stresses, the forces along the slice and at the lap's boundaries beside the hand calculation, the plies, what reaches its limit
    first) and the solve in one line."""

    run_id: str | None = None
    headline: str
    report: dict[str, Any]


class RepairBondAnswer(Contract):
    """A repair's bond followed until it lets go (ADR-0140): `bond_report` in the file's units (the model and its checks, the bond's
    law, the load at which the bond first softens and where, the load at which it lets go with the bond's state there, and the curve
    of the load against the movement of the panel's end) and the run in one line."""

    run_id: str | None = None
    headline: str
    report: dict[str, Any]


class RepairPliesRequest(RepairRequest):
    """A repair to carry until its plies and its bond cannot hold the load (ADR-0141 amendment 1): the repair as for its hand
    calculation, and `finer`, how many steps finer than the run's own mesh it is made on (each step's elements four fifths of the
    one before), so the page can set a second run beside the first and show how far the load moves with the mesh. `settles` names
    the same repair's runs on the coarser meshes, the run's own and one step finer, when this one, two steps finer, is the last of a
    study of three: its report then says how far the load may still move (ADR-0141 amendment 7)."""

    finer: Literal[0, 1, 2] = 0
    settles: Annotated[list[Annotated[str, Field(pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")]],
                       Field(min_length=2, max_length=2)] | None = None


class RepairPliesOutput(Contract):
    """A repair's ply run as it stands (ADR-0141 amendment 1), a job as a wing's check is one: `queued` until a solver takes it,
    `running` with its stage (build, soften, raise, close), then `done` with the run's report in the repair file's units and the
    run in one line, `refused` with the reason the repair cannot be carried, or `stopped` with what to do. `message` is shown as it
    is; the causes of a stop stay in the log."""

    job_id: str
    state: Literal["queued", "running", "done", "stopped", "refused"]
    repair: str | None = None
    finer: int = 0
    settles: list[str] | None = None
    started_at: str
    finished_at: str | None = None
    stage: str | None = None
    stages_done: list[str] = []
    stages: list[str] = []
    message: str | None = None
    run_id: str | None = None
    headline: str | None = None
    report: dict[str, Any] | None = None


class RepairChangeRequest(RepairRequest):
    """A change to preview on a repair (ADR-0136): the repair as for its hand calculation, and one change: a quantity set to a value,
    in the unit as written, or steps added, removed or regrouped. The repair sent is never kept or changed."""

    change: RepairChange


class DesignSearch(Contract):
    """A bounded search for a better design (ADR-0209), a repair's or a wing's: `found` with up to three designs, `none` with the reason.
    The design as stated, judged (`before`); the best designs in rank, each with its chain of changes (rule, title, why, the change as the
    kind's tools state it), the sentences of those changes, the design file they make and its judgement (with, for a repair, whether it
    carries the load stated; for a wing, the mass and margin it adds and whether it passes); every design tried, in order, refused or
    worked; how many were worked and in how many rounds, whether the bound on tries stopped it, the bounds, the situations the answer is
    in and the Optimization agent's skills for them. Every number is the engine's hand calculation, in the file's units. Nothing is
    applied: picking one is the engineer's. A coupon's or a plate's (amendment 2) is judged by preview solves of our kernel, not by hand,
    and carries the stated setup's digest and which bound stopped it, if one did (`stopped`: tries or time)."""

    run_id: str | None = None
    engine_version: str
    kind: Literal["repair", "wing", "coupon", "plate"]
    state: Literal["found", "none"]
    before: dict[str, Any]
    best: list[dict[str, Any]]
    tried: list[dict[str, Any]]
    worked: int
    rounds: int
    capped: bool
    bounds: dict[str, int] | None = None
    seconds: float | None = None
    reason: str | None = None
    ranked_by: str | None = None
    units: dict[str, str] | None = None
    past: bool | None = None
    any_carries: bool | None = None
    fails: bool | None = None
    any_passes: bool | None = None
    digest: str | None = None
    stopped: Literal["tries", "time"] | None = None
    situations: list[str] = []
    skills: list[dict[str, str]] = []


class SetupSearchReceipt(Contract):
    """What the run record keeps of a coupon's or a plate's search (ADR-0209 amendment 2): its id and the stated setup's digest; its
    answer holds the state, the counts and the best setups' changes and R."""

    search: str
    setup_sha256: str


class SetupSearchJob(Contract):
    """A coupon's or a plate's search as it stands (ADR-0209 amendment 2): `running` with the setups worked so far and the round, `done`
    with the answer, `unsolved` when the setup as stated gives no first-ply failure to raise (the reason), `failed` when the search could
    not finish here. Nothing is applied."""

    search: str
    kind: Literal["coupon", "plate"]
    state: Literal["running", "done", "unsolved", "failed"]
    worked: int
    rounds: int
    bounds: dict[str, int]
    seconds: float
    reason: str | None = None
    answer: DesignSearch | None = None


class RepairSuggestion(Contract):
    """One change to try after a repair's result (ADR-0165 amendment 1): `found` with the change, `none` with the reason. The summary
    of the repair as it is (its first limit by hand at `elastic_limit_load`, the load, its width across), whether it is past its first
    limit at its load, the basis of the pick (`carries`: the change that carries the load with the smallest repair; `closest`: none
    does, the one that raises the limit most; `largest`: an elastic repair's largest rise), the change as a preview gives it (the change,
    its sentence, the repair file it gives, the summary after, the rise) and what else was tried. Every number is the engine's, in the
    file's units. Applying it is the engineer's tap."""

    run_id: str | None = None
    engine_version: str
    state: Literal["found", "none"]
    before: dict[str, Any]
    units: dict[str, Any]
    seconds: float
    basis: Literal["carries", "closest", "largest"] | None = None
    past: bool | None = None
    suggestion: dict[str, Any] | None = None
    tried: list[dict[str, Any]] = []
    reason: str | None = None


class RepairChangePreview(Contract):
    """A change worked before it is applied (ADR-0136): the change in one sentence, the repair file it gives, and the summary of the
    repair as it is and as changed (its steps, its width, the largest bondline shear and where, the load at the adhesive's elastic
    limit), in the file's units. Applying it is the engineer's tap on the page."""

    run_id: str | None = None
    engine_version: str
    change: dict[str, Any]
    words: str
    repair: dict[str, Any]
    before: dict[str, Any] | None  # None where no repair was stated yet (amendment 10)
    after: dict[str, Any]
    units: dict[str, Any]


class RepairShapeChange(Contract):
    """One typed change to a repair's shape (ADR-0151), as `repair_shape_tools.change_repair_shape` takes it: a size set, scaled or added
    to; steps added, removed or regrouped (the engine's changes of steps, ADR-0136); or a feature turned on or off. A value is in the
    repair file's own units unless `unit` names another, which the engine converts."""

    action: Literal["set", "scale", "add", "feature", "add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps"]
    size: Annotated[str, Field(max_length=40)] | None = None
    value: int | float | None = None
    unit: Annotated[str, Field(max_length=20)] | None = None
    factor: int | float | None = None
    count: Annotated[int, Field(ge=1, le=40)] | None = None
    angles: Annotated[list[int | float], Field(min_length=1, max_length=40)] | None = None
    feature: Annotated[str, Field(max_length=40)] | None = None
    on: bool | None = None
    sizes: Annotated[dict[Annotated[str, Field(max_length=40)], int | float], Field(max_length=4)] | None = None

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


class RepairShapeChangesRequest(RepairRequest):
    """Shape changes previewed on a repair (ADR-0151): the repair as for its hand calculation, and the changes, made in order. The repair
    sent is never kept or changed: the engineer applies the description after on the page, or not."""

    changes: Annotated[list[RepairShapeChange], Field(min_length=1, max_length=24)]


class RepairShapeChangesOutput(Contract):
    """What shape changes make of a repair (ADR-0151): `ok` when every one can be made (none is made otherwise), one line per change, the
    refused changes by their place in the list (from 1) with the reason, the digest of the description as sent, the shape after (or as it
    was) as `repair_shape_tools.repair_shape_map` reads it, what the engine says of it (`judged`), and the description after."""

    ok: bool
    done: list[str]
    refused: list[dict[str, Any]]
    digest: str
    shape: dict[str, Any]
    judged: dict[str, Any]
    repair: dict[str, Any]


class RepairSweepRequest(RepairRequest):
    """One quantity of a repair to sweep (ADR-0136): the repair as for its hand calculation, the sweep (the quantity, optionally its
    range and a load the adhesive is to stay elastic at), whether a pick is then solved as a slice (`confirm`), and how that slice's
    cut faces are taken (as `/v1/repairs/solve`)."""

    sweep: RepairSweep
    confirm: bool = True
    cut_faces: Literal["open", "bonded"] = "open"


class RepairSweepAnswer(Contract):
    """A sweep's answer (ADR-0136), as `sweep_repair` gives it in the file's units: a row for every value (the repair's width, the
    largest shear and where, the load at the adhesive's elastic limit, or the refusal of that value), the pick's row index and its
    repair file when a load was named, from which value the limit load no longer changes, the sweep in sentences (`words`) and the one or two of them that are its answer
    (`answer`: the pick, or that there is none, or with no load named where the curve goes flat). `check` is
    what a solved slice of the pick says (`pick_check`), or why it was not solved; null with no pick or with `confirm` false."""

    run_id: str | None = None
    engine_version: str
    sweep: dict[str, Any]
    quantity: dict[str, Any]
    units: dict[str, Any]
    load: float | None  # null for a repair with no load: swept for its elastic limit load alone (ADR-0136 amendment 11)
    target: float | None
    rows: list[dict[str, Any]]
    pick: int | None
    picked: dict[str, Any] | None
    flat_from: dict[str, Any] | None
    most: dict[str, Any] | None
    words: list[str]
    answer: list[str]
    cautions: list[str]
    check: dict[str, Any] | None = None


class RepairSafetyRequest(Contract):
    """Loads a repair reaches, held against a factor of safety (ADR-0136 amendment 14): each by its name on the page, in one unit, the
    `factor` as stated, and in the same unit the load `stated` for the repair, null where none is."""

    factor: float
    stated: float | None = None
    loads: Annotated[dict[Annotated[str, Field(max_length=40)], float], Field(min_length=1, max_length=24)]


class RepairSafetyLoad(Contract):
    """One load held against the factor: the `load` reached, the one the factor `allows` (its size over the factor) and, beside a load
    stated, the `margin` of safety with the factor in it and whether the factor is `kept` there."""

    load: float
    allows: float
    margin: float | None = None
    kept: bool | None = None


class RepairSafetyAnswer(Contract):
    """What a factor of safety allows of each load sent, as the engine's `safety_factor.factored` works it."""

    run_id: str | None = None
    engine_version: str
    factor: float
    stated: float | None
    loads: dict[str, RepairSafetyLoad]


class RepairShapeAnswer(Contract):
    """A repair's solids for a CAD program (ADR-0131, ADR-0135): its STEP file's text, in millimetres with every solid named, and the
    table of the solids: each one's name, kind, ply angle and volume."""

    run_id: str | None = None
    step: str
    parts: dict[str, Any]


# ----------------------------------------------------------------------------------------------- a request worked as stages (ADR-0191)

MAX_REPORT_ASK = 1000


class ReportRequest(Contract):
    """A report asked of a kept project (ADR-0192): the project is the route's, and the report is written of it as it stands; `ask` is
    what the engineer asked of the report in their own words, if anything (its reader, its length, what it dwells on)."""

    ask: Annotated[str, Field(max_length=MAX_REPORT_ASK), AfterValidator(gaps_shortened)] | None = None


class ReportReceipt(Contract):
    """What a report was asked of, as its run record keeps it: the project, the report's id and the engineer's words, if any."""

    project: str
    report: str
    ask: str | None = None


class ReportTheory(Contract):
    """A theory section a report's method rests on: its id, how the report names it, and its equations as its page prints them (TeX)."""

    id: str
    cited: str
    equations: list[str]


class ReportRow(Contract):
    """One row of a report's table: a fact of the record by its id, its label, and its value and unit as the record prints them."""

    id: str
    label: str
    value: str
    unit: str


class ReportSection(Contract):
    """One of a report's five sections, as a page shows it: its heading; in the results, the verdict as the analysis gives it; in the
    limits, the record's limits as code states them (none in a report kept before they were); the words; the theory sections it rests
    on with their equations; the rows of its table."""

    key: Literal["problem", "method", "results", "checks", "limits"]
    heading: str
    verdict: list[str]
    stated: list[str] = []
    paragraphs: list[str]
    theory: list[ReportTheory]
    rows: list[ReportRow]


class ReportOutput(Contract):
    """A report of a project (ADR-0192): its id, the project and its kind, the title, when it was written, its sections, who wrote the
    words (`template` when code wrote them from the record alone) and the model, whether a model's words were set aside and why, the
    version of the Report agent's file, the digest of the record, the runs it was read from, and the record itself (its facts, the
    verdict and the limits as the product wrote them)."""

    id: str
    project: str
    kind: Literal["wing", "coupon", "plate"]
    title: str
    written_at: str
    sections: list[ReportSection]
    writer: str
    model: str | None
    withheld: bool
    reason: str | None
    agent_version: str
    record_sha256: str
    runs: list[dict[str, Any]]
    record: dict[str, Any]
    run_id: str | None = None


class ReportSummary(Contract):
    """One report in a project's list: enough to pick it."""

    id: str
    title: str
    written_at: str
    writer: str
    withheld: bool


class AgentRequestIn(Contract):
    """An engineer's sentence for the orchestrator (ADR-0191): one call to the model lists the stages, each the work of the agents it names."""

    ask: Message


class StageChangeIn(Contract):
    """What the engineer wants changed in a stage that waits for their approval (ADR-0191 amendment 7), in their own words."""

    change: Message


class RepairAdvanceIn(Contract):
    """A repair's request asked for its next step (ADR-0191 amendment 10), with the repair's description as the page holds it now: the
    stage is planned on it, as a repair's plan is."""

    repair: dict[str, Any]

    @model_validator(mode="after")
    def stated(self) -> Self:
        repair_stated(self.repair)
        return self


class RepairStageChangeIn(RepairAdvanceIn):
    """What the engineer wants changed in a repair's stage that waits for approval, with the description as the page holds it now."""

    change: Message


class AdvanceReceipt(Contract):
    """What a request's next step was asked on, as its run record keeps it: the request and the stage it stood at."""

    request: str
    stage: int | None


class StageOutput(Contract):
    """One stage of a request (ADR-0191): its agents by name and as shown, in one line what it does, the words it carries (quotes of the
    engineer's sentence, or of what an earlier stage found), whether it waits on a result and whether it only reads, the approval it
    needs (`engineer` for a stage that changes or runs the model, `none` for one that only reads), its state, the plan it was planned
    as, as the plan's own route answers it, with the agent each step is shown under (`step_agents`, by the step's number), the run that
    read for it, what it found and a note when it was skipped or failed."""

    n: int
    id: str
    agents: list[str]
    shown: list[str]
    does: str
    words: list[str]
    from_result: bool
    only_reads: bool
    approval: Literal["none", "engineer"]
    state: Literal["planned", "waiting", "done", "skipped", "failed"]
    plan: PlanOutput | None = None
    step_agents: dict[str, str] = {}
    run: str | None = None
    facts: dict[str, Any] | None = None
    note: str | None = None
    # what the engineer asked to change before approving, in their words and in order, and the plans those changes replaced
    changes: list[str] = []
    replaced: list[str] = []
    # why the stage was planned again, when its plan was refused or stopped at a step (amendment 16): its plans before are in `replaced`
    again: list[str] = []
    # a Verification stage's own (ADR-0221 amendment 1): the solve it reads (`job`), the pass rule as proposed (`rule`), the question
    # asked back in its place, the rounds worked in order (`rounds`), the skills for what the last round found, and the plans of the
    # steps its rounds offered that were carried (`plans`)
    verification: dict[str, Any] | None = None


class AgentRequestOutput(Contract):
    """A request worked as stages, as the page reads it (ADR-0191): the sentence, the project, the stages, the request's state
    (`staged`: listed, nothing started; `working`: ask for its next step; `waiting`: a stage's plan waits for the engineer or its run;
    `question`, `refused`, `unavailable`, `capped`, `done`, `stopped`), the question asked back or why it ended, who listed the stages,
    how many calls to the model it has made of the most it may, and how many planned requests the person has left today.
    `not_placed`: the numbers the sentence writes that no step's quote holds, no plan lists as not read and no stage still to be
    planned carries, as written (ADR-0206 amendment 3); null when they are not counted (no stages, or a part's request read without
    its map). `opens`: the page a part's request sent before its part goes to whole, when the sentence is that page's own work
    (ADR-0191 amendment 21, `orchestrator.OPENS`); the request is then `done` with no stage."""

    id: str
    kind: Literal["coupon", "plate", "wing", "repair", "part", "joint"]
    project: str | None  # none for a repair's request: a repair is no kept project
    ask: str
    state: Literal["staged", "working", "waiting", "question", "refused", "unavailable", "capped", "done", "stopped"]
    stages: list[StageOutput]
    question: str | None
    reason: str | None
    writer: str
    model: str | None
    calls: int
    most_calls: int
    most_stages: int
    requests_left: int | None
    created_at: str
    withheld: bool = False
    run_id: str | None = None
    not_placed: list[str] | None = None
    opens: Literal["coupon", "joint"] | None = None


class LibraryDesignSize(Contract):
    """One named size of a library design (ADR-0214): what it sizes, its value in its unit, where the value came from."""

    name: str
    role: str
    value: float | int
    unit: Literal["mm", "count", "degrees", "percent"]  # percent: a share of the chord, an airfoil's (ADR-0215 amendment 4)
    came_from: Literal["file", "said", "agent", "rule"]


class LibraryDesign(Contract):
    """A design of the library (ADR-0214) as `GET /v1/designs/{design_id}` answers it: what it is, the kind our part reader names it, its
    named sizes, the recipe that draws it (`anisotropy.drawn-part.v2`, or none), its usual setup (or none), where it comes from and under
    what licence, what its drawing reads as, whether a STEP file is kept with it, and whether it is the requester's own."""

    id: str
    name: str
    called: list[str]
    kind: str
    words: str
    recipe: dict[str, Any] | None
    sizes: list[LibraryDesignSize]
    model: dict[str, Any] | None
    source: Literal["ours", "nist-edm", "calculix-examples", "customer-job"]
    licence: str
    reads_as: dict[str, Any] | None
    has_step: bool
    yours: bool


class LibraryDesignListed(Contract):
    """A design as `GET /v1/designs` lists it: without its recipe and usual setup, which its own route answers."""

    id: str
    name: str
    called: list[str]
    kind: str
    words: str
    sizes: list[LibraryDesignSize]
    source: Literal["ours", "nist-edm", "calculix-examples", "customer-job"]
    licence: str
    has_step: bool
    yours: bool


class DesignFindRequest(Contract):
    """What `POST /v1/designs/find` is asked (ADR-0214): the engineer's words, a part map our reader made, or both."""

    words: Annotated[str, Field(min_length=1, max_length=4000), AfterValidator(gaps_shortened)] | None = None
    part_map: dict[str, Any] | None = None
    limit: int = Field(default=3, ge=1, le=8)


class DesignFindRecorded(Contract):
    """What a find's run record keeps of the request (ADR-0026): the words, and of a part map only its kind and counts, never its sizes."""

    words: str | None
    part_kind: str | None
    part_walls: int | None
    limit: int


class LibraryFound(Contract):
    """One design a find answered (ADR-0214): its id, name and kind, what it is, why it was found, how close (0 to 1), whether it is the
    requester's own, and its named sizes."""

    design: str
    name: str
    kind: str
    words: str
    why: list[str]
    score: float
    yours: bool
    named: str | None = None  # the name the words call it by ("wing rib"), or None when found by meaning or by the map alone
    sizes: list[dict[str, Any]]


class PastJobsFindRequest(Contract):
    """What `POST /v1/past-jobs/find` is asked (ADR-0222 amendment 3): the engineer's words, a part map our reader made, or both."""

    words: Annotated[str, Field(min_length=1, max_length=4000), AfterValidator(gaps_shortened)] | None = None
    part_map: dict[str, Any] | None = None
    limit: int = Field(default=3, ge=1, le=5)


class PastJobFound(Contract):
    """One past job a find answered (ADR-0222 amendment 3): the requester's own job an engineer closed as verified. What it is and
    why it was found; `start`, its layups, supports, loads and analysis as closed, a starting point to propose for a part that is
    then solved itself; `governed`, what limited it in words (the wall, ply, angle, mode and criterion) and `checks` by name; and
    `came_from`, who closed it and when and which versions solved it. No value of its result is given: a past answer answers no other part."""

    job: str
    name: str | None
    score: float
    why: list[str]
    part: dict[str, Any]
    asked: list[str]
    start: dict[str, Any]
    governed: dict[str, Any] | None
    checks: list[dict[str, Any]]
    came_from: dict[str, Any]


class PastJobsFindResponse(Contract):
    """The past jobs found, best first; none when the requester has no closed job close to it, and there is then no memory to start from."""

    run_id: str | None
    jobs: list[PastJobFound]


class DesignFindResponse(Contract):
    """The designs found, best first; none when none is close, and the part is then built from moves alone."""

    run_id: str | None
    designs: list[LibraryFound]


# ----------------------------------------------------------------------------- a part's result held against a target (ADR-0221)

class PartVerificationRequest(Contract):
    """A sentence that states what a part's result should read (ADR-0221): `ask`, the engineer's words with the target; `job_id`, a done
    solve of theirs; and `part_map` and `setup` as that solve was given them, unchanged (their digest is held against the solve's)."""

    ask: Annotated[str, Field(min_length=1, max_length=2000), AfterValidator(gaps_shortened)]  # `verification.MAX_ASK`; the test holds the two equal
    job_id: Annotated[str, Field(pattern=r"^[0-9a-fA-F-]{32,36}$")]
    part_map: dict[str, Any]
    setup: dict[str, Any]

    @model_validator(mode="after")
    def words(self) -> Self:
        if not self.ask.strip():
            raise ValueError("ask holds no words")
        return self


class PartVerificationReceipt(Contract):
    """What the run record keeps of a verification's request (ADR-0221): the sentence, the solve it reads, and the digest of the map and
    setup, never the map or the setup. A round keeps its rule's digest and its number in place of the sentence."""

    ask: str | None = None
    job_id: str
    setup_sha256: str
    rule: str | None = None
    round: int | None = None


class PartVerificationOutput(Contract):
    """What a sentence comes to (ADR-0221): `proposed`, with `rule` the pass rule (`anisotropy.pass-rule.v1`: each target as its
    quotes state it, the lines the engineer confirms, what the sentence says of the article, what of its numbers no line holds, and a
    digest); `question`, asked back; `refused`, with `problem`; or `unavailable` with no model. Nothing is compared and nothing is kept:
    the rule comes back, unchanged, with the request for a round."""

    run_id: str | None = None
    state: Literal["proposed", "question", "refused", "unavailable"]
    rule: dict[str, Any] | None = None
    question: str | None = None
    problem: str | None = None
    writer: str = "template"
    model: str | None = None
    most_rounds: int


class PartVerificationRoundRequest(Contract):
    """One round of a confirmed pass rule (ADR-0221): `rule` as it was proposed, `job_id` a done solve of the requester's (the first, or
    the solve made after the step the round before offered), `part_map` and `setup` as that solve was given them, and `earlier`, the
    rounds before this one as they were answered, in order."""

    rule: dict[str, Any]
    job_id: Annotated[str, Field(pattern=r"^[0-9a-fA-F-]{32,36}$")]
    part_map: dict[str, Any]
    setup: dict[str, Any]
    earlier: Annotated[list[dict[str, Any]], Field(max_length=8)] = []


class PartVerificationRoundOutput(Contract):
    """A round as it was worked (ADR-0221): `round` (`anisotropy.verification-round.v1`: each line compared, every check in order
    with its verdict, the one question or step offered, the state and the answer in sentences), and the agent's skills for the
    situations it names."""

    run_id: str | None = None
    round: dict[str, Any]
    skills: list[dict[str, str]]
