"""Configuration read from the environment when the API starts. Nothing here has a silent default (ADR-0003).

Run records are on unless ANISOTROPY_RUN_RECORDS=off is set on purpose. With records on, DATABASE_URL
must be set and the API refuses to start otherwise (ADR-0026). Variables may come from a `.env` file
found by walking up from the current directory (python-dotenv); values already in the process
environment win over the file.
"""

from __future__ import annotations

import os
import re
from decimal import Decimal, InvalidOperation
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from dotenv import find_dotenv, load_dotenv
from sqlalchemy.engine import make_url

from . import memory_measure

RECORDING_VARIABLE = "ANISOTROPY_RUN_RECORDS"
DATABASE_VARIABLE = "DATABASE_URL"
# A hosted PostgreSQL (Neon, ADR-0056) hands out two addresses: the pooled one for the application and an unpooled one for
# migrations and other session-level work. `neon env pull` writes both; a local Docker server has only the first.
UNPOOLED_DATABASE_VARIABLE = "DATABASE_URL_UNPOOLED"
# The one driver the API installs (ADR-0025). A plain `postgresql://` address, which hosted services hand out, is routed to it;
# an address that names another driver is refused rather than guessed.
DRIVER = "postgresql+psycopg"
ASSISTANT_PROVIDER_VARIABLE = "ANISOTROPY_ASSISTANT_PROVIDER"
ASSISTANT_MODEL_VARIABLE = "ANISOTROPY_ASSISTANT_MODEL"
CREDENTIAL_VARIABLES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")  # what the Anthropic SDK reads; one of them must be present
# The credential our own testing on the site spends (ADR-0138 amendment 8): the site check's requests, and those of an exam of the product's
# AI, which say so by the actor `test`. Its own key, with a monthly limit of its own in the provider's console, so testing stops there and a
# customer's question never does. Unset, they ask with the credential above, as on a founder's machine.
TESTING_CREDENTIAL_VARIABLE = "ANTHROPIC_API_KEY_TESTING"
PROVIDERS = ("anthropic",)
# Cloudflare Access in front of the API (ADR-0056): the team's domain, <team>.cloudflareaccess.com, which issues the tokens and
# publishes the keys, and the application's audience tag. Both or neither.
ACCESS_TEAM_DOMAIN_VARIABLE = "ANISOTROPY_ACCESS_TEAM_DOMAIN"
ACCESS_AUDIENCE_VARIABLE = "ANISOTROPY_ACCESS_AUD"
TEAM_DOMAIN = re.compile(r"^[a-z0-9-]+\.cloudflareaccess\.com$")
# The website origins that may read the API's answers from a browser, comma-separated; unset, the local development origins apply.
ALLOWED_ORIGINS_VARIABLE = "ANISOTROPY_ALLOWED_ORIGINS"
# Durable outputs in an object store through the S3 API, R2 in the hosted tier (ADR-0056, ADR-0050 amendment 2): the bucket, the
# endpoint (https://<account>.r2.cloudflarestorage.com, or a local MinIO) and the key pair. All four or none.
STORAGE_VARIABLES = ("ANISOTROPY_R2_BUCKET", "ANISOTROPY_R2_ENDPOINT", "ANISOTROPY_R2_ACCESS_KEY_ID", "ANISOTROPY_R2_SECRET_ACCESS_KEY")
# The per-user limits of the hosted tier (ADR-0056, stage 5): with a number set, a signed-in person (or, without an email, an actor)
# may have one coupon job running at a time and start at most that many a day (UTC), counted in the jobs table; off unless set.
JOBS_PER_DAY_VARIABLE = "ANISOTROPY_JOBS_PER_USER_PER_DAY"
# The day's calls to the model per person (ADR-0139): with a number set, a signed-in person (or, without an email, an actor) whose
# requests have called the model that many times since midnight UTC, counted in the model_calls table (ADR-0120), is answered by the
# page's own patterns and the template until midnight; off unless set. The hosted tier sets it in wrangler.jsonc.
MODEL_CALLS_PER_DAY_VARIABLE = "ANISOTROPY_MODEL_CALLS_PER_USER_PER_DAY"
# What our own checks on the hosted site may spend on the model a calendar month (ADR-0138 amendment 7): their requests carry a service
# token and no email, so the day's cap above does not count them. Past it they are answered as by a site with no model, and no customer
# is touched. Off unless set; the hosted tier sets it in wrangler.jsonc.
CHECKS_MODEL_USD_VARIABLE = "ANISOTROPY_CHECKS_MODEL_USD_PER_MONTH"
# What the sets of problems we solve at once (ADR-0241) may spend on the model a day (UTC), all of them together: the made-up people of
# their requests are counted here and not above. Past it, or unset, they are answered as by a site with no model.
BATCH_MODEL_USD_VARIABLE = "ANISOTROPY_BATCH_MODEL_USD_PER_DAY"
# The day's planned requests per person (ADR-0144): a signed-in person who has asked the planner that many times since midnight UTC,
# counted in the agent_plans table, is answered `capped` with no call to the model until midnight. A request with no email (a service
# token) is not counted. 30 unless set.
AGENT_REQUESTS_PER_DAY_VARIABLE = "ANISOTROPY_AGENT_REQUESTS_PER_DAY"
AGENT_REQUESTS_PER_DAY_DEFAULT = 30
# The job queue (ADR-0056 stage 3, amendment 3): unset, this process runs each coupon job itself, one at a time (ADR-0050). `queue`:
# it files the job in the object store and the jobs table and leaves it to the queue, which the Worker feeds; `solver`: it runs the
# queued job a request names, in a container of that job's own. Either needs the jobs table and the store.
JOB_ROLE_VARIABLE = "ANISOTROPY_JOB_ROLE"
JOB_ROLES = ("queue", "solver")
# The live solve (ADR-0086): how many warm `studio_tool.py serve` workers answer edits with our kernel, each holding the fea package
# imported (about 2 s of imports a cold call would pay). 0 starts a fresh `studio_tool.py live` per call instead. Default 1.
LIVE_WORKERS_VARIABLE = "ANISOTROPY_LIVE_WORKERS"
LIVE_WORKERS_DEFAULT = 1
# One workflow first (ADR-0089): the studio offers the unnotched tension coupon only until its comparison with Abaqus is validated.
# `on` offers every test again, for development; unset or `off` keeps the list. The fea package reads the same variable from the
# environment its processes inherit (`anisotropy_fea.enabled`), so a change needs a restart. The hosted tier never sets it.
ALL_TESTS_VARIABLE = "ANISOTROPY_ALL_TESTS"
# Identical solves made once (ADR-0234): `on` files a plate's or a part's solve under the key of what it solves, keeps it, and hands it to
# the next identical one. The API's container and the solvers read it alike. Off by default, until the founder turns it on.
REUSE_VARIABLE = "ANISOTROPY_REUSE_SOLVES"
# The uploads from Abaqus (ADR-0094 part 6, step 5). An upload is its owner's alone; the founders also see every upload, and who they
# are is named here by signed-in email, comma-separated. An email exists only behind Cloudflare Access, so the variable needs it.
FOUNDER_EMAILS_VARIABLE = "ANISOTROPY_FOUNDER_EMAILS"
# Who closes a job as verified (ADR-0222): the team's reviewing engineers, named by signed-in email, comma-separated, beside the
# founders, who always may. Only a job one of them closed is ever found as memory. An email exists only behind Cloudflare Access, so the
# variable needs it; no agent and no other sign-in closes a job, whatever a request says.
REVIEWER_EMAILS_VARIABLE = "ANISOTROPY_REVIEWER_EMAILS"
# The connector on a user's machine cannot sign in to Cloudflare Access. `on`: the one route it sends to, POST /v1/connector/uploads,
# is let through without Access's token and checked by the upload token alone; the Access application needs a bypass policy for that
# path, or the request never arrives. Unset or `off`: that route needs Access's token like every other, so only a signed-in browser
# uploads. Without Access (the local API) the route takes an upload token as it is, and the variable is refused.
CONNECTOR_UPLOADS_VARIABLE = "ANISOTROPY_CONNECTOR_UPLOADS"
# The orchestrator (ADR-0191): `on` offers a request worked as stages of agents, beside the planner of each page; unset, blank or `off`,
# its routes answer 404 and nothing asks them. The hosted tier does not set it until the founder says so. It keeps its requests in the
# agent_requests table, so it needs run records on. The cost cap is the most one request's calls to the model may cost, in US dollars
# at the price list (ADR-0120), 0.30 unless set.
ORCHESTRATOR_VARIABLE = "ANISOTROPY_ORCHESTRATOR"
ORCHESTRATOR_COST_CAP_VARIABLE = "ANISOTROPY_ORCHESTRATOR_COST_CAP_USD"
# A stage planned by its agents alone (ADR-0206 amendment 11): `on` gives the model that plans a working stage of a part's request the
# words and the tools of that stage's agents only; unset, blank or `off`, every stage is planned with the part planner whole, as before.
# It changes what the model is shown, so it is set only after the part's questions were asked of the real model with it on.
AGENTS_PLAN_VARIABLE = "ANISOTROPY_AGENTS_PLAN"
# Fast mode (ADR-0225): the features, by their names in `model_costs.FEATURES` separated by commas, whose calls ask the model for fast
# mode, its output written up to 2.5 times faster at twice the price; unset or blank, none. A name not a feature, or a model with no fast
# price, is refused at startup. It changes what a call costs and how fast it answers, never what the model is shown.
FAST_FEATURES_VARIABLE = "ANISOTROPY_FAST_FEATURES"
# The features asked of a model other than the assistant's (ADR-0225 amendment 3), as `feature=model` pairs separated by commas, such as
# `plan_stages=claude-opus-5-5,plan_steps=claude-opus-5-5`; unset or blank, every call asks ANISOTROPY_ASSISTANT_MODEL. A name not a
# feature, a feature named twice or a model with no price here is refused at startup.
FEATURE_MODELS_VARIABLE = "ANISOTROPY_FEATURE_MODELS"
# The engineer's own closed jobs shown to a part's planner beside a sentence (ADR-0222 amendment 5): `on` shows the closest ones;
# unset, blank or `off`, none is shown and every request is the one it was. It changes what the model is shown, and it is refused at
# startup unless the repository's measure says memory helps (`memory_measure.measured`, "No gain, no memory") and run records are on.
PAST_JOBS_AT_START_VARIABLE = "ANISOTROPY_PAST_JOBS_AT_START"
PLATES_ON_MODEL_VARIABLE = "ANISOTROPY_PLATES_ON_MODEL"  # a plate typed in the start box starts as a part on the one model (ADR-0206 amendment 16)
# A statement typed in the start box that names no section goes whole to the one model, where the orchestrator's stages work it, in
# place of the pick of a section (ADR-0206 amendment 33): `on`; unset, blank or `off`, the three sections are offered as before.
START_ON_MODEL_VARIABLE = "ANISOTROPY_START_ON_MODEL"
# A question stated whole in a joint's conversation is answered first by the AI that calls the hand-worked solvers itself (ADR-0248):
# `on`; unset, blank or `off`, every message is planned as before. It needs a model to ask and run records on: its calls and their
# cost are rows, and the day's limits count them.
DIRECT_ANSWERS_VARIABLE = "ANISOTROPY_DIRECT_ANSWERS"
ORCHESTRATOR_COST_CAP_DEFAULT = Decimal("0.30")
ORCHESTRATOR_COST_CAP_MOST = Decimal("5")
EMAIL = re.compile(r"^[^@\s,]+@[^@\s,]+\.[^@\s,]+$")
LOCAL_ORIGINS = ("http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:3001", "http://127.0.0.1:3001")


