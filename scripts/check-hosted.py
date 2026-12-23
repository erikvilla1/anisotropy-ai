"""Check a hosted Anisotropy after a deploy (ADR-0114): the site answers, the API answers with the commit just deployed, one
public coupon job goes through the queue to a solver and comes back with its result, and its fields read as JSON through the store's
link, which holds them gzipped (ADR-0050 amendment 4). Standard library only, so the runner's Python
runs it.

    python3 scripts/check-hosted.py --site https://anisotropy.dev --commit <sha> --values tests/fixtures/studio/values.json

Behind Cloudflare Access the check needs a service token the Access application admits (a policy with the action Service Auth): its
two halves come from CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET and go with every request. Without them, or with a token Access
does not admit, Access answers with its sign-in and the check says so.

In front of Access a redirect rule may send every request that carries no Access cookie to the public early-access page (ADR-0145),
whatever its headers: the check then reads that page as a visitor, takes Access's cookie from its calls under /api/, which the rule
leaves alone, and reads the home page with it once the API answers, as a signed-in browser does (ADR-0114 amendment 5). When Access
gives the token no cookie, the check says so as a warning, with the names of the cookies the site did set, and goes on: the job runs
through /api/, which the rule leaves alone (amendment 6). The rule's exception for a request that carries the token's header matches
the header's name as sent, in lower case (docs/walkthroughs/early-access.md), so the token's two names go in lower case: urllib would
send them over HTTP/1.1 as `Cf-Access-Client-Id`, which the rule still sends to the early-access page.

The values are the public IM7/8552 coupon's form rows, as the studio sends them (tests/fixtures/studio/values.json; never a team
coupon, ADR-0042), sent with no material code, so the machine names the material as it does for a blank row (ADR-0038 amendment 1). A
code means one thing on a machine: a fixed code is refused once the library's default dataset for the material changes (2026-12-02,
ADR-0164: "IM7 already names another material on this machine"). The job is started with the actor `test` and no PDF; it keeps its
coupon under the service token's owner (none) and replaces it each time. Exit 0 when every step passed; 1 with the step that failed and
what the site answered.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import http.client
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ACTOR = "test"  # one of the API's records.ACTORS: a check, not a person's run
AGENT = "anisotropy-deploy-check/1"  # Cloudflare refuses Python-urllib's own user agent with 403 before Access sees the request
SUMMARY = os.environ.get("GITHUB_STEP_SUMMARY")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # Access's sign-in is a redirect: report it, never follow it
        return None


TOKEN_NAMES = ("cf-access-client-id", "cf-access-client-secret")


class _TokenNamesLower:
    """Sends the token's two header names in lower case. urllib title-cases every name it sends (`Cf-Access-Client-Id`), and over
    HTTP/1.1 the redirect rule in front of Access reads a name as sent: its exception for the token is written in lower case, as HTTP/2
    sends every name, so a title-cased one is still sent to the early-access page (2026-12-04, checked on anisotropy.dev). A name is
    the same header in any case to Access."""

    def putheader(self, header, *values):
        name = header.decode("latin-1") if isinstance(header, bytes) else header
        super().putheader(name.lower() if name.lower() in TOKEN_NAMES else header, *values)


class _HTTPConnection(_TokenNamesLower, http.client.HTTPConnection):
    pass


class _HTTPSConnection(_TokenNamesLower, http.client.HTTPSConnection):
    pass


class _HTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_HTTPConnection, req)


class _HTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_HTTPSConnection, req, context=self._context)


def opener() -> urllib.request.OpenerDirector:
    """A visitor with no cookie yet, who keeps the cookies answered: Access answers a service token with its CF_Authorization cookie.
    The token's header names go in lower case (`_TokenNamesLower`)."""
    return urllib.request.build_opener(NoRedirect, urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), _HTTPHandler,
                                       _HTTPSHandler)


OPENER = opener()
SESSION = "CF_Authorization"  # Access's cookie: the redirect rule of ADR-0145 lets through only a request that carries it
EARLY_ACCESS = "/early-access"  # the public page that rule sends every other request to
NOT_ADMITTED = ("answered with Cloudflare Access's sign-in: CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET are missing or name a "
                "service token the Access application does not admit (docs/walkthroughs/hosted-deploy.md)")
