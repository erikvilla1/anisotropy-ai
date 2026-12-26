"""The missed list (ADR-0242): the topics our library had nothing useful for, how often each was asked, and nothing else.

    uv run --project api python scripts/missed-topics.py               # from our own test questions
    uv run --project api python scripts/missed-topics.py --write       # and keeps the list in library/missed-topics.json
    uv run --project api python scripts/missed-topics.py --live        # from the live site's answers, by topic, over the last 30 days

Our own questions are those the tests score (`api/tests/fixtures/`), each with the section it should find. One is missed when the site's
chat would not be shown that section (`theory.find_for_chat`). The live list counts the topics the API keeps with an answer that found
nothing (`missed.topic_of`); it reads the topic alone, never the question beside it, and needs the database's address in
DATABASE_URL. No AI is called. The librarian (`docs/agents/subagents/librarian.md`) works the list from the top.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "api" / "tests" / "fixtures"
KEPT = ROOT / "library" / "missed-topics.json"
VARIABLE = "DATABASE_URL"
SHOWN = 3  # the pages a chat's question brings (`result_answers.SECTIONS_SHOWN`), before the shelf's
LIVE = """SELECT response->>'missed' AS topic, count(*) AS asked FROM runs
          WHERE endpoint IN ('/v1/workspace/questions', '/v1/workspace/theory-sections') AND response->>'missed' IS NOT NULL
            AND actor <> 'test' AND created_at > now() - interval '30 days' GROUP BY 1"""


def ours() -> tuple[Counter[str], int]:
    """The topics of our own questions whose section a chat would not be shown, and how many questions were asked."""
    from anisotropy_api.missed import topic_of
    from anisotropy_api.theory import find_for_chat

    asked = [entry for name in ("*-reference-questions.json", "worked-repair-questions.json") for path in sorted(FIXTURES.glob(name))
             for entry in json.loads(path.read_text(encoding="utf-8"))]
    missed = [entry["question"] for entry in asked if entry["section"] not in {s.id for s, _ in find_for_chat(entry["question"], limit=SHOWN)}]
    return Counter(topic_of(question) for question in missed), len(asked)


def live(address: str) -> Counter[str]:
    """The topics the live site's answers were kept with, counted; a topic not on our list is never shown."""
    from sqlalchemy import text

    from anisotropy_api.missed import OTHER, TOPICS
    from anisotropy_api.records import connect
    from anisotropy_api.settings import sqlalchemy_url

    with connect(sqlalchemy_url(address, VARIABLE)).connect() as connection:
        rows = connection.execute(text(LIVE)).all()
    return Counter({topic: asked for topic, asked in rows if topic in TOPICS or topic == OTHER})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The topics our library had nothing useful for, by topic alone.")
    parser.add_argument("--write", action="store_true", help="keep our own questions' list in library/missed-topics.json")
    parser.add_argument("--live", action="store_true", help="read the live site's topics instead")
    args = parser.parse_args(argv)
    if args.live:
        address = os.environ.get(VARIABLE)
        if not address:
            print(f"--live needs the database's address in {VARIABLE}.", file=sys.stderr)
            return 2
        topics, of = live(address), None
    else:
        topics, of = ours()
    ranked = sorted(topics.items(), key=lambda pair: (-pair[1], pair[0]))
    for topic, count in ranked:
        print(f"{count:4}  {topic}")
    print(f"{sum(topics.values())} missed" + (f" of {of} of our own questions." if of is not None else " in the last 30 days."))
    if args.write and not args.live:
        KEPT.write_text(json.dumps({"from": "our own test questions", "asked": of, "missed": [{"topic": t, "questions": n} for t, n in ranked]},
                                   ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
