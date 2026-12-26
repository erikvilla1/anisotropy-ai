"""Startup configuration: records on by default, refusal without a database, explicit off switch (ADR-0026)."""

import sys
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

from anisotropy_api.settings import (ASSISTANT_MODEL_VARIABLE, ASSISTANT_PROVIDER_VARIABLE, DATABASE_VARIABLE, RECORDING_VARIABLE,
                                     UNPOOLED_DATABASE_VARIABLE, database_url_for_migrations, load_settings, sqlalchemy_url,
                                     ACCESS_AUDIENCE_VARIABLE, ACCESS_TEAM_DOMAIN_VARIABLE, ALLOWED_ORIGINS_VARIABLE, LOCAL_ORIGINS,
                                     AccessSettings, allowed_origins)

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from assistant_live_common import site_model, site_setting  # noqa: E402


def test_records_on_by_default_with_database():
    settings = load_settings({DATABASE_VARIABLE: "postgresql+psycopg://u:p@127.0.0.1:5432/db"})
    assert settings.run_records is True
    assert settings.database_url == "postgresql+psycopg://u:p@127.0.0.1:5432/db"


@pytest.mark.parametrize("environ", [{}, {DATABASE_VARIABLE: ""}, {DATABASE_VARIABLE: "   "}])
def test_refuses_without_database(environ):
    with pytest.raises(RuntimeError) as excinfo:
        load_settings(environ)
    message = str(excinfo.value)
    assert DATABASE_VARIABLE in message and f"{RECORDING_VARIABLE}=off" in message


def test_explicit_off_needs_no_database():
    settings = load_settings({RECORDING_VARIABLE: "off"})
    assert settings.run_records is False
    assert settings.database_url is None


def test_off_keeps_a_database_address_when_given():
    settings = load_settings({RECORDING_VARIABLE: "OFF", DATABASE_VARIABLE: "postgresql+psycopg://u:p@h/db"})
    assert settings.run_records is False
    assert settings.database_url == "postgresql+psycopg://u:p@h/db"


@pytest.mark.parametrize("value", ["false", "0", "no", "yes", ""])
def test_rejects_other_switch_values(value):
    with pytest.raises(RuntimeError, match="must be 'on' or 'off'"):
        load_settings({RECORDING_VARIABLE: value, DATABASE_VARIABLE: "postgresql+psycopg://u:p@h/db"})


# ------------------------------------------------------------------------------- a hosted server's addresses (ADR-0056)

NEON_STYLE = "postgresql://u:p@ep-x-pooler.aws.neon.tech/db?sslmode=require&channel_binding=require"


def test_plain_postgresql_address_is_routed_to_psycopg_with_its_query_kept():
    routed = make_url(sqlalchemy_url(NEON_STYLE, DATABASE_VARIABLE))
    assert routed.drivername == "postgresql+psycopg"
    assert (routed.username, routed.password, routed.host, routed.database) == ("u", "p", "ep-x-pooler.aws.neon.tech", "db")
    assert dict(routed.query) == {"sslmode": "require", "channel_binding": "require"}
    assert sqlalchemy_url("postgres://u:p@h/db", DATABASE_VARIABLE) == "postgresql+psycopg://u:p@h/db"
    assert load_settings({DATABASE_VARIABLE: NEON_STYLE}).database_url.startswith("postgresql+psycopg://")


def test_psycopg_address_passes_unchanged():
    assert sqlalchemy_url("postgresql+psycopg://u:p@h/db", DATABASE_VARIABLE) == "postgresql+psycopg://u:p@h/db"


@pytest.mark.parametrize("value", ["postgresql+psycopg2://u:p@h/db", "mysql://u:p@h/db", "sqlite:///x.db"])
def test_other_drivers_are_refused_by_name(value):
    with pytest.raises(RuntimeError, match=f"{DATABASE_VARIABLE} must start with postgresql://"):
        load_settings({DATABASE_VARIABLE: value})


