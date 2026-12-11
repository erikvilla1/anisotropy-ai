"""A closed case, for tests that put a customer's design straight into the table: a customer's design is read only while the job of
its project is closed (ADR-0222), so such a test closes the job the same way, as a row."""

import datetime as dt
import uuid

from anisotropy_api.records import CaseRow

CLOSER = "founder@example.com"


def closed_case(project_id: uuid.UUID, *, actor: str = "studio", user_email: str | None = None, at: dt.datetime | None = None, **more) -> CaseRow:
    at = at or dt.datetime(2026, 12, 11, 3, 0, tzinfo=dt.timezone.utc)
    fields = {"status": "closed", "closed_by": CLOSER, "closed_at": at, "job_id": str(uuid.uuid4()), "model_sha256": "0" * 64,
              "solver": {}, "agents": {}, "history": [], "created_at": at, "updated_at": at, **more}
    return CaseRow(project_id=project_id, actor=actor, user_email=user_email, **fields)
