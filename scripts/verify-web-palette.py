"""Use the desktop tint fixtures to grade browser composites over white and black."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np


def grade(root, theme):
    palette = runpy.run_path(str(Path(__file__).with_name("verify-palette.py")))
    reference = palette["reference"](palette["RECORD"]/"swiftui"/theme, theme)
    previews = {}
    for state in ("start", "red", "half", "clear", "cancel", "accept", "undo", "rollback", "cancel-button", "reset"):
        frame = palette["frame"](root/f"{state}.png")
        assert frame.shape == (540, 760, 3)
        previews[state] = palette["preview"](frame, 1, state)
    error = max(int(np.max(abs(np.array(previews[state])-native)))
                for state, native in reference["previews"].items())
    assert error <= 1, (theme, error)
    return dict(swiftuiMaxChannelError=error, previews=previews)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("theme", choices=("light", "dark"))
    args = parser.parse_args()
    print(json.dumps(grade(args.root, args.theme)))