def test_unreadable_address_names_the_variable_not_the_value():
    with pytest.raises(RuntimeError, match="TEST_DATABASE_URL is not a database address"):
        sqlalchemy_url("not an address", "TEST_DATABASE_URL")


def test_migrations_prefer_the_unpooled_address():
    environ = {DATABASE_VARIABLE: NEON_STYLE, UNPOOLED_DATABASE_VARIABLE: "postgresql://u:p@ep-x.aws.neon.tech/db?sslmode=require"}
    assert database_url_for_migrations(environ) == "postgresql+psycopg://u:p@ep-x.aws.neon.tech/db?sslmode=require"


def test_migrations_use_the_one_address_of_a_local_server():
    assert database_url_for_migrations({DATABASE_VARIABLE: "postgresql+psycopg://u:p@127.0.0.1:5432/db"}) == "postgresql+psycopg://u:p@127.0.0.1:5432/db"
    with pytest.raises(RuntimeError, match="migrations need the database"):
        database_url_for_migrations({RECORDING_VARIABLE: "off"})


# --------------------------------------------------------------------------------------------- the assistant (ADR-0052)

OFF = {RECORDING_VARIABLE: "off"}


def test_the_assistant_is_off_unless_a_provider_is_named():
    settings = load_settings(OFF)
    assert settings.assistant.provider is None and settings.assistant.model is None and not settings.assistant.on
    assert load_settings({**OFF, ASSISTANT_PROVIDER_VARIABLE: "  "}).assistant.on is False


def test_a_named_provider_needs_its_model_and_a_credential():
    with pytest.raises(RuntimeError, match=f"{ASSISTANT_MODEL_VARIABLE} is not set"):
        load_settings({**OFF, ASSISTANT_PROVIDER_VARIABLE: "anthropic", "ANTHROPIC_API_KEY": "k"})
    with pytest.raises(RuntimeError, match="needs a credential: set ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN"):
        load_settings({**OFF, ASSISTANT_PROVIDER_VARIABLE: "anthropic", ASSISTANT_MODEL_VARIABLE: "claude-opus-5-5"})
    with pytest.raises(RuntimeError, match="must be one of anthropic or unset"):
        load_settings({**OFF, ASSISTANT_PROVIDER_VARIABLE: "other", ASSISTANT_MODEL_VARIABLE: "m", "ANTHROPIC_API_KEY": "k"})
    settings = load_settings({**OFF, ASSISTANT_PROVIDER_VARIABLE: "Anthropic", ASSISTANT_MODEL_VARIABLE: "claude-opus-5-5", "ANTHROPIC_AUTH_TOKEN": "t"})
    assert settings.assistant.on and settings.assistant.provider == "anthropic" and settings.assistant.model == "claude-opus-5-5"


def test_fast_mode_is_asked_only_for_the_features_a_deployment_names_and_a_wrong_name_is_refused():
    """ADR-0225: unset, no call asks for fast mode; named, only those features' calls; a name not a feature, or a model with no fast
    price, stops the start."""
    from anisotropy_api.settings import FAST_FEATURES_VARIABLE

    on = {**OFF, ASSISTANT_PROVIDER_VARIABLE: "anthropic", ASSISTANT_MODEL_VARIABLE: "claude-opus-5-5", "ANTHROPIC_API_KEY": "k"}
    assert load_settings(on).assistant.fast == () and load_settings({**on, FAST_FEATURES_VARIABLE: " "}).assistant.fast == ()
    assert load_settings({**on, FAST_FEATURES_VARIABLE: "plan_stages, plan_steps,plan_stages"}).assistant.fast == ("plan_stages", "plan_steps")
    with pytest.raises(RuntimeError, match="names planning, which is not a feature"):
        load_settings({**on, FAST_FEATURES_VARIABLE: "planning"})
    with pytest.raises(RuntimeError, match="asks claude-sonnet-5-5 for fast mode, which has no fast price"):
        load_settings({**on, ASSISTANT_MODEL_VARIABLE: "claude-sonnet-5-5", FAST_FEATURES_VARIABLE: "plan_steps"})
    with pytest.raises(RuntimeError, match="asks claude-opus-5-6 for fast mode, which has no fast price"):  # not on the Claude API (amendment 2)
        load_settings({**on, ASSISTANT_MODEL_VARIABLE: "claude-opus-5-6", FAST_FEATURES_VARIABLE: "plan_steps"})


