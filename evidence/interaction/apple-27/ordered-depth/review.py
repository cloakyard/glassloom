"""Build a standalone scrubber from the two sets of Mac recordings."""
from base64 import b64encode
import json
from pathlib import Path
import runpy
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "scripts"))
tracking = runpy.run_path(str(REPO / "scripts/verify-slider-tracking.py"))


def read_trial(path, theme, median):
    study = tracking["Recording"](path, theme, compact=True)
    ids = np.fromfile(path / "frame-index.bin", dtype="<u2")
    # Repeated frames in the stream share an entry in the lossless atlas.
    pose = {int(j): [float(c), float(w)] for j, c, w in zip(ids, study.center, study.width, strict=True)}
    return dict(image=b64encode((path / "frames.webp").read_bytes()).decode("ascii"),
                ids=ids.tolist(), pose=pose, events={k: float(v[0]) for k, v in study.events.items()},
                time=study.times.tolist(), median=median)


travel = runpy.run_path(str(REPO / "scripts/verify-slider-travel.py"))


def build():
    data = {}
    for arm in ("slider", "automatic", "smooth"):
        grader = travel if arm == "smooth" else tracking
        report = grader["verify"](HERE / arm)
        assert report == json.loads((HERE / arm / "results.json").read_text())
        modes = ["normal", "double"]
        if arm == "smooth":
            modes = ["normal", "smooth", "smooth-double", "swiftui"]
        elif arm == "automatic":
            modes.append("swiftui")
        for order in ("first", "reverse"):
            for theme in ("light", "dark"):
                for mode in modes:
                    key = "/".join((arm, order, theme, mode))
                    data[key] = read_trial(HERE / key, theme, report["summary"][mode]["median_ms"])
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
    page = (HERE / "review.html").read_text().replace("DATA_HERE", payload)
    path = REPO / "target/slider-response.html"
    path.parent.mkdir(exist_ok=True)
    path.write_text(page)
    print(path)


if __name__ == "__main__":
    build()
