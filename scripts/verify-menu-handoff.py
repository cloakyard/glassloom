#!/usr/bin/env python3
"""Recheck the experimental substitution of a visible draw for a private probe."""
import argparse
import json
from pathlib import Path
import runpy


TIMING = runpy.run_path(str(Path(__file__).with_name("verify-menu-timing.py")))
VARIANTS = ("probe", "adaptive")
REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/menu/late"


def grade(windows):
    pairs = []
    for theme in ("light", "dark"):
        pairs.extend(TIMING["compare"](REFERENCE/theme, theme, windows[theme], VARIANTS))
    used = [pair for pair in pairs if pair["adaptive"]["handed_off"]]
    assert used, "no foreground handoff"
    return dict(all_pairs=TIMING["summarize"](pairs, VARIANTS),
                handoffs=TIMING["summarize"](used, VARIANTS))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    path = args.directory/"results.json"
    if args.check_recorded:
        saved = json.loads(path.read_text())
        summary = grade(saved["windows"])
        assert summary == saved["summary"]
        assert summary["handoffs"]["pairs"] < summary["all_pairs"]["pairs"], "missing unchanged schedules"
    else:
        windows = {theme: TIMING["collect"](args.directory/theme, VARIANTS) for theme in ("light", "dark")}
        summary = grade(windows)
        path.write_text(json.dumps(dict(summary=summary, windows=windows), indent=2)+"\n")
    print("Experimental menu handoff", summary)
