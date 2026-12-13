"""The free rewording bank: made-up coupon tests, each said in many ways, put together from the fragments of
`tests/rewordings/coupon-tests.json`, each with the rows a right reading of it sets. No model is called: the bank is read by the
start box's words (`tests/rewordings.test.ts`), the coupon page's own reader, and the coupon planner's checks of a right plan
(`api/tests/test_rewordings.py`), so a wording the fixed rules cannot take is found here, not by whoever types it first.

`python scripts/rewordings.py --write` writes `tests/rewordings/coupon-tests.cases.json`, which the page's tests read; the API's test
holds the written file to a fresh expansion. Nothing is random: each fragment of case n is chosen by a hash of the test, n and the
slot, so the cases are the same on every machine."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
GRAMMAR = ROOT / "tests" / "rewordings" / "coupon-tests.json"
CASES = ROOT / "tests" / "rewordings" / "coupon-tests.cases.json"
PER_TEST = {"three-point bending": 240, "unnotched tension": 120, "open-hole tension": 120}
_SLOT = re.compile(r"\{([A-Za-z_]+)\}")


def grammar() -> dict[str, Any]:
    return json.loads(GRAMMAR.read_text(encoding="utf-8"))


def _choice(count: int, seed: str) -> int:
    """Which of `count` fragments is used, chosen by a hash of where it is used: the same on every machine, and spread over the list."""
    return int(hashlib.sha256(seed.encode()).hexdigest(), 16) % count


def _fill(text: str, values: dict[str, str]) -> str:
    return _SLOT.sub(lambda m: values[m.group(1)], text)


_ARTICLE = re.compile(r"\b([Aa])n? (?=(\S+))")


def _an(word: str) -> bool:
    """Whether a word is said with a vowel first: "an open-hole", "an unnotched", "an 80 mm", "an E-glass", "an S-glass"; but "a
    unidirectional", "a one"."""
    w = word.lstrip("[(")
    if re.match(r"(?:uni|one|use)", w, re.I):
        return False
    return bool(re.match(r"[aeiouAEIOU]|8|1[18](?![\d])|[FHLMNRSX](?=[\d-]|[A-Z])", w))


def _articles(sentence: str) -> str:
    return _ARTICLE.sub(lambda m: (m.group(1) + ("n" if _an(m.group(2)) else "") + " "), sentence)


def _number_unit(written: str) -> tuple[str, str]:
    number, unit = written.split(" ", 1)
    return number, unit


def cases() -> list[dict[str, Any]]:
    """Every case: its id, the test, the sentence, and the rows a right plan of it sets, each with the words of the sentence that
    write it (`quote`). The test's row is quoted from the test's name where the sentence names it, else from the supports or the
    hole that make it that test, else none (a tension test on a coupon that is one already)."""
    g = grammar()
    out: list[dict[str, Any]] = []
    for test, spec in g["tests"].items():
        for n in range(PER_TEST[test]):
            made_of: dict[str, int] = {}  # which fragment of each list the case is made of, by its place in the list

            def pick(items: list[Any], slot: str, made_of: dict[str, int] = made_of, where: str = f"{test}|{n}") -> Any:
                made_of[slot] = _choice(len(items), f"{where}|{slot}")
                return items[made_of[slot]]

            named = n % 2 == 0
            template = pick(spec["named" if named else "described"], "template")
            values = {key: pick(options, key) for key, options in {**g["values"], **spec.get("values", {})}.items()}
            layup = pick(g["layups"], "layup")
            words = {"name": pick(spec["names"], "name"), "material": pick(g["materials"], "material"), "noun": pick(g["nouns"], "noun"),
                     "layup": layup["text"]}
            words["layup_phrase"] = _fill(pick(g["layup_phrases"], "layup_phrase"), words)
            ply = _articles(_fill(pick(g["ply_phrases"], "ply")["text"], values))
            words["ply"] = ply
            rows: list[dict[str, Any]] = []
            parts: dict[str, str] = {}
            for slot, options in spec["parts"].items():
                part = pick(options, slot)
                parts[slot] = _articles(_fill(part["text"], values))
                for key in part["rows"]:
                    if key == "control":
                        rows.append({"key": "control", "value": "force", "unit": None, "quote": parts[slot]})
                        continue
                    source = {"value": "pull" if "{pull}" in part["text"] else "force", "hole_diameter": "hole"}.get(key, key)
                    number, unit = _number_unit(values[source])
                    rows.append({"key": key, "value": number, "unit": unit, "quote": parts[slot]})
            ask = pick(spec["asks"], "ask")
            words.update(parts, ask=ask["text"])
            sentence = _fill(template, {**words, **{k[:1].upper() + k[1:]: v[:1].upper() + v[1:] for k, v in words.items()}})
            sentence = _articles(sentence[:1].upper() + sentence[1:])
            t_number, t_unit = _number_unit(values["t"])
            rows.append({"key": "ply_thickness", "value": t_number, "unit": t_unit, "quote": ply})
            test_quote = words["name"] if named else parts.get("supports") or parts.get("holes")
            out.append({"id": f"{spec_id(test)}-{n + 1:03d}", "test": test, "named": named, "sentence": sentence,
                        "test_quote": test_quote, "rows": rows, "layup": {"value": layup["text"], "plies": layup["plies"]},
                        "question": ask["question"], "ask": ask["text"], "made_of": made_of})
    return out


def spec_id(test: str) -> str:
    return {"three-point bending": "bend", "unnotched tension": "pull", "open-hole tension": "hole"}[test]


def written() -> str:
    """The cases file the page's tests read: each case's id, test, sentence and stated rows, one case a line, so a change to the grammar
    reads as the cases it changes. The quotes and the fragments a case is made of stay with `cases()`, which the API's test reads."""
    slim = ({"id": case["id"], "test": case["test"], "sentence": case["sentence"],
             "rows": [{"key": r["key"], "value": r["value"], "unit": r["unit"]} for r in case["rows"]]} for case in cases())
    lines = ",\n".join(json.dumps(case, ensure_ascii=False, separators=(",", ":")) for case in slim)
    about = json.dumps("Written by scripts/rewordings.py --write from tests/rewordings/coupon-tests.json; do not edit.")
    return f'{{"about":{about},\n"cases":[\n{lines}\n]}}\n'


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        CASES.write_text(written(), encoding="utf-8")
        print(f"wrote {len(cases())} cases to {CASES.relative_to(ROOT)}")
    else:
        for case in cases()[: int(sys.argv[1]) if sys.argv[1:] else 10]:
            print(case["id"], case["sentence"])