@dataclass(frozen=True)
class AssistantSettings:
    """The assistant's model, as ADR-0027 requires it: off unless a deployment names a provider and a model (ADR-0052). With it off,
    only the template writes, and a solve makes no outbound request."""

    provider: str | None
    model: str | None
    fast: tuple[str, ...] = ()  # the features whose calls ask for fast mode (ADR-0225)
    models: Mapping[str, str] = field(default_factory=dict)  # the features asked of another model than `model` (ADR-0225 amendment 3)
    testing_key: str | None = field(default=None, repr=False)  # what our own testing asks with (ADR-0138 amendment 8); never printed

    @property
    def on(self) -> bool:
        return self.provider is not None


@dataclass(frozen=True)
class AccessSettings:
    """Cloudflare Access in front of the API (ADR-0056): off unless the team domain and the audience tag are both named. On, every
    request but /healthz must carry the token Access adds, and the signed-in email goes to the run records."""

    team_domain: str | None
    audience: str | None

    @property
    def on(self) -> bool:
        return self.team_domain is not None

    @property
    def issuer(self) -> str:
        return f"https://{self.team_domain}"

    @property
    def certs_url(self) -> str:
        return f"{self.issuer}/cdn-cgi/access/certs"


@dataclass(frozen=True)
class StorageSettings:
    """The object store the hosted tier keeps a job's files in (ADR-0056): off unless the bucket, the endpoint and the key pair are all
    named. Off, the files stay on the local disk, as before."""

    bucket: str | None
    endpoint: str | None
    access_key_id: str | None
    secret_access_key: str | None

    @property
    def on(self) -> bool:
        return self.bucket is not None


