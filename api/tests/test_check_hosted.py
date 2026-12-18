"""The check after a deploy (scripts/check-hosted.py, ADR-0114 amendment 5), run against a stand-in for the hosted site on this
machine: the redirect of ADR-0145 that sends a request without Access's cookie to the early-access page, Access's answer to the
service token, and the API's refusals of a job. No request leaves the machine."""

import gzip
import importlib.util
import json
import sys
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from anisotropy_api.coupon_jobs import SHUT_DOWN

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_hosted", ROOT / "scripts" / "check-hosted.py")
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)

COMMIT = "a" * 40
# The API's own sentences (coupon_jobs.JobManager._within_limits, ADR-0056).
RUNNING = "Your analysis started at 03:19 UTC is still running. Wait for it to finish, then run this one."
DAY_CAP = ("You have started 20 analyses today, the most allowed per day. You can start another after midnight UTC, or contact us "
           "for a higher limit.")
HOME = b"<!DOCTYPE html><html><body>home</body></html>"
PUBLIC = b"<!DOCTYPE html><html><body>early access</body></html>"
FIELDS = json.dumps({"summary": {"reaction_N": 16210.0}, "elements": list(range(200))}).encode("utf-8")


class Site:
    """What the stand-in does, and what it was asked."""

    def __init__(self, rule=False, cookie=True, public=200, refusals=(), cold=0, other=None, exception=False, store="r2", endings=()):
        self.rule, self.cookie, self.public, self.refusals = rule, cookie, public, list(refusals)
        self.endings = list(endings)  # how the first jobs end, in order, as (state, message); each later job ends done
        # the rule's exception for the token's header, matched on the name as sent, in lower case, as Cloudflare does over HTTP/1.1
        self.exception = exception
        self.names: set[str] = set()  # every header name as it came, in its case
        self.other = other  # a cookie of another name the site sets on every answer of the API, as a load balancer's
        self.cold = cold  # how many calls of the API are answered 503 with no cookie first: its container right after a rollout
        self.asked: list[tuple[str, str, bool]] = []  # method, path, whether Access's cookie came with it
        self.jobs = 0
        self.sent: list[dict] = []  # the values of each coupon job asked for
        # how the store's link serves the job's fields, stored gzipped (ADR-0050 amendment 4): "r2" decodes them for a client that does
        # not ask for gzip, "moto" sends the stored bytes always, "bare" sends them with no Content-Encoding, None means no store: the
        # API serves the file itself
        self.store = store
        self.store_asked: list[tuple[str | None, bool]] = []  # each fetch of the link: its Accept-Encoding, whether a site header came


def _handler(site: Site):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _answer(self, status, body=b"", kind="text/html", extra=()):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            for name, value in extra:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status, value, extra=()):
            self._answer(status, json.dumps(value).encode("utf-8"), "application/json", extra)

        def _serve(self, method):
            session = "CF_Authorization" in (self.headers.get("Cookie") or "")
            token = self.headers.get("CF-Access-Client-Id") == "id" and self.headers.get("CF-Access-Client-Secret") == "secret"
            site.asked.append((method, self.path, session))
            site.names.update(self.headers.keys())
            if self.path == "/early-access":  # Access's bypass: public
                return self._answer(site.public, PUBLIC)
            if self.path.startswith("/store/"):  # the store's link: another host in truth, outside Access
                accept = self.headers.get("Accept-Encoding")
                site.store_asked.append((accept, bool(self.headers.get("CF-Access-Client-Id")) or "CF_Authorization" in (self.headers.get("Cookie") or "")))
                packed = gzip.compress(FIELDS)
                if site.store == "r2" and "gzip" not in (accept or ""):
                    return self._answer(200, FIELDS, "application/json")
                return self._answer(200, packed, "application/json", [] if site.store == "bare" else [("Content-Encoding", "gzip")])
            api = self.path.startswith("/api/")
            excepted = site.exception and "cf-access-client-id" in self.headers.keys()
            if site.rule and not session and not api and not excepted:  # the redirect rule runs before Access and reads the cookie only
                return self._answer(302, extra=[("Location", f"http://{self.headers['Host']}/early-access")])
            if not token and not session:
                return self._answer(302, extra=[("Location", "https://team.cloudflareaccess.com/cdn-cgi/access/login/site")])
            if api and site.cold > 0:
                site.cold -= 1
                return self._json(503, {"detail": "There is no Container instance available at this time"})
            given = [("Set-Cookie", "CF_Authorization=a.b.c; Path=/; HttpOnly")] if site.cookie and token and not session else []
            if api and site.other:
                given = [*given, ("Set-Cookie", f"{site.other}=secret-value; Path=/")]
            if self.path == "/":
                return self._answer(200, HOME, extra=given)
            if self.path == "/api/version":
                return self._json(200, {"git_commit": COMMIT}, given)
            if self.path == "/api/v1/workspace/assistant":
                return self._json(200, {"model": None}, given)
            if self.path == "/api/v1/coupon-jobs" and method == "POST":
                site.sent.append(json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))["values"])
                if site.refusals:
                    return self._json(429, {"detail": site.refusals.pop(0)}, given)
                site.jobs += 1
                return self._json(202, {"job_id": "j1", "state": "queued", "stage": None}, given)
            if self.path == "/api/v1/coupon-jobs/j1/files/fields":
                if site.store is None:
                    return self._answer(200, FIELDS, "application/json", given)
                return self._answer(307, extra=[*given, ("location", f"http://{self.headers['Host']}/store/fields.json?X-Amz-Signature=x")])
            if self.path == "/api/v1/coupon-jobs/j1":
                filed = {"started_at": "2026-12-18T21:55:20+00:00", "claimed_at": "2026-12-18T21:55:31+00:00", "timings": {"restore_s": 12.0}}
                if site.jobs <= len(site.endings):
                    state, message = site.endings[site.jobs - 1]
                    return self._json(200, {"job_id": "j1", "state": state, "stage": None, "result": None, "message": message, **filed}, given)
                return self._json(200, {"job_id": "j1", "state": "done", "stage": None, "result": {"fpf": 1.0}, **filed}, given)
            return self._answer(404)

        def do_GET(self):
            self._serve("GET")

        def do_POST(self):
            self._serve("POST")

    return Handler