# The API's words for the day's cap (coupon_jobs.py, ADR-0056): the one refusal of a job that is not a fault of the site.
DAY_CAP_WORDS = "the most allowed per day"
# The API's words for a job whose solver was shut down while it ran (coupon_jobs.SHUT_DOWN, ADR-0056 amendment 16): a rollout replaces
# the solvers' containers while the check runs, so such a job is started again, at most this many times.
SHUT_DOWN_WORDS = "was shut down before the job ended"
SHUT_DOWN_RESTARTS = 2


def headers() -> dict[str, str]:
    client_id, secret = os.environ.get("CF_ACCESS_CLIENT_ID", "").strip(), os.environ.get("CF_ACCESS_CLIENT_SECRET", "").strip()
    return {"CF-Access-Client-Id": client_id, "CF-Access-Client-Secret": secret} if client_id and secret else {}


GIVEN: set[str] = set()  # the names of the cookies the site set, never their values: what Access gives the token is not documented here


def _given(answer) -> None:
    for line in answer.get_all("Set-Cookie") or []:
        GIVEN.add(line.split("=", 1)[0].strip())


def call(url: str, body: dict | None = None, timeout: float = 60.0) -> tuple[int, bytes, dict[str, str]]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="GET" if body is None else "POST",
                                     headers={"Content-Type": "application/json", "User-Agent": AGENT, "X-Anisotropy-Actor": ACTOR, **headers()})
    try:
        with OPENER.open(request, timeout=timeout) as response:
            _given(response.headers)
            return response.status, response.read(), dict(response.headers)
    except urllib.error.HTTPError as exc:
        _given(exc.headers)
        return exc.code, exc.read(), dict(exc.headers)


def read_link(url: str, accept: str | None) -> tuple[bool, str]:
    """A job's file through the store's link, as a client fetches it: with no encoding asked for (urllib's `identity`), or with
    `Accept-Encoding: gzip`, as a browser asks. The link goes to the store, so it carries none of the site's headers or cookies. Whether
    it reads as a JSON object once the answer's own `Content-Encoding` is undone, and what came: its size and encoding."""
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, **({} if accept is None else {"Accept-Encoding": accept})})
    try:
        with urllib.request.urlopen(request, timeout=120.0) as response:
            raw, encoding = response.read(), (response.headers.get("Content-Encoding") or "").strip().lower()
    except (urllib.error.URLError, OSError) as exc:
        return False, f"the link did not answer: {exc}"
    try:
        text = gzip.decompress(raw) if encoding == "gzip" else raw
        ok = isinstance(json.loads(text), dict)
    except (OSError, EOFError, ValueError) as exc:
        return False, f"{len(raw):,} bytes, {encoding or 'no'} encoding, not JSON: {exc}"
    return ok, f"{len(raw):,} bytes{' gzipped' if encoding == 'gzip' else ''}"


def step(text: str) -> None:
    print(text, flush=True)
    if SUMMARY:
        with open(SUMMARY, "a", encoding="utf-8") as out:
            out.write(f"- {text}\n")


def where(job: dict) -> str:
    """Where a coupon job got to, from its status: when it was filed and when a solver took it up, the stage the tool reached, and the
    seconds of each phase so far (the solver's own: the input fetched, the coupons brought level with the store, the wait for the
    naming lock, the gate; then the tool's stages). A job that stalls is placed by what is missing (ADR-0056 amendment 17)."""
    filed, claimed = job.get("started_at"), job.get("claimed_at")
    took = ""
    if filed and claimed:
        try:
            took = f", {(dt.datetime.fromisoformat(claimed) - dt.datetime.fromisoformat(filed)).total_seconds():.0f} s after it was filed"
        except ValueError:
            took = ""
    timings = ", ".join(f"{name} {seconds:g}" for name, seconds in (job.get("timings") or {}).items()) or "none yet"
    return (f"  the job was filed at {filed}, taken up by a solver at {claimed or 'no time yet'}{took}; stage {job.get('stage')}; "
            f"its seconds so far: {timings}")


def fail(text: str) -> int:
    print(f"::error::{text}", flush=True)
    if SUMMARY:
        with open(SUMMARY, "a", encoding="utf-8") as out:
            out.write(f"- **Failed:** {text}\n")
    said_vitals()
    return 1


VITALS: list[str] = []  # the API's address once the check knows it


