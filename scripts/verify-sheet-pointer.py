#!/usr/bin/env python3
"""Check the Mac pointer study at native scale without requiring keyboard navigation."""
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
names = ("open", "cancel", "reopen", "apply", "glass", "escape")
for theme in ("light", "dark"):
    scale = None
    for host in ("swiftui", "gpui"):
        folder = root / theme / host
        info = json.loads((folder / "timeline.json").read_text())
        scale = scale or info["scale"]
        assert info["scale"] == scale and scale in (1, 2) and info["dark"] == (theme == "dark"), folder
        assert not info["reduceMotion"] and not info["reduceTransparency"], folder
        times = info["frames_ms"]
        assert times and all(a < b for a, b in zip(times, times[1:])), folder
        assert (folder / "frames.bgra").stat().st_size == 320 * 280 * scale**2 * 4 * len(times), folder
        events = info["events"]
        assert [event["name"] for event in events] == list(names), folder
        for i, event in enumerate(events):
            counters = (event["opens"], event["cancelled"], event["applied"])
            assert counters == (i // 2 + 1, int(i >= 1) + int(i == 5), int(i >= 3)), (folder, event)
            assert event["open"] == (i % 2 == 0), (folder, event)
            count = sum(event["ms"] <= t < event["ms"] + 720 for t in times)
            assert count, (folder, event)
            print(theme, host, info["os"], scale, event["name"], count, "frames")