@pytest.fixture
def run(monkeypatch, tmp_path, capsys):
    """Runs the check against a stand-in site: its exit code, what it printed and the site as it was left."""
    servers = []

    def go(site: Site, timeout="900", token=True, rows=None):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(site))
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        values = tmp_path / "values.json"
        values.write_text(json.dumps(rows or {}), encoding="utf-8")
        for name, value in (("CF_ACCESS_CLIENT_ID", "id"), ("CF_ACCESS_CLIENT_SECRET", "secret")):
            monkeypatch.setenv(name, value) if token else monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
        monkeypatch.setattr(check, "SUMMARY", None)
        monkeypatch.setattr(check, "OPENER", check.opener())  # a fresh visitor: no cookie of an earlier test
        monkeypatch.setattr(check, "GIVEN", set())
        monkeypatch.setattr(check.time, "sleep", lambda seconds: None)
        monkeypatch.setattr(sys, "argv", ["check-hosted.py", "--site", f"http://127.0.0.1:{server.server_address[1]}", "--commit", COMMIT,
                                          "--values", str(values), "--timeout", timeout])
        code = check.main()
        return code, capsys.readouterr().out, site

    yield go
    for server in servers:
        server.shutdown()
        server.server_close()


def test_a_site_with_no_redirect_is_checked_as_before(run):
    code, out, site = run(Site())
    assert code == 0, out
    assert [(method, path) for method, path, _ in site.asked[:2]] == [("GET", "/"), ("GET", "/api/version")]
    assert "The home page answers" in out and "One public coupon job ran through the queue" in out
    assert "early-access" not in out


def test_the_job_s_fields_read_as_json_through_the_store_s_link_however_the_store_sends_them(run):
    """ADR-0050 amendment 4: the fields are stored gzipped. R2 decodes them for a client that asks for no encoding and sends them as
    stored to one that asks for gzip; moto sends them as stored always. Either reads as JSON, and the link gets no header of the site."""
    code, out, site = run(Site())
    assert code == 0, out
    assert [accept for accept, _ in site.store_asked] == ["identity", "gzip"] and not any(sent for _, sent in site.store_asked)
    assert "The job's fields read as JSON through the store's link" in out and "gzipped asked for gzip" in out
    code, out, _ = run(Site(store="moto"))
    assert code == 0, out
    code, out, _ = run(Site(store=None))  # no store: the API serves the file
    assert code == 0 and "from the API itself" in out, out
    code, out, _ = run(Site(store="bare"))  # gzip with no Content-Encoding: what a browser could not read
    assert code == 1 and "not JSON" in out, out


def test_the_coupon_job_is_sent_with_no_material_code_so_the_machine_names_the_material(run):
    # 2026-12-02: once IM7/8552's default dataset changed (ADR-0164), the fixed code IM7 of the studio's values was refused on the
    # hosted machine, whose earlier check coupon holds IM7 for the measured means (ADR-0038: a code means one thing on a machine).
    code, out, site = run(Site(), rows={"library": "im7-8552", "material_code": "IM7", "layup_code": "L1"})
    assert code == 0, out
    assert site.sent == [{"library": "im7-8552", "layup_code": "L1"}]


