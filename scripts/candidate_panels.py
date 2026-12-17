"""Compare transient input method windows with the marked characters they serve."""
import json
import math
from pathlib import Path
import sys


def adjacent(anchor, panel, scale):
    # Both rectangles are in top-left screen coordinates. A panel can be
    # flipped above the line or shifted left to avoid the edge of the screen.
    x, y, width, height = anchor
    left, top, w, h = panel
    assert all(map(math.isfinite, [*anchor, *panel, scale])) and scale > 0
    assert min(width, height, w, h) > 0
    vertical = max(top - (y + height), y - (top + h))
    horizontal = max(left - (x + width), x - (left + w), 0)
    return (-6 * scale <= vertical <= 24 * scale and horizontal <= 16 * scale
            and w >= 60 * scale and h >= 18 * scale)


def verify(report):
    assert report["status"] == "measured", report
    matched = []
    for row, (label, start) in zip(report["samples"], [("Trail name", 3), ("Route", 13)], strict=True):
        assert row["field"] == label and row["start"] == start and row["committed"], row
        assert "".join(c for c in row["mark"].lower() if c.isalpha()) == "zhongguo", row
        candidates = [window for window in row["windows"]
                      if adjacent(row["anchor"], window["bounds"], row.get("scale", 1))]
        assert len(candidates) == 1, row
        matched.append(candidates[0])
    assert matched[0]["owner"] == matched[1]["owner"], matched
    assert matched[0]["bounds"] != matched[1]["bounds"], matched
    print(report["source"], "opened, moved and dismissed candidate windows", matched)


if __name__ == "__main__":
    verify(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
