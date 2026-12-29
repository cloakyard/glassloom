"""Compare the offscreen Metal replay to saved geometry, draws and uploads."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "offscreen"
ROOT = HERE.parents[6]


def verify(folder):
    host = json.loads((folder / "environment.json").read_text())
    planner = (ROOT / "patches/glass_region.rs").read_bytes()
    installed = ROOT / ".deps/gpui/src/platform/mac/glass_region.rs"
    if installed.read_bytes() != planner:
        raise ValueError("Installed planner differs from source")
    results = {}
    for name in ("batches", "circles", "margins", "regions", "travel", "uploads"):
        prior, current = (json.loads((d / f"{name}.json").read_text()) for d in (BASE, folder))
        if name == "batches":
            for report in (prior, current):
                for row in report.values():
                    row.pop("gpu_ms", None)
        if prior != current:
            raise ValueError(f"Changed {name} results")
        data = json.dumps(current, sort_keys=True, separators=(",", ":")).encode()
        results[name] = {"count": len(current), "sha256": sha256(data).hexdigest()}
    return {**host, "planner_sha256": sha256(planner).hexdigest(), "matched": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(verify(parser.parse_args().folder), indent=2))
