"""Every try of `direct_trials` on every problem of `direct_problems`, counted and saved (ADR-0248): python tests/run_direct_trials.py out.json"""

import json
import sys
from collections import Counter
from dataclasses import asdict

from direct_problems import PROBLEMS
from direct_trials import trials

if __name__ == "__main__":
    done = [asdict(one) for problem in PROBLEMS for one in trials(problem)]
    with open(sys.argv[1], "w") as out:
        json.dump(done, out, indent=1)
    count = Counter((one["how"].split(":")[0], one["says"], "WRONG" if one["wrong"] else "not checked" if one["unchecked"] else "right") for one in done)
    print(len(done), "tries")
    for (how, says, held), n in sorted(count.items()):
        print(f"{n:4} | {how} | {says} | {held}")
