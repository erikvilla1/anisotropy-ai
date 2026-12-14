"""A login that can only add rows to `model_calls`, for the runs on GitHub that keep what they spent (ADR-0120 amendment 3). Nothing
here computes a result.

    # PowerShell, in the repository, with the Neon CLI signed in:
    $env:DATABASE_URL_UNPOOLED = neon connection-string production
    uv run --project api python scripts/create-check-writer.py | Select-Object -Last 1 | Set-Clipboard

It connects with the owner's address (DATABASE_URL_UNPOOLED, else DATABASE_URL, as the migrations do), creates the role `check_writer`
with a new random password, or gives it a new one if it exists (the old one stops working at once), and lets it insert into
`model_calls` and nothing else: it cannot read that table or any other table or view, and cannot change or delete a row. The Assistant
check, the practice runs and the speed probe write their calls with it (`scripts/record-check-spend.py`, source `check`) from GitHub
workflows of a public repository, which is why it may do so little.

It prints the writer's address once, as its last line; the pipe above puts it on the clipboard without showing it. Paste it into the
repository secret CHECK_COST_DATABASE_URL (Settings, Secrets and variables, Actions); never into a chat, a file or a log. Run it again
to replace a lost or leaked password; until the secret holds the new address, the runs warn that their calls were not kept.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

from sqlalchemy import Engine, create_engine, text

from anisotropy_api.settings import database_url_for_migrations

_spec = importlib.util.spec_from_file_location("create_cost_reader", Path(__file__).with_name("create-cost-reader.py"))
_cost_reader = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_cost_reader)  # the login's making, its checks and its address are the cost reader's (ADR-0120 amendment 1)

ROLE = "check_writer"
TABLE = "model_calls"


def grant_writer(engine: Engine, role: str = ROLE) -> str:
    """Create or re-key the writer and let it insert into `model_calls` alone; returns the new password."""
    if not _cost_reader.NAME.match(role):
        raise ValueError(f"the role is lowercase letters, digits and underscores, not {role!r}")
    password = _cost_reader.secrets.token_urlsafe(32)
    with engine.begin() as connection:
        _cost_reader.set_login(connection, role, password, read_only=False)
        database = connection.execute(text("SELECT current_database()")).scalar_one()
        connection.execute(text(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {role}"))
        connection.execute(text(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {role}"))
        connection.execute(text(f'GRANT CONNECT ON DATABASE "{database}" TO {role}'))
        connection.execute(text(f"GRANT USAGE ON SCHEMA public TO {role}"))
        connection.execute(text(f"GRANT INSERT ON {TABLE} TO {role}"))
    return password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python scripts/create-check-writer.py", description=__doc__.splitlines()[0])
    parser.add_argument("--role", default=ROLE, help=f"the writer's name; default {ROLE}")
    args = parser.parse_args(argv)
    try:
        owner = database_url_for_migrations()
    except RuntimeError as exc:
        print(f"refused:\n  {exc}", file=sys.stderr)
        return 2
    engine = create_engine(owner)
    try:
        password = grant_writer(engine, args.role)
    except ValueError as exc:
        print(f"refused:\n  {exc}", file=sys.stderr)
        return 2
    finally:
        engine.dispose()
    print(f"The role {args.role} can now add rows to {TABLE} and nothing else.")
    print("Its address, shown once. Paste it into the repository secret CHECK_COST_DATABASE_URL:\n")
    print(_cost_reader.reader_address(owner, args.role, password))
    return 0


if __name__ == "__main__":
    sys.exit(main())
