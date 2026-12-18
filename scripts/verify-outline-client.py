"""Check replies received by a different process through the macOS AX server."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/outlines/client"


def grade(folder, control):
    table = control == "table"
    frames = json.loads((folder / f"{control}.json").read_text())
    first, last = ("Albums", "Wind") if table else ("Inbox", "Projects")
    original = [] if table else [first]
    steps = ["initial"] + ([] if table else ["expand"]) + ["outside", "scroll", "last", "first", "focus"]
    assert [r["state"] for r in frames] == steps, (control, "missing checkpoints")
    for frame in frames:
        step = frame["state"]
        context = control, step
        assert frame["status"] == frame["countStatus"] == 0, (context, "AX error", frame)
        assert frame["count"] == (13 if table else 4 if step == "initial" else 6), context
        visible = frame["visible"]
        assert visible and all(visible) and len(set(visible)) == len(visible), (context, "visible rows")
        bottom = step in ("scroll", "last", "focus")
        if step != "initial":
            assert (last in visible) == bottom and (first in visible) != bottom, (context, "viewport")
            target = "Local" if step == "expand" else first if step == "first" else last
            assert frame["label"] == target, (context, "expired reference")
            assert frame["retained"] == (step != "outside"), (context, "replaced row")
            assert {"AXScrollToVisible", "AXPress"} <= set(frame["actions"]), (context, "row actions")
        selected = [last] if step in ("last", "focus") else [first] if step == "first" else original
        assert frame["selected"] == selected, (context, "selection", frame["selected"])
        focused = [] if step in ("initial", "scroll") else selected
        assert frame["focused"] == focused, (context, "visible focus", frame["focused"])
    return dict(checkpoints=len(frames), actions=len(frames)-2, initial=first, offscreen=last)


def verify(folder):
    assert "externalAX true" in (folder / "access.txt").read_text().splitlines()
    return {name: grade(folder, name) for name in ("table", "sidebar")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = verify(args.root)
    path = args.root / "results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2) + "\n")
    print(report)
