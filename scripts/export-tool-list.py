"""Writes lib/tool-list.json, every tool a model may be offered as `api/src/anisotropy_api/tool_list.py` collects them and `GET /v1/tools`
answers them (ADR-0183). The planners read their tools' words from the module, and the MCP server, which runs from a checkout and does
not import the API, reads them from the file. Run from the repository root:

    uv run --project api python scripts/export-tool-list.py            # writes lib/tool-list.json
    uv run --project api python scripts/export-tool-list.py --check    # exits 1 when the file differs from the module

`api/tests/test_tool_list.py` fails when the file and the module differ."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from anisotropy_api.tool_list import render

TARGET = Path(__file__).resolve().parents[1] / "lib" / "tool-list.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=TARGET)
    parser.add_argument("--check", action="store_true", help="compare with the file instead of writing it")
    args = parser.parse_args()
    text = render()
    if args.check:
        current = args.out.read_text(encoding="utf-8").replace("\r\n", "\n") if args.out.is_file() else None
        if current != text:
            sys.exit(f"{args.out} differs from api/src/anisotropy_api/tool_list.py; run scripts/export-tool-list.py")
        print(f"{args.out}: current")
        return
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"written {args.out}")


if __name__ == "__main__":
    main()
