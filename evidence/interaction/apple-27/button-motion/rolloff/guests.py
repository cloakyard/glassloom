"""Compare matching Windows ARM64 and Ubuntu ARM64 offscreen button readbacks."""
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[4] / "scripts"))
from button_optics import LAST, RIM, grid_frames, verify


def compare():
    for backend in ("warp", "vulkan"):
        verify(HERE / backend, check_recorded=True)
        receipt = json.loads((HERE / backend / "receipt.json").read_text())
        assert receipt["motion_frames"] == 2 * sum(n + 1 for n in LAST.values())
        for scale, target in (("1", [62, 44, 27]), ("2", [66, 45, 25])):
            assert receipt["scale_checks"][scale] == {"1": target, "-1": target}

    results = {}
    for theme in ("light", "dark"):
        for scene in LAST:
            warp, vulkan = [grid_frames(HERE / name, theme, scene) for name in ("warp", "vulkan")]
            delta = abs(warp.astype(np.int16) - vulkan)[:, RIM]
            means = delta.mean(axis=(1, 2))
            results[f"{theme}/{scene}"] = dict(frames=len(delta), mean=round(float(means.mean()), 4),
                                               worst=round(float(means.max()), 4), offset=int(means.argmax()))
    return results


if __name__ == "__main__":
    current = compare()
    assert current == json.loads((HERE / "guests.json").read_text())
    print(json.dumps(current, indent=2))