@dataclass(frozen=True)
class Settings:
    """What the process was told. `run_records` False means recording was switched off explicitly."""

    database_url: str | None
    run_records: bool
    assistant: AssistantSettings = AssistantSettings(None, None)
    access: AccessSettings = AccessSettings(None, None)
    allowed_origins: tuple[str, ...] = LOCAL_ORIGINS
    storage: StorageSettings = StorageSettings(None, None, None, None)
    jobs_per_user_per_day: int | None = None  # None: no per-user limit, as locally
    model_calls_per_user_per_day: int | None = None  # None: no daily cap on calls to the model, as locally (ADR-0139)
    batch_model_usd_per_day: Decimal = Decimal(0)  # what sets of problems solved at once may spend on the model a day (ADR-0241)
    checks_model_usd_per_month: Decimal | None = None  # what our own checks on the site may spend on the model a month (ADR-0138 am. 7); None: no limit
    agent_requests_per_user_per_day: int = AGENT_REQUESTS_PER_DAY_DEFAULT  # planned requests per person per day (ADR-0144)
    job_role: str | None = None  # None: jobs run in this process; "queue" or "solver" with the job queue (ADR-0056 amendment 3)
    live_workers: int = LIVE_WORKERS_DEFAULT  # warm live-solve workers (ADR-0086); 0: a fresh process per live solve
    reuse_solves: bool = False  # an identical solve is made once (ADR-0234); False: every job solves for itself
    all_tests: bool = False  # every test offered (ADR-0089); False: the unnotched tension coupon only
    founder_emails: frozenset[str] = frozenset()  # who also sees every upload from Abaqus (ADR-0094 part 6); lower case
    reviewer_emails: frozenset[str] = frozenset()  # the team's engineers who, beside the founders, close a job as verified (ADR-0222); lower case
    connector_uploads: bool = False  # behind Access, the connector's route is checked by the upload token alone (ADR-0094 step 5)
    orchestrator: bool = False  # a request worked as stages of agents is offered (ADR-0191); False: its routes answer 404
    orchestrator_cost_cap_usd: Decimal = ORCHESTRATOR_COST_CAP_DEFAULT  # the most one request's calls to the model may cost
    agents_plan: bool = False  # a working stage of a part's request is planned by its agents alone (ADR-0206 amendment 11)
    plates_on_model: bool = False  # a plate stated in the start box starts as a part on the one model (ADR-0206 amendment 16)
    start_on_model: bool = False  # a statement that names no section starts on the one model, with no pick (ADR-0206 amendment 33)
    direct_answers: bool = False  # a joint's question is answered first by the AI that calls the hand-worked solvers (ADR-0248)
    past_jobs_at_start: bool = False  # a part's planner is shown the engineer's own closed jobs beside a sentence (ADR-0222 amendment 5)


