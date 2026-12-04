"""Fetch the embedding model of the reference search (ADR-0178) by its pinned revision, and keep each file only when its checksum is the
pinned one (api/embedding-model.json). Standard library only, so any Python runs it: the image's build (Dockerfile), CI's api job and a
laptop. The API never downloads: it reads what this wrote, from ANISOTROPY_EMBEDDING_DIR (default ~/.cache/anisotropy/embedding), in a
folder per model and revision.

    python3 scripts/fetch-embedding-model.py           # fetch what is missing or differs; a file already right is kept
    python3 scripts/fetch-embedding-model.py --check   # fetch nothing: exit 1 unless every file is there and right
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PINS = REPO / "api" / "embedding-model.json"
DEFAULT_FOLDER = Path.home() / ".cache" / "anisotropy" / "embedding"  # as api/src/anisotropy_api/meaning.py reads it
SOURCE = "https://huggingface.co/{repository}/resolve/{revision}/{name}"


def folder(pinned: dict) -> Path:
    root = Path(os.environ.get("ANISOTROPY_EMBEDDING_DIR") or DEFAULT_FOLDER)
    return root / f"{pinned['repository'].replace('/', '--')}@{pinned['revision']}"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(url: str, path: Path, digest: str) -> None:
    """Download to a file beside `path`, and put it in place only when its checksum is the pinned one."""
    part = path.with_name(path.name + ".part")
    found = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as response, part.open("wb") as file:
        for block in iter(lambda: response.read(1 << 20), b""):
            found.update(block)
            file.write(block)
    if found.hexdigest() != digest:
        part.unlink()
        raise SystemExit(f"{url}: its checksum is {found.hexdigest()}, not the pinned {digest}; nothing was kept")
    part.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fetch nothing; exit 1 unless every pinned file is there with its checksum")
    args = parser.parse_args()
    pinned = json.loads(PINS.read_text(encoding="utf-8"))
    where = folder(pinned)
    wrong = [name for name, digest in pinned["files"].items() if not (where / name).is_file() or sha256(where / name) != digest]
    if args.check or not wrong:
        print(f"{pinned['repository']}@{pinned['revision'][:12]} in {where}: " + (f"missing or different: {', '.join(wrong)}" if wrong else "every file as pinned"))
        return 1 if wrong else 0
    where.mkdir(parents=True, exist_ok=True)
    for name in wrong:
        fetch(SOURCE.format(name=name, **pinned), where / name, pinned["files"][name])
        print(f"fetched {name} ({(where / name).stat().st_size} bytes) into {where}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