def test_behind_the_early_access_redirect_the_check_takes_access_s_cookie_and_reads_the_home_page_with_it(run):
    code, out, site = run(Site(rule=True))
    assert code == 0, out
    assert ("GET", "/", False) in site.asked, "asked as a visitor first"
    assert ("GET", "/early-access", False) in site.asked, "the page a visitor is sent to is read"
    assert ("GET", "/", True) in site.asked, "the home page is read with Access's cookie"
    assert "A visitor without a session is sent to the early-access page, and it answers" in out
    assert "The home page answers with Access's cookie" in out and "One public coupon job ran through the queue" in out
    assert site.jobs == 1


def test_an_api_that_answers_503_after_a_rollout_is_waited_for_before_the_cookie_is_asked_of_access(run):
    code, out, site = run(Site(rule=True, cold=3))
    assert code == 0, out
    assert "waiting for the API on the deployed commit: 503" in out
    assert ("GET", "/", True) in site.asked and "The home page answers with Access's cookie" in out
    assert site.jobs == 1


def test_an_api_that_times_out_right_after_the_early_access_step_is_waited_for_not_a_traceback(run, monkeypatch):
    # anisotropy.dev on 2026-12-04 (Deploy run 47238051712): the first /version call after the early-access page timed out while the
    # new container started, and the check ended with a traceback; a re-run 15 minutes later passed
    real, timed_out = check.call, []

    def call(url, body=None, timeout=60.0):
        if url.endswith("/api/version") and not timed_out:
            timed_out.append(url)
            raise TimeoutError("The read operation timed out")
        return real(url, body, timeout)

    monkeypatch.setattr(check, "call", call)
    code, out, site = run(Site(rule=True))
    assert code == 0, out
    assert timed_out and "the API did not answer yet (TimeoutError); it is waited for below" in out
    assert "One public coupon job ran through the queue" in out and site.jobs == 1


def test_no_cookie_from_access_is_a_warning_that_names_the_cookies_set_and_the_coupon_job_still_runs(run):
    # anisotropy.dev on 2026-12-01 (Deploy run 46591085095): Access admitted the token and gave it no cookie (ADR-0114 amendment 6)
    code, out, site = run(Site(rule=True, cookie=False, other="__cflb"))
    assert code == 0, out
    assert "::warning::" in out and "::error::" not in out
    assert "early-access" in out and "CF_Authorization" in out and "ADR-0145" in out
    assert "Access settings" in out and "CF-Access-Client-Id" in out
    assert "cookies the site set: __cflb" in out and "secret-value" not in out, "names only, never a value"
    assert ("GET", "/", True) not in site.asked, "the home page is not asked again with no cookie to send"
    assert "the API runs" in out and "One public coupon job ran through the queue" in out
    assert site.jobs == 1


def test_the_token_s_header_names_go_in_lower_case_so_the_rule_s_exception_lets_its_page_requests_through(run):
    # 2026-12-04: the rule's exception on anisotropy.dev, `not any(http.request.headers.names[*] eq "cf-access-client-id")`, matches a
    # name as sent; over HTTP/1.1 urllib sent `Cf-Access-Client-Id` and was still sent to the early-access page.
    code, out, site = run(Site(rule=True, cookie=False, exception=True))
    assert code == 0, out
    assert {"cf-access-client-id", "cf-access-client-secret"} <= site.names
    assert not {"Cf-Access-Client-Id", "Cf-Access-Client-Secret", "CF-Access-Client-Id"} & site.names
    assert "The home page answers" in out and "::warning::" not in out
    assert "One public coupon job ran through the queue" in out


def test_no_cookie_and_no_other_cookie_says_none(run):
    code, out, _ = run(Site(rule=True, cookie=False))
    assert code == 0, out
    assert "cookies the site set: none" in out


def test_an_early_access_page_that_does_not_answer_fails(run):
    code, out, site = run(Site(rule=True, public=503))
    assert code == 1
    assert "/early-access answered 503" in out


def test_without_a_token_the_redirect_is_reported_as_the_missing_token(run):
    code, out, _ = run(Site(rule=True), token=False)
    assert code == 1
    assert "CF_ACCESS_CLIENT_ID" in out and "Cloudflare Access's sign-in" in out


def test_a_job_refused_because_an_earlier_one_never_ends_fails_the_check(run):
    code, out, site = run(Site(refusals=[RUNNING] * 10_000), timeout="0.2")
    assert code == 1, "a job that never ran is not a pass"
    assert "::error::" in out and "is still running" in out and "no job ran" in out
    assert site.jobs == 0


