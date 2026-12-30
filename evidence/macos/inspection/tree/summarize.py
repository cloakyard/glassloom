"""Verify the full native tree suite and summarize each scene."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import runpy

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("report", type=Path)
parser.add_argument("--edges", action="store_true", help="compare edge checks against ordinary point queries")
args = parser.parse_args()

inspector = runpy.run_path(str(Path(__file__).resolve().parents[4] / "scripts/inspect-macos.py"))
report = inspector["read_receipt"](args.report)
cases = report["results"]
expected = Counter((scene, name) for scene, meta in inspector["CATALOG"].items()
                   for name in meta["scenarios"])
if (report["status"] != "passed" or report["phase"] != "suite"
        or Counter((c["scene"], c["scenario"]) for c in cases) != expected
        or report["passed"] != len(cases)):
    raise ValueError("expected the full passing catalog")
scenes = defaultdict(Counter)
for case in cases:
    settings = case["settings"]
    if (case["status"] != "passed" or case["failures"] or case["artifacts"]
            or settings["capture"] not in ("never", "failure") or not settings["componentTree"]):
        raise ValueError("expected a passing --tree suite with --capture never or failure")
    counts = scenes[case["scene"]]
    counts.update(cases=1, checks=case["checked"])
    for frame in inspector["checked_case"](report, case):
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
        if not args.edges:
            continue
        viewport = inspector["frame_viewport"](case["scene"], settings, frame, case["scenario"])
        for index in range(len(boxes)):
            target = argparse.Namespace(hitbox=index, edges=True)
            check = inspector["verify_frame"](frame, viewport, target, None)
            for hit in check["hits"]:
                counts[hit.get("reason", "reachable")] += 1
                if hit.get("reason") in ("outside-viewport", "empty-bounds"):
                    continue
                stacks = inspector["hit_stacks"](tree, hit["positionPt"])
                for channel, result in (("mouseHitboxes", "reachable"), ("scrollHitboxes", "scrollReachable")):
                    if stacks[channel] != hit[channel] or (index in stacks[channel]) != hit[result]:
                        raise ValueError((case["scene"], case["scenario"], frame["stage"], index, hit))
                counts.update(comparedPoints=1)
totals = Counter()
for counts in scenes.values():
    totals.update(counts)
if totals["checks"] != report["checked"]:
    raise ValueError("incorrect check count")
if not scenes["native/scroll"]["separateHitStacks"]:
    raise ValueError("no native scroll probe distinguished mouse and wheel routing")
print(json.dumps(dict(build=report["build"], input=report["input"], totals=totals,
                      scenes=scenes), sort_keys=True, indent=2))