def test_a_feature_may_ask_a_model_of_its_own_and_fast_mode_is_judged_by_that_model():
    """ADR-0225 amendment 3: unset, every call asks the assistant's model; named, only those features' calls ask the other; fast mode is
    refused by the model each feature asks, and a wrong name, a feature named twice or a model with no price stops the start."""
    from anisotropy_api.settings import FAST_FEATURES_VARIABLE, FEATURE_MODELS_VARIABLE

    on = {**OFF, ASSISTANT_PROVIDER_VARIABLE: "anthropic", ASSISTANT_MODEL_VARIABLE: "claude-opus-5-6", "ANTHROPIC_API_KEY": "k"}
    assert load_settings(on).assistant.models == {} and load_settings({**on, FEATURE_MODELS_VARIABLE: " "}).assistant.models == {}
    planning = {**on, FEATURE_MODELS_VARIABLE: "plan_stages=claude-opus-5-5, plan_steps = claude-opus-5-5"}
    fast = load_settings({**planning, FAST_FEATURES_VARIABLE: "plan_stages,plan_steps"}).assistant
    assert fast.model == "claude-opus-5-6" and fast.fast == ("plan_stages", "plan_steps")
    assert fast.models == {"plan_stages": "claude-opus-5-5", "plan_steps": "claude-opus-5-5"}
    with pytest.raises(RuntimeError, match="asks claude-opus-5-6 for fast mode, which has no fast price"):  # a call left on the site's model
        load_settings({**planning, FAST_FEATURES_VARIABLE: "plan_steps,explain_result"})
    for value, said in (("planning=claude-opus-5-5", "names planning, which is not a feature"), ("claude-opus-5-5", "is not a feature"),
                        ("plan_steps", "has no price here"), ("plan_steps=claude-made-up", "claude-made-up, which has no price here"),
                        ("plan_steps=claude-opus-5-5,plan_steps=claude-opus-5-6", "names plan_steps twice")):
        with pytest.raises(RuntimeError, match=said):
            load_settings({**on, FEATURE_MODELS_VARIABLE: value})


def test_the_api_starts_on_the_settings_the_site_gives_it():
    """ADR-0121 amendment 19: `wrangler.jsonc` names the site's model and what it asks of it; the API must start on them together."""
    from anisotropy_api.model_costs import PRICES
    from anisotropy_api.settings import FAST_FEATURES_VARIABLE, FEATURE_MODELS_VARIABLE

    given = {**OFF, ASSISTANT_PROVIDER_VARIABLE: "anthropic", "ANTHROPIC_API_KEY": "k", ASSISTANT_MODEL_VARIABLE: site_model(),
             FAST_FEATURES_VARIABLE: site_setting(FAST_FEATURES_VARIABLE) or "",
             FEATURE_MODELS_VARIABLE: site_setting(FEATURE_MODELS_VARIABLE) or ""}
    assert load_settings(given).assistant.model == site_model() and site_model() in PRICES


def test_the_site_model_is_one_the_assistant_check_has_been_run_with():
    """Red from the pull request that names a new model until its run is listed, so that no unchecked model goes live (ADR-0121)."""
    from anisotropy_api.assistant import CHECKED_MODELS
    from anisotropy_api.settings import FEATURE_MODELS_VARIABLE, feature_models

    others = feature_models({FEATURE_MODELS_VARIABLE: site_setting(FEATURE_MODELS_VARIABLE) or ""}).values()
    assert {site_model(), *others} <= set(CHECKED_MODELS), "run the Assistant check with the site's model and list the run (docs/ai-catalog.md)"


