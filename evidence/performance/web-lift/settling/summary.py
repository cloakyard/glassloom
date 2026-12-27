"""Check pressure work counts, reporting totals per display rate and role."""
import csv
from collections import Counter, defaultdict
from pathlib import Path

expected = {
    "plate": {"return": 56, "flick": 24, "span": 56, "clearance": 24, "trajectory": 56},
    "slider": {"initial": 16, "repeat": 16},
    "switch": {"initial": 4, "repeat": 4},
    "button": {s: 72 for s in ("retaps/initial", "retaps", "retaps/validation",
                                "retaps/brief", "dwell", "transitions")},
}
pending = {(kind, study, hz) for kind, studies in expected.items() for study in studies for hz in (60, 120)}
totals = defaultdict(Counter)
with Path(__file__).with_name("counts.csv").open(newline="") as source:
    for row in csv.DictReader(source):
        kind, study, hz = row.pop("kind"), row.pop("study"), int(row.pop("hz"))
        pending.remove((kind, study, hz))
        counts = {name: int(value) for name, value in row.items()}
        taps = expected[kind][study]
        groups = taps // 2 if study.startswith("retaps") else taps
        layers = 2 if kind == "button" else 1
        if not (counts["contacts"] == taps and counts["sequences"] == groups
                and counts["frames"] >= groups
                and counts["readings"] == counts["frames"] * layers
                and 0 < counts["hypot_after"] < counts["hypot_before"] <= counts["readings"]
                and 0 < counts["exp_after"] <= counts["exp_before"]
                and (counts["exp_after"] < counts["exp_before"]) == (kind == "button")):
            raise ValueError(f"Invalid counts for {kind} {study} {hz}")
        for key in (kind, hz, "total"):
            totals[key].update(counts)
if pending:
    raise ValueError(f"Missing studies {pending}")

for key in [*expected, 60, 120, "total"]:
    counts = totals[key]
    print(key, counts["frames"], "frames,", counts["readings"], "readings")
    for name in ("hypot", "exp"):
        before, after = counts[name+"_before"], counts[name+"_after"]
        scale = 1000 / counts["readings"]
        print(f"  Math.{name} {before} → {after} ({1-after/before:.1%} fewer),"
              f" {before*scale:.1f} → {after*scale:.1f} per 1,000 readings")
