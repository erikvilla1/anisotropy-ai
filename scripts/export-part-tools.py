"""Writes lib/part-tool-list.json, the part agent's tools as `api/src/anisotropy_api/part_tools.py` defines them and `GET /v1/part-tools`
answers them (ADR-0177). The MCP server registers one tool per entry of the file, with its name, words and input, so the API and the
MCP server offer one list. Run from the repository root:

    uv run --project api python scripts/export-part-tools.py            # writes lib/part-tool-list.json
    uv run --project api python scripts/export-part-tools.py --check    # exits 1 when the file differs from the module

`api/tests/test_part_tools.py` fails when the file and the module differ, as `fea/tests/test_studio_tool.py` does for the coupon form's
definition (`fea/tools/export_form_definition.py`)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from anisotropy_api.part_tools import render

TARGET = Path(__file__).resolve().parents[1] / "lib" / "part-tool-list.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=TARGET)
    parser.add_argument("--check", action="store_true", help="compare with the file instead of writing it")
    args = parser.parse_args()
    text = render()
    if args.check:
        current = args.out.read_text(encoding="utf-8").replace("\r\n", "\n") if args.out.is_file() else None
        if current != text:
            sys.exit(f"{args.out} differs from api/src/anisotropy_api/part_tools.py; run scripts/export-part-tools.py")
        print(f"{args.out}: current")
        return
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"written {args.out}")


if __name__ == "__main__":
    main()