# ------------------------------------------------------------------------------------- Cloudflare Access and the origins (ADR-0056)

def test_access_is_off_unless_both_variables_are_set():
    settings = load_settings(OFF)
    assert not settings.access.on and settings.access == AccessSettings(None, None)


def test_access_is_on_with_both_and_the_addresses_follow():
    settings = load_settings({**OFF, ACCESS_TEAM_DOMAIN_VARIABLE: " MyTeam.cloudflareaccess.com ", ACCESS_AUDIENCE_VARIABLE: " aud-tag "})
    assert settings.access.on and settings.access.team_domain == "myteam.cloudflareaccess.com" and settings.access.audience == "aud-tag"
    assert settings.access.issuer == "https://myteam.cloudflareaccess.com"
    assert settings.access.certs_url == "https://myteam.cloudflareaccess.com/cdn-cgi/access/certs"


@pytest.mark.parametrize("environ, missing", [({ACCESS_TEAM_DOMAIN_VARIABLE: "t.cloudflareaccess.com"}, ACCESS_AUDIENCE_VARIABLE),
                                              ({ACCESS_AUDIENCE_VARIABLE: "aud-tag"}, ACCESS_TEAM_DOMAIN_VARIABLE)])
def test_one_access_variable_without_the_other_is_refused(environ, missing):
    with pytest.raises(RuntimeError, match=missing):
        load_settings({**OFF, **environ})


@pytest.mark.parametrize("domain", ["https://t.cloudflareaccess.com", "t.cloudflareaccess.com/", "example.com", "t", "t.cloudflareaccess.com:443"])
def test_a_domain_that_is_not_a_teams_is_refused(domain):
    with pytest.raises(RuntimeError, match=ACCESS_TEAM_DOMAIN_VARIABLE):
        load_settings({**OFF, ACCESS_TEAM_DOMAIN_VARIABLE: domain, ACCESS_AUDIENCE_VARIABLE: "aud-tag"})


def test_origins_are_the_local_ones_unless_the_variable_replaces_them():
    assert allowed_origins({}) == LOCAL_ORIGINS and load_settings(OFF).allowed_origins == LOCAL_ORIGINS
    given = allowed_origins({ALLOWED_ORIGINS_VARIABLE: " https://studio.example.com, http://localhost:3000 "})
    assert given == ("https://studio.example.com", "http://localhost:3000")
    assert load_settings({**OFF, ALLOWED_ORIGINS_VARIABLE: "https://studio.example.com"}).allowed_origins == ("https://studio.example.com",)


@pytest.mark.parametrize("value", ["studio.example.com", "https://studio.example.com/", "https://studio.example.com/api",
                                   "https://a.example.com,", "ftp://x.example.com", "https://a.example.com?x=1"])
def test_a_value_that_is_not_an_origin_is_refused(value):
    with pytest.raises(RuntimeError, match=ALLOWED_ORIGINS_VARIABLE):
        allowed_origins({ALLOWED_ORIGINS_VARIABLE: value})


# ---------------------------------------------------------------------------------------- the object store (ADR-0050 amendment 2)

from anisotropy_api.settings import STORAGE_VARIABLES, StorageSettings

STORE = dict(zip(STORAGE_VARIABLES, ("coupons", "https://account.r2.cloudflarestorage.com/", "key-id", "secret")))


def test_the_store_is_off_unless_all_four_variables_are_set():
    assert load_settings(OFF).storage == StorageSettings(None, None, None, None) and not load_settings(OFF).storage.on


