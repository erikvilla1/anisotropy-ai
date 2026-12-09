"""Compare two runs of the API tests request by request (ADR-0185): every request a planner made of the model, written by the pytest
plugin `api/tests/plan_requests.py`, must be the same in both, test by test, in number and in every character of the instructions, the
view and the schema.

    uv run --project api python scripts/compare-plan-requests.py before.jsonl after.jsonl

Prints how many requests each run made and each test whose requests differ, and exits 1 when any differ.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict


def read(path: str) -> dict[str, Counter]:
    by_test: dict[str, Counter] = defaultdict(Counter)
    with open(path, encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            by_test[row["test"]][row["digest"]] += 1
    return by_test


def main(before_path: str, after_path: str) -> int:
    before, after = read(before_path), read(after_path)
    total = (sum(sum(c.values()) for c in before.values()), sum(sum(c.values()) for c in after.values()))
    print(f"requests: {total[0]} before in {len(before)} tests, {total[1]} after in {len(after)} tests")
    differ = sorted(test for test in set(before) | set(after) if before.get(test) != after.get(test))
    for test in differ:
        print(f"  differs: {test} ({sum(before.get(test, Counter()).values())} before, {sum(after.get(test, Counter()).values())} after)")
    print("every request is the same" if not differ else f"{len(differ)} tests' requests differ")
    return 1 if differ else 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
