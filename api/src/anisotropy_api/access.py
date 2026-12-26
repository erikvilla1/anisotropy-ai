"""Cloudflare Access in front of the API (ADR-0056): when the settings name the team domain and the application's audience tag,
every request except GET /healthz and a CORS preflight must carry the token Access adds to each request it lets through, the
`Cf-Access-Jwt-Assertion` header: signed by one of the team's published keys, issued by that team, for this application, not
expired. The signed-in email the token carries goes with the request to the run records (ADR-0026 amendment 1). Without the
settings nothing here runs, and the API is the local one with no sign-in (ADR-0011).

The keys are read from https://<team>.cloudflareaccess.com/cdn-cgi/access/certs and cached. Access rotates them every six weeks
and keeps the old one valid for seven days, so a token whose key id is not in the cached set makes the client fetch the set again.
A service token carries no email; its request passes with no email recorded. A set of problems solved at once (ADR-0241) is many people's
work under our one service token: such a request may name which of them it is for in the `X-Anisotropy-Batch-Person` header, and is then
that made-up person's, with an address no mail can reach. The header is read from a service token's request alone.

Four routes are the connector's (ADR-0094 step 5, amendments 1 and 4), asked from a user's machine under Abaqus, where nobody signs
in: POST /v1/connector/uploads sends a bundle, POST /v1/connector/pair swaps a one-time code for an upload token, and
GET /v1/connector/runs/<id>/coupon and .../build-script read a run of the token's owner, as data and as a script. Only when the settings say so
(`app.state.connector_uploads`) are these requests let through without Access's token; each handler then checks the upload token
or the one-time code, and nothing else is reachable that way.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWTError
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .settings import AccessSettings

HEADER = "Cf-Access-Jwt-Assertion"
BATCH_HEADER = "X-Anisotropy-Batch-Person"
BATCH_DOMAIN = "@batch.invalid"  # .invalid is reserved (RFC 2606): no real person's address ends so
_BATCH_PERSON = re.compile(r"[a-z0-9]{1,24}-[0-9]{2,3}")  # the run, and the problem's number in it
ALGORITHMS = ["RS256"]  # what Access signs with; nothing else is accepted
EXEMPT_PATHS = frozenset({"/healthz"})  # what a platform polls before any user has signed in
CONNECTOR_UPLOADS = "/v1/connector/uploads"  # POST alone, and only with the setting on: checked by an upload token in its handler
CONNECTOR_PAIR = "/v1/connector/pair"  # POST alone: checked by a one-time code in its handler
CONNECTOR_RUNS = "/v1/connector/runs"  # GET of /<job id>/coupon and /<job id>/build-script alone: checked by an upload token in the handler
_OWN_RUN = re.compile(r"/v1/connector/runs/[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}/(?:coupon|build-script)")


def connector_route(method: str, path: str) -> bool:
    """Whether a request is one of the connector's own, which its handler checks without Access's token."""
    if method == "POST":
        return path in (CONNECTOR_UPLOADS, CONNECTOR_PAIR)
    return method == "GET" and _OWN_RUN.fullmatch(path) is not None


class TeamKeysUnavailable(RuntimeError):
    """The team's keys could not be fetched, so no token can be checked."""


def verifier(settings: AccessSettings, key_for: Callable[[str], Any] | None = None) -> Callable[[str], dict]:
    """A function that checks one token and returns its claims, or raises jwt's error for what is wrong with it. The key comes
    from the team's published set by the token's key id; `key_for` replaces that lookup in tests."""
    client = None if key_for is not None else PyJWKClient(settings.certs_url, cache_keys=True)

    def verify(token: str) -> dict:
        if key_for is not None:
            key = key_for(token)
        else:
            try:
                key = client.get_signing_key_from_jwt(token).key
            except PyJWKClientConnectionError as exc:
                raise TeamKeysUnavailable(f"the team's keys at {settings.certs_url} could not be fetched: {exc}") from exc
        return jwt.decode(token, key, algorithms=ALGORITHMS, audience=settings.audience, issuer=settings.issuer,
                          options={"require": ["exp", "iat", "aud", "iss"]})

    return verify


def signed_in_email(claims: dict) -> str | None:
    """The email Access verified with the identity provider, as the token states it; None for a service token, which has none."""
    email = claims.get("email")
    return email.strip() if isinstance(email, str) and email.strip() else None


def is_batch_person(email: str | None) -> bool:
    """Whether an address is a made-up person's of a set of problems solved at once (ADR-0241)."""
    return email is not None and email.endswith(BATCH_DOMAIN)


def _refused(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


class AccessMiddleware:
    """Refuses, with 401, any request that lacks a valid Access token while Access is on, and sets `request.state.user_email`
    for the handlers. `app.state.access_verifier` is the check, set by the lifespan from the settings; None means Access is off."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        state = scope.setdefault("state", {})
        state.setdefault("user_email", None)
        verify = getattr(scope["app"].state, "access_verifier", None)
        if verify is None or scope["path"] in EXEMPT_PATHS or scope["method"] == "OPTIONS":
            await self.app(scope, receive, send)
            return
        if getattr(scope["app"].state, "connector_uploads", False) and connector_route(scope["method"], scope["path"]):
            await self.app(scope, receive, send)  # no email from Access: the handler names the owner from the token or the code
            return
        wanted = HEADER.lower().encode("latin-1")
        token = next((value.decode("latin-1").strip() for name, value in scope["headers"] if name == wanted), "")
        if not token:
            await _refused(401, f"This API is behind Cloudflare Access and the request did not come through it: no {HEADER} header. "
                                "Sign in at the site's address")(scope, receive, send)
            return
        try:
            claims = verify(token)
        except jwt.ExpiredSignatureError:
            await _refused(401, "The Cloudflare Access token has expired; sign in again")(scope, receive, send)
            return
        except jwt.InvalidAudienceError:
            await _refused(401, "The Cloudflare Access token is for another application, not this API")(scope, receive, send)
            return
        except jwt.InvalidIssuerError:
            await _refused(401, "The Cloudflare Access token was issued by another team, not this API's")(scope, receive, send)
            return
        except TeamKeysUnavailable as exc:
            await _refused(503, f"The Cloudflare Access token could not be checked: {exc}")(scope, receive, send)
            return
        except PyJWTError as exc:
            await _refused(401, f"The Cloudflare Access token is not valid: {exc}")(scope, receive, send)
            return
        email = signed_in_email(claims)
        person = next((value.decode("latin-1").strip() for name, value in scope["headers"] if name == BATCH_HEADER.lower().encode("latin-1")), None)
        if is_batch_person(email):
            await _refused(401, "This address is no person's")(scope, receive, send)
            return
        if email is None and person is not None:
            if _BATCH_PERSON.fullmatch(person) is None:
                await _refused(400, f"{BATCH_HEADER} is a run's name and a number, such as run7-03")(scope, receive, send)
                return
            email = person + BATCH_DOMAIN
        state["user_email"] = email
        await self.app(scope, receive, send)