def test_a_job_refused_while_an_earlier_one_ends_is_started_once_it_has(run):
    code, out, site = run(Site(refusals=[RUNNING, RUNNING]))
    assert code == 0, out
    assert site.jobs == 1 and "waiting for an earlier job to end" in out
    assert "One public coupon job ran through the queue" in out


def test_the_day_s_cap_is_still_a_warning(run):
    code, out, site = run(Site(refusals=[DAY_CAP]))
    assert code == 0
    assert "::warning::" in out and "daily cap" in out and site.jobs == 0


def test_the_cap_s_words_are_the_api_s_own():
    """The check tells the day's cap from a job still running by the cap's words; they are read here from the API's source so a
    change of wording there fails this test rather than turning a refusal into a pass or a failure unseen."""
    source = (ROOT / "api" / "src" / "anisotropy_api" / "coupon_jobs.py").read_text(encoding="utf-8")
    assert check.DAY_CAP_WORDS in source
    assert check.DAY_CAP_WORDS in DAY_CAP and check.DAY_CAP_WORDS not in RUNNING


def test_a_job_s_status_that_does_not_answer_while_the_rollout_replaces_the_api_is_asked_again_not_a_traceback(run, monkeypatch):
    # anisotropy.dev on 2026-12-18 (Deploy run 50370115460): the API's container was replaced 8 s after the job was filed, the read of
    # the job's status timed out, and the check ended with a traceback (ADR-0056 amendment 16)
    real, timed_out = check.call, []

    def call(url, body=None, timeout=60.0):
        if url.endswith("/api/v1/coupon-jobs/j1") and len(timed_out) < 2:
            timed_out.append(url)
            raise TimeoutError("The read operation timed out")
        return real(url, body, timeout)

    monkeypatch.setattr(check, "call", call)
    code, out, site = run(Site())
    assert code == 0, out
    assert len(timed_out) == 2 and "the job's status did not answer (TimeoutError); asked again" in out
    assert site.jobs == 1 and "One public coupon job ran through the queue" in out


def test_a_job_s_start_that_does_not_answer_is_asked_again(run, monkeypatch):
    real, dropped = check.call, []

    def call(url, body=None, timeout=60.0):
        if url.endswith("/api/v1/coupon-jobs") and body is not None and not dropped:
            dropped.append(url)
            raise urllib.error.URLError(ConnectionResetError("the connection was reset"))
        return real(url, body, timeout)

    monkeypatch.setattr(check, "call", call)
    code, out, site = run(Site())
    assert code == 0, out
    assert dropped and "the job's start did not answer (URLError); asked again" in out and site.jobs == 1


def test_a_job_whose_solver_the_rollout_shut_down_is_started_again(run):
    """ADR-0056 amendment 16: a release replaces the solvers' containers while the check runs; a job its solver ended with the
    shutdown's words is the rollout's doing, so it is started again, at most twice."""
    code, out, site = run(Site(endings=[("stopped", SHUT_DOWN)]))
    assert code == 0, out
    assert site.jobs == 2 and "started again (1 of 2)" in out and "One public coupon job ran through the queue" in out


def test_a_job_shut_down_every_time_or_stopped_for_another_reason_fails_the_check(run):
    code, out, site = run(Site(endings=[("stopped", SHUT_DOWN)] * 3))
    assert code == 1 and site.jobs == 3 and "started again (2 of 2)" in out and "ended stopped with no result" in out, out
    code, out, site = run(Site(endings=[("stopped", "the job ran longer than 12 minutes, the per-job limit")]))
    assert code == 1 and site.jobs == 1 and "started again" not in out, out


def test_the_shutdown_s_words_are_the_api_s_own():
    assert check.SHUT_DOWN_WORDS in SHUT_DOWN


def test_the_check_says_where_its_job_got_to_whatever_its_end(run):
    """ADR-0056 amendment 17: when the job was filed and taken up, its stage and the seconds of each phase so far, so a job that stalls
    is placed by what is missing; for a job that ended well too."""
    code, out, _ = run(Site(endings=[("stopped", "this job ran for more than 14 minutes")]))
    assert code == 1 and "taken up by a solver at 2026-12-18T21:55:31+00:00, 11 s after it was filed" in out and "restore_s 12" in out, out
    code, out, _ = run(Site())
    assert code == 0 and "its seconds so far: restore_s 12" in out, out
    assert check.where({"started_at": None, "claimed_at": None}).endswith("taken up by a solver at no time yet; stage None; its seconds so far: none yet")
