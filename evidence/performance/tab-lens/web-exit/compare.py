"""Compare ordinary and queued Web poses at the same delivered SwiftUI contacts."""
import json
import math
import sys
from pathlib import Path


def compare(immediate, delayed):
    if sorted(s["conditions"]["backdrop"] for s in immediate) != ["dark", "light"]:
        raise ValueError("Expected one recording in each appearance")
    build = immediate[0]["build"]
    device = immediate[0]["conditions"]["device"]
    phases = {k: dict(skipped=0, inactive=0, paired=0, maxLens=0, maxPlate=0)
              for k in ("press", "drag", "release")}
    gestures = 0
    for first, second in zip(immediate, delayed, strict=True):
        if (first["build"] != build or first["conditions"]["device"] != device
                or not first["gestures"]
                or any(first[k] != second[k] for k in ("build", "conditions", "targets"))
                or "queuedMs" in first or second["queuedMs"] != 80):
            raise ValueError("Expected the same Web build and contacts with up to 80 ms of delay")
        for a, b in zip(first["gestures"], second["gestures"], strict=True):
            if a["name"] != b["name"]:
                raise ValueError("Gesture order changed")
            gestures += 1
            for phase, counts in phases.items():
                rows = a.get(phase, [])
                if phase != "drag" and not rows:
                    raise ValueError(f"Missing {phase} readings on {a['name']}")
                for i, (x, y) in enumerate(zip(rows, b.get(phase, []), strict=True)):
                    where = (first["conditions"]["backdrop"], a["name"], phase, i)
                    fields = ("x", "delivered") if phase == "drag" else ("elapsed",)
                    if any(x[k] != y[k] for k in fields):
                        raise ValueError(f"Different contact at {where}")
                    skipped = phase != "drag" and x["elapsed"] < min(.08, rows[-1]["elapsed"])
                    if x.get("skipped") or skipped != y.get("skipped", False):
                        raise ValueError(f"Unexpected missing or extra frame at {where}")
                    if skipped:
                        if y["lens"] is not None or y["plate"] is not None:
                            raise ValueError(f"Pose during a stalled frame at {where}")
                        counts["skipped"] += 1
                        continue
                    counts["inactive" if x["lens"] is None else "paired"] += 1
                    for part in (("lens",) if phase == "drag" else ("lens", "plate")):
                        if part == "lens" and x[part] is None and y[part] is None:
                            continue
                        left, right = x[part], y[part]
                        if not left or not right or len(left) != 4 or len(right) != 4:
                            raise ValueError(f"Missing {part} at {where}")
                        errors = [abs(u-v) for u, v in zip(left, right)]
                        if not all(math.isfinite(v) and v < .05 for v in errors):
                            raise ValueError(f"{part} diverged at {where}: {errors}")
                        key = "max" + part.title()
                        counts[key] = max(counts[key], *errors)
    if not all(c["paired"] for c in phases.values()):
        raise ValueError("Missing phase")
    # Only the lens was sampled during movement.
    del phases["drag"]["maxPlate"]
    return dict(**build, device=device, gestures=gestures, phases=phases)


if __name__ == "__main__":
    _, ordinary, queued = sys.argv
    print(json.dumps(compare(json.loads(Path(ordinary).read_text()), json.loads(Path(queued).read_text()))))
