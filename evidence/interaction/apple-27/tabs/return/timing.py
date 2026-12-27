"""Compare early and late GPUI releases using only the saved study."""
import json
from pathlib import Path
import runpy
from statistics import mean

study = Path(__file__).resolve().parent
review = runpy.run_path(str(study.parents[4] / "scripts/review-tab-turns.py"))
runs = [study / "gpui" / f"{revision}.txt" for revision in ("21534529", "d6de902d")]
reports = {}
for device in ("iPhone", "iPad"):
    record = json.loads((study / f"{device}-landings.json").read_text())
    reports[device] = review["review"](record, landing=True)
marks = review["attach_heights"](reports, study / "height.json")
review["attach_widths"](marks, study / "width.json")
review["attach_gpui"](reports, marks, runs)

# Measure distance from the native center in the direction of travel.
# Stationary releases and moving strokes have different initial conditions.
buckets = {}
# Post-hoc sensitivity only. See inspect/ for all three native crops.
suspect = {("iPad", "light", frame) for frame in (3367, 4883, 4884)}
for device, report in reports.items():
    for row in report["clocks"]:
        if row["phase"] != "release" or "native" not in row:
            continue
        x, width = row["native"]
        pair = row["gpui"]
        errors = review["rim_errors"](pair, x - report["crop"][0], width)
        errors["bias"] = [row["direction"] * (left + w/2 + report["crop"][0] - x)
                          for left, _, w, _ in pair.values()]
        kind = "rest" if row["sweep"].startswith(("sweep-", "press-")) else "moving"
        timing = "early" if row["elapsed"] < 0.100 else "late"
        for label in ("all", kind + " " + timing):
            for guard in ("raw", "screened", "sensitivity"):
                if guard == "screened" and "guardOmit" in row:
                    continue
                if guard == "sensitivity" and (device, row["theme"], row["frame"]) in suspect:
                    continue
                buckets.setdefault((guard, label), []).append(errors)

for (guard, label), rows in sorted(buckets.items()):
    print(guard, label, len(rows))
    for measure in ("center", "width", "left", "right", "bias"):
        before, after = map(mean, zip(*(r[measure] for r in rows)))
        print(f"  {measure:<8} {before:7.3f} → {after:7.3f}")
