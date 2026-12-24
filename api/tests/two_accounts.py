"""The API behind its real sign-in check, for tests/browser/conversation.spec.ts with CONVERSATIONS_LIVE=1: each request's `x-test-account`
becomes a token signed with the tests' own key (access_tokens.py), so two browsers are two accounts and nothing else is played.

    cd api && TEST_DATABASE_URL=<a database of its own> uv run python tests/two_accounts.py
"""

import os

import uvicorn

from anisotropy_api import access
from anisotropy_api.main import app
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE, AccessSettings

from access_tokens import AUDIENCE, TEAM, key_for, token

CHECK = access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for)


async def signed_in(scope, receive, send):
    if scope["type"] == "http":
        app.state.access_verifier = CHECK  # what the lifespan sets behind Access, with the tests' key for the team's
        account = dict(scope["headers"]).get(b"x-test-account")
        if account:
            scope = {**scope, "headers": [*scope["headers"], (access.HEADER.lower().encode(), token(email=account.decode()).encode())]}
    await app(scope, receive, send)


if __name__ == "__main__":
    os.environ.update({DATABASE_VARIABLE: os.environ["TEST_DATABASE_URL"], RECORDING_VARIABLE: "on"})
    uvicorn.run(signed_in, host="127.0.0.1", port=8000, log_level="warning")