def environment() -> Mapping[str, str]:
    """The process environment after the nearest `.env` file is loaded; values already in the environment win."""
    load_dotenv(find_dotenv(usecwd=True), override=False)
    return os.environ


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    """Read the switch and the database address; raise with the fix when the combination is invalid.

    With no `environ`, the process environment is used after loading the nearest `.env` file.
    """
    if environ is None:
        environ = environment()
    switch = environ.get(RECORDING_VARIABLE, "on").strip().lower()
    if switch not in {"on", "off"}:
        raise RuntimeError(f"{RECORDING_VARIABLE} must be 'on' or 'off', not {switch!r}")
    url = environ.get(DATABASE_VARIABLE, "").strip() or None
    if switch == "on" and url is None:
        raise RuntimeError(
            f"{DATABASE_VARIABLE} is not set. Run records are on by default and need the database "
            f"(see .env.example and ADR-0025). To run without recording, set {RECORDING_VARIABLE}=off."
        )
    if url is not None:
        url = sqlalchemy_url(url, DATABASE_VARIABLE)
    return Settings(database_url=url, run_records=switch == "on", assistant=assistant_settings(environ), access=access_settings(environ),
                    allowed_origins=allowed_origins(environ), storage=storage_settings(environ),
                    jobs_per_user_per_day=jobs_per_user_per_day(environ, records_on=switch == "on"),
                    model_calls_per_user_per_day=model_calls_per_user_per_day(environ, records_on=switch == "on"),
                    checks_model_usd_per_month=checks_model_usd_per_month(environ, records_on=switch == "on"),
                    batch_model_usd_per_day=batch_model_usd_per_day(environ, records_on=switch == "on"),
                    agent_requests_per_user_per_day=agent_requests_per_user_per_day(environ, records_on=switch == "on"),
                    job_role=job_role(environ, records_on=switch == "on", storage_on=storage_settings(environ).on),
                    live_workers=live_workers(environ), all_tests=all_tests(environ), reuse_solves=reuse_solves(environ),
                    founder_emails=founder_emails(environ, access_on=access_settings(environ).on),
                    reviewer_emails=reviewer_emails(environ, access_on=access_settings(environ).on),
                    connector_uploads=connector_uploads(environ, access_on=access_settings(environ).on),
                    orchestrator=orchestrator(environ, records_on=switch == "on"), orchestrator_cost_cap_usd=orchestrator_cost_cap(environ),
                    agents_plan=agents_plan(environ, orchestrator_on=orchestrator(environ, records_on=switch == "on")),
                    plates_on_model=plates_on_model(environ, orchestrator_on=orchestrator(environ, records_on=switch == "on")),
                    start_on_model=start_on_model(environ, orchestrator_on=orchestrator(environ, records_on=switch == "on")),
                    direct_answers=direct_answers(environ, records_on=switch == "on", assistant_on=assistant_settings(environ).on),
                    past_jobs_at_start=past_jobs_at_start(environ, records_on=switch == "on"))


def orchestrator(environ: Mapping[str, str], *, records_on: bool) -> bool:
    """Whether a request worked as stages of agents is offered (ADR-0191): `on`; unset, blank or `off` offers none. Any other word is
    refused at startup, not read as off, and so is `on` with run records off: a request is kept as a row (ADR-0003)."""
    raw = environ.get(ORCHESTRATOR_VARIABLE, "").strip().lower()
    if not raw:
        return False
    if raw not in {"on", "off"}:
        raise RuntimeError(f"{ORCHESTRATOR_VARIABLE} must be 'on' or 'off', not {raw!r}; unset it to offer no request worked as stages")
    if raw == "on" and not records_on:
        raise RuntimeError(f"{ORCHESTRATOR_VARIABLE} keeps each request in the agent_requests table, which needs run records on; "
                           f"unset it, or set {RECORDING_VARIABLE}=on with {DATABASE_VARIABLE}")
    return raw == "on"


def direct_answers(environ: Mapping[str, str], *, records_on: bool, assistant_on: bool) -> bool:
    """Whether a joint's question stated whole is answered first by the AI that calls the solvers itself (ADR-0248): `on`; unset, blank
    or `off` plans every message as before. Any other word is refused at startup, and so is `on` with no model to ask, or with run
    records off: what the calls cost, and the day's limits on them, are counted from rows (ADR-0003)."""
    raw = environ.get(DIRECT_ANSWERS_VARIABLE, "").strip().lower()
    if raw not in {"", "on", "off"}:
        raise RuntimeError(f"{DIRECT_ANSWERS_VARIABLE} must be 'on' or 'off', not {raw!r}; unset it to plan every message as before")
    if raw == "on" and not assistant_on:
        raise RuntimeError(f"{DIRECT_ANSWERS_VARIABLE} asks a model; unset it, or set {ASSISTANT_PROVIDER_VARIABLE}")
    if raw == "on" and not records_on:
        raise RuntimeError(f"{DIRECT_ANSWERS_VARIABLE} counts its calls and their cost from rows, which needs run records on; "
                           f"unset it, or set {RECORDING_VARIABLE}=on with {DATABASE_VARIABLE}")
    return raw == "on"


def past_jobs_at_start(environ: Mapping[str, str], *, records_on: bool) -> bool:
    """Whether a part's planner is shown the engineer's own closed jobs beside a sentence (ADR-0222 amendment 5): `on`; unset, blank
    or `off` shows none. Any other word is refused at startup, and so is `on` with run records off (closed jobs are rows) or before
    the repository's measure says memory helps (`memory_measure.measured`): the switch cannot be turned on ahead of the measure."""
    raw = environ.get(PAST_JOBS_AT_START_VARIABLE, "").strip().lower()
    if not raw:
        return False
    if raw not in {"on", "off"}:
        raise RuntimeError(f"{PAST_JOBS_AT_START_VARIABLE} must be 'on' or 'off', not {raw!r}; unset it to show a planner no past job")
    if raw == "off":
        return False
    if not records_on:
        raise RuntimeError(f"{PAST_JOBS_AT_START_VARIABLE} reads the closed jobs kept as rows, which needs run records on; "
                           f"unset it, or set {RECORDING_VARIABLE}=on with {DATABASE_VARIABLE}")
    helps, why = memory_measure.measured()
    if not helps:
        raise RuntimeError(f"{PAST_JOBS_AT_START_VARIABLE} cannot be on: {why}. Unset it; it is turned on only once "
                           "library/memory-measure.json shows that memory helps and makes nothing worse")
    return True


def plates_on_model(environ: Mapping[str, str], *, orchestrator_on: bool) -> bool:
    """Whether a plate stated with its sizes in the start box starts as a part on the one model, drawn by the CAD agent's stage and set
    up by the stages after it (ADR-0206 amendment 16): `on`; unset, blank or `off` sends it for a first draft on the plate's own page as
    before. Any other word is refused at startup, and so is `on` without the orchestrator, whose stages work the statement (ADR-0003)."""
    raw = environ.get(PLATES_ON_MODEL_VARIABLE, "").strip().lower()
    if not raw:
        return False
    if raw not in {"on", "off"}:
        raise RuntimeError(f"{PLATES_ON_MODEL_VARIABLE} must be 'on' or 'off', not {raw!r}; unset it to keep a plate on its own page")
    if raw == "on" and not orchestrator_on:
        raise RuntimeError(f"{PLATES_ON_MODEL_VARIABLE} starts a plate as stages of agents; unset it, or set {ORCHESTRATOR_VARIABLE}=on")
    return True if raw == "on" else False


