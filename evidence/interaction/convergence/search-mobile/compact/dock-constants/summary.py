"""Recompute the paired medians from the compiler probe without a GPU."""
import json
import math
from pathlib import Path
from statistics import median
import sys


path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("results.json")
study = json.loads(path.read_text())
pixels = study["pixels"]
assert pixels["cases"] == 144 and pixels["tabBevels"] == 24 and pixels["buttons"] == 32
assert pixels["matchedPixels"] == {"general": 4838400, "controls": 4838400}
assert pixels["bytes"]["dock"] == study["fixed"]["bytes"] < study["stock"]["bytes"]
assert [row["engine"] for row in study["engines"]] == ["webkit", "chromium"]
for engine in study["engines"]:
    rows = engine["samples"]
    assert len(rows) == 16
    for i, row in enumerate(rows):
        assert row["pair"] == i // 2
        assert row["variant"] == ("stock" if i % 4 in (0, 3) else "fixed")
        for phase in ("first", "repeat"):
            link, total = row[phase]
            assert 0 <= link <= total and math.isfinite(total)
    print(engine["engine"], engine["version"], "in milliseconds")
    for phase in ("first", "repeat"):
        for i, metric in enumerate(("link", "readback")):
            a, b = ([r[phase][i] for r in rows if r["variant"] == key] for key in ("stock", "fixed"))
            saved = [x - y for x, y in zip(a, b, strict=True)]
            print(f"{phase} {metric}  {median(a):.2f} → {median(b):.2f}, "
                  f"paired saving {median(saved):.2f}, faster in {sum(n > 0 for n in saved)}/8")
