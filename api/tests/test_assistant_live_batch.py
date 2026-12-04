"""The real-model check's sending of requests (`scripts/assistant_live_common.py`, ADR-0121): a request of a batch the API did not answer
is not kept, and the log says why, as the API said it. Nothing here calls a model; a client stands in for the SDK's batches."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from assistant_live_common import Spend, Store, resolve  # noqa: E402


def test_a_batch_the_api_refused_says_why_once_per_reason_and_keeps_nothing(tmp_path):
    """On 2026-12-04 every request of a batch came back errored and the log said only that, twenty times; the API's reason (a schema
    over the structured-outputs limits) had to be found by hand. The log now gives the reason, once for each reason."""
    refused = NS(type="errored", error=NS(type="error", error=NS(type="invalid_request_error", message="Schema is too complex for compilation.")))
    results = [NS(custom_id=key, result=refused) for key in ("a", "b")] + [NS(custom_id="c", result=NS(type="expired"))]
    batches = NS(create=lambda requests: NS(id="msgbatch_test"), retrieve=lambda ident: NS(processing_status="ended"),
                 results=lambda ident: iter(results), cancel=lambda ident: None)
    client = NS(messages=NS(batches=batches))
    store, said = Store(tmp_path), []
    wanted = {key: {"model": "claude-haiku-5-5", "max_tokens": 10, "messages": [{"role": "user", "content": key}]} for key in "abc"}
    resolve(client, wanted, store, Spend(1.0), batch=True, log=said.append, poll=0)
    assert said[1:] == ["2 requests of the batch came back errored (invalid_request_error: Schema is too complex for compilation.); asked again next run.",
                        "A request of the batch came back expired; asked again next run."]
    assert all(store.get(key) is None for key in "abc")
