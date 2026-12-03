"""Writes tests/fixtures/cad/*.json, the CAD page's tests' answers of the shape routes (ADR-0148, ADR-0149), from two running APIs: 8765
offers the tension coupon only, 8766 every test (ANISOTROPY_ALL_TESTS=on). Run from the repository root:

    python scripts/make-cad-fixtures.py
"""
import json
import urllib.request

OUT = "tests/fixtures/cad"
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # a local API: never through the proxy
H = {"Content-Type": "application/json", "X-Anisotropy-Actor": "studio"}


def post(port, path, body):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(), headers=H, method="POST")
    with OPEN.open(r, timeout=120) as f:
        return json.load(f)


EMPTY = {"supports": [], "loads": [], "regions": []}
LAYUP = {"library": "im7-8552", "ply_1": "0", "ply_2": "90", "symmetric": "yes"}
cases = {
    "coupon": (8765, {"form": {"units": "mm-MPa", "length": "", "width": "", "tab_length": "", **LAYUP}, "plate": EMPTY},
               [[{"action": "scale", "size": "length", "factor": "1.2"}], [{"action": "set", "size": "tab_length", "value": "200"}],
                [{"action": "add", "size": "width", "value": "-30", "unit": "mm"}],
                [{"action": "feature", "feature": "hole", "on": True, "sizes": {"hole_diameter": "6"}, "unit": "mm"}]]),
    "coupon-blank": (8765, {"form": {"units": "mm-MPa"}, "plate": EMPTY},
                     [[{"action": "set", "size": "length", "value": "250"}, {"action": "set", "size": "width", "value": "15"},
                       {"action": "set", "size": "tab_length", "value": "56"}]]),
    "plate": (8765, {"form": {"units": "mm-MPa", "test": "plate", "length": "300", "width": "200", "hole_diameter": "", **LAYUP}, "plate": EMPTY},
              [[{"action": "feature", "feature": "hole", "on": True, "sizes": {"hole_diameter": "20"}}]]),
    "coupon-open-hole": (8765, {"form": {"units": "mm-MPa", "test": "open-hole tension", "standard": "none", "length": "300", "width": "36",
                                         "tab_length": "50", "hole_diameter": "6", **LAYUP}, "plate": EMPTY},
                         [[{"action": "set", "size": "hole_diameter", "value": "8"}], [{"action": "feature", "feature": "hole", "on": False}],
                          [{"action": "set", "size": "hole_diameter", "value": "40"}]]),
    "coupon-tabs": (8766, {"form": {"units": "mm-MPa", "test": "unnotched tension", "length": "250", "width": "15", "tab_length": "56",
                                    "tab_thickness": "1.5", "tab_bevel": "7", **LAYUP}, "plate": EMPTY},
                    [[{"action": "feature", "feature": "tabs", "on": False}], [{"action": "add", "size": "width", "value": "10", "unit": "mm"}],
                     [{"action": "set", "size": "width", "value": "25"}], [{"action": "set", "size": "width", "value": "0"}]]),
}
for name, (port, setup, changes) in cases.items():
    read = post(port, "/v1/workspace/shape", {"content": setup})
    previews = [{"changes": c, "preview": post(port, "/v1/workspace/shape-changes", {"content": setup, "changes": c})} for c in changes]
    with open(f"{OUT}/{name}.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump({"about": f"Answers of the API (ADR-0148) for the CAD page's tests (ADR-0149), every test {'offered' if port == 8766 else 'not offered'}; "
                            "written by scripts/make-cad-fixtures.py from a running API; write them again when the API's answers change",
                   "setup": setup, "read": read, "previews": previews}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(name, read["judged"]["state"], [p["preview"]["ok"] for p in previews], [p["preview"]["judged"]["state"] for p in previews])