def start_on_model(environ: Mapping[str, str], *, orchestrator_on: bool) -> bool:
    """Whether a statement typed in the start box that names no section goes whole to the one model, where the orchestrator's stages
    work it or ask about it, in place of the pick of a section (ADR-0206 amendment 33): `on`; unset, blank or `off` offers the three
    sections as before. Any other word is refused at startup, and so is `on` without the orchestrator, whose stages work the statement
    (ADR-0003)."""
    raw = environ.get(START_ON_MODEL_VARIABLE, "").strip().lower()
    if not raw:
        return False
    if raw not in {"on", "off"}:
        raise RuntimeError(f"{START_ON_MODEL_VARIABLE} must be 'on' or 'off', not {raw!r}; unset it to keep the pick of a section")
    if raw == "on" and not orchestrator_on:
        raise RuntimeError(f"{START_ON_MODEL_VARIABLE} starts a statement as stages of agents; unset it, or set {ORCHESTRATOR_VARIABLE}=on")
    return raw == "on"


def agents_plan(environ: Mapping[str, str], *, orchestrator_on: bool) -> bool:
    """Whether a working stage of a part's request is planned by its agents alone (ADR-0206 amendment 11): `on`; unset, blank or `off`
    plans every stage with the planner whole. Any other word is refused at startup, and so is `on` without the orchestrator, which
    lists the stages (ADR-0003)."""
    raw = environ.get(AGENTS_PLAN_VARIABLE, "").strip().lower()
    if not raw:
        return False
    if raw not in {"on", "off"}:
        raise RuntimeError(f"{AGENTS_PLAN_VARIABLE} must be 'on' or 'off', not {raw!r}; unset it to plan every stage with its planner whole")
    if raw == "on" and not orchestrator_on:
        raise RuntimeError(f"{AGENTS_PLAN_VARIABLE} plans the stages the orchestrator lists; unset it, or set {ORCHESTRATOR_VARIABLE}=on")
    return raw == "on"


def orchestrator_cost_cap(environ: Mapping[str, str]) -> Decimal:
    """The most one request's calls to the model may cost (ADR-0191), in US dollars: a number above 0 and at most
    `ORCHESTRATOR_COST_CAP_MOST`, or the default when unset; anything else is refused, not read as the default (ADR-0003)."""
    raw = environ.get(ORCHESTRATOR_COST_CAP_VARIABLE, "").strip()
    if not raw:
        return ORCHESTRATOR_COST_CAP_DEFAULT
    try:
        cap = Decimal(raw)
    except InvalidOperation:
        cap = Decimal(0)
    if not cap.is_finite() or cap <= 0 or cap > ORCHESTRATOR_COST_CAP_MOST:
        raise RuntimeError(f"{ORCHESTRATOR_COST_CAP_VARIABLE} must be US dollars above 0 and at most {ORCHESTRATOR_COST_CAP_MOST}, not {raw!r}; "
                           f"unset it for {ORCHESTRATOR_COST_CAP_DEFAULT}")
    return cap


def _named_emails(environ: Mapping[str, str], variable: str, names: str, *, access_on: bool) -> frozenset[str]:
    raw = environ.get(variable, "").strip()
    if not raw:
        return frozenset()
    emails = [part.strip().lower() for part in raw.split(",")]
    wrong = [email for email in emails if not EMAIL.match(email)]
    if wrong:
        raise RuntimeError(f"{variable} must list emails separated by commas; not one: {', '.join(repr(email) for email in wrong)}")
    if not access_on:
        raise RuntimeError(f"{variable} names {names} by signed-in email, which only Cloudflare Access gives; set "
                           f"{ACCESS_TEAM_DOMAIN_VARIABLE} and {ACCESS_AUDIENCE_VARIABLE}, or unset it")
    return frozenset(emails)


def founder_emails(environ: Mapping[str, str], *, access_on: bool) -> frozenset[str]:
    """The founders' signed-in emails, lower case, or none when unset. Each must be an email; and since only Cloudflare Access gives a
    request an email, the list without Access is refused rather than ignored (ADR-0003)."""
    return _named_emails(environ, FOUNDER_EMAILS_VARIABLE, "who sees every upload", access_on=access_on)


def reviewer_emails(environ: Mapping[str, str], *, access_on: bool) -> frozenset[str]:
    """The signed-in emails of the team's engineers who close a job as verified (ADR-0222), lower case, or none when unset; read and
    refused as the founders' are."""
    return _named_emails(environ, REVIEWER_EMAILS_VARIABLE, "who closes a job as verified", access_on=access_on)


def connector_uploads(environ: Mapping[str, str], *, access_on: bool) -> bool:
    """Whether, behind Access, the connector's route is checked by the upload token alone: `on`; unset, blank or `off` keeps Access's
    token on it. Any other word is refused, and so is `on` without Access, where the route takes an upload token already (ADR-0003)."""
    raw = environ.get(CONNECTOR_UPLOADS_VARIABLE, "").strip().lower()
    if not raw:
        return False
    if raw not in {"on", "off"}:
        raise RuntimeError(f"{CONNECTOR_UPLOADS_VARIABLE} must be 'on' or 'off', not {raw!r}; unset it to keep Cloudflare Access's token on the connector's route")
    if raw == "on" and not access_on:
        raise RuntimeError(f"{CONNECTOR_UPLOADS_VARIABLE}=on lets the connector's route past Cloudflare Access, which is off here: without Access "
                           f"the route takes an upload token already; unset it, or set {ACCESS_TEAM_DOMAIN_VARIABLE} and {ACCESS_AUDIENCE_VARIABLE}")
    return raw == "on"


