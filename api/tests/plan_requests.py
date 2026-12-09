"""A pytest plugin that writes down every request a planner makes of the model during a test run, so two runs can be compared
request by request (ADR-0185: moving the planners' instructions into agent files changes no request).

    ANISOTROPY_PLAN_REQUESTS=before.jsonl uv run pytest -p plan_requests tests
    ANISOTROPY_PLAN_REQUESTS=after.jsonl uv run pytest -p plan_requests tests
    uv run python ../scripts/compare-plan-requests.py before.jsonl after.jsonl

Every planner asks the model through `planner._asked` (the coupon's and the plate's, the wing's, the repair's, the part's and the
first draft's): one line per call holds the test, the instructions the model is given (the coupon's planner passes none and the
assistant gives its own, `assistant.PLAN_SYSTEM`), the view and the answer's schema, with a digest of the three. Nothing is written
without the variable, and the plugin is loaded only with `-p plan_requests`.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

VARIABLE = "ANISOTROPY_PLAN_REQUESTS"


def _canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


@pytest.fixture(autouse=True)
def _record_plan_requests(request, monkeypatch):
    target = os.environ.get(VARIABLE)
    if not target:
        yield
        return
    from anisotropy_api import assistant, planner

    asked = planner._asked
    test = request.node.nodeid

    def recording(model, view, schema, system):
        given = system if system is not None else assistant.PLAN_SYSTEM
        line = {"test": test, "system": given, "view": view, "schema": schema}
        line["digest"] = hashlib.sha256(_canonical([given, view, schema]).encode("utf-8")).hexdigest()
        with Path(target).open("a", encoding="utf-8") as out:
            out.write(_canonical(line) + "\n")
        return asked(model, view, schema, system)

    monkeypatch.setattr(planner, "_asked", recording)
    yield
