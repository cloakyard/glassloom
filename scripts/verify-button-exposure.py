"""Regrade moving neutral button faces and retain the out-of-order Brick capture."""
import json
from pathlib import Path
import runpy
import subprocess
import sys

import numpy as np

from button_scroll_metrics import positions_for, reference, still
from toolbar_metrics import recorded_frames

BASE = Path(__file__).resolve().parents[1] / "evidence/interaction/button/scroll"
ROOT = BASE / "exposure"


def reordered(path):
    data = json.loads((path / "timeline.json").read_text())
    assert data["key"] and data["dark"] and data["scale"] == 2
    assert data["photo"] == "brick" and data["input"] == "wheel" and data["schedule"] == "layer"
    times = np.asarray(data["frames_ms"])
    assert (np.diff(times) > 0).all()
    frames = recorded_frames(path, len(times), compact=True, dimensions=(224, 80))
    offsets, _ = positions_for(np.concatenate((frames, still(path / "return.png")[None])), reference("brick"), path)
    assert offsets[0] == offsets[-2] == offsets[-1] == 0
    changes = offsets[np.r_[True, np.diff(offsets) != 0]]
    assert changes.max() == 48
    returning = 96 - changes[changes.argmax():]
    regressions = np.flatnonzero(np.diff(returning) < 0)
    assert len(regressions) == 1
    i = regressions[0]
    assert returning[i:i+3].tolist() == [59, 58, 59]
    print("Reproduced the out-of-order dark Brick return and its settled zero offset")


def main():
    verifier = Path(__file__).with_name("verify-button-scroll.py")
    for order in ("", "repeat"):
        directory = ROOT / order
        subprocess.run([sys.executable, verifier, directory, "--stripes", "--baseline",
                        BASE / "stripes" / order, "--check-recorded"], check=True)
        reports = json.loads((directory / "results.json").read_text())
        for report in reports.values():
            for row in report["photos"].values():
                for sample in (row, row["default_vs_swiftui"]):
                    assert set(sample["outside"]) <= {"side_change"}
                before, after = (row["errors"][app] for app in ("previous", "gpui"))
                for name in ("ink", "face", "face_change", "side_change"):
                    assert after[name] < before[name], (name, before[name], after[name])
    subprocess.run([sys.executable, verifier, ROOT / "photos", "--input", "--check-recorded"], check=True)
    for report in json.loads((ROOT / "photos/results.json").read_text()).values():
        for row in report["photos"].values():
            assert not row["outside"] and not row["default_vs_swiftui"]["outside"]
    reordered(ROOT / "reordered")
    verify = runpy.run_path(str(Path(__file__).with_name("verify-linux-scroll.py")))["verify"]
    for theme in ("light", "dark"):
        path = ROOT / "linux" / theme
        assert verify(path, theme) == json.loads((path / "results.json").read_text())


if __name__ == "__main__":
    main()