def job_role(environ: Mapping[str, str], *, records_on: bool, storage_on: bool) -> str | None:
    """`queue`, `solver`, or None when unset. Both roles hand a job from one container to another through the jobs table and the
    object store, so each needs run records on and the store's four settings; without them it is refused (ADR-0003)."""
    raw = environ.get(JOB_ROLE_VARIABLE, "").strip()
    if not raw:
        return None
    if raw not in JOB_ROLES:
        raise RuntimeError(f"{JOB_ROLE_VARIABLE} must be one of {', '.join(JOB_ROLES)}, not {raw!r}; unset it to run jobs in this process")
    missing = [what for what, on in ((f"run records ({RECORDING_VARIABLE}=on with {DATABASE_VARIABLE})", records_on),
                                     (f"the object store ({', '.join(STORAGE_VARIABLES)})", storage_on)) if not on]
    if missing:
        raise RuntimeError(f"{JOB_ROLE_VARIABLE}={raw} passes jobs between containers through the jobs table and the object store; "
                           f"it needs {' and '.join(missing)}")
    return raw


def all_tests(environ: Mapping[str, str]) -> bool:
    """Whether every test is offered (ADR-0089): `on`; unset, blank or `off` offers the unnotched tension coupon only. Any other word is
    refused at startup, not read as off (ADR-0003); the fea package applies the same rule to the same variable."""
    raw = environ.get(ALL_TESTS_VARIABLE, "").strip().lower()
    if not raw:
        return False
    if raw not in {"on", "off"}:
        raise RuntimeError(f"{ALL_TESTS_VARIABLE} must be 'on' or 'off', not {raw!r}; unset it to offer the unnotched tension coupon only")
    return raw == "on"


def reuse_solves(environ: Mapping[str, str]) -> bool:
    """Whether an identical solve is made once (ADR-0234): `on`; unset, blank or `off` solves every job for itself. Any other word is
    refused at startup, not read as off (ADR-0003)."""
    raw = environ.get(REUSE_VARIABLE, "").strip().lower()
    if raw not in {"", "on", "off"}:
        raise RuntimeError(f"{REUSE_VARIABLE} must be 'on' or 'off', not {raw!r}; unset it to solve every job for itself")
    return raw == "on"


def live_workers(environ: Mapping[str, str]) -> int:
    """The warm live-solve workers, a whole number from 0 (a fresh process per solve) to 8, or the default when unset; anything else is
    refused, not read as the default (ADR-0003)."""
    raw = environ.get(LIVE_WORKERS_VARIABLE, "").strip()
    if not raw:
        return LIVE_WORKERS_DEFAULT
    if not raw.isdigit() or int(raw) > 8:
        raise RuntimeError(f"{LIVE_WORKERS_VARIABLE} must be a whole number of warm workers from 0 to 8, not {raw!r}; unset it for {LIVE_WORKERS_DEFAULT}")
    return int(raw)


def model_calls_per_user_per_day(environ: Mapping[str, str], *, records_on: bool) -> int | None:
    """The daily cap on calls to the model per person (ADR-0139), a whole number of at least 1, or None when unset. It counts the calls in
    the model_calls table, so it needs run records on; set with them off, it is refused rather than ignored (ADR-0003)."""
    raw = environ.get(MODEL_CALLS_PER_DAY_VARIABLE, "").strip()
    if not raw:
        return None
    if not raw.isdigit() or int(raw) < 1:
        raise RuntimeError(f"{MODEL_CALLS_PER_DAY_VARIABLE} must be a whole number of calls to the model per person per day, at least 1, "
                           f"not {raw!r}; unset it for no limit")
    if not records_on:
        raise RuntimeError(f"{MODEL_CALLS_PER_DAY_VARIABLE} counts a person's calls to the model in the model_calls table, which needs run "
                           f"records on; unset it, or set {RECORDING_VARIABLE}=on with {DATABASE_VARIABLE}")
    return int(raw)


def checks_model_usd_per_month(environ: Mapping[str, str], *, records_on: bool) -> Decimal | None:
    """The most our own checks may spend on the model in a calendar month (UTC), in US dollars, or None when unset: the requests with no
    signed-in email behind Cloudflare Access, a service token's (ADR-0138 amendment 7). Zero keeps them off the model. It adds up the
    model_calls table, so set with run records off it is refused rather than ignored (ADR-0003)."""
    return _model_usd(environ, CHECKS_MODEL_USD_VARIABLE, "a month", "unset it for no limit", records_on)


def batch_model_usd_per_day(environ: Mapping[str, str], *, records_on: bool) -> Decimal:
    """The most the sets of problems solved at once may spend on the model a day (UTC), in US dollars (ADR-0241): none when unset, since
    a set of a hundred that nobody set a limit for must not find one. It adds up the model_calls table, as the checks' does."""
    return _model_usd(environ, BATCH_MODEL_USD_VARIABLE, "a day", "unset it for none", records_on) or Decimal(0)


def _model_usd(environ: Mapping[str, str], name: str, span: str, unset: str, records_on: bool) -> Decimal | None:
    raw = environ.get(name, "").strip()
    if not raw:
        return None
    if not re.fullmatch(r"\d{1,4}(\.\d{1,2})?", raw):
        raise RuntimeError(f"{name} must be US dollars {span} from 0 to 9999.99, not {raw!r}; {unset}")
    if not records_on:
        raise RuntimeError(f"{name} adds up the calls to the model in the model_calls table, which needs run records on; "
                           f"unset it, or set {RECORDING_VARIABLE}=on with {DATABASE_VARIABLE}")
    return Decimal(raw)


