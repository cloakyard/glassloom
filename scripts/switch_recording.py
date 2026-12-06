"""Common timing and geometry for the 2× macOS switch fixtures."""
import json

import numpy as np

from toolbar_metrics import recorded_frames


def rim(image):
    # The darkest stroke on either side of the horizontal midline is the lifted rim.
    row = image[50:54].mean(axis=(0, 2))
    left, right = int(row[:80].argmin()), 80+int(row[80:].argmin())
    assert 4 <= left <= 52 and 108 <= right <= 155, (left, right)
    return (left+right+1-160)/4, (right-left)/2


class Recording:
    def __init__(self, folder, theme, phases, reduced=False):
        info = json.loads((folder/"timeline.json").read_text())
        self.os = info["os"]
        assert info["key"] and info["scale"] == 2 and info["dark"] == (theme == "dark")
        assert info["reduceMotion"] == reduced
        assert not info["increaseContrast"] and not info["reduceTransparency"]
        self.times = np.array(info["frames_ms"])
        assert np.all(np.diff(self.times) > 0)
        self.frames = recorded_frames(folder, len(self.times), compact=True, dimensions=(160, 104))
        assert [e["name"] for e in info["events"]] == phases
        self.events = {e["name"]: e for e in info["events"]}

    def at(self, name, ms):
        idx = np.searchsorted(self.times, self.events[name]["ms"]+ms, side="right")-1
        return self.frames[max(0, idx)]