def test_the_store_is_on_with_all_four_and_the_endpoint_loses_its_trailing_slash():
    settings = load_settings({**OFF, **STORE})
    assert settings.storage.on and settings.storage.bucket == "coupons" and settings.storage.endpoint == "https://account.r2.cloudflarestorage.com"
    assert settings.storage.access_key_id == "key-id" and settings.storage.secret_access_key == "secret"
    local = load_settings({**OFF, **STORE, "ANISOTROPY_R2_ENDPOINT": "http://127.0.0.1:9000"})  # a local MinIO
    assert local.storage.endpoint == "http://127.0.0.1:9000"


@pytest.mark.parametrize("missing", STORAGE_VARIABLES)
def test_some_but_not_all_store_variables_are_refused_naming_the_missing_one(missing):
    with pytest.raises(RuntimeError, match=missing):
        load_settings({**OFF, **{name: value for name, value in STORE.items() if name != missing}})


@pytest.mark.parametrize("endpoint", ["account.r2.cloudflarestorage.com", "https://account.r2.cloudflarestorage.com/bucket", "ftp://x", "https://x?y=1"])
def test_an_endpoint_that_is_not_an_address_is_refused(endpoint):
    with pytest.raises(RuntimeError, match="ANISOTROPY_R2_ENDPOINT"):
        load_settings({**OFF, **STORE, "ANISOTROPY_R2_ENDPOINT": endpoint})


# ------------------------------------------------------------------------------------- the per-user limits (ADR-0056, stage 5)

from anisotropy_api.settings import JOBS_PER_DAY_VARIABLE

ON = {DATABASE_VARIABLE: "postgresql+psycopg://u:p@h/db"}


def test_no_per_user_limit_unless_set():
    assert load_settings(ON).jobs_per_user_per_day is None and load_settings(OFF).jobs_per_user_per_day is None


def test_the_daily_cap_is_a_whole_number_with_records_on():
    assert load_settings({**ON, JOBS_PER_DAY_VARIABLE: " 20 "}).jobs_per_user_per_day == 20


@pytest.mark.parametrize("value", ["0", "-1", "2.5", "many", "1e3"])
def test_a_cap_that_is_not_a_whole_number_of_jobs_is_refused(value):
    with pytest.raises(RuntimeError, match=JOBS_PER_DAY_VARIABLE):
        load_settings({**ON, JOBS_PER_DAY_VARIABLE: value})


def test_a_cap_with_records_off_is_refused_not_ignored():
    with pytest.raises(RuntimeError, match="needs run records on"):
        load_settings({**OFF, JOBS_PER_DAY_VARIABLE: "5"})


from anisotropy_api.settings import MODEL_CALLS_PER_DAY_VARIABLE


def test_no_cap_on_calls_to_the_model_unless_set():
    assert load_settings(ON).model_calls_per_user_per_day is None and load_settings(OFF).model_calls_per_user_per_day is None


def test_the_cap_on_calls_to_the_model_is_a_whole_number_with_records_on():
    assert load_settings({**ON, MODEL_CALLS_PER_DAY_VARIABLE: " 100 "}).model_calls_per_user_per_day == 100


@pytest.mark.parametrize("value", ["0", "-1", "2.5", "many", "1e3"])
def test_a_cap_on_calls_that_is_not_a_whole_number_is_refused(value):
    with pytest.raises(RuntimeError, match=MODEL_CALLS_PER_DAY_VARIABLE):
        load_settings({**ON, MODEL_CALLS_PER_DAY_VARIABLE: value})


def test_a_cap_on_calls_with_records_off_is_refused_not_ignored():
    with pytest.raises(RuntimeError, match="needs run records on"):
        load_settings({**OFF, MODEL_CALLS_PER_DAY_VARIABLE: "100"})


from decimal import Decimal

from anisotropy_api.settings import CHECKS_MODEL_USD_VARIABLE