def agent_requests_per_user_per_day(environ: Mapping[str, str], *, records_on: bool) -> int:
    """The daily cap on planned requests per person (ADR-0144), a whole number of at least 1, or the default when unset. It counts the
    plans in the agent_plans table, so a number set with run records off is refused rather than ignored (ADR-0003)."""
    raw = environ.get(AGENT_REQUESTS_PER_DAY_VARIABLE, "").strip()
    if not raw:
        return AGENT_REQUESTS_PER_DAY_DEFAULT
    if not raw.isdigit() or int(raw) < 1:
        raise RuntimeError(f"{AGENT_REQUESTS_PER_DAY_VARIABLE} must be a whole number of planned requests per person per day, at least 1, "
                           f"not {raw!r}; unset it for {AGENT_REQUESTS_PER_DAY_DEFAULT}")
    if not records_on:
        raise RuntimeError(f"{AGENT_REQUESTS_PER_DAY_VARIABLE} counts a person's plans in the agent_plans table, which needs run records on; "
                           f"unset it, or set {RECORDING_VARIABLE}=on with {DATABASE_VARIABLE}")
    return int(raw)


def jobs_per_user_per_day(environ: Mapping[str, str], *, records_on: bool) -> int | None:
    """The daily cap per person, a whole number of at least 1, or None when unset. It counts jobs in the jobs table, so it needs run
    records on; set with them off, it is refused rather than ignored (ADR-0003)."""
    raw = environ.get(JOBS_PER_DAY_VARIABLE, "").strip()
    if not raw:
        return None
    if not raw.isdigit() or int(raw) < 1:
        raise RuntimeError(f"{JOBS_PER_DAY_VARIABLE} must be a whole number of jobs per person per day, at least 1, not {raw!r}; unset it for no limit")
    if not records_on:
        raise RuntimeError(f"{JOBS_PER_DAY_VARIABLE} counts a person's jobs in the jobs table, which needs run records on; "
                           f"unset it, or set {RECORDING_VARIABLE}=on with {DATABASE_VARIABLE}")
    return int(raw)


def storage_settings(environ: Mapping[str, str]) -> StorageSettings:
    """Off unless all four variables are set; some but not all is refused naming the missing ones, and an endpoint that is not an
    address is refused too."""
    values = {name: environ.get(name, "").strip() or None for name in STORAGE_VARIABLES}
    if all(value is None for value in values.values()):
        return StorageSettings(None, None, None, None)
    missing = [name for name, value in values.items() if value is None]
    if missing:
        raise RuntimeError(f"{', '.join(missing)} not set: the object store needs all four of {', '.join(STORAGE_VARIABLES)}, "
                           "or none of them to keep a job's files on the local disk")
    endpoint = values["ANISOTROPY_R2_ENDPOINT"]
    parts = urlsplit(endpoint)
    if parts.scheme not in ("http", "https") or not parts.netloc or parts.path.strip("/") or parts.query or parts.fragment:
        raise RuntimeError(f"ANISOTROPY_R2_ENDPOINT must be the store's address, scheme://host[:port], such as "
                           f"https://<account>.r2.cloudflarestorage.com, not {endpoint!r}")
    return StorageSettings(values["ANISOTROPY_R2_BUCKET"], endpoint.rstrip("/"), values["ANISOTROPY_R2_ACCESS_KEY_ID"],
                           values["ANISOTROPY_R2_SECRET_ACCESS_KEY"])


def docs_urls(environ: Mapping[str, str]) -> dict[str, str | None]:
    """Where the API publishes its own documentation: /docs, /redoc and the OpenAPI schema locally, nowhere behind Cloudflare Access, the
    hosted tier (ADR-0091 amendment 2). Access is named by its team domain here; the lifespan refuses a half-set pair (access_settings)."""
    if (environ.get(ACCESS_TEAM_DOMAIN_VARIABLE) or "").strip():
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}


def access_settings(environ: Mapping[str, str]) -> AccessSettings:
    """Off unless both variables are set; one without the other, or a domain that is not a team's, is refused with the fix."""
    domain = environ.get(ACCESS_TEAM_DOMAIN_VARIABLE, "").strip().lower() or None
    audience = environ.get(ACCESS_AUDIENCE_VARIABLE, "").strip() or None
    if domain is None and audience is None:
        return AccessSettings(None, None)
    if domain is None:
        raise RuntimeError(f"{ACCESS_AUDIENCE_VARIABLE} is set but {ACCESS_TEAM_DOMAIN_VARIABLE} is not: name the team domain, "
                           f"<team>.cloudflareaccess.com, or unset both to run without Access")
    if audience is None:
        raise RuntimeError(f"{ACCESS_TEAM_DOMAIN_VARIABLE} is set but {ACCESS_AUDIENCE_VARIABLE} is not: name the Access application's "
                           f"audience tag, or unset both to run without Access")
    if not TEAM_DOMAIN.match(domain):
        raise RuntimeError(f"{ACCESS_TEAM_DOMAIN_VARIABLE} must be the team's domain alone, such as myteam.cloudflareaccess.com, not {domain!r}")
    return AccessSettings(domain, audience)


def allowed_origins(environ: Mapping[str, str]) -> tuple[str, ...]:
    """The origins that may read the API from a browser: the variable's comma-separated list when it is set, each an origin and
    nothing more, else the local development origins."""
    raw = environ.get(ALLOWED_ORIGINS_VARIABLE, "").strip()
    if not raw:
        return LOCAL_ORIGINS
    origins = tuple(part.strip() for part in raw.split(","))
    for origin in origins:
        parts = urlsplit(origin)
        if parts.scheme not in ("http", "https") or not parts.netloc or parts.path or parts.query or parts.fragment or origin.endswith("/"):
            raise RuntimeError(f"{ALLOWED_ORIGINS_VARIABLE} must list origins, scheme://host[:port] separated by commas, such as "
                               f"https://studio.example.com; {origin!r} is not one")
    return origins