def said_vitals() -> None:
    """The API's vitals as it gives them at the end of the check, passed or not (ADR-0056 amendment 13): a start after the check's
    first answer is a restart, and a hold of its event loop names the code that held it. Said in the log only; never a failure."""
    if not VITALS:
        return
    try:
        status, body, _ = call(VITALS[0] + "/version", timeout=30.0)
        got = json.loads(body).get("vitals") if status == 200 else None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        print(f"  the API's vitals were not read: {type(exc).__name__}", flush=True)
        return
    if not isinstance(got, dict):
        print(f"  the API gives no vitals (answered {status})", flush=True)
        return
    held = got.get("loop_held_longest") or {}
    print(f"  the API's vitals: started {got.get('started_at')}, memory {json.dumps(got.get('memory'))}, longest loop hold "
          + (f"{held.get('seconds')} s at {held.get('at')} in {(held.get('where') or ['?'])[-1].strip()}" if held else "none"), flush=True)


MOVED = (301, 302, 303, 307, 308)


def signed_out(status: int, answer: dict[str, str]) -> bool:
    return status in MOVED and "cloudflareaccess.com" in answer.get("Location", answer.get("location", ""))


def sent_to_early_access(site: str, status: int, answer: dict[str, str]) -> bool:
    """Whether the answer is the redirect rule's: the site's own early-access page, not Access's sign-in on another host."""
    to = urllib.parse.urlsplit(urllib.parse.urljoin(site + "/", answer.get("Location", answer.get("location", ""))))
    return status in MOVED and to.netloc == urllib.parse.urlsplit(site).netloc and to.path.rstrip("/") == EARLY_ACCESS


def has_session() -> bool:
    return any(cookie.name == SESSION for handler in OPENER.handlers if isinstance(handler, urllib.request.HTTPCookieProcessor)
               for cookie in handler.cookiejar)