def test_our_own_checks_have_no_monthly_limit_unless_one_is_set_in_dollars():
    assert load_settings(ON).checks_model_usd_per_month is None and load_settings(OFF).checks_model_usd_per_month is None
    assert load_settings({**ON, CHECKS_MODEL_USD_VARIABLE: " 5 "}).checks_model_usd_per_month == Decimal(5)
    assert load_settings({**ON, CHECKS_MODEL_USD_VARIABLE: "0"}).checks_model_usd_per_month == Decimal(0)  # none at all is a limit too


@pytest.mark.parametrize("value", ["-1", "five", "1e3", "2.505", "$5", "nan"])
def test_a_monthly_limit_that_is_not_dollars_is_refused(value):
    with pytest.raises(RuntimeError, match=CHECKS_MODEL_USD_VARIABLE):
        load_settings({**ON, CHECKS_MODEL_USD_VARIABLE: value})


def test_a_monthly_limit_with_records_off_is_refused_not_ignored():
    with pytest.raises(RuntimeError, match="needs run records on"):
        load_settings({**OFF, CHECKS_MODEL_USD_VARIABLE: "5"})


def test_sets_of_problems_may_spend_nothing_unless_a_day_s_dollars_are_set():
    from anisotropy_api.settings import BATCH_MODEL_USD_VARIABLE

    assert load_settings(ON).batch_model_usd_per_day == 0 and load_settings(OFF).batch_model_usd_per_day == 0
    assert load_settings({**ON, BATCH_MODEL_USD_VARIABLE: "4.50"}).batch_model_usd_per_day == Decimal("4.5")
    with pytest.raises(RuntimeError, match=f"{BATCH_MODEL_USD_VARIABLE} must be US dollars a day"):
        load_settings({**ON, BATCH_MODEL_USD_VARIABLE: "lots"})
    with pytest.raises(RuntimeError, match="needs run records on"):
        load_settings({**OFF, BATCH_MODEL_USD_VARIABLE: "4"})


# ------------------------------------------------------------------------------- the job queue (ADR-0056 amendment 3)

from anisotropy_api.settings import JOB_ROLE_VARIABLE


def test_jobs_run_in_this_process_unless_a_role_is_set():
    assert load_settings(ON).job_role is None and load_settings({**ON, **STORE, JOB_ROLE_VARIABLE: " "}).job_role is None


@pytest.mark.parametrize("role", ["queue", "solver"])
def test_a_role_needs_the_jobs_table_and_the_store(role):
    assert load_settings({**ON, **STORE, JOB_ROLE_VARIABLE: role}).job_role == role
    with pytest.raises(RuntimeError, match="needs run records"):
        load_settings({**OFF, **STORE, JOB_ROLE_VARIABLE: role})
    with pytest.raises(RuntimeError, match="needs the object store"):
        load_settings({**ON, JOB_ROLE_VARIABLE: role})


def test_an_unknown_role_is_refused():
    with pytest.raises(RuntimeError, match="must be one of queue, solver"):
        load_settings({**ON, **STORE, JOB_ROLE_VARIABLE: "worker"})


from anisotropy_api.settings import CONNECTOR_UPLOADS_VARIABLE, FOUNDER_EMAILS_VARIABLE

BEHIND_ACCESS = {**ON, ACCESS_TEAM_DOMAIN_VARIABLE: "myteam.cloudflareaccess.com", ACCESS_AUDIENCE_VARIABLE: "a" * 64}


def test_no_founder_sees_every_upload_and_the_connectors_route_keeps_access_unless_set():
    for environ in (ON, OFF, BEHIND_ACCESS, {**BEHIND_ACCESS, CONNECTOR_UPLOADS_VARIABLE: " off "}, {**ON, CONNECTOR_UPLOADS_VARIABLE: "off"}):
        assert load_settings(environ).founder_emails == frozenset() and load_settings(environ).connector_uploads is False


