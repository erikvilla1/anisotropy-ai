"""The setup check, the list of coupons and a coupon's rows answered by warm studio tools (ADR-0056 amendment 20). A stand-in for
fea/tools/studio_tool.py says which of its processes answered; fea/tests/test_studio_tool.py holds the tool's own answers to its commands'."""

import json
import sys

import pytest

from anisotropy_api.coupon_jobs import CheckTimedOut, CouponJobs, JobRefused, UnknownCoupon
from anisotropy_api.live import LiveSolver

STAND_IN = r'''
import json, os, pathlib, sys, time
args = [a for a in sys.argv[1:] if a != "--every-test"]
root = os.environ.get("ANISOTROPY_COUPONS_ROOT")

def write(folder, name, data):
    folder = pathlib.Path(folder); folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(data), encoding="utf-8")

def answer(request, how):
    notes = json.loads(pathlib.Path(request["values"]).read_text(encoding="utf-8")).get("notes", "") if "values" in request else ""
    if notes == "DIES" and how == "warm":
        os._exit(3)
    if notes == "SLOW":
        time.sleep(5)
    if request.get("coupons"):
        write(request["out"], "coupons.json", [{"name": how, "root": request["root"], "pid": os.getpid()}])
    elif request.get("reopen") == "NONE":
        write(request["out"], "refused.json", {"refused": "NONE: no coupon of that name under here"})
    elif "reopen" in request:
        write(request["out"], "values.json", {"name": request["reopen"], "how": how, "every": request["every"], "root": request["root"]})
    else:
        write(request["out"], "checklist.json", {"state": "ready", "how": how, "root": request.get("root"), "every": request.get("every")})
        if notes != "NO MODEL":
            write(request["out"], "preview.json", {"mesh": how})

if args[0] == "serve":
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        request = json.loads(line)
        try:
            answer(request, "warm")
            print(json.dumps({"state": "ready"}), flush=True)
        except Exception as exc:
            print(json.dumps({"error": str(exc)}), flush=True)
elif args[0] == "check":
    answer({"values": args[1], "out": args[3], "root": root}, "cold")
elif args[0] == "coupons":
    print(json.dumps([{"name": "cold"}]))
elif args[0] == "values":
    sys.exit(f"studio_tool: {args[1]}: no coupon of that name under here") if args[1] == "NONE" else print(json.dumps({"how": "cold"}))
'''


@pytest.fixture
def desk(tmp_path):
    """The jobs with a desk of one warm tool, and the same jobs without one."""
    tool = tmp_path / "studio_stand_in.py"
    tool.write_text(STAND_IN, encoding="utf-8")
    command = [sys.executable, str(tool)]
    warm = LiveSolver(command, tmp_path / "desk", 1, timeout_s=2.0, wait_s=10.0)
    yield tuple(CouponJobs(None, lambda *args, **kwargs: None, studio=command, local_root=tmp_path / "coupons", desk=one) for one in (warm, None))
    warm.close()


def values(**changes) -> bytes:
    return json.dumps({"form_version": "0.9", **changes}).encode("utf-8")


def test_a_check_the_list_and_a_coupons_rows_come_from_the_warm_tool_with_the_askers_folder(desk, tmp_path):
    jobs, _ = desk
    mine, theirs = (str(jobs.root_of(email).resolve()) for email in ("a@example.com", "b@example.com"))
    assert mine != theirs
    found = jobs.check(values(), every=True, user_email="a@example.com")
    assert found == {"checklist": {"state": "ready", "how": "warm", "root": mine, "every": True}, "preview": {"mesh": "warm"}}
    assert jobs.check(values(notes="NO MODEL"), user_email="b@example.com") == {
        "checklist": {"state": "ready", "how": "warm", "root": theirs, "every": False}, "preview": None}
    [first], [second] = jobs.list_coupons(user_email="a@example.com"), jobs.list_coupons(user_email="b@example.com")
    assert (first["root"], second["root"]) == (mine, theirs) and first["pid"] == second["pid"], "one warm tool answers both"
    assert jobs.coupon_values("X-1", user_email="a@example.com") == {"name": "X-1", "how": "warm", "every": False, "root": mine}
    assert not list((tmp_path / "desk").iterdir()), "nothing asked is left on the disk"


def test_a_coupon_that_is_not_there_is_refused_in_the_same_words_warm_or_not(desk):
    said = []
    for jobs in desk:
        with pytest.raises(UnknownCoupon) as refused:
            jobs.coupon_values("NONE")
        said.append(refused.value.args[0].removeprefix("studio_tool: "))
    assert said[0] == said[1]


def test_a_warm_tool_that_falls_over_leaves_the_question_to_one_started_for_it(desk, capsys):
    jobs, without = desk
    assert jobs.check(values(notes="DIES"))["checklist"]["how"] == "cold"
    assert "a warm studio tool did not answer, one is started" in capsys.readouterr().out
    assert jobs.check(values())["checklist"]["how"] == "warm", "a new warm tool took its place"
    assert without.check(values())["checklist"]["how"] == "cold"


def test_a_check_that_outlasts_its_time_is_not_asked_a_second_time(desk):
    jobs, _ = desk
    jobs.list_coupons()  # the tool is warm
    with pytest.raises(CheckTimedOut, match="did not answer in 2 s"):
        jobs.check(values(notes="SLOW"))


def test_without_uv_the_refusal_says_so(tmp_path):
    jobs = CouponJobs(None, lambda *args, **kwargs: None, studio=None, local_root=tmp_path / "coupons", desk=LiveSolver(None, tmp_path / "desk", 1))
    with pytest.raises(JobRefused, match="uv is not on PATH"):
        jobs.check(values())