def wait_for(what: str, seconds: float, probe) -> tuple[bool, str]:
    """Probe every 10 s until it answers True or the time is up; the last answer says what was seen."""
    deadline, seen = time.monotonic() + seconds, "no answer"
    while True:
        try:
            ok, seen = probe()
        except (urllib.error.URLError, OSError, ValueError) as exc:
            ok, seen = False, f"{type(exc).__name__}: {exc}"
        if ok or time.monotonic() > deadline:
            return ok, seen
        print(f"  waiting for {what}: {seen}", flush=True)
        time.sleep(10.0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", required=True, help="the site's address, such as https://anisotropy.dev")
    parser.add_argument("--commit", default=None, help="the commit that was deployed; the API must answer with it")
    parser.add_argument("--values", type=Path, required=True, help="the coupon's form rows as JSON (tests/fixtures/studio/values.json)")
    parser.add_argument("--wait", type=float, default=600.0, help="seconds to wait for the API to answer with the commit")
    parser.add_argument("--timeout", type=float, default=900.0, help="seconds to wait for the coupon job")
    args = parser.parse_args()
    site, api = args.site.rstrip("/"), args.site.rstrip("/") + "/api"
    VITALS.append(api)
    if SUMMARY:
        with open(SUMMARY, "a", encoding="utf-8") as out:
            out.write(f"### The check of {site}\n\n")

    # 1. the site: its home page, from the deployed assets
    status, body, answer = call(site + "/")
    if signed_out(status, answer):
        return fail(f"{site} {NOT_ADMITTED}")
    behind = sent_to_early_access(site, status, answer)
    if behind:
        # The redirect rule of ADR-0145 runs before Access and reads the cookie only, so the token's two headers do not pass it. The
        # home page is read after step 2, with the cookie Access answers the token with on a path the rule leaves alone.
        status, body, _ = call(site + EARLY_ACCESS)
        if status != 200 or b"<html" not in body[:2000].lower():
            return fail(f"GET {site}{EARLY_ACCESS} answered {status}, not the early-access page a visitor without a session is sent to")
        step("A visitor without a session is sent to the early-access page, and it answers.")
        try:
            status, _, answer = call(api + "/version", timeout=30.0)
        except (urllib.error.URLError, OSError) as exc:  # a container still starting after the rollout: step 2 waits for it
            print(f"  the API did not answer yet ({type(exc).__name__}); it is waited for below", flush=True)
        else:
            if signed_out(status, answer):  # said at once, not after step 2's wait
                return fail(f"{site} {NOT_ADMITTED}")
    elif status != 200 or b"<html" not in body[:2000].lower():
        return fail(f"GET {site}/ answered {status}, not the home page")
    else:
        step(f"The home page answers ({len(body)} bytes).")

    # 2. the API's container, started on the deployed code: a deploy restarts it at the first request (ADR-0056 amendment 10)
    def version():
        status, body, answer = call(api + "/version", timeout=30.0)
        if signed_out(status, answer):
            return False, "Access's sign-in"
        if status != 200:
            return False, f"{status} {body[:200].decode('utf-8', 'replace')}"
        commit = json.loads(body).get("git_commit")
        return (args.commit is None or commit == args.commit), f"the API runs {commit}"

    t0 = time.monotonic()
    ok, seen = wait_for("the API on the deployed commit", args.wait, version)
    if not ok:
        return fail(f"after {args.wait:.0f} s the API still does not answer with {args.commit}: {seen}")
    step(f"The API answers after {time.monotonic() - t0:.0f} s; {seen}.")

    if behind and not has_session():
        # Seen on anisotropy.dev on 2026-12-01 (ADR-0114 amendment 6): Access admits the token and gives it no cookie, so the pages behind
        # the rule cannot be read. The early-access page answered from the deployed assets and the API from the deployed commit, and
        # the coupon job below goes through /api/, which the rule leaves alone, so the check goes on and says what it could not read.
        given = ", ".join(sorted(GIVEN)) or "none"
        print(f"::warning::{site}/ sends a request without Access's {SESSION} cookie to {EARLY_ACCESS} (the redirect rule of ADR-0145), and "
              f"Access gave the service token no such cookie (cookies the site set: {given}), so the home page behind the sign-in was not "
              "read. Likely causes, neither verified: Access is set to give service tokens no cookie (Zero Trust > Access controls > "
              "Access settings), or the rule needs an exception for a request that carries the CF-Access-Client-Id header "
              "(docs/walkthroughs/early-access.md)", flush=True)
        step(f"The home page behind the sign-in was not read: Access gave the service token no {SESSION} cookie (cookies set: {given}).")
    elif behind:  # 1, read now: right after a rollout the API can answer 503 for minutes, and Access may give its cookie only once it answers
        status, body, answer = call(site + "/")
        if sent_to_early_access(site, status, answer):
            return fail(f"{site}/ still sends the check to {EARLY_ACCESS} with Access's {SESSION} cookie: the redirect rule does not read "
                        "it as docs/walkthroughs/early-access.md says")
        if status != 200 or b"<html" not in body[:2000].lower():
            return fail(f"GET {site}/ answered {status} with Access's {SESSION} cookie, not the home page")
        step(f"The home page answers with Access's cookie ({len(body)} bytes).")

    # 2b. the model the chat reads with, if any, is one the Assistant check has been run with (ADR-0121 amendment 8)
    status, body, _ = call(api + "/v1/workspace/assistant", timeout=30.0)
    if status != 200:
        return fail(f"GET /api/v1/workspace/assistant answered {status}: {body[:200].decode('utf-8', 'replace')}")
    info = json.loads(body)
    if info.get("model") and info.get("checked") is False:
        return fail(f"the site's model {info['model']}, or one its planning asks (ANISOTROPY_FEATURE_MODELS), is not one the Assistant check has been run with: run the workflow \"Assistant check\" "
                    "with that model and add it to CHECKED_MODELS (api/src/anisotropy_api/assistant.py) by pull request, or set "
                    "ANISOTROPY_SITE_MODEL back in wrangler.jsonc (docs/ai-catalog.md)")
    step(f"The chat reads with {info['model'] + ', a checked model' if info.get('model') else 'its own patterns: no model is set'}.")

    # 3. one public coupon job, through the queue to a solver, to its result
    values = json.loads(args.values.read_text(encoding="utf-8"))
    values.pop("material_code", None)  # the machine names the material, so a new default dataset takes a code of its own (see above)
    deadline = time.monotonic() + args.timeout  # for the job from the first time it is asked for: a wait for an earlier job is part of it
    restarts = 0
    while True:
        while True:
            t0 = time.monotonic()
            try:
                status, body, _ = call(api + "/v1/coupon-jobs", {"values": values, "run_by": "deploy check", "pdf": False, "replace": True})
            except (urllib.error.URLError, OSError) as exc:  # a container replaced by the rollout under the request: asked again, in time
                if time.monotonic() > deadline:
                    return fail(f"POST /api/v1/coupon-jobs did not answer within {args.timeout:.0f} s: {type(exc).__name__}: {exc}")
                print(f"  the job's start did not answer ({type(exc).__name__}); asked again", flush=True)
                time.sleep(15.0)
                continue
            if status != 429:
                break
            refusal = body.decode("utf-8", "replace")
            if DAY_CAP_WORDS in refusal:  # the per-person daily cap (ADR-0056): the API, its database and its limits answered; no job is proved today
                print(f"::warning::the coupon job was refused by the daily cap, so no job ran: {refusal}", flush=True)
                step("The coupon job was not run: the day's cap for the check's jobs is reached.")
                return 0
            # One job at a time per person (ADR-0056): an earlier job of the check has not ended. One that is running ends within minutes,
            # so the check waits for it; one that never ends is a solver that holds it without finishing (2026-12-01: a job read
            # "running" for over 15 minutes, and this refusal was passed as the day's cap).
            if time.monotonic() > deadline:
                return fail(f"POST /api/v1/coupon-jobs was still refused after {args.timeout:.0f} s, so no job ran: {refusal[:400]} An earlier "
                            "job of the check has not ended; its solver may hold it without finishing")
            print(f"  waiting for an earlier job to end: {refusal[:200]}", flush=True)
            time.sleep(15.0)
        if status != 202:
            return fail(f"POST /api/v1/coupon-jobs answered {status}: {body[:400].decode('utf-8', 'replace')}")
        job = json.loads(body)
        print(f"job {job['job_id']} {job['state']}", flush=True)
        result_at = None
        while job["state"] in ("queued", "running"):
            if time.monotonic() > deadline:
                print("\n".join(job.get("log_tail") or []))
                print(where(job), flush=True)
                return fail(f"the coupon job is still {job['state']} after {args.timeout:.0f} s (stage {job.get('stage')})")
            time.sleep(3.0)
            try:
                status, body, _ = call(f"{api}/v1/coupon-jobs/{job['job_id']}", timeout=30.0)
            except (urllib.error.URLError, OSError) as exc:
                # 2026-12-18 (Deploy run 50370115460): the API's container was replaced by the rollout 8 s after the job was filed, this
                # read timed out, and the check ended with a traceback; the job is asked after again until the deadline
                print(f"  the job's status did not answer ({type(exc).__name__}); asked again", flush=True)
                continue
            if status != 200:
                return fail(f"GET the job answered {status}: {body[:400].decode('utf-8', 'replace')}")
            job = json.loads(body)
            if result_at is None and job.get("result"):
                result_at = time.monotonic() - t0
                print(f"  {result_at:6.1f} s  result: {job['result']}", flush=True)
        # A release replaces the solvers' containers while the check runs: the solver that runs the job is stopped and ends it with
        # these words (ADR-0056 amendment 16). That is the rollout, not a fault of the site, so the job is started again, a few times.
        print(where(job), flush=True)
        if job["state"] == "stopped" and SHUT_DOWN_WORDS in (job.get("message") or "") and restarts < SHUT_DOWN_RESTARTS:
            restarts += 1
            print(f"  the job's solver was shut down by the rollout before the job ended; started again ({restarts} of {SHUT_DOWN_RESTARTS})", flush=True)
            continue
        break
    if job["state"] != "done" or not job.get("result"):
        print("\n".join(job.get("log_tail") or []))
        return fail(f"the coupon job ended {job['state']} with no result: {job.get('message')}")
    done_at = time.monotonic() - t0
    step(f"One public coupon job ran through the queue: its result after {result_at if result_at is not None else done_at:.0f} s, done after {done_at:.0f} s.")

    # 4. its fields as the page reads them: through the store's link (ADR-0050 amendment 2), stored gzipped (amendment 4), read as JSON
    # both by a client that asks for no encoding and by one that asks for gzip, as a browser does
    status, body, answer = call(f"{api}/v1/coupon-jobs/{job['job_id']}/files/fields", timeout=60.0)
    if status in (301, 302, 303, 307, 308):
        link = next((value for name, value in answer.items() if name.lower() == "location"), "")  # the API sends it in lower case
        said = []
        for accept in (None, "gzip"):
            ok, what = read_link(link, accept)
            if not ok:
                return fail(f"the job's fields through the store's link, {'asked for gzip' if accept else 'asked for no encoding'}: {what}")
            said.append(f"{what} {'asked for gzip' if accept else 'asked for no encoding'}")
        step(f"The job's fields read as JSON through the store's link: {'; '.join(said)}.")
    elif status == 200:  # no store: the API serves the file from its disk
        try:
            json.loads(body)
        except ValueError as exc:
            return fail(f"GET the job's fields answered 200 with a body that is not JSON: {exc}")
        step(f"The job's fields read as JSON from the API itself ({len(body):,} bytes): no store link.")
    else:
        return fail(f"GET the job's fields answered {status}: {body[:400].decode('utf-8', 'replace')}")
    said_vitals()
    return 0


if __name__ == "__main__":
    sys.exit(main())