def test_the_reviewing_engineers_are_named_by_email_behind_access_and_by_nothing_else():
    from anisotropy_api.settings import REVIEWER_EMAILS_VARIABLE
    for environ in (ON, OFF, BEHIND_ACCESS):
        assert load_settings(environ).reviewer_emails == frozenset()
    settings = load_settings({**BEHIND_ACCESS, REVIEWER_EMAILS_VARIABLE: " Engineer@Example.com , second@example.com "})
    assert settings.reviewer_emails == frozenset({"engineer@example.com", "second@example.com"}) and settings.founder_emails == frozenset()
    with pytest.raises(RuntimeError, match="must list emails"):
        load_settings({**BEHIND_ACCESS, REVIEWER_EMAILS_VARIABLE: "an engineer"})
    with pytest.raises(RuntimeError, match="who closes a job as verified by signed-in email, which only Cloudflare Access gives"):
        load_settings({**ON, REVIEWER_EMAILS_VARIABLE: "engineer@example.com"})


def test_the_founders_are_named_by_email_behind_access():
    settings = load_settings({**BEHIND_ACCESS, FOUNDER_EMAILS_VARIABLE: " One@Example.com , two@example.com "})
    assert settings.founder_emails == frozenset({"one@example.com", "two@example.com"})


@pytest.mark.parametrize("value", ["erik", "one@example.com;two@example.com", "one@example.com,", "one@example.com two@example.com", "@example.com"])
def test_a_founders_list_that_is_not_emails_is_refused(value):
    with pytest.raises(RuntimeError, match=FOUNDER_EMAILS_VARIABLE):
        load_settings({**BEHIND_ACCESS, FOUNDER_EMAILS_VARIABLE: value})


def test_founders_without_access_are_refused_not_ignored():
    with pytest.raises(RuntimeError, match="only Cloudflare Access gives"):
        load_settings({**ON, FOUNDER_EMAILS_VARIABLE: "one@example.com"})


def test_the_connectors_route_is_opened_to_its_token_only_by_the_word_on_behind_access():
    assert load_settings({**BEHIND_ACCESS, CONNECTOR_UPLOADS_VARIABLE: " ON "}).connector_uploads is True
    with pytest.raises(RuntimeError, match="must be 'on' or 'off'"):
        load_settings({**BEHIND_ACCESS, CONNECTOR_UPLOADS_VARIABLE: "yes"})
    with pytest.raises(RuntimeError, match="without Access\\s+the route takes an upload token already"):
        load_settings({**ON, CONNECTOR_UPLOADS_VARIABLE: "on"})


from anisotropy_api.settings import docs_urls


def test_the_api_publishes_its_documentation_locally_and_not_behind_access():
    """The hosted tier, behind Cloudflare Access, serves no /docs, /redoc or OpenAPI schema; a local API keeps them (ADR-0091 amendment 2)."""
    assert docs_urls({}) == {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}
    assert docs_urls({ACCESS_TEAM_DOMAIN_VARIABLE: " "}) == docs_urls({})
    assert docs_urls({ACCESS_TEAM_DOMAIN_VARIABLE: "team.cloudflareaccess.com", ACCESS_AUDIENCE_VARIABLE: "aud"}) == {
        "docs_url": None, "redoc_url": None, "openapi_url": None}


def test_the_testing_key_is_read_when_set_and_never_printed():
    on = {**OFF, "ANISOTROPY_ASSISTANT_PROVIDER": "anthropic", "ANISOTROPY_ASSISTANT_MODEL": "claude-opus-5-6", "ANTHROPIC_API_KEY": "site-key"}
    assert load_settings(on).assistant.testing_key is None and load_settings({**on, "ANTHROPIC_API_KEY_TESTING": "  "}).assistant.testing_key is None
    settings = load_settings({**on, "ANTHROPIC_API_KEY_TESTING": " testing-key "})
    assert settings.assistant.testing_key == "testing-key"
    assert "testing-key" not in repr(settings) and "testing-key" not in str(settings.assistant)
