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


def edge_error(native, other, right):
    def average(values):
        return round(float(np.mean(values)), 3)

    # In the 2× crop the nominal held capsule is 52 × 32 pt. Measure the
    # upper and lower arcs separately from the flanks and the interior.
    y, x = np.ogrid[:104, :160]
    dx = abs(x + .5 - (98 if right else 62))
    dy = abs(y + .5 - 52)
    distance = np.hypot(np.maximum(dx - 20, 0), dy) - 32
    rim_band = abs(distance) < 4
    delta = abs(native.astype(float) - other)
    return dict(reflection=average(delta[rim_band & (dy > 26)]),
                flanks=average(delta[rim_band & (dy <= 26)]),
                interior=average(delta[distance <= -4]),
                crop=average(delta[16:88, 10:150]))


class Recording:
    def __init__(self, folder, theme, phases, reduced=False):
        self.folder = folder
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

    def stop(self, name, *, require_update=False):
        """The last frame by the phase end, optionally requiring a new sample."""
        event = self.events[name]
        start, end = event["ms"], event["end"]
        after = self.times.searchsorted(end, side="right")
        # An unchanged hold can reuse the last presentation. A new lift
        # can't borrow a white thumb before it or a later drag's glass.
        if after == 0 or (require_update and self.times[after-1] < start):
            before = f"{self.times[after-1]:.1f}" if after else "none"
            following = f"{self.times[after]:.1f}" if after < len(self.times) else "none"
            raise ValueError(f"{self.folder}: no recorded frame during {name} ({start:.1f}–{end:.1f} ms), "
                             f"adjacent frames at {before} and {following} ms")
        return self.frames[after-1]
