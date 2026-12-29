"""Verify the full native tree suite and summarize each scene."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import runpy
import sys

inspector = runpy.run_path(str(Path(__file__).resolve().parents[4] / "scripts/inspect-macos.py"))
report = json.loads(Path(sys.argv[1]).read_text())
cases = report["results"]
expected = Counter((scene, name) for scene, meta in inspector["CATALOG"].items()
                   for name in meta["scenarios"])
if (report["status"] != "passed" or report["phase"] != "suite"
        or Counter((c["scene"], c["scenario"]) for c in cases) != expected
        or report["passed"] != len(cases)):
    raise ValueError("expected the full passing catalog")
scenes = defaultdict(Counter)
for case in cases:
    if (case["status"] != "passed" or case["failures"] or case["artifacts"]
            or case["settings"]["capture"] != "never" or not case["settings"]["componentTree"]):
        raise ValueError("expected a passing --tree --capture never replay")
    inspector["validate_report"](dict(case, images=[]), "never")
    counts = scenes[case["scene"]]
    counts.update(cases=1, checks=case["checked"])
    for frame in case["observations"]["checkpoints"]:
        tree = frame["componentTree"]
        nodes, boxes = tree["nodes"], tree["hitboxes"]
        if sum(n["parent"] is None for n in nodes) != 1:
            raise ValueError("expected one root")
        counts.update(checkpoints=1, nodes=len(nodes), hitboxes=len(boxes),
                      focused=sum(n["focused"] for n in nodes),
                      reused=sum(n["reused"] for n in nodes),
                      unowned=sum(b["node"] is None for b in boxes))
        counts.update(b["behavior"] for b in boxes)
        probe = tree["probe"]
        if probe["mouseHitboxes"] != probe["scrollHitboxes"]:
            counts.update(separateHitStacks=1)
totals = Counter()
for counts in scenes.values():
    totals.update(counts)
if totals["checks"] != report["checked"]:
    raise ValueError("incorrect check count")
if not scenes["native/scroll"]["separateHitStacks"]:
    raise ValueError("no native scroll probe distinguished mouse and wheel routing")
print(json.dumps(dict(build=report["build"], input=report["input"], totals=totals,
                      scenes=scenes), sort_keys=True, indent=2))
