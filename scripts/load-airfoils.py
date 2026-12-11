"""Loads the private airfoil store (ADR-0218 amendment 1): every `anisotropy.airfoil.v1` file of a folder, read and proved as the public
shelf's files are, into the `airfoils` table of the database DATABASE_URL_UNPOOLED (or DATABASE_URL) names. All or nothing: one entry that
does not prove, an id the public shelf already holds, two entries answering to one name, or an empty folder, and nothing is written.

The folder is the private repository's `library/airfoils/` (anisotropy-internal), whose own workflow runs this with the hosted database's
address; its coordinates are never copied into this public repository. Run from this repository's root:

    uv run --project api python scripts/load-airfoils.py --from ../anisotropy-internal/library/airfoils            # loads
    uv run --project api python scripts/load-airfoils.py --from ../anisotropy-internal/library/airfoils --check    # proves, writes nothing

It prints counts and ids only, never an entry's points."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from anisotropy_api import airfoil_library
from anisotropy_api.airfoil_library import AirfoilRefused


def read_folder(folder: Path) -> list[dict]:
    """Every entry of the folder, by its file's name; a file named for another id is refused here."""
    found = []
    for path in sorted(folder.glob("*.json")):
        entry = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(entry, dict) or entry.get("id") != path.stem:
            raise AirfoilRefused(f"{path.name} does not hold the airfoil it is named for")
        found.append(entry)
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from", dest="folder", type=Path, required=True, help="the private repository's library/airfoils folder")
    parser.add_argument("--check", action="store_true", help="read and prove every entry, write nothing")
    args = parser.parse_args()
    if not args.folder.is_dir():
        sys.exit(f"{args.folder} is not a folder")
    try:
        found = read_folder(args.folder)
        if args.check:
            entries = airfoil_library.checked(found, beside=airfoil_library.shelf())
            print(f"{len(entries)} airfoil(s) read and proved; nothing written")
            return
        from sqlalchemy import create_engine
        from sqlalchemy.pool import NullPool

        from anisotropy_api.settings import database_url_for_migrations

        engine = create_engine(database_url_for_migrations(), poolclass=NullPool)
        counts = airfoil_library.load(engine, found, dt.datetime.now(dt.timezone.utc))
    except AirfoilRefused as exc:
        sys.exit(f"nothing loaded: {exc}")
    print(", ".join(f"{n} {what}" for what, n in counts.items()))


if __name__ == "__main__":
    main()
