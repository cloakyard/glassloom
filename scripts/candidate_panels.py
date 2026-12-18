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
    # Only the anchor belongs to our window. The IME can keep its own
    # scale, as Fcitx does with a 34-pixel popup across all four X11 DPIs.
    return (-6 * scale <= vertical <= 24 * scale and horizontal <= 16 * scale
            and w >= 60 and h >= 18)


def verify(report):
    assert report["status"] == "measured", report
    matched = []
    for row, (label, start) in zip(report["samples"], [("Trail name", 3), ("Route", 13)], strict=True):
        assert row["field"] == label and row["start"] == start and row["committed"], row
        assert "".join(c for c in row["mark"].lower() if c.isalpha()) == "zhongguo", row
        candidates = [window for window in row["windows"]
                      if adjacent(row["anchor"], window["bounds"], row.get("scale", 1))]
        assert len(candidates) == 1, row
        panel = candidates[0]
        if panel["owner"] == "editor":
            assert report["source"] == "com.apple.inputmethod.SCIM.ITABC" and panel["layer"] == 20, row
        matched.append(panel)
    assert matched[0]["owner"] == matched[1]["owner"], matched
    # Both test fields have room below them. A static popup, or a popup
    # which merely changes width, cannot follow the editor down the page.
    first, second = report["samples"]
    dy = second["anchor"][1] - first["anchor"][1]
    assert dy > 0 and matched[1]["bounds"][1] - matched[0]["bounds"][1] > dy / 2, matched
    print(report["source"], "opened, moved and dismissed candidate windows", matched)


if __name__ == "__main__":
    verify(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