def sqlalchemy_url(url: str, variable: str) -> str:
    """The address as SQLAlchemy needs it: `postgresql://` and `postgres://` become `postgresql+psycopg://`, the installed
    driver; `postgresql+psycopg://` passes unchanged; any other scheme is refused, naming the variable and the fix. Query
    parameters such as Neon's `sslmode=require` and `channel_binding=require` are kept; psycopg reads them."""
    try:
        parsed = make_url(url)
    except Exception as exc:  # SQLAlchemy raises ArgumentError; the message names the variable, not the secret
        raise RuntimeError(f"{variable} is not a database address SQLAlchemy can read: {exc}") from exc
    if parsed.drivername in ("postgresql", "postgres"):
        parsed = parsed.set(drivername=DRIVER)
    elif parsed.drivername != DRIVER:
        raise RuntimeError(f"{variable} must start with postgresql:// or {DRIVER}://, not {parsed.drivername}://; "
                           "the API installs psycopg only (ADR-0025)")
    return parsed.render_as_string(hide_password=False)


def assistant_settings(environ: Mapping[str, str]) -> AssistantSettings:
    """The assistant is off unless the provider is named; named, it needs its model and a credential, each refusal naming the variable."""
    provider = environ.get(ASSISTANT_PROVIDER_VARIABLE, "").strip().lower() or None
    if provider is None:
        return AssistantSettings(None, None)
    if provider not in PROVIDERS:
        raise RuntimeError(f"{ASSISTANT_PROVIDER_VARIABLE} must be one of {', '.join(PROVIDERS)} or unset, not {provider!r}")
    model = environ.get(ASSISTANT_MODEL_VARIABLE, "").strip() or None
    if model is None:
        raise RuntimeError(f"{ASSISTANT_MODEL_VARIABLE} is not set: name the model the assistant uses (see .env.example and ADR-0052), or unset "
                           f"{ASSISTANT_PROVIDER_VARIABLE} to run with the template writer only")
    if not any(environ.get(name, "").strip() for name in CREDENTIAL_VARIABLES):
        raise RuntimeError(f"{ASSISTANT_PROVIDER_VARIABLE}={provider} needs a credential: set {' or '.join(CREDENTIAL_VARIABLES)}, or unset "
                           f"{ASSISTANT_PROVIDER_VARIABLE} to run with the template writer only")
    models = feature_models(environ)
    return AssistantSettings(provider, model, fast_features(environ, model, models), models,
                             environ.get(TESTING_CREDENTIAL_VARIABLE, "").strip() or None)


def feature_models(environ: Mapping[str, str]) -> dict[str, str]:
    """The features asked of a model of their own (ADR-0225 amendment 3), as the deployment names them; none when unset or blank. A pair
    that is not `feature=model`, a name that is not a feature, a feature named twice or a model with no price is refused at startup."""
    from .model_costs import FEATURES, PRICES

    models: dict[str, str] = {}
    for pair in environ.get(FEATURE_MODELS_VARIABLE, "").split(","):
        if not pair.strip():
            continue
        name, _, model = (part.strip() for part in pair.partition("="))
        if name not in FEATURES:
            raise RuntimeError(f"{FEATURE_MODELS_VARIABLE} names {name or pair.strip()}, which is not a feature; write feature=model pairs, "
                               f"the features of {', '.join(FEATURES)}, separated by commas, or unset it")
        if name in models:
            raise RuntimeError(f"{FEATURE_MODELS_VARIABLE} names {name} twice; give it one model")
        if model not in PRICES:
            raise RuntimeError(f"{FEATURE_MODELS_VARIABLE} gives {name} the model {model or '(none)'}, which has no price here "
                               f"({', '.join(PRICES)}); its calls would not count toward a request's cost cap")
        models[name] = model
    return models


def fast_features(environ: Mapping[str, str], model: str, models: Mapping[str, str] | None = None) -> tuple[str, ...]:
    """The features whose calls ask for fast mode (ADR-0225), as the deployment names them; none when unset or blank. A name that is
    not a feature, or one whose model (`models`, else `model`) the fast price list does not hold, is refused at startup, never read
    as none."""
    from .model_costs import FAST_PRICES, FEATURES

    raw = environ.get(FAST_FEATURES_VARIABLE, "").strip()
    if not raw:
        return ()
    names = tuple(dict.fromkeys(name.strip() for name in raw.split(",") if name.strip()))
    unknown = [name for name in names if name not in FEATURES]
    if unknown:
        raise RuntimeError(f"{FAST_FEATURES_VARIABLE} names {', '.join(unknown)}, which is not a feature; name features of "
                           f"{', '.join(FEATURES)}, separated by commas, or unset it")
    for asked in ((models or {}).get(name, model) for name in names):
        if asked not in FAST_PRICES:
            raise RuntimeError(f"{FAST_FEATURES_VARIABLE} asks {asked} for fast mode, which has no fast price here ({', '.join(FAST_PRICES)}); "
                               f"unset it, or give those features another model in {FEATURE_MODELS_VARIABLE}")
    return names


def database_url_for_migrations(environ: Mapping[str, str] | None = None) -> str:
    """Migrations need the database even when recording is off, and need a session of their own: with a hosted server the
    unpooled address (DATABASE_URL_UNPOOLED) is used when it is set, because a pooled connection does not keep session state
    across statements; a server with one address (local Docker) uses DATABASE_URL."""
    if environ is None:
        load_dotenv(find_dotenv(usecwd=True), override=False)
        environ = os.environ
    unpooled = environ.get(UNPOOLED_DATABASE_VARIABLE, "").strip() or None
    if unpooled is not None:
        return sqlalchemy_url(unpooled, UNPOOLED_DATABASE_VARIABLE)
    settings = load_settings(environ)
    if settings.database_url is None:
        raise RuntimeError(f"{DATABASE_VARIABLE} is not set; migrations need the database even with {RECORDING_VARIABLE}=off")
    return settings.database_url
