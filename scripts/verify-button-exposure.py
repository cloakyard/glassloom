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
    arrivals = np.asarray(data["received_ms"])
    assert arrivals.shape == times.shape and (np.diff(arrivals) > 0).all() and (arrivals >= times).all()
    expected = np.r_[1:49, 47:-1:-1].tolist()
    events, receipts, views = (data[key] for key in ("events", "receipts", "views"))
    for rows in (events, receipts, views):
        assert [row["offset"] for row in rows] == expected
        assert (np.diff([row["ms"] for row in rows]) > 0).all()
    for step, (event, receipt, view) in enumerate(zip(events, receipts, views, strict=True), 1):
        assert receipt["step"] == view["step"] == step
        assert receipt["kind"] == 2 and receipt["layer_us"] >= 0
        assert event["ms"] <= receipt["ms"] <= view["ms"]
    frames = recorded_frames(path, len(times), compact=True, dimensions=(224, 80))
    offsets, _ = positions_for(np.concatenate((frames, still(path / "return.png")[None])), reference("brick"), path)
    assert offsets[0] == offsets[-2] == offsets[-1] == 0
    shown = np.flatnonzero(np.diff(offsets)) + 1
    assert offsets.max() == 48
    peak = offsets.argmax()
    steps = np.where(shown <= peak, offsets[shown], 96 - offsets[shown])
    assert set(range(1, 97)) - set(steps) == {1, 60, 75}
    assert all(times[k] >= views[s-1]["ms"] for k, s in zip(shown, steps, strict=True))
    regressions = np.flatnonzero(np.diff(steps) < 0)
    assert len(regressions) == 1
    i = regressions[0]
    assert steps[i:i+3].tolist() == [59, 58, 59]
    # Independently match the entire crop against the outward leg. The
    # registration above only uses exposed pixels outside the capsule.
    for k in shown[i:i+3]:
        outward = np.flatnonzero(offsets[:peak] == offsets[k])
        assert any(np.array_equal(frames[k], frames[j]) for j in outward)
    print("Dark Brick: 96 ordered views, window steps 59/58/59 at",
          times[shown[i:i+3]].round(3).tolist(), "ms, settled at zero")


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
