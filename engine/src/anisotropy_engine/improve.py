"""What makes a joint stronger, by trying it (ADR-0236 amendment 1, ADR-0238 amendment 4): every input of a joint moved by the same factor,
one at a time, each a whole joint worked anew, and the inputs set in the order of how much they change the answer.

`ranked` knows nothing of a joint: it is given the changes to try and how one is worked. A change that a joint cannot take is kept with its
reason. Nothing here chooses a design: it says which inputs matter, by how much, and in which direction.
"""

from __future__ import annotations

from typing import Callable

TIMES = 1.5  # each input is tried at half as much again and at one and a half times less
STRONG = 0.10  # an input that moves the answer by a tenth or more makes a strong difference
LITTLE = 0.03  # and one that moves it by less than this makes next to none


def short(value: float) -> float:
    """A value as it is looked at, to three figures."""
    return float(f"{value:.3g}")


def tried(value: float) -> list[float]:
    """The two values an input is tried at, the smaller first."""
    return [short(value / TIMES), short(value * TIMES)]


def ranked(present: float, inputs: list[dict], work: Callable[[dict, object], dict], higher: bool) -> list[dict]:
    """Each input with its `values` tried: `options`, a value with `work`'s answer (`result`, or `refused` with the reason) and its `ratio` to
    the joint's own answer, or `no_load` with why its answer can't be set beside the joint's; `best`, the option that helps the most and misses no design rule (`rules_missed`), or None where none does; `moves`, the largest change either way as a
    share; and `matters`, "strong", "some" or "little", or None where no value tried has an answer. The inputs that help the most come first. `higher`: a larger answer is the better one."""
    rows = []
    for entry in inputs:
        options = []
        for value in entry["values"]:
            try:
                found = work(entry, value)
            except (ValueError, ArithmeticError) as refused:
                options.append({"value": value, "refused": str(refused) or "it gives no joint that can be worked"})
                continue
            options.append({"value": value, **found} if "no_load" in found else {"value": value, **found, "ratio": found["result"] / present})
        worked = [option for option in options if "ratio" in option]
        if not worked:
            if any("no_load" in option for option in options):
                rows.append({**{key: value for key, value in entry.items() if key != "values"}, "options": options, "best": None, "moves": 0.0, "gain": 0.0, "matters": None})
            continue
        gain = lambda option: option["ratio"] - 1 if higher else 1 - option["ratio"]  # noqa: E731
        best = max((option for option in worked if not option.get("rules_missed")), key=gain, default=None)
        helped = max(gain(best), 0.0) if best else 0.0
        moves = max(abs(option["ratio"] - 1) for option in worked)
        rows.append({**{key: value for key, value in entry.items() if key != "values"}, "options": options, "best": best if helped > 1e-6 else None, "moves": moves,
                     "gain": helped, "matters": "strong" if moves >= STRONG else "little" if moves < LITTLE else "some"})
    return sorted(rows, key=lambda row: (-row["gain"], -row["moves"]))
